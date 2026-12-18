"""Rules 369 to 371 and 373 to 375: the landing rules of the model, as functions of values with no git, no file and no
clock. `model.lands` judges one part of an entry of the log on the review as it is where the part would apply, the
same when a write is made and in a replay, and answers LANDS, NOTHING, MERGE or HELD with its reason; `model.merged`
answers for a description merged by lines; `model.approval_request` and `model.done_request` say whether an action
may be made at all, by the branch relation and what this machine holds; `tests/oracle/test_model_ready.py` holds
`model.ready_remote`, which remote branch a ready checks. The cases are the tables of `tests/landingcases.py`; none of
these tests needs a repository."""

import copy
import importlib
import inspect
from types import ModuleType

import pytest

import landingcases as lc

RELATION_NAMES = {1: "SAME", 2: "BEHIND", 3: "AHEAD", 4: "DIVERGED"}
VERDICT_NAMES = {lc.LANDS: "LANDS", lc.NOTHING: "NOTHING", lc.MERGE: "MERGE", lc.HELD: "HELD"}
COMBINATIONS = [(branch, state) for branch in (1, 2, 3, 4) for state in "ABCD"]


@pytest.fixture
def model() -> ModuleType:
    return importlib.import_module("coduck.model")


def verdict_of(model: ModuleType, landing) -> str:
    """The word of the table for what a landing rule answered."""
    (word,) = [word for word, name in VERDICT_NAMES.items() if landing.verdict == getattr(model, name)]
    return word


def says(reason: str | None, expected: str | lc.Naming | None) -> bool:
    """Whether a reason is the one the table expects: exactly its words, or, where the design gives none, words that
    name what they must name."""
    if isinstance(expected, lc.Naming):
        return isinstance(reason, str) and reason.strip() != "" and all(thing in reason for thing in expected.things)
    return reason == expected


def judged(model: ModuleType, made: dict, now: dict, kind: str = "Review") -> tuple[str, str | None]:
    """What the landing rule answers for a part on a review, or on the comments of a thing where kind names them, the
    two as the table gives them; it must change neither, since a replay judges every part on the review it has built
    so far and keeps the part in the log."""
    kept = copy.deepcopy((made, now))
    landing = model.lands(model.Part(**made), getattr(model, kind)(**now))
    assert (made, now) == kept
    return verdict_of(model, landing), landing.reason


@pytest.mark.parametrize("step", lc.AFTER_A_DONE, ids=[f"{n} {step.part['kind']}" for n, step in enumerate(lc.AFTER_A_DONE, start=1)])
def test_a_landing_rule_judges_a_write_as_it_is_made_and_on_replay_alike(model, step):
    """Rule 369: one function judges a part made now, on the local ref, and in a replay, on the ref as the replay has
    built it so far, and is told nothing of which of the two it judges: each answer is the one that state calls for.
    Made offline, every part lands on the local ref; replayed on the review the remote left after a done, the parts a
    done review takes no more are held with their words, and the others land again."""
    made = judged(model, step.part, step.local)
    replayed = judged(model, step.part, step.built)

    assert list(inspect.signature(model.lands).parameters) == ["part", "now"]
    assert made[0] == step.made[0] and says(made[1], step.made[1]), made
    assert replayed[0] == step.replayed[0] and says(replayed[1], step.replayed[1]), replayed


@pytest.mark.parametrize("case", lc.LANDINGS, ids=[case.name for case in lc.LANDINGS])
def test_each_kind_of_write_lands_or_is_held_back_by_its_rule(model, case):
    """Rule 370: adding always lands, and a change of a value names what it was made over and lands only while that
    still holds; each kind of write of a review by the row of its table."""
    verdict, reason = judged(model, case.part, case.now)

    assert verdict == case.verdict, reason
    assert says(reason, case.reason), reason


@pytest.mark.parametrize("case", lc.COMMENT_LANDINGS, ids=[case.name for case in lc.COMMENT_LANDINGS])
def test_each_kind_of_write_of_comments_lands_or_is_held_back_by_its_rule(model, case):
    """Rules 392 and 603 to 608, as rule 612 has them: the landing rules of a new thread, a reply, a resolve and a
    reopen, and of mirror, receive and edit, are rows of the model's table: the mark of a mirrored thread lands only on
    an open thread on the whole issue, of an issue that has a twin, while no other thread carries it; a mirrored thread
    does not resolve and takes no message while the issue has no twin; a comment whose address a message of the thread
    holds, and an edit that changes nothing, write nothing."""
    verdict, reason = judged(model, case.part, case.now, "Comments")

    assert verdict == case.verdict, reason
    assert says(reason, case.reason), reason


@pytest.mark.parametrize("step", lc.MIRRORED_ELSEWHERE, ids=[f"{n} {step.part['kind']}" for n, step in enumerate(lc.MIRRORED_ELSEWHERE, start=1)])
def test_a_landing_rule_of_comments_judges_a_write_as_it_is_made_and_on_replay_alike(model, step):
    """Rule 612 on rule 369: the same rows judge a part on the comments when it is made and in a replay, on the
    comments as the replay has built them. Made offline, a mark, a reply, a resolve, a comment that arrives and an
    edit land on the local ref; replayed on comments whose mirrored thread another instance marked, the second mark,
    the resolve of the thread mirrored there and the comment that names a thread not mirrored are held with their
    words, and the others land again."""
    made = judged(model, step.part, step.local, "Comments")
    replayed = judged(model, step.part, step.built, "Comments")

    assert made[0] == step.made[0] and says(made[1], step.made[1]), made
    assert replayed[0] == step.replayed[0] and says(replayed[1], step.replayed[1]), replayed


@pytest.mark.parametrize("step", lc.CHANGED_ELSEWHERE, ids=[f"{n} {step.part['kind']}" for n, step in enumerate(lc.CHANGED_ELSEWHERE, start=1)])
def test_a_write_of_format_3_is_judged_again_on_the_comments_another_instance_changed(model, step):
    """Rule 612 on rule 369: each refusal of rules 603 to 605 and each write that changes nothing, judged made now,
    where it lands, and in a replay. A mark made on a thread that another instance resolved is held, and so is every
    write that needs a twin, a mark, a new mirrored thread, a message and a comment that arrives, where on main the
    twin was emptied, while an edit lands; a mark, a comment and an edit that the other instance made too are
    nothing; and where a comment that opened a thread here lands in the mirrored thread marked there, what was
    written next in the thread it had opened is held as every write to a thread whose opening did not land."""
    made = judged(model, step.part, step.local, "Comments")
    replayed = judged(model, step.part, step.built, "Comments")

    assert made[0] == step.made[0] and says(made[1], step.made[1]), made
    assert replayed[0] == step.replayed[0] and says(replayed[1], step.replayed[1]), replayed
    assert step.made == (lc.LANDS, None)


def test_the_rows_of_mirror_receive_and_edit_are_rows_of_the_models_table(model):
    """Rule 612: the three kinds of write that format 3 of comments brings have their rows in model.RULES, keyed by the
    comments of a thing, and every row of the comments has a case in the table."""
    rows = {kind for found, kind in model.RULES if found is model.Comments}

    assert rows == {"comment", "reply", "resolve", "reopen", "mirror", "receive", "edit"}
    assert {case.part["kind"] for case in lc.COMMENT_LANDINGS} == rows


def combination(model: ModuleType, rows: list[lc.Combination], request) -> list[tuple]:
    """Each row of one combination that does not answer as the table says: its name, the request's answer, and where
    the write is made, what its landing rule answers on the review the row gives."""
    wrong = []
    for row in rows:
        refusal = request(getattr(model, RELATION_NAMES[row.branch]))
        if refusal != row.refusal:
            wrong.append((row.name, refusal))
        elif row.refusal is None:
            assert row.part is not None and row.now is not None and row.verdict is not None
            verdict, reason = judged(model, row.part, row.now)
            if verdict != row.verdict or not says(reason, row.reason):
                wrong.append((row.name, verdict, reason))
    return wrong


@pytest.mark.parametrize(("branch", "state"), COMBINATIONS, ids=[f"{branch} {state}" for branch, state in COMBINATIONS])
def test_an_approval_in_each_of_the_sixteen_combinations(model, branch, state):
    """Rule 374: the request is refused in branch relations 2 and 4, whatever the state relation; made in 1 and 3, the
    approval lands on what it was made on, and in a replay unless the remote brought another recorded head,
    description, base, a mark needs input or a done, which its reason names."""
    rows = [row for row in lc.APPROVALS if (row.branch, row.state) == (branch, state)]
    assert rows, "every combination has a row"

    assert combination(model, rows, lambda relation: model.approval_request(True, True, True, relation, name=lc.NAME, head=lc.HEAD)) == []


@pytest.mark.parametrize(("branch", "state"), COMBINATIONS, ids=[f"{branch} {state}" for branch, state in COMBINATIONS])
def test_a_done_in_each_of_the_sixteen_combinations(model, branch, state):
    """Rule 375: a done as an approval, but made over the review being open alone: in a replay it lands whatever
    came in, and is NOTHING where the remote recorded a done."""
    rows = [row for row in lc.DONES if (row.branch, row.state) == (branch, state)]
    assert rows, "every combination has a row"

    assert combination(model, rows, model.done_request) == []


@pytest.mark.parametrize("case", lc.APPROVAL_REQUESTS, ids=[case.name for case in lc.APPROVAL_REQUESTS])
def test_an_approval_is_refused_in_branch_relations_2_and_4_with_words_that_say_why(model, case):
    """Rule 373: an approval needs an open review, the recorded head in a clone of this machine, that head shown, and
    the branch the same as the remote branch or ahead of it."""
    review_open, holds_code, shown_is_recorded, branch, head = case.asked

    refusal = model.approval_request(review_open, holds_code, shown_is_recorded, getattr(model, RELATION_NAMES[branch]), name=lc.NAME, head=head)

    assert refusal == case.refusal


@pytest.mark.parametrize("case", lc.DONE_REQUESTS, ids=[case.name for case in lc.DONE_REQUESTS])
def test_a_done_is_refused_in_branch_relations_2_and_4(model, case):
    """Rule 373, as the coordinator's decision 2 has it: a done is refused where the branch is behind the remote
    branch or diverged from it, in words of its own. Rule 375: a machine with no clone reads the recorded head
    against no record of the remote branch, which is ahead, so a done is made there."""
    (branch,) = case.asked
    relation = model.relation(lc.HEAD, None, lambda a, b: a == b) if branch is None else getattr(model, RELATION_NAMES[branch])

    assert model.done_request(relation) == case.refusal


@pytest.mark.parametrize("merge", lc.MERGES, ids=[merge.name for merge in lc.MERGES])
def test_a_description_merged_by_lines_lands_clean_and_is_held_with_gits_markers(model, merge):
    """Rule 371, the model's side: a merge with no conflict lands with the merged text; one with conflicts is held,
    its reason the words that say so with the merged text and git's markers as git gave it."""
    landing = model.merged((merge.merged, merge.conflicts))

    assert (verdict_of(model, landing), landing.text) == (merge.verdict, merge.text)
    assert says(landing.reason, merge.reason), landing.reason
