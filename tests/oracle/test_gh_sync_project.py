"""Rules 765 to 777: the project sync of the GitHub sync, a sync config rooted in a project. It pairs the issues on the
board of one project in CoDuck, or the files of one pattern with a folder archive, with the issues in one GitHub
Project, whatever their repository, and keeps the sync attribute projects equal for that one project: an issue stands
on the board exactly when its twin is an item of the GitHub Project, and a file is under its pattern and not in the
archive exactly when its twin is an item. Taking a twin out archives its item and deletes nothing, and a file moves
only into the archive and back to the path it had.

The first tests hold `syncplan` to the plan of the membership, with Worlds made by hand and no repository, database
or GitHub; the next hold the two local issue stores to the one write of it, `put`."""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import pytest

import entryfixtures as ef
import statefixtures as sf
import syncpaircases as pc
from coduck import common, syncplan, syncstores, syncvalues
from coduck.syncvalues import Base
from syncpaircases import (
    ELSEWHERE,
    FOLDER,
    PRODUCT,
    REPO,
    A,
    B,
    C,
    D,
    G,
    H,
    J,
    items,
    shown,
    step,
)

# The project in CoDuck and the GitHub Project that the project syncs of these tests are rooted in, and another of each.
BOARD, OTHER_BOARD = "12-parser-rewrite", "13-other"
GITHUB_PROJECT, OTHER_GITHUB_PROJECT = "orgs/acme/projects/7", "users/ada/projects/1"
X, Y = f"{ELSEWHERE}#3", f"{ELSEWHERE}#4"
# The sync attributes a project sync of these tests syncs.
FIELDS = pc.FIELDS | {"projects"}
ARCHIVE = f"{FOLDER}/archive"
IN, OUT = (True, True), (False, False)


def project_sync(**changes) -> syncplan.Config:
    """A project sync of the project BOARD in CoDuck with the GitHub Project GITHUB_PROJECT, which creates twins in
    REPO and whose new local issues get the product of the project, PRODUCT."""
    return pc.config("coduck", **({"root": "project", "project": BOARD, "create_product": PRODUCT, "repo": None, "github_project": GITHUB_PROJECT, "fields": FIELDS} | changes))


def files_sync(**changes) -> syncplan.Config:
    """A project sync of the files under the pattern of the folder, with the folder archive under it."""
    return pc.config("files", **({"root": "project", "glob": pc.GLOB, "create_path": pc.CREATE_PATH, "archive": ARCHIVE, "repo": None, "github_project": GITHUB_PROJECT, "fields": FIELDS} | changes))


def on_board(key: str, twin: str | None = None, **values) -> syncplan.Local:
    return pc.local(key, twin, boards=(BOARD,), **values)


def item(address: str, **values) -> syncplan.Remote:
    """An issue on GitHub that is an item of the GitHub Project."""
    return pc.remote(address, projects=(GITHUB_PROJECT,), **values)


def pair(local: syncplan.Local, twin: syncplan.Remote, projects: tuple[bool, bool] | None, archived_from: str | None = None) -> syncplan.Cached:
    """The pair of a local issue and its twin as the pairs cache holds it once the two were merged as they are, with
    the two halves of the sync base of projects given, or none of it."""
    held = pc.based(local, twin)
    return replace(held, base=dict(held.base) | ({} if projects is None else {"projects": Base(*projects)}), archived_from=archived_from)


def planned(config, locals, remotes=(), pairs=(), **changes) -> syncplan.Plan:
    return syncplan.plan(pc.world(config, locals, remotes, pairs, **changes))


def bases(plan: syncplan.Plan) -> dict[str, Base | None]:
    """The sync base of projects that each step of the membership leaves, by its local issue."""
    return {str(one.local): one.base for one in plan.steps if one.step in ("put-in", "take-out", "move")}


def moves(plan: syncplan.Plan) -> dict[str, tuple[str, Base | None]]:
    """What the membership of a plan makes of each pair that it merges: its outcome and the sync base it leaves."""
    return {key: (one.outcome, one.base) for key, one in syncplan.membership(plan.world, plan.reading, plan.sets).items()}


# ==== the plan of the membership


def test_an_issue_stands_on_the_board_exactly_when_its_twin_is_an_item():
    """Rule 765: what one side changed since the two were last equal reaches the other. An issue taken off the board
    has its twin taken out of the GitHub Project, and one put back has it put back; a twin taken out takes the issue
    off the board, and one put back puts it back. Each step names the project it changes and leaves both sides
    equal as its sync base. A pair whose two issues are both in, as before, has no step."""
    taken_off, put_back, twin_out, twin_back, both_in = pc.local(A, G), on_board(B, H), on_board(C, J), pc.local(D, X), on_board("16-stay", Y)
    remotes = [item(G), pc.remote(H), pc.remote(J), item(X), item(Y)]
    pairs = [pair(taken_off, remotes[0], IN), pair(put_back, remotes[1], OUT), pair(twin_out, remotes[2], IN), pair(twin_back, remotes[3], OUT), pair(both_in, remotes[4], IN)]

    plan = planned(project_sync(), [taken_off, put_back, twin_out, twin_back, both_in], remotes, pairs)

    assert shown(plan.steps) == [
        step("take-out", A, G, "projects", True, False, GITHUB_PROJECT),
        step("put-in", B, H, "projects", False, True, GITHUB_PROJECT),
        step("take-out", C, J, "projects", True, False, BOARD),
        step("put-in", D, X, "projects", False, True, BOARD),
    ]
    assert bases(plan) == {A: Base(False, False), B: Base(True, True), C: Base(False, False), D: Base(True, True)}
    assert items(plan) == []


def test_no_other_project_of_either_issue_counts_or_changes():
    """Rule 765: only the board of the project of the sync config and the items of its GitHub Project count. An
    issue that stands on another board alone is not in the project, and neither is a twin that is an item of another
    GitHub Project alone; and no step names another project than the two of the sync config."""
    elsewhere = pc.local(A, G, boards=(OTHER_BOARD,))
    here_too = pc.local(B, H, boards=(BOARD, OTHER_BOARD))
    remotes = [pc.remote(G, projects=(GITHUB_PROJECT, OTHER_GITHUB_PROJECT)), pc.remote(H, projects=(OTHER_GITHUB_PROJECT,))]
    pairs = [pair(elsewhere, remotes[0], IN), pair(here_too, remotes[1], IN)]

    plan = planned(project_sync(), [elsewhere, here_too], remotes, pairs)

    assert shown(plan.steps) == [step("take-out", A, G, "projects", True, False, GITHUB_PROJECT), step("take-out", B, H, "projects", True, False, BOARD)]


def test_the_steps_of_the_membership_come_after_the_writes_of_every_pair():
    """Rules 668 and 765: a plan takes the steps of the project after the writes of every pair, pair by pair in the
    order of the local keys."""
    first, second = on_board(A, G, title="Changed here"), pc.local(B, H, title="Changed here too")
    remotes = [pc.remote(G), item(H)]
    pairs = [replace(pair(first, remotes[0], OUT), base={"title": Base(f"Title of {G}", f"Title of {G}"), "projects": Base(False, False)}), replace(pair(second, remotes[1], IN), base={"title": Base(f"Title of {H}", f"Title of {H}"), "projects": Base(True, True)})]

    plan = planned(project_sync(fields=frozenset({"title", "projects"})), [first, second], remotes, pairs)

    assert shown(plan.steps) == [
        step("write-github", A, G, "title", f"Title of {G}", "Changed here"),
        step("write-github", B, H, "title", f"Title of {H}", "Changed here too"),
        step("put-in", A, G, "projects", False, True, GITHUB_PROJECT),
        step("take-out", B, H, "projects", True, False, GITHUB_PROJECT),
    ]


def test_a_file_moves_only_into_the_archive_and_back_to_the_path_it_had():
    """Rules 766 and 767: for files, a twin taken out of the GitHub Project moves its file into the archive, under
    its own name, and a twin put back moves the file back to the path the pairs cache holds for it. A file that was
    moved to the archive by hand has its twin taken out, and one moved back by hand has it put back. Where the
    pairs cache holds no path for a file in the archive, the file goes to the path the sync config creates files
    at."""
    here, away, by_hand, back_by_hand, unknown = f"{FOLDER}/height.md", f"{ARCHIVE}/record.md", f"{ARCHIVE}/list.md", f"{FOLDER}/rows.md", f"{ARCHIVE}/lost.md"
    locals = [pc.local(here, G), pc.local(away, H), pc.local(by_hand, J), pc.local(back_by_hand, X), pc.local(unknown, Y)]
    remotes = [pc.remote(G), item(H), item(J), pc.remote(X), item(Y)]
    pairs = [
        pair(locals[0], remotes[0], IN),
        pair(locals[1], remotes[1], OUT, archived_from=f"{FOLDER}/deep/record.md"),
        pair(locals[2], remotes[2], IN, archived_from=f"{FOLDER}/list.md"),
        pair(locals[3], remotes[3], OUT),
        pair(locals[4], remotes[4], OUT),
    ]

    plan = planned(files_sync(), locals, remotes, pairs)

    assert shown(plan.steps) == [
        step("take-out", by_hand, J, "projects", True, False, GITHUB_PROJECT),
        step("move", unknown, Y, "projects", False, True, pc.CREATE_PATH),
        step("move", away, H, "projects", False, True, f"{FOLDER}/deep/record.md"),
        step("move", here, G, "projects", True, False, f"{ARCHIVE}/height.md"),
        step("put-in", back_by_hand, X, "projects", False, True, GITHUB_PROJECT),
    ]
    assert set(bases(plan).values()) == {Base(True, True), Base(False, False)}


def test_a_file_in_the_archive_is_in_no_sync_set():
    """Rule 767: a file in the archive is not in the sync set, whatever the pattern says, so it gets no twin; and
    one whose twin is no item either is left alone, with the pair in no set."""
    config = files_sync(glob=f"{FOLDER}/*/*.md", create_path=f"{FOLDER}/open/{{number}}-{{slug}}.md")
    new, kept = f"{ARCHIVE}/new.md", f"{ARCHIVE}/kept.md"
    locals = [pc.local(new), pc.local(kept, G)]
    remotes = [pc.remote(G)]

    plan = planned(config, locals, remotes, [pair(locals[1], remotes[0], OUT)])

    assert (set(plan.sets.local), dict(plan.sets.paired), plan.sets.missing_remote, plan.steps) == (set(), {}, (), ())


def test_a_product_sync_plans_no_step_of_a_project():
    """Rule 768: a product sync writes no projects: it plans no step that puts an issue into a project or takes it
    out, whatever boards and GitHub Projects its issues are in and whatever its fields name."""
    locals = [on_board(A, G), pc.local(B, H)]
    remotes = [pc.remote(G), item(H)]
    pairs = [pair(locals[0], remotes[0], OUT), pair(locals[1], remotes[1], OUT)]
    world = pc.world(pc.coduck_config(fields=FIELDS), locals, remotes, pairs)
    plan = syncplan.plan(world)

    assert plan.steps == ()
    assert syncplan.membership_steps(world, plan.reading, plan.sets) == ((), [])
    assert syncplan.membership(world, plan.reading, plan.sets) == {}


def test_a_project_sync_that_leaves_projects_out_still_pairs_and_carries_no_taking_out():
    """Rule 769: a project sync whose fields leave projects out still has the board and the items of the GitHub
    Project as its sync sets, so an issue of either without a counterpart gets one, where the sync config creates;
    it plans no step for an issue that was taken out of one of the two."""
    taken_off, twin_out = pc.local(A, G), on_board(B, H)
    locals = [taken_off, twin_out, on_board(C)]
    remotes = [item(G), pc.remote(H), item(J)]
    pairs = [pair(taken_off, remotes[0], IN), pair(twin_out, remotes[1], IN)]

    plan = planned(project_sync(fields=pc.FIELDS), locals, remotes, pairs)

    assert (dict(plan.sets.paired), plan.sets.missing_remote, plan.sets.missing_local) == ({A: G, B: H}, (C,), (J,))
    assert shown(plan.steps) == [step("create-github", C, where=REPO), step("create-local", github=J, where=PRODUCT)]
    assert moves(plan) == {}


@pytest.mark.parametrize("local_in", [True, False], ids=["the local issue is in", "the twin is in"])
def test_a_pair_that_first_comes_into_paired_with_one_issue_out_is_put_in_on_both_sides(local_in):
    """Rule 770: a pair that the project sync merges for the first time, so that its sync base holds nothing of
    projects, with one of its two issues in the project and the other out, is put in on the side that is out: no
    sync base says which side changed, and an issue is put into a project on purpose."""
    local = on_board(A, G) if local_in else pc.local(A, G)
    remote = pc.remote(G) if local_in else item(G)

    plan = planned(project_sync(), [local], [remote], [pair(local, remote, None)])

    assert shown(plan.steps) == [step("put-in", A, G, "projects", False, True, GITHUB_PROJECT if local_in else BOARD)]
    assert bases(plan) == {A: Base(True, True)}


def test_a_file_in_the_archive_whose_twin_is_an_item_is_put_in_the_first_time():
    """Rule 770, for files: a pair seen for the first time whose file lies in the archive while its twin is an item
    has its file moved out, to the path the sync config creates files at."""
    local, remote = pc.local(f"{ARCHIVE}/height.md", G), item(G)

    plan = planned(files_sync(), [local], [remote])

    assert shown(plan.steps) == [step("found", f"{ARCHIVE}/height.md", G), step("move", f"{ARCHIVE}/height.md", G, "projects", False, True, pc.CREATE_PATH)]


def test_the_sync_base_of_projects_moves_without_a_step_where_both_sides_agree():
    """Rules 765 and 770: where both issues of a pair are in the project and the sync base says nothing of it, or
    says that both were out, the sync base takes both as in, with no step. And where both left the project since the
    two were last equal, so that the pair is in no sync set any more, its sync base takes both as out, so that an
    issue put back later is put back on the other side and not taken out again."""
    new, back, gone, still_out = on_board(A, G), on_board(B, H), pc.local(C, J), pc.local(D, X)
    remotes = [item(G), item(H), pc.remote(J)]
    pairs = [pair(new, remotes[0], None), pair(back, remotes[1], OUT), pair(gone, remotes[2], IN), pc.cached(D, X, projects=OUT)]

    plan = planned(project_sync(), [new, back, gone, still_out], remotes[:2], pairs)

    assert plan.steps == ()
    assert dict(plan.sets.paired) == {A: G, B: H}
    assert moves(plan) == {A: ("equal", Base(True, True)), B: ("both", Base(True, True)), C: ("both", Base(False, False))}


def test_a_membership_that_failed_for_good_is_left_out_until_it_is_tried_again():
    """Rule 765 with 747: a pair whose step of the project failed for good gets no such step again while the failure
    stays, and the failure is an open item of the plan."""
    local, remote = pc.local(A, G), item(G)

    plan = planned(project_sync(), [local], [remote], [pair(local, remote, IN)], failed={(A, "projects"): "GitHub answered 403: you may not change this project"})

    assert plan.steps == ()
    assert items(plan) == [("failure", A, G, "projects")]


# ==== the board of a project in CoDuck

FILES = sf.PRODUCTS | {
    "issues/1-a.md": sf.issue("A", state="todo", twin="acme/work#3"),
    "issues/2-b.md": sf.issue("B", state="todo", twin="acme/work#4"),
    "issues/3-c.md": sf.issue("C", state="todo"),
    "projects/1-board.md": sf.project("Board", issues=["1-a", "9-gone"]),
    "projects/2-other.md": sf.project("Other", issues=["1-a", "2-b"]),
}
CODUCK = project_sync(project="1-board", create_product="1-coduck")


def coduck_store() -> syncstores.CoduckStore:
    return syncstores.CoduckStore("default", CODUCK)


def test_an_issue_is_put_onto_the_board_of_the_project_and_taken_off_it(isolated):
    """Rules 765 and 711: the store of CoDuck puts an issue onto the board of the project of the sync config, at
    its end, and takes it off, each by one commit that the maker of project add or project remove makes, written
    by gh-sync on the agent's side. It answers whether the issue stands on the board after. No other project
    changes, the issue itself does not either, and a name on the board that leads nowhere stays."""
    where = ef.offline(isolated, FILES)
    first = sf.head(where)
    store = coduck_store()

    answers = [store.put("2-b", True), store.put("1-a", False), store.put("3-c", True)]
    made = ef.after(where, sf.MAIN, first)

    assert answers == [True, False, True]
    assert [ef.subject(where, sha) for sha in made] == ["add 2-b to issues of project 1-board", "remove 1-a from issues of project 1-board", "add 3-c to issues of project 1-board"]
    assert sf.file_at(where, "projects/1-board.md") == sf.project("Board", issues=["9-gone", "2-b", "3-c"])
    assert sf.file_at(where, "projects/2-other.md") == FILES["projects/2-other.md"]
    assert [sf.file_at(where, f"issues/{name}.md") for name in ("1-a", "2-b", "3-c")] == [FILES[f"issues/{name}.md"] for name in ("1-a", "2-b", "3-c")]
    assert {local.key: local.boards for local in store.read()} == {"1-a": frozenset({"2-other"}), "2-b": frozenset({"1-board", "2-other"}), "3-c": frozenset({"1-board"})}


def test_a_board_that_is_as_asked_already_is_not_written(isolated):
    """Rule 776: an issue that stands on the board already is not put there again, and one that is not there is not
    taken off: the store writes nothing and answers how the board is."""
    where = ef.offline(isolated, FILES)
    first = sf.head(where)
    store = coduck_store()

    assert (store.put("1-a", True), store.put("2-b", False)) == (True, False)
    assert sf.head(where) == first


def test_a_new_issue_of_a_project_sync_goes_onto_the_board_in_the_commit_that_makes_it(isolated):
    """Rules 765 and 774: a local issue that a project sync creates gets the product given and goes onto the board
    of the project, at its end, in the same commit; one that a product sync creates goes onto no board."""
    where = ef.offline(isolated, FILES)
    first = sf.head(where)

    made = coduck_store().create({"title": "From GitHub", "text": "", "state": "todo"}, "acme/work#9", "1-coduck")
    plain = syncstores.CoduckStore("default", pc.coduck_config(product="1-coduck", create_product="1-coduck")).create({"title": "Plain", "text": "", "state": "todo"}, "acme/work#10", "1-coduck")

    assert [ef.subject(where, sha) for sha in ef.after(where, sf.MAIN, first)] == [f"create issue {made} in project 1-board", f"create issue {plain}"]
    assert sf.file_at(where, "projects/1-board.md") == sf.project("Board", issues=["1-a", "9-gone", made])
    assert sf.file_at(where, f"issues/{made}.md") == sf.issue("From GitHub", state="todo", twin="acme/work#9")


def test_the_board_of_a_project_that_is_gone_is_refused(isolated):
    """A project sync whose project is not there any more changes no board: the write is refused in CoDuck's words."""
    ef.offline(isolated, FILES)
    store = syncstores.CoduckStore("default", project_sync(project="7-nowhere"))

    with pytest.raises(common.Refused, match="7-nowhere"):
        store.put("3-c", True)


# ==== the archive of a project sync of files


def issue_file(*fields: str, body: str = "# A title\n\nThe text.\n") -> str:
    line = "-" * 3
    return "".join(f"{one}\n" for one in (line, *fields, line)) + body


def files_store(folder: Path, archive: Path) -> syncstores.FilesStore:
    return syncstores.FilesStore(files_sync(glob=str(folder / "*.md"), create_path=str(folder / "{number}-{slug}.md"), archive=str(archive)), frozenset(syncvalues.STATES))


def folders(tmp_path: Path) -> tuple[Path, Path]:
    folder = tmp_path / "work" / "issues"
    folder.mkdir(parents=True)
    return folder, folder / "archive"


FIRST = issue_file("state: todo", "twin: acme/work#3")


def test_a_file_is_moved_into_the_archive_and_back_to_the_path_given(tmp_path):
    """Rule 766: the store of files moves a file into the archive, under its own name, making the folder where it
    is missing, and back out of it to the path given, which is one the pattern selects. The file keeps every byte,
    its mode and the time it was modified, and the store answers whether it is out of the archive after."""
    folder, archive = folders(tmp_path)
    path = folder / "1-first.md"
    path.write_text(FIRST)
    os.chmod(path, 0o640)
    os.utime(path, ns=(1_780_000_000_000_000_000, 1_780_000_000_000_000_000))
    store = files_store(folder, archive)
    store.read()

    out = store.put(str(path), False)
    between = [(local.key, local.archived, local.twin) for local in store.read()]
    back = store.put(str(archive / "1-first.md"), True, str(folder / "renamed.md"))

    assert (out, back) == (False, True)
    assert between == [(str(archive / "1-first.md"), True, "acme/work#3")]
    assert sorted(found.name for found in folder.iterdir()) == ["archive", "renamed.md"]
    assert list(archive.iterdir()) == []
    moved = folder / "renamed.md"
    assert (moved.read_text(), moved.stat().st_mode & 0o777, moved.stat().st_mtime_ns) == (FIRST, 0o640, 1_780_000_000_000_000_000)
    assert [(local.key, local.archived) for local in store.read()] == [(str(moved), False)]


def test_a_move_writes_over_no_file(tmp_path):
    """Rules 766 and 706: a file is moved only to a path that is free. Where a file stands there already, the move
    is refused and both files stay as they are."""
    folder, archive = folders(tmp_path)
    archive.mkdir()
    (folder / "1-first.md").write_text(FIRST)
    (archive / "1-first.md").write_text("Another file.\n")
    store = files_store(folder, archive)
    store.read()

    with pytest.raises(common.Refused, match="is there already"):
        store.put(str(folder / "1-first.md"), False)

    assert ((folder / "1-first.md").read_text(), (archive / "1-first.md").read_text()) == (FIRST, "Another file.\n")


def test_a_file_is_moved_nowhere_but_into_the_archive_and_out_of_it(tmp_path):
    """Rule 766: the store moves a file only from under the pattern into the archive, and from the archive to a path
    that the pattern selects: a move to any other place is a fault of its caller, and so is one back with no path
    to go to."""
    folder, archive = folders(tmp_path)
    archive.mkdir()
    (folder / "1-first.md").write_text(FIRST)
    (archive / "2-old.md").write_text(FIRST.replace("#3", "#4"))
    store = files_store(folder, archive)
    store.read()

    for local, inside, to in [
        (folder / "1-first.md", False, tmp_path / "elsewhere" / "1-first.md"),
        (archive / "2-old.md", True, tmp_path / "elsewhere" / "2-old.md"),
        (archive / "2-old.md", True, archive / "deeper" / "2-old.md"),
        (archive / "2-old.md", True, None),
        (folder / "1-first.md", True, folder / "other.md"),
        (archive / "2-old.md", False, None),
    ]:
        with pytest.raises(ValueError):
            store.put(str(local), inside, None if to is None else str(to))

    assert sorted(str(found.relative_to(folder)) for found in folder.rglob("*.md")) == ["1-first.md", "archive/2-old.md"]


def test_a_file_that_changed_since_it_was_read_is_not_moved(tmp_path):
    """Rules 766 and 705: a file that changed since the store read it, or that is gone, is not moved: the move is
    skipped."""
    folder, archive = folders(tmp_path)
    (folder / "1-first.md").write_text(FIRST)
    (folder / "2-second.md").write_text(FIRST.replace("#3", "#4"))
    store = files_store(folder, archive)
    store.read()
    (folder / "1-first.md").write_text(FIRST + "More.\n")
    (folder / "2-second.md").unlink()

    for name in ("1-first.md", "2-second.md"):
        with pytest.raises(syncstores.Skipped):
            store.put(str(folder / name), False)

    assert [found.name for found in folder.iterdir()] == ["1-first.md"]


def test_a_move_that_stopped_half_way_is_finished(tmp_path):
    """Rule 776: a move that was cut off once the file stood at its new path and before it left the old one is
    finished by the same move made again: the file is one file, at its new path."""
    folder, archive = folders(tmp_path)
    archive.mkdir()
    (folder / "1-first.md").write_text(FIRST)
    os.link(folder / "1-first.md", archive / "1-first.md")
    store = files_store(folder, archive)

    assert store.put(str(folder / "1-first.md"), False) is False
    assert sorted(str(found.relative_to(folder)) for found in folder.rglob("*.md")) == ["archive/1-first.md"]
