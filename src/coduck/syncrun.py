"""A sync run of the GitHub sync, rules 715 to 800: the lock that one sync run holds at a time, finishing the steps
that an earlier sync run of the sync config left open, the look at both sides, the plan, the agreement of the user,
the rounds, the execution of each step with its entries in the sync log, and the report. It also holds the
registration of a sync config with its checks against both sides, the loop of coduck gh sync watch, and the
recording of what the user chose for an open item or asked to try again. Its constants are read from the module at
each use."""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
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
from coduck.syncvalues import Base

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
# The name of a sync config, which is also the name of its file beside the database: the form of the name of a state
# repository.
NAME = re.compile(r"(?=[a-z0-9-]{1,40}\Z)[a-z0-9]+(?:-[a-z0-9]+)*")


@dataclass(frozen=True)
class Asked:
    """How a sync run asks for the agreement to its plan: terminal, where it asks the user; yes, where the user
    agreed beforehand; none, where its input is no terminal; or watch."""

    how: str


def active(name: str) -> tuple[dict, Config]:
    """Rule 724: the sync config NAME for a command that plans or makes a sync run, its row of the database and the
    config its file gives; refused for a name that is not registered and for a sync config that is retired."""
    row, config = syncdb.Db().config(name)
    if row["retired"] is not None:
        raise common.Refused(f"the sync config {name} is retired, and no sync run is made for it any more; coduck gh sync list lists the sync configs")
    return row, config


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
    if NAME.fullmatch(name) is None:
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


def holding(issue: str) -> dict[str, list[str]]:
    """Rule 722: for each sync config that has ISSUE in one of its sets, by its name, the names of those sets in
    lower case, read from the local side as it is and from GitHub as the database last read it, with no request."""
    # The GitHub sync: the sets of each sync config that hold an issue, worked out here with no request.
    raise common.Refused(f"this version of the GitHub sync does not work out the sets of a sync config yet, so it cannot say which hold {issue}; without ISSUE, coduck gh sync list lists every sync config")


# The open items: the issue that diff, take and retry are given, what diff shows of its pair, and the choices that
# take and retry record for the next sync run.

# The sides that take takes by a word; any other is a file that holds the text.
SIDES = ("local", "github", "merged")
# The kinds of open item that take settles.
SETTLED = ("conflict", "waits")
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


def located(issue: str) -> tuple[str, str]:
    """The local issue store and the local issue that ISSUE names, with no request. A path, absolute or from the
    folder the command runs in, names the file of a sync config for files, not retired, whose pattern selects it or
    whose archive holds it; one that the sync configs of two local issue stores select names no one issue and is
    refused with both. Anything else names an issue of the current state repository as coduck issue does, in full,
    by its id or by its words, read after the recovery of its log of actions."""
    db = syncdb.Db()
    path = Path(os.path.abspath(issue))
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
        raise common.Refused(f"{issue} names no local issue of a sync config: no sync config for files selects the file {path}, and {refused}") from None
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
            raise common.Refused(f"the text of {local} and that of {twin} clash, so there is no merge to take: take local or github, or mend merged.md in {syncdb.open_folder(items[0][0]) / syncdb.pair_folder(local)} and give that file")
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
    one is named."""
    store_key, local = located(issue)
    db = syncdb.Db()
    failed = {failure["attribute"] for failure in db.failures(store_key) if failure["local"] == local} | {item["attribute"] for _, item in waits_for(db, store_key, local, ("failure",))}
    places = {one: at for at, one in enumerate((None, *syncconfig.ATTRIBUTES))}
    return store_key, local, sorted((one for one in failed if attribute in (None, one)), key=lambda one: places.get(one, len(places)))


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
