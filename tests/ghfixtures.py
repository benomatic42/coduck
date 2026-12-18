"""The stand-in for gh of the tests of coduck gh pr checkout, rule 455, and of coduck gh pr watch, rule 529: an
executable gh in a folder of the test, a Python script beside a scenario file, which notes each start with its
arguments, its folder, the variables of gh in its environment and what it could read of its standard input as a line
of JSON in a log beside it; refuses an option that gh pr checkout does not take, as gh does, and prints gh's help for
its -h; answers pr checkout and pr view of the branch from the scenario by running git alone on the test's folders,
and pr list and pr view of a pull request by its number from files it reads at each start, so that a test changes
them while a watch waits; and ends with 64 for anything else. Beside it: a folder that holds a link to git and
nothing else, so that the PATH of a command under test leads to no other gh, nor to anything but git; and the child
Python in which a test of the wait runs the command.

For gh api the stand-in runs tests/ghapi.py by its path, the stand-in for GitHub, rule 697, which answers the
requests the GitHub sync sends and no other from what it keeps in github.json beside the stand-in. GitHub is the
side of the test of it: it makes repositories, issues, comments and GitHub Projects there, changes them as a
colleague does, reads what the stand-in holds and the requests that came, and has a request refused or the command
killed at one. After every test, each request that came is one the GitHub sync may send, rules 686, 687 and 697,
and none is a start of gh api that the stand-in could not take or a request it failed on.
syncing gives the child Python in which a test runs a command of the GitHub sync with no pause after a write.

The one test file besides gitfixtures.py where long options may appear, and only in the arguments of gh and git.
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import sys
from collections.abc import Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path

import ghapi

# What the stand-in ends with for anything it does not answer, as a program ends on a wrong use.
UNKNOWN = 64
# The fields of a pull request that coduck pr checkout asks gh pr view for, rule 451.
FIELDS = ("url", "title", "body", "baseRefName", "headRefOid")
# The option of gh pr checkout that puts the pull request into a new worktree at the path it takes, and the one of
# gh pr view that asks for fields as JSON.
WORKTREE = "--worktree"
JSON = "--json"
# The option of gh pr checkout that checks the pull request's head out with a detached HEAD, making no branch.
DETACH = "--detach"
DOUBLE = "-" * 2
# The options gh pr checkout takes, by their long names and their letters, and those of them that take a value; gh
# refuses any other before it does anything, ending with FLAG_ERROR.
CHECKOUT_NAMES = ("branch", "detach", "force", "help", "recurse-submodules", "repo", "worktree")
CHECKOUT_VALUED_NAMES = ("branch", "repo", "worktree")
CHECKOUT_LETTERS = ("R", "b", "f", "h")
CHECKOUT_VALUED_LETTERS = ("R", "b")
FLAG_ERROR = 1
# What gh pr checkout prints on standard output for its -h, ending with 0.
CHECKOUT_HELP = "Check out a pull request in git\n\nUSAGE\n  gh pr checkout [<number> | <url> | <branch>] [flags]\n"
# The child Python of a test of the wait, rule 529: the command as cli.main runs it, with one second between two looks.
WATCHING = "import sys\nfrom coduck import cli, gh\ngh.LOOK_SECONDS = 1\nsys.exit(cli.main(sys.argv[1:]))\n"
# The child Python of a test of the GitHub sync: the command as cli.main runs it, with no pause after a write to
# GitHub and no wait before a create in doubt is looked up.
SYNCING = "import sys\nfrom coduck import cli, syncrun\nsyncrun.WRITE_PAUSE = 0\nsyncrun.DOUBT_SECONDS = 0\n{settings}sys.exit(cli.main(sys.argv[1:]))\n"
# The login the stand-in for GitHub runs as, and the scopes it says gh has.
LOGIN = ghapi.LOGIN
SCOPES = ghapi.SCOPES
# The file of the stand-in for GitHub, which the stand-in for gh runs by its path.
API = Path(__file__).with_name("ghapi.py")
# The requests that take something away which the GitHub sync may send, rule 686: a label of an issue, and
# assignees of one.
REMOVALS = re.compile(r"repos/[^/]+/[^/]+/issues/[0-9]+/(labels/[^/]+|assignees)")

# The stand-in runs Python without its site, so that it starts fast and imports nothing of the tests' packages.
STANDIN = """#!{python} -sS
import json
import os
import select
import subprocess
import sys


def unread():
    try:
        ready = select.select([0], [], [], 0)[0]
        return os.read(0, 65536).decode(errors="replace") if ready else None
    except (OSError, ValueError):
        return None


args = sys.argv[1:]
named = {{name: value for name, value in os.environ.items() if name.startswith(("GH_", "GITHUB_"))}}
with open({log!r}, "a") as log:
    log.write(json.dumps({{"args": args, "cwd": os.getcwd(), "env": named, "stdin": None if args[:1] == ["api"] else unread()}}) + "\\n")
if args[:1] == ["api"]:
    import runpy

    sys.argv = [{api!r}, {folder!r}, *args[1:]]
    runpy.run_path({api!r}, run_name="__main__")
    sys.exit({unknown})
with open({scenario!r}) as kept:
    scenario = json.load(kept)


def git(*given):
    done = subprocess.run([{git!r}, *given], stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if done.returncode != 0:
        sys.stderr.write(done.stderr)
        sys.exit(done.returncode)


def worktree(given):
    for at, arg in enumerate(given):
        if arg == {worktree!r} and at + 1 < len(given):
            return given[at + 1]
        if arg.startswith({worktree!r} + "="):
            return arg.partition("=")[2]
    return None


def fields(given):
    if len(given) == 2 and given[0] == {json_option!r}:
        return given[1].split(",")
    if len(given) == 1 and given[0].startswith({json_option!r} + "="):
        return given[0].partition("=")[2].split(",")
    return None


def wanted(given):
    for at, arg in enumerate(given):
        if arg == {json_option!r} and at + 1 < len(given):
            return given[at + 1].split(",")
        if arg.startswith({json_option!r} + "="):
            return arg.partition("=")[2].split(",")
    return None


def refused_option(given):
    at = 0
    while at < len(given):
        arg, at = given[at], at + 1
        if arg == {double!r}:
            return None
        if arg.startswith({double!r}):
            name = arg[2:].partition("=")[0]
            if name not in {names!r}:
                return "unknown flag: " + {double!r} + name
            at += name in {valued_names!r} and "=" not in arg
        elif arg.startswith("-") and arg != "-":
            for place, letter in enumerate(arg[1:], 2):
                if letter not in {letters!r}:
                    return "unknown shorthand flag: " + repr(letter) + " in " + arg
                if letter in {valued_letters!r}:
                    at += place == len(arg)
                    break
    return None


def helped(given):
    before = given[: given.index({double!r})] if {double!r} in given else given
    return "-h" in before or {double!r} + "help" in before


def cut(answer, asked):
    if isinstance(answer, dict):
        return {{key: value for key, value in answer.items() if key in asked}}
    if isinstance(answer, list):
        return [cut(one, asked) if isinstance(one, dict) else one for one in answer]
    return answer


def reply(path, asked):
    if asked is None or not os.path.exists(path):
        return
    with open(path) as kept:
        given = json.load(kept)
    if given["code"] == 0:
        answer = given["answer"]
        sys.stdout.write(answer if isinstance(answer, str) else json.dumps(cut(answer, asked)) + "\\n")
    sys.stderr.write(given["words"])
    sys.exit(given["code"])


if args[:2] == ["pr", "checkout"]:
    wrong = refused_option(args[2:])
    if wrong is not None:
        sys.stderr.write(wrong + "\\n")
        sys.exit({flag_error})
    if helped(args[2:]):
        sys.stdout.write({checkout_help!r})
        sys.exit(0)
checkout, view = scenario["checkout"], scenario["view"]
if args[:2] == ["pr", "checkout"] and checkout is not None:
    if checkout["code"] != 0:
        sys.stderr.write(checkout["words"])
        sys.exit(checkout["code"])
    branch, path = checkout["branch"], worktree(args[2:])
    detached = {detach!r} in args[2:]
    made = [{detach!r}] if detached else ["-b", branch]
    if path is None:
        git("checkout", "-q", *made, checkout["commit"])
    else:
        git("worktree", "add", "-q", *made, path, checkout["commit"])
    if detached:
        sys.exit(0)
    for key in ("remote", "merge"):
        if checkout[key] is not None:
            git("config", "branch." + branch + "." + key, checkout[key])
    sys.stderr.write("Switched to a new branch '" + branch + "'\\n")
    sys.exit(0)
asked = fields(args[2:]) if args[:2] == ["pr", "view"] else None
if asked is not None and view is not None:
    if view["code"] == 0:
        pull = view["pull"]
        print(json.dumps({{key: value for key, value in pull.items() if key in asked}} if isinstance(pull, dict) else pull))
    sys.stderr.write(view["words"])
    sys.exit(view["code"])
if args[:2] == ["pr", "list"]:
    reply({listed!r}, wanted(args[2:]))
if args[:2] == ["pr", "view"] and args[2:3] and args[2].isdigit():
    reply(os.path.join({folder!r}, "view-" + args[2] + ".json"), wanted(args[3:]))
sys.stderr.write("the stand-in for gh does not know: " + " ".join(args) + "\\n")
sys.exit({unknown})
"""


@dataclass(frozen=True)
class Checkout:
    """What the stand-in's gh pr checkout does: it makes the branch at the commit, in the folder it runs in, or in a new
    worktree at the path that the option worktree among its arguments gives, sets the branch's remote and merge where
    they are given, as gh sets the branch's upstream, and says that it switched; with the option detach among its
    arguments it checks the commit out with a detached HEAD instead, making no branch and saying nothing; with a code
    other than 0 it does nothing but write the words, and ends with the code."""

    branch: str
    commit: str
    remote: str | None = None
    merge: str | None = None
    code: int = 0
    words: str = ""


@dataclass(frozen=True)
class View:
    """What the stand-in's gh pr view answers when it is asked for fields as JSON: with code 0, the fields asked of the
    pull request where it is a JSON object, or else the pull request as it is; with another code nothing on standard
    output; the words on standard error either way; and then it ends with the code."""

    pull: object
    code: int = 0
    words: str = ""


@dataclass(frozen=True)
class Reply:
    """What the stand-in's pr list, or its pr view of a pull request by its number, answers when it is asked for
    fields as JSON: with code 0, the JSON of the answer, each pull request in it cut to the fields asked, or a string
    as it is, which need be no JSON; with another code nothing on standard output; the words on standard error either
    way; and then it ends with the code."""

    answer: object
    code: int = 0
    words: str = ""


@dataclass(frozen=True)
class Start:
    """One start of the stand-in: the arguments gh was given, the folder it ran in, resolved, the variables of its
    environment whose names start with GH_ or GITHUB_, and what it read of its standard input without waiting, None
    where reading would have waited or there was none to read."""

    args: list[str]
    cwd: Path
    env: dict[str, str] = field(default_factory=dict)
    stdin: str | None = None


def real_git() -> str:
    """The git of the tests' own PATH, which the stand-in runs by its full path."""
    found = shutil.which("git")
    assert found is not None, "the tests need git on their PATH"
    return str(Path(found).resolve())


def only_git(folder: Path) -> Path:
    """A folder that holds a link to git and nothing else, the PATH of a command that must find no gh; answers it."""
    folder.mkdir(parents=True)
    (folder / "git").symlink_to(real_git())
    return folder


@dataclass(frozen=True)
class Gh:
    """The stand-in in its folder, and the folder that holds git alone, which follows it on the PATH."""

    folder: Path
    git_folder: Path

    @property
    def program(self) -> Path:
        return self.folder / "gh"

    @property
    def scenario(self) -> Path:
        return self.folder / "scenario.json"

    @property
    def log(self) -> Path:
        return self.folder / "starts.jsonl"

    def env(self) -> dict[str, str]:
        """The environment overrides of a command under test: a PATH of the stand-in first, then git alone."""
        return {"PATH": f"{self.folder}{os.pathsep}{self.git_folder}"}

    def play(self, checkout: Checkout | None = None, view: View | None = None) -> None:
        """Gives the stand-in the scenario it answers from: pr checkout and pr view, each answered by nothing where it
        is None, so that it ends as it does for anything it does not know."""
        self.scenario.write_text(json.dumps({"checkout": None if checkout is None else asdict(checkout), "view": None if view is None else asdict(view)}))

    @property
    def listed(self) -> Path:
        return self.folder / "list.json"

    def viewed(self, number: int) -> Path:
        return self.folder / f"view-{number}.json"

    def lists(self, reply: Reply) -> None:
        """Gives what the stand-in's pr list answers from its next start on, for any repository and branch."""
        written(self.listed, reply)

    def views(self, number: int, reply: Reply) -> None:
        """Gives what the stand-in's pr view of the pull request of the number answers from its next start on."""
        written(self.viewed(number), reply)

    def starts(self) -> list[Start]:
        """Every start of the stand-in, in the order they came."""
        if not self.log.exists():
            return []
        return [Start(found["args"], Path(found["cwd"]).resolve(), found.get("env", {}), found.get("stdin")) for found in map(json.loads, self.log.read_text().splitlines())]


def written(path: Path, reply: Reply) -> None:
    """Writes the reply whole in one step, since a watch may start gh while a test changes what it answers."""
    staged = path.with_name(f"{path.name}.new")
    staged.write_text(json.dumps(asdict(reply)))
    staged.replace(path)


def stand_in(folder: Path, checkout: Checkout | None = None, view: View | None = None) -> Gh:
    """Writes the stand-in for gh into the folder, which it makes, beside its scenario, and a folder that holds git
    alone beside it; answers the two."""
    folder.mkdir(parents=True)
    made = Gh(folder, only_git(folder.with_name(f"{folder.name}-git")))
    made.play(checkout, view)
    made.program.write_text(
        STANDIN.format(
            python=sys.executable,
            log=str(made.log),
            scenario=str(made.scenario),
            git=real_git(),
            worktree=WORKTREE,
            json_option=JSON,
            detach=DETACH,
            unknown=UNKNOWN,
            double=DOUBLE,
            names=CHECKOUT_NAMES,
            valued_names=CHECKOUT_VALUED_NAMES,
            letters=CHECKOUT_LETTERS,
            valued_letters=CHECKOUT_VALUED_LETTERS,
            flag_error=FLAG_ERROR,
            checkout_help=CHECKOUT_HELP,
            listed=str(made.listed),
            folder=str(made.folder),
            api=str(API),
        )
    )
    made.program.chmod(0o755)
    return made


def watching(*args: object) -> list[str]:
    """The command line of the child Python in which a test of the wait runs coduck with the arguments given, looking
    every second, rule 529."""
    return [sys.executable, "-c", WATCHING, *map(str, args)]


def pull_request(number: int, title: str, body: str, base: str, head: str, branch: str, repository: str = "https://example.test/coduck") -> dict:
    """A pull request of the repository given, by default the product's on example.test, as gh pr view gives its
    fields, with some that coduck does not ask for."""
    return {"number": number, "url": f"{repository}/pull/{number}", "title": title, "body": body, "baseRefName": base, "headRefOid": head, "headRefName": branch, "state": "OPEN"}


def asked_fields(args: list[str]) -> list[str] | None:
    """The fields a start of gh pr view with the option json alone asks for, None for any other start."""
    if args[:2] != ["pr", "view"]:
        return None
    given = args[2:]
    if len(given) == 2 and given[0] == JSON:
        return given[1].split(",")
    if len(given) == 1 and given[0].startswith(f"{JSON}="):
        return given[0].partition("=")[2].split(",")
    return None


def syncing(*args: object, **constants: float | None) -> list[str]:
    """The command line of the child Python in which a test of the GitHub sync runs coduck with the arguments given:
    no pause after a write to GitHub, no wait before a create in doubt is looked up, and the constants of
    coduck.syncrun given set first, as the seconds between two polls of a watch."""
    settings = "".join(f"syncrun.{name} = {value!r}\n" for name, value in constants.items())
    return [sys.executable, "-c", SYNCING.format(settings=settings), *map(str, args)]


@dataclass(frozen=True)
class Request:
    """One request the stand-in for GitHub answered: its method, its path without the query, the query, the headers
    with their names in lower case, the JSON of its body, what the stand-in took it for (`op`, unknown for a request
    the GitHub sync does not send), the address of the issue it names, the status answered, 0 for no answer, when
    the stand-in answered it, by the clock of the machine, and under `failed` why it got no answer from GitHub:
    the stand-in failed on it with that error, or it is no request as the GitHub sync starts gh api for one, its
    method then empty and its path the arguments of the start."""

    method: str
    path: str
    query: dict[str, str]
    headers: dict[str, str]
    body: object
    op: str
    address: str | None
    status: int
    at: float
    failed: str | None = None


# Every GitHub a test made and that was not checked yet, for the check after the test.
MADE: list[GitHub] = []


class GitHub:
    """The side of the test of the stand-in for GitHub in the folder of a stand-in for gh: what GitHub holds there,
    made and changed through the functions of tests/ghapi.py under its lock, so that a test may change it while a
    command runs."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        # A test that sends a request the GitHub sync may not send, to see it refused, says so here.
        self.on_purpose = False
        folder.mkdir(parents=True, exist_ok=True)
        with self.changing():
            pass
        MADE.append(self)

    @contextmanager
    def changing(self) -> Generator[dict]:
        """What the stand-in holds, read under its lock and written back as the block left it."""
        with ghapi.held(str(self.folder)):
            hub = ghapi.load(str(self.folder))
            yield hub
            ghapi.save(str(self.folder), hub)

    def account(self, login: str = LOGIN, scopes: str | None = SCOPES) -> None:
        """The login gh runs as and the scopes its answers name, none for a login whose answers name no scopes."""
        with self.changing() as hub:
            hub["login"], hub["scopes"] = login, scopes

    def clock(self, when: str) -> None:
        """Sets the stand-in's clock, which moves on from there and never runs behind the machine's."""
        with self.changing() as hub:
            hub["clock"] = int(ghapi.seconds(when))

    def repo(self, name: str, statuses: bool | Sequence[str] = True, private: bool = True, permission: str = "admin", labels_created: bool = True, assignable: Sequence[str] = (LOGIN,), milestones: Sequence[str] = ()) -> None:
        """A repository: with the eight issue statuses, none, or those named; with the right of the login on it,
        read, triage, write, maintain or admin; whether a label that it has in no case is created on first use;
        the logins that can be assigned, each as its account spells it; and its milestones by their titles,
        numbered from 1."""
        with self.changing() as hub:
            ghapi.make_repo(hub, name, statuses, private, permission, labels_created, assignable, milestones)

    def issue(self, repo: str, title: str, body: str = "", status: str | None = None, state: str = "open", labels: Sequence[str] = (), assignees: Sequence[str] = (), milestone: str | None = None, author: str = LOGIN) -> str:
        """An issue as someone made it on GitHub; answers its address. In a repository with issue statuses it is in
        Backlog, in the issue status named, or in none for an empty name; state is open, closed, or closed with
        its reason after a colon, as closed:not_planned. Its labels are the repository's, rule 814: a name that
        the repository has in another case is that label, and one it has in no case is made as it is spelled; an
        assignee who can be assigned is named as the repository spells the login."""
        with self.changing() as hub:
            return ghapi.make_issue(hub, repo, title, body, status, state, labels, assignees, milestone, author)

    def pull_request(self, repo: str, title: str = "A pull request") -> str:
        """A pull request, which the lists of the repository's issues hold as one; answers its address."""
        with self.changing() as hub:
            return ghapi.make_issue(hub, repo, title, pull_request=True)

    def edit(self, address: str, **changes: object) -> None:
        """Changes an issue as a colleague does, which moves its update time and its tag: `status` by the name of an
        issue status, or None for none; `state` as issue takes it; `labels` and `assignees` as issue takes them;
        `title`, `body` and `milestone`, its title, as given; and `created_at` and `updated_at` as GitHub writes a
        time, for an issue made or last changed long ago, whose update time then stays as given."""
        with self.changing() as hub:
            ghapi.edit_issue(hub, address, changes)

    def comment(self, address: str, body: str, by: str = LOGIN) -> int:
        """A comment on the issue by the login; answers its id."""
        with self.changing() as hub:
            return ghapi.add_comment(hub, address, body, by)["id"]

    def edit_comment(self, number: int, body: str) -> None:
        with self.changing() as hub:
            ghapi.edit_comment(hub, number, body)

    def delete_comment(self, number: int) -> None:
        with self.changing() as hub:
            ghapi.delete_comment(hub, number)

    def transfer(self, address: str, repo: str, raw: bool = False) -> str:
        """Moves the issue to another repository; answers its new address. A read of the old address by its number
        then answers the issue at its new place, as gh gives it after following GitHub, or with raw the 301 itself."""
        with self.changing() as hub:
            return ghapi.transfer(hub, address, repo, raw)

    def delete(self, address: str) -> None:
        """Deletes the issue: a read by its number answers 410, and no list and no GitHub Project holds it."""
        with self.changing() as hub:
            ghapi.delete_issue(hub, address)

    def hide(self, repo: str) -> None:
        """Takes the repository out of reach of the login: every request under it is answered 404."""
        with self.changing() as hub:
            hub["repos"][repo]["hidden"] = True

    def add_status(self, repo: str, name: str, category: str) -> str:
        """One more issue status of the repository; answers its node id."""
        with self.changing() as hub:
            return ghapi.add_status(hub, repo, name, category)

    def rename_status(self, repo: str, name: str, to: str) -> None:
        with self.changing() as hub:
            ghapi.status_named(hub["repos"][repo], name)["name"] = to

    def project(self, spec: str, title: str, can_update: bool = True) -> str:
        """A GitHub Project, named as a sync config names one; answers its node id."""
        with self.changing() as hub:
            return ghapi.make_project(hub, spec, title, can_update)

    def item(self, spec: str, address: str, archived: bool = False) -> str:
        """An item of the GitHub Project for the issue or the pull request at the address; answers its id."""
        with self.changing() as hub:
            return ghapi.make_item(hub, spec, address, archived)

    def draft(self, spec: str) -> str:
        """A draft among the items of the GitHub Project; answers its id."""
        with self.changing() as hub:
            return ghapi.make_item(hub, spec, None, False)

    def redacted(self, spec: str) -> str:
        """A redacted item among the items of the GitHub Project, as GitHub gives an item whose content the login
        may not read: its type says so and it has no content; answers its id."""
        with self.changing() as hub:
            return ghapi.make_item(hub, spec, None, False, redacted=True)

    def state_of(self, address: str) -> dict:
        """The issue as the stand-in holds it, with its issue status by its name under `status`, its labels and
        assignees sorted, and its comments."""
        with self.changing() as hub:
            issue = copy.deepcopy(hub["issues"][address])
            named = {one["id"]: one["name"] for one in hub["repos"][issue["repo"]]["statuses"]}
        return issue | {"status": named.get(issue["status"]), "labels": sorted(issue["labels"]), "assignees": sorted(issue["assignees"])}

    def items_of(self, spec: str) -> list[dict]:
        """The items of the GitHub Project as the stand-in holds them, archived ones too."""
        with self.changing() as hub:
            return copy.deepcopy(hub["projects"][spec]["items"])

    def holds(self) -> dict:
        """Everything a write can change: the repositories, the issues and the GitHub Projects, without the clock
        and the count of the requests left, which every request moves."""
        with self.changing() as hub:
            return copy.deepcopy({key: hub[key] for key in ("repos", "issues", "projects")})

    def requests(self) -> list[Request]:
        """Every request the stand-in answered, in the order they came."""
        with ghapi.held(str(self.folder)):
            return [Request(**found) for found in ghapi.noted(str(self.folder))]

    def remaining(self) -> int:
        """How many requests GitHub says are left in the hour."""
        with self.changing() as hub:
            return hub["remaining"]

    def refuse(self, match: str | Mapping[str, object], status: int, body: object, times: int = 1) -> None:
        """Has the next requests that fit answered with the status and the body, a text standing for a message, and
        nothing changed: a request fits by what the stand-in takes it for, as `update`, or by every field of a
        Request that the mapping names, a `body` there by each of its fields that the mapping names. A status of 0
        is a gh that could not reach GitHub: it prints no answer."""
        rule = {"match": matching(match), "status": status, "body": {"message": body} if isinstance(body, str) and status else body, "times": times}
        with self.changing() as hub:
            hub["refusals"].append(rule)

    def cut(self, match: str | Mapping[str, object], when: str) -> None:
        """Has the stand-in kill the command that sent the next request that fits, with SIGKILL: before, so that the
        request never reached GitHub, or after GitHub took it and before the command read the answer."""
        assert when in ("before", "after")
        with self.changing() as hub:
            hub["cuts"].append({"match": matching(match), "when": when, "times": 1})

    def lag(self, count: int) -> None:
        """From now on, a new issue is missing from the next count lists of its repository."""
        with self.changing() as hub:
            hub["lag"] = count

    def unsent(self) -> list[str]:
        """Rules 686, 687 and 697: each request that came and that the GitHub sync may not send, with why."""
        return [f"{one.method or 'gh api'} {one.path}: {why}" for one in self.requests() if (why := forbidden(one)) is not None]


def matching(match: str | Mapping[str, object]) -> dict:
    return {"op": match} if isinstance(match, str) else dict(match)


def forbidden(request: Request) -> str | None:
    """Why the GitHub sync may not send a request, None where it may: it is none of the requests it sends, rule 697,
    as gh api starts or as GitHub takes them; it deletes something other than a label or assignees of an issue,
    rule 686; or it asks GraphQL to delete an item, an issue or a comment, or to transfer an issue, rules 686 and
    687. A request the stand-in failed on is none either: nothing answered it as GitHub would."""
    if request.failed is not None:
        return request.failed if request.method == "" else f"the stand-in for GitHub failed on it: {request.failed}"
    if request.op == "unknown":
        return "it is none of the requests the GitHub sync sends"
    if request.method == "DELETE" and REMOVALS.fullmatch(request.path) is None:
        return "it deletes something other than a label or assignees of an issue"
    asked = request.body.get("query", "") if request.path == "graphql" and isinstance(request.body, dict) else ""
    named = [word for word in ghapi.FORBIDDEN if word in str(asked)]
    return f"it asks GraphQL for {named[0]}" if named else None


def checked() -> None:
    """After a test: every request that came to a stand-in for GitHub the test made is one the GitHub sync may send,
    but where the test said it sends another on purpose."""
    made, MADE[:] = list(MADE), []
    found = [line for github in made if not github.on_purpose and github.folder.is_dir() for line in github.unsent()]
    assert found == [], "the stand-in for GitHub got requests the GitHub sync may not send"
