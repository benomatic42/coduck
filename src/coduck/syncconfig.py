"""The sync configs of the GitHub sync, rules 620 to 627. A sync config is a TOML file of format 1, registered under a
name, that says which local issues are synced with which issues on GitHub, and how: it is rooted in a product or in a
project, names its local issue store, a state repository of CoDuck or a folder of files, and holds the sync
attributes it syncs, its attribute value mappings and its filters. Here are the parse of its text (`parsed`), the
checks that need neither side (`checked`), of which the first is the schema
`stored/syncconfig/1/syncconfig.schema.json` written by hand (`shaped`), the config as a sync run reads it
(`Config`), its digest, the built-in table of states (`STATE_ROWS`), the check that two configs of one store map no
value differently (`clash`), the key of a local issue store, and the paths of a config for files. `BUILT` is the set
of sync attributes this version syncs, and a config that names another is refused. `folded` is what a value is
compared by, the name of a label and a login without regard to case (rules 810 and 811), here and in the modules
after this one. A refusal names its key (`Invalid`): the path of a value in the TOML, as product.github.repo, with a
row of a mapping and a value of a list by its number from 1. The module is pure, rule 582: it runs no git and reads
no file, no clock and no setting, so the home folder that a path is expanded against is passed in, and of CoDuck's
modules it imports common, without its names that run git or read outside, model and tasks alone."""

from __future__ import annotations

import datetime
import fnmatch
import hashlib
import json
import re
import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from coduck import common

FORMAT = 1
ATTRIBUTES = ("title", "text", "state", "labels", "assignees", "milestone", "projects", "comments")
# The sync attributes a sync config can hold an attribute value mapping of.
MAPPED = ("state", "labels", "assignees", "milestone")
# What holds names that GitHub knows without regard to the case of their letters: the names of labels, and logins,
# which the assignees of an issue and the author that a filter names are.
CASELESS = ("labels", "assignees", "author")
BUILT: frozenset[str] = frozenset({"title", "text", "state", "labels", "assignees", "milestone", "projects", "comments"})
POLL_INTERVAL = 300
LEAST_POLL_INTERVAL = 60
TEXT_MERGES = ("auto", "confirm")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
WILDCARD = re.compile(r"[*?\[]")
AT_LINE = re.compile(r" \(at line (\d+), column \d+\)$")
AT_END = " (at end of document)"
# What a path of create_in is checked with: the number of an issue on GitHub, of one digit and of several, and the
# words of a title in the three forms a caller makes them in, each with the words for the title that gives it.
NUMBERS = (1, 1234567)
SLUGS = {"words": "", "": " for a title with no letter of a to z and no digit", "2026": " for a title of digits alone"}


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


# The built-in table of states: the states of an issue in CoDuck and the issue statuses that GitHub's API names.
STATE_ROWS = (
    Row(("inbox",), ("Backlog",)),
    Row(("proposed",), ("Draft",)),
    Row(("todo", "paused"), ("Todo",)),
    Row(("in progress",), ("In progress", "In review")),
    Row(("complete",), ("Done",)),
    Row(("cancelled",), ("Not planned", "Duplicate")),
)


def folded(attribute: str, value: str) -> str:
    """Rules 810 and 811: what a value of a sync attribute, or the author that a filter names, is compared by: the
    name of a label and a login without regard to the case of their letters, as GitHub knows them, and every other
    value as it is written, a milestone and a state among them."""
    return value.casefold() if attribute in CASELESS else value


class Invalid(common.Refused):
    """A sync config that is refused, in words that name its key, as product.github.repo, or the line of an error in
    its TOML. `key` is that key, or the word line and the number of that line; it is empty for the sync config as a
    whole."""

    def __init__(self, words: str, key: str = "") -> None:
        super().__init__(words)
        self.key = key


# A check of the value at a key, which raises Invalid where the value does not fit.
Check = Callable[[str, object], None]


def parsed(text: str) -> dict:
    """Rule 620: the data of the TOML text of a sync config. A text that is no TOML is refused with the line of its
    error, the last line for a text that ends too early."""
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        said = str(error)
        found = AT_LINE.search(said)
        line = int(found[1]) if found else max(len(text.splitlines()), 1)
        why = said[: found.start()] if found else said.removesuffix(AT_END)
        raise Invalid(f"the sync config is no TOML, line {line}: {why}", f"line {line}") from None


def shown(value: object) -> str:
    """A value as a refusal shows it, in the form TOML writes it."""
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dict | list):
        return "a table" if isinstance(value, dict) else "a list"
    return str(value)


def listed(names: tuple[str, ...] | list[str]) -> str:
    return ", ".join(names[:-1]) + " and " + names[-1]


def under(key: str, name: object) -> str:
    return f"{key}.{name}" if key else str(name)


def string(key: str, value: object) -> None:
    if not isinstance(value, str) or not value:
        raise Invalid(f"{key} must be a string that is not empty", key)


def fitting(pattern: str, what: str) -> Check:
    """The check of a string by a pattern of the schema. JSON Schema reads a pattern by ECMA 262, where its end is
    the end of the string, so the whole string must fit, a line ending at its end included."""
    whole = re.compile(pattern)

    def check(key: str, value: object) -> None:
        if not isinstance(value, str) or not whole.fullmatch(value):
            raise Invalid(f"{key} must be {what}: {shown(value)}", key)

    return check


def format_one(key: str, value: object) -> None:
    if isinstance(value, bool) or value != FORMAT:
        raise Invalid(f"{key} must be {FORMAT}, the one format this version reads: {shown(value)}", key)


def interval(key: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, int | float) or (isinstance(value, float) and not value.is_integer()) or value < LEAST_POLL_INTERVAL:
        raise Invalid(f"{key} must be a whole number of seconds, {LEAST_POLL_INTERVAL} or more: {shown(value)}", key)


def day(value: str) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(value)
    except ValueError:
        return None


def since(key: str, value: object) -> None:
    if not isinstance(value, str) or not DATE.fullmatch(value) or day(value) is None:
        raise Invalid(f'{key} must be a date in quotes, as "2026-01-31": {shown(value)}', key)


def text_merge(key: str, value: object) -> None:
    if not isinstance(value, str) or value not in TEXT_MERGES:
        raise Invalid(f"{key} must be {' or '.join(map(shown, TEXT_MERGES))}: {shown(value)}", key)


def none_twice(key: str, items: list) -> None:
    for at, item in enumerate(items):
        if item in items[:at]:
            raise Invalid(f"{key} names {shown(item)} twice", key)


def attributes(key: str, value: object) -> None:
    if not isinstance(value, list):
        raise Invalid(f"{key} must be a list of sync attributes", key)
    for number, item in enumerate(value, start=1):
        if not isinstance(item, str) or item not in ATTRIBUTES:
            raise Invalid(f"{under(key, number)} must be a sync attribute, one of {listed(ATTRIBUTES)}: {shown(item)}", under(key, number))
    none_twice(key, value)


def values(key: str, value: object) -> None:
    if not isinstance(value, list):
        raise Invalid(f"{key} must be a list of values", key)
    for number, item in enumerate(value, start=1):
        string(under(key, number), item)
    if not value:
        raise Invalid(f"{key} must hold at least one value", key)
    none_twice(key, value)


def side(key: str, value: object) -> None:
    if isinstance(value, list):
        fits = bool(value) and all(isinstance(item, str) and item for item in value) and len(set(value)) == len(value)
    else:
        fits = isinstance(value, str) and value != ""
    if not fits:
        raise Invalid(f"{key} must be a value or a list of values, none of them empty and none twice", key)


def table(required: tuple[str, ...], checks: Mapping[str, Check], one: tuple[str, str] | None = None) -> Check:
    """The check of a table of the schema, in the order the schema checks it: it holds the keys it must, it holds no
    key the schema does not name, it holds exactly one of two keys where the schema asks for that, and each value it
    holds fits the check of its key, in the order the schema names the keys."""

    def check(key: str, value: object) -> None:
        if not isinstance(value, dict):
            raise Invalid(f"{key or 'a sync config'} must be a table", key)
        for name in required:
            if name not in value:
                raise Invalid(f"{under(key, name)} is missing", under(key, name))
        for name in value:
            if name not in checks:
                raise Invalid(f"{under(key, name)} is no key of a sync config of format {FORMAT}", under(key, name))
        if one is not None and len(held := [name for name in one if name in value]) != 1:
            raise Invalid(f"{key or 'a sync config'} holds one of {one[0]} and {one[1]}, and this one holds {'both' if held else 'neither'}", key)
        for name, check_of in checks.items():
            if name in value:
                check_of(under(key, name), value[name])

    return check


def rows(key: str, value: object) -> None:
    if not isinstance(value, list):
        raise Invalid(f"{key} must be a list of rows", key)
    for number, row in enumerate(value, start=1):
        ROW(under(key, number), row)


REPO = fitting(r"[^/\s]+/[^/\s]+", "a repository as OWNER/NAME")
GITHUB_PROJECT = fitting(r"(orgs|users)/[^/\s]+/projects/[1-9][0-9]*", "a GitHub Project as orgs/NAME/projects/NUMBER or users/NAME/projects/NUMBER")
ROW = table(("local", "github"), {"local": side, "github": side})
ALL_OR_ANY = table((), {"all": values, "any": values}, one=("all", "any"))
FILTERS_BOTH: dict[str, Check] = {"state": values, "milestone": values, "labels": ALL_OR_ANY, "assignees": ALL_OR_ANY}
FILTERS_CODUCK = table((), FILTERS_BOTH | {"projects": ALL_OR_ANY})
FILTERS_GITHUB = table((), FILTERS_BOTH | {"projects": ALL_OR_ANY, "author": values})
# The schema of format 1 as checks, each table with its keys in the order the schema names them.
SHAPE = table(
    ("format",),
    {
        "format": format_one,
        "product": table(
            ("github",),
            {
                "github": table(("repo",), {"repo": REPO, "create_in": REPO, "username": string, "poll_interval": interval, "filters": FILTERS_GITHUB}),
                "coduck": table(("product",), {"product": string, "create_in": string, "filters": FILTERS_CODUCK}),
                "files": table(("glob", "create_in"), {"glob": string, "create_in": string, "filters": table((), FILTERS_BOTH)}),
            },
            one=("coduck", "files"),
        ),
        "project": table(
            ("github",),
            {
                "github": table(("project", "create_in"), {"project": GITHUB_PROJECT, "create_in": REPO, "username": string, "poll_interval": interval, "filters": FILTERS_GITHUB}),
                "coduck": table(("project",), {"project": string, "filters": FILTERS_CODUCK}),
                "files": table(("glob", "create_in", "archive"), {"glob": string, "create_in": string, "archive": string, "filters": table((), FILTERS_BOTH)}),
            },
            one=("coduck", "files"),
        ),
        "sync": table(
            (),
            {
                "fields": attributes,
                "excluded_fields": attributes,
                "value_mappings": table((), dict.fromkeys(MAPPED, rows)),
                "filters": table((), FILTERS_BOTH),
                "since": since,
                "text_merge": text_merge,
            },
        ),
    },
    one=("product", "project"),
)


def shaped(data: dict) -> None:
    """Rule 620: the schema of format 1, written by hand. Data that the schema does not take is refused with the key
    of the first thing that does not fit, in the order jsonschema walks the schema: the path of the value, and after
    it the key that is missing, or the first key in the order of the file that the schema does not name."""
    SHAPE("", data)


def sided(value: str | list[str]) -> tuple[str, ...]:
    return (value,) if isinstance(value, str) else tuple(value)


def once_on_each_side(found: Mapping[str, tuple[Row, ...]]) -> None:
    """Rule 621: within one attribute value mapping, a value stands in one row only, on each side. Rules 810 and
    811: a label and an assignee that two rows name in two cases are one value in two rows, and the refusal names
    the other spelling."""
    for attribute, mapping in found.items():
        for where in ("local", "github"):
            seen: dict[str, tuple[int, str]] = {}
            for number, row in enumerate(mapping, start=1):
                for value in getattr(row, where):
                    if (held := seen.get(folded(attribute, value))) is not None:
                        key = f"sync.value_mappings.{attribute}.{number}.{where}"
                        other = "" if held[1] == value else f", as {shown(held[1])}, which is the same value without regard to case"
                        raise Invalid(f"{key}: {shown(value)} stands in row {held[0]} as well{other}, and a value stands in one row only on each side", key)
                seen.update({folded(attribute, value): (number, value) for value in getattr(row, where)})


def states_of_coduck(mapping: tuple[Row, ...]) -> None:
    """Rule 622: for CoDuck, a local value of a row of the attribute value mapping of state is one of the seven
    states."""
    states = [value for row in STATE_ROWS for value in row.local]
    for number, row in enumerate(mapping, start=1):
        for value in row.local:
            if value not in states:
                key = f"sync.value_mappings.state.{number}.local"
                raise Invalid(f"{key}: {shown(value)} is no state of an issue in CoDuck, whose states are {listed(states)}", key)


def expanded(path: str, home: Path) -> str:
    """A path of a sync config for files in the one form its text gives it: a `~` that starts it is the home folder,
    and a slash written twice, a slash at its end and a folder written as one dot are left out, so that two sync
    configs that write one folder in those ways name one local issue store. A folder written as two dots and a link
    stay as written, since only the file system tells what they name."""
    return str(home / path[2:].lstrip("/") if path.startswith("~/") else home if path == "~" else Path(path))


def rooted(key: str, written: str, path: str) -> None:
    """A path of a sync config for files starts at the root folder once its `~` is the home folder. A registered
    sync config is read wherever a command runs, so a path from the folder a command runs in would name another
    local issue store there, under one key."""
    if not Path(path).is_absolute():
        raise Invalid(f"{key} must start with / or with ~/, so that it names one folder wherever a command runs: {shown(written)}", key)


def made(create_path: str, number: int, slug: str) -> Path:
    return Path(create_path.replace("{number}", str(number)).replace("{slug}", slug))


def matches(glob: str, path: Path) -> bool:
    """Whether a pattern matches a path, segment by segment, as glob.glob reads a pattern that is not recursive: a
    star, a question mark and a set of characters stand within one segment, and a name that starts with a dot is
    matched only by a segment that starts with one."""
    wanted = Path(glob).parts
    return len(wanted) == len(path.parts) and all(fnmatch.fnmatchcase(part, segment) and (not part.startswith(".") or segment.startswith(".")) for segment, part in zip(wanted, path.parts, strict=True))


def new_files_are_selected(files: str, paths: Mapping[str, str]) -> None:
    """Rule 623: create_in holds {number}, since the words of a title can be empty and two titles can give the same
    words, and every path that create_in makes matches glob and lies outside archive. The number of an issue on
    GitHub has one digit or several, and the words of a title are letters, nothing or digits alone, so a path is
    made of each such number with each such words, and the first that does not fit is named. `files` is the key of
    the table of the files, and the paths have their `~` expanded."""
    key = f"{files}.create_in"
    if "{number}" not in paths["create_in"]:
        raise Invalid(f"{key} must hold {{number}}, the number of the issue on GitHub, since without it two issues can get one path", key)
    for number in NUMBERS:
        for slug, title in SLUGS.items():
            path = made(paths["create_in"], number, slug)
            if not matches(paths["glob"], path):
                raise Invalid(f"{key} makes a path as {path}{title}, which {files}.glob does not match", key)
            if "archive" in paths and Path(paths["archive"]) in path.parents:
                raise Invalid(f"{key} makes a path as {path}{title}, which lies in {files}.archive", key)


def names_what_is_synced(store: str, fields: list[str], filters: Mapping[str, dict], mappings: dict) -> None:
    """Rules 624 and 625: a sync config for files names no comments in fields, since a file has no threads; and
    fields, the filters, each by the key of its table, and the attribute value mappings name no sync attribute that
    this version does not build. The author of a filter is no sync attribute."""
    if store == "files" and "comments" in fields:
        key = f"sync.fields.{fields.index('comments') + 1}"
        raise Invalid(f"{key}: comments are not synced for files, since a file has no threads", key)
    names = [(f"sync.fields.{number}", attribute) for number, attribute in enumerate(fields, start=1)]
    names += [(f"{key}.{attribute}", attribute) for key, held in filters.items() for attribute in held if attribute in ATTRIBUTES]
    names += [(f"sync.value_mappings.{attribute}", attribute) for attribute in mappings]
    for key, attribute in names:
        if attribute not in BUILT:
            raise Invalid(f"{key}: this version of CoDuck does not sync {attribute} yet", key)


def filter_of(found: dict) -> Filter:
    listings = {name: tuple(found[name]) for name in ("state", "milestone", "author") if name in found}
    choices = {name: Choice("all" in found[name], tuple(value for chosen in found[name].values() for value in chosen)) for name in ("labels", "assignees", "projects") if name in found}
    return Filter(listings.get("state"), listings.get("milestone"), choices.get("labels"), choices.get("assignees"), choices.get("projects"), listings.get("author"))


def checked(data: dict, home: Path) -> Config:
    """Rules 620 to 625: the sync config of the data of its TOML, with each `~` that starts a path of a sync config
    for files as the home folder given. It is refused where it does not fit the schema (620); where a value stands
    in two rows of one side of an attribute value mapping (621); for CoDuck, where a local value of a state row is
    none of the seven states (622); for files, where a path does not start at the root folder once its `~` is
    expanded, where create_in holds no {number} or a path that it makes does not match glob or lies in archive
    (623), or where fields names comments (624); and where fields, a filter or an attribute value mapping names a
    sync attribute that this version does not build (625), in that order. What is synced is fields without
    excluded_fields; fields left out are what this version builds, without comments for files, and a product sync
    never syncs projects."""
    shaped(data)
    root = "product" if "product" in data else "project"
    store = "coduck" if "coduck" in data[root] else "files"
    local, github, sync = data[root][store], data[root]["github"], data.get("sync", {})
    mappings = sync.get("value_mappings", {})
    found = {attribute: tuple(Row(sided(row["local"]), sided(row["github"])) for row in mappings.get(attribute, ())) for attribute in MAPPED}
    once_on_each_side(found)
    if store == "coduck":
        states_of_coduck(found["state"])
    paths = {name: expanded(local[name], home) for name in ("glob", "create_in", "archive") if name in local} if store == "files" else {}
    if store == "files":
        for name, path in paths.items():
            rooted(f"{root}.files.{name}", local[name], path)
        new_files_are_selected(f"{root}.files", paths)
    filters = {"sync.filters": sync.get("filters", {}), f"{root}.{store}.filters": local.get("filters", {}), f"{root}.github.filters": github.get("filters", {})}
    names_what_is_synced(store, sync.get("fields", []), filters, mappings)
    named = sync.get("fields", BUILT - ({"comments"} if store == "files" else set()))
    return Config(
        data=data,
        root=root,
        store=store,
        product=local.get("product") if store == "coduck" else None,
        project=local.get("project") if store == "coduck" else None,
        create_product=local.get("create_in", local["product"]) if (root, store) == ("product", "coduck") else None,
        glob=paths.get("glob"),
        create_path=paths.get("create_in"),
        archive=paths.get("archive"),
        repo=github.get("repo"),
        github_project=github.get("project"),
        create_repo=github.get("create_in", github.get("repo")),
        username=github.get("username"),
        poll_interval=int(github.get("poll_interval", POLL_INTERVAL)),
        fields=frozenset(named) - frozenset(sync.get("excluded_fields", ())) - ({"projects"} if root == "product" else set()),
        rows=found,
        both=filter_of(filters["sync.filters"]),
        local=filter_of(local.get("filters", {})),
        github=filter_of(github.get("filters", {})),
        since=datetime.date.fromisoformat(sync["since"]) if "since" in sync else None,
        text_merge=sync.get("text_merge", TEXT_MERGES[0]),
    )


def digest(raw: bytes) -> str:
    """Rule 627: what a registered sync config is known by beside its name, the SHA-256 of the bytes of its file, in
    hex."""
    return hashlib.sha256(raw).hexdigest()


def counterpart(mapping: tuple[Row, ...], attribute: str, where: str, value: str) -> str | None:
    """What a sync run writes to the other side for a value of one side, local or github, under the rows of one sync
    config, None where the value has no counterpart: the first value of the other side of the row that names it;
    else, for state, the first value that the rows have left on the other side of the built-in row that names it;
    else the value itself, unless a row names that string on the other side, since the default counts as a built-in
    row for each value. Rules 810 and 811: a row names a label and an assignee in any case."""
    other = "github" if where == "local" else "local"
    for row in mapping:
        if folded(attribute, value) in {folded(attribute, name) for name in getattr(row, where)}:
            return getattr(row, other)[0]
    taken = {folded(attribute, name) for row in mapping for name in getattr(row, other)}
    if attribute != "state":
        return None if folded(attribute, value) in taken else value
    for row in STATE_ROWS:
        if value in getattr(row, where):
            return next((name for name in getattr(row, other) if name not in taken), None)
    return None


def clash(new: Config, other: Config) -> str | None:
    """Rule 626: the words of the first value that two sync configs of one local issue store map differently, None
    where they map every value alike. For each sync attribute that can have an attribute value mapping, in their
    order, it compares every local value and then every value of GitHub that a row of either names, and for state
    the built-in table names, each side in sorted order, by what a sync run writes to the other side for it. Rules
    810 and 811: a label and an assignee are one value in every case, and the two sync configs map one alike where
    what they write for it differs in case alone, which a sync run writes nowhere. The login that the reviewer's
    name stands for in CoDuck, username or the login that gh runs as, is no row and is not compared here, since
    gh's login is known to the caller alone."""
    for attribute in MAPPED:
        both = (new.rows.get(attribute, ()), other.rows.get(attribute, ()))
        for where, written in (("local", "the local value {} maps to {} on GitHub"), ("github", "the value {} on GitHub maps to {} locally")):
            built_in = STATE_ROWS if attribute == "state" else ()
            for value in sorted({name for mapping in (*both, built_in) for row in mapping for name in getattr(row, where)}):
                found = [counterpart(mapping, attribute, where, value) for mapping in both]
                if len({None if one is None else folded(attribute, one) for one in found}) > 1:
                    mapped = ["no value" if one is None else shown(one) for one in found]
                    return f"{attribute}: {written.format(shown(value), mapped[0])}, and to {mapped[1]} in the other sync config"
    return None


def store_key(config: Config, repository: str | None) -> str:
    """The key of the local issue store of a sync config: for CoDuck the state repository given, by its name, and
    for files the pattern and the archive, since the files of a pattern in and out of an archive are one store."""
    if config.store == "files":
        return f"files:{config.glob}|{config.archive or ''}"
    if repository is None:
        raise ValueError("the local issue store of a sync config for CoDuck is a state repository, and none is named")
    return f"coduck:{repository}"


def glob_root(glob: str) -> Path:
    """The folder a pattern starts from: its path up to the first segment that holds a wildcard, and for a pattern
    without one the folder of its file."""
    parts = Path(glob).parts
    first = next((at for at, part in enumerate(parts) if WILDCARD.search(part)), len(parts) - 1)
    return Path(*parts[:first])


def in_archive(config: Config, path: Path) -> bool:
    """Whether a path lies in the archive of a sync config for files, at any depth."""
    return config.archive is not None and Path(config.archive) in path.parents


def selects(config: Config, path: Path) -> bool:
    """Whether a path is one of the files of a sync config: its pattern matches it and it does not lie in its
    archive, whatever the pattern says."""
    return config.glob is not None and matches(config.glob, path) and not in_archive(config, path)


def new_path(config: Config, number: int, slug: str) -> Path:
    """The path of the file a sync config for files creates for an issue on GitHub: that of create_in, with the
    number of the issue for each {number} and the words of its title, which the caller made, for each {slug}."""
    if config.create_path is None:
        raise ValueError("a sync config for CoDuck makes no path of a file")
    return made(config.create_path, number, slug)
