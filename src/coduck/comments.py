"""Comments on issues and projects: the threads on each issue and on each project, kept in a ref of its own in the
state repository, refs/coduck/comments/issues/NAME or refs/coduck/comments/projects/NAME, and never on main. The
ref's tree holds comments.json, which names the format and the thing, and the log of each thread, threads/ID.jsonl,
in the form of a review's threads. A thread is on the whole thing, or on lines of its file counted over the whole
file, header included, which it follows through main as a review's thread follows the lines of its branch. Every
write is one commit on the ref, the first a root commit, set by compare and swap, so that the ref only grows and no
comment is lost. A comment needs the thing's file on main, whether it can be read or not; the ref of a thing whose
file is gone is kept and shown nowhere. A comment moves no version of main, but it is the latest activity of the
thing it is on, rule 200, which issues.commented reads from the ref's newest commit. A ref this version cannot read,
by what its tree holds, is refused as a whole and repaired by nothing.

From format 3, rules 600 to 612: a message has an id and may hold the address of its comment, an edit event changes
the body or that address of an earlier message, which it names by its id, and a mirror event marks one thread of an
issue as the mirrored one, whose messages are also the comments of the issue's twin. The address is a text that
nothing here takes apart, and nothing here reaches the twin: the actions receive and edit are for the code that
does."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from coduck import common, git, issues, model, review, tasks
from coduck import state as store

# The format of comments.json: from 2 a thread on lines names the text it was written on by its blob, rule 353; from
# 3 a message has an id and may hold the address of its comment, and the events edit and mirror exist, rule 600.
FORMAT = 3
PREFIX = issues.COMMENTS
KINDS = ("issue", "project")
# The kind of thing each folder of comments refs holds the comments of, as the routes and the refs name the folders.
FOLDERS = {issues.FOLDERS[kind]: kind for kind in KINDS}
QUOTE_LENGTH = 300
FIELDS = {"thread": {"body"}, "reply": {"thread", "body"}, "resolve": {"thread"}, "reopen": {"thread"}, "mirror": {"thread"}, "receive": {"body", "author", "at", "comment"}, "edit": {"thread", "message"}}
OPTIONAL = {"thread": {"anchor", "quote", "mirrored"}, "receive": {"thread"}, "edit": {"body", "comment"}}
# Rule 606: the actions that no request of the page makes, since they bring in what the twin holds.
BROUGHT = ("receive", "edit")
BY_THE_REVIEWER = "a thread is marked as mirrored by the reviewer alone, in the page: no command starts a mirrored thread"
ON_THE_WHOLE = "a thread on lines of the text is not mirrored: the mirrored thread is on the whole issue"
ANCHOR = ("startLine", "endLine", "blob")
EMPTY = "a message holds more than space"
CURRENT = "its blob must be a text the file had on main of the state repository, and its lines unchanged from there to main"
# Rule 353: a new thread on lines names the text by its blob, which a page of before sends no word of.
BY_COMMIT = "this page was loaded before this version of CoDuck and names the lines by a commit, not by the text they are on; load the page again and write the comment again"
THREAD_FILE = re.compile(r"threads/[0-9a-f]{8}\.jsonl")
# The one mode of every file CoDuck writes in a comments ref, which a write keeps since it writes every file so.
PLAIN = "100644"
NOT_PLAIN = {"100755": "an executable file"} | git.NOT_PLAIN
TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:[+-][0-9]{2}:[0-9]{2}|Z)")
# The fields of an event of each type besides type, author, role and at, which every event has.
EVENTS = {"open": {"through", "anchor", "lines", "quote"}, "message": {"through", "id", "body", "comment"}, "resolve": set(), "reopen": set(), "mirror": set(), "edit": {"message", "body", "comment"}}
EVERY = {"type", "author", "role", "at"}
# Rule 601: how a message is named: by the id it was written with, or, written before format 3, by its place among
# the messages of its thread, counted from 1.
MESSAGE = re.compile(r"[0-9a-f]{8}|#[1-9][0-9]*")
# Rule 607: the address of a comment, one run of characters without white space, kept as it is given.
ADDRESS = re.compile(r"[^\s\x00-\x1f\x7f]+")
# The verbs whose commit adds a message, which gets an id, rule 601.
SAID = ("comment", "reply", "receive")
# Rule 830: the most characters GitHub says a comment holds, so the most a message written into a mirrored thread holds.
COMMENT_LENGTH = 65536
NO_LONGER = f"a mirrored thread takes no message of more than {COMMENT_LENGTH} characters, since GitHub says that a comment holds no more"


def ref(kind: str, name: str) -> str:
    return f"{PREFIX}{issues.FOLDERS[kind]}/{name}"


def thing_of(refname: str) -> tuple[str, str]:
    """The kind and the name of the thing whose comments ref is named."""
    folder, _, name = refname.removeprefix(PREFIX).partition("/")
    return FOLDERS[folder], name


def place(kind: str, name: str) -> review.Place:
    """The thing's comments as the code of reviews reads them, rule 111: the state repository keeps their ref and is
    the clone too, since it holds the file their threads are on."""
    where = store.path()
    return review.Place(where, ref(kind, name), f"the comments on {kind} {name}", where)


def record(kind: str, name: str) -> dict:
    """What comments.json holds for the thing."""
    return {"format": FORMAT, "kind": kind, "name": name}


def is_record(data: bytes | None, kind: str, name: str) -> bool:
    """Whether comments.json holds the record of the thing in this version's format, and nothing else."""
    try:
        found = json.loads(data) if data is not None else None
    except (ValueError, RecursionError):
        return False
    # A JSON true reads as a Python value equal to 1, and so does 1.0, which the schema tells apart from the number.
    return isinstance(found, dict) and type(found.get("format")) is int and found == record(kind, name)


def is_name(value: object) -> bool:
    return isinstance(value, str) and common.SCREEN_NAME.fullmatch(value) is not None


def is_anchor(value: object) -> bool:
    """Whether an anchor is one a thread on lines of an issue's or a project's file has: lines that run forwards from
    1, on the new side, in the text named by its blob, rule 353, or, written before, at a commit, each by its full
    id."""
    if not isinstance(value, dict) or set(value) not in ({"path", "side", "startLine", "endLine", "blob"}, {"path", "side", "startLine", "endLine", "commit"}):
        return False
    folder, _, file = value["path"].partition("/") if isinstance(value["path"], str) else ("", "", "")
    start, end, named = value["startLine"], value["endLine"], value.get("blob", value.get("commit"))
    lines = all(type(n) is int and n >= 1 for n in (start, end)) and start <= end
    return folder in FOLDERS and file.endswith(".md") and issues.NAME.fullmatch(file.removesuffix(".md")) is not None and value["side"] == "new" and lines and isinstance(named, str) and common.COMMIT.fullmatch(named) is not None


def is_quote(value: object) -> bool:
    return isinstance(value, str) and 0 < len(value) <= QUOTE_LENGTH and "\n" not in value and "\r" not in value


def is_address(value: object) -> bool:
    return isinstance(value, str) and ADDRESS.fullmatch(value) is not None


def is_body(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def is_event(event: object) -> bool:
    """Whether a line of a thread's log, read as JSON, is an event in this version's format, as event.schema.json
    of the comments has it, and on lines that run forwards."""
    if not isinstance(event, dict) or not isinstance(event.get("type"), str) or event["type"] not in EVENTS:
        return False
    kind = event["type"]
    if not EVERY <= set(event) <= EVERY | EVENTS[kind]:
        return False
    if not is_name(event["author"]) or event["role"] not in (common.REVIEWER, common.AGENT) or not isinstance(event["at"], str) or not TIME.fullmatch(event["at"]):
        return False
    if "through" in event and (event["role"] != common.REVIEWER or not is_name(event["through"])):
        return False
    if kind == "message":
        named = "id" not in event or (isinstance(event["id"], str) and review.ID.fullmatch(event["id"]) is not None)
        return is_body(event.get("body")) and named and ("comment" not in event or is_address(event["comment"]))
    if kind == "edit":
        named = isinstance(event.get("message"), str) and MESSAGE.fullmatch(event["message"]) is not None
        changes = ("body" in event or "comment" in event) and ("body" not in event or is_body(event["body"])) and ("comment" not in event or is_address(event["comment"]))
        return named and changes
    if kind == "open":
        lines = event.get("lines", [])
        paired = ("anchor" in event) == ("lines" in event) and ("quote" not in event or "anchor" in event)
        return paired and ("anchor" not in event or is_anchor(event["anchor"])) and isinstance(lines, list) and all(isinstance(line, str) for line in lines) and ("quote" not in event or is_quote(event["quote"]))
    return True


def is_event_line(line: bytes) -> bool:
    try:
        text = line.decode()
        return not text.strip() or is_event(json.loads(text))
    except (ValueError, RecursionError):
        return False


def problem_of(kind: str, name: str, entries: Mapping[str, tuple[str, str]], texts: Mapping[str, bytes | None]) -> str | None:
    """What makes a commit of the thing's comments ref one this version cannot read, from the entries of its tree by
    path with their modes and object ids, as files_of gives them, and the bytes of its plain files: anything but
    comments.json and the logs of threads, a file that is no plain file, a comments.json that is no record of the
    thing, or a line of a log that is no event. None when nothing does."""
    for path, (mode, _) in sorted(entries.items()):
        if path != "comments.json" and not THREAD_FILE.fullmatch(path):
            return f"it holds {path}, which is neither comments.json nor the log of a thread"
        if mode != PLAIN:
            return f"{path} is {NOT_PLAIN.get(mode, f'an entry of mode {mode}')}, not a plain file"
    if not is_record(texts.get("comments.json"), kind, name):
        return f"its comments.json is no record of {kind} {name} in format {FORMAT}"
    for path in sorted(path for path in entries if path != "comments.json"):
        for number, line in enumerate((texts.get(path) or b"").split(b"\n"), start=1):
            if not is_event_line(line):
                return f"line {number} of {path} is no event of a thread in format {FORMAT}"
    return None


class Unreadable(common.Refused):
    """A comments ref this version cannot read, refused as a whole; where the refusal answers a view, with the digest
    of the comments refs read with it, as the watch tells it."""

    def __init__(self, words: str, digest: str | None = None) -> None:
        super().__init__(words)
        self.digest = digest


def unreadable(kind: str, name: str, why: str) -> Unreadable:
    return Unreadable(f"the comments ref {ref(kind, name)} holds what this version cannot read: {why}")


def files_of(where: Path, commits: list[str]) -> list[dict[str, tuple[str, str]]]:
    """The entries of each commit's tree by path, with their modes and object ids, from one read of the trees: those
    at the top and those in the folder threads, each folder anywhere else as an entry of its own."""
    trees = git.tree_modes(where, [name for commit in commits for name in (f"{commit}:", f"{commit}:threads")])
    found = []
    for top, threads in zip(trees[0::2], trees[1::2], strict=True):
        entries = {path: entry for path, entry in (top or {}).items() if not (path == "threads" and threads is not None)}
        found.append(entries | {f"threads/{path}": entry for path, entry in (threads or {}).items()})
    return found


def tip(kind: str, name: str) -> str | None:
    """The newest commit of the thing's comments ref, or None while there is none."""
    where = store.repository()
    return None if where is None else git.ref_commit(where, ref(kind, name))


def read(kind: str, name: str) -> review.Snapshot | None:
    """The newest commit of the thing's comments ref with its files, or None while there is none; refused as a whole,
    with what is wrong, when this version cannot read it, which every read and write of the comments goes through."""
    return read_at(kind, name, tip(kind, name))


def read_at(kind: str, name: str, commit: str | None) -> review.Snapshot | None:
    """The commit of the thing's comments ref given, None for none, with its files, refused as read refuses it."""
    if commit is None:
        return None
    where = store.path()
    (entries,) = files_of(where, [commit])
    plain = {path: sha for path, (mode, sha) in entries.items() if mode == PLAIN}
    files = dict(zip(plain, git.read_blobs(where, list(plain.values())), strict=True))
    why = problem_of(kind, name, entries, files)
    if why is not None:
        raise unreadable(kind, name, why)
    return review.Snapshot(commit, plain, {path: data for path, data in files.items() if data is not None})


def catalog(cat: issues.Catalog | None) -> issues.Catalog:
    return issues.catalog(store.read(), stamps=False) if cat is None else cat


def text_line(thing: issues.Thing) -> int | None:
    """The line of the thing's file, counted from 1, where the text below its title starts, or None when it has no
    text, as Thing.text finds the text."""
    if thing.raw is None or not thing.text:
        return None
    found = issues.title_line(thing.raw, thing.header)
    after = thing.header.body if found is None else found[0] + 1
    rest = issues.split_lines(thing.raw, after)[1]
    return after + len(rest) - len(rest.lstrip("\n")) + 1


def waiting(thread: dict) -> bool:
    """Whether a thread is open and its last word is the agent side's, so that it waits on the reviewer; its events
    are those of its log, in its order."""
    said = review.words(thread["events"])
    return thread["state"] == "open" and bool(said) and said[-1].get("role") == common.AGENT


def events_read(events: list[dict]) -> list[dict]:
    """Rules 601, 602 and 607: the events of a thread's log in its order, as the view and the news of wait give them.
    A message with its id, the one it was written with or, written before format 3, #N by its place from 1; its
    number, that place among the messages of the log; the body it has now; the address of its comment, None while it
    holds none; and its earlier bodies, oldest first. An edit event changes the first message of its id, and says of,
    the name and the time that message was written under, and was, the body it replaced, where it replaced one; an
    edit that names no message of the log changes nothing and says neither. Every other event as it is."""
    found: list[dict] = []
    by_id: dict[str, dict] = {}
    number = 0
    for event in events:
        if event["type"] == "message":
            number += 1
            message: dict[str, Any] = event | {"id": event.get("id") or f"#{number}", "number": number, "comment": event.get("comment"), "versions": []}
            by_id.setdefault(message["id"], message)
            found.append(message)
        elif event["type"] == "edit" and event["message"] in by_id:
            message = by_id[event["message"]]
            told: dict[str, Any] = event | {"of": {"author": message["author"], "at": message["at"]}}
            if "body" in event and event["body"] != message["body"]:
                told["was"] = message["body"]
                message["versions"].append(message["body"])
                message["body"] = event["body"]
            if "comment" in event:
                message["comment"] = event["comment"]
            found.append(told)
        else:
            found.append(event)
    return found


def messages_read(events: list[dict]) -> list[dict]:
    """The messages of a thread's log in its order, as events_read reads them."""
    return [event for event in events_read(events) if event["type"] == "message"]


def is_mirrored(events: list[dict]) -> bool:
    """Rule 603: whether a thread's log holds the mark of the mirrored thread."""
    return any(event["type"] == "mirror" for event in events)


def moment(at: str) -> int:
    """The seconds since the epoch of the time of an event, 0 for one that names no moment."""
    try:
        return common.seconds(at)
    except ValueError:
        return 0


def messages_by(events: list[dict], key: Callable[[dict], int]) -> list[dict]:
    """The events with their messages in the order of the key, those of one key in the order they stand in, and
    every other event at its place."""
    placed = list(events)
    places = [at for at, event in enumerate(placed) if event["type"] == "message"]
    for at, event in zip(places, sorted((placed[at] for at in places), key=key), strict=True):
        placed[at] = event
    return placed


def shown_events(events: list[dict]) -> list[dict]:
    """Rules 602, 607 and 609: the events of a thread as the view gives them, those of events_read. In the mirrored
    thread the messages stand in the order of their times, those of one second in the order of the log, each other
    event at its place in the log, since a comment that arrives carries the time it was written at. That order is the
    reader's alone: who wrote in a thread last, and the number of a message, are those of the log."""
    read = events_read(events)
    return messages_by(read, lambda event: moment(event["at"])) if is_mirrored(events) else read


def logged(events: list[dict]) -> list[dict]:
    """The events of a thread as the view gives them, in the order of its log again, by the numbers of its
    messages."""
    return messages_by(events, lambda event: event["number"])


def has_twin(where: Path, main: str | None, kind: str, name: str) -> bool:
    """Rule 603: whether the thing has a twin at the commit of main given: an issue whose file there has a header
    that holds twin, one value that issues.twin_value takes, rule 586. A project has none, and neither has a file
    that is no text or whose header cannot be read."""
    if kind != "issue" or main is None:
        return False
    (data,) = git.read_blobs(where, [f"{main}:{issues.FOLDERS[kind]}/{name}.md"])
    if data is None or tasks.why_no_text(data) is not None:
        return False
    found = issues.held(tasks.parse_header(data.decode()).get("twin"))
    if found is None:
        return False
    try:
        issues.twin_value(found[1])
    except common.Malformed:
        return False
    return True


def view(kind: str, name: str, cat: issues.Catalog | None = None) -> dict:
    """The comments on a thing named in full, as the page and comments -j show them: the version of its ref, None
    before the first comment, the version of main, the path of the thing's file and the blob of its text at that
    main, which a new comment on its lines names, rule 353, the line its text starts on, and
    each thread by id, with where its lines are on main and where it sits there, its state, whether it waits on the
    reviewer, and its events; and the digest of every comments ref, as the watch tells it, from the same listing of
    the refs as the version, so that a page can tell a view older than what the watch told. A refusal of the ref
    carries that digest too. Rules 602, 607, 609 and 610: each thread says whether it is the mirrored one, and its
    events are those of shown_events, while whether it waits on the reviewer is read from its log, by who wrote in it
    last; twinned says whether the thing has a twin at that main, so that the page knows where a mirrored thread can
    start."""
    cat = catalog(cat)
    thing = issues.found_thing(cat, kind, name)
    where = store.repository()
    heads = {} if where is None else git.refs(where, PREFIX)
    digest = issues.comments_digest(heads)
    try:
        current = read_at(kind, name, heads.get(ref(kind, name)))
    except Unreadable as refused:
        raise Unreadable(str(refused), digest) from None
    shown = []
    blob = text_blob(cat, thing)
    if current is not None:
        positions = review.Positions(place(kind, name), current.commit, review.Span(None, cat.version))
        for thread in review.threads_view(positions, current.threads(), []):
            opening = thread["events"][0] if thread["events"] else {}
            quote = {"quote": opening["quote"]} if "quote" in opening else {}
            sits = {key: thread[key] for key in ("position", "place", "outdated", "state")}
            shown.append({"id": thread["id"], "anchor": thread["anchor"], **quote, **sits, "mirrored": is_mirrored(thread["events"]), "waiting": waiting(thread), "events": shown_events(thread["events"])})
    version = None if current is None else store.version_at(store.path(), current.commit)
    twinned = where is not None and has_twin(where, cat.version, kind, name)
    return {"version": version, "main": cat.main_version, "path": thing.path, "blob": blob, "textLine": text_line(thing), "twinned": twinned, "digest": digest, "threads": shown}


def text_blob(cat: issues.Catalog, thing: issues.Thing) -> str | None:
    """Rule 353: the id git gives the thing's file at the commit of main the catalog read, the text a new comment on
    its lines names; None where there is no main."""
    if cat.version is None:
        return None
    (found,) = git.object_ids(store.path(), [f"{cat.version}:{thing.path}"])
    return None if found is None or found[1] != "blob" else found[0]


def thread_id(value: object) -> str:
    if not isinstance(value, str) or not review.ID.fullmatch(value):
        raise common.Malformed(f"not a thread id: {value!r}")
    return value


def anchor_of(value: object) -> dict:
    """Rule 353: the lines a thread is on, startLine to endLine of the thing's file, counted from 1, and the text of
    the file they were read in, by the full id git gives it as a blob. Lines named by a commit, as a page loaded
    before this version names them, are refused with words that say to load it again."""
    if isinstance(value, dict) and set(value) == {"startLine", "endLine", "commit"}:
        raise common.Malformed(BY_COMMIT)
    if not isinstance(value, dict) or set(value) != set(ANCHOR):
        raise common.Malformed("an anchor of a comment takes startLine, endLine and blob, and nothing else")
    start, end = value["startLine"], value["endLine"]
    if not all(type(n) is int and n >= 1 for n in (start, end)) or start > end:
        raise common.Malformed("an anchor's lines run from startLine to endLine, counted from 1")
    return {"startLine": start, "endLine": end, "blob": review.blob_of(value["blob"])}


def quote_of(value: object) -> str:
    quote = review.text_of(value, "quote")
    if not quote or len(quote) > QUOTE_LENGTH or "\n" in quote or "\r" in quote:
        raise common.Malformed(f"a quote is the words the reader selected, one line of 1 to {QUOTE_LENGTH} characters")
    return quote


def message_id(value: object) -> str:
    if not isinstance(value, str) or not MESSAGE.fullmatch(value):
        raise common.Malformed(f"not the id of a message: {value!r}")
    return value


def address_of(value: object) -> str:
    if not is_address(value):
        raise common.Malformed("the address of a comment is one run of characters without white space")
    return str(value)


def author_of(value: object) -> str:
    if not is_name(value):
        raise common.Malformed(f"not a name a message is written under: {value!r}")
    return str(value)


def time_of(value: object) -> str:
    """The time a comment was written at, as an event holds a time: a date and a time of day with an offset or Z."""
    if not isinstance(value, str) or not TIME.fullmatch(value):
        raise common.Malformed(f"not a time of a message, as 2026-12-17T09:30:00Z: {value!r}")
    try:
        common.seconds(value)
    except ValueError:
        raise common.Malformed(f"not a time of a message, as 2026-12-17T09:30:00Z: {value!r}") from None
    return value


def flag_of(value: object) -> bool:
    if type(value) is not bool:
        raise common.Malformed("mirrored is true or false")
    return value


def action_of(data: object) -> dict:
    """The action a request or a command names, checked for its shape: a new thread with its message, on the whole
    thing or with an anchor on lines of its file and then perhaps the words the reader selected there, or on the
    whole thing as the mirrored thread; a reply to a thread; resolve or reopen a thread; mirror, which marks a thread
    as the mirrored one; receive, a comment that arrives with its body, the name and the time it was written under
    and its address, in the thread it names or else the mirrored one; and edit, which gives a message of a thread,
    named by its id, a new body, the address of its comment, or both."""
    if not isinstance(data, dict) or not isinstance(data.get("kind"), str) or data["kind"] not in FIELDS:
        raise common.Malformed(f"an action on comments is one of {', '.join(FIELDS)}")
    kind = data["kind"]
    given = set(data) - {"kind"}
    may = OPTIONAL.get(kind, set())
    if not FIELDS[kind] <= given <= FIELDS[kind] | may:
        also = f", and may take {', '.join(sorted(may))}" if may else ""
        raise common.Malformed(f"a {kind} action takes {', '.join(sorted(FIELDS[kind]))}{also}")
    if "quote" in given and "anchor" not in given:
        raise common.Malformed("a quote is of the lines a thread is on, so it comes with an anchor")
    if kind == "edit" and not given & OPTIONAL["edit"]:
        raise common.Malformed("an edit action changes the body of its message, the address of its comment, or both")
    parse: dict[str, Callable[[object], object]] = {
        "thread": thread_id,
        "body": lambda value: review.body_of(value, EMPTY),
        "anchor": anchor_of,
        "quote": quote_of,
        "mirrored": flag_of,
        "message": message_id,
        "comment": address_of,
        "author": author_of,
        "at": time_of,
    }
    found = {"kind": kind} | {field: parse[field](data[field]) for field in sorted(given)}
    if found.get("mirrored") and "anchor" in found:
        raise common.Malformed(ON_THE_WHOLE)
    # A thread that is not to be mirrored is the thread it was before the mark existed.
    return {key: value for key, value in found.items() if key != "mirrored" or value}


def outside(path: str, count: int, start: int, end: int) -> str:
    held = f"{count} line" if count == 1 else f"{count} lines"
    asked = f"line {start} is" if start == end else f"lines {start} to {end} are"
    return f"{path} has {held}; {asked} not in it"


def anchored(cat: issues.Catalog, thing: issues.Thing, given: dict) -> dict:
    """Rule 353: the anchor of a new thread on lines of the thing's file and a copy of those lines, which must be
    lines of the text the anchor's blob names, a text the file had on main."""
    if cat.version is None:
        raise common.Malformed(f"the anchor's blob {given['blob']} is no text that {thing.path} had; read it again and write on the text it has")
    anchor = {"path": thing.path, "side": "new", **given}
    lines = review.anchored_lines(place(thing.kind, thing.name), cat.version, anchor, lambda count: outside(thing.path, count, given["startLine"], given["endLine"]))
    return {"anchor": anchor, "lines": lines}


def check_current(kind: str, name: str, anchor: dict, main: str) -> None:
    """Refuses a new thread on lines of the thing's file that main, the commit it points at as the thread is written,
    changed since the anchor's commit, as a review refuses a thread that would be outdated at once; lines that only
    moved are taken, and the thread sits where they are now."""
    # Positions reads its second argument only for a thread on a review's description.
    review.check_current(review.Positions(place(kind, name), main, review.Span(None, main)), anchor, CURRENT)


def act(by: common.Writer, kind: str, name: str, action: dict, cat: issues.Catalog | None = None) -> dict:
    """Writes one action, as action_of gives it, on the comments of a thing named in full, by the writer, in one
    commit, and answers the new version of the ref and the id of the thread a new thread or a comment that arrives
    was written in. A thread on lines is checked against main as it is when the write is made, as write checks the
    thing's file. Rule 606: the mark of the mirrored thread, on a thread or with a new one, is the reviewer's own,
    made in the page: a writer of the agent's side, and a command that writes for the reviewer, is refused."""
    cat = catalog(cat)
    thing = issues.found_thing(cat, kind, name)
    if (action["kind"] == "mirror" or action.get("mirrored")) and (by.role != common.REVIEWER or by.through is not None):
        raise common.Refused(BY_THE_REVIEWER)
    on = anchored(cat, thing, action["anchor"]) if "anchor" in action else {}
    inputs = {key: value for key, value in action.items() if key not in ("kind", "anchor")} | on
    return write(by, kind, name, VERBS[action["kind"]], inputs)


# The word of each action on comments, the first of its commit's subject and the kind of its entry, rules 392 and 612.
VERBS = {"thread": "comment", "reply": "reply", "resolve": "resolve", "reopen": "reopen", "mirror": "mirror", "receive": "receive", "edit": "edit"}


def write(by: common.Writer, kind: str, name: str, verb: str, inputs: dict) -> dict:
    """Rules 381 and 392: one commit on the thing's comments ref, by the writer, of the action the verb names with
    its inputs, made on the ref's newest commit, or on nothing before the first, under the write lock: judged by its
    landing rule as the ref and main are then, refused at once where it does not land, needing the thing's file on
    main and, but for a new thread, the thread it names; then an entry of the log of actions, made durable before
    the ref moves, the commit made of it, and its mark. The ref is set by compare and swap, which under the lock
    only a hand can make fail: the entry, never answered, then leaves the log and the action is made again on what
    the hand left, with a new entry, refused where the ref is gone or holds a history without the commit read
    before, since then another hand replaced the comments. A resolve or a reopen of a thread in the state it sets
    already writes nothing, and neither does a mark on the thread that carries it, a comment that arrives whose
    address a message of the thread holds, or an edit that changes nothing. Answers the new version and the id of
    the thread a new thread or a comment that arrives was written in."""
    where, refname, path = store.path(), ref(kind, name), f"{issues.FOLDERS[kind]}/{name}.md"
    seen: str | None = None
    failure = None
    with store.locked():
        for _ in range(common.ATTEMPTS):
            # Each try takes main and the comments as they are then, not as the operation read them at its start.
            heads = git.read_anew(where, [refname, store.MAIN])
            current = read_at(kind, name, heads.get(refname))
            main = store.main_in(where, heads)
            if not on_main(where, main, path):
                raise common.NotFound(f"there is no {kind} {name}")
            part = judged(kind, name, verb, inputs, current, main)
            if seen is not None and (current is None or not git.is_ancestor(where, seen, current.commit)):
                raise common.Refused(f"the comments on {kind} {name} were replaced while this was written; nothing is written")
            seen = None if current is None else current.commit
            if part is None:
                return {"version": None if current is None else store.version_at(where, current.commit)}
            shows = {"body": inputs["body"]} if "body" in inputs else None
            entry = store.entry(by, subject_of(kind, name, verb, part), [part], shows)
            store.logged(entry)
            commit = built(where, entry, part, current, True, main)
            try:
                git.update_ref(where, refname, commit, seen)
            except git.GitError as error:
                failure = error
                store.unlogged()
                common.pause()
                continue
            store.marked()
            return {"version": entry["id"]} | landed_in(kind, name, verb, part, current)
    raise common.Refused(f"could not update {refname}: {failure}")


def landed_in(kind: str, name: str, verb: str, part: Mapping[str, Any], current: review.Snapshot | None) -> dict:
    """Rule 612: the thread a write made or opened, on the comments it was made on: a new thread's id, and for a
    comment that arrived the thread it was written in, the mirrored thread, which it may name, or else the one it
    opened; nothing for any other write."""
    if verb == "receive":
        return {"thread": model.receiving(model.Part(verb, part["inputs"], part["over"], part["made"]), now_of(kind, name, current, True)) or part["made"]["thread"]}
    return {"thread": part["made"]["thread"]} if verb == "comment" else {}


def judged(kind: str, name: str, verb: str, inputs: dict, current: review.Snapshot | None, main: str) -> dict | None:
    """Rules 353, 392, 601 and 612: the part of an action on the thing's comments made now on current, the ref's commit
    or None before the first, and main: the id of a new thread, also of the one a comment that arrives opens where no
    thread is mirrored, made fresh, and a new thread's lines checked against main; the id of the message it adds, one
    no message of the comments has; a resolve's and a reopen's number of messages; refused where the thread or the
    message it names is missing or its landing rule does not hold, and None where it lands as nothing. Rule 830: it
    is also refused where it would leave in the mirrored thread a message over the limit that GitHub names (`unpostable`)."""
    now = now_of(kind, name, current, True, has_twin(store.path(), main, kind, name))
    made: dict = {}
    over: dict = {}
    if verb == "comment" and "anchor" in inputs:
        check_current(kind, name, inputs["anchor"], main)
    if "thread" in inputs and inputs["thread"] not in now.threads:
        raise common.NotFound(f"{kind} {name} has no thread {inputs['thread']}")
    if verb == "comment" or (verb == "receive" and "thread" not in inputs):
        made["thread"] = review.fresh_id(set(now.threads))
    if verb in SAID:
        made["message"] = review.fresh_id({message for thread in now.threads.values() for message in thread["messages_ids"]})
    if verb in ("resolve", "reopen"):
        over["messages"] = now.threads[inputs["thread"]]["messages"]
    if verb == "edit" and inputs["message"] not in now.threads[inputs["thread"]]["messages_ids"]:
        raise common.NotFound(f"thread {inputs['thread']} of {kind} {name} has no message {inputs['message']}")
    landing = model.lands(model.Part(verb, inputs, over, made), now)
    if landing.verdict == model.HELD:
        raise common.Refused(landing.reason or "")
    if landing.verdict == model.NOTHING:
        return None
    too_long = unpostable(verb, inputs, now)
    if too_long is not None:
        raise common.Refused(too_long)
    return {"ref": ref(kind, name), "inputs": inputs, "over": over, "made": made}


def unpostable(verb: str, inputs: Mapping[str, Any], now: model.Comments) -> str | None:
    """Rule 830: why a write that is made now would leave in the mirrored thread a message over the limit that
    GitHub names for a comment, None where it leaves none: a reply in the mirrored thread, or the message of a new thread that
    starts as the mirrored one, of more than COMMENT_LENGTH characters, or the mark on a thread that holds such a
    message without the address of a comment. A comment that arrives and an edit hold what the twin holds and are
    never refused for their length, every other thread takes a message of any length, and a replay judges no
    length, so that a message written before stays."""
    thread = now.threads.get(inputs.get("thread", ""), {})
    if verb == "mirror":
        longest = max((len(body) for message, body in thread["bodies"].items() if message not in thread["comments"]), default=0)
        return f"thread {inputs['thread']} of {now.name} holds a message of {longest} characters, and {NO_LONGER}" if longest > COMMENT_LENGTH else None
    written = (verb == "reply" and thread.get("mirrored")) or (verb == "comment" and inputs.get("mirrored"))
    if not written or len(inputs["body"]) <= COMMENT_LENGTH:
        return None
    where = f"thread {inputs['thread']} of {now.name} is mirrored, and " if verb == "reply" else ""
    return f"{where}{NO_LONGER}: this one holds {len(inputs['body'])}"


def on_main(where: Path, main: str, path: str) -> bool:
    """Whether main holds the thing's file, read or not."""
    found = git.tree_entry(where, main, path)
    return found is not None and found[1] != "tree"


def anchor_on_main(where: Path, main: str | None, anchor: dict) -> dict:
    """Rule 353: the anchor a thread on lines of the thing's file writes where its part applies, main the commit of
    main there: as written where its text is a text of the file along main, from which every instance follows its
    lines alike; else, as after a replay that merged the file, moved to the file at main by review.moved_on_text."""
    found = None if main is None else git.tree_entry(where, main, anchor["path"])
    if main is None or found is None or found[1] != "blob" or anchor["blob"] == found[2] or anchor["blob"] in git.path_blobs(where, main, anchor["path"]):
        return anchor
    return review.moved_on_text(where, anchor, found[2])


def subject_of(kind: str, name: str, verb: str, part: Mapping[str, Any]) -> str:
    """The subject of the commit of an action on the thing's comments, its first word the verb."""
    if verb in ("comment", "receive"):
        return f"{verb} on {kind} {name}" if verb == "comment" else f"{verb} comment on {kind} {name}"
    tid = part["inputs"]["thread"]
    if verb == "edit":
        return f"edit message {part['inputs']['message']} in thread {tid} of {kind} {name}"
    return f"reply to thread {tid} of {kind} {name}" if verb == "reply" else f"{verb} thread {tid} of {kind} {name}"


def now_of(kind: str, name: str, current: review.Snapshot | None, file_on_main: bool, twinned: bool = False) -> model.Comments:
    """Rules 392 and 612: the thing's comments as the landing rules read them: whether the ref exists, whether the
    thing's file is on main, whether the thing has a twin, and each thread as thread_now reads it."""
    threads = {}
    for path, data in (current.files if current is not None else {}).items():
        if THREAD_FILE.fullmatch(path):
            threads[path.removeprefix("threads/").removesuffix(".jsonl")] = thread_now(review.parse_events(data))
    return model.Comments(f"{kind} {name}", current is not None, file_on_main, threads, twinned)


def thread_now(events: list[dict]) -> dict:
    """Rule 612: a thread as a landing rule reads it: how many messages it holds, whether it is resolved, whether it
    is the mirrored one, whether it is on lines of the thing's text, the id of each message, and by those ids the
    address of its comment that a message holds and the body it has now."""
    read = messages_read(events)
    return {
        "messages": len(read),
        "resolved": review.thread_state(events) == "resolved",
        "ids": [],
        "applied": [],
        "mirrored": is_mirrored(events),
        "anchored": review.anchor_of_thread(events) is not None,
        "messages_ids": [message["id"] for message in read],
        "comments": {message["id"]: message["comment"] for message in read if message["comment"] is not None},
        "bodies": {message["id"]: message["body"] for message in read},
    }


def built(where: Path, entry: Mapping[str, Any], part: Mapping[str, Any], current: review.Snapshot | None, file_on_main: bool, main: str | None = None) -> str:
    """Rules 353, 358, 389, 392 and 612: the commit of the entry's part on the thing's comments made on current, the
    ref's commit or None before the first: judged by its landing rule, on the comments there and on whether the thing
    has a twin at main, refused in the words of its reason where it does not land, and with its tree unchanged where
    it lands as nothing; its events at the entry's time by the entry's writer, but those of a comment that arrives,
    which bear the name and the time it was written under, a new thread under the id the entry made, its anchor on
    lines moved to the thing's file at main, the commit of main where it applies, where main's history lacks the text
    it was written on, as after a replay that merged it, the first comment making comments.json. The same entry on
    the same commit and main makes the same commit."""
    kind, name = thing_of(part["ref"])
    verb, by = entry["kind"], store.writer_of(entry)
    made = model.Part(verb, part["inputs"], part["over"], part["made"])
    now = now_of(kind, name, current, file_on_main, has_twin(where, main, kind, name))
    landing = model.lands(made, now)
    if landing.verdict == model.HELD:
        raise common.Refused(landing.reason or "")
    changes = written(where, kind, name, made, now, {} if current is None else current.files, by, entry["at"], main) if landing.verdict == model.LANDS else {}
    blobs = ({} if current is None else dict(current.blobs)) | dict(zip(changes, git.hash_blobs(where, list(changes.values())), strict=True))
    message = store.message(subject_of(kind, name, verb, part), by, over=part["over"], made=entry)
    return git.commit_tree(where, git.write_tree(where, blobs), [] if current is None else [current.commit], message, by.name, dates=store.dates_of(entry["at"]))


def written(where: Path, kind: str, name: str, part: model.Part, now: model.Comments, files: Mapping[str, bytes], by: common.Writer, at: str, main: str | None) -> dict[str, bytes]:
    """Rules 392, 601, 607 and 612: the files a part that lands changes of the thing's comments as its rule read
    them, each the log of one thread with the part's events at its end, by the writer at the time given, and
    comments.json where the part makes the ref. A message bears the id its part made, and none where a part of
    before made none. A new thread that starts as the mirrored one holds the mark between its opening and its
    message. A comment that arrives is a message under the name and at the time it was written under on the twin,
    on the agent's side, with its address, in the thread model.receiving names; where there is none it opens the
    mirrored thread, whose opening and mark bear that name and time too. Rule 608: an edit records no address that
    another message of the thread holds. The mark, an edit, a resolve and a reopen record no session they came
    through, since their events take none."""
    verb, inputs = part.kind, part.inputs
    own = common.Writer(by.name, by.role)
    first = {} if now.exists else {"comments.json": review.dump(record(kind, name))}
    named = {"id": part.made["message"]} if "message" in part.made else {}
    if verb == "comment":
        on = {key: inputs[key] for key in ("anchor", "lines", "quote") if key in inputs}
        if "blob" in on.get("anchor", {}):
            on["anchor"] = anchor_on_main(where, main, on["anchor"])
        mark = [review.event("mirror", own, when=at)] if inputs.get("mirrored") else []
        return first | review.appended(files, part.made["thread"], review.event("open", by, when=at, **on), *mark, review.event("message", by, when=at, **named, body=inputs["body"]))
    if verb == "reply":
        return review.appended(files, inputs["thread"], review.event("message", by, when=at, **named, body=inputs["body"]))
    if verb == "receive":
        sender, when = common.Writer(inputs["author"], common.AGENT), inputs["at"]
        message = review.event("message", sender, when=when, **named, body=inputs["body"], comment=inputs["comment"])
        tid = model.receiving(part, now)
        if tid is not None:
            return review.appended(files, tid, message)
        return first | review.appended(files, part.made["thread"], review.event("open", sender, when=when), review.event("mirror", sender, when=when), message)
    if verb == "edit":
        given = [key for key in ("message", "body", "comment") if key in inputs and not (key == "comment" and model.address_held(part, now))]
        return review.appended(files, inputs["thread"], review.event("edit", own, when=at, **{key: inputs[key] for key in given}))
    return review.appended(files, inputs["thread"], review.event(verb, own, when=at))


def replayed(where: Path, entry: dict, part: dict, parent: str | None) -> str:
    """Rules 353, 389 and 392: the commit of an entry's part on the comments of a thing made on the parent, as built
    makes it, the thing's file read on main as the replay has built it."""
    kind, name = thing_of(part["ref"])
    main, path = store.built_tip(store.MAIN), f"{issues.FOLDERS[kind]}/{name}.md"
    return built(where, entry, part, read_at(kind, name, parent), main is not None and on_main(where, main, path), main)


store.applier("comments", replayed)


def summary(cat: issues.Catalog | None = None) -> dict:
    """How many threads on each issue and each project are open, resolved, and open with the last word on the agent's
    side, with the digest of the comments refs that the watch gives too, from one listing of the refs, one read of
    their trees and one of their files. A thing whose file is gone from main is left out, and so is a ref that this
    version does not read."""
    where = store.repository()
    heads = {} if where is None else git.refs(where, PREFIX)
    found: dict = {"digest": issues.comments_digest(heads)} | {issues.FOLDERS[kind]: {} for kind in KINDS}
    if where is None or not heads:
        return found
    cat = catalog(cat)
    things = {}
    for refname, commit in heads.items():
        folder, _, name = refname.removeprefix(PREFIX).partition("/")
        kind = FOLDERS.get(folder)
        if kind is not None and name in cat.things[kind]:
            things[refname] = (kind, name, commit)
    listed = dict(zip(things, files_of(where, [commit for _, _, commit in things.values()]), strict=True))
    wanted = [(refname, path, sha) for refname, entries in listed.items() for path, (mode, sha) in entries.items() if mode == PLAIN and (path == "comments.json" or THREAD_FILE.fullmatch(path))]
    texts: dict[str, dict[str, bytes | None]] = {refname: {} for refname in things}
    for (refname, path, _), data in zip(wanted, git.read_blobs(where, [sha for _, _, sha in wanted]), strict=True):
        texts[refname][path] = data
    for refname, (kind, name, _) in things.items():
        if problem_of(kind, name, listed[refname], texts[refname]) is not None:
            continue
        for path, data in sorted(texts[refname].items()):
            if path != "comments.json":
                events = review.parse_events(data)
                state = review.thread_state(events)
                counts = found[issues.FOLDERS[kind]].setdefault(name, {"open": 0, "resolved": 0, "waiting": 0})
                counts[state] += 1
                counts["waiting"] += waiting({"state": state, "events": events})
    return found


def own_last(kind: str, name: str, caller: str) -> str | None:
    """The caller's newest commit on the thing's comments ref, as review.poster reads it, or None when the caller
    made none or there is no ref yet; refused as read refuses the ref."""
    current = read(kind, name)
    return None if current is None else review.last_own(git.authored(store.path(), current.commit), caller)


def check_version(kind: str, name: str, version: str) -> str:
    """Rule 352: the commit of the thing's comments ref that a version names, by an action id or a commit's id;
    refused where it names none, and for a ref read refuses."""
    current = read(kind, name)
    found = review.in_chain(store.path(), version, None if current is None else current.commit)
    if found is None:
        raise common.Refused(f"{version} is no version of the comments on {kind} {name}; comments prints the current one")
    return found


def news(kind: str, name: str, since: str | None, caller: str) -> tuple[str | None, list[dict]]:
    """The version of the thing's comments ref, None while there is none, and each commit after since, a commit, or
    every one without since, that another name than caller wrote, as review.news reads them; refused as read refuses
    the ref, at every poll of wait. A change of the thing's file on main is no news. Rules 602 and 610: each thread
    of a commit says whether it is the mirrored one, and gives the events the commit added as events_read reads
    them, both from the whole log of the thread at that commit, by one read of the logs."""
    current = read(kind, name)
    if current is None:
        return None, []
    where = store.path()
    found = review.news(place(kind, name), since, caller, current.commit)
    logs = iter(git.read_blobs(where, [f"{item['commit']}:{review.thread_file(thread['id'])}" for item in found for thread in item["threads"]]))
    told = []
    for item in found:
        threads = []
        for thread in item["threads"]:
            whole = review.parse_events(next(logs))
            threads.append(thread | {"mirrored": is_mirrored(whole), "events": events_read(whole)[len(whole) - len(thread["events"]) :]})
        told.append(item | {"threads": threads})
    return (store.version_at(where, current.commit) if found else current.commit), told
