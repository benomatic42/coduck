"""A sync run of the GitHub sync, rules 715 to 800: the lock that one sync run holds at a time, finishing the steps
that an earlier sync run of the sync config left open, the look at both sides, the plan, the agreement of the user,
the rounds, the execution of each step with its entries in the sync log, and the report. It also holds the
registration of a sync config with its checks against both sides, the loop of coduck gh sync watch, and the
recording of what the user chose for an open item or asked to try again. Its constants are read from the module at
each use."""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.parse
from collections.abc import Callable, Iterable, Mapping, Sequence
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
from coduck.syncconfig import Config, Row
from coduck.syncdb import Db
from coduck.syncgithub import GitHub, Passing, Read, Refusal, paced
from coduck.syncplan import Cached, Local, Plan, Remote, Sets, Step, World
from coduck.syncstores import Skipped, Store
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


def local_side(config: Config, repository: str | None) -> str:
    """The local side of a sync config in a line: the product or the project with the state repository it belongs
    to, or the pattern of its files."""
    if config.store == "files":
        return f"files {config.glob}"
    return f"{config.root} {config.product if config.root == 'product' else config.project} in {repository}"


def github_side(config: Config) -> str:
    """The side of GitHub of a sync config: the repository of a product sync, the GitHub Project of a project sync."""
    return str(config.repo if config.root == "product" else config.github_project)


def state_repository(config: Config) -> str | None:
    """Rules 718 to 720: the state repository a sync config belongs to, the current one for CoDuck and none for
    files, once its local side is there. For files, the folder that the pattern starts from exists, and nothing of
    a state repository is read, its settings among it. For CoDuck, the two screen names differ, as for every command
    that reads them, and the product it names and the one a new local issue gets are products of the current state
    repository, read after the recovery of its log of actions, which every command that reads it runs first."""
    if config.store == "files":
        root = syncconfig.glob_root(str(config.glob))
        if not root.is_dir():
            raise common.Refused(f"the folder that the pattern {config.glob} starts from, {root}, does not exist; the GitHub sync makes no such folder")
        return None
    common.screen_names()
    repository = common.current()
    actions.started()
    products = issues.catalog(state.read(), stamps=False).things["product"]
    for product in dict.fromkeys(name for name in (config.product, config.create_product) if name is not None):
        if product not in products:
            raise common.Refused(f"there is no product {product} in the state repository {repository}; the GitHub sync makes no product, and coduck product list lists them")
    return repository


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


def registration(name: str, raw: bytes, replaces: str | None) -> Registration:
    """Rules 715 to 721, section 5.12 of the design: the checks of a sync config that is to be registered under
    NAME from the bytes of its file, in the place of the sync config that replaces names. It writes nothing
    anywhere. The checks that ask GitHub nothing come first: the name, the file as syncconfig reads it, no sync
    config of the name, the sync config it replaces, the local side, and no other sync config of the same local
    issue store that maps a value differently. Then gh reads the repository and the one twins are created in, each
    with a login that may write issues there, and the issue statuses that the rows name. The login gh runs as is
    read first of these, since the reviewer's name stands for it where a sync config for CoDuck names no other: no
    other sync config of the same state repository that syncs assignees names another login for that name."""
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
    repo = config.repo
    if config.root == "project" or repo is None:
        raise common.Refused("the sync config is rooted in a project, and this version of the GitHub sync syncs products alone")
    repository = state_repository(config)
    key = syncconfig.store_key(config, repository)
    others = {other["name"]: db.config(other["name"])[1] for other in rows.values() if other["retired"] is None and other["store_key"] == key and other["name"] != replaces}
    alike(others, lambda other: syncconfig.clash(config, other))
    github = syncgithub.GitHub()
    login = answered("the login of gh", github.login)
    reviewer = reviewer_of(config)
    alike(others, lambda other: reviewer_clash(config, other, reviewer, login))
    read = writable(github, login, repo)
    creates = read if config.create_repo == repo else writable(github, login, config.create_repo)
    statuses = answered(f"the issue statuses of the repository {repo}", lambda: github.statuses(repo))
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
    db = syncdb.Db()
    with db.transaction():
        db.keep_statuses(found.repo, found.statuses)
        db.register(name, raw, found.config, found.store_key, found.repository, replaces, found.ids)
        if replaces is not None:
            db.retire(replaces)
            since, etag = db.read_of(replaces, found.repo)
            if since is not None:
                db.keep_read(name, found.repo, since, etag)
    print(f"registered sync config {name}: {local_side(found.config, found.repository)} with {github_side(found.config)}", file=out)
    if replaces is not None:
        print(f"retired sync config {replaces}, from whose last read of GitHub {name} goes on", file=out)
    try:
        plan, links = plan_of(name)
    except common.Refused as refused:
        print(f"the plan of a first sync run cannot be made now: {refused}; coduck gh sync plan {name} prints it", file=out)
        return 0
    for line in syncplan.plan_lines(syncplan.plan_json(plan, links), status_names()):
        print(line, file=out)
    return 0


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
    issue."""
    named = config.github.state
    if named is None:
        return config
    if statuses is None:
        return replace(config, github=replace(config.github, state=syncvalues.plain_of(named)))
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
# How many times one sync run sends a request that fails in a way that goes away, before it leaves its step open.
TRIES = 3
# The steps of a plan that bring the pairs cache in line with the twin fields, those that create an issue, and
# those of one pair, which a sync run takes pair by pair.
CACHE = ("drop", "renamed", "found")
CREATES = ("create-github", "create-local")
OF_A_PAIR = ("follow", "write-github", "write-local")
# The steps of the sync log that say a pair was merged by a sync config, and the two that say it left every sync set
# of the sync config and came into one.
MERGED = ("create-github", "create-local", "write-github", "write-local", "follow", "conflict", "waits", "merged")
LEFT, BACK = "left", "back"
# The step of the sync log that names a local value which GitHub cannot take, and which stays local.
STAYS = "stays-local"
# The outcomes of a merge that write to a side; of every other, a sync base that moves does so without a write.
WRITTEN = frozenset({*syncplan.TO_GITHUB, *syncplan.TO_LOCAL})
# The word of syncvalues.PLAIN that an issue status stands for by its category; any other category is open.
CLOSED = {"completed": syncvalues.COMPLETED, "not_planned": syncvalues.NOT_PLANNED, "duplicate": syncvalues.DUPLICATE}
CUT_OFF = "the sync run that began this step got no answer or was cut off"


class Unreachable(common.Refused):
    """A sync run or a plan that is refused because gh cannot read what it must read of GitHub."""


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
    command that reads them; and for files, with the folder that its pattern starts from."""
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
    if thing not in issues.catalog(state.read(), stamps=False).things[kind]:
        raise common.Refused(f"the {kind} {thing}, which the sync config {name} names, is not there any more")
    return row, config


def reached(config: Config, github: GitHub) -> str:
    """Rule 731: the login gh runs as, once gh reached GitHub and what the sync config names there: its repository,
    or its GitHub Project."""
    try:
        login = attempt(github.login)
        if config.repo is not None:
            attempt(lambda: github.repository(str(config.repo)))
        else:
            attempt(lambda: github.project(str(config.github_project)))
    except Passing as passing:
        raise Unreachable(f"gh cannot reach GitHub: {passing.answer}") from None
    except Refusal as refusal:
        raise Unreachable(f"gh cannot reach {config.repo or config.github_project} on GitHub, which answered {refusal.status}: {refusal.answer}") from None
    return login


def sides_of(name: str, row: dict, config: Config) -> Sides:
    """Both sides of a sync config, reached: GitHub through gh, one request at a time with the pause of a write
    after each write (rule 694), seeded with the issue statuses the database holds."""
    db = Db()
    github = GitHub(paced(gh.api, lambda: WRITE_PAUSE))
    for repo, found in db.status_lists().items():
        github.known(repo, found)
    sides = Sides(name, row, config, db, github, syncstores.store_of(config, row["repository"]))
    sides.login, sides.reviewer = reached(config, github), reviewer_of(config)
    return sides


@dataclass
class Look:
    """What one look at both sides read: the World a plan is made from; the tag of the last answer for each issue on
    GitHub that was read by its number; the issues read anew, each with the tag of its answer, None for one a list
    held; the time up to which each source was read, with the tag of that answer; the failures that stay no more,
    since a side changed; and the issues on GitHub that are no longer where the database holds them."""

    world: World
    tags: dict[str, str | None]
    read: dict[str, tuple[Remote, str | None]]
    since: dict[str, tuple[str, str | None]]
    mended: list[tuple[str, str | None]]
    forgotten: list[str]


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


def looked(sides: Sides) -> Look:
    """Rules 689 to 693: one look at both sides, which writes nothing anywhere: the local issues of the store, the
    pairs of the pairs cache, and of GitHub the issues of the repository that changed since the last look, over
    those the database holds, with each twin that this list cannot hold read by its number: one in another
    repository, and one the database does not hold. The World it gives holds the sync config with the state of its
    GitHub filter in the values an issue read on GitHub holds (rule 667), the choices of the user, the failures that
    stay while neither side changed, and what the open steps of other sync configs name, with the creates of this
    one that are open still, so that no issue of such a step gets a second counterpart."""
    config, db, github, store = sides.config, sides.db, sides.github, sides.store
    sides.found.clear()
    locals_ = tuple(store.read())
    sides.sent = may_send(config, locals_)
    by_key = {local.key: local for local in locals_}
    remotes: dict[str, Remote] = {}
    look = Look(World(config, sides.name, store.key, locals_, remotes, tuple(db.pairs(store.key)), {}, {}, {}, frozenset(), time.time(), 0, syncstores.merge_texts), {}, {}, {}, [], [])
    if config.repo is not None:
        since, tag = db.read_of(sides.name, config.repo)
        listing = attempt(lambda: github.changed(str(config.repo), since, tag))
        for address, (issue, etag) in kept_issues(db, config.repo).items():
            remotes[address], look.tags[address] = issue, etag
        if not listing.same:
            for issue in listing.issues:
                remotes[issue.address], look.read[issue.address] = issue, (issue, None)
                look.tags.pop(issue.address, None)
            newest = since if listing.newest is None else stamp(common.seconds(listing.newest) - MARGIN_SECONDS)
            if newest is not None and (newest, listing.etag) != (since, tag):
                look.since[config.repo] = (newest, listing.etag if newest == since else None)
    # The GitHub sync: the items of the GitHub Project of a project sync, read here.
    failed: dict[tuple[str, str | None], str] = {}
    reads: dict[str, Read] = {}
    for local in locals_:
        twin = local.twin
        if twin is None or twin in remotes or not syncplan.selected_locally(config, local):
            continue
        if twin not in reads:
            held = db.remote(twin)
            reads[twin] = attempt(lambda twin=twin, held=held: github.issue(twin, None if held is None else held["etag"]))
            read = reads[twin]
            if read.kind == "same" and held is not None:
                remotes[twin], look.tags[twin] = remote_of(held), held["etag"]
            elif read.issue is not None:
                remotes[twin], look.read[read.issue.address], look.tags[read.issue.address] = read.issue, (read.issue, read.etag), read.etag
            if read.kind in ("moved", "gone", "unreadable") and held is not None:
                look.forgotten.append(twin)
        read = reads[twin]
        if read.kind == "gone":
            failed[(local.key, "twin")] = "gone"
        elif twin not in remotes:
            failed[(local.key, "twin")] = unread(read)
    maps = {repo: sides.maps(repo) for repo in sorted({config.create_repo, *(syncplan.repository(remote.address) for remote in remotes.values())})}
    for failure in db.failures(store.key):
        key, attribute = failure["local"], failure["attribute"]
        local = by_key.get(key)
        stays = False
        if local is not None and local.values is not None and attribute is None:
            stays = local.twin is None and same_shape(attribute, failure["local_form"], shapes(sending(config, local.values, sides.checks.creating(config.create_repo, maps[config.create_repo]))))
        elif local is not None and local.values is not None and local.twin in remotes and attribute in local.values:
            remote = remotes[local.twin]
            stays = same_shape(attribute, failure["local_form"], syncvalues.described(attribute, local.values[attribute])) and same_shape(attribute, failure["github_form"], syncvalues.described(attribute, remote.values[attribute]))
        if stays:
            failed[(key, attribute)] = failure["answer"]
        else:
            look.mended.append((key, attribute))
    taken = {(choice["local"], choice["attribute"]): Taken(choice["side"], choice["text"]) for choice in db.waiting(store.key) if choice["kind"] == "take"}
    held = frozenset(one for step in db.open_steps(None) if step[0]["config"] != sides.name or step[0]["step"] in CREATES for one in (step[0]["local"], step[-1]["github"]) if one is not None)
    named = config.repo or config.create_repo
    held_as = as_github_holds(config, sides.statuses(named), db.bound(sides.name, named))
    naming = {local.twin: local for local in locals_ if local.twin is not None}
    merging = tuple(pair if pair.twin not in remotes else taking_part(pair, naming.get(pair.twin), remotes[pair.twin], maps, taken, sides.checks) for pair in look.world.cached)
    look.world = replace(look.world, config=held_as, cached=merging, maps=maps, taken=taken, failed=cast(Mapping[tuple[str, str], str], failed), held=held, creates_allowed=creates_allowed(db, look.world.now))
    return look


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


def plan_of(name: str) -> tuple[Plan, dict]:
    """Rule 733: the plan of a sync run of the sync config NAME with its links, made from one look at both sides.
    It writes nothing: not to GitHub, not locally, and not to the database, where it keeps neither what it read nor
    the time it read up to, and binds no issue status. It takes no lock, so it also works while a sync run goes."""
    row, config = at_home(name)
    return planned(sides_of(name, row, config))[1:]


def placed(config: Config, world: World, step: Step) -> Step:
    """Rule 733: a step of a plan with the file it makes, where it makes one: a plan knows the pattern of the paths
    alone, and the path of a new file holds the number of the issue on GitHub and the words of its title."""
    if config.store != "files" or step.step != "create-local":
        return step
    remote = world.remotes[str(step.github)]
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
    """One look at both sides and the plan made of it, with its links, each step that makes a file with the path of
    that file, and each pair that the plan found merged as a sync run merges it (`as_a_sync_run_merges`), so that a
    plan shows the steps a sync run takes and holds the open items it leaves."""
    try:
        look = looked(sides)
    except Passing as passing:
        raise Unreachable(f"gh cannot reach GitHub: {passing.answer}") from None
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
        # Whether a create of this sync run got no answer, so that nobody knows whether GitHub made its issue.
        self.doubt = False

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
        login = self.sides.login if step.step in ("create-github", "write-github") else None
        return self.db.begin(self.numbered(), self.name, self.digest, step, login, result=result)

    def skip(self, local: str, why: str) -> None:
        """Rule 738: leaves a local issue out of the rest of this sync run, and names it in the sync log."""
        if local not in self.skipped:
            self.skipped.add(local)
            self.begin(Step("skip", local, self.expected.get(local), None, None, why, None, None), "done")

    def fail(self, step_id: int, step: Step, answer: str, local_form: object, github_form: object) -> None:
        """Rule 747: a step that failed for good: its last entry says so with the answer, and the failure stays,
        with the form each side had, until one of them changes."""
        with self.db.transaction():
            self.db.note(step_id, "failed", answer)
            self.db.fail(self.store.key, str(step.local), step.attribute, answer, local_form, github_form)
        self.arisen.append(syncplan.item("failure", step.local, step.github, step.attribute))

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
        sync run is refused before it plans anything, since its plan would hold a local issue for that twin."""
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
                    raise Unreachable(
                        f"an earlier sync run began to create the twin of {first['local']} in {first['where']} and got no answer, "
                        f"and gh cannot list the issues that {self.sides.login} created there to see whether GitHub made it: {unlisted}"
                    ) from None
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
            if held is not None and attribute in held and kept_form(attribute, syncvalues.form(attribute, held[attribute])) == last["after"]:
                self.db.note(int(first["step_id"]), "done", run=self.numbered())
            else:
                self.db.note(int(first["step_id"]), "failed", f"{CUT_OFF} before this write was made; its pair is merged again", run=self.numbered())

    # The rounds.

    def go(self) -> int:
        """Rules 730, 732 and 735 to 737: finishes the open steps, then round by round reads both sides, plans and
        carries the plan out. The first plan needs the agreement of the user where it holds a write to either side;
        without it the plan is printed and nothing is written. With the agreement given beforehand the sync run goes
        round until a round wrote nothing, `MAX_ROUNDS` at most; after a yes at the terminal it makes one round. It
        makes no further round once a create is in doubt, since a look would take the issue that GitHub may have
        made for one without a local issue."""
        self.sides.anew()
        self.finish_creates()
        look, plan, found = planned(self.sides)
        self.expected = {local.key: local.twin for local in look.world.locals} | self.expected
        self.close_writes(look.world)
        if not self.agreed(plan, found):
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
        error, so that standard output holds one document."""
        how = self.asked.how
        if not any(step.step in syncplan.WRITES for step in plan.steps) or how == "watch":
            return True
        if how != "yes":
            document = syncplan.plan_json(plan, found)
            lines = "".join(f"{line}\n" for line in syncplan.plan_lines(document, status_names(self.github)))
            agrees = False
            if how == "terminal":
                asking = sys.stderr if self.json_out else self.out
                asking.write(lines + QUESTION)
                asking.flush()
                agrees = sys.stdin.readline().strip().casefold() in AGREES
            if not agrees:
                self.out.write(printed(document) if self.json_out else "" if how == "terminal" else lines)
                return False
        with self.db.transaction() as connection:
            connection.execute("UPDATE configs SET agreed = COALESCE(agreed, ?) WHERE name = ?", (common.now(), self.name))
        return True

    def held_to(self, plan: Plan) -> None:
        """Rule 732: after a yes at the terminal the sync run writes what its plan showed, and no more: a local issue
        of the plan that changed since the plan was made is skipped and named, and the next sync run shows it."""
        now = {local.key: local for local in self.store.read()}
        named = {step.local for step in plan.steps if step.step in syncplan.WRITES} | set(plan.sets.paired)
        for local in plan.world.locals:
            found = now.get(local.key)
            if local.key in named and (found is None or (found.twin, found.values) != (local.twin, local.values)):
                self.skip(local.key, "it changed after the plan was made")

    def keep(self, look: Look) -> None:
        """Rules 693 and 737: keeps in the database what a look read, once the sync run may write: the issues read
        anew, the time each source was read up to, and the issue statuses listed; and takes out the failures that
        stay no more."""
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

    def carry(self, look: Look, plan: Plan) -> None:
        """Rules 735, 737 and 738: carries out one plan: the edits of the pairs cache, the creates on GitHub, the
        creates of local issues, and then pair by pair the twin that moved, the writes and the sync bases that move
        without a write. A step that fails ends by itself, and the sync run goes on with the next."""
        world = look.world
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
        # The GitHub sync: the membership of the project of a project sync.
        # The GitHub sync: the comments of a mirrored thread.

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
        pairs cache holds, which is not the one a sync run merges with (`taking_part`)."""
        key, local = self.store.key, str(step.local)
        with self.db.transaction():
            self.begin(step, "done")
            if step.step == "drop":
                self.db.drop_pair(key, local)
            elif step.step == "found":
                self.db.keep_pair(key, Cached(local, str(step.github), {}, None))
            else:
                old = next(pair for pair in self.db.pairs(key) if pair.local == step.before)
                self.db.drop_pair(key, old.local)
                self.db.keep_pair(key, Cached(local, old.twin, old.base, old.archived_from))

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
        step = Step("create-github", local.key, None, None, None, given, repo, None)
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
        base: dict[str, Base] = {}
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
        base = {}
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
        new place, and the pair is committed with it."""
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
        in this sync run is done, in the transaction of the entry that says so, and a text that was merged by lines
        is marked there, `merged`, whether the merge was written to both sides or to one."""
        key, attribute = pair.local.key, str(step.attribute)
        to_github = step.step == "write-github"
        forms = (syncvalues.described(attribute, (pair.local.values or {}).get(attribute)), syncvalues.described(attribute, pair.remote.values.get(attribute)))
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
        except common.Refused as refused:
            self.fail(step_id, step, str(refused), *forms)
            return False
        self.wrote = True
        if syncvalues.form(attribute, back) != syncvalues.form(attribute, step.after):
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

    # The end.

    def ended(self, status: int) -> None:
        with self.db.transaction() as connection:
            connection.execute("UPDATE runs SET ended = ?, status = ? WHERE run = ?", (common.now(), status, self.numbered()))

    def report(self, plan: Plan) -> int:
        """Rules 730 and 751: ends the sync run: the open items it leaves are kept, with an entry of the sync log for
        each conflict, merged text that waits and twin that is gone which arose in it, and the report is made from
        the entries of the sync log of this sync run and printed. The sync run ends with 0 where nothing is left,
        and with 3 where an open item remains, a step failed or stayed open, an issue was skipped, or creates are
        left for a later sync run."""
        run = self.numbered()
        had = {(item["kind"], item["local"], item["github"], item["attribute"]) for item in self.db.open_items(self.name)}
        items = [item for item in plan.open_items if item["local"] not in self.remerged or item["kind"] not in syncplan.OPEN]
        for item in (*(one for found in self.remerged.values() for one in found), *self.arisen):
            if item not in items:
                items.append(item)
        for item in items:
            if item["kind"] in ("conflict", "waits", "gone") and (item["kind"], item["local"], item["github"], item["attribute"]) not in had:
                self.begin(Step(item["kind"], item["local"], item["github"], item["attribute"], None, None, None, None), "done")
        self.db.keep_open_items(self.name, items)
        # The GitHub sync: the folder of open items, written here.
        folder = str(syncdb.home() / "open" / self.name)
        entries = [entry for entry in self.db.log(self.name, self.began) if entry["run"] == run]
        left = replace(plan, open_items=tuple(self.db.open_items(self.name)))
        report = syncplan.report_json(self.name, run, 0, entries, left, folder)
        report["status"] = 3 if syncplan.left_over(report) else 0
        self.ended(report["status"])
        if self.json_out:
            self.out.write(printed(report))
        else:
            self.out.write("".join(f"{line}\n" for line in syncplan.report_lines(report, status_names(self.github))))
        return report["status"]


def run(name: str, asked: Asked, json_out: bool, out: TextIO) -> int:
    """Rules 730 and 731: one sync run of the sync config NAME; answers 0 where nothing is left and 3 where
    something is. It is refused for a sync config for CoDuck while another state repository is current, before
    anything else; where the product or the project that the sync config names is gone, or the folder its pattern
    starts from; while another sync run goes on this machine; and where gh cannot reach GitHub or the repository."""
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
    neither. `lacking` holds, by repository and sync attribute, the local values that GitHub cannot take there."""

    logins: dict[tuple[str, str], bool] = field(default_factory=dict)
    numbers: dict[str, Mapping[str, int]] = field(default_factory=dict)
    lacking: dict[tuple[str, str], frozenset[str]] = field(default_factory=dict)

    def assignable(self, github: GitHub, repo: str, login: str) -> bool:
        """Rule 781: whether GitHub says that the login can be assigned to the issues of the repository."""
        if (repo, login) not in self.logins:
            self.logins[(repo, login)] = attempt(lambda: github.assignable(repo, login))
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
        local values it may send: an assignee whose login GitHub cannot assign there has no counterpart. A milestone
        whose title the repository lacks keeps its counterpart: only its write to a twin is kept back (`keeps_back`),
        so that a milestone which a twin held, and which GitHub renamed or deleted, is read as a change made there.
        Only a value that the rows give a counterpart is asked about."""
        found = dict(maps)
        people, milestone = maps.get("assignees"), maps.get("milestone")
        if people is not None:
            lacking = [name for name in sorted(sent["assignees"]) if (login := people.github_of(name)) is not None and not self.assignable(github, repo, login)]
            found["assignees"], self.lacking[(repo, "assignees")] = without(people, lacking), frozenset(lacking)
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


# The parts of this module that are yet to come, each where it will stand.
# The GitHub sync: the loop of watch.
# The GitHub sync: the open items, take and retry.
