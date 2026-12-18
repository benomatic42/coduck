"""Reviews kept in the state repository, rules 114 to 122: each review is the ref refs/coduck/reviews/NAME there, and
its branch is read in its clone. The place of a review and how a name finds one, opening one with its name, product
and labels, review ref commits, threads and their anchors on lines or on a file as a whole, edits, notes, the
reviewer's drafts, the listing, the state of a review and what is new for the reviewer, and reading a review for the
API and the command."""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import secrets
import shlex
import tempfile
import threading
from collections.abc import Callable, Collection, Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from functools import partial
from itertools import chain, pairwise
from pathlib import Path, PurePosixPath

from coduck import actions, clones, common, git, issues, model, names
from coduck import state as store

PREFIX = store.REVIEWS
BRANCHES = ("refs/heads/", "refs/remotes/")
LOCAL = "refs/heads/"
CONVERSATION = "conversation"
DESCRIPTION = "PR.md"
KEPT = "kept"
ID = re.compile(r"[0-9a-f]{8}")
FORMAT = issues.REVIEW_FORMAT
MIGRATE = "migrate"
# The states of an open review, rule 50; the ready signal's event and commit are named as its state is, and the mark
# needs input that a message can carry, rule 85, is an event named as its state is.
NEEDS_INPUT = "needs-input"
APPROVED = "approved"
READY = "ready"
VERDICTS = ("approve", "comment")
FIELDS = {
    "thread": {"anchor", "body"},
    "reply": {"thread", "body"},
    "resolve": {"thread"},
    "reopen": {"thread"},
    "apply": {"thread", "message"},
    "edit": {"path", "commit", "text"},
    "withdraw": {"edit"},
    "describe": {"text"},
}
# A describe may name the text it started from, which it is made over, rule 371.
OPTIONAL = {"edit": {"replaces"}, "describe": {"over"}}
JS_SPACE = " \t\n\v\f\r\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
FENCE = re.compile(r"(`{3,}|~{3,})(.*)")
RULE = re.compile(r"([*_-])(?:[ \t]*\1){2,}[ \t]*")
MARKER = re.compile(r"(?:[-+*]|(\d{1,9})[.)])(?=[ \t]|$)")
HEADING = re.compile(r"#{1,6}(?=[ \t]|$)")
# A folder name that git reads as .git and keeps no file in: .git or its short name on Windows, in any case, with
# dots and spaces after it, or a colon and anything.
GIT_FOLDER = re.compile(r"(?:\.git|git~1)[. ]*(?::.*)?", re.IGNORECASE | re.ASCII | re.DOTALL)
ORIGIN = "remote.origin.url"
REMOTE_URL = re.compile(r"remote\..+\.url", re.DOTALL)
FINISHED_SPAN = {"done": ("doneBase", "doneHead"), "merged": ("mergedBase", "mergedHead"), "closed": ("closedBase", "closedHead")}
NOTE = "note"
NOTE_LENGTH = 10_000
SPEC = "spec"
SPEC_NAME = 64
SPEC_REQUIREMENTS = 50
REQUIREMENT_LENGTH = 200
PYTHON_VERSION = re.compile(r"[0-9]+\.[0-9]+(?:\.[0-9]+)?")
# The actions, and the events in the conversation, of a change of the product and of the labels, rules 118 and 119,
# and the action of a clone recorded anew, rule 120.
PRODUCT = "product"
LABELS = "labels"
REGISTER = "register"
# The action that records the head of the review's branch with its merge base, rule 354, and the one that records the
# remote the review names for the ready signal, rule 357.
HEAD = "head"
REMOTE = "remote"
# Commits that change what a review is for, its labels, where its clone was or the remote it names, and nothing of
# where it stands: no write of the reviewer's, no news for anyone, and no write that ends the mark of the ready
# signal, rules 118 to 120 and 357.
FACTS = (PRODUCT, LABELS, REGISTER, REMOTE)
# Commits that are no write of the reviewer's for what is new, rules 46, 51, 56, 73, 118 to 120 and 354. A commit
# named project was written by formats 1 to 7, and no write makes one now.
NO_WRITE = ("project", MIGRATE, NOTE, SPEC, HEAD, *FACTS)
# Commits that are no news for a waiting caller and nothing new in the page, rules 46, 56, 73, 118 to 120 and 354.
NO_NEWS = (MIGRATE, NOTE, SPEC, HEAD, *FACTS)
# Commits that do not move the time of a review's last activity, rules 46, 73, 120 and 357.
NO_ACTIVITY = (MIGRATE, SPEC, REGISTER, REMOTE)
# The actions whose message can carry the mark needs input, rule 85.
MARKABLE = ("thread", "reply")
MESSAGES = ("thread", "reply", "comment", "reopen", "post")
UPDATES = ("describe", "base")

LANGUAGES = {
    ".md": "markdown",
    ".markdown": "markdown",
    ".py": "python",
    ".pyi": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".ts": "typescript",
    ".json": "json",
    ".css": "css",
    ".html": "xml",
    ".xml": "xml",
    ".svg": "xml",
    ".sh": "bash",
    ".bash": "bash",
    ".zsh": "bash",
    ".c": "c",
    ".h": "c",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".hpp": "cpp",
    ".rs": "rust",
    ".go": "go",
    ".java": "java",
    ".kt": "kotlin",
    ".rb": "ruby",
    ".lua": "lua",
    ".r": "r",
    ".sql": "sql",
    ".toml": "ini",
    ".ini": "ini",
    ".cfg": "ini",
    ".yml": "yaml",
    ".yaml": "yaml",
}


def drafts_file(opening: str) -> Path:
    """The reviewer's drafts on the review whose opening version is opening, rules 352 and 394, the version of its
    first commit, which no later write changes."""
    return common.repository_dir() / "drafts" / f"{opening}.json"


def ref(name: str) -> str:
    """Rules 114 and 342: the ref of the review of the name in the state repository, under the prefix of its family."""
    return store.review_ref(name)


class Found:
    """Rules 360, 427 and 434: this machine's clone of a review by its record, found when it is first asked for, so
    that what needs no code reads no clone: for a command run in cwd as command_clone finds it, and else, as for the
    server, as clone_of finds it."""

    def __init__(self, record: dict, cwd: Path | None = None, cat: issues.Catalog | None = None) -> None:
        self.record = record
        self.cwd = cwd
        self.cat = cat
        self.lock = threading.Lock()
        self.asked = False
        self.clone: Path | None = None

    def __call__(self) -> Path | None:
        with self.lock:
            if not self.asked:
                self.clone = clone_of(self.record) if self.cwd is None else command_clone(self.record, self.cwd, self.cat)
                self.asked = True
            return self.clone


@dataclass(frozen=True)
class Place:
    """Where one review is kept and where its code is, rules 111 and 120: the git directory that holds its ref, the
    store, the ref, the words a message names it by, and the git directory of this machine's clone of it, which
    holds its branch and base, None where it has none, rule 360, given or found when first asked for. Every read and
    write of the ref, its commits, trees and blobs goes to the store, and every read of the branch, the base and the
    code to the clone."""

    store: Path
    ref: str
    shown: str
    held: Path | None | Found

    @property
    def clone(self) -> Path | None:
        return self.held() if isinstance(self.held, Found) else self.held


def catalog_of(cat: issues.Catalog | None) -> issues.Catalog:
    """The catalog given, or else the one of what the state repository holds now, without stamps."""
    return issues.catalog(store.read(), stamps=False) if cat is None else cat


def tips() -> dict[str, str]:
    """Rules 114 and 343: the tip of every review ref of both families of the state repository, by name, as
    state.named_reviews names them; none before the state repository exists."""
    where = store.repository()
    return {} if where is None else store.reviews_of(where)


def records_of(where: Path, held: Mapping[str, str]) -> dict[str, dict | str]:
    """Rules 115 and 117: the record of each review ref given by the rest of its name with its tip, read in one batch,
    or why the ref is no review this version reads."""
    found = git.read_blobs(where, [f"{tip}:review.json" for tip in held.values()])
    return {name: issues.review_record(name, data) for name, data in zip(held, found, strict=True)}


def clone_of(record: dict) -> Path | None:
    """Rule 360: this machine's clone of a review, as chosen finds it in the registry, with each clone's local branch
    of the review read by itself."""
    return chosen(record, clones.read(), git.is_repository, lambda clone: git.ref_commit(clone, LOCAL + record["branch"]))


def chosen(record: dict, registry: Mapping[str, Sequence[str]], held: Callable[[Path], bool], tip_of: Callable[[Path], str | None]) -> Path | None:
    """Rule 360: this machine's clone of a review: of the clones of its product in the registry, in the order they
    were added, that have the review's branch as a local branch, the first whose branch holds its recorded head, the
    head itself or a descendant of it, else the first of them, so that a clone registered first that keeps an old
    branch of the name does not stand for the one the review was opened in; where none has the branch, the first of
    them that holds the recorded head, else the first clone of any other product, in the registry's order of products
    and clones, that holds the recorded head, since a commit names the code whatever product lists the clone; else
    None, where the review reads as one whose branch is gone. A review with no recorded head finds no clone of another
    product. Whether git reads a repository at a clone, and the commit a clone's local branch of the review points
    at, None where it has none, are held's and tip_of's to say, so that clone_of and the listing choose alike."""
    own = [Path(path) for path in registry.get(record["product"], [])]
    present = [clone for clone in own if held(clone)]
    branched = [(clone, tip) for clone in present if (tip := tip_of(clone)) is not None]
    head = record.get("head")
    if head is None or len(branched) == 1:
        return branched[0][0] if branched else None
    if branched:
        return next((clone for clone, tip in branched if tip == head or git.is_ancestor(clone, head, tip)), branched[0][0])
    others = (clone for product, paths in registry.items() if product != record["product"] for path in paths if held(clone := Path(path)))
    return next((clone for clone in chain(present, others) if git.object_type(clone, head) == "commit"), None)


class Registry:
    """Rules 360 and 428: this machine's clones as one listing reads them: the registry, read once, and of each clone
    whether git reads a repository there and its branches, local and remote, each asked once when first needed, so
    that every review's clone is chosen from them in memory and the listing's git starts do not grow with its
    reviews."""

    def __init__(self, registry: Mapping[str, Sequence[str]]) -> None:
        self.registry = registry
        self.present: dict[Path, bool] = {}
        self.refs: dict[Path, dict[str, str]] = {}

    def held(self, clone: Path) -> bool:
        if clone not in self.present:
            self.present[clone] = git.is_repository(clone)
        return self.present[clone]

    def branches(self, clone: Path) -> dict[str, str]:
        if clone not in self.refs:
            self.refs[clone] = git.refs(clone, *BRANCHES)
        return self.refs[clone]

    def clone(self, record: dict) -> Path | None:
        return chosen(record, self.registry, self.held, lambda clone: self.branches(clone).get(LOCAL + record["branch"]))


def review_clones(records: Mapping[str, dict], read: Registry) -> dict[str, Path | None]:
    """Rule 360: the clone each review, given by name with its record, is read in on this machine, as clone_of would
    find it, from the clones as read holds them: the one source of the clones that the listing reads and that its
    version watches, so that the two agree."""
    return {name: read.clone(record) for name, record in records.items()}


def place_of(name: str, cwd: Path | None = None, cat: issues.Catalog | None = None) -> Place:
    """Rules 114, 343, 360 and 434: the place of the review named in full, by a name of either form, in the state
    repository, with the clone its code is read in: for a command run in cwd the one command_clone finds, and else, as
    for the server, this machine's clone of it, None where it has none. Refused when there is no such review, and, as
    load refuses it, when this version does not read it."""
    where = store.repository()
    tip = None if where is None or not names.is_review_name(name) else git.ref_commit(where, ref(name))
    if where is None or tip is None:
        raise common.NotFound(f"there is no review {name}")
    found = records_of(where, {name: tip})[name]
    if isinstance(found, str):
        raise common.Refused(f"review {name} {found}")
    return Place(where, ref(name), f"review {name}", Found(found, cwd, cat))


def found(given: str, cat: issues.Catalog | None = None, cwd: Path | None = None) -> Place:
    """Rules 116, 346 and 434: the place of the review a name given on the command line names: in full, else the one
    review whose id it is, else the one whose words it is, else the one a branch names, with or without its round,
    among the review refs whose names follow a rule, as issues.lookup finds them, with the clone a command run in cwd
    reads its code in. Several at one step are refused with their names, and nothing named is refused in words that
    say how a review is named, so that an address of a version before 1.0.0, as REPO/N, names nothing and says so."""
    cat = catalog_of(cat)
    return place_of(issues.lookup(cat, "review", given), cwd, cat)


def remotes_of(clone: Path) -> list[tuple[str, str]]:
    """The remotes of the clone, its shared git directory, as their names and URLs, in the order its configuration
    gives them, every URL of a remote that has several, read from the clone's configuration alone, rule 425."""
    return [(key.removeprefix("remote.").removesuffix(".url"), url) for key, url in git.configured_by(REMOTE_URL, git_dir=clone)]


def clone_products(clone: Path, cat: issues.Catalog | None = None) -> tuple[list[str], bool]:
    """Rule 431: the products of the clone, its shared git directory: those whose lists in the registry hold it and
    whose file is on main, in the order of the registry, with True; where there are none, those whose origin is one
    repository with the URL of a remote of the clone, in the order of names, with False. A product the registry names
    whose file is gone counts for nothing, and the remotes are read only where the registry names none, so that a
    registered clone costs no git process here."""
    cat = catalog_of(cat)
    registered = [product for product in clones.products_of(clone) if product in cat.things["product"]]
    if registered:
        return registered, True
    return issues.unique(product for product, _, _ in issues.products_for(cat, remotes_of(clone))), False


def product_for_open(clone: Path, cat: issues.Catalog | None, given: str | None) -> tuple[str, dict | None]:
    """Rule 439: the product an open in the clone, its shared git directory, is for, and what the record keeps of how
    it was found: with given, as -p gives it, the product it names, in full, by its id or by its words, whatever the
    clone's remotes say; without, of the products of the clone, rule 431, the one the registry names, or of several
    it names the one whose origin is a remote of the clone; where it names none, the one product whose origin is a
    remote of the clone, with that remote and its URL, the first in the order of the clone's remotes where it fits
    several, which only then the record keeps in found. Refused where none fits, in no_product's words, and where
    several do, so that the opener names the product with -p. It never makes a product."""
    cat = catalog_of(cat)
    if given is not None:
        return issues.lookup(cat, "product", given), None
    products, registered = clone_products(clone, cat)
    if registered and len(products) == 1:
        return products[0], None
    fits = issues.products_for(cat, remotes_of(clone)) if products else []
    if registered:
        fitting = [product for product in issues.unique(product for product, _, _ in fits) if product in products]
        if len(fitting) != 1:
            raise common.Refused(f"{issues.joined(products)} are {'both' if len(products) == 2 else 'all'} products of this clone on this machine; name the product with -p")
        return fitting[0], None
    if not products:
        raise common.Refused(no_product(clone))
    if len(products) > 1:
        raise common.Refused(f"{issues.joined(products)} {'both' if len(products) == 2 else 'all'} have an origin that is a remote of this clone; name the product with -p")
    _, remote, url = fits[0]
    return products[0], {"remote": remote, "url": url}


# How a refusal says to name the product: an open, a worktree, a pull request and a clone take it with -p, and
# product register after its verb, rule 504.
WITH_P = "with -p"
BY_REGISTER = "with coduck product register PRODUCT"


def last_segment(url: str) -> str:
    """Rules 435 and 448: the last segment of a URL or a path, the title a product made from it takes: what follows
    its last slash or colon, without its closing slashes, a closing /.git and a closing .git, so that both
    https://example.test/ada/pond.git and /srv/git/pond/.git give pond."""
    kept = url.rstrip("/").removesuffix("/.git").removesuffix(".git")
    return re.split(r"[/:]", kept)[-1]


def no_product(clone: Path, how: str = WITH_P) -> str:
    """Rule 435: why an open, a register and a wrapper command that name no product refuse a clone, its shared git
    directory, that fits no product, saying how the command names one, and with the command that would make one: from
    the URL of its remote origin, or else of its first remote, without credentials, and a title of its last segment;
    or, for a clone with no remote, a title of the name of its folder. No command runs it: making a product is the
    user's."""
    remotes = remotes_of(clone)
    if not remotes:
        title = shlex.quote(last_segment(str(clone)))
        return f"no product fits this clone: it has no remote, and no product was named for it on this machine; name the product {how} once (coduck product list lists them), or make one with: coduck product new -t {title}, and name it {how}"
    url = issues.without_secrets(next((url for name, url in remotes if name == "origin"), remotes[0][1]))
    return f"no product fits this clone: no product has an origin that is a remote of it, and none was named for it on this machine; name the product {how} once (coduck product list lists them), or make one from this clone with: coduck product new -o {shlex.quote(url)} -t {shlex.quote(last_segment(url))}"


def open_of(records: Mapping[str, dict | str], branch: str, products: Collection[str] | None = None) -> dict[str, dict]:
    """The open reviews of the branch among the records, of the products given, or of any product, by name."""
    return {name: record for name, record in records.items() if isinstance(record, dict) and record["state"] == "open" and record["branch"] == branch and (products is None or record["product"] in products)}


def open_in(records: Mapping[str, dict | str], branch: str, products: Collection[str]) -> list[str]:
    """Rules 159, 431 and 433: the names of the open reviews of the branch among the records in one of the products of
    a clone, as clone_products gives them, in the order of names, whichever clone of the product opened them: the
    reviews a command without -r run in that clone takes the one of."""
    return sorted(open_of(records, branch, products), key=issues.order)


def holds_head(clone: Path, record: dict) -> bool:
    """Rules 360, 433 and 434: whether the clone holds the head the review recorded, by which a clone of no product
    of the review finds the review and reads its code; a review with no recorded head is held by no clone so."""
    return bool(record.get("head")) and git.object_type(clone, record["head"]) == "commit"


def checked_out(cwd: Path) -> str:
    """The branch checked out in cwd, refused when HEAD is detached."""
    branch = git.current_branch(cwd)
    if branch is None:
        raise common.Refused("HEAD is detached; name a review with -r REVIEW")
    return branch


def here(cwd: Path, before: Sequence[str], cat: issues.Catalog | None = None) -> Place:
    """Rules 116, 344, 433 and 434: the open review of the branch checked out in cwd in a product of the clone cwd is
    in, as clone_products finds them, whichever clone of the product opened it, a review opened before 1.5.0 among
    them by its record's product and branch, so that every clone of a product and every worktree of each shares it;
    where there is none, rule 360, the one open review of a branch of that name, of any product, whose recorded head
    the clone holds, since a commit names the code whatever product lists the clone, as for a review whose product is
    gone from main. Its code is read in that clone. Refused when HEAD is detached, when products of the clone each
    have one, when several fit by their recorded head, and, where none fits, as the clone fits no product or as none
    is open. Where the clone still keeps a review of the branch as versions before 1.0.0 kept one, numbered under one
    of the prefixes before, which the migration names, the refusal names its ref and says to migrate it."""
    branch = checked_out(cwd)
    clone = git.common_dir(cwd)
    cat = catalog_of(cat)
    products = clone_products(clone, cat)[0]
    records = records_of(store.path(), tips())
    fits = open_in(records, branch, products)
    if not fits:
        held = sorted((name for name, record in open_of(records, branch).items() if holds_head(clone, record)), key=issues.order)
        if len(held) > 1:
            raise common.Refused(f"branch {branch} has {len(held)} open reviews this clone may be of: {issues.joined(held)}; name the review with -r")
        if held:
            return place_of(held[0], cwd, cat)
    if not products:
        raise common.Refused(f"this clone fits no product, so its branch {branch} names no review here; name the review with -r REVIEW, or the clone's product once with coduck product register PRODUCT")
    if not fits:
        kept = kept_before(clone, branch, before)
        named = f"product {products[0]}" if len(products) == 1 else f"products {issues.joined(products)}"
        raise common.Refused(f"branch {branch} has no open review of {named}" + ("" if kept is None else f", which this clone still keeps {kept} from before 1.0.0; run coduck state migrate"))
    if len(fits) > 1:
        opened = open_of(records, branch, products)
        held = issues.joined([opened[name]["product"] for name in fits])
        raise common.Refused(f"branch {branch} has an open review in each of products {held}: {issues.joined(fits)}; name the review with -r")
    return place_of(fits[0], cwd, cat)


def clone_found(place: Place) -> Path | None:
    """Rule 432: the clone the place reads its code in, found now, so that a command that reads no code, as wait does,
    puts the clone it runs in in the registry where it finds its review there, and refuses a registry it cannot read,
    as every command does."""
    return place.clone


def clone_at(cwd: Path) -> Path | None:
    """The clone cwd is in, its shared git directory, None where cwd is in none."""
    try:
        return git.common_dir(cwd)
    except git.GitError:
        return None


def command_clone(record: dict, cwd: Path, cat: issues.Catalog | None = None) -> Path | None:
    """Rule 434: the clone a command run in cwd reads the review's code in: the clone cwd is in, where it has the
    review's branch as a local branch and is one of the clones of the review's product, by clone_products, which then
    enters the registry among the product's clones, rule 432, or fits no product of the review and has its recorded
    head on that branch, as here found the review from it, which enters no registry; elsewhere, and outside every clone, this
    machine's clone of the review, as clone_of chooses it, as for the server, rule 360."""
    clone = clone_at(cwd)
    tip = None if clone is None else git.ref_commit(clone, LOCAL + record["branch"])
    if clone is not None and tip is not None:
        if record["product"] in clone_products(clone, cat)[0]:
            clones.add(record["product"], clone)
            return clone
        # A branch of the same name in a clone of something else is another branch, though the clone may hold the commit.
        if holds_head(clone, record) and git.is_ancestor(clone, record["head"], tip):
            return clone
    return clone_of(record)


def kept_before(clone: Path, branch: str, before: Sequence[str]) -> str | None:
    """The first ref PREFIX N of the clone, by the order of the prefixes given and then by number, whose review.json,
    in whatever format, names the branch; None when there is none."""
    found = git.refs(clone, *before) if before else {}
    numbered = sorted((at, int(number), ref, tip) for ref, tip in found.items() for at, prefix in enumerate(before) if (number := ref.removeprefix(prefix)) != ref and number.isascii() and number.isdigit())
    records = git.read_blobs(clone, [f"{tip}:review.json" for *_, tip in numbered])
    return next((ref for (_, _, ref, _), data in zip(numbered, records, strict=True) if (record := issues.record_object(data)) is not None and record.get("branch") == branch), None)


def record_of(place: Place, data: bytes) -> dict:
    """The review's review.json, refused with a reason that names the review when it is no JSON object."""
    record = issues.record_object(data)
    if record is None:
        raise common.Refused(f"{place.shown} {issues.NO_OBJECT}")
    return record


def format_in(place: Place, record: dict) -> int:
    """The format the review's record states, format 1 when it states none, as everything written before reviews
    recorded their format; refused when what it states is no format."""
    found = issues.stated_format(record)
    if found is None:
        raise common.Refused(f"{place.shown} {issues.format_problem(record)}")
    return found


def readable(place: Place, record: dict) -> dict:
    """The record, refused when it is in another format than this version reads, rules 46 and 117."""
    why = issues.format_problem(record)
    if why is not None:
        raise common.Refused(f"{place.shown} {why}")
    return record


def thread_file(tid: str) -> str:
    return f"threads/{tid}.jsonl"


def parse_events(data: bytes | None) -> list[dict]:
    return [json.loads(line) for line in (data or b"").decode().split("\n") if line.strip()]


def ids_under(files: Mapping[str, object], folder: str, suffix: str) -> set[str]:
    return {path.removeprefix(folder).removesuffix(suffix) for path in files if path.startswith(folder) and path.endswith(suffix)}


@dataclass(frozen=True)
class Snapshot:
    """One commit of a review ref and the files of its tree."""

    commit: str
    blobs: dict[str, str]
    files: dict[str, bytes]

    @property
    def review(self) -> dict:
        return json.loads(self.files["review.json"])

    @property
    def description(self) -> str:
        return self.files[DESCRIPTION].decode()

    def threads(self) -> dict[str, list[dict]]:
        return {tid: parse_events(self.files[thread_file(tid)]) for tid in sorted(ids_under(self.files, "threads/", ".jsonl"))}

    def edits(self) -> list[dict]:
        """Every edit, its record and its patch, in the order they were made. An edit recorded before edits could
        add or remove a file changes one, and one recorded before edits were numbered comes first."""
        found = [
            {"id": eid, "change": "edit", "seq": 0, **json.loads(self.files[f"edits/{eid}.json"]), "patch": self.files.get(f"edits/{eid}.patch", b"").decode(errors="replace")}
            for eid in sorted(ids_under(self.files, "edits/", ".json"))
        ]
        return sorted(found, key=lambda edit: edit["seq"])


def note_file(nid: str) -> str:
    return f"notes/{nid}.json"


def record_in(place: Place, data: bytes | None, what: str) -> dict:
    """A record of the review kept in a file of its own, named by what, refused with a reason that names both when
    the review has no such file or holds one that is no JSON object."""
    if data is None:
        raise common.NotFound(f"the review has no {what}")
    try:
        record = json.loads(data)
    except ValueError:
        record = None
    if not isinstance(record, dict):
        raise common.Refused(f"{place.shown} holds a {what} that is no JSON object")
    return record


def note_record(place: Place, files: Mapping[str, bytes], nid: str) -> dict:
    """Note nid of the review, rule 56."""
    return record_in(place, files.get(note_file(nid)), f"note {nid}")


def notes_of(place: Place, files: Mapping[str, bytes]) -> list[dict]:
    """The notes among the review's files, each with its id, in the order they were added, so that a changed note
    keeps its place: rule 56."""
    found = [{"id": nid} | note_record(place, files, nid) for nid in sorted(ids_under(files, "notes/", ".json"))]
    return sorted(found, key=lambda note: note["seq"])


def spec_file(sid: str) -> str:
    return f"specs/{sid}.json"


def spec_record(place: Place, files: Mapping[str, bytes], sid: str) -> dict:
    """Run specification sid of the review, rule 73."""
    return record_in(place, files.get(spec_file(sid)), f"run specification {sid}")


def specs_of(place: Place, files: Mapping[str, bytes]) -> list[dict]:
    """The run specifications among the review's files, each with its id, in the order they were made, rule 73."""
    found = [{"id": sid} | spec_record(place, files, sid) for sid in sorted(ids_under(files, "specs/", ".json"))]
    return sorted(found, key=lambda spec: spec["seq"])


def newest_note(notes: list[dict]) -> dict | None:
    """The note added or changed last, the one added later of two in one second."""
    return max(notes, key=lambda note: (note.get("changedAt", note["at"]), note["seq"]), default=None)


def snapshot(git_dir: Path, commit: str) -> Snapshot:
    blobs = git.list_tree(git_dir, commit)
    contents = git.read_blobs(git_dir, list(blobs.values()))
    return Snapshot(commit, blobs, {path: data for path, data in zip(blobs, contents, strict=True) if data is not None})


def head_of(place: Place) -> str:
    """The newest commit of the review's ref, its version."""
    commit = git.ref_commit(place.store, place.ref)
    if commit is None:
        raise common.NotFound(f"there is no {place.shown}")
    return commit


def tip_of(place: Place) -> Snapshot:
    """The review's newest commit in whatever format it is in, for a migration."""
    return snapshot(place.store, head_of(place))


def load(place: Place) -> Snapshot:
    """The review's newest commit, refused when the review is in another format than this version reads."""
    current = tip_of(place)
    readable(place, record_of(place, current.files.get("review.json", b"")))
    return current


def dump(record: dict) -> bytes:
    return (json.dumps(record, indent=2, ensure_ascii=False) + "\n").encode()


def commit_change(
    place: Place,
    parent: Snapshot | None,
    changes: Mapping[str, bytes | None],
    action: str,
    by: common.Writer,
    action_id: str | None = None,
    over: Mapping[str, object] | None = None,
) -> str:
    """A review ref commit of the changes on top of parent, a file's new content or None for a file that goes,
    authored by the writer's screen name, whose message names the action on its first line, the only line a reader
    takes, rule 351: then one line of JSON, what the action was made over, for a reader of the history; and as git
    trailers the recorded span of the record after the commit, its head and merge base, each left out where there is
    none, so that every action says which code it covered and no write reads a clone to make its commit; the action
    id given, or a new one; the side that wrote it, the name it was posted through when a command wrote it for the
    reviewer, and the version of CoDuck that wrote it. A record of a format before 9, which only a migration writes,
    records no span, and its commit names the span the clone gives, read as that format holds its base, rule 120.
    Its objects are written in the store, rule 111."""
    return built(place, parent, changes, action, by, action_id, over).commit


def built(
    place: Place,
    parent: Snapshot | None,
    changes: Mapping[str, bytes | None],
    action: str,
    by: common.Writer,
    action_id: str | None = None,
    over: Mapping[str, object] | None = None,
    when: int | None = None,
    version: str | None = None,
) -> Snapshot:
    """The commit that commit_change makes, with the files of its tree. Where when gives a time in seconds since the
    epoch, it is the commit of an entry: both its dates are that time and its Coduck trailer names version, the
    CoDuck that made the entry, so that a commit made again of the same entry on the same parent is the same commit
    whichever CoDuck makes it, rule 358."""
    blobs = dict(parent.blobs) if parent else {}
    files = dict(parent.files) if parent else {}
    written = {path: data for path, data in changes.items() if data is not None}
    for path, sha in zip(written, git.hash_blobs(place.store, list(written.values())), strict=True):
        blobs[path] = sha
        files[path] = written[path]
    for path, data in changes.items():
        if data is None:
            blobs.pop(path, None)
            files.pop(path, None)
    record = json.loads(files["review.json"])
    between = recorded_of(record) if named_base(record) else span(place.clone, record)
    named = (("Head", between.head), ("Merge-Base", between.start), ("Action", action_id or common.action_id()), ("Role", by.role), ("Through", by.through), ("Coduck", common.package_version() if when is None else version))
    message = common.commit_message(f"{action} by {by.name}", over or {}, named)
    dates = None if when is None else (f"{when} +0000", f"{when} +0000")
    return Snapshot(git.commit_tree(place.store, git.write_tree(place.store, blobs), [parent.commit] if parent else [], message, by.name, dates=dates), blobs, files)


def update(
    place: Place,
    by: common.Writer,
    action: str,
    change: Callable[[Snapshot], Mapping[str, bytes | None]],
    read: Callable[[Place], Snapshot] = load,
    over: Mapping[str, object] | Callable[[Snapshot], Mapping[str, object]] | None = None,
) -> str:
    """Adds one commit to the review's ref that is no entry of the log of actions, as a migration's, rule 393, made
    by change from the ref's newest commit as read gives it, named by one action id however often it is made, and
    made over what over gives, or what it reads of the commit the change is made on, rule 351; and makes it again
    from the new newest commit whenever another writer moved the ref first. A change of nothing adds no commit."""
    made = common.action_id()

    def make() -> tuple[str | None, str]:
        current = read(place)
        changes = change(current)
        made_over = over if over is None or isinstance(over, Mapping) else over(current)
        return current.commit, built(place, current, changes, action, by, made, made_over).commit if changes else current.commit

    return store.version_at(place.store, swapped(place.store, place.ref, make))


def writes_first(by: common.Writer, action: str) -> bool:
    """Rules 354 and 357: whether a write records the remote and the head first: one of the author's side that is no
    head and no remote itself."""
    return by.role == common.AGENT and action not in (HEAD, REMOTE)


def first_writes(place: Place, record: dict, remote: bool = True) -> list[tuple[str, dict, dict]]:
    """What a write of the author's side records first, each an entry of its own, as its kind, its inputs and what it
    is made over: where the record names no remote, and remote holds, the one the branch's upstream in this machine's
    clone names, rule 357, which a ready leaves to the remote it checks, so that a ready refused records none, rule
    458 of the commands; then, on an open review, the head the branch moved to there, with its merge base, where
    moved_head finds one, rule 354."""
    found: list[tuple[str, dict, dict]] = []
    clone = place.clone
    upstream = None if clone is None or not remote or "remote" in record else upstream_of(clone, record["branch"])
    if upstream is not None:
        found.append((REMOTE, {"remote": upstream}, {"remote": None}))
        record = record | {"remote": upstream}
    moved = moved_head(clone, record)
    if moved is not None:
        found.append((HEAD, {"head": moved.head, "mergeBase": moved.start}, span_over(record)))
    return found


def span_over(record: Mapping[str, object]) -> dict[str, object]:
    """Rules 354 and 356: what a head and a change of base are made over: the recorded span and the base, its name
    and its remote as one value, base_value."""
    return {"head": record["head"], "mergeBase": record["mergeBase"], "base": base_value(record)}


def moved_head(clone: Path | None, record: dict) -> Span | None:
    """Rule 354: the span a write of the author's side records first, None where it records none: on an open review
    whose clone here has its branch as a local branch at a head that is neither the recorded head nor one of its
    ancestors, while the clone holds the recorded head, or the record has none. So a branch behind the recorded head
    records nothing, a clone that lacks the recorded head records nothing, and a rebased branch is recorded."""
    if clone is None or record["state"] != "open":
        return None
    head, held = git.ref_commit(clone, LOCAL + record["branch"]), record["head"]
    if head is None or head == held:
        return None
    if held is not None and (git.object_type(clone, held) != "commit" or git.is_ancestor(clone, head, held)):
        return None
    return recorded_span(clone, record["branch"], record["base"], record.get("baseRemote"))


def swapped(git_dir: Path, name: str, make: Callable[[], tuple[str | None, str]]) -> str:
    """Sets the ref of the full name to the commit that make builds, on the condition that the ref still holds what
    make built it on, and has make build it again whenever another writer moved the ref first. make answers what the
    ref held when it read it, None for no ref, and the commit to set, or what the ref held for a change of nothing,
    which writes nothing. Answers what the ref holds after."""
    failure = None
    for _ in range(common.ATTEMPTS):
        old, new = make()
        if new == old:
            return new
        try:
            git.update_ref(git_dir, name, new, old)
            common.signal()
            return new
        except git.GitError as error:
            failure = error
        common.pause()
    raise common.Refused(f"could not update {name}: {failure}")


def entry_of(by: common.Writer, kind: str) -> dict:
    """Rule 380: a new entry of the log of actions of a write of a review, made by the log's one maker of entries;
    its parts follow."""
    return actions.entry(by, kind, [])


def writer_of(entry: Mapping) -> common.Writer:
    return store.writer_of(entry)


def part_of(place: Place, kind: str, inputs: Mapping | None = None, over: Mapping | None = None, made: Mapping | None = None) -> dict:
    """Rule 380: a part of an entry on the review's ref: the word its commit's subject starts with, what the write was
    given and copied, by value, what it was made over and what it made, the keys model.Part names for each kind."""
    return {"ref": place.ref, "kind": kind, "inputs": dict(inputs or {}), "over": dict(over or {}), "made": dict(made or {})}


def modelled(part: Mapping) -> model.Part:
    return model.Part(part["kind"], part["inputs"], part["over"], part["made"])


def entry_event(kind: str, entry: Mapping, **fields: object) -> dict:
    """An event of the entry's writer at the entry's time, so that applying the entry again writes it again, rule 358."""
    return event(kind, writer_of(entry), when=entry["at"], **fields)


def thread_now(events: list[dict]) -> dict:
    """Rule 369: a thread as a landing rule reads it: how many messages it holds, whether it is resolved, the id of
    each message, or for a message of before its place, and the message each apply named."""
    messages = [e for e in events if e["type"] == "message"]
    return {"messages": len(messages), "resolved": thread_state(events) == "resolved", "ids": [m.get("id", at) for at, m in enumerate(messages)], "applied": [e["message"] for e in events if e["type"] == "apply"]}


def kept_records(files: Mapping[str, bytes], folder: str) -> dict[str, dict]:
    """The notes or the run specifications among the review's files by id, each as the JSON object it holds, an
    empty one where it holds none, so that one this version cannot read is there all the same."""
    return {rid: issues.record_object(files.get(f"{folder}{rid}.json")) or {} for rid in ids_under(files, folder, ".json")}


def now_of(place: Place, current: Snapshot | None, status: tuple[str | None, str | None] = (None, None)) -> model.Review:
    """Rule 369: the review as it is where a part would apply, at current, None where its ref does not exist, for its
    landing rule: its record, with the base as one value with its remote, rule 356, its description and the id git
    gives its text, its threads, the state of each edit, the text of each note and the fields of each run
    specification, the marks needs input of its conversation, and the state it reads with the approving Post all,
    which status gives where a part asks for them, as a ready does."""
    name = store.review_name(place.ref) or place.ref
    if current is None:
        return model.Review(name=name, exists=False)
    record, files, threads = current.review, current.files, current.threads()
    edits = {eid: state for eid in ids_under(files, "edits/", ".json") if (state := edit_state(files, eid)) is not None}
    notes = {nid: note["text"] if isinstance(note.get("text"), str) else "" for nid, note in kept_records(files, "notes/").items()}
    specs = {sid: {key: spec.get(key) for key in ("name", "python", "requirements")} for sid, spec in kept_records(files, "specs/").items()}
    marks = sum(1 for e in threads.get(CONVERSATION, []) if e["type"] == NEEDS_INPUT)
    return model.Review(
        name=name,
        record=record | {"base": base_value(record)},
        description=current.description,
        blob=current.blobs.get(DESCRIPTION),
        threads={tid: thread_now(events) for tid, events in threads.items()},
        edits=edits,
        notes=notes,
        specs=specs,
        marks=marks,
        status=status[0],
        approval=status[1],
    )


def approval_now(place: Place, current: Snapshot) -> tuple[str | None, str | None]:
    """Rule 370: the state the review reads at current, from its history, and the Post all it reads approved or ready
    by, by its action id or, of before, its commit, None where it reads neither."""
    chain = changes(place.store, {place.ref: current.commit})[place.ref]
    found = state_of(place.store, current, chain)
    if found not in (APPROVED, READY):
        return found, None
    read = model.reading(current.review, chain, current.threads().get(CONVERSATION, []))
    approving = chain[max(at for at, verdict in read.verdicts.items() if verdict == "approve")]
    return found, approving.action_id or approving.sha


class Conflict(issues.Stale):
    """Rule 371: a description changed on both sides in the same lines: the words of rule 370 with git's merged text,
    the description now, the merged text with git's markers and, for a drafted describe, the draft's id. A replay that
    holds it keeps the merged text and the description it was merged with (shows), rule 475, so that its mending is
    made over that description and merged with what came after it."""

    def __init__(self, words: str, conflict: str, value: str, draft: str | None = None) -> None:
        super().__init__(words, value, conflict)
        self.draft = draft
        self.shows = {"conflict": conflict, "value": value}


def merged_describe(place: Place, part: Mapping, description: str) -> dict:
    """Rule 371: a describe whose text it was made over is not the description now, merged by lines with git
    merge-file, outside the model, that text the base, the describe's text this instance's side and the description
    the other: made over the description now with the merged text where the merge is clean, which then lands; refused
    with the merged text and its markers where it conflicts."""
    landing = model.merged(git.merge_file(place.store, part["over"]["text"], part["inputs"]["text"], description, (model.WORDS["ours"], model.WORDS["base"], model.WORDS["theirs"])))
    if landing.verdict == model.HELD:
        raise Conflict(landing.reason or "", landing.text or "", description, part["inputs"].get("draft"))
    return {**part, "inputs": {**part["inputs"], "text": landing.text}, "over": {"text": description}}


def landed(place: Place, part: Mapping, now: model.Review) -> tuple[model.Landing, Mapping]:
    """Rules 369 to 371: what the part's landing rule answers on the review as it is now, and the part as it lands:
    where a text was changed on both sides, the describe, or the drafted describe of a Post all, merged by lines and
    judged again, each drafted part on what the drafts before it made."""
    landing = model.lands(modelled(part), now)
    if landing.verdict != model.MERGE:
        return landing, part
    if part["kind"] == "describe":
        merged = merged_describe(place, part, now.description)
        return model.lands(modelled(merged), now), merged
    drafts, built_now = [], now
    for drafted in part["inputs"]["drafts"]:
        one = model.lands(modelled(drafted), built_now)
        if one.verdict == model.MERGE and drafted["kind"] == "describe":
            drafted = merged_describe(place, drafted, built_now.description)
            one = model.lands(modelled(drafted), built_now)
        if one.verdict == model.LANDS:
            built_now = model.after(modelled(drafted), built_now)
        drafts.append(drafted)
    again = {**part, "inputs": {**part["inputs"], "drafts": drafts}}
    return model.lands(modelled(again), now), again


def over_line(part: Mapping, like: str | None) -> dict:
    """Rule 351: what the part was made over as its commit's message names it, a text by the id git gives it as a
    blob, and for a Post all what each of its drafts was made over, then what the page showed."""
    over = dict(part["over"])
    if part["kind"] == "post":
        return {"drafts": [over_line(drafted, like) for drafted in part["inputs"]["drafts"]]} | over
    if part["kind"] in ("describe", NOTE) and isinstance(over.get("text"), str):
        over["text"] = git.blob_named(over["text"], like)
    return over


def subject_of(part: Mapping) -> str:
    return f"open review {store.review_name(part['ref']) or part['ref']}" if part["kind"] == "open" else part["kind"]


def applied(place: Place, entry: Mapping, part: Mapping, current: Snapshot | None, now: model.Review | None = None, landing: tuple[model.Landing, Mapping] | None = None) -> Snapshot:
    """Rules 358, 369 and 389: the commit a part of an entry makes on the review as current holds it, None where its
    ref does not exist, made of the entry alone, its ids, its times, its writer and what it copied, so that it is the
    same commit on the same parent whenever it is made, and the same function judges it when it is made and on
    replay: refused with its landing rule's words where it does not land there, with its tree unchanged where it
    changes nothing, and with the merged text where a text changed on both sides merges cleanly. now is the review as
    the rule reads it, read of current where it is not given; landing is what the rule answered there, asked where it
    is not given. Moves no ref."""
    if now is None:
        now = now_of(place, current, approval_now(place, current) if part["kind"] == READY and current is not None else (None, None))
    verdict, lands_as = landed(place, part, now) if landing is None else landing
    if verdict.verdict == model.HELD:
        raise common.Refused(verdict.reason or "")
    changes = {} if verdict.verdict == model.NOTHING else CHANGES[part["kind"]](place, {} if current is None else current.files, entry, lands_as, now)
    return built(place, current, changes, subject_of(part), writer_of(entry), entry["id"], over_line(part, None if current is None else current.commit), common.seconds(entry["at"]), entry.get("coduck"))


def applied_part(git_dir: Path, entry: dict, part: dict, parent: str | None) -> str:
    """Rules 383 and 389: the commit a part of a review's entry makes on parent, None for a ref that does not exist
    yet, as recovery and the replay build it again. Refused with the words of its landing rule where it does not land;
    moves no ref and touches no draft, which recovery takes out once the ref moved (consumed, FINISHED)."""
    place = Place(git_dir, part["ref"], f"review {store.review_name(part['ref']) or part['ref']}", None)
    return applied(place, entry, part, None if parent is None else snapshot(git_dir, parent)).commit


def consumed(entry: Mapping, durable: bool = False) -> None:
    """Rule 395: takes the drafts a Post all's entry consumes out of the reviewer's drafts, under the one lock, once
    the review's ref holds the entry's commit, as the write and the recovery that finishes it do, so that no draft is
    lost and none is posted twice; those gone already are passed over. Where durable, as recovery asks, the drafts
    file and its folder are made durable also where nothing changed, since the write that stopped may have changed
    them and not made them durable."""
    named = entry.get("drafts")
    if not isinstance(named, Mapping) or not named:
        return
    with held_drafts(named["opening"]) as drafts:
        drafts[:] = [draft for draft in drafts if draft.get("id") not in named["ids"]]
    if durable:
        drafts_synced(named["opening"])


def restored(entry: Mapping, durable: bool = False) -> None:
    """Rules 390 and 395: the drafts a Post all's entry consumed put back among the reviewer's drafts of its review,
    the one its ref holds now (restored_under), each as it was, in their order, before those made since, but one that
    is there already, so that putting them back twice puts them back once. Where durable, as recovery asks, the drafts file and its folder are made durable also
    where nothing changed."""
    named = entry.get("drafts")
    if not isinstance(named, Mapping) or not named:
        return
    opening = restored_under(entry, named)
    with held_drafts(opening) as drafts:
        there = {draft.get("id") for draft in drafts}
        drafts[:0] = [draft for draft in named["items"] if draft.get("id") not in there]
    if durable:
        drafts_synced(opening)


def restored_under(entry: Mapping, named: Mapping) -> str:
    """Rules 390 and 395: the opening version whose drafts the drafts of a held Post all go back to: that of the
    review its ref holds now, another than the one it was posted on where its open was held because another instance
    opened the review, whose drafts joined that one's, and the one it was posted on where the ref holds none."""
    ref = entry["parts"][0]["ref"]
    where = store.path()
    tip = git.read_anew(where, [ref]).get(ref)
    return named["opening"] if tip is None else store.version_at(where, git.root_commit(where, tip))


def drafts_synced(opening: str) -> None:
    """Rules 384 and 395: the drafts file of the opening, where there is one, and its folder, made durable as they are,
    an fsync each; a failure is raised, so that recovery's step fails and the next holder of the lock finishes it."""
    path = drafts_file(opening)
    for where in (path, path.parent):
        if not where.exists():
            continue
        handle = os.open(where, os.O_RDONLY)
        try:
            os.fsync(handle)
        finally:
            os.close(handle)


def joined(entry: Mapping) -> None:
    """Rules 389 and 395: once a replay held back an open because its review exists, its ref holding a review of
    another opening version, the reviewer's drafts kept under the open's version join, in their order, those of the
    review that exists, after them, under the lock the replay holds; a draft that is there already is passed over and
    the open's drafts file is taken away after, so that joining twice, as recovery may, joins once and loses none.
    Both files and their folder are made durable also where nothing changed, since a step that stopped may have
    changed them and not made them durable."""
    part = next((part for part in entry["parts"] if part.get("kind") == "open"), None)
    if part is None:
        return
    where = store.path()
    tip = git.read_anew(where, [part["ref"]]).get(part["ref"])
    if tip is None:
        return
    opening = store.version_at(where, git.root_commit(where, tip))
    if opening == entry["id"]:
        return
    with held_drafts(opening) as there:
        known = {draft.get("id") for draft in there}
        there.extend(draft for draft in read_drafts(entry["id"]) if draft.get("id") not in known)
    drafts_synced(opening)
    left = drafts_file(entry["id"])
    if left.exists():
        left.unlink()
        common.signal()
    drafts_synced(entry["id"])


def drafts_back(eid: str) -> dict:
    """Rule 390: a held Post all put back among the reviewer's drafts of its review, each as it was, and its entry
    dropped from the log, under the one lock, as one step: the record back first, durable, so that the next holder of
    the lock finishes a step that stopped before its drop (RESTORE), and no stop leaves both the drafts and the held
    Post all to post; answers the review's name and how many drafts went back. Refused where the held action is no
    Post all."""
    with actions.locked():
        entry = actions.held_entry(eid).entry
        if entry.get("kind") != "post":
            raise common.Malformed(f"action {eid} is no Post all, so it holds no drafts to put back")
        named = entry.get("drafts") or {}
        there = {draft.get("id") for draft in read_drafts(restored_under(entry, named))} if named else set()
        actions.back(eid)
        restored(entry)
        actions.drop(eid)
        count = sum(1 for draft in named.get("items", []) if draft.get("id") not in there)
        ref = entry["parts"][0]["ref"]
        return {"review": store.review_name(ref) or ref, "drafts": count}


# A maker of a part of a write: given the review as the parts before it leave it and the entry the part goes into,
# its part, or its part with the review it is judged on, or None where it writes nothing.
type Maker = Callable[[Snapshot, dict], dict | tuple[dict, model.Review] | None]


def written(place: Place, by: common.Writer, kind: str, *makers: Maker, drafts: Mapping | None = None) -> tuple[str, dict | None]:
    """Rules 354, 369, 381, 382 and 395: a write of the review made now, under the one lock, on its ref as it is, as
    made_now makes its entries: each appended to the log, durable, then its ref set to its commit on the condition
    that the ref still holds what it was made on, and the mark written; the write's own consumes the drafts given.
    Where a hand moved the ref meanwhile, the entry that met it leaves the log and the write is made again from the
    ref as it is then, as a compare and swap is made again. A refusal of the write's own part is raised once the ref
    holds the first entries. Answers the version of the ref after it and the write's own part, None where it made
    none."""
    with actions.locked():
        for _ in range(common.ATTEMPTS):
            current, firsts, own, refusal = made_now(place, by, kind, makers, drafts)
            made_on, chain = current.commit, [*firsts, *own]
            for entry, made in chain:
                if not settled(place, entry, made, made_on):
                    break
                made_on = made.commit
            else:
                if refusal is not None:
                    raise refusal
                return (chain[-1][0]["id"] if chain else store.version_at(place.store, current.commit)), (own[-1][0]["parts"][0] if own else None)
            common.pause()
    raise common.Refused(f"could not update {place.ref}: another hand moved it at every try")


def made_now(place: Place, by: common.Writer, kind: str, makers: Sequence[Maker], drafts: Mapping | None) -> tuple[Snapshot, list[tuple[dict, Snapshot]], list[tuple[dict, Snapshot]], common.Refused | None]:
    """Rules 354, 369 and 370: the entries of a write made now on the review as load reads it, each with the commit
    it makes, built and moving no ref: before a write of the author's side, the remote and the head it records first,
    each an entry of its own; then the parts the makers make, each on the review as the parts before it leave it, the
    last the write's own, each judged by its landing rule there. Where one does not land, it is refused at once with
    the rule's words and none of the makers' parts makes an entry, while the first entries stay, with the refusal
    beside them where there are any; a part that changes nothing makes no entry. A maker raises the refusals that come
    before the landing rule."""
    current = load(place)
    top, firsts = current, []
    if writes_first(by, kind):
        for first, inputs, over in first_writes(place, current.review, kind != READY):
            entry = entry_of(by, first)
            entry["parts"].append(part_of(place, first, inputs, over))
            top = applied(place, entry, entry["parts"][0], top)
            firsts.append((entry, top))
    own: list[tuple[dict, Snapshot]] = []
    try:
        for make in makers:
            entry = entry_of(by, kind)
            made = make(own[-1][1] if own else top, entry)
            if made is None:
                continue
            part, now = made if isinstance(made, tuple) else (made, now_of(place, own[-1][1] if own else top))
            landing = model.lands(modelled(part), now)
            if landing.verdict == model.HELD:
                raise common.Refused(landing.reason or "")
            if landing.verdict == model.NOTHING:
                continue
            verdict, lands_as = landed(place, part, now)
            # A text merged by lines into the description as it is changes nothing, rule 371.
            if verdict.verdict == model.NOTHING:
                continue
            if lands_as is not part and part["kind"] == "describe":
                part["made"]["text"] = lands_as["inputs"]["text"]
            entry |= {"kind": part["kind"], "parts": [part]}
            own.append((entry, applied(place, entry, part, own[-1][1] if own else top, now, (verdict, lands_as))))
    except common.Refused as error:
        if not firsts:
            raise
        return current, firsts, [], error
    if own and drafts is not None:
        own[-1][0]["drafts"] = dict(drafts)
    return current, firsts, own, None


def settled(place: Place, entry: dict, made: Snapshot, parent: str) -> bool:
    """Rules 381 and 395: one entry made now, whose commit made was built on parent: appended to the log and durable,
    the ref set to its commit on the condition that it still holds parent, then the drafts it consumes taken out, and
    the mark written, so that the drafts leave only once the ref holds their commit: where taking them out fails, the
    entry stays unmarked and the next holder's recovery takes them out (FINISHED). Where a hand moved the ref
    meanwhile, the entry, which no ref holds, leaves the log, and it answers False."""
    actions.append(entry)
    try:
        git.update_ref(place.store, place.ref, made.commit, parent)
    except git.GitError:
        actions.withdrawn()
        return False
    consumed(entry)
    actions.applied()
    return True


def title_of(description: str) -> str:
    lines = [line for line in description.split("\n") if line.strip()]
    title = re.sub(r"^#+", "", lines[0].strip()).strip() if lines else ""
    if not title:
        raise common.Malformed("the description has no first line to take the title from")
    return title


def short_ref(ref: str) -> str:
    """A base as the page and the command show it: its full name without refs/heads/ or refs/remotes/."""
    return next((ref.removeprefix(prefix) for prefix in BRANCHES if ref.startswith(prefix)), ref)


def branch_ref(git_dir: Path, name: str) -> str | None:
    """The full name of the local or remote tracking branch that a short or full name names, or None.

    A short name is looked up as git looks one up, as a local branch before a remote tracking branch; a symbolic ref
    names the branch it points at, so that origin's HEAD names the branch it is, as a base must.
    """
    for ref in [name] if name.startswith(BRANCHES) else [prefix + name for prefix in BRANCHES]:
        found = git.symbolic_target(git_dir, ref) or ref
        if found.startswith(BRANCHES) and git.ref_commit(git_dir, found) is not None:
            return found
    return None


def tracked_base(git_dir: Path, ref: str) -> tuple[str, str | None]:
    """Rule 356: the base that the full ref of a local or remote tracking branch of the clone names, as a record keeps
    it: the branch's name, by names.base_name with the remote of the clone whose name the ref starts with, the longest
    where several do, and for a remote's branch that remote's URL without credentials, its first where it has
    several. A remote tracking branch of no remote of the clone with a URL is refused, since the record could not
    say whose branch it is."""
    if ref.startswith(LOCAL):
        return names.base_name(ref, None), None
    remotes = sorted((remote for remote in git.remotes(git_dir) if ref.startswith(f"refs/remotes/{remote}/")), key=len)
    urls = [url for remote, url in remotes_of(git_dir) if remotes and remote == remotes[-1]]
    if not urls:
        raise common.Refused(f"{short_ref(ref)} is the branch of no remote of this clone with a URL, so the review cannot name whose branch it is; add the remote or name another base")
    return names.base_name(ref, remotes[-1]), issues.without_secrets(urls[0])


def base_of(git_dir: Path, name: str | None) -> tuple[str, str | None]:
    """The base a review is opened against, rules 15 and 356: the branch named, by a short name or a full ref, or
    else origin's HEAD, main or master, found as branch_ref finds it, and kept as tracked_base gives it, its name and,
    for a remote's branch, the remote's URL."""
    if name is not None:
        found = branch_ref(git_dir, name)
        if found is None:
            raise common.Refused(f"there is no local or remote tracking branch {name} to review against")
        return tracked_base(git_dir, found)
    for default in ("refs/remotes/origin/HEAD", "main", "master"):
        found = branch_ref(git_dir, default)
        if found is not None:
            return tracked_base(git_dir, found)
    raise common.Refused("origin has no HEAD and there is no main or master branch; name the base with -b")


def base_in(clone: Path, base: str, remote: str | None) -> tuple[str, str] | None:
    """Rule 356: the full ref the clone resolves a review's base to, with its commit: a base of a remote, whose URL
    remote is, as refs/remotes/R/BASE of the first remote R of the clone, in the order of its configuration, whose
    URL is one repository with it and that has it; a base of no remote as the local branch BASE; neither ever stands
    in for the other, and None where the clone has no such remote or no such branch, where the review reads as one
    whose base is gone."""
    for ref in base_candidates(remotes_of(clone) if remote is not None else [], base, remote):
        found = git.ref_commit(clone, ref)
        if found is not None:
            return ref, found
    return None


def base_candidates(remotes: Sequence[tuple[str, str]], base: str, remote: str | None) -> list[str]:
    """Rule 356: the refs a clone with the remotes given, names and URLs in its order, may resolve a base to, in the
    order they are tried: for a base of a remote, BASE of each remote of the clone whose URL is one repository with
    that remote's; for a base of no remote, the local branch alone."""
    if remote is None:
        return [LOCAL + base]
    fitting = dict.fromkeys(name for name, url in remotes if issues.one_repository(url, remote))
    return [f"refs/remotes/{name}/{base}" for name in fitting]


def base_commit(clone: Path, base: str, remote: str | None) -> str | None:
    """Rule 356: the commit the clone resolves a review's base to, as base_in resolves it."""
    found = base_in(clone, base, remote)
    return None if found is None else found[1]


def recorded_span(clone: Path, branch: str, base: str, remote: str | None) -> Span:
    """Rules 354 and 356: the span a review records, read in one clone: the head of its branch there as a local
    branch, and the merge base of that head and the base, its name and the URL of its remote, None for a local
    branch, as base_commit resolves it; each None where there is no such commit, and so is the merge base where the
    two share no history."""
    head = git.ref_commit(clone, LOCAL + branch)
    tip = base_commit(clone, base, remote)
    return Span(git.merge_base(clone, tip, head) if head and tip else None, head)


def base_value(record: Mapping[str, object]) -> str:
    """Rule 356: the base of a record as one value, its name and the URL of its remote together, which what a base
    and a head are made over and the review machine compare: a JSON text of the two, the remote null for a local
    branch; a record of a format before 9 names its base by its full ref alone."""
    return json.dumps([record.get("base"), record.get("baseRemote")])


def is_url(value: str) -> bool:
    """Whether a value git reads as a remote is a URL rather than the name of a remote: an address with a scheme,
    git's short form host:path, or an absolute path."""
    return issues.SCHEME.match(value) is not None or issues.local_path(value) is None or Path(value).is_absolute()


def upstream_of(clone: Path, branch: str) -> dict | None:
    """Rule 357: the remote the branch's upstream in the clone names for the ready signal, as a record keeps it,
    {"url": URL, "branch": BRANCH} with the URL without credentials, where that upstream is the branch of the same
    name on a remote: branch.B.merge is refs/heads/B, and branch.B.remote is a remote of the clone, whose URL is read,
    or a URL itself, as gh sets one for a fork. None where there is no such upstream: none at all, the local upstream
    ., or an upstream of another branch, as the one git worktree add -b sets to where the branch started."""
    keys = [f"branch.{branch}.merge", f"branch.{branch}.remote"]
    held = git.settings(keys, git_dir=clone)
    merge, remote = held.get(keys[0]), held.get(keys[1])
    if merge != LOCAL + branch or remote is None or remote == ".":
        return None
    url = remote_address(clone, remote)
    return None if url is None else {"url": issues.without_secrets(url), "branch": branch}


def remote_address(clone: Path, remote: str) -> str | None:
    """The URL a branch's remote stands for in the clone: the first URL of the clone's remote of that name, or the
    remote itself where it is a URL, as gh sets one for a fork; None where it is neither."""
    urls = [url for name, url in remotes_of(clone) if name == remote]
    return urls[0] if urls else remote if is_url(remote) else None


def upstream_remote(clone: Path, branch: str) -> str | None:
    """The URL of the remote of the branch's upstream in the clone, whatever the upstream branch is called there,
    without credentials; None where the branch has no upstream, its upstream is the clone itself, ., or its remote
    names no address."""
    key = f"branch.{branch}.remote"
    remote = git.settings([key], git_dir=clone).get(key)
    url = None if remote is None or remote == "." else remote_address(clone, remote)
    return None if url is None else issues.without_secrets(url)


def holds(clone: Path, tip: str | None, commit: str) -> bool:
    """Whether the commit of the clone given, None for none, is the commit or a descendant of it."""
    return tip is not None and (tip == commit or git.is_ancestor(clone, commit, tip))


def remotes_holding(clone: Path, branch: str, commit: str) -> list[str]:
    """Rule 456 of the commands: the remotes of the clone, in the order of its configuration, whose record of the
    branch of the same name, refs/remotes/REMOTE/BRANCH as the clone's last push or fetch left it, holds the commit,
    read from the clone's remote tracking branches in one listing and never by a push or a fetch."""
    tips = git.refs(clone, "refs/remotes/")
    remotes = dict.fromkeys(remote for remote, _ in remotes_of(clone))
    return [remote for remote in remotes if holds(clone, tips.get(f"refs/remotes/{remote}/{branch}"), commit)]


def chosen_remote(clone: Path, record: dict, given: str | None, name: str) -> model.ReadyRemote:
    """Rules 456, 457 and 459 of the commands: the remote branch the ready signal of the review named name checks in
    the clone, and whether the record follows it, as model.ready_remote chooses from what the clone holds: the remote
    given with -o, with the review's branch; the remote the record names, as a remote of the clone that is that
    repository, one whose branch holds the approved commit before the others; the branch's upstream where upstream_of
    takes it, found the same way; each of the two as its URL alone where no remote of the clone is that repository;
    and the remotes whose branch of the review's name holds the approved commit, the recorded head of a review that
    reads approved. Refused in the model's words."""
    branch, approved = record["branch"], record["head"]
    remotes = remotes_of(clone)
    holding = remotes_holding(clone, branch, approved)

    def at(remote: str, there: str) -> model.RemoteBranch:
        held = remote in holding if there == branch else holds(clone, git.ref_commit(clone, f"refs/remotes/{remote}/{there}"), approved)
        return model.RemoteBranch(remote, there, held)

    def of(url: str, there: str) -> model.RemoteBranch | None:
        fitting = [at(remote, there) for remote in dict.fromkeys(remote for remote, found in remotes if issues.one_repository(found, url))]
        return next((one for one in fitting if one.holds), fitting[0] if fitting else None)

    named, upstream = record.get("remote"), upstream_of(clone, branch)
    chosen = model.ready_remote(
        None if given is None else at(given, branch) if any(remote == given for remote, _ in remotes) else given,
        None if named is None else of(named["url"], named["branch"]) or named["url"],
        None if upstream is None else of(upstream["url"], branch) or upstream["url"],
        holding,
        name=name,
        branch=branch,
        approved=approved,
    )
    if isinstance(chosen, str):
        raise common.Refused(chosen)
    return chosen


def open_review(
    clone: Path,
    branch: str,
    base: str,
    description: str | None,
    by: common.Writer,
    product: str,
    labels: Sequence[str] = (),
    found: Mapping[str, str] | None = None,
    holders: Sequence[tuple[str, str]] = (),
    base_remote: str | None = None,
) -> str:
    """Rules 114, 118, 119, 121, 340, 344, 354, 356, 357, 360 and 438: opens a review of the local branch of the clone,
    its shared git directory, against the base, a branch name, of the remote whose URL base_remote gives, or of the
    clone itself where it gives none, with the description given, or with None an empty one and the branch's name as
    its title until a description gives one, for the product of the state repository named in full,
    with the labels given, and, where the product was found from a remote of the clone, that remote's URL, which the
    record keeps without credentials, as it keeps the URL of the clone's remote origin when it has one; with the span
    the clone gives now as the one it records, and the branch's upstream as the remote it names for the ready signal
    where the upstream is one. The review is named by its product, its branch and the next round of the two, under
    the lock in the state folder, and its ref is created on the condition that it does not exist; an open review of
    the product and the branch, one named before 1.5.0 among them, refuses it, whichever clone opened that one. An
    open of a branch whose ref git cannot write is refused in git's words, rule 348. The clone goes into the
    registry, among the clones of the product. Each holder, a project or an issue named in full, names the review at
    the end of its reviews, in one commit on main that the same transaction sets as it creates the ref, made again
    from the new main when another writer moved it first. Answers the name."""
    if base == branch and base_remote is None:
        raise common.Refused(f"branch {branch} cannot be reviewed against itself")
    if git.ref_commit(clone, LOCAL + branch) is None:
        raise common.Refused(f"branch {branch} has no commits")
    title = branch if description is None else title_of(description)
    description = description or ""
    urls = [value for _, value in git.configured([ORIGIN], git_dir=clone)]
    kept = issues.unique(map(issues.label_value, labels))
    upstream = upstream_of(clone, branch)
    fields: dict[str, object] = {"product": issues.name_value(product)} | ({"labels": kept} if kept else {})
    fields |= ({"origin": issues.without_secrets(urls[0])} if urls else {}) | ({} if found is None else {"found": {"url": issues.without_secrets(found["url"])}})
    where = store.make()
    clones.writable()
    failure = None
    with clones.held():
        for _ in range(common.ATTEMPTS):
            current = store.read()
            cat = issues.change_catalog(current)
            issues.found_thing(cat, "product", product)
            records = {name: issues.review_record(name, current.records.get(name)) for name in current.reviews}
            taken = sorted((name for name, record in open_of(records, branch).items() if record["product"] == product), key=issues.order)
            if taken:
                raise common.Refused(f"branch {branch} has an open review already: review {taken[0]}")
            name = names.name_for(product, branch, names.next_round(current.reviews, product, branch))
            between = recorded_span(clone, branch, base, base_remote)
            made = entry_of(by, "open")
            record = {"format": FORMAT, "reviewers": [], **fields, "branch": branch, "base": base} | ({} if base_remote is None else {"baseRemote": base_remote})
            record |= {"head": between.head, "mergeBase": between.start}
            record |= ({} if upstream is None else {"remote": upstream}) | {"title": title, "author": by.name, "opened": made["at"], "state": "open"}
            place = Place(where, ref(name), f"review {name}", clone)
            made["parts"].append(part_of(place, "open", {"record": record, "description": description}))
            commit = applied(place, made, made["parts"][0], None).commit
            lines = [f"create {place.ref} {commit}"]
            if holders:
                # The holders' change reads the review as the transaction leaves it, so that it names a review here.
                after = replace(current, reviews=current.reviews | {name: commit}, records=current.records | {name: dump(record)}, derived={})
                done = store.applied(after, [issues.add_items_change(kind, holder, "reviews", [name]) for kind, holder in holders])
                if done.changed:
                    made["parts"].append(store.part_of(done))
                    lines.append(f"update {store.MAIN} {store.entry_commit(after, done, made, made['parts'][-1])} {current.commit}")
            actions.append(made)
            try:
                git.transaction(where, lines)
            except git.GitError as error:
                failure = error
                # Under the lock only a ref git cannot write fails with the review's ref absent and main as it was read.
                if git.ref_commit(where, place.ref) is None and git.ref_commit(where, store.MAIN) == current.commit:
                    raise common.Refused(f"could not create the ref of review {name}: {error}") from None
                # A hand moved a ref meanwhile: the entry, which no ref holds, leaves the log before the next try.
                actions.withdrawn()
                common.pause()
                continue
            actions.applied()
            clones.added(product, clone)
            return name
    raise common.Refused(f"could not create a review ref: {failure}")


@dataclass(frozen=True)
class Span:
    """What a review compares: the merge base of its branch and its base, and the branch head.

    Either is None when its branch is gone, and so is the merge base when the two share no history.
    """

    start: str | None
    head: str | None


def recorded(record: dict) -> tuple[str | None, str | None] | None:
    """The merge base and head a finished review recorded when it finished, each None when there was no such commit,
    or None for an open review, which reads them from its branches."""
    fields = FINISHED_SPAN.get(record["state"])
    return None if fields is None else (record[fields[0]], record[fields[1]])


def named_base(record: dict) -> bool:
    """Rules 350 and 356: whether the record names its base by a branch name and records its span, as format 9 does;
    a record of a format before, which only a migration reads or writes, names its base by its full ref."""
    return issues.stated_format(record) == FORMAT


def resolved_base(git_dir: Path, record: dict) -> tuple[str, str] | None:
    """Rule 356: the full ref and the commit the clone resolves the review's base to, its name and the URL of its
    remote, as base_in resolves them, None where it resolves to none; a record of a format before 9 names the full
    ref itself."""
    if named_base(record):
        return base_in(git_dir, record["base"], record.get("baseRemote"))
    commit = git.ref_commit(git_dir, record["base"])
    return None if commit is None else (record["base"], commit)


def live_span(git_dir: Path, record: dict) -> Span:
    """Rules 355 and 356: the span the review's branch in the clone and its base give now."""
    head = git.ref_commit(git_dir, LOCAL + record["branch"])
    base = resolved_base(git_dir, record)
    return Span(git.merge_base(git_dir, base[1], head) if head and base else None, head)


def recorded_of(record: dict) -> Span:
    """Rule 354: the recorded span of a record of format 9, its merge base and its head."""
    return Span(record["mergeBase"], record["head"])


def span(git_dir: Path | None, record: dict) -> Span:
    """Rule 355: the span the review shows on this machine, the shown span, git_dir being this machine's clone of
    the review, None where it has none. An open review whose clone has its branch as a local branch shows the span
    that branch and its base give there now, rule 356; one whose clone lacks the branch shows the span it recorded, of
    the commits the clone holds; and one with no clone reads as one whose branch is gone. A finished review shows the
    span it recorded when it finished, so that it keeps showing its changes when its branch moves on or is deleted,
    unchecked while it has no clone."""
    kept = recorded(record)
    if kept is None and git_dir is None:
        return Span(None, None)
    if kept is None and git_dir is not None and (not named_base(record) or git.ref_commit(git_dir, LOCAL + record["branch"]) is not None):
        return live_span(git_dir, record)
    if kept is None:
        kept = (record["mergeBase"], record["head"])
    start, head = (sha if sha is not None and (git_dir is None or git.object_type(git_dir, sha) == "commit") else None for sha in kept)
    return Span(start if head else None, head)


def event(kind: str, by: common.Writer, *, when: str | None = None, **fields: object) -> dict:
    """An event of the writer, at the time when gives, else now."""
    through = {} if by.through is None else {"through": by.through}
    return {"type": kind, "author": by.name, "role": by.role, **through, "at": when or common.now(), **fields}


def event_side(item: dict, reviewers: list[str]) -> str:
    return model.side_of(item["author"], item.get("role"), reviewers)


def appended(files: Mapping[str, bytes], tid: str, *events: dict) -> dict[str, bytes]:
    """The thread's file with the events added at its end; a thread file only grows."""
    path = thread_file(tid)
    return {path: files.get(path, b"") + b"".join(json.dumps(e, ensure_ascii=False).encode() + b"\n" for e in events)}


def thread_state(events: list[dict]) -> str:
    state = "open"
    for item in events:
        if item["type"] in ("resolve", "reopen"):
            state = "resolved" if item["type"] == "resolve" else "open"
    return state


def anchor_of_thread(events: list[dict]) -> dict | None:
    """The anchor a thread was opened on, or None for the conversation and for a comment on a whole issue or project."""
    return events[0].get("anchor") if events and events[0]["type"] == "open" else None


def fresh_id(taken: set[str]) -> str:
    while (found := secrets.token_hex(4)) in taken:
        pass
    return found


def text_lines(data: bytes) -> list[str]:
    """The lines of a text, as the page numbers them: a final newline ends the last line and starts none."""
    lines = data.decode(errors="replace").split("\n")
    return lines[:-1] if lines[-1] == "" else lines


def range_end(start: int, count: int) -> int:
    """The line after a hunk's range on one side; an empty range names the line it follows."""
    return start + count if count else start + 1


def kept(hunks: list[dict], line: int) -> int | None:
    """Where an old side line of a diff sits on its new side, or None when the diff removes it.

    A line inside a hunk is kept only when its row is a context row, however much context the hunk carries; a line
    outside every hunk is kept, and moves as far as the end of the last hunk before it moved.
    """
    shift = 0
    for hunk in hunks:
        rows = [row for row in hunk["lines"] if row.get("oldNo") == line]
        if rows:
            return rows[0].get("newNo")
        old_end = range_end(hunk["oldStart"], hunk["oldLines"])
        if old_end > line:
            break
        shift = range_end(hunk["newStart"], hunk["newLines"]) - old_end
    return line + shift


def follow(hunks: list[dict], start: int, end: int) -> dict | None:
    """Where the old side lines start to end of a diff sit on its new side, or None when the diff removes any of
    them or inserts a line between two of them."""
    found = [kept(hunks, line) for line in range(start, end + 1)]
    places = [place for place in found if place is not None]
    if len(places) < len(found) or any(after != before + 1 for before, after in pairwise(places)):
        return None
    return {"startLine": places[0], "endLine": places[-1]}


def placed(hunks: list[dict], start: int, end: int) -> dict:
    """Where a diff puts the old side lines start to end on its new side, from where it puts the first to where it
    puts the last, rule 49.

    A line sits between the new places of the nearest kept lines before and after it: a kept line at its own place,
    a replaced line on the new lines between them, the first of them for the first line and the last for the last,
    and a deleted line, with no new line between them, at the line before, or at line 1 when none is before.
    """
    # kept reads the rows of every hunk up to the line, so a long run of removed lines is stepped over with this set.
    gone = {row["oldNo"] for hunk in hunks for row in hunk["lines"] if row["type"] == "-"}

    def kept_near(line: int, step: int) -> int:
        while line in gone or (found := kept(hunks, line)) is None:
            line += step
        return found

    def put(line: int, last: bool) -> int:
        before, after = kept_near(line, -1), kept_near(line, 1)
        if after - before > 1:
            return after - 1 if last else before + 1
        return max(before, 1)

    return {"startLine": put(start, False), "endLine": put(end, True)}


def removed(hunks: list[dict], start: int, end: int) -> bool:
    """Whether a diff removes every one of the old side lines start to end."""
    return all(kept(hunks, line) is None for line in range(start, end + 1))


def is_whole(anchor: dict) -> bool:
    """Whether an anchor is on a file as a whole, rule 122: a path and a side with no lines."""
    return "path" in anchor and "startLine" not in anchor


class Positions:
    """The current positions of anchors in one review read at one span, with each diff they need run once. A thread
    on a file follows its lines, or its path when it is on the file as a whole, in the review's clone, and a thread on
    the description its lines in its store, rule 111; with the clone missing, every thread on a file is outdated, rule
    120."""

    def __init__(self, place: Place, review_commit: str, between: Span) -> None:
        self.store = place.store
        self.clone = place.clone
        self.review_commit = review_commit
        self.between = between
        self.diffs: dict[tuple[Path, str, str, str], list[dict]] = {}
        self.known: dict[tuple[Path, str], bool] = {}
        self.filled: dict[tuple[Path, str, str], bool] = {}
        self.kinds: dict[tuple[str, str], str | None] = {}
        self.texts: dict[tuple[Path, str, str], set[str]] = {}
        self.blobs: dict[tuple[Path, str, str], str | None] = {}
        self.blob_diffs: dict[tuple[Path, str, str], list[dict]] = {}
        self.lined: dict[tuple[Path, str], bool] = {}

    def hunks(self, repo: Path, old: str, new: str, path: str) -> list[dict]:
        key = (repo, old, new, path)
        if key not in self.diffs:
            self.diffs[key] = parse_hunks(git.patch(repo, old, new, path, context=0))
        return self.diffs[key]

    def exists(self, repo: Path, commit: str) -> bool:
        if (repo, commit) not in self.known:
            self.known[repo, commit] = git.object_type(repo, commit) == "commit"
        return self.known[repo, commit]

    def has_lines(self, repo: Path, commit: str, path: str) -> bool:
        """Whether the commit holds a plain file at the path with at least one line."""
        key = (repo, commit, path)
        if key not in self.filled:
            found = git.files_at(repo, commit, [path])[path]
            self.filled[key] = isinstance(found, bytes) and found != b""
        return self.filled[key]

    def texts_of(self, repo: Path, at: str, path: str) -> set[str]:
        """Rule 353: the blobs the path held along the history of the commit at, the texts a thread on it may follow
        its lines from."""
        if (repo, at, path) not in self.texts:
            self.texts[repo, at, path] = git.path_blobs(repo, at, path)
        return self.texts[repo, at, path]

    def blob_at(self, repo: Path, at: str, path: str) -> str | None:
        if (repo, at, path) not in self.blobs:
            (found,) = git.object_ids(repo, [f"{at}:{path}"])
            self.blobs[repo, at, path] = found[0] if found is not None and found[1] == "blob" else None
        return self.blobs[repo, at, path]

    def has_text_lines(self, repo: Path, blob: str) -> bool:
        if (repo, blob) not in self.lined:
            (data,) = git.read_blobs(repo, [blob])
            self.lined[repo, blob] = bool(data)
        return self.lined[repo, blob]

    def from_text(self, anchor: dict) -> tuple[Path, str, str] | None:
        """Rule 353: for an anchor on a text by its blob, the repository, that blob and the blob of the text now, the
        description at the review ref's newest commit or the thing's file at the commit of main read; None where the
        anchor's blob is no text of that history, or there is no text now."""
        found = self.target(anchor)
        if found is None:
            return None
        repo, path, at = found
        now = self.blob_at(repo, at, path)
        return None if now is None or anchor["blob"] not in self.texts_of(repo, at, path) else (repo, anchor["blob"], now)

    def text_hunks(self, repo: Path, old: str, new: str) -> list[dict]:
        if (repo, old, new) not in self.blob_diffs:
            self.blob_diffs[repo, old, new] = [] if old == new else parse_hunks(git.blob_patch(repo, old, new))
        return self.blob_diffs[repo, old, new]

    def kind_at(self, commit: str, path: str) -> str | None:
        """The type of the object at the path of a commit of the clone, tree for a folder, or None where it holds
        nothing there, the clone is missing or the commit is not in it."""
        if (commit, path) not in self.kinds:
            entry = None if self.clone is None or not self.exists(self.clone, commit) else git.tree_entry(self.clone, commit, path)
            self.kinds[commit, path] = None if entry is None else entry[1]
        return self.kinds[commit, path]

    def target(self, anchor: dict) -> tuple[Path, str, str] | None:
        """What a thread on the new side follows its lines into, and the repository that holds it: its file at the
        branch head, in the clone, or the description at the review ref's newest commit, in the store; None for a file
        while there is no head, as when the branch or the clone is gone."""
        if "path" not in anchor:
            return self.store, DESCRIPTION, self.review_commit
        if self.clone is None or self.between.head is None:
            return None
        return self.clone, anchor["path"], self.between.head

    def of(self, anchor: dict) -> dict | None:
        """The anchor's lines at the head, {} for a thread on a file as a whole that is current, or None when the
        thread is outdated.

        A thread on the new side follows its lines by the diff from the commit it was written on to the head (the
        review ref's newest commit for the description), whether or not that commit is an ancestor of the head, as
        after a rebase, and goes outdated once that commit is gone from its repository. A thread on removed lines stays
        put while the merge base is the commit it was written against and the diff still removes its lines. A thread
        on a file as a whole follows its path, rule 122: on the new side it is current while the head holds an entry
        at its path that is no folder, whatever the file became; on the old side while the merge base is its commit
        and the head holds nothing at its path. So a rebase outdates none of them, and a rename does.
        """
        if is_whole(anchor):
            if self.between.head is None:
                return None
            held = self.kind_at(self.between.head, anchor["path"])
            current = held not in (None, "tree") if anchor["side"] == "new" else held is None and self.between.start == anchor["commit"]
            return {} if current else None
        if "blob" in anchor:
            texts = self.from_text(anchor)
            return None if texts is None else follow(self.text_hunks(*texts), anchor["startLine"], anchor["endLine"])
        start, end, commit = anchor["startLine"], anchor["endLine"], anchor["commit"]
        if anchor["side"] == "old":
            if self.clone is None or self.between.start != commit or self.between.head is None:
                return None
            hunks = self.hunks(self.clone, commit, self.between.head, anchor["path"])
            return {"startLine": start, "endLine": end} if removed(hunks, start, end) else None
        found = self.target(anchor)
        if found is None or not self.exists(found[0], commit):
            return None
        repo, path, head = found
        return follow(self.hunks(repo, commit, head, path), start, end)

    def place(self, anchor: dict, position: dict | None) -> dict | None:
        """Where the anchor's lines sit at the head, given their position there, rule 49: the position while the
        thread is current, and for an outdated thread on the new side where the same diff puts them, while the commit
        it was written on is in its repository and its file is a plain file with a line both there and at the head. An
        outdated thread on removed lines has no place, and a thread on a file as a whole never has one, rule 122.
        """
        if is_whole(anchor):
            return None
        if position is not None or anchor["side"] == "old":
            return position
        if "blob" in anchor:
            texts = self.from_text(anchor)
            if texts is None or not all(self.has_text_lines(texts[0], blob) for blob in texts[1:]):
                return None
            return placed(self.text_hunks(*texts), anchor["startLine"], anchor["endLine"])
        found = self.target(anchor)
        commit = anchor["commit"]
        if found is None:
            return None
        repo, path, head = found
        if not self.exists(repo, commit) or not self.has_lines(repo, commit, path) or not self.has_lines(repo, head, path):
            return None
        return placed(self.hunks(repo, commit, head, path), anchor["startLine"], anchor["endLine"])

    def where(self, anchor: dict) -> dict:
        """The anchor's position and its place at the head, as a thread, a drafted thread and a comment still being
        written all have them: rules 3, 49, 62 and 122."""
        position = self.of(anchor)
        return {"position": position, "place": self.place(anchor, position)}


def anchored_lines(place: Place, review_commit: str, anchor: dict, outside: Callable[[int], str] | None = None) -> list[str]:
    """A copy of the lines an anchor names, which must be lines of the text it was written on: a file of the clone, or
    the description of a commit of the review's ref in the store, rule 111. A thread on a file as a whole names no
    lines, rule 122, and a file of a clone that is missing has none, rule 120. Lines past its end are refused in the
    words that outside gives from the number of lines the text has, or else in a review's words."""
    if is_whole(anchor):
        return []
    if "blob" in anchor:
        return text_lines_of(place, review_commit, anchor, outside)
    if "path" in anchor:
        repo = place.clone
        known = repo is not None and git.object_type(repo, anchor["commit"]) == "commit"
        name, where = f"{anchor['commit']}:{anchor['path']}", f"{anchor['path']} at {anchor['commit']}"
    else:
        repo = place.store
        known = git.is_ancestor(repo, anchor["commit"], review_commit)
        name, where = f"{anchor['commit']}:{DESCRIPTION}", f"the description at {anchor['commit']}"
    (data,) = git.read_blobs(repo, [name]) if known and repo is not None else [None]
    lines = text_lines(data) if data is not None else []
    if anchor["endLine"] > len(lines):
        raise common.Malformed(f"the anchor names lines {anchor['startLine']} to {anchor['endLine']}, which {where} does not have" if outside is None else outside(len(lines)))
    return lines[anchor["startLine"] - 1 : anchor["endLine"]]


def text_lines_of(place: Place, at: str, anchor: dict, outside: Callable[[int], str] | None = None) -> list[str]:
    """Rule 353: a copy of the lines of an anchor on a text of the state repository by its blob, which must be a text
    that the description, or for the comments on a thing its file, held along the history of the commit at; refused
    otherwise, and for lines past its end as anchored_lines refuses them."""
    path = anchor.get("path", DESCRIPTION)
    repo = place.store if "path" not in anchor else place.clone
    had = "the description" if "path" not in anchor else path
    if repo is None or anchor["blob"] not in git.path_blobs(repo, at, path):
        raise common.Malformed(f"the anchor's blob {anchor['blob']} is no text that {had} had; read it again and write on the text it has")
    (data,) = git.read_blobs(repo, [anchor["blob"]])
    lines = text_lines(data or b"")
    if anchor["endLine"] > len(lines):
        raise common.Malformed(f"the anchor names lines {anchor['startLine']} to {anchor['endLine']}, which {had} at {anchor['blob']} does not have" if outside is None else outside(len(lines)))
    return lines[anchor["startLine"] - 1 : anchor["endLine"]]


def code_of(place: Place, record: dict) -> Path:
    """Rule 360: this machine's clone of the review, for what needs its code, refused while it has none, in words that
    name the product and the branch and say where to run the command."""
    if place.clone is None:
        raise common.Refused(no_clone(place, record))
    return place.clone


def no_clone(place: Place, record: dict) -> str:
    """Rule 437 of the commands: why what needs the review's branch is refused where no clone of this machine has it."""
    return f"no clone of product {record['product']} on this machine has branch {record['branch']} of {place.shown}; run the command in a clone that has it, or put such a clone in the registry with coduck product register"


def agent_anchor(place: Place, record: dict, where: str, old: bool) -> dict:
    """Rules 120 and 122: the anchor of an agent's PATH:N or PATH:N-M, on those lines of a file, or of PATH alone, on
    the file as a whole, on the branch head or, when old, on the merge base. A PATH whose part after its last colon is
    digits, or digits, a hyphen and digits, is a path with lines. Refused while the clone is missing."""
    path, colon, numbers_text = where.rpartition(":")
    first, dash, last = numbers_text.partition("-")
    lined = bool(colon and path) and all(n.isascii() and n.isdigit() for n in ([first, last] if dash else [first]))
    between = span(code_of(place, record), record)
    commit = between.start if old else between.head
    if commit is None:
        raise common.Refused(f"the review has no {'merge base' if old else 'branch head'} to comment on")
    side = "old" if old else "new"
    if not lined:
        return {"path": where, "side": side, "commit": commit}
    return {"path": path, "side": side, "startLine": int(first), "endLine": int(last or first), "commit": commit}


def is_unicode(value: str) -> bool:
    """Whether the text can be written as UTF-8, which a lone surrogate cannot."""
    try:
        value.encode()
    except UnicodeEncodeError:
        return False
    return True


def text_of(value: object, name: str) -> str:
    if not isinstance(value, str):
        raise common.Malformed(f"{name} must be a string")
    if not is_unicode(value):
        raise common.Malformed(f"{name} is not valid Unicode")
    return value


def body_of(value: object, empty: str = "the message is empty") -> str:
    """The text of a message, refused in the words of empty when it holds nothing but space."""
    body = text_of(value, "body")
    if not body.strip():
        raise common.Malformed(empty)
    return body


def path_of(value: object) -> str:
    path = text_of(value, "path")
    if "\0" in path or any(part in ("", ".", "..") for part in path.split("/")):
        raise common.Malformed(f"not a path of a file in the repo: {path!r}")
    return path


def commit_of(value: object) -> str:
    if not isinstance(value, str) or not common.COMMIT.fullmatch(value):
        raise common.Malformed("commit must name a commit by its full id")
    return value


def blob_of(value: object) -> str:
    if not isinstance(value, str) or not common.COMMIT.fullmatch(value):
        raise common.Malformed("blob must name a text by the full id git gives it")
    return value


def thread_of(value: object) -> str:
    if not isinstance(value, str) or not (ID.fullmatch(value) or value == CONVERSATION):
        raise common.Malformed(f"not a thread id: {value!r}")
    return value


def message_of(value: object) -> int | str:
    """Rule 358: how an apply names its message: by the message's id, or by its place among the thread's messages,
    counted from 0."""
    if isinstance(value, str) and ID.fullmatch(value):
        return value
    if type(value) is not int or value < 0:
        raise common.Malformed("message is the id of a message of the thread, or its place among the thread's messages, counted from 0")
    return value


def message_named(events: list[dict], tid: str, named: int | str) -> tuple[int, dict]:
    """Rule 358: the place among the thread's messages and the message itself that an apply names, by its id or by
    its place, which is exact on the thread as this ref holds it, since a thread's log only grows; refused where the
    thread has no such message."""
    messages = [e for e in events if e["type"] == "message"]
    at = named if isinstance(named, int) else next((at for at, message in enumerate(messages) if message.get("id") == named), len(messages))
    if at >= len(messages):
        raise common.NotFound(f"thread {tid} has no message {named}")
    return at, messages[at]


def message_key(events: list[dict], tid: str, named: int | str) -> int | str:
    """Rule 358: what an apply event stores of the message it names: the message's id, or its place for a message of
    before 1.5.0, which carries none."""
    at, message = message_named(events, tid, named)
    return message.get("id", at)


def is_applied(events: list[dict], tid: str, named: int | str) -> bool:
    """Whether an apply event of the thread names the message an apply names, by its id or by its place."""
    at, message = message_named(events, tid, named)
    return any(e["type"] == "apply" and e["message"] in (at, message.get("id", at)) for e in events)


def fresh_message(files: Mapping[str, bytes], tid: str) -> str:
    """Rule 358: the id of a new message of the thread, made once, that no message of the thread holds."""
    return fresh_id({e["id"] for e in parse_events(files.get(thread_file(tid))) if "id" in e})


def edit_of(value: object) -> str:
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise common.Malformed(f"not an edit id: {value!r}")
    return value


def anchor_of(value: object) -> dict:
    """The anchor a request or a draft names, in one of its three forms, rules 122 and 353: lines of a file, with
    path, side, startLine, endLine and commit; lines of the description, with side, startLine, endLine and blob, the
    text they were written on; or a file as a whole, with path, side and commit alone. Lines of the description named
    by a commit, as a page loaded before this version names them, are refused with words that say to load it again."""
    keys = {"side", "startLine", "endLine", "commit"}
    whole = {"path", "side", "commit"}
    text = {"side", "startLine", "endLine", "blob"}
    if isinstance(value, dict) and set(value) == keys:
        raise common.Malformed(BY_COMMIT)
    if isinstance(value, dict) and set(value) == text:
        start, end = value["startLine"], value["endLine"]
        if value["side"] != "new":
            raise common.Malformed("a thread on the description sits on its new text")
        if not all(type(n) is int and n >= 1 for n in (start, end)) or start > end:
            raise common.Malformed("an anchor's side is new or old, and its lines run from startLine to endLine, counted from 1")
        return {"side": "new", "startLine": start, "endLine": end, "blob": blob_of(value["blob"])}
    if not isinstance(value, dict) or not (set(value) == whole or set(value) == keys | {"path"}):
        raise common.Malformed("an anchor takes side, startLine, endLine and commit, and path on a file, or side, startLine, endLine and blob on the description, or path, side and commit alone on a file as a whole")
    if set(value) == whole:
        if value["side"] not in ("new", "old"):
            raise common.Malformed("an anchor's side is new or old")
        return {"path": path_of(value["path"]), "side": value["side"], "commit": commit_of(value["commit"])}
    start, end, side = value["startLine"], value["endLine"], value["side"]
    if side not in ("new", "old") or not all(type(n) is int and n >= 1 for n in (start, end)) or start > end:
        raise common.Malformed("an anchor's side is new or old, and its lines run from startLine to endLine, counted from 1")
    if "path" not in value and side != "new":
        raise common.Malformed("a thread on the description sits on its new text")
    on = {"path": path_of(value["path"])} if "path" in value else {}
    return on | {"side": side, "startLine": start, "endLine": end, "commit": commit_of(value["commit"])}


def pulled_under(files: Mapping[str, bytes], eid: str) -> str | None:
    """The edit that pull took in among an edit and the edits that replaced it in turn, None when there is none: a
    text built on the edit holds a change that is in the worktree by then."""
    seen: set[str] = set()
    at: str | None = eid
    while at and at not in seen and f"edits/{at}.json" in files:
        seen.add(at)
        record = edit_record(files, at)
        if record["state"] == "taken":
            return at
        at = record.get("replacedBy")
    return None


def commit_over_pulled(git_dir: Path, current: Snapshot, files: Mapping[str, bytes], action: dict, pulled: Mapping[str, str]) -> str:
    """The commit an edit is made on when its text was built on an edit that pull took in meanwhile: the branch
    head, once the head holds the file as that edit left it, so that the new edit is the change from there, as
    the reviewer saw it. Made on its own commit it would say something else at the next pull. Until the head holds
    it, and when the file is something else by now, the edit is refused: rule 23. pulled maps each edit the action
    replaces to the pulled edit under it."""
    path = action["path"]
    head = span(git_dir, current.review).head
    if head is None:
        raise common.Refused(f"the branch of this review is gone, so {path} takes no edit")
    at_head = git.files_at(git_dir, head, [path])[path]
    for replaced, taken in pulled.items():
        left = None if edit_record(files, taken).get("change") == "remove" else files.get(f"edits/{taken}.text", False)
        if taken == replaced and at_head is not False and left is not False and at_head == left:
            continue
        if taken == replaced and awaits_commit(edit_record(files, taken), at_head, files.get(f"edits/{taken}.base"), head):
            raise common.Refused(f"this change of {path} was built on edit {taken}, which coduck review pull took in and the branch does not hold yet; it can be posted once that edit is committed")
        which = f"edit {replaced}" if taken == replaced else f"edit {replaced}, replaced since by edit {taken}"
        raise common.Refused(f"this change of {path} was built on {which}, which coduck review pull took in, and the branch does not hold the file as that edit left it; drop it and make the change again")
    return head


def replaces_of(value: object) -> list[str]:
    if not isinstance(value, list):
        raise common.Malformed("replaces is a list of edit ids")
    found = [edit_of(item) for item in value]
    if len(set(found)) != len(found):
        raise common.Malformed("replaces names an edit twice")
    return found


def action_of(data: object) -> dict:
    """The action a request or a draft names, checked for its shape: a kind, that kind's fields, and of the fields
    it may also take those that are given. An edit's text is None for a file that goes."""
    if not isinstance(data, dict) or not isinstance(data.get("kind"), str) or data["kind"] not in FIELDS:
        raise common.Malformed(f"an action's kind is one of {', '.join(FIELDS)}")
    kind = data["kind"]
    given = set(data) - {"kind"}
    if not FIELDS[kind] <= given <= FIELDS[kind] | OPTIONAL.get(kind, set()):
        may = f", and may take {', '.join(sorted(OPTIONAL[kind]))}" if kind in OPTIONAL else ""
        raise common.Malformed(f"a {kind} action takes {', '.join(sorted(FIELDS[kind]))}{may}")
    parse: dict[str, Callable[[object], object]] = {
        "anchor": anchor_of,
        "body": body_of,
        "thread": thread_of,
        "path": path_of,
        "commit": commit_of,
        "text": lambda value: None if value is None and kind == "edit" else text_of(value, "text"),
        "over": lambda value: text_of(value, "over"),
        "message": message_of,
        "edit": edit_of,
        "replaces": replaces_of,
    }
    action = {"kind": kind} | {name: parse[name](data[name]) for name in sorted(given)}
    # An edit that replaces none is the edit without the field, so that the two are one action to every check.
    return {name: value for name, value in action.items() if name != "replaces" or value}


def known_thread(files: Mapping[str, bytes], tid: str) -> None:
    if tid != CONVERSATION and thread_file(tid) not in files:
        raise common.NotFound(f"the review has no thread {tid}")


def is_binary(data: bytes) -> bool:
    """Git's own test of a file's bytes, without the repo's attributes: a NUL among the first 8000 bytes."""
    return b"\0" in data[:8000]


def is_text(data: bytes) -> bool:
    try:
        data.decode()
    except UnicodeDecodeError:
        return False
    return b"\0" not in data


@dataclass(frozen=True)
class Edited:
    """The text file an edit replaces: its mode, and its blob and its bytes at the edit's commit, both None for a
    file the edit adds."""

    mode: str
    blob: str | None
    data: bytes | None


def edited_file(git_dir: Path, path: str, commit: str, text: str | None) -> Edited:
    """The text file at path in commit that an edit replaces with text, which must change it: rule 22. A path the
    commit does not hold is a file the edit adds, and a text of None removes the file."""
    if git.object_type(git_dir, commit) != "commit":
        raise common.Malformed(f"{path} is no file of {commit}")
    entry = git.tree_entry(git_dir, commit, path)
    if entry is None:
        if text is None:
            raise common.Malformed(f"{commit} has no file {path} to remove")
        if any(GIT_FOLDER.fullmatch(part) for part in re.split(r"[/\\]", path)):
            raise common.Malformed(f"{path} cannot be added: git keeps no file in a folder named .git, or one it reads as that name")
        folders = path.split("/")[:-1]
        for depth in range(1, len(folders) + 1):
            above = git.tree_entry(git_dir, commit, "/".join(folders[:depth]))
            if above is not None and above[1] != "tree":
                raise common.Malformed(f"{path} cannot be added: {'/'.join(folders[:depth])} is a file of {commit}")
        return Edited("100644", None, None)
    if entry[:2] not in (("100644", "blob"), ("100755", "blob")):
        raise common.Malformed(f"{path} is no file of {commit}")
    (old,) = git.read_blobs(git_dir, [entry[2]])
    if old is None or not is_text(old):
        raise common.Malformed(f"{path} is no text file")
    if text is not None and text.encode() == old:
        raise common.Malformed(f"the edit leaves {path} as it is")
    return Edited(entry[0], entry[2], old)


def lead(rest: str, col: int) -> tuple[str, int]:
    """rest with its leading tabs turned into the spaces to the next tab stop from column col, and how many leading
    spaces it then has."""
    spaces = 0
    for i, ch in enumerate(rest):
        if ch == " ":
            spaces += 1
        elif ch == "\t":
            spaces += 4 - (col + spaces) % 4
        else:
            return " " * spaces + rest[i:], spaces
    return " " * spaces, spaces


def strip_columns(line: str, columns: int) -> str:
    """line without up to columns of its leading whitespace; a tab across the limit leaves the spaces past it."""
    col = 0
    for i, ch in enumerate(line):
        if col >= columns or ch not in " \t":
            return line[i:]
        width = 1 if ch == " " else 4 - col % 4
        if col + width > columns:
            return " " * (col + width - columns) + line[i + 1 :]
        col += width
    return ""


def opening_fence(body: str) -> re.Match | None:
    found = FENCE.fullmatch(body)
    return None if found is None or (found[1][0] == "`" and "`" in found[2]) else found


def starts_block(body: str) -> bool:
    """Whether a line, without its indentation, starts a block that ends a paragraph it would lazily continue."""
    return body[:1] == ">" or any(found is not None for found in (opening_fence(body), RULE.fullmatch(body), MARKER.match(body), HEADING.match(body)))


def suggestions(text: str) -> list[list[str]]:
    """The lines of each suggestion in a message: its fenced blocks whose info string is suggestion, outside every
    list and quote, found by CommonMark's block structure as the page's Markdown finds them, so that the server
    applies the suggestion the page shows."""
    stack: list[dict] = []
    leaf: dict | None = None
    found: list[dict] = []
    for line in text_lines(re.sub(r"\r\n?", "\n", text).replace("\0", "\ufffd").encode()):
        rest, col, matched = line, 0, 0
        for box in stack:
            rest, spaces = lead(rest, col)
            if box["indent"] is None:
                if spaces > 3 or rest[spaces : spaces + 1] != ">":
                    break
                rest, col = lead(rest[spaces + 1 :], col + spaces + 1)[0], col + spaces + 1
                if rest[:1] == " ":
                    rest, col = rest[1:], col + 1
            elif not rest.strip(" "):
                if box["fresh"]:
                    break
            elif spaces >= box["indent"]:
                rest, col = rest[box["indent"] :], col + box["indent"]
            else:
                break
            box["fresh"] = False
            matched += 1
        complete = matched == len(stack)
        if complete and leaf is not None and leaf["kind"] == "fence":
            rest, spaces = lead(rest, col)
            body = rest[spaces:]
            run = len(body) - len(body.lstrip(leaf["char"]))
            if spaces <= 3 and run >= leaf["length"] and not body[run:].strip(" \t"):
                leaf = None
            elif leaf["top"]:
                leaf["lines"].append(strip_columns(line, leaf["indent"]))
            continue
        if complete and leaf is not None and leaf["kind"] == "code":
            rest, spaces = lead(rest, col)
            if not rest.strip(" ") or spaces >= 4:
                continue
            leaf = None
        if not complete and leaf is not None and leaf["kind"] == "paragraph":
            body = lead(rest, col)[0].lstrip(" ")
            if body and not starts_block(body):
                continue
        if not complete:
            del stack[matched:]
            leaf = None
        while True:
            rest, spaces = lead(rest, col)
            body = rest[spaces:]
            paragraph = leaf is not None and leaf["kind"] == "paragraph"
            if not body:
                leaf = None if paragraph else leaf
                break
            if spaces >= 4:
                leaf = leaf if paragraph else {"kind": "code"}
                break
            if body[0] == ">":
                stack.append({"indent": None, "fresh": False})
                leaf = None
                rest, col = lead(body[1:], col + spaces + 1)[0], col + spaces + 1
                if rest[:1] == " ":
                    rest, col = rest[1:], col + 1
                continue
            fence = opening_fence(body)
            if fence is not None:
                leaf = {"kind": "fence", "char": fence[1][0], "length": len(fence[1]), "indent": spaces, "top": not stack, "info": fence[2], "lines": []}
                found += [leaf] if not stack else []
                break
            if RULE.fullmatch(body):
                leaf = None
                break
            marker = MARKER.match(body)
            if marker is not None:
                width = marker.end()
                after, gap = lead(body[width:], col + spaces + width)
                empty = not after.strip(" ")
                # A list item ends a paragraph only when it holds text, and when ordered, only when it counts from 1.
                if not (paragraph and (empty or (marker[1] is not None and int(marker[1]) != 1))):
                    pad = 1 if empty or gap > 4 else gap
                    stack.append({"indent": spaces + width + pad, "fresh": empty})
                    leaf = None
                    rest, col = after[pad:], col + spaces + width + pad
                    continue
            if HEADING.match(body):
                leaf = None
                break
            leaf = leaf if paragraph else {"kind": "paragraph"}
            break
    return [fence["lines"] for fence in found if fence["info"].strip(JS_SPACE) == "suggestion"]


def suggestion_of(files: Mapping[str, bytes], action: dict) -> tuple[dict, list[str]]:
    """The anchor of the thread an apply names, and the lines of the one suggestion of the message it names. A thread
    on a file as a whole takes none, since a suggestion replaces lines, rule 122."""
    tid = action["thread"]
    known_thread(files, tid)
    events = parse_events(files.get(thread_file(tid)))
    anchor = anchor_of_thread(events)
    if anchor is not None and is_whole(anchor):
        raise common.Malformed(f"thread {tid} is on {anchor['path']} as a whole, and a suggestion replaces lines")
    if anchor is None or "path" not in anchor or anchor["side"] != "new":
        raise common.Malformed("a suggestion is applied to the lines of a file of the branch that its thread is on")
    _, message = message_named(events, tid, action["message"])
    found = suggestions(message["body"])
    if len(found) != 1:
        raise common.Malformed(f"message {action['message']} of thread {tid} holds {len(found)} suggestions; one is applied at a time")
    return anchor, found[0]


def suggested_edit(place: Place, current: Snapshot, files: Mapping[str, bytes], action: dict) -> dict:
    """The edit an apply makes: the file at the branch head, the lines where the thread sits now replaced by the
    suggestion, so that a thread that followed its lines through a rebase can be applied. A drafted apply keeps the
    edit it made when it was accepted, so Post all does not make it again. Refused while the clone is missing."""
    anchor, suggestion = suggestion_of(files, action)
    clone = code_of(place, current.review)
    between = span(clone, current.review)
    at = Positions(place, current.commit, between).of(anchor)
    if at is None or between.head is None:
        raise common.Malformed(f"thread {action['thread']} is outdated: its lines changed after the suggestion was written")
    commit = between.head
    (data,) = git.read_blobs(clone, [f"{commit}:{anchor['path']}"])
    if data is None:
        raise common.Malformed(f"{anchor['path']} at {commit} can no longer be read")
    # Each line with the newline that ends it, so that what lies outside the anchored lines is kept byte for byte.
    lines = re.findall(r"[^\n]*\n|[^\n]+$", data.decode(errors="replace"))
    start, end = at["startLine"] - 1, at["endLine"]
    replaced = "".join(f"{line}\n" for line in suggestion)
    if replaced and not lines[end - 1].endswith("\n"):
        replaced = replaced[:-1]
    text = "".join(lines[:start]) + replaced + "".join(lines[end:])
    return {"kind": "edit", "path": anchor["path"], "commit": commit, "text": text}


def check_open(record: dict, kind: str) -> None:
    """A finished review takes messages in its threads and its conversation, and refuses every other write."""
    if record["state"] != "open" and kind != "reply":
        raise common.Refused(f"the review is {record['state']} and takes only messages, notes, and a change of its product, labels or clone now")


def edit_record(files: Mapping[str, bytes], eid: str) -> dict:
    data = files.get(f"edits/{eid}.json")
    if data is None:
        raise common.NotFound(f"the review has no edit {eid}")
    return json.loads(data)


def admit(place: Place, current: Snapshot, action: dict, known: dict | None = None, judged: bool = False) -> None:
    """The checks an action passes when it is accepted and not again at Post all: the review takes it, a new thread
    is current at the head and, on the branch's text, written on the head or one of its ancestors, an edit is made
    on the branch head or one of its ancestors, a suggestion is applied from a thread on lines that is current, and a
    withdrawn edit is pending. A thread on a file, an edit and an apply need the clone, and are refused while it is
    missing, rule 120; a thread on a file as a whole is checked as check_whole says, rule 122. A draft changed later is
    checked again only when what these checks read changed. Where its landing rule judged it already, as for a write
    made now, the state of the review, of the suggestion and of the edit are the rule's, rule 369, and not asked."""
    kind = action["kind"]
    if not judged:
        check_open(current.review, kind)
    if unchanged(known, action):
        return
    if kind == "apply":
        clone = code_of(place, current.review)
        anchor, _ = suggestion_of(current.files, action)
        if not judged and is_applied(current.threads()[action["thread"]], action["thread"], action["message"]):
            raise common.Refused(f"the suggestion of message {action['message']} of thread {action['thread']} is applied already")
        if Positions(place, current.commit, span(clone, current.review)).of(anchor) is None:
            raise common.Malformed(f"thread {action['thread']} is outdated: its lines changed after the suggestion was written")
        edit = suggested_edit(place, current, current.files, action)
        admit(place, current, edit, judged=judged)
        edited_file(clone, edit["path"], edit["commit"], edit["text"])
    if kind == "withdraw" and not judged:
        state = edit_record(current.files, action["edit"])["state"]
        if state != "pending":
            raise common.Refused(f"edit {action['edit']} is {state}; only a pending edit can be withdrawn")
    if kind == "thread":
        anchor = action["anchor"]
        clone = code_of(place, current.review) if "path" in anchor else None
        anchored_lines(place, current.commit, anchor)
        between = span(place.clone, current.review)
        positions = Positions(place, current.commit, between)
        if clone is not None and anchor["side"] == "new" and (between.head is None or not git.is_ancestor(clone, anchor["commit"], between.head)):
            raise common.Malformed(f"a thread on the branch is written on its head or one of its ancestors, and {anchor['commit']} is neither")
        if is_whole(anchor):
            check_whole(positions, anchor)
        else:
            check_current(positions, anchor, CURRENT[anchor["side"] if "path" in anchor else "description"])
    if kind == "edit":
        clone = code_of(place, current.review)
        head = span(clone, current.review).head
        if head is None or not git.is_ancestor(clone, action["commit"], head):
            raise common.Malformed(f"an edit is made on the branch head or one of its ancestors, and {action['commit']} is neither")
        for replaced in action.get("replaces", ()):
            data = current.files.get(f"edits/{replaced}.json")
            if data is None or json.loads(data)["path"] != action["path"]:
                raise common.Malformed(f"{replaced} is no edit of {action['path']} in this review, so an edit of that file cannot replace it")


def check_whole(positions: Positions, anchor: dict) -> None:
    """Rule 122: refuses a new thread on a file as a whole that would be outdated at once or that its commit does not
    hold. On the new side the head holds an entry at its path that is no folder, as does its commit, the head or one
    of its ancestors; on the side old its commit is the merge base, which holds the file, and the head holds nothing
    there, as for a file the branch deletes."""
    path, commit = anchor["path"], anchor["commit"]
    if anchor["side"] == "new":
        if positions.of(anchor) is None:
            raise common.Malformed(f"the head has no file {path}; for a file the branch deletes, put old before FILE")
        if positions.kind_at(commit, path) in (None, "tree"):
            raise common.Malformed(f"{commit} has no file {path}")
        return
    if commit != positions.between.start:
        raise common.Malformed(f"a thread on a file the branch deletes is written on the merge base, and {commit} is not the merge base")
    if positions.kind_at(commit, path) in (None, "tree") or positions.of(anchor) is None:
        raise common.Malformed(f"the merge base has no file {path}, or the head still holds it: old takes a file the branch deletes")


# What the checks of an action read when it is accepted: a draft changed without changing these is not checked again.
CHECKED = {"apply": ("thread", "message"), "withdraw": ("edit",), "thread": ("anchor",), "edit": ("commit", "path", "replaces")}


def unchanged(known: dict | None, action: dict) -> bool:
    """Whether a draft changed to action keeps everything its checks read when it was accepted."""
    fields = CHECKED.get(action["kind"])
    return known is not None and fields is not None and known.get("kind") == action["kind"] and all(known.get(f) == action.get(f) for f in fields)


CURRENT = {
    "new": "its commit must be the branch head or one of its ancestors, and its lines unchanged from there to the head",
    "old": "its commit must be the merge base, and the branch must remove its lines",
    "description": "its blob must be a text the description had, and its lines unchanged in the description since",
}
# Rule 353: a new thread on lines of the description names the text by its blob, which a page of before sends no
# word of.
BY_COMMIT = "this page was loaded before this version of CoDuck and names the description's lines by a commit, not by the text they are on; load the page again and write the thread again"


def check_current(positions: Positions, anchor: dict, needs: str) -> None:
    """Refuses a new thread whose lines the positions find outdated at once, saying what its anchor needs in the
    words of needs."""
    if positions.of(anchor) is None:
        raise common.Malformed(f"a thread on {where_written(anchor)} would be outdated at once; {needs}")


def where_written(anchor: dict) -> str:
    lines = f"lines {anchor['startLine']} to {anchor['endLine']}"
    at = anchor["commit"] if "commit" in anchor else f"the text {anchor['blob']}"
    return f"{lines} of {anchor['path']} at {at}" if "path" in anchor else f"{lines} of the description at {at}"


def part_for(place: Place, current: Snapshot, files: Mapping[str, bytes], name: str, action: dict, kept: dict | None = None, marked: bool = False) -> dict:
    """Rules 358 and 380: the part of one action on the review's threads, edits or description, its commit's subject
    word name, made on files, the tree of the review ref's newest commit, current, with the actions taken before it
    in the same Post all: what it was given and what it copied from the clone or the store, by value, what it is made
    over, read of files, and each id it makes, one that files do not hold. What a draft kept when it was accepted is
    taken as it was kept, not read from git again. An edit is made in the store, from the file of the clone that it
    replaces, rule 111, with its patch, its base and its text. The opening of a thread on a file as a whole holds no
    lines, rule 122. A describe is made over the text it was given as over, as the page sends the text it started
    from, else over the description files hold, rule 371."""
    kind = action["kind"]
    if kind == "thread":
        anchor = action["anchor"]
        lines = {} if is_whole(anchor) else {"lines": kept["lines"] if kept else anchored_lines(place, current.commit, anchor)}
        tid = fresh_id(ids_under(files, "threads/", ".jsonl"))
        return part_of(place, name, {"anchor": anchor, **lines, "body": action["body"], "mark": marked}, made={"thread": tid, "message": fresh_message(files, tid)})
    if kind == "reply":
        known_thread(files, action["thread"])
        return part_of(place, name, {"thread": action["thread"], "body": action["body"], "mark": marked}, made={"message": fresh_message(files, action["thread"])})
    if kind in ("resolve", "reopen"):
        if action["thread"] == CONVERSATION:
            raise common.Malformed(f"the conversation is not a thread to {kind}")
        known_thread(files, action["thread"])
        # A drafted one is made over the messages its thread held when it was drafted; one drafted before 1.5.0 kept none.
        messages = kept["messages"] if kept and "messages" in kept else sum(1 for e in parse_events(files.get(thread_file(action["thread"]))) if e["type"] == "message")
        return part_of(place, name, {"thread": action["thread"]}, {"messages": messages})
    if kind == "apply":
        events = parse_events(files.get(thread_file(action["thread"])))
        named = {"thread": action["thread"], "message": message_key(events, action["thread"], action["message"])}
        # A suggestion is applied once, so a drafted apply of one applied meanwhile is a part that changes nothing.
        if is_applied(events, action["thread"], action["message"]):
            return part_of(place, name, named, {"applied": False})
        edit = part_for(place, current, files, "edit", kept["edit"] if kept else suggested_edit(place, current, files, action), kept)
        return part_of(place, name, named | {"edit": edit["inputs"]}, {"applied": False}, edit["made"])
    if kind == "withdraw":
        return part_of(place, name, {"edit": action["edit"]}, {"edit": edit_record(files, action["edit"])["state"]})
    if kind == "edit":
        text, commit = action["text"], action["commit"]
        pulled = {replaced: taken for replaced in action.get("replaces", ()) if (taken := pulled_under(files, replaced))}
        if pulled:
            commit, kept = commit_over_pulled(code_of(place, current.review), current, files, action, pulled), None
        if not kept:
            found = edited_file(code_of(place, current.review), action["path"], commit, text)
            mode, base = found.mode, None if found.data is None else found.data.decode()
        else:
            mode, base = kept["mode"], kept["base"]
        # The patch is made in the store, so its old side is the file's blob as the store holds it.
        old = None if base is None else git.hash_blob(place.store, base.encode())
        patch = git.edit_patch(place.store, action["path"], mode, old, None if text is None else git.hash_blob(place.store, text.encode()))
        replaces = action.get("replaces", [])
        # An edit built on one that pull took in is made on the branch head, rule 23, so that one is no edit it replaces.
        replacing = [eid for eid in replaces if eid not in pulled]
        inputs = {"path": action["path"], "commit": commit, "mode": mode, "base": base, "text": text, "patch": patch.decode()} | ({"replaces": replacing} if replacing else {})
        made = {"edit": fresh_id(ids_under(files, "edits/", ".json"))}
        return part_of(place, name, inputs, {"replaces": {eid: edit_state(files, eid) for eid in replaces}}, made)
    title_of(action["text"])
    return part_of(place, name, {"text": action["text"]}, {"text": action["over"] if "over" in action else files[DESCRIPTION].decode()})


def act(place: Place, by: common.Writer, name: str, action: dict, marked: bool = False) -> dict:
    """Writes one action as one entry and its one commit named name, and says the review's new version and what it
    made, a thread or an edit. When marked, the commit also adds the mark needs input to the end of the conversation,
    rule 85, which only a message takes and only on an open review. The action's landing rule judges first what it
    reads before anything is copied, rules 369 and 370: one that changes nothing writes nothing and answers the
    version as it is, and one that does not land, as any but a reply on a finished review, is refused in the rule's
    words; then the checks of admit, in their words, and the rule again on the whole part, where a describe over
    another text than the description is merged by lines or refused with git's markers, rule 371."""
    if marked and action["kind"] not in MARKABLE:
        raise common.Malformed(f"only a message, a reply or a new thread, carries the mark {NEEDS_INPUT}")

    def make(current: Snapshot, entry: dict) -> dict | None:
        landing = model.lands(modelled(first_part(place, current, name, action)), now_of(place, current))
        if landing.verdict == model.NOTHING:
            return None
        if landing.verdict == model.HELD:
            raise common.Refused(landing.reason or "")
        admit(place, current, action, judged=True)
        if marked and current.review["state"] != "open":
            raise common.Refused(f"the review is {current.review['state']}, so a message to it cannot mark it as needing input; a message without the mark is taken")
        if "body" in action or action["kind"] == "describe":
            entry["shows"] = {"body": action["body"]} if "body" in action else {"text": action["text"], "conflict": None}
        return part_for(place, current, current.files, name, action, marked=marked)

    version, part = written(place, by, name, make)
    made = {} if part is None else part["made"]
    return {"version": version, **{key: made[key] for key in ("thread", "edit") if key in made}}


def first_part(place: Place, current: Snapshot, name: str, action: dict) -> dict:
    """Rules 369 and 370: an action's part as far as its landing rule reads it before anything is copied for it, to
    say at once whether it changes nothing or does not land: the thread, the message by its id or its place, the edit,
    the text, and the number of messages of a thread to resolve or reopen, all read of current; a thread, a message or
    an edit current lacks refused in today's words."""
    files, kind = current.files, action["kind"]
    inputs: dict[str, object] = {"mark": False}
    over: dict[str, object] = {}
    if kind == "apply":
        # The shape of a suggestion is checked first in its words; the clone only once the rule has not said nothing.
        suggestion_of(files, action)
    if "thread" in action:
        if kind in ("resolve", "reopen") and action["thread"] == CONVERSATION:
            raise common.Malformed(f"the conversation is not a thread to {kind}")
        known_thread(files, action["thread"])
        inputs["thread"] = action["thread"]
        events = parse_events(files.get(thread_file(action["thread"])))
        over["messages"] = sum(1 for e in events if e["type"] == "message")
        if kind == "apply":
            inputs["message"] = message_key(events, action["thread"], action["message"])
    if kind == "withdraw":
        edit_record(files, action["edit"])
        inputs["edit"] = action["edit"]
    if kind == "describe":
        inputs["text"] = action["text"]
        over["text"] = action.get("over", current.description)
    return part_of(place, name, inputs, over)


def with_mark(files: Mapping[str, bytes], entry: Mapping, part: Mapping, changes: dict[str, bytes]) -> dict[str, bytes | None]:
    """The changes of a message with the mark needs input after them, at the end of the conversation, where the part
    carries it, rule 85."""
    if not part["inputs"].get("mark"):
        return dict(changes)
    return {**changes, **appended({**files, **changes}, CONVERSATION, entry_event(NEEDS_INPUT, entry))}


# The changes each kind of part makes of the review's files, given its entry and the review as its rule read it, made
# of the entry alone, so that a part applied again on the same files changes them alike, rule 358.


def thread_changes(place: Place, files: Mapping[str, bytes], entry: Mapping, part: Mapping, now: model.Review) -> dict[str, bytes | None]:
    inputs, made = part["inputs"], part["made"]
    opening = entry_event("open", entry, anchor=anchor_where_applied(place, files, inputs["anchor"]), **({"lines": inputs["lines"]} if "lines" in inputs else {}))
    message = entry_event("message", entry, id=made["message"], body=inputs["body"])
    return with_mark(files, entry, part, appended(files, made["thread"], opening, message))


def anchor_where_applied(place: Place, files: Mapping[str, bytes], anchor: dict) -> dict:
    """Rule 353: the anchor a thread on the description writes where its part is applied, when it is made and on
    replay, the review's ref there being the one the write or the replay has built so far: as written where its text
    is the description there or a text of the ref's history, from which every instance follows its lines alike; else,
    as after a replay that merged the description, moved to the description there by moved_on_text."""
    text = files.get(DESCRIPTION)
    if "path" in anchor or "blob" not in anchor or text is None:
        return anchor
    try:
        if git.blob_named(text.decode(), anchor["blob"]) == anchor["blob"]:
            return anchor
    except UnicodeDecodeError:
        pass
    parent = actions.built(place.ref)
    if parent is not None and anchor["blob"] in git.path_blobs(place.store, parent, DESCRIPTION):
        return anchor
    # The description may be one a drafted describe of the same Post all made, whose blob is no object yet.
    (now,) = git.hash_blobs(place.store, [text])
    return moved_on_text(place.store, anchor, now)


def moved_on_text(git_dir: Path, anchor: dict, now: str) -> dict:
    """Rule 353: an anchor on a text by its blob, a text the ref's history lacks where it applies, moved to the text
    whose blob now is, an object of git_dir: its lines moved by git's line diff from its text to that one, naming now,
    which the history holds there; or as written where the diff takes them away or the text it names is no object
    there, so that the thread reads outdated."""
    if now == anchor["blob"]:
        return anchor
    (found,) = git.object_ids(git_dir, [anchor["blob"]])
    if found is None or found[1] != "blob":
        return anchor
    moved = follow(parse_hunks(git.blob_patch(git_dir, anchor["blob"], now)), anchor["startLine"], anchor["endLine"])
    return anchor if moved is None else anchor | moved | {"blob": now}


def reply_changes(place: Place, files: Mapping[str, bytes], entry: Mapping, part: Mapping, now: model.Review) -> dict[str, bytes | None]:
    inputs = part["inputs"]
    message = entry_event("message", entry, id=part["made"]["message"], body=inputs["body"])
    return with_mark(files, entry, part, appended(files, inputs["thread"], message))


def resolve_changes(place: Place, files: Mapping[str, bytes], entry: Mapping, part: Mapping, now: model.Review) -> dict[str, bytes | None]:
    return dict(appended(files, part["inputs"]["thread"], entry_event(part["kind"], entry)))


def edit_changes(place: Place, files: Mapping[str, bytes], entry: Mapping, part: Mapping, now: model.Review) -> dict[str, bytes | None]:
    """An edit's record, patch, base and text, numbered one more than the review's edits so far, its seq counted
    where it is applied, rule 358, and each pending edit it replaces withdrawn: the new text holds what they changed,
    rule 23."""
    inputs, eid = part["inputs"], part["made"]["edit"]
    eids = ids_under(files, "edits/", ".json")
    seq = 1 + max((json.loads(files[f"edits/{e}.json"]).get("seq", 0) for e in eids), default=0)
    base, text = inputs["base"], inputs["text"]
    change = "add" if base is None else "remove" if text is None else "edit"
    record = {"author": entry["by"]["name"], "at": entry["at"], "commit": inputs["commit"], "path": inputs["path"], "state": "pending", "seq": seq, "change": change}
    made: dict[str, bytes | None] = {f"edits/{eid}.json": dump(record), f"edits/{eid}.patch": inputs["patch"].encode()}
    if base is not None:
        made[f"edits/{eid}.base"] = base.encode()
    if text is not None:
        made[f"edits/{eid}.text"] = text.encode()
    for replaced in inputs.get("replaces", ()):
        earlier = issues.record_object(files.get(f"edits/{replaced}.json"))
        if earlier is not None and earlier.get("state") == "pending":
            made[f"edits/{replaced}.json"] = dump(earlier | {"state": "withdrawn", "replacedBy": eid})
    return made


def apply_changes(place: Place, files: Mapping[str, bytes], entry: Mapping, part: Mapping, now: model.Review) -> dict[str, bytes | None]:
    inputs = part["inputs"]
    edit = edit_changes(place, files, entry, {"inputs": inputs["edit"], "made": part["made"]}, now)
    return edit | appended(files, inputs["thread"], entry_event("apply", entry, message=inputs["message"]))


def withdraw_changes(place: Place, files: Mapping[str, bytes], entry: Mapping, part: Mapping, now: model.Review) -> dict[str, bytes | None]:
    eid = part["inputs"]["edit"]
    return {f"edits/{eid}.json": dump(edit_record(files, eid) | {"state": "withdrawn"})}


def describe_changes(place: Place, files: Mapping[str, bytes], entry: Mapping, part: Mapping, now: model.Review) -> dict[str, bytes | None]:
    text = part["inputs"]["text"]
    return {DESCRIPTION: text.encode(), "review.json": dump(json.loads(files["review.json"]) | {"title": title_of(text)})}


def edit_state(files: Mapping[str, bytes], eid: str) -> str | None:
    """The state of edit eid among the files of a review, None where it has no such edit or its record is none."""
    record = issues.record_object(files.get(f"edits/{eid}.json"))
    return None if record is None else record.get("state")


def written_on_text(place: Place, head: str, draft: dict, strict: bool = True) -> dict:
    """Rule 353: a drafted thread on the description kept before 1.5.0, which names its lines by a commit of the
    review's own history, as one that names them by the blob of the description at that commit, the text it was
    written on; every other draft as it is. Where the commit is in no history of the review up to head it is
    refused, where strict, in words that name the draft so that the reviewer drops it, and kept as it is otherwise."""
    anchor = draft.get("anchor")
    if draft.get("kind") != "thread" or not isinstance(anchor, dict) or "path" in anchor or "commit" not in anchor:
        return draft
    commit = anchor["commit"]
    known = isinstance(commit, str) and common.COMMIT.fullmatch(commit) is not None and git.is_ancestor(place.store, commit, head)
    (found,) = git.object_ids(place.store, [f"{commit}:{DESCRIPTION}"]) if known else [None]
    if found is None or found[1] != "blob":
        if strict:
            raise common.Refused(f"draft {draft.get('id')} is a thread on a description this review no longer holds, written at {commit}; drop the draft")
        return draft
    return draft | {"anchor": {key: value for key, value in anchor.items() if key != "commit"} | {"blob": found[0]}}


def drafts_of(place: Place, current: Snapshot) -> list[dict]:
    """The reviewer's drafts on the review as every reader takes them, rule 353: each one kept before 1.5.0 on the
    description by a commit of its history as written_on_text reads it, by the blob of its text, and one whose commit
    is in no history of the review as it was kept."""
    return [written_on_text(place, current.commit, draft, strict=False) for draft in read_drafts(opening_of(place.store, current))]


def read_drafts(opening: str) -> list[dict]:
    try:
        return json.loads(drafts_file(opening).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []


def save_drafts(opening: str, drafts: list[dict]) -> None:
    """Replaces the drafts file at once, so that a reader finds the old drafts or the new ones and nothing between."""
    path = drafts_file(opening)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", delete=False) as out:
        try:
            json.dump(drafts, out, ensure_ascii=False)
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            os.unlink(out.name)
            raise
    os.replace(out.name, path)
    common.signal()
    folder = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(folder)
    finally:
        os.close(folder)


@contextmanager
def held_drafts(opening: str) -> Generator[list[dict]]:
    """A review's drafts under the one write lock, rule 382, written back when the block changed them, so that no
    change is lost."""
    with actions.locked():
        drafts = read_drafts(opening)
        before = json.dumps(drafts)
        yield drafts
        if json.dumps(drafts) != before:
            save_drafts(opening, drafts)


def opening_of(git_dir: Path, current: Snapshot) -> str:
    """Rules 352 and 394: the review's opening version, the version of its first commit, which keys its drafts; for a
    review of before 1.5.0 its opening commit, so that its drafts stay where they are."""
    return store.version_at(git_dir, git.root_commit(git_dir, current.commit))


def check_draft(place: Place, current: Snapshot, by: common.Writer, action: dict, known: dict | None = None) -> dict:
    """Checks an action as it is accepted and as Post all will write it, without writing a drafted edit's text, or
    an applied suggestion's, into git's objects, and says what the draft keeps for Post all."""
    admit(place, current, action, known)
    kept = known[KEPT] if unchanged(known, action) and known is not None and KEPT in known else kept_of(place, current, action)
    # An edit built on a pulled edit is made on the branch head, rule 23, so its own commit's file says nothing of it.
    on_pulled = action["kind"] == "edit" and any(pulled_under(current.files, replaced) for replaced in action.get("replaces", ()))
    if action["kind"] == "edit" and action["text"] == kept["base"] and not on_pulled:
        raise common.Malformed(f"the edit leaves {action['path']} as it is")
    if action["kind"] not in ("edit", "apply"):
        part_for(place, current, current.files, action["kind"], action, kept)
    return kept


def kept_of(place: Place, current: Snapshot, action: dict) -> dict:
    """What Post all needs of a draft and does not read from git again, since a commit can be pruned meanwhile: a
    thread's anchored lines, none for a thread on a file as a whole, an edit's file mode and base file, for an
    applied suggestion the edit it makes, and for a resolve or a reopen the number of messages of its thread, which
    it is made over, rule 370."""
    if action["kind"] in ("resolve", "reopen"):
        return {"messages": sum(1 for e in parse_events(current.files.get(thread_file(action["thread"]))) if e["type"] == "message")}
    if action["kind"] == "thread":
        return {} if is_whole(action["anchor"]) else {"lines": anchored_lines(place, current.commit, action["anchor"])}
    if action["kind"] == "edit":
        old = edited_file(code_of(place, current.review), action["path"], action["commit"], action["text"])
        return {"mode": old.mode, "base": None if old.data is None else old.data.decode()}
    if action["kind"] == "apply":
        edit = suggested_edit(place, current, current.files, action)
        return {"edit": edit} | kept_of(place, current, edit)
    return {}


def public(draft: dict) -> dict:
    """A draft as the page and the API see it, without what it keeps for Post all."""
    return {k: v for k, v in draft.items() if k != KEPT}


def unified(old: str, new: str) -> str:
    """The change from old to new as hunks of a unified diff with three lines of context, as a pending edit's patch
    shows them, made without git so that a draft's text stays out of git's objects: lines end at LF alone, as git's
    do, and a last line without one is marked as git marks it."""
    before, after = (re.findall(r"[^\n]*\n|[^\n]+$", text) for text in (old, new))
    marked = "\n\\ No newline at end of file\n"
    return "".join(line if line.endswith("\n") else line + marked for line in difflib.unified_diff(before, after, "a", "b", n=3))


def is_current(at_head: bytes | bool | None, base: bytes | None) -> bool:
    """Whether a path at the branch head, as git.files_at tells it, is still what an edit with that base was made
    on: the same plain file, or nothing where the edit adds a file."""
    return at_head is not False and at_head == base


def awaits_commit(record: dict, at_head: bytes | bool | None, base: bytes | None, head: str | None) -> bool:
    """Whether an edit that pull took in is in the worktree and waits for its commit: the file at the branch head
    is still what the edit was made on, and the head is still the commit pull ran on."""
    return is_current(at_head, base) and record.get("takenHead") == head


def draft_view(draft: dict, description: str, positions: Positions, at_head: Mapping[str, bytes | bool | None]) -> dict:
    """A draft as the page shows it: a drafted thread with its position and its place now, as a thread has them
    (rule 62), and a drafted edit or description with the change it makes, so that what Post all would write is in
    view. A drafted edit also says what it does to its file and whether the file at the branch head is still what the
    edit was made on: rule 22."""
    shown = public(draft)
    if draft.get("kind") == "thread" and isinstance(draft.get("anchor"), dict):
        return shown | positions.where(draft["anchor"]) | ({"lines": draft[KEPT]["lines"]} if "lines" in draft.get(KEPT, {}) else {})
    if draft.get("kind") == "describe" and isinstance(draft.get("text"), str):
        return shown | {"patch": unified(description, draft["text"])}
    if draft.get("kind") == "edit" and "text" in draft and "base" in draft.get(KEPT, {}):
        base, text = draft[KEPT]["base"], draft["text"]
        change = "add" if base is None else "remove" if text is None else "edit"
        current = is_current(at_head.get(str(draft.get("path")), False), None if base is None else base.encode())
        return shown | {"patch": unified(base or "", text or ""), "change": change, "current": current}
    return shown


def draft_slot(draft: dict) -> tuple[str, ...] | None:
    """What a draft replaces when it lands: a description draft the other one, an edit draft the other of its file,
    and a drafted apply the other of its message."""
    if draft.get("kind") == "describe":
        return ("describe",)
    if draft.get("kind") == "edit":
        return ("edit", str(draft.get("path")))
    if draft.get("kind") == "apply":
        return ("apply", str(draft.get("thread")), str(draft.get("message")))
    return None


def place_draft(drafts: list[dict], draft: dict) -> dict:
    """Puts the draft in the list in place of a draft it replaces, and answers it with the id of the one replaced."""
    slot = draft_slot(draft)
    gone = [d["id"] for d in drafts if d["id"] != draft["id"] and slot is not None and draft_slot(d) == slot]
    at = [i for i, d in enumerate(drafts) if d["id"] == draft["id"]]
    if at:
        drafts[at[0]] = draft
    else:
        drafts.append(draft)
    drafts[:] = [d for d in drafts if d["id"] not in gone]
    return draft | ({"replaced": gone[0]} if gone else {})


def check_draftable(place: Place) -> None:
    """A finished review takes no drafts. Read under the drafts lock, which done holds while it ends a review, so
    that no draft lands on a finished review."""
    state = load(place).review["state"]
    if state != "open":
        raise common.Refused(f"the review is {state}; a message to it posts at once, in direct mode")


def add_draft(place: Place, by: common.Writer, action: dict) -> dict:
    """Keeps an action of the reviewer's as a draft, once it is checked."""
    current = load(place)
    kept = check_draft(place, current, by, action)
    with held_drafts(opening_of(place.store, current)) as drafts:
        check_draftable(place)
        return public(place_draft(drafts, {"id": fresh_id({d["id"] for d in drafts})} | action | {"at": common.now(), KEPT: kept}))


def change_draft(place: Place, by: common.Writer, draft_id: str, action: dict) -> dict:
    current = load(place)
    known = next((d for d in drafts_of(place, current) if d["id"] == draft_id), None)
    kept = check_draft(place, current, by, action, known)
    with held_drafts(opening_of(place.store, current)) as drafts:
        check_draftable(place)
        if not any(d["id"] == draft_id for d in drafts):
            raise common.NotFound(f"there is no draft {draft_id}")
        return public(place_draft(drafts, {"id": draft_id} | action | {"at": common.now(), KEPT: kept}))


def drop_draft(place: Place, draft_id: str) -> None:
    with held_drafts(opening_of(place.store, load(place))) as drafts:
        if not any(d["id"] == draft_id for d in drafts):
            raise common.NotFound(f"there is no draft {draft_id}")
        drafts[:] = [d for d in drafts if d["id"] != draft_id]


def post_all(place: Place, by: common.Writer, verdict: str, summary: str | None, marked: bool = False, showed: Mapping[str, object] | None = None) -> dict:
    """Writes every draft, and the verdict with its summary in the conversation, as one entry and its one commit,
    whose entry names the drafts it consumes, taken out of the drafts as it is applied, under the one lock, rule
    395. With the verdict comment, and a summary or drafts that make it a message, it can carry the mark needs input,
    rule 85, written last. Each draft is a part of its own inside it, made on the files the drafts before it left and
    over what it was made over, a drafted describe over the text it started from; an approval is made over showed,
    the four values the page showed, the base as one value with its remote, rule 356. Judged by the landing rule of
    post, rule 370: it lands while the review is open, each draft lands on what the drafts before it made, and an
    approval's four values are those of now; else it is refused as a whole with the words of each part, and a
    drafted describe that met another description in the same lines with git's markers, rule 371."""
    if marked and verdict != "comment":
        raise common.Malformed(f"the mark {NEEDS_INPUT} goes with the verdict comment, never with an approval")
    with actions.locked():
        first = load(place)
        opening = opening_of(place.store, first)
        drafts = read_drafts(opening)
        drafted = [(action_of({k: v for k, v in public(written_on_text(place, first.commit, draft)).items() if k not in ("id", "at")}), draft.get(KEPT), draft["id"]) for draft in drafts]
        said = summary is not None and bool(summary.strip())
        if marked and not drafted and not said:
            raise common.Malformed(f"the mark {NEEDS_INPUT} goes with a message: a Post all that carries it posts a summary or drafts")

        def make(current: Snapshot, entry: dict) -> dict:
            over = {} if showed is None else {"showed": shown_over(showed)}
            if verdict == "approve":
                refused = approval_refused(place, current.review)
                if refused is not None:
                    raise common.Refused(refused)
            if current.review["state"] != "open":
                return part_of(place, "post", {"verdict": verdict, "drafts": []}, over)
            files, built_now, parts = dict(current.files), now_of(place, current), []
            for action, kept, draft in drafted:
                made = part_for(place, current, files, action["kind"], action, kept)
                part = {"kind": made["kind"], "inputs": made["inputs"] | {"draft": draft}, "over": made["over"], "made": made["made"]}
                if model.lands(modelled(part), built_now).verdict == model.LANDS:
                    files.update({path: data for path, data in CHANGES[part["kind"]](place, files, entry, part, built_now).items() if data is not None})
                    built_now = model.after(modelled(part), built_now)
                parts.append(part)
            inputs = {"verdict": verdict, **({"summary": summary} if said else {}), "mark": marked, "drafts": parts}
            entry["shows"] = {"verdict": verdict, "summary": summary if said else None, "drafts": [shown_draft(draft) for draft in drafts]}
            return part_of(place, "post", inputs, over)

        version, _ = written(place, by, "post", make, drafts={"opening": opening, "ids": [draft for _, _, draft in drafted], "items": drafts})
    return {"version": version}


def shown_over(showed: Mapping[str, object]) -> dict:
    """Rules 356 and 370: what an approval is made over, the values the page showed, with the base and the remote
    whose branch it is as one value, base_value, as the record's base is judged; a value the page did not send stays
    out, so that the landing rule refuses it in rule 373's words."""
    return {key: base_value({"base": showed["base"], "baseRemote": showed.get("baseRemote")}) if key == "base" else value for key, value in showed.items() if key != "baseRemote"}


def shown_draft(draft: Mapping) -> dict:
    """Rule 390: what the list of held actions shows of a draft of a held Post all: its kind, its place and its
    text."""
    place = {key: draft[key] for key in ("thread", "anchor", "path", "edit", "message") if key in draft}
    return {"kind": draft.get("kind"), "place": place, "text": draft.get("body", draft.get("text"))}


def post_changes(place: Place, files: Mapping[str, bytes], entry: Mapping, part: Mapping, now: model.Review) -> dict[str, bytes | None]:
    """What a Post all writes: each drafted part that lands on what the drafts before it made, one that changes
    nothing passed over, then the verdict with its summary in the conversation, and the mark needs input last where
    it carries it."""
    inputs = part["inputs"]
    tree, built_now = dict(files), now
    for drafted in inputs["drafts"]:
        if model.lands(modelled(drafted), built_now).verdict == model.LANDS:
            tree.update({path: data for path, data in CHANGES[drafted["kind"]](place, tree, entry, drafted, built_now).items() if data is not None})
            built_now = model.after(modelled(drafted), built_now)
    tree.update(appended(tree, CONVERSATION, entry_event("verdict", entry, verdict=inputs["verdict"], **({"summary": inputs["summary"]} if "summary" in inputs else {}))))
    if inputs.get("mark"):
        tree.update(appended(tree, CONVERSATION, entry_event(NEEDS_INPUT, entry)))
    return {path: data for path, data in tree.items() if files.get(path) != data}


@contextmanager
def without_drafts(place: Place) -> Generator[None]:
    """Holds the drafts lock while the review has no drafts, so that none lands while the block ends the review: done
    is refused while the reviewer has drafts, so that nothing they wrote is lost."""
    with held_drafts(opening_of(place.store, load(place))) as drafts:
        if drafts:
            raise common.Refused(f"{place.shown} has {len(drafts)} drafts; post or drop them first")
        yield


def note_text(value: object) -> str:
    """The Markdown of a note as it is given, refused when it holds only white space or more than 10,000 characters,
    rule 56."""
    text = text_of(value, "text")
    if not text.strip():
        raise common.Malformed("a note holds text")
    if len(text) > NOTE_LENGTH:
        raise common.Malformed(f"a note holds at most {NOTE_LENGTH} characters")
    return text


def add_note(place: Place, by: common.Writer, text: str) -> dict:
    """Adds a note to a review of any state, numbered one more than the review's notes so far where it is applied,
    rule 56, and says the review's new version and the note's id."""

    def make(current: Snapshot, _: dict) -> dict:
        return part_of(place, NOTE, {"action": "add", "text": text}, made={NOTE: fresh_id(ids_under(current.files, "notes/", ".json"))})

    version, part = written(place, by, NOTE, make)
    return {"version": version, "note": None if part is None else part["made"][NOTE]}


def change_note(place: Place, by: common.Writer, nid: str, text: str) -> dict:
    """Gives a note new text, whoever added it, keeping who added it and when and recording who changed it and when,
    rule 56, made over the text it replaces, which its commit names by the id git gives it as a blob, rule 351, and
    judged by the landing rule of a note's change, rule 370. The text it has already changes nothing."""

    def make(current: Snapshot, _: dict) -> dict:
        return part_of(place, NOTE, {"action": "change", NOTE: nid, "text": text}, {"text": note_record(place, current.files, nid)["text"]})

    return {"version": written(place, by, NOTE, make)[0]}


def remove_note(place: Place, by: common.Writer, nid: str) -> dict:
    """Removes a note, whoever added it and whatever its file holds, rule 56."""

    def make(current: Snapshot, _: dict) -> dict:
        if note_file(nid) not in current.files:
            raise common.NotFound(f"the review has no note {nid}")
        return part_of(place, NOTE, {"action": "remove", NOTE: nid})

    return {"version": written(place, by, NOTE, make)[0]}


def kept_changes(kind: str, place: Place, files: Mapping[str, bytes], entry: Mapping, part: Mapping, now: model.Review) -> dict[str, bytes | None]:
    """What a part of a note or of a run specification writes, rules 56 and 73: an added one numbered one more than
    those of its kind where it is applied, by the entry's writer at the entry's time; a changed one with its new text
    or fields, who changed it and when; a removed one gone."""
    inputs, by = part["inputs"], writer_of(entry)
    named = note_file if kind == NOTE else spec_file
    if inputs["action"] == "add":
        held = notes_of(place, files) if kind == NOTE else specs_of(place, files)
        seq = 1 + max((record["seq"] for record in held), default=0)
        made = {"author": by.name, "role": by.role, "at": entry["at"], "text": inputs["text"], "seq": seq} if kind == NOTE else inputs["text"] | {"author": by.name, "role": by.role, "at": entry["at"], "seq": seq}
        return {named(part["made"][kind]): dump(made)}
    rid = inputs[kind]
    if inputs["action"] == "remove":
        return {named(rid): None}
    record = note_record(place, files, rid) if kind == NOTE else spec_record(place, files, rid)
    given = {"text": inputs["text"]} if kind == NOTE else inputs["text"]
    return {named(rid): dump(record | given | {"changedBy": by.name, "changedRole": by.role, "changedAt": entry["at"]})}


def is_requirement(value: object) -> bool:
    """Whether the value is one requirement as pip reads one: a line of at most 200 characters, without white space
    at either end, that is no option and no comment."""
    return isinstance(value, str) and 0 < len(value) <= REQUIREMENT_LENGTH and value == value.strip() and not common.CONTROL.search(value) and not value.startswith(("-", "#")) and is_unicode(value)


def spec_of(value: object) -> dict:
    """The fields of a run specification as a request gives them, rule 73: a name of one line of at most 64
    characters that is not all white space, the Python version as MAJOR.MINOR or MAJOR.MINOR.PATCH, and at most 50
    requirements."""
    if not isinstance(value, dict) or set(value) != {"name", "python", "requirements"}:
        raise common.Malformed("a run specification takes its name, its Python version and its requirements")
    name, python, requirements = value["name"], value["python"], value["requirements"]
    if not isinstance(name, str) or not name.strip() or len(name) > SPEC_NAME or common.CONTROL.search(name) or not is_unicode(name):
        raise common.Malformed(f"a run specification's name is one line of at most {SPEC_NAME} characters")
    if not isinstance(python, str) or not PYTHON_VERSION.fullmatch(python):
        raise common.Malformed("a run specification names its Python version as MAJOR.MINOR or MAJOR.MINOR.PATCH, such as 3.12")
    if not isinstance(requirements, list) or len(requirements) > SPEC_REQUIREMENTS or not all(map(is_requirement, requirements)):
        raise common.Malformed(f"a run specification's requirements are a list of at most {SPEC_REQUIREMENTS}, each a requirement as pip reads it on a line of at most {REQUIREMENT_LENGTH} characters, and no option or comment")
    return {"name": name, "python": python, "requirements": requirements}


def add_spec(place: Place, by: common.Writer, fields: dict) -> dict:
    """Adds a run specification to a review of any state, numbered one more than the review's specifications so far,
    rule 73, and says the review's new version and the specification's id."""

    def make(current: Snapshot, _: dict) -> dict:
        return part_of(place, SPEC, {"action": "add", "text": fields}, made={SPEC: fresh_id(ids_under(current.files, "specs/", ".json"))})

    version, part = written(place, by, SPEC, make)
    return {"version": version, "spec": None if part is None else part["made"][SPEC]}


def change_spec(place: Place, by: common.Writer, sid: str, fields: dict) -> dict:
    """Gives a run specification a new name, Python version or requirements, keeping who made it and when and
    recording who changed it and when, rule 73, made over the fields it replaces, rule 351, and judged by the landing
    rule of a run specification's change, rule 370. The fields it has already change nothing."""

    def make(current: Snapshot, _: dict) -> dict:
        record = spec_record(place, current.files, sid)
        return part_of(place, SPEC, {"action": "change", SPEC: sid, "text": fields}, {"text": {name: record.get(name) for name in fields}})

    return {"version": written(place, by, SPEC, make)[0]}


def remove_spec(place: Place, by: common.Writer, sid: str) -> dict:
    """Removes a run specification, whatever its file holds, rule 73."""

    def make(current: Snapshot, _: dict) -> dict:
        if spec_file(sid) not in current.files:
            raise common.NotFound(f"the review has no run specification {sid}")
        return part_of(place, SPEC, {"action": "remove", SPEC: sid})

    return {"version": written(place, by, SPEC, make)[0]}


def done_span(current: Snapshot) -> Span:
    """Rule 359: the span a review covered when it is marked done, the span it recorded, read in the store alone, so
    that it shows what was reviewed whatever its branch did since, landed in its base or deleted: commits made after a
    done belong to the branch's next round."""
    return recorded_of(current.review)


def done(place: Place, by: common.Writer) -> dict:
    """Ends the review, recording when and the span it covered, the recorded span, rule 359, which it shows from then
    on; a done of the author's side records the head the branch moved to first, rule 354. Where the work landed is a
    note's business, rule 56. Refused while the reviewer has drafts, under the one lock, so that none lands meanwhile;
    an edit of theirs still pending is never taken in. Refused on an open review in branch relations 2 and 4, rule
    373."""
    with without_drafts(place):

        def make(current: Snapshot, _: dict) -> dict:
            refused = done_refused(place, current.review) if current.review["state"] == "open" else None
            if refused is not None:
                raise common.Refused(refused)
            return part_of(place, "done", over={"state": "open"})

        return {"version": written(place, by, "done", make)[0]}


def done_changes(place: Place, files: Mapping[str, bytes], entry: Mapping, part: Mapping, now: model.Review) -> dict[str, bytes | None]:
    record = json.loads(files["review.json"])
    between = recorded_of(record)
    return {"review.json": dump(record | {"state": "done", "finished": entry["at"], "doneBase": between.start, "doneHead": between.head})}


def take(place: Place, by: common.Writer, eid: str) -> str:
    """Marks a pending edit taken, by an entry of its own, and says the state the edit ends in: an edit withdrawn
    meanwhile stays withdrawn, and writes nothing, as one taken already does."""
    ends: list[str] = []

    def make(current: Snapshot, _: dict) -> dict | None:
        check_open(current.review, "pull")
        record = edit_record(current.files, eid)
        ends[:] = ["taken" if record["state"] == "pending" else record["state"]]
        if record["state"] != "pending":
            return None
        return part_of(place, "pull", {"edit": eid, "takenHead": span(place.clone, current.review).head}, {"edit": "pending"})

    written(place, by, "pull", make)
    return ends[0]


def take_changes(place: Place, files: Mapping[str, bytes], entry: Mapping, part: Mapping, now: model.Review) -> dict[str, bytes | None]:
    eid = part["inputs"]["edit"]
    return {f"edits/{eid}.json": dump(edit_record(files, eid) | {"state": "taken", "takenHead": part["inputs"]["takenHead"]})}


def replaced_by(edits: list[dict], eid: str) -> list[str]:
    """The edits that edit eid replaced, and those that they had replaced in turn, oldest first, of edits in the order
    they were made."""
    chain = {eid}
    # An edit only replaces edits made before it, so one pass from the newest gathers the whole chain.
    for edit in reversed(edits):
        if edit.get("replacedBy") in chain:
            chain.add(edit["id"])
    return [edit["id"] for edit in edits if edit["id"] in chain - {eid}]


def pull(place: Place, worktree: Path, by: common.Writer) -> list[dict]:
    """Applies the review's pending edits to the worktree, which must be one of the clone the command reads its code
    in, a clone of its product with the branch checked out there, rule 434, and its index, oldest first, and marks
    each taken, making no commit: rule 5. An edit that clashes leaves git's conflict markers,
    counts as taken and ends the pull; one git cannot apply at all, or whose base file git cannot write into the
    clone, stays pending. Says what became of each edit, and which edits each one replaced, oldest first. The base
    file of each edit it applies is written into the clone's objects, the one write of a review into them, rule 111.
    Refused while the clone is missing, rule 120."""
    start = load(place)
    check_open(start.review, "pull")
    clone = code_of(place, start.review)
    if git.worktree_repo(worktree) != clone or git.current_branch(worktree) != start.review["branch"]:
        raise common.Refused(f"{place.shown} is of {start.review['branch']}; pull runs in a worktree that has it checked out")
    top = git.toplevel(worktree)
    operation = git.operation_in_progress(top)
    if operation is not None:
        raise common.Refused(f"git has an operation in progress in the worktree ({operation}); finish or abort it first")
    if git.has_tracked_changes(top):
        raise common.Refused("the worktree has changes that are not committed; commit them first")
    pending = sorted((e for e in start.edits() if e["state"] == "pending"), key=lambda e: e["seq"])
    outcomes = []
    for eid in [e["id"] for e in pending]:
        current = load(place)
        check_open(current.review, "pull")
        edit: dict = edit_record(current.files, eid) | {"id": eid, "replaced": replaced_by(current.edits(), eid)}
        if edit["state"] != "pending":
            continue
        if edit.get("change") == "remove" and not git.tracked(top, edit["path"]):
            outcomes.append(edit | {"outcome": "taken", "state": take(place, by, eid)})
            continue
        base = current.files.get(f"edits/{eid}.base")
        # The patch names its old side by the blob of edits/<id>.base, which git's three way fallback reads from the
        # clone, and the review keeps it in the store.
        if base is not None:
            try:
                git.hash_blob(clone, base)
            except git.GitError as error:
                outcomes.append(edit | {"outcome": "failed", "reason": str(error)})
                continue
        applied = git.apply_three_way(top, current.files[f"edits/{eid}.patch"])
        if git.has_unmerged(top):
            outcomes.append(edit | {"outcome": "clash", "state": take(place, by, eid)})
            break
        if applied.returncode != 0:
            outcomes.append(edit | {"outcome": "failed", "reason": applied.stderr.decode(errors="replace").strip()})
            continue
        outcomes.append(edit | {"outcome": "taken", "state": take(place, by, eid)})
    return outcomes


def with_base(record: dict, name: str, remote: str | None) -> dict:
    """Rule 356: the record with the base given, its name and, right after it, the URL of its remote, left out for a
    local branch."""
    fields: dict = {}
    for key, value in record.items():
        if key != "baseRemote":
            fields[key] = name if key == "base" else value
        if key == "base" and remote is not None:
            fields["baseRemote"] = remote
    return fields


def change_base(place: Place, by: common.Writer, name: str) -> dict:
    """Points the review at another base, the local or remote tracking branch the name names in this machine's clone,
    kept by its name and, for a remote's branch, the remote's URL, with the merge base of the recorded head and that
    base read there, in one commit with a base event in the conversation that names both bases by their names, with
    fromRemote and toRemote where a remote's branch is meant: rules 15 and 356. Made over the recorded span and the
    base the record holds, as the head a write of the author's side records first leaves it, and judged by the
    landing rule of base: refused in its words where the record holds others by the time it is applied, and on a
    finished review, rule 461. The base it has already changes nothing. Refused while no clone of this machine has
    the review's code, rule 360, and for a local base of the branch's own name, the branch itself."""
    first = load(place).review
    clone = code_of(place, first)
    found = branch_ref(clone, name)
    if found is None:
        raise common.Malformed(f"there is no local or remote tracking branch {name}")
    to, remote = tracked_base(clone, found)

    def make(current: Snapshot, _: dict) -> dict | None:
        record = current.review
        if found == LOCAL + record["branch"]:
            raise common.Malformed(f"branch {record['branch']} cannot be reviewed against itself")
        if (to, remote) == (record["base"], record.get("baseRemote")):
            return None
        tip, head = base_commit(clone, to, remote), record["head"]
        start = git.merge_base(clone, tip, head) if tip and head else None
        return part_of(place, "base", {"base": base_value({"base": to, "baseRemote": remote}), "mergeBase": start}, span_over(record))

    return {"version": written(place, by, "base", make)[0], "base": to, "baseRemote": remote}


def base_changes(place: Place, files: Mapping[str, bytes], entry: Mapping, part: Mapping, now: model.Review) -> dict[str, bytes | None]:
    record = json.loads(files["review.json"])
    to, remote = json.loads(part["inputs"]["base"])
    sides = ({"fromRemote": record["baseRemote"]} if "baseRemote" in record else {}) | ({} if remote is None else {"toRemote": remote})
    moved = entry_event("base", entry, **{"from": record["base"], "to": to}, **sides)
    return {"review.json": dump(with_base(record, to, remote) | {"mergeBase": part["inputs"]["mergeBase"]})} | appended(files, CONVERSATION, moved)


def record_head(place: Place, by: common.Writer, over: Mapping[str, object] | None = None) -> dict:
    """Rule 354, the explicit action head: records the head of the review's branch in this machine's clone, with its
    merge base with the base there, as the review's recorded span, whatever the branch holds, a rebase, a reset or a
    head behind the recorded one. It is made over the recorded span and the base that over names, as the page sends
    those it showed, head, mergeBase, base and, for a remote's branch, baseRemote, or else those the record holds, and
    judged by the landing rule of head: refused in its words on a finished review and where the record holds others
    by the time it is applied; a record that holds that span already changes nothing. Refused while no clone of this
    machine has the review's branch, in the words of code_of. The span is read against the base of the record it is
    made on, under the lock, so that a merge base is never recorded beside a base it was not read with. Answers the
    new version and the span recorded."""
    clone = code_of(place, load(place).review)
    spans: list[Span] = []

    def make(current: Snapshot, _: dict) -> dict:
        record = current.review
        between = recorded_span(clone, record["branch"], record["base"], record.get("baseRemote"))
        if between.head is None:
            raise common.Refused(no_clone(place, record))
        spans[:] = [between]
        made_over = span_over(record if over is None else {key: over.get(key) for key in ("head", "mergeBase", "base", "baseRemote")})
        return part_of(place, HEAD, {"head": between.head, "mergeBase": between.start}, made_over)

    version = written(place, by, HEAD, make)[0]
    return {"version": version, "head": spans[0].head, "mergeBase": spans[0].start}


def ahead_of(clone: Path, head: str | None, held: str | None) -> bool:
    """Rule 354, its second bullet: whether a branch's head in a clone is a head the server records: one that is not
    the recorded head and comes after it, or any where the record has none."""
    if head is None or head == held:
        return False
    return held is None or (git.object_type(clone, held) == "commit" and git.is_ancestor(clone, held, head))


def recorded_heads(by: common.Writer, unreadable: Callable[[str], None] | None = None) -> list[str]:
    """Rule 354, its second bullet: what the server's sync records at each turn, as by, for neither side: for each
    open review whose local branch in this machine's clone of it, rule 360, comes after its recorded head, or that
    has none, the head with its merge base, as an entry of its own nobody asked for (actions.UNASKED), so that a
    replay where it does not land drops it rather than hold it back. A branch behind, rebased or reset records
    nothing, and nor does one a write recorded meanwhile or one that moved between its two reads; a part that does
    not land now is dropped too, since the next turn reads again. A clone git cannot read costs the heads of its own
    reviews alone, and is told to unreadable with git's words. Answers the names of the reviews whose head it
    recorded."""
    where = store.repository()
    if where is None:
        return []
    records = records_of(where, store.reviews_of(where))
    read = Registry(clones.read())
    made: list[str] = []
    for name, record in records.items():
        if not isinstance(record, dict) or record["state"] != "open":
            continue
        clone: Path | None = None
        try:
            clone = read.clone(record)
            if clone is None or not ahead_of(clone, read.branches(clone).get(LOCAL + record["branch"]), record["head"]):
                continue
        except git.GitError as error:
            if unreadable is not None:
                unreadable(f"the head of review {name} is not recorded, since a clone of product {record['product']} cannot be read: {error}")
            continue
        place = Place(where, ref(name), f"review {name}", clone)

        def make(current: Snapshot, entry: dict, clone: Path = clone, place: Place = place) -> dict | None:
            record = current.review
            head = git.ref_commit(clone, LOCAL + record["branch"])
            if record["state"] != "open" or not ahead_of(clone, head, record["head"]):
                return None
            between = recorded_span(clone, record["branch"], record["base"], record.get("baseRemote"))
            if between.head != head:
                return None
            entry[actions.UNASKED] = True
            return part_of(place, HEAD, {"head": between.head, "mergeBase": between.start}, span_over(record))

        try:
            if written(place, by, HEAD, make)[1] is not None:
                made.append(name)
        except git.GitError as error:
            if unreadable is not None:
                unreadable(f"the head of review {name} is not recorded, since the clone {clone} cannot be read: {error}")
        except common.Refused:
            continue
    return made


def head_changes(place: Place, files: Mapping[str, bytes], entry: Mapping, part: Mapping, now: model.Review) -> dict[str, bytes | None]:
    return {"review.json": dump(json.loads(files["review.json"]) | {"head": part["inputs"]["head"], "mergeBase": part["inputs"]["mergeBase"]})}


def remote_named(url: str, branch: str) -> dict:
    """Rule 357: the remote a record names for the ready signal, the URL given without credentials and the name of the
    review's branch there; refused where the URL is no one line without white space or the branch no branch name."""
    if not url or common.CONTROL.search(url) or any(c.isspace() for c in url):
        raise common.Malformed("the remote's URL is one line without white space")
    if not names.is_branch(branch):
        raise common.Malformed(f"{branch} is no name of a branch")
    return {"url": issues.without_secrets(url), "branch": branch}


def set_remote(place: Place, by: common.Writer, url: str, branch: str) -> dict:
    """Rule 357: records the remote the review names for the ready signal, its URL without credentials and the name
    of the review's branch there, by the action remote, one of FACTS, made over the remote the record names and
    judged by the landing rule of remote: refused in its words where the record names another by the time it is
    applied; the remote it names already changes nothing. Answers the new version and the remote."""
    remote = remote_named(url, branch)

    def make(current: Snapshot, _: dict) -> dict:
        return part_of(place, REMOTE, {"remote": remote}, {"remote": current.review.get("remote")})

    return {"version": written(place, by, REMOTE, make)[0], "remote": remote}


def remote_changes(place: Place, files: Mapping[str, bytes], entry: Mapping, part: Mapping, now: model.Review) -> dict[str, bytes | None]:
    return {"review.json": dump(json.loads(files["review.json"]) | {"remote": part["inputs"]["remote"]})}


def change_product(place: Place, by: common.Writer, product: str, cat: issues.Catalog | None = None) -> dict:
    """Rule 118: gives the review another product, a product of the state repository named in full, in one commit with
    a product event in the conversation, on an open or a finished review alike, one of FACTS: it ends no approval and
    no ready signal, is news for no one, and moves the time of the review's last activity. The product it has already
    changes nothing. A review named by its branch keeps the product its name holds, rule 345. Made over the product the
    record names, it is refused, by the landing rule of product, where the record names another by the time it is
    applied. Answers the new version and the product."""
    if names.name_of(place.ref) is not None:
        raise common.Refused(f"{place.shown} is named by its product, which it keeps; open a review of the branch for the other product")
    issues.found_thing(catalog_of(cat), "product", issues.name_value(product))

    def make(current: Snapshot, _: dict) -> dict:
        return part_of(place, PRODUCT, {"product": product}, {"product": current.review["product"]})

    return {"version": written(place, by, PRODUCT, make)[0], "product": product}


def product_changes(place: Place, files: Mapping[str, bytes], entry: Mapping, part: Mapping, now: model.Review) -> dict[str, bytes | None]:
    record, product = json.loads(files["review.json"]), part["inputs"]["product"]
    moved = entry_event(PRODUCT, entry, **{"from": record["product"], "to": product})
    return {"review.json": dump(record | {"product": product})} | appended(files, CONVERSATION, moved)


def change_labels(place: Place, by: common.Writer, add: Sequence[str] = (), remove: Sequence[str] = ()) -> dict:
    """Rule 119: adds labels to the review at the end of its labels and takes labels out of them, in one commit with a
    labels event in the conversation that names those added and those taken out, on an open or a finished review
    alike, one of FACTS, as a change of product is. A label is any one line, whether or not the product offers it; the
    labels stand after the product in the record, which leaves them out when there are none. A label it holds already
    is not added again, and one it does not hold changes nothing when it is to be taken out, by the landing rule of
    labels, rule 370; a change that adds and takes out nothing writes nothing. Answers the new version and the
    labels."""
    added, taken = issues.unique(map(issues.label_value, add)), issues.unique(map(issues.label_value, remove))
    if not added and not taken:
        raise common.Malformed("name a label to add or to take out")
    if set(added) & set(taken):
        raise common.Malformed(f"{issues.joined(sorted(set(added) & set(taken)))} cannot be added and taken out at once")
    after: list[str] = []

    def make(current: Snapshot, _: dict) -> dict | None:
        held = list(current.review.get("labels", []))
        new = [label for label in added if label not in held]
        after[:] = [label for label in held if label not in taken] + new
        return part_of(place, LABELS, {"added": new, "removed": taken})

    return {"version": written(place, by, LABELS, make)[0], "labels": after}


def labels_changes(place: Place, files: Mapping[str, bytes], entry: Mapping, part: Mapping, now: model.Review) -> dict[str, bytes | None]:
    """The labels a part adds at the end of the record's labels, those it holds already passed over, and those it
    takes out that the record holds, with the labels event that names them."""
    record = json.loads(files["review.json"])
    held = list(record.get("labels", []))
    new = [label for label in part["inputs"]["added"] if label not in held]
    gone = [label for label in part["inputs"]["removed"] if label in held]
    labels = [label for label in held if label not in gone] + new
    rest = [(key, value) for key, value in record.items() if key != "labels"]
    at = 1 + next(n for n, (key, _) in enumerate(rest) if key == "product")
    fields = dict(rest[:at] + ([("labels", labels)] if labels else []) + rest[at:])
    changed = ({"added": new} if new else {}) | ({"removed": gone} if gone else {})
    return {"review.json": dump(fields)} | appended(files, CONVERSATION, entry_event(LABELS, entry, **changed))


def register_clone(clone: Path, product: str | None, cat: issues.Catalog | None = None) -> list[str]:
    """Rules 436 and 437: puts the clone, a shared git directory, in the registry, among the clones of the product
    named in full, or else of the one product whose origin is a remote of the clone, and answers the products it is
    a clone of on this machine now; where the remotes fit none and the registry names the clone, the products it
    names, writing nothing. Refused where the remotes fit several, and where they fit none and the registry names the
    clone for none, in no_product's words. It commits nothing: which clone a user names for a product is the user's."""
    if product is not None:
        clones.add(product, clone)
        return [product]
    cat = catalog_of(cat)
    fits = issues.unique(name for name, _, _ in issues.products_for(cat, remotes_of(clone)))
    if len(fits) > 1:
        raise common.Refused(f"{issues.joined(fits)} {'both' if len(fits) == 2 else 'all'} have an origin that is a remote of this clone; name the product {BY_REGISTER}")
    if fits:
        clones.add(fits[0], clone)
        return fits
    named = clones.products_of(clone)
    if not named:
        raise common.Refused(no_product(clone, BY_REGISTER))
    return named


def unregister_clone(clone: Path, product: str | None) -> list[str]:
    """Rule 436: takes the clone, a shared git directory, out of the registry, out of the list of the product named
    in full or out of every list, and answers the products whose lists held it. A clone whose remotes fit a product
    stays that product's clone by them, rule 431. It commits nothing."""
    return clones.drop(clone, product)


def through_of(named: Mapping[str, str]) -> str | None:
    """The name a command posted a review ref commit through for the reviewer, rule 59, read from the commit's
    trailers: its Through trailer, which counts only beside the Role trailer reviewer, as an event's through is
    allowed only beside the role reviewer."""
    return named.get("Through") if named.get("Role") == common.REVIEWER else None


def poster(author: str, message: str) -> str:
    """The name a review ref commit counts as written by for wait: the name a command posted it through for the
    reviewer, or else its author."""
    return through_of(common.trailers(message)) or author


def own_last(place: Place, caller: str) -> str:
    """The caller's newest commit on the review, or the review's first commit when the caller made none."""
    chain = git.authored(place.store, head_of(place))
    return last_own(chain, caller) or chain[0][0]


def last_own(chain: list[tuple[str, str, str]], caller: str) -> str | None:
    """The newest commit that caller wrote, as poster reads it, of a chain as git.authored gives it, oldest first; a
    migration is no one's. None when caller wrote none."""
    own = [sha for sha, author, message in chain if poster(author, message) == caller and message.partition(" ")[0] != MIGRATE]
    return own[-1] if own else None


def answered(git_dir: Path, ref: str, version: str, threads: Sequence[Mapping], caller: str) -> set[str]:
    """Rules 152, 154 and 352: the resolved threads among those given, of the review ref or comments ref, the full
    ref given, in git_dir at the commit its version names, whose last message is another name's than caller's, as
    show -u reads a name, and came after the caller's last write there: past the length of the thread's log at that
    commit, which one batch reads, every event counting where the thread is newer than that commit. None for a caller
    who never wrote there, to whom nothing can have been answered, and for a version that is no version of the ref.
    Commits are compared by the order of the ref's history, never by their times."""
    resolved = [thread for thread in threads if thread["state"] == "resolved"]
    commit = None if not resolved else in_chain(git_dir, version, git.ref_commit(git_dir, ref))
    last = None if commit is None else last_own(git.authored(git_dir, commit), caller)
    if last is None:
        return set()
    logs = git.read_blobs(git_dir, [f"{last}:{thread_file(thread['id'])}" for thread in resolved])
    found = set()
    for thread, before in zip(resolved, logs, strict=True):
        events = thread["events"]
        said = [at for at, item in enumerate(events) if item["type"] == "message"]
        if said and said[-1] >= len(parse_events(before)) and events[said[-1]].get("through", events[said[-1]]["author"]) != caller:
            found.add(thread["id"])
    return found


def check_version(place: Place, version: str) -> str:
    """Rule 352: the commit of the review's ref that a version names, refused where it names none."""
    found = in_chain(place.store, version, head_of(place))
    if found is None:
        raise common.Refused(f"{version} is no version of {place.shown}; show prints the current one")
    return found


def in_chain(git_dir: Path, version: str, head: str | None) -> str | None:
    """Rule 352: the commit of the chain that ends at head that a version names, by the action id of a commit or by a
    commit's full id, the newest where several commits carry the action id; None where it names none, as always
    when there is no head."""
    if head is None or not common.VERSION.fullmatch(version):
        return None
    if common.COMMIT.fullmatch(version) and git.is_ancestor(git_dir, version, head):
        return version
    return named_commit(changes(git_dir, {head: head})[head], version)


def version_of(change: Change) -> str:
    """Rule 352: the version a commit of a ref names: the action id of its Action trailer, or its own id where it
    carries none, as a commit of before 1.5.0."""
    return change.action_id or change.sha


def named_commit(chain: Sequence[Change], version: str | None) -> str | None:
    """Rule 352: the commit of a chain, oldest first, that a version names, by its action id or its id, the newest
    where several do; None where none does, and for no version."""
    return next((change.sha for change in reversed(chain) if version is not None and version in (change.action_id, change.sha)), None)


def arrived(git_dir: Path, before: str | None, after: str, paths: list[str] | None = None) -> dict:
    """What a commit on a review ref added to the one before it, or a first commit, before None, to nothing: thread
    events, edits, a description and a state; paths, where given, the paths it changed."""
    paths = [path for _, path in git.changed_paths(git_dir, before, after)] if paths is None else paths
    old = dict.fromkeys(paths) if before is None else dict(zip(paths, git.read_blobs(git_dir, [f"{before}:{p}" for p in paths]), strict=True))
    new = dict(zip(paths, git.read_blobs(git_dir, [f"{after}:{p}" for p in paths]), strict=True))
    threads = []
    for tid in sorted(ids_under(new, "threads/", ".jsonl")):
        events = parse_events(new[thread_file(tid)])
        threads.append({"id": tid, "anchor": anchor_of_thread(events), "events": events[len(parse_events(old[thread_file(tid)])) :]})
    edits = []
    for eid in sorted(ids_under(new, "edits/", ".json")):
        patch = new.get(f"edits/{eid}.patch")
        edits.append({"id": eid, **json.loads(new[f"edits/{eid}.json"] or b"{}"), "patch": None if patch is None else patch.decode(errors="replace")})
    description = new.get(DESCRIPTION)
    records = [json.loads(data) for data in (old.get("review.json"), new.get("review.json")) if data is not None]
    ended = len(records) == 2 and records[0]["state"] != records[1]["state"]
    return {
        "threads": threads,
        "edits": edits,
        "description": None if description is None else description.decode(errors="replace"),
        "state": records[1]["state"] if ended else None,
    }


def news(place: Place, since: str | None, caller: str, head: str | None = None) -> list[dict]:
    """Each commit of the chain of the place's ref that ends at head, its newest commit when head is None, after
    since, or from its first without since, that another name than caller wrote, as poster reads it, with what it
    added, and a Done by anyone: two sessions can share a name, so the one that waits cannot always be told from the
    one that ended the review. A migration and a note are no news, and neither is a commit of an entry that changed
    nothing, as a part that a replay found to change nothing makes, rule 389; a commit made by hand is news as ever. Where since is no ancestor of head, since a replay
    built the ref again after it, the news are the commits after the two part, but those whose action ids the chain
    up to since holds, which the replay made again, rule 394."""
    found = []
    tip = head_of(place) if head is None else head
    before, made = since, set()
    chain = git.authored(place.store, tip, since)
    if chain and since is not None and not git.is_ancestor(place.store, since, tip):
        made = {named for _, _, message in git.authored(place.store, since) if (named := common.trailers(message).get("Action"))}
        before = git.merge_base(place.store, since, tip)
    for sha, author, message in chain:
        subject = message.partition("\n")[0]
        action = subject.partition(" ")[0]
        named = common.trailers(message).get("Action")
        if action not in NO_NEWS and (poster(author, message) != caller or action == "done") and named not in made:
            paths = [path for _, path in git.changed_paths(place.store, before, sha)]
            if paths or named is None:
                found.append({"commit": sha, "subject": subject} | arrived(place.store, before, sha, paths))
        before = sha
    return found


# One commit of a review ref as the review machine reads it, rule 372: model.Commit.
Change = model.Commit


def changes[K](git_dir: Path, tips: Mapping[K, str]) -> dict[K, list[Change]]:
    """Every commit of each review's ref, oldest first, by the key its tip is given under, each with the head its
    Head trailer names and the action id its Action trailer names, rules 351 and 352, None where it names none."""
    found = git.chains(git_dir, list(tips.values()))
    chains = {}
    for key, tip in tips.items():
        chain: list[Change] = []
        sha: str | None = tip
        while sha is not None:
            parent, author, at, message = found[sha]
            named = common.trailers(message)
            chain.append(Change(sha, author, at, message.partition(" ")[0], named.get("Role"), named.get("Head"), through_of(named), named.get("Action")))
            sha = parent
        chains[key] = chain[::-1]
    return chains


def words(events: list[dict]) -> list[dict]:
    """A thread's events without its project, product, labels and base events and the marks needs input, which are no
    one's word in it: a mark belongs to its message, which may stand in another thread. The last of them is the
    thread's last word, which show -u reads. In the comments of an issue, rule 602, the mark of the mirrored thread
    and an edit of a message are no one's word either: the word is the message."""
    return [e for e in events if e["type"] not in ("project", PRODUCT, LABELS, "base", NEEDS_INPUT, "mirror", "edit")]


def machine_reads(record: dict, chain: list[Change], conversation: list[dict]) -> list[str]:
    """Rule 372: the commits of a review's ref whose description and base the review machine reads: each Post all of
    the reviewer's with the verdict approve and, where the review stepped to format 9, that step and the commit before
    it; the newest commit's are the record's and the description now, which the reader has."""
    read = model.reading(record, chain, conversation)
    approving = [chain[at].sha for at, verdict in read.verdicts.items() if verdict == "approve"]
    stepped = [] if not read.step else [chain[read.step - 1].sha, chain[read.step].sha]
    return list(dict.fromkeys(approving + stepped))


def held_at(git_dir: Path, commits: list[str]) -> dict[str, tuple[bytes | None, str | None]]:
    """The description and the base that each commit of a review ref holds, read in one git call, each None where the
    commit holds no such thing, the base as one value with its remote, base_value, rule 356."""
    found = iter(git.read_blobs(git_dir, [f"{sha}:{path}" for sha in commits for path in (DESCRIPTION, "review.json")]))
    held = {}
    for sha in commits:
        description, data = next(found), next(found)
        record = issues.record_object(data)
        held[sha] = (description, None if record is None or "base" not in record else base_value(record))
    return held


def status_of(record: dict, description: bytes | None, chain: list[Change], conversation: list[dict], held: Mapping[str, tuple[bytes | None, str | None]]) -> str | None:
    """The state of an open review, rules 50, 85 and 372: what the review machine, model.review_state, reads from the
    review's own record and history, the recorded head in the place of a head read in a clone, so that two instances
    that hold the same commits read the same state. description is the description now, conversation holds the
    conversation's events, and held what the commits that machine_reads names hold, as held_at reads it. A finished
    review has no state. The base is read as one value with its remote, base_value, rule 356."""
    if record["state"] != "open":
        return None
    base = base_value(record)
    return model.review_state(record | {"base": base}, chain, conversation, {**held, chain[-1].sha: (description, base)})


def recorded_status(where: Path, tip: str, record: dict) -> str | None:
    """The state of an open review as its ref records it at the commit tip, read in the store alone, rule 111, as
    status_of reads it, so that it says where the review stood after that commit; which the watch reads. None for a
    finished review. It trusts the record and the conversation to hold what format 9 holds, as every reader of a
    review does."""
    if record["state"] != "open":
        return None
    chain = changes(where, {tip: tip})[tip]
    description, conversation = git.read_blobs(where, [f"{tip}:{DESCRIPTION}", f"{tip}:{thread_file(CONVERSATION)}"])
    events = parse_events(conversation)
    return status_of(record, description, chain, events, held_at(where, machine_reads(record, chain, events)))


def new_of(record: dict, chain: list[Change], drafted: list[int], branch: Callable[[], list[int]], head: str | None) -> dict[str, int]:
    """What is new for the reviewer in an open review since their last write on it, any commit of the reviewer's side
    that is no project change, no note, no migration and none of FACTS, rule 51: each reason with the time it is new
    since, in the order unreviewed, messages, commits, updated, ready, drafts. A message a command posted for the
    reviewer is their word and no look, rule 59: messages count from the reviewer's last write of either kind, and the
    other reasons from their last write of their own. Before the reviewer's first write of their own the review is
    unreviewed, which stands for everything the author's side did, and only drafts can be new beside it. The branch is
    new when its head is another than the one that write recorded, since the first branch commit at or after the
    write, or since the write when the head moved without one; a branch gone then and now is nothing new. The ready
    signal is new while it is the author's side's newest write, none of FACTS counted, rules 118 to 120. drafted holds
    the times of the reviewer's drafts, branch gives the committer times of the commits from the merge base to the
    head, in seconds since the epoch, asked for only where the head moved since that write, rule 428, and head is
    the branch's head now. A finished review has nothing new."""
    if record["state"] != "open":
        return {}
    reviewers = record["reviewers"]
    found: dict[str, int] = {}
    written = [i for i, c in enumerate(chain) if c.side(reviewers) == common.REVIEWER and c.action not in NO_WRITE]
    looked = [i for i in written if chain[i].through is None]
    if not looked:
        found["unreviewed"] = common.seconds(record["opened"])
    else:
        last = chain[looked[-1]]
        theirs = [c for c in chain[looked[-1] + 1 :] if c.side(reviewers) == common.AGENT and c.action not in (MIGRATE, *FACTS)]
        unanswered = [c for c in chain[written[-1] + 1 :] if c.side(reviewers) == common.AGENT]
        times = {
            "messages": [c.at for c in unanswered if c.action in MESSAGES],
            "commits": [min([at for at in branch() if at >= last.at], default=last.at)] if head != last.head else [],
            "updated": [c.at for c in theirs if c.action in UPDATES],
            "ready": [theirs[-1].at] if theirs and theirs[-1].action == READY else [],
        }
        found |= {reason: min(when) for reason, when in times.items() if when}
    if drafted:
        found["drafts"] = min(drafted)
    return found


def branch_times(git_dir: Path, between: Span) -> list[int]:
    """The committer time of each commit of the branch in the span, from the merge base to the head."""
    return git.committer_times(git_dir, between.start, between.head) if between.start and between.head else []


def recorded_times(clone: Path | None, record: dict, head: str | None) -> list[int]:
    """Rule 428: branch_times of an open review in its clone, from the merge base its record holds to the head shown,
    since the listing reads no merge base of its own; none where the clone lacks that merge base, as a shallow one
    can."""
    start = record["mergeBase"]
    if record["state"] != "open" or clone is None or head is None or not start or git.object_type(clone, start) != "commit":
        return []
    return branch_times(clone, Span(start, head))


def state_of(git_dir: Path, current: Snapshot, chain: list[Change]) -> str | None:
    """The state of the review at the commit current, whose ref's commits up to it are chain, read in the store
    git_dir alone, rules 50, 85 and 372."""
    conversation = current.threads().get(CONVERSATION, [])
    held = {} if current.review["state"] != "open" else held_at(git_dir, machine_reads(current.review, chain, conversation))
    return status_of(current.review, current.files.get(DESCRIPTION), chain, conversation, held)


def ready(place: Place, by: common.Writer, given: str | None = None) -> dict:
    """The ready signal of the author's side, rule 52: one ready event in the conversation of a review that the
    review machine reads approved, after the head its branch moved to is recorded, rule 354, once a remote branch that
    the clone of the review knows holds the approved commit, the remote chosen_remote chooses with the remote -o
    gives, rules 456 and 457 of the commands. Where the record named no remote, or -o names another, the remote
    checked is recorded by the action remote, one commit just before the ready, and a ready refused records none,
    rule 458. A review that is ready already gets no second ready, and with -o records that remote alone; any other is
    refused, and so is every review while no clone of this machine has its branch, rules 360 and 437. The remote and
    the ready are entries of their own, judged together before either is appended. The ready is made over the
    approving Post all, by its action id or, of before, its commit, rule 351, and judged by its landing rule, rule
    370: it lands while the review reads approved by that Post all, and one that reads ready already is nothing."""
    status: list[tuple[str | None, str | None]] = [(None, None)]

    def checked(current: Snapshot, _: dict) -> dict | None:
        record = current.review
        status[0] = (None, None)
        if record["state"] != "open":
            return None
        clone = code_of(place, record)
        status[0] = approval_now(place, current)
        if status[0][0] not in (APPROVED, READY):
            raise common.Refused(f"{place.shown} needs input; the ready signal is given on a review that is approved, and refused on any other")
        if status[0][0] == READY and given is None:
            return None
        if git.ref_commit(clone, LOCAL + record["branch"]) is None:
            raise common.Refused(no_clone(place, record))
        chosen = chosen_remote(clone, record, given, store.review_name(place.ref) or place.ref)
        if not chosen.record:
            return None
        remote = remote_named(next(url for name, url in remotes_of(clone) if name == chosen.remote), chosen.branch)
        return part_of(place, REMOTE, {"remote": remote}, {"remote": record.get("remote")})

    def make(current: Snapshot, _: dict) -> tuple[dict, model.Review]:
        # A remote recorded just before ends no approval, so the review reads as it read before it.
        return part_of(place, READY, over={"approval": status[0][1]}), now_of(place, current, status[0])

    return {"version": written(place, by, READY, checked, make)[0]}


def ready_changes(place: Place, files: Mapping[str, bytes], entry: Mapping, part: Mapping, now: model.Review) -> dict[str, bytes | None]:
    return dict(appended(files, CONVERSATION, entry_event(READY, entry)))


def open_changes(place: Place, files: Mapping[str, bytes], entry: Mapping, part: Mapping, now: model.Review) -> dict[str, bytes | None]:
    return {"review.json": dump(part["inputs"]["record"]), DESCRIPTION: part["inputs"]["description"].encode()}


# Rule 370: what each kind of part of a review's entry changes of its files, by the word its commit's subject starts
# with; a note and a run specification by what they do.
CHANGES: dict[str, Callable[[Place, Mapping[str, bytes], Mapping, Mapping, model.Review], dict[str, bytes | None]]] = {
    "open": open_changes,
    "thread": thread_changes,
    "comment": thread_changes,
    "reply": reply_changes,
    "resolve": resolve_changes,
    "reopen": resolve_changes,
    "apply": apply_changes,
    "edit": edit_changes,
    "withdraw": withdraw_changes,
    "describe": describe_changes,
    "post": post_changes,
    NOTE: partial(kept_changes, NOTE),
    SPEC: partial(kept_changes, SPEC),
    "done": done_changes,
    "pull": take_changes,
    "base": base_changes,
    PRODUCT: product_changes,
    LABELS: labels_changes,
    READY: ready_changes,
    HEAD: head_changes,
    REMOTE: remote_changes,
}
actions.APPLY["review"] = applied_part
actions.FINISHED["review"] = partial(consumed, durable=True)
actions.RESTORE["review"] = partial(restored, durable=True)
actions.HELD["review"] = joined


def acted_at(chain: list[Change]) -> int:
    """The review's own last write, rules 46, 73 and 358: the newest time among the commits of the review ref that
    move its activity, none of NO_ACTIVITY, since a commit made again on another instance keeps the time it was made
    at, which can be older than the commit before it; and no head the server recorded by itself, for neither side,
    rule 354, whose time is the moment a server saw the branch, which the commit time of the branch's head counts
    already, so that every instance reads the same activity."""
    return max(c.at for c in chain if c.action not in NO_ACTIVITY and not (c.action == HEAD and c.role is None))


def drafted_times(opening: str) -> list[int]:
    """When each of the reviewer's drafts on the review was made or last changed, in seconds since the epoch."""
    path = drafts_file(opening)
    try:
        drafts = json.loads(path.read_text(encoding="utf-8"))
        written = int(path.stat().st_mtime)
    except FileNotFoundError:
        return []
    # Drafts kept before they carried a time count from the last write of their file.
    return [common.seconds(d["at"]) if "at" in d else written for d in drafts]


def listed(where: Path, cat: issues.Catalog, tips: Mapping[str, str], records: Mapping[str, dict]) -> dict[str, dict]:
    """The listing's entry of each review given by name with its tip and its record, rules 111, 120 and 121: its ref,
    commits and files read in the store, its branch and the commits of the code in this machine's clone of it, and
    what names it in the catalog. Read with a few git calls whatever the number of reviews, rule 428: the history of
    the review refs, and each clone's branches once, from which every review's clone is chosen, rule 360, and the
    remotes of a clone only where a review's base names a remote; of one review alone, the commits of its branch from
    the merge base its record holds, only where its head is another than the reviewer's last write recorded, the one
    case new_of reads them, and how its head stands to the recorded one where the two differ. It shows the head as
    span shows it, rule 355, and gives the recorded span, how the head shown stands to it, and the full ref the base
    resolves to, read from the clone's refs. A review with no clone here reads as one whose branch is gone. A review
    one of whose files cannot be read, as listed_parts reads them, is the entry of its name and of that refusal, and
    the others are listed all the same. Its activity is the newest of its newest commit that moves it, its branch
    head, its drafts and, rule 271, the newest attach of a file to it along the catalog's commit."""
    if not tips:
        return {}
    attached = cat.attached
    chains = changes(where, tips)
    folders = ("threads", "edits", "notes")
    trees = git.tree_entries(where, [f"{tip}:{folder}" for tip in tips.values() for folder in folders])
    contents: list[dict[str, str]] = []
    for i, tip in enumerate(tips.values()):
        thread_tree, edit_tree, note_tree = (trees[len(folders) * i + n] or {} for n in range(len(folders)))
        contents.append({DESCRIPTION: f"{tip}:{DESCRIPTION}"} | {f"threads/{k}": v for k, v in thread_tree.items()} | {f"edits/{k}": v for k, v in edit_tree.items() if k.endswith(".json")} | {f"notes/{k}": v for k, v in note_tree.items()})
    blobs = iter(git.read_blobs(where, [blob for files in contents for blob in files.values()]))
    files = {name: {path: next(blobs) or b"" for path in found} for name, found in zip(tips, contents, strict=True)}
    read = Registry(clones.read())
    found_in = review_clones(records, read)
    present = {clone: clone is not None for clone in set(found_in.values())}
    branches = {clone: {} if clone is None else read.branches(clone) for clone in present}
    remotes: dict[Path, list[tuple[str, str]]] = {}
    heads: dict[str, str | None] = {}
    bases: dict[str, str | None] = {}
    for name, record in records.items():
        kept, clone, local = recorded(record), found_in[name], branches[found_in[name]].get(LOCAL + record["branch"])
        # Rule 355: a clone that lacks the branch shows the recorded span.
        heads[name] = kept[1] if kept is not None else local if local is not None else record["head"]
        if clone is not None and record.get("baseRemote") is not None and clone not in remotes:
            remotes[clone] = remotes_of(clone)
        candidates = [] if clone is None else base_candidates(remotes.get(clone, []), record["base"], record.get("baseRemote"))
        bases[name] = next((ref for ref in candidates if ref in branches[clone]), None)
    times = {clone: {} if clone is None else git.commit_times(clone, sorted({head for name in tips if found_in[name] == clone and (head := heads[name])})) for clone in present}
    parts: dict[str, tuple[dict[str, list[dict]], list[dict], list[dict]]] = {}
    entries: dict[str, dict] = {}
    for name, found in files.items():
        try:
            parts[name] = listed_parts(Place(where, ref(name), f"review {name}", found_in[name] if present[found_in[name]] else None), found)
        except common.Refused as refused:
            entries[name] = {"name": name, "refused": str(refused)}
    held = held_at(where, [sha for name in parts if records[name]["state"] == "open" for sha in machine_reads(records[name], chains[name], parts[name][0].get(CONVERSATION, []))])
    for name, (threads, edits, notes) in parts.items():
        tip, record, chain, found, clone = tips[name], records[name], chains[name], files[name], found_in[name]
        head = heads[name] if heads[name] in times[clone] else None
        drafted = drafted_times(version_of(chain[0]))
        based = bases[name]
        new = new_of(record, chain, drafted, partial(recorded_times, clone, record, head), head)
        added = attached.get(f"reviews/{name}")
        entries[name] = {
            "name": name,
            "opening": version_of(chain[0]),
            "version": version_of(chain[-1]),
            "head": head,
            "title": record["title"],
            "branch": record["branch"],
            "base": record["base"],
            "baseRef": based,
            "recorded": {"head": record["head"], "mergeBase": record["mergeBase"]},
            "relation": relation_of(clone, head, record["head"]),
            "state": record["state"],
            "author": record["author"],
            "product": issues.product_ref(cat, record["product"]),
            "labels": record.get("labels", []),
            "projects": issues.all_projects_of(cat, name),
            "partOf": issues.review_part_of(cat, name),
            "clone": None if clone is None else {"path": str(clone)},
            **({"formerly": record["formerly"]} if "formerly" in record else {}),
            "opened": record["opened"],
            "finished": None if record["state"] == "open" else record["finished"],
            "activity": common.iso(max([acted_at(chain), *([times[clone][head]] if head else []), *drafted, *([common.seconds(added.at)] if added else [])])),
            "openThreads": sum(1 for tid, events in threads.items() if tid != CONVERSATION and thread_state(events) == "open"),
            "drafts": len(drafted),
            "pendingEdits": sum(1 for edit in edits if edit["state"] == "pending"),
            "status": status_of(record, found[DESCRIPTION], chain, threads.get(CONVERSATION, []), held),
            "new": list(new),
            "newSince": common.iso(min(new.values())) if new else None,
            "noteCount": len(notes),
            "newestNote": newest_note(notes),
        }
    return entries


def listed_parts(place: Place, files: Mapping[str, bytes]) -> tuple[dict[str, list[dict]], list[dict], list[dict]]:
    """What the listing reads of the files of a review's tip: the threads, by id, the records of its edits and its
    notes, each a JSON object, and refused in words that name the review and the file where one is none."""
    logs = {path.removeprefix("threads/").removesuffix(".jsonl"): data for path, data in sorted(files.items()) if path.startswith("threads/") and path.endswith(".jsonl")}
    threads = {tid: thread_log(place, tid, data) for tid, data in logs.items()}
    edits = [record_in(place, data, f"record of edit {path.removeprefix('edits/').removesuffix('.json')}") for path, data in sorted(files.items()) if path.startswith("edits/")]
    return threads, edits, notes_of(place, files)


def thread_log(place: Place, tid: str, data: bytes | None) -> list[dict]:
    """The events of thread tid's log, each line a JSON object, refused in words that name the review and the thread
    where a line is none."""
    events = []
    for n, line in enumerate((data or b"").split(b"\n"), start=1):
        if line.strip():
            found = issues.record_object(line)
            if found is None:
                raise common.Refused(f"{place.shown} holds a thread {tid} whose line {n} is no JSON object")
            events.append(found)
    return events


def listing(cat: issues.Catalog | None = None) -> dict:
    """Rules 114 and 115: the entry of every review of the state repository, as listed gives it, of the review refs the
    catalog read, in the order git lists them. A ref that is no review this version reads is an entry of its name and
    of the refusal that reading it gives, and the others are listed all the same."""
    cat = catalog_of(cat)
    where = store.repository()
    if where is None:
        return {"reviews": []}
    names = list(cat.tips)
    records = records_of(where, cat.tips)
    read = {name: record for name, record in records.items() if isinstance(record, dict)}
    entries = listed(where, cat, {name: cat.tips[name] for name in read}, read)
    return {"reviews": [entries[name] if name in entries else {"name": name, "refused": f"review {name} {records[name]}"} for name in names]}


def listing_version() -> dict:
    """What a page compares to learn that the listing changed, rules 19 and 360: a digest of what the listing is made
    of, main and the review refs of both families of the state repository and its screen names, the registry of
    clones, and each clone a review is read in, as review_clones gives it, with every clone the registry names of
    the review's product, whose branch can make clone_of take it, with whether git reads a repository there and, for
    one of an open review, its branch refs; and the reviewer's drafts files with their times of last write, which
    drafts without a time of their own count from. Each clone is read once, as the listing reads it, rule 428."""
    digest = hashlib.sha256()
    where = store.repository()
    if where is not None:
        heads = git.refs(where, store.MAIN, *store.REVIEW_PREFIXES)
        settings = common.settings([common.WEBUSER, common.CLIUSER, "user.name"])
        registry = clones.read()
        digest.update(json.dumps([sorted(heads.items()), sorted(settings.items()), sorted(registry.items())]).encode() + b"\n")
        records = {name: record for name, record in records_of(where, store.named_reviews(heads)).items() if isinstance(record, dict)}
        read = Registry(registry)
        read_in = review_clones(records, read)
        wanted: dict[str, bool] = {}
        for name, record in records.items():
            for clone in [*registry.get(record["product"], []), *([] if read_in[name] is None else [str(read_in[name])])]:
                wanted[clone] = wanted.get(clone, False) or record["state"] == "open"
        for clone, live in sorted(wanted.items()):
            present = read.held(Path(clone))
            refs = read.branches(Path(clone)) if present and live else {}
            digest.update(json.dumps([clone, present, sorted(refs.items())]).encode() + b"\n")
    folder = common.repository_dir() / "drafts"
    for file in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        digest.update(json.dumps([file.name, file.stat().st_mtime_ns]).encode() + file.read_bytes() + b"\n")
    return {"version": digest.hexdigest()[:16]}


def seen_commits(git_dir: Path | None, between: Span, seen_head: str | None) -> set[str]:
    """The commits of the review that the head the reviewer last saw does not reach, every one when that head is
    unknown or gone, rule 20; none while the clone, git_dir, is missing."""
    if git_dir is None or between.start is None or between.head is None:
        return set()
    known = seen_head is not None and git.object_type(git_dir, seen_head) == "commit"
    return git.unseen(git_dir, between.start, between.head, seen_head if known else None)


def after_seen(chain: list[Change], seen_version: str | None) -> list[Change]:
    """Rule 352: the commits of the review ref after the version the reviewer last saw, by an action id or a commit's
    id, every one when it is none of the review's."""
    seen = named_commit(chain, seen_version)
    return chain[[c.sha for c in chain].index(seen) + 1 :] if seen is not None else chain


def news_view(place: Place, seen_version: str | None, seen_head: str | None) -> dict:
    """How many branch commits, and actions of the agent's side, are new since the reviewer last saw the review,
    rule 20; a migration and a note are none."""
    chain = changes(place.store, {place.ref: head_of(place)})[place.ref]
    (data,) = git.read_blobs(place.store, [f"{chain[-1].sha}:review.json"])
    record = readable(place, record_of(place, data or b""))
    actions = [c for c in after_seen(chain, seen_version) if c.action not in NO_NEWS and c.side(record["reviewers"]) == common.AGENT]
    return {"commits": len(seen_commits(place.clone, span(place.clone, record), seen_head)), "actions": len(actions)}


def language_of(path: str) -> str:
    return LANGUAGES.get(PurePosixPath(path).suffix.lower(), "plaintext")


def changed_files(git_dir: Path | None, between: Span, path: str | None = None) -> list[dict]:
    """The files that differ between the merge base and the head, or only the one path when it is named, each with
    the objects of its two sides, rule 331; none while the clone, git_dir, is missing."""
    if git_dir is None or between.start is None or between.head is None:
        return []
    paths = git.changed_paths(git_dir, between.start, between.head, path)
    asked = [(commit, changed) for _, changed in paths for commit in (between.start, between.head)]
    sides = git.read_blobs(git_dir, [f"{commit}:{changed}" for commit, changed in asked])
    held = [side for status, _ in paths for side in (status != "A", status != "D")]
    ids = blobs_of(git_dir, asked, held)
    sections = iter(git.patch_sections(git_dir, between.start, between.head, path))
    files = []
    for i, (status, changed) in enumerate(paths):
        rows = [row["type"] for section in [next(sections, "") for _ in range(2 if status == "T" else 1)] for hunk in parse_hunks(section) for row in hunk["lines"]]
        binary = any(is_binary(data) for data in sides[2 * i : 2 * i + 2] if data is not None)
        added, removed_lines = (0, 0) if binary else (rows.count("+"), rows.count("-"))
        files.append(
            {
                "path": changed,
                "status": status,
                "additions": added,
                "deletions": removed_lines,
                "binary": binary,
                "language": language_of(changed),
                "blobs": {"base": ids[2 * i], "head": ids[2 * i + 1]},
            }
        )
    return files


def blobs_of(git_dir: Path, asked: list[tuple[str, str]], held: list[bool]) -> list[str | None]:
    """The id of the object at each (commit, path) asked, read in one batch, None where the commit holds nothing there.
    A submodule names a commit that the clone does not hold, which the batch cannot name, so a path that held says is
    there and the batch did not name is read from the tree of its folder."""
    ids = [None if found is None else found[0] for found in git.object_ids(git_dir, [f"{commit}:{path}" for commit, path in asked])]
    lacking = [n for n, sha in enumerate(ids) if sha is None and held[n]]
    folders = [f"{asked[n][0]}:{asked[n][1].rpartition('/')[0]}" for n in lacking]
    for n, entries in zip(lacking, git.tree_modes(git_dir, folders), strict=True):
        entry = None if entries is None else entries.get(asked[n][1].rpartition("/")[2])
        ids[n] = None if entry is None else entry[1]
    return ids


def held_paths(threads: list[dict], drafts: list[dict], edits: list[dict]) -> set[str]:
    """The files that hold something of the review on them, rule 88: a thread, resolved or outdated alike, a drafted
    thread, a pending edit, a drafted edit and a drafted withdraw of an edit."""
    paths = {t["anchor"]["path"] for t in threads if t["anchor"] is not None and "path" in t["anchor"]}
    paths |= {e["path"] for e in edits if e["state"] == "pending"}
    of_edit = {e["id"]: e["path"] for e in edits}
    return paths | {path for draft in drafts if isinstance(path := drafted_path(draft, of_edit), str)}


def drafted_path(draft: dict, of_edit: Mapping[str, str]) -> object:
    """The file a draft is on, or a value that is no text when the draft names no file: the drafts file can hold a
    draft that no check of the server lets in today."""
    kind, anchor, edit = draft.get("kind"), draft.get("anchor"), draft.get("edit")
    if kind == "thread" and isinstance(anchor, dict):
        return anchor.get("path")
    if kind == "edit":
        return draft.get("path")
    return of_edit.get(edit) if kind == "withdraw" and isinstance(edit, str) else None


def unchanged_files(git_dir: Path | None, between: Span, changed: list[dict], paths: set[str]) -> list[dict]:
    """The files among paths that the head holds and that do not differ between the merge base and the head, by
    path, rule 88; none when either end of the span or the clone, git_dir, is missing, as for the changed files."""
    if git_dir is None or between.start is None or between.head is None:
        return []
    asked = sorted(paths - {f["path"] for f in changed})
    found = git.read_blobs(git_dir, [f"{between.head}:{path}" for path in asked])
    return [unchanged_entry(path, data) for path, data in zip(asked, found, strict=True) if data is not None]


def unchanged_entry(path: str, data: bytes) -> dict:
    return {"path": path, "status": None, "additions": 0, "deletions": 0, "binary": is_binary(data), "language": language_of(path)}


def opened_threads(place: Place, current: Snapshot) -> dict[str, list[dict]]:
    """The threads of a commit of the review's ref in the order they were opened: by the commit of the ref's history
    that added each one's log, the oldest first, and those one commit added, as a Post all adds its drafts, in the
    order of their ids. Ids are random and an event's time counts whole seconds, so neither orders the threads by
    itself."""
    threads = current.threads()
    added = [path.removeprefix("threads/").removesuffix(".jsonl") for *_, paths in reversed(git.file_log(place.store, current.commit, ["threads"])) for status, path in paths if status == "A"]
    rank = {tid: n for n, tid in enumerate(dict.fromkeys(added))}
    return dict(sorted(threads.items(), key=lambda item: rank[item[0]]))


def threads_view(positions: Positions, threads: Mapping[str, list[dict]], reviewers: list[str]) -> list[dict]:
    """The threads, each with where its lines are at the head and where it sits there, and each event with the side
    that wrote it, read by the names reviewers holds for an event that recorded none."""
    found = []
    for tid, events in threads.items():
        anchor = anchor_of_thread(events)
        sits = {"position": None, "place": None} if anchor is None else positions.where(anchor)
        found.append(
            {
                "id": tid,
                "anchor": anchor,
                **sits,
                "outdated": anchor is not None and sits["position"] is None,
                "state": thread_state(events),
                "events": [e | {"role": event_side(e, reviewers)} for e in events],
            }
        )
    return found


def relation_of(clone: Path | None, shown: str | None, held: str | None) -> str:
    """Rule 355: how the shown head stands to the recorded head, held, in the words of model.relation with the shown
    head as the local one: ahead where it comes after the recorded head, behind where before it; none where this
    machine lacks one of them."""
    if clone is None or shown is None or held is None:
        return "none"
    if shown == held:
        return model.SAME.name
    if git.object_type(clone, held) != "commit":
        return "none"
    return model.relation(shown, held, lambda one, other: git.is_ancestor(clone, one, other)).name


def remote_branch(clone: Path, record: dict) -> tuple[str, str] | None:
    """Rule 357: the clone's record of the review's remote branch, as the clone names it, REMOTE/BRANCH, and its
    commit: refs/remotes/R/BRANCH of the first remote R of the clone, in its order, whose URL is one repository with
    the URL the record names and that has it; None where the record names no remote or the clone has no such record."""
    named = record.get("remote")
    if named is None:
        return None
    for remote in dict.fromkeys(name for name, url in remotes_of(clone) if issues.one_repository(url, named["url"])):
        found = git.ref_commit(clone, f"refs/remotes/{remote}/{named['branch']}")
        if found is not None:
            return f"{remote}/{named['branch']}", found
    return None


def branch_relation(clone: Path | None, record: dict) -> tuple[model.Relation, str | None] | None:
    """Rule 367: the branch relation of this machine for the review, with the clone's name of the remote branch, None
    where there is none: the head of the review's branch as a local branch in this machine's clone, or, where it has
    none, the recorded head, against the clone's record of the remote branch, of which none counts as ahead. None
    where this machine has neither head."""
    local = None if clone is None else git.ref_commit(clone, LOCAL + record["branch"])
    local = local or record["head"]
    if local is None:
        return None
    remote = None if clone is None else remote_branch(clone, record)
    if clone is None or remote is None:
        return model.AHEAD, None
    return model.relation(local, remote[1], lambda one, other: git.is_ancestor(clone, one, other)), remote[0]


def code_view(place: Place, current: Snapshot, between: Span) -> dict:
    """Rules 355 and 356: what every view of a review gives of its code beside the shown span: the full ref the base
    resolves to in this machine's clone, None where it resolves to none; the recorded span; how the shown head stands
    to the recorded one; the branch relation with the clone's name of the remote branch; the words an approval and a
    done would be refused with for the view's own reads, None where nothing refuses, rule 373; the blob of the
    description; and the number of marks needs input in the conversation."""
    record, clone = current.review, place.clone
    based = None if clone is None else resolved_base(clone, record)
    branch = branch_relation(clone, record)
    approve, done_refused = refusals_of(place, record, between, branch)
    conversation = current.threads().get(CONVERSATION, [])
    return {
        "baseRef": None if based is None else based[0],
        "recorded": {"head": record["head"], "mergeBase": record["mergeBase"]},
        "relation": relation_of(clone, between.head, record["head"]),
        "branch": None if branch is None else {"relation": branch[0].name, "remote": branch[1]},
        "refusals": {"approve": approve, "done": done_refused},
        "descriptionBlob": current.blobs.get(DESCRIPTION),
        "marks": sum(1 for event in conversation if event["type"] == NEEDS_INPUT),
    }


def refusals_of(place: Place, record: dict, between: Span, branch: tuple[model.Relation, str | None] | None) -> tuple[str | None, str | None]:
    """Rule 373: the words an approval and a done of the review are refused with, None where nothing refuses, for its
    record, the shown span and the branch relation as branch_relation reads it: one source for the view's refusals
    and the checks of the requests themselves, so that the two never disagree."""
    clone = place.clone
    relation = model.AHEAD if branch is None else branch[0]
    holds = clone is not None and record["head"] is not None and git.object_type(clone, record["head"]) == "commit"
    name = store.review_name(place.ref) or place.ref
    approve = model.approval_request(record["state"] == "open", holds, between.head == record["head"], relation, name=name, head=record["head"])
    return approve, model.done_request(relation)


def approval_refused(place: Place, record: dict) -> str | None:
    """Rule 373: what an approval made now checks before it is made, on the record as the write read it under the
    lock, in this machine's clone of the review, rule 367: refusals_of for the span it shows there and its branch
    relation."""
    return refusals_of(place, record, span(place.clone, record), branch_relation(place.clone, record))[0]


def done_refused(place: Place, record: dict) -> str | None:
    """Rules 373 and 375: what a done made now checks before it is made, as refusals_of reads it: the branch relation
    alone, in this machine's clone of the review, the command's own for a command, rule 367, a done needing no code."""
    branch = branch_relation(place.clone, record)
    return model.done_request(model.AHEAD if branch is None else branch[0])


def facts_of(place: Place, record: dict, cat: issues.Catalog) -> dict:
    """Rules 118 to 121 and 360: what the listing, the page and the command show of a review beside its record: its
    name, its product with its title, None for a title where the product is gone, its labels, this machine's clone of
    it, None where it has none, the projects and the issues that name it, all its projects, those through its issues
    among them, in the order of names, and, for a review a migration made, its name of before."""
    name = store.review_name(place.ref) or place.ref
    return {
        "name": name,
        "product": issues.product_ref(cat, record["product"]),
        "labels": record.get("labels", []),
        "projects": issues.all_projects_of(cat, name),
        "partOf": issues.review_part_of(cat, name),
        "clone": None if place.clone is None else {"path": str(place.clone)},
        **({"formerly": record["formerly"]} if "formerly" in record else {}),
    }


def state_view(place: Place, current: Snapshot, cat: issues.Catalog | None = None) -> dict:
    """What the command shows of a review: its record and state, the facts that facts_of gives with the projects
    through its issues, description, notes, run specifications, threads, edits and version, the shown span with what
    code_view gives beside it, rule 355."""
    cat = catalog_of(cat)
    between = span(place.clone, current.review)
    return {
        "review": current.review,
        **facts_of(place, current.review, cat),
        "through": issues.projects_of(cat, store.review_name(place.ref) or place.ref)["through"],
        "status": state_of(place.store, current, changes(place.store, {place.ref: current.commit})[place.ref]),
        "description": current.description,
        "version": store.version_at(place.store, current.commit),
        "head": between.head,
        "mergeBase": between.start,
        **code_view(place, current, between),
        "notes": notes_of(place, current.files),
        "specs": specs_of(place, current.files),
        "threads": threads_view(Positions(place, current.commit, between), opened_threads(place, current), current.review["reviewers"]),
        "edits": current.edits(),
    }


def review_view(name: str, seen_version: str | None = None, seen_head: str | None = None, cat: issues.Catalog | None = None) -> dict:
    """One review named in full for the page, with what is new since the version and head the reviewer last saw, rule
    20, the facts that facts_of gives with the projects through its issues, and the labels its product offers, rule
    119, with the shown span and what code_view gives beside it, rule 355. A review with no clone here shows no
    commits and no files, rule 360."""
    place = place_of(name)
    cat = catalog_of(cat)
    current = load(place)
    between = span(place.clone, current.review)
    positions = Positions(place, current.commit, between)
    commits = git.commits(place.clone, between.start, between.head) if place.clone is not None and between.start and between.head else []
    unseen = seen_commits(place.clone, between, seen_head)
    chain = changes(place.store, {place.ref: current.commit})[place.ref]
    opening = version_of(chain[0])
    drafts = drafts_of(place, current)
    threads = threads_view(positions, opened_threads(place, current), current.review["reviewers"])
    known = named_commit(chain, seen_version)
    before = git.read_blobs(place.store, [f"{known}:{thread_file(t['id'])}" for t in threads]) if known else [None] * len(threads)
    for thread, data in zip(threads, before, strict=True):
        thread["newEvents"] = len(thread["events"]) - len(parse_events(data))
    edited = sorted({e["path"] for e in current.edits() if e["state"] in ("pending", "taken")} | {str(d["path"]) for d in drafts if d.get("kind") == "edit"})
    at_head: dict[str, bytes | bool | None] = dict.fromkeys(edited, False) if place.clone is None else git.files_at(place.clone, between.head, edited)
    changed = changed_files(place.clone, between)
    return {
        "opening": opening,
        "review": current.review,
        **facts_of(place, current.review, cat),
        "through": issues.projects_of(cat, name)["through"],
        "offered": issues.offered(cat, current.review["product"]),
        "status": state_of(place.store, current, chain),
        "description": current.description,
        "version": version_of(chain[-1]),
        "head": between.head,
        "mergeBase": between.start,
        **code_view(place, current, between),
        "reviewer": common.webuser(),
        "draftsDigest": drafts_digest(drafts),
        "commits": [{"sha": sha, "subject": subject, "author": author, "at": at, "new": sha in unseen} for sha, subject, author, at in commits],
        "files": changed,
        "unchangedFiles": unchanged_files(place.clone, between, changed, held_paths(threads, drafts, current.edits())),
        "notes": notes_of(place, current.files),
        "specs": specs_of(place, current.files),
        "threads": threads,
        "edits": edits_view(current, at_head, between.head),
        "drafts": [draft_view(d, current.description, positions, at_head) for d in drafts],
        **repositories_view(place.clone, current.review),
    }


def branch_repository(clone: Path | None, record: Mapping) -> dict | None:
    """The repository the page names for the review's branch, with the source it came from, the first that holds:
    the remote the ready signal checked, the origin the record keeps, the address its product was found by, and in
    this machine's clone the remote of the branch's upstream, whatever branch it tracks there, then its remote
    origin; else the clone's folder, also where it has remotes of other names; and None with no clone here. Every URL
    is without credentials: the record's as it stores them, the clone's as without_secrets keeps them. The clone's
    remotes come from its configuration, which an operation reads once, and only where the record names none, so that
    a review whose record names one reads nothing of its clone for it."""
    for source, url in (("remote", (record.get("remote") or {}).get("url")), ("origin", record.get("origin")), ("found", (record.get("found") or {}).get("url"))):
        if url:
            return {"source": source, "url": url}
    if clone is None:
        return None
    upstream = upstream_remote(clone, record["branch"])
    if upstream is not None:
        return {"source": "upstream", "url": upstream}
    origin = next((url for name, url in remotes_of(clone) if name == "origin"), None)
    if origin is not None:
        return {"source": "clone-origin", "url": issues.without_secrets(origin)}
    return {"source": "folder", "path": str(clone.parent if clone.name == ".git" else clone)}


def repositories_view(clone: Path | None, record: Mapping) -> dict:
    """What the page names of where a review's branch lives and where it lands: the branch's repository, as
    branch_repository reads it, and the repository of the base, the record's baseRemote, only where it is not one
    repository with the branch's by issues.origin_key, None where it is or where the base is a local branch."""
    repository = branch_repository(clone, record)
    base = record.get("baseRemote")
    url = None if repository is None else repository.get("url")
    differs = base is not None and (url is None or not issues.one_repository(base, url))
    return {"repository": repository, "baseRepository": base if differs else None}


def edits_view(current: Snapshot, at_head: Mapping[str, bytes | bool | None], head: str | None) -> list[dict]:
    """The review's edits for the page: each with the file as it leaves it, when the review holds that, and each
    pending one and each one that pull took in with whether it is current. A pending edit is current while the file
    at the branch head is still what it was made on. One that pull took in is current while that holds and the head
    is still the commit pull ran on: it is in the worktree and waits for its commit. Rules 22 and 23."""
    edits = current.edits()
    for edit in edits:
        after = current.files.get(f"edits/{edit['id']}.text")
        if edit["change"] == "remove":
            edit["after"] = None
        elif after is not None:
            edit["after"] = after.decode()
        if edit["state"] in ("pending", "taken"):
            file, base = at_head.get(edit["path"], False), current.files.get(f"edits/{edit['id']}.base")
            edit["current"] = is_current(file, base) if edit["state"] == "pending" else awaits_commit(edit, file, base, head)
    return edits


def drafts_digest(drafts: list[dict]) -> str:
    return hashlib.sha256(json.dumps(drafts, sort_keys=True).encode()).hexdigest()[:16]


def version_view(name: str) -> dict:
    """What a page compares to learn that it shows an old state of the review named in full: the review's version,
    the span and the drafts, with the review's opening version, under which the page keeps what it last showed of
    the review, rule 352; and a digest of the clone's records of the remote branch the record names, which a fetch
    moves with no write to the review while the branch relation and the refusals of an open review follow them, rule
    487, read from the refs of the clone that the span of an open review listed already."""
    place = place_of(name)
    current = load(place)
    between = span(place.clone, current.review)
    opening = opening_of(place.store, current)
    named = current.review.get("remote")
    remote = [] if place.clone is None or named is None or current.review["state"] != "open" else sorted((ref, sha) for ref, sha in git.refs(place.clone, "refs/remotes/").items() if ref.endswith(f"/{named['branch']}"))
    return {"opening": opening, "version": store.version_at(place.store, current.commit), "head": between.head, "mergeBase": between.start, "drafts": drafts_digest(drafts_of(place, current)), "remote": hashlib.sha256(json.dumps(remote).encode()).hexdigest()[:16]}


def check_had(place: Place, current: Snapshot, version: str, between: Span) -> str:
    """Refuses a version, head or merge base that the review neither has nor had, rule 62, and answers the commit the
    version names. A version is the review ref's newest commit's or one before it, by its action id or the commit's
    id, rule 352. A head is the branch head now, one of its ancestors, or one that a write on
    the review recorded; a head that was read and rebased away before any write recorded it is refused. A merge base is
    the one now, the one of the head named and the base now, or one that a write recorded. The review's whole history
    is read only for a state that the cheaper checks did not find, since nearly every request names the current one.
    Versions and what writes recorded are read in the store, heads and merge bases in the clone, rule 111; while the
    clone is missing, only what writes recorded, rule 120."""
    clone = place.clone
    now = span(clone, current.review)
    head, start = between.head, between.start
    commit = current.commit if version in (current.commit, store.version_at(place.store, current.commit)) else in_chain(place.store, version, current.commit)
    if commit is None:
        raise common.Malformed(f"{version} is no version of the review")
    if commit == current.commit and head == now.head and start == now.start:
        return commit
    written: list[dict[str, str]] | None = None

    def recorded(name: str) -> set[str | None]:
        nonlocal written
        if written is None:
            written = [common.trailers(message) for *_, message in git.chains(place.store, [current.commit]).values()]
        return {t.get(name) for t in written}

    if head is not None and head != now.head and not (clone is not None and now.head and git.is_ancestor(clone, head, now.head)) and head not in recorded("Head"):
        raise common.Malformed(f"{head} is no head the review's branch has or had")
    if start is None or start == now.start:
        return commit
    base = None if clone is None else base_commit(clone, current.review["base"], current.review.get("baseRemote"))
    if not (clone is not None and head is not None and base is not None and git.merge_base(clone, base, head) == start) and start not in recorded("Merge-Base"):
        raise common.Malformed(f"{start} is no merge base the review has or had")
    return commit


def place_view(place: Place, anchor: dict, version: str, between: Span) -> dict:
    """Where the lines of an anchor sit in the review as the page read it, its version, head and merge base, as a
    thread with that anchor would sit there, so that the page can draw a comment still being written beside them:
    rule 62. It writes nothing. An anchor on an object that is no commit, or on lines that its commit's text does not
    have, is malformed, as for a new thread, and so is one on the description whose blob is no text the description
    had, rule 353; one on a commit that is gone from its repository, rule 111, sits nowhere, and so does one on a file
    of a clone that is missing, rule 120."""
    current = load(place)
    commit = check_had(place, current, version, between)
    if "blob" in anchor:
        anchored_lines(place, commit, anchor)
    else:
        found = git.object_type(place.clone, anchor["commit"]) if place.clone is not None else None
        if found not in (None, "commit"):
            raise common.Malformed(f"{anchor['commit']} names a {found}, not a commit")
        if found == "commit":
            anchored_lines(place, commit, anchor)
    return Positions(place, commit, between).where(anchor) | {"version": version, "head": between.head, "mergeBase": between.start}


def parse_hunks(patch: str) -> list[dict]:
    """The hunks of a one file patch, each line numbered on the sides it belongs to.

    A hunk takes exactly the lines its header counts, so an empty line inside it is context whose leading space
    git left out, and the patch's final newline is no line.
    """
    hunks: list[dict] = []
    old_no = new_no = old_left = new_left = 0
    for line in patch.split("\n"):
        if line.startswith("@@ "):
            ranges, _, header = line[3:].partition(" @@")
            old, new = ranges.split(" ")
            old_start, _, old_count = old[1:].partition(",")
            new_start, _, new_count = new[1:].partition(",")
            old_no, new_no = int(old_start), int(new_start)
            old_left, new_left = int(old_count or 1), int(new_count or 1)
            hunks.append(
                {
                    "oldStart": old_no,
                    "oldLines": old_left,
                    "newStart": new_no,
                    "newLines": new_left,
                    "header": header.strip(),
                    "lines": [],
                }
            )
        elif (old_left or new_left) and line[:1] in ("", " ", "+", "-"):
            kind = line[:1] or " "
            entry: dict = {"type": kind, "text": line[1:]}
            if kind != "+":
                entry["oldNo"] = old_no
                old_no += 1
                old_left -= 1
            if kind != "-":
                entry["newNo"] = new_no
                new_no += 1
                new_left -= 1
            hunks[-1]["lines"].append(entry)
    return hunks


def file_view(place: Place, path: str, at: Span | None = None) -> dict:
    """One file of the review between the merge base and head of at, or of the review now: a file it changes, or a
    file of the head it does not change, which reads the same on both sides and has no hunks, rule 88. Refused while
    the clone is missing, rule 120."""
    path = path_of(path)
    current = load(place)
    clone = code_of(place, current.review)
    between = at or span(clone, current.review)
    if between.start is None or between.head is None:
        raise common.NotFound(f"{place.shown} has no changes to show: its branch is gone, or its base is gone or shares no history with it")
    entry = next((f for f in changed_files(clone, between, path) if f["path"] == path), None)
    if entry is None:
        (data,) = git.read_blobs(clone, [f"{between.head}:{path}"])
        if data is None:
            raise common.NotFound(f"no such file at the head: {path}")
        text = None if is_binary(data) else data.decode(errors="replace")
        return unchanged_entry(path, data) | {"oldText": text, "newText": text, "hunks": []}
    if entry["binary"]:
        return entry | {"oldText": None, "newText": None, "hunks": []}
    old, new = git.read_blobs(clone, [f"{between.start}:{path}", f"{between.head}:{path}"])
    return entry | {
        "oldText": None if old is None else old.decode(errors="replace"),
        "newText": None if new is None else new.decode(errors="replace"),
        "hunks": parse_hunks(git.patch(clone, between.start, between.head, path, headings=True)),
    }


def blob_view(place: Place, path: str) -> dict:
    """Any file of the review's branch head, read whole; refused while the clone is missing, rule 120."""
    path = path_of(path)
    current = load(place)
    clone = code_of(place, current.review)
    head = span(clone, current.review).head
    data = git.read_blobs(clone, [f"{head}:{path}"])[0] if head else None
    if data is None:
        raise common.NotFound(f"no such file at the head: {path}")
    return {"path": path, "head": head, "language": language_of(path), "text": None if is_binary(data) else data.decode(errors="replace")}


# The kind of an entry of a tree by its mode; every other mode git writes is a file's.
TREE_KINDS = {"040000": "folder", "120000": "link", "160000": "submodule"}


def tree_view(place: Place, folder: str | None, head: str | None) -> dict:
    """Rules 129 to 131: one level of the tree of the head named, or of the review's head now, which for a finished
    review is the one it recorded, at the folder named, or at the top: its folders first, then its files, links and
    submodules, each group by the code points of the names. The head named is read as it is, without asking whether
    the review had it, and the clone alone is read, from one tree object; nothing is written. Refused while no clone of
    this machine has the branch or the recorded head, rule 360, and where the head holds no folder there."""
    path = None if folder is None else path_of(folder)
    current = load(place)
    clone = code_of(place, current.review)
    if head is None:
        head = span(clone, current.review).head
        if head is None:
            raise common.NotFound(f"{place.shown} has no branch head to show the files of: its branch is gone")
    (found,) = git.tree_modes(clone, [f"{head}:{path or ''}"])
    if found is None:
        raise common.NotFound(f"no such folder at the head: {path or ''}")
    kinds = {name: TREE_KINDS.get(mode, "file") for name, (mode, _) in found.items()}
    names = sorted(name for name, kind in kinds.items() if kind == "folder") + sorted(name for name, kind in kinds.items() if kind != "folder")
    return {"head": head, "path": path or "", "entries": [{"name": name, "path": name if path is None else f"{path}/{name}", "kind": kinds[name]} for name in names]}
