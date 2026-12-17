"""The side of GitHub of the GitHub sync, rules 685 to 698: every request it sends, built and parsed here and
run through gh.api, so that gh carries each one with the login the user gave it and CoDuck holds no credential.
It reads the login, a repository with its issue statuses, the issues that changed since a time, one issue by its
number, its comments, and a GitHub Project with its items; and it creates an issue, updates one, sets its issue
status, adds and removes labels and assignees, posts a comment, and puts an item into a GitHub Project, archives it
and brings it back. It sends no request that deletes an issue, a comment or an item, and none that transfers an
issue."""

from __future__ import annotations

from dataclasses import dataclass

from coduck.syncplan import Remote


@dataclass(frozen=True)
class Read:
    """One issue read by its number. `kind` is ok, same where the answer was not modified, moved with where the
    issue went in `moved_to`, gone, or unreadable."""

    kind: str
    issue: Remote | None
    etag: str | None
    moved_to: str | None


@dataclass(frozen=True)
class Listing:
    """The issues of a repository that changed since a time: whether the answer was not modified, the issues, the
    tag of the first page, and the time of the newest change."""

    same: bool
    issues: tuple[Remote, ...]
    etag: str | None
    newest: str | None


@dataclass(frozen=True)
class Comment:
    """A comment on an issue on GitHub. `address` is the address of its page."""

    id: int
    address: str
    author: str
    created: str
    updated: str
    body: str


@dataclass(frozen=True)
class Item:
    """An item of a GitHub Project. `kind` says whether it is an issue, a pull request or a draft, and `address` and
    `node_id` are those of its issue."""

    id: str
    archived: bool
    kind: str
    address: str | None
    node_id: str | None
    updated: str | None


@dataclass(frozen=True)
class Repository:
    """A repository on GitHub as the login of gh sees it: whether it is private, whether the login may push to it
    and triage its issues, and whether it has issues."""

    name: str
    private: bool
    push: bool
    triage: bool
    has_issues: bool


class Refusal(Exception):
    """A request that GitHub refused, with the HTTP status and the words of its answer: a failure that stays until
    something changes."""

    status: int
    answer: str


class Passing(Exception):
    """A request that failed in a way that goes away: gh did not reach GitHub, or GitHub answered a status of 500
    or more, 429 or a secondary rate limit."""

    answer: str
