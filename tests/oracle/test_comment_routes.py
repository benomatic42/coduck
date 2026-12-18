"""The server's routes for comments on issues and projects: the view of one thing's threads, each action, the
malformed and refused ones, the summary of every thing's threads, the digest the watch gives of the comments refs,
the guards, a ref whose thing's file is gone, and that a comment is no activity of the thing it is on."""

import re

import gitfixtures as g
import statefixtures as sf
import storedfixtures as st
from conftest import AGENT, REVIEWER, VERSION

HEX16 = re.compile(r"[0-9a-f]{16}")
ISSUE = "19-wait-misses-a-comment"
TITLE = "Wait misses a comment"
TEXT = "A wait that starts before the first comment\nnever wakes when the reviewer writes one.\n\nIt should wake on the first comment too."
ISSUE_FILE = sf.issue(TITLE, state="todo", text=TEXT)
PROJECT = "1-comments-everywhere"
BRIEF = "Threads on the issues and projects of the state repository.\nEach thread follows its lines through main."
OTHER = "20-the-summary-counts-twice"
OTHER_FILE = sf.issue("The summary counts twice", state="todo")
FILES = sf.PRODUCTS | {f"issues/{ISSUE}.md": ISSUE_FILE, f"issues/{OTHER}.md": OTHER_FILE, f"projects/{PROJECT}.md": sf.project("Comments everywhere", issues=[ISSUE], text=BRIEF)}
ISSUE_PATH = f"issues/{ISSUE}.md"
ROUTE = f"/api/issues/{ISSUE}/comments"
FORK = "fork-session"
NOTHING = "0badc0de"
EMPTY = "a message holds more than space"


def seeded(isolated) -> str:
    """The state repository with the issue, another issue and the project; answers main."""
    return sf.seed(isolated, FILES)


def anchor(lines: tuple[int, int], blob: str, path: str = ISSUE_PATH) -> dict:
    return {"path": path, "side": "new", "startLine": lines[0], "endLine": lines[1], "blob": blob}


def text_at(store, commit: str, path: str = ISSUE_PATH) -> str:
    """The blob of the file at the path in the commit of main, which an anchor on its lines names, rule 353."""
    return g.git(store, "rev-parse", f"{commit}:{path}").strip()


def span(lines: tuple[int, int]) -> dict:
    return {"startLine": lines[0], "endLine": lines[1]}


def test_the_view(coduck, server, isolated, note, tmp_path):
    written_on = seeded(isolated)
    path = sf.state_path(isolated)
    whole = server.new_comment("issues", ISSUE, "Does the wait start before the ref exists?")
    quoted = server.new_comment("issues", ISSUE, "Is this the case the test misses?", anchor={"startLine": 7, "endLine": 8, "blob": text_at(path, written_on)}, quote="never wakes")
    coduck.ok(tmp_path, "issue", "reply", "19", quoted, note("Yes: no test starts the wait first."))
    coduck.ok(tmp_path, "issue", "comment", "-l", "10", "19", note("And this line says what it should do."))
    server.comment("issues", ISSUE, "resolve", thread=whole).expect_ok()
    server.put(f"/api/issues/{ISSUE}/title", {"value": "Wait misses the first comment"}).expect_ok()
    threads = sf.comment_threads(path, "issues", ISSUE)
    own = sf.thread_with(threads, "And this line says what it should do.")

    view = server.get(ROUTE).expect_ok().json
    of_the_project = server.get(f"/api/projects/{PROJECT}/comments").expect_ok().json
    of_a_title_alone = server.get(f"/api/issues/{OTHER}/comments").expect_ok().json
    missing = {route: server.get(route) for route in ("/api/issues/99/comments", "/api/issues/19/comments", "/api/projects/9/comments")}
    digest = server.get("/api/state/watch").expect_ok().json["comments"]

    assert list(view) == ["version", "main", "path", "blob", "textLine", "twinned", "digest", "threads"]
    assert {key: value for key, value in view.items() if key != "threads"} == {"version": g.version_of(path, sf.comments_ref("issues", ISSUE)), "main": g.version_of(path, sf.MAIN), "path": ISSUE_PATH, "blob": text_at(path, sf.MAIN), "textLine": 7, "twinned": False, "digest": digest}
    assert HEX16.fullmatch(digest)
    assert {thread["id"]: thread for thread in view["threads"]} == {
        whole: {"id": whole, "anchor": None, "position": None, "place": None, "outdated": False, "state": "resolved", "mirrored": False, "waiting": False, "events": sf.as_viewed(threads[whole])},
        quoted: {"id": quoted, "anchor": anchor((7, 8), text_at(path, written_on)), "quote": "never wakes", "position": span((7, 8)), "place": span((7, 8)), "outdated": False, "state": "open", "mirrored": False, "waiting": True, "events": sf.as_viewed(threads[quoted])},
        own: {"id": own, "anchor": anchor((10, 10), text_at(path, written_on)), "position": span((10, 10)), "place": span((10, 10)), "outdated": False, "state": "open", "mirrored": False, "waiting": True, "events": sf.as_viewed(threads[own])},
    }
    assert [event["role"] for event in threads[quoted]] == ["reviewer", "reviewer", "agent"]
    assert of_the_project == {"version": None, "main": g.version_of(path, sf.MAIN), "path": f"projects/{PROJECT}.md", "blob": text_at(path, sf.MAIN, f"projects/{PROJECT}.md"), "textLine": 9, "twinned": False, "digest": digest, "threads": []}
    assert (of_a_title_alone["version"], of_a_title_alone["textLine"], of_a_title_alone["threads"]) == (None, None, [])
    assert {route: (answer.status, answer.json) for route, answer in missing.items()} == {
        "/api/issues/99/comments": (404, {"error": "there is no issue 99"}),
        "/api/issues/19/comments": (404, {"error": "there is no issue 19"}),
        "/api/projects/9/comments": (404, {"error": "there is no project 9"}),
    }


def test_each_action(server, isolated):
    first = seeded(isolated)
    path = sf.state_path(isolated)
    later = sf.hand_commit(path, {ISSUE_PATH: ISSUE_FILE + "\nA paragraph added by hand.\n"}, when=None)

    answers = [
        server.comment("issues", ISSUE, "thread", body="Does the wait start before the ref exists?"),
        server.comment("issues", ISSUE, "thread", body="Is this the case the test misses?", anchor={"startLine": 7, "endLine": 8, "blob": text_at(path, later)}, quote="never wakes"),
        server.comment("issues", ISSUE, "thread", body="Written on the commit before.", anchor={"startLine": 9, "endLine": 10, "blob": text_at(path, first)}),
    ]
    assert [answer.status for answer in answers] == [200] * 3, [answer.body for answer in answers]
    whole, quoted, earlier = (answer.json["thread"] for answer in answers)
    answers += [
        server.comment("issues", ISSUE, "reply", thread=whole, body="It starts before."),
        server.comment("issues", ISSUE, "resolve", thread=whole),
        server.comment("issues", ISSUE, "reopen", thread=whole),
        server.comment("projects", PROJECT, "thread", body="Which issues come first?"),
    ]
    issue_log = list(reversed(sf.log(path, sf.comments_ref("issues", ISSUE))))
    project_log = sf.log(path, sf.comments_ref("projects", PROJECT))
    threads = sf.comment_threads(path, "issues", ISSUE)
    (on_the_project,) = sf.comment_threads(path, "projects", PROJECT)
    by_the_reviewer = {"author": REVIEWER, "role": "reviewer"}

    assert [answer.status for answer in answers] == [200] * 7
    assert [answer.json for answer in answers] == [
        {"version": g.version_of(path, issue_log[0].sha), "thread": whole},
        {"version": g.version_of(path, issue_log[1].sha), "thread": quoted},
        {"version": g.version_of(path, issue_log[2].sha), "thread": earlier},
        {"version": g.version_of(path, issue_log[3].sha)},
        {"version": g.version_of(path, issue_log[4].sha)},
        {"version": g.version_of(path, issue_log[5].sha)},
        {"version": g.version_of(path, project_log[0].sha), "thread": on_the_project},
    ]
    assert {tid: sf.untimed(events) for tid, events in threads.items()} == {
        whole: [
            {"type": "open", **by_the_reviewer},
            {"type": "message", **by_the_reviewer, "body": "Does the wait start before the ref exists?"},
            {"type": "message", **by_the_reviewer, "body": "It starts before."},
            {"type": "resolve", **by_the_reviewer},
            {"type": "reopen", **by_the_reviewer},
        ],
        quoted: [
            {"type": "open", **by_the_reviewer, "anchor": anchor((7, 8), text_at(path, later)), "lines": TEXT.split("\n")[:2], "quote": "never wakes"},
            {"type": "message", **by_the_reviewer, "body": "Is this the case the test misses?"},
        ],
        earlier: [
            {"type": "open", **by_the_reviewer, "anchor": anchor((9, 10), text_at(path, first)), "lines": ["", "It should wake on the first comment too."]},
            {"type": "message", **by_the_reviewer, "body": "Written on the commit before."},
        ],
    }
    assert [commit.message.split("\n", 1)[0] for commit in issue_log] == [
        f"comment on issue {ISSUE}",
        f"comment on issue {ISSUE}",
        f"comment on issue {ISSUE}",
        f"reply to thread {whole} of issue {ISSUE}",
        f"resolve thread {whole} of issue {ISSUE}",
        f"reopen thread {whole} of issue {ISSUE}",
    ]
    assert [commit.message.split("\n", 1)[0] for commit in project_log] == [f"comment on project {PROJECT}"]
    assert {(commit.author_name, commit.author_email, commit.committer_name) for commit in [*issue_log, *project_log]} == {(REVIEWER, "", REVIEWER)}
    assert {tuple(st.without_action_trailer(g.trailers(path, commit.sha))) for commit in [*issue_log, *project_log]} == {("Role: reviewer", f"Coduck: {VERSION}")}
    assert sf.main(path) == later


def test_malformed_actions(server, isolated):
    main = seeded(isolated)
    path = sf.state_path(isolated)
    tid = server.new_comment("issues", ISSUE, "A thread to act on.")
    before = sf.comment_tip(path, "issues", ISSUE)
    on = {"startLine": 7, "endLine": 8, "blob": text_at(path, main)}
    never_had = text_at(path, main, f"issues/{OTHER}.md")
    malformed = [
        ["thread"],
        {"kind": "comment", "body": "A kind of no action."},
        {"body": "No kind."},
        {"kind": "thread"},
        {"kind": "thread", "body": 3},
        {"kind": "thread", "body": "An unknown field.", "also": 1},
        {"kind": "thread", "body": "No text.", "anchor": {"startLine": 7, "endLine": 8}},
        {"kind": "thread", "body": "A path.", "anchor": on | {"path": ISSUE_PATH}},
        {"kind": "thread", "body": "A side.", "anchor": on | {"side": "new"}},
        {"kind": "thread", "body": "Backwards.", "anchor": on | {"startLine": 8, "endLine": 7}},
        {"kind": "thread", "body": "Line 0.", "anchor": on | {"startLine": 0}},
        {"kind": "thread", "body": "A line as text.", "anchor": on | {"startLine": "7"}},
        {"kind": "thread", "body": "A short blob.", "anchor": on | {"blob": on["blob"][:12]}},
        {"kind": "thread", "body": "A commit beside the text.", "anchor": on | {"commit": main}},
        {"kind": "thread", "body": "An anchor as text.", "anchor": "7-8"},
        {"kind": "thread", "body": "A long quote.", "anchor": on, "quote": "a" * 301},
        {"kind": "thread", "body": "A quote on two lines.", "anchor": on, "quote": "never\nwakes"},
        {"kind": "thread", "body": "A quote as a number.", "anchor": on, "quote": 3},
        {"kind": "reply", "body": "No thread."},
        {"kind": "reply", "thread": tid},
        {"kind": "reply", "thread": tid, "body": ["A list."]},
        {"kind": "reply", "thread": "conversation", "body": "No conversation."},
        {"kind": "reply", "thread": tid, "body": "An anchor too.", "anchor": on},
        {"kind": "resolve"},
        {"kind": "resolve", "thread": tid, "body": "A body."},
        {"kind": "reopen", "thread": 3},
    ]
    empty = [{"kind": "thread", "body": "  \n"}, {"kind": "thread", "body": "", "anchor": on}, {"kind": "reply", "thread": tid, "body": "\t"}]
    refused = [
        (ROUTE, {"kind": "thread", "body": "Past the end.", "anchor": on | {"startLine": 10, "endLine": 11}}, 400, f"{ISSUE_PATH} has 10 lines; lines 10 to 11 are not in it"),
        (f"/api/projects/{PROJECT}/comments", {"kind": "thread", "body": "Past the end.", "anchor": {"startLine": 9, "endLine": 12, "blob": text_at(path, main, f"projects/{PROJECT}.md")}}, 400, f"projects/{PROJECT}.md has 10 lines; lines 9 to 12 are not in it"),
        (ROUTE, {"kind": "thread", "body": "On a text the file never had.", "anchor": on | {"blob": never_had}}, 400, f"the anchor's blob {never_had} is no text that {ISSUE_PATH} had; read it again and write on the text it has"),
        (ROUTE, {"kind": "thread", "body": "On no text.", "anchor": on | {"blob": "0" * 40}}, 400, f"the anchor's blob {'0' * 40} is no text that {ISSUE_PATH} had; read it again and write on the text it has"),
        (ROUTE, {"kind": "reply", "thread": NOTHING, "body": "To no thread."}, 404, f"issue {ISSUE} has no thread {NOTHING}"),
        (ROUTE, {"kind": "resolve", "thread": NOTHING}, 404, f"issue {ISSUE} has no thread {NOTHING}"),
        (f"/api/projects/{PROJECT}/comments", {"kind": "reopen", "thread": NOTHING}, 404, f"project {PROJECT} has no thread {NOTHING}"),
        ("/api/issues/99/comments", {"kind": "thread", "body": "On nothing."}, 404, "there is no issue 99"),
        ("/api/issues/19/comments", {"kind": "thread", "body": "On an id."}, 404, "there is no issue 19"),
        ("/api/projects/9/comments", {"kind": "thread", "body": "On nothing."}, 404, "there is no project 9"),
    ]
    not_routes = [
        ("PUT", ROUTE, {"kind": "thread", "body": "x"}),
        ("DELETE", ROUTE, None),
        ("GET", f"{ROUTE}/{tid}", None),
        ("GET", "/api/products/1-coduck/comments", None),
        ("POST", "/api/products/1-coduck/comments", {"kind": "thread", "body": "On a product."}),
        ("POST", "/api/comments", {"kind": "thread", "body": "On everything."}),
    ]

    shapes = {repr(body): server.request("POST", ROUTE, body) for body in malformed}
    emptied = [server.post(ROUTE, body) for body in empty]
    said = [server.post(route, body) for route, body, _, _ in refused]
    missing = {(method, route): server.request(method, route, body).status for method, route, body in not_routes}
    written = sf.comment_tip(path, "issues", ISSUE)
    at_most = server.post(ROUTE, {"kind": "thread", "body": "A quote as long as it may be.", "anchor": on, "quote": "a" * 300})

    assert {key: answer.status for key, answer in shapes.items()} == dict.fromkeys(shapes, 400)
    assert [key for key, answer in shapes.items() if set(answer.json or {}) != {"error"}] == []
    assert [(answer.status, answer.json) for answer in emptied] == [(400, {"error": EMPTY})] * 3
    assert [(answer.status, answer.json) for answer in said] == [(status, {"error": words}) for _, _, status, words in refused]
    assert missing == dict.fromkeys(missing, 404)
    assert written == before
    assert sf.comment_tip(path, "projects", PROJECT) is None
    assert at_most.status == 200, at_most.body


def test_the_summary(coduck, server, isolated, note, tmp_path):
    seeded(isolated)
    path = sf.state_path(isolated)
    nothing_yet = server.get("/api/comments").expect_ok().json
    server.new_comment("issues", ISSUE, "Open, and the reviewer's last word.")
    coduck.ok(tmp_path, "issue", "comment", "19", note("Open, and the agent's last word."))
    answered = server.new_comment("issues", ISSUE, "Answered by the agent.")
    coduck.ok(tmp_path, "issue", "reply", "19", answered, note("The agent answers."))
    coduck.ok(tmp_path, "issue", "comment", "19", note("Resolved, though the agent spoke last."))
    resolved = sf.thread_with(sf.comment_threads(path, "issues", ISSUE), "Resolved, though the agent spoke last.")
    server.comment("issues", ISSUE, "resolve", thread=resolved).expect_ok()
    coduck.ok(tmp_path, "-n", FORK, "issue", "comment", "-w", "19", note("Posted for the reviewer, so on the reviewer's side."))
    reopened = server.new_comment("projects", PROJECT, "Resolved and opened again.")
    server.comment("projects", PROJECT, "resolve", thread=reopened).expect_ok()
    server.comment("projects", PROJECT, "reopen", thread=reopened).expect_ok()
    coduck.ok(tmp_path, "project", "reply", "1", reopened, note("The agent answers after it opened again."))
    done = server.new_comment("projects", PROJECT, "Resolved by the reviewer.")
    server.comment("projects", PROJECT, "resolve", thread=done).expect_ok()

    summary = server.get("/api/comments").expect_ok().json
    watched = server.get("/api/state/watch").expect_ok().json

    assert nothing_yet == {"digest": None, "issues": {}, "projects": {}}
    assert summary == {
        "digest": watched["comments"],
        "issues": {ISSUE: {"open": 4, "resolved": 1, "waiting": 2}},
        "projects": {PROJECT: {"open": 1, "resolved": 1, "waiting": 1}},
    }
    assert HEX16.fullmatch(summary["digest"])


def test_watch_moves_with_a_comment(coduck, server, isolated, note, tmp_path):
    main = seeded(isolated)
    path = sf.state_path(isolated)

    before = server.get("/api/state/watch").expect_ok().json
    tid = server.new_comment("issues", ISSUE, "Does the watch see this?")
    first = server.get("/api/state/watch").expect_ok().json
    coduck.ok(tmp_path, "issue", "reply", "19", tid, note("It does."))
    second = server.get("/api/state/watch").expect_ok().json
    summary = server.get("/api/comments").expect_ok().json
    server.new_comment("projects", PROJECT, "And this one, on the project?")
    third = server.get("/api/state/watch").expect_ok().json

    assert set(before) == {"version", "comments", "reviews", "pins", "remote", "held", "signal"}
    assert {key: before[key] for key in ("version", "comments", "reviews", "pins")} == {"version": main, "comments": None, "reviews": None, "pins": None}
    assert (first["version"], first["pins"], bool(HEX16.fullmatch(first["comments"] or ""))) == (main, None, True)
    assert (second["version"], second["pins"]) == (main, None)
    assert second["comments"] not in (None, first["comments"])
    assert third["comments"] not in (None, first["comments"], second["comments"])
    assert summary["digest"] == second["comments"]
    assert sf.main(path) == main


def test_writes_need_the_header(server, isolated):
    seeded(isolated)
    path = sf.state_path(isolated)
    tid = server.new_comment("issues", ISSUE, "A thread to act on.")
    before = sf.comment_tip(path, "issues", ISSUE)
    writes = [
        (ROUTE, {"kind": "thread", "body": "Without the header."}),
        (ROUTE, {"kind": "reply", "thread": tid, "body": "Without the header."}),
        (ROUTE, {"kind": "resolve", "thread": tid}),
        (f"/api/projects/{PROJECT}/comments", {"kind": "thread", "body": "Without the header."}),
    ]
    reads = [ROUTE, f"/api/projects/{PROJECT}/comments", "/api/comments"]

    without_the_header = [server.request("POST", route, body, write_header=False).status for route, body in writes]
    from_another_host = [server.request("POST", route, body, host="evil.example").status for route, body in writes]
    reads_from_another_host = {route: server.get(route, host=f"evil.example:{server.port}").status for route in reads}
    reads_here = {route: server.get(route).status for route in reads}

    assert without_the_header == [403] * len(writes)
    assert from_another_host == [403] * len(writes)
    assert reads_from_another_host == dict.fromkeys(reads, 403)
    assert reads_here == dict.fromkeys(reads, 200)
    assert sf.comment_tip(path, "issues", ISSUE) == before
    assert sf.comment_tip(path, "projects", PROJECT) is None


def test_a_ref_whose_file_is_gone_is_kept_and_shown_nowhere(coduck, server, isolated, tmp_path):
    seeded(isolated)
    path = sf.state_path(isolated)
    server.new_comment("issues", ISSUE, "A thread that stays in sight.")
    tid = server.new_comment("issues", OTHER, "Is this one still needed?")
    kept = g.commit_of(path, sf.comments_ref("issues", OTHER))
    sf.hand_commit(path, {f"issues/{OTHER}.md": None}, when=None)

    summary = server.get("/api/comments").expect_ok().json
    view = server.get(f"/api/issues/{OTHER}/comments")
    shown = coduck(tmp_path, "issue", "comments", OTHER)
    writes = [server.comment("issues", OTHER, "thread", body="On a file that is gone."), server.comment("issues", OTHER, "reply", thread=tid, body="To a thread of a file that is gone.")]
    gone = f"there is no issue {OTHER}"
    kept_after = sf.comment_tip(path, "issues", OTHER)
    sf.hand_commit(path, {f"issues/{OTHER}.md": OTHER_FILE}, when=None)
    back = server.comments("issues", OTHER)

    assert set(summary["issues"]) == {ISSUE}
    assert (view.status, view.json) == (404, {"error": gone})
    assert sf.outcome(shown) == (1, "", f"coduck: {gone}\n")
    assert [(answer.status, answer.json) for answer in writes] == [(404, {"error": gone})] * 2
    assert kept_after == kept
    assert ([thread["id"] for thread in back["threads"]], back["version"]) == ([tid], g.version_of(path, kept))
    assert set(server.get("/api/comments").expect_ok().json["issues"]) == {ISSUE, OTHER}


def test_a_comment_moves_the_latest_activity_and_no_version(coduck, server, isolated, note, tmp_path):
    """Rules 200 and 202: a comment, a reply, a resolve and a reopen are an issue's and its project's latest
    activity, and move no version of main, no changed and no active of a project."""
    seeded(isolated)
    reads = ["/api/issues", "/api/projects", f"/api/issues/{ISSUE}", f"/api/projects/{PROJECT}", "/api/feed"]
    before = {route: server.get(route).expect_ok().json for route in reads}

    tid = server.new_comment("issues", ISSUE, "Does a comment move the project's activity?")
    coduck.ok(tmp_path, "issue", "reply", "19", tid, note("It does now."))
    server.comment("issues", ISSUE, "resolve", thread=tid).expect_ok()
    on_the_issue = {route: server.get(route).expect_ok().json for route in reads}
    coduck.ok(tmp_path, "project", "comment", "1", note("And a comment on the project itself."))
    after = {route: server.get(route).expect_ok().json for route in reads}

    def rows(answer: dict, folder: str) -> dict:
        return {row["name"]: row for row in answer[folder]}

    def without(row: dict) -> dict:
        return {key: value for key, value in row.items() if key != "activity"}

    issue_before, issue_after = rows(before["/api/issues"], "issues")[ISSUE], rows(on_the_issue["/api/issues"], "issues")[ISSUE]
    project_before, project_after = rows(before["/api/projects"], "projects")[PROJECT], rows(after["/api/projects"], "projects")[PROJECT]
    latest = {row["name"]: row for row in on_the_issue["/api/feed"]["latest"]}

    assert {route: answer["version"] for route, answer in after.items()} == {route: answer["version"] for route, answer in before.items()}
    assert (issue_before["activity"], project_before["activity"]) == (sf.stamp(sf.T0), sf.stamp(sf.T0))
    assert (without(issue_after), without(project_after)) == (without(issue_before), without(project_before))
    assert (issue_after["changed"], project_after["changed"], project_after["active"]) == (sf.stamp(sf.T0), sf.stamp(sf.T0), sf.stamp(sf.T0))
    # The last write on the issue's comments is the reviewer's resolve; on the project's, the agent's comment.
    assert ({k: issue_after["activity"][k] for k in ("by", "role")}, issue_after["activity"]["at"] > sf.iso(sf.T0)) == ({"by": REVIEWER, "role": "reviewer"}, True)
    assert {k: project_after["activity"][k] for k in ("by", "role")} == {"by": AGENT, "role": "agent"}
    assert on_the_issue[f"/api/issues/{ISSUE}"]["issue"]["activity"] == issue_after["activity"]
    assert on_the_issue[f"/api/projects/{PROJECT}"]["project"]["activity"] == issue_after["activity"]
    assert (latest[ISSUE]["activity"], latest[OTHER]["activity"]) == (issue_after["activity"], sf.stamp(sf.T0))
    assert after[f"/api/issues/{ISSUE}"]["issue"]["activity"] == issue_after["activity"]
