"""The steps that bring a review from one format to the next, rule 46, and coduck state migrate, rule 123, which brings
every review that a clone still keeps into the state repository. Through format 7 a review was the ref refs/coduck/N of the
clone of its branch, and formats 1 to 5 were written when CoDuck had another name, under another ref and with another
state folder; from format 8 a review is a ref of the state repository under its name. A step is one function per
format, keyed by the format it starts from, so that a new format adds a step and changes nothing else; the step to
format 8 also moves the review, so it is made apart. The migration reads the epic and task files at the head of the
branch of each open review, Markdown read as CommonMark reads it, to make issues of them."""

from __future__ import annotations

import fcntl
import hashlib
import html.entities
import json
import re
import shutil
import string
import urllib.parse
from collections.abc import Callable, Generator, Iterable, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import IO

from coduck import (
    actions,
    common,
    git,
    issues,
    model,
    names,
    pins,
    remote,
    review,
    tasks,
)
from coduck import clones as registry
from coduck import state as store


@dataclass(frozen=True)
class Report:
    """What coduck state migrate did, rule 123: the lines it prints, one per review and per thing it made and then a summary,
    and what it refused, each a message the command prints after "coduck: " on the error output. The run exits 1 when
    it refused anything."""

    lines: list[str]
    refusals: list[str]

    @property
    def refused(self) -> bool:
        return bool(self.refusals)


# A migration writes as no one's side, under a name of its own that wait and what is new never take for a write.
MIGRATOR = common.Writer("coduck", None)
# The fields of a record of format 7 that format 8 drops, besides the format, or holds elsewhere in the record.
DROPPED = ("format", "reviewers", "repo", "project", "origin")
# The last format of a review kept in its clone, under the ref its number names there.
SEVEN = 7
# The format a review comes into the state repository in, which the step to format 9 brings on.
EIGHT = 8
CLONE_REFS = "refs/coduck/"
# Where reviews were kept through format 5, when CoDuck had another name.
FORMER_REF_PREFIX = "refs/redline/"
# A key of the map file: a project name of format 7, or * for the reviews no line and no remote of their clone fits.
MAP_KEY = re.compile(r"\*|[a-z0-9]+(?:-[a-z0-9]+)*")
MAP_LINE = re.compile(r"(\S+) (\S+)")
NO_MAP_LINE = "a line of the map is a project name or *, a space, and a product"
PROJECT_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
PROJECT_LENGTH = 64
EPIC = ".epic.md"
TASK = ".task.md"
TASK_STATES = ("todo", "in progress", "paused", "complete", "cancelled")
CLOSED = ("complete", "cancelled")
# The fields of an issue's header that the migration writes itself, so that a field of the same key in an epic or a
# task file does not stand beside them.
WRITTEN = ("product", "state", "children", "blocked-by")
NOTHING_LEFT = "every review of the clones is in the state repository"
NONE_FITS = "no product has an origin that is a remote of its clone"
CHECKS_FAILED = "the state repository does not hold what the migration wrote into it as planned, so no review was removed from its clone"


def former_state_dir() -> Path:
    """The state folder of the versions that wrote formats 1 to 5, which a migration empties into the current one."""
    return common.state_dir("redline")


def repos_file() -> Path:
    """The list of the repos that versions before 1.0.0 registered, a shared git directory a line, which only a
    migration reads, to find the clones that may still keep reviews."""
    return common.state_dir() / "repos"


def repo_name(git_dir: Path) -> str:
    """A repo's name as versions before 1.0.0 named it: the folder of its main worktree for a git directory named .git,
    read from the path alone, and else the git directory's own name."""
    return git_dir.parent.name if git_dir.name == ".git" else git_dir.name


@contextmanager
def held_list() -> Generator[tuple[IO[str], list[Path]]]:
    """The list of registered repos, under an exclusive lock, so that a change made through the file is never lost."""
    path = repos_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+") as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        file.seek(0)
        yield file, [Path(line) for line in file.read().split("\n") if line.strip()]


def former_list() -> list[Path]:
    """The paths of the list of registered repos, in its order; none when there is no list."""
    try:
        text = repos_file().read_text()
    except FileNotFoundError:
        return []
    return [Path(line) for line in text.split("\n") if line.strip()]


def clones(cwd: Path | None = None) -> list[Path]:
    """Rule 123: the clones that may still keep reviews, each once by its shared git directory: every repo of the
    list of registered repos where git reads one, in the order of the list, and the repo whose worktree cwd is in."""
    found: list[Path] = []
    for path in former_list():
        if git.is_repository(path) and path.resolve() not in found:
            found.append(path.resolve())
    here = git.worktree_repo(Path.cwd() if cwd is None else cwd)
    if here is not None and here not in found:
        found.append(here)
    return found


@dataclass(frozen=True)
class Source:
    """One review of a clone as the migration reads it: the clone's shared git directory, the clone's name as versions
    before 1.0.0 named it, the review's number there, the tip of its ref, its opening commit and its record."""

    clone: Path
    repo: str
    number: int
    tip: str
    opening: str
    record: dict

    @property
    def address(self) -> str:
        """The review's name of before, REPO/N."""
        return f"{self.repo}/{self.number}"


def to_8(source: Source, name: str, product: str, found: Mapping[str, str] | None) -> bytes:
    """Format 8, rule 117: the record of a review of format 7 that comes into the state repository under the name, for
    the product given, recorded with the remote of its clone and the URL that fitted the product's origin when one did,
    found, and with its name of before, REPO/N. The clone is the clone it was kept in, and its origin stays as it was;
    repo and project go, and every other field stays as it was. Refused for a record in another format, which the
    steps of the formats before 7 bring there first."""
    record = source.record
    if record.get("format") != SEVEN:
        raise common.Refused(f"review {source.address}, to come in as {name}, is in format {record.get('format', 1)!r}, not 7")
    origin = {"origin": record["origin"]} if "origin" in record else {}
    made = {"format": 8, "reviewers": record["reviewers"], "product": product, "clone": str(source.clone), **origin}
    made |= ({} if found is None else {"found": {"remote": found["remote"], "url": found["url"]}}) | {"formerly": source.address}
    return review.dump(made | {key: value for key, value in record.items() if key not in DROPPED})


def clone_place(git_dir: Path, number: int) -> review.Place:
    """Review number of a clone as versions before 1.0.0 kept it: its ref refs/coduck/N and its branch both in the
    clone."""
    return review.Place(git_dir, f"{CLONE_REFS}{number}", f"review {number} of {repo_name(git_dir)}", git_dir)


def to_2(git_dir: Path, number: int, current: review.Snapshot) -> dict[str, bytes]:
    """Format 2: the review records its format and the names the reviewer wrote under before writes recorded their
    side, taken from the web user's name that CoDuck's settings give now; a finished review that lacks the time it
    finished gets the time of the commit that finished it, and a closed one that lacks its span the span it has
    now."""
    record = current.review
    lacking: dict = {}
    if record["state"] != "open" and "finished" not in record:
        finished = finishing(git_dir, number, current.commit)
        lacking["finished"] = common.iso(git.commit_times(git_dir, [finished])[finished])
    if record["state"] == "closed" and "closedHead" not in record:
        between = review.live_span(git_dir, record)
        lacking |= {"closedBase": between.start, "closedHead": between.head}
    kept = {k: v for k, v in record.items() if k not in ("format", "reviewers")}
    return {"review.json": review.dump({"format": 2, "reviewers": [common.webuser()]} | kept | lacking)}


def to_3(git_dir: Path, number: int, current: review.Snapshot) -> dict[str, bytes]:
    """Format 3: the conversation can hold the ready signal, rule 52, and notes are files of their own, rule 56. The
    note a done review was marked done with becomes a note, added under the name and on the side of the commit that
    marked it done, at the time it finished, when it holds what a note must hold; nothing else changes but the
    format."""
    record = current.review
    made = {"review.json": review.dump({k: v for k, v in record.items() if k != "note"} | {"format": 3})}
    try:
        text = review.note_text(record.get("note"))
    except common.Malformed:
        return made
    finished = finishing(git_dir, number, current.commit)
    (by,) = [c for c in review.changes(git_dir, {number: current.commit})[number] if c.sha == finished]
    note = {"author": by.author, "role": by.side(record["reviewers"]), "at": record["finished"], "text": text, "seq": 1}
    made[review.note_file(review.fresh_id(set()))] = review.dump(note)
    return made


def to_4(git_dir: Path, number: int, current: review.Snapshot) -> dict[str, bytes]:
    """Format 4: a message and the opening of a thread can record the name a command posted them through for the
    reviewer, rule 59; nothing changes but the format."""
    return {"review.json": review.dump(current.review | {"format": 4})}


def to_5(git_dir: Path, number: int, current: review.Snapshot) -> dict[str, bytes]:
    """Format 5: a review can hold run specifications, files of their own, rule 73; nothing changes but the
    format."""
    return {"review.json": review.dump(current.review | {"format": 5})}


def to_6(git_dir: Path, number: int, current: review.Snapshot) -> dict[str, bytes]:
    """Format 6: the review is kept under the ref that its number names since CoDuck has its name, and its commits
    from here on name the version that wrote them in the Coduck trailer; nothing changes in its files but the
    format."""
    return {"review.json": review.dump(current.review | {"format": 6})}


def to_7(git_dir: Path, number: int, current: review.Snapshot) -> dict[str, bytes]:
    """Format 7: the conversation can hold the mark needs input of a message, rule 85; nothing changes but the
    format."""
    return {"review.json": review.dump(current.review | {"format": 7})}


STEPS: dict[int, Callable[[Path, int, review.Snapshot], dict[str, bytes]]] = {1: to_2, 2: to_3, 3: to_4, 4: to_5, 5: to_6, 6: to_7}


def finishing(git_dir: Path, number: int, tip: str) -> str:
    """The first commit of review number's chain, which ends at tip, whose review is no longer open; each commit's
    record is read as the tip's is, so that one that is no JSON object refuses the review."""
    chain = [sha for sha, _, _ in git.authored(git_dir, tip)]
    records = git.read_blobs(git_dir, [f"{sha}:review.json" for sha in chain])
    place = clone_place(git_dir, number)
    return next(sha for sha, data in zip(chain, records, strict=True) if data is not None and review.record_of(place, data)["state"] != "open")


def numbered(refs: Mapping[str, str], prefix: str) -> dict[int, str]:
    """The refs under the prefix that a number names, by number, with the commit each points at."""
    found = {}
    for name, commit in refs.items():
        tail = name.removeprefix(prefix)
        if name.startswith(prefix) and tail.isascii() and tail.isdigit() and str(int(tail)) == tail:
            found[int(tail)] = commit
    return dict(sorted(found.items()))


def numbers_by_place(git_dir: Path) -> tuple[dict[int, str], dict[int, str]]:
    """Every review of a clone, by number, with the commit its ref points at: those kept where format 7 kept them, and
    those still kept where formats 1 to 5 were."""
    refs = git.refs(git_dir, CLONE_REFS, FORMER_REF_PREFIX)
    return numbered(refs, CLONE_REFS), numbered(refs, FORMER_REF_PREFIX)


def reviews_at(git_dir: Path, tips: Mapping[int, str]) -> dict[int, dict]:
    """The record of each numbered ref that holds a review.json, read in whatever format it is in."""
    blobs = git.read_blobs(git_dir, [f"{tip}:review.json" for tip in tips.values()])
    return {number: review.record_of(clone_place(git_dir, number), data) for number, data in zip(tips, blobs, strict=True) if data is not None}


def in_place(git_dir: Path) -> int:
    """Phase 0 of rule 123, the migration of rule 46 that versions before 1.0.0 made: brings every review of the clone
    to format 7, one commit per step on its own ref, and those kept where formats 1 to 5 were to refs/coduck/N, and
    says how many reviews it changed. A numbered ref that holds no review.json is no review, and is passed over.
    Refused, before it writes anything, when a review holds no record it can read, states no format or a format after
    7, and when a number names a review where formats 1 to 5 were kept and a ref where format 7 keeps one."""
    current, unmoved = numbers_by_place(git_dir)
    reviews, former = reviews_at(git_dir, current), reviews_at(git_dir, unmoved)
    for number, record in [*reviews.items(), *former.items()]:
        place = clone_place(git_dir, number)
        found = review.format_in(place, record)
        if found > SEVEN:
            raise common.Refused(f"{place.shown} is in format {found}, " + ("which only the state repository keeps" if found <= review.FORMAT else "written by a newer CoDuck"))
    twice = sorted(set(current) & set(former))
    if twice:
        place = clone_place(git_dir, twice[0])
        raise common.Refused(f"{place.shown} is kept twice, under {FORMER_REF_PREFIX}{twice[0]} and under {place.ref}: delete the ref that is not the review, then migrate again")
    migrated = 0
    for number in reviews:
        place = clone_place(git_dir, number)
        changed = False
        while (found := review.format_in(place, review.tip_of(place).review)) < SEVEN:
            review.update(place, MIGRATOR, review.MIGRATE, stepped(git_dir, number, found), read=review.tip_of)
            changed = True
        migrated += 1 if changed else 0
    return migrated + move(git_dir, set(former))


def move(git_dir: Path, numbers: set[int]) -> int:
    """Brings the numbered reviews kept where formats 1 to 5 were to format 7 and its ref, and says how many it moved:
    for each the commits of its steps on top of its newest commit, then one transaction for all of them that puts the
    last commit of each under the review's ref and deletes the former ref while it still holds the commit the steps
    started from. So a step that refuses moves nothing, and every review is under one ref throughout. Made again from
    the newest commits when another writer changed a former ref meanwhile, so that no write is lost, and refused with
    git's reason when nothing changed and the transaction still fails."""
    failure = None
    for _ in range(common.ATTEMPTS):
        starts = {number: tip for number, tip in numbers_by_place(git_dir)[1].items() if number in numbers}
        moves = []
        for number, start in starts.items():
            place = clone_place(git_dir, number)
            current = review.snapshot(place.store, start)
            while (found := review.format_in(place, current.review)) < SEVEN:
                made = stepped(git_dir, number, found)(current)
                current = review.snapshot(place.store, review.commit_change(place, current, made, review.MIGRATE, MIGRATOR))
            moves.append((f"{FORMER_REF_PREFIX}{number}", start, place.ref, current.commit))
        if not moves:
            return 0
        try:
            git.move_refs(git_dir, moves)
            return len(moves)
        except git.GitError as error:
            failure = error
        if {number: tip for number, tip in numbers_by_place(git_dir)[1].items() if number in numbers} == starts:
            break
        common.pause()
    raise common.Refused(f"could not move the reviews under {FORMER_REF_PREFIX} to {CLONE_REFS}: {failure}")


def move_state() -> list[str] | None:
    """Empties the state folder of the versions that wrote formats 1 to 5 into this version's, and says what it
    left behind, or None when there was no such folder. Its registered repos join the list, but for one whose name
    another repo holds there; each file of drafts moves, but for one whose name a file holds there; and the former
    folder goes, with its key and what it remembers of runs, which a server makes anew."""
    former, current = former_state_dir(), common.state_dir()
    if not former.is_dir():
        return None
    left = []
    listed = former / "repos"
    if listed.is_file():
        with held_list() as (file, paths):
            for path in [Path(line) for line in listed.read_text().split("\n") if line.strip()]:
                if path in paths:
                    continue
                if repo_name(path) in {repo_name(held) for held in paths}:
                    left.append(f"the repo {path}, whose name another registered repo holds")
                    continue
                file.write(f"{path}\n")
                paths.append(path)
    drafts = former / "drafts"
    if drafts.is_dir():
        (current / "drafts").mkdir(parents=True, exist_ok=True)
        for file in sorted(drafts.iterdir()):
            if (current / "drafts" / file.name).exists():
                left.append(f"the drafts in {file.name}, which the new folder holds already")
            else:
                file.rename(current / "drafts" / file.name)
    shutil.rmtree(former)
    return left


def stepped(git_dir: Path, number: int, start: int) -> Callable[[review.Snapshot], dict[str, bytes]]:
    """The change of one step, from format start, which changes nothing in a review another run migrated meanwhile,
    and is refused when the step does not leave the review in the next format, so that no migration runs without
    end."""

    place = clone_place(git_dir, number)

    def change(current: review.Snapshot) -> dict[str, bytes]:
        if review.format_in(place, current.review) != start:
            return {}
        made = STEPS[start](git_dir, number, current)
        if review.format_in(place, json.loads(made["review.json"])) != start + 1:
            raise common.Refused(f"the step from format {start} of {place.shown} does not write format {start + 1}")
        return made

    return change


def products_map(file: Path | None, cat: issues.Catalog) -> dict[str, str]:
    """Rule 123: the products the map file gives, by key: a project name of format 7, or * for the reviews that no
    line and no remote of their clone gives a product. A line is a key, a space and a product named in full, by its id
    or by its words. Refused at the first line that is no such line, with the file as it was given and the line's
    number, before anything is written. No file gives nothing."""
    if file is None:
        return {}
    try:
        data = file.read_bytes()
    except OSError as error:
        raise common.Refused(f"cannot read the map {file}: {error.strerror or error}") from error
    why = tasks.why_no_text(data)
    if why is not None:
        raise common.Refused(f"{file}: the map is no text: {why}")
    rows = data.decode().split("\n")
    if rows[-1] == "":
        rows.pop()
    found: dict[str, str] = {}
    given_on: dict[str, int] = {}
    for number, line in enumerate(rows, start=1):
        if not line:
            raise common.Refused(f"{file}:{number}: an empty line is no line of the map")
        parts = MAP_LINE.fullmatch(line)
        if parts is None or not MAP_KEY.fullmatch(parts[1]) or len(parts[1]) > PROJECT_LENGTH:
            raise common.Refused(f"{file}:{number}: {NO_MAP_LINE}: {line}")
        key = parts[1]
        if key in given_on:
            raise common.Refused(f"{file}:{number}: {key} has a line of the map already, line {given_on[key]}")
        try:
            found[key] = issues.lookup(cat, "product", parts[2])
        except common.Refused as error:
            raise common.Refused(f"{file}:{number}: {error}") from error
        given_on[key] = number
    return found


# The Markdown of epic and task files, read as CommonMark reads it and as markdown-it read it for the Tasks tab of the
# versions before 0.21.0: with no HTML, so that a tag is text.
PUNCTUATION = frozenset(string.punctuation)
BLANKS = " \t\n\r\f\v"
ATX = re.compile(r"#{1,6}(?:[ \t]+|\Z)")
OPENING_FENCE = re.compile(r"`{3,}(?!.*`)|~{3,}")
CLOSING_FENCE = re.compile(r"(`{3,}|~{3,})[ \t]*\Z")
SETEXT = re.compile(r"(?:=+|-+)[ \t]*\Z")
THEMATIC = re.compile(r"(?:(?:\*[ \t]*){3,}|(?:_[ \t]*){3,}|(?:-[ \t]*){3,})\Z")
BULLET = re.compile(r"[*+-]")
ORDERED = re.compile(r"([0-9]{1,9})([.)])")
LABEL = re.compile(r"\[(?:[^\\\[\]]|\\.){0,1000}\]", re.DOTALL)
BRACED = re.compile(r"<(?:[^<>\n\\\x00]|\\.)*>")
TITLE = re.compile(r"\"(?:\\.|[^\"\x00])*\"|'(?:\\.|[^'\x00])*'|\((?:\\.|[^()\x00])*\)", re.DOTALL)
SPACES = re.compile(r"[ \t]*(?:\n[ \t]*)?")
LINE_END = re.compile(r"[ \t]*(?:\n|\Z)")
TICKS = re.compile(r"`+")
AUTOLINK = re.compile(r"<[A-Za-z][A-Za-z0-9.+-]{1,31}:[^<>\x00-\x20]*>")
EMAIL = re.compile(r"<[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*>")
ENTITY = re.compile(r"&(?:#[xX]([0-9a-fA-F]{1,6})|#([0-9]{1,7})|([A-Za-z][A-Za-z0-9]{1,31}));")
# The first line of a task item: spaces, a list marker, one to four spaces and the bracket of the link it begins with.
TASK_LINE = re.compile(r" *(?:[*+-]|[0-9]{1,9}[.)]) {1,4}\[")
# A destination with a scheme, or one that starts with two slashes, names another site.
SCHEME = re.compile(r"(?:[a-z][a-z0-9+.-]*:|//)", re.IGNORECASE)
# What markdown-it leaves as it is when it writes a destination as an address, before CoDuck's page decoded it again.
URI_KEPT = frozenset(string.ascii_letters + string.digits + ";/?:@&=+$,-_.!~*'()#")
PERCENT = re.compile(r"%[0-9A-Fa-f]{2}")


@dataclass(frozen=True)
class Link:
    """A link or an image of a text, as CommonMark reads it: where it starts and ends in the text, whether it is an
    image, and where its destination stands in the text, for an inline one, or the label of the definition it takes,
    for one by reference."""

    start: int
    end: int
    image: bool
    dest: tuple[int, int] | None
    label: str | None


@dataclass
class Opener:
    """An opening bracket while the links of a text are read: where it is, whether it opens an image, whether it can
    still open a link, and whether another bracket follows it."""

    position: int
    image: bool
    active: bool = True
    after: bool = False


@dataclass(frozen=True)
class Site:
    """Where the destination of a link is written: its line, counted from 0, the columns it starts and ends at, and
    the destination as written."""

    line: int
    start: int
    end: int
    raw: str


@dataclass(eq=False)
class Block:
    """A block of a Markdown text: its kind (document, quote, list, item, paragraph, heading, code or rule), the line it
    starts on, counted from 0, its parent and children, and whether lines may still join it. A list and an item hold
    their marker, an item where its text starts beyond the marker, fenced code its fence; a paragraph and a heading
    hold each of their lines with the column it starts at, how much of their text the link reference definitions at
    its start take, where the rest begins, and its links."""

    kind: str
    line: int
    parent: Block | None = None
    children: list[Block] = field(default_factory=list)
    open: bool = True
    marker: str = ""
    offset: int = 0
    padding: int = 0
    fence: str = ""
    fence_length: int = 0
    fence_offset: int = 0
    pieces: list[tuple[int, int, str]] = field(default_factory=list)
    used: int = 0
    gone: bool = False
    begin: int = 0
    links: list[Link] = field(default_factory=list)

    @property
    def content(self) -> str:
        return "".join(f"{text}\n" for _, _, text in self.pieces)

    def place(self, index: int) -> tuple[int, int]:
        """The line and the column of a position in the text."""
        at = 0
        for line, start, text in self.pieces:
            if index <= at + len(text):
                return line, start + index - at
            at += len(text) + 1
        raise IndexError(index)


def walked(block: Block) -> Generator[Block]:
    """The block and every block inside it, in the order of the text."""
    yield block
    for child in block.children:
        yield from walked(child)


def can_contain(parent: str, kind: str) -> bool:
    if parent in ("document", "quote", "item"):
        return kind != "item"
    return parent == "list" and kind == "item"


class Markdown:
    """Rule 123: a Markdown text read as CommonMark reads its blocks: the list items that begin with a link, and
    the destination of every link outside code, inline or of a link reference definition. The blocks are read as the
    block parser of commonmark.js reads them, line by line, with what that reading needs and no more; HTML is text."""

    def __init__(self, lines: Sequence[str]) -> None:
        self.lines = [line.removesuffix("\r") for line in lines]
        self.document = Block("document", 0)
        self.tip = self.document
        self.definitions: dict[str, str] = {}
        self.sites: list[Site] = []
        self.line = ""
        self.number = 0
        self.offset = self.column = 0
        self.partial = self.blank = self.indented = False
        self.next_nonspace = self.next_column = self.indent = 0
        self.old_tip = self.matched = self.document
        self.all_closed = True
        for number, line in enumerate(self.lines):
            self.incorporate(number, line)
        while self.tip is not self.document:
            self.finalize(self.tip)
        for block in walked(self.document):
            if block.kind in ("paragraph", "heading") and not block.gone:
                self.inline(block)
        self.sites.sort(key=lambda site: (site.line, site.start))

    def peek(self, at: int) -> str:
        return self.line[at] if at < len(self.line) else ""

    def find_next_nonspace(self) -> None:
        at, column = self.offset, self.column
        while at < len(self.line) and self.line[at] in " \t":
            column += 1 if self.line[at] == " " else 4 - column % 4
            at += 1
        self.blank = at >= len(self.line)
        self.next_nonspace, self.next_column = at, column
        self.indent = column - self.column
        self.indented = self.indent >= 4

    def advance_next_nonspace(self) -> None:
        self.offset, self.column, self.partial = self.next_nonspace, self.next_column, False

    def advance_offset(self, count: int, columns: bool = False) -> None:
        """Moves on by count characters, or by count columns, where a tab may be taken in part."""
        while count > 0 and self.offset < len(self.line):
            if self.line[self.offset] == "\t":
                to_tab = 4 - self.column % 4
                if columns:
                    self.partial = to_tab > count
                    step = min(to_tab, count)
                    self.column += step
                    self.offset += 0 if self.partial else 1
                    count -= step
                else:
                    self.partial = False
                    self.column += to_tab
                    self.offset += 1
                    count -= 1
            else:
                self.partial = False
                self.offset += 1
                self.column += 1
                count -= 1

    def incorporate(self, number: int, line: str) -> None:
        self.number, self.line = number, line
        self.offset = self.column = 0
        self.blank = self.partial = False
        container = self.document
        self.old_tip = self.tip
        while container.children and container.children[-1].open:
            container = container.children[-1]
            self.find_next_nonspace()
            carried = self.carried(container)
            if carried == 2:
                return
            if carried == 1:
                container = container.parent or self.document
                break
        self.all_closed = container is self.old_tip
        self.matched = container
        leaf = container.kind == "code"
        starts = (self.quote_start, self.heading_start, self.fence_start, self.setext_start, self.rule_start, self.item_start, self.code_start)
        while not leaf:
            self.find_next_nonspace()
            for start in starts:
                started = start(container)
                if started:
                    container = self.tip
                    leaf = started == 2
                    break
            else:
                self.advance_next_nonspace()
                break
        if not self.all_closed and not self.blank and self.tip.kind == "paragraph":
            self.add_line()
            return
        self.close_unmatched()
        if container.kind in ("paragraph", "code"):
            self.add_line()
        elif self.offset < len(line) and not self.blank:
            self.add_child("paragraph")
            self.advance_next_nonspace()
            self.add_line()

    def carried(self, block: Block) -> int:
        """Whether the block goes on on this line: 0 when it does, 1 when it does not, and 2 when the line closes it."""
        if block.kind in ("document", "list"):
            return 0
        if block.kind == "quote":
            if self.indented or self.peek(self.next_nonspace) != ">":
                return 1
            self.advance_next_nonspace()
            self.advance_offset(1)
            if self.peek(self.offset) in (" ", "\t"):
                self.advance_offset(1, True)
            return 0
        if block.kind == "item":
            if self.blank:
                if not block.children:
                    return 1
                self.advance_next_nonspace()
            elif self.indent >= block.offset + block.padding:
                self.advance_offset(block.offset + block.padding, True)
            else:
                return 1
            return 0
        if block.kind == "code":
            if block.fence:
                closing = CLOSING_FENCE.match(self.line, self.next_nonspace) if self.indent <= 3 and self.peek(self.next_nonspace) == block.fence else None
                if closing is not None and len(closing[1]) >= block.fence_length:
                    self.finalize(block)
                    return 2
                skip = block.fence_offset
                while skip > 0 and self.peek(self.offset) in (" ", "\t"):
                    self.advance_offset(1, True)
                    skip -= 1
                return 0
            if self.indent >= 4:
                self.advance_offset(4, True)
            elif self.blank:
                self.advance_next_nonspace()
            else:
                return 1
            return 0
        if block.kind == "paragraph":
            return 1 if self.blank else 0
        return 1

    def quote_start(self, container: Block) -> int:
        if self.indented or self.peek(self.next_nonspace) != ">":
            return 0
        self.advance_next_nonspace()
        self.advance_offset(1)
        if self.peek(self.offset) in (" ", "\t"):
            self.advance_offset(1, True)
        self.close_unmatched()
        self.add_child("quote")
        return 1

    def heading_start(self, container: Block) -> int:
        found = None if self.indented else ATX.match(self.line, self.next_nonspace)
        if found is None:
            return 0
        self.advance_next_nonspace()
        self.advance_offset(len(found[0]))
        self.close_unmatched()
        heading = self.add_child("heading")
        text = re.sub(r"[ \t]+#+[ \t]*\Z", "", re.sub(r"\A[ \t]*#+[ \t]*\Z", "", self.line[self.offset :]))
        heading.pieces.append((self.number, self.offset, text))
        self.advance_offset(len(self.line) - self.offset)
        return 2

    def fence_start(self, container: Block) -> int:
        found = None if self.indented else OPENING_FENCE.match(self.line, self.next_nonspace)
        if found is None:
            return 0
        self.close_unmatched()
        code = self.add_child("code")
        code.fence, code.fence_length, code.fence_offset = found[0][0], len(found[0]), self.indent
        self.advance_next_nonspace()
        self.advance_offset(len(found[0]))
        return 2

    def setext_start(self, container: Block) -> int:
        if self.indented or container.kind != "paragraph" or not SETEXT.match(self.line, self.next_nonspace):
            return 0
        self.close_unmatched()
        self.define(container)
        if not container.content[container.used :]:
            return 0
        container.kind = "heading"
        self.tip = container
        self.advance_offset(len(self.line) - self.offset)
        return 2

    def rule_start(self, container: Block) -> int:
        if self.indented or not THEMATIC.match(self.line, self.next_nonspace):
            return 0
        self.close_unmatched()
        self.add_child("rule")
        self.advance_offset(len(self.line) - self.offset)
        return 2

    def item_start(self, container: Block) -> int:
        if self.indented and container.kind != "list":
            return 0
        found = self.list_marker(container)
        if found is None:
            return 0
        marker, offset, padding = found
        self.close_unmatched()
        if self.tip.kind != "list" or self.tip.marker != marker:
            self.add_child("list").marker = marker
        item = self.add_child("item")
        item.marker, item.offset, item.padding = marker, offset, padding
        return 1

    def list_marker(self, container: Block) -> tuple[str, int, int] | None:
        """The marker of a list item that starts here, the column it stands at beyond its container's and the columns
        from it to the item's text; None when no item starts here."""
        if self.indent >= 4:
            return None
        rest = self.line[self.next_nonspace :]
        bullet = BULLET.match(rest)
        ordered = None if bullet else ORDERED.match(rest)
        if bullet is not None:
            marker, length = bullet[0], 1
        elif ordered is not None and (container.kind != "paragraph" or int(ordered[1]) == 1):
            marker, length = ordered[2], len(ordered[0])
        else:
            return None
        if self.peek(self.next_nonspace + length) not in ("", " ", "\t"):
            return None
        if container.kind == "paragraph" and not rest[length:].strip(BLANKS):
            return None
        offset = self.indent
        self.advance_next_nonspace()
        self.advance_offset(length, True)
        start_column, start_offset = self.column, self.offset
        while True:
            self.advance_offset(1, True)
            if not (self.column - start_column < 5 and self.peek(self.offset) in (" ", "\t")):
                break
        spaces = self.column - start_column
        if spaces >= 5 or spaces < 1 or self.peek(self.offset) == "":
            self.column, self.offset, self.partial = start_column, start_offset, False
            if self.peek(self.offset) in (" ", "\t"):
                self.advance_offset(1, True)
            return marker, offset, length + 1
        return marker, offset, length + spaces

    def code_start(self, container: Block) -> int:
        if not self.indented or self.tip.kind == "paragraph" or self.blank:
            return 0
        self.advance_offset(4, True)
        self.close_unmatched()
        self.add_child("code")
        return 2

    def close_unmatched(self) -> None:
        if not self.all_closed:
            while self.old_tip is not self.matched:
                above = self.old_tip.parent or self.document
                self.finalize(self.old_tip)
                self.old_tip = above
            self.all_closed = True

    def add_child(self, kind: str) -> Block:
        while not can_contain(self.tip.kind, kind):
            self.finalize(self.tip)
        made = Block(kind, self.number, self.tip)
        self.tip.children.append(made)
        self.tip = made
        return made

    def add_line(self) -> None:
        prefix = ""
        if self.partial:
            self.offset += 1
            prefix = " " * (4 - self.column % 4)
        if self.tip.kind == "paragraph":
            self.tip.pieces.append((self.number, self.offset - len(prefix), prefix + self.line[self.offset :]))

    def finalize(self, block: Block) -> None:
        block.open = False
        if block.kind == "paragraph":
            self.define(block)
            block.gone = block.used > 0 and not block.content[block.used :].strip(BLANKS)
        self.tip = block.parent or self.document

    def define(self, block: Block) -> None:
        """Takes the link reference definitions at the start of a paragraph's text."""
        text = block.content
        while text[block.used : block.used + 1] == "[":
            taken = self.definition(block, text, block.used)
            if not taken:
                return
            block.used += taken

    def definition(self, block: Block, text: str, at: int) -> int:
        """How much of the text a link reference definition at at takes, 0 when none stands there; the first
        definition of a label is the one that counts."""
        label = LABEL.match(text, at)
        if label is None or text[label.end() : label.end() + 1] != ":":
            return 0
        found = destination(text, skipped(text, label.end() + 1))
        if found is None:
            return 0
        (begin, end), before = found
        titled = None
        after = skipped(text, before)
        if after != before:
            titled = TITLE.match(text, after)
        ending = LINE_END.match(text, before if titled is None else titled.end())
        if ending is None and titled is not None:
            ending = LINE_END.match(text, before)
        normal = normalized(label[0])
        if ending is None or not normal:
            return 0
        self.definitions.setdefault(normal, text[begin:end])
        self.site(block, text, begin, end)
        return ending.end() - at

    def inline(self, block: Block) -> None:
        text = block.content
        rest = text[block.used :]
        block.begin = block.used + len(rest) - len(rest.lstrip(BLANKS))
        block.links = links_in(text, block.begin, len(text.rstrip(BLANKS)), self.definitions)
        for link in block.links:
            if link.dest is not None:
                self.site(block, text, *link.dest)

    def site(self, block: Block, text: str, begin: int, end: int) -> None:
        line, start = block.place(begin)
        self.sites.append(Site(line, start, start + end - begin, text[begin:end]))

    def task_links(self) -> list[tuple[int, str, list[int]]]:
        """Each list item at any depth whose first line is spaces, a list marker, one to four spaces and a link that
        its first paragraph begins with: the line it starts on, the link's destination as written, and the lines that
        the items around it start on, the nearest first."""
        found = []
        for block in walked(self.document):
            first = block.children[0] if block.kind == "item" and block.children else None
            if first is None or first.kind != "paragraph" or first.gone or first.used or first.pieces[0][0] != block.line:
                continue
            if not TASK_LINE.match(self.lines[block.line]):
                continue
            link = next((link for link in first.links if link.start == first.begin and not link.image), None)
            if link is None:
                continue
            raw = first.content[link.dest[0] : link.dest[1]] if link.dest is not None else self.definitions.get(link.label or "", "")
            around = []
            above = block.parent
            while above is not None:
                if above.kind == "item":
                    around.append(above.line)
                above = above.parent
            found.append((block.line, raw, around))
        return found


def skipped(text: str, at: int, end: int | None = None) -> int:
    """Where the spaces and tabs from at end, with at most one line ending among them."""
    found = SPACES.match(text, at, len(text) if end is None else end)
    return at if found is None else found.end()


def normalized(label: str) -> str:
    """A link label as CommonMark matches it: without its brackets and the space at either end, each run of space as
    one, in Unicode's case folding."""
    return re.sub(r"[ \t\r\n]+", " ", label[1:-1].strip(" \t\r\n")).casefold()


def destination(text: str, at: int) -> tuple[tuple[int, int], int] | None:
    """The destination of a link that starts at at, as where it stands, without the angle brackets of one written
    between them, and where it ends; None when none stands there."""
    if text[at : at + 1] == "<":
        braced = BRACED.match(text, at)
        return None if braced is None else ((at + 1, braced.end() - 1), braced.end())
    pos, depth = at, 0
    while pos < len(text):
        char = text[pos]
        if char == "\\" and text[pos + 1 : pos + 2] in PUNCTUATION and pos + 1 < len(text):
            pos += 2
        elif char == "(":
            depth += 1
            pos += 1
        elif char == ")":
            if depth < 1:
                break
            depth -= 1
            pos += 1
        elif char in " \t\n\v\f\r":
            break
        else:
            pos += 1
    if (pos == at and text[pos : pos + 1] != ")") or depth:
        return None
    return (at, pos), pos


def inline_tail(text: str, at: int, end: int) -> tuple[tuple[int, int], int] | None:
    """The destination of an inline link whose parenthesis opens at at, and where the link ends; None when no
    destination, title and closing parenthesis follow."""
    found = destination(text, skipped(text, at + 1, end))
    if found is None:
        return None
    dest, before = found
    pos = skipped(text, before, end)
    if pos != before and (titled := TITLE.match(text, pos, end)) is not None:
        pos = titled.end()
    pos = skipped(text, pos, end)
    return (dest, pos + 1) if pos < end and text[pos] == ")" else None


def links_in(text: str, begin: int, end: int, definitions: Mapping[str, str]) -> list[Link]:
    """The links and images of the text from begin to end, as CommonMark reads them: code spans and autolinks first,
    then brackets, the innermost link of nested ones winning, each inline or by a reference that definitions holds."""
    found: list[Link] = []
    openers: list[Opener] = []
    at = begin
    while at < end:
        char = text[at]
        if char == "\\":
            at += 2 if text[at + 1 : at + 2] in PUNCTUATION and at + 1 < end else 1
        elif char == "`":
            run = TICKS.match(text, at, end)
            length, at = (len(run[0]), run.end()) if run is not None else (1, at + 1)
            for closing in TICKS.finditer(text, at, end):
                if len(closing[0]) == length:
                    at = closing.end()
                    break
        elif char == "<":
            auto = AUTOLINK.match(text, at, end) or EMAIL.match(text, at, end)
            at = at + 1 if auto is None else auto.end()
        elif char == "[" or (char == "!" and text[at + 1 : at + 2] == "["):
            if openers:
                openers[-1].after = True
            openers.append(Opener(at if char == "[" else at + 1, char == "!"))
            at += 1 if char == "[" else 2
        elif char == "]":
            at = closed_at(text, at, end, openers, definitions, found)
        else:
            at += 1
    return found


def closed_at(text: str, at: int, end: int, openers: list[Opener], definitions: Mapping[str, str], found: list[Link]) -> int:
    """Where reading goes on after the closing bracket at at: past the link it closes, which joins found, or past the
    bracket."""
    if not openers:
        return at + 1
    opener = openers.pop()
    if not opener.active:
        return at + 1
    start = opener.position - (1 if opener.image else 0)
    link = None
    if text[at + 1 : at + 2] == "(":
        tail = inline_tail(text, at + 1, end)
        if tail is not None:
            link = Link(start, tail[1], opener.image, tail[0], None)
    if link is None:
        label = LABEL.match(text, at + 1, end)
        size = 0 if label is None else len(label[0])
        named = text[at + 1 : at + 1 + size] if size > 2 else None if opener.after else text[opener.position : at + 1]
        if named is not None and normalized(named) in definitions:
            link = Link(start, at + 1 + size, opener.image, None, normalized(named))
    if link is None:
        return at + 1
    if not opener.image:
        for other in openers:
            if not other.image:
                other.active = False
    found.append(link)
    return link.end


def entity(found: re.Match) -> str | None:
    """The character an entity of HTML names, by its number or by its name; None for a name HTML does not know."""
    if found[3] is not None:
        return html.entities.html5.get(f"{found[3]};")
    number = int(found[1], 16) if found[1] is not None else int(found[2])
    return chr(number) if 0 < number <= 0x10FFFF and not 0xD800 <= number <= 0xDFFF else "\ufffd"


def unescaped(raw: str) -> list[tuple[str, int, int]]:
    """A destination as written read as CommonMark reads it, a backslash escape and an entity each one piece: each
    piece with where it stands in what was written."""
    pieces = []
    at = 0
    while at < len(raw):
        if raw[at] == "\\" and at + 1 < len(raw) and raw[at + 1] in PUNCTUATION:
            pieces.append((raw[at + 1], at, at + 2))
            at += 2
            continue
        named = ENTITY.match(raw, at) if raw[at] == "&" else None
        decoded = None if named is None else entity(named)
        if named is not None and decoded is not None:
            pieces.append((decoded, at, named.end()))
            at = named.end()
            continue
        pieces.append((raw[at], at, at + 1))
        at += 1
    return pieces


def uri_decoded(text: str) -> str:
    """A path as CoDuck's page read it from markdown-it: written as an address, each character beyond those an address
    keeps percent encoded, and decoded again as UTF-8, or left as an address where that cannot be done."""
    encoded = []
    at = 0
    while at < len(text):
        if PERCENT.match(text, at):
            encoded.append(text[at : at + 3])
            at += 3
            continue
        char = text[at]
        encoded.append(char if char in URI_KEPT else urllib.parse.quote(char, safe="", errors="surrogatepass"))
        at += 1
    address = "".join(encoded)
    try:
        return urllib.parse.unquote(address, errors="strict")
    except UnicodeDecodeError:
        return address


def repo_path(doc: str, target: str) -> str | None:
    """The path from the repo's root that target names from the file doc, or None when it leaves the repo; a leading
    slash starts at the root."""
    parts = [] if target.startswith("/") else doc.split("/")[:-1]
    for part in target.split("/"):
        if part == "..":
            if not parts:
                return None
            parts.pop()
        elif part and part != ".":
            parts.append(part)
    return "/".join(parts)


def link_target(doc: str, raw: str) -> tuple[str | None, str | None] | None:
    """The file of the repo that a link's destination as written names from the file doc, by its path from the repo's
    root, None when it leaves the repo, read without its anchor and its query, and the anchor as written, None when it
    has none; None for a destination that names no file of a branch: an empty one, one of an anchor alone, and one with
    a scheme or two slashes first."""
    pieces = unescaped(raw)
    read = "".join(piece for piece, _, _ in pieces)
    if not read or read.startswith("#") or SCHEME.match(read):
        return None
    cut = next((n for n, (piece, _, _) in enumerate(pieces) if piece == "#"), len(pieces))
    path = "".join(piece for piece, _, _ in pieces[:cut]).partition("?")[0]
    anchor = raw[pieces[cut][2] :] if cut < len(pieces) else None
    return repo_path(doc, uri_decoded(path)), anchor


class BadFile(common.Refused):
    """An epic or a task file that the migration cannot read, with its kind, its path and what is wrong with it."""

    def __init__(self, kind: str, path: str, why: str) -> None:
        super().__init__(f"the {kind} file {path} cannot be read: {why}")
        self.kind, self.path, self.why = kind, path, why


@dataclass(frozen=True)
class Read:
    """An epic or a task file at a branch head as the migration reads it, rule 123: its path, its text, its header, the
    lines below the header and their Markdown, the line of its title among them, None when it has none, and its title:
    the first heading of level one, or else the file's name without its ending."""

    path: str
    text: str
    header: tasks.Header
    body: list[str]
    markdown: Markdown
    title_at: int | None
    title: str


@dataclass(frozen=True)
class Task:
    """A task file read, rule 123: the file, its state, what it waits for as written, and the lines of every other
    field of its header as written."""

    file: Read
    state: str
    waits: list[str]
    kept: list[str]


@dataclass(frozen=True)
class Epic:
    """An epic file read, rule 123: the file, the project its header names, None when it names none, the lines of
    its header's other fields as written, and its task items whose files the branch holds, in the order of its list,
    each once at its first place, with the task item it sits in, the nearest around it whose file is there, None at the
    top; and each of those tasks read."""

    file: Read
    project: str | None
    kept: list[str]
    items: list[tuple[str, str | None]]
    tasks: dict[str, Task]


def shown(problems: Iterable[tuple[int, str]]) -> str:
    return "; ".join(f"line {line}, {words}" for line, words in problems)


def read_file(kind: str, path: str, data: bytes | None) -> Read:
    if data is None:
        raise BadFile(kind, path, "git gives no content of it")
    why = tasks.why_no_text(data)
    if why is not None:
        raise BadFile(kind, path, f"it is no text: {why}")
    text = data.decode()
    header = tasks.parse_header(text)
    body = text.split("\n")[header.body :]
    found = issues.title_line(text, header)
    named = found[1] if found is not None and found[1] else path.rpartition("/")[2].removesuffix(EPIC if kind == "epic" else TASK)
    try:
        title = issues.title_value(named)
    except common.Malformed as error:
        raise BadFile(kind, path, str(error)) from error
    return Read(path, text, header, body, Markdown(body), None if found is None else found[0] - header.body, title)


def kept_lines(file: Read, left_out: Iterable[str]) -> list[str]:
    """The lines of each field of the file's header but those left out, as written, in their order."""
    rows = file.text.split("\n")
    skipped = set(left_out)
    return [row for held in file.header.fields if held.key not in skipped for row in rows[held.line - 1 : held.line + (len(held.items or ()) if held.block else 0)]]


def read_task(path: str, data: bytes | None) -> Task:
    """Rule 123: a task file of an epic, refused with BadFile when its header cannot be read or names no state of
    a task."""
    file = read_file("task", path, data)
    header = file.header
    if not header.ok:
        raise BadFile("task", path, shown(tasks.header_problems(header, "a task file")))
    state = header.get("state")
    if state is None or not state.values():
        raise BadFile("task", path, "line 1, the header has no state")
    if state.items is not None:
        raise BadFile("task", path, f"line {state.line}, state takes one value")
    if state.value not in TASK_STATES:
        raise BadFile("task", path, f'line {state.line}, "{state.value}" is no state; a state is one of {", ".join(TASK_STATES)}')
    waits = header.get("waits-for")
    return Task(file, state.value, [raw for _, raw in waits.values()] if waits is not None else [], kept_lines(file, ("waits-for", *WRITTEN)))


def epics_of(clone: Path, head: str, start: str | None = None) -> tuple[list[Epic], list[str]]:
    """Rule 123: the epic files that a branch of the clone adds, those at its head that its merge base start does not
    hold, in the order of their paths, each with its tasks; and the paths of the epic files at its head that stand on
    its base already, which no review brings in. An epic is a file whose name ends in .epic.md, and its tasks are the
    task files, ending in .task.md, that the items of its lists begin with a link to, read from the epic's own folder:
    the epic decides, so an epic the branch adds brings in its tasks wherever they stand, and one of the base brings in
    none, though the branch adds a task to it. A plain file alone counts; a link or a submodule is none. Without a
    merge base every epic is the branch's. Refused with BadFile for an epic the branch adds, or a task file of one,
    that cannot be read."""
    entries = git.tree_items(clone, head)
    paths = [path for path, (mode, _, _) in entries.items() if mode in git.PLAIN_MODES and path.endswith((EPIC, TASK))]
    data = dict(zip(paths, git.read_blobs(clone, [entries[path][2] for path in paths]), strict=True))
    epics = sorted(path for path in paths if path.endswith(EPIC))
    standing = [path for path, held in git.files_at(clone, start, epics).items() if held is not None] if start is not None else []
    read: dict[str, Task] = {}
    found = []
    for path in [path for path in epics if path not in standing]:
        file = read_file("epic", path, data[path])
        header = file.header
        if header.unclosed or header.crlf or header.problems:
            raise BadFile("epic", path, shown(tasks.header_problems(header, "an epic file")))
        project = header.get("project")
        named = None
        if project is not None:
            value = project.value or ""
            if project.items is not None or not PROJECT_NAME.fullmatch(value) or len(value) > PROJECT_LENGTH:
                written = ", ".join(project.items) if project.items is not None else value
                raise BadFile("epic", path, f'line {project.line}, "{written}" is no project name: lowercase letters and digits in words joined by single hyphens')
            named = value
        at_line: dict[int, str] = {}
        firsts: list[tuple[str, list[int]]] = []
        for line, raw, around in file.markdown.task_links():
            target = link_target(path, raw)
            task = None if target is None else target[0]
            if task is None or not task.endswith(TASK):
                continue
            if task not in at_line.values():
                firsts.append((task, around))
            at_line[line] = task
        items: list[tuple[str, str | None]] = []
        for task, around in firsts:
            if task not in data:
                continue
            if task not in read:
                read[task] = read_task(task, data[task])
            items.append((task, next((at_line[line] for line in around if line in at_line and at_line[line] in data), None)))
        found.append(Epic(file, named, kept_lines(file, ("project", *WRITTEN)), items, {task: read[task] for task, _ in items}))
    return found, standing


def authors_of(clone: Path, head: str, paths: Sequence[str]) -> dict[str, tuple[str, int]]:
    """Rule 123: who added each file first on a branch, and when: the author and the author time of the earliest
    commit of the head's history that added it, merges left out. A file that only a merge brought in has none."""
    found: dict[str, tuple[str, int]] = {}
    if paths:
        for _, author, when, _, changes in git.file_log(clone, head, list(paths)):
            for status, path in changes:
                if status == "A":
                    found[path] = (author, when)
    return found


@dataclass(frozen=True)
class Planned:
    """A review the migration brings into the state repository, rule 123: its source, its name there, its product and
    how the product was found, the remote and URL that fitted the product's origin, None when the map gave it."""

    source: Source
    name: str
    product: str
    found: dict | None


@dataclass(frozen=True)
class NewIssue:
    """An issue the migration makes of an epic or a task file of an open review's branch, rule 123: its name, the
    file's path, the review's name of before and its clone and number, the epic it is of, its title, state, product, children and blocked-by,
    the bytes of its file, who added the file first and when, None when no commit did, and the links of its text that
    stay as written and the waits-for entries that name no task of the epic, each as written."""

    name: str
    path: str
    review: str
    of: tuple[Path, int]
    epic: str
    title: str
    state: str
    product: str
    children: list[str]
    blocked: list[str]
    data: bytes
    author: str | None
    when: int | None
    listed: list[str]
    left_out: list[str]


@dataclass(frozen=True)
class NewProject:
    """A project the migration makes or finds for a project name of format 7, rule 123: the name as written, the
    project's name, whether it is made, and for one made its product and state; the reviews it names in the order they
    were opened, and the issues of the epics that name it."""

    key: str
    name: str
    made: bool
    product: str
    state: str
    reviews: list[str]
    issues: list[str]


@dataclass(frozen=True)
class Plan:
    """What phase 1 of rule 123 read: the reviews to bring in, those copied before, found by their opening commits,
    each with its name in the state repository, the projects to make or to add to, the epics of the open reviews and
    the issues made of them, and every refusal; with every review of the clones in their order, the snapshot of main
    the plan was made on, and the epic files that stand on the base of each open review's branch, by its clone and
    number."""

    reviews: list[Planned]
    copied: list[tuple[Source, str]]
    projects: list[NewProject]
    epics: list[Epic]
    refused: list[str]
    issues: list[NewIssue]
    order: list[Source]
    snapshot: store.Snapshot
    standing: dict[tuple[Path, int], list[str]]


def openings_of[K](git_dir: Path, tips: Mapping[K, str]) -> dict[K, str]:
    """The opening commit of each chain, by the key its tip is given under: the commit its first parents lead back
    to."""
    chains = git.chains(git_dir, list(dict.fromkeys(tips.values())))
    found = {}
    for key, tip in tips.items():
        sha = tip
        while (parent := chains[sha][0]) is not None:
            sha = parent.split(" ")[0]
        found[key] = sha
    return found


def letters(repo: str) -> str:
    """Rule 115: the letters of a migrated review's id, its repo's name casefolded and without every character
    outside a to z, or r when none is left."""
    return "".join(char for char in repo.casefold() if "a" <= char <= "z") or "r"


def opened_at(record: dict) -> float:
    try:
        return datetime.fromisoformat(record["opened"]).timestamp()
    except (KeyError, TypeError, ValueError):
        return float("inf")


def lacking(record: dict) -> list[str]:
    """The fields of a record of format 7 that the migration reads and the record lacks or holds in another form: its
    reviewers, branch, base and state, and the span a finished review recorded."""
    wanted = {"reviewers": list, "branch": str, "base": str, "state": str}
    missing = [key for key, kind in wanted.items() if not isinstance(record.get(key), kind)]
    state = record.get("state")
    return missing + [key for key in (review.FINISHED_SPAN.get(state, ()) if isinstance(state, str) else ()) if key not in record]


def sources_of(clone: Path) -> tuple[list[tuple[Source, str | None]], list[str]]:
    """Phase 1 of rule 123, reading only: every review the clone keeps under refs/coduck/N, in the order of the
    numbers, with the tip of its ref, its opening commit, its record and the title its opening commit's record holds,
    None where it holds none; a numbered ref that holds no review.json is no review. A record in another format than
    7, which phase 0 leaves none of, is refused, and so is one that lacks what the migration reads in it."""
    tips = numbers_by_place(clone)[0]
    blobs = git.read_blobs(clone, [f"{tip}:review.json" for tip in tips.values()])
    held = {number: data for number, data in zip(tips, blobs, strict=True) if data is not None}
    openings = openings_of(clone, {number: tips[number] for number in held})
    opened = dict(zip(held, git.read_blobs(clone, [f"{openings[number]}:review.json" for number in held]), strict=True))
    repo = repo_name(clone)
    found: list[tuple[Source, str | None]] = []
    refused = []
    for number, data in held.items():
        record = issues.record_object(data)
        if record is None or record.get("format") != SEVEN:
            refused.append(f"review {repo}/{number} is in no format that comes into the state repository: only format 7 does")
            continue
        missing = lacking(record)
        if missing:
            refused.append(f"review {repo}/{number} holds a record without the {issues.joined(missing)} that format 7 gives every review")
            continue
        first = issues.record_object(opened[number])
        title = None if first is None else first.get("title")
        found.append((Source(clone, repo, number, tips[number], openings[number], record), title if isinstance(title, str) else None))
    return found, refused


def plan(clones: Sequence[Path], mapped: Mapping[str, str], current: store.Snapshot) -> Plan:
    """Phase 1 of rule 123, reading only, on the snapshot of main given: every review of the clones, as sources_of reads
    them, and what the migration makes of each. A review whose opening commit opens a review of the state repository
    was copied before. Every other review gets its name, rule 115, and its product: the one product whose origin fits
    a remote of its clone, recorded with that remote, else the map's product for its project name, else the map's *.
    The epics that the branch of each open review adds become issues, and each project name a review carries, or
    an epic names, becomes a project or is the one project of the state repository whose words it is; the projects go
    in the order their earliest reviews were opened, those of one review in the order they were met, and name their
    reviews in the order those were opened. Refused, each in its own words: a review in no format it knows or whose
    record lacks what the migration reads, one that gets no product, two reviews of one opening commit, two that get
    one name, a name that the state repository holds with another opening commit, a project name whose words two
    projects there have or that names a project that cannot be changed, an epic that names no project of a review
    that has none, an epic or task file that cannot be read, and one whose issue would not read as written."""
    cat = issues.change_catalog(current)
    where = store.repository()
    held: dict[str, str] = {}
    if where is not None and current.reviews:
        kinds = git.read_objects(where, list(current.reviews.values()))
        held = openings_of(where, {name: tip for (name, tip), found in zip(current.reviews.items(), kinds, strict=True) if found is not None and found[0] == "commit"})
    copied_as = {opening: name for name, opening in held.items()}
    refused: list[str] = []
    read: list[tuple[Source, str | None]] = []
    for clone in clones:
        found, said = sources_of(clone)
        read += found
        refused += said
    order = [source for source, _ in read]
    first_of: dict[str, Source] = {}
    for source in order:
        first = first_of.setdefault(source.opening, source)
        if first is not source:
            refused.append(f"reviews {first.address} and {source.address} are one review, opened by the commit {source.opening}: delete the ref of the one not to keep and migrate again")
    copied = [(source, copied_as[source.opening]) for source in order if source.opening in copied_as]
    fits: dict[Path, list[tuple[str, str, str]]] = {}
    named: dict[str, Source] = {}
    planned: list[Planned] = []
    for source, title in read:
        if source.opening in copied_as:
            continue
        if title is None:
            refused.append(f"review {source.address} opens with a record that holds no title, which its name is made of")
            continue
        name = issues.name_for(f"{letters(source.repo)}{source.number}", title)
        if name in named:
            refused.append(f"reviews {named[name].address} and {source.address} would both be named {name}")
        elif name in current.reviews:
            refused.append(f"review {source.address} would be named {name}, which a review of the state repository opened by another commit holds")
        named.setdefault(name, source)
        if source.clone not in fits:
            fits[source.clone] = issues.products_for(cat, review.remotes_of(source.clone))
        products = issues.unique(product for product, _, _ in fits[source.clone])
        if len(products) == 1:
            _, remote, url = fits[source.clone][0]
            planned.append(Planned(source, name, products[0], {"remote": remote, "url": url}))
            continue
        key = source.record.get("project")
        product = (mapped.get(key) if isinstance(key, str) else None) or mapped.get("*")
        if product is None:
            why = NONE_FITS if not products else f"{issues.joined(products)} {'both' if len(products) == 2 else 'all'} have an origin that is a remote of its clone"
            refused.append(f"review {source.address} gets no product: {why}, and the map names none for it")
            continue
        planned.append(Planned(source, name, product, None))
    rank = {(planned.source.clone, planned.source.number): (opened_at(planned.source.record), n) for n, planned in enumerate(planned)}
    carried: dict[str, list[Planned]] = {}
    for one in planned:
        key = one.source.record.get("project")
        if isinstance(key, str):
            carried.setdefault(key, []).append(one)
    epics, made, epics_named = [], [], {}
    standing: dict[tuple[Path, int], list[str]] = {}
    taken = set(cat.taken["issue"])
    for one in planned:
        source = one.source
        between = review.live_span(source.clone, source.record) if source.record["state"] == "open" else review.Span(None, None)
        if between.head is None:
            continue
        head = between.head
        try:
            found_epics, standing[(source.clone, source.number)] = epics_of(source.clone, head, between.start)
        except BadFile as error:
            refused.append(f"the {error.kind} file {error.path} of review {source.address} cannot be read: {error.why}")
            continue
        for epic in found_epics:
            key = epic.project or source.record.get("project")
            if not isinstance(key, str):
                refused.append(f"the epic file {epic.file.path} of review {source.address} names no project, and neither does the review, so its issue would be in no project: give the epic a project in its header and migrate again")
                continue
            epics_named.setdefault(key, []).append((one, epic))
        epics += found_epics
        issued, said = issues_of(one, found_epics, head, taken)
        made += issued
        refused += said
    if made:
        try:
            issues.writable(cat, "issue")
        except common.Refused as error:
            refused.append(str(error))
    epic_issues: dict[str, list[str]] = {}
    by_epic = {(*issue.of, issue.path): issue.name for issue in made}
    for key, pairs in epics_named.items():
        epic_issues[key] = [by_epic[(one.source.clone, one.source.number, epic.file.path)] for one, epic in pairs]
    keys = sorted(dict.fromkeys([*carried, *epics_named]), key=lambda key: min(rank[(one.source.clone, one.source.number)] for one in [*carried.get(key, []), *(one for one, _ in epics_named.get(key, []))]))
    projects: list[NewProject] = []
    taken_projects = set(cat.taken["project"])
    for key in keys:
        reviews = sorted(carried.get(key, []), key=lambda one: rank[(one.source.clone, one.source.number)])
        names = [one.name for one in reviews]
        who = [one.source.address for one, _ in epics_named.get(key, [])] if not reviews else [one.source.address for one in reviews]
        of = f"review {issues.joined(who)}" if len(who) == 1 else f"reviews {issues.joined(who)}"
        matches = sorted((name for name in cat.things["project"] if issues.words_of(name) == key), key=issues.order)
        if len(matches) > 1:
            refused.append(f"the project name {key} of {of} is the words of {issues.joined(matches)}, so it names no one project of the state repository")
        elif matches:
            thing = cat.things["project"][matches[0]]
            if not thing.usable:
                refused.append(f"the project name {key} of {of} is the words of project {thing.name}, which cannot be changed while its header cannot be read: {thing.problems[0].shown()}")
            projects.append(NewProject(key, thing.name, False, thing.value("product") or "", thing.value("state") or "", names, epic_issues.get(key, [])))
        else:
            earliest = reviews[0] if reviews else epics_named[key][0][0]
            name = issues.name_for(issues.next_id(taken_projects), key)
            taken_projects.add(name)
            state = "open" if key in epics_named or any(one.source.record["state"] == "open" for one in reviews) else "closed"
            projects.append(NewProject(key, name, True, earliest.product, state, names, epic_issues.get(key, [])))
    if any(project.made for project in projects):
        try:
            issues.writable(cat, "project")
        except common.Refused as error:
            refused.append(str(error))
    return Plan(planned, copied, projects, epics, refused, made, order, current, standing)


def issues_of(one: Planned, epics: Sequence[Epic], head: str, taken: set[str]) -> tuple[list[NewIssue], list[str]]:
    """Rule 123: the issues of the epics of a review's branch, each epic first and then its tasks in the order of
    its list, a task once though two epics name it, each taking the next id of issues, and taken gaining their names.
    An epic's issue has the review's product, the state todo while one of its tasks is open or it has none, and
    complete when all are closed, and its items at the top as children; a task's has its state, its items as
    children, its waits-for as blocked-by where they name tasks of the epic, and every other field of its header as
    written. Each text keeps its links, but that one to the epic or a task becomes the issue's file. Each file is read
    as the catalog reads an issue, and refused, in words, where it would not be usable or would give another title."""
    names: dict[str, str] = {}
    files: list[tuple[str, Read, list[str], list[str], str, list[str], list[str], Epic]] = []
    for epic in epics:
        for path, file in [(epic.file.path, epic.file), *((task, epic.tasks[task].file) for task, _ in epic.items)]:
            if path in names:
                continue
            names[path] = issues.name_for(issues.next_id(taken), file.title)
            taken.add(names[path])
            if path == epic.file.path:
                states = [epic.tasks[task].state for task, _ in epic.items]
                state = "complete" if states and all(held in CLOSED for held in states) else "todo"
                children = [task for task, parent in epic.items if parent is None]
                files.append((path, file, epic.kept, children, state, [], [], epic))
            else:
                task = epic.tasks[path]
                blocked, left_out = [], []
                for raw in task.waits:
                    target = repo_path(path, raw)
                    if target is not None and target in epic.tasks:
                        blocked.append(target)
                    else:
                        left_out.append(raw)
                children = [inner for inner, parent in epic.items if parent == path]
                files.append((path, file, task.kept, children, task.state, issues.unique(blocked), left_out, epic))
    authors = authors_of(one.source.clone, head, list(names))
    made, refused = [], []
    for path, file, kept, children, state, blocked, left_out, epic in files:
        child_names, blocked_names = [names[child] for child in children], [names[target] for target in blocked]
        header = [*tasks.field_lines("product", one.product), *tasks.field_lines("state", state), *kept, *tasks.field_lines("children", child_names), *tasks.field_lines("blocked-by", blocked_names)]
        data, listed = issue_file(file, header, names)
        read = issues.read_thing("issue", names[path], f"issues/{names[path]}.md", store.Entry("100644", "blob", ""), data)
        if not read.usable or read.title != file.title:
            why = read.problems[0].shown() if read.problems else f"its title would read as {read.title}"
            refused.append(f"the {'epic' if path == epic.file.path else 'task'} file {path} of review {one.source.address} cannot become an issue: {why}")
        author, when = authors.get(path, (None, None))
        made.append(NewIssue(names[path], path, one.source.address, (one.source.clone, one.source.number), epic.file.path, file.title, state, one.product, child_names, blocked_names, data, author, when, listed, left_out))
    return made, refused


def issue_file(file: Read, header: Sequence[str], names: Mapping[str, str]) -> tuple[bytes, list[str]]:
    """Rule 123: the file of an issue made of an epic or a task file, and the links of its text that stay as
    written, each once, in the order of the text: the header of the lines given, then the title as a heading of level
    one and the text below it, after what stood above the title. A link outside code whose target, read from the file's
    own folder and without its anchor, is a file of names becomes that issue's file name with the anchor kept; every
    other relative link stays as written."""
    rows = list(file.body)
    listed: list[str] = []
    edits = []
    for site in file.markdown.sites:
        target = None if site.line == file.title_at else link_target(file.path, site.raw)
        if target is None:
            continue
        path, anchor = target
        if path is not None and path in names:
            edits.append((site, f"{names[path]}.md" + ("" if anchor is None else f"#{anchor}")))
        elif site.raw not in listed:
            listed.append(site.raw)
    for site, written in reversed(edits):
        row = rows[site.line]
        rows[site.line] = row[: site.start] + written + row[site.end :]
    above, below = ([], rows) if file.title_at is None else (rows[: file.title_at], rows[file.title_at + 1 :])
    top, rest = "\n".join(above), "\n".join(below)
    text = (top.strip("\n") + "\n\n" if top.strip() else "") + issues.heading(file.title) + "\n" + ("\n" + rest.strip("\n") + "\n" if rest.strip() else "")
    return (f"{tasks.FENCE}\n" + "".join(f"{line}\n" for line in header) + f"{tasks.FENCE}\n" + text).encode(), listed


@dataclass(frozen=True)
class Built:
    """What phase 2 of rule 123 wrote into the state repository, objects alone: the plan, the commit of the step to
    format 8 of each review by its name, and the last commit of the chain on main, None when main gains nothing."""

    plan: Plan
    tips: dict[str, str]
    chain: str | None


def build(plan: Plan) -> Built:
    """Phase 2 of rule 123: writes objects into the state repository and moves no ref. It fetches from each clone the
    objects of the refs of the reviews to bring in, storing no ref, makes on the tip of each review the commit of the
    step to format 8, migrate by coduck, for neither side, which changes review.json alone and names the span its clone
    gives, and makes the commits on main as one chain on the commit main pointed at when the plan read it. Refused
    when a review's ref no longer reaches the commit the plan read, as when it was rewound meanwhile."""
    where = store.path()
    wanted: dict[Path, list[str]] = {}
    for planned in plan.reviews:
        wanted.setdefault(planned.source.clone, []).append(f"{CLONE_REFS}{planned.source.number}")
    for clone, refs in wanted.items():
        git.fetch_objects(where, clone, refs)
    records = {planned.name: to_8(planned.source, planned.name, planned.product, planned.found) for planned in plan.reviews}
    tips = {}
    for planned in plan.reviews:
        source = planned.source
        if git.object_type(where, source.tip) != "commit":
            raise common.Refused(f"review {source.address} changed in its clone while it was copied; run coduck state migrate again")
        place = review.Place(where, review.ref(planned.name), f"review {planned.name}", source.clone)
        tips[planned.name] = review.commit_change(place, review.snapshot(where, source.tip), {"review.json": records[planned.name]}, review.MIGRATE, MIGRATOR)
    return Built(plan, tips, chained(plan, tips, records))


def chained(plan: Plan, tips: Mapping[str, str], records: Mapping[str, bytes]) -> str | None:
    """Phase 2 of rule 123: the commits on main, objects alone, as one chain: for each issue a commit of its
    own, create issue NAME, whose author is the one who added its file first, at that time, committed by coduck; for
    each project made one, create project NAME, by coduck; and for each project found one that adds the reviews and the
    epics' issues it gains, which reads the reviews as the transaction leaves them. None records a side. Answers the
    last commit, None when main gains nothing."""
    where = store.path()
    current = plan.snapshot
    news = [project for project in plan.projects if project.made]
    found = [project for project in plan.projects if not project.made]
    if not plan.issues and not plan.projects:
        return None
    if current.commit is None:
        raise common.Refused(f"the state repository {where} has no main to write issues and projects on")
    parent: str = current.commit
    entries, files = dict(current.entries), dict(current.files)

    def created(path: str, data: bytes, subject: str, author: str | None = None, when: int | None = None) -> None:
        nonlocal parent
        tree = store.written_tree(where, parent, {path: data})
        parent = git.commit_tree(where, tree, [parent], store.message(subject, MIGRATOR), MIGRATOR.name, author, when)
        entries[path] = store.Entry("100644", "blob", git.hash_blob(where, data))
        files[path] = data

    for issue in plan.issues:
        created(f"issues/{issue.name}.md", issue.data, f"create issue {issue.name}", issue.author, issue.when)
    for project in news:
        fields = [("product", project.product), ("state", project.state), ("issues", project.issues), ("reviews", project.reviews)]
        created(f"projects/{project.name}.md", issues.new_file(fields, project.key, ""), f"create project {project.name}")
    # The catalog reads format 9 alone, which the step to format 9 brings these reviews to before the run ends.
    readable = {name: review.dump(to_9(json.loads(data), review.Span(None, None))) for name, data in records.items()}
    seen = store.Snapshot(parent, entries, files, current.folders, reviews=current.reviews | dict(tips), records=current.records | readable)
    for project in found:
        done = store.applied(seen, [issues.add_items_change("project", project.name, held, items) for held, items in (("reviews", project.reviews), ("issues", project.issues)) if items])
        if done.changed:
            parent = git.commit_tree(where, store.written_tree(where, parent, done.files), [parent], store.message(done.subject, MIGRATOR), MIGRATOR.name)
            seen = replace(seen, commit=parent, files=seen.files | done.files, derived={})
    return None if parent == current.commit else parent


def commit(built: Built) -> None:
    """Phase 3 of rule 123: one transaction of the state repository, all or nothing, that creates the ref of every
    review brought in and moves main from the commit the plan read to the last commit of its chain, or, when main
    gains nothing, holds only while main is still that commit; raises git's error when it fails."""
    plan = built.plan
    lines = [f"create {review.ref(name)} {tip}" for name, tip in built.tips.items()]
    lines.append(f"update {store.MAIN} {built.chain} {plan.snapshot.commit}" if built.chain is not None else f"verify {store.MAIN} {plan.snapshot.commit}")
    git.transaction(store.path(), lines)


def moved_meanwhile(plan: Plan) -> bool:
    """Whether main or the review refs of the state repository moved since the plan read them."""
    where = store.path()
    held = store.reviews_of(where)
    return git.ref_commit(where, store.MAIN) != plan.snapshot.commit or any(planned.name in held for planned in plan.reviews)


def parents_of(git_dir: Path, commit: str) -> list[str]:
    (found,) = git.read_objects(git_dir, [commit])
    if found is None or found[0] != "commit":
        return []
    return [line.removeprefix("parent ") for line in found[1].partition(b"\n\n")[0].decode(errors="replace").split("\n") if line.startswith("parent ")]


def review_problems(where: Path, current: store.Snapshot, planned: Planned) -> list[str]:
    """Rule 123, what phase 4 checks of each review brought in: its ref in the state repository holds one commit on top
    of the commit copied, which changes review.json alone, keeps every other blob as copied and starts at the opening
    commit copied; and its record reads as the commands read it and holds the planned product, clone, formerly and
    found, and every other field of the record copied but format, repo and project."""
    source, name = planned.source, planned.name
    said = f"review {source.address}, copied to {name},"
    tip = current.reviews.get(name)
    if tip is None:
        return [f"{said} has no ref in the state repository"]
    if parents_of(where, tip) != [source.tip]:
        return [f"{said} holds no commit there whose one parent is the commit copied, {source.tip}"]
    problems = []
    changed = git.changed_paths(where, source.tip, tip)
    if changed != [("M", "review.json")]:
        problems.append(f"{said} changes {', '.join(path for _, path in changed) or 'nothing'} in its commit of format 8, where only review.json may change")
    before, after = git.list_tree(where, source.tip), git.list_tree(where, tip)
    differ = sorted(path for path in before.keys() | after.keys() if path != "review.json" and before.get(path) != after.get(path))
    if differ:
        problems.append(f"{said} holds other files than were copied: {', '.join(differ)}")
    if openings_of(where, {name: tip})[name] != source.opening:
        problems.append(f"{said} does not start at the opening commit copied, {source.opening}")
    record = issues.record_object(git.read_blobs(where, [f"{tip}:review.json"])[0])
    if record is None or issues.stated_format(record) != EIGHT:
        return [*problems, f"{said} holds no record of format {EIGHT} there"]
    planned_record = {key: value for key, value in source.record.items() if key not in ("format", "repo", "project")}
    planned_record |= {"format": EIGHT, "product": planned.product, "clone": str(source.clone), "formerly": source.address} | ({} if planned.found is None else {"found": planned.found})
    wrong = sorted(key for key in record.keys() | planned_record.keys() if record.get(key) != planned_record.get(key))
    if wrong:
        problems.append(f"{said} holds a record whose {issues.joined(wrong)} {'is' if len(wrong) == 1 else 'are'} not as planned")
    return problems


def thing_problems(cat: issues.Catalog, current: store.Snapshot, plan: Plan) -> list[str]:
    """Rule 123, what phase 4 checks of main: each issue made is on main as it was written, with the planned title, state, product,
    children and blocked-by; each project made has its planned title, product, state, reviews and issues; each project
    found names the reviews and issues it gained."""
    problems = []
    for issue in plan.issues:
        said = f"issue {issue.name}, made of {issue.path} of review {issue.review},"
        thing = cat.things["issue"].get(issue.name)
        if current.files.get(f"issues/{issue.name}.md") != issue.data or thing is None or not thing.usable:
            problems.append(f"{said} is not on main of the state repository as it was written")
            continue
        held = {"title": thing.title, "state": thing.value("state"), "product": thing.value("product"), "children": thing.items("children"), "blocked-by": thing.items("blocked-by")}
        wrong = [key for key, value in (("title", issue.title), ("state", issue.state), ("product", issue.product), ("children", issue.children), ("blocked-by", issue.blocked)) if held[key] != value]
        if wrong:
            problems.append(f"{said} holds another {issues.joined(wrong)} than planned")
    for project in plan.projects:
        thing = cat.things["project"].get(project.name)
        if thing is None or not thing.usable:
            problems.append(f"project {project.name} is not on main of the state repository as it was written")
        elif project.made:
            held = {"title": thing.title, "product": thing.value("product"), "state": thing.value("state"), "reviews": thing.items("reviews"), "issues": thing.items("issues")}
            wrong = [key for key, value in (("title", project.key), ("product", project.product), ("state", project.state), ("reviews", project.reviews), ("issues", project.issues)) if held[key] != value]
            if wrong:
                problems.append(f"project {project.name} holds another {issues.joined(wrong)} than planned")
        elif not set(project.reviews) <= set(thing.items("reviews")) or not set(project.issues) <= set(thing.items("issues")):
            problems.append(f"project {project.name} does not name every review and issue the migration added to it")
    return problems


def checked(plan: Plan) -> list[str]:
    """Phase 4 of rule 123: what does not hold of what phase 3 wrote, read back from the state repository, empty
    when all holds: each review's ref, commit, files and record; each issue and project on main; and the counts of
    the reviews copied, per clone, against those planned."""
    where = store.path()
    current = store.read()
    problems = []
    planned_in: dict[Path, int] = {}
    copied_in: dict[Path, int] = {}
    for planned in plan.reviews:
        clone = planned.source.clone
        planned_in[clone] = planned_in.get(clone, 0) + 1
        found = review_problems(where, current, planned)
        problems += found
        if not found:
            copied_in[clone] = copied_in.get(clone, 0) + 1
    for clone, count in planned_in.items():
        if copied_in.get(clone, 0) != count:
            copied = copied_in.get(clone, 0)
            problems.append(f"the clone {clone} has {counted(count, 'review')} to copy, and {copied} of them {'is' if copied == 1 else 'are'} copied as planned")
    return problems + thing_problems(issues.change_catalog(current), current, plan)


def changed_after_copy(source: Source, name: str) -> str:
    return f"review {source.address} changed in its clone after it was copied to {name}; nothing of it was removed there"


def removed_from(clone: Path, wanted: Sequence[tuple[Source, str]]) -> tuple[list[tuple[Source, str]], list[Source]]:
    """Phase 5 of rule 123 in one clone: one transaction that deletes the ref of each review given while it still holds
    the commit that was copied, made again when another writer moved one of them meanwhile. Answers the reviews it
    left, each with why, a ref that moved since the copy and every ref of a transaction git refused, and those whose
    refs it deleted; a ref that is gone already is neither."""
    failure = None
    left: list[tuple[Source, str]] = []
    doomed: list[Source] = []
    for _ in range(common.ATTEMPTS):
        now = git.refs(clone, CLONE_REFS)
        left = [(source, changed_after_copy(source, name)) for source, name in wanted if now.get(f"{CLONE_REFS}{source.number}") not in (None, source.tip)]
        doomed = [source for source, _ in wanted if now.get(f"{CLONE_REFS}{source.number}") == source.tip]
        if not doomed:
            return left, []
        try:
            git.transaction(clone, [f"delete {CLONE_REFS}{source.number} {source.tip}" for source in doomed])
            return left, doomed
        except git.GitError as error:
            failure = error
        if git.refs(clone, CLONE_REFS) == now:
            break
        common.pause()
    return [*left, *((source, f"could not remove review {source.address} from its clone {clone}: {failure}") for source in doomed)], []


def leave(plan: Plan) -> tuple[list[tuple[Source, str]], set[tuple[Path, int]]]:
    """Phase 5 of rule 123: takes the reviews the state repository now holds out of their clones, per clone in one
    transaction of deletions, each conditioned on the commit that was copied; a review copied before is taken out when
    its ref holds a commit that its copy in the state repository holds below its tip. Answers the reviews it left in
    their clones, each with why, in the order of the reviews, and the clone and number of each review whose ref it
    deleted."""
    where = store.path()
    held = store.reviews_of(where) if plan.copied else {}
    left: list[tuple[Source, str]] = []
    by_clone: dict[Path, list[tuple[Source, str]]] = {}
    for planned in plan.reviews:
        by_clone.setdefault(planned.source.clone, []).append((planned.source, planned.name))
    for source, name in plan.copied:
        tip = held.get(name)
        if tip is None:
            left.append((source, f"review {source.address} was copied to {name}, which the state repository no longer holds; nothing of it was removed from its clone"))
        elif tip == source.tip:
            left.append((source, f"review {source.address} is the review {name} of the state repository at the very commit of its clone, which was never brought to format 8 there; nothing of it was removed from its clone"))
        elif not git.is_ancestor(where, source.tip, tip):
            left.append((source, changed_after_copy(source, name)))
        else:
            by_clone.setdefault(source.clone, []).append((source, name))
    removed: set[tuple[Path, int]] = set()
    for clone, wanted in by_clone.items():
        stayed, deleted = removed_from(clone, wanted)
        left += stayed
        removed |= {(source.clone, source.number) for source in deleted}
    rank = {(source.clone, source.number): n for n, source in enumerate(plan.order)}
    return sorted(left, key=lambda pair: rank[(pair[0].clone, pair[0].number)]), removed


def counted(number: int, word: str) -> str:
    return f"{number} {word}" if number == 1 else f"{number} {word}s"


def said(plan: Plan, removed: set[tuple[Path, int]], stayed: bool) -> list[str]:
    """Rule 123: the lines of a run, a line per review in the order of the clones and their numbers, each review
    brought in followed by the issues made of its epics, the epics of its base that it brings in no issue of, and the
    links and waits-for of those issues that stay as written, a review copied before only when this run took it out of its clone; then a line per project made or added
    to, and the summary, or, with nothing brought in and no review that stayed in a clone, that every review is in."""
    lines = []
    planned = {(one.source.clone, one.source.number): one for one in plan.reviews}
    copied = {(source.clone, source.number): name for source, name in plan.copied}
    for source in plan.order:
        key = (source.clone, source.number)
        if key in planned:
            one = planned[key]
            made = [issue for issue in plan.issues if issue.of == key]
            lines.append(f"{source.address}: review {one.name}, product {one.product}")
            lines += [f"made issue {issue.name} from {issue.path} of {source.address}" for issue in made]
            lines += [f"the epic file {path} of review {source.address} stands on its base already, so no review brings it in" for path in plan.standing.get(key, [])]
            for issue in made:
                lines += [f"issue {issue.name} links to {target}, which is not in the state repository" for target in issue.listed]
                lines += [f"issue {issue.name} waits for {path}, which is no task of {issue.epic}; it is left out of blocked-by" for path in issue.left_out]
        elif key in removed:
            lines.append(f"{source.address}: review {copied[key]} was copied before; removed it from its clone")
    for project in plan.projects:
        if project.made:
            lines.append(f"made project {project.name}, {project.state}, " + (f"naming reviews {', '.join(project.reviews)}" if project.reviews else "naming no review"))
            continue
        if project.reviews:
            lines.append(f"added {'review' if len(project.reviews) == 1 else 'reviews'} {', '.join(project.reviews)} to project {project.name}")
        if project.issues:
            lines.append(f"added {'issue' if len(project.issues) == 1 else 'issues'} {', '.join(project.issues)} to project {project.name}")
    if plan.reviews:
        clones = {one.source.clone for one in plan.reviews}
        made_projects = sum(project.made for project in plan.projects)
        lines.append(f"moved {counted(len(plan.reviews), 'review')} of {counted(len(clones), 'clone')} into the state repository; made {counted(made_projects, 'project')} and {counted(len(plan.issues), 'issue')}")
    elif not stayed:
        lines.append(NOTHING_LEFT)
    return lines


def migrate(map_file: Path | None, cwd: Path | None = None) -> Report:
    """Rule 123: coduck state migrate, which brings every review that a clone still keeps into the state repository, the
    clones being those of the list of registered repos and the one cwd is in, the folder the command runs in by
    default. A map that cannot be read is refused before anything is written. Phase 0 brings every review of every clone to format 7 in
    place; a refusal there, said per clone, stops the run before anything is written into the state repository. Phase 1 plans by reading alone and stops at any refusal; phase 2
    writes objects alone; phase 3 writes the state repository in one transaction, and when main or a review ref moved
    meanwhile, plans and builds again on what they hold now; phase 4 checks what was written and, when anything does
    not hold, says so and touches no clone; phase 5 takes the reviews out of their clones. Then, unless anything was
    refused, the step to format 9 inside the state repository, rule 361 (in_store). Run again, it does what is left
    and no more. Answers the lines and the refusals."""
    lines: list[str] = []
    try:
        moved = moved_in(map_file, cwd, lines)
        if moved.refused:
            return moved
        lines = moved.lines
        return in_store(lines)
    except (common.Refused, git.GitError) as error:
        return Report(lines, [str(error)])


def moved_in(map_file: Path | None, cwd: Path | None, lines: list[str]) -> Report:
    products_map(map_file, issues.change_catalog(store.read()))
    left = move_state()
    if left is not None:
        lines.append(f"took over the registered repos and the drafts of {former_state_dir()}")
        lines += [f"left behind: {what}" for what in left]
    lines += [f"passed over {path}: git reads no repository there" for path in former_list() if not git.is_repository(path)]
    found = clones(cwd)
    refusals = []
    for clone in found:
        try:
            in_place(clone)
        except (common.Refused, git.GitError) as error:
            refusals.append(f"cannot migrate the reviews of {repo_name(clone)}: {error}")
    if refusals:
        return Report(lines, refusals)
    made: Plan | None = None
    failure: git.GitError | None = None
    for _ in range(common.ATTEMPTS):
        current = store.read()
        made = plan(found, products_map(map_file, issues.change_catalog(current)), current)
        if made.refused:
            return Report(lines, made.refused)
        if not made.reviews:
            failure = None
            break
        try:
            commit(build(made))
            failure = None
            break
        except git.GitError as error:
            failure = error
        if not moved_meanwhile(made):
            break
        common.pause()
    if made is None or failure is not None:
        return Report(lines, [f"could not write the reviews into the state repository {store.path()}: {failure}"])
    if made.reviews:
        problems = checked(made)
        if problems:
            return Report(lines + said(made, set(), True), [*problems, CHECKS_FAILED])
    kept, removed = leave(made)
    return Report(lines + said(made, removed, bool(kept)), [why for _, why in kept])


# The step to format 9, rule 361, which runs inside the state repository: the families of refs it fetches from the
# remote, each into INCOMING under the rest of its name, where the server's sync keeps what it fetched and nothing
# prunes it, and of which it keeps the copy of main and of every ref of the state repository under FETCHED.
NINE = 9
# Rule 600: the formats of comments the step brings on, and the one it brings them to.
COMMENTS_BEFORE = (1, 2)
COMMENTS_NOW = 3
INCOMING = "refs/incoming/"
FETCHED = "refs/fetched/"
PINS = "refs/coduck/pins/"
FAMILIES = ("refs/heads/", *store.REVIEW_PREFIXES, issues.COMMENTS, PINS)
# Every family by a pattern, so that one the remote lacks, main among them on a remote never pushed to, fails nothing.
REFSPECS = [f"+{prefix}*:{INCOMING}{prefix.removeprefix('refs/')}*" for prefix in FAMILIES]
# The hex digits of an action id, rule 380.
ACTION_DIGITS = 32
IN_FORMAT = "every review and every ref of comments of the state repository is in the format this version reads"
# The pins of a version before 1.5.0, rule 417: the file beside the state repository that the migration alone reads,
# and only while nothing but the migration wrote the pins.
PINS_FILE = "pins.json"
PINS_UNREADABLE = "the pins file {path} holds what this version cannot read, so no pin or star of it is brought into the state repository; it is left as it was"
PINS_IN = "the pins are in the state repository already, so the pins file {path} is left as it was and not read"


@dataclass(frozen=True)
class Older:
    """A ref of the state repository that the step to format 9 brings on, rules 361 and 600: the ref, the commit the
    plan read there, the path of the record it changes there, review.json of a review of format 8 or comments.json of
    comments of format 1 or 2, and that record."""

    ref: str
    tip: str
    path: str
    record: dict


def older_in(where: Path) -> list[Older]:
    """Step 2 of rule 361, reading alone: every review ref, of either family, whose record is in format 8, and, rule
    600, every comments ref whose comments.json is in format 1 or 2; a ref in any other format, or with no record to
    read, stays as it is."""
    reviews, comments = git.refs(where, *store.REVIEW_PREFIXES), git.refs(where, issues.COMMENTS)
    wanted = [(ref, tip, "review.json") for ref, tip in reviews.items()] + [(ref, tip, "comments.json") for ref, tip in comments.items()]
    found = git.read_blobs(where, [f"{tip}:{path}" for _, tip, path in wanted])
    older = []
    for (ref, tip, path), data in zip(wanted, found, strict=True):
        record = issues.record_object(data)
        if record is None:
            continue
        reviewed = path == "review.json" and issues.stated_format(record) == EIGHT
        if reviewed or (path == "comments.json" and type(record.get("format")) is int and record["format"] in COMMENTS_BEFORE):
            older.append(Older(ref, tip, path, record))
    return older


def recorded_before(record: dict, messages: Sequence[str]) -> review.Span:
    """Rule 361: the span a review of format 8 records in format 9, read in the state repository alone: a finished
    review's the span it recorded when it finished, and an open one's what the Head and Merge-Base trailers of the
    newest commit of its history name, the messages given newest first, where they name two different commits, taken
    unchecked; none where no commit does."""
    finished = review.FINISHED_SPAN.get(record.get("state"))
    if finished is not None:
        return review.Span(record.get(finished[0]), record.get(finished[1]))
    for message in messages:
        named = common.trailers(message)
        head, start = named.get("Head"), named.get("Merge-Base")
        if head and start and head != start:
            return review.Span(start, head)
    return review.Span(None, None)


def based(base: str, found: object, clone: object) -> dict:
    """Rules 356 and 361: the base of a record of format 8, a full ref, as format 9 records it. refs/heads/B is the
    local branch B. refs/remotes/R/B is B with baseRemote the URL of R: the record's found.url where R is the remote
    that found the product, else the URL, without credentials, of the remote R of the record's clone, where that clone
    is on this machine and has it, R being the longest name of its remotes that the ref starts with. With neither, it
    is what follows R's first component and no baseRemote, a local branch, which the user mends by coduck review set
    base."""
    remote, url = (found.get("remote"), found.get("url")) if isinstance(found, dict) else (None, None)
    remote = remote if isinstance(remote, str) else None
    if remote is not None and isinstance(url, str) and base.startswith(f"refs/remotes/{remote}/"):
        return {"base": names.base_name(base, remote), "baseRemote": url}
    urls: dict[str, str] = {}
    for name, address in remotes_here(clone) if base.startswith("refs/remotes/") else []:
        urls.setdefault(name, address)
    fits = sorted((name for name in urls if base.startswith(f"refs/remotes/{name}/")), key=len)
    if fits:
        return {"base": names.base_name(base, fits[-1]), "baseRemote": issues.without_secrets(urls[fits[-1]])}
    return {"base": names.base_name(base, remote)}


def remotes_here(clone: object) -> list[tuple[str, str]]:
    """The remotes of the clone a record of format 8 names, by name and URL, none where git reads no repository at its
    path on this machine."""
    path = Path(clone) if isinstance(clone, str) else None
    return review.remotes_of(path) if path is not None and git.is_repository(path) else []


def read_as_local(before: dict, after: dict) -> bool:
    """Rule 361: whether the step reads the base of a review, a remote's branch in format 8, as a local branch, since
    neither found nor a clone of this machine gave the remote's URL."""
    return isinstance(before.get("base"), str) and before["base"].startswith("refs/remotes/") and "baseRemote" not in after


def to_9(record: dict, span: review.Span) -> dict:
    """Format 9, rules 350 and 361: the record of a review of format 8 with the span given recorded after its base, and
    nothing that is a fact of one machine, every other field as it was and in its place: no clone, which this
    machine's registry keeps; found by its URL alone; the base as based reads it. No remote, which the author's first
    write sets."""
    found = record.get("found")
    made: dict = {}
    for key, value in record.items():
        if key == "format":
            made[key] = NINE
        elif key == "found":
            made |= {key: {"url": value["url"]}} if isinstance(value, dict) and "url" in value else {}
        elif key == "base":
            made |= based(value, found, record.get("clone")) | {"head": span.head, "mergeBase": span.start}
        elif key != "clone":
            made[key] = value
    return made


def raised(where: Path, older: Older, dates: tuple[str, str]) -> tuple[str, dict]:
    """Step 3 of rule 361, objects alone: the commit migrate by coduck on the ref's tip, for neither side, which
    changes its record alone, review.json in format 9 or comments.json in format 3, and is a function of the state
    repository alone, so that two copies of one state that migrate make the same commit: coduck its author and its
    committer, both its dates its parent's, its action id made of its parent's id, no Coduck trailer, and for a review
    the Head and Merge-Base trailers of the span its record now holds. Answers the commit and the record it holds."""
    if older.path == "review.json":
        span = recorded_before(older.record, [] if older.record.get("state") in review.FINISHED_SPAN else git.messages(where, older.tip))
        record, named = to_9(older.record, span), [("Head", span.head), ("Merge-Base", span.start)]
    else:
        record, named = older.record | {"format": COMMENTS_NOW}, []
    tree = git.tree_with(where, older.tip, {older.path: git.hash_blob(where, review.dump(record))})
    action = hashlib.sha256(f"{review.MIGRATE} {older.tip}".encode()).hexdigest()[:ACTION_DIGITS]
    message = common.commit_message(f"{review.MIGRATE} by {MIGRATOR.name}", {}, [*named, ("Action", action)])
    return git.commit_tree(where, tree, [older.tip], message, MIGRATOR.name, dates=dates), record


def at_remote(where: Path) -> dict[str, str]:
    """Step 1 of rule 361: fetches the state repository's remote by REFSPECS and answers main and every ref of the
    state repository's families that the remote holds, by its name there, with the commit it holds. The fetch starts
    from an empty INCOMING, so that a ref an earlier run fetched and the remote has lost since reads as lacking. A
    fetch that fails is refused with git's words, without the credentials of any URL in them (remote.unsecret)."""
    left = git.refs(where, INCOMING)
    if left:
        # A server's fetch moves these refs outside every lock, so a delete names no tip that it may have moved.
        git.transaction(where, [f"delete {ref}" for ref in left])
    try:
        git.fetch_refs(where, remote.REMOTE, REFSPECS)
    except git.GitError as error:
        raise common.Refused(f"could not fetch the remote of the state repository to compare it with this one: {remote.unsecret(str(error), git.own_config(where, remote.KEY))}") from None
    there = {f"refs/{ref.removeprefix(INCOMING)}": tip for ref, tip in git.refs(where, INCOMING).items()}
    return {ref: tip for ref, tip in there.items() if ref == store.MAIN or ref.startswith(FAMILIES[1:])}


def further_there(where: Path, tips: Mapping[str, str]) -> list[str]:
    """Rule 361: the refs this state repository holds whose step, as the server's sync reads it from the tips given
    (remote.steps_of, rule 368), is to take in: those the remote holds further, this machine having written nothing
    to them that the remote lacks. A ref new at the remote is none of them: the server's first turn takes it in, and
    the migration gives it no copy (copied)."""
    return [ref for ref, step in remote.steps_of(where, tips, {}).items() if step == model.TAKE_IN and ref in tips]


def taken_in(where: Path) -> list[str]:
    """Rule 361: takes in what the fetch saw the remote hold further than this state repository, as a turn of the
    server's sync does and by its code: each ref of further_there, main and every other ref of the sync beside those
    the step rewrites, is set with its copy to the commit the remote holds, under the write lock (actions.take_in,
    rule 387), as after another machine of the remote migrated first. Nothing is built again on what the remote holds,
    as a replay would with the appliers of this version on a ref of an older format, and nothing is pushed. Answers
    the refs whose commit here moved."""
    before = remote.listed(where)
    if not further_there(where, before):
        return []
    with actions.locked():
        before = remote.listed(where)
        taken = actions.take_in(further_there(where, before))
    now = git.read_anew(where, taken) if taken else {}
    return [ref for ref in taken if now.get(ref) != before.get(ref)]


def took(refs: Sequence[str]) -> list[str]:
    """Rule 361: the one line of what the step took in from the remote: main, the reviews and the refs of comments by
    their count, and the pins, each where one moved; no line where none did."""
    families = [actions.family(ref) for ref in refs]
    reviews, comments = families.count("review"), families.count("comments")
    parts = ["main"] * ("main" in families) + [counted(reviews, "review")] * (reviews > 0) + [f"{counted(comments, 'ref')} of comments"] * (comments > 0) + ["the pins"] * ("pins" in families)
    if not parts:
        return []
    listed = parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"
    return [f"took {listed} in from the remote of the state repository"]


# Rule 361: why a ref the step would rewrite is refused, by how its commit here stands to the one the remote holds.
DIFFERS = {
    model.AHEAD: "{ref} here holds commits that the remote lacks; start the server of the version that wrote them, so that it pushes them, or mend it by hand, then run coduck state migrate again",
    model.DIVERGED: "{ref} here and at the remote each hold commits that the other lacks; mend it by hand, then run coduck state migrate again",
    model.BEHIND: "{ref} at the remote holds commits that this state repository lacks, and they could not be taken in; mend it by hand, then run coduck state migrate again",
}


def differing(where: Path, older: Sequence[Older], there: Mapping[str, str]) -> list[str]:
    """Rule 361: why the step refuses, rewriting nothing: each ref it would rewrite that the remote holds at another
    commit than this state repository does after the taking in, in order, in the words of how the two stand: this one
    holds commits the remote lacks, which the server of the version that wrote them pushes; each holds commits the
    other lacks; or the remote holds commits that could not be taken in. One the remote lacks differs in nothing, and
    the first push makes it there."""
    apart = [one for one in sorted(older, key=lambda one: one.ref) if there.get(one.ref, one.tip) != one.tip]
    return [DIFFERS[model.relation(one.tip, there[one.ref], lambda ancestor, descendant: git.is_ancestor(where, ancestor, descendant))].format(ref=one.ref) for one in apart]


def copied(where: Path, there: Mapping[str, str]) -> None:
    """Rule 361: sets the copy of each ref the remote holds that this state repository holds too, under FETCHED, to the
    commit the remote holds, in one transaction. A ref the remote alone holds, as pins another instance made first,
    gets no copy, so that the sync takes it in as a ref new at the remote (rule 387), where a copy with no ref here
    would read as a ref a hand took away (rule 383)."""
    here = git.refs(where, *FAMILIES)
    kept = {ref: tip for ref, tip in there.items() if ref in here}
    if kept:
        git.transaction(where, [f"update {FETCHED}{ref.removeprefix('refs/')} {tip}" for ref, tip in kept.items()])


def registered(older: Sequence[Older]) -> None:
    """Rule 361: puts the clone each record of format 8 names into this machine's registry with the review's product,
    which no commit holds."""
    for one in older:
        if one.path == "review.json" and isinstance(one.record.get("clone"), str):
            registry.add(one.record["product"], Path(one.record["clone"]))


def problems_after(where: Path, made: Mapping[str, str]) -> list[str]:
    """Step 5 of rule 361: what does not hold of what step 4 wrote: each ref holds the commit made for it, and each
    review reads as the readers of this version read it."""
    now = {ref: git.ref_commit(where, ref) for ref in made}
    problems = [f"{ref} holds {now[ref] or 'nothing'} and not the commit the migration made, {commit}" for ref, commit in made.items() if now[ref] != commit]
    reviews = {name: commit for ref, commit in made.items() if (name := store.review_name(ref)) is not None}
    problems += [f"review {name} {found}" for name, found in review.records_of(where, reviews).items() if isinstance(found, str)]
    return problems


def pins_kept(path: Path) -> pins.Pins | None:
    """Rule 417, reading alone: what the pins file at path holds, as pins.pins_in reads the pins, None where there is
    none; refused where it holds what this version cannot read or anything else keeps it from being read, as a folder
    in its place or no permission."""
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError:
        raise common.Refused(PINS_UNREADABLE.format(path=path)) from None
    return pins.pins_in(data)


def pins_written(where: Path, kept: pins.Pins, path: Path) -> tuple[dict[str, int], list[str]]:
    """Rule 417: the content of the pins file at path as entries of the log, one for each pinned project, pinned view
    and star, in the file's order, each made and landing as a pin of the page does (rule 416): one set already writes
    nothing, and one its landing rule refuses is named with the refusal's words while the rest go on. A broken log
    refuses every write, so it stops them all. Answers how many of the projects, the views and the stars it wrote,
    each counted where the pins ref moved, and a line for each item it did not bring in."""
    wanted = [("project", f"pinned project {name}", "pin", {"project": name}) for name in kept.projects]
    wanted += [("view", f"pinned view {view['name']}", "pin", {"view": view["name"], "page": view["page"], "query": view["query"]}) for view in kept.views]
    wanted += [("star", f"star on {pins.STARRED[folder]} {name}", "star", {pins.STARRED[folder]: name}) for folder, starred in kept.stars.items() for name in starred]
    made = dict.fromkeys(("project", "view", "star"), 0)
    left = []
    for what, item, verb, inputs in wanted:
        before = git.ref_commit(where, pins.REF)
        try:
            pins.write(MIGRATOR, verb, inputs)
        except actions.Broken:
            raise
        except common.Refused as refused:
            left.append(f"the {item} of {path} is not brought in: {refused}")
            continue
        made[what] += git.ref_commit(where, pins.REF) != before
    return made, left


def pins_by_migration(where: Path) -> bool:
    """Rule 417: whether the pins ref holds nothing but what the migration wrote: there is none, or the migration is
    the writer of each of its commits, so that no person pinned, unpinned, starred or renamed anything yet, here or on
    another instance."""
    tip = git.ref_commit(where, pins.REF)
    if tip is None:
        return True
    written = [(author, common.trailers(message)) for _, author, message in git.authored(where, tip)]
    return all(common.Writer(author, named.get("Role"), named.get("Through")) == MIGRATOR for author, named in written)


def pinned(where: Path, lines: list[str]) -> Report:
    """Rule 417, the last part of the step to format 9: while nothing but the migration wrote the pins, brings the
    pins file beside the state repository in where it can be read, so that a run after one that stopped goes on where
    it stopped, names each item that does not land, and says how many of its pins and stars it wrote, or names a file
    this version cannot read; once a person wrote the pins, reads no file and says so where one is there; says nothing
    where there is none. The file is left as it was. Answers the lines given with its own, or with a refusal of the
    writes of the pins."""
    path = common.repository_dir() / PINS_FILE
    if not path.exists(follow_symlinks=False):
        return Report(lines, [])
    if not pins_by_migration(where):
        return Report([*lines, PINS_IN.format(path=path)], [])
    try:
        kept = pins_kept(path)
    except common.Refused:
        return Report([*lines, PINS_UNREADABLE.format(path=path)], [])
    if kept is None:
        return Report(lines, [])
    try:
        made, left = pins_written(where, kept, path)
    except (common.Refused, git.GitError) as error:
        return Report(lines, [str(error)])
    counts = f"{counted(made['project'], 'pinned project')}, {counted(made['view'], 'pinned view')} and {counted(made['star'], 'star')}"
    return Report([*lines, *left, f"brought {counts} of {path} into the state repository; the file is left as it was"], [])


def in_store(lines: list[str]) -> Report:
    """Rules 361 and 600: the step to format 9 inside the state repository, with every server of it stopped. Plans by
    reading alone the reviews of format 8 and the comments refs of formats 1 and 2, which it brings to format 3, a
    log of a thread staying as it is, and with none says so and rewrites none. Where a
    remote is set, fetches it, takes in what the server's sync would take in of it (taken_in), which it says in a line
    of its own, and plans again, since a ref that another machine of the remote migrated first is then in the format
    this version reads; refuses, rewriting nothing, while the remote still holds one of the refs left at another
    commit (differing), and else sets the copy of each ref the remote holds to it. Builds the commit of each ref,
    objects alone, puts the clone of each record into the registry, writes the
    state repository in one transaction of an update of every ref on the condition of the commit the plan read,
    planned and built again on what the refs hold when one moved meanwhile, and checks it. Nothing of a history is
    rewritten. Last, unless it refused anything, it brings the pins file in while nothing but the migration wrote the
    pins, rule 417. Answers the lines given with
    its own, the line of what it took in, a line for each review whose remote's branch it reads as a local branch, the
    summary and the line of the pins, and the refusals."""
    where = store.repository()
    if where is None:
        return Report(lines, [])
    older = older_in(where)
    if not older:
        return pinned(where, [*lines, IN_FORMAT])
    if remote.configured() is not None:
        there = at_remote(where)
        lines = [*lines, *took(taken_in(where))]
        older = older_in(where)
        if not older:
            return pinned(where, [*lines, IN_FORMAT])
        refused = differing(where, older, there)
        if refused:
            return Report(lines, refused)
        copied(where, there)
    failure = None
    made: dict[str, str] = {}
    records: dict[str, dict] = {}
    for _ in range(common.ATTEMPTS):
        dates = git.commit_dates(where, [one.tip for one in older])
        built = {one.ref: raised(where, one, dates[one.tip]) for one in older}
        made, records = {ref: commit for ref, (commit, _) in built.items()}, {ref: record for ref, (_, record) in built.items()}
        registered(older)
        try:
            git.transaction(where, [f"update {one.ref} {made[one.ref]} {one.tip}" for one in older])
            failure = None
            break
        except git.GitError as error:
            failure = error
        if all(git.ref_commit(where, one.ref) == one.tip for one in older):
            break
        common.pause()
        older = older_in(where)
        if not older:
            return pinned(where, [*lines, IN_FORMAT])
    if failure is not None:
        return Report(lines, [f"could not write the step to format {NINE} into the state repository {where}: {failure}"])
    problems = problems_after(where, made)
    if problems:
        return Report(lines, problems)
    local = [f"review {store.review_name(one.ref)}: its base {one.record['base']} is read as the local branch {records[one.ref]['base']}, since no remote of this machine names it; coduck review set base mends it" for one in older if one.path == "review.json" and read_as_local(one.record, records[one.ref])]
    reviews = sum(one.path == "review.json" for one in older)
    brought = ([f"{counted(reviews, 'review')} to format {NINE}"] if reviews else []) + ([f"{counted(len(older) - reviews, 'ref')} of comments to format {COMMENTS_NOW}"] if len(older) > reviews else [])
    return pinned(where, [*lines, *local, f"brought {' and '.join(brought)} in the state repository"])
