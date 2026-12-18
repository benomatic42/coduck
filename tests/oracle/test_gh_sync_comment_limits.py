"""Rule 830: what GitHub cannot take is refused where it is written. What is written into the mirrored thread of an
issue is posted to its twin as it is, and GitHub takes no comment of more than 65536 characters. So a longer message
is refused in the mirrored thread, by the command and by the route of the page alike, and so is the mark on a thread
that holds one; every other thread takes a message of any length, and a comment that arrives is never refused for
its length.

The tests of the mirrored thread make their actions as tests/oracle/test_mirrored_threads.py does, on its state
repository."""

from __future__ import annotations

import test_mirrored_threads as mt

import statefixtures as sf
from coduck import comments

LIMIT = 65536
TOO_LONG = "a" * (LIMIT + 1)
NO_LONGER = "a mirrored thread takes no message of more than 65536 characters, since GitHub takes no longer comment"


# ==== rule 830: a message that GitHub cannot take


def test_a_message_that_github_cannot_take_is_refused_in_the_mirrored_thread(coduck, server, isolated, note, tmp_path):
    """Rule 830: a reply of more than 65536 characters in the mirrored thread is refused by the route of the page
    and by coduck issue reply, in words that name the limit and say that the thread is mirrored, and nothing is
    written. One of 65536 characters is taken, and so is the longer one in a thread that is not mirrored."""
    path = mt.seeded(isolated)
    tid = server.new_comment("issues", mt.ISSUE, "Does it flood every year?", mirrored=True)
    other = server.new_comment("issues", mt.ISSUE, "A local thread.")
    before = mt.written(path)
    words = f"thread {tid} of {mt.NAMED} is mirrored, and {NO_LONGER}: this one holds {LIMIT + 1}"

    by_the_page = server.comment("issues", mt.ISSUE, "reply", thread=tid, body=TOO_LONG)
    by_the_command = coduck(tmp_path, "issue", "reply", "7", tid, note(TOO_LONG))
    for_the_reviewer = coduck(tmp_path, "-n", mt.FORK, "issue", "reply", "-w", "7", tid, note(TOO_LONG))
    unwritten = mt.written(path)
    at_the_limit = server.comment("issues", mt.ISSUE, "reply", thread=tid, body=TOO_LONG[:LIMIT])
    beside = server.comment("issues", mt.ISSUE, "reply", thread=other, body=TOO_LONG)

    assert comments.COMMENT_LENGTH == LIMIT
    assert (by_the_page.status, by_the_page.json) == (409, {"error": words})
    assert [sf.outcome(result) for result in (by_the_command, for_the_reviewer)] == [(1, "", f"coduck: {words}\n")] * 2
    assert unwritten == before
    assert (at_the_limit.status, beside.status) == (200, 200)
    assert {thread: [len(event["body"]) for event in mt.messages(events)][1:] for thread, events in mt.threads_of(path).items()} == {tid: [LIMIT], other: [LIMIT + 1]}


def test_no_thread_becomes_the_mirrored_one_with_a_message_that_github_cannot_take(server, isolated):
    """Rule 830: a new thread does not start as the mirrored one with a message of more than 65536 characters, and a
    thread that holds such a message is not marked as mirrored, since the next sync run would post it. The thread
    itself is written where it is not to be mirrored."""
    path = mt.seeded(isolated)

    started = server.comment("issues", mt.ISSUE, "thread", body=TOO_LONG, mirrored=True)
    unwritten = mt.threads_of(path)
    local = server.new_comment("issues", mt.ISSUE, TOO_LONG)
    marked = server.comment("issues", mt.ISSUE, "mirror", thread=local)

    assert (started.status, started.json) == (409, {"error": f"{NO_LONGER}: this one holds {LIMIT + 1}"})
    assert unwritten == {}
    assert (marked.status, marked.json) == (409, {"error": f"thread {local} of {mt.NAMED} holds a message of {LIMIT + 1} characters, and {NO_LONGER}"})
    assert [event["type"] for event in mt.threads_of(path)[local]] == ["open", "message"]


def test_a_comment_that_arrives_is_never_refused_for_its_length(server, isolated, tmp_path):
    """Rule 830: a comment that arrives from the twin, and an edit of one, hold what GitHub holds: each is written
    into the mirrored thread whatever its length."""
    path = mt.seeded(isolated)
    tid = server.new_comment("issues", mt.ISSUE, "Does it flood every year?", mirrored=True)

    mt.made(mt.acted(tmp_path, mt.receive(body=TOO_LONG)))
    arrived = mt.messages(mt.threads_of(path)[tid])[-1]
    mt.made(mt.acted(tmp_path, {"kind": "edit", "thread": tid, "message": arrived["id"], "body": TOO_LONG + "b"}))

    (shown,) = (event for event in server.comments("issues", mt.ISSUE)["threads"][0]["events"] if event["type"] == "message" and event["id"] == arrived["id"])
    assert (len(arrived["body"]), arrived["comment"], len(shown["body"])) == (LIMIT + 1, mt.ADDRESS, LIMIT + 2)
