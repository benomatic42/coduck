"""The tables of the landing rules, rules 369 to 371 and 373 to 375, which the tests of the model read with no
repository: for each kind of write of a review, a part and the review as it is where the part would apply, with
what its landing rule answers (`LANDINGS`); the sixteen combinations of the branch relation and the state relation
for an approval (`APPROVALS`) and for a done (`DONES`), each with what the request answers and, where the write is
made, what the replay answers on the review as the row gives it; the merges of a description (`MERGES`); the
refusals of the requests (`APPROVAL_REQUESTS`, `DONE_REQUESTS`); and a replay after a done (`AFTER_A_DONE`). For the
comments of an issue or a project, rules 392 and 603 to 608: a part and the comments as they are where it would apply,
with what its landing rule answers (`COMMENT_LANDINGS`), a replay on comments whose mirrored thread another
instance marked (`MIRRORED_ELSEWHERE`), and the replays on comments another instance changed in other ways
(`CHANGED_ELSEWHERE`). Data alone: a part, a review and the comments of a thing are the fields of `model.Part`,
`model.Review` and `model.Comments`, which the tests make of them."""

import hashlib
from typing import Any, NamedTuple

NAME = "1-coduck:instances"
# A review named before 1.5.0, the one kind whose product can change (rule 345).
OLD_NAME = "12-fix-the-parser"
PRODUCT = "1-coduck"
OTHER_PRODUCT = "2-pond"
HEAD = "3f1a" * 10
NEW_HEAD = "7c2e" * 10
MERGE_BASE = "9d04" * 10
NEW_MERGE_BASE = "6b81" * 10
APPROVING = "0f3c" * 8
LATER_POST = "5b17" * 8
THREAD = "1a2b3c4d"
OTHER_THREAD = "5e6f7a8b"
MESSAGE = "4d5e6f70"
OTHER_MESSAGE = "8a9b0c1d"
REPLY_MESSAGE = "0e1f2a3b"
THREAD_MESSAGE = "7f8e9d0c"
EDIT = "9c0d1e2f"
OTHER_EDIT = "3b4c5d6e"
NOTE = "6a7b8c9d"
SPEC = "2c3d4e5f"
# The fields of a run specification, as the page makes and changes them.
RUN = {"name": "the parser", "python": "3.12", "requirements": ["duckdb"]}
NEW_RUN = {"name": "the parser", "python": "3.13", "requirements": ["duckdb"]}
OTHER_RUN = {"name": "the parser", "python": "3.12", "requirements": ["duckdb", "pyarrow"]}
URL = "https://example.test/coduck.git"
OTHER_URL = "https://example.test/fork/coduck.git"
# A description; the same changed by this instance in its first line, by the remote in its last line, and the two
# merged; and changed by the remote in its first line too, which meets this instance's change in CONFLICT. The merged
# text and the conflict are what git merge-file 2.50.1 printed, with the labels of rule 371.
DESCRIPTION = "Read the record of a review from its ref.\nKeep the head it recorded.\nSay when the base is gone.\n"
NEW_DESCRIPTION = "Read the record of a review from its ref, once.\nKeep the head it recorded.\nSay when the base is gone.\n"
OTHER_DESCRIPTION = "Read the record of a review from its ref.\nKeep the head it recorded.\nSay when the base or the head is gone.\n"
MERGED_DESCRIPTION = "Read the record of a review from its ref, once.\nKeep the head it recorded.\nSay when the base or the head is gone.\n"
RIVAL_DESCRIPTION = "Read the record of a review from its ref at each turn.\nKeep the head it recorded.\nSay when the base is gone.\n"
CONFLICT = (
    "<<<<<<< this instance\n"
    "Read the record of a review from its ref, once.\n"
    "=======\n"
    "Read the record of a review from its ref at each turn.\n"
    ">>>>>>> the remote\n"
    "Keep the head it recorded.\n"
    "Say when the base is gone.\n"
)

LANDS = "lands"
NOTHING = "nothing"
MERGE = "merge"
HELD = "held"

# The words of each reason of rule 370, for the review NAME.
OPENED = f"review {NAME} exists: it was opened on another instance"
NO_NEW_THREAD = f"review {NAME} is done, and a done review takes no new thread"
NO_RESOLVE = f"review {NAME} is done, and a done review takes no resolve or reopen"
NO_EDIT = f"review {NAME} is done, and a done review takes no edit"
KEEPS_DESCRIPTION = f"review {NAME} is done, and a done review keeps its description"
NO_POST = f"review {NAME} is done, and a done review takes no Post all"
CHANGED_SINCE = f"review {NAME} changed since you read it (its description, its recorded head, its base or a mark needs input): read it again and approve again"
SUGGESTION_HELD = "the message of this suggestion is held back"
SPEC_CHANGED = "the run specification changed meanwhile"
BASE_CHANGED = f"the base or the recorded head of review {NAME} changed meanwhile; change the base again"
KEEPS_BASE = f"review {NAME} is done, and a done review keeps its base"
PRODUCT_CHANGED = f"the product of review {OLD_NAME} changed meanwhile"
APPROVAL_ENDED = f"the approval of review {NAME} ended: it needs input again"
NO_READY = f"review {NAME} is done, and a done review takes no ready signal"
HEAD_MOVED = f"the recorded head of review {NAME} moved meanwhile, on another machine: the code diverged; reconcile the branch and write again"
HEAD_AFTER_DONE = f"review {NAME} is done: commits after a done belong to the branch's next round"
REMOTE_CHANGED = f"the remote of review {NAME} changed meanwhile"
BOTH_SIDES = "the description changed on both sides in the same lines:"


def thread_held(thread_id: str) -> str:
    return f"thread {thread_id} is held back with the entry that opened it"


def taken(thread_id: str) -> str:
    """Rule 358."""
    return f"thread {thread_id} is taken"


def came_in(thread_id: str) -> str:
    return f"a message came in on thread {thread_id}; read it and resolve it again"


def replaced(edit: str) -> str:
    return f"edit {edit} was taken in or withdrawn meanwhile"


def taken_in(edit: str) -> str:
    return f"edit {edit} was taken in meanwhile"


def edit_held(edit: str) -> str:
    """An edit the review does not hold, as one whose entry was held back."""
    return f"edit {edit} is held back with the entry that made it"


def withdrawn(edit: str) -> str:
    return f"edit {edit} was withdrawn on another instance; undo its change in the worktree if the withdrawal stands"


def not_marked_taken(edit: str) -> str:
    return f"review {NAME} is done, so edit {edit} was not marked taken"


def note_changed(note: str) -> str:
    return f"note {note} changed meanwhile"


# The words of the requests, rule 373.
BEHIND_WORDS = "the remote branch holds commits this clone's branch lacks: fetch the branch and read them before you approve"
DIVERGED_WORDS = "this clone's branch and the remote branch diverged: reconcile the branch first"
OTHER_HEAD_WORDS = "the branch here is at another commit than the review recorded; the author's next write records it"
DONE_NO_APPROVAL = f"review {NAME} is done, and a done review takes no approval"
NO_CODE = f"this machine holds no clone with the recorded head {HEAD} of review {NAME}, so it cannot show the code to approve"
NO_HEAD = f"review {NAME} has no recorded head yet; the author's next write, or Record this head, records it"
DONE_BEHIND_WORDS = "the remote branch holds commits this clone's branch lacks: fetch the branch before you mark the review done"
DONE_DIVERGED_WORDS = "this clone's branch and the remote branch diverged: reconcile the branch before you mark the review done"
LOAD_AGAIN = "this page was loaded before this version of CoDuck and does not send what you saw; load the page again and approve again"


class Naming:
    """A reason whose parts the design gives without saying how they are joined: its words must hold each of these."""

    def __init__(self, *things: str) -> None:
        self.things = things

    def __repr__(self) -> str:
        return f"Naming{self.things!r}"


def blob(text: str) -> str:
    """The id git gives a text as a blob, by which a Post all names the description the page showed."""
    data = text.encode()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def thread(messages: tuple = (), resolved: bool = False, applied: tuple = ()) -> dict:
    """A thread as it is: its messages by their ids (a message of before by its place), whether it is resolved, and
    the messages whose suggestion was applied."""
    return {"messages": len(messages), "ids": list(messages), "resolved": resolved, "applied": list(applied)}


def review(
    *,
    name: str = NAME,
    exists: bool = True,
    state: str = "open",
    head: str | None = HEAD,
    merge_base: str | None = MERGE_BASE,
    base: str = "main",
    remote: dict | None = None,
    product: str = PRODUCT,
    labels: tuple[str, ...] = (),
    description: str = DESCRIPTION,
    threads: dict | None = None,
    edits: dict | None = None,
    notes: dict | None = None,
    specs: dict | None = None,
    marks: int = 0,
    status: str | None = "needs-input",
    approval: str | None = None,
) -> dict:
    """The fields of a review as it is where a part would apply, rule 369: its name, whether its ref exists, its
    record, its description and the id git gives its text, its threads, the state of each edit, the text of each note
    and the fields of each run specification, the number of marks needs input in its conversation, what it reads
    (needs-input, approved or ready, None when finished) and the action id of the Post all it reads approved by."""
    record = {"state": state, "head": head, "mergeBase": merge_base, "base": base, "remote": remote, "product": product, "labels": list(labels)}
    return {
        "name": name,
        "exists": exists,
        "record": record,
        "description": description,
        "blob": blob(description),
        "threads": threads or {},
        "edits": edits or {},
        "notes": notes or {},
        "specs": specs or {},
        "marks": marks,
        "status": status if state == "open" else None,
        "approval": approval,
    }


def part(kind: str, inputs: dict | None = None, over: dict | None = None, made: dict | None = None) -> dict:
    """The fields of a part of an entry of the log, rule 380: the kind of its write, its inputs, what it was made over
    and what it made."""
    return {"kind": kind, "inputs": inputs or {}, "over": over or {}, "made": made or {}}


DONE: dict[str, Any] = {"state": "done", "status": None}
TWO = (MESSAGE, OTHER_MESSAGE)
OPEN_THREAD = {THREAD: thread(TWO)}
RESOLVED_THREAD = {THREAD: thread(TWO, resolved=True)}
# A reply the remote brought, which ends no approval and changes no done.
REPLIED = {THREAD: thread((*TWO, REPLY_MESSAGE))}
PENDING_NOTE = {NOTE: "Measured on the page."}


def showed(head: str = HEAD, description: str = DESCRIPTION, base: str = "main", marks: int = 0) -> dict:
    """What the page showed and an approval sends as `showed`, rule 370: the description by its blob id, the recorded
    head, the base and the number of marks needs input."""
    return {"description": blob(description), "head": head, "base": base, "marks": marks}


def approval(drafts: tuple = (), **shown) -> dict:
    """A Post all with the verdict approve, made over what each draft was made over and what the page showed."""
    return part("post", {"verdict": "approve", "drafts": list(drafts)}, {"showed": showed(**shown)})


def comment_post(drafts: tuple = ()) -> dict:
    return part("post", {"verdict": "comment", "drafts": list(drafts)})


def reply(thread_id: str = THREAD, mark: bool = False, message: str = REPLY_MESSAGE) -> dict:
    """A reply, which holds the id of the message it makes (rule 358)."""
    return part("reply", {"thread": thread_id, "body": "Fixed.", "mark": mark}, made={"message": message})


def new_thread(thread_id: str = THREAD, mark: bool = False, message: str = THREAD_MESSAGE) -> dict:
    """A new thread, which holds its id and the id of its first message (rule 358)."""
    return part("thread", {"body": "Why one line?", "mark": mark}, made={"thread": thread_id, "message": message})


def resolve(kind: str = "resolve", messages: int = 2) -> dict:
    return part(kind, {"thread": THREAD}, {"messages": messages})


def apply(message: str | int = OTHER_MESSAGE, thread_id: str = THREAD) -> dict:
    return part("apply", {"thread": thread_id, "message": message}, made={"edit": EDIT})


def edit(replaces: tuple = ()) -> dict:
    return part("edit", {"path": "src/coduck/model.py", "replaces": list(replaces)}, made={"edit": EDIT})


def describe() -> dict:
    return part("describe", {"text": NEW_DESCRIPTION}, {"text": DESCRIPTION})


def change_base(base: str = "release/1.5") -> dict:
    return part("base", {"base": base, "mergeBase": NEW_MERGE_BASE}, {"base": "main", "head": HEAD, "mergeBase": MERGE_BASE})


def record_head(head: str = NEW_HEAD) -> dict:
    return part("head", {"head": head, "mergeBase": NEW_MERGE_BASE}, {"head": HEAD, "mergeBase": MERGE_BASE, "base": "main"})


class LandingCase(NamedTuple):
    name: str
    part: dict
    now: dict
    verdict: str
    reason: str | Naming | None = None


def case(title: str, made: dict, verdict: str, reason: str | Naming | None = None, /, **now) -> LandingCase:
    return LandingCase(title, made, review(**now), verdict, reason)


# Rule 370, one or more cases for each row of review writes: one that lands, one held with each of the row's
# reasons, and one that answers NOTHING where the row has that; rule 369, NOTHING before anything else where the
# value a part sets is there already, on an open or a finished review alike. The rows of main, of the comments refs
# and of the pins ref are rules 391, 392 and 416; register, migrate and project make no entry.
LANDINGS = [
    # open
    case("an open of a review that does not exist lands", part("open"), LANDS, exists=False),
    case("an open of a review opened on another instance is held", part("open"), HELD, OPENED),
    # thread
    case("a thread on an open review lands", new_thread(), LANDS),
    case("a thread on a done review is held", new_thread(), HELD, NO_NEW_THREAD, **DONE),
    case("a thread whose id the review holds is held", new_thread(), HELD, taken(THREAD), threads={THREAD: thread((MESSAGE,))}),
    # reply
    case("a reply on an open review lands", reply(), LANDS, threads=OPEN_THREAD),
    case("a reply on a done review lands", reply(), LANDS, threads=OPEN_THREAD, **DONE),
    case("a reply to a resolved thread lands", reply(), LANDS, threads=RESOLVED_THREAD),
    case("a reply to a thread the review lacks is held", reply(), HELD, thread_held(THREAD), threads={OTHER_THREAD: thread((MESSAGE,))}),
    # reply or thread with the mark needs input
    case("a reply with the mark on an open review lands", reply(mark=True), LANDS, threads=OPEN_THREAD),
    case("a thread with the mark on an open review lands", new_thread(mark=True), LANDS),
    case("a reply with the mark on a done review lands", reply(mark=True), LANDS, threads=OPEN_THREAD, **DONE),
    case("a thread with the mark on a done review is held as a thread is", new_thread(mark=True), HELD, NO_NEW_THREAD, **DONE),
    case("a reply with the mark to a thread the review lacks is held as a reply is", reply(mark=True), HELD, thread_held(THREAD), **DONE),
    # resolve, reopen
    case("a resolve over the messages the thread holds lands", resolve(), LANDS, threads=OPEN_THREAD),
    case("a reopen over the messages the thread holds lands", resolve("reopen"), LANDS, threads=RESOLVED_THREAD),
    case("a resolve that missed a message is held", resolve(), HELD, came_in(THREAD), threads=REPLIED),
    case("a reopen that missed a message is held", resolve("reopen"), HELD, came_in(THREAD), threads={THREAD: thread(REPLIED[THREAD]["ids"], resolved=True)}),
    case("a resolve on a done review is held", resolve(), HELD, NO_RESOLVE, threads=OPEN_THREAD, **DONE),
    case("a reopen on a done review is held", resolve("reopen"), HELD, NO_RESOLVE, threads=RESOLVED_THREAD, **DONE),
    case("a resolve of a resolved thread is nothing", resolve(), NOTHING, threads=RESOLVED_THREAD),
    case("a reopen of an open thread is nothing", resolve("reopen"), NOTHING, threads=OPEN_THREAD),
    case("a resolve of a resolved thread on a done review is nothing", resolve(), NOTHING, threads=RESOLVED_THREAD, **DONE),
    case("a resolve of a thread resolved meanwhile after a message came in is nothing", resolve(), NOTHING, threads={THREAD: thread(REPLIED[THREAD]["ids"], resolved=True)}),
    # apply
    case("an apply of a suggestion not applied lands", apply(), LANDS, threads=OPEN_THREAD),
    case("an apply of a suggestion applied already is nothing", apply(), NOTHING, threads={THREAD: thread(TWO, applied=(OTHER_MESSAGE,))}),
    case("an apply of a suggestion applied already on a done review is nothing", apply(), NOTHING, threads={THREAD: thread(TWO, applied=(OTHER_MESSAGE,))}, **DONE),
    case("an apply on a done review is held", apply(), HELD, NO_EDIT, threads=OPEN_THREAD, **DONE),
    case("an apply of a message the thread lacks is held", apply(), HELD, SUGGESTION_HELD, threads={THREAD: thread((MESSAGE,))}),
    case("an apply names its message by its id, not its place", apply(MESSAGE), LANDS, threads={THREAD: thread(TWO, applied=(OTHER_MESSAGE,))}),
    case("an apply of a message of before names it by its place", apply(1), LANDS, threads={THREAD: thread((0, 1))}),
    # edit
    case("an edit that replaces nothing lands", edit(), LANDS),
    case("an edit that replaces a pending edit lands", edit((OTHER_EDIT,)), LANDS, edits={OTHER_EDIT: "pending"}),
    case("an edit that replaces an edit taken in meanwhile is held", edit((OTHER_EDIT,)), HELD, replaced(OTHER_EDIT), edits={OTHER_EDIT: "taken"}),
    case("an edit that replaces an edit withdrawn meanwhile is held", edit((OTHER_EDIT,)), HELD, replaced(OTHER_EDIT), edits={OTHER_EDIT: "withdrawn"}),
    case("an edit on a done review is held", edit(), HELD, NO_EDIT, **DONE),
    case("an edit that replaces an edit the review does not hold is held", edit((OTHER_EDIT,)), HELD, edit_held(OTHER_EDIT)),
    # withdraw
    case("a withdrawal of a pending edit lands", part("withdraw", {"edit": EDIT}), LANDS, edits={EDIT: "pending"}),
    case("a withdrawal of an edit withdrawn already is nothing", part("withdraw", {"edit": EDIT}), NOTHING, edits={EDIT: "withdrawn"}),
    case("a withdrawal of an edit withdrawn already on a done review is nothing", part("withdraw", {"edit": EDIT}), NOTHING, edits={EDIT: "withdrawn"}, **DONE),
    case("a withdrawal of an edit taken in meanwhile is held", part("withdraw", {"edit": EDIT}), HELD, taken_in(EDIT), edits={EDIT: "taken"}),
    case("a withdrawal on a done review is held", part("withdraw", {"edit": EDIT}), HELD, NO_EDIT, edits={EDIT: "pending"}, **DONE),
    case("a withdrawal of an edit the review does not hold is held", part("withdraw", {"edit": EDIT}), HELD, edit_held(EDIT)),
    # describe
    case("a describe over the description now lands", describe(), LANDS),
    case("a describe over another description merges", describe(), MERGE, description=OTHER_DESCRIPTION),
    case("a describe on a done review is held", describe(), HELD, KEEPS_DESCRIPTION, **DONE),
    case("a describe whose text is the description is nothing", describe(), NOTHING, description=NEW_DESCRIPTION),
    case("a describe whose text is the description of a done review is nothing", describe(), NOTHING, description=NEW_DESCRIPTION, **DONE),
    # post
    case("a Post all with the verdict comment lands", comment_post((reply(),)), LANDS, threads=OPEN_THREAD),
    case("a Post all whose drafts land on what the drafts before them made lands", comment_post((new_thread(OTHER_THREAD), reply(OTHER_THREAD))), LANDS),
    case("an approval over what the page showed lands", approval(), LANDS),
    case("an approval over another recorded head is held", approval(), HELD, CHANGED_SINCE, head=NEW_HEAD),
    case("an approval over another description is held", approval(), HELD, CHANGED_SINCE, description=OTHER_DESCRIPTION),
    case("an approval over another base is held", approval(), HELD, CHANGED_SINCE, base="release/1.5"),
    case("an approval that missed a mark needs input is held", approval(), HELD, CHANGED_SINCE, marks=1),
    case("an approval on a done review is held", approval(), HELD, NO_POST, **DONE),
    case("an approval that sends nothing of what the page showed is held", part("post", {"verdict": "approve", "drafts": []}), HELD, LOAD_AGAIN),
    *[
        case(f"an approval that sends what the page showed but its {left} is held", part("post", {"verdict": "approve", "drafts": []}, {"showed": {key: value for key, value in showed().items() if key != left}}), HELD, LOAD_AGAIN)
        for left in ("description", "head", "base", "marks")
    ],
    case("a Post all whose draft applies a suggestion of the thread a draft before it opened lands", comment_post((new_thread(OTHER_THREAD), apply(THREAD_MESSAGE, OTHER_THREAD))), LANDS),
    case("a Post all whose draft applies a suggestion of a reply a draft before it made lands", comment_post((new_thread(OTHER_THREAD), reply(OTHER_THREAD), apply(REPLY_MESSAGE, OTHER_THREAD))), LANDS),
    case("a Post all on a done review is held", comment_post((reply(),)), HELD, NO_POST, threads=OPEN_THREAD, **DONE),
    case("a Post all with a draft that does not land is held as a whole with its words", comment_post((resolve(),)), HELD, came_in(THREAD), threads=REPLIED),
    case("an approval over another head with a draft that does not land is held with the words of both", approval((resolve(),)), HELD, Naming(came_in(THREAD), CHANGED_SINCE), head=NEW_HEAD, threads=REPLIED),
    # note
    case("a note added to an open review lands", part("note", {"action": "add", "text": "Measured on the page."}, made={"note": NOTE}), LANDS),
    case("a note added to a done review lands", part("note", {"action": "add", "text": "Measured on the page."}, made={"note": NOTE}), LANDS, **DONE),
    case("a note changed over the text it holds lands", part("note", {"action": "change", "note": NOTE, "text": "Measured twice."}, {"text": "Measured once."}), LANDS, notes={NOTE: "Measured once."}),
    case("a note of a done review changed over the text it holds lands", part("note", {"action": "change", "note": NOTE, "text": "Measured twice."}, {"text": "Measured once."}), LANDS, notes={NOTE: "Measured once."}, **DONE),
    case("a note changed over a text it no longer holds is held", part("note", {"action": "change", "note": NOTE, "text": "Measured twice."}, {"text": "Measured once."}), HELD, note_changed(NOTE), notes={NOTE: "Measured three times."}),
    case("a note changed already as the change leaves it is nothing", part("note", {"action": "change", "note": NOTE, "text": "Measured twice."}, {"text": "Measured once."}), NOTHING, notes={NOTE: "Measured twice."}),
    case("a note removed lands", part("note", {"action": "remove", "note": NOTE}), LANDS, notes={NOTE: "Measured once."}),
    case("a note removed already is nothing", part("note", {"action": "remove", "note": NOTE}), NOTHING),
    # spec
    case("a run specification added lands", part("spec", {"action": "add", "text": RUN}, made={"spec": SPEC}), LANDS),
    case("a run specification added to a done review lands", part("spec", {"action": "add", "text": RUN}, made={"spec": SPEC}), LANDS, **DONE),
    case("a run specification changed over the fields it holds lands", part("spec", {"action": "change", "spec": SPEC, "text": NEW_RUN}, {"text": RUN}), LANDS, specs={SPEC: RUN}),
    case("a run specification changed over fields it no longer holds is held", part("spec", {"action": "change", "spec": SPEC, "text": NEW_RUN}, {"text": RUN}), HELD, SPEC_CHANGED, specs={SPEC: OTHER_RUN}),
    case("a run specification already as the change leaves it is nothing", part("spec", {"action": "change", "spec": SPEC, "text": NEW_RUN}, {"text": RUN}), NOTHING, specs={SPEC: NEW_RUN}),
    case("a run specification removed lands", part("spec", {"action": "remove", "spec": SPEC}), LANDS, specs={SPEC: RUN}),
    case("a run specification removed from a done review lands", part("spec", {"action": "remove", "spec": SPEC}), LANDS, specs={SPEC: RUN}, **DONE),
    case("a run specification removed already is nothing", part("spec", {"action": "remove", "spec": SPEC}), NOTHING),
    # done
    case("a done on an open review lands", part("done"), LANDS),
    case("a done on a done review is nothing", part("done"), NOTHING, **DONE),
    # pull
    case("a pull of a pending edit lands", part("pull", {"edit": EDIT}), LANDS, edits={EDIT: "pending"}),
    case("a pull of an edit taken already is nothing", part("pull", {"edit": EDIT}), NOTHING, edits={EDIT: "taken"}),
    case("a pull of an edit taken already on a done review is nothing", part("pull", {"edit": EDIT}), NOTHING, edits={EDIT: "taken"}, **DONE),
    case("a pull of an edit withdrawn on another instance is held", part("pull", {"edit": EDIT}), HELD, withdrawn(EDIT), edits={EDIT: "withdrawn"}),
    case("a pull on a done review is held", part("pull", {"edit": EDIT}), HELD, not_marked_taken(EDIT), edits={EDIT: "pending"}, **DONE),
    case("a pull of an edit the review does not hold is held", part("pull", {"edit": EDIT}), HELD, edit_held(EDIT)),
    # base
    case("a change of base over the span and the base now lands", change_base(), LANDS),
    case("a change of base over a base changed meanwhile is held", change_base(), HELD, BASE_CHANGED, base="release/1.4"),
    case("a change of base over a head recorded meanwhile is held", change_base(), HELD, BASE_CHANGED, head=NEW_HEAD),
    case("a change of base on a done review is held", change_base(), HELD, KEEPS_BASE, **DONE),
    case("a change to the base and merge base set already is nothing", change_base(), NOTHING, base="release/1.5", merge_base=NEW_MERGE_BASE),
    case("a change to the base and merge base set already on a done review is nothing", change_base(), NOTHING, base="release/1.5", merge_base=NEW_MERGE_BASE, **DONE),
    # product
    case("a change of product over the product now lands", part("product", {"product": OTHER_PRODUCT}, {"product": PRODUCT}), LANDS, name=OLD_NAME),
    case("a change of product over a product changed meanwhile is held", part("product", {"product": OTHER_PRODUCT}, {"product": PRODUCT}), HELD, PRODUCT_CHANGED, name=OLD_NAME, product="3-reeds"),
    case("a change to the product set already is nothing", part("product", {"product": OTHER_PRODUCT}, {"product": PRODUCT}), NOTHING, name=OLD_NAME, product=OTHER_PRODUCT),
    # labels
    case("a label added lands", part("labels", {"added": ["slow"], "removed": []}), LANDS),
    case("a label taken out lands", part("labels", {"added": [], "removed": ["slow"]}), LANDS, labels=("slow",)),
    case("labels on a done review land", part("labels", {"added": ["slow"], "removed": []}), LANDS, **DONE),
    case("a label added already is nothing", part("labels", {"added": ["slow"], "removed": []}), NOTHING, labels=("slow",)),
    case("a label taken out already is nothing", part("labels", {"added": [], "removed": ["slow"]}), NOTHING),
    case("labels of which one changes land", part("labels", {"added": ["slow", "page"], "removed": ["flaky"]}), LANDS, labels=("slow",)),
    # ready
    case("a ready over the approval the review reads lands", part("ready", over={"approval": APPROVING}), LANDS, status="approved", approval=APPROVING),
    case("a ready on a review that reads ready is nothing", part("ready", over={"approval": APPROVING}), NOTHING, status="ready", approval=APPROVING),
    case("a ready whose approval ended is held", part("ready", over={"approval": APPROVING}), HELD, APPROVAL_ENDED),
    case("a ready over an approval a later Post all replaced is held", part("ready", over={"approval": APPROVING}), HELD, APPROVAL_ENDED, status="approved", approval=LATER_POST),
    case("a ready on a done review is held", part("ready", over={"approval": APPROVING}), HELD, NO_READY, approval=APPROVING, **DONE),
    # head
    case("a head over the span and the base now lands", record_head(), LANDS),
    case("a head on a review with no recorded head lands", part("head", {"head": NEW_HEAD, "mergeBase": NEW_MERGE_BASE}, {"head": None, "mergeBase": None, "base": "main"}), LANDS, head=None, merge_base=None),
    case("a head over a head recorded meanwhile is held", record_head(), HELD, HEAD_MOVED, head="8e5b" * 10),
    case("a head over a base changed meanwhile is held", record_head(), HELD, HEAD_MOVED, base="release/1.5"),
    case("a head on a done review is held", record_head(), HELD, HEAD_AFTER_DONE, **DONE),
    case("a head and merge base recorded already are nothing", record_head(), NOTHING, head=NEW_HEAD, merge_base=NEW_MERGE_BASE),
    case("a head and merge base recorded already on a done review are nothing", record_head(), NOTHING, head=NEW_HEAD, merge_base=NEW_MERGE_BASE, **DONE),
    # remote
    case("a remote over none lands", part("remote", {"remote": {"url": URL, "branch": "instances"}}, {"remote": None}), LANDS),
    case("a remote over the remote the record names lands", part("remote", {"remote": {"url": OTHER_URL, "branch": "instances"}}, {"remote": {"url": URL, "branch": "instances"}}), LANDS, remote={"url": URL, "branch": "instances"}),
    case("a remote over a remote changed meanwhile is held", part("remote", {"remote": {"url": URL, "branch": "instances"}}, {"remote": None}), HELD, REMOTE_CHANGED, remote={"url": OTHER_URL, "branch": "instances"}),
    case("a remote set already is nothing", part("remote", {"remote": {"url": URL, "branch": "instances"}}, {"remote": None}), NOTHING, remote={"url": URL, "branch": "instances"}),
]


class Combination(NamedTuple):
    """One of the sixteen combinations of rules 374 and 375: the branch relation, 1 to 4, and the state relation, A
    to D; the words the request is refused with, None where the write is made; and where it is made, the write, the
    review as the replay has built it when it judges the write (as the write was made on it, for A and C), and what
    its landing rule answers there."""

    name: str
    branch: int
    state: str
    refusal: str | None
    part: dict | None = None
    now: dict | None = None
    verdict: str | None = None
    reason: str | Naming | None = None


def refused(branch: int, state: str, words: dict[int, str]) -> Combination:
    return Combination(f"{branch} {state}: refused", branch, state, words[branch])


APPROVAL_REFUSALS = {2: BEHIND_WORDS, 4: DIVERGED_WORDS}
DONE_REFUSALS = {2: DONE_BEHIND_WORDS, 4: DONE_DIVERGED_WORDS}

# Rule 374: an approval is made only in branch relations 1 and 3; made, it lands unless the remote brought another
# recorded head, description, base, a mark needs input or a done.
APPROVALS = [
    Combination("1 A: lands on the review it was made on", 1, "A", None, approval(), review(), LANDS),
    Combination("1 C: lands after a note still pending", 1, "C", None, approval(), review(notes=PENDING_NOTE), LANDS),
    Combination("3 A: lands on the review it was made on", 3, "A", None, approval(), review(), LANDS),
    Combination("3 C: lands after a note still pending", 3, "C", None, approval(), review(notes=PENDING_NOTE), LANDS),
    refused(2, "A", APPROVAL_REFUSALS),
    refused(2, "C", APPROVAL_REFUSALS),
    refused(4, "A", APPROVAL_REFUSALS),
    refused(4, "C", APPROVAL_REFUSALS),
    Combination("1 B: the remote brought a reply, it lands", 1, "B", None, approval(), review(threads=REPLIED), LANDS),
    Combination("1 B: the remote brought a note alone, it lands", 1, "B", None, approval(), review(notes=PENDING_NOTE), LANDS),
    Combination("1 B: the remote recorded another head, it is held", 1, "B", None, approval(), review(head=NEW_HEAD), HELD, CHANGED_SINCE),
    Combination("1 B: the remote changed the description, it is held", 1, "B", None, approval(), review(description=OTHER_DESCRIPTION), HELD, CHANGED_SINCE),
    Combination("1 B: the remote changed the base, it is held", 1, "B", None, approval(), review(base="release/1.5"), HELD, CHANGED_SINCE),
    Combination("1 B: the remote brought a mark needs input, it is held", 1, "B", None, approval(), review(marks=1), HELD, CHANGED_SINCE),
    Combination("1 B: the remote recorded a done, it is held", 1, "B", None, approval(), review(**DONE), HELD, NO_POST),
    Combination("3 B: the remote brought a reply, it lands", 3, "B", None, approval(), review(threads=REPLIED), LANDS),
    Combination("3 B: the remote recorded another head, it is held", 3, "B", None, approval(), review(head=NEW_HEAD), HELD, CHANGED_SINCE),
    Combination("3 B: the remote recorded a done, it is held", 3, "B", None, approval(), review(**DONE), HELD, NO_POST),
    refused(2, "B", APPROVAL_REFUSALS),
    refused(4, "B", APPROVAL_REFUSALS),
    Combination("1 D: a note pending and a reply from the remote, it lands", 1, "D", None, approval(), review(notes=PENDING_NOTE, threads=REPLIED), LANDS),
    Combination(
        "1 D: a describe pending is merged with the remote's, which holds back the approval of the text it showed",
        1,
        "D",
        None,
        approval(description=NEW_DESCRIPTION),
        review(description=MERGED_DESCRIPTION),
        HELD,
        CHANGED_SINCE,
    ),
    Combination("3 D: a note pending and a note alone from the remote, it lands", 3, "D", None, approval(), review(notes={**PENDING_NOTE, "1f2e3d4c": "Measured again."}), LANDS),
    Combination("3 D: the remote brought a mark needs input, it is held", 3, "D", None, approval(), review(notes=PENDING_NOTE, marks=1), HELD, CHANGED_SINCE),
    Combination("3 D: the remote recorded a done, it is held", 3, "D", None, approval(), review(notes=PENDING_NOTE, **DONE), HELD, NO_POST),
    refused(2, "D", APPROVAL_REFUSALS),
    refused(4, "D", APPROVAL_REFUSALS),
]

# Rule 375: a done as the approval, but made over the review being open alone, so that what the remote brought
# holds it back only where the remote recorded a done, which makes it NOTHING; refused in words of its own.
DONES = [
    Combination("1 A: lands", 1, "A", None, part("done"), review(), LANDS),
    Combination("1 C: lands after a note still pending", 1, "C", None, part("done"), review(notes=PENDING_NOTE), LANDS),
    Combination("3 A: lands", 3, "A", None, part("done"), review(), LANDS),
    Combination("3 C: lands after a note still pending", 3, "C", None, part("done"), review(notes=PENDING_NOTE), LANDS),
    refused(2, "A", DONE_REFUSALS),
    refused(2, "C", DONE_REFUSALS),
    refused(4, "A", DONE_REFUSALS),
    refused(4, "C", DONE_REFUSALS),
    Combination("1 B: the remote recorded another head, it lands", 1, "B", None, part("done"), review(head=NEW_HEAD), LANDS),
    Combination("1 B: the remote recorded a done, one done", 1, "B", None, part("done"), review(**DONE), NOTHING),
    Combination("3 B: the remote brought a mark needs input, it lands", 3, "B", None, part("done"), review(marks=1), LANDS),
    Combination("3 B: the remote recorded a done, one done", 3, "B", None, part("done"), review(**DONE), NOTHING),
    refused(2, "B", DONE_REFUSALS),
    refused(4, "B", DONE_REFUSALS),
    Combination("1 D: the remote changed the description, it lands", 1, "D", None, part("done"), review(notes=PENDING_NOTE, description=OTHER_DESCRIPTION), LANDS),
    Combination("1 D: the remote recorded a done, one done", 1, "D", None, part("done"), review(notes=PENDING_NOTE, **DONE), NOTHING),
    Combination("3 D: the remote changed the base, it lands", 3, "D", None, part("done"), review(notes=PENDING_NOTE, base="release/1.5"), LANDS),
    Combination("3 D: the remote recorded a done, one done", 3, "D", None, part("done"), review(notes=PENDING_NOTE, **DONE), NOTHING),
    refused(2, "D", DONE_REFUSALS),
    refused(4, "D", DONE_REFUSALS),
]


class Merge(NamedTuple):
    """Rule 371: a describe whose text it was made over is not the description now, merged by lines with that text
    as the base, this entry's text one side and the description now the other; what git merge-file gives with its
    conflicts counted; and what the merge answers: its reason where a conflict is held, and its text, which a clean
    merge lands with and a conflict gives as the `conflict` of a refusal."""

    name: str
    base: str
    ours: str
    theirs: str
    merged: str
    conflicts: int
    verdict: str
    text: str | None
    reason: str | Naming | None


MERGES = [
    Merge("changed on both sides in other lines, it lands merged", DESCRIPTION, NEW_DESCRIPTION, OTHER_DESCRIPTION, MERGED_DESCRIPTION, 0, LANDS, MERGED_DESCRIPTION, None),
    Merge("changed on both sides in the same lines, it is held with git's markers", DESCRIPTION, NEW_DESCRIPTION, RIVAL_DESCRIPTION, CONFLICT, 1, HELD, CONFLICT, Naming(BOTH_SIDES, CONFLICT)),
]


class Request(NamedTuple):
    """A request of rule 373 and the words it is refused with, None where the action is made."""

    name: str
    asked: tuple
    refusal: str | None


# review_open, holds_code, shown_is_recorded, the branch relation by its number, and the recorded head.
APPROVAL_REQUESTS = [
    Request("the branches are the same", (True, True, True, 1, HEAD), None),
    Request("the branch is ahead of the remote branch", (True, True, True, 3, HEAD), None),
    Request("the branch is behind the remote branch", (True, True, True, 2, HEAD), BEHIND_WORDS),
    Request("the branch and the remote branch diverged", (True, True, True, 4, HEAD), DIVERGED_WORDS),
    Request("the branch here is at another head than the recorded one", (True, True, False, 1, HEAD), OTHER_HEAD_WORDS),
    Request("the branch here is at another head and ahead", (True, True, False, 3, HEAD), OTHER_HEAD_WORDS),
    Request("another head and a branch behind say what the branch needs", (True, True, False, 2, HEAD), BEHIND_WORDS),
    Request("another head and a branch that diverged say what the branch needs", (True, True, False, 4, HEAD), DIVERGED_WORDS),
    Request("the review is done", (False, True, True, 1, HEAD), DONE_NO_APPROVAL),
    Request("no clone of this machine holds the recorded head", (True, False, False, 3, HEAD), NO_CODE),
    Request("the review has no recorded head", (True, False, False, 3, None), NO_HEAD),
]

# The branch relation by its number, None for a machine with no clone of the review, rule 375.
DONE_REQUESTS = [
    Request("the branches are the same", (1,), None),
    Request("the branch is behind the remote branch", (2,), DONE_BEHIND_WORDS),
    Request("the branch is ahead of the remote branch", (3,), None),
    Request("the branch and the remote branch diverged", (4,), DONE_DIVERGED_WORDS),
    Request("a machine with no clone", (None,), None),
]


class Step(NamedTuple):
    """A part made on the local ref while this instance could not reach the remote, judged there, and judged again in
    the replay on the review as the replay has built it so far, with what its rule answers on each."""

    part: dict
    local: dict
    made: tuple[str, str | Naming | None]
    built: dict
    replayed: tuple[str, str | Naming | None]


OFFLINE_THREADS = {**REPLIED, OTHER_THREAD: thread((THREAD_MESSAGE,))}
AT_THE_REMOTE: dict[str, Any] = {"threads": REPLIED, **DONE}

# Rule 369 on the handover's 7.2: the remote recorded a done while this instance, offline, replied to a thread,
# opened a thread and replied in it, added a note, changed the description and approved what it showed. Each part
# landed on the local ref as it was when it was made; in the replay it is judged on the remote's review with the
# parts before it that landed, where those a done review takes no more are held.
AFTER_A_DONE = [
    Step(reply(), review(threads=OPEN_THREAD), (LANDS, None), review(threads=OPEN_THREAD, **DONE), (LANDS, None)),
    Step(new_thread(OTHER_THREAD), review(threads=REPLIED), (LANDS, None), review(**AT_THE_REMOTE), (HELD, NO_NEW_THREAD)),
    Step(reply(OTHER_THREAD, message="2b3c4d5e"), review(threads=OFFLINE_THREADS), (LANDS, None), review(**AT_THE_REMOTE), (HELD, thread_held(OTHER_THREAD))),
    Step(part("note", {"action": "add", "text": "Measured on the page."}, made={"note": NOTE}), review(threads=OFFLINE_THREADS), (LANDS, None), review(**AT_THE_REMOTE), (LANDS, None)),
    Step(describe(), review(threads=OFFLINE_THREADS, notes=PENDING_NOTE), (LANDS, None), review(notes=PENDING_NOTE, **AT_THE_REMOTE), (HELD, KEEPS_DESCRIPTION)),
    Step(
        approval(description=NEW_DESCRIPTION),
        review(threads=OFFLINE_THREADS, notes=PENDING_NOTE, description=NEW_DESCRIPTION),
        (LANDS, None),
        review(notes=PENDING_NOTE, **AT_THE_REMOTE),
        (HELD, Naming(NO_POST, CHANGED_SINCE)),
    ),
]


# ==== the comments of an issue or a project, rules 392 and 603 to 608

ISSUE = "issue 19-wait-misses-a-comment"
# The address of a comment a message holds, and another; a text read as it is written and never taken apart.
ADDRESS = "https://example.test/owner/pond/issues/7#comment-41"
OTHER_ADDRESS = "https://example.test/owner/pond/issues/7#comment-42"
ARRIVED_AT = "2026-12-01T08:30:00Z"

# The words of each reason of rules 392 and 603 to 608, for the issue ISSUE.
NO_THING = f"there is no {ISSUE}"
NO_TWIN = f"{ISSUE} has no twin, so no thread of it is mirrored"


def on_lines(thread_id: str) -> str:
    return f"thread {thread_id} of {ISSUE} is on lines of its text, and a thread on lines is not mirrored"


def open_first(thread_id: str) -> str:
    return f"thread {thread_id} of {ISSUE} is resolved; open it again before it is mirrored"


def mirror_taken(thread_id: str) -> str:
    return f"thread {thread_id} of {ISSUE} is mirrored already, and an issue has one mirrored thread"


def no_message_without_twin(thread_id: str) -> str:
    return f"{ISSUE} has no twin, so its mirrored thread {thread_id} takes no message"


def no_resolve_mirrored(thread_id: str) -> str:
    return f"thread {thread_id} of {ISSUE} is mirrored, and a mirrored thread does not resolve"


def not_mirrored(thread_id: str) -> str:
    return f"thread {thread_id} of {ISSUE} is not mirrored, and a comment arrives in the mirrored thread alone"


def message_held(message: str, thread_id: str) -> str:
    return f"message {message} of thread {thread_id} is held back with the entry that wrote it"


def talk(messages: tuple = TWO, *, resolved: bool = False, mirrored: bool = False, anchored: bool = False, comments: dict | None = None, bodies: dict | None = None) -> dict:
    """A thread of the comments on an issue or a project as it is: its messages by their ids (a message of before by
    its place, as #1), whether it is resolved, whether it is the mirrored one, whether it is on lines of the text,
    the address of its comment that each message holds, by the message's id, and the body each message has now."""
    return {
        "messages": len(messages),
        "resolved": resolved,
        "ids": [],
        "applied": [],
        "mirrored": mirrored,
        "anchored": anchored,
        "messages_ids": list(messages),
        "comments": comments or {},
        "bodies": {message: "Why one line?" for message in messages} | (bodies or {}),
    }


def comments(*, name: str = ISSUE, exists: bool = True, on_main: bool = True, twinned: bool = True, threads: dict | None = None) -> dict:
    """The fields of the comments of a thing as they are where a part would apply, rule 392: the thing, whether its
    ref exists, whether its file is on main, whether it has a twin, and its threads."""
    return {"name": name, "exists": exists, "on_main": on_main, "twinned": twinned, "threads": threads or {}}


def said(mirrored: bool = False, thread_id: str = OTHER_THREAD) -> dict:
    """A new thread on the whole thing, which the reviewer may start as the mirrored one."""
    return part("comment", {"body": "Why one line?"} | ({"mirrored": True} if mirrored else {}), made={"thread": thread_id, "message": THREAD_MESSAGE})


def answer(thread_id: str = THREAD) -> dict:
    return part("reply", {"thread": thread_id, "body": "Fixed."}, made={"message": REPLY_MESSAGE})


def mirror(thread_id: str = THREAD) -> dict:
    return part("mirror", {"thread": thread_id})


def receive(address: str = ADDRESS, thread_id: str | None = None, opens: str = OTHER_THREAD) -> dict:
    """A comment that arrives: in the thread it names or else the mirrored one, and where the issue has none in a
    thread of its own, whose id it made."""
    inputs = {"body": "Seen on the pond too.", "author": "octocat", "at": ARRIVED_AT, "comment": address}
    return part("receive", inputs | ({} if thread_id is None else {"thread": thread_id}), made={"message": REPLY_MESSAGE} | ({"thread": opens} if thread_id is None else {}))


def amend(message: str = MESSAGE, thread_id: str = THREAD, **changed: str) -> dict:
    """An edit of a message, named by its id: a new body, the address of its comment, or both."""
    return part("edit", {"thread": thread_id, "message": message, **changed})


def comment_case(title: str, made: dict, verdict: str, reason: str | None = None, /, **now) -> LandingCase:
    return LandingCase(title, made, comments(**now), verdict, reason)


PLAIN_THREAD = {THREAD: talk()}
MIRRORED_THREAD = {THREAD: talk(mirrored=True)}
POSTED_THREAD = {THREAD: talk(mirrored=True, comments={MESSAGE: ADDRESS})}
BESIDE_A_MIRRORED = {THREAD: talk(), OTHER_THREAD: talk((THREAD_MESSAGE,), mirrored=True)}

# Rules 392 and 603 to 608, one or more cases for each row of the writes of comments: one that lands, one held with
# each of the row's reasons, and one that answers NOTHING where the row has that.
COMMENT_LANDINGS = [
    # comment, a new thread
    comment_case("a new thread on a thing whose file is on main lands", said(), LANDS),
    comment_case("the first thread of a thing lands on a ref that does not exist", said(), LANDS, exists=False),
    comment_case("a new thread on a thing whose file main lacks is held", said(), HELD, NO_THING, on_main=False),
    comment_case("a new thread whose id the comments hold is held", said(), HELD, taken(OTHER_THREAD), threads={OTHER_THREAD: talk()}),
    comment_case("a new thread on an issue without a twin lands", said(), LANDS, twinned=False),
    comment_case("a new mirrored thread on an issue with a twin lands", said(mirrored=True), LANDS, threads=PLAIN_THREAD),
    comment_case("a new mirrored thread on an issue without a twin is held", said(mirrored=True), HELD, NO_TWIN, twinned=False),
    comment_case("a new mirrored thread beside a mirrored one is held", said(mirrored=True), HELD, mirror_taken(THREAD), threads=MIRRORED_THREAD),
    # reply
    comment_case("a reply to a thread lands", answer(), LANDS, threads=PLAIN_THREAD),
    comment_case("a reply to a resolved thread lands", answer(), LANDS, threads={THREAD: talk(resolved=True)}),
    comment_case("a reply to a thread the comments lack is held", answer(), HELD, thread_held(THREAD)),
    comment_case("a reply in the mirrored thread of an issue with a twin lands", answer(), LANDS, threads=MIRRORED_THREAD),
    comment_case("a reply in the mirrored thread of an issue without a twin is held", answer(), HELD, no_message_without_twin(THREAD), threads=MIRRORED_THREAD, twinned=False),
    comment_case("a reply in another thread of an issue without a twin lands", answer(), LANDS, threads=PLAIN_THREAD, twinned=False),
    # resolve, reopen
    comment_case("a resolve over the messages the thread holds lands", resolve(), LANDS, threads=PLAIN_THREAD),
    comment_case("a resolve that missed a message is held", resolve(), HELD, came_in(THREAD), threads={THREAD: talk((*TWO, REPLY_MESSAGE))}),
    comment_case("a resolve of a resolved thread is nothing", resolve(), NOTHING, threads={THREAD: talk(resolved=True)}),
    comment_case("a resolve of the mirrored thread is held", resolve(), HELD, no_resolve_mirrored(THREAD), threads=MIRRORED_THREAD),
    comment_case("a resolve of the mirrored thread of an issue without a twin is held", resolve(), HELD, no_resolve_mirrored(THREAD), threads=MIRRORED_THREAD, twinned=False),
    comment_case("a resolve of a thread beside the mirrored one lands", resolve(), LANDS, threads=BESIDE_A_MIRRORED),
    comment_case("a reopen over the messages the thread holds lands", resolve("reopen"), LANDS, threads={THREAD: talk(resolved=True)}),
    comment_case("a reopen of an open thread is nothing", resolve("reopen"), NOTHING, threads=PLAIN_THREAD),
    # mirror
    comment_case("a mirror of an open thread on the whole issue lands", mirror(), LANDS, threads=PLAIN_THREAD),
    comment_case("a mirror of the thread that holds it is nothing", mirror(), NOTHING, threads=MIRRORED_THREAD),
    comment_case("a mirror of the thread that holds it is nothing without a twin too", mirror(), NOTHING, threads=MIRRORED_THREAD, twinned=False),
    comment_case("a mirror of a thread the comments lack is held", mirror(), HELD, thread_held(THREAD)),
    comment_case("a mirror of a thread on lines of the text is held", mirror(), HELD, on_lines(THREAD), threads={THREAD: talk(anchored=True)}),
    comment_case("a mirror of a resolved thread is held", mirror(), HELD, open_first(THREAD), threads={THREAD: talk(resolved=True)}),
    comment_case("a mirror beside a mirrored thread is held", mirror(), HELD, mirror_taken(OTHER_THREAD), threads=BESIDE_A_MIRRORED),
    comment_case("a mirror on an issue without a twin is held", mirror(), HELD, NO_TWIN, threads=PLAIN_THREAD, twinned=False),
    # receive
    comment_case("a comment that arrives lands in the mirrored thread", receive(), LANDS, threads=MIRRORED_THREAD),
    comment_case("a comment that arrives in the thread it names lands", receive(thread_id=THREAD), LANDS, threads=MIRRORED_THREAD),
    comment_case("a comment that arrives where no thread is mirrored opens one", receive(), LANDS, threads=PLAIN_THREAD),
    comment_case("the first comment that arrives lands on a ref that does not exist", receive(), LANDS, exists=False),
    comment_case("a comment whose address a message of the thread holds is nothing", receive(), NOTHING, threads=POSTED_THREAD),
    comment_case("a comment whose address a message holds is nothing without a twin too", receive(), NOTHING, threads=POSTED_THREAD, twinned=False),
    comment_case("a comment of another address lands beside the one held", receive(OTHER_ADDRESS), LANDS, threads=POSTED_THREAD),
    comment_case("a comment that arrives on an issue without a twin is held", receive(), HELD, no_message_without_twin(THREAD), threads=MIRRORED_THREAD, twinned=False),
    comment_case("a comment that would open a thread on an issue without a twin is held", receive(), HELD, NO_TWIN, threads=PLAIN_THREAD, twinned=False),
    comment_case("a comment that arrives in a thread the comments lack is held", receive(thread_id=THREAD), HELD, thread_held(THREAD)),
    comment_case("a comment that arrives in a thread that is not mirrored is held", receive(thread_id=THREAD), HELD, not_mirrored(THREAD), threads=PLAIN_THREAD),
    comment_case("a comment that would open a thread whose id is taken is held", receive(opens=THREAD), HELD, taken(THREAD), threads=PLAIN_THREAD),
    comment_case("a comment that arrives on a thing whose file main lacks is held", receive(), HELD, NO_THING, on_main=False),
    # edit
    comment_case("an edit that changes the body of its message lands", amend(body="Why two lines?"), LANDS, threads=PLAIN_THREAD),
    comment_case("an edit that gives its message the address of its comment lands", amend(comment=ADDRESS), LANDS, threads=MIRRORED_THREAD),
    comment_case("an edit of a message of before names it by its place", amend("#2", body="Why two lines?"), LANDS, threads={THREAD: talk(("#1", "#2"))}),
    comment_case("an edit needs no twin", amend(comment=ADDRESS), LANDS, threads=MIRRORED_THREAD, twinned=False),
    comment_case("an edit to the body its message has is nothing", amend(body="Why one line?"), NOTHING, threads=PLAIN_THREAD),
    comment_case("an edit to the address its message holds is nothing", amend(comment=ADDRESS), NOTHING, threads=POSTED_THREAD),
    comment_case("an edit to the body and the address its message has is nothing", amend(body="Why one line?", comment=ADDRESS), NOTHING, threads=POSTED_THREAD),
    comment_case("an edit to an address another message of the thread holds is nothing", amend(OTHER_MESSAGE, comment=ADDRESS), NOTHING, threads=POSTED_THREAD),
    comment_case("an edit of the body beside the address its message holds lands", amend(body="Why two lines?", comment=ADDRESS), LANDS, threads=POSTED_THREAD),
    comment_case("an edit of the body beside an address another message of the thread holds lands", amend(OTHER_MESSAGE, body="Why two lines?", comment=ADDRESS), LANDS, threads=POSTED_THREAD),
    comment_case("an edit to the body its message has beside an address another message holds is nothing", amend(OTHER_MESSAGE, body="Why one line?", comment=ADDRESS), NOTHING, threads=POSTED_THREAD),
    comment_case("an edit in a thread the comments lack is held", amend(body="Why two lines?"), HELD, thread_held(THREAD)),
    comment_case("an edit of a message the thread lacks is held", amend(REPLY_MESSAGE, body="Why two lines?"), HELD, message_held(REPLY_MESSAGE, THREAD), threads=PLAIN_THREAD),
]

# Rule 612 on rule 369: on another instance the reviewer marked OTHER_THREAD as mirrored while this instance,
# offline, marked THREAD, replied in it, resolved OTHER_THREAD, took in a comment and gave a message its address.
# Each part landed on the local comments as they were when it was made; in the replay it is judged on the remote's
# comments with the parts before it that landed, where the one mirrored thread is the remote's.
BOTH_PLAIN = {THREAD: talk(), OTHER_THREAD: talk((THREAD_MESSAGE,))}
MINE_MIRRORED = {THREAD: talk(mirrored=True), OTHER_THREAD: talk((THREAD_MESSAGE,))}
MINE_REPLIED = {THREAD: talk((*TWO, REPLY_MESSAGE), mirrored=True), OTHER_THREAD: talk((THREAD_MESSAGE,))}
MINE_RESOLVED = {THREAD: talk((*TWO, REPLY_MESSAGE), mirrored=True), OTHER_THREAD: talk((THREAD_MESSAGE,), resolved=True)}
THEIRS_MIRRORED = {THREAD: talk(), OTHER_THREAD: talk((THREAD_MESSAGE,), mirrored=True)}
THEIRS_REPLIED = {THREAD: talk((*TWO, REPLY_MESSAGE)), OTHER_THREAD: talk((THREAD_MESSAGE,), mirrored=True)}
MIRRORED_ELSEWHERE = [
    Step(mirror(), comments(threads=BOTH_PLAIN), (LANDS, None), comments(threads=THEIRS_MIRRORED), (HELD, mirror_taken(OTHER_THREAD))),
    Step(answer(), comments(threads=MINE_MIRRORED), (LANDS, None), comments(threads=THEIRS_MIRRORED), (LANDS, None)),
    Step(part("resolve", {"thread": OTHER_THREAD}, {"messages": 1}), comments(threads=MINE_REPLIED), (LANDS, None), comments(threads=THEIRS_REPLIED), (HELD, no_resolve_mirrored(OTHER_THREAD))),
    Step(receive(opens="2b3c4d5e"), comments(threads=MINE_RESOLVED), (LANDS, None), comments(threads=THEIRS_REPLIED), (LANDS, None)),
    Step(receive(thread_id=THREAD), comments(threads=MINE_RESOLVED), (LANDS, None), comments(threads=THEIRS_REPLIED), (HELD, not_mirrored(THREAD))),
    Step(amend(comment=OTHER_ADDRESS), comments(threads=MINE_RESOLVED), (LANDS, None), comments(threads=THEIRS_REPLIED), (LANDS, None)),
]

# Rule 612 on rule 369, the other replays of the writes of format 3: each part landed on the local comments while
# this instance was offline, and is judged again on the comments as another instance left them. In the order of the
# steps: it resolved the thread this instance marked; on main it emptied the twin of the issue, so that every write
# that needs a twin is held and an edit lands; it made the same write, the mark on the same thread, the comment of
# the same address, into the mirrored thread or with a thread it opened, and the same edit, so that each is nothing;
# and it marked OTHER_THREAD while a comment opened a thread here, OPENED_HERE: the comment lands in the mirrored
# thread there, the thread it opened here is not built, and what this instance wrote in that thread next is held as
# every write to a thread whose opening did not land.
OPENED_HERE = "3c4d5e6f"
RESOLVED_THREAD = {THREAD: talk(resolved=True)}
THEIRS_ARRIVED = {THREAD: talk((*TWO, THREAD_MESSAGE), mirrored=True, comments={THREAD_MESSAGE: ADDRESS})}
THEIRS_OPENED = {THREAD: talk(), OTHER_THREAD: talk((THREAD_MESSAGE,), mirrored=True, comments={THREAD_MESSAGE: ADDRESS})}
THEIRS_AMENDED = {THREAD: talk(mirrored=True, comments={MESSAGE: ADDRESS}, bodies={MESSAGE: "Why two lines?"})}
MINE_OPENED = {**BOTH_PLAIN, OPENED_HERE: talk((REPLY_MESSAGE,), mirrored=True, comments={REPLY_MESSAGE: ADDRESS})}
THEIRS_TOOK_IT = {THREAD: talk(), OTHER_THREAD: talk((THREAD_MESSAGE, REPLY_MESSAGE), mirrored=True, comments={REPLY_MESSAGE: ADDRESS})}
CHANGED_ELSEWHERE = [
    Step(mirror(), comments(threads=PLAIN_THREAD), (LANDS, None), comments(threads=RESOLVED_THREAD), (HELD, open_first(THREAD))),
    Step(mirror(), comments(threads=PLAIN_THREAD), (LANDS, None), comments(threads=PLAIN_THREAD, twinned=False), (HELD, NO_TWIN)),
    Step(said(mirrored=True), comments(threads=PLAIN_THREAD), (LANDS, None), comments(threads=PLAIN_THREAD, twinned=False), (HELD, NO_TWIN)),
    Step(answer(), comments(threads=MIRRORED_THREAD), (LANDS, None), comments(threads=MIRRORED_THREAD, twinned=False), (HELD, no_message_without_twin(THREAD))),
    Step(receive(), comments(threads=MIRRORED_THREAD), (LANDS, None), comments(threads=MIRRORED_THREAD, twinned=False), (HELD, no_message_without_twin(THREAD))),
    Step(receive(), comments(threads=PLAIN_THREAD), (LANDS, None), comments(threads=PLAIN_THREAD, twinned=False), (HELD, NO_TWIN)),
    Step(amend(comment=ADDRESS), comments(threads=MIRRORED_THREAD), (LANDS, None), comments(threads=MIRRORED_THREAD, twinned=False), (LANDS, None)),
    Step(mirror(), comments(threads=PLAIN_THREAD), (LANDS, None), comments(threads=MIRRORED_THREAD), (NOTHING, None)),
    Step(receive(), comments(threads=MIRRORED_THREAD), (LANDS, None), comments(threads=THEIRS_ARRIVED), (NOTHING, None)),
    Step(receive(opens=OPENED_HERE), comments(threads=BOTH_PLAIN), (LANDS, None), comments(threads=THEIRS_OPENED), (NOTHING, None)),
    Step(amend(body="Why two lines?", comment=ADDRESS), comments(threads=MIRRORED_THREAD), (LANDS, None), comments(threads=THEIRS_AMENDED), (NOTHING, None)),
    Step(receive(opens=OPENED_HERE), comments(threads=BOTH_PLAIN), (LANDS, None), comments(threads=THEIRS_MIRRORED), (LANDS, None)),
    Step(answer(OPENED_HERE), comments(threads=MINE_OPENED), (LANDS, None), comments(threads=THEIRS_TOOK_IT), (HELD, thread_held(OPENED_HERE))),
    Step(receive(OTHER_ADDRESS, thread_id=OPENED_HERE), comments(threads=MINE_OPENED), (LANDS, None), comments(threads=THEIRS_TOOK_IT), (HELD, thread_held(OPENED_HERE))),
    Step(amend(REPLY_MESSAGE, OPENED_HERE, body="Seen on the pond, and on the path."), comments(threads=MINE_OPENED), (LANDS, None), comments(threads=THEIRS_TOOK_IT), (HELD, thread_held(OPENED_HERE))),
]
