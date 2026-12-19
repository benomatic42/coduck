"""Rules 860 to 863: what a look of a project sync asks GitHub. It lists the items of its GitHub Project with what
the filters of the sync config can select, as the query of that list, which GitHub applies; it asks about each issue
that the sync knows and that the list lacks by its node id, a hundred in a request, for its update time and its
items; and it reads an issue by its number only where it changed. So the requests of a look follow the sync set,
and not the size of the GitHub Project.

The first tests hold the side of GitHub, `syncgithub`, and the stand-in for GitHub of tests/ghapi.py to the query of
the list and to the request by node ids; the rest run the commands against that stand-in, each in a child Python
with no pause after a write. What GitHub does with a query was seen on a GitHub Project of 7,575 items, and the
stand-in follows that: a label in quotes, several with commas between them for an item that holds one of them and
several qualifiers for one that holds each, `is:open` and `is:closed`, one assignee, and no item and no error for
any qualifier that GitHub does not know. No test reaches GitHub."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

import ghapi
import ghfixtures as gh
import ghsyncfixtures as gs
import statefixtures as sf
from coduck import syncdb, syncgithub, syncplan, syncrun
from coduck.syncplan import Cached, Remote
from coduck.syncvalues import Base
from conftest import REVIEWER

WORK, NOTES = gs.REPO, "acme/notes"
SPEC, OTHER_SPEC = "orgs/acme/projects/7", "users/drake/projects/2"


@pytest.fixture
def sync(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> gs.Sync:
    """The stand-in for gh with its GitHub, also first on the PATH of the test's own process, for the tests that
    call the side of GitHub themselves."""
    made = gs.started(tmp_path)
    for name, value in made.stand_in.env().items():
        monkeypatch.setenv(name, value)
    return made


def many(sync: gs.Sync, spec: str, issues: list[dict]) -> list[str]:
    """Makes the issues given, each by what `ghapi.make_issue` takes after the hub, and an item of each in the
    GitHub Project, in one change of what the stand-in holds; answers their addresses."""
    with sync.github.changing() as hub:
        made = [ghapi.make_issue(hub, **issue) for issue in issues]
        for address in made:
            ghapi.make_item(hub, spec, address, False)
    return made


def sent(sync: gs.Sync, since: int, *ops: str) -> list[gh.Request]:
    """The requests that came after the first `since`, those the stand-in took for one of the names alone."""
    return [one for one in sync.github.requests()[since:] if one.op in ops]


def variables(request: gh.Request) -> dict:
    assert isinstance(request.body, dict)
    return request.body["variables"]


# ==== the side of GitHub: the query of the list of items

# What each issue of the GitHub Project of the queries holds, by its place in a row of ten; the others hold nothing.
HELD = {
    1: {"labels": ["Python"]},
    2: {"labels": ["python", "docs"]},
    3: {"labels": ["Docs"]},
    4: {"labels": ["Python"], "state": "closed"},
    5: {"assignees": ["Mallard"]},
    6: {"labels": ["python"], "assignees": ["Mallard"], "milestone": "1.9.0"},
    7: {"labels": ["good first issue"]},
    8: {"assignees": [gh.LOGIN], "author": "Teal"},
}
# A query, and the places of a row of ten whose items it selects.
QUERIES = [
    ('label:"Python"', (1, 2, 4, 6)),
    ('label:"PYTHON","docs"', (1, 2, 3, 4, 6)),
    ('label:"python","no-such-label"', (1, 2, 4, 6)),
    ('label:"Python" label:"docs"', (2,)),
    ('label:"Python" label:"no-such-label"', ()),
    ('label:"good first issue"', (7,)),
    ('label:"Python" is:open', (1, 2, 6)),
    ('label:"Python" is:closed', (4,)),
    ("is:closed", (4,)),
    ("assignee:mallard", (5, 6)),
    ('label:"python" is:open assignee:MALLARD', (6,)),
    (f"assignee:mallard,{gh.LOGIN}", (5, 6, 8)),
    ("assignee:mallard,no-such-login", (5, 6)),
    (f"assignee:mallard assignee:{gh.LOGIN}", ()),
    ('milestone:"1.9.0"', (6,)),
    ('milestone:"1.9.0","2.0.0"', (6,)),
    ('label:"Python" milestone:"1.9.0"', (6,)),
    ('label:"docs" milestone:"1.9.0"', ()),
]
# Queries that select nothing, with no error: a qualifier that GitHub does not know, and a milestone that is not there.
NOTHING = ['no-such-qualifier:"Python"', 'label:"Python" no-such-qualifier:1', 'milestone:"2.0.0"', 'label:"Python" updated:>2026-01-01', "Python"]


def project_of_queries(sync: gs.Sync, rows: int = 25) -> tuple[str, list[str]]:
    """A GitHub Project whose items are the issues of as many rows of ten as given, by `HELD`, half of them in each
    of two repositories, with a pull request, a draft and an archived item beside them; answers its node id and the
    addresses of the issues."""
    sync.github.repo(WORK, assignable=(gh.LOGIN, "Mallard"))
    sync.github.repo(NOTES, assignable=(gh.LOGIN, "Mallard"))
    project = sync.github.project(SPEC, "Parser rewrite")
    made = many(sync, SPEC, [{"repo": (WORK, NOTES)[number % 2], "title": f"Issue {number}"} | HELD.get(number % 10, {}) for number in range(rows * 10)])
    sync.github.item(SPEC, sync.github.pull_request(WORK))
    sync.github.draft(SPEC)
    sync.github.item(SPEC, sync.github.issue(WORK, "Taken out", labels=["Python", "docs"], assignees=["Mallard"]), archived=True)
    return project, made


@pytest.mark.parametrize(("query", "places"), QUERIES, ids=[query for query, _ in QUERIES])
def test_a_list_of_items_with_a_query_holds_the_items_that_github_selects_by_it(sync, query: str, places: tuple[int, ...]):
    """Rule 860: a list of items that is given a query sends it with every page, and holds the items that GitHub
    selects by it, as GitHub was seen to: a `label:` with one name in quotes selects the items that hold the label,
    one with several names and commas between them those that hold one of them, and two `label:` those that hold
    both; `is:open` and `is:closed` select by the state; `assignee:` selects by one login; a label and a login are
    read without regard to case. The GitHub Project holds 250 issues, and no request asks for more than passes."""
    project, made = project_of_queries(sync)
    asked = len(sync.github.requests())

    found = syncgithub.GitHub().items(project, query)

    requests = sent(sync, asked, "items")
    assert [one.address for one in found] == [address for number, address in enumerate(made) if number % 10 in places]
    assert all(one.kind == "issue" and not one.archived for one in found)
    assert [variables(one) for one in requests] == [{"project": project, "after": after, "query": query} for after in (None, "100")[: -(-25 * len(places) // 100) or 1]]
    assert len(sync.github.requests()) - asked == len(requests) and sync.github.unsent() == []


@pytest.mark.parametrize("query", NOTHING)
def test_a_qualifier_that_github_does_not_know_selects_no_item_and_is_no_error(sync, query: str):
    """Rule 861: GitHub answers a query that holds a qualifier it does not know, or a milestone that is not there,
    with no item and with no error, so the answer does not tell such a query from one that selects nothing. That is
    why a look sends no qualifier that was not tried."""
    project, _ = project_of_queries(sync, rows=1)
    asked = len(sync.github.requests())

    assert syncgithub.GitHub().items(project, query) == ()
    assert [(one.op, one.status) for one in sync.github.requests()[asked:]] == [("items", 200)]


def test_a_list_of_items_without_a_query_is_asked_for_as_before(sync):
    """Rule 863: where a look has nothing to send, the list of items is asked for by the request that asks for the
    whole list, which names no query: every item that is not archived comes, page by page."""
    project, made = project_of_queries(sync)
    asked = len(sync.github.requests())

    found = syncgithub.GitHub().items(project)

    requests = sent(sync, asked, "items")
    assert [one.address for one in found if one.kind == "issue"] == made and [one.kind for one in found[250:]] == ["pull request", "draft"]
    assert [variables(one) for one in requests] == [{"project": project, "after": after} for after in (None, "100", "200")]
    assert all(isinstance(one.body, dict) and "query:" not in one.body["query"] and "$query" not in one.body["query"] for one in requests)


LABELS = [
    ((["Python"],), "all", (), (), 'label:"Python"'),
    ((["Python", "docs"],), "all", (), (), 'label:"Python","docs"'),
    ((["Python"], ["docs"]), "all", (), (), 'label:"Python" label:"docs"'),
    ((["good first issue"], ["a", "b"]), "open", (["mallard"],), (), 'label:"good first issue" label:"a","b" is:open assignee:mallard'),
    ((), "closed", (), (), "is:closed"),
    ((), "all", (["drake-2"],), (), "assignee:drake-2"),
    ((), "all", (["mallard", "drake-2"],), (), "assignee:mallard,drake-2"),
    ((), "all", (["mallard"], ["drake-2"]), (), "assignee:mallard assignee:drake-2"),
    ((), "all", (), ["v2.1 Islandica"], 'milestone:"v2.1 Islandica"'),
    ((["Python"],), "open", (["a", "b"], ["c"]), ["1.9.0", "2.0.0"], 'label:"Python" is:open assignee:a,b assignee:c milestone:"1.9.0","2.0.0"'),
    ((), "all", (), (), None),
]


@pytest.mark.parametrize(("labels", "state", "assignees", "milestones", "query"), LABELS, ids=[str(query) for *_, query in LABELS])
def test_a_query_names_labels_a_state_assignees_and_milestones_in_the_words_that_were_tried(labels, state: str, assignees, milestones, query: str | None):
    """Rules 860 and 861: the query of a list of items is made of the four qualifiers that were tried on GitHub
    and of no other: `label:` once for each group of labels of which an item must hold one, the names in quotes
    with commas between them; `is:open` or `is:closed`; `assignee:` once for each group of logins to one of which
    an item must be assigned, with commas between them; and one `milestone:` with the titles of which an item must
    be in one, in quotes with commas between them. Where nothing is given there is no query, which asks for the
    whole list."""
    assert syncgithub.item_query(labels, state, assignees, milestones) == query


UNTRIED = [((['say "hi"'],), "all", (), ()), ((["a,b"],), "all", (), ()), (([],), "all", (), ()), ((), "merged", (), ()), ((), "all", (["two logins"],), ()), ((), "all", (['a"b'],), ()), ((), "all", (["a,b"],), ()), ((), "all", ([],), ()), ((), "all", (), ['say "hi"']), ((), "all", (), ["a,b"])]


@pytest.mark.parametrize(("labels", "state", "assignees", "milestones"), UNTRIED)
def test_a_query_never_names_what_was_not_tried_on_github(labels, state: str, assignees, milestones):
    """Rule 861: a label and a title of a milestone that hold a double quote or a comma, a login of other letters
    than GitHub gives one, a group of none and a state that is neither open nor closed are in no query: the query
    is refused, and never sent."""
    with pytest.raises(ValueError, match="no labels, state, assignees and milestones that a query of items can name"):
        syncgithub.item_query(labels, state, assignees, milestones)


# ==== the side of GitHub: the issues asked about by their node ids


def test_the_update_times_and_the_items_of_issues_are_asked_by_their_node_ids_a_hundred_in_a_request(sync):
    """Rule 862: one query of GraphQL names up to a hundred node ids and answers, for each, where the issue is, when
    it last changed and which GitHub Projects hold an item of it, with whether that item is archived: 230 issues
    take three requests, and no issue and no list of items is read."""
    sync.github.repo(WORK)
    project, other = sync.github.project(SPEC, "Parser rewrite"), sync.github.project(OTHER_SPEC, "Another project")
    with sync.github.changing() as hub:
        made = [ghapi.make_issue(hub, WORK, f"Issue {number}") for number in range(230)]
        items = {address: ghapi.make_item(hub, SPEC, address, number % 5 == 3) for number, address in enumerate(made) if number % 5 in (2, 3)}
    elsewhere = sync.github.item(OTHER_SPEC, made[2])
    ids = [sync.github.state_of(address)["node_id"] for address in made]
    asked = len(sync.github.requests())

    found = syncgithub.GitHub().memberships(ids)

    requests = sync.github.requests()[asked:]
    held = {node: {project: syncgithub.Item(items[address], number % 5 == 3, "issue", None, node, None)} if address in items else {} for number, (node, address) in enumerate(zip(ids, made, strict=True))}
    held[ids[2]] |= {other: syncgithub.Item(elsewhere, False, "issue", None, ids[2], None)}
    assert found == {node: syncgithub.Membership(address, sync.github.state_of(address)["updated_at"], held[node]) for node, address in zip(ids, made, strict=True)}
    assert [(one.op, one.method, one.path, variables(one)) for one in requests] == [("memberships", "POST", "graphql", {"ids": part}) for part in (ids[:100], ids[100:200], ids[200:])]
    assert all(isinstance(one.body, dict) and one.body["query"].startswith("query ") for one in requests)
    assert syncgithub.GitHub().memberships([]) == {} and len(sync.github.requests()) == asked + 3


def test_an_id_that_names_no_issue_any_more_is_asked_about_as_none_beside_the_others(sync):
    """Rule 862: GitHub answers an id that it cannot resolve with null in its place and an error of the type
    NOT_FOUND beside the data of the others. Such an id is none here, as is one that names a pull request, and the
    others are read: an issue that was transferred keeps its node id and its item, and is named where it is now."""
    sync.github.repo(WORK)
    sync.github.repo(NOTES)
    project = sync.github.project(SPEC, "Parser rewrite")
    kept, deleted, moved, pull = sync.github.issue(WORK, "Keep the split"), sync.github.issue(WORK, "Told long ago"), sync.github.issue(WORK, "Keep the height"), sync.github.pull_request(WORK)
    item = sync.github.item(SPEC, moved)
    ids = {address: sync.github.state_of(address)["node_id"] for address in (kept, deleted, moved, pull)}
    sync.github.delete(deleted)
    there = sync.github.transfer(moved, NOTES)
    asked = len(sync.github.requests())

    found = syncgithub.GitHub().memberships([ids[deleted], ids[kept], "I_never", ids[moved], ids[pull]])

    assert found == {
        ids[deleted]: None,
        ids[kept]: syncgithub.Membership(kept, sync.github.state_of(kept)["updated_at"], {}),
        "I_never": None,
        ids[moved]: syncgithub.Membership(there, sync.github.state_of(there)["updated_at"], {project: syncgithub.Item(item, False, "issue", None, ids[moved], None)}),
        ids[pull]: None,
    }
    assert [(one.op, one.status) for one in sync.github.requests()[asked:]] == [("memberships", 200)]


def test_another_error_of_the_request_by_node_ids_is_a_failure(sync):
    """Rule 862: only an id that names nothing is taken. Any other error of the query fails as an error of GraphQL
    does: a rate limit goes away, anything else stays, and so does a login without the scope that reads a GitHub
    Project."""
    sync.github.repo(WORK)
    twin = sync.github.state_of(sync.github.issue(WORK, "Keep the split"))["node_id"]
    sync.github.refuse("memberships", 200, {"data": {"nodes": [None]}, "errors": [{"type": "RATE_LIMITED", "message": "API rate limit exceeded"}]})
    sync.github.refuse("memberships", 200, {"data": {"nodes": [None]}, "errors": [{"type": "NOT_FOUND", "message": "Could not resolve"}, {"type": "FORBIDDEN", "message": "Resource not accessible"}]})
    sync.github.refuse("memberships", 200, {"data": {"nodes": []}})
    github = syncgithub.GitHub()

    with pytest.raises(syncgithub.Passing):
        github.memberships([twin])
    with pytest.raises(syncgithub.Refusal) as refused:
        github.memberships([twin])
    with pytest.raises(syncgithub.Refusal, match="no node for each id"):
        github.memberships([twin])
    sync.github.account(gh.LOGIN, "repo")
    with pytest.raises(syncgithub.Refusal, match="has not been granted the required scopes") as unscoped:
        github.memberships([twin])

    assert (refused.value.status, refused.value.answer, unscoped.value.status) == (403, "Resource not accessible", 403)


# ==== the looks of a project sync, against the stand-in for GitHub

NAME = "rewrite"
ONE = gs.PRODUCT
PROJECT = "1-parser-rewrite"
BOARD_FILE = f"projects/{PROJECT}.md"
# What the stand-in takes the three writes to a GitHub Project for.
ITEM_WRITES = ("add-item", "archive-item", "unarchive-item")
GITHUB_FILTER, BOTH_FILTER = "[project.github.filters]\n", "[sync.filters]\n"
PYTHON = GITHUB_FILTER + 'labels = { any = ["Python"] }\n'
ELEVEN = ["Mallard", gh.LOGIN, *(f"login-{number}" for number in range(3, 12))]


def issue(title: str, state: str = "todo", **fields) -> str:
    return sf.issue(title, product=ONE, state=state, **fields)


def board(*names: str) -> str:
    """The file of the project of the tests, with the issues given on its board."""
    return sf.project("Parser rewrite", product=ONE, issues=list(names))


def project_config(more: str = "") -> str:
    """The smallest project sync for CoDuck: the project of the tests with the GitHub Project of the tests, which
    creates twins in the repository WORK; and after it the tables given."""
    return f'format = 1\n\n[project.coduck]\nproject = "{PROJECT}"\n\n[project.github]\nproject = "{SPEC}"\ncreate_in = "{WORK}"\n' + (f"\n{more}" if more else "")


def started(sync: gs.Sync, isolated, issues: dict[str, str], on_board: tuple[str, ...], more: str = "") -> Path:
    """A state repository with the product and the project of the tests, the issues given and those named on the
    board, and the project sync of the two with the tables given, registered; answers the state repository. The
    test makes the repositories and the GitHub Project first."""
    sf.seed(isolated, {f"products/{ONE}.md": sf.product("Work"), BOARD_FILE: board(*on_board)} | {f"issues/{name}.md": text for name, text in issues.items()})
    sync.registered(NAME, project_config(more))
    return sf.state_path(isolated)


def hub(sync: gs.Sync) -> None:
    """The two repositories and the GitHub Project of the tests."""
    sync.github.repo(WORK, assignable=(gh.LOGIN, "Mallard"), milestones=("1.9.0",))
    sync.github.repo(NOTES, assignable=(gh.LOGIN, "Mallard"), milestones=("1.9.0",))
    sync.github.project(SPEC, "Parser rewrite")


def report(sync: gs.Sync, cwd: Path, status: tuple[int, ...] = (0,)) -> dict:
    """One sync run that writes without asking; answers its report."""
    ran = sync.run(cwd, "gh", "sync", "run", "-j", "-y", NAME, timeout=120)
    assert ran.status in status, (ran.status, ran.out, ran.err)
    return json.loads(ran.out)


def asks(sync: gs.Sync, since: int) -> list[tuple[str, str | None]]:
    """What a look asked of the GitHub Project and its issues, of the requests that came after the first `since`:
    each list of items by its query, None for the whole list, once for all its pages; each request by node ids;
    and each read of an issue by its number, with its address."""
    found: list[tuple[str, str | None]] = []
    for one in sent(sync, since, "items", "memberships", "issue"):
        if one.op != "items":
            found.append((one.op, one.address))
        elif variables(one)["after"] is None:
            found.append((one.op, variables(one).get("query")))
    return found


def held(sync: gs.Sync) -> dict[str, bool]:
    """The issues that the GitHub Project holds an item of, each with whether that item is archived."""
    return {str(one["content"]): bool(one["archived"]) for one in sync.github.items_of(SPEC) if one["content"] is not None}


def archived(sync: gs.Sync, address: str, value: bool) -> None:
    """Archives the item of an issue in the GitHub Project as a colleague does there, or restores it."""
    with sync.github.changing() as kept:
        next(one for one in kept["projects"][SPEC]["items"] if one["content"] == address)["archived"] = value


def membership(found: dict) -> tuple[list[dict], list[dict]]:
    """What a report holds of the sync attribute projects: what was written to GitHub and what locally."""
    return [one for one in found["pushed"] if one["attribute"] == "projects"], [one for one in found["pulled"] if one["attribute"] == "projects"]


def big_project(sync: gs.Sync, holding: int = 30, size: int = 250) -> list[str]:
    """A GitHub Project of 250 items, or as many as given, issues of two repositories that are all in Todo: the
    first `holding` of them hold what `HELD` gives their place in a row of ten, and the others nothing. Answers
    their addresses."""
    hub(sync)
    return many(sync, SPEC, [{"repo": (WORK, NOTES)[number % 2], "title": f"Issue {number}", "status": "Todo"} | (HELD.get(number % 10, {}) if number < holding else {}) for number in range(size)])


def known_whole(repos: tuple[str, ...] = (WORK, NOTES)) -> None:
    """Gives the database of the test every issue of the repositories as GitHub lists them now, as a sync run keeps
    an issue it read, so that a look which lists every item takes each from there and reads none by its number."""
    db, github = syncdb.Db(), syncgithub.GitHub()
    for repo in repos:
        for found in github.changed(repo, None, None).issues:
            db.keep_remote(found, None)


def places(made: list[str], *wanted: int, holding: int = 30) -> set[str]:
    """The issues of `big_project` that hold what the places given of a row of ten hold."""
    return {address for number, address in enumerate(made[:holding]) if number % 10 in wanted}


def snake(github: str) -> str:
    """The filter of both sides on the local label snake, with the row that names its counterparts on GitHub."""
    return BOTH_FILTER + f'labels = {{ any = ["snake"] }}\n\n[[sync.value_mappings.labels]]\nlocal = "snake"\ngithub = {github}\n'


def team(choice: str, github: str = '["Mallard", "login-3"]', local: str = "team") -> str:
    """The filter of both sides on assignees as given, with the row by which the local name team, or the one
    given, stands for two logins on GitHub, or for those given."""
    return BOTH_FILTER + f'{choice}\n\n[[sync.value_mappings.assignees]]\nlocal = "{local}"\ngithub = {github}\n'


def release(github: str) -> str:
    """The filter of both sides on the local milestone release, with the row that names its titles on GitHub."""
    return BOTH_FILTER + f'milestone = ["release"]\n\n[[sync.value_mappings.milestone]]\nlocal = "release"\ngithub = {github}\n'


# A sync config by what it adds to the smallest project sync, the queries of the lists that its look asks for, None
# for the whole list, the places of a row of ten whose issues those lists hold, None for every item, and the places
# of those that are in its sync set of GitHub.
LOOKS: list[tuple[str, str, list[str | None], tuple[int, ...] | None, tuple[int, ...]]] = [
    ("every label of the github filter", GITHUB_FILTER + 'labels = { all = ["Python", "docs"] }\n', ['label:"Python" label:"docs"'], (2,), (2,)),
    ("any label of the github filter", GITHUB_FILTER + 'labels = { any = ["docs", "good first issue"] }\n', ['label:"docs","good first issue"'], (2, 3, 7), (2, 3, 7)),
    ("a label of both sides that keeps its name", BOTH_FILTER + 'labels = { any = ["DOCS"] }\n', ['label:"DOCS"'], (2, 3), (2, 3)),
    ("a label of both sides by its row", snake('"Docs"'), ['label:"Docs"'], (2, 3), (2, 3)),
    ("a label of both sides with two counterparts", snake('["docs", "good first issue"]'), [None], None, (2, 3, 7)),
    ("the labels of both filters", PYTHON + "\n" + BOTH_FILTER + 'labels = { all = ["docs"] }\n', ['label:"Python" label:"docs"'], (2,), (2,)),
    ("a label that holds a double quote", GITHUB_FILTER + "labels = { any = ['say \"hi\"', 'docs'] }\n", [None], None, (2, 3)),
    ("an issue status of closed issues", PYTHON + 'state = ["Done"]\n', ['label:"Python" is:closed'], (4,), (4,)),
    ("issue statuses of open issues", PYTHON + 'state = ["Todo", "In progress"]\n', ['label:"Python" is:open'], (1, 2, 6), (1, 2, 6)),
    ("issue statuses of open and of closed issues", PYTHON + 'state = ["Todo", "Done"]\n', ['label:"Python"'], (1, 2, 4, 6), (1, 2, 4, 6)),
    ("a local state of both sides", PYTHON + "\n" + BOTH_FILTER + 'state = ["complete"]\n', ['label:"Python"'], (1, 2, 4, 6), (4,)),
    ("one assignee", GITHUB_FILTER + 'assignees = { any = ["mallard"] }\n', ["assignee:mallard"], (5, 6), (5, 6)),
    ("any of two assignees", GITHUB_FILTER + f'assignees = {{ any = ["Mallard", "{gh.LOGIN}"] }}\n', [f"assignee:Mallard,{gh.LOGIN}"], (5, 6, 8), (5, 6, 8)),
    ("every one of two assignees", GITHUB_FILTER + f'assignees = {{ all = ["{gh.LOGIN}", "Mallard"] }}\n', [f"assignee:{gh.LOGIN} assignee:Mallard"], (), ()),
    ("the reviewer's name in the filter of both sides", BOTH_FILTER + f'assignees = {{ any = ["{REVIEWER}"] }}\n', [f"assignee:{gh.LOGIN}"], (8,), (8,)),
    ("any of eleven assignees", PYTHON + f"assignees = {{ any = {json.dumps(ELEVEN)} }}\n", ['label:"Python" assignee:' + ",".join(ELEVEN)], (6,), (6,)),
    ("assignees of both filters", GITHUB_FILTER + f'assignees = {{ any = ["Mallard", "login-3", "{gh.LOGIN}"] }}\n\n' + BOTH_FILTER + f'assignees = {{ any = ["{REVIEWER}"] }}\n', [f"assignee:Mallard,login-3,{gh.LOGIN} assignee:{gh.LOGIN}"], (8,), (8,)),
    ("every one of two names of both sides", BOTH_FILTER + f'assignees = {{ all = ["{REVIEWER}", "Mallard"] }}\n', [f"assignee:{gh.LOGIN} assignee:Mallard"], (), ()),
    ("any of two names of both sides, one with two logins", team(f'assignees = {{ any = ["team", "{REVIEWER}"] }}'), [None], None, (5, 6, 8)),
    ("any of two names of both sides, one of them the login of the other", team(f'assignees = {{ any = ["Mallard", "{REVIEWER}"] }}', f'["Mallard", "{gh.LOGIN}"]', "Mallard"), [None], None, (5, 6, 8)),
    ("every one of two names of both sides, one with two logins", team(f'assignees = {{ all = ["team", "{REVIEWER}"] }}'), [f"assignee:{gh.LOGIN}"], (8,), ()),
    ("a label, a state and an assignee", PYTHON + 'state = ["Todo"]\nassignees = { any = ["mallard"] }\n', ['label:"Python" is:open assignee:mallard'], (6,), (6,)),
    ("a milestone", GITHUB_FILTER + 'milestone = ["1.9.0"]\n', ['milestone:"1.9.0"'], (6,), (6,)),
    ("one of two milestones and a label", PYTHON + 'milestone = ["2.0.0", "1.9.0"]\n', ['label:"Python" milestone:"2.0.0","1.9.0"'], (6,), (6,)),
    ("a milestone of both sides", BOTH_FILTER + 'milestone = ["1.9.0"]\n', ['milestone:"1.9.0"'], (6,), (6,)),
    ("a milestone of both sides by its row", release('"1.9.0"'), ['milestone:"1.9.0"'], (6,), (6,)),
    ("a milestone of both sides with two titles", release('["1.9.0", "2.0.0"]'), [None], None, (6,)),
    ("milestones of both filters with one title in common", GITHUB_FILTER + 'milestone = ["2.0.0", "1.9.0"]\n\n' + BOTH_FILTER + 'milestone = ["1.9.0", "3.0.0"]\n', ['milestone:"1.9.0"'], (6,), (6,)),
    ("milestones of both filters with no title in common", GITHUB_FILTER + 'milestone = ["1.9.0"]\n\n' + BOTH_FILTER + 'milestone = ["2.0.0"]\n', [None], None, ()),
    ("a milestone that holds a double quote", GITHUB_FILTER + "milestone = ['say \"hi\"', '1.9.0']\n", [None], None, (6,)),
    ("an author", GITHUB_FILTER + 'author = ["Teal"]\n', [None], None, (8,)),
    ("an author and a label", GITHUB_FILTER + 'labels = { any = ["docs"] }\nauthor = ["mallard", "Teal"]\n', ['label:"docs"'], (2, 3), ()),
]
# The local issues of the looks, all on the board, with what the twin of each is: an item that holds a label, an
# assignee and a milestone, an item that holds nothing, an issue that is no item, and none.
ON_BOARD = ("1-holds-much", "2-holds-nothing", "3-twin-is-no-item", "4-no-twin")


@pytest.mark.parametrize(("more", "queries", "listed", "passing"), [case[1:] for case in LOOKS], ids=[case[0] for case in LOOKS])
def test_a_look_asks_for_the_items_its_filters_can_pass_and_plans_as_the_whole_list_does(sync, isolated, monkeypatch, more: str, queries: list[str | None], listed: tuple[int, ...] | None, passing: tuple[int, ...]):
    """Rules 860 to 863: a look of a project sync sends the filters of its sync config as the query of the list of
    items, as far as the qualifiers that were tried on GitHub take them, and its plan is the plan that the whole
    list of the GitHub Project gives: the same five sets, the same steps and the same merge of the project. A
    choice of every label is a `label:` for each, and one of any label one `label:` with every name; a local label
    of the filter of both sides goes as the one label on GitHub that its row names, and is not sent where the row
    names two; a label that holds a double quote is not sent; the state of the GitHub filter is `is:open` or
    `is:closed` where every state it passes is that, and the states of the filter of both sides are not sent; a
    choice of any assignee is one `assignee:` with every login, however many, and one of every assignee an
    `assignee:` for each; the reviewer's name goes as the login it stands for; where both filters name assignees
    both are sent; a choice of any with a local name that stands for two logins is not sent, and of a choice of
    every such a name is left out; a milestone is one `milestone:` with every title, and is not sent where a title
    holds a double quote; a local milestone of the filter of both sides goes as the one title that its row names,
    and is not sent where the row names two; where both filters name milestones the titles that both name are
    sent, and no milestone where there is none; and an author is never sent, so that a sync config which names nothing else reads the
    whole list, and asks about no issue by its node id.

    The GitHub Project holds 250 items of which a few pass, and 40 where the look reads the whole list. The look
    reads by its number each item that its lists hold, once, and beside them only the twins that the local issues
    of the sync set name and that the database does not hold, as before. A twin that the lists lack is asked about
    by its node id, and is an item where GitHub says so: it is not put into the GitHub Project a second time, while
    a twin that is no item is put in. The plan of the whole list is made once the database holds every issue of
    the two repositories as GitHub lists it, so that it reads none by its number."""
    made = big_project(sync, size=40 if listed is None else 250)
    outside = sync.github.issue(WORK, "No item", status="Todo")
    twins = {"1-holds-much": made[6], "2-holds-nothing": made[9], "3-twin-is-no-item": outside}
    titles = {"1-holds-much": "Issue 6", "2-holds-nothing": "Issue 9", "3-twin-is-no-item": "No item", "4-no-twin": "No twin"}
    started(sync, isolated, {name: issue(titles[name], twin=twins.get(name)) for name in ON_BOARD}, ON_BOARD, more)
    before = len(sync.github.requests())

    plan, _ = syncrun.plan_of(NAME)
    asked = asks(sync, before)
    known_whole()
    after = len(sync.github.requests())
    monkeypatch.setattr(syncrun, "item_queries", lambda sides: (None,))
    whole, _ = syncrun.plan_of(NAME)

    named = {twins[key] for key in plan.sets.local if key in twins}
    held_by_lists = set(made) if listed is None else places(made, *listed)
    assert [what for op, what in asked if op == "items"] == queries
    assert (plan.sets, plan.steps) == (whole.sets, whole.steps)
    assert syncplan.membership(plan.world, plan.reading, plan.sets) == syncplan.membership(whole.world, whole.reading, whole.sets)
    assert plan.sets.gh == places(made, *passing)
    assert sorted(str(what) for op, what in asked if op == "issue") == sorted(held_by_lists | named)
    assert [op for op, _ in asked if op == "memberships"] == ["memberships"] * (listed is not None and bool(named - held_by_lists))
    assert [(step.step, step.local, step.github, step.where) for step in plan.steps if step.step in syncplan.MEMBERSHIP] == [("put-in", "3-twin-is-no-item", outside, SPEC)] * ("3-twin-is-no-item" in plan.sets.local)
    assert asks(sync, after) == [("items", None)] + [("issue", outside)] * ("3-twin-is-no-item" in plan.sets.local)


def three_python(sync: gs.Sync) -> tuple[str, str, str]:
    """Three issues with the label Python, in two repositories, and one without it, all items of the GitHub
    Project; answers the three."""
    hub(sync)
    found = (sync.github.issue(WORK, "Fold accents", status="Todo", labels=["Python"]), sync.github.issue(NOTES, "Sort by date", status="Todo", labels=["python"]), sync.github.issue(WORK, "Dark mode", status="Todo", labels=["Python"]))
    for address in (*found, sync.github.issue(WORK, "Told long ago", status="Todo")):
        sync.github.item(SPEC, address)
    return found


def test_a_twin_that_loses_its_label_is_asked_about_read_and_leaves_the_sync_set_as_an_item(sync, isolated, tmp_path):
    """Rule 862: a twin that loses the label a filter names passes the query no more, so the list of items lacks it
    while it is an item still. The look asks about it by its node id, finds that it changed, and reads it by its
    number: the change arrives at its local issue, the pair leaves the sync sets as it does where the whole list is
    read, and no step takes the issue out of the project on either side. A later look asks about it again, with
    one request, and reads nothing."""
    first, second, third = three_python(sync)
    store = started(sync, isolated, {}, (), BOTH_FILTER + 'labels = { any = ["Python"] }\n')
    made = report(sync, tmp_path)
    new = {one["github"]: one["local"] for one in made["created"]["local"]}
    query = ("items", 'label:"Python"')

    sync.github.edit(first, labels=[])
    asked = len(sync.github.requests())
    lost = report(sync, tmp_path)
    after_lost = asks(sync, asked)
    asked = len(sync.github.requests())
    quiet = report(sync, tmp_path)

    assert sorted(new) == sorted([first, second, third])
    assert after_lost[:3] == [query, ("memberships", None), ("issue", first)] and [what for op, what in after_lost if op == "issue"] == [first]
    assert [(one["local"], one["attribute"], one["to"]) for one in lost["pulled"]] == [(new[first], "labels", [])]
    assert (membership(lost), lost["left"]) == (([], []), [{"local": new[first], "github": first}])
    assert (held(sync), sf.file_at(store, BOARD_FILE)) == (dict.fromkeys([first, second, third, f"{WORK}#3"], False), board(*(new[address] for address in sorted(new, key=syncplan.order))))
    assert (asks(sync, asked), quiet["pulled"], quiet["pushed"], quiet["left"]) == ([query, ("memberships", None)], [], [], [])
    assert sent(sync, 0, *ITEM_WRITES) == [] and (lost["status"], quiet["status"]) == (0, 0)


def test_a_twin_taken_out_of_the_github_project_is_told_from_one_the_list_lacks(sync, isolated, tmp_path):
    """Rule 862: a look never takes an issue for no item because a list that was asked with a query lacks it. A twin
    whose item a colleague archives, and one whose item is deleted, is in no list either: the look asks about both
    by their node ids, GitHub says that neither is an item that is not archived, and the steps are those of a look
    at the whole list: each local issue is taken off the board. Put back, the two are in the list again and their
    issues go back onto the board. Nothing is read by its number for this, and nothing is written to the GitHub
    Project."""
    first, second, third = three_python(sync)
    store = started(sync, isolated, {}, (), PYTHON)
    made = report(sync, tmp_path)
    new = {one["github"]: one["local"] for one in made["created"]["local"]}
    query = ("items", 'label:"Python"')

    archived(sync, first, True)
    with sync.github.changing() as kept:
        kept["projects"][SPEC]["items"] = [one for one in kept["projects"][SPEC]["items"] if one["content"] != second]
    asked = len(sync.github.requests())
    taken = report(sync, tmp_path)
    after_taken, off = asks(sync, asked), sf.file_at(store, BOARD_FILE)
    archived(sync, first, False)
    sync.github.item(SPEC, second)
    asked = len(sync.github.requests())
    back = report(sync, tmp_path)

    assert membership(taken) == ([], [{"local": new[address], "github": address, "attribute": "projects", "from": True, "to": False} for address in sorted((first, second), key=lambda address: syncplan.order(new[address]))])
    assert (after_taken[:2], [op for op, _ in after_taken if op == "issue"], off) == ([query, ("memberships", None)], [], board(new[third]))
    assert membership(back) == ([], [{"local": new[address], "github": address, "attribute": "projects", "from": False, "to": True} for address in sorted((first, second), key=lambda address: syncplan.order(new[address]))])
    assert ([op for op, _ in asks(sync, asked) if op == "issue"], sorted(sf.file_at(store, BOARD_FILE).splitlines())) == ([], sorted(board(*new.values()).splitlines()))
    assert sent(sync, 0, *ITEM_WRITES) == [] and (taken["status"], back["status"]) == (0, 0)


def test_a_local_issue_whose_twin_the_list_lacks_is_not_put_into_the_github_project_a_second_time(sync, isolated, tmp_path):
    """Rule 862: a local issue of the board whose twin does not pass the filter on GitHub. Its twin is an item, and
    the list of items lacks it. The look reads a twin that the database does not hold by its number, as before, and
    asks about it by the node id of that read: GitHub says that it is an item, so no step puts it into the GitHub
    Project. The same holds for the twin that a sync run creates for a local issue of the board, which holds no
    label of the filter: the look after the create asks about it and adds no second item."""
    hub(sync)
    twin = sync.github.issue(NOTES, "Fold accents", status="Todo")
    item = sync.github.item(SPEC, twin)
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", twin=twin), "2-sort-by-date": issue("Sort by date")}, ("1-fold-accents", "2-sort-by-date"), PYTHON)
    asked = len(sync.github.requests())

    found = report(sync, tmp_path)
    first_look = asks(sync, asked)
    asked = len(sync.github.requests())
    again = report(sync, tmp_path)

    created = f"{WORK}#1"
    assert first_look[:3] == [("items", 'label:"Python"'), ("issue", twin), ("memberships", None)]
    assert (found["created"]["github"], membership(found)) == ([{"local": "2-sort-by-date", "github": created, "where": WORK}], ([], []))
    assert [one.op for one in sent(sync, 0, *ITEM_WRITES)] == ["add-item"] and variables(sent(sync, 0, "add-item")[0])["content"] == sync.github.state_of(created)["node_id"]
    assert (held(sync), [one["id"] for one in sync.github.items_of(SPEC)][:1], len(sync.github.items_of(SPEC))) == ({twin: False, created: False}, [item], 2)
    assert (asks(sync, asked), membership(again), again["created"]) == ([("items", 'label:"Python"'), ("memberships", None)], ([], []), {"local": [], "github": []})
    assert sf.file_at(store, BOARD_FILE) == board("1-fold-accents", "2-sort-by-date")


def test_a_pair_outside_the_sync_sets_is_asked_about_so_that_its_sync_base_of_the_project_stays(sync, isolated, tmp_path):
    """Rule 862: a pair whose local issue the user took off the board and whose twin lost the label of the filter
    is in no sync set, and the list of items lacks its twin. The look asks about the twin all the same, since the
    pairs cache keeps the sync base of the project for the pair: GitHub says that it is an item, so the sync base
    stays as it is, and is not taken for a pair whose two issues both left the project. Once the twin holds the
    label again, the plan reads that the local issue left the project, and takes the twin out, as a look at the
    whole list does."""
    first, second, third = three_python(sync)
    store = started(sync, isolated, {}, (), PYTHON)
    made = report(sync, tmp_path)
    new = {one["github"]: one["local"] for one in made["created"]["local"]}

    sf.hand_commit(store, {BOARD_FILE: board(new[second], new[third])}, when=None)
    sync.github.edit(first, labels=[])
    asked = len(sync.github.requests())
    outside = report(sync, tmp_path)
    after_outside = asks(sync, asked)
    sync.github.edit(first, labels=["Python"])
    labelled = report(sync, tmp_path)

    assert (after_outside[:3], membership(outside)) == ([("items", 'label:"Python"'), ("memberships", None), ("issue", first)], ([], []))
    assert membership(labelled) == ([{"local": new[first], "github": first, "attribute": "projects", "from": True, "to": False}], [])
    assert (held(sync)[first], sf.file_at(store, BOARD_FILE)) == (True, board(new[second], new[third]))


def test_a_twin_that_moved_or_is_gone_is_read_by_its_number_where_the_list_lacks_it(sync, isolated, tmp_path):
    """Rule 862: the request by node ids says where an issue is now. A twin that the list lacks and that was
    transferred is in another repository under its node id, and one that was deleted is answered as none: the look
    reads each by its number, as it reads a twin, so that the first is followed, stays an item and gets no second
    local issue, and the second is gone, with no new twin made for its local issue."""
    first, second, third = three_python(sync)
    store = started(sync, isolated, {}, (), PYTHON)
    made = report(sync, tmp_path)
    new = {one["github"]: one["local"] for one in made["created"]["local"]}

    sync.github.edit(first, labels=[])
    moved = sync.github.transfer(first, NOTES)
    sync.github.delete(third)
    asked = len(sync.github.requests())
    found = report(sync, tmp_path, status=(0, 1, 3))
    after = asks(sync, asked)

    assert after[:2] == [("items", 'label:"Python"'), ("memberships", None)] and sorted(after[2:4]) == [("issue", first), ("issue", third)]
    assert (found["moved"], found["created"], membership(found)) == ([{"local": new[first], "from": first, "to": moved}], {"local": [], "github": []}, ([], []))
    assert [(one["kind"], one["local"], one["github"]) for one in found["open_items"]] == [("gone", new[third], third)]
    assert (held(sync), sf.file_at(store, f"issues/{new[first]}.md").count(f"twin: {moved}")) == ({moved: False, second: False, f"{WORK}#3": False}, 1)
    assert sent(sync, 0, "create", *ITEM_WRITES) == []


def test_a_look_with_nothing_changed_asks_for_the_list_and_reads_nothing_by_number(sync, isolated, tmp_path):
    """Rules 860 and 862: on a GitHub Project of 250 items of which two pass, the first look sends one list and
    reads the two issues by their numbers. A look after which nothing changed sends that list and nothing else of
    the GitHub Project, and so does one after a colleague changed an item that passes nothing. Once a twin passes
    the query no more, the look asks about it by its node id and reads it by its number, since it changed; from
    then on a look with nothing changed sends the list and one request by node ids, and reads nothing by number.
    Such a sync run sends three or four requests in all, whatever the GitHub Project holds."""
    made = big_project(sync, holding=20)
    first, second = made[2], made[12]
    started(sync, isolated, {}, (), GITHUB_FILTER + 'labels = { all = ["Python", "docs"] }\n')
    query = ("items", 'label:"Python" label:"docs"')
    looks: list[list[tuple[str, str | None]]] = []
    every: list[list[str]] = []

    def run() -> dict:
        asked = len(sync.github.requests())
        found = report(sync, tmp_path)
        looks.append(asks(sync, asked))
        every.append([one.op for one in sync.github.requests()[asked:]])
        return found

    created = run()
    run()
    sync.github.edit(made[9], title="Issue 9, renamed")
    run()
    sync.github.edit(first, labels=["Python"])
    lost = run()
    run()

    assert sorted(one["github"] for one in created["created"]["local"]) == sorted([first, second])
    assert looks[0][:3] == [query, ("issue", first), ("issue", second)] and [what for op, what in looks[0] if op == "issue"] == [first, second]
    assert looks[1:3] == [[query], [query]]
    assert looks[3][:3] == [query, ("memberships", None), ("issue", first)] and [(one["attribute"], one["to"]) for one in lost["pulled"]] == [("labels", ["python"])]
    assert looks[4] == [query, ("memberships", None)]
    assert (every[1], every[2], every[4]) == (["user", "project", "items"], ["user", "project", "items"], ["user", "project", "items", "memberships"])


def test_a_sync_config_with_nothing_to_send_asks_what_it_asked_before(sync, isolated, tmp_path):
    """Rule 863: a project sync whose filters name nothing that a query of items can hold, as one that names an
    author alone, reads the whole list of items at every look, reads by its number each issue of it whose update
    time moved and each twin of a local issue of its sync set that is no item, and asks about no issue by its node
    id: an issue that the whole list lacks is no item."""
    hub(sync)
    in_set, other, twin = sync.github.issue(WORK, "Fold accents", status="Todo", author="Teal"), sync.github.issue(NOTES, "Sort by date", status="Todo"), sync.github.issue(WORK, "Dark mode", status="Todo")
    for address in (in_set, other):
        sync.github.item(SPEC, address)
    started(sync, isolated, {"1-dark-mode": issue("Dark mode", twin=twin)}, (), GITHUB_FILTER + 'author = ["Teal"]\n')
    asked = len(sync.github.requests())

    found = report(sync, tmp_path)
    first_look = asks(sync, asked)
    asked = len(sync.github.requests())
    quiet = report(sync, tmp_path)

    assert first_look[:3] == [("items", None), ("issue", in_set), ("issue", other)]
    assert ([one["github"] for one in found["created"]["local"]], quiet["created"]) == ([in_set], {"local": [], "github": []})
    assert asks(sync, asked) == [("items", None)] and sent(sync, 0, "memberships") == []


def test_a_look_asks_about_no_issue_that_the_database_holds_as_an_item_outside_the_sync_set(sync, isolated, tmp_path):
    """Rule 862: what a look asks about by node ids follows the sync set, whatever the database holds. A project
    sync that read the whole list of a GitHub Project of 250 items holds each of them as an item. Once it has a
    filter on a label, a look lists the items that hold the label and asks about none of the others: of the issues
    that the database holds as items, only one that passed the filters when it was last read and that the list
    lacks is asked about, here the one that lost the label since, in one request, and it is read by its number.
    The look after it, with nothing changed, sends the list alone."""
    made = big_project(sync, holding=20)
    lost = made[1]
    started(sync, isolated, {}, (), PYTHON)
    db, github = syncdb.Db(), syncgithub.GitHub()
    for repo in (WORK, NOTES):
        for found in github.changed(repo, None, None).issues:
            db.keep_remote(replace(found, projects=frozenset({SPEC})), None)
    sync.github.edit(lost, labels=[])
    query = ("items", 'label:"Python"')
    asked = len(sync.github.requests())

    first = report(sync, tmp_path)
    first_look = asks(sync, asked)
    asked = len(sync.github.requests())
    report(sync, tmp_path)

    assert sorted(one["github"] for one in first["created"]["local"]) == sorted(places(made, 1, 2, 4, 6, holding=20) - {lost})
    assert first_look[:3] == [query, ("memberships", None), ("issue", lost)] and [what for op, what in first_look if op == "issue"] == [lost]
    assert [variables(one) for one in sent(sync, 0, "memberships")] == [{"ids": [sync.github.state_of(lost)["node_id"]]}]
    assert asks(sync, asked) == [query]


def test_an_issue_that_a_query_selects_and_the_filters_do_not_pass_is_not_asked_about(sync, isolated, tmp_path):
    """Rule 862: a query may select more than the filters pass, so a look reads issues that get no local issue, and
    the database holds each as an item of the GitHub Project. Such an issue is in no sync set by the values the
    database holds, so once it passes the query no more, no look asks about it: should it pass the filters later,
    the list holds it. The plan is as before."""
    hub(sync)
    todo, done = sync.github.issue(WORK, "Fold accents", status="Todo", labels=["Python"]), sync.github.issue(WORK, "Sort by date", status="Done", labels=["Python"])
    for address in (todo, done):
        sync.github.item(SPEC, address)
    started(sync, isolated, {}, (), PYTHON + "\n" + BOTH_FILTER + 'state = ["complete"]\n')
    query = ("items", 'label:"Python"')
    made = report(sync, tmp_path)

    sync.github.edit(todo, labels=[])
    asked = len(sync.github.requests())
    after = report(sync, tmp_path)
    first_look = asks(sync, asked)
    sync.github.edit(todo, labels=["Python"], status="Done")
    asked = len(sync.github.requests())
    back = report(sync, tmp_path)

    assert ([one["github"] for one in made["created"]["local"]], after["created"], after["pulled"]) == ([done], {"local": [], "github": []}, [])
    assert first_look == [query] and sent(sync, 0, "memberships") == []
    assert asks(sync, asked)[:2] == [query, ("issue", todo)] and [one["github"] for one in back["created"]["local"]] == [todo]


def test_a_look_asks_about_the_issues_that_its_plan_reads_as_items_or_as_none(sync, isolated):
    """Rule 862: the issues that a project sync knows as issues of its GitHub Project, which a look asks about
    where its lists lack them: the twin of a local issue of the sync set; the twin of a pair whose sync base of the
    project the pairs cache keeps for this sync config, whatever that base says, and of a local issue with a
    failure of a step of its project, since a plan reads of those whether the twin is an item, also for a local
    issue in no sync set; and an issue that the database holds as an item of the GitHub Project with values that
    pass the filters. Not among them are the twin of a local issue outside the sync set that has neither, a pair of
    which only another project sync keeps such a sync base, an issue that the database holds as an item of another
    GitHub Project, and one that it holds as an item of this one with values that the filters do not pass. Only a
    twin of the sync set is read by its number where the database does not hold it."""
    hub(sync)
    names = ("1-in-the-sync-set", "2-paired-in", "3-paired-out", "4-failing", "5-of-another-sync", "6-plain")
    twins = {name: f"{NOTES}#{number}" for number, name in enumerate(names, 1)}
    files = {name: issue(name, "todo" if name == names[0] else "proposed", twin=twin) for name, twin in twins.items()}
    started(sync, isolated, files, names[:1], PYTHON)
    sides = syncrun.sides_of(NAME, *syncrun.at_home(NAME))
    slot, other = f"projects {PROJECT} {SPEC}", f"projects 9-other {OTHER_SPEC}"
    for name, base in ((names[1], {slot: Base(True, True)}), (names[2], {slot: Base(False, False)}), (names[4], {other: Base(True, True)})):
        sides.db.keep_pair(sides.store.key, Cached(name, twins[name], base, None))
    sides.db.fail(sides.store.key, names[3], slot, "GitHub answered 403", False, True)
    sides.db.fail(sides.store.key, names[5], other, "GitHub answered 403", False, True)
    for address, spec, labels in ((f"{WORK}#7", SPEC, {"python"}), (f"{WORK}#8", OTHER_SPEC, {"python"}), (f"{WORK}#9", SPEC, {"docs"})):
        sides.db.keep_remote(Remote(address, {"title": "Kept", "labels": frozenset(labels)}, f"I_{address}", gh.LOGIN, "2026-12-15T16:03:35Z", frozenset({spec})), None)

    known, selected = syncrun.known_to(sides, sides.store.read(), sides.db.pairs(sides.store.key))

    assert (known, selected) == ({twins[names[0]], twins[names[1]], twins[names[2]], twins[names[3]], f"{WORK}#7"}, {twins[names[0]]})
