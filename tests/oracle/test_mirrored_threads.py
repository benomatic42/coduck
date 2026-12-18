"""Rules 600 to 610 and 612: comments in format 3. Every message written now has an id, and one written before is
named by its place; an edit event changes an earlier message, named by its id, while the log only grows, and gives it
the address of its comment; one thread of an issue that has a twin carries the mark of the mirrored thread, which
lands only on an open thread on the whole issue while no other thread carries it; a mirrored thread does not resolve
and takes no message while the issue has no twin; a comment that arrives is a message under the name and at the time
it was written under, and one whose address a message holds writes nothing; the mirrored thread shows its messages by
their times; no command starts one; issue show and issue comments say which thread it is; state migrate brings the
comments of formats 1 and 2 to format 3 by a commit that changes comments.json alone; and a replay judges each of
these as when it was made.

Nothing here reaches a twin: the address of a comment is a text the tests invent, and the actions receive and edit,
which no command and no route makes, are made by comments.act in a process of the test's own."""

import json
import os
import re
import select
import subprocess
import sys
import time
from itertools import pairwise
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

import commandcases
import entryfixtures as ef
import gitfixtures as g
import logfixtures as lf
import statefixtures as sf
import storedfixtures as st
from conftest import AGENT, REVIEWER, VERSION, Result, environment

ROOT = Path(__file__).resolve().parents[2]
SCHEMAS = ROOT / "src" / "coduck" / "stored" / "comments" / "3"
ID = re.compile(r"[0-9a-f]{8}")
ISSUE = "7-the-pond-floods-in-spring"
TITLE = "The pond floods in spring"
TEXT = "The pond floods when the snow melts.\nThe path beside it is closed for a week.\n\nA drain would keep the path open."
TWIN = "owner/pond#7"
ISSUE_PATH = f"issues/{ISSUE}.md"
ISSUE_FILE = sf.issue(TITLE, state="todo", text=TEXT, twin=TWIN)
WITHOUT_TWIN = sf.issue(TITLE, state="todo", text=TEXT)
ALONE = "8-the-reeds-grow-too-tall"
PROJECT = "2-the-pond"
FILES = sf.PRODUCTS | {
    ISSUE_PATH: ISSUE_FILE,
    f"issues/{ALONE}.md": sf.issue("The reeds grow too tall", state="todo", text="They hide the heron."),
    f"projects/{PROJECT}.md": sf.project("The pond", issues=[ISSUE], text="Keep the pond and its path."),
}
ISSUE_REF = sf.comments_ref("issues", ISSUE)
ROUTE = f"/api/issues/{ISSUE}/comments"
# The address of a comment, a text that CoDuck keeps as it is given and never takes apart.
ADDRESS = "https://example.test/owner/pond/issues/7#comment-41"
OTHER_ADDRESS = "https://example.test/owner/pond/issues/7#comment-42"
LOGIN = "octocat"
EARLIER = "2026-03-01T08:30:00Z"
LATER = "2026-03-02T09:45:00Z"
SYNC = "pond-sync"
FORK = "fork-session"
NAMED = f"issue {ISSUE}"
BY_THE_REVIEWER = "a thread is marked as mirrored by the reviewer alone, in the page: no command starts a mirrored thread"
NOT_READ = f"the comments ref {ISSUE_REF} holds what this version cannot read: its comments.json is no record of issue {ISSUE} in format 3"
NOTHING_LEFT = "every review of the clones is in the state repository"
IN_FORMAT = "every review and every ref of comments of the state repository is in the format this version reads"


def acted(cwd: Path, action: dict, *, by: str = SYNC, role: str = "agent", through: str | None = None, kind: str = "issue", name: str = ISSUE, env: dict | None = None) -> Result:
    """One action on the comments of a thing by a writer of a name and a side, perhaps through a session, as the code
    that brings in what a twin holds makes it (statefixtures.comments_act)."""
    proc = sf.comments_act(cwd, kind, name, action, by, role, through, env)
    return Result(proc.returncode, proc.stdout, proc.stderr)


def made(result: Result) -> dict:
    """What an action that must be written answered."""
    assert result.status == 0, result.err
    return json.loads(result.out)


def refusal(result: Result) -> tuple[int, str, str]:
    return (result.status, result.out, result.err.rstrip("\n"))


def receive(address: str = ADDRESS, at: str = EARLIER, body: str = "It floods here too.", **more) -> dict:
    return {"kind": "receive", "body": body, "author": LOGIN, "at": at, "comment": address, **more}


def seeded(isolated, files: dict | None = None, remote: bool = True) -> Path:
    sf.seed(isolated, FILES | (files or {}), remote=remote)
    return sf.state_path(isolated)


def threads_of(path: Path, name: str = ISSUE) -> dict[str, list[dict]]:
    return sf.comment_threads(path, "issues", name)


def messages(events: list[dict]) -> list[dict]:
    return [event for event in events if event["type"] == "message"]


def viewed(server, name: str = ISSUE) -> dict[str, dict]:
    """The threads of the issue by id, as the view of its comments gives them."""
    return {thread["id"]: thread for thread in server.comments("issues", name)["threads"]}


def written(path: Path, ref: str = ISSUE_REF) -> tuple[str | None, list[str]]:
    """What a refusal must leave as it was: the tip of the comments ref and the entries of the log of actions."""
    return g.refs(path, (ref,)).get(ref), lf.entry_ids()


def watched(cwd: Path, since: str, events: tuple[str, ...]) -> list[dict]:
    """The lines coduck watch prints of the changes since the time given whose event is one of those given, read
    until it has printed one for each; the watch ends when its output is closed."""
    proc = subprocess.Popen([sys.executable, "-m", "coduck", "-n", "pond-watcher", "watch", "-s", since], cwd=cwd, env=environment(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    assert proc.stdout is not None
    data, deadline = b"", time.monotonic() + 30
    try:
        while True:
            found = [json.loads(line) for line in data.split(b"\n")[:-1]]
            kept = [line for line in found if line["event"] in events]
            if len(kept) >= len(events) or time.monotonic() >= deadline:
                return kept
            ready, _, _ = select.select([proc.stdout], [], [], max(deadline - time.monotonic(), 0))
            chunk = os.read(proc.stdout.fileno(), 65536) if ready else b""
            if not chunk:
                return kept
            data += chunk
    finally:
        proc.stdout.close()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)


def without_twin(path: Path) -> str:
    """Empties the twin of the issue by a commit on main, as coduck issue unset does."""
    return sf.hand_commit(path, {ISSUE_PATH: WITHOUT_TWIN}, when=None)


# ==== rule 601: the ids of messages


def test_every_message_written_now_holds_an_id_of_eight_hex_digits(coduck, server, isolated, note, tmp_path):
    path = seeded(isolated)

    tid = server.new_comment("issues", ISSUE, "Does it flood every year?")
    coduck.ok(tmp_path, "issue", "reply", "7", tid, note("Every year since the dam."))
    coduck.ok(tmp_path, "-n", FORK, "issue", "reply", "-w", "7", tid, note("Then it needs a drain."))
    coduck.ok(tmp_path, "issue", "comment", "-l", "7-8", "7", note("Which path?"))
    arrived = made(acted(tmp_path, receive()))
    said = [event for events in threads_of(path).values() for event in messages(events)]
    schema = Draft202012Validator(json.loads((SCHEMAS / "event.schema.json").read_text()))

    assert len(said) == 5
    assert [bool(ID.fullmatch(event["id"])) for event in said] == [True] * 5
    assert len({event["id"] for event in said}) == 5
    assert [list(event)[-2:] for event in said if event["author"] != LOGIN] == [["id", "body"]] * 4
    assert [event["id"] for event in viewed(server)[tid]["events"] if event["type"] == "message"] == [event["id"] for event in messages(threads_of(path)[tid])]
    assert [list(schema.iter_errors(event)) for events in threads_of(path).values() for event in events] == [[]] * sum(len(events) for events in threads_of(path).values())
    assert set(arrived) == {"version", "thread"}


def test_a_message_of_before_is_named_by_its_place_in_its_thread(coduck, isolated, note, start_server, tmp_path):
    path = seeded(isolated, remote=False)
    server = start_server()
    tid = server.new_comment("issues", ISSUE, "Does it flood every year?")
    coduck.ok(tmp_path, "issue", "reply", "7", tid, note("Every year since the dam."))
    server.stop()
    g.comments_as_format_2(path, ISSUE_REF)
    before = threads_of(path)[tid]
    coduck.ok(tmp_path, "state", "migrate")

    coduck.ok(tmp_path, "issue", "reply", "7", tid, note("Then it needs a drain."))
    edited = made(acted(tmp_path, {"kind": "edit", "thread": tid, "message": "#2", "body": "Every year since the dam was built."}))
    shown = json.loads(coduck.ok(tmp_path, "issue", "comments", "-j", "7").out)["threads"][0]["events"]
    log = threads_of(path)[tid]

    assert ["id" in event for event in messages(before)] == [False, False]
    assert log[: len(before)] == before
    assert [event["id"] for event in shown if event["type"] == "message"][:2] == ["#1", "#2"]
    assert ID.fullmatch([event["id"] for event in shown if event["type"] == "message"][2])
    assert sf.untimed(log[-1:]) == [{"type": "edit", "author": SYNC, "role": "agent", "message": "#2", "body": "Every year since the dam was built."}]
    assert [(event["body"], event["versions"]) for event in shown if event["type"] == "message"][1] == ("Every year since the dam was built.", ["Every year since the dam."])
    assert edited["version"] == g.version_of(path, ISSUE_REF)


# ==== rules 602 and 607: an edit of a message


def test_an_edit_names_its_message_by_id_and_the_log_only_grows(coduck, server, isolated, tmp_path):
    path = seeded(isolated)
    tid = server.new_comment("issues", ISSUE, "Does it flood every year?")
    server.comment("issues", ISSUE, "reply", thread=tid, body="Every year since the dam.").expect_ok()
    first, second = (event["id"] for event in messages(threads_of(path)[tid]))
    logs = [sf.comment_files(path, "issues", ISSUE)[f"threads/{tid}.jsonl"]]

    one = made(acted(tmp_path, {"kind": "edit", "thread": tid, "message": second, "body": "Every year since the dam was built."}))
    logs.append(sf.comment_files(path, "issues", ISSUE)[f"threads/{tid}.jsonl"])
    commit = g.commit_info(path, ISSUE_REF)
    two = made(acted(tmp_path, {"kind": "edit", "thread": tid, "message": second, "body": "Every year since 1994."}))
    logs.append(sf.comment_files(path, "issues", ISSUE)[f"threads/{tid}.jsonl"])
    same = made(acted(tmp_path, {"kind": "edit", "thread": tid, "message": second, "body": "Every year since 1994."}))
    tip = g.commit_of(path, ISSUE_REF)
    refused = {
        "no change": acted(tmp_path, {"kind": "edit", "thread": tid, "message": second}),
        "no such message": acted(tmp_path, {"kind": "edit", "thread": tid, "message": "0badc0de", "body": "Lost."}),
        "no such thread": acted(tmp_path, {"kind": "edit", "thread": "0badc0de", "message": second, "body": "Lost."}),
        "no id": acted(tmp_path, {"kind": "edit", "thread": tid, "message": "the second", "body": "Lost."}),
        "an empty body": acted(tmp_path, {"kind": "edit", "thread": tid, "message": second, "body": " \n"}),
    }
    view = viewed(server)[tid]
    events = threads_of(path)[tid]

    assert [newer.startswith(older) and newer != older for older, newer in pairwise(logs)] == [True, True]
    assert sf.untimed(events[3:]) == [
        {"type": "edit", "author": SYNC, "role": "agent", "message": second, "body": "Every year since the dam was built."},
        {"type": "edit", "author": SYNC, "role": "agent", "message": second, "body": "Every year since 1994."},
    ]
    assert st.without_action(commit.message) == f"edit message {second} in thread {tid} of issue {ISSUE}\n\nRole: agent\nCoduck: {VERSION}\n"
    assert (commit.author_name, g.changed_paths(path, commit.sha)) == (SYNC, {f"threads/{tid}.jsonl"})
    assert [(event["id"], event["body"], event["comment"], event["versions"]) for event in view["events"] if event["type"] == "message"] == [
        (first, "Does it flood every year?", None, []),
        (second, "Every year since 1994.", None, ["Every year since the dam.", "Every year since the dam was built."]),
    ]
    assert (view["state"], view["waiting"]) == ("open", False)
    assert (one["version"] != two["version"], same) == (True, {"version": two["version"]})
    assert g.commit_of(path, ISSUE_REF) == tip
    assert {name: refusal(result) for name, result in refused.items()} == {
        "no change": (1, "", "Malformed: an edit action changes the body of its message, the address of its comment, or both"),
        "no such message": (1, "", f"NotFound: thread {tid} of issue {ISSUE} has no message 0badc0de"),
        "no such thread": (1, "", f"NotFound: issue {ISSUE} has no thread 0badc0de"),
        "no id": (1, "", "Malformed: not the id of a message: 'the second'"),
        "an empty body": (1, "", "Malformed: a message holds more than space"),
    }


def test_a_message_gets_the_address_of_its_comment_by_an_edit(server, isolated, tmp_path):
    path = seeded(isolated)
    tid = server.new_comment("issues", ISSUE, "Does it flood every year?", mirrored=True)
    server.comment("issues", ISSUE, "reply", thread=tid, body="Every year since the dam.").expect_ok()
    first, second = (event["id"] for event in messages(threads_of(path)[tid]))

    made(acted(tmp_path, {"kind": "edit", "thread": tid, "message": first, "comment": ADDRESS}))
    posted = sf.untimed(threads_of(path)[tid][-1:])
    again = g.commit_of(path, ISSUE_REF)
    same = [acted(tmp_path, {"kind": "edit", "thread": tid, "message": first, "comment": ADDRESS}), acted(tmp_path, {"kind": "edit", "thread": tid, "message": second, "comment": ADDRESS})]
    unmoved = g.commit_of(path, ISSUE_REF)
    made(acted(tmp_path, {"kind": "edit", "thread": tid, "message": second, "comment": OTHER_ADDRESS, "body": "Every year since 1994."}))
    not_one = acted(tmp_path, {"kind": "edit", "thread": tid, "message": second, "comment": "two words"})
    view = viewed(server)[tid]

    assert posted == [{"type": "edit", "author": SYNC, "role": "agent", "message": first, "comment": ADDRESS}]
    assert [result.status for result in same] == [0, 0]
    assert unmoved == again
    assert [(event["id"], event["body"], event["comment"], event["versions"]) for event in view["events"] if event["type"] == "message"] == [
        (first, "Does it flood every year?", ADDRESS, []),
        (second, "Every year since 1994.", OTHER_ADDRESS, ["Every year since the dam."]),
    ]
    assert refusal(not_one) == (1, "", "Malformed: the address of a comment is one run of characters without white space")


def test_an_edit_with_an_address_another_message_holds_changes_the_body_alone(server, isolated, tmp_path):
    path = seeded(isolated)
    tid = server.new_comment("issues", ISSUE, "Does it flood every year?", mirrored=True)
    server.comment("issues", ISSUE, "reply", thread=tid, body="Every year since the dam.").expect_ok()
    first, second = (event["id"] for event in messages(threads_of(path)[tid]))
    made(acted(tmp_path, {"kind": "edit", "thread": tid, "message": first, "comment": ADDRESS}))

    changed = made(acted(tmp_path, {"kind": "edit", "thread": tid, "message": second, "body": "Every year since 1994.", "comment": ADDRESS}))
    recorded = sf.untimed(threads_of(path)[tid][-1:])
    tip = g.commit_of(path, ISSUE_REF)
    same = made(acted(tmp_path, {"kind": "edit", "thread": tid, "message": second, "body": "Every year since 1994.", "comment": ADDRESS}))
    view = viewed(server)[tid]

    # Rule 608: the address is the first message's, so the second gets none, and its new text is not lost with it.
    assert changed["version"] == g.version_of(path, tip)
    assert recorded == [{"type": "edit", "author": SYNC, "role": "agent", "message": second, "body": "Every year since 1994."}]
    assert (same, g.commit_of(path, ISSUE_REF)) == ({"version": changed["version"]}, tip)
    assert [(event["body"], event["comment"], event["versions"]) for event in view["events"] if event["type"] == "message"] == [
        ("Does it flood every year?", ADDRESS, []),
        ("Every year since 1994.", None, ["Every year since the dam."]),
    ]


# ==== rules 607 to 609: a comment that arrives


def test_a_comment_that_arrives_opens_the_mirrored_thread_under_its_author_at_its_time(server, isolated, tmp_path):
    path = seeded(isolated)
    local = server.new_comment("issues", ISSUE, "A local thread.")

    first = made(acted(tmp_path, receive()))
    commit = g.commit_info(path, ISSUE_REF)
    second = made(acted(tmp_path, receive(OTHER_ADDRESS, LATER, "Ours has a drain.")))
    named = made(acted(tmp_path, receive("https://example.test/owner/pond/issues/7#comment-43", LATER, "Named.", thread=first["thread"])))
    events = threads_of(path)[first["thread"]]
    view = viewed(server)

    assert first["thread"] != local and ID.fullmatch(first["thread"])
    assert (second["thread"], named["thread"]) == (first["thread"], first["thread"])
    assert [{key: value for key, value in event.items() if key != "id"} for event in events] == [
        {"type": "open", "author": LOGIN, "role": "agent", "at": EARLIER},
        {"type": "mirror", "author": LOGIN, "role": "agent", "at": EARLIER},
        {"type": "message", "author": LOGIN, "role": "agent", "at": EARLIER, "body": "It floods here too.", "comment": ADDRESS},
        {"type": "message", "author": LOGIN, "role": "agent", "at": LATER, "body": "Ours has a drain.", "comment": OTHER_ADDRESS},
        {"type": "message", "author": LOGIN, "role": "agent", "at": LATER, "body": "Named.", "comment": "https://example.test/owner/pond/issues/7#comment-43"},
    ]
    assert st.without_action(commit.message) == f"receive comment on issue {ISSUE}\n\nRole: agent\nCoduck: {VERSION}\n"
    assert (commit.author_name, g.changed_paths(path, commit.sha)) == (SYNC, {f"threads/{first['thread']}.jsonl"})
    assert first["version"] == g.version_of(path, commit.sha)
    assert {tid: thread["mirrored"] for tid, thread in view.items()} == {local: False, first["thread"]: True}
    assert [event["comment"] for event in view[first["thread"]]["events"] if event["type"] == "message"] == [ADDRESS, OTHER_ADDRESS, "https://example.test/owner/pond/issues/7#comment-43"]


def test_the_first_comment_that_arrives_makes_the_comments_ref(isolated, tmp_path):
    path = seeded(isolated)

    arrived = made(acted(tmp_path, receive()))
    files = sf.comment_files(path, "issues", ISSUE)

    assert set(files) == {"comments.json", f"threads/{arrived['thread']}.jsonl"}
    assert json.loads(files["comments.json"]) == {"format": 3, "kind": "issue", "name": ISSUE}
    assert g.commit_info(path, ISSUE_REF).parents == []


def test_a_comment_whose_address_a_message_holds_writes_nothing(server, isolated, tmp_path):
    path = seeded(isolated)
    tid = server.new_comment("issues", ISSUE, "Does it flood every year?", mirrored=True)
    (local,) = (event["id"] for event in messages(threads_of(path)[tid]))
    made(acted(tmp_path, {"kind": "edit", "thread": tid, "message": local, "comment": ADDRESS}))
    made(acted(tmp_path, receive(OTHER_ADDRESS)))
    before = written(path)
    version = g.version_of(path, ISSUE_REF)

    again = [acted(tmp_path, receive(OTHER_ADDRESS, LATER, "It floods here too, again.")), acted(tmp_path, receive(ADDRESS)), acted(tmp_path, receive(ADDRESS, thread=tid))]

    assert [(result.status, json.loads(result.out)) for result in again] == [(0, {"version": version})] * 3
    assert written(path) == before
    assert [(event["body"], event["comment"]) for event in viewed(server)[tid]["events"] if event["type"] == "message"] == [("It floods here too.", OTHER_ADDRESS), ("Does it flood every year?", ADDRESS)]


def test_a_comment_arrives_in_the_mirrored_thread_alone(server, isolated, tmp_path):
    path = seeded(isolated)
    local = server.new_comment("issues", ISSUE, "A local thread.")
    mirrored = server.new_comment("issues", ISSUE, "Does it flood every year?", mirrored=True)
    before = written(path)

    refused = {
        "a thread that is not mirrored": acted(tmp_path, receive(thread=local)),
        "no such thread": acted(tmp_path, receive(thread="0badc0de")),
        "no time": acted(tmp_path, receive(at="yesterday")),
        "no name": acted(tmp_path, receive() | {"author": " "}),
        "no address": acted(tmp_path, {key: value for key, value in receive().items() if key != "comment"}),
        "an issue without a twin": acted(tmp_path, receive(), name=ALONE),
        "a project": acted(tmp_path, receive(), kind="project", name=PROJECT),
    }

    assert {name: refusal(result) for name, result in refused.items()} == {
        "a thread that is not mirrored": (1, "", f"Refused: thread {local} of {NAMED} is not mirrored, and a comment arrives in the mirrored thread alone"),
        "no such thread": (1, "", f"NotFound: issue {ISSUE} has no thread 0badc0de"),
        "no time": (1, "", "Malformed: not a time of a message, as 2026-12-17T09:30:00Z: 'yesterday'"),
        "no name": (1, "", "Malformed: not a name a message is written under: ' '"),
        "no address": (1, "", "Malformed: a receive action takes at, author, body, comment, and may take thread"),
        "an issue without a twin": (1, "", f"Refused: issue {ALONE} has no twin, so no thread of it is mirrored"),
        "a project": (1, "", f"Refused: project {PROJECT} has no twin, so no thread of it is mirrored"),
    }
    assert written(path) == before
    assert g.refs(path, "refs/coduck/comments/") == {ISSUE_REF: before[0]}
    assert made(acted(tmp_path, receive()))["thread"] == mirrored


def test_a_mirrored_thread_shows_its_messages_by_their_times(coduck, server, isolated, tmp_path):
    path = seeded(isolated)
    tid = server.new_comment("issues", ISSUE, "Written here, now.", mirrored=True)
    other = server.new_comment("issues", ISSUE, "A local thread.")
    server.comment("issues", ISSUE, "reply", thread=other, body="Its second message.").expect_ok()

    made(acted(tmp_path, receive(OTHER_ADDRESS, LATER, "Written there, later.")))
    made(acted(tmp_path, receive(ADDRESS, EARLIER, "Written there, earlier.")))
    log = [event.get("body") for event in threads_of(path)[tid]]
    view = viewed(server)
    printed = coduck.ok(tmp_path, "issue", "comments", "7").out
    lines = [line.strip() for line in printed.splitlines()]

    assert log == [None, None, "Written here, now.", "Written there, later.", "Written there, earlier."]
    assert [event.get("body", event["type"]) for event in view[tid]["events"]] == ["open", "mirror", "Written there, earlier.", "Written there, later.", "Written here, now."]
    assert [event.get("body", event["type"]) for event in view[other]["events"]] == ["open", "A local thread.", "Its second message."]
    assert [lines.index(body) for body in ("Written there, earlier.", "Written there, later.", "Written here, now.")] == sorted(lines.index(body) for body in ("Written there, earlier.", "Written there, later.", "Written here, now."))
    # Each message keeps the number of its place in the log, which the page's address of a message names.
    assert [event["number"] for event in view[tid]["events"] if event["type"] == "message"] == [3, 2, 1]
    assert [event["number"] for event in view[other]["events"] if event["type"] == "message"] == [1, 2]
    # The comments came in after the message written here, so the thread waits on the reviewer.
    assert view[tid]["waiting"] is True


def test_who_a_mirrored_thread_waits_on_is_read_from_the_order_of_its_log(coduck, server, isolated, note, tmp_path):
    path = seeded(isolated)
    tid = server.new_comment("issues", ISSUE, "Does it flood every year?", mirrored=True)
    coduck.ok(tmp_path, "issue", "reply", "7", tid, note("Every year since the dam."))
    server.comment("issues", ISSUE, "reply", thread=tid, body="Then it needs a drain.").expect_ok()
    since = g.version_of(path, ISSUE_REF)
    quiet = (viewed(server)[tid]["waiting"], server.get("/api/comments").expect_ok().json["issues"][ISSUE]["waiting"])
    for_another = json.loads(coduck.ok(tmp_path, "-n", "pond-keeper", "issue", "show", "-u", "-j", "7").out)["threads"]

    made(acted(tmp_path, receive()))
    news = coduck.ok(tmp_path, "issue", "wait", "-s", since, "-t", "1", "7").out
    for_the_agent = json.loads(coduck.ok(tmp_path, "issue", "show", "-u", "-j", "7").out)["threads"]
    printed = coduck.ok(tmp_path, "issue", "show", "-u", "7").out.splitlines()
    view = viewed(server)[tid]
    counted = server.get("/api/comments").expect_ok().json["issues"][ISSUE]
    coduck.ok(tmp_path, "issue", "reply", "7", tid, note("It floods there too, then."))
    after_its_reply = json.loads(coduck.ok(tmp_path, "issue", "show", "-u", "-j", "7").out)["threads"]

    # The reviewer wrote last, so the thread waits on every other name and not on the reviewer.
    assert (quiet, [thread["id"] for thread in for_another]) == ((False, 0), [tid])
    # The comment was written before every message here, so it stands first; it came in last, so it is the last word.
    assert [event["body"] for event in view["events"] if event["type"] == "message"] == ["It floods here too.", "Does it flood every year?", "Every year since the dam.", "Then it needs a drain."]
    assert news.splitlines()[:2] == [f"receive comment on issue {ISSUE}", f"  thread {tid} on the issue, mirrored"]
    assert [thread["id"] for thread in for_the_agent] == [tid]
    assert [event["body"] for event in for_the_agent[0]["events"] if event["type"] == "message"] == [event["body"] for event in view["events"] if event["type"] == "message"]
    assert printed[1] == f"thread {tid} on the issue, mirrored, open"
    assert (view["waiting"], counted["waiting"]) == (True, 1)
    assert after_its_reply == []


def test_issue_show_u_lists_the_mirrored_thread_for_a_caller_whose_own_reply_is_its_last_message_by_time(coduck, server, isolated, note, tmp_path):
    path = seeded(isolated)
    tid = server.new_comment("issues", ISSUE, "Does it flood every year?", mirrored=True)
    coduck.ok(tmp_path, "issue", "reply", "7", tid, note("Every year since the dam."))
    since = g.version_of(path, ISSUE_REF)
    after_its_reply = json.loads(coduck.ok(tmp_path, "issue", "show", "-u", "-j", "7").out)["threads"]

    made(acted(tmp_path, receive()))
    news = coduck.ok(tmp_path, "issue", "wait", "-s", since, "-t", "1", "7").out
    for_the_agent = json.loads(coduck.ok(tmp_path, "issue", "show", "-u", "-j", "7").out)["threads"]
    printed = coduck.ok(tmp_path, "issue", "show", "-u", "7").out.splitlines()

    assert after_its_reply == []
    assert news.splitlines()[:2] == [f"receive comment on issue {ISSUE}", f"  thread {tid} on the issue, mirrored"]
    # By time the caller's own reply stands last; the comment came in after it, so the thread waits on the caller.
    assert [thread["id"] for thread in for_the_agent] == [tid]
    assert [(event["author"], event["body"]) for event in messages(for_the_agent[0]["events"])] == [(LOGIN, "It floods here too."), (REVIEWER, "Does it flood every year?"), (AGENT, "Every year since the dam.")]
    assert printed[1] == f"thread {tid} on the issue, mirrored, open"


# ==== rule 603: the mark


def test_the_mark_lands_on_an_open_thread_on_the_whole_issue_that_has_a_twin(server, isolated):
    path = seeded(isolated)
    tid = server.new_comment("issues", ISSUE, "Does it flood every year?")
    server.comment("issues", ISSUE, "reply", thread=tid, body="Every year since the dam.").expect_ok()
    before = threads_of(path)[tid]

    marked = server.comment("issues", ISSUE, "mirror", thread=tid)
    commit = g.commit_info(path, ISSUE_REF)
    again = server.comment("issues", ISSUE, "mirror", thread=tid)
    events = threads_of(path)[tid]
    view = server.comments("issues", ISSUE)

    assert (marked.status, marked.json) == (200, {"version": g.version_of(path, commit.sha)})
    assert events[: len(before)] == before
    assert sf.untimed(events[len(before) :]) == [{"type": "mirror", "author": REVIEWER, "role": "reviewer"}]
    assert st.without_action(commit.message) == f"mirror thread {tid} of issue {ISSUE}\n\nRole: reviewer\nCoduck: {VERSION}\n"
    assert (again.status, again.json["version"], g.commit_of(path, ISSUE_REF)) == (200, marked.json["version"], commit.sha)
    assert (view["twinned"], [(thread["id"], thread["mirrored"], thread["state"]) for thread in view["threads"]]) == (True, [(tid, True, "open")])
    assert [event["comment"] for event in view["threads"][0]["events"] if event["type"] == "message"] == [None, None]


def test_a_new_thread_starts_as_the_mirrored_one(server, isolated):
    path = seeded(isolated)

    started = server.comment("issues", ISSUE, "thread", body="Does it flood every year?", mirrored=True)
    plain = server.comment("issues", ISSUE, "thread", body="A local thread.", mirrored=False)
    threads = threads_of(path)
    by_the_reviewer = {"author": REVIEWER, "role": "reviewer"}

    assert (started.status, plain.status) == (200, 200)
    assert sf.untimed(threads[started.json["thread"]]) == [{"type": "open", **by_the_reviewer}, {"type": "mirror", **by_the_reviewer}, {"type": "message", **by_the_reviewer, "body": "Does it flood every year?"}]
    assert sf.untimed(threads[plain.json["thread"]]) == [{"type": "open", **by_the_reviewer}, {"type": "message", **by_the_reviewer, "body": "A local thread."}]
    assert st.without_action(g.commit_info(path, g.history(path, ISSUE_REF)[1]).message) == f"comment on issue {ISSUE}\n\nRole: reviewer\nCoduck: {VERSION}\n"
    assert {tid: thread["mirrored"] for tid, thread in viewed(server).items()} == {started.json["thread"]: True, plain.json["thread"]: False}


def test_the_mark_is_refused_on_lines_on_a_resolved_thread_beside_a_mirrored_one_and_without_a_twin(server, isolated):
    path = seeded(isolated)
    main = sf.head(path)
    blob = g.git(path, "rev-parse", f"{main}:{ISSUE_PATH}").strip()
    on_lines = server.new_comment("issues", ISSUE, "Which path?", anchor={"startLine": 8, "endLine": 8, "blob": blob})
    resolved = server.new_comment("issues", ISSUE, "Is the dam old?")
    server.comment("issues", ISSUE, "resolve", thread=resolved).expect_ok()
    alone = server.new_comment("issues", ALONE, "Do they hide the heron?")
    on_the_project = server.new_comment("projects", PROJECT, "Who keeps the path?")
    refs = g.refs(path, "refs/coduck/comments/")
    entries = lf.entry_ids()

    early = {
        "on lines": server.comment("issues", ISSUE, "mirror", thread=on_lines),
        "a new thread on lines": server.comment("issues", ISSUE, "thread", body="Which path?", anchor={"startLine": 8, "endLine": 8, "blob": blob}, mirrored=True),
        "resolved": server.comment("issues", ISSUE, "mirror", thread=resolved),
        "no twin": server.comment("issues", ALONE, "mirror", thread=alone),
        "a new thread without a twin": server.comment("issues", ALONE, "thread", body="Do they?", mirrored=True),
        "a project": server.comment("projects", PROJECT, "mirror", thread=on_the_project),
        "a new thread on a project": server.comment("projects", PROJECT, "thread", body="Who?", mirrored=True),
        "no such thread": server.comment("issues", ISSUE, "mirror", thread="0badc0de"),
        "no flag": server.comment("issues", ISSUE, "thread", body="Which path?", mirrored="yes"),
    }
    unwritten = (g.refs(path, "refs/coduck/comments/"), lf.entry_ids())
    mirrored = server.new_comment("issues", ISSUE, "Does it flood every year?", mirrored=True)
    second = server.new_comment("issues", ISSUE, "Does the path flood too?")
    held = written(path)
    late = {
        "a second mark": server.comment("issues", ISSUE, "mirror", thread=second),
        "a second mirrored thread": server.comment("issues", ISSUE, "thread", body="And the reeds?", mirrored=True),
    }

    assert {name: (answer.status, answer.json) for name, answer in early.items()} == {
        "on lines": (409, {"error": f"thread {on_lines} of {NAMED} is on lines of its text, and a thread on lines is not mirrored"}),
        "a new thread on lines": (400, {"error": "a thread on lines of the text is not mirrored: the mirrored thread is on the whole issue"}),
        "resolved": (409, {"error": f"thread {resolved} of {NAMED} is resolved; open it again before it is mirrored"}),
        "no twin": (409, {"error": f"issue {ALONE} has no twin, so no thread of it is mirrored"}),
        "a new thread without a twin": (409, {"error": f"issue {ALONE} has no twin, so no thread of it is mirrored"}),
        "a project": (409, {"error": f"project {PROJECT} has no twin, so no thread of it is mirrored"}),
        "a new thread on a project": (409, {"error": f"project {PROJECT} has no twin, so no thread of it is mirrored"}),
        "no such thread": (404, {"error": f"issue {ISSUE} has no thread 0badc0de"}),
        "no flag": (400, {"error": "mirrored is true or false"}),
    }
    assert unwritten == (refs, entries)
    assert {name: (answer.status, answer.json) for name, answer in late.items()} == {
        "a second mark": (409, {"error": f"thread {mirrored} of {NAMED} is mirrored already, and an issue has one mirrored thread"}),
        "a second mirrored thread": (409, {"error": f"thread {mirrored} of {NAMED} is mirrored already, and an issue has one mirrored thread"}),
    }
    assert written(path) == held
    assert {tid: thread["mirrored"] for tid, thread in viewed(server).items()} == {on_lines: False, resolved: False, mirrored: True, second: False}


def test_a_resolved_thread_is_mirrored_once_it_is_open_again(server, isolated):
    seeded(isolated)
    tid = server.new_comment("issues", ISSUE, "Is the dam old?")
    server.comment("issues", ISSUE, "resolve", thread=tid).expect_ok()

    server.comment("issues", ISSUE, "reopen", thread=tid).expect_ok()
    marked = server.comment("issues", ISSUE, "mirror", thread=tid)

    assert marked.status == 200
    assert [(thread["mirrored"], thread["state"]) for thread in viewed(server).values()] == [(True, "open")]


# ==== rule 604: a mirrored thread does not resolve


def test_a_resolve_of_the_mirrored_thread_is_refused(coduck, server, isolated, tmp_path):
    path = seeded(isolated)
    tid = server.new_comment("issues", ISSUE, "Does it flood every year?", mirrored=True)
    other = server.new_comment("issues", ISSUE, "A local thread.")
    before = written(path)
    words = f"thread {tid} of {NAMED} is mirrored, and a mirrored thread does not resolve"

    by_the_page = server.comment("issues", ISSUE, "resolve", thread=tid)
    by_the_command = coduck(tmp_path, "issue", "resolve", "7", tid)
    for_the_reviewer = coduck(tmp_path, "-n", FORK, "issue", "resolve", "7", tid)
    unwritten = written(path)
    beside = server.comment("issues", ISSUE, "resolve", thread=other)

    assert (by_the_page.status, by_the_page.json) == (409, {"error": words})
    assert [sf.outcome(result) for result in (by_the_command, for_the_reviewer)] == [(1, "", f"coduck: {words}\n")] * 2
    assert unwritten == before
    assert beside.status == 200
    assert {thread_id: (thread["mirrored"], thread["state"]) for thread_id, thread in viewed(server).items()} == {tid: (True, "open"), other: (False, "resolved")}


# ==== rule 605: an issue whose twin was emptied


def test_a_message_in_the_mirrored_thread_is_refused_while_the_issue_has_no_twin(coduck, server, isolated, note, tmp_path):
    path = seeded(isolated)
    tid = server.new_comment("issues", ISSUE, "Does it flood every year?", mirrored=True)
    other = server.new_comment("issues", ISSUE, "A local thread.")
    made(acted(tmp_path, receive()))
    kept = threads_of(path)[tid]
    without_twin(path)
    before = written(path)
    words = f"{NAMED} has no twin, so its mirrored thread {tid} takes no message"

    by_the_page = server.comment("issues", ISSUE, "reply", thread=tid, body="Every year since the dam.")
    by_the_command = coduck(tmp_path, "issue", "reply", "7", tid, note("Every year since the dam."))
    for_the_reviewer = coduck(tmp_path, "-n", FORK, "issue", "reply", "-w", "7", tid, note("Every year since the dam."))
    arrived = acted(tmp_path, receive(OTHER_ADDRESS))
    unwritten = written(path)
    view = server.comments("issues", ISSUE)
    beside = server.comment("issues", ISSUE, "reply", thread=other, body="It stays local.")
    posted = acted(tmp_path, {"kind": "edit", "thread": tid, "message": messages(kept)[0]["id"], "comment": OTHER_ADDRESS})
    sf.hand_commit(path, {ISSUE_PATH: ISSUE_FILE}, when=None)
    with_a_twin_again = server.comment("issues", ISSUE, "reply", thread=tid, body="Every year since the dam.")

    assert (by_the_page.status, by_the_page.json) == (409, {"error": words})
    assert [sf.outcome(result) for result in (by_the_command, for_the_reviewer)] == [(1, "", f"coduck: {words}\n")] * 2
    assert refusal(arrived) == (1, "", f"Refused: {words}")
    assert unwritten == before
    assert (view["twinned"], {thread["id"]: thread["mirrored"] for thread in view["threads"]}) == (False, {tid: True, other: False})
    assert threads_of(path)[tid][: len(kept)] == kept
    assert (beside.status, posted.status, with_a_twin_again.status) == (200, 0, 200)
    assert [event["body"] for event in messages(threads_of(path)[tid])] == ["Does it flood every year?", "It floods here too.", "Every year since the dam."]


@pytest.mark.parametrize("twin", ["owner/pond", "#7", "owner/pond#0", "owner/pond#07", "https://example.test/owner/pond/issues/7", "[owner/pond#7, owner/reeds#2]"])
def test_an_issue_has_a_twin_only_while_its_header_holds_one_in_its_form(twin, server, isolated):
    seeded(isolated, {ISSUE_PATH: sf.issue(TITLE, state="todo", text=TEXT, twin=twin)})

    started = server.comment("issues", ISSUE, "thread", body="Does it flood every year?", mirrored=True)

    assert (started.status, started.json) == (409, {"error": f"{NAMED} has no twin, so no thread of it is mirrored"})
    assert server.comments("issues", ISSUE)["twinned"] is False


# ==== rule 606: who starts a mirrored thread


def test_no_command_starts_a_mirrored_thread(coduck, server, isolated, note, tmp_path):
    path = seeded(isolated)
    tid = server.new_comment("issues", ISSUE, "Does it flood every year?")
    verbs = [line.split()[0] for words in (("issue",), ("project",)) for line in coduck.ok(tmp_path, *words, "-h").out.splitlines() if line.startswith("    ")]
    options = {words: set(re.findall(r"(?<![\w-])-[a-z]\b", coduck.ok(tmp_path, *words, "-h").out)) for words in (("issue", "comment"), ("issue", "reply"), ("issue", "resolve"))}

    coduck.ok(tmp_path, "-n", FORK, "issue", "comment", "-w", "7", note("Posted for the reviewer."))
    coduck.ok(tmp_path, "-n", FORK, "issue", "reply", "-w", "7", tid, note("Replied for the reviewer."))
    coduck.ok(tmp_path, "issue", "comment", "7", note("Posted by an agent."))
    before = written(path)
    refused = [
        acted(tmp_path, {"kind": "mirror", "thread": tid}, by=AGENT),
        acted(tmp_path, {"kind": "mirror", "thread": tid}, by=REVIEWER, role="reviewer", through=FORK),
        acted(tmp_path, {"kind": "thread", "body": "A mirrored one.", "mirrored": True}, by=AGENT),
        acted(tmp_path, {"kind": "thread", "body": "A mirrored one.", "mirrored": True}, by=REVIEWER, role="reviewer", through=FORK),
    ]
    unwritten = written(path)
    by_the_reviewer = made(acted(tmp_path, {"kind": "mirror", "thread": tid}, by=REVIEWER, role="reviewer"))

    assert verbs.count("comment") == 2 and [verb for verb in verbs if "mirror" in verb] == []
    assert options == {("issue", "comment"): {"-h", "-w", "-l"}, ("issue", "reply"): {"-h", "-w"}, ("issue", "resolve"): {"-h"}}
    assert [one.usage for one in commandcases.TREE if "mirror" in one.usage] == []
    assert [refusal(result) for result in refused] == [(1, "", f"Refused: {BY_THE_REVIEWER}")] * 4
    assert unwritten == before
    assert by_the_reviewer["version"] == g.version_of(path, ISSUE_REF)
    assert {thread["id"]: thread["mirrored"] for thread in server.comments("issues", ISSUE)["threads"]} == {thread_id: thread_id == tid for thread_id in threads_of(path)}


def test_the_route_takes_the_mark_and_brings_nothing_in(server, isolated):
    path = seeded(isolated)
    tid = server.new_comment("issues", ISSUE, "Does it flood every year?")
    (message,) = (event["id"] for event in messages(threads_of(path)[tid]))
    before = written(path)

    brought = [server.comment("issues", ISSUE, **receive()), server.comment("issues", ISSUE, "edit", thread=tid, message=message, body="Does it flood each year?")]
    unwritten = written(path)
    marked = server.comment("issues", ISSUE, "mirror", thread=tid)

    assert [(answer.status, answer.json) for answer in brought] == [
        (400, {"error": "a request writes no receive action on comments: it brings in what the twin of an issue holds"}),
        (400, {"error": "a request writes no edit action on comments: it brings in what the twin of an issue holds"}),
    ]
    assert unwritten == before
    assert marked.status == 200
    assert sf.untimed(threads_of(path)[tid][-1:]) == [{"type": "mirror", "author": REVIEWER, "role": "reviewer"}]


# ==== rule 610: what the command prints


def test_issue_show_and_issue_comments_say_which_thread_is_mirrored(coduck, server, isolated, tmp_path):
    seeded(isolated)
    local = server.new_comment("issues", ISSUE, "A local thread.")
    mirrored = server.new_comment("issues", ISSUE, "Does it flood every year?")
    server.comment("issues", ISSUE, "mirror", thread=mirrored).expect_ok()
    made(acted(tmp_path, receive(at=LATER)))

    printed = coduck.ok(tmp_path, "issue", "comments", "7").out.splitlines()
    waiting = coduck.ok(tmp_path, "issue", "show", "-u", "7").out.splitlines()
    as_json = json.loads(coduck.ok(tmp_path, "issue", "comments", "-j", "7").out)
    waiting_json = json.loads(coduck.ok(tmp_path, "issue", "show", "-u", "-j", "7").out)

    assert sorted(line for line in printed if line.startswith("thread ")) == sorted([f"thread {local} on the issue, open", f"thread {mirrored} on the issue, mirrored, open"])
    assert sorted(line for line in waiting if line.startswith("thread ")) == sorted([f"thread {local} on the issue, open", f"thread {mirrored} on the issue, mirrored, open"])
    assert f"  {REVIEWER} marked it as mirrored at " in "\n".join(printed)
    assert {thread["id"]: thread["mirrored"] for thread in as_json["threads"]} == {local: False, mirrored: True}
    assert {thread["id"]: thread["mirrored"] for thread in waiting_json["threads"]} == {local: False, mirrored: True}
    assert as_json["twinned"] is True


def test_issue_comments_prints_a_message_with_the_text_it_has_and_its_edit_with_the_text_before(coduck, server, isolated, tmp_path):
    path = seeded(isolated)
    tid = server.new_comment("issues", ISSUE, "Does it flood every year?", mirrored=True)
    made(acted(tmp_path, receive(body="Yes, since 1990.")))
    asked, answer = messages(threads_of(path)[tid])
    made(acted(tmp_path, {"kind": "edit", "thread": tid, "message": answer["id"], "body": "Yes, since 1994."}))
    made(acted(tmp_path, {"kind": "edit", "thread": tid, "message": asked["id"], "comment": OTHER_ADDRESS}))
    corrected, posted = threads_of(path)[tid][4:]

    printed = coduck.ok(tmp_path, "issue", "comments", "7").out.splitlines()
    shown = json.loads(coduck.ok(tmp_path, "issue", "comments", "-j", "7").out)["threads"][0]["events"]

    # An edit names its message as the line of that message does, and says once what the message said before.
    assert printed[1:-1] == [
        f"thread {tid} on the issue, mirrored, open",
        f"  {REVIEWER} marked it as mirrored at {asked['at']}",
        f"  {LOGIN} at {EARLIER}:",
        "    Yes, since 1994.",
        f"  {REVIEWER} at {asked['at']}:",
        "    Does it flood every year?",
        f"  {SYNC} edited the message of {LOGIN} at {EARLIER} at {corrected['at']}, which said:",
        "    Yes, since 1990.",
        f"  {SYNC} recorded {OTHER_ADDRESS} as the comment of the message of {REVIEWER} at {asked['at']} at {posted['at']}",
    ]
    assert [(event["message"], event["of"], event.get("was")) for event in shown if event["type"] == "edit"] == [
        (answer["id"], {"author": LOGIN, "at": EARLIER}, "Yes, since 1990."),
        (asked["id"], {"author": REVIEWER, "at": asked["at"]}, None),
    ]


def test_wait_and_watch_name_the_new_kinds_of_write(coduck, server, isolated, tmp_path):
    path = seeded(isolated)
    tid = server.new_comment("issues", ISSUE, "Does it flood every year?")
    (message,) = (event["id"] for event in messages(threads_of(path)[tid]))
    since = g.version_of(path, ISSUE_REF)
    started = threads_of(path)[tid][0]["at"]

    server.comment("issues", ISSUE, "mirror", thread=tid).expect_ok()
    made(acted(tmp_path, receive()))
    made(acted(tmp_path, {"kind": "edit", "thread": tid, "message": message, "body": "Does it flood each year?", "comment": OTHER_ADDRESS}))
    news = coduck.ok(tmp_path, "issue", "wait", "-s", since, "-t", "1", "7").out
    lines = watched(tmp_path, started, ("mirror", "receive", "edit"))

    asked = f"the message of {REVIEWER} at {threads_of(path)[tid][1]['at']}"
    assert news.splitlines()[:-1] == [
        f"mirror thread {tid} of issue {ISSUE}",
        f"  thread {tid} on the issue, mirrored",
        f"    {REVIEWER} marked it as mirrored at {threads_of(path)[tid][2]['at']}",
        f"receive comment on issue {ISSUE}",
        f"  thread {tid} on the issue, mirrored",
        f"    {LOGIN} at {EARLIER}:",
        "      It floods here too.",
        f"edit message {message} in thread {tid} of issue {ISSUE}",
        f"  thread {tid} on the issue, mirrored",
        f"    {SYNC} edited {asked} at {threads_of(path)[tid][4]['at']}, which now says:",
        "      Does it flood each year?",
        f"    {SYNC} recorded {OTHER_ADDRESS} as the comment of {asked} at {threads_of(path)[tid][4]['at']}",
    ]
    assert [(line["kind"], line["name"], line["event"], line["thread"], line["by"]) for line in lines] == [("issue", ISSUE, "mirror", tid, REVIEWER), ("issue", ISSUE, "receive", tid, SYNC), ("issue", ISSUE, "edit", tid, SYNC)]


# ==== rule 600: the format and its migration


def test_migrate_brings_comments_of_formats_1_and_2_to_format_3_by_a_commit_of_comments_json_alone(coduck, isolated, note, start_server, tmp_path):
    path = seeded(isolated, remote=False)
    other_ref = sf.comments_ref("issues", ALONE)
    server = start_server()
    tid = server.new_comment("issues", ISSUE, "Does it flood every year?")
    coduck.ok(tmp_path, "issue", "reply", "7", tid, note("Every year since the dam."))
    server.new_comment("issues", ALONE, "Do they hide the heron?")
    current = server.new_comment("projects", PROJECT, "Who keeps the path?")
    server.stop()
    g.comments_as_format_2(path, ISSUE_REF)
    g.comments_as_format_1(path, other_ref)
    tips = {ref: g.commit_of(path, ref) for ref in (ISSUE_REF, other_ref)}
    logs = {ref: {name: blob for name, blob in g.tree_files(path, tip).items() if name != "comments.json"} for ref, tip in tips.items()}
    project_tip = sf.comment_tip(path, "projects", PROJECT)
    reader = start_server()

    unread = [
        coduck(tmp_path, "issue", "comments", "7"),
        coduck(tmp_path, "issue", "show", "-u", "7"),
        coduck(tmp_path, "issue", "comment", "7", note("Into it.")),
        coduck(tmp_path, "issue", "reply", "7", tid, note("To it.")),
        coduck(tmp_path, "issue", "resolve", "7", tid),
        coduck(tmp_path, "issue", "wait", "-t", "0", "7"),
    ]
    answers = [reader.get(ROUTE), reader.comment("issues", ISSUE, "reply", thread=tid, body="To it."), reader.comment("issues", ISSUE, "thread", body="Into it."), reader.comment("issues", ISSUE, "mirror", thread=tid)]
    summary = reader.get("/api/comments").expect_ok().json
    reader.stop()
    unmoved = {ref: g.commit_of(path, ref) for ref in tips}
    first = coduck(tmp_path, "state", "migrate")
    migrated = {ref: g.commit_info(path, ref) for ref in tips}
    second = coduck(tmp_path, "state", "migrate")
    settled = {ref: g.commit_of(path, ref) for ref in tips}
    after = start_server()
    replied = after.comment("issues", ISSUE, "reply", thread=tid, body="Then it needs a drain.")

    assert [sf.outcome(result) for result in unread] == [(1, "", f"coduck: {NOT_READ}\n")] * 6
    assert [(answer.status, answer.json["error"]) for answer in answers] == [(409, NOT_READ)] * 4
    assert (summary["issues"], list(summary["projects"])) == ({}, [PROJECT])
    assert unmoved == tips
    assert sf.outcome(first) == (0, f"{NOTHING_LEFT}\nbrought 2 refs of comments to format 3 in the state repository\n", "")
    for ref, old in tips.items():
        step = migrated[ref]
        assert step.parents == [old], ref
        assert (step.author_name, step.committer_name, step.message.split("\n")[0]) == ("coduck", "coduck", "migrate by coduck"), ref
        assert g.changed_paths(path, step.sha) == {"comments.json"}, ref
        assert {name: blob for name, blob in g.tree_files(path, step.sha).items() if name != "comments.json"} == logs[ref], ref
    assert [json.loads(sf.comment_files(path, "issues", name)["comments.json"]) for name in (ISSUE, ALONE)] == [{"format": 3, "kind": "issue", "name": name} for name in (ISSUE, ALONE)]
    assert sf.comment_tip(path, "projects", PROJECT) == project_tip
    assert sf.outcome(second) == (0, f"{NOTHING_LEFT}\n{IN_FORMAT}\n", "")
    assert settled == {ref: step.sha for ref, step in migrated.items()}
    assert replied.status == 200
    assert [event["id"] for event in viewed(after)[tid]["events"] if event["type"] == "message"][:2] == ["#1", "#2"]
    assert list(sf.comment_threads(path, "projects", PROJECT)) == [current]


# ==== rule 612: a replay judges each as when it was made


def test_a_second_mark_made_on_another_instance_is_held_back_in_the_replay(server, isolated, tmp_path):
    store = ef.offline(isolated, FILES)
    mine = server.new_comment("issues", ISSUE, "Does it flood every year?")
    theirs = server.new_comment("issues", ISSUE, "Does the path flood too?")
    other = ef.other_instance(store, tmp_path)

    made(acted(tmp_path, {"kind": "mirror", "thread": theirs}, by=REVIEWER, role="reviewer", env=other.env))
    marked = server.comment("issues", ISSUE, "mirror", thread=mine).expect_ok().json["version"]
    replied = server.comment("issues", ISSUE, "reply", thread=mine, body="Every year since the dam.").expect_ok().json["version"]
    came = ef.came_in(store, other, ISSUE_REF)
    ef.replayed(tmp_path, ISSUE_REF)

    assert g.commit_info(store, ISSUE_REF).parents == [came]
    assert {tid: [event["type"] for event in events] for tid, events in threads_of(store).items()} == {mine: ["open", "message", "message"], theirs: ["open", "message", "mirror"]}
    assert ef.held() == [(marked, "mirror", {"kind": "issue", "name": ISSUE}, [f"thread {theirs} of {NAMED} is mirrored already, and an issue has one mirrored thread"])]
    assert lf.pending_ids(ISSUE_REF)[-1:] == [replied]


def test_a_comment_that_two_instances_bring_in_ends_as_one_message(server, isolated, tmp_path):
    store = ef.offline(isolated, FILES)
    tid = server.new_comment("issues", ISSUE, "Does it flood every year?", mirrored=True)
    other = ef.other_instance(store, tmp_path)

    made(acted(tmp_path, receive(), by=ef.OTHER, env=other.env))
    made(acted(tmp_path, receive()))
    mine = made(acted(tmp_path, receive(OTHER_ADDRESS, LATER, "Ours has a drain.")))["version"]
    came = ef.came_in(store, other, ISSUE_REF)
    ef.replayed(tmp_path, ISSUE_REF)
    said = messages(threads_of(store)[tid])
    replayed = ef.after(store, ISSUE_REF, came)

    # The comment the remote holds already is made again as a commit that changes nothing, rule 389.
    assert [g.changed_paths(store, commit) for commit in replayed] == [set(), {f"threads/{tid}.jsonl"}]
    assert [(event["body"], event.get("comment")) for event in said] == [("Does it flood every year?", None), ("It floods here too.", ADDRESS), ("Ours has a drain.", OTHER_ADDRESS)]
    assert ef.held() == []
    assert g.version_of(store, ISSUE_REF) == mine


def test_a_comment_that_opened_a_thread_here_lands_in_the_thread_mirrored_on_another_instance(server, isolated, tmp_path):
    store = ef.offline(isolated, FILES)
    theirs = server.new_comment("issues", ISSUE, "Does the path flood too?")
    other = ef.other_instance(store, tmp_path)

    made(acted(tmp_path, {"kind": "mirror", "thread": theirs}, by=REVIEWER, role="reviewer", env=other.env))
    opened = made(acted(tmp_path, receive()))
    named = made(acted(tmp_path, receive(OTHER_ADDRESS, LATER, "Ours has a drain.", thread=opened["thread"])))
    ef.came_in(store, other, ISSUE_REF)
    ef.replayed(tmp_path, ISSUE_REF)
    built = {tid: [event.get("body", event["type"]) for event in events] for tid, events in threads_of(store).items()}
    again = made(acted(tmp_path, receive(OTHER_ADDRESS, LATER, "Ours has a drain.")))

    # The comment is not lost: it lands in the one mirrored thread, and the thread it had opened here is not built.
    assert opened["thread"] != theirs
    assert built == {theirs: ["open", "Does the path flood too?", "mirror", "It floods here too."]}
    # What named the thread it had opened is held as every write to a thread whose opening did not land.
    assert ef.held() == [(named["version"], "receive", {"kind": "issue", "name": ISSUE}, [f"thread {opened['thread']} is held back with the entry that opened it"])]
    # No message holds the address of the comment held back, so it lands when it is brought in again.
    assert again["thread"] == theirs
    assert [(event["body"], event.get("comment")) for event in messages(threads_of(store)[theirs])] == [("Does the path flood too?", None), ("It floods here too.", ADDRESS), ("Ours has a drain.", OTHER_ADDRESS)]


def test_a_reply_in_the_mirrored_thread_is_held_back_where_the_replay_finds_no_twin(server, isolated, tmp_path):
    store = ef.offline(isolated, FILES)
    first = sf.head(store)
    tid = server.new_comment("issues", ISSUE, "Does it flood every year?", mirrored=True)
    taken = g.commit_of(store, ISSUE_REF)
    other = server.new_comment("issues", ISSUE, "A local thread.")
    in_the_mirrored = server.comment("issues", ISSUE, "reply", thread=tid, body="Every year since the dam.").expect_ok().json["version"]
    beside = server.comment("issues", ISSUE, "reply", thread=other, body="It stays local.").expect_ok().json["version"]

    # The remote holds the mirrored thread, and on its main another instance emptied the twin of the issue.
    ef.came_in_on_main(store, first, {ISSUE_PATH: WITHOUT_TWIN})
    lf.fetched(store, ISSUE_REF, taken)
    ef.replayed(tmp_path, sf.MAIN, ISSUE_REF)

    assert {thread_id: [event.get("body", event["type"]) for event in events] for thread_id, events in threads_of(store).items()} == {
        tid: ["open", "mirror", "Does it flood every year?"],
        other: ["open", "A local thread.", "It stays local."],
    }
    assert ef.held() == [(in_the_mirrored, "reply", {"kind": "issue", "name": ISSUE}, [f"{NAMED} has no twin, so its mirrored thread {tid} takes no message"])]
    assert g.version_of(store, ISSUE_REF) == beside
