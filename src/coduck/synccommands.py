"""The commands of the GitHub sync, coduck gh sync: for each of setup, new, list, show, plan, run, watch, status,
diff, take, retry, log and retire, the function that adds its arguments and the one that runs it, with the texts of
its help and what it prints, as text and as JSON. cli.py holds only the rows of these commands."""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import tomllib
from collections import Counter
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from coduck import (
    actions,
    common,
    git,
    issues,
    state,
    syncconfig,
    syncdb,
    syncgithub,
    syncplan,
    syncrun,
    syncstores,
    syncvalues,
    tasks,
)
from coduck.syncconfig import Config

# The version of the form of every JSON document a command of the GitHub sync prints.
FORMAT = 1
READS_ONLY = "It asks GitHub nothing, needs no gh, and works while a sync run goes."


def printed(document: dict) -> None:
    """Section 4.7 of the design: the one JSON document a command prints in the place of its text."""
    print(json.dumps(document, indent=2, ensure_ascii=False))


def columns(rows: list[tuple[str, ...]]) -> None:
    """Prints rows as coduck review list does, every column but the last padded to its widest cell, two spaces
    between, and no blanks at the end of a line."""
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]) - 1)] if rows else []
    for row in rows:
        print("  ".join([*(cell.ljust(width) for cell, width in zip(row, widths, strict=False)), row[-1]]).rstrip())


@contextmanager
def writing(then: str = "nothing was written, so run this command again") -> Generator[None]:
    """Rule 726: a write of the database of the GitHub sync by a command. Where another process holds a write of it
    open for longer than the database waits, the command is refused in words, with nothing written to the database,
    since the write of a command is one transaction that had not begun. `then` is what the refusal ends with: what
    the command left and what to type, for a command that wrote something else before, as setup wrote a file."""
    try:
        yield
    except sqlite3.OperationalError as error:
        if error.sqlite_errorcode not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            raise
        raise common.Refused(f"another process is writing the database of the GitHub sync, as a sync run does, and did not end its write within {syncdb.TIMEOUT:g} seconds; {then}") from None


def as_kept(db: syncdb.Db, row: dict) -> tuple[bytes | None, str]:
    """Rule 627: the bytes of the file that a sync config was registered from, as it is kept beside the database,
    read once; or None, with why in a few words, where that file is gone, cannot be read or no longer has the digest
    it was registered with."""
    try:
        raw = db.file_of(row["name"]).read_bytes()
    except FileNotFoundError:
        return None, "its file is gone"
    except OSError as error:
        return None, f"its file cannot be read: {error.strerror or error}"
    if syncconfig.digest(raw) != row["digest"]:
        return None, "its file changed since it was registered"
    return raw, ""


# The functions of the commands of coduck gh sync, in the order of its help.

# ==== coduck gh sync setup: the questions, what each shows of both sides, and the sync config their answers give

NO_TERMINAL = (
    "coduck gh sync setup asks its questions at a terminal, and its standard input is none; "
    "write the sync config as a TOML file and register it with coduck gh sync new NAME FILE, as coduck docs sync says"
)
STOPPED = "coduck gh sync setup was stopped before its last question was answered with yes, so nothing was registered and nothing was written"
NOTHING = "Nothing was registered, and nothing was written."
# What setup says in the place of the plan of a first sync run for a local project that is not made yet, whose board
# no look can read.
NEW_BOARD = "The project {project} is made after your yes, with an empty board: a first sync run would create no issue on GitHub, and a local issue for each issue of the GitHub Project that the filters pass."
PROMPT = "> "
# A repository and a GitHub Project as a user types one, in the letters GitHub gives a name.
REPOSITORY = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
A_REPOSITORY = "a repository as OWNER/NAME"
A_PROJECT = "a GitHub Project as orgs/NAME/projects/NUMBER or users/NAME/projects/NUMBER"
# The keys of each table of a sync config in the order setup writes them, which is that of the schema, the plain
# values of a table before its tables.
LOCAL_KEYS = ("product", "project", "glob", "create_in", "archive")
GITHUB_KEYS = ("repo", "project", "create_in", "username", "poll_interval")
SYNC_KEYS = ("fields", "excluded_fields", "since", "text_merge")
FILTER_KEYS = ("state", "milestone", "labels", "assignees", "projects", "author")
# The sync attributes a filter names with all or any of their values, and how setup names the values of the others.
CHOICES = ("labels", "assignees", "projects")
LISTED = {"state": "states", "milestone": "milestones", "author": "authors"}
FILTERS = (
    ("sync", "the filter of both sides, written with local values"),
    ("local", "the local filter, which narrows this machine's side alone"),
    ("github", "the GitHub filter, which narrows the side of GitHub alone"),
)
# Rule 844: what the three filters are, a line each above the question which one to set.
FILTERS_ARE = (
    "The filter of both sides passes an issue by its values on either side, and is written with the local values.",
    "The local filter narrows the side of this machine alone.",
    "The GitHub filter narrows the side of GitHub alone, and is written with the values of GitHub.",
)
NO_COUNTERPART = "none: it stays without a counterpart"
# A state word of the files that no row names is no state the sync config knows, so its files are no issue files.
NO_ISSUE_FILES = "none: files in this state are no issue files, and the sync leaves them out"
# What an issue is in a repository without issue statuses, by the word of syncvalues.PLAIN that is written there.
PLAINLY = {syncvalues.OPEN: "open", syncvalues.COMPLETED: "closed as completed", syncvalues.NOT_PLANNED: "closed as not planned"}
# How many labels, and how many files that are no issue files, setup shows before it counts the rest.
SHOWN = 10


class Again(Exception):
    """An answer that setup does not take: the words it says before it asks its question again."""


def typed() -> str:
    """The line a user types at the prompt, without the blanks at its ends. The end of the input is no answer."""
    sys.stdout.write(PROMPT)
    sys.stdout.flush()
    line = sys.stdin.readline()
    if not line:
        raise EOFError
    return line.strip()


def asked[T](question: str | Sequence[str], taken: Callable[[str], T]) -> T:
    """One question of setup: its lines, the prompt, and what `taken` makes of the line the user types. Where that
    is an answer setup does not take, or one a check of a sync config refuses, it says why and asks again."""
    lines = [question] if isinstance(question, str) else list(question)
    while True:
        print("\n".join(lines))
        try:
            return taken(typed())
        except (Again, common.Refused) as again:
            print(f"  {again}")


def count(number: int, one: str, many: str | None = None) -> str:
    return f"{number or 'no'} {one if number == 1 else many or f'{one}s'}"


def joined(names: Sequence[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def options_of(question: str, options: Sequence[tuple[str, str]], default: int | None) -> list[str]:
    """The lines of a question with its options, each numbered from 1 with what setup shows beside it, in one column
    after the widest option that has something beside it, and the default marked."""
    width = max((len(label) for label, beside in options if beside), default=0)
    lines = [question]
    for at, (label, beside) in enumerate(options):
        line = f"  {at + 1}. {label.ljust(width)}    {beside}" if beside else f"  {at + 1}. {label}"
        lines.append(f"{line.ljust(49)}    default" if at == default else line)
    return lines


def picked(answer: str, options: Sequence[tuple[str, str]], default: int | None) -> int | None:
    """The place of the option an answer names: the default for the return key, an option by its number or by its
    label; None for any other text."""
    if not answer:
        if default is None:
            raise Again(f"Type a number from 1 to {len(options)}.")
        return default
    if answer.isascii() and answer.isdigit():
        if not 1 <= int(answer) <= len(options):
            raise Again(f"Type a number from 1 to {len(options)}.")
        return int(answer) - 1
    labels = [label.casefold() for label, _ in options]
    return labels.index(answer.casefold()) if answer.casefold() in labels else None


def menu(question: str, options: Sequence[tuple[str, str]], default: int | None = None, named: Callable[[str], int] | None = None) -> int:
    """A question with numbered options: the place of the one the user chose, by its number, by its label, or by a
    text that `named` reads as one."""

    def taken(answer: str) -> int:
        at = picked(answer, options, default)
        if at is not None:
            return at
        if named is None:
            raise Again(f"Type a number from 1 to {len(options)}.")
        return named(answer)

    return asked(options_of(question, options, default), taken)


def agreed(question: str, default: bool) -> bool:
    """A question of yes or no, where the return key takes the default."""

    def taken(answer: str) -> bool:
        if answer.casefold() not in ("", "y", "yes", "n", "no"):
            raise Again("Answer yes or no.")
        return default if not answer else answer.casefold() in ("y", "yes")

    return asked(f"{question} [{'yes' if default else 'no'}]", taken)


def one_of(names: Sequence[str]) -> Callable[[str], str]:
    def taken(answer: str) -> str:
        if answer and answer not in names:
            raise Again(f"Name one of {joined(names)}, or nothing.")
        return answer

    return taken


def values_typed(answer: str) -> str | list[str]:
    """The values a user typed: one value as it is, several with commas between them as a list, and a list or a
    string in the form of TOML as what it holds, for a value that holds a comma."""
    if not answer:
        raise Again("Type a value.")
    if answer.startswith(("[", '"')):
        try:
            return tomllib.loads(f"values = {answer}")["values"]
        except tomllib.TOMLDecodeError:
            raise Again('That is no list and no string as TOML writes one, as ["a, b", "c"].') from None
    parts = [part.strip() for part in answer.split(",")]
    return parts if len(parts) > 1 else parts[0]


def listed_values(answer: str) -> list[str]:
    found = values_typed(answer)
    return [found] if isinstance(found, str) else found


def sided(side: str | list[str]) -> list[str]:
    return [side] if isinstance(side, str) else side


def as_side(values: Sequence[str]) -> str | list[str]:
    """One side of a row as setup writes it: one value as it is, several as a list."""
    return values[0] if len(values) == 1 else list(values)


def quoted(value: object) -> str:
    """A value as TOML writes it: a string in double quotes, a whole number, a list and an inline table."""
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")
    if isinstance(value, list):
        return f"[{', '.join(map(quoted, value))}]"
    if isinstance(value, dict):
        return f"{{ {', '.join(f'{key} = {quoted(held)}' for key, held in value.items())} }}"
    return str(value)


def table(name: str, held: Mapping[str, object], keys: Sequence[str]) -> list[str]:
    return [f"[{name}]", *(f"{key} = {quoted(held[key])}" for key in keys if key in held)]


def toml_of(data: Mapping[str, Any]) -> str:
    """Rule 807: the text of the file of a sync config, a function of its data alone: the format, the root with its
    local side and then its side of GitHub, each with its filter, then what is synced, the rows of the attribute
    value mappings and the filter of both sides, every key in the order the schema names it."""
    root = "product" if "product" in data else "project"
    store = "coduck" if "coduck" in data[root] else "files"
    blocks = [[f"format = {data['format']}"]]
    for side, keys in ((store, LOCAL_KEYS), ("github", GITHUB_KEYS)):
        blocks.append(table(f"{root}.{side}", data[root][side], keys))
        if "filters" in data[root][side]:
            blocks.append(table(f"{root}.{side}.filters", data[root][side]["filters"], FILTER_KEYS))
    sync = data.get("sync", {})
    if any(key in sync for key in SYNC_KEYS):
        blocks.append(table("sync", sync, SYNC_KEYS))
    for attribute in syncconfig.MAPPED:
        blocks += [table(f"[sync.value_mappings.{attribute}]", row, ("local", "github")) for row in sync.get("value_mappings", {}).get(attribute, ())]
    if "filters" in sync:
        blocks.append(table("sync.filters", sync["filters"], FILTER_KEYS))
    return "\n\n".join("\n".join(block) for block in blocks) + "\n"


def files_of(glob: str, archive: str | None) -> Config:
    """A sync config that holds no more than the pattern and the archive of its files, for the store of files to
    read them before the sync config is built."""
    none = syncconfig.Filter()
    return Config({}, "product", "files", None, None, None, glob, None, archive, None, None, "", None, syncconfig.POLL_INTERVAL, frozenset(), {}, none, none, none, None, syncconfig.TEXT_MERGES[0])


def folder_in(pattern: str) -> str:
    """The folder of a pattern as the user typed it, with its slash: the path before the first segment that holds a
    wildcard, and nothing for a pattern of the folder setup runs in."""
    found = syncconfig.WILDCARD.search(pattern)
    start = pattern[: found.start()] if found else pattern
    return start[: start.rfind("/") + 1]


def in_use(states: Counter[str], labels: Counter[str]) -> None:
    """Prints the states and the labels that the issues of a local side hold, each with the number of its issues:
    the seven states first, in their order, and the labels that most issues carry."""
    order = [*(state for state in syncvalues.STATES if state in states), *sorted(set(states) - set(syncvalues.STATES))]
    if order:
        print(f"  States in use: {', '.join(f'{state} ({states[state]})' for state in order)}.")
    carried = sorted(labels, key=lambda label: (-labels[label], label))
    if carried:
        more = f", and {len(carried) - SHOWN} more" if len(carried) > SHOWN else ""
        print(f"  Labels in use: {', '.join(f'{label} ({labels[label]})' for label in carried[:SHOWN])}{more}.")


class Setup:
    """Rules 805 to 809: the questions of coduck gh sync setup and the sync config their answers give. It reads
    both sides to show what is there and writes nothing: `local`, `remote` and `sync` grow into the three tables of
    the sync config, and `making` holds the title and the product of a local project that the user asked for, which
    is made only after the last yes."""

    def __init__(self) -> None:
        self.github = syncgithub.GitHub()
        self.root = ""
        self.store = ""
        self.local: dict[str, Any] = {}
        self.remote: dict[str, Any] = {}
        self.sync: dict[str, Any] = {}
        self.making: tuple[str, str] | None = None
        self.catalog: issues.Catalog | None = None
        self.title = ""
        self.board: dict[str, int] = {}
        self.statuses: dict[str, tuple[syncvalues.Status, ...] | None] = {}
        self.total = 0
        self.words: list[str] = []

    def data(self) -> dict[str, Any]:
        """The data of the sync config as the answers so far give it."""
        return {"format": syncconfig.FORMAT, self.root: {self.store: self.local, "github": self.remote}} | ({"sync": self.sync} if self.sync else {})

    def config(self) -> Config:
        """The sync config of the answers so far, refused where a check that needs neither side refuses it."""
        return syncconfig.checked(self.data(), Path.home())

    def kept(self, held: dict[str, Any], key: str, value: object) -> None:
        """Puts a value into a table of the sync config, and leaves the table as it was where the sync config is
        then refused."""
        before = dict(held)
        held[key] = value
        try:
            self.config()
        except syncconfig.Invalid:
            held.clear()
            held.update(before)
            raise

    def coduck(self) -> issues.Catalog:
        """The catalog of the current state repository, read once, as a registration reads it: with two screen names
        that differ, and after the recovery of its log of actions."""
        if self.catalog is None:
            common.screen_names()
            actions.started()
            self.catalog = issues.catalog(state.read(), stamps=False)
        return self.catalog

    def login(self) -> str:
        return syncrun.answered("the login of gh", self.github.login)

    def repository(self, repo: str, rooted: bool = False) -> None:
        """Reads a repository with its issue statuses and shows what the login of gh may do there; refused in the
        words of new where gh cannot read it, where it has no issues and where that login may not write issues.
        Rule 853: the repository that a product sync is rooted in is shown with the number of its issues, which one
        search gives, and with its labels, ten of them and that there are more, of the first page of their list: no
        list of issues is read for either, so the question costs the same for a repository of any size."""
        login = self.login()
        found = syncrun.writable(self.github, login, repo)
        if repo not in self.statuses:
            self.statuses[repo] = syncrun.answered(f"the issue statuses of the repository {repo}", lambda: self.github.statuses(repo))
        statuses = self.statuses[repo]
        held = ""
        if rooted:
            self.total = syncrun.answered(f"the number of issues of the repository {repo}", lambda: self.github.count(repo))
            held = f", {count(self.total, 'issue')}{', counting closed ones' if self.total else ' yet'}"
        print(f"  {f'private{held}.' if found.private else f'public{held}: anyone can read its issues.'} {login} may {'write issues and create labels' if found.push else 'triage issues'} there.")
        print("  The repository has no issue statuses: an issue there is open or closed." if statuses is None else f"  The repository has the issue statuses {joined([status.name for status in statuses])}.")
        if rooted:
            names, goes_on = syncrun.answered(f"the labels of the repository {repo}", lambda: self.github.labels(repo))
            more = ", and more" if goes_on else f", and {len(names) - SHOWN} more" if len(names) > SHOWN else ""
            if names:
                print(f"  Labels: {', '.join(names[:SHOWN])}{more}.")

    def project(self, spec: str) -> None:
        """Reads a GitHub Project with its items and shows its issues by repository and what a project sync leaves
        out; refused where gh cannot read it or its login may not change it. Rule 843: where the answers of GitHub
        name the scopes of the login and project is none of them, it is refused in the sentence of new before
        GitHub is asked for the GitHub Project, whose answer would say the same at length."""
        login = self.login()
        scopes = self.github.scopes()
        if scopes is not None and "project" not in scopes:
            raise common.Refused(syncrun.NO_SCOPE.format(login=login, project=spec))
        ident, title, may = syncrun.answered(f"the GitHub Project {spec} as {login}", lambda: self.github.project(spec))
        if not may:
            raise Again(f"{login}, the login of gh, may not change the GitHub Project {spec}, which a project sync needs.")
        items = syncrun.answered(f"the items of the GitHub Project {spec}", lambda: self.github.items(ident))
        held = Counter(syncplan.repository(item.address) for item in items if item.kind == "issue" and item.address is not None)
        self.title, self.board = title, dict(sorted(held.items(), key=lambda found: (-found[1], found[0])))
        where = f"{count(held.total(), 'issue')}, in {joined([f'{repo} ({number})' for repo, number in self.board.items()])}" if held else "no issues yet"
        print(f'  GitHub Project "{title}": {where}.')
        kinds = Counter(item.kind if item.kind in ("pull request", "draft") else "hidden" for item in items if item.kind != "issue" or item.address is None)
        out = [count(kinds["pull request"], "pull request"), count(kinds["draft"], "draft"), f"{count(kinds['hidden'], 'item')} that {login} may not see"]
        left = [words for words, kind in zip(out, ("pull request", "draft", "hidden"), strict=True) if kinds[kind]]
        if left:
            print(f"  {joined(left)} {'is' if kinds.total() == 1 else 'are'} left out.")

    def on_github(self) -> None:
        """Which repository or which GitHub Project: either where the answers so far allow both, which is so for a
        user who starts from GitHub and for files, and else the one that pairs with the local side."""
        login = self.login()
        wanted = "" if self.store != "coduck" else self.root
        both = f"Type {A_REPOSITORY}, or {A_PROJECT}."
        how = {"": both, "product": f"Type {A_REPOSITORY}.", "project": f"Type {A_PROJECT}."}[wanted]
        what = {"": f"repository or GitHub Project{' on GitHub' if self.store else ''}", "product": "repository on GitHub", "project": "GitHub Project"}[wanted]

        def taken(answer: str) -> None:
            if wanted != "project" and REPOSITORY.fullmatch(answer):
                self.repository(answer, True)
                self.root, self.remote["repo"] = "product", answer
            elif wanted != "product" and syncgithub.PROJECT.fullmatch(answer):
                self.project(answer)
                self.root, self.remote["project"] = "project", answer
            else:
                raise Again(how)

        asked(f"Which {what}? gh runs as {login}.", taken)

    def products(self) -> list[tuple[str, str]]:
        """The products of CoDuck as options, each with the number of its issues."""
        cat = self.coduck()
        held = Counter(thing.value("product") for thing in cat.things["issue"].values() if thing.usable)
        return [(name, count(held[name], "issue")) for name in sorted(cat.things["product"], key=issues.order)]

    def named(self, kind: str, names: Sequence[str]) -> Callable[[str], int]:
        """Reads a product or a project that the user named in full, by its id or by its words."""

        def place(answer: str) -> int:
            found = issues.lookup(self.coduck(), kind, answer)
            if found not in names:
                raise Again(f"{found} is none of these.")
            return names.index(found)

        return place

    def on_this_machine(self) -> None:
        """Where the local issues are: in CoDuck, where it holds a product, as a product or as a project by what
        the side of GitHub is, or in a folder of files."""
        try:
            offered = bool(self.coduck().things["product"])
            why = "holds no product here"
        except (common.Refused, git.GitError, OSError) as error:
            offered, why = False, f"cannot be read here ({error})"
        files = "A folder of Markdown files"
        if not offered:
            print(f"  CoDuck {why}, so the {'issues go to' if self.root else 'local issues are'} a folder of Markdown files.")
            return self.files()
        cat = self.coduck()
        if self.root:
            chosen = (self.root, "files")[menu("Where do its issues go on this machine?", [(f"A {self.root} in CoDuck", ""), (files, "")], 0)]
        else:
            ours = [name for name, thing in cat.things["project"].items() if thing.usable and thing.value("state") == "open"]
            options = [f"A product in CoDuck ({count(len(cat.things['product']), 'product')}, {count(len(cat.things['issue']), 'issue')})", f"A project in CoDuck ({count(len(ours), 'open project')})", files]
            chosen = ("product", "project", "files")[menu("Where are the local issues?", [(label, "") for label in options], 0)]
        return {"product": self.product, "project": self.local_project, "files": self.files}[chosen]()

    def product(self) -> None:
        cat = self.coduck()
        options = self.products()
        names = [name for name, _ in options]
        name = names[menu("Which product?", options, None, self.named("product", names))]
        self.root, self.store, self.local["product"] = "product", "coduck", name
        held = [thing for thing in cat.things["issue"].values() if thing.usable and thing.value("product") == name]
        in_use(Counter(str(thing.value("state")) for thing in held), Counter(label for thing in held for label in thing.items("labels")))

    def local_project(self) -> None:
        """Which open project of CoDuck, or a new one, which is made after the last yes: setup asks for its title
        and its product and names it in the sync config by the name it will get."""
        cat = self.coduck()
        names = [name for name in sorted(cat.things["project"], key=issues.order) if cat.things["project"][name].usable and cat.things["project"][name].value("state") == "open"]
        options = [*((name, f"{count(len(cat.things['project'][name].items('issues')), 'issue')} on its board") for name in names), ("a new project", "")]
        if not names:
            print("  CoDuck holds no open project here, so a new one is made.")
        at = menu("Which project?", options, None, self.named("project", names)) if names else 0
        self.root, self.store = "project", "coduck"
        if at < len(names):
            self.local["project"] = names[at]
            held = [cat.things["issue"][name] for name in cat.things["project"][names[at]].items("issues") if name in cat.things["issue"] and cat.things["issue"][name].usable]
            return in_use(Counter(str(thing.value("state")) for thing in held), Counter(label for thing in held for label in thing.items("labels")))

        def titled(answer: str) -> str:
            if not answer and not self.title:
                raise Again("Type a title.")
            return issues.title_value(answer or self.title)

        title = asked(f"Title of the new project?{f' [{self.title}]' if self.title else ''}", titled)
        about = self.products()
        product = about[menu("Which product is the new project about?", about, None, self.named("product", [name for name, _ in about]))][0]
        self.making = (title, product)
        self.local["project"] = issues.name_for(issues.next_id(cat.taken["project"], issues.instance_letter()), issues.words(title))

    def read_files(self) -> list[syncplan.Local]:
        """The files of the pattern as local issues, read as a sync run reads them, which takes every state word in
        use for one the sync config knows, since the rows that name them come later."""
        expanded = {key: syncconfig.expanded(self.local[key], Path.home()) for key in ("glob", "archive") if key in self.local}
        bare = files_of(expanded["glob"], expanded.get("archive"))
        words = set()
        for path in syncstores.FilesStore(bare, frozenset()).paths():
            try:
                data = Path(path).read_bytes()
            except OSError:
                continue
            if tasks.why_no_text(data) is None:
                words.add(syncstores.value_in(tasks.parse_header(data.decode()), "state"))
        return syncstores.FilesStore(bare, frozenset(syncvalues.STATES).union(word for word in words if word)).read()

    def files(self) -> None:
        """Which files, by a folder or a pattern: setup shows how many files the pattern matches, those that are no
        issue files with what is wrong with each, and the states and labels in use."""

        def taken(answer: str) -> None:
            if not answer:
                raise Again("Type a folder or a pattern.")
            pattern = answer if syncconfig.WILDCARD.search(answer) or answer.endswith(".md") else f"{answer.rstrip('/')}/*.md"
            start = syncconfig.glob_root(syncconfig.expanded(pattern, Path.home()))
            if not start.is_dir():
                raise Again(f"The folder that the pattern {pattern} starts from, {start}, does not exist; the GitHub sync makes no such folder.")
            self.local["glob"] = pattern

        asked("Which files? Type a folder, or a pattern as ~/work/issues/*.md.", taken)
        self.store = "files"
        found = self.read_files()
        held = [local.values for local in found if local.values is not None]
        if len(found) == 1:
            print(f"  1 file matches the pattern, and it is {'an' if held else 'no'} issue file.")
        else:
            print(f"  {count(len(found), 'file')} match the pattern{f', {len(held)} of them issue files' if found else ' yet'}.")
        others = [local for local in found if local.values is None]
        for local in others[:SHOWN]:
            print(f"  No issue file: {local.key}: {local.problem}")
        if len(others) > SHOWN:
            print(f"  And {len(others) - SHOWN} more are no issue files.")
        states = Counter(str(values["state"]) for values in held)
        in_use(states, Counter(label for values in held for label in syncvalues.set_form(values.get("labels"))))
        self.words = [word for word in sorted(states) if word not in syncvalues.STATES]

    def new_issues(self) -> None:
        """Where a new issue is made, where the answers so far leave that open: the repository of a new twin for a
        project sync, and for files the path of a new file and, for a project sync, the archive."""
        if self.root == "project":
            self.twin_repository()
        if self.store == "files":
            folder = folder_in(self.local["glob"])
            home = Path.home()

            def selected(key: str) -> Callable[[str], None]:
                def taken(answer: str) -> None:
                    paths = {name: self.local[name] for name in ("glob", "create_in") if name in self.local} | {key: answer or f"{folder}{'{number}-{slug}.md' if key == 'create_in' else 'archive'}"}
                    syncconfig.new_files_are_selected(f"{self.root}.files", {name: syncconfig.expanded(path, home) for name, path in paths.items()})
                    self.local[key] = paths[key]

                return taken

            asked(f"Where is the file of a new issue made? {{number}} stands for the number of the issue on GitHub and {{slug}} for the words of its title. [{folder}{{number}}-{{slug}}.md]", selected("create_in"))
            if self.root == "project":
                asked(f"Into which folder is a file moved when its twin is taken out of the GitHub Project? [{folder}archive]", selected("archive"))

    def twin_repository(self) -> None:
        """The repository in which a project sync makes a new twin: one that holds issues of the GitHub Project, the
        one that holds most of them by default, or another, which the user types."""
        question = "In which repository is a twin made for an issue that starts here?"
        options = [*((repo, f"holds {count(number, 'issue')} of the GitHub Project") for repo, number in self.board.items()), ("another repository", "")]

        def typed_one(answer: str) -> str:
            if not REPOSITORY.fullmatch(answer):
                raise Again(f"Type {A_REPOSITORY}.")
            self.repository(answer)
            return answer

        def taken(answer: str) -> str:
            at = picked(answer, options, 0)
            if at is not None and at < len(self.board):
                return typed_one(options[at][0])
            return typed_one(answer) if at is None else asked("Which repository? Type it as OWNER/NAME.", typed_one)

        self.remote["create_in"] = asked(options_of(question, options, 0), taken) if self.board else asked(f"{question} Type it as OWNER/NAME.", typed_one)

    def rooted(self, config: Config) -> list[syncplan.Local]:
        """The local issues that the sync config is rooted in: those of its product, those on the board of its
        project, or the issue files of its pattern."""
        if self.store == "files":
            return [local for local in self.read_files() if local.values is not None and syncconfig.selects(config, Path(local.key))]
        found = syncstores.CoduckStore(common.current(), config).read()
        return [local for local in found if local.values is not None and (config.project in local.boards if self.root == "project" else local.product == config.product)]

    def passing_on_github(self, config: Config) -> int:
        """Rule 853: how many issues of the repository of a product sync are in the sync set of the answers so far,
        of those that GitHub lists for what a look of that sync config asks it with (`syncrun.selections`)."""
        repo = self.remote["repo"]
        statuses = self.statuses[repo]
        maps = syncrun.maps_of(config, statuses, None, None)
        held = syncrun.as_github_holds(config, statuses, None)
        asked = syncrun.selections(config, maps, held, statuses, lambda: syncrun.answered(f"the milestones of the repository {repo}", lambda: self.github.milestones(repo)))
        since = syncrun.sent_since(config, None)
        listed = {remote.address: remote for one in asked for remote in syncrun.answered(f"the issues of the repository {repo}", lambda one=one: self.github.changed(repo, since, None, one)).issues}
        world = syncplan.World(
            config=held,
            name="",
            store="",
            locals=(),
            remotes={},
            cached=(),
            maps={repo: maps},
            taken={},
            failed={},
            held=frozenset(),
            now=0.0,
            creates_allowed=0,
            merger=syncstores.merge_texts,
        )
        return len([remote for remote in listed.values() if syncplan.selected_on_github(world, remote)])

    def which_issues(self) -> None:
        """Which issues: all of them, or a part, by any of the three filters, which a line each says above the
        question which one to set (rule 844). For CoDuck it says how many issues the default filter keeps local,
        and after the filters how many issues of each side are in the sync set: the local ones, and for a product
        sync those of the repository. The default filter holds where the local filter names no state, and the
        issues it keeps local are those in inbox or proposed that the filters pass, so that with the number in the
        sync set they add up to the issues the filters pass. The issues of a GitHub Project are read without their
        values, so no filter is counted on them."""
        of = f" of {self.local['product']}" if self.store == "coduck" and self.root == "product" else ""
        part = menu(f"Which issues{of}?", [("all of them", ""), ("a part of them", "")], 0) == 1
        if part:
            print("\n".join(f"  {line}" for line in FILTERS_ARE))
        while part:
            at = menu("Which filter do you set?", [*((label, "") for _, label in FILTERS), ("no more filters", "")], len(FILTERS))
            if at == len(FILTERS):
                break
            self.filter(FILTERS[at][0])
        config = self.config()
        if not self.making and (part or self.store == "coduck"):
            found = self.rooted(config)
            where = {("coduck", "product"): f"issues of {config.product}", ("coduck", "project"): f"issues on the board of {config.project}"}.get((self.store, self.root), "issue files")
            if self.store == "coduck" and config.local.state is None:
                held = len([local for local in found if local.values is not None and local.values.get("state") in syncplan.NOT_TAKEN_ON and all(syncplan.passes(one, local.values, local.boards, None, syncplan.plainly) for one in (config.both, config.local))])
                on = " on the board" if self.root == "project" else ""
                print(f"  {count(held, 'issue')}{on} in inbox or proposed stay{'s' if held == 1 else ''} local, by the default filter." if held else f"  An issue{on} in inbox or proposed stays local, by the default filter; there is none now.")
            if part:
                chosen = len([local for local in found if syncplan.selected_locally(config, local)])
                print(f"  {chosen} of the {len(found)} {where} {'is' if chosen == 1 else 'are'} in the sync set.")
        if part and self.root == "product":
            passing = self.passing_on_github(config)
            print(f"  {passing} of the {self.total} issues of {config.repo} {'is' if passing == 1 else 'are'} in the sync set.")

    def issue_statuses(self) -> tuple[list[str], dict[str, str]]:
        """The repositories whose issues the sync config can hold, the one of a product sync, or the one a new twin
        of a project sync is made in and those of the issues of its GitHub Project, and every issue status of
        theirs by its name, with the first of them that has it. A repository whose issue statuses gh cannot read
        is named with why and left out."""
        repos = [self.remote["repo"]] if self.root == "product" else list(dict.fromkeys([self.remote["create_in"], *self.board]))
        named: dict[str, str] = {}
        for repo in repos:
            try:
                if repo not in self.statuses:
                    self.statuses[repo] = syncrun.answered(f"the issue statuses of the repository {repo}", lambda repo=repo: self.github.statuses(repo))
            except common.Refused as refused:
                print(f"  {refused}")
                continue
            for status in self.statuses[repo] or ():
                named.setdefault(status.name, repo)
        return repos, named

    def statuses_of_filter(self) -> tuple[str, Callable[[list[str]], None]]:
        """The state of the GitHub filter holds issue statuses, not local states: the question that names those an
        issue can be in, and the check that each name typed is one of them. A repository without issue statuses
        reads a name of the built-in table as open or closed, so those are the names there."""
        repos, named = self.issue_statuses()
        has = "This repository has" if len(repos) == 1 else "These repositories have"
        names = list(named) or list(syncvalues.STATUSES)
        if named:
            question = f"Which issue statuses? {has} {joined(names)}. Separate them with commas."
        else:
            stands = "Done stands for an issue closed as completed, Not planned for one closed as not planned, and Todo for an open one"
            question = f"Which issue statuses? {has} none, so name them as GitHub does: {stands}. Separate them with commas."

        def known(found: list[str]) -> None:
            for value in found:
                if value not in names:
                    raise Again(f'"{value}" is none of {joined(names)}.')

        return question, known

    def filter(self, kind: str) -> None:
        """One filter, a sync attribute at a time: the values of which an issue must hold one, or for labels,
        assignees and projects all of them or any one. The state of the GitHub filter is asked for as issue
        statuses, each of which must be one an issue there can be in."""
        table_of = {"sync": self.sync, "local": self.local, "github": self.remote}[kind]
        names = [name for name in FILTER_KEYS[:4] if name in syncconfig.BUILT]
        names += ["projects"] if "projects" in syncconfig.BUILT and (kind == "github" or (kind == "local" and self.store == "coduck")) else []
        names += ["author"] if kind == "github" else []
        if not names:
            print("  This version syncs no sync attribute that this filter can name.")
            return
        held = table_of.setdefault("filters", {})
        while name := asked(f"What must an issue hold to pass it? Name one of {joined(names)}; nothing ends this filter.", one_of(names)):
            every = name in CHOICES and menu(f"All of these {name}, or any one of them?", [("any one of them", ""), ("all of them", "")], 0) == 1
            question, known = f"Which {LISTED.get(name, name)}? Separate them with commas.", None
            if (kind, name) == ("github", "state"):
                question, known = self.statuses_of_filter()

            def taken(answer: str, name: str = name, every: bool = every, known: Callable[[list[str]], None] | None = known) -> None:
                found = listed_values(answer)
                if known is not None:
                    known(found)
                self.kept(held, name, {"all" if every else "any": found} if name in CHOICES else found)

            asked(question, taken)
        if not held:
            del table_of["filters"]

    def what_is_synced(self) -> None:
        """What is synced: every sync attribute this version syncs, or a choice of those that are and those that
        are not."""
        if menu("What is synced?", [("everything this version syncs", ""), ("a choice", "")], 0) == 0:
            return
        built = [attribute for attribute in syncconfig.ATTRIBUTES if attribute in syncconfig.BUILT]
        syncs = f"This version syncs {joined(built)}." if built else "This version syncs no sync attribute yet."

        def taken(key: str) -> Callable[[str], None]:
            def fields(answer: str) -> None:
                if answer:
                    self.kept(self.sync, key, [] if answer == "none" else listed_values(answer))

            return fields

        asked(f"Which sync attributes are synced? {syncs} Separate them with commas; nothing for all of them, none for none.", taken("fields"))
        asked("Which sync attributes are left out? Separate them with commas; nothing for none.", taken("excluded_fields"))

    def state_rows(self) -> list[dict[str, Any]]:
        return self.sync.setdefault("value_mappings", {}).setdefault("state", [])

    def status_row(self, local: str, status: str, named: Mapping[str, str]) -> None:
        """The row for an issue status that the owner of a repository made and that means the same as a local state:
        the issue status arrives as that state, and no other value is carried otherwise than before where a row can
        say so. A state that is the first of its row, of the built-in table or of setup's own, keeps that row with
        the issue status after its own, so the state is written as it was. A state that is not, as paused behind
        todo, gets a row of its own and is written as that issue status from then on. Of a row of the built-in table
        the row keeps the issue statuses that a repository has, since a registration refuses a row that names
        another."""
        rows = self.state_rows()
        held = next((row for row in rows if local in sided(row["local"])), None)
        if held is not None and sided(held["local"])[0] != local:
            held["local"] = as_side([value for value in sided(held["local"]) if value != local])
            held = None
        if held is None:
            left = syncvalues.taken_over("state", self.config().rows["state"], syncvalues.BUILT_IN)[len(rows) :]
            first = next((row for row in left if row.local[:1] == (local,)), None)
            held = {"local": local, "github": []} if first is None else {"local": as_side(first.local), "github": [name for name in first.github if name in named]}
            rows.append(held)
        held["github"] = as_side([*sided(held["github"]), status])

    def word_row(self, word: str, status: str) -> None:
        """The row for a state word of the files that means the same as an issue status: the word is written as
        that issue status, which arrives as the word, as a row written by hand says it. A word joins the row that
        setup wrote for that issue status, since a value stands in one row only on each side."""
        rows = self.state_rows()
        held = next((row for row in rows if status in sided(row["github"])), None)
        if held is None:
            rows.append({"local": word, "github": status})
        else:
            held["local"] = [*sided(held["local"]), word]

    def carried(self, names: Sequence[str]) -> dict[tuple[str, str], str]:
        """How the rows so far and the built-in table carry a state, in words: for each local state what it is
        written as on GitHub, and for each issue status named what it arrives as; without a name, for a repository
        without issue statuses, what an issue that is open or closed arrives as."""
        found = syncvalues.value_map("state", self.config().rows["state"], statuses=[syncvalues.Status(name, None, name, "") for name in names] or None)
        there = {name: f'the issue status "{name}"' for name in names} or {word: f"an issue that is {words}" for word, words in PLAINLY.items()}
        said = {}
        for local in (*self.words, *syncvalues.STATES):
            written = found.github_of(local)
            said["local", local] = f'the state "{local}" has no counterpart on GitHub' if written is None else f'the state "{local}" is written as {there[written]}'
        for value, words in there.items():
            arrives = found.local_of(value)
            said["github", value] = f"{words} has no counterpart here" if arrives is None else f'{words} arrives as the state "{arrives}"'
        return said

    def told(self, before: Mapping[tuple[str, str], str], names: Sequence[str]) -> None:
        """Says in a line what the row just written changed: what is written as what, and what arrives as what."""
        changed = [words for key, words in self.carried(names).items() if before[key] != words]
        if changed:
            print(f"  So {joined(changed)}.")

    def values(self) -> None:
        """Which values mean the same: nothing where the built-in table of states fits. For an issue status that
        the owner of a repository made, setup shows the local states and writes a row for the one the user chose;
        none is the default, which leaves the issue status without a counterpart. For a state word of the files
        that is none of the seven states it shows the issue statuses, in a repository without them those of the
        built-in table with what an issue is there for each, and writes a row for the one the user chose; that
        question has no default, since a word without a row is no state the sync config knows, and its files are
        no issue files. After each row it says what the row changed."""
        if "state" not in self.config().fields:
            return
        repos, named = self.issue_statuses()
        these = "this repository" if len(repos) == 1 else "both repositories" if len(repos) == 2 else f"the {len(repos)} repositories"
        has = "this repository has" if len(repos) == 1 else "these repositories have"
        if not named:
            print(f"States: {has} no issue statuses, so a state goes by open and closed.")
        names = list(named)
        ours = [*syncvalues.STATES, *self.words]
        made = [name for name in named if not any(name in row.github for row in syncvalues.BUILT_IN)]
        for name in made:
            at = menu(f'The issue status "{name}" of {named[name]} has no counterpart among the local states. Which state means the same?', [*((state, "") for state in ours), (NO_COUNTERPART, "")], len(ours))
            if at < len(ours):
                before = self.carried(names)
                self.status_row(ours[at], name, named)
                self.told(before, names)
        theirs = [(name, "") for name in names] or [(name, PLAINLY[syncvalues.plain_of((name,))[0]]) for name in syncvalues.STATUSES]
        which = "Which issue status means the same?" if named else f"Which issue status means the same? {has.capitalize()} none, so each stands for an issue that is open or closed."
        for word in self.words:
            if any(word in sided(row["local"]) for row in self.sync.get("value_mappings", {}).get("state", ())):
                continue
            at = menu(f'The state "{word}" of your files has no counterpart on GitHub. {which}', [*theirs, (NO_ISSUE_FILES, "")])
            if at < len(theirs):
                before = self.carried(names)
                self.word_row(word, theirs[at][0])
                self.told(before, names)
        if named and not made and not self.words:
            print(f"States: the built-in table fits the issue statuses of {these}.")

    def setting(self, held: dict[str, Any], key: str, question: str, read: Callable[[str], object] = str) -> None:
        """A setting that the return key leaves out of the sync config, and that a typed value puts into it, also
        where that is the value it has when it is left out."""

        def taken(answer: str) -> None:
            if answer:
                self.kept(held, key, read(answer))

        asked(question, taken)

    def more_settings(self) -> None:
        """More settings, asked only after a yes: since, text_merge, poll_interval, for CoDuck the login that the
        user's name stands for, for a product sync another product for a new local issue and another repository
        for a new twin, and rows of an attribute value mapping."""
        if not agreed("More settings?", False):
            return

        def seconds(answer: str) -> int:
            if not (answer.isascii() and answer.isdigit()):
                raise Again(f"Type a whole number of seconds, {syncconfig.LEAST_POLL_INTERVAL} or more.")
            return int(answer)

        def another(answer: str) -> str:
            if not REPOSITORY.fullmatch(answer):
                raise Again(f"Type {A_REPOSITORY}.")
            self.repository(answer)
            return answer

        self.setting(self.sync, "since", "Leave out issues without a twin that were last changed before a date? Type the date as 2026-01-31, or nothing for none.")
        self.setting(self.sync, "text_merge", f"When both sides changed a text and the two merge by lines: auto writes the merge, confirm waits for you. [{syncconfig.TEXT_MERGES[0]}]")
        self.setting(self.remote, "poll_interval", f"How many seconds pass between two requests to GitHub for changes? [{syncconfig.POLL_INTERVAL}]", seconds)
        if self.store == "coduck":
            reviewer = common.screen_names().web
            if reviewer is not None:
                print(f"  Your name in CoDuck is {reviewer}.")
            self.setting(self.remote, "username", f"Which login on GitHub does your name in CoDuck stand for? [{self.login()}, the login of gh]")
        if self.store == "coduck" and self.root == "product":
            self.setting(self.local, "create_in", f"Which product does a new local issue get? [{self.local['product']}]", lambda answer: issues.lookup(self.coduck(), "product", answer))
        if self.root == "product":
            self.setting(self.remote, "create_in", f"In which repository is a new twin made? [{self.remote['repo']}]", another)
        names = [attribute for attribute in syncconfig.MAPPED if attribute in syncconfig.BUILT]
        while names and (attribute := asked(f"A row of an attribute value mapping, for values that mean the same? Name its sync attribute, one of {joined(names)}; nothing for no more rows.", one_of(names))):
            local = asked("Which local value? Several are separated by commas, and the first is the one written.", values_typed)
            github = asked("Which value on GitHub? Several are separated by commas, and the first is the one written.", values_typed)
            rows = self.sync.setdefault("value_mappings", {}).setdefault(attribute, [])
            rows.append({"local": local, "github": github})
            try:
                self.config()
            except syncconfig.Invalid as invalid:
                rows.pop()
                print(f"  {invalid}")
        mappings = {attribute: rows for attribute, rows in self.sync.get("value_mappings", {}).items() if rows}
        self.sync.pop("value_mappings", None)
        if mappings:
            self.sync["value_mappings"] = mappings

    def name(self) -> str:
        """The name of the sync config, by default the words of its local side where that is a name no sync config
        has. Rule 844: where a sync config has that name, a line above the question says so, since the question
        then shows no default."""
        rows = {row["name"]: row for row in syncdb.Db().configs()}
        if self.store == "files":
            words = issues.words(syncconfig.glob_root(syncconfig.expanded(self.local["glob"], Path.home())).name)
        else:
            words = issues.words_of(self.local[self.root])
        default = words if common.REPOSITORY_NAME.fullmatch(words) and words not in rows else ""
        taken_by = [f"  A sync config {words} {'was registered and is retired, and its name stays taken' if rows[words]['retired'] is not None else 'is registered already'}."] if words in rows else []

        def taken(answer: str) -> str:
            name = answer or default
            if not name:
                raise Again("Type a name.")
            if common.REPOSITORY_NAME.fullmatch(name) is None:
                raise Again(f"{name} is no name of a sync config: a to z, digits and single hyphens, at most 40 characters.")
            if name in rows:
                raise Again(f"There was a sync config {name}, which is retired, and its name stays taken." if rows[name]["retired"] is not None else f"There is a sync config {name} already, and a sync config never changes.")
            return name

        return asked([*taken_by, f"Name of the sync config?{f' [{default}]' if default else ''}"], taken)

    def file(self, name: str) -> Path:
        """The file the sync config is kept in, which is the user's own: by default NAME.toml in the folder setup
        runs in. A path that is taken is refused at once."""

        def taken(answer: str) -> Path:
            path = Path(os.path.abspath(Path(answer or f"{name}.toml").expanduser()))
            if path.exists() or path.is_symlink():
                raise Again(f"{path} is there already, and setup writes over no file.")
            if not path.parent.is_dir():
                raise Again(f"The folder {path.parent} does not exist.")
            return path

        return asked(f"In which file is it kept? [{name}.toml]", taken)

    def questions(self) -> tuple[str, Path, str]:
        """Rule 808: the questions in their order, from the side the user starts from, each left out where the
        answers so far settled it; answers the name, the file and the text of the sync config."""
        ways = ["From GitHub: a repository or a GitHub Project whose issues I want here", "From this machine: issues that I want on GitHub"]
        if menu("Where do you start?", [(way, "") for way in ways]) == 0:
            self.on_github()
            self.on_this_machine()
        else:
            self.on_this_machine()
            self.on_github()
        self.new_issues()
        self.which_issues()
        self.what_is_synced()
        self.values()
        self.more_settings()
        name = self.name()
        return name, self.file(name), toml_of(self.data())


def setup_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Build a sync config by questions and register it. It is for a person at a terminal: an agent or a script writes the sync config as a TOML file and registers it with coduck gh sync new NAME FILE. "
        "It asks one question at a time, from the side you start from, GitHub or this machine, and shows before each what both sides hold: where you start; which repository or GitHub Project; "
        "which product or project in CoDuck, or which folder of Markdown files; where a new issue is made; which issues, all of them or those that the filters pass; what is synced; "
        "which state and which issue status mean the same, where the built-in table has no counterpart for one; more settings, only after a yes; the name; and the file the sync config is kept in, which is yours to keep. "
        "The return key takes the default where a question has one, which it shows; a question that names a thing has none and is asked again. It then prints the sync config, runs the checks of coduck gh sync new, prints what a first sync run would create on each side with the links of coduck gh sync plan, "
        "asks once more where the repository in which twins are made is public, and asks whether to register. It writes nothing before the yes to that last question: after it, it makes a local project that you asked for, writes the file, and registers the sync config. "
        "A no ends it with 0, and an end of the input or an interrupt with 1, each with nothing written. It makes no product, no repository and no GitHub Project. "
        "It needs gh, GitHub's command line program, on the PATH."
    )


def setup_command(args: argparse.Namespace) -> int:
    """Rules 805 and 806: asks the questions of setup at a terminal, prints the sync config their answers give, runs
    the checks of new, prints what a first sync run would create with the links of plan, and asks, for a public
    repository once more, whether to register it. Nothing is written before the yes to its last question: then the
    local project that the user asked for is made, as coduck project new makes one, the file is written, and the
    sync config is registered from its bytes once the checks of new held again."""
    if not sys.stdin.isatty():
        raise common.Refused(NO_TERMINAL)
    setup = Setup()
    try:
        name, file, text = setup.questions()
        print("\n" + "\n".join(f"  {line}" if line else "" for line in text.splitlines()) + "\n")
        sys.stdout.flush()
        raw = text.encode()
        making = None if setup.making is None else setup.local["project"]
        found = syncrun.registration(name, raw, None, making)
        try:
            print(NEW_BOARD.format(project=making) if making else "\n".join(syncplan.summary_lines(syncrun.first_plan(found))))
        except common.Refused as refused:
            print(f"The plan of a first sync run cannot be made now: {refused}; once the sync config is registered, coduck gh sync plan {name} prints it.")
        public = f"The repository {found.config.create_repo} is public: anyone can read everything that is synced there. Go on?"
        if (found.public and not agreed(public, False)) or not agreed("Register it?", True):
            print(NOTHING)
            return 0
    except (EOFError, KeyboardInterrupt):
        print()
        raise common.Refused(STOPPED) from None
    if setup.making is not None:
        title, product = setup.making
        made = state.write(state.writer(args.caller), issues.create_project_change(product, title, "", name=setup.local["project"]))
        print(f"created project {made['name']}, open")
    try:
        with open(file, "xb") as written:
            written.write(raw)
    except OSError as error:
        raise common.Refused(f"the sync config cannot be written to {file}: {error.strerror or error}; nothing was registered") from None
    print(f"wrote {file}")
    try:
        again = syncrun.registration(name, raw, None)
        if again.public and not found.public:
            raise common.Refused(f"the repository {again.config.create_repo}, in which the sync config creates twins, is public now, so anyone can read everything that is synced there")
    except common.Refused as refused:
        raise common.Refused(f"{refused}; the sync config is in {file}, and coduck gh sync new {name} {file} registers it once that is mended") from None
    with writing(f"the sync config is not registered: it is in {file}, and coduck gh sync new {name} {file} registers it"):
        syncrun.kept(again, sys.stdout)
    return 0


def new_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Register the sync config in FILE, a TOML file of format 1, under NAME, and write nothing to either side: no issue, no file and nothing on GitHub. "
        "After the line of the registration it prints what a first sync run would do, as coduck gh sync plan does; where that plan cannot be made just then, as where gh does not reach GitHub, it says so in a line and ends with 0 all the same, since the sync config is registered. "
        "It is refused where a check fails: the file fits the format; no sync config has the name, retired or not; the product it names, and the one a new local issue gets, are products of the current state repository, "
        "or the project it names is a project there, or for files the folder that the pattern starts from exists; no other sync config of the same local issue store, not retired, maps a value of the same sync attribute to another value; "
        "gh reads the repository it names and the one in which it creates twins, each has issues, and the login of gh may push there or triage its issues; "
        "for a sync config rooted in a project, gh has the scope project, reads the GitHub Project, and its login may change it; gh reads each GitHub Project that the GitHub filter names; "
        "and every issue status that a row names is one of the repository, and so is every state that the GitHub filter names, which is open or closed where the repository has no issue statuses. Where the repository in which it creates twins is public, it is refused without -y. "
        "The sync of a project has not been run against GitHub yet. "
        "A sync config never changes once it is registered: to change one, register a new one with -r OLD, which is refused while OLD has an open step, as coduck gh sync retire OLD is. "
        "One for CoDuck belongs to the state repository that is current now, and one for files reads and writes no state repository. "
        "It needs gh, GitHub's command line program, on the PATH, with a login for GitHub: without one it is refused in words that name gh auth login."
    )
    sub.add_argument("-r", dest="replaces", metavar="OLD", help="the sync config that NAME takes the place of: OLD is retired, and NAME goes on from the time up to which OLD read GitHub")
    sub.add_argument("-y", dest="public", action="store_true", help="register it though the repository in which it creates twins is public, where anyone can read everything that is synced")
    sub.add_argument("name", metavar="NAME", help="the name of the sync config: a to z, digits and single hyphens, at most 40 characters")
    sub.add_argument("file", metavar="FILE", help="the sync config, a TOML file")


def new_command(args: argparse.Namespace) -> int:
    """Rules 715 to 721: registers the sync config in FILE under NAME."""
    with writing():
        return syncrun.register(args.name, Path(args.file), args.replaces, args.public, sys.stdout)


def list_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Print every sync config of this machine, by name, a line each: whether it is a product sync or a project sync, its local side, for CoDuck with the state repository it belongs to, "
        "its side of GitHub, the time its last sync run ended, how many open items it has, and whether it is retired. "
        "A sync config whose file beside the database is gone or changed since it was registered is listed too, with what is wrong in the place of its two sides. "
        "With ISSUE, print only the sync configs that have that issue in one of their sets, each with the names of those sets: local, paired or missing_remote for a local issue, and gh or missing_local for an issue on GitHub. "
        "The local side is read as it is and GitHub as a sync run last read it. A sync config that is retired, or whose file cannot be read, has no sets, "
        "and a sync config for CoDuck is asked only where it belongs to the current state repository. An ISSUE that names no issue is refused. "
        f"{READS_ONLY} Without ISSUE it reads no screen name and no state repository; with ISSUE it reads both where a sync config is for the current state repository."
    )
    sub.add_argument(
        "-j",
        dest="json",
        action="store_true",
        help="print JSON: format, and configs, each with name, kind (product or project), store (coduck or files), local (the product, the project or the pattern), github (the repository or the GitHub Project), "
        "both null where its file cannot be read, retired, registered, last_run, a time or null, open_items, a number, and with ISSUE sets, the names of its sets that hold the issue",
    )
    sub.add_argument(
        "issue",
        nargs="?",
        metavar="ISSUE",
        help="an issue, to print only the sync configs that have it in one of their sets, with those sets: an issue on GitHub as OWNER/NAME#N, or a local issue, for CoDuck by its name, its id or its words and for files by its path",
    )


def entry_of(db: syncdb.Db, row: dict, config: Config | None) -> dict:
    """Rule 722: one sync config as list -j gives it, its two sides null where its file cannot be read."""
    last = syncrun.last_run(db, row["name"])
    return {
        "name": row["name"],
        "kind": row["kind"],
        "store": row["store"],
        "local": None if config is None else config.glob if config.store == "files" else config.product if config.root == "product" else config.project,
        "github": None if config is None else syncrun.github_side(config),
        "retired": row["retired"] is not None,
        "registered": row["registered"],
        "last_run": None if last is None else last["at"],
        "open_items": len(db.open_items(row["name"])),
    }


def line_of(entry: dict, local: str) -> tuple[str, ...]:
    """Rule 722: the cells of the line of one sync config, with its sets where list was given an issue. `local` is
    its local side, or what is wrong with its file."""
    items = entry["open_items"]
    return (
        entry["name"],
        f"{entry['kind']} sync",
        local,
        entry["github"] or "",
        "never run" if entry["last_run"] is None else f"last run {entry['last_run']}",
        "no open items" if items == 0 else "1 open item" if items == 1 else f"{items} open items",
        *(["in " + ", ".join(entry["sets"])] if "sets" in entry else []),
        "retired" if entry["retired"] else "",
    )


def list_command(args: argparse.Namespace) -> int:
    """Rule 722: every sync config of the machine, by name, and with ISSUE those that have it in one of their sets,
    each with the names of those sets. A sync config whose file cannot be read as it was registered is a problem of
    that sync config alone: it is listed with what is wrong, and the others are listed as ever."""
    db = syncdb.Db()
    held = None if args.issue is None else syncrun.holding(args.issue)
    entries, lines = [], []
    for row in db.configs():
        if held is not None and row["name"] not in held:
            continue
        raw, wrong = as_kept(db, row)
        config = None
        if raw is not None:
            try:
                config = syncconfig.checked(syncconfig.parsed(raw.decode()), Path.home())
            except common.Refused:
                wrong = "its file is no sync config that this version reads"
        entry = entry_of(db, row, config) | ({} if held is None else {"sets": held[row["name"]]})
        entries.append(entry)
        lines.append(line_of(entry, wrong if config is None else syncrun.local_side(config, row["repository"])))
    if args.json:
        printed({"format": FORMAT, "configs": entries})
    else:
        columns(lines)
    return 0


def show_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Print the sync config NAME as it was registered: its digest, the time it was registered, for CoDuck the state repository it belongs to, the sync config it took the place of, whether it is retired, "
        "its last sync run with the exit status it ended with, and after an empty line the file it was registered from, byte for byte. "
        f"It is refused for a name that is not registered, and where that file is gone or changed since. {READS_ONLY} It reads no screen name."
    )
    sub.add_argument(
        "-j",
        dest="json",
        action="store_true",
        help="print JSON: format, name, digest, registered, retired, replaces, the sync config it took the place of or null, config, the sync config as data, and last_run, null or its at and its status, the exit status it ended with",
    )
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def show_command(args: argparse.Namespace) -> int:
    """Rule 723: one sync config as it was registered, with its digest, when it was registered and its last sync
    run. The bytes of its file are read once, held to the digest, and printed as they are."""
    db = syncdb.Db()
    row = syncrun.registered(db, args.name)
    raw, wrong = as_kept(db, row)
    if raw is None:
        mend = "" if row["retired"] is not None else f"; coduck gh sync new -r {args.name} NAME FILE registers its file again, under a new name in its place"
        raise common.Refused(f"the sync config {args.name} cannot be shown as it was registered: {wrong} ({db.file_of(args.name)}){mend}")
    last = syncrun.last_run(db, args.name)
    if args.json:
        printed({"format": FORMAT, "name": args.name, "digest": row["digest"], "registered": row["registered"], "retired": row["retired"] is not None, "replaces": row["replaces"], "config": syncconfig.parsed(raw.decode()), "last_run": last})
        return 0
    lines = [
        f"sync config {args.name}",
        f"digest: {row['digest']}",
        f"registered: {row['registered']}",
        *([] if row["repository"] is None else [f"state repository: {row['repository']}"]),
        *([] if row["replaces"] is None else [f"replaces: {row['replaces']}"]),
        *([] if row["retired"] is None else ["retired"]),
        "last run: never" if last is None else f"last run: {last['at']}, exit {last['status']}",
        "",
    ]
    sys.stdout.write("\n".join(lines) + "\n")
    sys.stdout.flush()
    sys.stdout.buffer.write(raw)
    return 0


def plan_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Print what a sync run of the sync config NAME would do, and write nothing: not to GitHub, not locally, and not to the database of the GitHub sync or its sync log. "
        "It reads both sides, the local issues as they are and of GitHub what changed since the sync config last read it, and prints the sizes of the sets of the sync config and every step a sync run would take, in the order it would take them: "
        "the pairs it would take into the pairs cache or drop from it, each issue it would create, with the repository of a new twin and the product or the path of a new local issue, each sync attribute it would write to either side, with its value before and after, "
        "for a sync config rooted in a project each issue it would put into the project or take out of it on either side, and each file it would move into the archive or back, "
        "and for issues in CoDuck each message of a mirrored thread it would post and each comment of a twin it would bring in. "
        "After the steps it lists the open items a sync run would leave, as a conflict or a merged text that waits, each in the line the report of a sync run prints for it, and it ends with 0 also where it lists one. "
        "Where it would create issues, it prints a link for each side to look at them first: for issues in CoDuck the Issues list of CoDuck's page at http://localhost:8090 with the product and the labels of the sync config, "
        "which can show more than a sync run would create, as proposed issues and issues that have a twin, and it says how many; for issues on GitHub the list of the repository's issues with a search text of the filters. For files there is no link, and the paths are printed. "
        "The steps it prints are the exact ones; the links are for looking. It is refused as coduck gh sync run is, but that it takes no lock: it also works while a sync run goes. It needs gh, GitHub's command line program, on the PATH, with a login for GitHub: without one it is refused in words that name gh auth login."
    )
    sub.add_argument(
        "-j",
        dest="json",
        action="store_true",
        help="print JSON: format, config, sets, with gh, local, paired, missing_remote and missing_local, each a list of issues, a local issue as local and an issue on GitHub as github; steps, each with step, local, github, attribute, from, to and where, an issue status in from and to by its name; "
        "links, with local and github, each an address or null, and shown_too_many; not_issue_files, each with path, problem and github; open_items, each with kind, local, github, attribute and since, which is null; and creates_left",
    )
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def plan_command(args: argparse.Namespace) -> int:
    """Rule 733: prints the plan of a sync run of the sync config NAME, and writes nothing."""
    document, names = syncrun.plan_document(args.name)
    if args.json:
        printed(document)
    else:
        sys.stdout.write("".join(f"{line}\n" for line in syncplan.plan_lines(document, names)))
    return 0


def run_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Make one sync run of the sync config NAME. It first finishes what an earlier sync run of NAME began and did not complete, which writes a twin field and commits a pair, or writes the address of its comment into a message of a mirrored thread, and nothing else, "
        "but that for a sync config rooted in a project it also puts a new twin into the GitHub Project and takes a step of the project that was begun and not made; then it reads both sides and works out its plan, as coduck gh sync plan prints it. "
        "Without -y it prints the plan and asks Write this? [y/N], and writes after y or yes alone, what the plan showed and no more: an issue that changed on either side after the plan was made is skipped and named, and the next sync run shows it. "
        "An interrupt at that question ends it with 130 and one line on standard error, with nothing of the plan written. "
        "A plan that holds no write to either side is carried out without a question. Where standard input is no terminal, as for an agent, a script or a timer, it prints the plan, writes nothing and ends with 3 where the plan holds a write. "
        "With -y it prints no plan, asks nothing, and goes round, reading both sides again after it wrote, until a round writes nothing, three rounds at most. A sync run given -y, as one whose question was answered with yes, is kept as the agreement to what the sync config creates, also where its plan held nothing to write. "
        "It writes one request at a time, with a second after each write to GitHub, and creates 400 issues on GitHub in an hour at most; the creates beyond that are left for a later sync run. "
        "A conflict or a failure does not stop it: every other sync attribute and pair is merged. It then prints its report: what it wrote to each side, what it created, the messages of mirrored threads it posted, the comments it brought in and the edits of comments it took into their messages, "
        "what stays local because GitHub cannot take it, the pairs it found, dropped or followed to another repository, what it skipped, what failed, the open items it left, and the folder of open items, which it wrote. "
        "Exit 0 where nothing is left, and 3 where something is: an open item, a plan that holds a write and was not carried out, a step that failed or stayed open, an issue that was skipped, or creates left for a later sync run. "
        "It is refused, exit 1, while another sync run goes on this machine, where gh cannot reach GitHub, the repository or the GitHub Project, where the product or the project that the sync config names is gone, for files where the folder that the pattern starts from is gone, "
        "for a sync config for CoDuck while another state repository is the current one, and for a sync config that is retired. "
        "It ends with 1 as well, after a report that names the step, where it could not finish a step that an earlier sync run left open since its lookup on GitHub failed, as a create without an answer where gh cannot list the issues its login created, to see whether GitHub made the twin; it plans nothing over such a create. "
        "A post without an answer whose comment gh cannot look up, and a step of a project whose lookup gets no answer and that the plan does not finish either, end it with 1 as well, after its plan was carried out. It needs gh, GitHub's command line program, on the PATH, with a login for GitHub: without one it is refused in words that name gh auth login."
    )
    sub.add_argument(
        "-j",
        dest="json",
        action="store_true",
        help="print JSON, one document: where the sync run printed its plan and wrote nothing, that of coduck gh sync plan -j; else its report, with format, config, run, status, pushed and pulled, each with local, github, attribute, from and to, an issue status by its name, "
        "created, with local and github, each a list with local, github and where, edited, the edits of comments taken into their messages, posted and received, each with local, github, comment and message, conflicts, stays_local, with local, github, attribute and value, left, edits, moved, renamed, dropped, skipped, not_issue_files, open_items, "
        "failures, each with local, github, attribute, step and answer, and for a post that failed message, the id of its message, creates_left and folder. "
        "At a terminal the plan and the question then go to standard error",
    )
    sub.add_argument("-y", dest="yes", action="store_true", help="write without asking, and go round until nothing is left to write")
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def run_command(args: argparse.Namespace) -> int:
    """Rules 730 to 732: one sync run of the sync config NAME, which asks at a terminal, writes without asking with
    -y, and prints its plan and writes nothing where nobody can answer."""
    asked = syncrun.Asked("yes" if args.yes else "terminal" if sys.stdin.isatty() else "none")
    return syncrun.run(args.name, asked, args.json, sys.stdout)


def watch_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Run until stopped, and make a sync run of the sync config NAME, one for issues in CoDuck, whenever something changed: one as it starts; "
        "one for each change of a local issue that the sync config syncs, an issue that its last sync run had in its sync set or merged with its twin, or that is in its sync set after the change, "
        "made under another name than gh-sync, under which the sync itself writes; "
        "for a project sync, one for each change of the board of its project; one at every poll of GitHub, the poll_interval of the sync config in seconds after its last sync run ended; "
        "and one at once when a choice for an open item of such an issue is recorded from another terminal, as take and retry of coduck gh sync record one. "
        "A change of any other issue starts none, as one of an issue that only another sync config syncs. "
        "Each sync run writes without asking and goes round as coduck gh sync run -y does, and waits while another sync run goes on this machine, where coduck gh sync run is refused. "
        "It never makes the first creates of a sync config: until one coduck gh sync run NAME was agreed to, at its question or with -y, it creates no issue on either side and says so once, on standard error, "
        "and a sync run of it that held a create back ends with 3, as coduck gh sync show says of the last sync run. A sync run that was given -y is that agreement also where its plan held nothing to write; one without -y whose plan held nothing to write asked nothing and is none. "
        "It prints one line for each step of a sync run once the step ended, the line that coduck gh sync log prints for the entry that says done or failed, "
        "and one line for each open item when it arises: open item, its kind, the local issue, the twin and the sync attribute. A sync run that had nothing to do prints nothing. "
        "An open item does not stop it: settle it from another terminal. Exit 130 on an interrupt, and 1, with the reason on standard error, once it can no longer work: gh is no longer on the PATH, or has no login for GitHub, which is said in words that name gh auth login; "
        "GitHub refuses gh the repository or the GitHub Project, or the list of the issues its login created where an earlier sync run left a create without an answer; "
        "the product or the project that the sync config names is gone; the sync config was retired; or its output was closed, "
        "where a sync run that goes then is carried to its end first. A gh that got no answer from GitHub, as one that is off the network, is waited out, "
        "also where it is that list which got no answer: one line on standard error, and no sync run before the next poll. "
        "It works on the state repository that was current when it started. It is refused for a sync config for files: run coduck gh sync run NAME at an interval, as from a timer, or from a watcher of the files. "
        "It needs gh, GitHub's command line program, on the PATH."
    )
    sub.add_argument(
        "-j",
        dest="json",
        action="store_true",
        help="print each entry of the sync log that a sync run writes, as it is written, one JSON object on a line: config, the sync config, and the fields of an entry of coduck gh sync log -j, "
        "at, run, digest, step, step_id, local, github, attribute, from, to, login, result and answer; and nothing else: no line for an open item, "
        "of which a conflict, a merged text that waits and a twin that is gone each are an entry, and which coduck gh sync list counts",
    )
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def watch_command(args: argparse.Namespace) -> int:
    """Rules 785 to 790: the watch of the sync config NAME. Before each sync run it checks again what the row of
    the command checks before anything else, that gh is on the PATH: no module of the GitHub sync looks a program
    up, so the check comes from the row."""
    command = args.command

    def present() -> None:
        if command.first is not None:
            command.first(command.words)

    return syncrun.watch(args.name, args.json, sys.stdout, present)


# What waits for the user: status, diff, take and retry.

RECORDS_ONLY = (
    "It only records the choice: it writes neither side, asks GitHub nothing, needs no gh, reads no screen name and takes no lock, so it also works while a sync run goes. "
    "It writes the database, so while a sync run has a write of it open it waits, and is refused where that write does not end."
)
ISSUE = "the local issue of the pair: an issue of the current state repository as coduck issue names one, in full, by its id or by its words, or a file by its path, absolute or from this folder"
# How each kind of open item is settled, after its mark.
SETTLES = {
    "conflict": "a conflict. coduck gh sync diff ISSUE ATTRIBUTE prints both values and the sync base, and coduck gh sync take ISSUE ATTRIBUTE local, or github, takes one of them; for a text, a file of your own can take their place.",
    "waits": "a merged text that waits. coduck gh sync take ISSUE text merged takes the merge, and local, github or a file of your own takes another text.",
    "failure": "a failure that stays. Take its cause away, then coduck gh sync retry ISSUE makes the next sync run try again.",
    "gone": "a twin that is gone. Empty the twin field of the local issue to get a new twin, or write another issue into it.",
    "not-issue-file": "a paired file that is no issue file any more, or an issue with a twin that CoDuck cannot read. Mend its header.",
    "named-twice": "a twin that is named twice. Change or empty the twin fields until one local issue names it.",
}


def attributes(valued: bool) -> list[str]:
    """The sync attributes this version syncs, in their order: those in which a pair holds a value on each side, or
    all of them."""
    return [attribute for attribute in (syncplan.VALUED if valued else syncconfig.ATTRIBUTES) if attribute in syncconfig.BUILT]


def status_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Print what waits for you in the sync config NAME: each open item that its last sync run left, a line each, with its mark, the local issue, its twin, the sync attribute, or a hyphen, for a post that GitHub refused the id of its message, and since when it waits; "
        "then the folder of open items, which that sync run wrote, or that there is none where no sync run wrote one, and how each kind among them is settled. "
        "The marks: C, a conflict, a sync attribute that both sides changed to different values or that differs in a pair with no sync base; W, a text that merged by lines and waits, with text_merge = \"confirm\"; "
        "F, a failure that stays, a write that GitHub or the local issue store refused, a message of a mirrored thread that GitHub refused to take, or a twin that gh may not read; G, a twin that is gone; "
        "H, a paired file that is no issue file any more, or an issue with a twin that CoDuck cannot read; and T, a twin that two or more local issues name. "
        "The folder holds the file STATUS, a line for each open item and for each thing that sync run wrote or created, and for each pair whose text is open a folder with local.md, github.md, base.md and merged.md. "
        f"Exit 3 while an open item remains, and 0 otherwise. {READS_ONLY}"
    )
    sub.add_argument("-j", dest="json", action="store_true", help="print JSON: format, config, folder, the path of the folder of open items, or null where no sync run wrote one, and open_items, each with kind (conflict, waits, failure, gone, not-issue-file or named-twice), local, github, attribute and since, the time it arose, and for a post that GitHub refused message, the id of its message")
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def status_command(args: argparse.Namespace) -> int:
    """Rules 755, 757 and 833: prints the open items that the last sync run of the sync config NAME left, that of
    a post which GitHub refused with the id of its message, and ends with 3 while one remains. It names the folder of open items only where one is there: a sync run writes it once it
    carried a plan out, so a sync config that never ran has none."""
    db = syncdb.Db()
    row = next((row for row in db.configs() if row["name"] == args.name), None)
    if row is None:
        raise common.Refused(syncdb.unknown(args.name))
    refused = syncrun.refused_messages(db, row["store_key"])
    items = [item | ({"message": refused[item["local"]]} if (item["kind"], item["attribute"]) == ("failure", "comments") and item["local"] in refused else {}) for item in db.open_items(args.name)]
    written = syncdb.open_folder(args.name)
    folder = str(written) if written.is_dir() else None
    if args.json:
        printed(syncplan.status_json(args.name, folder, items))
        return 3 if items else 0
    print(f"sync config {args.name}: {'no open items' if not items else '1 open item' if len(items) == 1 else f'{len(items)} open items'}")
    columns([(syncplan.MARKS[item["kind"]], item["local"] or "-", item["github"] or "-", (item["attribute"] or "-") + syncplan.message_words(item), f"since {item['since']}") for item in items])
    print(f"folder: {folder}" if folder is not None else f"folder: none: no sync run of {args.name} has written one")
    for kind, mark in syncplan.MARKS.items():
        if any(item["kind"] == kind for item in items):
            print(f"{mark}: {SETTLES[kind]}")
    return 3 if items else 0


def diff_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Print, for the pair of ISSUE, the local value, the value on GitHub and the sync base of each sync attribute in which the two differ, or of ATTRIBUTE alone, whether it differs or not. "
        "The sync base is what each side held when the two were last equal, and a pair that the GitHub sync found in a twin field has none yet. An issue status is printed by its name. "
        "For a text it prints the number of lines of each and the merge by lines of the two over the sync base, with the marks of git where the two sides clash. "
        "The local issue is read as it is now, and its twin as the GitHub sync last read it. It is refused for an issue that the GitHub sync holds no pair of. "
        f"{READS_ONLY}"
    )
    sub.add_argument("-j", dest="json", action="store_true", help="print JSON: format, local, github, and attributes, each with attribute, local, github and base, null or its local and its github, the values in full, a set as a sorted list and an issue status by its name; a text also with merged, the merge by lines, and clashes")
    sub.add_argument("issue", metavar="ISSUE", help=ISSUE)
    sub.add_argument("attribute", nargs="?", metavar="ATTRIBUTE", choices=attributes(True), help=f"the sync attribute to print, one of {', '.join(attributes(True))}")


def full(value: object, twin: str | None = None, names: Mapping[str, Mapping[str, str]] | None = None) -> object:
    """A value as diff -j gives it, in full: a set as a sorted list, and with the twin and the names of the issue
    statuses the state of that twin by the name of its issue status, as every document names one
    (`syncplan.status_name`)."""
    if isinstance(value, frozenset):
        return sorted(value)
    return value if twin is None or names is None else syncplan.status_name(names, twin, value)


def words(attribute: str, value: object, names: Mapping[str, str]) -> str:
    """A value as diff prints it: a text by the number of its lines, a set by its values, an issue status by its
    name, and none for none."""
    if attribute == "text":
        text = syncvalues.text_form(value)
        lines = text.count("\n") + 1 if text else 0
        return f"{lines} line{'' if lines == 1 else 's'}"
    if isinstance(value, frozenset):
        return ", ".join(sorted(value)) or "none"
    return "none" if value is None else names.get(str(value), str(value))


def diff_command(args: argparse.Namespace) -> int:
    """Rule 758: prints the two values and the sync base of the pair that ISSUE names, for each sync attribute that
    differs or for the one named."""
    local, twin, found = syncrun.differences(args.issue, args.attribute)
    names = syncrun.status_names()
    if args.json:
        document = []
        by_repository = syncrun.names_by_repository()
        for one in found:
            there = (twin, by_repository) if one.attribute == "state" else ()
            base = None if one.base is None else {"local": full(one.base.local), "github": full(one.base.github, *there)}
            document.append({"attribute": one.attribute, "local": full(one.local), "github": full(one.github, *there), "base": base} | ({} if one.merged is None else {"merged": one.merged, "clashes": one.clashes}))
        printed({"format": FORMAT, "local": local, "github": twin, "attributes": document})
        return 0
    if not found:
        print(f"{local} and {twin}: no sync attribute differs")
        return 0
    print(f"{local} and {twin}")
    for one in found:
        halves = None if one.base is None else (words(one.attribute, one.base.local, names), words(one.attribute, one.base.github, names))
        print(one.attribute)
        print(f"  local   {words(one.attribute, one.local, names)}")
        print(f"  github  {words(one.attribute, one.github, names)}")
        print(f"  base    {'none: the pair has no sync base for it' if halves is None else halves[0] if halves[0] == halves[1] else f'{halves[0]} locally, {halves[1]} on GitHub'}")
        if one.merged is not None:
            print(f"  merged  by lines, {'with the marks of git where the two sides clash' if one.clashes else 'and the two sides do not clash'}:")
            for line in one.merged.split("\n") if one.merged else []:
                print(f"    {line}" if line else "")
    return 0


def take_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Settle an open item of one sync attribute of the pair of ISSUE: a conflict, or a text that merged by lines and waits. SIDE says which value the next sync run writes to both sides: "
        "local or github for the value of that side; for a text also merged, the merge by lines of a text that waits, as the next sync run makes it of the two texts as they are then, "
        "or the path of a file that holds the text you made of the two, as a copy of the merged.md of the pair in the folder of open items that you mended; a sync run writes that folder anew, so mend a copy. "
        "The text of the file is read now, as UTF-8, and kept with the choice as it is, so the file may be removed after. "
        "A later choice for the same sync attribute takes the place of the first, and a choice that has nothing left to settle by the end of a sync run is dropped. "
        "It is refused where the last sync run left no conflict and no merged text that waits for ATTRIBUTE of the pair, "
        f"for the merge of two texts that clash, and for merged or a file where ATTRIBUTE is no text. {RECORDS_ONLY}"
    )
    sub.add_argument("issue", metavar="ISSUE", help=ISSUE)
    sub.add_argument("attribute", metavar="ATTRIBUTE", choices=attributes(True), help=f"the sync attribute of the open item, one of {', '.join(attributes(True))}")
    sub.add_argument("side", metavar="SIDE", help="local, github, or for a text merged or the path of a file; a file named as one of the three words is given with its folder, as ./merged")


def take_command(args: argparse.Namespace) -> int:
    """Rule 759: records the side taken for an open item, which the next sync run writes to both sides."""
    _, local, twin = syncrun.found(args.issue)
    with writing():
        syncrun.take(args.issue, args.attribute, args.side)
    if args.side == "local":
        print(f"the next sync run writes the local {args.attribute} of {local} to {twin}")
    elif args.side == "github":
        print(f"the next sync run writes the {args.attribute} of {twin} to {local}")
    else:
        print(f"the next sync run writes the {'merge by lines' if args.side == 'merged' else f'text of {args.side}'} to the text of {local} and of {twin}")
    return 0


def retry_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Make the next sync run try again what failed for good for the pair of ISSUE, or with ATTRIBUTE for that sync attribute alone: a write that GitHub or the local issue store refused, a twin that GitHub refused to create, a message of a mirrored thread that GitHub refused to take, which is a failure of the sync attribute comments, and a twin that gh could not read. "
        "A failure that stays is otherwise tried again only once one of the two sides changes, and a message that was refused not before it is tried again. Take the cause of the failure away first, as a right the login of gh lacks. "
        "A choice of coduck gh sync take for the same sync attribute stays, so a choice whose write was refused is sent again. "
        f"It is refused where nothing failed for good for the pair, or for ATTRIBUTE. {RECORDS_ONLY}"
    )
    sub.add_argument("issue", metavar="ISSUE", help=ISSUE)
    sub.add_argument("attribute", nargs="?", metavar="ATTRIBUTE", choices=attributes(False), help=f"the sync attribute to try again, one of {', '.join(attributes(False))}; without it, everything that failed for the pair")


def retry_command(args: argparse.Namespace) -> int:
    """Rule 760: records that the next sync run tries again what failed for the pair that ISSUE names."""
    _, local, failed = syncrun.failed_for(args.issue, args.attribute)
    with writing():
        syncrun.retry(args.issue, args.attribute)
    named = [one for one in failed if one is not None]
    print(f"the next sync run tries again what failed for {local}" + (f": {issues.joined(named)}" if named else ""))
    return 0


def log_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Print the sync log of the sync config NAME, every entry in the order it was written, or with -s those written at TIME or later. The sync log holds every step of every sync run of a sync config, and no entry of it is ever changed or removed. "
        "A step is one entry or several that share its number: the first, begun, is written before a write to GitHub or to a local issue and says what the sync run is about to do; answered follows where GitHub made a new twin, with its number, or a comment that a post made, with its address; "
        "and the last says done or failed, with what GitHub answered where it failed. A step that changes neither side, as a pair found or dropped, a conflict, an issue skipped or the mark of a text that both sides changed and that was merged by lines, is one entry, which says done. "
        "A step whose last entry says neither done nor failed is open, and the next sync run of the sync config finishes it first, with entries that hold that sync run. Sync runs and steps are numbered over all sync configs of the machine. "
        "An entry that leaves its step open repeats begun or answered, with why at its end: a write that got no answer adds one, and so does a later sync run that could not finish the step, once for each cause, so that sync runs which fail alike add one between them. "
        "A line holds the time, the sync run, the number of the step, the step, what its entry says of it, the local issue, the twin, the sync attribute with its value before and after, a text as the number of its lines, "
        "and for a step that puts an issue into the project of a sync config rooted in a project or takes it out, the project it changes or the path a file is moved to; a step that writes nothing, as a conflict, holds the sync attribute alone. "
        "The line of stays-local holds, in the place of a change, the assignees or the milestone of the local issue that GitHub cannot take and that stay local. "
        "An entry of a post names its message in the place of the sync attribute, as message ID, with the address of its comment once GitHub made it. "
        f"The log is on this machine, in the database of the GitHub sync, and nothing backs it up. It is printed for a retired sync config as well. {READS_ONLY}"
    )
    sub.add_argument(
        "-j",
        dest="json",
        action="store_true",
        help="print JSON: format, config, and entries, each with at, run, digest, the digest of the sync config, step, step_id, which the entries of one step share, local, github, attribute, from, to, a text as its lines and its digest and an issue status as its name, "
        "login, the login a write to GitHub was made under, result, begun, answered, done or failed, and answer",
    )
    sub.add_argument("-s", dest="since", metavar="TIME", help="print the entries written at this time or later, a time as 2026-12-15T16:03:35+00:00; one without an offset is read in UTC")
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def log_command(args: argparse.Namespace) -> int:
    """Rule 744: prints the entries of the sync log of the sync config NAME, from the time -s gives on."""
    db = syncdb.Db()
    if all(row["name"] != args.name for row in db.configs()):
        raise common.Refused(syncdb.unknown(args.name))
    found = db.log(args.name, args.since)
    names = syncrun.names_by_repository(db=db)
    if args.json:
        printed({"format": FORMAT, "config": args.name, "entries": [syncrun.entry_shown(entry, names) for entry in found]})
        return 0
    for entry in found:
        print(syncrun.entry_line(entry, names))
    return 0


def retire_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "End the sync config NAME: no sync run is made for it any more. Its pairs stay in the pairs cache, each twin field stays in its issue, and its sync log stays; nothing is closed or deleted on either side, and the name stays taken. "
        "It is refused for a name that is not registered, for a sync config that is retired already, and while the sync config has an open step, a step that a sync run began and did not complete: the refusal names the step, and coduck gh sync run NAME finishes it. "
        "A sync config whose file is gone or changed gets no sync run, so it is retired over such a step, which then keeps every sync config from creating a counterpart for the issue it names. It asks GitHub nothing, needs no gh and reads no screen name. "
        "It writes the database, so while a sync run has a write of it open it waits, and is refused where that write does not end."
    )
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def retire_command(args: argparse.Namespace) -> int:
    """Rule 724: retires the sync config NAME, whose pairs and sync log stay. Rule 825: it is refused while the
    sync config has an open step that a sync run can finish (`syncrun.retirable`), as coduck gh sync new -r is. The
    steps are read in the transaction that retires, so that no sync run begins one between the two."""
    db = syncdb.Db()
    if syncrun.registered(db, args.name)["retired"] is not None:
        raise common.Refused(f"the sync config {args.name} is retired already")
    with writing(), db.transaction():
        syncrun.retirable(db, args.name)
        db.retire(args.name)
    print(f"retired sync config {args.name}")
    return 0
