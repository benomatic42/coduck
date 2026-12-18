"""The watch and the stamps it shares with the listings where the oracle tests do not reach them: the lines of one
commit on main that changes two issues, a commit by hand, the thread a commit is on, a review's status as its ref
records it, which reads no clone, a watch whose output is closed or that is interrupted in the same process, a pipe
whose reader went, the times -s takes, the stamps of the comments refs read by one git call, and the projects of an
issue through its parents."""

from __future__ import annotations

import fcntl
import io
import os
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager

import pytest

import gitfixtures as g
import statefixtures as sf
from coduck import comments, common, issues, review, watch
from coduck import git as coduck_git
from coduck import state as store
from statecases import F

AGENT = common.Writer("ada", common.AGENT)
EVERY = watch.Filters()


def lines_since(before: dict[str, str], filters: watch.Filters = EVERY) -> list[dict]:
    where = store.repository()
    assert where is not None
    return list(watch.lines(where, watch.changes(where, before, watch.tips(where)), filters))


def test_a_commit_of_two_issues_gives_a_line_for_each_in_the_order_of_names(isolated):
    sf.seed(isolated, sf.PRODUCTS | {"issues/9-parent.md": sf.issue("Parent", state="todo")})
    before = watch.tips(store.repository())

    made = issues.create_issue(AGENT, "Child", "", parents=["9-parent"])
    found = lines_since(before)

    assert made["name"] == "10-child"
    assert [(line["name"], line["event"], line["action"], line["state"]) for line in found] == [("9-parent", "file", "create", "todo"), ("10-child", "file", "create", "proposed")]
    assert {line["commit"] for line in found} == {sf.main(sf.state_path(isolated))}
    assert {(line["by"], line["role"], line["product"]) for line in found} == {("ada", common.AGENT, "1-coduck")}


def test_a_hand_commit_that_starts_with_an_action_word_has_no_action_and_no_side(isolated):
    sf.seed(isolated, sf.PRODUCTS | {"issues/1-a.md": sf.issue("A", labels=["page"])})
    path = sf.state_path(isolated)
    before = watch.tips(store.repository())

    sf.hand_commit(path, {"issues/1-a.md": sf.issue("A, by hand", labels=["page"])}, message="set the title by hand\n")
    found = lines_since(before)

    assert [(line["action"], line["by"], line["role"], line["subject"], line["labels"]) for line in found] == [(None, sf.HAND, None, "set the title by hand", ["page"])]


def test_the_thread_of_a_commit_is_the_one_it_wrote_beside_the_conversation_a_mark_changed():
    def thread(*paths: str) -> str | None:
        return watch.thread_of(watch.Commit("refs/coduck/reviews/1-r", "0" * 40, "ada", 0, "reply by ada\n", tuple(("M", path) for path in paths)))

    assert thread("threads/conversation.jsonl", "threads/1a2b3c4d.jsonl") == "1a2b3c4d"
    assert thread("threads/conversation.jsonl") == "conversation"
    assert thread("review.json", "edits/1a2b3c4d.json") is None


def test_a_reviews_status_is_the_one_its_ref_records_and_reads_no_clone(coduck, server, repo, isolated, note):
    sf.seed(isolated, sf.REVIEWED)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server.post_all(name, "approve").expect_ok()
    # A head that replaces the approved one is no descendant of it, so the server's turn never records it, rule 354.
    g.replace_last_commit(repo.worktree, {"notes.md": "Another head.\n"}, "Move the head after the approval")
    where = store.repository()
    assert where is not None

    listed = {entry["name"]: entry["status"] for entry in review.listing(issues.current())["reviews"]}
    recorded = watch.review_fields(where, issues.current(), name)[0]["status"]
    shutil.rmtree(repo.root)
    without_the_clone = watch.review_fields(where, issues.current(), name)[0]

    assert (listed[name], recorded) == (review.APPROVED, review.APPROVED)
    assert without_the_clone == {"status": review.APPROVED, "product": sf.REVIEWED_PRODUCT, "labels": []}


def test_run_answers_at_once_for_a_closed_output_and_130_for_an_interrupt(isolated, monkeypatch):
    sf.seed(isolated, sf.PRODUCTS)
    closed = io.StringIO()
    closed.close()

    def interrupted(_: float) -> None:
        raise KeyboardInterrupt

    first = watch.run(EVERY, closed)
    monkeypatch.setattr(watch.time, "sleep", interrupted)
    second = watch.run(EVERY, io.StringIO())

    assert (first, second) == (watch.CLOSED, watch.INTERRUPTED)


def test_a_pipe_whose_reader_went_is_closed_and_a_file_is_not(tmp_path):
    reader, writer = os.pipe()
    with os.fdopen(writer, "w") as out, open(tmp_path / "lines", "w") as file:
        before = watch.closed(out)
        os.close(reader)
        after = watch.closed(out)
        assert (before, after, watch.closed(file)) == (False, True, False)


@contextmanager
def a_pipe() -> Generator[tuple[io.TextIOBase, Callable[[], None]]]:
    reader, writer = os.pipe()
    try:
        with os.fdopen(writer, "w") as out:
            yield out, lambda: os.close(reader)
    finally:
        try:
            os.close(reader)
        except OSError:
            pass


@contextmanager
def a_socket() -> Generator[tuple[io.TextIOBase, Callable[[], None]]]:
    here, there = socket.socketpair()
    with here, there, os.fdopen(here.fileno(), "w", closefd=False) as out:
        yield out, there.close


@contextmanager
def a_terminal() -> Generator[tuple[io.TextIOBase, Callable[[], None]]]:
    master, slave = os.openpty()
    try:
        with os.fdopen(slave, "w", closefd=False) as out:
            yield out, lambda: os.close(master)
    finally:
        for number in (master, slave):
            try:
                os.close(number)
            except OSError:
                pass


@contextmanager
def a_closed_descriptor() -> Generator[tuple[io.TextIOBase, Callable[[], None]]]:
    reader, writer = os.pipe()
    out = os.fdopen(writer, "w")
    try:
        yield out, lambda: os.close(writer)
    finally:
        os.close(reader)
        try:
            out.close()
        except OSError:
            pass


@contextmanager
def a_closed_high_descriptor() -> Generator[tuple[io.TextIOBase, Callable[[], None]]]:
    reader, writer = os.pipe()
    high = fcntl.fcntl(writer, fcntl.F_DUPFD, 500)
    os.close(writer)
    out = os.fdopen(high, "w")
    try:
        yield out, lambda: os.close(high)
    finally:
        os.close(reader)
        try:
            out.close()
        except OSError:
            pass


@pytest.mark.parametrize("case", [a_pipe, a_socket, a_terminal, a_closed_descriptor, a_closed_high_descriptor], ids=["pipe", "socket", "terminal", "descriptor closed under the stream", "high descriptor closed under the stream"])
def test_an_output_is_closed_once_the_other_side_of_it_went(case):
    with case() as (out, other_side_goes):
        before = watch.closed(out)
        other_side_goes()
        assert (before, watch.closed(out)) == (False, True)


def test_a_stream_closed_here_is_closed(tmp_path):
    with open(tmp_path / "lines", "w") as out:
        pass

    assert watch.closed(out) is True


@pytest.mark.parametrize("target", ["file", "null"])
def test_a_file_and_the_null_device_are_never_closed(tmp_path, target):
    with open(tmp_path / "lines" if target == "file" else os.devnull, "w") as out:
        assert watch.closed(out) is False


@pytest.mark.parametrize("given", ["2026-12-04T09:12:00", "yesterday", "2026-12-04 09:12"])
def test_s_takes_a_time_with_its_offset_alone(coduck, tmp_path, given):
    found = coduck(tmp_path, "watch", "-s", given, timeout=20)

    assert (found.status, "not a time in the form of the at of a line of watch" in found.err) == (2, True)


def test_a_watch_started_before_the_state_repository_tells_its_first_issue(isolated):
    before = watch.tips(store.repository())

    issues.create_product(AGENT, "Example", "")
    issues.create_issue(AGENT, "First", "", product="1-example")
    found = lines_since(before)

    assert before == {}
    assert [(line["name"], line["action"], line["state"], line["product"]) for line in found] == [("1-first", "create", "inbox", "1-example")]


def test_an_interrupt_of_the_watchs_group_ends_it_and_leaves_nothing_of_it_running(isolated, tmp_path):
    sf.seed(isolated, sf.PRODUCTS)
    proc = subprocess.Popen([sys.executable, "-m", "coduck", "-n", "zed", "watch"], cwd=tmp_path, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    time.sleep(1.5)

    os.killpg(proc.pid, 2)
    status = proc.wait(timeout=20)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        try:
            os.killpg(proc.pid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    else:
        pytest.fail("a process of the watch's group is still running")
    err = proc.stderr.read() if proc.stderr else b""
    if proc.stdout:
        proc.stdout.close()
    if proc.stderr:
        proc.stderr.close()

    assert (status, err) == (watch.INTERRUPTED, b"")


def test_the_stamps_of_commits_are_read_without_their_parents_in_one_call(isolated, monkeypatch):
    sf.seed(isolated, sf.PRODUCTS | {"issues/1-a.md": sf.issue("A"), "issues/2-b.md": sf.issue("B")})
    path = sf.state_path(isolated)
    opened = comments.act(AGENT, "issue", "1-a", {"kind": "thread", "body": "Is this still so?"})
    first, tid = g.commit_of_version(path, sf.comments_ref("issues", "1-a"), opened["version"]), opened["thread"]
    second = g.commit_of_version(path, sf.comments_ref("issues", "1-a"), comments.act(common.Writer("eva", common.REVIEWER), "issue", "1-a", {"kind": "reply", "thread": tid, "body": "It is."})["version"])
    comments.act(AGENT, "issue", "2-b", {"kind": "thread", "body": "And this one?"})
    calls = []
    running = coduck_git.run

    def counted(args, **kwargs):
        calls.append(args[0])
        return running(args, **kwargs)

    monkeypatch.setattr(coduck_git, "run", counted)

    stamps = coduck_git.commit_stamps(path, [second, first])
    said = issues.commented(path)

    assert set(stamps) == {first, second}
    assert (stamps[second][0], stamps[second][2].partition("\n")[0]) == ("eva", f"reply to thread {tid} of issue 1-a")
    assert calls[:1] == ["rev-list"]
    assert calls.count("rev-list") == 2
    assert (said["issues/1-a"].by, said["issues/1-a"].role, said["issues/2-b"].by, said["issues/2-b"].role) == ("eva", common.REVIEWER, "ada", common.AGENT)
    assert coduck_git.commit_stamps(path, []) == {}


def test_no_state_repository_has_no_stamps_of_comments(isolated):
    assert (store.repository(), issues.commented(store.repository())) == (None, {})


def test_an_issues_projects_follow_usable_parents_and_end_at_a_loop():
    cat = sf.catalog(
        sf.PRODUCTS
        | {
            "projects/2-z.md": sf.project("Z", issues=["1-top"]),
            "projects/10-y.md": sf.project("Y", issues=["4-loop"]),
            "projects/3-x.md": sf.project("X", issues=["5-bad"]),
            "issues/1-top.md": sf.issue("Top", children=["2-mid"]),
            "issues/2-mid.md": sf.issue("Mid", children=["3-low"]),
            "issues/3-low.md": sf.issue("Low", children=["4-loop"]),
            "issues/4-loop.md": sf.issue("Loop", children=["1-top"]),
            "issues/5-bad.md": f"{F}\nstate: [todo, paused]\nchildren: [6-under-bad]\n{F}\n# Bad\n",
            "issues/6-under-bad.md": sf.issue("Under bad"),
            "issues/7-alone.md": sf.issue("Alone"),
        }
    )

    found = {name: cat.boards_of[name] for name in ("1-top", "3-low", "4-loop", "5-bad", "6-under-bad", "7-alone")}

    assert found == {"1-top": ["2-z", "10-y"], "3-low": ["2-z", "10-y"], "4-loop": ["2-z", "10-y"], "5-bad": ["3-x"], "6-under-bad": [], "7-alone": []}


def test_a_merge_on_main_is_read_by_what_it_changes_against_its_first_parent_and_once(isolated):
    sf.seed(isolated, sf.PRODUCTS | {"issues/2-a.md": sf.issue("A", state="todo"), "issues/3-b.md": sf.issue("B", state="todo")})
    path = sf.state_path(isolated)
    where = store.repository()
    assert where is not None
    before = watch.tips(where)
    old = before[sf.MAIN]
    side = sf.make_commit(path, sf.tree_of(path, sf.with_files(path, sf.entries_at(path, old), {"issues/2-a.md": sf.issue("A", state="paused")})), [old], "Pause it on another line\n", sf.HAND, sf.T1)
    ours = sf.make_commit(path, sf.tree_of(path, sf.with_files(path, sf.entries_at(path, old), {"issues/3-b.md": sf.issue("B, renamed", state="todo")})), [old], "Rename it on main\n", sf.HAND, sf.T1)
    merged = sf.make_commit(path, sf.tree_of(path, sf.with_files(path, sf.entries_at(path, ours), {"issues/2-a.md": sf.issue("A", state="paused")})), [ours, side], "Merge the pause\n", sf.HAND, sf.T2)
    g.git(path, "update-ref", sf.MAIN, merged, old)

    moved = [(line["name"], line["commit"], line["action"], line["state"]) for line in lines_since(before)]
    since = [(line["name"], line["commit"]) for line in watch.lines(where, watch.since(where, sf.T1, watch.tips(where)), EVERY)]

    assert moved == [("3-b", ours, None, "todo"), ("2-a", merged, None, "paused")]
    assert since == [("3-b", ours), ("2-a", merged)]


def test_a_review_whose_conversation_holds_what_format_8_does_not_is_watched_with_a_null_status(coduck, repo, isolated, note):
    sf.seed(isolated, sf.REVIEWED)
    name = coduck.opened(coduck(repo.worktree, "-n", "ada", "review", "new", "-l", "parser", note(g.DESCRIPTION)))
    path = sf.state_path(isolated)
    ref = g.review_ref(name)
    tip = g.commit_of(path, ref)
    log = "threads/conversation.jsonl"
    held = sf.entries_at(path, tip)
    kept = g.git(path, "cat-file", "blob", held[log][2]) if log in held else ""
    broken = sf.make_commit(path, sf.tree_of(path, sf.with_files(path, held, {log: kept + "{}\n"})), [tip], "reply by hand\n", "eva", None)
    g.git(path, "update-ref", ref, broken, tip)
    where = store.repository()
    assert where is not None

    found = [(line["event"], line["commit"], line["status"], line["product"], line["labels"]) for line in watch.lines(where, watch.since(where, 0, watch.tips(where)), EVERY) if line["kind"] == "review"]

    assert found == [("open", tip, None, sf.REVIEWED_PRODUCT, ["parser"]), ("reply", broken, None, sf.REVIEWED_PRODUCT, ["parser"])]


def test_s_replays_by_the_time_of_each_change_so_that_starting_again_misses_none(isolated):
    sf.seed(isolated, sf.PRODUCTS | {"issues/1-a.md": sf.issue("A", state="todo"), "issues/2-b.md": sf.issue("B", state="todo")})
    path = sf.state_path(isolated)
    later = sf.hand_commit(path, {"issues/1-a.md": sf.issue("A", state="paused")}, message="Pause A by hand\n", when=sf.T2)
    earlier = sf.hand_commit(path, {"issues/2-b.md": sf.issue("B", state="paused")}, message="Pause B by hand, dated before\n", when=sf.T2 - 100)
    where = store.repository()
    assert where is not None

    def replayed(when: int) -> list[tuple[str, str]]:
        return [(line["name"], line["commit"]) for line in watch.lines(where, watch.since(where, when, watch.tips(where)), EVERY)]

    first = replayed(sf.T1)
    again = replayed(common.seconds(sf.iso(sf.T2 - 100)))

    assert first == [("2-b", earlier), ("1-a", later)]
    assert again == first


def test_a_line_is_known_by_its_commit_kind_name_event_and_asset_among_the_lines_of_one_commit(isolated):
    sf.seed(isolated, sf.PRODUCTS | {"issues/1-a.md": sf.issue("A", state="todo"), "projects/1-a.md": sf.project("A")})
    path = sf.state_path(isolated)
    where = store.repository()
    assert where is not None
    before = watch.tips(where)
    files = {"issues/1-a.md": sf.issue("A, changed", state="todo"), "projects/1-a.md": sf.project("A, changed"), "assets/issues/1-a/one.png": b"one", "assets/issues/1-a/two.png": b"two"}
    sf.hand_commit(path, files, message="Change the issue and the project A and attach two files by hand\n")

    found = lines_since(before)
    pairs = [(line["commit"], line["name"]) for line in found]
    without_kind = [(line["commit"], line["name"], line["event"], line.get("asset")) for line in found]
    known = [(line["commit"], line["kind"], line["name"], line["event"], line.get("asset")) for line in found]

    assert [(line["kind"], line["event"]) for line in found] == [("issue", "file"), ("project", "file"), ("issue", "attach"), ("issue", "attach")]
    assert len(set(pairs)) == 1
    # The file lines of an issue and of a project of one name differ by their kind alone.
    assert len(set(without_kind)) == 3
    assert len(set(known)) == len(known) == 4
