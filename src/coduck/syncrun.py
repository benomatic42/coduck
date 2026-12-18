"""A sync run of the GitHub sync, rules 715 to 800: the lock that one sync run holds at a time, finishing the steps
that an earlier sync run of the sync config left open, the look at both sides, with what a look of a product sync
asks GitHub for (rules 850 to 852), the plan, the agreement of the user,
the rounds, the execution of each step with its entries in the sync log, and the report. It also holds the
registration of a sync config with its checks against both sides, the loop of coduck gh sync watch, and the
recording of what the user chose for an open item or asked to try again. Its constants are read from the module at
each use."""

from __future__ import annotations

import io
import json
import os
import sqlite3
import sys
import time
import urllib.parse
from collections.abc import Callable, Generator, Iterable, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TextIO, cast

from coduck import (
    actions,
    common,
    gh,
    issues,
    links,
    state,
    syncconfig,
    syncdb,
    syncgithub,
    syncplan,
    syncstores,
    syncvalues,
)
from coduck import watch as watching
from coduck.syncconfig import Config, Row
from coduck.syncdb import Db
from coduck.syncgithub import WHOLE, GitHub, Passing, Read, Refusal, Selection, paced
from coduck.syncplan import (
    Cached,
    Local,
    Message,
    Plan,
    Remote,
    Sets,
    Step,
    Thread,
    World,
)
from coduck.syncstores import CoduckStore, Skipped, Store
from coduck.syncvalues import Base, Merged, Status, Taken, ValueMap

# Rounds of a plan and its execution that one sync run makes at most.
MAX_ROUNDS = 3
# The issues a machine creates on GitHub in an hour at most, which stays under GitHub's limit on creating content.
CREATES_PER_HOUR = 400
# Seconds between a write to GitHub and the next request.
WRITE_PAUSE = 1.0
# Seconds the first entry of a create that was cut off must be old before the issue it may have made is looked up.
DOUBT_SECONDS = 15
# Seconds before the newest change that a look read at which the next look starts.
MARGIN_SECONDS = 60
# The values at most of the one field of a sync config's filters that a look asks for with a list each.
SPLIT = 10
# Where CoDuck's page is served, for the link to the local issues that a plan prints.
ORIGIN = "http://localhost:8090"


@dataclass(frozen=True)
class Asked:
    """How a sync run asks for the agreement to its plan: terminal, where it asks the user; yes, where the user
    agreed beforehand; none, where its input is no terminal; or watch."""

    how: str


def registered(db: syncdb.Db, name: str) -> dict:
    """The row of the sync config NAME as the database holds it, read without its file; refused for a name that is
    not registered."""
    row = next((row for row in db.configs() if row["name"] == name), None)
    if row is None:
        raise common.Refused(syncdb.unknown(name))
    return row


def active(name: str) -> tuple[dict, Config]:
    """Rule 724: the sync config NAME for a command that plans or makes a sync run, its row of the database and the
    config its file gives; refused for a name that is not registered and for a sync config that is retired, which
    is told before its file is read, since a file that is gone is nothing to mend for a sync config that is
    retired."""
    db = syncdb.Db()
    if registered(db, name)["retired"] is not None:
        raise common.Refused(f"the sync config {name} is retired, and no sync run is made for it any more; coduck gh sync list lists the sync configs")
    return db.config(name)


def retirable(db: syncdb.Db, name: str) -> None:
    """Rule 825: what retires the sync config NAME, coduck gh sync retire and coduck gh sync new -r alike, is
    refused while NAME has an open step that a sync run can finish, in words that name the first such step. Only a
    sync run of its own sync config finishes an open step, and a retired sync config gets none, so the step would
    hold its issue back from every other sync config for good. A sync config whose file is gone or no longer as it
    was registered gets no sync run either: nothing can finish its step, and retiring it is the way on, so it is
    retired over the step, which then holds its issue back. What retires makes the check in the transaction that
    retires, so that no sync run begins a step between the two."""
    steps = db.open_steps(name)
    if not steps:
        return
    try:
        db.config(name)
    except common.Refused:
        return
    last = steps[0][-1]
    raise common.Refused(
        f"the sync config {name} has an open step, step {last['step_id']}, {last['step']} of {last['local'] or last['github']}{'' if len(steps) == 1 else f', the first of {len(steps)}'}, and is not retired while it has one: "
        f"a sync run finishes it, and the open step of a retired sync config would hold its issue back from every other sync config for good; run coduck gh sync run {name} first"
    )


def local_side(config: Config, repository: str | None) -> str:
    """The local side of a sync config in a line: the product or the project with the state repository it belongs
    to, or the pattern of its files."""
    if config.store == "files":
        return f"files {config.glob}"
    return f"{config.root} {config.product if config.root == 'product' else config.project} in {repository}"


def github_side(config: Config) -> str:
    """The side of GitHub of a sync config: the repository of a product sync, the GitHub Project of a project sync."""
    return str(config.repo if config.root == "product" else config.github_project)


def state_repository(config: Config, making: str | None = None) -> str | None:
    """Rules 718 to 720: the state repository a sync config belongs to, the current one for CoDuck and none for
    files, once its local side is there. For files, the folder that the pattern starts from exists, and nothing of
    a state repository is read, its settings among it. For CoDuck, the two screen names differ, as for every command
    that reads them, and the product it names and the one a new local issue gets are products of the current state
    repository, or the project it names is a project there whose file can be read, each read after the recovery of
    its log of actions, which every command that reads it runs first. Rule 806: a project that the caller is about
    to make, `making`, is taken as there."""
    if config.store == "files":
        root = syncconfig.glob_root(str(config.glob))
        if not root.is_dir():
            raise common.Refused(f"the folder that the pattern {config.glob} starts from, {root}, does not exist; the GitHub sync makes no such folder")
        return None
    common.screen_names()
    repository = common.current()
    actions.started()
    things = issues.catalog(state.read(), stamps=False).things
    for product in dict.fromkeys(name for name in (config.product, config.create_product) if name is not None):
        if product not in things["product"]:
            raise common.Refused(f"there is no product {product} in the state repository {repository}; the GitHub sync makes no product, and coduck product list lists them")
    if config.root == "project" and config.project != making:
        if config.project not in things["project"]:
            raise common.Refused(f"there is no project {config.project} in the state repository {repository}; the GitHub sync makes no project, and coduck project list lists them")
        with_product(config, things["project"][str(config.project)])
    return repository


def with_product(config: Config, project: issues.Thing) -> Config:
    """A project sync for CoDuck as a sync run reads it: with the product of its project as the product that a new
    local issue gets, since the sync config names none. Refused where the file of the project cannot be read, so
    that its board is not known."""
    if not project.usable:
        raise common.Refused(f"the project {project.name} cannot be read, so the GitHub sync does not know its board; coduck state problems says what is wrong with its file")
    return replace(config, create_product=project.value("product"))


def named_projects(config: Config) -> list[str]:
    """The GitHub Projects whose items a look of the sync config reads: the one a project sync is rooted in, and
    those its GitHub filter names, each once."""
    rooted = [] if config.github_project is None else [config.github_project]
    return list(dict.fromkeys([*rooted, *(config.github.projects.values if config.github.projects is not None else ())]))


def answered[T](what: str, call: Callable[[], T], then: str = "") -> T:
    """What GitHub answered a request of the registration; where it refused the request or could not be reached,
    the registration is refused with what was asked and what came back."""
    try:
        return call()
    except syncgithub.Refusal as refusal:
        raise common.Refused(f"gh cannot read {what}: GitHub answered {refusal.status}, {refusal.answer}{then}") from None
    except syncgithub.Passing as passing:
        raise common.Refused(f"gh cannot read {what} now: {passing.answer}") from None


def writable(github: syncgithub.GitHub, login: str, repo: str) -> syncgithub.Repository:
    """Rule 718: the repository as the login of gh reads it, refused where gh cannot read it, where it has no issues
    and where that login may neither push to it nor triage its issues."""
    found = answered(f"the repository {repo} as {login}", lambda: github.repository(repo), "; the GitHub sync makes no repository")
    if not found.has_issues:
        raise common.Refused(f"the repository {repo} has no issues: they are turned off in its settings on GitHub")
    if not found.push and not found.triage:
        raise common.Refused(f"{login}, the login of gh, may not write issues in the repository {repo}: the GitHub sync needs the right to push there or to triage its issues")
    return found


# Rule 777: what a login of gh without the scope project is told, by coduck gh sync new and by coduck gh sync setup.
NO_SCOPE = "{login}, the login of gh, lacks the scope project, which a project sync needs to read and write the GitHub Project {project}; gh auth refresh -s project gives it"


def reviewer_of(config: Config) -> str | None:
    """Rule 780: the reviewer's name, which stands for a login in a sync config for CoDuck; None for files, which
    have no such name, and where the settings name no reviewer."""
    return common.screen_names().web if config.store == "coduck" else None


def stands_for(config: Config, reviewer: str | None, login: str) -> tuple[str, str] | None:
    """Rule 780: the reviewer's name with the login it stands for under a sync config, the one username names, or
    the login gh runs as where it names none; None where there is no such name, as for files."""
    return None if reviewer is None else (reviewer, config.username or login)


def assignees_map(config: Config, reviewer: str | None, login: str) -> syncvalues.ValueMap:
    """Rule 780: the attribute value mapping of assignees of a sync config: its rows, and for CoDuck the reviewer's
    name standing for a login."""
    return syncvalues.value_map("assignees", config.rows.get("assignees", ()), me=stands_for(config, reviewer, login))


def reviewer_clash(new: Config, other: Config, reviewer: str | None, login: str) -> str | None:
    """Rules 626 and 780: the words of what two sync configs of one state repository that both sync assignees map
    differently because the reviewer's name stands for another login in each, None where they map alike: the
    reviewer's name, by the login it is written as on GitHub, and then the login of each, by the name it is written
    as locally. `login` is the login gh runs as, for which the name stands where a sync config leaves username
    out."""
    if reviewer is None or not all("assignees" in config.fields for config in (new, other)):
        return None
    ours, theirs = assignees_map(new, reviewer, login), assignees_map(other, reviewer, login)
    logins = [syncconfig.shown(found) if found is not None else "no value" for found in (ours.github_of(reviewer), theirs.github_of(reviewer))]
    if logins[0] != logins[1]:
        return f"assignees: the reviewer's name {syncconfig.shown(reviewer)} stands for the login {logins[0]} on GitHub, and for {logins[1]} in the other sync config"
    for name in sorted({config.username or login for config in (new, other)}):
        names = [syncconfig.shown(found) if found is not None else "no value" for found in (ours.local_of(name), theirs.local_of(name))]
        if names[0] != names[1]:
            return f"assignees: the login {syncconfig.shown(name)} on GitHub maps to {names[0]} locally, and to {names[1]} in the other sync config"
    return None


def alike(others: Mapping[str, Config], differs: Callable[[Config], str | None]) -> None:
    """Rule 626: refuses a sync config where it maps a value differently than one of the other sync configs of its
    local issue store, by the words `differs` gives for the first of them that it does."""
    for name, other in others.items():
        found = differs(other)
        if found is not None:
            raise common.Refused(f"the sync config {name} is of the same local issue store and maps a value differently: {found}; two sync configs of one local issue store map every value alike")


def bound(config: Config, repo: str, statuses: tuple[syncvalues.Status, ...] | None) -> dict[str, str]:
    """Rule 721: the id of every issue status that a row of the sync config or the built-in table names and the
    repository holds, by its name, so that a rename on GitHub breaks no row. A row that names an issue status the
    repository lacks is refused; a repository without issue statuses binds none and refuses none."""
    if statuses is None:
        return {}
    ids = {status.name: status.id for status in statuses}
    named = [value for row in config.rows.get("state", ()) for value in row.github]
    lacking = [value for value in named if value not in ids]
    if lacking:
        raise common.Refused(f"sync.value_mappings.state names the issue status {lacking[0]}, which the repository {repo} lacks; its issue statuses are {', '.join(ids)}")
    return {value: ids[value] for value in (*named, *(value for row in syncvalues.BUILT_IN for value in row.github)) if value in ids}


# The plain words that a GitHub filter on a state names where the repository has no issue statuses, each with the
# words of syncvalues.PLAIN it stands for.
PLAINLY = {"open": (syncvalues.OPEN,), "closed": (syncvalues.COMPLETED, syncvalues.NOT_PLANNED, syncvalues.DUPLICATE)}


def filter_states(config: Config, repo: str, statuses: tuple[syncvalues.Status, ...] | None) -> None:
    """Rule 829: the check of the states that the GitHub filter of a sync config names, at its registration. Where
    the repository has issue statuses, each value is the name of one of them, any that the repository has, as
    one that its owner made: a name that it lacks would pass no issue, and is refused with the issue statuses the
    repository has, as a row that names such a name is. Where the repository has none, the values are the plain
    words of `PLAINLY`, open and closed, and the name of an issue status of the built-in table, which stands for
    open or closed as it does in a row; any other value is refused."""
    named, key = config.github.state or (), f"{config.root}.github.filters.state"
    if statuses is None:
        unknown = [value for value in named if value not in PLAINLY and value not in syncvalues.STATUSES]
        if unknown:
            raise common.Refused(f"{key} names {unknown[0]}, and the repository {repo} has no issue statuses: there the values are {' and '.join(PLAINLY)}, and the name of an issue status of the built-in table stands for one of them as in a row")
        return
    names = [status.name for status in statuses]
    lacking = [value for value in named if value not in names]
    if lacking:
        raise common.Refused(f"{key} names the issue status {lacking[0]}, which the repository {repo} lacks; its issue statuses are {', '.join(names)}")


@dataclass(frozen=True)
class Registration:
    """A sync config that passed every check of its registration but the agreement to a public repository: the name
    and the bytes it is registered with, the sync config they give, the state repository it belongs to, None for
    files, the key of its local issue store, the sync config it replaces, the issue statuses of its repository with
    the ids of those it knows by name, and whether the repository in which it creates twins is public."""

    name: str
    raw: bytes
    config: Config
    repository: str | None
    store_key: str
    replaces: str | None
    repo: str
    statuses: tuple[syncvalues.Status, ...] | None
    ids: Mapping[str, str]
    public: bool


def registration(name: str, raw: bytes, replaces: str | None, making: str | None = None) -> Registration:
    """Rules 715 to 721, section 5.12 of the design: the checks of a sync config that is to be registered under
    NAME from the bytes of its file, in the place of the sync config that replaces names. It writes nothing
    anywhere. The checks that ask GitHub nothing come first: the name, the file as syncconfig reads it, no sync
    config of the name, the sync config it replaces, the local side, and no other sync config of the same local
    issue store that maps a value differently. Then gh reads the repository and the one twins are created in, each
    with a login that may write issues there, and the issue statuses that the GitHub filter and the rows name, which
    for a project sync are those of the repository it creates twins in. The login gh runs as is read first of
    these, since the reviewer's name stands for it where a sync config for CoDuck names no other: no other sync
    config of the same state repository that syncs assignees names another login for that name. Rule 777: for a
    project sync the login of gh has the scope project, where the answers of GitHub name its scopes, gh reads the
    GitHub Project, and GitHub says that the login may change it. Rule 775: gh reads each GitHub Project that the
    GitHub filter names. `making` names a local project that is not there yet and that the caller makes before it
    registers the sync config, as coduck gh sync setup does, rule 806: the check that the project of a project sync
    is there takes that project as there (`state_repository`)."""
    if common.REPOSITORY_NAME.fullmatch(name) is None:
        raise common.Refused(f"{name} is no name of a sync config: a to z, digits and single hyphens, at most 40 characters")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise common.Refused("the sync config is no text in UTF-8") from None
    config = syncconfig.checked(syncconfig.parsed(text), Path.home())
    db = syncdb.Db()
    rows = {row["name"]: row for row in db.configs()}
    if name in rows:
        raise common.Refused(
            f"there was a sync config {name}, which is retired, and its name stays taken; register this one under another name"
            if rows[name]["retired"] is not None
            else f"there is a sync config {name} already, and a sync config never changes; register this one under another name, with -r {name} where it takes its place"
        )
    if replaces is not None and replaces not in rows:
        raise common.Refused(syncdb.unknown(replaces))
    if replaces is not None and rows[replaces]["retired"] is not None:
        raise common.Refused(f"the sync config {replaces} is retired already, so no sync config takes its place")
    if replaces is not None:
        retirable(db, replaces)
    repo = config.repo or config.create_repo
    repository = state_repository(config, making)
    key = syncconfig.store_key(config, repository)
    others = {other["name"]: db.config(other["name"])[1] for other in rows.values() if other["retired"] is None and other["store_key"] == key and other["name"] != replaces}
    alike(others, lambda other: syncconfig.clash(config, other))
    github = syncgithub.GitHub()
    login = answered("the login of gh", github.login)
    reviewer = reviewer_of(config)
    alike(others, lambda other: reviewer_clash(config, other, reviewer, login))
    scopes = github.scopes()
    if config.github_project is not None and scopes is not None and "project" not in scopes:
        raise common.Refused(NO_SCOPE.format(login=login, project=config.github_project))
    for spec in named_projects(config):
        found = answered(f"the GitHub Project {spec}", lambda spec=spec: github.project(spec), "; the GitHub sync makes no GitHub Project")
        if spec == config.github_project and not found[2]:
            raise common.Refused(f"{login}, the login of gh, may not change the GitHub Project {spec}: a project sync puts twins into it and takes them out")
    read = writable(github, login, repo)
    creates = read if config.create_repo == repo else writable(github, login, config.create_repo)
    statuses = answered(f"the issue statuses of the repository {repo}", lambda: github.statuses(repo))
    filter_states(config, repo, statuses)
    return Registration(name, raw, config, repository, key, replaces, repo, statuses, bound(config, repo, statuses), not creates.private)


def register(name: str, file: Path, replaces: str | None, public: bool, out: TextIO) -> int:
    """Rules 715 to 717: registers the sync config in FILE under NAME once every check of its registration holds
    and, where the repository in which it creates twins is public, that was agreed to. It writes nothing to either
    side. Only then the database changes, in one transaction: the issue statuses of the repository are kept, the
    sync config is registered with the ids of the issue statuses it knows by name, and the one it replaces is
    retired and hands over the time up to which it read the repository. After the line of the registration it
    prints the plan of a first sync run. Where that plan cannot be made, as where gh does not reach GitHub at that
    moment, it says so in a line and ends with 0 all the same, since the sync config is registered."""
    try:
        raw = file.read_bytes()
    except OSError as error:
        raise common.Refused(f"the sync config cannot be read from {file}: {error.strerror or error}") from None
    found = registration(name, raw, replaces)
    if found.public and not public:
        raise common.Refused(f"the repository {found.config.create_repo}, in which the sync config creates twins, is public, so anyone can read everything that is synced there; agree to that with -y")
    kept(found, out)
    try:
        plan, links = plan_of(name)
    except common.Refused as refused:
        print(f"the plan of a first sync run cannot be made now: {refused}; coduck gh sync plan {name} prints it", file=out)
        return 0
    for line in syncplan.plan_lines(syncplan.plan_json(plan, links), status_names()):
        print(line, file=out)
    return 0


def kept(found: Registration, out: TextIO) -> None:
    """Rules 715 and 716: registers a sync config that passed the checks of its registration, in one transaction
    of the database: the issue statuses of the repository are kept, the sync config is registered with the ids of
    the issue statuses it knows by name, and the one it replaces is retired and hands over the time up to which it
    read the repository. It writes nothing to either side. Rule 825: that the one it replaces has no open step is
    checked again in that transaction (`retirable`)."""
    name, replaces = found.name, found.replaces
    db = syncdb.Db()
    with db.transaction():
        if replaces is not None:
            retirable(db, replaces)
        db.keep_statuses(found.repo, found.statuses)
        db.register(name, found.raw, found.config, found.store_key, found.repository, replaces, found.ids)
        if replaces is not None:
            db.retire(replaces)
            # Rule 851: a time belongs to what its lists were asked with, so each is handed over under that.
            for read in db.connection.execute("SELECT source, since, etag FROM reads WHERE config = ?", (replaces,)).fetchall():
                if read["source"] == found.repo or read["source"].startswith(f"{found.repo} "):
                    db.keep_read(name, read["source"], read["since"], read["etag"])
    print(f"registered sync config {name}: {local_side(found.config, found.repository)} with {github_side(found.config)}", file=out)
    if replaces is not None:
        print(f"retired sync config {replaces}, from whose last read of GitHub {name} goes on", file=out)


def last_run(db: syncdb.Db, name: str) -> dict | None:
    """Rules 722 and 723: the last sync run of a sync config that ended, as the time it ended and the exit status
    it ended with, or None where it made none."""
    found = db.connection.execute("SELECT ended, status FROM runs WHERE config = ? AND ended IS NOT NULL ORDER BY run DESC LIMIT 1", (name,)).fetchone()
    return None if found is None else {"at": found["ended"], "status": found["status"]}


def remote_of(found: Mapping[str, Any]) -> Remote:
    """An issue on GitHub as the database kept it."""
    return Remote(found["address"], found["values"], found["node_id"], found["author"], found["updated"], found["projects"])


def last_read(db: syncdb.Db) -> dict[str, Remote]:
    """Every issue on GitHub as the database holds it since a sync run last read it, by its address."""
    found = {}
    for row in db.connection.execute("SELECT address FROM github_issues ORDER BY address").fetchall():
        held = db.remote(row["address"])
        if held is not None:
            found[held["address"]] = remote_of(held)
    return found


def maps_of(config: Config, statuses: Sequence[Status] | None, ids: Mapping[str, str] | None, me: tuple[str, str] | None) -> dict[str, ValueMap]:
    """The attribute value mappings of a sync config for the issues of one repository, by sync attribute, of those
    it syncs: with the issue statuses of that repository, the ids its status names were bound to, and for CoDuck the
    reviewer's name with the login it stands for."""
    return {attribute: syncvalues.value_map(attribute, config.rows.get(attribute, ()), statuses=statuses, registered=ids, me=me) for attribute in syncconfig.MAPPED if attribute in config.fields}


def as_github_holds(config: Config, statuses: Sequence[Status] | None, ids: Mapping[str, str] | None) -> Config:
    """Rule 667: the sync config with the state of its GitHub filter in the values an issue read on GitHub holds,
    since a plan knows no issue status by its name: the id each name was bound to, and for a name that is bound to
    none the id it has in the list, since a sync config is bound to the names of its rows of states and of the
    built-in table alone, and a filter can name any issue status of the repository; in a repository without issue
    statuses, the words of syncvalues.PLAIN that the names stand for. A name that the repository lacks passes no
    issue. Rule 829: in a repository without issue statuses the plain words open and closed are values too, closed
    for an issue that is closed with whatever reason (`PLAINLY`)."""
    named = config.github.state
    if named is None:
        return config
    if statuses is None:
        return replace(config, github=replace(config.github, state=tuple(dict.fromkeys(word for name in named for word in PLAINLY.get(name) or syncvalues.plain_of((name,))))))
    held = {status.id for status in statuses}
    bound = {status.name: status.id for status in statuses} | dict(ids or {})
    return replace(config, github=replace(config.github, state=tuple(dict.fromkeys(bound[name] for name in named if bound.get(name) in held))))


def sets_as_last_read(db: syncdb.Db, row: Mapping[str, object], config: Config, locals_: Sequence[Local], kept: Mapping[str, Remote], lists: Mapping[str, tuple[Status, ...] | None], me: tuple[str, str] | None) -> Sets:
    """Rule 722: the five sets of a sync config, worked out with no request: of its local issues as they are, the
    pairs of the pairs cache, and GitHub as the database holds it since a sync run last read it, which is every
    issue it holds of the repository or the GitHub Project of the sync config and every twin that a local issue
    names."""
    name, key = str(row["name"]), str(row["store_key"])
    twins = {local.twin for local in locals_ if local.twin is not None}
    remotes = {address: remote for address, remote in kept.items() if address in twins or (config.github_project in remote.projects if config.root == "project" else syncplan.repository(address) == config.repo)}
    maps = {repo: maps_of(config, lists.get(repo), db.bound(name, repo), me) for repo in sorted({config.create_repo, *map(syncplan.repository, remotes)})}
    named = config.repo or config.create_repo
    world = World(as_github_holds(config, lists.get(named), db.bound(name, named)), name, key, tuple(locals_), remotes, tuple(db.pairs(key)), maps, {}, {}, frozenset(), time.time(), 0, syncstores.merge_texts)
    return syncplan.sets(world, syncplan.read_world(world))


def holding(issue: str) -> dict[str, list[str]]:
    """Rule 722: for each sync config that has ISSUE in one of its sets, by its name, the names of those sets in
    lower case, in the order gh, local, paired, missing_remote and missing_local, worked out with no request. ISSUE
    is an issue on GitHub where it is written as OWNER/NAME#N, and else a local issue, which each sync config reads
    in the words of its own local issue store: a path for files, and for CoDuck the name, the id or the words of an
    issue of the current state repository. An ISSUE that is none of them is refused.

    A sync config that is retired, and one whose file cannot be read as it was registered, has no sets, since no
    sync run is made for it. A sync config for CoDuck is worked out where it belongs to the current state
    repository, the one a command reads, after the screen names were read and the log of actions recovered, as for
    every command that reads it; so nothing of a state repository is read where no such sync config is registered,
    as on a machine that syncs files alone. The reviewer's name stands for the login that the sync config names as
    username; the login gh runs as, for which it stands where username is left out, is known to a request alone."""
    db = syncdb.Db()
    rows = [row for row in db.configs() if row["retired"] is None]
    address = issue if issues.TWIN.fullmatch(issue) else None
    path = os.path.abspath(issue)
    file = path if address is None and os.path.isfile(path) else None
    current = None
    if any(row["store"] == "coduck" for row in rows):
        try:
            current = common.current()
        except common.Refused:
            current = None
    ours = [row["name"] for row in rows if row["store"] == "coduck" and row["repository"] == current]
    name, reviewer = None, None
    if ours:
        reviewer = common.screen_names().web
        actions.started()
        if address is None:
            try:
                name = issues.lookup(issues.catalog(state.read(), stamps=False), "issue", issue)
            except common.NotFound:
                name = None
    if address is None and file is None and name is None:
        if ours:
            raise common.Refused(f"{issue} names no issue: it is no file, no issue on GitHub as OWNER/NAME#N, and no issue of the state repository {current} by its name, its id or its words")
        raise common.Refused(f"{issue} names no issue that a sync config could hold: it is no file and no issue on GitHub as OWNER/NAME#N, and no sync config is for the issues of the current state repository of CoDuck")
    kept, lists = last_read(db), db.status_lists()
    read: dict[str, list[Local]] = {}
    found: dict[str, list[str]] = {}
    for row in rows:
        of_coduck = row["store"] == "coduck"
        asked = address or (name if of_coduck else file)
        if asked is None or (of_coduck and row["name"] not in ours):
            continue
        try:
            config = db.config(row["name"])[1]
        except common.Refused:
            continue
        # A store of files reads a file by the state words of its sync config, so only the issues of CoDuck are shared.
        reading = row["store_key"] if of_coduck else row["name"]
        if reading not in read:
            read[reading] = syncstores.store_of(config, row["repository"]).read()
        me = (reviewer, config.username) if of_coduck and reviewer is not None and config.username is not None else None
        sets = sets_as_last_read(db, row, config, read[reading], kept, lists, me)
        members = {"gh": sets.gh, "local": sets.local, "paired": sets.paired, "missing_remote": sets.missing_remote, "missing_local": sets.missing_local}
        names = [word for word, held in members.items() if asked in held]
        if names:
            found[row["name"]] = names
    return found


# The sync run and its plan.

# What a sync run asks before it writes, and the answers that agree.
QUESTION = "Write this? [y/N] "
AGREES = ("y", "yes")
# Rule 842: what a sync run says on standard error where it was interrupted at its question.
INTERRUPTED = "coduck gh sync run was interrupted at its question, so nothing of its plan was written"
# How many times one sync run sends a request that fails in a way that goes away, before it leaves its step open.
TRIES = 3
# The steps of a plan that bring the pairs cache in line with the twin fields, those that create an issue, and
# those of one pair, which a sync run takes pair by pair.
CACHE = ("drop", "renamed", "found")
CREATES = ("create-github", "create-local")
OF_A_PAIR = ("follow", "write-github", "write-local")
# The steps of the comments of a mirrored thread.
COMMENTS = ("post", "receive", "edit-message")
# The steps of a sync config whose issues its own looks hold back while they are open: a create may have made a twin
# and a post a comment that nothing on the local side names yet.
HOLDING = (*CREATES, "post")
# The steps of the sync log that say a pair was merged by a sync config, and the two that say it left every sync set
# of the sync config and came into one.
MERGED = ("create-github", "create-local", "write-github", "write-local", "follow", "conflict", "waits", "merged", *syncplan.MEMBERSHIP)
LEFT, BACK = "left", "back"
# The step of the sync log that names a local value which GitHub cannot take, and which stays local.
STAYS = "stays-local"
# The outcomes of a merge that write to a side; of every other, a sync base that moves does so without a write.
WRITTEN = frozenset({*syncplan.TO_GITHUB, *syncplan.TO_LOCAL})
# The word of syncvalues.PLAIN that an issue status stands for by its category; any other category is open.
CLOSED = {"completed": syncvalues.COMPLETED, "not_planned": syncvalues.NOT_PLANNED, "duplicate": syncvalues.DUPLICATE}
# The categories of an issue status whose issues are open on GitHub, as far as a look tells GitHub so (rule 850):
# of an issue status of any other category that is none of CLOSED, a look does not say whether its issues are open.
OPEN = ("backlog", "planned", "started")
CUT_OFF = "the sync run that began this step got no answer or was cut off"
# What the last entry of a post says where GitHub answered it with another text than the message has.
OTHER_TEXT = "GitHub keeps another text of this comment than was sent; the message takes it as an edit once the comments of the twin are read"


class Interrupted(Exception):
    """Rule 842: the user interrupted a sync run while it waited at its question."""


class Unreachable(common.Refused):
    """A sync run or a plan that is refused because gh cannot read what it must read of GitHub."""


class Away(Unreachable):
    """A sync run or a plan that is refused because a request it must make failed in a way that goes away, as where
    gh did not reach GitHub."""


def stamp(when: float) -> str:
    """A time as GitHub writes one."""
    return datetime.fromtimestamp(int(when), UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def attempt[T](call: Callable[[], T]) -> T:
    """Rule 747: what the call answers, the call made again where it fails in a way that goes away, `TRIES` times at
    most, with the pause of a write between two."""
    for left in range(TRIES - 1, -1, -1):
        try:
            return call()
        except Passing:
            if not left:
                raise
            time.sleep(WRITE_PAUSE)
    raise AssertionError("a sync run tries a request once at least")


def printed(document: Mapping[str, object]) -> str:
    """The one JSON document a command prints with -j in the place of its text."""
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def kept_form(attribute: str | None, value: object) -> object:
    """A value as the sync log keeps it, in which a value kept there is compared with one read now."""
    return json.loads(syncdb.logged(attribute, value))


def holds(step: str, attribute: str, sent: object, held: object) -> bool:
    """Rules 742 and 812: whether a side holds the value that an open write of an earlier sync run sent, which the
    sync log keeps. What GitHub holds of labels and assignees is compared with it as an answer of GitHub is, by
    `syncvalues.as_sent`, so that a label which GitHub attached in its own spelling is the label that was sent;
    every other value is compared in the form the log keeps."""
    if step == "write-github" and attribute in syncvalues.SETS:
        return syncvalues.as_sent(attribute, sent, held)
    return kept_form(attribute, syncvalues.form(attribute, held)) == sent


@dataclass
class Sides:
    """What a command of one sync config works with: the sync config under its name, with its row as registered,
    the database, GitHub, the local issue store, the login gh runs as and the reviewer's name, which stands for a
    login where the store is CoDuck's; the local assignees and milestones that the last look found a sync run may
    send, None before a look; and what GitHub was asked about them in the sync run that goes."""

    name: str
    row: Mapping[str, Any]
    config: Config
    db: Db
    github: GitHub
    store: Store
    login: str = ""
    found: dict[str, dict[str, ValueMap]] = field(default_factory=dict)
    reviewer: str | None = None
    sent: Mapping[str, frozenset[str]] | None = None
    checks: Checks = field(default_factory=lambda: Checks())
    # The node id of each GitHub Project that the command asked for, by the way the sync config names it.
    projects: dict[str, str] = field(default_factory=dict)

    def statuses(self, repo: str) -> tuple[Status, ...] | None:
        """Rule 679: the issue statuses of a repository as GitHub holds them for this command: those the database
        kept, and for a repository it meets first the list read now."""
        if repo not in self.github.lists:
            attempt(lambda: self.github.statuses(repo))
        return self.github.lists[repo]

    def maps(self, repo: str) -> dict[str, ValueMap]:
        """The attribute value mappings of the sync config for the issues of one repository, by sync attribute. Rule
        679: a row of states stays bound to the ids that its status names had when the sync config first met the
        repository, and until a sync run has bound them it maps by the list as it is. Rule 780: the reviewer's name
        stands for a login. Rule 781: a local assignee that GitHub cannot assign in the repository has no counterpart
        there. Rule 782: which local milestones the repository lacks is asked here as well, and a milestone keeps its
        counterpart."""
        if repo not in self.found:
            found = maps_of(self.config, self.statuses(repo), self.db.bound(self.name, repo), stands_for(self.config, self.reviewer, self.login))
            self.found[repo] = self.checks.fitted(self.github, repo, found, may_send(self.config, self.store.read()) if self.sent is None else self.sent)
        return self.found[repo]

    def anew(self) -> None:
        """Rules 781 and 782: a sync run asks GitHub anew what it can take, so nothing that an earlier sync run of
        the command asked, or made of the answers, is kept."""
        self.found.clear()
        self.sent, self.checks = None, Checks()

    def kept_statuses(self) -> None:
        """Rule 679: keeps the list of the issue statuses of each repository that was read anew, and binds the
        status names of a repository that the sync config met first to their ids."""
        with self.db.transaction():
            for repo, found in self.github.listed().items():
                self.db.keep_statuses(repo, found)
            for repo in self.found:
                statuses = self.github.lists.get(repo)
                if statuses is not None and self.db.bound(self.name, repo) is None:
                    self.db.bind(self.name, repo, bindings(self.config, statuses))


def bindings(config: Config, statuses: Sequence[Status]) -> dict[str, str]:
    """Rule 679: the id of each issue status of a repository that a row of states of the sync config or the built-in
    table names, by its name."""
    named = {name for row in (*config.rows.get("state", ()), *syncvalues.BUILT_IN) for name in row.github}
    return {status.name: status.id for status in statuses if status.name in named}


def at_home(name: str) -> tuple[dict, Config]:
    """Rule 731: the sync config NAME as a sync run or a plan may take it: registered and not retired; for CoDuck,
    of the state repository that is current, checked before anything else, with the product or the project it names
    still there, read after the recovery of the log of actions and with two screen names that differ, as every
    command that reads them; and for files, with the folder that its pattern starts from. A project sync for CoDuck
    is given with the product of its project as the product that a new local issue gets."""
    row, config = active(name)
    if config.store == "files":
        root = syncconfig.glob_root(str(config.glob))
        if not root.is_dir():
            raise common.Refused(f"the folder {root}, which the pattern of the sync config {name} starts from, is not there")
        return row, config
    if common.current() != row["repository"]:
        raise common.Refused(f"the sync config {name} belongs to the state repository {row['repository']}, and the current one is {common.current()}; coduck state switch {row['repository']} makes it the current one")
    common.screen_names()
    actions.started()
    kind, thing = ("product", config.product) if config.root == "product" else ("project", config.project)
    things = issues.catalog(state.read(), stamps=False).things[kind]
    if thing not in things:
        raise common.Refused(f"the {kind} {thing}, which the sync config {name} names, is not there any more")
    return row, config if kind == "product" else with_product(config, things[str(thing)])


def reached(config: Config, github: GitHub, projects: dict[str, str]) -> str:
    """Rule 731: the login gh runs as, once gh reached GitHub and what the sync config names there: its repository,
    or its GitHub Project, whose node id it keeps in `projects`."""
    try:
        login = attempt(github.login)
        if config.repo is not None:
            attempt(lambda: github.repository(str(config.repo)))
        else:
            projects[str(config.github_project)] = attempt(lambda: github.project(str(config.github_project)))[0]
    except Passing as passing:
        raise Away(f"gh cannot reach GitHub: {passing.answer}") from None
    except Refusal as refusal:
        raise Unreachable(f"gh cannot reach {config.repo or config.github_project} on GitHub, which answered {refusal.status}: {refusal.answer}") from None
    return login


def sides_of(name: str, row: dict, config: Config, given: Db | None = None) -> Sides:
    """Both sides of a sync config, reached: GitHub through gh, one request at a time with the pause of a write
    after each write (rule 694), seeded with the issue statuses the database holds, which is the one given or else
    one opened here."""
    db = Db() if given is None else given
    github = GitHub(paced(gh.api, lambda: WRITE_PAUSE))
    for repo, found in db.status_lists().items():
        github.known(repo, found)
    sides = Sides(name, row, config, db, github, syncstores.store_of(config, row["repository"]))
    sides.login, sides.reviewer = reached(config, github, sides.projects), reviewer_of(config)
    return sides


@dataclass
class Look:
    """What one look at both sides read: the World a plan is made from; the tag of the last answer for each issue on
    GitHub that was read by its number; the issues read anew, each with the tag of its answer, None for one a list
    held; the time up to which each source was read, with the tag of that answer; the failures that stay no more,
    since a side changed or the user asked to try again; the issues on GitHub that are no longer where the database
    holds them; and what the user asked to try again, by local issue and sync attribute."""

    world: World
    tags: dict[str, str | None]
    read: dict[str, tuple[Remote, str | None]]
    since: dict[str, tuple[str, str | None]]
    mended: list[tuple[str, str | None]]
    forgotten: list[str]
    retried: list[tuple[str, str | None]] = field(default_factory=list)


def kept_issues(db: Db, repo: str) -> dict[str, tuple[Remote, str | None]]:
    """Every issue of a repository as the database holds it since it was last read, with the tag of that read."""
    found = {}
    for row in db.connection.execute("SELECT address FROM github_issues WHERE repo = ? ORDER BY address", (repo,)).fetchall():
        held = db.remote(row["address"])
        if held is not None:
            found[held["address"]] = (remote_of(held), held["etag"])
    return found


def forget(db: Db, address: str) -> None:
    """Takes an issue on GitHub out of what the database holds of GitHub: one that moved, was deleted or cannot be
    read any more is not an issue of its repository there."""
    with db.transaction() as connection:
        connection.execute("DELETE FROM github_issues WHERE address = ?", (address,))


def sending(config: Config, values: Mapping[str, object], maps: Mapping[str, ValueMap]) -> dict[str, object]:
    """What a new twin is created with, in the values of GitHub: the title, the text where the sync config syncs
    it, each label that has a counterpart on GitHub, and, where the local issue holds one that has a counterpart,
    its assignees and its milestone by its title (rules 781 and 782). A twin is created open: its state is written
    by a step of its own (rule 696)."""
    labels = maps.get("labels")
    named = (label if labels is None else labels.github_of(label) for label in sorted(syncvalues.set_form(values.get("labels")))) if "labels" in config.fields else ()
    return {
        "title": syncvalues.form("title", values.get("title")),
        "text": syncvalues.form("text", values.get("text")) if "text" in config.fields else "",
        "labels": frozenset(label for label in named if label is not None),
    } | {attribute: value for attribute, value in carried(config, values, maps, True).items() if value}


def local_state(vmap: ValueMap | None, statuses: Sequence[Status] | None, value: object) -> str | None:
    """Rule 639: the local state a new local issue gets for the state of its twin: the one its row names, and for an
    issue status that no row names the one that open, closed as completed or closed as not planned stands for, by
    the category of the status."""
    if vmap is None or not isinstance(value, str):
        return None
    found = vmap.local_of(value)
    if found is None and value not in syncvalues.PLAIN:
        category = next((status.category for status in statuses or () if status.id == value), "")
        found = vmap.local_of(CLOSED.get(category, syncvalues.OPEN))
    return found


def arriving(config: Config, remote: Remote, maps: Mapping[str, ValueMap], statuses: Sequence[Status] | None) -> dict[str, object]:
    """What a new local issue is created with, in local values: the title, the text, the labels, the assignees and
    the milestone that have a counterpart, where the sync config syncs them, and the state its issue status maps
    to."""
    labels = maps.get("labels")
    named = (label if labels is None else labels.local_of(label) for label in sorted(syncvalues.set_form(remote.values.get("labels")))) if "labels" in config.fields else ()
    values: dict[str, object] = {"title": syncvalues.form("title", remote.values.get("title")), "text": syncvalues.form("text", remote.values.get("text")) if "text" in config.fields else ""}
    values["labels"] = frozenset(label for label in named if label is not None)
    values["state"] = (local_state(maps.get("state"), statuses, remote.values.get("state")) if "state" in config.fields else None) or syncvalues.STATES[0]
    return values | carried(config, remote.values, maps, False)


def as_made(attribute: str, github: object, vmap: ValueMap | None) -> Base | None:
    """The sync base of a sync attribute in which a new twin holds another value than its local issue, as the state
    of a twin that GitHub made open: the value the twin holds, with its local counterpart, so that the local value
    reads as changed since and is written to the twin, also by a later sync run where this one is cut off first.
    None where a value the twin holds has no local counterpart."""
    if attribute in syncvalues.SETS:
        held = syncvalues.set_form(github)
        found = [value if vmap is None else vmap.local_of(value) for value in sorted(held)]
        return None if None in found else Base(frozenset(str(value) for value in found), held)
    value = syncvalues.form(attribute, github)
    if vmap is None or not isinstance(value, str):
        return Base(value, value)
    here = vmap.local_of(value)
    return None if here is None else Base(here, value)


def shapes(values: Mapping[str, object]) -> dict[str, object]:
    return {attribute: syncvalues.described(attribute, value) for attribute, value in values.items()}


def same_shape(attribute: str | None, kept: object, now: object) -> bool:
    """Whether a form that a failure was kept with is the form a side has now."""
    return (sorted(kept) if isinstance(kept, frozenset) else kept) == now


def unread(read: Read) -> str:
    """Rule 690: why a twin that was read by its number cannot be read: what GitHub answered, the words of the read
    alone where GitHub answered something that is no issue, as a pull request, or where the twin moved to."""
    if read.kind != "unreadable":
        return f"the twin moved to {read.moved_to}, where it cannot be read"
    return str(read.answer) if read.status is not None and read.status < 300 else f"GitHub answered {read.status}: {read.answer}"


def creates_allowed(db: Db, now: float) -> int:
    """Rule 750: how many issues a sync run may still create on GitHub: `CREATES_PER_HOUR` less the creates of the
    last hour that the sync log holds, of whatever sync config, but for those that GitHub refused."""
    made: dict[int, str] = {}
    for entry in db.log(None, common.iso(int(now) - 3600)):
        if entry["step"] == "create-github":
            made[entry["step_id"]] = entry["result"]
    return CREATES_PER_HOUR - len([result for result in made.values() if result != "failed"])


def known_again(db: Db, locals_: Sequence[Local], remotes: dict[str, Remote]) -> None:
    """Rules 662 and 826: a twin that was transferred into what the look read, the issues of the repository of a
    product sync or the items of the GitHub Project of a project sync, known again with no request. An issue that
    was transferred keeps its node id and gets a new address, which no twin field names yet. Where a twin field
    names an address that the look did not read, and the node id that the database keeps for that address is the
    node id of an issue the look read which no twin field names, that issue is the twin at its new place: the
    look holds it under the address its field names too, as it holds a twin that a read by its number found
    moved, so that the plan follows it and gives it no second local issue, also where no read by its number asks
    for the twin, since its local issue is in no sync set."""
    named = {local.twin for local in locals_ if local.twin is not None}
    unnamed = {remote.node_id: address for address, remote in remotes.items() if address not in named and remote.node_id}
    for twin in sorted(named - set(remotes)) if unnamed else ():
        held = db.remote(twin)
        if held is not None and held["node_id"] in unnamed:
            remotes[twin] = remotes[unnamed[held["node_id"]]]


def counterparts(vmap: ValueMap | None, wanted: Sequence[str]) -> list[str] | None:
    """Rule 850: the one value on GitHub that each local value of a filter of both sides means the same as, by the
    attribute value mapping of the repository, and the value itself where the sync config maps none for its sync
    attribute (`syncplan.selected_on_github`); None where one of them has no counterpart or several."""
    found = [(value,) if vmap is None else vmap.githubs_of(value) for value in wanted]
    return [same[0] for same in found] if all(len(same) == 1 for same in found) else None


def openness(values: Iterable[str], statuses: Sequence[Status] | None) -> str | None:
    """Rule 850: open where every one of the states of GitHub given is one of an open issue, closed where every
    one is one of a closed issue, and None where they are of both, where there is none, and where it cannot be
    told: a state is a word of `syncvalues.PLAIN` or the id of an issue status of the list given, which is open or
    closed by its category."""
    categories = {status.id: status.category for status in statuses or ()}
    found = set()
    for value in values:
        category = categories.get(value)
        closed = value != syncvalues.OPEN if value in syncvalues.PLAIN else True if category in CLOSED else False if category in OPEN else None
        found.add(None if closed is None else "closed" if closed else "open")
    return found.pop() if len(found) == 1 else None


def once(attribute: str, values: Iterable[str]) -> list[str]:
    """Each value once, a label and a login without regard to case, in the order given."""
    return list({syncconfig.folded(attribute, value): value for value in values}.values())


def selections(config: Config, maps: Mapping[str, ValueMap], held: Config | None, statuses: Sequence[Status] | None, numbers: Callable[[], Mapping[str, int]]) -> tuple[Selection, ...]:
    """Rule 850: what the look of a product sync asks the list of its repository's issues with, a selection for
    each list it reads, built from the GitHub filter and the filter of both sides of the sync config. The one law:
    together the lists never lack an issue that `syncplan.selected_on_github` passes. The plan applies the filters
    itself, so a selection may pass more than they do, never less, and a field that cannot keep the law is not
    sent. `maps` holds the attribute value mappings of the repository, `held` the sync config with the state of
    its GitHub filter in the values of GitHub (`as_github_holds`) and `statuses` the issue statuses of the
    repository, None for `held` where the sync holds none of that yet, and `numbers` reads the milestones of the
    repository, which is asked only where a filter names one. Per field:

    - labels: GitHub gives the issues that hold every label named. A choice of every label is sent so, and one
      of any label is a list for each. The GitHub filter holds the names of GitHub. The filter of both sides holds
      local names, each sent as the one name on GitHub that means the same (`counterparts`); where one of them
      has no single counterpart, the labels of that filter are not sent, and neither is a choice with a name that
      holds a comma, which the parameter cannot carry.
    - milestone: GitHub takes one milestone, by its number, so each title is a list, with the number the
      repository has for it; a title that it lacks passes no issue, and where both filters name titles, those of
      both are sent.
    - assignees: GitHub takes one login. A choice of any login is a list for each; of a choice of every login
      the first is sent, and the rest is left to the plan. Where both filters name assignees, the choice that
      needs fewer lists is sent, the one of the GitHub filter where they need as many.
    - author, which the GitHub filter alone names: a list for each login.
    - state: open where every state that a filter passes is one of an open issue, closed where every one is one
      of a closed issue, and else all, as where that cannot be told (`openness`).

    Rule 851: at most one of these is split into several lists: the first, in that order, that names several
    values, and ten at most (`SPLIT`); any other that names several is not sent. A field that passes no issue
    gives no list at all. Where nothing can be sent, the one selection asks for the whole list (`WHOLE`)."""
    github, both = config.github, config.both
    parts: list[tuple[str, list]] = []
    for choice, names in ((github.labels, None if github.labels is None else list(github.labels.values)), (both.labels, None if both.labels is None else counterparts(maps.get("labels"), both.labels.values))):
        if choice is not None and names and not any("," in name or not name for name in names):
            named = once("labels", names)
            parts.append(("labels", [tuple(named)] if choice.every else [(name,) for name in named]))
    titles: list[str] | None = None
    for wanted in (github.milestone, None if both.milestone is None else counterparts(maps.get("milestone"), both.milestone)):
        if wanted is not None:
            titles = list(dict.fromkeys(wanted)) if titles is None else [title for title in titles if title in wanted]
    if titles is not None:
        there = numbers()
        parts.append(("milestone", list(dict.fromkeys(there[title] for title in titles if title in there))))
    people: list[list[str]] = []
    if github.assignees is not None:
        logins = once("assignees", github.assignees.values)
        people.append(logins[:1] if github.assignees.every else logins)
    if both.assignees is not None:
        found = [counterparts(maps.get("assignees"), [name]) for name in both.assignees.values]
        logins = once("assignees", [same[0] for same in found if same is not None])
        if logins and (both.assignees.every or None not in found):
            people.append(logins[:1] if both.assignees.every else logins)
    if people:
        parts.append(("assignee", min(people, key=len)))
    if github.author is not None:
        parts.append(("creator", once("author", github.author)))
    words = []
    if held is not None and held.github.state is not None:
        words.append(openness(held.github.state, statuses))
    if held is not None and both.state is not None:
        states = maps.get("state")
        words.append(openness([value for name in both.state for value in ((name,) if states is None else states.githubs_of(name))], statuses))
    asked = Selection(state=next((word for word in words if word is not None), "all"))
    split: tuple[str, list] | None = None
    for field_, values in parts:
        if not values:
            return ()
        if len(values) == 1:
            asked = replace(asked, labels=tuple(once("labels", (*asked.labels, *values[0])))) if field_ == "labels" else replace(asked, **{field_: values[0]})
        elif split is None and len(values) <= SPLIT:
            split = (field_, values)
    if split is None:
        return (asked,)
    return tuple(replace(asked, labels=tuple(once("labels", (*asked.labels, *value)))) if split[0] == "labels" else replace(asked, **{split[0]: value}) for value in split[1])


def source_of(repo: str, asked: Sequence[Selection]) -> str:
    """Rule 851: the source under which the database keeps, for a sync config, the time up to which it read the
    issues of a repository: the repository where the whole list is read, and else the repository with what its
    lists were asked with after it, since that time holds for those lists alone. A sync config whose selection
    became another, as with a login the reviewer's name stands for now, or with a milestone the repository has
    since, so starts from no time, and reads everything that the new selection passes."""
    return repo if tuple(asked) == (WHOLE,) else " ".join([repo, *(urllib.parse.urlencode(sorted(one.query().items())) for one in asked)])


def asked_of(sides: Sides, repo: str) -> tuple[Selection, ...]:
    """Rule 850: the selections of a look of the sync config at the repository it is rooted in (`selections`), by
    the attribute value mappings of that repository as the sync config has them before GitHub is asked what it can
    take, which mean the same as those a plan is made with, and by the issue statuses of the repository where the
    database holds them: the look asks for none here, and until it holds them it sends every state."""
    config, github = sides.config, sides.github
    known, statuses, ids = repo in github.lists, github.lists.get(repo), sides.db.bound(sides.name, repo)
    maps = maps_of(config, statuses, ids, stands_for(config, sides.reviewer, sides.login))
    return selections(config, maps, as_github_holds(config, statuses, ids) if known else None, statuses, lambda: sides.checks.milestones(github, repo))


def sent_since(config: Config, since: str | None) -> str | None:
    """Rule 850: the time that a look sends with its lists: the later of the time up to which the sync config read
    them and the start of the day `since` of the sync config, in UTC; None where there is neither."""
    start = syncplan.since_of(config)
    return since if start is None or (since is not None and common.seconds(since) >= start) else stamp(start)


def item_queries(sides: Sides) -> tuple[str | None, ...]:
    """Rules 860 and 861: what the look of a project sync asks the list of the items of its GitHub Project with:
    one query (`syncgithub.item_query`), built from the GitHub filter and the filter of both sides of the sync
    config. The one law: the list never lacks an item that `syncplan.selected_on_github` passes. The plan applies
    the filters itself, so a query may select more than they do, never less, and what cannot keep the law is not
    sent. GitHub answers a qualifier that it does not know with no item and with no error, so a query holds only
    what was tried on GitHub. Per field:

    - labels: a choice of every label is a `label:` for each, and one of any label is one `label:` with every
      name. The GitHub filter holds the names of GitHub. The filter of both sides holds local names, each sent as
      the one name on GitHub that means the same (`counterparts`), by the attribute value mapping of labels, which
      is the same for every repository; where one of them has no single counterpart, the labels of that filter
      are not sent, and neither is a choice with a name that a query cannot hold (`syncgithub.QUOTABLE`).
    - state, of the GitHub filter alone: `is:open` where every state it passes is one of an open issue, and
      `is:closed` where every one is one of a closed issue (`openness`), by the issue statuses of the repository
      that the sync config creates twins in, in whose values a plan reads that filter (`as_github_holds`), where
      the database holds them. The states of the filter of both sides are not sent: which issue statuses a local
      state stands for is a matter of each repository, and the items of a GitHub Project are of any.
    - assignees: a choice of any login is one `assignee:` with every login, however many, and a choice of every
      login is an `assignee:` for each. The logins of the filter of both sides are the one login that each local
      name means the same as: a choice of any with a name that has no single counterpart is not sent, and of a
      choice of every the names that have one are. Where both filters name assignees, both are sent. A choice of
      any with a login that a query cannot hold (`syncgithub.LOGIN`) is not sent, and of a choice of every such a
      login is left out.
    - milestone: one `milestone:` with the titles, an item in any of which passes: those of the GitHub filter,
      those that the local names of the filter of both sides mean the same as, where each has one counterpart, by
      the attribute value mapping of milestones, which is the same for every repository, and where both filters
      name titles, the titles of both. A title that a query cannot hold (`syncgithub.QUOTABLE`) is left to the
      plan with every other title, and so is a milestone where no title is of both filters.
    - an author is never sent, and neither is a time: every look lists every item that passes.

    Rule 863: where nothing can be sent, the one query is None, which asks for the whole list."""
    config, github, repo = sides.config, sides.github, sides.config.create_repo
    statuses, ids = github.lists.get(repo), sides.db.bound(sides.name, repo)
    maps = maps_of(config, statuses, ids, stands_for(config, sides.reviewer, sides.login))
    labels: list[tuple[str, ...]] = []
    for choice, names in ((config.github.labels, None if config.github.labels is None else list(config.github.labels.values)), (config.both.labels, None if config.both.labels is None else counterparts(maps.get("labels"), config.both.labels.values))):
        if choice is not None and names and all(syncgithub.QUOTABLE.fullmatch(name) for name in names):
            named = once("labels", names)
            labels += [(name,) for name in named] if choice.every else [tuple(named)]
    state = openness(as_github_holds(config, statuses, ids).github.state or (), statuses) if repo in github.lists else None
    people: list[tuple[str, ...]] = []
    for choice, found in ((config.github.assignees, None if config.github.assignees is None else [[login] for login in config.github.assignees.values]), (config.both.assignees, None if config.both.assignees is None else [counterparts(maps.get("assignees"), [name]) for name in config.both.assignees.values])):
        if choice is None or found is None:
            continue
        logins = once("assignees", [same[0] for same in found if same is not None])
        if choice.every:
            people += [(login,) for login in logins if syncgithub.LOGIN.fullmatch(login)]
        elif logins and None not in found and all(syncgithub.LOGIN.fullmatch(login) for login in logins):
            people.append(tuple(logins))
    titles: list[str] | None = None
    for wanted in (config.github.milestone, None if config.both.milestone is None else counterparts(maps.get("milestone"), config.both.milestone)):
        if wanted is not None:
            titles = list(dict.fromkeys(wanted)) if titles is None else [title for title in titles if title in wanted]
    milestones = titles if titles and all(syncgithub.QUOTABLE.fullmatch(title) for title in titles) else []
    return (syncgithub.item_query(labels, state or "all", people, milestones),)


def kept_items(sides: Sides) -> list[str]:
    """Rule 862: the issues that the database holds as items of the GitHub Project of a project sync and that are
    in its sync set of GitHub by the values it holds of them (`syncplan.selected_on_github`), by their addresses.
    The database holds every issue that a look once read as an item, as each item of a look at the whole list, so
    what a look asks about is held to those that passed the filters when they were last read: one that did not
    pass them and passes them now is in the list of the look, and of any other a plan reads nothing. The filters
    are read by the attribute value mappings and the issue statuses that the database holds, with no request."""
    config, db, github = sides.config, sides.db, sides.github
    spec, named, me = str(config.github_project), sides.config.create_repo, stands_for(sides.config, sides.reviewer, sides.login)
    found: list[str] = []
    maps: dict[str, dict[str, ValueMap]] = {}
    world = World(as_github_holds(config, github.lists.get(named), db.bound(sides.name, named)), sides.name, sides.store.key, (), {}, (), maps, {}, {}, frozenset(), 0, 0, syncstores.merge_texts)
    for row in db.connection.execute("SELECT address FROM github_issues WHERE instr(projects, ?) > 0 ORDER BY address", (json.dumps(spec),)).fetchall():
        held = db.remote(row["address"])
        if held is None:
            continue
        remote = remote_of(held)
        repo = syncplan.repository(remote.address)
        if repo not in maps:
            maps[repo] = maps_of(config, github.lists.get(repo), db.bound(sides.name, repo), me)
        if syncplan.selected_on_github(world, remote):
            found.append(remote.address)
    return found


def known_to(sides: Sides, locals_: Sequence[Local], cached: Sequence[Cached]) -> tuple[frozenset[str], frozenset[str]]:
    """Rule 862: the issues on GitHub that a project sync knows as issues of its GitHub Project, by their addresses,
    which a look asks about where its lists lack them: the twins that the local issues of the sync set name; the
    twins of the pairs whose sync base of projects the pairs cache keeps for this sync config, and of the local
    issues with a failure of a step of its project, since what a plan makes of those depends on whether the twin
    is an item; and the issues that the database holds as items of the GitHub Project in the sync set of GitHub
    (`kept_items`). So their number follows the sync set, whatever the GitHub Project and the database hold.
    Answers them all, and the first of these alone, which a look reads by their numbers where the database does
    not hold them."""
    config, db = sides.config, sides.db
    slot, own = syncplan.projects_key(config), failure_name(config, "projects")
    paired = {pair.twin for pair in cached if slot in pair.base}
    failing = {failure["local"] for failure in db.failures(sides.store.key) if failure["attribute"] == own}
    selected = frozenset(local.twin for local in locals_ if local.twin is not None and syncplan.selected_locally(config, local))
    named = {local.twin for local in locals_ if local.twin is not None and (local.twin in paired or local.key in failing)}
    return selected | named | frozenset(kept_items(sides)), selected


def looked(sides: Sides) -> Look:
    """Rules 689 to 693, 772, 850 to 852 and 860 to 863: one look at both sides, which writes nothing anywhere: the
    local issues of the store, the pairs of the pairs cache, and of GitHub the issues of the repository that changed
    since the last look and that the filters of the sync config can pass (`selections`), over those the database
    holds, or the issues among the items of the GitHub Project that the filters can pass (`item_queries`), with each
    twin that this list cannot hold read by its number: one in another repository, one that is no item, and one the
    database does not hold. Rule 862: a list of items that is asked with a query lacks an issue that passes it no
    more, as a twin that lost its label, and an item that passes it no more is an item still. So such a look never
    takes an issue for no item because its lists lack it: it asks GitHub about each issue it knows as one of the
    GitHub Project and that its lists lack (`known_to`), by its node id, for its update time and its items
    (`GitHub.memberships`). It takes such an issue as the database holds it where the update time is the one it
    holds, reads it by its number as it reads a twin where it is another, where GitHub cannot resolve the id and
    where the issue is in another repository now, and gives it as an item of the GitHub Project exactly where that
    answer holds an item of it that is not archived. A twin that the database does not hold is read by its number
    first and asked about by the node id that read gave. A look that reads the whole list asks for none. Rule 851: the
    lists of a look are united, an issue once, and read one after another, so the newest change of a later list
    can be later than the moment an earlier one was read, which that earlier list then holds nothing of. The time
    several lists were read up to is therefore the newest change that any of them held, less the seconds that
    reading them all took, rounded up, which is no later than the moment the first was asked for, and less
    `MARGIN_SECONDS` as for one list; it is kept under what they were asked with (`source_of`), and the tag of
    rule 692 is kept only where the look read one list. Rule 852: a list that is asked with more than a time lacks
    an issue that passes it no more, as a twin that lost its label or was closed. So such a look asks GitHub for
    the update time of every issue of the repository that the database holds and that its lists lack
    (`GitHub.update_times`), and reads by its number each one whose update time is another, that GitHub cannot
    resolve, or that is in another repository now, as it reads a twin: with the tag of its last read, and with what
    that read does for an issue that moved, was deleted or cannot be read. A look that reads the whole list asks
    for none. Each issue is given with the GitHub Projects it is an item of, of those the sync config names.
    The World it gives holds the sync config with the state of its GitHub filter in the values an issue read on
    GitHub holds (rule 667), the choices of the user, the failures that stay while neither side changed and the user
    did not ask to try them again (rule 760), and what the open steps of other sync configs name, with the creates
    and the posts of this one that are open still, so that no issue of such a step gets a second counterpart and no
    comment that such a post made is brought in as a message of its own; and for a sync config that syncs the
    comments, the mirrored thread of each pair and the comments of the twins that changed. A post that GitHub
    refused stays a failure while the message it was of is the first of its thread that holds no address (rule
    796), whether a sync run merges the pair of its issue in this look or not, until the user asks to try it again,
    as any failure that stays. Rule 831: a failure kept for a pair that the plan of this look drops, since its twin
    field names that twin no more or its local issue is gone, is no failure of the World: it goes with its pair when
    the sync run drops it."""
    config, db, github, store = sides.config, sides.db, sides.github, sides.store
    sides.found.clear()
    locals_ = tuple(store.read())
    sides.sent = may_send(config, locals_)
    by_key = {local.key: local for local in locals_}
    remotes: dict[str, Remote] = {}
    look = Look(World(config, sides.name, store.key, locals_, remotes, tuple(db.pairs(store.key)), {}, {}, {}, frozenset(), time.time(), 0, syncstores.merge_texts), {}, {}, {}, [], [])
    reads: dict[str, Read] = {}

    def by_number(address: str) -> None:
        held = db.remote(address)
        read = reads[address] = attempt(lambda: github.issue(address, None if held is None else held["etag"]))
        if read.kind == "same" and held is not None:
            remotes[address], look.tags[address] = remote_of(held), held["etag"]
        elif read.issue is not None:
            remotes[address], look.read[read.issue.address], look.tags[read.issue.address] = read.issue, (read.issue, read.etag), read.etag
        if read.kind in ("moved", "gone", "unreadable") and held is not None:
            look.forgotten.append(address)

    if config.repo is not None:
        repo = config.repo
        asked = asked_of(sides, repo)
        source = source_of(repo, asked)
        since, tag = db.read_of(sides.name, source)
        sent, tagged = sent_since(config, since), tag if len(asked) == 1 else None
        began = time.monotonic()
        listings = [attempt(lambda one=one: github.changed(repo, sent, tagged, one)) for one in asked]
        took = int(time.monotonic() - began) + 1 if len(asked) > 1 else 0
        kept_before = kept_issues(db, repo)
        for address, (issue, etag) in kept_before.items():
            remotes[address], look.tags[address] = issue, etag
        listed = {issue.address: issue for listing in listings for issue in listing.issues}
        for issue in listed.values():
            remotes[issue.address], look.read[issue.address] = issue, (issue, None)
            look.tags.pop(issue.address, None)
        if not all(listing.same for listing in listings):
            times = [common.seconds(listing.newest) for listing in listings if listing.newest is not None]
            newest, etag = stamp(max(times) - took - MARGIN_SECONDS) if times else since, listings[0].etag if len(asked) == 1 else None
            if newest is not None and (newest, etag) != (since, tag):
                look.since[source] = (newest, etag if newest == since else None)
        unlisted = [(address, issue) for address, (issue, _) in kept_before.items() if address not in listed] if tuple(asked) != (WHOLE,) else []
        if unlisted:
            now = attempt(lambda: github.update_times([issue.node_id for _, issue in unlisted]))
            for address, issue in unlisted:
                found = now.get(issue.node_id)
                if found is None or not syncgithub.same_place(found[0], address) or common.seconds(found[1]) != common.seconds(issue.updated):
                    del remotes[address]
                    look.tags.pop(address, None)
                    by_number(address)
    queries = item_queries(sides) if config.github_project is not None else (None,)
    members = read_items(sides, look, remotes, queries)
    failed: dict[tuple[str, str | None], str] = {}
    known_again(db, locals_, remotes)
    if config.github_project is not None and queries != (None,):
        known, selected = known_to(sides, locals_, look.world.cached)
        lacking = {address: db.remote(address) for address in sorted(known - set(remotes))}
        answers = attempt(lambda: github.memberships([held["node_id"] for held in lacking.values() if held is not None]))
        for address, held in lacking.items():
            found = None if held is None else answers.get(held["node_id"])
            if held is not None and found is not None and syncgithub.same_place(found.address, address) and common.seconds(found.updated) == common.seconds(held["updated"]):
                remotes[address], look.tags[address] = remote_of(held), held["etag"]
            elif held is not None or address in selected:
                by_number(address)
        read_now = {remotes[address].node_id for address in lacking if address in remotes}
        answers |= attempt(lambda: github.memberships(sorted(read_now - set(answers))))
        project = project_id(sides, config.github_project)
        inside = {node for node, found in answers.items() if found is not None and project in found.items and not found.items[project].archived}
        members[config.github_project] |= {remotes[address].address for address in lacking if address in remotes and remotes[address].node_id in inside}
    for local in locals_:
        twin = local.twin
        if twin is None or twin in remotes or not syncplan.selected_locally(config, local):
            continue
        if twin not in reads:
            by_number(twin)
        read = reads[twin]
        if read.kind == "gone":
            failed[(local.key, "twin")] = "gone"
        elif twin not in remotes:
            failed[(local.key, "twin")] = unread(read)
    for held_under, remote in list(remotes.items()):
        remotes[held_under] = in_projects(remote, members)
    look.read = {address: (in_projects(issue, members), tag) for address, (issue, tag) in look.read.items()}
    maps = {repo: sides.maps(repo) for repo in sorted({config.create_repo, *(syncplan.repository(remote.address) for remote in remotes.values())})}
    named = config.repo or config.create_repo
    held_as = as_github_holds(config, sides.statuses(named), db.bound(sides.name, named))
    kept = db.failures(store.key)
    reading = syncplan.read_world(look.world)
    leaving = {pair.local for pair in (*reading.unpaired, *reading.gone)}
    threads = mirrored_threads(sides, replace(look.world, config=held_as, maps=maps, failed=cast(Mapping[tuple[str, str], str], failed)), [failure["local"] for failure in kept if failure["attribute"] == "comments"])
    own = failure_name(config, "projects")
    # A try again of projects is that of a step of one project sync: the sync config whose failure it is takes it,
    # and another one only where no sync config of the store keeps such a failure for the issue any more.
    of_projects = [(failure["local"], failure["attribute"] == own) for failure in kept if failed_as(failure["attribute"]) == "projects"]
    here, elsewhere = {local for local, ours in of_projects if ours}, {local for local, ours in of_projects if not ours}
    look.retried = [(local, attribute) for local, attribute in retried(db, store.key) if attribute != "projects" or local in here or local not in elsewhere]
    for failure in kept:
        key, kept_under = failure["local"], failure["attribute"]
        attribute = "projects" if kept_under == own else kept_under
        if key in leaving:
            continue
        if attribute is not None and attribute not in syncconfig.ATTRIBUTES:
            # A name that is no sync attribute is that of the two projects of another project sync of the store,
            # whose failure of a step of its project is left to that one.
            continue
        local = by_key.get(key)
        stays = False
        if attribute == "comments":
            stays = key in threads and failure["local_form"] == next((message.id for message in threads[key].messages if message.comment is None), None)
        elif local is not None and local.values is not None and attribute is None:
            stays = local.twin is None and same_shape(attribute, failure["local_form"], shapes(sending(config, local.values, sides.checks.creating(config.create_repo, maps[config.create_repo]))))
        elif attribute == "projects":
            if local is not None and local.values is not None and local.twin is not None:
                stays = failure["local_form"] == syncplan.inside(config, local) and failure["github_form"] == syncplan.member(config, remotes.get(local.twin))
        elif local is not None and local.values is not None and local.twin in remotes and attribute in local.values:
            remote = remotes[local.twin]
            stays = same_shape(attribute, failure["local_form"], syncvalues.described(attribute, local.values[attribute])) and same_shape(attribute, failure["github_form"], syncvalues.described(attribute, remote.values[attribute]))
        if stays and (key, attribute) not in look.retried:
            failed[(key, attribute)] = failure["answer"]
        else:
            look.mended.append((key, kept_under))
    taken = {(choice["local"], choice["attribute"]): Taken(choice["side"], choice["text"]) for choice in db.waiting(store.key) if choice["kind"] == "take"}
    held = frozenset(one for step in db.open_steps(None) if step[0]["config"] != sides.name or step[0]["step"] in HOLDING for one in (step[0]["local"], step[-1]["github"]) if one is not None)
    naming = {local.twin: local for local in locals_ if local.twin is not None}
    merging = tuple(pair if pair.twin not in remotes else taking_part(pair, naming.get(pair.twin), remotes[pair.twin], maps, taken, sides.checks) for pair in look.world.cached)
    look.world = replace(look.world, config=held_as, cached=merging, maps=maps, taken=taken, failed=cast(Mapping[tuple[str, str], str], failed), held=held, creates_allowed=creates_allowed(db, look.world.now))
    look.world = conversing(sides, replace(look.world, threads=threads))
    return look


def project_id(sides: Sides, spec: str) -> str:
    """The node id of a GitHub Project that the sync config names, asked once for each command."""
    if spec not in sides.projects:
        sides.projects[spec] = attempt(lambda: sides.github.project(spec))[0]
    return sides.projects[spec]


def read_items(sides: Sides, look: Look, remotes: dict[str, Remote], queries: Sequence[str | None] = (None,)) -> dict[str, frozenset[str]]:
    """Rules 771, 772, 775 and 860: reads the list of the items of each GitHub Project that the sync config names
    and answers, for each, the issues that its lists hold as items of it now, by their addresses. An archived item
    is in no such list, and pull requests and drafts are left out, with no report. The GitHub Project that a project
    sync is rooted in is listed once for each of the queries given, the lists united, an issue once: with a query
    a list holds the items that the query selects, and with None the whole list. Any other GitHub Project, one that
    a GitHub filter names, is listed whole. Of the GitHub Project that a project sync is rooted in it gives each
    issue to the look: as the database holds it where its update time is the one the sync last read it with, and
    else read by its number. A GitHub Project that gh cannot read refuses the look.

    Rule 862: where a query was sent, an issue that these lists lack can be an item all the same, which the look
    asks GitHub about (`looked`).

    Rule 662: an issue that was transferred to another repository is an item still, by the address it has now, which
    no twin field names yet. The look knows such an item again as the twin it is, by its node id, as it knows an
    issue that was transferred into the repository of a product sync (`known_again`)."""
    config, db, github = sides.config, sides.db, sides.github
    members: dict[str, frozenset[str]] = {}
    for spec in named_projects(config):
        try:
            project = project_id(sides, spec)
            lists = [attempt(lambda project=project, query=query: github.items(project, query)) for query in (queries if spec == config.github_project else (None,))]
        except Refusal as refusal:
            raise Unreachable(f"gh cannot read the GitHub Project {spec}, which answered {refusal.status}: {refusal.answer}") from None
        found = {str(item.address): item for items in lists for item in items if item.kind == "issue" and item.address is not None}
        members[spec] = frozenset(found)
        if spec != config.github_project:
            continue
        for address, item in found.items():
            held = db.remote(address)
            if held is not None and item.updated is not None and common.seconds(held["updated"]) == common.seconds(item.updated):
                remotes[address], look.tags[address] = remote_of(held), held["etag"]
                continue
            read = attempt(lambda address=address: github.issue(address, None))
            if read.kind == "ok" and read.issue is not None:
                remotes[address], look.read[address], look.tags[address] = read.issue, (read.issue, read.etag), read.etag
    return members


def failure_name(config: Config, attribute: str | None) -> str | None:
    """The name under which the database keeps the failure of a step of a sync attribute of a local issue: the sync
    attribute, and for `projects` the two projects that the project sync pairs (`syncplan.projects_key`), as the
    pairs cache keeps that sync base. The database holds one failure of a name for a local issue, and whether an
    issue is in a project is a value of those two projects: under the one name `projects`, the failure of a second
    project sync of the local issue store would take the place of the first, and a failure that one of them mended
    would take the other's away."""
    return syncplan.projects_key(config) if attribute == "projects" else attribute


def failed_as(kept_under: str | None) -> str | None:
    """The sync attribute of a failure that the database keeps under a name (`failure_name`): `projects` for the
    two projects of a project sync, which is no sync attribute, and else the name itself."""
    return kept_under if kept_under is None or kept_under in syncconfig.ATTRIBUTES else "projects"


def in_projects(remote: Remote, members: Mapping[str, frozenset[str]]) -> Remote:
    """An issue on GitHub with the GitHub Projects it is an item of now, of those whose items the look read."""
    return replace(remote, projects=frozenset(spec for spec, held in members.items() if remote.address in held))


def comments_of(address: str) -> str:
    """The source under which the database keeps, for a sync config, the update time of a twin at which its comments
    were last read and every step they gave was carried out."""
    return f"comments of {address}"


def merged_pairs(world: World) -> list[syncplan.Pair]:
    """The pairs that a sync run of the World merges, in the order of their local issues."""
    reading = syncplan.read_world(world)
    return syncplan.pairs_of(world, reading, sorted(syncplan.sets(world, reading).paired, key=syncplan.order))


def synced_comments(sides: Sides) -> CoduckStore | None:
    """Rule 800: the store whose comments a sync config syncs: that of CoDuck, where the sync config syncs the
    comments; None for any other, and for files, which have no threads."""
    return sides.store if isinstance(sides.store, CoduckStore) and "comments" in sides.config.fields else None


def mirrored_threads(sides: Sides, world: World, more: Sequence[str] = ()) -> dict[str, Thread]:
    """Rules 792 and 796: the mirrored thread of each pair that a sync run merges, and of each further local issue
    named, as one whose post GitHub refused, by its local issue, where the sync config syncs the comments."""
    store = synced_comments(sides)
    return {} if store is None else store.threads(list(dict.fromkeys([*(pair.local.key for pair in merged_pairs(world)), *more])))


def conversing(sides: Sides, world: World) -> World:
    """Rules 698, 794 and 800: the World of a look with the comments of each twin of a pair that a sync run merges
    whose update time is another than the one its comments were last read at, so that the comments of a twin are
    read only where a look found it changed, each with that earlier update time where there is one. It writes
    nothing. A twin whose comments cannot be read is a failure of this look, with which nothing of its thread is
    planned, and the comments of a pair that the World holds back are not read: its thread gets no step."""
    if synced_comments(sides) is None:
        return world
    comments: dict[str, Sequence[syncplan.Comment]] = {}
    since: dict[str, str] = {}
    failed = dict(world.failed)
    for pair in merged_pairs(world):
        key, twin, address = pair.local.key, str(pair.local.twin), pair.remote.address
        read = sides.db.read_of(sides.name, comments_of(address))[0]
        if read == pair.remote.updated or world.held.intersection((key, twin, address)):
            continue
        try:
            comments[twin] = attempt(lambda address=address: sides.github.comments(address))
        except (Passing, Refusal) as unread:
            failed[(key, "comments")] = f"the comments of {address} cannot be read: {unread}"
        if read is not None:
            since[twin] = read
    return replace(world, comments=comments, comments_since=since, failed=failed)


def links_of(config: Config, plan: Plan) -> dict[str, object]:
    """Rule 733: a link for each side that a sync run would create issues from, to look at those issues first, and
    how many issues the local link shows that the sync run would not create. For CoDuck the local link is the Issues
    list of CoDuck's page with the product or the project and the labels that the filters ask all of, in every state;
    that list leaves out the inbox and knows nothing of a twin. For GitHub it is the list of the repository's issues
    with a search text of the labels, the author and the milestone of the filters, or the GitHub Project. Files have
    no link."""
    twins = {step.local for step in plan.steps if step.step == "create-github"}
    arrive = any(step.step == "create-local" for step in plan.steps)
    found: dict[str, object] = {"local": None, "github": None, "shown_too_many": 0}
    if twins and config.store == "coduck":
        labels = [label for choice in (config.both.labels, config.local.labels) if choice is not None and choice.every for label in choice.values]
        root = ("product", config.product) if config.root == "product" else ("project", config.project)
        found["local"] = f"{ORIGIN}/issues?{urllib.parse.urlencode([root, *(('label', label) for label in labels), ('state', 'all')])}"
        listed = [local for local in plan.world.locals if local.values is not None and (config.project in local.boards if config.root == "project" else local.product == config.product)]
        shown = [local.key for local in listed if local.values is not None and local.values.get("state") != syncvalues.STATES[0] and set(labels) <= syncvalues.set_form(local.values.get("labels"))]
        found["shown_too_many"] = len([key for key in shown if key not in twins])
    if arrive:
        forge = links.default_forge()
        if config.repo is not None:
            owner, _, repo = config.repo.partition("/")
            words = ["is:issue"]
            for choice in (config.both.labels, config.github.labels):
                if choice is not None:
                    words += [f'label:"{label}"' for label in choice.values] if choice.every else ["label:" + ",".join(f'"{label}"' for label in choice.values)]
            words += [f"author:{name}" for names in (config.github.author,) if names is not None and len(names) == 1 for name in names]
            words += [f'milestone:"{title}"' for titles in (config.both.milestone, config.github.milestone) if titles is not None and len(titles) == 1 for title in titles]
            found["github"] = f"{forge.issue.rpartition('/')[0].format(owner=owner, repo=repo)}?{urllib.parse.urlencode({'q': ' '.join(words)})}"
        else:
            found["github"] = f"{forge.issue.partition('{owner}')[0]}{config.github_project}?{urllib.parse.urlencode({'filterQuery': 'is:issue'})}"
    return found


def status_names(github: GitHub | None = None) -> dict[str, str]:
    """The name of each issue status by its id, for the lines a command prints: of the lists the database holds,
    and of those the command read of GitHub."""
    lists = Db().status_lists() if github is None else github.lists
    return {status.id: status.name for found in lists.values() for status in found or ()}


def names_by_repository(github: GitHub | None = None, db: Db | None = None) -> dict[str, dict[str, str]]:
    """Rule 820: for each repository, the name of each of its issue statuses by its id, for the documents a command
    prints: of the lists the database holds, the one given or else one opened here, and of those the command read
    of GitHub."""
    lists = (Db() if db is None else db).status_lists() if github is None else github.lists
    return {repo: {status.id: status.name for status in found or ()} for repo, found in lists.items()}


def plan_of(name: str) -> tuple[Plan, dict]:
    """Rule 733: the plan of a sync run of the sync config NAME with its links, made from one look at both sides.
    It writes nothing: not to GitHub, not locally, and not to the database, where it keeps neither what it read nor
    the time it read up to, and binds no issue status. It takes no lock, so it also works while a sync run goes."""
    row, config = at_home(name)
    return planned(sides_of(name, row, config))[1:]


def plan_document(name: str) -> tuple[dict, dict[str, str]]:
    """Rules 734 and 820: the document of the plan of a sync run of the sync config NAME, as `plan_of` makes that
    plan, with each issue status by its name, and the names of the issue statuses by their ids for the lines of
    that document: both of the lists the database holds and of those the look read, so that an issue status which
    the look met first has its name too."""
    row, config = at_home(name)
    sides = sides_of(name, row, config)
    plan, links = planned(sides)[1:]
    return syncplan.in_names(syncplan.plan_json(plan, links), names_by_repository(sides.github)), status_names(sides.github)


def first_plan(found: Registration) -> dict:
    """Rule 806: the document of the plan of a first sync run of a sync config that passed the checks of its
    registration and is not registered yet, with its links. As plan_of, it writes nothing anywhere."""
    _, plan, links = planned(sides_of(found.name, {"repository": found.repository}, found.config))
    return syncplan.plan_json(plan, links)


def placed(config: Config, world: World, step: Step) -> Step:
    """Rule 733: a step of a plan with the file it makes, where it makes one: a plan knows the pattern of the paths
    alone, and the path of a new file holds the number of the issue on GitHub and the words of its title. So does
    the path that a file of the archive is moved to where the pairs cache holds no path it had (rule 766), which a
    plan gives as that pattern too."""
    moves = step.step == "move" and step.where == config.create_path
    if config.store != "files" or not (moves or step.step == "create-local"):
        return step
    twin = next(local.twin for local in world.locals if local.key == step.local) if moves else step.github
    remote = world.remotes[str(twin)]
    return replace(step, where=str(syncconfig.new_path(config, int(remote.address.rpartition("#")[2]), issues.words(str(syncvalues.form("title", remote.values.get("title")))))))


def moving(merges: Mapping[str, Merged]) -> dict[str, Base]:
    """The sync bases of a pair that move without a write, by sync attribute: of the merges of the pair, those whose
    outcome writes to neither side and that give a sync base, as for a pair not seen whose values are equal, a
    change that both sides made to the same value, and a value with no counterpart. No step holds them."""
    return {attribute: merged.base for attribute, merged in merges.items() if merged.base is not None and merged.outcome not in WRITTEN}


def merged_alone(world: World, pair: Cached, address: str) -> tuple[World, dict[str, Merged], tuple[Step, ...], list[dict]]:
    """One pair merged by the sync base given, whatever the World holds of the pair: the World of that pair alone,
    its merges, its steps, and the open items that those merges leave, which name its twin by the address given."""
    alone = replace(world, cached=(pair,))
    merges = syncplan.merges(alone, pair.local)
    items = [syncplan.item(merged.outcome, pair.local, address, attribute) for attribute, merged in merges.items() if merged.outcome in syncplan.OPEN]
    return alone, merges, syncplan.pair_steps(alone, pair.local), items


def planned(sides: Sides) -> tuple[Look, Plan, dict]:
    """One look at both sides and the plan made of it, with its links, each step that makes a file, or moves one to
    the path of a new file, with that path, and each pair that the plan found merged as a sync run merges it
    (`as_a_sync_run_merges`), so that a plan shows the steps a sync run takes and holds the open items it leaves."""
    try:
        look = looked(sides)
    except Passing as passing:
        raise Away(f"gh cannot reach GitHub: {passing.answer}") from None
    except Refusal as refusal:
        raise Unreachable(f"gh cannot read {sides.config.repo or sides.config.github_project} on GitHub, which answered {refusal.status}: {refusal.answer}") from None
    plan = syncplan.plan(look.world)
    plan = as_a_sync_run_merges(replace(plan, steps=tuple(placed(sides.config, look.world, step) for step in plan.steps)), sides.checks)
    return look, plan, links_of(sides.config, plan)


@dataclass
class Paired:
    """One pair while a sync run carries out its steps: the local issue, its twin as GitHub holds it, what the pairs
    cache holds for it, of each sync attribute how many writes the sync run planned and how many are done, and
    whether a value read back by the number of the twin came from another place, after which the database holds
    the twin no more."""

    local: Local
    remote: Remote
    cached: Cached
    planned: dict[str, int] = field(default_factory=dict)
    done: dict[str, int] = field(default_factory=dict)
    moved: bool = False


class Run:
    """One sync run of a sync config, rules 730 to 751. It holds the lock for as long as it goes."""

    def __init__(self, sides: Sides, asked: Asked, json_out: bool, out: TextIO) -> None:
        self.sides, self.asked, self.json_out, self.out = sides, asked, json_out, out
        self.name, self.config, self.db, self.github, self.store = sides.name, sides.config, sides.db, sides.github, sides.store
        self.digest = str(sides.row["digest"])
        self.number: int | None = None
        self.began = ""
        # The twin field of each local issue as the sync run read it when it started, or wrote it since.
        self.expected: dict[str, str | None] = {}
        self.skipped: set[str] = set()
        self.pairs: dict[str, Cached] = {}
        self.wrote = False
        # The open items of the pairs that were merged again, and the failures that arose, since the last plan.
        self.remerged: dict[str, list[dict]] = {}
        self.arisen: list[dict] = []
        # The writes of this sync run that got no answer, by local issue, direction and sync attribute: the step of
        # each with the values before and after as the sync log keeps them, which a later round takes up again.
        self.unanswered: dict[tuple[str, str, str], tuple[int, object, object]] = {}
        # Whether a create is in doubt, so that nobody knows whether GitHub made its issue: one of this sync run that
        # got no answer, or one of an earlier sync run that could not be looked up.
        self.doubt = False
        # The open steps of an earlier sync run that this one could not finish, since the lookup of each on GitHub
        # failed: the last entry of each as this sync run found it, by the number of the step.
        self.stuck: dict[int, Mapping[str, Any]] = {}
        # The choices of the user that the plan being carried out read, until each is written.
        self.taken: dict[tuple[str, str], Taken] = {}
        # The local text, the text on GitHub and the sync base of each text that merged by lines, as they were before
        # the first write of the merge.
        self.merging: dict[str, tuple[object, object, Base | None]] = {}
        # Of the last plan carried out: the local issues of its sync set and of its pairs, and how many of its
        # creates a watch held back.
        self.synced: frozenset[str] = frozenset()
        self.held_back = 0

    # The sync log.

    def numbered(self) -> int:
        """The number of this sync run, which it takes with its first entry of the sync log."""
        if self.number is None:
            self.began = common.now()
            with self.db.transaction() as connection:
                self.number = connection.execute("INSERT INTO runs (config, started) VALUES (?, ?)", (self.name, self.began)).lastrowid
        assert self.number is not None
        return self.number

    def begin(self, step: Step, result: str = "begun") -> int:
        """Rule 744: the first entry of a step, which says what the sync run is about to do, with the login a write
        to GitHub is made under; a step that changes neither side is this one entry, which says done."""
        login = self.sides.login if step.step in ("create-github", "write-github", "post") or (step.step in syncplan.MEMBERSHIP and step.where == self.config.github_project) else None
        return self.db.begin(self.numbered(), self.name, self.digest, step, login, result=result)

    def skip(self, local: str, why: str) -> None:
        """Rule 738: leaves a local issue out of the rest of this sync run, and names it in the sync log."""
        if local not in self.skipped:
            self.skipped.add(local)
            self.begin(Step("skip", local, self.expected.get(local), None, None, why, None, None), "done")

    def fail(self, step_id: int, step: Step, answer: str, local_form: object, github_form: object) -> None:
        """Rule 747: a step that failed for good: its last entry says so with the answer, and the failure stays,
        with the form each side had, until one of them changes. That of a step of the project is kept under the two
        projects of the sync config (`failure_name`)."""
        with self.db.transaction():
            self.db.note(step_id, "failed", answer, run=self.numbered())
            self.db.fail(self.store.key, str(step.local), failure_name(self.config, step.attribute), answer, local_form, github_form)
        self.arisen.append(syncplan.item("failure", step.local, step.github, step.attribute))

    def unfinished(self, step: Sequence[Mapping[str, Any]], why: str) -> None:
        """Rule 824: says of an open step of an earlier sync run that this one could not finish it, since its lookup
        on GitHub failed, whatever the step is, a create, the post of a comment or a step of the project: an entry
        of this sync run repeats what the step says of itself, with why. That entry is written once for each cause:
        where the last entry of the step says the same already, as that of a sync run before which failed alike,
        nothing is added, so that sync runs which fail alike do not fill the sync log while GitHub is away. While
        the step stays open, the report names it among its failures, by the entry that says why, and the sync run
        ends with 1: it never says that nothing is left over a step it could not look up. A step that the plan of
        this sync run takes up and ends, as a step of the project, is no such step any more (`report`)."""
        last = step[-1]
        if last["answer"] != why:
            self.db.note(int(last["step_id"]), str(last["result"]), why, run=self.numbered())
        self.stuck[int(last["step_id"])] = last

    # The twin field, checked before each pair and each create.

    def changed(self, local: str) -> bool:
        """Rule 738: whether the twin field of a local issue is no longer what the sync run read when it started or
        wrote there itself. Such an issue is skipped for the rest of the sync run and named in its report."""
        if local in self.skipped:
            return True
        now, was = self.store.twin_now(local), self.expected.get(local)
        if now != was:
            self.skip(local, f"its twin field changed while the sync run went, from {was or 'none'} to {now or 'none'}")
        return now != was

    # Finishing what an earlier sync run began.

    def finish_creates(self) -> None:
        """Rules 739, 740 and 742: finishes the creates that an earlier sync run of this sync config began and did
        not complete, before anything is planned; each entry it writes for such a step holds this sync run. A twin
        that was created is taken from the second entry of its step, or looked up among the issues the login created
        since the step began (rule 743), its twin field is written and its pair committed; a pair whose field was
        written is committed. A create that never happened is ended and left to the plan. A step whose local issue
        cannot be read now stays open with its twin, so that the issue gets no second twin once it is mended. And
        where the issues that the login created cannot be listed, nobody knows whether GitHub made the twin: the
        step could not be finished (`unfinished`) and its create is in doubt (`doubt`), by which the sync run ends
        before it plans anything, since its plan would hold a local issue for that twin. The sync run of a watch,
        which prints no report, is refused there, as `Away` where the list failed in a way that goes away, which a
        watch waits out."""
        steps = [step for step in self.db.open_steps(self.name) if step[0]["step"] in CREATES]
        if not steps:
            return
        run = self.numbered()
        locals_ = {local.key: local for local in self.store.read()}
        naming = {local.twin: local for local in locals_.values() if local.twin is not None}
        cached = {pair.local for pair in self.db.pairs(self.store.key)}
        for step in steps:
            first, last = step[0], step[-1]
            step_id = int(first["step_id"])
            if first["step"] == "create-local":
                local = naming.get(first["github"])
                action = syncplan.recovery(step, None if local is None else local.key, None, time.time(), DOUBT_SECONDS)
                if action == "create" or local is None:
                    self.db.note(step_id, "failed", f"{CUT_OFF} before the local issue was made", run=run)
                elif local.key in cached:
                    self.db.note(step_id, "done", local=local.key, run=run)
                else:
                    self.adopt(step_id, local, str(first["github"]), False)
                continue
            local = locals_.get(first["local"])
            action = syncplan.recovery(step, None if local is None else local.twin, None, time.time(), DOUBT_SECONDS)
            if local is None or action == "done":
                self.db.note(step_id, "failed", f"{CUT_OFF}, and its local issue is gone or names another twin by now", run=run)
                continue
            twin = last["github"]
            if action in ("await", "create"):
                try:
                    found = self.looked_up(common.seconds(first["at"]), str(first["where"]), str(first["after"]["title"]))
                except (Passing, Refusal) as unlisted:
                    if self.asked.how == "watch":
                        raise (Away if isinstance(unlisted, Passing) else Unreachable)(
                            f"an earlier sync run began to create the twin of {first['local']} in {first['where']} and got no answer, "
                            f"and gh cannot list the issues that {self.sides.login} created there to see whether GitHub made it: {unlisted}"
                        ) from None
                    self.unfinished(step, f"it got no answer, and gh cannot list the issues that {self.sides.login} created in {first['where']} to see whether GitHub made the twin: {unlisted}")
                    self.doubt = True
                    continue
                if found is None:
                    self.db.note(step_id, "failed", f"{CUT_OFF}, and GitHub made no issue", run=run)
                    continue
                twin = found.address
                self.db.note(step_id, "answered", github=twin, run=run)
            if local.values is None:
                self.db.note(step_id, "answered", f"its local issue cannot be read, so its twin field is not written: {local.problem}", github=str(twin), run=run)
                continue
            self.adopt(step_id, local, str(twin), action != "commit")

    def adopt(self, step_id: int, local: Local, twin: str, writes_field: bool) -> None:
        """Rules 688 to 690 and 739: commits the pair of a create that an earlier sync run began, from the twin as
        GitHub holds it now; what the twin differs in is left to the plan, which shows those writes. A twin that
        moved since is taken at its new place. One that cannot be read leaves the step open with what GitHub
        answered, so that its local issue gets no second twin, and only one that was deleted ends the step."""
        run = self.numbered()
        try:
            read = attempt(lambda: self.github.issue(twin, None))
            maps = self.sides.maps(syncplan.repository(twin if read.issue is None else read.issue.address))
        except (Passing, Refusal) as failure:
            self.db.note(step_id, "answered", f"the twin cannot be read: {failure}", github=twin, run=run)
            return
        if read.kind == "gone":
            self.db.note(step_id, "failed", f"{CUT_OFF}, and the twin it made was deleted since", github=twin, run=run)
            return
        if read.issue is None:
            self.db.note(step_id, "answered", f"the twin cannot be read: {unread(read)}", github=twin, run=run)
            return
        self.expected[local.key] = local.twin
        self.commit(step_id, local, read.issue, read.etag, maps, writes_field, False)

    def close_writes(self, world: World) -> None:
        """Rules 741 and 742: ends the writes that an earlier sync run of this sync config began and did not
        complete, once both sides are read, each with an entry of this sync run: a write whose side holds the value
        was made, and the merge that follows moves its sync base where both sides hold it; any other never
        happened, and the plan merges its pair again."""
        by_key = {local.key: local for local in world.locals}
        for step in self.db.open_steps(self.name):
            first, last = step[0], step[-1]
            if syncplan.recovery(step, None, None, world.now, DOUBT_SECONDS) != "remerge":
                continue
            local, attribute = by_key.get(first["local"]), str(first["attribute"])
            held: Mapping[str, object] | None = None
            if local is not None and first["step"] == "write-local":
                held = local.values
            elif local is not None and local.twin in world.remotes:
                held = world.remotes[str(local.twin)].values
            if held is not None and attribute in held and holds(str(first["step"]), attribute, last["after"], held[attribute]):
                self.db.note(int(first["step_id"]), "done", run=self.numbered())
            else:
                self.db.note(int(first["step_id"]), "failed", f"{CUT_OFF} before this write was made; its pair is merged again", run=self.numbered())

    def finish_comments(self) -> None:
        """Rule 794: finishes the steps of comments that an earlier sync run of this sync config began and did not
        complete, before anything is planned; each entry it writes for such a step holds this sync run, whose report
        so names a post and a comment brought in that it finished. A post whose entry holds the address that GitHub
        gave gets that address written into its message. A post in doubt is looked up among the comments that the
        login of gh wrote on the twin since the step began: where one has the text of the message, its address is
        written into the message, and where none has, the post never happened and is left to the plan. A post that
        cannot be looked up could not be finished (`unfinished`, rule 824): it stays open, so that its message is not
        posted a second time, a look then holds its thread back, and the sync run ends with 1 once it carried out
        its plan. A comment brought in is done where its message is there, and else left to the plan, which reads
        the comments of the twin again. An edit that was begun is ended once both sides are read (`close_edits`)."""
        store = self.store
        steps = [step for step in self.db.open_steps(self.name) if step[0]["step"] in ("post", "receive")]
        if not steps or not isinstance(store, CoduckStore):
            return
        for step in steps:
            first, last = step[0], step[-1]
            step_id, key = int(first["step_id"]), str(first["local"])
            try:
                thread = store.thread(key)
            except common.Refused as refused:
                self.db.note(step_id, "failed", f"{CUT_OFF}, and its thread cannot be read: {refused}", run=self.numbered())
                continue
            messages = () if thread is None else thread.messages
            action = syncplan.recovery(step, None, None, time.time(), DOUBT_SECONDS)
            if action == "redo":
                number = syncplan.comment_number(first["before"])
                held = next((message.id for message in messages if number is not None and syncplan.comment_number(message.comment) == number), None)
                if held is None:
                    self.db.note(step_id, "failed", f"{CUT_OFF}; the comments of its twin are read again", run=self.numbered())
                else:
                    self.db.note(step_id, "done", after=held, run=self.numbered())
                continue
            message = next((message for message in messages if message.id == first["before"]), None)
            if thread is None or message is None:
                self.db.note(step_id, "failed", f"{CUT_OFF}, and its message is in no mirrored thread by now", run=self.numbered())
                continue
            address = message.comment or (last["after"] if action == "adopt" else None)
            if address is None:
                try:
                    found = self.posted_as(common.seconds(first["at"]), str(last["github"]), thread, message)
                except (Passing, Refusal) as unread:
                    self.unfinished(step, f"it got no answer, and gh cannot read the comments of {last['github']} to see whether GitHub made the comment: {unread}")
                    continue
                if found is None:
                    self.db.note(step_id, "failed", f"{CUT_OFF}, and GitHub holds no comment of the message", run=self.numbered())
                    continue
                address = found.address
                self.db.note(step_id, "answered", after=address, run=self.numbered(), login=self.sides.login)
            try:
                store.posted(key, message.id, str(address))
            except common.Refused as refused:
                self.db.note(step_id, "answered", str(refused), run=self.numbered())
                continue
            self.db.note(step_id, "done", after=address, run=self.numbered())

    def posted_as(self, began: float, address: str, thread: Thread, message: Message) -> syncplan.Comment | None:
        """Rule 794: the comment that a post in doubt made, None where it made none: the first comment on the twin
        that the login of gh wrote since the step began, less the margin by which the clocks of this machine and of
        GitHub may differ, that has the text of the message and that no message of the thread holds the address of.
        The comments are read once the first entry of the step is `DOUBT_SECONDS` old, as the issue of a create in
        doubt is looked up: GitHub listed a new comment at once the one time that was measured, which is no promise
        that it always does."""
        wait = began + DOUBT_SECONDS - time.time()
        if wait > 0:
            time.sleep(wait)
        held = {syncplan.comment_number(one.comment) for one in thread.messages}
        text = syncvalues.form("text", message.body)
        written = attempt(lambda: self.github.comments(address))
        return next((one for one in written if one.author == self.sides.login and one.id not in held and common.seconds(one.created) >= began - MARGIN_SECONDS and syncvalues.form("text", one.body) == text), None)

    def close_edits(self, world: World) -> None:
        """Rule 795: ends the edits of a message that an earlier sync run of this sync config began and did not
        complete, once both sides are read, each with an entry of this sync run, as `close_writes` ends a write: an
        edit whose message has the text that its comment has now was written; any other is left to the plan, which
        follows it again."""
        twins = {local.key: local.twin for local in world.locals}
        for step in self.db.open_steps(self.name):
            first = step[0]
            if first["step"] != "edit-message":
                continue
            key, number = str(first["local"]), syncplan.comment_number(first["after"])
            thread = world.threads.get(key)
            message = next((one for one in (() if thread is None else thread.messages) if one.id == first["before"]), None)
            comment = next((one for one in world.comments.get(str(twins.get(key)), ()) if one.id == number), None)
            if message is not None and comment is not None and message.body == comment.body:
                self.db.note(int(first["step_id"]), "done", run=self.numbered())
            else:
                self.db.note(int(first["step_id"]), "failed", f"{CUT_OFF} before this edit was written; it is followed again", run=self.numbered())

    # The rounds.

    def go(self) -> int:
        """Rules 730, 732 and 735 to 737: finishes the open steps, then round by round reads both sides, plans and
        carries the plan out. The first plan needs the agreement of the user where it holds a write to either side;
        without it the plan is printed and nothing is written. With the agreement given beforehand the sync run goes
        round until a round wrote nothing, `MAX_ROUNDS` at most; after a yes at the terminal it makes one round. It
        makes no further round once a create is in doubt, since a look would take the issue that GitHub may have
        made for one without a local issue. Rule 842: an interrupt at the question ends the sync run with 130 and
        one line on standard error."""
        self.sides.anew()
        self.finish_creates()
        self.finish_memberships()
        self.finish_comments()
        if self.doubt:
            # Rule 743: nothing is planned over a create in doubt. What the last sync run left stays as it is, its
            # open items and the choices of the user, of which a sync run that read neither side can drop none.
            world = World(self.config, self.name, self.store.key, (), {}, (), {}, {}, {}, frozenset(), time.time(), 0, syncstores.merge_texts)
            return self.told(replace(syncplan.plan(world), world=replace(world, locals=tuple(self.store.read()))), self.db.open_items(self.name))
        look, plan, found = planned(self.sides)
        self.expected = {local.key: local.twin for local in look.world.locals} | self.expected
        self.close_writes(look.world)
        self.close_edits(look.world)
        try:
            agrees = self.agreed(plan, found)
        except Interrupted:
            if self.number is not None:
                self.ended(watching.INTERRUPTED)
            print(f"coduck: {INTERRUPTED}", file=sys.stderr)
            return watching.INTERRUPTED
        if not agrees:
            if self.number is not None:
                self.ended(3)
            return 3
        if self.asked.how == "terminal":
            self.held_to(plan)
        for round_ in range(1, MAX_ROUNDS + 1):
            if round_ > 1:
                try:
                    look, plan, found = planned(self.sides)
                except Unreachable:
                    break
            self.keep(look)
            self.wrote = False
            self.carry(look, plan)
            if not self.wrote or self.doubt or self.asked.how not in ("yes", "watch"):
                break
        return self.report(plan)

    def agreed(self, plan: Plan, found: Mapping[str, object]) -> bool:
        """Rule 732: whether the sync run may carry out its plan. A plan that holds no write to either side needs no
        agreement. The user agreed beforehand with -y, and a watch asks nothing. Otherwise the plan is printed, and
        the user is asked where standard input is a terminal: with -j the plan and the question go to standard
        error, so that standard output holds one document. Rule 828: a sync run that was given -y, as one whose
        question was answered with yes, is the agreement of the user to the first creates of the sync config, whose
        time the database keeps, also where its plan holds nothing to write; a sync run without -y whose plan holds
        no write asks nothing and is no agreement. Rule 842: an interrupt at the question, while it is written or
        while its answer is awaited, ends its line and is `Interrupted`, with nothing of the plan written."""
        how = self.asked.how
        if how == "watch" or (how != "yes" and not any(step.step in syncplan.WRITES for step in plan.steps)):
            return True
        if how != "yes":
            document = syncplan.plan_json(plan, found)
            document = syncplan.in_names(document, names_by_repository(self.github))
            lines = "".join(f"{line}\n" for line in syncplan.plan_lines(document, status_names(self.github)))
            agrees = False
            if how == "terminal":
                asking = sys.stderr if self.json_out else self.out
                try:
                    asking.write(lines + QUESTION)
                    asking.flush()
                    agrees = sys.stdin.readline().strip().casefold() in AGREES
                except KeyboardInterrupt:
                    asking.write("\n")
                    asking.flush()
                    raise Interrupted from None
            if not agrees:
                self.out.write(printed(document) if self.json_out else "" if how == "terminal" else lines)
                return False
        with self.db.transaction() as connection:
            connection.execute("UPDATE configs SET agreed = COALESCE(agreed, ?) WHERE name = ?", (common.now(), self.name))
        return True

    def held_to(self, plan: Plan) -> None:
        """Rule 732: after a yes at the terminal the sync run writes what its plan showed, and no more: a local issue
        of the plan that changed since the plan was made is skipped and named, and the next sync run shows it. For
        a project sync, an issue that was put onto the board or taken off it since has changed too."""
        now = {local.key: local for local in self.store.read()}
        named = {step.local for step in plan.steps if step.step in syncplan.WRITES} | set(plan.sets.paired)
        for local in plan.world.locals:
            found = now.get(local.key)
            read = (local.twin, local.values, syncplan.inside(self.config, local))
            if local.key in named and (found is None or (found.twin, found.values, syncplan.inside(self.config, found)) != read):
                self.skip(local.key, "it changed after the plan was made")

    def allowed(self, plan: Plan) -> Plan:
        """Rule 785: the plan that the sync run carries out. A watch never makes the first creates of a sync config:
        while no sync run of it was agreed to, the plan of a sync run that a watch makes is carried out without its
        creates, which stay for a sync run that the user agrees to and are counted as held back, so that the sync
        run ends with 3. Any other plan is carried out as it is. The sync run keeps which local issues the plan had
        in the sync set or among the pairs it merges, for the watch."""
        self.synced, self.held_back = plan.sets.local | frozenset(plan.sets.paired), 0
        if self.asked.how != "watch" or self.sides.row["agreed"] is not None:
            return plan
        kept = tuple(step for step in plan.steps if step.step not in CREATES)
        self.held_back = len(plan.steps) - len(kept)
        return replace(plan, steps=kept)

    def keep(self, look: Look) -> None:
        """Rules 693 and 737: keeps in the database what a look read, once the sync run may write: the issues read
        anew, the time each source was read up to, and the issue statuses listed; and takes out the failures that
        stay no more, with an entry of the sync log for each that the user asked to try again."""
        self.numbered()
        with self.db.transaction():
            for address in look.forgotten:
                forget(self.db, address)
            for issue, tag in look.read.values():
                self.db.keep_remote(issue, tag)
            for source, (since, tag) in look.since.items():
                self.db.keep_read(self.name, source, since, tag)
            self.sides.kept_statuses()
            for local, attribute in look.mended:
                self.db.drop_failure(self.store.key, local, attribute)
            tried_again(self, look)

    def carry(self, look: Look, plan: Plan) -> None:
        """Rules 735, 737 and 738: carries out one plan: the edits of the pairs cache, the creates on GitHub, the
        creates of local issues, then pair by pair the twin that moved, the writes and the sync bases that move
        without a write, and last the comments. A step that fails ends by itself, and the sync run goes on with the
        next."""
        world, plan = look.world, self.allowed(plan)
        self.taken = dict(world.taken)
        for local in world.locals:
            if local.key in self.expected and self.expected[local.key] != local.twin:
                self.skip(local.key, f"its twin field changed while the sync run went, from {self.expected[local.key] or 'none'} to {local.twin or 'none'}")
            self.expected.setdefault(local.key, local.twin)
        self.remerged, self.arisen = {}, []
        for step in plan.steps:
            if step.step in CACHE:
                self.edit(world, step)
        self.pairs = {pair.local: pair for pair in self.db.pairs(self.store.key)}
        self.leaving(plan)
        by_key = {local.key: local for local in world.locals}
        for step in plan.steps:
            if step.step == "create-github" and not self.doubt and not self.changed(str(step.local)):
                self.create_twin(world, by_key[str(step.local)], str(step.where))
        arrive = [step for step in plan.steps if step.step == "create-local"]
        if arrive:
            naming = {local.twin: local.key for local in self.store.read() if local.twin is not None}
            for step in arrive:
                if step.github in naming:
                    self.skip(naming[str(step.github)], f"it has come to name {step.github}, which gets no local issue of its own")
                else:
                    self.create_local(world, world.remotes[str(step.github)], str(step.where))
        steps: dict[str, list[Step]] = {}
        for step in plan.steps:
            if step.step in OF_A_PAIR:
                steps.setdefault(str(step.local), []).append(step)
        for key in sorted(plan.sets.paired, key=syncplan.order):
            self.merge(look, by_key[key], steps.get(key, []))
        self.membership(look, plan)
        self.converse(world, plan)

    def leaving(self, plan: Plan) -> None:
        """Rule 744: says in the sync log which pairs came into a sync set of this sync config and which left them
        all, each once. The log of the sync config holds a pair as in a sync set from a step that merged it, one of
        `MERGED`, or from `back`, until it says `left`; a file that was renamed keeps what the log says of it. A
        pair that a sync run found, `found`, says nothing of the sync sets: a sync run finds every pair of its local
        issue store, also those that none of its sync sets holds. So a pair of the sync sets that the log does not
        hold as in one gets `back`: one that left and is back, and one that the sync config did not make, as a pair
        made by hand, the first time it merges it. And a pair of the pairs cache outside the sync sets that the log
        holds as in one gets `left`. The pair stays in the pairs cache, and its two issues stay as they are."""
        words = (*MERGED, LEFT, BACK, "renamed")
        inside: dict[str, bool] = {}
        for row in self.db.connection.execute(f"SELECT step, local, before FROM log WHERE config = ? AND step IN ({', '.join('?' * len(words))}) ORDER BY seq", (self.name, *words)):
            if row["step"] == "renamed":
                inside[row["local"]] = inside.pop(json.loads(row["before"]), False)
            elif row["local"] is not None:
                inside[row["local"]] = row["step"] != LEFT
        for local, pair in self.pairs.items():
            if local not in plan.sets.paired and inside.get(local):
                self.begin(Step(LEFT, local, pair.twin, None, None, None, None, None), "done")
        for local, twin in plan.sets.paired.items():
            if local in self.pairs and not inside.get(local):
                self.begin(Step(BACK, local, twin, None, None, None, None, None), "done")

    def edit(self, world: World, step: Step) -> None:
        """Rule 737: one edit of the pairs cache, which brings it in line with the twin fields: a pair dropped, a
        pair under the new path of its file, or a pair not seen before, taken without a sync base. The entry of the
        sync log and the pairs cache change in one transaction. A file under a new path keeps the sync base that the
        pairs cache holds, which is not the one a sync run merges with (`taking_part`). Rule 831: the failures kept
        for a pair that is dropped go with it, in that transaction."""
        key, local = self.store.key, str(step.local)
        with self.db.transaction():
            self.begin(step, "done")
            if step.step == "drop":
                self.db.drop_pair(key, local)
                self.db.drop_failures(key, local)
            elif step.step == "found":
                self.db.keep_pair(key, Cached(local, str(step.github), {}, None))
            else:
                old = next(pair for pair in self.db.pairs(key) if pair.local == step.before)
                self.db.drop_pair(key, old.local)
                self.db.keep_pair(key, Cached(local, old.twin, old.base, syncplan.archived_from(self.config, old, local)))

    # The creates.

    def looked_up(self, began: float, repo: str, title: str) -> Remote | None:
        """Rules 739 and 743: the issue that a create in doubt made, None where it made none: once the first entry of
        the step is `DOUBT_SECONDS` old, since a list of GitHub shows a new issue only some seconds after it was
        made, the newest issue of that title among those the login created in the repository since the step began,
        which is the twin of no pair yet. Where that list cannot be read, the create stays in doubt, and the failure
        is the caller's to take."""
        wait = began + DOUBT_SECONDS - time.time()
        if wait > 0:
            time.sleep(wait)
        paired = {pair.twin for pair in self.db.pairs(self.store.key)}
        made = attempt(lambda: self.github.created_by(repo, self.sides.login, stamp(began - MARGIN_SECONDS)))
        return next((issue for issue in made if syncvalues.form("title", issue.values["title"]) == title and issue.address not in paired), None)

    def create_twin(self, world: World, local: Local, repo: str) -> None:
        """Rules 739, 740 and 748: creates the twin of a local issue in the repository the sync config creates in.
        The first entry of the step is committed before the request, with the title, and the second with the number
        of the new twin once GitHub answered. A create that got no answer is looked up before it is made again. One
        that stays without an answer is in doubt, and its step stays open: this sync run creates no further twin,
        so that one create is in doubt at most, and the next sync run looks the issue up."""
        maps = world.maps.get(repo, {})
        given = sending(self.config, local.values or {}, self.sides.checks.creating(repo, maps))
        began = time.time()
        step = Step("create-github", local.key, None, None, None, given if self.config.root != "project" else {**given, "projects": self.config.github_project}, repo, None)
        step_id = self.begin(step)
        remote: Remote | None = None
        answer = ""
        for _ in range(TRIES):
            try:
                milestone = None if "milestone" not in given else self.sides.checks.milestones(self.github, repo).get(str(given["milestone"]))
                remote = self.github.create(repo, str(given["title"]), str(given["text"]), sorted(syncvalues.set_form(given["labels"])), sorted(syncvalues.set_form(given.get("assignees"))), milestone)
            except Refusal as refusal:
                self.fail(step_id, step, f"GitHub answered {refusal.status}: {refusal.answer}", shapes(given), None)
                return
            except Passing as passing:
                answer = passing.answer
                try:
                    remote = self.looked_up(began, repo, str(given["title"]))
                except (Passing, Refusal) as unlisted:
                    answer = f"{answer}; and whether GitHub made the issue cannot be read: {unlisted}"
                    break
            if remote is not None:
                break
        if remote is None:
            self.doubt = True
            self.db.note(step_id, "begun", answer)
            return
        self.wrote = True
        self.db.note(step_id, "answered", github=remote.address)
        self.commit(step_id, local, remote, None, maps, True, True)

    def commit(self, step_id: int, local: Local, remote: Remote, tag: str | None, maps: Mapping[str, ValueMap], writes_field: bool, carries: bool) -> None:
        """Rules 740 and 741: makes the pair of a new twin and commits it: the twin field of the local issue is
        written first, and then, in one transaction, the entry that says the create is done and the pair with its
        sync base, which holds each sync attribute in which the twin holds what the local issue holds. Where the
        store refuses the field or skips it, the step stays open. A sync attribute in which the twin differs, as the
        state of a twin that GitHub made open, is written to it by a step of its own (rule 696), from a sync base
        that holds what the twin was made with, so that the local value reads as changed and is no conflict: at
        once where the sync run that created the twin carries its plan out, `carries`, and by the plan where a sync
        run finishes a create that an earlier one began, since that write waits for an agreement as every write of
        a plan does. A pair whose field was written before names its twin as the field does, also where the twin
        moved since, and the plan follows it. Rule 782: a milestone that the repository of the twin lacks is such a
        change, and its write is kept back. What stays local is named once the pair is committed, whoever carries
        its writes, since the sync base committed here takes in an assignee that GitHub cannot assign."""
        twin = remote.address if writes_field else str(local.twin)
        if writes_field:
            try:
                self.store.write_twin(local.key, None, twin)
            except (Skipped, common.Refused) as refused:
                self.db.note(step_id, "answered", str(refused), github=twin, run=self.numbered())
                return
        put = self.joined(step_id, remote, twin)
        if put is None:
            return
        base: dict[str, Base] = dict(put[0])
        writes: list[Step] = []
        merges: dict[str, Merged] = {}
        values = local.values or {}
        kept_back = False
        for attribute in syncplan.VALUED:
            if attribute in self.config.fields and attribute in values and attribute in remote.values:
                held, vmap = remote.values[attribute], maps.get(attribute)
                merged = syncvalues.merge(attribute, values[attribute], held, None, vmap, confirm=False, merger=syncstores.merge_texts)
                if merged.outcome == "conflict":
                    made = as_made(attribute, held, vmap)
                    merged = syncvalues.merge(attribute, values[attribute], held, made, vmap, confirm=False, merger=syncstores.merge_texts, taken=Taken("local", None))
                    if made is not None:
                        base[attribute] = made
                merges[attribute] = merged
                if merged.outcome == "push" and attribute == "milestone" and self.sides.checks.lacks(remote, values[attribute]):
                    kept_back = True
                elif merged.outcome == "push":
                    writes.append(Step("write-github", local.key, remote.address, attribute, syncvalues.form(attribute, held), merged.github, None, merged.base))
                elif merged.base is not None:
                    base[attribute] = merged.base
        pair = Paired(local, remote, Cached(local.key, twin, base, None))
        with self.db.transaction():
            self.db.note(step_id, "done", local=local.key, github=twin, run=self.numbered())
            self.db.keep_pair(self.store.key, pair.cached)
            self.db.keep_remote(remote, tag)
        self.expected[local.key] = twin
        self.pairs[local.key] = pair.cached
        self.wrote = True
        if carries:
            pair.planned = {str(step.attribute): 1 for step in writes}
            for step in writes:
                self.write(pair, step)
        self.stay_local(pair, merges, kept_back)
        if put[1] is not None:
            step = Step("put-in", local.key, remote.address, "projects", False, True, self.config.github_project, None)
            self.fail(self.begin(step), step, put[1], True, False)

    def create_local(self, world: World, remote: Remote, where: str) -> None:
        """Rules 740 and 748: creates the local issue of an issue on GitHub, with its twin field at once, in the
        product or at the path that its step of the plan names, and commits its pair with the entry that says so.
        A create that the local issue store refuses has failed, and the next sync run plans it again."""
        repo = syncplan.repository(remote.address)
        maps = world.maps.get(repo, {})
        values = arriving(self.config, remote, maps, self.github.lists.get(repo))
        step = Step("create-local", None, remote.address, None, None, values, where, None)
        step_id = self.begin(step)
        try:
            key = self.store.create(values, remote.address, where)
        except (Skipped, common.Refused) as refused:
            self.db.note(step_id, "failed", str(refused))
            return
        base = {syncplan.projects_key(self.config): Base(True, True)} if self.config.root == "project" and "projects" in self.config.fields else {}
        for attribute in syncplan.VALUED:
            if attribute in self.config.fields and attribute in values and attribute in remote.values:
                merged = syncvalues.merge(attribute, values[attribute], remote.values[attribute], None, maps.get(attribute), confirm=False, merger=syncstores.merge_texts)
                if merged.base is not None:
                    base[attribute] = merged.base
        with self.db.transaction():
            self.db.note(step_id, "done", local=key)
            self.db.keep_pair(self.store.key, Cached(key, remote.address, base, None))
        self.expected[key] = remote.address
        self.pairs[key] = Cached(key, remote.address, base, None)
        self.wrote = True

    # The pairs.

    def merge(self, look: Look, local: Local, steps: list[Step]) -> None:
        """Rules 732, 738, 741 and 746: carries out the steps of one pair. The twin field is read again first, and a
        pair whose field changed is skipped. Before a write to GitHub the twin is read again by its number, with the
        tag of its last read: where it changed, the pair is merged again; where it moved, it is followed; and where
        it is gone or cannot be read, the pair is left alone. After a yes at the terminal the twin is read again
        before any step of its pair, a local write among them, and a pair whose twin changed is skipped, since the
        plan the user agreed to did not hold that merge. Then the sync bases that move without a write, which the
        merges of the pair give and no step holds, are committed, and what stays local is named. Rule 782: a
        milestone that is kept back is in no step, also in a pair that this plan found, whose steps the plan holds
        as the sync run merges the pair (`as_a_sync_run_merges`); whether it is kept back is read by the sync base
        that the pairs cache holds for the pair."""
        world, key = look.world, local.key
        merges = syncplan.merges(world, key)
        kept_back = "milestone" in merges and self.keeps_back(world, local)
        if key in self.skipped or (not steps and not moving(merges) and not kept_back) or self.changed(key):
            return
        twin = str(local.twin)
        if any(step.step != "write-local" for step in steps) or (steps and self.asked.how == "terminal"):
            found = self.read_again(look, local, world.remotes[twin])
            if found is None:
                return
            if found != world.remotes[twin]:
                repo = syncplan.repository(found.address)
                try:
                    maps = world.maps if repo in world.maps else {**world.maps, repo: self.sides.maps(repo)}
                except (Passing, Refusal) as unread:
                    self.skip(key, f"the issue statuses of {repo}, where its twin is now, cannot be read: {unread}")
                    return
                world, merges, steps = self.merged_again(replace(world, remotes={**world.remotes, twin: found}, maps=maps), local, found)
                kept_back = "milestone" in merges and self.keeps_back(world, local)
        remote = world.remotes[twin]
        cached = self.pairs.get(key) or Cached(key, twin, {}, None)
        pair = Paired(local, remote, cached)
        for step in steps:
            if step.attribute is not None:
                pair.planned[step.attribute] = pair.planned.get(step.attribute, 0) + 1
        for step in steps:
            if key in self.skipped:
                return
            if step.step == "follow":
                if not self.follow(pair, step):
                    return
            else:
                self.write(pair, step)
        moved = moving(merges)
        if any(pair.cached.base.get(attribute) != base for attribute, base in moved.items()):
            pair.cached = replace(pair.cached, base={**pair.cached.base, **moved})
            self.db.keep_pair(self.store.key, pair.cached)
            self.pairs[key] = pair.cached
        self.stay_local(pair, merges, kept_back)

    def merged_again(self, world: World, local: Local, remote: Remote) -> tuple[World, dict[str, Merged], list[Step]]:
        """One pair merged again with its twin as given, by the pair that the pairs cache holds now, as a sync run
        merges it (`taking_part`): the World of that pair alone, its merges and its steps. The open items that these
        merges leave take the place of those the plan held for the pair."""
        key = local.key
        pair = taking_part(self.pairs.get(key) or Cached(key, str(local.twin), {}, None), local, remote, world.maps, world.taken, self.sides.checks)
        world, merges, steps, self.remerged[key] = merged_alone(world, pair, remote.address)
        return world, merges, list(steps)

    def read_again(self, look: Look, local: Local, known: Remote) -> Remote | None:
        """Rules 688 to 690 and 746: the twin of a pair as GitHub holds it just before the steps of the pair are
        taken, read by its number with the tag of its last read; None where the pair is left alone: its twin is
        gone, which the sync log names, or cannot be read, or changed after the user agreed to a plan at the
        terminal."""
        key, twin = local.key, str(local.twin)
        try:
            read = attempt(lambda: self.github.issue(known.address, look.tags.get(known.address)))
        except Passing as passing:
            self.skip(key, f"its twin could not be read before its pair was written: {passing.answer}")
            return None
        if read.kind == "same":
            return known
        if read.issue is None:
            forget(self.db, known.address)
            self.arisen.append(syncplan.item("gone" if read.kind == "gone" else "failure", key, twin))
            return None
        if read.kind == "moved":
            forget(self.db, known.address)
        self.db.keep_remote(read.issue, read.etag)
        look.tags[read.issue.address] = read.etag
        if read.issue.address == known.address and read.issue.values == known.values:
            return known
        if self.asked.how == "terminal":
            self.skip(key, "its twin changed on GitHub after the plan was made")
            return None
        return read.issue

    def follow(self, pair: Paired, step: Step) -> bool:
        """Rule 688: follows a twin that moved to another repository: the twin field of the local issue takes the
        new place, and the pair is committed with it. The place it left is then taken out of what the database holds
        of GitHub, where a look that knew the twin again by its node id, among the issues of a repository or the
        items of a GitHub Project, had left it until the field followed."""
        key = pair.local.key
        step_id = self.begin(step)
        try:
            self.store.write_twin(key, str(step.before), str(step.after))
        except Skipped as skipped:
            self.db.note(step_id, "failed", str(skipped))
            self.skip(key, f"it changed while the sync run went: {skipped}")
            return False
        except common.Refused as refused:
            self.db.note(step_id, "failed", str(refused))
            return False
        pair.cached = replace(pair.cached, twin=str(step.after))
        with self.db.transaction():
            self.db.note(step_id, "done")
            self.db.keep_pair(self.store.key, pair.cached)
            forget(self.db, str(step.before))
        self.expected[key], self.pairs[key], self.wrote = str(step.after), pair.cached, True
        return True

    def send(self, pair: Paired, step: Step) -> object:
        """Rules 695 and 696: one sync attribute written to a twin, where it is; answers the value GitHub holds
        after, read from its answer. A title and a text go as an update of the issue. A state goes as the issue
        status by its id, which is then read back by the number of the issue, and as open or closed with a reason
        only where the repository has no issue statuses. Labels and assignees go as additions and removals. Rule 782:
        a milestone goes by the number that the repository gives its title, and none by null.

        An issue status is written by the node id of the issue, which GitHub takes wherever the issue is. So where
        the read back answers the twin at another place, the twin moved before that write: it is taken out of what
        the database holds of GitHub, and the value it holds at its new place is the answer. Where it cannot be
        read there, whether it holds the issue status is not known, and the write is refused with the 301 of that
        read."""
        address, attribute, after = str(step.github), step.attribute, step.after
        if attribute == "title":
            return self.github.update(address, {"title": after}).values["title"]
        if attribute == "text":
            return self.github.update(address, {"body": after}).values["text"]
        if attribute == "labels":
            before, wanted = syncvalues.set_form(step.before), syncvalues.set_form(after)
            held = before
            if wanted - before:
                held = self.github.add_labels(address, sorted(wanted - before))
            for label in sorted(before - wanted):
                held = self.github.remove_label(address, label)
            return held
        if attribute == "assignees":
            before, wanted = syncvalues.set_form(step.before), syncvalues.set_form(after)
            held = before
            if wanted - before:
                held = self.github.add_assignees(address, sorted(wanted - before))
            if before - wanted:
                held = self.github.remove_assignees(address, sorted(before - wanted))
            return held
        if attribute == "milestone":
            number = None if after is None else self.sides.checks.number(self.github, syncplan.repository(address), str(after))
            return self.github.update(address, {"milestone": number}).values["milestone"]
        if attribute != "state":
            raise Refusal(422, f"this version of CoDuck writes no {attribute} to GitHub")
        if after in syncvalues.PLAIN:
            word, _, reason = str(after).partition(":")
            return self.github.update(address, {"state": word} | ({"state_reason": reason} if reason else {})).values["state"]
        try:
            self.github.set_status(pair.remote.node_id, str(after))
        except Refusal:
            # Rule 679: a write by an id that GitHub refuses may name an issue status that is no more.
            repo = syncplan.repository(address)
            self.db.keep_statuses(repo, attempt(lambda: self.github.statuses(repo)))
            raise
        read = self.github.issue(address, None)
        if read.kind == "moved":
            forget(self.db, address)
            pair.moved = True
            if read.issue is None:
                raise Refusal(301, f"{unread(read)} after its issue status was written")
        if read.issue is None:
            raise Refusal(read.status or 410, read.answer or f"the twin is {read.kind} after its issue status was written")
        return read.issue.values["state"]

    def write(self, pair: Paired, step: Step) -> bool:
        """Rules 741, 744, 745 and 747: one write of a sync attribute, to GitHub or to the local issue. The first
        entry of the step is committed before the write. The value read back, from GitHub's answer or from the local
        issue store, is compared with what was sent, and a step whose answer holds another value has failed. A
        failure that goes away is tried again, and then leaves the step open, for a later round of this sync run
        or for the next sync run; one that stays is kept until a side changes. A later round takes an open step up
        only where it writes the value of that step over the value of that step: a write of another value is a step
        of its own, and the next sync run ends the one that stayed open. A twin that GitHub answers at another place
        moved after it was read, and is taken out of what the database holds of GitHub, so that the next look reads
        it by its number and follows it. An update of such a twin wrote nothing: its step has failed, which is no
        failure that stays. An issue status reached it, since it goes by the node id of the issue: its step is done
        where the twin holds that issue status at its new place, as any value read back, and the database is not
        given the twin again at the place it left. The sync base of the sync attribute moves once every write of it
        in this sync run is done, in the transaction of the entry that says so; a text that was merged by lines is
        marked there, `merged`, whether the merge was written to both sides or to one, and a choice of the user for
        the sync attribute is over with that (rule 759). Rule 812: an answer of GitHub is compared with what was
        sent through `syncvalues.as_sent`, by which a label or a login that GitHub answers in another case is the
        one that was sent, and the twin is kept in the spelling of GitHub."""
        key, attribute = pair.local.key, str(step.attribute)
        to_github = step.step == "write-github"
        forms = (syncvalues.described(attribute, (pair.local.values or {}).get(attribute)), syncvalues.described(attribute, pair.remote.values.get(attribute)))
        merge_noted(self, pair, step)
        said = (kept_form(attribute, step.before), kept_form(attribute, step.after))
        left_open = self.unanswered.pop((key, step.step, attribute), None)
        step_id = left_open[0] if left_open is not None and left_open[1:] == said else self.begin(step)
        try:
            back = attempt(lambda: self.send(pair, step)) if to_github else self.store.write(key, attribute, step.before, step.after)
        except Passing as passing:
            self.db.note(step_id, "begun", passing.answer)
            self.unanswered[(key, step.step, attribute)] = (step_id, *said)
            return False
        except Refusal as refusal:
            answer = f"GitHub answered {refusal.status}: {refusal.answer}"
            if refusal.status == 301:
                forget(self.db, pair.remote.address)
                self.db.note(step_id, "failed", answer)
            else:
                self.fail(step_id, step, answer, *forms)
            return False
        except Skipped as skipped:
            self.db.note(step_id, "failed", str(skipped))
            self.skip(key, f"it changed while the sync run went: {skipped}")
            return False
        except gh.NoLogin:
            # Rule 827: a gh without a login refuses the sync run, and is no refusal of the local issue store.
            raise
        except common.Refused as refused:
            self.fail(step_id, step, str(refused), *forms)
            return False
        self.wrote = True
        if not (syncvalues.as_sent(attribute, step.after, back) if to_github else syncvalues.form(attribute, back) == syncvalues.form(attribute, step.after)):
            self.fail(step_id, step, f"{'GitHub' if to_github else 'the local issue'} holds another {attribute} than was sent: {json.dumps(syncvalues.described(attribute, back))}", *forms)
            return False
        pair.done[attribute] = pair.done.get(attribute, 0) + 1
        if to_github:
            pair.remote = replace(pair.remote, values={**pair.remote.values, attribute: back})
        with self.db.transaction():
            self.db.note(step_id, "done")
            if to_github and not pair.moved:
                self.db.keep_remote(pair.remote, None)
            if pair.done[attribute] == pair.planned.get(attribute, 1) and step.base is not None:
                pair.cached = replace(pair.cached, base={**pair.cached.base, attribute: step.base})
                self.db.keep_pair(self.store.key, pair.cached)
                if step.merged_text is not None:
                    self.begin(Step("merged", key, step.github, attribute, None, None, None, None), "done")
                choice_written(self, pair, step)
        self.pairs[key] = pair.cached
        return True

    def keeps_back(self, world: World, local: Local) -> bool:
        """Rule 782: whether this sync run keeps back the milestone of a local issue, by the sync base that the
        pairs cache holds for its pair."""
        remote, cached = world.remotes.get(str(local.twin)), self.pairs.get(local.key)
        if remote is None or local.values is None:
            return False
        return self.sides.checks.keeps_back(remote, local.values, {} if cached is None else cached.base, world.maps, world.taken.get((local.key, "milestone")))

    def stay_local(self, pair: Paired, merges: Mapping[str, Merged], kept_back: bool) -> None:
        """Rules 781 and 782: names in the sync log what of a local issue GitHub cannot take in the repository of
        its twin and stays local, once, and again only after it changed. Of the assignees those among the values
        without a counterpart that the merge of the pair named, once the sync base of the pair holds what that
        merge left: a merge names such a value as its sync base takes it in. The milestone where its write was kept
        back: the sync base takes no such milestone in, so it is named unless the last entry of the sync log about
        the milestone of the local issue, a write of it or what stays local, names this one as staying local."""
        key, address = pair.local.key, pair.remote.address
        people = merges.get("assignees")
        if people is not None and people.base is not None and pair.cached.base.get("assignees") == people.base:
            stays = frozenset(people.unmapped) & self.sides.checks.lacking.get((syncplan.repository(address), "assignees"), frozenset())
            if stays:
                self.begin(Step(STAYS, key, address, "assignees", stays, None, None, None), "done")
        milestone = (pair.local.values or {}).get("milestone")
        if kept_back:
            last = self.db.connection.execute(
                "SELECT step, before FROM log WHERE config = ? AND local = ? AND attribute = 'milestone' AND result = 'done' AND step IN (?, 'write-github', 'write-local') ORDER BY seq DESC LIMIT 1",
                (self.name, key, STAYS),
            ).fetchone()
            if last is None or last["step"] != STAYS or json.loads(last["before"]) != kept_form("milestone", milestone):
                self.begin(Step(STAYS, key, address, "milestone", milestone, None, None, None), "done")

    # The project of a project sync.

    def set_member(self, node_id: str, inside: bool, new: bool = False) -> None:
        """Rules 745 and 773: makes the issue of the node id an item of the GitHub Project of the sync config, or
        takes it out. An issue that the GitHub Project holds no item of is added, one whose item is archived has
        that item restored, and one that is to be out has its item archived: nothing is deleted. An issue that is
        as asked already is sent nothing, and neither is the twin of a new pair, `new`, that the GitHub Project
        holds an item of, whether archived or not. The items of the issue are read before the write and again after
        it, and where GitHub then holds another than was sent, the write has failed."""
        project = project_id(self.sides, str(self.config.github_project))
        item = self.github.items_of(node_id).get(project)
        if (item is not None and not item.archived) == inside or (new and item is not None):
            return
        if item is None:
            self.github.add_item(project, node_id)
        elif inside:
            self.github.unarchive_item(project, item.id)
        else:
            self.github.archive_item(project, item.id)
        after = self.github.items_of(node_id).get(project)
        if (after is not None and not after.archived) != inside:
            raise Refusal(422, f"the GitHub Project holds {'no item' if inside else 'an item'} of the issue after the request that {'put it in' if inside else 'took it out'}")

    def joined(self, step_id: int, remote: Remote, twin: str) -> tuple[dict[str, Base], str | None] | None:
        """Rule 774: puts the new twin of a project sync into its GitHub Project, by a request of its own, where the
        GitHub Project holds no item of it yet, once the twin field of its local issue is written and before its
        pair is committed. An item that is there is left as it is: one that a colleague archived since an earlier
        sync run began the create is not restored, and the plan that follows reads the twin as taken out and takes
        the local issue out too (rule 765). Answers the sync base of projects that the pair then has, both in, and
        with it GitHub's answer where GitHub refused the request, for which the create is committed all the same
        and the refusal is a step of its own that failed; None where the request got no answer, so that the create
        stays open, with the twin as the twin field names it, and the next sync run finishes it. A product sync puts
        a twin into no project."""
        if self.config.root != "project":
            return {}, None
        try:
            attempt(lambda: self.set_member(remote.node_id, True, new=True))
        except Passing as passing:
            self.db.note(step_id, "answered", f"the twin is not in the GitHub Project yet: {passing.answer}", github=twin, run=self.numbered())
            return None
        except Refusal as refusal:
            return {}, f"GitHub answered {refusal.status}: {refusal.answer}"
        return ({syncplan.projects_key(self.config): Base(True, True)} if "projects" in self.config.fields else {}), None

    def settled(self, step_id: int, key: str, twin: str, moved: str | None, inside: bool, base: Base | None, run: int | None = None) -> None:
        """Rule 776: commits a step of the project that is done: in one transaction the entry that says so and the
        pair, with the sync base of projects that the step leaves, kept under the two projects of the sync config; a
        file that was moved is then paired under its new path, with the path it had outside the archive."""
        now = key if moved is None else moved
        pairs = {pair.local: pair for pair in self.db.pairs(self.store.key)}
        held = pairs.get(key) or pairs.get(now) or Cached(key, twin, {}, None)
        came = held.archived_from if moved is None else None if inside else key
        pair = Cached(now, held.twin, {**held.base, **({} if base is None else {syncplan.projects_key(self.config): base})}, came)
        with self.db.transaction():
            self.db.note(step_id, "done", local=now, run=run)
            if now != key:
                self.db.drop_pair(self.store.key, key)
            self.db.keep_pair(self.store.key, pair)
        self.pairs.pop(key, None)
        self.pairs[now] = pair
        if key in self.expected:
            self.expected[now] = self.expected.pop(key)

    def member(self, world: World, local: Local, step: Step) -> None:
        """Rules 765, 766 and 773: one step that puts an issue into the project of a project sync or takes it out:
        its twin, in the GitHub Project, or the local issue, on the board of the project in CoDuck or, for a file,
        by a move into the archive or back out of it. The first entry of the step is committed before the write.
        What the side holds after is read back, and a step after which it holds another than was sent has failed.
        A failure that goes away leaves the step open, and one that stays is kept until a side changes. An open step
        is taken up, by a later round or from an earlier sync run, only where this step writes what that one was
        to write, as a write of a sync attribute is. Each entry written here holds this sync run, also for a step
        of an earlier sync run that got no entry of this one where its lookup failed as before (`unfinished`)."""
        key, inside = local.key, bool(step.after)
        run = self.numbered()
        remote = world.remotes[str(local.twin)]
        to_github = step.where == self.config.github_project
        forms = (inside == to_github, inside != to_github)
        said = (kept_form("projects", step.before), kept_form("projects", step.after))
        left_open = self.unanswered.pop((key, step.step, "projects"), None)
        step_id = left_open[0] if left_open is not None and left_open[1:] == said else self.begin(step)
        try:
            if to_github:
                attempt(lambda: self.set_member(remote.node_id, inside))
            elif self.store.put(key, inside, str(step.where) if step.step == "move" else None) != inside:
                raise common.Refused(f"the local issue is {'not in' if inside else 'still in'} the project after the write that {'put it in' if inside else 'took it out'}")
        except Passing as passing:
            self.db.note(step_id, "begun", passing.answer, run=run)
            self.unanswered[(key, step.step, "projects")] = (step_id, *said)
            return
        except Refusal as refusal:
            self.fail(step_id, step, f"GitHub answered {refusal.status}: {refusal.answer}", *forms)
            return
        except Skipped as skipped:
            self.db.note(step_id, "failed", str(skipped), run=run)
            self.skip(key, f"it changed while the sync run went: {skipped}")
            return
        except common.Refused as refused:
            self.fail(step_id, step, str(refused), *forms)
            return
        self.wrote = True
        self.settled(step_id, key, str(local.twin), str(step.where) if step.step == "move" else None, inside, step.base, run)

    def membership(self, look: Look, plan: Plan) -> None:
        """Rules 765 to 770: carries out the steps of the plan that keep an issue in or out of the project of a
        project sync, pair by pair, a pair whose twin field changed being skipped; and then commits the sync bases
        of projects that move without a write: of a pair whose two issues are both in the project, and of one whose
        two issues both left it."""
        world = look.world
        by_key = {local.key: local for local in world.locals}
        for step in plan.steps:
            if step.step in syncplan.MEMBERSHIP and not self.changed(str(step.local)):
                self.member(world, by_key[str(step.local)], step)
        slot = syncplan.projects_key(self.config)
        for key, merged in syncplan.membership(world, plan.reading, plan.sets).items():
            held = self.pairs.get(key)
            if merged.outcome in WRITTEN or merged.base is None or held is None or held.base.get(slot) == merged.base or self.changed(key):
                continue
            self.pairs[key] = replace(held, base={**held.base, slot: merged.base})
            self.db.keep_pair(self.store.key, self.pairs[key])

    def finish_memberships(self) -> None:
        """Rules 742 and 776: finishes the steps of the project that an earlier sync run of this sync config began
        and did not complete, before anything is planned: it reads whether the twin is an item of the GitHub
        Project, whether the issue stands on the board, or whether the file is still at the path it had, takes the
        step where that is not yet as its first entry says, once, and commits the pair with what both sides then
        hold, so that what changed since is carried by the plan that follows. The twin field is the truth here too:
        a step whose local issue is gone, or names another twin than the step by now, is not taken and has failed,
        as a create of such an issue has, and so has one whose twin cannot be read any more. A step whose request
        gets no answer could not be finished (`unfinished`, rule 824) and stays open, for the plan of this sync run,
        which takes it up under its number, or for the next sync run. Each entry written for such a step holds this
        sync run, the one that says it got no answer among them, so that the report of this sync run names a step it
        finished among what was written, one that it left open as a failure, and one that it ended as failed not at
        all, since the plan takes up anew what is left of that one (`syncplan.report_json`)."""
        steps = [step for step in self.db.open_steps(self.name) if step[0]["step"] in syncplan.MEMBERSHIP]
        if not steps:
            return
        run = self.numbered()
        locals_ = {local.key: local for local in self.store.read()}
        for step in steps:
            first = step[0]
            step_id, key, twin, inside, where = int(first["step_id"]), str(first["local"]), str(first["github"]), bool(first["after"]), str(first["where"])
            moved = where if first["step"] == "move" else None
            local = locals_.get(key) or (None if moved is None else locals_.get(moved))
            if local is None or local.twin != twin:
                self.db.note(step_id, "failed", f"{CUT_OFF}, and its local issue is gone or names another twin by now", run=run)
                continue
            node: str | None = None
            try:
                if moved is not None:
                    now = inside if local.key != key else not inside
                elif where == self.config.github_project:
                    held = self.db.remote(twin)
                    read = None if held is not None else attempt(lambda twin=twin: self.github.issue(twin, None))
                    node = held["node_id"] if held is not None else None if read is None or read.issue is None else read.issue.node_id
                    if node is None:
                        self.db.note(step_id, "failed", f"{CUT_OFF}, and its twin cannot be read any more", run=run)
                        continue
                    item = attempt(lambda node=node: self.github.items_of(node)).get(project_id(self.sides, where))
                    now = item is not None and not item.archived
                else:
                    now = where in local.boards
                if syncplan.recovery(step, None, now, time.time(), DOUBT_SECONDS) == "redo":
                    if node is not None:
                        attempt(lambda node=node, inside=inside: self.set_member(node, inside))
                    else:
                        self.store.put(key, inside, moved)
            except Passing as passing:
                self.unfinished(step, passing.answer)
                self.unanswered[(key, str(first["step"]), "projects")] = (step_id, first["before"], first["after"])
                continue
            except (Refusal, Skipped, common.Refused) as failure:
                self.db.note(step_id, "failed", f"{CUT_OFF}, and it cannot be made now: {failure}", run=run)
                continue
            self.settled(step_id, key, twin, moved, inside, Base(inside, inside), run)

    # The comments.

    def converse(self, world: World, plan: Plan) -> None:
        """Rules 792 to 799: carries out the steps of the comments, pair by pair, for each pair its posts, then what
        it brings in, then the edits it follows. A step that fails ends by itself, but for a post: once one failed
        or stayed open, the messages behind it wait for the next sync run, so that the comments keep the order of
        the thread. A thread of which a post is open has no step in the plan, whichever sync config began that post,
        since it may have been made (`World.held`). Once every step of a pair is done, the database keeps the update
        time of the twin at which its comments were read, so that they are read again only once the twin changed."""
        store = self.store
        if not isinstance(store, CoduckStore):
            return
        steps: dict[str, list[Step]] = {}
        for step in plan.steps:
            if step.step in COMMENTS:
                steps.setdefault(str(step.local), []).append(step)
        by_key = {local.key: local for local in world.locals}
        for key in sorted(plan.sets.paired, key=syncplan.order):
            twin, todo = str(by_key[key].twin), steps.get(key, [])
            if (not todo and twin not in world.comments) or key in self.skipped or (todo and self.changed(key)):
                continue
            posting, waiting = True, {}
            if any(step.step == "post" for step in todo):
                thread = store.thread(key)
                waiting = {message.id: message for message in (() if thread is None else thread.messages) if message.comment is None}
            done = True
            for step in todo:
                if step.step == "post":
                    posting = posting and self.post(store, step, waiting.get(str(step.before)))
                    done = done and posting
                else:
                    done = self.arrive(store, step, world.comments[twin]) and done
            if done and twin in world.comments:
                self.db.keep_read(self.name, comments_of(world.remotes[twin].address), world.remotes[twin].updated, None)

    def post(self, store: CoduckStore, step: Step, message: Message | None) -> bool:
        """Rules 792, 794, 796 and 799: one message posted to the twin, with its text as it is, once; answers whether
        the step is done. A message that holds an address by now, as one that another machine posted meanwhile, is
        not posted. The first entry of the step is committed before the request. A post that got no answer is not
        sent again: its step stays open, and the next sync run looks its comment up. A post that GitHub refused is a
        failure that stays, kept with the id of its message, but for one that GitHub answers at another place, a
        `Refusal` of 301: the twin moved after it was read and no comment was made, so the step has failed, which is
        no failure that stays, and the twin is taken out of what the database holds of GitHub, so that the next look
        reads it by its number and follows it, as after a write that is answered so (rule 688). Once GitHub took
        the post, the second entry holds the address of the comment, which is then written into the message. The
        answer is compared with the text that was sent, as every answer is (rule 745), but a post whose answer holds
        another text has not failed: the comment is there, and a step that failed would have it posted again. Its
        last entry says that GitHub keeps another text, which the message takes as an edit once the comments of the
        twin are read."""
        if message is None:
            return True
        step_id = self.begin(step)
        try:
            made = self.github.post(str(step.github), message.body)
        except Passing as passing:
            self.db.note(step_id, "begun", passing.answer)
            return False
        except Refusal as refusal:
            answer = f"GitHub answered {refusal.status}: {refusal.answer}"
            if refusal.status == 301:
                forget(self.db, str(step.github))
                self.db.note(step_id, "failed", answer)
            else:
                self.fail(step_id, step, answer, message.id, None)
            return False
        self.wrote = True
        self.db.note(step_id, "answered", after=made.address)
        try:
            store.posted(str(step.local), message.id, made.address)
        except common.Refused as refused:
            self.db.note(step_id, "answered", str(refused))
            return False
        self.db.note(step_id, "done", None if made.body == message.body else OTHER_TEXT)
        return True

    def arrive(self, store: CoduckStore, step: Step, comments: Sequence[syncplan.Comment]) -> bool:
        """Rules 793, 795 and 799: one comment of the twin brought in as a message, or the edit of one written
        into its message, from the comments that the look read; answers whether the step is done. The first entry
        of the step is committed before the write, and the last one of a comment brought in names its message; that
        of an edit keeps the address of its comment."""
        comment = next(one for one in comments if one.address == (step.before if step.step == "receive" else step.after))
        step_id = self.begin(step)
        try:
            message = store.receive(str(step.local), comment) if step.step == "receive" else store.edited(str(step.local), str(step.before), comment.body)
        except common.Refused as refused:
            self.db.note(step_id, "failed", str(refused))
            return False
        self.wrote = True
        self.db.note(step_id, "done", after=step.after if message is None else message)
        return True

    # The end.

    def ended(self, status: int) -> None:
        with self.db.transaction() as connection:
            connection.execute("UPDATE runs SET ended = ?, status = ? WHERE run = ?", (common.now(), status, self.numbered()))

    def report(self, plan: Plan) -> int:
        """Rules 730, 751 and 755: ends a sync run that carried a plan out: the open items it leaves are kept, with
        an entry of the sync log for each conflict, merged text that waits and twin that is gone which arose in it,
        the choices of the user that have nothing left to settle are dropped, and the report is made and printed
        (`told`)."""
        had = {(item["kind"], item["local"], item["github"], item["attribute"]) for item in self.db.open_items(self.name)}
        items = [item for item in plan.open_items if item["local"] not in self.remerged or item["kind"] not in syncplan.OPEN]
        for item in (*(one for found in self.remerged.values() for one in found), *self.arisen):
            if item not in items:
                items.append(item)
        for item in items:
            if item["kind"] in ("conflict", "waits", "gone") and (item["kind"], item["local"], item["github"], item["attribute"]) not in had:
                self.begin(Step(item["kind"], item["local"], item["github"], item["attribute"], None, None, None, None), "done")
        with self.db.transaction():
            self.db.keep_open_items(self.name, items)
            choices_dropped(self, plan)
        return self.told(plan, items)

    def told(self, plan: Plan, items: Sequence[Mapping]) -> int:
        """Rules 730, 751 and 756: the end of every sync run that ends with a report, with the plan it carried out,
        or for one that planned nothing a plan of no step that holds the local issues as they are, and the open
        items it leaves: the folder of open items is written anew, and the report is made from the entries of the
        sync log of this sync run and printed. The sync run ends with 0 where nothing is left, and with 3 where an
        open item remains, a step failed or stayed open, an issue was skipped, or creates are left for a later sync
        run, those among them that a watch held back (rule 785). Rule 824: it ends with 1 where it could not finish
        an open step of an earlier sync run and that step is open still, which the report names among its failures,
        by the last entry of the step where this sync run added none (`unfinished`)."""
        run = self.numbered()
        entries = [entry for entry in self.db.log(self.name, self.began) if entry["run"] == run]
        folder = folder_written(self, plan, items, entries)
        left = replace(plan, open_items=tuple(self.db.open_items(self.name)))
        # Rule 824: a step that could not be finished for the cause its last entry names got no entry of this sync run.
        noted = {entry["step_id"] for entry in entries}
        still = {int(step[0]["step_id"]) for step in self.db.open_steps(self.name)}.intersection(self.stuck)
        report = syncplan.report_json(self.name, run, 0, [*entries, *(dict(last) for step_id, last in self.stuck.items() if step_id in still and step_id not in noted)], left, folder)
        report = syncplan.in_names(report, names_by_repository(self.github))
        report["status"] = 1 if still else 3 if syncplan.left_over(report) or self.held_back else 0
        self.ended(report["status"])
        if self.json_out:
            self.out.write(printed(report))
        else:
            self.out.write("".join(f"{line}\n" for line in syncplan.report_lines(report, status_names(self.github))))
        return report["status"]


def run(name: str, asked: Asked, json_out: bool, out: TextIO) -> int:
    """Rules 730 and 731: one sync run of the sync config NAME; answers 0 where nothing is left and 3 where
    something is, and 1 where it could not finish an open step of an earlier sync run (rule 824). It is refused for
    a sync config for CoDuck while another state repository is current, before anything else; where the product or
    the project that the sync config names is gone, or the folder its pattern starts from; while another sync run
    goes on this machine; and where gh cannot reach GitHub or the repository."""
    row, config = at_home(name)
    with syncdb.lock(False):
        return Run(sides_of(name, row, config), asked, json_out, out).go()


# What GitHub can take of the assignees and the milestone of a local issue.


def may_send(config: Config, locals_: Iterable[Local]) -> dict[str, frozenset[str]]:
    """The local assignees and the local milestones that a sync run may send to GitHub, by sync attribute: those of
    each local issue that has a twin or is in the sync set of the sync config, and so may get one."""
    held = [local.values for local in locals_ if local.values is not None and (local.twin is not None or syncplan.selected_locally(config, local))]
    return {
        "assignees": frozenset(name for values in held for name in syncvalues.set_form(values.get("assignees"))),
        "milestone": frozenset(str(values["milestone"]) for values in held if values.get("milestone") is not None),
    }


def as_github_spells(vmap: ValueMap, spellings: Mapping[str, str]) -> ValueMap:
    """Rule 841: the attribute value mapping of assignees in which each local name given is written to GitHub as
    the login given for it, the spelling GitHub holds of the login that the mapping wrote it as: a row that names
    that login holds it in that spelling, and a login that no row named gets a row of its own before the others,
    which holds the spelling of GitHub on both sides. Nothing else changes: a login is compared without regard to
    case, so the local side keeps its own spelling, and the login on GitHub means what it meant and arrives as
    GitHub spells it, whatever case the local issues of the sync run write it in."""
    held = {syncconfig.folded("assignees", login): login for login in spellings.values()}
    rows = tuple(Row(row.local, tuple(held.get(syncconfig.folded("assignees", login), login) for login in row.github)) for row in vmap.rows)
    alone = {syncconfig.folded("assignees", login): Row((login,), (login,)) for name, login in spellings.items() if not vmap.named(name)}
    return replace(vmap, rows=(*alone.values(), *rows)) if spellings else vmap


def without(vmap: ValueMap, values: Sequence[str]) -> ValueMap:
    """The attribute value mapping in which each of the local values given has no counterpart on GitHub, so that it
    is never written there: a row of that value alone stands before every other row. What GitHub holds is read as
    before: a value that no row named keeps the row of its own name behind that one."""
    alone = tuple(Row((value,), ()) for value in values)
    named = tuple(Row((value,), (value,)) for value in values if not vmap.named(value))
    return replace(vmap, rows=(*alone, *named, *vmap.rows)) if values else vmap


def carried(config: Config, values: Mapping[str, object], maps: Mapping[str, ValueMap], to_github: bool) -> dict[str, object]:
    """The assignees and the milestone that a new issue of one side is created with, of the values its counterpart
    holds: each assignee and the milestone that has a counterpart on the side of the new issue, where the sync
    config syncs them, and else none."""

    def across(attribute: str, value: str) -> str | None:
        found = maps.get(attribute)
        return value if found is None else found.github_of(value) if to_github else found.local_of(value)

    people = (across("assignees", name) for name in sorted(syncvalues.set_form(values.get("assignees")))) if "assignees" in config.fields else ()
    milestone = values.get("milestone") if "milestone" in config.fields else None
    return {"assignees": frozenset(name for name in people if name is not None), "milestone": None if milestone is None else across("milestone", str(milestone))}


def without_what_stayed(base: Base, vmap: ValueMap) -> Base:
    """The sync base of the assignees of a pair, without each local name that it took in while GitHub could not
    assign its login and that GitHub can assign now: a name of its local half that has a counterpart, while its half
    of GitHub holds none that means the same."""
    local, github = syncvalues.set_form(base.local), syncvalues.set_form(base.github)
    kept = frozenset(value for value in local if vmap.github_of(value) is None or any(vmap.same(value, other) for other in github))
    return base if kept == local else Base(kept, base.github)


def taking_part(pair: Cached, local: Local | None, remote: Remote, maps: Mapping[str, Mapping[str, ValueMap]], taken: Mapping[tuple[str, str], Taken], checks: Checks) -> Cached:
    """Rules 781 and 782: a pair of the pairs cache as a sync run merges it with its local issue and its twin as
    GitHub holds it, by the attribute value mappings of each repository and the choices of the user.

    An assignee that stayed local is in the sync base of its pair, beside what the two sides share, so that it is
    named once and merged no more. Once GitHub can assign it, the sync base a sync run merges with holds it no
    more, so that the merge reads it as a name that the local issue gained since, and writes it to the twin.

    A milestone is one value, so its sync base cannot hold one that stays local beside what the two sides last
    shared: the pairs cache keeps the latter. While a sync run keeps a milestone back, the sync base it merges with
    holds what the two sides hold now, so that the merge reads no change: it plans no write, and leaves no conflict
    in a pair that has no sync base of its milestone. Once the repository has the milestone, the merge goes by the
    sync base as the pairs cache holds it: it writes the milestone to the twin, or finds a conflict where GitHub
    changed the milestone of the twin meanwhile or the pair has no sync base of it."""
    of_repo = maps.get(syncplan.repository(remote.address), {})
    base = dict(pair.base)
    if "assignees" in base and "assignees" in of_repo:
        base["assignees"] = without_what_stayed(base["assignees"], of_repo["assignees"])
    if local is not None and local.values is not None and checks.keeps_back(remote, local.values, pair.base, maps, taken.get((local.key, "milestone"))):
        base["milestone"] = Base(syncvalues.form("milestone", local.values["milestone"]), syncvalues.form("milestone", remote.values["milestone"]))
    return pair if base == pair.base else replace(pair, base=base)


def as_a_sync_run_merges(plan: Plan, checks: Checks) -> Plan:
    """Rule 782: the plan with each pair that it found merged as the sync run that carries the plan out merges it.
    The World holds no pair for one that a plan finds through a twin field, so the plan merged the milestone of
    such a pair with no sync base and kept none back, while the sync run keeps back a milestone that the repository
    lacks once the pairs cache holds the pair. Where `taking_part` gives such a pair a sync base, the steps and the
    open items of its merge by that sync base take the place of those the plan holds for it, so that a plan holds
    the writes a sync run makes and the open items it leaves. That merge reads the milestone as unchanged and every
    other sync attribute as the plan did, so it holds no step and no open item that the plan lacks: of what the
    plan holds for the pair, what this merge holds too stays where it is."""
    world = plan.world
    there = {local.key: local for local in world.locals}
    steps, items = plan.steps, plan.open_items
    for key in plan.reading.unseen:
        local = there[key]
        remote = world.remotes.get(str(local.twin))
        if key not in plan.sets.paired or remote is None:
            continue
        found = Cached(key, str(local.twin), {}, None)
        pair = taking_part(found, local, remote, world.maps, world.taken, checks)
        if pair == found:
            continue
        _, _, again, left = merged_alone(world, pair, remote.address)
        steps = tuple(step for step in steps if step.local != key or step.step not in OF_A_PAIR or step in again)
        items = tuple(item for item in items if item["local"] != key or item["kind"] not in syncplan.OPEN or item in left)
    return replace(plan, steps=steps, open_items=items)


@dataclass
class Checks:
    """Rules 781 and 782: what one sync run asked GitHub before it sends an assignee or a milestone, each asked
    once, so that the next sync run asks anew: whether a login can be assigned to the issues of a repository, and
    the milestones of a repository, the number of each by its title. GitHub refuses a whole create that names a
    login it cannot assign, and a whole update that names a milestone the repository lacks, so the sync sends
    neither. `lacking` holds, by repository and sync attribute, the local values that GitHub cannot take there.
    Rule 841: `logins` holds each login asked about as GitHub spells it, None for one it cannot assign, and
    `listed` the logins that can be assigned in a repository, by `syncconfig.folded`, read only where a login was
    answered 404."""

    logins: dict[tuple[str, str], str | None] = field(default_factory=dict)
    numbers: dict[str, Mapping[str, int]] = field(default_factory=dict)
    lacking: dict[tuple[str, str], frozenset[str]] = field(default_factory=dict)
    listed: dict[str, Mapping[str, str]] = field(default_factory=dict)

    def assignable(self, github: GitHub, repo: str, login: str) -> str | None:
        """Rules 781 and 841: the login as GitHub assigns it to the issues of the repository, None where it cannot.
        GitHub answers the question whether a login can be assigned exactly in case, while its write takes any
        case. So a login that the question answers 404 for is looked up in the list of the logins that can be
        assigned there, which is read once in a sync run and only then, and one that the list holds in another
        case is given in the spelling of the list. A list that GitHub refuses holds no login."""
        if (repo, login) not in self.logins:
            if attempt(lambda: github.assignable(repo, login)):
                self.logins[(repo, login)] = login
            else:
                if repo not in self.listed:
                    try:
                        self.listed[repo] = {syncconfig.folded("assignees", one): one for one in attempt(lambda: github.assignees(repo))}
                    except Refusal:
                        self.listed[repo] = {}
                self.logins[(repo, login)] = self.listed[repo].get(syncconfig.folded("assignees", login))
        return self.logins[(repo, login)]

    def milestones(self, github: GitHub, repo: str) -> Mapping[str, int]:
        """Rule 782: the number of each milestone of the repository, by its title."""
        if repo not in self.numbers:
            self.numbers[repo] = attempt(lambda: github.milestones(repo))
        return self.numbers[repo]

    def number(self, github: GitHub, repo: str, title: str) -> int:
        """Rule 782: the number of the milestone of that title, by which GitHub takes it. A title the repository
        lacks is refused here and never sent, since the sync creates no milestone."""
        found = self.milestones(github, repo).get(title)
        if found is None:
            raise Refusal(422, f"the repository {repo} has no milestone {title}, and the GitHub sync creates none")
        return found

    def fitted(self, github: GitHub, repo: str, maps: Mapping[str, ValueMap], sent: Mapping[str, frozenset[str]]) -> dict[str, ValueMap]:
        """The attribute value mappings of a repository as a sync run uses them, once GitHub was asked about the
        local values it may send: an assignee whose login GitHub cannot assign there has no counterpart, and one
        whose login GitHub spells in another case is written as GitHub spells it (rule 841, `as_github_spells`). A
        milestone whose title the repository lacks keeps its counterpart: only its write to a twin is kept back
        (`keeps_back`), so that a milestone which a twin held, and which GitHub renamed or deleted, is read as a
        change made there. Only a value that the rows give a counterpart is asked about."""
        found = dict(maps)
        people, milestone = maps.get("assignees"), maps.get("milestone")
        if people is not None:
            asked = {name: (login, self.assignable(github, repo, login)) for name in sorted(sent["assignees"]) if (login := people.github_of(name)) is not None}
            lacking = [name for name, (_, held) in asked.items() if held is None]
            respelled = {name: held for name, (login, held) in asked.items() if held is not None and held != login}
            found["assignees"], self.lacking[(repo, "assignees")] = without(as_github_spells(people, respelled), lacking), frozenset(lacking)
        if milestone is not None:
            self.lacking[(repo, "milestone")] = frozenset(name for name in sent["milestone"] if (title := milestone.github_of(name)) is not None and title not in self.milestones(github, repo))
        return found

    def lacks(self, remote: Remote, milestone: object) -> bool:
        """Rule 782: whether the repository of an issue on GitHub lacks the milestone that a local issue holds."""
        return milestone in self.lacking.get((syncplan.repository(remote.address), "milestone"), ())

    def creating(self, repo: str, maps: Mapping[str, ValueMap]) -> dict[str, ValueMap]:
        """Rule 782: the attribute value mappings that a twin is created with in a repository: those given, in which
        a local milestone that the repository lacks has no counterpart either, so that the create leaves it out."""
        milestone = maps.get("milestone")
        return dict(maps) if milestone is None else {**maps, "milestone": without(milestone, sorted(self.lacking.get((repo, "milestone"), ())))}

    def keeps_back(self, remote: Remote, values: Mapping[str, object], base: Mapping[str, Base], maps: Mapping[str, Mapping[str, ValueMap]], taken: Taken | None) -> bool:
        """Rule 782: whether a sync run keeps back the milestone of a local issue, which the repository of its twin
        lacks: the merge of its pair, by the sync base given, would write it to the twin, and no such write is made;
        or the pair has no sync base of its milestone and the twin holds another or none, which is no conflict
        while GitHub cannot take the local one (rule 653). Any other merge of a milestone goes as ever: one that
        both sides held and GitHub changed arrives, and one that both sides changed is a conflict."""
        vmap = maps.get(syncplan.repository(remote.address), {}).get("milestone")
        if vmap is None or "milestone" not in remote.values or not self.lacks(remote, values.get("milestone")):
            return False
        was = base.get("milestone")
        outcome = syncvalues.merge("milestone", values["milestone"], remote.values["milestone"], was, vmap, confirm=False, merger=syncstores.merge_texts, taken=taken).outcome
        return outcome == "push" or (was is None and outcome == "conflict")


# The loop of watch.

# The seconds between two polls of GitHub that a watch waits in the place of the poll_interval of its sync config,
# None for that one; read at each turn, so that a test can set it.
POLL_SECONDS: float | None = None
# The kinds of coduck watch whose changes a watch of the GitHub sync reads: a change of the file of an issue or of
# a comment on it, and a change of the file of a project, as its board.
WATCHED = frozenset({"issue", "project"})
# The fields of an entry of the sync log as log -j and watch -j give it, each with the column it is read from.
LOGGED = {"at": "at", "run": "run", "digest": "digest", "step": "step", "step_id": "step_id", "local": "local", "github": "github", "attribute": "attribute", "from": "before", "to": "after", "login": "login", "result": "result", "answer": "answer"}


def entry_shown(entry: Mapping[str, object], names: Mapping[str, Mapping[str, str]]) -> dict[str, object]:
    """Rules 744 and 820: an entry of the sync log as log -j and watch -j give it, in which a write to GitHub holds
    an issue status by its name (`syncplan.named`), by the names of `names_by_repository`."""
    shown = {name: entry[column] for name, column in LOGGED.items()}
    return syncplan.named(shown, names) if shown["step"] == "write-github" else shown


def entry_line(entry: Mapping[str, object], names: Mapping[str, Mapping[str, str]]) -> str:
    """Rules 744 and 788: the line of an entry of the sync log as the database gives it, which log and watch both
    print, made from the entry as log -j gives it (`entry_shown`): the time, the sync run, the number of the step,
    the step, what the entry says of it, the local issue, the twin, the sync attribute with its value before and
    after, alone where the step writes nothing (rule 821), or with the value that stays local (rule 638), and what
    GitHub answered; and for a step of the project of a project sync, before that answer, the project it changes or
    the path a file is moved to, which the entry holds and log -j does not give. Rule 833: an entry of a post names
    its message in the place of the sync attribute, as `message ID`, and with the address of its comment once
    GitHub made it, so that the line of a post that failed says which message it is."""
    shown = entry_shown(entry, names)
    said = [str(shown["at"]), f"run {shown['run']}", f"step {shown['step_id']}", str(shown["step"]), str(shown["result"]), *(str(one) for one in (shown["local"], shown["github"]) if one is not None)]
    if shown["step"] == STAYS:
        said.append(f"{shown['attribute']}: {syncplan.value_words(str(shown['attribute']), shown['from'], {})} {'stay' if isinstance(shown['from'], list) and len(shown['from']) > 1 else 'stays'} local")
    elif shown["step"] == "post":
        said.append(f"message {shown['from']}" + ("" if shown["to"] is None else f" as {shown['to']}"))
    elif shown["attribute"] is not None:
        said.append(syncplan.change_words(shown, {}))
    elif isinstance(shown["to"], str):
        said.append(shown["to"])
    if shown["step"] in syncplan.MEMBERSHIP:
        said.append(str(entry["where"]))
    return "  ".join([*said, *([] if shown["answer"] is None else [str(shown["answer"])])])


def item_key(item: Mapping[str, object]) -> tuple[object, ...]:
    return (item["kind"], item["local"], item["github"], item["attribute"])


def item_line(item: Mapping[str, object]) -> str:
    """Rule 788: the line of an open item that arose: its kind, the local issue, the twin and the sync attribute."""
    return "  ".join(["open item", *(str(one) for one in item_key(item) if one is not None)])


class Output:
    """The standard output of a watch, written a line at a time. `closed` says that a write found it closed, as
    when the program that read it is gone: nothing more is written to it then, and the watch ends once the sync
    run that goes is over."""

    def __init__(self, out: TextIO) -> None:
        self.out, self.closed = out, False

    def say(self, lines: Iterable[str]) -> None:
        """Writes each line, flushed at once."""
        if self.closed:
            return
        try:
            for line in lines:
                self.out.write(f"{line}\n")
                self.out.flush()
        except BrokenPipeError:
            self.closed = True
            # What the stream still buffers would fail again when the interpreter flushes it on its way out.
            null = os.open(os.devnull, os.O_WRONLY)
            try:
                os.dup2(null, self.out.fileno())
            finally:
                os.close(null)
        except ValueError:
            self.closed = True


class Told(Db):
    """Rule 788: the database of a sync run that a watch makes, which prints each entry of the sync log that the
    sync run writes for its sync config once the entry is committed: with -j the entry as log -j gives it, with the
    sync config before its fields, and else the line of an entry that ends its step."""

    def __init__(self, name: str, json_out: bool, output: Output) -> None:
        self.name, self.json_out, self.output = name, json_out, output
        self.last: int | None = None
        super().__init__()
        self.last = self.connection.execute("SELECT COALESCE(MAX(seq), 0) FROM log").fetchone()[0]

    @contextmanager
    def transaction(self) -> Generator[sqlite3.Connection]:
        with super().transaction() as connection:
            yield connection
        if not self.depth and self.last is not None:
            self.tell()

    def tell(self) -> None:
        found = [syncdb.entry_of(row) for row in self.connection.execute("SELECT * FROM log WHERE seq > ? AND config = ? ORDER BY seq", (self.last, self.name))]
        if not found:
            return
        self.last = found[-1]["seq"]
        names = names_by_repository(db=self)
        if self.json_out:
            self.output.say(json.dumps({"config": self.name, **entry_shown(entry, names)}, ensure_ascii=False) for entry in found)
        else:
            self.output.say(entry_line(entry, names) for entry in found if entry["result"] in syncdb.ENDED)


def turn(name: str, json_out: bool, output: Output, db: Db) -> frozenset[str]:
    """Rules 787, 788 and 790: one sync run of a watch, which waits for the lock where another sync run holds it,
    writes without asking, and prints each entry of the sync log as it writes it and, without -j, each open item
    that it leaves and that was not open before. The report of the sync run is not printed. The sync config is
    taken as it is once the lock is held, since the wait can be long: one that was retired meanwhile, or whose
    product is gone, gets no sync run, and an agreement that came meanwhile holds. It is read before the wait as
    well, so that a sync config that is refused waits for nothing. Answers the local issues that the last plan of
    the sync run had in the sync set of the sync config or among the pairs it merges."""
    at_home(name)
    with syncdb.lock(True):
        row, config = at_home(name)
        before = {item_key(item) for item in db.open_items(name)}
        told = Told(name, json_out, output)
        try:
            run = Run(sides_of(name, row, config, told), Asked("watch"), json_out, io.StringIO())
            run.go()
        finally:
            told.close()
        if not json_out:
            output.say(item_line(item) for item in db.open_items(name) if item_key(item) not in before)
        return run.synced


def heard(config: Config, repository: str, synced: frozenset[str] | None, lines: Sequence[Mapping[str, object]]) -> bool:
    """Rule 787: whether one of the lines that coduck watch gives is of something the sync config syncs: of the
    project of a project sync, as when an issue is put onto its board or taken off it, or of a local issue that the
    last plan of the watch had in the sync set of the sync config or among the pairs it merges, `synced`, None
    while the watch made no plan yet, or that is in the sync set as it is now, as one that the change brought into
    it. Any other line starts no sync run, also where its issue has a twin: the pairs cache of a state repository
    holds the pairs of every sync config of it."""
    if config.root == "project" and any(line["kind"] == "project" and line["name"] == config.project for line in lines):
        return True
    named = {line["name"] for line in lines if line["kind"] == "issue"}
    if not named:
        return False
    if synced is not None and named & synced:
        return True
    return any(local.key in named and syncplan.selected_locally(config, local) for local in syncstores.store_of(config, repository).read())


def watch(name: str, json_out: bool, out: TextIO, present: Callable[[], None] = lambda: None) -> int:
    """Rules 785 to 790: makes a sync run of the sync config NAME, which is one for issues in CoDuck, whenever
    something changed, until it is interrupted, which answers 130, or can no longer work, which is refused and so
    ends the command with 1: gh is gone, which `present` refuses, gh has no login for GitHub (`gh.NoLogin`, rule
    827), which is no failure that goes away and is not waited out, GitHub refuses gh, the product or the project
    of the sync config is gone, the sync config is retired, or the output is closed, which the watch finds between
    two sync runs or at a line that it prints during one, and then ends once that sync run is over.

    A sync run starts as the watch starts; for a line that coduck watch gives for a change of a local issue or of
    the board that the sync config syncs, read in this process as coduck watch reads them, without the changes made
    under the name of the sync, so that what a sync run writes starts none, but for what it writes under another
    name, as a comment under the login of its author; at every poll, `POLL_SECONDS` or else the poll_interval of
    the sync config after the last sync run ended; and at once for a choice of the user for one of the local issues
    of its last plan that was recorded since the last sync run started. A gh that does not reach GitHub is waited
    out and said once, and so is any request that a sync run is refused for and that failed in a way that goes
    away, as the lookup of a create in doubt: until the next poll no sync run starts, whatever changes meanwhile,
    since the sync run of the poll reads all of it.

    Each sync run waits for the lock, writes without asking, and makes no create while no sync run of the sync
    config was agreed to, which is said once as the watch starts, with the two ways to agree: a yes to the question
    of a sync run, and a sync run that is given -y, which is the agreement also where its plan holds nothing to
    write (rule 828). An open item does not stop the watch. It works on
    the state repository that the command chose as it started."""
    try:
        if active(name)[1].store == "files":
            raise common.Refused(f"coduck gh sync watch is for issues in CoDuck, and the sync config {name} syncs files; run coduck gh sync run {name} at an interval, as from a timer, or from a watcher of the files")
        row, config = at_home(name)
        if row["agreed"] is None:
            print(f"coduck: no sync run of the sync config {name} was agreed to yet, so coduck gh sync watch creates no issue on either side; run coduck gh sync run {name} and answer its question with yes, or run coduck gh sync run -y {name}", file=sys.stderr, flush=True)
        db = Db()
        key = syncconfig.store_key(config, row["repository"])
        filters = watching.Filters(kinds=WATCHED, caller=syncstores.WRITER)
        output = Output(out)
        # Read before the refs, so that a write this value misses moved its ref after they were listed.
        moved, looked = common.signalled(), time.monotonic()
        where = state.repository()
        seen = watching.Seen()
        seen.look()
        held = watching.tips(where)
        seen.seed(where, held)
        changed, due, away = True, 0.0, False
        read: set[tuple[object, ...]] = set()
        synced: frozenset[str] | None = None
        while not (output.closed or watching.closed(out)):
            choices = {tuple(choice.values()) for choice in db.waiting(key) if synced is None or choice["local"] in synced}
            if time.monotonic() >= due or (not away and (changed or choices - read)):
                present()
                changed, read = False, choices
                try:
                    synced = turn(name, json_out, output, db)
                    away = False
                except Away as failure:
                    if not away:
                        print(f"coduck: {failure}; coduck gh sync watch goes on at its next poll", file=sys.stderr, flush=True)
                    away = True
                due = time.monotonic() + (config.poll_interval if POLL_SECONDS is None else POLL_SECONDS)
            time.sleep(watching.PAUSE)
            signalled = common.signalled()
            if signalled == moved and time.monotonic() - looked < watching.FALLBACK:
                continue
            moved, looked = signalled, time.monotonic()
            seen.look()
            now = watching.tips(where)
            if where is not None and now != held:
                changed = heard(config, row["repository"], synced, list(watching.lines(where, watching.unseen(watching.changes(where, held, now), seen), filters))) or changed
            held = now
        raise common.Refused("the output of coduck gh sync watch was closed, so it ended")
    except KeyboardInterrupt:
        return watching.INTERRUPTED


# The open items: the issue that diff, take and retry are given, what diff shows of its pair, and the choices that
# take and retry record for the next sync run.

# The kinds of open item that take settles, and those for which a choice of take waits: the two it settles, and the
# failure of its write, which a try again sends once more.
SETTLED = ("conflict", "waits")
HOLDS = (*SETTLED, "failure")
NO_ITEM = "coduck gh sync status NAME lists what waits"


@dataclass(frozen=True)
class Difference:
    """One sync attribute of a pair as coduck gh sync diff shows it: the local value as it is, the value on GitHub
    as the GitHub sync last read it, and the sync base, None for a pair that has none; for a text also the merge by
    lines of the two, and whether they clash."""

    attribute: str
    local: object
    github: object
    base: Base | None
    merged: str | None = None
    clashes: bool = False


def syncing(db: syncdb.Db, store_key: str) -> list[str]:
    """The sync configs of a local issue store that are not retired, by name."""
    return [row["name"] for row in db.configs() if row["store_key"] == store_key and row["retired"] is None]


def here() -> str:
    """The folder the command runs in, as the user reached it: the one the shell names in PWD, where that is this
    folder, and else the folder as the system names it, with every symbolic link on the way to it followed."""
    named = os.environ.get("PWD", "")
    try:
        if os.path.isabs(named) and os.path.samefile(named, os.curdir):
            return named
    except OSError:
        pass
    return os.getcwd()


def spelled(issue: str) -> list[Path]:
    """The paths that ISSUE names as a file. A sync config names its files under the path its pattern was written
    with, and a folder that was reached through a symbolic link has two names, so a path from it is read under
    both: first under the folder as the user reached it (`here`), then under the folder as the system names it. An
    absolute path is one path, as given."""
    return [Path(one) for one in issues.unique(os.path.normpath(os.path.join(folder, issue)) for folder in (here(), os.getcwd()))]


def located(issue: str) -> tuple[str, str]:
    """The local issue store and the local issue that ISSUE names, with no request. A path, absolute or from the
    folder the command runs in, names the file of a sync config for files, not retired, whose pattern selects it or
    whose archive holds it, under the first of its spellings (`spelled`) that one of them selects, which is the key
    of the local issue; one that the sync configs of two local issue stores select names no one issue and is refused
    with both. Anything else names an issue of the current state repository as coduck issue does, in full, by its id
    or by its words, read after the recovery of its log of actions."""
    db = syncdb.Db()
    paths = spelled(issue)
    for path in paths:
        stores: dict[str, str] = {}
        for row in db.configs():
            if row["store"] == "files" and row["retired"] is None and row["store_key"] not in stores:
                config = db.config(row["name"])[1]
                if syncconfig.selects(config, path) or syncconfig.in_archive(config, path):
                    stores[row["store_key"]] = row["name"]
        if len(stores) > 1:
            raise common.Refused(f"{path} is a file of more than one local issue store, {issues.joined([f'that of the sync config {name}' for name in stores.values()])}, so it names no one local issue")
        if stores:
            return next(iter(stores)), str(path)
    try:
        repository = common.current()
        actions.started()
        name = issues.lookup(issues.catalog(state.read(), stamps=False), "issue", issue)
    except issues.Ambiguous:
        raise
    except common.Refused as refused:
        raise common.Refused(f"{issue} names no local issue of a sync config: no sync config for files selects the file {issues.joined([str(path) for path in paths], 'or')}, and {refused}") from None
    return f"coduck:{repository}", name


def found(issue: str) -> tuple[str, str, str]:
    """The local issue store, the local issue and the twin of the pair that ISSUE names, as `located` reads it. An
    issue of which the pairs cache holds no pair is refused."""
    store_key, local = located(issue)
    twin = next((pair.twin for pair in syncdb.Db().pairs(store_key) if pair.local == local), None)
    if twin is None:
        raise common.Refused(f"the GitHub sync holds no pair of {local}: a sync run pairs an issue with the twin that its twin field names")
    return store_key, local, twin


def differences(issue: str, attribute: str | None) -> tuple[str, str, list[Difference]]:
    """Rule 758: the local issue and the twin of the pair that ISSUE names, with each sync attribute in which the
    two differ, or the one named, in the order of the sync attributes. The local side is read as it is and GitHub as
    the database holds it since the GitHub sync last read it, so no request is sent and no lock taken. Two values
    differ where they do not mean the same by the attribute value mappings of the sync configs of the store, which
    map alike; the sync attributes are those that one of them syncs."""
    store_key, local, twin = found(issue)
    db = syncdb.Db()
    names = syncing(db, store_key)
    if not names:
        raise common.Refused(f"no sync config that is not retired syncs {local}")
    configs = [db.config(name) for name in names]
    row, config = configs[0]
    here = next((one for one in syncstores.store_of(config, row["repository"]).read() if one.key == local), None)
    if here is None or here.values is None:
        raise common.Refused(f"{local} is gone" if here is None else f"{local} cannot be read as an issue: {here.problem}")
    there = db.remote(twin)
    if there is None:
        raise common.Refused(f"the GitHub sync has not read {twin}, the twin of {local}; a sync run reads it")
    base = next(pair.base for pair in db.pairs(store_key) if pair.local == local)
    repo = syncplan.repository(twin)
    statuses, ids = db.statuses(repo), db.bound(row["name"], repo)
    fields = frozenset().union(*(one.fields for _, one in configs))
    differing: list[Difference] = []
    for one in syncplan.VALUED:
        if one not in fields or one not in here.values or one not in there["values"] or attribute not in (None, one):
            continue
        ours, theirs = syncvalues.form(one, here.values[one]), syncvalues.form(one, there["values"][one])
        vmap = syncvalues.value_map(one, config.rows.get(one, ()), statuses=statuses, registered=ids) if one in syncconfig.MAPPED else None
        if attribute is None and syncvalues.merge(one, ours, theirs, None, vmap, confirm=False, merger=syncstores.merge_texts).outcome != "conflict":
            continue
        if one == "text":
            texts, clashes = syncplan.text_sides(ours, theirs, base.get(one), syncstores.merge_texts)
            differing.append(Difference(one, ours, theirs, base.get(one), texts["merged"], clashes))
        else:
            differing.append(Difference(one, ours, theirs, base.get(one)))
    if attribute is not None and not differing:
        raise common.Refused(f"the GitHub sync holds no {attribute} of both {local} and {twin}: no sync config that is not retired syncs it for them")
    return local, twin, differing


def waits_for(db: syncdb.Db, store_key: str, local: str, kinds: Sequence[str]) -> list[tuple[str, dict]]:
    """The open items of these kinds that the last sync run of each sync config of the store left for a local
    issue, each with the name of its sync config."""
    return [(name, item) for name in syncing(db, store_key) for item in db.open_items(name) if item["local"] == local and item["kind"] in kinds]


def take(issue: str, attribute: str, side: str) -> None:
    """Rule 759: records what the user chose for an open item of one sync attribute of the pair that ISSUE names,
    for the next sync run to write to both sides: `local` or `github` for the value of that side, and for a text
    also `merged`, the merge by lines of a text that waits, or the path of a file, whose text is read as UTF-8 and
    kept whole with the choice. It writes neither side, sends no request and takes no lock, so it also works while
    a sync run goes. It is refused where the last sync run left no conflict and no merged text that waits for that
    sync attribute of the pair, and for the merge of two texts that clash."""
    store_key, local, twin = found(issue)
    db = syncdb.Db()
    items = [(name, item) for name, item in waits_for(db, store_key, local, SETTLED) if item["attribute"] == attribute]
    if not items:
        raise common.Refused(f"there is no open item to settle for the {attribute} of {local}: no conflict, and no merged text that waits; {NO_ITEM}")
    if side in ("local", "github"):
        db.wait(store_key, local, attribute, "take", side, None)
        return
    if attribute != "text":
        raise common.Refused(f"{'merged' if side == 'merged' else 'a file'} is taken for a text alone: for the {attribute}, take local or github")
    if side == "merged":
        name = next((name for name, item in items if item["kind"] == "waits"), None)
        if name is None:
            raise common.Refused(f"the text of {local} and that of {twin} clash, so there is no merge to take: take local or github, or mend a copy of {syncdb.open_folder(items[0][0]) / syncdb.pair_folder(local) / 'merged.md'} and give that file")
        db.wait(store_key, local, attribute, "take", side, None)
        return
    try:
        text = Path(side).read_bytes().decode("utf-8")
    except OSError as error:
        raise common.Refused(f"the text cannot be read from {side}: {error.strerror or error}") from None
    except UnicodeDecodeError:
        raise common.Refused(f"{side} is no text in UTF-8") from None
    db.wait(store_key, local, attribute, "take", "file", text)


def failed_for(issue: str, attribute: str | None) -> tuple[str, str, list[str | None]]:
    """Rule 760: the local issue store and the local issue that ISSUE names, with the sync attributes of what
    failed for good for it, None for a failure of the pair as a whole, in the order of the sync attributes: the
    failures that stay and the open items of that kind which the last sync run left, for one sync attribute where
    one is named. The failure of a step of the project of a project sync is one of `projects`, whichever two
    projects the database keeps it under (`failed_as`)."""
    store_key, local = located(issue)
    db = syncdb.Db()
    failed = {failed_as(failure["attribute"]) for failure in db.failures(store_key) if failure["local"] == local} | {item["attribute"] for _, item in waits_for(db, store_key, local, ("failure",))}
    places = {one: at for at, one in enumerate((None, *syncconfig.ATTRIBUTES))}
    return store_key, local, sorted((one for one in failed if attribute in (None, one)), key=lambda one: places.get(one, len(places)))


def refused_messages(db: syncdb.Db, store_key: str) -> dict[str, str]:
    """Rule 833: the message of each post that GitHub refused and that stays a failure, by its local issue: the id
    that the failure of the comments of the issue was kept with."""
    return {failure["local"]: failure["local_form"] for failure in db.failures(store_key) if failure["attribute"] == "comments" and isinstance(failure["local_form"], str)}


def retry(issue: str, attribute: str | None) -> None:
    """Rule 760: records that the next sync run tries again what failed for good for the pair that ISSUE names, or
    for one sync attribute of it. It writes neither side, sends no request and takes no lock, and the failure stays
    where it is until that sync run. It is refused where nothing failed."""
    store_key, local, failed = failed_for(issue, attribute)
    if not failed:
        raise common.Refused(f"nothing failed for good for {local if attribute is None else f'the {attribute} of {local}'}, so there is nothing to try again; {NO_ITEM}")
    db = syncdb.Db()
    with db.transaction():
        for one in failed:
            db.wait(store_key, local, one, "retry", None, None)


# What a sync run does with the choices, and the folder of open items it leaves.

def retried(db: Db, store_key: str) -> list[tuple[str, str | None]]:
    """Rule 760: what the user asked a sync run to try again, in the order asked, each by its local issue and its
    sync attribute, None for a failure of the pair as a whole."""
    return [(choice["local"], choice["attribute"]) for choice in db.waiting(store_key) if choice["kind"] == "retry"]


def tried_again(run: Run, look: Look) -> None:
    """Rule 760: names in the sync log each try again that the look read, and takes it out of the choices that wait;
    the failure it names stays no more, and the plan merges its sync attribute again. A choice of take for the same
    sync attribute stays: the write that failed may be the write of that very choice."""
    twins = {local.key: local.twin for local in look.world.locals}
    for local, attribute in look.retried:
        with run.db.transaction():
            run.begin(Step("retry", local, twins.get(local), attribute, None, None, None, None), "done")
            run.db.drop_waiting(run.store.key, local, attribute, "retry")


def merge_noted(run: Run, pair: Paired, step: Step) -> None:
    """Rule 756: before the first write of a text that merged by lines, keeps the two texts and the sync base as
    they are, for the folder of open items."""
    if step.attribute == "text" and step.merged_text is not None:
        run.merging.setdefault(pair.local.key, ((pair.local.values or {}).get("text"), pair.remote.values.get("text"), pair.cached.base.get("text")))


def choice_written(run: Run, pair: Paired, step: Step) -> None:
    """Rule 759: once every write of a sync attribute is done and its sync base moved, the choice that the user
    made for it is over: it is named in the sync log, with the side taken as the value after, and taken out of the
    choices that wait, in the transaction that moves the sync base. The side stands in a mapping, since the sync
    log keeps a text of the sync attribute text as its lines and its digest."""
    choice = run.taken.pop((pair.local.key, str(step.attribute)), None)
    if choice is not None:
        run.begin(Step("take", pair.local.key, step.github, step.attribute, None, {"side": choice.side}, None, None), "done")
        run.db.drop_waiting(run.store.key, pair.local.key, step.attribute, "take")


def choices_dropped(run: Run, plan: Plan) -> None:
    """Rule 759: at the end of a sync run, once its open items are kept, drops each choice of take that has nothing
    left to settle. A choice waits while a sync config of its local issue store has an open item for its local
    issue and its sync attribute that it settles, a conflict or a merged text that waits, or the failure of its
    write, which a try again sends once more; while the plan of this sync run holds a write of that sync
    attribute which is not done, as for an issue that was skipped and a write that got no answer; and while this
    sync run keeps the write of that sync attribute back, as the milestone of a local issue that the repository of
    its twin lacks (rule 782): the plan holds no step for it and it leaves no open item, and the choice settles
    the write that a sync run makes once the repository has the milestone. Any other choice lost its open item: the
    two sides came to hold the same, the pair left the sync sets, its twin is gone, or its file is no issue file
    any more. It would wait for good and settle a later conflict that the user never saw, so it is taken out, and
    the sync log names it with the side in the value before and none after. The open items of another sync config
    of the store are those its last sync run left."""
    key = run.store.key
    held = {(item["local"], item["attribute"]) for name in syncing(run.db, key) for item in run.db.open_items(name) if item["kind"] in HOLDS}
    held |= {(step.local, step.attribute) for step in plan.steps if step.step in ("write-github", "write-local")}
    held |= {(local.key, "milestone") for local in plan.world.locals if run.keeps_back(plan.world, local)}
    twins = {local.key: local.twin for local in plan.world.locals}
    for choice in run.db.waiting(key):
        local, attribute = choice["local"], choice["attribute"]
        if choice["kind"] == "take" and (local, attribute) not in held:
            with run.db.transaction():
                run.begin(Step("take", local, twins.get(local), attribute, {"side": choice["side"]}, None, None, None), "done")
                run.db.drop_waiting(key, local, attribute, "take")


def folder_written(run: Run, plan: Plan, items: Sequence[Mapping], entries: Sequence[Mapping]) -> str:
    """Rule 756: writes the folder of open items of the sync config after a sync run, and answers its path: STATUS,
    made from the open items the sync run left and the entries of the sync log it wrote, and the four texts of each
    pair whose text has a conflict, waits, or merged by lines and was written."""
    locals_ = {local.key: local for local in plan.world.locals}
    bases = {pair.local: pair.base for pair in run.db.pairs(run.store.key)}
    texts: dict[str, dict[str, str]] = {}
    for item in items:
        local = locals_.get(item["local"])
        there = run.db.remote(item["github"]) if item["attribute"] == "text" and item["kind"] in SETTLED else None
        if local is not None and local.values is not None and there is not None:
            texts[local.key] = syncplan.text_sides(local.values.get("text"), there["values"].get("text"), bases.get(local.key, {}).get("text"), syncstores.merge_texts)[0]
    for entry in entries:
        if entry["step"] == "merged" and entry["result"] == "done" and entry["local"] in run.merging:
            texts[entry["local"]] = syncplan.text_sides(*run.merging[entry["local"]], syncstores.merge_texts)[0]
    return str(syncdb.write_open_folder(run.name, syncplan.status_lines(items, entries), texts))
