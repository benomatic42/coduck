"""Rules 351, 358, 371, 383, 389, 391 and 392: an entry of main or of a comments ref, built again on the parent its
commit was made on, makes that same commit, whatever kind of change it holds, whoever made it and whichever version
of CoDuck builds it; a change of no maker is logged by the files it wrote. On a replay an attach keeps the name its
write handed out and sees the reviews as the replay built them, and a change that lands as nothing keeps its line of
what it was made over. A text is merged by lines whatever its line ends and its header; a comment stopped between
its entry, its ref and its mark is finished by the next command; a reopen and a resolve replay by their rules."""

import json

import pytest

import entryfixtures as ef
import gitfixtures as g
import logfixtures as lf
import statefixtures as sf
import storedfixtures as st

MAIN = sf.MAIN
TEXT = "One.\nTwo.\nThree."
FILES = sf.PRODUCTS | {
    "projects/1-p.md": sf.project("The board", issues=["1-a"]),
    "issues/1-a.md": sf.issue("A", text=TEXT),
    "issues/2-b.md": sf.issue("B", state="todo"),
}
COMMENTS = sf.comments_ref("issues", "1-a")
ISSUE = {"kind": "issue", "name": "1-a"}
TEXT_MOVED = "issue 1-a has another text since it was opened"


@pytest.fixture
def benches(repo, coduck, isolated, note, tmp_path):
    return lf.bench_maker(repo, coduck, isolated, note, tmp_path)


def made_by_id(store, ref: str) -> dict[str, str]:
    """Each commit of the ref by the action id it names."""
    return {g.version_of(store, sha): sha for sha in g.history(store, ref)}


def built_again(store, refs: list[str]) -> dict[str, tuple[str, str]]:
    """Of each entry of the log, by its id, its one part's commit built again on the parent of the commit it made,
    beside that commit."""
    sf.coduck_module("comments")
    actions = lf.actions()
    commits = {eid: sha for ref in refs for eid, sha in made_by_id(store, ref).items()}
    found = {}
    for entry in lf.entries():
        (part,) = entry["parts"]
        made = commits[entry["id"]]
        parents = g.commit_info(store, made).parents
        found[entry["id"]] = (actions.APPLY[actions.family(part["ref"])](store, entry, part, parents[0] if parents else None), made)
    return found


def test_every_entry_of_main_and_of_a_comments_ref_makes_its_commit_again_on_its_parent(server, coduck, isolated, note, tmp_path):
    store = ef.offline(isolated, FILES)
    (tmp_path / "plan.txt").write_bytes(b"The plan.\n")
    shown = server.get("/api/issues/1-a/comments").expect_ok().json

    coduck.ok(tmp_path, "issue", "set", "2-b", "state", "paused")
    server.put("/api/issues/1-a/text", {"value": TEXT.replace("One.", "One, mine."), "over": TEXT}).expect_ok()
    server.put("/api/issues/1-a/text", {"value": TEXT.replace("Three.", "Three, merged."), "over": TEXT}).expect_ok()
    server.changes([sf.set_change("issue", "1-a", "state", "todo", over="inbox"), sf.set_change("issue", "2-b", "title", "B, renamed", over="B")]).expect_ok()
    coduck.ok(tmp_path, "issue", "new", "-p", "1", "-i", "1-p", "-t", "Check the entries")
    coduck.ok(tmp_path, "issue", "attach", "1-a", "plan.txt")
    sf.coduck_module("state").write(sf.coduck_module("common").Writer("hand-made", "agent"), lambda snapshot: sf.coduck_module("state").Made("add issues/notes.md", {"issues/notes.md": b"Notes.\n"}))
    tid = server.new_comment("issues", "1-a", "On the first line.", lines=(1, 1), blob=shown["blob"])
    coduck.ok(tmp_path, "issue", "reply", "1-a", tid, note("Changed since."))
    server.comment("issues", "1-a", "resolve", thread=tid).expect_ok()
    logged = lf.entries()
    again = built_again(store, [MAIN, COMMENTS])

    assert [entry["kind"] for entry in logged] == ["set", "set", "set", "set", "create", "attach", "add", "comment", "reply", "resolve"]
    assert [data["maker"] for data in logged[6]["parts"][0]["inputs"]["changes"]] == ["files"]
    assert sf.file_at(store, "issues/1-a.md") == sf.issue("A", state="todo", text=TEXT.replace("One.", "One, mine.").replace("Three.", "Three, merged."))
    assert {eid: built == made for eid, (built, made) in again.items()} == {entry["id"]: True for entry in logged}


def brought(tmp_path, name: str, action: dict, by: str = "pond-sync", role: str = "agent", through: str | None = None) -> dict:
    """What an action that no command and no route makes answered: a comment that arrives, or an edit of a message."""
    done = sf.comments_act(tmp_path, "issue", name, action, by, role, through)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_every_entry_of_a_mark_a_comment_that_arrives_and_an_edit_makes_its_commit_again_on_its_parent(server, isolated, tmp_path):
    twins = {"issues/1-a.md": sf.issue("A", text=TEXT, twin="owner/pond#7"), "issues/2-b.md": sf.issue("B", state="todo", twin="owner/pond#8")}
    store = ef.offline(isolated, FILES | twins)
    other = sf.comments_ref("issues", "2-b")
    arrives = {"kind": "receive", "author": "octocat", "at": "2026-03-01T08:30:00Z"}

    tid = server.new_comment("issues", "1-a", "Marked through the route.")
    server.comment("issues", "1-a", "mirror", thread=tid).expect_ok()
    brought(tmp_path, "1-a", arrives | {"body": "Into the mirrored thread.", "comment": "https://example.test/c/41"})
    opened = brought(tmp_path, "2-b", arrives | {"body": "Opens the mirrored thread.", "comment": "https://example.test/c/42"})["thread"]
    brought(tmp_path, "2-b", arrives | {"body": "Into the thread it names.", "comment": "https://example.test/c/43", "thread": opened})
    (first, *_) = [event["id"] for event in sf.comment_threads(store, "issues", "1-a")[tid] if event["type"] == "message"]
    brought(tmp_path, "1-a", {"kind": "edit", "thread": tid, "message": first, "body": "Marked, and posted.", "comment": "https://example.test/c/44"}, "Eva", "reviewer", "fork-session")
    logged = lf.entries()
    again = built_again(store, [COMMENTS, other])
    threads = sf.comment_threads(store, "issues", "1-a") | sf.comment_threads(store, "issues", "2-b")

    assert [entry["kind"] for entry in logged] == ["comment", "mirror", "receive", "receive", "receive", "edit"]
    assert {eid: built == made for eid, (built, made) in again.items()} == {entry["id"]: True for entry in logged}
    # A comment that arrives bears its own name and time whatever its entry's, and an edit no session it came through.
    assert [(event["type"], event["author"], event["at"]) for event in threads[opened]] == [(kind, "octocat", "2026-03-01T08:30:00Z") for kind in ("open", "mirror", "message", "message")]
    assert sf.untimed(threads[tid][-1:]) == [{"type": "edit", "author": "Eva", "role": "reviewer", "message": first, "body": "Marked, and posted.", "comment": "https://example.test/c/44"}]
    assert st.without_action_trailer(st.parts_of(g.commit_info(store, COMMENTS).message)[2])[:2] == ["Role: reviewer", "Through: fork-session"]


def test_a_rebuilt_commit_names_the_version_of_coduck_that_made_its_entry(server, coduck, isolated, note, tmp_path, monkeypatch):
    store = ef.offline(isolated, FILES)

    coduck.ok(tmp_path, "issue", "set", "2-b", "state", "paused")
    coduck.ok(tmp_path, "issue", "comment", "1-a", note("Made by this version."))
    versions = {entry["coduck"] for entry in lf.entries()}
    # Rule 380: an entry held across an upgrade is built again by another version than the one that made it.
    monkeypatch.setattr(sf.coduck_module("common"), "package_version", lambda: "0.0.1-another")
    again = built_again(store, [MAIN, COMMENTS])

    assert len(again) == 2 and versions != {"0.0.1-another"}
    assert [built == made for built, made in again.values()] == [True, True]


@pytest.mark.parametrize("theirs", ["the same bytes under another name and other bytes under its name", "the same bytes under another name alone"])
def test_an_attach_replayed_keeps_the_name_its_write_handed_out(coduck, isolated, tmp_path, theirs):
    store = ef.offline(isolated, FILES)
    first = sf.head(store)
    (tmp_path / "notes.txt").write_bytes(b"Mine.\n")
    there = {"assets/issues/1-a/copy.txt": "Mine.\n"} | ({"assets/issues/1-a/notes.txt": "Theirs.\n"} if "other bytes" in theirs else {})

    handed = coduck.ok(tmp_path, "issue", "attach", "1-a", "notes.txt").out
    mine = g.version_of(store, MAIN)
    came = ef.came_in_on_main(store, first, there)
    ef.replayed(tmp_path, MAIN)

    assert handed == "[notes.txt](/assets/issues/1-a/notes.txt)\n"
    if "other bytes" in theirs:
        # Rule 391: the name a link was handed out for holds other bytes, so the attach is held, not taken as done.
        assert (sf.main(store), ef.held()) == (came, [(mine, "attach", ISSUE, ["issue 1-a holds another file named notes.txt already"])])
    else:
        assert (g.commit_info(store, MAIN).parents, g.version_of(store, MAIN), ef.held()) == ([came], mine, [])
        assert {name: sf.file_at(store, f"assets/issues/1-a/{name}") for name in ("copy.txt", "notes.txt")} == {"copy.txt": "Mine.\n", "notes.txt": "Mine.\n"}


def test_an_attach_to_a_review_the_replay_holds_back_is_held_back_with_it(benches, tmp_path):
    issue = "20-hold-the-open"
    bench = benches(extra={f"issues/{issue}.md": sf.issue("Hold the open", state="todo")})
    (tmp_path / "plan.txt").write_bytes(b"The plan.\n")
    name = bench.open("-c", issue)
    bench.ok("review", "attach", "-r", name, str(tmp_path / "plan.txt"))
    attached = g.version_of(bench.store, MAIN)
    theirs = lf.main_commit(bench.store, g.commit_of(bench.store, lf.copy_of(MAIN)), {f"issues/{issue}.md": None})
    lf.fetched(bench.store, MAIN, theirs)

    ran = lf.replay(tmp_path, [MAIN])
    held = {item["id"]: item for item in lf.actions().held_items()}

    assert (ran.status, ran.err) == (0, "")
    # Rule 389: the open is held, so its review is not there as the replay built the refs, and the attach to it waits.
    assert sf.main(bench.store) == theirs
    assert held[attached]["reasons"] == [f"there is no review {name}"]
    assert len(held) == 2


def test_a_change_that_lands_as_nothing_on_a_replay_keeps_its_line_of_what_it_was_made_over(server, isolated, tmp_path):
    store = ef.offline(isolated, FILES)
    first = sf.head(store)

    mine = server.changes([sf.set_change("issue", "1-a", "title", "A, mine", over="A"), sf.set_change("issue", "2-b", "state", "paused", over="todo")]).expect_ok().json["version"]
    (logged,) = lf.entries()
    made = st.parts_of(g.commit_info(store, MAIN).message)[1]
    came = ef.came_in_on_main(store, first, {"issues/1-a.md": sf.issue("A, mine", text=TEXT)})
    ef.replayed(tmp_path, MAIN)

    assert (g.commit_info(store, MAIN).parents, g.version_of(store, MAIN), ef.held()) == ([came], mine, [])
    assert sf.file_at(store, "issues/2-b.md") == sf.issue("B", state="paused")
    # Rule 351: the line names what the entry was made over, the change that now writes nothing among it.
    assert made == logged["parts"][0]["over"] == {"changes": [{"title": "A"}, {"state": "todo"}]}
    assert st.parts_of(g.commit_info(store, MAIN).message)[1] == made


CRLF = "One.\r\nTwo.\r\nThree.\r\n"
TEXTS = {
    "line ends of a carriage return and a line feed": (sf.issue("A", owner="someone").replace("# A\n", "# A\n\n" + CRLF), CRLF.strip("\n")),
    "no line end after the last line": (sf.issue("A", owner="someone") + "\nOne.\nTwo.\nThree.", TEXT),
}


@pytest.mark.parametrize("case", TEXTS)
def test_a_text_merged_by_lines_keeps_its_line_ends_and_its_header(server, isolated, case):
    raw, shown = TEXTS[case]
    store = ef.offline(isolated, FILES | {"issues/1-a.md": raw})
    head = raw.partition("# A")[0]

    read = server.get("/api/issues/1-a").expect_ok().json["issue"]["text"]
    theirs = shown.replace("Three.", "Three, theirs.")
    sf.hand_commit(store, {"issues/1-a.md": head + "# A\n\n" + theirs + "\n"})
    clean = server.put("/api/issues/1-a/text", {"value": read.replace("One.", "One, mine."), "over": read})
    after_the_clean = sf.file_at(store, "issues/1-a.md")
    clashing = server.put("/api/issues/1-a/text", {"value": read.replace("Three.", "Three, mine."), "over": read})

    assert read == shown
    assert (clean.status, clean.json["value"]) == (200, theirs.replace("One.", "One, mine."))
    assert after_the_clean == head + "# A\n\n" + theirs.replace("One.", "One, mine.") + "\n"
    assert (clashing.status, clashing.json["error"], clashing.json["value"]) == (409, TEXT_MOVED, theirs.replace("One.", "One, mine."))
    # git writes its markers with the line ends of the texts it merges.
    assert ("\r\n" in clashing.json["conflict"]) == ("\r" in shown)
    assert sorted(ef.sides(clashing.json["conflict"].replace("\r\n", "\n")).values()) == [["Three, mine."], ["Three, theirs."]]
    assert sf.file_at(store, "issues/1-a.md") == after_the_clean


@pytest.mark.parametrize("mode", ["before", "after"])
def test_a_comment_stopped_between_its_entry_its_ref_and_its_mark_is_finished_by_the_next_command(coduck, isolated, note, tmp_path, mode):
    sf.seed(isolated, FILES, remote=False)
    store = sf.state_path(isolated)
    stopper = lf.Stopper(tmp_path, lf.log_file())
    stopper.arm(mode)

    stopped = coduck(tmp_path, "issue", "comment", "1-a", note("Stopped on its way."), env=stopper.env)
    in_the_log = lf.entries()
    moved = sf.comment_tip(store, "issues", "1-a")
    listed = coduck(tmp_path, "issue", "comments", "1-a")
    threads = sf.comment_threads(store, "issues", "1-a")

    assert stopped.status == -9
    (entry,) = in_the_log
    assert moved is (None if mode == "before" else moved) and (mode == "before") == (moved is None)
    assert listed.status == 0, listed.err
    assert [[event["body"] for event in events if event["type"] == "message"] for events in threads.values()] == [["Stopped on its way."]]
    assert g.version_of(store, COMMENTS) == entry["id"]
    assert (lf.records()[-1].kind, lf.pending_ids(COMMENTS), lf.held_ids()) == ("applied", [], [])
    if mode == "after":
        assert sf.comment_tip(store, "issues", "1-a") == moved


def test_a_reopen_replays_on_a_ref_another_instance_moved(coduck, isolated, note, tmp_path):
    store = ef.offline(isolated, FILES)
    tid = coduck.ok(tmp_path, "issue", "comment", "1-a", note("Resolved and opened again.")).out.split(" ")[1]
    coduck.ok(tmp_path, "issue", "resolve", "1-a", tid)
    other = ef.other_instance(store, tmp_path)

    coduck.ok(tmp_path, "-n", ef.OTHER, "issue", "comment", "1-a", note("Another thread there."), env=other.env)
    coduck.ok(tmp_path, "issue", "reopen", "1-a", tid)
    reopened = g.version_of(store, COMMENTS)
    came = ef.came_in(store, other, COMMENTS)
    ef.replayed(tmp_path, COMMENTS)

    assert (g.commit_info(store, COMMENTS).parents, g.version_of(store, COMMENTS), ef.held()) == ([came], reopened, [])
    assert [event["type"] for event in sf.comment_threads(store, "issues", "1-a")[tid]] == ["open", "message", "resolve", "reopen"]
    assert json.loads(sf.comment_files(store, "issues", "1-a")["comments.json"])["format"] == 3


def test_a_resolve_that_changes_nothing_on_a_replay_keeps_its_version(coduck, isolated, note, tmp_path):
    store = ef.offline(isolated, FILES)
    tid = coduck.ok(tmp_path, "issue", "comment", "1-a", note("Resolved on both sides.")).out.split(" ")[1]
    other = ef.other_instance(store, tmp_path)

    coduck.ok(tmp_path, "-n", ef.OTHER, "issue", "resolve", "1-a", tid, env=other.env)
    coduck.ok(tmp_path, "issue", "resolve", "1-a", tid)
    resolved = g.version_of(store, COMMENTS)
    came = ef.came_in(store, other, COMMENTS)
    ef.replayed(tmp_path, COMMENTS)

    # Rule 389: the resolve is nothing on what came in, and still makes its commit, so that its version names one.
    assert (g.commit_info(store, COMMENTS).parents, g.version_of(store, COMMENTS), ef.held()) == ([came], resolved, [])
    assert g.commit_info(store, COMMENTS).tree == g.commit_info(store, came).tree
    assert [event["type"] for event in sf.comment_threads(store, "issues", "1-a")[tid]] == ["open", "message", "resolve"]
