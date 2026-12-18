"""The table of the merges of the GitHub sync, rules 643 to 653, 810 and 811, which
`tests/oracle/test_gh_sync_merge.py` holds `syncvalues.merge` to with no repository, no database, no GitHub and no
git: for one sync attribute of one pair, the local value, the value on GitHub, the sync base with its two halves, the
attribute value mapping, whether a merged text must be confirmed and what the user chose, with the merge they must
give (`CASES`); merges of one pair one after the other, each on the base the one before left (`SERIES`, and
`SPELLINGS` for labels and logins that differ in case alone); the maps the cases name (`MAPS`); and the answers of
the stand-in for the merge by lines, by the base, the local text and the text on GitHub it is asked with (`MERGES`).
Data alone: a map is the arguments of `syncvalues.value_map`, a base the two halves of `syncvalues.Base`, a choice
the fields of `syncvalues.Taken` and an expected merge the fields of `syncvalues.Merged`, which the tests make of
them."""

from typing import NamedTuple

import syncvaluecases as vc

# The attribute value mappings that the cases name: the sync attribute, the rows of the sync config, the issue
# statuses of the twin's repository, the ids their names were bound to, and the reviewer's name with the login.
MAPS = {
    "states": ("state", (), (*vc.EIGHT, vc.BLOCKED), vc.BOUND, None),
    "done": ("state", ((("done",), ("Done",)),), (*vc.EIGHT, vc.BLOCKED), vc.BOUND, None),
    "plain": ("state", (), None, None, None),
    "labels": ("labels", (), None, None, None),
    "kinds": ("labels", ((("bug", "defect"), ("kind/bug",)),), None, None, None),
    "defect": ("labels", ((("bug",), ("defect",)),), None, None, None),
    "reports": ("labels", ((("bug",), ("kind/bug", "report")),), None, None, None),
    "types": ("labels", ((("bug", "defect", "regression"), ("kind/bug", "type/bug", "area/bug")),), None, None, None),
    "people": ("assignees", (), None, None, vc.ME),
    "milestones": ("milestone", (), None, None, None),
    "next": ("milestone", ((("next",), ("1.8.0",)),), None, None, None),
    "lacking": ("milestone", ((("2.0.0",), ()),), None, None, None),
}

ONCE = "Read the header once"
TWICE = "Read the header twice"
NEVER = "Read no header"

# A text; the same changed locally in its first line, on GitHub in its last line, and the two merged by lines; and
# changed on GitHub in its first line too, which meets the local change in CLASH.
TEXT = "The parser reads a header.\n\nIt stops at the first blank line.\n\nA field holds one value."
LOCAL = "The parser reads a header, once.\n\nIt stops at the first blank line.\n\nA field holds one value."
GITHUB = "The parser reads a header.\n\nIt stops at the first blank line.\n\nA field holds one value, or a list."
BOTH = "The parser reads a header, once.\n\nIt stops at the first blank line.\n\nA field holds one value, or a list."
RIVAL = "The parser reads a header at each turn.\n\nIt stops at the first blank line.\n\nA field holds one value."
CLASH = (
    "<<<<<<< local\n"
    "The parser reads a header, once.\n"
    "=======\n"
    "The parser reads a header at each turn.\n"
    ">>>>>>> github\n"
    "\n"
    "It stops at the first blank line.\n"
    "\n"
    "A field holds one value."
)
# What the user made of the two, as a file holds it, and its form.
SETTLED_FILE = "The parser reads a header once, at each turn.\r\n\r\nIt stops at the first blank line.\r\n\r\nA field holds one value.\r\n\r\n"
SETTLED = "The parser reads a header once, at each turn.\n\nIt stops at the first blank line.\n\nA field holds one value."
# The text as the half of GitHub of a base holds it, where a write did not read back as it was sent.
HALF = "The parser reads a header.\n\nIt stops at the first blank line.\n\nA field holds a value."
# The local text with a line break of Markdown, two blanks at the end of its first line.
BROKEN = "The parser reads a header.  \n\nIt stops at the first blank line.\n\nA field holds one value."


def crlf(text: str) -> str:
    return text.replace("\n", "\r\n")


# What the merge by lines answers: the merged text as git prints it, with a line end, and the number of conflicts.
MERGES = {
    (TEXT, LOCAL, GITHUB): (BOTH + "\n", 0),
    (TEXT, LOCAL, RIVAL): (CLASH + "\n", 1),
    (TEXT, LOCAL, BOTH): (BOTH + "\n", 0),
}


class Merged(NamedTuple):
    """The merge a case must give, the fields of `syncvalues.Merged`: the outcome, the value to write to GitHub and
    the one to write locally, the sync base once the writes read back as its two halves, None to keep the one there
    is, the merge by lines of a text, whether it clashes, and the values with no counterpart that are reported."""

    outcome: str
    github: object = None
    local: object = None
    base: tuple[object, object] | None = None
    merged_text: str | None = None
    clashes: bool = False
    unmapped: tuple[str, ...] = ()


class Case(NamedTuple):
    """One case of the table: the sync attribute, the local value, the value on GitHub, the two halves of the sync
    base, None for a pair that has none, the name of its map in MAPS, None for an attribute with no map, and the
    merge it must give; then whether a merged text waits for the user, `confirm`, what the user chose, the side and
    the text of a file, and the one question the merge by lines is asked, None where it is asked nothing."""

    name: str
    rule: int
    attribute: str
    local: object
    github: object
    base: tuple[object, object] | None
    map: str | None
    merged: Merged
    confirm: bool = False
    taken: tuple[str, str | None] | None = None
    asks: tuple[str, str, str] | None = None


def labels(*names: str) -> frozenset[str]:
    return frozenset(names)


def both(value: object) -> tuple[object, object]:
    return value, value


CASES = [
    # A title: the five rows of the table of the merge, and a pair with no sync base.
    Case("a title that neither side changed", 645, "title", ONCE, ONCE, both(ONCE), None, Merged("equal")),
    Case("a title changed locally is written to GitHub", 643, "title", TWICE, ONCE, both(ONCE), None, Merged("push", github=TWICE, base=both(TWICE))),
    Case("a title changed on GitHub is written locally", 643, "title", ONCE, TWICE, both(ONCE), None, Merged("pull", local=TWICE, base=both(TWICE))),
    Case("a title that both sides changed to the same is written nowhere, and its base moves", 648, "title", TWICE, TWICE, both(ONCE), None, Merged("both", base=both(TWICE))),
    Case("a title that both sides changed to different values is a conflict", 644, "title", TWICE, NEVER, both(ONCE), None, Merged("conflict")),
    Case("a run of blanks in a title is no change", 651, "title", " Read  the   header\tonce ", ONCE, both(ONCE), None, Merged("equal")),
    Case("a title is written in its form", 651, "title", " Read the  header twice", ONCE, both(ONCE), None, Merged("push", github=TWICE, base=both(TWICE))),
    Case("a no-break space in a title is no blank: it is a change, and is written as it is", 651, "title", "Run 10\u00a0km", "Run 10 km", both("Run 10 km"), None, Merged("push", github="Run 10\u00a0km", base=both("Run 10\u00a0km"))),
    Case("titles that are equal in a pair with no base", 653, "title", ONCE, "Read the  header once", None, None, Merged("equal", base=both(ONCE))),
    Case("titles that differ in a pair with no base are a conflict", 653, "title", ONCE, TWICE, None, None, Merged("conflict")),
    Case("the local title taken for a conflict is written to GitHub", 646, "title", TWICE, NEVER, both(ONCE), None, Merged("push", github=TWICE, base=both(TWICE)), taken=("local", None)),
    Case("the title of GitHub taken for a conflict is written locally", 646, "title", TWICE, NEVER, both(ONCE), None, Merged("pull", local=NEVER, base=both(NEVER)), taken=("github", None)),
    Case("the local title taken in a pair with no base", 646, "title", ONCE, TWICE, None, None, Merged("push", github=ONCE, base=both(ONCE)), taken=("local", None)),
    Case("a merge taken settles no title", 646, "title", TWICE, NEVER, both(ONCE), None, Merged("conflict"), taken=("merged", None)),
    Case("a file taken settles no title", 646, "title", TWICE, NEVER, both(ONCE), None, Merged("conflict"), taken=("file", NEVER)),
    Case("a choice of GitHub's title where the local one alone changed changes nothing", 646, "title", TWICE, ONCE, both(ONCE), None, Merged("push", github=TWICE, base=both(TWICE)), taken=("github", None)),
    Case("a choice of the local title where the one on GitHub alone changed changes nothing", 646, "title", ONCE, TWICE, both(ONCE), None, Merged("pull", local=TWICE, base=both(TWICE)), taken=("local", None)),
    Case("a choice of the local labels in a pair that has a base changes nothing", 646, "labels", labels("bug"), labels("bug", "docs"), both(labels("bug")), "labels", Merged("pull", local=labels("bug", "docs"), base=both(labels("bug", "docs"))), taken=("local", None)),
    Case("a choice of the local text where the one on GitHub alone changed changes nothing", 646, "text", TEXT, GITHUB, both(TEXT), None, Merged("pull", local=GITHUB, base=both(GITHUB)), taken=("local", None)),
    # A state: the sync base holds both values, and each side is compared with its own half.
    Case("todo to paused writes nothing, since both mean Todo, and the local half of the base moves", 636, "state", "paused", "S_3", ("todo", "S_3"), "states", Merged("moved", base=("paused", "S_3"))),
    Case("a state changed locally is written as the first value of its row on GitHub", 652, "state", "in progress", "S_3", ("todo", "S_3"), "states", Merged("push", github="S_4", base=("in progress", "S_4"))),
    Case("In progress to In review on GitHub writes nothing, since in progress means both", 652, "state", "in progress", "S_5", ("in progress", "S_4"), "states", Merged("moved", base=("in progress", "S_5"))),
    Case("a status changed on GitHub is written as the first local value of its row", 652, "state", "in progress", "S_3", ("in progress", "S_4"), "states", Merged("pull", local="todo", base=("todo", "S_3"))),
    Case("nothing is translated back: paused stays beside Todo", 652, "state", "paused", "S_3", ("paused", "S_3"), "states", Merged("equal")),
    Case("each side is compared with its own half, also where the halves do not mean the same", 652, "state", "complete", "S_3", ("complete", "S_3"), "states", Merged("equal")),
    Case("both sides changed and the local state maps to the status on GitHub", 648, "state", "paused", "S_3", ("inbox", "S_2"), "states", Merged("both", base=("paused", "S_3"))),
    Case("both sides changed and the local state does not map to the status on GitHub", 644, "state", "complete", "S_4", ("todo", "S_3"), "states", Merged("conflict")),
    Case("a state that maps to the status on GitHub, in a pair with no base", 653, "state", "paused", "S_3", None, "states", Merged("equal", base=("paused", "S_3"))),
    Case("a state that maps to the second status of its row, in a pair with no base", 653, "state", "in progress", "S_5", None, "states", Merged("equal", base=("in progress", "S_5"))),
    Case("a state that does not map to the status on GitHub, in a pair with no base", 653, "state", "paused", "S_4", None, "states", Merged("conflict")),
    Case("the local state taken is written as the first value of its row", 646, "state", "complete", "S_4", ("todo", "S_3"), "states", Merged("push", github="S_6", base=("complete", "S_6")), taken=("local", None)),
    Case("the status of GitHub taken is written as the first local value of its row", 646, "state", "complete", "S_4", ("todo", "S_3"), "states", Merged("pull", local="in progress", base=("in progress", "S_4")), taken=("github", None)),
    # A value with no counterpart takes no part in the merge: the half of its side takes it, and the half of the
    # other side stays, so that what that side changed meanwhile stays a change.
    Case("a status that no row names is not written locally, and is reported", 638, "state", "todo", "S_9", ("todo", "S_3"), "states", Merged("moved", base=("todo", "S_9"), unmapped=("S_9",))),
    Case("a status that no row names is reported once", 638, "state", "todo", "S_9", ("todo", "S_9"), "states", Merged("equal")),
    Case("a state changed beside a status that no row names is not written over it, and stays a change", 638, "state", "complete", "S_9", ("todo", "S_9"), "states", Merged("equal")),
    Case("a state changed while a status that no row names came is not written, and its half of the base stays", 638, "state", "complete", "S_9", ("todo", "S_3"), "states", Merged("moved", base=("todo", "S_9"), unmapped=("S_9",))),
    Case("a state that waited behind a status that no row names is a conflict with another status that comes after it", 644, "state", "complete", "S_3", ("todo", "S_9"), "states", Merged("conflict")),
    Case("a state that waited behind a status that no row names is equal to a status that means the same", 648, "state", "complete", "S_6", ("todo", "S_9"), "states", Merged("both", base=("complete", "S_6"))),
    Case("a state with no counterpart is not written to GitHub, and is reported", 638, "state", "complete", "S_3", ("todo", "S_3"), "done", Merged("moved", base=("complete", "S_3"), unmapped=("complete",))),
    Case("a status changed beside a state with no counterpart is not written over it, and stays a change", 638, "state", "complete", "S_4", ("complete", "S_3"), "done", Merged("equal")),
    Case("a status that waited behind a state with no counterpart is a conflict with another state that comes after it", 644, "state", "todo", "S_4", ("complete", "S_3"), "done", Merged("conflict")),
    Case("each side changed to a value with no counterpart: neither is written, and both are reported, the local one first", 638, "state", "complete", "S_9", ("todo", "S_3"), "done", Merged("both", base=("complete", "S_9"), unmapped=("complete", "S_9"))),
    Case("a state with no counterpart is no conflict in a pair with no base", 638, "state", "complete", "S_3", None, "done", Merged("moved", base=("complete", "S_3"), unmapped=("complete",))),
    Case("two values with no counterpart in a pair with no base are reported, the local one first", 638, "state", "complete", "S_9", None, "done", Merged("moved", base=("complete", "S_9"), unmapped=("complete", "S_9"))),
    # A repository without issue statuses, and an issue without one.
    Case("complete closes an issue as completed where the repository has no issue statuses", 639, "state", "complete", "open", ("todo", "open"), "plain", Merged("push", github="closed:completed", base=("complete", "closed:completed"))),
    Case("an issue closed as duplicate reads as cancelled", 639, "state", "todo", "closed:duplicate", ("todo", "open"), "plain", Merged("pull", local="cancelled", base=("cancelled", "closed:duplicate"))),
    Case("a change among the open states writes nothing to an open issue", 639, "state", "paused", "open", ("todo", "open"), "plain", Merged("moved", base=("paused", "open"))),
    Case("an issue opened again reads as inbox", 639, "state", "complete", "open", ("complete", "closed:completed"), "plain", Merged("pull", local="inbox", base=("inbox", "open"))),
    Case("any open state is equal to an open issue, in a pair with no base", 639, "state", "in progress", "open", None, "plain", Merged("equal", base=("in progress", "open"))),
    Case("an open state beside a closed issue, in a pair with no base", 639, "state", "todo", "closed:completed", None, "plain", Merged("conflict")),
    Case("an issue with no issue status, in a repository that has them, is equal to an open state", 639, "state", "todo", "open", None, "states", Merged("equal", base=("todo", "open"))),
    Case("a state changed beside an issue with no issue status is written as an issue status", 639, "state", "complete", "open", ("todo", "open"), "states", Merged("push", github="S_6", base=("complete", "S_6"))),
    Case("an issue that got an issue status is read by it", 639, "state", "todo", "S_4", ("todo", "open"), "states", Merged("pull", local="in progress", base=("in progress", "S_4"))),
    # A milestone: one string or none.
    Case("a milestone set locally", 643, "milestone", "1.8.0", None, both(None), "milestones", Merged("push", github="1.8.0", base=both("1.8.0"))),
    Case("a milestone taken away locally: the outcome says that GitHub is written, and the value written is none", 643, "milestone", None, "1.8.0", both("1.8.0"), "milestones", Merged("push", github=None, base=both(None))),
    Case("a milestone taken away on GitHub", 643, "milestone", "1.8.0", None, both("1.8.0"), "milestones", Merged("pull", local=None, base=both(None))),
    Case("no milestone on either side, in a pair with no base", 653, "milestone", None, None, None, "milestones", Merged("equal", base=both(None))),
    Case("a milestone on one side alone, in a pair with no base", 653, "milestone", "1.8.0", None, None, "milestones", Merged("conflict")),
    Case("a milestone that a row maps, in a pair with no base", 653, "milestone", "next", "1.8.0", None, "next", Merged("equal", base=("next", "1.8.0"))),
    Case("a milestone with no counterpart stays local, and is reported", 638, "milestone", "2.0.0", None, both(None), "lacking", Merged("moved", base=("2.0.0", None), unmapped=("2.0.0",))),
    Case("a milestone set on GitHub beside a local one with no counterpart is not written over it, and stays a change", 638, "milestone", "2.0.0", "1.8.0", ("2.0.0", None), "lacking", Merged("equal")),
    Case("a milestone that waited behind one with no counterpart is a conflict with another that comes after it", 644, "milestone", "1.9.0", "1.8.0", ("2.0.0", None), "lacking", Merged("conflict")),
    # Whether an issue is in the project of a project sync.
    Case("an issue put into the project locally", 643, "projects", True, False, both(False), None, Merged("push", github=True, base=both(True))),
    Case("an issue taken out of the project on GitHub", 643, "projects", True, False, both(True), None, Merged("pull", local=False, base=both(False))),
    Case("an issue that is in the project on both sides", 645, "projects", True, True, both(True), None, Merged("equal")),
    Case("an issue in the project on one side alone, in a pair with no base", 653, "projects", True, False, None, None, Merged("conflict")),
    # Labels: merged as sets, one value at a time.
    Case("labels that neither side changed", 645, "labels", labels("bug", "docs"), labels("bug", "docs"), both(labels("bug", "docs")), "labels", Merged("equal")),
    Case("a label added locally", 643, "labels", labels("bug", "docs"), labels("bug"), both(labels("bug")), "labels", Merged("push", github=labels("bug", "docs"), base=both(labels("bug", "docs")))),
    Case("a label added on GitHub", 643, "labels", labels("bug"), labels("bug", "docs"), both(labels("bug")), "labels", Merged("pull", local=labels("bug", "docs"), base=both(labels("bug", "docs")))),
    Case("a label removed locally", 643, "labels", labels("bug"), labels("bug", "docs"), both(labels("bug", "docs")), "labels", Merged("push", github=labels("bug"), base=both(labels("bug")))),
    Case("a label removed on GitHub", 643, "labels", labels("bug", "docs"), labels("bug"), both(labels("bug", "docs")), "labels", Merged("pull", local=labels("bug"), base=both(labels("bug")))),
    Case("the last label removed locally: an empty set is a value to write", 643, "labels", labels(), labels("bug"), both(labels("bug")), "labels", Merged("push", github=labels(), base=both(labels()))),
    Case("each side added a label of its own: both are written, and no conflict", 649, "labels", labels("bug", "docs"), labels("bug", "ui"), both(labels("bug")), "labels", Merged("merged", github=labels("bug", "docs", "ui"), local=labels("bug", "docs", "ui"), base=both(labels("bug", "docs", "ui")))),
    Case("one side added a label and the other removed one", 649, "labels", labels("bug", "docs"), labels(), both(labels("bug")), "labels", Merged("merged", github=labels("docs"), local=labels("docs"), base=both(labels("docs")))),
    Case("each side removed a label of its own", 649, "labels", labels("bug"), labels("docs"), both(labels("bug", "docs")), "labels", Merged("merged", github=labels(), local=labels(), base=both(labels()))),
    Case("both sides added the same label", 648, "labels", labels("bug", "docs"), labels("bug", "docs"), both(labels("bug")), "labels", Merged("both", base=both(labels("bug", "docs")))),
    Case("both sides removed the same label", 648, "labels", labels("bug"), labels("bug"), both(labels("bug", "docs")), "labels", Merged("both", base=both(labels("bug")))),
    Case("the base of a set as the database keeps it, a list on each side", 649, "labels", labels("bug", "docs"), labels("bug"), (["bug"], ["bug"]), "labels", Merged("push", github=labels("bug", "docs"), base=both(labels("bug", "docs")))),
    Case("a label swapped for another of its row writes nothing", 636, "labels", labels("defect"), labels("kind/bug"), (labels("bug"), labels("kind/bug")), "kinds", Merged("moved", base=(labels("defect"), labels("kind/bug")))),
    Case("one of two labels of a row removed, while the other holds its label on GitHub", 636, "labels", labels("defect"), labels("kind/bug"), (labels("bug", "defect"), labels("kind/bug")), "kinds", Merged("moved", base=(labels("defect"), labels("kind/bug")))),
    Case("each side added a label, and the two mean the same: neither is written", 648, "labels", labels("bug"), labels("report"), both(labels()), "reports", Merged("both", base=(labels("bug"), labels("report")))),
    Case("a label added locally is written as the first value of its row", 652, "labels", labels("defect"), labels(), both(labels()), "kinds", Merged("push", github=labels("kind/bug"), base=(labels("defect"), labels("kind/bug")))),
    Case("a label added on GitHub is written as the first local value of its row", 652, "labels", labels(), labels("kind/bug"), both(labels()), "kinds", Merged("pull", local=labels("bug"), base=(labels("bug"), labels("kind/bug")))),
    Case("a label of a row removed on GitHub takes every local label of the row away", 652, "labels", labels("bug", "defect", "docs"), labels("docs"), (labels("bug", "defect", "docs"), labels("kind/bug", "docs")), "kinds", Merged("pull", local=labels("docs"), base=both(labels("docs")))),
    Case(
        "a local label with no counterpart is not written and is reported, and every other label syncs as usual",
        638,
        "labels",
        labels("bug", "defect", "docs"),
        labels("defect"),
        (labels("bug"), labels("defect")),
        "defect",
        Merged("push", github=labels("defect", "docs"), base=(labels("bug", "defect", "docs"), labels("defect", "docs")), unmapped=("defect",)),
    ),
    Case("a local label with no counterpart is reported once", 638, "labels", labels("bug", "defect", "docs"), labels("defect", "docs"), (labels("bug", "defect", "docs"), labels("defect", "docs")), "defect", Merged("equal")),
    Case("a label on GitHub with no counterpart is not written locally, and is reported", 638, "labels", labels("bug"), labels("defect", "bug"), (labels("bug"), labels("defect")), "defect", Merged("moved", base=(labels("bug"), labels("defect", "bug")), unmapped=("bug",))),
    Case("a local label with no counterpart stays when the label beside it is removed", 638, "labels", labels("defect"), labels("defect"), (labels("bug", "defect"), labels("defect")), "defect", Merged("push", github=labels(), base=(labels("defect"), labels()))),
    Case("a label that GitHub did not create stays local, and is no change", 638, "labels", labels("bug", "wish"), labels("bug"), (labels("bug", "wish"), labels("bug")), "labels", Merged("equal")),
    Case("a label removed locally that GitHub never held", 638, "labels", labels("bug"), labels("bug"), (labels("bug", "wish"), labels("bug")), "labels", Merged("moved", base=both(labels("bug")))),
    Case("a label removed locally that GitHub never held, and added on GitHub meanwhile, is added: an addition comes before a removal", 649, "labels", labels("bug"), labels("bug", "wish"), (labels("bug", "wish"), labels("bug")), "labels", Merged("pull", local=labels("bug", "wish"), base=both(labels("bug", "wish")))),
    Case("equal sets of labels in a pair with no base", 653, "labels", labels("bug", "docs"), labels("docs", "bug"), None, "labels", Merged("equal", base=both(labels("bug", "docs")))),
    Case("labels that mean the same in a pair with no base", 653, "labels", labels("defect"), labels("kind/bug"), None, "kinds", Merged("equal", base=(labels("defect"), labels("kind/bug")))),
    Case("sets of labels that differ in a pair with no base are a conflict", 653, "labels", labels("bug", "docs"), labels("bug", "ui"), None, "labels", Merged("conflict")),
    Case("a label with no counterpart is no conflict in a pair with no base", 653, "labels", labels("bug", "defect"), labels("defect"), None, "defect", Merged("moved", base=(labels("bug", "defect"), labels("defect")), unmapped=("defect",))),
    Case(
        "labels with no counterpart that each side added are reported in one order: the local ones, then those of GitHub, each side sorted",
        638,
        "labels",
        labels("type/bug", "kind/bug", "area/bug"),
        labels("regression", "defect", "bug"),
        both(labels()),
        "types",
        Merged("both", base=(labels("area/bug", "kind/bug", "type/bug"), labels("bug", "defect", "regression")), unmapped=("area/bug", "kind/bug", "type/bug", "bug", "defect", "regression")),
    ),
    Case(
        "labels with no counterpart in a pair with no base are reported in the same order",
        638,
        "labels",
        labels("type/bug", "kind/bug", "area/bug"),
        labels("regression", "defect", "bug"),
        None,
        "types",
        Merged("moved", base=(labels("area/bug", "kind/bug", "type/bug"), labels("bug", "defect", "regression")), unmapped=("area/bug", "kind/bug", "type/bug", "bug", "defect", "regression")),
    ),
    Case("the local labels taken in a pair with no base", 646, "labels", labels("bug", "docs"), labels("bug", "ui"), None, "labels", Merged("push", github=labels("bug", "docs"), base=both(labels("bug", "docs"))), taken=("local", None)),
    Case("the labels of GitHub taken in a pair with no base", 646, "labels", labels("bug", "docs"), labels("bug", "ui"), None, "labels", Merged("pull", local=labels("bug", "ui"), base=both(labels("bug", "ui"))), taken=("github", None)),
    Case(
        "the local labels taken leave a label on GitHub that has no counterpart",
        646,
        "labels",
        labels("docs"),
        labels("bug", "ui"),
        None,
        "defect",
        Merged("push", github=labels("bug", "docs"), base=(labels("docs"), labels("bug", "docs")), unmapped=("bug",)),
        taken=("local", None),
    ),
    # Assignees: the reviewer's name stands for the login.
    Case("the reviewer's name beside the login, in a pair with no base", 653, "assignees", labels("Ada"), labels("ada-l"), None, "people", Merged("equal", base=(labels("Ada"), labels("ada-l")))),
    Case("an assignee added locally is copied as the text it is", 643, "assignees", labels("Ada", "grace"), labels("ada-l"), (labels("Ada"), labels("ada-l")), "people", Merged("push", github=labels("ada-l", "grace"), base=(labels("Ada", "grace"), labels("ada-l", "grace")))),
    Case("the login assigned on GitHub arrives as the reviewer's name", 643, "assignees", labels(), labels("ada-l"), both(labels()), "people", Merged("pull", local=labels("Ada"), base=(labels("Ada"), labels("ada-l")))),
    # Rule 840: a local assignee written as the login that the reviewer's name stands for is the reviewer.
    Case("the login written locally is written to GitHub as that login", 840, "assignees", labels("ada-l"), labels(), both(labels()), "people", Merged("push", github=labels("ada-l"), base=both(labels("ada-l")))),
    Case("the login on both sides is one person, in a pair with no base", 840, "assignees", labels("ada-l"), labels("ada-l"), None, "people", Merged("equal", base=both(labels("ada-l")))),
    Case("the login assigned on GitHub adds nobody where the local issue holds it as the login", 840, "assignees", labels("ada-l"), labels("ada-l"), (labels("ada-l"), labels()), "people", Merged("moved", base=both(labels("ada-l")))),
    Case("the login added on both sides at once is written nowhere", 840, "assignees", labels("ADA-L"), labels("ada-l"), both(labels()), "people", Merged("both", base=(labels("ADA-L"), labels("ada-l")))),
    Case("the reviewer's name and the login, both held locally, are one login on GitHub", 840, "assignees", labels("Ada", "ada-l"), labels(), both(labels()), "people", Merged("push", github=labels("ada-l"), base=(labels("Ada", "ada-l"), labels("ada-l")))),
    Case("the login taken away on GitHub is taken away locally as the login it is written as", 840, "assignees", labels("ada-l", "grace"), labels("grace"), both(labels("ada-l", "grace")), "people", Merged("pull", local=labels("grace"), base=both(labels("grace")))),
    # Labels are compared without regard to case: a difference of case alone is written nowhere, and each side keeps
    # its own spelling.
    Case("labels that differ in case alone are equal in a pair with no base, which takes both spellings", 810, "labels", labels("Kind-Docs", "bug"), labels("kind-docs", "bug"), None, "labels", Merged("equal", base=(labels("Kind-Docs", "bug"), labels("kind-docs", "bug")))),
    Case("a label spelled in another case locally is written nowhere, and the local half of the base takes the spelling", 810, "labels", labels("Kind-Docs"), labels("kind-docs"), both(labels("kind-docs")), "labels", Merged("moved", base=(labels("Kind-Docs"), labels("kind-docs")))),
    Case("a label that GitHub holds in its own spelling after a write is written nowhere, and its half of the base takes the spelling", 810, "labels", labels("Kind-Docs"), labels("kind-docs"), both(labels("Kind-Docs")), "labels", Merged("moved", base=(labels("Kind-Docs"), labels("kind-docs")))),
    Case("a label spelled anew on both sides is written nowhere, and both halves of the base move", 810, "labels", labels("Kind-Docs"), labels("KIND-DOCS"), both(labels("kind-docs")), "labels", Merged("both", base=(labels("Kind-Docs"), labels("KIND-DOCS")))),
    Case("a label added locally that GitHub got in another case meanwhile is written nowhere", 810, "labels", labels("bug", "Docs"), labels("bug", "docs"), both(labels("bug")), "labels", Merged("both", base=(labels("bug", "Docs"), labels("bug", "docs")))),
    Case("a label added locally that GitHub held in another case all along is written nowhere", 810, "labels", labels("bug", "Docs"), labels("bug", "docs"), (labels("bug"), labels("bug", "docs")), "labels", Merged("moved", base=(labels("bug", "Docs"), labels("bug", "docs")))),
    Case("a label added locally beside one that differs in case alone on the two sides is written alone", 810, "labels", labels("Bug", "page"), labels("bug"), (labels("Bug"), labels("bug")), "labels", Merged("push", github=labels("bug", "page"), base=(labels("Bug", "page"), labels("bug", "page")))),
    Case("a label removed locally is removed on GitHub in the spelling GitHub holds", 810, "labels", labels("bug"), labels("bug", "docs"), (labels("bug", "Docs"), labels("bug", "docs")), "labels", Merged("push", github=labels("bug"), base=both(labels("bug")))),
    Case("a label removed on GitHub is removed locally in the local spelling", 810, "labels", labels("bug", "Docs"), labels("bug"), (labels("bug", "Docs"), labels("bug", "docs")), "labels", Merged("pull", local=labels("bug"), base=both(labels("bug")))),
    Case("a label removed on GitHub is removed locally also where it was spelled anew there meanwhile", 810, "labels", labels("Bug"), labels(), both(labels("bug")), "labels", Merged("pull", local=labels(), base=both(labels()))),
    Case("a label removed locally is removed on GitHub also where GitHub spelled it anew meanwhile", 810, "labels", labels(), labels("Bug"), both(labels("bug")), "labels", Merged("push", github=labels(), base=both(labels()))),
    Case("two local labels that differ in case alone are one label for GitHub, written once, in the spelling that sorts first", 810, "labels", labels("bug", "Bug", "docs"), labels(), both(labels()), "labels", Merged("push", github=labels("Bug", "docs"), base=(labels("bug", "Bug", "docs"), labels("Bug", "docs")))),
    Case("a second local spelling of a label that GitHub holds is written nowhere", 810, "labels", labels("bug", "Bug"), labels("bug"), both(labels("bug")), "labels", Merged("moved", base=(labels("bug", "Bug"), labels("bug")))),
    Case("one of two local spellings of a label removed takes nothing off GitHub while the other stands", 810, "labels", labels("bug"), labels("Bug"), (labels("bug", "Bug"), labels("Bug")), "labels", Merged("moved", base=(labels("bug"), labels("Bug")))),
    Case("a label removed on GitHub takes every local spelling of it away", 810, "labels", labels("bug", "Bug", "docs"), labels("docs"), (labels("bug", "Bug", "docs"), labels("Bug", "docs")), "labels", Merged("pull", local=labels("docs"), base=both(labels("docs")))),
    Case("two local spellings of a label beside the label on GitHub, in a pair with no base", 810, "labels", labels("bug", "Bug"), labels("BUG"), None, "labels", Merged("equal", base=(labels("bug", "Bug"), labels("BUG")))),
    Case("sets of labels that differ in more than case are a conflict in a pair with no base", 810, "labels", labels("Bug", "docs"), labels("bug", "ui"), None, "labels", Merged("conflict")),
    Case("the local labels taken leave a label on GitHub that differs in case alone as GitHub spells it", 810, "labels", labels("Bug", "docs"), labels("bug", "ui"), None, "labels", Merged("push", github=labels("bug", "docs"), base=(labels("Bug", "docs"), labels("bug", "docs"))), taken=("local", None)),
    Case("the labels of GitHub taken leave a local label that differs in case alone as it is spelled locally", 810, "labels", labels("Bug", "docs"), labels("bug", "ui"), None, "labels", Merged("pull", local=labels("Bug", "ui"), base=(labels("Bug", "ui"), labels("bug", "ui"))), taken=("github", None)),
    Case("two local spellings of a label taken in a pair with no base are written once", 810, "labels", labels("bug", "Bug"), labels("ui"), None, "labels", Merged("push", github=labels("Bug"), base=(labels("bug", "Bug"), labels("Bug"))), taken=("local", None)),
    Case("a row applies to a local label that differs from its value in case alone", 810, "labels", labels("Defect"), labels(), both(labels()), "kinds", Merged("push", github=labels("kind/bug"), base=(labels("Defect"), labels("kind/bug")))),
    Case("a row applies to a label on GitHub that differs from its value in case alone", 810, "labels", labels(), labels("Kind/Bug"), both(labels()), "kinds", Merged("pull", local=labels("bug"), base=(labels("bug"), labels("Kind/Bug")))),
    Case("labels of a row in other cases mean the same in a pair with no base", 810, "labels", labels("DEFECT"), labels("KIND/BUG"), None, "kinds", Merged("equal", base=(labels("DEFECT"), labels("KIND/BUG")))),
    Case("a label of a row removed on GitHub takes every local label of the row away, in every case", 810, "labels", labels("Bug", "DEFECT", "docs"), labels("docs"), (labels("Bug", "DEFECT", "docs"), labels("Kind/Bug", "docs")), "kinds", Merged("pull", local=labels("docs"), base=both(labels("docs")))),
    Case("a local label that a row leaves with no counterpart is not written in another case either", 810, "labels", labels("bug", "Defect"), labels("defect"), (labels("bug"), labels("defect")), "defect", Merged("moved", base=(labels("bug", "Defect"), labels("defect")), unmapped=("Defect",))),
    Case("a milestone whose title differs in case alone is another milestone, in a pair with no base", 810, "milestone", "Next", "next", None, "milestones", Merged("conflict")),
    Case("a milestone spelled in another case locally is written to GitHub", 810, "milestone", "Next", "next", both("next"), "milestones", Merged("push", github="Next", base=both("Next"))),
    # The logins of assignees are compared without regard to case.
    Case("an assignee and a login that differ in case alone are the same person, in a pair with no base", 811, "assignees", labels("Ada", "Grace"), labels("ada-l", "grace"), None, "people", Merged("equal", base=(labels("Ada", "Grace"), labels("ada-l", "grace")))),
    Case("a login that GitHub names in its own spelling after a write is written nowhere", 811, "assignees", labels("Ada", "mallard"), labels("ada-l", "Mallard"), (labels("Ada", "mallard"), labels("ada-l", "mallard")), "people", Merged("moved", base=(labels("Ada", "mallard"), labels("ada-l", "Mallard")))),
    Case("an assignee added on both sides in different cases is written nowhere", 811, "assignees", labels("teal"), labels("Teal"), both(labels()), "people", Merged("both", base=(labels("teal"), labels("Teal")))),
    Case("an assignee removed locally is removed on GitHub in the spelling GitHub holds", 811, "assignees", labels(), labels("Grace"), (labels("grace"), labels("Grace")), "people", Merged("push", github=labels(), base=both(labels()))),
    Case("an assignee removed on GitHub is removed locally in the local spelling", 811, "assignees", labels("grace", "teal"), labels("teal"), (labels("grace", "teal"), labels("Grace", "teal")), "people", Merged("pull", local=labels("teal"), base=both(labels("teal")))),
    Case("the reviewer's name in another case stands for the login", 811, "assignees", labels("ada"), labels(), both(labels()), "people", Merged("push", github=labels("ada-l"), base=(labels("ada"), labels("ada-l")))),
    Case("the login in another case arrives as the reviewer's name", 811, "assignees", labels(), labels("Ada-L"), both(labels()), "people", Merged("pull", local=labels("Ada"), base=(labels("Ada"), labels("Ada-L")))),
    Case("the reviewer's name beside the login in another case, in a pair with no base", 811, "assignees", labels("ADA"), labels("Ada-L"), None, "people", Merged("equal", base=(labels("ADA"), labels("Ada-L")))),
    Case("assignees with no map are compared without regard to case all the same", 811, "assignees", labels("Grace"), labels("grace"), both(labels("grace")), None, Merged("moved", base=(labels("Grace"), labels("grace")))),
    Case("an assignee added on both sides in different cases is written nowhere, with no map either", 811, "assignees", labels("Teal"), labels("teal"), both(labels()), None, Merged("both", base=(labels("Teal"), labels("teal")))),
    Case("labels with no map that differ in case alone are equal in a pair with no base", 810, "labels", labels("Bug"), labels("bug"), None, None, Merged("equal", base=(labels("Bug"), labels("bug")))),
    # A text: merged by lines where both sides changed it.
    Case("a text that neither side changed", 645, "text", TEXT, TEXT, both(TEXT), None, Merged("equal")),
    Case("a text changed locally is written to GitHub, and nothing is merged", 643, "text", LOCAL, TEXT, both(TEXT), None, Merged("push", github=LOCAL, base=both(LOCAL))),
    Case("a text changed on GitHub is written locally, and nothing is merged", 643, "text", TEXT, GITHUB, both(TEXT), None, Merged("pull", local=GITHUB, base=both(GITHUB))),
    Case("a text that both sides changed to the same", 648, "text", LOCAL, LOCAL, both(TEXT), None, Merged("both", base=both(LOCAL))),
    Case("a text that both sides changed merges by lines, and is written to both", 650, "text", LOCAL, GITHUB, both(TEXT), None, Merged("merged", github=BOTH, local=BOTH, base=both(BOTH), merged_text=BOTH), asks=(TEXT, LOCAL, GITHUB)),
    Case("with confirm a text that merged by lines waits", 650, "text", LOCAL, GITHUB, both(TEXT), None, Merged("waits", merged_text=BOTH), confirm=True, asks=(TEXT, LOCAL, GITHUB)),
    Case("a text whose merge clashes is a conflict", 650, "text", LOCAL, RIVAL, both(TEXT), None, Merged("conflict", merged_text=CLASH, clashes=True), asks=(TEXT, LOCAL, RIVAL)),
    Case("a text whose merge clashes is a conflict with confirm too", 650, "text", LOCAL, RIVAL, both(TEXT), None, Merged("conflict", merged_text=CLASH, clashes=True), confirm=True, asks=(TEXT, LOCAL, RIVAL)),
    Case("a merge that gives the text of GitHub is written locally alone", 650, "text", LOCAL, BOTH, both(TEXT), None, Merged("pull", local=BOTH, base=both(BOTH), merged_text=BOTH), asks=(TEXT, LOCAL, BOTH)),
    Case("line endings and blank lines at the two ends are no change of a text", 651, "text", crlf(TEXT) + "\r\n\r\n", "\n" + TEXT + "\n", both(TEXT), None, Merged("equal")),
    Case("blanks at the end of a line are a change of a text, and are written", 651, "text", BROKEN, TEXT, both(TEXT), None, Merged("push", github=BROKEN, base=both(BROKEN))),
    Case("a text is merged and written in its form", 651, "text", crlf(LOCAL) + "\r\n", "\n\n" + GITHUB + "\n", (TEXT + "\n", crlf(TEXT)), None, Merged("merged", github=BOTH, local=BOTH, base=both(BOTH), merged_text=BOTH), asks=(TEXT, LOCAL, GITHUB)),
    Case("each side of a text is compared with its own half of the base", 652, "text", LOCAL, GITHUB, (LOCAL, GITHUB), None, Merged("equal")),
    Case("a text that both sides changed is merged against the local half of the base", 652, "text", LOCAL, GITHUB, (TEXT, HALF), None, Merged("merged", github=BOTH, local=BOTH, base=both(BOTH), merged_text=BOTH), asks=(TEXT, LOCAL, GITHUB)),
    Case("texts that are equal in their form, in a pair with no base", 653, "text", crlf(TEXT), TEXT + "\n", None, None, Merged("equal", base=both(TEXT))),
    Case("texts that differ in a pair with no base are a conflict, and nothing is merged", 653, "text", LOCAL, GITHUB, None, None, Merged("conflict")),
    Case("the merge taken for a text that waits is written to both sides", 646, "text", LOCAL, GITHUB, both(TEXT), None, Merged("merged", github=BOTH, local=BOTH, base=both(BOTH), merged_text=BOTH), confirm=True, taken=("merged", None), asks=(TEXT, LOCAL, GITHUB)),
    Case("the local text taken for a text that waits is written to GitHub", 646, "text", LOCAL, GITHUB, both(TEXT), None, Merged("push", github=LOCAL, base=both(LOCAL)), confirm=True, taken=("local", None), asks=(TEXT, LOCAL, GITHUB)),
    Case("the text of GitHub taken for a text that clashes is written locally", 646, "text", LOCAL, RIVAL, both(TEXT), None, Merged("pull", local=RIVAL, base=both(RIVAL)), taken=("github", None), asks=(TEXT, LOCAL, RIVAL)),
    Case("a file taken for a text that clashes is written to both sides in its form", 646, "text", LOCAL, RIVAL, both(TEXT), None, Merged("merged", github=SETTLED, local=SETTLED, base=both(SETTLED)), taken=("file", SETTLED_FILE), asks=(TEXT, LOCAL, RIVAL)),
    Case("a file that holds the local text is written to GitHub alone", 646, "text", LOCAL, RIVAL, both(TEXT), None, Merged("push", github=LOCAL, base=both(LOCAL)), taken=("file", LOCAL + "\n"), asks=(TEXT, LOCAL, RIVAL)),
    Case("a merge that clashes cannot be taken", 646, "text", LOCAL, RIVAL, both(TEXT), None, Merged("conflict", merged_text=CLASH, clashes=True), taken=("merged", None), asks=(TEXT, LOCAL, RIVAL)),
    Case("the local text taken in a pair with no base", 646, "text", LOCAL, GITHUB, None, None, Merged("push", github=LOCAL, base=both(LOCAL)), taken=("local", None)),
    Case("a file taken in a pair with no base", 646, "text", LOCAL, RIVAL, None, None, Merged("merged", github=SETTLED, local=SETTLED, base=both(SETTLED)), taken=("file", SETTLED_FILE)),
    Case("a merge taken in a pair with no base settles nothing, since nothing was merged", 646, "text", LOCAL, GITHUB, None, None, Merged("conflict"), taken=("merged", None)),
    Case("with auto a choice for a text that merged by lines changes nothing", 646, "text", LOCAL, GITHUB, both(TEXT), None, Merged("merged", github=BOTH, local=BOTH, base=both(BOTH), merged_text=BOTH), taken=("local", None), asks=(TEXT, LOCAL, GITHUB)),
]


class Step(NamedTuple):
    """One merge of a series: the local value and the value on GitHub that it finds, the merge it must give, and
    what the user chose before it."""

    local: object
    github: object
    merged: Merged
    taken: tuple[str, str | None] | None = None


class Series(NamedTuple):
    """Merges of one sync attribute of one pair, one after the other: the two halves of the sync base the first one
    finds, None for a pair that has none, the name of the map in MAPS, and the steps. Each step is merged on the
    base the one before answered, or on the base that one was merged on where it answered none."""

    name: str
    rule: int
    attribute: str
    base: tuple[object, object] | None
    map: str | None
    steps: tuple[Step, ...]


# What a side changed while the other holds a value with no counterpart is written nowhere, and stays a change.
SERIES = [
    Series(
        "a state set while GitHub holds a status that no row names is not overwritten when that status goes back",
        644,
        "state",
        ("todo", "S_3"),
        "states",
        (
            Step("complete", "S_9", Merged("moved", base=("todo", "S_9"), unmapped=("S_9",))),
            Step("complete", "S_3", Merged("conflict")),
            Step("complete", "S_3", Merged("push", github="S_6", base=("complete", "S_6")), taken=("local", None)),
        ),
    ),
    Series(
        "a state set after a status that no row names came is not overwritten by the status that comes after it",
        644,
        "state",
        ("todo", "S_3"),
        "states",
        (
            Step("todo", "S_9", Merged("moved", base=("todo", "S_9"), unmapped=("S_9",))),
            Step("complete", "S_9", Merged("equal")),
            Step("complete", "S_9", Merged("equal")),
            Step("complete", "S_4", Merged("conflict")),
            Step("complete", "S_4", Merged("pull", local="in progress", base=("in progress", "S_4")), taken=("github", None)),
        ),
    ),
    Series(
        "a state that waited behind a status that no row names is equal once GitHub holds the status it means",
        648,
        "state",
        ("todo", "S_3"),
        "states",
        (
            Step("todo", "S_9", Merged("moved", base=("todo", "S_9"), unmapped=("S_9",))),
            Step("complete", "S_9", Merged("equal")),
            Step("complete", "S_6", Merged("both", base=("complete", "S_6"))),
        ),
    ),
    Series(
        "a state set back after it waited behind a status that no row names is no change",
        645,
        "state",
        ("todo", "S_3"),
        "states",
        (
            Step("todo", "S_9", Merged("moved", base=("todo", "S_9"), unmapped=("S_9",))),
            Step("complete", "S_9", Merged("equal")),
            Step("todo", "S_9", Merged("equal")),
        ),
    ),
    Series(
        "a status set while the local state has no counterpart is not overwritten by the state that comes after it",
        644,
        "state",
        ("todo", "S_3"),
        "done",
        (
            Step("complete", "S_3", Merged("moved", base=("complete", "S_3"), unmapped=("complete",))),
            Step("complete", "S_4", Merged("equal")),
            Step("todo", "S_4", Merged("conflict")),
            Step("todo", "S_4", Merged("pull", local="in progress", base=("in progress", "S_4")), taken=("github", None)),
        ),
    ),
    Series(
        "a status that waited behind a state with no counterpart is equal once the local state means it",
        648,
        "state",
        ("todo", "S_3"),
        "done",
        (
            Step("complete", "S_3", Merged("moved", base=("complete", "S_3"), unmapped=("complete",))),
            Step("complete", "S_4", Merged("equal")),
            Step("in progress", "S_4", Merged("both", base=("in progress", "S_4"))),
        ),
    ),
    Series(
        "a milestone set on GitHub while the local one has no counterpart is not taken away when the local one goes",
        644,
        "milestone",
        (None, None),
        "lacking",
        (
            Step("2.0.0", None, Merged("moved", base=("2.0.0", None), unmapped=("2.0.0",))),
            Step("2.0.0", "1.8.0", Merged("equal")),
            Step(None, "1.8.0", Merged("conflict")),
            Step(None, "1.8.0", Merged("pull", local="1.8.0", base=both("1.8.0")), taken=("github", None)),
        ),
    ),
    Series(
        "a status set after a pair with no base met a state with no counterpart is not overwritten",
        644,
        "state",
        None,
        "done",
        (
            Step("complete", "S_3", Merged("moved", base=("complete", "S_3"), unmapped=("complete",))),
            Step("complete", "S_4", Merged("equal")),
            Step("todo", "S_4", Merged("conflict")),
        ),
    ),
]

# A label and a login keep the spelling of each side from one merge to the next, and a difference of case alone is
# never written.
SPELLINGS = [
    Series(
        "a label added locally that the repository holds in another case settles once GitHub holds it in its own spelling",
        810,
        "labels",
        both(labels("page")),
        "labels",
        (
            Step(labels("Kind-Docs", "page"), labels("page"), Merged("push", github=labels("Kind-Docs", "page"), base=both(labels("Kind-Docs", "page")))),
            Step(labels("Kind-Docs", "page"), labels("kind-docs", "page"), Merged("moved", base=(labels("Kind-Docs", "page"), labels("kind-docs", "page")))),
            Step(labels("Kind-Docs", "page"), labels("kind-docs", "page"), Merged("equal")),
            Step(labels("page"), labels("kind-docs", "page"), Merged("push", github=labels("page"), base=both(labels("page")))),
        ),
    ),
    Series(
        "a pair with no base whose labels differ in case alone writes nothing, and then carries what either side changes",
        810,
        "labels",
        None,
        "labels",
        (
            Step(labels("Bug", "Docs"), labels("bug", "docs"), Merged("equal", base=(labels("Bug", "Docs"), labels("bug", "docs")))),
            Step(labels("Bug", "Docs", "page"), labels("bug", "docs"), Merged("push", github=labels("bug", "docs", "page"), base=(labels("Bug", "Docs", "page"), labels("bug", "docs", "page")))),
            Step(labels("Bug", "Docs", "page"), labels("bug", "page"), Merged("pull", local=labels("Bug", "page"), base=(labels("Bug", "page"), labels("bug", "page")))),
            Step(labels("Bug", "page"), labels("bug", "page"), Merged("equal")),
        ),
    ),
    Series(
        "an assignee whose login GitHub names in its own spelling settles, and is taken off GitHub when it goes locally",
        811,
        "assignees",
        both(labels()),
        "people",
        (
            Step(labels("Mallard"), labels(), Merged("push", github=labels("Mallard"), base=both(labels("Mallard")))),
            Step(labels("Mallard"), labels("mallard"), Merged("moved", base=(labels("Mallard"), labels("mallard")))),
            Step(labels("Mallard"), labels("mallard"), Merged("equal")),
            Step(labels(), labels("mallard"), Merged("push", github=labels(), base=both(labels()))),
        ),
    ),
]
