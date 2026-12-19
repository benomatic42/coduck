"""Rules 785 to 790: coduck gh sync watch, which runs until it is stopped and makes a sync run of a sync config for
issues in CoDuck whenever something changed.

It makes a sync run as it starts, for a change of a local issue that the sync config syncs, for a change of the
board of the project of a project sync, at every poll of GitHub, and at once when a choice for an open item is
recorded from another process; the writes of the sync itself start none, but for a comment it brings in (787). It
writes without asking, and never makes the first creates of a sync config, which need one sync run that the user
agreed to (785). For a sync config for files it is refused (786). It prints a line for each step as it ends and for
each open item as it arises, and with -j each entry of the sync log as it is written (788). An open item does not
stop it; it ends with 1 once it can no longer work and with 130 on an interrupt, and works on the state repository
that was current when it started (789). Where another sync run goes it waits for its turn (790).

The watch runs in the child Python of tests/ghfixtures.py, with no pause after a write and the seconds between two
polls that a test gives, against the stand-in for GitHub of tests/ghapi.py; no test reaches GitHub."""

from __future__ import annotations

import json
import os
import select
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Generator, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import pytest

import ghfixtures as gh
import ghsyncfixtures as gs
import repositoryfixtures as rp
import statefixtures as sf
import system
from coduck import syncdb
from conftest import environment

PRODUCT, REPO = gs.PRODUCT, gs.REPO
NAME = "work"
STORE = "coduck:default"
FIRST, SECOND = f"{REPO}#1", f"{REPO}#2"
# The seconds a sync run of the watch may take to start and to end: each request starts a stand-in, and a loaded
# machine is slow.
WAIT = 90
# The seconds in which a watch that had a reason to start a sync run would have started it: it reads the signal of a
# change four times a second and looks at the refs every three seconds.
QUIET = 5
# The seconds between two polls of a watch that is to start no sync run for a poll while a test goes.
NEVER = 3600
INTERRUPTED = 130
KILLED = -9
NO_GH = "coduck: coduck gh sync watch runs gh, GitHub's command line program, which is not on the PATH; install it from https://cli.github.com and log in with gh auth login\n"
NOT_AGREED = "coduck: no sync run of the sync config work was agreed to yet, so coduck gh sync watch creates no issue on either side; run coduck gh sync run work and answer its question with yes, or run coduck gh sync run -y work\n"
CLOSED = "coduck: the output of coduck gh sync watch was closed, so it ended\n"
RETIRED = "coduck: the sync config work is retired, and no sync run is made for it any more; coduck gh sync list lists the sync configs\n"
# The seconds between two polls of a watch whose test counts on a poll that comes no sooner.
SLOW = 5
# The project of a project sync, and the GitHub Project it is synced with.
BOARD, ON_GITHUB = "1-search", "orgs/acme/projects/1"
# What the stand-in takes the queries of GraphQL for, which read alone.
QUERIES = ("statuses", "project", "items", "items-of", "update-times")
# The fields of a line of watch -j: the sync config, and those of an entry of the sync log as log -j gives it.
FIELDS = ["config", "at", "run", "digest", "step", "step_id", "local", "github", "attribute", "from", "to", "login", "result", "answer"]
# What holds the lock of a sync run until a line comes on its standard input.
HOLDER = "import sys\nfrom coduck import syncdb\nwith syncdb.lock(False):\n    print('held', flush=True)\n    sys.stdin.readline()\n"


@pytest.fixture
def sync(tmp_path: Path) -> gs.Sync:
    return gs.started(tmp_path)


def issue(title: str, state: str = "todo", text: str | None = None, **fields: str | Sequence[str] | None) -> str:
    """The file of an issue of the product of the tests."""
    return sf.issue(title, product=PRODUCT, state=state, text=text, **fields)


TWO = {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date", text="Newest first.")}


def started(sync: gs.Sync, isolated, issues: dict[str, str], config: str | None = None) -> Path:
    """A state repository with the issues given, the repository of the tests on GitHub where it is not there yet,
    and the smallest sync config of the two, or the one given, registered as NAME; answers the state repository."""
    store = gs.seeded(isolated, issues)
    if REPO not in sync.github.holds()["repos"]:
        sync.github.repo(REPO)
    sync.registered(NAME, gs.coduck_config() if config is None else config)
    return store


def agreed(sync: gs.Sync, cwd: Path) -> None:
    """One sync run that the user agreed to beforehand, which leaves nothing: every issue of a sync set has its
    counterpart after it."""
    ran = sync.run(cwd, "gh", "sync", "run", "-y", NAME, timeout=WAIT)
    assert ran.status == 0, (ran.status, ran.out, ran.err)


def cut_off_at_its_create(sync: gs.Sync, cwd: Path) -> None:
    """One sync run that the user agreed to beforehand and that is killed after GitHub took its create and before
    it read the answer, so that the step of the create stays open and nobody knows whether GitHub made the twin."""
    sync.github.cut("create", "after")
    ran = sync.run(cwd, "gh", "sync", "run", "-y", NAME, timeout=WAIT)
    assert ran.status == KILLED, (ran.status, ran.out, ran.err)


def synced(sync: gs.Sync, isolated, cwd: Path, issues: dict[str, str] = TWO) -> Path:
    """A state repository whose issues each have a twin, made by one sync run that the user agreed to."""
    store = started(sync, isolated, issues)
    agreed(sync, cwd)
    return store


def project_synced(sync: gs.Sync, isolated) -> Path:
    """A state repository with the two issues and two projects, and a project sync of the first project with a
    GitHub Project, registered as NAME with coduck gh sync new; answers the state repository."""
    store = gs.seeded(isolated, TWO)
    sf.hand_commit(store, {f"projects/{BOARD}.md": sf.project("Search", product=PRODUCT), "projects/2-export.md": sf.project("Export", product=PRODUCT)}, when=None)
    sync.github.repo(REPO)
    sync.github.project(ON_GITHUB, "Search")
    sync.registered(NAME, f'format = 1\n\n[project.coduck]\nproject = "{BOARD}"\n\n[project.github]\nproject = "{ON_GITHUB}"\ncreate_in = "{REPO}"\n')
    return store


@contextmanager
def lock_held() -> Generator[None]:
    """Holds the lock of a sync run in another process for as long as the block goes."""
    holder = subprocess.Popen([sys.executable, "-c", HOLDER], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout is not None and holder.stdout.readline() == "held\n"
        yield
    finally:
        holder.communicate("\n", timeout=30)


def text_of(store: Path, name: str) -> str:
    return sf.file_at(store, f"issues/{name}.md")


def edited(store: Path, name: str, text: str) -> None:
    """Changes the file of a local issue as a person does, by a commit on main of the state repository."""
    sf.hand_commit(store, {f"issues/{name}.md": text}, when=None)


def writes(github: gh.GitHub, since: int = 0) -> list[str]:
    """The requests that came to the stand-in after the first `since` and that are no reads, each as what the
    stand-in took it for with the address of its issue."""
    return [f"{one.op} {one.address}" for one in github.requests()[since:] if one.method != "GET" and one.op not in QUERIES]


def read[T](what: Callable[[syncdb.Db], T]) -> T:
    """What the database of the GitHub sync holds, read through a connection of the test's own."""
    db = syncdb.Db()
    try:
        return what(db)
    finally:
        db.close()


def runs() -> list[int]:
    """The exit status of each sync run of NAME that ended, in their order."""
    return read(lambda db: [row["status"] for row in db.connection.execute("SELECT status FROM runs WHERE config = ? AND ended IS NOT NULL ORDER BY run", (NAME,))])


def ended(count: int, timeout: float = WAIT) -> list[int]:
    """Waits until NAME has made that many sync runs that ended; answers the exit status of each that did."""
    deadline = time.monotonic() + timeout
    while len(found := runs()) < count and time.monotonic() < deadline:
        time.sleep(0.1)
    assert len(found) >= count, f"{len(found)} sync runs of {NAME} ended within {timeout} seconds, not {count}"
    return found


def pairs() -> dict[str, str]:
    return read(lambda db: {pair.local: pair.twin for pair in db.pairs(STORE)})


def open_items() -> list[tuple[str, str | None, str | None, str | None]]:
    return read(lambda db: [(item["kind"], item["local"], item["github"], item["attribute"]) for item in db.open_items(NAME)])


def logged(since: int = 0) -> list[dict]:
    """The entries of the sync log of NAME after the first `since`, as the database holds them."""
    return read(lambda db: db.log(NAME))[since:]


def lock_is_free() -> bool:
    try:
        with syncdb.lock(False):
            return True
    except syncdb.Busy:
        return False


@dataclass(frozen=True)
class Ended:
    status: int
    out: str
    err: str


class Watching:
    """A running watch in a process group of its own. What it prints on standard output is read a line at a time and
    never without a bound; what it says on standard error goes to a file."""

    def __init__(self, sync: gs.Sync, cwd: Path, said: Path, args: Sequence[object], poll: float) -> None:
        self.said = said
        with said.open("wb") as err:
            command = gh.syncing("gh", "sync", "watch", *args, POLL_SECONDS=poll)
            self.proc = subprocess.Popen(command, cwd=cwd, env=environment({**sync.stand_in.env()}), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=err, start_new_session=True)
        self.buffer = b""
        self.closed = False

    def line(self, timeout: float = WAIT) -> str | None:
        """The next line as it was printed, without its line end, or None when none came within the timeout or the
        watch ended first."""
        assert self.proc.stdout is not None
        deadline = time.monotonic() + timeout
        while b"\n" not in self.buffer:
            left = deadline - time.monotonic()
            if self.closed or left <= 0:
                return None
            ready, _, _ = select.select([self.proc.stdout], [], [], left)
            if ready:
                chunk = os.read(self.proc.stdout.fileno(), 65536)
                self.buffer += chunk
                self.closed = not chunk
        text, _, self.buffer = self.buffer.partition(b"\n")
        return text.decode()

    def take(self, count: int, timeout: float = WAIT) -> list[str]:
        """The next lines, that many: a watch that prints fewer in time fails the test with what it said."""
        found = []
        for _ in range(count):
            text = self.line(timeout)
            assert text is not None, f"the watch printed {found} and no line more within {timeout} seconds; it said {self.err()!r}"
            found.append(text)
        return found

    def until(self, word: str, timeout: float = WAIT) -> str:
        """The next line that holds the word, the lines before it read and left out."""
        deadline = time.monotonic() + timeout
        passed = []
        while (text := self.line(max(deadline - time.monotonic(), 0))) is not None:
            if word in text:
                return text
            passed.append(text)
        raise AssertionError(f"the watch printed {passed} and no line with {word!r} within {timeout} seconds; it said {self.err()!r}")

    def more(self, seconds: float = QUIET) -> list[str]:
        """Every line that comes within the seconds given."""
        found = []
        deadline = time.monotonic() + seconds
        while (text := self.line(max(deadline - time.monotonic(), 0))) is not None:
            found.append(text)
        return found

    def err(self) -> str:
        return self.said.read_text()

    def says(self, timeout: float = WAIT) -> str:
        """What the watch said on standard error, read once it holds a whole line or the timeout has passed."""
        deadline = time.monotonic() + timeout
        while not self.err().endswith("\n") and time.monotonic() < deadline:
            time.sleep(0.1)
        return self.err()

    def goes(self) -> bool:
        return self.proc.poll() is None

    def ends(self, timeout: float = WAIT) -> Ended:
        """How the watch ended by itself, with what it printed that was not read yet."""
        status = self.proc.wait(timeout=timeout)
        rest = "".join(f"{line}\n" for line in self.more(5))
        return Ended(status, rest, self.err())

    def interrupt(self) -> Ended:
        """Interrupts the watch alone, as a signal to its process and not to its group, and answers how it ended."""
        self.proc.send_signal(signal.SIGINT)
        return self.ends()

    def stop(self) -> None:
        for sig in (signal.SIGINT, signal.SIGKILL):
            try:
                os.killpg(self.proc.pid, sig)
            except ProcessLookupError:
                break
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                continue
        if self.proc.stdout is not None:
            self.proc.stdout.close()


def group_left(group: int, timeout: float = 10) -> list[int]:
    """The processes of the group that still run once the timeout has passed, a zombie counting as gone."""
    deadline = time.monotonic() + timeout
    while True:
        found = system.group_members(group)
        if not found or time.monotonic() > deadline:
            return found
        time.sleep(0.1)


@pytest.fixture
def watch(sync, tmp_path) -> Iterator[Callable[..., Watching]]:
    """Starts a watch of NAME with the options given and the seconds between two polls, by default so many that no
    poll comes while a test goes. After the test every watch is ended with all of its group, and the lock of a sync
    run is free."""
    going: list[Watching] = []

    def start(*options: str, poll: float = NEVER) -> Watching:
        running = Watching(sync, tmp_path, tmp_path / f"watch-{len(going)}.err", (*options, NAME), poll)
        going.append(running)
        return running

    yield start
    for running in going:
        running.stop()
    assert {running.proc.pid: group_left(running.proc.pid) for running in going} == {running.proc.pid: [] for running in going}
    assert lock_is_free()


def taken(local: str, attribute: str, side: str) -> None:
    """Records the choice of a side for an open item of one sync attribute, from the test's own process, which is
    another than the watch's: what coduck gh sync take records."""
    read(lambda db: db.wait(STORE, local, attribute, "take", side, None))


def tried_again(local: str) -> None:
    """Records that what failed for good for a pair is tried again, from the test's own process: what coduck gh sync
    retry records."""
    read(lambda db: db.wait(STORE, local, None, "retry", None, None))


def log_json(sync: gs.Sync, cwd: Path) -> list[dict]:
    """The entries that coduck gh sync log -j gives for NAME."""
    ran = sync.run(cwd, "gh", "sync", "log", "-j", NAME)
    assert ran.status == 0, ran.err
    return json.loads(ran.out)["entries"]


def log_lines(sync: gs.Sync, cwd: Path) -> list[str]:
    """The lines that coduck gh sync log prints for NAME, one for each entry."""
    ran = sync.run(cwd, "gh", "sync", "log", NAME)
    assert ran.status == 0, ran.err
    return ran.out.splitlines()


# Rule 785: the first creates.


def test_watch_makes_no_create_before_a_sync_run_was_agreed_to(sync, isolated, watch, tmp_path):
    """A sync config that no sync run was agreed to: the watch creates nothing on either side, neither a twin for a
    local issue nor a local issue for an issue on GitHub, at its first sync run and at a later one, and says so once.
    A sync run that printed its plan where nobody could answer is no agreement. What needs no create is written: a
    pair that a twin field makes by hand is merged. Each of these sync runs ends with 3, as one that leaves creates
    for a later sync run, so that coduck gh sync show says that something is left."""
    sync.github.repo(REPO)
    arriving = sync.github.issue(REPO, "Search is slow")
    paired = sync.github.issue(REPO, "Sort by date", status="Todo")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date", twin=paired)})
    unasked = sync.run(tmp_path, "gh", "sync", "run", NAME)
    before = sorted(sf.files_at(store))

    running = watch()
    first = ended(1)
    sync.run(tmp_path, "issue", "set", "2-sort-by-date", "title", "Sort by day")
    second = ended(2)
    stopped = running.interrupt()

    assert (unasked.status, first, second) == (3, [3], [3, 3])
    assert (stopped.status, stopped.err) == (INTERRUPTED, NOT_AGREED)
    assert (sorted(sf.files_at(store)), pairs(), writes(sync.github)) == (before, {"2-sort-by-date": paired}, [f"update {paired}"])
    assert (sync.github.state_of(paired)["title"], arriving in pairs().values()) == ("Sort by day", False)
    assert [entry["step"] for entry in logged() if entry["step"].startswith("create")] == []


def test_watch_creates_once_a_sync_run_was_agreed_to(sync, isolated, watch, tmp_path):
    """After one sync run that the user agreed to, the same watch creates by itself and says nothing of it: a local
    issue that comes into the sync set gets its twin at once, and an issue that a colleague opens on GitHub gets
    its local issue at the next poll."""
    store = synced(sync, isolated, tmp_path, {"1-fold-accents": issue("Fold accents")})

    running = watch(poll=1)
    ended(1 + 1)
    edited(store, "2-sort-by-date", issue("Sort by date"))
    twin = running.until("create-github")
    arriving = sync.github.issue(REPO, "Search is slow", status="Todo")
    local = running.until("create-local")
    stopped = running.interrupt()

    assert ("2-sort-by-date" in twin, arriving in local) == (True, True)
    assert pairs() == {"1-fold-accents": FIRST, "2-sort-by-date": SECOND, "3-search-is-slow": arriving}
    assert (sync.github.state_of(SECOND)["title"], text_of(store, "3-search-is-slow")) == ("Sort by date", issue("Search is slow", twin=arriving))
    assert (stopped.status, stopped.err) == (INTERRUPTED, "")


def test_a_watch_that_goes_creates_once_a_sync_run_is_agreed_to(sync, isolated, watch, tmp_path):
    """The agreement can come while the watch goes: a watch that started on a sync config that no sync run was
    agreed to holds its creates back, and once coduck gh sync run was agreed to from another terminal, the same
    watch creates the twin of a local issue that comes into the sync set, with no start anew."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})

    running = watch()
    held_back = ended(1)
    agreed(sync, tmp_path)
    edited(store, "2-sort-by-date", issue("Sort by date"))
    twin = running.until("create-github")
    stopped = running.interrupt()

    assert (held_back, "2-sort-by-date" in twin) == ([3], True)
    assert (pairs(), sync.github.state_of(SECOND)["title"]) == ({"1-fold-accents": FIRST, "2-sort-by-date": SECOND}, "Sort by date")
    assert (stopped.status, stopped.err) == (INTERRUPTED, NOT_AGREED)


# Rule 786: files.


def test_watch_is_refused_for_a_sync_config_for_files(sync, isolated, watch, tmp_path):
    """A sync config for files has no watch: the command is refused, with exit 1 and words that say what to do in
    its place, and it asks GitHub nothing and makes no sync run."""
    folder = tmp_path / "issues"
    folder.mkdir()
    (folder / "1-fold.md").write_text(sf.thing([("state", "todo")], "Fold accents", None))
    sync.github.repo(REPO)
    sync.registered("files", gs.files_config(folder))
    asked = len(sync.github.requests())

    refused = [sync.run(tmp_path, "gh", "sync", "watch", *options, "files") for options in ((), ("-j",))]

    words = "coduck: coduck gh sync watch is for issues in CoDuck, and the sync config files syncs files; run coduck gh sync run files at an interval, as from a timer, or from a watcher of the files\n"
    assert [sf.outcome(one) for one in refused] == [(1, "", words)] * 2
    assert (sync.github.requests()[asked:], read(lambda db: db.log("files")), sf.main(sf.state_path(isolated))) == ([], [], None)


def test_watch_is_refused_for_a_name_that_is_no_sync_config_and_for_one_that_is_retired(sync, isolated, tmp_path):
    """The watch takes its sync config as a sync run does: a name that is not registered and a sync config that is
    retired are refused, with exit 1."""
    started(sync, isolated, TWO)
    retired = sync.run(tmp_path, "gh", "sync", "retire", NAME)

    refused = [sync.run(tmp_path, "gh", "sync", "watch", name) for name in ("nowhere", NAME)]

    assert retired.status == 0
    assert [sf.outcome(one) for one in refused] == [
        (1, "", "coduck: there is no sync config nowhere; coduck gh sync list lists them\n"),
        (1, "", RETIRED),
    ]


# Rule 787: what starts a sync run.


def test_a_change_of_a_local_issue_that_is_synced_starts_a_sync_run(sync, isolated, watch, note, tmp_path):
    """The watch makes one sync run as it starts. A change of a local issue of the sync set then starts one at
    once, with no poll, which carries the change to GitHub; so does a comment on such an issue, and a change that
    brings an issue into the sync set, which gets its twin. A change of an issue that the sync config does not
    sync, here one in the inbox with no twin, starts none, and neither does a comment on it."""
    store = synced(sync, isolated, tmp_path, TWO | {"3-crash-on-paste": issue("Crash on paste", "inbox")})

    running = watch()
    at_start = ended(1 + 1)
    sync.run(tmp_path, "issue", "set", "1-fold-accents", "title", "Fold accents and case")
    changed = ended(3)
    sync.run(tmp_path, "issue", "comment", "2-sort-by-date", note("Newest first, or oldest?"))
    commented = ended(4)
    sync.run(tmp_path, "issue", "set", "3-crash-on-paste", "title", "Crash on every paste")
    sync.run(tmp_path, "issue", "comment", "3-crash-on-paste", note("On every paste?"))
    running.more()
    left_alone = runs()
    sync.run(tmp_path, "issue", "set", "3-crash-on-paste", "state", "todo")
    taken_on = ended(5)

    third = f"{REPO}#3"
    assert (at_start, changed, commented, left_alone, taken_on) == ([0] * 2, [0] * 3, [0] * 4, [0] * 4, [0] * 5)
    assert (sync.github.state_of(FIRST)["title"], sync.github.state_of(third)["title"]) == ("Fold accents and case", "Crash on every paste")
    assert (pairs(), f"twin: {third}\n" in text_of(store, "3-crash-on-paste")) == ({"1-fold-accents": FIRST, "2-sort-by-date": SECOND, "3-crash-on-paste": third}, True)
    assert running.goes()


def test_a_change_of_an_issue_that_only_another_sync_config_syncs_starts_no_sync_run(sync, isolated, watch, tmp_path):
    """Two sync configs of one state repository share its pairs cache and its choices, and each syncs a product of
    its own. A change of an issue of the other product, which has a twin and a pair there, starts no sync run of
    this sync config, and neither does a choice that is recorded for it. A change of an issue of its own then
    starts one."""
    theirs, elsewhere = "2-web", "acme/web"
    gs.seeded(isolated, TWO | {"3-shrink-images": sf.issue("Shrink images", product=theirs, state="todo")}, {PRODUCT: sf.product("Work"), theirs: sf.product("Web")})
    sync.github.repo(REPO)
    sync.github.repo(elsewhere)
    sync.registered(NAME, gs.coduck_config())
    sync.registered("web", gs.coduck_config(theirs, elsewhere))
    agreed(sync, tmp_path)
    other = sync.run(tmp_path, "gh", "sync", "run", "-y", "web", timeout=WAIT)

    running = watch()
    ended(1 + 1)
    sync.run(tmp_path, "issue", "set", "3-shrink-images", "title", "Shrink every image")
    taken("3-shrink-images", "title", "local")
    running.more()
    left_alone = runs()
    sync.run(tmp_path, "issue", "set", "1-fold-accents", "title", "Fold accents and case")
    own = ended(3)

    assert (other.status, pairs()) == (0, {"1-fold-accents": FIRST, "2-sort-by-date": SECOND, "3-shrink-images": f"{elsewhere}#1"})
    assert (left_alone, own) == ([0] * 2, [0] * 3)
    assert (sync.github.state_of(FIRST)["title"], sync.github.state_of(f"{elsewhere}#1")["title"]) == ("Fold accents and case", "Shrink images")
    assert running.goes()


def test_a_poll_starts_a_sync_run(sync, isolated, watch, tmp_path):
    """With no change on this machine the watch makes a sync run at every poll: what a colleague changed on GitHub
    arrives in the local issue, and the sync runs go on after it."""
    store = synced(sync, isolated, tmp_path)

    running = watch(poll=1)
    ended(1 + 2)
    sync.github.edit(SECOND, body="Newest first, then by title.")
    pulled = running.take(1)
    polls = len(ended(len(runs()) + 2))

    assert ("write-local" in pulled[0] and "2-sort-by-date" in pulled[0], polls >= 5) == (True, True)
    assert text_of(store, "2-sort-by-date") == issue("Sort by date", text="Newest first, then by title.", twin=SECOND)
    assert running.goes()


def test_the_writes_of_a_sync_run_start_no_other(sync, isolated, watch, tmp_path):
    """What the sync writes into CoDuck it writes under its own name, and the watch leaves those changes out: a sync
    run that wrote a local issue is followed by no second one. Counted in the runs of the sync config: one as the
    watch started, one for the local change, and none for the commit that this one made."""
    store = synced(sync, isolated, tmp_path)

    running = watch()
    ended(1 + 1)
    sync.github.edit(SECOND, title="Sort by day")
    sync.run(tmp_path, "issue", "set", "1-fold-accents", "title", "Fold accents and case")
    ended(3)
    running.more()

    assert runs() == [0, 0, 0]
    assert (text_of(store, "2-sort-by-date"), sync.github.state_of(FIRST)["title"]) == (issue("Sort by day", text="Newest first.", twin=SECOND), "Fold accents and case")
    assert sf.log(store)[0].author_name == "gh-sync"
    assert running.goes()


def test_a_choice_for_an_open_item_starts_a_sync_run_at_once(sync, isolated, watch, tmp_path):
    """A conflict is left open by the watch. When the choice of a side is recorded from another process, as coduck
    gh sync take records it, the watch makes a sync run for it at once, with no change of an issue and no poll,
    which writes the side taken to the other one; and a retry that is recorded starts a sync run as well."""
    store = synced(sync, isolated, tmp_path)
    sync.github.edit(FIRST, title="Fold accents and case")
    edited(store, "1-fold-accents", issue("Fold all accents", twin=FIRST))

    running = watch()
    conflict = ended(1 + 1)
    left_open = open_items()
    taken("1-fold-accents", "title", "local")
    settled = ended(3)
    held = sync.github.state_of(FIRST)["title"]
    tried_again("1-fold-accents")
    again = ended(4)

    assert (conflict, left_open) == ([0, 3], [("conflict", "1-fold-accents", FIRST, "title")])
    assert (settled[-1], held, open_items()) == (0, "Fold all accents", [])
    assert (len(again), running.goes()) == (4, True)


def test_a_change_of_the_board_of_a_project_sync_starts_a_sync_run(sync, isolated, watch, tmp_path):
    """The watch of a project sync hears that an issue was put onto the board of its project or taken off it: a
    sync run starts at once, with no poll. A change of the board of another project starts none. No sync run of the
    sync config was agreed to, so the sync run that finds an issue on the board holds its twin back and ends with
    3."""
    project_synced(sync, isolated)

    running = watch()
    at_start = ended(1)
    sync.run(tmp_path, "project", "add", "2-export", "issues", "2-sort-by-date")
    running.more()
    elsewhere = runs()
    sync.run(tmp_path, "project", "add", BOARD, "issues", "1-fold-accents")
    put_on = ended(2)
    sync.run(tmp_path, "project", "remove", BOARD, "issues", "1-fold-accents")
    taken_off = ended(3)

    assert (at_start, elsewhere, put_on, taken_off) == ([0], [0], [0, 3], [0, 3, 0])
    assert running.goes()


def test_a_comment_that_the_sync_brings_in_starts_one_more_sync_run(sync, isolated, watch, tmp_path):
    """A comment of a colleague on GitHub is written into CoDuck under the login of its author, so the watch hears
    of it as of anyone's change: it starts exactly one more sync run, which writes nothing."""
    store = started(sync, isolated, TWO, gs.coduck_config(more='[sync]\nfields = ["title", "text", "state", "labels", "comments"]\n'))
    agreed(sync, tmp_path)

    running = watch()
    ended(1 + 1)
    sync.github.comment(FIRST, "Does it fold a cedilla?", by="colleague")
    edited(store, "2-sort-by-date", issue("Sort by date", text="Newest first.", labels=["search"], twin=SECOND))
    ended(4)
    running.more()

    assert (runs(), [entry["step"] for entry in logged() if entry["run"] == 4]) == ([0] * 4, [])
    assert sf.comment_tip(store, "issues", "1-fold-accents") is not None


def test_watch_creates_after_a_sync_run_given_y_whose_plan_held_nothing_to_write(sync, isolated, watch, tmp_path):
    """Rule 828: a sync run that was given -y is the agreement to the first creates of its sync config, also where
    its plan held nothing to write. A watch that starts after it says nothing of an agreement that is missing, and
    creates by itself: here the twin of an issue that comes into the sync set while the watch goes. The help of
    watch says that such a sync run is the agreement."""
    store = started(sync, isolated, {})
    given = sync.run(tmp_path, "gh", "sync", "run", "-y", NAME, timeout=WAIT)

    running = watch()
    ended(1 + 1)
    edited(store, "1-fold-accents", issue("Fold accents"))
    created = running.until("create-github  done")
    ended(3)
    stopped = running.interrupt()
    helped = " ".join(sync.run(tmp_path, "gh", "sync", "watch", "-h").out.split())

    assert (given.status, "nothing to write" in given.out) == (0, True)
    assert created.endswith(f"create-github  done  1-fold-accents  {FIRST}")
    assert (stopped.status, stopped.err) == (INTERRUPTED, "")
    assert (pairs(), text_of(store, "1-fold-accents"), runs()) == ({"1-fold-accents": FIRST}, issue("Fold accents", twin=FIRST), [0] * 3)
    assert "A sync run that was given -y is that agreement also where its plan held nothing to write" in helped


# Rule 788: what the watch prints.


def test_watch_prints_a_line_for_each_step_as_it_ends_and_for_each_open_item_as_it_arises(sync, isolated, watch, tmp_path):
    """The watch prints nothing for a sync run that had nothing to do. For each step that a sync run takes it
    prints one line once the step ended, the line that coduck gh sync log prints for the entry that ended it, and
    for each open item one line when it arises and none while it stays: here a title carried to GitHub, then a
    conflict, and then a text carried while the conflict waits."""
    store = synced(sync, isolated, tmp_path)
    before = len(logged())

    running = watch()
    ended(1 + 1)
    sync.run(tmp_path, "issue", "set", "1-fold-accents", "title", "Fold accents and case")
    pushed = running.take(1)
    ended(3)
    sync.github.edit(SECOND, title="Sort by day")
    edited(store, "2-sort-by-date", issue("Sort by time", text="Newest first.", twin=SECOND))
    conflict = running.take(2)
    edited(store, "1-fold-accents", issue("Fold accents and case", text="Also a cedilla.", twin=FIRST))
    carried = running.take(1)
    ended(5)
    stopped = running.interrupt()

    entries = logged(before)
    done = [line for line, entry in zip(log_lines(sync, tmp_path)[before:], entries, strict=True) if entry["result"] in ("done", "failed")]
    assert [(entry["step"], entry["result"]) for entry in entries] == [("write-github", "begun"), ("write-github", "done"), ("conflict", "done"), ("write-github", "begun"), ("write-github", "done")]
    assert pushed == [f'{entries[1]["at"]}  run 3  step {entries[1]["step_id"]}  write-github  done  1-fold-accents  {FIRST}  title: "Fold accents" to "Fold accents and case"']
    assert conflict == [done[1], f"open item  conflict  2-sort-by-date  {SECOND}  title"]
    assert [*pushed, conflict[0], *carried] == done
    assert (stopped.status, stopped.out, stopped.err) == (INTERRUPTED, "", "")
    assert open_items() == [("conflict", "2-sort-by-date", SECOND, "title")]


def test_watch_j_prints_each_entry_of_the_sync_log_as_it_is_written(sync, isolated, watch, tmp_path):
    """With -j the watch prints one JSON object on a line for each entry of the sync log that its sync runs write,
    each once and in the order they were written: the entry as coduck gh sync log -j gives it, with the sync config.
    It prints nothing else: no line for a sync run that had nothing to do, and none for an open item beyond its
    entry."""
    store = synced(sync, isolated, tmp_path)
    before = len(logged())

    running = watch("-j")
    ended(1 + 1)
    sync.run(tmp_path, "issue", "set", "1-fold-accents", "title", "Fold accents and case")
    pushed = running.take(2)
    ended(3)
    sync.github.edit(SECOND, title="Sort by day")
    edited(store, "2-sort-by-date", issue("Sort by time", text="Newest first.", twin=SECOND))
    conflict = running.take(1)
    stopped = running.interrupt()

    printed = [json.loads(line) for line in (*pushed, *conflict)]
    assert [list(entry) for entry in printed] == [FIELDS] * 3
    assert printed == [{"config": NAME, **entry} for entry in log_json(sync, tmp_path)[before:]]
    assert [(entry["step"], entry["result"], entry["local"], entry["attribute"]) for entry in printed] == [("write-github", "begun", "1-fold-accents", "title"), ("write-github", "done", "1-fold-accents", "title"), ("conflict", "done", "2-sort-by-date", "title")]
    assert (printed[1]["from"], printed[1]["to"], printed[1]["login"]) == ("Fold accents", "Fold accents and case", gh.LOGIN)
    assert (stopped.status, stopped.out, stopped.err) == (INTERRUPTED, "", "")


def test_watch_names_an_issue_status_as_log_does(sync, isolated, watch, tmp_path):
    """Rule 820: the sync knows an issue status by its id, and the sync log keeps that id. The watch gives the state
    of a write to GitHub as coduck gh sync log does, by the name of the issue status: with -j in from and to of each
    entry of the step, and else in the line of the entry that ended it."""
    store = synced(sync, isolated, tmp_path)
    before = len(logged())

    following = watch("-j")
    ended(1 + 1)
    edited(store, "1-fold-accents", issue("Fold accents", "in progress", twin=FIRST))
    printed = [json.loads(line) for line in following.take(2)]
    ended(3)
    in_json = following.interrupt()
    running = watch()
    ended(4)
    edited(store, "2-sort-by-date", issue("Sort by date", "in progress", text="Newest first.", twin=SECOND))
    line = running.take(1)
    ended(5)
    in_text = running.interrupt()

    entries = logged(before)
    assert [(entry["step"], entry["attribute"], entry["before"], entry["after"]) for entry in entries] == [("write-github", "state", "S_3", "S_4")] * 4
    assert printed == [{"config": NAME, **entry} for entry in log_json(sync, tmp_path)[before : before + 2]]
    assert [(entry["result"], entry["from"], entry["to"]) for entry in printed] == [("begun", "Todo", "In progress"), ("done", "Todo", "In progress")]
    assert line == [f"{entries[3]['at']}  run 5  step {entries[3]['step_id']}  write-github  done  2-sort-by-date  {SECOND}  state: Todo to In progress"]
    assert line == log_lines(sync, tmp_path)[before + 3 :]
    assert [(one.status, one.out, one.err) for one in (in_json, in_text)] == [(INTERRUPTED, "", "")] * 2


def test_watch_prints_the_line_of_a_step_that_failed_and_of_the_failure_that_stays(sync, isolated, watch, tmp_path):
    """A write that GitHub refuses for good ends its step as failed and leaves a failure that stays, an open item.
    The watch prints the line that coduck gh sync log prints for the entry that says failed, with what GitHub
    answered, and then the line of the open item. With -j it prints the two entries of such a step, the one that
    says begun and the one that says failed, and no line for the open item."""
    synced(sync, isolated, tmp_path)
    before = len(logged())

    running = watch()
    ended(1 + 1)
    sync.github.refuse("update", 422, "Validation Failed")
    sync.run(tmp_path, "issue", "set", "1-fold-accents", "title", "Fold accents and case")
    failed = running.take(2)
    in_text = running.interrupt()
    following = watch("-j")
    ended(4)
    sync.github.refuse("update", 422, "Validation Failed")
    sync.run(tmp_path, "issue", "set", "2-sort-by-date", "title", "Sort by day")
    printed = [json.loads(line) for line in following.take(2)]
    ended(5)
    in_json = following.interrupt()

    entries = logged(before)
    answer = "GitHub answered 422: Validation Failed"
    assert [(entry["step"], entry["result"], entry["local"]) for entry in entries] == [("write-github", "begun", "1-fold-accents"), ("write-github", "failed", "1-fold-accents"), ("write-github", "begun", "2-sort-by-date"), ("write-github", "failed", "2-sort-by-date")]
    assert failed == [f'{entries[1]["at"]}  run 3  step {entries[1]["step_id"]}  write-github  failed  1-fold-accents  {FIRST}  title: "Fold accents" to "Fold accents and case"  {answer}', f"open item  failure  1-fold-accents  {FIRST}  title"]
    assert failed[0] == log_lines(sync, tmp_path)[before + 1]
    assert printed == [{"config": NAME, **entry} for entry in log_json(sync, tmp_path)[before + 2 :]]
    assert [(entry["result"], entry["answer"]) for entry in printed] == [("begun", None), ("failed", answer)]
    assert [(one.status, one.out, one.err) for one in (in_text, in_json)] == [(INTERRUPTED, "", "")] * 2
    assert (runs()[2:], open_items()) == ([3] * 3, [("failure", "1-fold-accents", FIRST, "title"), ("failure", "2-sort-by-date", SECOND, "title")])


# Rule 789: how the watch ends, and what it works on.


def test_watch_ends_with_130_on_an_interrupt(sync, isolated, watch, tmp_path):
    """An interrupt ends the watch with 130, as it ends coduck watch, with nothing said and nothing of it left
    running, and the lock of a sync run is free after it."""
    synced(sync, isolated, tmp_path)

    running = watch()
    ended(1 + 1)
    stopped = running.interrupt()

    assert (stopped.status, stopped.out, stopped.err) == (INTERRUPTED, "", "")
    assert (group_left(running.proc.pid), lock_is_free()) == ([], True)


def test_an_open_item_does_not_stop_the_watch(sync, isolated, watch, tmp_path):
    """A sync run of the watch that leaves an open item ends as a sync run with 3, and the watch goes on: the next
    change of another issue is carried while the conflict waits."""
    store = synced(sync, isolated, tmp_path)
    sync.github.edit(FIRST, title="Fold accents and case")
    edited(store, "1-fold-accents", issue("Fold all accents", twin=FIRST))

    running = watch()
    conflict = ended(1 + 1)
    sync.run(tmp_path, "issue", "add", "2-sort-by-date", "labels", "search")
    carried = ended(3)

    assert (conflict, carried) == ([0, 3], [0, 3, 3])
    assert (sync.github.state_of(SECOND)["labels"], sync.github.state_of(FIRST)["title"], open_items()) == (["search"], "Fold accents and case", [("conflict", "1-fold-accents", FIRST, "title")])
    assert running.goes()


def test_watch_ends_with_1_once_gh_is_gone(sync, isolated, watch, tmp_path):
    """When gh is taken off the PATH while the watch goes, the watch ends with 1 before its next sync run, in the
    words of every command that runs gh without it."""
    store = synced(sync, isolated, tmp_path)

    running = watch()
    ended(1 + 1)
    sync.stand_in.program.rename(sync.stand_in.folder / "gh-away")
    edited(store, "1-fold-accents", issue("Fold accents and case", twin=FIRST))
    stopped = running.ends()

    assert (stopped.status, stopped.out, stopped.err) == (1, "", NO_GH)
    assert lock_is_free()


def test_watch_ends_with_1_once_gh_is_refused(sync, isolated, watch, tmp_path):
    """When GitHub refuses to show gh the repository of the sync config, a failure that stays, the watch ends with
    1 and says what GitHub answered."""
    store = synced(sync, isolated, tmp_path)

    running = watch()
    ended(1 + 1)
    sync.github.hide(REPO)
    edited(store, "1-fold-accents", issue("Fold accents and case", twin=FIRST))
    stopped = running.ends()

    assert (stopped.status, stopped.out, stopped.err) == (1, "", f"coduck: gh cannot reach {REPO} on GitHub, which answered 404: Not Found\n")


def test_watch_ends_with_1_once_its_output_is_closed(sync, isolated, watch, tmp_path):
    """A watch whose output was closed, as when the program that read it is gone, ends with 1 and says so, so that
    none goes on out of sight with nobody to read it."""
    synced(sync, isolated, tmp_path)

    running = watch()
    ended(1 + 1)
    assert running.proc.stdout is not None
    running.proc.stdout.close()
    status = running.proc.wait(timeout=WAIT)

    assert (status, running.err()) == (1, CLOSED)
    assert lock_is_free()


def test_watch_ends_with_1_once_its_output_is_closed_while_a_sync_run_goes(sync, isolated, watch, tmp_path):
    """A watch whose reader goes away while it makes a sync run finds its output closed at the line it prints
    then. It carries that sync run to its end, and then ends with 1 and says so, in place of going on out of sight.
    Here the watch has a change to carry, and its output is closed while the first request of its sync run waits
    for the stand-in for GitHub, which the test holds meanwhile."""
    synced(sync, isolated, tmp_path)
    sync.run(tmp_path, "issue", "set", "1-fold-accents", "title", "Fold accents and case")
    before = len(sync.stand_in.starts())
    with sync.github.changing():
        running = watch()
        deadline = time.monotonic() + WAIT
        while len(sync.stand_in.starts()) == before and time.monotonic() < deadline:
            time.sleep(0.1)
        asking = (len(sync.stand_in.starts()) > before, runs())
        assert running.proc.stdout is not None
        running.proc.stdout.close()
    status = running.proc.wait(timeout=WAIT)

    assert asking == (True, [0])
    assert (status, running.err()) == (1, CLOSED)
    assert (runs(), sync.github.state_of(FIRST)["title"], lock_is_free()) == ([0, 0], "Fold accents and case", True)


def test_watch_ends_with_1_once_the_product_is_gone(sync, isolated, watch, tmp_path):
    """When the product that the sync config names is no more, the watch ends with 1 at its next sync run and says
    so."""
    store = synced(sync, isolated, tmp_path)

    running = watch(poll=1)
    ended(1 + 1)
    sf.hand_commit(store, {f"products/{PRODUCT}.md": None}, when=None)
    stopped = running.ends()

    assert (stopped.status, stopped.out, stopped.err) == (1, "", f"coduck: the product {PRODUCT}, which the sync config work names, is not there any more\n")


def test_watch_ends_with_1_once_the_project_of_a_project_sync_is_gone(sync, isolated, watch, tmp_path):
    """When the project that a project sync names is no more, the watch ends with 1 at the sync run that the change
    starts and says so, after what it said as it started, since no sync run of this sync config was agreed to."""
    store = project_synced(sync, isolated)

    running = watch()
    ended(1)
    sf.hand_commit(store, {f"projects/{BOARD}.md": None}, when=None)
    stopped = running.ends()

    assert (stopped.status, stopped.out, stopped.err) == (1, "", f"{NOT_AGREED}coduck: the project {BOARD}, which the sync config work names, is not there any more\n")
    assert (runs(), lock_is_free()) == ([0], True)


def test_watch_ends_with_1_once_the_github_project_of_a_project_sync_is_gone(sync, isolated, watch, tmp_path):
    """When GitHub knows the GitHub Project of a project sync no more, a failure that stays, the watch ends with 1
    at its next sync run and says what GitHub answered."""
    project_synced(sync, isolated)

    running = watch()
    ended(1)
    with sync.github.changing() as hub:
        del hub["projects"][ON_GITHUB]
    sync.run(tmp_path, "project", "add", BOARD, "issues", "1-fold-accents")
    stopped = running.ends()

    assert (stopped.status, stopped.out, stopped.err) == (1, "", f"{NOT_AGREED}coduck: gh cannot reach {ON_GITHUB} on GitHub, which answered 404: Could not resolve to a ProjectV2 with the number 1.\n")
    assert (runs(), lock_is_free()) == ([0], True)


def test_watch_ends_with_1_once_its_sync_config_is_retired(sync, isolated, watch, tmp_path):
    """A sync config that is retired while its watch goes gets no sync run any more: the watch ends with 1 at its
    next one and says so."""
    synced(sync, isolated, tmp_path)

    running = watch(poll=1)
    ended(1 + 1)
    retired = sync.run(tmp_path, "gh", "sync", "retire", NAME)
    stopped = running.ends()

    assert retired.status == 0
    assert (stopped.status, stopped.out, stopped.err) == (1, "", RETIRED)


def test_watch_ends_with_1_once_gh_has_no_login(sync, isolated, watch, tmp_path):
    """Rule 827: a gh that has no login for GitHub is no failure that goes away, as a gh that did not reach GitHub
    is, so the watch does not wait it out. At the sync run that meets it the watch ends with 1, in the words that
    name gh auth login, and that sync run has no end. The help of watch says so, and no longer that a gh which is
    not logged in is waited out. Here gh loses its login while the watch goes."""
    synced(sync, isolated, tmp_path)
    logged_out = sync.stand_in.program.with_name("gh-without-login")
    logged_out.write_text(f"#!{sys.executable} -sS\nimport sys\nsys.stderr.write('To get started with GitHub CLI, please run:  gh auth login\\n')\nsys.exit(4)\n")
    logged_out.chmod(0o755)

    running = watch(poll=1)
    ended(1 + 1)
    os.replace(logged_out, sync.stand_in.program)
    stopped = running.ends()
    helped = " ".join(sync.run(tmp_path, "gh", "sync", "watch", "-h").out.split())

    assert (stopped.status, stopped.out, stopped.err) == (1, "", "coduck: gh is not logged in to GitHub, so it asked GitHub nothing: log in with gh auth login, and run this command again\n")
    assert (set(runs()), lock_is_free()) == ({0}, True)
    assert ("has no login for GitHub" in helped, "not logged in" in helped) == (True, False)


def test_watch_waits_out_a_failure_that_goes_away(sync, isolated, watch, tmp_path):
    """A gh that does not reach GitHub is a failure that goes away: the watch says so in one line, however many of
    its sync runs find it so, and starts no sync run before its next poll, also not for a change of a local issue
    that comes meanwhile, so that no request goes to GitHub between two polls. The sync run of the poll at which gh
    reaches GitHub again carries what changed in between. Here gh fails for the three tries of two sync runs."""
    synced(sync, isolated, tmp_path)

    running = watch(poll=SLOW)
    ended(1 + 1)
    before = len(sync.github.requests())
    sync.github.refuse("user", 0, "error connecting to api.github.com", times=2 * 3)
    sync.run(tmp_path, "issue", "set", "1-fold-accents", "title", "Fold accents and case")
    said = running.says().splitlines()
    sync.run(tmp_path, "issue", "set", "2-sort-by-date", "title", "Sort by day")
    carried = running.take(2)
    stopped = running.interrupt()

    asked = sync.github.requests()[before:]
    failed = [at for at, one in enumerate(asked) if one.status == 0]
    assert (len(said), said[0].startswith("coduck: gh cannot reach GitHub: "), "error connecting to api.github.com" in said[0]) == (1, True, True)
    assert said[0].endswith("; coduck gh sync watch goes on at its next poll")
    assert failed == list(range(failed[0], failed[0] + 2 * 3))
    assert [asked[at + 1].at - asked[at].at >= SLOW for at in (failed[2], failed[5])] == [True, True]
    assert (["write-github" in line for line in carried], sync.github.state_of(FIRST)["title"], sync.github.state_of(SECOND)["title"]) == ([True, True], "Fold accents and case", "Sort by day")
    assert (stopped.status, stopped.err.splitlines()) == (INTERRUPTED, said)


def test_watch_waits_out_a_create_in_doubt_that_cannot_be_looked_up_for_now(sync, isolated, watch, tmp_path):
    """A sync run that was cut off left a create without an answer, and a sync run is refused while gh cannot list
    the issues that its login created, to see whether GitHub made the twin. Where that list fails in a way that
    goes away, the watch says so in one line and makes no sync run before its next poll. The sync run of the poll
    at which the list comes finishes the step as any sync run does, with entries that hold that sync run: it takes
    the twin that GitHub made, so that one issue was created in all, and the watch prints the line of the entry
    that ends the step."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    cut_off_at_its_create(sync, tmp_path)
    before = len(sync.github.requests())
    sync.github.refuse("created", 500, "Server Error", times=3)

    running = watch(poll=SLOW)
    said = running.says().splitlines()
    taken_up = running.until("create-github")
    ended(1)
    stopped = running.interrupt()

    asked = sync.github.requests()[before:]
    unlisted = [at for at, one in enumerate(asked) if one.op == "created" and one.status == 500]
    creates = [(entry["step_id"], entry["run"], entry["result"]) for entry in logged() if entry["step"] == "create-github"]
    words = f"coduck: an earlier sync run began to create the twin of 1-fold-accents in {REPO} and got no answer, and gh cannot list the issues that {gh.LOGIN} created there to see whether GitHub made it: GitHub answered 500: Server Error"
    assert said == [f"{words}; coduck gh sync watch goes on at its next poll"]
    assert (len(unlisted), asked[unlisted[-1] + 1].at - asked[unlisted[-1]].at >= SLOW) == (3, True)
    assert creates == [(1, 1, "begun"), (1, 3, "answered"), (1, 3, "done")]
    assert taken_up == next(line for line in log_lines(sync, tmp_path) if "create-github  done" in line)
    assert (pairs(), text_of(store, "1-fold-accents"), sorted(sync.github.holds()["issues"])) == ({"1-fold-accents": FIRST}, issue("Fold accents", twin=FIRST), [FIRST])
    assert (stopped.status, stopped.err.splitlines()) == (INTERRUPTED, said)


def test_watch_ends_with_1_once_github_refuses_the_lookup_of_a_create_in_doubt(sync, isolated, watch, tmp_path):
    """Where GitHub refuses gh the list of the issues that its login created, a failure that stays, nobody can find
    out whether the create that an earlier sync run left without an answer made its twin. The watch ends with 1 and
    says what GitHub answered; the step stays open, for a sync run that can list them, and nothing is created."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    cut_off_at_its_create(sync, tmp_path)
    sync.github.refuse("created", 403, "Resource not accessible by personal access token")

    running = watch()
    stopped = running.ends()

    words = f"coduck: an earlier sync run began to create the twin of 1-fold-accents in {REPO} and got no answer, and gh cannot list the issues that {gh.LOGIN} created there to see whether GitHub made it: GitHub answered 403: Resource not accessible by personal access token\n"
    assert (stopped.status, stopped.out, stopped.err) == (1, "", words)
    assert [(entry["step"], entry["result"]) for entry in logged()] == [("create-github", "begun")]
    assert (pairs(), text_of(store, "1-fold-accents"), sorted(sync.github.holds()["issues"]), lock_is_free()) == ({}, issue("Fold accents"), [FIRST], True)


def test_watch_works_on_the_state_repository_it_started_on(sync, isolated, watch, tmp_path):
    """The watch works on the state repository that was current when it started, whatever becomes current later:
    after coduck state switch to another one, where a sync run of the sync config is refused, the watch still
    carries a change of an issue of the one it started on, and writes nothing into the other."""
    store = synced(sync, isolated, tmp_path)
    other = rp.made(isolated, "team", {f"products/{PRODUCT}.md": sf.product("Work"), "issues/1-fold-accents.md": issue("Fold accents")})

    running = watch()
    ended(1 + 1)
    switched = sync.run(tmp_path, "state", "switch", "team")
    refused = sync.run(tmp_path, "gh", "sync", "run", "-y", NAME)
    before = sf.main(other)
    edited(store, "1-fold-accents", issue("Fold accents and case", twin=FIRST))
    carried = ended(3)

    assert (switched.status, refused.status, rp.current(isolated)) == (0, 1, "team\n")
    assert (carried, sync.github.state_of(FIRST)["title"]) == ([0, 0, 0], "Fold accents and case")
    assert (sf.main(other), running.goes()) == (before, True)


# Rule 790: one sync run at a time.


def test_watch_waits_for_the_lock_of_a_sync_run(sync, isolated, watch, tmp_path):
    """While another sync run holds the lock, the watch is not refused: it waits, making no sync run and asking
    GitHub nothing, and makes its sync run once the lock is free. An interrupt while it waits ends it with 130."""
    synced(sync, isolated, tmp_path)
    before = len(sync.github.requests())
    with lock_held():
        running, interrupted = watch(), watch()
        waiting = (running.more(), runs(), running.goes(), len(sync.github.requests()))
        stopped = interrupted.interrupt()
    after = ended(1 + 1)

    assert waiting == ([], [0], True, before)
    assert (stopped.status, stopped.out, stopped.err) == (INTERRUPTED, "", "")
    assert (after, len(sync.github.requests()) > before, running.goes()) == ([0, 0], True, True)


def test_a_sync_config_retired_while_its_watch_waits_for_the_lock_gets_no_sync_run(sync, isolated, watch, tmp_path):
    """The watch takes its sync config as it is once it holds the lock, since the wait can be long: a sync config
    that is retired while its watch waits for another sync run to end gets no sync run once the lock is free, and
    the watch ends with 1, asking GitHub nothing."""
    synced(sync, isolated, tmp_path)
    before = len(sync.github.requests())
    with lock_held():
        running = watch()
        waiting = (running.more(), running.goes())
        retired = sync.run(tmp_path, "gh", "sync", "retire", NAME)
    stopped = running.ends()

    assert (waiting, retired.status) == (([], True), 0)
    assert (stopped.status, stopped.out, stopped.err) == (1, "", RETIRED)
    assert (runs(), len(sync.github.requests()), lock_is_free()) == ([0], before, True)


def test_between_two_sync_runs_of_the_watch_another_sync_run_goes_through(sync, isolated, watch, tmp_path):
    """The watch holds the lock only while it makes a sync run: while it waits for a change, a sync run of the user
    is not refused."""
    synced(sync, isolated, tmp_path)

    running = watch()
    ended(1 + 1)
    between = sync.run(tmp_path, "gh", "sync", "run", "-y", NAME, timeout=WAIT)

    assert (between.status, runs(), running.goes(), lock_is_free()) == (0, [0] * 3, True, True)
