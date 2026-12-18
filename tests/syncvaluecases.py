"""The table of the attribute value mappings of the GitHub sync, rules 635 to 642 and 810 to 812, which
`tests/oracle/test_gh_sync_values.py` holds `syncvalues.value_map`, `form`, `described` and `as_sent` to with no
repository, no database and no GitHub: maps given by their rows, the issue statuses of the twin's repository, the ids
the status names were bound to and the reviewer's name with the login, each with what it answers for chosen values
(`MAPS`); the form in which each kind of value is compared (`FORMS`); the form in which it is printed (`DESCRIBED`);
and values sent to GitHub beside what GitHub answered, with whether the two are the same (`ANSWERS`). Data alone: a
row is its local values and its values on GitHub, and an issue status the fields of `syncvalues.Status`, which the
tests make of them."""

import hashlib
from collections.abc import Mapping
from typing import NamedTuple

# The eight issue statuses that GitHub's API names, as a repository holds them: the node id, the id in REST, the
# name and the key of the category of each.
EIGHT = (
    ("S_1", 1, "Draft", "backlog"),
    ("S_2", 2, "Backlog", "backlog"),
    ("S_3", 3, "Todo", "planned"),
    ("S_4", 4, "In progress", "started"),
    ("S_5", 5, "In review", "started"),
    ("S_6", 6, "Done", "completed"),
    ("S_7", 7, "Not planned", "not_planned"),
    ("S_8", 8, "Duplicate", "duplicate"),
)
# An issue status that the owner of a repository made.
BLOCKED = ("S_9", 9, "Blocked", "planned")
# The id each name had when the list of the repository was first read.
BOUND = {name: node for node, _, name, _ in EIGHT}
# The six rows of the built-in table of states, as the design gives them.
BUILT_IN = (
    (("inbox",), ("Backlog",)),
    (("proposed",), ("Draft",)),
    (("todo", "paused"), ("Todo",)),
    (("in progress",), ("In progress", "In review")),
    (("complete",), ("Done",)),
    (("cancelled",), ("Not planned", "Duplicate")),
)
STATES = ("inbox", "proposed", "todo", "in progress", "paused", "complete", "cancelled")
PLAIN = ("open", "closed:completed", "closed:not_planned", "closed:duplicate")
# The reviewer's name in CoDuck and the login it stands for.
ME = ("Ada", "ada-l")

# What the built-in table answers in a repository that holds the eight issue statuses.
BUILT_GITHUB_OF = {"inbox": "S_2", "proposed": "S_1", "todo": "S_3", "paused": "S_3", "in progress": "S_4", "complete": "S_6", "cancelled": "S_7"}
BUILT_LOCAL_OF = {"S_1": "proposed", "S_2": "inbox", "S_3": "todo", "S_4": "in progress", "S_5": "in progress", "S_6": "complete", "S_7": "cancelled", "S_8": "cancelled"}
BUILT_SAME = (("inbox", "S_2"), ("proposed", "S_1"), ("todo", "S_3"), ("paused", "S_3"), ("in progress", "S_4"), ("in progress", "S_5"), ("complete", "S_6"), ("cancelled", "S_7"), ("cancelled", "S_8"))
# How an issue with no issue status is read, by its open or closed state, where no row says otherwise.
PLAIN_LOCAL_OF = {"open": "inbox", "closed:completed": "complete", "closed:not_planned": "cancelled", "closed:duplicate": "cancelled"}
PLAIN_SAME = (
    ("inbox", "open"),
    ("proposed", "open"),
    ("todo", "open"),
    ("in progress", "open"),
    ("paused", "open"),
    ("complete", "closed:completed"),
    ("cancelled", "closed:not_planned"),
    ("cancelled", "closed:duplicate"),
)

Row = tuple[tuple[str, ...], tuple[str, ...]]


class Map(NamedTuple):
    """One map of the table: the sync attribute, the rows of the sync config, the issue statuses of the twin's
    repository, None or none of them where it has none, the ids the status names were bound to, None where nothing
    was bound, and the
    reviewer's name with the login, None for files. `github_of` gives for a local value the value written to GitHub,
    `local_of` for a value on GitHub the value written locally, each None where the value has no counterpart; `same`
    holds pairs of a local value and a value on GitHub that mean the same, and `differ` pairs that do not."""

    name: str
    rule: int
    attribute: str
    rows: tuple[Row, ...]
    statuses: tuple[tuple[str, int, str, str], ...] | None
    registered: Mapping[str, str] | None
    me: tuple[str, str] | None
    github_of: Mapping[str, str | None]
    local_of: Mapping[str, str | None]
    same: tuple[tuple[str, str], ...] = ()
    differ: tuple[tuple[str, str], ...] = ()


def without(statuses: tuple[tuple[str, int, str, str], ...], node: str) -> tuple[tuple[str, int, str, str], ...]:
    return tuple(status for status in statuses if status[0] != node)


def renamed(statuses: tuple[tuple[str, int, str, str], ...], node: str, name: str) -> tuple[tuple[str, int, str, str], ...]:
    return tuple((status[0], status[1], name, status[3]) if status[0] == node else status for status in statuses)


MAPS = [
    # Rule 635: the built-in table, in both directions.
    Map("without rows a state maps to an issue status by the built-in table, and back", 635, "state", (), EIGHT, BOUND, None, BUILT_GITHUB_OF, BUILT_LOCAL_OF, BUILT_SAME, (("todo", "S_4"), ("complete", "S_7"), ("inbox", "S_1"))),
    Map("where nothing was bound, the names go by the list as it was read", 635, "state", (), EIGHT, None, None, BUILT_GITHUB_OF, BUILT_LOCAL_OF, BUILT_SAME, (("paused", "S_2"),)),
    # Rule 636: several local values that map to one value on GitHub, and several on GitHub that map to one local.
    Map("todo and paused both mean Todo, and in progress means In progress and In review", 636, "state", (), EIGHT, BOUND, None, {"todo": "S_3", "paused": "S_3"}, {"S_3": "todo", "S_5": "in progress"}, (("todo", "S_3"), ("paused", "S_3"), ("in progress", "S_4"), ("in progress", "S_5")), (("paused", "S_4"),)),
    Map("two local labels of one row both mean its label on GitHub", 636, "labels", ((("bug", "defect"), ("kind/bug",)),), None, None, None, {"bug": "kind/bug", "defect": "kind/bug"}, {"kind/bug": "bug"}, (("bug", "kind/bug"), ("defect", "kind/bug")), (("defect", "defect"), ("bug", "bug"))),
    # Rule 637: a row takes over only the values that it names; the three examples of the design.
    Map(
        "a row of paused and Blocked: paused leaves the row of Todo, and todo keeps Todo",
        637,
        "state",
        ((("paused",), ("Blocked",)),),
        (*EIGHT, BLOCKED),
        {**BOUND, "Blocked": "S_9"},
        None,
        {**BUILT_GITHUB_OF, "paused": "S_9"},
        {**BUILT_LOCAL_OF, "S_9": "paused"},
        (("paused", "S_9"), ("todo", "S_3")),
        (("paused", "S_3"), ("todo", "S_9")),
    ),
    Map(
        "a row of doing and In progress: the built-in row then reads in progress with In review",
        637,
        "state",
        ((("doing",), ("In progress",)),),
        EIGHT,
        BOUND,
        None,
        {**BUILT_GITHUB_OF, "doing": "S_4", "in progress": "S_5"},
        {**BUILT_LOCAL_OF, "S_4": "doing", "S_5": "in progress"},
        (("doing", "S_4"), ("in progress", "S_5")),
        (("in progress", "S_4"), ("doing", "S_5")),
    ),
    Map(
        "a row of done and Done: Done leaves its built-in row, and complete has no counterpart",
        637,
        "state",
        ((("done",), ("Done",)),),
        EIGHT,
        BOUND,
        None,
        {**BUILT_GITHUB_OF, "done": "S_6", "complete": None},
        {**BUILT_LOCAL_OF, "S_6": "done"},
        (("done", "S_6"),),
        (("complete", "S_6"),),
    ),
    Map(
        "a row of several values on each side takes each of them out of its built-in row, and writes its first",
        637,
        "state",
        ((("todo", "inbox"), ("Todo", "Backlog")),),
        EIGHT,
        BOUND,
        None,
        {**BUILT_GITHUB_OF, "inbox": "S_3", "todo": "S_3", "paused": None},
        {**BUILT_LOCAL_OF, "S_2": "todo", "S_3": "todo"},
        (("inbox", "S_2"), ("inbox", "S_3"), ("todo", "S_2")),
        (("paused", "S_3"),),
    ),
    # Rule 638: a value with no counterpart.
    Map("an issue status that no row names has no counterpart", 638, "state", (), (*EIGHT, BLOCKED), BOUND, None, BUILT_GITHUB_OF, {**BUILT_LOCAL_OF, "S_9": None}, (), (("paused", "S_9"), ("todo", "S_9"))),
    Map("a state has no default: a word that no row names has no counterpart", 638, "state", (), EIGHT, BOUND, None, {"doing": None, "Todo": None, "S_3": None}, {"Todo": None, "todo": None}, (), (("doing", "S_4"), ("Todo", "Todo"), ("todo", "todo"))),
    Map(
        "after a row of bug and defect, a local label defect and a label bug on GitHub have no counterpart",
        638,
        "labels",
        ((("bug",), ("defect",)),),
        None,
        None,
        None,
        {"bug": "defect", "defect": None, "docs": "docs"},
        {"defect": "bug", "bug": None, "docs": "docs"},
        (("bug", "defect"), ("docs", "docs")),
        (("defect", "defect"), ("bug", "bug"), ("docs", "defect")),
    ),
    Map(
        "a row with a local value alone names no counterpart for it, as for a milestone that the repository lacks",
        638,
        "milestone",
        ((("2.0.0",), ()),),
        None,
        None,
        None,
        {"2.0.0": None, "1.8.0": "1.8.0"},
        {"2.0.0": None, "1.8.0": "1.8.0"},
        (("1.8.0", "1.8.0"),),
        (("2.0.0", "2.0.0"),),
    ),
    # Rule 639: a repository without issue statuses, and an issue without one.
    Map(
        "without issue statuses a state is open, or closed with a reason",
        639,
        "state",
        (),
        None,
        None,
        None,
        {"inbox": "open", "proposed": "open", "todo": "open", "in progress": "open", "paused": "open", "complete": "closed:completed", "cancelled": "closed:not_planned"},
        PLAIN_LOCAL_OF,
        PLAIN_SAME,
        (("todo", "closed:completed"), ("complete", "open"), ("cancelled", "closed:completed"), ("complete", "closed:not_planned"), ("complete", "closed:duplicate")),
    ),
    Map("without issue statuses the ids that were bound are not read", 639, "state", (), None, BOUND, None, {"todo": "open", "complete": "closed:completed"}, PLAIN_LOCAL_OF, PLAIN_SAME),
    Map(
        "a list of issue statuses that holds none is a repository without them: a state is open, or closed with a reason",
        639,
        "state",
        (),
        (),
        {},
        None,
        {"inbox": "open", "proposed": "open", "todo": "open", "in progress": "open", "paused": "open", "complete": "closed:completed", "cancelled": "closed:not_planned"},
        PLAIN_LOCAL_OF,
        PLAIN_SAME,
        (("todo", "closed:completed"), ("complete", "open"), ("todo", "S_3")),
    ),
    Map(
        "without issue statuses a row's status goes by its name: one that the owner made is open",
        639,
        "state",
        ((("paused",), ("Blocked",)),),
        None,
        None,
        None,
        {"paused": "open", "todo": "open", "complete": "closed:completed"},
        PLAIN_LOCAL_OF,
        (("paused", "open"), ("todo", "open")),
        (("paused", "closed:completed"),),
    ),
    Map(
        "without issue statuses a row of done and Done closes as completed, and closed as completed reads as done",
        639,
        "state",
        ((("done",), ("Done",)),),
        None,
        None,
        None,
        {"done": "closed:completed", "complete": None, "todo": "open"},
        {**PLAIN_LOCAL_OF, "closed:completed": "done"},
        (("done", "closed:completed"),),
        (("complete", "closed:completed"), ("done", "open")),
    ),
    Map(
        "Duplicate is never written: a row of dup and Duplicate closes as not planned",
        639,
        "state",
        ((("dup",), ("Duplicate",)),),
        None,
        None,
        None,
        {"dup": "closed:not_planned", "cancelled": "closed:not_planned"},
        PLAIN_LOCAL_OF,
        (("dup", "closed:not_planned"), ("dup", "closed:duplicate"), ("cancelled", "closed:not_planned"), ("cancelled", "closed:duplicate")),
        (("dup", "open"),),
    ),
    Map(
        "closed as not planned and as duplicate read as the first local value of the row of Not planned",
        639,
        "state",
        ((("wontfix", "dropped"), ("Not planned",)),),
        None,
        None,
        None,
        {"wontfix": "closed:not_planned", "dropped": "closed:not_planned", "cancelled": "closed:not_planned"},
        {**PLAIN_LOCAL_OF, "closed:not_planned": "wontfix", "closed:duplicate": "wontfix"},
        (("dropped", "closed:duplicate"), ("cancelled", "closed:not_planned")),
    ),
    Map(
        "where the row of Done is left with no local value, closed as completed reads as complete, and means it too",
        639,
        "state",
        ((("complete",), ("Shipped",)),),
        None,
        None,
        None,
        {"complete": "open"},
        PLAIN_LOCAL_OF,
        (("complete", "open"), ("complete", "closed:completed")),
        (("complete", "closed:not_planned"),),
    ),
    Map(
        "an open issue reads as inbox and means it, also where a row left inbox with no counterpart",
        639,
        "state",
        ((("proposed",), ("Draft", "Backlog")),),
        None,
        None,
        None,
        {"inbox": None, "proposed": "open"},
        PLAIN_LOCAL_OF,
        (("inbox", "open"), ("proposed", "open")),
        (("inbox", "closed:completed"),),
    ),
    Map(
        "an open issue reads as inbox, also where a row holds inbox after another state",
        639,
        "state",
        ((("todo", "inbox"), ("Todo",)),),
        None,
        None,
        None,
        {"inbox": "open", "todo": "open"},
        PLAIN_LOCAL_OF,
        (("inbox", "open"),),
    ),
    Map(
        "an issue without an issue status, in a repository that has them, is read by its open or closed state",
        639,
        "state",
        (),
        EIGHT,
        BOUND,
        None,
        BUILT_GITHUB_OF,
        {**BUILT_LOCAL_OF, **PLAIN_LOCAL_OF},
        (*BUILT_SAME, *PLAIN_SAME),
        (("todo", "closed:completed"), ("complete", "open")),
    ),
    Map(
        "with issue statuses a state is never written as open or closed, also where the repository lacks its status",
        639,
        "state",
        (),
        without(EIGHT, "S_1"),
        BOUND,
        None,
        {**BUILT_GITHUB_OF, "proposed": None},
        {**PLAIN_LOCAL_OF, "S_2": "inbox"},
        (("proposed", "open"),),
        (("proposed", "S_1"),),
    ),
    # Rule 640: a row is bound to the id that its status name had when the list was first read.
    Map(
        "a status renamed on GitHub is still the one of its row, and a new status of the old name is not",
        640,
        "state",
        (),
        (*renamed(EIGHT, "S_3", "Ready"), ("S_9", 9, "Todo", "planned")),
        BOUND,
        None,
        BUILT_GITHUB_OF,
        {**BUILT_LOCAL_OF, "S_9": None},
        BUILT_SAME,
        (("todo", "S_9"), ("paused", "S_9")),
    ),
    Map(
        "a row of the sync config keeps its status after a rename",
        640,
        "state",
        ((("paused",), ("Blocked",)),),
        (*EIGHT, ("S_9", 9, "On hold", "planned")),
        {**BOUND, "Blocked": "S_9"},
        None,
        {"paused": "S_9", "todo": "S_3"},
        {"S_9": "paused", "S_3": "todo"},
        (("paused", "S_9"),),
    ),
    Map(
        "a bound id that the repository holds no more has no counterpart",
        640,
        "state",
        (),
        without(EIGHT, "S_3"),
        BOUND,
        None,
        {**BUILT_GITHUB_OF, "todo": None, "paused": None},
        {"S_2": "inbox", "S_3": None},
        (("inbox", "S_2"),),
        (("todo", "S_3"), ("paused", "S_3")),
    ),
    Map(
        "a name that was not bound has no counterpart, also where the repository holds a status of that name now",
        640,
        "state",
        (),
        EIGHT,
        {name: node for name, node in BOUND.items() if name != "In review"},
        None,
        BUILT_GITHUB_OF,
        {**BUILT_LOCAL_OF, "S_5": None},
        (("in progress", "S_4"),),
        (("in progress", "S_5"),),
    ),
    # Rule 641: a label and a milestone keep their names, and the default counts as a built-in row.
    Map("without rows a label keeps its name", 641, "labels", (), None, None, None, {"bug": "bug", "good first issue": "good first issue"}, {"bug": "bug", "Bug": "Bug"}, (("bug", "bug"),), (("bug", "docs"), ("bug", "bugs"))),
    Map("without rows a milestone keeps its title", 641, "milestone", (), None, None, None, {"1.8.0": "1.8.0"}, {"1.8.0": "1.8.0"}, (("1.8.0", "1.8.0"),), (("1.8.0", "2.0.0"),)),
    Map(
        "a row of a label takes over the names it holds, and every other label keeps its name",
        641,
        "labels",
        ((("kind/bug",), ("bug",)),),
        None,
        None,
        None,
        {"kind/bug": "bug", "bug": None, "docs": "docs"},
        {"bug": "kind/bug", "kind/bug": None, "docs": "docs"},
        (("kind/bug", "bug"), ("docs", "docs")),
        (("bug", "bug"), ("kind/bug", "kind/bug")),
    ),
    Map(
        "a row of a milestone, and the same title for every other",
        641,
        "milestone",
        ((("next",), ("1.8.0",)),),
        None,
        None,
        None,
        {"next": "1.8.0", "1.8.0": None, "2.0.0": "2.0.0"},
        {"1.8.0": "next", "next": None, "2.0.0": "2.0.0"},
        (("next", "1.8.0"), ("2.0.0", "2.0.0")),
        (("next", "next"),),
    ),
    # Rule 642: the assignees.
    Map(
        "in CoDuck the reviewer's name stands for the login, and every other assignee is copied as the text it is",
        642,
        "assignees",
        (),
        None,
        None,
        ME,
        {"Ada": "ada-l", "grace": "grace", "ada-l": "ada-l"},
        {"ada-l": "Ada", "grace": "grace", "Ada": None},
        (("Ada", "ada-l"), ("grace", "grace"), ("ada-l", "ada-l")),
        (("Ada", "Ada"), ("grace", "ada-l")),
    ),
    Map("for files no name stands for a login: an assignee is copied as the text it is", 642, "assignees", (), None, None, None, {"Ada": "Ada", "ada-l": "ada-l"}, {"ada-l": "ada-l", "Ada": "Ada"}, (("ada-l", "ada-l"),), (("Ada", "ada-l"),)),
    Map(
        "a row maps another name, beside the reviewer's",
        642,
        "assignees",
        ((("Grace",), ("grace-h",)),),
        None,
        None,
        ME,
        {"Grace": "grace-h", "Ada": "ada-l", "linus": "linus", "grace-h": None},
        {"grace-h": "Grace", "ada-l": "Ada", "linus": "linus"},
        (("Grace", "grace-h"), ("Ada", "ada-l")),
        (("Grace", "Grace"),),
    ),
    Map(
        "a row that names the reviewer's name takes it over, and the login then has no counterpart",
        642,
        "assignees",
        ((("Ada",), ("lovelace",)),),
        None,
        None,
        ME,
        {"Ada": "lovelace"},
        {"lovelace": "Ada", "ada-l": None},
        (("Ada", "lovelace"),),
        (("Ada", "ada-l"),),
    ),
    Map("a reviewer's name that is the login is copied as every other", 642, "assignees", (), None, None, ("ada", "ada"), {"ada": "ada"}, {"ada": "ada"}, (("ada", "ada"),)),
    # Rule 810: the names of labels are compared without regard to case, and each side keeps its own spelling.
    Map(
        "a label and a label on GitHub that differ in case alone are the same label, and each is written as it is spelled",
        810,
        "labels",
        (),
        None,
        None,
        None,
        {"Kind-Docs": "Kind-Docs", "bug": "bug"},
        {"kind-docs": "kind-docs", "BUG": "BUG"},
        (("Kind-Docs", "kind-docs"), ("bug", "Bug"), ("BUG", "bug"), ("\u00c4rger", "\u00e4rger")),
        (("bug", "bugs"), ("kind-docs", "kind_docs")),
    ),
    Map(
        "a row applies to a label that differs from a value it names in case alone",
        810,
        "labels",
        ((("bug", "defect"), ("kind/bug",)),),
        None,
        None,
        None,
        {"Bug": "kind/bug", "DEFECT": "kind/bug", "Kind/Bug": None, "Docs": "Docs"},
        {"KIND/BUG": "bug", "Kind/bug": "bug", "BUG": None, "Defect": None, "docs": "docs"},
        (("Bug", "Kind/Bug"), ("DEFECT", "kind/bug"), ("Docs", "docs")),
        (("Bug", "bug"), ("Kind/Bug", "kind/bug"), ("Defect", "DEFECT")),
    ),
    Map(
        "a row whose two sides differ in case alone holds for every spelling of each",
        810,
        "labels",
        ((("Bug",), ("bug",)),),
        None,
        None,
        None,
        {"Bug": "bug", "bug": "bug", "BUG": "bug"},
        {"bug": "Bug", "BUG": "Bug"},
        (("Bug", "bug"), ("bug", "BUG")),
        (("bug", "docs"),),
    ),
    Map(
        "a milestone keeps its exact title: one that differs in case alone is another milestone",
        810,
        "milestone",
        ((("next",), ("1.8.0",)),),
        None,
        None,
        None,
        {"next": "1.8.0", "Next": "Next", "1.8.0-RC": "1.8.0-RC"},
        {"1.8.0": "next", "1.8.0-rc": "1.8.0-rc", "Next": "Next"},
        (("next", "1.8.0"), ("Next", "Next")),
        (("Next", "1.8.0"), ("Next", "next"), ("1.8.0-RC", "1.8.0-rc")),
    ),
    Map("a state is compared as it is written, in every case of its letters", 810, "state", (), EIGHT, BOUND, None, {"todo": "S_3", "Todo": None, "TODO": None}, {"S_3": "todo", "s_3": None}, (("todo", "S_3"),), (("Todo", "S_3"), ("todo", "s_3"))),
    # Rule 811: the logins of assignees are compared without regard to case.
    Map(
        "an assignee and a login that differ in case alone are the same person, and each is written as it is spelled",
        811,
        "assignees",
        (),
        None,
        None,
        None,
        {"Grace-H": "Grace-H"},
        {"grace-h": "grace-h"},
        (("Grace-H", "grace-h"), ("grace-h", "GRACE-H")),
        (("grace", "grace-h"),),
    ),
    Map(
        "the reviewer's name and the login it stands for are known in every case",
        811,
        "assignees",
        (),
        None,
        None,
        ME,
        {"ada": "ada-l", "ADA": "ada-l", "Ada-L": "ada-l", "Grace": "Grace"},
        {"ADA-L": "Ada", "Ada-l": "Ada", "ada": None, "grace": "grace"},
        (("ada", "Ada-L"), ("Ada", "ADA-L"), ("Grace", "grace"), ("Ada-L", "ada-l")),
        (("ada", "ADA"), ("grace", "ada-l")),
    ),
    Map(
        "a row of an assignee applies to a name and a login in another case",
        811,
        "assignees",
        ((("Grace",), ("grace-h",)),),
        None,
        None,
        ME,
        {"GRACE": "grace-h", "Grace-H": None, "linus": "linus"},
        {"Grace-H": "Grace", "grace": None, "Linus": "Linus"},
        (("grace", "GRACE-H"), ("linus", "Linus")),
        (("grace", "Grace"),),
    ),
    Map(
        "a row that names the reviewer's name in another case takes it over, and the login then has no counterpart",
        811,
        "assignees",
        ((("ada",), ("lovelace",)),),
        None,
        None,
        ME,
        {"Ada": "lovelace", "ada": "lovelace"},
        {"Lovelace": "ada", "ada-l": None, "ADA-L": None},
        (("Ada", "lovelace"),),
        (("Ada", "ada-l"), ("ada", "ADA-L")),
    ),
    Map(
        "a row that names the login in another case takes it over, and the reviewer's name then has no counterpart",
        811,
        "assignees",
        ((("Grace",), ("ADA-L",)),),
        None,
        None,
        ME,
        {"Ada": None, "Grace": "ADA-L"},
        {"ada-l": "Grace", "ADA-L": "Grace"},
        (("Grace", "ada-l"),),
        (("Ada", "ada-l"), ("Ada", "ADA-L")),
    ),
    # Rule 840: a local assignee written as the login that the reviewer's name stands for is the reviewer.
    Map(
        "the login written locally is the reviewer, and on GitHub it arrives as the reviewer's name",
        840,
        "assignees",
        (),
        None,
        None,
        ME,
        {"ada-l": "ada-l", "ADA-L": "ada-l", "Ada": "ada-l"},
        {"ada-l": "Ada", "Ada-L": "Ada"},
        (("ada-l", "ada-l"), ("ADA-L", "ada-l"), ("ada-l", "Ada-L"), ("Ada", "ada-l")),
        (("ada-l", "Ada"), ("grace", "ada-l")),
    ),
    Map(
        "a row that names the login for another name takes it over on both sides",
        840,
        "assignees",
        ((("Grace",), ("ada-l",)),),
        None,
        None,
        ME,
        {"Grace": "ada-l", "Ada": None, "ada-l": None},
        {"ada-l": "Grace"},
        (("Grace", "ada-l"),),
        (("Ada", "ada-l"), ("ada-l", "ada-l")),
    ),
    Map(
        "a row that names the login as a local name for another login takes that spelling alone",
        840,
        "assignees",
        ((("ada-l",), ("lovelace",)),),
        None,
        None,
        ME,
        {"ada-l": "lovelace", "Ada": "ada-l"},
        {"lovelace": "ada-l", "ada-l": "Ada"},
        (("ada-l", "lovelace"), ("Ada", "ada-l")),
        (("ada-l", "ada-l"), ("Ada", "lovelace")),
    ),
    Map(
        "a row that names the reviewer's name leaves the login with no counterpart, written locally too",
        840,
        "assignees",
        ((("Ada",), ("lovelace",)),),
        None,
        None,
        ME,
        {"Ada": "lovelace", "ada-l": None},
        {"lovelace": "Ada", "ada-l": None},
        (("Ada", "lovelace"),),
        (("ada-l", "ada-l"), ("Ada", "ada-l")),
    ),
]


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


# The form in which a value is compared, kept as the sync base and written: the sync attribute, a value as a side
# holds it, and its form.
FORMS = [
    ("text", "one\r\ntwo\r\n", "one\ntwo"),
    ("text", "one\rtwo", "one\ntwo"),
    ("text", "one\ntwo\n", "one\ntwo"),
    ("text", "\n\n \t\none\n\ntwo\n\t\n\n", "one\n\ntwo"),
    ("text", "one  \ntwo\t\nthree ", "one  \ntwo\t\nthree "),
    ("text", "\n    indented\nplain", "    indented\nplain"),
    ("text", "one\n   \ntwo", "one\n   \ntwo"),
    ("text", "", ""),
    ("text", " \n\t\r\n", ""),
    ("text", None, ""),
    ("title", "  Read   the\theader once ", "Read the header once"),
    ("title", "Read the header once", "Read the header once"),
    ("title", "Run 10\u00a0km  a\u00a0 day", "Run 10\u00a0km a\u00a0 day"),
    ("title", "\u3000Read\u3000the header\u3000", "\u3000Read\u3000the header\u3000"),
    ("title", None, ""),
    ("state", "in progress", "in progress"),
    ("state", "S_4", "S_4"),
    ("labels", ["bug", "docs", "bug"], frozenset({"bug", "docs"})),
    ("labels", (), frozenset()),
    ("labels", None, frozenset()),
    ("assignees", {"Ada", "grace"}, frozenset({"Ada", "grace"})),
    ("milestone", "1.8.0", "1.8.0"),
    ("milestone", None, None),
    ("milestone", "", None),
    ("projects", True, True),
    ("projects", False, False),
]

# The form in which a value is printed with -j: a text as the number of its lines and the SHA-256 of its form, a
# set as a sorted list, and every other value as its form.
DESCRIBED = [
    ("text", "one\r\ntwo\r\n\r\n", {"lines": 2, "digest": digest("one\ntwo")}),
    ("text", "one", {"lines": 1, "digest": digest("one")}),
    ("text", "one\n\n\nfour  ", {"lines": 4, "digest": digest("one\n\n\nfour  ")}),
    ("text", "", {"lines": 0, "digest": digest("")}),
    ("title", " Read  the header once ", "Read the header once"),
    ("state", "todo", "todo"),
    ("labels", frozenset({"docs", "bug", "api"}), ["api", "bug", "docs"]),
    ("labels", frozenset(), []),
    ("assignees", ["grace", "Ada"], ["Ada", "grace"]),
    ("milestone", "1.8.0", "1.8.0"),
    ("milestone", None, None),
    ("projects", True, True),
]

# Rule 812: a value as it was sent to GitHub, what GitHub answered, and whether the answer is the value sent: each in
# its form, and labels and assignees without regard to case.
ANSWERS = [
    ("labels", frozenset({"Kind-Docs", "page"}), frozenset({"kind-docs", "page"}), True),
    ("labels", frozenset({"bug", "Bug"}), frozenset({"bug"}), True),
    ("labels", ["bug", "docs"], frozenset({"docs", "bug"}), True),
    ("labels", frozenset(), None, True),
    ("labels", frozenset({"Kind-Docs"}), frozenset({"kind-docs", "page"}), False),
    ("labels", frozenset({"bug", "docs"}), frozenset({"bug"}), False),
    ("labels", frozenset({"bug"}), frozenset({"bugs"}), False),
    ("labels", frozenset({"bug"}), frozenset(), False),
    ("assignees", frozenset({"Mallard", "teal"}), frozenset({"mallard", "Teal"}), True),
    ("assignees", frozenset({"mallard", "teal"}), frozenset({"mallard"}), False),
    ("milestone", "1.8.0", "1.8.0", True),
    ("milestone", "", None, True),
    ("milestone", "Next", "next", False),
    ("milestone", "1.8.0", None, False),
    ("title", "Keep  the\tsplit ", "Keep the split", True),
    ("title", "Keep the split", "keep the split", False),
    ("text", "one\r\ntwo\r\n", "\none\ntwo", True),
    ("text", "One", "one", False),
    ("text", "one  ", "one", False),
    ("state", "S_3", "S_3", True),
    ("state", "S_3", "s_3", False),
    ("state", "closed:completed", "open", False),
    ("projects", True, True, True),
    ("projects", True, False, False),
]
