"""Rules 830 to 833: what the sync of comments does not leave behind, and what it says of an edit and of a post that
failed. What GitHub cannot take is refused where
it is written: what is written into the mirrored thread of an issue is posted to its twin as it is, and GitHub takes
no comment of more than 65536 characters, so a longer message is refused in the mirrored thread, by the command and
by the route of the page alike, and so is the mark on a thread that holds one; every other thread takes a message of
any length, and a comment that arrives is never refused for its length (830). And the failures of a pair go with
the pair: a sync run that drops a pair from the pairs cache takes out the failures kept for it, in the same
transaction, and leaves no open item of them (831). Rule 832: the report of a sync run names each edit of a comment
that it took into a message, and such a sync run does not say that it had nothing to write. Rule 833: a post that
failed names its message, in the report of its sync run, in status and in the sync log.

The tests of the mirrored thread make their actions as tests/oracle/test_mirrored_threads.py does, on its state
repository, and those of a sync run are the command as tests/oracle/test_gh_sync_comments.py runs it, against the
stand-in for GitHub."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import test_gh_sync_comments as sc
import test_mirrored_threads as mt

import ghsyncfixtures as gs
import statefixtures as sf
from coduck import comments, syncdb, syncplan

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


# ==== rule 831: the failures of a pair that is dropped

STORE = "coduck:default"
FILTERED = '[sync.filters]\nlabels = { all = ["shared"] }\n'
REFUSED = "GitHub answered 403: Must have admin rights to Repository."


@pytest.fixture
def sync(tmp_path: Path) -> gs.Sync:
    return gs.started(tmp_path)


def failures() -> list[tuple]:
    """The failures that the database keeps for the local issue store of the tests, each as its local issue and its
    sync attribute."""
    return [(one["local"], one["attribute"]) for one in syncdb.Db().failures(STORE)]


def test_the_failures_of_a_pair_go_with_the_pair_that_a_sync_run_drops(sync, server, isolated, tmp_path):
    """Rule 831: a post that GitHub refused is a failure that stays for as long as its pair is in the pairs cache,
    also once the pair left its sync sets. Once the twin field of the issue is emptied, the sync run that drops the
    pair takes the failure out with it: its report holds no open item, it ends with 0, the database keeps no
    failure, and status has nothing that waits, with no retry asked for."""
    store, twin = sc.paired(sync, isolated, tmp_path, gs.coduck_config(more=FILTERED), labels=["shared"])
    server.new_comment("issues", sc.FOLD, sc.ASKED, mirrored=True)
    sync.github.refuse("post", 403, "Must have admin rights to Repository.")

    refused = sc.report(sync, tmp_path, status=(3,))
    sf.hand_commit(store, {f"issues/{sc.FOLD}.md": sc.issue("Fold accents", text=sc.FOLDED, twin=twin)}, when=None)
    leaving = sc.report(sync, tmp_path, status=(3,))
    kept = failures()
    sf.hand_commit(store, {f"issues/{sc.FOLD}.md": sc.issue("Fold accents", text=sc.FOLDED)}, when=None)
    dropping = sc.report(sync, tmp_path, status=(0, 3))
    after = failures()
    later = sc.report(sync, tmp_path, status=(0, 3))
    status = sync.run(tmp_path, "gh", "sync", "status", sc.NAME)

    waits = [("failure", sc.FOLD, twin, "comments")]
    assert (sc.kinds(refused), sc.kinds(leaving), leaving["left"], kept) == (waits, waits, [{"local": sc.FOLD, "github": twin}], [(sc.FOLD, "comments")])
    assert dropping["dropped"] == [{"local": sc.FOLD, "github": twin, "why": "unpaired"}]
    assert (dropping["open_items"], dropping["failures"], dropping["status"], after) == ([], [], 0, [])
    assert (later["dropped"], later["open_items"], later["status"]) == ([], [], 0)
    assert (status.status, status.out.splitlines()[0]) == (0, f"sync config {sc.NAME}: no open items")
    assert (len(sc.sent(sync.github, "post")), [one.comment for one in sc.mirrored().messages]) == (1, [None])


def test_the_database_takes_out_every_failure_of_a_local_issue_in_the_transaction_of_its_caller(isolated):
    """Rule 831: the failures of a local issue are taken out together, that of its pair as a whole, of each sync
    attribute and of its comments, and those of another local issue stay. Inside a transaction of the caller they
    are a part of it: where it fails, they are all there still."""
    db = syncdb.Db()
    kept = [(sc.FOLD, None), (sc.FOLD, "title"), (sc.FOLD, "comments"), ("2-sort-by-date", "labels")]
    for local, attribute in kept:
        db.fail(STORE, local, attribute, REFUSED, None, None)

    with pytest.raises(RuntimeError), db.transaction():
        db.drop_failures(STORE, sc.FOLD)
        raise RuntimeError("the transaction of the caller fails")
    undone = failures()
    db.drop_failures(STORE, sc.FOLD)

    assert (undone, failures()) == (kept, [("2-sort-by-date", "labels")])


# ==== rule 832: the report names an edit that was taken


def test_the_report_names_each_edit_of_a_comment_that_the_sync_run_took(sync, server, isolated, tmp_path):
    """Rule 832: a sync run that took an edit of a comment into its message names it in its report, with the local
    issue, its twin, the address of the comment and the id of the message: in `edits` with -j, and in a line of
    the text, with which the sync run does not say that it had nothing to write. A sync run that takes none holds
    none."""
    _, twin = sc.paired(sync, isolated, tmp_path)
    number = sync.github.comment(twin, "Seen on the board.", by="mallard")
    arrived = sc.report(sync, tmp_path)
    (first,) = sc.mirrored().messages
    sync.github.edit_comment(number, "Seen on the board, and on the wall.")

    found = sc.report(sync, tmp_path)
    sync.github.edit_comment(number, "Seen on the wall.")
    printed = sc.run(sync, tmp_path, "-y")
    nothing = sc.run(sync, tmp_path, "-y")

    assert (arrived["edits"], [one["message"] for one in arrived["received"]]) == ([], [first.id])
    assert found["edits"] == [{"local": sc.FOLD, "github": twin, "comment": first.comment, "message": first.id}]
    assert (found["received"], found["posted"], found["failures"], found["status"]) == ([], [], [], 0)
    assert (printed.status, printed.err, nothing.status, nothing.err) == (0, "", 0, "")
    assert printed.out == (
        f"sync run {found['run'] + 1} of {sc.NAME}\n"
        f"  edit taken         {sc.FOLD}  {twin}  {first.comment} into message {first.id}\n"
        f"folder: {found['folder']}\n"
        "Nothing is left.\n"
    )
    assert nothing.out == f"sync run {found['run'] + 2} of {sc.NAME}\n  nothing to write\nfolder: {found['folder']}\nNothing is left.\n"
    assert [one.body for one in sc.mirrored().messages] == ["Seen on the wall."]


def test_the_report_names_an_edit_that_the_sync_run_finished(sync, isolated, tmp_path):
    """Rule 832: the report is made from the entries of the sync log that the sync run wrote. So an edit that an
    earlier sync run began and wrote, and that this one ended once it had read both sides, is named in the report
    of this one, as a message that it finished posting is."""
    _, twin = sc.paired(sync, isolated, tmp_path)
    number = sync.github.comment(twin, "Seen on the board.", by="mallard")
    sc.report(sync, tmp_path)
    (first,) = sc.mirrored().messages
    sync.github.edit_comment(number, "Seen on the board, and on the wall.")
    sc.coduck_store().edited(sc.FOLD, first.id, "Seen on the board, and on the wall.")
    db = syncdb.Db()
    db.begin(1, sc.NAME, db.config(sc.NAME)[0]["digest"], syncplan.Step("edit-message", sc.FOLD, twin, "comments", first.id, first.comment, None, None), None)
    db.close()

    found = sc.report(sync, tmp_path)

    assert found["edits"] == [{"local": sc.FOLD, "github": twin, "comment": first.comment, "message": first.id}]
    assert (sc.written_by_run(found["run"]), found["failures"], found["status"]) == ([("edit-message", "done")], [], 0)


def test_the_edits_of_a_report_hold_the_pairs_found_and_then_the_edits_taken(sync, isolated, tmp_path):
    """Rule 832: `edits` holds the pairs that the sync run found in a twin field and had not seen, each with its
    local issue and its twin alone, and after them the edits of comments that it took, each with the address of its
    comment and the id of its message too; the text has a line `pair found` for the first and `edit taken` for the
    second. Here everything that the GitHub sync keeps is removed between two sync runs, so the second finds the
    pair anew and, since it reads the comments of the twin as never read, takes the edit."""
    _, twin = sc.paired(sync, isolated, tmp_path)
    number = sync.github.comment(twin, "Seen on the board.", by="mallard")
    sc.report(sync, tmp_path)
    (first,) = sc.mirrored().messages
    sync.github.edit_comment(number, "Seen on the board, and on the wall.")
    shutil.rmtree(syncdb.home())
    sync.registered(sc.NAME, gs.coduck_config())

    printed = sc.run(sync, tmp_path, "-y")
    shutil.rmtree(syncdb.home())
    sync.registered(sc.NAME, gs.coduck_config())
    sync.github.edit_comment(number, "Seen on the wall.")
    found = sc.report(sync, tmp_path)

    assert printed.out.splitlines()[1:3] == [f"  edit taken         {sc.FOLD}  {twin}  {first.comment} into message {first.id}", f"  pair found         {sc.FOLD}  {twin}"]
    assert found["edits"] == [{"local": sc.FOLD, "github": twin}, {"local": sc.FOLD, "github": twin, "comment": first.comment, "message": first.id}]


# ==== rule 833: a post that failed names its message


def test_a_post_that_github_refused_names_its_message_in_the_report_and_in_status(sync, server, isolated, tmp_path):
    """Rule 833: the failure of a post names the message that GitHub refused, by its id: in `failures` of the report
    with -j, as `message`, and in the line of the text; and status names it in the line of the open item of the
    comments of its issue, and with -j as `message` of that open item."""
    twin, first, held = sc.refused_post(sync, server, isolated, tmp_path)
    refused = next(one for one in held.messages if one.comment is None)
    since = first["open_items"][0]["since"]

    status = sync.run(tmp_path, "gh", "sync", "status", sc.NAME)
    document = json.loads(sync.run(tmp_path, "gh", "sync", "status", "-j", sc.NAME).out)
    sync.github.refuse("post", 403, "Must have admin rights to Repository.")
    sync.run(tmp_path, "gh", "sync", "retry", sc.FOLD)
    printed = sc.run(sync, tmp_path, "-y")

    assert refused.body == "Does it fold the cedilla too?"
    assert first["failures"] == [{"local": sc.FOLD, "github": twin, "attribute": "comments", "step": "post", "answer": REFUSED, "message": refused.id}]
    assert (status.status, status.out.splitlines()[:2]) == (3, [f"sync config {sc.NAME}: 1 open item", f"F  {sc.FOLD}  {twin}  comments  message {refused.id}  since {since}"])
    assert document["open_items"] == [{"kind": "failure", "local": sc.FOLD, "github": twin, "attribute": "comments", "since": since, "message": refused.id}]
    assert (printed.status, printed.out.splitlines()[1]) == (3, f"  failed             post  {sc.FOLD}  {twin}  comments  message {refused.id}: {REFUSED}")


def test_an_open_item_that_is_no_refused_post_names_no_message_in_status(sync, isolated, tmp_path):
    """Rule 833: only the open item of a post that GitHub refused names a message. One of another kind or of another
    sync attribute stands in status as it did, with -j too."""
    twin = f"{gs.REPO}#1"
    gs.seeded(isolated, {sc.FOLD: sc.issue("Fold accents", text=sc.FOLDED, twin=twin)})
    sync.github.repo(gs.REPO)
    sync.registered(sc.NAME, gs.coduck_config())
    db = syncdb.Db()
    db.keep_open_items(sc.NAME, [{"kind": "failure", "local": sc.FOLD, "github": twin, "attribute": attribute, "since": "2026-12-18T09:30:00+00:00"} for attribute in ("labels", "comments")])
    db.fail(STORE, sc.FOLD, "labels", REFUSED, frozenset(), frozenset())
    db.close()

    status = sync.run(tmp_path, "gh", "sync", "status", sc.NAME)
    document = json.loads(sync.run(tmp_path, "gh", "sync", "status", "-j", sc.NAME).out)

    assert status.out.splitlines()[1:3] == [f"F  {sc.FOLD}  {twin}  labels    since 2026-12-18T09:30:00+00:00", f"F  {sc.FOLD}  {twin}  comments  since 2026-12-18T09:30:00+00:00"]
    assert [sorted(one) for one in document["open_items"]] == [["attribute", "github", "kind", "local", "since"]] * 2


def test_the_sync_log_names_the_message_of_each_entry_of_a_post(sync, server, isolated, tmp_path):
    """Rule 833: the line that coduck gh sync log prints for an entry of a post names its message, as `message ID`,
    and once GitHub made the comment as `message ID as ADDRESS`, as the report names a message that was posted: for
    the entry that says the post failed, with what GitHub answered after it, and for every other entry of a post."""
    twin, _, held = sc.refused_post(sync, server, isolated, tmp_path)
    first, second = (one for one in held.messages if one.comment is None)
    sync.run(tmp_path, "gh", "sync", "retry", sc.FOLD)

    found = sc.report(sync, tmp_path)
    log = sync.run(tmp_path, "gh", "sync", "log", sc.NAME)

    made = {one["message"]: one["comment"] for one in found["posted"]}
    pair = f"{sc.FOLD}  {twin}"
    assert [line.partition("  post  ")[2] for line in log.out.splitlines() if "  post  " in line] == [
        f"begun  {pair}  message {first.id}",
        f"failed  {pair}  message {first.id}  {REFUSED}",
        f"begun  {pair}  message {first.id}",
        f"answered  {pair}  message {first.id} as {made[first.id]}",
        f"done  {pair}  message {first.id} as {made[first.id]}",
        f"begun  {pair}  message {second.id}",
        f"answered  {pair}  message {second.id} as {made[second.id]}",
        f"done  {pair}  message {second.id} as {made[second.id]}",
    ]
