"""Rules 203 to 210, 595 and 596: `coduck watch` prints one line of JSON for each change of an issue, a project or a
review that its filters keep, as it happens, until it is stopped: by an interrupt, with status 130, or by a closed
output, with status 0; a state repository it cannot read ends it with status 1. The events of an issue are the commits
on main that change its file and the commits on its comments ref; the one event of a project is a commit on main that
changes its file; those of a review are the commits on its ref that wait counts as news. The caller's own changes are
left out but with -a, -s first prints what happened since a time, and a thing that cannot be read is watched as far as
its refs say. It writes nothing."""

import json
import os
import re
import select
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import pytest

import gitfixtures as g
import remotefixtures as rf
import statefixtures as sf
import system
from conftest import AGENT, REVIEWER, environment
from statecases import F

# The seconds a line may take: the watch looks about once a second, and a loaded machine is slow.
WAIT = 20
WATCHER = "backlog-session"
SESSION = "fork-session"
ISSUE, OTHER = "2-split-the-parser", "10-keep-the-parser-small"
FILES = sf.PRODUCTS | {
    f"issues/{ISSUE}.md": sf.issue("Split the parser", state="todo", labels=["core"]),
    f"issues/{OTHER}.md": sf.issue("Keep the parser small", state="todo"),
}
# The git commands a watch may run each time it looks, held to catch it while one runs.
POLLED = ("for-each-ref", "rev-parse", "show-ref", "log", "rev-list", "cat-file", "ls-tree", "diff-tree", "show")
CREATED = re.compile(r"created issue (\S+), .*\n")


@dataclass(frozen=True)
class Ended:
    status: int
    rest: list[str]
    err: str


class Watch:
    """A running watch in a process group of its own, whose output is read a line at a time and never without a
    bound."""

    def __init__(self, command: list[str], cwd: Path, env: dict[str, str | None] | None) -> None:
        self.proc = subprocess.Popen(command, cwd=cwd, env=environment(env), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        self.buffer = b""
        self.closed = False

    def line(self, timeout: float = WAIT) -> str | None:
        """The next line as it was printed, its line end included, or None when none came within the timeout."""
        assert self.proc.stdout is not None
        deadline = time.monotonic() + timeout
        while b"\n" not in self.buffer:
            if self.closed:
                raise AssertionError(f"the watch ended with {self.proc.wait(timeout=WAIT)}: {self.error()}")
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            ready, _, _ = select.select([self.proc.stdout], [], [], left)
            if ready:
                chunk = os.read(self.proc.stdout.fileno(), 65536)
                self.buffer += chunk
                self.closed = not chunk
        text, _, self.buffer = self.buffer.partition(b"\n")
        return text.decode() + "\n"

    def next(self, timeout: float = WAIT) -> dict:
        text = self.line(timeout)
        assert text is not None, f"the watch printed no line within {timeout} seconds"
        return json.loads(text)

    def take(self, count: int) -> list[dict]:
        return [self.next() for _ in range(count)]

    def more(self, seconds: float) -> list[dict]:
        """Every line that comes within the seconds given."""
        found = []
        deadline = time.monotonic() + seconds
        while (text := self.line(max(deadline - time.monotonic(), 0))) is not None:
            found.append(json.loads(text))
        return found

    def error(self) -> str:
        assert self.proc.stderr is not None
        ready, _, _ = select.select([self.proc.stderr], [], [], 0)
        return os.read(self.proc.stderr.fileno(), 65536).decode() if ready else ""

    def interrupt(self) -> Ended:
        """Interrupts the watch alone, as a signal to its process and not to its group, and answers how it ended."""
        self.proc.send_signal(signal.SIGINT)
        status = self.proc.wait(timeout=WAIT)
        assert self.proc.stdout is not None
        deadline = time.monotonic() + WAIT
        while not self.closed:
            assert time.monotonic() < deadline, "the output of the watch stayed open after it ended"
            ready, _, _ = select.select([self.proc.stdout], [], [], 1)
            if ready:
                chunk = os.read(self.proc.stdout.fileno(), 65536)
                self.buffer += chunk
                self.closed = not chunk
        rest, self.buffer = self.buffer.decode().splitlines(keepends=True), b""
        return Ended(status, rest, self.error())

    def stop(self) -> None:
        for sig in (signal.SIGINT, signal.SIGKILL):
            try:
                os.killpg(self.proc.pid, sig)
            except ProcessLookupError:
                break
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                continue
        for stream in (self.proc.stdout, self.proc.stderr):
            if stream is not None:
                stream.close()


def group_left(group: int, timeout: float = 10) -> list[int]:
    """The processes of the group that still run once the timeout has passed, a zombie counting as gone."""
    deadline = time.monotonic() + timeout
    while True:
        found = system.group_members(group)
        if not found or time.monotonic() > deadline:
            return found
        time.sleep(0.1)


@pytest.fixture
def watch(coduck, tmp_path):
    """Starts a watch with the arguments given, in the test's folder; after the test, every watch is ended with all of
    its group."""
    started: list[Watch] = []

    def start(*args: str, env: dict[str, str | None] | None = None) -> Watch:
        running = Watch(coduck.command(*args), tmp_path, env)
        started.append(running)
        return running

    yield start
    for running in started:
        running.stop()
    assert {running.proc.pid: group_left(running.proc.pid) for running in started} == {running.proc.pid: [] for running in started}


def at(store: Path, rev: str) -> str:
    return sf.iso(g.author_time(store, rev))


def line(store: Path, rev: str, kind: str, name: str, event: str, by: str, role: str | None, **fields: object) -> dict:
    """The line of the commit rev points at now, of the kind and name given, with the fields given besides."""
    sha = g.commit_of(store, rev)
    subject = g.commit_info(store, sha).message.partition("\n")[0]
    return {"at": at(store, sha), "kind": kind, "name": name, "event": event, "by": by, "role": role, "commit": sha, "subject": subject, **fields}


def issue_line(store: Path, rev: str, name: str, event: str, by: str, role: str | None, state: str | None, labels: list[str] | None, product: str | None = "1-coduck", **fields: object) -> dict:
    return line(store, rev, "issue", name, event, by, role, state=state, product=product, labels=labels, **fields)


def project_line(store: Path, rev: str, name: str, by: str, role: str | None, state: str | None, labels: list[str] | None, product: str | None = "1-coduck", **fields: object) -> dict:
    return line(store, rev, "project", name, "file", by, role, state=state, product=product, labels=labels, **fields)


def review_line(store: Path, name: str, event: str, by: str, role: str, status: str | None, labels: list[str], **fields: object) -> dict:
    return line(store, g.review_ref(name), "review", name, event, by, role, status=status, product=sf.REVIEWED_PRODUCT, labels=labels, **fields)


def comments(name: str) -> str:
    return sf.comments_ref("issues", name)


def now() -> str:
    return sf.iso(int(time.time()))


def in_order(lines: list[dict]) -> list[dict]:
    """The lines in one order, for lines whose commits may share a second and so come in either order."""
    return sorted(lines, key=lambda found: (found["at"], found["kind"], found["name"], found["commit"]))


def test_a_comment_and_a_reply_on_an_issue_are_printed_as_they_happen(server, coduck, watch, isolated, note, tmp_path):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    tid = server.new_comment("issues", ISSUE, "Does the parser split at every heading?")
    running = watch("-n", WATCHER, "watch", "-s", at(store, comments(ISSUE)))

    def printed(event: str, by: str, role: str) -> tuple[dict, dict]:
        return running.next(), issue_line(store, comments(ISSUE), ISSUE, event, by, role, "todo", ["core"], thread=tid)

    seen = [printed("comment", REVIEWER, "reviewer")]
    coduck.ok(tmp_path, "issue", "reply", "2", tid, note("At the headings of level one alone."))
    seen.append(printed("reply", AGENT, "agent"))
    server.comment("issues", ISSUE, "resolve", thread=tid).expect_ok()
    seen.append(printed("resolve", REVIEWER, "reviewer"))
    coduck.ok(tmp_path, "issue", "reopen", "2", tid)
    seen.append(printed("reopen", AGENT, "agent"))
    coduck.ok(tmp_path, "-n", SESSION, "issue", "reply", "-w", "2", tid, note("Posted for the reviewer."))
    # A message posted for the reviewer is under the name it was posted through, as wait reads it.
    seen.append(printed("reply", SESSION, "reviewer"))
    ended = running.interrupt()

    assert [shown for shown, _ in seen] == [wanted for _, wanted in seen]
    assert (ended.status, ended.rest) == (130, [])


def test_a_change_of_an_issues_header_and_of_its_text_is_a_file_event_with_its_action(server, coduck, watch, isolated, note, tmp_path):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    server.put(f"/api/issues/{ISSUE}/title", {"value": "Split the parser at headings"}).expect_ok()
    running = watch("-n", WATCHER, "watch", "-s", at(store, sf.MAIN))
    seen = [(running.next(), issue_line(store, sf.MAIN, ISSUE, "file", REVIEWER, "reviewer", "todo", ["core"], action="set"))]
    steps = [
        (["issue", "set", "2", "state", "in progress"], "in progress", ["core"], "set"),
        (["issue", "add", "2", "labels", "page"], "in progress", ["core", "page"], "add"),
        (["issue", "text", "2", str(note("Split at every heading of level one."))], "in progress", ["core", "page"], "set"),
    ]

    for args, state, labels, action in steps:
        coduck.ok(tmp_path, *args)
        seen.append((running.next(), issue_line(store, sf.MAIN, ISSUE, "file", AGENT, "agent", state, labels, action=action)))
    server.changes([sf.set_change("issue", OTHER, "state", "paused"), sf.set_change("issue", ISSUE, "state", "paused")]).expect_ok()
    # One commit that changes two issues gives a line for each, in the order of their names: 2 before 10.
    both = running.take(2)
    ended = running.interrupt()

    assert [shown for shown, _ in seen] == [wanted for _, wanted in seen]
    assert both == [
        issue_line(store, sf.MAIN, ISSUE, "file", REVIEWER, "reviewer", "paused", ["core", "page"], action="set"),
        issue_line(store, sf.MAIN, OTHER, "file", REVIEWER, "reviewer", "paused", [], action="set"),
    ]
    assert (ended.status, ended.rest) == (130, [])


def test_a_commit_by_hand_has_no_action(watch, isolated):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    sf.hand_commit(store, {f"issues/{ISSUE}.md": sf.issue("Split the parser", state="paused", labels=["core"])}, when=None)
    running = watch("-n", WATCHER, "watch", "-s", at(store, sf.MAIN))
    first = running.next()
    wanted = issue_line(store, sf.MAIN, ISSUE, "file", sf.HAND, None, "paused", ["core"], action=None)
    # A subject made by hand that starts with a word of CoDuck's own actions is still no action of CoDuck's.
    sf.hand_commit(
        store,
        {
            f"issues/{OTHER}.md": sf.issue("Keep the parser small", state="todo", labels=["page"]),
            f"issues/{ISSUE}.md": sf.issue("Split the parser", state="todo", labels=["core"]),
            "products/1-coduck.md": "# CoDuck, renamed by hand\n",
        },
        message="set the states by hand\n",
        when=None,
    )
    both = running.take(2)
    ended = running.interrupt()

    assert first == wanted
    assert both == [
        issue_line(store, sf.MAIN, ISSUE, "file", sf.HAND, None, "todo", ["core"], action=None),
        issue_line(store, sf.MAIN, OTHER, "file", sf.HAND, None, "todo", ["page"], action=None),
    ]
    assert (ended.status, ended.rest) == (130, [])


def created(result) -> str:
    found = CREATED.fullmatch(result.out)
    assert found is not None, result.out
    return found[1]


def test_a_new_issue_in_the_inbox_is_printed_with_its_state(coduck, watch, isolated, tmp_path):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    first = created(coduck.ok(tmp_path, "issue", "new", "-p", "1", "-t", "The pager skips a page"))
    running = watch("-n", WATCHER, "watch", "-s", at(store, sf.MAIN))
    seen = [(running.next(), issue_line(store, sf.MAIN, first, "file", AGENT, "agent", "inbox", [], action="create"))]
    second = created(coduck.ok(tmp_path, "issue", "new", "-p", "1", "-s", "todo", "-l", "page", "-t", "The pager counts the inbox"))
    seen.append((running.next(), issue_line(store, sf.MAIN, second, "file", AGENT, "agent", "todo", ["page"], action="create")))
    ended = running.interrupt()

    assert [shown for shown, _ in seen] == [wanted for _, wanted in seen]
    assert (ended.status, ended.rest) == (130, [])


FEED_P, PAGER_P = "1-the-feed", "2-the-pager"
A, B, C, D = "1-draw-the-feed", "2-draw-its-rows", "3-page-the-rows", "4-count-the-rows"
PAGE = "2-coducks-page"
FILTERED = sf.REVIEWED | {
    f"products/{PAGE}.md": sf.product("CoDuck's page"),
    f"projects/{FEED_P}.md": sf.project("The feed", issues=[A]),
    f"projects/{PAGER_P}.md": sf.project("The pager", product=PAGE, issues=[C]),
    f"issues/{A}.md": sf.issue("Draw the feed", state="todo", labels=["core", "p1"], children=[B]),
    f"issues/{B}.md": sf.issue("Draw its rows", state="todo", labels=["core"]),
    f"issues/{C}.md": sf.issue("Page the rows", product=PAGE, state="todo", labels=["core", "p1"]),
    f"issues/{D}.md": sf.issue("Count the rows", state="todo", labels=["p1"]),
}
REVIEW = "the review"
# The filters, what each keeps of what happened before it started, and what it keeps of the changes of the labels
# after: a thing is kept by one of the products and one of the projects named, an issue through its parents too and a
# project as itself, and by every label named, judged on the thing as it is after the change. A review opened into a
# project is named in the project's file, which is a change of that project, rule 595.
FILTERS = [
    (("-p", "1"), {A, B, D, REVIEW, FEED_P}, [A, B]),
    (("-i", "the-feed"), {A, B, REVIEW, FEED_P}, [A, B]),
    (("-l", "core", "-l", "p1"), {A, C}, [B]),
    (("-p", "coducks-page", "-l", "p1"), {C}, []),
    (("-i", FEED_P, "-i", "2"), {A, B, C, REVIEW, FEED_P}, [A, B]),
]


def test_the_filters_keep_by_product_project_and_every_label(repo, coduck, server, watch, isolated, note, tmp_path):
    sf.seed(isolated, FILTERED)
    store = sf.state_path(isolated)
    start = now()
    name = coduck.opened(coduck(repo.worktree, "review", "new", "-i", FEED_P, "-l", "core", note(g.DESCRIPTION)))
    before = {REVIEW: review_line(store, name, "open", AGENT, "agent", "needs-input", ["core"]), FEED_P: project_line(store, sf.MAIN, FEED_P, AGENT, "agent", "open", [], action="add")}
    for issue, product, labels in ((A, "1-coduck", ["core", "p1"]), (B, "1-coduck", ["core"]), (C, PAGE, ["core", "p1"]), (D, "1-coduck", ["p1"])):
        tid = server.new_comment("issues", issue, "Is this one kept?")
        before[issue] = issue_line(store, comments(issue), issue, "comment", REVIEWER, "reviewer", "todo", labels, product=product, thread=tid)
    running = [watch("-n", WATCHER, "watch", *args, "-s", start) for args, _, _ in FILTERS]

    replayed = [one.take(len(kept)) for one, (_, kept, _) in zip(running, FILTERS, strict=True)]
    time.sleep(2)
    nothing_more = [one.more(0.2) for one in running]
    coduck.ok(tmp_path, "issue", "remove", "1", "labels", "p1")
    after = {A: issue_line(store, sf.MAIN, A, "file", AGENT, "agent", "todo", ["core"], action="remove")}
    coduck.ok(tmp_path, "issue", "add", "2", "labels", "p1")
    after[B] = issue_line(store, sf.MAIN, B, "file", AGENT, "agent", "todo", ["core", "p1"], action="add")
    went_on = [one.take(len(kept)) for one, (_, _, kept) in zip(running, FILTERS, strict=True)]
    time.sleep(2)
    nothing_after = [one.more(0.2) for one in running]

    assert [in_order(found) for found in replayed] == [in_order([before[k] for k in kept]) for _, kept, _ in FILTERS]
    assert (nothing_more, nothing_after) == ([[]] * len(FILTERS), [[]] * len(FILTERS))
    assert went_on == [[after[k] for k in kept] for _, _, kept in FILTERS]


def test_a_name_that_fits_none_or_several_is_refused_before_the_watch_starts(coduck, isolated, tmp_path):
    sf.seed(
        isolated,
        {
            "products/1-coduck.md": "# CoDuck\n",
            "products/2-coducks-page.md": "# CoDuck's page\n",
            "products/3-coduck.md": "# Another CoDuck\n",
            "projects/1-the-feed.md": sf.project("The feed"),
            "projects/1-the-pager.md": sf.project("The pager"),
            "projects/2-the-board.md": sf.project("The board"),
        },
    )
    cases = {
        ("-p", "9"): "there is no product 9",
        ("-p", "coduck"): "coduck is the words of 1-coduck and 3-coduck; name the product in full",
        ("-i", "1"): "project 1 is the id of 1-the-feed and 1-the-pager; name the project in full",
        ("-i", "the-nothing"): "there is no project the-nothing",
        ("-p", "2", "-i", "9"): "there is no project 9",
    }

    refused = {args: coduck(tmp_path, "watch", *args, timeout=15) for args in cases}
    kind = coduck(tmp_path, "watch", "-k", "product", timeout=15)

    assert {args: (r.status, r.out, r.err) for args, r in refused.items()} == {args: (1, "", f"coduck: {words}\n") for args, words in cases.items()}
    assert (kind.status, kind.out) == (2, "")


SPEC = {"name": "plain 3.13", "python": "3.13", "requirements": []}


def test_a_reviews_news_is_printed_and_its_notes_are_not(repo, coduck, server, watch, isolated, note):
    sf.seed(isolated, sf.REVIEWED)
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    running = watch("-n", WATCHER, "watch", "-s", at(store, g.review_ref(name)))
    seen = [(running.next(), review_line(store, name, "open", AGENT, "agent", "needs-input", []))]

    # A note, a run specification and a change of the labels are news for no one, so the next line is the reply's.
    coduck.ok(repo.worktree, "review", "note", "add", note("The pull request is example.test/coduck/pull/7."))
    server.post(f"/api/reviews/{name}/specs", SPEC).expect_ok()
    server.labels(name, add=["page"]).expect_ok()
    server.act_ok(name, "direct", "reply", thread="conversation", body="Why split the parser?")
    seen.append((running.next(), review_line(store, name, "reply", REVIEWER, "reviewer", "needs-input", ["page"], thread="conversation")))
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("To keep each part small."))
    seen.append((running.next(), review_line(store, name, "reply", AGENT, "agent", "needs-input", ["page"], thread="conversation")))
    server.post_all(name, "approve").expect_ok()
    seen.append((running.next(), review_line(store, name, "post", REVIEWER, "reviewer", "approved", ["page"])))
    g.pushed(repo.worktree)
    coduck.ok(repo.worktree, "review", "ready")
    seen.append((running.next(), review_line(store, name, "ready", AGENT, "agent", "ready", ["page"])))
    server.done(name).expect_ok()
    seen.append((running.next(), review_line(store, name, "done", REVIEWER, "reviewer", None, ["page"])))
    ended = running.interrupt()

    assert [shown for shown, _ in seen] == [wanted for _, wanted in seen]
    assert (ended.status, ended.rest) == (130, [])


def test_k_keeps_one_kind(repo, coduck, server, watch, isolated, note):
    sf.seed(isolated, FILES | sf.REVIEWED | {"projects/1-the-feed.md": sf.project("The feed", issues=[ISSUE])})
    store = sf.state_path(isolated)
    start = now()
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    review = review_line(store, name, "open", AGENT, "agent", "needs-input", [])
    tid = server.new_comment("issues", ISSUE, "Is this one an issue's?")
    issue = issue_line(store, comments(ISSUE), ISSUE, "comment", REVIEWER, "reviewer", "todo", ["core"], thread=tid)
    # The comments of a project are watched by no kind.
    server.new_comment("projects", "1-the-feed", "A comment on a project.")
    kinds = {("issue",): [issue], ("review",): [review], ("issue", "review"): [issue, review], (): [issue, review]}
    running = {kept: watch("-n", WATCHER, "watch", *(arg for kind in kept for arg in ("-k", kind)), "-s", start) for kept in kinds}

    seen = {kept: one.take(len(kinds[kept])) for kept, one in running.items()}
    time.sleep(2)
    nothing_more = {kept: one.more(0.2) for kept, one in running.items()}

    assert {kept: in_order(found) for kept, found in seen.items()} == {kept: in_order(lines) for kept, lines in kinds.items()}
    assert nothing_more == {kept: [] for kept in kinds}


def test_the_callers_own_changes_are_left_out_and_a_prints_them(server, coduck, watch, isolated, note, tmp_path):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    start = now()
    tid = server.new_comment("issues", ISSUE, "Which parser?")

    def last(event: str, by: str, role: str) -> dict:
        return issue_line(store, comments(ISSUE), ISSUE, event, by, role, "todo", ["core"], thread=tid)

    reviewers = last("comment", REVIEWER, "reviewer")
    coduck.ok(tmp_path, "issue", "reply", "2", tid, note("The one of the header."))
    agents = last("reply", AGENT, "agent")
    coduck.ok(tmp_path, "-n", SESSION, "issue", "reply", "2", tid, note("And the one of the text."))
    sessions = last("reply", SESSION, "agent")
    coduck.ok(tmp_path, "-n", SESSION, "issue", "reply", "-w", "2", tid, note("Posted for the reviewer."))
    through = last("reply", SESSION, "reviewer")
    coduck.ok(tmp_path, "issue", "set", "10", "state", "paused")
    agents_file = issue_line(store, sf.MAIN, OTHER, "file", AGENT, "agent", "paused", [], action="set")
    # The caller is the name of -n, or else coduck.cliuser, which is the agent's here.
    watches = {
        "as the agent": (("watch",), [reviewers, sessions, through]),
        "as the session": (("-n", SESSION, "watch"), [reviewers, agents, agents_file]),
        "as the session, with -a": (("-n", SESSION, "watch", "-a"), [reviewers, agents, sessions, through, agents_file]),
    }
    running = {what: watch(*args, "-s", start) for what, (args, _) in watches.items()}

    seen = {what: one.take(len(watches[what][1])) for what, one in running.items()}
    time.sleep(2)
    nothing_more = {what: one.more(0.2) for what, one in running.items()}

    assert {what: in_order(found) for what, found in seen.items()} == {what: in_order(lines) for what, (_, lines) in watches.items()}
    assert nothing_more == {what: [] for what in watches}


def test_s_prints_what_happened_since_then_goes_on(server, coduck, watch, isolated, note, tmp_path):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    tid = server.new_comment("issues", ISSUE, "Before the time given.")
    g.wait_past(g.author_time(store, comments(ISSUE)))
    coduck.ok(tmp_path, "issue", "set", "10", "state", "paused")
    on_main = issue_line(store, sf.MAIN, OTHER, "file", AGENT, "agent", "paused", [], action="set")
    g.wait_past(g.author_time(store, sf.MAIN))
    server.comment("issues", ISSUE, "reply", thread=tid, body="At the time given or later.").expect_ok()
    replied = issue_line(store, comments(ISSUE), ISSUE, "reply", REVIEWER, "reviewer", "todo", ["core"], thread=tid)

    since = watch("-n", WATCHER, "watch", "-s", on_main["at"])
    replayed = since.take(2)
    g.wait_past(g.author_time(store, comments(ISSUE)))
    new = server.new_comment("issues", OTHER, "After the watch started.")
    later = issue_line(store, comments(OTHER), OTHER, "comment", REVIEWER, "reviewer", "paused", [], thread=new)
    went_on = since.next()
    # A session that starts again passes the at of the last line it read, and drops the line whose commit it saw.
    again = watch("-n", WATCHER, "watch", "-s", went_on["at"])
    restarted = again.next()

    # Without -s the watch starts from now: of what happened before, nothing is printed, so its first line is one of
    # the comments made after it started, however long it took to start.
    fresh = watch("-n", WATCHER, "watch")
    probes: list[str] = []
    first = None
    while first is None and len(probes) < 10:
        server.new_comment("issues", OTHER, f"Probe {len(probes) + 1}.")
        probes.append(g.commit_of(store, comments(OTHER)))
        text = fresh.line(2)
        first = None if text is None else json.loads(text)
    ended = [since.interrupt().status, again.interrupt().status, fresh.interrupt().status]

    assert replayed == [on_main, replied]
    assert (went_on, restarted) == (later, later)
    assert first is not None and first["commit"] in probes
    assert ended == [130, 130, 130]


def test_every_line_is_one_json_object_flushed_at_once(server, watch, isolated):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    server.new_comment("issues", ISSUE, "The first line.")
    running = watch("-n", WATCHER, "watch", "-s", at(store, comments(ISSUE)))
    texts = [running.line()]
    subject = 'Split the "parser"\tnaïvely, by hand'
    sf.hand_commit(store, {f"issues/{OTHER}.md": sf.issue("Keep the parser small", state="todo", labels=["naïve"])}, message=f"{subject}\n\nA second paragraph.\n", when=None)
    texts.append(running.line())
    # Read while the watch runs, so the line was flushed when it was printed and not when the watch ended.
    running_still = running.proc.poll() is None
    ended = running.interrupt()

    assert [text is not None and text.endswith("\n") and text.count("\n") == 1 for text in texts] == [True, True]
    parsed = [json.loads(text or "") for text in texts]
    assert [type(found) for found in parsed] == [dict, dict]
    assert (parsed[1]["subject"], parsed[1]["labels"], parsed[1]["at"]) == (subject, ["naïve"], at(store, sf.MAIN))
    assert len({found["commit"] for found in parsed}) == 2
    assert running_still
    assert (ended.status, ended.rest) == (130, [])


def test_the_watch_ends_on_an_interrupt_and_on_a_closed_output_and_leaves_nothing_running(server, coduck, watch, isolated, tmp_path):
    sf.seed(isolated, FILES)
    store = sf.state_path(isolated)
    server.new_comment("issues", ISSUE, "Before the watches.")
    start = at(store, comments(ISSUE))
    git = rf.logging_git(tmp_path)

    interrupted = watch("-n", WATCHER, "watch", "-s", start, env=git.env)
    interrupted.next()
    for sub in POLLED:
        git.hold(sub)
    deadline = time.monotonic() + WAIT
    while not any(git.held(sub) for sub in POLLED) and time.monotonic() < deadline:
        time.sleep(0.1)
    caught = any(git.held(sub) for sub in POLLED)
    # Interrupted while a git it started waits, which must end with it.
    by_interrupt = interrupted.interrupt()
    for sub in POLLED:
        git.release(sub)
    left_by_interrupt = group_left(interrupted.proc.pid)

    closed = watch("-n", WATCHER, "watch", "-s", start)
    closed.next()
    assert closed.proc.stdout is not None
    closed.proc.stdout.close()
    server.new_comment("issues", ISSUE, "Printed to an output nobody reads.")
    by_closing = closed.proc.wait(timeout=WAIT)
    left_by_closing = group_left(closed.proc.pid)

    sf.hand_commit(store, {"format": "2\n"})
    unreadable = coduck(tmp_path, "watch", timeout=15)

    assert caught
    assert (by_interrupt.status, by_interrupt.rest, left_by_interrupt) == (130, [], [])
    assert (by_closing, left_by_closing) == (0, [])
    assert (unreadable.status, unreadable.out, unreadable.err) == (1, "", f"coduck: the state repository {store} is in format 2, written by a newer CoDuck; this version reads and writes format 1 alone\n")


def snapshot(folder: Path) -> dict[str, tuple[int, int, bytes | None]]:
    """Every file and folder under the folder, by its path, with its mode, its time of change and its bytes."""
    found = {}
    for path in sorted(folder.rglob("*")):
        info = path.lstat()
        plain = path.is_file() and not path.is_symlink()
        found[str(path.relative_to(folder))] = (info.st_mode, info.st_mtime_ns if plain else 0, path.read_bytes() if plain else None)
    return found


def test_the_watch_writes_nothing(coduck, watch, isolated, note, tmp_path):
    sf.seed(isolated, FILES)
    coduck.ok(tmp_path, "issue", "comment", "2", note("Read and never written."))
    coduck.ok(tmp_path, "issue", "set", "10", "state", "paused")
    before = snapshot(tmp_path)

    # Every change since the seed, read by the command of another name, which then looks a few times more.
    running = watch("-n", WATCHER, "watch", "-s", sf.iso(sf.T0))
    replayed = running.take(4)
    looked = running.more(3)
    ended = running.interrupt()

    assert sorted((found["name"], found["event"]) for found in replayed) == sorted([(ISSUE, "file"), (OTHER, "file"), (ISSUE, "comment"), (OTHER, "file")])
    assert (looked, ended.status) == ([], 130)
    assert snapshot(tmp_path) == before


BAD = "3-a-header-that-never-closes"
NEVER_CLOSES = f"{F}\nproduct: 1-coduck\nstate: todo\nlabels:\n  - core\n\n# A header that never closes\n"


def test_an_issue_that_cannot_be_read_is_still_watched(server, watch, isolated):
    sf.seed(isolated, FILES | {f"issues/{BAD}.md": NEVER_CLOSES, "projects/1-the-feed.md": sf.project("The feed", issues=[BAD])})
    store = sf.state_path(isolated)
    tid = server.new_comment("issues", BAD, "Can this header be read?")
    start = at(store, comments(BAD))
    every = watch("-n", WATCHER, "watch", "-s", start)
    in_project = watch("-n", WATCHER, "watch", "-i", "1-the-feed", "-s", start)
    by_product = watch("-n", WATCHER, "watch", "-p", "1-coduck", "-s", start)
    commented = issue_line(store, comments(BAD), BAD, "comment", REVIEWER, "reviewer", None, None, product=None, thread=tid)

    first = [every.next(), in_project.next()]
    sf.hand_commit(store, {f"issues/{BAD}.md": NEVER_CLOSES + "\nA line added by hand.\n"}, when=None)
    changed = issue_line(store, sf.MAIN, BAD, "file", sf.HAND, None, None, None, product=None, action=None)
    second = [every.next(), in_project.next()]
    other = server.new_comment("issues", ISSUE, "A comment on an issue that can be read.")
    readable = issue_line(store, comments(ISSUE), ISSUE, "comment", REVIEWER, "reviewer", "todo", ["core"], thread=other)
    third = [every.next(), by_product.next()]
    ended = [every.interrupt().status, in_project.interrupt(), by_product.interrupt()]

    # Nothing of its header can be read, so it has no state, product or labels; a board that can be read holds it.
    assert first == [commented, commented]
    assert second == [changed, changed]
    assert third == [readable, readable]
    assert (ended[0], ended[1].status, ended[1].rest, ended[2].status) == (130, 130, [], 130)


# A project that has the name of an issue, the ids of each kind being counted apart, and whose id, 10, stands after 2
# in the order of names and before it in the order of text.
TWIN_P = OTHER
BOARDS = FILES | {
    f"projects/{FEED_P}.md": sf.project("The feed", labels=["core"], issues=[ISSUE]),
    f"projects/{PAGER_P}.md": sf.project("The pager", product=PAGE, labels=["page"]),
    f"projects/{TWIN_P}.md": sf.project("Keep the parser small", labels=["core"]),
}
CREATED_PROJECT = re.compile(r"created project (\S+), .*\n")


def created_project(result) -> str:
    found = CREATED_PROJECT.fullmatch(result.out)
    assert found is not None, result.out
    return found[1]


def test_a_change_of_a_projects_file_is_a_file_event_with_its_action(server, coduck, watch, isolated, note, tmp_path):
    """Rule 595: each commit on main that changes a project's file, made by a command, by a route or by hand, gives
    one line of the kind project and the event file."""
    sf.seed(isolated, BOARDS)
    store = sf.state_path(isolated)
    server.put(f"/api/projects/{FEED_P}/title", {"value": "The feed of changes"}).expect_ok()
    running = watch("-n", WATCHER, "watch", "-s", at(store, sf.MAIN))
    seen = [(running.next(), project_line(store, sf.MAIN, FEED_P, REVIEWER, "reviewer", "open", ["core"], action="set"))]
    steps = [
        (["project", "set", "1", "title", "The feed"], "open", ["core"], "set"),
        (["project", "add", "1", "issues", "10"], "open", ["core"], "add"),
        (["project", "move", "-b", "2", "1", "issues", "10"], "open", ["core"], "move"),
        (["project", "remove", "1", "issues", "2"], "open", ["core"], "remove"),
        (["project", "add", "1", "labels", "page"], "open", ["core", "page"], "add"),
        (["project", "text", "1", str(note("What the feed shows, and in which order."))], "open", ["core", "page"], "set"),
        (["project", "set", "1", "state", "closed"], "closed", ["core", "page"], "set"),
    ]

    for args, state, labels, action in steps:
        coduck.ok(tmp_path, *args)
        seen.append((running.next(), project_line(store, sf.MAIN, FEED_P, AGENT, "agent", state, labels, action=action)))
    server.changes([sf.add_change("project", name, "labels", ["p1"]) for name in (TWIN_P, PAGER_P, FEED_P)]).expect_ok()
    # One commit that changes several projects gives a line for each, in the order of their names: 2 before 10.
    several = running.take(3)
    wanted_several = [
        project_line(store, sf.MAIN, FEED_P, REVIEWER, "reviewer", "closed", ["core", "page", "p1"], action="add"),
        project_line(store, sf.MAIN, PAGER_P, REVIEWER, "reviewer", "open", ["page", "p1"], product=PAGE, action="add"),
        project_line(store, sf.MAIN, TWIN_P, REVIEWER, "reviewer", "open", ["core", "p1"], action="add"),
    ]
    # A subject made by hand that starts with a word of CoDuck's own actions is still no action of CoDuck's.
    sf.hand_commit(store, {f"projects/{FEED_P}.md": sf.project("The feed", labels=["core"], issues=[ISSUE])}, message="set the board by hand\n", when=None)
    by_hand = running.next()
    ended = running.interrupt()

    assert [shown for shown, _ in seen] == [wanted for _, wanted in seen]
    assert several == wanted_several
    assert by_hand == project_line(store, sf.MAIN, FEED_P, sf.HAND, None, "open", ["core"], action=None)
    assert (ended.status, ended.rest) == (130, [])


def test_a_commit_that_changes_an_issue_and_a_project_gives_the_issues_line_first(server, coduck, watch, isolated, tmp_path):
    """Rule 595: the lines of one commit on main are those of its issues, then those of its projects, then those of
    the files it attached, each line once, all with its commit; the lines of an issue and of a project of one name
    differ by their kind."""
    sf.seed(isolated, BOARDS)
    store = sf.state_path(isolated)
    # A new issue of a project is one commit that writes the issue's file and the project's board.
    new = created(coduck.ok(tmp_path, "issue", "new", "-i", "1", "-t", "Draw the feed"))
    running = watch("-n", WATCHER, "watch", "-s", at(store, sf.MAIN))
    made = running.take(2)
    wanted = [
        issue_line(store, sf.MAIN, new, "file", AGENT, "agent", "proposed", [], action="create"),
        project_line(store, sf.MAIN, FEED_P, AGENT, "agent", "open", ["core"], action="create"),
    ]
    project = created_project(coduck.ok(tmp_path, "project", "new", "-p", "2", "-l", "page", "-t", "The rows"))
    a_new_project = (running.next(), project_line(store, sf.MAIN, project, AGENT, "agent", "open", ["page"], product=PAGE, action="create"))
    changes = [
        sf.add_change("project", TWIN_P, "issues", [OTHER]),
        sf.add_change("project", PAGER_P, "issues", [OTHER]),
        sf.add_change("issue", OTHER, "labels", ["page"]),
        sf.add_change("project", FEED_P, "issues", [OTHER]),
        sf.add_change("issue", ISSUE, "labels", ["page"]),
    ]
    server.changes(changes).expect_ok()
    many = running.take(5)
    wanted_many = [
        issue_line(store, sf.MAIN, ISSUE, "file", REVIEWER, "reviewer", "todo", ["core", "page"], action="add"),
        issue_line(store, sf.MAIN, OTHER, "file", REVIEWER, "reviewer", "todo", ["page"], action="add"),
        project_line(store, sf.MAIN, FEED_P, REVIEWER, "reviewer", "open", ["core"], action="add"),
        project_line(store, sf.MAIN, PAGER_P, REVIEWER, "reviewer", "open", ["page"], product=PAGE, action="add"),
        project_line(store, sf.MAIN, TWIN_P, REVIEWER, "reviewer", "open", ["core"], action="add"),
    ]
    # The issue and the project of one name, changed by one commit: of what a line is known by, the kind alone differs.
    twins = [(found["commit"], found["name"], found["event"], found["kind"]) for found in many if found["name"] == OTHER]
    wanted_twins = [(g.commit_of(store, sf.MAIN), OTHER, "file", kind) for kind in ("issue", "project")]
    by_hand = {
        f"assets/issues/{ISSUE}/crash.txt": "Attached by hand.\n",
        f"projects/{PAGER_P}.md": sf.project("The pager", product=PAGE, labels=["page"]),
        f"issues/{ISSUE}.md": sf.issue("Split the parser", state="paused", labels=["core"]),
    }
    sf.hand_commit(store, by_hand, when=None)
    mixed = running.take(3)
    wanted_mixed = [
        issue_line(store, sf.MAIN, ISSUE, "file", sf.HAND, None, "paused", ["core"], action=None),
        project_line(store, sf.MAIN, PAGER_P, sf.HAND, None, "open", ["page"], product=PAGE, action=None),
        issue_line(store, sf.MAIN, ISSUE, "attach", sf.HAND, None, "paused", ["core"], asset=f"/assets/issues/{ISSUE}/crash.txt"),
    ]
    ended = running.interrupt()

    assert made == wanted
    # A line of a project holds what a file line of an issue holds, in the same order.
    assert [list(found) for found in made] == [list(made[0])] * 2
    assert a_new_project[0] == a_new_project[1]
    assert many == wanted_many
    assert twins == wanted_twins
    assert mixed == wanted_mixed
    assert (ended.status, ended.rest) == (130, [])


PROJECT_NEVER_CLOSES = f"{F}\nproduct: 1-coduck\nstate: open\nlabels:\n  - core\n\n# A header that never closes\n"


def test_a_project_that_cannot_be_read_or_is_gone_is_still_watched(watch, isolated):
    """Rule 595: a project's line holds null for what its file no longer says, and a file attached to a project
    changes no project's file."""
    sf.seed(isolated, BOARDS)
    store = sf.state_path(isolated)
    sf.hand_commit(store, {f"projects/{FEED_P}.md": PROJECT_NEVER_CLOSES}, when=None)
    start = at(store, sf.MAIN)
    every = watch("-n", WATCHER, "watch", "-s", start)
    in_project = watch("-n", WATCHER, "watch", "-i", FEED_P, "-s", start)
    by_product = watch("-n", WATCHER, "watch", "-p", "1-coduck", "-s", start)
    unreadable = project_line(store, sf.MAIN, FEED_P, sf.HAND, None, None, None, product=None, action=None)

    first = [every.next(), in_project.next()]
    # A commit that only adds a file to a project's folder of attached files changes no project's file.
    sf.hand_commit(store, {f"assets/projects/{FEED_P}/notes.txt": "Attached by hand.\n"}, when=None)
    sf.hand_commit(store, {f"projects/{FEED_P}.md": None}, when=None)
    gone = project_line(store, sf.MAIN, FEED_P, sf.HAND, None, None, None, product=None, action=None)
    second = [every.next(), in_project.next()]
    sf.hand_commit(store, {f"projects/{PAGER_P}.md": sf.project("The pager", labels=["page"])}, when=None)
    readable = project_line(store, sf.MAIN, PAGER_P, sf.HAND, None, "open", ["page"], action=None)
    third = [every.next(), by_product.next()]
    time.sleep(2)
    nothing_more = [every.more(0.2), in_project.more(0.2), by_product.more(0.2)]

    # Nothing of its header can be read, so it has no state, product or labels; it is still the project -i names.
    assert first == [unreadable, unreadable]
    assert second == [gone, gone]
    assert third == [readable, readable]
    assert nothing_more == [[], [], []]


def test_k_project_keeps_the_lines_of_projects_alone(repo, coduck, server, watch, isolated, note, tmp_path):
    """Rule 596: -k project selects the lines of projects, the other kinds leave them out, and no -k prints all
    three kinds."""
    sf.seed(isolated, BOARDS | sf.REVIEWED)
    store = sf.state_path(isolated)
    start = now()
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    review = review_line(store, name, "open", AGENT, "agent", "needs-input", [])
    tid = server.new_comment("issues", ISSUE, "Is this one an issue's?")
    issue = issue_line(store, comments(ISSUE), ISSUE, "comment", REVIEWER, "reviewer", "todo", ["core"], thread=tid)
    coduck.ok(tmp_path, "project", "add", "1", "issues", "10")
    project = project_line(store, sf.MAIN, FEED_P, AGENT, "agent", "open", ["core"], action="add")
    kinds = {
        ("project",): [project],
        ("issue",): [issue],
        ("review",): [review],
        ("issue", "project"): [issue, project],
        ("project", "review"): [project, review],
        ("issue", "review"): [issue, review],
        (): [issue, project, review],
    }
    running = {kept: watch("-n", WATCHER, "watch", *(arg for kind in kept for arg in ("-k", kind)), "-s", start) for kept in kinds}

    seen = {kept: one.take(len(kinds[kept])) for kept, one in running.items()}
    time.sleep(2)
    nothing_more = {kept: one.more(0.2) for kept, one in running.items()}

    assert {kept: in_order(found) for kept, found in seen.items()} == {kept: in_order(lines) for kept, lines in kinds.items()}
    assert nothing_more == {kept: [] for kept in kinds}


def test_the_help_names_the_three_kinds(coduck, tmp_path):
    """Rule 596: the help of the watch and its line in the help of the command name the kind project."""
    helped = " ".join(coduck.ok(tmp_path, "watch", "-h").out.split())
    listed = " ".join(coduck.ok(tmp_path, "-h").out.split())

    assert "Print one line of JSON for each change of an issue, a project or a review that the filters keep" in helped
    assert "kind, issue, project or review;" in helped
    assert "-k KIND watch issues, projects or reviews alone, as issue, project or review, once per kind (default: all three)" in helped
    assert "watch print each change of issues, projects and reviews" in listed


def test_the_filters_and_the_caller_hold_for_the_lines_of_a_project(coduck, watch, isolated, tmp_path):
    """Rule 596: a project's line is kept by one of the products named, by every label named and by the project
    itself where -i names it, each judged on its file as it is when the line is printed, and a change made under the
    caller's name is left out but with -a."""
    sf.seed(isolated, BOARDS)
    store = sf.state_path(isolated)
    start = now()
    coduck.ok(tmp_path, "project", "add", "1", "issues", "10")
    feed = project_line(store, sf.MAIN, FEED_P, AGENT, "agent", "open", ["core", "p1"], action="add")
    coduck.ok(tmp_path, "project", "add", "2", "issues", "10")
    pager = project_line(store, sf.MAIN, PAGER_P, AGENT, "agent", "open", ["page"], product=PAGE, action="add")
    coduck.ok(tmp_path, "-n", SESSION, "project", "add", "1", "labels", "p1")
    labelled = project_line(store, sf.MAIN, FEED_P, SESSION, "agent", "open", ["core", "p1"], action="add")
    coduck.ok(tmp_path, "issue", "set", "10", "state", "paused")
    issue = issue_line(store, sf.MAIN, OTHER, "file", AGENT, "agent", "paused", [], action="set")
    # The caller is the name of -n, or else coduck.cliuser, which is the agent's here.
    watches = {
        "every project": (("-n", WATCHER, "watch", "-k", "project"), [feed, pager, labelled]),
        "of a product": (("-n", WATCHER, "watch", "-k", "project", "-p", "coducks-page"), [pager]),
        "of either product": (("-n", WATCHER, "watch", "-k", "project", "-p", "1", "-p", "2"), [feed, pager, labelled]),
        "with every label": (("-n", WATCHER, "watch", "-k", "project", "-l", "core", "-l", "p1"), [feed, labelled]),
        "with a label of neither": (("-n", WATCHER, "watch", "-k", "project", "-l", "core", "-l", "page"), []),
        "the project itself": (("-n", WATCHER, "watch", "-k", "project", "-i", "the-pager"), [pager]),
        "a project and what is in it": (("-n", WATCHER, "watch", "-i", "1"), [feed, labelled, issue]),
        "of a product, in another project": (("-n", WATCHER, "watch", "-k", "project", "-p", "1", "-i", "2"), []),
        "as the agent": (("watch", "-k", "project"), [labelled]),
        "as the session": (("-n", SESSION, "watch", "-k", "project"), [feed, pager]),
        "as the session, with -a": (("-n", SESSION, "watch", "-k", "project", "-a"), [feed, pager, labelled]),
    }
    running = {what: watch(*args, "-s", start) for what, (args, _) in watches.items()}

    seen = {what: one.take(len(watches[what][1])) for what, one in running.items()}
    time.sleep(2)
    nothing_more = {what: one.more(0.2) for what, one in running.items()}

    assert seen == {what: lines for what, (_, lines) in watches.items()}
    assert nothing_more == {what: [] for what in watches}


def test_s_prints_the_older_changes_of_a_project_first_then_goes_on(coduck, watch, isolated, tmp_path):
    """Rules 595 and 209: -s prints the changes of a project's file at the time given or later, oldest first, each
    with the project's state, product and labels as its file holds them when the line is printed, and the watch goes
    on from there."""
    sf.seed(isolated, BOARDS)
    store = sf.state_path(isolated)
    coduck.ok(tmp_path, "project", "add", "1", "labels", "page")
    g.wait_past(g.author_time(store, sf.MAIN))
    coduck.ok(tmp_path, "project", "add", "1", "issues", "10")
    added = g.commit_of(store, sf.MAIN)
    g.wait_past(g.author_time(store, sf.MAIN))
    coduck.ok(tmp_path, "project", "remove", "1", "issues", "2")
    removed = g.commit_of(store, sf.MAIN)
    g.wait_past(g.author_time(store, sf.MAIN))
    # The project gains a label after both changes: their lines carry it, as the project is when they are printed.
    coduck.ok(tmp_path, "project", "add", "1", "labels", "p1")
    wanted = [project_line(store, commit, FEED_P, AGENT, "agent", "open", ["core", "page", "p1"], action=action) for commit, action in ((added, "add"), (removed, "remove"), (sf.MAIN, "add"))]

    since = watch("-n", WATCHER, "watch", "-s", at(store, added))
    replayed = since.take(3)
    coduck.ok(tmp_path, "project", "set", "1", "title", "The feed of changes")
    titled = project_line(store, sf.MAIN, FEED_P, AGENT, "agent", "open", ["core", "page", "p1"], action="set")
    went_on = since.next()
    ended = since.interrupt()

    assert replayed == wanted
    assert went_on == titled
    assert (ended.status, ended.rest) == (130, [])
