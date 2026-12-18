"""What every module of CoDuck shares: the refusals, the state folder of the machine, the state repositories in it
with the current one and the folder of each, the settings, read in the current one alone, the screen names and the
writer with its side, times, the version of the package, the tries of a compare and swap, and the trailers of a
commit's message."""

from __future__ import annotations

import json
import os
import random
import re
import secrets
import time
import tomllib
from collections.abc import Generator, Mapping, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cache
from importlib import metadata
from pathlib import Path

from coduck import git

WEBUSER = "coduck.webuser"
CLIUSER = "coduck.cliuser"
DEFAULT_CLIUSER = "agent"
# What git drops from either end of a name it stores as a commit's author or committer, as git 2.50 does: control
# characters, the space and ,:;"'\ besides < and >, which it drops anywhere.
TRIMMED = "".join(map(chr, range(1, 33))) + ",:;\"'\\<>"
ATTEMPTS = 50
COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
SCREEN_NAME = re.compile(f"(?![{re.escape(TRIMMED)}])[^\n\r<>]+(?<![{re.escape(TRIMMED)}])")
# The action id that names a write and the commit it becomes, rules 351 and 380.
ACTION_ID = re.compile(r"[0-9a-f]{32}")
# A version of a ref, rule 352: the action id of its newest commit, or the commit's id where it carries none.
VERSION = re.compile(r"[0-9a-f]{32}|[0-9a-f]{40}|[0-9a-f]{64}")
# Each trailer review.commit_change and state.message write, and the one form of its value that is read back.
TRAILERS = {"Head": COMMIT, "Merge-Base": COMMIT, "Action": ACTION_ID, "Role": re.compile("reviewer|agent"), "Through": SCREEN_NAME, "Coduck": re.compile(r"\S+")}
REVIEWER = "reviewer"
AGENT = "agent"
CONTROL = re.compile(r"[\x00-\x1f\x7f]")
# The signal of a change, rule 422, in the state repository's folder beside its state.git.
SIGNAL = "changed"
SIGNAL_FORM = re.compile(r"[0-9a-f]{16}")
# Rules 405 to 407: the file of the machine that names the current state repository, the folder that holds every
# state repository but default, which is the state folder itself, and the form of a name.
CURRENT = "current"
# Rule 405: what configures the program on this machine, apart from the data: config.toml in coduck's folder of
# $XDG_CONFIG_HOME, else of ~/.config, and the variable that names the state folder for one process.
CONFIG_FILE = "config.toml"
STATE_HOME = "CODUCK_STATE_HOME"
REPOSITORIES = "repositories"
DEFAULT_REPOSITORY = "default"
REPOSITORY_NAME = re.compile(r"(?=[a-z0-9-]{1,40}\Z)[a-z0-9]+(?:-[a-z0-9]+)*")


class Refused(Exception):
    """A command or request that CoDuck refuses; the message says why."""


class NotFound(Refused):
    """A repo, review, thread, draft or file that does not exist."""


class Malformed(Refused):
    """A request whose content is not what its action takes."""


@dataclass(frozen=True)
class Names:
    """The screen names of the settings: the web user, whom the server writes as, or None when neither
    coduck.webuser nor user.name is set, and the command user, whom a command writes as when -n gives no name."""

    web: str | None
    cli: str


def screen_name(setting: str, name: str) -> str:
    """The name, which must be one line that git stores as a commit's author exactly as given, since wait tells the
    caller's own commits by it."""
    if not SCREEN_NAME.fullmatch(name):
        raise Refused(f"{setting} must be one line that git stores as given: not empty, no < or >, and no white space, control character or one of ,:;\"'\\ at either end: {name!r}")
    return name


@dataclass(frozen=True)
class Writer:
    """Who writes to a review: the screen name, and the side, the reviewer's for the server and an agent's for a
    command, which the write records; a migration writes for neither side. A command that posts a message for the
    reviewer writes as the reviewer, through the name it runs under, which the write records too, rule 59."""

    name: str
    role: str | None
    through: str | None = None


def caller_name(names: Names, given: str | None) -> str:
    """The name a command writes under and counts as its caller's: the one -n gives, a screen name that is not the
    web user's in any case, or else the command user."""
    if given is None:
        return names.cli
    screen_name("the name that -n gives", given)
    if names.web is not None and given.casefold() == names.web.casefold():
        raise Refused(f"the name that -n gives, {given}, is the name of {WEBUSER}, {names.web}, ignoring case: the server writes as {WEBUSER}, so a command writes under another name")
    return given


def state_repository() -> Path:
    """Where the current state repository is, in its folder, whether or not anything is there yet."""
    return repository_dir() / "state.git"


def settings(keys: list[str]) -> dict[str, str]:
    """The one place CoDuck reads its settings, coduck.webuser, coduck.cliuser, coduck.runseconds, coduck.runmemory and
    coduck.rundisk, and git's user.name: the git configuration of the state repository, with git's own layers, its own
    configuration, then the user's global one and the system's. The configuration of a clone, or of the folder a command
    runs in, is never read. Before the state repository exists git reads through its path, a git directory that names
    nothing yet, the global and system layers alone, so a read makes nothing. Rule 425: within one operation, a command
    or one request of the server, git reads the configuration once, so that a change of any layer reaches the next
    command and the next request."""
    return git.settings(keys, git_dir=state_repository())


def screen_names() -> Names:
    """The two screen names as the settings give them, so that every command and the server read the same names.
    Refused when they are equal in any case, so that no command writes as the web user and wait never takes the web
    user's words for the command user's own."""
    found = settings([WEBUSER, CLIUSER, "user.name"])
    web_setting = WEBUSER if WEBUSER in found else "user.name"
    web = found.get(web_setting)
    names = Names(None if web is None else screen_name(web_setting, web), screen_name(CLIUSER, found.get(CLIUSER, DEFAULT_CLIUSER)))
    if names.web is not None and names.web.casefold() == names.cli.casefold():
        raise Refused(f"{CLIUSER} is {names.cli}, the same name as {WEBUSER}, {names.web}: a command writes as {CLIUSER} and the server as {WEBUSER}, so the two must differ")
    return names


def webuser() -> str:
    """The name the server writes as and the page shows for the reviewer, as the settings give it."""
    name = screen_names().web
    if name is None:
        raise Refused(f"git has neither {WEBUSER} nor user.name set for {state_repository()}")
    return name


def reviewer() -> Writer:
    """The server, writing as the web user, on the reviewer's side."""
    return Writer(webuser(), REVIEWER)


def for_reviewer(names: Names, caller: str) -> Writer:
    """A command that posts a message for the reviewer, rule 59: it writes as the web user on the reviewer's side,
    through caller, the name it runs under. Refused, as the server is, where the settings name no web user."""
    if names.web is None:
        raise Refused(f"-w posts the message as the reviewer, under the name that {WEBUSER} or else user.name gives, and git sets neither for the state repository")
    return Writer(names.web, REVIEWER, caller)


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def iso(when: int) -> str:
    return datetime.fromtimestamp(when, UTC).isoformat(timespec="seconds")


def seconds(when: str) -> int:
    return int(datetime.fromisoformat(when).timestamp())


def config_path() -> Path:
    """Rule 405: CoDuck's own config file, config.toml in the folder coduck of $XDG_CONFIG_HOME, else of ~/.config."""
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "coduck" / CONFIG_FILE


def tool_config() -> dict:
    """Rule 405: what config.toml holds, a table; none where there is no such file. It configures the program on this
    machine, and never what is written into the data, which the settings of a state repository say. A key it does not
    know is left alone, so that an older version reads the file of a newer one. Refused, naming the file, where it
    cannot be read or is no TOML."""
    where = config_path()
    try:
        text = where.read_text(encoding="utf-8")
    except (FileNotFoundError, NotADirectoryError):
        return {}
    except (OSError, UnicodeError) as error:
        raise Refused(f"CoDuck's config file {where} cannot be read: {getattr(error, 'strerror', None) or error}") from None
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise Refused(f"CoDuck's config file {where} is no TOML: {error}") from None


def state_place() -> tuple[Path, str]:
    """Rule 405: the state folder of the machine as the environment and the config file name it now, and which named
    it: env, the folder that CODUCK_STATE_HOME names, for one process and those it starts; else config, the one the
    key folder of the table state in config.toml names, for every process of the user; else default,
    $XDG_STATE_HOME/coduck, else ~/.local/state/coduck. A ~ at the start of the key is the home folder. Refused where
    either names no absolute path, and where state is no table."""
    named = os.environ.get(STATE_HOME)
    if named:
        if not Path(named).is_absolute():
            raise Refused(f"{STATE_HOME} names {named!r}, which is no absolute path; name the state folder by its full path")
        return Path(named), "env"
    table = tool_config().get("state", {})
    if not isinstance(table, dict):
        raise Refused(f"state in {config_path()} is {table!r}, which is no table; name the state folder as the key folder of the table [state]")
    folder = table.get("folder")
    if folder is None:
        return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "coduck", "default"
    given = (Path(folder).expanduser() if folder.startswith("~") else Path(folder)) if isinstance(folder, str) and folder else None
    if given is None or not given.is_absolute():
        raise Refused(f"the key folder of the table state in {config_path()} is {folder!r}, which is no absolute path; write the full path of the state folder there")
    return given, "config"


def state_dir(name: str = "coduck") -> Path:
    """Rule 405: the state folder of the machine, which holds the key of runs, the folders of runs, current, the list
    repos and the state repositories. A command and the server find it once, as they start (chosen), and keep it
    until they end, whatever the config file says meanwhile; outside one it is where state_place finds it now. Any
    other NAME is found under XDG_STATE_HOME alone, as before."""
    if name != "coduck":
        return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / name
    return CHOSEN[0][0] if CHOSEN else state_place()[0]


# The state repository a command or the server works on, read from current as it started (rule 407): the state
# folder it was read in, the name, and why current names no state repository of the machine, else None.
CHOSEN: list[tuple[Path, str, str | None]] = []


def is_repository(name: str, home: Path | None = None) -> bool:
    """Rules 405 and 407: whether NAME is a state repository of this machine: default, which the state folder always
    is, or a folder of that name under repositories/."""
    if not REPOSITORY_NAME.fullmatch(name):
        return False
    return name == DEFAULT_REPOSITORY or ((home or state_dir()) / REPOSITORIES / name).is_dir()


def repositories() -> list[str]:
    """Rule 407: the state repositories of this machine, default first and the others by name."""
    try:
        found = sorted(entry.name for entry in (state_dir() / REPOSITORIES).iterdir() if entry.name != DEFAULT_REPOSITORY and REPOSITORY_NAME.fullmatch(entry.name) and entry.is_dir())
    except OSError:
        found = []
    return [DEFAULT_REPOSITORY, *found]


def current_named(home: Path) -> tuple[str, str | None]:
    """Rule 407: the name that current in the state folder home holds, one line, default where there is no such file,
    with why it names no state repository of this machine where it does not, else None."""
    where = home / CURRENT
    try:
        name = where.read_text(encoding="utf-8").removesuffix("\n")
    except FileNotFoundError:
        return DEFAULT_REPOSITORY, None
    except (OSError, UnicodeError) as error:
        return "", f"the current state repository cannot be read from {where}: {getattr(error, 'strerror', None) or error}; coduck state switch NAME makes one current"
    if is_repository(name, home):
        return name, None
    return name, f"{where} names {name!r}, which is no state repository on this machine; coduck state list lists them, and coduck state switch NAME makes one current"


def current() -> str:
    """Rule 407: the name of the current state repository: the one the command or the server that runs chose as it
    started, and outside one the one current names now; refused where current names none of this machine."""
    home = state_dir()
    if CHOSEN and CHOSEN[0][0] == home:
        _, name, problem = CHOSEN[0]
    else:
        name, problem = current_named(home)
    if problem is not None:
        raise Refused(problem)
    return name


@contextmanager
def chosen(name: str | None = None) -> Generator[None]:
    """Rules 405, 407 and 410: finds the state folder and reads current once, as a command or the server starts, so
    that it works in that folder and on that state repository alone until it ends, whatever the config file or a
    switch says meanwhile, or on the one a command names, as state backup DIR NAME does, rule 412. Where that is none
    of this machine, what needs a state repository is refused and the rest runs."""
    home = state_dir()
    if name is None:
        CHOSEN[:] = [(home, *current_named(home))]
    else:
        CHOSEN[:] = [(home, name, None if is_repository(name, home) else no_repository(name))]
    try:
        yield
    finally:
        CHOSEN.clear()


def no_repository(name: str) -> str:
    return f"there is no state repository {name} on this machine; coduck state list lists them"


# The folders that every path of a state repository is taken from for the rest of a block, the innermost last.
LOCATED: list[Path] = []


@contextmanager
def located(folder: Path) -> Generator[None]:
    """Rule 408: makes repository_dir() with no name answer folder until the block ends, current() staying as it is,
    as a join that fetches and takes in inside the folder it builds before it renames it into place needs."""
    LOCATED.append(folder)
    try:
        yield
    finally:
        LOCATED.pop()


def make_current(name: str) -> None:
    """Rules 407 to 409: makes NAME the current state repository of the machine, by a new file, made durable, and a
    rename of current, so that a command that starts meanwhile reads the old name or the new one."""
    home = state_dir()
    home.mkdir(parents=True, exist_ok=True)
    new = home / f".{CURRENT}.{secrets.token_hex(8)}.new"
    try:
        with open(new, "x", encoding="utf-8") as file:
            file.write(f"{name}\n")
            file.flush()
            os.fsync(file.fileno())
        os.replace(new, home / CURRENT)
    finally:
        with suppress(FileNotFoundError):
            new.unlink()
    handle = os.open(home, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(handle)
    finally:
        os.close(handle)


def repository_dir(name: str | None = None) -> Path:
    """Rule 405: the folder of the state repository NAME on this machine, by default the current one: the state
    folder itself for default, so that nothing of before moves, and repositories/NAME/ in it for every other, whether
    or not anything is there yet. Every path of a state repository is taken from it, and those of the machine from
    state_dir."""
    if name is None and LOCATED:
        return LOCATED[-1]
    named = current() if name is None else name
    if not REPOSITORY_NAME.fullmatch(named):
        raise Refused(f"{named} is no name of a state repository: a to z, digits and single hyphens, at most 40 characters")
    home = state_dir()
    return home if named == DEFAULT_REPOSITORY else home / REPOSITORIES / named


def signal() -> None:
    """Rule 422: writes the signal of a change anew, the file changed in the state repository's folder, as one line of
    sixteen hex digits drawn at random, once a ref of the state repository or a file of the reviewer's moved. It is
    written in place with no fsync, since a reader that finds it half written reads a change, which costs one read
    too many; where it cannot be written it stays as it was, since the write it follows is made already and the
    fallbacks of its readers find that write, rule 423."""
    with suppress(OSError, Refused):
        (repository_dir() / SIGNAL).write_text(f"{secrets.token_hex(8)}\n", encoding="ascii")


def signalled() -> str | None:
    """Rule 423: what the signal of a change holds, one read of a small file and no git, None where there is none or
    it cannot be read, so that a reader only compares it with what it read before and never fails for it. One found
    half written reads as a value no other read gives, so that two such reads never pass for a signal that held."""
    try:
        found = (repository_dir() / SIGNAL).read_text(encoding="ascii", errors="replace").strip()
    except (OSError, Refused):
        return None
    return found if SIGNAL_FORM.fullmatch(found) else f"half written {secrets.token_hex(8)}"


@cache
def package_version() -> str | None:
    """The version of the installed package, or None when CoDuck runs from its source without one."""
    try:
        return metadata.version("coduck")
    except metadata.PackageNotFoundError:
        return None


def pause() -> None:
    time.sleep(random.uniform(0, 0.02))


def trailers(message: str) -> dict[str, str]:
    """The Head, Merge-Base, Action, Role, Through and Coduck lines that review.commit_change and state.message write
    in the last paragraph of a commit's message, read back in the form they write them, so that no trailer setting of
    the repo changes what is read."""
    last = message.rstrip("\n").rpartition("\n\n")[2]
    found = {}
    for line in last.split("\n"):
        name, separator, value = line.partition(": ")
        if separator and name in TRAILERS and TRAILERS[name].fullmatch(value):
            found[name] = value
    return found


def action_id() -> str:
    """Rule 380: a new action id, 32 lowercase hex digits drawn at random, made once for a write and kept by every
    commit made again for it."""
    return secrets.token_hex(16)


def commit_message(subject: str, over: Mapping[str, object], named: Sequence[tuple[str, str | None]]) -> str:
    """Rule 351: the message of a commit CoDuck writes: the subject; one paragraph of one line of JSON, what the
    action was made over, for a reader of the history, which nothing reads back; and the trailers named that have a
    value, in their order."""
    trailers = "".join(f"{name}: {value}\n" for name, value in named if value)
    return f"{subject}\n\n{json.dumps({'over': dict(over)}, ensure_ascii=False)}\n" + (f"\n{trailers}" if trailers else "")


# Rules 401 and 403: the file of a state repository's folder that holds this instance's letter, the letters an
# instance after the first takes, in the order they are taken, since the first instance stands for a, and the word of
# a letter that a join has not taken yet.
LETTER = "letter"
LETTERS = "bcdefghijklmnopqrstuvwxyz"
PENDING = "pending"


@dataclass(frozen=True)
class Letter:
    """Rule 403: what the letter file of a state repository's folder says: the letter of the ids this instance makes,
    empty for ids of digits, as where there is no such file; or, while a join has not taken it yet, no letter and the
    instance's id, 32 hex digits."""

    letter: str | None
    pending: str | None = None


def letter_of(folder: Path) -> Letter:
    """Rule 403: the letter file of the folder: none, one line of a letter from b to z, or one line of pending and the
    instance's id; refused for anything else, which no CoDuck writes."""
    where = folder / LETTER
    try:
        line = where.read_text(encoding="utf-8").removesuffix("\n")
    except FileNotFoundError:
        return Letter("")
    except (OSError, UnicodeError) as error:
        raise Refused(f"the letter of this instance cannot be read from {where}: {getattr(error, 'strerror', None) or error}") from None
    word, _, instance = line.partition(" ")
    if len(line) == 1 and line in LETTERS:
        return Letter(line)
    if word == PENDING and ACTION_ID.fullmatch(instance):
        return Letter(None, instance)
    raise Refused(f"{where} holds {line!r}, which is neither a letter from b to z nor pending and an instance id of 32 hex digits")


def durably_written(where: Path, text: str) -> None:
    """Writes the file anew with the text, by a new file made durable, a rename and an fsync of its folder, so that a
    reader finds the old text or the new one and a loss of power keeps the new one once this returns."""
    new = where.with_name(f".{where.name}.{secrets.token_hex(8)}.new")
    try:
        with open(new, "x", encoding="utf-8") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        os.replace(new, where)
    finally:
        with suppress(FileNotFoundError):
            new.unlink()
    handle = os.open(where.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(handle)
    finally:
        os.close(handle)
