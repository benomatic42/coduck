"""Rules 792 to 800: the sync of comments of the GitHub sync. The mirrored thread of an issue in CoDuck and the
comments of its twin are one conversation: every message of the mirrored thread that holds no address of a comment
is posted to the twin with its text as it is, and then holds the address of its comment, while every other thread
stays local (792); every comment of the twin whose address no message holds arrives as a message under the login of
its author, at its time, and starts the mirrored thread where the issue has none (793); a post that was cut off is
not made twice (794); an edit of a comment arrives as an edit event, and a comment that was deleted keeps its message
(795); a post that GitHub refuses is an open item, which retry posts again (796); a message that holds the address of
a comment counts as posted, also where that comment is on another issue than the twin (797); the addresses kept in
the messages are the truth, so the database decides no pairing (798); the report holds what was posted and what was
received, each a step of the sync log (799); and comments are synced for CoDuck alone, and only where the sync
config syncs them (800). A message and its comment are paired by the number of the comment, which the address that
the message holds names (section 3.3 of the build plan).

The sets of a mirrored thread and the steps of a plan are functions of values, tested on Worlds made by hand with
tests/syncpaircases.py. The store of CoDuck is called in the test's own process, on a state repository of the test.
A sync run is the command, run in the child Python of ghfixtures.syncing against the stand-in for GitHub."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path

import pytest

import ghapi
import ghfixtures as gh
import ghsyncfixtures as gs
import gitfixtures as g
import statefixtures as sf
import storedfixtures as st
import syncpaircases as pc
from coduck import (
    cli,
    common,
    syncconfig,
    syncdb,
    syncgithub,
    syncplan,
    syncrun,
    syncstores,
)
from coduck.syncplan import Message, Thread
from conftest import AGENT, REVIEWER, VERSION, Result, environment
from syncpaircases import A, B, C, G, H, items, shown, step

WEB = "https://github.com"
# The sync attributes of a sync config that syncs the comments too.
WITH_COMMENTS = pc.FIELDS | {"comments"}
# When a comment was made on GitHub, and when it was edited there; and between the two, the update time of the twin
# at which its comments were last read.
MADE, EDITED = "2026-12-01T09:00:00Z", "2026-12-02T10:30:00Z"
READ = "2026-12-02T08:00:00Z"
WRITTEN = "2026-12-01T08:00:00+00:00"
MIRRORED = "0a0a0a0a"


def address(twin: str, number: int) -> str:
    """The address of a comment of an issue on GitHub, that of its page."""
    repo, _, issue = twin.partition("#")
    return f"{WEB}/{repo}/issues/{issue}#issuecomment-{number}"


def comment(twin: str, number: int, body: str = "Seen on the board as well.", author: str = "mallard", created: str = MADE, updated: str | None = None) -> syncgithub.Comment:
    """A comment of the issue on GitHub as syncgithub reads one, edited where a time of an update is given."""
    return syncgithub.Comment(number, address(twin, number), author, created, updated or created, body)


def message(name: str, body: str, held: str | None = None, author: str = REVIEWER, at: str = WRITTEN) -> Message:
    """A message of a mirrored thread, with the address of its comment where it holds one."""
    return Message(name, body, held, author, at)


def thread(*messages: Message) -> Thread:
    return Thread(MIRRORED, messages)


def planned(threads: Mapping[str, Thread] | None = None, comments: Mapping[str, Sequence[syncgithub.Comment]] | None = None, **changes) -> syncplan.Plan:
    """The plan of a product sync for CoDuck that syncs comments, of the pair of A and G as the two were merged,
    with the mirrored threads and the comments given, each by its local issue and by its twin."""
    config = changes.pop("config", pc.coduck_config(fields=WITH_COMMENTS))
    locals = changes.pop("locals", [pc.local(A, G)])
    remotes = changes.pop("remotes", [pc.remote(G)])
    pairs = changes.pop("pairs", [pc.based(local, remote) for local, remote in zip(locals, remotes, strict=False) if local.twin is not None])
    return syncplan.plan(pc.world(config, locals, remotes, pairs, threads=threads or {}, comments=comments or {}, **changes))


# ==== the sets of a mirrored thread, and the steps of a plan


def test_the_three_sets_of_a_mirrored_thread():
    """Paired holds every message that holds the address of a comment, to post every message that holds none, in
    the order of the thread, and to bring in every comment of the twin whose address no message holds, in the order
    GitHub gives them."""
    messages = (message("00000001", "First.", address(G, 1)), message("00000002", "Second."), message("00000003", "Third.", address(H, 9)), message("00000004", "Fourth."))
    comments = (comment(G, 1, "First."), comment(G, 2), comment(G, 3))

    found = syncplan.comment_sets(thread(*messages), comments)
    unread = syncplan.comment_sets(thread(*messages), None)
    started = syncplan.comment_sets(None, comments)

    assert ([one.id for one in found.paired], [one.id for one in found.to_post], [one.address for one in found.to_bring_in]) == (["00000001", "00000003"], ["00000002", "00000004"], [address(G, 2), address(G, 3)])
    assert ([one.id for one in unread.paired], [one.id for one in unread.to_post], unread.to_bring_in) == (["00000001", "00000003"], ["00000002", "00000004"], ())
    assert (started.paired, started.to_post, [one.address for one in started.to_bring_in]) == ((), (), [address(G, 1), address(G, 2), address(G, 3)])


def test_a_plan_posts_each_message_without_an_address_in_the_order_of_the_thread():
    """Rule 792: a step for each message that holds no address, in the order of the thread, which names the message
    by its id and holds no text; a message that holds an address is not posted."""
    held = thread(message("00000001", "First.", address(G, 1)), message("00000002", "Second."), message("00000003", "Third."))

    plan = planned({A: held}, {G: (comment(G, 1, "First."),)})

    assert shown(plan.steps) == [step("post", A, G, "comments", "00000002"), step("post", A, G, "comments", "00000003")]
    assert items(plan) == []


def test_a_plan_posts_a_thread_whose_twin_a_look_found_unchanged():
    """Rule 792: what is to post is read from the thread alone, so a message is posted also where the comments of
    its twin were not read, and then nothing is brought in."""
    plan = planned({A: thread(message("00000001", "First."))})

    assert shown(plan.steps) == [step("post", A, G, "comments", "00000001")]


def test_a_plan_brings_in_each_comment_whose_address_no_message_holds():
    """Rule 793: a step for each comment of the twin that no message of the mirrored thread holds, in the order
    GitHub gives them, also where the issue has no mirrored thread yet, which the first of them then starts."""
    comments = {G: (comment(G, 1), comment(G, 2, "And on the wall.")), H: (comment(H, 5),)}
    locals = [pc.local(A, G), pc.local(B, H)]
    remotes = [pc.remote(G), pc.remote(H)]

    plan = planned({A: thread(message("00000001", "Seen on the board as well.", address(G, 1)))}, comments, locals=locals, remotes=remotes)

    assert shown(plan.steps) == [step("receive", A, G, "comments", address(G, 2)), step("receive", B, H, "comments", address(H, 5))]


def test_a_plan_follows_an_edit_of_a_comment_and_keeps_the_message_of_one_that_is_gone():
    """Rule 795: a step for each message whose comment was made or edited since the comments of its twin were last
    read, at that time or later, and holds another text than the message has now. A comment that did not change
    since that read, one whose text the message has, and one that is gone from the twin, as after it was deleted
    there, leave their messages as they are. Where the comments of the twin were never read, as after the database
    was lost, every message takes the text that its comment holds."""
    held = thread(
        message("00000001", "First.", address(G, 1)),
        message("00000002", "Second.", address(G, 2)),
        message("00000003", "Third, as edited.", address(G, 3)),
        message("00000004", "Fourth.", address(G, 4)),
    )
    comments = (comment(G, 1, "First, as edited.", updated=EDITED), comment(G, 2, "Second, as GitHub keeps it."), comment(G, 3, "Third, as edited.", updated=EDITED))

    plan = planned({A: held}, {G: comments}, comments_since={G: READ})
    at_the_read = planned({A: held}, {G: comments}, comments_since={G: EDITED})
    never_read = planned({A: held}, {G: comments})

    edited = step("edit-message", A, G, "comments", "00000001", address(G, 1))
    assert (shown(plan.steps), shown(at_the_read.steps)) == ([edited], [edited])
    assert shown(never_read.steps) == [edited, step("edit-message", A, G, "comments", "00000002", address(G, 2))]


def test_a_comment_of_a_twin_that_moved_is_still_the_comment_of_its_message():
    """Section 3.3 of the build plan: a message and its comment are paired by the number of the comment, which the
    address that the message holds names. A transfer of the twin to another repository keeps that number and changes
    the rest of the address. So no comment of a twin that moved is brought in a second time, an edit of one still
    reaches its message, and a comment that is new there is brought in. A text that names no comment is no number."""
    moved = f"{pc.ELSEWHERE}#3"
    held = thread(message("00000001", "First.", address(G, 1)), message("00000002", "Second.", address(G, 2)))
    comments = (comment(moved, 1, "First."), comment(moved, 2, "Second, as edited.", updated=EDITED), comment(moved, 5, "New at the new place."))

    found = syncplan.comment_sets(held, comments)
    plan = planned({A: held}, {G: comments}, remotes=[pc.remote(G, at=moved)], under={moved: G})

    assert ([one.id for one in found.paired], found.to_post, [one.address for one in found.to_bring_in]) == (["00000001", "00000002"], (), [address(moved, 5)])
    assert shown(plan.steps) == [
        step("follow", A, G, None, G, moved),
        step("receive", A, moved, "comments", address(moved, 5)),
        step("edit-message", A, moved, "comments", "00000002", address(moved, 2)),
    ]
    assert [syncplan.comment_number(text) for text in (address(G, 41), address(moved, 7), None, G, f"{WEB}/{pc.REPO}/issues/41")] == [41, 7, None, None, None]


def test_a_message_that_holds_an_address_on_another_issue_counts_as_posted():
    """Rule 797: after the twin of an issue was changed, a message that holds the address of a comment of the twin
    it had is not posted again, an edit of the comments of the new twin does not reach it, and the comments of the
    new twin are brought in."""
    held = thread(message("00000001", "First.", address(G, 1)), message("00000002", "Second.", address(G, 2)))
    comments = (comment(H, 7, "On the new twin."),)

    plan = planned({A: held}, {H: comments}, locals=[pc.local(A, H)], remotes=[pc.remote(H)])

    assert shown(plan.steps) == [step("receive", A, H, "comments", address(H, 7))]


def test_the_steps_of_the_comments_come_after_every_other_step_pair_by_pair():
    """Rules 668 and 792: the comments come last in a plan, pair by pair in the order of the local keys: for each
    pair its posts, then what it brings in, then the edits it follows."""
    locals = [pc.local(A, G, title="Changed here"), pc.local(B, H), pc.local(C)]
    remotes = [pc.remote(G), pc.remote(H)]
    pairs = [pc.cached(A, G, title=(f"Title of {A}", f"Title of {G}")), pc.based(locals[1], remotes[1])]
    threads = {
        A: thread(message("00000001", "First.", address(G, 1)), message("00000002", "Second.")),
        B: thread(message("00000003", "Third.")),
    }
    comments = {G: (comment(G, 1, "First, as edited.", updated=EDITED), comment(G, 2))}

    plan = planned(threads, comments, locals=locals, remotes=remotes, pairs=pairs)

    assert shown(plan.steps) == [
        step("create-github", C, where=pc.REPO),
        step("write-github", A, G, "title", f"Title of {G}", "Changed here"),
        step("post", A, G, "comments", "00000002"),
        step("receive", A, G, "comments", address(G, 2)),
        step("edit-message", A, G, "comments", "00000001", address(G, 1)),
        step("post", B, H, "comments", "00000003"),
    ]


def test_a_post_that_failed_waits_as_an_open_item_while_comments_still_arrive():
    """Rule 796: while the World holds a failure of the comments of a local issue, as a post that GitHub refused,
    nothing of its thread is posted and the failure is an open item; what arrives is still brought in."""
    held = thread(message("00000001", "First."))

    plan = planned({A: held}, {G: (comment(G, 2),)}, failed={(A, "comments"): "GitHub answered 403: Forbidden"})

    assert shown(plan.steps) == [step("receive", A, G, "comments", address(G, 2))]
    assert items(plan) == [("failure", A, G, "comments")]


def test_a_plan_holds_no_step_of_comments_where_the_sync_config_syncs_none():
    """Rule 800: a sync config whose fields leave the comments out plans no step of them, and neither does a sync
    config for files, which has no threads."""
    threads = {A: thread(message("00000001", "First."))}
    comments = {G: (comment(G, 2),)}
    files = [pc.local(pc.FILE, G)]

    without = planned(threads, comments, config=pc.coduck_config())
    for_files = planned({pc.FILE: threads[A]}, comments, config=replace(pc.files_config(), fields=WITH_COMMENTS), locals=files)

    assert (shown(without.steps), shown(for_files.steps)) == ([], [])


def test_a_plan_holds_no_step_of_comments_for_a_thread_whose_pair_is_not_merged():
    """Design 5.14: the sets are worked out for the mirrored thread of each pair that the sync run merges. The
    thread of an issue that has no twin any more is left alone, and so is that of an issue whose twin could not be
    read, of one whose twin two issues name, and of a pair that is in no sync set."""
    threads = {key: thread(message(f"0000000{at}", "First.")) for at, key in enumerate((A, B, C, pc.D), start=1)}
    locals = [pc.local(A), pc.local(B, H), pc.local(C, G), pc.local(pc.D, G), pc.local("16-elsewhere", f"{pc.ELSEWHERE}#3", product=pc.OTHER_PRODUCT)]
    threads["16-elsewhere"] = thread(message("00000005", "First."))

    plan = planned(threads, {}, locals=locals, remotes=[pc.remote(G), pc.remote(f"{pc.ELSEWHERE}#3")], pairs=[], failed={(B, "twin"): "GitHub answered 404: Not Found"})

    assert [one for one in shown(plan.steps) if one[0] in ("post", "receive", "edit-message")] == []


def test_a_plan_holds_no_step_of_comments_for_a_thread_that_an_open_step_holds_back():
    """Rule 794: a post that is open may have made a comment that no message holds the address of yet. So the thread
    of a pair whose local issue or twin the World holds back, as those of an open post are, gets no step: nothing of
    it is posted, and no comment of its twin is brought in or followed, while the thread of another pair is
    carried."""
    threads = {A: thread(message("00000001", "First."), message("00000002", "Second.", address(G, 2))), B: thread(message("00000003", "Third."))}
    comments = {G: (comment(G, 2, "Second, as edited.", updated=EDITED), comment(G, 5, "First.", author="drake"))}
    locals = [pc.local(A, G), pc.local(B, H)]
    remotes = [pc.remote(G), pc.remote(H)]

    by_local = planned(threads, comments, locals=locals, remotes=remotes, held=frozenset({A}))
    by_twin = planned(threads, comments, locals=locals, remotes=remotes, held=frozenset({G}))
    free = planned(threads, comments, locals=locals, remotes=remotes)

    other = step("post", B, H, "comments", "00000003")
    assert (shown(by_local.steps), shown(by_twin.steps)) == ([other], [other])
    assert shown(free.steps) == [
        step("post", A, G, "comments", "00000001"),
        step("receive", A, G, "comments", address(G, 5)),
        step("edit-message", A, G, "comments", "00000002", address(G, 2)),
        other,
    ]


def test_a_look_reads_the_threads_of_the_pairs_that_its_plan_merges_and_of_no_other():
    """Rules 656 and 792: the pairs whose mirrored threads and comments a look reads are the pairs that the plan of
    its World merges. Two local issues that name one twin, one by the address it had and one by the address it
    moved to, are no pair of that plan, so neither thread is read, while that of the pair beside them is."""
    there = f"{pc.REPO}#77"
    locals = [pc.local(A, G), pc.local(B, there), pc.local(C, H)]
    world = pc.world(pc.coduck_config(fields=WITH_COMMENTS), locals, [pc.remote(G, at=there), pc.remote(H)], [pc.cached(A, G), pc.cached(C, H)], under={there: G})

    assert ([pair.local.key for pair in syncrun.merged_pairs(world)], dict(syncplan.plan(world).sets.paired)) == ([C], {C: H})


def entry(word: str, result: str, before: object, after: object = None) -> dict:
    """An entry of the sync log of a step of the comments of A and G."""
    return {"step": word, "result": result, "local": A, "github": G, "attribute": "comments", "before": before, "after": after, "at": "2026-12-01T09:00:00+00:00"}


def test_what_finishing_an_open_step_of_the_comments_does():
    """Rule 794, the row of a post in the table of a sync run that was cut off: a post whose entry holds the address
    that GitHub gave has that address written into its message; one that holds none is in doubt, and is looked up
    among the comments of the twin before the message is posted; a comment to bring in and an edit to follow are
    made again; and a step that ended is done."""
    began = entry("post", "begun", "00000001")
    answered = entry("post", "answered", "00000001", address(G, 1))
    found = {
        "a post begun": syncplan.recovery([began], None, None, pc.NOW, DOUBT),
        "a post that got no answer": syncplan.recovery([began, began | {"answer": "error connecting to api.github.com"}], None, None, pc.NOW, DOUBT),
        "a post answered": syncplan.recovery([began, answered], None, None, pc.NOW, DOUBT),
        "a post done": syncplan.recovery([began, answered, answered | {"result": "done"}], None, None, pc.NOW, DOUBT),
        "a post refused": syncplan.recovery([began, began | {"result": "failed"}], None, None, pc.NOW, DOUBT),
        "a comment to bring in": syncplan.recovery([entry("receive", "begun", address(G, 2))], None, None, pc.NOW, DOUBT),
        "an edit to follow": syncplan.recovery([entry("edit-message", "begun", "00000001", address(G, 1))], None, None, pc.NOW, DOUBT),
    }

    assert found == {
        "a post begun": "create",
        "a post that got no answer": "create",
        "a post answered": "adopt",
        "a post done": "done",
        "a post refused": "done",
        "a comment to bring in": "redo",
        "an edit to follow": "redo",
    }


# ==== the comments of the store of CoDuck

ISSUE = "7-the-pond-floods-in-spring"
ALONE = "8-the-reeds-grow-too-tall"
TWIN = "acme/work#7"
FILES = sf.PRODUCTS | {
    f"issues/{ISSUE}.md": sf.issue("The pond floods in spring", state="todo", text="The path beside it is closed for a week.", twin=TWIN),
    f"issues/{ALONE}.md": sf.issue("The reeds grow too tall", state="todo", text="They hide the heron."),
}
CODUCK = replace(pc.coduck_config(fields=WITH_COMMENTS), product="1-coduck", create_product="1-coduck")
BY_THE_SYNC = ("gh-sync", ("Role: agent", f"Coduck: {VERSION}"))


def coduck_store() -> syncstores.CoduckStore:
    return syncstores.CoduckStore("default", CODUCK)


def seeded(isolated) -> Path:
    sf.seed(isolated, FILES)
    return sf.state_path(isolated)


def threads_of(path: Path, name: str = ISSUE) -> dict[str, list[dict]]:
    return sf.comment_threads(path, "issues", name)


def written_by(where: Path, sha: str) -> tuple[str, tuple[str, ...]]:
    """The author of a commit and its trailers but Action."""
    commit = g.commit_info(where, sha)
    return commit.author_name, tuple(st.without_action_trailer(st.parts_of(commit.message)[2]))


def test_the_store_gives_the_mirrored_thread_of_an_issue_and_no_other(server, isolated):
    """Rule 792: the store gives the mirrored thread of an issue, with each message's id, the text it has now, the
    address of its comment or none, its author and its time, in the order of the thread; it gives none for an issue
    whose threads are all local, and none for an issue that has no comments."""
    where = seeded(isolated)
    store = coduck_store()
    before = store.thread(ISSUE)
    local = server.new_comment("issues", ISSUE, "Among us: is the drain worth it?")
    only_local = store.thread(ISSUE)
    mirrored = server.new_comment("issues", ISSUE, "Does it flood every year?", mirrored=True)
    server.comment("issues", ISSUE, "reply", thread=mirrored, body="It did the last three.").expect_ok()

    found = store.thread(ISSUE)

    events = [event for event in threads_of(where)[mirrored] if event["type"] == "message"]
    assert (before, only_local, store.thread(ALONE)) == (None, None, None)
    assert found == Thread(mirrored, tuple(Message(event["id"], event["body"], None, REVIEWER, event["at"]) for event in events))
    assert [one.body for one in found.messages] == ["Does it flood every year?", "It did the last three."]
    assert (store.threads([ISSUE, ALONE]), store.threads([ALONE]), local != mirrored) == ({ISSUE: found}, {}, True)


def test_the_store_writes_a_comment_that_arrives_under_its_author_at_its_time(isolated):
    """Rule 793: a comment that arrives is written by the action receive of comments.py: a message of the mirrored
    thread, which it starts where the issue has none, under the login of its author, at the time of the comment, on
    the agent's side, that holds the address of the comment. The store answers the id of the message. The same
    comment brought in again writes nothing and answers the same message."""
    where = seeded(isolated)
    store = coduck_store()
    first = comment(TWIN, 41, "It floods here too.", author="mallard")
    second = comment(TWIN, 42, "And on the east bank.", author="teal", created=EDITED)

    made = store.receive(ISSUE, first)
    tip = sf.comment_tip(where, "issues", ISSUE)
    again = store.receive(ISSUE, first)
    after = sf.comment_tip(where, "issues", ISSUE)
    other = store.receive(ISSUE, second)

    found = store.thread(ISSUE)
    assert found is not None
    (events,) = threads_of(where).values()
    by_mallard = {"author": "mallard", "role": "agent", "at": common.iso(common.seconds(MADE))}
    assert events == [
        {"type": "open", **by_mallard},
        {"type": "mirror", **by_mallard},
        {"type": "message", **by_mallard, "id": made, "body": "It floods here too.", "comment": first.address},
        {"type": "message", "author": "teal", "role": "agent", "at": common.iso(common.seconds(EDITED)), "id": other, "body": "And on the east bank.", "comment": second.address},
    ]
    assert tip is not None
    assert (again, after, made != other) == (made, tip, True)
    assert found.messages == (Message(made, "It floods here too.", first.address, "mallard", common.iso(common.seconds(MADE))), Message(other, "And on the east bank.", second.address, "teal", common.iso(common.seconds(EDITED))))
    assert written_by(where, tip) == ("mallard", ("Role: agent", f"Coduck: {VERSION}"))


def test_the_store_gives_a_message_the_address_of_its_comment_and_the_text_of_an_edit(server, isolated):
    """Rules 792 and 795: once a message was posted, the store writes the address of its comment into it, and an edit
    of the comment as a new text of the message, each by the action edit of comments.py as gh-sync on the agent's
    side; the log of the thread only grows, and the view keeps the earlier text."""
    where = seeded(isolated)
    store = coduck_store()
    tid = server.new_comment("issues", ISSUE, "Does it flood every year?", mirrored=True)
    held = store.thread(ISSUE)
    assert held is not None
    (first,) = held.messages
    before = threads_of(where)[tid]

    store.posted(ISSUE, first.id, address(TWIN, 41))
    posted = sf.comment_tip(where, "issues", ISSUE)
    store.edited(ISSUE, first.id, "Does it flood every spring?")
    edited = sf.comment_tip(where, "issues", ISSUE)
    assert posted is not None and edited is not None

    events = threads_of(where)[tid]
    assert events[: len(before)] == before
    assert sf.untimed(events[len(before) :]) == [
        {"type": "edit", "author": "gh-sync", "role": "agent", "message": first.id, "comment": address(TWIN, 41)},
        {"type": "edit", "author": "gh-sync", "role": "agent", "message": first.id, "body": "Does it flood every spring?"},
    ]
    assert store.thread(ISSUE) == Thread(tid, (Message(first.id, "Does it flood every spring?", address(TWIN, 41), REVIEWER, first.at),))
    assert [written_by(where, sha) for sha in (posted, edited)] == [BY_THE_SYNC, BY_THE_SYNC]
    (viewed,) = (event for event in server.comments("issues", ISSUE)["threads"][0]["events"] if event["type"] == "message")
    assert viewed["versions"] == ["Does it flood every year?"]


def test_the_store_writes_no_comment_of_an_issue_without_a_mirrored_thread_or_of_another_state_repository(isolated):
    """An address and an edit go to a message of the mirrored thread, so an issue without one is refused; and the
    store reads and writes no comment while another state repository than its own is the current one."""
    where = seeded(isolated)
    store = coduck_store()
    elsewhere = syncstores.CoduckStore("work", CODUCK)

    refusals = []
    for call in (
        lambda: store.posted(ISSUE, "00000001", address(TWIN, 41)),
        lambda: store.edited(ISSUE, "00000001", "Another text."),
        lambda: elsewhere.thread(ISSUE),
        lambda: elsewhere.receive(ISSUE, comment(TWIN, 41)),
        lambda: elsewhere.posted(ISSUE, "00000001", address(TWIN, 41)),
        lambda: elsewhere.edited(ISSUE, "00000001", "Another text."),
    ):
        with pytest.raises(common.Refused) as refusal:
            call()
        refusals.append(str(refusal.value))

    assert refusals == [f"issue {ISSUE} has no mirrored thread, so no message of it takes the address of a comment or an edit"] * 2 + ["the sync config belongs to the state repository work, and the current one is default"] * 4
    assert threads_of(where) == {}


# ==== a sync run

PRODUCT, REPO = gs.PRODUCT, gs.REPO
OTHER_REPO = "acme/other"
NAME = "work"
KILLED = -9
FOLD = "1-fold-accents"
FOLDED = "Fold them when a note is searched."
ASKED = "Does it fold the cedilla too?"
STEPS = ("post", "receive", "edit-message")
# How many times a sync run sends a request that fails in a way that goes away.
TRIES = 3
# The child Python of a sync run that waits before it looks up a post in doubt.
DOUBT = 3
DOUBTING = f"import sys\nfrom coduck import cli, syncrun\nsyncrun.WRITE_PAUSE = 0\nsyncrun.DOUBT_SECONDS = {DOUBT}\nsys.exit(cli.main(sys.argv[1:]))\n"


@pytest.fixture
def sync(tmp_path: Path) -> gs.Sync:
    return gs.started(tmp_path)


def issue(title: str, state: str = "todo", text: str | None = None, **fields: str | Sequence[str] | None) -> str:
    """The file of an issue of the product of the tests."""
    return sf.issue(title, product=PRODUCT, state=state, text=text, **fields)


def run(sync: gs.Sync, cwd: Path, *args: object) -> Result:
    return sync.run(cwd, "gh", "sync", "run", *args, NAME, timeout=120)


def report(sync: gs.Sync, cwd: Path, status: tuple[int, ...] = (0,)) -> dict:
    """One sync run that writes without asking; answers its report."""
    ran = run(sync, cwd, "-j", "-y")
    assert ran.status in status, (ran.status, ran.out, ran.err)
    return json.loads(ran.out)


def paired(sync: gs.Sync, isolated, tmp_path: Path, config: str | None = None, labels: Sequence[str] = ()) -> tuple[Path, str]:
    """A state repository whose issue FOLD names its twin, an issue on GitHub that holds what it holds, the labels
    given among it, with the smallest sync config of the two, or the one given, registered, and one sync run made,
    which takes the pair and finds nothing to write. Answers the state repository and the twin."""
    sync.github.repo(REPO)
    twin = sync.github.issue(REPO, "Fold accents", body=FOLDED, status="Todo", labels=labels)
    store = gs.seeded(isolated, {FOLD: issue("Fold accents", text=FOLDED, twin=twin, labels=list(labels) or None)})
    sync.registered(NAME, gs.coduck_config() if config is None else config)
    first = report(sync, tmp_path)
    assert (first["edits"], first["posted"], first["received"], first["status"]) == ([{"local": FOLD, "github": twin}], [], [], 0)
    return store, twin


def sent(github: gh.GitHub, *ops: str) -> list[gh.Request]:
    return [one for one in github.requests() if one.op in ops]


def said(github: gh.GitHub, twin: str) -> list[tuple[str, str]]:
    """The comments of the issue on GitHub, each as the login of its author and its text."""
    return [(one["user"], one["body"]) for one in github.state_of(twin)["comments"]]


def addresses(github: gh.GitHub, twin: str) -> list[str]:
    """The address of each comment of the issue on GitHub, in their order."""
    return [address(twin, one["id"]) for one in github.state_of(twin)["comments"]]


def placed(github: gh.GitHub, twin: str, body: str, ago: int = 0, seen: bool = True) -> str:
    """A comment by the login of gh that GitHub holds on the issue, made so many seconds ago, and, where it is not
    to be seen, without the update time of the issue moving, so that a look reads it only once something else
    changed the twin. Answers its address."""
    with github.changing() as hub:
        held = hub["issues"][twin]
        updated = held["updated_at"]
        made = ghapi.add_comment(hub, twin, body, gh.LOGIN)
        if ago:
            made["created_at"] = made["updated_at"] = ghapi.stamp(int(time.time()) - ago)
        if not seen:
            held["updated_at"] = updated
        return address(twin, made["id"])


def as_answered(github: gh.GitHub, twin: str, number: int) -> dict:
    """The comment of that number as GitHub answers the request that made it."""
    with github.changing() as hub:
        held = hub["issues"][twin]
        return ghapi.comment_json(held, next(one for one in held["comments"] if one["id"] == number))


def changed(github: gh.GitHub, twin: str) -> None:
    """Moves the update time of the issue on GitHub, as a new comment on it does."""
    with github.changing() as hub:
        hub["issues"][twin]["updated_at"] = ghapi.tick(hub)


def begun(word: str, twin: str, before: object, after: object = None, name: str = NAME) -> None:
    """Leaves an open step of the comments of FOLD in the sync log of the sync config, as a sync run that stopped
    right after the first entry of the step does."""
    db = syncdb.Db()
    db.begin(1, name, db.config(name)[0]["digest"], syncplan.Step(word, FOLD, twin, "comments", before, after, None, None), gh.LOGIN if word == "post" else None)
    db.close()


def kinds(report: Mapping) -> list[tuple]:
    return [(one["kind"], one["local"], one["github"], one["attribute"]) for one in report["open_items"]]


def mirrored(name: str = FOLD) -> Thread:
    """The mirrored thread of the issue, which it must have, as the store of CoDuck gives it now."""
    found = coduck_store().thread(name)
    assert found is not None, f"issue {name} has no mirrored thread"
    return found


def steps() -> list[tuple]:
    """The steps of the comments in the sync log of the sync config, each as its word, its local issue, its twin, its
    sync attribute and what its entries say of it, in the order they began."""
    found: dict[int, list[dict]] = {}
    for entry in syncdb.Db().log(NAME):
        if entry["step"] in STEPS:
            found.setdefault(entry["step_id"], []).append(entry)
    return [(step[-1]["step"], step[-1]["local"], step[-1]["github"], step[-1]["attribute"], [entry["result"] for entry in step]) for step in found.values()]


def written_by_run(run: int) -> list[tuple]:
    """The entries that one sync run wrote of the steps of the comments, each as the word of its step and what it
    says, in the order they were written."""
    return [(entry["step"], entry["result"]) for entry in syncdb.Db().log(NAME) if entry["step"] in STEPS and entry["run"] == run]


# Rule 792.


def test_a_sync_run_posts_the_messages_of_the_mirrored_thread_as_they_are_and_no_other_thread(sync, server, isolated, tmp_path):
    """Rule 792: once the reviewer marked a thread as mirrored in the page, which sends the whole thread, the next
    sync run posts each of its messages to the twin, in the order of the thread, with its text as it is and nothing
    in front of it, under the login of gh, whoever wrote the message; each message then holds the address of its
    comment. Another thread of the issue posts nothing, and a sync run after that finds nothing to post."""
    store, twin = paired(sync, isolated, tmp_path)
    local = server.new_comment("issues", FOLD, "Among us: is the fold worth it?")
    tid = server.new_comment("issues", FOLD, "Does it fold the cedilla too?")
    aside = "  It does, in `fold()`.\n\n- and the ogonek\n- with two blanks at the end  "
    assert sf.comments_act(tmp_path, "issue", FOLD, {"kind": "reply", "thread": tid, "body": aside}, AGENT).returncode == 0
    server.comment("issues", FOLD, "mirror", thread=tid).expect_ok()
    waiting = mirrored()

    plan = json.loads(sync.run(tmp_path, "gh", "sync", "plan", "-j", NAME).out)
    found = report(sync, tmp_path)
    again = report(sync, tmp_path)

    first, second = waiting.messages
    made = addresses(sync.github, twin)
    assert [(one.body, one.comment, one.author) for one in waiting.messages] == [("Does it fold the cedilla too?", None, REVIEWER), (aside, None, AGENT)]
    assert plan["steps"] == [{"step": "post", "local": FOLD, "github": twin, "attribute": "comments", "from": one.id, "to": None, "where": None} for one in waiting.messages]
    assert said(sync.github, twin) == [(gh.LOGIN, "Does it fold the cedilla too?"), (gh.LOGIN, aside)]
    assert [one.body for one in sent(sync.github, "post")] == [{"body": "Does it fold the cedilla too?"}, {"body": aside}]
    assert found["posted"] == [{"local": FOLD, "github": twin, "comment": made[0], "message": first.id}, {"local": FOLD, "github": twin, "comment": made[1], "message": second.id}]
    assert mirrored() == Thread(tid, (replace(first, comment=made[0]), replace(second, comment=made[1])))
    assert [event["type"] for event in sf.comment_threads(store, "issues", FOLD)[local]] == ["open", "message"]
    assert (found["received"], found["status"], again["posted"], again["received"], again["status"]) == ([], 0, [], [], 0)
    assert (len(sent(sync.github, "post")), len(sf.comment_threads(store, "issues", FOLD))) == (2, 2)


def test_a_message_written_after_the_thread_was_mirrored_is_posted_by_the_next_sync_run(sync, server, isolated, tmp_path):
    """Rule 792: a message that is written in the mirrored thread later holds no address either, and the next sync
    run posts it, after the comments that are there."""
    _, twin = paired(sync, isolated, tmp_path)
    tid = server.new_comment("issues", FOLD, "Does it fold the cedilla too?", mirrored=True)
    report(sync, tmp_path)
    server.comment("issues", FOLD, "reply", thread=tid, body="And the ogonek?").expect_ok()

    found = report(sync, tmp_path)

    held = mirrored()
    assert said(sync.github, twin) == [(gh.LOGIN, "Does it fold the cedilla too?"), (gh.LOGIN, "And the ogonek?")]
    assert found["posted"] == [{"local": FOLD, "github": twin, "comment": addresses(sync.github, twin)[1], "message": held.messages[1].id}]
    assert [one.comment for one in held.messages] == addresses(sync.github, twin)


def test_the_thread_of_a_pair_that_its_twin_alone_brings_into_a_sync_set_is_carried(sync, server, isolated, tmp_path):
    """Rules 663, 667 and 792: a pair is merged where one of its two issues is in a sync set, and the mirrored thread
    of every pair that is merged is carried. Here the local issue passes no local filter, and its twin passes a
    GitHub filter on a state, which names an issue status while an issue read on GitHub holds the id of one: the
    message of the thread is posted, and the comment of the twin arrives in that thread."""
    filters = '[product.coduck.filters]\nlabels = { all = ["shared"] }\n\n[product.github.filters]\nstate = ["Todo"]\n'
    _, twin = paired(sync, isolated, tmp_path, gs.coduck_config(more=filters))
    tid = server.new_comment("issues", FOLD, ASKED, mirrored=True)
    waiting = mirrored().messages[0]
    arriving = address(twin, sync.github.comment(twin, "Seen on the board as well.", by="mallard"))

    plan = json.loads(sync.run(tmp_path, "gh", "sync", "plan", "-j", NAME).out)
    found = report(sync, tmp_path)

    held = {one.author: one for one in mirrored().messages}
    posted = held[REVIEWER].comment
    assert (plan["sets"]["local"], plan["sets"]["gh"], plan["sets"]["paired"]) == ([], [{"github": twin}], [{"local": FOLD, "github": twin}])
    assert [(one["step"], one["from"]) for one in plan["steps"]] == [("post", waiting.id), ("receive", arriving)]
    assert found["posted"] == [{"local": FOLD, "github": twin, "comment": posted, "message": waiting.id}]
    assert found["received"] == [{"local": FOLD, "github": twin, "comment": arriving, "message": held["mallard"].id}]
    assert (mirrored().id, [arriving, posted], said(sync.github, twin)) == (tid, addresses(sync.github, twin), [("mallard", "Seen on the board as well."), (gh.LOGIN, ASKED)])


# Rule 793.


def test_a_comment_arrives_under_the_login_of_its_author_at_its_time_and_starts_the_mirrored_thread(sync, isolated, tmp_path):
    """Rule 793: a comment on the twin of an issue that has no mirrored thread starts one: its message stands under
    the GitHub login of its author, at the time of the comment, on the agent's side, and holds the address of the
    comment. The next comment arrives in that thread, and a comment that arrived is not brought in again."""
    store, twin = paired(sync, isolated, tmp_path)
    sync.github.comment(twin, "Seen on the board as well.", by="mallard")

    found = report(sync, tmp_path)
    sync.github.comment(twin, "And on the wall.", by="teal")
    second = report(sync, tmp_path)
    third = report(sync, tmp_path)

    on_github = sync.github.state_of(twin)["comments"]
    made = addresses(sync.github, twin)
    ((tid, events),) = sf.comment_threads(store, "issues", FOLD).items()
    by_mallard = {"author": "mallard", "role": "agent", "at": common.iso(common.seconds(on_github[0]["created_at"]))}
    assert events == [
        {"type": "open", **by_mallard},
        {"type": "mirror", **by_mallard},
        {"type": "message", **by_mallard, "id": events[2]["id"], "body": "Seen on the board as well.", "comment": made[0]},
        {"type": "message", "author": "teal", "role": "agent", "at": common.iso(common.seconds(on_github[1]["created_at"])), "id": events[3]["id"], "body": "And on the wall.", "comment": made[1]},
    ]
    assert found["received"] == [{"local": FOLD, "github": twin, "comment": made[0], "message": events[2]["id"]}]
    assert second["received"] == [{"local": FOLD, "github": twin, "comment": made[1], "message": events[3]["id"]}]
    assert (found["posted"], third["received"], third["posted"], sent(sync.github, "post")) == ([], [], [], [])
    assert mirrored().id == tid


def test_the_comments_of_a_twin_that_was_transferred_do_not_arrive_a_second_time(sync, server, isolated, tmp_path):
    """Rules 793 and 798, section 3.3 of the build plan: a message and its comment are paired by the number of the
    comment. GitHub keeps that number when it transfers the issue to another repository, and changes the rest of the
    address of the comment. Once the sync followed the twin, no comment of it arrives a second time and no message
    is posted again, and an edit of a comment that is made after the move reaches its message."""
    store, twin = paired(sync, isolated, tmp_path)
    sync.github.repo(OTHER_REPO)
    server.new_comment("issues", FOLD, ASKED, mirrored=True)
    number = sync.github.comment(twin, "Seen on the board.", by="mallard")
    report(sync, tmp_path)
    before = {one.author: one for one in mirrored().messages}
    moved = sync.github.transfer(twin, OTHER_REPO)
    sf.hand_commit(store, {f"issues/{FOLD}.md": issue("Fold every accent", text=FOLDED, twin=twin)}, when=None)

    followed = report(sync, tmp_path, status=(0, 3))
    again = report(sync, tmp_path, status=(0, 3))
    unchanged = {one.author: one for one in mirrored().messages}
    sync.github.edit_comment(number, "Seen on the board, and on the wall.")
    edited = report(sync, tmp_path, status=(0, 3))

    assert [(one["from"], one["to"]) for one in followed["moved"]] == [(twin, moved)]
    assert sent(sync.github, "comments")[-1].address == moved
    assert (followed["received"], followed["posted"], again["received"], again["posted"], edited["received"], edited["posted"]) == ([], [], [], [], [], [])
    assert (sorted(before), unchanged) == (sorted(["mallard", REVIEWER]), before)
    assert {one.author: one for one in mirrored().messages} == before | {"mallard": replace(before["mallard"], body="Seen on the board, and on the wall.")}
    assert (len(sent(sync.github, "post")), sorted(said(sync.github, moved))) == (1, sorted([(gh.LOGIN, ASKED), ("mallard", "Seen on the board, and on the wall.")]))
    assert steps()[-1] == ("edit-message", FOLD, moved, "comments", ["begun", "done"])


# Rule 794.


@pytest.mark.parametrize("when", ["before", "after"])
def test_a_post_that_was_cut_off_is_not_made_twice(sync, server, isolated, tmp_path, when: str):
    """Rule 794: a sync run that is killed at the request that posts a message leaves an open step, and a message
    without an address. The next sync run reads the comments that its own login wrote on the twin since the step
    began: where GitHub took the request it finds the comment by its text, writes its address into the message and
    posts nothing; where the request never reached GitHub it finds none and posts the message. Either way the twin
    gets one comment of the message, and each entry that finishes the step holds the sync run that wrote it. A
    comment of the same text that another login wrote is no comment of the message, and arrives as a message of its
    own."""
    _, twin = paired(sync, isolated, tmp_path)
    server.new_comment("issues", FOLD, "Does it fold the cedilla too?", mirrored=True)
    sync.github.comment(twin, "Does it fold the cedilla too?", by="mallard")
    sync.github.cut("post", when)

    killed = run(sync, tmp_path, "-y")
    left = (steps(), len(said(sync.github, twin)), [one.comment for one in mirrored().messages])
    found = report(sync, tmp_path)
    again = report(sync, tmp_path)

    theirs, ours = addresses(sync.github, twin)
    held = {one.author: one for one in mirrored().messages}
    assert killed.status == KILLED, (killed.status, killed.out, killed.err)
    assert left == ([("post", FOLD, twin, "comments", ["begun"])], 2 if when == "after" else 1, [None])
    assert said(sync.github, twin) == [("mallard", "Does it fold the cedilla too?"), (gh.LOGIN, "Does it fold the cedilla too?")]
    assert (len(sent(sync.github, "post")), held[REVIEWER].comment, held["mallard"].comment, len(held)) == (1, ours, theirs, 2)
    assert found["posted"] == [{"local": FOLD, "github": twin, "comment": ours, "message": held[REVIEWER].id}]
    assert found["received"] == [{"local": FOLD, "github": twin, "comment": theirs, "message": held["mallard"].id}]
    assert [step for step in steps() if step[0] == "post"] == ([("post", FOLD, twin, "comments", ["begun", "answered", "done"])] if when == "after" else [("post", FOLD, twin, "comments", ["begun", "failed"]), ("post", FOLD, twin, "comments", ["begun", "answered", "done"])])
    assert written_by_run(found["run"] - 1) == [("post", "begun")]
    assert [one for one in written_by_run(found["run"]) if one[0] == "post"] == ([("post", "answered"), ("post", "done")] if when == "after" else [("post", "failed"), ("post", "begun"), ("post", "answered"), ("post", "done")])
    assert (again["posted"], again["received"], again["status"]) == ([], [], 0)


def test_a_post_that_got_no_answer_stays_open_and_is_looked_up_by_the_next_sync_run(sync, server, isolated, tmp_path):
    """Rule 794: a post that gh could not carry is not known to have failed, and it is not sent again in the same
    sync run, also not in a later round of it, which the write of a title brings about here: its step stays open,
    and the sync run says so. The next sync run looks the comment up, finds none here, and posts the message,
    once."""
    store, twin = paired(sync, isolated, tmp_path)
    server.new_comment("issues", FOLD, "Does it fold the cedilla too?", mirrored=True)
    sf.hand_commit(store, {f"issues/{FOLD}.md": issue("Fold every accent", text=FOLDED, twin=twin)}, when=None)
    sync.github.refuse("post", 0, "error connecting to api.github.com")

    first = report(sync, tmp_path, status=(3,))
    asked = len(sent(sync.github, "post"))
    second = report(sync, tmp_path)

    assert [(one["step"], one["local"], one["attribute"]) for one in first["failures"]] == [("post", FOLD, "comments")]
    assert ([one["attribute"] for one in first["pushed"]], asked, len(sent(sync.github, "issues")) >= 3) == (["title"], 1, True)
    assert (first["posted"], first["open_items"]) == ([], [])
    assert said(sync.github, twin) == [(gh.LOGIN, "Does it fold the cedilla too?")]
    assert second["posted"] == [{"local": FOLD, "github": twin, "comment": addresses(sync.github, twin)[0], "message": mirrored().messages[0].id}]
    assert [step[4] for step in steps()] == [["begun", "begun", "failed"], ["begun", "answered", "done"]]


def test_the_next_sync_run_finishes_the_steps_of_comments_that_were_left_open(sync, server, isolated, tmp_path):
    """Rule 794: a sync run that stopped after GitHub answered its post and before it wrote the address into the
    message leaves a step whose second entry holds that address: the next sync run writes it into the message and
    posts nothing. A comment whose step was begun and that is no message yet is brought in again. The entries that
    finish the two steps hold the sync run that wrote them, so its report names the message as posted."""
    _, twin = paired(sync, isolated, tmp_path)
    server.new_comment("issues", FOLD, "Does it fold the cedilla too?", mirrored=True)
    waiting = mirrored().messages[0]
    posted = address(twin, sync.github.comment(twin, "Does it fold the cedilla too?", by=gh.LOGIN))
    arriving = address(twin, sync.github.comment(twin, "Seen on the board as well.", by="mallard"))
    db = syncdb.Db()
    digest = db.config(NAME)[0]["digest"]
    step_id = db.begin(1, NAME, digest, syncplan.Step("post", FOLD, twin, "comments", waiting.id, None, None, None), gh.LOGIN)
    db.note(step_id, "answered", after=posted)
    db.begin(1, NAME, digest, syncplan.Step("receive", FOLD, twin, "comments", arriving, None, None, None), None)
    db.close()

    found = report(sync, tmp_path)

    held = {one.author: one for one in mirrored().messages}
    assert (held[REVIEWER], held["mallard"].comment, len(held), sent(sync.github, "post")) == (replace(waiting, comment=posted), arriving, 2, [])
    assert found["posted"] == [{"local": FOLD, "github": twin, "comment": posted, "message": waiting.id}]
    assert found["received"] == [{"local": FOLD, "github": twin, "comment": arriving, "message": held["mallard"].id}]
    assert steps() == [("post", FOLD, twin, "comments", ["begun", "answered", "done"]), ("receive", FOLD, twin, "comments", ["begun", "failed"]), ("receive", FOLD, twin, "comments", ["begun", "done"])]
    assert written_by_run(found["run"]) == [("post", "done"), ("receive", "failed"), ("receive", "begun"), ("receive", "done")]
    assert (found["failures"], found["status"]) == ([], 0)


def test_the_next_sync_run_ends_a_comment_brought_in_and_an_edit_that_were_written_before_the_stop(sync, isolated, tmp_path):
    """Rules 793 and 795: a sync run that stopped after it wrote a comment as a message, or the edit of a comment into
    its message, and before the entry that says so, leaves an open step of something that happened. The next sync
    run says that each is done, with an entry of its own: the comment brought in by the message that holds its
    address, which its report names, and the edit once it read the comments of the twin, since the message has the
    text of its comment. It writes nothing to the thread."""
    store, twin = paired(sync, isolated, tmp_path)
    number = sync.github.comment(twin, "Seen on the board.", by="mallard")
    report(sync, tmp_path)
    (arrived,) = mirrored().messages
    sync.github.edit_comment(number, "Seen on the board, and on the wall.")
    coduck_store().edited(FOLD, arrived.id, "Seen on the board, and on the wall.")
    tip = sf.comment_tip(store, "issues", FOLD)
    begun("receive", twin, arrived.comment)
    begun("edit-message", twin, arrived.id, arrived.comment)

    found = report(sync, tmp_path)

    assert found["received"] == [{"local": FOLD, "github": twin, "comment": arrived.comment, "message": arrived.id}]
    assert steps()[1:] == [("receive", FOLD, twin, "comments", ["begun", "done"]), ("edit-message", FOLD, twin, "comments", ["begun", "done"])]
    assert written_by_run(found["run"]) == [("receive", "done"), ("edit-message", "done")]
    assert (found["failures"], found["status"], sf.comment_tip(store, "issues", FOLD)) == ([], 0, tip)


def test_an_edit_that_was_cut_off_before_it_was_written_is_followed_again(sync, isolated, tmp_path):
    """Rule 795: a sync run that stopped before it wrote the edit of a comment into its message leaves an open step
    of something that did not happen. The next sync run says so, with an entry of its own, and follows the edit: the
    message takes the text of its comment."""
    _, twin = paired(sync, isolated, tmp_path)
    number = sync.github.comment(twin, "Seen on the board.", by="mallard")
    report(sync, tmp_path)
    (arrived,) = mirrored().messages
    sync.github.edit_comment(number, "Seen on the board, and on the wall.")
    begun("edit-message", twin, arrived.id, arrived.comment)

    found = report(sync, tmp_path)

    assert mirrored().messages == (replace(arrived, body="Seen on the board, and on the wall."),)
    assert steps()[1:] == [("edit-message", FOLD, twin, "comments", ["begun", "failed"]), ("edit-message", FOLD, twin, "comments", ["begun", "done"])]
    assert written_by_run(found["run"]) == [("edit-message", "failed"), ("edit-message", "begun"), ("edit-message", "done")]
    assert (found["failures"], found["status"]) == ([], 0)


def test_a_thread_with_an_open_post_of_another_sync_config_is_left_alone(sync, server, isolated, tmp_path):
    """Rule 794 and section 5.9 of the design: a sync run leaves alone what an open step of another sync config
    names. A post that another sync config of the same local issue store began and did not finish may have made its
    comment, which no message holds the address of yet. The plan of this sync config holds no step of that thread,
    and its sync run posts nothing, does not read the comments of the twin, brings none in, and writes nothing to the
    thread."""
    store, twin = paired(sync, isolated, tmp_path)
    sync.registered("other", gs.coduck_config())
    server.new_comment("issues", FOLD, ASKED, mirrored=True)
    waiting = mirrored()
    placed(sync.github, twin, ASKED)
    begun("post", twin, waiting.messages[0].id, name="other")
    tip, read = sf.comment_tip(store, "issues", FOLD), len(sent(sync.github, "comments"))

    plan = json.loads(sync.run(tmp_path, "gh", "sync", "plan", "-j", NAME).out)
    found = report(sync, tmp_path)

    assert (plan["steps"], found["posted"], found["received"], steps()) == ([], [], [], [])
    assert (mirrored(), sf.comment_tip(store, "issues", FOLD)) == (waiting, tip)
    assert (sent(sync.github, "post"), len(sent(sync.github, "comments")), said(sync.github, twin)) == ([], read, [(gh.LOGIN, ASKED)])


def test_a_thread_whose_open_post_cannot_be_looked_up_is_left_alone_until_it_can(sync, server, isolated, tmp_path):
    """Rules 794 and 824: where the comments of the twin cannot be read when the next sync run looks an open post up,
    the post stays open, and that sync run takes no step on its thread: the comment that the post made is not brought
    in as a message of its own. It could not finish a step that an earlier sync run left open: it says so in an entry
    of its own, names the post among its failures, and ends with 1 once it carried out its plan. The sync run after
    it finds the comment, writes its address into the message, and posts nothing."""
    _, twin = paired(sync, isolated, tmp_path)
    server.new_comment("issues", FOLD, ASKED, mirrored=True)
    waiting = mirrored()
    sync.github.cut("post", "after")
    killed = run(sync, tmp_path, "-y")
    sync.github.refuse("comments", 0, "error connecting to api.github.com", times=TRIES)
    read = len(sent(sync.github, "comments"))

    first = report(sync, tmp_path, status=(1,))
    left = (mirrored(), steps(), len(sent(sync.github, "comments")))
    second = report(sync, tmp_path)

    (made,) = addresses(sync.github, twin)
    assert killed.status == KILLED, (killed.status, killed.out, killed.err)
    assert left == (waiting, [("post", FOLD, twin, "comments", ["begun", "begun"])], read + TRIES)
    assert (first["posted"], first["received"], [(one["step"], one["local"], one["github"], one["attribute"]) for one in first["failures"]]) == ([], [], [("post", FOLD, twin, "comments")])
    assert first["failures"][0]["answer"].startswith(f"it got no answer, and gh cannot read the comments of {twin} to see whether GitHub made the comment: ")
    assert second["posted"] == [{"local": FOLD, "github": twin, "comment": made, "message": waiting.messages[0].id}]
    assert (second["received"], second["status"], mirrored()) == ([], 0, Thread(waiting.id, (replace(waiting.messages[0], comment=made),)))
    assert (len(sent(sync.github, "post")), said(sync.github, twin)) == (1, [(gh.LOGIN, ASKED)])


def test_a_later_round_does_not_bring_in_the_comment_of_a_post_that_got_no_answer(sync, server, isolated, tmp_path):
    """Rule 794: a post that GitHub took and whose answer gh never got leaves its step open. A later round of the
    same sync run, which the write of a title brings about here, reads the twin again and would find the comment
    that the post made: it takes no step on that thread, so the comment is not brought in as a message of its own.
    The next sync run finds the comment by its login and its text, writes its address into the message, and posts
    nothing."""
    store, twin = paired(sync, isolated, tmp_path)
    server.new_comment("issues", FOLD, ASKED, mirrored=True)
    waiting = mirrored()
    made = placed(sync.github, twin, ASKED, seen=False)
    sf.hand_commit(store, {f"issues/{FOLD}.md": issue("Fold every accent", text=FOLDED, twin=twin)}, when=None)
    sync.github.refuse("post", 0, "error connecting to api.github.com")

    first = report(sync, tmp_path, status=(3,))
    left = mirrored()
    second = report(sync, tmp_path)

    assert [(one["step"], one["local"], one["attribute"]) for one in first["failures"]] == [("post", FOLD, "comments")]
    assert ([one["attribute"] for one in first["pushed"]], first["posted"], first["received"], left) == (["title"], [], [], waiting)
    assert second["posted"] == [{"local": FOLD, "github": twin, "comment": made, "message": waiting.messages[0].id}]
    assert (second["received"], second["status"], mirrored()) == ([], 0, Thread(waiting.id, (replace(waiting.messages[0], comment=made),)))
    assert (len(sent(sync.github, "post")), said(sync.github, twin)) == (1, [(gh.LOGIN, ASKED)])


def test_a_comment_that_the_login_wrote_before_a_post_began_is_not_the_comment_of_that_post(sync, server, isolated, tmp_path):
    """Rule 794: a post in doubt is looked up among the comments that the login of gh wrote since its step began. A
    comment of the same text that the same login wrote well before, as where the user whose login gh runs as wrote
    it on GitHub by hand, is no comment of the message: the message is posted, once, and that comment arrives as a
    message of its own."""
    _, twin = paired(sync, isolated, tmp_path)
    server.new_comment("issues", FOLD, "Thanks.", mirrored=True)
    theirs = placed(sync.github, twin, "Thanks.", ago=600)
    sync.github.cut("post", "before")

    killed = run(sync, tmp_path, "-y")
    found = report(sync, tmp_path)

    ours = addresses(sync.github, twin)[1]
    assert killed.status == KILLED, (killed.status, killed.out, killed.err)
    assert said(sync.github, twin) == [(gh.LOGIN, "Thanks."), (gh.LOGIN, "Thanks.")]
    assert {one.comment: one.author for one in mirrored().messages} == {ours: REVIEWER, theirs: gh.LOGIN}
    assert (len(sent(sync.github, "post")), [one["comment"] for one in found["posted"]], [one["comment"] for one in found["received"]]) == (1, [ours], [theirs])


def test_the_comment_of_another_message_is_not_the_comment_of_a_post_in_doubt(sync, server, isolated, tmp_path):
    """Rule 794: a comment that a message of the thread holds the address of is the comment of that message, and not
    that of a later message of the same text whose post was cut off: the later message is posted, once, and the step
    that was cut off is said to have failed."""
    _, twin = paired(sync, isolated, tmp_path)
    tid = server.new_comment("issues", FOLD, "Yes.", mirrored=True)
    report(sync, tmp_path)
    server.comment("issues", FOLD, "reply", thread=tid, body="Yes.").expect_ok()
    sync.github.cut("post", "before")

    killed = run(sync, tmp_path, "-y")
    found = report(sync, tmp_path)

    first, second = mirrored().messages
    assert killed.status == KILLED, (killed.status, killed.out, killed.err)
    assert (said(sync.github, twin), [first.comment, second.comment]) == ([(gh.LOGIN, "Yes."), (gh.LOGIN, "Yes.")], addresses(sync.github, twin))
    assert found["posted"] == [{"local": FOLD, "github": twin, "comment": second.comment, "message": second.id}]
    assert [step[4] for step in steps()] == [["begun", "answered", "done"], ["begun", "failed"], ["begun", "answered", "done"]]


def test_a_post_in_doubt_is_looked_up_only_once_its_first_entry_is_old_enough(sync, server, isolated, tmp_path):
    """Rule 794: whether GitHub lists a new comment at once is not known, and a list of issues shows a new issue only
    some seconds after it was made. So the sync run that finds a post in doubt waits until the first entry of its
    step is as old as the doubt lasts, as for a create in doubt, and only then reads the comments of the twin."""
    _, twin = paired(sync, isolated, tmp_path)
    server.new_comment("issues", FOLD, ASKED, mirrored=True)
    sync.github.cut("post", "after")
    killed = run(sync, tmp_path, "-y")
    began = common.seconds(next(entry for entry in syncdb.Db().log(NAME) if entry["step"] == "post")["at"])
    read = len(sent(sync.github, "comments"))

    done = subprocess.run([sys.executable, "-c", DOUBTING, "gh", "sync", "run", "-j", "-y", NAME], cwd=tmp_path, env=environment({**sync.stand_in.env()}), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)

    looked = sent(sync.github, "comments")[read]
    assert (killed.status, done.returncode) == (KILLED, 0), (killed.status, done.stdout, done.stderr)
    assert looked.at - began >= DOUBT
    assert ([one["comment"] for one in json.loads(done.stdout)["posted"]], len(sent(sync.github, "post"))) == (addresses(sync.github, twin), 1)


def test_a_twin_whose_comments_cannot_be_read_gets_nothing_of_its_thread_in_that_sync_run(sync, server, isolated, tmp_path):
    """Rules 792 and 793: where the comments of a twin cannot be read, the sync run says so with an open item, takes
    no step on the mirrored thread of its issue, and goes on; the next sync run reads them and carries the thread."""
    _, twin = paired(sync, isolated, tmp_path)
    server.new_comment("issues", FOLD, "Does it fold the cedilla too?", mirrored=True)
    sync.github.comment(twin, "Seen on the board as well.", by="mallard")
    sync.github.refuse("comments", 403, "Resource protected by organization SAML enforcement.")

    first = report(sync, tmp_path, status=(3,))
    left = (said(sync.github, twin), [one.comment for one in mirrored().messages], steps())
    second = report(sync, tmp_path)

    assert [(one["kind"], one["local"], one["github"], one["attribute"]) for one in first["open_items"]] == [("failure", FOLD, twin, "comments")]
    assert (first["posted"], first["received"], first["failures"]) == ([], [], [])
    assert left == ([("mallard", "Seen on the board as well.")], [None], [])
    assert ([one["local"] for one in second["posted"]], [one["local"] for one in second["received"]], second["open_items"], second["status"]) == ([FOLD], [FOLD], [], 0)
    assert said(sync.github, twin) == [("mallard", "Seen on the board as well."), (gh.LOGIN, "Does it fold the cedilla too?")]


# Rule 795.


def test_an_edit_of_a_comment_arrives_as_an_edit_event_and_a_deleted_comment_keeps_its_message(sync, server, isolated, tmp_path):
    """Rule 795: an edit of a comment on GitHub is written as an edit event of its message, by gh-sync on the agent's
    side: the message has the new text, and the view keeps the earlier one. Each entry of its step in the sync log
    holds the id of the message and the address of the comment. A comment that is deleted on GitHub keeps its
    message, with its text and its address."""
    store, twin = paired(sync, isolated, tmp_path)
    number = sync.github.comment(twin, "Seen on the board.", by="mallard")
    report(sync, tmp_path)
    before = mirrored()
    sync.github.edit_comment(number, "Seen on the board, and on the wall.")

    found = report(sync, tmp_path)
    edited = mirrored()
    sync.github.delete_comment(number)
    after = report(sync, tmp_path)

    (events,) = sf.comment_threads(store, "issues", FOLD).values()
    (first,) = before.messages
    (viewed,) = (event for event in server.comments("issues", FOLD)["threads"][0]["events"] if event["type"] == "message")
    assert sf.untimed(events[3:]) == [{"type": "edit", "author": "gh-sync", "role": "agent", "message": first.id, "body": "Seen on the board, and on the wall."}]
    assert edited == Thread(before.id, (replace(first, body="Seen on the board, and on the wall."),))
    assert (viewed["body"], viewed["versions"], viewed["comment"]) == ("Seen on the board, and on the wall.", ["Seen on the board."], first.comment)
    assert steps()[-1] == ("edit-message", FOLD, twin, "comments", ["begun", "done"])
    assert [(entry["result"], entry["before"], entry["after"]) for entry in syncdb.Db().log(NAME) if entry["step"] == "edit-message"] == [("begun", first.id, first.comment), ("done", first.id, first.comment)]
    assert (mirrored(), said(sync.github, twin)) == (edited, [])
    assert (found["status"], found["received"], after["status"], after["received"], after["posted"], sent(sync.github, "post")) == (0, [], 0, [], [], [])


def test_a_text_that_github_keeps_otherwise_than_it_was_sent_reaches_the_message_as_an_edit(sync, server, isolated, tmp_path):
    """Rules 745 and 795: the answer of a post is compared with the text that was sent, as every answer is. A post
    that GitHub answers with another text has not failed, since a step that failed would have the message posted
    again: the message holds the address of its comment, the step is done, and its last entry says that GitHub keeps
    another text. Once the comments of the twin are read, the message takes that text as an edit, though the comment
    was never edited on GitHub, and the view keeps the text that was sent."""
    _, twin = paired(sync, isolated, tmp_path)
    server.new_comment("issues", FOLD, ASKED, mirrored=True)
    made = placed(sync.github, twin, "Does it fold the cedilla?", seen=False)
    sync.github.refuse("post", 201, as_answered(sync.github, twin, syncplan.comment_number(made) or 0))

    found = report(sync, tmp_path)
    posted = mirrored().messages
    changed(sync.github, twin)
    after = report(sync, tmp_path)

    (held,) = mirrored().messages
    (viewed,) = (event for event in server.comments("issues", FOLD)["threads"][0]["events"] if event["type"] == "message")
    entries = [(entry["result"], entry["answer"]) for entry in syncdb.Db().log(NAME) if entry["step"] == "post"]
    assert found["posted"] == [{"local": FOLD, "github": twin, "comment": made, "message": held.id}]
    assert ([(one.body, one.comment) for one in posted], found["failures"], found["status"]) == ([(ASKED, made)], [], 0)
    assert entries == [("begun", None), ("answered", None), ("done", "GitHub keeps another text of this comment than was sent; the message takes it as an edit once the comments of the twin are read")]
    assert (held.body, held.comment, viewed["versions"]) == ("Does it fold the cedilla?", made, [ASKED])
    assert (steps()[-1], after["posted"], after["received"], after["status"]) == (("edit-message", FOLD, twin, "comments", ["begun", "done"]), [], [], 0)
    assert (len(sent(sync.github, "post")), said(sync.github, twin)) == (1, [(gh.LOGIN, "Does it fold the cedilla?")])


# Rule 796.


def refused_post(sync: gs.Sync, server, isolated, tmp_path: Path) -> tuple[str, dict, Thread]:
    """A mirrored thread of two messages whose first GitHub refuses to take, and a comment on the twin: the twin,
    the report of the sync run that met the refusal, and the thread as it is after."""
    _, twin = paired(sync, isolated, tmp_path)
    tid = server.new_comment("issues", FOLD, "Does it fold the cedilla too?", mirrored=True)
    server.comment("issues", FOLD, "reply", thread=tid, body="And the ogonek?").expect_ok()
    sync.github.comment(twin, "Seen on the board as well.", by="mallard")
    sync.github.refuse("post", 403, "Must have admin rights to Repository.")
    return twin, report(sync, tmp_path, status=(3,)), mirrored()


def test_a_post_that_github_refuses_is_an_open_item_and_waits(sync, server, isolated, tmp_path):
    """Rule 796: a post that GitHub refuses is a failure that stays: the sync run names it, ends with 3 and leaves
    an open item of the comments of the issue. No later message of the thread is posted before it, and the next sync
    run does not send the post again. A comment of the twin still arrives."""
    twin, first, held = refused_post(sync, server, isolated, tmp_path)

    second = report(sync, tmp_path, status=(3,))

    arrived = next(one for one in held.messages if one.author == "mallard")
    assert first["failures"] == [{"local": FOLD, "github": twin, "attribute": "comments", "step": "post", "answer": "GitHub answered 403: Must have admin rights to Repository.", "message": next(one.id for one in held.messages if one.comment is None)}]
    assert [(one["kind"], one["local"], one["github"], one["attribute"]) for one in first["open_items"]] == [("failure", FOLD, twin, "comments")]
    assert [(one["kind"], one["local"], one["github"], one["attribute"]) for one in second["open_items"]] == [("failure", FOLD, twin, "comments")]
    assert first["received"] == [{"local": FOLD, "github": twin, "comment": addresses(sync.github, twin)[0], "message": arrived.id}]
    assert (first["posted"], second["posted"], second["received"], second["failures"], said(sync.github, twin)) == ([], [], [], [], [("mallard", "Seen on the board as well.")])
    assert ([one.comment for one in held.messages if one.author == REVIEWER], len(sent(sync.github, "post")), mirrored()) == ([None, None], 1, held)
    assert steps() == [("post", FOLD, twin, "comments", ["begun", "failed"]), ("receive", FOLD, twin, "comments", ["begun", "done"])]


def test_a_refused_post_stays_refused_while_its_pair_is_in_no_sync_set(sync, server, isolated, tmp_path):
    """Rule 796: a post that GitHub refused stays a failure for as long as its message is the first of the thread
    that holds no address, also through a sync run in which neither issue of the pair is in a sync set, so that the
    pair is not merged. Once the pair is merged again the post is not sent again, and the open item is still there."""
    filters = '[sync.filters]\nlabels = { all = ["shared"] }\n'
    store, twin = paired(sync, isolated, tmp_path, gs.coduck_config(more=filters), labels=["shared"])
    server.new_comment("issues", FOLD, ASKED, mirrored=True)
    sync.github.refuse("post", 403, "Must have admin rights to Repository.")

    refused = report(sync, tmp_path, status=(3,))
    sf.hand_commit(store, {f"issues/{FOLD}.md": issue("Fold accents", text=FOLDED, twin=twin)}, when=None)
    leaving = report(sync, tmp_path, status=(3,))
    out = report(sync, tmp_path, status=(3,))
    sf.hand_commit(store, {f"issues/{FOLD}.md": issue("Fold accents", text=FOLDED, twin=twin, labels=["shared"])}, when=None)
    back = report(sync, tmp_path, status=(3,))

    waits = [("failure", FOLD, twin, "comments")]
    assert ([one["attribute"] for one in leaving["pushed"]], leaving["left"], out["left"], [one["attribute"] for one in back["pushed"]]) == (["labels"], [{"local": FOLD, "github": twin}], [], ["labels"])
    assert (kinds(refused), kinds(leaving), kinds(out), kinds(back)) == (waits, waits, waits, waits)
    assert (len(sent(sync.github, "post")), said(sync.github, twin), [one.comment for one in mirrored().messages]) == (1, [], [None])


def test_retry_posts_a_refused_message_again(sync, server, isolated, tmp_path):
    """Rule 796: after coduck gh sync retry of the issue, the next sync run posts the message that GitHub refused,
    and those behind it."""
    twin, _, held = refused_post(sync, server, isolated, tmp_path)

    asked = sync.run(tmp_path, "gh", "sync", "retry", FOLD)
    found = report(sync, tmp_path)

    assert (asked.status, asked.err) == (0, "")
    assert said(sync.github, twin) == [("mallard", "Seen on the board as well."), (gh.LOGIN, "Does it fold the cedilla too?"), (gh.LOGIN, "And the ogonek?")]
    assert [one["message"] for one in found["posted"]] == [one.id for one in held.messages if one.author == REVIEWER]
    assert (found["open_items"], found["status"]) == ([], 0)


def test_retry_of_the_comments_alone_posts_a_refused_message_again_and_the_sync_log_names_the_try(sync, server, isolated, tmp_path):
    """Rules 760 and 796: the failure of a post is one of the sync attribute comments of its issue. So retry takes
    that sync attribute and says what the next sync run tries again, is refused for a sync attribute of which
    nothing failed, and the sync run that posts the message names the try in its sync log."""
    twin, _, held = refused_post(sync, server, isolated, tmp_path)

    other = sync.run(tmp_path, "gh", "sync", "retry", FOLD, "title")
    asked = sync.run(tmp_path, "gh", "sync", "retry", FOLD, "comments")
    found = report(sync, tmp_path)

    assert (other.status, other.out, f"nothing failed for good for the title of {FOLD}" in other.err) == (1, "", True)
    assert (asked.status, asked.out, asked.err) == (0, f"the next sync run tries again what failed for {FOLD}: comments\n", "")
    assert [(entry["local"], entry["github"], entry["attribute"], entry["result"]) for entry in syncdb.Db().log(NAME) if entry["step"] == "retry"] == [(FOLD, twin, "comments", "done")]
    assert ([one["message"] for one in found["posted"]], found["open_items"], found["status"]) == ([one.id for one in held.messages if one.author == REVIEWER], [], 0)


def test_a_post_that_finds_its_twin_moved_is_no_failure_that_stays_and_the_twin_is_followed(sync, server, isolated, tmp_path, monkeypatch, capsys):
    """Rules 688 and 796: GitHub answers a post to an issue that was transferred with where it went, and makes no
    comment. Here the twin is transferred after the look and before its message is posted: the step has failed and
    the sync run ends with 3, but nothing is kept as a failure that stays and no open item is left, and the twin is
    taken out of what the database holds of GitHub. So the next sync run reads the twin by its number, follows it
    to its new place and posts the message there, with no try again asked for."""
    _, twin = paired(sync, isolated, tmp_path)
    sync.github.repo(OTHER_REPO)
    server.new_comment("issues", FOLD, ASKED, mirrored=True)
    waiting = mirrored().messages[0]
    for name, value in sync.stand_in.env().items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(syncrun, "WRITE_PAUSE", 0)
    post, places = syncgithub.GitHub.post, []

    def moved_first(self: syncgithub.GitHub, address: str, body: str) -> syncgithub.Comment:
        if not places:
            places.append(sync.github.transfer(address, OTHER_REPO))
        return post(self, address, body)

    monkeypatch.setattr(syncgithub.GitHub, "post", moved_first)

    status = cli.main(["gh", "sync", "run", "-j", "-y", NAME])

    found = json.loads(capsys.readouterr().out)
    kept_twin = syncdb.Db().remote(twin)
    later = report(sync, tmp_path)
    (moved,) = places
    assert (status, [(one["step"], one["attribute"], one["answer"].startswith("GitHub answered 301: ")) for one in found["failures"]]) == (3, [("post", "comments", True)])
    assert (found["open_items"], found["posted"], syncdb.Db().failures("coduck:default"), kept_twin) == ([], [], [], None)
    assert later["moved"] == [{"local": FOLD, "from": twin, "to": moved}]
    assert later["posted"] == [{"local": FOLD, "github": moved, "comment": addresses(sync.github, moved)[0], "message": waiting.id}]
    assert (said(sync.github, moved), [one.comment for one in mirrored().messages], later["open_items"]) == ([(gh.LOGIN, ASKED)], addresses(sync.github, moved), [])


# Rule 797.


def test_a_message_posted_to_the_twin_an_issue_had_is_not_posted_to_its_new_twin(sync, server, isolated, tmp_path):
    """Rule 797: after the twin of an issue was changed, a message of the mirrored thread that holds the address of
    a comment on the twin it had counts as posted and is not posted to the new twin; the comments of the new twin
    arrive after it."""
    store, twin = paired(sync, isolated, tmp_path)
    server.new_comment("issues", FOLD, "Does it fold the cedilla too?", mirrored=True)
    report(sync, tmp_path)
    posted = mirrored().messages[0]
    other = sync.github.issue(REPO, "Fold accents", body=FOLDED, status="Todo")
    sync.github.comment(other, "On the new twin.", by="mallard")
    sf.hand_commit(store, {f"issues/{FOLD}.md": issue("Fold accents", text=FOLDED, twin=other)}, when=None)

    found = report(sync, tmp_path, status=(0, 3))
    report(sync, tmp_path, status=(0, 3))

    held = mirrored()
    arrived = next(one for one in held.messages if one.author == "mallard")
    assert posted.comment == addresses(sync.github, twin)[0]
    assert (said(sync.github, twin), said(sync.github, other), len(sent(sync.github, "post"))) == ([(gh.LOGIN, "Does it fold the cedilla too?")], [("mallard", "On the new twin.")], 1)
    assert [(one.body, one.comment, one.author) for one in held.messages] == [("Does it fold the cedilla too?", posted.comment, REVIEWER), ("On the new twin.", addresses(sync.github, other)[0], "mallard")]
    assert [one for one in found["received"] if one["local"] == FOLD] == [{"local": FOLD, "github": other, "comment": addresses(sync.github, other)[0], "message": arrived.id}]
    assert [one for one in found["posted"] if one["local"] == FOLD] == []


# Rule 798.


def test_the_database_decides_no_pairing_of_a_message_and_a_comment(sync, server, isolated, tmp_path):
    """Rule 798: the address that each message holds is the truth. With everything the GitHub sync keeps on the
    machine removed between two sync runs, and the sync config registered anew, no message is posted twice and no
    comment is brought in twice."""
    store, twin = paired(sync, isolated, tmp_path)
    server.new_comment("issues", FOLD, "Does it fold the cedilla too?", mirrored=True)
    sync.github.comment(twin, "Seen on the board as well.", by="mallard")
    first = report(sync, tmp_path)
    held, tip = mirrored(), sf.comment_tip(store, "issues", FOLD)
    shutil.rmtree(syncdb.home())
    sync.registered(NAME, gs.coduck_config())

    second = report(sync, tmp_path)

    assert ([one["message"] for one in first["posted"]], [one["message"] for one in first["received"]]) == ([held.messages[0].id], [held.messages[1].id])
    assert (second["edits"], second["posted"], second["received"], second["status"]) == ([{"local": FOLD, "github": twin}], [], [], 0)
    assert (mirrored(), sf.comment_tip(store, "issues", FOLD), len(sent(sync.github, "post"))) == (held, tip, 1)
    assert said(sync.github, twin) == [("mallard", "Seen on the board as well."), (gh.LOGIN, "Does it fold the cedilla too?")]
    assert sent(sync.github, "comments")[-1].address == twin


# Rule 799.


def test_the_report_holds_what_was_posted_and_received_and_the_sync_log_a_step_for_each(sync, server, isolated, tmp_path):
    """Rule 799: the plan names each message a sync run would post and each comment it would bring in, and a sync
    run that nobody can agree to prints that plan and writes nothing. The report of a sync run names each message it
    posted and each comment it brought in, with the local issue, its twin, the address of the comment and the id of
    the message, as text and with -j; and the sync log holds a step for each: a post as three entries, begun,
    answered with the address that GitHub gave, and done, under the login of gh, and a comment brought in as two,
    the second with the id of its message. No entry holds a text of a message, and the help of the log says what the
    entry answered of a post holds."""
    _, twin = paired(sync, isolated, tmp_path)
    tid = server.new_comment("issues", FOLD, "Does it fold the cedilla too?", mirrored=True)
    sync.github.comment(twin, "Seen on the board as well.", by="mallard")

    shown_plan = sync.run(tmp_path, "gh", "sync", "plan", NAME)
    unasked = run(sync, tmp_path)
    nothing = (said(sync.github, twin), [one.comment for one in mirrored().messages], steps())
    printed = run(sync, tmp_path, "-y")
    server.comment("issues", FOLD, "reply", thread=tid, body="And the ogonek?").expect_ok()
    sync.github.comment(twin, "And on the wall.", by="teal")
    found = report(sync, tmp_path)

    held = {one.body: one for one in mirrored().messages}
    made = dict(zip([body for _, body in said(sync.github, twin)], addresses(sync.github, twin), strict=True))
    ours, theirs, later, last = (held[body] for body in ("Does it fold the cedilla too?", "Seen on the board as well.", "And the ogonek?", "And on the wall."))
    entries = [entry for entry in syncdb.Db().log(NAME) if entry["step"] in STEPS]
    assert (shown_plan.status, shown_plan.err, unasked.status, unasked.err, unasked.out) == (0, "", 3, "", shown_plan.out)
    assert shown_plan.out == (
        f"sync config {NAME}: 1 issue on GitHub and 1 local issue in its sync sets, 1 pair\n"
        f"  post to GitHub  {FOLD}  {twin}  message {ours.id}\n"
        f"  bring in  {FOLD}  {twin}  {theirs.comment}\n"
        "A sync run would create 0 issues on GitHub and 0 issues locally.\n"
        "It would post 1 message to GitHub and bring in 1 comment.\n"
    )
    assert nothing == ([("mallard", "Seen on the board as well.")], [None], [])
    assert (printed.status, printed.err) == (0, "")
    assert printed.out == (
        f"sync run {found['run'] - 1} of {NAME}\n"
        f"  posted             {FOLD}  {twin}  message {ours.id} as {ours.comment}\n"
        f"  received           {FOLD}  {twin}  {theirs.comment} as message {theirs.id}\n"
        f"folder: {found['folder']}\n"
        "Nothing is left.\n"
    )
    assert found["posted"] == [{"local": FOLD, "github": twin, "comment": made["And the ogonek?"], "message": later.id}]
    assert found["received"] == [{"local": FOLD, "github": twin, "comment": made["And on the wall."], "message": last.id}]
    assert steps() == [("post", FOLD, twin, "comments", ["begun", "answered", "done"]), ("receive", FOLD, twin, "comments", ["begun", "done"])] * 2
    assert [(entry["result"], entry["before"], entry["after"], entry["login"]) for entry in entries[:5]] == [
        ("begun", ours.id, None, gh.LOGIN),
        ("answered", ours.id, ours.comment, gh.LOGIN),
        ("done", ours.id, ours.comment, gh.LOGIN),
        ("begun", theirs.comment, None, None),
        ("done", theirs.comment, theirs.id, None),
    ]
    assert [word for word in ("cedilla", "ogonek", "board", "wall") if word in json.dumps(syncdb.Db().log(NAME))] == []
    assert "answered follows where GitHub made a new twin, with its number, or a comment that a post made, with its address;" in " ".join(sync.run(tmp_path, "gh", "sync", "log", "-h").out.split())


def test_the_report_holds_what_was_posted_and_received_beside_what_stays_local(sync, server, isolated, tmp_path):
    """Rules 638, 751 and 799: one sync run that posts a message, brings a comment in and finds an assignee that
    GitHub cannot assign names all three. Its report holds `posted`, `received` and `stays_local` beside each
    other, between what it created and the pairs that left, each with what it holds elsewhere, and its text a line
    for each in that order; and the help of run -j says what each of them holds."""
    store, twin = paired(sync, isolated, tmp_path)
    server.new_comment("issues", FOLD, ASKED, mirrored=True)
    sync.github.comment(twin, "Seen on the board as well.", by="mallard")
    sf.hand_commit(store, {f"issues/{FOLD}.md": issue("Fold accents", text=FOLDED, twin=twin, assignees=["bob"])}, when=None)

    found = report(sync, tmp_path)

    held = {one.author: one for one in mirrored().messages}
    ours, theirs = held[REVIEWER], held["mallard"]
    keys = list(found)
    assert keys[keys.index("created") + 1 : keys.index("left")] == ["posted", "received", "edited", "conflicts", "stays_local"]
    assert found["posted"] == [{"local": FOLD, "github": twin, "comment": ours.comment, "message": ours.id}]
    assert found["received"] == [{"local": FOLD, "github": twin, "comment": theirs.comment, "message": theirs.id}]
    assert found["stays_local"] == [{"local": FOLD, "github": twin, "attribute": "assignees", "value": ["bob"]}]
    assert syncplan.report_lines(found, {}) == [
        f"sync run {found['run']} of {NAME}",
        f"  posted             {FOLD}  {twin}  message {ours.id} as {ours.comment}",
        f"  received           {FOLD}  {twin}  {theirs.comment} as message {theirs.id}",
        f"  stays local        {FOLD}  {twin}  assignees: bob",
        f"folder: {found['folder']}",
        "Nothing is left.",
    ]
    said = " ".join(sync.run(tmp_path, "gh", "sync", "run", "-h").out.split())
    assert "posted and received, each with local, github, comment and message, conflicts, stays_local, with local, github, attribute and value, left," in said


# Rule 800.


def test_a_sync_config_that_leaves_the_comments_out_posts_and_reads_nothing(sync, server, isolated, tmp_path):
    """Rule 800: comments are synced only where the sync config syncs them. With comments among its excluded
    fields, a sync run posts no message of a mirrored thread, reads no comment of a twin and brings none in."""
    store, twin = paired(sync, isolated, tmp_path, gs.coduck_config(more='[sync]\nexcluded_fields = ["comments"]\n'))
    server.new_comment("issues", FOLD, "Does it fold the cedilla too?", mirrored=True)
    sync.github.comment(twin, "Seen on the board as well.", by="mallard")
    tip = sf.comment_tip(store, "issues", FOLD)

    plan = json.loads(sync.run(tmp_path, "gh", "sync", "plan", "-j", NAME).out)
    found = report(sync, tmp_path)

    assert (plan["steps"], found["posted"], found["received"], found["status"]) == ([], [], [], 0)
    assert (sent(sync.github, "comments", "post"), said(sync.github, twin)) == ([], [("mallard", "Seen on the board as well.")])
    assert (sf.comment_tip(store, "issues", FOLD), [one.comment for one in mirrored().messages]) == (tip, [None])


def test_a_sync_config_for_files_that_names_the_comments_is_refused(sync, isolated, tmp_path):
    """Rule 800: comments are synced for CoDuck alone. A sync config for files whose fields name the comments is
    not registered, since a file has no threads; one for CoDuck that names them is."""
    folder = tmp_path / "issues"
    folder.mkdir()
    sync.github.repo(REPO)
    gs.seeded(isolated, {})
    files = sync.written("notes", gs.files_config(folder, more='[sync]\nfields = ["title", "comments"]\n'))

    refused = sync.run(tmp_path, "gh", "sync", "new", "notes", files)
    sync.registered(NAME, gs.coduck_config(more='[sync]\nfields = ["title", "comments"]\n'))

    assert (refused.status, refused.out) == (1, "")
    assert "sync.fields.2: comments are not synced for files, since a file has no threads" in refused.err
    assert [row["name"] for row in syncdb.Db().configs()] == [NAME]
    assert "comments" in syncconfig.BUILT and syncdb.Db().config(NAME)[1].fields == {"title", "comments"}
