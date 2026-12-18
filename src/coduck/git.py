"""Every git command CoDuck runs, and the only file of the package where git's long options appear.

Commands that take a git directory work on the repo's shared git directory with plumbing only,
so they never touch a worktree, an index or a branch. Commands that take a worktree are pull's, which
takes edits in where the agent runs it.
"""

from __future__ import annotations

import atexit
import contextlib
import functools
import hashlib
import os
import re
import select
import selectors
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Generator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO

OBJECT_TYPES = {"blob", "tree", "commit", "tag"}
# A command with a time limit is asked to end first, and killed with its whole group this many seconds later.
GRACE = 5
STEP = 0.05
ATTRIBUTES = Path(__file__).with_name("gitattributes")
# Every diff names git's default algorithm, because a rule set that the attributes assign may name another in the
# user's settings, which only an algorithm given on the command line outranks; so no setting changes which lines a
# diff holds.
MYERS = "--diff-algorithm=myers"
# Every fetch follows no tag, keeps no FETCH_HEAD, recurses into no submodule and runs no maintenance after, and
# prunes nothing whatever the user's fetch.prune says.
FETCHING = ["fetch", "--quiet", "--no-tags", "--no-prune", "--no-prune-tags", "--no-write-fetch-head", "--recurse-submodules=no", "--no-auto-maintenance"]
# Rule 381: every git CoDuck starts makes the objects it writes and a ref's file, loose or packed, durable before git
# renames it into place, by a plain fsync, whatever the user's settings say.
DURABLE = ["-c", "core.fsync=committed,reference", "-c", "core.fsyncMethod=fsync"]


class GitError(Exception):
    """A git command failed; the message is git's own error output."""


class Stopped(GitError):
    """A git command that was stopped with its process group before it ended: after its time limit, given in seconds,
    or, with None, because its caller asked."""

    def __init__(self, command: str, seconds: float | None) -> None:
        super().__init__(f"git {command} was stopped" if seconds is None else f"git {command} did not end within {seconds:g} seconds, so it was stopped")
        self.seconds = seconds


def not_found(error: FileNotFoundError, env: Mapping[str, str]) -> GitError:
    """The refusal for a git that cannot be started because no folder of the path holds it, in place of the raw errno.
    A missing working folder raises the same exception, so only a missing program, which names `git`, is taken."""
    if error.filename != "git":
        raise error
    return GitError(f"git is not on the path, which is {os.pathsep.join(os.get_exec_path(dict(env)))}; install git or put its folder on PATH")


@functools.cache
def ignored_variables() -> frozenset[str]:
    """The environment variables git reads as naming a repo, by git's own list, and those that change its diff output.

    A git hook runs with the first set for the hook's repo, and a coduck command it starts must work on the repo
    of its working directory or of its named git directory instead. Git's list also holds GIT_CONFIG_COUNT and
    GIT_CONFIG_PARAMETERS, the settings of git's environment and of git -c, which name no repo but add settings, as
    a configuration file does, and stay: CoDuck's settings may come from them, and CoDuck's own -c settings still
    win, since git reads them last.
    """
    try:
        out = subprocess.run(["git", *DURABLE, "rev-parse", "--local-env-vars"], stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True)
    except FileNotFoundError as error:
        raise not_found(error, os.environ) from None
    return (frozenset(out.stdout.split()) - {"GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS"}) | {"GIT_DIFF_OPTS", "GIT_EXTERNAL_DIFF"}


def run(
    args: list[str],
    *,
    cwd: Path | None = None,
    git_dir: Path | None = None,
    input: bytes | None = None,
    env: Mapping[str, str] | None = None,
    check: bool = True,
    timeout: float | None = None,
    stop: threading.Event | None = None,
) -> subprocess.CompletedProcess[bytes]:
    """Runs git and waits for it to end. With a timeout, or stop, git runs in a session of its own and is stopped with
    its group, raising Stopped, once the timeout has passed or stop is set."""
    command = invocation(git_dir)
    environment = environment_of(env)
    try:
        if timeout is None and stop is None:
            proc = subprocess.run([*command, *args], cwd=cwd, input=input, stdin=subprocess.DEVNULL if input is None else None, capture_output=True, env=environment, check=False)
        else:
            proc = bounded([*command, *args], args[0], cwd, input, environment, timeout, stop)
    except FileNotFoundError as error:
        raise not_found(error, environment) from None
    if check and proc.returncode != 0:
        raise GitError(proc.stderr.decode(errors="replace").strip() or f"git {args[0]} exited with {proc.returncode}")
    return proc


def invocation(git_dir: Path | None) -> list[str]:
    """git with the options every run of it takes, and the git directory where one is named."""
    # Neither the repo's hooks, its replacement objects, its diff settings nor its encodings may steer what CoDuck
    # writes or reads; the authors of review ref commits are screen names, so they must come back as they were written.
    command = [
        "git",
        "--literal-pathspecs",
        "--no-replace-objects",
        *DURABLE,
        "-c",
        "core.hooksPath=/dev/null",
        "-c",
        "diff.suppressBlankEmpty=false",
        "-c",
        "i18n.logOutputEncoding=UTF-8",
        "-c",
        "i18n.commitEncoding=UTF-8",
    ]
    return command if git_dir is None else [*command, f"--git-dir={git_dir}"]


def environment_of(env: Mapping[str, str] | None) -> dict[str, str]:
    """The environment git runs in: this process's without the variables that name a repo, and env over it."""
    return {**{name: value for name, value in os.environ.items() if name not in ignored_variables()}, **(env or {})}


def bounded(argv: list[str], name: str, cwd: Path | None, input: bytes | None, env: dict[str, str], timeout: float | None, stop: threading.Event | None) -> subprocess.CompletedProcess[bytes]:
    """Runs the command in a session of its own until it ends, or stops it with its group and raises Stopped once the
    timeout has passed or stop is set. Once the command has ended, what is left of its group is ended too, so that
    nothing it started outlives it."""
    if input is None:
        proc = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, start_new_session=True)
    else:
        with tempfile.TemporaryFile() as given:
            given.write(input)
            given.seek(0)
            proc = subprocess.Popen(argv, cwd=cwd, stdin=given, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, start_new_session=True)
    assert proc.stdout is not None and proc.stderr is not None
    out, err = proc.stdout.fileno(), proc.stderr.fileno()
    kept = {out: bytearray(), err: bytearray()}
    deadline = None if timeout is None else time.monotonic() + timeout
    ended: float | None = None
    try:
        with selectors.DefaultSelector() as chooser:
            for stream in kept:
                chooser.register(stream, selectors.EVENT_READ)
            while True:
                if ended is None and proc.poll() is not None:
                    ended = time.monotonic()
                    end_group(proc)
                # A process outside the group, as one that made a session of its own, may hold a stream open.
                if ended is not None and (not chooser.get_map() or time.monotonic() >= ended + GRACE):
                    break
                if ended is None and stop is not None and stop.is_set():
                    raise Stopped(name, None)
                if ended is None and deadline is not None and time.monotonic() >= deadline:
                    raise Stopped(name, timeout)
                if not chooser.get_map():
                    time.sleep(STEP)
                    continue
                for key, _ in chooser.select(STEP):
                    data = os.read(key.fd, 65536)
                    if not data:
                        chooser.unregister(key.fd)
                        continue
                    kept[key.fd] += data
    except BaseException:
        halt(proc)
        raise
    finally:
        proc.stdout.close()
        proc.stderr.close()
    return subprocess.CompletedProcess(argv, proc.returncode, bytes(kept[out]), bytes(kept[err]))


def end_group(proc: subprocess.Popen[bytes]) -> None:
    """Ends what is left of the group of a process that has ended: asked first, killed after GRACE seconds."""
    if group_gone(proc.pid):
        return
    signal_group(proc.pid, signal.SIGTERM)
    deadline = time.monotonic() + GRACE
    while time.monotonic() < deadline and not group_gone(proc.pid):
        time.sleep(STEP)
    if not group_gone(proc.pid):
        signal_group(proc.pid, signal.SIGKILL)


def halt(proc: subprocess.Popen[bytes]) -> None:
    """Asks the process and its group to end, waits up to GRACE seconds for the whole group to be gone, kills what is
    left of it, and reaps the process, waiting no longer than GRACE seconds more for a process the kernel holds."""
    signal_group(proc.pid, signal.SIGTERM)
    deadline = time.monotonic() + GRACE
    while time.monotonic() < deadline and not (proc.poll() is not None and group_gone(proc.pid)):
        time.sleep(STEP)
    if not group_gone(proc.pid):
        signal_group(proc.pid, signal.SIGKILL)
    try:
        proc.wait(GRACE)
    except subprocess.TimeoutExpired:
        pass


def group_gone(group: int) -> bool:
    try:
        os.killpg(group, 0)
    except (ProcessLookupError, PermissionError):
        return True
    return False


def signal_group(group: int, number: int) -> None:
    try:
        os.killpg(group, number)
    except (ProcessLookupError, PermissionError):
        pass


def text(proc: subprocess.CompletedProcess[bytes]) -> str:
    return proc.stdout.decode(errors="surrogateescape")


# Rule 425: the facts a process remembers while a command or the server runs, by kind and path, each beside the stat of
# the folder it was asked of and of its configuration, and of a repository only that one is there, so that a folder
# replaced, removed, made a repository later or configured anew is asked of git again.
FACTS: dict[tuple[str, str], tuple[tuple[int, ...], object]] = {}
FACTS_LOCK = threading.Lock()
REMEMBERING = [0]
# Rule 427: the refs one operation lists in one for-each-ref of each repository it reads, those under these prefixes.
KNOWN = ("refs/heads/", "refs/remotes/", "refs/coduck/", "refs/fetched/")
GLOB = re.compile(r"[*?\[\\]")


@contextlib.contextmanager
def remembering() -> Generator[None]:
    """Rule 425: while a command or the server runs, each fact of FACTS is asked of git once a path; it is all
    forgotten when the last of them ends."""
    with FACTS_LOCK:
        REMEMBERING[0] += 1
    try:
        yield
    finally:
        with FACTS_LOCK:
            REMEMBERING[0] -= 1
            if not REMEMBERING[0]:
                FACTS.clear()


def remembered(kind: str, path: Path) -> object | None:
    """What the process remembers of the path, None for nothing: always so outside remembering, and once the folder
    there is not the one it was asked of, which forgets it."""
    key = (kind, os.path.abspath(path))
    with FACTS_LOCK:
        if not REMEMBERING[0] or key not in FACTS:
            return None
        if FACTS[key][0] != stat_of(key[1]):
            del FACTS[key]
            return None
        return FACTS[key][1]


def remember(kind: str, path: Path, value: object) -> None:
    key = (kind, os.path.abspath(path))
    with FACTS_LOCK:
        if REMEMBERING[0]:
            FACTS[key] = (stat_of(key[1]), value)


def stat_of(path: str) -> tuple[int, ...]:
    """Which folder is at the path and which file HEAD in it, by device and inode, and its file config as it is now,
    by device, inode, size and the times it was written and changed, read with no git; empty where nothing is at the
    path, and -1 for a file that is not there."""
    try:
        folder = os.stat(path)
    except OSError:
        return ()
    found: tuple[int, ...] = (folder.st_dev, folder.st_ino)
    for name, whole in (("HEAD", False), ("config", True)):
        try:
            held = os.stat(os.path.join(path, name))
        except OSError:
            found += (-1,)
            continue
        found += (held.st_dev, held.st_ino) + ((held.st_size, held.st_mtime_ns, held.st_ctime_ns) if whole else ())
    return found


@dataclass
class Operation:
    """Rules 425 and 427: what one operation, a command or one request of the server, reads once and passes down: the
    refs of each repository under KNOWN, by its real path, kept in step with the operation's own writes and forgotten
    when a write fails, so that a compare and swap reads them again; and the configuration of each git directory, until
    the operation changes it."""

    refs: dict[str, dict[str, str]] = field(default_factory=dict)
    config: dict[str, list[tuple[str, str]]] = field(default_factory=dict)
    # Rule 382: beside the refs of each repository, the stamp of the writes of every CoDuck process, taken just
    # before they were listed, by which the write lock tells whether anything was written since.
    stamps: dict[str, object] = field(default_factory=dict)


LOCAL = threading.local()
# Rule 382: what stamps the writes of every CoDuck process, read with no git; actions.py sets it as it loads.
STAMP: list[Callable[[], object]] = [lambda: None]


@contextlib.contextmanager
def operation() -> Generator[Operation]:
    """Rule 427: one operation of the thread that runs it; within one already, that one goes on."""
    held = getattr(LOCAL, "operation", None)
    if held is not None:
        yield held
        return
    LOCAL.operation = Operation()
    try:
        yield LOCAL.operation
    finally:
        LOCAL.operation = None


def current() -> Operation | None:
    """The operation the thread runs, or None outside one."""
    return getattr(LOCAL, "operation", None)


def covered(name: str) -> bool:
    return GLOB.search(name) is None and name.startswith(KNOWN)


def known_refs(git_dir: Path) -> dict[str, str] | None:
    """Rule 427: the refs under KNOWN of the repository, listed once in the thread's operation; None outside one."""
    held = current()
    if held is None:
        return None
    key = os.path.realpath(git_dir)
    if key not in held.refs:
        stamp = STAMP[0]()
        held.refs[key] = listing(git_dir, KNOWN)
        held.stamps[key] = stamp
    return held.refs[key]


def noted(git_dir: Path, changes: Mapping[str, str | None] | None) -> None:
    """Keeps the operation's refs of the repository in step with a write it made, each ref to its new commit or None
    where it was deleted, or forgets them all, with None, after a write that failed or one that may have moved any."""
    held = current()
    key = os.path.realpath(git_dir)
    if held is None or key not in held.refs:
        return
    if changes is None:
        del held.refs[key]
        held.stamps.pop(key, None)
        return
    for name, new in changes.items():
        if covered(name) and new is None:
            held.refs[key].pop(name, None)
        elif covered(name) and new is not None:
            held.refs[key][name] = new


def forget(git_dir: Path) -> None:
    """Forgets what the operation read of the repository, its refs and its configuration, as after a change of it
    that the operation cannot follow."""
    held = current()
    if held is not None:
        key = os.path.realpath(git_dir)
        held.refs.pop(key, None)
        held.stamps.pop(key, None)
        held.config.pop(key, None)


def forget_refs() -> None:
    """Forgets the refs the operation read of every repository, as a lock taken must: refs read before it are not
    what it protects, since another process may have written while this one waited for it."""
    held = current()
    if held is not None:
        held.refs.clear()
        held.stamps.clear()


def forget_written(stamp: object) -> None:
    """Rule 382: forgets the refs of every repository that the operation listed under another stamp of the writes
    than the one given, as the write lock does when it is taken: a stamp unmoved means no CoDuck process wrote since
    they were listed, and a ref moved by hand meanwhile fails the compare and swap of the write, which forgets."""
    held = current()
    if held is not None:
        for key in [key for key in held.refs if key not in held.stamps or held.stamps[key] != stamp]:
            held.refs.pop(key)
            held.stamps.pop(key, None)


def restamp(stamp: object) -> None:
    """Rule 382: gives every repository the operation listed the stamp given, as the holder of the write lock does
    after its own writes, which the listings followed."""
    held = current()
    if held is not None:
        held.stamps.update(dict.fromkeys(held.refs, stamp))


def forget_all() -> None:
    """Forgets everything the operation read of every repository, its refs and its configuration, as after git or gh
    ran as the user typed it, which may have changed any of them."""
    held = current()
    if held is not None:
        held.refs.clear()
        held.stamps.clear()
        held.config.clear()


def common_dir(cwd: Path) -> Path:
    """The shared git directory of the repo that cwd is in, rule 425, asked once a folder while a command runs."""
    found = remembered("common", cwd)
    if isinstance(found, Path):
        return found
    found = Path(text(run(["rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=cwd)).removesuffix("\n")).resolve()
    remember("common", cwd, found)
    remember("repository", found, True)
    return found


def worktree_repo(cwd: Path) -> Path | None:
    """The shared git directory of the repo whose worktree cwd is in, or None when cwd is in no worktree of a repo
    that git can read, as in a folder of no repo, a bare repo or a git directory."""
    proc = run(["rev-parse", "--is-inside-work-tree", "--path-format=absolute", "--git-common-dir"], cwd=cwd, check=False)
    inside, _, folder = text(proc).partition("\n")
    return Path(folder.removesuffix("\n")).resolve() if proc.returncode == 0 and inside == "true" else None


def current_branch(cwd: Path) -> str | None:
    """The branch checked out in cwd's worktree, or None when its HEAD is detached."""
    proc = run(["symbolic-ref", "--quiet", "HEAD"], cwd=cwd, check=False)
    if proc.returncode == 1:
        return None
    if proc.returncode != 0:
        raise GitError(proc.stderr.decode(errors="replace").strip())
    name = text(proc).removesuffix("\n")
    return name.removeprefix("refs/heads/") if name.startswith("refs/heads/") else None


def is_repository(git_dir: Path) -> bool:
    """Whether git reads a repository at the git directory, rule 425, asked once a path while a command or the server
    runs, and never where nothing is there."""
    if not os.path.lexists(git_dir):
        return False
    if remembered("repository", git_dir) is True:
        return True
    found = run(["rev-parse", "--git-dir"], git_dir=git_dir, check=False).returncode == 0
    if found:
        remember("repository", git_dir, True)
    return found


def is_bare(git_dir: Path) -> bool | None:
    """Whether the git directory is a bare repo's, or None when there is none there: no file HEAD, which every git
    directory holds. Where there is one and git cannot read it, as for a setting it cannot read, git's own words are
    raised. Rule 425: a bare repo is asked once a path while a command or the server runs."""
    if remembered("bare", git_dir) is True:
        return True
    proc = run(["rev-parse", "--is-bare-repository"], git_dir=git_dir, check=False)
    if proc.returncode == 0:
        bare = text(proc).strip() == "true"
        if bare:
            remember("bare", git_dir, True)
            remember("repository", git_dir, True)
        return bare
    if (git_dir / "HEAD").is_file():
        raise GitError(proc.stderr.decode(errors="replace").strip() or f"git rev-parse exited with {proc.returncode}")
    return None


def init_bare(path: Path) -> None:
    """Makes a bare repo in the folder, which is empty or absent, readable by its user alone, whose first branch is
    main; it takes nothing from the user's templates, so no hook of theirs arrives in it."""
    run(["init", "--quiet", "--bare", "--template=", "--shared=0600", "--initial-branch=main", "--", str(path)])


def set_config(git_dir: Path, key: str, value: str) -> None:
    """Sets the key to the value in the repo's own configuration, in place of every value it had there."""
    forget(git_dir)
    run(["config", "--local", "--replace-all", key, value], git_dir=git_dir)


def own_config(git_dir: Path, key: str) -> str | None:
    """The value the repo's own configuration gives the key, the last where it gives several, or None; no other layer
    of the configuration is read."""
    proc = run(["config", "--local", "--get", key], git_dir=git_dir, check=False)
    if proc.returncode == 1:
        return None
    if proc.returncode != 0:
        raise GitError(proc.stderr.decode(errors="replace").strip() or f"git config exited with {proc.returncode}")
    return text(proc).removesuffix("\n")


def unset_config(git_dir: Path, key: str) -> None:
    """Takes every value of the key out of the repo's own configuration, and nothing else; a key that is not there
    is no error."""
    forget(git_dir)
    proc = run(["config", "--local", "--unset-all", key], git_dir=git_dir, check=False)
    # git config ends with 5 when the key has no value to take out.
    if proc.returncode not in (0, 5):
        raise GitError(proc.stderr.decode(errors="replace").strip() or f"git config exited with {proc.returncode}")


def configured(keys: list[str], *, cwd: Path | None = None, git_dir: Path | None = None) -> list[tuple[str, str]]:
    """Every value git's configuration gives the keys, with its key, in the order git reads them, where git runs, in
    cwd or in the named git directory, from every layer but the one of a single worktree. Within an operation, rule
    425, the configuration of a git directory is read whole once, by configuration."""
    if git_dir is not None and cwd is None and current() is not None:
        wanted = set(keys)
        return [(key, value) for key, value in configuration(git_dir) if key in wanted]
    pattern = "^(" + "|".join(re.escape(key) for key in keys) + ")$"
    return config_entries(run(["config", "-z", "--show-scope", "--get-regexp", pattern], cwd=cwd, git_dir=git_dir, check=False))


def configured_by(pattern: re.Pattern[str], *, git_dir: Path) -> list[tuple[str, str]]:
    """Every value git's configuration gives a key that the whole pattern matches, as configured reads them."""
    found = configuration(git_dir) if current() is not None else config_entries(run(["config", "-z", "--show-scope", "--list"], git_dir=git_dir, check=False))
    return [(key, value) for key, value in found if pattern.fullmatch(key)]


def configuration(git_dir: Path) -> list[tuple[str, str]]:
    """Every key and value git's configuration gives in the git directory, as configured reads them, in their order;
    within an operation, rule 425, read once and kept until the operation changes the repo's own configuration."""
    held = current()
    key = os.path.realpath(git_dir)
    if held is not None and key in held.config:
        return held.config[key]
    found = config_entries(run(["config", "-z", "--show-scope", "--list"], git_dir=git_dir, check=False))
    if held is not None:
        held.config[key] = found
    return found


def config_entries(proc: subprocess.CompletedProcess[bytes]) -> list[tuple[str, str]]:
    """The keys and values git config gives with their scopes, but those of a single worktree; none where git found
    none."""
    if proc.returncode == 1:
        return []
    if proc.returncode != 0:
        raise GitError(proc.stderr.decode(errors="replace").strip() or f"git config exited with {proc.returncode}")
    fields = text(proc).split("\0")
    found = []
    for scope, entry in zip(fields[0::2], fields[1::2], strict=False):
        if scope != "worktree":
            key, _, value = entry.partition("\n")
            found.append((key, value))
    return found


def settings(keys: list[str], *, cwd: Path | None = None, git_dir: Path | None = None) -> dict[str, str]:
    """The value git's configuration gives each key that is set, read as configured reads it: of a key set more than
    once, the value git itself would take, the last one."""
    return dict(configured(keys, cwd=cwd, git_dir=git_dir))


def remotes(git_dir: Path) -> set[str]:
    """The name of each remote the repo configures, whole, as git remote lists one per line, with those of the remotes
    and branches folders, which git still reads and git remote does not list."""
    folders = [git_dir / folder for folder in ("remotes", "branches")]
    legacy = {path.name for folder in folders if folder.is_dir() for path in folder.iterdir() if path.is_file()}
    return {name for name in text(run(["remote"], git_dir=git_dir)).split("\n") if name} | legacy


def is_ref_name(name: str) -> bool:
    """Whether git takes the full name as the name of a ref."""
    return run(["check-ref-format", name], check=False).returncode == 0


def symbolic_target(git_dir: Path, ref: str) -> str | None:
    """The ref that the full ref name points at when it is a symbolic ref, followed to its end, or None."""
    proc = run(["symbolic-ref", "--quiet", ref], git_dir=git_dir, check=False)
    return text(proc).strip() if proc.returncode == 0 else None


def refs(git_dir: Path, *prefixes: str) -> dict[str, str]:
    """Every ref under the prefixes, with the object it points at; within an operation, rule 427, from the refs it
    listed once where the prefixes are under KNOWN."""
    known = known_refs(git_dir) if prefixes and all(covered(prefix) for prefix in prefixes) else None
    if known is None:
        return listing(git_dir, prefixes)
    return {name: sha for name, sha in known.items() if any(name == prefix or name.startswith(prefix if prefix.endswith("/") else f"{prefix}/") for prefix in prefixes)}


def listing(git_dir: Path, prefixes: Sequence[str]) -> dict[str, str]:
    """Every ref under the prefixes, with the object it points at, read now in one for-each-ref."""
    out = text(run(["for-each-ref", "--format=%(refname)%00%(objectname)", *prefixes], git_dir=git_dir))
    return dict(line.split("\0", 1) for line in out.split("\n") if line)


def read_anew(git_dir: Path, names: Sequence[str]) -> dict[str, str]:
    """The refs named in full that exist, with the object each points at, read now in one for-each-ref past what the
    operation read once, which then follows them, rule 427: for a write that must see what another process wrote
    meanwhile."""
    found = {name: sha for name, sha in listing(git_dir, names).items() if name in names}
    noted(git_dir, {name: found.get(name) for name in names})
    return found


def ref_commit(git_dir: Path, ref: str) -> str | None:
    """What the full ref name points at, or None when there is no such ref; no other revision syntax is read. When
    git cannot read the repo at all, as when it is gone or holds a setting git cannot read, git's error is raised.
    Within an operation, rule 427, a ref under KNOWN is read from the refs it listed once."""
    known = known_refs(git_dir) if covered(ref) else None
    if known is not None:
        return known.get(ref)
    proc = run(["show-ref", "--verify", "--hash", ref], git_dir=git_dir, check=False)
    if proc.returncode == 0:
        return text(proc).strip()
    # show-ref fails alike for a missing ref and a repo git cannot read, so the repo itself is asked.
    run(["rev-parse", "--git-dir"], git_dir=git_dir)
    return None


# Rule 426: what a batch is given, an object's full id with a path after a colon or none, so it never reads a ref.
OBJECT_NAME = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})(?::.*)?", re.DOTALL)
# A batch sends at most this many bytes of requests before it reads their answers, less than a pipe holds on any
# system, so that it never waits to write while git waits to write an answer it has not read.
CHUNK = 4096
# The batches a process keeps open at once; the one used longest ago ends when one more starts.
LIVE = 16
# Seconds a request of a batch may wait on git before the batch is stopped, read from the module at each request.
READ_SECONDS = 60
# The clock of a batch's time limit, taken once as the module loads, as subprocess takes its own, so that a test that
# replaces time.monotonic moves no limit of git's.
CLOCK = time.monotonic
# What a batch keeps of git's words, the last of them, to say why it ended.
WORDS = 1 << 16


class Died(Exception):
    """A batch's git ended, or answered what cannot be read."""


class Retired(Exception):
    """A batch that was ended for good, by the cap of LIVE or with the process's batches, which a reader asks anew."""


def identity_of(git_dir: Path) -> tuple[int, int] | None:
    """Which folder is at the path, by its device and inode, read with no git; None where there is none."""
    try:
        held = os.stat(git_dir)
    except OSError:
        return None
    return held.st_dev, held.st_ino


def packs_of(git_dir: Path) -> tuple[int, frozenset[str]]:
    """When the repository's folder of packs last changed, and the names of the packs in it, read with no git; -1 and
    none where there is no such folder."""
    folder = git_dir / "objects" / "pack"
    try:
        changed = os.stat(folder).st_mtime_ns
        names = frozenset(name for name in os.listdir(folder) if name.endswith(".pack"))
    except OSError:
        return -1, frozenset()
    return changed, names


class Batch:
    """Rule 426: one git cat-file kept open in its batch command mode for a repository, which reads objects by their
    full ids, with a path after a colon or none, and never a ref's name. Each request runs under the batch's lock, so
    that threads share it; git finds an object written after it started, loose or in a new pack, as it looks again
    for one it misses. It answers for the repository as it is: kept beside the identity of its folder and the packs
    that folder held, it is ended and started anew when the folder was replaced or a pack it may have opened is gone,
    since git keeps a pack it opened and would go on answering from it; a pack added restarts nothing. A request waits
    on git READ_SECONDS at most, after which the batch is killed and the request raises Stopped. A batch that died,
    or answered what cannot be read, is dropped and started once more for the request, and a second failure raises
    GitError with git's words. It keeps no file: git's words come through a pipe read as they come. It ends when the
    process ends, or with end, and once retired it starts no more."""

    def __init__(self, git_dir: Path) -> None:
        self.git_dir = Path(os.path.realpath(git_dir))
        self.lock = threading.Lock()
        self.proc: subprocess.Popen[bytes] | None = None
        self.identity: tuple[int, int] | None = None
        self.packs: tuple[int, frozenset[str]] = (-1, frozenset())
        self.held = bytearray()
        self.words = bytearray()
        self.deaf = False
        self.retired = False

    @property
    def pid(self) -> int | None:
        """The process id of the batch's git while it runs."""
        proc = self.proc
        return None if proc is None else proc.pid

    def contents(self, names: Sequence[str]) -> list[tuple[str, bytes] | None]:
        """The type and content of each named object, None for a name that names none."""
        return [None if found is None else (found[1], found[2]) for found in self.asked("contents", names)]

    def info(self, names: Sequence[str]) -> list[tuple[str, str] | None]:
        """The id and type of each named object, None for a name that names none."""
        return [None if found is None else (found[0], found[1]) for found in self.asked("info", names)]

    def asked(self, command: str, names: Sequence[str]) -> list[tuple[str, str, bytes] | None]:
        if any(not OBJECT_NAME.fullmatch(name) or "\0" in name for name in names):
            raise ValueError("a batch reads objects by their full ids, with a path after a colon or none, and no NUL")
        lines = [f"{command} {name}\0".encode(errors="surrogateescape") for name in names]
        with self.lock:
            seconds = READ_SECONDS
            deadline = CLOCK() + seconds
            if self.proc is not None and not self.fits():
                self.drop()
            for attempt in range(2):
                if self.retired:
                    raise Retired
                try:
                    if self.proc is None:
                        self.start()
                    return self.exchange(lines, command == "contents", deadline, seconds)
                except Died:
                    words = self.drop()
                    if attempt:
                        raise GitError(words or f"git cat-file in {self.git_dir} ended") from None
                except BaseException:
                    self.drop()
                    raise
        raise AssertionError("unreachable")

    def fits(self) -> bool:
        """Whether the batch's git still reads the repository as it is: the same folder, none of whose packs that
        it may have opened is gone. The packs are listed only when their folder changed, and a new one is taken in."""
        if identity_of(self.git_dir) != self.identity:
            return False
        try:
            changed = os.stat(self.git_dir / "objects" / "pack").st_mtime_ns
        except OSError:
            changed = -1
        if changed == self.packs[0]:
            return True
        now = packs_of(self.git_dir)
        if not self.packs[1] <= now[1]:
            return False
        self.packs = now
        return True

    def start(self) -> None:
        # Read before git starts, so that a pack gone after this was read is one the next request misses.
        self.identity, self.packs = identity_of(self.git_dir), packs_of(self.git_dir)
        try:
            self.proc = subprocess.Popen([*invocation(self.git_dir), "cat-file", "--batch-command", "-Z"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=environment_of(None))
        except FileNotFoundError as error:
            raise not_found(error, environment_of(None)) from None
        assert self.proc.stdin is not None and self.proc.stdout is not None and self.proc.stderr is not None
        for stream in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
            os.set_blocking(stream.fileno(), False)
        self.held.clear()
        self.words.clear()
        self.deaf = False
        with BATCHES_LOCK:
            STARTED.add(self)

    def exchange(self, lines: list[bytes], with_content: bool, deadline: float, seconds: float) -> list[tuple[str, str, bytes] | None]:
        found: list[tuple[str, str, bytes] | None] = []
        at = 0
        while at < len(lines):
            end, size = at + 1, len(lines[at])
            while end < len(lines) and size + len(lines[end]) <= CHUNK:
                size += len(lines[end])
                end += 1
            self.sent(b"".join(lines[at:end]), deadline, seconds)
            for _ in range(at, end):
                found.append(self.answer(with_content, deadline, seconds))
            at = end
        return found

    def sent(self, data: bytes, deadline: float, seconds: float) -> None:
        assert self.proc is not None and self.proc.stdin is not None
        view = memoryview(data)
        while view:
            self.ready(self.proc.stdin.fileno(), True, deadline, seconds)
            try:
                view = view[os.write(self.proc.stdin.fileno(), view) :]
            except BlockingIOError:
                continue
            except OSError as error:
                raise Died from error

    def answer(self, with_content: bool, deadline: float, seconds: float) -> tuple[str, str, bytes] | None:
        while (end := self.held.find(b"\0")) < 0:
            self.more(deadline, seconds)
        header = bytes(self.held[:end]).decode(errors="surrogateescape")
        del self.held[: end + 1]
        fields = header.rsplit(" ", 2)
        if len(fields) == 3 and fields[1] in OBJECT_TYPES and fields[2].isdigit():
            if not with_content:
                return fields[0], fields[1], b""
            size = int(fields[2]) + 1
            while len(self.held) < size:
                self.more(deadline, seconds)
            data = bytes(self.held[:size])
            del self.held[:size]
            if data[-1:] != b"\0":
                raise Died
            return fields[0], fields[1], data[:-1]
        # git 2.51 and later answer submodule, and earlier ones missing, for a submodule entry whose commit the repository lacks.
        if header.endswith((" missing", " ambiguous", " submodule")):
            return None
        raise Died

    def more(self, deadline: float, seconds: float) -> None:
        """Takes in what git answers next, and its words beside it, so that neither pipe fills."""
        assert self.proc is not None and self.proc.stdout is not None
        self.ready(self.proc.stdout.fileno(), False, deadline, seconds)
        try:
            data = os.read(self.proc.stdout.fileno(), 1 << 16)
        except BlockingIOError:
            return
        if not data:
            raise Died
        self.held += data

    def ready(self, fd: int, writing: bool, deadline: float, seconds: float) -> None:
        """Waits until git can take more on fd or has more on it, taking in its words meanwhile; past the deadline the
        batch is killed and Stopped raised, as for a git that did not end within its time."""
        assert self.proc is not None and self.proc.stderr is not None
        errors = self.proc.stderr.fileno()
        while True:
            left = deadline - CLOCK()
            if left <= 0:
                raise Stopped("cat-file", seconds)
            watched = ([] if self.deaf else [errors]) + ([] if writing else [fd])
            readable, writable, _ = select.select(watched, [fd] if writing else [], [], left)
            if errors in readable:
                self.heard()
            if (writing and fd in writable) or (not writing and fd in readable):
                return

    def heard(self) -> None:
        assert self.proc is not None and self.proc.stderr is not None
        try:
            data = os.read(self.proc.stderr.fileno(), 1 << 16)
        except BlockingIOError:
            return
        except OSError:
            data = b""
        if not data:
            self.deaf = True
        self.words = (self.words + data)[-WORDS:]

    def drop(self) -> str:
        """Ends the batch's git at once, as one that died, timed out or can no longer be read in step, and answers its
        words."""
        if self.proc is not None:
            if self.proc.poll() is None:
                self.proc.kill()
            self.closed(GRACE)
        words = self.words.decode(errors="replace").strip()
        self.words.clear()
        return words

    def end(self, deadline: float | None = None) -> None:
        """Rule 426: retires the batch and closes its input, so that its git ends, waits for it within GRACE and kills
        it after; a batch whose lock a stalled request holds past GRACE is killed without it, so that ending never
        waits on it."""
        self.retired = True
        until = CLOCK() + GRACE if deadline is None else deadline
        if self.lock.acquire(timeout=max(0.0, until - CLOCK())):
            try:
                if self.proc is not None and self.proc.stdin is not None:
                    closing(self.proc.stdin)
                    self.closed(max(0.0, until - CLOCK()))
                self.drop()
            finally:
                self.lock.release()
            return
        proc = self.proc
        if proc is not None:
            with contextlib.suppress(OSError):
                proc.kill()

    def closed(self, seconds: float) -> None:
        assert self.proc is not None
        try:
            self.proc.wait(seconds)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            try:
                self.proc.wait(GRACE)
            except subprocess.TimeoutExpired:
                pass
        while self.proc.stderr is not None and not self.proc.stderr.closed and not self.deaf and len(self.words) < WORDS:
            before = len(self.words)
            self.heard()
            if len(self.words) == before:
                break
        for stream in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
            if stream is not None:
                closing(stream)
        with BATCHES_LOCK:
            STARTED.discard(self)
        self.proc = None
        self.held.clear()


def closing(stream: IO[bytes]) -> None:
    with contextlib.suppress(OSError, ValueError):
        stream.close()


# The batch of each repository, by its real path, the one used last at the end, and every batch whose git runs.
BATCHES: dict[str, Batch] = {}
STARTED: set[Batch] = set()
BATCHES_LOCK = threading.Lock()


def batch(git_dir: Path) -> Batch:
    """Rule 426: the one batch of the repository in this process, started at its first read."""
    key = os.path.realpath(git_dir)
    with BATCHES_LOCK:
        found = BATCHES.pop(key, None) or Batch(Path(key))
        BATCHES[key] = found
        retired = [BATCHES.pop(name) for name in list(BATCHES)[:-LIVE]]
    for old in retired:
        old.end()
    return found


def batched[T](git_dir: Path, read: Callable[[Batch], T]) -> T:
    """What read gives of the repository's batch, asked of the batch anew where the one it got was retired meanwhile."""
    for _ in range(LIVE + 1):
        try:
            return read(batch(git_dir))
        except Retired:
            continue
    raise GitError(f"every batch of {git_dir} was ended while it was asked")


def end_batches() -> None:
    """Rule 426: retires and ends every batch of the process within GRACE in all, the input of each whose lock is free
    closed first, and one that a stalled request holds killed."""
    with BATCHES_LOCK:
        running = list(STARTED)
        BATCHES.clear()
    deadline = CLOCK() + GRACE
    for one in running:
        one.retired = True
        if one.lock.acquire(blocking=False):
            try:
                if one.proc is not None and one.proc.stdin is not None:
                    closing(one.proc.stdin)
            finally:
                one.lock.release()
    for one in running:
        one.end(deadline)


atexit.register(end_batches)


def batch_input(names: list[str]) -> bytes:
    """The names of a batch read of cat-file in its -Z mode, each ended by a NUL, the one separator of that mode, so
    that a line end stays inside its name. A name that holds a NUL is refused, never sent, since git would read it as
    two names and answer for both."""
    if any("\0" in name for name in names):
        raise GitError("a name of an object holds a NUL, which separates the names of a batch read")
    return b"".join(name.encode(errors="surrogateescape") + b"\0" for name in names)


def read_objects(git_dir: Path, names: list[str]) -> list[tuple[str, bytes] | None]:
    """The type and content of each named object, as an object id or as <commit>:<path>; None for a name that names
    no object. Names that are full ids, with a path or none, are read from the repository's batch, rule 426."""
    if not names:
        return []
    if all(OBJECT_NAME.fullmatch(name) for name in names):
        return batched(git_dir, lambda one: one.contents(names))
    out = run(["cat-file", "--batch", "-Z"], git_dir=git_dir, input=batch_input(names)).stdout
    found: list[tuple[str, bytes] | None] = []
    at = 0
    for _ in names:
        end = out.index(b"\0", at)
        header = out[at:end].decode(errors="surrogateescape").rsplit(" ", 2)
        at = end + 1
        if len(header) == 3 and header[1] in OBJECT_TYPES and header[2].isdigit():
            size = int(header[2])
            found.append((header[1], out[at : at + size]))
            at += size + 1
        else:
            found.append(None)
    return found


def object_ids(git_dir: Path, names: list[str]) -> list[tuple[str, str] | None]:
    """The id and the type of each named object, as git names one, a ref, an id or <rev>^{commit} among them, read in
    one batch without the content; None for a name that names no object. Names that are full ids, with a path or
    none, are read from the repository's batch, rule 426, and a ref's name by a git of its own."""
    if not names:
        return []
    if all(OBJECT_NAME.fullmatch(name) for name in names):
        return batched(git_dir, lambda one: one.info(names))
    out = run(["cat-file", "--batch-check=%(objectname) %(objecttype)", "-Z"], git_dir=git_dir, input=batch_input(names)).stdout
    found: list[tuple[str, str] | None] = []
    for line in out.decode(errors="surrogateescape").split("\0")[: len(names)]:
        sha, _, kind = line.partition(" ")
        found.append((sha, kind) if kind in OBJECT_TYPES else None)
    return found


def read_blobs(git_dir: Path, names: list[str]) -> list[bytes | None]:
    """The content of each named blob, as an object id or as <commit>:<path>; None for a name that is no blob."""
    return [found[1] if found is not None and found[0] == "blob" else None for found in read_objects(git_dir, names)]


def tree_entries(git_dir: Path, names: list[str]) -> list[dict[str, str] | None]:
    """The entries of each named tree, as <commit>:<path> with the commit's full id, by name with their object ids;
    None for a name that is no tree. The commit id's length is the length of the ids inside the trees."""
    return [None if entries is None else {name: sha for name, (_, sha) in entries.items()} for entries in tree_modes(git_dir, names)]


def tree_modes(git_dir: Path, names: list[str]) -> list[dict[str, tuple[str, str]] | None]:
    """The entries of each named tree, as tree_entries names them, by name with their mode, six digits as ls-tree
    writes it, and their object ids; None for a name that is no tree."""
    found: list[dict[str, tuple[str, str]] | None] = []
    for name, tree in zip(names, read_objects(git_dir, names), strict=True):
        if tree is None or tree[0] != "tree":
            found.append(None)
            continue
        size, data, entries, at = len(name.partition(":")[0]) // 2, tree[1], {}, 0
        while at < len(data):
            end = data.index(b"\0", at)
            mode, _, entry = data[at:end].partition(b" ")
            entries[entry.decode(errors="surrogateescape")] = (mode.decode().rjust(6, "0"), data[end + 1 : end + 1 + size].hex())
            at = end + 1 + size
        found.append(entries)
    return found


def commit_times(git_dir: Path, commits: list[str]) -> dict[str, int]:
    """The committer time of each named commit that exists, in seconds since the epoch."""
    found = {}
    for sha, commit in zip(commits, read_objects(git_dir, commits), strict=True):
        if commit is not None and commit[0] == "commit":
            for line in commit[1].partition(b"\n\n")[0].split(b"\n"):
                if line.startswith(b"committer "):
                    found[sha] = int(line.rsplit(b" ", 2)[1])
    return found


def kind_of(mode: str) -> str:
    """The type of the object a tree entry of the mode names, as ls-tree gives it."""
    return "tree" if mode == "040000" else "commit" if mode == "160000" else "blob"


def walked(git_dir: Path, tree: str, recursive: bool, folders: bool) -> dict[str, tuple[str, str, str]]:
    """Rule 426: what ls-tree lists of a commit's or a tree's tree, by path in its order, as each entry's mode, type
    and object id, read from the batch one depth at a time: one level, or with recursive every depth, its folders
    among them with folders."""
    root = f"{tree}:"
    trees: dict[str, dict[str, tuple[str, str]]] = {}
    asked = [root]
    while asked:
        for name, entries in zip(asked, tree_modes(git_dir, asked), strict=True):
            if entries is None:
                raise GitError(f"git cannot read the tree {name.removesuffix(':')} in {git_dir}")
            trees[name] = entries
        asked = sorted({sha for entries in trees.values() for mode, sha in entries.values() if mode == "040000"} - trees.keys()) if recursive else []
    found: dict[str, tuple[str, str, str]] = {}

    def listed_in(name: str, prefix: str) -> None:
        for entry, (mode, sha) in trees[name].items():
            kind = kind_of(mode)
            if kind != "tree" or not recursive or folders:
                found[prefix + entry] = (mode, kind, sha)
            if kind == "tree" and recursive:
                listed_in(sha, f"{prefix}{entry}/")

    listed_in(root, "")
    return found


def list_tree(git_dir: Path, commit: str) -> dict[str, str]:
    """Every file of the commit's tree, by path, as its blob id."""
    return {path: sha for path, (_, _, sha) in tree_items(git_dir, commit).items()}


def tree_entry(git_dir: Path, commit: str, path: str) -> tuple[str, str, str] | None:
    """The mode, type and object id of the exact path in the commit's tree, or None when it holds no such path."""
    if not OBJECT_NAME.fullmatch(commit):
        found = listed(git_dir, [commit, "--", path])
        return found.get(path)
    folder, _, name = path.rpartition("/")
    if not name or not walkable(path):
        return None
    (entries,) = tree_modes(git_dir, [f"{commit}:{folder}"])
    entry = None if entries is None else entries.get(name)
    return None if entry is None else (entry[0], kind_of(entry[0]), entry[1])


def walkable(path: str) -> bool:
    """Whether every segment of the path can be the name of an entry of a tree: not empty, . or .., which git would
    read as a step in a folder."""
    return all(segment not in ("", ".", "..") for segment in path.split("/"))


PLAIN_MODES = ("100644", "100755")


def files_at(git_dir: Path, commit: str | None, paths: list[str]) -> dict[str, bytes | bool | None]:
    """What the commit holds at each path: the bytes of a plain file; None where it holds nothing and a file could
    be added; False for anything else, which is a folder, a link, a submodule, a path below a file, or any path when
    there is no commit. The folders on the way are read from the batch, rule 426."""
    if commit is None or not paths:
        return dict.fromkeys(paths, False)
    if not OBJECT_NAME.fullmatch(commit):
        # A ref's name or a short id is read by a git of its own, never the batch, which then walks the tree's id.
        (found,) = object_ids(git_dir, [f"{commit}^{{tree}}"])
        if found is None:
            raise GitError(f"{commit} names no commit or tree in {git_dir}")
        commit = found[0]
    walked_paths = [path for path in paths if walkable(path)]
    folders = sorted({"/".join(path.split("/")[:depth]) for path in walked_paths for depth in range(path.count("/") + 1)})
    trees = dict(zip(folders, tree_modes(git_dir, [f"{commit}:{folder}" for folder in folders]), strict=True))
    if trees.get("", {}) is None:
        raise GitError(f"git cannot read the tree of {commit} in {git_dir}")
    entries: dict[str, tuple[str, str] | bool | None] = {}
    for path in walked_paths:
        segments = path.split("/")
        held: tuple[str, str] | bool | None = None
        for depth, segment in enumerate(segments):
            level = trees.get("/".join(segments[:depth]))
            held = None if level is None else level.get(segment)
            if held is None or depth == len(segments) - 1:
                break
            if held[0] != "040000":
                held = False
                break
        entries[path] = held
    plain = {path: held[1] for path, held in entries.items() if isinstance(held, tuple) and held[0] in PLAIN_MODES}
    contents = dict(zip(plain, read_blobs(git_dir, list(plain.values())), strict=True))
    found: dict[str, bytes | bool | None] = {}
    for path in paths:
        held = entries.get(path, False)
        if isinstance(held, tuple):
            data = contents.get(path)
            found[path] = False if data is None else data
        else:
            found[path] = held
    return found


def object_type(git_dir: Path, sha: str) -> str | None:
    """The type of the object, None where there is none; a full id is read from the batch, rule 426."""
    if OBJECT_NAME.fullmatch(sha) and ":" not in sha:
        (found,) = batched(git_dir, lambda one: one.info([sha]))
        return None if found is None else found[1]
    proc = run(["cat-file", "-t", sha], git_dir=git_dir, check=False)
    return text(proc).strip() if proc.returncode == 0 else None


def hash_blob(git_dir: Path, data: bytes) -> str:
    return text(run(["hash-object", "-w", "--stdin"], git_dir=git_dir, input=data)).strip()


def hash_blobs(git_dir: Path, contents: Sequence[bytes]) -> list[str]:
    """Rule 427: writes each content as a blob of the repository, in one git hash-object over temporary files named on
    its standard input, as it is and with no filter of the attributes, and answers their ids in the order given. The
    files stand in a folder of CoDuck's own in the git directory, removed after, so that a write needs no room but
    the repository's."""
    if not contents:
        return []
    where = Path(os.path.abspath(git_dir))
    folder = tempfile.mkdtemp(prefix="coduck-blobs-", dir=where)
    try:
        for number, data in enumerate(contents):
            with open(os.path.join(folder, str(number)), "wb") as out:
                out.write(data)
        # Named from inside the folder, so that no character of the path to the repository reaches the list of names.
        names = "".join(f"{number}\n" for number in range(len(contents))).encode()
        ids = text(run(["hash-object", "-w", "--no-filters", "--stdin-paths"], cwd=Path(folder), git_dir=where, input=names)).split()
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    if len(ids) != len(contents):
        raise GitError(f"git hash-object answered {len(ids)} ids for {len(contents)} blobs")
    return ids


def blob_id(git_dir: Path, data: bytes) -> str:
    """The id the bytes would have as a blob of the repository, which writes nothing."""
    return text(run(["hash-object", "--stdin"], git_dir=git_dir, input=data)).strip()


def blob_named(text: str, like: str | None) -> str:
    """Rule 351: the id git gives the text as a blob, reckoned without git, by SHA-256 where like, an id of the
    repository, is one of its length, else by SHA-1."""
    data = text.encode()
    reckoning = hashlib.sha256 if like is not None and len(like) == 64 else hashlib.sha1
    return reckoning(b"blob %d\0" % len(data) + data).hexdigest()


def merge_file(git_dir: Path, base: str, ours: str, theirs: str, labels: tuple[str, str, str]) -> tuple[str, int]:
    """Rules 371 and 391: ours and theirs, two texts changed from base, merged by lines in one git merge-file, with
    the labels given for ours, base and theirs on its markers: the merged text, which holds git's markers around
    each conflict, and the number of conflicts, at most 127 as git counts them. The three texts stand as files in a
    folder of CoDuck's own in the git directory, removed after, so that a merge needs no room but the repository's."""
    where = Path(os.path.abspath(git_dir))
    return merged_in(tempfile.mkdtemp(prefix="coduck-merge-", dir=where), where, base, ours, theirs, labels)


def merge_texts(base: str, ours: str, theirs: str, labels: tuple[str, str, str]) -> tuple[str, int]:
    """Rule 650: the merge of merge_file for texts that are in no repository, as those of the files of a local issue
    store of the GitHub sync: the three stand as files in a folder of their own in the system's temporary folder,
    removed after, and git looks for no repository above that folder, so that none's settings change the merge."""
    folder = tempfile.mkdtemp(prefix="coduck-merge-")
    return merged_in(folder, None, base, ours, theirs, labels, {"GIT_CEILING_DIRECTORIES": os.path.dirname(os.path.realpath(folder))})


def merged_in(folder: str, git_dir: Path | None, base: str, ours: str, theirs: str, labels: tuple[str, str, str], env: Mapping[str, str] | None = None) -> tuple[str, int]:
    """What one git merge-file makes of the three texts, written as files into the folder given, which is removed
    after: the merged text and the number of conflicts."""
    try:
        for name, data in (("ours", ours), ("base", base), ("theirs", theirs)):
            with open(os.path.join(folder, name), "wb") as out:
                out.write(data.encode())
        proc = run(["merge-file", "--stdout", "-L", labels[0], "-L", labels[1], "-L", labels[2], "ours", "base", "theirs"], cwd=Path(folder), git_dir=git_dir, env=env, check=False)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    # git exits with the number of conflicts, at most 127, and with a negative value, read as one above that, on an error.
    if not 0 <= proc.returncode <= 127:
        raise GitError(proc.stderr.decode(errors="replace").strip() or f"git merge-file exited with {proc.returncode}")
    return proc.stdout.decode(errors="replace"), proc.returncode


def write_tree(git_dir: Path, files: Mapping[str, str], mode: str = "100644") -> str:
    """A tree holding each path's blob id with the given file mode, and the folders the paths need, written as
    built_tree writes a planned level."""
    level: Level = {}
    for path, blob in files.items():
        *folders, name = path.split("/")
        place = level
        for folder in folders:
            inner = place.setdefault(folder, {})
            assert isinstance(inner, dict)
            place = inner
        place[name] = (mode, "blob", blob)
    return built_tree(git_dir, level)


def tree_text(entries: Mapping[str, tuple[str, str, str]]) -> tuple[bytes, str | None]:
    """What git mktree reads for one tree, its entries in git's order, with the id git gives that tree, reckoned from
    the length of the ids it holds, None for an empty one."""
    def order(name: str) -> bytes:
        return name.encode(errors="surrogateescape") + (b"/" if int(entries[name][0], 8) == 0o40000 else b"")

    names = sorted(entries, key=order)
    listing = "".join(f"{entries[name][0]} {entries[name][1]} {entries[name][2]}\t{name}\0" for name in names).encode(errors="surrogateescape")
    if not names:
        return listing, None
    body = b"".join(f"{int(entries[name][0], 8):o} ".encode() + name.encode(errors="surrogateescape") + b"\0" + bytes.fromhex(entries[name][2]) for name in names)
    reckoning = hashlib.sha256 if len(entries[names[0]][2]) == 64 else hashlib.sha1
    return listing, reckoning(f"tree {len(body)}\0".encode() + body).hexdigest()


def listed(git_dir: Path, args: list[str]) -> dict[str, tuple[str, str, str]]:
    """What ls-tree lists, NUL separated, by path, as each entry's mode, type and object id."""
    found = {}
    for entry in text(run(["ls-tree", "-z", "--full-tree", *args], git_dir=git_dir)).split("\0"):
        if entry:
            meta, _, path = entry.partition("\t")
            mode, kind, sha = meta.split()
            found[path] = (mode, kind, sha)
    return found


def tree_items(git_dir: Path, commit: str) -> dict[str, tuple[str, str, str]]:
    """Every entry of the commit's tree at every depth but its folders, by path, as its mode, type and object id: a
    file, a link or a submodule."""
    return walked(git_dir, commit, True, False) if OBJECT_NAME.fullmatch(commit) else listed(git_dir, ["-r", commit])


def tree_with_folders(git_dir: Path, commit: str) -> dict[str, tuple[str, str, str]]:
    """Every entry of the commit's tree at every depth, its folders among them, an empty one too, by path, as its
    mode, type and object id."""
    return walked(git_dir, commit, True, True) if OBJECT_NAME.fullmatch(commit) else listed(git_dir, ["-r", "-t", commit])


def tree_listing(git_dir: Path, tree: str) -> dict[str, tuple[str, str, str]]:
    """The entries of one level of a tree or of a commit's tree, by name, as their mode, type and object id."""
    return walked(git_dir, tree, False, False) if OBJECT_NAME.fullmatch(tree) else listed(git_dir, [tree])


def make_tree(git_dir: Path, entries: Mapping[str, tuple[str, str, str]]) -> str:
    return built_tree(git_dir, dict(entries))


NOT_PLAIN = {"120000": "a link", "160000": "a submodule", "040000": "a folder"}


def tree_with(git_dir: Path, commit: str | None, files: Mapping[str, str]) -> str:
    """The commit's tree, or an empty one without a commit, in which each path holds the blob given for it, at any
    depth, with the folders it needs. Every other entry stays as it is, a link, a submodule or a folder with all it
    holds, and so does the mode of a plain file that is replaced; a new file is a plain one, not executable. Raises
    ValueError, writing nothing, for a path with a folder on the way that is no folder and for one that holds
    anything but a plain file."""
    both = sorted(path for path in files if any(other.startswith(f"{path}/") for other in files))
    if both:
        raise ValueError(f"{both[0]} is not written: it is given as a file and as a folder")
    wanted: Wanted = {}
    for path, blob in files.items():
        *folders, name = path.split("/")
        place = wanted
        for folder in folders:
            inner = place.setdefault(folder, {})
            assert isinstance(inner, dict)
            place = inner
        place[name] = blob
    return built_tree(git_dir, planned_level(git_dir, tree_listing(git_dir, commit) if commit else {}, wanted, ""))


type Level = dict[str, tuple[str, str, str] | Level]
type Wanted = dict[str, str | Wanted]


def planned_level(git_dir: Path, held: Mapping[str, tuple[str, str, str]], wanted: Wanted, prefix: str) -> Level:
    """One level of a tree as tree_with makes it, read and checked whole before anything is written: each entry held,
    with the blobs wanted in their place and, for each folder wanted, its own level planned the same way."""
    level: Level = dict(held)
    for name, want in wanted.items():
        here = prefix + name
        if isinstance(want, dict):
            if name in held and held[name][1] != "tree":
                raise ValueError(f"{first_path(want, here)} is not written: {here} is no folder")
            level[name] = planned_level(git_dir, tree_listing(git_dir, held[name][2]) if name in held else {}, want, here + "/")
        else:
            mode = held[name][0] if name in held else "100644"
            if mode not in PLAIN_MODES:
                raise ValueError(f"{here} is not written: it is {NOT_PLAIN.get(mode, f'an entry of mode {mode}')}, not a plain file")
            level[name] = (mode, "blob", want)
    return level


def first_path(wanted: Wanted, here: str) -> str:
    """The first path in the order of names that the folders wanted below here lead to."""
    name = min(wanted)
    inside = wanted[name]
    return first_path(inside, f"{here}/{name}") if isinstance(inside, dict) else f"{here}/{name}"


def built_tree(git_dir: Path, level: Level) -> str:
    """Rule 427: the tree of a planned level, written with every folder planned below it in one git mktree in its
    batch mode, each folder before the tree that holds it. The id of each is reckoned first, so that a tree can name
    the folders below it before git has answered, and git's answer must be that id."""
    listings: list[bytes] = []
    reckoned: list[str | None] = []

    def made(planned: Level) -> str | None:
        entries: dict[str, tuple[str, str, str]] = {}
        for name, entry in planned.items():
            inner = entry if isinstance(entry, tuple) else made(entry)
            if inner is None:
                raise ValueError(f"{name} is not written: a folder holds at least one entry")
            entries[name] = inner if isinstance(inner, tuple) else ("040000", "tree", inner)
        listing, sha = tree_text(entries)
        listings.append(listing)
        reckoned.append(sha)
        return sha

    made(level)
    given = text(run(["mktree", "-z", "--batch"], git_dir=git_dir, input=b"".join(listing + b"\0" for listing in listings))).split()
    if len(given) != len(listings) or any(sha is not None and sha != found for sha, found in zip(reckoned, given, strict=False)):
        raise GitError(f"git mktree answered {' '.join(given)} for the trees reckoned as {' '.join(map(str, reckoned))}")
    return given[-1]


def commit_tree(git_dir: Path, tree: str, parents: list[str], message: str, name: str, author: str | None = None, when: int | None = None, dates: tuple[str, str] | None = None) -> str:
    """A commit whose committer is the screen name, with an empty email, and whose author is the author given, else
    the same name, with an empty email, at the time when gives in seconds since the epoch, else now: an issue brought
    in from elsewhere keeps the name and the date it had. With dates, the author's and the committer's date as
    commit_dates gives them, so that a commit made again of the same tree, parents and message is the same commit."""
    args = ["commit-tree", tree]
    for parent in parents:
        args += ["-p", parent]
    identity = {"GIT_AUTHOR_NAME": name if author is None else author, "GIT_AUTHOR_EMAIL": "", "GIT_COMMITTER_NAME": name, "GIT_COMMITTER_EMAIL": ""}
    if when is not None:
        identity["GIT_AUTHOR_DATE"] = f"@{when} +0000"
    if dates is not None:
        identity["GIT_AUTHOR_DATE"], identity["GIT_COMMITTER_DATE"] = (f"@{date}" for date in dates)
    return text(run(args, git_dir=git_dir, input=message.encode(), env=identity)).strip()


def commit_dates(git_dir: Path, commits: list[str]) -> dict[str, tuple[str, str]]:
    """The author's and the committer's date of each commit, each as its seconds since the epoch and its offset from
    UTC, as git stores them."""
    if not commits:
        return {}
    out = text(run(["rev-list", "--no-walk", "--no-commit-header", "--date=raw", "--format=%H%x00%ad%x00%cd", *commits], git_dir=git_dir))
    return {sha: (authored, committed) for sha, authored, committed in (line.split("\0") for line in out.split("\n") if line)}


def committer_seconds(date: str) -> int:
    """Rule 358: the seconds since the epoch git gives a commit's committer date where GIT_COMMITTER_DATE is the date
    given, read by git itself as a commit reads it; raises git's words where git takes it for no date."""
    out = text(run(["var", "GIT_COMMITTER_IDENT"], env={"GIT_COMMITTER_NAME": "coduck", "GIT_COMMITTER_EMAIL": "", "GIT_COMMITTER_DATE": date}))
    return int(out.split()[-2])


def update_ref(git_dir: Path, ref: str, new: str, old: str | None) -> None:
    """Points ref itself, never a ref it names, at new only while it still points at old, or while it does not exist when old is None."""
    above = standing(git_dir, [ref])
    try:
        run(["update-ref", "--no-deref", ref, new, old or ""], git_dir=git_dir)
    except GitError:
        noted(git_dir, None)
        raise
    noted(git_dir, {ref: new})
    settled(git_dir, [ref], above=above)


class NotDurable(OSError):
    """Rule 381: a folder of a ref git moved that could not be made durable: the step that moved it fails before its
    mark, its ref already moved, and the next holder of the write lock finishes it."""


def standing(git_dir: Path, names: Sequence[str]) -> dict[str, Path]:
    """For each ref about to move, the nearest folder on its way that exists already, which takes the entry of the
    first folder git makes for it, so that the folders git makes are made durable up to there."""
    found = {}
    for name in names:
        here = git_dir / name.rpartition("/")[0]
        while here != git_dir and not here.is_dir():
            here = here.parent
        found[name] = here
    return found


def settled(git_dir: Path, names: Sequence[str], deleted: bool = False, above: Mapping[str, Path] | None = None, upward: bool = False) -> None:
    """Rule 381: makes durable the folder of each loose ref git moved, each folder git made on its way, up to the
    one that stood already (above), or every folder up to the git directory (upward), and after a delete the git
    directory too, where git rewrites packed-refs, so that the renames by which git put each file into place survive
    a loss of power; git itself synced the files. A folder that is gone, as the folder of a deleted ref, is passed
    over; one that cannot be made durable fails the step with NotDurable."""
    folders: list[Path] = [git_dir] if deleted else []
    for name in names:
        here = git_dir / name.rpartition("/")[0]
        top = git_dir if upward else (above or {}).get(name, here)
        folders.append(here)
        while here != top and here != git_dir:
            here = here.parent
            folders.append(here)
    for folder in dict.fromkeys(folders):
        try:
            handle = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        except FileNotFoundError:
            continue
        except OSError as error:
            raise NotDurable(f"the folder {folder} of a ref git moved could not be made durable: {error.strerror or error}; the write stands in the log of actions, and the next command finishes it") from None
        try:
            os.fsync(handle)
        except OSError as error:
            raise NotDurable(f"the folder {folder} of a ref git moved could not be made durable: {error.strerror or error}; the write stands in the log of actions, and the next command finishes it") from None
        finally:
            os.close(handle)


def transaction(git_dir: Path, lines: list[str]) -> None:
    """Changes refs in one transaction, all of them or none: each line is create REF NEW, which needs REF not to
    exist, update REF NEW OLD, delete REF OLD or verify REF OLD, which each need REF to hold OLD. No ref is followed
    to a ref it names, so a symbolic ref is changed itself."""
    script = "start\n" + "".join(f"{line}\n" for line in lines) + "prepare\ncommit\n"
    above = standing(git_dir, [line.split(" ")[1] for line in lines if line.split(" ")[0] in ("create", "update")])
    try:
        run(["update-ref", "--no-deref", "--stdin"], git_dir=git_dir, input=script.encode(errors="surrogateescape"))
    except GitError:
        noted(git_dir, None)
        raise
    changes: dict[str, str | None] = {}
    for line in lines:
        verb, name, *values = line.split(" ")
        if verb in ("create", "update"):
            changes[name] = values[0]
        elif verb == "delete":
            changes[name] = None
    noted(git_dir, changes)
    settled(git_dir, list(changes), deleted=None in changes.values(), above=above)


def move_refs(git_dir: Path, moves: list[tuple[str, str, str, str]]) -> None:
    """For each move, a ref, the commit it holds, a new name and a commit: makes the new name, which must not exist,
    point at that commit, and deletes the ref while it still holds what was given. All of them or none, in one
    transaction, so that what each ref held is under one of its two names whatever happens between."""
    transaction(git_dir, [line for ref, old, to, new in moves for line in (f"create {to} {new}", f"delete {ref} {old}")])


def fetch_objects(store: Path, source: Path, refs: list[str]) -> None:
    """Fetches into the store, from the repository at the path source, the objects that the refs of source reach,
    and stores no ref and no FETCH_HEAD, follows no tag, recurses into no submodule and runs no maintenance after.
    Pruning is off by its option, so that a user's fetch.prune deletes nothing. Refuses to run without refs, since git
    would then fetch what the source's HEAD names."""
    if not refs:
        raise ValueError("git fetch runs only with the refs to fetch named")
    run([*FETCHING, "--", str(source), *refs], git_dir=store)


def fetch_refs(git_dir: Path, repository: str, refspecs: list[str], *, timeout: float | None = None, stop: threading.Event | None = None) -> None:
    """Fetches from the repository, a remote's name or a URL, by the refspecs given on the command line alone, with
    the options of fetch_objects, so that no setting is written and no refspec of the configuration maps a ref
    anywhere; refuses to run without refspecs, since git would then fetch what the configuration says. With a timeout
    or stop, the fetch runs as run runs a command with a time limit."""
    if not refspecs:
        raise ValueError("git fetch runs only with the refspecs to fetch named")
    noted(git_dir, None)
    run([*FETCHING, "--refmap=", "--", repository, *refspecs], git_dir=git_dir, timeout=timeout, stop=stop)


def bundle(git_dir: Path, file: Path, refs: list[str]) -> None:
    """Writes a bundle of the refs and every object they reach to file, which git replaces whole through a lock file.

    The refs go on standard input, where git reads them as refs only, so a worktree file named like one cannot make
    them ambiguous.
    """
    run(["bundle", "create", "--quiet", str(file), "--stdin"], git_dir=git_dir, input="".join(f"{ref}\n" for ref in refs).encode(errors="surrogateescape"))


def push(git_dir: Path, repository: str, updates: Mapping[str, str], *, timeout: float | None = None, stop: threading.Event | None = None) -> dict[str, tuple[str, str]]:
    """Pushes each commit to the full ref name given for it in the repository at the URL or path, and says what
    became of each ref by git's flag and summary: * new, a space fast forwarded, = up to date, ! refused. None of the
    refspecs forces or deletes, no tag follows the commits and no submodule is pushed, whatever the configuration
    says. Raises when git fails other than by refusing refs, as when the repository cannot be reached, and when it
    reports nothing of a ref; refuses to run without refs, since git would then push what the configuration says.
    With a timeout or stop, the push runs as run runs a command with a time limit."""
    if not updates:
        raise ValueError("git push runs only with the refs to send named")
    refspecs = [f"{sha}:{name}" for name, sha in updates.items()]
    args = ["push", "--porcelain", "--no-follow-tags", "--recurse-submodules=no", "--", repository, *refspecs]
    proc = run(args, git_dir=git_dir, check=False, timeout=timeout, stop=stop)
    found = {}
    for line in text(proc).split("\n"):
        fields = line.split("\t")
        if len(fields) == 3:
            found[fields[1].partition(":")[2]] = (fields[0], fields[2])
    if proc.returncode != 0 and not any(flag == "!" for flag, _ in found.values()):
        raise GitError(proc.stderr.decode(errors="replace").strip() or f"git push exited with {proc.returncode}")
    unreported = [name for name in updates if name not in found]
    if unreported:
        raise GitError(f"git push reported nothing of {', '.join(unreported)}")
    return found


def ls_remote(repository: str, timeout: float, stop: threading.Event | None = None) -> None:
    """Asks the repository at the URL or path for its refs, as a test that git can reach it, within the timeout and
    until stop is set; raises git's words when it cannot."""
    run(["ls-remote", "--", repository], timeout=timeout, stop=stop)


def root_commit(git_dir: Path, commit: str) -> str:
    """The first commit of a chain whose commits each have one parent."""
    return text(run(["rev-list", "--max-parents=0", commit], git_dir=git_dir)).split("\n")[0]


def line_of(git_dir: Path, tip: str, stop: str | None = None, count: int | None = None) -> list[tuple[str, list[str], str]]:
    """The commits of tip that stop does not reach, newest first and at most count of them where count is given, each
    as its id, its parents and its whole message."""
    if count == 0:
        return []
    limit = [] if count is None else [f"--max-count={count}"]
    # A message holds no NUL, so two of them end each commit's entry, whatever lines the message has.
    out = text(run(["rev-list", "--no-commit-header", "--format=%H%x00%P%x00%B%x00%x00", *limit, tip, *([f"^{stop}"] if stop else [])], git_dir=git_dir))
    return [(sha, parents.split(), message) for sha, parents, message in (entry.removeprefix("\n").split("\0", 2) for entry in out.split("\0\0\n")[:-1])]


def authored(git_dir: Path, head: str, start: str | None = None) -> list[tuple[str, str, str]]:
    """The commits after start up to head, or all of head's when start is None, oldest first, as (id, author's
    name, whole message)."""
    span = head if start is None else f"{start}..{head}"
    # A message holds no NUL, so two of them end each commit's entry, whatever lines the message has.
    out = text(run(["rev-list", "--reverse", "--no-commit-header", "--format=%H%x00%an%x00%B%x00%x00", span], git_dir=git_dir))
    return [(sha, author, message) for sha, author, message in (entry.split("\0", 2) for entry in out.split("\0\0\n")[:-1])]


def chains(git_dir: Path, tips: list[str]) -> dict[str, tuple[str | None, str, int, str]]:
    """Each commit reachable from the tips, whose commits have one parent at most, as review ref commits do: its
    parent, its author's name, its committer time in seconds since the epoch, and its whole message."""
    if not tips:
        return {}
    # A message holds no NUL, so two of them end each commit's entry, whatever lines the message has.
    out = text(run(["rev-list", "--no-commit-header", "--format=%H%x00%P%x00%an%x00%ct%x00%B%x00%x00", *tips], git_dir=git_dir))
    found = {}
    for entry in out.split("\0\0\n")[:-1]:
        sha, parent, author, at, message = entry.split("\0", 4)
        found[sha] = (parent or None, author, int(at), message)
    return found


def commit_stamps(git_dir: Path, tips: list[str]) -> dict[str, tuple[str, int, str]]:
    """Each of the commits given, and none of their parents: its author's name, its author time in seconds since the
    epoch, and its whole message."""
    if not tips:
        return {}
    # A message holds no NUL, so two of them end each commit's entry, whatever lines the message has.
    out = text(run(["rev-list", "--no-walk", "--no-commit-header", "--format=%H%x00%an%x00%at%x00%B%x00%x00", *tips], git_dir=git_dir))
    found = {}
    for entry in out.split("\0\0\n")[:-1]:
        sha, author, at, message = entry.split("\0", 3)
        found[sha] = (author, int(at), message)
    return found


STATUS = re.compile("[A-Z]")


def file_log(git_dir: Path, commit: str, folders: list[str]) -> list[tuple[str, str, int, str, list[tuple[str, str]]]]:
    """Each commit of the commit's whole history that changes a path in the folders, merges left out, newest first
    and never a parent before its children: its id, its author's name, its author time in seconds since the epoch,
    its whole message as it was written, and each path it changes there as (status letter, path) against its parent,
    with no rename detection; a first commit adds every path it holds."""
    return name_status_log(git_dir, ["--no-merges", "--full-history", "--date-order"], commit, folders)


def line_log(git_dir: Path, commit: str, folders: list[str], start: str | None = None) -> list[tuple[str, str, int, str, list[tuple[str, str]]]]:
    """Each commit of the commit's line of first parents, or of the part of it that start does not reach, that changes
    a path in the folders, or any path without folders, newest first, in the form of file_log: a merge among them by
    what it changes against its first parent, so that what it brought in shows once, as its own change, and the
    commits of the line it merged show not at all."""
    return name_status_log(git_dir, ["--first-parent", "--diff-merges=first-parent"], commit if start is None else f"{start}..{commit}", folders)


def name_status_log(git_dir: Path, walk: list[str], span: str, folders: list[str]) -> list[tuple[str, str, int, str, list[tuple[str, str]]]]:
    """The commits of the span that git log walks with the options of walk, each with the paths in the folders it
    changes, as file_log gives them."""
    # A user's own settings could hide what a first commit adds, or put the check of a signed commit into the output.
    pinned = ["-c", "log.showRoot=true", "-c", "log.showSignature=false"]
    args = [*pinned, "log", "-z", *walk, "--no-renames", "--name-status", "--format=%H%x00%an%x00%at%x00%B", span, "--", *folders]
    fields = text(run(args, git_dir=git_dir)).split("\0")
    found = []
    at = 0
    # With -z each commit's line ends in a NUL and its first status starts on a new line; a path follows each status.
    while at + 3 < len(fields):
        sha, author, when, message = fields[at].removeprefix("\n"), fields[at + 1], int(fields[at + 2]), fields[at + 3]
        at += 4
        changes = []
        while at + 1 < len(fields) and STATUS.fullmatch(fields[at].removeprefix("\n")):
            changes.append((fields[at].removeprefix("\n"), fields[at + 1]))
            at += 2
        found.append((sha, author, when, message, changes))
    return found


def messages(git_dir: Path, tip: str) -> list[str]:
    """The whole message of each commit of the chain that ends at tip, newest first, as it was written."""
    out = text(run(["rev-list", "--no-commit-header", "--format=%B%x00", tip], git_dir=git_dir))
    return [entry.removeprefix("\n") for entry in out.split("\0")[:-1]]


def committer_times(git_dir: Path, start: str, head: str) -> list[int]:
    """The committer time of each commit after start up to head, in seconds since the epoch."""
    out = text(run(["rev-list", "--no-commit-header", "--format=%ct", f"{start}..{head}"], git_dir=git_dir))
    return [int(line) for line in out.split("\n") if line]


def unseen(git_dir: Path, start: str, head: str, seen: str | None) -> set[str]:
    """The commits after start up to head that the commit seen does not reach, or all of them without seen."""
    out = text(run(["rev-list", head, f"^{start}", *([f"^{seen}"] if seen else [])], git_dir=git_dir))
    return set(out.split())


def merge_base(git_dir: Path, one: str, other: str) -> str | None:
    proc = run(["merge-base", one, other], git_dir=git_dir, check=False)
    return text(proc).strip() if proc.returncode == 0 else None


def is_ancestor(git_dir: Path, ancestor: str, descendant: str) -> bool:
    """Whether ancestor is descendant or one of its ancestors."""
    return run(["merge-base", "--is-ancestor", ancestor, descendant], git_dir=git_dir, check=False).returncode == 0


def commits(git_dir: Path, start: str, head: str) -> list[tuple[str, str, str, str]]:
    """The commits after start up to head, oldest first, as (id, subject, author, author date)."""
    out = text(run(["rev-list", "--reverse", "--no-commit-header", "--format=%H%x00%s%x00%an%x00%aI", f"{start}..{head}"], git_dir=git_dir))
    found = []
    for line in out.split("\n"):
        if not line:
            continue
        sha, subject, author, at = line.split("\0")
        found.append((sha, subject, author, at))
    return found


def pathspec(path: str | None) -> list[str]:
    return [] if path is None else ["--", path]


def changed_paths(git_dir: Path, old: str | None, new: str, path: str | None = None) -> list[tuple[str, str]]:
    """The paths that differ between two commits, or that new adds when old is None and new is a first commit, as
    (status letter, path), with no rename detection."""
    sides = [old, new] if old is not None else ["--root", "--no-commit-id", new]
    fields = text(run(["diff-tree", "-r", "-z", "--no-renames", MYERS, "--name-status", *sides, *pathspec(path)], git_dir=git_dir)).split("\0")
    return [(fields[i], fields[i + 1]) for i in range(0, len(fields) - 1, 2)]


def patch_sections(git_dir: Path, old: str, new: str, path: str | None = None) -> list[str]:
    """Git's text diff between two commits, one section per file and two for a file whose type changed, in the
    order of changed_paths."""
    args = ["diff-tree", "-p", "-r", "--no-renames", "--no-color", "--text", MYERS, "--src-prefix=a/", "--dst-prefix=b/", "-U0", old, new, *pathspec(path)]
    sections: list[str] = []
    for line in run(args, git_dir=git_dir).stdout.decode(errors="replace").split("\n"):
        if line.startswith("diff --git ") or not sections:
            sections.append("")
        sections[-1] += line + "\n"
    return sections


def patch(git_dir: Path, old: str, new: str, path: str, context: int = 3, headings: bool = False) -> str:
    """Git's line diff of one path between two commits, with the given lines of context.

    It is a text diff whatever the repo's attributes or the file's bytes say, so that a file git would call binary
    still shows which of its lines changed. With headings, git heads each change by its own rules for the file's
    language, which the attributes file CoDuck ships assigns by extension in place of the user's own attributes
    file, after the repo's attributes: they change the text after each @@ and nothing else. That diff runs from
    inside the git directory, where git takes no folder for the repo's top, so that a .gitattributes in the folder
    the server runs in plays no part.
    """
    rules = ["-c", f"core.attributesFile={ATTRIBUTES}"] if headings else []
    args = [*rules, "diff-tree", "-p", "-r", "--no-renames", "--no-color", "--text", MYERS, "--src-prefix=a/", "--dst-prefix=b/", f"-U{context}", old, new, *pathspec(path)]
    # A relative git directory would be looked up again from inside itself.
    there = git_dir.resolve() if headings else git_dir
    proc = run(args, git_dir=there, cwd=there if headings else None)
    return proc.stdout.decode(errors="replace")


def blob_patch(git_dir: Path, old: str, new: str) -> str:
    """Rule 353: git's line diff from one blob to another, with no lines of context, a text diff whatever their bytes
    say, in the form of patch, so that a thread on a text follows its lines from the text it was written on."""
    args = ["diff", "--no-ext-diff", "--no-textconv", "--no-color", "--text", MYERS, "--inter-hunk-context=0", "--src-prefix=a/", "--dst-prefix=b/", "-U0", old, new]
    return run(args, git_dir=git_dir).stdout.decode(errors="replace")


def path_blobs(git_dir: Path, commit: str, path: str) -> set[str]:
    """Rule 353: every blob the path held along the commit's whole history, from one log of the path, merges by what
    they hold against each parent; no rename is followed, whatever the user's log.follow says."""
    args = ["-c", "log.follow=false", "log", "--no-show-signature", "--format=", "--raw", "--no-abbrev", "--no-renames", "--full-history", "-m", commit, *pathspec(path)]
    found = set()
    for line in text(run(args, git_dir=git_dir)).split("\n"):
        fields = line[1:].partition("\t")[0].split(" ") if line.startswith(":") else []
        if len(fields) >= 4 and fields[3].strip("0"):
            found.add(fields[3])
    return found


def edit_patch(git_dir: Path, path: str, mode: str, old_blob: str | None, new_blob: str | None) -> bytes:
    """A patch that turns the path's old blob into its new one, applicable to any tree holding the old blob there;
    an old blob of None adds the file and a new one of None removes it.

    It names full blob ids so that git's three way fallback finds the old blob, and it is a text patch whatever
    the repo's attributes say.
    """
    old, new = (write_tree(git_dir, {} if blob is None else {path: blob}, mode) for blob in (old_blob, new_blob))
    args = ["diff-tree", "-p", "-r", "--no-renames", "--no-color", "--full-index", "--text", MYERS, "--src-prefix=a/", "--dst-prefix=b/", "-U3", old, new, *pathspec(path)]
    return run(args, git_dir=git_dir).stdout



def worktree_of(git_dir: Path, branch: str) -> Path | None:
    """The folder of the worktree that has the local branch checked out, by its short name, or None when none has or
    the folder git names for it is gone."""
    out = text(run(["worktree", "list", "--porcelain", "-z"], git_dir=git_dir))
    for entry in out.split("\0\0"):
        fields = dict(line.partition(" ")[::2] for line in entry.split("\0") if line)
        if fields.get("branch") == f"refs/heads/{branch}" and "worktree" in fields and Path(fields["worktree"]).is_dir():
            return Path(fields["worktree"])
    return None


@dataclass(frozen=True)
class Worktree:
    """A worktree as git worktree list names it: its folder, the commit its HEAD is at, None before the first commit
    of its branch, and the short name of its branch, None where its HEAD is detached or it is a bare repo's folder."""

    path: Path
    head: str | None
    branch: str | None


def worktrees(git_dir: Path) -> list[Worktree]:
    """Rule 444: every worktree of the repo, in git's order, read from git worktree list in its porcelain form."""
    out = text(run(["worktree", "list", "--porcelain", "-z"], git_dir=git_dir))
    found = []
    for entry in out.split("\0\0"):
        fields = dict(line.partition(" ")[::2] for line in entry.split("\0") if line)
        if "worktree" in fields:
            head, branch = fields.get("HEAD", ""), fields.get("branch", "")
            # git names the head of a branch with no commit yet by an id of zeros.
            found.append(Worktree(Path(fields["worktree"]), head if head.strip("0") else None, branch.removeprefix("refs/heads/") if branch.startswith("refs/heads/") else None))
    return found


def own_repository(folder: Path) -> Path | None:
    """Rule 447: the shared git directory, resolved, of the repository whose top folder is the folder and whose git
    directory is its own, its main worktree's; None where the folder is no such top, as a folder inside another
    repository, a linked worktree of one, or a folder of no repository."""
    proc = run(["rev-parse", "--path-format=absolute", "--show-toplevel", "--absolute-git-dir", "--git-common-dir"], cwd=folder, check=False)
    found = text(proc).split("\n")
    if proc.returncode != 0 or len(found) < 3:
        return None
    top, own, common = (Path(line).resolve() for line in found[:3])
    return common if top == folder.resolve() and own == common else None


def passed(args: list[str], cwd: Path) -> int:
    """Rules 443 and 468: git with the arguments as the user typed them, run in cwd as the user's own git runs, for
    the wrapper commands alone: with none of the options of run, the whole environment, this process's standard
    input, output and error, the repo's hooks and no time limit, waited for as waited waits. What the operation read
    of any repository is forgotten after, since git may have changed any of it."""
    sys.stdout.flush()
    sys.stderr.flush()
    try:
        proc = subprocess.Popen(["git", *args], cwd=cwd)
    except FileNotFoundError as error:
        raise not_found(error, os.environ) from None
    try:
        return waited(proc)
    finally:
        forget_all()


def clone_passed(url: str, folder: str | None, cwd: Path) -> int:
    """Rule 446: git clone of the URL, into the folder where one is given, run as passed runs git, both after git's
    end of options marker, so that neither is read as an option."""
    return passed(["clone", "--", url, *([] if folder is None else [folder])], cwd)


def waited(proc: subprocess.Popen) -> int:
    """The exit code of a process that shares this one's terminal, waited for until it ends, also through an
    interrupt, which the terminal sends to both: 128 and the number of the signal that ended it, and 130 once an
    interrupt reached this process meanwhile, so that nothing is made after it whatever the process answered."""
    interrupted = False
    while True:
        try:
            code = proc.wait()
        except KeyboardInterrupt:
            interrupted = True
            continue
        return 130 if interrupted else code if code >= 0 else 128 - code


def toplevel(cwd: Path) -> Path:
    """The top folder of the worktree that cwd is in."""
    return Path(text(run(["rev-parse", "--show-toplevel"], cwd=cwd)).removesuffix("\n"))


def tracked(worktree: Path, path: str) -> bool:
    """Whether the worktree's index holds a file at exactly the path."""
    return path in text(run(["ls-files", "-z", *pathspec(path)], cwd=worktree)).split("\0")


def has_tracked_changes(worktree: Path) -> bool:
    """Whether the worktree or its index differs from its HEAD in a file git tracks; untracked files do not count."""
    return bool(run(["status", "--porcelain=v1", "-z", "--untracked-files=no"], cwd=worktree).stdout)


def apply_three_way(worktree: Path, patch: bytes) -> subprocess.CompletedProcess[bytes]:
    """Applies the patch to the worktree and its index, merging with the blob the patch names as its old side when
    it does not apply as it is, and leaving conflict markers where the merge clashes; whitespace is taken as it is."""
    return run(
        ["-c", "apply.whitespace=nowarn", "-c", "apply.ignoreWhitespace=no", "apply", "--3way", "--whitespace=nowarn"],
        cwd=worktree,
        input=patch,
        check=False,
    )


def has_unmerged(worktree: Path) -> bool:
    return bool(run(["ls-files", "--unmerged", "-z"], cwd=worktree).stdout)


# The files and folders git keeps in a worktree's git directory while a merge, cherry pick, revert, rebase or a
# sequence of them waits to be finished.
OPERATIONS = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply", "sequencer")


def operation_in_progress(worktree: Path) -> str | None:
    """The name of what git keeps for an operation in progress in the worktree, or None when there is none."""
    own = Path(text(run(["rev-parse", "--absolute-git-dir"], cwd=worktree)).removesuffix("\n"))
    return next((name for name in OPERATIONS if (own / name).exists()), None)
