"""Rules 805 to 809: coduck gh sync setup, the guided way to a sync config.

setup asks one question at a time at a terminal, from the side the user starts from, and shows before each what both
sides hold. It is refused without a terminal, in words that name coduck gh sync new. Nothing is written before the
last yes: the checks of new run before that question, a local project that the user asked for is made after it, and
a public repository gets a question of its own. Both ways in give the same sync config. A question that earlier
answers settled is not asked, and the defaults are those of the design. Every sync config that the schema of format
1 takes can be built.

Each test runs the command at a pseudo terminal, in the child Python of ghfixtures.syncing or in one that syncs
every sync attribute, reads each question before it answers, and gives up, killing the child, where a question does
not come in time. GitHub is the stand-in of tests/ghapi.py behind the stand-in for gh of tests/ghfixtures.py, and no
test reaches GitHub."""

from __future__ import annotations

import json
import os
import pty
import re
import select
import signal
import subprocess
import sys
import termios
import time
import tomllib
from collections.abc import Iterator
from pathlib import Path

import pytest

import ghfixtures as gh
import ghsyncfixtures as gs
import repositoryfixtures as rp
import statefixtures as sf
import syncconfigcases as cases
from coduck import syncconfig, syncdb
from conftest import CLIUSER, WEBUSER, Result, environment, git_config

PRODUCT, REPO, LOGIN = gs.PRODUCT, gs.REPO, gh.LOGIN
DOCS = "acme/docs"
BOARD = "orgs/acme/projects/7"
REWRITE, SITE = "12-parser-rewrite", "14-docs-site"
PROMPT = "> "
# Seconds a question may take to come, and the command to end.
LIMIT = 90
# The child Python of a test of setup as a version that syncs every sync attribute: the command as cli.main runs it.
EVERY = "import sys\nfrom coduck import cli, syncconfig, syncrun\nsyncconfig.BUILT = frozenset(syncconfig.ATTRIBUTES)\nsyncrun.WRITE_PAUSE = 0\nsyncrun.DOUBT_SECONDS = 0\nsys.exit(cli.main(sys.argv[1:]))\n"
# What the stand-in takes the queries of GraphQL for, which read alone.
QUERIES = ("statuses", "project", "items", "items-of")
NO_TERMINAL = (
    "coduck: coduck gh sync setup asks its questions at a terminal, and its standard input is none; "
    "write the sync config as a TOML file and register it with coduck gh sync new NAME FILE, as coduck docs sync says\n"
)
STOPPED = "coduck: coduck gh sync setup was stopped before its last question was answered with yes, so nothing was registered and nothing was written\n"
NOTHING = "Nothing was registered, and nothing was written.\n"
ROOTED_IN_A_PROJECT = "a sync config rooted in a project is refused at registration in this version"
REWRITE_CONFIG = f'format = 1\n\n[project.coduck]\nproject = "{REWRITE}"\n\n[project.github]\nproject = "{BOARD}"\ncreate_in = "{REPO}"\n'


class Setup:
    """coduck gh sync setup at a pseudo terminal: its standard input is the terminal, which does not echo, and what
    it prints comes through pipes, so that a test reads the questions alone."""

    def __init__(self, sync: gs.Sync, cwd: Path, every: bool = False, env: dict[str, str | None] | None = None) -> None:
        self.master, slave = pty.openpty()
        quiet = termios.tcgetattr(slave)
        quiet[3] &= ~termios.ECHO
        termios.tcsetattr(slave, termios.TCSANOW, quiet)
        command = [sys.executable, "-c", EVERY, "gh", "sync", "setup"] if every else gh.syncing("gh", "sync", "setup")
        self.proc = subprocess.Popen(command, cwd=cwd, env=environment({**sync.stand_in.env(), **(env or {})}), stdin=slave, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        os.close(slave)
        assert self.proc.stdout is not None
        self.reads = self.proc.stdout.fileno()
        self.out = ""
        self.read = 0
        self.open = True

    def fail(self, why: str) -> AssertionError:
        self.proc.kill()
        return AssertionError(f"{why}; setup printed:\n{self.out}\nand on standard error:\n{self.closed().err}")

    def asked(self) -> str | None:
        """What setup printed since the last answer, up to its next prompt, which is left out; None where it printed
        to its end instead."""
        deadline = time.monotonic() + LIMIT
        while self.open and not self.out.endswith(PROMPT):
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([self.reads], [], [], left)[0]:
                raise self.fail(f"no question came within {LIMIT} seconds")
            data = os.read(self.reads, 65536)
            self.open = bool(data)
            self.out += data.decode()
        if not self.out.endswith(PROMPT):
            return None
        block, self.read = self.out[self.read : -len(PROMPT)], len(self.out)
        self.out += "\n"
        self.read += 1
        return block

    def type(self, text: str) -> None:
        os.write(self.master, f"{text}\n".encode())

    def answers(self, *script: tuple[str, str]) -> list[str]:
        """Answers each question of the script, which names how its line starts; gives what setup printed before
        each answer."""
        blocks = []
        for starts, answer in script:
            block = self.asked()
            if block is None or not question(block).startswith(starts):
                raise self.fail(f"the question {starts!r} did not come")
            blocks.append(block)
            self.type(answer)
        return blocks

    def refused_all(self) -> Result:
        """Answers no to the questions of yes and no that still come, and gives how setup ended."""
        for _ in range(3):
            if self.asked() is None:
                return self.closed()
            self.type("no")
        raise self.fail("setup went on asking after three answers of no")

    def stopped(self) -> Result:
        """Ends the input at the next question, and gives how setup ended."""
        self.asked()
        os.write(self.master, b"\x04")
        return self.closed()

    def closed(self) -> Result:
        """How setup ended, with everything it printed; a setup that does not end is killed."""
        try:
            out, err = self.proc.communicate(timeout=LIMIT)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            out, err = self.proc.communicate()
            raise AssertionError(f"setup did not end within {LIMIT} seconds; it printed:\n{self.out}{out.decode()}") from None
        finally:
            if self.master >= 0:
                os.close(self.master)
                self.master = -1
        self.out += out.decode()
        return Result(self.proc.returncode, self.out, err.decode())


@pytest.fixture
def sync(tmp_path: Path) -> gs.Sync:
    return gs.started(tmp_path)


@pytest.fixture
def every(monkeypatch) -> None:
    """The test's own process as a version that syncs every sync attribute, for a sync config that the test registers
    by hand and that names one."""
    monkeypatch.setattr(syncconfig, "BUILT", frozenset(syncconfig.ATTRIBUTES))


@pytest.fixture
def started(sync: gs.Sync, tmp_path: Path) -> Iterator:
    """Starts setup in the folder of the test, or in the one given; after the test every child has ended."""
    made: list[Setup] = []

    def start(cwd: Path | None = None, every: bool = False, env: dict[str, str | None] | None = None) -> Setup:
        made.append(Setup(sync, tmp_path if cwd is None else cwd, every, env))
        return made[-1]

    yield start
    for one in made:
        if one.proc.poll() is None:
            one.proc.kill()
            one.proc.wait()
        if one.master >= 0:
            os.close(one.master)


def question(block: str) -> str:
    """The line of the question a block ends with: its last line that is not indented."""
    return next((line for line in reversed(block.splitlines()) if line and not line.startswith(" ")), "")


def numbered(block: str, words: str) -> str:
    """The number of the option of a block whose line holds the words."""
    found = re.search(rf"^ +(\d+)\. .*{re.escape(words)}", block, re.MULTILINE)
    assert found is not None, f"no option holds {words!r} in:\n{block}"
    return found[1]


def options(block: str) -> list[str]:
    """The options of the question a block ends with, each without its number, with one blank for each run."""
    return [" ".join(line.split()[1:]) for line in block.splitlines() if re.match(r" +\d+\. ", line)]


def config_in(out: str) -> str:
    """The sync config that setup printed after its last question about it, as the text of its file: the indented
    lines after the question of the file, without their indent."""
    after = out.rpartition("In which file is it kept?")[2].split("\n")[2:]
    lines = []
    for line in after:
        if line and not line.startswith("  "):
            break
        lines.append(line[2:])
    return "\n".join(lines).strip("\n") + "\n"


def registered() -> dict[str, dict]:
    """Every sync config the database of the test holds, by its name."""
    return {row["name"]: row for row in syncdb.Db().configs()}


def writes(github: gh.GitHub) -> list[str]:
    """The requests that came to the stand-in and are no reads: any but a GET and a query of GraphQL."""
    return [f"{request.method} {request.path} ({request.op})" for request in github.requests() if request.method != "GET" and request.op not in QUERIES]


def everything(isolated, sync: gs.Sync, tmp_path: Path) -> tuple:
    """What a setup that wrote nothing leaves as it was: the state folder but for what the GitHub sync keeps, what
    the stand-in for GitHub holds, the sync configs of the database, and the files of the folder setup ran in."""
    return (rp.kept(rp.state_folder(isolated), leave_out=(syncdb.FOLDER,)), sync.github.holds(), registered(), sorted(path.name for path in tmp_path.glob("*.toml")))


def boards(isolated, sync: gs.Sync) -> Path:
    """A state repository with two open projects, and on GitHub a GitHub Project with three issues of one repository
    and one of another, a pull request and a draft; answers the state repository."""
    files = gs.state_files() | {
        f"projects/{REWRITE}.md": sf.project("Parser rewrite", product=PRODUCT, issues=["1-fold-accents", "2-sort-by-date", "3-crash-on-paste"]),
        f"projects/{SITE}.md": sf.project("Docs site", product=PRODUCT, issues=["4-dark-mode"]),
    }
    sf.seed(isolated, files)
    sync.github.repo(REPO)
    sync.github.repo(DOCS)
    sync.github.project(BOARD, "Parser rewrite")
    for repo, title in ((REPO, "Search is slow"), (REPO, "Export to PDF"), (REPO, "Tabs in code"), (DOCS, "Say how to install")):
        sync.github.item(BOARD, sync.github.issue(repo, title))
    sync.github.item(BOARD, sync.github.pull_request(REPO))
    sync.github.draft(BOARD)
    return sf.state_path(isolated)


FROM_THIS_MACHINE = (
    ("Where do you start?", "2"),
    ("Where are the local issues?", "1"),
    ("Which product?", "1"),
    (f"Which repository on GitHub? gh runs as {LOGIN}.", REPO),
    (f"Which issues of {PRODUCT}?", "1"),
    ("What is synced?", "1"),
    ("More settings? [no]", ""),
    ("Name of the sync config? [work]", ""),
    ("In which file is it kept? [work.toml]", ""),
)
FROM_GITHUB = (
    ("Where do you start?", "1"),
    (f"Which repository or GitHub Project? gh runs as {LOGIN}.", BOARD),
    ("Where do its issues go on this machine?", "1"),
    ("Which project?", "1"),
    ("In which repository is a twin made for an issue that starts here?", "1"),
    ("Which issues?", "1"),
    ("What is synced?", "1"),
    ("More settings? [no]", ""),
    ("Name of the sync config? [parser-rewrite]", ""),
    ("In which file is it kept? [parser-rewrite.toml]", ""),
)
LAST = ("Register it? [yes]", "")


# Rule 805: setup is for a person at a terminal.


def test_setup_is_refused_without_a_terminal_in_words_that_name_new(sync, isolated, tmp_path):
    """With a standard input that is no terminal, nothing at all or a pipe that holds answers, setup is refused in
    words that name coduck gh sync new. It asks GitHub nothing, and nothing is registered."""
    gs.seeded(isolated)
    sync.github.repo(REPO)

    nothing = sync.run(tmp_path, "gh", "sync", "setup")
    piped = sync.run(tmp_path, "gh", "sync", "setup", input="2\n1\n1\n")

    assert [sf.outcome(ran) for ran in (nothing, piped)] == [(1, "", NO_TERMINAL)] * 2
    assert (sync.github.requests(), registered()) == ([], {})


def test_setup_is_refused_without_gh_before_anything_else(sync, isolated, tmp_path):
    """On a PATH of git alone setup is refused in the words that name gh, before the screen names, which are equal
    here, and before its input is looked at."""
    alone = {"PATH": str(gh.only_git(tmp_path / "git-alone")), **git_config({CLIUSER: "Eva", WEBUSER: "eva"})}

    ran = sync.run(tmp_path, "gh", "sync", "setup", env=alone)

    assert sf.outcome(ran) == (1, "", "coduck: coduck gh sync setup runs gh, GitHub's command line program, which is not on the PATH; install it from https://cli.github.com and log in with gh auth login\n")


def test_setup_takes_no_argument_and_its_help_names_new(sync, tmp_path):
    """setup takes no argument and no option but -h, whose text says that it asks at a terminal and that a script
    uses new."""
    given = sync.run(tmp_path, "gh", "sync", "setup", "work")
    helped = sync.run(tmp_path, "gh", "sync", "setup", "-h")

    assert (given.status, given.out) == (2, "")
    assert (helped.status, helped.err) == (0, "")
    assert all(words in " ".join(helped.out.split()) for words in ("usage: coduck gh sync setup [-h]", "terminal", "coduck gh sync new"))


# Rule 806: nothing is written before the last yes.


def test_the_guided_way_from_this_machine_registers_a_product_sync(sync, started, isolated, tmp_path):
    """The second transcript of the design, answered with its defaults: a user who starts from this machine names a
    product and then its repository, and setup shows what each holds. Before its last question it prints the sync
    config and what a first sync run would create on each side, with the links of plan to look at those issues.
    After the yes the file holds the smallest sync config, which is registered under its name, and the plan is not
    printed again; nothing of the state repository changed, and no request wrote to GitHub."""
    store = gs.seeded(isolated, products={PRODUCT: sf.product("Work"), "2-notes": sf.product("Notes")})
    sync.github.repo(REPO)
    sync.github.issue(REPO, "Search is slow")
    before = (rp.kept(rp.state_folder(isolated), leave_out=(syncdb.FOLDER,)), sync.github.holds())
    setup = started()

    said = setup.answers(*FROM_THIS_MACHINE, LAST)
    ran = setup.closed()

    assert (ran.status, ran.err) == (0, "")
    assert options(said[0]) == ["From GitHub: a repository or a GitHub Project whose issues I want here", "From this machine: issues that I want on GitHub"]
    assert options(said[1]) == ["A product in CoDuck (2 products, 4 issues) default", "A project in CoDuck (no open projects)", "A folder of Markdown files"]
    assert options(said[2]) == [f"{PRODUCT} 4 issues", "2-notes no issues"]
    assert "  States in use: inbox (1), proposed (1), todo (1), in progress (1).\n  Labels in use: search (1).\n" in said[3]
    assert f"  private. {LOGIN} may write issues and create labels there.\n  The repository has the issue statuses Draft, Backlog, Todo, In progress, In review, Done, Not planned and Duplicate.\n" in said[4]
    assert options(said[4]) == ["all of them default", "a part of them"]
    assert "  2 issues in inbox or proposed stay local, by the default filter.\n" in said[5]
    assert options(said[5]) == ["everything this version syncs default", "a choice"]
    assert config_in(ran.out) == gs.coduck_config()
    assert said[9].endswith(
        "\nA sync run would create 2 issues on GitHub and 1 issue locally.\nTo look at them first:\n"
        f"  on this machine  http://localhost:8090/issues?product={PRODUCT}&state=all\n"
        "                   (also shows 1 issue that a sync run would not create)\n"
        f"  on GitHub        https://github.com/{REPO}/issues?q=is%3Aissue\nRegister it? [yes]\n"
    )
    assert (tmp_path / "work.toml").read_text() == gs.coduck_config()
    assert ran.out.endswith(f"wrote {tmp_path / 'work.toml'}\nregistered sync config work: product {PRODUCT} in default with {REPO}\n")
    row = registered()["work"]
    assert (row["kind"], row["store"], row["repository"], row["digest"]) == ("product", "coduck", "default", syncconfig.digest(gs.coduck_config().encode()))
    assert (rp.kept(rp.state_folder(isolated), leave_out=(syncdb.FOLDER,)), sync.github.holds()) == before
    assert sf.main(store) is not None and writes(sync.github) == []


def test_setup_says_that_the_built_in_table_fits_the_issue_statuses(sync, started, isolated):
    """Where every issue status of the repository has its counterpart in the built-in table of states, setup asks
    nothing about values and says so in one line."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    setup = started()

    said = setup.answers(*FROM_THIS_MACHINE)
    setup.refused_all()

    assert said[6].startswith("States: the built-in table fits the issue statuses of this repository.\n")


def test_the_guided_way_from_github_builds_a_project_sync(sync, started, isolated, tmp_path):
    """The first transcript of the design, answered with its defaults, up to the sync config it builds: a user who
    starts from GitHub names a GitHub Project, and setup shows its issues by repository and what it leaves out, the
    open projects of CoDuck with their boards, and the repositories a new twin can be made in, the one that holds
    most issues of the GitHub Project first."""
    boards(isolated, sync)
    before = everything(isolated, sync, tmp_path)
    setup = started()

    said = setup.answers(*FROM_GITHUB)
    ran = setup.refused_all()

    assert '  GitHub Project "Parser rewrite": 4 issues, in acme/work (3) and acme/docs (1).\n  1 pull request and 1 draft are left out.\n' in said[2]
    assert options(said[2]) == ["A project in CoDuck default", "A folder of Markdown files"]
    assert options(said[3]) == [f"{REWRITE} 3 issues on its board", f"{SITE} 1 issue on its board", "a new project"]
    assert options(said[4]) == [f"{REPO} holds 3 issues of the GitHub Project default", f"{DOCS} holds 1 issue of the GitHub Project", "another repository"]
    assert options(said[5]) == ["all of them default", "a part of them"]
    assert "  1 issue on the board in inbox or proposed stays local, by the default filter.\n" in said[6]
    assert config_in(ran.out) == REWRITE_CONFIG
    assert everything(isolated, sync, tmp_path) == before and writes(sync.github) == []


@pytest.mark.xfail(strict=True, reason=ROOTED_IN_A_PROJECT)
def test_the_guided_way_from_github_registers_a_project_sync(sync, started, isolated, tmp_path):
    """The first transcript of the design to its end: after the yes the project sync is registered from the file
    setup wrote."""
    boards(isolated, sync)
    setup = started()

    setup.answers(*FROM_GITHUB, LAST)
    ran = setup.closed()

    assert (ran.status, ran.err) == (0, "")
    assert (tmp_path / "parser-rewrite.toml").read_text() == REWRITE_CONFIG
    assert sorted(registered()) == ["parser-rewrite"]


@pytest.mark.parametrize("how", ["no", "the end of the input", "an interrupt"])
def test_setup_writes_nothing_where_it_is_stopped_at_its_last_question(sync, started, isolated, tmp_path, how):
    """A no at the last question ends setup with 0, and an end of the input or an interrupt there with 1. Either
    way the stand-in for GitHub got no write, the state repository is as it was, the database holds no sync config,
    and no file was written."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    before = everything(isolated, sync, tmp_path)
    setup = started()
    setup.answers(*FROM_THIS_MACHINE)
    assert question(setup.asked() or "") == LAST[0]

    if how == "no":
        setup.type("no")
    elif how == "the end of the input":
        os.write(setup.master, b"\x04")
    else:
        setup.proc.send_signal(signal.SIGINT)
    ran = setup.closed()

    assert (ran.status, ran.err) == ((0, "") if how == "no" else (1, STOPPED))
    assert ran.out.endswith(NOTHING) == (how == "no")
    assert everything(isolated, sync, tmp_path) == before and writes(sync.github) == []


@pytest.mark.parametrize("how", ["the end of the input", "an interrupt"])
def test_setup_ends_with_1_where_it_is_stopped_at_its_first_question(sync, started, isolated, tmp_path, how):
    """An end of the input and an interrupt end setup with 1 at any question, the first among them, before it
    asked GitHub anything."""
    gs.seeded(isolated)
    before = everything(isolated, sync, tmp_path)
    setup = started()
    assert question(setup.asked() or "") == "Where do you start?"

    if how == "the end of the input":
        os.write(setup.master, b"\x04")
    else:
        setup.proc.send_signal(signal.SIGINT)
    ran = setup.closed()

    assert (ran.status, ran.err) == (1, STOPPED)
    assert everything(isolated, sync, tmp_path) == before and sync.github.requests() == []


NEW_PROJECT = (
    ("Where do you start?", "1"),
    (f"Which repository or GitHub Project? gh runs as {LOGIN}.", BOARD),
    ("Where do its issues go on this machine?", "1"),
    ("Which project?", "3"),
    ("Title of the new project? [Parser rewrite]", ""),
    ("Which product is the new project about?", "1"),
    ("In which repository is a twin made for an issue that starts here?", "1"),
    ("Which issues?", ""),
    ("What is synced?", ""),
    ("More settings? [no]", ""),
    ("Name of the sync config? [parser-rewrite]", "rewrite"),
    ("In which file is it kept? [rewrite.toml]", ""),
)
# The name that the next project of the state repository of boards gets, whose projects have the ids 12 and 14.
MADE = "15-parser-rewrite"


def test_setup_makes_no_project_before_the_last_yes(sync, started, isolated, tmp_path):
    """A user who asks for a new local project gives its title, which is the title of the GitHub Project by
    default, and its product. The sync config that setup builds names the project by the name it will get, and a
    setup that ends without the last yes made no project: the state repository is as it was."""
    store = boards(isolated, sync)
    before = everything(isolated, sync, tmp_path)
    setup = started()

    said = setup.answers(*NEW_PROJECT)
    ran = setup.refused_all()

    assert options(said[5]) == [f"{PRODUCT} 4 issues"]
    assert config_in(ran.out) == REWRITE_CONFIG.replace(REWRITE, MADE)
    assert everything(isolated, sync, tmp_path) == before and writes(sync.github) == []
    assert sorted(name for name in sf.files_at(store) if name.startswith("projects/")) == [f"projects/{REWRITE}.md", f"projects/{SITE}.md"]


@pytest.mark.xfail(strict=True, reason=ROOTED_IN_A_PROJECT)
def test_setup_makes_the_project_the_user_asked_for_after_the_last_yes(sync, started, isolated, tmp_path):
    """The checks of new pass for a sync config whose local project setup is about to make. No look can read the
    board of a project that is not there, so in the place of the plan setup says that the board starts empty. At
    the last question the project is not there yet; after the yes it is made, open, about the product the user
    named, under the name of the command user, and the sync config that names it is registered."""
    store = boards(isolated, sync)
    setup = started()
    setup.answers(*NEW_PROJECT)
    last = setup.asked() or ""
    at_the_question = sf.files_at(store)

    setup.type("yes")
    ran = setup.closed()

    assert (ran.status, ran.err) == (0, "")
    assert question(last) == LAST[0]
    assert f"The project {MADE} is made after your yes, with an empty board: a first sync run would create no issue on GitHub, and a local issue for each issue of the GitHub Project that the filters pass.\n" in last
    assert f"projects/{MADE}.md" not in at_the_question
    assert sf.file_at(store, f"projects/{MADE}.md") == sf.project("Parser rewrite", product=PRODUCT)
    assert sf.subjects(store)[0] == f"create project {MADE}"
    assert f"created project {MADE}, open\n" in ran.out
    assert sorted(registered()) == ["rewrite"] and (tmp_path / "rewrite.toml").read_text() == REWRITE_CONFIG.replace(REWRITE, MADE)


def test_setup_refuses_before_its_last_question_what_new_would_refuse(sync, started, every, isolated, tmp_path):
    """The checks of new run before the last question. A sync config that maps a label differently than a sync
    config of the same state repository does is refused there, in the words of new, after setup printed it: the
    last question is not asked, no file is written, nothing is registered, and the project that the user asked for
    is not made."""
    store = boards(isolated, sync)
    gs.kept("other", gs.coduck_config(more='[[sync.value_mappings.labels]]\nlocal = "bug"\ngithub = "defect"\n'), "default")
    before = everything(isolated, sync, tmp_path)
    setup = started(every=True)
    script = [("More settings? [no]", "yes") if starts.startswith("More settings?") else (starts, answer) for starts, answer in NEW_PROJECT]
    more = [
        ("Leave out issues without a twin", ""),
        ("When both sides changed a text", ""),
        ("How many seconds", ""),
        ("Which login on GitHub", ""),
        ("A row of an attribute value mapping", "labels"),
        ("Which local value", "bug"),
        ("Which value on GitHub", "flaw"),
        ("A row of an attribute value mapping", ""),
    ]

    setup.answers(*script[:-2], *more, *script[-2:])
    left = setup.asked()
    ran = setup.closed()

    assert left is None, "setup asked no question after it printed the sync config"
    assert (ran.status, ran.err.startswith("coduck: ")) == (1, True)
    assert '[[sync.value_mappings.labels]]\nlocal = "bug"\ngithub = "flaw"\n' in config_in(ran.out)
    assert everything(isolated, sync, tmp_path) == before and writes(sync.github) == []
    assert f"projects/{MADE}.md" not in sf.files_at(store)


def test_a_sync_config_that_new_refuses_is_refused_in_the_words_of_new(sync, started, every, isolated, tmp_path):
    """A product sync whose label row clashes with a sync config of the same state repository is refused before the
    last question in the words new refuses it with."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    gs.kept("other", gs.coduck_config(more='[[sync.value_mappings.labels]]\nlocal = "bug"\ngithub = "defect"\n'), "default")
    setup = started(every=True)
    more = [
        ("More settings? [no]", "yes"),
        ("Leave out issues without a twin", ""),
        ("When both sides changed a text", ""),
        ("How many seconds", ""),
        ("Which login on GitHub", ""),
        ("Which product does a new local issue get?", ""),
        ("In which repository is a new twin made?", ""),
        ("A row of an attribute value mapping", "labels"),
        ("Which local value", "bug"),
        ("Which value on GitHub", "flaw"),
        ("A row of an attribute value mapping", ""),
    ]

    setup.answers(*FROM_THIS_MACHINE[:6], *more, *FROM_THIS_MACHINE[7:])
    left = setup.asked()
    ran = setup.closed()

    assert left is None and ran.status == 1
    assert ran.err == (
        'coduck: the sync config other is of the same local issue store and maps a value differently: labels: the local value "bug" maps to "flaw" on GitHub, and to "defect" in the other sync config; '
        "two sync configs of one local issue store map every value alike\n"
    )
    assert sorted(registered()) == ["other"] and not (tmp_path / "work.toml").exists()


def test_a_public_repository_gets_a_question_of_its_own(sync, started, isolated, tmp_path):
    """Where the repository in which twins are made is public, setup asks about that before its last question, with
    no as the default. A no there registers nothing and writes nothing, and the last question is not asked; a yes
    there and at the last question registers the sync config."""
    gs.seeded(isolated)
    sync.github.repo(REPO, private=False)
    before = everything(isolated, sync, tmp_path)
    public = (f"The repository {REPO} is public: anyone can read everything that is synced there. Go on? [no]", "")

    declined = started()
    said = declined.answers(*FROM_THIS_MACHINE, public)
    stopped = declined.closed()
    after_the_no = everything(isolated, sync, tmp_path)
    agreed = started()
    agreed.answers(*FROM_THIS_MACHINE, (public[0], "yes"), LAST)
    ran = agreed.closed()

    assert f"  public: anyone can read its issues. {LOGIN} may write issues and create labels there.\n" in said[4]
    assert (stopped.status, stopped.err, stopped.out.endswith(NOTHING), "Register it?" in stopped.out) == (0, "", True, False)
    assert after_the_no == before
    assert (ran.status, ran.err, sorted(registered())) == (0, "", ["work"])
    assert writes(sync.github) == []


# Rule 807: both ways in give the same sync config.


def issue_file(title: str, state: str = "todo", labels: tuple[str, ...] = ()) -> str:
    """An issue file with its state and its labels in its header."""
    return sf.thing([("state", state), ("labels", list(labels))], title, None)


def folder_of_files(tmp_path: Path) -> Path:
    """A folder with two issue files and a file that is none."""
    folder = tmp_path / "issues"
    folder.mkdir()
    (folder / "1-fold-accents.md").write_text(issue_file("Fold accents", labels=("search",)))
    (folder / "2-sort-by-date.md").write_text(issue_file("Sort by date", "in progress"))
    (folder / "README.md").write_text("# Read me\n")
    return folder


def pairing(name: str, isolated, sync: gs.Sync, tmp_path: Path) -> str:
    """Makes both sides of one pairing of the design; answers the sync config that pairs them."""
    boards(isolated, sync)
    if name in ("a repository with a product", "a GitHub Project with a project"):
        return gs.coduck_config() if name == "a repository with a product" else REWRITE_CONFIG
    folder = folder_of_files(tmp_path)
    if name == "a repository with files":
        return gs.files_config(folder)
    return f'format = 1\n\n[project.files]\nglob = "{folder}/*.md"\ncreate_in = "{folder}/{{number}}-{{slug}}.md"\narchive = "{folder}/archive"\n\n[project.github]\nproject = "{BOARD}"\ncreate_in = "{REPO}"\n'


@pytest.mark.parametrize("name", ["a repository with a product", "a repository with files", "a GitHub Project with a project", "a GitHub Project with files"])
def test_both_ways_in_give_the_same_sync_config(sync, started, isolated, tmp_path, name):
    """For each pairing of the design, a user who starts from GitHub and one who starts from this machine give the
    same answers in another order, and setup builds the same sync config for both, byte for byte: the one a user
    would write by hand."""
    text = pairing(name, isolated, sync, tmp_path)
    data = tomllib.loads(text)

    built = {way: built_by(started(), Robot(data, way)) for way in ("github", "local")}

    assert built == {"github": text, "local": text}


def test_both_ways_in_register_the_same_file(sync, started, isolated, tmp_path):
    """A product sync that a user who starts from GitHub registers is kept in a file with the bytes that setup
    printed, the bytes a user who starts from this machine is shown."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    from_github = started()
    robot = Robot(tomllib.loads(gs.coduck_config()), "github", "work")

    printed = built_by(from_github, robot, register=True)
    shown = built_by(started(), Robot(tomllib.loads(gs.coduck_config()), "local", "other"))

    assert printed == shown == (tmp_path / "work.toml").read_text() == gs.coduck_config()
    assert sorted(registered()) == ["work"]


# Rule 808: a question that is settled is not asked, and the defaults are those of the design.


def test_the_defaults_of_setup_are_those_of_the_design(sync, started, isolated, tmp_path):
    """A user who answers each question that has a default with the return key alone gets what the design shows as
    the default: issues in CoDuck, the repository that holds most issues of the GitHub Project for a new twin, all
    issues, everything this version syncs, no more settings, a name made of the words of the local side, a file of
    that name in the folder setup runs in, and a yes at the last question. The questions that name a thing have no
    default, and an empty answer asks them again."""
    boards(isolated, sync)
    setup = started()

    said = setup.answers(
        ("Where do you start?", ""),
        ("Where do you start?", "1"),
        ("Which repository or GitHub Project?", ""),
        ("Which repository or GitHub Project?", BOARD),
        ("Where do its issues go on this machine?", ""),
        ("Which project?", ""),
        ("Which project?", REWRITE),
        ("In which repository is a twin made for an issue that starts here?", ""),
        ("Which issues?", ""),
        ("What is synced?", ""),
        ("More settings? [no]", ""),
        ("Name of the sync config? [parser-rewrite]", ""),
        ("In which file is it kept? [parser-rewrite.toml]", ""),
    )
    ran = setup.refused_all()

    assert [block.startswith("  Type a number from 1 to ") for block in (said[1], said[6])] == [True, True]
    assert said[3].startswith("  Type a repository as OWNER/NAME, or a GitHub Project as orgs/NAME/projects/NUMBER or users/NAME/projects/NUMBER.\n")
    assert config_in(ran.out) == REWRITE_CONFIG


def test_the_defaults_from_this_machine_register_a_product_sync(sync, started, isolated, tmp_path):
    """From this machine the default is a product in CoDuck, and the return key at the last question is a yes."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    setup = started()

    setup.answers(
        ("Where do you start?", "2"),
        ("Where are the local issues?", ""),
        ("Which product?", "work"),
        ("Which repository on GitHub?", REPO),
        (f"Which issues of {PRODUCT}?", ""),
        ("What is synced?", ""),
        ("More settings? [no]", ""),
        ("Name of the sync config? [work]", ""),
        ("In which file is it kept? [work.toml]", ""),
        LAST,
    )
    ran = setup.closed()

    assert (ran.status, ran.err, sorted(registered())) == (0, "", ["work"])
    assert (tmp_path / "work.toml").read_text() == gs.coduck_config()


def asked_of(setup: Setup, robot: Robot) -> list[str]:
    """The questions setup asks a user who answers as the robot does, up to the sync config it prints."""
    found = []
    while (block := setup.asked()) is not None:
        found.append(question(block))
        setup.type(robot.answer(block))
        if found[-1].startswith("In which file is it kept?"):
            break
    setup.refused_all()
    return found


def test_a_project_sync_for_coduck_is_asked_for_no_product_and_no_file(sync, started, isolated):
    """A project sync for an existing project in CoDuck, with more settings: a new local issue gets the product of
    the project, so no product is asked for; the repository of a new twin was asked for already; and no question
    about files comes."""
    boards(isolated, sync)
    data = tomllib.loads(REWRITE_CONFIG + 'username = "ada"\n')

    found = asked_of(started(), Robot(data, "local"))

    assert "Which login on GitHub does your name in CoDuck stand for? [drake, the login of gh]" in found
    assert [one for one in found if one.startswith(("Which product", "In which repository is a new twin made", "Where is the file", "Into which folder", "Which files", "Title of"))] == []
    assert len([one for one in found if one.startswith("In which repository is a twin made")]) == 1


def test_files_are_not_asked_for_a_login_and_a_product_sync_for_no_archive(sync, started, isolated, tmp_path):
    """A product sync for files, with more settings: a file has no user of CoDuck, so the login that the user's name
    stands for is not asked for; a product sync has no archive; and no question about a product or a project of
    CoDuck comes."""
    boards(isolated, sync)
    folder = folder_of_files(tmp_path)
    data = tomllib.loads(gs.files_config(folder, more='[sync]\ntext_merge = "confirm"\n'))

    found = asked_of(started(), Robot(data, "github"))

    assert "When both sides changed a text and the two merge by lines: auto writes the merge, confirm waits for you. [auto]" in found
    assert [one for one in found if one.startswith(("Which login", "Into which folder", "Which product", "Which project", "In which repository is a twin made"))] == []
    assert [one for one in found if one.startswith(("Where is the file", "In which repository is a new twin made"))] == [
        f"Where is the file of a new issue made? {{number}} stands for the number of the issue on GitHub and {{slug}} for the words of its title. [{folder}/{{number}}-{{slug}}.md]",
        f"In which repository is a new twin made? [{REPO}]",
    ]


def test_a_machine_without_products_is_asked_for_files_alone(sync, started, isolated, tmp_path):
    """Where CoDuck holds no product here, the issues of a repository can go to a folder of files alone, so setup
    says so and does not ask where they go."""
    sync.github.repo(REPO)
    folder = folder_of_files(tmp_path)
    setup = started()

    said = setup.answers(("Where do you start?", "1"), ("Which repository or GitHub Project?", REPO), ("Which files?", str(folder)))
    setup.stopped()

    assert "  CoDuck holds no product here, so the issues go to a folder of Markdown files.\n" in said[2]
    assert question(said[2]) == "Which files? Type a folder, or a pattern as ~/work/issues/*.md."


def test_a_state_repository_that_cannot_be_read_leaves_files_alone(sync, started, isolated, tmp_path):
    """Where the state repository cannot be read, as while the two screen names are equal, setup says why, offers
    no product and no project of CoDuck, and goes on to the files, which need no state repository."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    folder = folder_of_files(tmp_path)
    setup = started(env=git_config({CLIUSER: "Eva", WEBUSER: "eva"}))

    said = setup.answers(("Where do you start?", "2"), ("Which files?", str(folder)), ("Which repository or GitHub Project on GitHub?", REPO))
    setup.stopped()

    assert said[1].startswith("  CoDuck cannot be read here (coduck.cliuser is Eva, the same name as coduck.webuser, eva: ")
    assert "so the local issues are a folder of Markdown files.\n" in said[1]
    assert "  3 files match the pattern, 2 of them issue files.\n" in said[2]


# What setup shows of both sides, and the answers it does not take.


def test_setup_shows_the_files_of_a_folder_and_what_is_wrong_with_those_that_are_no_issue_files(sync, started, isolated, tmp_path):
    """For a folder of files setup shows how many files the pattern matches, how many of them are issue files, each
    that is none with what is wrong with it, and the states and labels in use. A folder that is not there is not
    taken, and the question comes again."""
    sync.github.repo(REPO)
    folder = folder_of_files(tmp_path)
    setup = started()

    said = setup.answers(("Where do you start?", "2"), ("Which files?", str(tmp_path / "nowhere")), ("Which files?", str(folder)), ("Which repository or GitHub Project on GitHub?", REPO))
    setup.stopped()

    assert said[2].startswith(f"  The folder that the pattern {tmp_path / 'nowhere'}/*.md starts from, {tmp_path / 'nowhere'}, does not exist; the GitHub sync makes no such folder.\n")
    assert "  3 files match the pattern, 2 of them issue files.\n" in said[3]
    assert f"  No issue file: {folder / 'README.md'}: line 1: an issue file opens with a header: its fields between two lines of three hyphens\n" in said[3]
    assert "  States in use: todo (1), in progress (1).\n  Labels in use: search (1).\n" in said[3]


def test_setup_asks_again_for_a_repository_it_cannot_use(sync, started, isolated):
    """A repository that gh cannot read, one whose issues are turned off and one in which the login of gh may not
    write issues are not taken: setup says why, in the words of new, and asks again."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.repo("acme/read-only", permission="read")
    setup = started()

    said = setup.answers(
        ("Where do you start?", "2"),
        ("Where are the local issues?", "1"),
        ("Which product?", PRODUCT),
        ("Which repository on GitHub?", "work"),
        ("Which repository on GitHub?", "acme/nowhere"),
        ("Which repository on GitHub?", "acme/read-only"),
        ("Which repository on GitHub?", REPO),
    )
    setup.stopped()

    assert said[4].startswith("  Type a repository as OWNER/NAME.\n")
    assert said[5].startswith(f"  gh cannot read the repository acme/nowhere as {LOGIN}: GitHub answered 404, Not Found; the GitHub sync makes no repository\n")
    assert said[6].startswith(f"  {LOGIN}, the login of gh, may not write issues in the repository acme/read-only: the GitHub sync needs the right to push there or to triage its issues\n")


def test_setup_asks_again_for_a_name_that_is_taken_and_a_file_that_is_there(sync, started, isolated, tmp_path):
    """A name that a sync config has, a name of another form and a file that is there already are not taken: setup
    says why and asks again, and a name that is taken is no default."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    gs.kept("work", gs.coduck_config(), "default")
    (tmp_path / "second.toml").write_text("kept\n")
    setup = started()

    said = setup.answers(
        *FROM_THIS_MACHINE[:7],
        ("Name of the sync config?", ""),
        ("Name of the sync config?", "work"),
        ("Name of the sync config?", "Second"),
        ("Name of the sync config?", "second"),
        ("In which file is it kept? [second.toml]", ""),
        ("In which file is it kept? [second.toml]", "third.toml"),
        LAST,
    )
    ran = setup.closed()

    assert question(said[7]) == "Name of the sync config?"
    assert said[8].startswith("  Type a name.\n")
    assert said[9].startswith("  There is a sync config work already, and a sync config never changes.\n")
    assert said[10].startswith("  Second is no name of a sync config: a to z, digits and single hyphens, at most 40 characters.\n")
    assert said[12].startswith(f"  {tmp_path / 'second.toml'} is there already, and setup writes over no file.\n")
    assert (ran.status, sorted(registered()), (tmp_path / "second.toml").read_text(), (tmp_path / "third.toml").read_text()) == (0, ["second", "work"], "kept\n", gs.coduck_config())


def test_setup_asks_which_state_an_issue_status_of_the_repository_means(sync, started, isolated, tmp_path):
    """An issue status that the owner of the repository made has no counterpart in the built-in table of states.
    setup names it, offers the seven states and none, which is the default, and writes a row for the state the user
    chose."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.add_status(REPO, "Blocked", "started")
    sync.github.add_status(REPO, "On hold", "started")
    setup = started(every=True)
    blocked = (f'The issue status "Blocked" of {REPO} has no counterpart among the local states. Which state means the same?', "paused")
    on_hold = (f'The issue status "On hold" of {REPO} has no counterpart among the local states. Which state means the same?', "")

    said = setup.answers(*FROM_THIS_MACHINE[:6], blocked, on_hold, *FROM_THIS_MACHINE[6:], LAST)
    ran = setup.closed()

    assert options(said[6]) == ["inbox", "proposed", "todo", "in progress", "paused", "complete", "cancelled", "none: it stays without a counterpart default"]
    assert (ran.status, ran.err) == (0, "")
    assert (tmp_path / "work.toml").read_text() == gs.coduck_config(more='[[sync.value_mappings.state]]\nlocal = "paused"\ngithub = "Blocked"\n')


def test_setup_asks_which_issue_status_a_state_word_of_the_files_means(sync, started, isolated, tmp_path):
    """A state word of a folder of files that is none of the seven states has no counterpart on GitHub. setup names
    each, offers the issue statuses of the repository, and writes a row for each that the user gave one; a file
    with such a word counts as an issue file."""
    sync.github.repo(REPO)
    folder = tmp_path / "issues"
    folder.mkdir()
    (folder / "1-fold-accents.md").write_text(issue_file("Fold accents", "doing"))
    (folder / "2-sort-by-date.md").write_text(issue_file("Sort by date", "done"))
    setup = started(every=True)
    rows = '[[sync.value_mappings.state]]\nlocal = "doing"\ngithub = "In progress"\n\n[[sync.value_mappings.state]]\nlocal = "done"\ngithub = "Done"\n'

    said = setup.answers(
        ("Where do you start?", "2"),
        ("Which files?", str(folder)),
        ("Which repository or GitHub Project on GitHub?", REPO),
        ("Where is the file of a new issue made?", ""),
        ("Which issues?", ""),
        ("What is synced?", ""),
        ('The state "doing" of your files has no counterpart on GitHub. Which issue status means the same?', "In progress"),
        ('The state "done" of your files has no counterpart on GitHub. Which issue status means the same?', "6"),
        ("More settings? [no]", ""),
        ("Name of the sync config? [issues]", ""),
        ("In which file is it kept? [issues.toml]", ""),
        LAST,
    )
    ran = setup.closed()

    assert "  2 files match the pattern, 2 of them issue files.\n  States in use: doing (1), done (1).\n" in said[2]
    assert options(said[6]) == ["Draft", "Backlog", "Todo", "In progress", "In review", "Done", "Not planned", "Duplicate", "none: it stays without a counterpart default"]
    assert (ran.status, ran.err) == (0, "")
    assert (tmp_path / "issues.toml").read_text() == gs.files_config(folder, more=rows)


def test_setup_says_how_many_local_issues_the_filters_select(sync, started, isolated, tmp_path):
    """A user who syncs a part of the issues sets any of the three filters, one sync attribute at a time, and setup
    says how many local issues are in the sync set once the filters are set."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    setup = started(every=True)
    filters = [
        (f"Which issues of {PRODUCT}?", "2"),
        ("Which filter do you set?", "1"),
        ("What must an issue hold to pass it? Name one of state, milestone, labels and assignees; nothing ends this filter.", "labels"),
        ("All of these labels, or any one of them?", ""),
        ("Which labels? Separate them with commas.", "search, ui"),
        ("What must an issue hold to pass it?", ""),
        ("Which filter do you set?", "3"),
        ("What must an issue hold to pass it? Name one of state, milestone, labels, assignees, projects and author; nothing ends this filter.", "author"),
        ("Which authors? Separate them with commas.", "ada"),
        ("What must an issue hold to pass it?", ""),
        ("Which filter do you set?", ""),
    ]

    said = setup.answers(*FROM_THIS_MACHINE[:4], *filters, *FROM_THIS_MACHINE[5:], LAST)
    ran = setup.closed()

    assert options(said[5]) == ["the filter of both sides, written with local values", "the local filter, which narrows this machine's side alone", "the GitHub filter, which narrows the side of GitHub alone", "no more filters default"]
    assert options(said[7]) == ["any one of them default", "all of them"]
    assert f"  1 of the 4 issues of {PRODUCT} is in the sync set.\n" in said[15]
    assert (ran.status, ran.err) == (0, "")
    assert (tmp_path / "work.toml").read_text() == (
        f'format = 1\n\n[product.coduck]\nproduct = "{PRODUCT}"\n\n[product.github]\nrepo = "{REPO}"\n\n[product.github.filters]\nauthor = ["ada"]\n\n[sync.filters]\nlabels = {{ any = ["search", "ui"] }}\n'
    )


def test_setup_asks_again_for_a_value_that_a_sync_config_cannot_hold(sync, started, isolated, tmp_path):
    """What is synced, a setting and a row enter the sync config only where the checks of a sync config take them:
    a word that is no sync attribute, a date that is none, a number of seconds below the least, and a row whose
    local state is no state of CoDuck are refused with the key at fault, as new names it, and asked for again. The
    sync config holds what was taken alone."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    setup = started(every=True)

    said = setup.answers(
        *FROM_THIS_MACHINE[:5],
        ("What is synced?", "2"),
        ("Which sync attributes are synced?", "title, author"),
        ("Which sync attributes are synced?", "title, text"),
        ("Which sync attributes are left out?", ""),
        ("More settings? [no]", "y"),
        ("Leave out issues without a twin", "yesterday"),
        ("Leave out issues without a twin", "2026-01-31"),
        ("When both sides changed a text", "ask"),
        ("When both sides changed a text", ""),
        ("How many seconds", "soon"),
        ("How many seconds", "59"),
        ("How many seconds", "60"),
        ("Which login on GitHub", ""),
        ("Which product does a new local issue get?", "9-nowhere"),
        ("Which product does a new local issue get?", ""),
        ("In which repository is a new twin made?", ""),
        ("A row of an attribute value mapping", "title"),
        ("A row of an attribute value mapping", "state"),
        ("Which local value", "doing"),
        ("Which value on GitHub", "In progress"),
        ("A row of an attribute value mapping", ""),
        *FROM_THIS_MACHINE[7:],
    )
    ran = setup.refused_all()

    refused = {7: 'sync.fields.2 must be a sync attribute', 11: 'sync.since must be a date in quotes, as "2026-01-31": "yesterday"', 13: 'sync.text_merge must be "auto" or "confirm": "ask"'}
    refused |= {15: "Type a whole number of seconds, 60 or more.", 16: "product.github.poll_interval must be a whole number of seconds, 60 or more: 59", 19: "there is no product 9-nowhere"}
    refused |= {22: "Name one of state, labels, assignees and milestone, or nothing.", 25: 'sync.value_mappings.state.1.local: "doing" is no state of an issue in CoDuck'}
    assert {at: said[at].startswith(f"  {words}") for at, words in refused.items()} == dict.fromkeys(refused, True)
    assert config_in(ran.out) == f'format = 1\n\n[product.coduck]\nproduct = "{PRODUCT}"\n\n[product.github]\nrepo = "{REPO}"\npoll_interval = 60\n\n[sync]\nfields = ["title", "text"]\nsince = "2026-01-31"\n'


def test_setup_goes_on_where_the_plan_of_a_first_sync_run_cannot_be_made(sync, started, isolated, tmp_path):
    """Where the checks of new held and the plan of a first sync run cannot be made just then, as where GitHub
    answers the list of the issues with an error, setup says so in a line that names the command that prints the
    plan, as new does, and goes on to its last question; the answers of the user are not lost."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    setup = started()
    setup.answers(*FROM_THIS_MACHINE[:-1])
    sync.github.refuse("issues", 500, "Server Error", times=3)

    said = setup.answers(FROM_THIS_MACHINE[-1], LAST)
    ran = setup.closed()

    assert said[1].endswith("\nThe plan of a first sync run cannot be made now: gh cannot reach GitHub: GitHub answered 500: Server Error; once the sync config is registered, coduck gh sync plan work prints it.\nRegister it? [yes]\n")
    assert (ran.status, ran.err, sorted(registered())) == (0, "", ["work"])


def test_a_sync_config_that_is_refused_after_the_yes_stays_in_its_file(sync, started, isolated, tmp_path):
    """After the yes setup writes the file and runs the checks of new once more, on what both sides hold then.
    Where they refuse the sync config then, as for a repository that gh can no longer read, nothing is registered,
    the file stays, and the refusal names the command that registers it."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    setup = started()
    setup.answers(*FROM_THIS_MACHINE)
    assert question(setup.asked() or "") == LAST[0]

    sync.github.hide(REPO)
    setup.type("yes")
    ran = setup.closed()

    file = tmp_path / "work.toml"
    assert (ran.status, ran.out.endswith(f"wrote {file}\n"), registered()) == (1, True, {})
    assert ran.err.startswith(f"coduck: gh cannot read the repository {REPO} as {LOGIN}: GitHub answered 404")
    assert ran.err.endswith(f"; the sync config is in {file}, and coduck gh sync new work {file} registers it once that is mended\n")
    assert file.read_text() == gs.coduck_config()


# Rule 809: every sync config that the schema takes can be built.


def typed(values: str | list[str]) -> str:
    """The values of a filter or of one side of a row as a user types them: one value as it is, several with commas
    between, and as TOML where that would read as something else."""
    plain = [values] if isinstance(values, str) else values
    if any("," in value or value != value.strip() or value.startswith(("[", '"')) for value in plain) or (isinstance(values, list) and len(values) == 1):
        return json.dumps(values, ensure_ascii=False)
    return ", ".join(plain)


class Robot:
    """A user who wants the sync config of the data, starts from GitHub or from this machine, and answers each
    question of setup with what the data holds, and with the return key where it holds nothing."""

    def __init__(self, data: dict, way: str, name: str = "built") -> None:
        self.way, self.name = way, name
        self.root = "product" if "product" in data else "project"
        self.store = "coduck" if "coduck" in data[self.root] else "files"
        self.local, self.github, self.sync = data[self.root][self.store], data[self.root]["github"], data.get("sync", {})
        found = {"the filter of both sides": self.sync.get("filters"), "the local filter": self.local.get("filters"), "the GitHub filter": self.github.get("filters")}
        self.filters = {kind: dict(held) for kind, held in found.items() if held}
        self.filter: dict = {}
        self.held: object = None
        self.rows = [(attribute, row) for attribute, rows in self.sync.get("value_mappings", {}).items() for row in rows]
        self.row: dict = {}

    def more(self) -> bool:
        another = "create_in" in self.github if self.root == "product" else False
        return bool(self.rows) or any(key in self.sync for key in ("since", "text_merge")) or any(key in self.github for key in ("poll_interval", "username")) or another or (self.store == "coduck" and "create_in" in self.local)

    def answer(self, block: str) -> str:
        asked = question(block)
        if asked.startswith("Where do you start?"):
            return "1" if self.way == "github" else "2"
        if asked.startswith(("Which repository or GitHub Project", "Which repository on GitHub", "Which GitHub Project")):
            return self.github.get("repo") or self.github["project"]
        if asked.startswith(("Where do its issues go", "Where are the local issues")):
            return numbered(block, "A folder of Markdown files" if self.store == "files" else f"A {self.root} in CoDuck")
        if asked.startswith(("Which product?", "Which project?")):
            return self.local[self.root]
        if asked.startswith("Which files?"):
            return self.local["glob"]
        if asked.startswith("In which repository is a twin made"):
            return self.github["create_in"]
        if asked.startswith("Where is the file of a new issue made?"):
            return self.local["create_in"]
        if asked.startswith("Into which folder is a file moved"):
            return self.local["archive"]
        if asked.startswith("Which issues"):
            return "2" if self.filters else ""
        if asked.startswith("Which filter do you set?"):
            if not self.filters:
                return ""
            kind = next(iter(self.filters))
            self.filter = self.filters.pop(kind)
            return numbered(block, kind)
        if asked.startswith("What must an issue hold to pass it?"):
            if not self.filter:
                return ""
            name = next(iter(self.filter))
            self.held = self.filter.pop(name)
            return name
        if asked.startswith("All of these"):
            assert isinstance(self.held, dict)
            return numbered(block, "all of them" if "all" in self.held else "any one of them")
        if asked.startswith("What is synced?"):
            return "2" if "fields" in self.sync or "excluded_fields" in self.sync else ""
        if asked.startswith("Which sync attributes are synced?"):
            fields = self.sync.get("fields")
            return "" if fields is None else ", ".join(fields) or "none"
        if asked.startswith("Which sync attributes are left out?"):
            return ", ".join(self.sync.get("excluded_fields", ()))
        if asked.startswith("Which ") and asked.endswith("Separate them with commas."):
            values = next(iter(self.held.values())) if isinstance(self.held, dict) else self.held
            assert isinstance(values, (str, list))
            return typed(values)
        if asked.startswith("More settings?"):
            return "yes" if self.more() else ""
        if asked.startswith("Leave out issues without a twin"):
            return self.sync.get("since", "")
        if asked.startswith("When both sides changed a text"):
            return self.sync.get("text_merge", "")
        if asked.startswith("How many seconds"):
            return str(int(self.github["poll_interval"])) if "poll_interval" in self.github else ""
        if asked.startswith("Which login on GitHub"):
            return self.github.get("username", "")
        if asked.startswith("Which product does a new local issue get?"):
            return self.local.get("create_in", "")
        if asked.startswith("In which repository is a new twin made?"):
            return self.github.get("create_in", "")
        if asked.startswith("A row of an attribute value mapping"):
            if not self.rows:
                return ""
            attribute, self.row = self.rows.pop(0)
            return attribute
        if asked.startswith("Which local value"):
            return typed(self.row["local"])
        if asked.startswith("Which value on GitHub"):
            return typed(self.row["github"])
        if asked.startswith("Name of the sync config?"):
            return self.name
        if asked.startswith("In which file is it kept?"):
            return ""
        raise AssertionError(f"the robot has no answer to the question: {asked}")


def built_by(setup: Setup, robot: Robot, register: bool = False) -> str:
    """The sync config that setup prints for a user who answers as the robot does. The user then says no to what
    setup still asks, or with register yes."""
    while (block := setup.asked()) is not None:
        setup.type(robot.answer(block))
        if question(block).startswith("In which file is it kept?"):
            break
    while (block := setup.asked()) is not None:
        setup.type("yes" if register else "no")
    return config_in(setup.closed().out)


def valid() -> dict[str, str]:
    """Every sync config that tests/syncconfigcases.py holds as one the schema and the checks beyond it take, by
    the name of its first case there."""
    found = [(case.name, case.text) for case in (*cases.EXAMPLES, *cases.TAKEN, *cases.TAKEN_ALL_THE_SAME)]
    found += [(case.name, case.text) for case in cases.BEYOND if case.key is None]
    found += [(case.name, case.text) for case in cases.MEANINGS]
    found += [(f"{case.name}, the {which} one", text) for case in cases.CLASHES for which, text in (("new", case.new), ("other", case.other))]
    texts: dict[str, str] = {}
    for name, text in found:
        if text not in texts.values():
            texts[name] = text
    return texts


VALID = valid()


def said(data: object) -> object:
    """The data of a sync config without what says nothing: a table that holds nothing, and an attribute value
    mapping without rows."""
    if not isinstance(data, dict):
        return data
    kept = {key: said(value) for key, value in data.items()}
    return {key: value for key, value in kept.items() if value != {} and not (key in syncconfig.MAPPED and value == [])}


def world_of(data: dict, isolated, sync: gs.Sync) -> None:
    """Makes what a sync config names on both sides: the products or the project in CoDuck, or the folder that the
    pattern of its files starts from, and on GitHub its repositories and its GitHub Project."""
    root = "product" if "product" in data else "project"
    sides = data[root]
    products = {PRODUCT: sf.product("Work")}
    projects = {}
    if "coduck" in sides and root == "product":
        products = {name: sf.product(name) for name in {sides["coduck"]["product"], sides["coduck"].get("create_in", sides["coduck"]["product"])}}
    elif "coduck" in sides:
        projects = {sides["coduck"]["project"]: sf.project("Launch", product=PRODUCT)}
    else:
        syncconfig.glob_root(syncconfig.expanded(sides["files"]["glob"], isolated.home)).mkdir(parents=True, exist_ok=True)
    sf.seed(isolated, {f"products/{name}.md": text for name, text in products.items()} | {f"projects/{name}.md": text for name, text in projects.items()})
    for repo in {sides["github"].get("repo"), sides["github"].get("create_in")} - {None}:
        sync.github.repo(repo)
    if root == "project":
        sync.github.project(sides["github"]["project"], "Launch")


@pytest.mark.parametrize("name", VALID)
def test_setup_builds_every_sync_config_that_the_schema_takes(sync, started, isolated, tmp_path, name):
    """For each sync config of tests/syncconfigcases.py that is taken, a user whose answers hold what it holds gets
    a sync config with exactly its data, through the questions of the filters, of what is synced and of more
    settings where it needs them; a table that holds nothing and a mapping without rows are not written. The paths
    of the table lie in the home folder and the folder of the test. Each second sync config is built from GitHub,
    the others from this machine."""
    text = VALID[name].replace(f"{cases.HOME}/", f"{isolated.home}/").replace("/srv/", f"{tmp_path}/srv/")
    data = tomllib.loads(text)
    world_of(data, isolated, sync)
    way = ("github", "local")[list(VALID).index(name) % 2]

    built = built_by(started(every=True), Robot(data, way))

    assert tomllib.loads(built) == said(data)
    assert built == built_by(started(every=True), Robot(tomllib.loads(built), "local" if way == "github" else "github"))
