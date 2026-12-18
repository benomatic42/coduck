"""Rules 655 to 661: the pairs of a sync run of the GitHub sync. A local issue and an issue on GitHub are a pair
exactly when the twin field of the local issue names the issue on GitHub; `syncplan.read_pairs` reads the pairs of one
local issue store from those fields, set against the pairs of that store in the pairs cache, by the seven rows of the
table of the design, whose cases are the table of `tests/syncpaircases.py`; and `syncplan.plan` says what each row
leads to: the edits of the pairs cache, the creates, the merges and the open items. No test here needs a repository,
a database or GitHub: a World made by hand holds everything a plan is made from."""

import copy

import pytest

import syncpaircases as pc
from coduck import syncplan, syncvalues
from syncpaircases import (
    ELSEWHERE,
    FILE,
    NEW_PATH,
    OLD_PATH,
    OTHER_FILE,
    PRODUCT,
    README,
    REPO,
    A,
    B,
    C,
    D,
    G,
    H,
    J,
)

ROWS = (1, 2, 3, 4, 5, 6, 7)


def locals_of(case: pc.Case) -> list[syncplan.Local]:
    return [pc.local(key, twin, issue=issue) for key, twin, issue in case.locals]


def cached_of(case: pc.Case) -> list[syncplan.Cached]:
    return [pc.cached(key, twin, title=(f"base of {key}", f"base of {twin}")) for key, twin in case.cached]


def read(reading: syncplan.Reading) -> dict:
    """A reading in the form of the table: the pairs of the pairs cache by their local issues."""
    return {
        "named_twice": dict(reading.named_twice),
        "known": tuple(reading.known),
        "renamed": dict(reading.renamed),
        "unseen": dict(reading.unseen),
        "unpaired": tuple(pair.local for pair in reading.unpaired),
        "gone": tuple(pair.local for pair in reading.gone),
        "broken": tuple(pair.local for pair in reading.broken),
    }


def expected(case: pc.Case) -> dict:
    return {"named_twice": case.named_twice, "known": case.known, "renamed": case.renamed, "unseen": case.unseen, "unpaired": case.unpaired, "gone": case.gone, "broken": case.broken}


def in_sets(found: syncplan.Sets) -> set[str]:
    return set(found.gh) | set(found.local) | set(found.paired) | set(found.paired.values()) | set(found.missing_remote) | set(found.missing_local)


# The table.


@pytest.mark.parametrize("case", pc.CASES, ids=[case.name for case in pc.CASES])
def test_read_pairs_gives_the_reading_of_each_case_of_the_table(case):
    """Rules 656 to 661: the rows of the table are tried in their order and the first that fits holds. A pair the
    pairs cache knows, and one it holds no more, is the pair as the pairs cache holds it, with its sync base."""
    locals, cached = locals_of(case), cached_of(case)
    by_local = {pair.local: pair for pair in cached}

    reading = syncplan.read_pairs(locals, cached)

    assert read(reading) == expected(case)
    assert all(reading.known[key] is by_local[key] for key in reading.known)
    assert all(pair is by_local[pair.local] for pair in (*reading.unpaired, *reading.gone, *reading.broken))


def test_the_table_has_a_case_of_each_row():
    """Every row of the table of the design has a case, and a case names the rows its reading shows."""
    shows = {
        1: lambda case: case.named_twice,
        2: lambda case: case.known,
        3: lambda case: case.renamed,
        4: lambda case: case.unseen,
        5: lambda case: case.unpaired,
        6: lambda case: case.gone,
        7: lambda case: case.broken,
    }

    assert sorted({row for case in pc.CASES for row in case.rows}) == list(ROWS)
    assert {case.name: case.rows for case in pc.CASES} == {case.name: tuple(row for row in ROWS if shows[row](case)) for case in pc.CASES}
    assert len({case.name for case in pc.CASES}) == len(pc.CASES)


@pytest.mark.parametrize("case", pc.CASES, ids=[case.name for case in pc.CASES])
def test_every_field_and_every_pair_of_the_pairs_cache_is_read_once(case):
    """Every field that names an issue falls under one of rows 1 to 4. Every pair of the pairs cache that rows 2 and 3
    did not take falls under one of rows 5 to 7, but for a pair that holds a twin named twice with a local issue
    whose field names it or that is not there, for which nothing of the pairs cache changes."""
    reading = syncplan.read_pairs(locals_of(case), cached_of(case))
    fields = {key: twin for key, twin, _ in case.locals if twin is not None}
    there = {key for key, _, _ in case.locals}
    twice = {key for keys in reading.named_twice.values() for key in keys}
    by_field = sorted([*(key for key in twice if key in fields), *reading.known, *reading.renamed.values(), *reading.unseen])
    left_alone = [key for key, twin in case.cached if twin in reading.named_twice and (fields.get(key) == twin or key not in there)]
    by_pair = sorted([*reading.known, *reading.renamed, *(pair.local for pair in (*reading.unpaired, *reading.gone, *reading.broken)), *left_alone])

    assert by_field == sorted(fields)
    assert by_pair == sorted(key for key, _ in case.cached)


def after_the_edits(plan: syncplan.Plan) -> list[tuple[object, object]]:
    """The pairs of the pairs cache once a sync run took the edits of a plan in their order and followed each twin
    that moved: each with its local issue and its twin."""
    pairs: list[tuple[object, object]] = [(pair.local, pair.twin) for pair in plan.world.cached]
    for found in plan.steps:
        if found.step == "drop":
            pairs.remove((found.local, found.github))
        elif found.step == "renamed":
            pairs[pairs.index((found.before, found.github))] = (found.local, found.github)
        elif found.step == "found":
            pairs.append((found.local, found.github))
        elif found.step == "follow":
            pairs[pairs.index((found.local, found.before))] = (found.local, found.after)
    return pairs


def holds_each_once(plan: syncplan.Plan) -> bool:
    """Whether the pairs cache holds no local issue and no twin in two pairs once the edits of a plan are taken, and
    no create of the plan is for a local issue or a twin that a pair holds then."""
    pairs = after_the_edits(plan)
    locals, twins = [local for local, _ in pairs], [twin for _, twin in pairs]
    twins_made = {found.local for found in plan.steps if found.step == "create-github"}
    issues_made = {found.github for found in plan.steps if found.step == "create-local"}
    return len(set(locals)) == len(locals) and len(set(twins)) == len(twins) and not twins_made & set(locals) and not issues_made & set(twins)


@pytest.mark.parametrize("case", pc.CASES, ids=[case.name for case in pc.CASES])
def test_the_plan_of_each_case_leaves_no_local_issue_and_no_twin_in_two_pairs(case):
    """The pairs cache holds a local issue once and an issue on GitHub once for a local issue store. With every local
    issue and every twin of a case in a sync set, so that each one without a counterpart gets a create, the edits of
    the plan, the drops, the new paths and the pairs not seen, leave no local issue and no twin in two pairs, and no
    create is for an issue that a pair still holds."""
    locals, cached = locals_of(case), cached_of(case)
    files = any(key.startswith("/") for key in (*(local.key for local in locals), *(pair.local for pair in cached)))
    twins = sorted({local.twin for local in locals if local.twin is not None} | {pair.twin for pair in cached})

    plan = syncplan.plan(pc.world(pc.files_config() if files else pc.coduck_config(), locals, [pc.remote(twin) for twin in twins], cached))

    assert holds_each_once(plan)
    assert read(plan.reading) == expected(case)


@pytest.mark.parametrize("case", pc.CASES, ids=[case.name for case in pc.CASES])
def test_read_pairs_is_a_function_of_what_it_is_given(case):
    """The reading is the same in whatever order the local issues and the pairs come, and reading changes neither."""
    locals, cached = locals_of(case), cached_of(case)
    kept = copy.deepcopy((locals, cached))

    reading = syncplan.read_pairs(locals, cached)
    turned = syncplan.read_pairs(locals[::-1], cached[::-1])

    assert read(turned) == read(reading) == expected(case)
    assert (locals, cached) == kept


# Rule 655.


def test_a_sync_run_plans_for_its_own_local_issue_store_alone():
    """Rule 655: two local issue stores on one machine are to each other as the machines of two users. The plan of a
    World holds no step on a local issue of another store, and an issue on GitHub that a local issue of another store
    names gets a local issue here all the same, as it does there."""
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J)]
    in_coduck = [pc.local(A), pc.local(B, G)]
    in_files = [pc.local(FILE, H), pc.local(OTHER_FILE)]

    coduck = syncplan.plan(pc.world(pc.coduck_config(), in_coduck, remotes, [pc.based(in_coduck[1], remotes[0])]))
    files = syncplan.plan(pc.world(pc.files_config(), in_files, remotes, [pc.based(in_files[0], remotes[1])]))

    assert pc.shown(coduck.steps) == [pc.step("create-github", A, where=REPO), pc.step("create-local", github=H, where=PRODUCT), pc.step("create-local", github=J, where=PRODUCT)]
    assert pc.shown(files.steps) == [pc.step("create-github", OTHER_FILE, where=REPO), pc.step("create-local", github=G, where=pc.CREATE_PATH), pc.step("create-local", github=J, where=pc.CREATE_PATH)]
    assert dict(coduck.sets.paired) == {B: G} and dict(files.sets.paired) == {FILE: H}
    assert {found.local for found in coduck.steps} <= {A, B, None} and {found.local for found in files.steps} <= {FILE, OTHER_FILE, None}


# Rule 656.


def test_local_issues_that_name_one_twin_are_in_no_set_and_are_an_open_item():
    """Rule 656: where two local issues of a store name one twin, both and the twin are in no set, nothing of the
    pairs cache changes for them, no step names them though one of them differs from the twin, and each is the open
    item of a twin that is named twice."""
    locals = [pc.local(A, G, title="Changed here"), pc.local(B, G), pc.local(C), pc.local(D, H)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J)]
    pairs = [pc.cached(A, G, title=(f"Title of {G}", f"Title of {G}")), pc.based(locals[3], remotes[1])]

    plan = syncplan.plan(pc.world(pc.coduck_config(), locals, remotes, pairs))

    assert dict(plan.reading.named_twice) == {G: (A, B)}
    assert in_sets(plan.sets) & {A, B, G} == set()
    assert (plan.sets.gh, plan.sets.local, dict(plan.sets.paired)) == ({H, J}, {C, D}, {D: H})
    assert pc.shown(plan.steps) == [pc.step("create-github", C, where=REPO), pc.step("create-local", github=J, where=PRODUCT)]
    assert pc.items(plan) == [("named-twice", A, G, None), ("named-twice", B, G, None)]


def test_a_pair_that_no_field_names_is_dropped_also_where_its_twin_or_its_issue_is_named_twice():
    """Rules 656 and 657: nothing of the pairs cache changes for the pair of a twin named twice that one of its
    fields names. A pair that no field names any more is dropped as ever, also where it holds the twin named twice
    or a local issue that names it, so that its two issues are free: the local issue gets a new twin or is found
    with the twin it names now, and the twin a new local issue or the local issue that names it now. So no local
    issue and no twin is left in two pairs."""
    twice = [pc.local(A, G), pc.local(B, G)]
    remotes = [pc.remote(G), pc.remote(H)]
    named = [("named-twice", A, G, None), ("named-twice", B, G, None)]
    config = pc.coduck_config()

    kept = syncplan.plan(pc.world(config, twice, remotes[:1], [pc.cached(A, G)]))
    emptied = syncplan.plan(pc.world(config, [*twice, pc.local(C)], remotes[:1], [pc.cached(C, G)]))
    renamed = syncplan.plan(pc.world(config, [*twice, pc.local(C, H, title=f"Title of {H}")], remotes, [pc.cached(C, G)]))
    other = syncplan.plan(pc.world(config, twice, remotes, [pc.cached(A, H)]))
    taken = syncplan.plan(pc.world(config, [*twice, pc.local(D, H, title=f"Title of {H}")], remotes, [pc.cached(A, H)]))

    assert kept.steps == ()
    assert pc.shown(emptied.steps) == [pc.step("drop", C, G, after="unpaired"), pc.step("create-github", C, where=REPO)]
    assert pc.shown(renamed.steps) == [pc.step("drop", C, G, after="unpaired"), pc.step("found", C, H)]
    assert pc.shown(other.steps) == [pc.step("drop", A, H, after="unpaired"), pc.step("create-local", github=H, where=PRODUCT)]
    assert pc.shown(taken.steps) == [pc.step("drop", A, H, after="unpaired"), pc.step("found", D, H)]
    assert [pc.items(plan) for plan in (kept, emptied, renamed, other, taken)] == [named] * 5
    assert all(map(holds_each_once, (kept, emptied, renamed, other, taken)))


def test_a_field_that_names_the_twin_of_a_kept_file_names_that_twin_twice():
    """Rule 656, with row 7 of the table: a file that is there, is no issue file and has no twin field that can be
    read keeps its pair, so it still holds its twin. Where the field of another file names that twin, the two name
    one twin: both and the twin are in no set, the pairs cache keeps the pair as it is and takes no second one, no
    step names them though the other file differs from the twin, and each is an open item."""
    broken, other = pc.local(FILE, issue=False), pc.local(OTHER_FILE, G, title="Changed here")
    pair = pc.cached(FILE, G, title=("An older title", "An older title"))

    plan = syncplan.plan(pc.world(pc.files_config(), [broken, other], [pc.remote(G)], [pair]))

    assert dict(plan.reading.named_twice) == {G: (FILE, OTHER_FILE)}
    assert plan.reading.broken == (pair,)
    assert in_sets(plan.sets) == set()
    assert plan.steps == ()
    assert pc.items(plan) == [("named-twice", FILE, G, None), ("not-issue-file", FILE, G, None), ("named-twice", OTHER_FILE, G, None)]
    assert list(plan.not_issue_files) == [{"path": FILE, "problem": broken.problem, "github": G}]
    assert holds_each_once(plan)


# Rule 657.


def test_the_twin_field_is_the_truth_and_the_pairs_cache_makes_no_pair():
    """Rule 657: a field that names an issue makes a pair, also where the pairs cache does not hold it, and the pairs
    cache takes it; a pair that the pairs cache holds and no field names is no pair, and is dropped from it."""
    locals = [pc.local(A, G, title="One title"), pc.local(B, state="inbox")]
    remotes = [pc.remote(G, title="One title"), pc.remote(f"{ELSEWHERE}#3")]
    pairs = [pc.cached(B, f"{ELSEWHERE}#3", title=("An older title", "An older title"))]

    plan = syncplan.plan(pc.world(pc.coduck_config(), locals, remotes, pairs))

    assert dict(plan.sets.paired) == {A: G}
    assert pc.shown(plan.steps) == [pc.step("drop", B, f"{ELSEWHERE}#3", after="unpaired"), pc.step("found", A, G)]
    assert pc.items(plan) == []


# Rule 658.


def test_a_renamed_file_keeps_its_pair_and_its_sync_base():
    """Rule 658: the one file that names the twin of a path that is gone is the same local issue. The pairs cache
    takes its new path, and the pair is merged with the sync base it had: a title changed in the file since is
    written to GitHub. The same file with no pair in the pairs cache has no sync base, and its title is a conflict."""
    renamed = pc.local(NEW_PATH, G, title="A new title")
    twin = pc.remote(G, title="An old title")
    pair = pc.cached(OLD_PATH, G, title=("An old title", "An old title"), text=("Body", "Body"), state=("todo", "Todo"), labels=(frozenset(), frozenset()))

    plan = syncplan.plan(pc.world(pc.files_config(), [renamed], [twin], [pair]))
    unseen = syncplan.plan(pc.world(pc.files_config(), [renamed], [twin]))

    assert dict(plan.reading.renamed) == {OLD_PATH: NEW_PATH}
    assert pc.shown(plan.steps) == [pc.step("renamed", NEW_PATH, G, before=OLD_PATH, after=NEW_PATH), pc.step("write-github", NEW_PATH, G, "title", "An old title", "A new title")]
    assert plan.steps[1].base == syncvalues.Base("A new title", "A new title")
    assert pc.items(plan) == []
    assert pc.shown(unseen.steps) == [pc.step("found", NEW_PATH, G)]
    assert pc.items(unseen) == [("conflict", NEW_PATH, G, "title")]


# Rule 659.


def test_a_gone_local_issue_has_its_pair_dropped_and_its_twin_gets_a_new_local_issue():
    """Rule 659: the pair of a local issue that is not there is dropped from the pairs cache, and its twin, which no
    local issue names any more, gets a new local issue while it is in the sync set on GitHub. A twin outside that
    set gets none, and neither does one that another local issue has come to name, which is a pair not seen."""
    in_set, outside = pc.remote(G), pc.remote(f"{ELSEWHERE}#3")
    config = pc.coduck_config()

    plan = syncplan.plan(pc.world(config, [pc.local(B)], [in_set], [pc.cached(A, G)]))
    elsewhere = syncplan.plan(pc.world(config, [pc.local(B)], [outside], [pc.cached(A, f"{ELSEWHERE}#3")]))
    named = syncplan.plan(pc.world(config, [pc.local(B, G, title=f"Title of {G}")], [in_set], [pc.cached(A, G)]))

    assert plan.sets.missing_local == (G,)
    assert pc.shown(plan.steps) == [pc.step("drop", A, G, after="gone"), pc.step("create-github", B, where=REPO), pc.step("create-local", github=G, where=PRODUCT)]
    assert pc.shown(elsewhere.steps) == [pc.step("drop", A, f"{ELSEWHERE}#3", after="gone"), pc.step("create-github", B, where=REPO)]
    assert pc.shown(named.steps) == [pc.step("drop", A, G, after="gone"), pc.step("found", B, G)]
    assert pc.items(plan) == pc.items(elsewhere) == pc.items(named) == []


def test_a_file_moved_out_of_the_pattern_is_gone_and_its_twin_gets_a_new_file():
    """Rule 659, for files: a file that is not at the path the pairs cache holds, and that no twin field of the store
    leads to, is a local issue that is gone."""
    plan = syncplan.plan(pc.world(pc.files_config(), [pc.local(FILE)], [pc.remote(G)], [pc.cached(OLD_PATH, G)]))

    assert pc.shown(plan.steps) == [pc.step("drop", OLD_PATH, G, after="gone"), pc.step("create-github", FILE, where=REPO), pc.step("create-local", github=G, where=pc.CREATE_PATH)]


# Rule 660.


def test_an_emptied_twin_leaves_two_unpaired_issues_that_each_get_a_new_counterpart():
    """Rule 660: once the field of a paired local issue is emptied, the pair is dropped from the pairs cache and the
    two issues are as any issue without a counterpart: each gets a new one where it is in a sync set, and none where
    it is not, as a local issue in the inbox and an issue of another repository."""
    emptied, twin = pc.local(A), pc.remote(G)
    config = pc.coduck_config()

    plan = syncplan.plan(pc.world(config, [emptied], [twin], [pc.cached(A, G)]))
    outside = syncplan.plan(pc.world(config, [pc.local(A, state="inbox")], [pc.remote(f"{ELSEWHERE}#3")], [pc.cached(A, f"{ELSEWHERE}#3")]))

    assert (plan.sets.missing_remote, plan.sets.missing_local) == ((A,), (G,))
    assert pc.shown(plan.steps) == [pc.step("drop", A, G, after="unpaired"), pc.step("create-github", A, where=REPO), pc.step("create-local", github=G, where=PRODUCT)]
    assert pc.shown(outside.steps) == [pc.step("drop", A, f"{ELSEWHERE}#3", after="unpaired")]


# Rule 661.


def test_a_pair_not_seen_is_taken_without_a_sync_base_and_writes_nothing_where_its_issues_differ():
    """Rule 661: a pair made by hand has no sync base, so nothing tells which side changed. The pairs cache takes it,
    every sync attribute that differs is a conflict, labels among them, and nothing is written to either side. The
    same two issues with a sync base are merged: the side that changed is written to the other."""
    mine = pc.local(A, G, title="The title here", labels=frozenset({"bug"}))
    theirs = pc.remote(G, title="The title there", labels=frozenset({"python"}))
    same = syncvalues.Base(f"Title of {G}", f"Title of {G}")
    based = pc.cached(A, G, title=(same.local, same.github), text=("Body", "Body"), state=("todo", "Todo"), labels=(frozenset({"bug"}), frozenset({"bug"})))

    plan = syncplan.plan(pc.world(pc.coduck_config(), [mine], [theirs]))
    equal = syncplan.plan(pc.world(pc.coduck_config(), [pc.local(A, G, title="One title")], [pc.remote(G, title="One title")]))
    known = syncplan.plan(pc.world(pc.coduck_config(), [pc.local(A, G, title="The title here", labels=frozenset({"bug"}))], [pc.remote(G, labels=frozenset({"bug"}))], [based]))

    assert dict(plan.reading.unseen) == {A: G}
    assert pc.shown(plan.steps) == [pc.step("found", A, G)]
    assert pc.items(plan) == [("conflict", A, G, "title"), ("conflict", A, G, "labels")]
    assert (pc.shown(equal.steps), pc.items(equal)) == ([pc.step("found", A, G)], [])
    assert (pc.shown(known.steps), pc.items(known)) == ([pc.step("write-github", A, G, "title", f"Title of {G}", "The title here")], [])


# Row 7 of the table.


def test_a_paired_file_that_is_no_issue_file_keeps_its_pair_and_is_an_open_item():
    """Rule 657, its exception: a file that is there and is no issue file any more keeps its pair in the pairs cache.
    Both issues are left alone, its twin gets no new local issue, and it is an open item. A file that is no issue
    file and has no twin, as a README, is named and is no open item."""
    broken = pc.local(FILE, issue=False)
    locals = [broken, pc.local(README, issue=False)]

    plan = syncplan.plan(pc.world(pc.files_config(), locals, [pc.remote(G, title="Changed there")], [pc.cached(FILE, G, title=("An older title", "An older title"))]))

    assert [pair.local for pair in plan.reading.broken] == [FILE]
    assert in_sets(plan.sets) == {G} and plan.sets.missing_local == ()
    assert plan.steps == ()
    assert pc.items(plan) == [("not-issue-file", FILE, G, None)]
    assert list(plan.not_issue_files) == [{"path": README, "problem": broken.problem, "github": None}, {"path": FILE, "problem": broken.problem, "github": G}]


def test_the_twin_of_a_file_that_is_no_issue_file_gets_no_local_issue_where_its_field_can_be_read():
    """Where the twin field of a file that is no issue file can still be read, its twin gets no new local issue,
    whether the pairs cache holds the pair or not: with it the pair is kept as it is, and without it the pairs cache
    takes the pair. The file is merged in neither case."""
    readable = pc.local(FILE, G, issue=False)
    twin = pc.remote(G, title="Changed there")

    held = syncplan.plan(pc.world(pc.files_config(), [readable], [twin], [pc.cached(FILE, G, title=("An older title", "An older title"))]))
    unseen = syncplan.plan(pc.world(pc.files_config(), [readable], [twin]))

    assert (held.steps, held.sets.missing_local, dict(held.sets.paired)) == ((), (), {})
    assert (pc.shown(unseen.steps), unseen.sets.missing_local, dict(unseen.sets.paired)) == ([pc.step("found", FILE, G)], (), {})
    assert pc.items(held) == pc.items(unseen) == [("not-issue-file", FILE, G, None)]


def test_an_issue_that_coduck_cannot_read_is_named_only_where_it_has_a_twin():
    """For CoDuck the plan names the issues that CoDuck cannot read and that have a twin, each an open item; one
    without a twin is CoDuck's own problem and no file of the sync."""
    locals = [pc.local(A, issue=False), pc.local(B, issue=False), pc.local(C, H, issue=False)]

    plan = syncplan.plan(pc.world(pc.coduck_config(), locals, [pc.remote(G), pc.remote(H)], [pc.cached(A, G)]))

    assert list(plan.not_issue_files) == [{"path": A, "problem": locals[0].problem, "github": G}, {"path": C, "problem": locals[2].problem, "github": H}]
    assert pc.items(plan) == [("not-issue-file", A, G, None), ("not-issue-file", C, H, None)]
    assert pc.shown(plan.steps) == [pc.step("found", C, H)]
