"""Rules 635 to 642 of the GitHub sync: the attribute value mappings, which say for one sync attribute which local
values and which values on GitHub mean the same. `syncvalues.value_map` makes the map of a sync attribute from the
rows of the sync config, the issue statuses of the twin's repository, the ids their names were bound to and the
reviewer's name with the login; the map answers what a value is written as on the other side and whether two values
mean the same; `syncvalues.form` gives the form in which a value is compared, kept and written, and
`syncvalues.described` the form in which it is printed. Rules 810 and 811: a map compares the names of labels and
the logins of assignees without regard to case, and every other value as it is written, and the three pure
modules of the GitHub sync compare them so in one place, `syncconfig.folded`. Rule 812: `syncvalues.as_sent` says
whether what GitHub answered to a write is the value that was sent. The cases are the tables of
`tests/syncvaluecases.py`; no test here needs a repository, a database or GitHub."""

import ast
import copy
import dataclasses
import inspect

import pytest

import syncvaluecases as vc
from coduck import issues, syncconfig, syncplan, syncvalues
from coduck.syncconfig import Row

IDS = [f"{case.rule} {case.name}" for case in vc.MAPS]
# The methods of a string that change the case of its letters.
CASE_CHANGES = ("casefold", "lower", "upper")


def rows_of(rows) -> tuple[Row, ...]:
    return tuple(Row(local, github) for local, github in rows)


def statuses_of(statuses) -> list[syncvalues.Status] | None:
    return None if statuses is None else [syncvalues.Status(*status) for status in statuses]


def mapped(case: vc.Map) -> syncvalues.ValueMap:
    """The map of a case of the table; the making must change nothing of what it was given."""
    rows, statuses, registered = rows_of(case.rows), statuses_of(case.statuses), copy.deepcopy(case.registered)
    kept = copy.deepcopy((rows, statuses, registered))
    vmap = syncvalues.value_map(case.attribute, rows, statuses=statuses, registered=registered, me=case.me)
    assert (rows, statuses, registered) == kept
    return vmap


def answers(vmap: syncvalues.ValueMap, case: vc.Map) -> tuple[dict, dict, list, list]:
    """What a map answers for the values a case asks about: what each is written as on the other side, and the pairs
    of the case that it does not answer as the case says."""
    github_of = {local: vmap.github_of(local) for local in case.github_of}
    local_of = {github: vmap.local_of(github) for github in case.local_of}
    return github_of, local_of, [pair for pair in case.same if not vmap.same(*pair)], [pair for pair in case.differ if vmap.same(*pair)]


def test_the_table_has_a_case_for_every_rule_and_every_mapped_attribute():
    assert {case.rule for case in vc.MAPS} == {*range(635, 643), 810, 811, 840}
    assert {case.attribute for case in vc.MAPS} == set(syncconfig.MAPPED)
    assert {case.attribute for case in vc.MAPS if case.rule == 810} == set(syncconfig.MAPPED) - {"assignees"}
    assert {case.attribute for case in vc.MAPS if case.rule == 811} == {"assignees"}
    assert {case.attribute for case in vc.MAPS if case.rule == 840} == {"assignees"}
    assert len({case.name for case in vc.MAPS}) == len(vc.MAPS)


@pytest.mark.parametrize("case", vc.MAPS, ids=IDS)
def test_a_value_map_answers_each_case_of_the_table(case):
    """Rule 635: without rows a state maps to an issue status by the built-in table, in both directions. Rule 636:
    several values of one side that map to one value of the other all mean the same as it. Rule 637: a row of the
    sync config takes over only the values that it names, and the rest of a built-in row stays. Rule 638: a value
    that no row gives a counterpart has none. Rule 639: without issue statuses a state is open or closed with a
    reason, by the name of its row's status, and an issue with no issue status is read by its open or closed state.
    Rule 640: a row is bound to the id its status name had when the list was first read. Rule 641: a label and a
    milestone keep their names, and that default counts as a built-in row for each value. Rule 642: in CoDuck the
    reviewer's name stands for the login, and every other assignee is copied as the text it is unless a row maps
    it. Rule 810: a label and a label on GitHub that differ only in the case of their letters are the same label,
    a row holds for every spelling of the values it names, and each side keeps the spelling it has; a milestone
    and a state are compared as they are written. Rule 811: the same holds for an assignee and a login, the
    reviewer's name among them. Rule 840: a local assignee written as the login that the reviewer's name stands for
    is the reviewer, so that login is written to GitHub as it is, while it arrives as the reviewer's name."""
    vmap = mapped(case)

    assert answers(vmap, case) == (case.github_of, case.local_of, [], [])
    assert vmap.attribute == case.attribute


@pytest.mark.parametrize("case", vc.MAPS, ids=IDS)
def test_a_value_is_written_as_a_value_that_means_the_same(case):
    """What a map writes a value as on the other side means the same as that value, in both directions, so that a
    write that reads back as sent leaves the pair equal."""
    vmap = mapped(case)

    assert [local for local, github in case.github_of.items() if github is not None and not vmap.same(local, github)] == []
    assert [github for github, local in case.local_of.items() if local is not None and not vmap.same(local, github)] == []


@pytest.mark.parametrize("case", vc.MAPS, ids=IDS)
def test_the_values_on_github_that_a_map_names_for_a_local_value_are_those_that_mean_the_same(case):
    """Rule 850: `githubs_of` gives every value on GitHub that means the same as a local value, which is what a
    look may ask GitHub for in the place of a local value of a filter: each value it gives means the same as the
    local one, and of all the values the case knows, in every case of their letters, none that it leaves out
    does."""
    vmap = mapped(case)
    known = {*case.github_of, *case.local_of, *(value for pair in (*case.same, *case.differ) for value in pair), *syncvalues.PLAIN}
    known |= {value for row in (*vmap.rows, *vmap.reads) for value in (*row.local, *row.github)} | {value for value in (*case.github_of.values(), *case.local_of.values()) if value is not None}
    known |= {changed for value in known for changed in (value.upper(), value.lower())}

    for local in sorted(known):
        named = vmap.githubs_of(local)
        folded = {syncconfig.folded(case.attribute, value) for value in named}
        assert [value for value in named if not vmap.same(local, value)] == [], local
        assert sorted(value for value in known if vmap.same(local, value) and syncconfig.folded(case.attribute, value) not in folded) == [], local
        assert len(folded) == len(named), local


def test_the_signatures_are_those_the_other_modules_of_the_sync_call():
    assert list(inspect.signature(syncvalues.value_map).parameters) == ["attribute", "rows", "statuses", "registered", "me"]
    assert [name for name, parameter in inspect.signature(syncvalues.value_map).parameters.items() if parameter.kind is parameter.KEYWORD_ONLY] == ["statuses", "registered", "me"]
    assert list(inspect.signature(syncvalues.form).parameters) == ["attribute", "value"]
    assert list(inspect.signature(syncvalues.described).parameters) == ["attribute", "value"]
    assert list(inspect.signature(syncvalues.as_sent).parameters) == ["attribute", "sent", "answer"]
    assert [list(inspect.signature(method).parameters) for method in (syncvalues.ValueMap.github_of, syncvalues.ValueMap.local_of, syncvalues.ValueMap.same)] == [["self", "local"], ["self", "github"], ["self", "local", "github"]]


def test_the_data_classes_hold_the_fields_the_other_modules_of_the_sync_read():
    """A map is made of three fields, its sync attribute, its rows and whether a value that no row names maps to
    itself; `reads`, which a state map alone fills, comes after them with a default, so that a map made of the three
    stays one."""
    fields = {made.__name__: [field.name for field in dataclasses.fields(made)] for made in (syncvalues.Status, syncvalues.ValueMap, syncvalues.Base, syncvalues.Taken, syncvalues.Merged)}

    assert fields == {
        "Status": ["id", "number", "name", "category"],
        "ValueMap": ["attribute", "rows", "identity", "reads"],
        "Base": ["local", "github"],
        "Taken": ["side", "text"],
        "Merged": ["outcome", "github", "local", "base", "merged_text", "clashes", "unmapped"],
    }
    assert {field.name: field.default for field in dataclasses.fields(syncvalues.ValueMap) if field.default is not dataclasses.MISSING} == {"reads": ()}
    assert {field.name: field.default for field in dataclasses.fields(syncvalues.Merged) if field.default is not dataclasses.MISSING} == {"merged_text": None, "clashes": False, "unmapped": ()}


def test_the_built_in_table_is_that_of_the_design_over_the_states_of_an_issue():
    """Rule 635: the built-in table holds the seven states of an issue of CoDuck and the eight issue statuses that
    GitHub's API names, in the six rows of the design. The module is pure and cannot import issues, so it repeats the
    states."""
    assert syncvalues.STATES == issues.ISSUE_STATES == vc.STATES
    assert syncvalues.BUILT_IN == rows_of(vc.BUILT_IN)
    assert syncvalues.STATUSES == tuple(name for _, _, name, _ in vc.EIGHT)
    assert syncvalues.PLAIN == vc.PLAIN


def test_the_built_in_table_is_the_one_the_check_of_two_sync_configs_reads():
    """Rule 635: syncconfig holds the built-in table too, as `STATE_ROWS`, for the check that two sync configs of one
    local issue store map no value differently, and the two tables are the same."""
    assert vars(syncconfig)["STATE_ROWS"] == syncvalues.BUILT_IN


def test_a_label_and_a_login_are_compared_without_regard_to_case_in_one_place():
    """Rules 810 and 811: `syncconfig.folded` gives what a value is compared by, the name of a label and a login, of
    an assignee or of the author that a filter names, without regard to the case of its letters, and every other
    value as it is written. It is the one place of the three pure modules of the GitHub sync that changes the case
    of a letter, so the checks of a sync config, an attribute value mapping, the merge and the filters compare a
    name in one way: `syncvalues` holds that very function, and no other function of the three, and nothing
    outside their functions, names a method of a string that changes case."""
    changing = {}
    for module in (syncconfig, syncvalues, syncplan):
        tree = ast.parse(inspect.getsource(module))
        named = [node for node in ast.walk(tree) if isinstance(node, ast.Attribute) and node.attr in CASE_CHANGES]
        inside = sorted({function.name for function in ast.walk(tree) if isinstance(function, ast.FunctionDef) and any(node in named for node in ast.walk(function))})
        changing[module.__name__] = (len(named), inside)

    assert {attribute: syncconfig.folded(attribute, "Kind-Docs \u00c4") for attribute in (*syncconfig.ATTRIBUTES, "author")} == {
        **dict.fromkeys(syncconfig.ATTRIBUTES, "Kind-Docs \u00c4"),
        **dict.fromkeys(("labels", "assignees", "author"), "kind-docs \u00e4"),
    }
    assert syncvalues.folded is syncconfig.folded
    assert changing == {"coduck.syncconfig": (1, ["folded"]), "coduck.syncvalues": (0, []), "coduck.syncplan": (0, [])}


def test_a_state_has_no_default_and_every_other_mapped_attribute_has_one():
    """Rules 638 and 641: a state that no row names has no counterpart, for CoDuck and for files alike, while a
    label, an assignee and a milestone that no row names map to themselves."""
    made = {
        "state with statuses": syncvalues.value_map("state", (), statuses=statuses_of(vc.EIGHT), registered=vc.BOUND),
        "state without": syncvalues.value_map("state", ()),
        "state of files": syncvalues.value_map("state", rows_of(((("doing",), ("In progress",)),))),
        "labels": syncvalues.value_map("labels", ()),
        "assignees": syncvalues.value_map("assignees", (), me=vc.ME),
        "milestone": syncvalues.value_map("milestone", ()),
    }

    assert {name: vmap.identity for name, vmap in made.items()} == {"state with statuses": False, "state without": False, "state of files": False, "labels": True, "assignees": True, "milestone": True}


@pytest.mark.parametrize("case", [case for case in vc.MAPS if case.attribute == "state"], ids=[f"{case.rule} {case.name}" for case in vc.MAPS if case.attribute == "state"])
def test_a_state_is_written_to_github_as_an_issue_status_or_as_open_or_closed_never_as_both(case):
    """Rule 639: where the repository has issue statuses, a state is written as the id of one and never as open or
    closed; where it has none, as open, closed as completed or closed as not planned, and never as a duplicate."""
    vmap = mapped(case)
    words = {*vc.STATES, *(local for row in case.rows for local in row[0])}
    written = {vmap.github_of(word) for word in words} - {None}

    if not case.statuses:
        assert written <= {"open", "closed:completed", "closed:not_planned"}
    else:
        assert written <= {status[0] for status in case.statuses}


def test_a_map_made_of_three_fields_answers_by_its_rows():
    """A map is its sync attribute, its rows and whether a value that no row names maps to itself, and one made of
    those three answers as the map of the same rows that value_map makes."""
    rows = rows_of(((("bug", "defect"), ("kind/bug",)), (("wish",), ())))
    by_hand = syncvalues.ValueMap("labels", rows, True)
    states = syncvalues.ValueMap("state", syncvalues.BUILT_IN, False)

    assert [by_hand.github_of(label) for label in ("bug", "defect", "wish", "docs", "kind/bug")] == ["kind/bug", "kind/bug", None, "docs", None]
    assert [by_hand.local_of(label) for label in ("kind/bug", "docs", "bug", "wish")] == ["bug", "docs", None, None]
    assert [by_hand.same(*pair) for pair in (("defect", "kind/bug"), ("docs", "docs"), ("bug", "bug"), ("wish", "wish"))] == [True, True, False, False]
    assert (states.github_of("in progress"), states.local_of("In review"), states.same("paused", "Todo"), states.github_of("doing")) == ("In progress", "in progress", True, None)


def test_a_value_with_no_counterpart_is_neither_written_nor_removed_and_is_reported_once():
    """Rule 638: after a row of bug and defect, a local label defect has no counterpart. A merge leaves it where it
    is, writes it nowhere and names it; the next merge, on the base the first one gave, names it no more, while
    every other label of the issue syncs as usual."""
    vmap = syncvalues.value_map("labels", rows_of(((("bug",), ("defect",)),)))

    def never(base: str, ours: str, theirs: str) -> tuple[str, int]:
        raise AssertionError("a set is not merged by lines")

    local, github = frozenset({"bug", "defect", "docs"}), frozenset({"defect"})
    first = syncvalues.merge("labels", local, github, syncvalues.Base(frozenset({"bug"}), frozenset({"defect"})), vmap, confirm=False, merger=never)
    again = syncvalues.merge("labels", local, first.github, first.base, vmap, confirm=False, merger=never)
    removed = syncvalues.merge("labels", local - {"docs"}, first.github, first.base, vmap, confirm=False, merger=never)

    assert (first.outcome, first.github, first.local, first.unmapped) == ("push", frozenset({"defect", "docs"}), None, ("defect",))
    assert first.base == syncvalues.Base(local, frozenset({"defect", "docs"}))
    assert (again.outcome, again.github, again.local, again.base, again.unmapped) == ("equal", None, None, None, ())
    assert (removed.outcome, removed.github, removed.local, removed.unmapped) == ("push", frozenset({"defect"}), None, ())


@pytest.mark.parametrize(("attribute", "value", "formed"), vc.FORMS, ids=[f"{n} {attribute}" for n, (attribute, _, _) in enumerate(vc.FORMS, start=1)])
def test_a_value_is_compared_in_one_form(attribute, value, formed):
    """Rule 651: a text has its line endings made equal and no blank lines at its two ends, and keeps everything
    else, the blanks at the end of a line among it; a title has each run of blanks made one and none at its ends; a
    set is a frozenset; a milestone is a string or None; and a form is its own form."""
    kept = copy.deepcopy(value)

    assert syncvalues.form(attribute, value) == formed
    assert type(syncvalues.form(attribute, value)) is type(formed)
    assert syncvalues.form(attribute, formed) == formed
    assert value == kept


def test_every_sync_attribute_with_a_value_has_a_form():
    assert {attribute for attribute, _, _ in vc.FORMS} == set(syncconfig.ATTRIBUTES) - {"comments"}
    assert {attribute for attribute, _, _ in vc.DESCRIBED} == set(syncconfig.ATTRIBUTES) - {"comments"}


@pytest.mark.parametrize(("attribute", "value", "printed"), vc.DESCRIBED, ids=[f"{n} {attribute}" for n, (attribute, _, _) in enumerate(vc.DESCRIBED, start=1)])
def test_a_value_is_printed_as_json_can_hold_it(attribute, value, printed):
    """A text is printed as the number of its lines and the SHA-256 of its form, a set as a sorted list, and every
    other value as its form."""
    assert syncvalues.described(attribute, value) == printed
    assert type(syncvalues.described(attribute, value)) is type(printed)


@pytest.mark.parametrize(("attribute", "sent", "answer", "same"), vc.ANSWERS, ids=[f"{n} {attribute}" for n, (attribute, _, _, _) in enumerate(vc.ANSWERS, start=1)])
def test_an_answer_of_github_is_the_value_sent_where_it_differs_in_case_alone(attribute, sent, answer, same):
    """Rule 812: GitHub attaches the label of the repository whose name differs from the one sent only in case, and
    names a login in its own spelling, so an answer to a write of labels or assignees is the value sent where the
    two hold the same names without regard to case; one that lacks a name, or holds another, is not. Every other
    value is compared in its form and as it is written, a milestone among them. Neither value is changed."""
    kept = copy.deepcopy((sent, answer))

    assert syncvalues.as_sent(attribute, sent, answer) is same
    assert syncvalues.as_sent(attribute, answer, sent) is same
    assert (sent, answer) == kept


def test_the_table_of_answers_holds_every_sync_attribute_with_a_value_both_ways():
    assert {attribute for attribute, _, _, _ in vc.ANSWERS} == set(syncconfig.ATTRIBUTES) - {"comments"}
    assert {(attribute, same) for attribute, _, _, same in vc.ANSWERS} == {(attribute, same) for attribute in set(syncconfig.ATTRIBUTES) - {"comments"} for same in (True, False)}


def test_a_value_is_the_answer_to_itself_whatever_its_form():
    """Rule 812: a write that reads back as it was sent is no failure, for every value of the table of forms."""
    assert [(attribute, value) for attribute, value, formed in vc.FORMS if not syncvalues.as_sent(attribute, value, formed)] == []
