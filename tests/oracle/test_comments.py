"""Comments on issues and projects through the command: each thing's comments in a ref of its own in the state
repository, which only grows and is never main; threads on the whole thing or on lines of its file, which follow
them through main; replies, resolve and reopen; what comments prints and what waits on the caller; posting for the
reviewer; wait; and the refusals."""

import json
import re
from itertools import pairwise
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

import followcases as fc
import gitfixtures as g
import statecases as cases
import statefixtures as sf
import storedfixtures as st
from conftest import AGENT, CLIUSER, REVIEWER, VERSION, WEBUSER, git_config, rival_git

F = cases.F
ROOT = Path(__file__).resolve().parents[2]
# Not under schema/, which holds the formats of a review alone.
SCHEMAS = ROOT / "src" / "coduck" / "stored" / "comments" / "3"
ID = re.compile(r"[0-9a-f]{8}")
TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:[+-][0-9]{2}:[0-9]{2}|Z)")
ISSUE = "19-wait-misses-a-comment"
TITLE = "Wait misses a comment"
TEXT = "A wait that starts before the first comment\nnever wakes when the reviewer writes one.\n\nIt should wake on the first comment too."
ISSUE_FILE = sf.issue(TITLE, state="todo", text=TEXT)
PROJECT = "1-comments-everywhere"
PROJECT_TITLE = "Comments everywhere"
BRIEF = "Threads on the issues and projects of the state repository.\nEach thread follows its lines through main."
OTHER = "20-the-summary-counts-twice"
OTHER_TITLE = "The summary counts twice"
NO_STATE = f"{F}\nproduct: 1-coduck\n{F}\n# Issue without state\n\nIts header has no state.\n"
FILES = sf.PRODUCTS | {
    f"issues/{ISSUE}.md": ISSUE_FILE,
    f"issues/{OTHER}.md": sf.issue(OTHER_TITLE, state="todo"),
    f"projects/{PROJECT}.md": sf.project(PROJECT_TITLE, issues=[ISSUE], text=BRIEF),
}
ISSUE_REF = sf.comments_ref("issues", ISSUE)
PROJECT_REF = sf.comments_ref("projects", PROJECT)
FORK = "fork-session"
NOTHING = "0badc0de"
# The address of a comment, a text that CoDuck keeps as it is given and never takes apart.
ADDRESS = "https://example.test/owner/pond/issues/7#comment-41"
NO_WEB_USER = f"-w posts the message as the reviewer, under the name that {WEBUSER} or else user.name gives, and git sets neither for the state repository"
AS_THE_WEB_USER = f"the name that -n gives, eva, is the name of {WEBUSER}, {REVIEWER}, ignoring case: the server writes as {WEBUSER}, so a command writes under another name"


def seeded(isolated, extra: dict | None = None) -> Path:
    """The state repository with the issue, another issue and the project, and the files given besides."""
    sf.seed(isolated, FILES | (extra or {}))
    return sf.state_path(isolated)


def file_lines(text: str, lines: tuple[int, int]) -> list[str]:
    return text.split("\n")[lines[0] - 1 : lines[1]]


def words(lines: tuple[int, int]) -> str:
    return f"line {lines[0]}" if lines[0] == lines[1] else f"lines {lines[0]} to {lines[1]}"


def anchor(path: str, lines: tuple[int, int], blob: str) -> dict:
    """An anchor as a comment on lines records it: on the new side of the thing's file, by the blob of the text it was
    written on, rule 353."""
    return {"path": path, "side": "new", "startLine": lines[0], "endLine": lines[1], "blob": blob}


def text_at(store, commit: str | None, path: str) -> str:
    """The blob of the file at the path in the commit of main."""
    return g.git(store, "rev-parse", f"{commit}:{path}").strip()


def event_lines(events: list[dict]) -> list[str]:
    """What comments prints of a thread's events below its head, as show prints those of a review's thread: for a
    thread on lines the lines it was written on, then each message, resolve and reopen with who wrote it and when."""
    out = []
    for event in events:
        who = event["author"] + (f" (through {event['through']})" if "through" in event else "")
        if event["type"] == "open" and "anchor" in event:
            on = event["anchor"]
            out += [f"  on {on['path']}, {words((on['startLine'], on['endLine']))} at {on.get('blob') or on['commit']}:", *(f"  | {line}" if line else "" for line in event["lines"])]
        elif event["type"] == "message":
            out += [f"  {who} at {event['at']}:", *(f"    {line}" if line else "" for line in event["body"].rstrip("\n").split("\n"))]
        elif event["type"] in ("resolve", "reopen"):
            out.append(f"  {who} {'resolved' if event['type'] == 'resolve' else 'reopened'} it at {event['at']}")
    return out


def last_line(out: str) -> str:
    return out.rstrip("\n").rsplit("\n", 1)[-1]


def test_a_comment_starts_a_thread_in_its_ref(coduck, isolated, note, tmp_path):
    path = seeded(isolated)
    main = sf.head(path)

    made = coduck(tmp_path, "issue", "comment", "19", note("The wait in the page test never returns."))
    assert made.status == 0, made.err
    threads = sf.comment_threads(path, "issues", ISSUE)
    files = sf.comment_files(path, "issues", ISSUE)
    commit = g.commit_info(path, ISSUE_REF)
    (tid,) = threads

    assert sf.outcome(made) == (0, f"thread {tid} on issue {ISSUE}\n", "")
    assert ID.fullmatch(tid)
    assert set(files) == {"comments.json", f"threads/{tid}.jsonl"}
    assert json.loads(files["comments.json"]) == {"format": 3, "kind": "issue", "name": ISSUE}
    assert sf.untimed(threads[tid]) == [
        {"type": "open", "author": AGENT, "role": "agent"},
        {"type": "message", "author": AGENT, "role": "agent", "body": "The wait in the page test never returns."},
    ]
    assert [bool(TIME.fullmatch(event["at"])) for event in threads[tid]] == [True, True]
    assert (commit.parents, commit.author_name, commit.author_email, commit.committer_name) == ([], AGENT, "", AGENT)
    assert st.without_action(commit.message) == f"comment on issue {ISSUE}\n\nRole: agent\nCoduck: {VERSION}\n"
    assert st.without_action_trailer(g.trailers(path, ISSUE_REF)) == ["Role: agent", f"Coduck: {VERSION}"]
    assert set(g.refs(path)) == {sf.MAIN, ISSUE_REF}
    assert sf.main(path) == main


def test_a_comment_on_lines_keeps_lines_and_the_text_they_were_written_on(coduck, server, isolated, note, tmp_path):
    path = seeded(isolated)
    main = sf.head(path)

    on_text = coduck(tmp_path, "issue", "comment", "-l", "7-8", "19", note("This is where the wait gives up."))
    on_header = coduck(tmp_path, "issue", "comment", "-l", "3", "19", note("Should this be in progress?"))
    at_the_end = coduck(tmp_path, "issue", "comment", "-l", "9-10", "19", note("The last line of the file."))
    server.put(f"/api/issues/{ISSUE}/state", {"value": "in progress"}).expect_ok()
    moved = sf.head(path)
    after_a_change = coduck(tmp_path, "issue", "comment", "-l", "7-8", "19", note("Main moved on before this one."))
    assert [result.status for result in (on_text, on_header, at_the_end, after_a_change)] == [0] * 4, on_text.err
    threads = sf.comment_threads(path, "issues", ISSUE)
    tids = {body: sf.thread_with(threads, body) for body in ("This is where the wait gives up.", "Should this be in progress?", "The last line of the file.", "Main moved on before this one.")}
    openings = {body: sf.untimed(threads[tid])[0] for body, tid in tids.items()}
    issue_path = f"issues/{ISSUE}.md"
    written_on, after = text_at(path, main, issue_path), text_at(path, moved, issue_path)

    assert [sf.outcome(result) for result in (on_text, on_header, at_the_end, after_a_change)] == [
        (0, f"thread {tids['This is where the wait gives up.']} on issue {ISSUE}, lines 7 to 8\n", ""),
        (0, f"thread {tids['Should this be in progress?']} on issue {ISSUE}, line 3\n", ""),
        (0, f"thread {tids['The last line of the file.']} on issue {ISSUE}, lines 9 to 10\n", ""),
        (0, f"thread {tids['Main moved on before this one.']} on issue {ISSUE}, lines 7 to 8\n", ""),
    ]
    assert openings == {
        "This is where the wait gives up.": {"type": "open", "author": AGENT, "role": "agent", "anchor": anchor(issue_path, (7, 8), written_on), "lines": file_lines(ISSUE_FILE, (7, 8))},
        "Should this be in progress?": {"type": "open", "author": AGENT, "role": "agent", "anchor": anchor(issue_path, (3, 3), written_on), "lines": ["state: todo"]},
        "The last line of the file.": {"type": "open", "author": AGENT, "role": "agent", "anchor": anchor(issue_path, (9, 10), written_on), "lines": ["", "It should wake on the first comment too."]},
        "Main moved on before this one.": {"type": "open", "author": AGENT, "role": "agent", "anchor": anchor(issue_path, (7, 8), after), "lines": file_lines(ISSUE_FILE, (7, 8))},
    }
    assert after != written_on


def test_lines_outside_the_file_are_refused(coduck, isolated, note, tmp_path):
    path = seeded(isolated)

    refused = {lines: coduck(tmp_path, "issue", "comment", "-l", lines, "19", note("Past the end.")) for lines in ("9-11", "11-12")}
    on_the_project = coduck(tmp_path, "project", "comment", "-l", "10-11", "1", note("Past the end of the brief."))

    assert {lines: sf.outcome(result) for lines, result in refused.items()} == {
        "9-11": (1, "", f"coduck: issues/{ISSUE}.md has 10 lines; lines 9 to 11 are not in it\n"),
        "11-12": (1, "", f"coduck: issues/{ISSUE}.md has 10 lines; lines 11 to 12 are not in it\n"),
    }
    assert sf.outcome(on_the_project) == (1, "", f"coduck: projects/{PROJECT}.md has 10 lines; lines 10 to 11 are not in it\n")
    assert g.refs(path, sf.COMMENTS) == {}


def test_reply_resolve_reopen(coduck, isolated, note, tmp_path):
    path = seeded(isolated)
    coduck.ok(tmp_path, "issue", "comment", "19", note("The wait reads no ref before the first comment."))
    (tid,) = sf.comment_threads(path, "issues", ISSUE)
    before = sf.comment_tip(path, "issues", ISSUE)

    replied = coduck(tmp_path, "issue", "reply", "19", tid, note("It reads main alone, which no comment moves."))
    resolved = coduck(tmp_path, "issue", "resolve", "19", tid)
    reopened = coduck(tmp_path, "issue", "reopen", "wait-misses-a-comment", tid)
    written = sf.comment_tip(path, "issues", ISSUE)
    missing = [coduck(tmp_path, "issue", "reply", "19", NOTHING, note("To no thread.")), coduck(tmp_path, "issue", "resolve", "19", NOTHING), coduck(tmp_path, "issue", "reopen", "19", NOTHING)]
    log = sf.log(path, ISSUE_REF)

    assert [sf.outcome(result) for result in (replied, resolved, reopened)] == [
        (0, f"reply in thread {tid} of issue {ISSUE}\n", ""),
        (0, f"thread {tid} of issue {ISSUE}: resolved\n", ""),
        (0, f"thread {tid} of issue {ISSUE}: open\n", ""),
    ]
    assert sf.untimed(sf.comment_threads(path, "issues", ISSUE)[tid])[2:] == [
        {"type": "message", "author": AGENT, "role": "agent", "body": "It reads main alone, which no comment moves."},
        {"type": "resolve", "author": AGENT, "role": "agent"},
        {"type": "reopen", "author": AGENT, "role": "agent"},
    ]
    assert [commit.message.split("\n", 1)[0] for commit in log] == [f"reopen thread {tid} of issue {ISSUE}", f"resolve thread {tid} of issue {ISSUE}", f"reply to thread {tid} of issue {ISSUE}", f"comment on issue {ISSUE}"]
    assert log[3].sha == before
    assert [st.without_action_trailer(g.trailers(path, commit.sha)) for commit in log[:3]] == [["Role: agent", f"Coduck: {VERSION}"]] * 3
    assert [sf.outcome(result) for result in missing] == [(1, "", f"coduck: issue {ISSUE} has no thread {NOTHING}\n")] * 3
    assert sf.comment_tip(path, "issues", ISSUE) == written


def test_comments_prints_threads_and_u_those_waiting(coduck, server, isolated, note, tmp_path):
    path = seeded(isolated)
    main = sf.head(path)
    whole = server.new_comment("issues", ISSUE, "Does the wait start before the ref exists?")
    coduck.ok(tmp_path, "issue", "comment", "-l", "7-8", "19", note("This is where the wait gives up."))
    on_lines = sf.thread_with(sf.comment_threads(path, "issues", ISSUE), "This is where the wait gives up.")
    server.comment("issues", ISSUE, "reply", thread=on_lines, body="Then it should wait for the first comment.\n\nAnd say so in its help.").expect_ok()
    answered = server.new_comment("issues", ISSUE, "Is there a test of the first comment?")
    coduck.ok(tmp_path, "issue", "reply", "19", answered, note("The test of wait starts before the first comment."))
    resolved = server.new_comment("issues", ISSUE, "The title could name the command.")
    server.comment("issues", ISSUE, "resolve", thread=resolved).expect_ok()
    server.post(f"/api/issues/{ISSUE}/labels", {"add": ["wait"]}).expect_ok()

    shown = coduck(tmp_path, "issue", "comments", "19")
    waiting = coduck(tmp_path, "issue", "show", "-u", "19")
    for_another = coduck(tmp_path, "-n", "other-session", "issue", "show", "-u", "19")
    none_yet = coduck(tmp_path, "issue", "comments", "20")
    threads = sf.comment_threads(path, "issues", ISSUE)
    tip = g.commit_of(path, ISSUE_REF)
    heads = {
        whole: f"thread {whole} on the issue, open",
        on_lines: f"thread {on_lines} on lines 7 to 8, open, now lines 9 to 10",
        answered: f"thread {answered} on the issue, open",
        resolved: f"thread {resolved} on the issue, resolved",
    }

    def printed(*tids: str, answered: tuple[str, ...] = ()) -> str:
        return "\n".join([f"issue {ISSUE}: {TITLE}", *(line for tid in sorted(tids) for line in [heads[tid] + (", shown for the answer after your last write" if tid in answered else ""), *event_lines(threads[tid])]), f"version: {g.version_of(path, tip)}"]) + "\n"

    assert sf.outcome(shown) == (0, printed(whole, on_lines, answered, resolved), "")
    # Rule 154: the reviewer wrote in the resolved thread after the caller's last write, the reply to answered.
    assert sf.outcome(waiting) == (0, printed(whole, on_lines, resolved, answered=(resolved,)), "")
    assert sf.outcome(for_another) == (0, printed(whole, on_lines, answered), "")
    assert sf.outcome(none_yet) == (0, f"issue {OTHER}: {OTHER_TITLE}\nversion: none\n", "")
    assert event_lines(threads[on_lines])[:3] == [f"  on issues/{ISSUE}.md, lines 7 to 8 at {text_at(path, main, f'issues/{ISSUE}.md')}:", "  | A wait that starts before the first comment", "  | never wakes when the reviewer writes one."]
    assert event_lines(threads[on_lines])[-4:] == [f"  {REVIEWER} at {threads[on_lines][-1]['at']}:", "    Then it should wait for the first comment.", "", "    And say so in its help."]


def test_comments_j_is_the_servers_view(coduck, server, isolated, note, tmp_path):
    seeded(isolated)
    server.new_comment("issues", ISSUE, "Does the wait start before the ref exists?")
    coduck.ok(tmp_path, "issue", "comment", "-l", "7-8", "19", note("This is where the wait gives up."))
    coduck.ok(tmp_path, "project", "comment", "-l", "9-10", "1", note("Say what a thread on a project is for."))
    asked = {("issues", ISSUE): "19", ("projects", PROJECT): "1", ("issues", OTHER): "20"}

    printed = {key: coduck(tmp_path, key[0].removesuffix("s"), "comments", "-j", given) for key, given in asked.items()}

    assert {key: result.status for key, result in printed.items()} == dict.fromkeys(asked, 0)
    assert {key: json.loads(result.out) for key, result in printed.items()} == {key: server.comments(*key) for key in asked}


def test_w_posts_for_the_reviewer_through_the_caller(coduck, server, isolated, note, tmp_path):
    path = seeded(isolated)
    main = sf.head(path)
    asked = server.new_comment("issues", ISSUE, "Should wait print the lines of a thread?")
    before = sf.comment_tip(path, "issues", ISSUE)

    replied = coduck(tmp_path, "-n", FORK, "issue", "reply", "-w", "19", asked, note("Yes, as we agreed."))
    replied_commit = g.commit_info(path, ISSUE_REF)
    started = coduck(tmp_path, "-n", FORK, "issue", "comment", "-w", "-l", "7-8", "19", note("Wait here, as we agreed."))
    started_commit = g.commit_info(path, ISSUE_REF)
    threads = sf.comment_threads(path, "issues", ISSUE)
    tid = sf.thread_with(threads, "Wait here, as we agreed.")
    tip = g.commit_of(path, ISSUE_REF)
    fork_waits = coduck(tmp_path, "-n", FORK, "issue", "wait", "-s", before, "-t", "1", "19")
    agent_waits = coduck(tmp_path, "issue", "wait", "-s", before, "-t", "1", "19")
    fork_shown = coduck(tmp_path, "-n", FORK, "issue", "show", "-u", "19")
    agent_shown = coduck(tmp_path, "issue", "show", "-u", "19")
    view = {thread["id"]: thread for thread in server.comments("issues", ISSUE)["threads"]}
    no_message = {verb: coduck(tmp_path, "-n", FORK, "issue", verb, "-w", *args) for verb, args in (("resolve", ("19", asked)), ("reopen", ("19", asked)), ("comments", ("19",)), ("wait", ("-t", "0", "19")))}
    posted = {"author": REVIEWER, "role": "reviewer", "through": FORK}

    assert sf.outcome(replied) == (0, f"reply in thread {asked} of issue {ISSUE}\n", "")
    assert sf.outcome(started) == (0, f"thread {tid} on issue {ISSUE}, lines 7 to 8\n", "")
    assert sf.untimed(threads[asked])[2:] == [{"type": "message", **posted, "body": "Yes, as we agreed."}]
    assert sf.untimed(threads[tid]) == [
        {"type": "open", **posted, "anchor": anchor(f"issues/{ISSUE}.md", (7, 8), text_at(path, main, f"issues/{ISSUE}.md")), "lines": file_lines(ISSUE_FILE, (7, 8))},
        {"type": "message", **posted, "body": "Wait here, as we agreed."},
    ]
    assert [(commit.author_name, commit.author_email, st.without_action(commit.message)) for commit in (replied_commit, started_commit)] == [
        (REVIEWER, "", f"reply to thread {asked} of issue {ISSUE}\n\nRole: reviewer\nThrough: {FORK}\nCoduck: {VERSION}\n"),
        (REVIEWER, "", f"comment on issue {ISSUE}\n\nRole: reviewer\nThrough: {FORK}\nCoduck: {VERSION}\n"),
    ]
    assert (fork_waits.status, fork_waits.out) == (1, "")
    assert agent_waits.status == 0, agent_waits.err
    assert ("Yes, as we agreed." in agent_waits.out, "Wait here, as we agreed." in agent_waits.out, last_line(agent_waits.out)) == (True, True, f"version: {g.version_of(path, tip)}")
    assert sf.outcome(fork_shown) == (0, f"issue {ISSUE}: {TITLE}\nversion: {g.version_of(path, tip)}\n", "")
    assert [line for line in agent_shown.out.split("\n") if line.startswith("thread ")] == [
        {asked: f"thread {asked} on the issue, open", tid: f"thread {tid} on lines 7 to 8, open, now lines 7 to 8"}[found] for found in sorted([asked, tid])
    ]
    assert {found: (thread["state"], thread["waiting"]) for found, thread in view.items()} == {asked: ("open", False), tid: ("open", False)}
    assert {verb: (result.status, "unrecognized arguments: -w" in result.err) for verb, result in no_message.items()} == dict.fromkeys(no_message, (2, True))
    assert sf.comment_tip(path, "issues", ISSUE) == tip


def test_w_needs_a_web_user_and_n_names_no_web_user(coduck, isolated, note, tmp_path):
    path = seeded(isolated)
    coduck.ok(tmp_path, "issue", "comment", "19", note("A thread to answer."))
    (tid,) = sf.comment_threads(path, "issues", ISSUE)
    before = sf.comment_tip(path, "issues", ISSUE)
    nameless = git_config({CLIUSER: AGENT})

    without_a_web_user = [
        coduck(tmp_path, "-n", FORK, "issue", "comment", "-w", "19", note("For the reviewer."), env=nameless),
        coduck(tmp_path, "-n", FORK, "issue", "reply", "-w", "19", tid, note("For the reviewer."), env=nameless),
        coduck(tmp_path, "-n", FORK, "project", "comment", "-w", "1", note("For the reviewer."), env=nameless),
    ]
    as_the_web_user = [
        coduck(tmp_path, "-n", "eva", "issue", "comment", "19", note("Under the reviewer's name.")),
        coduck(tmp_path, "-n", "eva", "issue", "reply", "19", tid, note("Under the reviewer's name.")),
        coduck(tmp_path, "-n", "eva", "issue", "resolve", "19", tid),
        coduck(tmp_path, "-n", "eva", "project", "comment", "1", note("Under the reviewer's name.")),
    ]
    refused_at = sf.comment_tip(path, "issues", ISSUE)
    plain = coduck(tmp_path, "issue", "reply", "19", tid, note("Without a web user the agent still answers."), env=nameless)

    assert [sf.outcome(result) for result in without_a_web_user] == [(1, "", f"coduck: {NO_WEB_USER}\n")] * 3
    assert [sf.outcome(result) for result in as_the_web_user] == [(1, "", f"coduck: {AS_THE_WEB_USER}\n")] * 4
    assert refused_at == before
    assert sf.comment_tip(path, "projects", PROJECT) is None
    assert sf.outcome(plain) == (0, f"reply in thread {tid} of issue {ISSUE}\n", "")
    assert g.commit_info(path, ISSUE_REF).parents == [before]


def test_wait_returns_on_a_comment_by_another_name(coduck, server, isolated, note, tmp_path):
    path = seeded(isolated)

    first = coduck.spawn(tmp_path, "issue", "wait", "-t", "30", "19")
    tid = server.new_comment("issues", ISSUE, "Does the wait start before the ref exists?")
    woke = coduck.finish(first, timeout=20)
    asked = g.commit_of(path, ISSUE_REF)
    coduck.ok(tmp_path, "issue", "reply", "19", tid, note("It starts before, and now it wakes."))
    answered = sf.comment_tip(path, "issues", ISSUE)
    after_its_own = coduck(tmp_path, "issue", "wait", "-t", "1", "19")
    after_its_own_given = coduck(tmp_path, "issue", "wait", "-s", asked, "-t", "1", "19")
    second = coduck.spawn(tmp_path, "issue", "wait", "-s", answered, "-t", "30", "wait-misses-a-comment")
    server.comment("issues", ISSUE, "reply", thread=tid, body="Good. Resolve it once the test is in.").expect_ok()
    woke_again = coduck.finish(second, timeout=20)
    tip = g.commit_of(path, ISSUE_REF)
    never_wrote = coduck(tmp_path, "-n", "other-session", "issue", "wait", "-t", "1", "19")

    assert woke.status == 0, woke.err
    assert ("Does the wait start before the ref exists?" in woke.out, last_line(woke.out)) == (True, f"version: {g.version_of(path, asked)}")
    assert [(result.status, result.out) for result in (after_its_own, after_its_own_given)] == [(1, "")] * 2
    assert woke_again.status == 0, woke_again.err
    assert ("Good. Resolve it once the test is in." in woke_again.out, "It starts before" in woke_again.out, last_line(woke_again.out)) == (True, False, f"version: {g.version_of(path, tip)}")
    assert never_wrote.status == 0, never_wrote.err
    assert [text in never_wrote.out for text in ("Does the wait start before the ref exists?", "It starts before, and now it wakes.", "Good. Resolve it once the test is in.")] == [True] * 3


def test_wait_times_out(coduck, isolated, note, tmp_path):
    seeded(isolated)
    coduck.ok(tmp_path, "issue", "comment", "19", note("A note to self."))

    after_its_own = coduck(tmp_path, "issue", "wait", "-t", "1", "19")
    with_no_ref = coduck(tmp_path, "issue", "wait", "-t", "1", "20")
    on_the_project = coduck(tmp_path, "project", "wait", "-t", "1", "1")

    assert [(result.status, result.out) for result in (after_its_own, with_no_ref, on_the_project)] == [(1, "")] * 3


def test_wait_does_not_wake_on_a_change_of_the_issue_file(coduck, server, isolated, note, tmp_path):
    path = seeded(isolated)
    coduck.ok(tmp_path, "issue", "comment", "19", note("Waiting for the reviewer."))

    with_a_ref = coduck.spawn(tmp_path, "issue", "wait", "-t", "4", "19")
    without_one = coduck.spawn(tmp_path, "issue", "wait", "-t", "4", "20")
    server.put(f"/api/issues/{ISSUE}/state", {"value": "in progress"}).expect_ok()
    server.put(f"/api/issues/{OTHER}/title", {"value": "The summary counts each thread twice"}).expect_ok()
    sf.hand_commit(path, {f"issues/{ISSUE}.md": sf.issue(TITLE, state="in progress", text=TEXT + "\n\nA paragraph written by hand."), f"issues/{OTHER}.md": sf.issue(OTHER_TITLE, state="complete")}, when=None)
    results = [coduck.finish(proc, timeout=30) for proc in (with_a_ref, without_one)]

    assert [(result.status, result.out) for result in results] == [(1, "")] * 2


@pytest.mark.parametrize("case", fc.CASES, ids=[case.name for case in fc.CASES])
def test_a_thread_follows_its_lines_through_main(case, coduck, server, isolated, note, tmp_path):
    sf.seed(isolated, fc.FILES)
    path = sf.state_path(isolated)
    written_on = text_at(path, sf.head(path), fc.PATH)
    coduck.ok(tmp_path, "issue", "comment", "-l", f"{fc.LINES[0]}-{fc.LINES[1]}", fc.ISSUE, note("Keep these two lines together."))
    (tid,) = sf.comment_threads(path, "issues", fc.ISSUE)

    fc.follow(case, isolated, coduck, tmp_path)
    view = server.comments("issues", fc.ISSUE)
    (thread,) = view["threads"]
    head = coduck.ok(tmp_path, "issue", "comments", fc.ISSUE).out.split("\n")[1]
    where = f"now {words(case.position)}" if case.position else f"outdated, placed at {words(case.place)}" if case.place else "outdated"

    assert sf.file_at(path, fc.PATH) == case.after
    assert (view["main"], thread["anchor"]) == (g.version_of(path, sf.MAIN), anchor(fc.PATH, fc.LINES, written_on))
    assert (thread["position"], thread["place"], thread["outdated"]) == (
        None if case.position is None else {"startLine": case.position[0], "endLine": case.position[1]},
        None if case.place is None else {"startLine": case.place[0], "endLine": case.place[1]},
        case.position is None,
    )
    assert head == f"thread {tid} on lines 8 to 9, open, {where}"


def test_comments_on_a_project(coduck, server, isolated, note, tmp_path):
    path = seeded(isolated)
    main = sf.head(path)

    on_lines = coduck(tmp_path, "project", "comment", "-l", "9-10", "1", note("Say what a thread on a project is for."))
    whole = coduck(tmp_path, "project", "comment", "comments-everywhere", note("Which issues come first?"))
    assert [result.status for result in (on_lines, whole)] == [0] * 2, on_lines.err
    threads = sf.comment_threads(path, "projects", PROJECT)
    first, second = (sf.thread_with(threads, body) for body in ("Say what a thread on a project is for.", "Which issues come first?"))
    before = sf.comment_tip(path, "projects", PROJECT)
    waiting = coduck.spawn(tmp_path, "project", "wait", "-s", before, "-t", "30", "1")
    server.comment("projects", PROJECT, "reply", thread=second, body="The ones the board names first.").expect_ok()
    woke = coduck.finish(waiting, timeout=20)
    replied = coduck(tmp_path, "project", "reply", "1", second, note("Then the board decides."))
    resolved = coduck(tmp_path, "project", "resolve", "1", second)
    reopened = coduck(tmp_path, "project", "reopen", "1", second)
    coduck.ok(tmp_path, "project", "resolve", "1", second)
    no_thread = coduck(tmp_path, "project", "reply", "1", NOTHING, note("To no thread."))
    shown = coduck(tmp_path, "project", "comments", "1")
    threads = sf.comment_threads(path, "projects", PROJECT)
    tip = g.commit_of(path, PROJECT_REF)
    heads = {first: f"thread {first} on lines 9 to 10, open, now lines 9 to 10", second: f"thread {second} on the project, resolved"}

    assert [sf.outcome(result) for result in (on_lines, whole, replied, resolved, reopened)] == [
        (0, f"thread {first} on project {PROJECT}, lines 9 to 10\n", ""),
        (0, f"thread {second} on project {PROJECT}\n", ""),
        (0, f"reply in thread {second} of project {PROJECT}\n", ""),
        (0, f"thread {second} of project {PROJECT}: resolved\n", ""),
        (0, f"thread {second} of project {PROJECT}: open\n", ""),
    ]
    assert json.loads(sf.comment_files(path, "projects", PROJECT)["comments.json"]) == {"format": 3, "kind": "project", "name": PROJECT}
    assert sf.untimed(threads[first])[0] == {"type": "open", "author": AGENT, "role": "agent", "anchor": anchor(f"projects/{PROJECT}.md", (9, 10), text_at(path, main, f"projects/{PROJECT}.md")), "lines": BRIEF.split("\n")}
    assert [commit.message.split("\n", 1)[0] for commit in sf.log(path, PROJECT_REF)] == [
        f"resolve thread {second} of project {PROJECT}",
        f"reopen thread {second} of project {PROJECT}",
        f"resolve thread {second} of project {PROJECT}",
        f"reply to thread {second} of project {PROJECT}",
        f"reply to thread {second} of project {PROJECT}",
        f"comment on project {PROJECT}",
        f"comment on project {PROJECT}",
    ]
    assert woke.status == 0, woke.err
    assert "The ones the board names first." in woke.out
    assert sf.outcome(no_thread) == (1, "", f"coduck: project {PROJECT} has no thread {NOTHING}\n")
    assert sf.outcome(shown) == (0, "\n".join([f"project {PROJECT}: {PROJECT_TITLE}", *(line for tid in sorted(heads) for line in [heads[tid], *event_lines(threads[tid])]), f"version: {g.version_of(path, tip)}"]) + "\n", "")
    assert sf.comment_tip(path, "issues", ISSUE) is None


def test_a_comment_on_nothing_is_refused(coduck, isolated, note, tmp_path):
    path = seeded(isolated, {f"issues/{name}.md": sf.issue(f"Title of {name}") for name in ("21-a", "21-b", "23-same-words", "24-same-words")})
    sf.hand_commit(path, {f"issues/{OTHER}.md": None}, when=None)
    before = sf.main(path)
    message = note("A comment on nothing.")
    verbs = {
        "comments": lambda given: (given,),
        "comment": lambda given: (given, message),
        "reply": lambda given: (given, NOTHING, message),
        "resolve": lambda given: (given, NOTHING),
        "reopen": lambda given: (given, NOTHING),
        "wait": lambda given: ("-t", "1", given),
    }
    named = {
        ("issues", "99"): "there is no issue 99",
        ("issues", "21"): "issue 21 is the id of 21-a and 21-b; name the issue in full",
        ("issues", "same-words"): "same-words is the words of 23-same-words and 24-same-words; name the issue in full",
        ("issues", OTHER): f"there is no issue {OTHER}",
        ("projects", "9"): "there is no project 9",
    }

    refused = {(folder, given, verb): coduck(tmp_path, folder.removesuffix("s"), verb, *arguments(given)) for folder, given in named for verb, arguments in verbs.items()}

    assert {key: sf.outcome(result) for key, result in refused.items()} == {(folder, given, verb): (1, "", f"coduck: {named[(folder, given)]}\n") for folder, given in named for verb in verbs}
    assert g.refs(path, sf.COMMENTS) == {}
    assert sf.main(path) == before


def test_a_thing_that_cannot_be_read_takes_comments(coduck, server, isolated, note, tmp_path):
    path = seeded(isolated, {"issues/i1-no-state.md": NO_STATE, "issues/i2-no-text.md": b"# A title\n\n\0\n"})

    whole = coduck(tmp_path, "issue", "comment", "i1", note("Its header needs a state."))
    on_lines = coduck(tmp_path, "issue", "comment", "-l", "1-3", "i1", note("This header has no state line."))
    no_text = coduck(tmp_path, "issue", "comment", "i2", note("This file holds a NUL byte."))
    assert [result.status for result in (whole, on_lines, no_text)] == [0] * 3, whole.err
    threads = sf.comment_threads(path, "issues", "i1-no-state")
    first, second = (sf.thread_with(threads, body) for body in ("Its header needs a state.", "This header has no state line."))
    (third,) = sf.comment_threads(path, "issues", "i2-no-text")
    shown = coduck(tmp_path, "issue", "comments", "i1")
    view = server.comments("issues", "i1-no-state")

    assert [sf.outcome(result) for result in (whole, on_lines, no_text)] == [
        (0, f"thread {first} on issue i1-no-state\n", ""),
        (0, f"thread {second} on issue i1-no-state, lines 1 to 3\n", ""),
        (0, f"thread {third} on issue i2-no-text\n", ""),
    ]
    assert sf.untimed(threads[second])[0]["lines"] == [F, "product: 1-coduck", F]
    assert shown.out.split("\n")[0] == "issue i1-no-state: Issue without state"
    assert {thread["id"]: thread["position"] for thread in view["threads"]} == {first: None, second: {"startLine": 1, "endLine": 3}}
    assert view["path"] == "issues/i1-no-state.md"


def test_concurrent_comments_both_land(coduck, isolated, note, tmp_path):
    path = seeded(isolated)
    for folder in ("first", "second"):
        (tmp_path / folder).mkdir()

    rival, first_ran = rival_git(tmp_path / "first", tmp_path, "issue", "comment", ISSUE, note("The rival's comment."))
    mine = coduck(tmp_path, "issue", "comment", ISSUE, note("My comment."), env=rival)
    assert mine.status == 0, mine.err
    started = sf.comment_threads(path, "issues", ISSUE)
    log = sf.log(path, ISSUE_REF)
    tid = sf.thread_with(started, "My comment.")
    rival, second_ran = rival_git(tmp_path / "second", tmp_path, "issue", "reply", ISSUE, tid, note("The rival's reply."))
    answer = coduck(tmp_path, "issue", "reply", ISSUE, tid, note("My reply."), env=rival)
    threads = sf.comment_threads(path, "issues", ISSUE)

    assert (first_ran.exists(), second_ran.exists()) == (True, True)
    assert sorted((events[1]["author"], events[1]["body"]) for events in started.values()) == [(AGENT, "My comment."), ("rival-agent", "The rival's comment.")]
    assert [(commit.author_name, commit.parents) for commit in log] == [(AGENT, [log[1].sha]), ("rival-agent", [])]
    assert answer.status == 0, answer.err
    assert [(event["author"], event.get("body")) for event in threads[tid]] == [(AGENT, None), (AGENT, "My comment."), ("rival-agent", "The rival's reply."), (AGENT, "My reply.")]
    assert len(sf.log(path, ISSUE_REF)) == 4


def test_comments_write_nothing_on_main(coduck, server, isolated, note, tmp_path):
    path = seeded(isolated)
    before = sf.main(path)
    refs_before = g.refs(path)
    files_before = sf.files_at(path)

    coduck.ok(tmp_path, "issue", "comment", "19", note("On the whole issue."))
    coduck.ok(tmp_path, "issue", "comment", "-l", "7-8", "19", note("On its lines."))
    tid = sf.thread_with(sf.comment_threads(path, "issues", ISSUE), "On its lines.")
    coduck.ok(tmp_path, "issue", "reply", "19", tid, note("A reply."))
    coduck.ok(tmp_path, "issue", "resolve", "19", tid)
    coduck.ok(tmp_path, "issue", "reopen", "19", tid)
    coduck.ok(tmp_path, "-n", FORK, "issue", "reply", "-w", "19", tid, note("For the reviewer."))
    server.new_comment("issues", ISSUE, "From the page.")
    server.new_comment("issues", ISSUE, "On lines, from the page.", anchor={"startLine": 7, "endLine": 8, "blob": text_at(path, before, f"issues/{ISSUE}.md")}, quote="never wakes")
    server.comment("issues", ISSUE, "reply", thread=tid, body="A reply from the page.").expect_ok()
    server.comment("issues", ISSUE, "resolve", thread=tid).expect_ok()
    server.comment("issues", ISSUE, "reopen", thread=tid).expect_ok()
    coduck.ok(tmp_path, "project", "comment", "1", note("On the project."))
    server.new_comment("projects", PROJECT, "On the project, from the page.")
    for shown in (("issue", "comments", "19"), ("issue", "show", "-u", "19"), ("issue", "comments", "-j", "19"), ("project", "comments", "1")):
        coduck.ok(tmp_path, *shown)
    server.get("/api/comments").expect_ok()

    assert sf.main(path) == before
    assert sf.log(path)[0].sha == before
    assert sf.files_at(path) == files_before
    assert {name: sha for name, sha in g.refs(path).items() if not name.startswith(sf.COMMENTS)} == refs_before
    assert set(g.refs(path, sf.COMMENTS)) == {ISSUE_REF, PROJECT_REF}


def test_the_ref_only_grows(coduck, server, isolated, note, tmp_path):
    path = seeded(isolated)
    coduck.ok(tmp_path, "issue", "comment", "19", note("On the whole issue."))
    (whole,) = sf.comment_threads(path, "issues", ISSUE)
    server.comment("issues", ISSUE, "reply", thread=whole, body="A reply from the page.").expect_ok()
    coduck.ok(tmp_path, "issue", "comment", "-l", "7-8", "19", note("On its lines."))
    coduck.ok(tmp_path, "issue", "resolve", "19", whole)
    server.comment("issues", ISSUE, "reopen", thread=whole).expect_ok()
    coduck.ok(tmp_path, "-n", FORK, "issue", "reply", "-w", "19", whole, note("For the reviewer."))

    commits = list(reversed(g.history(path, ISSUE_REF)))
    versions = [sf.comment_files(path, "issues", ISSUE, sha) for sha in commits]
    counts = [sum(len(events) for events in sf.comment_threads(path, "issues", ISSUE, sha).values()) for sha in commits]

    assert len(commits) == 6
    assert [g.commit_info(path, sha).parents for sha in commits] == [[], *([older] for older in commits[:-1])]
    assert [newer["comments.json"] == older["comments.json"] for older, newer in pairwise(versions)] == [True] * 5
    assert [sorted(name for name in older if not newer.get(name, "").startswith(older[name])) for older, newer in pairwise(versions)] == [[]] * 5
    assert [sorted(name for name in newer if newer[name] != older.get(name)) for older, newer in pairwise(versions)] == [
        [f"threads/{whole}.jsonl"],
        [next(name for name in versions[2] if name not in versions[1])],
        [f"threads/{whole}.jsonl"],
        [f"threads/{whole}.jsonl"],
        [f"threads/{whole}.jsonl"],
    ]
    assert counts == [2, 3, 5, 6, 7, 8]


def test_the_comments_schemas_refuse_what_no_comment_holds(coduck, server, isolated, note, tmp_path):
    path = seeded(isolated)
    main = sf.head(path)
    coduck.ok(tmp_path, "-n", FORK, "issue", "comment", "-w", "-l", "7-8", "19", note("For the reviewer."))
    server.new_comment("issues", ISSUE, "On the whole issue.")
    quoted = server.new_comment("issues", ISSUE, "On a passage.", anchor={"startLine": 7, "endLine": 8, "blob": text_at(path, main, f"issues/{ISSUE}.md")}, quote="never wakes")
    server.comment("issues", ISSUE, "resolve", thread=quoted).expect_ok()
    schemas = {kind: json.loads((SCHEMAS / f"{kind}.schema.json").read_text()) for kind in ("comments", "event")}
    record = json.loads(sf.comment_files(path, "issues", ISSUE)["comments.json"])
    events = [event for thread in sf.comment_threads(path, "issues", ISSUE).values() for event in thread]
    (opening,) = [event for event in events if event.get("quote")]
    (message,) = [event for event in events if event["type"] == "message" and "through" in event]
    plain = next(event for event in events if event["type"] == "message" and "through" not in event)
    resolve = next(event for event in events if event["type"] == "resolve")
    no_quote = {key: value for key, value in opening.items() if key != "quote"}
    edit = {"type": "edit", "author": plain["author"], "role": plain["role"], "at": plain["at"], "message": plain["id"], "body": "On the whole issue, changed."}
    mirror = resolve | {"type": "mirror"}
    refused_records = [record | {"format": 2}, record | {"format": 4}, record | {"kind": "product"}, record | {"also": 1}, {key: value for key, value in record.items() if key != "name"}]
    refused_events = [
        {key: value for key, value in opening.items() if key != "lines"},
        {key: value for key, value in no_quote.items() if key != "anchor"},
        opening | {"quote": "a" * 301},
        opening | {"quote": "two\nlines"},
        opening | {"anchor": opening["anchor"] | {"side": "old"}},
        message | {"role": "agent"},
        {key: value for key, value in plain.items() if key != "role"},
        plain | {"body": ""},
        message | {"type": "verdict"},
        resolve | {"body": "x"},
        resolve | {"through": FORK},
        # Rules 601, 602, 603 and 607: what format 3 added to an event.
        plain | {"id": "ABCDEF12"},
        plain | {"id": plain["id"][:7]},
        plain | {"id": 12345678},
        plain | {"comment": "two words"},
        plain | {"comment": ""},
        {key: value for key, value in edit.items() if key != "body"},
        {key: value for key, value in edit.items() if key != "message"},
        edit | {"message": "the second"},
        edit | {"message": "#0"},
        edit | {"message": plain["id"][:7]},
        edit | {"body": " \n"},
        edit | {"comment": "two words"},
        edit | {"through": FORK, "role": "reviewer"},
        mirror | {"body": "x"},
        mirror | {"through": FORK, "role": "reviewer"},
    ]
    taken_events = [opening | {"quote": "a" * 300}, no_quote, plain | {"comment": ADDRESS}, edit, edit | {"message": "#2"}, edit | {"comment": ADDRESS}, {key: value for key, value in edit.items() if key != "body"} | {"comment": ADDRESS}, mirror]

    for schema in schemas.values():
        Draft202012Validator.check_schema(schema)
    valid = {kind: Draft202012Validator(schema) for kind, schema in schemas.items()}
    assert list(valid["comments"].iter_errors(record)) == []
    assert [list(valid["event"].iter_errors(event)) for event in [*events, *taken_events]] == [[]] * (len(events) + len(taken_events))
    assert [not list(valid["comments"].iter_errors(item)) for item in refused_records] == [False] * len(refused_records)
    assert [not list(valid["event"].iter_errors(item)) for item in refused_events] == [False] * len(refused_events)
