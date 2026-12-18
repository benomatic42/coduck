"""The model of what a write does when several instances share one state repository, rules 365 to 375: functions of
values alone, with no git, no file, no clock, no setting and no server in them. The code that reads git builds their
inputs and acts on their answers. It has four parts: how two commits stand to each other (`relation`); what the sync
does next for one ref of the state repository (`sync_step`, on the table `SYNC`); whether one part of a write lands
where it would apply (`lands`, on the table `RULES`, and `merged` for a text merged by lines), with what a request
checks before a write is made at all (`approval_request`, `done_request`, `ready_remote`); and the state of a
review, read from its own record and history (`review_state`). Every word they give the user is in `WORDS`.

The values they take:

- A relation (`Relation`) is one of `SAME`, `BEHIND`, `AHEAD` and `DIVERGED`, each with its number, 1 to 4, by which
  a branch relation is named, and its letter, A to D, by which a state relation is named.
- A part (`Part`) is one part of an entry of the log of actions, rule 380: the word its commit's subject starts with,
  what the write was given, what it was made over and what it made, each a mapping of JSON values.
- The thing as it is where a part would apply, `now`, is a value of its own for each kind of ref; for a review ref
  it is a `Review`. A thread of a `Review` is a mapping: `messages`, how many messages it holds; `resolved`, whether
  it is resolved; `ids`, the id of each of its messages in their order, or for a message of before its place among
  them; `applied`, the id or the place of each message whose suggestion was applied.
- A record is a review's `review.json` of format 9, as a mapping.
- A history is the commits of a review's ref, oldest first, each a `Commit`, as `review.changes` reads them.
- What the review machine remembers beside its state (`Seen`) is the values the standing approval saw: the
  recorded head, the description and the base.
- A landing (`Landing`) is what a landing rule answers: `LANDS`, `NOTHING`, `MERGE`, or `HELD` with its reason.
- A remote branch (`RemoteBranch`) is a branch of a remote of a clone, as the ready signal checks it.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from coduck import common


@dataclass(frozen=True)
class Relation:
    """How a local commit stands to the remote's, rule 366: its word, as the views name it, its number, by which a
    branch relation is named, and its letter, by which a state relation is named."""

    name: str
    number: int
    letter: str


SAME = Relation("same", 1, "A")
BEHIND = Relation("behind", 2, "B")
AHEAD = Relation("ahead", 3, "C")
DIVERGED = Relation("diverged", 4, "D")
RELATIONS = (SAME, BEHIND, AHEAD, DIVERGED)


@dataclass(frozen=True)
class Part:
    """One part of an entry of the log of actions, rule 380: the write on one ref. kind is the word its commit's
    subject starts with, inputs what the write was given, over what it was made over and made what it made, the ids
    above all, each a mapping of JSON values; a part that makes a message holds its id in made as message, rule 358.
    The keys the landing rules of a review read, by kind:
    - open: none;
    - thread, and comment, as a command names it: inputs mark, whether the message carries the mark needs input;
      made thread and message;
    - reply: inputs thread and mark; made message;
    - resolve and reopen: inputs thread; over messages, the number of messages the thread held;
    - apply: inputs thread and message, the message's id, or for a message of before its place; made edit, where the
      apply made one;
    - edit: inputs replaces, the edits it replaces; made edit;
    - withdraw and pull: inputs edit;
    - describe: inputs text; over text;
    - post, a Post all: inputs verdict and drafts, each a part as a mapping of these four keys; for the verdict
      approve, over showed, the four values the page showed: description, the id git gives the description's text,
      head, the recorded head, base, and marks, the number of marks needs input in the conversation;
    - note and spec: inputs action, add, change or remove, the id (note or spec) to change or remove, and text, the
      note's text or the run specification's fields; over text, to change; made note or spec, to add;
    - done: none;
    - base and head: inputs base or head, and mergeBase; over head, mergeBase and base, the recorded span and the
      base the record held;
    - product and remote: inputs product or remote; over the same key, the value before;
    - labels: inputs added and removed;
    - ready: over approval, the action id of the approving Post all, or the commit of one of before.
    On the comments of an issue or a project, rules 392 and 612, comment makes thread and message and takes inputs
    mirrored, whether it starts the mirrored thread; reply takes inputs thread and makes message; resolve and reopen
    take inputs thread and over messages, as on a review; mirror takes inputs thread; receive, a comment that arrives,
    takes inputs comment, its address, and thread where it names one, and makes message and, where it names no thread,
    thread, the id of the thread it opens where the issue has no mirrored one; edit takes inputs thread, message, the
    id of the message it changes, and body, comment or both.
    On the pins ref, rule 416, pin and unpin of a project take inputs project; pin of a view inputs view, its name,
    page and query; unpin of a view inputs view; rename inputs name, the new name, and over view, the name it was
    made over; star and unstar inputs issue or review, the name of the thing they mark.
    What else a write holds, a message's body or an anchor, its caller reads and the rules do not."""

    kind: str
    inputs: Mapping[str, Any] = field(default_factory=dict)
    over: Mapping[str, Any] = field(default_factory=dict)
    made: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Review:
    """A review as it is where a part would apply, rule 369: its name; whether its ref exists; its record, the
    review.json of format 9, of which the rules read state, head (the recorded head), mergeBase, base, remote,
    product and labels; its description, and the id git gives the description's text; its threads by id, the
    conversation among them or not, since it always exists; the state of each edit by id (pending, taken or
    withdrawn); the text of each note and the fields of each run specification by id; the number of marks needs
    input in its conversation; the state it reads, as review_state reads it; and the approving Post all it reads
    approved by, by its action id or, of before, its commit, None when it reads no approval."""

    name: str = ""
    exists: bool = True
    record: Mapping[str, Any] = field(default_factory=dict)
    description: str = ""
    blob: str | None = None
    threads: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    edits: Mapping[str, str] = field(default_factory=dict)
    notes: Mapping[str, str] = field(default_factory=dict)
    specs: Mapping[str, Any] = field(default_factory=dict)
    marks: int = 0
    status: str | None = None
    approval: str | None = None


@dataclass(frozen=True)
class Comments:
    """The comments ref of an issue or a project as it is where a part would apply, rules 369, 392 and 612: its thing,
    by its kind and name, as "issue 19"; whether its ref exists; whether the thing's file is on main; its threads by
    id; and whether the thing has a twin, which only an issue has. A thread is a mapping as a thread of a Review is,
    of which the rules read messages and resolved, and besides: mirrored, whether it carries the mark of the mirrored
    thread; anchored, whether it is on lines of the thing's text; messages_ids, the id of each of its messages in
    their order, #N for a message of before, N its place from 1; comments, by the id of a message the address of its
    comment, for each message that holds one; and bodies, by the id of a message the body it has now."""

    name: str = ""
    exists: bool = True
    on_main: bool = True
    threads: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    twinned: bool = False


@dataclass(frozen=True)
class Pins:
    """The pins ref as it is where a part would apply, rules 369 and 416: whether it exists, the names of the projects
    pinned, the views pinned, each a mapping of its name, page and query, and the names starred by the kind of thing
    a star marks, issue or review, each in the order it was set."""

    exists: bool = True
    projects: Sequence[str] = ()
    views: Sequence[Mapping[str, str]] = ()
    stars: Mapping[str, Sequence[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class Commit:
    """One commit of a review's ref as the review machine reads it, as review.changes reads it: its id, its author,
    its committer time in seconds since the epoch, the action its subject names by its first word, the side its Role
    trailer records, None for a commit written before writes recorded their side and for a migration, the recorded
    head its Head trailer names, the name a command posted it through for the reviewer, None for every other commit,
    and the action id its Action trailer names, None for a commit of before."""

    sha: str
    author: str
    at: int
    action: str
    role: str | None
    head: str | None
    through: str | None = None
    action_id: str | None = None

    def side(self, reviewers: Sequence[str]) -> str:
        return side_of(self.author, self.role, reviewers)


@dataclass(frozen=True)
class Landing:
    """What a landing rule answers for one part, rules 369 to 371: LANDS, NOTHING (the part changes nothing and makes
    no commit), MERGE (a text was changed on both sides: the caller merges it and asks merged), or HELD with its
    reason, words for the user; and for a merged text, the text git merged, which the commit writes where it lands
    and which holds git's markers where it is held."""

    verdict: str
    reason: str | None = None
    text: str | None = None


@dataclass(frozen=True)
class RemoteBranch:
    """A branch of a remote of the clone that the ready signal may check, rule 456 of the commands: the remote's name
    in the clone, the branch's name on that remote, and whether the clone's record of that branch holds the approved
    commit."""

    remote: str
    branch: str
    holds: bool


@dataclass(frozen=True)
class ReadyRemote:
    """The remote branch the ready signal checks, rule 456 of the commands, and whether the review records its remote
    first, rule 458."""

    remote: str
    branch: str
    record: bool


LANDS = "lands"
NOTHING = "nothing"
MERGE = "merge"
HELD = "held"

# How the last push of a ref ended, rule 388: taken, sent or up to date; unable to reach the remote; refused because
# the remote moved, [rejected] (fetch first) or (non-fast-forward); refused by the remote's own rule.
ACCEPTED = "accepted"
UNREACHABLE = "unreachable"
MOVED = "moved"
DECLINED = "declined"
OUTCOMES = (None, ACCEPTED, UNREACHABLE, MOVED, DECLINED)

# What the sync does next for one ref, rule 368: nothing, the next fetch looks; take in; push; push again after the
# next fetch that reaches the remote; fetch; nothing but say the refusal; replay, then push; nothing but name the
# problem.
LOOK = "look"
TAKE_IN = "take in"
PUSH = "push"
PUSH_AFTER_FETCH = "push after a fetch"
FETCH = "fetch"
SAY = "say"
REPLAY = "replay"
PROBLEM = "problem"

# The states of a review, rule 372, named as review.py names them; a finished review reads DONE.
NEEDS_INPUT = "needs-input"
APPROVED = "approved"
READY = "ready"
DONE = "done"

CONVERSATION = "conversation"
MIGRATE = "migrate"
NOTE = "note"
SPEC = "spec"

# The words of every reason and refusal: name is the review, thread, edit and note the ids a part names, commit,
# remote and branch what the ready signal checks.
WORDS = {
    # Rule 370: why a part is held back.
    "opened": "review {name} exists: it was opened on another instance",
    "taken": "{kind} {id} is taken",
    "no new thread": "review {name} is done, and a done review takes no new thread",
    "no thread": "thread {thread} is held back with the entry that opened it",
    "message came in": "a message came in on thread {thread}; read it and resolve it again",
    "no resolve": "review {name} is done, and a done review takes no resolve or reopen",
    "no edit": "review {name} is done, and a done review takes no edit",
    "no message": "the message of this suggestion is held back",
    "no edit held": "edit {edit} is held back with the entry that made it",
    "replaced": "edit {edit} was taken in or withdrawn meanwhile",
    "withdraw taken": "edit {edit} was taken in meanwhile",
    "conflict": "the description changed on both sides in the same lines:",
    "keeps description": "review {name} is done, and a done review keeps its description",
    "showed": "review {name} changed since you read it (its description, its recorded head, its base or a mark needs input): read it again and approve again",
    "no post": "review {name} is done, and a done review takes no Post all",
    "note changed": "note {note} changed meanwhile",
    "spec changed": "the run specification changed meanwhile",
    "pull withdrawn": "edit {edit} was withdrawn on another instance; undo its change in the worktree if the withdrawal stands",
    "pull done": "review {name} is done, so edit {edit} was not marked taken",
    "base changed": "the base or the recorded head of review {name} changed meanwhile; change the base again",
    "keeps base": "review {name} is done, and a done review keeps its base",
    "product changed": "the product of review {name} changed meanwhile",
    "approval ended": "the approval of review {name} ended: it needs input again",
    "no ready": "review {name} is done, and a done review takes no ready signal",
    "head moved": "the recorded head of review {name} moved meanwhile, on another machine: the code diverged; reconcile the branch and write again",
    "next round": "review {name} is done: commits after a done belong to the branch's next round",
    "remote changed": "the remote of review {name} changed meanwhile",
    # Rule 392: why a part on the comments of an issue or a project is held back.
    "no thing": "there is no {name}",
    # Rules 603 to 608: why a mark of the mirrored thread, and a part on a mirrored thread, is held back.
    "mirror on lines": "thread {thread} of {name} is on lines of its text, and a thread on lines is not mirrored",
    "mirror resolved": "thread {thread} of {name} is resolved; open it again before it is mirrored",
    "mirror taken": "thread {thread} of {name} is mirrored already, and an issue has one mirrored thread",
    "no twin": "{name} has no twin, so no thread of it is mirrored",
    "no twin message": "{name} has no twin, so its mirrored thread {thread} takes no message",
    "no resolve mirrored": "thread {thread} of {name} is mirrored, and a mirrored thread does not resolve",
    "not mirrored": "thread {thread} of {name} is not mirrored, and a comment arrives in the mirrored thread alone",
    "no message held": "message {message} of thread {thread} is held back with the entry that wrote it",
    # Rule 416: why a part on the pins ref is held back, in the words its write is refused with when it is made now.
    "view taken": "a view named {view} is pinned already",
    "no view": "no view named {view} is pinned",
    # Rule 371: the two sides of a text merged by lines, as git's markers name them.
    "ours": "this instance",
    "base": "the text both sides started from",
    "theirs": "the remote",
    # Rule 373: why a request is refused.
    "not open": "review {name} is done, and a done review takes no approval",
    "no head": "review {name} has no recorded head yet; the author's next write, or Record this head, records it",
    "no code": "this machine holds no clone with the recorded head {commit} of review {name}, so it cannot show the code to approve",
    "branch behind": "the remote branch holds commits this clone's branch lacks: fetch the branch and read them before you approve",
    "branch diverged": "this clone's branch and the remote branch diverged: reconcile the branch first",
    "other head": "the branch here is at another commit than the review recorded; the author's next write records it",
    "old page": "this page was loaded before this version of CoDuck and does not send what you saw; load the page again and approve again",
    "done behind": "the remote branch holds commits this clone's branch lacks: fetch the branch before you mark the review done",
    "done diverged": "this clone's branch and the remote branch diverged: reconcile the branch before you mark the review done",
    # Rule 457 of the commands: why a ready signal is refused.
    "no remote": "this clone has no remote {remote}; git remote lists its remotes",
    "no recorded remote": "review {name} names {url} for the ready signal, and no remote of this clone is that repository; add a remote for it, or name another one with -o REMOTE",
    "no upstream remote": "branch {branch} has {url} as its upstream, and no remote of this clone is that repository; add a remote for it, or name another one with -o REMOTE",
    "not pushed": "push the branch first: {remote}/{there} does not hold the approved commit {commit}; push it, as with git push {remote} {push}, and give the ready signal again",
    "pushed nowhere": "push the branch first: no remote branch {branch} that this clone knows holds the approved commit {commit}; push it, as with git push REMOTE {branch}, and give the ready signal again; a push from another clone shows here after git fetch",
    "pushed twice": "the approved commit {commit} of branch {branch} is on {places}; name the remote for the ready signal with -o REMOTE",
}


def said(key: str, **fields: object) -> str:
    return WORDS[key].format(**fields)


def relation(local: str, remote: str | None, is_ancestor: Callable[[str, str], bool]) -> Relation:
    """Rule 366: how the local commit stands to the remote's, where is_ancestor(a, b) says whether a is b or one of
    its ancestors, as the caller reads it from git. No remote commit counts as ahead."""
    if remote is None:
        return AHEAD
    if local == remote:
        return SAME
    if is_ancestor(local, remote):
        return BEHIND
    if is_ancestor(remote, local):
        return AHEAD
    return DIVERGED


BOTH = (False, True)

# Rule 368, row by row, the first row that fits deciding: the state relation of a ref, the local tip against the
# incoming tip; whether parts are pending on it; whether a commit between the copy and the local tip carries no
# action id of the log; how its last push ended; and what the sync does next.
SYNC: tuple[tuple[Relation, tuple[bool, ...], tuple[bool, ...], tuple[str | None, ...], str], ...] = (
    (SAME, (False,), (False,), OUTCOMES, LOOK),
    (SAME, BOTH, BOTH, OUTCOMES, TAKE_IN),
    (BEHIND, BOTH, BOTH, OUTCOMES, TAKE_IN),
    (AHEAD, BOTH, BOTH, (None, ACCEPTED), PUSH),
    (AHEAD, BOTH, BOTH, (UNREACHABLE,), PUSH_AFTER_FETCH),
    (AHEAD, BOTH, BOTH, (MOVED,), FETCH),
    (AHEAD, BOTH, BOTH, (DECLINED,), SAY),
    (DIVERGED, (True,), (False,), OUTCOMES, REPLAY),
    (DIVERGED, BOTH, (True,), OUTCOMES, PROBLEM),
    (DIVERGED, (False,), (False,), OUTCOMES, PROBLEM),
)

def row_step(relation: Relation, pending: bool, unlogged: bool, outcome: str | None) -> str:
    return next(step for state, pendings, unloggeds, outcomes, step in SYNC if state == relation and pending in pendings and unlogged in unloggeds and outcome in outcomes)


# The step of every combination, so that the table is total: a combination no row fits stops the import.
STEPS = {(state, pending, unlogged, outcome): row_step(state, pending, unlogged, outcome) for state in RELATIONS for pending in BOTH for unlogged in BOTH for outcome in OUTCOMES}


def sync_step(relation: Relation, pending: bool, unlogged: bool, outcome: str | None) -> str:
    """Rule 368: what the sync does next for one ref, by its state relation, whether parts are pending on it, whether
    the local ref holds a commit no entry made, and how its last push ended, one of OUTCOMES. It pushes rather than
    decides first, since a relation is as fresh as the last fetch: a refusal because the remote moved is what tells
    it to fetch."""
    return STEPS[relation, pending, unlogged, outcome]


# A check of a landing rule: None where what it checks holds, else the reason the part is held back.
type Check = Callable[[Part, Any], str | None]


@dataclass(frozen=True)
class Rule:
    """One row of the landing rules, rule 370: when the part changes nothing, which makes it NOTHING and is asked
    first; what must hold for it to land, checked in order, the first that does not hold giving the reason it is
    held back; what it answers once all of that holds, LANDS where nothing more is asked; and whether it applies
    where the thing's ref does not exist, as an open does."""

    needs: tuple[Check, ...] = ()
    nothing: Callable[[Part, Any], bool] | None = None
    then: Callable[[Part, Any], Landing] | None = None
    on_absent: bool = False


def about(part: Part, now: Review | Comments) -> dict[str, object]:
    """What the words of a reason name: the review, and the thread, the edit and the note the part names."""
    return {"name": now.name, "thread": part.inputs.get("thread"), "edit": part.inputs.get("edit"), "note": part.inputs.get(NOTE)}


def unopened(part: Part, now: Review) -> str | None:
    return None if not now.exists else said("opened", **about(part, now))


def is_open(key: str) -> Check:
    def check(part: Part, now: Review) -> str | None:
        return None if now.record["state"] == "open" else said(key, **about(part, now))

    return check


def free(kind: str, word: str) -> Check:
    """Rule 358: an id the part made that the review, or the comments of a thing, hold already holds the part back."""
    held_in = {"thread": "threads", "edit": "edits", NOTE: "notes", SPEC: "specs"}[kind]

    def check(part: Part, now: Review | Comments) -> str | None:
        made = part.made.get(kind)
        held = getattr(now, held_in)
        return None if made is None or made not in held else said("taken", kind=word, id=made)

    return check


def thread_of(part: Part, now: Review | Comments) -> Mapping[str, Any] | None:
    """The thread the part names, None where the review lacks it; the conversation always exists."""
    tid = part.inputs["thread"]
    return now.threads.get(tid, {"messages": 0, "resolved": False, "ids": [], "applied": []} if tid == CONVERSATION else None)


def has_thread(part: Part, now: Review) -> str | None:
    return None if thread_of(part, now) is not None else said("no thread", **about(part, now))


def on_main(part: Part, now: Comments) -> str | None:
    return None if now.on_main else said("no thing", **about(part, now))


def mirrored_in(now: Comments) -> str | None:
    """Rule 603: the id of the thread of the comments that carries the mark of the mirrored thread, None where none
    does."""
    return next((tid for tid, thread in now.threads.items() if thread.get("mirrored")), None)


def receiving(part: Part, now: Comments) -> str | None:
    """Rules 607 and 612: the thread a comment that arrives is written in: the one it names, else the mirrored thread
    of the comments; None where it names none and no thread is mirrored, so that it opens the thread it made."""
    return part.inputs.get("thread") or mirrored_in(now)


def alone(part: Part, now: Comments) -> str | None:
    """Rule 603: no other thread of the comments carries the mark."""
    other = mirrored_in(now)
    return None if other is None else said("mirror taken", name=now.name, thread=other)


def twinned(part: Part, now: Comments) -> str | None:
    """Rule 603: a thread is marked as mirrored only on an issue that has a twin."""
    return None if now.twinned else said("no twin", name=now.name)


def mirrors(part: Part, now: Comments) -> str | None:
    """Rule 603: a new thread that starts as the mirrored one needs what a mark needs: no other mirrored thread and
    a twin; any other new thread needs neither."""
    return (alone(part, now) or twinned(part, now)) if part.inputs.get("mirrored") else None


def on_whole(part: Part, now: Comments) -> str | None:
    thread = thread_of(part, now)
    return said("mirror on lines", **about(part, now)) if thread is not None and thread.get("anchored") else None


def unresolved(part: Part, now: Comments) -> str | None:
    thread = thread_of(part, now)
    return said("mirror resolved", **about(part, now)) if thread is not None and thread["resolved"] else None


def unmirrored(part: Part, now: Comments) -> str | None:
    """Rule 604: a mirrored thread does not resolve."""
    thread = thread_of(part, now)
    return said("no resolve mirrored", **about(part, now)) if thread is not None and thread.get("mirrored") else None


def takes_message(part: Part, now: Comments) -> str | None:
    """Rule 605: a mirrored thread takes a message only while the issue has a twin."""
    thread = thread_of(part, now)
    return said("no twin message", **about(part, now)) if thread is not None and thread.get("mirrored") and not now.twinned else None


def receives(part: Part, now: Comments) -> str | None:
    """Rules 603, 605 and 612: a comment arrives in the mirrored thread, named or not, of an issue that has a twin,
    and where no thread is mirrored in a thread of its own, whose id must be free, which needs a twin as a mark does."""
    tid = receiving(part, now)
    if tid is None:
        return free("thread", "thread")(part, now) or twinned(part, now)
    thread = now.threads.get(tid)
    if thread is None:
        return said("no thread", name=now.name, thread=tid)
    if not thread.get("mirrored"):
        return said("not mirrored", name=now.name, thread=tid)
    return None if now.twinned else said("no twin message", name=now.name, thread=tid)


def message_held(part: Part, now: Comments) -> str | None:
    """Rule 602: an edit needs the message it names."""
    thread = thread_of(part, now)
    return None if thread is not None and part.inputs["message"] in thread["messages_ids"] else said("no message held", message=part.inputs["message"], **about(part, now))


def marked(part: Part, now: Comments) -> bool:
    thread = thread_of(part, now)
    return thread is not None and bool(thread.get("mirrored"))


def arrived(part: Part, now: Comments) -> bool:
    """Rule 608: a comment whose address a message of the thread it would be written in holds writes nothing, so
    that a comment two instances bring in ends as one message."""
    thread = now.threads.get(receiving(part, now) or "")
    return thread is not None and part.inputs["comment"] in thread["comments"].values()


def address_held(part: Part, now: Comments) -> bool:
    """Rule 608: whether another message of the thread than the one an edit names holds the address the edit gives,
    so that the edit gives its message none: an address is one message's."""
    thread = thread_of(part, now)
    address = part.inputs.get("comment")
    return thread is not None and address is not None and any(held == address for other, held in thread["comments"].items() if other != part.inputs["message"])


def unchanged(part: Part, now: Comments) -> bool:
    """Rules 602 and 608: an edit writes nothing where its message has the body it gives and holds the address it
    gives, each where it gives one; an address that another message of the thread holds it does not give, so an edit
    of that address alone writes nothing, and one with a body beside it changes the body alone."""
    thread = thread_of(part, now)
    message = part.inputs["message"]
    if thread is None or message not in thread["messages_ids"]:
        return False
    address = None if address_held(part, now) else part.inputs.get("comment")
    return ("body" not in part.inputs or thread["bodies"].get(message) == part.inputs["body"]) and (address is None or thread["comments"].get(message) == address)


def messages_held(part: Part, now: Review) -> str | None:
    thread = thread_of(part, now)
    return None if thread is not None and thread["messages"] == part.over["messages"] else said("message came in", **about(part, now))


def has_message(part: Part, now: Review) -> str | None:
    thread = thread_of(part, now)
    return None if thread is not None and part.inputs["message"] in thread["ids"] else said("no message")


def has_edit(part: Part, now: Review) -> str | None:
    return None if part.inputs["edit"] in now.edits else said("no edit held", **about(part, now))


def pending(key: str) -> Check:
    def check(part: Part, now: Review) -> str | None:
        return None if now.edits.get(part.inputs["edit"]) == "pending" else said(key, **about(part, now))

    return check


def replaced_pending(part: Part, now: Review) -> str | None:
    """Each edit the part replaces is still pending: the first that is not says why, one the review lacks being held
    back with its entry."""
    for edit in part.inputs.get("replaces", ()):
        if now.edits.get(edit) != "pending":
            return said("no edit held" if edit not in now.edits else "replaced", edit=edit)
    return None


def record_holds(keys: tuple[str, ...], key: str) -> Check:
    """The record still holds the values the part was made over."""

    def check(part: Part, now: Review) -> str | None:
        return None if all(now.record.get(value) == part.over[value] for value in keys) else said(key, **about(part, now))

    return check


def kept_holds(kind: str) -> Check:
    """A note or a run specification still holds what the change was made over."""

    def check(part: Part, now: Review) -> str | None:
        held = now.notes if kind == NOTE else now.specs
        return None if held.get(part.inputs[kind]) == part.over["text"] else said(f"{kind} changed", **about(part, now))

    return check


def approved_by(part: Part, now: Review) -> str | None:
    return None if now.status == APPROVED and now.approval == part.over["approval"] else said("approval ended", **about(part, now))


def in_state(wanted: bool) -> Callable[[Part, Review], bool]:
    def check(part: Part, now: Review) -> bool:
        thread = thread_of(part, now)
        return thread is not None and thread["resolved"] == wanted

    return check


def applied(part: Part, now: Review) -> bool:
    thread = thread_of(part, now)
    return thread is not None and part.inputs["message"] in thread["applied"]


def edit_in(state: str) -> Callable[[Part, Review], bool]:
    def check(part: Part, now: Review) -> bool:
        return now.edits.get(part.inputs["edit"]) == state

    return check


def record_is(keys: tuple[str, ...]) -> Callable[[Part, Review], bool]:
    """The record holds what the part sets already."""

    def check(part: Part, now: Review) -> bool:
        return all(now.record.get(key) == part.inputs[key] for key in keys)

    return check


def kept_is(kind: str) -> Callable[[Part, Review], bool]:
    def check(part: Part, now: Review) -> bool:
        held = now.notes if kind == NOTE else now.specs
        return part.inputs[kind] in held and held[part.inputs[kind]] == part.inputs["text"]

    return check


def kept_gone(kind: str) -> Callable[[Part, Review], bool]:
    def check(part: Part, now: Review) -> bool:
        return part.inputs[kind] not in (now.notes if kind == NOTE else now.specs)

    return check


def labelled(part: Part, now: Review) -> bool:
    labels = now.record.get("labels", [])
    return all(label in labels for label in part.inputs.get("added", ())) and not any(label in labels for label in part.inputs.get("removed", ()))


def described(part: Part, now: Review) -> bool:
    return now.description == part.inputs["text"]


def finished(part: Part, now: Review) -> bool:
    return now.record["state"] != "open"


def reads_ready(part: Part, now: Review) -> bool:
    return now.status == READY


def merges(part: Part, now: Review) -> Landing:
    """Rule 371: a description that is still the text the describe was made over takes it; another one is merged by
    lines, with that text as the base, by the caller, which asks merged."""
    return Landing(LANDS) if now.description == part.over["text"] else Landing(MERGE)


# Rule 370: the four values the page showed for an approval, and how each reads on a review as it is now.
SHOWED: dict[str, Callable[[Review], object]] = {
    "description": lambda now: now.blob,
    "head": lambda now: now.record.get("head"),
    "base": lambda now: now.record.get("base"),
    "marks": lambda now: now.marks,
}


def posted(part: Part, now: Review) -> Landing:
    """Rule 370: a Post all lands on an open review where each of its drafts lands by its own rule on what the drafts
    before it made, and, for the verdict approve, the four values the page showed are those of now. Else it is held
    as a whole, with the words of each reason once. A drafted describe that meets another description makes it
    MERGE: the caller merges that draft and asks again with the merged text, made over the description now. An
    approval that does not carry the four values, as a page loaded before them sends it, is refused for that alone,
    rule 373, since nothing fills them in from what is there now."""
    showed = part.over.get("showed")
    approves = part.inputs["verdict"] == "approve"
    if approves and (showed is None or any(value not in showed for value in SHOWED)):
        return Landing(HELD, said("old page"))
    reasons = [] if now.record["state"] == "open" else [said("no post", **about(part, now))]
    if approves and showed is not None and any(showed[value] != read(now) for value, read in SHOWED.items()):
        reasons.append(said("showed", **about(part, now)))
    merge = False
    built = now
    for draft in part.inputs.get("drafts", ()):
        drafted = draft if isinstance(draft, Part) else Part(**draft)
        landing = lands(drafted, built)
        if landing.verdict == HELD and landing.reason is not None:
            reasons.append(landing.reason)
        merge = merge or landing.verdict == MERGE
        if landing.verdict == LANDS:
            built = after(drafted, built)
    if reasons:
        return Landing(HELD, "; ".join(dict.fromkeys(reasons)))
    return Landing(MERGE) if merge else Landing(LANDS)


def kept_rules(kind: str, word: str) -> dict[str, Rule]:
    """Rule 370: a note and a run specification: added always, on a review of any state, with an id of its own;
    changed while it holds what the change was made over; removed always, NOTHING where it is gone."""
    return {
        f"{kind} add": Rule(needs=(free(kind, word),)),
        f"{kind} change": Rule(needs=(kept_holds(kind),), nothing=kept_is(kind)),
        f"{kind} remove": Rule(nothing=kept_gone(kind)),
    }


# Rule 416: the kinds of thing a star marks, by which its part names the thing.
STARRED = ("issue", "review")


def starred_of(part: Part) -> tuple[str, str]:
    kind = next(kind for kind in STARRED if kind in part.inputs)
    return kind, part.inputs[kind]


def project_pinned(part: Part, now: Pins) -> bool:
    return part.inputs["project"] in now.projects


def project_gone(part: Part, now: Pins) -> bool:
    return part.inputs["project"] not in now.projects


def star_set(part: Part, now: Pins) -> bool:
    kind, name = starred_of(part)
    return name in now.stars.get(kind, ())


def star_gone(part: Part, now: Pins) -> bool:
    return not star_set(part, now)


def view_held(part: Part, now: Pins) -> bool:
    """A view holds the page and the query of the view the part pins, under its name or another."""
    return any((view["page"], view["query"]) == (part.inputs["page"], part.inputs["query"]) for view in now.views)


def view_gone(part: Part, now: Pins) -> bool:
    return all(view["name"] != part.inputs["view"] for view in now.views)


def renamed_already(part: Part, now: Pins) -> bool:
    """A view holds the name the rename asks for and none the name it was made over, as after the same rename made
    elsewhere, or the rename is to the name the view has."""
    held = {view["name"] for view in now.views}
    return part.inputs["name"] in held and (part.inputs["name"] == part.over["view"] or part.over["view"] not in held)


def name_free(key: str, mover: str | None = None) -> Check:
    """No view holds the name the part's inputs give under key, but for the view the part renames, named by its over
    under mover."""

    def check(part: Part, now: Pins) -> str | None:
        name, moved = part.inputs[key], part.over.get(mover) if mover is not None else None
        return None if all(view["name"] != name or view["name"] == moved for view in now.views) else said("view taken", view=name)

    return check


def view_pinned(part: Part, now: Pins) -> str | None:
    return None if any(view["name"] == part.over["view"] for view in now.views) else said("no view", view=part.over["view"])


THREAD = Rule(needs=(is_open("no new thread"), free("thread", "thread")))
# The recorded span and the base that a change of base and a head are made over.
SPAN = ("head", "mergeBase", "base")

# Rule 370, the landing rules of every kind of write, by the kind of thing it writes and the word that names it;
# a note and a run specification by the word and what it does. A part whose value the thing holds already changes
# nothing, rule 369, which is asked first. Another kind of thing has its rows keyed by its own value of now.
RULES: dict[tuple[type, str], Rule] = {
    (Review, "open"): Rule(needs=(unopened,), on_absent=True),
    (Review, "thread"): THREAD,
    (Review, "comment"): THREAD,
    (Review, "reply"): Rule(needs=(has_thread,)),
    (Review, "resolve"): Rule(needs=(has_thread, is_open("no resolve"), messages_held), nothing=in_state(True)),
    (Review, "reopen"): Rule(needs=(has_thread, is_open("no resolve"), messages_held), nothing=in_state(False)),
    (Review, "apply"): Rule(needs=(is_open("no edit"), has_message, free("edit", "edit")), nothing=applied),
    (Review, "edit"): Rule(needs=(is_open("no edit"), free("edit", "edit"), replaced_pending)),
    (Review, "withdraw"): Rule(needs=(is_open("no edit"), has_edit, pending("withdraw taken")), nothing=edit_in("withdrawn")),
    (Review, "describe"): Rule(needs=(is_open("keeps description"),), nothing=described, then=merges),
    (Review, "post"): Rule(then=posted),
    **{(Review, row): rule for kind, word in ((NOTE, "note"), (SPEC, "run specification")) for row, rule in kept_rules(kind, word).items()},
    (Review, "done"): Rule(nothing=finished),
    (Review, "pull"): Rule(needs=(is_open("pull done"), has_edit, pending("pull withdrawn")), nothing=edit_in("taken")),
    (Review, "base"): Rule(needs=(is_open("keeps base"), record_holds(SPAN, "base changed")), nothing=record_is(("base", "mergeBase"))),
    (Review, "product"): Rule(needs=(record_holds(("product",), "product changed"),), nothing=record_is(("product",))),
    (Review, "labels"): Rule(nothing=labelled),
    (Review, "ready"): Rule(needs=(is_open("no ready"), approved_by), nothing=reads_ready),
    (Review, "head"): Rule(needs=(is_open("next round"), record_holds(SPAN, "head moved")), nothing=record_is(("head", "mergeBase"))),
    (Review, "remote"): Rule(needs=(record_holds(("remote",), "remote changed"),), nothing=record_is(("remote",))),
    # Rule 392: the comments of an issue or a project, with the rules of a review's threads: a new thread needs the
    # thing's file on main and makes the ref where it is absent, and the rest need their thread. Rules 603 to 605: one
    # thread of an issue that has a twin carries the mark of the mirrored thread, a thread on the whole issue that is
    # not resolved; it does not resolve, and takes a message only while the issue has a twin.
    (Comments, "comment"): Rule(needs=(on_main, free("thread", "thread"), mirrors), on_absent=True),
    (Comments, "reply"): Rule(needs=(has_thread, takes_message), on_absent=True),
    (Comments, "resolve"): Rule(needs=(has_thread, unmirrored, messages_held), nothing=in_state(True), on_absent=True),
    (Comments, "reopen"): Rule(needs=(has_thread, messages_held), nothing=in_state(False), on_absent=True),
    (Comments, "mirror"): Rule(needs=(has_thread, on_whole, unresolved, alone, twinned), nothing=marked, on_absent=True),
    # Rules 607 and 608: a comment that arrives is a message of the mirrored thread that holds the comment's address,
    # and opens that thread where the issue has none; an edit changes the body of a message, gives it the address of
    # its comment, or both, and needs its thread and its message alone.
    (Comments, "receive"): Rule(needs=(on_main, receives), nothing=arrived, on_absent=True),
    (Comments, "edit"): Rule(needs=(has_thread, message_held), nothing=unchanged, on_absent=True),
    # Rule 416: the pins, which a first pin makes: a pin and a star always land, an unpin and the removal of a star
    # too, each NOTHING where it is set or gone already; a pin of a view needs its name free and is NOTHING where a
    # view holds its page and query; a rename needs the view it was made over and its new name free, and is NOTHING
    # where a view holds its new name and none its old one. Made now, the writes of pins.py refuse what is not pinned.
    (Pins, "pin project"): Rule(nothing=project_pinned, on_absent=True),
    (Pins, "unpin project"): Rule(nothing=project_gone, on_absent=True),
    (Pins, "pin view"): Rule(needs=(name_free("view"),), nothing=view_held, on_absent=True),
    (Pins, "rename"): Rule(needs=(view_pinned, name_free("name", "view")), nothing=renamed_already, on_absent=True),
    (Pins, "unpin view"): Rule(nothing=view_gone, on_absent=True),
    (Pins, "star"): Rule(nothing=star_set, on_absent=True),
    (Pins, "unstar"): Rule(nothing=star_gone, on_absent=True),
}

# Rule 416: the kinds of a part on the pins ref whose row is of a project or of a view, by what its inputs name.
PINNED = ("pin", "unpin")


def row_of(part: Part) -> str:
    if part.kind in (NOTE, SPEC):
        return f"{part.kind} {part.inputs['action']}"
    if part.kind in PINNED:
        return f"{part.kind} {'view' if 'view' in part.inputs else 'project'}"
    return part.kind


def lands(part: Part, now: Review | Comments | Pins) -> Landing:
    """Rule 369: what the landing rule of the part's kind answers on the thing as it is where the part would apply.
    The same function judges a write when it is made, on the local ref, and a part in a replay, on the ref as the
    replay has built it so far. A part of no kind the log holds, as register, migrate or project, is refused, and so
    is a part whose rule needs the thing's ref on a thing whose ref does not exist, which no log holds."""
    rule = RULES.get((type(now), row_of(part)))
    if rule is None:
        raise ValueError(f"no landing rule for a part {row_of(part)} on {type(now).__name__}")
    if not now.exists and not rule.on_absent:
        raise ValueError(f"a part {row_of(part)} applies to no {type(now).__name__} whose ref does not exist")
    if rule.nothing is not None and rule.nothing(part, now):
        return Landing(NOTHING)
    for need in rule.needs:
        if (reason := need(part, now)) is not None:
            return Landing(HELD, reason)
    return rule.then(part, now) if rule.then is not None else Landing(LANDS)


def threaded(part: Part, now: Review, change: Callable[[Mapping[str, Any]], Mapping[str, Any]]) -> Review:
    """The review with the thread the part names changed, and with one mark more where the part carries one."""
    thread = thread_of(part, now)
    if thread is None:
        raise ValueError(f"the review has no thread {part.inputs['thread']}")
    return replace(now, threads={**now.threads, part.inputs["thread"]: change(thread)}, marks=now.marks + bool(part.inputs.get("mark")))


def opened(part: Part, now: Review) -> Review:
    thread = {"messages": 1, "resolved": False, "ids": [part.made["message"]], "applied": []}
    return replace(now, threads={**now.threads, part.made["thread"]: thread}, marks=now.marks + bool(part.inputs.get("mark")))


def replied(part: Part, now: Review) -> Review:
    return threaded(part, now, lambda thread: {**thread, "messages": thread["messages"] + 1, "ids": [*thread["ids"], part.made["message"]]})


def resolved(part: Part, now: Review) -> Review:
    return threaded(part, now, lambda thread: {**thread, "resolved": part.kind == "resolve"})


def suggested(part: Part, now: Review) -> Review:
    made = threaded(part, now, lambda thread: {**thread, "applied": [*thread["applied"], part.inputs["message"]]})
    return replace(made, edits={**made.edits, part.made["edit"]: "pending"}) if "edit" in part.made else made


def edited(part: Part, now: Review) -> Review:
    withdrawn = {edit: "withdrawn" for edit in part.inputs.get("replaces", ()) if now.edits.get(edit) == "pending"}
    return replace(now, edits={**now.edits, **withdrawn, part.made["edit"]: "pending"})


def withdrew(part: Part, now: Review) -> Review:
    return replace(now, edits={**now.edits, part.inputs["edit"]: "withdrawn"})


def redescribed(part: Part, now: Review) -> Review:
    return replace(now, description=part.inputs["text"])


# What each kind of write a Post all drafts leaves of the review once it landed.
DRAFTED: dict[str, Callable[[Part, Review], Review]] = {
    "thread": opened,
    "comment": opened,
    "reply": replied,
    "resolve": resolved,
    "reopen": resolved,
    "apply": suggested,
    "edit": edited,
    "withdraw": withdrew,
    "describe": redescribed,
}


def after(part: Part, now: Review) -> Review:
    """The review as a part that landed leaves it, for the kinds of write a Post all drafts, so that each draft is
    judged on what the drafts before it made."""
    if part.kind not in DRAFTED:
        raise ValueError(f"a Post all drafts no {part.kind}")
    return DRAFTED[part.kind](part, now)


def merged(result: tuple[str, int]) -> Landing:
    """Rule 371: what a description merged by lines answers, given what git merge-file made of it, the merged text
    and the number of its conflicts, its sides labelled WORDS["ours"] and WORDS["theirs"]: a clean merge lands with
    the merged text; one with conflicts is held back with the words of rule 370 and the merged text with git's
    markers, which it also gives as its text."""
    text, conflicts = result
    return Landing(LANDS, text=text) if conflicts == 0 else Landing(HELD, f"{said('conflict')}\n{text}", text)


def approval_request(review_open: bool, holds_code: bool, shown_is_recorded: bool, branch: Relation, *, name: str, head: str | None) -> str | None:
    """Rule 373: the words an approval of review name, whose recorded head is head, is refused with, None where it
    may be made: on an open review that has a recorded head, with that head in a clone of this machine, shown there,
    and the branch relation 1 or 3, where the clone's branch holds every commit its record of the remote branch
    holds. They are asked in that order, but the branch relation before the shown head: where the branch is behind
    or diverged and the shown head is another, the branch's words are given."""
    if not review_open:
        return said("not open", name=name)
    if head is None:
        return said("no head", name=name)
    if not holds_code:
        return said("no code", name=name, commit=head)
    if branch == BEHIND:
        return said("branch behind")
    if branch == DIVERGED:
        return said("branch diverged")
    if not shown_is_recorded:
        return said("other head")
    return None


def done_request(branch: Relation) -> str | None:
    """Rule 373, the coordinator's decision 2: the words a done is refused with in branch relations 2 and 4, None
    where it may be made. A done needs no code, so a machine with no clone asks with the recorded head against no
    record of the remote branch, which is ahead, rule 375."""
    return said("done behind") if branch == BEHIND else said("done diverged") if branch == DIVERGED else None


def ready_remote(
    given: RemoteBranch | str | None,
    recorded: RemoteBranch | str | None,
    upstream: RemoteBranch | str | None,
    holding: Sequence[str],
    *,
    name: str,
    branch: str,
    approved: str,
) -> ReadyRemote | str:
    """Rules 456 to 458 of the commands: the remote branch the ready signal of review name checks, for its branch and
    the approved commit, and whether the review records its remote first; or the words it is refused with. given is
    the remote -o names, its name alone where the clone has no such remote, None without -o; recorded is the remote
    the record names, its URL alone where no remote of the clone is that repository, None where it names none;
    upstream is the branch's upstream where it counts (rule 459), its URL alone where no remote of the clone is that
    repository, None elsewhere; holding names the remotes of the clone whose branch of the same name holds the
    approved commit. The first of the four that names a remote, or a URL no remote is, decides, and the remote branch
    it chooses must hold the approved commit; the record follows a remote it did not name."""
    if isinstance(given, str):
        return said("no remote", remote=given)
    if given is not None:
        chosen, record = given, not (isinstance(recorded, RemoteBranch) and (recorded.remote, recorded.branch) == (given.remote, given.branch))
    elif isinstance(recorded, str):
        return said("no recorded remote", name=name, url=recorded)
    elif recorded is not None:
        chosen, record = recorded, False
    elif isinstance(upstream, str):
        return said("no upstream remote", branch=branch, url=upstream)
    elif upstream is not None:
        chosen, record = upstream, True
    elif len(holding) == 1:
        chosen, record = RemoteBranch(holding[0], branch, True), True
    elif not holding:
        return said("pushed nowhere", branch=branch, commit=approved)
    else:
        places = [f"{remote}/{branch}" for remote in holding]
        return said("pushed twice", commit=approved, branch=branch, places=f"{', '.join(places[:-1])} and {places[-1]}")
    if not chosen.holds:
        push = branch if chosen.branch == branch else f"{branch}:{chosen.branch}"
        return said("not pushed", remote=chosen.remote, there=chosen.branch, commit=approved, push=push)
    return ReadyRemote(chosen.remote, chosen.branch, record)


def side_of(author: str, role: str | None, reviewers: Sequence[str]) -> str:
    """The side of a write: the one it recorded, or, for one written before writes recorded their side, the
    reviewer's when its author is among the names the review keeps for the reviewer, rule 46."""
    if role is not None:
        return role
    return common.REVIEWER if author in reviewers else common.AGENT


@dataclass(frozen=True)
class Approval:
    """The reviewer's latest Post all with the verdict approve in an open review: where its commit stands in the
    history, and where its verdict stands in the conversation."""

    post: int
    verdict: int


def approval_of(record: Mapping[str, Any], history: Sequence[Commit], conversation: Sequence[Mapping[str, Any]]) -> Approval | None:
    """The approval of an open review that its state is read from, rules 50 and 85, or None when it has none. Each
    Post all of the reviewer's is one commit named post that adds one verdict of theirs to the conversation, so their
    verdicts and those commits pair up in order; a history that other hands made so that they do not holds no
    approval."""
    if record["state"] != "open":
        return None
    reviewers = record["reviewers"]
    verdicts = [i for i, e in enumerate(conversation) if e["type"] == "verdict" and side_of(e["author"], e.get("role"), reviewers) == common.REVIEWER]
    posts = [i for i, c in enumerate(history) if c.action == "post" and c.side(reviewers) == common.REVIEWER]
    approvals = [n for n, i in enumerate(verdicts) if conversation[i]["verdict"] == "approve"]
    if len(verdicts) != len(posts) or not approvals:
        return None
    return Approval(posts[approvals[-1]], verdicts[approvals[-1]])


# The states of the review machine, rule 372: the four a review reads as, and two of an approval that stands while a
# value it saw is away, before and after the ready signal, which read as needs input until the value is back.
AWAY = "away"
AWAY_READY = "away-ready"
REVIEW_STATES = (NEEDS_INPUT, APPROVED, READY, AWAY, AWAY_READY, DONE)
READS = {AWAY: NEEDS_INPUT, AWAY_READY: NEEDS_INPUT}

# The triggers of the review machine, rule 372, each read from one commit of the history: a Post all of the
# reviewer's with the verdict approve and a recorded head; one that stands for no approval, as one with no recorded
# head or a history whose Post all commits and verdicts do not pair up; the values after the commit, the recorded
# head, the description and the base, are those the standing approval saw, or are not; a mark needs input after the
# standing approval's verdict; a ready of the author's side; the review is finished.
APPROVAL = "approval"
VOID = "void"
KEPT = "kept"
CHANGED = "changed"
MARK = "mark"
SIGNAL = "signal"
FINISH = "finish"
TRIGGERS = (APPROVAL, VOID, KEPT, CHANGED, MARK, SIGNAL, FINISH)

# Rule 372, the transitions of the review machine: for each state, the state each trigger leads to.
TRANSITIONS: dict[str, dict[str, str]] = {
    NEEDS_INPUT: {APPROVAL: APPROVED, VOID: NEEDS_INPUT, KEPT: NEEDS_INPUT, CHANGED: NEEDS_INPUT, MARK: NEEDS_INPUT, SIGNAL: NEEDS_INPUT, FINISH: DONE},
    APPROVED: {APPROVAL: APPROVED, VOID: NEEDS_INPUT, KEPT: APPROVED, CHANGED: AWAY, MARK: NEEDS_INPUT, SIGNAL: READY, FINISH: DONE},
    READY: {APPROVAL: APPROVED, VOID: NEEDS_INPUT, KEPT: READY, CHANGED: AWAY_READY, MARK: NEEDS_INPUT, SIGNAL: READY, FINISH: DONE},
    AWAY: {APPROVAL: APPROVED, VOID: NEEDS_INPUT, KEPT: APPROVED, CHANGED: AWAY, MARK: NEEDS_INPUT, SIGNAL: AWAY_READY, FINISH: DONE},
    AWAY_READY: {APPROVAL: APPROVED, VOID: NEEDS_INPUT, KEPT: READY, CHANGED: AWAY_READY, MARK: NEEDS_INPUT, SIGNAL: AWAY_READY, FINISH: DONE},
    DONE: {APPROVAL: DONE, VOID: DONE, KEPT: DONE, CHANGED: DONE, MARK: DONE, SIGNAL: DONE, FINISH: DONE},
}

# Every pair of a state and a trigger, so that the table is total: a pair it lacks stops the import.
MACHINE = {(state, trigger): TRANSITIONS[state][trigger] for state in REVIEW_STATES for trigger in TRIGGERS}


@dataclass(frozen=True)
class Seen:
    """What the review machine remembers beside its state: the values the standing approval saw, the recorded head,
    the description and the base."""

    head: str | None
    description: bytes | None
    base: str | None


@dataclass(frozen=True)
class Reading:
    """What review_state reads once of a review before it walks its history. Each Post all of the reviewer's is one
    commit named post that adds one verdict of theirs to the conversation, so the two pair up in order, rules 50 and
    85: verdicts holds the verdict of each such commit by its place in the history; marked holds the places of those
    whose verdict a mark needs input follows before the next verdict, since the conversation tells which verdict a
    mark follows and not which commit added it; unpaired says whether the commits and the verdicts fail to pair up,
    one of either left over, as only other hands make them; step is the place of the review's step to format 9, its
    newest migrate commit, None where it has none."""

    verdicts: Mapping[int, str]
    marked: frozenset[int]
    unpaired: bool
    step: int | None


def reading(record: Mapping[str, Any], history: Sequence[Commit], conversation: Sequence[Mapping[str, Any]]) -> Reading:
    reviewers = record["reviewers"]
    spoken = [i for i, e in enumerate(conversation) if e["type"] == "verdict" and side_of(e["author"], e.get("role"), reviewers) == common.REVIEWER]
    posts = [i for i, c in enumerate(history) if c.action == "post" and c.side(reviewers) == common.REVIEWER]
    marks = [i for i, e in enumerate(conversation) if e["type"] == NEEDS_INPUT]
    ends = [*spoken[1:], len(conversation)]
    verdicts = {post: conversation[verdict]["verdict"] for post, verdict in zip(posts, spoken, strict=False)}
    marked = frozenset(post for post, verdict, end in zip(posts, spoken, ends, strict=False) if any(verdict < mark < end for mark in marks))
    steps = [i for i, c in enumerate(history) if c.action == MIGRATE]
    return Reading(verdicts, marked, len(spoken) != len(posts), steps[-1] if steps else None)


def triggers(at: int, record: Mapping[str, Any], history: Sequence[Commit], held: Mapping[str, tuple[bytes | None, str | None]], read: Reading, seen: Seen | None) -> tuple[list[str], Seen | None]:
    """Rule 372: the triggers of the commit at its place in the history, in the order the machine takes them, and
    what the machine remembers after it. The values after a commit are its Head trailer and what held gives for it,
    and after the newest commit those of the record, which a commit made by hand may not name; a commit held lacks
    gives no trigger of the values. The step to format 9 writes the base anew, so a standing approval whose base is
    the one the step replaced takes the base it wrote, and one whose base had changed before the step ends there. The
    record of the newest commit alone says whether the review is finished."""
    commit, newest = history[at], at == len(history) - 1
    found: list[str] = []
    if read.verdicts.get(at) == "approve" and commit.head is None:
        found.append(VOID)
    elif read.verdicts.get(at) == "approve":
        description, base = held[commit.sha]
        seen = Seen(commit.head, description, base)
        found.append(APPROVAL)
    if seen is not None and at == read.step and seen.base == held[history[at - 1].sha][1]:
        seen = replace(seen, base=held[commit.sha][1])
    elif seen is not None and at == read.step:
        found.append(VOID)
    values = (record["head"], held[commit.sha][0], record["base"]) if newest else (commit.head, *held[commit.sha]) if commit.sha in held else None
    if seen is not None and values is not None:
        found.append(KEPT if values == (seen.head, seen.description, seen.base) else CHANGED)
    if at in read.marked:
        found.append(MARK)
    if commit.action == READY and commit.side(record["reviewers"]) == common.AGENT:
        found.append(SIGNAL)
    if newest and read.unpaired:
        found.append(VOID)
    if newest and record["state"] != "open":
        found.append(FINISH)
    return found, seen


def review_state(record: Mapping[str, Any], history: Sequence[Commit], conversation: Sequence[Mapping[str, Any]], held: Mapping[str, tuple[bytes | None, str | None]]) -> str:
    """Rule 372, the review machine: the state of a review, read from its own record and history alone, so that two
    instances that hold the same commits read the same state, by walking its history through TRANSITIONS from needs
    input, each commit by its triggers. So another recorded head, another description or base, or a mark after the
    approval's verdict ends an approval, a value changed and changed back ends nothing, a message without the mark
    ends nothing, and a finished review reads DONE. record is the review.json of the newest commit, whose head is the
    recorded head; conversation holds the conversation's events; held holds what commits hold, the description and
    the base, by id, at least the newest commit's and each approving Post all's, and, where an approval stands at the
    step to format 9, the step's and its parent's."""
    read = reading(record, history, conversation)
    state, seen = NEEDS_INPUT, None
    for at in range(len(history)):
        found, seen = triggers(at, record, history, held, read, seen)
        for trigger in found:
            state = MACHINE[state, trigger]
    return READS.get(state, state)
