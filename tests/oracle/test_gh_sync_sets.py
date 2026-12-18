"""Rules 662 to 669: the sets of a sync config of the GitHub sync and the plan of a sync run. `syncplan.sets` works out
the five sets of a sync config from both sides: its two sync sets, GH and LOCAL, by its three filters; PAIRED, the
local issues it merges with their twins; and MISSING_REMOTE and MISSING_LOCAL, the issues that get a counterpart.
`syncplan.plan` makes every step a sync run would take, in a fixed order, with the open items it would leave, from
its World alone. Rules 810 and 811: each of the three filters names a label and a login without regard to case.
Each World here is made by hand, with `tests/syncpaircases.py`: no test needs a repository, a database or
GitHub."""

import copy
import datetime
from dataclasses import replace

import syncpaircases as pc
from coduck import syncplan, syncvalues
from coduck.syncconfig import Choice, Filter, Row
from syncpaircases import (
    ELSEWHERE,
    FILE,
    NEW_PATH,
    OLD_PATH,
    OTHER_FILE,
    OTHER_PRODUCT,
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
    items,
    shown,
    step,
)

# Two more issues in CoDuck, and three more on GitHub, in another repository.
P, Q = "16-name-the-twin", "17-stay-out"
X, Y, Z = f"{ELSEWHERE}#3", f"{ELSEWHERE}#4", f"{ELSEWHERE}#5"
BOARD, GITHUB_PROJECT = "12-featheration", "orgs/acme/projects/7"
# A row of a sync config that names the label bug here and the label defect on GitHub as the same.
BUG = syncvalues.ValueMap("labels", (Row(("bug",), ("defect",)),), True)


def planned(config, locals, remotes=(), pairs=(), **changes) -> syncplan.Plan:
    return syncplan.plan(pc.world(config, locals, remotes, pairs, **changes))


def found_sets(plan: syncplan.Plan) -> tuple:
    found = plan.sets
    return set(found.gh), set(found.local), dict(found.paired), found.missing_remote, found.missing_local


# The sets.


def test_the_five_sets_of_a_product_sync_for_coduck():
    """Rules 662 and 663: GH holds the issues of the repository and LOCAL the issues of the product; PAIRED every
    issue of LOCAL that names a twin, wherever that twin is, and every other local issue of the store whose twin is
    in GH, whatever its product; MISSING_REMOTE the issues of LOCAL without a twin, and MISSING_LOCAL the issues of
    GH that no local issue names. A pair with neither issue in a sync set is in none, and stays as it is."""
    locals = [pc.local(A), pc.local(B, G), pc.local(C, product=OTHER_PRODUCT), pc.local(D, H, product=OTHER_PRODUCT), pc.local(P, X), pc.local(Q, Y, product=OTHER_PRODUCT)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J), pc.remote(X), pc.remote(Y), pc.remote(Z)]
    pairs = [pc.based(locals[1], remotes[0]), pc.based(locals[3], remotes[1]), pc.based(locals[4], remotes[3]), pc.based(locals[5], remotes[4])]
    world = pc.world(pc.coduck_config(), locals, remotes, pairs)

    plan = syncplan.plan(world)

    assert found_sets(plan) == ({G, H, J}, {A, B, P}, {B: G, D: H, P: X}, (A,), (J,))
    assert syncplan.sets(world, syncplan.read_pairs(world.locals, world.cached)) == plan.sets
    assert shown(plan.steps) == [step("create-github", A, where=REPO), step("create-local", github=J, where=PRODUCT)]
    assert items(plan) == []


def test_the_sets_of_a_product_sync_for_files():
    """Rule 662, for files: LOCAL holds every issue file that the pattern matches, whatever its state, since the local
    filter for files has no default; a file that is no issue file is in no set, and neither is one outside the
    pattern."""
    inbox, outside = f"{pc.FOLDER}/inbox.md", "/work/notes/idea.md"
    locals = [pc.local(FILE), pc.local(OTHER_FILE, G), pc.local(inbox, state="inbox"), pc.local(README, issue=False), pc.local(outside)]
    remotes = [pc.remote(G), pc.remote(H)]

    plan = planned(pc.files_config(), locals, remotes, [pc.based(locals[1], remotes[0])])

    assert found_sets(plan) == ({G, H}, {FILE, OTHER_FILE, inbox}, {OTHER_FILE: G}, (FILE, inbox), (H,))
    assert shown(plan.steps) == [step("create-github", FILE, where=REPO), step("create-github", inbox, where=REPO), step("create-local", github=H, where=pc.CREATE_PATH)]


def test_the_sets_of_a_project_sync_hold_the_board_and_the_items_of_the_github_project():
    """A sync config rooted in a project has the issues on the board of its project in LOCAL, whatever their product,
    and the items of its GitHub Project in GH, whatever their repository."""
    config = pc.config("coduck", root="project", project=BOARD, repo=None, github_project=GITHUB_PROJECT)
    locals = [pc.local(A, boards=(BOARD,)), pc.local(B, product=OTHER_PRODUCT, boards=(BOARD, "13-other")), pc.local(C, boards=("13-other",)), pc.local(D)]
    remotes = [pc.remote(G, projects=(GITHUB_PROJECT,)), pc.remote(X, projects=(GITHUB_PROJECT, "users/ada/projects/1")), pc.remote(H, projects=("users/ada/projects/1",)), pc.remote(J)]
    world = pc.world(config, locals, remotes)

    found = syncplan.sets(world, syncplan.read_pairs(world.locals, world.cached))

    assert (found.gh, found.local, dict(found.paired), found.missing_remote, found.missing_local) == ({G, X}, {A, B}, {}, (A, B), (X, G))


# Rule 662.


def test_only_an_issue_without_a_counterpart_gets_one():
    """Rule 662: a local issue whose twin field names an issue never gets a second twin, wherever the first is and
    whether it was read or not, and an issue on GitHub that a local issue of the store names gets no local issue,
    whatever product that local issue has."""
    locals = [pc.local(A, X), pc.local(B, "acme/gone#9"), pc.local(C, G, product=OTHER_PRODUCT), pc.local(D)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(X)]

    plan = planned(pc.coduck_config(), locals, remotes, [pc.based(locals[0], remotes[2]), pc.based(locals[2], remotes[0]), pc.cached(B, "acme/gone#9")])

    assert (plan.sets.missing_remote, plan.sets.missing_local) == ((D,), (H,))
    assert shown(plan.steps) == [step("create-github", D, where=REPO), step("create-local", github=H, where=PRODUCT)]


def test_a_new_twin_and_a_new_local_issue_are_made_where_the_sync_config_creates():
    """Rule 662: a new twin is made in the repository the sync config creates in, and a new local issue gets the
    product it creates in, each where it is another than the one whose issues are synced."""
    config = pc.coduck_config(create_repo="acme/public", create_product="9-triage")

    plan = planned(config, [pc.local(A)], [pc.remote(G)])

    assert shown(plan.steps) == [step("create-github", A, where="acme/public"), step("create-local", github=G, where="9-triage")]


# Rule 663.


def test_a_pair_is_merged_when_only_one_of_its_issues_is_in_a_sync_set():
    """Rule 663: a pair whose local issue has another product is merged while its twin is in GH, and a pair whose twin
    is in another repository while its local issue is in LOCAL, there with the attribute value mappings of that
    repository. A pair with neither issue in a sync set is not merged, though its issues differ."""
    theirs = pc.local(A, G, product=OTHER_PRODUCT)
    mine = pc.local(B, X, title="Changed here")
    neither = pc.local(C, Y, product=OTHER_PRODUCT, title="Changed here too")
    remotes = [pc.remote(G, title="Changed there"), pc.remote(X, state="Doing"), pc.remote(Y)]
    pairs = [pc.cached(A, G, title=(f"Title of {A}", f"Title of {G}")), pc.cached(B, X, title=(f"Title of {B}", f"Title of {X}"), state=("todo", "Todo")), pc.cached(C, Y, title=(f"Title of {C}", f"Title of {Y}"))]
    doing = syncvalues.ValueMap("state", (Row(("todo", "paused"), ("Todo",)), Row(("in progress",), ("Doing",))), False)
    maps = {REPO: {"state": pc.STATES}, ELSEWHERE: {"state": doing}}

    plan = planned(pc.coduck_config(fields=frozenset({"title", "state"})), [theirs, mine, neither], remotes, pairs, maps=maps)

    assert found_sets(plan) == ({G}, {B}, {A: G, B: X}, (), ())
    assert shown(plan.steps) == [
        step("write-local", A, G, "title", f"Title of {A}", "Changed there"),
        step("write-github", B, X, "title", f"Title of {X}", "Changed here"),
        step("write-local", B, X, "state", "todo", "in progress"),
    ]
    assert items(plan) == []


# Rule 664.


def test_the_default_local_filter_of_coduck_keeps_inbox_and_proposed_local():
    """Rule 664: where the local filter for CoDuck names no state, an issue in inbox or proposed that has no twin is
    in no sync set and gets no twin. The default does not apply to GitHub, where an issue in Backlog is in GH and
    gets a local issue, and it does not stop a pair: an issue in the inbox that has a twin is merged while its twin
    is in GH."""
    paired = pc.local(D, G, state="inbox", title="Changed in the inbox")
    locals = [pc.local(A, state="inbox"), pc.local(B, state="proposed"), pc.local(C), paired]
    remotes = [pc.remote(G, state="Backlog"), pc.remote(H, state="Backlog")]
    pairs = [pc.cached(D, G, title=(f"Title of {G}", f"Title of {G}"), state=("inbox", "Backlog"))]

    plan = planned(pc.coduck_config(), locals, remotes, pairs)

    assert found_sets(plan) == ({G, H}, {C}, {D: G}, (C,), (H,))
    assert shown(plan.steps) == [step("create-github", C, where=REPO), step("create-local", github=H, where=PRODUCT), step("write-github", D, G, "title", f"Title of {G}", "Changed in the inbox")]


def test_a_state_in_the_local_filter_takes_the_place_of_the_default():
    """Rule 664: a sync config that names its own states in the local filter has exactly those in LOCAL, inbox among
    them where it names it."""
    locals = [pc.local(A, state="inbox"), pc.local(B, state="proposed"), pc.local(C), pc.local(D, state="paused")]

    plan = planned(pc.coduck_config(local=Filter(state=("inbox", "todo"))), locals)

    assert (set(plan.sets.local), plan.sets.missing_remote) == ({A, C}, (A, C))


# Rule 665.


def test_an_issue_without_a_counterpart_that_was_last_changed_before_since_gets_none():
    """Rule 665: an issue of MISSING_REMOTE that was last changed before the day since names gets no twin, and one of
    MISSING_LOCAL that was last updated before it no local issue; one changed on that day or after gets its
    counterpart. A pair is merged whenever its issues were changed."""
    day = datetime.datetime(2026, 11, 1, tzinfo=datetime.UTC).timestamp()
    old = pc.local(C, G, changed=day - 86400, title="Changed long ago")
    locals = [pc.local(A, changed=day - 1), pc.local(B, changed=day), old]
    remotes = [pc.remote(G, updated="2026-10-01T08:00:00Z"), pc.remote(H, updated="2026-10-31T23:59:59Z"), pc.remote(J, updated="2026-11-01T00:00:00Z")]
    pairs = [pc.cached(C, G, title=(f"Title of {G}", f"Title of {G}"))]

    plan = planned(pc.coduck_config(since=datetime.date(2026, 11, 1), fields=frozenset({"title"})), locals, remotes, pairs)
    always = planned(pc.coduck_config(fields=frozenset({"title"})), locals, remotes, pairs)

    assert (plan.sets.missing_remote, plan.sets.missing_local) == ((A, B), (H, J)) == (always.sets.missing_remote, always.sets.missing_local)
    assert shown(plan.steps) == [step("create-github", B, where=REPO), step("create-local", github=J, where=PRODUCT), step("write-github", C, G, "title", f"Title of {G}", "Changed long ago")]
    assert [found.local or found.github for found in always.steps] == [A, B, H, J, C]


# Rule 666.


def test_sync_configs_have_no_order():
    """Rule 666: two sync configs of one local issue store are each planned by themselves. Where both would create a
    twin for one issue, each in its own repository, the sync run that comes first creates it, and the other then
    finds the issue in PAIRED and creates none, whichever of the two came first."""
    first, second = pc.coduck_config(), pc.coduck_config(repo="acme/public", create_repo="acme/public")
    before = [pc.local(A)]
    plans = [planned(config, before) for config in (first, second)]
    after = {}
    for config in (first, second):
        twin = pc.remote(f"{config.create_repo}#1", title=f"Title of {A}")
        paired = [pc.local(A, twin.address)]
        after[config.create_repo] = [planned(other, paired, [twin], [pc.based(paired[0], twin)]) for other in (first, second)]

    assert [shown(plan.steps) for plan in plans] == [[step("create-github", A, where=REPO)], [step("create-github", A, where="acme/public")]]
    assert {repo: [(dict(plan.sets.paired), plan.sets.missing_remote, plan.steps) for plan in found] for repo, found in after.items()} == {repo: [({A: f"{repo}#1"}, (), ())] * 2 for repo in (REPO, "acme/public")}


# Rule 667.


def test_the_filter_of_both_sides_is_translated_for_github_through_the_mappings():
    """Rule 667: the filter of both sides is written with local values. Locally it passes the issues that hold them;
    on GitHub it passes the issues whose value the attribute value mapping counts as the same. Where several local
    values map to one value on GitHub, the side of GitHub selects more: a filter on todo also selects the twins of
    paused issues, so that such a pair is merged though its local issue is not in LOCAL."""
    paused = pc.local(B, G, state="paused")
    locals = [pc.local(A), paused, pc.local(C, state="in progress")]
    remotes = [pc.remote(G), pc.remote(H, state="In progress"), pc.remote(J)]

    plan = planned(pc.coduck_config(both=Filter(state=("todo",))), locals, remotes, [pc.based(paused, remotes[0])])

    assert found_sets(plan) == ({G, J}, {A}, {B: G}, (A,), (J,))


def test_a_filter_on_labels_asks_for_all_of_them_or_any_of_them_by_the_mapping_of_the_repository():
    """Rule 667: a filter of both sides on labels names local labels, and an issue on GitHub passes by the labels
    that the mapping of its repository counts as the same: with a row of bug and defect, a filter on bug selects the
    issues labelled defect there. `any` asks for one of the labels and `all` for each of them."""
    locals = [pc.local(A, labels=frozenset({"bug"})), pc.local(B, labels=frozenset({"bug", "python"})), pc.local(C, labels=frozenset({"python"})), pc.local(D)]
    remotes = [pc.remote(G, labels=frozenset({"defect"})), pc.remote(H, labels=frozenset({"defect", "python"})), pc.remote(J, labels=frozenset({"python"})), pc.remote(f"{REPO}#44")]
    maps = {REPO: {"state": pc.STATES, "labels": BUG}}

    one = planned(pc.coduck_config(both=Filter(labels=Choice(False, ("bug", "docs")))), locals, remotes, maps=maps)
    each = planned(pc.coduck_config(both=Filter(labels=Choice(True, ("bug", "python")))), locals, remotes, maps=maps)

    assert (set(one.sets.local), set(one.sets.gh)) == ({A, B}, {G, H})
    assert (set(each.sets.local), set(each.sets.gh)) == ({B}, {H})


def test_a_filter_on_assignees_and_on_a_milestone_goes_through_their_mappings_too():
    """Rule 667: a filter of both sides on assignees names local names, and an issue on GitHub passes by the logins
    that the mapping counts as the same, as the login the reviewer's name stands for; one on a milestone passes the
    issues that hold one of its milestones, by its name where the repository has no mapping for it."""
    mine, ours = frozenset({"eva"}), frozenset({"evertlammerts", "octocat"})
    locals = [pc.local(A, assignees=mine, milestone="1.8"), pc.local(B, assignees=mine, milestone="2.0"), pc.local(C, assignees=frozenset({"octocat"}), milestone="1.8"), pc.local(D, assignees=mine, milestone=None)]
    remotes = [pc.remote(G, assignees=ours, milestone="1.9"), pc.remote(H, assignees=frozenset({"octocat"}), milestone="1.8"), pc.remote(J, assignees=ours, milestone=None), pc.remote(f"{REPO}#44", assignees=ours, milestone="2.0")]
    maps = {REPO: {"assignees": syncvalues.ValueMap("assignees", (Row(("eva",), ("evertlammerts",)),), True)}}

    plan = planned(pc.coduck_config(both=Filter(assignees=Choice(False, ("eva",)), milestone=("1.8", "1.9"))), locals, remotes, maps=maps)

    assert (set(plan.sets.local), set(plan.sets.gh)) == ({A}, {G})


def test_the_local_filter_and_the_github_filter_each_narrow_their_own_side():
    """Rule 667: the local filter holds local values and narrows LOCAL alone, for CoDuck also by the projects whose
    boards hold the issue; the GitHub filter holds the values of GitHub and narrows GH alone, also by the author of
    an issue and by the GitHub Projects it is in. An issue must pass the filter of both sides and that of its own
    side."""
    shared = frozenset({"shared"})
    locals = [pc.local(A, labels=shared, boards=(BOARD,)), pc.local(B, labels=shared), pc.local(C, boards=(BOARD,)), pc.local(D, labels=shared, boards=(BOARD,), milestone="1.9")]
    remotes = [
        pc.remote(G, labels=shared, author="ada", projects=(GITHUB_PROJECT,)),
        pc.remote(H, labels=shared, author="hubot", projects=(GITHUB_PROJECT,)),
        pc.remote(J, labels=shared, author="ada"),
        pc.remote(f"{REPO}#44", author="ada", projects=(GITHUB_PROJECT,)),
        pc.remote(f"{REPO}#45", labels=shared, author="ada", projects=(GITHUB_PROJECT,), milestone="1.9"),
    ]
    config = pc.coduck_config(
        both=Filter(labels=Choice(True, ("shared",))),
        local=Filter(projects=Choice(False, (BOARD, "13-other")), milestone=("1.8", "1.9")),
        github=Filter(author=("ada", "octocat"), projects=Choice(True, (GITHUB_PROJECT,)), milestone=("1.9",)),
    )
    only_both = replace(config, local=Filter(), github=Filter())

    plan = planned(config, locals, remotes)
    wide = planned(only_both, locals, remotes)

    assert (set(plan.sets.local), set(plan.sets.gh)) == ({D}, {f"{REPO}#45"})
    assert (set(wide.sets.local), set(wide.sets.gh)) == ({A, B, D}, {G, H, J, f"{REPO}#45"})


def test_the_github_filter_on_a_state_is_compared_with_the_state_an_issue_read_on_github_holds():
    """Rule 667: on GitHub the state of an issue is the id of an issue status where its repository has issue
    statuses, and open or closed with a reason where it has none. A plan holds no names of issue statuses, so it
    compares the state of the GitHub filter with those values as its World gives it: the sync run that builds the
    World gives that filter's state in them, the ids or the words, and a filter that still named an issue status by
    its name would pass no issue. The filter of both sides names local states and goes through the attribute value
    mapping in either kind of repository."""
    ids = {name: f"IS_{at}" for at, name in enumerate(syncvalues.STATUSES)}
    with_statuses = {REPO: {"state": syncvalues.value_map("state", (), statuses=[syncvalues.Status(found, at, name, "open") for at, (name, found) in enumerate(ids.items())])}}
    without = {REPO: {"state": syncvalues.value_map("state", ())}}
    by_id = [pc.remote(G, state=ids["Todo"]), pc.remote(H, state=ids["Done"]), pc.remote(J, state=ids["In review"])]
    by_word = [pc.remote(G, state="open"), pc.remote(H, state="closed:completed"), pc.remote(J, state="closed:not_planned")]

    def gh(remotes, maps, **filters) -> set[str]:
        return set(planned(pc.coduck_config(**filters), [], remotes, maps=maps).sets.gh)

    assert gh(by_id, with_statuses, github=Filter(state=(ids["Todo"], ids["In review"]))) == {G, J}
    assert gh(by_id, with_statuses, github=Filter(state=("Todo", "In review"))) == set()
    assert gh(by_id, with_statuses, both=Filter(state=("todo",))) == {G}
    assert gh(by_id, with_statuses, both=Filter(state=("in progress", "complete"))) == {H, J}
    assert gh(by_word, without, github=Filter(state=("closed:completed", "closed:not_planned"))) == {H, J}
    assert gh(by_word, without, github=Filter(state=("Done",))) == set()
    assert gh(by_word, without, both=Filter(state=("complete",))) == {H}
    assert gh(by_word, without, both=Filter(state=("todo",))) == {G}


# Rules 810 and 811, in the filters.


def test_the_local_filter_names_a_label_and_an_assignee_without_regard_to_case():
    """Rules 667, 810 and 811: the local filter passes a local issue that holds the label and the assignee it names
    in any case of their letters, with `all` and with `any`, and none whose name differs in more than case."""
    ada, grace = frozenset({"Ada"}), frozenset({"grace"})
    locals = [
        pc.local(A, labels=frozenset({"bug"}), assignees=ada),
        pc.local(B, labels=frozenset({"BUG", "docs"}), assignees=frozenset({"ada", "grace"})),
        pc.local(C, labels=frozenset({"bugs"}), assignees=ada),
        pc.local(D, labels=frozenset({"bug"}), assignees=grace),
    ]

    each = planned(pc.coduck_config(local=Filter(labels=Choice(True, ("Bug",)), assignees=Choice(True, ("ADA",)))), locals)
    one = planned(pc.coduck_config(local=Filter(labels=Choice(False, ("Docs", "Bugs")))), locals)

    assert set(each.sets.local) == {A, B}
    assert set(one.sets.local) == {B, C}


def test_the_github_filter_names_a_label_and_a_login_without_regard_to_case():
    """Rules 667, 810 and 811: the GitHub filter passes an issue on GitHub that holds the label it names in any
    case, and whose assignee and whose author is the login it names in any case; a name that differs in more than
    case is another."""
    remotes = [
        pc.remote(G, labels=frozenset({"kind-docs"}), assignees=frozenset({"mallard"}), author="ada"),
        pc.remote(H, labels=frozenset({"KIND-DOCS", "page"}), assignees=frozenset({"MALLARD", "teal"}), author="ADA"),
        pc.remote(J, labels=frozenset({"kind-docs"}), assignees=frozenset({"mallard"}), author="adam"),
        pc.remote(f"{REPO}#44", labels=frozenset({"kind_docs"}), assignees=frozenset({"mallard"}), author="ada"),
        pc.remote(f"{REPO}#45", labels=frozenset({"kind-docs"}), assignees=frozenset({"teal"}), author="ada"),
    ]
    config = pc.coduck_config(github=Filter(labels=Choice(False, ("Kind-Docs",)), assignees=Choice(True, ("Mallard",)), author=("octocat", "Ada")))

    plan = planned(config, [], remotes)

    assert set(plan.sets.gh) == {G, H}


def test_the_filter_of_both_sides_names_a_label_and_an_assignee_without_regard_to_case_on_each_side():
    """Rules 667, 810 and 811: a filter of both sides that names the label Bug selects a local issue labelled bug
    and its twin labelled BUG alike, so the two issues of a pair fall into the sync sets together, with the
    attribute value mapping of the repository, with a row of it that names the label in yet another case, and
    where the repository has none; the same holds for an assignee."""
    locals = [pc.local(A, G, labels=frozenset({"bug"}), assignees=frozenset({"grace"})), pc.local(B, labels=frozenset({"BUG"}), assignees=frozenset({"Grace"})), pc.local(C, labels=frozenset({"bug"}))]
    remotes = [pc.remote(G, labels=frozenset({"BUG"}), assignees=frozenset({"GRACE"})), pc.remote(H, labels=frozenset({"bug"}), assignees=frozenset({"grace"})), pc.remote(J, assignees=frozenset({"grace"}))]
    config = pc.coduck_config(both=Filter(labels=Choice(True, ("Bug",)), assignees=Choice(False, ("Grace", "teal"))))
    defect = syncvalues.ValueMap("labels", (Row(("bUG",), ("defect",)),), True)

    plan = planned(config, locals, remotes)
    bare = planned(config, locals, remotes, maps={})
    mapped = planned(config, locals, [*remotes, pc.remote(f"{REPO}#44", labels=frozenset({"Defect"}), assignees=frozenset({"Grace"}))], maps={REPO: {"labels": defect}})

    assert found_sets(plan) == found_sets(bare) == ({G, H}, {A, B}, {A: G}, (B,), (H,))
    assert (set(mapped.sets.local), set(mapped.sets.gh)) == ({A, B}, {f"{REPO}#44"})


def test_a_filter_names_a_state_and_a_milestone_as_they_are_written():
    """Rules 667 and 810: nothing is known of how GitHub compares the title of a milestone, and a state is a word
    of CoDuck or the id of an issue status, so a filter passes an issue by the exact milestone and the exact state
    it names, on each side and in the filter of both sides."""
    locals = [pc.local(A, milestone="Next"), pc.local(B, milestone="next"), pc.local(C, state="paused", milestone="Next")]
    remotes = [pc.remote(G, milestone="Next"), pc.remote(H, milestone="next"), pc.remote(J, state="Doing", milestone="Next")]

    def found(**filters) -> tuple[set[str], set[str]]:
        plan = planned(pc.coduck_config(**filters), locals, remotes, maps={})
        return set(plan.sets.local), set(plan.sets.gh)

    assert found(both=Filter(milestone=("Next",))) == ({A, C}, {G, J})
    assert found(local=Filter(milestone=("next",)), github=Filter(milestone=("NEXT",))) == ({B}, set())
    assert found(local=Filter(state=("Todo", "paused")), github=Filter(state=("todo", "Doing"))) == ({C}, {J})


# Rule 668.


def test_a_plan_orders_its_steps_as_a_sync_run_takes_them():
    """Rule 668: first the edits of the pairs cache, the drops, the new paths and the pairs not seen; then the creates
    on GitHub, in the order of the local keys, a file numbered 9 before one numbered 10; then the creates of local
    issues, in the order of their addresses; then pair by pair in the order of the local keys, the twin followed
    where it moved, the writes to GitHub and then the local ones, each in the order of the sync attributes."""
    folder = pc.FOLDER
    emptied, nine, ten, unseen, first, second = (f"{folder}/{name}.md" for name in ("emptied", "9-nine", "10-ten", "unseen", "a-first", "b-second"))
    moved_from, moved_to, nine_there, ten_there = X, f"{REPO}#70", f"{REPO}#9", f"{REPO}#10"
    locals = [
        pc.local(second, H, state="complete"),
        pc.local(ten),
        pc.local(first, moved_from, title="A title changed here"),
        pc.local(unseen, f"{REPO}#50", title="One title"),
        pc.local(nine),
        pc.local(NEW_PATH, J),
        pc.local(emptied, state="inbox"),
    ]
    remotes = [
        pc.remote(ten_there),
        pc.remote(H, title="A title changed there"),
        pc.remote(moved_from, at=moved_to, text="A text changed there", labels=frozenset({"python"})),
        pc.remote(nine_there),
        pc.remote(f"{REPO}#50", title="One title"),
        pc.remote(J),
    ]
    pairs = [
        pc.cached(second, H, title=(f"Title of {second}", f"Title of {H}"), text=("Body", "Body"), state=("todo", "Todo"), labels=(frozenset(), frozenset())),
        pc.cached(first, moved_from, title=(f"Title of {first}", f"Title of {moved_from}"), text=("Body", "Body"), state=("todo", "Todo"), labels=(frozenset(), frozenset())),
        pc.cached(OLD_PATH, J, title=(f"Title of {NEW_PATH}", f"Title of {J}"), text=("Body", "Body"), state=("todo", "Todo"), labels=(frozenset(), frozenset())),
        pc.cached(f"{folder}/gone.md", f"{ELSEWHERE}#8"),
        pc.cached(emptied, f"{ELSEWHERE}#9"),
    ]

    plan = planned(pc.files_config(local=Filter(state=("todo", "complete"))), locals, remotes, pairs, under={moved_to: moved_from})

    assert shown(plan.steps) == [
        step("drop", emptied, f"{ELSEWHERE}#9", after="unpaired"),
        step("drop", f"{folder}/gone.md", f"{ELSEWHERE}#8", after="gone"),
        step("renamed", NEW_PATH, J, before=OLD_PATH, after=NEW_PATH),
        step("found", unseen, f"{REPO}#50"),
        step("create-github", nine, where=REPO),
        step("create-github", ten, where=REPO),
        step("create-local", github=nine_there, where=pc.CREATE_PATH),
        step("create-local", github=ten_there, where=pc.CREATE_PATH),
        step("follow", first, moved_from, before=moved_from, after=moved_to),
        step("write-github", first, moved_to, "title", f"Title of {moved_from}", "A title changed here"),
        step("write-local", first, moved_to, "text", "Body", "A text changed there"),
        step("write-local", first, moved_to, "labels", frozenset(), frozenset({"python"})),
        step("write-github", second, H, "state", "Todo", "Done"),
        step("write-local", second, H, "title", f"Title of {second}", "A title changed there"),
    ]
    assert items(plan) == []


def test_the_plan_leaves_the_parts_of_a_project_and_of_comments_to_calls_of_their_own():
    """Rule 668: the steps of the project of a project sync and those of the comments come last, each from a call of
    its own, which answers nothing for a product sync that syncs neither."""
    world = pc.world(pc.coduck_config(), [pc.local(A)], [pc.remote(G)])
    reading = syncplan.read_pairs(world.locals, world.cached)
    found = syncplan.sets(world, reading)

    assert syncplan.membership_steps(world, reading, found) == ((), [])
    assert syncplan.comment_steps(world, reading, found) == ((), [])


# Rule 669.


def test_an_issue_that_an_open_step_of_another_sync_config_names_gets_no_create():
    """Rule 669: a sync run leaves alone what an open step of another sync config of the store names: it creates no
    twin for such a local issue and no local issue for such a twin, which stay in the sets, and creates for every
    other issue."""
    locals = [pc.local(A), pc.local(B)]
    remotes = [pc.remote(G), pc.remote(H)]

    plan = planned(pc.coduck_config(), locals, remotes, held=frozenset({A, H}))

    assert (plan.sets.missing_remote, plan.sets.missing_local) == ((A, B), (G, H))
    assert shown(plan.steps) == [step("create-github", B, where=REPO), step("create-local", github=G, where=PRODUCT)]
    assert plan.creates_left == 0


# What a World holds beside the two sides.


def test_the_creates_on_github_stop_at_what_the_world_allows():
    """A plan holds as many creates on GitHub as the World allows, in the order of the local keys, and says how many
    it left for a later sync run. The creates of local issues are not counted."""
    nine, ten, eleven = "9-nine", "10-ten", "11-eleven"
    locals = [pc.local(eleven), pc.local(nine), pc.local(ten)]
    remotes = [pc.remote(G), pc.remote(H)]

    plans = {allowed: planned(pc.coduck_config(), locals, remotes, creates_allowed=allowed) for allowed in (0, 1, 3, 400)}

    assert {allowed: ([found.local for found in plan.steps if found.step == "create-github"], plan.creates_left) for allowed, plan in plans.items()} == {0: ([], 3), 1: ([nine], 2), 3: ([nine, ten, eleven], 0), 400: ([nine, ten, eleven], 0)}
    assert {allowed: [found.github for found in plan.steps if found.step == "create-local"] for allowed, plan in plans.items()} == {allowed: [G, H] for allowed in plans}


def test_a_twin_that_cannot_be_read_gets_no_step_and_is_an_open_item():
    """A twin that was deleted is the open item of a twin that is gone, and one that the login of gh may not read a
    failure. Their pairs get no step, and neither local issue gets a new twin."""
    locals = [pc.local(A, G, title="Changed here"), pc.local(B, H, title="Changed here too"), pc.local(C)]
    failed = {(A, "twin"): "gone", (B, "twin"): "HTTP 403: Resource not accessible by integration"}

    plan = planned(pc.coduck_config(), locals, [], [pc.cached(A, G, title=("Older", "Older")), pc.cached(B, H, title=("Older", "Older"))], failed=failed)

    assert shown(plan.steps) == [step("create-github", C, where=REPO)]
    assert items(plan) == [("gone", A, G, None), ("failure", B, H, None)]


def test_a_sync_attribute_whose_write_failed_gets_no_step_and_is_an_open_item():
    """A failure that stays keeps its sync attribute of its pair out of the plan and is an open item, while every
    other sync attribute of the pair is merged."""
    mine = pc.local(A, G, title="Changed here", labels=frozenset({"python"}))
    pairs = [pc.cached(A, G, title=(f"Title of {G}", f"Title of {G}"), text=("Body", "Body"), state=("todo", "Todo"), labels=(frozenset(), frozenset()))]

    plan = planned(pc.coduck_config(), [mine], [pc.remote(G)], pairs, failed={(A, "title"): "HTTP 422: Validation Failed"})

    assert shown(plan.steps) == [step("write-github", A, G, "labels", frozenset(), frozenset({"python"}))]
    assert items(plan) == [("failure", A, G, "title")]


def test_a_local_issue_whose_create_failed_gets_no_twin_and_is_an_open_item():
    """A failure that stays for a local issue without a twin, as a create that GitHub refused, keeps the create out
    of the plan and is an open item, until the sync run tries it again; every other issue gets its twin."""
    locals = [pc.local(A), pc.local(B)]

    plan = planned(pc.coduck_config(), locals, failed={(A, "twin"): "HTTP 403: Resource not accessible by integration"})

    assert plan.sets.missing_remote == (A, B)
    assert shown(plan.steps) == [step("create-github", B, where=REPO)]
    assert items(plan) == [("failure", A, None, None)]
    assert plan.creates_left == 0


def test_a_conflict_stays_open_until_the_user_takes_a_side():
    """A conflict writes nothing and is an open item. Once the user took a side, the plan holds the write of that
    side's value to the other, and the item is gone."""
    mine, theirs = pc.local(A, G, title="The title here"), pc.remote(G, title="The title there")
    config = pc.coduck_config()

    open_ = planned(config, [mine], [theirs])
    local = planned(config, [mine], [theirs], taken={(A, "title"): syncvalues.Taken("local", None)})
    github = planned(config, [mine], [theirs], taken={(A, "title"): syncvalues.Taken("github", None)})

    assert (shown(open_.steps), items(open_)) == ([step("found", A, G)], [("conflict", A, G, "title")])
    assert (shown(local.steps), items(local)) == ([step("found", A, G), step("write-github", A, G, "title", "The title there", "The title here")], [])
    assert (shown(github.steps), items(github)) == ([step("found", A, G), step("write-local", A, G, "title", "The title here", "The title there")], [])


def test_a_text_that_both_sides_changed_is_merged_by_lines_through_the_merger_of_the_world():
    """A text that both sides changed is merged by lines against the sync base, by the merger the World holds. Where
    the merge does not clash, the plan holds the write of the merged text to GitHub and then the local one, each
    with the merge; where the sync config asks to confirm, the merge waits as an open item until the user takes it;
    and where it clashes it is a conflict. Neither open item writes anything."""
    base, here, there, lines = "One\nTwo\nThree", "One here\nTwo\nThree", "One\nTwo\nThree there", "One here\nTwo\nThree there"
    clash = "<<<<<<< local\nOne here\n=======\nOne there\n>>>>>>> github\nTwo\nThree"
    locals, remotes, pairs = [pc.local(A, G, text=here)], [pc.remote(G, text=there)], [pc.cached(A, G, text=(base, base))]
    auto, confirm = (pc.coduck_config(fields=frozenset({"text"}), text_merge=how) for how in ("auto", "confirm"))
    asked = []

    def clean(base: str, ours: str, theirs: str) -> tuple[str, int]:
        asked.append((base, ours, theirs))
        return lines, 0

    written = planned(auto, locals, remotes, pairs, merger=clean)
    waits = planned(confirm, locals, remotes, pairs, merger=clean)
    taken = planned(confirm, locals, remotes, pairs, merger=clean, taken={(A, "text"): syncvalues.Taken("merged", None)})
    clashed = planned(auto, locals, remotes, pairs, merger=lambda base, ours, theirs: (clash, 1))

    assert asked == [(base, here, there)] * 3
    assert shown(written.steps) == shown(taken.steps) == [step("write-github", A, G, "text", there, lines), step("write-local", A, G, "text", here, lines)]
    assert [(one.merged_text, one.clashes, one.base) for one in written.steps] == [(lines, False, syncvalues.Base(lines, lines))] * 2
    assert (items(written), items(taken)) == ([], [])
    assert (waits.steps, items(waits)) == ((), [("waits", A, G, "text")])
    assert (clashed.steps, items(clashed)) == ((), [("conflict", A, G, "text")])


def test_a_milestone_taken_away_is_a_write_of_no_milestone():
    """A sync attribute whose value was taken away on one side is written to the other as no value: the plan holds
    the write, whose value after is None."""
    config = pc.coduck_config(fields=frozenset({"milestone"}))
    pairs = [pc.cached(A, G, milestone=("1.8", "1.8"))]

    here = planned(config, [pc.local(A, G, milestone=None)], [pc.remote(G, milestone="1.8")], pairs)
    there = planned(config, [pc.local(A, G, milestone="1.8")], [pc.remote(G, milestone=None)], pairs)

    assert shown(here.steps) == [step("write-github", A, G, "milestone", "1.8", None)]
    assert shown(there.steps) == [step("write-local", A, G, "milestone", "1.8", None)]
    assert here.steps[0].base == there.steps[0].base == syncvalues.Base(None, None)


def test_a_twin_that_moved_is_followed_before_any_write_of_its_pair():
    """A twin that moved to another repository is read under the address its twin field names and holds its new
    address. The plan follows it before it writes the pair, writes it where it is now, and counts it as an issue of
    the repository it is in now, which gets no second local issue though the look listed it there as well."""
    mine = pc.local(A, X, title="Changed here")
    moved = pc.remote(X, at=f"{REPO}#77")
    world = pc.world(pc.coduck_config(), [mine], [moved], [pc.cached(A, X, title=(f"Title of {X}", f"Title of {X}"))], under={f"{REPO}#77": X})
    listed = replace(world, remotes={**world.remotes, f"{REPO}#77": moved})

    plan, again = syncplan.plan(world), syncplan.plan(listed)

    assert found_sets(plan) == found_sets(again) == ({f"{REPO}#77"}, {A}, {A: X}, (), ())
    assert shown(plan.steps) == shown(again.steps) == [step("follow", A, X, before=X, after=f"{REPO}#77"), step("write-github", A, f"{REPO}#77", "title", f"Title of {X}", "Changed here")]


def test_local_issues_that_name_one_issue_by_the_address_it_had_and_by_the_one_it_moved_to_name_one_twin():
    """Rule 656: a twin is one issue on GitHub, at whatever address a twin field names it. Where one local issue
    names it by the address it had and another by the address it moved to, the two name one twin: both and the twin
    are in no set, the twin is not followed, nothing is written to it though both local issues differ from it, the
    pairs cache takes no pair for it, and each is the open item of a twin that is named twice, which names the twin
    by the address it has now. So is it where the look listed the twin in its new repository as well, and for one
    pair merged anew."""
    there = f"{REPO}#77"
    old, new = pc.local(A, X, title="Changed in A"), pc.local(B, there, title="Changed in B")
    moved = pc.remote(X, at=there)
    world = pc.world(pc.coduck_config(), [old, new, pc.local(C)], [moved, pc.remote(H)], [pc.cached(A, X, title=(f"Title of {X}", f"Title of {X}"))], under={there: X})
    listed = replace(world, remotes={**world.remotes, there: moved})

    plan, again = syncplan.plan(world), syncplan.plan(listed)

    assert dict(plan.reading.named_twice) == dict(again.reading.named_twice) == {there: (A, B)}
    assert (syncplan.read_world(world), syncplan.read_world(listed)) == (plan.reading, again.reading)
    assert found_sets(plan) == found_sets(again) == ({H}, {C}, {}, (C,), (H,))
    assert shown(plan.steps) == shown(again.steps) == [step("create-github", C, where=REPO), step("create-local", github=H, where=PRODUCT)]
    assert items(plan) == items(again) == [("named-twice", A, there, None), ("named-twice", B, there, None)]
    assert [syncplan.pair_steps(found, key) for found in (world, listed) for key in (A, B)] == [()] * 4
    assert [syncplan.merges(found, key) for found in (world, listed) for key in (A, B)] == [{}] * 4


def test_a_pair_whose_twin_was_not_read_gets_no_step():
    """A paired local issue whose twin the World holds neither as read nor as failed gets no step and no open item:
    the sync run reads every twin it merges."""
    plan = planned(pc.coduck_config(), [pc.local(A, G, title="Changed here")], [], [pc.cached(A, G, title=("Older", "Older"))])

    assert (dict(plan.sets.paired), plan.steps, plan.open_items) == ({A: G}, (), ())


def test_only_the_sync_attributes_of_the_sync_config_are_merged():
    """A sync attribute that the sync config leaves out of what it syncs is not merged and not written, and neither
    is one that an issue holds no value of."""
    mine = pc.local(A, G, title="Changed here", labels=frozenset({"python"}), milestone="1.9")
    theirs = pc.remote(G, state="Done")
    pairs = [pc.cached(A, G, title=(f"Title of {G}", f"Title of {G}"), state=("todo", "Todo"), labels=(frozenset(), frozenset()), milestone=(None, None))]

    plan = planned(pc.coduck_config(fields=frozenset({"title", "milestone", "projects", "comments"})), [mine], [theirs], pairs)

    assert shown(plan.steps) == [step("write-github", A, G, "title", f"Title of {G}", "Changed here")]
    assert items(plan) == []


def test_the_steps_of_one_pair_merged_anew_are_those_of_the_plan():
    """`pair_steps` gives the steps of one pair as the plan of the same World holds them, and none for a local issue
    that is no pair; `merges` gives the merge of each of its sync attributes, with the sync base that moves where
    nothing is written."""
    mine, other = pc.local(A, G, title="Changed here", state="paused"), pc.local(B, H, title="Changed here too")
    remotes = [pc.remote(G, labels=frozenset({"python"})), pc.remote(H)]
    pairs = [pc.cached(A, G, title=(f"Title of {G}", f"Title of {G}"), text=("Body", "Body"), state=("todo", "Todo"), labels=(frozenset(), frozenset())), pc.cached(B, H, title=(f"Title of {H}", f"Title of {H}"))]
    world = pc.world(pc.coduck_config(), [mine, other, pc.local(C)], remotes, pairs)

    plan = syncplan.plan(world)
    found = syncplan.merges(world, A)

    assert syncplan.pair_steps(world, A) == tuple(one for one in plan.steps if one.local == A)
    assert shown(syncplan.pair_steps(world, A)) == [step("write-github", A, G, "title", f"Title of {G}", "Changed here"), step("write-local", A, G, "labels", frozenset(), frozenset({"python"}))]
    assert syncplan.pair_steps(world, C) == syncplan.pair_steps(world, "18-not-there") == ()
    assert list(found) == ["title", "text", "state", "labels"]
    assert (found["text"].outcome, found["text"].base) == ("equal", None)
    assert (found["state"].outcome, found["state"].github, found["state"].local, found["state"].base) == ("moved", None, None, syncvalues.Base("paused", "Todo"))
    assert syncplan.merges(world, C) == {}


def test_a_plan_is_a_function_of_its_world_alone():
    """The same World gives the same plan, in whatever order it holds its local issues, its issues on GitHub and its
    pairs, and planning changes nothing of it."""
    locals = [pc.local(A), pc.local(B, G, title="Changed here"), pc.local(C, H), pc.local(D, H)]
    remotes = [pc.remote(G), pc.remote(H), pc.remote(J)]
    pairs = [pc.cached(B, G, title=(f"Title of {G}", f"Title of {G}")), pc.cached(P, X)]
    world = pc.world(pc.coduck_config(), locals, remotes, pairs)
    kept = copy.deepcopy(world)
    turned = pc.world(pc.coduck_config(), locals[::-1], remotes[::-1], pairs[::-1])

    plan = syncplan.plan(world)

    assert world == kept and plan.world is world
    assert syncplan.plan(world) == plan
    assert replace(syncplan.plan(turned), world=world) == plan
    assert len(plan.steps) > 3 and len(plan.open_items) == 2


def test_keys_that_differ_in_the_zeros_before_a_number_alone_have_one_order():
    """Rule 668: the order of the local keys is one order, in whatever order a World holds its local issues. Two
    files whose names differ in the zeros before a number alone, as `07.md` and `7.md`, stand at the place of that
    number among the others and by their names between the two, so the same plan comes of the same issues, and the
    same file gets its twin where the World allows one create alone."""
    seven, zero_seven, one, zero_one = (f"{pc.FOLDER}/{name}.md" for name in ("7", "07", "issue-1", "issue-01"))
    locals = [pc.local(seven, G, title=f"Title of {G}"), pc.local(zero_seven, H, title=f"Title of {H}"), pc.local(one), pc.local(zero_one)]
    remotes = [pc.remote(G), pc.remote(H)]
    steps = [step("found", zero_seven, H), step("found", seven, G), step("create-github", zero_one, where=REPO), step("create-github", one, where=REPO)]

    plans = [planned(pc.files_config(), found, remotes) for found in (locals, locals[::-1])]
    capped = [planned(pc.files_config(), found, remotes, creates_allowed=1) for found in (locals, locals[::-1])]

    assert [shown(plan.steps) for plan in plans] == [steps] * 2
    assert [(shown(plan.steps), plan.creates_left) for plan in capped] == [(steps[:3], 1)] * 2
