"""Products, projects and issues, rules 91 to 95: one Markdown file each on main of the state repository. Names, ids
and words, titles and texts, the fields of each kind and the references between them, the board, what blocks an
issue and what it is a part of, the problems of what does not fit, the loops, the views the command and the server
show, the search and the feed of the page and what its poll watches, and every change, each a function of the
snapshot of main that `state.write` turns into one commit, or `state.write_many` into one commit with others, and
makes again from the new main when another writer moved it first. Every change takes names in full; the command
finds them with lookup first. The server reads the catalog of main's commit once and keeps it until main or a review
ref moves, and then makes the next one from it and what moved, rule 428. The catalog also knows the reviews of the
state repository, rules 115 and 121: their names, what their records say of them, which of them this version cannot
read, and which projects and issues name each one; and the product a clone's remotes give a review, rule 118."""

from __future__ import annotations

import hashlib
import heapq
import json
import re
import threading
import unicodedata
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import cached_property
from pathlib import Path
from types import MappingProxyType
from urllib.parse import unquote, urlsplit

from coduck import actions, assets, common, git, model, pins, tasks
from coduck import state as store
from coduck.names import by_branch, in_full, is_review_name
from coduck.names import parts as name_parts

ISSUE_STATES = ("inbox", "proposed", "todo", "in progress", "paused", "complete", "cancelled")
OPEN = ISSUE_STATES[:5]
PROJECT_STATES = ("open", "closed")
WORDS = 60
APOSTROPHES = "'‘’ʼ"
NAME = re.compile(r"([a-z]*(?:0|[1-9][0-9]*))(?:-[a-z0-9]+)*")
# The id a text starts with, whether or not the rest of it follows the rule of a name.
LEADING_ID = re.compile(r"([a-z]*(?:0|[1-9][0-9]*))(?=-|$)")
KINDS = ("issue", "project", "product")
FOLDERS = {"issue": "issues", "project": "projects", "product": "products"}
KIND_OF = {folder: kind for kind, folder in FOLDERS.items()}
REFERENCES = {
    "product": {},
    "project": {"product": "product", "issues": "issue", "reviews": "review"},
    "issue": {"product": "product", "children": "issue", "blocked-by": "issue", "reviews": "review"},
}
SET = {"product": ("title", "origin"), "project": ("title", "state", "product"), "issue": ("title", "state", "product", "twin", "milestone")}
SETS = {kind: (*fields, "text") for kind, fields in SET.items()}
# The values a change may take away, where every other one only takes another value.
EMPTIED = {"product": ("origin",), "project": (), "issue": ("twin", "milestone")}
# The values of EMPTIED that a user takes away, with unset and with null in a route: the GitHub sync alone takes a
# milestone away.
EMPTIED_BY_USERS = {"product": ("origin",), "project": (), "issue": ("twin",)}
LISTS = {"product": ("labels",), "project": ("issues", "labels", "reviews"), "issue": ("labels", "assignees", "children", "blocked-by", "pull-requests", "reviews")}
ORDERED = ("issues", "children", "reviews")
# The fields each kind gives a meaning; show lists any other as it is written.
KNOWN = {
    "product": ("origin", "labels"),
    "project": ("product", "state", "labels", "issues", "reviews"),
    "issue": ("product", "state", "labels", "children", "reviews", "blocked-by", "pull-requests", "twin", "milestone", "assignees"),
}
ONE_VALUE = {"product": ("origin",), "project": ("product", "state"), "issue": ("product", "state", "twin", "milestone")}
# Rule 585: the fields of one value that a file may leave out.
OPTIONAL = {"product": ("origin",), "project": (), "issue": ("twin", "milestone")}
# Rule 586: the issue a twin names, as owner/repo#N with N of 1 or more, stricter than tasks.PULL_REQUEST in its number.
TWIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+#[1-9][0-9]*")
STATES = {"project": PROJECT_STATES, "issue": ISSUE_STATES}
WHICH = {"project": "open or closed", "issue": "one of " + ", ".join(ISSUE_STATES)}
ARTICLE = {"product": "a product", "project": "a project", "issue": "an issue"}
NO_RULE = "the name follows no rule: a file here is named by an id, as 12 or r5, alone or with a hyphen and words of a to z and digits joined by single hyphens, and .md"
NO_REVIEW_RULE = "follows no rule of a name: a review is named by an id, as 12 or r5, alone or with a hyphen and words of a to z and digits joined by single hyphens"
# Rule 343: what a ref under refs/coduck/branches/ that no name maps to is told, which the listing names by the ref.
NO_BRANCH_RULE = "is the ref of no name: a review named by its branch is the ref refs/coduck/branches/PRODUCT/BRANCH/@N, the product's full name, each component of the branch with each @ written @@, and @ and the round"
DEFAULT_SOURCE = "the text"
# The one format of a review's record that this version reads, rules 117 and 350.
REVIEW_FORMAT = 9
# How a text that names no review is answered, so that an address of a version before 1.0.0, as REPO/N, says how a
# review is named now, rule 116.
NAMED_HOW = {"review": ": a review is named in full, by its branch, or by its branch and round, and one opened before 1.5.0 by its id or by its words, as coduck review list prints them"}
NO_OBJECT = "holds a review.json that is no JSON object"


def words(title: str) -> str:
    """Rule 91: the words of a name, made from a title once, when its file is made."""
    folded = unicodedata.normalize("NFKD", title.casefold())
    plain = "".join(char for char in folded if unicodedata.category(char) != "Mn" and char not in APOSTROPHES)
    joined = re.sub("[^a-z0-9]+", "-", plain).strip("-")
    kept: list[str] = []
    for word in joined.split("-") if joined else []:
        if len("-".join([*kept, word])) > WORDS:
            break
        kept.append(word)
    return "-".join(kept)


def name_for(id_: str, title: str) -> str:
    found = words(title)
    return f"{id_}-{found}" if found else id_


def id_of(name: str) -> str | None:
    """Rule 91: the id a name starts with, or None when the name follows no rule."""
    match = NAME.fullmatch(name)
    return match[1] if match else None


def words_of(name: str) -> str:
    """The words of a name that follows the rule, empty when it is an id alone."""
    return name[len(id_of(name) or name) + 1 :]


def next_id(names: Iterable[str], letter: str = "") -> str:
    """Rules 91 and 402: the letter and one more than the highest number among the ids of exactly that letter of the
    names that follow the rule, the empty letter meaning digits alone, so that an id of another letter never counts;
    or the letter and 1."""
    numbers = (int(found[len(letter) :]) for name in names if (found := id_of(name)) is not None and found.rstrip("0123456789") == letter)
    return f"{letter}{1 + max(numbers, default=0)}"


def order(name: str) -> tuple[str, int, str]:
    """A name's place among the names of its kind: by the letters of its id, its number, then the whole name."""
    found = LEADING_ID.match(name)
    ident = found[1] if found else ""
    letters = ident.rstrip("0123456789")
    return (letters, int(ident[len(letters) :] or -1), name)


def joined(names: Sequence[str], word: str = "and") -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + f" {word} " + names[-1]


def unique(items: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(items))


HEADING = re.compile(r" {0,3}#(?:[ \t](.*))?")
OPENING_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)")
CLOSING_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})[ \t]*")
CLOSING_RUN = re.compile(r"(?:^|(?<=[ \t]))#+$")


def heading_text(content: str) -> str:
    """The title a heading's content gives: without the blanks around it and a closing run of hashes that stands
    after a blank or alone."""
    return CLOSING_RUN.sub("", content.strip(tasks.BLANK), count=1).strip(tasks.BLANK)


def title_line(text: str, header: tasks.Header) -> tuple[int, str] | None:
    """Rule 91: the line of the title, counted from 0, and the title it gives, empty when the heading holds none: the
    first line of the body outside a fenced block that is a heading of level one, a hash up to three spaces in and
    then a blank or nothing. A carriage return that ends a line is its line end."""
    lines = text.split("\n")
    fence = None
    for at in range(header.body, len(lines)):
        line = lines[at].removesuffix("\r")
        if fence is not None:
            closing = CLOSING_FENCE.fullmatch(line)
            if closing and closing[1][0] == fence[0] and len(closing[1]) >= len(fence):
                fence = None
            continue
        opening = OPENING_FENCE.fullmatch(line)
        if opening and not (opening[1][0] == "`" and "`" in opening[2]):
            fence = opening[1]
            continue
        found = HEADING.fullmatch(line)
        if found:
            return at, heading_text(found[1] or "")
    return None


def heading(title: str) -> str:
    """Rule 92: the heading that reads back as the title, with a closing hash where the title would lose one."""
    written = "# " + title
    return written if heading_text(title) == title else written + " #"


def split_lines(text: str, count: int) -> tuple[str, str]:
    """The first count lines of the text with their line ends, the last of them given one if it has none, and the
    rest."""
    at = 0
    for _ in range(count):
        end = text.find("\n", at)
        if end < 0:
            return text + "\n", ""
        at = end + 1
    return text[:at], text[at:]


def with_title(text: str, title: str) -> str:
    """Rule 92: the text with its title line replaced by the heading of the title, or the heading put first in the
    body, before an empty line unless the body is empty or opens with one. Every other byte stays."""
    header = tasks.parse_header(text)
    found = title_line(text, header)
    if found is not None:
        lines = text.split("\n")
        lines[found[0]] = heading(title) + ("\r" if lines[found[0]].endswith("\r") else "")
        return "\n".join(lines)
    head, body = split_lines(text, header.body)
    return head + heading(title) + "\n" + ("" if not body or body.startswith("\n") else "\n") + body


def with_text(text: str, new: str) -> str:
    """Rule 92: the text with everything below its title line replaced by the new text, after an empty line, or,
    without a title line, its whole body replaced. What stands before the title stays."""
    header = tasks.parse_header(text)
    found = title_line(text, header)
    written = new.strip("\n") + "\n" if new.strip() else ""
    if found is None:
        return split_lines(text, header.body)[0] + written
    return split_lines(text, found[0] + 1)[0] + ("\n" + written if written else "")


def new_file(fields: Sequence[tuple[str, str | Sequence[str] | None]], title: str | None, text: str) -> bytes:
    """Rule 92: a new file: the header, when a field has a value, then the heading of the title and the text after
    an empty line. With no title the text holds it, and stands as given, ending in a line end."""
    lines = "".join(f"{line}\n" for key, value in fields for line in tasks.field_lines(key, value))
    head = f"{tasks.FENCE}\n{lines}{tasks.FENCE}\n" if lines else ""
    if title is None:
        return (head + text + ("" if not text or text.endswith("\n") else "\n")).encode()
    return (head + heading(title) + "\n" + ("\n" + text.strip("\n") + "\n" if text.strip() else "")).encode()


def encodable(text: str) -> bool:
    try:
        text.encode()
    except UnicodeEncodeError:
        return False
    return True


def title_value(value: object) -> str:
    """Rule 92: a title is one line without control characters that holds more than space, stored stripped."""
    if not isinstance(value, str) or common.CONTROL.search(value) or not value.strip() or not encodable(value):
        raise common.Malformed(f"a title is one line that holds more than space: {value!r}")
    return value.strip()


def line_value(value: object, what: str) -> str:
    """A label, an assignee or a milestone: one line without control characters that holds more than space, stored
    stripped."""
    if not isinstance(value, str) or common.CONTROL.search(value) or not value.strip() or not encodable(value):
        raise common.Malformed(f"{what} is one line without control characters that holds more than space: {value!r}")
    return value.strip()


def label_value(value: object) -> str:
    return line_value(value, "a label")


def assignee_value(value: object) -> str:
    return line_value(value, "an assignee")


def milestone_value(value: object) -> str:
    return line_value(value, "a milestone")


def origin_value(value: object) -> str:
    if not isinstance(value, str) or not value or common.CONTROL.search(value) or any(char.isspace() for char in value) or not encodable(value):
        raise common.Malformed(f"an origin is one line without white space or control characters: {value!r}")
    return value


def state_value(kind: str, value: object) -> str:
    if value not in STATES[kind]:
        raise common.Malformed(f'"{value}" is no state of {ARTICLE[kind]}; a state is {WHICH[kind]}')
    return str(value)


def pull_request_value(value: object) -> str:
    if not isinstance(value, str) or not tasks.PULL_REQUEST.fullmatch(value):
        raise common.Malformed(f'"{value}" is no pull request in the form owner/repo#N')
    return value


def no_twin(value: object) -> str:
    return f'"{value}" is no twin in the form owner/repo#N, with N of 1 or more'


def twin_value(value: object) -> str:
    """Rule 586: a twin names an issue as owner/repo#N, N a number of 1 or more written without a leading zero."""
    if not isinstance(value, str) or not TWIN.fullmatch(value):
        raise common.Malformed(no_twin(value))
    return value


def name_value(value: object) -> str:
    """A name as a change takes it: text, matched against the names of its kind exactly."""
    if not isinstance(value, str):
        raise common.Malformed(f"a name is text: {value!r}")
    return value


class Unfit(common.Malformed):
    """Rule 92: a text or a title that a change refuses, in words for every caller, which say what is wrong and not
    how to give it right: the command ends them with that, by the case they are, and names the source in it."""

    def __init__(self, words: str, case: str, source: str) -> None:
        super().__init__(words)
        self.case = case
        self.source = source


def text_value(text: object, source: str) -> str:
    """Rule 92: a text that may go into a file, where source says where it came from: no NUL byte, nothing UTF-8
    cannot write, and no first line of three hyphens as the text is written, without the line ends around it, where
    it would open a header."""
    if not isinstance(text, str):
        raise common.Malformed(f"{source} is no text")
    if "\0" in text:
        raise common.Malformed(f"{source} holds a NUL byte, and the files of the state repository are text")
    if not encodable(text):
        raise common.Malformed(f"{source} holds a character that UTF-8 cannot write")
    if text.strip("\n").split("\n", 1)[0].removesuffix("\r") == tasks.FENCE:
        raise Unfit(f"{source} opens with a header", "header", source)
    return text


def opens_with_heading(text: str) -> bool:
    """Whether the first line of the text that holds more than space is a heading of level one."""
    found = title_line(text, tasks.Header())
    return found is not None and not "".join(text.split("\n")[: found[0]]).strip()


def title_from(text: str, source: str) -> str:
    found = title_line(text, tasks.Header())
    if found is None or not found[1]:
        raise Unfit(f"{source} has no heading of level one to take the title from", "no title", source)
    return title_value(found[1])


# Rule 93: what kind of thing each problem is, so that a reader can group problems without reading their words: a
# file that is no text or no plain file, a header that cannot be read or is not there, a field that is missing or
# holds what it cannot take, a state of no kind, a product that names nothing, a name in a list of references that
# counts for nothing, a file or folder in a kind's folder that is no thing, a kind's folder that is no folder, and a
# review ref that is no review this version reads.
PROBLEM_GROUPS = ("unreadable", "header", "field", "state", "product", "reference", "stray", "repository", "review")


@dataclass(frozen=True)
class Problem:
    """Rule 93: something that does not fit, at a path, on a line counted from 1 or on none, in words, of one of the
    PROBLEM_GROUPS; it belongs to the thing of a kind and a name, or to none when it is a problem of the repository.
    Where it is about a field, it names the field, and where it is about a name that leads nowhere or stands twice,
    that name as written. The path of a review ref's problem is the ref, and its kind review."""

    path: str
    line: int | None
    words: str
    group: str
    kind: str | None = None
    name: str | None = None
    field: str | None = None
    ref: str | None = None

    def shown(self) -> str:
        return f"{self.path}: {self.words}" if self.line is None else f"{self.path}:{self.line}: {self.words}"

    def as_dict(self) -> dict:
        about = {key: value for key, value in (("field", self.field), ("ref", self.ref)) if value is not None}
        return {"path": self.path, "line": self.line, "words": self.words, "group": self.group, "kind": self.kind, "name": self.name} | about


def entries(found: tasks.Field | None) -> list[tuple[int, str]]:
    """Each value of a field with its line: the one value, or each item, where an empty item between brackets is
    dropped."""
    if found is None:
        return []
    return [(line, item) for line, item in found.values() if item or found.items is None or found.block]


def held(found: tasks.Field | None) -> tuple[int, str] | None:
    """Rule 93: the one value of a field that takes one, with its line, which a list on lines of one item gives as
    well; None when it holds none, or a list."""
    values = entries(found)
    if found is None or len(values) != 1 or not values[0][1] or (found.items is not None and not found.block):
        return None
    return values[0]


def several(found: tasks.Field | None) -> bool:
    """Whether a field that takes one value holds a list instead: between brackets, or on two lines or more."""
    if found is None or found.items is None:
        return False
    values = entries(found)
    return len(values) > 1 or (len(values) == 1 and not found.block)


@dataclass
class Thing:
    """Rule 93: a product, a project or an issue, read from its file: the text, None for a file that is no text or no
    plain file, its header, whether it is usable, its title and the text below it, and its problems. Of a thing that
    is not usable no field is used."""

    kind: str
    name: str
    path: str
    raw: str | None
    header: tasks.Header
    usable: bool
    title: str
    problems: list[Problem]
    text: str | None = None

    def field(self, key: str) -> tasks.Field | None:
        return self.header.get(key) if self.usable else None

    def value(self, key: str) -> str | None:
        found = held(self.field(key))
        return None if found is None else found[1]

    def items(self, key: str) -> list[str]:
        """The items of a list, each once, at its first place; a field of one value counts as a list of it."""
        return unique(item for _, item in entries(self.field(key)))


@dataclass
class Catalog:
    """Rule 93: what main holds, read: the commit, the version it names (rule 352), the things by kind and name, when
    and by whom each file was created and changed, the names each kind's folder holds, which a new name passes over,
    the refusal of a write into a kind whose folder is no folder, and the problems of what is no thing: a file or a
    folder in a kind's folder, and a kind's folder that is no folder. Read with it, rules 115 and 121: the tip of
    every review ref by the rest of its name, the reviews this version reads by name, each as review_summary gives it,
    and the problems of the review refs it does not read; the names of every review ref whose name follows the rule
    are taken under review. Every problem and who names whom are derived from those when they are first asked for, so
    that the catalog a change reads, which asks for neither, derives neither."""

    version: str | None
    things: dict[str, dict[str, Thing]]
    stamps: dict[str, tuple[store.Stamp, store.Stamp]]
    taken: dict[str, set[str]] = field(default_factory=dict)
    unwritable: dict[str, str] = field(default_factory=dict)
    strays: list[Problem] = field(default_factory=list)
    tips: dict[str, str] = field(default_factory=dict)
    reviews: dict[str, dict] = field(default_factory=dict)
    refused: list[Problem] = field(default_factory=list)

    main_version: str | None = None

    # Two readers of the server's catalog may each derive a part at once; both derive the same, so either one stays.
    @cached_property
    def problems(self) -> list[Problem]:
        """Every problem, in the order the command shows them: by path, then by line, those of no line first."""
        found = self.strays + self.refused + [problem for kind in KINDS for thing in self.things[kind].values() for problem in thing.problems]
        return sorted(found, key=lambda p: (p.path, -1 if p.line is None else p.line))

    @cached_property
    def reviewed_by(self) -> dict[str, dict[str, list[str]]]:
        """Rule 121: for each review that a usable project or issue names, those that name it, by kind, in the order
        of names."""
        found: dict[str, dict[str, list[str]]] = {}
        for kind in ("project", "issue"):
            for review, holders in named_by(self.things[kind], "reviews").items():
                found.setdefault(review, {"project": [], "issue": []})[kind] = holders
        return found

    @cached_property
    def reviewed_through(self) -> dict[str, list[dict]]:
        """Rule 121: for each review, the usable projects that do not name it themselves and whose board holds an issue
        that names it, a child of a child among them, each with those issues in the order of its board, the projects
        in the order of names."""
        found: dict[str, list[dict]] = {}
        for name in sorted(self.things["project"], key=order):
            thing = self.things["project"][name]
            if thing.usable:
                for entry in reviews_through(self, thing, board(self, thing.items("issues"))):
                    found.setdefault(entry["name"], []).append({"project": name, "issues": entry["issues"]})
        return found

    @cached_property
    def projects_of(self) -> dict[str, list[str]]:
        return named_by(self.things["project"], "issues")

    @cached_property
    def parents_of(self) -> dict[str, list[str]]:
        return named_by(self.things["issue"], "children")

    @cached_property
    def blocking(self) -> dict[str, list[str]]:
        return named_by(self.things["issue"], "blocked-by")

    @cached_property
    def boards_of(self) -> dict[str, list[str]]:
        """Rule 178: for each issue, the usable projects whose board holds it, directly or through the usable issues it
        is a part of, a part of a part among them, in the order of names; those of an issue in no project none."""
        found: dict[str, list[str]] = {}
        for name in self.things["issue"]:
            met, work, boards = {name}, [name], set()
            while work:
                at = work.pop()
                boards.update(self.projects_of.get(at, ()))
                work += [parent for parent in self.parents_of.get(at, ()) if parent not in met]
                met.update(self.parents_of.get(at, ()))
            found[name] = sorted(boards, key=order)
        return found

    @cached_property
    def attached(self) -> dict[str, store.Stamp]:
        """Rule 271: the stamps of the newest attach of a file to each thing along the catalog's commit, as
        assets.attached_at reads them, a function of that commit alone; none before the first write."""
        where = store.repository()
        return {} if where is None or self.version is None else assets.attached_at(where, self.version)


def named_by(things: dict[str, Thing], key: str) -> dict[str, list[str]]:
    """Each item of the list key of the usable things, with the names of the things that hold it, by name."""
    found: dict[str, list[str]] = {}
    for name in sorted(things, key=order):
        for item in things[name].items(key):
            found.setdefault(item, []).append(name)
    return found


def file_problems(kind: str, header: tasks.Header) -> list[tuple[int | None, str, str, str | None]]:
    """Rules 93 and 585: what makes a file of text unusable, each with its group and the field it is about, None for
    none: a header that cannot be read, about the field of its line where that line is one, for an issue and a project
    no header at all, a required field missing, a list where one value goes, a state of no kind, a twin in another
    form than owner/repo#N, and a milestone of blanks alone."""
    found: list[tuple[int | None, str, str, str | None]] = []
    if kind != "product" or header.unclosed or header.crlf or header.problems:
        keys = {held_field.line: held_field.key for held_field in header.fields}
        found += [(line, words, "header", keys.get(line)) for line, words in tasks.header_problems(header, f"{ARTICLE[kind]}'s file")]
        if found:
            return found
    for key in ONE_VALUE[kind]:
        held_field = header.get(key)
        value = held(held_field)
        if held_field is not None and several(held_field):
            found.append((held_field.line, f"{key} takes one value", "field", key))
        elif value is None:
            if key not in OPTIONAL[kind]:
                found.append((1, f"the header has no {key}", "field", key))
        elif key == "state" and value[1] not in STATES[kind]:
            found.append((value[0], f'"{value[1]}" is no state; {ARTICLE[kind]}\'s state is {WHICH[kind]}', "state", key))
        elif key == "twin" and not TWIN.fullmatch(value[1]):
            found.append((value[0], no_twin(value[1]), "field", key))
        elif key == "milestone" and not value[1].strip():
            found.append((value[0], "the milestone holds no more than space", "field", key))
    return found


def read_thing(kind: str, name: str, path: str, entry: store.Entry, data: bytes) -> Thing:
    said: list[tuple[int | None, str, str, str | None]] = []
    raw = None
    if entry.mode not in git.PLAIN_MODES:
        said.append((None, f"the file is no plain file but {git.NOT_PLAIN.get(entry.mode, f'an entry of mode {entry.mode}')}", "unreadable", None))
    elif (why := tasks.why_no_text(data)) is not None:
        said.append((None, f"the file is no text: {why}", "unreadable", None))
    else:
        raw = data.decode()
    header = tasks.Header() if raw is None else tasks.parse_header(raw)
    if raw is not None:
        said += file_problems(kind, header)
    usable = not said
    found = None if raw is None else title_line(raw, header)
    title = found[1] if found is not None and found[1] and (usable or kind != "product") else name
    text = None if raw is None else split_lines(raw, header.body if found is None else found[0] + 1)[1].strip("\n")
    return Thing(kind, name, path, raw, header, usable, title, [Problem(path, line, words, group, kind, name, key) for line, words, group, key in said], text)


def hinted(names: Iterable[str], text: str) -> str | None:
    """Rule 93: the name a text that names nothing may have meant, when one of the names alone has the id it starts
    with, or, when it starts with none, has it as its words; None when no one name does."""
    leading = LEADING_ID.match(text)
    fits = [name for name in names if (id_of(name) == leading[1] if leading else bool(text) and words_of(name) == text)]
    return fits[0] if len(fits) == 1 else None


def hint(issues: Iterable[str], text: str) -> str:
    """Rule 93: the words that end a reference that leads nowhere with the name it may have meant, empty when none."""
    found = hinted(issues, text)
    return "" if found is None else f": a reference holds the whole name, as {found}"


def reference_problems(things: dict[str, dict[str, Thing]], thing: Thing) -> list[tuple[int, str, str, str, str | None]]:
    """Rule 93: the references of a usable thing that name nothing or name one thing twice, and its pull requests
    in another form, each with its group, its field and the name as written, None for a pull request. None of them
    makes the thing unusable."""
    found: list[tuple[int, str, str, str, str | None]] = []
    for key, target in REFERENCES[thing.kind].items():
        if key == "product":
            value = held(thing.field(key))
            if value is not None and value[1] not in things["product"]:
                found.append((value[0], f"product names {value[1]}, which is no product", "product", key, value[1]))
            continue
        seen: set[str] = set()
        twice: set[str] = set()
        for line, item in entries(thing.field(key)):
            if item in seen:
                if item not in twice:
                    twice.add(item)
                    found.append((line, f"{key} names {item} twice; it counts once, at its first place", "reference", key, item))
            elif target == "issue" and item not in things["issue"]:
                found.append((line, f"{key} names {item}, which is no issue{hint(things['issue'], item)}", "reference", key, item))
            seen.add(item)
    if thing.kind == "issue":
        found += [(line, f'"{item}" is no pull request in the form owner/repo#N', "field", "pull-requests", None) for line, item in entries(thing.field("pull-requests")) if not tasks.PULL_REQUEST.fullmatch(item)]
    return found


def record_object(data: bytes | None) -> dict | None:
    """Rule 117: the bytes of a review's record read as a JSON object, None when there are none or they hold no JSON
    object."""
    try:
        found = None if data is None else json.loads(data)
    except (ValueError, RecursionError):
        return None
    return found if isinstance(found, dict) else None


def stated_format(record: dict) -> int | None:
    """The format a review's record states, format 1 when it states none, as everything written before reviews
    recorded their format; None when what it states is no format, a whole number from 1 up."""
    found = record.get("format", 1)
    return found if type(found) is int and found >= 1 else None


def format_problem(record: dict) -> str | None:
    """Rule 117: why a review's record is in no format this version reads, in words that follow the review's name;
    None when it is in REVIEW_FORMAT, the one format readers know. An older format is said without advice, whatever
    brings it there, though coduck state migrate brings a review of the state repository in format 8 to format 9, rule
    361."""
    found = stated_format(record)
    if found is None:
        return f"states the format {record.get('format')!r}, which is no format: a format is a whole number from 1 up"
    if found < REVIEW_FORMAT:
        return f"is in format {found}, which this version of CoDuck does not read"
    if found > REVIEW_FORMAT:
        return f"is in format {found}, written by a newer CoDuck"
    return None


def review_record(name: str, data: bytes | None) -> dict | str:
    """Rules 115 and 117: the record of the review ref of the name, the rest of the ref after its prefix, from the
    bytes at its tip or None where the tip holds none: a JSON object in the format this version reads, or else why the
    ref is no review this version reads, in words that follow the words "review NAME": a ref under
    refs/coduck/branches/ that no name maps to, named by that ref, rule 343, a name that follows no rule of either
    form, rule 341, a tip that holds no review.json or one that is no JSON object, or a record in another format."""
    if name.startswith(store.BRANCHES):
        return NO_BRANCH_RULE
    if not is_review_name(name):
        return NO_REVIEW_RULE
    if data is None:
        return "holds no review.json"
    record = record_object(data)
    if record is None:
        return NO_OBJECT
    return format_problem(record) or record


def review_summary(record: dict) -> dict:
    """Rule 121: what a review's record says of it where an issue or a project shows it: its title, state and product,
    its labels, when it was opened, and when it finished, None while it is open."""
    return {key: record.get(key) for key in ("title", "state", "product", "opened", "finished")} | {"labels": record.get("labels", [])}


def catalog_reviews(snapshot: store.Snapshot, taken: set[str]) -> tuple[dict[str, dict], list[Problem]]:
    """Rules 115 and 117: the reviews of the snapshot this version reads, by name, as review_summary gives them, and a
    problem of the group review for every other review ref: one whose name follows no rule, one whose tip holds no
    review.json, or one in another format. Every name that follows the rule goes into taken, read or not, so that a
    review this version cannot read is still named and refused with its reason."""
    return reviews_read(snapshot.reviews, lambda name: catalog_review(name, snapshot.records.get(name)), taken)


def reviews_read(names: Iterable[str], entry: Callable[[str], dict | Problem], taken: set[str]) -> tuple[dict[str, dict], list[Problem]]:
    """The reviews and the problems of catalog_reviews, of the names given, each name's as entry gives it, in the
    order of names."""
    reviews: dict[str, dict] = {}
    refused: list[Problem] = []
    for name in sorted(names, key=order):
        if is_review_name(name):
            taken.add(name)
        found = entry(name)
        if isinstance(found, Problem):
            refused.append(found)
        else:
            reviews[name] = found
    return reviews, refused


def catalog_review(name: str, data: bytes | None) -> dict | Problem:
    """Rules 115 and 117: what the catalog knows of one review ref, by the rest of its name and the bytes of the record
    at its tip, None where it holds none: the review's summary, or the problem of a ref this version does not read."""
    found = review_record(name, data)
    if isinstance(found, str):
        return Problem(store.review_ref(name), None, f"review {name} {found}", "review", "review", name if is_review_name(name) else None)
    return review_summary(found)


def catalog(snapshot: store.Snapshot, stamps: bool = True) -> Catalog:
    """Rule 93: every product, project and issue of the snapshot, read file by file, so that a file that cannot be
    read stops nothing else, with every problem it can have, and the reviews of the snapshot as catalog_reviews reads
    them. Only the three folders are read; anything else at the top is left alone. With stamps, the history of main
    says when and by whom each file was created and changed."""
    things: dict[str, dict[str, Thing]] = {kind: {} for kind in KINDS}
    strays: list[Problem] = []
    taken: dict[str, set[str]] = {kind: set() for kind in (*KINDS, "review")}
    unwritable: dict[str, str] = {}
    # A folder one level down, known by what it holds or, empty, by the snapshot's folders.
    inside = {folder for folder in snapshot.folders if folder.count("/") == 1}
    for path in sorted(snapshot.entries):
        found = thing_of(path)
        if found is not None:
            kind, name = found
            taken[kind].add(name)
            things[kind][name] = read_thing(kind, name, path, snapshot.entries[path], snapshot.files.get(path, b""))
            continue
        top, _, rest = path.partition("/")
        kind = KIND_OF.get(top)
        if kind is None:
            continue
        if not rest:
            unwritable[kind] = f"{top} is no folder, so CoDuck writes no {top}"
            strays.append(Problem(top, None, f"{top} is no folder, so CoDuck reads no {top}", "repository"))
            continue
        part, _, deeper = rest.partition("/")
        if deeper:
            inside.add(f"{top}/{part}")
        else:
            strays.append(Problem(path, None, NO_RULE, "stray"))
    for folder in sorted(inside):
        top, _, part = folder.partition("/")
        kind = KIND_OF.get(top)
        if kind is None:
            continue
        strays.append(Problem(f"{folder}/", None, f"a folder inside {top}/, which holds files alone; CoDuck reads nothing in it", "stray"))
        if part.endswith(".md") and NAME.fullmatch(part.removesuffix(".md")):
            taken[kind].add(part.removesuffix(".md"))
    for kind in KINDS:
        for thing in things[kind].values():
            with_references(things, thing)
    reviews, refused = catalog_reviews(snapshot, taken["review"])
    return Catalog(snapshot.commit, things, store.history(snapshot) if stamps else {}, taken, unwritable, strays, dict(snapshot.reviews), reviews, refused, snapshot.version)


def thing_of(path: str) -> tuple[str, str] | None:
    """Rule 91: the kind and the name of the thing whose file the path is, a file directly in a kind's folder named
    by a name that follows the rule and .md; None for any other path."""
    top, _, part = path.partition("/")
    kind = KIND_OF.get(top)
    name = part.removesuffix(".md")
    if kind is None or "/" in part or not part.endswith(".md") or NAME.fullmatch(name) is None:
        return None
    return kind, name


def with_references(things: dict[str, dict[str, Thing]], thing: Thing) -> None:
    """Rule 93: the problems of a usable thing completed by those of its references, in the order of their lines."""
    if thing.usable:
        extra = reference_problems(things, thing)
        thing.problems = sorted(thing.problems + [Problem(thing.path, line, words, group, thing.kind, thing.name, key, ref) for line, words, group, key, ref in extra], key=lambda p: p.line or 0)


CHANGE_CATALOG = "catalog"


def change_catalog(snapshot: store.Snapshot) -> Catalog:
    """Rule 93: the catalog without stamps that a change reads, derived once for each snapshot and kept with it. Of a
    snapshot that a change of many things made of an earlier one, it is the earlier one's with the things of the
    files written read again, so that a change of many things reads each file once and then those it writes."""
    found = snapshot.derived.get(CHANGE_CATALOG)
    if not isinstance(found, Catalog):
        earlier = None if snapshot.earlier is None else snapshot.earlier.get(CHANGE_CATALOG)
        found = reread(earlier, snapshot) if isinstance(earlier, Catalog) else catalog(snapshot, stamps=False)
        snapshot.derived[CHANGE_CATALOG] = found
    return found


def reread(cat: Catalog, snapshot: store.Snapshot) -> Catalog:
    """Rule 93: the catalog of a snapshot that holds what cat was read from with other bytes in the files it names as
    written, which are files that main holds, since a change of many things changes no other and a new thing is a
    write of its own: the things of those files read again, with their problems, and the rest as cat holds it. What a
    thing's problems say of another thing is only whether it exists, which such a write does not change, and a file
    that is no thing's holds nothing a catalog reads."""
    things = {kind: dict(held) for kind, held in cat.things.items()}
    again: list[Thing] = []
    for path in sorted(snapshot.written):
        found = thing_of(path)
        if found is not None:
            kind, name = found
            things[kind][name] = read_thing(kind, name, path, snapshot.entries[path], snapshot.files[path])
            again.append(things[kind][name])
    for thing in again:
        with_references(things, thing)
    return Catalog(snapshot.commit, things, {}, cat.taken, cat.unwritable, cat.strays, cat.tips, cat.reviews, cat.refused, snapshot.version)


# The most commits a move of main may bring for the server's catalog to follow it, rule 428; a longer one, as a
# history brought in by hand, is read anew.
FOLLOWED = 50
FOLDER_MODE = "040000"
type Entries = dict[str, tuple[str, str]]


def followed(cat: Catalog, where: Path, main: str, tips: Mapping[str, str]) -> Catalog | None:
    """Rule 428: the catalog with stamps of the commit main of the state repository at where and of the review refs
    given by name with their tips, made from cat, the catalog with stamps of an earlier commit and earlier tips, as a
    catalog read anew holds it: the things of the files the move of main changed read again, from the trees of the
    two commits and the blobs that changed, with their stamps and the attaches from one log of the new commits, and
    the records of the review refs that moved. None where only a catalog read anew can say: a move of main that is no
    line of at most FOLLOWED commits from cat's, each the one parent of the next, since only along such a line is the
    log of the new commits the newest part of the log of all of them, and one that touches anything in a kind's
    folder but a thing's file, at its end or at any commit on the way, since a folder that came and went leaves the
    stamps of its files in that log."""
    things, stamps, taken, version, attaches = cat.things, cat.stamps, cat.taken, cat.main_version, cat.__dict__.get("attached")
    if main != cat.version:
        commit = None if cat.version is None else line_to(where, cat.version, main)
        if cat.version is None or commit is None:
            return None
        log = git.line_log(where, main, [*store.KINDS, assets.ROOT], start=cat.version)
        touched = {path for *_, changes in log for _, path in changes if path.partition("/")[0] in store.KINDS}
        moved = None if any(thing_of(path) is None for path in touched) else moved_things(where, cat.version, main, {path.partition("/")[0] for path in touched})
        if moved is None:
            return None
        things, taken = with_moved(cat, where, moved[0])
        stamps = followed_stamps(cat.stamps, log, moved[1])
        version = store.version_in(main, ("commit", commit))
        attaches = None if attaches is None else {**attaches, **assets.attaches_in(log)}
    reviews, refused = cat.reviews, cat.refused
    if list(tips.items()) != list(cat.tips.items()):
        moved_tips = {name: tip for name, tip in tips.items() if cat.tips.get(name) != tip}
        records = dict(zip(moved_tips, git.read_blobs(where, [f"{tip}:review.json" for tip in moved_tips.values()]), strict=True))
        problems = {problem.path: problem for problem in cat.refused}
        taken = {**taken, "review": set()}

        def entry(name: str) -> dict | Problem:
            if name in records:
                return catalog_review(name, records[name])
            return cat.reviews[name] if name in cat.reviews else problems[store.review_ref(name)]

        reviews, refused = reviews_read(tips, entry, taken["review"])
    found = Catalog(main, things, stamps, taken, cat.unwritable, cat.strays, dict(tips), reviews, refused, version)
    if attaches is not None:
        found.__dict__["attached"] = attaches
    return found


def line_to(where: Path, old: str, new: str) -> bytes | None:
    """Rule 428: the object of the commit new, read from the batch, where new follows old by a line of at most
    FOLLOWED commits, each the one parent of the next; None for any other move of main, as one back, one past a merge
    or one onto a history made anew."""
    at, first = new, None
    for _ in range(FOLLOWED):
        (found,) = git.read_objects(where, [at])
        if found is None or found[0] != "commit":
            return None
        first = found[1] if first is None else first
        parents = [line.removeprefix(b"parent ").decode() for line in found[1].partition(b"\n\n")[0].split(b"\n") if line.startswith(b"parent ")]
        if len(parents) != 1:
            return None
        if parents[0] == old:
            return first
        at = parents[0]
    return None


def moved_things(where: Path, old: str, new: str, touched: set[str]) -> tuple[dict[tuple[str, str], tuple[str, str] | None], dict[str, Entries]] | None:
    """Rule 428: what a move of main from old to new changed of the things, read from the batch: each thing's file
    that differs, by the thing's kind and name, as its mode and object id in new or None where new holds none; and the
    entries in new of each kind's folder whose tree differs or that touched names, by folder. None where the move
    changes anything else in a kind's folder, or a kind's folder that is no folder, which only a catalog read anew
    can say."""
    before, after = git.tree_modes(where, [f"{old}:", f"{new}:"])
    if before is None or after is None:
        return None
    folders = [folder for folder in store.KINDS if before.get(folder) != after.get(folder) or folder in touched]
    names = [f"{commit}:{folder}" for folder in folders for commit, root in ((old, before), (new, after)) if folder in root]
    trees = dict(zip(names, git.tree_modes(where, names), strict=True))
    # A kind's entry that is no folder reads as no tree.
    if any(tree is None for tree in trees.values()):
        return None
    changed: dict[tuple[str, str], tuple[str, str] | None] = {}
    held: dict[str, Entries] = {}
    for folder in folders:
        was, now = trees.get(f"{old}:{folder}") or {}, trees.get(f"{new}:{folder}") or {}
        held[folder] = now
        for name in sorted(was.keys() | now.keys()):
            if was.get(name) != now.get(name):
                found = thing_of(f"{folder}/{name}")
                if found is None or any(entry is not None and entry[0] == FOLDER_MODE for entry in (was.get(name), now.get(name))):
                    return None
                changed[found] = now.get(name)
    return changed, held


def with_moved(cat: Catalog, where: Path, changed: Mapping[tuple[str, str], tuple[str, str] | None]) -> tuple[dict[str, dict[str, Thing]], dict[str, set[str]]]:
    """Rule 428: the things and the names taken of cat with the things' files changed as given, by kind and name,
    each read again or gone; the references of the things read again checked, and where the move made or took away
    a thing, those of every thing, since a reference or its hint that led nowhere may lead somewhere then, in the
    order of their paths as a catalog read anew holds them."""
    paths = {(kind, name): f"{FOLDERS[kind]}/{name}.md" for kind, name in changed}
    plain = {paths[key]: entry[1] for key, entry in changed.items() if entry is not None and entry[0] in git.PLAIN_MODES}
    data = store.contents(where, plain)
    things = {kind: dict(held) for kind, held in cat.things.items()}
    taken = {kind: set(held) for kind, held in cat.taken.items()}
    again: set[tuple[str, str]] = set()
    for (kind, name), entry in changed.items():
        path = paths[kind, name]
        if entry is None:
            things[kind].pop(name, None)
            taken[kind].discard(name)
        else:
            things[kind][name] = read_thing(kind, name, path, store.Entry(entry[0], "commit" if entry[0] == "160000" else "blob", entry[1]), data.get(path, b""))
            taken[kind].add(name)
            again.add((kind, name))
    if any(things[kind].keys() != cat.things[kind].keys() for kind in KINDS):
        # A usable thing's problems are those of its references alone, which are checked again here.
        things = {kind: {name: held[name] if (kind, name) in again or not held[name].usable else replace(held[name], problems=[]) for name in sorted(held, key=lambda name: held[name].path)} for kind, held in things.items()}
        again = {(kind, name) for kind, held in things.items() for name, thing in held.items() if thing.usable}
    for kind, name in sorted(again):
        with_references(things, things[kind][name])
    return things, taken


def followed_stamps(stamps: Mapping[str, tuple[store.Stamp, store.Stamp]], log: Sequence[tuple[str, str, int, str, Sequence[tuple[str, str]]]], held: Mapping[str, Entries]) -> dict[str, tuple[store.Stamp, store.Stamp]]:
    """Rule 428: the stamps of a catalog, when and by whom each file of the three folders was created and last
    changed, after a move along a line whose new commits the log gives, newest first: a commit of the log is newer
    than every commit before the move, so it decides where it touched a file. A file is kept while it is there: in a
    folder of held, those of the folders the move touched, by its entries there, and elsewhere as before the move."""
    created, changed = store.stamps_of(log)
    was_created = {path: pair[0] for path, pair in stamps.items()} | created
    was_changed = {path: pair[1] for path, pair in stamps.items()} | changed

    def there(path: str) -> bool:
        folder, _, name = path.partition("/")
        found = held[folder].get(name) if folder in held and "/" not in name else ("", "")
        return found is not None and found[0] != FOLDER_MODE

    return {path: (was_created[path], was_changed[path]) for path in was_created if there(path)}


class Ambiguous(common.Refused):
    """Rule 95: a short form that fits several things at one step, in words and with their names."""

    def __init__(self, words: str, names: list[str]) -> None:
        super().__init__(words)
        self.names = names


def names_of(cat: Catalog, kind: str) -> Iterable[str]:
    """The names of a kind that a short form is looked up among: the things of a product, project or issue, and the
    review refs whose names follow the rule, rule 116, those this version cannot read among them."""
    return cat.taken["review"] if kind == "review" else cat.things[kind]


def lookup(cat: Catalog, kind: str, given: str) -> str:
    """Rules 95, 116 and 346: the name a short form on the command line names: the name itself, for a review also the
    first round of a branch written with its number, else the one thing whose id it is, else the one thing whose words
    it is, among names_of the kind, and for a review last the one a branch names, with or without its round, as
    named_by_branch finds it. Several at one step are refused, and so is nothing at all."""
    names = names_of(cat, kind)
    if given in names:
        return given
    full = in_full(given) if kind == "review" else None
    if full is not None and full in names:
        return full
    by_id = sorted((name for name in names if id_of(name) == given), key=order)
    if len(by_id) == 1:
        return by_id[0]
    if by_id:
        raise Ambiguous(f"{kind} {given} is the id of {joined(by_id)}; name the {kind} in full", by_id)
    by_words = sorted((name for name in names if given and words_of(name) == given), key=order)
    if len(by_words) == 1:
        return by_words[0]
    if by_words:
        raise Ambiguous(f"{given} is the words of {joined(by_words)}; name the {kind} in full", by_words)
    found = named_by_branch(names, given) if kind == "review" else None
    if found is not None:
        return found
    raise common.NotFound(f"there is no {kind} {given}{NAMED_HOW.get(kind, '')}")


def named_by_branch(names: Iterable[str], given: str) -> str | None:
    """Rule 346: the review that a branch alone names, the newest round of the branch, or a branch, a colon and a
    round, that round of it, in the one product that has such a review; None where no product has one, and refused,
    with their names, where several products have."""
    wanted = by_branch(given)
    if wanted is None:
        return None
    branch, round = wanted
    rounds: dict[str, dict[int, str]] = {}
    for name in names:
        found = name_parts(name)
        if found is not None and found[1] == branch:
            rounds.setdefault(found[0], {})[found[2]] = name
    fits = sorted((held[max(held) if round is None else round] for held in rounds.values() if round is None or round in held), key=order)
    if len(fits) > 1:
        raise Ambiguous(f"review {given} names a review of the branch {branch} in {len(fits)} products, {joined(fits)}; name the review in full", fits)
    return fits[0] if fits else None


def found_thing(cat: Catalog, kind: str, name: str) -> Thing:
    thing = cat.things[kind].get(name)
    if thing is None:
        raise common.NotFound(f"there is no {kind} {name}")
    return thing


def found_reference(cat: Catalog, kind: str, name: str) -> None:
    """Rule 121: refuses a name, written into a field that names things of the kind, that names none here: an issue
    of main, or a review of the state repository that this version reads."""
    if kind == "review":
        if name not in cat.reviews:
            raise common.NotFound(f"there is no review {name}")
    else:
        found_thing(cat, kind, name)


def found_owner(cat: Catalog, kind: str, name: str) -> None:
    """Rule 261: refuses a name in full that names no thing that takes attached files: a product, a project or an
    issue whose file is on main, read or not, or a review whose ref is there, read or not."""
    if name not in names_of(cat, kind):
        raise common.NotFound(f"there is no {kind} {name}")


def review_row(cat: Catalog, name: str) -> dict:
    """Rule 121: a reference to a review as an issue or a project shows it: here, with its title, state and product,
    when it is a review this version reads, and otherwise not here."""
    found = cat.reviews.get(name)
    if found is None:
        return {"name": name, "here": False}
    return {"name": name, "here": True, "title": found["title"], "state": found["state"], "product": product_ref(cat, found["product"])}


def review_part_of(cat: Catalog, review: str) -> dict:
    """Rule 121: the projects and the issues that name a review in their reviews, in the order of names."""
    found = cat.reviewed_by.get(review, {})
    return {"projects": list(found.get("project", [])), "issues": list(found.get("issue", []))}


def projects_of(cat: Catalog, review: str) -> dict:
    """Rule 121: the projects of a review: those that name it, and through, each project that does not name it and
    holds an issue that names it on its board, with those issues; each once, the projects in the order of names."""
    return {"projects": review_part_of(cat, review)["projects"], "through": [dict(entry) for entry in cat.reviewed_through.get(review, [])]}


def all_projects_of(cat: Catalog, review: str) -> list[str]:
    """Rule 121: every project of a review, those that name it and those through its issues, in the order of names."""
    held = projects_of(cat, review)
    return sorted({*held["projects"], *(entry["project"] for entry in held["through"])}, key=order)


def blocked(cat: Catalog, name: str) -> bool:
    """Rule 94: whether an issue is blocked: a usable issue that it names in blocked-by is open."""
    issues = cat.things["issue"]
    thing = issues.get(name)
    if thing is None or not thing.usable:
        return False
    return any((blocker := issues.get(item)) is not None and blocker.usable and blocker.value("state") in OPEN for item in thing.items("blocked-by"))


def part_of(cat: Catalog, name: str) -> dict:
    """Rule 94: what an issue is a part of, read from the usable projects and issues that name it."""
    return {"projects": list(cat.projects_of.get(name, [])), "issues": list(cat.parents_of.get(name, []))}


def opened(cat: Catalog, names: Iterable[str]) -> int:
    """How many of the names are of issues that are open; a name that leads nowhere and an issue that cannot be read
    are not."""
    issues = cat.things["issue"]
    return sum(name in issues and issues[name].value("state") in OPEN for name in names)


def shown(found: store.Stamp) -> dict:
    return {"at": found.at, "by": found.by, "role": found.role}


# The newest write of a thing's own besides its file, by FOLDER/NAME, as issues/NAME: the newest commit of its comments
# ref, as commented reads it, or of an attach, as assets.attached reads it.
type Said = Mapping[str, store.Stamp]
# The stamps of a read that gives no comments refs, as one of a catalog without a state repository.
UNSAID: Said = MappingProxyType({})


@dataclass
class Commented:
    """The stamps of the newest commits of the comments refs read last, by commit, kept by where the state repository
    is: a cache of what commits hold, which no write makes stale, since a write makes another commit, rule 428."""

    lock: threading.Lock = field(default_factory=threading.Lock)
    where: Path | None = None
    stamps: dict[str, store.Stamp] = field(default_factory=dict)


COMMENTED = Commented()


def commented(where: Path | None) -> dict[str, store.Stamp]:
    """Rules 200 and 202: by the rest of the name of each comments ref, issues/NAME or projects/NAME, when, by whom and
    on which side its newest commit was written, a comment, a reply, a resolve or a reopen, by its author time, its
    author and its Role trailer, as a change of a file is stamped; from one listing of the refs, the operation's,
    rule 427, and one read of those newest commits the process did not read before, rule 428, which reads no file of
    them, so that a ref this version cannot read counts too. None while there is no state repository. Never kept in
    the catalog, since main and the review refs alone decide that."""
    heads = {} if where is None else git.refs(where, COMMENTS)
    if where is None or not heads:
        return {}
    tips = set(heads.values())
    with COMMENTED.lock:
        known = COMMENTED.stamps if COMMENTED.where == where else {}
        read = git.commit_stamps(where, sorted(tips - known.keys()))
        held = {sha: known[sha] if sha in known else store.stamped(*read[sha]) for sha in tips}
        COMMENTED.where, COMMENTED.stamps = where, held
    return {name.removeprefix(COMMENTS): held[sha] for name, sha in heads.items()}


def newest(stamps: Iterable[store.Stamp | None]) -> store.Stamp | None:
    """The newest of the stamps by its time, the first of those of one time, None for none."""
    return max((found for found in stamps if found is not None), key=lambda found: found.at, default=None)


def at_of(found: store.Stamp | None) -> str:
    """The time of a stamp, the empty text for none, so that a thing without a stamp sorts last among the newest."""
    return "" if found is None else found.at


def changed_of(cat: Catalog, thing: Thing) -> store.Stamp | None:
    found = cat.stamps.get(thing.path)
    return None if found is None else found[1]


def issue_activity(cat: Catalog, thing: Thing, said: Said) -> store.Stamp | None:
    """Rules 200 and 271: an issue's latest activity, the newest of the last commit on main that changed its file, the
    newest commit on its comments ref and the newest attach of a file to it."""
    return newest([changed_of(cat, thing), said.get(f"issues/{thing.name}")])


def stamp(cat: Catalog, path: str, which: int) -> dict | None:
    found = cat.stamps.get(path)
    return None if found is None else shown(found[which])


def product_ref(cat: Catalog, name: str | None) -> dict | None:
    """The product a thing names, with its title, which is None where the name leads nowhere; None where the thing
    names none or cannot be read."""
    if name is None:
        return None
    product = cat.things["product"].get(name)
    return {"name": name, "title": None if product is None else product.title}


SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://")
SCHEMED = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://(?:[^/?#]*@)?([^/?#]*)(.*)", re.DOTALL)
SCP_LIKE = re.compile(r"(?:[^@/:]*@)?([^@/:]+):(.*)", re.DOTALL)
SCHEMED_URL = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*://)(?:[^/?#]*@)?([^?#]*)")
PORT = re.compile(r":[0-9]*\Z")


def without_secrets(url: str) -> str:
    """A URL with a scheme without its user and password part, its query and its fragment, where a token can sit,
    which a review would keep for good; the short form user@host:path whole."""
    found = SCHEMED_URL.match(url)
    return found[1] + found[2] if found else url


def local_path(url: str) -> Path | None:
    """The path of this machine that git reads the URL as, or None for an address of another host: a path, absolute
    or from the folder CoDuck runs in, or a file address; a URL with no scheme is a host's when it has a colon before
    any slash, git's short form for ssh."""
    if url.lower().startswith("file://"):
        parts = urlsplit(url)
        return Path(unquote(parts.path)) if parts.netloc in ("", "localhost") and parts.path else None
    if SCHEME.match(url):
        return None
    colon = url.find(":")
    return Path(url) if colon < 0 or "/" in url[:colon] else None


def repository_of(path: Path) -> Path:
    """A local path as the one repository it names, resolved, without a closing /.git or .git, so that two spellings
    of one repository compare equal."""
    found = path.resolve()
    if found.name == ".git":
        found = found.parent
    return found.with_name(found.name.removesuffix(".git")) if found.name.endswith(".git") else found


def origin_key(url: str) -> tuple[str, str] | None:
    """Rules 112 and 118, format.md section 9: what an origin or a remote is compared by, so that two name one
    repository when their keys are equal, as a review's product is found from its clone's remotes and as a remote of
    the state repository that is a product's origin is refused. An address of a host, a URL with a scheme as
    https://host/path or git's short form for ssh, [user@]host:path, is its host and its path without regard to case,
    as the hosts take them, without the scheme, a user name and password, a port, the query and the fragment of a URL
    with a scheme, the slashes at either end of the path and a closing .git, so that an https origin and an ssh remote
    of one repository are the same, and an address and the one without_secrets keeps of it too. A path of this
    machine, or a file address, is the repository it names, resolved, with no host. None for an address without a
    host or a path. A host is compared by the name written, so one that is a name of the ssh configuration fits only
    an origin that names it too: nothing reads that configuration. originKey in the page's products.js compares the
    addresses of hosts the same way, so the two change together."""
    path = local_path(url)
    if path is not None:
        return "", str(repository_of(path))
    schemed = SCHEMED.fullmatch(url)
    found = schemed or SCP_LIKE.fullmatch(url)
    if found is None:
        return None
    named = found[2].partition("#")[0].partition("?")[0] if schemed else found[2]
    host, where = PORT.sub("", found[1]).casefold(), named.strip("/").removesuffix(".git").casefold()
    return (host, where) if host and where else None


def one_repository(url: str, origin: str) -> bool:
    """Rules 112 and 118: whether a URL and an origin name one repository, by their keys, origin_key."""
    key = origin_key(url)
    return key is not None and key == origin_key(origin)


def products_for(cat: Catalog, remotes: Sequence[tuple[str, str]]) -> list[tuple[str, str, str]]:
    """Rule 118: each usable product whose origin names the repository of a remote of a clone, given as its name and
    URL, by one_repository, with that remote and its URL without credentials, as a review's record keeps it, for every
    remote it fits: the products in the order of names, each with the remotes in the order given."""
    found = []
    for product in by_name(cat.things["product"]):
        origin = product.value("origin")
        found += [(product.name, remote, without_secrets(url)) for remote, url in remotes if origin is not None and one_repository(url, origin)]
    return found


def offered(cat: Catalog, name: str | None) -> list[str]:
    product = None if name is None else cat.things["product"].get(name)
    return product.items("labels") if product is not None else []


def fields_of(thing: Thing) -> list[dict]:
    """Every field of a usable thing as written, its items as read, those it gives no meaning among them."""
    if not thing.usable:
        return []
    return [{"key": f.key, "line": f.line, "value": f.value} if f.items is None else {"key": f.key, "line": f.line, "items": [item for _, item in entries(f)]} for f in thing.header.fields]


def board_row(cat: Catalog, name: str, loop: bool = False, repeat: bool = False) -> dict:
    thing = cat.things["issue"].get(name)
    if thing is None:
        return {"name": name, "title": None, "state": None, "open": False, "blocked": False, "labels": [], "product": None, "missing": True, "unreadable": False, "loop": False, "repeat": False, "children": []}
    state = thing.value("state")
    return {
        "name": name,
        "title": thing.title,
        "state": state,
        "open": state in OPEN,
        "blocked": blocked(cat, name),
        "labels": thing.items("labels"),
        "product": product_ref(cat, thing.value("product")),
        "missing": False,
        "unreadable": not thing.usable,
        "loop": loop,
        "repeat": repeat,
        "children": [],
    }


def board(cat: Catalog, names: Sequence[str], ancestors: Sequence[str] = ()) -> list[dict]:
    """Rule 94: the board of a list of issues, in pre-order through the list and the children of each usable issue.
    An issue met again on the path to it, the ancestors included, is a loop; one met before elsewhere is a repeat;
    a name that leads nowhere is missing. None of those, and no issue that cannot be read, shows children."""
    seen: set[str] = set()
    top: list[dict] = []
    work = [(name, top, tuple(ancestors)) for name in reversed(unique(names))]
    while work:
        name, into, path = work.pop()
        thing = cat.things["issue"].get(name)
        loop = thing is not None and name in path
        row = board_row(cat, name, loop, thing is not None and not loop and name in seen)
        into.append(row)
        if thing is None:
            continue
        seen.add(name)
        if thing.usable and not row["loop"] and not row["repeat"]:
            work += [(child, row["children"], (*path, name)) for child in reversed(thing.items("children"))]
    return top


def tally(cat: Catalog, rows: list[dict]) -> tuple[dict[str, int], list[str]]:
    """The counts of the distinct names of a board, by state, unreadable and missing, and its distinct issues."""
    counts = dict.fromkeys([*ISSUE_STATES, "unreadable", "missing"], 0)
    met: dict[str, None] = {}
    stack = list(rows)
    while stack:
        row = stack.pop()
        stack += row["children"]
        if row["name"] in met:
            continue
        met[row["name"]] = None
        counts["missing" if row["missing"] else "unreadable" if row["unreadable"] else row["state"]] += 1
    return counts, [name for name in met if name in cat.things["issue"]]


def issue_row(cat: Catalog, name: str, said: Said = UNSAID) -> dict:
    """An issue as the listing gives it, with its projects, rule 178, and its latest activity, rule 200, read from the
    stamps of the comments refs given, none by default."""
    thing = found_thing(cat, "issue", name)
    state = thing.value("state")
    active = issue_activity(cat, thing, said)
    return {
        "name": name,
        "path": thing.path,
        "title": thing.title,
        "product": product_ref(cat, thing.value("product")),
        "state": state,
        "open": state in OPEN,
        "blocked": blocked(cat, name),
        "blockers": opened(cat, thing.items("blocked-by")),
        "labels": thing.items("labels"),
        "childCount": len(thing.items("children")),
        "openChildren": opened(cat, thing.items("children")),
        "partOf": part_of(cat, name),
        "projects": list(cat.boards_of.get(name, [])),
        "created": stamp(cat, thing.path, 0),
        "changed": stamp(cat, thing.path, 1),
        "activity": None if active is None else shown(active),
        "unreadable": not thing.usable,
        "problems": len(thing.problems),
    }


def entry_of(cat: Catalog, kind: str, name: str) -> dict:
    thing = cat.things[kind][name]
    return {"name": name, "title": thing.title, "state": thing.value("state")}


def issue_view(cat: Catalog, name: str, said: Said = UNSAID) -> dict:
    """An issue as show gives it. Rule 588: its twin, its milestone and its assignees are fields of their own where
    it holds them and are left out where it holds none, so that the view of an issue without them is what it was
    before 1.8.0, which an upgrade keeps, rule 578."""
    thing = found_thing(cat, "issue", name)
    issues = cat.things["issue"]
    blockers = []
    for item in thing.items("blocked-by"):
        blocker = issues.get(item)
        state = None if blocker is None else blocker.value("state")
        blockers.append({"name": item, "title": None if blocker is None else blocker.title, "state": state, "open": state in OPEN, "missing": blocker is None, "unreadable": blocker is not None and not blocker.usable})
    holders = part_of(cat, name)
    held = {"twin": thing.value("twin"), "milestone": thing.value("milestone"), "assignees": thing.items("assignees")}
    view = issue_row(cat, name, said) | {
        "partOf": {"projects": [entry_of(cat, "project", n) for n in holders["projects"]], "issues": [entry_of(cat, "issue", n) for n in holders["issues"]]},
        "problems": [problem.as_dict() for problem in thing.problems],
        "fields": fields_of(thing),
        "text": thing.text,
        "raw": thing.raw,
        "board": board(cat, thing.items("children"), (name,)) if thing.usable else None,
        "blockedBy": blockers,
        "blocks": list(cat.blocking.get(name, [])),
        "pullRequests": thing.items("pull-requests"),
        "reviews": [review_row(cat, item) for item in thing.items("reviews")],
        "offered": offered(cat, thing.value("product")),
    }
    return view | {key: value for key, value in held.items() if value}


def project_parts(cat: Catalog, name: str, said: Said = UNSAID) -> tuple[Thing, dict, list[dict] | None]:
    """A project's row, its file and its board. Its active is the newest last change of its file and of the issues on
    its board; its activity, rules 200 and 271, is the newest of those and of the newest comments and attaches of the
    project and of those issues, read from the stamps given."""
    thing = found_thing(cat, "project", name)
    rows = board(cat, thing.items("issues")) if thing.usable else None
    counts, met = tally(cat, rows or [])
    on_board = [cat.things["issue"][n] for n in met]
    changed = newest(changed_of(cat, held) for held in [thing, *on_board])
    active = newest([changed, said.get(f"projects/{name}"), *(said.get(f"issues/{held.name}") for held in on_board)])
    row = {
        "name": name,
        "path": thing.path,
        "title": thing.title,
        "product": product_ref(cat, thing.value("product")),
        "state": thing.value("state"),
        "labels": thing.items("labels"),
        "counts": counts,
        "blocked": sum(cat.things["issue"][n].value("state") in OPEN and blocked(cat, n) for n in met),
        "issueCount": len(thing.items("issues")),
        "created": stamp(cat, thing.path, 0),
        "changed": stamp(cat, thing.path, 1),
        "active": None if changed is None else shown(changed),
        "activity": None if active is None else shown(active),
        "unreadable": not thing.usable,
        "problems": len(thing.problems),
    }
    return thing, row, rows


def project_row(cat: Catalog, name: str, said: Said = UNSAID) -> dict:
    return project_parts(cat, name, said)[1]


def reviews_through(cat: Catalog, thing: Thing, rows: list[dict] | None) -> list[dict]:
    """The reviews the issues on a project's board name, children among them, each with those issues, both in the
    order of the board and each once; without the reviews the project names itself."""
    own = set(thing.items("reviews"))
    found: dict[str, list[str]] = {}
    met: set[str] = set()
    work = list(reversed(rows or []))
    while work:
        row = work.pop()
        work += reversed(row["children"])
        if row["missing"] or row["name"] in met:
            continue
        met.add(row["name"])
        for review_name in cat.things["issue"][row["name"]].items("reviews"):
            if review_name not in own:
                found.setdefault(review_name, []).append(row["name"])
    return [{"name": name, "issues": named} for name, named in found.items()]


def project_view(cat: Catalog, name: str, said: Said = UNSAID) -> dict:
    thing, row, rows = project_parts(cat, name, said)
    return row | {
        "fields": fields_of(thing),
        "text": thing.text,
        "raw": thing.raw,
        "board": rows,
        "reviews": [review_row(cat, item) for item in thing.items("reviews")],
        "reviewsThrough": [review_row(cat, entry["name"]) | entry for entry in reviews_through(cat, thing, rows)],
        "problems": [problem.as_dict() for problem in thing.problems],
        "offered": offered(cat, thing.value("product")),
    }


def product_parts(cat: Catalog, name: str) -> tuple[Thing, dict, list[Thing], list[Thing]]:
    thing = found_thing(cat, "product", name)
    issues = [issue for issue in cat.things["issue"].values() if issue.usable and issue.value("product") == name]
    projects = [project for project in cat.things["project"].values() if project.usable and project.value("product") == name]
    open_issues = sum(issue.value("state") in OPEN for issue in issues)
    open_projects = sum(project.value("state") == "open" for project in projects)
    row = {
        "name": name,
        "path": thing.path,
        "title": thing.title,
        "origin": thing.value("origin"),
        "labels": thing.items("labels"),
        "issues": {"open": open_issues, "closed": len(issues) - open_issues},
        "projects": {"open": open_projects, "closed": len(projects) - open_projects},
        "created": stamp(cat, thing.path, 0),
        "changed": stamp(cat, thing.path, 1),
        "unreadable": not thing.usable,
        "problems": len(thing.problems),
    }
    return thing, row, issues, projects


def product_row(cat: Catalog, name: str, said: Said = UNSAID) -> dict:
    """A product's row, which carries no activity: rule 200 gives one to issues and projects alone."""
    return product_parts(cat, name)[1]


def product_view(cat: Catalog, name: str, said: Said = UNSAID) -> dict:
    """The product's row and file, and the labels its usable issues and projects carry: those it offers in the order
    it offers them, then the others by name. It carries no activity, as its row carries none."""
    thing, row, issues, projects = product_parts(cat, name)
    used: dict[str, list[int]] = {}
    for at, holders in enumerate((issues, projects)):
        for holder in holders:
            for label in holder.items("labels"):
                used.setdefault(label, [0, 0])[at] += 1
    labels = thing.items("labels")
    shown = [label for label in labels if label in used] + sorted(label for label in used if label not in labels)
    return row | {
        "fields": fields_of(thing),
        "text": thing.text,
        "raw": thing.raw,
        "labelsInUse": [{"label": label, "issues": used[label][0], "projects": used[label][1], "offered": label in labels} for label in shown],
        "problems": [problem.as_dict() for problem in thing.problems],
    }


ROWS: dict[str, Callable[[Catalog, str, Said], dict]] = {"issue": issue_row, "project": project_row, "product": product_row}
VIEWS: dict[str, Callable[[Catalog, str, Said], dict]] = {"issue": issue_view, "project": project_view, "product": product_view}
GROUPS = {"issue": ISSUE_STATES, "project": PROJECT_STATES}


def said_of(kinds: Iterable[str], cat: Catalog) -> dict[str, store.Stamp]:
    """Rules 200 and 271: by FOLDER/NAME, the newest of the stamp of a thing's comments ref and of the newest commit
    along the catalog's commit that attached a file to it, read once for a request whose rows or view are of the
    kinds, and none where none of them has an activity."""
    if not set(kinds) & set(GROUPS):
        return {}
    return newest_by_thing(commented(store.repository()), cat.attached)


def newest_by_thing(*stamps: Mapping[str, store.Stamp]) -> dict[str, store.Stamp]:
    """By the key of each thing, the newest of the stamps given for it."""
    found: dict[str, store.Stamp] = {}
    for given in stamps:
        for key, stamp in given.items():
            held = found.get(key)
            found[key] = stamp if held is None or stamp.at > held.at else held
    return found


def listing(kind: str, cat: Catalog | None = None) -> dict:
    """Rule 95: the rows of every thing of a kind, for an issue and a project by the order of their states with
    those that cannot be read last, each state newest created first; then by name."""
    if cat is None:
        cat = catalog(store.read())
    said = said_of([kind], cat)
    rows = [ROWS[kind](cat, name, said) for name in sorted(cat.things[kind], key=order)]
    if kind in GROUPS:
        groups = GROUPS[kind]
        rows.sort(key=lambda row: (row["created"] or {}).get("at", ""), reverse=True)
        rows.sort(key=lambda row: len(groups) if row["state"] is None else groups.index(row["state"]))
    return {"version": cat.main_version, FOLDERS[kind]: rows}


def one(kind: str, name: str, cat: Catalog | None = None) -> dict:
    """Rule 95: the view of one thing, named in full."""
    if cat is None:
        cat = catalog(store.read())
    return {"version": cat.main_version, kind: VIEWS[kind](cat, name, said_of([kind], cat))}


def problems_view(cat: Catalog | None = None) -> dict:
    """Rule 93: every problem, in the order the command shows them."""
    if cat is None:
        cat = catalog(store.read(), stamps=False)
    return {"version": cat.main_version, "problems": [problem.as_dict() for problem in [*cat.problems, *log_problems()]]}


def log_problems() -> list[Problem]:
    """Rules 383 and 384: what the log of actions holds that a person mends by hand: a log that cannot be read, and
    each ref it never builds again, with the thing it holds."""
    found = []
    for path, words in actions.problems():
        thing = actions.thing_of(path)
        found.append(Problem(path, None, words, "repository", None if thing is None else thing["kind"], None if thing is None else thing["name"], ref=path if path.startswith("refs/") else None))
    return found


@dataclass
class Memo:
    """The catalog with stamps of the commit of main and of the review refs read last, kept by where the state
    repository is, that commit and the digest of those refs: a cache of what commits hold, which no write makes stale,
    since a write makes another commit."""

    lock: threading.Lock = field(default_factory=threading.Lock)
    key: tuple[Path, str | None, str | None] | None = None
    held: Catalog | None = None


MEMO = Memo()


def current() -> Catalog:
    """The catalog of what main and the review refs hold now, with stamps, made once for each commit main points at
    and each state of the review refs: from the one held before as followed makes it, rule 428, or else read anew;
    under a lock so that readers at once make it once; refused as a read is."""
    with MEMO.lock:
        version = store.version()
        where = store.repository()
        tips = {} if where is None else store.reviews_of(where)
        key = (store.path(), version, None if where is None else reviews_digest(tips))
        if MEMO.held is None or MEMO.key != key:
            kept = MEMO.held if MEMO.key is not None and MEMO.key[0] == key[0] else None
            found = None if kept is None or where is None or version is None else followed(kept, where, version, tips)
            MEMO.held = catalog(store.read()) if found is None else found
            MEMO.key = (key[0], MEMO.held.version, reviews_digest(MEMO.held.tips))
        return MEMO.held


# At most this many things of each kind a search answers, this many open issues outside the inbox the feed holds, and
# this many loops the loops answer.
SEARCHED = {"issue": 6, "project": 4, "product": 3}
LATEST = 10
LOOPS = 100
LOOPED = ("children", "blocked-by")
COMMENTS = "refs/coduck/comments/"


def created_at(cat: Catalog, thing: Thing) -> str:
    found = cat.stamps.get(thing.path)
    return "" if found is None else found[0].at


def by_name(things: dict[str, Thing]) -> list[Thing]:
    return [things[name] for name in sorted(things, key=order)]


def search(cat: Catalog, query: str) -> dict:
    """The usable products, projects and issues whose name and title, casefolded and joined by a space, hold every
    casefolded word of the query, as the rows of their listings: issues and projects open first, then newest created
    first, then by name, and products by name; at most SEARCHED of each kind."""
    words = query.casefold().split()
    found: dict = {"version": cat.main_version}
    said = said_of(KINDS, cat)
    for kind in KINDS:
        things = [thing for thing in by_name(cat.things[kind]) if thing.usable and all(word in f"{thing.name} {thing.title}".casefold() for word in words)]
        if kind in STATES:
            things.sort(key=lambda thing: created_at(cat, thing), reverse=True)
            things.sort(key=lambda thing: thing.value("state") not in (OPEN if thing.kind == "issue" else ("open",)))
        found[FOLDERS[kind]] = [ROWS[kind](cat, thing.name, said) for thing in things[: SEARCHED[kind]]]
    return found


def feed(cat: Catalog, pinned: Sequence[str], pins_problem: str | None = None) -> dict:
    """What the feed shows besides the reviews: how many issues the inbox holds and how many problems there are, how
    many issues are open outside the inbox and the LATEST of them, rule 169, by their latest activity, newest first
    and those with none last, then by name, each pinned name with the row of its project, or None where it names no
    project, and why the pins could not be read, None when they could. An issue that cannot be read has no state, so
    it is not open."""
    said = said_of(GROUPS, cat)
    inbox = [thing for thing in by_name(cat.things["issue"]) if thing.value("state") == "inbox"]
    outside = [thing for thing in by_name(cat.things["issue"]) if thing.value("state") in OPEN and thing.value("state") != "inbox"]
    latest = sorted(outside, key=lambda thing: at_of(issue_activity(cat, thing, said)), reverse=True)[:LATEST]
    return {
        "version": cat.main_version,
        "inbox": len(inbox),
        "problems": len(cat.problems),
        "open": len(outside),
        "latest": [issue_row(cat, thing.name, said) for thing in latest],
        "pins": [{"name": name, "project": project_row(cat, name, said) if name in cat.things["project"] else None} for name in pinned],
        "pinsProblem": pins_problem,
    }


def watch() -> dict:
    """What a page polls: the commit main points at, sixteen hex digits that change with the comments refs and with
    the review refs, and the version of the pins ref, rule 418, each None while there is none, from one listing of
    refs."""
    where = store.repository()
    heads = {} if where is None else git.refs(where, store.MAIN, COMMENTS, *store.REVIEW_PREFIXES, pins.REF)
    reviews = store.named_reviews(heads)
    main = heads.get(store.MAIN)
    return {"version": None if main is None or where is None else store.version_at(where, main), "comments": comments_digest(heads), "reviews": reviews_digest(reviews), "pins": pins.digest(where, heads.get(pins.REF))}


def digest_of(heads: Mapping[str, str]) -> str | None:
    """Sixteen hex digits that change with the refs given with their commits, None for none."""
    listed = "".join(sorted(f"{name} {sha}\n" for name, sha in heads.items()))
    return hashlib.sha256(listed.encode(errors="surrogateescape")).hexdigest()[:16] if listed else None


def comments_digest(heads: dict[str, str]) -> str | None:
    """The digest of the comments refs among the refs given with their commits, None while there is none, as the
    watch and the summary of comments both answer it."""
    return digest_of({name: sha for name, sha in heads.items() if name.startswith(COMMENTS)})


def reviews_digest(tips: Mapping[str, str]) -> str | None:
    """The digest of the review refs, given by the rest of their names with their tips, None while there is none, as
    the watch answers it and the memo of the catalog is keyed by it."""
    return digest_of({store.REVIEWS + name: sha for name, sha in tips.items()})


def loops(cat: Catalog) -> dict:
    """The first LOOPS loops of children and then of blocked-by among the usable issues, each once: the names from its
    least name by order, along the field, to the one that names the first again, the loops by their least names; and
    whether there are more. A store made dense by hand holds more loops than any reader could take in, so the walk
    stops at the cap. An issue that cannot be read closes no loop, since none of its fields is used."""
    usable = {name: thing for name, thing in cat.things["issue"].items() if thing.usable}
    rank = {name: at for at, name in enumerate(sorted(usable, key=order))}
    found: list[dict] = []
    for key in LOOPED:
        graph = {name: [item for item in thing.items(key) if item in usable] for name, thing in usable.items()}
        found += [{"field": key, "names": names} for names in cycles(graph, rank, LOOPS + 1 - len(found))]
        if len(found) > LOOPS:
            break
    return {"loops": found[:LOOPS], "more": len(found) > LOOPS}


def cycles(graph: dict[str, list[str]], rank: dict[str, int], limit: int) -> list[list[str]]:
    """The first limit elementary cycles of the graph, each once, from its node of least rank, those of a lesser first
    node first, by Johnson's algorithm: in each strongly connected part, the cycles through its least node, then the
    same in the parts of what is left without it, so that neither a long chain nor a long cycle is walked again from
    each of its nodes."""
    found: list[list[str]] = []
    work = [(rank[least], least, part) for part in parts(set(graph), graph) for least in [min(part, key=rank.__getitem__)]]
    heapq.heapify(work)
    while work and len(found) < limit:
        _, start, part = heapq.heappop(work)
        found += circuits(start, part, graph, limit - len(found))
        for rest in parts(part - {start}, graph):
            least = min(rest, key=rank.__getitem__)
            heapq.heappush(work, (rank[least], least, rest))
    return found


def circuits(start: str, part: set[str], graph: dict[str, list[str]], limit: int) -> list[list[str]]:
    """The first limit elementary cycles through start within the part, walked without recursion. A node that closed
    no cycle stays blocked until a cycle through a node it leads to closes, so that no path is walked twice for
    nothing."""
    found = []
    blocked = {start}
    waiting: dict[str, set[str]] = {}
    path = [start]
    ahead = [iter(graph[start])]
    closed = [False]
    while ahead:
        for node in ahead[-1]:
            if node == start:
                found.append(list(path))
                if len(found) == limit:
                    return found
                closed[-1] = True
            elif node in part and node not in blocked:
                blocked.add(node)
                path.append(node)
                ahead.append(iter(graph[node]))
                closed.append(False)
                break
        else:
            node = path.pop()
            ahead.pop()
            if closed.pop():
                release(node, blocked, waiting)
                if closed:
                    closed[-1] = True
            else:
                for after in graph[node]:
                    if after in part:
                        waiting.setdefault(after, set()).add(node)
    return found


def release(node: str, blocked: set[str], waiting: dict[str, set[str]]) -> None:
    work = [node]
    while work:
        here = work.pop()
        if here in blocked:
            blocked.discard(here)
            work += waiting.pop(here, ())


def parts(nodes: set[str], graph: dict[str, list[str]]) -> list[set[str]]:
    """The strongly connected parts of the graph within the nodes that hold a cycle, more than one node or one that
    names itself, by Tarjan's algorithm without recursion."""
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on: set[str] = set()
    found = []
    for root in nodes:
        if root in index:
            continue
        index[root] = low[root] = len(index)
        stack.append(root)
        on.add(root)
        work = [(root, iter(graph[root]))]
        while work:
            node, ahead = work[-1]
            for after in ahead:
                if after not in nodes:
                    continue
                if after not in index:
                    index[after] = low[after] = len(index)
                    stack.append(after)
                    on.add(after)
                    work.append((after, iter(graph[after])))
                    break
                if after in on:
                    low[node] = min(low[node], index[after])
            else:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[node])
                if low[node] == index[node]:
                    part = {node}
                    while (top := stack.pop()) != node:
                        part.add(top)
                    on.difference_update(part)
                    if len(part) > 1 or node in graph[node]:
                        found.append(part)
    return found


def changeable(cat: Catalog, kind: str, name: str) -> Thing:
    """Rule 92: a thing a change may write: one that exists and whose fields are used."""
    thing = found_thing(cat, kind, name)
    if not thing.usable:
        raise common.Refused(f"{kind} {name} cannot be changed while its header cannot be read: {thing.problems[0].shown()}")
    return thing


def writable(cat: Catalog, kind: str) -> None:
    if kind in cat.unwritable:
        raise common.Refused(cat.unwritable[kind])


def written(thing: Thing, raw: str) -> dict[str, bytes]:
    return {thing.path: raw.encode()}


def rewritten(thing: Thing, field: str, items: Sequence[str]) -> dict[str, bytes]:
    """Rule 92: the file of a thing with one of its lists written as the items. Refused, in words that name the file
    and the item, when the list keeps an item that a header cannot hold as CoDuck writes it, as one that a hand wrote
    ending in a carriage return: taking that item out is the one change of such a list that goes."""
    for line, item in entries(thing.field(field)):
        if item in items and not tasks.writable(item):
            raise common.Refused(f"{thing.kind} {thing.name} holds {item!r} in {field}, on line {line} of {thing.path}, and CoDuck cannot write such an item into a header; the list changes only by taking that item out")
    return written(thing, tasks.with_field(thing.raw or "", field, list(items)))


def visible(value: str) -> str:
    """Rule 92: a value as the subject of a commit shows it, as it is, or as Python writes it when it holds a control
    character, which a subject of one line cannot hold; a name a file holds as written can."""
    return repr(value) if common.CONTROL.search(value) else value


def made_title(title: object, text: str, source: str, headed: bool = False) -> tuple[str | None, str]:
    """The title a new file is given and the one its name is made from: the title given, or with none the heading
    the text opens with. Refused when the text opens with a heading besides a title given, unless it is headed: then
    the text stands below the heading of the title, which comes first in the file and stays its title."""
    if title is None:
        return None, title_from(text, source)
    given = title_value(title)
    if opens_with_heading(text) and not headed:
        raise Unfit(f"{source} opens with a heading of level one, and a title is given as well", "two titles", source)
    return given, given


def fresh_name(cat: Catalog, kind: str, words: str, name: str | None) -> str:
    """Rules 91, 391, 402 and 404: the name of a new thing of the kind, the next id of this instance's letter and the
    words of its title, made once, under the write lock, into the entry; or the name an entry made, which a replay
    takes while no thing of the kind holds its id, and holds back otherwise."""
    if name is None:
        return name_for(next_id(cat.taken[kind], instance_letter()), words)
    if id_of(name) in {id_of(held) for held in cat.taken[kind]}:
        raise common.Refused(f"{kind} {name} exists: it was made on another instance")
    return name


def instance_letter() -> str:
    """Rules 402 and 403: the letter of the ids this instance makes, read from its state repository's folder at each
    create, empty for digits; refused while a join has not taken it, since an id made then could meet another
    instance's."""
    found = common.letter_of(common.repository_dir())
    if found.letter is None:
        url = git.own_config(store.path(), "remote.origin.url")
        raise common.Refused(f"this instance has not taken its letter yet; run coduck state join {common.current()} {'URL' if url is None else without_secrets(url)} again")
    return found.letter


def create_product(by: common.Writer, title: str | None, text: str, origin: str | None = None, labels: Iterable[str] = (), source: str = DEFAULT_SOURCE) -> dict:
    """Rules 91 and 92: the change of create_product_change in a commit of its own, by the writer. Answers its name."""
    return store.write(by, create_product_change(title, text, origin, labels, source))


def create_product_change(title: str | None, text: str, origin: str | None = None, labels: Iterable[str] = (), source: str = DEFAULT_SOURCE, name: str | None = None) -> store.Change:
    """Rules 91, 92 and 391: the change that makes a new product, with the origin and the labels it offers in a
    header only when it has either, named as fresh_name names it. Its result is its name."""
    text = text_value(text, source)
    given, named = made_title(title, text, source)
    labels = unique(map(label_value, labels))
    fields = [("origin", None if origin is None else origin_value(origin)), ("labels", labels)]

    def change(snapshot: store.Snapshot) -> store.Made:
        cat = change_catalog(snapshot)
        writable(cat, "product")
        made = fresh_name(cat, "product", named, name)
        data = {"maker": "create_product", "args": {"title": title, "text": text, "origin": origin, "labels": labels, "source": source, "name": made}}
        return store.Made(f"create product {made}", {f"products/{made}.md": new_file(fields, given, text)}, {"name": made}, data=data)

    return change


def create_project(by: common.Writer, product: str, title: str | None, text: str, labels: Iterable[str] = (), source: str = DEFAULT_SOURCE) -> dict:
    """Rules 91 and 92: the change of create_project_change in a commit of its own, by the writer. Answers its name."""
    return store.write(by, create_project_change(product, title, text, labels, source))


def create_project_change(product: str, title: str | None, text: str, labels: Iterable[str] = (), source: str = DEFAULT_SOURCE, name: str | None = None) -> store.Change:
    """Rules 91, 92 and 391: the change that makes a new project, open, about a product that exists, named as
    fresh_name names it. Its result is its name."""
    text = text_value(text, source)
    given, named = made_title(title, text, source)
    product = name_value(product)
    labels = unique(map(label_value, labels))
    fields = [("product", product), ("state", "open"), ("labels", labels)]

    def change(snapshot: store.Snapshot) -> store.Made:
        cat = change_catalog(snapshot)
        writable(cat, "project")
        found_thing(cat, "product", product)
        made = fresh_name(cat, "project", named, name)
        data = {"maker": "create_project", "args": {"product": product, "title": title, "text": text, "labels": labels, "source": source, "name": made}}
        return store.Made(f"create project {made}", {f"projects/{made}.md": new_file(fields, given, text)}, {"name": made}, data=data)

    return change


def create_issue(
    by: common.Writer,
    title: str | None,
    text: str,
    product: str | None = None,
    state: str | None = None,
    labels: Iterable[str] = (),
    projects: Iterable[str] = (),
    parents: Iterable[str] = (),
    source: str = DEFAULT_SOURCE,
    fields: Mapping[str, object] | None = None,
    headed: bool = False,
) -> dict:
    """Rules 91 and 92: the change of create_issue_change in a commit of its own, by the writer. Answers its name and
    state."""
    return store.write(by, create_issue_change(title, text, product, state, labels, projects, parents, source, fields=fields, headed=headed))


# Rule 711: the fields a new issue may be given beside its product, its state and its labels, in the order its header
# holds them.
NEW_ISSUE_FIELDS = ("assignees", "milestone", "twin")


def new_issue_fields(fields: Mapping[str, object] | None) -> dict[str, str | list[str]]:
    """Rule 711: the fields a new issue is given beside its product, its state and its labels: its assignees, each
    once, its milestone and its twin, each checked as a change of it checks it, in the order of NEW_ISSUE_FIELDS. One
    that is None, and assignees that are none, are left out."""
    given = dict(fields or {})
    unknown = [key for key in given if key not in NEW_ISSUE_FIELDS]
    assignees = given.get("assignees") or []
    if unknown or not isinstance(assignees, (list, tuple)):
        raise common.Malformed(f"a new issue may be given its {joined(NEW_ISSUE_FIELDS)}, the assignees as a list: {given!r}")
    checked: dict[str, str | list[str] | None] = {
        "assignees": unique(map(assignee_value, assignees)) or None,
        "milestone": None if given.get("milestone") is None else milestone_value(given["milestone"]),
        "twin": None if given.get("twin") is None else twin_value(given["twin"]),
    }
    return {key: value for key, value in checked.items() if value is not None}


def create_issue_change(
    title: str | None,
    text: str,
    product: str | None = None,
    state: str | None = None,
    labels: Iterable[str] = (),
    projects: Iterable[str] = (),
    parents: Iterable[str] = (),
    source: str = DEFAULT_SOURCE,
    name: str | None = None,
    fields: Mapping[str, object] | None = None,
    headed: bool = False,
) -> store.Change:
    """Rules 91, 92, 391 and 711: the change that makes a new issue, in the state given, else proposed when it is made
    in a project or as a part of an issue and in the inbox when not; of the product given, else of the first project
    or parent whose product exists; named as fresh_name names it. The new name goes at the end of the issues of each
    project and the children of each parent, in the same commit. The fields given, as new_issue_fields takes them,
    stand in its header after its labels. A headed text, which only the GitHub sync gives, may open with a heading of
    level one below the title given (made_title). Its data holds the fields only where there are any and headed only
    where it is set, so that the data of an issue made without them is what it was before they came. Its result is
    its name and state."""
    text = text_value(text, source)
    given, named = made_title(title, text, source, headed)
    extra = new_issue_fields(fields)
    labels = unique(map(label_value, labels))
    projects = unique(map(name_value, projects))
    parents = unique(map(name_value, parents))
    product = None if product is None else name_value(product)
    made_state = state_value("issue", state) if state is not None else "proposed" if projects or parents else "inbox"

    def change(snapshot: store.Snapshot) -> store.Made:
        cat = change_catalog(snapshot)
        writable(cat, "issue")
        holders = [changeable(cat, "project", held) for held in projects] + [changeable(cat, "issue", held) for held in parents]
        if product is not None:
            chosen = found_thing(cat, "product", product).name
        else:
            chosen = next((value for holder in holders if (value := holder.value("product")) in cat.things["product"]), None)
            if chosen is None:
                raise Unfit("a new issue needs a product, and no project or issue it is made a part of has one", "no product", source)
        made = fresh_name(cat, "issue", named, name)
        files = {f"issues/{made}.md": new_file([("product", chosen), ("state", made_state), ("labels", labels), *extra.items()], given, text)}
        for holder in holders:
            key = "issues" if holder.kind == "project" else "children"
            if made not in holder.items(key):
                files |= rewritten(holder, key, [*holder.items(key), made])
        subject = f"create issue {made}" + "".join(f" in project {p}" for p in projects) + "".join(f" as a part of issue {p}" for p in parents)
        args: dict[str, object] = {"title": title, "text": text, "product": product, "state": state, "labels": labels, "projects": projects, "parents": parents, "source": source, "name": made}
        args |= ({"fields": extra} if extra else {}) | ({"headed": True} if headed else {})
        return store.Made(subject, files, {"name": made, "state": made_state}, data={"maker": "create_issue", "args": args})

    return change


class Stale(store.Conflicted):
    """A change of a value, a text or a list made over one the thing no longer holds, in words, with the value it
    holds, and for a text merged by lines whose merge conflicts, the merged text with git's markers, rule 371."""

    def __init__(self, words: str, value: str | list[str], conflict: str | None = None) -> None:
        super().__init__(words, conflict)
        self.value = value


# A title and a text are changed in an editor opened over them; every other value and a list over what was read.
SINCE = {"title": "it was opened", "text": "it was opened", "state": "it was read"}


def stale(thing: Thing, field: str, held_now: str | list[str], conflict: str | None = None) -> Stale:
    since = f"other {field} since they were read" if isinstance(held_now, list) else f"another {field} since {SINCE.get(field, 'it was read')}"
    return Stale(f"{thing.kind} {thing.name} has {since}", held_now, conflict)


def still(thing: Thing, field: str, held_now: str | list[str], over: str | list[str] | None) -> None:
    """Refuses a change made over another value or text than the one the thing holds, or over another list, its
    items in their order, as the views show it; a change that names none is made over whatever it holds."""
    if over is not None and over != held_now:
        raise stale(thing, field, held_now)


def set_value(by: common.Writer, kind: str, name: str, field: str, value: str | None, over: str | None = None) -> dict:
    """Rule 92: the change of set_value_change in a commit of its own, by the writer. Answers the value."""
    return store.write(by, set_value_change(kind, name, field, value, over))


def set_value_change(kind: str, name: str, field: str, value: str | None, over: str | None = None) -> store.Change:
    """Rules 92, 391 and 586: the change that sets one value of a thing: its title, state, product or origin, or the
    twin or the milestone of an issue, None taking the origin, the twin or the milestone away, refused before it is
    made when the value is none it takes. A value the thing holds already writes nothing. A value may be set over the
    one it was read with, and is refused when the thing holds another by then, compared in the same write; made over
    none, its data names the value it read as what it was made over, so that its replay compares that. Its result is
    the value."""
    if field not in SET[kind]:
        raise common.Malformed(f"the values of {ARTICLE[kind]} are {joined([f'its {key}' for key in SET[kind]])}, and {field} is none of them")
    if value is None and field not in EMPTIED[kind]:
        emptied = joined([f"the {key} of {ARTICLE[of]}" for of, keys in EMPTIED.items() for key in keys])
        raise common.Malformed(f"the {field} of {ARTICLE[kind]} takes a value; only {emptied} can be taken away")
    checks: dict[str, Callable[[object], str]] = {
        "title": title_value,
        "state": lambda v: state_value(kind, v),
        "product": name_value,
        "origin": origin_value,
        "twin": twin_value,
        "milestone": milestone_value,
    }
    new = None if value is None else checks[field](value)
    if field == "title":
        subject = f"set title of {kind} {name}"
    else:
        subject = f"remove {field} of {kind} {name}" if new is None else f"set {field} of {kind} {name} to {new}"

    def change(snapshot: store.Snapshot) -> store.Made:
        cat = change_catalog(snapshot)
        thing = changeable(cat, kind, name)
        if field == "product" and new is not None:
            found_thing(cat, "product", new)
        held_now = thing.title if field == "title" else thing.value(field)
        if held_now == new:
            return store.Made(subject, {}, {"value": new})
        read = held_now or ""
        still(thing, field, read, over)
        raw = with_title(thing.raw or "", new) if field == "title" and new is not None else tasks.with_field(thing.raw or "", field, new)
        data = {"maker": "set_value", "args": {"kind": kind, "name": name, "field": field, "value": value, "over": read}}
        return store.Made(subject, written(thing, raw), {"value": new}, {field: read}, data)

    return change


def set_text(by: common.Writer, kind: str, name: str, text: str, source: str = DEFAULT_SOURCE, over: str | None = None) -> dict:
    """Rule 92: the change of set_text_change in a commit of its own, by the writer. Answers the text as it reads
    back."""
    return store.write(by, set_text_change(kind, name, text, source, over))


def set_text_change(kind: str, name: str, text: str, source: str = DEFAULT_SOURCE, over: str | None = None, headed: bool = False) -> store.Change:
    """Rules 92, 371, 391 and 711: the change that replaces everything below a thing's title by the text, which may
    not open with a heading of level one unless it is headed, as only the GitHub sync gives it, and in a file without
    a title line holds none at all, an empty one too, since it would become the title line. The same text writes
    nothing. A text may be set over the text it was read with; where the thing holds another by then, compared in the
    same write, the three are merged by lines, the text it was made over the base, and the merged text is written, or
    the change is refused with git's markers where the merge conflicts. Made over none, its data names the text it
    read as what it was made over, so that its replay merges over that, and it names headed only where it is set. Its
    result is the text as it reads back."""
    text = text_value(text, source)
    if opens_with_heading(text) and not headed:
        raise Unfit(f"{source} opens with a heading of level one, and the text goes below the title", "title in text", source)
    new = text.strip("\n") if text.strip() else ""

    def change(snapshot: store.Snapshot) -> store.Made:
        cat = change_catalog(snapshot)
        thing = changeable(cat, kind, name)
        if thing.text == new:
            return store.Made(f"set text of {kind} {name}", {}, {"value": new})
        held = thing.text or ""
        wanted = text if over is None or over == held else merged_text(thing, over, new, held)
        raw = with_text(thing.raw or "", wanted)
        if title_line(thing.raw or "", thing.header) is None and title_line(raw, tasks.parse_header(raw)) is not None:
            raise Unfit(f"{source} holds a heading of level one, and {kind} {name} has no title, so it would become its title", "title in text", source)
        read = held if over is None else over
        data = {"maker": "set_text", "args": {"kind": kind, "name": name, "text": text, "source": source, "over": read} | ({"headed": True} if headed else {})}
        shown = wanted.strip("\n") if wanted.strip() else ""
        return store.Made(f"set text of {kind} {name}", written(thing, raw), {"value": shown}, {store.TEXT: read}, data)

    return change


def merged_text(thing: Thing, base: str, ours: str, theirs: str) -> str:
    """Rule 371: the text of a change made over base, merged by lines with the text the thing holds now, refused as a
    stale change where the two changed the same lines, with the merged text and git's markers, the sides labelled
    as a describe's are."""
    text, conflicts = git.merge_file(store.path(), lined(base), lined(ours), lined(theirs), (model.WORDS["ours"], model.WORDS["base"], model.WORDS["theirs"]))
    if conflicts:
        raise stale(thing, "text", theirs, text)
    return text


def lined(text: str) -> str:
    """A text as git merges it by lines: each line with its line end, the last one too."""
    return f"{text}\n" if text else ""


def list_field(kind: str, field: str, ordered: bool) -> None:
    if field not in LISTS[kind]:
        raise common.Malformed(f"the lists of {ARTICLE[kind]} are its {joined(LISTS[kind])}, not {field}")
    if ordered and field not in ORDERED:
        raise common.Malformed(f"{field} keeps no order: an item is placed only among children, issues or reviews, whose order a board shows")


def not_among(item: str, field: str, kind: str, name: str) -> common.Refused:
    return common.Refused(f"{item} is not among the {field} of {kind} {name}")


def add_items(by: common.Writer, kind: str, name: str, field: str, items: Iterable[str], before: str | None = None) -> dict:
    """Rule 92: the change of add_items_change in a commit of its own, by the writer. Answers the list before and after."""
    return store.write(by, add_items_change(kind, name, field, items, before))


def listed(thing: Thing, field: str, current: list[str], after: list[str], over: Sequence[str] | None, subject: str, data: dict) -> store.Made:
    """Rules 92 and 391: what a change of a list makes, from the list the thing holds to the one after: nothing to
    write when the two are the same, whatever over says, and otherwise the file with the new list, refused when over
    names another list than the thing holds, compared in the same write. A change of a list made over none, as a
    command's, is made over none in its data too, since adding always lands, rule 370. Its result is the list before
    and the list after."""
    if after == current:
        return store.Made(subject, {}, {"was": current, "items": after})
    named = None if over is None else list(over)
    still(thing, field, current, named)
    made_over = {} if named is None else {field: named}
    return store.Made(subject, rewritten(thing, field, after), {"was": current, "items": after}, made_over, data | {"args": data["args"] | {"over": named}})


def add_items_change(kind: str, name: str, field: str, items: Iterable[str], before: str | None = None, over: Sequence[str] | None = None) -> store.Change:
    """Rules 92, 121 and 586: the change that adds items to a list of a thing, at its end or before an item it holds,
    made over the list over names when it names one. Items it holds already stay where they are, and the subject
    names only those added. A reference must name an issue that exists, or a review here; a label and an assignee
    are text. Its result is the list before and the whole list after."""
    list_field(kind, field, before is not None)
    checks: dict[str, Callable[[object], str]] = {"labels": label_value, "assignees": assignee_value, "pull-requests": pull_request_value}
    given = unique(map(checks.get(field, name_value), items))
    before = None if before is None else name_value(before)

    def change(snapshot: store.Snapshot) -> store.Made:
        cat = change_catalog(snapshot)
        thing = changeable(cat, kind, name)
        if field not in checks:
            for item in given:
                found_reference(cat, REFERENCES[kind][field], item)
        current = thing.items(field)
        if before is not None and before not in current:
            raise not_among(before, field, kind, name)
        new = [item for item in given if item not in current]
        at = len(current) if before is None else current.index(before)
        after = [*current[:at], *new, *current[at:]]
        data = {"maker": "add_items", "args": {"kind": kind, "name": name, "field": field, "items": given, "before": before}}
        return listed(thing, field, current, after, over, f"add {', '.join(map(visible, new))} to {field} of {kind} {name}", data)

    return change


def remove_items(by: common.Writer, kind: str, name: str, field: str, items: Iterable[str]) -> dict:
    """Rule 92: the change of remove_items_change in a commit of its own, by the writer. Answers the list before and after."""
    return store.write(by, remove_items_change(kind, name, field, items))


def remove_items_change(kind: str, name: str, field: str, items: Iterable[str], over: Sequence[str] | None = None) -> store.Change:
    """Rule 92: the change that takes items out of a list of a thing as they are written there, a name that leads
    nowhere among them, made over the list over names when it names one; each must be in the list, which is checked
    before the list is compared. Its result is the list before and the whole list after."""
    list_field(kind, field, False)
    given = unique(map(name_value, items))

    def change(snapshot: store.Snapshot) -> store.Made:
        cat = change_catalog(snapshot)
        thing = changeable(cat, kind, name)
        current = thing.items(field)
        for item in given:
            if item not in current:
                raise not_among(item, field, kind, name)
        after = [item for item in current if item not in given]
        data = {"maker": "remove_items", "args": {"kind": kind, "name": name, "field": field, "items": given}}
        return listed(thing, field, current, after, over, f"remove {', '.join(map(visible, given))} from {field} of {kind} {name}", data)

    return change


def move_item(by: common.Writer, kind: str, name: str, field: str, item: str, before: str | None = None) -> dict:
    """Rule 92: the change of move_item_change in a commit of its own, by the writer. Answers the list before and after."""
    return store.write(by, move_item_change(kind, name, field, item, before))


def move_item_change(kind: str, name: str, field: str, item: str, before: str | None = None, over: Sequence[str] | None = None) -> store.Change:
    """Rule 92: the change that moves an item of an ordered list to its end or before another item of it, made over
    the list over names when it names one; both must be in the list, which is checked before the list is compared.
    Its result is the list before and the whole list after."""
    list_field(kind, field, True)
    item = name_value(item)
    before = None if before is None else name_value(before)

    def change(snapshot: store.Snapshot) -> store.Made:
        cat = change_catalog(snapshot)
        thing = changeable(cat, kind, name)
        current = thing.items(field)
        for needed in (item, before):
            if needed is not None and needed not in current:
                raise not_among(needed, field, kind, name)
        rest = [other for other in current if other != item]
        at = len(rest) if before is None or before == item else rest.index(before)
        after = current if before == item else [*rest[:at], item, *rest[at:]]
        data = {"maker": "move_item", "args": {"kind": kind, "name": name, "field": field, "item": item, "before": before}}
        return listed(thing, field, current, after, over, f"move {visible(item)} in {field} of {kind} {name}", data)

    return change


# Rule 391: every maker of a change of main, by the name its data gives, so that state.change_of makes a change of
# an entry back.
store.MAKERS |= {
    "create_product": create_product_change,
    "create_project": create_project_change,
    "create_issue": create_issue_change,
    "set_value": set_value_change,
    "set_text": set_text_change,
    "add_items": add_items_change,
    "remove_items": remove_items_change,
    "move_item": move_item_change,
}


def change_of(data: Mapping[str, object]) -> store.Change:
    """Rule 391: the change that data of an entry names, made back by its maker, as state.change_of makes it."""
    return store.change_of(data)
