"""Rules 5 and 6: only the agent moves its branch, and a suggestion is an edit offered in a thread."""

from datetime import datetime

import gitfixtures as g
import gitstarts as gs
import statefixtures as sf
from conftest import AGENT, REVIEWER

TROUBLESHOOTING = (21, 22)


def pending_edit(server, repo, name: str, path: str, text: str) -> str:
    """Has Eva edit a file of the branch in direct mode and returns the edit's id."""
    head = g.head(repo.worktree)
    server.act_ok(name, "direct", "edit", path=path, commit=head, text=text)
    (edit,) = [e["id"] for e in server.review(name)["edits"] if e["path"] == path and e["state"] == "pending"]
    return edit


def test_description_edit_takes_effect_when_it_reaches_git(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    branch_before = g.rev_parse(repo.root, "feature")
    drafted = g.DESCRIPTION + "\nA paragraph Eva drafted.\n"
    direct = g.DESCRIPTION + "\nA paragraph Eva wrote at once.\n"

    scratch = server.act(name, "scratch", "describe", text=drafted)

    assert scratch.ok, scratch.body
    assert g.read_review(store, name).description == g.DESCRIPTION
    assert server.review(name)["description"] == g.DESCRIPTION

    posted = server.post_all(name, "comment")

    assert posted.ok, posted.body
    assert g.read_review(store, name).description == drafted
    assert server.review(name)["description"] == drafted
    shown = coduck(repo.worktree, "review", "show")
    assert shown.status == 0, shown.err
    assert "A paragraph Eva drafted." in shown.out

    before_direct = g.rev_parse(store, g.review_ref(name))
    written = server.act(name, "direct", "describe", text=direct)

    assert written.ok, written.body
    assert g.commit_info(store, g.review_ref(name)).parents == [before_direct]
    assert g.read_review(store, name).description == direct
    assert g.rev_parse(repo.root, "feature") == branch_before
    assert g.status(repo.worktree) == ""


def test_file_edit_changes_no_branch(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    ref = g.review_ref(name)
    head = g.head(repo.worktree)
    edited = g.CALC_ON_BRANCH.replace("return a + b", "return sum((a, b))")
    refs_before, stored_before = g.refs(repo.root), g.refs(store)

    written = server.act(name, "direct", "edit", path="calc.py", commit=head, text=edited)

    assert written.ok, written.body
    stored_after = g.refs(store)
    assert g.refs(repo.root) == refs_before
    assert {n: sha for n, sha in stored_after.items() if n != ref} == {n: sha for n, sha in stored_before.items() if n != ref}
    assert stored_after[ref] != stored_before[ref]
    assert g.status(repo.worktree) == ""
    assert (repo.worktree / "calc.py").read_text() == g.CALC_ON_BRANCH
    review = g.read_review(store, name)
    (edit,) = review.edits
    assert review.edits[edit]["state"] == "pending"
    assert review.edits[edit]["path"] == "calc.py"
    assert review.edits[edit]["commit"] == head
    assert review.edits[edit]["author"] == REVIEWER
    datetime.fromisoformat(review.edits[edit]["at"])
    assert g.apply_patch(repo.root, head, review.patches[edit], "calc.py") == edited
    listed = server.review(name)["edits"]
    assert [(e["id"], e["path"], e["author"], e["state"], e["patch"]) for e in listed] == [
        (edit, "calc.py", REVIEWER, "pending", review.patches[edit])
    ]


def test_pull_refuses_a_dirty_worktree(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    edit = pending_edit(server, repo, name, "doc.md", g.DOC_ON_BRANCH.replace("a status other than zero.", "status 1."))
    head = g.head(repo.worktree)
    (repo.worktree / "notes.txt").write_text(g.NOTES_ON_BRANCH + "uncommitted\n")

    refused = coduck(repo.worktree, "review", "pull")

    assert refused.status == 1
    assert refused.err.strip()
    assert g.head(repo.worktree) == head
    assert (repo.worktree / "notes.txt").read_text() == g.NOTES_ON_BRANCH + "uncommitted\n"
    assert (repo.worktree / "doc.md").read_text() == g.DOC_ON_BRANCH
    assert g.read_review(store, name).edits[edit]["state"] == "pending"

    g.discard_changes(repo.worktree, "notes.txt")
    (repo.worktree / "untracked.txt").write_text("not part of any commit\n")
    pulled = coduck(repo.worktree, "review", "pull")

    assert pulled.status == 0, pulled.err
    assert g.read_review(store, name).edits[edit]["state"] == "taken"
    assert (repo.worktree / "untracked.txt").read_text() == "not part of any commit\n"
    assert "untracked.txt" not in g.tree_files(repo.root, "feature")


def test_pull_applies_the_edits_without_committing(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    doc = g.DOC_ON_BRANCH.replace("a status other than zero.", "status 1.")
    calc = g.CALC_ON_BRANCH.replace("return a + b", "return sum((a, b))")
    doc_edit = pending_edit(server, repo, name, "doc.md", doc)
    calc_edit = pending_edit(server, repo, name, "calc.py", calc)
    head = g.head(repo.worktree)
    ref_before = g.rev_parse(store, g.review_ref(name))
    g.forget_identity(repo.root)
    assert sf.settings(store, ["user.name", "user.email"]) == {}

    pulled = coduck(repo.worktree, "review", "pull")

    assert pulled.status == 0, pulled.err
    assert g.head(repo.worktree) == head
    assert (repo.worktree / "doc.md").read_text() == doc
    assert (repo.worktree / "calc.py").read_text() == calc
    assert g.status(repo.worktree) == "M  calc.py\nM  doc.md\n"
    review = g.read_review(store, name)
    assert review.edits[doc_edit]["state"] == "taken"
    assert review.edits[calc_edit]["state"] == "taken"
    assert ref_before in g.history(store, g.review_ref(name))
    assert g.commit_info(store, g.review_ref(name)).author_name == AGENT


def test_pull_clash_leaves_conflict_markers_and_marks_taken(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    edit = pending_edit(server, repo, name, "doc.md", g.DOC_ON_BRANCH.replace("in its own worktree.", "in a worktree of its own."))
    g.commit_files(repo.worktree, {"doc.md": g.DOC_ON_BRANCH.replace("in its own worktree.", "in a fresh worktree.")}, "Say fresh")
    head = g.head(repo.worktree)

    pulled = coduck(repo.worktree, "review", "pull")

    assert pulled.status == 1
    text = (repo.worktree / "doc.md").read_text()
    assert "<<<<<<<" in text and "=======" in text and ">>>>>>>" in text
    assert "in a worktree of its own." in text
    assert "in a fresh worktree." in text
    assert g.head(repo.worktree) == head
    assert g.read_review(store, name).edits[edit]["state"] == "taken"


def test_pull_that_cannot_apply_leaves_the_edit_pending(repo, coduck, start_server, isolated, note):
    # A server whose sync takes no turn, since a turn records the head the branch moves to, rule 354, beside the pull.
    server = start_server(argv=gs.quiet_server())
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    edit = pending_edit(server, repo, name, "notes.txt", g.NOTES_ON_BRANCH + "epsilon\n")
    g.commit_files(repo.worktree, {"notes.txt": None}, "Drop the notes")
    head = g.head(repo.worktree)
    ref_before = g.rev_parse(store, g.review_ref(name))

    pulled = coduck(repo.worktree, "review", "pull")

    assert "notes.txt" in pulled.out + pulled.err
    assert g.head(repo.worktree) == head
    assert g.status(repo.worktree) == ""
    review = g.read_review(store, name)
    assert review.edits[edit]["state"] == "pending"
    assert review.commit == ref_before


def test_apply_suggestion_makes_a_pending_edit(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head = g.head(repo.worktree)
    suggested = "When the command fails, it says why and exits with status 1."
    body = f"Shorter, please.\n\n```suggestion\n{suggested}\n```"
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body=body)
    before = g.rev_parse(store, g.review_ref(name))

    applied = server.act(name, "direct", "apply", thread=tid, message=0)

    assert applied.ok, applied.body
    assert g.commit_info(store, g.review_ref(name)).parents == [before]
    review = g.read_review(store, name)
    (edit,) = review.edits
    assert review.edits[edit]["state"] == "pending"
    assert review.edits[edit]["path"] == "doc.md"
    assert review.edits[edit]["commit"] == head
    expected = g.DOC_ON_BRANCH.replace(
        "When the command fails, it says why on its error output\nand exits with a status other than zero.\n",
        suggested + "\n",
    )
    assert g.apply_patch(repo.root, head, review.patches[edit], "doc.md") == expected
    assert review.threads[tid][-1]["type"] == "apply"
    assert review.threads[tid][-1]["message"] == next(event["id"] for event in review.threads[tid] if event["type"] == "message")
    assert server.thread(name, tid)["events"][-1]["type"] == "apply"
    assert g.rev_parse(repo.root, "feature") == head
