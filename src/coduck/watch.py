"""The watch of issues, projects and reviews, rules 203 to 210, 595 and 596: one line of JSON for each change of an
issue, a project or a review that the filters keep, as it happens, read from the refs of the state repository that
moved, within a quarter of a second of a write of CoDuck's and within three seconds of one by hand: main, the comments
refs of issues and the review refs. A change of an issue is a commit on main that changed its file, or a commit on its
comments ref; a change of a project is a commit on main that changed its file, its comments being watched by no kind;
a change of a review is a commit on its ref that wait counts as news. The watch writes nothing, reads the state
repository alone, and runs until it is interrupted or its output is closed."""

from __future__ import annotations

import errno
import heapq
import json
import os
import select
import sys
import time
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TextIO

from coduck import actions, assets, common, git, issues, review
from coduck import state as store

# Seconds between two reads of the signal of a change, and after which the refs are looked at though it held, for a
# ref moved by hand, rule 423; both read at each turn so that a test can set them.
PAUSE = 0.25
FALLBACK = 3.0
# The kinds a watch takes with -k, named as their things, rules 518 and 596.
KINDS = ("issue", "project", "review")
# The kinds whose file on main is watched, in the order of their lines of one commit, rule 595.
FILED = ("issue", "project")
ISSUE_COMMENTS = f"{issues.COMMENTS}issues/"
# The first words of the commits on a comments ref that name an action on a thread, rules 392 and 612.
COMMENT_EVENTS = ("comment", "reply", "resolve", "reopen", "mirror", "receive", "edit")
# The actions of a review that are on one thread: a new thread, named comment by the command, and those that name one.
THREADED = frozenset({"thread", "comment", *(kind for kind, needed in review.FIELDS.items() if "thread" in needed)})
# What a watch whose output was closed answers, and one that was interrupted, rule 203.
CLOSED = 0
INTERRUPTED = 130


@dataclass(frozen=True)
class Filters:
    """Rules 204, 208, 209 and 596: the kinds watched, issues, projects and reviews; the products, projects and labels
    a thing must have, by their full names, none for a filter not given; the name whose own changes are left out, None
    to print them too; and the time, in seconds since the epoch, from which the changes before now are printed first,
    None to start from now."""

    kinds: frozenset[str] = frozenset(KINDS)
    products: frozenset[str] = frozenset()
    projects: frozenset[str] = frozenset()
    labels: frozenset[str] = frozenset()
    caller: str | None = None
    since: int | None = None


@dataclass(frozen=True)
class Commit:
    """A commit that a watched ref gained: the ref's full name, the commit's id, its author, its author time in
    seconds since the epoch, its whole message, and each path it changed as (status letter, path), on main only those
    of issues, of projects and of attached files."""

    ref: str
    sha: str
    author: str
    at: int
    message: str
    paths: tuple[tuple[str, str], ...]


def tips(where: Path | None) -> dict[str, str]:
    """The commit each watched ref points at, by its full name, from one listing of the refs, the reviews of both
    families among them, rule 343; none without a state repository."""
    return {} if where is None else git.refs(where, store.MAIN, ISSUE_COMMENTS, *store.REVIEW_PREFIXES)


def log_of(where: Path, ref: str, old: str | None, new: str) -> list[Commit]:
    """The commits of the ref's line of first parents up to new that old does not reach, or all of them without old,
    oldest first, from one git log; those of main that changed a file of an issue or of a project, or an attached
    file, each with those files, a merge by what it changed against its first parent, so that a change a merge brought
    in is told once, as the merge's, and the commits of the line it merged are told not at all, rules 206 and 595."""
    found = git.line_log(where, new, [*(issues.FOLDERS[kind] for kind in FILED), assets.ROOT] if ref == store.MAIN else [], old)
    return [Commit(ref, sha, author, at, message, tuple(paths)) for sha, author, at, message, paths in reversed(found)]


def merged(logs: list[list[Commit]]) -> list[Commit]:
    """The commits of the logs, each oldest first, in one order of their times, each log's own order kept, those of
    one time in the order of the logs."""
    return list(heapq.merge(*logs, key=lambda commit: commit.at))


def in_order(refs: Mapping[str, str]) -> list[tuple[str, str]]:
    """The refs with their commits, main first, then the others by name."""
    return sorted(refs.items(), key=lambda item: (item[0] != store.MAIN, item[0]))


def changes(where: Path, before: Mapping[str, str], after: Mapping[str, str]) -> list[Commit]:
    """Rule 209: the new commits of each ref that moved from before to after, oldest first, a new ref with all of its
    commits; a ref that is gone gains none."""
    return merged([log_of(where, ref, before.get(ref), sha) for ref, sha in in_order(after) if before.get(ref) != sha])


def since(where: Path, when: int, held: Mapping[str, str]) -> list[Commit]:
    """Rule 209: the commits of each ref, as held gives it, whose time is when or later, by their times, oldest first,
    those of one time by the order of the refs and then of their ancestry; a time out of the order of ancestry, as a
    commit by hand can have, takes its place by its time, so that a session that starts again with the at of the last
    line it read misses no change."""
    found = [(commit.at, place, step, commit) for place, (ref, sha) in enumerate(in_order(held)) for step, commit in enumerate(log_of(where, ref, None, sha)) if commit.at >= when]
    return [commit for *_, commit in sorted(found, key=lambda entry: entry[:3])]


@dataclass
class Seen:
    """Rule 394: the ref and the action id of each commit the watch read whose entry may still be in the log of
    actions, so that a commit a replay made again is read once, and the ids of the entries the log held at the last
    look, with those the seeding counted as read after it, None where the log could not be read."""

    keys: set[tuple[str, str]] = field(default_factory=set)
    live: set[str] | None = None

    def look(self) -> None:
        """Before the refs are listed: forgets the commits whose entries had left the log by the look before, when
        the remote held them and the refs then listed held them too, so that no commit made again of them can come
        after; then reads which entries the log holds now."""
        if self.live is not None:
            self.keys = {key for key in self.keys if key[1] in self.live}
        log = actions.read()
        self.live = None if log.broken is not None else set(log.live())

    def seed(self, where: Path | None, held: Mapping[str, str]) -> None:
        """Rules 209 and 394: as the watch starts, after what -s prints, counts as read the action id of every commit
        that a ref it listed holds at its listed tip and the ref's copy, read now, lacks, so that a watch that starts
        from now, or from the time -s gives, tells none of them when a replay makes it again, also where a replay made
        it again and the remote took it after the refs were listed, its entry gone from the log by then; the next look
        keeps those ids, so that they are forgotten only from the look after one whose read of the log no longer held
        their entries."""
        if where is None or not held:
            return
        copies = git.refs(where, actions.FETCHED)
        if not copies:
            # With no copy nothing was ever sent or fetched, so no replay makes a commit again.
            return
        made: set[str] = set()
        for ref, tip in held.items():
            copy = copies.get(actions.copy_of(ref))
            if copy == tip:
                continue
            for _, _, message in git.line_of(where, tip, stop=copy):
                if (action := actions.action_in(message)) is not None:
                    self.keys.add((ref, action))
                    made.add(action)
        if self.live is not None:
            self.live |= made


def unseen(commits: list[Commit], seen: Seen) -> list[Commit]:
    """Rule 394: the commits the watch has not read yet, adding the ref and the action id of each to seen: none that
    a replay made again, whose ref and action id it read before, and none of an entry that changed nothing, as a part
    a replay found to change nothing makes; a commit with no Action, as one made by hand, is never one made again and
    is read as ever."""
    found = []
    for commit in commits:
        action = common.trailers(commit.message).get("Action")
        if action is not None:
            if (commit.ref, action) in seen.keys or (commit.ref != store.MAIN and not commit.paths):
                continue
            seen.keys.add((commit.ref, action))
        found.append(commit)
    return found


def subject_of(message: str) -> str:
    return message.partition("\n")[0]


def thread_of(commit: Commit) -> str | None:
    """The thread whose log the commit changed, another than the conversation where a message's mark of needs input
    changed the conversation beside it; None where it changed none."""
    changed = sorted(path.removeprefix("threads/").removesuffix(".jsonl") for _, path in commit.paths if path.startswith("threads/") and path.endswith(".jsonl"))
    others = [tid for tid in changed if tid != review.CONVERSATION]
    return others[0] if others else (changed[0] if changed else None)


def action_of(commit: Commit) -> str | None:
    """Rule 206: the action a commit on main names, the first word of its subject, when CoDuck wrote it, which records
    its side or its version in its trailers; None for a commit made by hand."""
    word = subject_of(commit.message).partition(" ")[0]
    named = common.trailers(commit.message)
    return word if word in store.ACTIONS and ("Role" in named or "Coduck" in named) else None


def issue_fields(cat: issues.Catalog, name: str) -> tuple[dict, list[str]]:
    """Rules 205 and 210: an issue's state, product and labels as the catalog holds it, null where its file is gone or
    cannot be read, and its projects, rule 178."""
    thing = cat.things["issue"].get(name)
    projects = list(cat.boards_of.get(name, []))
    if thing is None or not thing.usable:
        return {"state": None, "product": None, "labels": None}, projects
    return {"state": thing.value("state"), "product": thing.value("product"), "labels": thing.items("labels")}, projects


def project_fields(cat: issues.Catalog, name: str) -> tuple[dict, list[str]]:
    """Rules 595 and 596: a project's state, product and labels as the catalog holds it, null where its file is gone
    or cannot be read, and the project itself as the one project it is in."""
    thing = cat.things["project"].get(name)
    if thing is None or not thing.usable:
        return {"state": None, "product": None, "labels": None}, [name]
    return {"state": thing.value("state"), "product": thing.value("product"), "labels": thing.items("labels")}, [name]


def review_fields(where: Path, cat: issues.Catalog, name: str) -> tuple[dict, list[str]]:
    """Rules 205 and 210: a review's status as its ref records it, its product and its labels, null where this
    version cannot read it or its ref is gone, and its projects, rule 121."""
    tip, summary = cat.tips.get(name), cat.reviews.get(name)
    projects = issues.all_projects_of(cat, name)
    if tip is None or summary is None:
        return {"status": None, "product": None, "labels": None}, projects
    record = review.records_of(where, {name: tip})[name]
    try:
        status = review.recorded_status(where, tip, record) if isinstance(record, dict) else None
    except (KeyError, TypeError, ValueError, AttributeError, IndexError, RecursionError):
        # The readers of a review trust what format 8 holds; one that a hand broke has no status here, rule 210.
        status = None
    product, labels = summary["product"], summary["labels"]
    named = isinstance(labels, list) and all(isinstance(label, str) for label in labels)
    return {"status": status, "product": product if isinstance(product, str) else None, "labels": list(labels) if named else None}, projects


def kept(filters: Filters, fields: dict, projects: list[str]) -> bool:
    """Rule 204: whether a thing as it is after the change passes every filter given: one of the products named, one
    of the projects named, and every label named."""
    if filters.products and fields["product"] not in filters.products:
        return False
    if filters.projects and filters.projects.isdisjoint(projects):
        return False
    return not filters.labels or (fields["labels"] is not None and filters.labels <= set(fields["labels"]))


def line(commit: Commit, kind: str, name: str, event: str | None, extra: dict, fields: dict) -> dict:
    """Rule 205: the object of one line: the fields of the change, then extra, those of its event alone, then the
    thing's fields after it."""
    named = common.trailers(commit.message)
    by = review.poster(commit.author, commit.message)
    return {"at": common.iso(commit.at), "kind": kind, "name": name, "event": event, **extra, "by": by, "role": named.get("Role"), "commit": commit.sha, "subject": subject_of(commit.message), **fields}


def lines(where: Path, commits: list[Commit], filters: Filters) -> Iterator[dict]:
    """Rules 204 to 208, 272, 595 and 596: the line of each change among the commits that the filters keep, in their
    order, those of a commit on main for each issue it changed in the order of names, then for each project it changed
    in the order of names, and then for each file it added to an issue or a review in the order of paths, read against
    the catalog of the state repository as it is now."""
    cat = issues.current()
    reviews: dict[str, tuple[dict, list[str]]] = {}

    def fields_of(kind: str, name: str) -> tuple[dict, list[str]]:
        if kind == "issue":
            return issue_fields(cat, name)
        if kind == "project":
            return project_fields(cat, name)
        if name not in reviews:
            reviews[name] = review_fields(where, cat, name)
        return reviews[name]

    for commit in commits:
        if filters.caller is not None and review.poster(commit.author, commit.message) == filters.caller:
            continue
        if commit.ref == store.MAIN:
            changed = {found for _, path in commit.paths if (found := issues.thing_of(path)) is not None}
            for kind in (kind for kind in FILED if kind in filters.kinds):
                for name in sorted((name for of, name in changed if of == kind), key=issues.order):
                    fields, projects = fields_of(kind, name)
                    if kept(filters, fields, projects):
                        yield line(commit, kind, name, "file", {"action": action_of(commit)}, fields)
            for folder, name, file in attached_in(commit):
                kind = assets.FOLDERS[folder]
                if kind not in filters.kinds:
                    continue
                fields, projects = fields_of(kind, name)
                if kept(filters, fields, projects):
                    yield line(commit, kind, name, "attach", {"asset": assets.address(folder, name, file)}, fields)
        elif commit.ref.startswith(ISSUE_COMMENTS):
            word = subject_of(commit.message).partition(" ")[0]
            if "issue" not in filters.kinds or word in review.NO_NEWS:
                continue
            name = commit.ref.removeprefix(ISSUE_COMMENTS)
            fields, projects = issue_fields(cat, name)
            if kept(filters, fields, projects):
                yield line(commit, "issue", name, word if word in COMMENT_EVENTS else None, {"thread": thread_of(commit)}, fields)
        else:
            word = subject_of(commit.message).partition(" ")[0]
            if "review" not in filters.kinds or word in review.NO_NEWS:
                continue
            name = store.review_name(commit.ref) or commit.ref
            fields, projects = fields_of("review", name)
            if kept(filters, fields, projects):
                yield line(commit, "review", name, word, {"thread": thread_of(commit)} if word in THREADED else {}, fields)


def attached_in(commit: Commit) -> list[tuple[str, str, str]]:
    """Rules 272 and 347: each file the commit on main added to the folder of an issue or a review of either family,
    as its folder, the thing's name and the file, in the order of paths; a file it changed is none."""
    added = [owner for status, path in sorted(commit.paths, key=lambda change: change[1]) if status == "A" and (owner := assets.owner_of(path)) is not None]
    return [owner for owner in added if owner[0] in ("issues", "reviews", assets.BRANCHES)]


def closed(out: TextIO) -> bool:
    """Whether the output is closed: a stream closed here, or a pipe, socket or terminal whose other side has gone,
    which the system tells without a write."""
    if out.closed:
        return True
    try:
        number = out.fileno()
    except (OSError, ValueError):
        return False
    if sys.platform == "darwin":
        return hung_up(number)
    poller = select.poll()
    poller.register(number, 0)
    return any(events & (select.POLLERR | select.POLLHUP | select.POLLNVAL) for _, events in poller.poll(0))


if sys.platform == "darwin":

    def hung_up(number: int) -> bool:
        """A descriptor that is closed is closed. Otherwise kqueue's write filter says that the other side went with
        its end of file flag, since poll says nothing of a pipe on macOS; it answers the null device with an error,
        which is no end."""
        try:
            os.fstat(number)
        except OSError as error:
            return error.errno == errno.EBADF
        queue = select.kqueue()
        try:
            asked = select.kevent(number, filter=select.KQ_FILTER_WRITE, flags=select.KQ_EV_ADD | select.KQ_EV_ONESHOT)
            return any(event.flags & select.KQ_EV_EOF for event in queue.control([asked], 1, 0))
        finally:
            queue.close()


def told(out: TextIO, found: Iterator[dict]) -> bool:
    """Writes each line as one object of JSON, flushed at once; False once the output is closed."""
    try:
        for each in found:
            out.write(json.dumps(each, ensure_ascii=False) + "\n")
            out.flush()
    except BrokenPipeError:
        # What the stream still buffers would fail again when the interpreter flushes it on its way out.
        os.dup2(os.open(os.devnull, os.O_WRONLY), out.fileno())
        return False
    except ValueError:
        return False
    return True


def run(filters: Filters, out: TextIO) -> int:
    """Rules 203, 209 and 423: prints the lines of the changes since filters.since, when it gives a time, then of each
    change as it happens, until it is interrupted, which answers 130, or its output is closed, which answers 0. It
    reads the signal of a change every PAUSE seconds and looks at the refs when it moved, and every FALLBACK seconds
    for a ref moved by hand. A state repository that cannot be read is refused as a read refuses it; one that is not
    there yet is watched for."""
    try:
        # Read before the refs, so that a write this value misses moved its ref after they were listed.
        moved, looked = common.signalled(), time.monotonic()
        where = store.repository()
        seen = Seen()
        seen.look()
        held = tips(where)
        if where is not None and filters.since is not None and not told(out, lines(where, unseen(since(where, filters.since, held), seen), filters)):
            return CLOSED
        seen.seed(where, held)
        while not closed(out):
            time.sleep(PAUSE)
            signalled = common.signalled()
            if signalled == moved and time.monotonic() - looked < FALLBACK:
                continue
            moved, looked = signalled, time.monotonic()
            where = where or store.repository()
            seen.look()
            now = tips(where)
            if where is not None and now != held and not told(out, lines(where, unseen(changes(where, held, now), seen), filters)):
                return CLOSED
            held = now
        return CLOSED
    except KeyboardInterrupt:
        return INTERRUPTED
