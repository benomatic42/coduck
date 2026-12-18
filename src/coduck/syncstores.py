"""The two local issue stores of the GitHub sync, rules 705 to 712, each of which gives a sync run its issues as
sync attributes with their twin fields, creates an issue, writes one sync attribute or the twin field of one
issue, and puts an issue into the project of a project sync or takes it out, rules 765 and 766: for CoDuck onto the
board of the project and off it, and for files out of the folder archive and into it. The store of CoDuck is the
current state repository: it reads the catalog, and writes through the makers of issues.py and the actions of
comments.py under the name `WRITER`, on the agent's side, each change made over the value it read. The store of
files is the files that the pattern of a sync config matches: it reads each header with tasks.parse_header, writes a
header with tasks.with_field, and writes a file whole, skipping the write where the file changed since it was read.
A text is merged by lines through git.py.

Both give each value in the one form that syncvalues.form makes, rule 651, of what rule 710 bounds: a title as its
heading holds it, and a text as everything below the title. A write names the value it was made over in that form,
and a store's key is the one that syncconfig.store_key gives its sync config."""

from __future__ import annotations

import glob
import os
import secrets
import stat
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Protocol, cast

from coduck import comments, common, git, issues, state, syncconfig, syncvalues, tasks
from coduck.syncconfig import Config
from coduck.syncplan import Comment, Local, Message, Thread
from coduck.syncvalues import SETS, STATES

# The screen name under which the GitHub sync writes into CoDuck.
WRITER = "gh-sync"
# The labels of the local text, the sync base and the text on GitHub on git's markers around a clash.
SIDES = ("local", "sync base", "GitHub")
# The sync attributes a store gives and writes.
VALUES = ("title", "text", "state", "labels", "assignees", "milestone")


class Skipped(Exception):
    """A write that a local issue store did not make: the file changed since it was read, or the issue in CoDuck
    holds another value than the one the write was made over."""


class Store(Protocol):
    """A local issue store, as a sync run reads and writes it. `key` names it in the pairs cache."""

    key: str

    def read(self) -> list[Local]: ...

    def twin_now(self, local: str) -> str | None: ...

    def create(self, values: Mapping[str, object], twin: str, where: str) -> str: ...

    def write(self, local: str, attribute: str, over: object, value: object) -> object: ...

    def write_twin(self, local: str, over: str | None, twin: str | None) -> None: ...

    def put(self, local: str, inside: bool, to: str | None = None) -> bool: ...

    def text(self, local: str) -> str: ...


def text_of(raw: str, header: tasks.Header) -> str:
    """Rule 710: the text of an issue, in its one form: everything after the line of its title, or after its header
    where it has no heading of level one. Lines between the header and the title are no part of it."""
    found = issues.title_line(raw, header)
    return cast(str, syncvalues.form("text", issues.split_lines(raw, header.body if found is None else found[0] + 1)[1]))


def value_in(header: tasks.Header, key: str) -> str | None:
    """Rule 707: the one value of a field of a header as CoDuck reads it (issues.held): a list of one item on its own
    line gives that item, and an empty value, in quotes too, is none; None as well for a list where one value goes."""
    found = issues.held(header.get(key))
    return None if found is None else found[1]


def twin_in(header: tasks.Header) -> str | None:
    """The twin that the header of an issue names, in CoDuck or in a file: its one value, read as value_in reads one,
    where that is an issue on GitHub as OWNER/NAME#N; None where it names none, or cannot be read."""
    found = value_in(header, "twin")
    return found if found is not None and issues.TWIN.fullmatch(found) else None


def said(line: int | None, words: str) -> str:
    """What is wrong with a file, with the line it is on where it is on one."""
    return words if line is None else f"line {line}: {words}"


def one(attribute: str, value: object) -> str:
    if not isinstance(value, str):
        raise common.Malformed(f"the {attribute} of an issue is one text: {value!r}")
    return value


def many(attribute: str, value: object) -> list[str]:
    """The items of a set of texts, in the order of the texts."""
    if not isinstance(value, (frozenset, set, list, tuple)) or not all(isinstance(item, str) for item in value):
        raise common.Malformed(f"the {attribute} of an issue are a set of texts: {value!r}")
    return sorted(value)


def formed(attribute: str, value: object) -> object:
    """A sync attribute or a twin as a write is given it, checked, in the one form in which a store gives what an
    issue holds; a twin as it is given."""
    if attribute in ("title", "text"):
        checked: object = one(attribute, value)
    elif attribute in SETS:
        checked = many(attribute, value)
    else:
        checked = None if value is None else one(attribute, value)
    return checked if attribute == "twin" else syncvalues.form(attribute, checked)


def merge_texts(base: str, ours: str, theirs: str) -> tuple[str, int]:
    """Rule 650: the local text and the text on GitHub, both changed from the sync base, merged by lines as git
    merges a file, each given and answered in its one form: the merged text, with git's markers around each clash,
    and the number of clashes."""
    merged, clashes = git.merge_texts(issues.lined(base), issues.lined(ours), issues.lined(theirs), SIDES)
    return cast(str, syncvalues.form("text", merged)), clashes


def store_of(config: Config, repository: str | None) -> Store:
    """The local issue store of a sync config: that of the state repository given for CoDuck, and for files that of
    its pattern, which knows the seven states of CoDuck and every local value of a row of states as a state word,
    also one that a row left without a counterpart."""
    if config.store == "files":
        return FilesStore(config, frozenset(STATES).union(*(row.local for row in config.rows.get("state", ()))))
    if repository is None:
        raise ValueError("a sync config for CoDuck is given the state repository it belongs to")
    return CoduckStore(repository, config)


# ==== the store of CoDuck


def held_by(thing: issues.Thing, attribute: str) -> object:
    """The value of a sync attribute, or the twin, that a usable issue of CoDuck holds, in its one form."""
    if attribute == "twin":
        return twin_in(thing.header)
    if attribute == "text":
        return text_of(thing.raw or "", thing.header)
    held = thing.title if attribute == "title" else thing.items(attribute) if attribute in SETS else thing.value(attribute)
    return syncvalues.form(attribute, held)


def nothing(snapshot: state.Snapshot) -> None:
    """A change of nothing."""


class CoduckStore:
    """Rules 705 and 710 to 712: the issues of one state repository, which must be the current one. It reads them
    from the catalog of main as it is now, and changes main only by the makers of issues.py, as the commands issue
    new, set, text, add and remove do, under the name `WRITER` on the agent's side. It gives the makers of a text
    the argument `headed`, so that a text that opens with a heading of level one stands below the title, as it does
    in a file."""

    def __init__(self, repository: str, config: Config) -> None:
        self.repository = repository
        self.config = config
        self.key = syncconfig.store_key(config, repository)

    @cached_property
    def writer(self) -> common.Writer:
        return state.writer(WRITER)

    def here(self) -> None:
        """Refuses while another state repository than the store's is the current one."""
        current = common.current()
        if current != self.repository:
            raise common.Refused(f"the sync config belongs to the state repository {self.repository}, and the current one is {current}")

    def catalog(self, stamps: bool = False) -> issues.Catalog:
        """The catalog of main as it is now, read past what the operation listed, since a sync run reads again and
        again."""
        self.here()
        where = state.repository()
        if where is not None and git.current() is not None:
            git.read_anew(where, [state.MAIN])
        return issues.catalog(state.read(), stamps=stamps)

    def read(self) -> list[Local]:
        """Rule 712: every issue of the state repository, in the order of names: its sync attributes, its twin, its
        product, the projects whose issues name it, and the time of the last commit that changed its file. An issue
        CoDuck cannot read has no sync attributes and says the first thing wrong with it."""
        cat = self.catalog(stamps=True)
        found = []
        for name in sorted(cat.things["issue"], key=issues.order):
            thing = cat.things["issue"][name]
            stamp = issues.changed_of(cat, thing)
            changed = 0.0 if stamp is None else float(common.seconds(stamp.at))
            twin = twin_in(thing.header)
            if thing.usable:
                values = {attribute: held_by(thing, attribute) for attribute in VALUES}
                found.append(Local(name, twin, values, None, changed, thing.value("product"), frozenset(cat.projects_of.get(name, ())), False))
            else:
                found.append(Local(name, twin, None, said(thing.problems[0].line, thing.problems[0].words), changed, None, frozenset(), False))
        return found

    def twin_now(self, local: str) -> str | None:
        thing = self.catalog().things["issue"].get(local)
        return None if thing is None else twin_in(thing.header)

    def text(self, local: str) -> str:
        thing = issues.found_thing(self.catalog(), "issue", local)
        return text_of(thing.raw or "", thing.header)

    def create(self, values: Mapping[str, object], twin: str, where: str) -> str:
        """Rules 711 and 765: a new issue of the product `where`, made by the maker of issue new, with its twin, its
        assignees and its milestone in the same commit, in which the new issue of a project sync also goes onto the
        board of its project, at its end. Answers its name."""
        self.here()
        title, state_word = values.get("title"), values.get("state")
        fields = {"assignees": many("assignees", values.get("assignees", ())), "milestone": values.get("milestone"), "twin": twin}
        change = issues.create_issue_change(
            None if title is None else one("title", title),
            one("text", values.get("text", "")),
            where,
            None if state_word is None else one("state", state_word),
            many("labels", values.get("labels", ())),
            self.board(),
            fields=fields,
            headed=True,
        )
        return self.written([change])["results"][0]["name"]

    def write(self, local: str, attribute: str, over: object, value: object) -> object:
        """Rules 705 and 711: one sync attribute of an issue written by its maker, over the value the sync read: the
        write is skipped where the issue holds another by then, compared under the lock of the write, and a text
        that is another by then is merged by lines by CoDuck, and skipped only where the two clash. Answers the
        value read back."""
        self.here()
        if attribute not in VALUES:
            raise ValueError(f"the store of CoDuck writes no {attribute}")
        if attribute in SETS:
            self.written(self.set_changes(local, attribute, over, frozenset(many(attribute, value))))
        elif attribute == "text":
            text, base = one(attribute, value), one(attribute, over)
            self.written([self.made_over(local, attribute, over, text, lambda thing: issues.set_text_change("issue", local, text, over=(thing.text or "") if held_by(thing, "text") == base else base, headed=True))])
        else:
            new = None if value is None else one(attribute, value)
            self.written([self.made_over(local, attribute, over, new, lambda thing: issues.set_value_change("issue", local, attribute, new, over=(thing.title if attribute == "title" else thing.value(attribute)) or ""))])
        return held_by(issues.changeable(self.catalog(), "issue", local), attribute)

    def write_twin(self, local: str, over: str | None, twin: str | None) -> None:
        """Rules 705 and 711: the twin of an issue written by the maker of issue set, or taken away, over the twin
        the sync read; skipped where the issue names another by then."""
        self.here()
        self.written([self.made_over(local, "twin", over, twin, lambda thing: issues.set_value_change("issue", local, "twin", twin, over=thing.value("twin") or ""))])

    def board(self) -> list[str]:
        """The project of a project sync, whose board its issues stand on; none for a product sync."""
        return [str(self.config.project)] if self.config.root == "project" else []

    def put(self, local: str, inside: bool, to: str | None = None) -> bool:
        """Rules 765 and 711: puts an issue onto the board of the project of a project sync, at its end, or takes
        it off, by the makers of project add and project remove, over the board as main holds it when the change is
        made. A board that is as asked already is not written. No other project and nothing of the issue changes,
        and a name on the board that leads nowhere stays. Answers whether the issue stands on the board after, read
        back."""
        self.here()
        if not self.board():
            raise ValueError("a product sync puts no issue into a project")
        project = self.board()[0]

        def change(snapshot: state.Snapshot) -> state.Made | None:
            held = issues.changeable(issues.change_catalog(snapshot), "project", project).items("issues")
            if (local in held) == inside:
                return None
            make = issues.add_items_change if inside else issues.remove_items_change
            return make("project", project, "issues", [local], over=held)(snapshot)

        self.written([change])
        return local in issues.changeable(self.catalog(), "project", project).items("issues")

    def threads(self, locals: Collection[str]) -> dict[str, Thread]:
        """Rule 792: the mirrored thread of each of the issues named that has one, by its issue, as the view of its
        comments gives it now: its id and its messages in the order of the thread, each with its id, the text it
        has now, the address of its comment or None, the name it was written under and its time. Every other thread
        of an issue is local, and the store gives none of them. The issues are read over one catalog of main, and
        only an issue that has comments costs a view."""
        cat = self.catalog()
        where = state.repository()
        if where is not None and git.current() is not None:
            git.read_anew(where, [comments.ref("issue", local) for local in locals])
        commented = comments.summary(cat)[issues.FOLDERS["issue"]]
        found = {local: self.mirrored(cat, local) for local in locals if local in commented}
        return {local: thread for local, thread in found.items() if thread is not None}

    def thread(self, local: str) -> Thread | None:
        """The mirrored thread of one issue, None where it has none."""
        return self.threads([local]).get(local)

    def mirrored(self, cat: issues.Catalog, local: str) -> Thread | None:
        """The mirrored thread of an issue of the catalog as the view of its comments gives it, None where it has
        none."""
        for thread in comments.view("issue", local, cat)["threads"]:
            if thread["mirrored"]:
                return Thread(thread["id"], tuple(Message(event["id"], event["body"], event["comment"], event["author"], event["at"]) for event in thread["events"] if event["type"] == "message"))
        return None

    def receive(self, local: str, comment: Comment) -> str:
        """Rule 793: a comment of the twin written as a message of the mirrored thread of the issue, by the action
        receive of comments.py: under the login of its author, at the time it was made, on the agent's side, with
        the address of the comment, in a mirrored thread that it starts where the issue has none. It writes nothing
        where a message of the thread holds that address already. Answers the id of the message that holds it.
        Rule 834: the time is written in the form that every other message has, the one of common.now, whatever
        form GitHub gave it in; the moment is the same."""
        cat = self.catalog()
        action = comments.action_of({"kind": "receive", "body": comment.body, "author": comment.author, "at": common.iso(common.seconds(comment.created)), "comment": comment.address})
        comments.act(common.Writer(comment.author, common.AGENT), "issue", local, action, cat)
        thread = self.mirrored(cat, local)
        found = next((message.id for message in (() if thread is None else thread.messages) if message.comment == comment.address), None)
        if found is None:
            raise common.Refused(f"the mirrored thread of issue {local} holds no message for the comment {comment.address}, which was written into it")
        return found

    def posted(self, local: str, message: str, address: str) -> None:
        """Rule 792: gives a message of the mirrored thread of the issue the address of its comment, once GitHub
        took the post, by the action edit of comments.py as `WRITER` on the agent's side."""
        self.amended(local, message, {"comment": address})

    def edited(self, local: str, message: str, body: str) -> None:
        """Rule 795: gives a message of the mirrored thread of the issue the text its comment has after an edit on
        GitHub, by the action edit of comments.py as `WRITER` on the agent's side."""
        self.amended(local, message, {"body": body})

    def amended(self, local: str, message: str, change: Mapping[str, str]) -> None:
        cat = self.catalog()
        thread = self.mirrored(cat, local)
        if thread is None:
            raise common.Refused(f"issue {local} has no mirrored thread, so no message of it takes the address of a comment or an edit")
        comments.act(self.writer, "issue", local, comments.action_of({"kind": "edit", "thread": thread.id, "message": message, **change}), cat)

    def written(self, changes: Sequence[state.Change]) -> dict:
        """One commit on main of the changes, by the sync on the agent's side. A change that CoDuck refuses because
        the issue holds another value or a text that clashes is a write skipped; any other refusal stands."""
        try:
            return state.write_many(self.writer, changes)
        except issues.Stale as stale:
            raise Skipped(str(stale)) from stale

    def made_over(self, local: str, attribute: str, over: object, value: object, make: Callable[[issues.Thing], state.Change]) -> state.Change:
        """The change that `make` gives for the issue as main holds it when the change is made, under the lock of
        its write, made over what the issue holds then; skipped where that is another value than `over` in its one
        form, and a change of nothing where it is the value of the write in that form. A text is not compared with
        `over` here: its maker merges it."""
        wanted = formed(attribute, value)

        def change(snapshot: state.Snapshot) -> state.Made | None:
            thing = issues.changeable(issues.change_catalog(snapshot), "issue", local)
            held = held_by(thing, attribute)
            if attribute != "text" and held != over:
                raise Skipped(f"issue {local} holds another {attribute} than the sync read")
            return None if held == wanted else make(thing)(snapshot)

        return change

    def set_changes(self, local: str, field: str, over: object, wanted: frozenset[str]) -> list[state.Change]:
        """The changes that make a list of an issue hold the items wanted, as issue add and issue remove make them,
        in one commit: those it lacks added in their order, then those it holds besides taken out. Skipped where
        the list holds other items than `over` by then."""

        def adding(thing: issues.Thing) -> state.Change:
            new = sorted(wanted.difference(thing.items(field)))
            return issues.add_items_change("issue", local, field, new, over=thing.items(field)) if new else nothing

        def removing(snapshot: state.Snapshot) -> state.Made | None:
            held = issues.changeable(issues.change_catalog(snapshot), "issue", local).items(field)
            gone = [item for item in held if item not in wanted]
            return issues.remove_items_change("issue", local, field, gone, over=held)(snapshot) if gone else None

        return [self.made_over(local, field, over, wanted, adding), removing]


# ==== the store of files


@dataclass(frozen=True)
class File:
    """A file as the store of files reads it: its text, None for a file that is no text, its header, the twin its
    header names where that can be read, its sync attributes in their one form, None for a file that is no issue
    file, and then what is wrong with it."""

    raw: str | None
    header: tasks.Header
    twin: str | None
    values: Mapping[str, object] | None
    problem: str | None

    def held(self, attribute: str) -> object:
        return self.twin if attribute == "twin" else (self.values or {}).get(attribute)


def there(found: tasks.Field | None) -> tasks.Field | None:
    """A field of a header, None for one that is not there or is a list with no items, which mean the same."""
    return None if found is None or (found.items is not None and not found.items) else found


def items_in(header: tasks.Header, key: str) -> tuple[str, ...]:
    found = there(header.get(key))
    return () if found is None or found.items is None else found.items


def several(header: tasks.Header, key: str) -> tasks.Field | None:
    """A field that takes one value and holds a list instead, as CoDuck tells one (issues.several): in brackets, or
    on two item lines or more."""
    found = header.get(key)
    return found if found is not None and issues.several(found) else None


def field_problems(header: tasks.Header, known: frozenset[str]) -> Iterator[tuple[int | None, str]]:
    """Rules 707 and 708: what the header of a file lacks to be the header of an issue file, each with its line,
    its state, its milestone and its twin read as CoDuck reads a field of one value (value_in) and then held to the
    schema: a state that is one word of those the sync knows, labels and assignees that are lists of items that are
    not empty, none of them twice, a milestone and a twin that are no list, and a twin that is one issue on GitHub.
    Any other field is the user's own."""
    state_found = issues.held(header.get("state"))
    if (listed := several(header, "state")) is not None:
        yield listed.line, "state takes one value"
    elif state_found is None:
        yield None, "the header has no state"
    elif state_found[1] not in known:
        yield state_found[0], f'"{state_found[1]}" is no state the sync config knows; its states are {", ".join(sorted(known))}'
    for key in SETS:
        found = there(header.get(key))
        if found is not None and found.items is None:
            yield found.line, f"{key} takes a list"
        elif found is not None:
            seen: set[str] = set()
            for line, item in found.values():
                if not item:
                    yield line, f"{key} holds an empty item"
                elif item in seen:
                    yield line, f"{key} names {item} twice"
                seen.add(item)
    for key in ("milestone", "twin"):
        found = issues.held(header.get(key))
        if (listed := several(header, key)) is not None:
            yield listed.line, f"{key} takes one value"
        elif key == "twin" and found is not None and not issues.TWIN.fullmatch(found[1]):
            yield found[0], issues.no_twin(found[1])


def looked(path: str | Path) -> tuple[bytes, os.stat_result]:
    """The bytes of a file with what the system says of it, asked before they are read, so that a change made while
    they are read shows in the time the file was modified."""
    with open(path, "rb") as file:
        found = os.fstat(file.fileno())
        return file.read(), found


def made(path: Path, data: bytes, mode: int = 0o666) -> None:
    """A new file of the data at a path that must be free, made durable, which from its first byte on is open to no
    more than the mode says, less what the umask takes; taken away again where it cannot be written whole."""
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode), "wb") as file:
        try:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        except BaseException:
            path.unlink(missing_ok=True)
            raise


def written_beside(target: Path, data: bytes, mode: int) -> Path:
    """The data in a new file of the mode beside the target, made durable, which a rename then puts in the target's
    place."""
    new = target.with_name(f".{target.name}.{secrets.token_hex(8)}.new")
    made(new, data, mode)
    return new


def settled(folder: Path) -> None:
    """Makes durable what the folder names."""
    handle = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(handle)
    finally:
        os.close(handle)


class FilesStore:
    """Rules 705 to 710 and 712: the files that the pattern of a sync config matches and those in its archive, each
    a local issue named by its path. `known` holds the state words the sync knows. The store keeps the bytes of each
    file as it read them and the time the file was modified then, and writes a file only while both still hold."""

    def __init__(self, config: Config, known: frozenset[str]) -> None:
        self.config = config
        self.known = known
        self.key = syncconfig.store_key(config, None)
        self.kept: dict[str, tuple[bytes, int]] = {}

    def paths(self) -> list[str]:
        """The files of the store, each once, in the order of their paths: those the pattern matches, read segment
        by segment as glob.glob reads it, and those at any depth of the archive. A file or a folder whose name
        starts with a dot is matched by no wildcard and is none of the archive."""
        found: set[str] = set()
        if self.config.glob is not None:
            found.update(os.path.abspath(path) for path in glob.glob(self.config.glob))
        if self.config.archive is not None:
            found.update(os.path.join(os.path.abspath(self.config.archive), path) for path in glob.glob("**", root_dir=self.config.archive, recursive=True))
        return sorted(path for path in found if os.path.isfile(path))

    def archived(self, path: str) -> bool:
        return self.config.archive is not None and Path(os.path.abspath(self.config.archive)) in Path(path).parents

    def parsed(self, path: str, data: bytes) -> File:
        """Rules 707, 708 and 710: what the bytes of the file at the path read as. Its header is read by
        tasks.parse_header and by nothing else, and its state, its milestone and its twin as CoDuck reads a field of
        one value (value_in). A file that is no text, whose header has an error, or whose header does not hold what
        that of an issue file holds, is no issue file, and says the first thing wrong with it."""
        why = tasks.why_no_text(data)
        if why is not None:
            return File(None, tasks.Header(), None, None, f"the file is no text: {why}")
        raw = data.decode()
        header = tasks.parse_header(raw)
        problem = next(iter(tasks.header_problems(header, "an issue file")), None) or next(field_problems(header, self.known), None)
        twin = twin_in(header)
        if problem is not None:
            return File(raw, header, twin, None, said(*problem))
        title = issues.title_line(raw, header)
        held = {
            "title": title[1] if title is not None and title[1] else Path(path).name.removesuffix(".md"),
            "state": value_in(header, "state"),
            "labels": items_in(header, "labels"),
            "assignees": items_in(header, "assignees"),
            "milestone": value_in(header, "milestone"),
        }
        values = {attribute: text_of(raw, header) if attribute == "text" else syncvalues.form(attribute, held[attribute]) for attribute in VALUES}
        return File(raw, header, twin, values, None)

    def read(self) -> list[Local]:
        """Rule 712: every file of the store as a local issue: its sync attributes, the twin its header names, and
        the time it was last modified. A file that is no issue file has no sync attributes, says what is wrong with
        it, and keeps a twin that can be read."""
        self.kept = {}
        found = []
        for path in self.paths():
            try:
                data, status = looked(path)
            except OSError as error:
                found.append(Local(path, None, None, f"the file cannot be read: {error.strerror or error}", 0.0, None, frozenset(), self.archived(path)))
                continue
            self.kept[path] = (data, status.st_mtime_ns)
            file = self.parsed(path, data)
            found.append(Local(path, file.twin, file.values, file.problem, status.st_mtime, None, frozenset(), self.archived(path)))
        return found

    def now(self, local: str) -> File | None:
        """The file as it reads now, None for one that is not there or cannot be read."""
        try:
            return self.parsed(local, looked(local)[0])
        except OSError:
            return None

    def twin_now(self, local: str) -> str | None:
        file = self.now(local)
        return None if file is None else file.twin

    def text(self, local: str) -> str:
        file = self.now(local)
        if file is None or file.raw is None:
            raise common.Refused(f"{local} cannot be read as a text")
        return text_of(file.raw, file.header)

    def create(self, values: Mapping[str, object], twin: str, where: str) -> str:
        """Rules 706 and 709: a new file at the path `where`, which must be free, a folder on the way that is
        missing made: its state, labels, assignees, milestone and twin in a header, as CoDuck writes one, then the
        heading of its title and its text. Answers its path."""
        path = Path(os.path.abspath(where))
        milestone = values.get("milestone")
        fields = [
            ("state", one("state", values.get("state"))),
            ("labels", many("labels", values.get("labels", ()))),
            ("assignees", many("assignees", values.get("assignees", ()))),
            ("milestone", None if milestone is None else one("milestone", milestone)),
            ("twin", twin),
        ]
        try:
            data = issues.new_file(fields, issues.title_value(values.get("title")), one("text", values.get("text", "")))
        except ValueError as error:
            raise common.Refused(f"{path} cannot be written: {error}") from error
        file = self.parsed(str(path), data)
        if file.problem is not None:
            raise common.Refused(f"{path} would be no issue file: {file.problem}")
        missing = [folder for folder in (path.parent, *path.parent.parents) if not folder.exists()]
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise common.Refused(f"{path} cannot be written: {error.strerror or error}") from error
        try:
            made(path, data)
            for folder in (path.parent, *(folder.parent for folder in missing)):
                settled(folder)
            self.kept[str(path)] = (data, path.stat().st_mtime_ns)
        except FileExistsError:
            raise common.Refused(f"{path} is there already, and the GitHub sync writes over no file") from None
        except OSError as error:
            raise common.Refused(f"{path} cannot be written: {error.strerror or error}") from error
        return str(path)

    def write(self, local: str, attribute: str, over: object, value: object) -> object:
        """Rules 705 and 709: one sync attribute of a file written, the file whole with every other byte as it was,
        over the value the sync read. Answers the value read back."""
        if attribute not in VALUES:
            raise ValueError(f"the store of files writes no {attribute}")
        return self.rewritten(local, attribute, over, value).held(attribute)

    def write_twin(self, local: str, over: str | None, twin: str | None) -> None:
        """Rules 705 and 709: the field twin of a file written, or taken away, over the twin the sync read."""
        self.rewritten(local, "twin", over, twin)

    def put(self, local: str, inside: bool, to: str | None = None) -> bool:
        """Rules 766 and 705: moves a file of a project sync into the archive, to the path given or else under its
        own name, or out of the archive to the path given, which the pattern selects; a move from or to any other
        place is a fault of the caller. The file is moved whole, with the bytes, the mode and the time it had, only
        to a path that is free, a folder on the way that is missing made, and only while it is as the store read
        it: a file that changed since, or is gone, is skipped. A move that an earlier one began, so that the file
        stands at both paths, is finished: the file at the new path is then a second name of the file, or, where
        the system links none, a copy of its bytes. One that cannot take the file from its old path leaves no second
        file at the new one. Answers whether the file is out of the archive after, read back."""
        source = Path(os.path.abspath(local))
        if self.config.archive is None or inside != self.archived(str(source)) or (inside and to is None):
            raise ValueError(f"the store of files moves a file into its archive and back to the path it had, not {local} {'out of' if inside else 'into'} it")
        target = Path(os.path.abspath(to)) if to is not None else Path(os.path.abspath(self.config.archive)) / source.name
        if self.archived(str(target)) if inside else not self.archived(str(target)):
            raise ValueError(f"the store of files moves a file into its archive and back to the path it had, not {local} to {target}")
        if inside and not syncconfig.selects(self.config, target):
            raise ValueError(f"the store of files moves a file out of its archive to a path its pattern matches, which {target} is not")
        if source.is_symlink():
            raise common.Refused(f"{local} is a link, and the GitHub sync moves no link")
        was = self.basis(str(source))
        try:
            found, status = looked(source)
        except OSError:
            raise Skipped(f"{local} is gone since the sync read it") from None
        if (found, status.st_mtime_ns) != was:
            raise Skipped(f"{local} changed since the sync read it")
        missing = [folder for folder in (target.parent, *target.parent.parents) if not folder.exists()]
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            begun = target.is_file() and not target.is_symlink() and (os.path.samefile(source, target) or self.copy_of(target, found, status))
            if not begun:
                self.linked(source, target, found, status)
            try:
                source.unlink()
            except OSError:
                if not begun:
                    target.unlink(missing_ok=True)
                raise
            for folder in (target.parent, *(folder.parent for folder in missing), source.parent):
                settled(folder)
        except FileExistsError:
            raise common.Refused(f"{target} is there already, and the GitHub sync writes over no file") from None
        except OSError as error:
            raise common.Refused(f"{local} cannot be moved to {target}: {error.strerror or error}") from error
        self.kept[str(target)] = self.kept.pop(str(source))
        return target.is_file() and not self.archived(str(target))

    def linked(self, source: Path, target: Path, data: bytes, status: os.stat_result) -> None:
        """The file at a second path, which must be free: the same file where the system links one there, and else
        a new file of its bytes with its mode and its times."""
        try:
            os.link(source, target)
        except FileExistsError:
            raise
        except OSError:
            made(target, data)
            try:
                os.chmod(target, stat.S_IMODE(status.st_mode))
                os.utime(target, ns=(status.st_atime_ns, status.st_mtime_ns))
            except OSError:
                target.unlink(missing_ok=True)
                raise

    def copy_of(self, target: Path, data: bytes, status: os.stat_result) -> bool:
        """Whether the file at the target holds exactly the bytes given, as the copy does that a move leaves where
        it stopped before it took the file from its old path. Such a copy gets the mode and the times of the file,
        which that move may not have given it yet."""
        if looked(target)[0] != data:
            return False
        os.chmod(target, stat.S_IMODE(status.st_mode))
        os.utime(target, ns=(status.st_atime_ns, status.st_mtime_ns))
        return True

    def basis(self, local: str) -> tuple[bytes, int]:
        """The bytes of the file as the store read them last and the time the file was modified then; of a file it
        has not read, as they are now."""
        if local not in self.kept:
            try:
                data, status = looked(local)
            except OSError:
                raise Skipped(f"{local} is gone since the sync read it") from None
            self.kept[local] = (data, status.st_mtime_ns)
        return self.kept[local]

    def changed(self, file: File, raw: str, attribute: str, value: object) -> str:
        """Rule 709: the text of an issue file with one sync attribute or its twin written: a field as
        tasks.with_field writes it, a list with the items it keeps in their order and the new ones after them, the
        title on its line, and the text below the title."""
        if attribute == "title":
            return issues.with_title(raw, issues.title_value(value))
        if attribute == "text":
            return issues.with_text(raw, one(attribute, value))
        if attribute in SETS:
            wanted = many(attribute, value)
            kept = [item for item in items_in(file.header, attribute) if item in wanted]
            return tasks.with_field(raw, attribute, [*kept, *(item for item in wanted if item not in kept)])
        return tasks.with_field(raw, attribute, None if value is None else one(attribute, value))

    def rewritten(self, local: str, attribute: str, over: object, value: object) -> File:
        """Rules 705, 708 and 709: the file at the path written with one sync attribute or its twin changed, from
        the bytes the store read: refused for a file that is no issue file or would be none after, and skipped
        where the file holds another value than `over` or changed since it was read. A value the file holds already,
        in its one form, writes nothing, however the file writes it. Answers the file as it reads after."""
        was = self.basis(local)
        file = self.parsed(local, was[0])
        if file.raw is None or file.problem is not None:
            raise common.Refused(f"{local} is no issue file: {file.problem}")
        if file.held(attribute) != over:
            raise Skipped(f"{local} holds another {attribute} than the sync read")
        if file.held(attribute) == formed(attribute, value):
            return file
        try:
            raw = self.changed(file, file.raw, attribute, value)
            data = raw.encode()
        except ValueError as error:
            raise common.Refused(f"{local} cannot be written: {error}") from error
        after = self.parsed(local, data)
        if after.problem is not None:
            raise common.Refused(f"{local} would be no issue file: {after.problem}")
        if attribute == "text" and issues.title_line(file.raw, file.header) is None and issues.title_line(raw, after.header) is not None:
            raise common.Refused(f"the text holds a heading of level one, and {local} has no title, so it would become its title")
        if data != was[0]:
            self.replaced(local, was, data)
        return after

    def replaced(self, local: str, was: tuple[bytes, int], data: bytes) -> None:
        """Rule 705: the file at the path replaced by one of the data, with the mode it had, by a new file beside it,
        made with that mode, and a rename. The store looks at the file before it writes the new one and once more
        after, and skips the write, taking the new file away, where its bytes or the time it was modified are not
        those it read."""
        target = Path(os.path.realpath(local))

        def unchanged() -> os.stat_result:
            try:
                found, status = looked(target)
            except OSError:
                raise Skipped(f"{local} is gone since the sync read it") from None
            if (found, status.st_mtime_ns) != was:
                raise Skipped(f"{local} changed since the sync read it")
            return status

        mode = stat.S_IMODE(unchanged().st_mode)
        try:
            new = written_beside(target, data, mode)
            try:
                os.chmod(new, stat.S_IMODE(unchanged().st_mode))
                os.replace(new, target)
            finally:
                with suppress(FileNotFoundError):
                    new.unlink()
            settled(target.parent)
            self.kept[local] = (data, target.stat().st_mtime_ns)
        except OSError as error:
            raise common.Refused(f"{local} cannot be written: {error.strerror or error}") from error
