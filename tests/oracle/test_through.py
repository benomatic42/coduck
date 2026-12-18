"""Rule 59: a session posts a message for the reviewer with -w on reply and comment. The message is the reviewer's
write and records which session posted it; every reading of the sides takes it as the reviewer's, and for wait and
show -u it is the posting session's own."""

import json
import os
import time
from datetime import UTC, datetime

import commandcases as cc
import ghfixtures as gh
import gitfixtures as g
import statefixtures as sf
import storedfixtures as st
from conftest import (
    AGENT,
    CLIUSER,
    PRODUCT,
    REVIEWER,
    VERSION,
    WEBUSER,
    git_config,
    review_problems,
    validators,
)

FORMAT = 4
# The format this version writes, which a review of format 3 reaches through the step to FORMAT.
CURRENT = 9
TROUBLESHOOTING = (21, 22)
HOUR = 3600
SESSION = "author-session"
FORK = "fork-session"
AS_SESSION = ("-n", SESSION)
AS_FORK = ("-n", FORK)
NEEDS_INPUT, READY = "needs-input", "ready"
# The fields of a listing's entry that a migration changes: the name, the opening commit, the version and where the
# review was made from.
RENAMED = ("name", "opening", "version", "formerly")


def open_early(repo, coduck, note) -> str:
    """Opens the review under the session's name after making the branch's one commit an hour old, so that no branch
    commit is at or after a write of the reviewer's unless the test makes one, and answers its name."""
    g.restamp(repo.worktree, int(time.time()) - HOUR)
    return coduck.opened(coduck(repo.worktree, *AS_SESSION, "review", "new", note(g.DESCRIPTION)))


def version(store, name: str) -> str:
    return g.commit_of(store, g.review_ref(name))


def state(server, name: str) -> tuple[str | None, list[str]]:
    """The review's state and what is new in it for the reviewer."""
    entry = server.entry(name)
    return entry["status"], entry["new"]


def status(server, name: str) -> str | None:
    return server.entry(name)["status"]


def new(server, name: str) -> tuple[list[str], datetime | None]:
    """What is new for the reviewer, and since when."""
    entry = server.entry(name)
    return entry["new"], None if entry["newSince"] is None else datetime.fromisoformat(entry["newSince"])


def acted(store, name: str) -> int:
    """The committer time of the review ref's newest commit."""
    return g.committer_time(store, g.review_ref(name))


def second(when: int) -> datetime:
    return datetime.fromtimestamp(when, UTC)


def news(server, name: str, **seen: str) -> dict:
    query = "&".join(f"{key}={value}" for key, value in seen.items())
    answer = server.get(f"/api/reviews/{name}/news?{query}")
    assert answer.status == 200, answer.body
    return answer.json


def added_events(store, name: str, before: str) -> dict[str, list[dict]]:
    """The events each thread gained since the review's version before, without their times."""
    now, was = g.read_review(store, name).threads, g.read_review(store, name, before).threads
    found = {tid: events[len(was.get(tid, [])) :] for tid, events in now.items()}
    return {tid: [{k: v for k, v in e.items() if k != "at"} for e in events] for tid, events in found.items() if events}


def waiting(coduck, cwd, *named: str) -> list[str]:
    """The threads that show -u lists as waiting on the caller that the options before the command's name give."""
    return sorted(t["id"] for t in json.loads(coduck.ok(cwd, *named, "review", "show", "-u", "-j").out)["threads"])


def without(found: dict, *names: str) -> dict:
    return {k: v for k, v in found.items() if k not in names}


def as_stored(record: dict, formerly: str, span: tuple[str, str]) -> dict:
    """What the record of a review of a clone becomes in the state repository, in format 9: without its format of
    before, its repo and its project, with the product its clone's origin fits, the URL it was found by and its address
    of before, its base by its branch name and the span it records, its head and its merge base, rule 361."""
    kept = without(record, "format", "repo", "project")
    named = {"base": record["base"].removeprefix("refs/heads/"), "head": span[0], "mergeBase": span[1]}
    return kept | {"format": CURRENT, "product": PRODUCT, "found": {"url": g.ORIGIN}, "formerly": formerly} | named


def test_a_session_posts_a_reply_and_a_thread_for_the_reviewer(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, *AS_SESSION, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    head, start = g.head(repo.worktree), g.merge_base(repo.root, "main", "feature")
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    removed = g.line_number(g.DOC, "Run the command in a worktree.")
    new_line = {"path": "calc.py", "side": "new", "startLine": 13, "endLine": 13, "commit": head}
    old_line = {"path": "doc.md", "side": "old", "startLine": removed, "endLine": removed, "commit": start}
    posts = [
        (FORK, AS_FORK, ("review", "reply", "-w", tid), "Status 1, as we agreed.", None),
        (FORK, AS_FORK, ("review", "comment", "-w", "calc.py:13"), "Refuse an empty list.", (new_line, ["    return sum(values) / len(values)"])),
        (AGENT, (), ("review", "reply", "-w", "conversation"), "Under the default name.", None),
        (AGENT, (), ("review", "comment", "-w", f"doc.md:{removed}", "old"), "Keep this line.", (old_line, ["Run the command in a worktree. Read what it prints."])),
    ]

    for poster, named, args, body, opening in posts:
        before = version(store, name)
        printed = coduck.ok(repo.worktree, *named, *args, note(body))
        commit = g.commit_info(store, g.review_ref(name))
        added = added_events(store, name, before)
        (thread,) = added
        said = {"author": REVIEWER, "role": "reviewer", "through": poster}
        message = {"type": "message", **said, "id": added[thread][-1]["id"], "body": body}

        assert printed.out == (f"reply: review {name}, thread {args[3]}\n" if opening is None else f"comment: review {name}, thread {thread}\n"), args
        assert (commit.parents, commit.author_name, commit.author_email, commit.committer_name) == ([before], REVIEWER, "", REVIEWER), args
        assert st.without_action(commit.message) == f"{args[1]} by {REVIEWER}\n\nHead: {head}\nMerge-Base: {start}\nRole: reviewer\nThrough: {poster}\nCoduck: {VERSION}\n", args
        assert f"Through: {poster}" in g.trailers(store, commit.sha), args
        if opening is None:
            assert added == {args[3]: [message]}, args
        else:
            anchor, lines = opening
            assert added == {thread: [{"type": "open", **said, "anchor": anchor, "lines": lines}, message]}, args

    assert [e.get("through") for e in g.read_review(store, name).threads[tid]] == [None, None, FORK]


def test_a_message_posted_for_the_reviewer_is_the_reviewers_write(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    coduck.ok(repo.worktree, *AS_SESSION, "review", "reply", tid, note("Which status do you want?"))
    asked = state(server, name)
    seen = server.entry(name)
    before = version(store, name)
    author_waits = coduck.spawn(repo.worktree, *AS_SESSION, "review", "wait", "-s", before, "-t", "30")

    coduck.ok(repo.worktree, *AS_FORK, "review", "reply", "-w", tid, note("Status 1, as we agreed."))
    posted = state(server, name)
    woke = coduck.finish(author_waits, timeout=20)
    fork_from_before = coduck(repo.worktree, *AS_FORK, "review", "wait", "-s", before, "-t", "2")
    fork_from_its_own = coduck(repo.worktree, *AS_FORK, "review", "wait", "-t", "2")

    assert asked == (NEEDS_INPUT, ["messages"])
    assert posted == (NEEDS_INPUT, [])
    assert news(server, name, seenVersion=seen["version"], seenHead=seen["head"]) == {"commits": 0, "actions": 0}
    assert woke.status == 0, woke.err
    assert "Status 1, as we agreed." in woke.out
    assert [(r.status, r.out) for r in (fork_from_before, fork_from_its_own)] == [(1, "")] * 2
    assert waiting(coduck, repo.worktree, *AS_SESSION) == [tid]
    assert waiting(coduck, repo.worktree) == [tid]
    assert waiting(coduck, repo.worktree, *AS_FORK) == []

    server.post_all(name, "approve").expect_ok()
    g.pushed(repo.worktree)
    coduck.ok(repo.worktree, *AS_SESSION, "review", "ready")
    said_ready = state(server, name)
    before = version(store, name)
    author_waits = coduck.spawn(repo.worktree, *AS_SESSION, "review", "wait", "-s", before, "-t", "30")
    coduck.ok(repo.worktree, *AS_FORK, "review", "comment", "-w", "calc.py:13", note("Refuse an empty list before it lands."))
    question = g.read_review(store, name).thread_with("Refuse an empty list before it lands.")
    after_the_post = state(server, name)
    woke = coduck.finish(author_waits, timeout=20)
    fork = coduck(repo.worktree, *AS_FORK, "review", "wait", "-s", before, "-t", "2")

    assert said_ready == (READY, ["ready"])
    assert after_the_post == (READY, ["ready"])
    assert woke.status == 0, woke.err
    assert "Refuse an empty list before it lands." in woke.out
    assert (fork.status, fork.out) == (1, "")
    assert waiting(coduck, repo.worktree, *AS_SESSION) == sorted([tid, question])
    assert waiting(coduck, repo.worktree, *AS_FORK) == ["conversation"]

    coduck.ok(repo.worktree, *AS_SESSION, "review", "reply", question, note("Done in the next commit."))

    assert state(server, name) == (READY, ["messages"])
    assert waiting(coduck, repo.worktree, *AS_FORK) == sorted(["conversation", question])


def test_a_message_posted_for_the_reviewer_is_no_look_at_the_review(repo, coduck, server, isolated, note):
    name = open_early(repo, coduck, note)
    store = sf.state_path(isolated)
    opened = datetime.fromisoformat(g.read_review(store, name).review["opened"])
    coduck.ok(repo.worktree, *AS_SESSION, "review", "reply", "conversation", note("Ready for a look."))
    coduck.ok(repo.worktree, *AS_FORK, "review", "reply", "-w", "conversation", note("We looked at it together."))
    coduck.ok(repo.worktree, *AS_FORK, "review", "comment", "-w", "calc.py:13", note("Refuse an empty list."))

    assert new(server, name) == (["unreviewed"], opened)

    server.act_ok(name, "direct", "reply", thread="conversation", body="Seen.")
    g.wait_past(acted(store, name))
    committed_at = g.committer_time(repo.root, g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note"))
    coduck.ok(repo.worktree, *AS_SESSION, "review", "reply", "conversation", note("The fifth note is in."))
    before_the_post = new(server, name)
    coduck.ok(repo.worktree, *AS_FORK, "review", "reply", "-w", "conversation", note("Fine, as we discussed."))

    assert before_the_post == (["messages", "commits"], second(committed_at))
    assert new(server, name) == (["commits"], second(committed_at))

    server.act_ok(name, "direct", "reply", thread="conversation", body="Seen the note.")
    g.wait_past(acted(store, name))
    coduck.ok(repo.worktree, *AS_SESSION, "review", "text", note(g.DESCRIPTION + "\nThe notes gain a fifth item.\n"))
    described_at = acted(store, name)
    coduck.ok(repo.worktree, *AS_SESSION, "review", "reply", "conversation", note("The description says so now."))
    before_the_post = new(server, name)
    coduck.ok(repo.worktree, *AS_FORK, "review", "reply", "-w", "conversation", note("Good, as we discussed."))

    assert before_the_post == (["messages", "updated"], second(described_at))
    assert new(server, name) == (["updated"], second(described_at))

    server.post_all(name, "approve").expect_ok()
    g.pushed(repo.worktree)
    coduck.ok(repo.worktree, *AS_SESSION, "review", "ready")
    said_ready = acted(store, name)
    ready = status(server, name), new(server, name)
    coduck.ok(repo.worktree, *AS_FORK, "review", "reply", "-w", "conversation", note("One more thing, as we discussed."))

    assert ready == (READY, (["ready"], second(said_ready)))
    assert (status(server, name), new(server, name)) == (READY, (["ready"], second(said_ready)))

    server.act_ok(name, "direct", "reply", thread="conversation", body="Seen it all.")

    assert new(server, name) == ([], None)


def test_a_through_trailer_counts_only_beside_the_reviewers_role(repo, coduck, isolated, note):
    name = coduck.opened(coduck(repo.worktree, *AS_SESSION, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    record = g.read_review(store, name).review
    before = version(store, name)
    # Commits by other hands, whose trailers no CoDuck wrote, each changing the record, since a commit that changes
    # nothing is news for no one (rule 389).
    for n, trailers in enumerate((f"Role: agent\nThrough: {FORK}\n", f"Through: {FORK}\n"), start=1):
        g.rewrite_review(store, name, record | {"title": f"{record['title']}, rewritten {n}"}, message=f"rewrite by other hands\n\n{trailers}")

    from_before = coduck(repo.worktree, *AS_FORK, "review", "wait", "-s", before, "-t", "2")
    from_its_own = coduck(repo.worktree, *AS_FORK, "review", "wait", "-t", "2")

    assert [(r.status, r.out.count("rewrite by other hands")) for r in (from_before, from_its_own)] == [(0, 2)] * 2

    coduck.ok(repo.worktree, *AS_FORK, "review", "reply", "-w", "conversation", note("Posted for the reviewer."))

    assert coduck(repo.worktree, *AS_FORK, "review", "wait", "-t", "2").status == 1


def test_a_finished_review_takes_a_reply_posted_for_the_reviewer_and_no_thread(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, *AS_SESSION, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    server.done(name).expect_ok()
    before = version(store, name)

    threads = [coduck(repo.worktree, *AS_FORK, "review", "comment", "-r", name, *given, "calc.py:13", note("Too late for a thread.")) for given in ((), ("-w",))]

    assert [(r.status, r.out, r.err) for r in threads] == [(1, "", f"coduck: review {name} is done, and a done review takes no new thread\n")] * 2
    assert version(store, name) == before

    coduck.ok(repo.worktree, *AS_FORK, "review", "reply", "-r", name, "-w", "conversation", note("It landed, as we agreed."))
    last = g.read_review(store, name).threads["conversation"][-1]

    assert (last["type"], last["author"], last["role"], last["through"]) == ("message", REVIEWER, "reviewer", FORK)
    assert g.read_review(store, name).review["state"] == "done"


def test_only_messages_can_be_posted_for_the_reviewer(repo, coduck, server, isolated, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, *AS_SESSION, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    server.act_ok(name, "direct", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    server.post_all(name, "approve").expect_ok()
    g.create_branch(repo.root, "stable", "main")
    second = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    others: dict[tuple[str, ...], tuple[object, tuple[object, ...]]] = {
        ("review", "new"): (second, (note("# Add second\n"),)),
        ("review", "list"): (repo.worktree, ()),
        ("review", "show"): (repo.worktree, ()),
        ("review", "comments"): (repo.worktree, ()),
        ("review", "text"): (repo.worktree, (note(g.DESCRIPTION + "\nOne more paragraph.\n"),)),
        ("review", "set"): (repo.worktree, ("base", "stable")),
        ("review", "add"): (repo.worktree, ("labels", "backport")),
        ("review", "remove"): (repo.worktree, ("labels", "backport")),
        ("review", "attach"): (repo.worktree, ("crash.png",)),
        ("review", "resolve"): (repo.worktree, (tid,)),
        ("review", "reopen"): (repo.worktree, (tid,)),
        ("review", "wait"): (repo.worktree, ("-t", "0")),
        ("review", "note", "add"): (repo.worktree, (note("Waits for nothing."),)),
        ("review", "note", "edit"): (repo.worktree, ("1", note("Waits for nothing."))),
        ("review", "note", "remove"): (repo.worktree, ("1",)),
        ("review", "pull"): (repo.worktree, ()),
        ("review", "head"): (repo.worktree, ()),
        ("review", "ready"): (repo.worktree, ()),
        ("review", "done"): (repo.worktree, ()),
        ("issue", "inbox"): (repo.worktree, ()),
        ("issue", "unset"): (repo.worktree, ("1", "twin")),
        ("server", "run"): (repo.worktree, ("-p", "0")),
        ("server", "key"): (repo.worktree, ()),
        ("state", "list"): (repo.worktree, ()),
        ("state", "folder"): (repo.worktree, ()),
        ("state", "switch"): (repo.worktree, ("default",)),
        ("state", "join"): (repo.worktree, ("team", str(tmp_path / "remotes" / "joined.git"))),
        ("state", "remote", "show"): (repo.worktree, ()),
        ("state", "remote", "set"): (repo.worktree, (str(tmp_path / "remotes" / "state.git"),)),
        ("state", "remote", "remove"): (repo.worktree, ()),
        ("state", "backup"): (repo.worktree, (str(tmp_path / "backed-up"),)),
        ("state", "migrate"): (repo.worktree, ()),
        ("state", "problems"): (repo.worktree, ()),
        ("worktree",): (repo.worktree, ("add", str(tmp_path / "made-here"), "-b", "made-here")),
        ("clone",): (tmp_path, (str(repo.root), str(tmp_path / "cloned-here"))),
        ("watch",): (repo.worktree, ()),
        ("held", "list"): (repo.worktree, ()),
        ("held", "retry"): (repo.worktree, ("3f2a",)),
        ("held", "drop"): (repo.worktree, ("3f2a",)),
        ("link",): (repo.worktree, ("doc.md",)),
        ("changes",): (repo.worktree, ()),
        ("skill",): (repo.worktree, ()),
        ("docs",): (repo.worktree, ()),
        ("version",): (repo.worktree, ()),
        ("upgrade",): (repo.worktree, ("-p", "0")),
        ("gh", "pr", "link"): (repo.worktree, ("-R", "owner/lantern", "-b", "main", "-H", "owner:feature", "-t", "Read the record once", note("Read the record once.\n"))),
        ("gh", "pr", "watch"): (repo.worktree, ("-R", "owner/lantern", "-H", "owner:feature")),
        # The commands of coduck gh sync, in the order of its help.
        ("gh", "sync", "setup"): (repo.worktree, ()),
        ("gh", "sync", "new"): (repo.worktree, ("work", "work.toml")),
        ("gh", "sync", "list"): (repo.worktree, ()),
        ("gh", "sync", "show"): (repo.worktree, ("work",)),
        ("gh", "sync", "plan"): (repo.worktree, ("work",)),
        ("gh", "sync", "run"): (repo.worktree, ("-y", "work")),
        ("gh", "sync", "watch"): (repo.worktree, ("work",)),
        ("gh", "sync", "status"): (repo.worktree, ("work",)),
        ("gh", "sync", "diff"): (repo.worktree, ("12",)),
        ("gh", "sync", "take"): (repo.worktree, ("12", "title", "local")),
        ("gh", "sync", "retry"): (repo.worktree, ("12",)),
        ("gh", "sync", "log"): (repo.worktree, ("work",)),
        ("gh", "sync", "retire"): (repo.worktree, ("work",)),
        ("herdr", "marks", "watch"): (repo.worktree, ("-p", "0")),
        ("herdr", "marks", "once"): (repo.worktree, ("-p", "0")),
        ("herdr", "marks", "line"): (repo.worktree, (SESSION, "120", "0")),
        ("herdr", "discuss"): (repo.worktree, (f"/reviews/{name}/thread/conversation",)),
    }
    for thing in ("issue", "project"):
        others |= {
            (thing, "list"): (repo.worktree, ()),
            (thing, "show"): (repo.worktree, ("1",)),
            (thing, "new"): (repo.worktree, ("-p", PRODUCT, "-t", "Crash")),
            (thing, "set"): (repo.worktree, ("1", "state", "todo")),
            (thing, "add"): (repo.worktree, ("1", "labels", "slow")),
            (thing, "remove"): (repo.worktree, ("1", "labels", "slow")),
            (thing, "move"): (repo.worktree, ("1", "reviews", name)),
            (thing, "text"): (repo.worktree, ("1", note("A text below the title."))),
            (thing, "attach"): (repo.worktree, ("1", "crash.png")),
            (thing, "comments"): (repo.worktree, ("1",)),
            (thing, "resolve"): (repo.worktree, ("1", "a1b2c3d4")),
            (thing, "reopen"): (repo.worktree, ("1", "a1b2c3d4")),
            (thing, "wait"): (repo.worktree, ("-t", "0", "1")),
        }
    others |= {
        ("product", verb): (repo.worktree, args)
        for verb, args in (
            ("list", ()),
            ("show", (PRODUCT,)),
            ("new", ("-t", "CoDuck")),
            ("set", (PRODUCT, "title", "CoDuck")),
            ("unset", (PRODUCT, "origin")),
            ("add", (PRODUCT, "labels", "slow")),
            ("remove", (PRODUCT, "labels", "slow")),
            ("text", (PRODUCT, note("A text below the title."))),
            ("attach", (PRODUCT, "crash.png")),
            ("register", ()),
            ("unregister", ()),
        )
    }
    posting = {one.words for one in cc.TREE if "[-w]" in one.usage}
    # Rule 525: what follows checkout is gh's, so a -w there goes to gh and is never CoDuck's.
    passed_on = {("gh", "pr", "checkout")}
    refs_before = (g.refs(repo.root), g.refs(store))
    status_before = g.status(repo.worktree)
    # With git alone on the PATH and no variable of herdr, neither gh nor herdr can start, whatever a command does
    # before it refuses -w.
    alone = {"PATH": str(gh.only_git(tmp_path / "git-alone")), **dict.fromkeys((variable for variable in os.environ if variable.startswith("HERDR_")), None)}

    refused = {words: coduck(cwd, *AS_SESSION, *words, "-w", *args, timeout=20, env=alone) for words, (cwd, args) in others.items()}
    to_gh = coduck(repo.worktree, *AS_SESSION, "gh", "pr", "checkout", "-w", "7", timeout=20, env=alone)
    before_the_name = coduck(repo.worktree, *AS_SESSION, "-w", "review", "reply", "conversation", note("Before the command's name."))
    by_the_page = [server.act(name, mode, "reply", thread="conversation", body="Through a name.", through=SESSION).status for mode in ("direct", "scratch")]

    assert posting == {(thing, verb) for thing in ("review", "issue", "project") for verb in ("reply", "comment")}
    assert sorted(others) == sorted(one.words for one in cc.TREE if one.words not in posting | passed_on)
    assert {command: (r.status, r.out) for command, r in refused.items()} == dict.fromkeys(others, (2, ""))
    assert (to_gh.status, to_gh.out, "coduck gh pr checkout runs gh" in to_gh.err) == (1, "", True), "the -w went on to gh, which is not there"
    assert [command for command, r in refused.items() if "unrecognized arguments: -w" not in r.err] == []
    assert (before_the_name.status, "unrecognized arguments: -w" in before_the_name.err) == (2, True)
    assert by_the_page == [400, 400]
    assert server.drafts(name) == []
    assert (g.refs(repo.root), g.refs(store)) == refs_before
    assert g.status(repo.worktree) == status_before

    replied = coduck(repo.worktree, *AS_SESSION, "review", "reply", "-w", "conversation", note("For the reviewer."))
    commented = coduck(repo.worktree, *AS_SESSION, "review", "comment", "-w", "calc.py:13", note("For the reviewer too."))

    assert [(r.status, r.err) for r in (replied, commented)] == [(0, "")] * 2
    assert [e["role"] for e in g.read_review(store, name).threads["conversation"] if e["type"] == "message"] == ["reviewer"]


def test_posting_for_the_reviewer_needs_the_reviewers_name(repo, coduck, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    other = g.make_repo(tmp_path / "others", "other")
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    # The clone keeps its own user.name, which is no reviewer's name: names are read in the state repository alone.
    names_of_the_repos = git_config({CLIUSER: AGENT})
    name = coduck.opened(coduck(repo.worktree, *AS_SESSION, "review", "new", note(g.DESCRIPTION), env=names_of_the_repos))
    named = ("-r", name)
    refs_before = (g.refs(repo.root), g.refs(store))

    nameless = [
        coduck(repo.worktree, *AS_FORK, "review", "reply", "-w", "conversation", note("For the reviewer."), env=names_of_the_repos),
        coduck(repo.worktree, *AS_FORK, "review", "comment", "-w", "calc.py:13", note("For the reviewer."), env=names_of_the_repos),
        coduck(other.worktree, *AS_FORK, "review", "reply", "-w", *named, "conversation", note("From a repo with a user name."), env=names_of_the_repos),
        coduck(outside, *AS_FORK, "-C", repo.worktree, "review", "reply", "-w", "conversation", note("From elsewhere."), env=names_of_the_repos),
    ]

    assert [(r.status, r.out) for r in nameless] == [(1, "")] * 4
    assert [r.err for r in nameless if not ("-w" in r.err and WEBUSER in r.err and "user.name" in r.err)] == []
    assert (g.refs(repo.root), g.refs(store)) == refs_before

    g.git(store, "config", WEBUSER, "Ada")
    as_the_reviewer = coduck(repo.worktree, "-n", "ada", "review", "reply", "-w", "conversation", note("Under the reviewer's own name."), env=names_of_the_repos)

    assert as_the_reviewer.status == 1
    assert "-n" in as_the_reviewer.err and WEBUSER in as_the_reviewer.err
    assert (g.refs(repo.root), g.refs(store)) == refs_before

    from_the_other_repo = coduck(other.worktree, *AS_FORK, "review", "reply", "-w", *named, "conversation", note("From a repo with a user name."), env=names_of_the_repos)
    from_elsewhere = coduck(outside, *AS_FORK, "-C", repo.worktree, "review", "reply", "-w", "conversation", note("From elsewhere."), env=names_of_the_repos)

    assert [(r.status, r.err) for r in (from_the_other_repo, from_elsewhere)] == [(0, "")] * 2
    posted = [e for e in g.read_review(store, name).threads["conversation"] if e["type"] == "message"]
    assert [(e["author"], e["role"], e["through"], e["body"]) for e in posted] == [("Ada", "reviewer", FORK, text) for text in ("From a repo with a user name.", "From elsewhere.")]
    assert g.commit_info(store, g.review_ref(name)).author_name == "Ada"


def test_show_names_who_posted_for_the_reviewer(repo, coduck, server, isolated, note):
    name = coduck.opened(coduck(repo.worktree, *AS_SESSION, "review", "new", note(g.DESCRIPTION)))
    store = sf.state_path(isolated)
    tid = server.new_thread(name, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=g.head(repo.worktree), body="Say which status.")
    before = version(store, name)
    coduck.ok(repo.worktree, *AS_FORK, "review", "reply", "-w", tid, note("Status 1, as we agreed."))
    coduck.ok(repo.worktree, *AS_FORK, "review", "comment", "-w", "calc.py:13", note("Refuse an empty list."))
    review = g.read_review(store, name)
    question = review.thread_with("Refuse an empty list.")
    asked, replied = review.threads[question][-1]["at"], review.threads[tid][-1]["at"]

    shown = coduck.ok(repo.worktree, *AS_SESSION, "review", "show").out.splitlines()
    unanswered = coduck.ok(repo.worktree, *AS_SESSION, "review", "show", "-u").out.splitlines()
    waited = coduck.ok(repo.worktree, *AS_SESSION, "review", "wait", "-s", before, "-t", "5").out.splitlines()
    as_json = json.loads(coduck.ok(repo.worktree, *AS_SESSION, "review", "show", "-j").out)
    posted = sorted(f"{REVIEWER} (through {FORK}) at {at}:" for at in (asked, replied))

    for printed in (shown, unanswered, waited):
        assert sorted(line.strip() for line in printed if "(through " in line) == posted
    assert f"  {REVIEWER} at {review.threads[tid][1]['at']}:" in shown
    assert f"thread {question} on calc.py, line 13, open, now line 13" in unanswered
    assert {t["id"]: [(e["type"], e["author"], e["role"], e.get("through")) for e in t["events"]] for t in as_json["threads"]} == {
        tid: [("open", REVIEWER, "reviewer", None), ("message", REVIEWER, "reviewer", None), ("message", REVIEWER, "reviewer", FORK)],
        question: [("open", REVIEWER, "reviewer", FORK), ("message", REVIEWER, "reviewer", FORK)],
    }


def test_migration_to_format_4_changes_only_the_format(repo, coduck, server, isolated, note):
    kinds = ["ready with a pending edit and a note", "done", "replaced edits"]
    store = sf.state_path(isolated)
    sf.hand_commit(store, {"projects/1-coduck-format.md": sf.project("Coduck format", product=PRODUCT)})
    worktrees = {1: repo.worktree} | {n: g.branch_worktree(repo, f"b{n}", {f"b{n}.txt": f"b{n}\n"}, f"Add b{n}") for n in range(2, len(kinds) + 1)}
    stored, threads = {}, {}
    for n, path in worktrees.items():
        stored[n] = coduck.opened(coduck(path, *AS_SESSION, "review", "new", "-i", "coduck-format", note(f"# Review {n}\n")))
        threads[n] = server.new_thread(stored[n], path="doc.md" if n == 1 else f"b{n}.txt", side="new", lines=(1, 1), commit=g.head(path), body="Still needed?")
        coduck.ok(path, *AS_SESSION, "review", "reply", threads[n], note("Yes."))
    server.act_ok(stored[1], "scratch", "edit", path="notes.txt", commit=g.head(repo.worktree), text=g.NOTES_ON_BRANCH + "epsilon\n")
    server.post_all(stored[1], "approve", "Fine.").expect_ok()
    g.pushed(repo.worktree)
    coduck.ok(repo.worktree, *AS_SESSION, "review", "ready")
    server.post(f"/api/reviews/{stored[1]}/notes", {"text": "Waits for review demo/2."}).expect_ok()
    server.done(stored[2]).expect_ok()
    head = g.head(worktrees[3])
    first = server.act_ok(stored[3], "direct", "edit", path="b3.txt", commit=head, text="b3\nmore\n").json["edit"]
    server.act_ok(stored[3], "direct", "edit", path="b3.txt", commit=head, text="b3\nmore\nstill more\n", replaces=[first])
    coduck.ok(worktrees[3], *AS_SESSION, "review", "pull")
    coduck.ok(worktrees[3], *AS_FORK, "review", "reply", "-w", threads[3], note("Keep it, as we agreed."))
    listed_before = {n: without(server.entry(stored[n]), *RENAMED) for n in worktrees}
    tips = {}
    for n in worktrees:
        g.as_format_7(store, stored[n], repo.root, n, project="coduck-format")
        tips[n] = g.as_format_3(repo.root, n)
    before = {n: g.read_review(repo.root, n) for n in worktrees}

    assert [b.review["format"] for b in before.values()] == [3] * len(kinds)
    assert review_problems(repo.git_dir) == []
    assert [e for b in before.values() for events in b.threads.values() for e in events if "through" in e] == []
    assert [line for n in worktrees for sha in g.history(repo.root, f"refs/coduck/{n}") for line in g.trailers(repo.root, sha) if line.startswith("Through:")] == []
    assert before[3].threads[threads[3]][-1] | {"at": ""} == {"type": "message", "author": REVIEWER, "role": "reviewer", "at": "", "body": "Keep it, as we agreed."}

    coduck.ok(repo.worktree, "state", "migrate")

    moved = {n: f"{repo.name}{n}-review-{n}" for n in worktrees}
    after = {n: g.read_review(store, moved[n]) for n in worktrees}
    added = {n: g.history(store, g.review_ref(moved[n]))[: g.history(store, g.review_ref(moved[n])).index(tip)] for n, tip in tips.items()}
    assert {n: len(commits) for n, commits in added.items()} == dict.fromkeys(worktrees, CURRENT - 3)
    assert [g.commit_info(store, commits[0]).message.split("\n")[0] for commits in added.values()] == ["migrate by coduck"] * len(kinds)
    assert {n: g.read_review(store, moved[n], commits[-1]).review for n, commits in added.items()} == {n: b.review | {"format": FORMAT} for n, b in before.items()}
    spans = {n: (b.review["doneHead"], b.review["doneBase"]) if b.review["state"] == "done" else (g.head(worktrees[n]), g.merge_base(repo.root, "main", g.head(worktrees[n]))) for n, b in before.items()}
    assert {n: a.review for n, a in after.items()} == {n: as_stored(b.review, f"{repo.name}/{n}", spans[n]) for n, b in before.items()}
    assert {n: without(a.files, "review.json") for n, a in after.items()} == {n: without(b.files, "review.json") for n, b in before.items()}
    assert {n: without(server.entry(moved[n]), *RENAMED) for n in worktrees} == listed_before
    assert (listed_before[1]["status"], listed_before[1]["noteCount"]) == (READY, 1)
    assert review_problems(store) == []

    coduck.ok(repo.worktree, *AS_FORK, "review", "reply", "-w", threads[1], note("Not needed after all."))
    coduck.ok(repo.worktree, *AS_FORK, "review", "comment", "-w", "calc.py:13", note("Refuse an empty list."))
    review = g.read_review(store, moved[1])
    # The message as the formats before 9 hold one, without the id format 9 gives it, rule 358.
    message = without(review.threads[threads[1]][-1], "id")
    (opening,) = [events[0] for events in review.threads.values() if events[0].get("through")]
    resolve = {"type": "resolve", "author": REVIEWER, "role": "reviewer", "through": FORK, "at": message["at"]}
    third, fourth = validators(3), validators(FORMAT)
    assert third is not None and fourth is not None

    for event in (message, opening):
        assert (event["type"], event["through"]) in (("message", FORK), ("open", FORK))
        assert list(third["event"].iter_errors(event)) != [], event["type"]
        assert list(fourth["event"].iter_errors(event)) == [], event["type"]
        assert list(fourth["event"].iter_errors({k: v for k, v in event.items() if k != "through"})) == [], event["type"]
        for wrong in ({"role": "agent"}, {"through": "a <name>"}, {"through": ""}, {"through": " fork"}):
            assert list(fourth["event"].iter_errors(event | wrong)) != [], (event["type"], wrong)
        assert list(fourth["event"].iter_errors({k: v for k, v in event.items() if k != "role"})) != [], event["type"]
    assert list(fourth["event"].iter_errors(resolve)) != []
    assert list(fourth["event"].iter_errors({k: v for k, v in resolve.items() if k != "through"})) == []
