"""Rules 765 to 777: the project sync of the GitHub sync, a sync config rooted in a project. It pairs the issues on the
board of one project in CoDuck, or the files of one pattern with a folder archive, with the issues in one GitHub
Project, whatever their repository, and keeps the sync attribute projects equal for that one project: an issue stands
on the board exactly when its twin is an item of the GitHub Project, and a file is under its pattern and not in the
archive exactly when its twin is an item. Taking a twin out archives its item and deletes nothing, and a file moves
only into the archive and back to the path it had.

The first tests hold `syncplan` to the plan of the membership, with Worlds made by hand and no repository, database
or GitHub; the next hold the two local issue stores to the one write of it, `put`; and the last run the commands,
each in the child Python of tests/ghsyncfixtures.py with no pause after a write, against the stand-in for GitHub of
tests/ghapi.py, which follows GitHub's published schema for a GitHub Project: no test reaches GitHub, and the sync
of a project has not been run against GitHub itself."""

from __future__ import annotations

import json
import os
import pty
import select
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path

import pytest

import entryfixtures as ef
import ghfixtures as gh
import ghsyncfixtures as gs
import statefixtures as sf
import syncpaircases as pc
from coduck import common, syncdb, syncplan, syncrun, syncstores, syncvalues
from coduck.syncvalues import Base
from conftest import Result, environment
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


def slot(key: str) -> str:
    """The name under which the pairs cache keeps the sync base of projects of a pair for the project syncs of
    these tests: of a file, the GitHub Project, and of an issue in CoDuck, the project there and the GitHub
    Project."""
    return f"projects {GITHUB_PROJECT}" if key.startswith("/") else f"projects {BOARD} {GITHUB_PROJECT}"


def pair(local: syncplan.Local, twin: syncplan.Remote, projects: tuple[bool, bool] | None, archived_from: str | None = None) -> syncplan.Cached:
    """The pair of a local issue and its twin as the pairs cache holds it once the two were merged as they are, with
    the two halves of the sync base of projects given, or none of it."""
    held = pc.based(local, twin)
    return replace(held, base=dict(held.base) | ({} if projects is None else {slot(local.key): Base(*projects)}), archived_from=archived_from)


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
    pairs = [replace(pair(first, remotes[0], OUT), base={"title": Base(f"Title of {G}", f"Title of {G}"), slot(A): Base(False, False)}), replace(pair(second, remotes[1], IN), base={"title": Base(f"Title of {H}", f"Title of {H}"), slot(B): Base(True, True)})]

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
    pairs = [pair(new, remotes[0], None), pair(back, remotes[1], OUT), pair(gone, remotes[2], IN), pc.cached(D, X, **{slot(D): OUT})]

    plan = planned(project_sync(), [new, back, gone, still_out], remotes[:2], pairs)

    assert plan.steps == ()
    assert dict(plan.sets.paired) == {A: G, B: H}
    assert moves(plan) == {A: ("equal", Base(True, True)), B: ("both", Base(True, True)), C: ("both", Base(False, False))}


def test_each_project_sync_keeps_what_it_knows_of_a_pair_under_its_own_two_projects():
    """Rules 765 and 666: a pair has one sync base of its title or its state, which every sync config of its local
    issue store shares, but whether its issues are in a project is a value of the two projects that one project sync
    pairs. So the pairs cache keeps that sync base under those two projects, and what one project sync knows of a
    pair says nothing to another: a pair that both were in for the first, and whose local issue then left the board
    of the first, is nothing the second moves a sync base of, and the first still takes the twin out."""
    first, second = project_sync(), project_sync(project=OTHER_BOARD, github_project=OTHER_GITHUB_PROJECT)
    local, remote = pc.local(A, G), item(G)
    pairs = [pair(local, remote, IN)]

    plans = [planned(config, [local], [remote], pairs) for config in (first, second)]

    assert [syncplan.projects_key(config) for config in (first, second, files_sync())] == [f"projects {BOARD} {GITHUB_PROJECT}", f"projects {OTHER_BOARD} {OTHER_GITHUB_PROJECT}", f"projects {GITHUB_PROJECT}"]
    assert [shown(plan.steps) for plan in plans] == [[step("take-out", A, G, "projects", True, False, GITHUB_PROJECT)], []]
    assert [moves(plan) for plan in plans] == [{A: ("push", Base(False, False))}, {}]


def test_a_membership_that_failed_for_good_is_left_out_until_it_is_tried_again():
    """Rule 765 with 747: a pair whose step of the project failed for good gets no such step again while the failure
    stays, and the failure is an open item of the plan."""
    local, remote = pc.local(A, G), item(G)

    plan = planned(project_sync(), [local], [remote], [pair(local, remote, IN)], failed={(A, "projects"): "GitHub answered 403: you may not change this project"})

    assert plan.steps == ()
    assert items(plan) == [("failure", A, G, "projects")]


def entry(word: str, result: str, inside: bool, where: str, step_id: int = 1, local: str = A, answer: str | None = None) -> dict:
    """An entry of the sync log of a step of the project, as the database gives one: a step that writes to the
    GitHub Project with the login it is made under."""
    login = "drake" if where == GITHUB_PROJECT else None
    return {"step_id": step_id, "at": "2026-11-01T12:00:00+00:00", "step": word, "local": local, "github": G, "attribute": "projects", "before": not inside, "after": inside, "where": where, "login": login, "result": result, "answer": answer}


MEMBERSHIP_STEPS = [("put-in", True, GITHUB_PROJECT), ("take-out", False, GITHUB_PROJECT), ("put-in", True, BOARD), ("take-out", False, BOARD), ("move", False, f"{ARCHIVE}/height.md"), ("move", True, f"{FOLDER}/height.md")]


@pytest.mark.parametrize(("word", "inside", "where"), MEMBERSHIP_STEPS, ids=[f"{word} {where}" for word, _, where in MEMBERSHIP_STEPS])
def test_an_open_step_of_the_project_is_taken_where_its_side_is_not_yet_as_its_first_entry_says(word, inside, where):
    """Rule 776, the rows of an item, a board and a move in the table of a sync run that was cut off: the next sync
    run reads whether the twin is an item of the GitHub Project, whether the issue stands on the board, or whether
    the file is out of the archive, and takes the step again where that is not yet what the first entry of the step
    says it is to be; where it is, the step was taken and is done. A step that ended is not taken again."""
    begun = [entry(word, "begun", inside, where)]

    assert [syncplan.recovery(begun, None, now, pc.NOW, syncrun.DOUBT_SECONDS) for now in (inside, not inside, None)] == ["done", "redo", "redo"]
    assert [syncplan.recovery([*begun, entry(word, result, inside, where)], None, not inside, pc.NOW, syncrun.DOUBT_SECONDS) for result in ("done", "failed")] == ["done", "done"]


def test_a_plan_and_a_report_say_each_step_of_the_project():
    """Rules 765 and 751: the document of a plan holds a step of the project with the sync attribute projects,
    whether the side written is in the project before and after, and the project or the path it changes, and its
    lines say that. A report holds such a step that is done among what was written: to GitHub where its entry
    holds the login it was made under, and else locally; one that failed is a failure."""
    taken_off, twin_out = pc.local(A, G), on_board(B, H)
    remotes = [item(G), pc.remote(H)]
    plan = planned(project_sync(), [taken_off, twin_out], remotes, [pair(taken_off, remotes[0], IN), pair(twin_out, remotes[1], IN)])
    entries = [
        entry("take-out", "begun", False, GITHUB_PROJECT),
        entry("take-out", "done", False, GITHUB_PROJECT),
        entry("put-in", "begun", True, BOARD, 2, B),
        entry("put-in", "done", True, BOARD, 2, B),
        entry("put-in", "begun", True, GITHUB_PROJECT, 3, C),
        entry("put-in", "failed", True, GITHUB_PROJECT, 3, C, "GitHub answered 403: no"),
    ]

    document = syncplan.plan_json(plan, {})
    report = syncplan.report_json("rewrite", 4, 3, entries, plan, "/folder")

    assert document["steps"] == [
        {"step": "take-out", "local": A, "github": G, "attribute": "projects", "from": True, "to": False, "where": GITHUB_PROJECT},
        {"step": "take-out", "local": B, "github": H, "attribute": "projects", "from": True, "to": False, "where": BOARD},
    ]
    assert syncplan.plan_lines(document, {})[1:3] == [f"  take out of {GITHUB_PROJECT}  {A}  {G}", f"  take out of {BOARD}  {B}  {H}"]
    assert (report["pushed"], report["pulled"]) == ([{"local": A, "github": G, "attribute": "projects", "from": True, "to": False}], [{"local": B, "github": G, "attribute": "projects", "from": False, "to": True}])
    assert report["failures"] == [{"local": C, "github": G, "attribute": "projects", "step": "put-in", "answer": "GitHub answered 403: no"}]
    lines = syncplan.report_lines(report, {})
    assert (f"  pushed             {A}  {G}  projects: in to out" in lines, f"  pulled             {B}  {G}  projects: out to in" in lines) == (True, True)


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


def test_a_file_is_moved_as_a_copy_where_the_system_links_none(tmp_path, monkeypatch):
    """Rule 766: where the system can put no second name of the file at the new path, as across two disks, the
    store makes a new file there of its bytes, with its mode and the time it was modified, and takes the old one
    away."""
    folder, archive = folders(tmp_path)
    path = folder / "1-first.md"
    path.write_text(FIRST)
    os.chmod(path, 0o600)
    os.utime(path, ns=(1_780_000_000_000_000_000, 1_780_000_000_000_000_000))
    store = files_store(folder, archive)
    store.read()

    def no_link(source, target):
        raise OSError(18, "Invalid cross-device link")

    monkeypatch.setattr(os, "link", no_link)

    assert store.put(str(path), False) is False
    moved = archive / "1-first.md"
    assert sorted(str(found.relative_to(folder)) for found in folder.rglob("*.md")) == ["archive/1-first.md"]
    assert (moved.read_text(), moved.stat().st_mode & 0o777, moved.stat().st_mtime_ns) == (FIRST, 0o600, 1_780_000_000_000_000_000)
    assert [(local.key, local.archived) for local in store.read()] == [(str(moved), True)]


def test_a_move_that_cannot_take_the_file_from_its_old_path_leaves_one_file(tmp_path, monkeypatch):
    """Rule 766: a move that puts the file at its new path and then cannot take it from the old one is refused, and
    takes the new file away again, so that the folder holds the file once, where it was."""
    folder, archive = folders(tmp_path)
    path = folder / "1-first.md"
    path.write_text(FIRST)
    store = files_store(folder, archive)
    store.read()
    unlink = Path.unlink

    def held(self, missing_ok=False):
        if self == path:
            raise PermissionError(13, "Permission denied")
        unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", held)

    with pytest.raises(common.Refused, match="cannot be moved"):
        store.put(str(path), False)

    assert sorted(str(found.relative_to(folder)) for found in folder.rglob("*.md")) == ["1-first.md"]
    assert path.read_text() == FIRST


@pytest.mark.parametrize("copied", [False, True], ids=["a second name of the file", "a copy of the file"])
def test_a_move_that_stopped_half_way_is_finished(tmp_path, copied):
    """Rule 776: a move that was cut off once the file stood at its new path and before it left the old one is
    finished by the same move made again: the file is one file, at its new path, with its bytes, its mode and the
    time it was modified. That holds where the move put a second name of the file there, and where the system links
    none and the move made a copy, which it was cut off before it gave the mode and the time of the file."""
    folder, archive = folders(tmp_path)
    archive.mkdir()
    path, moved = folder / "1-first.md", archive / "1-first.md"
    path.write_text(FIRST)
    os.chmod(path, 0o640)
    os.utime(path, ns=(1_780_000_000_000_000_000, 1_780_000_000_000_000_000))
    if copied:
        moved.write_text(FIRST)
    else:
        os.link(path, moved)
    store = files_store(folder, archive)

    assert store.put(str(path), False) is False
    assert sorted(str(found.relative_to(folder)) for found in folder.rglob("*.md")) == ["archive/1-first.md"]
    assert (moved.read_text(), moved.stat().st_mode & 0o777, moved.stat().st_mtime_ns) == (FIRST, 0o640, 1_780_000_000_000_000_000)
    assert [(local.key, local.archived, local.twin) for local in store.read()] == [(str(moved), True, "acme/work#3")]


# ==== a project sync, end to end against the stand-in for GitHub

NAME = "rewrite"
WORK, NOTES = gs.REPO, "acme/notes"
ONE, TWO = gs.PRODUCT, "2-notes"
PROJECT, SPEC, OTHER_SPEC = "1-parser-rewrite", "orgs/acme/projects/7", "users/drake/projects/2"
BOARD_FILE = f"projects/{PROJECT}.md"
KILLED = -9
# What the stand-in takes the three writes to a GitHub Project for.
ITEM_WRITES = ("add-item", "archive-item", "unarchive-item")
# The child Python of a sync run that is killed at a write of its local issue store, put, which puts an issue into
# the project or takes it out, or create, which makes a local issue: before the store made it, or once it made it
# and before the sync run went on.
STORE_CUT = """import os, signal, sys
from coduck import cli, syncrun, syncstores
syncrun.WRITE_PAUSE = 0
syncrun.DOUBT_SECONDS = 0
for store in (syncstores.CoduckStore, syncstores.FilesStore):
    def cut(self, *given, made=store.{write}):
        if {before}:
            os.kill(os.getpid(), signal.SIGKILL)
        made(self, *given)
        os.kill(os.getpid(), signal.SIGKILL)
    store.{write} = cut
sys.exit(cli.main(sys.argv[1:]))
"""


@pytest.fixture
def sync(tmp_path: Path) -> gs.Sync:
    return gs.started(tmp_path)


def issue(title: str, state: str = "todo", product: str = ONE, **fields) -> str:
    return sf.issue(title, product=product, state=state, **fields)


def board(*names: str) -> str:
    """The file of the project of the tests, with the issues given on its board."""
    return sf.project("Parser rewrite", product=ONE, issues=list(names))


def project_config(more: str = "", spec: str = SPEC, project: str = PROJECT) -> str:
    """The smallest project sync for CoDuck: the project of the tests with the GitHub Project of the tests, or those
    given, which creates twins in the repository WORK; and after it the tables given."""
    return f'format = 1\n\n[project.coduck]\nproject = "{project}"\n\n[project.github]\nproject = "{spec}"\ncreate_in = "{WORK}"\n' + (f"\n{more}" if more else "")


def files_config(folder: Path, archive: Path, glob: str | None = None) -> str:
    """The smallest project sync for files: the Markdown files of the folder, or those of the pattern given, with
    the folder archive given; a new file goes into the folder."""
    return f'format = 1\n\n[project.files]\nglob = "{glob or folder / "*.md"}"\ncreate_in = "{folder}/{{number}}-{{slug}}.md"\narchive = "{archive}"\n\n[project.github]\nproject = "{SPEC}"\ncreate_in = "{WORK}"\n'


def hub(sync: gs.Sync) -> None:
    """The two repositories and the GitHub Project of the tests."""
    sync.github.repo(WORK)
    sync.github.repo(NOTES)
    sync.github.project(SPEC, "Parser rewrite")


def seeded(isolated, issues: dict[str, str], on_board: tuple[str, ...], more: dict[str, str] | None = None) -> Path:
    """A state repository with the two products of the tests, the issues given, and the project of the tests with
    the issues named on its board; answers its path."""
    files = {f"products/{ONE}.md": sf.product("Work"), f"products/{TWO}.md": sf.product("Notes"), BOARD_FILE: board(*on_board)}
    sf.seed(isolated, files | {f"issues/{name}.md": text for name, text in issues.items()} | (more or {}))
    return sf.state_path(isolated)


def started(sync: gs.Sync, isolated, issues: dict[str, str], on_board: tuple[str, ...], config: str | None = None, more: dict[str, str] | None = None) -> Path:
    """The state repository of seeded, GitHub with the two repositories and the GitHub Project where it is not
    there yet, and the smallest project sync of the two, or the one given, registered; answers the state
    repository."""
    store = seeded(isolated, issues, on_board, more)
    if SPEC not in sync.github.holds()["projects"]:
        hub(sync)
    sync.registered(NAME, project_config() if config is None else config)
    return store


def run(sync: gs.Sync, cwd: Path, *args: object, name: str = NAME) -> Result:
    return sync.run(cwd, "gh", "sync", "run", *args, name, timeout=120)


def report(sync: gs.Sync, cwd: Path, name: str = NAME, status: tuple[int, ...] = (0,)) -> dict:
    """One sync run that writes without asking; answers its report."""
    ran = run(sync, cwd, "-j", "-y", name=name)
    assert ran.status in status, (ran.status, ran.out, ran.err)
    return json.loads(ran.out)


def cut_off(sync: gs.Sync, cwd: Path, match: str, when: str) -> None:
    """One sync run that writes without asking and is killed at the request that fits: before the request reached
    GitHub, or after GitHub took it and before the sync run read the answer."""
    sync.github.cut(match, when)
    ran = run(sync, cwd, "-y")
    assert ran.status == KILLED, (ran.status, ran.out, ran.err)


def cut_at_store(sync: gs.Sync, cwd: Path, write: str, when: str) -> None:
    """One sync run that writes without asking and is killed at a write of its local issue store, put or create:
    before the store made it, or after."""
    done = subprocess.run([sys.executable, "-c", STORE_CUT.format(write=write, before=when == "before"), "gh", "sync", "run", "-y", NAME], cwd=cwd, env=environment({**sync.stand_in.env()}), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)
    assert done.returncode == KILLED, (done.returncode, done.stdout, done.stderr)


class Terminal:
    """A sync run whose standard input is a terminal, with -j: the plan and the question it printed on standard
    error, and then the answer typed."""

    def __init__(self, sync: gs.Sync, cwd: Path) -> None:
        self.typed, slave = pty.openpty()
        self.proc = subprocess.Popen(gh.syncing("gh", "sync", "run", "-j", NAME), cwd=cwd, env=environment({**sync.stand_in.env()}), stdin=slave, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        os.close(slave)

    def asked(self, timeout: float = 60) -> str:
        """What the command printed up to its question, once it asked."""
        assert self.proc.stderr is not None
        shown, end = b"", time.monotonic() + timeout
        while not shown.decode().endswith(syncrun.QUESTION):
            ready, _, _ = select.select([self.proc.stderr], [], [], max(end - time.monotonic(), 0))
            read = os.read(self.proc.stderr.fileno(), 65536) if ready else b""
            assert read, f"the sync run asked nothing: it printed {shown.decode()!r}"
            shown += read
        return shown.decode()

    def answer(self, line: str, timeout: float = 120) -> Result:
        """Types the answer; answers the exit status of the command and what it printed after its question."""
        os.write(self.typed, f"{line}\n".encode())
        try:
            out, err = self.proc.communicate(timeout=timeout)
        finally:
            self.proc.kill()
            os.close(self.typed)
        return Result(self.proc.returncode, out.decode(), err.decode())


def edited(store: Path, files: dict[str, str | None]) -> None:
    """Changes files of the state repository as a person does, by a commit on main; None takes a file away."""
    sf.hand_commit(store, files, when=None)


def held(sync: gs.Sync, spec: str = SPEC) -> dict[str, bool]:
    """The issues that the GitHub Project holds an item of, each with whether that item is archived."""
    return {str(one["content"]): bool(one["archived"]) for one in sync.github.items_of(spec) if one["content"] is not None}


def item_of(sync: gs.Sync, address: str, spec: str = SPEC) -> dict:
    return next(one for one in sync.github.items_of(spec) if one["content"] == address)


def archived(sync: gs.Sync, address: str, value: bool) -> None:
    """Archives the item of an issue in the GitHub Project of the tests as a colleague does there, or restores it."""
    with sync.github.changing() as kept:
        next(one for one in kept["projects"][SPEC]["items"] if one["content"] == address)["archived"] = value


def ops(sync: gs.Sync, since: int, *names: str) -> list[str]:
    """What the stand-in took each request for that came after the first `since`, those of the names given alone."""
    return [one.op for one in sync.github.requests()[since:] if one.op in names]


def membership(found: dict) -> tuple[list[dict], list[dict]]:
    """What a report holds of the sync attribute projects: what was written to GitHub and what locally."""
    return [one for one in found["pushed"] if one["attribute"] == "projects"], [one for one in found["pulled"] if one["attribute"] == "projects"]


def pair_of(local: str, key: str = "coduck:default"):
    return next((one for one in syncdb.Db().pairs(key) if one.local == local), None)


# The names under which the pairs cache keeps the sync base of projects for the project syncs of these tests.
SLOT, FILES_SLOT = f"projects {PROJECT} {SPEC}", f"projects {SPEC}"


def steps(name: str = NAME) -> list[tuple]:
    """The steps of the sync log of a sync config, each as its word, its local issue, its twin, where it writes and
    what its entries say of it, in the order they began."""
    found: dict[int, list[dict]] = {}
    for entry in syncdb.Db().log(name):
        found.setdefault(entry["step_id"], []).append(entry)
    return [(step[-1]["step"], step[-1]["local"], step[-1]["github"], step[-1]["where"], [entry["result"] for entry in step]) for step in found.values()]


def test_a_first_sync_run_gives_every_issue_of_the_board_and_of_the_github_project_a_counterpart_in_the_project(sync, isolated, tmp_path):
    """Workflow 3 of the design, with rules 765, 770 and 774. Every issue on the board that passes the default filter
    gets a twin in the repository the sync config creates in, whatever its product, and that twin is put into the
    GitHub Project by a request of its own; the first entry of the create names the repository and the GitHub
    Project. Every issue of the GitHub Project, whatever its repository, gets a local issue with the product of the
    project, on the board. An issue that has a twin or a local issue already gets no second one: the one it has is
    put into the project, by a step that the sync log names with the project it changes. An issue in the inbox
    stays local, and so does one that is on the board only through an issue it is a part of; a name on the board
    that leads nowhere stays there."""
    hub(sync)
    has_twin = sync.github.issue(NOTES, "Has a twin", status="Todo")
    known = sync.github.issue(WORK, "Known", status="Todo")
    from_work = sync.github.issue(WORK, "From work")
    from_notes = sync.github.issue(NOTES, "From notes", status="In progress")
    for address in (known, from_work, from_notes):
        sync.github.item(SPEC, address)
    issues = {
        "1-fold-accents": issue("Fold accents", children=["4-a-part"]),
        "2-sort-by-date": issue("Sort by date", "in progress", TWO),
        "3-crash-on-paste": issue("Crash on paste", "inbox"),
        "4-a-part": issue("A part"),
        "5-has-a-twin": issue("Has a twin", twin=has_twin),
        "6-known": issue("Known", twin=known),
    }
    store = started(sync, isolated, issues, ("1-fold-accents", "2-sort-by-date", "3-crash-on-paste", "5-has-a-twin", "9-gone"))

    found = report(sync, tmp_path)

    first, second = f"{WORK}#3", f"{WORK}#4"
    assert found["created"]["github"] == [{"local": "1-fold-accents", "github": first, "where": WORK}, {"local": "2-sort-by-date", "github": second, "where": WORK}]
    arrived = {one["github"]: one["local"] for one in found["created"]["local"]}
    assert (sorted(arrived), {one["where"] for one in found["created"]["local"]}) == ([from_notes, from_work], {ONE})
    assert membership(found) == (
        [{"local": "5-has-a-twin", "github": has_twin, "attribute": "projects", "from": False, "to": True}],
        [{"local": "6-known", "github": known, "attribute": "projects", "from": False, "to": True}],
    )
    assert held(sync) == dict.fromkeys([known, from_work, from_notes, first, second, has_twin], False)
    assert sf.file_at(store, BOARD_FILE) == board("1-fold-accents", "2-sort-by-date", "3-crash-on-paste", "5-has-a-twin", "9-gone", arrived[from_notes], arrived[from_work], "6-known")
    assert [sf.file_at(store, f"issues/{arrived[address]}.md") for address in (from_notes, from_work)] == [issue("From notes", "in progress", twin=from_notes), issue("From work", "inbox", twin=from_work)]
    assert [sf.file_at(store, f"issues/{name}.md") for name in ("1-fold-accents", "2-sort-by-date", "3-crash-on-paste", "4-a-part")] == [
        issue("Fold accents", children=["4-a-part"], twin=first),
        issue("Sort by date", "in progress", TWO, twin=second),
        issues["3-crash-on-paste"],
        issues["4-a-part"],
    ]
    assert [(sync.github.state_of(one)["title"], sync.github.state_of(one)["status"]) for one in (first, second)] == [("Fold accents", "Todo"), ("Sort by date", "In progress")]
    creates = [entry for entry in syncdb.Db().log(NAME) if entry["step"] == "create-github" and entry["result"] == "begun"]
    assert [(entry["local"], entry["where"], entry["after"]["projects"]) for entry in creates] == [("1-fold-accents", WORK, SPEC), ("2-sort-by-date", WORK, SPEC)]
    assert ops(sync, 0, "create", *ITEM_WRITES) == ["create", "add-item", "create", "add-item", "add-item"]
    assert (found["status"], found["conflicts"], found["failures"], found["open_items"]) == (0, [], [], [])
    logged = [line.partition("  run 1  ")[2].partition("  ")[2] for line in sync.run(tmp_path, "gh", "sync", "log", NAME).out.splitlines() if "  put-in  " in line]
    assert logged == [
        f"put-in  begun  5-has-a-twin  {has_twin}  projects: out to in  {SPEC}",
        f"put-in  done  5-has-a-twin  {has_twin}  projects: out to in  {SPEC}",
        f"put-in  begun  6-known  {known}  projects: out to in  {PROJECT}",
        f"put-in  done  6-known  {known}  projects: out to in  {PROJECT}",
    ]
    again = report(sync, tmp_path)
    assert (again["created"], again["pushed"], again["pulled"]) == ({"local": [], "github": []}, [], [])


def test_an_issue_taken_off_the_board_has_the_item_of_its_twin_archived_and_one_put_back_has_it_restored(sync, isolated, tmp_path):
    """Rules 765 and 773: an issue that the user takes off the board has its twin taken out of the GitHub Project,
    by archiving its item; put back onto the board, it has that same item restored, and no new one made. The issue
    and its twin stay as they are, and so do the other projects of both: another board that holds the issue, and
    another GitHub Project that holds the twin. No request deletes anything."""
    other = {"projects/2-other.md": sf.project("Other", product=ONE, issues=["1-fold-accents"])}
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date")}, ("1-fold-accents", "2-sort-by-date"), more=other)
    report(sync, tmp_path)
    twin = f"{WORK}#1"
    sync.github.project(OTHER_SPEC, "Another project")
    sync.github.item(OTHER_SPEC, twin)
    made, before, asked = item_of(sync, twin), sync.github.state_of(twin), len(sync.github.requests())

    edited(store, {BOARD_FILE: board("2-sort-by-date")})
    taken = report(sync, tmp_path)
    out = (held(sync), held(sync, OTHER_SPEC), ops(sync, asked, *ITEM_WRITES), sf.file_at(store, "projects/2-other.md"), sf.file_at(store, "issues/1-fold-accents.md"), sync.github.state_of(twin))
    asked = len(sync.github.requests())
    edited(store, {BOARD_FILE: board("2-sort-by-date", "1-fold-accents")})
    back = report(sync, tmp_path)

    assert membership(taken) == ([{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": True, "to": False}], [])
    assert out == ({twin: True, f"{WORK}#2": False}, {twin: False}, ["archive-item"], other["projects/2-other.md"], issue("Fold accents", twin=twin), before)
    assert membership(back) == ([{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": False, "to": True}], [])
    assert (held(sync), item_of(sync, twin), ops(sync, asked, *ITEM_WRITES)) == ({twin: False, f"{WORK}#2": False}, made, ["unarchive-item"])
    assert [one.method for one in sync.github.requests() if one.method == "DELETE"] == []
    held_pair = pair_of("1-fold-accents")
    assert held_pair is not None and held_pair.base[SLOT] == Base(True, True)
    assert (taken["status"], back["status"], sync.github.unsent()) == (0, 0, [])


def test_the_folder_of_open_items_marks_a_step_of_the_project_as_a_write_of_projects(sync, isolated, tmp_path):
    """Rules 756 and 765: the file STATUS that a sync run writes holds a line for each thing it did. A step that
    takes a twin out of the GitHub Project is a write of the sync attribute projects to GitHub, with the mark of
    one, and a step that takes an issue off the board is a local one, as the report lists the two under pushed and
    pulled."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date")}, ("1-fold-accents", "2-sort-by-date"))
    report(sync, tmp_path)
    first, second = f"{WORK}#1", f"{WORK}#2"
    edited(store, {BOARD_FILE: board("2-sort-by-date")})
    archived(sync, second, True)

    found = report(sync, tmp_path)

    assert membership(found) == ([{"local": "1-fold-accents", "github": first, "attribute": "projects", "from": True, "to": False}], [{"local": "2-sort-by-date", "github": second, "attribute": "projects", "from": True, "to": False}])
    assert (Path(found["folder"]) / "STATUS").read_text() == f"> 1-fold-accents {first} projects\n< 2-sort-by-date {second} projects\n"


def test_a_twin_taken_out_of_the_github_project_takes_its_issue_off_the_board_and_one_put_back_puts_it_back(sync, isolated, tmp_path):
    """Rules 765 and 773: a twin whose item a colleague archives in the GitHub Project, or deletes there, has its
    issue taken off the board, and one that is put back has its issue put back, at the end of the board. The issue
    itself, the other board that holds it and the item on GitHub stay as they are."""
    other = {"projects/2-other.md": sf.project("Other", product=ONE, issues=["1-fold-accents"])}
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date")}, ("1-fold-accents", "2-sort-by-date"), more=other)
    report(sync, tmp_path)
    first, second = f"{WORK}#1", f"{WORK}#2"

    archived(sync, first, True)
    with sync.github.changing() as kept:
        kept["projects"][SPEC]["items"] = [one for one in kept["projects"][SPEC]["items"] if one["content"] != second]
    asked = len(sync.github.requests())
    taken = report(sync, tmp_path)
    off = (sf.file_at(store, BOARD_FILE), sf.file_at(store, "projects/2-other.md"), sf.file_at(store, "issues/1-fold-accents.md"), held(sync))
    archived(sync, first, False)
    sync.github.item(SPEC, second)
    back = report(sync, tmp_path)

    assert membership(taken) == ([], [{"local": name, "github": twin, "attribute": "projects", "from": True, "to": False} for name, twin in (("1-fold-accents", first), ("2-sort-by-date", second))])
    assert off == (board(), other["projects/2-other.md"], issue("Fold accents", twin=first), {first: True})
    assert membership(back) == ([], [{"local": name, "github": twin, "attribute": "projects", "from": False, "to": True} for name, twin in (("1-fold-accents", first), ("2-sort-by-date", second))])
    assert (sf.file_at(store, BOARD_FILE), held(sync), ops(sync, asked, *ITEM_WRITES)) == (board("1-fold-accents", "2-sort-by-date"), {first: False, second: False}, [])


def test_an_issue_that_left_the_project_on_both_sides_is_put_back_on_both_once_one_side_puts_it_back(sync, isolated, tmp_path):
    """Rule 765: where the issue was taken off the board and its twin out of the GitHub Project before a sync run
    looked, the pair is in no sync set and nothing is written; its sync base then says that both are out, so that
    an issue put back onto the board later has its twin put back, and is not taken off again."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    report(sync, tmp_path)
    twin = f"{WORK}#1"
    edited(store, {BOARD_FILE: board()})
    archived(sync, twin, True)

    both_out = report(sync, tmp_path)
    left = pair_of("1-fold-accents")
    edited(store, {BOARD_FILE: board("1-fold-accents")})
    back = report(sync, tmp_path)

    assert (membership(both_out), left is not None and left.base[SLOT]) == (([], []), Base(False, False))
    assert membership(back) == ([{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": False, "to": True}], [])
    assert (sf.file_at(store, BOARD_FILE), held(sync)) == (board("1-fold-accents"), {twin: False})


def test_two_project_syncs_of_one_state_repository_do_not_read_each_others_projects(sync, isolated, tmp_path):
    """Rules 765 and 666: two project syncs of one state repository share the pairs of its issues, and each keeps
    what it knows of a pair's place in its own two projects apart. An issue that is taken off the board of the
    first, and that the second never had on its board, has its twin taken out of the GitHub Project of the first,
    whichever of the two makes its sync run first, and the second writes nothing; the same holds once the issue is
    put back."""
    more = {"projects/2-other.md": sf.project("Other", product=ONE)}
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",), more=more)
    sync.github.project(OTHER_SPEC, "Another project")
    sync.registered("other", project_config(spec=OTHER_SPEC, project="2-other"))
    report(sync, tmp_path)
    twin = f"{WORK}#1"

    edited(store, {BOARD_FILE: board()})
    others = [report(sync, tmp_path, name="other")]
    taken = report(sync, tmp_path)
    out = held(sync)
    edited(store, {BOARD_FILE: board("1-fold-accents")})
    others.append(report(sync, tmp_path, name="other"))
    back = report(sync, tmp_path)

    assert [(membership(one), one["created"]) for one in others] == [(([], []), {"local": [], "github": []})] * 2
    assert (membership(taken), out) == (([{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": True, "to": False}], []), {twin: True})
    assert (membership(back), held(sync), held(sync, OTHER_SPEC)) == (([{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": False, "to": True}], []), {twin: False}, {})
    assert (sf.file_at(store, BOARD_FILE), sf.file_at(store, "projects/2-other.md")) == (board("1-fold-accents"), more["projects/2-other.md"])
    held_pair = pair_of("1-fold-accents")
    assert held_pair is not None and (held_pair.base[SLOT], f"projects 2-other {OTHER_SPEC}" in held_pair.base) == (Base(True, True), False)


@pytest.mark.parametrize("under", [True, False], ids=["the archive under the pattern", "the archive beside the pattern's folder"])
def test_a_file_moves_into_the_archive_when_its_twin_is_taken_out_and_back_to_the_path_it_had(sync, isolated, tmp_path, under):
    """Rules 766 and 767, for a project sync of files: a file that the user moves into the archive has its twin
    taken out of the GitHub Project, and one moved back out has it put back. A twin that is taken out there moves its
    file into the archive, under its own name, and one that is put back moves the file back to the path it had. A
    file in the archive is in no sync set, whatever the pattern says: it gets no twin, also where the archive lies
    under the pattern, so that the pattern matches its files as it matches those of the folder beside it."""
    root = tmp_path / "work" / "issues"
    folder = root / "open" if under else root
    folder.mkdir(parents=True)
    archive = root / "archive" if under else tmp_path / "work" / "archive"
    glob = f"{root}/*/*.md" if under else f"{folder}/*.md"
    first, second = sf.thing([("state", "todo")], "Fold accents", "When a note is searched."), sf.thing([("state", "todo")], "Sort by date", None)
    (folder / "fold.md").write_text(first)
    (folder / "sort.md").write_text(second)
    archive.mkdir()
    (archive / "old.md").write_text(sf.thing([("state", "todo")], "An old one", None))
    hub(sync)
    sync.registered(NAME, files_config(folder, archive, glob))
    made = report(sync, tmp_path)
    fold, sort = f"{WORK}#1", f"{WORK}#2"
    with_twin = sf.thing([("state", "todo"), ("twin", fold)], "Fold accents", "When a note is searched.")

    os.rename(folder / "fold.md", archive / "fold.md")
    archived(sync, sort, True)
    asked = len(sync.github.requests())
    taken = report(sync, tmp_path)
    out = (sorted(path.name for path in folder.glob("*.md")), sorted(path.name for path in archive.glob("*.md")), held(sync), ops(sync, asked, *ITEM_WRITES))
    kept = {one.local: one.archived_from for one in syncdb.Db().pairs(f"files:{glob}|{archive}")}
    os.rename(archive / "fold.md", folder / "fold-accents.md")
    archived(sync, sort, False)
    asked = len(sync.github.requests())
    back = report(sync, tmp_path)

    assert [(one["local"], one["github"]) for one in made["created"]["github"]] == [(str(folder / "fold.md"), fold), (str(folder / "sort.md"), sort)]
    assert membership(taken) == (
        [{"local": str(archive / "fold.md"), "github": fold, "attribute": "projects", "from": True, "to": False}],
        [{"local": str(archive / "sort.md"), "github": sort, "attribute": "projects", "from": True, "to": False}],
    )
    assert out == ([], ["fold.md", "old.md", "sort.md"], {fold: True, sort: True}, ["archive-item"])
    assert kept == {str(archive / "fold.md"): str(folder / "fold.md"), str(archive / "sort.md"): str(folder / "sort.md")}
    assert membership(back) == (
        [{"local": str(folder / "fold-accents.md"), "github": fold, "attribute": "projects", "from": False, "to": True}],
        [{"local": str(folder / "sort.md"), "github": sort, "attribute": "projects", "from": False, "to": True}],
    )
    assert (sorted(path.name for path in folder.glob("*.md")), sorted(path.name for path in archive.glob("*.md")), held(sync), ops(sync, asked, *ITEM_WRITES)) == (["fold-accents.md", "sort.md"], ["old.md"], {fold: False, sort: False}, ["unarchive-item"])
    assert ((folder / "fold-accents.md").read_text(), (archive / "old.md").read_text()) == (with_twin, sf.thing([("state", "todo")], "An old one", None))
    assert {one.local: one.archived_from for one in syncdb.Db().pairs(f"files:{glob}|{archive}")} == {str(folder / "fold-accents.md"): None, str(folder / "sort.md"): None}
    assert (taken["status"], back["status"], sf.main(sf.state_path(isolated))) == (0, 0, None)


def test_a_file_that_is_gone_from_the_archive_gets_a_new_file_once_its_twin_is_put_back(sync, isolated, tmp_path):
    """Design 5.3, with files: a file that is gone from the archive, and was not moved back under the pattern, is a
    local issue that is gone. Its pair is dropped, and while its twin is out of the GitHub Project nothing is made
    for it; once the twin is put back there it gets a new file, at the path the sync config creates files at and
    not at the path the file had, and its item is the one it had."""
    folder = tmp_path / "work" / "issues"
    folder.mkdir(parents=True)
    archive = folder / "archive"
    (folder / "sort.md").write_text(sf.thing([("state", "todo")], "Sort by date", None))
    hub(sync)
    sync.registered(NAME, files_config(folder, archive))
    report(sync, tmp_path)
    twin = f"{WORK}#1"
    made = item_of(sync, twin)
    archived(sync, twin, True)
    report(sync, tmp_path)

    (archive / "sort.md").unlink()
    asked = len(sync.github.requests())
    gone = report(sync, tmp_path)
    while_out = sorted(str(found.relative_to(folder)) for found in folder.rglob("*.md"))
    archived(sync, twin, False)
    back = report(sync, tmp_path)

    new = folder / "1-sort-by-date.md"
    assert (gone["dropped"], gone["created"], while_out) == ([{"local": str(archive / "sort.md"), "github": twin, "why": "gone"}], {"local": [], "github": []}, [])
    assert back["created"] == {"local": [{"local": str(new), "github": twin, "where": str(new)}], "github": []}
    assert sorted(str(found.relative_to(folder)) for found in folder.rglob("*.md")) == ["1-sort-by-date.md"]
    assert [(local.key, local.twin, (local.values or {}).get("title")) for local in syncstores.FilesStore(syncdb.Db().config(NAME)[1], frozenset(syncvalues.STATES)).read()] == [(str(new), twin, "Sort by date")]
    assert (ops(sync, asked, *ITEM_WRITES), item_of(sync, twin)) == ([], made)
    kept = syncdb.Db().pairs(f"files:{folder}/*.md|{archive}")
    assert [(one.local, one.twin, one.archived_from, one.base[FILES_SLOT]) for one in kept] == [(str(new), twin, None, Base(True, True))]
    assert (gone["status"], back["status"], membership(report(sync, tmp_path))) == (0, 0, ([], []))


def test_a_plan_shows_the_path_that_a_file_of_the_archive_is_moved_to_the_first_time(sync, isolated, tmp_path):
    """Rules 770, 766 and 733: a file in the archive whose twin is an item of the GitHub Project, and of which the
    pairs cache holds no path, is put in the first time the project sync merges its pair: it moves to the path the
    sync config creates files at, made of the number and the title of its twin. A plan shows that path, since it
    shows the step a sync run takes, and the sync run moves the file there."""
    folder = tmp_path / "work" / "issues"
    archive = folder / "archive"
    archive.mkdir(parents=True)
    hub(sync)
    twin = sync.github.issue(WORK, "Fold accents", status="Todo")
    sync.github.item(SPEC, twin)
    file = sf.thing([("state", "todo"), ("twin", twin)], "Fold accents", None)
    (archive / "fold.md").write_text(file)
    sync.registered(NAME, files_config(folder, archive))
    old, new = str(archive / "fold.md"), str(folder / "1-fold-accents.md")

    shown = sync.run(tmp_path, "gh", "sync", "plan", "-j", NAME)
    found = report(sync, tmp_path)

    assert [(one["local"], one["github"], one["where"]) for one in json.loads(shown.out)["steps"] if one["step"] == "move"] == [(old, twin, new)]
    assert membership(found) == ([], [{"local": new, "github": twin, "attribute": "projects", "from": False, "to": True}])
    assert (sorted(str(path) for path in folder.rglob("*.md")), Path(new).read_text()) == ([new], file)
    assert next(one for one in steps() if one[0] == "move") == ("move", new, twin, new, ["begun", "done"])
    kept = syncdb.Db().pairs(f"files:{folder}/*.md|{archive}")
    assert [(one.local, one.twin, one.archived_from, one.base[FILES_SLOT]) for one in kept] == [(new, twin, None, Base(True, True))]
    assert (found["status"], found["failures"], membership(report(sync, tmp_path))) == (0, [], ([], []))


def test_a_file_whose_name_a_file_of_the_archive_has_is_not_moved_there(sync, isolated, tmp_path):
    """Rules 766 and 706: a file is moved into the archive under its own name, and the sync writes over no file. So
    of two files of one name, which a pattern with a wildcard for a folder can match, the second whose twin is
    taken out is not moved: its step has failed, the failure stays an open item and is not tried again, and both
    files are as they were. Once that file has another name, the next sync run moves it."""
    root, archive = tmp_path / "work", tmp_path / "archive"
    for name, title in (("a", "Fold accents"), ("b", "Sort by date")):
        (root / name).mkdir(parents=True)
        (root / name / "todo.md").write_text(sf.thing([("state", "todo")], title, None))
    hub(sync)
    sync.registered(NAME, files_config(root / "a", archive, f"{root}/*/*.md"))
    report(sync, tmp_path)
    first, second = f"{WORK}#1", f"{WORK}#2"
    kept = (root / "b" / "todo.md").read_text()
    archived(sync, first, True)
    archived(sync, second, True)

    taken = report(sync, tmp_path, status=(3,))
    again = report(sync, tmp_path, status=(3,))
    left = {str(found.relative_to(tmp_path)): found.read_text() for found in tmp_path.rglob("*.md")}
    os.rename(root / "b" / "todo.md", root / "b" / "sort.md")
    mended = report(sync, tmp_path)

    assert membership(taken) == ([], [{"local": str(archive / "todo.md"), "github": first, "attribute": "projects", "from": True, "to": False}])
    assert [(one["local"], one["github"], one["attribute"], one["step"]) for one in taken["failures"]] == [(str(root / "b" / "todo.md"), second, "projects", "move")]
    assert f"{archive / 'todo.md'} is there already, and the GitHub sync writes over no file" in taken["failures"][0]["answer"]
    assert (again["failures"], [(one["kind"], one["local"], one["attribute"]) for one in again["open_items"]], membership(again)) == ([], [("failure", str(root / "b" / "todo.md"), "projects")], ([], []))
    assert (sorted(left), left["work/b/todo.md"], (archive / "sort.md").read_text()) == (["archive/todo.md", "work/b/todo.md"], kept, kept)
    assert membership(mended) == ([], [{"local": str(archive / "sort.md"), "github": second, "attribute": "projects", "from": True, "to": False}])
    assert (mended["status"], mended["open_items"], sorted(found.name for found in archive.iterdir()), held(sync)) == (0, [], ["sort.md", "todo.md"], {first: True, second: True})


def test_a_product_sync_reads_and_writes_no_project(sync, isolated, tmp_path):
    """Rule 768: a product sync writes no projects: it sends no request about a GitHub Project and changes no board,
    whatever boards its issues stand on and whatever GitHub Projects hold their twins."""
    hub(sync)
    arriving = sync.github.issue(WORK, "From work", status="Todo")
    sync.github.item(SPEC, arriving)
    store = seeded(isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    sync.registered("work", gs.coduck_config())

    found = report(sync, tmp_path, name="work")
    edited(store, {BOARD_FILE: board()})
    again = report(sync, tmp_path, name="work")

    assert (len(found["created"]["github"]), len(found["created"]["local"])) == (1, 1)
    assert (membership(found), membership(again)) == (([], []), ([], []))
    assert ops(sync, 0, "project", "items", "items-of", *ITEM_WRITES) == []
    assert (sf.file_at(store, BOARD_FILE), held(sync)) == (board(), {arriving: False})


def test_a_project_sync_that_leaves_projects_out_puts_new_issues_in_and_carries_no_taking_out(sync, isolated, tmp_path):
    """Rule 769: a project sync whose fields leave projects out still pairs the issues of its two projects, and puts
    a new issue into the project of the other side: a new twin into the GitHub Project and a new local issue onto
    the board. It carries no taking out: an issue taken off the board keeps its twin in the GitHub Project, and a
    twin taken out there leaves its issue on the board."""
    hub(sync)
    arriving = sync.github.issue(WORK, "From work", status="Todo")
    sync.github.item(SPEC, arriving)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date")}, ("1-fold-accents", "2-sort-by-date"), config=project_config('[sync]\nexcluded_fields = ["projects"]\n'))

    found = report(sync, tmp_path)
    first, second = f"{WORK}#2", f"{WORK}#3"
    new = found["created"]["local"][0]["local"]
    edited(store, {BOARD_FILE: board("2-sort-by-date", new)})
    archived(sync, second, True)
    asked = len(sync.github.requests())
    again = report(sync, tmp_path)

    assert ([one["github"] for one in found["created"]["github"]], found["created"]["local"]) == ([first, second], [{"local": new, "github": arriving, "where": ONE}])
    assert (membership(found), membership(again)) == (([], []), ([], []))
    assert (sf.file_at(store, BOARD_FILE), held(sync), ops(sync, asked, *ITEM_WRITES)) == (board("2-sort-by-date", new), {arriving: False, first: False, second: True}, [])
    held_pair = pair_of("1-fold-accents")
    assert held_pair is not None and sorted(held_pair.base) == ["assignees", "labels", "milestone", "state", "text", "title"]


def test_a_pair_made_by_hand_with_one_issue_in_the_project_is_put_in_on_both_sides(sync, isolated, tmp_path):
    """Rule 770: a pair that the user made by writing the twin field, with the local issue on the board and its twin
    no item, or with the twin an item and the local issue off the board, is put into the project on the side that
    is out when the project sync merges it for the first time."""
    hub(sync)
    outside = sync.github.issue(WORK, "Fold accents", status="Todo")
    inside = sync.github.issue(NOTES, "Sort by date", status="Todo")
    sync.github.item(SPEC, inside)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", twin=outside), "2-sort-by-date": issue("Sort by date", twin=inside)}, ("1-fold-accents",))

    found = report(sync, tmp_path)

    assert membership(found) == (
        [{"local": "1-fold-accents", "github": outside, "attribute": "projects", "from": False, "to": True}],
        [{"local": "2-sort-by-date", "github": inside, "attribute": "projects", "from": False, "to": True}],
    )
    assert (sf.file_at(store, BOARD_FILE), held(sync)) == (board("1-fold-accents", "2-sort-by-date"), {inside: False, outside: False})
    assert (found["created"], found["conflicts"], [(one["local"], one["github"]) for one in found["edits"]]) == ({"local": [], "github": []}, [], [("1-fold-accents", outside), ("2-sort-by-date", inside)])


@pytest.mark.parametrize("left", [False, True], ids=["a proposed issue on the board", "a pair that left the project and whose item is restored"])
def test_a_twin_that_was_transferred_is_followed_and_gets_no_second_local_issue(sync, isolated, tmp_path, left):
    """Rules 662 and 688, for a project sync: an issue that is transferred to another repository stays an item of
    the GitHub Project, by the address it has then, which no twin field names. A look knows it again by its node
    id, which the database keeps, with no request: the twin field follows the twin, and the twin gets no second
    local issue. That holds where no read by number asks for the twin, since its local issue is in no sync set: one
    that is proposed and stands on the board, and one that left the project with its twin, whose item a colleague
    restores after the transfer, so that the issue is put back onto the board."""
    hub(sync)
    twin = sync.github.issue(WORK, "Fold accents", status="Todo" if left else "Draft")
    sync.github.item(SPEC, twin)
    file = issue("Fold accents", "todo" if left else "proposed", twin=twin)
    store = started(sync, isolated, {"1-fold-accents": file}, ("1-fold-accents",))
    report(sync, tmp_path)
    if left:
        edited(store, {BOARD_FILE: board()})
        archived(sync, twin, True)
        report(sync, tmp_path)

    moved = sync.github.transfer(twin, NOTES)
    if left:
        archived(sync, moved, False)
    asked = len(sync.github.requests())
    found = report(sync, tmp_path)

    assert (found["created"], found["moved"]) == ({"local": [], "github": []}, [{"local": "1-fold-accents", "from": twin, "to": moved}])
    assert membership(found) == ([], [{"local": "1-fold-accents", "github": moved, "attribute": "projects", "from": False, "to": True}] if left else [])
    assert [name for name in sf.files_at(store) if name.startswith("issues/")] == ["issues/1-fold-accents.md"]
    assert (sf.file_at(store, "issues/1-fold-accents.md"), sf.file_at(store, BOARD_FILE)) == (file.replace(twin, moved), board("1-fold-accents"))
    held_pair = pair_of("1-fold-accents")
    assert held_pair is not None and (held_pair.twin, held_pair.base[SLOT]) == (moved, Base(True, True))
    assert (held(sync), ops(sync, asked, "issue", *ITEM_WRITES), syncdb.Db().remote(twin)) == ({moved: False}, ["issue", "issue"], None)
    again = report(sync, tmp_path)
    assert (found["status"], again["status"], again["created"], again["moved"]) == (0, 0, {"local": [], "github": []}, [])


def test_pull_requests_and_drafts_of_the_github_project_are_left_out_with_no_report(sync, isolated, tmp_path):
    """Rule 771: a pull request and a draft among the items of the GitHub Project get no local issue, and neither
    the plan nor the report of a sync run names them. The same holds for a redacted item, which is what GitHub
    gives of an item whose content the login may not read, with no content: the items that the login sees are the
    set."""
    hub(sync)
    pull = sync.github.pull_request(WORK)
    sync.github.item(SPEC, pull)
    sync.github.draft(SPEC)
    sync.github.redacted(SPEC)
    store = started(sync, isolated, {}, ())

    planned = sync.run(tmp_path, "gh", "sync", "plan", "-j", NAME)
    found = report(sync, tmp_path)

    plan = json.loads(planned.out)
    assert (planned.status, plan["sets"]["gh"], plan["steps"]) == (0, [], [])
    assert {key: value for key, value in found.items() if key not in ("format", "config", "run", "status", "folder", "creates_left")} == {key: {"local": [], "github": []} if key == "created" else [] for key in found if key not in ("format", "config", "run", "status", "folder", "creates_left")}
    assert (sf.file_at(store, BOARD_FILE), ops(sync, 0, "issue")) == (board(), [])
    assert pull not in planned.out + json.dumps(found)
    assert (found["status"], [one["kind"] for one in sync.github.items_of(SPEC)]) == (0, ["PULL_REQUEST", "DRAFT_ISSUE", "REDACTED"])


def test_a_look_with_no_filter_reads_the_whole_list_of_items_and_by_number_only_an_issue_whose_update_time_moved(sync, isolated, tmp_path):
    """Rules 772 and 863: every look of a project sync whose filters name nothing that the list of items can be
    asked with reads the whole list of the items of its GitHub Project. It then reads by its number each issue of
    that list whose update time is not the one the sync last read it with, and no other: a sync run after which
    nothing changed on GitHub reads none, and one after a colleague changed one issue reads that one. What a look
    asks where a filter can be sent is in tests/oracle/test_gh_sync_project_looks.py."""
    hub(sync)
    first = sync.github.issue(WORK, "From work", status="Todo")
    second = sync.github.issue(NOTES, "From notes", status="Todo")
    for address in (first, second):
        sync.github.item(SPEC, address)
    store = started(sync, isolated, {}, ())
    asked = len(sync.github.requests())

    found = report(sync, tmp_path)
    reads = [(one.op, one.address) for one in sync.github.requests()[asked:] if one.op in ("items", "issue")]
    asked = len(sync.github.requests())
    nothing = report(sync, tmp_path)
    quiet = [(one.op, one.address) for one in sync.github.requests()[asked:] if one.op in ("items", "issue")]
    sync.github.edit(second, title="From notes, renamed")
    asked = len(sync.github.requests())
    changed = report(sync, tmp_path)
    after = [(one.op, one.address) for one in sync.github.requests()[asked:] if one.op in ("items", "issue")]

    new = {one["github"]: one["local"] for one in found["created"]["local"]}
    assert sorted(new) == [second, first]
    assert reads[:3] == [("items", None), ("issue", first), ("issue", second)] and ("issue", first) not in reads[3:] and ("issue", second) not in reads[3:]
    assert (quiet, nothing["pulled"]) == ([("items", None)], [])
    assert after[:2] == [("items", None), ("issue", second)] and ("issue", first) not in after
    assert [(one["local"], one["attribute"], one["to"]) for one in changed["pulled"]] == [(new[second], "title", "From notes, renamed")]
    assert sf.file_at(store, f"issues/{new[second]}.md") == issue("From notes, renamed", twin=second)


def test_a_product_sync_whose_github_filter_names_projects_reads_the_items_of_each(sync, isolated, tmp_path):
    """Rule 775: a product sync whose GitHub filter names GitHub Projects reads the whole list of the items of each
    of them at every look, since the list of the issues of a repository does not say which GitHub Projects an issue
    is in, and has in its sync set the issues of its repository that the filter passes: with any, those that are an
    item of one of them. It writes nothing to a GitHub Project."""
    hub(sync)
    sync.github.project(OTHER_SPEC, "Another project")
    in_first, in_other, in_none, elsewhere = sync.github.issue(WORK, "In the first"), sync.github.issue(WORK, "In the other"), sync.github.issue(WORK, "In none"), sync.github.issue(NOTES, "Of another repository")
    sync.github.item(SPEC, in_first)
    sync.github.item(SPEC, elsewhere)
    sync.github.item(OTHER_SPEC, in_other)
    store = seeded(isolated, {}, ())
    sync.registered("work", gs.coduck_config(more=f'[product.github.filters]\nprojects = {{ any = ["{SPEC}", "{OTHER_SPEC}"] }}\n'))
    asked = len(sync.github.requests())

    found = report(sync, tmp_path, name="work")

    assert sorted(one["github"] for one in found["created"]["local"]) == [in_first, in_other]
    assert in_none not in json.dumps(found)
    assert ops(sync, asked, "items")[:2] == ["items", "items"] and ops(sync, asked, *ITEM_WRITES) == []
    assert (sf.file_at(store, BOARD_FILE), held(sync), held(sync, OTHER_SPEC)) == (board(), {in_first: False, elsewhere: False}, {in_other: False})


def test_a_product_sync_reads_the_items_of_the_github_projects_of_its_filter_at_every_look(sync, isolated, tmp_path):
    """Rule 775: every look of a product sync whose GitHub filter names GitHub Projects reads the whole list of the
    items of each, and takes the GitHub Projects of an issue from those lists alone, never from what the database
    kept. So an issue that a colleague puts into one of them, which moves no update time and so is in no list of
    the issues that changed, is in the sync set at the next look, and one whose item is archived is out of it."""
    hub(sync)
    sync.github.project(OTHER_SPEC, "Another project")
    in_first, in_none = sync.github.issue(WORK, "In the first"), sync.github.issue(WORK, "In none")
    sync.github.item(SPEC, in_first)
    seeded(isolated, {}, ())
    sync.registered("work", gs.coduck_config(more=f'[product.github.filters]\nprojects = {{ any = ["{SPEC}", "{OTHER_SPEC}"] }}\n'))
    report(sync, tmp_path, name="work")
    updated = sync.github.state_of(in_none)["updated_at"]

    sync.github.item(OTHER_SPEC, in_none)
    asked = len(sync.github.requests())
    put_in = report(sync, tmp_path, name="work")
    second = ops(sync, asked, "items")
    archived(sync, in_first, True)
    asked = len(sync.github.requests())
    planned = sync.run(tmp_path, "gh", "sync", "plan", "-j", "work")

    assert [one["github"] for one in put_in["created"]["local"]] == [in_none]
    assert (second[:2], sync.github.state_of(in_none)["updated_at"]) == (["items", "items"], updated)
    assert (planned.status, json.loads(planned.out)["sets"]["gh"], ops(sync, asked, "items")) == (0, [{"github": in_none}], ["items", "items"])
    assert ops(sync, 0, *ITEM_WRITES) == []


@pytest.mark.parametrize("when", ["before", "after"])
@pytest.mark.parametrize("write", ITEM_WRITES)
def test_a_write_to_the_github_project_that_was_cut_off_is_made_once(sync, isolated, tmp_path, write, when):
    """Rule 776: a sync run that is killed at a request that adds, archives or restores an item, before the request
    reached GitHub or after GitHub took it, leaves an open step. The next sync run reads whether the twin is an item
    of the GitHub Project and takes the step only where that is not yet as the first entry of the step says: the
    request reaches GitHub once, the step ends done, and the sync base says what both sides hold."""
    hub(sync)
    twin = sync.github.issue(WORK, "Fold accents", status="Todo")
    made = sync.github.item(SPEC, twin, archived=True) if write == "unarchive-item" else sync.github.item(SPEC, twin) if write == "archive-item" else None
    on_board = () if write == "archive-item" else ("1-fold-accents",)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", twin=twin)}, ("1-fold-accents",) if write == "archive-item" else ())
    if write == "archive-item":
        report(sync, tmp_path)
    edited(store, {BOARD_FILE: board(*on_board)})
    word, inside = ("take-out", False) if write == "archive-item" else ("put-in", True)

    cut_off(sync, tmp_path, write, when)
    left = (steps()[-1], len(ops(sync, 0, write)), held(sync).get(twin))
    found = report(sync, tmp_path)

    assert left == ((word, "1-fold-accents", twin, SPEC, ["begun"]), 1 if when == "after" else 0, (not inside) if when == "after" else {"add-item": None, "archive-item": False, "unarchive-item": True}[write])
    assert (len(ops(sync, 0, write)), ops(sync, 0, *(one for one in ITEM_WRITES if one != write))) == (1, [])
    assert held(sync) == {twin: not inside}
    assert made is None or item_of(sync, twin)["id"] == made
    assert next(results for one, _, _, where, results in reversed(steps()) if (one, where) == (word, SPEC)) == ["begun", "done"]
    assert membership(found) == ([{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": not inside, "to": inside}], [])
    held_pair = pair_of("1-fold-accents")
    assert held_pair is not None and held_pair.base[SLOT] == Base(inside, inside)
    assert (found["status"], found["failures"], membership(report(sync, tmp_path))) == (0, [], ([], []))


def test_an_open_step_of_the_project_is_not_taken_once_its_issue_names_the_twin_no_more(sync, isolated, tmp_path):
    """Rules 776 and 657: the twin field is the truth, also for a step of the project that an earlier sync run began
    and did not complete. Where the user emptied the twin field of its local issue since, the next sync run does
    not take the step: the item of the issue on GitHub stays as it is, the step is ended as failed by an entry of
    that sync run, which is no failure of it, as for every step that an earlier sync run began and that never
    happened, and the pairs cache keeps no pair that no field names."""
    hub(sync)
    twin = sync.github.issue(WORK, "Fold accents", status="Todo")
    sync.github.item(SPEC, twin)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", twin=twin)}, ("1-fold-accents",))
    report(sync, tmp_path)
    edited(store, {BOARD_FILE: board()})
    cut_off(sync, tmp_path, "archive-item", "before")
    left = steps()[-1]
    edited(store, {"issues/1-fold-accents.md": issue("Fold accents")})
    asked = len(sync.github.requests())

    found = report(sync, tmp_path)

    assert left == ("take-out", "1-fold-accents", twin, SPEC, ["begun"])
    assert (ops(sync, asked, "items-of", *ITEM_WRITES), held(sync)) == ([], {twin: False})
    assert next(one for one in steps() if one[0] == "take-out") == ("take-out", "1-fold-accents", twin, SPEC, ["begun", "failed"])
    ended = [entry for entry in syncdb.Db().log(NAME) if entry["step"] == "take-out"][-1]
    assert (ended["run"], found["failures"]) == (found["run"], [])
    assert "its local issue is gone or names another twin by now" in ended["answer"]
    assert (found["dropped"], pair_of("1-fold-accents")) == ([{"local": "1-fold-accents", "github": twin, "why": "unpaired"}], None)


@pytest.mark.parametrize("answered", [True, False], ids=["the plan's step gets an answer", "no request of the sync run gets an answer"])
def test_an_open_step_of_the_project_that_cannot_be_finished_is_under_the_sync_run_that_took_it_up(sync, isolated, tmp_path, answered):
    """Rules 776, 742 and 824: a sync run that finds an open step of the project and gets no answer where it reads
    the items of the twin leaves the step open, with an entry of its own, and its plan takes the step up under the
    same number. Where that request is answered, the step is done and the sync run reports the write as its own;
    where it is not, the step stays open, and the sync run names it as a failure and ends with 1, as for every step
    of an earlier sync run that it could not finish. The next sync run finishes it, and the request that archives
    the item reaches GitHub once."""
    hub(sync)
    twin = sync.github.issue(WORK, "Fold accents", status="Todo")
    sync.github.item(SPEC, twin)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", twin=twin)}, ("1-fold-accents",))
    report(sync, tmp_path)
    edited(store, {BOARD_FILE: board()})
    cut_off(sync, tmp_path, "archive-item", "before")
    sync.github.refuse("items-of", 0, "error connecting to api.github.com", times=syncrun.TRIES * (1 if answered else 2))

    found = report(sync, tmp_path, status=(0,) if answered else (1,))
    said = [(entry["run"], entry["result"]) for entry in syncdb.Db().log(NAME) if entry["step"] == "take-out"]
    later = report(sync, tmp_path)

    took, cut = found["run"], found["run"] - 1
    written = ([{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": True, "to": False}], [])
    named = [(one["local"], one["github"], one["attribute"], one["step"]) for one in found["failures"]]
    assert said == [(cut, "begun"), (took, "begun"), (took, "done" if answered else "begun")]
    assert (membership(found), named) == ((written, []) if answered else (([], []), [("1-fold-accents", twin, "projects", "take-out")]))
    assert answered or "error connecting to api.github.com" in found["failures"][0]["answer"]
    assert (membership(later), later["failures"]) == ((([], []), []) if answered else (written, []))
    assert (len(ops(sync, 0, "archive-item")), held(sync)) == (1, {twin: True})
    assert [results[-1] for word, _, _, _, results in steps() if word == "take-out"] == ["done"]
    held_pair = pair_of("1-fold-accents")
    assert held_pair is not None and held_pair.base[SLOT] == Base(False, False)


def test_a_step_of_the_project_that_could_not_be_finished_twice_alike_is_under_the_sync_run_that_ends_it(sync, isolated, tmp_path):
    """Rules 776 and 824: a sync run that cannot finish an open step of the project says so in an entry of its own,
    once for each cause: the next sync run, which gets no answer where it reads the items of the twin as the one
    before did not, adds no entry for that. Its plan takes the step up under its number, and where the request is
    answered then, the step is done under that sync run, which reports the write as its own and ends with 0: every
    entry that a sync run writes for a step holds that sync run."""
    hub(sync)
    twin = sync.github.issue(WORK, "Fold accents", status="Todo")
    sync.github.item(SPEC, twin)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", twin=twin)}, ("1-fold-accents",))
    report(sync, tmp_path)
    edited(store, {BOARD_FILE: board()})
    cut_off(sync, tmp_path, "archive-item", "before")
    sync.github.refuse("items-of", 0, "error connecting to api.github.com", times=syncrun.TRIES * 3)

    first = report(sync, tmp_path, status=(1,))
    second = report(sync, tmp_path)

    said = [(entry["run"], entry["result"], entry["answer"] is None) for entry in syncdb.Db().log(NAME) if entry["step"] == "take-out"]
    written = ([{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": True, "to": False}], [])
    assert said == [(first["run"] - 1, "begun", True), (first["run"], "begun", False), (first["run"], "begun", False), (second["run"], "done", True)]
    assert ([(one["local"], one["step"]) for one in first["failures"]], membership(first)) == ([("1-fold-accents", "take-out")], ([], []))
    assert (membership(second), second["failures"], second["status"]) == (written, [], 0)
    assert (len(ops(sync, 0, "archive-item")), held(sync)) == (1, {twin: True})


@pytest.mark.parametrize("when", ["before", "after"])
def test_a_create_that_stopped_before_its_twin_was_put_into_the_github_project_is_finished(sync, isolated, tmp_path, when):
    """Rules 774 and 739: a new twin is created and then put into the GitHub Project, by two requests. A sync run
    that is killed at the second, before it reached GitHub or after GitHub took it, leaves the step of the create
    open, with the twin field written. The next sync run finishes it before its plan: it creates no second twin,
    puts the twin into the GitHub Project where it is no item of it yet, and commits the pair."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    twin = f"{WORK}#1"

    cut_off(sync, tmp_path, "add-item", when)
    left = (steps(), sf.file_at(store, "issues/1-fold-accents.md"), pair_of("1-fold-accents"), held(sync))
    found = report(sync, tmp_path)

    assert left == ([("create-github", "1-fold-accents", twin, WORK, ["begun", "answered"])], issue("Fold accents", twin=twin), None, {twin: False} if when == "after" else {})
    assert (ops(sync, 0, "create", *ITEM_WRITES), held(sync)) == (["create", "add-item"], {twin: False})
    assert steps()[0] == ("create-github", "1-fold-accents", twin, WORK, ["begun", "answered", "done"])
    assert found["created"]["github"] == [{"local": "1-fold-accents", "github": twin, "where": WORK}]
    held_pair = pair_of("1-fold-accents")
    assert held_pair is not None and held_pair.base[SLOT] == Base(True, True)
    assert (found["status"], found["failures"], sync.github.state_of(twin)["status"], membership(report(sync, tmp_path))) == (0, [], "Todo", ([], []))


@pytest.mark.parametrize("create", ["create-github", "create-local"])
def test_finishing_a_create_leaves_an_item_that_was_archived_since_as_it_is(sync, isolated, tmp_path, create):
    """Rules 774, 765 and 773: a sync run that finishes a create which an earlier one began puts the twin into the
    GitHub Project only where the GitHub Project holds no item of it yet. Where a colleague archived its item since,
    whether the earlier sync run put the new twin in or the twin was an item when it got its local issue, the item
    is not restored: the pair is committed as in on both sides, so that the plan that follows reads the twin as
    taken out and takes the local issue off the board."""
    if create == "create-github":
        store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
        twin = f"{WORK}#1"
        cut_off(sync, tmp_path, "add-item", "after")
    else:
        hub(sync)
        twin = sync.github.issue(WORK, "Fold accents", status="Todo")
        sync.github.item(SPEC, twin)
        store = started(sync, isolated, {}, ())
        cut_at_store(sync, tmp_path, "create", "after")
    left = (steps(), sf.file_at(store, BOARD_FILE), pair_of("1-fold-accents"), held(sync))
    archived(sync, twin, True)
    asked = len(sync.github.requests())

    found = report(sync, tmp_path)

    assert left == ([(create, "1-fold-accents" if create == "create-github" else None, twin, WORK if create == "create-github" else ONE, ["begun", "answered"] if create == "create-github" else ["begun"])], board("1-fold-accents"), None, {twin: False})
    assert (ops(sync, asked, *ITEM_WRITES), held(sync)) == ([], {twin: True})
    assert steps()[0][::4] == (create, ["begun", "answered", "done"] if create == "create-github" else ["begun", "done"])
    assert membership(found) == ([], [{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": True, "to": False}])
    assert (sf.file_at(store, BOARD_FILE), sf.file_at(store, "issues/1-fold-accents.md")) == (board(), issue("Fold accents", twin=twin))
    held_pair = pair_of("1-fold-accents")
    assert held_pair is not None and held_pair.base[SLOT] == Base(False, False)
    assert (found["status"], found["failures"], membership(report(sync, tmp_path))) == (0, [], ([], []))


def test_a_sync_run_is_refused_where_a_project_it_names_is_gone_or_cannot_be_read(sync, isolated, tmp_path):
    """Rule 731, for a project sync: a sync run and a plan are refused, with nothing written, where the project in
    CoDuck is not there any more or its file cannot be read, so that its board is not known, and where gh cannot
    read the GitHub Project."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    asked = len(sync.github.requests())

    edited(store, {BOARD_FILE: "# A project with no header\n"})
    unreadable = [sf.outcome(run(sync, tmp_path, "-y")), sf.outcome(sync.run(tmp_path, "gh", "sync", "plan", NAME))]
    edited(store, {BOARD_FILE: None})
    gone = sf.outcome(run(sync, tmp_path, "-y"))
    edited(store, {BOARD_FILE: board("1-fold-accents")})
    local = len(sync.github.requests()) - asked
    with sync.github.changing() as kept:
        del kept["projects"][SPEC]
    unreached = sf.outcome(run(sync, tmp_path, "-y"))

    assert unreadable == [(1, "", f"coduck: the project {PROJECT} cannot be read, so the GitHub sync does not know its board; coduck state problems says what is wrong with its file\n")] * 2
    assert gone == (1, "", f"coduck: the project {PROJECT}, which the sync config {NAME} names, is not there any more\n")
    assert unreached == (1, "", f"coduck: gh cannot reach {SPEC} on GitHub, which answered 404: Could not resolve to a ProjectV2 with the number 7.\n")
    assert (local, sync.github.holds()["issues"], sf.file_at(store, "issues/1-fold-accents.md")) == (0, {}, issue("Fold accents"))


@pytest.mark.parametrize("when", ["before", "after"])
@pytest.mark.parametrize("inside", [True, False], ids=["onto the board", "off the board"])
def test_a_change_of_the_board_that_was_cut_off_is_made_once(sync, isolated, tmp_path, inside, when):
    """Rule 776: a sync run that is killed where it puts an issue onto the board or takes it off, before the board
    changed or after, leaves an open step. The next sync run reads the board and takes the step only where the board
    is not yet as the first entry of the step says: the board changes by one commit."""
    hub(sync)
    twin = sync.github.issue(WORK, "Fold accents", status="Todo")
    sync.github.item(SPEC, twin, archived=inside)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", twin=twin)}, () if inside else ("1-fold-accents",))
    report(sync, tmp_path)
    archived(sync, twin, not inside)
    commits = len(sf.log(store))
    word = "put-in" if inside else "take-out"

    cut_at_store(sync, tmp_path, "put", when)
    left = (steps()[-1], len(sf.log(store)) - commits)
    found = report(sync, tmp_path)

    assert left == ((word, "1-fold-accents", twin, PROJECT, ["begun"]), 1 if when == "after" else 0)
    assert (len(sf.log(store)) - commits, sf.file_at(store, BOARD_FILE)) == (1, board("1-fold-accents") if inside else board())
    assert next(results for one, _, _, where, results in reversed(steps()) if (one, where) == (word, PROJECT)) == ["begun", "done"]
    assert membership(found) == ([], [{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": not inside, "to": inside}])
    held_pair = pair_of("1-fold-accents")
    assert held_pair is not None and held_pair.base[SLOT] == Base(inside, inside)
    assert (found["status"], found["failures"], membership(report(sync, tmp_path)), ops(sync, 0, *ITEM_WRITES)) == (0, [], ([], []), [])


@pytest.mark.parametrize("when", ["before", "after"])
def test_a_move_of_a_file_that_was_cut_off_is_made_once(sync, isolated, tmp_path, when):
    """Rule 776: a sync run that is killed where it moves a file into the archive, before the move or after, leaves
    an open step of a move. The next sync run moves the file where it is still at the old path, and the pairs cache
    then holds the pair under the path in the archive, with the path the file had."""
    folder = tmp_path / "work" / "issues"
    folder.mkdir(parents=True)
    archive = folder / "archive"
    hub(sync)
    twin = sync.github.issue(WORK, "Fold accents", status="Todo")
    sync.github.item(SPEC, twin)
    file = sf.thing([("state", "todo"), ("twin", twin)], "Fold accents", None)
    (folder / "fold.md").write_text(file)
    sync.registered(NAME, files_config(folder, archive))
    report(sync, tmp_path)
    archived(sync, twin, True)
    old, new = str(folder / "fold.md"), str(archive / "fold.md")

    cut_at_store(sync, tmp_path, "put", when)
    left = (steps()[-1], sorted(str(path) for path in folder.rglob("*.md")))
    found = report(sync, tmp_path)

    assert left == (("move", old, twin, new, ["begun"]), [new] if when == "after" else [old])
    assert (sorted(str(path) for path in folder.rglob("*.md")), (archive / "fold.md").read_text()) == ([new], file)
    assert next(results for one, _, _, where, results in reversed(steps()) if (one, where) == ("move", new)) == ["begun", "done"]
    assert membership(found) == ([], [{"local": new, "github": twin, "attribute": "projects", "from": True, "to": False}])
    kept = syncdb.Db().pairs(f"files:{folder}/*.md|{archive}")
    assert [(one.local, one.twin, one.archived_from, one.base[FILES_SLOT]) for one in kept] == [(new, twin, old, Base(False, False))]
    assert (found["status"], found["failures"], membership(report(sync, tmp_path)), ops(sync, 0, *ITEM_WRITES)) == (0, [], ([], []), [])


def test_a_write_to_the_github_project_that_github_refuses_is_a_failure_that_stays(sync, isolated, tmp_path):
    """Rules 765 and 747: where GitHub refuses to put a twin into the GitHub Project, the step has failed: the sync
    run ends with 3, the failure is an open item, and no later sync run tries it again while neither side changed.
    The pair itself goes on syncing."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    twin = f"{WORK}#1"
    with sync.github.changing() as kept:
        kept["projects"][SPEC]["can_update"] = False

    found = report(sync, tmp_path, status=(3,))
    asked = len(sync.github.requests())
    again = report(sync, tmp_path, status=(3,))
    with sync.github.changing() as kept:
        kept["projects"][SPEC]["can_update"] = True
    edited(store, {BOARD_FILE: board(), "issues/1-fold-accents.md": issue("Fold all accents", twin=twin)})
    edited(store, {BOARD_FILE: board("1-fold-accents")})
    mended = report(sync, tmp_path, status=(3,))

    assert found["created"]["github"] == [{"local": "1-fold-accents", "github": twin, "where": WORK}]
    assert [(one["local"], one["github"], one["attribute"], one["step"]) for one in found["failures"]] == [("1-fold-accents", twin, "projects", "put-in")]
    assert "does not have permission to update this project" in found["failures"][0]["answer"]
    assert [(one["kind"], one["local"], one["github"], one["attribute"]) for one in found["open_items"]] == [("failure", "1-fold-accents", twin, "projects")]
    assert (ops(sync, asked, *ITEM_WRITES), again["failures"], [(one["kind"], one["attribute"]) for one in again["open_items"]]) == ([], [], [("failure", "projects")])
    assert ([(one["attribute"], one["to"]) for one in mended["pushed"]], sync.github.state_of(twin)["title"]) == ([("title", "Fold all accents")], "Fold all accents")
    assert held(sync) == {}


@pytest.mark.parametrize("side", ["the board", "the GitHub Project"])
def test_a_refused_step_of_the_project_is_tried_again_once_a_side_changed(sync, isolated, tmp_path, side):
    """Rule 747, for a step of the project: a failure that stays is kept with whether each of the two issues was in
    the project, and is gone once either is another. Where the issue is taken off the board, the failure is no open
    item any more and nothing is sent, and once the issue is put back the twin is put into the GitHub Project, by
    one request. Where a colleague puts the twin in, both are in, and the sync base says so with no write."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    twin = f"{WORK}#1"
    with sync.github.changing() as kept:
        kept["projects"][SPEC]["can_update"] = False
    report(sync, tmp_path, status=(3,))
    with sync.github.changing() as kept:
        kept["projects"][SPEC]["can_update"] = True
    asked = len(sync.github.requests())

    stays = report(sync, tmp_path, status=(3,))
    if side == "the board":
        edited(store, {BOARD_FILE: board()})
        off = report(sync, tmp_path)
        between = (off["open_items"], off["failures"], ops(sync, asked, *ITEM_WRITES), syncdb.Db().failures("coduck:default"))
        edited(store, {BOARD_FILE: board("1-fold-accents")})
    else:
        sync.github.item(SPEC, twin)
        between = ([], [], [], [])
    mended = report(sync, tmp_path)

    assert ([(one["kind"], one["attribute"]) for one in stays["open_items"]], between) == ([("failure", "projects")], ([], [], [], []))
    assert membership(mended) == ([{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": False, "to": True}] if side == "the board" else [], [])
    assert ops(sync, asked, *ITEM_WRITES) == (["add-item"] if side == "the board" else [])
    held_pair = pair_of("1-fold-accents")
    assert held_pair is not None and held_pair.base[SLOT] == Base(True, True)
    assert (mended["status"], mended["failures"], mended["open_items"], held(sync), syncdb.Db().failures("coduck:default")) == (0, [], [], {twin: False}, [])


@pytest.mark.parametrize("named", [(), ("projects",)], ids=["the issue", "its projects"])
def test_retry_makes_the_next_sync_run_take_a_refused_step_of_the_project_again(sync, isolated, tmp_path, named):
    """Rules 747 and 760, for a step of the project: after coduck gh sync retry of the issue, or of its sync
    attribute projects, the next sync run of the project sync takes the step that GitHub refused again, with
    neither side changed. retry and the sync log name the failure by its sync attribute, projects, and not by the
    two projects that the database keeps it under. The try is that of the project sync whose step failed: a sync
    run of another sync config of the same state repository, here a product sync, leaves it waiting and names
    nothing. And the try leaves no failure, no open item and no choice behind."""
    started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    twin = f"{WORK}#1"
    with sync.github.changing() as kept:
        kept["projects"][SPEC]["can_update"] = False
    report(sync, tmp_path, status=(3,))
    with sync.github.changing() as kept:
        kept["projects"][SPEC]["can_update"] = True
    stays = report(sync, tmp_path, status=(3,))
    sync.registered("product", gs.coduck_config())
    asked = len(sync.github.requests())

    said = sync.run(tmp_path, "gh", "sync", "retry", "1-fold-accents", *named)
    other = report(sync, tmp_path, name="product")
    waiting = [(one["local"], one["attribute"], one["kind"]) for one in syncdb.Db().waiting("coduck:default")]
    mended = report(sync, tmp_path)

    assert [(one["kind"], one["attribute"]) for one in stays["open_items"]] == [("failure", "projects")]
    assert sf.outcome(said) == (0, "the next sync run tries again what failed for 1-fold-accents: projects\n", "")
    assert (waiting, [entry["step"] for entry in syncdb.Db().log("product") if entry["step"] == "retry"]) == ([("1-fold-accents", "projects", "retry")], [])
    assert (other["pushed"], other["pulled"], other["failures"]) == ([], [], [])
    assert membership(mended) == ([{"local": "1-fold-accents", "github": twin, "attribute": "projects", "from": False, "to": True}], [])
    assert ops(sync, asked, *ITEM_WRITES) == ["add-item"]
    assert [(entry["run"], entry["local"], entry["attribute"]) for entry in syncdb.Db().log(NAME) if entry["step"] == "retry"] == [(mended["run"], "1-fold-accents", "projects")]
    assert (mended["status"], mended["open_items"], held(sync), syncdb.Db().failures("coduck:default"), syncdb.Db().waiting("coduck:default")) == (0, [], {twin: False}, [], [])


def test_two_project_syncs_keep_their_failures_of_one_issue_apart(sync, isolated, tmp_path):
    """Rules 747 and 765: two project syncs of one state repository each keep the failure of a step of their own
    project for one issue, under their own two projects. Where GitHub refuses both to put the twin of an issue that
    stands on both boards into their GitHub Project, each failure stays: neither sync run sends its request again
    while neither side changed, whichever of the two ran last. And a failure that one of them mends, as where the
    issue leaves its board, leaves that of the other in place."""
    more = {"projects/2-other.md": sf.project("Other", product=ONE, issues=["1-fold-accents"])}
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",), more=more)
    sync.github.project(OTHER_SPEC, "Another project")
    sync.registered("other", project_config(spec=OTHER_SPEC, project="2-other"))
    with sync.github.changing() as kept:
        for spec in (SPEC, OTHER_SPEC):
            kept["projects"][spec]["can_update"] = False

    refused = [report(sync, tmp_path, status=(3,)), report(sync, tmp_path, name="other", status=(3,))]
    asked = len(sync.github.requests())
    again = [report(sync, tmp_path, status=(3,)), report(sync, tmp_path, name="other", status=(3,))]
    kept_twice = [(one["local"], one["attribute"]) for one in syncdb.Db().failures("coduck:default")]
    edited(store, {BOARD_FILE: board()})
    mended = report(sync, tmp_path)
    other = report(sync, tmp_path, name="other", status=(3,))

    assert [[(one["local"], one["attribute"], one["step"]) for one in found["failures"]] for found in refused] == [[("1-fold-accents", "projects", "put-in")]] * 2
    assert [[(one["kind"], one["attribute"]) for one in found["open_items"]] for found in (*again, mended, other)] == [[("failure", "projects")], [("failure", "projects")], [], [("failure", "projects")]]
    assert kept_twice == [("1-fold-accents", f"projects {PROJECT} {SPEC}"), ("1-fold-accents", f"projects 2-other {OTHER_SPEC}")]
    assert [(one["local"], one["attribute"]) for one in syncdb.Db().failures("coduck:default")] == [("1-fold-accents", f"projects 2-other {OTHER_SPEC}")]
    assert (ops(sync, asked, *ITEM_WRITES), held(sync), held(sync, OTHER_SPEC)) == ([], {}, {})


def test_after_a_yes_an_issue_whose_place_on_the_board_changed_since_the_plan_is_skipped(sync, isolated, tmp_path):
    """Rule 732, for a project sync: after a yes at the terminal a sync run writes what its plan showed and no
    more. An issue that the plan would take out of the GitHub Project, since it was taken off the board, and that
    the user put back onto the board before answering, changed since the plan was made: it is skipped and named,
    its twin stays an item, and the next sync run finds nothing to do."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    report(sync, tmp_path)
    twin = f"{WORK}#1"
    edited(store, {BOARD_FILE: board()})
    asked = len(sync.github.requests())

    terminal = Terminal(sync, tmp_path)
    shown = terminal.asked()
    edited(store, {BOARD_FILE: board("1-fold-accents")})
    ended = terminal.answer("y")

    found = json.loads(ended.out)
    assert f"  take out of {SPEC}  1-fold-accents  {twin}" in shown.splitlines()
    assert (ended.status, found["skipped"], membership(found)) == (3, [{"local": "1-fold-accents", "why": "it changed after the plan was made"}], ([], []))
    assert (ops(sync, asked, *ITEM_WRITES), held(sync)) == ([], {twin: False})
    later = report(sync, tmp_path)
    assert (later["status"], membership(later), held(sync)) == (0, ([], []), {twin: False})


# Rule 777: what new checks of a project sync.


def test_new_registers_a_project_sync_and_writes_nothing_to_either_side(sync, isolated, tmp_path):
    """Rules 715 and 777: a project sync is registered once its project is there, gh reads the GitHub Project with a
    login that may change it and that has the scope project, and the repository it creates twins in takes issues of
    that login. Registering writes nothing to either side, and prints what a first sync run would do."""
    hub(sync)
    arriving = sync.github.issue(NOTES, "From notes")
    sync.github.item(SPEC, arriving)
    store = seeded(isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))
    before = (sf.head(store), sync.github.holds())
    file = sync.written(NAME, project_config())

    ran = sync.run(tmp_path, "gh", "sync", "new", NAME, file)

    assert (ran.status, ran.err) == (0, "")
    assert ran.out.splitlines()[0] == f"registered sync config {NAME}: project {PROJECT} in default with {SPEC}"
    assert f"create on GitHub  1-fold-accents  in {WORK}" in ran.out and f"create locally  {arriving}  in {ONE}" in ran.out
    row = next(row for row in syncdb.Db().configs() if row["name"] == NAME)
    assert (row["kind"], row["store"], row["repository"], row["store_key"]) == ("project", "coduck", "default", "coduck:default")
    assert (sf.head(store), sync.github.holds()) == before
    assert [one.op for one in sync.github.requests() if one.method != "GET" and one.op not in ("statuses", "project", "items", "items-of", "update-times")] == []


def refused(sync: gs.Sync, tmp_path: Path, text: str) -> tuple[int, str, str]:
    """What coduck gh sync new answers for a sync config of the text, which it must refuse and not register."""
    ran = sync.run(tmp_path, "gh", "sync", "new", NAME, sync.written(NAME, text))
    assert [row["name"] for row in syncdb.Db().configs()] == []
    return sf.outcome(ran)


def test_new_refuses_a_project_sync_that_names_no_repository_to_create_twins_in(sync, isolated, tmp_path):
    """Rule 777: a project sync must name the repository in which a new twin is made, since a GitHub Project names
    none: one without create_in is refused before either side is read."""
    hub(sync)
    seeded(isolated, {}, ())

    answer = refused(sync, tmp_path, project_config().replace(f'create_in = "{WORK}"\n', ""))

    assert answer == (1, "", "coduck: project.github.create_in is missing\n")
    assert sync.github.requests() == []


@pytest.mark.parametrize("scopes", ["repo", "repo, read:project"])
def test_new_refuses_a_project_sync_where_gh_lacks_the_scope_project(sync, isolated, tmp_path, scopes):
    """Rule 777: a project sync reads and writes a GitHub Project, for which the login of gh needs the scope
    project; the scope that only reads projects is not enough. Where the answers of GitHub name the scopes of the
    login and project is none of them, the sync config is refused, with how to get the scope."""
    hub(sync)
    sync.github.account(scopes=scopes)
    seeded(isolated, {}, ())

    answer = refused(sync, tmp_path, project_config())

    assert answer == (1, "", f"coduck: {gh.LOGIN}, the login of gh, lacks the scope project, which a project sync needs to read and write the GitHub Project {SPEC}; gh auth refresh -s project gives it\n")
    assert ops(sync, 0, "project", "items", *ITEM_WRITES) == []


def test_new_registers_a_project_sync_where_the_answers_of_github_name_no_scopes(sync, isolated, tmp_path):
    """Rule 777: the scope project is asked of a login whose answers name its scopes. One whose answers name none,
    as a token of the kind that has rights and no scopes, is not refused for it: what it may do shows in what GitHub
    answers when the GitHub Project is read, and a project sync whose GitHub Project it reads and may change is
    registered."""
    hub(sync)
    sync.github.account(scopes=None)
    seeded(isolated, {"1-fold-accents": issue("Fold accents")}, ("1-fold-accents",))

    ran = sync.run(tmp_path, "gh", "sync", "new", NAME, sync.written(NAME, project_config()))

    assert (ran.status, ran.err) == (0, "")
    assert ran.out.splitlines()[0] == f"registered sync config {NAME}: project {PROJECT} in default with {SPEC}"
    assert f"create on GitHub  1-fold-accents  in {WORK}" in ran.out
    assert ([row["name"] for row in syncdb.Db().configs()], ops(sync, 0, "project", "items")) == ([NAME], ["project", "project", "items"])


def test_new_refuses_a_project_sync_whose_github_project_the_login_may_not_change(sync, isolated, tmp_path):
    """Rule 777: a project sync puts twins into its GitHub Project and takes them out, so the login of gh must be
    allowed to change it: where GitHub says it may not, the sync config is refused. So is one whose GitHub Project
    gh cannot read, and one whose project in CoDuck is not there, since neither new nor a sync run makes one."""
    sync.github.repo(WORK)
    sync.github.project(SPEC, "Parser rewrite", can_update=False)
    seeded(isolated, {}, ())

    read_only = refused(sync, tmp_path, project_config())
    unknown = refused(sync, tmp_path, project_config(spec="orgs/acme/projects/8"))
    asked = len(sync.github.requests())
    no_project = refused(sync, tmp_path, project_config().replace(PROJECT, "7-nowhere"))

    assert read_only == (1, "", f"coduck: {gh.LOGIN}, the login of gh, may not change the GitHub Project {SPEC}: a project sync puts twins into it and takes them out\n")
    assert unknown == (1, "", "coduck: gh cannot read the GitHub Project orgs/acme/projects/8: GitHub answered 404, Could not resolve to a ProjectV2 with the number 8.; the GitHub sync makes no GitHub Project\n")
    assert no_project == (1, "", "coduck: there is no project 7-nowhere in the state repository default; the GitHub sync makes no project, and coduck project list lists them\n")
    assert sync.github.requests()[asked:] == []


def test_new_checks_that_gh_reads_each_github_project_that_a_github_filter_names(sync, isolated, tmp_path):
    """Rules 775 and 718: a sync config whose GitHub filter names a GitHub Project is refused where gh cannot read
    that project, since every look of its sync runs reads the items of it."""
    hub(sync)
    seeded(isolated, {}, ())

    answer = refused(sync, tmp_path, gs.coduck_config(more='[product.github.filters]\nprojects = { any = ["users/drake/projects/9"] }\n'))

    assert answer == (1, "", "coduck: gh cannot read the GitHub Project users/drake/projects/9: GitHub answered 404, Could not resolve to a ProjectV2 with the number 9.; the GitHub sync makes no GitHub Project\n")
