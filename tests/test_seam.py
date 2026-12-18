"""A review kept apart from its code, rules 111 and 114: every read and write of the review's ref, commits, trees and
blobs goes to its store, the state repository, and every read of its branch, base and code to its clone. The state
repository holds no object of the code, and the clone holds the branch and no ref and no object of the review, so that
a call sent to the wrong one fails. Each test checks both: what the store holds after, and that the clone gained no
object and no ref, but for what pull writes into it."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import sys
import threading
from collections.abc import Callable
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

import gitfixtures as g
import statefixtures as sf
import storedfixtures as st
from coduck import cli, comments, review, runs, state
from coduck import git as coduck_git
from coduck import server as serving
from conftest import AGENT, REVIEWER, Apart, Server

LAST_PARAGRAPH = "The last paragraph ends the guide."
TROUBLESHOOTING = g.line_number(g.DOC_ON_BRANCH, "## Troubleshooting")
FOURTH_ITEM = g.line_number(g.DESCRIPTION, "fourth item")
CHANGED = ["calc.py", "doc.md", "notes.txt"]
DESCRIBED = g.DESCRIPTION.replace("The notes gain", "The calculator keeps its add.\n\nThe notes gain")
ISSUE = "1-keep-reviews-apart-from-their-code"
ISSUE_FILE = sf.issue("Keep reviews apart from their code", state="todo", text="One line.\nAnother line.")


@pytest.fixture
def apart(repo: g.Repo, coduck, note, isolated) -> Apart:
    """The review of the repo's branch as the command opens it: its ref in the state repository, which holds no object
    of the code, and its branch in the clone, which holds no ref and no object of the review."""
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    found = Apart(repo, sf.state_path(isolated).resolve(), repo.git_dir.resolve(), g.review_ref(name))
    assert not g.has_object(found.store, g.head(repo.worktree))
    assert not g.has_object(found.clone, g.commit_of(found.store, found.ref))
    assert g.refs(found.clone, "refs/coduck/") == {}
    return found


def name_of(apart: Apart) -> str:
    return g.review_name(apart.ref)


def place_of(apart: Apart) -> Any:
    place = review.place_of(name_of(apart))
    assert (place.store.resolve(), place.ref, place.shown, place.clone) == (apart.store, apart.ref, f"review {name_of(apart)}", apart.clone)
    return place


def writers() -> tuple[Any, Any]:
    """The reviewer, as the server writes, and the agent, as a command writes."""
    from coduck import common

    return common.Writer(REVIEWER, "reviewer"), common.Writer(AGENT, "agent")


def lines(start: int, end: int | None = None) -> dict:
    return {"startLine": start, "endLine": start if end is None else end}


def held(git_dir: Path) -> tuple[set[str], dict[str, str]]:
    """Every object and every ref of a repository, to tell later what it gained."""
    return g.objects(git_dir), g.refs(git_dir)


def assert_untouched(git_dir: Path, before: tuple[set[str], dict[str, str]]) -> None:
    objects, refs = before
    assert g.objects(git_dir) - objects == set()
    assert g.refs(git_dir) == refs


def texts(apart: Apart, commit: str) -> dict[str, str]:
    """The text of every file of a commit of the store, by path."""
    files = g.tree_files(apart.store, commit)
    return dict(zip(files, g.blobs(apart.store, list(files.values())), strict=True))


def events(files: dict[str, str], tid: str) -> list[dict]:
    return [json.loads(line) for line in files[f"threads/{tid}.jsonl"].splitlines() if line.strip()]


def span_now(apart: Apart, record: dict) -> tuple[str, str]:
    """The merge base and the head that the clone gives an open review's base and branch now."""
    head = g.commit_of(apart.repo.root, f"refs/heads/{record['branch']}")
    return g.merge_base(apart.repo.root, record["base"], head), head


def wrote(apart: Apart, action: str, write: Callable[[], Any], span: tuple[str, str] | None = None) -> tuple[Any, dict[str, str]]:
    """Runs one write and checks that it added one commit to the store's ref, whose message names the action and, as
    its merge base and head, span, or else those the clone gives the review now; answers what the write answered and
    the text of each file of the new commit."""
    before = g.commit_of(apart.store, apart.ref)
    answer = write()
    after = g.commit_info(apart.store, apart.ref)
    files = texts(apart, after.sha)
    start, head = span or span_now(apart, json.loads(files["review.json"]))
    assert after.parents == [before]
    assert after.message.partition(" ")[0] == action
    assert {f"Head: {head}", f"Merge-Base: {start}"} <= set(g.trailers(apart.store, after.sha))
    return answer, files


def test_the_view_reads_the_review_from_the_store_and_the_code_from_the_clone(apart):
    place = place_of(apart)
    root = apart.repo.root
    opening = g.commit_of(apart.store, apart.ref)
    head = g.head(apart.repo.worktree)
    start = g.merge_base(root, "main", head)
    clone, store = held(root), held(apart.store)

    view = review.review_view(name_of(apart))
    shown = review.state_view(place, review.load(place))
    doc = review.file_view(place, "doc.md")
    calc = review.blob_view(place, "calc.py")

    assert (view["opening"], view["version"], view["head"], view["mergeBase"], view["status"]) == (g.version_of(apart.store, opening), g.version_of(apart.store, opening), head, start, "needs-input")
    assert (view["review"]["title"], view["description"]) == (g.TITLE, g.DESCRIPTION)
    assert [(c["sha"], c["subject"]) for c in view["commits"]] == [(head, "Edit the guide, the calculator and the notes")]
    assert [f["path"] for f in view["files"]] == CHANGED
    assert (shown["version"], shown["head"], shown["mergeBase"], shown["status"]) == (g.version_of(apart.store, opening), head, start, "needs-input")
    assert (doc["oldText"], doc["newText"]) == (g.DOC, g.DOC_ON_BRANCH)
    assert doc["hunks"] != []
    assert review.file_view(place, "doc.md", review.Span(start, head)) == doc
    assert (calc["head"], calc["text"]) == (head, g.CALC_ON_BRANCH)
    assert review.version_view(name_of(apart)) == {"opening": g.version_of(apart.store, opening), "version": g.version_of(apart.store, opening), "head": head, "mergeBase": start, "drafts": review.drafts_digest([]), "remote": hashlib.sha256(b"[]").hexdigest()[:16]}
    assert (review.head_of(place), review.tip_of(place).commit) == (opening, opening)
    assert_untouched(root, clone)
    assert_untouched(apart.store, store)


def test_the_sides_of_a_file_are_read_in_the_clone(apart):
    place = place_of(apart)
    root = apart.repo.root
    head = g.head(apart.repo.worktree)
    start = g.merge_base(root, "main", head)
    sides = {path: {"base": g.git(root, "rev-parse", f"{start}:{path}").strip(), "head": g.git(root, "rev-parse", f"{head}:{path}").strip()} for path in CHANGED}
    clone, store = held(root), held(apart.store)

    view = review.review_view(name_of(apart))
    doc = review.file_view(place, "doc.md")

    assert {f["path"]: f["blobs"] for f in view["files"]} == sides
    assert doc["blobs"] == sides["doc.md"]
    assert not any(g.has_object(apart.store, sha) for both in sides.values() for sha in both.values())
    assert_untouched(root, clone)
    assert_untouched(apart.store, store)


def test_a_thread_on_lines_and_one_on_the_description_follow_their_texts(apart):
    from coduck import common

    place = place_of(apart)
    eva, agent = writers()
    root, worktree = apart.repo.root, apart.repo.worktree
    head = g.head(worktree)
    start = g.merge_base(root, "main", head)
    removed = g.line_number(g.DOC, "in a worktree.")
    on_file = {"path": "doc.md", "side": "new", **lines(TROUBLESHOOTING), "commit": head}
    on_old = {"path": "doc.md", "side": "old", **lines(removed), "commit": start}
    on_text = {"side": "new", **lines(FOURTH_ITEM), "blob": g.git(apart.store, "rev-parse", f"{apart.ref}:PR.md").strip()}
    clone = held(root)

    made, files = wrote(apart, "thread", lambda: review.act(place, eva, "thread", review.action_of({"kind": "thread", "anchor": on_file, "body": "Name the section for what goes wrong."})))
    file_thread = made["thread"]
    assert events(files, file_thread)[0]["lines"] == ["## Troubleshooting"]
    made, files = wrote(apart, "thread", lambda: review.act(place, eva, "thread", review.action_of({"kind": "thread", "anchor": on_old, "body": "Why does the worktree become its own?"})))
    old_thread = made["thread"]
    assert events(files, old_thread)[0]["lines"] == ["Run the command in a worktree. Read what it prints."]
    made, files = wrote(apart, "thread", lambda: review.act(place, eva, "thread", review.action_of({"kind": "thread", "anchor": on_text, "body": "Which item is the fourth?"})))
    text_thread = made["thread"]
    assert events(files, text_thread)[0]["lines"] == ["The notes gain a fourth item."]
    assert_untouched(root, clone)
    read = g.commit_of(apart.store, apart.ref)

    moved = g.replace_last_commit(worktree, {"doc.md": g.DOC_ON_BRANCH.replace("# Field guide\n", "# Field guide\n\nRead this first.\n")}, "Open the guide with a line to read first")
    clone = held(root)
    # The rewritten branch's head is recorded first, as the author's next write would record it, rule 354.
    wrote(apart, "head", lambda: review.record_head(place, agent))
    wrote(apart, "describe", lambda: review.act(place, agent, "describe", review.action_of({"kind": "describe", "text": DESCRIBED})))
    version = g.commit_of(apart.store, apart.ref)
    view = review.review_view(name_of(apart))

    assert {t["id"]: t["position"] for t in view["threads"]} == {file_thread: lines(TROUBLESHOOTING + 2), old_thread: lines(removed), text_thread: lines(FOURTH_ITEM + 2)}
    assert [t["id"] for t in view["threads"] if t["outdated"]] == []
    # The page read the review before the branch was rewritten, at a head that only the store's trailers record now.
    assert review.place_view(place, on_file, read, review.Span(start, head)) == {"position": lines(TROUBLESHOOTING), "place": lines(TROUBLESHOOTING), "version": read, "head": head, "mergeBase": start}
    assert review.place_view(place, on_text, version, review.Span(start, moved)) == {"position": lines(FOURTH_ITEM + 2), "place": lines(FOURTH_ITEM + 2), "version": version, "head": moved, "mergeBase": start}
    with pytest.raises(common.Malformed):
        review.place_view(place, on_text | lines(40), version, review.Span(start, moved))
    assert_untouched(root, clone)


def test_each_action_writes_only_into_the_store(apart):
    place = place_of(apart)
    eva, agent = writers()
    root, worktree = apart.repo.root, apart.repo.worktree
    g.create_branch(root, "release", "main")
    head = g.head(worktree)
    g.pushed(worktree)
    clone = held(root)

    anchor = review.agent_anchor(place, review.load(place).review, f"doc.md:{TROUBLESHOOTING}", False)
    assert anchor == {"path": "doc.md", "side": "new", **lines(TROUBLESHOOTING), "commit": head}
    made, files = wrote(apart, "comment", lambda: review.act(place, agent, "comment", review.action_of({"kind": "thread", "anchor": anchor, "body": "Should this section come first?"})))
    tid = made["thread"]
    assert events(files, tid)[0]["lines"] == ["## Troubleshooting"]
    _, files = wrote(apart, "reply", lambda: review.act(place, eva, "reply", review.action_of({"kind": "reply", "thread": tid, "body": "It stays last."})))
    assert events(files, tid)[-1]["body"] == "It stays last."
    _, files = wrote(apart, "resolve", lambda: review.act(place, eva, "resolve", review.action_of({"kind": "resolve", "thread": tid})))
    assert events(files, tid)[-1]["type"] == "resolve"
    _, files = wrote(apart, "reopen", lambda: review.act(place, agent, "reopen", review.action_of({"kind": "reopen", "thread": tid})))
    assert events(files, tid)[-1]["type"] == "reopen"
    _, files = wrote(apart, "reply", lambda: review.act(place, agent, "reply", review.action_of({"kind": "reply", "thread": "conversation", "body": "Please look again."}), True))
    assert [e["type"] for e in events(files, "conversation")] == ["message", "needs-input"]

    on_text = {"side": "new", **lines(FOURTH_ITEM), "blob": g.git(apart.store, "rev-parse", f"{apart.ref}:PR.md").strip()}
    made, files = wrote(apart, "thread", lambda: review.act(place, eva, "thread", review.action_of({"kind": "thread", "anchor": on_text, "body": "Which item is the fourth?"})))
    assert events(files, made["thread"])[0]["lines"] == ["The notes gain a fourth item."]
    _, files = wrote(apart, "describe", lambda: review.act(place, agent, "describe", review.action_of({"kind": "describe", "text": DESCRIBED})))
    assert files["PR.md"] == DESCRIBED

    on_delta = {"path": "notes.txt", "side": "new", **lines(4), "commit": head}
    made, _ = wrote(apart, "thread", lambda: review.act(place, eva, "thread", review.action_of({"kind": "thread", "anchor": on_delta, "body": "```suggestion\nDelta\n```\n"})))
    suggested = made["thread"]
    made, files = wrote(apart, "apply", lambda: review.act(place, eva, "apply", review.action_of({"kind": "apply", "thread": suggested, "message": 0})))
    eid = made["edit"]
    assert (files[f"edits/{eid}.base"], files[f"edits/{eid}.text"]) == (g.NOTES_ON_BRANCH, "alpha\nbeta\ngamma\nDelta\n")
    _, files = wrote(apart, "withdraw", lambda: review.act(place, eva, "withdraw", review.action_of({"kind": "withdraw", "edit": eid})))
    assert json.loads(files[f"edits/{eid}.json"])["state"] == "withdrawn"

    made, files = wrote(apart, "note", lambda: review.add_note(place, agent, "The guide is ready for a second look."))
    nid = made["note"]
    assert json.loads(files[f"notes/{nid}.json"])["text"] == "The guide is ready for a second look."
    _, files = wrote(apart, "note", lambda: review.change_note(place, eva, nid, "The guide had its second look."))
    assert json.loads(files[f"notes/{nid}.json"])["changedBy"] == REVIEWER
    _, files = wrote(apart, "note", lambda: review.remove_note(place, agent, nid))
    assert f"notes/{nid}.json" not in files

    spec = review.spec_of({"name": "Check the guide", "python": "3.12", "requirements": []})
    made, files = wrote(apart, "spec", lambda: review.add_spec(place, eva, spec))
    sid = made["spec"]
    _, files = wrote(apart, "spec", lambda: review.change_spec(place, eva, sid, spec | {"python": "3.13"}))
    assert json.loads(files[f"specs/{sid}.json"])["python"] == "3.13"
    _, files = wrote(apart, "spec", lambda: review.remove_spec(place, eva, sid))
    assert f"specs/{sid}.json" not in files

    made, files = wrote(apart, "base", lambda: review.change_base(place, agent, "release"))
    assert made["base"] == json.loads(files["review.json"])["base"] == "release"
    shown = st.approval_over(name_of(apart))
    wrote(apart, "post", lambda: review.post_all(place, eva, "approve", None, showed=shown))
    wrote(apart, "remote", lambda: review.set_remote(place, agent, g.ORIGIN, g.BRANCH))
    _, files = wrote(apart, "ready", lambda: review.ready(place, agent))
    assert events(files, "conversation")[-1]["type"] == "ready"

    assert review.state_view(place, review.load(place))["status"] == "ready"
    assert_untouched(root, clone)


def test_post_all_writes_the_drafts_into_the_store(apart, isolated):
    place = place_of(apart)
    eva, _ = writers()
    root = apart.repo.root
    head = g.head(apart.repo.worktree)
    opening = g.version_of(apart.store, apart.ref)
    on_file = {"path": "doc.md", "side": "new", **lines(TROUBLESHOOTING), "commit": head}
    fifth = g.NOTES_ON_BRANCH + "epsilon\n"
    clone, store = held(root), held(apart.store)

    thread = review.add_draft(place, eva, review.action_of({"kind": "thread", "anchor": on_file, "body": "Name it."}))
    review.add_draft(place, eva, review.action_of({"kind": "edit", "path": "notes.txt", "commit": head, "text": fifth}))
    review.add_draft(place, eva, review.action_of({"kind": "describe", "text": DESCRIBED}))
    dropped = review.add_draft(place, eva, review.action_of({"kind": "reply", "thread": "conversation", "body": "Not this one."}))
    review.change_draft(place, eva, thread["id"], review.action_of({"kind": "thread", "anchor": on_file, "body": "Name the section for what goes wrong."}))
    review.drop_draft(place, dropped["id"])

    drafts = json.loads((isolated.drafts_dir / f"{opening}.json").read_text())
    assert [d["kind"] for d in drafts] == ["thread", "edit", "describe"]
    assert (drafts[0]["kept"], drafts[1]["kept"]) == ({"lines": ["## Troubleshooting"]}, {"mode": "100644", "base": g.NOTES_ON_BRANCH})
    shown = review.review_view(name_of(apart))["drafts"]
    assert (shown[0]["position"], shown[1]["current"]) == (lines(TROUBLESHOOTING), True)
    assert_untouched(apart.store, store)

    _, files = wrote(apart, "post", lambda: review.post_all(place, eva, "comment", "Three things."))

    (tid,) = [path.removeprefix("threads/").removesuffix(".jsonl") for path in files if path.startswith("threads/") and path != "threads/conversation.jsonl"]
    assert [e.get("body") for e in events(files, tid)] == [None, "Name the section for what goes wrong."]
    (eid,) = [path.removeprefix("edits/").removesuffix(".json") for path in files if path.startswith("edits/") and path.endswith(".json")]
    assert (files[f"edits/{eid}.base"], files[f"edits/{eid}.text"], files["PR.md"]) == (g.NOTES_ON_BRANCH, fifth, DESCRIBED)
    assert g.tree_files(apart.store, apart.ref)[f"edits/{eid}.base"] == g.tree_files(root, head)["notes.txt"]
    assert events(files, "conversation")[-1] | {"at": None} == {"type": "verdict", "author": REVIEWER, "role": "reviewer", "at": None, "verdict": "comment", "summary": "Three things."}
    assert json.loads((isolated.drafts_dir / f"{opening}.json").read_text()) == []
    assert_untouched(root, clone)


def test_an_edit_is_made_in_the_store_and_pull_applies_it_in_the_clone(apart):
    place = place_of(apart)
    eva, agent = writers()
    root, worktree = apart.repo.root, apart.repo.worktree
    head = g.head(worktree)
    text = g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "The last paragraph ends it.")
    base, after = sf.blob_id(g.DOC_ON_BRANCH.encode()), sf.blob_id(text.encode())
    clone = held(root)

    made, files = wrote(apart, "edit", lambda: review.act(place, eva, "edit", review.action_of({"kind": "edit", "path": "doc.md", "commit": head, "text": text})))

    eid = made["edit"]
    assert json.loads(files[f"edits/{eid}.json"]) | {"at": None} == {"author": REVIEWER, "at": None, "commit": head, "path": "doc.md", "state": "pending", "seq": 1, "change": "edit"}
    assert (files[f"edits/{eid}.base"], files[f"edits/{eid}.text"]) == (g.DOC_ON_BRANCH, text)
    assert f"index {base}..{after} 100644" in files[f"edits/{eid}.patch"]
    assert g.has_object(apart.store, base) and g.has_object(apart.store, after)
    assert_untouched(root, clone)

    outcomes, files = wrote(apart, "pull", lambda: review.pull(place, worktree, agent))

    assert [(o["id"], o["outcome"], o["state"]) for o in outcomes] == [(eid, "taken", "taken")]
    assert {key: json.loads(files[f"edits/{eid}.json"])[key] for key in ("state", "takenHead")} == {"state": "taken", "takenHead": head}
    assert (worktree / "doc.md").read_text() == text
    assert g.status(worktree) == "M  doc.md\n"
    objects, refs = clone
    assert g.objects(root) - objects == {after}
    assert g.refs(root) == refs


def test_pull_writes_the_base_blob_into_the_clone_for_the_three_way_merge(apart):
    place = place_of(apart)
    eva, agent = writers()
    root, worktree = apart.repo.root, apart.repo.worktree
    lost = g.head(worktree)
    start = g.merge_base(root, "main", lost)
    text = g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "The last paragraph ends it.")
    eid = review.act(place, eva, "edit", review.action_of({"kind": "edit", "path": "doc.md", "commit": lost, "text": text}))["edit"]
    moved = g.replace_last_commit(worktree, {"doc.md": g.DOC_ON_BRANCH.replace("## Troubleshooting", "## When things go wrong")}, "Edit again, differently")
    g.prune_unreachable(root)
    base = sf.blob_id(g.DOC_ON_BRANCH.encode())
    assert not g.has_object(root, lost) and not g.has_object(root, base)
    clone = held(root)

    # The clone no longer holds the recorded head, so the pull records no other and its commit names that one, rule 354.
    outcomes, files = wrote(apart, "pull", lambda: review.pull(place, worktree, agent), (start, lost))

    assert [(o["id"], o["outcome"], o["state"]) for o in outcomes] == [(eid, "taken", "taken")]
    assert json.loads(files[f"edits/{eid}.json"])["takenHead"] == moved
    merged = text.replace("## Troubleshooting", "## When things go wrong")
    assert (worktree / "doc.md").read_text() == merged
    objects, refs = clone
    gained = g.objects(root) - objects
    assert base in gained
    assert gained <= {base, sf.blob_id(text.encode()), sf.blob_id(merged.encode())}
    assert g.refs(root) == refs


@pytest.mark.parametrize("branch", ["ahead", "landed"])
def test_done_records_the_span_from_the_clone(apart, branch):
    place = place_of(apart)
    _, agent = writers()
    root = apart.repo.root
    head = g.head(apart.repo.worktree)
    start = g.merge_base(root, "main", head)
    if branch == "landed":
        # The branch holds no change against its base now, so the span comes from the trailers of the store's commits.
        assert g.land(apart.repo, "feature") == head
    clone = held(root)

    _, files = wrote(apart, "done", lambda: review.done(place, agent), (start, head))

    record = json.loads(files["review.json"])
    assert (record["state"], record["doneBase"], record["doneHead"]) == ("done", start, head)
    view = review.review_view(name_of(apart))
    assert (view["head"], view["mergeBase"], view["status"]) == (head, start, None)
    assert [f["path"] for f in view["files"]] == CHANGED
    assert_untouched(root, clone)


def test_news_and_own_last_read_the_store(apart):
    from coduck import common

    place = place_of(apart)
    eva, agent = writers()
    root = apart.repo.root
    opening = g.commit_of(apart.store, apart.ref)
    head = g.head(apart.repo.worktree)
    asked = review.act(place, agent, "reply", review.action_of({"kind": "reply", "thread": "conversation", "body": "Is the guide clear?"}))["version"]
    answered = review.act(place, eva, "reply", review.action_of({"kind": "reply", "thread": "conversation", "body": "It is."}))["version"]
    clone, store = held(root), held(apart.store)

    news = review.news(place, g.commit_of_version(apart.store, apart.ref, asked), AGENT)

    assert [(item["commit"], item["subject"]) for item in news] == [(g.commit_of_version(apart.store, apart.ref, answered), f"reply by {REVIEWER}")]
    assert [(t["id"], [e["body"] for e in t["events"]]) for t in news[0]["threads"]] == [("conversation", ["It is."])]
    assert [item["commit"] for item in review.news(place, None, REVIEWER)] == [opening, g.commit_of_version(apart.store, apart.ref, asked)]
    assert review.head_of(place) == g.commit_of_version(apart.store, apart.ref, answered)
    assert (review.own_last(place, AGENT), review.own_last(place, "someone-else")) == (g.commit_of_version(apart.store, apart.ref, asked), opening)
    review.check_version(place, asked)
    with pytest.raises(common.Refused):
        review.check_version(place, head)
    assert review.news_view(place, None, None) == {"commits": 1, "actions": 2}
    assert review.news_view(place, answered, head) == {"commits": 0, "actions": 0}
    assert_untouched(root, clone)
    assert_untouched(apart.store, store)


def test_the_listing_entry_and_its_version(apart):
    place = place_of(apart)
    eva, _ = writers()
    root, worktree = apart.repo.root, apart.repo.worktree
    opening = g.commit_of(apart.store, apart.ref)
    on_file = {"path": "doc.md", "side": "new", **lines(TROUBLESHOOTING), "commit": g.head(worktree)}
    looked = review.act(place, eva, "thread", review.action_of({"kind": "thread", "anchor": on_file, "body": "Name the section for what goes wrong."}))["version"]
    later = g.committer_time(apart.store, g.commit_of_version(apart.store, apart.ref, looked)) + 60
    moved = g.commit_files(worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note", when=later)
    clone, store = held(root), held(apart.store)

    (entry,) = review.listing()["reviews"]

    assert {key: entry[key] for key in ("name", "opening", "version", "head", "branch", "base", "state", "status")} == {
        "name": name_of(apart),
        "opening": g.version_of(apart.store, opening),
        "version": looked,
        "head": moved,
        "branch": "feature",
        "base": "main",
        "state": "open",
        "status": "needs-input",
    }
    assert (entry["openThreads"], entry["pendingEdits"], entry["drafts"], entry["noteCount"]) == (1, 0, 0, 0)
    assert (entry["new"], entry["activity"]) == (["commits"], sf.iso(later))
    assert_untouched(root, clone)
    assert_untouched(apart.store, store)


def test_the_disk_limit_of_a_run_is_4_gib_unless_the_state_repository_sets_another(apart):
    assert runs.limits_of().disk == 4 * 1024**3

    g.git(apart.store, "config", "coduck.rundisk", "40M")

    assert runs.limits_of().disk == 40 * 1024**2


def test_a_run_reads_its_limits_from_the_state_repository_and_never_from_the_clone(apart, monkeypatch):
    for key, (in_clone, in_store) in {"coduck.runseconds": ("7", "9"), "coduck.runmemory": ("64M", "128M"), "coduck.rundisk": ("lots", "128M")}.items():
        g.git(apart.repo.root, "config", key, in_clone)
        g.git(apart.store, "config", key, in_store)
    monkeypatch.setattr(runs, "scopes", lambda: False)
    clone = held(apart.repo.root)

    found = runs.listed(name_of(apart))

    assert found["limits"] == {"seconds": 9, "memory": "128M", "scope": False}
    assert found["runs"] == []
    assert_untouched(apart.repo.root, clone)


def test_comments_take_the_state_repository_as_both(isolated, monkeypatch):
    sf.seed(isolated, sf.PRODUCTS | {f"issues/{ISSUE}.md": ISSUE_FILE})
    where = state.path()
    _, agent = writers()
    given: list[tuple[str, Any]] = []
    real_lines, real_news = review.anchored_lines, review.news

    class Positions(review.Positions):
        def __init__(self, place, *rest) -> None:
            given.append(("Positions", place))
            super().__init__(place, *rest)

    def anchored_lines(place, *rest, **named):
        given.append(("anchored_lines", place))
        return real_lines(place, *rest, **named)

    def news(place, *rest, **named):
        given.append(("news", place))
        return real_news(place, *rest, **named)

    monkeypatch.setattr(review, "Positions", Positions)
    monkeypatch.setattr(review, "anchored_lines", anchored_lines)
    monkeypatch.setattr(review, "news", news)
    first = g.line_number(ISSUE_FILE, "One line.")
    anchor = {**lines(first, first + 1), "blob": g.git(where, "rev-parse", f"{sf.MAIN}:issues/{ISSUE}.md").strip()}

    made = comments.act(agent, "issue", ISSUE, comments.action_of({"kind": "thread", "body": "On two lines.", "anchor": anchor}))
    sf.hand_commit(where, {f"issues/{ISSUE}.md": ISSUE_FILE.replace("One line.", "A new first line.\nOne line.")})
    (thread,) = comments.view("issue", ISSUE)["threads"]
    version, found = comments.news("issue", ISSUE, None, "someone-else")

    assert (thread["position"], thread["events"][0]["lines"]) == (lines(first + 1, first + 2), ["One line.", "Another line."])
    assert (version, [item["commit"] for item in found]) == (made["version"], [g.commit_of_version(where, sf.comments_ref("issues", ISSUE), made["version"])])
    assert sorted({name for name, _ in given}) == ["Positions", "anchored_lines", "news"]
    for name, place in given:
        assert isinstance(place, review.Place), name
        assert (place.store, place.ref, place.clone) == (where, comments.ref("issue", ISSUE), where), name


def test_an_edit_whose_base_cannot_be_written_into_the_clone_stays_pending_and_the_pull_goes_on(apart, monkeypatch, capsys):
    place = place_of(apart)
    eva, agent = writers()
    worktree = apart.repo.worktree
    head = g.head(worktree)
    texts = {
        "doc.md": g.DOC_ON_BRANCH.replace(LAST_PARAGRAPH, "The last paragraph ends it."),
        "calc.py": g.CALC_ON_BRANCH.replace("return a + b", "return b + a"),
        "notes.txt": g.NOTES_ON_BRANCH + "epsilon\n",
    }
    first, second, third = (review.act(place, eva, "edit", review.action_of({"kind": "edit", "path": path, "commit": head, "text": text}))["edit"] for path, text in texts.items())
    refusal = "error: unable to write the object of the base"
    real_hash, real_pull = coduck_git.hash_blob, review.pull
    pulled: list[list[dict]] = []

    def hash_blob(git_dir: Path, data: bytes) -> str:
        if Path(git_dir) == apart.clone and data == g.CALC_ON_BRANCH.encode():
            raise coduck_git.GitError(refusal)
        return real_hash(git_dir, data)

    def pull(*args: Any) -> list[dict]:
        pulled.append(real_pull(*args))
        return pulled[-1]

    monkeypatch.setattr(coduck_git, "hash_blob", hash_blob)
    monkeypatch.setattr(review, "pull", pull)
    monkeypatch.chdir(worktree)

    status = cli.pull(place, agent)

    told = capsys.readouterr()
    assert [(o["id"], o["outcome"], o.get("state"), o.get("reason")) for o in pulled[0]] == [(first, "taken", "taken", None), (second, "failed", "pending", refusal), (third, "taken", "taken", None)]
    assert {e["id"]: e["state"] for e in review.load(place).edits()} == {first: "taken", second: "pending", third: "taken"}
    assert status == 1
    assert told.out == f"took edit {first} of doc.md by {REVIEWER} into the worktree and its index\ntook edit {third} of notes.txt by {REVIEWER} into the worktree and its index\n"
    assert told.err == f"edit {second} of calc.py by {REVIEWER} was not taken in, so it stays pending: {refusal}\n"
    assert ((worktree / "doc.md").read_text(), (worktree / "calc.py").read_text(), (worktree / "notes.txt").read_text()) == (texts["doc.md"], g.CALC_ON_BRANCH, texts["notes.txt"])


def test_the_server_writes_under_the_web_user_of_the_store_and_the_page_shows_that_name(apart, monkeypatch, tmp_path):
    # Every test names the web user in git's environment, which outranks a repository's own configuration.
    monkeypatch.delenv("GIT_CONFIG_COUNT")
    g.git(apart.store, "config", "coduck.webuser", "Store Eva")
    g.git(apart.repo.root, "config", "coduck.webuser", "Clone Eva")
    before = g.commit_of(apart.store, apart.ref)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), serving.Handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    client = Server(tmp_path / "in-process")
    client.port = httpd.server_port
    try:
        client.act_ok(name_of(apart), "direct", "reply", thread="conversation", body="Read the guide again.")
        shown = client.review(name_of(apart))
    finally:
        httpd.shutdown()
        httpd.server_close()

    written = g.commit_info(apart.store, apart.ref)
    assert (written.parents, written.author_name, written.message.partition("\n")[0]) == ([before], "Store Eva", "reply by Store Eva")
    assert events(texts(apart, written.sha), "conversation")[-1]["author"] == "Store Eva"
    assert shown["reviewer"] == "Store Eva"


def test_the_model_imports_no_module_that_runs_git():
    """Rule 365: of CoDuck's modules the model imports common alone, and common imports git, so the model reaches git
    neither by an import of its own nor through common: it imports no module that starts a process, and names neither
    common's git nor a function or class of common that runs git, itself or through another of common's, under
    whatever name an import binds it to and in the dotted form alike."""
    import ast

    folder = Path(review.__file__).parent
    model_tree = ast.parse((folder / "model.py").read_text())
    common_tree = ast.parse((folder / "common.py").read_text())
    imported: set[str] = set()
    bound: dict[str, str] = {}
    for node in ast.walk(model_tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name)
                bound[alias.asname or alias.name.partition(".")[0]] = alias.name if alias.asname else alias.name.partition(".")[0]
        elif isinstance(node, ast.ImportFrom):
            package = ".".join(part for part in ("coduck" if node.level else "", node.module or "") if part)
            for alias in node.names:
                imported.add(f"coduck.{alias.name}" if package == "coduck" else package)
                bound[alias.asname or alias.name] = f"{package}.{alias.name}"
    reached = set(bound.values())
    for node in ast.walk(model_tree):
        chain: list[str] = []
        root = node
        while isinstance(root, ast.Attribute):
            chain.insert(0, root.attr)
            root = root.value
        if chain and isinstance(root, ast.Name) and root.id in bound:
            reached.add(".".join([bound[root.id], *chain]))
    named = {node.name: {n.id for n in ast.walk(node) if isinstance(n, ast.Name)} for node in common_tree.body if isinstance(node, ast.FunctionDef | ast.ClassDef)}
    running = {"git"}
    while more := {name for name, names in named.items() if names & running} - running:
        running |= more
    forbidden = ["coduck.git", *(f"coduck.common.{name}" for name in running)]

    assert {name for name in imported if name.partition(".")[0] == "coduck"} <= {"coduck.common"}
    assert {name.partition(".")[0] for name in imported} & {"subprocess", "os", "pty", "multiprocessing"} == set()
    assert "settings" in running
    assert [path for path in sorted(reached) if any(path == f or path.startswith(f"{f}.") for f in forbidden)] == []


# What runs git as the user typed it, for the wrapper commands alone, rule 468.
AS_TYPED = {"passed", "clone_passed"}
MODULES = Path(review.__file__).parent
# The modules of the GitHub sync, rule 581.
SYNC = ("syncconfig", "syncvalues", "syncplan", "syncdb", "syncstores", "syncgithub", "syncrun", "synccommands")
# The order in which the modules may import each other, as the entry of common.py in LAYOUT.md gives it.
ORDER = (
    "git",
    "common",
    "names",
    "model",
    "tasks",
    "actions",
    "state",
    "clones",
    "assets",
    "pins",
    "issues",
    "review",
    "links",
    "comments",
    "watch",
    "remote",
    "migrations",
    "runs",
    "server",
    "wrappers",
    "gh",
    *SYNC,
    "herdr",
    "upgrade",
    "cli",
)
# The files of the package that no module imports: the package itself, its start as a module, and the driver of a
# run, which is started as a file.
NEVER_IMPORTED = {"__init__", "__main__", "driver"}


def module_tree(name: str) -> ast.Module:
    return ast.parse((MODULES / f"{name}.py").read_text())


def imported_modules(name: str) -> set[str]:
    """The modules of CoDuck that the module named imports, anywhere in its file and in any form of import."""
    found: set[str] = set()
    for node in ast.walk(module_tree(name)):
        if isinstance(node, ast.Import):
            found |= {alias.name.split(".")[1] for alias in node.names if alias.name.startswith("coduck.")}
        elif isinstance(node, ast.ImportFrom):
            source = f"coduck.{node.module}" if node.level and node.module else "coduck" if node.level else node.module or ""
            if source == "coduck":
                found |= {alias.name for alias in node.names}
            elif source.startswith("coduck."):
                found.add(source.split(".")[1])
    return {module for module in found if (MODULES / f"{module}.py").is_file()}


def reached_modules(name: str) -> set[str]:
    """The module named and every module of CoDuck it imports, itself or through another."""
    seen: set[str] = set()
    waiting = [name]
    while waiting:
        module = waiting.pop()
        if module not in seen:
            seen.add(module)
            waiting += imported_modules(module)
    return seen


def named_as_typed(name: str) -> set[str]:
    """Which of git.passed and git.clone_passed the module named names: through a name an import binds to coduck.git,
    in the dotted form coduck.git, or by a name an import from coduck.git binds; in git.py itself, by its own name
    outside the two functions."""
    tree = module_tree(name)
    as_git: set[str] = set()
    as_function: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            source = f"coduck.{node.module}" if node.level and node.module else "coduck" if node.level else node.module or ""
            for alias in node.names:
                if source == "coduck" and alias.name == "git":
                    as_git.add(alias.asname or alias.name)
                elif source == "coduck.git" and alias.name in AS_TYPED:
                    as_function[alias.asname or alias.name] = alias.name
    if name == "git":
        as_function |= {function: function for function in AS_TYPED}
    inside = {id(node) for function in ast.walk(tree) if name == "git" and isinstance(function, ast.FunctionDef) and function.name in AS_TYPED for node in ast.walk(function)}
    found: set[str] = set()
    for node in ast.walk(tree):
        if id(node) in inside:
            continue
        if isinstance(node, ast.Attribute) and node.attr in AS_TYPED:
            held = node.value
            if (isinstance(held, ast.Name) and held.id in as_git) or (isinstance(held, ast.Attribute) and held.attr == "git" and isinstance(held.value, ast.Name) and held.value.id == "coduck"):
                found.add(node.attr)
        elif isinstance(node, ast.Name) and node.id in as_function:
            found.add(as_function[node.id])
    return found


# The names of the log of actions and of the copy it is written anew by, rules 380 and 384.
LOG_FILES = ("actions.log", "actions.log.new")
# The events of the audit hooks of Python that name a file a process opens, renames, truncates or removes.
FILE_EVENTS = ("open", "os.rename", "os.truncate", "os.remove")
# Where the audit hook notes, while a test watches, each event on the log and the module of CoDuck that caused it.
WATCHING: list[list[tuple[str, str]]] = []
HOOKED: list[bool] = []


def audited(event: str, args: tuple) -> None:
    if not WATCHING or event not in FILE_EVENTS:
        return
    named = [os.fsdecode(arg) for arg in args[:2] if isinstance(arg, str | bytes | os.PathLike)]
    if not any(Path(path).name in LOG_FILES for path in named):
        return
    frame = sys._getframe(1)
    while frame is not None and Path(frame.f_code.co_filename).parent != MODULES:
        frame = frame.f_back
    WATCHING[-1].append((event, "no module of CoDuck" if frame is None else Path(frame.f_code.co_filename).name))


def strings_outside_docstrings(tree: ast.Module) -> list[str]:
    """Every string constant of the module but its docstrings."""
    docstrings = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) and node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)
    }
    return [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings]


def test_nothing_but_actions_reads_or_writes_the_log(apart):
    """Rule 380: actions.py is the one module that reads or writes the log of actions. No other module of CoDuck names
    its file, or the file it is written anew by, in a string that is no docstring; and while writes of both sides and
    reads of a review run in this process, every open, rename, truncation or removal of either file is made from
    actions.py, and the writes did open the log."""
    place = place_of(apart)
    eva, agent = writers()
    naming = sorted(path.name for path in MODULES.glob("*.py") if path.name != "actions.py" and any(name in text for text in strings_outside_docstrings(ast.parse(path.read_text())) for name in LOG_FILES))
    if not HOOKED:
        sys.addaudithook(audited)
        HOOKED.append(True)
    WATCHING.append([])
    try:
        review.act(place, eva, "reply", review.action_of({"kind": "reply", "thread": "conversation", "body": "Read it again."}))
        nid = review.add_note(place, agent, "Waits for the second look.")["note"]
        review.change_note(place, eva, nid, "Had its second look.")
        review.listing()
        review.review_view(name_of(apart))
        sf.coduck_module("actions").pending(apart.ref)
    finally:
        seen = WATCHING.pop()

    assert naming == []
    assert seen, "no write opened the log of actions"
    assert sorted({module for _, module in seen}) == ["actions.py"], seen


def test_the_server_never_reaches_what_runs_git_or_gh_as_typed():
    """Rules 468, 548 and 581: only a person or an agent runs the wrapper commands and the integrations. The command
    reaches wrappers, which names both git.passed and git.clone_passed, and the modules of the integrations, gh and
    herdr; the server imports none of them and no module of the GitHub sync, neither itself nor through any module it
    imports, and no module it reaches names either of the two, git.py outside the two functions among them."""
    served = reached_modules("server")
    commanded = reached_modules("cli")

    assert [module for module in ("wrappers", "gh", "herdr") if module not in commanded] == []
    assert named_as_typed("wrappers") == AS_TYPED
    assert "cli" not in served
    assert [module for module in SYNC if not (MODULES / f"{module}.py").is_file()] == []
    assert [module for module in ("wrappers", "gh", "herdr", *SYNC) if module in served] == []
    assert {module: named for module in sorted(served) if (named := named_as_typed(module))} == {}


def test_a_module_imports_only_modules_before_it_in_the_order_of_the_layout():
    """Every module of the package but the three that nothing imports stands once in the order, a module imports only
    modules that stand before it there, anywhere in its file, and LAYOUT.md gives that same order in the entry of
    common.py."""
    layout = (MODULES.parents[1] / "LAYOUT.md").read_text()
    sentence = layout.partition("a module imports only those before it in the order")[2].partition(".\n")[0]
    modules = sorted(path.stem for path in MODULES.glob("*.py") if path.stem not in NEVER_IMPORTED)
    place = {module: at for at, module in enumerate(ORDER)}

    assert sorted(ORDER) == modules
    assert re.findall(r"`(\w+)`", sentence) == list(ORDER)
    assert {module: later for module in ORDER if (later := sorted(found for found in imported_modules(module) if place.get(found, len(ORDER)) >= place[module]))} == {}


def test_the_states_the_github_sync_repeats_are_those_of_an_issue():
    """syncvalues is pure and cannot import issues, so it repeats the seven states of an issue, in their order. Its
    built-in table names each of those states once on the local side and each issue status once on the side of
    GitHub."""
    from coduck import issues, syncvalues

    assert syncvalues.STATES == issues.ISSUE_STATES
    assert sorted(value for row in syncvalues.BUILT_IN for value in row.local) == sorted(issues.ISSUE_STATES)
    assert sorted(value for row in syncvalues.BUILT_IN for value in row.github) == sorted(syncvalues.STATUSES)
