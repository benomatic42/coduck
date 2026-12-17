"""The state repository's remote, rules 112 and 113: its URL, the key remote.origin.url of the state repository's own
configuration, which the command and the server set, once a test push went through, and take away; and the server's
pushes there of main, the comments refs, the review refs of both families and the pins ref, as git push origin with
the refs named, so that the user's git configuration decides how the remote is reached, credentials included. CoDuck
owns no credentials and checks nothing of a URL but its form and the origins of products. Only the server pushes, besides the
test of a setting, never forcing. The server's sync, the pusher's turn, rules 386 to 389, 397 and 398, records the
heads that moved ahead, fetches the remote into refs/incoming/ at the pace of rule 430, takes in what other
instances wrote, replays what is pending on what the remote holds, and pushes; a push refused because the remote
moved fetches and replays at once, and any other refusal is said and not tried again for its own sake. Each ref the
remote took, by a push or the test of a setting, is recorded accepted in the log of actions, which puts its copy
under refs/fetched/ at the commit and lets the entries it holds leave, rules 384 and 388. SOON, LOOK, TIMEOUT, TEST,
FETCH_SHOWN, FETCH_IDLE and SHOWN are read from this module each time they are used, so that whoever starts a server
may set them on it first."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import tempfile
import threading
import time
import traceback
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from coduck import actions, common, git, issues, model, review, state

LOG = logging.getLogger("coduck")
KEY = "remote.origin.url"
REMOTE = "origin"
# The refs that are the record of the state repository, main, the comments, the reviews of both families, rule 343,
# and the pins, rule 415; every other ref of it, a branch or a tag made by hand among them, stays on this machine.
PUSHED = (state.MAIN, issues.COMMENTS, *state.REVIEW_PREFIXES, actions.PINS)
# Seconds after a change, by anyone, within which a push starts.
SOON = 5
# Seconds between two reads of the signal of a change, after which a command's write is pushed at once, rule 423.
LOOK = 0.25
# Seconds after which a push still going is stopped and counts as failed.
TIMEOUT = 300
# Seconds the test push of a new setting may take.
TEST = 15
# Rule 430: seconds between two fetches while the server answered a page within SHOWN seconds, and otherwise.
FETCH_SHOWN = 10
FETCH_IDLE = 120
SHOWN = 60
# Rule 386: the fetch's refspecs, on its command line, into refs/incoming/, which nothing but the sync reads; of the
# heads, main alone is read, and every one holds a star, so that a family the remote lacks fails nothing.
REFSPECS = (
    "+refs/heads/*:refs/incoming/heads/*",
    "+refs/coduck/reviews/*:refs/incoming/coduck/reviews/*",
    "+refs/coduck/branches/*:refs/incoming/coduck/branches/*",
    "+refs/coduck/comments/*:refs/incoming/coduck/comments/*",
    "+refs/coduck/pins/*:refs/incoming/coduck/pins/*",
)
# Rule 388: git's porcelain words for a ref the remote moved since this instance last saw it.
MOVED_WORDS = ("[rejected] (fetch first)", "[rejected] (non-fast-forward)")
# Rule 354: the server's sync records heads for neither side, as the migration writes.
SERVER = common.Writer("coduck", None)
# The flags of git push for a ref it sent.
SENT = ("*", " ")
STOPPED = "the remote was not set: the server stopped before its test ended"


def checked(url: str) -> str:
    """Rule 112: the URL, refused when it is not one line without white space or control characters."""
    return issues.origin_value(url)


def no_product_has(url: str, cat: issues.Catalog) -> None:
    """Rule 112: refuses a URL that names the repository of a product's origin, compared as a review's product is
    found from its clone's remotes (issues.one_repository): nothing of CoDuck's state goes to a product's
    repository."""
    for thing in issues.by_name(cat.things["product"]):
        origin = thing.value("origin")
        if origin is not None and issues.one_repository(url, origin):
            raise common.Refused(f"{url} is the origin of product {thing.name}, and nothing of CoDuck's state goes to a product's repository")


def url() -> str | None:
    """Rule 112: the remote's URL as the state repository's own configuration holds it, or None, also while there is
    no state repository; refused as a read is for one that CoDuck cannot read."""
    if state.version() is None:
        return None
    return git.own_config(state.path(), KEY)


def configured() -> str | None:
    """The URL the state repository's configuration holds, with no check of its format, or None."""
    where = state.repository()
    return None if where is None else git.own_config(where, KEY)


def written() -> tuple[int, int, int] | None:
    """What tells one writing of the state repository's configuration file from another, so that a remote set again
    to the URL it had is seen as set again."""
    try:
        found = os.stat(state.path() / "config")
    except OSError:
        return None
    return found.st_ino, found.st_mtime_ns, found.st_size


@dataclass(frozen=True)
class Outcome:
    """How a push ended: when, in ISO form; whether every ref reached the remote; how many it sent that the remote
    lacked; each ref the remote refused, with git's words for why; git's words for a push that failed as a whole,
    None otherwise; and how many seconds it took, rule 430."""

    at: str
    ok: bool
    sent: int
    refused: list[tuple[str, str]]
    error: str | None
    seconds: float = 0.0

    def as_dict(self) -> dict:
        return {"at": self.at, "ok": self.ok, "sent": self.sent, "refused": [list(item) for item in self.refused], "error": self.error, "seconds": self.seconds}

    def words(self) -> str:
        return self.error or "; ".join(f"{ref}: {why}" for ref, why in self.refused)


@dataclass(frozen=True)
class Fetched:
    """How the last fetch ended, rules 398 and 430: when, in ISO form; whether it reached the remote; git's words
    where it did not, None otherwise; and how many seconds it took."""

    at: str
    ok: bool
    error: str | None
    seconds: float

    def as_dict(self) -> dict:
        return {"at": self.at, "ok": self.ok, "error": self.error, "seconds": self.seconds}


# What the digest of the remote is made of, rule 423: a writing of the configuration, the URL, the last outcome of a
# push and of a fetch, what the sync could not take in, and the stamp of the log of actions, whose counts it gives.
Stamp = tuple[tuple[int, int, int] | None, str | None, Outcome | None, Fetched | None, tuple[tuple[str, str], ...], object]


def failure(words: str, seconds: float = 0.0, url: str | None = None) -> Outcome:
    return Outcome(common.now(), False, 0, [], unsecret(words, url), seconds)


# A URL with a scheme in words, as git quotes one, up to the white space or the quote after it.
URL_WORDS = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://[^\s'\"<>`]+")


def unsecret(words: str, url: str | None = None) -> str:
    """Words that may name a URL, as git's do, with what issues.without_secrets leaves out of a URL, its user and
    password, its query and its fragment, taken out of every URL with a scheme in them and of the URL given wherever it
    stands, so that the words of a failed fetch or push reach the view, the page, a command's output and the server's
    log as every URL CoDuck says does."""
    if url is not None:
        words = scrubbed(words, url)
    return URL_WORDS.sub(lambda found: issues.without_secrets(found[0]), words)


def took(begun: float) -> float:
    """The seconds since begun, a time of the monotonic clock, to the millisecond."""
    return round(time.monotonic() - begun, 3)


def outcome_of(flag: str, summary: str) -> str:
    """Rule 388: how the push of one ref ended, by git's porcelain flag and summary for it: model.ACCEPTED where the
    remote took it, sent or up to date; model.MOVED where it refused it because it moved since this instance last saw
    it, [rejected] (fetch first) or (non-fast-forward), which a fetch and a replay mend; model.DECLINED for any other
    refusal, [remote rejected] (...) among them, the remote's own rule, which no fetch mends."""
    if flag != "!":
        return model.ACCEPTED
    return model.MOVED if summary.startswith(MOVED_WORDS) else model.DECLINED


def pushed(where: Path, repository: str, updates: dict[str, str], timeout: float, stop: threading.Event | None, what: str) -> tuple[Outcome, dict[str, str]] | None:
    """One push of the updates to the repository, a remote's name or a URL, never forcing: its outcome and the refs
    the remote holds now as pushed; None for a push stopped on purpose."""
    begun = time.monotonic()
    try:
        found = git.push(where, repository, updates, timeout=timeout, stop=stop)
    except git.Stopped as stopped:
        if stopped.seconds is None:
            return None
        return failure(f"{what} did not end within {stopped.seconds:g} seconds, so it was stopped", took(begun)), {}
    except (git.GitError, OSError) as error:
        return failure(str(error), took(begun), repository), {}
    refused = [(ref, unsecret(summary, repository)) for ref, (flag, summary) in found.items() if flag == "!"]
    sent = sum(1 for flag, _ in found.values() if flag in SENT)
    taken = {ref: updates[ref] for ref, (flag, _) in found.items() if flag != "!" and ref in updates}
    return Outcome(common.now(), not refused, sent, refused, None, took(begun)), taken


def fetch(timeout: float | None = None, stop: threading.Event | None = None) -> None:
    """Rule 386: fetches origin of the state repository into refs/incoming/, with the refspecs of REFSPECS on its
    command line, so that no setting is written, with no tags, no pruning, no FETCH_HEAD, no submodules and no
    maintenance, and nothing written under refs/coduck/; stopped with its process group after timeout seconds or once
    stop is set. Raises git.GitError, git.Stopped among them, with git's words where it fails."""
    git.fetch_refs(state.path(), REMOTE, list(REFSPECS), timeout=timeout, stop=stop)


def tested(value: str, stop: threading.Event | None = None) -> tuple[Outcome, dict[str, str]]:
    """Rule 112: the test of a URL before it is set: a push of every ref of PUSHED to it within TEST seconds, or, while
    the state repository holds none, git ls-remote; refused with git's words when it fails, and when stop is set
    before it ended, as the server does when it ends. Answers the test's outcome and the refs the remote holds now as
    pushed."""
    checked(value)
    no_product_has(value, issues.catalog(state.read(), stamps=False))
    why = actions.stopped()
    if why is not None:
        raise common.Refused(f"the remote was not set: {why}")
    where = state.repository()
    refs = {} if where is None else git.refs(where, *PUSHED)
    if where is None or not refs:
        try:
            git.ls_remote(value, TEST, stop)
        except git.Stopped as stopped:
            if stopped.seconds is None:
                raise common.Refused(STOPPED) from None
            raise common.Refused(f"the remote was not set: git ls-remote did not end within {TEST:g} seconds, so it was stopped") from None
        except git.GitError as error:
            raise common.Refused(f"the remote was not set: {unsecret(str(error), value)}") from None
        return Outcome(common.now(), True, 0, [], None), {}
    found = pushed(where, value, refs, TEST, stop, "the test push")
    if found is None:
        raise common.Refused(STOPPED)
    if not found[0].ok:
        raise common.Refused(f"the remote was not set: {found[0].words()}")
    actions.accepted(found[1])
    return found


def write(value: str | None) -> None:
    """Writes the URL into the key, making the state repository when there is none, or takes the key away with None,
    which makes nothing; no other key changes."""
    if value is None:
        if state.version() is not None:
            git.unset_config(state.path(), KEY)
        return
    git.set_config(state.make(), KEY, value)


def set_url(value: str | None) -> str | None:
    """Rule 112: sets the remote to the URL once its test went through, or takes it away with None. Answers the
    value."""
    if value is not None:
        tested(value)
    write(value)
    return value


@dataclass(frozen=True)
class Synced:
    """What a taking in left, rules 368, 387 and 389: the step each ref of the sync is at after it, its local tip, the
    refs it took in or built again, the entries the replay held back with their reasons, the words of each ref it
    can neither take in nor build again, and how the last push of each ref ended, as the outcomes given stand after
    it."""

    steps: dict[str, str]
    tips: dict[str, str]
    moved: list[str]
    held: dict[str, list[str]]
    problems: dict[str, str]
    outcomes: dict[str, str]

    def to_push(self, every: bool) -> dict[str, str]:
        """Rule 388: every ref whose step is to push, with its local tip, and with every, as for a start, Try again or a
        new setting, every ref the remote holds as it is too, which costs a push nothing; of the refs of PUSHED
        alone."""
        wanted = (model.PUSH, model.LOOK) if every else (model.PUSH,)
        return {ref: self.tips[ref] for ref, step in self.steps.items() if step in wanted and ref in self.tips and ref.startswith(PUSHED)}


def listed(where: Path) -> dict[str, str]:
    """The refs of the sync, rule 386, with their copies and their incoming refs, read now in one listing."""
    return git.listing(where, [*PUSHED, actions.FETCHED, actions.INCOMING])


def synced_refs(tips: Mapping[str, str]) -> list[str]:
    """Rule 386: main, the review refs of both families, the comments refs and the pins ref, here or at the remote as
    the last fetch saw it; every other head the remote holds is fetched and never read."""
    here = {name for name in tips if actions.family(name) in actions.SYNCED}
    there = {"refs/" + name.removeprefix(actions.INCOMING) for name in tips if name.startswith(actions.INCOMING)}
    return sorted(ref for ref in here | there if actions.family(ref) in actions.SYNCED)


def steps_of(where: Path, tips: Mapping[str, str], outcomes: Mapping[str, str]) -> dict[str, str]:
    """Rule 368: what the sync does next for each ref, model.sync_step of its state relation, the local tip against the
    incoming tip, a ref new at the remote reading as behind, whether parts are pending on it, whether it holds a commit
    no entry made, read for states A and D alone, which the step depends on, and how its last push ended. A ref taken
    away here by hand that has a copy, which the remote holds, is a problem, as a hand's commit on it would be (rule
    383): the sync undoes no move of a hand."""
    relations: dict[str, model.Relation] = {}
    gone: list[str] = []
    for ref in synced_refs(tips):
        local, incoming = tips.get(ref), tips.get(actions.incoming_of(ref))
        if local is None and tips.get(actions.copy_of(ref)) is not None:
            gone.append(ref)
            continue
        relations[ref] = model.BEHIND if local is None else model.relation(local, incoming, lambda one, other: git.is_ancestor(where, one, other))
    asked = {ref: (tips.get(ref), tips.get(actions.copy_of(ref))) for ref, relation in relations.items() if relation in (model.SAME, model.DIVERGED)}
    states = actions.ref_states(asked)
    return {ref: model.sync_step(relation, *states.get(ref, (False, False)), outcomes.get(ref)) for ref, relation in relations.items()} | dict.fromkeys(gone, model.PROBLEM)


def problem_words(where: Path, ref: str, tips: Mapping[str, str]) -> str:
    """Rule 368: why the sync can neither take in nor build again a ref: a hand took it away here while the remote
    holds it; a hand rewrote it at the remote, where its incoming tip is no descendant of its copy; else it holds a
    commit no entry made."""
    copy, incoming = tips.get(actions.copy_of(ref)), tips.get(actions.incoming_of(ref))
    if ref not in tips:
        return actions.gone_words(ref)
    if copy is not None and incoming is not None and copy != incoming and not git.is_ancestor(where, copy, incoming):
        return actions.rewritten_words(ref)
    return actions.unlogged_words(ref)


def take_in(outcomes: Mapping[str, str] | None = None, since: Mapping[str, str] | None = None) -> Synced:
    """Rules 368, 387 and 389, under the lock, for the state repository common.repository_dir() names, with no
    network: for each ref of the sync whose step is to take in, the copy and the local ref set to the incoming tip as
    one step of the log (actions.take_in); for each whose step is to replay, and each that could not be taken in,
    the pending parts built again on the incoming tips as one step (actions.replay); then the step of each ref read
    again. outcomes are how the last push of each ref ended, which hold only while no local ref changed since: while
    the local tips are those of since, where it is given, and while this call took in and built again no ref, since a
    change of any local ref, written here or taken in, clears the outcome of every ref. A ref a
    hand rewrote at the remote, or that holds a commit no entry made while the remote moved on, is a problem, said
    and never taken in. Where no ref's step is to take in or to replay, the steps are read without the lock, so that
    a turn with no news waits for no writer and holds up none."""
    where = state.path()
    tips = listed(where)
    given = standing(tips, outcomes, since)
    steps = steps_of(where, tips, given)
    moved: list[str] = []
    held: dict[str, list[str]] = {}
    if any(step in (model.TAKE_IN, model.REPLAY) for step in steps.values()):
        with actions.locked():
            tips = listed(where)
            given = standing(tips, outcomes, since)
            steps = steps_of(where, tips, given)
            taken = actions.take_in([ref for ref, step in steps.items() if step == model.TAKE_IN])
            replaying = [ref for ref, step in steps.items() if step == model.REPLAY or (step == model.TAKE_IN and ref not in taken)]
            held = actions.replay(replaying) if replaying else {}
            moved = sorted({*taken, *replaying})
            if moved:
                tips = listed(where)
                given = {}
                steps = steps_of(where, tips, given)
    problems = {ref: problem_words(where, ref, tips) for ref, step in steps.items() if step in (model.PROBLEM, model.REPLAY, model.TAKE_IN)}
    return Synced(steps, {ref: tips[ref] for ref in steps if ref in tips}, moved, held, problems, given)


def standing(tips: Mapping[str, str], outcomes: Mapping[str, str] | None, since: Mapping[str, str] | None) -> dict[str, str]:
    """Rule 388: the outcomes of the last push of each ref that still hold: none once a local tip is not the one of
    since, as after a local write, which takes along what an earlier push did not bring."""
    if since is not None and {ref: tips[ref] for ref in synced_refs(tips) if ref in tips} != dict(since):
        return {}
    return dict(outcomes or {})


def fetch_and_take_in(timeout: float | None = None) -> Synced:
    """Rules 386, 387 and 389 with no server: the fetch, then the taking in and the replay."""
    fetch(timeout)
    return take_in()


def unwritable() -> str | None:
    """Why the sync may neither record a head, take in, replay nor push, rules 90 and 384: a state repository this
    version does not read, or a log that stops every write; None where neither holds."""
    try:
        state.version()
        return actions.stopped()
    except (common.Refused, git.GitError) as refusal:
        return str(refusal)


class Pusher:
    """Rules 112 and 398: the server's sync with the state repository's remote, from a thread of its own. A turn
    runs at once, when poked after a write of the server, within LOOK seconds of a move of the signal of a change, as
    a command's write makes it, rule 423, SOON seconds after the turn before, and when a fetch is due. Each turn
    records the heads that moved ahead, rule 354, with or without a remote; where a remote is set, it fetches at the
    pace of rule 430, takes in and replays, and pushes in one push every ref whose step is to push, never two at once,
    at once again after a fetch and a replay where the remote moved, at most common.ATTEMPTS rounds a turn, rule 397.
    A refusal by the remote's own rule, and a push that cannot reach the remote, are said and not tried again for
    their own sake: the next change, Try again, a new setting or a start push again, and a ref that could not reach
    the remote also the next fetch that reaches it. The configuration is read, and acted on, under the pusher's lock,
    so that no turn starts for a remote taken away meanwhile; the view and the digest read it each time too. A fetch
    or a push still going after TIMEOUT seconds, when the server ends, or when the server sets the remote anew is
    stopped with its process group. The write lock is never held across the network. What the remote took is
    recorded accepted in the log of actions; everything else the pusher knows is kept in memory alone."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.stop = threading.Event()
        self.thread: threading.Thread | None = None
        self.ending = False
        # Set when the server ends, which stops a test of a new setting in flight, and how many tests go.
        self.closing = threading.Event()
        self.testing = 0
        # The round of the turn in flight, and of a push that goes or is about to start, None while there is none.
        self.turning: int | None = None
        self.pushing: int | None = None
        self.url: str | None = None
        self.seen: tuple[int, int, int] | None = None
        # Moves with every new setting, so that the outcome of a push or a fetch for the setting before is dropped.
        self.round = 0
        # Whether the next turn pushes every ref, and fetches first, as for a start, Try again or a new setting.
        self.fresh = True
        self.asked = True
        self.last: Outcome | None = None
        self.fetched: Fetched | None = None
        # The monotonic time of the last fetch's start, and of the last request of a page, rule 430.
        self.fetched_at: float | None = None
        self.shown_at: float | None = None
        # Rule 397: the monotonic time a turn ran out of rounds while the remote kept moving, None where none did.
        self.exhausted: float | None = None
        # What the pusher said in the server's log, each once, so that a failure that stays fills no log.
        self.said: set[str] = set()
        # Rule 388: how the last push of each ref ended, which holds while the local tips are those of since.
        self.outcomes: dict[str, str] = {}
        self.since: dict[str, str] = {}
        self.problems: dict[str, str] = {}

    def begin(self) -> None:
        """Starts the thread of the sync, once, on the state repository the server started on, rule 410, which it
        keeps until it has ended, also once the server's own hold of it ended before a turn did."""
        try:
            folder: Path | None = common.repository_dir()
        except common.Refused:
            folder = None
        with self.lock:
            if self.thread is not None or self.ending:
                return
            self.thread = threading.Thread(target=self.kept_on, args=(folder,), name="pusher", daemon=True)
            self.thread.start()

    def kept_on(self, folder: Path | None) -> None:
        """The thread of the sync, every path of a state repository taken from folder while it runs."""
        if folder is None:
            self.work()
            return
        with common.located(folder):
            self.work()

    def end(self) -> None:
        """Stops a fetch or a push in flight and a test of a new setting by their process groups, and the thread,
        waiting for them within a bound."""
        with self.lock:
            self.ending = True
            thread = self.thread
        self.stop.set()
        self.closing.set()
        self.wake.set()
        deadline = time.monotonic() + 3 * git.GRACE + SOON
        if thread is not None:
            thread.join(3 * git.GRACE + SOON)
        while time.monotonic() < deadline:
            with self.lock:
                if not self.testing:
                    return
            time.sleep(git.STEP)

    def poke(self) -> None:
        """After a write of the server: a turn now."""
        self.wake.set()

    def shown(self) -> None:
        """Rule 430: the server answered a request of a page, so the fetch keeps the pace of a page shown for SHOWN
        seconds."""
        with self.lock:
            self.shown_at = time.monotonic()

    def set(self, value: str) -> dict:
        """Rule 112: sets the remote to the URL once its test went through, and answers the view, whose last push is the
        test."""
        with self.lock:
            if self.ending:
                raise common.Refused(STOPPED)
            self.testing += 1
        try:
            outcome, _ = tested(value, self.closing)
        finally:
            with self.lock:
                self.testing -= 1
        with self.lock:
            write(value)
            self.start_over(value)
            self.last, self.fresh = outcome, False
        return self.view()

    def remove(self) -> dict:
        """Rule 112: takes the remote away, and answers the view."""
        with self.lock:
            write(None)
            self.start_over(None)
        return self.view()

    def again(self) -> dict:
        """Try again: a fetch and a push now, whatever came before; answers the view at once."""
        with self.lock:
            self.follow()
            if self.url is None:
                raise common.Refused("the state repository has no remote to push to")
            self.fresh = self.asked = True
            self.outcomes = {}
            self.wake.set()
        return self.view()

    def follow(self) -> None:
        """Under the lock: takes the URL from the configuration, where the command may have set it since, and starts
        over for a new setting, also of the URL it had."""
        found, now = configured(), written()
        if found != self.url or (now != self.seen and found is not None):
            self.start_over(found)
        self.seen = now

    def start_over(self, url: str | None) -> None:
        """Under the lock: forgets what it knew of the setting before, stops a fetch or a push for it in flight, and has
        the next turn push at once; the next fetch keeps its pace, rule 430, which a new setting does not hurry."""
        self.url = url
        self.seen = written()
        self.round += 1
        self.fresh = True
        self.last = None
        self.fetched = None
        self.outcomes = {}
        self.since = {}
        self.problems = {}
        if self.turning is not None:
            self.stop.set()
        self.wake.set()

    def due(self) -> float | None:
        """Under the lock: the monotonic time the next fetch is due at by its pace, rule 430: FETCH_SHOWN seconds after
        the last one while a page was shown within SHOWN seconds, and FETCH_IDLE seconds after it otherwise; None while
        there is no remote or no fetch ran yet, where the next turn fetches."""
        if self.url is None or self.fetched_at is None:
            return None
        shown = self.shown_at is not None and time.monotonic() - self.shown_at < SHOWN
        return self.fetched_at + (FETCH_SHOWN if shown else FETCH_IDLE)

    def say(self, words: str) -> None:
        """Says in the server's log, once, words that may name a URL, without its credentials."""
        told = unsecret(words, self.url)
        with self.lock:
            if told in self.said:
                return
            self.said.add(told)
        LOG.warning("%s", told)

    def resumes(self) -> float | None:
        """Under the lock: the monotonic time the turn after one that ran out of rounds fetches and goes on, rule 397:
        SOON seconds after it, while a push refused because the remote moved still waits; None otherwise."""
        if self.exhausted is None or model.MOVED not in self.outcomes.values():
            return None
        return self.exhausted + SOON

    def told(self) -> dict:
        """Under the lock: the view, rule 398: the URL, the last push and the last fetch, whether a push goes or is
        about to start, the entries of the log the remote has not accepted and those held back, the log's entries and
        bytes, and the refs the sync can neither take in nor build again with why."""
        counts = actions.counts()
        return {
            "url": self.url,
            "last": None if self.last is None else self.last.as_dict(),
            "pending": self.url is not None and self.waits(),
            "fetched": None if self.fetched is None else self.fetched.as_dict(),
            "waiting": counts["pending"],
            "held": counts["held"],
            "log": {"entries": counts["pending"] + counts["held"], "bytes": counts["bytes"]},
            "problems": [{"ref": ref, "words": words} for ref, words in sorted(self.problems.items())],
        }

    def waits(self) -> bool:
        """Under the lock: whether a push goes or is about to start: a push, or a turn that pushes every ref, goes or
        is due, or a ref's local tip is not its copy while no outcome of its last push holds it back and the sync can
        build it."""
        if self.pushing == self.round or self.fresh:
            return True
        try:
            where = state.repository()
            tips = {} if where is None else git.refs(where, *PUSHED, actions.FETCHED)
        except (common.Refused, git.GitError):
            return False
        locals_ = {ref: tip for ref, tip in tips.items() if actions.family(ref) in actions.SYNCED}
        holding = self.outcomes if locals_ == self.since else {}
        return any(ref.startswith(PUSHED) and tip != tips.get(actions.copy_of(ref)) and holding.get(ref) in (None, model.ACCEPTED, model.MOVED) and ref not in self.problems for ref, tip in locals_.items())

    def view(self) -> dict:
        """Rules 112 and 398: what the sync knows of the remote the configuration names now."""
        with self.lock:
            self.follow()
            return self.told()

    def digest(self) -> tuple[str | None, Stamp]:
        """Sixteen hex digits that move with the URL the configuration holds, the outcome of the last push and of the
        last fetch, what the sync could not take in and the counts of the log, None while there is no remote, with the
        stamp they were made from, taken in the same step, rule 423, its writing of the configuration read before the
        configuration itself, so that a move of either after it is another stamp."""
        with self.lock:
            seen, log = written(), actions.stamp()
            self.follow()
            made: Stamp = (seen, self.url, self.last, self.fetched, tuple(sorted(self.problems.items())), log)
            if self.url is None:
                return None, made
            told = json.dumps([self.url, None if self.last is None else self.last.as_dict(), None if self.fetched is None else self.fetched.as_dict(), sorted(self.problems.items()), actions.counts()])
        return hashlib.sha256(told.encode(errors="surrogateescape")).hexdigest()[:16], made

    def stamp(self) -> Stamp:
        """Rule 423: what the digest is made of, read with no git: what tells one writing of the configuration from
        another, the URL, the outcomes of the last push and fetch and the problems the pusher holds, and the stamp of
        the log of actions, so that the watch, which answers from memory while the signal holds, reads the digest
        again whenever one of them moved, since a setting, a refused push and a fetch that brought nothing move no
        signal."""
        with self.lock:
            return written(), self.url, self.last, self.fetched, tuple(sorted(self.problems.items())), actions.stamp()

    def work(self) -> None:
        """Rule 423: a turn at once, then again when poked, when the signal of a change moved, which it reads every
        LOOK seconds, SOON seconds after the turn before, or when a fetch is due."""
        while True:
            self.wake.clear()
            if self.ending:
                return
            # Read before the turn, so that a write this value misses moved its ref after the turn read them.
            moved = common.signalled()
            fetching: list[float] = []
            try:
                self.look()
                with self.lock:
                    fetching = [due for due in (self.due(), self.resumes()) if due is not None]
            except Exception:  # noqa: BLE001
                self.say(f"the pusher could not look at the state repository: {traceback.format_exc()}")
                # Waits for what comes after the failure alone, so that a turn that keeps failing never loops.
                self.wake.clear()
                moved = common.signalled()
            # A fetch due already that the turn did not make, as where the log stops every write, waits for the next
            # turn at its pace rather than starting one at once again and again.
            due = min([time.monotonic() + SOON, *(at for at in fetching if at > time.monotonic())])
            while not self.wake.wait(max(0.0, min(LOOK, due - time.monotonic()))):
                if time.monotonic() >= due or common.signalled() != moved:
                    break

    def look(self) -> None:
        """One turn, rule 398: the heads that moved ahead recorded, rule 354, where the state repository and its log can
        be written; then, under the pusher's lock, the setting read; and where a remote is set, the rounds of the sync,
        each a fetch where one is due, the taking in and the replay under the write lock, and a push outside both
        locks."""
        why = unwritable()
        if why is None:
            review.recorded_heads(SERVER, self.say)
        with self.lock:
            self.follow()
            if self.url is None or self.ending:
                return
            at = self.round
            every, self.fresh = self.fresh, False
            # Rule 398: a turn that pushes every ref keeps the view pending through the fetch and the taking in before it.
            if every:
                self.pushing = at
            paced, going_on = self.due(), self.resumes()
            # Rules 397 and 430: at once on a start and on Try again, else at the pace; a push refused because the remote
            # moved fetches at once within its turn, and after a turn that ran out of rounds the next turn that comes
            # SOON seconds after it fetches and goes on.
            fetching = self.asked or paced is None or paced <= time.monotonic() or (going_on is not None and going_on <= time.monotonic())
            self.asked = False
            if fetching:
                self.exhausted = None
            self.turning = at
            self.stop.clear()
        try:
            if why is not None:
                self.ended(at, failure(why, url=self.url), {}, {}, None)
            else:
                self.synced(at, every, fetching)
        finally:
            with self.lock:
                self.turning = self.pushing = None

    def synced(self, at: int, every: bool, fetching: bool) -> None:
        """Rules 388 and 397: the rounds of one turn, at most common.ATTEMPTS: a fetch where one is due, the taking in
        and the replay, and one push of every ref whose step is to push, then, for each ref, what its outcome says; a
        round ends the turn but where a ref was refused because the remote moved, which fetches and replays at
        once."""
        for _ in range(common.ATTEMPTS):
            # A fetch that could not reach the remote ends no turn: the push is what says whether the remote is there.
            if fetching and self.fetched_now(at) is None:
                return
            try:
                with self.lock:
                    # Rule 388: a start, Try again and a new setting clear every outcome, also one a push in flight
                    # brought back meanwhile.
                    outcomes, since = ({} if every else dict(self.outcomes)), dict(self.since)
                found = take_in(outcomes, since)
            except (common.Refused, git.GitError) as refusal:
                self.ended(at, failure(str(refusal), url=self.url), {}, {}, None)
                return
            updates = found.to_push(every)
            with self.lock:
                if at != self.round:
                    return
                # Only what the taking in cleared leaves, so that a Try again meanwhile keeps the outcomes it cleared.
                self.problems = dict(found.problems)
                self.outcomes = {ref: outcome for ref, outcome in self.outcomes.items() if found.outcomes.get(ref) == outcome}
                if updates:
                    self.pushing = at
            if not updates:
                if every:
                    self.ended(at, Outcome(common.now(), True, 0, [], None), {}, updates, found)
                return
            pushed_now = pushed(state.path(), REMOTE, updates, TIMEOUT, self.stop, "the push")
            if pushed_now is None:
                return
            if not self.ended(at, *pushed_now, updates, found):
                return
            fetching, every = True, False
        # Rule 397: the rounds ran out while the remote kept moving; the next turn, after the pause of a turn, goes on.
        with self.lock:
            if at == self.round:
                self.exhausted = time.monotonic()

    def fetched_now(self, at: int) -> bool | None:
        """Rule 386: one fetch, stopped after TIMEOUT seconds, when the server ends or sets the remote anew; its
        outcome kept for the view, and a fetch that reached the remote clears every outcome of a push that could not
        reach it. Answers whether it reached the remote, and None where the turn ends, as for a fetch stopped on
        purpose or a setting changed meanwhile."""
        begun = time.monotonic()
        with self.lock:
            self.fetched_at = begun
        try:
            fetch(TIMEOUT, self.stop)
            error = None
        except git.Stopped as stopped:
            if stopped.seconds is None:
                return None
            error = f"the fetch did not end within {stopped.seconds:g} seconds, so it was stopped"
        except (git.GitError, OSError) as failed:
            error = unsecret(str(failed), self.url)
        with self.lock:
            if at != self.round:
                return None
            self.fetched = Fetched(common.now(), error is None, error, took(begun))
            if error is None:
                self.outcomes = {ref: outcome for ref, outcome in self.outcomes.items() if outcome != model.UNREACHABLE}
        return error is None

    def ended(self, at: int, outcome: Outcome, taken: dict[str, str], updates: Mapping[str, str], found: Synced | None) -> bool:
        """Rule 388: what a push of the updates, from the local tips found read, ended in: the refs the remote took
        recorded accepted, each ref's outcome kept while the local tips stay those found read, every ref of a push that
        failed as a whole unable to reach the remote; the outcome said, unless the setting changed meanwhile. Answers
        whether a ref was refused because the remote moved, after which the turn fetches and replays at once; where
        none was, the turn ends here, in the step that says its outcome, so that a view that reads the outcome reads no
        push going."""
        with self.lock:
            current = at == self.round
        if current and taken:
            try:
                actions.accepted(taken)
            except (common.Refused, git.GitError) as refusal:
                LOG.warning("the pusher could not record what the remote took: %s", unsecret(str(refusal), self.url))
        with self.lock:
            if at != self.round:
                return False
            moved = False
            if found is not None:
                ends = {ref: model.ACCEPTED for ref in taken} | {ref: outcome_of("!", why) for ref, why in outcome.refused}
                if outcome.error is not None:
                    ends |= dict.fromkeys(updates, model.UNREACHABLE)
                self.outcomes = {ref: end for ref, end in {**self.outcomes, **ends}.items() if end != model.ACCEPTED}
                self.since = dict(found.tips)
                moved = model.MOVED in ends.values()
            # A turn that cannot start says so once, so that its digest moves only when its words do.
            if found is not None or self.last is None or self.last.ok or self.last.refused or self.last.error != outcome.error:
                self.last = outcome
            if not moved and self.pushing == at:
                self.pushing = None
            return moved


PUSHER = Pusher()


# Rule 408: how the name of the folder a join builds beside its place starts, which no name of a state repository
# fits, so that no list of them holds it; the name of the state repository and the process id follow, each after a
# dot, which no name holds, then what tempfile draws.
JOINING = ".join."
# Rule 401: the folder on main whose files name the instance that took each letter.
INSTANCES = "instances/"


def join(name: str, url: str) -> tuple[str, str | None]:
    """Rules 401 and 408: makes the state repository NAME on this machine from the remote at URL, in an order that a
    second run of the same join finishes after a stop at any point: the folder first, built whole beside its place
    and renamed into it; then NAME current; the letter last. A run that finds the folder of NAME from the same URL
    with its letter pending goes on from there. Refused before the folder is made, leaving nothing, for a name of no
    state repository, a folder of NAME from another URL or with its letter taken, and a URL that is the origin of a
    product of the current state repository, where one can be read; nothing of another state repository is written,
    and no line names the URL with its credentials. It first
    takes away what earlier joins of NAME that no process runs any more left beside its place. Answers the letter and
    the state repository that was current before where this run made another one current, else None."""
    if name == common.DEFAULT_REPOSITORY or not common.REPOSITORY_NAME.fullmatch(name):
        raise common.Refused(f"{name} is no name of a state repository: a to z, digits and single hyphens, at most 40 characters, and not default")
    try:
        checked(url)
    except common.Refused as refusal:
        raise type(refusal)(scrubbed(str(refusal), url)) from None
    try:
        old: str | None = common.current()
    except common.Refused:
        old = None
    folder = common.repository_dir(name)
    swept(folder.parent, name)
    if common.is_repository(name):
        instance = rejoined(folder, name, url)
    else:
        try:
            cat: issues.Catalog | None = issues.catalog(state.read(), stamps=False)
        except (common.Refused, git.GitError):
            cat = None
        product = None if cat is None else origin_of(url, cat)
        if product is not None:
            raise common.Refused(f"{issues.without_secrets(url)} is the origin of product {product}, which holds code, and no state repository")
        instance = installed(folder, name, url)
    made = old != name
    if made:
        common.make_current(name)
    return taken_letter(folder, name, url, instance), old if made else None


def scrubbed(words: str, *urls: str | None) -> str:
    """Words that may name the URLs, as git's do, with every part of each that issues.without_secrets leaves out, its
    user and password, its query and its fragment, taken out wherever they stand."""
    for url in urls:
        if url is None or not issues.SCHEME.match(url):
            continue
        parts = urlsplit(url)
        userinfo = parts.netloc.rpartition("@")[0]
        for secret in (f"{userinfo}@" if userinfo else "", f"?{parts.query}" if parts.query else "", f"#{parts.fragment}" if parts.fragment else ""):
            if secret:
                words = words.replace(secret, "")
    return words


def swept(parent: Path, name: str) -> None:
    """Rule 408: takes away each folder that a join of NAME built beside its place and left, as one killed before its
    rename does, where the process its name holds runs no more; a folder of a process that still runs is another
    join's at work, and stays."""
    try:
        entries = list(parent.iterdir())
    except OSError:
        return
    prefix = f"{JOINING}{name}."
    for entry in entries:
        pid = entry.name.removeprefix(prefix).partition(".")[0]
        if entry.name.startswith(prefix) and pid.isdigit() and not running(int(pid)):
            shutil.rmtree(entry, ignore_errors=True)


def running(pid: int) -> bool:
    """Whether a process of that id runs on this machine, as the signal 0 tells, which sends nothing."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def origin_of(url: str, cat: issues.Catalog) -> str | None:
    """Rules 112 and 408: the first product, by name, whose origin names the repository of the URL, compared as a
    review's product is found from its clone's remotes, or None."""
    return next((thing.name for thing in issues.by_name(cat.things["product"]) if (origin := thing.value("origin")) is not None and issues.one_repository(url, origin)), None)


def rejoined(folder: Path, name: str, url: str) -> str:
    """Rule 408: the instance id of the folder of NAME that a join from the same URL left with its letter pending;
    refused for a folder of NAME from another URL, or with none, and for one whose letter is taken."""
    there = folder / "state.git"
    found = git.own_config(there, KEY) if git.is_repository(there) else None
    if found is None or not issues.one_repository(url, found):
        raise common.Refused(f"there is a state repository {name} on this machine already, " + ("with no remote" if found is None else f"from {issues.without_secrets(found)}"))
    letter = common.letter_of(folder)
    if letter.pending is None:
        held = f"as instance {letter.letter}" if letter.letter else "with ids of digits"
        raise common.Refused(f"{name} is joined already from {issues.without_secrets(url)}, {held}; coduck state switch {name} makes it current")
    return letter.pending


def installed(folder: Path, name: str, url: str) -> str:
    """Rule 408: the folder of NAME, built whole in a folder of its own beside its place: a bare state.git with the
    settings of a state repository and the remote as given, the remote fetched and taken in, and the letter pending
    with a new instance id; made durable, renamed into place and its parent made durable, so that the pending
    identity is on the disk before any letter is asked for. Refused, leaving nothing, where git cannot fetch the URL,
    where the remote holds no state repository this version reads, and where another join installed the folder of
    NAME first. Answers the instance id."""
    shown = issues.without_secrets(url)
    made_durably(folder.parent)
    building = Path(tempfile.mkdtemp(dir=folder.parent, prefix=f"{JOINING}{name}.{os.getpid()}."))
    try:
        there = building / "state.git"
        git.init_bare(there)
        for key, value in (*state.SETTINGS.items(), (KEY, url)):
            git.set_config(there, key, value)
        with common.located(building):
            try:
                fetch(TIMEOUT)
            except git.GitError as error:
                raise common.Refused(f"nothing was joined: git could not fetch {shown}: {scrubbed(str(error), url)}") from None
            why = unreadable(there)
            if why is not None:
                raise common.Refused(f"nothing was joined: {shown} holds no state repository this version reads: {why}")
            take_in()
        instance = secrets.token_hex(16)
        for done in (there / "config", there):
            synced(done)
        common.durably_written(building / common.LETTER, f"{common.PENDING} {instance}\n")
        try:
            os.rename(building, folder)
        except OSError:
            if not os.path.lexists(folder):
                raise
            raise common.Refused(f"nothing was joined: another join made {name} meanwhile; run coduck state join {name} {shown} again to finish it") from None
        synced(folder.parent)
        return instance
    finally:
        shutil.rmtree(building, ignore_errors=True)


def made_durably(folder: Path) -> None:
    """Makes the folder with every folder on its way that is missing, each made durable in the folder above it."""
    missing = []
    here = folder
    while not here.is_dir():
        missing.append(here)
        here = here.parent
    folder.mkdir(parents=True, exist_ok=True)
    for made in reversed(missing):
        synced(made.parent)


def synced(where: Path) -> None:
    """An fsync of the file or the folder."""
    handle = os.open(where, os.O_RDONLY)
    try:
        os.fsync(handle)
    finally:
        os.close(handle)


def unreadable(there: Path) -> str | None:
    """Rules 90 and 408: why the remote's main, as the last fetch brought it, holds no state repository this version
    reads, or None where it holds one."""
    tip = git.ref_commit(there, actions.incoming_of(state.MAIN))
    if tip is None:
        return "it has no branch main"
    found = git.files_at(there, tip, ["format"])["format"]
    if not isinstance(found, bytes):
        return "its main holds no file format"
    held = found.decode(errors="replace")
    if not state.NUMBER.fullmatch(held):
        return f"the file format of its main holds {held!r}, which is no format"
    if int(held) != state.FORMAT:
        return f"its main is in format {int(held)}, and this version reads format {state.FORMAT} alone"
    return None


def taken_letter(folder: Path, name: str, url: str, instance: str) -> str:
    """Rule 401: takes the letter of this instance and writes it into the folder's letter: the one whose file on the
    remote's main holds the instance's id, as a stop after an accepted push leaves it, else the first of b to z that
    main holds no file of under instances/ and that no product, project or issue there has as the letters of its id,
    by one commit, make instance LETTER, on the remote's main as the last fetch saw it, pushed straight there, outside
    the log and moving no ref here. Each round first fetches, checks what came and takes it in, so that an accepted
    push is taken in and found, the last one too, and one refused because main moved is thrown away and made again
    on what came in, at most common.ATTEMPTS times. Stops in the words of the commands' rule 465, the folder kept with
    its letter pending and nothing of the fetch taken in, where the remote cannot be reached, holds a main this version
    does not read or one that starts at another first commit than the one taken in here, since two state repositories
    are never brought together, refuses the push otherwise, or has no letter left; its words name neither the URL
    given nor the one the folder keeps with their credentials."""
    shown = issues.without_secrets(url)
    there = folder / "state.git"
    kept = git.own_config(there, KEY)

    def stopped(words: str) -> common.Refused:
        return common.Refused(f"the join of {name} stopped before it took its letter: {scrubbed(words, url, kept)}; run coduck state join {name} {shown} again to finish it")

    with common.located(folder):
        for tried in range(common.ATTEMPTS + 1):
            try:
                fetch(TIMEOUT)
            except git.GitError as error:
                raise stopped(str(error)) from None
            why = unreadable(there)
            if why is not None:
                raise stopped(f"{shown} holds no state repository this version reads: {why}")
            tip = git.ref_commit(there, actions.incoming_of(state.MAIN))
            local = git.ref_commit(there, state.MAIN)
            if tip is None or (local is not None and git.root_commit(there, local) != git.root_commit(there, tip)):
                raise stopped(f"{shown} holds another state repository than the one {name} was joined from")
            try:
                take_in()
            except (common.Refused, git.GitError) as error:
                raise stopped(str(error)) from None
            files = git.files_at(there, tip, [INSTANCES + letter for letter in common.LETTERS])
            own = next((letter for letter in common.LETTERS if isinstance(data := files[INSTANCES + letter], bytes) and instance_in(data) == instance), None)
            if own is not None:
                common.durably_written(folder / common.LETTER, f"{own}\n")
                return own
            if tried == common.ATTEMPTS:
                break
            cat = issues.catalog(state.snapshot_at(there, tip), stamps=False)
            used = {ident.rstrip("0123456789") for kind in issues.KINDS for held in cat.taken[kind] if (ident := issues.id_of(held)) is not None}
            free = next((letter for letter in common.LETTERS if files[INSTANCES + letter] is None and letter not in used), None)
            if free is None:
                raise stopped(f"every letter from b to z is taken at {shown}")
            try:
                found = git.push(there, REMOTE, {state.MAIN: letter_commit(there, tip, free, instance)}, timeout=TIMEOUT)
            except git.GitError as error:
                raise stopped(str(error)) from None
            flag, summary = found[state.MAIN]
            if outcome_of(flag, summary) == model.DECLINED:
                raise stopped(summary)
    raise stopped(f"main moved at {shown} at each of {common.ATTEMPTS} tries")


def instance_in(data: bytes) -> str | None:
    """Rule 401: the instance id that a file under instances/ holds, on its line id."""
    for line in data.decode(errors="replace").splitlines():
        key, _, value = line.partition(": ")
        if key == "id":
            return value
    return None


def letter_commit(there: Path, tip: str, letter: str, instance: str) -> str:
    """Rule 401: the commit make instance LETTER on the remote's main as the last fetch saw it, which adds
    instances/LETTER holding the instance's id and the time, written for neither side."""
    (blob,) = git.hash_blobs(there, [f"id: {instance}\nat: {actions.committed_at()}\n".encode()])
    tree = git.tree_with(there, tip, {INSTANCES + letter: blob})
    return git.commit_tree(there, tree, [tip], state.message(f"make instance {letter}", state.MAKER), state.MAKER.name)
