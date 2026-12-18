"""The plan of a sync run of the GitHub sync, rules 655 to 669, as functions of values: the reading of the pairs
from the twin fields of the local issues and the pairs cache, the sets that follow from the two sync sets of a sync
config, the steps of a sync run and their order, the cap on creates, what finishing an open step of the sync log
does, the membership of the project of a project sync, the sets of comments of a mirrored thread, and the JSON of a
plan, of the report of a sync run and of the open items. It is pure, rule 582: it reads no file, no clock and no
database, and of CoDuck's modules it imports common, without its names that run git or read outside, model, tasks,
syncconfig and syncvalues alone. The sync run that reads both sides builds its inputs, the time among them, and
acts on its answers."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from coduck.syncconfig import Config
from coduck.syncvalues import Base, Merger, Taken, ValueMap


@dataclass(frozen=True)
class Local:
    """A local issue as its store gives it. `key` is its name in CoDuck or the absolute path of its file, `twin`
    its twin field as read, and `values` its sync attributes, None where it is no issue file or one CoDuck cannot
    read, with what is wrong in `problem`. `changed` is when it was last changed, in seconds since the epoch."""

    key: str
    twin: str | None
    values: Mapping[str, object] | None
    problem: str | None
    changed: float
    product: str | None
    boards: frozenset[str]
    archived: bool


@dataclass(frozen=True)
class Remote:
    """An issue on GitHub as a look read it: its address, OWNER/NAME#N, and its sync attributes in the values of
    GitHub."""

    address: str
    values: Mapping[str, object]
    node_id: str
    author: str
    updated: str
    projects: frozenset[str]


@dataclass(frozen=True)
class Cached:
    """A pair as the pairs cache holds it: its local issue, its twin, its sync base by sync attribute, and for a
    file that a sync run moved into the archive the path it had before."""

    local: str
    twin: str
    base: Mapping[str, Base]
    archived_from: str | None


@dataclass(frozen=True)
class Reading:
    """The pairs of a local issue store, read from the twin fields of its issues set against the pairs cache: the
    twins that two or more local issues name, with those issues; the pairs the pairs cache knows; the files that
    were renamed; the pairs no sync run has seen; and the pairs of the pairs cache whose local issue names its twin
    no more, whose local issue is gone, and whose local issue is there and is no issue file any more."""

    named_twice: Mapping[str, tuple[str, ...]]
    known: Mapping[str, Cached]
    renamed: Mapping[str, str]
    unseen: Mapping[str, str]
    unpaired: tuple[Cached, ...]
    gone: tuple[Cached, ...]
    broken: tuple[Cached, ...]


@dataclass(frozen=True)
class Sets:
    """The five sets of a sync config: its two sync sets, the issues on GitHub and the local issues that pass its
    filters; the local issues a sync run merges with their twins, each with its twin; the local issues that get a
    twin; and the issues on GitHub that get a local issue."""

    gh: frozenset[str]
    local: frozenset[str]
    paired: Mapping[str, str]
    missing_remote: tuple[str, ...]
    missing_local: tuple[str, ...]


@dataclass(frozen=True)
class World:
    """All that a plan is made from. `maps` holds the attribute value mappings by repository and sync attribute;
    `taken` the choices of the user and `failed` the failures that stay, each by local issue and sync attribute;
    `held` the locals and twins that an open step of another sync config names."""

    config: Config
    name: str
    store: str
    locals: tuple[Local, ...]
    remotes: Mapping[str, Remote]
    cached: tuple[Cached, ...]
    maps: Mapping[str, Mapping[str, ValueMap]]
    taken: Mapping[tuple[str, str], Taken]
    failed: Mapping[tuple[str, str], str]
    held: frozenset[str]
    now: float
    creates_allowed: int
    merger: Merger


@dataclass(frozen=True)
class Step:
    """One step of a sync run: its word, the local issue and the twin it is about, the sync attribute it writes
    with the value before and after, where it creates, and the sync base it leaves."""

    step: str
    local: str | None
    github: str | None
    attribute: str | None
    before: object
    after: object
    where: str | None
    base: Base | None
    merged_text: str | None = None
    clashes: bool = False


@dataclass(frozen=True)
class Plan:
    """The plan of a sync run: what it was made from, the reading of the pairs, the sets, the steps in their order,
    the open items, how many creates the hour still allows, and the files that are no issue files."""

    world: World
    reading: Reading
    sets: Sets
    steps: tuple[Step, ...]
    open_items: tuple[dict, ...]
    creates_left: int
    not_issue_files: tuple[dict, ...]


# The parts of this module that are yet to come, each where it will stand.
# The GitHub sync: the reading of the pairs, the sets and the plan of a product sync.
# The GitHub sync: the membership of the project of a project sync.
# The GitHub sync: the sets of comments of a mirrored thread.
# The GitHub sync: what finishing an open step does, and the JSON of a plan and of a report.
# The GitHub sync: the JSON of the open items.
