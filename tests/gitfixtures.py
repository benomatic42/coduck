"""Temporary git repos for the CoDuck oracle tests, and readers of their refs and trees.

The one test file where git's long options may appear, and only in the argument lists passed to git.
"""

from __future__ import annotations

import fcntl
import importlib
import json
import os
import re
import secrets
import subprocess
import tempfile
import time
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import system

BRANCH = "feature"

TITLE = "Edit the guide, the calculator and the notes"

DESCRIPTION = f"""# {TITLE}

The guide gains a section on troubleshooting, and the
calculator a mean.

The notes gain a fourth item.
"""

DOC = """# Field guide

This guide shows how the tool works. It is short, and its
paragraphs wrap over two lines on purpose.

## Setup

Install the tool and run it once. The first run creates
the state directory and prints where it lives.

- one item
- another item

## Use

Run the command in a worktree. Read what it prints.
The last paragraph ends the guide.
"""

DOC_ON_BRANCH = (
    DOC.replace("in a worktree.", "in its own worktree.")
    + """
## Troubleshooting

When the command fails, it says why on its error output
and exits with a status other than zero.
"""
)

CALC = """def add(a, b):
    return a + b


def scale(values, factor):
    result = []
    for value in values:
        result.append(value * factor)
    return result
"""

CALC_ON_BRANCH = (
    CALC
    + """

def mean(values):
    return sum(values) / len(values)
"""
)

NOTES = "alpha\nbeta\ngamma\n"

NOTES_ON_BRANCH = NOTES + "delta\n"

MAIN_FILES = {"doc.md": DOC, "calc.py": CALC, "notes.txt": NOTES}

BRANCH_FILES = {"doc.md": DOC_ON_BRANCH, "calc.py": CALC_ON_BRANCH, "notes.txt": NOTES_ON_BRANCH}


class GitError(RuntimeError):
    pass


def git_run(cwd: Path, *args: str, input: str | None = None, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        input=input,
        env=None if env is None else {**os.environ, **env},
        stdin=None if input is not None else subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )


def git(cwd: Path, *args: str, input: str | None = None, env: dict[str, str] | None = None) -> str:
    proc = git_run(cwd, *args, input=input, env=env)
    if proc.returncode != 0:
        raise GitError(f"git {' '.join(args)} in {cwd} exited with {proc.returncode}: {proc.stderr.strip()}")
    return proc.stdout


# Whether the helpers that move a ref of the test's state repository move its signal of a change too, the last value
# holding, which by_hand sets for its block.
SIGNALLING = [True]


def move_signal(cwd: Path) -> None:
    """Moves the signal of a change, the file changed beside the state repository, as the CoDuck process that a helper
    stands for does once it moved a ref there, rule 422; nothing where cwd is another repository, where the test has
    no state folder of its own, or within by_hand."""
    folder = os.environ.get("XDG_STATE_HOME")
    if not SIGNALLING[-1] or not folder:
        return
    store = Path(folder) / "coduck" / "state.git"
    if store.is_dir() and Path(cwd).resolve() == store.resolve():
        (store.parent / "changed").write_text(f"{secrets.token_hex(8)}\n")


@contextmanager
def by_hand() -> Generator[None]:
    """Within it, the helpers move the refs of the state repository as a hand does, which moves no signal, rule 422:
    for a test of the fallbacks that find such a move, rule 423."""
    SIGNALLING.append(False)
    try:
        yield
    finally:
        SIGNALLING.pop()


def update_ref(cwd: Path, *args: str) -> None:
    """Runs git update-ref with the arguments in cwd, then moves the signal where cwd is the state repository."""
    git(cwd, "update-ref", *args)
    move_signal(cwd)


def line_number(text: str, needle: str) -> int:
    hits = [i for i, line in enumerate(text.splitlines(), start=1) if needle in line]
    if len(hits) != 1:
        raise ValueError(f"{needle!r} is on lines {hits}, not on exactly one")
    return hits[0]


@dataclass(frozen=True)
class Repo:
    """A repo whose main worktree is detached at main, and the agent's linked worktree on BRANCH."""

    root: Path
    worktree: Path
    branch: str = BRANCH

    @property
    def name(self) -> str:
        return self.root.name

    @property
    def git_dir(self) -> Path:
        return self.root / ".git"


# The identity the repo's configuration gives, which CoDuck makes no commit with; the fixtures' commits carry the
# environment's identity instead.
OWNER_NAME = "Repo Owner"
OWNER_EMAIL = "owner@example.invalid"
# The URL of the remote origin of every repo the tests make, unless a test gives another or none: the origin of the
# product the tests' state repository holds, so that a review opened in such a repo finds its product. Nothing ever
# fetches from it.
ORIGIN = "https://example.test/coduck"


def make_repo(parent: Path, name: str = "demo", origin: str | None = ORIGIN) -> Repo:
    """A repo on main with the agent's worktree on BRANCH, whose remote origin has the URL given, none for None."""
    parent.mkdir(parents=True, exist_ok=True)
    root = parent / name
    git(parent, "init", "--quiet", "--initial-branch=main", str(root))
    git(root, "config", "user.name", OWNER_NAME)
    git(root, "config", "user.email", OWNER_EMAIL)
    if origin is not None:
        git(root, "config", "remote.origin.url", origin)
    write_files(root, MAIN_FILES)
    git(root, "add", *MAIN_FILES)
    git(root, "commit", "--quiet", "--message=Start the guide, the calculator and the notes")
    git(root, "switch", "--quiet", "--detach", "main")
    worktree = add_worktree(root, parent / f"{name}-{BRANCH}", BRANCH)
    commit_files(worktree, BRANCH_FILES, "Edit the guide, the calculator and the notes")
    return Repo(root=root, worktree=worktree)


def forget_identity(root: Path, *names: str) -> None:
    """Removes the named settings, user.name and user.email by default, from the repo's configuration."""
    for name in names or ("user.name", "user.email"):
        git(root, "config", "--unset", name)


def add_worktree(root: Path, path: Path, branch: str, start: str = "main") -> Path:
    git(root, "worktree", "add", "--quiet", "-b", branch, str(path), start)
    return path


def branch_worktree(repo: Repo, branch: str, files: Mapping[str, str | bytes | None], message: str, start: str = "main") -> Path:
    path = add_worktree(repo.root, repo.root.parent / f"{repo.name}-{branch}", branch, start)
    commit_files(path, files, message)
    return path


def checkout_worktree(repo: Repo, path: Path, branch: str) -> Path:
    git(repo.root, "worktree", "add", "--quiet", str(path), branch)
    return path


def remove_worktree(repo: Repo, path: Path) -> None:
    git(repo.root, "worktree", "remove", "--force", str(path))


def point_head(cwd: Path, branch: str) -> None:
    """Points the repo's HEAD at the branch without checking anything out, as in a bare repo."""
    git(cwd, "symbolic-ref", "HEAD", f"refs/heads/{branch}")


def repair_worktrees(root: Path) -> None:
    """Points the linked worktrees back at the main worktree at root, after the main worktree's folder moved."""
    git(root, "worktree", "repair")


def write_files(folder: Path, files: Mapping[str, str | bytes | None]) -> None:
    for path, text in files.items():
        target = folder / path
        if text is None:
            target.unlink()
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(text, bytes):
                target.write_bytes(text)
            else:
                target.write_text(text)


def dated(when: int) -> dict[str, str]:
    """The environment through which git gives a commit the author and committer time when, in seconds since the epoch."""
    stamp = f"@{when} +0000"
    return {"GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp}


def commit_files(worktree: Path, files: Mapping[str, str | bytes | None], message: str, when: int | None = None) -> str:
    """Commits the files, at the time when (seconds since the epoch) when given."""
    for path, text in files.items():
        if text is None:
            git(worktree, "rm", "--quiet", path)
        else:
            write_files(worktree, {path: text})
            git(worktree, "add", path)
    git(worktree, "commit", "--quiet", f"--message={message}", env=None if when is None else dated(when))
    return head(worktree)


def commit_only(worktree: Path, files: Mapping[str, str], message: str) -> str:
    """Commits the given files alone, tracked ones, and leaves what else is staged in the worktree as it is."""
    write_files(worktree, files)
    git(worktree, "commit", "--quiet", "--only", "-m", message, "--", *files)
    return head(worktree)


def restamp(worktree: Path, when: int) -> str:
    """Rewrites the worktree's last commit as if it was made at when, in seconds since the epoch."""
    git(worktree, "commit", "--quiet", "--amend", "--no-edit", f"--date=@{when} +0000", env=dated(when))
    return head(worktree)


def committer_time(cwd: Path, rev: str) -> int:
    """The committer time of rev, in seconds since the epoch."""
    return int(git(cwd, "log", "-1", "--format=%ct", rev).strip())


def author_time(cwd: Path, rev: str) -> int:
    """The author time of rev, in seconds since the epoch."""
    return int(git(cwd, "log", "-1", "--format=%at", rev).strip())


def wait_past(second: int) -> None:
    """Sleeps until the clock is past the second given in seconds since the epoch, so that what git writes next
    carries a later time at git's one second resolution."""
    while time.time() < second + 1:
        time.sleep(0.05)


def rename_file(worktree: Path, old: str, new: str, message: str) -> str:
    git(worktree, "mv", old, new)
    git(worktree, "commit", "--quiet", f"--message={message}")
    return head(worktree)


def commit_on_main(repo: Repo, files: Mapping[str, str | bytes | None], message: str, branch: str = "main", when: int | None = None) -> str:
    """Commits on a branch through a temporary worktree, so the branch stays checked out nowhere."""
    path = Path(tempfile.mkdtemp(prefix=f"{branch}-", dir=repo.root.parent))
    git(repo.root, "worktree", "add", "--quiet", str(path), branch)
    try:
        return commit_files(path, files, message, when)
    finally:
        git(repo.root, "worktree", "remove", "--force", str(path))


def land(repo: Repo, branch: str, base: str = "main") -> str:
    """Merges branch into base through a temporary worktree, as work lands outside CoDuck, and returns the base's
    new head."""
    path = Path(tempfile.mkdtemp(prefix=f"{base}-", dir=repo.root.parent))
    git(repo.root, "worktree", "add", "--quiet", str(path), base)
    try:
        return merge_into_branch(path, branch)
    finally:
        git(repo.root, "worktree", "remove", "--force", str(path))


def switch(worktree: Path, branch: str) -> None:
    git(worktree, "switch", "--quiet", branch)


def detach(worktree: Path) -> None:
    git(worktree, "switch", "--quiet", "--detach")


def rebase(worktree: Path, onto: str = "main") -> str:
    git(worktree, "rebase", "--quiet", onto)
    return head(worktree)


def merge_into_branch(worktree: Path, ref: str) -> str:
    git(worktree, "merge", "--quiet", "--no-edit", ref)
    return head(worktree)


def commit_staged(worktree: Path, message: str) -> str:
    git(worktree, "commit", "--quiet", f"--message={message}")
    return head(worktree)


def pack_refs(cwd: Path) -> None:
    git(cwd, "pack-refs", "--all")


def replace_last_commit(worktree: Path, files: Mapping[str, str | None], message: str) -> str:
    """Rewrites the branch: its last commit gives way to one that also commits files."""
    git(worktree, "reset", "--quiet", "--soft", "HEAD~1")
    return commit_files(worktree, files, message)


def orphan_branch(worktree: Path, branch: str, files: Mapping[str, str | None], message: str) -> str:
    """Switches the worktree to a new branch that shares no history with any other, and commits files on it."""
    git(worktree, "switch", "--quiet", "--orphan", branch)
    return commit_files(worktree, files, message)


def create_branch(cwd: Path, branch: str, start: str) -> None:
    git(cwd, "branch", "--quiet", branch, start)


def delete_branch(cwd: Path, branch: str) -> None:
    git(cwd, "branch", "--quiet", "--delete", "--force", branch)


def set_worktree_config(worktree: Path, key: str, value: str) -> None:
    """Sets the key in the worktree's own configuration, turning git's per worktree configuration on first."""
    git(worktree, "config", "extensions.worktreeConfig", "true")
    git(worktree, "config", "--worktree", key, value)


def rename_branch(cwd: Path, old: str, new: str) -> None:
    git(cwd, "branch", "--quiet", "--move", old, new)


def fetched(cwd: Path, remote_branch: str, commit: str) -> None:
    """Sets the remote tracking branch, as remote/branch, to the commit, as a fetch from that remote would."""
    git(cwd, "update-ref", "--no-deref", f"refs/remotes/{remote_branch}", commit)


def pushed(worktree: Path, remote: str = "origin") -> str:
    """Sets the remote tracking branch of the branch checked out in the worktree, on the remote, to the branch's head,
    as a plain git push to that remote leaves it in the clone, and answers that commit; nothing reaches the remote."""
    branch = git(worktree, "symbolic-ref", "--short", "HEAD").strip()
    commit = head(worktree)
    fetched(worktree, f"{remote}/{branch}", commit)
    return commit


def set_remote_head(cwd: Path, remote: str, branch: str | None) -> None:
    """Points the remote's HEAD at its tracking branch, as a clone or git remote set-head does, or removes it."""
    if branch is None:
        git(cwd, "symbolic-ref", "--delete", f"refs/remotes/{remote}/HEAD")
    else:
        git(cwd, "symbolic-ref", f"refs/remotes/{remote}/HEAD", f"refs/remotes/{remote}/{branch}")


def prune_unreachable(cwd: Path) -> None:
    git(cwd, "reflog", "expire", "--expire=now", "--all")
    git(cwd, "gc", "--quiet", "--prune=now")


def author_date(cwd: Path, rev: str) -> str:
    return git(cwd, "log", "-1", "--format=%aI", rev).strip()


def dates(cwd: Path, rev: str) -> tuple[str, str]:
    """The author date and the committer date of rev as git keeps them, seconds since the epoch and the zone."""
    author, committer = git(cwd, "log", "-1", "--format=%ad%x00%cd", "--date=raw", rev).strip().split("\0")
    return author, committer


def start_merge(worktree: Path, ref: str) -> None:
    """Leaves a merge of ref in progress that changes nothing, so the worktree looks clean while MERGE_HEAD is set."""
    git(worktree, "merge", "--quiet", "--strategy=ours", "--no-commit", "--no-ff", ref)


def own_git_dir(worktree: Path) -> Path:
    return Path(git(worktree, "rev-parse", "--absolute-git-dir").strip())


def discard_changes(worktree: Path, path: str) -> None:
    git(worktree, "restore", "--staged", "--worktree", "--source=HEAD", path)


def head(worktree: Path) -> str:
    return commit_of(worktree, "HEAD")


def commit_of(cwd: Path, rev: str) -> str:
    sha = rev_parse(cwd, rev)
    if sha is None:
        raise GitError(f"{rev} names no commit in {cwd}")
    return sha


def rev_parse(cwd: Path, rev: str) -> str | None:
    proc = git_run(cwd, "rev-parse", "--quiet", "--verify", f"{rev}^{{commit}}")
    return proc.stdout.strip() if proc.returncode == 0 else None


# The refs a state repository holds of its remote, rules 383 and 386, which an accepted push moves whenever it lands.
REMOTES_SIDE = ("refs/fetched/", "refs/incoming/")


def refs(cwd: Path, prefix: str | tuple[str, ...] | None = None) -> dict[str, str]:
    """Every ref under the prefix, or under any of the prefixes given, with the object it points at; with none, every
    ref but those of the remote's side, REMOTES_SIDE, which a test that means them names, as with "refs/"."""
    given = ("refs/",) if prefix is None else (prefix,) if isinstance(prefix, str) else prefix
    out = git(cwd, "for-each-ref", "--format=%(refname) %(objectname)", *given)
    found = dict(line.split(" ", 1) for line in out.splitlines() if line)
    return found if prefix is not None else {ref: sha for ref, sha in found.items() if not ref.startswith(REMOTES_SIDE)}


def merge_base(cwd: Path, one: str, other: str) -> str:
    return git(cwd, "merge-base", one, other).strip()


def text_diff(cwd: Path, old: str, new: str, path: str) -> str:
    """Git's text diff of one path between two commits with three lines of context, by the attributes git finds
    from cwd."""
    return git(cwd, "diff-tree", "-p", "--text", "-U3", old, new, "--", path)


def is_ancestor(cwd: Path, ancestor: str, descendant: str) -> bool:
    return git_run(cwd, "merge-base", "--is-ancestor", ancestor, descendant).returncode == 0


def history(cwd: Path, rev: str) -> list[str]:
    """The first parent chain of rev, newest first."""
    return git(cwd, "rev-list", "--first-parent", rev).split()


@dataclass(frozen=True)
class Commit:
    sha: str
    tree: str
    parents: list[str]
    author_name: str
    author_email: str
    committer_name: str
    message: str


def commit_info(cwd: Path, rev: str) -> Commit:
    sha = commit_of(cwd, rev)
    raw = git(cwd, "cat-file", "commit", sha)
    header, _, message = raw.partition("\n\n")
    fields: dict[str, list[str]] = {}
    for line in header.splitlines():
        key, _, value = line.partition(" ")
        fields.setdefault(key, []).append(value)

    def person(value: str) -> tuple[str, str]:
        name, _, rest = value.partition(" <")
        return name, rest.partition(">")[0]

    author_name, author_email = person(fields["author"][0])
    committer_name, _ = person(fields["committer"][0])
    return Commit(
        sha=sha,
        tree=fields["tree"][0],
        parents=fields.get("parent", []),
        author_name=author_name,
        author_email=author_email,
        committer_name=committer_name,
        message=message,
    )


def tree_files(cwd: Path, rev: str) -> dict[str, str]:
    """Every file of rev's tree, by path, as its blob id."""
    out = git(cwd, "ls-tree", "-r", "--full-tree", "-z", rev)
    files = {}
    for entry in out.split("\0"):
        if entry:
            meta, _, path = entry.partition("\t")
            files[path] = meta.split()[2]
    return files


def changed_paths(cwd: Path, rev: str) -> set[str]:
    """The paths whose content differs between rev and its first parent."""
    info = commit_info(cwd, rev)
    after = tree_files(cwd, info.sha)
    before = tree_files(cwd, info.parents[0]) if info.parents else {}
    return {path for path in after.keys() | before.keys() if after.get(path) != before.get(path)}


def read_blob(cwd: Path, rev: str, path: str) -> str | None:
    proc = git_run(cwd, "cat-file", "blob", f"{rev}:{path}")
    return proc.stdout if proc.returncode == 0 else None


def status(worktree: Path) -> str:
    return git(worktree, "status", "--porcelain=v1", "--ignored", "--untracked-files=all")


def staged_paths(worktree: Path) -> list[str]:
    """The paths whose staged content differs from HEAD, in order, a rename as the path removed and the path added."""
    return sorted(git(worktree, "diff", "--cached", "--name-only", "--no-renames", "-z").split("\0")[:-1])


def worktrees(cwd: Path) -> dict[Path, str | None]:
    """Every worktree of the repo, by resolved path, with the branch it has checked out or None."""
    out = git(cwd, "worktree", "list", "--porcelain")
    found: dict[Path, str | None] = {}
    current: Path | None = None
    for line in out.splitlines():
        if line.startswith("worktree "):
            current = Path(line.removeprefix("worktree ")).resolve()
            found[current] = None
        elif line.startswith("branch ") and current is not None:
            found[current] = line.removeprefix("branch ")
    return found


def apply_patch(cwd: Path, commit: str, patch: str, path: str) -> str | None:
    """The text of path after applying patch to commit's tree, without a worktree; None when it does not apply."""
    with tempfile.TemporaryDirectory() as folder:
        index = {"GIT_INDEX_FILE": str(Path(folder) / "index")}
        git(cwd, "read-tree", commit, env=index)
        if git_run(cwd, "apply", "--cached", input=patch, env=index).returncode != 0:
            return None
        proc = git_run(cwd, "cat-file", "blob", f":{path}", env=index)
        return proc.stdout if proc.returncode == 0 else None


def init_repo(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    git(path.parent, "init", "--quiet", str(path))
    return path


def init_bare(path: Path) -> Path:
    """A bare repo on the local disk, as an archive that a push reaches without the network."""
    path.parent.mkdir(parents=True, exist_ok=True)
    git(path.parent, "init", "--quiet", "--bare", str(path))
    return path


def lone_commit(cwd: Path, message: str, files: Mapping[str, str] | None = None) -> str:
    """A commit with no parent of the files at the top of its tree, none by default, which no other repo has."""
    blobs = {path: git(cwd, "hash-object", "-w", "--stdin", input=text).strip() for path, text in (files or {}).items()}
    tree = git(cwd, "mktree", input="".join(f"100644 blob {blob}\t{path}\n" for path, blob in blobs.items())).strip()
    return git(cwd, "commit-tree", tree, "-m", message).strip()


def add_setting(cwd: Path, key: str, value: str) -> None:
    """Adds one more value to the key in the repo's configuration, after those it has."""
    git(cwd, "config", "--add", key, value)


def forget_setting(cwd: Path, key: str) -> None:
    """Removes every value of the key from the repo's configuration."""
    git(cwd, "config", "--unset-all", key)


def push_branch(cwd: Path, repository: Path, branch: str) -> None:
    git(cwd, "push", "--quiet", str(repository), f"refs/heads/{branch}:refs/heads/{branch}")


def trailers(cwd: Path, rev: str) -> list[str]:
    """The trailers git itself finds in rev's message, one per entry as Key: value."""
    return [line for line in git(cwd, "log", "-1", "--format=%(trailers:only,unfold)", rev).split("\n") if line]


ACTION = "Action: "


def version_of(cwd: Path, rev: str) -> str:
    """Rule 352: the version of the commit rev names, the action id its Action trailer names, else its hash."""
    named = [line.removeprefix(ACTION) for line in trailers(cwd, rev) if line.startswith(ACTION)]
    return named[-1] if named else commit_of(cwd, rev)


def commit_of_version(cwd: Path, ref: str, version: str) -> str:
    """Rule 352: the commit of the ref's history whose version is the one given; raises when there is none."""
    found = [sha for sha in history(cwd, ref) if version_of(cwd, sha) == version]
    if not found:
        raise GitError(f"no commit of {ref} in {cwd} has the version {version}")
    return found[0]


def fetch_bundle(cwd: Path, bundle: Path) -> None:
    git(cwd, "fetch", "--quiet", str(bundle), "refs/coduck/*:refs/coduck/*")
    move_signal(cwd)


def bundle_heads(cwd: Path, bundle: Path) -> list[str]:
    out = git(cwd, "bundle", "list-heads", str(bundle))
    return [line.split(" ", 1)[1] for line in out.splitlines() if line]


@dataclass(frozen=True)
class Entry:
    """An entry of a tree as git keeps it: its mode, six digits, and what it holds, the bytes or text of a file, the
    target of a link (mode 120000) or the commit a submodule names (mode 160000), which need not exist."""

    mode: str
    data: str | bytes


FILE, EXECUTABLE, LINK, SUBMODULE, FOLDER = "100644", "100755", "120000", "160000", "040000"


def commit_entries(worktree: Path, entries: Mapping[str, Entry | None], message: str) -> str:
    """Commits the entries on the worktree's branch by plumbing, each path with its own mode, None taking one away, and
    every other entry of the head as it was; then checks the commit out, so that the worktree holds what it holds.
    Answers the commit. Thousands of entries of one text cost one blob."""
    blobs: dict[bytes, str] = {}
    lines = []
    for path, entry in entries.items():
        if entry is None:
            lines.append(f"0 {'0' * 40}\t{path}")
            continue
        if entry.mode == SUBMODULE:
            lines.append(f"{SUBMODULE} {entry.data}\t{path}")
            continue
        data = entry.data.encode() if isinstance(entry.data, str) else entry.data
        if data not in blobs:
            blobs[data] = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=worktree, input=data, capture_output=True, check=True).stdout.decode().strip()
        lines.append(f"{entry.mode} {blobs[data]}\t{path}")
    with tempfile.TemporaryDirectory() as folder:
        index = {"GIT_INDEX_FILE": str(Path(folder) / "index")}
        git(worktree, "read-tree", "HEAD", env=index)
        git(worktree, "update-index", "--index-info", input="".join(f"{line}\n" for line in lines), env=index)
        tree = git(worktree, "write-tree", env=index).strip()
    commit = git(worktree, "commit-tree", tree, "-p", head(worktree), "-m", message).strip()
    git(worktree, "reset", "--quiet", "--hard", commit)
    return commit


GITHUB = "https://github.com/"
# Where git sends a fetch or a push to any address of github.com instead: a path where no repository is, so that a
# test that went wrong fails on this machine and never reaches the network. CoDuck reads a remote's URL as the
# configuration writes it, before any rewrite.
NOWHERE = "file:///nonexistent/coduck-tests/"


def unreachable(cwd: Path) -> None:
    """Makes every address of github.com, by https or by ssh, one that fails at once in the repo."""
    git(cwd, "config", f"url.{NOWHERE}.insteadOf", GITHUB)
    add_setting(cwd, f"url.{NOWHERE}.insteadOf", "git@github.com:")
    add_setting(cwd, f"url.{NOWHERE}.insteadOf", "ssh://git@github.com/")


def github_clone(parent: Path, name: str, owner: str, repo: str, remote: str = "origin") -> Repo:
    """A repo whose one remote, named remote, is the address of owner/repo on github.com, which nothing ever reaches."""
    made = make_repo(parent, name, origin=None)
    git(made.root, "config", f"remote.{remote}.url", f"{GITHUB}{owner}/{repo}.git")
    unreachable(made.root)
    return made


def tag(cwd: Path, name: str, commit: str, message: str | None = None) -> None:
    """A tag of the commit, annotated with the message when one is given, as a release is tagged."""
    if message is None:
        git(cwd, "update-ref", f"refs/tags/{name}", commit, "")
    else:
        git(cwd, "tag", "-a", "-m", message, name, commit)


def is_bare(cwd: Path) -> bool:
    return git(cwd, "rev-parse", "--is-bare-repository").strip() == "true"


def has_object(cwd: Path, sha: str) -> bool:
    return git_run(cwd, "cat-file", "-e", sha).returncode == 0


def objects(cwd: Path) -> set[str]:
    """The id of every object the repo holds, loose or packed, whether anything reaches it or not."""
    return set(git(cwd, "cat-file", "--batch-all-objects", "--batch-check=%(objectname)").split())


@dataclass
class ReviewTree:
    """The tree of one commit of a review ref, read as the plan lays it out."""

    commit: str
    files: dict[str, str]
    review: dict
    description: str | None
    threads: dict[str, list[dict]] = field(default_factory=dict)
    edits: dict[str, dict] = field(default_factory=dict)
    patches: dict[str, str] = field(default_factory=dict)

    def messages(self, thread: str) -> list[str]:
        return [event["body"] for event in self.threads.get(thread, []) if event["type"] == "message"]

    def thread_with(self, body: str) -> str:
        found = [tid for tid in self.threads if body in self.messages(tid)]
        assert len(found) == 1, f"{body!r} is in threads {found}, not in exactly one"
        return found[0]


# Where a review is kept from format 8 on, in the state repository: one named before 1.5.0 under its name, and one
# named by its branch under the path of rule 342.
NAMED = "refs/coduck/reviews/"
BRANCHES = "refs/coduck/branches/"
STORED = (NAMED, BRANCHES)


def review_ref(review: int | str) -> str:
    """The ref of a review: a number names review N of a clone, as versions before 1.0.0 kept it, and a name a review
    of the state repository, one named before 1.5.0 under NAMED and one named by its branch under BRANCHES, its
    product, each component of its branch with each @ written @@, and @ with its round, rule 342."""
    if isinstance(review, int):
        return f"refs/coduck/{review}"
    product, colon, rest = review.partition(":")
    if not colon:
        return f"{NAMED}{review}"
    branch, _, round = rest.partition(":")
    return f"{BRANCHES}{product}/{'/'.join(part.replace('@', '@@') for part in branch.split('/'))}/@{round or 1}"


def review_name(ref: str) -> str:
    """The name of the review of the state repository kept under the ref; a ref under BRANCHES that no name has
    stands for itself, as the listing names it, rule 343."""
    if ref.startswith(NAMED):
        return ref.removeprefix(NAMED)
    return importlib.import_module("coduck.names").name_of(ref) or ref


def stored(store: Path) -> dict[str, str]:
    """Every review of the state repository at store, of both families, by name, with the commit its ref points at;
    none where there is no repository."""
    return {review_name(ref): sha for ref, sha in refs(store, STORED).items()} if store.is_dir() else {}


def rewrite_review(cwd: Path, number: int | str, record: dict | str, when: int | None = None, message: str = "rewrite\n") -> str:
    """Adds a commit to the ref of the review, a number of a clone or a name of the state repository, that replaces
    its review.json with record, or with the text given, as another version of CoDuck, other hands or a clock long ago
    would have written it, at the time when (seconds since the epoch) when given, with the message given."""
    ref = review_ref(number)
    old = commit_of(cwd, ref)
    text = record if isinstance(record, str) else json.dumps(record, indent=2, ensure_ascii=False) + "\n"
    blob = git(cwd, "hash-object", "-w", "--stdin", input=text).strip()
    entries = [line for line in git(cwd, "ls-tree", old).splitlines() if line.partition("\t")[2] != "review.json"]
    tree = git(cwd, "mktree", input="".join(f"{line}\n" for line in [*entries, f"100644 blob {blob}\treview.json"])).strip()
    commit = git(cwd, "commit-tree", tree, "-p", old, input=message, env=None if when is None else dated(when)).strip()
    update_ref(cwd, ref, commit, old)
    return commit


def rewrite_files(cwd: Path, number: int | str, files: Mapping[str, str | None], message: str = "rewrite\n") -> str:
    """Adds a commit to the ref of the review, a number or a name, that gives the files of its tree the texts given, a
    text of None taking the file away, as other hands would have written it."""
    ref = review_ref(number)
    old = commit_of(cwd, ref)
    tree = tree_files(cwd, old)
    for path, text in files.items():
        if text is None:
            tree.pop(path, None)
        else:
            tree[path] = hash_text(cwd, text)
    commit = git(cwd, "commit-tree", nested_tree(cwd, tree), "-p", old, input=message).strip()
    update_ref(cwd, ref, commit, old)
    return commit


def drop_last_commit(worktree: Path) -> str:
    """Resets the worktree's branch to the parent of its head, as a reset that takes a commit back does."""
    git(worktree, "reset", "--quiet", "--hard", "HEAD~1")
    return head(worktree)


def rebase_keeping_times(worktree: Path, onto: str = "main") -> str:
    """Rebases the worktree's branch onto onto, each new commit keeping the committer time of the one it replays."""
    git(worktree, "rebase", "--quiet", "--force-rebase", "--committer-date-is-author-date", onto)
    return head(worktree)


def finished_before(cwd: Path, number: int | str, state: str, **fields: object) -> str:
    """Marks review number merged or closed as a CoDuck that still merged and closed reviews wrote it, with the
    fields given: a merged one with mergeCommit, mergedBase and mergedHead, a closed one with closedBase and closedHead
    or, closed before those were recorded, with neither."""
    finished = datetime.now(UTC).isoformat(timespec="seconds")
    return rewrite_review(cwd, number, read_review(cwd, number).review | {"state": state, "finished": finished} | fields)


def hash_text(cwd: Path, text: str) -> str:
    return git(cwd, "hash-object", "-w", "--stdin", input=text).strip()


def nested_tree(cwd: Path, files: Mapping[str, str]) -> str:
    """A tree of the files, given by path as blob ids, with a tree for each folder."""
    entries = []
    folders: dict[str, dict[str, str]] = {}
    for path, blob in files.items():
        top, _, rest = path.partition("/")
        if rest:
            folders.setdefault(top, {})[rest] = blob
        else:
            entries.append(f"100644 blob {blob}\t{path}")
    entries += [f"040000 tree {nested_tree(cwd, inside)}\t{name}" for name, inside in folders.items()]
    return git(cwd, "mktree", input="".join(f"{entry}\n" for entry in entries)).strip()


# The trailers that CoDuck added to review ref commits with the format of reviews; 0.6.0 to 0.8.0 wrote the others.
LATER_TRAILERS = ("Role: ", "Coduck: ")
# The trailer of a message posted for the reviewer, which came with format 4 beside the event's through.
THROUGH = "Through: "


def without_through(event: dict) -> dict:
    return {k: v for k, v in event.items() if k != "through"}


def remade(cwd: Path, ref: str, record: Callable[[dict], dict], events: Callable[[list[dict], Mapping[str, str]], list[dict]], message: Callable[[str], str | None], record_file: str = "review.json") -> str:
    """Makes every commit of the ref again, oldest first, each with its author, committer and times as they were: its
    record, review.json of a review or the record_file given, as record makes it; each thread's log as events makes
    it of the log's events and, by the blob of each description, the newest commit made again so far that holds that
    description; and its message as message makes it, a commit whose message comes back None left out. A file that
    comes back as it was keeps its bytes. Moves no ref, and answers the new tip."""
    tip = None
    described: dict[str, str] = {}
    for sha in reversed(history(cwd, ref)):
        files = tree_files(cwd, sha)
        for path, blob in files.items():
            if path == record_file:
                found = json.loads(git(cwd, "cat-file", "blob", blob))
                if (made := record(found)) != found:
                    files[path] = hash_text(cwd, record_text(made))
            elif path.startswith("threads/"):
                logged = [json.loads(text) for text in git(cwd, "cat-file", "blob", blob).split("\n") if text.strip()]
                if (kept := events(logged, described)) != logged:
                    files[path] = hash_text(cwd, jsonl(*kept))
        author, authored, committer, committed = git(cwd, "log", "-1", "--format=%an%x00%ad%x00%cn%x00%cd", "--date=raw", sha).rstrip("\n").split("\0")
        text = message(git(cwd, "log", "-1", "--format=%B", sha).rstrip("\n"))
        if text is None:
            continue
        identity = {"GIT_AUTHOR_NAME": author, "GIT_AUTHOR_EMAIL": "", "GIT_AUTHOR_DATE": f"@{authored}", "GIT_COMMITTER_NAME": committer, "GIT_COMMITTER_EMAIL": "", "GIT_COMMITTER_DATE": f"@{committed}"}
        tip = git(cwd, "commit-tree", nested_tree(cwd, files), *(["-p", tip] if tip else []), input=text.rstrip("\n") + "\n", env=identity).strip()
        if DESCRIPTION_FILE in files:
            described[files[DESCRIPTION_FILE]] = tip
    assert tip is not None
    return tip


# The file of a review's tree that holds its description.
DESCRIPTION_FILE = "PR.md"


def rewrite_history(cwd: Path, number: int | str, record: Callable[[dict], dict], event: Callable[[dict], dict], line: Callable[[str], bool], reword: Callable[[str], str] = lambda text: text) -> str:
    """Rewrites every commit of the ref of the review, a number of a clone or a name of the state repository, each
    with its author, committer and times as they were: its review.json as record makes it, every event as event makes
    it, and its message with the lines that line keeps, each as reword makes it. Returns the new tip."""
    ref = review_ref(number)
    old = commit_of(cwd, ref)
    tip = remade(cwd, ref, record, lambda logged, described: [event(e) for e in logged], lambda text: "\n".join(reword(kept) for kept in text.split("\n") if line(kept)))
    update_ref(cwd, ref, tip, old)
    return tip


def as_format_1(cwd: Path, number: int, heads: bool = True) -> str:
    """Rewrites review number's ref into the form CoDuck wrote before reviews recorded their format and the side of
    each write, as 0.6.0 to 0.8.0 wrote it: every commit's review.json without format and reviewers, every event
    without role and through, and every message without the Role, Through and Coduck trailers. With heads false the
    messages also lose the Head and Merge-Base trailers, as CoDuck wrote them before writes recorded what they
    covered. Returns the new tip."""
    dropped = (*LATER_TRAILERS, THROUGH) if heads else (*LATER_TRAILERS, THROUGH, "Head: ", "Merge-Base: ")
    return rewrite_history(
        cwd,
        number,
        lambda record: {k: v for k, v in record.items() if k not in ("format", "reviewers")},
        lambda event: {k: v for k, v in without_through(event).items() if k != "role"},
        lambda line: not line.startswith(dropped),
    )


def as_format_2(cwd: Path, number: int) -> str:
    """Rewrites review number's ref into the form 0.9.0 and 0.10.0 wrote, which lacked the ready signal of format 3
    and the through of format 4: every commit's review.json in format 2, every event without through and every
    message without the Through trailer. Returns the new tip."""
    return rewrite_history(cwd, number, lambda record: record | {"format": 2}, without_through, lambda line: not line.startswith(THROUGH))


def as_format_3(cwd: Path, number: int) -> str:
    """Rewrites review number's ref into the form 0.11.0 and 0.12.0 wrote, which lacked only the record of a session
    that posted a message for the reviewer: every commit's review.json in format 3, every event without through and
    every message without the Through trailer. Returns the new tip."""
    return rewrite_history(cwd, number, lambda record: record | {"format": 3}, without_through, lambda line: not line.startswith(THROUGH))


def as_format_4(cwd: Path, number: int) -> str:
    """Rewrites review number's ref into the form 0.13.0 to 0.14.3 wrote, which lacked only run specifications: every
    commit's review.json in format 4. Returns the new tip."""
    return rewrite_history(cwd, number, lambda record: record | {"format": 4}, lambda event: event, lambda line: True)


def as_format_5(cwd: Path, number: int) -> str:
    """Rewrites review number's ref into the form the last version under CoDuck's former name wrote, which was never
    released, the last before reviews moved to the ref they are kept under now: every commit's review.json in format
    5. Returns the new tip."""
    return rewrite_history(cwd, number, lambda record: record | {"format": 5}, lambda event: event, lambda line: True)


def as_format_6(cwd: Path, number: int) -> str:
    """Rewrites review number's ref into the form 0.15.0 and 0.15.1 wrote, which lacked only the mark needs input:
    every commit's review.json in format 6. Returns the new tip."""
    return rewrite_history(cwd, number, lambda record: record | {"format": 6}, lambda event: event, lambda line: True)


AS_FORMAT = {1: as_format_1, 2: as_format_2, 3: as_format_3, 4: as_format_4, 5: as_format_5, 6: as_format_6}
# Where the versions that wrote formats 1 to 5 kept a review, the trailer their commits named the version in, and
# the name of their state folder.
FORMER_REFS = "refs/redline/"
FORMER_VERSION_TRAILER = "Redline: "
FORMER_STATE = "redline"


def as_kept_before(cwd: Path, number: int, form: int = 5) -> str:
    """Rewrites review number into the form and the place a version before format 6 left it in: in the format
    given, every commit's version trailer under the name it had then, and the ref under the former name in place
    of the current one. Returns the new tip."""
    AS_FORMAT[form](cwd, number)
    tip = rewrite_history(cwd, number, lambda record: record, lambda event: event, lambda line: True, lambda line: FORMER_VERSION_TRAILER + line.removeprefix("Coduck: ") if line.startswith("Coduck: ") else line)
    update_ref(cwd, f"{FORMER_REFS}{number}", tip, "")
    update_ref(cwd, "-d", f"refs/coduck/{number}", tip)
    return tip


# The last version of CoDuck that kept reviews in their clones, in format 7, whose commits review_7 writes as it did.
SEVEN = "0.22.0"
# What format 8 added to a review's record, which a review kept in its clone never held.
OF_THE_STORE = ("product", "labels", "clone", "found", "formerly")


def record_text(record: dict) -> str:
    """A review.json as CoDuck writes one."""
    return json.dumps(record, indent=2, ensure_ascii=False) + "\n"


def jsonl(*events: dict) -> str:
    """A thread's log as CoDuck writes one, an event a line."""
    return "".join(json.dumps(event, ensure_ascii=False) + "\n" for event in events)


@dataclass(frozen=True)
class Write:
    """One commit on a review as CoDuck 0.22.0 made it: the word of its action, the name it wrote under, the texts it
    gives files of the review's tree, None taking one away, its side, and the name it was posted through."""

    action: str
    by: str
    files: Mapping[str, str | None]
    role: str | None = "agent"
    through: str | None = None


def span_trailers(clone: Path, record: dict) -> list[str]:
    """The Head and Merge-Base trailers of a commit on a review whose record is record, read in the clone as CoDuck
    0.22.0 read them: a finished review's recorded span, an open one's branch head and its merge base with the base,
    each left out where there is none."""
    finished = {"done": ("doneBase", "doneHead"), "merged": ("mergedBase", "mergedHead"), "closed": ("closedBase", "closedHead")}.get(record["state"])
    if finished is not None:
        start, tip = record.get(finished[0]), record.get(finished[1])
    else:
        tip, base = rev_parse(clone, f"refs/heads/{record['branch']}"), rev_parse(clone, record["base"])
        start = None if tip is None or base is None else (git_run(clone, "merge-base", base, tip).stdout.strip() or None)
    return [f"{name}: {value}" for name, value in (("Head", tip), ("Merge-Base", start)) if value]


def review_7(clone: Path, number: int, record: dict, description: str, writes: Sequence[Write] = (), when: int | None = None) -> list[str]:
    """Review number of the clone as CoDuck 0.22.0 kept it, refs/coduck/N in format 7: an opening commit by the
    record's author that holds the record and the description, then a commit for each write, each message naming the
    action and its writer, then the span, the side, the name it was posted through and the version, as that version
    wrote them; each commit a second after the one before it from when, in seconds since the epoch, when given.
    Answers the commits, the opening first."""
    texts: dict[str, str] = {}
    commits: list[str] = []
    for n, step in enumerate([Write(f"open review {number}", record["author"], {"review.json": record_text(record), "PR.md": description}), *writes]):
        for path, text in step.files.items():
            if text is None:
                texts.pop(path, None)
            else:
                texts[path] = text
        lines = [*span_trailers(clone, json.loads(texts["review.json"])), *([f"Role: {step.role}"] if step.role else []), *([f"Through: {step.through}"] if step.through else []), f"Coduck: {SEVEN}"]
        identity = {"GIT_AUTHOR_NAME": step.by, "GIT_AUTHOR_EMAIL": "", "GIT_COMMITTER_NAME": step.by, "GIT_COMMITTER_EMAIL": ""} | ({} if when is None else dated(when + n))
        tree = nested_tree(clone, {path: hash_text(clone, text) for path, text in texts.items()})
        message = f"{step.action} by {step.by}\n\n" + "".join(f"{line}\n" for line in lines)
        commits.append(git(clone, "commit-tree", tree, *(["-p", commits[-1]] if commits else []), input=message, env=identity).strip())
    git(clone, "update-ref", review_ref(number), commits[-1], "")
    return commits


# What format 9 added to a review's record, which no older format held, and the words of the actions it brought,
# whose commits no older version made.
OF_FORMAT_9 = ("head", "mergeBase", "remote", "baseRemote")
ACTIONS_OF_9 = ("head", "remote")


def remotes_by_url(clone: Path) -> dict[str, str]:
    """The names of the clone's remotes, by their URLs."""
    out = git_run(clone, "config", "--get-regexp", r"^remote\..*\.url$").stdout
    return {url: key.removeprefix("remote.").removesuffix(".url") for key, url in (line.split(" ", 1) for line in out.splitlines())}


def full_ref(base: str, remote: str | None = None, remotes: Mapping[str, str] | None = None) -> str:
    """A base as the formats before 9 name it, a full ref, rule 356: a branch name of the remote whose URL is given as
    that remote's tracking branch, by the name of the clone's remote of that URL in remotes, and one of no remote as the
    local branch of that name. A full ref stays as it is."""
    if base.startswith("refs/"):
        return base
    return f"refs/heads/{base}" if remote is None else f"refs/remotes/{(remotes or {})[remote]}/{base}"


def events_before_9(events: list[dict], described: Mapping[str, str], remotes: Mapping[str, str] | None = None) -> list[dict]:
    """A thread's log as the formats before 9 hold it: no message with an id, an apply that names its message by its
    place among the thread's messages, an anchor on the description by the commit that holds the text it was written
    on in the place of that text's blob, and a change of base between full refs, a remote's branch by the name of the
    clone's remote of its URL in remotes."""
    ids = [event.get("id") for event in events if event["type"] == "message"]
    made = []
    for found in events:
        event = {key: value for key, value in found.items() if not (key == "id" and found["type"] == "message")}
        if event["type"] == "apply" and isinstance(event["message"], str):
            event["message"] = ids.index(event["message"])
        anchor = event.get("anchor")
        if anchor is not None and "blob" in anchor:
            event["anchor"] = {key: value for key, value in anchor.items() if key != "blob"} | {"commit": described[anchor["blob"]]}
        if event["type"] == "base":
            event = {key: value for key, value in event.items() if key not in ("fromRemote", "toRemote")}
            event |= {"from": full_ref(found["from"], found.get("fromRemote"), remotes), "to": full_ref(found["to"], found.get("toRemote"), remotes)}
        made.append(event)
    return made


def message_before_9(text: str) -> str | None:
    """A commit's message as the versions before format 9 wrote it, without the paragraph of what its action was made
    over and without the Action trailer; None for a commit of an action that format 9 brought."""
    if text.split(" ", 1)[0] in ACTIONS_OF_9:
        return None
    paragraphs = ["\n".join(line for line in paragraph.split("\n") if not line.startswith("Action: ")) for paragraph in text.split("\n\n") if not paragraph.startswith('{"over"')]
    return "\n\n".join(paragraph for paragraph in paragraphs if paragraph)


def opened_as(name: str, now: str, message: Callable[[str], str | None] = lambda text: text) -> Callable[[str], str | None]:
    """The message of a commit of the review named name as message makes it, its opening naming the review now."""
    opening = f"open review {name} by "

    def reworded(text: str) -> str | None:
        made = message(text)
        return f"open review {now} by {made.removeprefix(opening)}" if made is not None and made.startswith(opening) else made

    return reworded


def fetching(store: Path) -> list[int]:
    """The processes that fetch into the repository at store now, as the sync of a server does, rule 386, found by
    the git directory and the command on their command lines."""
    named, where = "-" * 2 + "git-dir=", store.resolve()
    return [pid for pid, argv in system.arguments().items() if "fetch" in argv and any(arg.startswith(named) and Path(arg.removeprefix(named)).resolve() == where for arg in argv)]


def taken_out(store: Path, ref: str, tip: str) -> None:
    """Takes the review ref out of the state repository as a version before 1.5.0 never had it there, rules 383 and
    387: once a server's push of it, where the remote took pushes of the store, was accepted, or ten seconds passed,
    the ref at a remote of the store that is a repository of this machine; then, once every fetch into the store that
    may have listed it there has ended, under the one lock, the ref with its copy and its incoming ref, so that the
    sync of a server finds nothing to take back in."""
    copy = "refs/fetched/" + ref.removeprefix("refs/")
    # Where the remote took a push, a server may be about to push the review or to record that its push was taken.
    pushed = rev_parse(store, "refs/fetched/heads/main") is not None
    deadline = time.monotonic() + 10
    while pushed and rev_parse(store, copy) != rev_parse(store, ref) and time.monotonic() < deadline:
        time.sleep(0.05)
    remote = Path(git_run(store, "config", "remote.origin.url").stdout.strip() or store / "no-remote")
    if (remote / "HEAD").is_file() and rev_parse(remote, ref) is not None:
        git(remote, "update-ref", "-d", ref)
    # A fetch that listed the remote's refs before the ref went there writes its incoming ref as it ends, rule 387.
    deadline = time.monotonic() + 60
    for pid in fetching(store):
        while system.alive(pid):
            assert time.monotonic() < deadline, f"the fetch {pid} into {store} did not end within 60 seconds"
            time.sleep(0.02)
    with open(store.parent / "write.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for side in REMOTES_SIDE:
            kept = side + ref.removeprefix("refs/")
            if rev_parse(store, kept) is not None:
                git(store, "update-ref", "-d", kept)
        update_ref(store, "-d", ref, tip)


def as_format_7(store: Path, name: str, clone: Path, number: int, project: str | None = None) -> str:
    """Moves the review named name out of the state repository at store into the clone as review number, in the form
    CoDuck 0.22.0 kept it: every commit's review.json in format 7, with the clone's repo name and the project given,
    and without what format 8 and format 9 added, its base a full ref of the clone (full_ref); every thread's log and
    message as before format 9 (events_before_9, message_before_9); and the opening's message naming the number. The
    store keeps no ref of it, nor a copy or an incoming ref, and a remote of the store that is a repository of this
    machine none either. Answers the new tip."""
    ref = review_ref(name)
    tip = commit_of(store, ref)
    git(clone, "fetch", "--quiet", "--no-tags", str(store), f"{ref}:{review_ref(number)}")
    taken_out(store, ref, tip)
    repo = Path(git(clone, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
    repo_name = repo.parent.name if repo.name == ".git" else repo.name
    remotes = remotes_by_url(clone)

    def record(found: dict) -> dict:
        made: dict = {}
        for key, value in found.items():
            if key not in OF_THE_STORE + OF_FORMAT_9:
                made[key] = 7 if key == "format" else full_ref(value, found.get("baseRemote"), remotes) if key == "base" else value
            if key == "reviewers":
                made["repo"] = repo_name
            if key == "state" and project is not None:
                made["project"] = project
        return made

    moved = remade(clone, review_ref(number), record, lambda events, described: events_before_9(events, described, remotes), opened_as(name, str(number), message_before_9))
    git(clone, "update-ref", review_ref(number), moved, tip)
    return moved


def name_before(store: Path, title: str) -> str:
    """The name 1.4.1 gave a review it opened with the title: one more than the highest id of digits alone among the
    names of the reviews of the state repository named before 1.5.0, then the words of the title."""
    ids = [int(found[1]) for name in refs(store, NAMED) if (found := re.match(r"([0-9]+)(?:-|$)", name.removeprefix(NAMED)))]
    return importlib.import_module("coduck.issues").name_for(str(1 + max(ids, default=0)), title)


def moved_before(store: Path, name: str, old: str | None, record: Callable[[dict], dict], events: Callable[[list[dict], Mapping[str, str]], list[dict]], message: Callable[[str], str | None]) -> str:
    """Moves the review named name, which 1.5.0 opened under refs/coduck/branches/, to refs/coduck/reviews/OLD, every
    commit made again by remade with record, events and message and its opening naming OLD; OLD by default the name
    1.4.1 would have given it (name_before). Answers OLD."""
    ref = review_ref(name)
    tip = commit_of(store, ref)
    old = name_before(store, json.loads(git(store, "cat-file", "blob", f"{tip}:review.json"))["title"]) if old is None else old
    moved = remade(store, ref, record, events, opened_as(name, old, message))
    update_ref(store, review_ref(old), moved, "")
    update_ref(store, "-d", ref, tip)
    return old


def messages_without_ids(events: list[dict], described: Mapping[str, str]) -> list[dict]:
    """A thread's log of comments as the formats before 3 hold it: no message with an id."""
    return [{key: value for key, value in event.items() if not (key == "id" and event["type"] == "message")} for event in events]


def comments_as_format_1(store: Path, ref: str) -> str:
    """The comments ref as 1.4.1 kept it: every commit's comments.json in format 1 and its message as before format 9
    (message_before_9), each thread's log as it was but for the ids of its messages, which format 3 brought. Answers
    the new tip."""
    tip = commit_of(store, ref)
    made = remade(store, ref, lambda record: record | {"format": 1}, messages_without_ids, message_before_9, "comments.json")
    update_ref(store, ref, made, tip)
    return made


def comments_as_format_2(store: Path, ref: str) -> str:
    """The comments ref as 1.7.2 kept it: every commit's comments.json in format 2 and each thread's log without the
    ids of its messages, which format 3 brought; every commit's message as it was. Answers the new tip."""
    tip = commit_of(store, ref)
    made = remade(store, ref, lambda record: record | {"format": 2}, messages_without_ids, lambda text: text, "comments.json")
    update_ref(store, ref, made, tip)
    return made


def named_before(store: Path, name: str, old: str | None = None) -> str:
    """The review named name, which 1.5.0 opened, as a review named before 1.5.0 that a migration brought to format 9:
    under refs/coduck/reviews/OLD, its opening's subject naming OLD and everything else of every commit as it was, its
    record in format 9 among it; OLD by default the name 1.4.1 would have given it, so a second review takes the next
    id. Every commit's id changes. Answers OLD."""
    return moved_before(store, name, old, lambda record: record, lambda events, described: events, lambda text: text)


def as_format_8(store: Path, name: str, clone: Path, old: str | None = None, remote: str = "origin") -> str:
    """The review named name, which 1.5.0 opened, as 1.4.1 kept it: under refs/coduck/reviews/OLD in format 8, every
    commit's record without what format 9 added, its base a full ref of the clone given (full_ref), the shared git
    directory of that clone named again after its product, and found naming the remote given beside its URL; every
    thread's log and message as before format 9 (events_before_9, message_before_9), the commits of the actions
    format 9 brought left out; OLD by default the name 1.4.1 would have given it. Answers OLD."""
    shared = str(Path(git(clone, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()).resolve())
    remotes = remotes_by_url(clone)

    def record(found: dict) -> dict:
        made: dict = {}
        for key, value in found.items():
            if key in OF_FORMAT_9:
                continue
            made[key] = 8 if key == "format" else full_ref(value, found.get("baseRemote"), remotes) if key == "base" else {"remote": remote, **value} if key == "found" else value
            if key == "product":
                made["clone"] = shared
        return made

    return moved_before(store, name, old, record, lambda events, described: events_before_9(events, described, remotes), message_before_9)


def blobs(cwd: Path, ids: list[str]) -> list[str]:
    """The text of each blob, read in one git call."""
    out = subprocess.run(["git", "cat-file", "--batch"], cwd=cwd, input="".join(f"{blob}\n" for blob in ids).encode(), capture_output=True, check=True).stdout
    found = []
    at = 0
    for _ in ids:
        header_end = out.index(b"\n", at)
        size = int(out[at:header_end].split()[2])
        found.append(out[header_end + 1 : header_end + 1 + size].decode())
        at = header_end + 1 + size + 1
    return found


def read_review(cwd: Path, number: int | str, rev: str | None = None) -> ReviewTree:
    """The tree of the ref of the review, a number of a clone or a name of the state repository, or of rev, one of
    its commits; raises when there is no such commit."""
    commit = commit_of(cwd, rev or review_ref(number))
    files = {path: git(cwd, "cat-file", "blob", blob) for path, blob in tree_files(cwd, commit).items()}
    threads = {
        path.removeprefix("threads/").removesuffix(".jsonl"): [json.loads(line) for line in text.split("\n") if line.strip()]
        for path, text in files.items()
        if path.startswith("threads/") and path.endswith(".jsonl")
    }
    edits = {
        path.removeprefix("edits/").removesuffix(".json"): json.loads(text)
        for path, text in files.items()
        if path.startswith("edits/") and path.endswith(".json")
    }
    patches = {
        path.removeprefix("edits/").removesuffix(".patch"): text
        for path, text in files.items()
        if path.startswith("edits/") and path.endswith(".patch")
    }
    review = json.loads(files["review.json"]) if "review.json" in files else {}
    return ReviewTree(commit, files, review, files.get("PR.md"), threads, edits, patches)
