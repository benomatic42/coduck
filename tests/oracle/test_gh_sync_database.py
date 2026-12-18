"""Rules 675 to 679: what the GitHub sync keeps on a machine. A machine has one database of the GitHub sync, sync.db
in the folder gh-sync of CoDuck's state folder, for every sync config and every local issue store; it is no part of
a state repository, and a machine without one has it all the same. coduck state backup, the backup script, the
backup of coduck upgrade and coduck state migrate leave that folder alone, and the database is brought to the format
of this version when it is opened. The sync log only grows, and what became of a step is read from its last entry.
One sync run goes at a time, through the lock beside the database, and a process that only reads is not refused
meanwhile. The issue statuses of a repository are kept with id, number, name and category, and a sync config stays
bound to the id that the name of a status had when it was first read.

The module runs no program and reads no state repository: its tests run with no git on the path where they can."""

import ast
import dataclasses
import hashlib
import json
import shutil
import sqlite3
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

import pytest

import ghsyncfixtures as gs
import repositoryfixtures as rp
import statefixtures as sf
from coduck import cli, common, git, syncconfig, syncdb, syncvalues
from coduck.syncplan import Cached, Remote, Step
from coduck.syncvalues import Base, Status

ROOT = Path(__file__).resolve().parents[2]
T0 = "2026-12-15T16:03:35+00:00"
T1 = "2026-12-15T16:03:36+00:00"
T2 = "2026-12-15T16:04:00+00:00"
DIGEST = "5d" * 32
RAW = b'format = 1\n\n[product.coduck]\nproduct = "1-coduck"\n\n[product.github]\nrepo = "acme/work"\n'
STORE = "coduck:default"
FILES = "files:/home/ada/issues/*.md|"
WRITE = Step("write-github", "12-fix-x", "acme/work#41", "title", "Fix x", "Fix x and y", None, None)
CREATE = Step("create-github", "13-add-y", None, None, None, {"title": "Add y", "labels": frozenset({"bug", "api"})}, "acme/work", None)
BACKLOG = Status("S_1", 1, "Backlog", "backlog")
TODO = Status("S_3", 3, "Todo", "todo")
DONE = Status("S_6", 6, "Done", "done")
# One name with its accented letter in the two forms Unicode has for it, as one character and as a letter with a
# combining accent, and in capitals.
COMPOSED = "caf\N{LATIN SMALL LETTER E WITH ACUTE}"
DECOMPOSED = "cafe\N{COMBINING ACUTE ACCENT}"
CAPITALS = "CAF\N{LATIN CAPITAL LETTER E WITH ACUTE}"
# The tables of the database in format 1.
TABLES = ["config_statuses", "configs", "failures", "github_issues", "items", "log", "open_items", "pairs", "reads", "repositories", "runs", "statuses", "waiting"]
# What holds the lock of a sync run with a transaction open, then commits it, then lets the lock go, each when a line
# comes on its standard input.
HOLDER = """
import sys
from coduck import syncdb
from coduck.syncplan import Step
with syncdb.lock(False):
    db = syncdb.Db()
    with db.transaction():
        db.begin(9, "work", "5d" * 32, Step("write-github", "14-other", "acme/work#42", "title", "Old", "New", None, None), "ada")
        print("held", flush=True)
        sys.stdin.readline()
    print("committed", flush=True)
    sys.stdin.readline()
"""
# What opens the database at the moment given, as every other process of its test does, and keeps a pair in it.
OPENER = """
import sys, time
from coduck import syncdb
from coduck.syncplan import Cached
while time.time() < float(sys.argv[1]):
    time.sleep(0.001)
db = syncdb.Db()
db.keep_pair("coduck:default", Cached(sys.argv[2], "acme/work#" + sys.argv[2], {}, None))
db.close()
"""
WAITER = """
import sys
from pathlib import Path
from coduck import syncdb
with syncdb.lock(True):
    Path(sys.argv[1]).write_text("got")
"""


@pytest.fixture
def clock(monkeypatch):
    """The time that common.now gives, which a test sets."""

    class Clock:
        now = T0

    monkeypatch.setattr(common, "now", lambda: Clock.now)
    return Clock


def config_of(store: str = "coduck", repo: str | None = "acme/work", create_repo: str = "acme/work") -> syncconfig.Config:
    """A sync config as a sync run reads it, made by hand: a product sync of the store given."""
    nothing = syncconfig.Filter()
    return syncconfig.Config(
        data={"format": 1},
        root="product",
        store=store,
        product="1-coduck" if store == "coduck" else None,
        project=None,
        create_product="1-coduck" if store == "coduck" else None,
        glob="/home/ada/issues/*.md" if store == "files" else None,
        create_path="/home/ada/issues/{number}-{slug}.md" if store == "files" else None,
        archive=None,
        repo=repo,
        github_project=None,
        create_repo=create_repo,
        username=None,
        poll_interval=300,
        fields=frozenset(),
        rows={},
        both=nothing,
        local=nothing,
        github=nothing,
        since=None,
        text_merge="auto",
    )


def digest_of(raw: bytes) -> str:
    """The digest that a sync config is known by: the SHA-256 of the bytes of its file as registered, in hex."""
    return hashlib.sha256(raw).hexdigest()


def lines_and_digest(text: str) -> dict:
    """A text as the sync log keeps it and as the output with -j gives it: the number of its lines and its SHA-256."""
    return {"lines": text.count("\n") + 1, "digest": hashlib.sha256(text.encode()).hexdigest()}


def entry(seq: int, step_id: int, result: str, **fields: object) -> dict:
    """An entry of the sync log of the step WRITE, begun in run 8 of the sync config work at T0, with the fields
    given in place of its own."""
    first = {"seq": seq, "at": T0, "run": 8, "config": "work", "digest": DIGEST, "step_id": step_id, "step": "write-github", "local": "12-fix-x", "github": "acme/work#41"}
    return first | {"attribute": "title", "before": "Fix x", "after": "Fix x and y", "where": None, "login": "ada", "result": result, "answer": None} | fields


def results(steps: list[list[dict]]) -> list[tuple[int, list[str]]]:
    """Each step of the steps given by its id, with what its entries say of it, in their order."""
    return [(entries[0]["step_id"], [each["result"] for each in entries]) for entries in steps]


def rows(path: Path, query: str) -> list[tuple]:
    """What a query reads in the database at path, through a connection of the test's own."""
    connection = sqlite3.connect(path)
    try:
        return connection.execute(query).fetchall()
    finally:
        connection.close()


def filled(clock) -> Path:
    """The folder of the GitHub sync with all it holds: the database with a sync config, a pair and a step, the
    sync config as registered, the lock and a folder of open items; answers the folder, the database closed."""
    db = syncdb.Db()
    db.register("work", RAW, config_of(), STORE, "default", None, {"Backlog": "S_1"})
    db.keep_pair(STORE, Cached("12-fix-x", "acme/work#41", {"title": Base("Fix x", "Fix x")}, None))
    db.begin(8, "work", DIGEST, WRITE, "ada")
    db.close()
    with syncdb.lock(False):
        pass
    status = syncdb.home() / "open" / "work" / "STATUS"
    status.parent.mkdir(parents=True)
    status.write_text("C 12-fix-x acme/work#41 title\n")
    return syncdb.home()


def backup_script(isolated, folder: Path) -> subprocess.CompletedProcess[str]:
    """Runs the backup script on the folder of bundles as a timer runs it, with the isolated home's CoDuck."""
    command = isolated.home / ".local" / "bin" / "coduck"
    command.parent.mkdir(parents=True, exist_ok=True)
    command.write_text(f'#!/bin/sh\nexec {sys.executable} -m coduck "$@"\n')
    command.chmod(0o755)
    return subprocess.run(["bash", str(ROOT / "deploy" / "backup.sh"), str(folder)], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False)


def names_below(folder: Path) -> set[str]:
    return {path.name for path in folder.rglob("*")}


def until(check, timeout: float = 20, what: str = "the check") -> None:
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError(f"{what} did not hold within {timeout} seconds")
        time.sleep(0.05)


# Rule 675: one database on a machine, in gh-sync of its state folder, no part of a state repository.


def test_a_machine_has_one_database_in_gh_sync_of_its_state_folder_whichever_state_repository_is_current(coduck, isolated, tmp_path, clock):
    """The folder is gh-sync of the state folder of the machine, and the database is sync.db in it. With another
    state repository current the folder and the database are the same, and what was kept before the switch is read
    after it; nothing of it is in the folder of the state repository that is current."""
    home = rp.state_folder(isolated)
    team = rp.made(isolated, "team", sf.REVIEWED, letter="b")
    before = syncdb.home()
    first = syncdb.Db()
    first.keep_pair(STORE, Cached("12-fix-x", "acme/work#41", {}, None))
    first.close()

    coduck.ok(tmp_path, "state", "switch", "team")
    with common.chosen():
        current, after = common.current(), syncdb.home()
        second = syncdb.Db()
        pairs = second.pairs(STORE)
        second.close()

    assert (syncdb.FOLDER, syncdb.FORMAT) == ("gh-sync", 1)
    assert before == after == common.state_dir() / "gh-sync" == home / "gh-sync"
    assert (first.path, second.path) == (home / "gh-sync" / "sync.db",) * 2
    assert (current, rp.current(isolated)) == ("team", "team\n")
    assert pairs == [Cached("12-fix-x", "acme/work#41", {}, None)]
    assert sorted(path.name for path in team.parent.iterdir()) == ["letter", "state.git"]


def test_the_database_needs_no_state_repository_and_no_git(isolated, tmp_path, monkeypatch, clock):
    """On a machine with no state repository, as that of a user who syncs files alone, and with no git on the path,
    the database is made, written and read, a sync run takes its lock, and afterwards the state folder holds the
    folder of the GitHub sync and nothing else."""
    monkeypatch.setenv("PATH", str(tmp_path / "no-programs"))
    home = rp.state_folder(isolated)

    with syncdb.lock(False):
        db = syncdb.Db()
        db.register("notes", RAW, config_of("files"), FILES, None, None, {})
        db.keep_pair(FILES, Cached("/home/ada/issues/12-fix-x.md", "acme/work#41", {}, None))
        step = db.begin(1, "notes", DIGEST, WRITE, "ada")
        db.note(step, "done")
    listed = db.configs()
    db.close()

    assert shutil.which("git") is None
    assert [(each["name"], each["store"], each["repository"]) for each in listed] == [("notes", "files", None)]
    assert [path.name for path in home.iterdir()] == ["gh-sync"]
    assert sorted(path.name for path in (home / "gh-sync").iterdir()) == ["configs", "lock", "sync.db"]


def test_the_module_of_the_database_loads_no_module_that_reads_a_state_repository():
    """Loaded alone, the module has loaded of CoDuck only common, with the git.py that common imports, and the pure
    modules of the GitHub sync with what those may import: nothing of the state repository, its log of actions, its
    issues or its reviews."""
    listed = "import sys, coduck.syncdb; print(sorted(name for name in sys.modules if name.startswith('coduck.')))"
    loaded = subprocess.run([sys.executable, "-c", listed], capture_output=True, text=True, timeout=60, check=False)
    allowed = {f"coduck.{name}" for name in ("git", "common", "model", "tasks", "syncconfig", "syncvalues", "syncplan", "syncdb")}

    assert loaded.returncode == 0, loaded.stderr
    assert sorted(set(ast.literal_eval(loaded.stdout)) - allowed) == []
    assert "coduck.syncdb" in loaded.stdout


# Rule 676: no backup, upgrade or migration takes or touches it, and it is brought to a newer format when opened.


def test_state_backup_the_backup_script_and_a_migration_leave_the_folder_of_the_github_sync_alone(repo, coduck, isolated, tmp_path, clock):
    """With a database, a registered sync config, a lock and a folder of open items in gh-sync, coduck state backup,
    the backup script and coduck state migrate each end well, leave every file of that folder as it was, its bytes,
    its inode and its time, and put nothing of it into the folder of the backup."""
    folder = filled(clock)
    before = rp.kept(folder)
    by_command, by_script = tmp_path / "by-command", tmp_path / "by-script"

    command = coduck(tmp_path, "state", "backup", by_command, "default")
    script = backup_script(isolated, by_script)
    migrated = coduck(tmp_path, "state", "migrate")

    assert sorted(before) == ["configs/work.toml", "lock", "open/work/STATUS", "sync.db"]
    assert (command.status, script.returncode, migrated.status) == (0, 0, 0), command.err + script.stderr + migrated.err
    assert rp.kept(folder) == before
    assert (by_command / "state.bundle").is_file() and (by_script / "state" / "state.bundle").is_file()
    assert (names_below(by_command) | names_below(by_script)) & {"gh-sync", "sync.db", "configs", "work.toml", "lock", "open", "STATUS"} == set()


def test_the_backup_that_an_upgrade_takes_is_that_of_state_backup_and_takes_nothing_of_the_github_sync(repo, isolated, tmp_path, clock):
    """coduck upgrade is given the one function that coduck state backup runs, which backs up the state repository,
    leaves the folder of the GitHub sync as it was and copies nothing of it."""
    folder = filled(clock)
    before = rp.kept(folder)
    backup = tmp_path / "before-upgrade"
    tree = ast.parse(Path(cli.__file__).read_text())
    upgrades = [call for call in ast.walk(tree) if isinstance(call, ast.Call) and ast.unparse(call.func) == "upgrade.upgrade"]
    commands = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "backup_command"]

    try:
        with common.chosen(), git.remembering():
            where = cli.backed_up(backup)
    finally:
        git.end_batches()

    assert [ast.unparse(call.args[-1]) for call in upgrades] == ["backed_up"]
    assert ["backed_up(folder)" in ast.unparse(node) for node in commands] == [True]
    assert where == sf.state_path(isolated) and (backup / "state.bundle").is_file()
    assert rp.kept(folder) == before
    assert names_below(backup) & {"gh-sync", "sync.db", "configs", "work.toml", "lock", "open", "STATUS"} == set()


def test_a_database_is_raised_to_the_format_of_this_version_when_it_is_opened(isolated, tmp_path):
    """A database that is new, or that holds no table yet and states no format, holds the tables of format 1 once it
    was opened, states that format, and keeps a write ahead log; one opened at a path of its own keeps the sync
    configs beside it."""
    empty = tmp_path / "elsewhere" / "sync.db"
    empty.parent.mkdir()
    sqlite3.connect(empty).close()

    new, raised = syncdb.Db(), syncdb.Db(empty)
    raised.register("work", RAW, config_of(), STORE, "default", None, {})
    new.close()
    raised.close()

    for path in (syncdb.home() / "sync.db", empty):
        assert rows(path, "PRAGMA user_version") == [(1,)]
        assert rows(path, "PRAGMA journal_mode") == [("wal",)]
        assert [name for (name,) in rows(path, "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")] == TABLES
    assert (empty.parent / "configs" / "work.toml").read_bytes() == RAW
    assert not (syncdb.home() / "configs").exists()


def test_processes_that_open_a_new_database_at_one_moment_all_get_it(isolated):
    """Twelve processes that find no database and open it at the same moment each make or find it, in format 1, and
    each keeps its pair: none fails because another one was making the database."""
    moment = time.time() + 3
    openers = [subprocess.Popen([sys.executable, "-c", OPENER, str(moment), f"{number}-issue"], stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True) for number in range(12)]
    try:
        ended = [(opener.wait(timeout=90), opener.stderr.read() if opener.stderr is not None else "") for opener in openers]
    finally:
        for opener in openers:
            if opener.poll() is None:
                opener.kill()
                opener.wait()
    db = syncdb.Db()

    assert [(status, said.strip().rsplit("\n", 1)[-1]) for status, said in ended if status != 0] == []
    assert sorted(pair.local for pair in db.pairs(STORE)) == sorted(f"{number}-issue" for number in range(12))
    assert rows(db.path, "PRAGMA user_version") == [(1,)]


def test_a_database_of_a_newer_format_is_refused_in_words_that_name_it(isolated):
    """A database that states a format this version does not know is refused, in words that name the file and the
    two formats, and is left as it was."""
    syncdb.Db().close()
    path = syncdb.home() / "sync.db"
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA user_version = 2")
    connection.close()
    before = path.read_bytes()

    with pytest.raises(common.Refused) as refused:
        syncdb.Db()

    assert str(refused.value) == f"the database of the GitHub sync {path} is in format 2, written by a newer CoDuck; this version reads and writes format 1 alone"
    assert path.read_bytes() == before


def test_a_file_that_is_no_database_is_refused_and_left_as_it_was(isolated):
    path = syncdb.home() / "sync.db"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"no database at all, but long enough to be read as one: " + b"x" * 200)
    before = path.read_bytes()

    with pytest.raises(common.Refused) as refused:
        syncdb.Db()

    assert str(refused.value).startswith(f"{path} is no database of the GitHub sync: ")
    assert path.read_bytes() == before


# Rule 677: the sync log only grows, and what became of a step is read from its last entry.


def test_no_entry_of_the_sync_log_is_changed_removed_or_replaced(isolated, clock):
    """An UPDATE and a DELETE on the log fail, and so does an INSERT that would take the place of an entry, for the
    database's own connection and for any other, whatever rows they name, and the log holds what it held. An entry
    is still added after them."""
    db = syncdb.Db()
    step = db.begin(8, "work", DIGEST, WRITE, "ada")
    db.note(step, "done")
    held = db.log("work")
    other = sqlite3.connect(db.path, isolation_level=None)
    refusals = []
    in_place_of = "INTO log (seq, at, config, digest, step_id, step, before, after, result) VALUES ({seq}, 'later', 'work', 'none', 1, 'write-github', 'null', 'null', 'failed')"
    statements = ("UPDATE log SET result = 'failed'", "UPDATE log SET answer = 'x' WHERE seq = 1", "DELETE FROM log", "DELETE FROM log WHERE seq = 2", "INSERT OR REPLACE " + in_place_of.format(seq=1), "REPLACE " + in_place_of.format(seq=2))

    for statement in statements:
        for connection in (db.connection, other):
            with pytest.raises(sqlite3.DatabaseError) as refused:
                connection.execute(statement)
            refusals.append(str(refused.value))
    other.close()

    assert refusals == [f"the sync log only grows: no entry is {word}" for word in ("changed", "removed", "replaced") for _ in range(4)]
    assert db.log("work") == held == [entry(1, 1, "begun"), entry(2, 1, "done")]
    assert (db.begin(8, "work", DIGEST, WRITE, "ada"), [each["seq"] for each in db.log("work")]) == (2, [1, 2, 3])


def test_a_step_is_its_first_entry_and_the_entries_noted_after_it(isolated, clock):
    """begin writes the first entry of a step, which says what the step is about to do: when and in which sync run,
    the sync config by its name and its digest, the step, the local issue and its twin, the sync attribute with its
    value before and after, where it creates, the login, and that it has begun. note writes each next entry, which
    holds what the last one held but for what the call gives: what it says of the step, the answer, the value
    after, the local issue, the twin, the sync run and the login. A set is kept as a sorted list. A value after of
    None is a value, as where no milestone is left: the entry holds it, while a note that gives no value after keeps
    the one of the entry before."""
    db = syncdb.Db()
    write = db.begin(8, "work", DIGEST, WRITE, "ada")
    create = db.begin(8, "work", DIGEST, CREATE, "ada")
    clock.now = T1
    db.note(create, "answered", github="acme/work#57")
    db.note(write, "failed", "HTTP 422: Validation Failed")
    clock.now = T2
    db.note(create, "done", after={"title": "Add y", "labels": frozenset({"api"})}, run=9, login="grace", local="13-add-y-too")
    milestone = db.begin(9, "work", DIGEST, Step("write-github", "12-fix-x", "acme/work#41", "milestone", None, "v1", None, None), "ada")
    db.note(milestone, "answered")
    db.note(milestone, "done", after=None)
    created = {"step": "create-github", "local": "13-add-y", "github": None, "attribute": None, "before": None, "after": {"title": "Add y", "labels": ["api", "bug"]}, "where": "acme/work"}
    planned = {"at": T2, "run": 9, "attribute": "milestone", "before": None, "after": "v1"}

    assert (write, create, milestone) == (1, 2, 3)
    assert db.log("work") == [
        entry(1, 1, "begun"),
        entry(2, 2, "begun", **created),
        entry(3, 2, "answered", **created | {"at": T1, "github": "acme/work#57"}),
        entry(4, 1, "failed", at=T1, answer="HTTP 422: Validation Failed"),
        entry(5, 2, "done", **created | {"at": T2, "github": "acme/work#57", "local": "13-add-y-too", "after": {"title": "Add y", "labels": ["api"]}, "run": 9, "login": "grace"}),
        entry(6, 3, "begun", **planned),
        entry(7, 3, "answered", **planned),
        entry(8, 3, "done", **planned | {"after": None}),
    ]


def test_a_step_that_changes_neither_side_is_one_entry_that_says_done(isolated, clock):
    db = syncdb.Db()
    step = db.begin(8, "work", DIGEST, Step("conflict", "12-fix-x", "acme/work#41", "title", "Fix x", "Fix y", None, None), None, result="done")

    assert db.log("work") == [entry(1, step, "done", step="conflict", after="Fix y", login=None)]
    assert db.open_steps(None) == []


def test_what_became_of_a_step_is_read_from_its_last_entry(isolated, clock):
    """An open step is one whose last entry says neither done nor failed. open_steps gives each open step with its
    entries in their order, the steps in the order they began, for one sync config or for all of them; a step that
    was answered is open still, and one that is done or failed is not. The last entry alone counts: a step with an
    entry that says failed or done is open where a later entry says answered or begun, and is given with all its
    entries, and a step whose last entry says done is not open, whatever its earlier entries say."""
    db = syncdb.Db()
    begun = db.begin(8, "work", DIGEST, WRITE, "ada")
    answered = db.begin(8, "work", DIGEST, CREATE, "ada")
    done = db.begin(8, "work", DIGEST, WRITE, "ada")
    failed = db.begin(8, "work", DIGEST, WRITE, "ada")
    other = db.begin(3, "notes", DIGEST, WRITE, "ada")
    tried = db.begin(8, "work", DIGEST, WRITE, "ada")
    taken = db.begin(8, "work", DIGEST, WRITE, "ada")
    db.note(answered, "answered", github="acme/work#57")
    db.note(done, "answered")
    db.note(done, "done")
    db.note(failed, "failed", "HTTP 422")
    db.note(tried, "failed", "HTTP 502")
    db.note(tried, "answered")
    db.note(taken, "done")
    db.note(taken, "begun")
    again = [(tried, ["begun", "failed", "answered"]), (taken, ["begun", "done", "begun"])]

    assert results(db.open_steps("work")) == [(begun, ["begun"]), (answered, ["begun", "answered"]), *again]
    assert results(db.open_steps("notes")) == [(other, ["begun"])]
    assert results(db.open_steps(None)) == [(begun, ["begun"]), (answered, ["begun", "answered"]), (other, ["begun"]), *again]
    assert results(db.open_steps("gone")) == []
    assert db.open_steps("work")[1] == [each for each in db.log("work") if each["step_id"] == answered]
    assert db.open_steps("work")[2] == [each for each in db.log("work") if each["step_id"] == tried]

    db.note(begun, "done")
    db.note(answered, "failed", "gh: no answer")
    db.note(other, "answered")
    db.note(tried, "done")

    assert results(db.open_steps(None)) == [(other, ["begun", "answered"]), (taken, ["begun", "done", "begun"])]


def test_an_entry_says_of_its_step_one_of_four_words(isolated, clock):
    """What an entry says of its step is begun, answered, done or failed. Any other word, which would leave the step
    open for good, is refused for a first entry and for a next one, and the log holds no entry more."""
    db = syncdb.Db()
    step = db.begin(8, "work", DIGEST, WRITE, "ada")
    refusals = []

    for write in (lambda: db.begin(8, "work", DIGEST, WRITE, "ada", result="ok"), lambda: db.note(step, "Done"), lambda: db.note(step, "")):
        with pytest.raises(ValueError) as refused:
            write()
        refusals.append(str(refused.value))

    assert refusals == [f"an entry of the sync log says of its step one of begun, answered, done, failed, not {word!r}" for word in ("ok", "Done", "")]
    assert db.log(None) == [entry(1, step, "begun")]
    assert not db.connection.in_transaction
    assert db.begin(8, "work", DIGEST, WRITE, "ada") == 2


def test_the_id_of_a_step_is_the_largest_so_far_plus_one(isolated, clock):
    """Step ids are one sequence for every sync config and every process: a new step takes the largest id the log
    holds plus one, also where another connection wrote the last one, and a note takes none."""
    db, other = syncdb.Db(), syncdb.Db()
    ids = [db.begin(8, "work", DIGEST, WRITE, "ada"), other.begin(3, "notes", DIGEST, WRITE, "ada")]
    db.note(ids[0], "answered")
    db.note(ids[0], "done")
    ids.append(other.begin(3, "notes", DIGEST, CREATE, "ada"))
    ids.append(db.begin(9, "work", DIGEST, WRITE, "ada"))

    assert ids == [1, 2, 3, 4]
    assert [(each["seq"], each["step_id"]) for each in db.log(None)] == [(1, 1), (2, 2), (3, 1), (4, 1), (5, 3), (6, 4)]
    with pytest.raises(ValueError, match="the sync log holds no step 9"):
        db.note(9, "done")


def test_the_log_of_a_sync_config_is_read_from_a_time_on(isolated, clock):
    """log gives the entries of one sync config in the order they were written, or of every sync config; with a time
    it keeps the entries written at that time or later, the time read as an instant, in whatever offset it is
    written. A time that is none is refused."""
    db = syncdb.Db()
    first = db.begin(8, "work", DIGEST, WRITE, "ada")
    db.begin(3, "notes", DIGEST, WRITE, "ada")
    clock.now = T1
    db.note(first, "answered")
    clock.now = T2
    db.note(first, "done")

    assert [each["seq"] for each in db.log("work")] == [1, 3, 4]
    assert [each["seq"] for each in db.log("notes")] == [2]
    assert [each["seq"] for each in db.log(None)] == [1, 2, 3, 4]
    assert [each["seq"] for each in db.log("work", T1)] == [3, 4]
    assert [each["seq"] for each in db.log("work", "2026-12-15T17:03:37+01:00")] == [4]
    assert [each["seq"] for each in db.log("work", "2026-12-15T16:03:36")] == [3, 4]
    assert db.log("work", "2026-12-16T00:00:00+00:00") == []
    with pytest.raises(common.Refused, match="'yesterday' is no time"):
        db.log("work", "yesterday")


def test_the_sync_log_keeps_of_a_text_the_number_of_its_lines_and_its_digest(isolated, clock):
    """No entry ever leaves the sync log, so it holds no text: the value of the sync attribute text, before or after
    a step, alone or among the values of a create, and the value after that a later entry gives, is kept as the
    number of its lines and the SHA-256 of it, the form in which the output with -j gives a text. A value given in
    that form already is kept as it is, and no file of the database holds a word of the texts."""
    db = syncdb.Db()
    old, new = "One.\nTwo.", "One.\nTwo.\nThree, which no log may hold."
    write = db.begin(8, "work", DIGEST, Step("write-github", "12-fix-x", "acme/work#41", "text", old, new, None, None), "ada")
    db.begin(8, "work", DIGEST, Step("create-github", "13-add-y", None, None, None, {"title": "Add y", "text": new}, "acme/work", None), "ada")
    db.note(write, "done", after=old)
    db.begin(8, "work", DIGEST, Step("write-local", "12-fix-x", "acme/work#41", "text", lines_and_digest(old), lines_and_digest(new), None, None), "ada")
    kept = [(each["before"], each["after"]) for each in db.log("work")]
    db.close()

    assert (lines_and_digest(old)["lines"], lines_and_digest(new)["lines"]) == (2, 3)
    assert kept == [
        (lines_and_digest(old), lines_and_digest(new)),
        (None, {"title": "Add y", "text": lines_and_digest(new)}),
        (lines_and_digest(old), lines_and_digest(old)),
        (lines_and_digest(old), lines_and_digest(new)),
    ]
    assert [syncvalues.described("text", text) for text in (old, new)] == [lines_and_digest(old), lines_and_digest(new)]
    assert [path.name for path in syncdb.home().iterdir() if path.is_file() and b"no log may hold" in path.read_bytes()] == []


def test_an_entry_and_what_the_pairs_cache_holds_are_committed_together(isolated, clock):
    """Inside one transaction the entry that says a step is done and the pair it leaves are written together or not
    at all: where the pair is refused, the step stays open. Every write of the database made inside a transaction is
    a part of it."""
    db = syncdb.Db()
    db.keep_pair(STORE, Cached("12-fix-x", "acme/work#41", {}, None))
    step = db.begin(8, "work", DIGEST, CREATE, "ada")

    with pytest.raises(sqlite3.IntegrityError), db.transaction():
        db.note(step, "done", github="acme/work#41")
        db.keep_pair(STORE, Cached("13-add-y", "acme/work#41", {}, None))
    refused = (results(db.open_steps("work")), db.pairs(STORE))
    with db.transaction() as connection:
        db.note(step, "done", github="acme/work#57")
        db.keep_pair(STORE, Cached("13-add-y", "acme/work#57", {}, None))
        inside = connection.in_transaction

    assert refused == ([(step, ["begun"])], [Cached("12-fix-x", "acme/work#41", {}, None)])
    assert inside and not db.connection.in_transaction
    assert (db.open_steps("work"), [pair.local for pair in db.pairs(STORE)]) == ([], ["12-fix-x", "13-add-y"])


# Rule 678: one sync run at a time, through the lock, and a process that only reads is not refused meanwhile.


def test_one_sync_run_goes_at_a_time_and_a_reader_is_not_refused_meanwhile(isolated, tmp_path, clock):
    """While another process holds the lock, a sync run that does not wait is refused as Busy, in words that say why,
    and one that waits gets the lock once the holder let it go. Meanwhile this process opens the database and reads
    the log and the pairs, also while the holder has a transaction open, whose entry it reads once it is committed."""
    db = syncdb.Db()
    db.keep_pair(STORE, Cached("12-fix-x", "acme/work#41", {}, None))
    db.begin(8, "work", DIGEST, WRITE, "ada")
    db.close()
    got = tmp_path / "got"
    holder = subprocess.Popen([sys.executable, "-c", HOLDER], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    waiter = None
    assert holder.stdin is not None and holder.stdout is not None
    try:
        assert holder.stdout.readline() == "held\n"
        with pytest.raises(syncdb.Busy) as busy, syncdb.lock(False):
            pass
        reader = syncdb.Db()
        while_open = ([each["seq"] for each in reader.log("work")], reader.pairs(STORE), reader.open_steps(None) != [])
        waiter = subprocess.Popen([sys.executable, "-c", WAITER, str(got)], stdin=subprocess.DEVNULL)
        holder.stdin.write("\n")
        holder.stdin.flush()
        assert holder.stdout.readline() == "committed\n"
        between = [each["seq"] for each in reader.log("work")]
        time.sleep(0.5)
        waited = (got.exists(), waiter.poll())
        holder.stdin.write("\n")
        holder.stdin.flush()
        until(got.exists, what="the lock of the sync run that waits")
        ended = (holder.wait(timeout=20), waiter.wait(timeout=20))
    finally:
        for process in (holder, waiter):
            if process is not None and process.poll() is None:
                process.kill()
                process.wait()

    assert isinstance(busy.value, common.Refused)
    assert str(busy.value) == "another sync run goes on this machine, and one goes at a time; run this one once it has ended"
    assert while_open == ([1], [Cached("12-fix-x", "acme/work#41", {}, None)], True)
    assert between == [1, 2]
    assert waited == (False, None)
    assert ended == (0, 0)
    with syncdb.lock(False):
        pass


def test_the_lock_is_free_once_its_holder_is_gone_and_its_holder_takes_it_again(isolated):
    """A holder that is killed leaves the lock free, since the lock is the file's and no record. Inside the lock the
    same thread takes it again, waiting or not, and holds it until the outermost block ends."""
    holder = subprocess.Popen([sys.executable, "-c", HOLDER], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert holder.stdout is not None
    try:
        assert holder.stdout.readline() == "held\n"
    finally:
        holder.kill()
        holder.wait()
    probe = "import sys\nfrom coduck import syncdb\ntry:\n    with syncdb.lock(False):\n        pass\nexcept syncdb.Busy:\n    sys.exit(3)\n"

    with syncdb.lock(False):
        with syncdb.lock(True), syncdb.lock(False):
            inside = subprocess.run([sys.executable, "-c", probe], timeout=60, check=False).returncode
        still = subprocess.run([sys.executable, "-c", probe], timeout=60, check=False).returncode
    after = subprocess.run([sys.executable, "-c", probe], timeout=60, check=False).returncode

    assert (inside, still, after) == (3, 3, 0)
    assert (syncdb.home() / "lock").read_bytes() == b""


# Rule 679: the issue statuses of each repository, and the id that a sync config knows a status by.


def test_the_statuses_of_a_repository_are_kept_with_id_number_name_and_category(isolated, clock):
    """keep_statuses keeps the list of a repository as it was read, each status with its id, its number, its name
    and its category, in its order, and a second call replaces the list. statuses gives None for a repository that
    has no issue statuses and for one whose list was never read; the lists of every repository read tell the two
    apart."""
    db = syncdb.Db()
    db.keep_statuses("acme/work", (BACKLOG, TODO, DONE))
    db.keep_statuses("acme/plain", None)
    first = db.statuses("acme/work")
    clock.now = T1
    renamed = (Status("S_3", 3, "Next", "todo"), Status("S_9", None, "Blocked", "todo"), BACKLOG)
    db.keep_statuses("acme/work", renamed)

    assert first == (BACKLOG, TODO, DONE)
    assert db.statuses("acme/work") == renamed
    assert (db.statuses("acme/plain"), db.statuses("acme/never-read")) == (None, None)
    assert db.status_lists() == {"acme/plain": None, "acme/work": renamed}
    assert rows(db.path, "SELECT repo, id, number, name, category FROM statuses ORDER BY rowid") == [("acme/work", "S_3", 3, "Next", "todo"), ("acme/work", "S_9", None, "Blocked", "todo"), ("acme/work", "S_1", 1, "Backlog", "backlog")]
    assert rows(db.path, "SELECT repo, has_statuses, read_at FROM repositories ORDER BY repo") == [("acme/plain", 0, T0), ("acme/work", 1, T1)]

    db.keep_statuses("acme/work", None)
    db.keep_statuses("acme/plain", (TODO,))

    assert db.status_lists() == {"acme/plain": (TODO,), "acme/work": None}


def test_a_sync_config_stays_bound_to_the_id_that_the_name_of_a_status_had_when_it_was_first_read(isolated, clock):
    """Registering binds the names of the issue statuses given to their ids for the repository that the sync config
    names, the one whose issues it syncs, or else the one it creates twins in. bind binds names for another
    repository, the first time a sync run meets it, and never replaces a binding that exists; a rename on GitHub,
    which the kept list follows, leaves the binding as it was. Nothing is bound for a repository until a name is."""
    db = syncdb.Db()
    db.keep_statuses("acme/work", (BACKLOG, TODO))
    db.register("work", RAW, config_of(), STORE, "default", None, {"Backlog": "S_1", "Todo": "S_3"})
    db.register("board", RAW, config_of(repo=None, create_repo="acme/board"), STORE, "default", None, {"Backlog": "B_1"})
    db.register("plain", RAW, config_of(repo="acme/plain"), STORE, "default", None, {})
    unbound = db.bound("work", "acme/other")
    db.bind("work", "acme/other", {"Backlog": "T_1"})
    db.bind("work", "acme/other", {"Backlog": "T_9", "Done": "T_6"})
    db.bind("work", "acme/work", {"Todo": "S_30", "Done": "S_6"})
    db.keep_statuses("acme/work", (Status("S_1", 1, "Triage", "backlog"), Status("S_3", 3, "Next", "todo")))

    assert unbound is None
    assert db.bound("work", "acme/work") == {"Backlog": "S_1", "Todo": "S_3", "Done": "S_6"}
    assert db.bound("work", "acme/other") == {"Backlog": "T_1", "Done": "T_6"}
    assert (db.bound("board", "acme/board"), db.bound("board", "acme/work")) == ({"Backlog": "B_1"}, None)
    assert (db.bound("plain", "acme/plain"), db.bound("gone", "acme/work")) == (None, None)


def test_the_statuses_of_a_repository_are_read_again_where_a_read_shows_one_the_list_lacks(isolated, tmp_path):
    """The database holds the list of a repository as it was last read, at the registration: Backlog and Todo. A
    sync run that reads an issue in the status Blocked, which that list lacks, lists the statuses of the repository
    again and keeps the new list, with Blocked. What stands in for GitHub holds the repository acme/work with the
    statuses Backlog, Todo and Blocked, and in it an issue of the sync set in the status Blocked."""
    sync = gs.started(tmp_path)
    store = gs.seeded(isolated, {})
    sync.github.repo(gs.REPO, statuses=("Backlog", "Todo"))
    sync.registered("work", gs.coduck_config())
    first = syncdb.Db().statuses(gs.REPO)
    blocked = sync.github.add_status(gs.REPO, "Blocked", "planned")
    sync.github.issue(gs.REPO, "Search is slow", status="Blocked")

    ran = sync.run(tmp_path, "gh", "sync", "run", "-y", "work")

    assert ran.status == 0, ran.err
    assert first == (Status("S_2", None, "Backlog", "backlog"), Status("S_3", None, "Todo", "planned"))
    assert syncdb.Db().statuses(gs.REPO) == (*first, Status(blocked, None, "Blocked", "planned"))
    assert "state: inbox\n" in sf.file_at(store, "issues/1-search-is-slow.md")


def test_the_statuses_of_a_repository_are_read_again_where_a_write_by_id_is_refused(isolated, tmp_path):
    """A sync config knows Todo by the id it had when the list was first read, S_3. Where the repository has lost
    that status since, GitHub refuses the write of it by its id, and the sync run then lists the statuses of the
    repository again and keeps the new list, without Todo. What stands in for GitHub holds the repository acme/work,
    which has the status Backlog alone by then and refuses a write of S_3, and the twin in Backlog; the local issue
    took the state todo after the sync base."""
    sync = gs.started(tmp_path)
    sync.github.repo(gs.REPO, statuses=("Backlog", "Todo"))
    twin = sync.github.issue(gs.REPO, "Fold accents")
    store = gs.seeded(isolated, {"1-fold-accents": sf.issue("Fold accents", product=gs.PRODUCT, state="inbox", twin=twin)})
    sync.registered("work", gs.coduck_config())
    paired = sync.run(tmp_path, "gh", "sync", "run", "-y", "work")
    bound = syncdb.Db().bound("work", gs.REPO)
    with sync.github.changing() as hub:
        hub["repos"][gs.REPO]["statuses"] = [one for one in hub["repos"][gs.REPO]["statuses"] if one["name"] != "Todo"]
    sf.hand_commit(store, {"issues/1-fold-accents.md": sf.issue("Fold accents", product=gs.PRODUCT, state="todo", twin=twin)}, when=None)

    refused = sync.run(tmp_path, "gh", "sync", "run", "-y", "work")

    assert (paired.status, refused.status) == (0, 3), paired.err + refused.err
    assert bound == {"Backlog": "S_2", "Todo": "S_3"}
    assert [one.body["variables"]["status"] for one in sync.github.requests() if one.op == "set-status" and isinstance(one.body, dict)] == ["S_3"]
    assert syncdb.Db().statuses(gs.REPO) == (Status("S_2", None, "Backlog", "backlog"),)
    assert sync.github.state_of(twin)["status"] == "Backlog"


# The registered sync configs.


def test_a_sync_config_is_registered_once_under_its_name_with_its_file_beside_the_database(isolated, clock):
    """Registering keeps the bytes given as configs/NAME.toml beside the database and a row with the digest of those
    bytes, the kind, the store with its key, the state repository, the time and the sync config it replaces. A name
    that exists is refused, before it is retired and after, in words that say what to do, and its file, its row and
    what it bound stay as they were. Retiring keeps the time it was first retired, and is refused for a name that
    is not registered."""
    db = syncdb.Db()
    files = syncdb.home() / "configs"
    db.register("work", RAW, config_of(), STORE, "default", None, {})
    clock.now = T1
    db.register("notes", RAW + b"# of files\n", config_of("files"), FILES, None, "work", {})
    again = []
    for name in ("work", "notes"):
        with pytest.raises(common.Refused) as refused:
            db.register(name, b"another text\n", config_of(), STORE, "default", None, {})
        again.append(str(refused.value))
        db.retire(name)
        clock.now = T2
    db.retire("work")
    for name in ("work", "notes"):
        with pytest.raises(common.Refused) as refused:
            db.register(name, b"a text for a retired name\n", config_of(), STORE, "default", None, {"Backlog": "S_1"})
        again.append(str(refused.value))
    with pytest.raises(common.Refused) as unknown:
        db.retire("gone")
    row = {"name": "work", "digest": digest_of(RAW), "kind": "product", "store": "coduck", "store_key": STORE, "repository": "default", "registered": T0, "retired": T1, "replaces": None, "agreed": None}

    assert again == [f"a sync config {name} is registered already, and a sync config never changes; coduck gh sync new -r {name} NAME FILE registers a file under a new name in its place" for name in ("work", "notes")] * 2
    assert (db.bound("work", "acme/work"), db.bound("notes", "acme/work")) == (None, None)
    assert str(unknown.value) == "there is no sync config gone; coduck gh sync list lists them"
    assert db.configs() == [row | {"name": "notes", "digest": digest_of(RAW + b"# of files\n"), "store": "files", "store_key": FILES, "repository": None, "registered": T1, "retired": T2, "replaces": "work"}, row]
    assert sorted(path.name for path in files.iterdir()) == ["notes.toml", "work.toml"]
    assert ((files / "work.toml").read_bytes(), (files / "notes.toml").read_bytes()) == (RAW, RAW + b"# of files\n")


@pytest.mark.parametrize("name", ["", ".", "..", ".hidden", "a/b", "../work", "a\nb", "a\x00b"])
def test_a_name_that_is_no_name_of_a_file_is_not_registered(isolated, name):
    db = syncdb.Db()

    with pytest.raises(common.Refused) as refused:
        db.register(name, RAW, config_of(), STORE, "default", None, {})

    assert str(refused.value) == f"{name!r} is no name of a sync config: a name is one name of a file, without a slash or a control character and not starting with a dot"
    assert db.configs() == []
    assert not (syncdb.home() / "configs").exists()


@pytest.mark.parametrize(("first", "second"), [("work", "Work"), ("Work", "WORK"), (COMPOSED, DECOMPOSED), (DECOMPOSED, CAPITALS)])
def test_a_name_that_differs_from_a_registered_one_in_case_or_form_alone_is_not_registered(isolated, clock, first, second):
    """A file system that ignores the case of a letter, or the form in which an accented one is written, as that of
    macOS does, takes two such names for one file, so that the second registration would write over the sync config
    of the first. It is refused on every machine alike, in words that name the registered one, also once that one
    is retired, and the file and the row of the first stay as they were."""
    db = syncdb.Db()
    files = syncdb.home() / "configs"
    db.register(first, RAW, config_of(), STORE, "default", None, {})
    refusals = []

    for _ in range(2):
        with pytest.raises(common.Refused) as refused:
            db.register(second, b"another text\n", config_of(), STORE, "default", None, {"Backlog": "S_1"})
        refusals.append(str(refused.value))
        db.retire(first)

    assert refusals == [f"a sync config {first} is registered already, and {second} differs from it only in the case or the form of its letters, which a file system may take for one name; register the file under another name"] * 2
    assert [(each["name"], each["digest"]) for each in db.configs()] == [(first, digest_of(RAW))]
    assert [unicodedata.normalize("NFC", path.name) for path in files.iterdir()] == [unicodedata.normalize("NFC", f"{first}.toml")]
    assert db.file_of(first).read_bytes() == RAW
    assert db.bound(second, "acme/work") is None


def test_a_stop_while_registering_leaves_no_row_without_its_file(isolated, clock):
    """The file is written before the row, in one transaction: where the file cannot be written nothing is
    registered, and where the transaction ends without its commit the file may stay while no row does, and the name
    is free for the next registration, which replaces the file."""
    db = syncdb.Db()
    files = syncdb.home() / "configs"
    files.write_text("no folder")
    with pytest.raises(OSError):
        db.register("work", RAW, config_of(), STORE, "default", None, {"Backlog": "S_1"})
    unwritten = (db.configs(), db.bound("work", "acme/work"))
    files.unlink()

    with pytest.raises(RuntimeError, match="stopped"), db.transaction():
        db.register("work", RAW, config_of(), STORE, "default", None, {"Backlog": "S_1"})
        raise RuntimeError("stopped")
    stopped = (db.configs(), db.bound("work", "acme/work"), (files / "work.toml").read_bytes())
    db.register("work", RAW + b"# again\n", config_of(), STORE, "default", None, {})

    assert unwritten == ([], None)
    assert stopped == ([], None, RAW)
    assert [each["digest"] for each in db.configs()] == [digest_of(RAW + b"# again\n")]
    assert [path.name for path in files.iterdir()] == ["work.toml"]
    assert (files / "work.toml").read_bytes() == RAW + b"# again\n"


# The pairs cache.


def test_a_twin_is_named_by_one_pair_of_a_local_issue_store(isolated):
    """A second pair of one local issue store that names the twin of another is refused, and the pairs stay as they
    were; another local issue store takes a pair with that twin."""
    db = syncdb.Db()
    db.keep_pair(STORE, Cached("12-fix-x", "acme/work#41", {}, None))

    with pytest.raises(sqlite3.IntegrityError):
        db.keep_pair(STORE, Cached("13-add-y", "acme/work#41", {}, None))
    db.keep_pair(FILES, Cached("/home/ada/issues/13-add-y.md", "acme/work#41", {}, None))
    db.keep_pair(STORE, Cached("13-add-y", "acme/work#57", {}, None))
    with pytest.raises(sqlite3.IntegrityError):
        db.keep_pair(STORE, Cached("12-fix-x", "acme/work#57", {}, None))

    assert db.pairs(STORE) == [Cached("12-fix-x", "acme/work#41", {}, None), Cached("13-add-y", "acme/work#57", {}, None)]
    assert db.pairs(FILES) == [Cached("/home/ada/issues/13-add-y.md", "acme/work#41", {}, None)]
    assert db.pairs("coduck:team") == []


def test_a_pair_keeps_its_sync_base_with_both_halves(isolated):
    """The sync base of a pair comes back as it was kept, each sync attribute with the value of each side: a text
    whole, labels and assignees as sets, a milestone that is none, and a state in the words of each side. In the
    database it is JSON, each sync attribute as its two halves and a set as a sorted list. Keeping a pair again
    replaces it, and a dropped pair is gone, while dropping one that is not there does nothing."""
    db = syncdb.Db()
    base = {
        "title": Base("Fix x", "Fix x"),
        "text": Base("One.\n\nTwo.", "One.\n\nTwo."),
        "state": Base("paused", "S_3"),
        "labels": Base(frozenset({"bug", "api"}), frozenset({"defect", "api"})),
        "assignees": Base(frozenset(), frozenset({"ada"})),
        "milestone": Base(None, None),
        "projects": Base(True, False),
    }
    db.keep_pair(FILES, Cached("/home/ada/archive/12-fix-x.md", "acme/work#41", base, "/home/ada/issues/12-fix-x.md"))
    kept = db.pairs(FILES)
    stored = [(local, twin, json.loads(text), archived) for local, twin, text, archived in rows(db.path, "SELECT local, twin, base, archived_from FROM pairs")]
    db.keep_pair(FILES, Cached("/home/ada/archive/12-fix-x.md", "acme/work#57", {"title": Base("Fix x and y", "Fix x and y")}, None))
    db.keep_pair(FILES, Cached("/home/ada/issues/13-add-y.md", "acme/work#58", {}, None))
    replaced = db.pairs(FILES)
    db.drop_pair(FILES, "/home/ada/archive/12-fix-x.md")
    db.drop_pair(FILES, "/home/ada/gone.md")
    db.drop_pair(STORE, "/home/ada/issues/13-add-y.md")

    assert kept == [Cached("/home/ada/archive/12-fix-x.md", "acme/work#41", base, "/home/ada/issues/12-fix-x.md")]
    assert stored[0][:2] == ("/home/ada/archive/12-fix-x.md", "acme/work#41") and stored[0][3] == "/home/ada/issues/12-fix-x.md"
    assert stored[0][2] == {
        "title": {"local": "Fix x", "github": "Fix x"},
        "text": {"local": "One.\n\nTwo.", "github": "One.\n\nTwo."},
        "state": {"local": "paused", "github": "S_3"},
        "labels": {"local": ["api", "bug"], "github": ["api", "defect"]},
        "assignees": {"local": [], "github": ["ada"]},
        "milestone": {"local": None, "github": None},
        "projects": {"local": True, "github": False},
    }
    assert replaced == [Cached("/home/ada/archive/12-fix-x.md", "acme/work#57", {"title": Base("Fix x and y", "Fix x and y")}, None), Cached("/home/ada/issues/13-add-y.md", "acme/work#58", {}, None)]
    assert db.pairs(FILES) == [Cached("/home/ada/issues/13-add-y.md", "acme/work#58", {}, None)]


# What the GitHub sync last read of GitHub.


def test_an_issue_read_on_github_is_kept_with_the_values_it_had(isolated, clock):
    """An issue is kept by its address with its repository, its node id, the tag of its answer, its values, its
    author, the time GitHub last changed it, the GitHub Projects it is an item of and the time it was read, and
    comes back with its sets as sets; in the database a set is a sorted list. A later read replaces it, and an
    address that was never read gives None."""
    db = syncdb.Db()
    values = {"title": "Fix x", "text": "One.\n\nTwo.", "state": "S_3", "labels": frozenset({"bug", "api"}), "assignees": frozenset({"ada"}), "milestone": None}
    issue = Remote("acme/work#41", values, "I_41", "ada", "2026-12-15T16:00:00Z", frozenset({"orgs/acme/projects/7", "orgs/acme/projects/2"}))
    db.keep_remote(issue, 'W/"abc"')
    first = db.remote("acme/work#41")
    stored = [(json.loads(kept), json.loads(projects)) for kept, projects in rows(db.path, 'SELECT "values", projects FROM github_issues')]
    clock.now = T1
    db.keep_remote(Remote("acme/work#41", values | {"title": "Fix x and y", "labels": frozenset()}, "I_41", "ada", "2026-12-15T16:03:00Z", frozenset()), None)

    kept = {"address": "acme/work#41", "repo": "acme/work", "node_id": "I_41", "etag": 'W/"abc"', "values": values, "author": "ada", "updated": "2026-12-15T16:00:00Z", "projects": issue.projects, "read_at": T0}
    assert first == kept
    assert stored == [(values | {"labels": ["api", "bug"], "assignees": ["ada"]}, ["orgs/acme/projects/2", "orgs/acme/projects/7"])]
    assert db.remote("acme/work#41") == kept | {"etag": None, "values": values | {"title": "Fix x and y", "labels": frozenset()}, "updated": "2026-12-15T16:03:00Z", "projects": frozenset(), "read_at": T1}
    assert db.remote("acme/work#42") is None
    assert [kept[field.name] for field in dataclasses.fields(Remote)] == [getattr(issue, field.name) for field in dataclasses.fields(Remote)]


def test_the_time_up_to_which_a_sync_config_has_read_a_source_is_kept_with_its_tag(isolated):
    db = syncdb.Db()
    never = db.read_of("work", "acme/work")
    db.keep_read("work", "acme/work", "2026-12-15T16:02:35Z", 'W/"abc"')
    db.keep_read("work", "orgs/acme/projects/7", "2026-12-15T16:00:00Z", None)
    db.keep_read("notes", "acme/work", "2026-12-01T00:00:00Z", None)
    first = db.read_of("work", "acme/work")
    db.keep_read("work", "acme/work", "2026-12-15T16:09:00Z", None)

    assert never == (None, None)
    assert first == ("2026-12-15T16:02:35Z", 'W/"abc"')
    assert db.read_of("work", "acme/work") == ("2026-12-15T16:09:00Z", None)
    assert db.read_of("work", "orgs/acme/projects/7") == ("2026-12-15T16:00:00Z", None)
    assert db.read_of("notes", "acme/work") == ("2026-12-01T00:00:00Z", None)


# What waits: the choices, the failures and the open items.


def test_the_choice_for_an_open_item_waits_until_it_is_dropped(isolated, clock):
    """wait keeps a choice of the user by local issue store, local issue, sync attribute and kind, with the side
    taken and the text of a file, whole; a later choice of the same kind for the same sync attribute takes its
    place, and one for the pair as a whole, which names no sync attribute, stands beside those that name one.
    waiting gives the choices of one store in the order they were made, and a dropped one is gone."""
    db = syncdb.Db()
    db.wait(STORE, "12-fix-x", "title", "take", "local", None)
    db.wait(STORE, "12-fix-x", "text", "take", "file", "One.\n\nTwo, as I want it.\n")
    db.wait(STORE, "12-fix-x", None, "retry", None, None)
    db.wait(FILES, "/home/ada/issues/13-add-y.md", "title", "take", "github", None)
    clock.now = T1
    db.wait(STORE, "12-fix-x", "title", "take", "github", None)
    db.wait(STORE, "12-fix-x", None, "retry", None, None)
    db.wait(STORE, "12-fix-x", "title", "retry", None, None)
    choice = {"local": "12-fix-x", "attribute": "title", "kind": "take", "side": "github", "text": None, "at": T1}
    kept = [
        choice | {"attribute": "text", "side": "file", "text": "One.\n\nTwo, as I want it.\n", "at": T0},
        choice,
        choice | {"attribute": None, "kind": "retry", "side": None},
        choice | {"kind": "retry", "side": None},
    ]
    first = db.waiting(STORE)
    db.drop_waiting(STORE, "12-fix-x", "title")
    db.drop_waiting(STORE, "12-fix-x", None)
    db.drop_waiting(STORE, "13-gone", "title")

    assert first == kept
    assert db.waiting(STORE) == kept[:1]
    assert db.waiting(FILES) == [choice | {"local": "/home/ada/issues/13-add-y.md", "at": T0}]
    assert db.waiting("coduck:team") == []


def test_a_failure_that_stays_is_kept_with_the_form_each_side_had(isolated, clock):
    """fail keeps what failed for good by local issue store, local issue and sync attribute, with GitHub's answer
    and the form each side had then, which come back as they were given, labels and assignees as sets, so that a
    sync run tells whether either changed since. A later failure of the same sync attribute takes its place, and a
    dropped one is gone."""
    db = syncdb.Db()
    db.fail(STORE, "12-fix-x", "labels", "HTTP 422: Validation Failed", frozenset({"bug", "api"}), frozenset({"api"}))
    db.fail(STORE, "12-fix-x", "title", "HTTP 403", "Fix x", "Fix y")
    db.fail(STORE, "13-add-y", None, "HTTP 410", None, None)
    db.fail(FILES, "/home/ada/issues/13-add-y.md", "title", "HTTP 422", "Add y", "Add z")
    clock.now = T1
    db.fail(STORE, "12-fix-x", "title", "HTTP 422", "Fix x", "Fix z")
    db.fail(STORE, "13-add-y", None, "HTTP 404", None, None)
    failure = {"local": "12-fix-x", "attribute": "title", "answer": "HTTP 422", "at": T1, "local_form": "Fix x", "github_form": "Fix z"}
    kept = [
        failure | {"attribute": "labels", "answer": "HTTP 422: Validation Failed", "at": T0, "local_form": frozenset({"bug", "api"}), "github_form": frozenset({"api"})},
        failure,
        failure | {"local": "13-add-y", "attribute": None, "answer": "HTTP 404", "local_form": None, "github_form": None},
    ]
    first = db.failures(STORE)
    db.drop_failure(STORE, "12-fix-x", "labels")
    db.drop_failure(STORE, "13-add-y", None)
    db.drop_failure(STORE, "13-add-y", "title")

    assert first == kept
    assert db.failures(STORE) == kept[1:2]
    assert db.failures(FILES) == [failure | {"local": "/home/ada/issues/13-add-y.md", "at": T0, "local_form": "Add y", "github_form": "Add z"}]
    assert db.failures("coduck:team") == []


def test_the_open_items_of_a_sync_config_are_replaced_whole_and_keep_the_time_they_arose(isolated, clock):
    """keep_open_items replaces the open items of one sync config with those given, in their order. An item given
    without the time it arose takes that of the item of the same kind, local issue, twin and sync attribute that the
    sync config had, and else the time now; one given with a time keeps it. The items of another sync config stay."""
    db = syncdb.Db()
    conflict = {"kind": "conflict", "local": "12-fix-x", "github": "acme/work#41", "attribute": "title", "since": None}
    gone = {"kind": "gone", "local": "13-add-y", "github": "acme/work#57", "attribute": None, "since": None}
    db.keep_open_items("work", [conflict, gone])
    db.keep_open_items("notes", [conflict | {"local": "/home/ada/issues/12-fix-x.md", "since": "2026-12-01T09:00:00+00:00"}])
    first = db.open_items("work")
    clock.now = T1
    waits = {"kind": "waits", "local": "12-fix-x", "github": "acme/work#41", "attribute": "text", "since": None}
    db.keep_open_items("work", [waits, gone, conflict | {"attribute": "labels"}])

    assert first == [conflict | {"since": T0}, gone | {"since": T0}]
    assert db.open_items("work") == [waits | {"since": T1}, gone | {"since": T0}, conflict | {"attribute": "labels", "since": T1}]
    assert db.open_items("notes") == [conflict | {"local": "/home/ada/issues/12-fix-x.md", "since": "2026-12-01T09:00:00+00:00"}]

    db.keep_open_items("work", [])

    assert (db.open_items("work"), len(db.open_items("notes"))) == ([], 1)
