"""Rules 780 to 782: the sync attributes assignees and milestone of the GitHub sync.

An assignee is carried as the text it is, in both directions. In CoDuck the reviewer's name stands for the login
that username names, or for the login gh runs as where the sync config leaves username out, and a row of
sync.value_mappings.assignees maps another name; a folder of files has no such name, and username does nothing
there. Two sync configs of one state repository that sync assignees name one login for the reviewer's name. A
milestone keeps its title on both sides, unless a row maps it. GitHub refuses a whole write that names a login it
cannot assign or a milestone the repository lacks, so the sync sends neither: it asks, once in a sync run for each
login of a repository, whether the login can be assigned, and once for each repository which milestones it has, and
a value GitHub cannot take stays local and is reported once. The sync creates no milestone.

GitHub is the stand-in of tests/ghapi.py behind the stand-in for gh of tests/ghfixtures.py, and no test reaches
GitHub."""

from __future__ import annotations

from pathlib import Path

import pytest

import entryfixtures as ef
import ghfixtures as gh
import ghsyncfixtures as gs
import gitfixtures as g
import statefixtures as sf
from coduck import common, issues, syncconfig, syncdb, syncstores
from conftest import REVIEWER

PRODUCT, REPO = gs.PRODUCT, gs.REPO
OTHER_REPO = "acme/notes"
LOGIN = gh.LOGIN
AGENT = common.Writer("diff-session", common.AGENT)
MILESTONE = "1.8.0"
WITH_MILESTONE = {"1-fold-accents": sf.issue("Fold accents", product=PRODUCT, state="todo", milestone=MILESTONE, assignees=["ada"])}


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

