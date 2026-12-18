"""The values of the sync attributes of the GitHub sync, rules 635 to 653: the built-in table of states, the
attribute value mappings, which say which local values and which values on GitHub mean the same, the form in which
two values are compared, the sync base of a pair with its two halves, and the merge of one sync attribute of one
pair. A text is merged by lines through a merger passed in, so the module runs no git. It is pure, rule 582, as
syncconfig.py is: of CoDuck's modules it imports common, without its names that run git or read outside, model,
tasks and syncconfig alone.

The value of a sync attribute is a string for `title` and `text`; for `state` a local state, or on GitHub the id of
an issue status or a word of `PLAIN`; a frozenset for `labels` and `assignees`; a string or None for `milestone`;
and a bool for `projects`."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from coduck.syncconfig import Row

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


@dataclass(frozen=True)
class Status:
    """An issue status of a repository on GitHub: its node id in GraphQL, its id in REST, its name and the key of
    its category."""

    id: str
    number: int | None
    name: str
    category: str


@dataclass(frozen=True)
class ValueMap:
    """The attribute value mapping of one sync attribute as a sync run uses it: its rows, and whether a value that
    no row names maps to itself."""

    attribute: str
    rows: tuple[Row, ...]
    identity: bool


@dataclass(frozen=True)
class Base:
    """The sync base of one sync attribute of a pair: the value each side held when the two were last equal."""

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
    """The merge of one sync attribute of one pair. `outcome` is equal, push, pull, both, moved, conflict, waits or
    merged; `github` and `local` are the values to write, None for none; `base` is the sync base once the writes
    read back, None to keep the one there is."""

    outcome: str
    github: object | None
    local: object | None
    base: Base | None
    merged_text: str | None = None
    clashes: bool = False
    unmapped: tuple[str, ...] = ()


# Merges a text by lines: the base, ours and theirs to the merged text and the number of its conflicts.
Merger = Callable[[str, str, str], tuple[str, int]]
