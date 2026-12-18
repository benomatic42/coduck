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
config syncs them (800).

The sets of a mirrored thread and the steps of a plan are functions of values, tested on Worlds made by hand with
tests/syncpaircases.py. The store of CoDuck is called in the test's own process, on a state repository of the test.
A sync run is the command, run in the child Python of ghfixtures.syncing against the stand-in for GitHub."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path

import pytest

import gitfixtures as g
import statefixtures as sf
import storedfixtures as st
import syncpaircases as pc
from coduck import common, syncgithub, syncplan, syncstores
from coduck.syncplan import Message, Thread
from conftest import REVIEWER, VERSION
from syncpaircases import A, B, C, G, H, items, shown, step

WEB = "https://github.com"
# The sync attributes of a sync config that syncs the comments too.
WITH_COMMENTS = pc.FIELDS | {"comments"}
# When a comment was made on GitHub, and when it was edited there.
MADE, EDITED = "2026-12-01T09:00:00Z", "2026-12-02T10:30:00Z"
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
    """Rule 795: a step for each message whose comment was edited on GitHub and holds another text than the message
    has now. A comment that was not edited, one whose text the message has, and one that is gone from the twin, as
    after it was deleted there, leave their messages as they are."""
    held = thread(
        message("00000001", "First.", address(G, 1)),
        message("00000002", "Second.", address(G, 2)),
        message("00000003", "Third, as edited.", address(G, 3)),
        message("00000004", "Fourth.", address(G, 4)),
    )
    comments = (comment(G, 1, "First, as edited.", updated=EDITED), comment(G, 2, "Second, as GitHub keeps it."), comment(G, 3, "Third, as edited.", updated=EDITED))

    plan = planned({A: held}, {G: comments})

    assert shown(plan.steps) == [step("edit-message", A, G, "comments", "00000001", address(G, 1))]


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
    assert local != mirrored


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
    by_mallard = {"author": "mallard", "role": "agent", "at": MADE}
    assert events == [
        {"type": "open", **by_mallard},
        {"type": "mirror", **by_mallard},
        {"type": "message", **by_mallard, "id": made, "body": "It floods here too.", "comment": first.address},
        {"type": "message", "author": "teal", "role": "agent", "at": EDITED, "id": other, "body": "And on the east bank.", "comment": second.address},
    ]
    assert tip is not None
    assert (again, after, made != other) == (made, tip, True)
    assert found.messages == (Message(made, "It floods here too.", first.address, "mallard", MADE), Message(other, "And on the east bank.", second.address, "teal", EDITED))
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
