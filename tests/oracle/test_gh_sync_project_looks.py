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

from pathlib import Path

import pytest

import ghapi
import ghfixtures as gh
import ghsyncfixtures as gs
from coduck import syncgithub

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
    ((["Python"],), "all", None, 'label:"Python"'),
    ((["Python", "docs"],), "all", None, 'label:"Python","docs"'),
    ((["Python"], ["docs"]), "all", None, 'label:"Python" label:"docs"'),
    ((["good first issue"], ["a", "b"]), "open", "mallard", 'label:"good first issue" label:"a","b" is:open assignee:mallard'),
    ((), "closed", None, "is:closed"),
    ((), "all", "drake-2", "assignee:drake-2"),
    ((), "all", None, None),
]


@pytest.mark.parametrize(("labels", "state", "assignee", "query"), LABELS, ids=[str(query) for *_, query in LABELS])
def test_a_query_names_labels_a_state_and_one_assignee_in_the_words_that_were_tried(labels, state: str, assignee: str | None, query: str | None):
    """Rules 860 and 861: the query of a list of items is made of the three qualifiers that were tried on GitHub
    and of no other: `label:` once for each group of labels of which an item must hold one, the names in quotes
    with commas between them; `is:open` or `is:closed`; and `assignee:` with one login. Where nothing is given
    there is no query, which asks for the whole list."""
    assert syncgithub.item_query(labels, state, assignee) == query


@pytest.mark.parametrize(("labels", "state", "assignee"), [((['say "hi"'],), "all", None), ((["a,b"],), "all", None), (([],), "all", None), ((), "merged", None), ((), "all", "two logins"), ((), "all", 'a"b')])
def test_a_query_never_names_what_was_not_tried_on_github(labels, state: str, assignee: str | None):
    """Rule 861: a label whose name holds a double quote or a comma, a login of other letters than GitHub gives
    one, and a state that is neither open nor closed are in no query: the query is refused, and never sent."""
    with pytest.raises(ValueError, match="no labels, state and assignee that a query of items can name"):
        syncgithub.item_query(labels, state, assignee)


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
