"""Paths of the step to format 9, rule 361, that the oracle leaves to the build: the copies of what the remote holds,
a remote never pushed to, what the fetch writes and leaves out, a remote the fetch no longer finds, a ref the remote
holds further that cannot be taken in, a taking in where the state repository has no log of actions yet, the line of
what was taken in for each family of refs, the base of a
remote tracking branch as each remote shortens it and as the record's clone names its remote, the span of a review an
older version merged or closed, a run stopped at its transaction, a backup of the migrated state and its restore, and
the words for a review of format 8 kept in a clone."""

import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import gitfixtures as g
import statefixtures as sf

FETCHED = "refs/fetched/"
INCOMING = "refs/incoming/"
ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = "https://example.test/upstream/coduck"
RESTORING = "## Restoring the state repository from the backup"


def kept_before(repo: g.Repo, coduck, note, isolated) -> tuple[Path, str]:
    """A review this version opened, as 1.4.1 kept it in format 8, in a state repository without a remote."""
    sf.seed(isolated, sf.REVIEWED, remote=False)
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    return store, g.as_format_8(store, name, repo.root)


def another(store: Path, name: str, of: str, record: dict) -> str:
    """A second review of format 8, name, whose history is that of the review of, with record on top."""
    g.git(store, "update-ref", g.review_ref(name), g.commit_of(store, g.review_ref(of)))
    return g.rewrite_review(store, name, record)


def settings(store: Path) -> str:
    return g.git(store, "config", "-" * 2 + "local", "-" * 2 + "list")


def test_the_copy_of_each_ref_the_remote_holds_is_set_and_the_fetch_writes_no_setting(repo, coduck, note, isolated, tmp_path):
    store, pushed = kept_before(repo, coduck, note, isolated)
    record = g.read_review(store, pushed).review
    unpushed = "7-kept-on-this-machine"
    another(store, unpushed, pushed, record)
    remote = g.init_bare(tmp_path / "remotes" / "state.git")
    g.git(store, "config", "remote.origin.url", str(remote))
    older = "refs/coduck/1-coduck/kept-from-long-ago"
    g.git(store, "push", "-q", str(remote), f"{sf.MAIN}:{sf.MAIN}", f"{g.review_ref(pushed)}:{g.review_ref(pushed)}", f"{sf.MAIN}:{older}")
    held = {ref: g.commit_of(store, ref) for ref in (sf.MAIN, g.review_ref(pushed))}
    configured = settings(store)

    result = coduck(tmp_path, "state", "migrate")
    # An older ref of the remote holds no review, which the check after every test would name.
    g.git(remote, "update-ref", "-d", older)

    assert result.status == 0, result.err
    assert [g.read_review(store, name).review["format"] for name in (pushed, unpushed)] == [9, 9]
    assert g.refs(store, FETCHED) == {f"{FETCHED}{ref.removeprefix('refs/')}": sha for ref, sha in held.items()}
    assert sorted(g.refs(store, INCOMING)) == sorted(f"{INCOMING}{ref.removeprefix('refs/')}" for ref in held)
    assert settings(store) == configured
    assert not (store / "FETCH_HEAD").exists()


def test_a_remote_never_pushed_to_refuses_nothing_and_leaves_no_copy(repo, coduck, note, isolated, tmp_path):
    store, name = kept_before(repo, coduck, note, isolated)
    g.git(store, "config", "remote.origin.url", str(g.init_bare(tmp_path / "remotes" / "state.git")))

    result = coduck(tmp_path, "state", "migrate")

    assert result.status == 0, result.err
    assert g.read_review(store, name).review["format"] == 9
    assert (g.refs(store, FETCHED), g.refs(store, INCOMING)) == ({}, {})


def test_a_base_of_the_remote_that_found_the_product_keeps_its_url_and_a_finished_review_keeps_its_span(repo, coduck, note, isolated, tmp_path):
    store, name = kept_before(repo, coduck, note, isolated)
    record = g.read_review(store, name).review
    assert record["found"]["remote"] == "origin"
    url = record["found"]["url"]
    head, start, merge = "1" * 40, "2" * 40, "3" * 40
    finished = {"finished": "2026-12-01T10:00:00+00:00"}
    named = {key: value for key, value in record.items() if key != "found"}
    cases = {
        "7-tracked-by-the-remote-that-found-it": (record | {"base": "refs/remotes/origin/release/1.5"}, ("release/1.5", url), None),
        "8-tracked-by-another-remote": (record | {"base": "refs/remotes/team/fork/main"}, ("fork/main", None), None),
        "9-found-by-a-remote-with-a-slash": (record | {"found": record["found"] | {"remote": "team/fork"}, "base": "refs/remotes/team/fork/main"}, ("main", url), None),
        "10-named-with-its-product-against-a-remote-of-its-clone": (named | {"base": "refs/remotes/origin/main"}, ("main", g.ORIGIN), None),
        "11-merged-before": (record | finished | {"base": "refs/heads/main", "state": "merged", "mergeCommit": merge, "mergedBase": start, "mergedHead": head}, ("main", None), (head, start)),
        "12-closed-before": (record | finished | {"base": "refs/heads/stable", "state": "closed", "closedBase": None, "closedHead": head}, ("stable", None), (head, None)),
    }
    tips = {case: another(store, case, name, made) for case, (made, _, _) in cases.items()}

    result = coduck(tmp_path, "state", "migrate")

    assert result.status == 0, result.err
    for case, (_, base, span) in cases.items():
        migrated = g.read_review(store, case)
        assert (migrated.review["base"], migrated.review.get("baseRemote")) == base, case
        assert g.commit_info(store, migrated.commit).parents == [tips[case]], case
        if span is not None:
            assert (migrated.review["head"], migrated.review["mergeBase"]) == span, case
            assert [line for line in g.trailers(store, migrated.commit) if not line.startswith("Action: ")] == [f"Head: {head}", *([f"Merge-Base: {span[1]}"] if span[1] else [])], case


def test_a_review_of_format_8_kept_in_a_clone_is_refused_as_one_the_state_repository_keeps(repo, coduck, note, isolated, tmp_path):
    store, name = kept_before(repo, coduck, note, isolated)
    g.git(repo.root, "fetch", "-q", str(store), f"{g.review_ref(name)}:refs/coduck/1")

    result = coduck(repo.worktree, "state", "migrate")
    g.git(repo.root, "update-ref", "-d", "refs/coduck/1")

    assert sf.outcome(result) == (1, "", f"coduck: cannot migrate the reviews of {repo.root.name}: review 1 of {repo.root.name} is in format 8, which only the state repository keeps\n")
    assert g.read_review(store, name).review["format"] == 8


def against_upstream(repo: g.Repo, coduck, note, isolated) -> tuple[Path, str]:
    """A review opened with its product named, so with no found, against the branch main of the clone's remote
    upstream, as 1.4.1 kept it in format 8, whose base names that remote's tracking branch."""
    sf.seed(isolated, sf.REVIEWED, remote=False)
    store = sf.state_path(isolated)
    g.git(repo.root, "remote", "add", "upstream", UPSTREAM)
    g.git(repo.root, "update-ref", "refs/remotes/upstream/main", g.commit_of(repo.root, "main"))
    name = coduck.opened(coduck(repo.worktree, "review", "new", "-p", sf.REVIEWED_PRODUCT, "-b", "upstream/main", note(g.DESCRIPTION)))
    old = g.as_format_8(store, name, repo.root)
    record = g.read_review(store, old).review
    assert ("found" in record, record["base"]) == (False, "refs/remotes/upstream/main")
    return store, old


def test_a_review_opened_with_its_product_against_a_remotes_branch_keeps_the_url_of_that_remote(repo, coduck, note, isolated, tmp_path):
    store, name = against_upstream(repo, coduck, note, isolated)
    g.git(repo.root, "remote", "set-url", "upstream", "https://token:hidden@example.test/upstream/coduck")

    result = coduck(tmp_path, "state", "migrate")

    assert result.status == 0, result.err
    migrated = g.read_review(store, name).review
    assert (migrated["base"], migrated.get("baseRemote")) == ("main", UPSTREAM)
    assert "local branch" not in result.out


def test_a_review_whose_clone_is_gone_reads_its_remote_base_as_a_local_branch_and_says_so(repo, coduck, note, isolated, tmp_path):
    store, name = against_upstream(repo, coduck, note, isolated)
    shutil.move(repo.root.parent, tmp_path / "moved")

    result = coduck(tmp_path, "state", "migrate")

    assert result.status == 0, result.err
    migrated = g.read_review(store, name).review
    assert (migrated["base"], migrated.get("baseRemote")) == ("main", None)
    said = f"review {name}: its base refs/remotes/upstream/main is read as the local branch main, since no remote of this machine names it; coduck review set base mends it"
    assert said in result.out.splitlines()


def test_a_ref_the_remote_lost_after_a_refused_run_is_migrated_by_the_next(repo, coduck, note, isolated, tmp_path):
    store, name = kept_before(repo, coduck, note, isolated)
    ref = g.review_ref(name)
    tip = g.commit_of(store, ref)
    remote = g.init_bare(tmp_path / "remotes" / "state.git")
    g.git(store, "config", "remote.origin.url", str(remote))
    elsewhere = g.git(store, "commit-tree", f"{tip}^{{tree}}", "-p", tip, input="reply by agent\n\nRole: agent\nCoduck: 1.4.1\n").strip()
    g.git(store, "push", "-q", str(remote), f"{elsewhere}:{ref}")
    # A write here that the remote lacks, so that the two parted and the run takes nothing in.
    here = g.git(store, "commit-tree", f"{tip}^{{tree}}", "-p", tip, input="reply by Eva\n\nRole: reviewer\nCoduck: 1.4.1\n").strip()
    g.git(store, "update-ref", ref, here, tip)
    refused = coduck(tmp_path, "state", "migrate")
    g.git(remote, "update-ref", "-d", ref)

    again = coduck(tmp_path, "state", "migrate")

    assert refused.status == 1, refused.out
    assert again.status == 0, again.err
    assert g.commit_info(store, g.commit_of(store, ref)).parents == [here]
    assert g.refs(store, INCOMING) == {}


def further_at_the_remote(store: Path, name: str, tmp_path: Path) -> tuple[str, str, str]:
    """Sets a remote that holds the review one commit further than the state repository does, as a write of another
    machine that this one never fetched. Answers the review's ref, its commit here and the one the remote holds."""
    ref = g.review_ref(name)
    tip = g.commit_of(store, ref)
    remote = g.init_bare(tmp_path / "remotes" / "state.git")
    g.git(store, "config", "remote.origin.url", str(remote))
    further = g.git(store, "commit-tree", f"{tip}^{{tree}}", "-p", tip, input="reply by agent\n\nRole: agent\nCoduck: 1.4.1\n").strip()
    g.git(store, "push", "-q", str(remote), f"{further}:{ref}")
    return ref, tip, further


def test_a_ref_behind_the_remote_that_is_not_taken_in_is_refused_in_words_of_its_own(repo, coduck, note, isolated, tmp_path):
    store, name = kept_before(repo, coduck, note, isolated)
    ref, tip, further = further_at_the_remote(store, name, tmp_path)
    # The copy says that this machine held the remote's commit already, so a hand moved the ref back, which no taking in undoes.
    g.git(store, "update-ref", f"{FETCHED}{ref.removeprefix('refs/')}", further)

    result = coduck(tmp_path, "state", "migrate")

    said = f"coduck: {ref} at the remote holds commits that this state repository lacks, and they could not be taken in; mend it by hand, then run coduck state migrate again\n"
    assert sf.outcome(result) == (1, "every review of the clones is in the state repository\n", said)
    assert (g.commit_of(store, ref), g.read_review(store, name).review["format"]) == (tip, 8)


def test_a_state_repository_with_no_log_of_actions_takes_in_and_starts_its_log(repo, coduck, note, isolated, tmp_path):
    store, name = kept_before(repo, coduck, note, isolated)
    ref, _, further = further_at_the_remote(store, name, tmp_path)
    log = store.parent / "actions.log"
    log.unlink()

    result = coduck(tmp_path, "state", "migrate")

    assert sf.outcome(result) == (0, "every review of the clones is in the state repository\ntook 1 review in from the remote of the state repository\nbrought 1 review to format 9 in the state repository\n", "")
    assert g.commit_info(store, g.commit_of(store, ref)).parents == [further]
    assert g.refs(store, FETCHED) == {f"{FETCHED}{ref.removeprefix('refs/')}": further}
    assert log.exists()


def test_the_line_of_what_was_taken_in_names_main_the_reviews_the_comments_and_the_pins():
    took = sf.coduck_module("migrations").took
    every = ["refs/coduck/pins/home", "refs/coduck/comments/issues/1-a", "refs/coduck/branches/1-coduck/feature/@1", "refs/coduck/reviews/2-b", "refs/heads/main"]

    assert took([]) == []
    assert took(["refs/heads/main"]) == ["took main in from the remote of the state repository"]
    assert took(every[:2]) == ["took 1 ref of comments and the pins in from the remote of the state repository"]
    assert took(every) == ["took main, 2 reviews, 1 ref of comments and the pins in from the remote of the state repository"]


def test_a_run_stopped_at_its_transaction_moves_no_ref_and_the_next_makes_what_an_undisturbed_run_makes(repo, coduck, note, isolated, tmp_path):
    store, name = kept_before(repo, coduck, note, isolated)
    second = "7-kept-beside-it"
    another(store, second, name, g.read_review(store, name).review)
    undisturbed = tmp_path / "undisturbed"
    shutil.copytree(isolated.state, undisturbed, symlinks=True)
    kept = (sf.MAIN, "refs/coduck/")
    before = g.refs(store, kept)
    # git takes the lock of every ref of a transaction before it moves any, so one lock held stops them all.
    lock = store / f"{g.review_ref(second)}.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text("")

    stopped = coduck(tmp_path, "state", "migrate")
    held = g.refs(store, kept)
    lock.unlink()
    again = coduck(tmp_path, "state", "migrate")
    alone = coduck(tmp_path, "state", "migrate", env={"XDG_STATE_HOME": str(undisturbed)})

    assert stopped.status == 1
    assert "could not write the step to format 9 into the state repository" in stopped.err
    assert held == before
    assert (again.status, alone.status) == (0, 0), again.err + alone.err
    assert g.refs(store, kept) == g.refs(undisturbed / "coduck" / sf.FOLDER, kept) != before


def backed_up(isolated, folder: Path) -> subprocess.CompletedProcess[str]:
    """Runs the backup script on the folder as a timer runs it, with the isolated home's CoDuck."""
    command = isolated.home / ".local" / "bin" / "coduck"
    command.parent.mkdir(parents=True, exist_ok=True)
    command.write_text(f'#!/bin/sh\nexec {sys.executable} -m coduck "$@"\n')
    command.chmod(0o755)
    return subprocess.run(["bash", str(ROOT / "deploy" / "backup.sh"), str(folder)], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False)


def restored(bundle: Path, home: Path) -> Path:
    """Runs the lines that deploy/install.md gives to restore the state repository from a bundle, in a home of their
    own, and answers the state repository they made."""
    lines = (ROOT / "deploy" / "install.md").read_text().splitlines()
    after = lines[lines.index(RESTORING) + 1 :]
    opening = next(n for n, line in enumerate(after) if line.startswith("```"))
    closing = next(n for n in range(opening + 1, len(after)) if after[n].startswith("```"))
    script = "\n".join(after[opening + 1 : closing]).replace("BUNDLE", shlex.quote(str(bundle)))
    home.mkdir(parents=True)
    ran = subprocess.run(["bash", "-e", "-c", script], cwd=home, env={**os.environ, "HOME": str(home)}, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False)
    assert ran.returncode == 0, ran.stderr
    return home / ".local" / "state" / "coduck" / "state.git"


def test_a_migrated_state_is_backed_up_and_restored_ref_by_ref(repo, coduck, note, isolated, start_server, tmp_path):
    sf.seed(isolated, sf.REVIEWED, remote=False)
    store = sf.state_path(isolated)
    server = start_server()
    first = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server.new_thread(first, path=None, side="new", lines=(1, 1), blob=server.review(first)["descriptionBlob"], body="A shorter title?")
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Shortened."))
    server.stop()
    old = g.as_format_8(store, first, repo.root)
    by_branch = coduck.opened(coduck(g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second"), "review", "new", note("# Add second\n")))
    assert coduck(tmp_path, "state", "migrate").status == 0
    kept = (sf.MAIN, "refs/coduck/")
    bundle = tmp_path / "bundles" / "state" / "state.bundle"

    ran = backed_up(isolated, tmp_path / "bundles")
    back = restored(bundle, tmp_path / "restoring")

    assert (ran.returncode, ran.stdout) == (0, f"wrote main of the state repository and its 2 reviews to {bundle}\n"), ran.stderr
    assert g.refs(back, kept) == g.refs(store, kept)
    assert sorted(g.refs(back, "refs/coduck/")) == sorted([g.review_ref(old), g.review_ref(by_branch)])
    threads = g.read_review(back, old).threads
    described = [events[0]["anchor"] for events in threads.values() if events[0]["type"] == "open" and "path" not in events[0]["anchor"]]
    assert [sorted(anchor) for anchor in described] == [["commit", "endLine", "side", "startLine"]]
    assert [event for events in threads.values() for event in events if event["type"] == "message" and "id" in event] == []
    assert [g.read_review(back, name).review["format"] for name in (old, by_branch)] == [9, 9]
