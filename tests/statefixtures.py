"""State repositories for the tests of products, projects and issues: made and changed by plumbing as another program
would, cloned and pushed to, and read back; and the files of products, projects and issues as CoDuck writes them."""

from __future__ import annotations

import fcntl
import hashlib
import importlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Protocol

import gitfixtures as g
from statecases import EmptyFolder, F, Link, Submodule

MAIN = "refs/heads/main"
FOLDER = "state.git"
# Where in the test's folder the remote of a seeded state repository is.
SEEDED_REMOTE = Path("remotes") / "seeded-state.git"
KINDS = ("products", "projects", "issues")
HAND = "Hand Writer"
# Times of commits made by hand, in seconds since the epoch: a day apart, in 2026.
T0 = 1_780_000_000
T1 = T0 + 86_400
T2 = T1 + 86_400
# How many issues of a store of the size of a real one hold each state, all seven among them.
LARGE_STATES = {"inbox": 52, "proposed": 19, "todo": 177, "in progress": 150, "paused": 6, "complete": 34, "cancelled": 8}
BATCH = "-" * 2 + "batch"

type File = str | bytes | Link | Submodule | EmptyFolder

PRODUCTS = {"products/1-coduck.md": "# CoDuck\n", "products/2-coducks-page.md": "# CoDuck's page\n"}


class Isolated(Protocol):
    @property
    def state(self) -> Path: ...


def state_path(isolated: Isolated) -> Path:
    """Where CoDuck keeps the state repository, in the test's own state folder."""
    return isolated.state / "coduck" / FOLDER


def coduck_module(name: str) -> ModuleType:
    """A module of CoDuck, imported when the test that needs it runs."""
    return importlib.import_module(f"coduck.{name}")


def iso(when: int) -> str:
    """The time as CoDuck shows it, given in seconds since the epoch."""
    return datetime.fromtimestamp(when, UTC).isoformat(timespec="seconds")


def stamp(when: int, by: str = HAND, role: str | None = None) -> dict:
    """When a file was made or changed, by whom and on which side, none for a commit by hand, as the server answers
    it."""
    return {"at": iso(when), "by": by, "role": role}


def as_bytes(file: str | bytes) -> bytes:
    return file.encode(errors="surrogateescape") if isinstance(file, str) else file


def blob_id(data: bytes) -> str:
    """The id git gives a blob of these bytes."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def git_bytes(cwd: Path, *args: str, input: bytes | None = None) -> bytes:
    proc = subprocess.run(["git", *args], cwd=cwd, input=input, stdin=None if input is not None else subprocess.DEVNULL, capture_output=True, check=False)
    if proc.returncode != 0:
        raise g.GitError(f"git {' '.join(args)} in {cwd} exited with {proc.returncode}: {proc.stderr.decode(errors='replace').strip()}")
    return proc.stdout


def write_blobs(git_dir: Path, blobs: Sequence[bytes]) -> list[str]:
    """Writes the blobs into the repository, in one git call, and answers their ids."""
    if not blobs:
        return []
    with tempfile.TemporaryDirectory() as folder:
        paths = []
        for n, blob in enumerate(blobs):
            path = Path(folder) / str(n)
            path.write_bytes(blob)
            paths.append(str(path))
        return g.git(git_dir, "hash-object", "-w", *paths).split()


def entries_at(git_dir: Path, rev: str = MAIN) -> dict[str, tuple[str, str, str]]:
    """Every entry of the commit's tree but its folders, by path: its mode, its type and its id; none where there is no
    repository."""
    found = {}
    if not git_dir.is_dir():
        return found
    for entry in git_bytes(git_dir, "ls-tree", "-r", "-z", rev).decode(errors="surrogateescape").split("\0"):
        if entry:
            meta, _, path = entry.partition("\t")
            mode, kind, sha = meta.split()
            found[path] = (mode, kind, sha)
    return found


def tree_of(git_dir: Path, entries: Mapping[str, tuple[str, str, str]]) -> str:
    """A tree of the entries, with a tree for each folder their paths need, every entry with its own mode."""
    lines = []
    folders: dict[str, dict[str, tuple[str, str, str]]] = {}
    for path, (mode, kind, sha) in entries.items():
        top, _, rest = path.partition("/")
        if rest:
            folders.setdefault(top, {})[rest] = (mode, kind, sha)
        else:
            lines.append(f"{mode} {kind} {sha}\t{top}")
    lines += [f"040000 tree {tree_of(git_dir, inside)}\t{name}" for name, inside in folders.items()]
    return git_bytes(git_dir, "mktree", input="".join(f"{line}\n" for line in lines).encode(errors="surrogateescape")).decode().strip()


def with_files(git_dir: Path, entries: Mapping[str, tuple[str, str, str]], files: Mapping[str, File | None]) -> dict[str, tuple[str, str, str]]:
    """The entries with the files given in their place: a text or bytes as a plain file, a link, a submodule, an empty
    folder, or None for no file at that path."""
    found = dict(entries)
    plain = [(path, as_bytes(file)) for path, file in files.items() if isinstance(file, (str, bytes))]
    links = [(path, file.target.encode()) for path, file in files.items() if isinstance(file, Link)]
    for (path, _), sha in zip(plain, write_blobs(git_dir, [blob for _, blob in plain]), strict=True):
        found[path] = ("100644", "blob", sha)
    for (path, _), sha in zip(links, write_blobs(git_dir, [blob for _, blob in links]), strict=True):
        found[path] = ("120000", "blob", sha)
    empty = g.git(git_dir, "mktree", input="").strip() if any(isinstance(file, EmptyFolder) for file in files.values()) else None
    for path, file in files.items():
        if isinstance(file, Submodule):
            found[path] = ("160000", "commit", file.commit)
        elif isinstance(file, EmptyFolder) and empty is not None:
            found[path] = ("040000", "tree", empty)
        elif file is None:
            found.pop(path, None)
    return found


def make_commit(git_dir: Path, tree: str, parents: list[str], message: str, author: str, when: int | None) -> str:
    identity = {"GIT_AUTHOR_NAME": author, "GIT_AUTHOR_EMAIL": "", "GIT_COMMITTER_NAME": author, "GIT_COMMITTER_EMAIL": ""}
    args = ["commit-tree", tree, *(arg for parent in parents for arg in ("-p", parent))]
    return g.git(git_dir, *args, input=message, env=identity | ({} if when is None else g.dated(when))).strip()


# The files of the log of actions beside the state repository, whose header names the repository it belongs to, rule
# 384.
LOG_FILES = ("actions.log", "actions.log.new")


def started_over(path: Path) -> None:
    """Takes the state repository at path away with its log of actions, as a person who starts over does, so that no
    log is left that names a repository no longer there; under the one write lock, rule 382, so that a step of a
    server of the test, as the record of a push its remote took, ends before or starts after, and never writes the
    log of the repository taken away beside the one made next."""
    with open(path.parent / "write.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        # A fetch of a server of the test, which takes no lock, may write a ref there in the same moment, which leaves a
        # folder that is not empty.
        for _ in range(50):
            shutil.rmtree(path, ignore_errors=True)
            if not path.exists():
                break
            time.sleep(0.02)
        assert not path.exists(), f"{path} could not be taken away"
        for name in LOG_FILES:
            (path.parent / name).unlink(missing_ok=True)


def seeded_remote(isolated: Isolated) -> Path:
    """The bare repository in the test's folder that a seeded state repository has as its remote."""
    return isolated.state.parent / SEEDED_REMOTE


def seed(
    isolated: Isolated,
    files: Mapping[str, File],
    format: str | None = "1\n",
    author: str = HAND,
    when: int | None = T0,
    message: str = "Bring in the files\n",
    remote: bool = True,
) -> str:
    """Makes the state repository as another program would: bare, with HEAD on main, and main one commit, made by
    plumbing, that holds the files and the file format given, none for None; with remote, its remote is a bare
    repository in the test's folder, made anew, so that no page shows the notice of a state repository without one
    and no push of a server that pushed an earlier main there is refused. Answers the commit. It takes the place of one that holds nothing but what the product fixture made, so that a test that seeds
    its own state gives the products of its reviews itself."""
    path = state_path(isolated)
    if made_for_reviews(path):
        started_over(path)
    g.init_bare(path)
    g.point_head(path, "main")
    every = dict(files) | ({} if format is None else {"format": format})
    commit = make_commit(path, tree_of(path, with_files(path, {}, every)), [], message, author, when)
    g.git(path, "update-ref", MAIN, commit, "")
    if remote:
        fresh = seeded_remote(isolated)
        # A server may have pushed the main this seed replaces, and the remote would refuse the new one as no fast
        # forward, as no real state repository, whose main only grows, ever meets.
        if fresh.exists():
            shutil.rmtree(fresh)
        g.git(path, "config", "remote.origin.url", str(g.init_bare(fresh)))
    g.move_signal(path)
    return commit


def hand_commit(path: Path, files: Mapping[str, File | None], message: str = "Change the files by hand\n", author: str = HAND, when: int | None = T1) -> str:
    """Adds a commit to main of the repository at path as another program would: the files given take the place of
    theirs, None taking a file away, and every other entry stays. Answers the commit."""
    old = g.commit_of(path, MAIN)
    commit = make_commit(path, tree_of(path, with_files(path, entries_at(path, old), files)), [old], message, author, when)
    g.update_ref(path, MAIN, commit, old)
    return commit


def clone(path: Path, dest: Path) -> Path:
    """A clone of the state repository with a worktree on main, as a person browses and edits it."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    g.git(dest.parent, "clone", "-q", str(path), str(dest))
    return dest


def push(clone: Path, force: bool = False, refspec: str = "main") -> subprocess.CompletedProcess[str]:
    """Pushes the clone's main, or the refspec given, to the state repository it was cloned from, forced with force;
    answers how git ended, refused or not."""
    proc = g.git_run(clone, "push", "-q", *(["-f"] if force else []), "origin", refspec)
    if proc.returncode == 0:
        g.move_signal(Path(g.git(clone, "config", "remote.origin.url").strip()))
    return proc


def main(path: Path) -> str | None:
    """The commit main of the repository at path points at, None when there is no such repository or branch."""
    return g.rev_parse(path, MAIN) if path.is_dir() else None


def settings(path: Path, keys: Sequence[str]) -> dict[str, str]:
    """The values the repository's own configuration gives the keys, by key, leaving out a key it does not set."""
    found = {}
    for key in keys:
        proc = g.git_run(path, "config", key) if path.is_dir() else None
        if proc is not None and proc.returncode == 0:
            found[key] = proc.stdout.strip()
    return found


def head_ref(path: Path) -> str | None:
    """The ref HEAD of the repository names, None where there is no repository."""
    proc = g.git_run(path, "symbolic-ref", "HEAD") if path.is_dir() else None
    return proc.stdout.strip() if proc is not None and proc.returncode == 0 else None


def head(path: Path) -> str:
    """The commit main of the repository at path points at, which must exist."""
    return g.commit_of(path, MAIN)


def files_at(path: Path, rev: str = MAIN) -> dict[str, str]:
    """The text of every file of the commit, by path, a link as its target; a submodule has none, and neither has a
    repository that is not there."""
    entries = {name: sha for name, (_, kind, sha) in entries_at(path, rev).items() if kind == "blob"}
    if not entries:
        return {}
    out = git_bytes(path, "cat-file", BATCH, input="".join(f"{sha}\n" for sha in entries.values()).encode())
    found = {}
    at = 0
    for name in entries:
        end = out.index(b"\n", at)
        size = int(out[at:end].split()[2])
        found[name] = out[end + 1 : end + 1 + size].decode(errors="surrogateescape")
        at = end + 1 + size + 1
    return found


def file_at(path: Path, name: str, rev: str = MAIN) -> str:
    """The text of one file of the commit, which must have one at that path."""
    return files_at(path, rev)[name]


def log(path: Path, rev: str = MAIN) -> list[g.Commit]:
    """Every commit that main, or the revision given, reaches, newest first; none where there is no repository."""
    return [g.commit_info(path, sha) for sha in g.git(path, "rev-list", rev).split()] if main(path) else []


def subjects(path: Path, rev: str = MAIN) -> list[str]:
    """The first line of the message of every commit main reaches, newest first."""
    return [commit.message.split("\n", 1)[0] for commit in log(path, rev)]


def changes(path: Path, commit: str) -> dict[str, str]:
    """What the commit did to each path against its first parent: A for added, M for changed, D for gone."""
    after = entries_at(path, commit)
    parents = g.commit_info(path, commit).parents
    before = entries_at(path, parents[0]) if parents else {}
    found = {name: "A" for name in after.keys() - before.keys()} | {name: "D" for name in before.keys() - after.keys()}
    return found | {name: "M" for name in after.keys() & before.keys() if after[name] != before[name]}


def outcome(result) -> tuple[int, str, str]:
    """A command's exit status, its standard output and its standard error."""
    return result.status, result.out, result.err


def aligned(rows: Sequence[tuple[str, ...]]) -> str:
    """Rows as the command lists them, as `coduck review list` does: every column but the last padded to its widest
    cell, two spaces between, a line each."""
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]) - 1)] if rows else []
    return "".join("  ".join([*(cell.ljust(width) for cell, width in zip(row, widths, strict=False)), row[-1]]) + "\n" for row in rows)


def block(out: str, title: str) -> list[str]:
    """The lines of what show printed below the line that names a block, while they are indented."""
    lines = out.split("\n")
    start = lines.index(title) + 1
    end = next((n for n in range(start, len(lines)) if not lines[n].startswith("  ")), len(lines))
    return lines[start:end]


def fields_text(fields: Sequence[tuple[str, str | Sequence[str] | None]]) -> str:
    """The lines of a header's fields as CoDuck writes them: a value on the key's line, a list one item per line, and
    nothing for None or an empty list."""
    lines = []
    for key, value in fields:
        if isinstance(value, str):
            lines.append(f"{key}: {value}")
        elif value:
            lines += [f"{key}:", *(f"  - {item}" for item in value)]
    return "".join(f"{line}\n" for line in lines)


def thing(fields: Sequence[tuple[str, str | Sequence[str] | None]], title: str | None, text: str | None) -> str:
    """A file as CoDuck writes a new one: the header when it has a field, the title as a heading, and the text after an
    empty line."""
    lines = fields_text(fields)
    head = f"{F}\n{lines}{F}\n" if lines else ""
    heading = "" if title is None else f"# {title}\n"
    return head + heading + ("" if not text else (f"\n{text}\n" if title is not None else f"{text}\n"))


def keyed(fields: Mapping[str, str | Sequence[str] | None]) -> list[tuple[str, str | Sequence[str] | None]]:
    return [(key.replace("_", "-"), value) for key, value in fields.items()]


def issue(title: str | None = "An issue", *, product: str | None = "1-coduck", state: str | None = "inbox", text: str | None = None, **fields: str | Sequence[str] | None) -> str:
    """An issue's file: its product and state, then the fields given in their order, a key's underscores read as
    hyphens (blocked_by for blocked-by), then its title and text."""
    return thing([("product", product), ("state", state), *keyed(fields)], title, text)


def project(title: str | None = "A project", *, product: str | None = "1-coduck", state: str | None = "open", text: str | None = None, **fields: str | Sequence[str] | None) -> str:
    """A project's file: its product and state, then the fields given, then its title and brief."""
    return thing([("product", product), ("state", state), *keyed(fields)], title, text)


def product(title: str | None = "A product", *, text: str | None = None, **fields: str | Sequence[str] | None) -> str:
    """A product's file: a header only when a field is given, then its title and text."""
    return thing(keyed(fields), title, text)


# The product whose origin is the remote origin of every repo the tests make, which a review opened in one of them
# finds; the product fixture makes it in the state repository of every test that has a repo, by a commit of this
# message.
REVIEWED_PRODUCT = "1-coduck"
REVIEWED = {f"products/{REVIEWED_PRODUCT}.md": product("CoDuck", origin=g.ORIGIN)}
MADE_FOR_REVIEWS = "Make the product of the repos of the tests\n"


def made_for_reviews(path: Path) -> bool:
    """Whether the state repository at path holds nothing but what the product fixture made: main alone, one commit
    of its message, beside what a push of it to the remote left, its copy and its incoming ref, rules 383 and 386."""
    if not path.is_dir():
        return False
    found = {ref: sha for ref, sha in g.refs(path).items() if not ref.startswith(("refs/fetched/", "refs/incoming/"))}
    if list(found) != [MAIN]:
        return False
    commit = g.commit_info(path, found[MAIN])
    return (commit.parents, commit.message) == ([], MADE_FOR_REVIEWS)


def reviews(path: Path) -> dict[str, str]:
    """Every review the state repository at path keeps, by name, with the commit its ref points at."""
    return g.stored(path)


def set_change(kind: str, name: str, field: str, value: str | None, over: str | None = None) -> dict:
    """One change of a change of many things, as POST /api/changes takes it: a value or the text of a thing set, made
    over the value given when there is one. kind is issue, project or product."""
    return {"kind": kind, "name": name, "set": field, "value": value} | ({} if over is None else {"over": over})


def add_change(kind: str, name: str, field: str, items: Sequence[str], before: str | None = None) -> dict:
    """One change of a change of many things: items added to a list of a thing, at its end or before an item."""
    return {"kind": kind, "name": name, "field": field, "add": list(items)} | ({} if before is None else {"before": before})


def remove_change(kind: str, name: str, field: str, items: Sequence[str]) -> dict:
    """One change of a change of many things: items taken out of a list of a thing."""
    return {"kind": kind, "name": name, "field": field, "remove": list(items)}


def move_change(kind: str, name: str, field: str, item: str, before: str | None = None) -> dict:
    """One change of a change of many things: an item of an ordered list moved to its end or before another item."""
    return {"kind": kind, "name": name, "field": field, "move": item} | ({} if before is None else {"before": before})


def snapshot(files: Mapping[str, File], format: str | None = "1\n", commit: str | None = "c" * 40):
    """The state repository's main as `state.read` gives it, built without git: every entry of the tree but its
    folders, by its whole path (ls-tree, recursive), the bytes of each plain file at the top or directly in one of
    the three folders, and every folder at every depth, an empty one among them."""
    state = coduck_module("state")
    every = dict(files) | ({} if format is None else {"format": format})
    entries = {}
    plain = {}
    folders: set[str] = set()
    for path, file in every.items():
        if isinstance(file, EmptyFolder):
            folders.add(path)
        elif isinstance(file, Link):
            entries[path] = state.Entry("120000", "blob", blob_id(file.target.encode()))
        elif isinstance(file, Submodule):
            entries[path] = state.Entry("160000", "commit", file.commit)
        else:
            data = as_bytes(file)
            entries[path] = state.Entry("100644", "blob", blob_id(data))
            parts = path.split("/")
            if len(parts) == 1 or (len(parts) == 2 and parts[0] in KINDS):
                plain[path] = data
    folders |= {"/".join(path.split("/")[:n]) for path in [*entries, *folders] for n in range(1, path.count("/") + 1)}
    return state.Snapshot(commit, entries, plain, frozenset(folders))


def catalog(files: Mapping[str, File], format: str | None = "1\n"):
    """What `issues.catalog` reads from a main that holds the files, without the history of any file."""
    return coduck_module("issues").catalog(snapshot(files, format), stamps=False)


def problem_line(problem) -> str:
    """A problem as `coduck state problems` prints it."""
    return f"{problem.path}: {problem.words}" if problem.line is None else f"{problem.path}:{problem.line}: {problem.words}"


def large_store() -> dict[str, str]:
    """A store of the size of a real one, the same each time: 2 products, 17 projects and 446 issues in the counts of
    LARGE_STATES, with labels, children, blockers and pull requests, and nothing that does not fit."""
    states = [state for state, count in LARGE_STATES.items() for _ in range(count)]
    names = {n: f"{n}-generated-issue-{n}" for n in range(1, len(states) + 1)}
    files = {
        "products/1-coduck.md": product("CoDuck", origin="https://example.test/coduck", labels=["bug", "idea", "page"], text="Code reviews kept in git."),
        "products/2-coducks-page.md": product("CoDuck's page"),
    }
    for n, state in enumerate(states, start=1):
        files[f"issues/{names[n]}.md"] = issue(
            f"Generated issue {n}",
            product="1-coduck" if n % 3 else "2-coducks-page",
            state=state,
            text=f"The text of generated issue {n}.",
            labels=[["bug"], ["idea"], ["page", "bug"], []][n % 4],
            children=[names[n + 1], names[n + 2]] if n % 10 == 1 and n + 2 in names else None,
            blocked_by=[names[n - 1]] if n % 7 == 0 else None,
            pull_requests=[f"example/coduck#{n}"] if n % 11 == 0 else None,
        )
    for k in range(1, 18):
        board = [names[n] for n in names if n % 17 == k - 1][:20]
        files[f"projects/{k}-generated-project-{k}.md"] = project(f"Generated project {k}", product="1-coduck" if k % 2 else "2-coducks-page", state="open" if k <= 12 else "closed", issues=board, text=f"The brief of generated project {k}.")
    return files


def open_to_others(path: Path) -> list[str]:
    """Every file and folder at or below path that its group or anyone else may read, write or enter."""
    found = [path, *path.rglob("*")]
    return [str(item) for item in found if item.lstat().st_mode & 0o077]


def pins_file(isolated: Isolated) -> Path:
    """The pins file that a version before 1.5.0 kept beside the state repository, which the migration of rule 417
    brings into the pins ref."""
    return isolated.state / "coduck" / "pins.json"


def pins_of(projects: Sequence[str], views: Sequence[tuple[str, str, str]] | None = None, stars: tuple[Sequence[str], Sequence[str]] | None = None) -> dict:
    """A pins file as it reads: format 1 with the projects alone, format 2 with the views, each (name, page, query),
    or format 3 with the stars too, the issues starred and the reviews starred, and the views, maybe none."""
    if views is None and stars is None:
        return {"format": 1, "projects": list(projects)}
    listed = [{"name": name, "page": page, "query": query} for name, page, query in views or ()]
    if stars is None:
        return {"format": 2, "projects": list(projects), "views": listed}
    return {"format": 3, "projects": list(projects), "views": listed, "stars": {"issues": list(stars[0]), "reviews": list(stars[1])}}


def broken_views(*views: object, projects: Sequence[str] = ()) -> str:
    return json.dumps({"format": 2, "projects": list(projects), "views": list(views)})


def view(name: object = "A", query: object = "", page: object = "issues") -> dict:
    return {"name": name, "page": page, "query": query}


# name, the text of a pins file this version cannot read, whether the schema of format 2 refuses it too, None for a
# text that is no JSON: the reader refuses all, and two views of one name or of one page and query are what no plain
# schema can tell.
BROKEN_PINS = [
    ("views in format 1", json.dumps({"format": 1, "projects": [], "views": []}), True),
    ("format 2 without views", json.dumps({"format": 2, "projects": []}), True),
    ("format 2 without projects", json.dumps({"format": 2, "views": [view()]}), True),
    ("format 3", json.dumps({"format": 3, "projects": [], "views": []}), True),
    ("a format of true", json.dumps({"format": True, "projects": [], "views": []}), True),
    ("views that are no list", json.dumps({"format": 2, "projects": [], "views": view()}), True),
    ("a view that is no object", broken_views("A"), True),
    ("a view without its query", broken_views({"name": "A", "page": "issues"}), True),
    ("a view without its page", broken_views({"name": "A", "query": ""}), True),
    ("a view of another page", broken_views(view(page="inbox")), True),
    ("a view with a field more", broken_views(view() | {"pinned": "2026-12-03"}), True),
    ("an empty name", broken_views(view(name="")), True),
    ("a name of 81 characters", broken_views(view(name="a" * 81)), True),
    ("a name of two lines", broken_views(view(name="Closed\npage")), True),
    ("a name that is no text", broken_views(view(name=7)), True),
    ("a query of 2001 characters", broken_views(view(query="a" * 2001)), True),
    ("a query with #", broken_views(view(query="label=page#top")), True),
    ("a query of two lines", broken_views(view(query="label=page\nstate=closed")), True),
    ("a project named twice", broken_views(view(), projects=("1-the-feed", "1-the-feed")), True),
    ("two views of one name on two pages", broken_views(view(query="label=page"), view(query="label=page", page="reviews")), False),
    ("two views of one page and one query", broken_views(view(name="A", query="label=page"), view(name="B", query="label=page")), False),
    ("no JSON", '{"format": 2, "projects": [], "views": [', None),
]

def broken_stars(stars: object, **fields: object) -> str:
    return json.dumps({"format": 3, "projects": [], "views": [], "stars": stars} | fields)


# name, the text of a pins file of format 3 this version cannot read, whether the schema of format 3 refuses it too,
# None for a text that is no JSON.
BROKEN_STARS = [
    ("format 3 without stars", json.dumps({"format": 3, "projects": [], "views": []}), True),
    ("format 3 without views", json.dumps({"format": 3, "projects": [], "stars": {"issues": [], "reviews": []}}), True),
    ("format 3 without projects", json.dumps({"format": 3, "views": [], "stars": {"issues": [], "reviews": []}}), True),
    ("stars in format 2", json.dumps({"format": 2, "projects": [], "views": [], "stars": {"issues": [], "reviews": []}}), True),
    ("format 4", json.dumps({"format": 4, "projects": [], "views": [], "stars": {"issues": [], "reviews": []}}), True),
    ("stars that are no object", broken_stars([]), True),
    ("stars without reviews", broken_stars({"issues": []}), True),
    ("stars of a kind more", broken_stars({"issues": [], "reviews": [], "projects": []}), True),
    ("starred issues that are no list", broken_stars({"issues": "1-a", "reviews": []}), True),
    ("a starred name that is no text", broken_stars({"issues": [7], "reviews": []}), True),
    ("an empty starred name", broken_stars({"issues": [], "reviews": [""]}), True),
    ("an issue starred twice", broken_stars({"issues": ["1-a", "1-a"], "reviews": []}), True),
    ("a review starred twice", broken_stars({"issues": [], "reviews": ["1-x", "1-x"]}), True),
    ("a view that format 2 refuses", broken_stars({"issues": [], "reviews": []}, views=[view(page="inbox")]), True),
    ("no JSON", '{"format": 3, "projects": [], "views": [], "stars": {', None),
]

COMMENTS = "refs/coduck/comments/"


def comments_ref(folder: str, name: str) -> str:
    """The ref of the comments on the issue or the project of the name, folder issues or projects."""
    return f"{COMMENTS}{folder}/{name}"


def comment_tip(path: Path, folder: str, name: str) -> str | None:
    """The commit the comments ref of a thing points at, None while it has none."""
    return g.rev_parse(path, comments_ref(folder, name)) if path.is_dir() else None


def comment_files(path: Path, folder: str, name: str, rev: str | None = None) -> dict[str, str]:
    """The text of every file of the comments ref of a thing, or of rev, one of its commits, by path; none while the
    ref is not there."""
    commit = rev or comment_tip(path, folder, name)
    if commit is None:
        return {}
    files = g.tree_files(path, commit)
    return dict(zip(files, g.blobs(path, list(files.values())), strict=True))


def comment_threads(path: Path, folder: str, name: str, rev: str | None = None) -> dict[str, list[dict]]:
    """The events of each thread of the comments on a thing, or of rev, one commit of their ref, by thread id."""
    return {
        file.removeprefix("threads/").removesuffix(".jsonl"): [json.loads(line) for line in text.split("\n") if line.strip()]
        for file, text in comment_files(path, folder, name, rev).items()
        if file.startswith("threads/")
    }


def untimed(events: Sequence[dict]) -> list[dict]:
    """The events without what each was given as it was written: its time, and for a message its id, rule 601."""
    return [{key: value for key, value in event.items() if key != "at" and not (key == "id" and event["type"] == "message")} for event in events]


def as_viewed(events: Sequence[dict]) -> list[dict]:
    """The events of a thread that holds no edit as the view of the comments gives them, rules 602 and 607: each
    message with its number, its place among the thread's messages from 1, the address of its comment, None while it
    holds none, and no earlier bodies; a message written before format 3, which has no id, under the id of its
    place, #1 for the first."""
    said = [event for event in events if event["type"] == "message"]
    return [event | {"id": event.get("id") or f"#{said.index(event) + 1}", "number": said.index(event) + 1, "comment": event.get("comment"), "versions": []} if event["type"] == "message" else dict(event) for event in events]


# One action on the comments of a thing by a writer, as the code that brings in what a twin holds makes it, rule 612:
# with every module of the command loaded, in one operation of git, printing what comments.act answers, or the kind
# and the words of its refusal.
COMMENTS_ACT = """import json, sys
from coduck import cli, comments, common, git
name, role, through, kind, thing, action = json.loads(sys.argv[1])
try:
    with common.chosen(None), git.remembering(), git.operation():
        print(json.dumps(comments.act(common.Writer(name, role, through), kind, thing, comments.action_of(action))))
except common.Refused as refused:
    sys.exit(f"{type(refused).__name__}: {refused}")
"""


def comments_act(cwd: Path, kind: str, name: str, action: Mapping[str, object], by: str, role: str = "agent", through: str | None = None, env: Mapping[str, str | None] | None = None) -> subprocess.CompletedProcess[str]:
    """Makes one action on the comments of the thing, as comments.action_of takes it, by the writer of the name and
    the side given, through a session where one is given, in a process of its own from cwd, with the environment
    given over the test's; the actions receive and edit have no command and no route, so a test makes them so."""
    overrides = dict(env or {})
    environment = {key: value for key, value in os.environ.items() if key not in overrides} | {key: value for key, value in overrides.items() if value is not None}
    given = json.dumps([by, role, through, kind, name, dict(action)])
    return subprocess.run([sys.executable, "-c", COMMENTS_ACT, given], cwd=cwd, env=environment, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False)


def thread_with(threads: Mapping[str, Sequence[dict]], body: str) -> str:
    """The id of the one thread that holds a message with the body."""
    found = [tid for tid, events in threads.items() if any(event["type"] == "message" and event["body"] == body for event in events)]
    assert len(found) == 1, f"{body!r} is in threads {found}, not in exactly one"
    return found[0]
