"""Rules 780 to 782: the sync attributes assignees and milestone of the GitHub sync.

An assignee is carried as the text it is, in both directions. In CoDuck the reviewer's name stands for the login
that username names, or for the login gh runs as where the sync config leaves username out, and a row of
sync.value_mappings.assignees maps another name; a folder of files has no such name, and username does nothing
there. Two sync configs of one state repository that sync assignees name one login for the reviewer's name. A
milestone keeps its title on both sides, unless a row maps it. GitHub refuses a whole write that names a login it
cannot assign or a milestone the repository lacks, so the sync sends neither: it asks, once in a sync run for each
login of a repository, whether the login can be assigned, and once for each repository which milestones it has. A
value GitHub cannot take stays local, the sync log names it once, and again only after it changed, and the sync run
after GitHub can take it sends it. The sync creates no milestone. Only a value the sync would send stays local: a
login or a milestone that GitHub holds already is read as any other, so what GitHub does with it arrives, and a
milestone that stays local leaves the sync base of its pair as it was, so a change that GitHub made meanwhile is a
conflict. A pair with no sync base keeps such a milestone back as well, and it is a conflict there only once the
repository has it.

GitHub is the stand-in of tests/ghapi.py behind the stand-in for gh of tests/ghfixtures.py, and no test reaches
GitHub."""

from __future__ import annotations

import json
import signal
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

import entryfixtures as ef
import ghapi
import ghfixtures as gh
import ghsyncfixtures as gs
import gitfixtures as g
import statefixtures as sf
from coduck import common, issues, syncconfig, syncdb, syncstores, tasks
from conftest import REVIEWER, Result, environment

PRODUCT, REPO = gs.PRODUCT, gs.REPO
OTHER_REPO = "acme/notes"
LOGIN = gh.LOGIN
NAME = "work"
AGENT = common.Writer("diff-session", common.AGENT)
MILESTONE = "1.8.0"
WITH_MILESTONE = {"1-fold-accents": sf.issue("Fold accents", product=PRODUCT, state="todo", milestone=MILESTONE, assignees=["ada"])}
# What the stand-in takes the two requests for that ask what GitHub can take, and the writes that carry an assignee
# or a milestone.
ASKED = ("assignable", "milestones")
CARRY = ("create", "update", "add-assignees", "remove-assignees")
# The step of the sync log that names a local value which GitHub cannot take.
STAYS = "stays-local"
# A command that makes two sync runs of one sync config with the same sides, as coduck gh sync watch makes many: the
# report of the first goes to standard error.
TWICE = """import sys
from coduck import cli, syncdb, syncrun
syncrun.WRITE_PAUSE = 0
syncrun.DOUBT_SECONDS = 0
def twice(name, asked, json_out, out):
    row, config = syncrun.at_home(name)
    with syncdb.lock(False):
        sides = syncrun.sides_of(name, row, config)
        syncrun.Run(sides, asked, json_out, sys.stderr).go()
        return syncrun.Run(sides, asked, json_out, out).go()
syncrun.run = twice
sys.exit(cli.main(sys.argv[1:]))
"""
# A command that prints the open items of the plan of a sync run, which coduck gh sync plan does not print: each as
# its kind, its local issue and its sync attribute.
LEFT_BY_PLAN = """import json, sys
from coduck import syncrun
plan, _ = syncrun.plan_of(sys.argv[1])
print(json.dumps([[item["kind"], item["local"], item["attribute"]] for item in plan.open_items]))
"""


@pytest.fixture
def sync(tmp_path: Path) -> gs.Sync:
    return gs.started(tmp_path)


def config(repo: str = REPO, username: str | None = None, more: str = "") -> str:
    """The smallest sync config for issues in CoDuck, with the login that the reviewer's name stands for where one
    is given, and after it the tables given."""
    named = "" if username is None else f'username = "{username}"\n'
    return gs.coduck_config(repo=repo, more=named + more)


def registered() -> dict[str, bool]:
    """Every sync config the database of the test holds, by its name, with whether it is retired."""
    return {row["name"]: bool(row["retired"]) for row in syncdb.Db().configs()}


def issue(title: str, state: str = "todo", text: str | None = None, **fields: str | Sequence[str] | None) -> str:
    """The file of an issue of the product of the tests."""
    return sf.issue(title, product=PRODUCT, state=state, text=text, **fields)


def started(sync: gs.Sync, isolated, files: dict[str, str], text: str | None = None) -> Path:
    """A state repository with the issues given, and the smallest sync config of its product and the repository of
    the tests, or the one given, registered; answers the state repository. The test makes the repository first."""
    store = gs.seeded(isolated, files)
    sync.registered(NAME, config() if text is None else text)
    return store


def report(sync: gs.Sync, cwd: Path, status: int = 0) -> dict:
    """One sync run that writes without asking, which must end with the status; answers its report."""
    ran = sync.run(cwd, "gh", "sync", "run", "-j", "-y", NAME)
    assert ran.status == status, (ran.status, ran.out, ran.err)
    return json.loads(ran.out)


def left_by_plan(sync: gs.Sync, cwd: Path) -> list[tuple[str, str, str | None]]:
    """The open items that the plan of a sync run holds, each as its kind, its local issue and its sync attribute."""
    done = subprocess.run([sys.executable, "-c", LEFT_BY_PLAN, NAME], cwd=cwd, env=environment({**sync.stand_in.env()}), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)
    assert (done.returncode, done.stderr) == (0, ""), (done.returncode, done.stderr)
    return [(kind, local, attribute) for kind, local, attribute in json.loads(done.stdout)]


def listed_by_plan(sync: gs.Sync, cwd: Path) -> tuple[list[tuple[str, str, str | None]], list[str]]:
    """The open items that coduck gh sync plan lists: those of plan -j, as `left_by_plan` gives those of a plan, and
    the lines that plan prints for them, from the line that counts them on."""
    ran, printed = (sync.run(cwd, "gh", "sync", "plan", *options, NAME) for options in (("-j",), ()))
    assert (ran.status, ran.err, printed.status, printed.err) == (0, "", 0, ""), (ran.err, printed.err)
    lines = printed.out.splitlines()
    counted = next((at for at, line in enumerate(lines) if line.startswith("A sync run would leave ")), len(lines))
    return [(one["kind"], one["local"], one["attribute"]) for one in json.loads(ran.out)["open_items"]], lines[counted:]


def left_by_run(found: dict) -> list[tuple[str, str, str | None]]:
    """The open items that the report of a sync run holds, as `left_by_plan` gives those of a plan."""
    return [(one["kind"], one["local"], one["attribute"]) for one in found["open_items"]]


def writes_of_plan(sync: gs.Sync, cwd: Path) -> list[tuple[str, str, object, object]]:
    """The writes that coduck gh sync plan shows, each as its local issue, its sync attribute and the value before
    and after."""
    ran = sync.run(cwd, "gh", "sync", "plan", "-j", NAME)
    assert (ran.status, ran.err) == (0, ""), (ran.status, ran.err)
    return [(step["local"], step["attribute"], step["from"], step["to"]) for step in json.loads(ran.out)["steps"] if step["step"] in ("write-github", "write-local")]


def edited(store: Path, name: str, text: str) -> None:
    """Changes the file of a local issue as a person does, by a commit on main of the state repository."""
    sf.hand_commit(store, {f"issues/{name}.md": text}, when=None)


def header_of(text: str) -> tuple[list[str], str | None]:
    """The assignees, sorted, and the milestone that the header of the file of an issue holds."""
    header = tasks.parse_header(text)
    people, milestone = header.get("assignees"), header.get("milestone")
    return sorted([] if people is None or people.items is None else people.items), None if milestone is None else milestone.value


def held(store: Path, name: str) -> tuple[list[str], str | None]:
    """The assignees, sorted, and the milestone of a local issue of the state repository."""
    return header_of(sf.file_at(store, f"issues/{name}.md"))


def on_github(sync: gs.Sync, address: str) -> tuple[list[str], str | None]:
    """The assignees, sorted, and the milestone, by its title, of an issue on GitHub."""
    found = sync.github.state_of(address)
    return found["assignees"], found["milestone"]


def local_of(store: Path, address: str) -> str:
    """The name of the local issue whose twin field names the issue on GitHub."""
    return next(path.removeprefix("issues/").removesuffix(".md") for path, text in sf.files_at(store).items() if path.startswith("issues/") and f"twin: {address}\n" in text)


def sent(sync: gs.Sync, *ops: str, since: int = 0) -> list[tuple[str, Any]]:
    """The requests that came to the stand-in after the first `since` and that it took for one of the kinds given,
    each as that kind and its body, or for a request without one the last part of its path."""
    return [(one.op, one.path.rpartition("/")[2] if one.body is None else one.body) for one in sync.github.requests()[since:] if one.op in ops]


def refused(sync: gs.Sync) -> list[tuple[str, int]]:
    """The requests that the stand-in refused, but for the answer that a login cannot be assigned, which is what
    the sync asked for."""
    return [(one.op, one.status) for one in sync.github.requests() if one.status >= 400 and one.op != "assignable"]


def staying() -> list[tuple[str, str, str, object]]:
    """The entries of the sync log that name a local value which GitHub cannot take: the local issue, its twin, the
    sync attribute and the values that stay local."""
    return [(entry["local"], entry["github"], entry["attribute"], entry["before"]) for entry in syncdb.Db().log(NAME) if entry["step"] == STAYS]


def log_lines(sync: gs.Sync, cwd: Path) -> list[str]:
    """The lines coduck gh sync log prints for the entries that name a value which stays local, each without its
    time, its sync run and the number of its step."""
    ran = sync.run(cwd, "gh", "sync", "log", NAME)
    assert (ran.status, ran.err) == (0, "")
    return [line.partition(f"  {STAYS}  ")[2] for line in ran.out.splitlines() if f"  {STAYS}  " in line]


# What the sync needs of CoDuck: a change that takes the milestone of an issue away.


def test_a_change_takes_the_milestone_of_an_issue_away(isolated):
    """Rule 782: a milestone that is taken away on GitHub is taken away locally, so the change that sets the
    milestone of an issue takes None, as the one of the twin does. It writes the file without the field in a commit
    named remove milestone of issue NAME, writes nothing where the issue holds none, and is refused where the issue
    holds another milestone than the one it was made over."""
    where = ef.offline(isolated, gs.state_files(gs.ISSUES | WITH_MILESTONE))
    first = sf.head(where)
    file = sf.file_at(where, "issues/1-fold-accents.md")

    taken = issues.set_value(AGENT, "issue", "1-fold-accents", "milestone", None, over=MILESTONE)
    again = issues.set_value(AGENT, "issue", "1-fold-accents", "milestone", None)
    issues.set_value(AGENT, "issue", "2-sort-by-date", "milestone", "1.9.0")
    with pytest.raises(issues.Stale):
        issues.set_value(AGENT, "issue", "2-sort-by-date", "milestone", None, over=MILESTONE)

    assert (taken["value"], again["value"], again["version"]) == (None, None, taken["version"])
    assert [ef.subject(where, sha) for sha in ef.after(where, sf.MAIN, first)] == ["remove milestone of issue 1-fold-accents", "set milestone of issue 2-sort-by-date to 1.9.0"]
    assert sf.file_at(where, "issues/1-fold-accents.md") == file.replace(f"milestone: {MILESTONE}\n", "")
    assert "milestone: 1.9.0\n" in sf.file_at(where, "issues/2-sort-by-date.md")


def test_no_route_takes_the_milestone_of_an_issue_away(server, isolated):
    """Rule 782: the change that takes a milestone away is the sync's alone: the route that sets the milestone of
    an issue takes a text and refuses null, as before, and so does the route of many changes."""
    sf.seed(isolated, gs.state_files(gs.ISSUES | WITH_MILESTONE))
    where = sf.state_path(isolated)
    before = sf.main(where)

    single = server.put("/api/issues/1-fold-accents/milestone", {"value": None})
    many = server.changes([{"kind": "issue", "name": "1-fold-accents", "set": "milestone", "value": None}])

    assert (single.status, single.json) == (400, {"error": "a change of the milestone of an issue takes its value, text"})
    assert (many.status, many.json) == (400, {"error": "issue 1-fold-accents: a change of the milestone of an issue takes its value, text", "change": 0})
    assert sf.main(where) == before


def test_the_store_of_coduck_takes_a_milestone_away_over_the_one_the_sync_read(isolated):
    """Rule 782: the store of CoDuck writes a milestone that is None by that change, as gh-sync, over the milestone
    the sync read, and answers None; where the issue holds another milestone by then the write is skipped."""
    where = ef.offline(isolated, gs.state_files(gs.ISSUES | WITH_MILESTONE))
    first = sf.head(where)
    store = syncstores.store_of(syncconfig.checked(syncconfig.parsed(config()), Path.home()), "default")
    store.read()

    answer = store.write("1-fold-accents", "milestone", MILESTONE, None)
    made = ef.after(where, sf.MAIN, first)
    issues.set_value(AGENT, "issue", "1-fold-accents", "milestone", "1.9.0")
    with pytest.raises(syncstores.Skipped):
        store.write("1-fold-accents", "milestone", MILESTONE, None)

    assert answer is None
    assert [(ef.subject(where, sha), g.commit_info(where, sha).author_name) for sha in made] == [("remove milestone of issue 1-fold-accents", syncstores.WRITER)]
    assert "milestone: 1.9.0\n" in sf.file_at(where, "issues/1-fold-accents.md")


# Rule 780 at registration: the reviewer's name stands for one login in every sync config of a state repository.


def test_two_sync_configs_of_one_state_repository_name_one_login_for_the_reviewers_name(sync, isolated, tmp_path):
    """Rule 780: in CoDuck the reviewer's name stands for the login that username names, or for the login gh runs
    as. Two sync configs of one state repository share its issues, so a second one that syncs assignees is refused
    where it names another login for that name than the first, by its username or by leaving it out, with the two
    logins, and nothing is registered. One that names the same login is registered, and so is one that names
    another and does not sync assignees, one that takes the place of the first, and one once the first is
    retired."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.repo(OTHER_REPO)
    sync.registered("work", config(username="ada"))
    differing = sync.written("differing", config(repo=OTHER_REPO, username="grace"))

    another = sync.run(tmp_path, "gh", "sync", "new", "differing", differing)
    left_out = sync.run(tmp_path, "gh", "sync", "new", "plain", sync.written("plain", config(repo=OTHER_REPO)))
    same = sync.run(tmp_path, "gh", "sync", "new", "same", sync.written("same", config(repo=OTHER_REPO, username="ada")))
    unsynced = sync.run(tmp_path, "gh", "sync", "new", "unsynced", sync.written("unsynced", config(repo=OTHER_REPO, username="grace", more='\n[sync]\nexcluded_fields = ["assignees"]\n')))
    refused = registered()
    replacing = sync.run(tmp_path, "gh", "sync", "new", "-r", "same", "replacing", sync.written("replacing", config(repo=OTHER_REPO, username="ada")))
    retired = [sync.run(tmp_path, "gh", "sync", "retire", name) for name in ("work", "replacing")]
    alone = sync.run(tmp_path, "gh", "sync", "new", "differing", differing)

    words = "coduck: the sync config work is of the same local issue store and maps a value differently: assignees: the reviewer's name {} stands for the login {} on GitHub, and for {} in the other sync config; two sync configs of one local issue store map every value alike\n"
    assert sf.outcome(another) == (1, "", words.format(f'"{REVIEWER}"', '"grace"', '"ada"'))
    assert sf.outcome(left_out) == (1, "", words.format(f'"{REVIEWER}"', f'"{LOGIN}"', '"ada"'))
    assert [(ran.status, ran.err) for ran in (same, unsynced, replacing, *retired, alone)] == [(0, "")] * 6
    assert refused == {"work": False, "same": False, "unsynced": False}
    assert registered() == {"work": True, "same": True, "unsynced": False, "replacing": True, "differing": False}


def test_two_sync_configs_that_leave_username_out_both_stand_for_the_login_of_gh(sync, isolated, tmp_path):
    """Rule 780: where both sync configs leave username out, the reviewer's name stands for the login gh runs as in
    both, and where one names that login it is the same login too. A sync config for files has no reviewer's name,
    so its username is compared with nothing."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.repo(OTHER_REPO)
    folder = tmp_path / "issues"
    folder.mkdir()
    sync.registered("work", config())

    plain = sync.run(tmp_path, "gh", "sync", "new", "plain", sync.written("plain", config(repo=OTHER_REPO)))
    named = sync.run(tmp_path, "gh", "sync", "new", "named", sync.written("named", config(repo=OTHER_REPO, username=LOGIN)))
    files = [sync.run(tmp_path, "gh", "sync", "new", name, sync.written(name, gs.files_config(folder, repo=OTHER_REPO, more=f'username = "{login}"\n'))) for name, login in (("notes", "ada"), ("more", "grace"))]

    assert [(ran.status, ran.err) for ran in (plain, named, *files)] == [(0, "")] * 4
    assert registered() == dict.fromkeys(("work", "plain", "named", "notes", "more"), False)


def test_a_row_that_maps_the_reviewers_name_takes_it_out_of_the_login_it_stood_for(sync, isolated, tmp_path):
    """Rule 780: a row of sync.value_mappings.assignees that names the reviewer's name takes it over, so the login
    of the sync config then has no local name, where under a sync config with another login it keeps its own. The
    two map that login differently, and the second is refused."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.repo(OTHER_REPO)
    row = f'\n[[sync.value_mappings.assignees]]\nlocal = "{REVIEWER}"\ngithub = "carol"\n'
    sync.registered("work", config(username="ada", more=row))

    refused = sync.run(tmp_path, "gh", "sync", "new", "differing", sync.written("differing", config(repo=OTHER_REPO, username="grace", more=row)))
    same = sync.run(tmp_path, "gh", "sync", "new", "same", sync.written("same", config(repo=OTHER_REPO, username="ada", more=row)))

    assert (refused.status, refused.out) == (1, "")
    assert 'assignees: the login "ada" on GitHub maps to "ada" locally, and to no value in the other sync config' in refused.err
    assert (same.status, same.err, registered()) == (0, "", {"work": False, "same": False})



# Rule 780: assignees and milestone are synced, with username and the rows.

ROWS = """
[[sync.value_mappings.assignees]]
local = "Grace Hopper"
github = "grace"

[[sync.value_mappings.milestone]]
local = "First release"
github = "1.0"
"""


def test_the_reviewers_name_stands_for_the_login_of_gh_and_another_name_is_copied_as_it_is(sync, isolated, tmp_path):
    """Rule 780, with no rows and no username: a local issue assigned to the reviewer gets a twin assigned to the
    login gh runs as, and an issue on GitHub assigned to that login gets a local issue assigned to the reviewer.
    Another name is copied as the text it is, in both directions. In a pair, an assignee that one side took away is
    taken away on the other, and one that it added is added there, each sent as that one addition or removal."""
    sync.github.repo(REPO, assignable=(LOGIN, "ada"))
    mine = sync.github.issue(REPO, "Search is slow", assignees=(LOGIN,))
    shared = sync.github.issue(REPO, "Export to PDF", assignees=("ada", LOGIN))
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", assignees=[REVIEWER, "ada"]), "2-sort-by-date": issue("Sort by date", assignees=["ada"])})
    first, second = f"{REPO}#3", f"{REPO}#4"

    report(sync, tmp_path)
    arrived = (held(store, local_of(store, mine)), held(store, local_of(store, shared)))
    created = sent(sync, "create")
    before = len(sync.github.requests())
    edited(store, "1-fold-accents", issue("Fold accents", assignees=["ada"], twin=first))
    sync.github.edit(second, assignees=["ada", LOGIN])
    found = report(sync, tmp_path)

    assert [(body["title"], body["assignees"]) for _, body in created] == [("Fold accents", ["ada", LOGIN]), ("Sort by date", ["ada"])]
    assert arrived == (([REVIEWER], None), ([REVIEWER, "ada"], None))
    assert (on_github(sync, first), held(store, "2-sort-by-date")) == ((["ada"], None), ([REVIEWER, "ada"], None))
    assert sent(sync, *CARRY, since=before) == [("remove-assignees", {"assignees": [LOGIN]})]
    assert found["pushed"] == [{"local": "1-fold-accents", "github": first, "attribute": "assignees", "from": ["ada", LOGIN], "to": ["ada"]}]
    assert found["pulled"] == [{"local": "2-sort-by-date", "github": second, "attribute": "assignees", "from": ["ada"], "to": [REVIEWER, "ada"]}]
    assert (refused(sync), staying()) == ([], [])


def test_with_username_the_reviewers_name_stands_for_that_login(sync, isolated, tmp_path):
    """Rule 780: where the sync config names username, the reviewer's name stands for that login, and the login gh
    runs as is a name as any other."""
    sync.github.repo(REPO, assignable=(LOGIN, "ada"))
    hers = sync.github.issue(REPO, "Search is slow", assignees=("ada",))
    own = sync.github.issue(REPO, "Export to PDF", assignees=(LOGIN,))
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", assignees=[REVIEWER])}, config(username="ada"))

    report(sync, tmp_path)

    assert on_github(sync, f"{REPO}#3") == (["ada"], None)
    assert (held(store, local_of(store, hers)), held(store, local_of(store, own))) == (([REVIEWER], None), ([LOGIN], None))
    assert refused(sync) == []


def test_a_row_maps_a_local_name_to_a_login_and_a_local_milestone_to_another_title(sync, isolated, tmp_path):
    """Rule 780: a row of sync.value_mappings.assignees maps a local name to a login, and a row of
    sync.value_mappings.milestone a local milestone to the title of another milestone, in both directions: the twin
    is created with the login and with the number of the milestone of that title, also where the repository has a
    milestone of the local title, and an issue on GitHub that holds them arrives with the local values."""
    sync.github.repo(REPO, assignable=(LOGIN, "grace"), milestones=("First release", "1.0"))
    arriving = sync.github.issue(REPO, "Search is slow", assignees=("grace",), milestone="1.0")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", assignees=["Grace Hopper"], milestone="First release")}, config(more=ROWS))

    report(sync, tmp_path)

    assert sent(sync, "create") == [("create", {"title": "Fold accents", "body": "", "labels": [], "assignees": ["grace"], "milestone": 2})]
    assert on_github(sync, f"{REPO}#2") == (["grace"], "1.0")
    assert held(store, local_of(store, arriving)) == (["Grace Hopper"], "First release")
    assert (refused(sync), staying()) == ([], [])


def test_an_assignee_of_a_file_is_copied_as_the_text_it_is_and_username_does_nothing_there(sync, isolated, tmp_path):
    """Rule 780: a folder of files has no reviewer's name. An assignee of a file is the login of that text, also
    where the text is the reviewer's name in CoDuck, and an issue on GitHub arrives assigned to the logins it has,
    the one gh runs as and the one username names among them. A milestone keeps its title."""
    folder = tmp_path / "issues"
    folder.mkdir()
    (folder / "1-fold.md").write_text(sf.thing([("state", "todo"), ("assignees", [REVIEWER, "ada"]), ("milestone", MILESTONE)], "Fold accents", None))
    sync.github.repo(REPO, assignable=(LOGIN, "ada", REVIEWER), milestones=(MILESTONE,))
    sync.github.issue(REPO, "Search is slow", assignees=(LOGIN, "ada"), milestone=MILESTONE)
    sync.registered(NAME, gs.files_config(folder, more='username = "ada"\n'))

    report(sync, tmp_path)

    assert on_github(sync, f"{REPO}#2") == ([REVIEWER, "ada"], MILESTONE)
    assert header_of((folder / "1-search-is-slow.md").read_text()) == (["ada", LOGIN], MILESTONE)
    assert (refused(sync), sf.main(sf.state_path(isolated))) == ([], None)


def test_the_filter_of_both_sides_reads_the_reviewers_name_as_the_login_it_stands_for(sync, isolated, tmp_path):
    """Rule 780: the filter of both sides is written with local values. Where it names the reviewer's name among
    the assignees, a local issue passes that is assigned to the reviewer, and an issue on GitHub that is assigned
    to the login that name stands for; the issues of others get no counterpart."""
    sync.github.repo(REPO, assignable=(LOGIN, "ada"))
    mine = sync.github.issue(REPO, "Search is slow", assignees=(LOGIN,))
    sync.github.issue(REPO, "Export to PDF", assignees=("ada",))
    files = {"1-fold-accents": issue("Fold accents", assignees=[REVIEWER]), "2-sort-by-date": issue("Sort by date", assignees=["ada"])}
    store = started(sync, isolated, files, config(more=f'\n[sync.filters]\nassignees = {{ any = ["{REVIEWER}"] }}\n'))

    found = report(sync, tmp_path)

    assert found["created"] == {"local": [{"local": "3-search-is-slow", "github": mine, "where": PRODUCT}], "github": [{"local": "1-fold-accents", "github": f"{REPO}#3", "where": REPO}]}
    assert sorted(path for path in sf.files_at(store) if path.startswith("issues/")) == ["issues/1-fold-accents.md", "issues/2-sort-by-date.md", "issues/3-search-is-slow.md"]
    assert (sorted(sync.github.holds()["issues"]), "twin:" in sf.file_at(store, "issues/2-sort-by-date.md")) == ([f"{REPO}#{number}" for number in (1, 2, 3)], False)
    assert refused(sync) == []


def test_the_local_filter_and_the_github_filter_name_the_values_of_their_own_side(sync, isolated, tmp_path):
    """Rule 780: the local filter names a milestone and assignees as the local issues hold them, and the GitHub
    filter as the issues on GitHub hold them: with a local filter on a milestone only the local issues of that
    milestone get a twin, and with a GitHub filter on a login only the issues assigned to it get a local issue."""
    sync.github.repo(REPO, assignable=(LOGIN, "ada"), milestones=(MILESTONE,))
    mine = sync.github.issue(REPO, "Search is slow", assignees=(LOGIN,))
    sync.github.issue(REPO, "Export to PDF", assignees=("ada",))
    filters = f'\n[product.github.filters]\nassignees = {{ any = ["{LOGIN}"] }}\n\n[product.coduck.filters]\nmilestone = ["{MILESTONE}"]\n'
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", milestone=MILESTONE), "2-sort-by-date": issue("Sort by date", milestone="1.9.0")}, config(more=filters))

    found = report(sync, tmp_path)

    assert found["created"] == {"local": [{"local": "3-search-is-slow", "github": mine, "where": PRODUCT}], "github": [{"local": "1-fold-accents", "github": f"{REPO}#3", "where": REPO}]}
    assert (on_github(sync, f"{REPO}#3"), held(store, "3-search-is-slow")) == (([], MILESTONE), ([REVIEWER], None))
    assert (sorted(sync.github.holds()["issues"]), "twin:" in sf.file_at(store, "issues/2-sort-by-date.md")) == ([f"{REPO}#{number}" for number in (1, 2, 3)], False)
    assert refused(sync) == []


# Rule 781: the sync asks whether a login can be assigned before it sends it, and one that cannot stays local.


def test_a_login_that_cannot_be_assigned_is_asked_about_first_stays_local_and_is_named_once(sync, isolated, tmp_path):
    """Rule 781: before the sync sends a login it asks GitHub whether that login can be assigned to the issues of
    the repository, before a create and before an add of assignees alike. An assignee that cannot be assigned has
    no counterpart there: the twin is created without it, an add of assignees leaves it out, it stays in the local
    issue, and the sync log names it once, in the sync run that first finds it and not in the next, and again once
    the local issue holds another name that cannot be assigned. GitHub refuses no request. Once the login can be
    assigned, the next sync run assigns it."""
    sync.github.repo(REPO, assignable=(LOGIN, "ada"))
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", assignees=[REVIEWER, "bob"]), "2-sort-by-date": issue("Sort by date")})
    first, second = f"{REPO}#1", f"{REPO}#2"
    mark = len(sync.github.requests())

    report(sync, tmp_path)
    asked_then_created = sent(sync, "assignable", "create", since=mark)
    edited(store, "2-sort-by-date", issue("Sort by date", assignees=["ada", "carol"], twin=second))
    mark = len(sync.github.requests())
    report(sync, tmp_path)
    named = staying()
    asked_then_added = sent(sync, "assignable", "add-assignees", since=mark)
    mark = len(sync.github.requests())
    quiet = report(sync, tmp_path)
    left = (staying(), sent(sync, *CARRY, since=mark), sorted(sent(sync, "assignable", since=mark)), quiet["status"])
    edited(store, "1-fold-accents", issue("Fold accents", assignees=[REVIEWER, "dave"], twin=first))
    report(sync, tmp_path)
    changed = staying()[len(named) :]
    with sync.github.changing() as hub:
        hub["repos"][REPO]["assignable"].append("dave")
    mark = len(sync.github.requests())
    later = report(sync, tmp_path)

    assert asked_then_created == [
        ("assignable", LOGIN),
        ("assignable", "bob"),
        ("create", {"title": "Fold accents", "body": "", "labels": [], "assignees": [LOGIN]}),
        ("create", {"title": "Sort by date", "body": "", "labels": [], "assignees": []}),
    ]
    assert (sorted(asked_then_added[:-1]), asked_then_added[-1]) == ([("assignable", "ada"), ("assignable", "bob"), ("assignable", "carol"), ("assignable", LOGIN)], ("add-assignees", {"assignees": ["ada"]}))
    assert named == [("1-fold-accents", first, "assignees", ["bob"]), ("2-sort-by-date", second, "assignees", ["carol"])]
    assert left == (named, [], [("assignable", "ada"), ("assignable", "bob"), ("assignable", "carol"), ("assignable", LOGIN)], 0)
    assert changed == [("1-fold-accents", first, "assignees", ["dave"])]
    assert (held(store, "1-fold-accents"), held(store, "2-sort-by-date"), on_github(sync, second)) == (([REVIEWER, "dave"], None), (["ada", "carol"], None), (["ada"], None))
    assert (sent(sync, *CARRY, since=mark), on_github(sync, first), staying()) == ([("add-assignees", {"assignees": ["dave"]})], (["dave", LOGIN], None), named + changed)
    assert later["pushed"] == [{"local": "1-fold-accents", "github": first, "attribute": "assignees", "from": [LOGIN], "to": ["dave", LOGIN]}]
    assert refused(sync) == []


def test_a_login_that_github_holds_and_cannot_assign_is_read_as_any_other(sync, isolated, tmp_path):
    """Rule 781: only a login the sync would send is kept back. An issue on GitHub can hold a login that cannot be
    assigned any more, and that login still means the same as the local name: a pair whose two sides hold it is
    equal, so the sync run that finds the pair writes nothing and names nothing, and once the login is taken away
    on GitHub it is taken away locally, with no add sent."""
    sync.github.repo(REPO)
    twin = sync.github.issue(REPO, "Search is slow", status="Todo", assignees=("bob",))
    store = started(sync, isolated, {"1-search-is-slow": issue("Search is slow", assignees=["bob"], twin=twin)})

    found = report(sync, tmp_path)
    first = (found["pushed"], found["pulled"], found["conflicts"], staying(), held(store, "1-search-is-slow"), on_github(sync, twin))
    sync.github.edit(twin, assignees=[])
    taken = report(sync, tmp_path)

    assert first == ([], [], [], [], (["bob"], None), (["bob"], None))
    assert taken["pulled"] == [{"local": "1-search-is-slow", "github": twin, "attribute": "assignees", "from": ["bob"], "to": []}]
    assert (held(store, "1-search-is-slow"), on_github(sync, twin), staying()) == (([], None), ([], None), [])
    assert (sent(sync, *CARRY), refused(sync)) == ([], [])


def test_the_sync_log_prints_what_stays_local_in_words_of_its_own(sync, isolated, tmp_path):
    """Rules 781 and 782: the entry that names what stays local holds the values in `from` and null in `to`, and
    coduck gh sync log prints it as values that stay local, not as a change to none."""
    sync.github.repo(REPO)
    started(sync, isolated, {"1-fold-accents": issue("Fold accents", assignees=["bob", "carol"], milestone="2.0"), "2-sort-by-date": issue("Sort by date", assignees=["bob"])})
    first, second = f"{REPO}#1", f"{REPO}#2"

    report(sync, tmp_path)
    as_json = json.loads(sync.run(tmp_path, "gh", "sync", "log", "-j", NAME).out)["entries"]

    assert log_lines(sync, tmp_path) == [
        f"done  1-fold-accents  {first}  assignees: bob, carol stay local",
        f"done  1-fold-accents  {first}  milestone: 2.0 stays local",
        f"done  2-sort-by-date  {second}  assignees: bob stays local",
    ]
    assert [(one["attribute"], one["from"], one["to"]) for one in as_json if one["step"] == STAYS] == [("assignees", ["bob", "carol"], None), ("milestone", "2.0", None), ("assignees", ["bob"], None)]


def test_the_report_of_a_sync_run_names_what_stays_local(sync, isolated, tmp_path):
    """Rule 638, with 781 and 782: a sync run reports a value that stays local, once. Its report holds, in
    `stays_local`, each entry stays-local that this sync run wrote, with the local issue, its twin, the sync
    attribute and the values, the assignees and a milestone alike, and the text of the report a line `stays local`
    for each. A sync run that wrote no such entry names none, so the next one is silent until a value changed. What
    stays local is no open item and no failure, and the sync run ends with 0."""
    sync.github.repo(REPO)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", assignees=["bob", "carol"], milestone="2.0"), "2-sort-by-date": issue("Sort by date", assignees=["bob"])})
    first, second = f"{REPO}#1", f"{REPO}#2"

    found = report(sync, tmp_path)
    quiet = report(sync, tmp_path)
    edited(store, "2-sort-by-date", issue("Sort by date", assignees=["dave", "erin"], milestone="2.1", twin=second))
    said = sync.run(tmp_path, "gh", "sync", "run", "-y", NAME)

    assert found["stays_local"] == [
        {"local": "1-fold-accents", "github": first, "attribute": "assignees", "value": ["bob", "carol"]},
        {"local": "1-fold-accents", "github": first, "attribute": "milestone", "value": "2.0"},
        {"local": "2-sort-by-date", "github": second, "attribute": "assignees", "value": ["bob"]},
    ]
    assert (found["status"], found["open_items"], found["failures"], found["conflicts"]) == (0, [], [], [])
    assert (quiet["stays_local"], quiet["status"]) == ([], 0)
    assert sf.outcome(said) == (
        0,
        f"sync run 3 of {NAME}\n  stays local        2-sort-by-date  {second}  assignees: dave, erin\n  stays local        2-sort-by-date  {second}  milestone: 2.1\nfolder: {found['folder']}\nNothing is left.\n",
        "",
    )
    assert [one for one in staying() if one[0] == "2-sort-by-date"] == [("2-sort-by-date", second, "assignees", ["bob"]), ("2-sort-by-date", second, "assignees", ["dave", "erin"]), ("2-sort-by-date", second, "milestone", "2.1")]


def test_a_twin_in_another_repository_is_asked_about_in_its_own_repository(sync, isolated, tmp_path):
    """Rules 781 and 782: what GitHub can take is asked of the repository a twin is in. A login that can be
    assigned and a milestone that exists in the repository of the sync config, and not in the repository of a
    twin elsewhere, are written to the twins of the first and stay local for the twin in the other."""
    sync.github.repo(REPO, assignable=(LOGIN, "ada"), milestones=(MILESTONE,))
    sync.github.repo(OTHER_REPO)
    elsewhere = sync.github.issue(OTHER_REPO, "Sort by date", status="Todo")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date", twin=elsewhere)})
    report(sync, tmp_path)
    here = f"{REPO}#1"
    edited(store, "1-fold-accents", issue("Fold accents", assignees=["ada"], milestone=MILESTONE, twin=here))
    edited(store, "2-sort-by-date", issue("Sort by date", assignees=["ada"], milestone=MILESTONE, twin=elsewhere))
    mark = len(sync.github.requests())

    report(sync, tmp_path)

    assert (on_github(sync, here), on_github(sync, elsewhere)) == ((["ada"], MILESTONE), ([], None))
    assert staying() == [("2-sort-by-date", elsewhere, "assignees", ["ada"]), ("2-sort-by-date", elsewhere, "milestone", MILESTONE)]
    assert sorted(one.path for one in sync.github.requests()[mark:] if one.op in ASKED) == [f"repos/{repo}/{asked}" for repo in (OTHER_REPO, REPO) for asked in ("assignees/ada", "milestones")]
    assert (held(store, "2-sort-by-date"), refused(sync)) == ((["ada"], MILESTONE), [])


def test_a_create_that_was_cut_off_is_finished_without_the_login_that_cannot_be_assigned(sync, isolated, tmp_path):
    """Rule 781: the sync run that finishes a create which an earlier one began asks as well before it writes: the
    twin that GitHub made keeps the assignees it was created with, and the one that cannot be assigned stays local
    and is named, with no add sent for it."""
    sync.github.repo(REPO)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", assignees=[REVIEWER, "bob"])})
    twin = f"{REPO}#1"
    sync.github.cut("create", "after")

    killed = sync.run(tmp_path, "gh", "sync", "run", "-y", NAME)
    found = report(sync, tmp_path)

    assert killed.status == -signal.SIGKILL
    assert (on_github(sync, twin), held(store, "1-fold-accents")) == (([LOGIN], None), ([REVIEWER, "bob"], None))
    assert (staying(), found["failures"], sent(sync, "add-assignees"), refused(sync)) == ([("1-fold-accents", twin, "assignees", ["bob"])], [], [], [])


def test_an_answer_that_leaves_a_login_out_of_an_add_fails_the_step(sync, isolated, tmp_path):
    """Rules 745 and 781: GitHub can leave a login out of an add of assignees without an error. The sync relies
    neither on what it asked nor on that: an answer that holds other assignees than were sent is a step that
    failed, which stays an open item."""
    sync.github.repo(REPO, assignable=(LOGIN, "ada"))
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    report(sync, tmp_path)
    twin = f"{REPO}#1"
    with sync.github.changing() as hub:
        unchanged = ghapi.issue_json(hub, twin)
    sync.github.refuse("add-assignees", 201, unchanged)
    edited(store, "1-fold-accents", issue("Fold accents", assignees=["ada"], twin=twin))

    found = report(sync, tmp_path, status=3)

    assert found["failures"] == [{"local": "1-fold-accents", "github": twin, "attribute": "assignees", "step": "write-github", "answer": "GitHub holds another assignees than was sent: []"}]
    assert [(one["kind"], one["attribute"]) for one in found["open_items"]] == [("failure", "assignees")]
    assert (found["pushed"], on_github(sync, twin), held(store, "1-fold-accents")) == ([], ([], None), (["ada"], None))


def test_each_login_and_the_milestones_of_a_repository_are_asked_once_in_a_sync_run(sync, isolated, tmp_path):
    """Rules 781 and 782: in one sync run of ten issues that share two assignees and a milestone, GitHub is asked
    once whether each login can be assigned and once for the milestones of the repository, whatever the number of
    issues and of rounds. What it answered is kept for that sync run alone: the next one asks again."""
    sync.github.repo(REPO, assignable=(LOGIN, "ada"), milestones=(MILESTONE,))
    started(sync, isolated, {f"{number}-issue-{number}": issue(f"Issue {number}", assignees=[REVIEWER, "ada"], milestone=MILESTONE) for number in range(1, 11)})
    mark = len(sync.github.requests())

    report(sync, tmp_path)
    first = sorted(sent(sync, *ASKED, since=mark))
    mark = len(sync.github.requests())
    report(sync, tmp_path)
    second = sorted(sent(sync, *ASKED, since=mark))

    assert first == second == [("assignable", "ada"), ("assignable", LOGIN), ("milestones", "milestones")]
    assert [on_github(sync, f"{REPO}#{number}") for number in range(1, 11)] == [(["ada", LOGIN], MILESTONE)] * 10
    assert refused(sync) == []


def test_a_command_that_makes_two_sync_runs_asks_github_anew_in_the_second(sync, isolated, tmp_path):
    """Rules 781 and 782: what GitHub answered is kept for one sync run, not for the command that makes it. A
    command that makes two sync runs with the same sides, as a watch makes many, asks in each whether a login can
    be assigned and which milestones the repository has, so that a login given access or a milestone created
    between two sync runs is sent by the next."""
    sync.github.repo(REPO, assignable=(LOGIN, "ada"), milestones=(MILESTONE,))
    started(sync, isolated, {"1-fold-accents": issue("Fold accents", assignees=["ada", "bob"], milestone=MILESTONE)})
    mark = len(sync.github.requests())

    done = subprocess.run([sys.executable, "-c", TWICE, "gh", "sync", "run", "-j", "-y", NAME], cwd=tmp_path, env=environment({**sync.stand_in.env()}), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)
    ran = Result(done.returncode, done.stdout, done.stderr)

    assert (ran.status, json.loads(ran.out)["run"]) == (0, 2)
    assert sorted(sent(sync, *ASKED, since=mark)) == sorted([("assignable", "ada"), ("assignable", "bob"), ("milestones", "milestones")] * 2)
    assert (on_github(sync, f"{REPO}#1"), staying(), refused(sync)) == ((["ada"], MILESTONE), [("1-fold-accents", f"{REPO}#1", "assignees", ["bob"])], [])


# Rule 782: the sync creates no milestone, and one the repository lacks stays local.


def test_a_milestone_is_sent_by_its_number_read_by_its_title_and_taken_away_on_both_sides(sync, isolated, tmp_path):
    """Rule 782: a milestone that the repository has is sent by the number GitHub gives it, at a create and in an
    update, and read back by its title, and the milestone of an issue on GitHub arrives by its title. A milestone
    that one side changed is changed on the other, and one that one side took away is taken away there: on GitHub
    by an update that names none, and locally by a change that takes the field away."""
    sync.github.repo(REPO, milestones=(MILESTONE, "1.9.0"))
    arriving = sync.github.issue(REPO, "Search is slow", milestone=MILESTONE)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", milestone="1.9.0")})
    twin = f"{REPO}#2"

    report(sync, tmp_path)
    other = local_of(store, arriving)
    made = (sent(sync, "create"), on_github(sync, twin), held(store, other))
    mark = len(sync.github.requests())
    edited(store, "1-fold-accents", issue("Fold accents", milestone=MILESTONE, twin=twin))
    sync.github.edit(arriving, milestone="1.9.0")
    report(sync, tmp_path)
    changed = (sent(sync, "update", since=mark), on_github(sync, twin), held(store, other))
    mark = len(sync.github.requests())
    edited(store, "1-fold-accents", issue("Fold accents", twin=twin))
    sync.github.edit(arriving, milestone=None)
    found = report(sync, tmp_path)
    taken = (sent(sync, "update", since=mark), on_github(sync, twin), held(store, other))

    assert made == ([("create", {"title": "Fold accents", "body": "", "labels": [], "assignees": [], "milestone": 2})], ([], "1.9.0"), ([], MILESTONE))
    assert changed == ([("update", {"milestone": 1})], ([], MILESTONE), ([], "1.9.0"))
    assert taken == ([("update", {"milestone": None})], ([], None), ([], None))
    assert found["pushed"] == [{"local": "1-fold-accents", "github": twin, "attribute": "milestone", "from": MILESTONE, "to": None}]
    assert found["pulled"] == [{"local": other, "github": arriving, "attribute": "milestone", "from": "1.9.0", "to": None}]
    assert sf.subjects(store)[0] == f"remove milestone of issue {other}"
    assert (refused(sync), staying()) == ([], [])


def test_a_milestone_the_repository_lacks_stays_local_is_named_once_and_none_is_created(sync, isolated, tmp_path):
    """Rule 782: the sync creates no milestone. A local milestone that the repository of the twin lacks is not
    sent: the twin is created without a milestone, no update names one, the local issue keeps its milestone, and
    the sync log names it once, in the sync run that first finds it and not in the next, and again once the local
    issue holds another milestone that the repository lacks. Once the repository has the milestone, the next sync
    run writes it by its number."""
    sync.github.repo(REPO, milestones=(MILESTONE,))
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", milestone="2.0"), "2-sort-by-date": issue("Sort by date", milestone=MILESTONE)})
    first, second = f"{REPO}#1", f"{REPO}#2"

    report(sync, tmp_path)
    edited(store, "2-sort-by-date", issue("Sort by date", milestone="2.1", twin=second))
    report(sync, tmp_path)
    named = staying()
    mark = len(sync.github.requests())
    quiet = report(sync, tmp_path)
    left = (staying(), sent(sync, *CARRY, since=mark), quiet["status"])
    edited(store, "2-sort-by-date", issue("Sort by date", milestone="2.2", twin=second))
    report(sync, tmp_path)
    changed = staying()[len(named) :]
    with sync.github.changing() as hub:
        hub["repos"][REPO]["milestones"].append({"number": 2, "title": "2.0"})
    mark = len(sync.github.requests())
    later = report(sync, tmp_path)

    assert [body.get("milestone") for _, body in sent(sync, "create")] == [None, 1]
    assert named == [("1-fold-accents", first, "milestone", "2.0"), ("2-sort-by-date", second, "milestone", "2.1")]
    assert left == (named, [], 0)
    assert changed == [("2-sort-by-date", second, "milestone", "2.2")]
    assert (held(store, "1-fold-accents"), held(store, "2-sort-by-date"), on_github(sync, second)) == (([], "2.0"), ([], "2.2"), ([], MILESTONE))
    assert (sent(sync, *CARRY, since=mark), on_github(sync, first), staying()) == ([("update", {"milestone": 2})], ([], "2.0"), named + changed)
    assert later["pushed"] == [{"local": "1-fold-accents", "github": first, "attribute": "milestone", "from": None, "to": "2.0"}]
    assert [one.path for one in sync.github.requests() if one.method != "GET" and one.path.endswith("/milestones")] == []
    assert refused(sync) == []


def test_a_milestone_renamed_or_deleted_on_github_arrives_in_the_local_issue(sync, isolated, tmp_path):
    """Rule 782: only a milestone the sync would send is kept back. A milestone that both sides of a pair held is
    on GitHub already, so what GitHub does with it arrives as any change made there, also once the repository lacks
    its title: renamed on GitHub, the local issue takes the new title, and deleted there, the local issue loses it.
    A local issue that is given the deleted milestone meanwhile keeps it and is named, and stops neither."""
    sync.github.repo(REPO, milestones=(MILESTONE, "1.9.0"))
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", milestone=MILESTONE), "2-sort-by-date": issue("Sort by date", milestone="1.9.0"), "3-crash-on-paste": issue("Crash on paste")})
    renamed, deleted, given = (f"{REPO}#{number}" for number in (1, 2, 3))
    report(sync, tmp_path)
    with sync.github.changing() as hub:
        hub["repos"][REPO]["milestones"] = [{"number": 1, "title": "v1.8.0"}]
    sync.github.edit(renamed, milestone="v1.8.0")
    sync.github.edit(deleted, milestone=None)
    edited(store, "3-crash-on-paste", issue("Crash on paste", milestone="1.9.0", twin=given))
    mark = len(sync.github.requests())

    found = report(sync, tmp_path)
    quiet = report(sync, tmp_path)

    assert found["pulled"] == [
        {"local": "1-fold-accents", "github": renamed, "attribute": "milestone", "from": MILESTONE, "to": "v1.8.0"},
        {"local": "2-sort-by-date", "github": deleted, "attribute": "milestone", "from": "1.9.0", "to": None},
    ]
    assert (held(store, "1-fold-accents"), held(store, "2-sort-by-date"), held(store, "3-crash-on-paste")) == (([], "v1.8.0"), ([], None), ([], "1.9.0"))
    assert (on_github(sync, renamed), on_github(sync, deleted), on_github(sync, given)) == (([], "v1.8.0"), ([], None), ([], None))
    assert staying() == [("3-crash-on-paste", given, "milestone", "1.9.0")]
    assert (sent(sync, *CARRY, since=mark), quiet["pulled"], quiet["pushed"], quiet["status"], refused(sync)) == ([], [], [], 0, [])


def test_a_milestone_that_stays_local_is_a_conflict_once_github_changed_the_milestone_too(sync, isolated, tmp_path):
    """Rules 644 and 782: a milestone that stays local leaves the sync base of its pair as it was, the milestone
    that both sides held when they were last equal. Where a colleague gives the twin another milestone meanwhile,
    both sides changed since: that is a conflict, which writes nothing to either side, and it stays one once the
    repository has the local milestone, so the sync never writes over the change the colleague made."""
    sync.github.repo(REPO, milestones=(MILESTONE, "1.9.0"))
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", milestone=MILESTONE)})
    twin = f"{REPO}#1"
    report(sync, tmp_path)
    edited(store, "1-fold-accents", issue("Fold accents", milestone="2.0", twin=twin))
    report(sync, tmp_path)
    named = staying()
    sync.github.edit(twin, milestone="1.9.0")
    mark = len(sync.github.requests())
    clashed = report(sync, tmp_path, status=3)
    with sync.github.changing() as hub:
        hub["repos"][REPO]["milestones"].append({"number": 3, "title": "2.0"})
    later = report(sync, tmp_path, status=3)

    assert named == [("1-fold-accents", twin, "milestone", "2.0")]
    assert clashed["conflicts"] == [{"local": "1-fold-accents", "github": twin, "attribute": "milestone"}]
    assert [(one["kind"], one["local"], one["attribute"]) for one in later["open_items"]] == [("conflict", "1-fold-accents", "milestone")]
    assert (later["pushed"], later["pulled"], sent(sync, *CARRY, since=mark)) == ([], [], [])
    assert (held(store, "1-fold-accents"), on_github(sync, twin), staying(), refused(sync)) == (([], "2.0"), ([], "1.9.0"), named, [])


def test_a_milestone_taken_for_the_local_side_is_kept_back_until_the_repository_has_it(sync, isolated, tmp_path):
    """Rules 646 and 782: where both sides changed the milestone, the choice of the user settles the conflict. A
    choice of the local side whose milestone the repository lacks sends nothing either: the milestone stays local
    and is named, no step fails, and the sync run after the repository has the milestone writes it to the twin."""
    sync.github.repo(REPO, milestones=(MILESTONE, "1.9.0"))
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", milestone=MILESTONE)})
    twin = f"{REPO}#1"
    report(sync, tmp_path)
    edited(store, "1-fold-accents", issue("Fold accents", milestone="2.0", twin=twin))
    sync.github.edit(twin, milestone="1.9.0")
    clashed = report(sync, tmp_path, status=3)
    syncdb.Db().wait("coduck:default", "1-fold-accents", "milestone", "take", "local", None)
    mark = len(sync.github.requests())
    kept = report(sync, tmp_path)
    left = (kept["open_items"], kept["failures"], kept["pushed"], sent(sync, *CARRY, since=mark), staying(), on_github(sync, twin))
    with sync.github.changing() as hub:
        hub["repos"][REPO]["milestones"].append({"number": 3, "title": "2.0"})
    later = report(sync, tmp_path)

    assert ([(one["kind"], one["attribute"]) for one in clashed["open_items"]], staying()) == ([("conflict", "milestone")], [("1-fold-accents", twin, "milestone", "2.0")])
    assert left == ([], [], [], [], [("1-fold-accents", twin, "milestone", "2.0")], ([], "1.9.0"))
    assert later["pushed"] == [{"local": "1-fold-accents", "github": twin, "attribute": "milestone", "from": "1.9.0", "to": "2.0"}]
    assert (on_github(sync, twin), held(store, "1-fold-accents"), refused(sync)) == (([], "2.0"), ([], "2.0"), [])


def test_a_milestone_taken_with_coduck_gh_sync_take_waits_as_a_choice_until_the_repository_has_it(sync, isolated, tmp_path):
    """Rules 759 and 782: coduck gh sync take of the local side settles a conflict on a milestone that the
    repository lacks. A sync run that reads the choice keeps the milestone back: it writes nothing and leaves no
    open item, and it does not drop the choice as one that has nothing left to settle, since the write that the
    choice settles is still to come. The choice waits through that sync run and the next. Once the repository has
    the milestone, a sync run writes it to the twin and names the choice in the sync log, as the step take with the
    side as the value after, and no choice waits any more."""
    sync.github.repo(REPO, milestones=(MILESTONE, "1.9.0"))
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", milestone=MILESTONE)})
    twin = f"{REPO}#1"
    report(sync, tmp_path)
    edited(store, "1-fold-accents", issue("Fold accents", milestone="2.0", twin=twin))
    sync.github.edit(twin, milestone="1.9.0")
    report(sync, tmp_path, status=3)

    taken = sync.run(tmp_path, "gh", "sync", "take", "1-fold-accents", "milestone", "local")
    mark = len(sync.github.requests())
    kept = report(sync, tmp_path)
    again = report(sync, tmp_path)
    waiting = [(one["local"], one["attribute"], one["kind"], one["side"]) for one in syncdb.Db().waiting("coduck:default")]
    named = [entry["run"] for entry in syncdb.Db().log(NAME) if entry["step"] == "take"]
    unsent = (sent(sync, *CARRY, since=mark), on_github(sync, twin))
    with sync.github.changing() as hub:
        hub["repos"][REPO]["milestones"].append({"number": 3, "title": "2.0"})
    later = report(sync, tmp_path)

    assert sf.outcome(taken) == (0, f"the next sync run writes the local milestone of 1-fold-accents to {twin}\n", "")
    assert [(ran["open_items"], ran["pushed"], ran["pulled"], ran["failures"]) for ran in (kept, again)] == [([], [], [], [])] * 2
    assert (waiting, named, unsent) == ([("1-fold-accents", "milestone", "take", "local")], [], ([], ([], "1.9.0")))
    assert later["pushed"] == [{"local": "1-fold-accents", "github": twin, "attribute": "milestone", "from": "1.9.0", "to": "2.0"}]
    assert [(entry["run"], entry["local"], entry["attribute"], entry["before"], entry["after"]) for entry in syncdb.Db().log(NAME) if entry["step"] == "take"] == [(later["run"], "1-fold-accents", "milestone", None, {"side": "local"})]
    assert (syncdb.Db().waiting("coduck:default"), on_github(sync, twin), held(store, "1-fold-accents"), staying()) == ([], ([], "2.0"), ([], "2.0"), [("1-fold-accents", twin, "milestone", "2.0")])


def test_a_pair_with_no_sync_base_keeps_a_milestone_the_repository_lacks_back_too(sync, isolated, tmp_path):
    """Rules 653 and 782: a pair has no sync base where its twin field was written by hand, on a second machine and
    after the database of the GitHub sync was lost. A local milestone that the repository of its twin lacks stays
    local there as in any other pair, whether the twin holds no milestone or another: it is no conflict, nothing is
    written to either side, the sync log names it once, and the sync run ends with 0, the one that finds the pair
    and the next. Once the repository has the milestone, the two sides of such a pair hold two values that differ,
    which is a conflict, and still nothing is written."""
    sync.github.repo(REPO, milestones=(MILESTONE,))
    bare = sync.github.issue(REPO, "Search is slow", status="Todo")
    other = sync.github.issue(REPO, "Export to PDF", status="Todo", milestone=MILESTONE)
    store = started(sync, isolated, {"1-search-is-slow": issue("Search is slow", milestone="2.0", twin=bare), "2-export-to-pdf": issue("Export to PDF", milestone="2.0", twin=other)})
    mark = len(sync.github.requests())

    found = report(sync, tmp_path)
    quiet = report(sync, tmp_path)
    named = staying()
    with sync.github.changing() as hub:
        hub["repos"][REPO]["milestones"].append({"number": 2, "title": "2.0"})
    later = report(sync, tmp_path, status=3)

    assert (found["edits"], found["conflicts"], found["open_items"]) == ([{"local": "1-search-is-slow", "github": bare}, {"local": "2-export-to-pdf", "github": other}], [], [])
    assert (quiet["edits"], quiet["conflicts"], quiet["open_items"]) == ([], [], [])
    assert named == [("1-search-is-slow", bare, "milestone", "2.0"), ("2-export-to-pdf", other, "milestone", "2.0")]
    assert later["conflicts"] == [{"local": "1-search-is-slow", "github": bare, "attribute": "milestone"}, {"local": "2-export-to-pdf", "github": other, "attribute": "milestone"}]
    assert [(one["kind"], one["local"], one["attribute"]) for one in later["open_items"]] == [("conflict", "1-search-is-slow", "milestone"), ("conflict", "2-export-to-pdf", "milestone")]
    assert (held(store, "1-search-is-slow"), held(store, "2-export-to-pdf"), on_github(sync, bare), on_github(sync, other)) == (([], "2.0"), ([], "2.0"), ([], None), ([], MILESTONE))
    assert (sent(sync, *CARRY, since=mark), staying(), refused(sync)) == ([], named, [])


def test_a_milestone_kept_back_in_a_pair_with_no_sync_base_leaves_its_other_conflicts(sync, isolated, tmp_path):
    """Rules 653 and 782: a milestone that is kept back takes nothing from the rest of a pair with no sync base. A
    title in which its two sides differ is a conflict as ever, the one open item of the pair, in the sync run that
    finds the pair and in the next, and the milestone stays local beside it and is named once."""
    sync.github.repo(REPO)
    twin = sync.github.issue(REPO, "Search is slow in long notes", status="Todo")
    store = started(sync, isolated, {"1-search-is-slow": issue("Search is slow", milestone="2.0", twin=twin)})

    found = report(sync, tmp_path, status=3)
    again = report(sync, tmp_path, status=3)

    assert found["conflicts"] == [{"local": "1-search-is-slow", "github": twin, "attribute": "title"}]
    assert [[(one["kind"], one["local"], one["attribute"]) for one in ran["open_items"]] for ran in (found, again)] == [[("conflict", "1-search-is-slow", "title")]] * 2
    assert (again["conflicts"], staying()) == ([], [("1-search-is-slow", twin, "milestone", "2.0")])
    assert (held(store, "1-search-is-slow"), on_github(sync, twin), sync.github.state_of(twin)["title"]) == (([], "2.0"), ([], None), "Search is slow in long notes")
    assert (sent(sync, *CARRY), refused(sync)) == ([], [])


def test_the_plan_of_a_pair_it_finds_holds_what_the_sync_run_writes_and_leaves(sync, isolated, tmp_path):
    """Rules 733 and 782: a plan shows what a sync run does and leaves, also for a pair that the plan finds through
    its twin field and whose local milestone the repository lacks. The plan holds no conflict of that milestone,
    as the sync run that carries it out leaves none; and where the user chose the local side, it holds no write of
    the milestone, as the sync run makes none. Once the repository has the milestone, the plan holds the conflicts
    that the sync run leaves and the write that it makes. Rule 823: the open items that coduck gh sync plan lists,
    in its lines and with -j, are those of that plan, made as the sync run merges the pair."""
    sync.github.repo(REPO, milestones=(MILESTONE,))
    bare = sync.github.issue(REPO, "Search is slow", status="Todo")
    other = sync.github.issue(REPO, "Export to PDF", status="Todo", milestone=MILESTONE)
    chosen = sync.github.issue(REPO, "Crash on paste", status="Todo", milestone=MILESTONE)
    started(sync, isolated, {"1-search-is-slow": issue("Search is slow", milestone="2.0", twin=bare), "2-export-to-pdf": issue("Export to PDF", milestone="2.0", twin=other), "3-crash-on-paste": issue("Crash on paste", milestone="2.0", twin=chosen)})
    syncdb.Db().wait("coduck:default", "3-crash-on-paste", "milestone", "take", "local", None)

    planned = (left_by_plan(sync, tmp_path), writes_of_plan(sync, tmp_path))
    listed = listed_by_plan(sync, tmp_path)
    found = report(sync, tmp_path)
    with sync.github.changing() as hub:
        hub["repos"][REPO]["milestones"].append({"number": 2, "title": "2.0"})
    planned_later = (left_by_plan(sync, tmp_path), writes_of_plan(sync, tmp_path))
    listed_later = listed_by_plan(sync, tmp_path)
    later = report(sync, tmp_path, status=3)

    conflicts = [("conflict", "1-search-is-slow", "milestone"), ("conflict", "2-export-to-pdf", "milestone")]
    write = [("3-crash-on-paste", "milestone", MILESTONE, "2.0")]
    assert planned == (left_by_run(found), [(one["local"], one["attribute"], one["from"], one["to"]) for one in found["pushed"]]) == ([], [])
    assert (found["conflicts"], [one[0] for one in staying()]) == ([], ["1-search-is-slow", "2-export-to-pdf", "3-crash-on-paste"])
    assert planned_later == (left_by_run(later), [(one["local"], one["attribute"], one["from"], one["to"]) for one in later["pushed"]]) == (conflicts, write)
    assert (listed, listed_later) == (([], []), (conflicts, ["A sync run would leave 2 open items:", f"  C 1-search-is-slow {bare} milestone", f"  C 2-export-to-pdf {other} milestone"]))
    assert (on_github(sync, bare), on_github(sync, other), on_github(sync, chosen), refused(sync)) == (([], None), ([], MILESTONE), ([], "2.0"), [])


def test_a_file_renamed_while_its_milestone_stays_local_still_sends_it_later(sync, isolated, tmp_path):
    """Rule 782: the pairs cache keeps the sync base of a file that was renamed as it held it, and not as a sync run
    merges with it while a milestone stays local: once the repository has the milestone, the sync run writes it to
    the twin of the file under its new path."""
    folder = tmp_path / "issues"
    folder.mkdir()
    old, new = folder / "1-fold.md", folder / "1-fold-accents.md"
    old.write_text(sf.thing([("state", "todo"), ("milestone", "2.0")], "Fold accents", None))
    sync.github.repo(REPO)
    sync.registered(NAME, gs.files_config(folder))
    twin = f"{REPO}#1"
    report(sync, tmp_path)
    old.rename(new)
    moved = report(sync, tmp_path)
    with sync.github.changing() as hub:
        hub["repos"][REPO]["milestones"].append({"number": 1, "title": "2.0"})

    later = report(sync, tmp_path)

    assert moved["renamed"] == [{"from": str(old), "to": str(new), "github": twin}]
    assert later["pushed"] == [{"local": str(new), "github": twin, "attribute": "milestone", "from": None, "to": "2.0"}]
    assert (on_github(sync, twin), header_of(new.read_text()), refused(sync)) == (([], "2.0"), ([], "2.0"), [])
