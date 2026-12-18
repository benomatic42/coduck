"""The stand-in for GitHub behind gh api, the only GitHub a test of the GitHub sync reaches, rule 697: GitHub as
plain functions over one dict, the hub, kept in github.json in the folder of the stand-in for gh and read and written
under a lock on github.lock. The stand-in for gh runs this file by its path for gh api, with that folder and gh's
arguments after it; it imports the standard library alone. Each start reads one request as gh api takes it (-i, -X
METHOD, -H "NAME: VALUE" any number of times, the input option with - and the JSON of the body on standard input,
and the path with its query), answers it, saves the hub, notes the request with what it was taken for, the status
answered and the time of the machine as a line of requests.jsonl, and prints what gh api -i prints: the status
line, the headers, an empty line and the body. It ends with 0 for a status below 300 and else with 1 and one line on standard error.

It answers the requests the GitHub sync sends and no other: anything else is answered 400 and noted as unknown. A
start whose arguments are none that the GitHub sync gives gh api, which ends with 64 and prints no answer, and a
request it fails on for an error of its own are noted too, each with why under `failed`, so that the check after
the test finds them: the side of GitHub reads a gh that printed no answer as a failure that goes away. It
refuses what GitHub was seen to refuse: a condition on a write, a create with an assignee who cannot be assigned, a
milestone that does not exist, the issue status Duplicate, and a query of the issue statuses that names their
number, a field that GitHub's GraphQL type of an issue status does not have. It knows a label and a login without
regard to case, as GitHub does, rule 814: a label added to an issue in another case than the repository has it in
is the repository's label, one that the repository has in no case is created with the spelling given, and a login
is answered as its account spells it. Of that, GitHub was seen to attach the repository's label for a name in
another case and to answer a read of a label by its name in another case; that a label is taken off an issue by
its name in another case follows from that read and was not seen. Of a login in another case, rule 841, GitHub was
seen to assign the account in an add of assignees and to answer the question whether the login can be assigned
with 404: that question alone is answered exactly in case, 204 for the login as its account spells it, and the
list of the logins that can be assigned names each as its account spells it.
A list comes in pages of 100, and the header of an answer names the page after it. For the list of a repository's
issues GitHub was seen to name it by a cursor, at an address that names the repository by its number: `after` with
`page=2` beside it in the first answer; in an answer to a request with a cursor and a page number, `after` with the
next number beside it, and then the page before under `before` with the number before; and in an answer to a
request with a cursor alone, both without a number. A cursor gave the same page with any page number beside it,
250 among them, and without one, and page 250 with no cursor of a list of 26,000 was answered 422. A cursor of
GitHub holds the update time and the id of an issue: `after` those of the last issue of the page before, and
`before` those of the first issue of the page itself. So the stand-in pages that list by cursors, each of which
holds the time the list is sorted by and the number of an issue, so that the page after a cursor starts with the
issue after that one as the list is when the request comes; and it answers every page number above 1 that comes
with no cursor with that 422, whatever the length of the list. Its other lists name the next page by its number.
What the header of the last page of GitHub's list holds was seen too: the page before alone.
The list of a repository's issues takes the parameters that GitHub's takes, rule 850: `labels`, names with commas
between them, of which an issue holds every one, without regard to case; `milestone`, the number of the one it has;
`assignee` and `creator`, a login without regard to case; `state`, open, closed or all; and `since`. It answers how
many issues a repository has to a search that asks for one entry, lists the labels of a repository, rule 853, and
answers the query of GraphQL for the update times of the issues of node ids, rule 852: an id that names nothing
gives null in its place and an error of the type NOT_FOUND beside the data of the others, as GitHub was seen to
answer, and one that names a pull request an object with no field. The same query that asks for the items of each
issue as well, rule 862, answers the item of the issue in each GitHub Project that holds one, archived or not.
The list of the items of a GitHub Project takes a query, rule 860, and filters as GitHub was seen to on a GitHub
Project of 7,575 items: `label:` with names in quotes, of which an item holds one where commas stand between them,
and every `label:` holds for an item; `is:open` and `is:closed`; `assignee:` with a login; a label and a login
without regard to case; `assignee:` with several logins and commas between them, to one of which an item is
assigned, and every `assignee:` holds for an item; `milestone:` with titles in quotes and commas between them, in one
of which an item is, a title that is not there selecting nothing; and any other qualifier, as any word that is none,
selects nothing and is no error.
A read with the tag of what it would answer is answered 304 with no body and
is not counted against the requests left. The clock moves a second with every request and every change, and never
runs behind the machine's.

The side of the test, ghfixtures.GitHub, makes and changes what the hub holds through the same functions."""

from __future__ import annotations

import base64
import datetime
import fcntl
import hashlib
import json
import os
import re
import signal
import sys
import time
import urllib.parse
from collections.abc import Generator, Mapping, Sequence
from contextlib import contextmanager

LOGIN = "drake"
SCOPES = "repo, project"
REMAINING = 5000
PAGE = 100
API = "https://api.github.com"
WEB = "https://github.com"
DOCS = "https://docs.github.com/rest"
INPUT = "-" * 2 + "input"
# What a start ends with that is no request as gh api takes one from the GitHub sync.
MISUSED = 64
# The issue statuses of a repository that has them, each with the key of its category; its node id is S_ and its
# place in this list, and its id in REST that place.
STATUSES = (("Draft", "backlog"), ("Backlog", "backlog"), ("Todo", "planned"), ("In progress", "started"), ("In review", "started"), ("Done", "completed"), ("Not planned", "not_planned"), ("Duplicate", "duplicate"))
# The reason an issue is closed with by the category of its issue status.
CLOSES = {"completed": "completed", "not_planned": "not_planned", "duplicate": "duplicate"}
CONDITIONS = ("if-match", "if-unmodified-since", "if-none-match")
CONDITIONAL = {"message": "Bad Request", "errors": ["Conditional request headers are not allowed in unsafe requests unless supported by the endpoint"], "status": "400"}
UNKNOWN = {"message": "The stand-in for GitHub does not know this request", "status": "400"}
# What GitHub answers a page number deep into the list of a repository's issues.
NUMBERED = {"message": "Pagination with the page parameter is not supported for large datasets, please use cursor based pagination (after/before)", "documentation_url": DOCS, "status": "422"}
# The field of the number of an issue status, which GitHub's GraphQL type of one does not have, and the error that
# answers a query that names it.
NUMBER = "databaseId"
NO_NUMBER = {"path": ["query SyncStatuses", "repository", "planningStatuses", "nodes", NUMBER], "extensions": {"code": "undefinedField", "typeName": "PlanningStatus", "fieldName": NUMBER}, "message": f"Field '{NUMBER}' doesn't exist on type 'PlanningStatus'"}
REASONS = {200: "OK", 201: "Created", 204: "No Content", 301: "Moved Permanently", 304: "Not Modified", 400: "Bad Request", 403: "Forbidden", 404: "Not Found", 410: "Gone", 422: "Unprocessable Entity", 429: "Too Many Requests", 500: "Internal Server Error", 502: "Bad Gateway", 503: "Service Unavailable"}
# The query of each list the GitHub sync asks for, but its page, its cursor, its time and its creator, and for the
# list of what changed but what it selects by: the parameters of SELECTING and the state, one of STATES.
CHANGED = {"per_page": str(PAGE), "sort": "updated", "direction": "asc"}
SELECTING = ("labels", "milestone", "assignee", "creator")
STATES = ("open", "closed", "all")
CREATED = {"state": "all", "per_page": str(PAGE), "sort": "created", "direction": "desc"}
MILESTONES = {"state": "all", "per_page": str(PAGE)}
ASSIGNEES = {"per_page": str(PAGE)}
LABELS = {"per_page": str(PAGE)}
# The search that counts the issues of a repository: its words, and the one entry it asks for.
COUNTED = re.compile(r"repo:([^\s/]+/[^\s/]+) is:issue")
COUNT = {"per_page": "1"}
UNSEARCHABLE = "The listed users and repositories cannot be searched either because the resources do not exist or you do not have permission to view them."
COMMENTS = {"per_page": str(PAGE)}
# The fields of the body of each write, and those of them it must hold.
CREATE = ({"title", "body", "labels", "assignees", "milestone"}, {"title"})
UPDATE = {"title", "body", "state", "state_reason", "milestone"}
# The operations of GraphQL by their names: what each is noted as, and the words its text must hold.
OPERATIONS = {
    "SyncStatuses": ("statuses", ("query", "planningStatuses")),
    "SyncSetStatus": ("set-status", ("mutation", "updateIssue", "statusId")),
    "SyncOrgProject": ("project", ("query", "organization", "projectV2")),
    "SyncUserProject": ("project", ("query", "user", "projectV2")),
    "SyncItems": ("items", ("query", "items")),
    "SyncIssueItems": ("items-of", ("query", "projectItems", "includeArchived")),
    "SyncAddItem": ("add-item", ("mutation", "addProjectV2ItemById")),
    "SyncArchiveItem": ("archive-item", ("mutation", "archiveProjectV2Item")),
    "SyncUnarchiveItem": ("unarchive-item", ("mutation", "unarchiveProjectV2Item")),
    "SyncUpdateTimes": ("update-times", ("query", "nodes", "updatedAt")),
    "SyncMemberships": ("memberships", ("query", "nodes", "updatedAt", "projectItems", "includeArchived")),
}
OPERATIONS_NOTED = frozenset(noted_as for noted_as, _ in OPERATIONS.values())
OPERATION = re.compile(r"\s*(query|mutation)\s+(\w+)")
# What no request of the GitHub sync may ask of GraphQL, rules 686 and 687.
FORBIDDEN = ("deleteProjectV2Item", "transferIssue", "deleteIssue", "deleteIssueComment")
ITEM_KINDS = ("ISSUE", "PULL_REQUEST", "DRAFT_ISSUE", "REDACTED")
# Rule 860: a query of the items of a GitHub Project as words with blanks between them, in which quotes keep a
# blank, and the names of a `label:`, each in quotes, with commas between them.
WORD = re.compile(r'(?:[^\s"]|"[^"]*")+')
QUERY = re.compile(rf"\s*(?:{WORD.pattern}(?:\s+{WORD.pattern})*\s*)?")
NAMES = re.compile(r'"[^"]*"(?:,"[^"]*")*')
# The operations that read a GitHub Project, for which the scope that reads one is enough.
PROJECT_READS = ("project", "items", "items-of", "memberships")


# The hub: where it is kept, and what a new one holds.


@contextmanager
def held(folder: str) -> Generator[None]:
    """Holds the lock of the hub of the folder, which every read and write of it takes."""
    with open(os.path.join(folder, "github.lock"), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def fresh() -> dict:
    return {"login": LOGIN, "scopes": SCOPES, "clock": int(time.time()), "remaining": REMAINING, "repos": {}, "issues": {}, "projects": {}, "unlisted": {}, "refusals": [], "cuts": [], "lag": 0, "made": 0}


def load(folder: str) -> dict:
    try:
        with open(os.path.join(folder, "github.json")) as kept:
            return json.load(kept)
    except FileNotFoundError:
        return fresh()


def save(folder: str, hub: dict) -> None:
    path = os.path.join(folder, "github.json")
    with open(f"{path}.new", "w") as kept:
        json.dump(hub, kept)
    os.replace(f"{path}.new", path)


def note(folder: str, request: Mapping[str, object]) -> None:
    """Appends one request to those that came, with the time of the machine."""
    with open(os.path.join(folder, "requests.jsonl"), "a") as log:
        log.write(json.dumps(dict(request) | {"at": time.time()}) + "\n")


def noted(folder: str) -> list[dict]:
    """Every request the stand-in answered, in the order they came."""
    try:
        with open(os.path.join(folder, "requests.jsonl")) as kept:
            return [json.loads(line) for line in kept]
    except FileNotFoundError:
        return []


def stamp(clock: int) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(clock))


def seconds(text: str) -> float:
    """A time as GitHub or the GitHub sync writes it, in seconds since the epoch."""
    read = datetime.datetime.fromisoformat(text)
    return (read if read.tzinfo else read.replace(tzinfo=datetime.UTC)).timestamp()


def tick(hub: dict) -> str:
    """Moves the clock a second on, or to the machine's where that is later, and answers the time."""
    hub["clock"] = max(hub["clock"] + 1, int(time.time()))
    return stamp(hub["clock"])


def numbered(hub: dict) -> int:
    hub["made"] += 1
    return hub["made"]


# What the hub holds, made and changed as the test's side and the requests do.


def make_repo(hub: dict, name: str, statuses: bool | Sequence[str] = True, private: bool = True, permission: str = "admin", labels_created: bool = True, assignable: Sequence[str] = (LOGIN,), milestones: Sequence[str] = ()) -> None:
    """A repository: with the eight issue statuses, with none, or with those of the eight that are named."""
    names = [name for name, _ in STATUSES] if statuses is True else [] if statuses is False else list(statuses)
    hub["repos"][name] = {
        "node": f"R_{numbered(hub)}",
        "private": private,
        "permission": permission,
        "hidden": False,
        "statuses": [{"id": f"S_{at}", "number": at, "name": one, "category": category} for at, (one, category) in enumerate(STATUSES, 1) if one in names],
        "labels": [],
        "labels_created": labels_created,
        "milestones": [{"number": at, "title": title} for at, title in enumerate(milestones, 1)],
        "assignable": list(assignable),
        "next": 1,
    }


def spelled(known: Sequence[str], name: str) -> str | None:
    """Rule 814: the name among those known that differs from the one given in case at most, None where there is
    none: GitHub knows a label and a login without regard to case."""
    return next((one for one in known if one.casefold() == name.casefold()), None)


def labels_of(repo: dict, names: Sequence[str], create: bool) -> list[str]:
    """Rule 814: the labels of the repository that the names stand for, each once: the label that the repository
    has for a name in any case, in the repository's spelling, and for a name it has in no case a label made with
    the spelling given, or none where create says no."""
    found: list[str] = []
    for name in names:
        label = spelled(repo["labels"], name)
        if label is None and create:
            repo["labels"].append(name)
            label = name
        if label is not None and label not in found:
            found.append(label)
    return found


def logins_of(repo: dict, logins: Sequence[str]) -> list[str]:
    """Rule 814: the logins as their accounts spell them, each once, where the repository knows the account as one
    that can be assigned, and as given otherwise."""
    return list(dict.fromkeys(spelled(repo["assignable"], login) or login for login in logins))


def status_named(repo: dict, name: str) -> dict:
    return next(one for one in repo["statuses"] if one["name"] == name)


def status_for(repo: dict, name: str, category: str) -> dict | None:
    """The issue status of the name, else the first of the category, None where the repository has neither."""
    return next((one for one in repo["statuses"] if one["name"] == name), None) or next((one for one in repo["statuses"] if one["category"] == category), None)


def put_status(issue: dict, status: dict | None) -> None:
    """Gives the issue the issue status, which closes it with the reason of its category or opens it."""
    was = issue["state"]
    issue["status"] = None if status is None else status["id"]
    if status is None:
        return
    reason = CLOSES.get(status["category"])
    issue["state"], issue["state_reason"] = ("closed", reason) if reason else ("open", "reopened" if was == "closed" else None)


def put_state(repo: dict, issue: dict, state: str, reason: str | None) -> None:
    """Opens or closes the issue by its state alone: where the repository has issue statuses, an issue opened again
    is in Backlog, and a closed one in Done, Not planned or Duplicate by its reason."""
    if state == "open":
        if issue["state"] == "closed":
            issue["state"], issue["state_reason"] = "open", "reopened"
            if repo["statuses"]:
                issue["status"] = (status_for(repo, "Backlog", "backlog") or {"id": None})["id"]
        return
    reason = reason or "completed"
    issue["state"], issue["state_reason"] = "closed", reason
    if repo["statuses"]:
        issue["status"] = (next((one for one in repo["statuses"] if one["category"] == reason), None) or {"id": None})["id"]


def make_issue(hub: dict, repo: str, title: str, body: str = "", status: str | None = None, state: str = "open", labels: Sequence[str] = (), assignees: Sequence[str] = (), milestone: str | None = None, author: str = LOGIN, pull_request: bool = False) -> str:
    """A new issue, as someone made it on GitHub. In a repository with issue statuses it is in Backlog, in the one
    named, or in none for an empty name; state is open, closed, or closed with its reason after a colon. Its labels
    are those of the repository, made where it has none of a name in any case. While a lag is set, the next lists
    of its repository lack it."""
    held = hub["repos"][repo]
    number, held["next"] = held["next"], held["next"] + 1
    now, address = tick(hub), f"{repo}#{number}"
    if milestone is not None and all(one["title"] != milestone for one in held["milestones"]):
        held["milestones"].append({"number": len(held["milestones"]) + 1, "title": milestone})
    made = numbered(hub)
    issue = {
        "repo": repo,
        "number": number,
        "id": made,
        "node_id": f"I_{made}",
        "title": title,
        "body": body,
        "state": "open",
        "state_reason": None,
        "status": None,
        "labels": labels_of(held, labels, True),
        "assignees": logins_of(held, assignees),
        "milestone": milestone,
        "user": author,
        "created_at": now,
        "updated_at": now,
        "pull_request": pull_request,
        "comments": [],
        "moved_to": None,
        "moved_raw": False,
        "deleted": False,
    }
    if held["statuses"] and not pull_request and status != "":
        put_status(issue, status_for(held, "Backlog", "backlog") if status is None else status_named(held, status))
    word, _, reason = state.partition(":")
    if word == "closed" and issue["state"] == "open":
        put_state(held, issue, "closed", reason or None)
    hub["issues"][address] = issue
    if hub["lag"]:
        hub["unlisted"][address] = hub["lag"]
    return address


def edit_issue(hub: dict, address: str, changes: Mapping[str, object]) -> None:
    """Changes an issue as a colleague does on GitHub, which moves its update time: its issue status by its name,
    or to none, its state as make_issue takes it, and any other field as it is kept, an update time among them,
    which then stays as given."""
    issue = hub["issues"][address]
    held = hub["repos"][issue["repo"]]
    for key, value in changes.items():
        if key == "status":
            put_status(issue, None if value is None else status_named(held, str(value)))
        elif key == "state":
            word, _, reason = str(value).partition(":")
            put_state(held, issue, word, reason or None)
        else:
            issue[key] = list(value) if isinstance(value, list | tuple | set | frozenset) else value
    issue["labels"], issue["assignees"] = labels_of(held, issue["labels"], True), logins_of(held, issue["assignees"])
    now = tick(hub)
    if "updated_at" not in changes:
        issue["updated_at"] = now


def add_comment(hub: dict, address: str, body: str, by: str) -> dict:
    issue = hub["issues"][address]
    now = tick(hub)
    comment = {"id": numbered(hub), "user": by, "body": body, "created_at": now, "updated_at": now}
    issue["comments"].append(comment)
    issue["updated_at"] = now
    return comment


def comment_of(hub: dict, number: int) -> tuple[dict, dict]:
    """The issue that holds the comment of the id, and the comment."""
    return next((issue, comment) for issue in hub["issues"].values() for comment in issue["comments"] if comment["id"] == number)


def edit_comment(hub: dict, number: int, body: str) -> None:
    issue, comment = comment_of(hub, number)
    comment["body"] = body
    comment["updated_at"] = issue["updated_at"] = tick(hub)


def delete_comment(hub: dict, number: int) -> None:
    issue, comment = comment_of(hub, number)
    issue["comments"].remove(comment)
    issue["updated_at"] = tick(hub)


def transfer(hub: dict, address: str, repo: str, raw: bool) -> str:
    """Moves the issue to the repository, where it gets a new number and keeps its node id, its comments and its
    items; its old address answers with the issue at its new place, or raw with 301."""
    issue = hub["issues"][address]
    held = hub["repos"][repo]
    number, held["next"] = held["next"], held["next"] + 1
    moved = f"{repo}#{number}"
    hub["issues"][moved] = dict(issue, repo=repo, number=number, updated_at=tick(hub), labels=labels_of(held, issue["labels"], True))
    issue.update(moved_to=moved, moved_raw=raw, comments=[])
    for project in hub["projects"].values():
        for item in project["items"]:
            if item["content"] == address:
                item["content"] = moved
    return moved


def delete_issue(hub: dict, address: str) -> None:
    hub["issues"][address]["deleted"] = True
    for project in hub["projects"].values():
        project["items"] = [item for item in project["items"] if item["content"] != address]


def make_project(hub: dict, spec: str, title: str, can_update: bool) -> str:
    hub["projects"][spec] = {"id": f"PVT_{numbered(hub)}", "title": title, "can_update": can_update, "items": []}
    return hub["projects"][spec]["id"]


def make_item(hub: dict, spec: str, content: str | None, archived: bool, redacted: bool = False) -> str:
    """An item of the GitHub Project: of the issue or pull request at the address, or a draft for None; or a
    redacted item, which is what GitHub gives of an item whose content the login may not read."""
    kind = "REDACTED" if redacted else "DRAFT_ISSUE" if content is None else "PULL_REQUEST" if hub["issues"][content]["pull_request"] else "ISSUE"
    item = {"id": f"PVTI_{numbered(hub)}", "content": content, "kind": kind, "archived": archived}
    hub["projects"][spec]["items"].append(item)
    return item["id"]


def add_status(hub: dict, repo: str, name: str, category: str) -> str:
    held = hub["repos"][repo]
    number = max((one["number"] for one in held["statuses"]), default=len(STATUSES)) + 1
    held["statuses"].append({"id": f"S_{number}", "number": number, "name": name, "category": category})
    return f"S_{number}"


# What GitHub answers: the JSON of each thing, and the answer to each request.


def issue_json(hub: dict, address: str) -> dict:
    issue = hub["issues"][address]
    held = hub["repos"][issue["repo"]]
    status = next((one for one in held["statuses"] if one["id"] == issue["status"]), None)
    milestone = next((one for one in held["milestones"] if one["title"] == issue["milestone"]), None)
    page = "pull" if issue["pull_request"] else "issues"
    found = {
        "url": f"{API}/repos/{issue['repo']}/issues/{issue['number']}",
        "repository_url": f"{API}/repos/{issue['repo']}",
        "html_url": f"{WEB}/{issue['repo']}/{page}/{issue['number']}",
        "id": issue["id"],
        "node_id": issue["node_id"],
        "number": issue["number"],
        "title": issue["title"],
        "user": {"login": issue["user"]},
        "labels": [{"name": label} for label in issue["labels"]],
        "state": issue["state"],
        "state_reason": issue["state_reason"],
        "status": None if status is None else {"id": status["number"], "name": status["name"], "category": status["category"]},
        "assignees": [{"login": login} for login in issue["assignees"]],
        "milestone": None if milestone is None else {"number": milestone["number"], "title": milestone["title"]},
        "comments": len(issue["comments"]),
        "created_at": issue["created_at"],
        "updated_at": issue["updated_at"],
        "body": issue["body"],
    }
    return found | ({"pull_request": {"url": f"{API}/repos/{issue['repo']}/pulls/{issue['number']}"}} if issue["pull_request"] else {})


def comment_json(issue: dict, comment: dict) -> dict:
    return {
        "id": comment["id"],
        "html_url": f"{WEB}/{issue['repo']}/issues/{issue['number']}#issuecomment-{comment['id']}",
        "user": {"login": comment["user"]},
        "created_at": comment["created_at"],
        "updated_at": comment["updated_at"],
        "body": comment["body"],
    }


def missing() -> tuple[int, object, dict]:
    return 404, {"message": "Not Found", "documentation_url": DOCS, "status": "404"}, {}


def invalid(field: str, value: object) -> tuple[int, object, dict]:
    return 422, {"message": "Validation Failed", "errors": [{"resource": "Issue", "field": field, "code": "invalid", "value": value}], "documentation_url": DOCS, "status": "422"}, {}


def place(hub: dict, repo: str, number: str, safe: bool) -> tuple[str | None, tuple[int, object, dict] | None]:
    """The address at which a request by a number finds its issue, or what is answered in its place: 404 for a
    repository that is hidden, also the one an issue was transferred to, and for an issue that never was, 410 for a
    deleted one, and for a transferred one its new place where the request is a read that gh follows there, else
    301."""
    address = f"{repo}#{number}"
    while True:
        issue = hub["issues"].get(address)
        if issue is None or hub["repos"][issue["repo"]]["hidden"]:
            return None, missing()
        if issue["deleted"]:
            return None, (410, {"message": "This issue was deleted", "documentation_url": DOCS, "status": "410"}, {})
        if issue["moved_to"] is None:
            return address, None
        moved = hub["issues"][issue["moved_to"]]
        if hub["repos"][moved["repo"]]["hidden"]:
            return None, missing()
        if issue["moved_raw"] or not safe:
            url = f"{API}/repos/{moved['repo']}/issues/{moved['number']}"
            return None, (301, {"message": "Moved Permanently", "url": url, "documentation_url": DOCS}, {"Location": url})
        address = issue["moved_to"]


def paged(entries: list, query: Mapping[str, str], path: str) -> tuple[int, object, dict]:
    """One page of a list that is paged by number, the first for a request that names none, with the header that
    names the next one where there is one."""
    page = int(query.get("page", "1"))
    last = max(1, -(-len(entries) // PAGE))
    link = {"Link": f'<{API}/{path}?{urllib.parse.urlencode(dict(query) | {"page": str(page + 1)})}>; rel="next"'} if page < last else {}
    return 200, entries[(page - 1) * PAGE : page * PAGE], link


def cursor(stamp: str, number: int) -> str:
    """The cursor of an issue in a list of issues: the time the list is sorted by and the number of the issue,
    where a cursor of GitHub holds that time and the id."""
    return base64.urlsafe_b64encode(json.dumps([stamp, number]).encode()).decode()


def selected(repo: dict, issue: dict, query: Mapping[str, str]) -> bool:
    """Rule 850: whether an issue passes the parameters of a list of its repository's issues as GitHub reads them:
    it holds every label named, in any case, has the milestone of the number, is assigned to the login and was
    created by the login, each in any case, and is in the state named, where all is every state."""
    labels = {label.casefold() for label in issue["labels"]}
    milestone = next((one["number"] for one in repo["milestones"] if one["title"] == issue["milestone"]), None)
    return (
        all(name.casefold() in labels for name in query.get("labels", "").split(",") if name)
        and ("milestone" not in query or str(milestone) == query["milestone"])
        and ("assignee" not in query or spelled(issue["assignees"], query["assignee"]) is not None)
        and query.get("creator", issue["user"]).casefold() == issue["user"].casefold()
        and query["state"] in ("all", issue["state"])
    )


def listed(hub: dict, repo: str, query: Mapping[str, str]) -> tuple[int, object, dict]:
    """The issues and pull requests of a repository that pass the parameters of the list (`selected`), which lack
    each new issue for as many lists as the lag says; the first page of a list counts as one. A page number with
    no cursor is refused as GitHub refuses one deep into a long list, and so is a time that is none.

    The list is paged by cursors, with the header as GitHub writes it. A request with no cursor gets the first
    page, and one with a cursor the page that starts after the issue of the cursor, whatever page number stands
    beside it. The header names the next page by the cursor of the last issue given, with the page number 2
    beside it after the first page, the number after the request's where the request named one, and none where
    it named none; after any page but the first it then names the page before, by the cursor of the first issue
    given and the number before the request's."""
    if "page" in query and "after" not in query:
        return 422, NUMBERED, {}
    try:
        since = seconds(query["since"]) if "since" in query else None
    except ValueError:
        return invalid("since", query["since"])
    late = [address for address in hub["unlisted"] if hub["issues"][address]["repo"] == repo]
    found = [
        (address, issue)
        for address, issue in hub["issues"].items()
        if issue["repo"] == repo and not issue["deleted"] and issue["moved_to"] is None and address not in late and (since is None or seconds(issue["updated_at"]) >= since) and selected(hub["repos"][repo], issue, query)
    ]
    if "after" not in query:
        for address in late:
            hub["unlisted"][address] -= 1
            if not hub["unlisted"][address]:
                del hub["unlisted"][address]
    key, back = ("created_at", True) if query["sort"] == "created" else ("updated_at", False)
    found.sort(key=lambda one: (one[1][key], one[1]["number"]), reverse=back)
    if "after" in query:
        last = tuple(json.loads(base64.urlsafe_b64decode(query["after"])))
        found = [one for one in found if ((one[1][key], one[1]["number"]) < last if back else (one[1][key], one[1]["number"]) > last)]
    shown = found[:PAGE]
    asked = {name: value for name, value in query.items() if name not in ("after", "page")}
    page = int(query["page"]) if "page" in query else None
    place = f"{API}/repositories/{hub['repos'][repo]['node'].removeprefix('R_')}/issues"
    links = []
    if len(found) > PAGE:
        number = {"page": "2"} if "after" not in query else {} if page is None else {"page": str(page + 1)}
        links.append(f'<{place}?{urllib.parse.urlencode(asked | {"after": cursor(shown[-1][1][key], shown[-1][1]["number"])} | number)}>; rel="next"')
    if "after" in query and shown:
        number = {} if page is None else {"page": str(page - 1)}
        links.append(f'<{place}?{urllib.parse.urlencode(asked | number | {"before": cursor(shown[0][1][key], shown[0][1]["number"])})}>; rel="prev"')
    return 200, [issue_json(hub, address) for address, _ in shown], {"Link": ", ".join(links)} if links else {}


def created(hub: dict, repo: str, body: dict) -> tuple[int, object, dict]:
    held = hub["repos"][repo]
    unassignable = [login for login in body.get("assignees", []) if spelled(held["assignable"], login) is None]
    if unassignable:
        return invalid("assignees", unassignable[0])
    milestone = body.get("milestone")
    title = next((one["title"] for one in held["milestones"] if one["number"] == milestone), None)
    if milestone is not None and title is None:
        return invalid("milestone", milestone)
    labels = labels_of(held, body.get("labels", []), held["labels_created"])
    address = make_issue(hub, repo, body["title"], body.get("body") or "", labels=labels, assignees=body.get("assignees", []), milestone=title, author=hub["login"])
    return 201, issue_json(hub, address), {"Location": f"{API}/repos/{repo}/issues/{hub['issues'][address]['number']}"}


def updated(hub: dict, address: str, body: dict) -> tuple[int, object, dict]:
    issue = hub["issues"][address]
    held = hub["repos"][issue["repo"]]
    if body.get("milestone") is not None and all(one["number"] != body["milestone"] for one in held["milestones"]):
        return invalid("milestone", body["milestone"])
    if "milestone" in body:
        issue["milestone"] = next((one["title"] for one in held["milestones"] if one["number"] == body["milestone"]), None)
    for key in ("title", "body"):
        if key in body:
            issue[key] = body[key] or ""
    if "state" in body or "state_reason" in body:
        put_state(held, issue, body.get("state", issue["state"]), body.get("state_reason"))
    issue["updated_at"] = tick(hub)
    return 200, issue_json(hub, address), {}


def labelled(hub: dict, address: str, names: list[str]) -> tuple[int, object, dict]:
    issue = hub["issues"][address]
    held = hub["repos"][issue["repo"]]
    issue["labels"] += [label for label in labels_of(held, names, held["labels_created"]) if label not in issue["labels"]]
    issue["updated_at"] = tick(hub)
    return 200, [{"name": label} for label in issue["labels"]], {}


def unlabelled(hub: dict, address: str, name: str) -> tuple[int, object, dict]:
    """Takes a label off an issue by its name in any case, as GitHub reads a label by its name; the removal itself
    was not seen on GitHub in another case."""
    issue = hub["issues"][address]
    label = spelled(issue["labels"], name)
    if label is None:
        return 404, {"message": "Label does not exist", "documentation_url": DOCS, "status": "404"}, {}
    issue["labels"].remove(label)
    issue["updated_at"] = tick(hub)
    return 200, [{"name": label} for label in issue["labels"]], {}


def assigned(hub: dict, address: str, logins: list[str], add: bool) -> tuple[int, object, dict]:
    """Adds the logins that can be assigned and leaves out the others with no error, or takes the logins away."""
    issue = hub["issues"][address]
    held = hub["repos"][issue["repo"]]
    if add:
        issue["assignees"] += [login for login in logins_of(held, logins) if login in held["assignable"] and login not in issue["assignees"]]
    else:
        issue["assignees"] = [login for login in issue["assignees"] if spelled(logins, login) is None]
    issue["updated_at"] = tick(hub)
    return (201 if add else 200), issue_json(hub, address), {}


def counted(hub: dict, name: str) -> tuple[int, object, dict]:
    """Rule 853: what a search answers that asks for the issues of a repository and one entry: how many there are,
    open and closed, without the pull requests, and the first of them. A repository that is hidden or not there is
    refused as GitHub refuses a search of one."""
    repo = hub["repos"].get(name)
    if repo is None or repo["hidden"]:
        return 422, {"message": "Validation Failed", "errors": [{"message": UNSEARCHABLE, "resource": "Search", "field": "q", "code": "invalid"}], "documentation_url": DOCS, "status": "422"}, {}
    found = [address for address, issue in hub["issues"].items() if issue["repo"] == name and not issue["deleted"] and issue["moved_to"] is None and not issue["pull_request"]]
    return 200, {"total_count": len(found), "incomplete_results": False, "items": [issue_json(hub, address) for address in found[:1]]}, {}


def update_times(hub: dict, ids: Sequence[object], items: bool = False) -> tuple[int, object, dict]:
    """Rule 852: the node of each id, in the order asked: of an issue its id, its number, its update time and its
    repository, where it is now; of a pull request an object with no field, since the query asks for the fields of
    an issue alone; and null for an id that names nothing, with an error of the type NOT_FOUND beside the data.
    Rule 862: where the items are asked for too, an issue comes with its item in each GitHub Project that holds
    one, archived or not, each with the node id of its project."""
    nodes: list[dict | None] = []
    errors = []
    for at, node in enumerate(ids):
        address = node_issue(hub, node)
        issue = None if address is None else hub["issues"][address]
        if issue is None:
            nodes.append(None)
            errors.append({"type": "NOT_FOUND", "path": ["nodes", at], "message": f"Could not resolve to a node with the global id of '{node}'"})
        elif issue["pull_request"]:
            nodes.append({})
        else:
            held = {"projectItems": {"nodes": [{"id": item["id"], "isArchived": item["archived"], "project": {"id": project["id"]}} for project in hub["projects"].values() for item in project["items"] if item["content"] == address]}}
            nodes.append({"id": issue["node_id"], "number": issue["number"], "updatedAt": issue["updated_at"], "repository": {"nameWithOwner": issue["repo"]}} | (held if items else {}))
    return 200, {"data": {"nodes": nodes}} | ({"errors": errors} if errors else {}), {}


def queried(hub: dict, item: dict, query: str) -> bool:
    """Rule 860: whether an item of a GitHub Project passes a query of its list, as GitHub was seen to read one:
    each `label:` names labels in quotes with commas between them, of which the item holds one, in any case;
    `is:open` and `is:closed` name its state; `assignee:` names logins with commas between them, of which one is
    assigned to it, in any case; `milestone:` names titles in quotes with commas between them, of which one is its
    milestone; and every word of the query holds. Any other word selects nothing, a qualifier that GitHub does not
    know among them, and so does a query that cannot be read, as one with an open quote. A draft and a redacted item hold
    nothing that a qualifier names."""
    if QUERY.fullmatch(query) is None:
        return False
    words = WORD.findall(query)
    content = hub["issues"].get(item["content"]) if item["kind"] in ("ISSUE", "PULL_REQUEST") else None
    if content is None:
        return not words
    for word in words:
        name, _, value = word.partition(":")
        if name == "label" and NAMES.fullmatch(value):
            passes = any(spelled(content["labels"], label) is not None for label in re.findall(r'"([^"]*)"', value))
        elif name == "is" and value in ("open", "closed"):
            passes = content["state"] == value
        elif name == "assignee" and '"' not in value and all(value.split(",")):
            passes = any(spelled(content["assignees"], login) is not None for login in value.split(","))
        elif name == "milestone" and NAMES.fullmatch(value):
            passes = content["milestone"] in re.findall(r'"([^"]*)"', value)
        else:
            passes = False
        if not passes:
            return False
    return True


def graphql_error(kind: str, message: str, data: object) -> tuple[int, object, dict]:
    return 200, {"data": data, "errors": [{"type": kind, "message": message}]}, {}


def node_issue(hub: dict, node: object) -> str | None:
    """The address of the issue or pull request of a node id, where it is now."""
    return next((address for address, issue in hub["issues"].items() if issue["node_id"] == node and issue["moved_to"] is None and not issue["deleted"] and not hub["repos"][issue["repo"]]["hidden"]), None)


def unresolved(node: object, root: str) -> tuple[int, object, dict]:
    return graphql_error("NOT_FOUND", f"Could not resolve to a node with the global id of '{node}'", {root: None})


def project_of(hub: dict, node: object) -> dict | None:
    return next((project for project in hub["projects"].values() if project["id"] == node), None)


def graphql(hub: dict, op: str, name: str, query: str, given: Mapping[str, object]) -> tuple[int, object, dict]:
    """The answer of GraphQL to one of the operations, in the form of GitHub's schema."""
    scopes = [scope.strip() for scope in (hub["scopes"] or "").split(",")]
    needed = {"project"} | ({"read:project"} if op in PROJECT_READS else set())
    if hub["scopes"] is not None and op in (*PROJECT_READS, "add-item", "archive-item", "unarchive-item") and not needed & set(scopes):
        return graphql_error("INSUFFICIENT_SCOPES", f"Your token has not been granted the required scopes to execute this query. The 'projectV2' field requires one of the following scopes: ['read:project'], but your token has only been granted the: {scopes} scopes.", None)
    if op in ("update-times", "memberships"):
        ids = given.get("ids")
        return update_times(hub, ids, op == "memberships") if isinstance(ids, list) else graphql_error("UNPROCESSABLE", "Variable $ids of type [ID!]! was provided invalid value", None)
    if op == "statuses":
        if NUMBER in query:
            return 200, {"errors": [NO_NUMBER]}, {}
        repo = hub["repos"].get(f"{given.get('owner')}/{given.get('name')}")
        if repo is None or repo["hidden"]:
            return graphql_error("NOT_FOUND", f"Could not resolve to a Repository with the name '{given.get('owner')}/{given.get('name')}'.", {"repository": None})
        states = {category: ("CLOSED", reason.upper()) for category, reason in CLOSES.items()}
        nodes = [{"id": one["id"], "name": one["name"], "category": {"key": one["category"], "state": states.get(one["category"], ("OPEN", None))[0], "stateReason": states.get(one["category"], ("OPEN", None))[1]}} for one in repo["statuses"]]
        return 200, {"data": {"repository": {"planningStatuses": {"nodes": nodes}}}}, {}
    if op == "set-status":
        address = node_issue(hub, given.get("issue"))
        if address is None:
            return unresolved(given.get("issue"), "updateIssue")
        issue = hub["issues"][address]
        status = next((one for one in hub["repos"][issue["repo"]]["statuses"] if one["id"] == given.get("status")), None)
        if status is None:
            return unresolved(given.get("status"), "updateIssue")
        if status["category"] == "duplicate":
            return graphql_error("UNPROCESSABLE", "The issue status Duplicate needs the issue that this one duplicates", {"updateIssue": None})
        put_status(issue, status)
        issue["updated_at"] = tick(hub)
        return 200, {"data": {"updateIssue": {"issue": {"id": issue["node_id"], "state": issue["state"].upper(), "stateReason": issue["state_reason"] and issue["state_reason"].upper()}}}}, {}
    if op == "project":
        root, folder = ("organization", "orgs") if name == "SyncOrgProject" else ("user", "users")
        project = hub["projects"].get(f"{folder}/{given.get('owner')}/projects/{given.get('number')}")
        if project is None:
            return graphql_error("NOT_FOUND", f"Could not resolve to a ProjectV2 with the number {given.get('number')}.", {root: {"projectV2": None}})
        return 200, {"data": {root: {"projectV2": {"id": project["id"], "title": project["title"], "viewerCanUpdate": project["can_update"]}}}}, {}
    if op == "items-of":
        address = node_issue(hub, given.get("issue"))
        if address is None:
            return unresolved(given.get("issue"), "node")
        nodes = [{"id": item["id"], "isArchived": item["archived"], "project": {"id": project["id"]}} for project in hub["projects"].values() for item in project["items"] if item["content"] == address]
        return 200, {"data": {"node": {"projectItems": {"nodes": nodes}}}}, {}
    project = project_of(hub, given.get("project"))
    if project is None:
        return unresolved(given.get("project"), "node" if op == "items" else OPERATIONS[name][1][1])
    if op == "items":
        asked = given.get("query")
        shown = [item for item in project["items"] if not item["archived"] and (asked is None or queried(hub, item, str(asked)))]
        start = int(str(given.get("after") or 0))
        nodes = []
        for item in shown[start : start + PAGE]:
            issue = hub["issues"][item["content"]] if item["kind"] == "ISSUE" else None
            content = {} if issue is None else {"id": issue["node_id"], "number": issue["number"], "updatedAt": issue["updated_at"], "repository": {"nameWithOwner": issue["repo"]}}
            # A redacted item has no content, while that of a pull request or a draft is no issue and holds no field asked for.
            content = None if item["kind"] == "REDACTED" else content
            nodes.append({"id": item["id"], "isArchived": item["archived"], "type": item["kind"], "content": content})
        more = start + PAGE < len(shown)
        return 200, {"data": {"node": {"items": {"pageInfo": {"hasNextPage": more, "endCursor": str(start + PAGE) if more else None}, "nodes": nodes}}}}, {}
    root = OPERATIONS[name][1][1]
    if not project["can_update"]:
        return graphql_error("FORBIDDEN", f"{hub['login']} does not have permission to update this project", {root: None})
    if op == "add-item":
        address = node_issue(hub, given.get("content"))
        if address is None:
            return unresolved(given.get("content"), root)
        known = next((item["id"] for item in project["items"] if item["content"] == address), None)
        spec = next(spec for spec, one in hub["projects"].items() if one is project)
        return 200, {"data": {root: {"item": {"id": known or make_item(hub, spec, address, False)}}}}, {}
    item = next((item for item in project["items"] if item["id"] == given.get("item")), None)
    if item is None:
        return unresolved(given.get("item"), root)
    item["archived"] = op == "archive-item"
    return 200, {"data": {root: {"item": {"id": item["id"]}}}}, {}


def routed(hub: dict, request: Mapping) -> tuple[str, str | None, list[str]]:
    """What a request is taken for, the address of the issue it names, and the parts of its path: one of the
    requests the GitHub sync sends, by its method, its path, its query and the fields of its body, or unknown."""
    method, query, body = request["method"], request["query"], request["body"]
    parts = [urllib.parse.unquote(part) for part in request["path"].split("/")]
    has = set(body) if isinstance(body, dict) else None
    bare = not query and body is None

    def lists(expected: Mapping[str, str], more: Sequence[str] = ()) -> bool:
        """Whether the request asks for a list as the GitHub sync does: the first page, by no page number, or the
        page that an answer named as the next, by a number above 1 or by what else `more` names."""
        rest = {key: value for key, value in query.items() if key not in ("page", *more)}
        return body is None and rest == expected and query.get("page", "2").isdigit() and int(query.get("page", "2")) > 1

    def op_of() -> str:
        if parts == ["user"] and method == "GET" and bare:
            return "user"
        if parts == ["graphql"] and method == "POST" and not query and has == {"query", "variables"}:
            found = OPERATION.match(str(body["query"]))
            known = OPERATIONS.get(found[2]) if found else None
            text = str(body["query"])
            if known is None or found is None or found[1] != known[1][0] or any(word not in text for word in known[1]) or any(word in text for word in FORBIDDEN) or not isinstance(body["variables"], dict):
                return "unknown"
            return known[0]
        if parts == ["search", "issues"]:
            counts = method == "GET" and body is None and {key: value for key, value in query.items() if key != "q"} == COUNT
            return "count" if counts and COUNTED.fullmatch(query.get("q", "")) else "unknown"
        if parts[:1] != ["repos"] or len(parts) < 3:
            return "unknown"
        rest = parts[3:]
        if rest == []:
            return "repository" if method == "GET" and bare else "unknown"
        if rest == ["milestones"]:
            return "milestones" if method == "GET" and lists(MILESTONES) else "unknown"
        if rest == ["labels"]:
            return "labels" if method == "GET" and lists(LABELS) else "unknown"
        if rest == ["assignees"]:
            return "assignees" if method == "GET" and lists(ASSIGNEES) else "unknown"
        if len(rest) == 2 and rest[0] == "assignees":
            return "assignable" if method == "GET" and bare else "unknown"
        if rest == ["issues"]:
            if method == "GET" and query.get("sort") == CREATED["sort"]:
                return "created" if lists(CREATED, ("creator", "since", "after")) and "since" in query and "creator" in query else "unknown"
            if method == "GET":
                selects = query.get("state") in STATES and query.get("milestone", "1").isdigit() and all(query[key] for key in SELECTING if key in query)
                return "issues" if selects and lists(CHANGED, ("since", "after", "state", *SELECTING)) else "unknown"
            return "create" if method == "POST" and not query and has is not None and CREATE[1] <= has <= CREATE[0] else "unknown"
        if len(rest) < 2 or rest[0] != "issues" or not rest[1].isdigit():
            return "unknown"
        if len(rest) == 2:
            if method == "GET":
                return "issue" if bare else "unknown"
            return "update" if method == "PATCH" and not query and has and has <= UPDATE else "unknown"
        if rest[2:] == ["labels"]:
            return "add-labels" if method == "POST" and not query and has == {"labels"} else "unknown"
        if len(rest) == 4 and rest[2] == "labels":
            return "remove-label" if method == "DELETE" and bare else "unknown"
        if rest[2:] == ["assignees"] and not query and has == {"assignees"}:
            return {"POST": "add-assignees", "DELETE": "remove-assignees"}.get(method, "unknown")
        if rest[2:] == ["comments"]:
            if method == "GET":
                return "comments" if lists(COMMENTS) else "unknown"
            return "post" if method == "POST" and not query and has == {"body"} else "unknown"
        return "unknown"

    op = op_of()
    address = None
    if op in ("set-status", "items-of"):
        address = node_issue(hub, body["variables"].get("issue"))
    elif len(parts) > 4 and parts[3] == "issues":
        address = f"{parts[1]}/{parts[2]}#{parts[4]}"
    return op, address, parts


def answered(hub: dict, request: Mapping) -> tuple[int, object, dict]:
    """The status, the body and the headers that answer a request, which changes the hub as GitHub would."""
    method, op, body, parts = request["method"], request["op"], request["body"], request["parts"]
    if op == "unknown":
        return 400, UNKNOWN, {}
    if method != "GET" and any(name in request["headers"] for name in CONDITIONS):
        return 400, CONDITIONAL, {}
    if op == "user":
        return 200, {"login": hub["login"]}, {}
    if op in OPERATIONS_NOTED:
        named = OPERATION.match(body["query"])
        assert named is not None
        return graphql(hub, op, named[2], body["query"], body["variables"])
    if op == "count":
        searched = COUNTED.fullmatch(request["query"]["q"])
        assert searched is not None
        return counted(hub, searched[1])
    name = f"{parts[1]}/{parts[2]}"
    repo = hub["repos"].get(name)
    if repo is None or repo["hidden"]:
        return missing()
    if op == "repository":
        level = ("read", "triage", "write", "maintain", "admin").index(repo["permission"])
        permissions = {"admin": level >= 4, "maintain": level >= 3, "push": level >= 2, "triage": level >= 1, "pull": True}
        return 200, {"full_name": name, "node_id": repo["node"], "private": repo["private"], "has_issues": repo.get("has_issues", True), "permissions": permissions}, {}
    if op == "milestones":
        return paged([{"number": one["number"], "title": one["title"], "state": "open"} for one in repo["milestones"]], request["query"], f"repos/{name}/milestones")
    if op == "assignees":
        return paged([{"login": login} for login in repo["assignable"]], request["query"], f"repos/{name}/assignees")
    if op == "labels":
        return paged([{"name": label} for label in repo["labels"]], request["query"], f"repos/{name}/labels")
    if op == "assignable":
        return (204, None, {}) if parts[4] in repo["assignable"] else missing()
    if op in ("issues", "created"):
        return listed(hub, name, request["query"])
    if op == "create":
        return created(hub, name, body)
    address, refused = place(hub, name, parts[4], method == "GET")
    if address is None:
        assert refused is not None
        return refused
    issue = hub["issues"][address]
    if op == "issue":
        return 200, issue_json(hub, address), {}
    if op == "update":
        return updated(hub, address, body)
    if op == "add-labels":
        return labelled(hub, address, body["labels"])
    if op == "remove-label":
        return unlabelled(hub, address, parts[6])
    if op in ("add-assignees", "remove-assignees"):
        return assigned(hub, address, body["assignees"], op == "add-assignees")
    if op == "comments":
        return paged([comment_json(issue, comment) for comment in issue["comments"]], request["query"], f"repos/{name}/issues/{issue['number']}/comments")
    return 201, comment_json(issue, add_comment(hub, address, body["body"], hub["login"])), {}



def fits(rule: Mapping[str, object], request: Mapping) -> bool:
    """Whether a request is one that a refusal or a cut names: each field the rule names is the request's, and each
    field of its body that the rule names is the body's."""
    for key, value in rule.items():
        if key == "body":
            if not isinstance(request["body"], dict) or not isinstance(value, dict) or any(request["body"].get(field) != held for field, held in value.items()):
                return False
        elif request.get(key) != value:
            return False
    return True


def taken(rules: list[dict], request: Mapping) -> dict | None:
    """The first rule that names the request, counted down and taken out once it has answered its times."""
    for rule in rules:
        if fits(rule["match"], request):
            rule["times"] -= 1
            if rule["times"] <= 0:
                rules.remove(rule)
            return rule
    return None


def tag(body: object) -> str:
    return f'W/"{hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:32]}"'


def served(hub: dict, request: dict) -> tuple[int, object, dict]:
    """The answer to one request with its headers: a refusal the test asked for, else GitHub's; a read that carries
    the tag of its answer is answered 304 with no body and is not counted."""
    refusal = taken(hub["refusals"], request) if request["op"] != "unknown" else None
    clock = hub["clock"]
    status, body, headers = (refusal["status"], refusal["body"], {}) if refusal else answered(hub, request)
    if hub["clock"] == clock:
        tick(hub)
    if request["method"] == "GET" and status == 200:
        headers = headers | {"Etag": tag(body)}
        if request["headers"].get("if-none-match") == headers["Etag"]:
            status, body = 304, None
    if status != 304:
        hub["remaining"] -= 1
    headers = headers | {"X-Ratelimit-Remaining": str(hub["remaining"])} | ({} if hub["scopes"] is None else {"X-Oauth-Scopes": hub["scopes"]}) | ({} if body is None else {"Content-Type": "application/json; charset=utf-8"})
    return status, body, headers


# One start: the request read as gh api takes it, answered, and printed as gh api -i prints it.


def asked(args: list[str]) -> dict | None:
    """The request of the arguments of gh api, None for arguments the GitHub sync never gives."""
    method, headers, path, body, shown, rest = "GET", {}, None, None, False, list(args)
    while rest:
        arg = rest.pop(0)
        if arg == "-i":
            shown = True
        elif arg == "-X" and rest:
            method = rest.pop(0)
        elif arg == "-H" and rest:
            name, colon, value = rest.pop(0).partition(":")
            if not colon:
                return None
            headers[name.strip().lower()] = value.strip()
        elif arg == INPUT and rest[:1] == ["-"]:
            rest.pop(0)
            try:
                body = json.loads(sys.stdin.buffer.read())
            except ValueError:
                return None
        elif arg.startswith("-") or path is not None:
            return None
        else:
            path = arg
    if path is None or not shown:
        return None
    place, _, query = path.lstrip("/").partition("?")
    pairs = urllib.parse.parse_qsl(query, keep_blank_values=True)
    if len({key for key, _ in pairs}) != len(pairs):
        return None
    return {"method": method, "path": place, "query": dict(pairs), "headers": headers, "body": body}


def words_of(status: int, body: object) -> str:
    """The line gh writes on standard error for an answer it ends with 1 for."""
    if isinstance(body, dict) and body.get("errors") and "message" not in body:
        first = body["errors"][0]
        return f"gh: {first.get('message', '') if isinstance(first, dict) else first}"
    message = body.get("message") if isinstance(body, dict) else body if isinstance(body, str) else None
    return f"gh: {message} (HTTP {status})" if message else f"gh: HTTP {status}"


def main(folder: str, args: list[str]) -> int:
    request = asked(args)
    if request is None:
        with held(folder):
            note(folder, {"method": "", "path": " ".join(args), "query": {}, "headers": {}, "body": None, "op": "unknown", "address": None, "status": 0, "failed": "it is no start of gh api as the GitHub sync makes one"})
        sys.stderr.write(f"the stand-in for gh does not know: api {' '.join(args)}\n")
        return MISUSED
    with held(folder):
        request |= {"op": "unknown", "address": None}
        try:
            hub = load(folder)
            op, address, parts = routed(hub, request)
            request |= {"op": op, "address": address}
            cut = taken(hub["cuts"], request)
            if cut is not None and cut["when"] == "before":
                save(folder, hub)
                os.kill(os.getppid(), signal.SIGKILL)
                return 1
            status, body, headers = served(hub, request | {"parts": parts})
            save(folder, hub)
        except Exception as error:
            note(folder, request | {"status": 0, "failed": f"{type(error).__name__}: {error}"})
            raise
        note(folder, request | {"status": status})
        if cut is not None:
            os.kill(os.getppid(), signal.SIGKILL)
            return 1
    if status == 0:
        sys.stderr.write(f"{body if isinstance(body, str) else 'error connecting to api.github.com'}\n")
        return 1
    lines = [f"HTTP/2.0 {status} {REASONS.get(status, '')}".rstrip(), *(f"{name}: {value}" for name, value in sorted(headers.items())), ""]
    sys.stdout.write("\r\n".join(lines) + "\r\n" + ("" if body is None else json.dumps(body)))
    sys.stdout.flush()
    failed = status >= 300 or (isinstance(body, dict) and bool(body.get("errors")) and request["path"] == "graphql")
    if failed:
        sys.stderr.write(words_of(status, body) + "\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2:]))
