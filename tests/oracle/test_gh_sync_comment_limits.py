"""Rules 830 to 834: what the sync of comments does not leave behind, what it says of an edit and of a post that
failed, and the form of the times it writes. A message over the limit that GitHub names for a comment is refused where
it is written: what is written into the mirrored thread of an issue is posted to its twin as it is, and GitHub says
that a comment holds no more than 65536 characters, so a longer message is refused in the mirrored thread, by the
command and
by the route of the page alike, and so is the mark on a thread that holds one; every other thread takes a message of
any length, and a comment that arrives is never refused for its length (830). And the failures of a pair go with
the pair: a sync run that drops a pair from the pairs cache takes out the failures kept for it, in the same
transaction, and leaves no open item of them (831). Rule 832: the report of a sync run names each edit of a comment
that it took into a message, and such a sync run does not say that it had nothing to write. Rule 833: a post that
failed names its message, in the report of its sync run, in status and in the sync log. Rule 834: one form of a time:
what the sync brings in carries its time in the form every other message has, with the offset +00:00, whatever form
GitHub gave it in, and a message that holds another form is still read. And the page on the GitHub sync says what
was measured on GitHub of the comments of an issue.

The tests of the mirrored thread make their actions as tests/oracle/test_mirrored_threads.py does, on its state
repository, and those of a sync run are the command as tests/oracle/test_gh_sync_comments.py runs it, against the
stand-in for GitHub."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import test_gh_sync_comments as sc
import test_mirrored_threads as mt

import ghsyncfixtures as gs
import statefixtures as sf
from coduck import comments, common, syncdb, syncplan
from conftest import environment

LIMIT = 65536
TOO_LONG = "a" * (LIMIT + 1)
NO_LONGER = "a mirrored thread takes no message of more than 65536 characters, since GitHub says that a comment holds no more"


# ==== rule 830: a message over the limit that GitHub names


def test_a_message_over_the_limit_that_github_names_is_refused_in_the_mirrored_thread(coduck, server, isolated, note, tmp_path):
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


def test_no_thread_becomes_the_mirrored_one_with_a_message_over_the_limit_that_github_names(server, isolated):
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
# The child Python of a sync run whose database fails where it takes out the failures of a local issue.
FAILING = "import sys\nfrom coduck import cli, syncdb, syncrun\nsyncrun.WRITE_PAUSE = 0\nsyncrun.DOUBT_SECONDS = 0\n\n\ndef failing(self, store_key, local):\n    raise RuntimeError('the failures stay')\n\n\nsyncdb.Db.drop_failures = failing\nsys.exit(cli.main(sys.argv[1:]))\n"


@pytest.fixture
def sync(tmp_path: Path) -> gs.Sync:
    return gs.started(tmp_path)


def failures() -> list[tuple]:
    """The failures that the database keeps for the local issue store of the tests, each as its local issue and its
    sync attribute."""
    return [(one["local"], one["attribute"]) for one in syncdb.Db().failures(STORE)]


def pairs() -> list[tuple]:
    """The pairs that the pairs cache holds for the local issue store of the tests, each as its local issue and its
    twin."""
    return [(one.local, one.twin) for one in syncdb.Db().pairs(STORE)]


def drops() -> list[tuple]:
    """The entries of the sync log that say a pair was dropped, each as its local issue, its twin and what it says."""
    return [(one["local"], one["github"], one["result"]) for one in syncdb.Db().log(sc.NAME) if one["step"] == "drop"]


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


def test_a_pair_is_not_dropped_where_its_failures_cannot_be_taken_out(sync, server, isolated, tmp_path):
    """Rule 831: the failures of a pair go in the transaction that drops the pair and writes the entry of the sync
    log. So a sync run whose database fails where it takes the failures out drops nothing: the pair is in the pairs
    cache still, with its failure, and the sync log holds no entry of a drop. Were the failures taken out after
    that transaction, a sync run cut off between the two would leave a failure with no pair. The next sync run
    drops the pair and its failure together. The pair left its sync sets first, so that the drop is the one step."""
    store, twin = sc.paired(sync, isolated, tmp_path, gs.coduck_config(more=FILTERED), labels=["shared"])
    server.new_comment("issues", sc.FOLD, sc.ASKED, mirrored=True)
    sync.github.refuse("post", 403, "Must have admin rights to Repository.")
    sc.report(sync, tmp_path, status=(3,))
    sf.hand_commit(store, {f"issues/{sc.FOLD}.md": sc.issue("Fold accents", text=sc.FOLDED, twin=twin)}, when=None)
    sc.report(sync, tmp_path, status=(3,))
    sf.hand_commit(store, {f"issues/{sc.FOLD}.md": sc.issue("Fold accents", text=sc.FOLDED)}, when=None)

    failed = subprocess.run([sys.executable, "-c", FAILING, "gh", "sync", "run", "-j", "-y", sc.NAME], cwd=tmp_path, env=environment({**sync.stand_in.env()}), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)
    held = (pairs(), failures(), drops())
    dropping = sc.report(sync, tmp_path, status=(0, 3))

    assert (failed.returncode, "RuntimeError: the failures stay" in failed.stderr) == (1, True), (failed.returncode, failed.stdout, failed.stderr)
    assert held == ([(sc.FOLD, twin)], [(sc.FOLD, "comments")], [])
    assert dropping["dropped"] == [{"local": sc.FOLD, "github": twin, "why": "unpaired"}]
    assert (pairs(), failures(), drops()) == ([], [], [(sc.FOLD, twin, "done")])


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
    issue, its twin, the address of the comment and the id of the message: in `edited` with -j, a list of its own,
    and in a line of the text, with which the sync run does not say that it had nothing to write. A sync run that
    takes none holds none, and `edits`, the pairs found, holds no edit of a comment."""
    _, twin = sc.paired(sync, isolated, tmp_path)
    number = sync.github.comment(twin, "Seen on the board.", by="mallard")
    arrived = sc.report(sync, tmp_path)
    (first,) = sc.mirrored().messages
    sync.github.edit_comment(number, "Seen on the board, and on the wall.")

    found = sc.report(sync, tmp_path)
    sync.github.edit_comment(number, "Seen on the wall.")
    printed = sc.run(sync, tmp_path, "-y")
    nothing = sc.run(sync, tmp_path, "-y")

    assert (arrived["edited"], [one["message"] for one in arrived["received"]]) == ([], [first.id])
    assert (found["edited"], found["edits"]) == ([{"local": sc.FOLD, "github": twin, "comment": first.comment, "message": first.id}], [])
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

    assert found["edited"] == [{"local": sc.FOLD, "github": twin, "comment": first.comment, "message": first.id}]
    assert (sc.written_by_run(found["run"]), found["failures"], found["status"]) == ([("edit-message", "done")], [], 0)


def test_a_report_holds_the_pairs_found_and_the_edits_taken_each_in_a_list_of_its_own(sync, isolated, tmp_path):
    """Rule 832: `edits` holds the pairs that the sync run found in a twin field and had not seen, each with its
    local issue and its twin alone, and `edited` the edits of comments that it took, each with the address of its
    comment and the id of its message too: neither list holds what the other does. The text has a line `pair
    found` for the first and `edit taken` for the second. Here everything that the GitHub sync keeps is removed
    between two sync runs, so the second finds the pair anew and, since it reads the comments of the twin as never
    read, takes the edit."""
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
    assert (found["edits"], found["edited"]) == ([{"local": sc.FOLD, "github": twin}], [{"local": sc.FOLD, "github": twin, "comment": first.comment, "message": first.id}])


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


# ==== rule 834: one form of a time

GIVEN, KEPT = "2026-12-01T09:00:00Z", "2026-12-01T09:00:00+00:00"
ELSEWHERE, KEPT_ELSEWHERE = "2026-12-02T11:30:00+01:00", "2026-12-02T10:30:00+00:00"


def test_what_the_store_brings_in_carries_its_time_in_the_form_of_every_message(coduck, server, isolated, tmp_path):
    """Rule 834: a comment that arrives is written with its time in the form that every other message has, the one
    of common.now, with the offset +00:00, whatever form GitHub gave it in, here with Z and with another offset:
    the message, the opening of the thread it starts and the mark of that thread. The moment does not change. So the
    listing prints one form: for the message, for the mark, and for the message that an edit names."""
    where = sc.seeded(isolated)
    store = sc.coduck_store()

    made = store.receive(sc.ISSUE, sc.comment(sc.TWIN, 41, "It floods here too.", created=GIVEN))
    other = store.receive(sc.ISSUE, sc.comment(sc.TWIN, 42, "And on the east bank.", author="teal", created=ELSEWHERE))
    store.edited(sc.ISSUE, made, "It floods here too, every spring.")
    listing = coduck(tmp_path, "issue", "comments", sc.ISSUE)

    (events,) = sc.threads_of(where).values()
    found = store.thread(sc.ISSUE)
    assert found is not None
    (edit,) = (event for event in server.comments("issues", sc.ISSUE)["threads"][0]["events"] if event["type"] == "edit")
    assert [(event["type"], event["author"], event["at"]) for event in events[:4]] == [("open", "mallard", KEPT), ("mirror", "mallard", KEPT), ("message", "mallard", KEPT), ("message", "teal", KEPT_ELSEWHERE)]
    assert [(one.id, one.at) for one in found.messages] == [(made, KEPT), (other, KEPT_ELSEWHERE)]
    assert (common.seconds(KEPT), common.seconds(KEPT_ELSEWHERE), common.now()[-6:]) == (common.seconds(GIVEN), common.seconds(ELSEWHERE), KEPT[-6:])
    assert edit["of"] == {"author": "mallard", "at": KEPT}
    assert [line.strip() for line in listing.out.splitlines() if "mallard" in line and " at " in line] == [f"mallard marked it as mirrored at {KEPT}", f"mallard at {KEPT}:", f"gh-sync edited the message of mallard at {KEPT} at {edit['at']}, which said:"]
    assert (listing.status, GIVEN in listing.out, ELSEWHERE in listing.out) == (0, False, False)


def test_a_sync_run_writes_the_time_of_a_comment_in_the_form_of_every_message(sync, server, isolated, tmp_path):
    """Rule 834: GitHub gives the time of a comment with Z. The message that a sync run makes of it, and the opening
    and the mark of the thread that it starts, hold that moment in the form of a message written locally."""
    store, twin = sc.paired(sync, isolated, tmp_path)
    sync.github.comment(twin, "Seen on the board as well.", by="mallard")

    sc.report(sync, tmp_path)
    tid = sc.mirrored().id
    server.comment("issues", sc.FOLD, "reply", thread=tid, body="And the ogonek?").expect_ok()

    given = sync.github.state_of(twin)["comments"][0]["created_at"]
    brought, local = sf.comment_threads(store, "issues", sc.FOLD)[tid][:3], sf.comment_threads(store, "issues", sc.FOLD)[tid][3]
    assert (given[-1], local["at"][-6:]) == ("Z", "+00:00")
    assert [(event["type"], event["at"]) for event in brought] == [(kind, common.iso(common.seconds(given))) for kind in ("open", "mirror", "message")]
    assert [event["at"][-6:] for event in brought] == ["+00:00"] * 3


def test_a_message_that_holds_its_time_in_another_form_is_still_read(server, isolated, tmp_path):
    """Rule 834: a state repository may hold a message that was brought in with its time as GitHub gave it, with Z,
    or with another offset. A reader takes each form: the log keeps the time as it was written, and the mirrored
    thread shows its messages in the order of their moments, not of their texts."""
    path = mt.seeded(isolated)

    opened = mt.made(mt.acted(tmp_path, mt.receive(at="2026-03-01T08:30:00Z")))
    mt.made(mt.acted(tmp_path, mt.receive(mt.OTHER_ADDRESS, at="2026-03-01T09:00:00+01:00", body="Ours has a drain.")))
    server.comment("issues", mt.ISSUE, "reply", thread=opened["thread"], body="Since when?").expect_ok()

    (events,) = mt.threads_of(path).values()
    (thread,) = server.comments("issues", mt.ISSUE)["threads"]
    assert [event["at"] for event in mt.messages(events)[:2]] == ["2026-03-01T08:30:00Z", "2026-03-01T09:00:00+01:00"]
    assert [event["body"] for event in thread["events"] if event["type"] == "message"] == ["Ours has a drain.", "It floods here too.", "Since when?"]
    assert thread["mirrored"] is True


# ==== what was measured on GitHub


def test_the_page_on_the_sync_says_what_was_measured_of_the_comments_on_github(coduck, tmp_path):
    """The page on the GitHub sync, as coduck docs sync prints it, says what was seen on GitHub, each measured once:
    that an edit and a deletion of a comment both move the update time of its issue, that the list of changed
    issues shows the issue some seconds later, and that the list of an issue's comments shows a new comment at
    once; it no longer says that this is not checked, and it keeps the wait before a post in doubt is looked up."""
    page = " ".join(coduck(tmp_path, "docs", "sync").out.split())

    assert "is not checked yet" not in page
    for said in (
        "On GitHub an edit of a comment and a deletion of one both moved that time, to the time of the edit or the deletion,",
        "showed the issue 6 to 11 seconds later",
        "The list of an issue's comments showed a new comment at once",
        "Each was seen on GitHub and measured once",
        "waits until the first entry of the step is 15 seconds old",
        "The wait stays",
    ):
        assert said in page, said
