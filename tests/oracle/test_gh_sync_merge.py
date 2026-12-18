"""Rules 643 to 653 of the GitHub sync: the merge of one sync attribute of one pair. `syncvalues.merge` takes the
local value, the value on GitHub and the sync base, which holds both as each side had them when the two were last
equal, compares each side with its own half, and answers what to write to each side and what the base becomes; a
conflict and a merged text that waits are written nowhere until the user's choice settles them. A text is merged by
lines through a merger passed in, here a stand-in that answers the questions of the table and fails on any other, so
that no git runs. Rules 810 and 811: the names of labels and the logins of assignees are compared without regard to
case, so a difference of case alone is written nowhere, each side keeps its own spelling, and what one side removes
is removed on the other in the spelling it has there. The cases are the table of `tests/syncmergecases.py`; no test
here needs a repository, a database or GitHub."""

import copy
import inspect

import pytest

import syncmergecases as mc
from coduck import syncconfig, syncvalues
from coduck.syncconfig import Row

IDS = [f"{case.rule} {case.name}" for case in mc.CASES]
# The outcomes of a merge that write a side, with the sides they write.
WRITES = {"push": ("github",), "pull": ("local",), "merged": ("github", "local")}
# The outcomes of a merge that writes nothing and leaves nothing open, by the number of halves of the base that move.
MOVES = ("equal", "moved", "both")
OUTCOMES = {*MOVES, "conflict", "waits", *WRITES}


class Lines:
    """The stand-in for the merge by lines: it answers the questions of the table, notes each one, and fails on any
    other, so that the merge is held to asking with the base, the local text and the text on GitHub in their
    forms."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, str, str]] = []

    def __call__(self, base: str, ours: str, theirs: str) -> tuple[str, int]:
        self.asked.append((base, ours, theirs))
        assert (base, ours, theirs) in mc.MERGES, "the merge by lines was asked a question the table does not hold"
        return mc.MERGES[base, ours, theirs]


def map_of(name: str | None) -> syncvalues.ValueMap | None:
    if name is None:
        return None
    attribute, rows, statuses, registered, me = mc.MAPS[name]
    found = None if statuses is None else [syncvalues.Status(*status) for status in statuses]
    return syncvalues.value_map(attribute, [Row(local, github) for local, github in rows], statuses=found, registered=registered, me=me)


def base_of(halves: tuple[object, object] | None) -> syncvalues.Base | None:
    return None if halves is None else syncvalues.Base(*halves)


def merged(case: mc.Case, lines: Lines, **changes) -> syncvalues.Merged:
    """The merge of a case, or of the case with some of its values changed; it must change nothing it was given."""
    given = {"local": case.local, "github": case.github, "base": case.base, "taken": case.taken, "confirm": case.confirm, **changes}
    base, taken = base_of(given["base"]), None if given["taken"] is None else syncvalues.Taken(*given["taken"])
    kept = copy.deepcopy((given["local"], given["github"], base, taken))
    answer = syncvalues.merge(case.attribute, given["local"], given["github"], base, map_of(case.map), confirm=given["confirm"], merger=lines, taken=taken)
    assert (given["local"], given["github"], base, taken) == kept
    return answer


def as_table(answer: syncvalues.Merged) -> mc.Merged:
    base = None if answer.base is None else (answer.base.local, answer.base.github)
    return mc.Merged(answer.outcome, answer.github, answer.local, base, answer.merged_text, answer.clashes, answer.unmapped)


def after(case: mc.Case, answer: syncvalues.Merged) -> tuple[object, object]:
    """The two values once the writes of a merge read back as sent: the outcome says which sides are written."""
    sides = WRITES.get(answer.outcome, ())
    return (answer.local if "local" in sides else case.local), (answer.github if "github" in sides else case.github)


def formed(case: mc.Case, values: tuple[object, object] | None) -> tuple[object, object] | None:
    return None if values is None else (syncvalues.form(case.attribute, values[0]), syncvalues.form(case.attribute, values[1]))


def alone(case: mc.Case, value: object, to_github: bool) -> bool:
    """Whether a value of one side has no counterpart on the other, by the map of the case."""
    there = map_of(case.map)
    return there is not None and isinstance(value, str) and (there.github_of(value) if to_github else there.local_of(value)) is None


def folded(attribute: str, value: object) -> object:
    """A value in its form, the names of labels and the logins of assignees without regard to case."""
    formed = syncvalues.form(attribute, value)
    return frozenset(name.casefold() for name in formed) if isinstance(formed, frozenset) else formed


def test_the_table_has_a_case_for_every_rule_of_the_merge_and_every_attribute_with_a_value():
    assert {case.rule for case in mc.CASES} >= {*range(643, 654), 810, 811} - {647}
    assert {case.attribute for case in mc.CASES if case.rule == 810} == {"labels", "milestone"}
    assert {case.attribute for case in mc.CASES if case.rule == 811} == {"assignees"}
    assert {case.attribute for case in mc.CASES} == set(syncconfig.ATTRIBUTES) - {"comments"}
    assert {case.merged.outcome for case in mc.CASES} == OUTCOMES
    assert {case.taken[0] for case in mc.CASES if case.taken is not None} == {"local", "github", "merged", "file"}
    assert len({case.name for case in mc.CASES}) == len(mc.CASES)


def test_the_signature_is_the_one_the_plan_of_a_sync_run_calls():
    parameters = inspect.signature(syncvalues.merge).parameters

    assert list(parameters) == ["attribute", "local", "github", "base", "vmap", "confirm", "merger", "taken"]
    assert [name for name, parameter in parameters.items() if parameter.kind is parameter.KEYWORD_ONLY] == ["confirm", "merger", "taken"]
    assert parameters["taken"].default is None


@pytest.mark.parametrize("case", mc.CASES, ids=IDS)
def test_a_merge_answers_each_case_of_the_table(case):
    """Rule 643: a sync attribute changed on one side reaches the other. Rule 644: one changed on both sides to
    different values is a conflict and is written nowhere. Rule 645: with nothing changed, nothing is written. Rule
    646: nothing is written for a conflict or a merged text that waits until the user's choice settles it. Rule 648:
    one that both sides changed to the same value is written nowhere, and its base moves. Rule 649: labels and
    assignees merge as sets, and do not conflict in a pair that has a base. Rule 650: a text that both sides changed
    is merged by lines, is a conflict only where that merge clashes, and with confirm waits where it does not. Rule
    651: a value is compared, kept and written in its form. Rule 652: the base holds both halves, each side is
    compared with its own, and a write takes the first value of its row. Rule 653: a pair with no base is equal
    where the local value maps to the value on GitHub, and is a conflict otherwise. Rule 810: a local label and a
    label on GitHub that differ only in the case of their letters are the same label: the merge writes nothing for
    that difference, each side keeps its own spelling, which the half of its side of the base takes, and where one
    side removes the label the spelling of the other side is removed; two local labels that differ in case alone
    are one label for GitHub, written once, in the spelling that sorts first; a row holds for every spelling of
    the values it names; and a milestone keeps its exact title. Rule 811: the same holds for an assignee and a
    login, the reviewer's name among them."""
    lines = Lines()

    answer = merged(case, lines)

    assert as_table(answer) == case.merged
    assert lines.asked == ([] if case.asks is None else [case.asks])


@pytest.mark.parametrize("case", mc.CASES, ids=IDS)
def test_a_merge_says_by_its_outcome_which_sides_it_writes(case):
    """The outcome names the sides that are written: push GitHub, pull the local side, merged both, and every other
    outcome none. A side that is not written has no value, and the base stays as it is exactly where nothing moved
    or the pair is left open. Of the merges that write nothing in a pair that has a base, both moves both halves of
    the base, moved one and equal none. The merged text is the merge by lines, in its form, and nothing else, so a
    text was merged by lines and written where an outcome that writes has it."""
    answer = merged(case, Lines())
    sides = WRITES.get(answer.outcome, ())
    was = formed(case, case.base)

    assert answer.outcome in OUTCOMES
    assert "github" in sides or answer.github is None
    assert "local" in sides or answer.local is None
    assert (answer.base is None) == (answer.outcome in ("conflict", "waits") or (answer.outcome == "equal" and case.base is not None))
    assert answer.clashes == (answer.outcome == "conflict" and answer.merged_text is not None)
    assert answer.merged_text is None or (case.asks is not None and answer.merged_text == syncvalues.form("text", mc.MERGES[case.asks][0]))
    if was is not None and answer.outcome in MOVES:
        halves = was if answer.base is None else (answer.base.local, answer.base.github)
        assert answer.outcome == MOVES[sum(half != before for half, before in zip(halves, was, strict=True))]


@pytest.mark.parametrize("case", [case for case in mc.CASES if case.merged.base is not None], ids=[f"{case.rule} {case.name}" for case in mc.CASES if case.merged.base is not None])
def test_after_its_writes_a_merge_finds_nothing_to_do(case):
    """Rules 645 and 652: the base a merge answers is the one the pair has once its writes read back as sent, each
    half the value of its own side, so the next merge of those values on that base writes nothing, moves nothing,
    reports no value again, and asks no merge by lines. Rule 638: one half alone is not the value of its side, that
    of a side whose change waits behind a value with no counterpart on the other side, and it is the half there
    was."""
    first = merged(case, Lines())
    local, github = after(case, first)
    values, was = formed(case, (local, github)), formed(case, case.base)
    lines = Lines()
    assert first.base is not None and values is not None
    halves = (first.base.local, first.base.github)

    again = merged(case, lines, local=local, github=github, base=halves, taken=None)

    waits = [was is not None and halves[at] == was[at] and alone(case, values[1 - at], at == 1) for at in (0, 1)]
    assert [at for at in (0, 1) if halves[at] != values[at] and not waits[at]] == []
    assert as_table(again) == mc.Merged("equal")
    assert lines.asked == []


@pytest.mark.parametrize("case", [case for case in mc.CASES if case.merged.outcome in ("conflict", "waits")], ids=[f"{case.rule} {case.name}" for case in mc.CASES if case.merged.outcome in ("conflict", "waits")])
def test_an_open_item_stays_open_until_a_choice_settles_it(case):
    """Rule 646: a conflict and a merged text that waits write nothing and leave the base as it is, so the next merge
    of the same values is the same open item, however often it is made; the user's choice of a side alone settles it,
    and then the side chosen is the value of both. Rule 810: a label that the two sides spell in different cases
    keeps the spelling of each side through that choice."""
    first, second = merged(case, Lines()), merged(case, Lines())
    settled = merged(case, Lines(), taken=("local", None))
    local, github = after(case, settled)
    there = map_of(case.map)

    assert as_table(first) == as_table(second) == case.merged
    assert (first.github, first.local, first.base) == (None, None, None)
    assert settled.outcome == "push" and settled.base is not None
    assert local == case.local
    if isinstance(local, str) and isinstance(github, str) and there is not None:
        assert there.same(local, github)
    elif case.rule in (810, 811):
        assert folded(case.attribute, local) == folded(case.attribute, github)
    else:
        assert syncvalues.form(case.attribute, local) == syncvalues.form(case.attribute, github)


@pytest.mark.parametrize("series", mc.SERIES, ids=[f"{series.rule} {series.name}" for series in mc.SERIES])
def test_a_change_that_waits_behind_a_value_with_no_counterpart_stays_a_change(series):
    """Rules 638 and 644: while one side holds a value with no counterpart, what the other side changes is written
    nowhere, and the base does not take it: its half stays, so the change stays one. It is named no second time, it
    is no change any more once that side holds its old value again, and where the value with no counterpart goes it
    is equal to what comes after it or a conflict with it, never overwritten. So no merge after it writes over a
    value that reached the other side nowhere, but by the user's choice."""
    assert one_after_the_other(series) == [step.merged for step in series.steps]


def one_after_the_other(series: mc.Series) -> list[mc.Merged]:
    """The merges of a series, each on the base the one before answered, or on the base that one was merged on
    where it answered none."""
    base, answers = series.base, []
    for step in series.steps:
        taken = None if step.taken is None else syncvalues.Taken(*step.taken)
        answer = syncvalues.merge(series.attribute, step.local, step.github, base_of(base), map_of(series.map), confirm=False, merger=Lines(), taken=taken)
        answers.append(as_table(answer))
        base = base if answer.base is None else (answer.base.local, answer.base.github)
    return answers


@pytest.mark.parametrize("series", mc.SPELLINGS, ids=[f"{series.rule} {series.name}" for series in mc.SPELLINGS])
def test_a_label_and_a_login_keep_the_spelling_of_each_side_from_merge_to_merge(series):
    """Rules 810 and 811: a label added locally that the repository on GitHub holds in another case is attached
    there in GitHub's spelling. The next merge reads that spelling as no change: it writes nothing and moves the
    half of GitHub of the base, the merge after it finds nothing to do, and the label taken off locally is taken
    off GitHub. A pair with no base whose values differ in case alone is equal, and what either side changes after
    that reaches the other, each side in its own spelling. The same holds for the login of an assignee."""
    assert one_after_the_other(series) == [step.merged for step in series.steps]
    assert {series.rule for series in mc.SPELLINGS} == {810, 811}


@pytest.mark.parametrize("case", [case for case in mc.CASES if case.rule in (810, 811) and case.attribute != "milestone"], ids=[f"{case.rule} {case.name}" for case in mc.CASES if case.rule in (810, 811) and case.attribute != "milestone"])
def test_a_merge_writes_no_spelling_of_a_name_that_its_side_holds_in_another_case(case):
    """Rules 810 and 811: a merge never writes a difference of case alone. A set written to a side holds no name
    in another spelling than the side held it in before the write, and a set written to GitHub holds each name
    once without regard to case."""
    answer = merged(case, Lines())
    before = {"local": syncvalues.form(case.attribute, case.local), "github": syncvalues.form(case.attribute, case.github)}
    written = {"local": answer.local, "github": answer.github}

    for side in WRITES.get(answer.outcome, ()):
        held, new = before[side], written[side]
        assert isinstance(held, frozenset) and isinstance(new, frozenset)
        respelled = [name for name in new if name not in held and name.casefold() in {one.casefold() for one in held}]
        assert respelled == []
        if side == "github":
            assert len({name.casefold() for name in new}) == len(new)


def test_a_merge_of_one_sync_attribute_takes_no_value_of_another():
    """Rule 647: fields and excluded_fields decide which sync attributes are merged and written, and the plan of a
    sync run calls the merge for those alone. A merge is a function of the values of its own sync attribute: of a
    pair that differs in its title, its state and its labels, a sync config that syncs the title alone writes the
    title alone, and what the pair holds in its other sync attributes changes nothing of that merge."""
    local = {"title": mc.TWICE, "state": "complete", "labels": frozenset({"bug", "docs"})}
    github = {"title": mc.ONCE, "state": "S_3", "labels": frozenset({"bug"})}
    base = {"title": (mc.ONCE, mc.ONCE), "state": ("todo", "S_3"), "labels": (frozenset({"bug"}), frozenset({"bug"}))}
    maps = {"title": None, "state": map_of("states"), "labels": map_of("labels")}

    def merges(fields: frozenset[str], pair: dict) -> dict[str, syncvalues.Merged]:
        return {attribute: syncvalues.merge(attribute, pair[attribute], github[attribute], syncvalues.Base(*base[attribute]), maps[attribute], confirm=False, merger=Lines()) for attribute in syncconfig.ATTRIBUTES if attribute in fields}

    title_alone = merges(frozenset({"title"}), local)
    other_state = merges(frozenset({"title"}), {**local, "state": "cancelled", "labels": frozenset()})
    every = merges(frozenset({"title", "state", "labels"}), local)

    assert title_alone == other_state == {"title": syncvalues.Merged("push", mc.TWICE, None, syncvalues.Base(mc.TWICE, mc.TWICE))}
    assert {attribute: (answer.outcome, answer.github) for attribute, answer in every.items()} == {"title": ("push", mc.TWICE), "state": ("push", "S_6"), "labels": ("push", frozenset({"bug", "docs"}))}
    assert every["title"] == title_alone["title"]


def test_a_merge_by_lines_is_asked_only_where_both_sides_changed_a_text():
    """Rule 650: the merge by lines is asked once, for a text that both sides changed to different texts in a pair
    that has a base, and for no other sync attribute and no other row of the table of the merge."""
    asked = [case for case in mc.CASES if case.asks is not None]

    assert {case.attribute for case in asked} == {"text"}
    assert [case.name for case in asked if case.base is None or syncvalues.form("text", case.local) in (syncvalues.form("text", case.github), syncvalues.form("text", case.base[0]))] == []
    assert [case.name for case in mc.CASES if case.attribute == "text" and case.base is not None and case.asks is None and case.merged.outcome not in ("equal", "push", "pull", "both")] == []
