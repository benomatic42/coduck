"""What the GitHub sync keeps on a machine, rules 675 to 679, in the folder gh-sync of CoDuck's state folder, outside
every state repository, backup and migration: one SQLite database, sync.db, for every sync config and every local
issue store, with the registered sync configs, the pairs cache with the sync base of each pair, every issue read on
GitHub with the values it had, the issue statuses of each repository, the sync log, which only grows, and the
choices and failures that wait; and beside it the sync configs as registered, configs/NAME.toml, the lock that one
sync run holds at a time, and the folder of open items of each sync config, open/NAME/, written whole after every
sync run. The module brings the database to a newer format itself when it opens it. It runs no git and no gh.

The database keeps a value as JSON, a set as a sorted list and a sync base as its two halves, and gives the labels
and the assignees back as sets. Of a text the sync log keeps the number of lines and the digest alone. A time is one
that common.now gives."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import secrets
import shutil
import sqlite3
import threading
import unicodedata
from collections.abc import Generator, Mapping, Sequence
from contextlib import contextmanager, suppress
from datetime import UTC, datetime
from pathlib import Path

from coduck import common, syncconfig, syncvalues
from coduck.syncconfig import Config
from coduck.syncplan import Cached, Remote, Step
from coduck.syncvalues import Base, Status

FOLDER = "gh-sync"
FORMAT = 1
DATABASE = "sync.db"
CONFIGS = "configs"
LOCK = "lock"
# Seconds a write waits for the transaction of another process to end before it fails.
TIMEOUT = 30.0
# What an entry of the sync log says of its step. A step whose last entry says one of ENDED is no open step.
RESULTS = ("begun", "answered", "done", "failed")
ENDED = ("done", "failed")
# The steps of the schema: the statements that bring a database of the format a step stands at to the next format.
# A change to what the database holds is a new step here, with a new FORMAT.
STEPS: tuple[tuple[str, ...], ...] = (
    (
        "CREATE TABLE configs (name TEXT PRIMARY KEY, digest TEXT NOT NULL, kind TEXT NOT NULL, store TEXT NOT NULL, store_key TEXT NOT NULL, repository TEXT, registered TEXT NOT NULL, retired TEXT, replaces TEXT, agreed TEXT)",
        "CREATE TABLE config_statuses (config TEXT NOT NULL, repo TEXT NOT NULL, name TEXT NOT NULL, id TEXT NOT NULL, PRIMARY KEY (config, repo, name))",
        "CREATE TABLE pairs (store_key TEXT NOT NULL, local TEXT NOT NULL, twin TEXT NOT NULL, base TEXT NOT NULL, archived_from TEXT, PRIMARY KEY (store_key, local), UNIQUE (store_key, twin))",
        'CREATE TABLE github_issues (address TEXT PRIMARY KEY, repo TEXT NOT NULL, node_id TEXT NOT NULL, etag TEXT, "values" TEXT NOT NULL, author TEXT NOT NULL, updated TEXT NOT NULL, projects TEXT NOT NULL, read_at TEXT NOT NULL)',
        "CREATE TABLE repositories (repo TEXT PRIMARY KEY, has_statuses INTEGER NOT NULL, private INTEGER, read_at TEXT NOT NULL)",
        "CREATE TABLE statuses (repo TEXT NOT NULL, id TEXT NOT NULL, number INTEGER, name TEXT NOT NULL, category TEXT NOT NULL, PRIMARY KEY (repo, id))",
        "CREATE TABLE reads (config TEXT NOT NULL, source TEXT NOT NULL, since TEXT NOT NULL, etag TEXT, PRIMARY KEY (config, source))",
        "CREATE TABLE items (project TEXT NOT NULL, twin TEXT NOT NULL, item TEXT NOT NULL, archived INTEGER NOT NULL, PRIMARY KEY (project, twin))",
        "CREATE TABLE runs (run INTEGER PRIMARY KEY AUTOINCREMENT, config TEXT NOT NULL, started TEXT NOT NULL, ended TEXT, status INTEGER)",
        'CREATE TABLE log (seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, run INTEGER, config TEXT NOT NULL, digest TEXT NOT NULL, step_id INTEGER NOT NULL, step TEXT NOT NULL, local TEXT, github TEXT, attribute TEXT, before TEXT NOT NULL, after TEXT NOT NULL, "where" TEXT, login TEXT, result TEXT NOT NULL, answer TEXT)',
        "CREATE INDEX log_by_step ON log (step_id, seq)",
        "CREATE INDEX log_by_config ON log (config, seq)",
        "CREATE TRIGGER log_keeps_its_entries BEFORE UPDATE ON log BEGIN SELECT RAISE(ABORT, 'the sync log only grows: no entry is changed'); END",
        "CREATE TRIGGER log_loses_no_entry BEFORE DELETE ON log BEGIN SELECT RAISE(ABORT, 'the sync log only grows: no entry is removed'); END",
        # SQLite fires no trigger of a DELETE for the row that an INSERT OR REPLACE takes out.
        "CREATE TRIGGER log_replaces_no_entry BEFORE INSERT ON log WHEN EXISTS (SELECT 1 FROM log WHERE seq = NEW.seq) BEGIN SELECT RAISE(ABORT, 'the sync log only grows: no entry is replaced'); END",
        "CREATE TABLE waiting (store_key TEXT NOT NULL, local TEXT NOT NULL, attribute TEXT, kind TEXT NOT NULL, side TEXT, text TEXT, at TEXT NOT NULL)",
        "CREATE TABLE failures (store_key TEXT NOT NULL, local TEXT NOT NULL, attribute TEXT, answer TEXT NOT NULL, at TEXT NOT NULL, local_form TEXT NOT NULL, github_form TEXT NOT NULL)",
        "CREATE TABLE open_items (config TEXT NOT NULL, kind TEXT NOT NULL, local TEXT, github TEXT, attribute TEXT, since TEXT NOT NULL)",
    ),
)
# The columns of an entry of the sync log that its writer gives, and the statement that adds one.
ENTRY = ("at", "run", "config", "digest", "step_id", "step", "local", "github", "attribute", "before", "after", "where", "login", "result", "answer")
ADD_ENTRY = f"INSERT INTO log ({', '.join(f'"{column}"' for column in ENTRY)}) VALUES ({', '.join('?' * len(ENTRY))})"
# The value after that note is given where its caller gives none: None is a value, as that of a milestone taken away.
UNGIVEN: object = object()


class Busy(common.Refused):
    """A sync run that is refused because another one holds the lock."""


def home() -> Path:
    """Rule 675: the folder of the GitHub sync on this machine, gh-sync of CoDuck's state folder: the machine's, as
    the folder of runs is, and of no state repository, whichever is current and whether there is one."""
    return common.state_dir() / FOLDER


LOCAL = threading.local()


@contextmanager
def lock(wait: bool) -> Generator[None]:
    """Rule 678: the lock that one sync run holds for as long as it goes, an fcntl lock on the file lock in the
    folder of the GitHub sync, since every sync config of a machine shares the pairs cache and the database alone
    refuses a second writer only while a transaction is open. Where another process holds it, a caller that waits
    gets it once that one let it go, and one that does not is refused as Busy. The thread that holds it takes it
    again however often it nests. A command that only reads takes no lock."""
    if getattr(LOCAL, "held", False):
        yield
        return
    folder = home()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    handle = os.open(folder / LOCK, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Busy("another sync run goes on this machine, and one goes at a time; run this one once it has ended") from None
        LOCAL.held = True
        try:
            yield
        finally:
            LOCAL.held = False
    finally:
        os.close(handle)


def kept(value: object) -> object:
    """The form of a value that the database keeps as JSON: a set as a sorted list, a sync base as its two halves,
    and a mapping, a list or a tuple with each of its values in that form."""
    if isinstance(value, Base):
        return {"local": kept(value.local), "github": kept(value.github)}
    if isinstance(value, frozenset | set):
        return sorted(str(one) for one in value)
    if isinstance(value, Mapping):
        return {str(key): kept(one) for key, one in value.items()}
    if isinstance(value, list | tuple):
        return [kept(one) for one in value]
    return value


def given(attribute: str | None, value: object) -> object:
    """A value as it was given to the database, from the form the database kept it in: the labels and the assignees
    as a set again."""
    return frozenset(value) if attribute in syncvalues.SETS and isinstance(value, list) else value


def logged(attribute: str | None, value: object) -> str:
    """Rule 677: the value of a sync attribute before or after a step, as the sync log keeps it. A text is kept as
    the number of its lines and its digest, as syncvalues.described gives them, alone or as one of the values of a
    create, since no entry ever leaves the log; every other value is kept as the database keeps any."""
    return json.dumps(without_texts(attribute, value))


def without_texts(attribute: str | None, value: object) -> object:
    if attribute == "text" and isinstance(value, str):
        return syncvalues.described(attribute, value)
    if isinstance(value, Mapping):
        return {str(key): without_texts(str(key), one) for key, one in value.items()}
    return kept(value)


def result_of(result: str) -> str:
    """What an entry says of its step, which is one of RESULTS: another word would leave the step open for good."""
    if result not in RESULTS:
        raise ValueError(f"an entry of the sync log says of its step one of {', '.join(RESULTS)}, not {result!r}")
    return result


def entry_of(row: sqlite3.Row) -> dict:
    """An entry of the sync log as its readers get it: the columns of its row, with the values before and after as
    the log keeps them, a set as a sorted list."""
    return dict(row) | {"before": json.loads(row["before"]), "after": json.loads(row["after"])}


def instant(when: str) -> str:
    """The time given, read as an instant and written as the times the database keeps; one without an offset is
    in UTC. A text that is no time is refused."""
    try:
        read = datetime.fromisoformat(when)
    except ValueError:
        raise common.Refused(f"{when!r} is no time: a time is written as {common.now()}") from None
    return (read if read.tzinfo is not None else read.replace(tzinfo=UTC)).astimezone(UTC).isoformat(timespec="seconds")


def unknown(name: str) -> str:
    return f"there is no sync config {name}; coduck gh sync list lists them"


def folded(name: str) -> str:
    """The name of a sync config as a file system that ignores the case of a letter and the form of an accented one
    reads the name of its file, as macOS does: two names that this makes equal are one file there."""
    return unicodedata.normalize("NFD", unicodedata.normalize("NFD", name).casefold())


def written(where: Path, raw: bytes) -> None:
    """Writes the file anew with the bytes, by a new file made durable, a rename and an fsync of its folder, so that
    a reader finds the old bytes or the new ones and never a part of them."""
    where.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    new = where.with_name(f".{where.name}.{secrets.token_hex(8)}.new")
    try:
        with open(new, "xb") as file:
            file.write(raw)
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


class Db:
    """The database of the GitHub sync, rule 675: sync.db in the folder of the GitHub sync, or the file at the path
    given, with the registered sync configs in configs/ beside it. Opening it makes its folder and brings it to the
    format of this version, rule 676. Every method that writes is a transaction of its own, or a part of the one its
    caller opened with transaction(); a read sees what was committed, also while another process writes."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = home() / DATABASE if path is None else path
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.depth = 0
        self.connection = sqlite3.connect(self.path, timeout=TIMEOUT, isolation_level=None)
        self.connection.row_factory = sqlite3.Row
        try:
            self.raised()
        except BaseException:
            self.connection.close()
            raise

    def raised(self) -> None:
        """Rule 676: brings the database to the format of this version, step by step, in one transaction, and gives
        it its write ahead log, with which a writer never keeps a reader out. Whoever makes or raises it holds an
        fcntl lock on its folder meanwhile, since SQLite fails the change to a write ahead log at once where another
        process makes it too; a database that stands takes no lock. One of a newer format is refused and left as it
        is, and so is a file that is no database."""
        try:
            if self.stands():
                return
            folder = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                fcntl.flock(folder, fcntl.LOCK_EX)
                if self.stands():
                    return
                self.connection.execute("PRAGMA journal_mode = WAL")
                with self.transaction() as connection:
                    for step in STEPS[connection.execute("PRAGMA user_version").fetchone()[0] :]:
                        for statement in step:
                            connection.execute(statement)
                    connection.execute(f"PRAGMA user_version = {FORMAT}")
            finally:
                os.close(folder)
        except sqlite3.OperationalError:
            raise
        except sqlite3.DatabaseError as error:
            raise common.Refused(f"{self.path} is no database of the GitHub sync: {error}") from None

    def stands(self) -> bool:
        """Whether the database is in the format of this version and keeps a write ahead log; one of a newer format
        is refused."""
        found = self.connection.execute("PRAGMA user_version").fetchone()[0]
        if found > FORMAT:
            raise common.Refused(f"the database of the GitHub sync {self.path} is in format {found}, written by a newer CoDuck; this version reads and writes format {FORMAT} alone")
        return found == FORMAT and self.connection.execute("PRAGMA journal_mode").fetchone()[0] == "wal"

    def close(self) -> None:
        self.connection.close()

    @contextmanager
    def transaction(self) -> Generator[sqlite3.Connection]:
        """One transaction of the database, which holds every write made inside it, those of this class among them:
        it is committed when the block ends and undone as a whole when the block fails, as the entry that says a
        step is done with what the pairs cache holds for its pair then, rule 677. A transaction inside one is a
        part of it. It answers the connection, for a write of a table that has no method here."""
        if self.depth:
            self.depth += 1
            try:
                yield self.connection
            finally:
                self.depth -= 1
            return
        self.connection.execute("BEGIN IMMEDIATE")
        self.depth = 1
        try:
            yield self.connection
        except BaseException:
            if self.connection.in_transaction:
                self.connection.execute("ROLLBACK")
            raise
        else:
            self.connection.execute("COMMIT")
        finally:
            self.depth = 0

    # The registered sync configs.

    def register(self, name: str, raw: bytes, config: Config, store_key: str, repository: str | None, replaces: str | None, statuses: Mapping[str, str]) -> None:
        """Rule 627: registers the sync config under NAME, which never changes after: the bytes given as
        configs/NAME.toml beside the database, and its row with their digest, its kind, its local issue store with
        the store's key, the state repository it belongs to, None for files, and the sync config it replaces. The
        names of the issue statuses given are bound to their ids for the repository the sync config names, the one
        whose issues it syncs or else the one it creates twins in, rule 679. A name that is registered is refused,
        retired or not, and its file stays as it is; so is a name that differs from a registered one only in the
        case or the form of its letters, on every machine alike, since on a file system that ignores those the two
        would be one file. The file is written first, inside the transaction of the row, so that a stop leaves no
        row without its file."""
        if not name or name.startswith(".") or "/" in name or common.CONTROL.search(name):
            raise common.Refused(f"{name!r} is no name of a sync config: a name is one name of a file, without a slash or a control character and not starting with a dot")
        with self.transaction() as connection:
            taken = sorted(row["name"] for row in connection.execute("SELECT name FROM configs") if folded(row["name"]) == folded(name))
            if name in taken:
                raise common.Refused(f"a sync config {name} is registered already, and a sync config never changes; coduck gh sync new -r {name} NAME FILE registers a file under a new name in its place")
            if taken:
                raise common.Refused(f"a sync config {taken[0]} is registered already, and {name} differs from it only in the case or the form of its letters, which a file system may take for one name; register the file under another name")
            written(self.file_of(name), raw)
            connection.execute(
                "INSERT INTO configs (name, digest, kind, store, store_key, repository, registered, replaces) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (name, syncconfig.digest(raw), config.root, config.store, store_key, repository, common.now(), replaces),
            )
            self.bind(name, config.repo or config.create_repo, statuses)

    def file_of(self, name: str) -> Path:
        """Where the sync config NAME is kept as it was registered."""
        return self.path.parent / CONFIGS / f"{name}.toml"

    def configs(self) -> list[dict]:
        """The row of every registered sync config, retired or not, by name: its name, digest, kind, store,
        store_key, repository, the times it was registered and retired, the sync config it replaces, and agreed, the
        time of the first sync run that the user agreed to."""
        return [dict(row) for row in self.connection.execute("SELECT * FROM configs ORDER BY name")]

    def config(self, name: str) -> tuple[dict, Config]:
        """Rule 627: the row of the sync config NAME and the sync config as a sync run reads it, parsed and checked
        from its file as registered. A name that is not registered is refused, and so is a sync config whose file is
        gone or no longer has the digest it was registered with."""
        row = self.connection.execute("SELECT * FROM configs WHERE name = ?", (name,)).fetchone()
        if row is None:
            raise common.Refused(unknown(name))
        where = self.file_of(name)
        try:
            raw = where.read_bytes()
        except FileNotFoundError:
            raise common.Refused(f"the sync config {name} is gone from {where}, where it was kept as registered; coduck gh sync new -r {name} NAME FILE registers its file again, under a new name in its place") from None
        if syncconfig.digest(raw) != row["digest"]:
            raise common.Refused(f"the sync config {name} is no longer as it was registered: {where} changed since, and a sync config never changes; coduck gh sync new -r {name} NAME FILE registers a file under a new name in its place")
        return dict(row), syncconfig.checked(syncconfig.parsed(raw.decode()), Path.home())

    def retire(self, name: str) -> None:
        """Retires the sync config NAME, at the time now where it is not retired yet; its row, its file, its pairs
        and its entries of the sync log stay. A name that is not registered is refused."""
        with self.transaction() as connection:
            if connection.execute("UPDATE configs SET retired = COALESCE(retired, ?) WHERE name = ?", (common.now(), name)).rowcount == 0:
                raise common.Refused(unknown(name))

    def bound(self, config: str, repo: str) -> Mapping[str, str] | None:
        """Rule 679: the id that the sync config knows each issue status of the repository by, by the name the
        status had when the binding was made; None where no name is bound for that repository."""
        found = self.connection.execute("SELECT name, id FROM config_statuses WHERE config = ? AND repo = ? ORDER BY name", (config, repo)).fetchall()
        return {row["name"]: row["id"] for row in found} or None

    def bind(self, config: str, repo: str, names: Mapping[str, str]) -> None:
        """Rule 679: binds each name of an issue status of the repository to its id for the sync config, as when a
        sync run first meets a repository that the sync config does not name. A name that is bound keeps its id, so
        that a rename on GitHub breaks no row of an attribute value mapping."""
        with self.transaction() as connection:
            connection.executemany("INSERT OR IGNORE INTO config_statuses (config, repo, name, id) VALUES (?, ?, ?, ?)", [(config, repo, name, found) for name, found in names.items()])

    # The pairs cache.

    def pairs(self, store_key: str) -> list[Cached]:
        """The pairs of a local issue store, by local issue, each with its sync base."""
        found = self.connection.execute("SELECT local, twin, base, archived_from FROM pairs WHERE store_key = ? ORDER BY local", (store_key,))
        return [Cached(row["local"], row["twin"], {attribute: Base(given(attribute, half["local"]), given(attribute, half["github"])) for attribute, half in json.loads(row["base"]).items()}, row["archived_from"]) for row in found]

    def keep_pair(self, store_key: str, pair: Cached) -> None:
        """Keeps the pair in place of the one its local issue had. A twin that another local issue of the store is
        paired with is refused by the database: a twin is named by one pair of a local issue store."""
        with self.transaction() as connection:
            connection.execute(
                "INSERT INTO pairs (store_key, local, twin, base, archived_from) VALUES (?, ?, ?, ?, ?) ON CONFLICT (store_key, local) DO UPDATE SET twin = excluded.twin, base = excluded.base, archived_from = excluded.archived_from",
                (store_key, pair.local, pair.twin, json.dumps(kept(pair.base)), pair.archived_from),
            )

    def drop_pair(self, store_key: str, local: str) -> None:
        with self.transaction() as connection:
            connection.execute("DELETE FROM pairs WHERE store_key = ? AND local = ?", (store_key, local))

    # What the GitHub sync last read of GitHub.

    def remote(self, address: str) -> dict | None:
        """The issue on GitHub at the address as it was last read: address, repo, node_id, etag, values, author,
        updated, projects and read_at, the time of that read; None for one that was never read."""
        row = self.connection.execute("SELECT * FROM github_issues WHERE address = ?", (address,)).fetchone()
        if row is None:
            return None
        return dict(row) | {"values": {attribute: given(attribute, value) for attribute, value in json.loads(row["values"]).items()}, "projects": frozenset(json.loads(row["projects"]))}

    def keep_remote(self, issue: Remote, etag: str | None) -> None:
        """Keeps the issue as a look read it, with the tag of its answer, in place of what an earlier read kept."""
        with self.transaction() as connection:
            connection.execute(
                'INSERT OR REPLACE INTO github_issues (address, repo, node_id, etag, "values", author, updated, projects, read_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                (issue.address, issue.address.partition("#")[0], issue.node_id, etag, json.dumps(kept(issue.values)), issue.author, issue.updated, json.dumps(kept(issue.projects)), common.now()),
            )

    def statuses(self, repo: str) -> tuple[Status, ...] | None:
        """Rule 679: the issue statuses of the repository as they were last listed, in their order; None for a
        repository that has none and for one whose list was never read."""
        return self.status_lists().get(repo)

    def status_lists(self) -> dict[str, tuple[Status, ...] | None]:
        """Rule 679: the issue statuses of every repository whose list was read, None for one that has none."""
        lists: dict[str, tuple[Status, ...] | None] = {}
        listed = "SELECT r.repo, r.has_statuses, s.id, s.number, s.name, s.category FROM repositories AS r LEFT JOIN statuses AS s ON s.repo = r.repo ORDER BY r.repo, s.rowid"
        for row in self.connection.execute(listed):
            had = lists.get(row["repo"]) or ()
            lists[row["repo"]] = None if not row["has_statuses"] else had if row["id"] is None else (*had, Status(row["id"], row["number"], row["name"], row["category"]))
        return lists

    def keep_statuses(self, repo: str, found: tuple[Status, ...] | None) -> None:
        """Rule 679: keeps the list of the issue statuses of the repository as it was read now, each with its id,
        its number, its name and its category, in place of the list kept before; None for a repository that has no
        issue statuses."""
        with self.transaction() as connection:
            connection.execute(
                "INSERT INTO repositories (repo, has_statuses, read_at) VALUES (?, ?, ?) ON CONFLICT (repo) DO UPDATE SET has_statuses = excluded.has_statuses, read_at = excluded.read_at",
                (repo, found is not None, common.now()),
            )
            connection.execute("DELETE FROM statuses WHERE repo = ?", (repo,))
            connection.executemany("INSERT INTO statuses (repo, id, number, name, category) VALUES (?, ?, ?, ?, ?)", [(repo, one.id, one.number, one.name, one.category) for one in found or ()])

    def read_of(self, config: str, source: str) -> tuple[str | None, str | None]:
        """The time up to which the sync config has read the source, a repository or a GitHub Project, and the tag
        of that read; None for each where it never read it."""
        row = self.connection.execute("SELECT since, etag FROM reads WHERE config = ? AND source = ?", (config, source)).fetchone()
        return (None, None) if row is None else (row["since"], row["etag"])

    def keep_read(self, config: str, source: str, since: str, etag: str | None) -> None:
        with self.transaction() as connection:
            connection.execute("INSERT OR REPLACE INTO reads (config, source, since, etag) VALUES (?, ?, ?, ?)", (config, source, since, etag))

    # The sync log.

    def begin(self, run: int, config: str, digest: str, step: Step, login: str | None, *, result: str = "begun") -> int:
        """Rule 677: writes the first entry of a step of the sync run RUN of the sync config, known by its name and
        its digest, and answers the id of the step, the largest so far plus one. The entry says what the step is
        about to do: its word, the local issue and its twin, the sync attribute with its value before and after,
        where it creates, and the login a write to GitHub is made under. A step that changes neither side is this
        one entry, which says done."""
        said = (step.step, step.local, step.github, step.attribute, logged(step.attribute, step.before), logged(step.attribute, step.after), step.where, login, result_of(result), None)
        with self.transaction() as connection:
            step_id = connection.execute("SELECT COALESCE(MAX(step_id), 0) + 1 FROM log").fetchone()[0]
            connection.execute(ADD_ENTRY, (common.now(), run, config, digest, step_id, *said))
        return step_id

    def note(self, step_id: int, result: str, answer: str | None = None, after: object = UNGIVEN, *, local: str | None = None, github: str | None = None, run: int | None = None, login: str | None = None) -> None:
        """Rule 677: writes the next entry of a step, which says what became of it: answered, done or failed, with
        the answer of GitHub where it failed. The entry holds what the last entry of the step held, but for what is
        given here: the value after, which may be None, as where no milestone is left, the local issue or the twin
        that a create made, the sync run that finishes a step which an earlier one left open, and the login it
        writes under."""
        with self.transaction() as connection:
            last = connection.execute("SELECT * FROM log WHERE step_id = ? ORDER BY seq DESC LIMIT 1", (step_id,)).fetchone()
            if last is None:
                raise ValueError(f"the sync log holds no step {step_id}")
            said = dict(last) | {"at": common.now(), "result": result_of(result), "answer": answer}
            said |= {column: value for column, value in (("local", local), ("github", github), ("run", run), ("login", login)) if value is not None}
            if after is not UNGIVEN:
                said["after"] = logged(last["attribute"], after)
            connection.execute(ADD_ENTRY, [said[column] for column in ENTRY])

    def log(self, config: str | None, since: str | None = None) -> list[dict]:
        """The entries of the sync log of one sync config, or of every one, in the order they were written; with
        since, those written at that time or later. An entry holds seq, at, run, config, digest, step_id, which the
        entries of one step share, step, local, github, attribute, before, after, where, login, result and answer."""
        after = None if since is None else instant(since)
        found = self.connection.execute("SELECT * FROM log WHERE (? IS NULL OR config = ?) AND (? IS NULL OR at >= ?) ORDER BY seq", (config, config, after, after))
        return [entry_of(row) for row in found]

    def open_steps(self, config: str | None) -> list[list[dict]]:
        """Rule 677: the open steps of one sync config, or of every one, in the order they began, each as its
        entries in the order they were written. What became of a step is read from its last entry: a step is open
        while that says neither done nor failed."""
        last = f"SELECT step_id FROM log AS last WHERE seq = (SELECT MAX(seq) FROM log WHERE step_id = last.step_id) AND result NOT IN ({', '.join('?' * len(ENDED))}) AND (? IS NULL OR config = ?)"
        steps: dict[int, list[dict]] = {}
        for row in self.connection.execute(f"SELECT * FROM log WHERE step_id IN ({last}) ORDER BY step_id, seq", (*ENDED, config, config)):
            steps.setdefault(row["step_id"], []).append(entry_of(row))
        return list(steps.values())

    # What waits: the choices of the user, the failures that stay and the open items.

    def wait(self, store_key: str, local: str, attribute: str | None, kind: str, side: str | None, text: str | None) -> None:
        """Keeps a choice of the user for the next sync run: of the kind take, the side taken for an open item of
        one sync attribute, with the text of a file where the side is one, whole; of the kind retry, that what
        failed for good is tried again, for one sync attribute or with none for the pair as a whole. It takes the
        place of the choice of that kind made before for the same sync attribute of the same local issue."""
        with self.transaction() as connection:
            connection.execute("DELETE FROM waiting WHERE store_key = ? AND local = ? AND attribute IS ? AND kind = ?", (store_key, local, attribute, kind))
            connection.execute("INSERT INTO waiting (store_key, local, attribute, kind, side, text, at) VALUES (?, ?, ?, ?, ?, ?, ?)", (store_key, local, attribute, kind, side, text, common.now()))

    def waiting(self, store_key: str) -> list[dict]:
        """The choices that wait for a local issue store, in the order they were made: local, attribute, kind, side,
        text and at."""
        return [dict(row) for row in self.connection.execute("SELECT local, attribute, kind, side, text, at FROM waiting WHERE store_key = ? ORDER BY rowid", (store_key,))]

    def drop_waiting(self, store_key: str, local: str, attribute: str | None, kind: str | None = None) -> None:
        """Takes out the choices for one sync attribute of a local issue, or with none those for its pair as a
        whole, once a sync run carried them out: those of one kind, take or retry, or of both where none is named.
        A take and a retry of one sync attribute are two choices, and a sync run that carried one out leaves the
        other."""
        with self.transaction() as connection:
            connection.execute("DELETE FROM waiting WHERE store_key = ? AND local = ? AND attribute IS ? AND (? IS NULL OR kind = ?)", (store_key, local, attribute, kind, kind))

    def fail(self, store_key: str, local: str, attribute: str | None, answer: str, local_form: object, github_form: object) -> None:
        """Keeps a failure that stays, with the answer of GitHub and the form each side had when it failed, in place
        of the failure kept before for the same sync attribute of the same local issue. It is tried again once
        either form differs."""
        with self.transaction() as connection:
            connection.execute("DELETE FROM failures WHERE store_key = ? AND local = ? AND attribute IS ?", (store_key, local, attribute))
            connection.execute(
                "INSERT INTO failures (store_key, local, attribute, answer, at, local_form, github_form) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (store_key, local, attribute, answer, common.now(), json.dumps(kept(local_form)), json.dumps(kept(github_form))),
            )

    def failures(self, store_key: str) -> list[dict]:
        """The failures that stay for a local issue store, in the order they were kept: local, attribute, answer,
        at, and local_form and github_form as they were given."""
        found = self.connection.execute("SELECT local, attribute, answer, at, local_form, github_form FROM failures WHERE store_key = ? ORDER BY rowid", (store_key,))
        return [dict(row) | {"local_form": given(row["attribute"], json.loads(row["local_form"])), "github_form": given(row["attribute"], json.loads(row["github_form"]))} for row in found]

    def drop_failure(self, store_key: str, local: str, attribute: str | None) -> None:
        """Takes out the failure of one sync attribute of a local issue, or with none that of its pair as a whole,
        once it is tried again."""
        with self.transaction() as connection:
            connection.execute("DELETE FROM failures WHERE store_key = ? AND local = ? AND attribute IS ?", (store_key, local, attribute))

    def drop_failures(self, store_key: str, local: str) -> None:
        """Rule 831: takes out every failure of a local issue, that of its pair as a whole, of each sync attribute
        and of its comments, as they go with a pair that is dropped."""
        with self.transaction() as connection:
            connection.execute("DELETE FROM failures WHERE store_key = ? AND local = ?", (store_key, local))

    def keep_open_items(self, config: str, items: Sequence[dict]) -> None:
        """Replaces the open items of the sync config with those given, in their order, each with its kind, local,
        github, attribute and since, the time it arose: where that is None, the time of the open item of the same
        kind, local issue, twin and sync attribute that the sync config had, and else the time now."""
        with self.transaction() as connection:
            had = {(item["kind"], item["local"], item["github"], item["attribute"]): item["since"] for item in self.open_items(config)}
            connection.execute("DELETE FROM open_items WHERE config = ?", (config,))
            connection.executemany(
                "INSERT INTO open_items (config, kind, local, github, attribute, since) VALUES (?, ?, ?, ?, ?, ?)",
                [(config, item["kind"], item["local"], item["github"], item["attribute"], item["since"] or had.get((item["kind"], item["local"], item["github"], item["attribute"])) or common.now()) for item in items],
            )

    def open_items(self, config: str) -> list[dict]:
        """The open items that the last sync run of the sync config left, in the order it gave them."""
        return [dict(row) for row in self.connection.execute("SELECT kind, local, github, attribute, since FROM open_items WHERE config = ? ORDER BY rowid", (config,))]


# The folder of open items.

OPEN = "open"
STATUS = "STATUS"
# The four texts of a pair whose text is open, each a file of its name and .md in the folder of the pair.
TEXTS = ("local", "github", "base", "merged")


def open_folder(name: str) -> Path:
    """Rule 756: the folder of open items of the sync config NAME, open/NAME in the folder of the GitHub sync."""
    return home() / OPEN / name


def pair_folder(local: str) -> str:
    """Rule 756: the name of the folder that holds the texts of a pair: the name of its issue in CoDuck, and for a
    file its stem, a hyphen and the first 8 hex digits of the SHA-256 of its path, since two files of one stem can
    stand in two folders."""
    path = Path(local)
    return f"{path.stem}-{hashlib.sha256(local.encode()).hexdigest()[:8]}" if path.is_absolute() else local


def write_open_folder(name: str, lines: Sequence[str], texts: Mapping[str, Mapping[str, str]]) -> Path:
    """Rule 756: writes the folder of open items of the sync config NAME anew, whole, and answers it: the file
    STATUS, a line for each line given, and for each local issue given the folder of its pair with its four texts,
    each ending in a line end. The folder is built beside its place and then renamed into it, the old one moved
    away first, so that a stop leaves the old folder whole or none and never a part of the new one; what a writer
    that was stopped left beside it is taken away first. One sync run goes at a time, so one writer does."""
    target = open_folder(name)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    for left in target.parent.glob(f".{name}.*"):
        shutil.rmtree(left, ignore_errors=True)
    token = secrets.token_hex(8)
    new, old = target.with_name(f".{name}.{token}.new"), target.with_name(f".{name}.{token}.old")
    new.mkdir(mode=0o700)
    (new / STATUS).write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
    for local, found in texts.items():
        folder = new / pair_folder(local)
        folder.mkdir(mode=0o700)
        for part in TEXTS:
            (folder / f"{part}.md").write_text(f"{found[part]}\n" if found[part] else "", encoding="utf-8")
    if target.exists():
        os.rename(target, old)
    os.rename(new, target)
    shutil.rmtree(old, ignore_errors=True)
    return target
