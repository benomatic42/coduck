"""Rules 780 to 782: the sync attributes assignees and milestone of the GitHub sync.

An assignee is carried as the text it is, in both directions. In CoDuck the reviewer's name stands for the login
that username names, or for the login gh runs as where the sync config leaves username out, and a row of
sync.value_mappings.assignees maps another name; a folder of files has no such name, and username does nothing
there. Two sync configs of one state repository that sync assignees name one login for the reviewer's name. A
milestone keeps its title on both sides, unless a row maps it. GitHub refuses a whole write that names a login it
cannot assign or a milestone the repository lacks, so the sync sends neither: it asks, once in a sync run for each
login of a repository, whether the login can be assigned, and once for each repository which milestones it has. A
value GitHub cannot take stays local, the sync log names it once, and the sync run after GitHub can take it sends
it. The sync creates no milestone.

GitHub is the stand-in of tests/ghapi.py behind the stand-in for gh of tests/ghfixtures.py, and no test reaches
GitHub."""

from __future__ import annotations

import json
import signal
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
from conftest import REVIEWER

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
    the repository. An assignee that cannot be assigned has no counterpart there: the twin is created without it,
    an add of assignees leaves it out, it stays in the local issue, and the sync log names it once, in the sync run
    that first finds it and not in the next. GitHub refuses no request. Once the login can be assigned, the next
    sync run assigns it."""
    sync.github.repo(REPO, assignable=(LOGIN, "ada"))
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", assignees=[REVIEWER, "bob"]), "2-sort-by-date": issue("Sort by date")})
    first, second = f"{REPO}#1", f"{REPO}#2"
    mark = len(sync.github.requests())

    report(sync, tmp_path)
    asked_then_created = sent(sync, "assignable", "create", since=mark)
    edited(store, "2-sort-by-date", issue("Sort by date", assignees=["ada", "carol"], twin=second))
    report(sync, tmp_path)
    named = staying()
    added = sent(sync, "add-assignees")
    mark = len(sync.github.requests())
    quiet = report(sync, tmp_path)
    left = (staying(), sent(sync, *CARRY, since=mark), sorted(sent(sync, "assignable", since=mark)), quiet["status"])
    with sync.github.changing() as hub:
        hub["repos"][REPO]["assignable"].append("bob")
    mark = len(sync.github.requests())
    later = report(sync, tmp_path)

    assert asked_then_created == [
        ("assignable", LOGIN),
        ("assignable", "bob"),
        ("create", {"title": "Fold accents", "body": "", "labels": [], "assignees": [LOGIN]}),
        ("create", {"title": "Sort by date", "body": "", "labels": [], "assignees": []}),
    ]
    assert added == [("add-assignees", {"assignees": ["ada"]})]
    assert named == [("1-fold-accents", first, "assignees", ["bob"]), ("2-sort-by-date", second, "assignees", ["carol"])]
    assert left == (named, [], [("assignable", "ada"), ("assignable", "bob"), ("assignable", "carol"), ("assignable", LOGIN)], 0)
    assert (held(store, "1-fold-accents"), held(store, "2-sort-by-date"), on_github(sync, second)) == (([REVIEWER, "bob"], None), (["ada", "carol"], None), (["ada"], None))
    assert (sent(sync, *CARRY, since=mark), on_github(sync, first), staying()) == ([("add-assignees", {"assignees": ["bob"]})], (["bob", LOGIN], None), named)
    assert later["pushed"] == [{"local": "1-fold-accents", "github": first, "attribute": "assignees", "from": [LOGIN], "to": ["bob", LOGIN]}]
    assert refused(sync) == []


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
    """Rule 782: the sync creates no milestone. A local milestone that the repository of the twin lacks has no
    counterpart: the twin is created without a milestone, no update names one, the local issue keeps its
    milestone, and the sync log names it once, in the sync run that first finds it and not in the next. Once the
    repository has the milestone, the next sync run writes it by its number."""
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
    with sync.github.changing() as hub:
        hub["repos"][REPO]["milestones"].append({"number": 2, "title": "2.0"})
    mark = len(sync.github.requests())
    later = report(sync, tmp_path)

    assert [body.get("milestone") for _, body in sent(sync, "create")] == [None, 1]
    assert named == [("1-fold-accents", first, "milestone", "2.0"), ("2-sort-by-date", second, "milestone", "2.1")]
    assert left == (named, [], 0)
    assert (held(store, "1-fold-accents"), held(store, "2-sort-by-date"), on_github(sync, second)) == (([], "2.0"), ([], "2.1"), ([], MILESTONE))
    assert (sent(sync, *CARRY, since=mark), on_github(sync, first), staying()) == ([("update", {"milestone": 2})], ([], "2.0"), named)
    assert later["pushed"] == [{"local": "1-fold-accents", "github": first, "attribute": "milestone", "from": None, "to": "2.0"}]
    assert [one.path for one in sync.github.requests() if one.method != "GET" and one.path.endswith("/milestones")] == []
    assert refused(sync) == []
