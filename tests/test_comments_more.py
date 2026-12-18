"""The comments on issues and projects where the oracle tests do not decide, each as a review's thread behaves or as
the command reads plainly: resolving a resolved thread and reopening an open one, comments with -u and -j together,
a quote with no lines under it, the forms of -l, lines past the end of a file of one line, an empty message from the
command, a version that is no version of the comments, the lines wait prints, the caller's name, a ref this version
does not read, the summary without a state repository, the addresses of the page that open at a thread, and a
thread on lines that main changed or moved since the commit it was written on."""

import json
import os
import sys
from pathlib import Path

import pytest

import gitfixtures as g
import statecases as cases
import statefixtures as sf
from conftest import REVIEWER, WEBUSER, comment_problems
from test_deploy import backup

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "src" / "coduck" / "page" / "index.html"
ISSUE = "19-wait-misses-a-comment"
TITLE = "Wait misses a comment"
TEXT = "A wait that starts before the first comment\nnever wakes when the reviewer writes one."
ISSUE_PATH = f"issues/{ISSUE}.md"
SHORT = "21-a-title-alone"
PROJECT = "1-comments-everywhere"
FILES = sf.PRODUCTS | {ISSUE_PATH: sf.issue(TITLE, state="todo", text=TEXT), f"issues/{SHORT}.md": "# A title alone\n", f"projects/{PROJECT}.md": sf.project("Comments everywhere", issues=[ISSUE])}
ROUTE = f"/api/issues/{ISSUE}/comments"
AS_THE_WEB_USER = f"the name that -n gives, eva, is the name of {WEBUSER}, {REVIEWER}, ignoring case: the server writes as {WEBUSER}, so a command writes under another name"
# The text's two lines, 7 and 8 of the file, pushed down to 8 and 9 by a line put above them.
MOVED = sf.issue(TITLE, state="todo", text="One line comes first now.\n" + TEXT)
REAL_GIT = next(str(Path(folder) / "git") for folder in os.environ["PATH"].split(os.pathsep) if (Path(folder) / "git").is_file())
STEPPING_GIT = """#!{python}
import os
import subprocess
import sys

args = sys.argv[1:]
if {verb!r} in args and any(arg.startswith("refs/coduck/comments/") for arg in args) and not os.path.exists({marker!r}):
    open({marker!r}, "x").close()
    for step in {steps!r}:
        subprocess.run(step, env=dict(os.environ, PATH={path!r}, GIT_DIR={state!r}), cwd={cwd!r}, stdin=subprocess.DEVNULL, check=True)
os.execv({git!r}, [{git!r}, *args])
"""
REFUSING_GIT = """#!/bin/sh
for arg do
    case $arg in
        update-ref) updating=1 ;;
        refs/coduck/comments/*) comments=1 ;;
    esac
done
if [ -n "$updating" ] && [ -n "$comments" ]; then
    echo try >> {count}
    echo "refused by the test" >&2
    exit 1
fi
exec {git} "$@"
"""
F = cases.F


def unreadable(ref: str, why: str) -> str:
    return f"the comments ref {ref} holds what this version cannot read: {why}"


def replaced(name: str = ISSUE) -> str:
    return f"the comments on issue {name} were replaced while this was written; nothing is written"


def stepping_git(folder: Path, state: Path, verb: str, steps: list[list[str]]) -> tuple[dict[str, str], Path]:
    """A PATH whose git takes the steps first, the first time a command runs git's verb on a comments ref, each step
    a command run with the real git first on the PATH and GIT_DIR naming the state repository, as another writer
    would; also the file that marks that the steps ran."""
    folder.mkdir()
    marker, wrapper = folder / "stepped", folder / "git"
    wrapper.write_text(STEPPING_GIT.format(python=sys.executable, verb=verb, marker=str(marker), steps=steps, path=os.environ["PATH"], state=str(state), cwd=str(folder), git=REAL_GIT))
    wrapper.chmod(0o755)
    return {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}, marker


def refusing_git(folder: Path) -> tuple[dict[str, str], Path]:
    """A PATH whose git refuses every update of a comments ref, as if another writer always moved it first, and the
    file with a line for each try."""
    folder.mkdir()
    count, wrapper = folder / "tries", folder / "git"
    wrapper.write_text(REFUSING_GIT.format(count=count, git=REAL_GIT))
    wrapper.chmod(0o755)
    return {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}, count


def main_with(state: Path, files: dict) -> tuple[str, str]:
    """A commit on main of the state repository with the files given in place of theirs, which main does not point
    at yet, and the commit main points at."""
    old = sf.main(state)
    assert old is not None
    return sf.make_commit(state, sf.tree_of(state, sf.with_files(state, sf.entries_at(state, old), files)), [old], "Change the files by hand\n", sf.HAND, sf.T1), old


def hand_comment(state: Path, body: str) -> list[str]:
    """The step of a hand that adds a thread of one message to the issue's comments, rule 382: a commit made now by
    plumbing on the ref's tip, or as its first commit, which a plain update of the ref sets as the step runs."""
    tip = sf.comment_tip(state, "issues", ISSUE)
    events = [{"type": "open", "author": "rival-session", "role": "agent", "at": TIME}, {"type": "message", "author": "rival-session", "role": "agent", "at": TIME, "body": body}]
    files = {"threads/0badc0de.jsonl": "".join(json.dumps(event) + "\n" for event in events)}
    if tip is None:
        files["comments.json"] = json.dumps({"format": 3, "kind": "issue", "name": ISSUE})
    entries = {} if tip is None else sf.entries_at(state, tip)
    commit = sf.make_commit(state, sf.tree_of(state, sf.with_files(state, entries, files)), [] if tip is None else [tip], "Comment by hand\n", "rival-session", sf.T1)
    return [REAL_GIT, "update-ref", sf.comments_ref("issues", ISSUE), commit, tip or ""]


def seeded(isolated) -> Path:
    sf.seed(isolated, FILES)
    return sf.state_path(isolated)


def outdated(lines: tuple[int, int], blob: str) -> str:
    """The refusal of a thread on lines that main changed since the text it was written on, rule 353."""
    return f"a thread on lines {lines[0]} to {lines[1]} of {ISSUE_PATH} at the text {blob} would be outdated at once; its blob must be a text the file had on main of the state repository, and its lines unchanged from there to main"


def text_at(state: Path, commit: str | None, path: str = ISSUE_PATH) -> str:
    """The blob of the file at the path in the commit of main, which an anchor on its lines names, rule 353."""
    return g.git(state, "rev-parse", f"{commit}:{path}").strip()


def main_moved_at_the_write(folder: Path, state: Path, file: str) -> tuple[dict[str, str], str, Path]:
    """A PATH whose git moves main of the state repository to a commit that holds the issue's file given, the first
    time a command reads a comments ref, which it does as it writes; also that commit and the file that marks that the
    move ran."""
    new, old = main_with(state, {ISSUE_PATH: file})
    env, marker = stepping_git(folder, state, "for-each-ref", [[REAL_GIT, "update-ref", "refs/heads/main", new, old]])
    return env, new, marker


def test_resolving_a_resolved_thread_and_reopening_an_open_one_change_nothing_and_say_the_state(coduck, server, isolated, note, tmp_path):
    path = seeded(isolated)
    ref = sf.comments_ref("issues", ISSUE)
    coduck.ok(tmp_path, "issue", "comment", "19", note("A thread that is resolved twice."))
    (tid,) = sf.comment_threads(path, "issues", ISSUE)

    said = [coduck(tmp_path, "issue", verb, "19", tid) for verb in ("reopen", "resolve", "resolve")]
    after_the_commands = g.version_of(path, ref)
    answered = [server.comment("issues", ISSUE, verb, thread=tid) for verb in ("resolve", "reopen", "reopen")]
    events = sf.untimed(sf.comment_threads(path, "issues", ISSUE)[tid])[2:]

    # Rules 370 and 392: a thread in the state the action sets already is NOTHING, which makes no commit.
    assert [sf.outcome(result) for result in said] == [(0, f"thread {tid} of issue {ISSUE}: {state}\n", "") for state in ("open", "resolved", "resolved")]
    assert [(answer.status, answer.json["version"]) for answer in answered] == [(200, after_the_commands), (200, g.version_of(path, ref)), (200, g.version_of(path, ref))]
    assert after_the_commands != g.version_of(path, ref)
    assert [(event["type"], event["role"]) for event in events] == [("resolve", "agent"), ("reopen", "reviewer")]
    assert len(sf.log(path, ref)) == 3
    assert [thread["state"] for thread in server.comments("issues", ISSUE)["threads"]] == ["open"]


def test_comments_with_u_and_j_prints_the_servers_view_with_the_threads_that_wait_on_the_caller(coduck, server, isolated, note, tmp_path):
    path = seeded(isolated)
    asked = server.new_comment("issues", ISSUE, "Does the wait start before the ref exists?")
    coduck.ok(tmp_path, "issue", "comment", "-l", "7-8", "19", note("The agent's own thread."))
    own = sf.thread_with(sf.comment_threads(path, "issues", ISSUE), "The agent's own thread.")

    shown = coduck(tmp_path, "issue", "show", "-u", "-j", "19")
    other = coduck(tmp_path, "-n", "other-session", "issue", "show", "-j", "-u", "19")
    view = server.comments("issues", ISSUE)

    assert shown.status == other.status == 0, shown.err + other.err
    assert json.loads(shown.out) == view | {"threads": [thread for thread in view["threads"] if thread["id"] == asked]}
    assert json.loads(other.out) == view
    assert {thread["id"] for thread in view["threads"]} == {asked, own}


def test_a_quote_needs_the_lines_it_was_selected_in_and_holds_a_word(server, isolated):
    main = sf.seed(isolated, FILES)
    path = sf.state_path(isolated)
    on = {"startLine": 7, "endLine": 8, "blob": text_at(path, main)}

    answers = [
        server.comment("issues", ISSUE, "thread", body="A quote of no lines.", quote="never wakes"),
        server.comment("issues", ISSUE, "thread", body="A quote of nothing.", anchor=on, quote=""),
    ]

    assert [(answer.status, answer.json) for answer in answers] == [
        (400, {"error": "a quote is of the lines a thread is on, so it comes with an anchor"}),
        (400, {"error": "a quote is the words the reader selected, one line of 1 to 300 characters"}),
    ]
    assert sf.comment_tip(path, "issues", ISSUE) is None


def test_l_takes_line_n_or_lines_n_to_m_counted_from_1(coduck, isolated, note, tmp_path):
    path = seeded(isolated)
    message = note("On lines that are no lines.")
    forms = ["0", "0-2", "8-7", "a", "7-", "-7", "1-2-3", "７"]

    refused = {given: coduck(tmp_path, "issue", "comment", "-l", given, "19", message) for given in forms}

    assert {given: (result.status, result.out) for given, result in refused.items()} == dict.fromkeys(forms, (2, ""))
    assert [given for given, result in refused.items() if f"not line N or lines N-M, counted from 1 with N at most M: {given}\n" not in result.err] == []
    assert g.refs(path, sf.COMMENTS) == {}


def test_lines_past_the_end_of_a_file_of_one_line_are_said_in_the_singular(coduck, server, isolated, note, tmp_path):
    main = sf.seed(isolated, FILES)
    path = sf.state_path(isolated)

    past = coduck(tmp_path, "issue", "comment", "-l", "2", "21", note("Past the end."))
    from_the_page = server.comment("issues", SHORT, "thread", body="Past the end.", anchor={"startLine": 1, "endLine": 2, "blob": text_at(path, main, f"issues/{SHORT}.md")})
    on_it = coduck(tmp_path, "issue", "comment", "-l", "1", "21", note("On its one line."))
    (tid,) = sf.comment_threads(path, "issues", SHORT)

    assert sf.outcome(past) == (1, "", f"coduck: issues/{SHORT}.md has 1 line; line 2 is not in it\n")
    assert (from_the_page.status, from_the_page.json) == (400, {"error": f"issues/{SHORT}.md has 1 line; lines 1 to 2 are not in it"})
    assert sf.outcome(on_it) == (0, f"thread {tid} on issue {SHORT}, line 1\n", "")
    assert sf.untimed(sf.comment_threads(path, "issues", SHORT)[tid])[0]["lines"] == ["# A title alone"]


def test_the_command_refuses_a_message_of_space_alone(coduck, isolated, note, tmp_path):
    path = seeded(isolated)
    coduck.ok(tmp_path, "issue", "comment", "19", note("A thread to answer."))
    (tid,) = sf.comment_threads(path, "issues", ISSUE)
    before = sf.comment_tip(path, "issues", ISSUE)

    refused = [coduck(tmp_path, "issue", "comment", "19", note("  \n")), coduck(tmp_path, "issue", "reply", "19", tid, note("\t\n")), coduck(tmp_path, "project", "comment", "1", note("\n"))]

    assert [sf.outcome(result) for result in refused] == [(1, "", "coduck: a message holds more than space\n")] * 3
    assert sf.comment_tip(path, "issues", ISSUE) == before
    assert sf.comment_tip(path, "projects", PROJECT) is None


def test_wait_refuses_a_version_that_is_no_version_of_the_comments(coduck, isolated, note, tmp_path):
    path = seeded(isolated)
    coduck.ok(tmp_path, "issue", "comment", "19", note("A thread to wait on."))
    tip = g.commit_of(path, sf.comments_ref("issues", ISSUE))
    given = {("19", "0" * 40): ISSUE, ("19", sf.main(path)): ISSUE, ("19", tip[:12]): ISSUE, ("21", tip): SHORT}

    refused = {key: coduck(tmp_path, "issue", "wait", "-s", key[1], "-t", "0", key[0]) for key in given}

    assert {key: sf.outcome(result) for key, result in refused.items()} == {key: (1, "", f"coduck: {key[1]} is no version of the comments on issue {name}; comments prints the current one\n") for key, name in given.items()}


def test_wait_prints_each_comment_under_its_subject_and_says_when_there_is_none(coduck, server, isolated, note, tmp_path):
    main = sf.seed(isolated, FILES)
    path = sf.state_path(isolated)
    whole = server.new_comment("issues", ISSUE, "Does the wait print this?")
    on_lines = server.new_comment("issues", ISSUE, "And this, on two lines?", anchor={"startLine": 7, "endLine": 8, "blob": text_at(path, main)})
    tip = g.commit_of(path, sf.comments_ref("issues", ISSUE))
    threads = sf.comment_threads(path, "issues", ISSUE)

    woke = coduck(tmp_path, "issue", "wait", "-t", "0", "19")
    coduck.ok(tmp_path, "issue", "reply", "19", whole, note("It does."))
    own = g.commit_of(path, sf.comments_ref("issues", ISSUE))
    after_its_own = coduck(tmp_path, "issue", "wait", "-t", "0", "19")
    with_no_ref = coduck(tmp_path, "issue", "wait", "-t", "0", "21")

    assert sf.outcome(woke) == (
        0,
        "\n".join([
            f"comment on issue {ISSUE}",
            f"  thread {whole} on the issue",
            f"    {REVIEWER} at {threads[whole][1]['at']}:",
            "      Does the wait print this?",
            f"comment on issue {ISSUE}",
            f"  thread {on_lines} on lines 7 to 8",
            f"    on {ISSUE_PATH}, lines 7 to 8 at {text_at(path, main)}:",
            "    | A wait that starts before the first comment",
            "    | never wakes when the reviewer writes one.",
            f"    {REVIEWER} at {threads[on_lines][1]['at']}:",
            "      And this, on two lines?",
            f"version: {g.version_of(path, tip)}",
        ])
        + "\n",
        "",
    )
    assert sf.outcome(after_its_own) == (1, "", f"no news on issue {ISSUE} since {g.version_of(path, own)}\n")
    assert sf.outcome(with_no_ref) == (1, "", f"no news on issue {SHORT}\n")


def test_the_caller_named_as_the_web_user_is_refused_only_where_the_caller_counts(coduck, server, isolated, tmp_path):
    seeded(isolated)
    server.new_comment("issues", ISSUE, "A thread for anyone.")

    counting = [coduck(tmp_path, "-n", "eva", "issue", "show", "-u", "19"), coduck(tmp_path, "-n", "eva", "issue", "wait", "-t", "0", "19")]
    reading = [coduck(tmp_path, "-n", "eva", "issue", "comments", "19"), coduck(tmp_path, "-n", "eva", "issue", "comments", "-j", "19")]

    assert [sf.outcome(result) for result in counting] == [(1, "", f"coduck: {AS_THE_WEB_USER}\n")] * 2
    assert [result.status for result in reading] == [0, 0], reading[0].err
    assert reading[0].out == coduck.ok(tmp_path, "issue", "comments", "19").out


NO_RECORD = f"its comments.json is no record of issue {ISSUE} in format 3"
NO_EVENT = "line 3 of threads/{tid}.jsonl is no event of a thread in format 3"
TIME = "2026-12-03T10:00:00+00:00"


def line_of(kind: str, **fields: object) -> str:
    """A line of a thread's log that holds an event of the kind, by a session on the agent's side unless the fields
    say another, with the fields given."""
    return json.dumps({"type": kind, "author": "a-session", "role": "agent", "at": TIME} | fields) + "\n"


# Each way a comments ref can hold what this version cannot read, as the files it changes, a text for a log meaning
# that text after the log's two events, and what the refusal says is wrong.
DAMAGES = {
    "another format": ({"comments.json": json.dumps({"format": 4, "kind": "issue", "name": ISSUE})}, NO_RECORD),
    "the format before": ({"comments.json": json.dumps({"format": 2, "kind": "issue", "name": ISSUE})}, NO_RECORD),
    "a format of true": ({"comments.json": json.dumps({"format": True, "kind": "issue", "name": ISSUE})}, NO_RECORD),
    "a format of 3.0": ({"comments.json": '{"format": 3.0, "kind": "issue", "name": "' + ISSUE + '"}'}, NO_RECORD),
    "another kind and name": ({"comments.json": json.dumps({"format": 3, "kind": "project", "name": PROJECT})}, NO_RECORD),
    "a field more": ({"comments.json": json.dumps({"format": 3, "kind": "issue", "name": ISSUE, "also": 1})}, NO_RECORD),
    "no JSON": ({"comments.json": "format 3\n"}, NO_RECORD),
    "nested deeper than JSON is read": ({"comments.json": "[" * 100_000 + "]" * 100_000}, NO_RECORD),
    "no comments.json": ({"comments.json": None}, NO_RECORD),
    "a stray file": ({"notes.txt": "A note.\n"}, "it holds notes.txt, which is neither comments.json nor the log of a thread"),
    "a log of another name": ({"threads/notes.jsonl": ""}, "it holds threads/notes.jsonl, which is neither comments.json nor the log of a thread"),
    "a link": ({"threads/0badc0de.jsonl": cases.Link("elsewhere")}, "threads/0badc0de.jsonl is a link, not a plain file"),
    "a line that is no JSON": ("not json\n", "line 3 of threads/{tid}.jsonl is no event of a thread in format 3"),
    "an event of no type": ("{}\n", "line 3 of threads/{tid}.jsonl is no event of a thread in format 3"),
    "an event that is no object": ("3\n", "line 3 of threads/{tid}.jsonl is no event of a thread in format 3"),
    "through on the agent's side": (json.dumps({"type": "message", "author": "a-session", "role": "agent", "through": "b-session", "at": TIME, "body": "Hi."}) + "\n", "line 3 of threads/{tid}.jsonl is no event of a thread in format 3"),
    "lines that run backwards": (json.dumps({"type": "open", "author": "a-session", "role": "agent", "at": TIME, "anchor": {"path": ISSUE_PATH, "side": "new", "startLine": 8, "endLine": 7, "commit": "a" * 40}, "lines": []}) + "\n", "line 3 of threads/{tid}.jsonl is no event of a thread in format 3"),
    "a log that is no text": (b"\xff\n", "line 3 of threads/{tid}.jsonl is no event of a thread in format 3"),
    # What format 3 added to an event, rules 601, 602, 603 and 607: the id of a message, the address of its comment,
    # the edit of a message and the mark of the mirrored thread.
    "a message whose id holds capitals": (line_of("message", id="ABCDEF12", body="Hi."), NO_EVENT),
    "a message whose id holds seven digits": (line_of("message", id="0badc0d", body="Hi."), NO_EVENT),
    "a message whose id is a number": (line_of("message", id=12345678, body="Hi."), NO_EVENT),
    "a message whose address holds a space": (line_of("message", id="0badc0de", body="Hi.", comment="two words"), NO_EVENT),
    "a message whose address is empty": (line_of("message", id="0badc0de", body="Hi.", comment=""), NO_EVENT),
    "an edit that changes nothing": (line_of("edit", message="#1"), NO_EVENT),
    "an edit that names no message": (line_of("edit", body="Hi."), NO_EVENT),
    "an edit that names its message in words": (line_of("edit", message="the second", body="Hi."), NO_EVENT),
    "an edit of the message at place 0": (line_of("edit", message="#0", body="Hi."), NO_EVENT),
    "an edit of a message by seven hex digits": (line_of("edit", message="0badc0d", body="Hi."), NO_EVENT),
    "an edit to a body of white space": (line_of("edit", message="#1", body=" \n"), NO_EVENT),
    "an edit to an address that holds a space": (line_of("edit", message="#1", comment="two words"), NO_EVENT),
    "an edit that came through a session": (line_of("edit", author="Eva", role="reviewer", through="b-session", message="#1", body="Hi."), NO_EVENT),
    "a mirror with a body": (line_of("mirror", body="Hi."), NO_EVENT),
    "a mirror that came through a session": (line_of("mirror", author="Eva", role="reviewer", through="b-session"), NO_EVENT),
}


@pytest.mark.parametrize("damage", DAMAGES, ids=list(DAMAGES))
def test_a_ref_this_version_cannot_read_is_refused_as_a_whole_and_left_out_of_the_summary(damage, coduck, server, isolated, note, tmp_path):
    path = seeded(isolated)
    tid = server.new_comment("issues", ISSUE, "A thread in a ref that changes by hand.")
    server.new_comment("projects", PROJECT, "A thread that stays readable.")
    ref = sf.comments_ref("issues", ISSUE)
    old = g.commit_of(path, ref)
    files, why = DAMAGES[damage]
    if not isinstance(files, dict):
        log = f"threads/{tid}.jsonl"
        files = {log: sf.comment_files(path, "issues", ISSUE)[log].encode() + (files if isinstance(files, bytes) else files.encode())}
    by_hand = sf.make_commit(path, sf.tree_of(path, sf.with_files(path, sf.entries_at(path, old), files)), [old], "Change the comments by hand\n", sf.HAND, sf.T1)
    g.git(path, "update-ref", ref, by_hand, old)
    watched = server.get("/api/state/watch").expect_ok().json["comments"]

    answers = [server.get(ROUTE), server.comment("issues", ISSUE, "reply", thread=tid, body="To it."), server.comment("issues", ISSUE, "thread", body="Into it."), server.comment("issues", ISSUE, "resolve", thread=tid)]
    said = [
        coduck(tmp_path, "issue", "comments", "19"),
        coduck(tmp_path, "issue", "comments", "-j", "19"),
        coduck(tmp_path, "issue", "comment", "19", note("Into it.")),
        coduck(tmp_path, "issue", "reply", "19", tid, note("To it.")),
        coduck(tmp_path, "issue", "reopen", "19", tid),
        coduck(tmp_path, "-n", "fresh-session", "issue", "wait", "-t", "0", "19"),
        coduck(tmp_path, "issue", "wait", "-t", "0", "19"),
        coduck(tmp_path, "issue", "wait", "-s", old, "-t", "0", "19"),
    ]
    summary = server.get("/api/comments")
    kept = sf.comment_tip(path, "issues", ISSUE)
    # The check after every test reads each comments ref in its schemas, and this one is in none on purpose.
    g.git(path, "update-ref", "-d", ref)

    refusal = unreadable(ref, why.format(tid=tid))
    assert [(answer.status, answer.json) for answer in answers] == [(409, {"error": refusal, "digest": watched}), *[(409, {"error": refusal})] * 3]
    assert [sf.outcome(result) for result in said] == [(1, "", f"coduck: {refusal}\n")] * len(said)
    assert kept == by_hand
    assert (summary.status, set(summary.json["issues"]), set(summary.json["projects"]), summary.json["digest"]) == (200, set(), {PROJECT}, watched)


def test_a_log_that_holds_each_event_of_format_3_written_by_hand_is_read(coduck, server, isolated, tmp_path):
    path = seeded(isolated)
    tid = server.new_comment("issues", ISSUE, "A thread in a ref that changes by hand.")
    ref = sf.comments_ref("issues", ISSUE)
    old = g.commit_of(path, ref)
    log = f"threads/{tid}.jsonl"
    (first,) = [event["id"] for event in sf.comment_threads(path, "issues", ISSUE)[tid] if event["type"] == "message"]
    added = [
        line_of("message", body="Of before."),
        line_of("message", id="0badc0de", body="Hi.", comment="https://example.test/c/1"),
        line_of("edit", message="#2", body="Of before, changed."),
        line_of("edit", message="0badc0de", comment="https://example.test/c/2"),
        line_of("mirror"),
    ]
    files = {log: sf.comment_files(path, "issues", ISSUE)[log].encode() + "".join(added).encode()}
    by_hand = sf.make_commit(path, sf.tree_of(path, sf.with_files(path, sf.entries_at(path, old), files)), [old], "Change the comments by hand\n", sf.HAND, sf.T1)
    g.git(path, "update-ref", ref, by_hand, old)

    (thread,) = json.loads(coduck.ok(tmp_path, "issue", "comments", "-j", "19").out)["threads"]

    # The events the table of damages spoils are read as they stand here, so each damage is refused for what it spoils.
    assert thread["mirrored"] is True
    assert {event["id"]: (event["body"], event["comment"], event["versions"]) for event in thread["events"] if event["type"] == "message"} == {
        first: ("A thread in a ref that changes by hand.", None, []),
        "#2": ("Of before, changed.", None, ["Of before."]),
        "0badc0de": ("Hi.", "https://example.test/c/2", []),
    }


def test_the_view_and_the_summary_carry_the_digest_the_watch_tells_as_comments(coduck, server, isolated, note, tmp_path):
    seeded(isolated)
    reads = [ROUTE, f"/api/issues/{SHORT}/comments", "/api/comments"]

    def read() -> tuple[str | None, list[str | None]]:
        return server.get("/api/state/watch").expect_ok().json["comments"], [server.get(route).expect_ok().json["digest"] for route in reads]

    before = read()
    server.new_comment("issues", ISSUE, "A thread on the issue.")
    first = read()
    version = server.comments("issues", ISSUE)["version"]
    server.new_comment("projects", PROJECT, "A thread on the project, which moves the digest and not the issue's ref.")
    second = read()
    printed = json.loads(coduck.ok(tmp_path, "issue", "comments", "-j", "19").out)
    waiting = json.loads(coduck.ok(tmp_path, "issue", "show", "-u", "-j", "19").out)

    assert before == (None, [None] * 3)
    assert [watched for watched, _ in (first, second)] == [first[0], second[0]] and first[0] != second[0]
    assert [digests for _, digests in (first, second)] == [[first[0]] * 3, [second[0]] * 3]
    assert server.comments("issues", ISSUE)["version"] == version
    assert (printed["digest"], waiting["digest"]) == (second[0], second[0])


def test_a_ref_that_holds_another_things_comments_gives_no_news_of_them(coduck, server, isolated, note, tmp_path):
    path = seeded(isolated)
    server.new_comment("issues", ISSUE, "A thread on the issue.")
    server.new_comment("issues", SHORT, "A thread on another issue.")
    ref, theirs = sf.comments_ref("issues", ISSUE), sf.comments_ref("issues", SHORT)
    g.git(path, "update-ref", ref, g.commit_of(path, theirs), g.commit_of(path, ref))

    waited = coduck(tmp_path, "-n", "fresh-session", "issue", "wait", "-t", "0", "19")
    shown = coduck(tmp_path, "issue", "comments", "19")
    summary = server.get("/api/comments").expect_ok().json
    g.git(path, "update-ref", "-d", ref)

    refusal = unreadable(ref, NO_RECORD)
    assert [sf.outcome(result) for result in (waited, shown)] == [(1, "", f"coduck: {refusal}\n")] * 2
    assert set(summary["issues"]) == {SHORT}


def test_without_a_state_repository_the_comments_read_as_none_and_make_nothing(coduck, server, isolated, note, tmp_path):
    state = isolated.state / "coduck" / "state.git"

    summary = server.get("/api/comments")
    view = server.get("/api/issues/1/comments")
    posted = server.comment("issues", "1", "thread", body="On nothing yet.")
    commented = coduck(tmp_path, "issue", "comment", "1", note("On nothing yet."))
    waited = coduck(tmp_path, "issue", "wait", "-t", "0", "1")

    assert (summary.status, summary.json) == (200, {"digest": None, "issues": {}, "projects": {}})
    assert [(answer.status, answer.json) for answer in (view, posted)] == [(404, {"error": "there is no issue 1"})] * 2
    assert [sf.outcome(result) for result in (commented, waited)] == [(1, "", "coduck: there is no issue 1\n")] * 2
    assert not state.exists()


def test_the_page_opens_at_a_thread_of_an_issue_or_a_project(server, isolated):
    seeded(isolated)
    page = INDEX.read_bytes()
    served = [f"/issues/{ISSUE}/thread/0badc0de", "/issues/19/thread/0badc0de/2", f"/projects/{PROJECT}/thread/0badc0de/123456"]
    not_served = ["/issues/19/thread", "/issues/19/thread/0badc0de/x", "/issues/19/thread/0badc0de/1234567", "/issues/19/thread/0badc0de/1/2", "/products/1-coduck/thread/0badc0de", "/inbox/19/thread/0badc0de"]

    answers = {address: server.get(address) for address in served + not_served}

    assert {address: (answers[address].status, answers[address].body == page) for address in served} == dict.fromkeys(served, (200, True))
    assert {address: (answers[address].status, answers[address].json) for address in not_served} == {address: (404, {"error": f"nothing at GET {address}"}) for address in not_served}


def test_the_page_may_comment_on_lines_that_moved_since_its_commit_and_not_on_lines_that_changed(server, isolated):
    first = sf.seed(isolated, FILES)
    path = sf.state_path(isolated)
    moved = sf.hand_commit(path, {ISSUE_PATH: MOVED})

    accepted = server.comment("issues", ISSUE, "thread", body="On lines that moved since.", anchor={"startLine": 7, "endLine": 8, "blob": text_at(path, first)})
    sits = {thread["id"]: (thread["anchor"]["blob"], thread["position"], thread["events"][0]["lines"]) for thread in server.comments("issues", ISSUE)["threads"]}
    version = sf.comment_tip(path, "issues", ISSUE)
    edited = sf.hand_commit(path, {ISSUE_PATH: MOVED.replace("never wakes", "never returns")})
    refused = [server.comment("issues", ISSUE, "thread", body="On lines that changed since.", anchor={"startLine": lines[0], "endLine": lines[1], "blob": text_at(path, commit)}) for lines, commit in (((7, 8), first), ((8, 9), moved))]
    on_main = server.comment("issues", ISSUE, "thread", body="On the lines as main holds them.", anchor={"startLine": 8, "endLine": 9, "blob": text_at(path, edited)})

    assert accepted.status == 200, accepted.body
    assert sits == {accepted.json["thread"]: (text_at(path, first), {"startLine": 8, "endLine": 9}, TEXT.split("\n"))}
    assert [(answer.status, answer.json) for answer in refused] == [(400, {"error": outdated(lines, text_at(path, commit))}) for lines, commit in (((7, 8), first), ((8, 9), moved))]
    assert on_main.status == 200, on_main.body
    assert len(sf.log(path, sf.comments_ref("issues", ISSUE))) == 2
    assert sf.log(path, sf.comments_ref("issues", ISSUE))[1].sha == version


def test_the_command_takes_main_as_it_is_when_it_writes_lines_that_moved_and_refuses_lines_that_changed(coduck, server, isolated, note, tmp_path):
    path = seeded(isolated)
    written_on = sf.main(path)

    moving, moved, moving_ran = main_moved_at_the_write(tmp_path / "moving", path, MOVED)
    accepted = coduck(tmp_path, "issue", "comment", "-l", "7-8", "19", note("On lines that move as it writes."), env=moving)
    (thread,) = server.comments("issues", ISSUE)["threads"]
    editing, edited, editing_ran = main_moved_at_the_write(tmp_path / "editing", path, MOVED.replace("never wakes", "never returns"))
    refused = coduck(tmp_path, "issue", "comment", "-l", "8-9", "19", note("On lines that change as it writes."), env=editing)

    assert (moving_ran.exists(), editing_ran.exists()) == (True, True)
    assert sf.outcome(accepted) == (0, f"thread {thread['id']} on issue {ISSUE}, lines 7 to 8\n", "")
    assert (thread["anchor"]["blob"], thread["position"], thread["events"][0]["lines"]) == (text_at(path, written_on), {"startLine": 8, "endLine": 9}, TEXT.split("\n"))
    assert sf.outcome(refused) == (1, "", f"coduck: {outdated((8, 9), text_at(path, moved))}\n")
    assert sf.main(path) == edited
    assert len(sf.log(path, sf.comments_ref("issues", ISSUE))) == 1


@pytest.mark.parametrize("verb", ["comment", "reply", "resolve"])
def test_every_try_of_a_write_needs_the_things_file_on_main_as_it_stands_then(verb, coduck, server, isolated, note, tmp_path):
    path = seeded(isolated)
    tid = server.new_comment("issues", ISSUE, "A thread to act on.")
    gone, old = main_with(path, {ISSUE_PATH: None})
    env, ran = stepping_git(tmp_path / "stepping", path, "update-ref", [hand_comment(path, "The rival's comment."), [REAL_GIT, "update-ref", "refs/heads/main", gone, old]])
    given = {"comment": ("19", note("On an issue that goes.")), "reply": ("19", tid, note("To an issue that goes.")), "resolve": ("19", tid)}[verb]

    result = coduck(tmp_path, "issue", verb, *given, env=env)

    assert ran.exists()
    assert sf.outcome(result) == (1, "", f"coduck: there is no issue {ISSUE}\n")
    assert sf.main(path) == gone
    assert [commit.author_name for commit in sf.log(path, sf.comments_ref("issues", ISSUE))] == ["rival-session", REVIEWER]


def test_a_write_whose_ref_vanished_or_was_replaced_meanwhile_writes_nothing(coduck, server, start_server, isolated, note, tmp_path):
    # With a remote, the sync would replay the comments ref the hand deleted or replaced between the test's own steps.
    sf.seed(isolated, FILES, remote=False)
    path = sf.state_path(isolated)
    ref = sf.comments_ref("issues", ISSUE)
    tid = server.new_comment("issues", ISSUE, "A thread on the issue.")
    deleting = stepping_git(tmp_path / "deleting-a-reply", path, "update-ref", [[REAL_GIT, "update-ref", "-d", ref]])[0]
    replied = coduck(tmp_path, "issue", "reply", "19", tid, note("To a thread that goes."), env=deleting)
    after_the_reply = sf.comment_tip(path, "issues", ISSUE)
    server.new_comment("issues", ISSUE, "A thread on the issue again.")
    deleting = stepping_git(tmp_path / "deleting-a-thread", path, "update-ref", [[REAL_GIT, "update-ref", "-d", ref]])[0]
    started = coduck(tmp_path, "issue", "comment", "19", note("A thread while the ref goes."), env=deleting)
    after_the_thread = sf.comment_tip(path, "issues", ISSUE)
    server.new_comment("issues", ISSUE, "A thread on the issue once more.")
    tip = g.commit_of(path, ref)
    unrelated = sf.make_commit(path, g.commit_info(path, tip).tree, [], "Bring in the comments again\n", sf.HAND, sf.T1)
    replacing = stepping_git(tmp_path / "replacing", path, "update-ref", [[REAL_GIT, "update-ref", ref, unrelated, tip]])[0]
    on_another_history = coduck(tmp_path, "issue", "comment", "19", note("A thread while the ref is replaced."), env=replacing)
    after_the_replacing = sf.comment_tip(path, "issues", ISSUE)
    again = sf.make_commit(path, g.commit_info(path, tip).tree, [], "Bring in the comments once more\n", sf.HAND, sf.T2)
    wrapped = start_server(stepping_git(tmp_path / "replacing-for-the-server", path, "update-ref", [[REAL_GIT, "update-ref", ref, again, unrelated]])[0])
    from_the_page = wrapped.comment("issues", ISSUE, "thread", body="A thread from the page while the ref is replaced.")

    assert sf.outcome(replied) == (1, "", f"coduck: issue {ISSUE} has no thread {tid}\n")
    assert after_the_reply is None
    assert sf.outcome(started) == (1, "", f"coduck: {replaced()}\n")
    assert after_the_thread is None
    assert sf.outcome(on_another_history) == (1, "", f"coduck: {replaced()}\n")
    assert after_the_replacing == unrelated
    assert (from_the_page.status, from_the_page.json) == (409, {"error": replaced()})
    assert sf.comment_tip(path, "issues", ISSUE) == again


def test_a_thread_on_lines_is_checked_again_on_a_retry_after_a_clash(coduck, isolated, note, tmp_path):
    path = seeded(isolated)
    written_on = sf.main(path)
    edited, old = main_with(path, {ISSUE_PATH: sf.issue(TITLE, state="todo", text=TEXT.replace("never wakes", "never returns"))})
    env, ran = stepping_git(tmp_path / "stepping", path, "update-ref", [hand_comment(path, "The rival's comment."), [REAL_GIT, "update-ref", "refs/heads/main", edited, old]])

    refused = coduck(tmp_path, "issue", "comment", "-l", "7-8", "19", note("On lines that change while it writes."), env=env)

    assert ran.exists()
    assert sf.outcome(refused) == (1, "", f"coduck: {outdated((7, 8), text_at(path, str(written_on)))}\n")
    assert [events[1]["body"] for events in sf.comment_threads(path, "issues", ISSUE).values()] == ["The rival's comment."]


def test_fifty_refused_tries_answer_409_and_write_nothing(coduck, start_server, isolated, note, tmp_path):
    path = seeded(isolated)
    env, tries = refusing_git(tmp_path / "refusing")

    said = coduck(tmp_path, "issue", "comment", "19", note("Never written."), env=env)
    by_the_command = len(tries.read_text().splitlines())
    tries.unlink()
    answer = start_server(env).comment("issues", ISSUE, "thread", body="Never written.")

    refusal = f"could not update {sf.comments_ref('issues', ISSUE)}: refused by the test"
    assert sf.outcome(said) == (1, "", f"coduck: {refusal}\n")
    assert (answer.status, answer.json) == (409, {"error": refusal})
    assert by_the_command == len(tries.read_text().splitlines()) == 50
    assert sf.comment_tip(path, "issues", ISSUE) is None


def test_comments_never_prints_a_quote(coduck, server, isolated, tmp_path):
    main = sf.seed(isolated, FILES)
    path = sf.state_path(isolated)
    tid = server.new_comment("issues", ISSUE, "Is this where it gives up?", anchor={"startLine": 7, "endLine": 8, "blob": text_at(path, main)}, quote="wakes when the reviewer")
    events = sf.comment_threads(path, "issues", ISSUE)[tid]

    shown = coduck(tmp_path, "issue", "comments", "19")

    assert events[0]["quote"] == "wakes when the reviewer"
    assert sf.outcome(shown) == (
        0,
        "\n".join([
            f"issue {ISSUE}: {TITLE}",
            f"thread {tid} on lines 7 to 8, open, now lines 7 to 8",
            f"  on {ISSUE_PATH}, lines 7 to 8 at {text_at(path, main)}:",
            "  | A wait that starts before the first comment",
            "  | never wakes when the reviewer writes one.",
            f"  {REVIEWER} at {events[1]['at']}:",
            "    Is this where it gives up?",
            f"version: {g.version_of(path, sf.comments_ref('issues', ISSUE))}",
        ])
        + "\n",
        "",
    )


def test_the_text_line_of_a_file_without_a_title_heading(server, isolated):
    files = {
        "issues/22-no-title.md": f"{F}\nproduct: 1-coduck\nstate: todo\n{F}\nJust a text.\nAnd one more line.\n",
        "issues/23-text-alone.md": "\n\nA text alone.\n",
        "issues/24-a-line-before-the-title.md": f"{F}\nproduct: 1-coduck\nstate: todo\n{F}\nA line before the title.\n# The title\n\nThe text.\n",
        "issues/25-a-header-alone.md": f"{F}\nproduct: 1-coduck\nstate: todo\n{F}\n",
    }
    sf.seed(isolated, FILES | files)

    found = {name.removeprefix("issues/").removesuffix(".md"): server.comments("issues", name.removeprefix("issues/").removesuffix(".md"))["textLine"] for name in files}

    assert found == {"22-no-title": 5, "23-text-alone": 3, "24-a-line-before-the-title": 8, "25-a-header-alone": None}


def test_the_check_of_comments_refs_after_each_test_finds_a_stray_file_and_another_things_record(server, isolated):
    path = seeded(isolated)
    server.new_comment("issues", ISSUE, "A thread.")
    ref = sf.comments_ref("issues", ISSUE)
    tip = g.commit_of(path, ref)
    entries = sf.entries_at(path, tip)
    stray, another = (
        sf.make_commit(path, sf.tree_of(path, sf.with_files(path, entries, files)), [tip], "Change the comments by hand\n", sf.HAND, sf.T1)
        for files in ({"notes.txt": "A note.\n"}, {"comments.json": json.dumps({"format": 3, "kind": "issue", "name": SHORT})})
    )

    assert comment_problems(path, ref, tip) == []
    assert comment_problems(path, ref, stray) == [f"{ref} holds notes.txt, which no comments ref holds"]
    assert comment_problems(path, ref, another) == [f"{ref} holds the comments.json of issue {SHORT}"]


def test_the_backup_says_it_wrote_the_comments_beside_main(server, isolated, tmp_path):
    seeded(isolated)
    bundle = tmp_path / "bundles" / "state" / "state.bundle"
    server.new_comment("issues", ISSUE, "A thread on the issue.")
    one = backup(isolated, tmp_path / "bundles")
    server.new_comment("projects", PROJECT, "A thread on the project.")
    two = backup(isolated, tmp_path / "bundles")

    assert [(ran.returncode, ran.stdout, ran.stderr) for ran in (one, two)] == [
        (0, f"wrote main of the state repository and its 1 ref of comments to {bundle}\n", ""),
        (0, f"wrote main of the state repository and its 2 refs of comments to {bundle}\n", ""),
    ]
