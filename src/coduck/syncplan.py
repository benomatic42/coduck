"""The plan of a sync run of the GitHub sync, rules 655 to 669, as functions of values: the reading of the pairs
from the twin fields of the local issues and the pairs cache, the sets that follow from the two sync sets of a sync
config, the steps of a sync run and their order, the cap on creates, what finishing an open step of the sync log
does, the membership of the project of a project sync, the sets of comments of a mirrored thread, and the JSON of a
plan, of the report of a sync run and of the open items. It is pure, rule 582: it reads no file, no clock and no
database, and of CoDuck's modules it imports common, without its names that run git or read outside, model, tasks,
syncconfig and syncvalues alone. The sync run that reads both sides builds its inputs, the time among them, and
acts on its answers.

A plan is a function of its World alone (`plan`): the local issues of one local issue store, the issues on GitHub
that a look read, the pairs of that store in the pairs cache, the attribute value mappings of each repository, the
choices of the user, the failures that stay and what the open steps of other sync configs name. What it holds:

- The pairs (`read_pairs`, a `Reading`, and `read_world` for a World, whose twins may have moved). A sync run
  reads, judges and writes its own local issue store alone (rule 655). The twin field is the truth (rule 657): a
  local issue and an issue on GitHub are a pair exactly when the field of the local issue names the issue on
  GitHub, and the pairs cache makes no pair and keeps none that no field names, but for a file that is there and
  is no issue file. Two or more local issues that name one twin are in no set, with that twin, and each is an open
  item (rule 656): a twin is one issue on GitHub, whether a field names it by the address it had or by the one it
  moved to, and a file whose pair the pairs cache keeps names the twin of that pair. Nothing of the pairs cache
  changes for a pair that holds such a twin with a local issue that names it or that is not there, and every other
  pair that no field names is dropped, so that the pairs cache never holds a local issue or a twin in two pairs. A
  file that was renamed keeps its pair and its sync base (rule 658). The pair of a local issue that is gone is
  dropped, and its twin gets a new local issue while it is in the sync set (rule 659). An emptied twin field leaves
  two issues without a counterpart, and each gets a new one where it is in a sync set (rule 660). A pair the sync
  has not seen is taken without a sync base, so that every sync attribute in which its issues differ is a conflict
  (rule 661).
- The sets (`sets`, a `Sets`). The two sync sets hold the issues of each side that pass the filter of both sides and
  the filter of their own side (rule 667): the filter of both sides is written with local values and is translated
  for GitHub through the attribute value mappings, the GitHub filter is compared with the values an issue read on
  GitHub holds, so the World holds its `state` as ids of issue statuses or words of `syncvalues.PLAIN`, and where
  the local filter of a sync config for CoDuck names no state, an issue in `inbox` or `proposed` is not in the sync
  set (rule 664). Every filter names a label and a login, of an assignee or of the author of an issue, without
  regard to case, as the merge compares them (rules 810 and 811), and every other value as it is written. A pair
  is merged where one of its two issues is in a sync set, whatever product the local issue has and whatever
  repository its twin is in (rule 663). Only a local issue whose twin field is empty gets a twin,
  and only an issue on GitHub that no local issue of the store names, and that is not the twin of a file there that
  is no issue file, gets a local issue (rule 662). An issue without a counterpart that was last changed before
  `since` gets none (rule 665). Sync configs have no order: each is planned by itself, and once a sync run of one
  created a counterpart, the next finds a pair (rule 666). An issue that an open step of another sync config names
  gets no create (rule 669).
- The steps, in the order a sync run takes them (rule 668): the edits of the pairs cache, `drop`, `renamed` and
  `found`; the creates on GitHub, `create-github`, in the order of the local keys, as many as the World allows; the
  creates of local issues, `create-local`, in the order of the addresses; then pair by pair, in the order of the
  local keys, `follow` where the twin moved, the writes to GitHub, `write-github`, and the local ones,
  `write-local`, each sync attribute by sync attribute in the order of `syncconfig.ATTRIBUTES`; then the steps of
  the project of a project sync, `put-in`, `take-out` and `move`, pair by pair in the order of the local keys; and
  last those of the comments.
- The membership of the project of a project sync (`membership`, rules 765 to 770). Whether an issue is in the
  project is the sync attribute `projects` of its pair, for the one project of the sync config: a local issue is in
  where it stands on the board of the project in CoDuck, or for files where its path is under the pattern and not
  in the archive, and its twin is in where it is an item of the GitHub Project. It is merged as every sync
  attribute is, each side against its own half of the sync base, so that what one side changed reaches the other;
  a pair whose sync base says nothing of it, with one issue in and the other out, is put in on the side that is
  out. A product sync has no such step, and neither has a project sync that leaves `projects` out of what it syncs.
- The open items, each a dict of `kind`, `local`, `github`, `attribute` and `since`, which is None here: a
  `conflict`, a merged text that `waits`, a `failure` that stays, a twin that is `gone`, a paired file that is a
  `not-issue-file`, and a twin that is `named-twice`.

What a step holds, by its word: `drop` the local issue and the twin of the pair, with why in `after`, `unpaired` or
`gone`; `renamed` the file by its new path and its twin, with the path it had in `before` and the new one in
`after`; `found` the local issue and its twin; `create-github` the local issue, and in `where` the repository of the
new twin; `create-local` the issue on GitHub, and in `where` the product of the new local issue, or for files the
path of the sync config with its `{number}` and `{slug}`, which the sync run fills in; `follow` the local issue, with
the address its twin field names in `github` and in `before` and the address the twin moved to in `after`;
`write-github` and `write-local` the local issue, the twin at the address it has now, the sync attribute, in `before`
the value of the side written in its compared form, in `after` the value to write, and in `base` the sync base once
the writes read back as sent; `put-in` and `take-out` the local issue, its twin, the sync attribute `projects`,
whether the side written is in the project in `before` and whether it is to be in `after`, and in `where` the
project that changes, the GitHub Project as the sync config names it or the project in CoDuck; `move` the same for a
file, with the path it is moved to in `where`, which for a file that the pairs cache holds no path of is the path of
the sync config with its `{number}` and `{slug}`, which the sync run fills in as for a new file. A create holds no
values: the sync run takes them from the side it reads just before it creates. The steps of the comments, rules 792
to 800, hold the local issue, the twin at the address it has now and the sync attribute `comments`, and no text:
`post` the id of the message to post in `before`, `receive` the address of the comment to bring in in `before`, and
`edit-message` the id of the message in `before` and the address of its comment in `after`."""

from __future__ import annotations

import datetime
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from coduck import common, syncconfig, syncvalues
from coduck.syncconfig import ATTRIBUTES, Choice, Config, Filter
from coduck.syncvalues import Base, Merged, Merger, Taken, ValueMap

DIGITS = re.compile(r"(\d+)")
# The end of the address of a comment on GitHub, which holds the number of the comment.
COMMENT_NUMBER = re.compile(r"#issuecomment-(\d+)\Z")
# The sync attributes that hold one value on each side, in which a pair is merged.
VALUED = tuple(attribute for attribute in ATTRIBUTES if attribute not in ("projects", "comments"))
# CoDuck means these two as the states of an issue that its user has not taken on yet.
NOT_TAKEN_ON = ("inbox", "proposed")
# The outcomes of a merge that write nothing and wait for the user, each the kind of its open item.
OPEN = ("conflict", "waits")
# The outcomes of a merge that write to GitHub, and those that write locally. The value written can be None, as a
# milestone taken away.
TO_GITHUB, TO_LOCAL = ("push", "merged"), ("pull", "merged")
# The steps that put an issue into the project of a project sync or take it out, on either side.
MEMBERSHIP = ("put-in", "take-out", "move")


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
class Message:
    """A message of a mirrored thread: its id, the text it has now, the address of its comment on GitHub, None while
    it holds none, the name it was written under, and its time."""

    id: str
    body: str
    comment: str | None
    author: str
    at: str


@dataclass(frozen=True)
class Thread:
    """The mirrored thread of an issue in CoDuck: its id and its messages, in the order of the thread."""

    id: str
    messages: tuple[Message, ...]


class Comment(Protocol):
    """A comment of an issue on GitHub as a plan reads one, which syncgithub.Comment is: its number, the address of
    its page, the login of its author, when it was made and last edited, as GitHub writes a time, and its text."""

    @property
    def id(self) -> int: ...

    @property
    def address(self) -> str: ...

    @property
    def author(self) -> str: ...

    @property
    def created(self) -> str: ...

    @property
    def updated(self) -> str: ...

    @property
    def body(self) -> str: ...


@dataclass(frozen=True)
class CommentSets:
    """The three sets of a mirrored thread and the comments of its twin, rules 792 to 797: the messages that hold
    the address of a comment, those that hold none, and the comments that no message holds the address of."""

    paired: tuple[Message, ...]
    to_post: tuple[Message, ...]
    to_bring_in: tuple[Comment, ...]


@dataclass(frozen=True)
class Reading:
    """The pairs of a local issue store, read from the twin fields of its issues set against the pairs cache: the
    twins that two or more local issues name, each by the address it has now, with those issues; the pairs the pairs
    cache knows; the files that were renamed, each from the path the pairs cache holds to the path it has now; the
    pairs no sync run has seen; and the pairs of the pairs cache whose local issue names its twin no more, whose
    local issue is gone, and whose local issue is there and is no issue file any more."""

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
    """All that a plan is made from. `config` holds the state of its GitHub filter in the values an issue read on
    GitHub holds, the ids of issue statuses or the words of `syncvalues.PLAIN`, since a plan knows no issue status
    by its name; `remotes` holds the issues on GitHub by their addresses, a twin that moved under the address its
    twin field names; `maps` the attribute value mappings by repository and sync attribute; `taken` the choices of
    the user and `failed` the failures that stay, each by local issue and sync attribute, a twin that cannot be read
    under the attribute `twin`, with `gone` for one that was deleted and else GitHub's answer; `held` the locals and
    twins that an open step of another sync config names, and those of the creates and the posts of this one that
    are open; `creates_allowed` how many twins a sync run may still create. `threads` holds the mirrored thread of
    each local issue that has one, and `comments` the comments of each twin whose comments the look read, under the
    address its twin field names: a twin that it lacks was not read, which is another thing than a twin without
    comments. `comments_since` holds, for each twin whose comments the sync config read before, the update time of
    the twin at that read, as GitHub writes a time."""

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
    threads: Mapping[str, Thread] = field(default_factory=dict)
    comments: Mapping[str, Sequence[Comment]] = field(default_factory=dict)
    comments_since: Mapping[str, str] = field(default_factory=dict)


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
    the open items, how many creates on GitHub it leaves for a later sync run because the World allows no more, and
    the files that are no issue files."""

    world: World
    reading: Reading
    sets: Sets
    steps: tuple[Step, ...]
    open_items: tuple[dict, ...]
    creates_left: int
    not_issue_files: tuple[dict, ...]


@dataclass(frozen=True)
class Pair:
    """A pair as a sync run merges it: the local issue, its twin as GitHub holds it now, and the sync base of each
    sync attribute, which a pair not seen has none of."""

    local: Local
    values: Mapping[str, object]
    remote: Remote
    base: Mapping[str, Base]


def order(key: str) -> tuple[tuple[str | int, ...], str]:
    """The place of a local key or of an address among others: a run of digits counts as its number, so that the
    issues of CoDuck come by their ids, and the issue 9 of a repository before its issue 10. Two keys that differ in
    the zeros before a number alone come by their text, so that no two keys share a place and the order of a plan
    never follows the order its World holds them in."""
    return tuple(int(part) if at % 2 else part for at, part in enumerate(DIGITS.split(key))), key


def repository(address: str) -> str:
    return address.rpartition("#")[0]


def place(world: World, twin: str) -> str:
    """The address an issue on GitHub has now. A twin that moved is read under the address its twin field names, and
    holds the address it moved to."""
    found = world.remotes.get(twin)
    return twin if found is None else found.address


def item(kind: str, local: str | None, github: str | None, attribute: str | None = None) -> dict:
    """An open item. The sync run fills in since when it waits."""
    return {"kind": kind, "local": local, "github": github, "attribute": attribute, "since": None}


def read_pairs(locals: Sequence[Local], cached: Sequence[Cached]) -> Reading:
    """Rules 656 to 661: the pairs of one local issue store, read from the twin fields of its local issues and set
    against its pairs of the pairs cache. The rows of the table of the design are tried in their order, and the first
    that fits holds. A twin that two or more local issues name is named twice, with every local issue that names it:
    by its twin field, or, for a local issue that is there, is no issue file and has no twin field that can be read,
    by the pair the pairs cache keeps for it. Nothing of the pairs cache changes for a pair that holds such a twin
    with a local issue that names it or that is not there. Every other field that names a twin is a pair: one the
    pairs cache knows, where it holds that same pair; a file renamed, where the pairs cache holds the twin with a
    file that is not at its path any more and holds no pair of the file that names it now; and else a pair not seen,
    which has no sync base. Every other pair of the pairs cache is dropped, where its local issue is there and names
    its twin no more or is not there at all, or kept, where its local issue is there, is no issue file and has no
    twin field that can be read. So no local issue and no twin stands in two pairs once the pairs cache dropped
    these and took the pairs not seen. A file is known by its absolute path and an issue in CoDuck by its name,
    which never changes, so only a file is ever renamed."""
    return read_where(locals, cached, {})


def read_world(world: World) -> Reading:
    """Rules 656 to 661: the pairs of the local issue store of a World, as `read_pairs` reads them, with each twin
    that moved known as the issue at the address it has now."""
    return read_where(world.locals, world.cached, {twin: remote.address for twin, remote in world.remotes.items() if remote.address != twin})


def no_field(local: Local | None) -> bool:
    """Whether a local issue is there, is no issue file and has no twin field that can be read: the local issue of
    a pair that the pairs cache keeps."""
    return local is not None and local.values is None and local.twin is None


def read_where(locals: Sequence[Local], cached: Sequence[Cached], now: Mapping[str, str]) -> Reading:
    """The reading of `read_pairs`, where `now` holds the address each twin that moved has now, by the address a
    twin field names. Rule 656: a twin is one issue on GitHub, so local issues that name it by the address it had
    and by the one it moved to name one twin, which the reading names by the address it has now."""
    there = {local.key: local for local in locals}
    fields = [(local.key, local.twin) for local in locals if local.twin is not None]
    naming: dict[str, list[str]] = {}
    for key, twin in (*fields, *((pair.local, pair.twin) for pair in cached if no_field(there.get(pair.local)))):
        naming.setdefault(now.get(twin, twin), []).append(key)
    named_twice = {twin: tuple(sorted(naming[twin], key=order)) for twin in sorted(naming, key=order) if len(naming[twin]) > 1}
    twice = {key for keys in named_twice.values() for key in keys}
    by_local = {pair.local: pair for pair in cached}
    by_twin = {pair.twin: pair for pair in cached}
    known: dict[str, Cached] = {}
    renamed: dict[str, str] = {}
    unseen: dict[str, str] = {}
    for key, twin in sorted(fields, key=lambda field: order(field[0])):
        if key in twice:
            continue
        pair, held = by_local.get(key), by_twin.get(twin)
        if pair is not None and pair.twin == twin:
            known[key] = pair
        elif Path(key).is_absolute() and held is not None and held.local not in there and pair is None:
            renamed[held.local] = key
        else:
            unseen[key] = twin
    unpaired: list[Cached] = []
    gone: list[Cached] = []
    broken: list[Cached] = []
    for pair in sorted(cached, key=lambda pair: order(pair.local)):
        if pair.local in known or pair.local in renamed:
            continue
        local, names = there.get(pair.local), named_twice.get(now.get(pair.twin, pair.twin))
        if no_field(local):
            broken.append(pair)
        elif names is not None and (local is None or pair.local in names):
            continue
        elif local is None:
            gone.append(pair)
        else:
            unpaired.append(pair)
    return Reading(named_twice, known, {old: renamed[old] for old in sorted(renamed, key=order)}, unseen, tuple(unpaired), tuple(gone), tuple(broken))


def chosen(choice: Choice | None, holds: Callable[[str], bool]) -> bool:
    """Whether an issue passes a filter on a set of its values: it holds every value the filter names, or at least
    one of them."""
    if choice is None:
        return True
    return all(map(holds, choice.values)) if choice.every else any(map(holds, choice.values))


def passes(found: Filter, values: Mapping[str, object], projects: AbstractSet[str], author: str | None, same: Callable[[str, str, object], bool]) -> bool:
    """Rule 667: whether an issue with these values passes a filter. `same` says whether a value the filter names
    for a sync attribute is a value the issue holds. The author of an issue is a login, which is compared without
    regard to case (rule 811)."""

    def holds(attribute: str) -> Callable[[str], bool]:
        held = values.get(attribute)
        among = held if isinstance(held, AbstractSet) else () if held is None else (held,)
        return lambda wanted: any(same(attribute, wanted, value) for value in among)

    return (
        (found.state is None or any(map(holds("state"), found.state)))
        and (found.milestone is None or any(map(holds("milestone"), found.milestone)))
        and chosen(found.labels, holds("labels"))
        and chosen(found.assignees, holds("assignees"))
        and chosen(found.projects, projects.__contains__)
        and (found.author is None or any(plainly("author", wanted, author) for wanted in found.author))
    )


def plainly(attribute: str, wanted: str, held: object) -> bool:
    """Whether a value that a filter names is a value an issue holds, with no attribute value mapping between the
    two. Rules 810 and 811: a label and a login are the same in every case, so that the two issues of a pair that
    spell a label differently pass the same filter; every other value is compared as it is written."""
    return isinstance(held, str) and syncconfig.folded(attribute, wanted) == syncconfig.folded(attribute, held)


def inside(config: Config, local: Local) -> bool:
    """Whether a local issue is in what a sync config for files or a project sync is rooted in on the local side: a
    file whose path the pattern matches and that is not in the archive, whatever the pattern says, or an issue that
    stands on the board of the project in CoDuck, which one that is only a part of an issue on the board does not."""
    if config.store == "files":
        return syncconfig.selects(config, Path(local.key))
    return config.project in local.boards


def projects_key(config: Config) -> str:
    """The name under which the pairs cache keeps the sync base of `projects` of a pair for a project sync: the
    two projects that the sync config pairs. A pair has one sync base of every other sync attribute, which every
    sync config of its local issue store shares, while whether its issues are in a project is a value of each two
    projects that a project sync pairs: under one name, a second project sync of the same state repository would
    read what the first knows of its own projects as said of the other two."""
    return " ".join(["projects", *([] if config.project is None else [config.project]), str(config.github_project)])


def member(config: Config, remote: Remote | None) -> bool:
    """Whether an issue on GitHub is an item of the GitHub Project of a project sync. One that the look did not read
    is none: a look reads every item of the GitHub Project that the filters can pass, and asks GitHub about each
    issue it knows as one of the GitHub Project and that its lists lack (rule 862)."""
    return remote is not None and config.github_project in remote.projects


def selected_locally(config: Config, local: Local) -> bool:
    """Rules 664 and 667: whether a local issue is in the sync set of the sync config: an issue of its product or on
    the board of its project in CoDuck, or an issue file under its pattern and outside its archive, that passes the
    filter of both sides and the local filter. Where the local filter for CoDuck names no state, it passes every
    state but those of `NOT_TAKEN_ON`; the local filter for files has no such default."""
    if local.values is None:
        return False
    rooted = inside(config, local) if config.root == "project" or config.store == "files" else local.product == config.product
    taken_on = config.store != "coduck" or config.local.state is not None or local.values.get("state") not in NOT_TAKEN_ON
    return rooted and taken_on and passes(config.both, local.values, local.boards, None, plainly) and passes(config.local, local.values, local.boards, None, plainly)


def selected_on_github(world: World, remote: Remote) -> bool:
    """Rule 667: whether an issue on GitHub is in the sync set of the sync config: an issue of its repository, or an
    item of its GitHub Project, by the address it has now, that passes the filter of both sides and the GitHub filter.
    The filter of both sides holds local values: the issue passes where it holds a value that the attribute value
    mapping of its repository counts as the same, so that a filter on one of several local values that map to one
    value on GitHub selects the twins of all of them; where the repository has no mapping for a sync attribute, the
    issue passes by the value itself. The GitHub filter holds the values of GitHub as an issue read there holds
    them, and the default of the local filter for CoDuck does not apply here."""
    config = world.config
    maps = world.maps.get(repository(remote.address), {})

    def mapped(attribute: str, wanted: str, held: object) -> bool:
        found = maps.get(attribute)
        return plainly(attribute, wanted, held) if found is None else isinstance(held, str) and found.same(wanted, held)

    rooted = config.github_project in remote.projects if config.root == "project" else repository(remote.address) == config.repo
    return rooted and passes(config.both, remote.values, remote.projects, remote.author, mapped) and passes(config.github, remote.values, remote.projects, remote.author, plainly)


def sets(world: World, reading: Reading) -> Sets:
    """Rules 662 to 664 and 667: the five sets of a sync config, of the reading of its World (`read_world`). GH and
    LOCAL are its two sync sets, an issue on GitHub by the address it has now. PAIRED holds every issue of LOCAL
    whose twin field names an issue, and every other local issue of the store whose twin is in GH, each with its
    twin as its field names it, so a pair is merged where only one of its issues is in a sync set. MISSING_REMOTE is
    LOCAL without PAIRED. MISSING_LOCAL is GH without every issue that a twin field of the store names, and without
    the twin of a file that is no issue file where the pairs cache holds its pair. The local issues that name one
    twin together, and that twin, are in no set."""
    twice = {key for keys in reading.named_twice.values() for key in keys}
    named = {place(world, local.twin) for local in world.locals if local.twin is not None} | {place(world, pair.twin) for pair in reading.broken}
    gh = frozenset(remote.address for remote in world.remotes.values() if selected_on_github(world, remote)) - {place(world, twin) for twin in reading.named_twice}
    local = frozenset(found.key for found in world.locals if found.key not in twice and selected_locally(world.config, found))
    issues = sorted((found for found in world.locals if found.values is not None and found.key not in twice), key=lambda found: order(found.key))
    paired = {found.key: found.twin for found in issues if found.twin is not None and (found.key in local or place(world, found.twin) in gh)}
    return Sets(gh, local, paired, tuple(sorted(local - set(paired), key=order)), tuple(sorted(gh - named, key=order)))


def cache_steps(world: World, reading: Reading) -> tuple[Step, ...]:
    """Rules 657 to 659: the steps that bring the pairs cache in line with the twin fields. The drops come first, then
    the new paths, then the pairs not seen, so that the pairs cache never holds a local issue or a twin twice: a
    pair the reading leaves as it is shares neither with a pair these steps make."""
    twins = {local.key: local.twin for local in world.locals}
    drops = sorted([(pair, "unpaired") for pair in reading.unpaired] + [(pair, "gone") for pair in reading.gone], key=lambda dropped: order(dropped[0].local))
    return (
        *(Step("drop", pair.local, pair.twin, None, None, why, None, None) for pair, why in drops),
        *(Step("renamed", new, twins[new], None, old, new, None, None) for old, new in reading.renamed.items()),
        *(Step("found", key, twin, None, None, None, None, None) for key, twin in reading.unseen.items()),
    )


def since_of(config: Config) -> float | None:
    """Rule 665: the start of the day that `since` names, at midnight UTC, in seconds since the epoch; None where
    the sync config names none."""
    return None if config.since is None else datetime.datetime.combine(config.since, datetime.time(), datetime.UTC).timestamp()


def create_steps(world: World, found: Sets) -> tuple[tuple[Step, ...], int]:
    """Rules 662, 665 and 669: the creates, and how many creates on GitHub are left for a later sync run. Every
    local issue of MISSING_REMOTE gets a twin in the repository the sync config creates in, and every issue of
    MISSING_LOCAL a local issue, but for one that was last changed before `since`, one that an open step of another
    sync config names, and a local issue of which the World holds a failure that stays, as a create that GitHub
    refused. The twins are created in the order of the local keys, as many as the World allows."""
    config, since = world.config, since_of(world.config)
    changed = {local.key: local.changed for local in world.locals}
    updated = {remote.address: remote.updated for remote in world.remotes.values()}
    failed = {key for key, _ in world.failed}
    twins = [key for key in found.missing_remote if key not in world.held and key not in failed and (since is None or changed[key] >= since)]
    issues = [address for address in found.missing_local if address not in world.held and (since is None or common.seconds(updated[address]) >= since)]
    allowed = twins[: max(world.creates_allowed, 0)]
    where = config.create_path if config.store == "files" else config.create_product or config.product
    return (
        *(Step("create-github", key, None, None, None, None, config.create_repo, None) for key in allowed),
        *(Step("create-local", None, address, None, None, None, where, None) for address in issues),
    ), len(twins) - len(allowed)


def pairs_of(world: World, reading: Reading, keys: Iterable[str]) -> list[Pair]:
    """The pairs of these local issues as a sync run merges them, in their order. It merges none of a local issue
    that is not there, is no issue file, names no twin or one that is named twice, or whose twin could not be read
    or was not read. A known pair has the sync base of the pairs cache, a renamed file that of the path it had, and
    a pair not seen none."""
    there = {local.key: local for local in world.locals}
    twice = {key for keys in reading.named_twice.values() for key in keys}
    held = {pair.local: pair.base for pair in world.cached}
    bases = {key: pair.base for key, pair in reading.known.items()} | {new: held[old] for old, new in reading.renamed.items()}
    found: list[Pair] = []
    for key in keys:
        local = there.get(key)
        if local is None or local.values is None or local.twin is None or key in twice or (key, "twin") in world.failed:
            continue
        remote = world.remotes.get(local.twin)
        if remote is not None:
            found.append(Pair(local, local.values, remote, bases.get(key, {})))
    return found


def merged(world: World, pair: Pair) -> dict[str, Merged]:
    """Rules 661 and 663: the merge of each sync attribute of a pair that the sync config syncs and both of its
    issues hold a value of, in the order of `VALUED`, with the attribute value mappings of the repository the twin
    is in and the choice of the user where there is one. A sync attribute whose write failed for good is left out
    until the sync run tries it again."""
    config, key = world.config, pair.local.key
    maps = world.maps.get(repository(pair.remote.address), {})
    return {
        attribute: syncvalues.merge(attribute, pair.values[attribute], pair.remote.values[attribute], pair.base.get(attribute), maps.get(attribute), confirm=config.text_merge == "confirm", merger=world.merger, taken=world.taken.get((key, attribute)))
        for attribute in VALUED
        if attribute in config.fields and (key, attribute) not in world.failed and attribute in pair.values and attribute in pair.remote.values
    }


def steps_of(pair: Pair, found: Mapping[str, Merged]) -> tuple[Step, ...]:
    """Rule 668: the steps of one pair: `follow` where its twin moved, then its writes to GitHub, then its local
    ones, each in the order of the sync attributes. A text merged by lines is written to both sides, each write
    with the merge. A conflict and a text that waits write nothing, and neither does a sync attribute that is equal
    or whose sync base alone moves."""
    key, twin, address = pair.local.key, pair.local.twin, pair.remote.address
    return (
        *((Step("follow", key, twin, None, twin, address, None, None),) if twin != address else ()),
        *(Step("write-github", key, address, attribute, syncvalues.form(attribute, pair.remote.values[attribute]), one.github, None, one.base, one.merged_text, one.clashes) for attribute, one in found.items() if one.outcome in TO_GITHUB),
        *(Step("write-local", key, address, attribute, syncvalues.form(attribute, pair.values[attribute]), one.local, None, one.base, one.merged_text, one.clashes) for attribute, one in found.items() if one.outcome in TO_LOCAL),
    )


def merge_steps(world: World, reading: Reading, found: Sets) -> tuple[tuple[Step, ...], list[dict]]:
    """Rules 661, 663 and 668: the steps of every pair of PAIRED, pair by pair in the order of the local keys, with
    the open items their merges leave: a conflict, and a merged text that waits for the user."""
    steps: list[Step] = []
    items: list[dict] = []
    for pair in pairs_of(world, reading, sorted(found.paired, key=order)):
        of_pair = merged(world, pair)
        steps += steps_of(pair, of_pair)
        items += [item(one.outcome, pair.local.key, pair.remote.address, attribute) for attribute, one in of_pair.items() if one.outcome in OPEN]
    return tuple(steps), items


def archived_from(config: Config, pair: Cached, path: str) -> str | None:
    """The path that the pairs cache keeps for a file as the one it had outside the archive, once the file of the
    pair is at the path given: none for a file that is out of the archive; for one in it the path the pair held
    already, and else the path the pair was under, where that is outside the archive, since the user moved the
    file from there."""
    if not syncconfig.in_archive(config, Path(path)):
        return None
    return pair.archived_from or (None if syncconfig.in_archive(config, Path(pair.local)) else pair.local)


def path_had(world: World, reading: Reading, key: str) -> str | None:
    """The path that a file in the archive had before it was moved there, as the pairs cache holds it; for a file
    that the plan finds renamed into the archive, the path the pairs cache holds its pair under. None where the
    pairs cache holds none."""
    known = reading.known.get(key)
    if known is not None:
        return archived_from(world.config, known, key)
    old = next((old for old, new in reading.renamed.items() if new == key), None)
    return None if old is None else archived_from(world.config, next(pair for pair in world.cached if pair.local == old), key)


def membership(world: World, reading: Reading, found: Sets) -> dict[str, Merged]:
    """Rules 765 to 770: the merge of the sync attribute `projects` of each pair of a project sync that syncs it,
    by local issue, in the order of the local keys: whether the local issue is in the project against whether its
    twin is an item of the GitHub Project, each compared with its own half of the sync base. What one side changed
    is written to the other (rule 765). A pair whose sync base says nothing of it, since the sync config merges it
    for the first time, with one issue in and the other out, is put in on the side that is out (rule 770). A merge
    that writes nothing can still move the sync base: where both are in and the sync base does not say so, and for
    a pair of the pairs cache that is in no sync set because both of its issues left the project, so that an issue
    put back later is put back on the other side too. A product sync merges no `projects` (rule 768), and neither
    does a project sync that leaves it out of what it syncs (rule 769). A pair whose step failed for good is left
    out until the sync run tries it again. The pairs cache keeps this sync base under the two projects of the sync
    config (`projects_key`), apart from that of every other project sync of the local issue store."""
    config = world.config
    if config.root != "project" or "projects" not in config.fields:
        return {}
    merges: dict[str, Merged] = {}
    slot = projects_key(config)
    for pair in pairs_of(world, reading, sorted(found.paired, key=order)):
        key = pair.local.key
        if (key, "projects") in world.failed:
            continue
        here = inside(config, pair.local)
        one = syncvalues.merge("projects", here, member(config, pair.remote), pair.base.get(slot), None, confirm=False, merger=world.merger)
        if one.outcome == "conflict":
            one = Merged("push", True, None, Base(True, True)) if here else Merged("pull", None, True, Base(True, True))
        merges[key] = one
    out = Base(False, False)
    there = {local.key: local for local in world.locals}
    held = {pair.local: pair for pair in world.cached}
    kept = {key: pair.base for key, pair in reading.known.items()} | {new: held[old].base for old, new in reading.renamed.items()}
    for key in sorted(kept, key=order):
        local, base = there[key], kept[key].get(slot)
        if key in found.paired or local.values is None or local.twin is None or base in (None, out) or (key, "twin") in world.failed or (key, "projects") in world.failed:
            continue
        if not inside(config, local) and not member(config, world.remotes.get(local.twin)):
            merges[key] = Merged("both", None, None, out)
    return merges


def membership_steps(world: World, reading: Reading, found: Sets) -> tuple[tuple[Step, ...], list[dict]]:
    """Rules 765 to 770: the steps that keep an issue in or out of the project of a project sync on both sides,
    pair by pair in the order of the local keys, with the open items they leave, which are none: `put-in` and
    `take-out` for the twin, in the GitHub Project, and for an issue in CoDuck, on the board of the project; and
    `move` for a file, into the archive under its own name (rule 766), or back to the path it had, and where the
    pairs cache holds none, to the path the sync config creates files at, which the sync run fills in. A product
    sync has none, since it writes no `projects` (rule 768)."""
    config = world.config
    twins = {local.key: local.twin for local in world.locals}
    steps: list[Step] = []
    for key, one in membership(world, reading, found).items():
        address = place(world, str(twins[key]))
        if one.outcome in TO_GITHUB:
            steps.append(Step("put-in" if one.github else "take-out", key, address, "projects", not one.github, bool(one.github), config.github_project, one.base))
        if one.outcome in TO_LOCAL and config.store == "files":
            to = (path_had(world, reading, key) or config.create_path) if one.local else str(Path(str(config.archive)) / Path(key).name)
            steps.append(Step("move", key, address, "projects", not one.local, bool(one.local), to, one.base))
        elif one.outcome in TO_LOCAL:
            steps.append(Step("put-in" if one.local else "take-out", key, address, "projects", not one.local, bool(one.local), config.project, one.base))
    return tuple(steps), []


def comment_number(address: object) -> int | None:
    """The number of the comment that an address names, which is what pairs a message with its comment: the digits
    at the end of the address of its page. A transfer of its issue keeps the number of a comment and changes the
    rest of that address. None for no address and for a text that names no comment."""
    found = COMMENT_NUMBER.search(address) if isinstance(address, str) else None
    return None if found is None else int(found[1])


def comment_sets(thread: Thread | None, comments: Sequence[Comment] | None) -> CommentSets:
    """Rules 792, 793 and 797: the three sets of the mirrored thread of an issue, None where it has none, and the
    comments of its twin, None where the look did not read them. A message that holds the address of a comment is
    paired, whatever issue that comment is on, and counts as posted; every other message is to post, in the order
    of the thread; and every comment that no message holds the address of is to bring in, in the order GitHub gives
    them. The address a message holds is the truth: nothing else says which comment a message is. It names its
    comment by the number of the comment, so a comment of a twin that was transferred is still the comment of its
    message."""
    messages = () if thread is None else thread.messages
    held = {comment_number(message.comment) for message in messages}
    return CommentSets(
        tuple(message for message in messages if message.comment is not None),
        tuple(message for message in messages if message.comment is None),
        tuple(comment for comment in comments or () if comment.id not in held),
    )


def edited_comments(paired: Sequence[Message], comments: Sequence[Comment] | None, since: str | None) -> tuple[tuple[Message, Comment], ...]:
    """Rule 795: the paired messages that take the text of their comment, each with its comment: the comment is
    among those read, was made or edited at or after `since`, the update time of the twin at which its comments were
    last read, None where they never were, and holds another text than the message has now. A comment that is not
    among them, as one that was deleted or one on another issue, leaves its message as it is."""
    by_number: dict[int | None, Comment] = {comment.id: comment for comment in comments or ()}
    found = ((message, by_number.get(comment_number(message.comment))) for message in paired)
    newer = None if since is None else common.seconds(since)
    return tuple((message, comment) for message, comment in found if comment is not None and comment.body != message.body and (newer is None or common.seconds(comment.updated) >= newer))


def comment_steps(world: World, reading: Reading, found: Sets) -> tuple[tuple[Step, ...], list[dict]]:
    """Rules 792 to 800: the steps of the comments, for the mirrored thread of each pair that a sync run merges,
    pair by pair in the order of the local keys: `post` for each message that holds no address, in the order of the
    thread; `receive` for each comment of the twin that no message holds the address of, which starts the mirrored
    thread where the issue has none; and `edit-message` for each message whose comment holds another text since the
    comments of the twin were last read, as after an edit on GitHub. A step holds no text: the sync run takes the
    text of a message from the thread and that of a comment from the comments it read. Comments are synced for
    CoDuck alone, and only where the sync config syncs them (rule 800). While the World holds a failure of the
    comments of a local issue, as a post that GitHub refused, nothing of its thread is posted (rule 796); the open
    item of that failure is among the failures of the World. And the thread of a pair whose local issue or twin the
    World holds back gets no step at all (rule 794): an open post of it may have made a comment that no message
    holds the address of yet, which must not be brought in as a message of its own."""
    if world.config.store != "coduck" or "comments" not in world.config.fields:
        return (), []
    steps: list[Step] = []
    for pair in pairs_of(world, reading, sorted(found.paired, key=order)):
        key, twin, address = pair.local.key, str(pair.local.twin), pair.remote.address
        if key in world.held or twin in world.held or address in world.held:
            continue
        read = world.comments.get(twin)
        of_thread = comment_sets(world.threads.get(key), read)
        if (key, "comments") not in world.failed:
            steps += [Step("post", key, address, "comments", message.id, None, None, None) for message in of_thread.to_post]
        steps += [Step("receive", key, address, "comments", comment.address, None, None, None) for comment in of_thread.to_bring_in]
        steps += [Step("edit-message", key, address, "comments", message.id, comment.address, None, None) for message, comment in edited_comments(of_thread.paired, read, world.comments_since.get(twin))]
    return tuple(steps), []


def failures(world: World) -> list[dict]:
    """The open items of the failures that stay, which the World holds by local issue and sync attribute. A twin
    that cannot be read is held under the attribute `twin`, with its twin as the field names it: one that was
    deleted is a twin that is gone, and any other, as one the login of gh may not read, a failure. A failure of a
    sync attribute names the twin at the address it has now."""
    twins = {local.key: local.twin for local in world.locals}
    found: list[dict] = []
    for (key, attribute), answer in world.failed.items():
        if key in twins:
            twin = twins[key]
            if attribute == "twin":
                found.append(item("gone" if answer == "gone" else "failure", key, twin))
            else:
                found.append(item("failure", key, None if twin is None else place(world, twin), attribute))
    return found


def no_issue_files(world: World, reading: Reading) -> tuple[tuple[dict, ...], list[dict]]:
    """The local issues that are no issue files, each with its path, what is wrong with it and its twin, where its
    twin field can be read or the pairs cache holds its pair, and the open item of each that has a twin. For files
    they are the files of the store that are no issue files; for CoDuck the issues that CoDuck cannot read and that
    have a twin."""
    kept = {pair.local: pair.twin for pair in reading.broken}
    files = [{"path": local.key, "problem": local.problem, "github": local.twin or kept.get(local.key)} for local in sorted(world.locals, key=lambda local: order(local.key)) if local.values is None]
    named = tuple(file for file in files if world.config.store == "files" or file["github"] is not None)
    return named, [item("not-issue-file", file["path"], file["github"]) for file in named if file["github"] is not None]


def plan(world: World) -> Plan:
    """Rules 655 to 669: the plan of a sync run, a function of the World alone: the reading of the pairs, the sets,
    every step a sync run would take, in the order it takes them (rule 668), the open items it would leave, in the
    order of their local issues and sync attributes, how many creates on GitHub it leaves for a later sync run, and
    the files that are no issue files. It reads nothing and writes nothing."""
    reading = read_world(world)
    found = sets(world, reading)
    creates, left = create_steps(world, found)
    writes, of_writes = merge_steps(world, reading, found)
    members, of_members = membership_steps(world, reading, found)
    comments, of_comments = comment_steps(world, reading, found)
    files, of_files = no_issue_files(world, reading)
    twice = [item("named-twice", key, twin) for twin, keys in reading.named_twice.items() for key in keys]
    places = {attribute: at for at, attribute in enumerate((None, *ATTRIBUTES))}
    open_items = sorted([*twice, *of_files, *failures(world), *of_writes, *of_members, *of_comments], key=lambda one: (order(one["local"] or ""), places.get(one["attribute"], len(places)), one["kind"]))
    return Plan(world, reading, found, (*cache_steps(world, reading), *creates, *writes, *members, *comments), tuple(open_items), left, files)


def merges(world: World, local: str) -> dict[str, Merged]:
    """The merge of each sync attribute of the pair of a local issue, as `pair_steps` makes its steps from them, by
    sync attribute: with the sync bases that move without a write, the conflicts and the texts that wait, which are
    no steps; none where a sync run merges no such pair."""
    found = pairs_of(world, read_world(world), [local])
    return merged(world, found[0]) if found else {}


def pair_steps(world: World, local: str) -> tuple[Step, ...]:
    """The steps of one pair merged anew, as after its twin was read again before a write: those the plan of this
    World holds for the pair of the local issue, whatever the sets say."""
    found = pairs_of(world, read_world(world), [local])
    return steps_of(found[0], merged(world, found[0])) if found else ()


# What finishing an open step of the sync log does, and the documents of a plan and of the report of a sync run.

# The format of every document the GitHub sync prints with -j.
DOCUMENT = 1
# The steps of a plan that write to GitHub or to the local issue store. The others change the pairs cache alone, and
# a plan that holds none of these needs no agreement.
WRITES = frozenset({"create-github", "create-local", "follow", "write-github", "write-local", "put-in", "take-out", "move", "post", "receive", "edit-message"})
# What the last entry of a step says once the step is over.
ENDED = ("done", "failed")


def recovery(entries: Sequence[dict], twin_now: str | None, item_now: bool | None, now: float, doubt: float) -> str:
    """Rules 739 to 743: what the next sync run of a sync config does with a step that an earlier one left open, by
    the table of the design: the entries of the step in the order they were written, the twin field of its local
    issue as it reads now, and the time now with the seconds a new issue may be missing from a list of GitHub, which
    the caller gives at each call, since this module reads no constant of the sync run.

    A twin to create, `create-github`: `commit` where the twin field names the twin that the step's second entry
    holds, since the field was written and the pair was not committed; `adopt` where the field is empty and the
    second entry holds the twin, whose field is then written; and where the step has no second entry the create is
    in doubt, `await` until its first entry is `doubt` seconds old, and then `create`, which looks the issue up
    among those the login created since and creates it only where there is none. A field that names another issue
    than the step made was written by someone else, and the step is `done`: the plan finds that pair.

    A local issue to create, `create-local`, for which `twin_now` is the local issue whose twin field names the
    issue on GitHub now, None for none: `commit` where there is one, and else `create`.

    A sync attribute to write, `write-github` and `write-local`: `remerge`, since both sides are read and merged
    again, and the sync base moves where both hold the value.

    A step of the project of a project sync, `put-in`, `take-out` and `move` (rule 776), for which `item_now` says
    whether the issue is in the project now on the side the step writes, the twin as an item of the GitHub Project,
    the local issue on the board, or the file out of the archive: `done` where that is as the first entry of the
    step says it is to be, and else `redo`, which takes the step.

    A message to post, `post`, rule 794: `adopt` where the step holds the address of the comment that GitHub made,
    which is then written into the message; and else the post is in doubt, `create`, which looks the comment up
    among those the login wrote on the twin since the step began and posts the message only where none has its
    text. A comment to bring in and an edit to follow, `receive` and `edit-message`: `redo`, since each is made
    again from the comments of the twin, read again, and writes nothing where it was made.

    Any other step is `done` here."""
    first, last = entries[0], entries[-1]
    if last["result"] in ENDED:
        return "done"
    if first["step"] == "create-github":
        made = last["github"]
        if twin_now is not None:
            return "commit" if twin_now == made else "done"
        if made is not None:
            return "adopt"
        return "await" if now - common.seconds(first["at"]) < doubt else "create"
    if first["step"] == "create-local":
        return "create" if twin_now is None else "commit"
    if first["step"] in MEMBERSHIP:
        return "done" if item_now is not None and item_now == bool(first["after"]) else "redo"
    if first["step"] == "post":
        return "create" if last["after"] is None else "adopt"
    if first["step"] in ("receive", "edit-message"):
        return "redo"
    return "remerge" if first["step"] in ("write-github", "write-local") else "done"


def shown(attribute: str | None, value: object) -> object:
    """A value before or after a step as a document holds it: that of a sync attribute as syncvalues.described gives
    it, a text as the number of its lines and its digest and a set as a sorted list; any other as it is."""
    return value if attribute is None else syncvalues.described(attribute, value)


def status_name(names: Mapping[str, Mapping[str, str]], github: str, value: object) -> object:
    """Rule 820: the state of an issue on GitHub as a document gives it, which every command that prints one with
    -j calls. The sync knows an issue status by its id, which says nothing to a reader: the id is the name that the
    list of the repository of the issue gives it, as the lines of the commands print it. `names` holds, for each
    repository, the name of each of its issue statuses by its id. A word of `syncvalues.PLAIN`, an id that the list
    does not hold and a value that is no text stay as they are."""
    return names.get(repository(github), {}).get(value, value) if isinstance(value, str) else value


def named(entry: Mapping[str, object], names: Mapping[str, Mapping[str, str]]) -> dict:
    """Rule 820: a write to GitHub as a document holds it, a step of a plan, a write of a report or an entry of the
    sync log, with an issue status by its name: where the sync attribute is `state`, the id in `from` and in `to`
    is the name of that issue status (`status_name`)."""
    if entry.get("attribute") != "state" or entry.get("github") is None:
        return dict(entry)
    return {**entry, **{side: status_name(names, str(entry["github"]), entry[side]) for side in ("from", "to") if side in entry}}


def in_names(document: Mapping, names: Mapping[str, Mapping[str, str]]) -> dict:
    """Rule 820: a document of a plan or of the report of a sync run with each issue status by its name (`named`):
    in the steps of a plan that write to GitHub, and in what a report pushed. A local write holds local states,
    which stay. An entry of the sync log is given so by `syncrun.entry_shown`."""
    found = dict(document)
    if "steps" in found:
        found["steps"] = [named(one, names) if one["step"] == "write-github" else one for one in found["steps"]]
    if "pushed" in found:
        found["pushed"] = [named(one, names) for one in found["pushed"]]
    return found


def plan_json(plan: Plan, links: Mapping[str, object]) -> dict:
    """Rule 734: the document of coduck gh sync plan -j: the sync config, its five sets, each a list of issues, a
    local issue by its key and an issue on GitHub by its address; every step of the plan in its order, with where a
    create creates; the links to look at the issues a sync run would create, with how many issues the local link
    shows that it would not create; the files that are no issue files; and how many creates on GitHub the plan
    leaves for a later sync run. Rule 823: it holds the open items that a sync run would leave as well, each as
    the report of a sync run gives one, with since null, since a plan keeps nothing: a conflict and a text that
    waits are no steps, and a plan of the steps alone would say of them that a sync run writes nothing."""
    found = plan.sets
    return {
        "format": DOCUMENT,
        "config": plan.world.name,
        "sets": {
            "gh": [{"github": address} for address in sorted(found.gh, key=order)],
            "local": [{"local": key} for key in sorted(found.local, key=order)],
            "paired": [{"local": key, "github": found.paired[key]} for key in sorted(found.paired, key=order)],
            "missing_remote": [{"local": key} for key in found.missing_remote],
            "missing_local": [{"github": address} for address in found.missing_local],
        },
        "steps": [{"step": step.step, "local": step.local, "github": step.github, "attribute": step.attribute, "from": shown(step.attribute, step.before), "to": shown(step.attribute, step.after), "where": step.where} for step in plan.steps],
        "links": {"local": links.get("local"), "github": links.get("github"), "shown_too_many": links.get("shown_too_many", 0)},
        "not_issue_files": [dict(file) for file in plan.not_issue_files],
        "open_items": [dict(item) for item in plan.open_items],
        "creates_left": plan.creates_left,
    }


def steps_logged(entries: Sequence[dict]) -> list[list[dict]]:
    """The entries of the sync log given, step by step in the order the steps began, each step as its entries in
    the order they were written."""
    steps: dict[int, list[dict]] = {}
    for entry in entries:
        steps.setdefault(entry["step_id"], []).append(entry)
    return list(steps.values())


def report_json(name: str, run: int, status: int, entries: Sequence[dict], plan: Plan, folder: str) -> dict:
    """Rules 734, 751 and 799: the report of a sync run, the document of coduck gh sync run -j where the sync run
    wrote, made from the entries of the sync log that the sync run wrote: what became of each step is read from its
    last entry, a value is as the log keeps it, a text as the number of its lines and its digest, and a step that
    failed or stayed open is a failure, and that of a post names its message (rule 833). A step that an earlier
    sync run began holds here only the entries that this
    one finished it with: it is reported where they say done, as a twin that was created or a message that was
    posted, and is a failure where they leave it open; where they say that it never happened, it is none, since the
    plan takes up anew what is left of it. A step that put an issue into the project of a project sync or took it
    out is among what was written, with the sync attribute projects: to GitHub where its entry holds the login it
    was made under, as every write to GitHub does, and else locally, a file that was moved by its new path. A
    message posted and a comment brought in are each named with the local issue, its twin, the address of the
    comment and the id of the message. Rule 832: so is an edit of a comment that was taken into its message, in
    `edited`, a list of its own: `edits` holds the pairs found alone. Rule 638: a value that stays local, which the
    sync log names in an entry `stays-local`, is in the report of the sync run that wrote the entry, whatever its
    sync attribute. The plan gives what the log does not hold: the files that are no issue files, the open items
    the sync run left, and how many creates it leaves for a later one."""
    done: dict[str, list[dict]] = {}
    failed: list[dict] = []
    for step in steps_logged(entries):
        last = step[-1]
        if last["result"] == "done":
            done.setdefault(last["step"], []).append(last)
        elif step[0]["result"] == "begun" or last["result"] != "failed":
            failed.append({"local": last["local"], "github": last["github"], "attribute": last["attribute"], "step": last["step"], "answer": last["answer"]} | ({"message": last["before"]} if last["step"] == "post" else {}))

    def listed(word: str, **fields: str) -> list[dict]:
        return [{field: entry[column] for field, column in fields.items()} for entry in done.get(word, ())]

    pair = {"local": "local", "github": "github"}
    written = pair | {"attribute": "attribute", "from": "before", "to": "after"}
    members = sorted((entry for word in MEMBERSHIP for entry in done.get(word, ())), key=lambda entry: entry["step_id"])
    put = {to_github: [{field: entry[column] for field, column in written.items()} for entry in members if (entry["login"] is not None) == to_github] for to_github in (True, False)}
    return {
        "format": DOCUMENT,
        "config": name,
        "run": run,
        "status": status,
        "pushed": [*listed("write-github", **written), *put[True]],
        "pulled": [*listed("write-local", **written), *put[False]],
        "created": {"local": listed("create-local", **pair, where="where"), "github": listed("create-github", **pair, where="where")},
        "posted": listed("post", **pair, comment="after", message="before"),
        "received": listed("receive", **pair, comment="before", message="after"),
        "edited": listed("edit-message", **pair, comment="after", message="before"),
        "conflicts": listed("conflict", **pair, attribute="attribute"),
        "stays_local": listed("stays-local", **pair, attribute="attribute", value="before"),
        "left": listed("left", **pair),
        "edits": listed("found", **pair),
        "moved": listed("follow", local="local", **{"from": "before", "to": "after"}),
        "renamed": listed("renamed", **{"from": "before", "to": "after"}, github="github"),
        "dropped": listed("drop", **pair, why="after"),
        "skipped": listed("skip", local="local", why="after"),
        "not_issue_files": [dict(file) for file in plan.not_issue_files],
        "open_items": [dict(item) for item in plan.open_items],
        "failures": failed,
        "creates_left": plan.creates_left,
        "folder": folder,
    }


def left_over(report: Mapping[str, object]) -> bool:
    """Rule 730: whether a report says that something is left after its sync run: an open item, a step that failed
    or stayed open, an issue that was skipped, or creates for a later sync run."""
    return bool(report["open_items"] or report["failures"] or report["skipped"] or report["creates_left"])


def value_words(attribute: str | None, value: object, names: Mapping[str, str]) -> str:
    """A value of a document in words: a text by the number of its lines, a set by its values, a title in quotes,
    and an issue status by its name where `names` holds its id."""
    if isinstance(value, Mapping) and "lines" in value:
        return f"{value['lines']} line{'' if value['lines'] == 1 else 's'}"
    if isinstance(value, bool):
        return "in" if value else "out"
    if isinstance(value, Mapping) and "side" in value:
        return str(value["side"])
    if isinstance(value, list):
        return ", ".join(str(one) for one in value) or "none"
    if value is None:
        return "none"
    return f'"{value}"' if attribute == "title" else names.get(str(value), str(value))


def change_words(entry: Mapping[str, object], names: Mapping[str, str]) -> str:
    """The sync attribute of a step with its value before and after, in words. Rule 821: a step that writes
    nothing, as a conflict and the mark of a text that was merged by lines, holds no value before or after, and
    names its sync attribute alone."""
    attribute = entry["attribute"]
    if entry["from"] is None and entry["to"] is None:
        return str(attribute)
    return f"{attribute}: {value_words(str(attribute), entry['from'], names)} to {value_words(str(attribute), entry['to'], names)}"


def counted(count: int, one: str, many: str | None = None) -> str:
    return f"{count} {one if count == 1 else many or one + 's'}"


# The words of each step of a plan, before its local issue, its twin and what it changes.
STEP_WORDS = {
    "drop": "drop the pair",
    "renamed": "take the new path",
    "found": "take the pair",
    "follow": "follow the twin",
    "create-github": "create on GitHub",
    "create-local": "create locally",
    "write-github": "write to GitHub",
    "write-local": "write locally",
    "put-in": "put into",
    "take-out": "take out of",
    "move": "move to",
    "post": "post to GitHub",
    "receive": "bring in",
    "edit-message": "take the edit",
}


def step_words(step: Mapping[str, object], names: Mapping[str, str]) -> str:
    """One step of the document of a plan as a line of text."""
    word, local, github = str(step["step"]), step["local"], step["github"]
    said = [STEP_WORDS.get(word, word), *(str(one) for one in (local, github) if one is not None)]
    if word in ("create-github", "create-local"):
        said.append(f"in {step['where']}")
    elif word in ("write-github", "write-local"):
        said.append(change_words(step, names))
    elif word == "follow":
        said = [STEP_WORDS[word], str(local), f"from {step['from']} to {step['to']}"]
    elif word == "renamed":
        said = [STEP_WORDS[word], f"from {step['from']} to {step['to']}", str(github)]
    elif word == "drop":
        said.append(f"({step['to']})")
    elif word in MEMBERSHIP:
        said = [f"{STEP_WORDS[word]} {step['where']}", *said[1:]]
    elif word == "post":
        said.append(f"message {step['from']}")
    elif word == "receive":
        said.append(str(step["from"]))
    elif word == "edit-message":
        said.append(f"message {step['from']} as {step['to']}")
    return "  ".join(said)


def plan_lines(document: Mapping, names: Mapping[str, str]) -> list[str]:
    """Rule 733: the document of a plan as the lines coduck gh sync plan prints: the sets by their sizes, every step,
    where a sync run would create, how many messages it would post and how many comments it would bring in, the
    links to look at the issues it would create first, the files that are no issue files, and the open items a sync
    run would leave, each in the line that the report of a sync run prints for it (rule 823)."""
    sets, steps = document["sets"], document["steps"]
    return [
        f"sync config {document['config']}: {counted(len(sets['gh']), 'issue')} on GitHub and {counted(len(sets['local']), 'local issue')} in its sync sets, {counted(len(sets['paired']), 'pair')}",
        *(f"  {step_words(step, names)}" for step in steps),
        *summary_lines(document),
    ]


def summary_lines(document: Mapping) -> list[str]:
    """Rule 733: the lines the plan of a sync run ends with: how many issues a sync run would create on each side,
    how many messages it would post and how many comments it would bring in, the links to look at the issues it
    would create first, the files that are no issue files, the open items a sync run would leave, each in the line
    that the report of a sync run prints for it (rule 823), and the creates that are left for a later sync run."""
    steps, links = document["steps"], document["links"]
    twins = [step for step in steps if step["step"] == "create-github"]
    arriving = [step for step in steps if step["step"] == "create-local"]
    posts, comments = ([step for step in steps if step["step"] == word] for word in ("post", "receive"))
    lines = []
    if not any(step["step"] in WRITES for step in steps):
        lines.append("A sync run would write nothing to either side.")
    else:
        lines.append(f"A sync run would create {counted(len(twins), 'issue')} on GitHub and {counted(len(arriving), 'issue')} locally.")
    if posts or comments:
        lines.append(f"It would post {counted(len(posts), 'message')} to GitHub and bring in {counted(len(comments), 'comment')}.")
    if links["local"] or links["github"]:
        lines.append("To look at them first:")
        if links["local"]:
            lines.append(f"  on this machine  {links['local']}")
            if links["shown_too_many"]:
                lines.append(f"                   (also shows {counted(links['shown_too_many'], 'issue')} that a sync run would not create)")
        if links["github"]:
            lines.append(f"  on GitHub        {links['github']}")
    lines += [f"not an issue file: {file['path']}: {file['problem']}" for file in document["not_issue_files"]]
    if document["open_items"]:
        lines.append(f"A sync run would leave {counted(len(document['open_items']), 'open item')}:")
        lines += [f"  {status_line(MARKS.get(item['kind'], '?'), item['local'], item['github'], item['attribute'])}" for item in document["open_items"]]
    if document["creates_left"]:
        lines.append(f"{counted(document['creates_left'], 'create')} on GitHub {'is' if document['creates_left'] == 1 else 'are'} left for a later sync run.")
    return lines


# The last line of the report of a sync run that ends with 1, rule 824.
UNFINISHED = "A step that an earlier sync run left open could not be finished: this sync run ends with 1."


def message_words(named: Mapping) -> str:
    """Rule 833: the message that a failure of a post or the open item of one names, as a line holds it after the
    sync attribute; nothing for one that names none."""
    return f"  message {named['message']}" if named.get("message") else ""


def report_lines(report: Mapping, names: Mapping[str, str]) -> list[str]:
    """Rules 751, 756, 799 and 832: the report of a sync run as the lines coduck gh sync run prints: what it wrote
    to each side, what it created, the messages it posted, the comments it brought in and the edits of comments it
    took into their messages, the conflicts that arose, what stays local, the changes of the pairs cache, what it
    skipped, what failed, the open items it left under their count, and the folder of open items, which the sync
    run wrote, in a line of its own as status prints it: also where no open item is left, since the folder alone
    holds the mark and the texts of a text that merged by lines and was written."""

    def pair(entry: Mapping) -> str:
        return "  ".join(str(one) for one in (entry.get("local"), entry.get("github")) if one is not None)

    lines = [f"sync run {report['run']} of {report['config']}"]
    lines += [f"  created on GitHub  {pair(one)}  in {one['where']}" for one in report["created"]["github"]]
    lines += [f"  created locally    {pair(one)}  in {one['where']}" for one in report["created"]["local"]]
    lines += [f"  pushed             {pair(one)}  {change_words(one, names)}" for one in report["pushed"]]
    lines += [f"  pulled             {pair(one)}  {change_words(one, names)}" for one in report["pulled"]]
    lines += [f"  posted             {pair(one)}  message {one['message']} as {one['comment']}" for one in report["posted"]]
    lines += [f"  received           {pair(one)}  {one['comment']} as message {one['message']}" for one in report["received"]]
    lines += [f"  edit taken         {pair(one)}  {one['comment']} into message {one['message']}" for one in report["edited"]]
    lines += [f"  conflict           {pair(one)}  {one['attribute']}" for one in report["conflicts"]]
    lines += [f"  stays local        {pair(one)}  {one['attribute']}: {value_words(one['attribute'], one['value'], names)}" for one in report["stays_local"]]
    lines += [f"  pair found         {pair(one)}" for one in report["edits"]]
    lines += [f"  twin moved         {one['local']}  from {one['from']} to {one['to']}" for one in report["moved"]]
    lines += [f"  renamed            from {one['from']} to {one['to']}  {one['github']}" for one in report["renamed"]]
    lines += [f"  pair dropped       {pair(one)}  ({one['why']})" for one in report["dropped"]]
    lines += [f"  left its sync sets {pair(one)}" for one in report["left"]]
    lines += [f"  skipped            {one['local']}: {one['why']}" for one in report["skipped"]]
    lines += [f"  failed             {one['step']}  {pair(one)}{'' if one['attribute'] is None else '  ' + str(one['attribute'])}{message_words(one)}: {one['answer'] or 'the step stayed open'}" for one in report["failures"]]
    lines += [f"not an issue file: {file['path']}: {file['problem']}" for file in report["not_issue_files"]]
    if len(lines) == 1:
        lines.append("  nothing to write")
    if report["open_items"]:
        lines.append(f"{counted(len(report['open_items']), 'open item')}:")
        lines += [f"  {status_line(MARKS.get(item['kind'], '?'), item['local'], item['github'], item['attribute'])}" for item in report["open_items"]]
    lines.append(f"folder: {report['folder']}")
    if report["creates_left"]:
        lines.append(f"{counted(report['creates_left'], 'create')} on GitHub {'is' if report['creates_left'] == 1 else 'are'} left for a later sync run.")
    lines.append(UNFINISHED if report["status"] == 1 else "Something is left: this sync run ends with 3." if report["status"] else "Nothing is left.")
    return lines


# The open items: the lines of the file STATUS, the texts of a pair whose text is open, and the document of status.

# The mark of each kind of open item, as the file STATUS of the folder of open items holds it.
MARKS = {"conflict": "C", "waits": "W", "failure": "F", "gone": "G", "not-issue-file": "H", "named-twice": "T"}
# The mark of what a sync run did, by the step of the sync log that says so: a text that merged by lines and was
# written, to both sides or to one, a sync attribute written to GitHub, one written locally, and an issue created.
DID = {"merged": "M", "write-github": ">", "write-local": "<", "create-github": "+", "create-local": "+"}
MARK_ORDER = (*MARKS.values(), "M", ">", "<", "+")
# What an open item holds, in the order the document of status gives it.
ITEM = ("kind", "local", "github", "attribute", "since")


def status_line(mark: str, local: str | None, github: str | None, attribute: str | None) -> str:
    """Rule 756: one line of the file STATUS: the mark, the local issue, its twin and the sync attribute, each
    after a blank, with a hyphen where there is none."""
    return " ".join((mark, local or "-", github or "-", attribute or "-"))


def did_mark(entry: Mapping) -> str | None:
    """Rules 756 and 765: the mark of what a step of the sync log did, None for a step that has none: that of `DID`,
    and for a step of the project of a project sync that of a write of `projects`, to GitHub where its entry holds
    the login it was made under and else locally, as the report lists such a step (`report_json`)."""
    if entry["step"] in MEMBERSHIP:
        return ">" if entry["login"] is not None else "<"
    return DID.get(entry["step"])


def status_lines(items: Sequence[Mapping], entries: Sequence[Mapping]) -> list[str]:
    """Rule 756: the lines of the file STATUS after a sync run: one for each open item it left, with the mark of its
    kind, and one for each thing it did, read from the entries of the sync log that it wrote, a step by its last
    entry and only where that says done: M for a text that merged by lines and was written, to both sides or to the
    one that held another text, which has no line of its writes, > for a sync attribute written to GitHub, < for one
    written locally, a step of the project of a project sync among them (`did_mark`), and + for an issue created.
    The lines stand pair by pair in the order of the local issues, and those of one pair by sync attribute and then
    by mark."""
    last = {entry["step_id"]: entry for entry in entries}
    did = [(mark, entry["local"], entry["github"], entry["attribute"]) for entry in last.values() if entry["result"] == "done" and (mark := did_mark(entry)) is not None]
    merged = {(local, attribute) for mark, local, _, attribute in did if mark == "M"}
    found = {(MARKS[item["kind"]], item["local"], item["github"], item["attribute"]) for item in items}
    found |= {one for one in did if one[0] == "M" or (one[1], one[3]) not in merged}
    places = {attribute: at for at, attribute in enumerate((None, *ATTRIBUTES))}
    return [status_line(*one) for one in sorted(found, key=lambda one: (order(one[1] or ""), places.get(one[3], len(places)), MARK_ORDER.index(one[0]), one[2] or ""))]


def text_sides(local: object, github: object, base: Base | None, merger: Merger) -> tuple[dict[str, str], bool]:
    """Rules 756 and 758: the four texts of a pair whose text is open, each in its form, and whether the two sides
    clash: the local text, the text on GitHub, the text of the sync base, and the merge by lines of the two over
    that base, with git's markers around each clash. A pair that has no sync base has an empty one, over which two
    texts that differ clash as a whole."""
    ours, theirs = syncvalues.text_form(local), syncvalues.text_form(github)
    was = "" if base is None else syncvalues.text_form(base.local)
    lines, clashes = merger(was, ours, theirs)
    return {"local": ours, "github": theirs, "base": was, "merged": syncvalues.text_form(lines)}, clashes > 0


def status_json(name: str, folder: str | None, items: Sequence[Mapping]) -> dict:
    """Rule 757: the document of coduck gh sync status -j: the sync config, its folder of open items, None where no
    sync run wrote one, and the open items that its last sync run left, each with its kind, its local issue, its
    twin, its sync attribute and since when it waits. Rule 833: the open item of a post that GitHub refused also
    holds the id of its message, where the item given holds one."""
    return {"format": DOCUMENT, "config": name, "folder": folder, "open_items": [{key: item[key] for key in ITEM} | ({"message": item["message"]} if item.get("message") else {}) for item in items]}
