"""Rules 730 to 738 and 745 to 751: a sync run of the GitHub sync, and the plan it is made by.

coduck gh sync plan reads both sides and prints every step a sync run would take, with where it would create and a
link to look at those issues first, and writes nothing anywhere (733, 734). coduck gh sync run makes one sync run: it
finishes what an earlier one began, plans, and writes only once the user agreed: with -y, or with a yes at the
terminal, after which it writes what the plan showed and no more; where nobody can answer it prints the plan and
writes nothing, and a plan that holds no write needs no yes (732, 737). It does not stop at a conflict or a failure
(735), goes round with -y until nothing is left to write (736), and skips and names an issue whose twin field
changed while it went (738). Every answer of GitHub is compared with what was sent (745), a twin is read again by
its number before a write to it and merged again where it changed (746), a failure that goes away is tried again and
one that stays waits until a side changes (747), a twin is created in the repository the sync config creates in and
written where it is (748), a pair made elsewhere is merged without a sync base the first time (749), and the creates
of an hour stop at a limit (750). It ends with 0 where nothing is left and with 3 where something is (730), is
refused where it cannot work (731), and prints a report made from the sync log (751).

Rules 850 to 852: every look of a product sync asks GitHub for what the filters of its sync config can pass, in the
parameters that GitHub's list takes, and its plan is the plan that the whole list gives (850); at most one field is
split into several lists, which are united, and the time a look read up to is kept for what its lists were asked
with (851); and a look that asks for more than a time asks for the update times of the issues it knows, a hundred in
a request, and reads by its number each one that changed and that its lists lack (852).

Every command runs in the child Python of tests/ghsyncfixtures.py, with no pause after a write, against the stand-in
for GitHub of tests/ghapi.py; no test reaches GitHub."""

from __future__ import annotations

import hashlib
import json
import os
import pty
import select
import sqlite3
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest

import ghapi
import ghfixtures as gh
import ghsyncfixtures as gs
import repositoryfixtures as rp
import statefixtures as sf
from coduck import cli, syncdb, syncgithub, syncplan, syncrun, syncstores, syncvalues
from conftest import REVIEWER, Result, environment

PRODUCT, REPO = gs.PRODUCT, gs.REPO
OTHER = "acme/notes"
NAME = "work"
QUESTION = "Write this? [y/N] "
NO_GH = "coduck: coduck gh sync run runs gh, GitHub's command line program, which is not on the PATH; install it from https://cli.github.com and log in with gh auth login\n"
# The keys of the documents that plan -j and run -j print, rule 734.
PLAN_KEYS = ["format", "config", "sets", "steps", "links", "not_issue_files", "open_items", "creates_left"]
REPORT_KEYS = ["format", "config", "run", "status", "pushed", "pulled", "created", "posted", "received", "edited", "conflicts", "stays_local", "left", "edits", "moved", "renamed", "dropped", "skipped", "not_issue_files", "open_items", "failures", "creates_left", "folder"]
# What the stand-in takes the queries of GraphQL for, which read alone.
QUERIES = ("statuses", "project", "items", "items-of", "update-times")
# The eight issue statuses of a repository of the stand-in, each with its id.
STATUS_IDS = {name: f"S_{number}" for number, name in enumerate(syncvalues.STATUSES, 1)}
# The child Python of a sync run whose constants a test sets on the module before the command runs.
CHILD = "import sys\nfrom coduck import cli, syncrun\nsyncrun.WRITE_PAUSE = 0\nsyncrun.DOUBT_SECONDS = 0\n{set}\nsys.exit(cli.main(sys.argv[1:]))\n"
# What holds the lock of a sync run until a line comes on its standard input.
HOLDER = "import sys\nfrom coduck import syncdb\nwith syncdb.lock(False):\n    print('held', flush=True)\n    sys.stdin.readline()\n"


@pytest.fixture
def sync(tmp_path: Path) -> gs.Sync:
    return gs.started(tmp_path)


def issue(title: str, state: str = "todo", text: str | None = None, **fields: str | Sequence[str] | None) -> str:
    """The file of an issue of the product of the tests."""
    return sf.issue(title, product=PRODUCT, state=state, text=text, **fields)


def started(sync: gs.Sync, isolated, issues: dict[str, str], config: str | None = None, name: str = NAME) -> Path:
    """A state repository with the issues given, the repository of the tests on GitHub where it is not there yet,
    and the smallest sync config of the two, or the one given, registered under the name; answers the state
    repository."""
    store = gs.seeded(isolated, issues)
    if REPO not in sync.github.holds()["repos"]:
        sync.github.repo(REPO)
    sync.registered(name, gs.coduck_config() if config is None else config)
    return store


def run(sync: gs.Sync, cwd: Path, *args: object, name: str = NAME) -> Result:
    return sync.run(cwd, "gh", "sync", "run", *args, name, timeout=120)


def report(sync: gs.Sync, cwd: Path, name: str = NAME, status: tuple[int, ...] = (0, 3)) -> dict:
    """One sync run that writes without asking; answers its report."""
    ran = run(sync, cwd, "-j", "-y", name=name)
    assert ran.status in status, (ran.status, ran.out, ran.err)
    found = json.loads(ran.out)
    assert found["status"] == ran.status
    return found


def child(sync: gs.Sync, cwd: Path, setting: str, *args: object) -> Result:
    """A command of the GitHub sync in a child Python that sets constants of coduck.syncrun first."""
    done = subprocess.run([sys.executable, "-c", CHILD.format(set=setting), "gh", "sync", *map(str, args)], cwd=cwd, env=environment({**sync.stand_in.env()}), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)
    return Result(done.returncode, done.stdout, done.stderr)


def text_of(store: Path, name: str) -> str:
    return sf.file_at(store, f"issues/{name}.md")


def edited(store: Path, name: str, text: str) -> None:
    """Changes the file of a local issue as a person does, by a commit on main of the state repository."""
    sf.hand_commit(store, {f"issues/{name}.md": text}, when=None)


def writes(github: gh.GitHub, since: int = 0) -> list[str]:
    """The requests that came to the stand-in after the first `since` and that are no reads, each as what the
    stand-in took it for with the address of its issue."""
    return [f"{one.op} {one.address}" for one in github.requests()[since:] if one.method != "GET" and one.op not in QUERIES]


def kept(isolated) -> dict:
    """Everything of the state folder of the test but the folder of the GitHub sync, with the bytes of each file."""
    return rp.kept(rp.state_folder(isolated), leave_out=(syncdb.FOLDER,))


def database() -> bytes:
    """The bytes of the database of the GitHub sync, once what its write ahead log holds is in the file itself."""
    path = syncdb.home() / "sync.db"
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    connection.close()
    return path.read_bytes()


def pairs(key: str = "coduck:default") -> dict[str, str]:
    return {pair.local: pair.twin for pair in syncdb.Db().pairs(key)}


class Terminal:
    """A sync run whose standard input is a terminal, as a person at a shell has it: what it printed until it asked,
    and then the answer typed."""

    def __init__(self, sync: gs.Sync, cwd: Path, *args: object) -> None:
        self.typed, slave = pty.openpty()
        self.proc = subprocess.Popen(gh.syncing("gh", "sync", "run", *args), cwd=cwd, env=environment({**sync.stand_in.env()}), stdin=slave, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        os.close(slave)
        self.shown = b""

    def asked(self, error: bool = False, timeout: float = 60) -> str:
        """What the command printed up to its question, once it asked: on standard output, or with -j on standard
        error."""
        pipe = self.proc.stderr if error else self.proc.stdout
        assert pipe is not None
        end = time.monotonic() + timeout
        while not self.shown.decode().endswith(QUESTION):
            ready, _, _ = select.select([pipe], [], [], max(end - time.monotonic(), 0))
            read = os.read(pipe.fileno(), 65536) if ready else b""
            assert read, f"the sync run asked nothing: it printed {self.shown.decode()!r}"
            self.shown += read
        return self.shown.decode()

    def answer(self, line: str, timeout: float = 120) -> Result:
        """Types the answer; answers the exit status of the command and what it printed after its question."""
        os.write(self.typed, f"{line}\n".encode())
        try:
            out, err = self.proc.communicate(timeout=timeout)
        finally:
            self.proc.kill()
            os.close(self.typed)
        return Result(self.proc.returncode, out.decode(), err.decode())


# Rules 730 and the workflows: a product sync end to end.


def test_the_issues_of_a_repository_arrive_as_local_issues(sync, isolated, tmp_path):
    """Workflow 1: every issue of the repository, open and closed, gets a local issue of the product, with its title,
    its text, its labels, the state its issue status maps to, and the issue on GitHub in twin. An issue in Backlog
    arrives as inbox. Nothing is written to GitHub, and a second sync run finds nothing to do."""
    sync.github.repo(REPO)
    backlog = sync.github.issue(REPO, "Search is slow", body="It takes a minute.\n\nOn every note.\n", labels=["search"])
    going = sync.github.issue(REPO, "Export to PDF", status="In progress")
    closed = sync.github.issue(REPO, "Crash on paste", status="Done", state="closed")
    store = started(sync, isolated, {})

    first = report(sync, tmp_path)
    second = report(sync, tmp_path)

    assert first["created"] == {"local": [{"local": "1-search-is-slow", "github": backlog, "where": PRODUCT}, {"local": "2-export-to-pdf", "github": going, "where": PRODUCT}, {"local": "3-crash-on-paste", "github": closed, "where": PRODUCT}], "github": []}
    assert text_of(store, "1-search-is-slow") == issue("Search is slow", "inbox", labels=["search"], twin=backlog, text="It takes a minute.\n\nOn every note.")
    assert text_of(store, "2-export-to-pdf") == issue("Export to PDF", "in progress", twin=going)
    assert text_of(store, "3-crash-on-paste") == issue("Crash on paste", "complete", twin=closed)
    assert (first["status"], second["status"], writes(sync.github)) == (0, 0, [])
    assert {key: found for key, found in second.items() if key in ("pushed", "pulled", "created", "edits", "open_items", "failures")} == {"pushed": [], "pulled": [], "created": {"local": [], "github": []}, "edits": [], "open_items": [], "failures": []}
    assert pairs() == {"1-search-is-slow": backlog, "2-export-to-pdf": going, "3-crash-on-paste": closed}


def test_local_issues_are_published_and_those_not_taken_on_stay_local(sync, isolated, tmp_path):
    """Workflow 2: every issue of the product that passes the default filter gets a twin in the repository, created
    one at a time under the login of gh, with its title, text and labels; the issues in inbox and proposed get none.
    A twin is created open and gets its issue status by a second request, so an issue that is complete is created
    and then closed (rule 696)."""
    store = started(sync, isolated, gs.ISSUES | {"5-old-bug": issue("Old bug", "complete"), "6-wont-do": issue("Won't do", "cancelled")})

    found = report(sync, tmp_path)

    twins = {name: f"{REPO}#{number}" for number, name in enumerate(("1-fold-accents", "2-sort-by-date", "5-old-bug", "6-wont-do"), start=1)}
    held = {address: sync.github.state_of(address) for address in twins.values()}
    assert found["created"] == {"local": [], "github": [{"local": name, "github": twin, "where": REPO} for name, twin in twins.items()]}
    assert [(one["title"], one["body"], one["labels"], one["status"], one["state"], one["state_reason"], one["user"]) for one in held.values()] == [
        ("Fold accents", "Fold them when a note is searched.", [], "Todo", "open", None, gh.LOGIN),
        ("Sort by date", "", ["search"], "In progress", "open", None, gh.LOGIN),
        ("Old bug", "", [], "Done", "closed", "completed", gh.LOGIN),
        ("Won't do", "", [], "Not planned", "closed", "not_planned", gh.LOGIN),
    ]
    assert [f"twin: {twin}\n" in text_of(store, name) for name, twin in twins.items()] == [True] * 4
    assert ["twin:" in text_of(store, name) for name in ("3-crash-on-paste", "4-dark-mode")] == [False, False]
    assert writes(sync.github) == [line for twin in twins.values() for line in ("create None", f"set-status {twin}")]
    assert [one.body for one in sync.github.requests() if one.op == "create" and isinstance(one.body, dict) and {"state", "state_reason", "status"} & set(one.body)] == []
    assert (found["status"], found["open_items"], found["failures"]) == (0, [], [])


def test_a_conflict_is_left_open_and_everything_else_is_carried(sync, isolated, tmp_path):
    """Workflow 6 and rule 735: a title that both sides changed to different values is a conflict, which is written
    to neither side and stays an open item; the sync run does not stop there: the label that was added locally to
    another issue reaches GitHub, the text that a colleague changed there arrives, and the sync run ends with 3."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date", text="Newest first.")})
    report(sync, tmp_path, status=(0,))
    first, second = f"{REPO}#1", f"{REPO}#2"
    sync.github.edit(first, title="Fold accents and case")
    sync.github.edit(second, body="Newest first, then by title.")
    edited(store, "1-fold-accents", issue("Fold all accents", twin=first))
    edited(store, "2-sort-by-date", issue("Sort by date", text="Newest first.", labels=["search"], twin=second))
    before = len(sync.github.requests())

    found = report(sync, tmp_path, status=(3,))

    assert found["conflicts"] == [{"local": "1-fold-accents", "github": first, "attribute": "title"}]
    assert [(one["kind"], one["local"], one["github"], one["attribute"]) for one in found["open_items"]] == [("conflict", "1-fold-accents", first, "title")]
    assert found["pushed"] == [{"local": "2-sort-by-date", "github": second, "attribute": "labels", "from": [], "to": ["search"]}]
    assert [(one["local"], one["attribute"]) for one in found["pulled"]] == [("2-sort-by-date", "text")]
    assert (sync.github.state_of(first)["title"], text_of(store, "1-fold-accents")) == ("Fold accents and case", issue("Fold all accents", twin=first))
    assert (sync.github.state_of(second)["labels"], text_of(store, "2-sort-by-date")) == (["search"], issue("Sort by date", text="Newest first, then by title.", labels=["search"], twin=second))
    assert writes(sync.github, before) == [f"add-labels {second}"]
    assert report(sync, tmp_path, status=(3,))["conflicts"] == []


def test_a_pair_made_by_hand_overwrites_nothing(sync, isolated, tmp_path):
    """Workflow 7 and rule 749: a twin field that names an issue on GitHub makes a pair that the sync has not seen,
    as one that the sync of another machine made: it is merged without a sync base, so nothing is overwritten. A sync
    attribute in which the two differ is a conflict, and one in which they are equal has its sync base from then on,
    so a later change of it on one side reaches the other."""
    sync.github.repo(REPO)
    twin = sync.github.issue(REPO, "Fold accents and case", body="When a note is searched.", status="Todo")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", text="When a note is searched.", twin=twin)})
    before = (text_of(store, "1-fold-accents"), sync.github.holds())

    found = report(sync, tmp_path, status=(3,))

    assert (found["edits"], found["created"]) == ([{"local": "1-fold-accents", "github": twin}], {"local": [], "github": []})
    assert [(one["kind"], one["attribute"]) for one in found["open_items"]] == [("conflict", "title")]
    assert (text_of(store, "1-fold-accents"), sync.github.holds(), writes(sync.github)) == (*before, [])
    sync.github.edit(twin, body="When a note is searched or sorted.")
    later = report(sync, tmp_path, status=(3,))
    assert [(one["attribute"], one["to"]["lines"]) for one in later["pulled"]] == [("text", 1)]
    assert "When a note is searched or sorted.\n" in text_of(store, "1-fold-accents")
    assert (later["edits"], [one["attribute"] for one in later["open_items"]], writes(sync.github)) == ([], ["title"], [])


def test_a_folder_of_files_is_synced_with_state_words_of_its_own(sync, isolated, tmp_path):
    """Workflow 9: the issue files under a pattern each get a twin, with the issue status that the rows of the sync
    config name for their state words, and each issue of the repository gets a file at the path the sync config
    makes, with the state its issue status maps to by the built-in table. Every twin is written into its header. A
    file under the pattern that is no issue file is named and skipped, and touches no state repository."""
    folder = tmp_path / "issues"
    folder.mkdir()
    (folder / "1-fold.md").write_text(sf.thing([("state", "doing"), ("labels", ["search"])], "Fold accents", "When a note is searched."))
    (folder / "2-sort.md").write_text(sf.thing([("state", "done")], "Sort by date", None))
    (folder / "README.md").write_text("# The issues of this folder\n")
    sync.github.repo(REPO)
    arriving = sync.github.issue(REPO, "Search is slow", body="It takes a minute.")
    rows = '[[sync.value_mappings.state]]\nlocal = "doing"\ngithub = "In progress"\n\n[[sync.value_mappings.state]]\nlocal = "done"\ngithub = "Done"\n'
    sync.registered("files", gs.files_config(folder, more=rows))

    found = report(sync, tmp_path, name="files")

    first, second = f"{REPO}#2", f"{REPO}#3"
    new = folder / "1-search-is-slow.md"
    assert found["created"] == {"local": [{"local": str(new), "github": arriving, "where": str(new)}], "github": [{"local": str(folder / "1-fold.md"), "github": first, "where": REPO}, {"local": str(folder / "2-sort.md"), "github": second, "where": REPO}]}
    assert [(sync.github.state_of(one)["title"], sync.github.state_of(one)["status"], sync.github.state_of(one)["labels"]) for one in (first, second)] == [("Fold accents", "In progress", ["search"]), ("Sort by date", "Done", [])]
    assert (folder / "1-fold.md").read_text() == sf.thing([("state", "doing"), ("labels", ["search"]), ("twin", first)], "Fold accents", "When a note is searched.")
    assert new.read_text() == sf.thing([("state", "inbox"), ("twin", arriving)], "Search is slow", "It takes a minute.")
    assert found["not_issue_files"] == [{"path": str(folder / "README.md"), "problem": "line 1: an issue file opens with a header: its fields between two lines of three hyphens", "github": None}]
    assert (found["status"], found["open_items"], sf.main(sf.state_path(isolated))) == (0, [], None)
    assert report(sync, tmp_path, name="files")["created"] == {"local": [], "github": []}


# Rule 730: the exit status.


def test_run_ends_with_3_where_something_is_left_and_with_0_where_nothing_is(sync, isolated, tmp_path):
    """A sync run ends with 0 where nothing is left to write and no open item waits, also where it wrote; and with 3
    where its plan holds a write and nobody could agree to it, where an open item remains, also while there is
    nothing to write, and where a step failed."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    twin = f"{REPO}#1"

    unasked = run(sync, tmp_path)
    wrote = run(sync, tmp_path, "-y")
    nothing = run(sync, tmp_path)
    sync.github.edit(twin, title="Fold accents and case")
    edited(store, "1-fold-accents", issue("Fold all accents", twin=twin))
    conflict = [run(sync, tmp_path, "-y"), run(sync, tmp_path)]
    edited(store, "1-fold-accents", issue("Fold accents and case", labels=["search"], twin=twin))
    sync.github.refuse("add-labels", 422, "Validation Failed")
    failed = run(sync, tmp_path, "-y")

    assert [one.status for one in (unasked, wrote, nothing, *conflict, failed)] == [3, 0, 0, 3, 3, 3]
    assert [one.err for one in (unasked, wrote, nothing, *conflict, failed)] == [""] * 6
    assert "Nothing is left." in wrote.out and "Nothing is left." in nothing.out
    assert "Something is left: this sync run ends with 3." in conflict[1].out and "  failed" in failed.out


# Rule 731: what a sync run is refused for.


def test_run_is_refused_while_another_sync_run_goes(sync, isolated, tmp_path):
    """One sync run goes at a time on a machine: a second one is refused at once, in words that say so, and reads
    neither side; the first goes on."""
    started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    asked = len(sync.github.requests())
    holder = subprocess.Popen([sys.executable, "-c", HOLDER], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout is not None and holder.stdout.readline() == "held\n"
        refused = run(sync, tmp_path, "-y")
        planned = sync.run(tmp_path, "gh", "sync", "plan", NAME)
    finally:
        holder.communicate("\n", timeout=30)

    assert sf.outcome(refused) == (1, "", "coduck: another sync run goes on this machine, and one goes at a time; run this one once it has ended\n")
    assert (planned.status, "create on GitHub  1-fold-accents" in planned.out) == (0, True)
    assert writes(sync.github, asked) == []
    assert run(sync, tmp_path, "-y").status == 0


def test_run_is_refused_without_gh_and_where_gh_cannot_reach_the_repository(sync, isolated, tmp_path):
    """Without gh on the PATH a sync run is refused before anything else, as every command that runs gh. Where gh
    cannot read the repository, or reaches GitHub not at all, it is refused with what gh said, and nothing is
    written to either side."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    before = (kept(isolated), sync.github.holds())

    without = sync.run(tmp_path, "gh", "sync", "run", "-y", NAME, env={"PATH": str(gh.only_git(tmp_path / "git"))})
    sync.github.refuse("user", 0, "error connecting to api.github.com", times=5)
    unreached = run(sync, tmp_path, "-y")
    sync.github.hide(REPO)
    hidden = [run(sync, tmp_path, "-y"), sync.run(tmp_path, "gh", "sync", "plan", NAME)]

    assert sf.outcome(without) == (1, "", NO_GH)
    assert (unreached.status, unreached.out, "gh cannot reach GitHub: " in unreached.err and "error connecting to api.github.com" in unreached.err) == (1, "", True)
    assert [(one.status, one.out, one.err) for one in hidden] == [(1, "", f"coduck: gh cannot reach {REPO} on GitHub, which answered 404: Not Found\n")] * 2
    assert (kept(isolated), text_of(store, "1-fold-accents"), writes(sync.github)) == (before[0], issue("Fold accents"), [])


def test_run_is_refused_where_the_product_is_gone_and_where_another_state_repository_is_current(sync, isolated, tmp_path):
    """A sync config for CoDuck belongs to the state repository it was registered in: while another one is current,
    a sync run and a plan are refused before anything else, and gh is asked nothing. Where the product that the
    sync config names is no more, they are refused as well. A sync config that is retired, and a name that is not
    registered, get no sync run."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    asked = len(sync.github.requests())
    rp.made(isolated, "team", {"products/1-work.md": sf.product("Work")})
    switched = sync.run(tmp_path, "state", "switch", "team")
    elsewhere = [run(sync, tmp_path, "-y"), sync.run(tmp_path, "gh", "sync", "plan", NAME)]
    back = sync.run(tmp_path, "state", "switch", "default")
    sf.hand_commit(store, {f"products/{PRODUCT}.md": None}, when=None)
    gone = run(sync, tmp_path, "-y")
    unknown = run(sync, tmp_path, "-y", name="nowhere")
    retired = [sync.run(tmp_path, "gh", "sync", "retire", NAME), run(sync, tmp_path, "-y"), sync.run(tmp_path, "gh", "sync", "plan", NAME)]

    assert (switched.status, back.status, retired[0].status) == (0, 0, 0)
    assert [sf.outcome(one) for one in elsewhere] == [(1, "", "coduck: the sync config work belongs to the state repository default, and the current one is team; coduck state switch default makes it the current one\n")] * 2
    assert sf.outcome(gone) == (1, "", f"coduck: the product {PRODUCT}, which the sync config work names, is not there any more\n")
    assert sf.outcome(unknown) == (1, "", "coduck: there is no sync config nowhere; coduck gh sync list lists them\n")
    assert [sf.outcome(one) for one in retired[1:]] == [(1, "", "coduck: the sync config work is retired, and no sync run is made for it any more; coduck gh sync list lists the sync configs\n")] * 2
    assert sync.github.requests()[asked:] == []


def test_run_is_refused_for_files_whose_folder_is_gone(sync, isolated, tmp_path):
    """A sync config for files needs the folder that its pattern starts from: without it a sync run and a plan are
    refused, and the sync makes no such folder."""
    folder = tmp_path / "issues"
    folder.mkdir()
    sync.github.repo(REPO)
    sync.registered("files", gs.files_config(folder))
    folder.rmdir()
    asked = len(sync.github.requests())

    refused = [run(sync, tmp_path, "-y", name="files"), sync.run(tmp_path, "gh", "sync", "plan", "files")]

    assert [sf.outcome(one) for one in refused] == [(1, "", f"coduck: the folder {folder}, which the pattern of the sync config files starts from, is not there\n")] * 2
    assert (folder.exists(), sync.github.requests()[asked:]) == (False, [])


# Rules 732 and 737: the agreement.


def test_without_a_terminal_run_prints_its_plan_and_writes_nothing(sync, isolated, tmp_path):
    """Where standard input is no terminal and -y is not given, a sync run whose plan holds a write prints that plan,
    as plan does, and with -j as plan -j does, and writes nothing: not to GitHub, not locally, and not to the
    database of the GitHub sync, which stays as it was byte for byte, the pairs cache among it, which is brought in
    line only after an agreement. It ends with 3."""
    sync.github.repo(REPO)
    arriving = sync.github.issue(REPO, "Search is slow")
    paired = sync.github.issue(REPO, "Sort by date")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date", "inbox", twin=paired)})
    before = (database(), kept(isolated), sync.github.holds())

    planned = sync.run(tmp_path, "gh", "sync", "plan", NAME)
    as_json = sync.run(tmp_path, "gh", "sync", "plan", "-j", NAME)
    ran = [run(sync, tmp_path), run(sync, tmp_path, "-j")]

    assert [(one.status, one.err) for one in ran] == [(3, ""), (3, "")]
    assert (ran[0].out, ran[1].out) == (planned.out, as_json.out)
    assert [line.strip() for line in planned.out.splitlines()[1:4]] == [f"take the pair  2-sort-by-date  {paired}", f"create on GitHub  1-fold-accents  in {REPO}", f"create locally  {arriving}  in {PRODUCT}"]
    assert (database(), kept(isolated), sync.github.holds(), writes(sync.github), pairs()) == (*before, [], {})
    assert sf.files_at(store)["issues/1-fold-accents.md"] == issue("Fold accents")


def test_a_plan_that_holds_no_write_needs_no_yes(sync, isolated, tmp_path):
    """Rule 737: a plan that holds no write to either side is carried out without a question, also where nobody
    could answer one: the sync run brings the pairs cache in line with the twin fields, here by a pair it had not
    seen, whose issues are equal, and ends with 0. Nothing is written to either side."""
    sync.github.repo(REPO)
    twin = sync.github.issue(REPO, "Sort by date", status="Todo")
    store = started(sync, isolated, {"2-sort-by-date": issue("Sort by date", twin=twin)})
    before = (text_of(store, "2-sort-by-date"), sync.github.holds())

    ran = run(sync, tmp_path, "-j")

    found = json.loads(ran.out)
    assert (ran.status, list(found), found["edits"]) == (0, REPORT_KEYS, [{"local": "2-sort-by-date", "github": twin}])
    assert (text_of(store, "2-sort-by-date"), sync.github.holds(), writes(sync.github), pairs()) == (*before, [], {"2-sort-by-date": twin})
    assert sorted(syncdb.Db().pairs("coduck:default")[0].base) == ["assignees", "labels", "milestone", "state", "text", "title"]


def test_at_a_terminal_a_no_writes_nothing(sync, isolated, tmp_path):
    """At a terminal a sync run prints its plan and asks. After anything but y or yes it writes nothing, to either
    side or to the database of the GitHub sync, which stays as it was byte for byte, and ends with 3."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    before = (database(), kept(isolated), sync.github.holds())
    planned = sync.run(tmp_path, "gh", "sync", "plan", NAME)
    answers = {}

    for typed in ("n", "", "yes please"):
        terminal = Terminal(sync, tmp_path, NAME)
        shown = terminal.asked()
        answers[typed] = (shown, terminal.answer(typed))

    assert {typed: shown for typed, (shown, _) in answers.items()} == dict.fromkeys(answers, planned.out + QUESTION)
    assert {typed: (ended.status, ended.out, ended.err) for typed, (_, ended) in answers.items()} == dict.fromkeys(answers, (3, "", ""))
    assert (database(), kept(isolated), sync.github.holds(), writes(sync.github), pairs(), text_of(store, "1-fold-accents")) == (*before, [], {}, issue("Fold accents"))


def test_at_a_terminal_a_yes_writes_what_the_plan_showed_and_no_more(sync, isolated, tmp_path):
    """After a yes a sync run writes what its plan showed, and no more, in one round. A pair whose twin changed on
    GitHub after the plan was made is skipped and named: neither its planned write nor the change is carried, and
    the next sync run shows both. A local issue that came to the product after the plan gets no twin."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date")})
    report(sync, tmp_path, status=(0,))
    first, second = f"{REPO}#1", f"{REPO}#2"
    edited(store, "1-fold-accents", issue("Fold all accents", twin=first))
    edited(store, "2-sort-by-date", issue("Sort by date and title", twin=second))
    before = len(sync.github.requests())

    terminal = Terminal(sync, tmp_path, NAME)
    shown = terminal.asked()
    sync.github.edit(second, body="Newest first.")
    edited(store, "3-dark-mode", issue("Dark mode"))
    ended = terminal.answer("y")

    assert [line.strip() for line in shown.splitlines()[1:3]] == [f'write to GitHub  1-fold-accents  {first}  title: "Fold accents" to "Fold all accents"', f'write to GitHub  2-sort-by-date  {second}  title: "Sort by date" to "Sort by date and title"']
    assert (ended.status, ended.err) == (3, "")
    assert f'  pushed             1-fold-accents  {first}  title: "Fold accents" to "Fold all accents"\n' in ended.out
    assert "  skipped            2-sort-by-date: its twin changed on GitHub after the plan was made\n" in ended.out
    assert (sync.github.state_of(first)["title"], sync.github.state_of(second)["title"]) == ("Fold all accents", "Sort by date")
    assert writes(sync.github, before) == [f"update {first}"]
    assert ("Newest first." in text_of(store, "2-sort-by-date"), "twin:" in text_of(store, "3-dark-mode")) == (False, False)
    later = report(sync, tmp_path, status=(0,))
    assert sorted((one["local"], one["attribute"]) for one in later["pushed"] + later["pulled"] if one["local"] != "3-dark-mode") == [("2-sort-by-date", "text"), ("2-sort-by-date", "title")]
    assert later["created"]["github"] == [{"local": "3-dark-mode", "github": f"{REPO}#3", "where": REPO}]


def test_at_a_terminal_a_pair_that_is_written_locally_is_skipped_where_its_twin_changed_since_the_plan(sync, isolated, tmp_path):
    """After a yes the twin of every pair that the plan holds a step of is read again by its number, also where the
    plan writes that pair locally alone. A twin that a colleague changed while the question waited is skipped and
    named: the value that the plan read is not written locally, and the next sync run carries both changes."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date")})
    report(sync, tmp_path, status=(0,))
    first, second = f"{REPO}#1", f"{REPO}#2"
    sync.github.edit(first, title="Fold all accents")
    sync.github.edit(second, title="Sort by date and title")
    before = len(sync.github.requests())

    terminal = Terminal(sync, tmp_path, NAME)
    shown = terminal.asked()
    sync.github.edit(second, body="Newest first.")
    ended = terminal.answer("y")

    assert [line.strip() for line in shown.splitlines()[1:3]] == [f'write locally  1-fold-accents  {first}  title: "Fold accents" to "Fold all accents"', f'write locally  2-sort-by-date  {second}  title: "Sort by date" to "Sort by date and title"']
    assert (ended.status, ended.err) == (3, "")
    assert f'  pulled             1-fold-accents  {first}  title: "Fold accents" to "Fold all accents"\n' in ended.out
    assert "  skipped            2-sort-by-date: its twin changed on GitHub after the plan was made\n" in ended.out
    assert (text_of(store, "1-fold-accents"), text_of(store, "2-sort-by-date")) == (issue("Fold all accents", twin=first), issue("Sort by date", twin=second))
    assert ([one.address for one in sync.github.requests()[before:] if one.op == "issue"], writes(sync.github, before)) == ([first, second], [])
    later = report(sync, tmp_path, status=(0,))
    assert sorted((one["local"], one["attribute"]) for one in later["pulled"]) == [("2-sort-by-date", "text"), ("2-sort-by-date", "title")]


def test_at_a_terminal_with_j_the_question_goes_to_standard_error(sync, isolated, tmp_path):
    """With -j standard output holds one document: at a terminal the plan and the question are printed on standard
    error, and after a yes the report alone is on standard output."""
    started(sync, isolated, {"1-fold-accents": issue("Fold accents")})

    terminal = Terminal(sync, tmp_path, "-j", NAME)
    shown = terminal.asked(error=True)
    ended = terminal.answer("yes")

    found = json.loads(ended.out)
    assert (ended.status, ended.err, list(found), found["created"]["github"]) == (0, "", REPORT_KEYS, [{"local": "1-fold-accents", "github": f"{REPO}#1", "where": REPO}])
    assert shown.endswith(f"create on GitHub  1-fold-accents  in {REPO}\nA sync run would create 1 issue on GitHub and 0 issues locally.\nTo look at them first:\n  on this machine  http://localhost:8090/issues?product={PRODUCT}&state=all\n{QUESTION}")


# Rules 733 and 734: the plan.


def test_plan_writes_nothing_and_says_where_a_sync_run_would_create(sync, isolated, tmp_path):
    """plan reads both sides and prints the sets by their sizes and every step, each create with where: the
    repository of a new twin and the product of a new local issue. It prints a link for each side that issues would
    be created from, and how many issues the local link shows that a sync run would not create: the Issues list
    leaves out the inbox, so that is the proposed issue here. Nothing changes: not the database of the GitHub sync,
    byte for byte, not the state folder, and nothing on GitHub."""
    sync.github.repo(REPO)
    arriving = sync.github.issue(REPO, "Search is slow")
    started(sync, isolated, gs.ISSUES)
    before = (database(), kept(isolated), sync.github.holds())

    planned = sync.run(tmp_path, "gh", "sync", "plan", NAME)

    assert sf.outcome(planned) == (
        0,
        (
            "sync config work: 1 issue on GitHub and 2 local issues in its sync sets, 0 pairs\n"
            f"  create on GitHub  1-fold-accents  in {REPO}\n"
            f"  create on GitHub  2-sort-by-date  in {REPO}\n"
            f"  create locally  {arriving}  in {PRODUCT}\n"
            "A sync run would create 2 issues on GitHub and 1 issue locally.\n"
            "To look at them first:\n"
            f"  on this machine  http://localhost:8090/issues?product={PRODUCT}&state=all\n"
            "                   (also shows 1 issue that a sync run would not create)\n"
            f"  on GitHub        https://github.com/{REPO}/issues?q=is%3Aissue\n"
        ),
        "",
    )
    assert (database(), kept(isolated), sync.github.holds(), writes(sync.github)) == (*before, [])
    assert syncdb.Db().log(None) == []


def test_the_links_of_a_plan_hold_the_labels_of_the_filters(sync, isolated, tmp_path):
    """The local link holds the labels that the filters of the sync config ask all of, as the Issues list of the page
    reads them, and the link on GitHub a search text of the labels and the author of its filters; a side that no
    issue would be created from has no link. For files there is no link, and the plan prints the path of each file
    that a sync run would make, with the number and the words of the title of its issue on GitHub."""
    sync.github.repo(REPO)
    sync.github.issue(REPO, "Search is slow", labels=["shared", "search"], author="mallard")
    sync.github.issue(REPO, "Not shared")
    filters = '[sync.filters]\nlabels = { all = ["shared"] }\n\n[product.github.filters]\nauthor = ["mallard"]\nlabels = { any = ["search", "export"] }\n'
    config = gs.coduck_config(more=filters)
    started(sync, isolated, {"1-fold-accents": issue("Fold accents", labels=["shared"]), "2-sort-by-date": issue("Sort by date")}, config)
    folder = tmp_path / "issues"
    folder.mkdir()
    (folder / "1-fold.md").write_text(sf.thing([("state", "todo")], "Fold accents", None))
    sync.registered("files", gs.files_config(folder, repo=REPO))

    found = json.loads(sync.run(tmp_path, "gh", "sync", "plan", "-j", NAME).out)
    files = json.loads(sync.run(tmp_path, "gh", "sync", "plan", "-j", "files").out)
    printed = sync.run(tmp_path, "gh", "sync", "plan", "files").out

    assert found["links"] == {"local": f"http://localhost:8090/issues?product={PRODUCT}&label=shared&state=all", "github": f"https://github.com/{REPO}/issues?q=is%3Aissue+label%3A%22shared%22+label%3A%22search%22%2C%22export%22+author%3Amallard", "shown_too_many": 0}
    assert [(step["step"], step["local"], step["github"]) for step in found["steps"]] == [("create-github", "1-fold-accents", None), ("create-local", None, f"{REPO}#1")]
    assert files["links"] == {"local": None, "github": f"https://github.com/{REPO}/issues?q=is%3Aissue", "shown_too_many": 0}
    assert [(step["step"], step["github"], step["where"]) for step in files["steps"][1:]] == [("create-local", f"{REPO}#1", f"{folder}/1-search-is-slow.md"), ("create-local", f"{REPO}#2", f"{folder}/2-not-shared.md")]
    assert f"  create on GitHub  {folder}/1-fold.md  in {REPO}\n" in printed and f"  create locally  {REPO}#1  in {folder}/1-search-is-slow.md\n" in printed and "on this machine" not in printed


def test_the_documents_of_plan_and_run_with_j(sync, isolated, tmp_path):
    """Rule 734: the document of plan -j, whole, for a pair to write and an issue to create on each side; and the
    report of run -j, which holds every list also where it is empty, a text as the number of its lines and its
    digest, and the number of the sync run with its exit status."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", text="When a note is searched.")})
    report(sync, tmp_path, status=(0,))
    twin = f"{REPO}#1"
    arriving = sync.github.issue(REPO, "Search is slow")
    edited(store, "1-fold-accents", issue("Fold accents", text="When a note is searched.\nOr sorted.", labels=["search"], twin=twin))
    edited(store, "2-sort-by-date", issue("Sort by date"))

    planned = json.loads(sync.run(tmp_path, "gh", "sync", "plan", "-j", NAME).out)
    found = report(sync, tmp_path, status=(0,))

    was, digest = planned["steps"][2]["from"]["digest"], planned["steps"][2]["to"]["digest"]
    assert planned == {
        "format": 1,
        "config": NAME,
        "sets": {"gh": [{"github": twin}, {"github": arriving}], "local": [{"local": "1-fold-accents"}, {"local": "2-sort-by-date"}], "paired": [{"local": "1-fold-accents", "github": twin}], "missing_remote": [{"local": "2-sort-by-date"}], "missing_local": [{"github": arriving}]},
        "steps": [
            {"step": "create-github", "local": "2-sort-by-date", "github": None, "attribute": None, "from": None, "to": None, "where": REPO},
            {"step": "create-local", "local": None, "github": arriving, "attribute": None, "from": None, "to": None, "where": PRODUCT},
            {"step": "write-github", "local": "1-fold-accents", "github": twin, "attribute": "text", "from": {"lines": 1, "digest": was}, "to": {"lines": 2, "digest": digest}, "where": None},
            {"step": "write-github", "local": "1-fold-accents", "github": twin, "attribute": "labels", "from": [], "to": ["search"], "where": None},
        ],
        "links": {"local": f"http://localhost:8090/issues?product={PRODUCT}&state=all", "github": f"https://github.com/{REPO}/issues?q=is%3Aissue", "shown_too_many": 1},
        "not_issue_files": [],
        "open_items": [],
        "creates_left": 0,
    }
    assert (was, digest) == (hashlib.sha256(b"When a note is searched.").hexdigest(), hashlib.sha256(b"When a note is searched.\nOr sorted.").hexdigest())
    assert list(found) == REPORT_KEYS
    assert found | {"folder": None} == {
        "format": 1,
        "config": NAME,
        "run": 2,
        "status": 0,
        "pushed": [
            {"local": "2-sort-by-date", "github": f"{REPO}#3", "attribute": "state", "from": "Backlog", "to": "Todo"},
            {"local": "1-fold-accents", "github": twin, "attribute": "text", "from": {"lines": 1, "digest": was}, "to": {"lines": 2, "digest": digest}},
            {"local": "1-fold-accents", "github": twin, "attribute": "labels", "from": [], "to": ["search"]},
        ],
        "pulled": [],
        "created": {"local": [{"local": "3-search-is-slow", "github": arriving, "where": PRODUCT}], "github": [{"local": "2-sort-by-date", "github": f"{REPO}#3", "where": REPO}]},
        "posted": [],
        "received": [],
        "edited": [],
        "conflicts": [],
        "stays_local": [],
        "left": [],
        "edits": [],
        "moved": [],
        "renamed": [],
        "dropped": [],
        "skipped": [],
        "not_issue_files": [],
        "open_items": [],
        "failures": [],
        "creates_left": 0,
        "folder": None,
    }
    assert found["folder"] == str(syncdb.home() / "open" / NAME)


# Rule 667, as a sync run holds it: the GitHub filter on a state.


@pytest.mark.parametrize(
    ("statuses", "named", "held", "state"),
    [(True, "Todo", {"status": "Todo"}, "todo"), (True, "Blocked", {"status": "Blocked"}, "inbox"), (False, "Done", {"state": "closed:completed"}, "complete")],
)
def test_a_github_filter_on_a_state_selects_the_issues_that_hold_it(sync, isolated, tmp_path, statuses: bool, named: str, held: dict, state: str):
    """A GitHub filter names issue statuses, while an issue read on GitHub holds the id of its issue status, or
    open or closed with a reason where the repository has no issue statuses. A sync run gives its plan the filter
    in those values: with a filter on Todo, the issue in Todo arrives and the one in Backlog does not; and in a
    repository without issue statuses a filter on Done, which stands for closed as completed there, takes the issue
    that was closed so and leaves the open one. A filter can also name an issue status that the owner of the
    repository made, Blocked, which no row of states and no row of the built-in table names: the sync config is
    bound to no id for that name, so the filter goes by the id the name has in the list of the repository, and the
    issue in Blocked arrives, as inbox, since it is open and no row names its issue status."""
    sync.github.repo(REPO, statuses=statuses)
    if named not in syncvalues.STATUSES:
        sync.github.add_status(REPO, named, "planned")
    wanted = sync.github.issue(REPO, "Search is slow", **held)
    sync.github.issue(REPO, "Export to PDF")
    store = started(sync, isolated, {}, gs.coduck_config(more=f'[product.github.filters]\nstate = ["{named}"]\n'))

    planned = json.loads(sync.run(tmp_path, "gh", "sync", "plan", "-j", NAME).out)
    found = report(sync, tmp_path, status=(0,))

    assert (planned["sets"]["gh"], [(step["step"], step["github"]) for step in planned["steps"]]) == ([{"github": wanted}], [("create-local", wanted)])
    assert found["created"] == {"local": [{"local": "1-search-is-slow", "github": wanted, "where": PRODUCT}], "github": []}
    assert [name for name in sf.files_at(store) if name.startswith("issues/")] == ["issues/1-search-is-slow.md"]
    assert f"state: {state}\n" in text_of(store, "1-search-is-slow")


def test_a_github_filter_on_a_state_keeps_the_id_its_name_was_bound_to(sync, isolated, tmp_path):
    """Rule 679, for the GitHub filter: the name of an issue status that the built-in table names is bound to its
    id when the sync config is registered. After the repository renamed Todo to Next, a filter on Todo still takes
    the issue in that issue status, by the id, though the list of the repository, which the sync run reads anew for
    the issue in a status made since, names no Todo any more. That other issue is left."""
    store = started(sync, isolated, {}, gs.coduck_config(more='[product.github.filters]\nstate = ["Todo"]\n'))
    sync.github.rename_status(REPO, "Todo", "Next")
    sync.github.add_status(REPO, "Blocked", "planned")
    wanted = sync.github.issue(REPO, "Search is slow", status="Next")
    sync.github.issue(REPO, "Export to PDF", status="Blocked")

    planned = json.loads(sync.run(tmp_path, "gh", "sync", "plan", "-j", NAME).out)
    found = report(sync, tmp_path, status=(0,))

    assert (planned["sets"]["gh"], [(step["step"], step["github"]) for step in planned["steps"]]) == ([{"github": wanted}], [("create-local", wanted)])
    assert found["created"] == {"local": [{"local": "1-search-is-slow", "github": wanted, "where": PRODUCT}], "github": []}
    assert "state: todo\n" in text_of(store, "1-search-is-slow")


# Rule 736: the rounds.


def test_with_y_a_sync_run_goes_round_until_nothing_is_left_to_write(sync, isolated, tmp_path):
    """With -y a sync run reads both sides again after a round that wrote, and carries out what is left: here a
    write that GitHub answered with a failure that goes away, three times, is left open by the first round, which
    wrote the title of another pair, and made by the second. The third round finds nothing to write, and the sync
    run ends with 0 after three looks."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date")})
    report(sync, tmp_path, status=(0,))
    first, second = f"{REPO}#1", f"{REPO}#2"
    edited(store, "1-fold-accents", issue("Fold all accents", twin=first))
    edited(store, "2-sort-by-date", issue("Sort by date and title", twin=second))
    sync.github.refuse({"op": "update", "address": first}, 500, "Server Error", times=3)
    before = len(sync.github.requests())

    found = report(sync, tmp_path, status=(0,))

    sent = sync.github.requests()[before:]
    assert [(one.address, one.status) for one in sent if one.op == "update"] == [(first, 500), (first, 500), (first, 500), (second, 200), (first, 200)]
    assert len([one for one in sent if one.op == "issues"]) == 3
    assert sorted((one["local"], one["to"]) for one in found["pushed"]) == [("1-fold-accents", "Fold all accents"), ("2-sort-by-date", "Sort by date and title")]
    assert (found["failures"], sync.github.state_of(first)["title"]) == ([], "Fold all accents")


def test_a_sync_run_makes_no_more_rounds_than_its_limit(sync, isolated, tmp_path):
    """The number of rounds is fixed, so a sync run ends: with one round alone, the write that got no answer stays
    open, the sync run ends with 3 and names it, and the next sync run makes it."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date")})
    report(sync, tmp_path, status=(0,))
    first, second = f"{REPO}#1", f"{REPO}#2"
    edited(store, "1-fold-accents", issue("Fold all accents", twin=first))
    edited(store, "2-sort-by-date", issue("Sort by date and title", twin=second))
    sync.github.refuse({"op": "update", "address": first}, 500, "Server Error", times=3)
    before = len(sync.github.requests())

    once = child(sync, tmp_path, "syncrun.MAX_ROUNDS = 1", "run", "-j", "-y", NAME)

    found = json.loads(once.out)
    assert (once.status, len([one for one in sync.github.requests()[before:] if one.op == "issues"])) == (3, 1)
    assert found["failures"] == [{"local": "1-fold-accents", "github": first, "attribute": "title", "step": "write-github", "answer": "GitHub answered 500: Server Error"}]
    assert [one["local"] for one in found["pushed"]] == ["2-sort-by-date"]
    later = report(sync, tmp_path, status=(0,))
    assert ([one["local"] for one in later["pushed"]], sync.github.state_of(first)["title"]) == (["1-fold-accents"], "Fold all accents")


def test_a_later_round_that_writes_another_value_takes_a_step_of_its_own(sync, isolated, tmp_path, monkeypatch, capsys):
    """A write that got no answer stays open, and a later round takes it up under its step only where it writes the
    value of that step over the value of that step. Here the local title changes once more while the first round
    goes: the second round writes that title by a step of its own, whose entries say what was written, and the
    step that got no answer stays open and is named, so the sync run ends with 3. The next sync run ends it as a
    write that never happened, which is no failure."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date")})
    report(sync, tmp_path, status=(0,))
    first, second = f"{REPO}#1", f"{REPO}#2"
    edited(store, "1-fold-accents", issue("Fold all accents", twin=first))
    edited(store, "2-sort-by-date", issue("Sort by date and title", twin=second))
    sync.github.refuse({"op": "update", "address": first}, 500, "Server Error", times=3)
    for name, value in sync.stand_in.env().items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(syncrun, "WRITE_PAUSE", 0)
    update, sent = syncgithub.GitHub.update, []

    def counted(self, address, changes):
        sent.append(address)
        if sent == [first] * 3:
            edited(store, "1-fold-accents", issue("Fold every accent", twin=first))
        return update(self, address, changes)

    monkeypatch.setattr(syncgithub.GitHub, "update", counted)

    status = cli.main(["gh", "sync", "run", "-j", "-y", NAME])

    found = json.loads(capsys.readouterr().out)
    titles: dict[int, list[tuple]] = {}
    for entry in syncdb.Db().log(NAME):
        if (entry["local"], entry["attribute"], entry["run"]) == ("1-fold-accents", "title", found["run"]):
            titles.setdefault(entry["step_id"], []).append((entry["before"], entry["after"], entry["result"]))
    assert list(titles.values()) == [[("Fold accents", "Fold all accents", "begun")] * 2, [("Fold accents", "Fold every accent", "begun"), ("Fold accents", "Fold every accent", "done")]]
    assert (status, sorted((one["local"], one["to"]) for one in found["pushed"])) == (3, [("1-fold-accents", "Fold every accent"), ("2-sort-by-date", "Sort by date and title")])
    assert found["failures"] == [{"local": "1-fold-accents", "github": first, "attribute": "title", "step": "write-github", "answer": "GitHub answered 500: Server Error"}]
    assert (sync.github.state_of(first)["title"], syncdb.Db().pairs("coduck:default")[0].base["title"].github) == ("Fold every accent", "Fold every accent")
    later = report(sync, tmp_path, status=(0,))
    ended = [(entry["run"], entry["result"]) for entry in syncdb.Db().log(NAME) if entry["step_id"] == next(iter(titles))]
    assert (later["pushed"], later["failures"], ended[-1]) == ([], [], (later["run"], "failed"))


# Rule 738: the twin field, checked again before each pair and each create.


def test_an_issue_whose_twin_field_changed_while_the_sync_run_went_is_skipped_and_named(sync, isolated, tmp_path):
    """A local issue that would get a twin and whose twin field came to name an issue after the sync run read it gets
    no twin from this sync run, and an issue on GitHub that a local issue came to name gets no local issue: both
    are named in the report, the sync run ends with 3, and the next one takes the two as the pairs they are."""
    sync.github.repo(REPO)
    arriving = sync.github.issue(REPO, "Fold accents", status="Todo")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date")})

    terminal = Terminal(sync, tmp_path, "-j", NAME)
    terminal.asked(error=True)
    edited(store, "1-fold-accents", issue("Fold accents", twin=arriving))
    ended = terminal.answer("y")

    found = json.loads(ended.out)
    assert (ended.status, found["skipped"]) == (3, [{"local": "1-fold-accents", "why": "it changed after the plan was made"}])
    assert found["created"] == {"local": [], "github": [{"local": "2-sort-by-date", "github": f"{REPO}#2", "where": REPO}]}
    assert (sorted(sf.files_at(store)), [one.op for one in sync.github.requests() if one.op == "create"]) == (["format", "issues/1-fold-accents.md", "issues/2-sort-by-date.md", f"products/{PRODUCT}.md"], ["create"])
    later = report(sync, tmp_path, status=(0,))
    assert (later["edits"], later["created"], pairs()) == ([{"local": "1-fold-accents", "github": arriving}], {"local": [], "github": []}, {"1-fold-accents": arriving, "2-sort-by-date": f"{REPO}#2"})


def test_a_twin_field_that_reads_otherwise_just_before_its_pair_is_merged_skips_the_pair(sync, isolated, tmp_path, monkeypatch, capsys):
    """The twin field is read again just before a pair is merged and just before a twin is created. Here the local
    issue store answers, for one issue, another twin than the sync run read when it started, as it does where
    someone changes the field while the sync run goes: that issue is skipped and named, nothing of it is written,
    and every other issue is carried."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date")})
    report(sync, tmp_path, status=(0,))
    first, second = f"{REPO}#1", f"{REPO}#2"
    edited(store, "1-fold-accents", issue("Fold all accents", twin=first))
    edited(store, "2-sort-by-date", issue("Sort by date and title", twin=second))
    for name, value in sync.stand_in.env().items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(syncrun, "WRITE_PAUSE", 0)
    read = syncstores.CoduckStore.twin_now
    monkeypatch.setattr(syncstores.CoduckStore, "twin_now", lambda self, local: f"{OTHER}#7" if local == "1-fold-accents" else read(self, local))

    status = cli.main(["gh", "sync", "run", "-j", "-y", NAME])

    found = json.loads(capsys.readouterr().out)
    assert (status, found["skipped"]) == (3, [{"local": "1-fold-accents", "why": f"its twin field changed while the sync run went, from {first} to {OTHER}#7"}])
    assert [(one["local"], one["attribute"]) for one in found["pushed"]] == [("2-sort-by-date", "title")]
    assert (sync.github.state_of(first)["title"], sync.github.state_of(second)["title"]) == ("Fold accents", "Sort by date and title")


# Rule 745: every answer is compared with what was sent.


def test_an_answer_that_holds_another_value_than_was_sent_fails_the_step(sync, isolated, tmp_path):
    """GitHub can leave a value out without an error: here the repository creates no label that it lacks, so the
    answer to the labels added holds none. The step has failed: it is named with what GitHub holds, its sync base
    does not move, the failure is an open item, and the title of the same pair is written all the same."""
    sync.github.repo(REPO, labels_created=False)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    report(sync, tmp_path, status=(0,))
    twin = f"{REPO}#1"
    edited(store, "1-fold-accents", issue("Fold all accents", labels=["search"], twin=twin))

    found = report(sync, tmp_path, status=(3,))

    assert found["failures"] == [{"local": "1-fold-accents", "github": twin, "attribute": "labels", "step": "write-github", "answer": "GitHub holds another labels than was sent: []"}]
    assert [(one["attribute"], one["to"]) for one in found["pushed"]] == [("title", "Fold all accents")]
    assert [(one["kind"], one["local"], one["github"], one["attribute"]) for one in found["open_items"]] == [("failure", "1-fold-accents", twin, "labels")]
    base = syncdb.Db().pairs("coduck:default")[0].base
    assert (base["labels"].local, base["labels"].github, base["title"].local) == (frozenset(), frozenset(), "Fold all accents")
    assert "labels:\n  - search\n" in text_of(store, "1-fold-accents")


def test_a_local_value_that_reads_back_otherwise_than_was_sent_fails_the_step(sync, isolated, tmp_path, monkeypatch, capsys):
    """What the local issue store reads back after a write is compared with what was sent, as an answer of GitHub
    is. Here the store answers another text than the sync run wrote for one issue, as CoDuck does where it merged
    the text with a change that was made meanwhile: that step has failed, it is named with what the local issue
    holds, its sync base does not move, and the title of another pair is written all the same."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", text="When a note is searched."), "2-sort-by-date": issue("Sort by date")})
    report(sync, tmp_path, status=(0,))
    first, second = f"{REPO}#1", f"{REPO}#2"
    sync.github.edit(first, body="When a note is searched or sorted.")
    sync.github.edit(second, title="Sort by date and title")
    for name, value in sync.stand_in.env().items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(syncrun, "WRITE_PAUSE", 0)
    write = syncstores.CoduckStore.write
    monkeypatch.setattr(syncstores.CoduckStore, "write", lambda self, local, attribute, over, value: "Another text." if (local, attribute) == ("1-fold-accents", "text") else write(self, local, attribute, over, value))

    status = cli.main(["gh", "sync", "run", "-j", "-y", NAME])

    found = json.loads(capsys.readouterr().out)
    held = json.dumps({"lines": 1, "digest": hashlib.sha256(b"Another text.").hexdigest()})
    assert (status, found["failures"]) == (3, [{"local": "1-fold-accents", "github": first, "attribute": "text", "step": "write-local", "answer": f"the local issue holds another text than was sent: {held}"}])
    assert [(one["local"], one["attribute"]) for one in found["pulled"]] == [("2-sort-by-date", "title")]
    assert [(one["kind"], one["local"], one["attribute"]) for one in found["open_items"]] == [("failure", "1-fold-accents", "text")]
    bases = {one.local: one.base for one in syncdb.Db().pairs("coduck:default")}
    assert (bases["1-fold-accents"]["text"].github, bases["2-sort-by-date"]["title"].local, text_of(store, "2-sort-by-date")) == ("When a note is searched.", "Sort by date and title", issue("Sort by date and title", twin=second))


# Rule 746: a twin is read again before a write to it.


def test_a_twin_is_read_again_with_its_tag_before_a_write_and_merged_again_where_it_changed(sync, isolated, tmp_path):
    """Just before it writes to a twin, a sync run reads that twin by its number, with the tag of its last read:
    GitHub answers that nothing changed for a twin in another repository, which the look read by its number. A twin
    of the repository that a colleague changed without any list showing it reads otherwise than the plan held: the
    pair is merged again, so the change of the colleague arrives locally and the local change is written to the
    twin, and nothing is overwritten."""
    sync.github.repo(REPO)
    sync.github.repo(OTHER)
    far = sync.github.issue(OTHER, "Sort by date", status="Todo")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", text="When a note is searched."), "2-sort-by-date": issue("Sort by date", twin=far)})
    report(sync, tmp_path, status=(0,))
    near = f"{REPO}#1"
    edited(store, "1-fold-accents", issue("Fold accents", text="When a note is searched.", labels=["search"], twin=near))
    edited(store, "2-sort-by-date", issue("Sort by date and title", twin=far))
    sync.github.edit(near, body="When a note is searched or sorted.", updated_at="2026-01-01T00:00:00Z")
    before = len(sync.github.requests())

    found = report(sync, tmp_path, status=(0,))

    sent = [(one.op, one.address, one.status) for one in sync.github.requests()[before:] if one.address in (near, far)]
    assert sent[: sent.index(("update", far, 200)) + 1] == [("issue", far, 304), ("issue", near, 200), ("add-labels", near, 200), ("issue", far, 304), ("update", far, 200)]
    assert sorted((one["local"], one["attribute"]) for one in found["pushed"]) == [("1-fold-accents", "labels"), ("2-sort-by-date", "title")]
    assert [(one["local"], one["attribute"]) for one in found["pulled"]] == [("1-fold-accents", "text")]
    assert (sync.github.state_of(near)["body"], sync.github.state_of(near)["labels"], sync.github.state_of(far)["title"]) == ("When a note is searched or sorted.", ["search"], "Sort by date and title")
    assert text_of(store, "1-fold-accents") == issue("Fold accents", text="When a note is searched or sorted.", labels=["search"], twin=near)


# Rule 747: failures that go away and failures that stay.


def test_a_failure_that_goes_away_is_tried_again_and_one_that_stays_waits_until_a_side_changes(sync, isolated, tmp_path):
    """A write that GitHub answers with 500 is sent again in the same sync run, under the same step, and is done. A
    write that GitHub refuses with 422 has failed for good: the sync run names it and ends with 3, and no later sync
    run sends it again while both sides are as they were; once the local issue changes, it is sent again."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    report(sync, tmp_path, status=(0,))
    twin = f"{REPO}#1"
    edited(store, "1-fold-accents", issue("Fold all accents", twin=twin))
    sync.github.refuse("update", 500, "Server Error")
    passing = report(sync, tmp_path, status=(0,))
    edited(store, "1-fold-accents", issue("Fold every accent", twin=twin))
    sync.github.refuse("update", 422, "Validation Failed")
    before = len(sync.github.requests())

    refused = report(sync, tmp_path, status=(3,))
    again = report(sync, tmp_path, status=(3,))
    quiet = writes(sync.github, before)
    edited(store, "1-fold-accents", issue("Fold each accent", twin=twin))
    changed = report(sync, tmp_path, status=(0,))

    assert ([one["to"] for one in passing["pushed"]], passing["failures"]) == (["Fold all accents"], [])
    assert len({entry["step_id"] for entry in syncdb.Db().log(NAME) if entry["run"] == passing["run"]}) == 1
    assert refused["failures"] == [{"local": "1-fold-accents", "github": twin, "attribute": "title", "step": "write-github", "answer": "GitHub answered 422: Validation Failed"}]
    assert [(one["kind"], one["attribute"]) for one in refused["open_items"]] == [("failure", "title")]
    assert (quiet, again["failures"], [(one["kind"], one["attribute"]) for one in again["open_items"]]) == ([f"update {twin}"], [], [("failure", "title")])
    assert ([one["to"] for one in changed["pushed"]], changed["open_items"], sync.github.state_of(twin)["title"]) == (["Fold each accent"], [], "Fold each accent")


# Rule 748: where a twin is created, and where one is written.


def test_a_twin_is_created_in_the_repository_the_sync_config_creates_in_and_written_where_it_is(sync, isolated, tmp_path):
    """A sync config that names another repository to create in gets every new twin there. A twin that exists is
    written in its own repository, by its number, also where no table of the sync config names that repository."""
    third = "acme/elsewhere"
    for repo in (REPO, OTHER, third):
        sync.github.repo(repo)
    far = sync.github.issue(third, "Sort by date", status="Todo")
    config = f'format = 1\n\n[product.coduck]\nproduct = "{PRODUCT}"\n\n[product.github]\nrepo = "{REPO}"\ncreate_in = "{OTHER}"\n'
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date", twin=far)}, config)

    first = report(sync, tmp_path, status=(0,))
    edited(store, "2-sort-by-date", issue("Sort by date and title", twin=far))
    second = report(sync, tmp_path, status=(0,))

    made = f"{OTHER}#1"
    assert first["created"] == {"local": [], "github": [{"local": "1-fold-accents", "github": made, "where": OTHER}]}
    assert [one.path for one in sync.github.requests() if one.op == "create"] == [f"repos/{OTHER}/issues"]
    assert second["pushed"] == [{"local": "2-sort-by-date", "github": far, "attribute": "title", "from": "Sort by date", "to": "Sort by date and title"}]
    assert (sync.github.state_of(far)["title"], sync.github.state_of(made)["status"], second["created"]) == ("Sort by date and title", "Todo", {"local": [], "github": []})
    assert [address for address, held in sync.github.holds()["issues"].items() if held["repo"] == REPO] == []


# Rule 750: the creates of an hour.


def test_creates_stop_at_the_limit_of_an_hour_and_go_on_in_a_later_sync_run(sync, isolated, tmp_path):
    """A sync run creates no more issues on GitHub than the hour allows, counted over every sync config from the
    sync log: with a limit of two, it creates the twins of the first two issues, says in its plan and in its report
    how many creates are left, and ends with 3. A sync run of another sync config, of another product and another
    repository, creates none within that limit either, since the two creates of the hour count for it too. A sync
    run within a higher limit creates the rest."""
    notes = "2-notes"
    gs.seeded(
        isolated,
        {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date"), "3-dark-mode": issue("Dark mode"), "4-export-to-pdf": sf.issue("Export to PDF", product=notes, state="todo")},
        {PRODUCT: sf.product("Work"), notes: sf.product("Notes")},
    )
    sync.github.repo(REPO)
    sync.github.repo(OTHER)
    sync.registered(NAME, gs.coduck_config())
    sync.registered("notes", gs.coduck_config(product=notes, repo=OTHER))

    planned = json.loads(child(sync, tmp_path, "syncrun.CREATES_PER_HOUR = 2", "plan", "-j", NAME).out)
    capped = child(sync, tmp_path, "syncrun.CREATES_PER_HOUR = 2", "run", "-j", "-y", NAME)
    found = json.loads(capped.out)
    again = json.loads(child(sync, tmp_path, "syncrun.CREATES_PER_HOUR = 2", "run", "-j", "-y", NAME).out)
    other = child(sync, tmp_path, "syncrun.CREATES_PER_HOUR = 2", "run", "-j", "-y", "notes")
    made = [held["repo"] for held in sync.github.holds()["issues"].values()]
    later = [report(sync, tmp_path, status=(0,)), report(sync, tmp_path, name="notes", status=(0,))]

    assert (planned["creates_left"], [step["local"] for step in planned["steps"]]) == (1, ["1-fold-accents", "2-sort-by-date"])
    assert (capped.status, found["creates_left"], [one["local"] for one in found["created"]["github"]]) == (3, 1, ["1-fold-accents", "2-sort-by-date"])
    assert (again["status"], again["creates_left"], again["created"]["github"]) == (3, 1, [])
    assert (other.status, json.loads(other.out)["creates_left"], json.loads(other.out)["created"]["github"], made) == (3, 1, [], [REPO, REPO])
    assert [(each["creates_left"], [one["local"] for one in each["created"]["github"]]) for each in later] == [(0, ["3-dark-mode"]), (0, ["4-export-to-pdf"])]
    assert len(sync.github.holds()["issues"]) == 4


# Rule 751: the report.


def test_the_report_is_made_from_the_sync_log(sync, isolated, tmp_path):
    """The report that a sync run prints is the one made again from the entries of the sync log that the sync run
    wrote, with the open items it left: every write with its value before and after, a text as the number of its
    lines and its digest and never as the text, each create with where, and each conflict."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", text="When a note is searched."), "2-sort-by-date": issue("Sort by date")})
    report(sync, tmp_path, status=(0,))
    first, second = f"{REPO}#1", f"{REPO}#2"
    arriving = sync.github.issue(REPO, "Search is slow")
    sync.github.edit(first, body="When a note is searched.\nOr sorted.")
    sync.github.edit(second, title="Sort by date, newest first")
    edited(store, "1-fold-accents", issue("Fold all accents", text="When a note is searched.", twin=first))
    edited(store, "2-sort-by-date", issue("Sort by the date", twin=second))

    ran = run(sync, tmp_path, "-j", "-y")

    found = json.loads(ran.out)
    entries = [entry for entry in syncdb.Db().log(NAME) if entry["run"] == found["run"]]
    left = syncplan.Plan(None, None, None, (), tuple(found["open_items"]), found["creates_left"], tuple(found["not_issue_files"]))  # ty: ignore[invalid-argument-type]
    assert syncplan.report_json(NAME, found["run"], found["status"], entries, left, found["folder"]) == found
    assert found["pushed"] == [{"local": "1-fold-accents", "github": first, "attribute": "title", "from": "Fold accents", "to": "Fold all accents"}]
    assert found["pulled"] == [{"local": "1-fold-accents", "github": first, "attribute": "text", "from": {"lines": 1, "digest": hashlib.sha256(b"When a note is searched.").hexdigest()}, "to": {"lines": 2, "digest": hashlib.sha256(b"When a note is searched.\nOr sorted.").hexdigest()}}]
    assert (found["created"], found["conflicts"]) == ({"local": [{"local": "3-search-is-slow", "github": arriving, "where": PRODUCT}], "github": []}, [{"local": "2-sort-by-date", "github": second, "attribute": "title"}])
    assert (ran.status, "Or sorted." in ran.out or "Or sorted." in json.dumps(entries)) == (3, False)
    printed = run(sync, tmp_path, "-y").out
    assert printed == "".join(f"{line}\n" for line in syncplan.report_lines(json.loads(run(sync, tmp_path, "-j", "-y").out) | {"run": found["run"] + 1}, {}))


# Rules 688 to 690, as a sync run holds them: a twin that is not where it was.


def test_a_twin_that_was_deleted_gets_no_new_twin_and_is_an_open_item(sync, isolated, tmp_path):
    """Rule 688: before it writes to a twin, the sync run reads it by its number, and finds that it was deleted. The
    local issue is left as it is, no new twin is created for it, the twin that is gone is an open item, in this sync
    run and in the next, and both end with 3."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    report(sync, tmp_path, status=(0,))
    twin = f"{REPO}#1"
    sync.github.delete(twin)
    edited(store, "1-fold-accents", issue("Fold all accents", twin=twin))
    before = len(sync.github.requests())

    found = [report(sync, tmp_path, status=(3,)), report(sync, tmp_path, status=(3,))]

    assert [[(one["kind"], one["local"], one["github"], one["attribute"]) for one in each["open_items"]] for each in found] == [[("gone", "1-fold-accents", twin, None)]] * 2
    assert (text_of(store, "1-fold-accents"), writes(sync.github, before)) == (issue("Fold all accents", twin=twin), [])
    assert [entry["step"] for entry in syncdb.Db().log(NAME) if entry["run"] >= found[0]["run"]] == ["gone"]


def test_a_twin_is_not_taken_as_gone_because_a_list_lacks_it(sync, isolated, tmp_path):
    """Rule 689: GitHub's lists show a new issue only some seconds after it was made. A twin that the sync run just
    created is kept from the answer of its create, so the next sync run, whose lists lack it still, creates no
    second one and leaves no open item."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    sync.github.lag(4)

    found = [report(sync, tmp_path, status=(0,)), report(sync, tmp_path, status=(0,))]

    assert (len([one for one in sync.github.requests() if one.op == "create"]), sorted(sync.github.holds()["issues"])) == (1, [f"{REPO}#1"])
    assert ([each["open_items"] for each in found], found[1]["created"]) == ([[], []], {"local": [], "github": []})
    assert text_of(store, "1-fold-accents") == issue("Fold accents", twin=f"{REPO}#1")


@pytest.mark.parametrize("status", [404, 403])
def test_a_twin_the_login_may_not_read_is_reported_and_its_pair_is_left_alone(sync, isolated, tmp_path, status: int):
    """Rule 690: a twin in a repository that the login of gh may not read, or that is not there for it, is read by
    its number at every look. The sync run reports it as a failure that stays, with what GitHub answered, writes
    nothing of the pair to either side, and ends with 3."""
    sync.github.repo(REPO)
    sync.github.repo(OTHER)
    twin = sync.github.issue(OTHER, "Fold accents", status="Todo")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold all accents", twin=twin)})
    if status == 404:
        sync.github.hide(OTHER)
    else:
        sync.github.refuse({"op": "issue", "address": twin}, 403, "Resource protected by organization SAML enforcement.", times=20)

    planned = json.loads(sync.run(tmp_path, "gh", "sync", "plan", "-j", NAME).out)
    found = report(sync, tmp_path, status=(3,))

    assert [(one["kind"], one["local"], one["github"], one["attribute"]) for one in found["open_items"]] == [("failure", "1-fold-accents", twin, None)]
    assert (found["pushed"], found["pulled"], found["conflicts"], planned["steps"]) == ([], [], [], [{"step": "found", "local": "1-fold-accents", "github": twin, "attribute": None, "from": None, "to": None, "where": None}])
    assert (text_of(store, "1-fold-accents"), writes(sync.github)) == (issue("Fold all accents", twin=twin), [])


def test_a_twin_field_that_names_a_pull_request_is_a_failure_and_nothing_is_written(sync, isolated, tmp_path):
    """Rule 690: GitHub answers a pull request where an issue is asked for by its number, and the GitHub sync reads
    and writes none. A local issue whose twin field names one is left as it is: the sync run reports a failure
    that stays, creates no twin for it and no local issue for the pull request, writes nothing, and ends with 3."""
    sync.github.repo(REPO)
    pull = sync.github.pull_request(REPO)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold all accents", twin=pull)})

    found = report(sync, tmp_path, status=(3,))

    assert [(one["kind"], one["local"], one["github"], one["attribute"]) for one in found["open_items"]] == [("failure", "1-fold-accents", pull, None)]
    assert (found["created"], found["pushed"], found["pulled"], found["conflicts"]) == ({"local": [], "github": []}, [], [], [])
    assert (text_of(store, "1-fold-accents"), [name for name in sf.files_at(store) if name.startswith("issues/")], writes(sync.github)) == (issue("Fold all accents", twin=pull), ["issues/1-fold-accents.md"], [])


def test_a_pair_that_leaves_every_sync_set_is_named_once_and_merged_no_more(sync, isolated, tmp_path):
    """A pair is merged while one of its issues is in a sync set: the label that a filter of both sides asks for,
    taken off the local issue, is taken off the twin, and then neither issue is in a sync set. The sync run names
    the pair as left, once, and merges it no more: a title that changes after is not carried. With the label back
    on the local issue the pair is merged again, and the label and the title reach the twin."""
    filters = '[sync.filters]\nlabels = { all = ["shared"] }\n'
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", labels=["shared"])}, gs.coduck_config(more=filters))
    report(sync, tmp_path, status=(0,))
    twin = f"{REPO}#1"
    edited(store, "1-fold-accents", issue("Fold accents", twin=twin))

    leaving = report(sync, tmp_path, status=(0,))
    edited(store, "1-fold-accents", issue("Fold all accents", twin=twin))
    out = report(sync, tmp_path, status=(0,))
    edited(store, "1-fold-accents", issue("Fold all accents", labels=["shared"], twin=twin))
    back = report(sync, tmp_path, status=(0,))

    assert (leaving["pushed"], leaving["left"]) == ([{"local": "1-fold-accents", "github": twin, "attribute": "labels", "from": ["shared"], "to": []}], [{"local": "1-fold-accents", "github": twin}])
    assert (out["pushed"], out["left"], out["created"]) == ([], [], {"local": [], "github": []})
    assert sorted((one["attribute"], one["to"]) for one in back["pushed"]) == [("labels", ["shared"]), ("title", "Fold all accents")]
    assert (sync.github.state_of(twin)["title"], sync.github.state_of(twin)["labels"]) == ("Fold all accents", ["shared"])
    assert [entry["step"] for entry in syncdb.Db().log(NAME) if entry["step"] in ("left", "back")] == ["left", "back"]


def test_a_pair_made_by_hand_that_leaves_every_sync_set_is_named_too(sync, isolated, tmp_path):
    """A pair that a sync run found in a twin field and never wrote is named as left once neither of its issues is
    in a sync set any more: the sync log holds that the pair came into a sync set when the sync run first merged
    it. A pair that the sync run found outside its sync sets, as it finds every pair of its local issue store,
    never was in one, and is not named."""
    filters = '[sync.filters]\nlabels = { all = ["shared"] }\n'
    sync.github.repo(REPO)
    inside = sync.github.issue(REPO, "Fold accents", status="Todo", labels=["shared"])
    outside = sync.github.issue(REPO, "Sort by date", status="Todo")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", labels=["shared"], twin=inside), "2-sort-by-date": issue("Sort by date", twin=outside)}, gs.coduck_config(more=filters))

    first = report(sync, tmp_path, status=(0,))
    sync.github.edit(inside, labels=[])
    edited(store, "1-fold-accents", issue("Fold accents", twin=inside))
    second = report(sync, tmp_path, status=(0,))
    third = report(sync, tmp_path, status=(0,))

    assert (first["edits"], first["left"]) == ([{"local": "1-fold-accents", "github": inside}, {"local": "2-sort-by-date", "github": outside}], [])
    assert (second["left"], second["pushed"], second["pulled"], third["left"]) == ([{"local": "1-fold-accents", "github": inside}], [], [], [])
    assert [(entry["step"], entry["local"]) for entry in syncdb.Db().log(NAME)] == [("found", "1-fold-accents"), ("found", "2-sort-by-date"), ("back", "1-fold-accents"), ("left", "1-fold-accents")]


def test_a_write_that_finds_its_twin_moved_is_no_failure_that_stays_and_the_twin_is_followed(sync, isolated, tmp_path, monkeypatch, capsys):
    """GitHub answers a write to an issue that was transferred with where it went, and writes nothing. Here the twin
    is transferred after the sync run read it again and before it writes to it: the step has failed and the sync
    run ends with 3, but nothing is kept as a failure that stays, and the twin is taken out of what the database
    holds of GitHub. So the next sync run reads the twin by its number, follows it to its new place and writes
    the title there."""
    sync.github.repo(REPO)
    sync.github.repo(OTHER)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    report(sync, tmp_path, status=(0,))
    twin = f"{REPO}#1"
    edited(store, "1-fold-accents", issue("Fold all accents", twin=twin))
    for name, value in sync.stand_in.env().items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(syncrun, "WRITE_PAUSE", 0)
    update, places = syncgithub.GitHub.update, []

    def moved_first(self, address, changes):
        if not places:
            places.append(sync.github.transfer(address, OTHER))
        return update(self, address, changes)

    monkeypatch.setattr(syncgithub.GitHub, "update", moved_first)

    status = cli.main(["gh", "sync", "run", "-j", "-y", NAME])

    found = json.loads(capsys.readouterr().out)
    kept_twin = syncdb.Db().remote(twin)
    later = report(sync, tmp_path, status=(0,))
    (moved,) = places
    assert (status, [(one["step"], one["attribute"], one["answer"].startswith("GitHub answered 301: ")) for one in found["failures"]]) == (3, [("write-github", "title", True)])
    assert (found["open_items"], syncdb.Db().failures("coduck:default"), kept_twin) == ([], [], None)
    assert (later["moved"], [(one["github"], one["to"]) for one in later["pushed"]]) == ([{"local": "1-fold-accents", "from": twin, "to": moved}], [(moved, "Fold all accents")])
    assert (text_of(store, "1-fold-accents"), sync.github.state_of(moved)["title"]) == (issue("Fold all accents", twin=moved), "Fold all accents")


def moving_at_the_status(sync: gs.Sync, monkeypatch: pytest.MonkeyPatch, twin: str, then: Callable[[str], object] | None = None) -> list[str]:
    """Has the twin transferred to the other repository just before the sync run of this process writes an issue
    status, with what `then` does to the new place after GitHub took that write; answers the list that will hold
    the new place."""
    for name, value in sync.stand_in.env().items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(syncrun, "WRITE_PAUSE", 0)
    set_status = syncgithub.GitHub.set_status
    places: list[str] = []

    def moved_first(self: syncgithub.GitHub, node_id: str, status_id: str) -> None:
        first = not places
        if first:
            places.append(sync.github.transfer(twin, OTHER, raw=then is not None))
        set_status(self, node_id, status_id)
        if first and then is not None:
            then(places[0])

    monkeypatch.setattr(syncgithub.GitHub, "set_status", moved_first)
    return places


def test_an_issue_status_that_reaches_a_twin_which_moved_is_done_and_the_twin_is_followed(sync, isolated, tmp_path, monkeypatch, capsys):
    """An issue status is written by the node id of the issue, which GitHub takes wherever the issue is. Here the
    twin is transferred after the sync run read it again and before it writes the issue status: GitHub writes it at
    the new place, and the read back by the number answers the twin there, with what was sent. So the step is done
    and the sync base moves, as rule 745 has it for any value read back, and the twin is taken out of what the
    database holds of GitHub at its old address. The next round therefore reads it by its number and follows it,
    nothing is left, and the sync run after it writes nothing."""
    sync.github.repo(REPO)
    sync.github.repo(OTHER)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    report(sync, tmp_path, status=(0,))
    twin = f"{REPO}#1"
    edited(store, "1-fold-accents", issue("Fold accents", "in progress", twin=twin))
    places = moving_at_the_status(sync, monkeypatch, twin)

    status = cli.main(["gh", "sync", "run", "-j", "-y", NAME])

    found = json.loads(capsys.readouterr().out)
    kept_twin, (pair,) = syncdb.Db().remote(twin), syncdb.Db().pairs("coduck:default")
    before = len(sync.github.requests())
    later = report(sync, tmp_path, status=(0,))
    (moved,) = places
    assert (status, found["failures"], found["open_items"]) == (0, [], [])
    assert found["pushed"] == [{"local": "1-fold-accents", "github": twin, "attribute": "state", "from": "Todo", "to": "In progress"}]
    assert found["moved"] == [{"local": "1-fold-accents", "from": twin, "to": moved}]
    assert [entry["result"] for entry in syncdb.Db().log(NAME) if (entry["run"], entry["step"], entry["attribute"]) == (found["run"], "write-github", "state")] == ["begun", "done"]
    assert (kept_twin, pair.twin, pair.base["state"]) == (None, moved, syncvalues.Base("in progress", STATUS_IDS["In progress"]))
    assert (text_of(store, "1-fold-accents"), sync.github.state_of(moved)["status"]) == (issue("Fold accents", "in progress", twin=moved), "In progress")
    assert (later["pushed"], later["pulled"], later["moved"], writes(sync.github, before)) == ([], [], [], [])


def test_an_issue_status_whose_twin_moved_out_of_reach_has_failed_and_no_failure_stays(sync, isolated, tmp_path, monkeypatch, capsys):
    """Where the twin moved as its issue status was written and cannot be read at its new place, here since it was
    deleted there, nobody knows whether it holds the issue status: GitHub answers the read back by the number with
    301 and where the twin went. The step has failed with that answer and the sync base stays, nothing is kept as
    a failure that stays, and the twin is taken out of what the database holds of GitHub, so that the next sync
    run reads it by its number and names it as a twin that cannot be read."""
    sync.github.repo(REPO)
    sync.github.repo(OTHER)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    report(sync, tmp_path, status=(0,))
    twin = f"{REPO}#1"
    edited(store, "1-fold-accents", issue("Fold accents", "in progress", twin=twin))
    places = moving_at_the_status(sync, monkeypatch, twin, sync.github.delete)

    status = cli.main(["gh", "sync", "run", "-j", "-y", NAME])

    found = json.loads(capsys.readouterr().out)
    kept_twin, (pair,) = syncdb.Db().remote(twin), syncdb.Db().pairs("coduck:default")
    later = report(sync, tmp_path, status=(3,))
    (moved,) = places
    said = f"GitHub answered 301: the twin moved to {moved}, where it cannot be read after its issue status was written"
    assert (status, [(one["step"], one["attribute"], one["answer"]) for one in found["failures"]]) == (3, [("write-github", "state", said)])
    assert (found["pushed"], found["open_items"], syncdb.Db().failures("coduck:default"), kept_twin) == ([], [], [], None)
    assert (pair.twin, pair.base["state"]) == (twin, syncvalues.Base("todo", STATUS_IDS["Todo"]))
    assert [(one["kind"], one["local"], one["github"], one["attribute"]) for one in later["open_items"]] == [("failure", "1-fold-accents", twin, None)]
    assert (later["pushed"], later["moved"], text_of(store, "1-fold-accents")) == ([], [], issue("Fold accents", "in progress", twin=twin))


def test_a_local_issue_that_the_store_refuses_to_create_is_planned_again_by_the_next_sync_run(sync, isolated, tmp_path):
    """A create of a local issue that the local issue store refuses has failed in that sync run alone. Here the path
    of the new file is taken by a file that is no issue file, and the GitHub sync writes over no file: the sync run
    names the failure and ends with 3, keeps no open item for it, and each later sync run plans the create again
    and reports the failure again, until the path is free."""
    folder = tmp_path / "issues"
    folder.mkdir()
    taken = folder / "1-search-is-slow.md"
    taken.write_text("Notes on the search.\n")
    sync.github.repo(REPO)
    arriving = sync.github.issue(REPO, "Search is slow")
    sync.registered("files", gs.files_config(folder))

    found = [report(sync, tmp_path, name="files", status=(3,)), report(sync, tmp_path, name="files", status=(3,))]
    taken.unlink()
    later = report(sync, tmp_path, name="files", status=(0,))

    failure = {"local": None, "github": arriving, "attribute": None, "step": "create-local", "answer": f"{taken} is there already, and the GitHub sync writes over no file"}
    assert [(each["failures"], each["open_items"], each["created"]["local"]) for each in found] == [([failure], [], [])] * 2
    assert (later["created"]["local"], later["failures"]) == ([{"local": str(taken), "github": arriving, "where": str(taken)}], [])
    assert taken.read_text() == sf.thing([("state", "inbox"), ("twin", arriving)], "Search is slow", None)


# The values a sync run creates with and writes, by the attribute value mappings of its sync config.


def test_a_sync_run_binds_the_issue_statuses_of_another_repository_and_a_plan_binds_none(sync, isolated, tmp_path):
    """Rule 679, as a sync run holds it: the status names of a repository other than the one the sync config names
    are bound to their ids the first time a sync run meets a twin there, and a plan binds none. The binding holds
    once the repository renames a status: after In progress became Doing there, and a twin in a status that the
    kept list lacks made the sync run list the statuses anew, a local issue that goes to in progress is still
    written as the status that had that name, and not as In review, the next of its row."""
    sync.github.repo(REPO)
    sync.github.repo(OTHER)
    far = sync.github.issue(OTHER, "Sort by date", status="Todo")
    seen = sync.github.issue(OTHER, "Dark mode", status="Todo")
    store = started(sync, isolated, {"1-sort-by-date": issue("Sort by date", twin=far), "2-dark-mode": issue("Dark mode", twin=seen)})

    planned = sync.run(tmp_path, "gh", "sync", "plan", NAME)
    unbound = syncdb.Db().bound(NAME, OTHER)
    report(sync, tmp_path, status=(0,))
    bound = syncdb.Db().bound(NAME, OTHER)
    sync.github.rename_status(OTHER, "In progress", "Doing")
    blocked = sync.github.add_status(OTHER, "Blocked", "planned")
    sync.github.edit(seen, status="Blocked")
    edited(store, "1-sort-by-date", issue("Sort by date", "in progress", twin=far))
    found = report(sync, tmp_path, status=(0,))

    assert (planned.status, unbound, bound) == (0, None, STATUS_IDS)
    assert found["pushed"] == [{"local": "1-sort-by-date", "github": far, "attribute": "state", "from": "Todo", "to": "Doing"}]
    assert (sync.github.state_of(far)["status"], syncdb.Db().bound(NAME, OTHER)) == ("Doing", STATUS_IDS)
    assert [(status.id, status.name) for status in syncdb.Db().statuses(OTHER) or () if status.id in ("S_4", blocked)] == [("S_4", "Doing"), (blocked, "Blocked")]


def test_in_a_repository_without_issue_statuses_a_state_is_open_or_closed_with_a_reason(sync, isolated, tmp_path):
    """Where the repository has no issue statuses, a twin is created open, and one whose local issue is complete is
    then closed as completed by an update of its state; an issue that was closed as not planned arrives as
    cancelled, and an open one as inbox. A local state that changes among the open ones writes nothing, and one
    that is reopened opens the twin."""
    sync.github.repo(REPO, statuses=False)
    closed = sync.github.issue(REPO, "Won't do", state="closed:not_planned")
    waiting = sync.github.issue(REPO, "Search is slow")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents"), "2-old-bug": issue("Old bug", "complete")})

    report(sync, tmp_path, status=(0,))
    first, second = f"{REPO}#3", f"{REPO}#4"
    made = [(sync.github.state_of(one)["state"], sync.github.state_of(one)["state_reason"]) for one in (first, second)]
    edited(store, "1-fold-accents", issue("Fold accents", "in progress", twin=first))
    edited(store, "2-old-bug", issue("Old bug", "todo", twin=second))
    before = len(sync.github.requests())
    later = report(sync, tmp_path, status=(0,))

    assert made == [("open", None), ("closed", "completed")]
    assert [one.body for one in sync.github.requests() if one.op == "update"][:1] == [{"state": "closed", "state_reason": "completed"}]
    assert ("state: cancelled\n" in text_of(store, "3-wont-do"), "state: inbox\n" in text_of(store, "4-search-is-slow")) == (True, True)
    assert (text_of(store, "3-wont-do").count(f"twin: {closed}\n"), text_of(store, "4-search-is-slow").count(f"twin: {waiting}\n")) == (1, 1)
    assert later["pushed"] == [{"local": "2-old-bug", "github": second, "attribute": "state", "from": "closed:completed", "to": "open"}]
    assert (writes(sync.github, before), sync.github.state_of(second)["state"], sync.github.state_of(first)["state"]) == ([f"update {second}"], "open", "open")


def test_a_row_of_labels_names_the_label_on_each_side(sync, isolated, tmp_path):
    """A row of the attribute value mapping of labels says which label on GitHub a local label is: a twin is created
    with the label of GitHub, a local issue with the local one, and a label that has no row keeps its name."""
    sync.github.repo(REPO)
    arriving = sync.github.issue(REPO, "Search is slow", labels=["defect", "search"])
    rows = '[[sync.value_mappings.labels]]\nlocal = "bug"\ngithub = "defect"\n'
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", labels=["bug", "export"])}, gs.coduck_config(more=rows))

    found = report(sync, tmp_path, status=(0,))
    twin = f"{REPO}#2"
    edited(store, "1-fold-accents", issue("Fold accents", labels=["export"], twin=twin))
    later = report(sync, tmp_path, status=(0,))

    assert (found["created"]["github"], [one.body["labels"] for one in sync.github.requests() if one.op == "create" and isinstance(one.body, dict)]) == ([{"local": "1-fold-accents", "github": twin, "where": REPO}], [["defect", "export"]])
    assert "labels:\n  - bug\n  - search\n" in text_of(store, "2-search-is-slow") and f"twin: {arriving}\n" in text_of(store, "2-search-is-slow")
    assert later["pushed"] == [{"local": "1-fold-accents", "github": twin, "attribute": "labels", "from": ["defect", "export"], "to": ["export"]}]
    assert sync.github.state_of(twin)["labels"] == ["export"]


def test_the_pairs_cache_follows_a_file_that_was_renamed_and_drops_the_pair_of_one_that_is_gone(sync, isolated, tmp_path):
    """Rule 737: once a sync run may write, it brings the pairs cache in line with the twin fields. A file that was
    renamed keeps its pair and its sync base under its new path, so a title that changed since is written to its
    twin and is no conflict. The pair of a file that is gone is dropped, and its twin, which is in the sync set
    still, gets a new file. The report names both."""
    folder = tmp_path / "issues"
    folder.mkdir()
    (folder / "1-fold.md").write_text(sf.thing([("state", "todo")], "Fold accents", None))
    (folder / "2-sort.md").write_text(sf.thing([("state", "todo")], "Sort by date", None))
    sync.github.repo(REPO)
    sync.registered("files", gs.files_config(folder))
    report(sync, tmp_path, name="files", status=(0,))
    first, second = f"{REPO}#1", f"{REPO}#2"
    old, new, gone = folder / "1-fold.md", folder / "1-fold-accents.md", folder / "2-sort.md"
    old.rename(new)
    new.write_text(sf.thing([("state", "todo"), ("twin", first)], "Fold all accents", None))
    gone.unlink()

    found = report(sync, tmp_path, name="files", status=(0,))

    back = folder / "2-sort-by-date.md"
    assert (found["renamed"], found["dropped"]) == ([{"from": str(old), "to": str(new), "github": first}], [{"local": str(gone), "github": second, "why": "gone"}])
    assert (found["pushed"], found["conflicts"]) == ([{"local": str(new), "github": first, "attribute": "title", "from": "Fold accents", "to": "Fold all accents"}], [])
    assert found["created"] == {"local": [{"local": str(back), "github": second, "where": str(back)}], "github": []}
    assert (pairs(f"files:{folder}/*.md|"), back.read_text()) == ({str(new): first, str(back): second}, sf.thing([("state", "todo"), ("twin", second)], "Sort by date", None))
    assert len([one for one in sync.github.requests() if one.op == "create"]) == 2


# Rules 850 to 852: what a look of a product sync asks GitHub for.

# The parameters that every list of a repository's issues carries, and those that name a page.
FIXED = ("per_page", "sort", "direction", "after", "page")
MILESTONES = ("1.8.0", "1.9.0")
# What the issues of the repository of the looks hold beside their titles, by their numbers: every other issue of
# the 120 holds nothing, is in Backlog and was made by the login of gh.
HELD: dict[int, dict[str, Any]] = {
    3: {"labels": ["bug"]},
    4: {"labels": ["Bug", "search"]},
    5: {"labels": ["search"], "milestone": "1.9.0"},
    6: {"labels": ["defect"], "milestone": "1.8.0", "assignees": ["mallard"]},
    7: {"assignees": [gh.LOGIN, "mallard"], "author": "teal"},
    8: {"status": "Done", "labels": ["bug"], "author": "teal"},
    9: {"status": "Todo", "assignees": [gh.LOGIN]},
    10: {"status": "In progress", "labels": ["crash"]},
}
GITHUB_FILTER, BOTH_FILTER = "[product.github.filters]\n", "[sync.filters]\n"
ELEVEN = ["bug", "search", "defect", "crash", *(f"label-{number}" for number in range(5, 12))]
# A sync config by what it adds to the smallest one, the lists its first look asks for, each by its parameters but
# those of FIXED, and the numbers of the issues that are in its sync set of GitHub, None for every issue.
LOOKS: list[tuple[str, str, list[dict[str, str]], tuple[int, ...] | None]] = [
    ("no filter", "", [{"state": "all"}], None),
    ("every label of the github filter", GITHUB_FILTER + 'labels = { all = ["bug", "search"] }\n', [{"state": "all", "labels": "bug,search"}], (4,)),
    ("any label of the github filter", GITHUB_FILTER + 'labels = { any = ["bug", "search"] }\n', [{"state": "all", "labels": "bug"}, {"state": "all", "labels": "search"}], (3, 4, 5, 8)),
    ("a label of both sides by its row", BOTH_FILTER + 'labels = { all = ["bug"] }\n\n[[sync.value_mappings.labels]]\nlocal = "bug"\ngithub = "defect"\n', [{"state": "all", "labels": "defect"}], (6,)),
    ("a label of both sides with two counterparts", BOTH_FILTER + 'labels = { all = ["bug"] }\n\n[[sync.value_mappings.labels]]\nlocal = "bug"\ngithub = ["defect", "crash"]\n', [{"state": "all"}], (6, 10)),
    ("labels of both sides that keep their names", BOTH_FILTER + 'labels = { any = ["BUG", "search"] }\n', [{"state": "all", "labels": "BUG"}, {"state": "all", "labels": "search"}], (3, 4, 5, 8)),
    ("the labels of both filters", GITHUB_FILTER + 'labels = { all = ["bug"] }\n\n' + BOTH_FILTER + 'labels = { all = ["search"] }\n', [{"state": "all", "labels": "bug,search"}], (4,)),
    ("one milestone", GITHUB_FILTER + 'milestone = ["1.9.0"]\n', [{"state": "all", "milestone": "2"}], (5,)),
    ("two milestones", GITHUB_FILTER + 'milestone = ["1.8.0", "1.9.0"]\n', [{"state": "all", "milestone": "1"}, {"state": "all", "milestone": "2"}], (5, 6)),
    ("a milestone the repository lacks", GITHUB_FILTER + 'milestone = ["2.0.0"]\n', [], ()),
    ("a milestone the repository has and one it lacks", GITHUB_FILTER + 'milestone = ["2.0.0", "1.9.0"]\n', [{"state": "all", "milestone": "2"}], (5,)),
    ("the milestones of both filters", GITHUB_FILTER + 'milestone = ["1.8.0", "1.9.0"]\n\n' + BOTH_FILTER + 'milestone = ["1.9.0", "2.0.0"]\n', [{"state": "all", "milestone": "2"}], (5,)),
    ("any assignee", GITHUB_FILTER + f'assignees = {{ any = ["{gh.LOGIN}", "mallard"] }}\n', [{"state": "all", "assignee": gh.LOGIN}, {"state": "all", "assignee": "mallard"}], (6, 7, 9)),
    ("every assignee", GITHUB_FILTER + f'assignees = {{ all = ["{gh.LOGIN}", "mallard"] }}\n', [{"state": "all", "assignee": gh.LOGIN}], (7,)),
    ("the reviewer's name in the filter of both sides", BOTH_FILTER + f'assignees = {{ any = ["{REVIEWER}"] }}\n', [{"state": "all", "assignee": gh.LOGIN}], (7, 9)),
    ("one author", GITHUB_FILTER + 'author = ["Teal"]\n', [{"state": "all", "creator": "Teal"}], (7, 8)),
    ("two authors", GITHUB_FILTER + 'author = ["teal", "mallard"]\n', [{"state": "all", "creator": "teal"}, {"state": "all", "creator": "mallard"}], (7, 8)),
    ("issue statuses of open issues", GITHUB_FILTER + 'state = ["Todo", "In progress"]\n', [{"state": "open"}], (9, 10)),
    ("an issue status of closed issues", GITHUB_FILTER + 'state = ["Done"]\n', [{"state": "closed"}], (8,)),
    ("issue statuses of open and of closed issues", GITHUB_FILTER + 'state = ["Todo", "Done"]\n', [{"state": "all"}], (8, 9)),
    ("a local state of both sides", BOTH_FILTER + 'state = ["in progress"]\n', [{"state": "open"}], (10,)),
    ("a local state of closed issues and a label", BOTH_FILTER + 'state = ["complete"]\nlabels = { all = ["bug"] }\n', [{"state": "closed", "labels": "bug"}], (8,)),
    ("a second field that would need several lists", GITHUB_FILTER + 'labels = { any = ["bug", "search"] }\nauthor = ["teal", "mallard"]\n', [{"state": "all", "labels": "bug"}, {"state": "all", "labels": "search"}], (8,)),
    ("a field of one value beside the one that is split", GITHUB_FILTER + 'labels = { any = ["bug", "search"] }\nmilestone = ["1.9.0"]\n', [{"state": "all", "labels": "bug", "milestone": "2"}, {"state": "all", "labels": "search", "milestone": "2"}], (5,)),
    ("more values than a look splits", GITHUB_FILTER + f"labels = {{ any = {json.dumps(ELEVEN)} }}\nauthor = [\"teal\"]\n", [{"state": "all", "creator": "teal"}], (8,)),
]


def looks_repository(sync: gs.Sync) -> list[str]:
    """The repository of the looks: 120 issues, which is more than a page, of which those of HELD hold something,
    and a pull request."""
    sync.github.repo(REPO, milestones=MILESTONES, assignable=(gh.LOGIN, "mallard"))
    made = [sync.github.issue(REPO, f"Issue {number}", **HELD.get(number, {})) for number in range(1, 121)]
    sync.github.pull_request(REPO)
    return made


def in_process(sync: gs.Sync, monkeypatch) -> None:
    """Puts the stand-in for gh first on the PATH of the test's own process."""
    for name, value in sync.stand_in.env().items():
        monkeypatch.setenv(name, value)


def lists_asked(requests: Sequence[gh.Request]) -> list[dict[str, str]]:
    """The lists of issues that the requests asked for, each by the parameters of its first page but those every
    list carries."""
    return [{key: value for key, value in one.query.items() if key not in FIXED} for one in requests if one.op == "issues" and "after" not in one.query]


def looked(requests: Sequence[gh.Request]) -> list[tuple[str, str | None]]:
    """What a look asked of the issues of GitHub: each list, each query for update times and each read of an issue
    by its number, with its address."""
    return [(one.op, one.address) for one in requests if one.op in ("issues", "update-times", "issue") and "after" not in one.query]


@pytest.mark.parametrize(("more", "listed", "passing"), [case[1:] for case in LOOKS], ids=[case[0] for case in LOOKS])
def test_the_first_look_asks_for_what_the_filters_can_pass_and_plans_as_the_whole_list_does(sync, isolated, tmp_path, monkeypatch, more: str, listed: list[dict[str, str]], passing: tuple[int, ...] | None):
    """Rules 850 and 851: the first look of a product sync sends the filters of its sync config as far as GitHub's
    list takes them, and its plan is the plan that the whole list of the repository gives: the same five sets and
    the same steps. A choice of every label is one list, and one of any label a list for each; a local label of the
    filter of both sides goes as the one label on GitHub that its row names, and is not sent where the row names
    two; a milestone goes by its number, a list for each title, and one the repository lacks gives no list; of a
    choice of every assignee one login is sent, and of one of any a list for each, the reviewer's name as the login
    it stands for; an author is a list for each login; and the state is open or closed where every state the
    filters pass is that, and else all. Only one field is split into several lists: a second one that would need
    several is not sent, one of a single value goes with each list, and a field of more than ten values is not
    split. A sync config with no filter asks for every issue, as before. The first look reads no update times,
    since the database holds no issue yet."""
    made = looks_repository(sync)
    started(sync, isolated, {}, gs.coduck_config(more=more))
    in_process(sync, monkeypatch)
    before = len(sync.github.requests())

    plan, _ = syncrun.plan_of(NAME)
    sent = sync.github.requests()[before:]
    monkeypatch.setattr(syncrun, "selections", lambda *given: (syncgithub.WHOLE,))
    whole, _ = syncrun.plan_of(NAME)

    assert lists_asked(sent) == listed
    assert (plan.sets, plan.steps) == (whole.sets, whole.steps)
    assert plan.sets.gh == (set(made) if passing is None else {f"{REPO}#{number}" for number in passing})
    assert [step.github for step in plan.steps] == sorted(plan.sets.gh, key=syncplan.order) and {step.step for step in plan.steps} <= {"create-local"}
    assert [one.op for one in sent if one.op in ("update-times", "issue")] == []
    assert len([one for one in sent if one.op == "milestones"]) == ("milestone" in more)
    assert lists_asked(sync.github.requests()[before + len(sent) :]) == [{"state": "all"}]


def test_an_issue_with_two_of_the_labels_of_a_choice_of_any_comes_once(sync, isolated, tmp_path):
    """Rule 851: the lists of a look are united. An issue that holds two of the labels of a choice of any is in two
    of them and arrives once."""
    sync.github.repo(REPO)
    both = sync.github.issue(REPO, "Search is slow", labels=["bug", "search"])
    one = sync.github.issue(REPO, "Export to PDF", labels=["search"])
    sync.github.issue(REPO, "Dark mode")
    store = started(sync, isolated, {}, gs.coduck_config(more=GITHUB_FILTER + 'labels = { any = ["bug", "search"] }\n'))

    found = report(sync, tmp_path, status=(0,))

    assert found["created"]["local"] == [{"local": "1-search-is-slow", "github": both, "where": PRODUCT}, {"local": "2-export-to-pdf", "github": one, "where": PRODUCT}]
    assert sorted(name for name in sf.files_at(store) if name.startswith("issues/")) == ["issues/1-search-is-slow.md", "issues/2-export-to-pdf.md"]


def test_a_twin_that_the_lists_of_a_look_lack_is_read_by_its_number_and_paired(sync, isolated, tmp_path, monkeypatch):
    """Rule 850: a local issue of the sync set names a twin that the filters of GitHub do not pass, so no list of
    the look holds it and the database does not either. The look reads it by its number, as it reads a twin in
    another repository, and the plan merges the pair as the plan of the whole list does."""
    sync.github.repo(REPO)
    twin = sync.github.issue(REPO, "Fold all accents", status="Todo")
    passed = sync.github.issue(REPO, "Search is slow", labels=["bug"])
    started(sync, isolated, {"1-fold-accents": issue("Fold accents", twin=twin)}, gs.coduck_config(more=GITHUB_FILTER + 'labels = { all = ["bug"] }\n'))
    in_process(sync, monkeypatch)
    before = len(sync.github.requests())

    plan, _ = syncrun.plan_of(NAME)
    sent = sync.github.requests()[before:]
    monkeypatch.setattr(syncrun, "selections", lambda *given: (syncgithub.WHOLE,))
    whole, _ = syncrun.plan_of(NAME)

    assert looked(sent) == [("issues", None), ("issue", twin)]
    assert (plan.sets.gh, plan.sets.paired, plan.sets.missing_local) == ({passed}, {"1-fold-accents": twin}, (passed,))
    assert (plan.sets, plan.steps) == (whole.sets, whole.steps)
    assert [(item["kind"], item["attribute"]) for item in plan.open_items] == [("conflict", "title")]


def test_a_later_look_asks_the_same_with_its_time_and_an_issue_that_comes_to_pass_arrives(sync, isolated, tmp_path):
    """Rules 850 and 693: every look sends what the first one sent, and a later one the time with it: one minute
    before the newest change that the look before it listed. An issue that gets the label of the filter after the
    first look changed since, so the list holds it and it arrives."""
    sync.github.repo(REPO)
    first = sync.github.issue(REPO, "Search is slow", labels=["bug"])
    later = sync.github.issue(REPO, "Export to PDF")
    store = started(sync, isolated, {}, gs.coduck_config(more=GITHUB_FILTER + 'labels = { all = ["bug"] }\n'))
    report(sync, tmp_path, status=(0,))
    newest = sync.github.state_of(first)["updated_at"]
    before = len(sync.github.requests())
    sync.github.edit(later, labels=["Bug"])

    found = report(sync, tmp_path, status=(0,))

    asked = lists_asked(sync.github.requests()[before:])
    assert asked[0] == {"state": "all", "labels": "bug", "since": asked[0]["since"]} and ghapi.seconds(asked[0]["since"]) == ghapi.seconds(newest) - 60
    assert found["created"]["local"] == [{"local": "2-export-to-pdf", "github": later, "where": PRODUCT}]
    assert "labels:\n  - bug\n" in text_of(store, "2-export-to-pdf")


def paired_under(sync: gs.Sync, isolated, more: str, **held: Any) -> tuple[Path, str, str]:
    """A product sync with the filter given and two pairs that a sync run merged, the twins made on GitHub with
    what is given and their local issues named after them; answers the state repository and the two twins."""
    sync.github.repo(REPO)
    sync.github.repo(OTHER)
    fold, sort = sync.github.issue(REPO, "Fold accents", **held), sync.github.issue(REPO, "Sort by date", **held)
    store = started(sync, isolated, {}, gs.coduck_config(more=more))
    return store, fold, sort


def test_a_twin_that_lost_the_label_of_the_filter_is_found_by_its_update_time_and_leaves_the_sync_set(sync, isolated, tmp_path):
    """Rule 852: a twin that loses the label a filter asks for has changed, and passes what the look sends no more,
    so no list holds it. The look asks GitHub for the update times of the issues that the database holds and its
    lists lack, in one request, finds that the twin changed, and reads it by its number. The label is taken off
    the local issue as well, and then neither issue is in a sync set: the pair is named as left, as before. The
    look after that finds the update time it kept and reads nothing."""
    store, fold, _ = paired_under(sync, isolated, BOTH_FILTER + 'labels = { all = ["shared"] }\n', status="Todo", labels=["shared"])
    report(sync, tmp_path, status=(0,))
    before = len(sync.github.requests())
    sync.github.edit(fold, labels=[])

    found = report(sync, tmp_path, status=(0,))
    again = len(sync.github.requests())
    quiet = report(sync, tmp_path, status=(0,))

    assert looked(sync.github.requests()[before:again]) == [("issues", None), ("update-times", None), ("issue", fold), ("issues", None), ("update-times", None)]
    assert (found["pulled"], found["left"]) == ([{"local": "1-fold-accents", "github": fold, "attribute": "labels", "from": ["shared"], "to": []}], [{"local": "1-fold-accents", "github": fold}])
    assert "labels:" not in text_of(store, "1-fold-accents") and "labels:\n  - shared\n" in text_of(store, "2-sort-by-date")
    assert (looked(sync.github.requests()[again:]), quiet["left"], quiet["pulled"]) == ([("issues", None), ("update-times", None)], [], [])


def test_a_twin_that_was_closed_under_a_filter_on_open_issues_is_found_by_its_update_time(sync, isolated, tmp_path):
    """Rule 852: the GitHub filter passes the issues in Todo, which are open, so the look asks for open issues. A
    twin that is closed is in no list after that. The look finds its update time changed, reads it by its number,
    and the state arrives at its local issue, which is in the sync set still."""
    store, fold, _ = paired_under(sync, isolated, GITHUB_FILTER + 'state = ["Todo"]\n', status="Todo")
    report(sync, tmp_path, status=(0,))
    before = len(sync.github.requests())
    sync.github.edit(fold, status="Done")

    found = report(sync, tmp_path, status=(0,))

    sent = sync.github.requests()[before:]
    assert lists_asked(sent)[0] | {"since": ""} == {"state": "open", "since": ""}
    assert looked(sent)[:3] == [("issues", None), ("update-times", None), ("issue", fold)]
    assert found["pulled"] == [{"local": "1-fold-accents", "github": fold, "attribute": "state", "from": "todo", "to": "complete"}]
    assert "state: complete\n" in text_of(store, "1-fold-accents") and "state: todo\n" in text_of(store, "2-sort-by-date")


@pytest.mark.parametrize("how", ["deleted", "transferred"])
def test_a_twin_that_github_resolves_no_more_or_elsewhere_is_read_by_its_number_as_a_twin_is(sync, isolated, tmp_path, how: str):
    """Rule 852: a twin that was deleted is in no list, and GitHub resolves its node id to nothing; one that was
    transferred resolves to an issue of another repository. The look reads either by its number, and what that
    read finds is treated as it is for any twin: the deleted one is an open item and gets no new twin, and the
    transferred one is followed into the twin field."""
    store, fold, sort = paired_under(sync, isolated, GITHUB_FILTER + 'labels = { all = ["shared"] }\n', status="Todo", labels=["shared"])
    report(sync, tmp_path, status=(0,))
    before = len(sync.github.requests())
    moved = sync.github.transfer(fold, OTHER) if how == "transferred" else sync.github.delete(fold)

    found = report(sync, tmp_path, status=(3,) if how == "deleted" else (0,))

    sent = sync.github.requests()[before:]
    assert looked(sent)[:3] == [("issues", None), ("update-times", None), ("issue", fold)]
    assert next(one.body["variables"] for one in sent if one.op == "update-times" and isinstance(one.body, dict)) == {"ids": [sync.github.holds()["issues"][fold]["node_id"]]}
    if how == "deleted":
        assert [(one["kind"], one["local"], one["github"]) for one in found["open_items"]] == [("gone", "1-fold-accents", fold)]
        assert (writes(sync.github, before), f"twin: {fold}\n" in text_of(store, "1-fold-accents")) == ([], True)
    else:
        assert (found["moved"], found["open_items"]) == ([{"local": "1-fold-accents", "from": fold, "to": moved}], [])
        assert f"twin: {moved}\n" in text_of(store, "1-fold-accents")
    assert f"twin: {sort}\n" in text_of(store, "2-sort-by-date")


def test_a_look_costs_one_list_and_one_request_for_the_update_times_whatever_the_repository_holds(sync, isolated, tmp_path):
    """Rules 850 and 852: of 300 issues three pass the filter, and two of them are twins that local issues name. A
    look with nothing changed sends one list, which GitHub answers as not modified, and one request for the update
    times of the three issues it knows, and reads no issue; so does a look after a change of an issue that passes
    nothing. An issue that the database holds and that did not change costs no read."""
    sync.github.repo(REPO)
    made = [sync.github.issue(REPO, f"Issue {number}", status="Todo", labels=["shared"] if number in (7, 150, 290) else []) for number in range(1, 301)]
    for at, number in enumerate((7, 150, 290), 1):
        sync.github.edit(made[number - 1], updated_at=f"2025-03-0{at}T01:00:00Z")
    files = {"1-fold-accents": issue("Issue 7", labels=["shared"], twin=made[6]), "2-sort-by-date": issue("Issue 150", labels=["shared"], twin=made[149])}
    started(sync, isolated, files, gs.coduck_config(more=GITHUB_FILTER + 'labels = { all = ["shared"] }\n'))
    first = report(sync, tmp_path, status=(0,))
    before = len(sync.github.requests())

    quiet = sync.run(tmp_path, "gh", "sync", "plan", "-j", NAME)
    between = len(sync.github.requests())
    sync.github.edit(made[0], title="Changed, and passes nothing")
    after = sync.run(tmp_path, "gh", "sync", "plan", "-j", NAME)

    assert first["created"]["local"] == [{"local": "3-issue-290", "github": made[289], "where": PRODUCT}]
    assert (quiet.status, after.status, json.loads(quiet.out)["steps"], json.loads(after.out)["steps"]) == (0, 0, [], [])
    look, later = sync.github.requests()[before:between], sync.github.requests()[between:]
    assert looked(look) == looked(later) == [("issues", None), ("update-times", None)]
    assert [(one.query["labels"], one.status) for one in (*look, *later) if one.op == "issues"] == [("shared", 304)] * 2
    asked = [one.body["variables"]["ids"] for one in (*look, *later) if one.op == "update-times" and isinstance(one.body, dict)]
    assert [sorted(ids) for ids in asked] == [sorted(sync.github.holds()["issues"][made[number - 1]]["node_id"] for number in (7, 150, 290))] * 2
    assert [one.op for one in sync.github.requests() if one.op == "issues" and "after" in one.query] == []


def test_a_sync_config_that_sends_nothing_but_a_time_asks_what_it_asked_before_and_no_update_times(sync, isolated, tmp_path):
    """Rules 850 and 852: where the filters give nothing that GitHub's list takes, a look is what it was: the whole
    list at first, then the list of what changed since, which holds a twin whatever happened to it. So it asks for
    no update times."""
    sync.github.repo(REPO)
    twin = sync.github.issue(REPO, "Fold accents", status="Todo")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", twin=twin)}, gs.coduck_config(more='[product.coduck.filters]\nstate = ["todo"]\n'))
    report(sync, tmp_path, status=(0,))
    before = len(sync.github.requests())
    sync.github.edit(twin, title="Fold all accents")

    report(sync, tmp_path, status=(0,))

    sent = sync.github.requests()[before:]
    assert lists_asked(sent)[0] | {"since": ""} == {"state": "all", "since": ""}
    assert [one.op for one in sync.github.requests() if one.op == "update-times"] == []
    assert text_of(store, "1-fold-accents") == issue("Fold all accents", twin=twin)


def test_the_lists_of_a_split_field_carry_no_tag_and_the_time_is_that_of_the_newest_change_of_any(sync, isolated, tmp_path):
    """Rule 851: where a look reads several lists, the time it keeps is the newest change that any of them held,
    less the seconds that reading them took, rounded up, and less one minute; each list of the next look carries
    it, and none carries a tag, which belongs to one list."""
    sync.github.repo(REPO)
    bug = sync.github.issue(REPO, "Search is slow", labels=["bug"])
    search = sync.github.issue(REPO, "Export to PDF", labels=["search"])
    started(sync, isolated, {}, gs.coduck_config(more=GITHUB_FILTER + 'labels = { any = ["bug", "search"] }\n'))
    for _ in range(3):
        report(sync, tmp_path, status=(0,))
    before, source = len(sync.github.requests()), f"{REPO} labels=bug&state=all labels=search&state=all"
    since, tag = syncdb.Db().read_of(NAME, source)

    report(sync, tmp_path, status=(0,))

    lists = [one for one in sync.github.requests()[before:] if one.op == "issues"]
    newest = int(ghapi.seconds(sync.github.state_of(search)["updated_at"]))
    assert sync.github.state_of(bug)["updated_at"] < sync.github.state_of(search)["updated_at"]
    assert [(one.query["labels"], one.query["since"], one.headers, one.status) for one in lists] == [("bug", since, {}, 200), ("search", since, {}, 200)]
    again, tag_again = syncdb.Db().read_of(NAME, source)
    assert (tag, tag_again) == (None, None) and since is not None and again is not None
    # Reading two lists takes a second at least as the look counts it, and a sync run of these tests two minutes at most.
    assert all(1 <= newest - 60 - int(ghapi.seconds(kept)) <= 120 for kept in (since, again))
    assert syncdb.Db().read_of(NAME, REPO) == (None, None)


def test_an_issue_that_enters_the_first_list_while_a_later_one_is_read_is_listed_by_the_next_look(sync, isolated, tmp_path, monkeypatch, capsys):
    """Rule 851: the lists of a look are read one after another. After the first list was read, a colleague makes
    an issue with its label, and five minutes later changes an issue of the second list, which is read after that.
    The new issue is in no list of the look, and the newest change that the look listed is later than it by more
    than a minute. The time the look keeps is earlier by what reading its lists took, so the next look lists the
    new issue, in this sync run where it looks again after it wrote and else in the next one, and brings it in."""
    sync.github.repo(REPO)
    sync.github.issue(REPO, "Search is slow", labels=["bug"])
    search = sync.github.issue(REPO, "Export to PDF", labels=["search"])
    started(sync, isolated, {}, gs.coduck_config(more=GITHUB_FILTER + 'labels = { any = ["bug", "search"] }\n'))
    report(sync, tmp_path, status=(0,))
    in_process(sync, monkeypatch)
    monkeypatch.setattr(syncrun, "WRITE_PAUSE", 0)
    changed, monotonic, passed, entered = syncgithub.GitHub.changed, time.monotonic, [0], []

    def slow(self, repo, since, etag, selection=syncgithub.WHOLE):
        if selection.labels == ("search",) and not entered:
            entered.append(sync.github.issue(REPO, "Dark mode", labels=["bug"]))
            later = ghapi.stamp(int(ghapi.seconds(sync.github.state_of(entered[0])["updated_at"])) + 300)
            sync.github.edit(search, body="As a vector drawing too.", updated_at=later)
            passed[0] = 300
        return changed(self, repo, since, etag, selection)

    monkeypatch.setattr(syncgithub.GitHub, "changed", slow)
    monkeypatch.setattr(time, "monotonic", lambda: monotonic() + passed[0])

    reports = []
    for _ in range(2):
        assert cli.main(["gh", "sync", "run", "-j", "-y", NAME]) == 0
        reports.append(json.loads(capsys.readouterr().out))

    assert [one["github"] for found in reports for one in found["created"]["local"]] == entered
    assert search in [one["github"] for one in reports[0]["pulled"]]


def test_a_sync_config_that_takes_the_place_of_another_goes_on_from_its_time_only_where_it_asks_the_same(sync, isolated, tmp_path):
    """Rule 851: the time up to which a sync config read the issues of a repository holds for what its lists were
    asked with. A sync config that takes the place of another and passes more starts from no time, so that an
    issue which the first never listed, and which did not change since, arrives; one that asks the same goes on
    from the time of the one before it."""
    sync.github.repo(REPO)
    bug = sync.github.issue(REPO, "Search is slow", labels=["bug"])
    search = sync.github.issue(REPO, "Export to PDF", labels=["search"])
    wider = GITHUB_FILTER + 'labels = { any = ["bug", "search"] }\n'
    store = started(sync, isolated, {}, gs.coduck_config(more=GITHUB_FILTER + 'labels = { all = ["bug"] }\n'))
    report(sync, tmp_path, status=(0,))
    before = len(sync.github.requests())

    sync.registered("wider", gs.coduck_config(more=wider), "-r", NAME)
    found = report(sync, tmp_path, name="wider", status=(0,))
    between = len(sync.github.requests())
    sync.registered("same", gs.coduck_config(more=wider), "-r", "wider")

    first, again = lists_asked(sync.github.requests()[before:between]), lists_asked(sync.github.requests()[between:])
    assert first[:2] == [{"state": "all", "labels": "bug"}, {"state": "all", "labels": "search"}]
    assert found["created"]["local"] == [{"local": "2-export-to-pdf", "github": search, "where": PRODUCT}] and f"twin: {bug}\n" in text_of(store, "1-search-is-slow")
    assert [sorted(one) for one in again] == [["labels", "since", "state"]] * 2
    source = f"{REPO} labels=bug&state=all labels=search&state=all"
    assert syncdb.Db().read_of("same", source) == syncdb.Db().read_of("wider", source) != (None, None)


def test_since_of_a_sync_config_goes_with_the_lists_and_a_twin_from_before_it_is_read_by_its_number(sync, isolated, tmp_path, monkeypatch):
    """Rule 850: the time that a look sends is the later of the time up to which the sync config read the lists
    and the start of the day that since names, in UTC. An issue that was last changed before that day is in no
    list; it got no local issue before either, so the steps are those of the whole list, and a twin from before
    that day that a local issue of the sync set names is read by its number and merged."""
    sync.github.repo(REPO)
    old, twin, new = sync.github.issue(REPO, "Told long ago"), sync.github.issue(REPO, "Fold accents", status="Todo"), sync.github.issue(REPO, "Search is slow")
    for address in (old, twin):
        sync.github.edit(address, updated_at="2026-03-02T01:00:00Z")
    started(sync, isolated, {"1-fold-accents": issue("Fold accents", twin=twin)}, gs.coduck_config(more='[sync]\nsince = "2026-06-01"\n'))
    in_process(sync, monkeypatch)
    before = len(sync.github.requests())

    plan, _ = syncrun.plan_of(NAME)
    sent = sync.github.requests()[before:]
    monkeypatch.setattr(syncrun, "sent_since", lambda config, since: since)
    whole, _ = syncrun.plan_of(NAME)
    ran = report(sync, tmp_path, status=(0,))
    later = len(sync.github.requests())
    report(sync, tmp_path, status=(0,))

    assert (lists_asked(sent), looked(sent)) == ([{"state": "all", "since": "2026-06-01T00:00:00Z"}], [("issues", None), ("issue", twin)])
    assert (plan.sets.gh, whole.sets.gh, plan.sets.paired) == ({twin, new}, {old, twin, new}, {"1-fold-accents": twin})
    assert plan.steps == whole.steps and [(step.step, step.github) for step in plan.steps] == [("found", twin), ("create-local", new)]
    assert ran["created"]["local"] == [{"local": "2-search-is-slow", "github": new, "where": PRODUCT}]
    assert ghapi.seconds(lists_asked(sync.github.requests()[later:])[0]["since"]) == ghapi.seconds(sync.github.state_of(new)["updated_at"]) - 60
