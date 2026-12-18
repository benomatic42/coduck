"""What the build of the side of GitHub of the GitHub sync decides that the tests of rules 685 to 698 leave open,
and the stand-in for GitHub held to what GitHub was seen to do.

The stand-in, tests/ghapi.py behind the gh of tests/ghfixtures.py: a write that carries a condition is refused as
a bad request and changes nothing, while the same write without one goes through and a read with its tag is not
modified; a create with an assignee who cannot be assigned, and an update with a milestone that does not exist, are
refused as a whole; an add of assignees leaves out a login that cannot be assigned and gives no error; a label the
repository lacks is created on first use, or left out where the repository creates none; a label and a login are
known without regard to case, rule 814, so that a label added in another case than the repository's attaches the
repository's label, and a login is answered as its account spells it; a new issue is in
Backlog, Done closes it as completed, opening it by its state alone puts it back in Backlog, and Duplicate is
refused; a deleted issue answers 410, a transferred one the issue at its new place or 301, one of a hidden
repository 404; a list holds pull requests, is limited to a time and comes in pages of 100, the list of a
repository's issues by cursors, as GitHub pages it, where a page number is refused as GitHub refuses one deep into
a long list; that list takes the parameters GitHub's takes, labels, a milestone by its number, an assignee, a
creator and a state, rule 850; an answer of 304 is not
counted; anything the GitHub sync does not send is answered 400 and found by the check after the test, and so are
a start of gh api that is no request as the GitHub sync makes one and a request the stand-in fails on; and a test
can have a request refused, a new issue missing from the next lists, and the command killed before or after a
request.

The side of GitHub: which failure goes away and which stays, with GitHub's words; the state of an issue without an
issue status; the issue statuses of a repository, read when first needed and again where an issue names one the
list lacks, each known by its name; the login and its scopes, asked once;
a list whose pages moved while it was read, which is read again, one whose answer names as the next page a request
already sent, which is refused, and the address marked next among several; a twin named in another case than GitHub's, one
that is a pull request, and a write answered with the issue at another place; what is read of a repository, a
milestone, an assignee and a GitHub Project with its items; and gh.api reading an answer that gh printed after
another line, with a header twice and with a body that is no JSON."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
import urllib.parse
from collections.abc import Callable, Mapping
from pathlib import Path

import pytest

import ghapi
import ghfixtures as gh
import system
from coduck import gh as coduck_gh
from coduck import syncgithub
from coduck.syncvalues import Status

DOUBLE = "-" * 2
REPO = "pond/ducks"
OTHER = "pond/geese"
PROJECT = "orgs/pond/projects/7"
# The eight issue statuses as the list of a repository gives them: GitHub's GraphQL API names no number for one.
EIGHT = (
    Status("S_1", None, "Draft", "backlog"),
    Status("S_2", None, "Backlog", "backlog"),
    Status("S_3", None, "Todo", "planned"),
    Status("S_4", None, "In progress", "started"),
    Status("S_5", None, "In review", "started"),
    Status("S_6", None, "Done", "completed"),
    Status("S_7", None, "Not planned", "not_planned"),
    Status("S_8", None, "Duplicate", "duplicate"),
)
# A child Python that creates an issue through the side of GitHub and prints its address.
CREATING = "import sys\nfrom coduck import syncgithub\nprint(syncgithub.GitHub().create(sys.argv[1], 'Keep the split', '', [], [], None).address)\n"


@pytest.fixture
def stand_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> gh.Gh:
    made = gh.stand_in(tmp_path / "gh")
    for name, value in made.env().items():
        monkeypatch.setenv(name, value)
    return made


@pytest.fixture
def hub(stand_in: gh.Gh) -> gh.GitHub:
    made = gh.GitHub(stand_in.folder)
    made.repo(REPO)
    return made


@pytest.fixture
def github(hub: gh.GitHub) -> syncgithub.GitHub:
    return syncgithub.GitHub()


def sent(hub: gh.GitHub, *ops: str) -> list[gh.Request]:
    return [one for one in hub.requests() if one.op in ops]


def started(stand_in: gh.Gh, *args: str, body: object = None) -> subprocess.CompletedProcess[bytes]:
    """One start of the stand-in's gh api with the arguments, the body as JSON on its standard input."""
    return subprocess.run([str(stand_in.program), "api", *args], input=None if body is None else json.dumps(body).encode(), stdin=subprocess.DEVNULL if body is None else None, capture_output=True, timeout=60, check=False)


# The stand-in: the form of gh api -i.


def test_the_stand_in_prints_what_gh_api_prints_and_ends_as_gh_does(stand_in, hub):
    """The status line, the headers in order, an empty line and the body on standard output; exit 0 below 300, and
    else 1 with one line on standard error, as gh was seen to end for an answer of 304 and for one of 404."""
    hub.issue(REPO, "Keep the split")

    read = started(stand_in, "-i", "-X", "GET", f"repos/{REPO}/issues/1")
    head, _, body = read.stdout.partition(b"\r\n\r\n")
    tag = next(line.partition(b": ")[2].decode() for line in head.split(b"\r\n") if line.startswith(b"Etag: "))
    same = started(stand_in, "-i", "-X", "GET", "-H", f"If-None-Match: {tag}", f"repos/{REPO}/issues/1")
    missing = started(stand_in, "-i", "-X", "GET", f"repos/{REPO}/issues/9")

    assert (read.returncode, read.stderr) == (0, b"")
    assert head.split(b"\r\n")[0] == b"HTTP/2.0 200 OK"
    assert [line.partition(b":")[0] for line in head.split(b"\r\n")[1:]] == [b"Content-Type", b"Etag", b"X-Oauth-Scopes", b"X-Ratelimit-Remaining"]
    assert json.loads(body)["title"] == "Keep the split"
    assert (same.returncode, same.stderr) == (1, b"gh: HTTP 304\n")
    assert same.stdout.startswith(b"HTTP/2.0 304 Not Modified\r\n") and same.stdout.endswith(b"\r\n\r\n")
    assert (missing.returncode, missing.stderr) == (1, b"gh: Not Found (HTTP 404)\n")
    assert missing.stdout.startswith(b"HTTP/2.0 404 Not Found\r\n") and json.loads(missing.stdout.partition(b"\r\n\r\n")[2])["message"] == "Not Found"


@pytest.mark.parametrize("args", [("-X", "GET", "user"), ("-i", "-X", "GET"), ("-i", DOUBLE + "paginate", "user"), ("-i", "-X", "GET", "user", "more")])
def test_the_stand_in_ends_with_64_for_a_start_the_github_sync_never_makes_and_notes_it(stand_in, hub, args: tuple[str, ...]):
    """gh itself would send such a start to GitHub, and the side of GitHub reads a gh that printed no answer as a
    failure that goes away. So the start is noted, and the check after the test names it."""
    done = started(stand_in, *args)

    assert (done.returncode, done.stdout) == (gh.UNKNOWN, b"")
    assert done.stderr.startswith(b"the stand-in for gh does not know: api ")
    assert [(one.op, one.path, one.status) for one in hub.requests()] == [("unknown", " ".join(args), 0)]
    assert hub.unsent() == [f"gh api {' '.join(args)}: it is no start of gh api as the GitHub sync makes one"]
    hub.on_purpose = True


def test_a_request_the_stand_in_fails_on_is_noted_and_found_after_the_test(hub, github):
    """A request that the stand-in cannot answer for an error of its own gets no answer, which the side of GitHub
    reads as a failure that goes away. The request is noted with the error and changes nothing, and the check
    after the test names it."""
    hub.issue(REPO, "Keep the split")
    with hub.changing() as held:
        del held["remaining"]
    before = hub.holds()

    with pytest.raises(syncgithub.Passing, match="KeyError: 'remaining'"):
        github.update(f"{REPO}#1", {"title": "Keep the split's height"})

    (noted,) = hub.requests()
    assert (noted.op, noted.path, noted.status, noted.failed) == ("update", f"repos/{REPO}/issues/1", 0, "KeyError: 'remaining'")
    assert hub.holds() == before
    assert hub.unsent() == [f"PATCH repos/{REPO}/issues/1: the stand-in for GitHub failed on it: KeyError: 'remaining'"]
    hub.on_purpose = True


def test_a_list_since_a_time_that_is_none_is_refused_as_github_refuses_it(hub, github):
    with pytest.raises(syncgithub.Refusal) as refused:
        github.changed(REPO, "yesterday", None)

    assert (refused.value.status, refused.value.answer) == (422, "Validation Failed: since invalid")
    assert [(one.op, one.status) for one in hub.requests()] == [("issues", 422)]


def test_the_stand_in_still_answers_gh_pr_as_before(stand_in, hub):
    """The branch of gh api takes nothing from the stand-in of gh pr: a start it does not answer still ends with
    64, and still notes what it could read of its standard input."""
    done = subprocess.run([str(stand_in.program), "pr", "list"], input=b"typed", capture_output=True, timeout=60, check=False)

    assert done.returncode == gh.UNKNOWN
    assert [(start.args, start.stdin) for start in stand_in.starts()] == [(["pr", "list"], "typed")]


# The stand-in: what GitHub refuses and leaves out.


@pytest.mark.parametrize("condition", ['If-Match: W/"TAG"', 'If-None-Match: W/"never"', "If-Unmodified-Since: Thu, 01 Jan 2026 00:00:00 GMT"])
def test_a_write_that_carries_a_condition_is_refused_as_a_bad_request_and_changes_nothing(stand_in, hub, condition: str):
    """GitHub takes no write on the condition of what was read: with the tag of the issue as it is, with a tag that
    cannot match and with a time before its last change, the update is refused, and without one it goes through; a
    read with the tag is not modified."""
    twin = hub.issue(REPO, "Keep the split")
    tag = coduck_gh.api("GET", f"repos/{REPO}/issues/1").headers["etag"]
    name, _, value = condition.replace('W/"TAG"', tag).partition(": ")

    refused = coduck_gh.api("PATCH", f"repos/{REPO}/issues/1", {"title": "Keep the split's height"}, {name: value})
    unchanged = hub.state_of(twin)["title"]
    read = coduck_gh.api("GET", f"repos/{REPO}/issues/1", headers={"If-None-Match": tag})
    taken = coduck_gh.api("PATCH", f"repos/{REPO}/issues/1", {"title": "Keep the split's height"})

    assert (refused.status, refused.body) == (400, {"message": "Bad Request", "errors": ["Conditional request headers are not allowed in unsafe requests unless supported by the endpoint"], "status": "400"})
    assert unchanged == "Keep the split"
    assert read.status == 304
    assert (taken.status, hub.state_of(twin)["title"]) == (200, "Keep the split's height")


@pytest.mark.parametrize("login", ["nobody-of-that-name", "teal"])
def test_a_create_with_an_assignee_who_cannot_be_assigned_is_refused_and_makes_nothing(hub, github, login: str):
    with pytest.raises(syncgithub.Refusal) as refused:
        github.create(REPO, "Keep the split", "", ["bug"], [gh.LOGIN, login], None)

    assert (refused.value.status, refused.value.answer) == (422, "Validation Failed: assignees invalid")
    assert sent(hub, "create")[0].status == 422
    assert github.changed(REPO, None, None).issues == ()
    assert hub.holds()["issues"] == {}


def test_an_update_with_a_milestone_that_does_not_exist_is_refused_and_leaves_the_title(hub, github):
    hub.repo(OTHER, milestones=("1.8.0",))
    twin = hub.issue(OTHER, "Keep the split")

    with pytest.raises(syncgithub.Refusal) as refused:
        github.update(twin, {"title": "Keep the split's height", "milestone": 7})
    with pytest.raises(syncgithub.Refusal):
        github.create(OTHER, "Keep the height", "", [], [], 7)

    assert (refused.value.status, refused.value.answer) == (422, "Validation Failed: milestone invalid")
    assert (hub.state_of(twin)["title"], hub.state_of(twin)["milestone"]) == ("Keep the split", None)
    assert list(hub.holds()["issues"]) == [twin]
    assert github.update(twin, {"title": "Keep the split's height", "milestone": 1}).values["milestone"] == "1.8.0"


def test_an_add_of_assignees_leaves_out_a_login_that_cannot_be_assigned_and_gives_no_error(hub, github):
    hub.repo(OTHER, assignable=(gh.LOGIN, "mallard"))
    twin = hub.issue(OTHER, "Keep the split")

    assert github.add_assignees(twin, ["mallard", "teal"]) == {"mallard"}
    assert [one.status for one in sent(hub, "add-assignees")] == [201]
    assert hub.state_of(twin)["assignees"] == ["mallard"]
    assert (github.assignable(OTHER, "mallard"), github.assignable(OTHER, "teal")) == (True, False)
    assert [(one.path, one.status) for one in sent(hub, "assignable")] == [("repos/pond/geese/assignees/mallard", 204), ("repos/pond/geese/assignees/teal", 404)]


def test_a_label_the_repository_lacks_is_created_on_first_use_or_left_out_where_it_creates_none(hub, github):
    hub.repo(OTHER, labels_created=False)
    hub.issue(OTHER, "Told long ago", labels=["known"])

    made = github.create(REPO, "Keep the split", "", ["bug"], [], None)
    added = github.add_labels(made.address, ["page"])
    plain = github.create(OTHER, "Keep the height", "", ["known", "bug"], [], None)
    left_out = github.add_labels(plain.address, ["page"])

    assert (made.values["labels"], added) == ({"bug"}, {"bug", "page"})
    assert (plain.values["labels"], left_out) == ({"known"}, {"known"})
    assert [one.status for one in sent(hub, "create", "add-labels")] == [201, 200, 201, 200]
    assert (hub.holds()["repos"][REPO]["labels"], hub.holds()["repos"][OTHER]["labels"]) == (["bug", "page"], ["known"])


def test_a_label_is_known_without_regard_to_case_and_a_new_one_is_created_as_it_is_spelled(hub, github):
    """Rule 814: GitHub knows a label by its name without regard to the case of its letters. Adding Kind-Docs to an
    issue of a repository that has kind-docs attaches kind-docs, in an add and in a create alike; a label whose
    name no label of the repository has in any case is created with the spelling given; and a label is taken off
    an issue by its name in any case, which the stand-in takes from GitHub's read of a label by its name in another
    case, the removal itself not having been seen on GitHub."""
    hub.issue(REPO, "Told long ago", labels=["kind-docs"])
    twin = hub.issue(REPO, "Keep the split")

    added = github.add_labels(twin, ["Kind-Docs", "Area-Page"])
    again = github.add_labels(twin, ["KIND-DOCS", "area-page", "bug"])
    made = github.create(REPO, "Keep the height", "", ["AREA-PAGE", "Kind-docs", "Urgent"], [], None)
    removed = github.remove_label(twin, "kind-DOCS")

    assert (added, again) == ({"kind-docs", "Area-Page"}, {"kind-docs", "Area-Page", "bug"})
    assert made.values["labels"] == {"kind-docs", "Area-Page", "Urgent"}
    assert removed == {"Area-Page", "bug"}
    assert hub.holds()["repos"][REPO]["labels"] == ["kind-docs", "Area-Page", "bug", "Urgent"]
    assert (hub.state_of(twin)["labels"], hub.state_of(made.address)["labels"]) == (["Area-Page", "bug"], ["Area-Page", "Urgent", "kind-docs"])
    assert [one.status for one in sent(hub, "add-labels", "create", "remove-label")] == [200, 200, 201, 200]
    with pytest.raises(syncgithub.Refusal) as refused:
        github.remove_label(twin, "Kind-Docs")
    assert (refused.value.status, refused.value.answer) == (404, "Label does not exist")


def test_a_label_in_another_case_is_attached_where_the_repository_creates_none_and_as_a_colleague_gives_it(hub, github):
    """Rule 814: a repository that creates no label on first use attaches the label it has for a name in another
    case and leaves out a name it has in no case. A label that a colleague gives an issue is the repository's too,
    whatever the case it was typed in, also for an issue that is transferred."""
    hub.repo(OTHER, labels_created=False)
    hub.issue(OTHER, "Told long ago", labels=["known"])
    plain = hub.issue(OTHER, "Keep the split")
    typed = hub.issue(OTHER, "Keep the height", labels=["KNOWN", "Page", "page"])
    hub.issue(REPO, "Told long ago", labels=["PAGE"])

    assert github.add_labels(plain, ["Known", "Bug"]) == {"known"}
    assert github.create(OTHER, "Keep the width", "", ["KNOWN", "bug"], [], None).values["labels"] == {"known"}
    hub.edit(plain, labels=["Known", "PAGE"])
    moved = hub.transfer(typed, REPO)

    assert (hub.state_of(plain)["labels"], hub.state_of(typed)["labels"], hub.state_of(moved)["labels"]) == (["Page", "known"], ["Page", "known"], ["PAGE", "known"])
    assert (hub.holds()["repos"][OTHER]["labels"], hub.holds()["repos"][REPO]["labels"]) == (["known", "Page"], ["PAGE", "known"])


def test_a_login_is_known_without_regard_to_case_and_answered_as_its_account_spells_it(hub, github):
    """Rule 814: GitHub knows a login without regard to the case of its letters, and names it as its account
    spells it: in an add and a removal of assignees, in a create, and in the list of the issues that a login
    created. Rule 841: the question whether a login can be assigned is the one place where it answers exactly in
    case, 204 for the login as its account spells it and 404 for any other spelling, as GitHub was seen to."""
    hub.repo(OTHER, assignable=(gh.LOGIN, "Mallard", "teal"))
    twin = hub.issue(OTHER, "Keep the split", assignees=["TEAL"])

    assert (github.assignable(OTHER, "Mallard"), github.assignable(OTHER, "MALLARD"), github.assignable(OTHER, "mallard"), github.assignable(OTHER, "mallards")) == (True, False, False, False)
    assert github.add_assignees(twin, ["mallard", "Teal", "MALLARD", "wigeon"]) == {"Mallard", "teal"}
    assert github.remove_assignees(twin, ["tEAL"]) == {"Mallard"}
    made = github.create(OTHER, "Keep the height", "", [], ["mallard", gh.LOGIN.upper()], None)
    with pytest.raises(syncgithub.Refusal, match="assignees invalid"):
        github.create(OTHER, "Keep the width", "", [], ["Wigeon"], None)

    assert made.values["assignees"] == {"Mallard", gh.LOGIN}
    assert (hub.state_of(twin)["assignees"], hub.state_of(made.address)["assignees"]) == (["Mallard"], sorted(["Mallard", gh.LOGIN]))
    assert [one.address for one in github.created_by(OTHER, gh.LOGIN.upper(), hub.state_of(twin)["created_at"])] == [made.address, twin]
    assert [one.address for one in github.created_by(OTHER, "mallard", hub.state_of(twin)["created_at"])] == []


def test_a_new_issue_is_in_backlog_and_its_issue_status_and_its_state_follow_each_other(hub, github):
    """Done closes the issue as completed and Not planned as not planned; opening it by its state alone puts it in
    Backlog, and closing it by its state alone in Done or in Not planned by its reason."""
    made = github.create(REPO, "Keep the split", "", [], [], None)

    def held() -> tuple[str, str | None, str | None]:
        found = hub.state_of(made.address)
        return found["state"], found["state_reason"], found["status"]

    assert held() == ("open", None, "Backlog")
    github.set_status(made.node_id, "S_6")
    assert held() == ("closed", "completed", "Done")
    assert github.update(made.address, {"state": "open"}).values["state"] == "S_2"
    assert held() == ("open", "reopened", "Backlog")
    github.set_status(made.node_id, "S_7")
    assert held() == ("closed", "not_planned", "Not planned")
    github.set_status(made.node_id, "S_5")
    assert held() == ("open", "reopened", "In review")
    assert github.update(made.address, {"state": "closed", "state_reason": "not_planned"}).values["state"] == "S_7"
    assert github.update(made.address, {"state": "open"}).values["state"] == "S_2"
    assert github.update(made.address, {"state": "closed"}).values["state"] == "S_6"
    assert held() == ("closed", "completed", "Done")


def test_github_refuses_the_issue_status_duplicate_and_one_the_repository_lacks(hub, github):
    """The side of GitHub sends neither, so the two requests go through gh.api itself: GitHub refuses Duplicate,
    and an issue status that the repository does not have."""
    made = github.create(REPO, "Keep the split", "", [], [], None)

    duplicate = coduck_gh.api("POST", "graphql", {"query": syncgithub.SET_STATUS, "variables": {"issue": made.node_id, "status": "S_8"}})
    lacking = coduck_gh.api("POST", "graphql", {"query": syncgithub.SET_STATUS, "variables": {"issue": made.node_id, "status": "S_99"}})

    assert duplicate.body == {"data": {"updateIssue": None}, "errors": [{"type": "UNPROCESSABLE", "message": "The issue status Duplicate needs the issue that this one duplicates"}]}
    assert lacking.body == {"data": {"updateIssue": None}, "errors": [{"type": "NOT_FOUND", "message": "Could not resolve to a node with the global id of 'S_99'"}]}
    assert [one.status for one in sent(hub, "set-status")] == [200, 200]
    assert hub.state_of(made.address)["status"] == "Backlog"


def test_an_issue_status_that_no_list_names_is_refused_and_never_sent(hub, github):
    """The side of GitHub knows the category of an issue status from the lists it read or was given. One that no
    list names may be Duplicate, so it is refused before it is sent; once the list of its repository is read or
    given, it is written."""
    twin = hub.issue(REPO, "Keep the split")
    node = hub.state_of(twin)["node_id"]

    for status in ("S_3", "S_8", "S_99"):
        with pytest.raises(syncgithub.Refusal) as refused:
            github.set_status(node, status)
        assert (refused.value.status, refused.value.answer) == (422, f"the issue status {status} is none of a repository whose issue statuses the GitHub sync read, so it is not written")
    assert hub.requests() == []

    github.known(REPO, EIGHT)
    github.set_status(node, "S_3")
    assert [one.op for one in hub.requests()] == ["set-status"]
    assert hub.state_of(twin)["status"] == "Todo"


def test_a_list_holds_pull_requests_is_limited_to_a_time_and_comes_in_pages_of_100_by_cursors(hub):
    """The list of a repository's issues as GitHub was seen to page it. The header of the first answer names the
    next page by a cursor with the page number 2 beside it, at an address that names the repository by its number.
    The header of an answer to a request with a cursor names the next page by a cursor and then the page before by
    another: with the page numbers after and before the request's where the request named one, and with none
    where it named none. A cursor gives the same page whatever page number stands beside it, and the header of
    the last page names the page before alone."""
    made = [hub.issue(REPO, f"Issue {number}") for number in range(1, 251)]
    pull = hub.pull_request(REPO)
    hub.edit(made[0], title="Changed last")
    query = "state=all&per_page=100&sort=updated&direction=asc"
    address = f"https://api.github.com/repositories/{hub.holds()['repos'][REPO]['node'].removeprefix('R_')}/issues?{query}"
    after_101, at_102, after_201, at_202 = (urllib.parse.quote(ghapi.cursor(hub.state_of(made[number - 1])["updated_at"], number)) for number in (101, 102, 201, 202))

    first = coduck_gh.api("GET", f"repos/{REPO}/issues?{query}")
    second = coduck_gh.api("GET", f"repos/{REPO}/issues?{query}&after={after_101}&page=2")
    alone = coduck_gh.api("GET", f"repos/{REPO}/issues?{query}&after={after_101}")
    far = coduck_gh.api("GET", f"repos/{REPO}/issues?{query}&after={after_101}&page=250")
    third = coduck_gh.api("GET", f"repos/{REPO}/issues?{query}&after={after_201}&page=3")
    since = coduck_gh.api("GET", f"repos/{REPO}/issues?{query}&since={hub.state_of(made[249])['updated_at']}")

    assert isinstance(first.body, list) and isinstance(second.body, list) and isinstance(third.body, list) and isinstance(since.body, list)
    assert [one["number"] for one in first.body] == list(range(2, 102))
    assert [one["number"] for one in second.body] == list(range(102, 202)) and alone.body == second.body and far.body == second.body
    assert [one["number"] for one in third.body] == [*range(202, 251), 251, 1]
    assert ["pull_request" in one for one in third.body[-2:]] == [True, False]
    assert first.headers["link"] == f'<{address}&after={after_101}&page=2>; rel="next"'
    assert second.headers["link"] == f'<{address}&after={after_201}&page=3>; rel="next", <{address}&page=1&before={at_102}>; rel="prev"'
    assert alone.headers["link"] == f'<{address}&after={after_201}>; rel="next", <{address}&before={at_102}>; rel="prev"'
    assert far.headers["link"] == f'<{address}&after={after_201}&page=251>; rel="next", <{address}&page=249&before={at_102}>; rel="prev"'
    assert third.headers["link"] == f'<{address}&page=2&before={at_202}>; rel="prev"'
    assert "link" not in since.headers
    assert [f"{REPO}#{one['number']}" for one in since.body] == [made[249], pull, made[0]]


def test_the_list_of_issues_takes_the_parameters_that_githubs_list_takes(hub):
    """Rule 850: the list of a repository's issues as GitHub filters it. `labels` names labels with commas between
    them, and an issue passes that holds every one, in any case; `milestone` names a milestone by its number;
    `assignee` and `creator` name a login, in any case; `state` is open, closed or all; and `since` goes with
    them. The address of the next page carries the parameters on."""
    hub.repo(OTHER, milestones=("1.8.0", "1.9.0"), assignable=(gh.LOGIN, "Mallard"))
    both = hub.issue(OTHER, "Keep the split", labels=["Page", "bug"], milestone="1.9.0", assignees=["Mallard", gh.LOGIN], author="Teal")
    one = hub.issue(OTHER, "Keep the height", labels=["page"], milestone="1.8.0", state="closed")
    plain = hub.issue(OTHER, "Told long ago")
    pull = hub.pull_request(OTHER)
    query = "per_page=100&sort=updated&direction=asc"

    def listed(asked: str) -> list[str]:
        answer = coduck_gh.api("GET", f"repos/{OTHER}/issues?{query}&{asked}")
        assert answer.status == 200 and isinstance(answer.body, list)
        return [f"{OTHER}#{found['number']}" for found in answer.body]

    assert listed("state=all") == [both, one, plain, pull]
    assert listed("state=open") == [both, plain, pull] and listed("state=closed") == [one]
    assert listed("state=all&labels=PAGE") == [both, one] and listed("state=all&labels=page,BUG") == [both] and listed("state=all&labels=page,search") == []
    assert listed("state=all&milestone=1") == [one] and listed("state=all&milestone=2") == [both] and listed("state=all&milestone=3") == []
    assert listed("state=all&assignee=mallard") == [both] and listed(f"state=all&assignee={gh.LOGIN.upper()}") == [both] and listed("state=all&assignee=teal") == []
    assert listed("state=all&creator=TEAL") == [both] and listed(f"state=all&creator={gh.LOGIN}") == [one, plain, pull]
    assert listed("state=closed&labels=page&milestone=1") == [one] and listed("state=open&labels=page&milestone=1") == []
    assert listed(f"state=all&labels=page&since={hub.state_of(one)['updated_at']}") == [one]

    many = [hub.issue(OTHER, f"Issue {number}", labels=["search"]) for number in range(1, 131)]
    first = coduck_gh.api("GET", f"repos/{OTHER}/issues?{query}&state=open&labels=search")
    assert isinstance(first.body, list) and len(first.body) == 100 and "state=open&labels=search" in first.headers["link"]
    second = coduck_gh.api("GET", f"repos/{OTHER}/issues?{first.headers['link'].partition('?')[2].partition('>')[0]}")
    assert isinstance(second.body, list) and [f"{OTHER}#{found['number']}" for found in second.body] == many[100:]
    assert hub.unsent() == []


def test_the_search_counts_the_issues_of_a_repository_and_the_labels_come_in_pages(hub):
    """Rule 853: the search that asks for the issues of a repository and one entry answers how many there are,
    without the pull requests and the deleted ones, and is refused for a repository out of reach as GitHub
    refuses it; the labels of a repository come by their names, in pages as its milestones do."""
    made = [hub.issue(REPO, f"Issue {number}", labels=[f"label-{number:03}"]) for number in range(1, 104)]
    hub.pull_request(REPO)
    hub.delete(made[0])

    counted = coduck_gh.api("GET", f"search/issues?q=repo:{REPO}+is:issue&per_page=1")
    first = coduck_gh.api("GET", f"repos/{REPO}/labels?per_page=100")
    second = coduck_gh.api("GET", f"repos/{REPO}/labels?per_page=100&page=2")
    hub.hide(REPO)
    hidden = coduck_gh.api("GET", f"search/issues?q=repo:{REPO}+is:issue&per_page=1")

    assert isinstance(counted.body, dict) and (counted.body["total_count"], len(counted.body["items"])) == (102, 1)
    assert isinstance(first.body, list) and isinstance(second.body, list)
    assert [one["name"] for one in first.body + second.body] == [f"label-{number:03}" for number in range(1, 104)] and len(first.body) == 100
    assert 'rel="next"' in first.headers["link"] and "link" not in second.headers
    assert (hidden.status, isinstance(hidden.body, dict) and hidden.body["errors"][0]["message"]) == (422, ghapi.UNSEARCHABLE)
    assert [one.op for one in hub.requests()] == ["count", "labels", "labels", "count"]


def test_the_query_for_update_times_answers_null_and_an_error_for_an_id_that_names_nothing(stand_in, hub):
    """Rule 852: what GitHub was seen to answer to a query for nodes by their ids. An id that names nothing gives
    null in its place and an error of the type NOT_FOUND beside the data of the others, and gh ends with 1 for it
    and prints the answer all the same; a pull request is no issue, so it has none of the fields asked for."""
    twin, pull = hub.issue(REPO, "Keep the split"), hub.pull_request(REPO)
    asked = "query SyncUpdateTimes($ids: [ID!]!) { nodes(ids: $ids) { ... on Issue { id number updatedAt repository { nameWithOwner } } } }"
    ids = [hub.state_of(twin)["node_id"], "I_never", hub.state_of(pull)["node_id"]]

    whole = started(stand_in, "-i", "-X", "POST", ghapi.INPUT, "-", "graphql", body={"query": asked, "variables": {"ids": ids[:1]}})
    partly = started(stand_in, "-i", "-X", "POST", ghapi.INPUT, "-", "graphql", body={"query": asked, "variables": {"ids": ids}})

    held = {"id": ids[0], "number": 1, "updatedAt": hub.state_of(twin)["updated_at"], "repository": {"nameWithOwner": REPO}}
    assert (whole.returncode, json.loads(whole.stdout.decode().partition("\r\n\r\n")[2])) == (0, {"data": {"nodes": [held]}})
    answer = json.loads(partly.stdout.decode().partition("\r\n\r\n")[2])
    assert (partly.returncode, answer["data"]) == (1, {"nodes": [held, None, {}]})
    assert [(error["type"], error["path"]) for error in answer["errors"]] == [("NOT_FOUND", ["nodes", 1])]
    assert partly.stderr.decode().startswith("gh: Could not resolve to a node")


def test_the_page_after_a_cursor_starts_after_its_issue_as_the_list_is_then(hub):
    """A cursor of GitHub holds the update time and the id of the last issue of a page, so the page after it holds
    what comes after that issue when the request comes: an issue of the first page that changed since is at the
    end of the list and comes again, and no issue is left out."""
    made = [hub.issue(REPO, f"Issue {number}") for number in range(1, 131)]
    query = "state=all&per_page=100&sort=updated&direction=asc"

    first = coduck_gh.api("GET", f"repos/{REPO}/issues?{query}")
    hub.edit(made[4], title="Changed between two pages")
    second = coduck_gh.api("GET", f"repos/{REPO}/issues?{syncgithub.next_page(first)}")

    assert isinstance(first.body, list) and isinstance(second.body, list)
    assert [one["number"] for one in first.body] == list(range(1, 101))
    assert [one["number"] for one in second.body] == [*range(101, 131), 5]


def test_a_page_number_for_the_list_of_issues_is_refused_as_github_refuses_one_deep_into_a_long_list(hub, github):
    """GitHub answered page 250 of a list of 26,000 issues and pull requests with 422 and these words. The
    stand-in answers so for every page number above 1 that comes with no cursor, for the issues that changed and
    for those a login created alike, whatever the length of the list."""
    made = hub.issue(REPO, "Keep the split")
    query = "state=all&per_page=100&sort=updated&direction=asc"
    said = "Pagination with the page parameter is not supported for large datasets, please use cursor based pagination (after/before)"

    refused = coduck_gh.api("GET", f"repos/{REPO}/issues?{query}&page=2")
    with pytest.raises(syncgithub.Refusal) as changed:
        github.sent("GET", f"repos/{REPO}/issues?{query}&since={hub.state_of(made)['updated_at']}&page=250")
    with pytest.raises(syncgithub.Refusal) as created:
        github.sent("GET", f"repos/{REPO}/issues?state=all&creator={gh.LOGIN}&since={hub.state_of(made)['updated_at']}&sort=created&direction=desc&per_page=100&page=2")

    assert (refused.status, refused.body) == (422, {"message": said, "documentation_url": ghapi.DOCS, "status": "422"})
    assert "link" not in refused.headers
    assert [(one.status, str(one)) for one in (changed.value, created.value)] == [(422, f"GitHub answered 422: {said}")] * 2
    assert [(one.op, one.status) for one in hub.requests()] == [("issues", 422), ("issues", 422), ("created", 422)]


def test_an_answer_of_304_is_not_counted_and_every_other_answer_is(hub, github):
    hub.issue(REPO, "Keep the split")
    before = hub.remaining()

    first = coduck_gh.api("GET", f"repos/{REPO}/issues/1")
    again = coduck_gh.api("GET", f"repos/{REPO}/issues/1", headers={"If-None-Match": first.headers["etag"]})
    missing = coduck_gh.api("GET", f"repos/{REPO}/issues/9")

    assert before == ghapi.REMAINING
    assert [int(one.headers["x-ratelimit-remaining"]) for one in (first, again, missing)] == [before - 1, before - 1, before - 2]
    assert hub.remaining() == before - 2


def test_the_clock_moves_a_second_with_every_request_and_never_runs_behind_the_machines(hub, github):
    began = int(time.time())
    made = [github.create(REPO, f"Issue {number}", "", [], [], None) for number in range(3)]

    times = [ghapi.seconds(one.updated) for one in made]
    assert began <= times[0] < times[1] < times[2]

    hub.clock("2031-05-04T03:02:01Z")
    assert github.create(REPO, "Much later", "", [], [], None).updated == "2031-05-04T03:02:02Z"


def test_an_issue_can_be_one_that_was_last_changed_long_ago(hub, github):
    """The stand-in's clock is the machine's or later, so a test gives an old issue its times itself."""
    old, new = hub.issue(REPO, "Told long ago"), hub.issue(REPO, "Keep the split")
    hub.edit(old, created_at="2025-03-02T01:00:00Z", updated_at="2025-03-02T01:00:00Z")

    assert [one.address for one in github.changed(REPO, "2026-01-01T00:00:00Z", None).issues] == [new]
    assert [(one.address, one.updated) for one in github.changed(REPO, None, None).issues][:1] == [(old, "2025-03-02T01:00:00Z")]
    hub.edit(old, title="Told again")
    assert [one.address for one in github.changed(REPO, "2026-01-01T00:00:00Z", None).issues] == [new, old]


# The stand-in: what the GitHub sync never sends, and the check after a test.


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("DELETE", "repos/pond/ducks/issues/1", None),
        ("DELETE", "repos/pond/ducks/issues/comments/3", None),
        ("PATCH", "repos/pond/ducks/issues/1", {"labels": ["bug"]}),
        ("PATCH", "repos/pond/ducks/issues/1", {"assignees": ["drake"]}),
        ("POST", "repos/pond/ducks/issues", {"title": "Keep the split", "status": "Done"}),
        ("POST", "repos/pond/ducks/issues", {"title": "Keep the split", "state": "closed"}),
        ("GET", "repos/pond/ducks/issues?state=merged&per_page=100&sort=updated&direction=asc", None),
        ("GET", "repos/pond/ducks/issues?per_page=100&sort=updated&direction=asc&labels=bug", None),
        ("GET", "repos/pond/ducks/issues?state=all&per_page=100&sort=updated&direction=asc&labels=", None),
        ("GET", "repos/pond/ducks/issues?state=all&per_page=100&sort=updated&direction=asc&milestone=1.8.0", None),
        ("GET", "repos/pond/ducks/issues?state=all&per_page=100&sort=updated&direction=asc&mentioned=drake", None),
        ("GET", "repos/pond/ducks/issues?state=all&per_page=100&sort=created&direction=desc&since=2026-01-01T00:00:00Z", None),
        ("GET", "repos/pond/ducks/labels", None),
        ("GET", "search/issues?q=repo:pond/ducks+is:issue&per_page=100", None),
        ("GET", "search/issues?q=repo:pond/ducks+is:pr&per_page=1", None),
        ("POST", "graphql", {"query": "query SyncUpdateTimes($ids: [ID!]!) { nodes(ids: $ids) { id } }", "variables": {"ids": []}}),
        ("GET", "repos/pond/ducks/issues?state=all&per_page=100&sort=updated&direction=asc&page=1", None),
        ("GET", "repos/pond/ducks/issues?state=all&per_page=100&sort=updated&direction=asc&before=Y3Vyc29yOjEwMA%3D%3D", None),
        ("GET", "repos/pond/ducks/milestones?state=all&per_page=100&page=1", None),
        ("GET", "repos/pond/ducks/milestones?state=all&per_page=100&after=Y3Vyc29yOjEwMA%3D%3D", None),
        ("GET", "repos/pond/ducks/issues/1/comments?per_page=100&page=0", None),
        ("GET", "repositories/1/issues?state=all&per_page=100&sort=updated&direction=asc", None),
        ("PUT", "repos/pond/ducks/issues/1/labels", {"labels": ["bug"]}),
        ("POST", "repos/pond/ducks/transfer", {"new_owner": "geese"}),
        ("PATCH", "repos/pond/ducks", {"private": False}),
        ("POST", "graphql", {"query": "mutation SyncArchiveItem($item: ID!) { deleteProjectV2Item(input: {itemId: $item}) { deletedItemId } }", "variables": {}}),
        ("POST", "graphql", {"query": "mutation Move($issue: ID!) { transferIssue(input: {issueId: $issue}) { issue { id } } }", "variables": {}}),
        ("POST", "graphql", {"query": "query Viewer { viewer { login } }", "variables": {}}),
    ],
)
def test_a_request_the_github_sync_does_not_send_is_answered_400_and_found_after_the_test(hub, method: str, path: str, body: object):
    """Rule 697: the stand-in notes such a request as unknown and changes nothing, and the check that runs after
    every test names it, but where the test says that it sent it on purpose."""
    twin = hub.issue(REPO, "Keep the split")
    hub.comment(twin, "Seen on the board as well.")
    before = hub.holds()

    answer = coduck_gh.api(method, path, body)

    assert answer.status == 400 and answer.body == ghapi.UNKNOWN
    assert [one.op for one in hub.requests()] == ["unknown"]
    assert hub.holds() == before
    assert hub.unsent() == [f"{method} {path.partition('?')[0]}: it is none of the requests the GitHub sync sends"]
    with pytest.raises(AssertionError, match="requests the GitHub sync may not send"):
        gh.checked()
    assert gh.MADE == []
    hub.on_purpose = True
    gh.MADE.append(hub)


def test_the_check_after_a_test_knows_a_deletion_and_a_transfer_by_the_request_itself():
    """Rules 686 and 687: whatever the stand-in took a request for, one that deletes anything but a label or
    assignees of an issue, or that asks GraphQL to delete or to transfer, is one the GitHub sync may not send."""

    def request(method: str, path: str, body: object = None, op: str = "update") -> gh.Request:
        return gh.Request(method, path, {}, {}, body, op, None, 200, 0.0)

    assert gh.forbidden(request("DELETE", "repos/pond/ducks/issues/1/labels/bug", op="remove-label")) is None
    assert gh.forbidden(request("DELETE", "repos/pond/ducks/issues/1/assignees", {"assignees": ["drake"]}, "remove-assignees")) is None
    assert gh.forbidden(request("PATCH", "repos/pond/ducks/issues/1", {"title": "T"})) is None
    assert gh.forbidden(request("DELETE", "repos/pond/ducks/issues/1")) == "it deletes something other than a label or assignees of an issue"
    assert gh.forbidden(request("DELETE", "repos/pond/ducks/issues/comments/3")) == "it deletes something other than a label or assignees of an issue"
    assert gh.forbidden(request("DELETE", "repos/pond/ducks/issues/1/labels")) == "it deletes something other than a label or assignees of an issue"
    assert gh.forbidden(request("POST", "graphql", {"query": "mutation M { deleteProjectV2Item(input: {}) { deletedItemId } }"}, "archive-item")) == "it asks GraphQL for deleteProjectV2Item"
    assert gh.forbidden(request("POST", "graphql", {"query": "mutation M { transferIssue(input: {}) { issue { id } } }"}, "set-status")) == "it asks GraphQL for transferIssue"
    assert gh.forbidden(request("GET", "user", op="unknown")) == "it is none of the requests the GitHub sync sends"


# The stand-in: what a test asks of it.


def test_a_refusal_answers_the_next_requests_that_fit_and_changes_nothing(hub, github):
    """A request fits by what the stand-in takes it for, or by the fields a mapping names; it is refused as often
    as the test said, and then answered as ever."""
    first, second = hub.issue(REPO, "Keep the split"), hub.issue(REPO, "Keep the height")
    hub.refuse("update", 500, "Server Error", times=2)
    hub.refuse({"op": "add-labels", "address": second}, 422, {"message": "Validation Failed", "errors": [{"resource": "Label", "field": "name", "code": "invalid"}]})
    hub.refuse({"op": "update", "body": {"title": "Not this one"}}, 403, "Forbidden")

    with pytest.raises(syncgithub.Passing, match="GitHub answered 500: Server Error"):
        github.update(first, {"title": "Keep the split's height"})
    with pytest.raises(syncgithub.Passing):
        github.update(second, {"body": "It was lost."})
    taken = github.update(first, {"title": "Keep the split's height"})
    assert github.add_labels(first, ["bug"]) == {"bug"}
    with pytest.raises(syncgithub.Refusal, match="Validation Failed: name invalid"):
        github.add_labels(second, ["bug"])
    assert github.add_labels(second, ["bug"]) == {"bug"}
    with pytest.raises(syncgithub.Refusal, match="GitHub answered 403: Forbidden"):
        github.update(second, {"title": "Not this one"})

    assert taken.values["title"] == "Keep the split's height"
    assert [one.status for one in sent(hub, "update", "add-labels")] == [500, 500, 200, 200, 422, 200, 403]
    assert (hub.state_of(second)["title"], hub.state_of(second)["body"]) == ("Keep the height", "")


def test_a_new_issue_is_missing_from_as_many_lists_as_the_lag_says(hub, github):
    """An answer of 304 counts as a list, so that a look that repeats page 1 with its tag sees the issue come."""
    old = hub.issue(REPO, "Told long ago")
    first = github.changed(REPO, None, None)
    hub.lag(2)
    made = github.create(REPO, "Keep the split", "", [], [], None)

    looks = [github.changed(REPO, None, first.etag) for _ in range(3)]
    by_creator = github.created_by(REPO, gh.LOGIN, hub.state_of(old)["created_at"])

    assert [look.same for look in looks] == [True, True, False]
    assert [one.address for one in looks[2].issues] == [old, made.address]
    assert [one.address for one in by_creator] == [made.address, old]
    assert github.issue(made.address, None).kind == "ok"


@pytest.mark.parametrize("when", ["before", "after"])
def test_a_cut_kills_the_command_before_or_after_github_took_the_request(tmp_path, when: str):
    """The stand-in kills the process that started gh, with SIGKILL: before, the request never came to GitHub;
    after, GitHub took it and the command never read the answer. It does so once, and no process is left."""
    stand_in = gh.stand_in(tmp_path / "gh")
    hub = gh.GitHub(stand_in.folder)
    hub.repo(REPO, statuses=False)
    hub.cut("create", when)
    line = [sys.executable, "-c", CREATING, REPO]

    killed = subprocess.run(line, env=os.environ | stand_in.env(), capture_output=True, text=True, timeout=60, check=False)
    made = list(hub.holds()["issues"])
    noted = [one.op for one in hub.requests()]
    again = subprocess.run(line, env=os.environ | stand_in.env(), capture_output=True, text=True, timeout=60, check=False)

    assert (killed.returncode, killed.stdout) == (-signal.SIGKILL, "")
    assert (made, noted) == (([], []) if when == "before" else ([f"{REPO}#1"], ["create"]))
    assert (again.returncode, again.stdout) == (0, f"{REPO}#{1 if when == 'before' else 2}\n"), again.stderr
    deadline = time.monotonic() + 10
    while (left := [pid for pid, args in system.arguments().items() if str(stand_in.program) in args]) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert left == []


def test_the_child_of_a_test_of_the_github_sync_runs_the_command_with_no_pause():
    """The child Python runs the command as cli.main does, after it set the pause after a write and the wait
    before a create in doubt is looked up to nothing."""
    line = gh.syncing("version")
    shown = subprocess.run([*line[:2], line[2].replace("sys.exit(cli.main(sys.argv[1:]))", "print(syncrun.WRITE_PAUSE, syncrun.DOUBT_SECONDS, sys.argv[1:])")], capture_output=True, text=True, timeout=60, check=False)
    done = subprocess.run(line, capture_output=True, text=True, timeout=60, check=False)

    assert line[:2] == [sys.executable, "-c"] and line[3:] == ["version"]
    assert (shown.returncode, shown.stdout) == (0, "0 0 []\n"), shown.stderr
    assert (done.returncode, done.stdout.strip() != "") == (0, True), done.stderr


# The side of GitHub: failures that go away and failures that stay.


@pytest.mark.parametrize(
    ("status", "body", "words"),
    [
        (500, "Server Error", "GitHub answered 500: Server Error"),
        (502, "<html>\n<body>Bad Gateway</body>\n</html>", "GitHub answered 502: <html> <body>Bad Gateway</body> </html>"),
        (503, {}, "GitHub answered 503: HTTP 503"),
        (429, "Too Many Requests", "GitHub answered 429: Too Many Requests"),
        (403, "You have exceeded a secondary rate limit. Please wait a few minutes before you try again.", "GitHub answered 403: You have exceeded a secondary rate limit. Please wait a few minutes before you try again."),
        (403, "API rate limit exceeded for user ID 1.", "GitHub answered 403: API rate limit exceeded for user ID 1."),
        (0, "error connecting to api.github.com", "gh api got no answer: error connecting to api.github.com"),
    ],
)
def test_a_failure_that_goes_away_by_itself_is_passing(hub, github, status: int, body: object, words: str):
    twin = hub.issue(REPO, "Keep the split")
    for op in ("update", "issue", "issues"):
        hub.refuse(op, status, body if status else str(body))

    for call in (lambda: github.update(twin, {"title": "Keep the split's height"}), lambda: github.issue(twin, None), lambda: github.changed(REPO, None, None)):
        with pytest.raises(syncgithub.Passing) as passing:
            call()
        assert passing.value.answer == str(passing.value) == words
    assert hub.state_of(twin)["title"] == "Keep the split"


@pytest.mark.parametrize(
    ("status", "body", "words"),
    [
        (403, "Must have admin rights to Repository.", "Must have admin rights to Repository."),
        (404, "Not Found", "Not Found"),
        (410, "This issue was deleted", "This issue was deleted"),
        (422, {"message": "Validation Failed", "errors": [{"resource": "Issue", "field": "title", "code": "missing_field"}, {"message": "body is too long (maximum is 65536 characters)"}]}, "Validation Failed: title missing_field, body is too long (maximum is 65536 characters)"),
        (400, {"message": "Bad Request", "errors": ["Conditional request headers are not allowed in unsafe requests unless supported by the endpoint"]}, "Bad Request: Conditional request headers are not allowed in unsafe requests unless supported by the endpoint"),
        (301, {"message": "Moved Permanently", "url": "https://api.github.com/repositories/1/issues/1"}, "Moved Permanently"),
        (422, None, "HTTP 422"),
    ],
)
def test_a_failure_that_stays_is_a_refusal_with_its_status_and_the_words_of_github(hub, github, status: int, body: object, words: str):
    twin = hub.issue(REPO, "Keep the split")
    hub.refuse("update", status, body)

    with pytest.raises(syncgithub.Refusal) as refusal:
        github.update(twin, {"title": "Keep the split's height"})

    assert (refusal.value.status, refusal.value.answer, str(refusal.value)) == (status, words, f"GitHub answered {status}: {words}")


@pytest.mark.parametrize(
    ("kind", "status"),
    [("NOT_FOUND", 404), ("FORBIDDEN", 403), ("INSUFFICIENT_SCOPES", 403), ("UNPROCESSABLE", 422), ("undefinedField", 422)],
)
def test_an_error_of_graphql_is_a_refusal_whose_status_follows_its_type(hub, github, kind: str, status: int):
    hub.refuse("statuses", 200, {"data": None, "errors": [{"type": kind, "message": "No."}, {"message": "And no."}]})

    with pytest.raises(syncgithub.Refusal) as refusal:
        github.statuses(REPO)

    assert (refusal.value.status, refusal.value.answer) == (status, "No.; And no.")


def test_a_rate_limit_of_graphql_is_passing_and_an_answer_without_data_a_refusal(hub, github):
    hub.refuse("statuses", 200, {"errors": [{"type": "RATE_LIMITED", "message": "API rate limit exceeded for user ID 1."}]})
    hub.refuse("statuses", 200, {"message": "nothing of GraphQL"})

    with pytest.raises(syncgithub.Passing, match="API rate limit exceeded"):
        github.statuses(REPO)
    with pytest.raises(syncgithub.Refusal, match="cannot be read: it holds no data"):
        github.statuses(REPO)


def test_an_answer_of_another_shape_than_github_documents_is_a_refusal(hub, github):
    twin = hub.issue(REPO, "Keep the split")
    hub.refuse("issue", 200, {"number": 1, "title": "No repository and no node"})
    hub.refuse("issues", 200, {"message": "an object in place of a list"})
    hub.refuse("add-labels", 200, [{"label": "bug"}])
    hub.refuse("user", 200, ["drake"])

    for call in (lambda: github.issue(twin, None), lambda: github.changed(REPO, None, None), lambda: github.add_labels(twin, ["bug"]), github.login):
        with pytest.raises(syncgithub.Refusal, match="the answer of GitHub cannot be read") as refusal:
            call()
        assert refusal.value.status == 200


def test_an_address_and_a_project_that_are_none_are_errors_of_the_caller(hub, github):
    for address in ("pond/ducks", "pond/ducks#0", "ducks#1", "https://github.com/pond/ducks/issues/1", "pond/ducks#1 "):
        with pytest.raises(ValueError, match="no address of an issue"):
            github.issue(address, None)
    for spec in ("pond/projects/7", "orgs/pond/projects/0", "teams/pond/projects/7", "orgs/pond/projects/7/views/1"):
        with pytest.raises(ValueError, match="no GitHub Project"):
            github.project(spec)
    with pytest.raises(ValueError, match="an update of an issue carries"):
        github.update(f"{REPO}#1", {})
    assert hub.requests() == []


# The side of GitHub: the state of an issue, and the issue statuses of a repository.


def test_an_issue_without_an_issue_status_is_read_by_its_state_and_its_reason(hub, github):
    """In a repository without issue statuses, and for an issue that has none in a repository that has them: open,
    or closed as completed, as not planned or as a duplicate, and closed with no reason as completed."""
    hub.repo(OTHER, statuses=False)
    states = ("open", "closed", "closed:completed", "closed:not_planned", "closed:duplicate")
    made = [hub.issue(OTHER, state, state=state) for state in states]
    bare = hub.issue(REPO, "No issue status", status="")
    unreasoned = hub.issue(OTHER, "Closed with no reason")
    hub.edit(unreasoned, state="closed", state_reason=None)
    hub.edit(made[0], state="closed:not_planned")
    hub.edit(made[0], state="open")

    read = [github.issue(address, None).issue for address in (*made, bare, unreasoned)]

    assert [one.values["state"] for one in read if one is not None] == ["open", "closed:completed", "closed:completed", "closed:not_planned", "closed:duplicate", "open", "closed:completed"]
    assert (hub.state_of(made[0])["state_reason"], hub.state_of(unreasoned)["state_reason"], hub.state_of(bare)["status"]) == ("reopened", None, None)
    assert sent(hub, "statuses") == []
    assert github.statuses(OTHER) is None
    assert github.listed() == {OTHER: None}


def test_the_issue_statuses_of_a_repository_are_read_with_their_ids_names_and_categories(hub, github):
    hub.repo(OTHER, statuses=("Backlog", "Done"))

    assert github.statuses(REPO) == EIGHT
    assert github.statuses(OTHER) == (EIGHT[1], EIGHT[5])
    assert [one.body["variables"] for one in sent(hub, "statuses") if isinstance(one.body, dict)] == [{"owner": "pond", "name": "ducks"}, {"owner": "pond", "name": "geese"}]
    assert github.listed() == {REPO: EIGHT, OTHER: (EIGHT[1], EIGHT[5])}


def test_the_issue_statuses_are_read_when_an_issue_first_names_one_and_again_where_the_list_lacks_it(hub, github):
    """Rule 679, the half the side of GitHub holds: one request for the list of a repository however many of its
    issues are read, and one more where an issue names an issue status that came since. An issue status that the
    list read after it lacks as well is asked for once: its issue is read by its state, and the list is not read
    again for it."""
    first, second = hub.issue(REPO, "Keep the split", status="Todo"), hub.issue(REPO, "Keep the height", status="Done")
    assert [one.values["state"] for one in github.changed(REPO, None, None).issues] == ["S_3", "S_6"]
    assert github.issue(first, None).issue is not None
    assert len(sent(hub, "statuses")) == 1

    blocked = hub.add_status(REPO, "Blocked", "started")
    hub.edit(second, status="Blocked")
    hub.rename_status(REPO, "Todo", "Next")
    assert [one.values["state"] for one in github.changed(REPO, None, None).issues] == ["S_3", blocked]
    assert len(sent(hub, "statuses")) == 2
    assert github.listed()[REPO] == (*EIGHT[:2], Status("S_3", None, "Next", "planned"), *EIGHT[3:], Status(blocked, None, "Blocked", "started"))

    answer = coduck_gh.api("GET", f"repos/{REPO}/issues/1").body
    assert isinstance(answer, dict)
    hub.refuse("issue", 200, answer | {"status": {"id": 77, "name": "Unheard of", "category": "started"}}, times=2)
    unheard = [github.issue(first, None).issue for _ in range(2)]
    assert [one.values["state"] for one in unheard if one is not None] == ["open", "open"]
    assert len(sent(hub, "statuses")) == 3


def test_the_issue_statuses_a_caller_kept_are_not_read_again_until_an_issue_names_one_they_lack(hub):
    """What a sync run keeps in its database it gives to the side of GitHub, which lists as read anew only what
    it read itself."""
    twin = hub.issue(REPO, "Keep the split", status="Todo")
    github = syncgithub.GitHub()
    github.known(REPO, EIGHT[:6])
    github.known(OTHER, None)

    assert github.issue(twin, None).issue is not None
    assert (sent(hub, "statuses"), github.listed()) == ([], {})

    hub.edit(twin, status="Not planned")
    read = github.issue(twin, None).issue
    assert read is not None and read.values["state"] == "S_7"
    assert len(sent(hub, "statuses")) == 1 and github.listed() == {REPO: EIGHT}


@pytest.mark.parametrize("numbered", [True, False])
@pytest.mark.parametrize("status", [{"name": "Todo", "category": "planned"}, {"id": None, "name": "Todo"}, {"id": 6, "name": "Todo", "category": "planned"}])
def test_an_issue_status_of_an_answer_is_known_by_its_name_whatever_number_it_names(hub, numbered: bool, status: dict):
    """Rule 813: the answer for an issue names its issue status by a number of GitHub's REST API, which the list
    of the repository does not give. So the name decides, whether the answer names a number or none and whether a
    list that a caller kept holds numbers or none: never the number of another issue status, and never the first
    issue status of the list."""
    twin = hub.issue(REPO, "Keep the split", status="Todo")
    github = syncgithub.GitHub()
    github.known(REPO, tuple(Status(one.id, at if numbered else None, one.name, one.category) for at, one in enumerate(EIGHT, 1)))
    answer = coduck_gh.api("GET", f"repos/{REPO}/issues/1").body
    assert isinstance(answer, dict)
    hub.refuse("issue", 200, answer | {"status": status})

    read = github.issue(twin, None).issue

    assert read is not None and read.values["state"] == "S_3"
    assert sent(hub, "statuses") == []


def test_an_issue_status_whose_answer_names_no_name_is_read_by_the_state_of_its_issue(hub):
    """Rule 813: an answer that names an issue status by a number alone names none that the list knows. The list
    is read again once, and the issue is then read by its open or closed state."""
    twin = hub.issue(REPO, "Keep the split", status="Todo")
    github = syncgithub.GitHub()
    github.known(REPO, EIGHT)
    answer = coduck_gh.api("GET", f"repos/{REPO}/issues/1").body
    assert isinstance(answer, dict)
    hub.refuse("issue", 200, answer | {"status": {"id": 3}}, times=2)

    read = [github.issue(twin, None).issue for _ in range(2)]

    assert [one.values["state"] for one in read if one is not None] == ["open", "open"]
    assert len(sent(hub, "statuses")) == 1


# The side of GitHub: a list whose pages moved while it was read.


def editing(hub: gh.GitHub, addresses: list[str]) -> Callable[..., coduck_gh.ApiAnswer]:
    """gh.api, after whose every answer of the first page of a list of issues a colleague changes the next of the
    issues given."""

    def call(method: str, path: str, body: object | None = None, headers: Mapping[str, str] | None = None) -> coduck_gh.ApiAnswer:
        answer = coduck_gh.api(method, path, body, headers)
        place, _, query = path.partition("?")
        if place.endswith("/issues") and "after" not in urllib.parse.parse_qs(query) and addresses:
            hub.edit(addresses.pop(0), title="Changed between two pages")
        return answer

    return call


def test_a_list_whose_pages_moved_while_it_was_read_is_read_again(hub):
    """The oldest change comes first, so an issue of a page already read that changes moves to the end of the
    list, after the cursor of that page. It comes twice then, by which the side of GitHub knows that the list
    moved: it reads the list again from its first page, with no tag, and no issue is lost."""
    made = [hub.issue(REPO, f"Issue {number}") for number in range(1, 131)]
    since = hub.state_of(made[0])["updated_at"]
    tag = 'W/"of-an-older-list"'

    listing = syncgithub.GitHub(editing(hub, [made[4]])).changed(REPO, since, tag)

    assert [("after" in one.query, one.headers) for one in sent(hub, "issues")] == [(False, {"if-none-match": tag}), (True, {}), (False, {}), (True, {})]
    assert [one.address for one in listing.issues] == [*made[:4], *made[5:], made[4]]
    assert listing.issues[-1].values["title"] == "Changed between two pages"
    assert (listing.same, listing.newest) == (False, hub.state_of(made[4])["updated_at"])


def test_a_list_whose_pages_keep_moving_is_a_failure_that_goes_away(hub):
    """The list is read as often as READS says, and then the look has failed for now."""
    made = [hub.issue(REPO, f"Issue {number}") for number in range(1, 131)]
    github = syncgithub.GitHub(editing(hub, made[10:20]))

    with pytest.raises(syncgithub.Passing) as passing:
        github.changed(REPO, None, None)

    assert passing.value.answer == f"the issues of {REPO} changed on GitHub while their list was read, {syncgithub.READS} times in a row"
    assert ["after" in one.query for one in sent(hub, "issues")] == [False, True] * syncgithub.READS


def repeating(carried: list[str]) -> Callable[..., coduck_gh.ApiAnswer]:
    """gh.api, whose every answer but the first names as the next page the request it answers; it carries five
    requests and fails on the sixth, so that a read without end ends the test."""

    def call(method: str, path: str, body: object | None = None, headers: Mapping[str, str] | None = None) -> coduck_gh.ApiAnswer:
        assert len(carried) < 5, "the list is read without end"
        carried.append(path)
        answer = coduck_gh.api(method, path, body, headers)
        if len(carried) == 1:
            return answer
        return coduck_gh.ApiAnswer(answer.status, {**answer.headers, "link": f'<{ghapi.API}/{path}>; rel="next"'}, answer.body)

    return call


def test_an_answer_that_names_as_the_next_page_a_request_already_sent_is_refused(hub):
    """Only the address that an answer names moves the read of a list on, so one that names a request already
    sent, as a cursor that does not move, would be asked for without end: it is refused, for a list paged by
    cursors and for one paged by number alike."""
    for number in range(1, 131):
        hub.issue(REPO, f"Issue {number}")
    hub.repo(OTHER, milestones=[f"1.{number}.0" for number in range(1, 121)])

    for read, named in ((lambda github: github.changed(REPO, None, None), "after="), (lambda github: github.milestones(OTHER), "page=2")):
        carried: list[str] = []
        with pytest.raises(syncgithub.Refusal) as refusal:
            read(syncgithub.GitHub(repeating(carried)))

        assert (refusal.value.status, refusal.value.answer) == (200, "the answer of GitHub cannot be read: it names as the next page one that was asked for already")
        assert [named in one for one in carried] == [False, True]


def test_the_next_page_is_the_address_marked_next_wherever_it_stands_in_the_header():
    """GitHub's documented header for a middle page of a list paged by number names the page before first."""
    there = f"{ghapi.API}/repositories/1/milestones?state=all&per_page=100"
    link = f'<{there}&page=1>; rel="prev", <{there}&page=3>; rel="next", <{there}&page=5>; rel="last", <{there}&page=1>; rel="first"'

    assert syncgithub.next_page(coduck_gh.ApiAnswer(200, {"link": link}, [])) == "state=all&per_page=100&page=3"


# The side of GitHub: a twin in another case, a twin that is a pull request, and a write answered from another place.


def test_an_address_that_differs_from_githubs_in_case_alone_is_the_same_issue(hub, github):
    """GitHub reads the owner and the name of a repository without regard to case and answers in its own
    spelling, so a twin typed in another case is no twin that moved, and a write to it is no write to another
    issue. The stand-in keeps its repositories by their exact names, so the answers are given to it."""
    twin = hub.issue(REPO, "Keep the split")
    answer = coduck_gh.api("GET", f"repos/{REPO}/issues/1").body
    for op in ("issue", "update", "add-assignees"):
        hub.refuse(op, 200, answer)

    read = github.issue("Pond/DUCKS#1", None)
    updated = github.update("Pond/DUCKS#1", {"title": "Keep the split"})

    assert (read.kind, read.moved_to, read.etag is not None) == ("ok", None, True)
    assert read.issue is not None and (read.issue.address, updated.address) == (twin, twin)
    assert github.add_assignees("POND/ducks#1", [gh.LOGIN]) == frozenset()
    assert [one.path for one in sent(hub, "issue", "update", "add-assignees")[1:]] == ["repos/Pond/DUCKS/issues/1", "repos/Pond/DUCKS/issues/1", "repos/POND/ducks/issues/1/assignees"]


def test_a_twin_that_is_a_pull_request_is_unreadable_and_named_as_one(hub, github):
    """GitHub answers a pull request where an issue is asked for by its number. No list of the GitHub sync holds a
    pull request, and a twin field that names one is read as a twin that cannot be read, so that a sync run
    reports it and leaves its pair alone."""
    pull = hub.pull_request(REPO)

    read = github.issue(pull, None)

    assert read == syncgithub.Read("unreadable", None, None, None, 200, f"{pull} is a pull request, not an issue")
    assert [(one.op, one.status) for one in hub.requests()] == [("issue", 200)]


def test_a_write_answered_with_the_issue_at_another_place_is_refused_as_moved(hub, github):
    """GitHub answers a write to an issue that was transferred with 301. gh follows that answer for a read with a
    read of the new place, and what it does for a write was never seen: where it does the same, the answer is the
    issue at its new place, and nothing was written. Either way the write is refused with 301."""
    hub.repo(OTHER, assignable=(gh.LOGIN, "mallard"))
    twin = hub.issue(REPO, "Keep the split", assignees=[gh.LOGIN])
    moved = hub.transfer(twin, OTHER)
    there = coduck_gh.api("GET", f"repos/{OTHER}/issues/1").body
    for op in ("update", "add-assignees", "remove-assignees"):
        hub.refuse({"op": op, "address": twin}, 200, there)

    for call in (lambda: github.update(twin, {"title": "Keep the split's height"}), lambda: github.add_assignees(twin, ["mallard"]), lambda: github.remove_assignees(twin, [gh.LOGIN])):
        with pytest.raises(syncgithub.Refusal) as followed:
            call()
        assert (followed.value.status, followed.value.answer) == (301, f"the issue moved to {moved}")
    with pytest.raises(syncgithub.Refusal) as raw:
        github.update(twin, {"title": "Keep the split's height"})

    assert (raw.value.status, raw.value.answer) == (301, "Moved Permanently")
    assert [one.status for one in sent(hub, "update", "add-assignees", "remove-assignees")] == [200, 200, 200, 301]
    assert (hub.state_of(moved)["title"], hub.state_of(moved)["assignees"]) == ("Keep the split", [gh.LOGIN])


# The side of GitHub: the login, a repository, and what else it reads.


def test_the_login_and_its_scopes_are_asked_once(hub, github):
    hub.account("mallard", "repo, read:org, project")

    assert (github.login(), github.scopes(), github.login()) == ("mallard", {"repo", "read:org", "project"}, "mallard")
    assert [one.op for one in hub.requests()] == ["user"]


@pytest.mark.parametrize(("scopes", "expected"), [(None, None), ("", frozenset()), ("repo", frozenset({"repo"}))])
def test_the_scopes_are_none_where_the_answer_names_none(hub, scopes: str | None, expected: frozenset[str] | None):
    """A login that is no token of the classic kind gets answers that name no scopes, which is not the same as a
    token that has none."""
    hub.account(gh.LOGIN, scopes)

    assert syncgithub.GitHub().scopes() == expected


@pytest.mark.parametrize(
    ("permission", "push", "triage"),
    [("admin", True, True), ("maintain", True, True), ("write", True, True), ("triage", False, True), ("read", False, False)],
)
def test_a_repository_is_read_with_what_the_login_may_do_there(hub, github, permission: str, push: bool, triage: bool):
    hub.repo(OTHER, private=permission == "admin", permission=permission)

    assert github.repository(OTHER) == syncgithub.Repository(OTHER, permission == "admin", push, triage, True)


def test_a_repository_the_login_cannot_read_is_refused_with_404(hub, github):
    hub.hide(REPO)

    for call in (lambda: github.repository(REPO), lambda: github.repository("pond/swans"), lambda: github.changed(REPO, None, None), lambda: github.statuses(REPO), lambda: github.milestones(REPO)):
        with pytest.raises(syncgithub.Refusal) as refusal:
            call()
        assert refusal.value.status == 404
    assert github.assignable(REPO, gh.LOGIN) is False


def test_the_logins_that_can_be_assigned_are_listed_as_their_accounts_spell_them_page_by_page(hub, github):
    """Rule 841: the list of the logins that can be assigned to the issues of a repository, each as its account
    spells it, read page by page; a repository that gh cannot read is refused."""
    logins = [f"Duck-{number}" for number in range(1, 121)]
    hub.repo(OTHER, assignable=logins)

    assert github.assignees(OTHER) == tuple(logins)
    assert github.assignees(REPO) == (gh.LOGIN,)
    assert [(one.path, one.query) for one in sent(hub, "assignees")] == [("repos/pond/geese/assignees", {"per_page": "100"}), ("repos/pond/geese/assignees", {"per_page": "100", "page": "2"}), ("repos/pond/ducks/assignees", {"per_page": "100"})]
    hub.hide(OTHER)
    with pytest.raises(syncgithub.Refusal) as refusal:
        github.assignees(OTHER)
    assert refusal.value.status == 404


def test_the_milestones_of_a_repository_are_its_numbers_by_their_titles_page_by_page(hub, github):
    titles = [f"1.{number}.0" for number in range(1, 121)]
    hub.repo(OTHER, milestones=titles)

    assert github.milestones(OTHER) == {title: number for number, title in enumerate(titles, 1)}
    assert github.milestones(REPO) == {}
    assert [(one.path, one.query) for one in sent(hub, "milestones")] == [("repos/pond/geese/milestones", {"state": "all", "per_page": "100"}), ("repos/pond/geese/milestones", {"state": "all", "per_page": "100", "page": "2"}), ("repos/pond/ducks/milestones", {"state": "all", "per_page": "100"})]


def test_the_issues_a_login_created_since_a_time_come_newest_first(hub, github):
    """Where a create got no answer, the sync run looks for the issue it may have made: among those of its own
    login, and no pull request."""
    old = hub.issue(REPO, "Told long ago")
    other = hub.issue(REPO, "By a colleague", author="mallard")
    hub.pull_request(REPO)
    first, second = hub.issue(REPO, "Keep the split"), hub.issue(REPO, "Keep the height")
    since = hub.state_of(other)["created_at"]

    found = github.created_by(REPO, gh.LOGIN, since)

    assert [one.address for one in found] == [second, first] and old not in [one.address for one in found]
    (request,) = sent(hub, "created")
    assert (request.path, request.query) == (f"repos/{REPO}/issues", {"state": "all", "creator": gh.LOGIN, "since": since, "sort": "created", "direction": "desc", "per_page": "100"})


def test_the_issues_a_login_created_are_read_whole_where_they_fill_more_than_a_page(hub, github):
    """The list of the issues a login created is the list of a repository's issues, which GitHub pages by cursors:
    the request after the first carries the query of the address that the first answer named as the next page."""
    made = [hub.issue(REPO, f"Issue {number}") for number in range(1, 121)]
    since = hub.state_of(made[0])["created_at"]

    found = github.created_by(REPO, gh.LOGIN, since)

    asked = {"state": "all", "creator": gh.LOGIN, "since": since, "sort": "created", "direction": "desc", "per_page": "100"}
    assert [one.address for one in found] == made[::-1]
    assert [(one.path, one.query) for one in sent(hub, "created")] == [(f"repos/{REPO}/issues", asked), (f"repos/{REPO}/issues", asked | {"after": ghapi.cursor(hub.state_of(made[20])["created_at"], 21), "page": "2"})]


def test_a_twin_that_moved_to_where_the_login_cannot_read_is_moved_with_no_issue(hub, github):
    hub.repo(OTHER)
    twin = hub.issue(REPO, "Keep the split")
    moved = hub.transfer(twin, OTHER, raw=True)
    hub.hide(OTHER)

    assert github.issue(twin, None) == syncgithub.Read("unreadable", None, None, None, 404, "Not Found")
    hub.refuse({"op": "issue", "address": twin}, 301, {"message": "Moved Permanently", "url": f"https://api.github.com/repos/{OTHER}/issues/1"})
    assert github.issue(twin, None) == syncgithub.Read("moved", None, None, moved)
    hub.refuse({"op": "issue", "address": twin}, 301, {"message": "Moved Permanently", "url": "https://api.github.com/repositories/12/issues/1"})
    with pytest.raises(syncgithub.Refusal, match="does not say where to"):
        github.issue(twin, None)


def test_a_twin_that_moved_twice_is_followed_one_place_and_named_with_the_last_one(hub, github):
    """An answer of 301 is followed once. Where the issue moved on from there, it is named with the place that the
    second answer gives and not read, so that a read by number sends two requests at most."""
    hub.repo(OTHER)
    hub.repo("pond/swans")
    twin = hub.issue(REPO, "Keep the split")
    last = hub.transfer(hub.transfer(twin, OTHER, raw=True), "pond/swans", raw=True)

    assert github.issue(twin, None) == syncgithub.Read("moved", None, None, last)
    assert [(one.address, one.status) for one in sent(hub, "issue")] == [(twin, 301), (f"{OTHER}#1", 301)]
    read = github.issue(last, None)
    assert (read.kind, read.issue is not None and read.issue.address) == ("ok", last)


# The side of GitHub: a GitHub Project.


def test_a_github_project_is_read_with_its_title_and_whether_the_login_may_change_it(hub, github):
    mine = hub.project("users/drake/projects/2", "Mine", can_update=False)
    shared = hub.project(PROJECT, "Ducks")

    assert github.project(PROJECT) == (shared, "Ducks", True)
    assert github.project("users/drake/projects/2") == (mine, "Mine", False)
    assert [(str(one.body["query"]).split("(")[0], one.body["variables"]) for one in sent(hub, "project") if isinstance(one.body, dict)] == [("query SyncOrgProject", {"owner": "pond", "number": 7}), ("query SyncUserProject", {"owner": "drake", "number": 2})]
    for missing in ("orgs/pond/projects/8", "users/pond/projects/7"):
        with pytest.raises(syncgithub.Refusal) as refusal:
            github.project(missing)
        assert refusal.value.status == 404


def test_the_items_of_a_github_project_are_its_issues_pull_requests_and_drafts_without_the_archived_ones(hub, github):
    hub.repo(OTHER)
    project = hub.project(PROJECT, "Ducks")
    first, second, gone = hub.issue(REPO, "Keep the split"), hub.issue(OTHER, "Keep the height"), hub.issue(REPO, "Taken out")
    pull = hub.pull_request(REPO)
    items = [hub.item(PROJECT, first), hub.item(PROJECT, pull), hub.draft(PROJECT), hub.item(PROJECT, second), hub.item(PROJECT, gone, archived=True)]

    found = github.items(project)

    assert found == (
        syncgithub.Item(items[0], False, "issue", first, hub.state_of(first)["node_id"], hub.state_of(first)["updated_at"]),
        syncgithub.Item(items[1], False, "pull request", None, None, None),
        syncgithub.Item(items[2], False, "draft", None, None, None),
        syncgithub.Item(items[3], False, "issue", second, hub.state_of(second)["node_id"], hub.state_of(second)["updated_at"]),
    )
    assert github.items_of(hub.state_of(gone)["node_id"]) == {project: syncgithub.Item(items[4], True, "issue", None, hub.state_of(gone)["node_id"], None)}
    assert github.items_of(hub.state_of(hub.issue(REPO, "In no project"))["node_id"]) == {}


def test_the_items_of_a_github_project_are_read_page_by_page(hub, github):
    project = hub.project(PROJECT, "Ducks")
    made = [hub.issue(REPO, f"Issue {number}") for number in range(1, 206)]
    for address in made:
        hub.item(PROJECT, address)

    assert [one.address for one in github.items(project)] == made
    assert [one.body["variables"] for one in sent(hub, "items") if isinstance(one.body, dict)] == [{"project": project, "after": None}, {"project": project, "after": "100"}, {"project": project, "after": "200"}]


def test_an_item_is_put_in_archived_and_brought_back_and_never_deleted(hub, github):
    """Putting in an issue that has an archived item answers that item and leaves it archived, which is what
    bringing it back is for; taking out and bringing back move no update time of the issue."""
    project = hub.project(PROJECT, "Ducks")
    twin = hub.issue(REPO, "Keep the split")
    node, updated = hub.state_of(twin)["node_id"], hub.state_of(twin)["updated_at"]

    item = github.add_item(project, node)
    github.archive_item(project, item)
    archived = (github.items(project), github.items_of(node)[project].archived, github.add_item(project, node))
    github.unarchive_item(project, item)

    assert archived == ((), True, item)
    assert [one.id for one in github.items(project)] == [item]
    assert [(one["id"], one["content"], one["archived"]) for one in hub.items_of(PROJECT)] == [(item, twin, False)]
    assert hub.state_of(twin)["updated_at"] == updated
    assert [one.body["variables"] for one in sent(hub, "add-item", "archive-item", "unarchive-item") if isinstance(one.body, dict)] == [{"project": project, "content": node}, {"project": project, "item": item}, {"project": project, "content": node}, {"project": project, "item": item}]


def test_a_github_project_the_login_may_not_change_or_has_no_scope_for_is_refused_with_403(hub, github):
    locked = hub.project(PROJECT, "Ducks", can_update=False)
    twin = hub.issue(REPO, "Keep the split")
    item = hub.item(PROJECT, twin)

    for call in (lambda: github.add_item(locked, hub.state_of(twin)["node_id"]), lambda: github.archive_item(locked, item), lambda: github.unarchive_item(locked, item)):
        with pytest.raises(syncgithub.Refusal, match="does not have permission") as refusal:
            call()
        assert refusal.value.status == 403
    hub.account(gh.LOGIN, "repo")
    for call in (lambda: github.project(PROJECT), lambda: github.items(locked), lambda: github.items_of(hub.state_of(twin)["node_id"])):
        with pytest.raises(syncgithub.Refusal, match="has not been granted the required scopes") as refusal:
            call()
        assert refusal.value.status == 403
    assert [(one["id"], one["archived"]) for one in hub.items_of(PROJECT)] == [(item, False)]


def test_the_scope_to_read_github_projects_reads_one_and_changes_none(hub, github):
    project = hub.project(PROJECT, "Ducks")
    twin = hub.issue(REPO, "Keep the split")
    hub.account(gh.LOGIN, "repo, read:project")

    assert github.project(PROJECT) == (project, "Ducks", True)
    assert (github.items(project), github.items_of(hub.state_of(twin)["node_id"])) == ((), {})
    with pytest.raises(syncgithub.Refusal, match="has not been granted the required scopes"):
        github.add_item(project, hub.state_of(twin)["node_id"])
    assert hub.items_of(PROJECT) == []


def test_a_deleted_issue_leaves_its_github_project_and_a_transferred_one_stays_in_it(hub, github):
    hub.repo(OTHER)
    project = hub.project(PROJECT, "Ducks")
    first, second = hub.issue(REPO, "Keep the split"), hub.issue(REPO, "Keep the height")
    kept = hub.item(PROJECT, first)
    hub.item(PROJECT, second)

    moved = hub.transfer(first, OTHER)
    hub.delete(second)

    assert [(one.id, one.address) for one in github.items(project)] == [(kept, moved)]
    with pytest.raises(syncgithub.Refusal) as refusal:
        github.items_of(hub.state_of(second)["node_id"])
    assert refusal.value.status == 404


# The side of GitHub: comments.


def test_the_comments_of_an_issue_are_read_page_by_page_and_an_edit_and_a_deletion_show(hub, github):
    """An edit keeps the id and the address of a comment and moves its update time; a deleted comment is gone from
    the list. In the stand-in both move the update time of the issue, which was never checked on GitHub."""
    twin = hub.issue(REPO, "Keep the split")
    made = [hub.comment(twin, f"Comment {number}", by="mallard") for number in range(1, 104)]
    before = hub.state_of(twin)["updated_at"]

    hub.edit_comment(made[0], "Said again")
    edited = hub.state_of(twin)["updated_at"]
    hub.delete_comment(made[1])
    found = github.comments(twin)

    assert [one.id for one in found] == [made[0], *made[2:]]
    assert (found[0].body, found[0].address, found[0].created < found[0].updated) == ("Said again", f"https://github.com/{REPO}/issues/1#issuecomment-{made[0]}", True)
    assert before < edited < hub.state_of(twin)["updated_at"]
    assert [one.query for one in sent(hub, "comments")] == [{"per_page": "100"}, {"per_page": "100", "page": "2"}]


# gh.api: what gh printed, read wherever the answer stands in it.


def program(folder: Path, out: str, code: int) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "gh").write_text(f"#!{sys.executable} -sS\nimport sys\nsys.stdout.write({out!r})\nsys.exit({code})\n")
    (folder / "gh").chmod(0o755)


@pytest.mark.parametrize(
    ("out", "expected"),
    [
        ('warning: a new release of gh is there\nHTTP/2.0 200 OK\r\nEtag: "a1"\r\n\r\n{"login": "drake"}', (200, {"etag": '"a1"'}, {"login": "drake"})),
        ('HTTP/2.0 200 OK\r\nLink: <one>; rel="next"\r\nlink: <two>; rel="last"\r\nX-Empty:\r\n\r\n[]', (200, {"link": '<one>; rel="next", <two>; rel="last"', "x-empty": ""}, [])),
        ("HTTP/2.0 502 Bad Gateway\r\nContent-Type: text/html\r\n\r\n<html>\nBad Gateway\n</html>\n", (502, {"content-type": "text/html"}, "<html>\nBad Gateway\n</html>")),
        ('HTTP/2.0 200 OK\r\n\r\n{\n  "body": "HTTP/1.1 404 Not Found\\nis what it said"\n}\n', (200, {}, {"body": "HTTP/1.1 404 Not Found\nis what it said"})),
        ("HTTP/2.0 304 Not Modified", (304, {}, None)),
    ],
)
def test_api_reads_the_first_status_line_the_headers_after_it_and_whatever_body_follows(tmp_path, monkeypatch, out: str, expected: tuple):
    program(tmp_path / "bin", out, 1)
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))

    answer = coduck_gh.api("GET", "user")

    assert (answer.status, dict(answer.headers), answer.body) == expected


@pytest.mark.parametrize(("out", "words"), [("", "it exited with 3 and printed nothing"), ("To get started with GitHub CLI, please run:  gh auth login\n", "To get started with GitHub CLI, please run:  gh auth login"), ("HTTP 200\n{}", "HTTP 200\n{}")])
def test_a_gh_that_printed_no_status_line_is_unreached_with_what_it_printed(tmp_path, monkeypatch, out: str, words: str):
    program(tmp_path / "bin", out, 3)
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))

    with pytest.raises(coduck_gh.Unreached) as unreached:
        coduck_gh.api("POST", "graphql", {"query": "query SyncStatuses { viewer { login } }", "variables": {}})

    assert str(unreached.value) == f"gh api got no answer: {words}"
