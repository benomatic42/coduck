"""Rules 685 to 698 and 850 to 853: the side of GitHub of the GitHub sync. Every request to GitHub is a start of gh
api with the user's own environment, read whatever gh exits with, and the GitHub sync holds no credential (685). No request
deletes an issue, a comment or an item of a GitHub Project, and none transfers an issue: the GitHub sync takes away
a label or assignees of an issue and nothing else (686, 687). A twin that was transferred is read at its new place and named
as moved, one that was deleted is gone, one that a list lacks is read by its number, and one the login may not read
is named with GitHub's answer and left alone (688 to 690). A look lists what changed since a time, in every state
and with no other filter unless it is given a selection, and reads each page after the first by the address that
the answer before it names as the next, a cursor for the list of issues, with no page number of its own (691); a
selection is sent in the parameters that GitHub's list takes, labels, a milestone by its number, an assignee, a
creator and a state, and the list then holds what passes them (850); its first page carries the tag of the
last answer, and an answer of 304 costs none
of the requests left, while a list that fills its first page has no tag, since no later change shows on that page
(692); a changed answer names the time of its newest change (693). Requests go one at a time,
with a pause after each write (694). Labels and assignees go as additions and removals (695). A create names no
issue status and no state, an issue status is written by its node id in a request of its own, and Duplicate is
never written (696). Every request is one of the list the stand-in knows (697). The comments of an issue are read
by a request of their own, and a new comment moves the update time of its issue (698). Rule 813: the issue statuses
of a repository are read with one request, which asks for no number, since GitHub's GraphQL type of an issue status
has none and refuses a query that names it; the issue status of an issue is matched to that list by its name. The
update times of issues are asked by their node ids, a hundred in one query of GraphQL, and an id that names no
issue any more is answered as none beside the others (852). How many issues a repository has comes from one search
that asks for one entry, and its labels from the first page of their list (853).

The tests call syncgithub.GitHub in their own process, with the stand-in of tests/ghfixtures.py first on the
PATH, whose gh api runs the stand-in for GitHub of tests/ghapi.py; no test sends a request to GitHub. What a rule
says of a sync run, which reads a config and writes locally, is a test of that run, run in the child Python of
ghfixtures.syncing; some of them read the open items through coduck gh sync status."""

from __future__ import annotations

import inspect
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

import ghapi
import ghfixtures as gh
import statefixtures as sf
import system
from coduck import gh as coduck_gh
from coduck import syncgithub
from coduck.syncplan import Remote
from conftest import Result

DOUBLE = "-" * 2
REPO = "pond/ducks"
OTHER = "pond/geese"
PROJECT = "orgs/pond/projects/7"
MODULES = Path(coduck_gh.__file__).parent
# The requests the GitHub sync sends, as the stand-in for GitHub notes each.
OPS = {
    "user",
    "repository",
    "issues",
    "created",
    "issue",
    "create",
    "update",
    "add-labels",
    "remove-label",
    "add-assignees",
    "remove-assignees",
    "assignable",
    "assignees",
    "milestones",
    "count",
    "labels",
    "update-times",
    "comments",
    "post",
    "statuses",
    "set-status",
    "project",
    "items",
    "items-of",
    "memberships",
    "add-item",
    "archive-item",
    "unarchive-item",
}
# The smallest sync config of a product in CoDuck, and the name the tests of a sync run register it under.
NAME = "ducks"
CONFIG = f'format = 1\n\n[product.coduck]\nproduct = "1-coduck"\n\n[product.github]\nrepo = "{REPO}"\n'
LOCAL = "1-keep-the-split"
# The child Python of a sync run that waits after each write, rule 694.
PAUSE = 0.4
PAUSED = f"import sys\nfrom coduck import cli, syncrun\nsyncrun.WRITE_PAUSE = {PAUSE}\nsyncrun.DOUBT_SECONDS = 0\nsys.exit(cli.main(sys.argv[1:]))\n"


@pytest.fixture
def stand_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> gh.Gh:
    """The stand-in for gh, first on the PATH of the test's own process, with git alone behind it."""
    made = gh.stand_in(tmp_path / "gh")
    for name, value in made.env().items():
        monkeypatch.setenv(name, value)
    return made


@pytest.fixture
def hub(stand_in: gh.Gh) -> gh.GitHub:
    """The GitHub behind the stand-in, with one repository that has issue statuses."""
    made = gh.GitHub(stand_in.folder)
    made.repo(REPO)
    return made


@pytest.fixture
def github(hub: gh.GitHub) -> syncgithub.GitHub:
    return syncgithub.GitHub()


def sent(hub: gh.GitHub, *ops: str) -> list[gh.Request]:
    return [one for one in hub.requests() if one.op in ops]


def program(folder: Path, body: str) -> None:
    """A gh of the test's own in the folder: a Python script of the body given."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "gh").write_text(f"#!{sys.executable} -sS\n{body}")
    (folder / "gh").chmod(0o755)


# gh.api: one request that gh api carries.


def test_api_gives_the_status_the_headers_in_lower_case_and_the_json_of_the_body(hub):
    hub.issue(REPO, "Keep the split")

    answer = coduck_gh.api("GET", f"repos/{REPO}/issues/1")

    assert answer.status == 200
    assert isinstance(answer.body, dict) and answer.body["title"] == "Keep the split"
    assert answer.headers["x-oauth-scopes"] == gh.SCOPES
    assert answer.headers["etag"].startswith('W/"')
    assert [name for name in answer.headers if name != name.lower()] == []


def test_api_starts_gh_api_with_the_method_the_headers_and_the_body_on_standard_input(stand_in, hub):
    hub.issue(REPO, "Keep the split")

    coduck_gh.api("GET", f"repos/{REPO}/issues/1", headers={"If-None-Match": 'W/"none"'})
    coduck_gh.api("POST", f"repos/{REPO}/issues", {"title": "Keep the height, too", "body": "It was lost.\n"})

    read, create = stand_in.starts()
    assert read.args == ["api", "-i", "-X", "GET", "-H", 'If-None-Match: W/"none"', f"repos/{REPO}/issues/1"]
    assert create.args == ["api", "-i", "-X", "POST", DOUBLE + "input", "-", f"repos/{REPO}/issues"]
    assert hub.requests()[-1].body == {"title": "Keep the height, too", "body": "It was lost.\n"}
    assert hub.requests()[0].headers == {"if-none-match": 'W/"none"'}


def test_api_reads_an_answer_of_304_which_has_no_body_though_gh_ends_with_1(hub):
    hub.issue(REPO, "Keep the split")
    tag = coduck_gh.api("GET", f"repos/{REPO}/issues/1").headers["etag"]

    answer = coduck_gh.api("GET", f"repos/{REPO}/issues/1", headers={"If-None-Match": tag})

    assert (answer.status, answer.body, answer.headers["etag"]) == (304, None, tag)


def test_api_reads_an_answer_of_404_with_its_body_though_gh_ends_with_1(hub):
    answer = coduck_gh.api("GET", f"repos/{REPO}/issues/5")

    assert answer.status == 404
    assert isinstance(answer.body, dict) and answer.body["message"] == "Not Found"


def test_api_gives_no_body_for_an_answer_that_has_none(hub):
    answer = coduck_gh.api("GET", f"repos/{REPO}/assignees/{gh.LOGIN}")

    assert (answer.status, answer.body) == (204, None)


@pytest.mark.parametrize(
    ("out", "code", "expected"),
    [
        # What gh api -i was seen to print for an answer of 304 and for one of 404, each with exit 1.
        ('HTTP/2.0 304 Not Modified\r\nEtag: "a1"\r\nX-Ratelimit-Remaining: 4999\r\n\r\n', 1, (304, {"etag": '"a1"', "x-ratelimit-remaining": "4999"}, None)),
        ('HTTP/2.0 404 Not Found\r\nContent-Type: application/json; charset=utf-8\r\n\r\n{"message":"Not Found","status":"404"}', 1, (404, {"content-type": "application/json; charset=utf-8"}, {"message": "Not Found", "status": "404"})),
        ('HTTP/1.1 201 Created\nLocation: there\n\n{"number": 4}\n', 0, (201, {"location": "there"}, {"number": 4})),
        ("HTTP/2.0 204 No Content\r\n\r\n", 0, (204, {}, None)),
    ],
)
def test_api_reads_the_status_line_whatever_gh_ends_with(tmp_path, monkeypatch, out: str, code: int, expected: tuple):
    program(tmp_path / "bin", f"import sys\nsys.stdout.write({out!r})\nsys.stderr.write('gh: HTTP\\n')\nsys.exit({code})\n")
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))

    answer = coduck_gh.api("GET", "user")

    assert (answer.status, dict(answer.headers), answer.body) == expected


def test_a_gh_that_cannot_start_is_unreached(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(gh.only_git(tmp_path / "git")))

    with pytest.raises(coduck_gh.Unreached, match="gh api could not run"):
        coduck_gh.api("GET", "user")


def test_a_gh_that_prints_no_status_line_is_unreached_in_its_own_words(hub):
    hub.refuse("user", 0, "error connecting to api.github.com")

    with pytest.raises(coduck_gh.Unreached, match="error connecting to api.github.com"):
        coduck_gh.api("GET", "user")


def test_a_gh_that_outlives_its_time_is_stopped_with_its_group_and_unreached(tmp_path, monkeypatch):
    """The gh of this test never ends by itself: it is stopped once API_SECONDS are over, and no process of it is
    left, also where the machine was too busy for it to start within that time."""
    program(tmp_path / "bin", f"import os, time\nopen({str(tmp_path / 'pid')!r}, 'w').write(str(os.getpid()))\ntime.sleep(60)\n")
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(coduck_gh, "API_SECONDS", 1)
    began = time.monotonic()

    with pytest.raises(coduck_gh.Unreached, match="did not end within 1 seconds"):
        coduck_gh.api("GET", "user")

    assert time.monotonic() - began < 30
    started = (tmp_path / "pid").read_text() if (tmp_path / "pid").exists() else ""
    assert not (started.isdigit() and system.alive(int(started)))


# Rule 685.


def test_every_request_is_a_start_of_gh_api_in_the_users_environment_and_carries_no_credential(stand_in, hub, github, isolated, monkeypatch):
    """Each method sends its requests by starting gh api, which finds the user's configuration of gh and whatever
    token the user's environment holds; no argument and no header of a request holds a token."""
    monkeypatch.setenv("GH_TOKEN", "the-token-of-the-user")
    hub.project(PROJECT, "Ducks")

    github.login()
    github.repository(REPO)
    made = github.create(REPO, "Keep the split", "It was lost.", ["bug"], [gh.LOGIN], None)
    github.update(made.address, {"title": "Keep the split's height"})
    github.changed(REPO, None, None)
    github.statuses(REPO)
    github.items(github.project(PROJECT)[0])

    starts = stand_in.starts()
    assert len(starts) == len(hub.requests()) >= 8
    assert {tuple(start.args[:2]) for start in starts} == {("api", "-i")}
    assert {start.env.get("GH_CONFIG_DIR") for start in starts} == {str(isolated.home / ".config" / "gh")}
    assert {start.env.get("GH_TOKEN") for start in starts} == {"the-token-of-the-user"}
    assert [start.args for start in starts if "the-token-of-the-user" in json.dumps(start.args)] == []
    assert [one.headers for one in hub.requests() if one.headers] == []


def test_the_github_sync_names_no_credential():
    """Neither a module of the GitHub sync nor the function of gh.py that carries its requests names a token of gh,
    a header that carries one, or the command of gh that prints one."""
    words = ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "Authorization", "auth token", "hosts.yml")
    texts = {path.name: path.read_text() for path in sorted(MODULES.glob("sync*.py"))} | {"gh.api": inspect.getsource(coduck_gh.api)}

    assert len(texts) == 9
    assert {name: found for name, text in texts.items() if (found := [word for word in words if word.casefold() in text.casefold()])} == {}


# Rules 686 and 687.


def test_no_request_deletes_an_issue_a_comment_or_an_item_and_none_transfers_an_issue(hub, github):
    """Every write the side of GitHub has, made once: the only requests that take something away are the removal
    of a label and of assignees of an issue, and the only mutations those that set an issue status, put an item in,
    archive it and bring it back. The issue, its comment and its item are all still there."""
    hub.repo(OTHER, assignable=(gh.LOGIN, "mallard"))
    project = hub.project(PROJECT, "Ducks")
    made = github.create(OTHER, "Keep the split", "It was lost.", ["bug", "page"], [gh.LOGIN], None)
    github.update(made.address, {"title": "Keep the split's height", "body": "Lost on every row."})
    github.set_status(made.node_id, "S_3")
    github.add_labels(made.address, ["urgent"])
    github.remove_label(made.address, "bug")
    github.add_assignees(made.address, ["mallard"])
    github.remove_assignees(made.address, [gh.LOGIN])
    posted = github.post(made.address, "Seen on the board as well.")
    item = github.add_item(project, made.node_id)
    github.archive_item(project, item)
    github.unarchive_item(project, item)

    writes = [one for one in hub.requests() if one.method != "GET"]
    mutations = [str(one.body["query"]).split("{")[1].split("(")[0].strip() for one in writes if isinstance(one.body, dict) and str(one.body.get("query", "")).startswith("mutation")]
    assert [(one.op, one.path) for one in writes if one.method == "DELETE"] == [("remove-label", "repos/pond/geese/issues/1/labels/bug"), ("remove-assignees", "repos/pond/geese/issues/1/assignees")]
    assert mutations == ["updateIssue", "addProjectV2ItemById", "archiveProjectV2Item", "unarchiveProjectV2Item"]
    assert hub.unsent() == []
    held = hub.state_of(made.address)
    assert (held["deleted"], held["moved_to"], held["repo"]) == (False, None, OTHER)
    assert [comment["id"] for comment in held["comments"]] == [posted.id]
    assert [(one["id"], one["archived"]) for one in hub.items_of(PROJECT)] == [(item, False)]


# Rules 688 to 690.


@pytest.mark.parametrize("raw", [False, True])
def test_a_twin_that_was_transferred_is_read_at_its_new_place_and_named_as_moved(hub, github, raw: bool):
    """gh follows GitHub to the new place, so the answer is the issue of another repository than the one asked
    for; where the answer is GitHub's own 301, the issue is read at the place that answer names."""
    hub.repo(OTHER)
    twin = hub.issue(REPO, "Keep the split", "It was lost.")
    moved = hub.transfer(twin, OTHER, raw=raw)

    read = github.issue(twin, None)

    assert (read.kind, read.moved_to) == ("moved", moved)
    assert read.issue is not None and (read.issue.address, read.issue.values["title"]) == (moved, "Keep the split")
    assert read.etag == github.issue(moved, None).etag
    assert [one.status for one in sent(hub, "issue")][:1] == [301 if raw else 200]


def test_a_twin_that_was_deleted_is_gone(hub, github):
    twin = hub.issue(REPO, "Keep the split")
    hub.delete(twin)

    assert github.issue(twin, None) == syncgithub.Read("gone", None, None, None)
    assert [one.status for one in hub.requests()] == [410]


def test_a_new_twin_that_a_list_lacks_is_read_by_its_number(hub, github):
    """Rule 689: GitHub's list holds a new issue only some seconds after it was made, while a read by its number
    finds it at once."""
    hub.lag(3)
    made = github.create(REPO, "Keep the split", "It was lost.", [], [], None)

    listed = github.changed(REPO, None, None)
    read = github.issue(made.address, None)

    assert [one.address for one in listed.issues] == []
    assert (read.kind, read.moved_to) == ("ok", None)
    assert read.issue is not None and (read.issue.address, read.issue.values["title"]) == (made.address, "Keep the split")


@pytest.mark.parametrize("status", [404, 403])
def test_a_twin_the_login_may_not_read_is_unreadable_with_the_answer_of_github(hub, github, status: int):
    """Rule 690: GitHub answers 404 for a repository the login may not read and 403 for one it may not reach for
    another reason; neither says that the twin is gone, and no request follows the read."""
    twin = hub.issue(REPO, "Keep the split")
    if status == 404:
        hub.hide(REPO)
    else:
        hub.refuse("issue", 403, "Resource protected by organization SAML enforcement.")

    read = github.issue(twin, 'W/"the-tag-of-the-last-read"')

    assert (read.kind, read.issue, read.etag, read.moved_to, read.status) == ("unreadable", None, None, None, status)
    assert read.answer == ("Not Found" if status == 404 else "Resource protected by organization SAML enforcement.")
    assert [(one.method, one.op) for one in hub.requests()] == [("GET", "issue")]


def test_a_twin_read_with_the_tag_of_its_last_read_is_the_same_while_it_did_not_change(hub, github):
    twin = hub.issue(REPO, "Keep the split")
    first = github.issue(twin, None)
    left = hub.remaining()

    again = github.issue(twin, first.etag)
    hub.edit(twin, title="Keep the split's height")
    changed = github.issue(twin, first.etag)

    assert again == syncgithub.Read("same", None, first.etag, None)
    assert hub.remaining() == left - 1
    assert changed.kind == "ok" and changed.etag != first.etag
    assert changed.issue is not None and changed.issue.values["title"] == "Keep the split's height"


# Rules 691 to 693.


def test_a_look_lists_what_changed_since_a_time_in_every_state_and_with_no_other_filter(hub, github):
    """The request names the time and asks for open and closed issues alike, oldest change first; it names no
    label, assignee, milestone or issue status, so a twin that lost its label or was closed is in the answer."""
    old = hub.issue(REPO, "Told long ago", labels=["page"])
    kept = hub.issue(REPO, "Keep the split", labels=["page"], assignees=[gh.LOGIN], milestone="1.8.0")
    closed = hub.issue(REPO, "Done with", labels=["page"])
    since = hub.state_of(kept)["updated_at"]
    hub.edit(kept, labels=[])
    hub.edit(closed, status="Done")

    listing = github.changed(REPO, since, None)

    (request,) = sent(hub, "issues")
    assert (request.method, request.path) == ("GET", f"repos/{REPO}/issues")
    assert request.query == {"state": "all", "per_page": "100", "sort": "updated", "direction": "asc", "since": since}
    assert request.headers == {}
    assert [one.address for one in listing.issues] == [kept, closed] and old not in [one.address for one in listing.issues]
    assert listing.issues[0] == Remote(kept, {"title": "Keep the split", "text": "", "state": "S_2", "labels": frozenset(), "assignees": frozenset({gh.LOGIN}), "milestone": "1.8.0"}, hub.state_of(kept)["node_id"], gh.LOGIN, hub.state_of(kept)["updated_at"], frozenset())
    assert listing.issues[1].values["state"] == "S_6"
    assert (listing.same, listing.etag is not None) == (False, True)


def test_the_first_look_reads_the_whole_list_page_by_page_and_leaves_pull_requests_out(hub, github):
    made = [hub.issue(REPO, f"Issue {number}") for number in range(1, 102)]
    pull = hub.pull_request(REPO)

    listing = github.changed(REPO, None, None)

    asked = {"state": "all", "per_page": "100", "sort": "updated", "direction": "asc"}
    assert [one.query for one in sent(hub, "issues")] == [asked, asked | {"after": ghapi.cursor(hub.state_of(made[99])["updated_at"], 100), "page": "2"}]
    assert [one.address for one in listing.issues] == made
    assert pull not in [one.address for one in listing.issues]
    assert listing.newest == hub.state_of(pull)["updated_at"]


def test_a_list_of_more_than_two_pages_is_read_whole_by_the_cursor_that_each_answer_names(hub, github):
    """Rule 691: GitHub names the next page of the list of a repository's issues by a cursor, in the address that
    the header of an answer marks as the next one, and refuses a page number deep into a long list. So the first
    request names no page, and each one after it carries the query of that address, as GitHub gave it, with the
    path of the first: the cursor of the last issue of the page before, and beside it the page number that GitHub
    writes there, which it counts on from the request before. The side of GitHub counts no pages, and every issue
    is read, each once."""
    made = [hub.issue(REPO, f"Issue {number}") for number in range(1, 231)]
    since = hub.state_of(made[0])["updated_at"]

    listing = github.changed(REPO, since, None)

    asked = {"state": "all", "per_page": "100", "sort": "updated", "direction": "asc", "since": since}
    assert [one.address for one in listing.issues] == made
    assert [(one.path, one.query, one.status) for one in sent(hub, "issues")] == [
        (f"repos/{REPO}/issues", asked, 200),
        (f"repos/{REPO}/issues", asked | {"after": ghapi.cursor(hub.state_of(made[99])["updated_at"], 100), "page": "2"}, 200),
        (f"repos/{REPO}/issues", asked | {"after": ghapi.cursor(hub.state_of(made[199])["updated_at"], 200), "page": "3"}, 200),
    ]
    assert hub.unsent() == []


def test_a_list_that_github_pages_by_number_is_read_whole_by_the_number_that_each_answer_names(hub, github):
    """Rule 691: where the address of the next page names a page number, as that of the milestones of a
    repository does, the next request carries that number; the first request names none."""
    titles = [f"1.{number}.0" for number in range(1, 231)]
    hub.repo(OTHER, milestones=titles)

    found = github.milestones(OTHER)

    asked = {"state": "all", "per_page": "100"}
    assert found == {title: number for number, title in enumerate(titles, 1)}
    assert [(one.path, one.query) for one in sent(hub, "milestones")] == [(f"repos/{OTHER}/milestones", asked), (f"repos/{OTHER}/milestones", asked | {"page": "2"}), (f"repos/{OTHER}/milestones", asked | {"page": "3"})]


def test_page_1_is_sent_again_with_its_tag_and_an_answer_of_304_is_the_same_list_at_no_cost(hub, github):
    """Rule 692: the tag goes with page 1 alone. While nothing changed the answer is 304, which is read as the same
    list and is not counted against the requests left; once something changed, every page is read again."""
    made = [hub.issue(REPO, f"Issue {number}") for number in range(1, 4)]
    since = hub.state_of(made[0])["updated_at"]
    first = github.changed(REPO, since, None)
    left = hub.remaining()

    again = github.changed(REPO, since, first.etag)
    once_more = github.changed(REPO, since, first.etag)

    assert first.etag is not None
    assert (again, once_more) == (syncgithub.Listing(True, (), first.etag, None),) * 2
    assert hub.remaining() == left
    assert [("after" in one.query, one.headers, one.status) for one in sent(hub, "issues")[1:]] == [(False, {"if-none-match": first.etag}, 304)] * 2

    hub.edit(made[1], title="Keep the split")
    changed = github.changed(REPO, since, first.etag)

    assert (changed.same, [one.address for one in changed.issues]) == (False, [made[0], made[2], made[1]])
    assert changed.etag not in (None, first.etag)
    assert hub.remaining() == left - 1

    made += [hub.issue(REPO, f"Issue {number}") for number in range(4, 102)]
    grown = github.changed(REPO, since, changed.etag)

    assert [("after" in one.query, one.headers, one.status) for one in sent(hub, "issues")[4:]] == [(False, {"if-none-match": changed.etag}, 200), (True, {}, 200)]
    assert (grown.same, len(grown.issues), grown.issues[-1].address) == (False, 101, made[100])
    assert hub.remaining() == left - 3


def test_a_list_that_fills_its_first_page_has_no_tag_so_that_the_next_look_reads_every_page(hub, github):
    """Rule 692: the oldest change comes first, so a change puts its issue at the end of the list. Once the first
    page is full it stays as it is whatever changes after it, a new issue and a change of an issue of a later page
    alike, and its tag would be answered 304 for a list that changed. So a listing whose first page is full names
    no tag, and the look after it reads every page."""
    made = [hub.issue(REPO, f"Issue {number}") for number in range(1, 101)]
    since = hub.state_of(made[0])["updated_at"]

    full = github.changed(REPO, since, None)
    new = hub.issue(REPO, "Keep the split")
    grown = github.changed(REPO, since, full.etag)
    hub.edit(new, title="Keep the split's height")
    edited = github.changed(REPO, since, grown.etag)

    assert (full.same, len(full.issues), full.etag) == (False, 100, None)
    assert (grown.same, grown.etag, [one.address for one in grown.issues[-2:]]) == (False, None, [made[99], new])
    assert (edited.same, edited.etag, edited.issues[-1].values["title"]) == (False, None, "Keep the split's height")
    assert [("after" in one.query, one.headers, one.status) for one in sent(hub, "issues")] == [(False, {}, 200), (False, {}, 200), (True, {}, 200), (False, {}, 200), (True, {}, 200)]


def test_a_changed_listing_names_the_time_of_its_newest_change(hub, github):
    """Rule 693: the half the side of GitHub holds. The sync run moves the time it reads from to one minute before
    this one."""
    first, second = hub.issue(REPO, "Keep the split"), hub.issue(REPO, "Keep the height")
    hub.edit(first, title="Keep the split's height")

    listing = github.changed(REPO, None, None)

    assert listing.newest == hub.state_of(first)["updated_at"] > hub.state_of(second)["updated_at"]
    assert github.changed(REPO, None, listing.etag).newest is None
    assert syncgithub.GitHub().changed(REPO, listing.newest, None).issues[0].address == first


# Rule 850: what a list is asked with beside a time.

# What each issue of the repository of the selections holds beside its title, by its place in a row of ten: the
# others hold nothing of it.
HELD = {
    3: {"labels": ["Page", "bug"]},
    4: {"labels": ["page"]},
    5: {"milestone": "1.9.0"},
    6: {"assignees": ["Mallard"]},
    7: {"author": "Teal"},
    8: {"status": "Done"},
    9: {"labels": ["page", "Bug"], "milestone": "1.9.0", "assignees": ["Mallard"], "author": "Teal", "status": "Done"},
}
# A selection, the parameters it is sent as, and the places of a row of ten that it passes.
SELECTIONS = [
    (syncgithub.Selection(), {"state": "all"}, tuple(range(10))),
    (syncgithub.Selection(labels=("page",)), {"state": "all", "labels": "page"}, (3, 4, 9)),
    (syncgithub.Selection(labels=("PAGE", "bug")), {"state": "all", "labels": "PAGE,bug"}, (3, 9)),
    (syncgithub.Selection(milestone=2), {"state": "all", "milestone": "2"}, (5, 9)),
    (syncgithub.Selection(assignee="mallard"), {"state": "all", "assignee": "mallard"}, (6, 9)),
    (syncgithub.Selection(creator="teal"), {"state": "all", "creator": "teal"}, (7, 9)),
    (syncgithub.Selection(state="open"), {"state": "open"}, (0, 1, 2, 3, 4, 5, 6, 7)),
    (syncgithub.Selection(state="closed"), {"state": "closed"}, (8, 9)),
    (syncgithub.Selection(labels=("bug", "page"), milestone=2, assignee="MALLARD", creator="TEAL", state="closed"), {"state": "closed", "labels": "bug,page", "milestone": "2", "assignee": "MALLARD", "creator": "TEAL"}, (9,)),
]


@pytest.mark.parametrize(("selection", "asked", "places"), SELECTIONS, ids=[" ".join(f"{key}={value}" for key, value in asked.items()) for _, asked, _ in SELECTIONS])
def test_a_selection_is_sent_in_the_parameters_of_githubs_list_and_the_list_holds_what_passes_them(hub, selection: syncgithub.Selection, asked: dict, places: tuple[int, ...]):
    """Rule 850: a look that is given a selection sends it with the list: the labels with commas between them, of
    which GitHub gives the issues that hold every one, the milestone by its number, one login that is assigned,
    the login that created the issue, and the state, open, closed or all; GitHub reads a label and a login without
    regard to case. The repository holds more issues than a page takes, and the list holds those that pass, each
    page with the same parameters. A selection that names nothing asks for every issue, as a look did before."""
    hub.repo(OTHER, milestones=("1.8.0", "1.9.0"), assignable=(gh.LOGIN, "Mallard"))
    made = [hub.issue(OTHER, f"Issue {number}", **HELD.get(number % 10, {})) for number in range(250)]
    hub.pull_request(OTHER)
    github = syncgithub.GitHub()

    listing = github.changed(OTHER, None, None, selection)

    requests = sent(hub, "issues")
    sent_with = {"per_page": "100", "sort": "updated", "direction": "asc"} | asked
    assert [one.address for one in listing.issues] == [address for number, address in enumerate(made) if number % 10 in places]
    assert [{key: value for key, value in one.query.items() if key not in ("after", "page")} for one in requests] == [sent_with] * len(requests)
    assert len(requests) == -(-(25 * len(places) + (selection in (syncgithub.Selection(), syncgithub.Selection(state="open")))) // 100)
    assert hub.unsent() == []


def test_a_selection_goes_with_the_time_and_the_tag_of_a_look(hub, github):
    """Rules 692 and 850: the time and the tag go with a selection as they go with the whole list: the list holds
    what passes the selection and changed since the time, an answer of 304 is the same list, and an issue that
    comes to pass the selection changes that list, while one that passes nothing of it does not."""
    old = hub.issue(REPO, "Told long ago", labels=["page"])
    kept, other = hub.issue(REPO, "Keep the split", labels=["page"]), hub.issue(REPO, "Keep the height")
    since = hub.state_of(kept)["updated_at"]
    selection = syncgithub.Selection(labels=("page",))

    first = github.changed(REPO, since, None, selection)
    hub.edit(other, title="Keep the height of the split")
    again = github.changed(REPO, since, first.etag, selection)
    hub.edit(other, labels=["Page"])
    grown = github.changed(REPO, since, first.etag, selection)

    assert [one.query for one in sent(hub, "issues")] == [{"state": "all", "labels": "page", "per_page": "100", "sort": "updated", "direction": "asc", "since": since}] * 3
    assert ([one.address for one in first.issues], old in [one.address for one in first.issues]) == ([kept], False)
    assert again == syncgithub.Listing(True, (), first.etag, None)
    assert (grown.same, [one.address for one in grown.issues]) == (False, [kept, other])


# Rule 852: the update times of the issues that a look knows.


def test_the_update_times_of_issues_are_asked_by_their_node_ids_a_hundred_in_a_request(hub, github):
    """Rule 852: one query of GraphQL names up to a hundred node ids and answers, for each, where the issue is and
    when it last changed, which reads no issue: 230 issues take three requests, and no list and no issue is read."""
    made = [hub.issue(REPO, f"Issue {number}") for number in range(1, 231)]
    hub.edit(made[7], title="Keep the split")
    ids = [hub.state_of(address)["node_id"] for address in made]

    found = github.update_times(ids)

    requests = hub.requests()
    assert found == {node: (address, hub.state_of(address)["updated_at"]) for node, address in zip(ids, made, strict=True)}
    assert [(one.op, one.method, one.path) for one in requests] == [("update-times", "POST", "graphql")] * 3
    assert [one.body["variables"] for one in requests if isinstance(one.body, dict)] == [{"ids": ids[:100]}, {"ids": ids[100:200]}, {"ids": ids[200:]}]
    assert all(isinstance(one.body, dict) and one.body["query"].startswith("query ") and "updatedAt" in one.body["query"] for one in requests)
    assert github.update_times([]) == {} and len(hub.requests()) == 3


def test_an_id_that_names_no_issue_any_more_is_answered_as_none_beside_the_others(hub, github):
    """Rule 852: GitHub answers an id that it cannot resolve with null in its place and an error of the type
    NOT_FOUND beside the data of the others, for which gh ends with 1 and prints the answer all the same. Such an
    id is none here, as is one that names a pull request, and the others are read: an issue that was transferred
    keeps its node id and is named where it is now."""
    hub.repo(OTHER)
    kept, deleted, moved, pull = hub.issue(REPO, "Keep the split"), hub.issue(REPO, "Told long ago"), hub.issue(REPO, "Keep the height"), hub.pull_request(REPO)
    ids = {address: hub.state_of(address)["node_id"] for address in (kept, deleted, moved, pull)}
    hub.delete(deleted)
    there = hub.transfer(moved, OTHER)

    found = github.update_times([ids[deleted], ids[kept], "I_never", ids[moved], ids[pull]])

    assert found == {ids[deleted]: None, ids[kept]: (kept, hub.state_of(kept)["updated_at"]), "I_never": None, ids[moved]: (there, hub.state_of(there)["updated_at"]), ids[pull]: None}
    assert [(one.op, one.status) for one in hub.requests()] == [("update-times", 200)]


def test_another_error_of_the_query_for_the_update_times_is_a_failure(hub, github):
    """Rule 852: only an id that names nothing is taken. Any other error of the query fails as an error of
    GraphQL does: a rate limit goes away, and anything else stays."""
    twin = hub.state_of(hub.issue(REPO, "Keep the split"))["node_id"]
    hub.refuse("update-times", 200, {"data": {"nodes": [None]}, "errors": [{"type": "RATE_LIMITED", "message": "API rate limit exceeded"}]})
    hub.refuse("update-times", 200, {"data": {"nodes": [None]}, "errors": [{"type": "NOT_FOUND", "message": "Could not resolve"}, {"type": "FORBIDDEN", "message": "Resource not accessible"}]})
    hub.refuse("update-times", 200, {"data": {"nodes": []}})

    with pytest.raises(syncgithub.Passing):
        github.update_times([twin])
    with pytest.raises(syncgithub.Refusal) as refused:
        github.update_times([twin])
    with pytest.raises(syncgithub.Refusal, match="no node for each id"):
        github.update_times([twin])

    assert (refused.value.status, refused.value.answer) == (403, "Resource not accessible")


# Rule 853: what setup shows of a repository.


def test_the_number_of_issues_of_a_repository_comes_from_one_search_that_reads_no_list(hub, github):
    """Rule 853: the search is asked for the issues of the repository and for one entry, and its answer names how
    many there are, open and closed, without the pull requests. No list of issues is read."""
    for number in range(1, 131):
        hub.issue(REPO, f"Issue {number}", state="closed" if number % 2 else "open")
    hub.pull_request(REPO)

    found = github.count(REPO)

    (request,) = hub.requests()
    assert found == 130
    assert (request.op, request.method, request.path, request.query) == ("count", "GET", "search/issues", {"q": f"repo:{REPO} is:issue", "per_page": "1"})
    assert syncgithub.GitHub().count(REPO) == 130 and sent(hub, "issues") == []


def test_the_number_of_issues_of_a_repository_that_gh_cannot_search_is_refused(hub, github):
    hub.hide(REPO)

    with pytest.raises(syncgithub.Refusal) as refused:
        github.count(REPO)

    assert refused.value.status == 422 and "cannot be searched" in refused.value.answer


def test_the_labels_of_a_repository_are_those_of_the_first_page_of_their_list(hub, github):
    """Rule 853: one request reads the first page of the labels of a repository, by their names, and says whether
    the list goes on after it. No issue is read for them."""
    hub.repo(OTHER)
    hub.issue(REPO, "Keep the split", labels=["page", "Bug"])
    hub.issue(REPO, "Keep the height", labels=["bug", "search"])
    for number in range(1, 106):
        hub.issue(OTHER, f"Issue {number}", labels=[f"label-{number:03}"])

    few, many, again = github.labels(REPO), github.labels(OTHER), syncgithub.GitHub().labels(REPO)

    assert few == (("page", "Bug", "search"), False) == again
    assert many == (tuple(f"label-{number:03}" for number in range(1, 101)), True)
    assert [(one.op, one.method, one.path, one.query) for one in hub.requests()] == [("labels", "GET", f"repos/{repo}/labels", {"per_page": "100"}) for repo in (REPO, OTHER, REPO)]


# Rule 694.


def test_a_pause_follows_each_write_and_no_read(hub, monkeypatch):
    """The call that the sync run wraps around gh.api waits after each request that writes, for as long as the
    pause it is given says at that moment: after a create, an update, a removal and a mutation of GraphQL, and
    neither after a read nor after a query of GraphQL."""
    pause = [0.3]
    slept: list[float] = []
    monkeypatch.setattr(syncgithub, "time", SimpleNamespace(sleep=slept.append))
    github = syncgithub.GitHub(syncgithub.paced(coduck_gh.api, lambda: pause[0]))

    github.login()
    github.statuses(REPO)
    github.changed(REPO, None, None)
    github.assignable(REPO, gh.LOGIN)
    assert slept == []
    made = github.create(REPO, "Keep the split", "", ["bug"], [], None)
    github.issue(made.address, None)
    github.update(made.address, {"title": "Keep the split's height"})
    github.set_status(made.node_id, "S_3")
    github.remove_label(made.address, "bug")
    pause[0] = 0.1
    github.post(made.address, "Fixed in the next release.")
    github.comments(made.address)

    assert slept == [0.3, 0.3, 0.3, 0.3, 0.1]
    assert [one.op for one in hub.requests() if one.method != "GET" and one.op != "statuses"] == ["create", "update", "set-status", "remove-label", "post"]


def test_requests_go_one_at_a_time_and_the_next_one_starts_no_sooner_than_the_pause_after_a_write(hub):
    """Each request has been answered before the next one starts, and the one after a write comes to GitHub no
    sooner than the pause after that write was answered."""
    github = syncgithub.GitHub(syncgithub.paced(coduck_gh.api, lambda: 0.3))

    made = github.create(REPO, "Keep the split", "", [], [], None)
    github.update(made.address, {"title": "Keep the split's height"})
    github.set_status(made.node_id, "S_3")
    github.issue(made.address, None)

    create, _, update, status, read = hub.requests()
    assert [one.op for one in (create, update, status, read)] == ["create", "update", "set-status", "issue"]
    assert min(update.at - create.at, status.at - update.at, read.at - status.at) >= 0.3
    assert [one.at for one in hub.requests()] == sorted(one.at for one in hub.requests())


def test_the_pause_follows_a_write_that_got_no_answer(hub):
    """A write that gh did not finish may have reached GitHub all the same, so the next request waits as well."""
    github = syncgithub.GitHub(syncgithub.paced(coduck_gh.api, lambda: 0.3))
    hub.refuse("create", 0, "error connecting to api.github.com")
    began = time.monotonic()

    with pytest.raises(syncgithub.Passing):
        github.create(REPO, "Keep the split", "", [], [], None)

    assert time.monotonic() - began >= 0.3


# Rule 695.


def test_labels_and_assignees_go_as_additions_and_removals(hub, github):
    """One request adds a set of labels, one takes one label away, one adds a set of assignees and one takes a set
    of them away, each answered with what the issue holds then; an update of an issue carries neither."""
    hub.repo(OTHER, assignable=(gh.LOGIN, "mallard", "teal"))
    twin = hub.issue(OTHER, "Keep the split", labels=["bug", "page", "old"], assignees=[gh.LOGIN, "teal"])

    assert github.add_labels(twin, ["urgent", "split/height"]) == {"bug", "page", "old", "urgent", "split/height"}
    assert github.remove_label(twin, "old") == {"bug", "page", "urgent", "split/height"}
    assert github.remove_label(twin, "split/height") == {"bug", "page", "urgent"}
    assert github.add_assignees(twin, ["mallard"]) == {gh.LOGIN, "teal", "mallard"}
    assert github.remove_assignees(twin, [gh.LOGIN, "teal"]) == {"mallard"}
    with pytest.raises(ValueError, match="labels"):
        github.update(twin, {"labels": ["bug"]})
    with pytest.raises(ValueError, match="assignees"):
        github.update(twin, {"title": "Keep the split's height", "assignees": []})

    assert [(one.method, one.path, one.body) for one in hub.requests()] == [
        ("POST", "repos/pond/geese/issues/1/labels", {"labels": ["urgent", "split/height"]}),
        ("DELETE", "repos/pond/geese/issues/1/labels/old", None),
        ("DELETE", "repos/pond/geese/issues/1/labels/split%2Fheight", None),
        ("POST", "repos/pond/geese/issues/1/assignees", {"assignees": ["mallard"]}),
        ("DELETE", "repos/pond/geese/issues/1/assignees", {"assignees": [gh.LOGIN, "teal"]}),
    ]
    assert (hub.state_of(twin)["labels"], hub.state_of(twin)["assignees"], hub.state_of(twin)["title"]) == (["bug", "page", "urgent"], ["mallard"], "Keep the split")


# Rule 696.


def test_a_create_names_no_issue_status_and_no_state_and_the_new_issue_is_open(hub, github):
    made = github.create(REPO, "Keep the split", "It was lost.", ["bug"], [gh.LOGIN], None)

    (request,) = sent(hub, "create")
    assert (request.method, request.path) == ("POST", f"repos/{REPO}/issues")
    assert request.body == {"title": "Keep the split", "body": "It was lost.", "labels": ["bug"], "assignees": [gh.LOGIN]}
    assert made.values == {"title": "Keep the split", "text": "It was lost.", "state": "S_2", "labels": frozenset({"bug"}), "assignees": frozenset({gh.LOGIN}), "milestone": None}
    assert (hub.state_of(made.address)["state"], hub.state_of(made.address)["status"]) == ("open", "Backlog")


def test_an_issue_status_is_written_by_its_node_id_in_a_request_of_its_own(hub, github):
    """Done closes the issue as completed and Todo opens it again, each by the one request that sets the issue
    status: no update names a state."""
    made = github.create(REPO, "Keep the split", "", [], [], None)

    github.set_status(made.node_id, "S_6")
    closed = hub.state_of(made.address)
    github.set_status(made.node_id, "S_3")

    assert [one.body["variables"] for one in sent(hub, "set-status") if isinstance(one.body, dict)] == [{"issue": made.node_id, "status": "S_6"}, {"issue": made.node_id, "status": "S_3"}]
    assert [one.body for one in sent(hub, "update")] == []
    assert (closed["state"], closed["state_reason"], closed["status"]) == ("closed", "completed", "Done")
    assert (hub.state_of(made.address)["state"], hub.state_of(made.address)["status"]) == ("open", "Todo")
    assert github.issue(made.address, None).issue == Remote(made.address, made.values | {"state": "S_3"}, made.node_id, gh.LOGIN, hub.state_of(made.address)["updated_at"], frozenset())


def test_an_update_carries_what_it_was_given_and_a_state_only_when_asked(hub, github):
    hub.repo(OTHER, statuses=False, milestones=("1.8.0",))
    twin = hub.issue(OTHER, "Keep the split", "It was lost.")

    renamed = github.update(twin, {"title": "Keep the split's height"})
    planned = github.update(twin, {"milestone": 1})
    closed = github.update(twin, {"state": "closed", "state_reason": "not_planned"})
    cleared = github.update(twin, {"body": "", "milestone": None})

    assert [one.body for one in hub.requests()] == [{"title": "Keep the split's height"}, {"milestone": 1}, {"state": "closed", "state_reason": "not_planned"}, {"body": "", "milestone": None}]
    assert (renamed.values["title"], renamed.values["state"], planned.values["milestone"]) == ("Keep the split's height", "open", "1.8.0")
    assert closed.values["state"] == "closed:not_planned"
    assert (cleared.values["text"], cleared.values["milestone"], cleared.values["state"]) == ("", None, "closed:not_planned")
    with pytest.raises(ValueError, match="status"):
        github.update(twin, {"status": "S_6"})


def test_the_issue_status_duplicate_is_never_sent(hub, github):
    """Duplicate needs the issue that this one duplicates, which the GitHub sync does not know: the side of GitHub
    refuses to set an issue status of that category and sends nothing. One that has not read the issue statuses
    of the repository cannot tell the category of an issue status, and refuses it as well."""
    made = github.create(REPO, "Keep the split", "", [], [], None)
    duplicate = next(one.id for one in github.statuses(REPO) or () if one.category == "duplicate")
    before = len(hub.requests())

    with pytest.raises(syncgithub.Refusal, match="never written") as refused:
        github.set_status(made.node_id, duplicate)
    with pytest.raises(syncgithub.Refusal, match="not written") as unread:
        syncgithub.GitHub().set_status(made.node_id, duplicate)

    assert (refused.value.status, unread.value.status) == (422, 422)
    assert len(hub.requests()) == before
    assert hub.state_of(made.address)["status"] == "Backlog"


# Rule 813.


def test_the_issue_statuses_of_a_repository_are_read_with_one_request_that_asks_for_no_number(hub, github):
    """GitHub's GraphQL type of an issue status has no field databaseId, and a query that names it is refused as a
    whole. So the one request for the list of a repository asks for the node id, the name and the category of
    each issue status and for no number, and an issue status that was read has none."""
    found = github.statuses(REPO)

    (request,) = sent(hub, "statuses")
    assert isinstance(request.body, dict)
    assert (request.method, request.path, request.status, "databaseId" in str(request.body["query"])) == ("POST", "graphql", 200, False)
    assert request.body["variables"] == {"owner": "pond", "name": "ducks"}
    assert [(one.id, one.number, one.name, one.category) for one in found or ()] == [
        ("S_1", None, "Draft", "backlog"),
        ("S_2", None, "Backlog", "backlog"),
        ("S_3", None, "Todo", "planned"),
        ("S_4", None, "In progress", "started"),
        ("S_5", None, "In review", "started"),
        ("S_6", None, "Done", "completed"),
        ("S_7", None, "Not planned", "not_planned"),
        ("S_8", None, "Duplicate", "duplicate"),
    ]
    assert github.listed() == {REPO: found}


def test_github_refuses_a_request_that_asks_for_the_number_of_an_issue_status(hub):
    """The side of GitHub asks for no such field, so the request goes through gh.api itself: GitHub answers a
    query of the issue statuses that names databaseId with an error and no data, and the side of GitHub would
    read that as a refusal."""
    query = syncgithub.STATUSES.replace(" name ", " databaseId name ")
    assert "databaseId" in query and "databaseId" not in syncgithub.STATUSES

    answer = coduck_gh.api("POST", "graphql", {"query": query, "variables": {"owner": "pond", "name": "ducks"}})
    with pytest.raises(syncgithub.Refusal) as refused:
        syncgithub.GitHub().asked(query, {"owner": "pond", "name": "ducks"})

    assert answer.status == 200
    assert answer.body == {
        "errors": [
            {
                "path": ["query SyncStatuses", "repository", "planningStatuses", "nodes", "databaseId"],
                "extensions": {"code": "undefinedField", "typeName": "PlanningStatus", "fieldName": "databaseId"},
                "message": "Field 'databaseId' doesn't exist on type 'PlanningStatus'",
            }
        ]
    }
    assert (refused.value.status, refused.value.answer) == (422, "Field 'databaseId' doesn't exist on type 'PlanningStatus'")
    assert [(one.op, one.status) for one in hub.requests()] == [("statuses", 200), ("statuses", 200)]


def test_the_issue_status_of_an_issue_is_matched_to_the_list_by_its_name(hub, github):
    """The answer for an issue names its issue status by a number of GitHub's REST API and by its name, and the
    list of the repository by its node id and its name: the name is what the two share, so the state of an issue
    is the node id of the issue status of that name. The list is read once however many issues name an issue
    status, and no number is asked for."""
    todo, review, done = (hub.issue(REPO, name, status=name) for name in ("Todo", "In review", "Done"))
    rest = coduck_gh.api("GET", f"repos/{REPO}/issues/2").body
    assert isinstance(rest, dict) and rest["status"] == {"id": 5, "name": "In review", "category": "started"}

    read = [github.issue(address, None).issue for address in (todo, review, done)]

    assert [one.values["state"] for one in read if one is not None] == ["S_3", "S_5", "S_6"]
    assert [one.values["state"] for one in github.changed(REPO, None, None).issues] == ["S_3", "S_5", "S_6"]
    asked = [str(one.body["query"]) for one in sent(hub, "statuses") if isinstance(one.body, dict)]
    assert (len(asked), "databaseId" in asked[0]) == (1, False)


def test_an_issue_status_that_was_renamed_is_found_by_reading_the_list_again(hub, github):
    """Rule 813 with rule 679: an issue status keeps its node id through a rename, and the answer for an issue
    names it by its new name, which the list that was kept lacks. The list is then read once more, and the issue
    status is the one of its node id, so that a rename breaks no row of an attribute value mapping. A number that
    a list a caller kept holds for an issue status decides nothing."""
    twin = hub.issue(REPO, "Keep the split", status="Todo")
    github.known(REPO, tuple(syncgithub.Status(f"S_{at}", 9 - at, name, category) for at, (name, category) in enumerate(ghapi.STATUSES, 1)))
    before = github.issue(twin, None).issue
    assert sent(hub, "statuses") == []

    hub.rename_status(REPO, "Todo", "Next")
    after = github.issue(twin, None).issue

    assert before is not None and after is not None
    assert (before.values["state"], after.values["state"]) == ("S_3", "S_3")
    assert len(sent(hub, "statuses")) == 1
    assert [(one.id, one.number, one.name) for one in github.listed()[REPO] or () if one.id == "S_3"] == [("S_3", None, "Next")]


# Rule 697.


def test_every_request_the_side_of_github_sends_is_one_the_stand_in_knows(hub, github):
    """Each method of the side of GitHub, called once: the stand-in takes every request for one of the list, and
    between them they are the whole list."""
    hub.repo(OTHER, milestones=("1.8.0",))
    project = hub.project(PROJECT, "Ducks")
    hub.project("users/drake/projects/2", "Mine")
    twin = hub.issue(OTHER, "Keep the split", labels=["old"])
    hub.comment(twin, "Seen on the board as well.", by="mallard")

    github.login()
    github.scopes()
    github.repository(OTHER)
    github.statuses(OTHER)
    github.changed(OTHER, None, None)
    read = github.issue(twin, None)
    github.created_by(OTHER, gh.LOGIN, hub.state_of(twin)["created_at"])
    made = github.create(OTHER, "Keep the height", "", [], [], 1)
    github.update(made.address, {"title": "Keep the height, too"})
    github.set_status(made.node_id, "S_3")
    github.add_labels(twin, ["bug"])
    github.remove_label(twin, "old")
    github.add_assignees(twin, [gh.LOGIN])
    github.remove_assignees(twin, [gh.LOGIN])
    github.assignable(OTHER, "mallard")
    github.assignees(OTHER)
    github.milestones(OTHER)
    github.count(OTHER)
    github.labels(OTHER)
    github.update_times([hub.state_of(twin)["node_id"]])
    github.comments(twin)
    github.post(twin, "Fixed in the next release.")
    github.project("users/drake/projects/2")
    assert read.issue is not None
    item = github.add_item(project, read.issue.node_id)
    github.items(project)
    github.items(project, 'label:"old"')
    github.items_of(read.issue.node_id)
    github.memberships([read.issue.node_id])
    github.archive_item(project, item)
    github.unarchive_item(project, item)

    assert [one.op for one in hub.requests() if one.op == "unknown"] == []
    assert {one.op for one in hub.requests()} == OPS
    assert hub.unsent() == []


# Rule 698.


def test_the_comments_of_an_issue_are_read_and_a_new_one_moves_its_update_time(hub, github):
    """The comments come by a request of their own, in the order they were made. A new comment moves the update
    time of its issue, so a look finds the issue changed, which is when the sync run reads its comments."""
    twin, quiet = hub.issue(REPO, "Keep the split"), hub.issue(REPO, "Keep the height")
    first = hub.comment(twin, "Seen on the board as well.", by="mallard")
    seen = github.changed(REPO, None, None)
    second = hub.comment(twin, "And in the list.", by="teal")

    comments = github.comments(twin)
    posted = github.post(twin, "Fixed in the next release.\n")
    look = github.changed(REPO, seen.newest, seen.etag)

    held = hub.state_of(twin)["comments"]
    assert comments == (
        syncgithub.Comment(first, f"https://github.com/{REPO}/issues/1#issuecomment-{first}", "mallard", held[0]["created_at"], held[0]["updated_at"], "Seen on the board as well."),
        syncgithub.Comment(second, f"https://github.com/{REPO}/issues/1#issuecomment-{second}", "teal", held[1]["created_at"], held[1]["updated_at"], "And in the list."),
    )
    assert posted == syncgithub.Comment(held[2]["id"], f"https://github.com/{REPO}/issues/1#issuecomment-{held[2]['id']}", gh.LOGIN, held[2]["created_at"], held[2]["updated_at"], "Fixed in the next release.\n")
    assert github.comments(quiet) == ()
    assert [one.address for one in look.issues] == [twin]
    assert [(one.method, one.path, one.query) for one in sent(hub, "comments")][:1] == [("GET", f"repos/{REPO}/issues/1/comments", {"per_page": "100"})]
    assert [(one.method, one.path, one.body) for one in sent(hub, "post")] == [("POST", f"repos/{REPO}/issues/1/comments", {"body": "Fixed in the next release.\n"})]


# What the rules say of a sync run.


class Synced:
    """A state repository with the product 1-coduck and the issues given, a sync config of that product and the
    repository of the stand-in, and coduck gh sync run in the child Python of ghfixtures.syncing."""

    def __init__(self, tmp_path: Path, isolated, stand_in: gh.Gh) -> None:
        self.folder = tmp_path / "anywhere"
        self.folder.mkdir()
        self.isolated = isolated
        self.stand_in = stand_in

    def seed(self, **issues: str) -> None:
        """Makes the state repository: the product, and each issue under the name of its keyword, with its
        underscores read as hyphens."""
        sf.seed(self.isolated, {"products/1-coduck.md": sf.product("CoDuck")} | {f"issues/{name.replace('_', '-')}.md": text for name, text in issues.items()})

    def sync(self, *args: object, child: str | None = None) -> Result:
        line = gh.syncing("gh", "sync", *args) if child is None else [sys.executable, "-c", child, "gh", "sync", *map(str, args)]
        done = subprocess.run(line, cwd=self.folder, env=os.environ | self.stand_in.env(), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)
        return Result(done.returncode, done.stdout, done.stderr)

    def register(self) -> None:
        (self.folder / "ducks.toml").write_text(CONFIG)
        done = self.sync("new", NAME, self.folder / "ducks.toml")
        assert done.status == 0, done.err

    def run(self) -> dict:
        """One sync run that writes without asking; answers its report."""
        done = self.sync("run", "-j", "-y", NAME)
        assert done.status in (0, 3), done.err
        return json.loads(done.out)

    def open_items(self) -> list[dict]:
        done = self.sync("status", "-j", NAME)
        assert done.status in (0, 3), done.err
        return json.loads(done.out)["open_items"]

    def issue(self, name: str = LOCAL) -> str:
        return sf.file_at(sf.state_path(self.isolated), f"issues/{name}.md")

    def edit(self, text: str, name: str = LOCAL) -> None:
        """Changes the file of a local issue as a person does, by a commit on main of the state repository."""
        sf.hand_commit(sf.state_path(self.isolated), {f"issues/{name}.md": text}, when=None)


@pytest.fixture
def synced(tmp_path, isolated, stand_in) -> Synced:
    return Synced(tmp_path, isolated, stand_in)


def test_a_sync_run_follows_a_twin_that_moved_into_the_twin_field_and_reports_the_move(hub, synced):
    """Rule 688: the local title changed, so the run reads the twin by its number before it writes to it, and finds
    it in another repository."""
    hub.repo(OTHER)
    twin = hub.issue(REPO, "Keep the split", status="Todo")
    synced.seed(**{LOCAL: sf.issue("Keep the split", state="todo", twin=twin)})
    synced.register()
    synced.run()
    moved = hub.transfer(twin, OTHER)
    synced.edit(sf.issue("Keep the split's height", state="todo", twin=twin))

    report = synced.run()

    assert report["moved"] == [{"local": LOCAL, "from": twin, "to": moved}]
    assert f"twin: {moved}\n" in synced.issue()
    assert sent(hub, "create") == [] and hub.unsent() == []


def test_a_sync_run_gives_a_local_issue_whose_twin_was_deleted_no_new_twin(hub, synced):
    """Rule 688."""
    twin = hub.issue(REPO, "Keep the split", status="Todo")
    synced.seed(**{LOCAL: sf.issue("Keep the split", state="todo", twin=twin)})
    synced.register()
    synced.run()
    hub.delete(twin)
    before = sf.issue("Keep the split's height", state="todo", twin=twin)
    synced.edit(before)

    synced.run()

    assert [(one["kind"], one["local"], one["github"]) for one in synced.open_items()] == [("gone", LOCAL, twin)]
    assert synced.issue() == before
    assert sent(hub, "create") == []
    assert synced.sync("status", NAME).status == 3


def test_a_sync_run_does_not_take_a_twin_as_gone_because_a_list_lacks_it(hub, synced):
    """Rule 689."""
    synced.seed(**{LOCAL: sf.issue("Keep the split", state="todo")})
    synced.register()
    hub.lag(4)

    synced.run()
    synced.run()

    (created,) = sent(hub, "create")
    twin = f"{REPO}#1"
    assert isinstance(created.body, dict) and created.body["title"] == "Keep the split"
    assert f"twin: {twin}\n" in synced.issue()
    assert synced.open_items() == []
    assert hub.state_of(twin)["title"] == "Keep the split"
    assert [one for one in sent(hub, "issue") if one.address == twin] != []


@pytest.mark.parametrize("status", [404, 403])
def test_a_sync_run_reports_a_twin_the_login_may_not_read_and_leaves_the_pair_alone(hub, synced, status: int):
    """Rule 690."""
    hub.repo(OTHER)
    twin = hub.issue(OTHER, "Keep the split", status="Todo")
    before = sf.issue("Keep the split's height", state="todo", twin=twin)
    synced.seed(**{LOCAL: before})
    synced.register()
    if status == 404:
        hub.hide(OTHER)
    else:
        hub.refuse({"op": "issue", "address": twin}, 403, "Resource protected by organization SAML enforcement.", times=20)

    synced.run()

    assert [(one["kind"], one["local"], one["github"]) for one in synced.open_items()] == [("failure", LOCAL, twin)]
    assert synced.issue() == before
    assert [one for one in hub.requests() if one.method != "GET" and one.path != "graphql"] == []
    assert synced.sync("status", NAME).status == 3


def test_the_next_look_of_a_sync_run_reads_from_one_minute_before_the_newest_change(hub, synced):
    """Rule 693."""
    twin = hub.issue(REPO, "Keep the split", status="Todo")
    synced.seed()
    synced.register()
    synced.run()
    newest = hub.state_of(twin)["updated_at"]
    looks = len(sent(hub, "issues"))

    synced.run()

    look = sent(hub, "issues")[looks]
    assert ghapi.seconds(look.query["since"]) == ghapi.seconds(newest) - 60
    assert "page" not in look.query and "after" not in look.query


def test_a_sync_run_sends_page_1_again_with_the_same_time_and_tag_while_nothing_changes_on_github(hub, synced):
    """Rule 692: once the look of a sync run was answered as not modified, the next one asks the same: one
    request, for page 1, since the same time and with the same tag. Three sync runs come first, after which
    nothing is left to write and the time has stopped moving."""
    twin = hub.issue(REPO, "Keep the split", status="Todo")
    synced.seed(**{LOCAL: sf.issue("Keep the split", state="todo", twin=twin)})
    synced.register()
    for _ in range(3):
        synced.run()
    looks = len(sent(hub, "issues"))

    synced.run()
    synced.run()

    fourth, fifth = sent(hub, "issues")[looks:]
    assert (fourth.status, fifth.status) == (304, 304)
    assert fourth.query == fifth.query and "page" not in fourth.query and "after" not in fourth.query and "since" in fourth.query
    assert fourth.headers == fifth.headers and list(fourth.headers) == ["if-none-match"]


def test_a_sync_run_waits_after_each_write_before_its_next_request(hub, synced):
    """Rule 694."""
    synced.seed(**{LOCAL: sf.issue("Keep the split", state="todo"), "2-keep-the-height": sf.issue("Keep the height", state="todo")})
    synced.register()

    done = synced.sync("run", "-y", NAME, child=PAUSED)

    assert done.status in (0, 3), done.err
    requests = hub.requests()
    written = [at for at, one in enumerate(requests[:-1]) if one.method != "GET" and one.op not in ("statuses", "project", "items", "items-of", "update-times")]
    assert len([one for one in requests if one.op == "create"]) == 2
    assert [(requests[at].op, round(requests[at + 1].at - requests[at].at, 3)) for at in written if requests[at + 1].at - requests[at].at < PAUSE] == []


def test_a_sync_run_creates_the_twin_of_a_closed_issue_open_and_closes_it_by_its_issue_status(hub, synced):
    """Rule 696."""
    synced.seed(**{LOCAL: sf.issue("Keep the split", state="complete")})
    synced.register()

    synced.run()

    (created,) = sent(hub, "create")
    assert isinstance(created.body, dict) and not {"state", "state_reason", "status"} & set(created.body)
    twin = f"{REPO}#1"
    assert [one.body["variables"]["status"] for one in sent(hub, "set-status") if isinstance(one.body, dict)] == ["S_6"]
    assert [one.body for one in sent(hub, "update") if isinstance(one.body, dict) and {"state", "state_reason"} & set(one.body)] == []
    assert (hub.state_of(twin)["state"], hub.state_of(twin)["state_reason"], hub.state_of(twin)["status"]) == ("closed", "completed", "Done")
    assert requests_order(hub, "create", "set-status")


def requests_order(hub: gh.GitHub, first: str, second: str) -> bool:
    ops = [one.op for one in hub.requests()]
    return ops.index(first) < ops.index(second)


def test_a_sync_run_reads_the_comments_of_a_twin_only_where_a_look_found_it_changed(hub, synced):
    """Rule 698."""
    twin = hub.issue(REPO, "Keep the split", status="Todo")
    quiet = hub.issue(REPO, "Keep the height", status="Todo")
    synced.seed(**{LOCAL: sf.issue("Keep the split", state="todo", twin=twin), "2-keep-the-height": sf.issue("Keep the height", state="todo", twin=quiet)})
    synced.register()
    synced.run()
    synced.run()
    before = len(sent(hub, "comments"))
    hub.comment(twin, "Seen on the board as well.", by="mallard")

    synced.run()
    read = sent(hub, "comments")[before:]
    synced.run()

    assert {one.address for one in read} == {twin}
    assert sent(hub, "comments")[before + len(read) :] == []
