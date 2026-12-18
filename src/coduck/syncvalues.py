"""The values of the sync attributes of the GitHub sync, rules 635 to 653: the built-in table of states, the
attribute value mappings, which say which local values and which values on GitHub mean the same, the form in which
two values are compared, the sync base of a pair with its two halves, and the merge of one sync attribute of one
pair. A text is merged by lines through a merger passed in, so the module runs no git. It is pure, rule 582, as
syncconfig.py is: of CoDuck's modules it imports common, without its names that run git or read outside, model,
tasks and syncconfig alone.

The value of a sync attribute is a string for `title` and `text`; for `state` a local state, or on GitHub the id of
an issue status or a word of `PLAIN`; a frozenset for `labels` and `assignees`; a string or None for `milestone`;
and a bool for `projects`.

An attribute value mapping is a `ValueMap`, which `value_map` makes of the rows of a sync config. Without rows a
state maps by the built-in table, in both directions (rule 635), and a label, an assignee and a milestone keep their
names (rule 641), but in CoDuck the reviewer's name stands for a login (rule 642), and a local assignee written as
that login is the reviewer (rule 840). Several values of one side that
map to one value of the other all mean the same as it (rule 636). A row takes over only the values that it names
(rule 637), and a value that is left with no counterpart is never written to the other side, never removed from its
own and reported once (rule 638). Where a repository has no issue statuses a state is open or closed with a reason,
and an issue with no issue status is read by that (rule 639); where it has them a row is bound to the id that its
status name had when the list was first read (rule 640).

`merge` compares each side with its own half of the sync base (rule 652). What one side changed reaches the other
(rule 643), what both changed to different values is a conflict (rule 644), what neither changed writes nothing
(rule 645), and what both changed to the same value writes nothing and moves the base (rule 648). What one side
changed while the other holds a value with no counterpart is written nowhere and stays a change: its half of the
base stays, and the half of the other side alone takes the value with no counterpart (rules 638 and 644). A conflict
and a merged text that waits are written nowhere until the user's choice settles them (rule 646). Labels and
assignees merge as sets (rule 649), a text by lines (rule 650), each value in its form (rule 651), and a pair with no
base is equal where its two values mean the same and a conflict otherwise (rule 653). A merge reads the values of its
own sync attribute alone, so a sync run merges exactly the sync attributes its sync config holds (rule 647).

GitHub knows a label and a login without regard to the case of their letters, so the names of labels and the logins
of assignees are compared that way, by `syncconfig.folded` alone, and every other value as it is written, a
milestone and a state among them (rules 810 and 811). A local label and a label on GitHub that differ in case alone
are the same label: a map counts them as the same, a row holds for every spelling of the values it names, the merge
writes nothing for that difference, each side keeps its own spelling, which the half of its side of the base takes,
and what one side removes is removed on the other in the spelling it has there. Two local labels that differ in
case alone are one label for GitHub, which is written there once, in the spelling that sorts first. `as_sent` says
whether what GitHub answered to a write is the value that was sent (rule 812)."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass

from coduck.syncconfig import Row, folded

# The states of an issue in CoDuck, as issues.ISSUE_STATES holds them, which a pure module cannot import.
STATES = ("inbox", "proposed", "todo", "in progress", "paused", "complete", "cancelled")
# The issue statuses that GitHub's API names.
STATUSES = ("Draft", "Backlog", "Todo", "In progress", "In review", "Done", "Not planned", "Duplicate")
BUILT_IN = (
    Row(("inbox",), ("Backlog",)),
    Row(("proposed",), ("Draft",)),
    Row(("todo", "paused"), ("Todo",)),
    Row(("in progress",), ("In progress", "In review")),
    Row(("complete",), ("Done",)),
    Row(("cancelled",), ("Not planned", "Duplicate")),
)
# The state of an issue on GitHub in a repository without issue statuses: open, or closed with its reason.
PLAIN = ("open", "closed:completed", "closed:not_planned", "closed:duplicate")
OPEN, COMPLETED, NOT_PLANNED, DUPLICATE = PLAIN
# Rule 639: the words of PLAIN that an issue status stands for by its name, the first being the one written; every
# other name stands for open.
CLOSED = {"Done": (COMPLETED,), "Not planned": (NOT_PLANNED, DUPLICATE), "Duplicate": (NOT_PLANNED, DUPLICATE)}
# The sync attributes whose value is a set.
SETS = ("labels", "assignees")
BLANKS = " \t"
BLANK_RUN = re.compile(f"[{BLANKS}]+")
# What a value is written as on the other side where it has no counterpart there.
ABSENT = object()


def beside(attribute: str, values: Iterable[str], others: Iterable[str]) -> set[str]:
    """Rules 810 and 811: the labels or assignees that the others hold in no case."""
    held = {folded(attribute, other) for other in others}
    return {value for value in values if folded(attribute, value) not in held}


def once(attribute: str, values: Iterable[str]) -> set[str]:
    """Rules 810 and 811: each label or assignee once without regard to case, in the spelling that sorts first."""
    return set({folded(attribute, value): value for value in sorted(values, reverse=True)}.values())


@dataclass(frozen=True)
class Status:
    """An issue status of a repository on GitHub: its node id in GraphQL, its id in REST, None where it is not
    known, as for every one that GitHub's GraphQL API lists, its name and the key of its category."""

    id: str
    number: int | None
    name: str
    category: str


@dataclass(frozen=True)
class ValueMap:
    """The attribute value mapping of one sync attribute as a sync run uses it: its rows, and whether a value that
    no row names maps to itself. Of the rows of a sync config and the built-in rows, a value stands in one row at
    most on each side, and a row with values on one side alone names no counterpart for them. For `state` the values
    on GitHub are ids of issue statuses or words of `PLAIN`. Where the repository has issue statuses, each of those
    rows stands twice: with the ids of its issue statuses, and after all the rows of ids with the words of `PLAIN`
    that its issue statuses stand for, by which an issue with no issue status means the same as a local state. So
    `github_of` finds a local state in its row of ids first, and never writes it as a word of `PLAIN` there. Several
    rows hold one word of `PLAIN`, so `reads` says which local value each word is written as locally, in rows of
    that one local value, which then means the same as the word too. `reads` is read for that alone, and a map made
    without it answers by its rows. Rules 810 and 811: the map of `labels` and that of `assignees` compare a value
    with those of a row, and two values with each other, without regard to case, and answer a value that no row
    names in the spelling it was given in."""

    attribute: str
    rows: tuple[Row, ...]
    identity: bool
    reads: tuple[Row, ...] = ()

    def github_of(self, local: str) -> str | None:
        """Rule 652: the value that a local value is written as on GitHub, the first value on GitHub of its row, or
        the value itself where no row names it and the map has that default; None where it has no counterpart."""
        for row in self.rows:
            if self.holds(row.local, local):
                return row.github[0] if row.github else None
        return None if self.named(local) else local

    def local_of(self, github: str) -> str | None:
        """Rule 652: the value that a value on GitHub is written as locally, the first local value of its row, or
        the value itself where no row names it and the map has that default; None where it has no counterpart."""
        for row in (*self.reads, *self.rows):
            if self.holds(row.github, github):
                return row.local[0] if row.local else None
        return None if self.named(github) else github

    def same(self, local: str, github: str) -> bool:
        """Rule 636: whether a local value and a value on GitHub mean the same: a row holds both, or no row names
        either and the two are one string of a map with that default, a label and an assignee without regard to
        case (rules 810 and 811)."""
        if any(self.holds(row.local, local) and self.holds(row.github, github) for row in (*self.rows, *self.reads)):
            return True
        return folded(self.attribute, local) == folded(self.attribute, github) and not self.named(local)

    def githubs_of(self, local: str) -> tuple[str, ...]:
        """Rule 850: every value on GitHub that means the same as a local value (`same`), each once: those of the
        rows that name the local value, and the value itself where no row names it and the map has that default.
        A label and an assignee stand for themselves in every case (rules 810 and 811)."""
        found = [value for row in (*self.rows, *self.reads) if self.holds(row.local, local) for value in row.github]
        return tuple({folded(self.attribute, value): value for value in (*found, *(() if self.named(local) else (local,)))}.values())

    def named(self, value: str) -> bool:
        """Rule 641: whether a value does not map to itself: the map has no such default, or a row names the value
        on either side, since the default counts as a built-in row for each value, which a row takes the value out
        of."""
        return not self.identity or any(self.holds(row.local, value) or self.holds(row.github, value) for row in self.rows)

    def holds(self, values: Sequence[str], value: str) -> bool:
        """Whether one side of a row names a value, a label and an assignee without regard to case (rules 810 and
        811)."""
        return folded(self.attribute, value) in {folded(self.attribute, one) for one in values}


def taken_over(attribute: str, rows: Sequence[Row], built_in: Sequence[Row]) -> tuple[Row, ...]:
    """Rule 637: the rows of a sync config before the built-in rows, each built-in row without the values that a row
    of the sync config names on that side, an assignee in any case (rule 811). A built-in row left with values on
    one side alone names no counterpart for them, and one left with none is gone."""
    local = {folded(attribute, value) for row in rows for value in row.local}
    github = {folded(attribute, value) for row in rows for value in row.github}
    rest = (Row(tuple(value for value in row.local if folded(attribute, value) not in local), tuple(value for value in row.github if folded(attribute, value) not in github)) for row in built_in)
    return (*rows, *(row for row in rest if row.local or row.github))


def own_row(rows: Sequence[Row], me: tuple[str, str]) -> Row:
    """Rules 642 and 840: the built-in row of the reviewer's name in CoDuck. The login it stands for is a second
    local value of the row, since a local assignee written as that login is the reviewer: both local spellings map
    to the login, the login arrives as the reviewer's name, the first of the two, and a local issue that names
    either holds the login already. The login is there as another spelling of the name, so the row holds the name
    alone where a row of the sync config names the reviewer's name: the login is then left with no counterpart, as
    rule 642 has it. A reviewer's name that is the login is one value."""
    name, login = me
    alone = folded("assignees", name) in {folded("assignees", login), *(folded("assignees", value) for row in rows for value in row.local)}
    return Row((name,) if alone else (name, login), (login,))


def plain_of(names: Sequence[str]) -> tuple[str, ...]:
    """Rule 639: the words of `PLAIN` that the issue statuses of one row stand for by their names, the first being
    the one written: Done is closed as completed, Not planned and Duplicate are closed as not planned, which an
    issue closed as a duplicate means too, and every other name is open."""
    return tuple(dict.fromkeys(word for name in names for word in CLOSED.get(name, (OPEN,))))


def read_as(rows: Sequence[Row], status: str, state: str) -> str:
    """Rule 639: the first local value of the row that names an issue status, or a state where that row holds no
    local value."""
    return next((row.local[0] for row in rows if status in row.github and row.local), state)


def value_map(attribute: str, rows: Sequence[Row], *, statuses: Sequence[Status] | None = None, registered: Mapping[str, str] | None = None, me: tuple[str, str] | None = None) -> ValueMap:
    """The attribute value mapping of a sync attribute, of the rows its sync config holds for it. Rule 641: a label,
    a milestone and an assignee that no row names keep their names. Rule 642: `me` is the reviewer's name in CoDuck
    and the login it stands for, None for files, and counts as a built-in row, which holds the login as a second
    local value (rule 840, `own_row`). Rule 635: a state maps by the rows
    and the built-in table. Rule 640: `statuses` is the list of the twin's repository, and `registered` the id each
    status name was bound to when that list was first read; a name that was not bound, and one whose id the list
    holds no more, has no counterpart, and where nothing was bound, None, a name goes by the list as it is. Rule
    639: where the repository has no issue statuses, `statuses` None or a list that holds none, a state is written
    as a word of `PLAIN`; and read back, open is `inbox`, closed as completed the first local value of the row of
    Done, else `complete`, and closed as not planned or as a duplicate the first local value of the row of Not
    planned, else `cancelled`."""
    if attribute != "state":
        return ValueMap(attribute, taken_over(attribute, rows, () if attribute != "assignees" or me is None else (own_row(rows, me),)), True)
    named = taken_over(attribute, rows, BUILT_IN)
    plain = tuple(Row(row.local, plain_of(row.github)) for row in named)
    reads = (Row(("inbox",), (OPEN,)), Row((read_as(named, "Done", "complete"),), (COMPLETED,)), Row((read_as(named, "Not planned", "cancelled"),), (NOT_PLANNED, DUPLICATE)))
    if not statuses:
        return ValueMap(attribute, plain, False, reads)
    held = {status.id for status in statuses}
    bound = {status.name: status.id for status in statuses} if registered is None else registered
    by_id = tuple(Row(row.local, tuple(dict.fromkeys(bound[name] for name in row.github if bound.get(name) in held))) for row in named)
    return ValueMap(attribute, (*by_id, *plain), False, reads)


def text_form(value: object) -> str:
    """Rule 651: a text with its line endings made equal and without the blank lines at its two ends; everything
    else is as its writer left it, the blanks at the end of a line among it."""
    lines = ("" if value is None else str(value)).replace("\r\n", "\n").replace("\r", "\n").split("\n")
    first = next((at for at, line in enumerate(lines) if line.strip(BLANKS)), len(lines))
    last = next((at for at in range(len(lines), first, -1) if lines[at - 1].strip(BLANKS)), first)
    return "\n".join(lines[first:last])


def set_form(value: object) -> frozenset[str]:
    return frozenset(str(item) for item in value) if isinstance(value, Iterable) else frozenset()


def form(attribute: str, value: object) -> object:
    """Rule 651: the one form of a value, in which it is compared, kept as the sync base and written: a text as
    `text_form` gives it, a title with each run of blanks made one and none at its ends, labels and assignees as a
    frozenset, a milestone as a string or None for none, whether an issue is in the project as a bool, and a state
    as it is."""
    if attribute == "text":
        return text_form(value)
    if attribute == "title":
        return " ".join(word for word in BLANK_RUN.split("" if value is None else str(value)) if word)
    if attribute in SETS:
        return set_form(value)
    if attribute == "milestone":
        return value or None
    if attribute == "projects":
        return bool(value)
    return value


def described(attribute: str, value: object) -> object:
    """A value as the output with -j holds it: a text as the number of the lines of its form and the SHA-256 of that
    form, a set as a sorted list, and every other value as its form."""
    if attribute == "text":
        text = text_form(value)
        return {"lines": text.count("\n") + 1 if text else 0, "digest": hashlib.sha256(text.encode()).hexdigest()}
    return sorted(set_form(value)) if attribute in SETS else form(attribute, value)


def as_sent(attribute: str, sent: object, answer: object) -> bool:
    """Rule 812: whether what GitHub answered to a write of a sync attribute is the value that was sent, each in
    its form. Labels and assignees are the same where the two hold the same names without regard to case, since
    GitHub attaches the label of the repository whose name differs from the one sent in case alone and names a
    login in its own spelling; every other value is compared as it is written. A sync run calls this where it
    compares an answer of GitHub with what it sent, and fails the step where it says no."""
    if attribute in SETS:
        return {folded(attribute, name) for name in set_form(sent)} == {folded(attribute, name) for name in set_form(answer)}
    return form(attribute, sent) == form(attribute, answer)


@dataclass(frozen=True)
class Base:
    """The sync base of one sync attribute of a pair: the value each side held when the two were last equal, and
    for a side that has come to hold a value with no counterpart since, that value, which was named then."""

    local: object
    github: object


@dataclass(frozen=True)
class Taken:
    """What the user chose for an open item: the side taken, local, github, merged or file, and for file the text
    of that file."""

    side: str
    text: str | None


@dataclass(frozen=True)
class Merged:
    """The merge of one sync attribute of one pair. The outcome says which sides are written and what the base
    does. `push`: `github` is written to GitHub. `pull`: `local` is written locally. `merged`: both are written, as
    for a set that each side changed and a text made of the two. `both` and `moved`: nothing is written and the base
    moves, both its halves or one, since the two sides hold values that mean the same or a side came to hold a value
    with no counterpart. `equal`: nothing is written and the base stays, since nothing differs or what a side changed
    waits behind a value with no counterpart on the other. A pair that had no base gets one with `equal`, where its
    values mean the same, and with `moved`, where a value with no counterpart keeps them apart. `conflict` and
    `waits`: the open items, which write nothing and keep the base. A side the outcome does not write has None, and
    a milestone taken away is a None that the outcome writes. `base` is the sync base once the writes read back as
    sent, None to keep the one there is; each half is the value of its side, but the half of a side whose change
    waits, which stays. `merged_text` is the merge by lines of a text and nothing else, with the marks of its
    conflicts where `clashes` holds: a text was merged by lines and written exactly where an outcome that writes has
    it. `unmapped` holds the values with no counterpart that this merge took into the base, local ones first, which
    are reported."""

    outcome: str
    github: object | None
    local: object | None
    base: Base | None
    merged_text: str | None = None
    clashes: bool = False
    unmapped: tuple[str, ...] = ()


# Merges a text by lines: the base, ours and theirs to the merged text and the number of its conflicts.
Merger = Callable[[str, str, str], tuple[str, int]]


def means_same(vmap: ValueMap | None, local: object, github: object) -> bool:
    """Whether a local value and a value on GitHub mean the same: by the map where the sync attribute has one and
    both are strings, and else where the two are equal, as two titles, no milestone on either side and an issue in
    the project on both."""
    if vmap is None or not isinstance(local, str) or not isinstance(github, str):
        return local == github
    return vmap.same(local, github)


def across(vmap: ValueMap | None, value: object, to_github: bool) -> object:
    """What a value of one side is written as on the other, `ABSENT` where it has no counterpart there."""
    if vmap is None or not isinstance(value, str):
        return value
    found = vmap.github_of(value) if to_github else vmap.local_of(value)
    return ABSENT if found is None else found


def unwritten(was: tuple[object, object] | None, halves: tuple[object, object], unmapped: tuple[str, ...] = ()) -> Merged:
    """A merge that writes nothing, named by the halves of the base that move: `both`, `moved` for one, and `equal`
    for none, which keeps the base. A pair with no base gets these halves as its base: with `equal`, or with `moved`
    where they hold a value with no counterpart."""
    if was is None:
        return Merged("moved" if unmapped else "equal", None, None, Base(*halves), unmapped=unmapped)
    moves = sum(half != before for half, before in zip(halves, was, strict=True))
    return Merged(("equal", "moved", "both")[moves], None, None, Base(*halves) if moves else None, unmapped=unmapped)


def merged_value(local: object, github: object, was: tuple[object, object] | None, vmap: ValueMap | None, taken: Taken | None) -> Merged:
    """The merge of a sync attribute with one value. Rule 652: each side is compared with its own half of the base,
    and a write takes the first value of its row. Two values that mean the same write nothing, whichever side
    changed (rules 636 and 648). Rule 638: while either value has no counterpart nothing is written over it; the
    half of its side takes it, which names it once, and the half of the other side stays, so that what that side
    changed meanwhile was written nowhere and stays a change (rule 643), a conflict with what comes after the value
    with no counterpart unless the two mean the same (rule 644). A pair with no base has no half to keep, and its
    base takes both values. Rule 653: without a base two values that do not mean the same are a conflict, as two
    that both sides changed are, which the side the user took settles (rule 646)."""
    changed = (True, True) if was is None else (local != was[0], github != was[1])
    if not any(changed):
        return Merged("equal", None, None, None)
    if means_same(vmap, local, github):
        return unwritten(was, (local, github))
    there, here = across(vmap, local, True), across(vmap, github, False)
    if there is ABSENT or here is ABSENT:
        lost = tuple(str(value) for value, written, new in ((local, there, changed[0]), (github, here, changed[1])) if written is ABSENT and new)
        kept = (local, github) if was is None else was
        return unwritten(was, (local if there is ABSENT else kept[0], github if here is ABSENT else kept[1]), lost)
    side = taken.side if taken is not None and all(changed) else None
    if changed == (True, False) or side == "local":
        return Merged("push", there, None, Base(local, there))
    if changed == (False, True) or side == "github":
        return Merged("pull", None, here, Base(here, github))
    return Merged("conflict", None, None, None)


def merged_set(local: frozenset[str], github: frozenset[str], was: tuple[frozenset[str], frozenset[str]] | None, vmap: ValueMap, taken: Taken | None) -> Merged:
    """The merge of labels or assignees, one value at a time. Rule 649: with a base, what either side added is added
    to the other, as the first value of its row (rule 652), and what either side removed is removed there, unless
    another value of the side that removed means the same; an addition comes before a removal, and nothing
    conflicts. Rule 638: a value with no counterpart stays on its own side alone and is named once, when the base
    takes it. Rule 653: without a base the two sets are equal where each value that has a counterpart means the same
    as a value of the other side, and a conflict otherwise, which the side the user took settles (rule 646). Rules
    810 and 811: a side added a name where its half of the base holds that name in no case, and removed one where
    it holds the name in no case itself, so a name spelled anew is no change, and what is removed on the other
    side is the spelling that side holds; names that differ in case alone are written to GitHub once, since they
    are one name there, while the local side holds each spelling it is given."""
    attribute = vmap.attribute

    def on_github(value: str) -> bool:
        return any(means_same(vmap, value, other) for other in github)

    def on_local(value: str) -> bool:
        return any(means_same(vmap, other, value) for other in local)

    if was is None:
        alone = ({value for value in local if not on_github(value)}, {value for value in github if not on_local(value)})
        lost = ({value for value in alone[0] if across(vmap, value, True) is ABSENT}, {value for value in alone[1] if across(vmap, value, False) is ABSENT})
        unmapped = (*sorted(lost[0]), *sorted(lost[1]))
        if alone == lost:
            return unwritten(None, (local, github), unmapped)
        if taken is not None and taken.side == "local":
            new = frozenset((github - alone[1]) | lost[1] | once(attribute, (str(across(vmap, value, True)) for value in alone[0] - lost[0])))
            return Merged("push", new, None, Base(local, new), unmapped=unmapped)
        if taken is not None and taken.side == "github":
            new = frozenset((local - alone[0]) | lost[0] | {str(across(vmap, value, False)) for value in alone[1] - lost[1]})
            return Merged("pull", None, new, Base(new, github), unmapped=unmapped)
        return Merged("conflict", None, None, None)
    if (local, github) == was:
        return Merged("equal", None, None, None)
    added = {value: across(vmap, value, True) for value in beside(attribute, local, was[0]) if not on_github(value)}
    arrived = {value: across(vmap, value, False) for value in beside(attribute, github, was[1]) if not on_local(value)}
    gone_there = {other for value in beside(attribute, was[0], local) for other in github - beside(attribute, github, was[1]) if means_same(vmap, value, other) and not on_local(other)}
    gone_here = {other for value in beside(attribute, was[1], github) for other in local - beside(attribute, local, was[0]) if means_same(vmap, other, value) and not on_github(other)}
    new_github = frozenset(github - gone_there | once(attribute, (str(there) for there in added.values() if there is not ABSENT)))
    new_local = frozenset(local - gone_here | {str(here) for here in arrived.values() if here is not ABSENT})
    unmapped = (*sorted(value for value, there in added.items() if there is ABSENT), *sorted(value for value, here in arrived.items() if here is ABSENT))
    to_github, to_local = (None if new_github == github else new_github), (None if new_local == local else new_local)
    if to_github is None and to_local is None:
        return unwritten(was, (local, github), unmapped)
    outcome = "merged" if to_github is not None and to_local is not None else "push" if to_local is None else "pull"
    return Merged(outcome, to_github, to_local, Base(new_local, new_github), unmapped=unmapped)


def written_text(text: str, local: str, github: str, lines: str | None) -> Merged:
    """A text written to each side that holds another, which is then the base of both; `lines` is the merge by
    lines, where the text written is that merge."""
    to_github, to_local = (None if text == github else text), (None if text == local else text)
    outcome = "merged" if to_github is not None and to_local is not None else "pull" if to_github is None else "push"
    return Merged(outcome, to_github, to_local, Base(text, text), merged_text=lines)


def merged_text(local: str, github: str, was: tuple[str, str] | None, confirm: bool, merger: Merger, taken: Taken | None) -> Merged:
    """The merge of a text, in its form (rule 651). A text that one side changed is written to the other. Rule 650:
    one that both sides changed, in a pair that has a base, is merged by lines against the local half of the base;
    a merge that clashes is a conflict, and one that does not is written to both sides, or with `confirm` waits.
    Rule 653: without a base two texts that differ are a conflict, and nothing is merged. Rule 646: the user's
    choice settles a conflict and a merge that waits: the text of a side, the merge where it does not clash, or the
    text of a file."""
    changed = (True, True) if was is None else (local != was[0], github != was[1])
    if not any(changed):
        return Merged("equal", None, None, None)
    if local == github:
        return unwritten(was, (local, github))
    if not all(changed):
        return written_text(local if changed[0] else github, local, github, None)
    lines, clashes = None, False
    if was is not None:
        answer, conflicts = merger(was[0], local, github)
        lines, clashes = text_form(answer), conflicts > 0
        if not clashes and not confirm:
            return written_text(lines, local, github, lines)
    side = None if taken is None else taken.side
    if side in ("local", "github"):
        return written_text(local if side == "local" else github, local, github, None)
    if side == "merged" and lines is not None and not clashes:
        return written_text(lines, local, github, lines)
    if taken is not None and side == "file" and taken.text is not None:
        return written_text(text_form(taken.text), local, github, None)
    return Merged("conflict" if lines is None or clashes else "waits", None, None, None, merged_text=lines, clashes=clashes)


def merge(attribute: str, local: object, github: object, base: Base | None, vmap: ValueMap | None, *, confirm: bool, merger: Merger, taken: Taken | None = None) -> Merged:
    """The merge of one sync attribute of one pair, rules 643 to 653: of the local value, the value on GitHub and
    the sync base, None for a pair that has none, each read in its form, what to write to each side and what the
    base becomes. `vmap` is the attribute value mapping, None for a sync attribute that has none; labels and
    assignees given none are merged by the map of no rows, so that their names are compared without regard to case
    all the same (rules 810 and 811). `confirm` makes a text that merged by lines wait, `merger` merges a text by
    lines, and `taken` is what the user chose for this sync attribute of this pair, which is read only where the
    merge would leave an open item."""
    if attribute == "text":
        return merged_text(text_form(local), text_form(github), None if base is None else (text_form(base.local), text_form(base.github)), confirm, merger, taken)
    if attribute in SETS:
        return merged_set(set_form(local), set_form(github), None if base is None else (set_form(base.local), set_form(base.github)), vmap or ValueMap(attribute, (), True), taken)
    return merged_value(form(attribute, local), form(attribute, github), None if base is None else (form(attribute, base.local), form(attribute, base.github)), vmap, taken)
