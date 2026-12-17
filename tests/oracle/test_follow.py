"""Rule 62: a comment being written, and a drafted one, sit where the posted thread would."""

from urllib.parse import urlencode

import gitfixtures as g
import gitstarts as gs
import statefixtures as sf
from conftest import Server

TROUBLESHOOTING = (21, 22)
REMOVED = "Run the command in a worktree."
ABOVE = ("# Field guide\n", "# Field guide\n\nVersion two of the guide.\n")
SPLIT = ("in its own worktree. Read", "in its own worktree.\nRead")
FOURTH = "The notes gain a fourth item."
READING = {"position", "place", "version", "head", "mergeBase"}


def lines(first: int, last: int) -> dict:
    return {"startLine": first, "endLine": last}


def rewritten(text: str, *changes: tuple[str, str]) -> str:
    for old, new in changes:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text


def place_of(server, name: str, query: dict):
    return server.get(f"/api/reviews/{name}/place?{urlencode(query)}")


def state_of(server, name: str) -> dict:
    """The head, merge base and version of the review as the page reads them, which a request for a place names."""
    review = server.review(name)
    return {"head": review["head"] or "", "mergeBase": review["mergeBase"] or "", "version": review["version"]}


def answered(server, name: str, anchor: dict, state: dict) -> dict:
    resp = place_of(server, name, anchor | state)
    assert resp.status == 200, resp.body
    return resp.json


def state_files(isolated) -> dict:
    return {path: path.read_bytes() for path in sorted(isolated.state.rglob("*")) if path.is_file()}


MALFORMED = {
    "no side": {"path": "doc.md", "startLine": "1", "endLine": "1"},
    "a side that is none": {"path": "doc.md", "side": "both", "startLine": "1", "endLine": "1"},
    "line 0": {"path": "doc.md", "side": "new", "startLine": "0", "endLine": "1"},
    "lines backwards": {"path": "doc.md", "side": "new", "startLine": "3", "endLine": "2"},
    "a line that is no number": {"path": "doc.md", "side": "new", "startLine": "one", "endLine": "1"},
    "a negative line": {"path": "doc.md", "side": "new", "startLine": "-1", "endLine": "1"},
    "a short commit": {"path": "doc.md", "side": "new", "startLine": "1", "endLine": "1", "commit": "abc1234"},
    "the old side of the description": {"side": "old", "startLine": "1", "endLine": "1"},
    "a path out of the repo": {"path": "../doc.md", "side": "new", "startLine": "1", "endLine": "1"},
    "an empty path": {"path": "", "side": "new", "startLine": "1", "endLine": "1"},
    "a field it does not take": {"path": "doc.md", "side": "new", "startLine": "1", "endLine": "1", "body": "Hello."},
    "lines the file does not have": {"path": "doc.md", "side": "new", "startLine": "1", "endLine": "99"},
    "a file the commit does not have": {"path": "nowhere.md", "side": "new", "startLine": "1", "endLine": "1"},
    "a description commit that is no version of the review": {"side": "new", "startLine": "1", "endLine": "1"},
    "a line number of five thousand digits": {"path": "doc.md", "side": "new", "startLine": "1", "endLine": "9" * 5000},
}


def test_the_place_of_an_anchor_is_read_without_writing(repo, coduck, start_server, note, isolated):
    # A server whose sync takes no turn, so that it pushes nothing and records no head the branch moved to, rule 354.
    server = start_server(argv=gs.quiet_server())
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    first = g.head(repo.worktree)
    written_on = server.review(name)["descriptionBlob"]
    merge_base = g.merge_base(repo.root, "main", "feature")
    removed = g.line_number(g.DOC, REMOVED)
    fourth = g.line_number(g.DESCRIPTION, FOURTH)
    anchors = {
        "moved": Server.anchor("doc.md", "new", TROUBLESHOOTING, first),
        "changed": Server.anchor("doc.md", "new", (16, 16), first),
        "deleted": Server.anchor("notes.txt", "new", (4, 4), first),
        "in a removed file": Server.anchor("calc.py", "new", (13, 13), first),
        "on the description, moved": Server.anchor(None, "new", (3, 4), blob=written_on),
        "on the description, changed": Server.anchor(None, "new", (fourth, fourth), blob=written_on),
        "on removed lines": Server.anchor("doc.md", "old", (removed, removed), merge_base),
    }
    threads = {what: server.new_thread(name, path=a.get("path"), side=a["side"], lines=(a["startLine"], a["endLine"]), commit=a.get("commit"), blob=a.get("blob"), body=f"Posted {what}.") for what, a in anchors.items()}
    server.act_ok(name, "scratch", "reply", thread="conversation", body="A draft that stays.")
    before = state_of(server, name)
    g.commit_files(
        repo.worktree,
        {"doc.md": rewritten(g.DOC_ON_BRANCH, ABOVE, SPLIT), "notes.txt": g.NOTES, "calc.py": None},
        "Add a version line, split a sentence, drop delta and the calculator",
    )
    coduck.ok(repo.worktree, "review", "text", note(rewritten(g.DESCRIPTION, (f"# {g.TITLE}\n", f"# {g.TITLE}\n\nA first paragraph.\n"), ("a fourth item.", "a fifth item."))))
    gone = g.commit_files(repo.worktree, {"extra.txt": "one\n"}, "Add a file")
    g.replace_last_commit(repo.worktree, {"extra.txt": "two\n"}, "Add a file")
    g.prune_unreachable(repo.root)
    assert not g.has_object(repo.root, gone)
    elsewhere = g.commit_on_main(repo, {"elsewhere.txt": "elsewhere\n"}, "Add a file on main only")
    head = g.head(repo.worktree)
    version = g.version_of(store, g.review_ref(name))
    now = state_of(server, name)
    assert now == {"head": head, "mergeBase": merge_base, "version": version}
    anchors |= {
        "on old lines of another commit": Server.anchor("doc.md", "old", (16, 16), first),
        "unchanged at the head": Server.anchor("doc.md", "new", (24, 25), head),
        "on a commit that is gone": Server.anchor("extra.txt", "new", (1, 1), gone),
        "on a commit that never was": Server.anchor("extra.txt", "new", (1, 1), "0" * 40),
    }
    malformed = {case: urlencode({"commit": head} | now | fields) for case, fields in MALFORMED.items()}
    on_doc = Server.anchor("doc.md", "new", (1, 1), head)
    malformed |= {
        "a field given twice": urlencode(on_doc | now) + "&startLine=2",
        "a blob named as the commit": urlencode(on_doc | now | {"commit": g.git(repo.root, "rev-parse", f"{head}:doc.md").strip()}),
        "a tree named as the commit": urlencode(on_doc | now | {"commit": g.git(repo.root, "rev-parse", f"{head}^{{tree}}").strip()}),
        "no state named": urlencode(on_doc),
        "a head named short": urlencode(on_doc | now | {"head": head[:7]}),
        "a head the branch never had": urlencode(on_doc | now | {"head": elsewhere}),
        "a merge base the review never had": urlencode(on_doc | now | {"mergeBase": head}),
        "a version the review never had": urlencode(on_doc | now | {"version": head}),
        # A new thread on the description names a text it had, rule 353, so its place is asked on no other.
        "the description on a text it never had": urlencode(Server.anchor(None, "new", (1, 1), blob=g.git(repo.root, "rev-parse", f"{head}:doc.md").strip()) | now),
        "the description by a commit": urlencode(Server.anchor(None, "new", (1, 1), gone) | now),
    }
    refs_before = (g.refs(repo.root), g.refs(store))
    state_before = state_files(isolated)

    found = {what: answered(server, name, anchor, now) for what, anchor in anchors.items()}
    earlier = {what: answered(server, name, anchors[what], before) for what in ("moved", "changed", "on the description, moved")}
    refused = {case: server.get(f"/api/reviews/{name}/place?{query}") for case, query in malformed.items()}

    assert {what: set(answer) for what, answer in found.items()} == {what: READING for what in anchors}
    assert {what: (answer["version"], answer["head"], answer["mergeBase"]) for what, answer in found.items()} == {what: (version, head, merge_base) for what in anchors}
    assert {what: (answer["position"], answer["version"], answer["head"]) for what, answer in earlier.items()} == {
        "moved": (lines(*TROUBLESHOOTING), before["version"], first),
        "changed": (lines(16, 16), before["version"], first),
        "on the description, moved": (lines(3, 4), before["version"], first),
    }
    assert {what: (answer["position"], answer["place"]) for what, answer in found.items()} == {
        "moved": (lines(24, 25), lines(24, 25)),
        "changed": (None, lines(18, 19)),
        "deleted": (None, lines(3, 3)),
        "in a removed file": (None, None),
        "on the description, moved": (lines(5, 6), lines(5, 6)),
        "on the description, changed": (None, lines(fourth + 2, fourth + 2)),
        "on removed lines": (lines(removed, removed), lines(removed, removed)),
        "on old lines of another commit": (None, None),
        "unchanged at the head": (lines(24, 25), lines(24, 25)),
        "on a commit that is gone": (None, None),
        "on a commit that never was": (None, None),
    }
    shown = {t["id"]: (t["position"], t["place"]) for t in server.review(name)["threads"]}
    assert {what: shown[tid] for what, tid in threads.items()} == {what: (found[what]["position"], found[what]["place"]) for what in threads}
    assert {case: (resp.status, bool(resp.json["error"])) for case, resp in refused.items()} == {case: (400, True) for case in malformed}
    assert ((g.refs(repo.root), g.refs(store)), state_files(isolated)) == (refs_before, state_before)


def test_a_drafted_thread_has_a_place(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    first = g.head(repo.worktree)
    written_on = server.review(name)["descriptionBlob"]
    fourth = g.line_number(g.DESCRIPTION, FOURTH)
    drafted = {
        "moved": Server.anchor("doc.md", "new", TROUBLESHOOTING, first),
        "changed": Server.anchor("doc.md", "new", (16, 16), first),
        "in a removed file": Server.anchor("calc.py", "new", (13, 13), first),
        "on the description": Server.anchor(None, "new", (fourth, fourth), blob=written_on),
    }
    ids = {what: server.act_ok(name, "scratch", "thread", anchor=anchor, body=f"Drafted {what}.").json["id"] for what, anchor in drafted.items()}
    g.commit_files(repo.worktree, {"doc.md": rewritten(g.DOC_ON_BRANCH, ABOVE, SPLIT), "calc.py": None}, "Add a version line, split a sentence and drop the calculator")
    coduck.ok(repo.worktree, "review", "text", note(rewritten(g.DESCRIPTION, (f"# {g.TITLE}\n", f"# {g.TITLE}\n\nA first paragraph.\n"), ("a fourth item.", "a fifth item."))))

    drafts = {d["id"]: d for d in server.drafts(name)}

    assert {what: (drafts[did]["position"], drafts[did].get("place", "none given")) for what, did in ids.items()} == {
        "moved": (lines(24, 25), lines(24, 25)),
        "changed": (None, lines(18, 19)),
        "in a removed file": (None, None),
        "on the description": (None, lines(fourth + 2, fourth + 2)),
    }
    found = {what: answered(server, name, anchor, state_of(server, name)) for what, anchor in drafted.items()}
    assert {what: (drafts[did]["position"], drafts[did]["place"]) for what, did in ids.items()} == {what: (a["position"], a["place"]) for what, a in found.items()}
