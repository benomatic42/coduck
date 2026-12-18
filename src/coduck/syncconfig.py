"""The sync configs of the GitHub sync, rules 620 to 627. A sync config is a TOML file of format 1, registered under a
name, that says which local issues are synced with which issues on GitHub, and how: it is rooted in a product or in a
project, names its local issue store, a state repository of CoDuck or a folder of files, and holds the sync
attributes it syncs, its attribute value mappings and its filters. Here are the parse of its text, the checks that
need neither side, written by hand to agree with the schema `stored/syncconfig/1/syncconfig.schema.json`, the config
as a sync run reads it (`Config`), its digest, the check that two configs of one store map no value differently, the
key of a local issue store, and the paths of a config for files. `BUILT` is the set of sync attributes this version
syncs, and a config that names another is refused. The module is pure, rule 582: it runs no git and reads no file,
no clock and no setting, so the home folder that a path is expanded against is passed in, and of CoDuck's modules it
imports common, without its names that run git or read outside, model and tasks alone."""

from __future__ import annotations

import datetime
from collections.abc import Mapping
from dataclasses import dataclass

from coduck import common

FORMAT = 1
ATTRIBUTES = ("title", "text", "state", "labels", "assignees", "milestone", "projects", "comments")
# The sync attributes a sync config can hold an attribute value mapping of.
MAPPED = ("state", "labels", "assignees", "milestone")
BUILT: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Row:
    """One row of an attribute value mapping: the local values and the values on GitHub that mean the same. The first
    value of each side is the one a sync run writes."""

    local: tuple[str, ...]
    github: tuple[str, ...]


@dataclass(frozen=True)
class Choice:
    """The values a filter names for a set of an issue, as its labels: the issue must hold every one of them, `all`
    in the sync config, where `every` holds, and else at least one, `any`."""

    every: bool
    values: tuple[str, ...]


@dataclass(frozen=True)
class Filter:
    """One filter of a sync config, that of both sides, the local one or the one of GitHub. A field that is None
    filters nothing; `state`, `milestone` and `author` each hold the values of which an issue must hold one."""

    state: tuple[str, ...] | None = None
    milestone: tuple[str, ...] | None = None
    labels: Choice | None = None
    assignees: Choice | None = None
    projects: Choice | None = None
    author: tuple[str, ...] | None = None


@dataclass(frozen=True)
class Config:
    """A sync config as a sync run reads it. `data` is the TOML as read. `root` is product or project, and `store` is
    coduck or files. For CoDuck it names `product` or `project`, and in `create_product` the product a new local
    issue gets; for files `glob`, `create_path` and `archive`, each with its `~` expanded. On GitHub it names `repo`
    or `github_project`, and in `create_repo` the repository a new twin is made in, which is `repo` where the config
    names no other. `fields` holds the sync attributes that are synced, `rows` the rows of each attribute value
    mapping by its sync attribute, and `both`, `local` and `github` the three filters. `text_merge` is auto or
    confirm."""

    data: dict
    root: str
    store: str
    product: str | None
    project: str | None
    create_product: str | None
    glob: str | None
    create_path: str | None
    archive: str | None
    repo: str | None
    github_project: str | None
    create_repo: str
    username: str | None
    poll_interval: int
    fields: frozenset[str]
    rows: Mapping[str, tuple[Row, ...]]
    both: Filter
    local: Filter
    github: Filter
    since: datetime.date | None
    text_merge: str


class Invalid(common.Refused):
    """A sync config that is refused, in words that name its key, as product.github.repo, or the line of an error in
    its TOML."""
