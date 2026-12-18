"""Fixtures for the CoDuck tests: an isolated environment, the command runner and a running server."""

from __future__ import annotations

import contextlib
import fcntl
import functools
import http.client
import importlib
import itertools
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.parse
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from jsonschema.protocols import Validator

import ghfixtures
import gitfixtures
import statefixtures
import system

# The browser, the page and the seeded states of the tests of the pages for products, projects and issues.
pytest_plugins = ["pagefixtures"]

# How long a test waits for a server to end before it kills it: past the longest a server takes to stop its runs.
STOPPING = 75
# What systemd-run needs to reach the user's own service manager, read before the tests remove it from their
# environment.
USER_MANAGER = {name: os.environ[name] for name in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS") if name in os.environ}
AGENT = "oracle-agent"
REVIEWER = "Eva"
CLIUSER = "coduck.cliuser"
WEBUSER = "coduck.webuser"
NAMES = {CLIUSER: AGENT, WEBUSER: REVIEWER}


# A job in the background of a non interactive shell starts with SIGINT ignored, and a process inherits that, so the
# processes the tests interrupt would never notice it.
if signal.getsignal(signal.SIGINT) == signal.SIG_IGN:
    signal.signal(signal.SIGINT, signal.default_int_handler)


def git_config(settings: Mapping[str, str]) -> dict[str, str]:
    """The environment through which git takes exactly these settings as its own, above every configuration file,
    in place of the ones the tests set."""
    env = {"GIT_CONFIG_COUNT": str(len(settings))}
    for n, (key, value) in enumerate(settings.items()):
        env |= {f"GIT_CONFIG_KEY_{n}": key, f"GIT_CONFIG_VALUE_{n}": value}
    return env


# Playwright finds its browsers through HOME, which the isolated environment replaces.
BROWSERS = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or str(
    Path.home() / ("Library/Caches/ms-playwright" if sys.platform == "darwin" else ".cache/ms-playwright")
)


GH_TOKENS = ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN")


@dataclass(frozen=True)
class Isolation:
    home: Path
    state: Path

    @property
    def repos_file(self) -> Path:
        return self.state / "coduck" / "repos"

    @property
    def drafts_dir(self) -> Path:
        return self.state / "coduck" / "drafts"

    @property
    def write_lock(self) -> Path:
        """The one lock of rule 382, which every write, every write of the drafts and the pins among them, takes."""
        return self.state / "coduck" / "write.lock"


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Isolation:
    home = tmp_path / "home"
    home.mkdir()
    state = tmp_path / "state"
    # Rule 546: inside herdr these name the real herdr, its socket and its workspace, which no test may reach.
    for name in list(os.environ):
        # A forwarded ssh agent can hold git's ssh signing until someone on another machine approves it, uv's tool
        # folders name the machine's own installed command, which a test that reaches coduck upgrade must never see,
        # and CODUCK_STATE_HOME names the machine's own state folder.
        if name.startswith(("GIT_", "XDG_", "HERDR_")) or name in ("SSH_AUTH_SOCK", "SSH_AGENT_PID", "UV_TOOL_DIR", "UV_TOOL_BIN_DIR", "CODUCK_STATE_HOME"):
            monkeypatch.delenv(name)
    for name, value in git_config(NAMES).items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_STATE_HOME", str(state))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", BROWSERS)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_AUTHOR_NAME", "Oracle Agent")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "agent@example.invalid")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "Oracle Agent")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "agent@example.invalid")
    # Rule 455: a real gh, should a test ever start one, finds neither a token nor the user's configuration.
    for name in GH_TOKENS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GH_CONFIG_DIR", str(home / ".config" / "gh"))
    return Isolation(home=home, state=state)


@pytest.fixture(autouse=True)
def github_requests() -> Iterator[None]:
    """Rules 686, 687 and 697: after every test that made a stand-in for GitHub, each request that came to it is
    one the GitHub sync may send: none deletes anything but a label or assignees of an issue, none transfers an
    issue, and none is a request the stand-in does not know."""
    yield
    ghfixtures.checked()


VERSION = metadata.version("coduck")


def side_trailers(role: str) -> list[str]:
    """The trailers that follow Head and Merge-Base on a review ref commit this package writes: the side that wrote
    it, and the version of the package."""
    return [f"Role: {role}", f"Coduck: {VERSION}"]


SCHEMAS = Path(__file__).resolve().parents[1] / "src" / "coduck" / "schema"
KINDS = ("review", "event", "edit")
# Each kind of stored record that a later format brought, with the format it came with.
LATER_KINDS = {"note": 3, "spec": 5}
# The folder each later kind of record is kept in, one file per record.
FOLDERS = {"notes/": "note", "specs/": "spec"}
# Tests that leave a review in a form no schema allows, to see CoDuck refuse it or pass it over.
INVALID_ON_PURPOSE = {
    "test_a_review_in_a_newer_format_is_refused",
    "test_push_refuses_a_numbered_ref_that_is_no_review",
    "test_push_refuses_a_numbered_ref_whose_record_holds_no_time_or_title",
    "test_push_never_forces_and_lands_the_others",
    "test_migrate_passes_over_a_ref_that_is_no_review",
    "test_a_numbered_ref_under_the_former_name_that_is_no_review_is_passed_over",
    "test_migrate_refuses_a_review_that_states_no_format_it_knows",
    "test_a_ref_whose_name_follows_no_rule_is_a_problem",
    "test_a_review_in_no_format_it_knows_refuses_before_anything_is_written",
    "test_a_review_whose_conversation_holds_what_format_8_does_not_is_watched_with_a_null_status",
}


@functools.cache
def validators(form: int) -> dict[str, Validator] | None:
    """The validators of a format's schemas, or None for a format that has none."""
    folder = SCHEMAS / str(form)
    if not folder.is_dir():
        return None
    return {kind: Draft202012Validator(json.loads((folder / f"{kind}.schema.json").read_text())) for kind in kinds_of(form)}


def kinds_of(form: int) -> tuple[str, ...]:
    """The kinds of stored record that a format has a schema for."""
    return KINDS + tuple(kind for kind, since in LATER_KINDS.items() if form >= since)


def review_problems(git_dir: Path, ref_names: list[str] | None = None) -> list[str]:
    """What makes the review refs of the repo, or the ones named, invalid in their format's schemas, each read at its
    tip. A ref of comments on an issue or a project is no review, and is left to comments_problems."""
    tips = {name: sha for name, sha in (gitfixtures.refs(git_dir, "refs/coduck/") | gitfixtures.refs(git_dir, gitfixtures.FORMER_REFS)).items() if not name.startswith((COMMENTS, PINS))}
    return [problem for name in (tips if ref_names is None else ref_names) for problem in commit_problems(git_dir, name, tips[name])]


COMMENTS = "refs/coduck/comments/"
# The pins ref of rule 415, which is no review and which the fetch of rule 386 takes with the reviews.
PINS = "refs/coduck/pins/"
STORED = Path(__file__).resolve().parents[1] / "src" / "coduck" / "stored"
# The kind of thing that each folder of comments refs holds the comments of, as comments.json names it.
COMMENTED = {"issues": "issue", "projects": "project"}
THREAD_FILE = re.compile(r"threads/[0-9a-f]{8}\.jsonl")


@functools.cache
def comment_validators(form: int) -> dict[str, Validator] | None:
    """The validators of the schemas of comments in a format, of comments.json and of one event of a thread's log,
    or None for a format that has none."""
    folder = STORED / "comments" / str(form)
    if not folder.is_dir():
        return None
    return {kind: Draft202012Validator(json.loads((folder / f"{kind}.schema.json").read_text())) for kind in ("comments", "event")}


def comments_problems(git_dir: Path) -> list[str]:
    """What makes the comments refs of the repo invalid, each read at its tip."""
    return [problem for name, tip in gitfixtures.refs(git_dir, COMMENTS).items() for problem in comment_problems(git_dir, name, tip)]


# The one pins ref of rule 415.
PINS_REF = PINS + "home"
# Tests that leave a pins ref this version cannot read on purpose, to see CoDuck refuse it and leave it as it is.
UNREADABLE_PINS_ON_PURPOSE = {
    "test_an_unreadable_pins_file_is_refused_by_every_route_of_views",
    "test_an_unreadable_pins_file_is_refused_by_every_route_of_stars",
    "test_an_unreadable_pins_file_disables_every_star",
    "test_an_unreadable_pins_file_leaves_issues_and_home_drawn",
    "test_an_unreadable_pins_file_leaves_the_counts",
    "test_an_unreadable_pins_file_leaves_home_drawn_with_its_refusal",
    "test_a_projects_page_draws_beside_pins_that_cannot_be_read_and_its_pin_says_why",
    "test_pins_that_cannot_be_read_leave_every_project_and_say_why_in_place_of_the_tiles",
    "test_a_pins_file_in_another_format_is_refused",
    "test_a_pins_file_this_version_cannot_read_is_refused_by_the_pins_alone_and_left_as_it_is",
    "test_the_reviews_bar_follows_a_pin_made_elsewhere_and_a_pins_file_it_cannot_read",
    "test_a_pin_replayed_over_pins_this_version_cannot_read_is_held_and_overwrites_nothing",
}


def pins_problems(git_dir: Path) -> list[str]:
    """Rule 415: what makes a ref under refs/coduck/pins/ of the repo other than the pins ref, read at its tip: a name
    other than refs/coduck/pins/home, a tree that holds anything but pins.json, and a pins.json that pins.pins_in does
    not read or that the schema of the format it names refuses."""
    refused = importlib.import_module("coduck.common").Refused
    reader = importlib.import_module("coduck.pins").pins_in
    problems = []
    for name, tip in gitfixtures.refs(git_dir, PINS).items():
        if name != PINS_REF:
            problems.append(f"{git_dir} holds {name}, and the pins live in {PINS_REF} alone")
        files = gitfixtures.tree_files(git_dir, tip)
        if set(files) != {"pins.json"}:
            problems.append(f"{name} holds {sorted(files)}, not pins.json alone")
        if "pins.json" not in files:
            continue
        (text,) = gitfixtures.blobs(git_dir, [files["pins.json"]])
        try:
            reader(text.encode())
        except refused as error:
            problems.append(f"{name} pins.json is not read: {error}")
            continue
        form = int(json.loads(text)["format"])
        schema = STORED / "pins" / str(form) / "pins.schema.json"
        problems += [f"{name} pins.json: {error.message}" for error in Draft202012Validator(json.loads(schema.read_text())).iter_errors(json.loads(text))]
    return problems


def comment_problems(git_dir: Path, name: str, commit: str) -> list[str]:
    """What makes one commit of the comments ref named name invalid: a file other than comments.json and the logs of
    threads, a comments.json that names another thing than the ref does, and what the schemas of its format refuse
    in comments.json and in every line of every thread's log."""
    files = gitfixtures.tree_files(git_dir, commit)
    if "comments.json" not in files:
        return [f"{name} holds no comments.json"]
    texts = dict(zip(files, gitfixtures.blobs(git_dir, list(files.values())), strict=True))
    unparsed: list[str] = []
    record = parsed(texts["comments.json"], f"{name} comments.json", unparsed)
    if not isinstance(record, dict):
        return unparsed or [f"{name} comments.json is no JSON object"]
    form = record.get("format")
    found = comment_validators(form) if type(form) is int else None
    if found is None:
        return [f"{name} is in format {form}, which has no schemas of comments"]
    folder, _, thing = name.removeprefix(COMMENTS).partition("/")
    problems = [f"{name} holds {path}, which no comments ref holds" for path in files if path != "comments.json" and not THREAD_FILE.fullmatch(path)]
    if (COMMENTED.get(folder), thing) != (record.get("kind"), record.get("name")):
        problems.append(f"{name} holds the comments.json of {record.get('kind')} {record.get('name')}")
    problems += [f"{name} comments.json: {error.message}" for error in found["comments"].iter_errors(record)]
    for path, text in texts.items():
        if THREAD_FILE.fullmatch(path):
            events = [(n, parsed(line, f"{name} {path} line {n}", problems)) for n, line in enumerate(text.split("\n"), start=1) if line.strip()]
            problems += [f"{name} {path} line {n}: {error.message}" for n, event in events if event is not NO_JSON for error in found["event"].iter_errors(event)]
    return problems


def commit_problems(git_dir: Path, name: str, commit: str) -> list[str]:
    """What makes one commit of a review, named name in the problems, invalid in its format's schemas: its
    review.json, every line of every thread's log, every edit record, every note and every run specification, each
    read in the format review.json names."""
    files = gitfixtures.tree_files(git_dir, commit)
    if "review.json" not in files:
        return [f"{name} holds no review.json"]
    paths = ["review.json", *(p for p in files if p.startswith(("threads/", *FOLDERS)) or (p.startswith("edits/") and p.endswith(".json")))]
    texts = dict(zip(paths, gitfixtures.blobs(git_dir, [files[p] for p in paths]), strict=True))
    unparsed: list[str] = []
    record = parsed(texts["review.json"], f"{name} review.json", unparsed)
    if not isinstance(record, dict):
        return unparsed or [f"{name} review.json is no JSON object"]
    form = record.get("format", 1)
    found = validators(form) if type(form) is int else None
    if found is None:
        return [f"{name} is in format {form}, which has no schemas"]
    items: list[tuple[str, str, object]] = [("review", "review.json", record)]
    for path, text in texts.items():
        if path.startswith("threads/"):
            items += [("event", f"{path} line {n}", parsed(line, f"{name} {path} line {n}", unparsed)) for n, line in enumerate(text.split("\n"), start=1) if line.strip()]
        elif path.startswith("edits/"):
            items.append(("edit", path, parsed(text, f"{name} {path}", unparsed)))
        elif path.startswith(tuple(FOLDERS)):
            items.append((FOLDERS[path[: path.index("/") + 1]], path, parsed(text, f"{name} {path}", unparsed)))
    items = [(kind, where, item) for kind, where, item in items if item is not NO_JSON]
    missing = [f"{name} {where} is a {kind}, which format {form} has no schema for" for kind, where, _ in items if kind not in found]
    return unparsed + missing + [f"{name} {where}: {error.message}" for kind, where, item in items if kind in found for error in found[kind].iter_errors(item)]


# What parsed answers for a text that is no JSON, which the problems name instead of a check reading it.
NO_JSON = object()


def parsed(text: str, where: str, problems: list[str]) -> object:
    """The JSON of a stored text, or NO_JSON after a line in problems that says where it is none, so that a test that
    leaves such a text fails on it and the check goes on with the rest."""
    try:
        return json.loads(text)
    except ValueError as error:
        problems.append(f"{where} is no JSON: {error}")
        return NO_JSON


def git_dirs(folder: Path) -> list[Path]:
    """Every git directory below the folder, of a repo with a worktree or a bare one."""
    found = []
    for top, dirs, files in os.walk(folder, onerror=lambda error: None):
        here = Path(top)
        if "HEAD" in files and "objects" in dirs and "refs" in dirs:
            found.append(here)
            dirs.clear()
    return found


def placement_problems(git_dir: Path, store: Path) -> list[str]:
    """Rule 114: what is kept where it does not belong. In the state repository, a ref under refs/coduck/ that is no
    review, under refs/coduck/reviews/ or refs/coduck/branches/ (rule 343), no comments ref and no pins ref (rule 415); anywhere else, a
    review in format 8 or later, which only the state repository keeps, but in a bare copy of it, as a backup restores
    or a fetch from its bundle makes, under those two prefixes. A clone is never bare, so nothing of a review may
    stand in one."""
    found = {name: sha for name, sha in gitfixtures.refs(git_dir, "refs/coduck/").items() if not name.startswith((COMMENTS, PINS))}
    if git_dir == store:
        return [f"the state repository holds {name}, which is no review and no comments" for name in found if not name.startswith(gitfixtures.STORED)]
    if found and gitfixtures.is_bare(git_dir):
        found = {name: sha for name, sha in found.items() if not name.startswith(gitfixtures.STORED)}
    named = {name: sha for name, sha in found.items() if "review.json" in gitfixtures.tree_files(git_dir, sha)}
    records = dict(zip(named, gitfixtures.blobs(git_dir, [f"{sha}:review.json" for sha in named.values()]), strict=True))
    problems = []
    for name, text in records.items():
        try:
            form = json.loads(text).get("format", 1)
        except (ValueError, AttributeError):
            continue
        if type(form) is int and form >= STORE_FORMAT:
            problems.append(f"{git_dir} keeps {name} in format {form}, which only the state repository keeps")
    return problems


# The first format of a review that the state repository keeps, and its clone does not; every later one, 9 among
# them, is kept there alone too.
STORE_FORMAT = 8


@pytest.fixture(autouse=True)
def reviews_are_valid(request: pytest.FixtureRequest, tmp_path: Path, isolated: Isolation) -> Iterator[None]:
    """After every test, every review ref left in a repo the test made is valid in its format's schemas, those of the
    state repository under refs/coduck/reviews/ and refs/coduck/branches/, format 9 by schema/9/ among them, and those
    a migration left in a clone under refs/coduck/N alike, and every ref of comments on an issue or a project in the
    schemas of comments of its format, format 3 by stored/comments/3/ among them, rule 600; every pins ref is the one
    of rule 415, holding what it holds (pins_problems); and nothing is kept where it does not belong
    (placement_problems)."""
    yield
    if request.node.originalname in INVALID_ON_PURPOSE:
        return
    store = statefixtures.state_path(isolated)
    # The seeded remote holds copies of the state repository's refs, among them one a test damaged by hand and removed.
    checked = [git_dir for git_dir in git_dirs(tmp_path) if git_dir != tmp_path / statefixtures.SEEDED_REMOTE]
    pins = request.node.originalname not in UNREADABLE_PINS_ON_PURPOSE
    problems = [problem for git_dir in checked for problem in review_problems(git_dir) + comments_problems(git_dir) + (pins_problems(git_dir) if pins else []) + placement_problems(git_dir, store)]
    assert problems == []


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "no_product: the test's state repository starts empty, without the product of the repos' origin")


# The product that a review opened in a repo the tests make finds by the repo's remote origin.
PRODUCT = statefixtures.REVIEWED_PRODUCT


@pytest.fixture(autouse=True)
def origin_product(request: pytest.FixtureRequest, isolated: Isolation) -> None:
    """A review needs a product: a test that has a repo starts with a state repository that holds the product whose
    origin is the repo's remote origin, PRODUCT, unless it is marked no_product. A test that seeds a state repository
    of its own replaces this one, and gives the products of its reviews itself."""
    if "repo" in request.fixturenames and request.node.get_closest_marker("no_product") is None:
        statefixtures.seed(isolated, statefixtures.REVIEWED, message=statefixtures.MADE_FOR_REVIEWS)


def environment(overrides: dict[str, str | None] | None = None) -> dict[str, str]:
    """The current environment with overrides applied; a value of None removes the variable."""
    env = dict(os.environ)
    for name, value in (overrides or {}).items():
        if value is None:
            env.pop(name, None)
        else:
            env[name] = value
    return env


@pytest.fixture
def repo(tmp_path: Path) -> gitfixtures.Repo:
    return gitfixtures.make_repo(tmp_path / "repos")


@dataclass(frozen=True)
class Apart:
    """A review kept apart from its code: its ref in the store and its branch in the repo, the clone, which holds no
    ref and no object of the review; store and clone are resolved git directories."""

    repo: gitfixtures.Repo
    store: Path
    clone: Path
    ref: str


@pytest.fixture
def note(tmp_path: Path):
    """Writes a text to a new file outside every worktree and returns its path."""
    folder = tmp_path / "notes"
    folder.mkdir()
    counter = itertools.count(1)

    def write(text: str) -> Path:
        path = folder / f"note-{next(counter)}.md"
        path.write_text(text)
        return path

    return write


@dataclass(frozen=True)
class Result:
    status: int
    out: str
    err: str


# The name of a review in the forms of the names of the state repository, rule 340: an id and the words of its title,
# as reviews opened before 1.5.0 keep it, or a product of that form, a colon and the branch, then a colon and the round
# after the first; git takes no space, control character, colon or ~ ^ ? * [ \ in a branch.
REVIEW_NAME = r"[a-z]*(?:0|[1-9][0-9]*)(?:-[a-z0-9]+)*(?::(?!-)[^\s\x00-\x1f\x7f:~^?*\[\\]+(?::[1-9][0-9]+|:[2-9])?)?"
OPENED = re.compile(rf"opened review (?P<name>{REVIEW_NAME}) of \S+ for product \S+(?:, in project \S+)*(?:, a part of issue \S+)*\n")


def is_review_name(text: str) -> bool:
    return re.fullmatch(REVIEW_NAME, text) is not None


class CoDuck:
    """Runs `python -m coduck` in a directory."""

    def __init__(self) -> None:
        self.spawned: list[subprocess.Popen[str]] = []

    def command(self, *args: object) -> list[str]:
        return [sys.executable, "-m", "coduck", *map(str, args)]

    def __call__(
        self,
        cwd: Path,
        *args: object,
        env: dict[str, str | None] | None = None,
        input: str | None = None,
        timeout: float = 60,
    ) -> Result:
        proc = subprocess.run(
            self.command(*args),
            cwd=cwd,
            env=environment(env),
            input=input,
            stdin=None if input is not None else subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return Result(proc.returncode, proc.stdout, proc.stderr)

    def ok(self, cwd: Path, *args: object, **kwargs) -> Result:
        """Runs an arrange step that must succeed."""
        result = self(cwd, *args, **kwargs)
        assert result.status == 0, f"coduck {' '.join(map(str, args))} exited with {result.status}: {result.err.strip()}"
        return result

    @staticmethod
    def opened(result: Result) -> str:
        """The name of the review that `review new` opened, which its output gives as `opened review NAME of BRANCH
        for product PRODUCT`, then the projects and the issues that name it."""
        assert result.status == 0, f"coduck review new exited with {result.status}: {result.err.strip()}"
        found = OPENED.fullmatch(result.out)
        assert found is not None, f"review new printed {result.out!r}, which names no review in the form of a name"
        return found["name"]

    def version(self, cwd: Path, *args: object) -> str:
        """The review's version, which `review show` prints on its last line as `version: <sha>`."""
        last = self.ok(cwd, "review", "show", *args).out.rstrip("\n").rsplit("\n", 1)[-1]
        assert last.startswith("version: "), f"show ends with {last!r}, not with the review's version"
        return last.removeprefix("version: ")

    def spawn(self, cwd: Path, *args: object, env: dict[str, str | None] | None = None, stdin=subprocess.DEVNULL) -> subprocess.Popen[str]:
        proc = subprocess.Popen(
            self.command(*args),
            cwd=cwd,
            env=environment(env),
            stdin=stdin,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.spawned.append(proc)
        return proc

    def finish(self, proc: subprocess.Popen[str], timeout: float) -> Result:
        try:
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, err = proc.communicate()
            raise AssertionError(f"CoDuck did not finish within {timeout} seconds: {err.strip()}") from None
        return Result(proc.returncode, out, err)

    def stop_all(self) -> None:
        for proc in self.spawned:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()


@pytest.fixture
def coduck() -> Iterator[CoDuck]:
    runner = CoDuck()
    yield runner
    runner.stop_all()


@dataclass(frozen=True)
class Response:
    status: int
    body: bytes
    headers: dict[str, str]
    # The signal of a change that a write answers, rule 421, which answered takes out of the body.
    signal: str | None = None

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    @property
    def refused(self) -> bool:
        return 400 <= self.status < 500

    @property
    def json(self):
        return json.loads(self.body) if self.body else None

    def expect_ok(self) -> Response:
        """Checks an arrange step that must succeed."""
        if not self.ok:
            raise AssertionError(f"the server answered {self.status}: {self.body!r}")
        return self


def answered(method: str, status: int, body: bytes, headers: dict[str, str]) -> Response:
    """The answer to a request. Of a write, every method but GET, whose body is a JSON object, the field signal of rule
    421 is taken out of the body and kept on the answer, so that what a test expects of the rest stands as it was; the
    body is written again as the server writes JSON. A GET's answer and a body that is no JSON object stay as they
    came."""
    if method != "GET":
        try:
            found = json.loads(body)
        except ValueError:
            found = None
        if isinstance(found, dict) and "signal" in found:
            signal = found.pop("signal")
            return Response(status, json.dumps(found).encode(), headers, signal)
    return Response(status, body, headers)


NO_HOST = object()


SERVE = [sys.executable, "-m", "coduck", "server", "run", "-p", "0"]


def showed_of(view: Mapping) -> dict:
    """What a Post all with the verdict approve sends of the review it showed, as the page sends it, rules 370 and
    481: the blob of the description, the recorded head, the base and the number of marks needs input, each as the
    view of the review gives it, the base with the URL of the remote whose branch it is beside it and left out for a
    local branch, rule 356."""
    record = view["review"]
    remote = {"baseRemote": record["baseRemote"]} if "baseRemote" in record else {}
    return {"description": view["descriptionBlob"], "head": view["recorded"]["head"], "base": record["base"], **remote, "marks": view["marks"]}


class Server:
    """A `coduck server run -p 0` process, or another command line that serves as it does, and a small JSON client for
    it."""

    def __init__(self, folder: Path, env: dict[str, str | None] | None = None, argv: list[str] | None = None) -> None:
        self.folder = folder
        self.env = env
        self.argv = SERVE if argv is None else argv
        self.proc: subprocess.Popen[bytes] | None = None
        self.port = 0
        self.first_line = ""
        self.starts = 0
        self.pids: list[int] = []

    def start(self) -> None:
        self.starts += 1
        self.folder.mkdir(parents=True, exist_ok=True)
        out_path = self.folder / f"serve-{self.starts}.out"
        err_path = self.folder / f"serve-{self.starts}.err"
        with out_path.open("wb") as out, err_path.open("wb") as err:
            self.proc = subprocess.Popen(
                self.argv,
                cwd=self.folder,
                env=environment({"PYTHONFAULTHANDLER": "1", **(self.env or {})}),
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                start_new_session=True,
            )
        deadline = time.monotonic() + 20
        while "\n" not in out_path.read_text():
            if self.proc.poll() is not None:
                raise RuntimeError(f"coduck server run exited with {self.proc.returncode}: {err_path.read_text().strip()}")
            if time.monotonic() > deadline:
                # Python's fault handler answers SIGABRT with the stack of every thread, which says where it hangs.
                self.proc.send_signal(signal.SIGABRT)
                with contextlib.suppress(subprocess.TimeoutExpired):
                    self.proc.wait(timeout=10)
                raise RuntimeError(f"coduck server run printed no first line within 20 seconds: {err_path.read_text().strip()}")
            time.sleep(0.05)
        self.first_line = out_path.read_text().split("\n", 1)[0]
        match = re.fullmatch(r"listening on http://127\.0\.0\.1:(\d+)/", self.first_line)
        if match is None:
            raise RuntimeError(f"unexpected first line from coduck server run: {self.first_line!r}")
        self.port = int(match.group(1))

    def stop(self) -> None:
        """Asks the server to end, and kills it when it has not ended after a while longer than it may take to stop
        its runs, each with the longest grace period a run has."""
        if self.proc is None or self.proc.poll() is not None:
            return
        self.pids.append(self.proc.pid)
        os.killpg(self.proc.pid, signal.SIGTERM)
        try:
            self.proc.wait(timeout=STOPPING)
        except subprocess.TimeoutExpired:
            os.killpg(self.proc.pid, signal.SIGKILL)
            self.proc.wait()

    def restart(self) -> None:
        self.stop()
        self.start()

    def url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.port}{path}"

    def request(
        self,
        method: str,
        path: str,
        body: object = None,
        *,
        host: object = None,
        write_header: bool = True,
        headers: Mapping[str, str] | None = None,
    ) -> Response:
        """Sends one request with the headers given besides its own; host replaces the Host header, NO_HOST leaves it
        out."""
        data = b"" if body is None else json.dumps(body).encode()
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            if host is not NO_HOST:
                conn.putheader("Host", f"127.0.0.1:{self.port}" if host is None else str(host))
            if write_header:
                conn.putheader("X-Coduck", "1")
            for name, value in (headers or {}).items():
                conn.putheader(name, value)
            if body is not None:
                conn.putheader("Content-Type", "application/json")
            conn.putheader("Content-Length", str(len(data)))
            conn.endheaders(data)
            resp = conn.getresponse()
            return answered(method, resp.status, resp.read(), dict(resp.getheaders()))
        finally:
            conn.close()

    def get(self, path: str, **kwargs) -> Response:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, body: object = None, **kwargs) -> Response:
        return self.request("POST", path, {} if body is None else body, **kwargs)

    def put(self, path: str, body: object, **kwargs) -> Response:
        return self.request("PUT", path, body, **kwargs)

    def delete(self, path: str, **kwargs) -> Response:
        return self.request("DELETE", path, **kwargs)

    @staticmethod
    def anchor(path: str | None, side: str, lines: tuple[int, int] | None, commit: str | None = None, blob: str | None = None) -> dict:
        """An anchor as the API takes it, by the commit given or by the blob of the text given, rule 353; a path of
        None anchors on the description, and lines of None on the file as a whole, rule 122."""
        if (commit is None) == (blob is None):
            raise ValueError("an anchor names a commit or a blob, one of the two")
        at = {"commit": commit} if blob is None else {"blob": blob}
        anchor = {"side": side, **at} if lines is None else {"side": side, "startLine": lines[0], "endLine": lines[1], **at}
        return anchor if path is None else {"path": path, **anchor}

    @staticmethod
    def at(review: str, number: int | None = None) -> str:
        """The path of the API's routes of a review: at(name) for a review of the state repository, as from 1.0.0, the
        name percent-encoded as one segment of the path, its slashes as %2F, rule 347; at(repo, number) for review number of a
        registered repo, as before, until the tests that address a review so are converted. A first argument that is
        no review name, as a repo's, names review 1 of that repo."""
        if number is None and is_review_name(review):
            return f"/api/reviews/{urllib.parse.quote(review, safe=':@')}"
        return f"/api/reviews/{review}/{1 if number is None else number}"

    @staticmethod
    def split(review: str, args: tuple) -> tuple[str, tuple]:
        """The path of a review's routes and the arguments that follow the review: a number after a repo's name is
        the review's, and anything else follows a review's name."""
        if args and type(args[0]) is int:
            return Server.at(review, args[0]), args[1:]
        return Server.at(review), args

    def reviews(self) -> dict:
        resp = self.get("/api/reviews")
        assert resp.status == 200, resp.body
        return resp.json

    def review(self, review: str, number: int | None = None) -> dict:
        """The view of one review: review(name), or review(repo, number) as before reviews had names."""
        resp = self.get(self.at(review, number))
        assert resp.status == 200, resp.body
        return resp.json

    def entry(self, name: str) -> dict:
        """The one entry of the listing that names the review."""
        found = [r for r in self.reviews()["reviews"] if r.get("name") == name]
        assert len(found) == 1, f"the listing holds {len(found)} entries of {name}"
        return found[0]

    def thread(self, review: str, *args) -> dict:
        """One thread of a review: thread(name, thread), or thread(repo, number, thread)."""
        path, (thread,) = self.split(review, args)
        resp = self.get(path)
        assert resp.status == 200, resp.body
        found = [t for t in resp.json["threads"] if t["id"] == thread]
        assert len(found) == 1, f"thread {thread} is not in {path}"
        return found[0]

    def drafts(self, review: str, number: int | None = None) -> list[dict]:
        return self.review(review, number)["drafts"]

    def act(self, review: str, *args, **fields) -> Response:
        """One action on a review: act(name, mode, kind, ...), or act(repo, number, mode, kind, ...)."""
        path, (mode, kind) = self.split(review, args)
        return self.post(f"{path}/actions", {"mode": mode, "kind": kind, **fields})

    def act_ok(self, review: str, *args, **fields) -> Response:
        """Runs an arrange step that must succeed."""
        return self.act(review, *args, **fields).expect_ok()

    def new_thread(self, review: str, number: int | None = None, *, path: str | None, side: str, lines: tuple[int, int] | None, commit: str | None = None, blob: str | None = None, body: str) -> str:
        """Starts a thread in direct mode, on lines or, with lines of None, on a file as a whole, its anchor by the
        commit or the blob given, and returns its id: new_thread(name, ...), or new_thread(repo, number, ...)."""
        at = self.at(review, number)
        self.post(f"{at}/actions", {"mode": "direct", "kind": "thread", "anchor": self.anchor(path, side, lines, commit, blob), "body": body}).expect_ok()
        resp = self.get(at)
        assert resp.status == 200, resp.body
        found = [t["id"] for t in resp.json["threads"] if any(e.get("type") == "message" and e.get("body") == body for e in t["events"])]
        assert len(found) == 1, f"no single thread holds {body!r}"
        return found[0]

    def comments(self, folder: str, name: str) -> dict:
        """The comments on the issue or the project of the name, folder issues or projects, as the server answers
        them."""
        resp = self.get(f"/api/{folder}/{name}/comments")
        assert resp.status == 200, resp.body
        return resp.json

    def comment(self, folder: str, name: str, kind: str, **fields) -> Response:
        """Posts one action on the comments of the issue or the project: a thread, a reply, resolve or reopen."""
        return self.post(f"/api/{folder}/{name}/comments", {"kind": kind, **fields})

    @staticmethod
    def span(lines: tuple[int, int], commit: str | None = None, blob: str | None = None) -> dict:
        """The anchor of a comment on lines of an issue's or a project's file as the route takes it, by the commit of
        main given or by the blob of the file's text given, rule 353."""
        if (commit is None) == (blob is None):
            raise ValueError("an anchor names a commit or a blob, one of the two")
        return {"startLine": lines[0], "endLine": lines[1], **({"commit": commit} if blob is None else {"blob": blob})}

    def new_comment(self, folder: str, name: str, body: str, *, lines: tuple[int, int] | None = None, commit: str | None = None, blob: str | None = None, **fields) -> str:
        """Starts a thread on the issue or the project, on lines of its file when lines are given, its anchor by the
        commit or the blob given (span), or when the fields hold an anchor, and returns its id."""
        if lines is None and (commit, blob) != (None, None):
            raise ValueError("a commit or a blob names the text of lines, and no lines are given")
        anchor = {} if lines is None else {"anchor": self.span(lines, commit, blob)}
        return self.comment(folder, name, "thread", body=body, **anchor, **fields).expect_ok().json["thread"]

    def changes(self, changes: list, **kwargs) -> Response:
        """Posts one change of many things, the changes given in their order, made as one commit or not at all."""
        return self.post("/api/changes", {"changes": changes}, **kwargs)

    def post_all(self, review: str, *args, summary: str | None = None, needs_input: bool = False) -> Response:
        """Post all with a verdict and maybe a summary: post_all(name, verdict[, summary]), or post_all(repo, number,
        verdict[, summary]). An approval sends what the view of the review gives as the page does, rule 481, read just
        before it; where the view cannot be read it sends none, so that the route answers as it would."""
        path, (verdict, *rest) = self.split(review, args)
        summary = rest[0] if rest else summary
        view = self.get(path) if verdict == "approve" else None
        shown = showed_of(view.json) if view is not None and view.status == 200 else None
        return self.posted(path, verdict, summary, needs_input, shown)

    def approve(self, review: str, shown: Mapping[str, object] | None, *, summary: str | None = None) -> Response:
        """Post all with the verdict approve sending as showed exactly the values given, or no showed at all where
        they are None, as a page loaded before 1.5.0 sends it: approve(name, shown), rules 370 and 373."""
        return self.posted(self.at(review), "approve", summary, False, shown)

    def posted(self, path: str, verdict: str, summary: str | None, needs_input: bool, shown: Mapping[str, object] | None) -> Response:
        body: dict = {"verdict": verdict}
        if summary is not None:
            body["summary"] = summary
        if needs_input:
            body["needsInput"] = True
        if shown is not None:
            body["showed"] = dict(shown)
        return self.post(f"{path}/post", body)

    def done(self, review: str, number: int | None = None) -> Response:
        """Done: done(name), or done(repo, number)."""
        return self.post(f"{self.at(review, number)}/done", {})

    def product(self, name: str, value: str) -> Response:
        """Changes the product of the review, rule 118."""
        return self.put(f"/api/reviews/{name}/product", {"value": value})

    def labels(self, name: str, add: list[str] | None = None, remove: list[str] | None = None) -> Response:
        """Adds labels to the review, or takes them out, rule 119."""
        return self.post(f"/api/reviews/{name}/labels", {"add": add} if remove is None else {"remove": remove})

    def tree(self, name: str, query: str = "") -> Response:
        """One level of the tree of the review's head, rule 129, the query given as it stands after the ?, so that a
        malformed one can be sent as it is."""
        return self.get(f"/api/reviews/{name}/tree" + (f"?{query}" if query else ""))

    def views(self) -> Response:
        """The views of Issues the reviewer pinned, rule 144."""
        return self.get("/api/pins/views")

    def settled(self, timeout: float = 30) -> None:
        """Waits until the pusher has nothing left to record, rule 388: where a remote is set, no push goes or is
        due, every ref a push sends stands at its copy, and the holder of the one lock that set the copies has let it
        go, its mark and the signal written; so that a test that compares the state folder or its refs before and
        after reads them at rest. Writes nothing."""
        folder = Path(environment(self.env)["XDG_STATE_HOME"]) / "coduck"
        store = folder / statefixtures.FOLDER
        deadline = time.monotonic() + timeout
        while True:
            view = self.get("/api/remote").json
            if view["url"] is None:
                return
            record = gitfixtures.refs(store, (statefixtures.MAIN, "refs/coduck/"))
            copies = {"refs/" + ref.removeprefix("refs/fetched/"): sha for ref, sha in gitfixtures.refs(store, "refs/fetched/").items()}
            if not view["pending"] and {ref: copies.get(ref) for ref in record} == record:
                break
            assert time.monotonic() < deadline, f"the pusher had a push left to record after {timeout} seconds: {view}"
            time.sleep(0.05)
        lock = folder / "write.lock"
        if lock.exists():
            with lock.open("rb") as held:
                fcntl.flock(held, fcntl.LOCK_EX)


RIVAL_GIT = """#!{python}
import os
import subprocess
import sys

args = sys.argv[1:]
if "update-ref" in args and not os.path.exists({marker!r}):
    open({marker!r}, "x").close()
    state = os.path.join(os.environ["XDG_STATE_HOME"], "coduck")
    home = os.environ["XDG_STATE_HOME"]
    if os.path.isdir(os.path.join(state, {repository!r})):
        os.makedirs({own!r})
        for name in os.listdir(state):
            if name != "write.lock" and not name.startswith("actions.log"):
                os.symlink(os.path.join(state, name), os.path.join({own!r}, name))
        home = os.path.dirname({own!r})
    count = int(os.environ.get("GIT_CONFIG_COUNT", "0"))
    rival_name = {{"GIT_CONFIG_COUNT": str(count + 1), f"GIT_CONFIG_KEY_{{count}}": "coduck.cliuser", f"GIT_CONFIG_VALUE_{{count}}": "rival-agent"}}
    env = dict(os.environ, PATH={path!r}, XDG_STATE_HOME=home, **rival_name)
    subprocess.run([{python!r}, "-m", "coduck", *{rival!r}], cwd={cwd!r}, env=env, stdin=subprocess.DEVNULL, check=True)
os.execv({git!r}, [{git!r}, *args])
"""


def rival_git(tmp_path: Path, cwd: Path, *rival: object) -> tuple[dict[str, str], Path]:
    """A PATH whose git lets a rival coduck command run with the real git just before the first ref update. Where the
    state repository exists, the rival moves its refs as a hand does, rule 382: the writer it interrupts holds the
    one lock, so the rival reads and writes every file of the state folder through a folder of its own that holds its
    own lock and log of actions. Before the state repository exists, it is a second process that makes it."""
    real = next(Path(folder) / "git" for folder in os.environ["PATH"].split(os.pathsep) if (Path(folder) / "git").is_file())
    marker = tmp_path / "rival-ran"
    folder = tmp_path / "rival-bin"
    folder.mkdir()
    wrapper = folder / "git"
    wrapper.write_text(
        RIVAL_GIT.format(
            python=sys.executable,
            marker=str(marker),
            path=os.environ["PATH"],
            rival=[str(arg) for arg in rival],
            cwd=str(cwd),
            git=str(real),
            own=str(tmp_path / "rival-state" / "coduck"),
            repository=statefixtures.FOLDER,
        )
    )
    wrapper.chmod(0o755)
    return {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}, marker


@pytest.fixture
def start_server(tmp_path: Path):
    """Starts a server with environment overrides, and the command line given in place of `coduck server run -p 0`;
    every server it starts is stopped after the test."""
    servers: list[Server] = []

    def start(env: dict[str, str | None] | None = None, argv: list[str] | None = None) -> Server:
        server = Server(tmp_path / f"server-{len(servers) + 1}", env, argv)
        servers.append(server)
        server.start()
        return server

    yield start
    for server in servers:
        server.stop()
    left_behind(tmp_path, [pid for server in servers for pid in server.pids])


def left_behind(folder: Path, servers: list[int]) -> None:
    """Ends what a test's servers and their runs left, as when a test failed before a run ended: every process whose
    working folder is in the test's folder, with its process group unless that is the tests' own, and the scopes the
    servers made for their runs."""
    own = os.getpgid(0)
    for pid in system.working_in(folder):
        if pid != os.getpid():
            try:
                group = os.getpgid(pid)
                os.killpg(group, signal.SIGKILL) if group != own else os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
    systemctl = shutil.which("systemctl")
    if systemctl and servers and "XDG_RUNTIME_DIR" in USER_MANAGER:
        units = [f"coduck-run-{pid}-*" for pid in servers]
        for action in (["kill", "-s", "SIGKILL"], ["reset-failed"]):
            subprocess.run([systemctl, "-" * 2 + "user", *action, *units], env=os.environ | USER_MANAGER, capture_output=True, timeout=30, check=False)


@pytest.fixture
def server(start_server) -> Server:
    return start_server()


@pytest.fixture
def large_store(isolated: Isolation) -> dict[str, str]:
    """A store of the size of a real one, generated the same each time, as the one commit on main of the test's own
    state repository."""
    files = statefixtures.large_store()
    statefixtures.seed(isolated, files)
    return files


@pytest.fixture
def repos_names_server(start_server, tmp_path: Path):
    """Starts a server whose environment names no web user, so that the web user's name comes from the state
    repository's own configuration, and else from a global user.name that no repo of the tests uses, which lets it
    start."""

    def start() -> Server:
        user = tmp_path / "server-user.gitconfig"
        user.write_text("[user]\n\tname = Global Name\n")
        return start_server({"GIT_CONFIG_GLOBAL": str(user)} | git_config({CLIUSER: AGENT}))

    return start
