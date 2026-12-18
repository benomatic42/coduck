"""A sync run of the GitHub sync, rules 715 to 800: the lock that one sync run holds at a time, finishing the steps
that an earlier sync run of the sync config left open, the look at both sides, the plan, the agreement of the user,
the rounds, the execution of each step with its entries in the sync log, and the report. It also holds the
registration of a sync config with its checks against both sides, the loop of coduck gh sync watch, and the
recording of what the user chose for an open item or asked to try again. Its constants are read from the module at
each use."""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TextIO

from coduck import (
    actions,
    common,
    issues,
    state,
    syncconfig,
    syncdb,
    syncgithub,
    syncplan,
    syncstores,
    syncvalues,
)
from coduck.syncconfig import Config
from coduck.syncplan import Local, Remote, Sets, World
from coduck.syncvalues import Status, ValueMap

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
    with a login that may write issues there, and the issue statuses that the rows name."""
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
    for other in rows.values():
        if other["retired"] is not None or other["store_key"] != key or other["name"] == replaces:
            continue
        differs = syncconfig.clash(config, db.config(other["name"])[1])
        if differs is not None:
            raise common.Refused(f"the sync config {other['name']} is of the same local issue store and maps a value differently: {differs}; two sync configs of one local issue store map every value alike")
    github = syncgithub.GitHub()
    login = answered("the login of gh", github.login)
    read = writable(github, login, repo)
    creates = read if config.create_repo == repo else writable(github, login, config.create_repo)
    statuses = answered(f"the issue statuses of the repository {repo}", lambda: github.statuses(repo))
    return Registration(name, raw, config, repository, key, replaces, repo, statuses, bound(config, repo, statuses), not creates.private)


def register(name: str, file: Path, replaces: str | None, public: bool, out: TextIO) -> int:
    """Rules 715 to 717: registers the sync config in FILE under NAME once every check of its registration holds
    and, where the repository in which it creates twins is public, that was agreed to. It writes nothing to either
    side. Only then the database changes, in one transaction: the issue statuses of the repository are kept, the
    sync config is registered with the ids of the issue statuses it knows by name, and the one it replaces is
    retired and hands over the time up to which it read the repository."""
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
    # The GitHub sync: the plan of a first sync run, printed here.
    return 0


def last_run(db: syncdb.Db, name: str) -> dict | None:
    """Rules 722 and 723: the last sync run of a sync config that ended, as the time it ended and the exit status
    it ended with, or None where it made none."""
    found = db.connection.execute("SELECT ended, status FROM runs WHERE config = ? AND ended IS NOT NULL ORDER BY run DESC LIMIT 1", (name,)).fetchone()
    return None if found is None else {"at": found["ended"], "status": found["status"]}


def last_read(db: syncdb.Db) -> dict[str, Remote]:
    """Every issue on GitHub as the database holds it since a sync run last read it, by its address."""
    found = {}
    for row in db.connection.execute("SELECT address FROM github_issues ORDER BY address").fetchall():
        held = db.remote(row["address"])
        if held is not None:
            found[held["address"]] = Remote(held["address"], held["values"], held["node_id"], held["author"], held["updated"], held["projects"])
    return found


def maps_of(config: Config, statuses: Sequence[Status] | None, ids: Mapping[str, str] | None, me: tuple[str, str] | None) -> dict[str, ValueMap]:
    """The attribute value mappings of a sync config for the issues of one repository, by sync attribute, of those
    it syncs: with the issue statuses of that repository, the ids its status names were bound to, and for CoDuck the
    reviewer's name with the login it stands for."""
    return {attribute: syncvalues.value_map(attribute, config.rows.get(attribute, ()), statuses=statuses, registered=ids, me=me) for attribute in syncconfig.MAPPED if attribute in config.fields}


def as_github_holds(config: Config, statuses: Sequence[Status] | None, ids: Mapping[str, str] | None) -> Config:
    """Rule 667: the sync config with the state of its GitHub filter in the values an issue read on GitHub holds,
    since a plan knows no issue status by its name: the id each name was bound to, or has in the list where none was
    bound, and in a repository without issue statuses the words of syncvalues.PLAIN that the names stand for. A name
    that the repository lacks passes no issue."""
    named = config.github.state
    if named is None:
        return config
    if statuses is None:
        return replace(config, github=replace(config.github, state=syncvalues.plain_of(named)))
    held = {status.id for status in statuses}
    bound = {status.name: status.id for status in statuses} if ids is None else ids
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


# The parts of this module that are yet to come, each where it will stand.
# The GitHub sync: the sync run and its plan.
# The GitHub sync: the membership of the project of a project sync.
# The GitHub sync: the checks of assignable logins and milestones.
# The GitHub sync: the comments of a mirrored thread.
# The GitHub sync: the loop of watch.
# The GitHub sync: the open items, take and retry.
