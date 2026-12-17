"""Rules 354 and 456 to 458 of the commands, past what the oracle reaches: a ready records the remote of an upstream
only once it gives the signal, also after a head it recorded first ended the approval; a record's repository that
two remotes of the clone are is held by either; -o on a review that is ready already is refused where its branch lacks
the approved commit; and ready and head say where to run them where no clone has the branch."""

import gitfixtures as g
import gitstarts as gs
import statefixtures as sf
from conftest import AGENT, REVIEWER

FORK = "https://example.test/fork/coduck"
NEEDS_INPUT = "needs input; the ready signal is given on a review that is approved, and refused on any other"


def approved(coduck, server, note, worktree) -> tuple[str, str]:
    name = coduck.opened(coduck(worktree, "review", "new", note(g.DESCRIPTION)))
    server.post_all(name, "approve").expect_ok()
    return name, g.head(worktree)


def upstream(repo, remote: str) -> None:
    g.git(repo.root, "config", f"branch.{g.BRANCH}.remote", remote)
    g.git(repo.root, "config", f"branch.{g.BRANCH}.merge", f"refs/heads/{g.BRANCH}")


def record_of(store, name: str) -> dict:
    return g.read_review(store, name).review


def subjects(store, name: str, count: int) -> list[str]:
    return [g.commit_info(store, sha).message.split("\n")[0] for sha in g.history(store, g.review_ref(name))[:count]]


def outcome(result) -> tuple[int, str, str]:
    return result.status, result.out, result.err


def not_pushed(remote: str, commit: str) -> str:
    return f"coduck: push the branch first: {remote}/{g.BRANCH} does not hold the approved commit {commit}; push it, as with git push {remote} {g.BRANCH}, and give the ready signal again\n"


def test_an_upstream_set_after_the_open_is_recorded_by_the_ready_that_lands_and_by_no_refused_one(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name, commit = approved(coduck, server, note, repo.worktree)
    upstream(repo, "origin")
    g.fetched(repo.root, f"origin/{g.BRANCH}", g.commit_of(repo.root, "main"))
    before = g.refs(store, g.STORED)

    refused = coduck(repo.worktree, "review", "ready")
    unchanged = g.refs(store, g.STORED) == before
    g.pushed(repo.worktree)
    said = coduck(repo.worktree, "review", "ready")

    assert (outcome(refused), unchanged) == ((1, "", not_pushed("origin", commit)), True)
    assert outcome(said) == (0, f"review {name} is ready\n", "")
    assert record_of(store, name)["remote"] == {"url": g.ORIGIN, "branch": g.BRANCH}
    assert subjects(store, name, 3) == [f"ready by {AGENT}", f"remote by {AGENT}", f"post by {REVIEWER}"]


def test_a_ready_whose_first_head_ends_the_approval_keeps_the_head_and_records_no_remote(repo, coduck, start_server, isolated, note):
    store = sf.state_path(isolated)
    # A server whose sync takes no turn, since a turn after the commit would record the head before the ready does.
    server = start_server(argv=gs.quiet_server())
    name, _ = approved(coduck, server, note, repo.worktree)
    upstream(repo, "origin")
    later = g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")
    g.pushed(repo.worktree)

    refused = coduck(repo.worktree, "review", "ready")
    kept = record_of(store, name)

    assert outcome(refused) == (1, "", f"coduck: review {name} {NEEDS_INPUT}\n")
    assert (kept["head"], "remote" in kept) == (later, False)
    assert subjects(store, name, 2) == [f"head by {AGENT}", f"post by {REVIEWER}"]
    assert server.entry(name)["status"] == "needs-input"


def test_a_records_repository_that_two_remotes_are_is_held_by_either(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    upstream(repo, "origin")
    name, _ = approved(coduck, server, note, repo.worktree)
    g.git(repo.root, "config", "remote.mirror.url", g.ORIGIN)
    g.fetched(repo.root, f"origin/{g.BRANCH}", g.commit_of(repo.root, "main"))
    g.pushed(repo.worktree, "mirror")

    said = coduck(repo.worktree, "review", "ready")

    assert outcome(said) == (0, f"review {name} is ready\n", "")
    assert record_of(store, name)["remote"] == {"url": g.ORIGIN, "branch": g.BRANCH}
    assert subjects(store, name, 2) == [f"ready by {AGENT}", f"post by {REVIEWER}"]


def test_an_upstream_set_as_a_url_is_checked_on_the_remote_that_is_that_repository(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name, _ = approved(coduck, server, note, repo.worktree)
    g.git(repo.root, "config", "remote.fork.url", FORK)
    upstream(repo, FORK)
    g.pushed(repo.worktree, "fork")

    said = coduck(repo.worktree, "review", "ready")

    assert outcome(said) == (0, f"review {name} is ready\n", "")
    assert record_of(store, name)["remote"] == {"url": FORK, "branch": g.BRANCH}


def test_an_upstream_set_as_a_url_that_no_remote_is_refuses_and_o_goes_on(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name, _ = approved(coduck, server, note, repo.worktree)
    upstream(repo, FORK)
    g.pushed(repo.worktree)
    before = g.refs(store, g.STORED)

    refused = coduck(repo.worktree, "review", "ready")
    unchanged = g.refs(store, g.STORED) == before
    said = coduck(repo.worktree, "review", "ready", "-o", "origin")

    words = f"coduck: branch {g.BRANCH} has {FORK} as its upstream, and no remote of this clone is that repository; add a remote for it, or name another one with -o REMOTE\n"
    assert (outcome(refused), unchanged) == ((1, "", words), True)
    assert outcome(said) == (0, f"review {name} is ready\n", "")
    assert record_of(store, name)["remote"] == {"url": g.ORIGIN, "branch": g.BRANCH}


def test_o_on_a_ready_review_is_refused_where_its_branch_lacks_the_approved_commit(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name, commit = approved(coduck, server, note, repo.worktree)
    g.pushed(repo.worktree)
    coduck.ok(repo.worktree, "review", "ready")
    g.git(repo.root, "config", "remote.fork.url", FORK)
    g.fetched(repo.root, f"fork/{g.BRANCH}", g.commit_of(repo.root, "main"))
    before = g.refs(store, g.STORED)

    said = coduck(repo.worktree, "review", "ready", "-o", "fork")

    assert outcome(said) == (1, "", not_pushed("fork", commit))
    assert g.refs(store, g.STORED) == before
    assert record_of(store, name)["remote"] == {"url": g.ORIGIN, "branch": g.BRANCH}


def test_ready_and_head_say_where_to_run_them_where_no_clone_has_the_branch(repo, coduck, server, isolated, note):
    store = sf.state_path(isolated)
    name, _ = approved(coduck, server, note, repo.worktree)
    g.pushed(repo.worktree)
    g.detach(repo.worktree)
    g.delete_branch(repo.root, g.BRANCH)
    before = g.refs(store, g.STORED)
    words = f"coduck: no clone of product {record_of(store, name)['product']} on this machine has branch {g.BRANCH} of review {name}; run the command in a clone that has it, or put such a clone in the registry with coduck product register\n"

    said = [coduck(repo.worktree, "review", command, "-r", name) for command in ("ready", "head")]

    assert [outcome(result) for result in said] == [(1, "", words)] * 2
    assert g.refs(store, g.STORED) == before
