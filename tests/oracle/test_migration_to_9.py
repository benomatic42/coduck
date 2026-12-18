"""Rule 361: coduck state migrate brings every review of format 8 and every comments ref of format 1 of the state
repository to formats 9 and 3, one commit migrate by coduck on each ref, written in one transaction. Each commit is a
function of the state repository alone, so that two copies of one state that migrate make the same commits; the clone
each record named goes into this machine's registry and into no commit; where the remote holds a ref at a commit that
comes after the one here, as after another machine of the remote migrated first, the step takes it in as the server's
sync does, main and every other ref alike, pushes nothing and says what it took, and a ref new at the remote it leaves
to the server; it refuses, rewriting nothing, a ref
it rewrites that differs from the remote after that, and says whether this machine holds commits the remote lacks or
both hold commits the other lacks; an approval of before holds through the base it shortens; nothing of a history is
rewritten; and run again it writes nothing.

The states are written by this version and then made into the form an older version kept them in
(gitfixtures.as_format_8, gitfixtures.comments_as_format_1 and gitfixtures.comments_as_format_2), every text
invented."""

import hashlib
import json
import os
import shutil
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import gitfixtures as g
import statefixtures as sf

OTHER = "https://example.test/other"
UPSTREAM = "https://example.test/upstream/coduck"
ISSUE = "1-keep-the-notes-short"
PRODUCTS = sf.REVIEWED | {"products/2-other.md": sf.product("Other", origin=OTHER)}
FILES = PRODUCTS | {f"issues/{ISSUE}.md": sf.issue("Keep the notes short", text="A note holds at most a hundred words.")}
COMMENTS = sf.comments_ref("issues", ISSUE)
TROUBLESHOOTING = (21, 22)
STDIN = "-" * 2 + "stdin"
NOTHING_LEFT = "every review of the clones is in the state repository"
# Words the design leaves to the build, each kept here alone so that a decision changes one line.
IN_FORMAT = "every review and every ref of comments of the state repository is in the format this version reads"


def counted(number: int, word: str) -> str:
    return f"{number} {word}" if number == 1 else f"{number} {word}s"


def brought(reviews: int, comments: int) -> str:
    """The line of the step when it wrote something, words the design leaves to the build."""
    parts = [f"{counted(reviews, 'review')} to format 9"] * (reviews > 0) + [f"{counted(comments, 'ref')} of comments to format 3"] * (comments > 0)
    return f"brought {' and '.join(parts)} in the state repository"


def refused(ref: str) -> str:
    """Rule 361: the refusal of a ref that holds commits the remote lacks, which says what to do."""
    return f"coduck: {ref} here holds commits that the remote lacks; start the server of the version that wrote them, so that it pushes them, or mend it by hand, then run coduck state migrate again"


def parted(ref: str) -> str:
    """Rule 361: the refusal of a ref of which this state repository and the remote each hold commits the other
    lacks."""
    return f"coduck: {ref} here and at the remote each hold commits that the other lacks; mend it by hand, then run coduck state migrate again"


def took(*parts: str) -> str:
    """Rule 361: the line of what the step took in from the remote, its parts as the line names them: main, the
    reviews, the refs of comments."""
    listed = parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"
    return f"took {listed} in from the remote of the state repository"


def action_of(parent: str) -> str:
    """Rule 361: the action id of the migrate commit on parent."""
    return hashlib.sha256(f"migrate {parent}".encode()).hexdigest()[:32]


def registry(isolated) -> Path:
    return isolated.state / "coduck" / "clones.json"


def git_dir_of(repo: g.Repo) -> str:
    return str(repo.git_dir.resolve())


@dataclass
class Before:
    """A state repository as 1.4.1 left it: its reviews of format 8 by name with their tips, and its comments ref of
    format 1 with its tip."""

    store: Path
    reviews: dict[str, str]
    comments: dict[str, str]

    @property
    def tips(self) -> dict[str, str]:
        return {g.review_ref(name): tip for name, tip in self.reviews.items()} | self.comments


def written_before(repo: g.Repo, coduck, note, isolated, start_server, described: bool = False) -> Before:
    """Review 1-edit-the-guide-the-calculator-and-the-notes of the repo's branch, with a resolved thread on lines and
    its answer, a pending edit, a note and, when described, a thread on its description; review 2-add-second of the
    branch second, done; and a thread with its answer on the issue: written by this version, every server stopped
    after, then made into the form 1.4.1 kept them in, with no registry, which 1.4.1 had none of."""
    sf.seed(isolated, FILES, remote=False)
    store = sf.state_path(isolated)
    server = start_server()
    first = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    head = g.head(repo.worktree)
    tid = server.new_thread(first, path="doc.md", side="new", lines=TROUBLESHOOTING, commit=head, body="Say which status.")
    coduck.ok(repo.worktree, "review", "reply", tid, note("It exits with 1."))
    server.act_ok(first, "direct", "edit", path="notes.txt", commit=head, text=g.NOTES_ON_BRANCH + "epsilon\n")
    server.post(f"{server.at(first)}/notes", {"text": "Waits for the parser."}).expect_ok()
    server.act_ok(first, "direct", "resolve", thread=tid)
    if described:
        server.new_thread(first, path=None, side="new", lines=(1, 1), blob=server.review(first)["descriptionBlob"], body="A shorter title?")
    second_tree = g.branch_worktree(repo, "second", {"second.txt": "second\n"}, "Add second")
    second = coduck.opened(coduck(second_tree, "review", "new", note("# Add second\n")))
    server.done(second).expect_ok()
    asked = server.new_comment("issues", ISSUE, "Is the limit a hundred words?")
    server.comment("issues", ISSUE, "reply", thread=asked, body="Yes, a hundred.").expect_ok()
    server.stop()
    names = [g.as_format_8(store, name, repo.root) for name in (first, second)]
    g.comments_as_format_1(store, COMMENTS)
    registry(isolated).unlink(missing_ok=True)
    return Before(store, {name: g.commit_of(store, g.review_ref(name)) for name in names}, {COMMENTS: g.commit_of(store, COMMENTS)})


def as_9(record: dict, base: str, head: str | None, start: str | None) -> dict:
    """Rule 361: the record of format 9 of one of format 8, read by its fields, the order aside."""
    kept = {key: value for key, value in record.items() if key not in ("clone", "found")}
    found = {"found": {"url": record["found"]["url"]}} if "found" in record else {}
    return kept | found | {"format": 9, "base": base, "head": head, "mergeBase": start}


def migrate(coduck, cwd: Path, env: dict | None = None):
    return coduck(cwd, "state", "migrate", env=env, timeout=120)


LOGGING_GIT = """#!{python}
import json
import os
import subprocess
import sys

args = sys.argv[1:]
data = sys.stdin.buffer.read() if "update-ref" in args and {stdin!r} in args else None
if "update-ref" in args:
    with open({log!r}, "a") as out:
        out.write(json.dumps({{"args": args, "cwd": os.getcwd(), "input": None if data is None else data.decode(errors="replace")}}) + "\\n")
sys.exit(subprocess.run([{git!r}, *args], input=data).returncode)
"""


def logging_git(tmp_path: Path) -> tuple[dict[str, str], Path]:
    """A PATH whose git logs every update-ref with what it read on its standard input, and the log."""
    real = next(Path(folder) / "git" for folder in os.environ["PATH"].split(os.pathsep) if (Path(folder) / "git").is_file())
    folder = tmp_path / "logging-bin"
    folder.mkdir()
    log = tmp_path / "update-refs.jsonl"
    wrapper = folder / "git"
    wrapper.write_text(LOGGING_GIT.format(python=sys.executable, stdin=STDIN, log=str(log), git=str(real)))
    wrapper.chmod(0o755)
    return {"PATH": f"{folder}{os.pathsep}{os.environ['PATH']}"}, log


def updates_of(log: Path, store: Path) -> list[list[str]]:
    """The ref changes of each update-ref run in the state repository, one list a run."""
    calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
    inside = [call for call in calls if any(str(store) in arg for arg in call["args"]) or os.path.realpath(call["cwd"]) == os.path.realpath(store)]
    return [[line for line in (call["input"] or " ".join(call["args"])).splitlines() if line.split(" ", 1)[0] in ("create", "update", "delete", "verify")] for call in inside]


def test_migrate_brings_every_review_of_the_store_to_format_9_in_one_transaction(repo, coduck, note, isolated, start_server, tmp_path):
    s = written_before(repo, coduck, note, isolated, start_server)
    records = {name: g.read_review(s.store, name).review for name in s.reviews}
    comments_before = json.loads(g.read_blob(s.store, s.comments[COMMENTS], "comments.json") or "{}")
    current_tree = g.branch_worktree(repo, "current", {"current.txt": "current\n"}, "Add current")
    current = coduck.opened(coduck(current_tree, "review", "new", note("# Add current\n")))
    untouched = g.refs(s.store, (sf.MAIN, g.review_ref(current)))
    first, second = s.reviews
    spans = {first: (g.head(repo.worktree), g.merge_base(repo.root, "main", g.BRANCH)), second: (records[second]["doneHead"], records[second]["doneBase"])}
    env, log = logging_git(tmp_path)

    result = migrate(coduck, tmp_path, env)

    assert sf.outcome(result) == (0, f"{NOTHING_LEFT}\n{brought(2, 1)}\n", "")
    made = {ref: g.commit_of(s.store, ref) for ref in s.tips}
    (transaction,) = updates_of(log, s.store)
    assert sorted(transaction) == sorted(f"update {ref} {made[ref]} {old}" for ref, old in s.tips.items())
    for ref, old in s.tips.items():
        step = g.commit_info(s.store, made[ref])
        assert step.parents == [old], ref
        assert (step.author_name, step.author_email, step.committer_name, step.message.split("\n")[0]) == ("coduck", "", "coduck", "migrate by coduck"), ref
        assert g.dates(s.store, made[ref]) == g.dates(s.store, old), ref
    for name, (head, start) in spans.items():
        ref = g.review_ref(name)
        assert g.changed_paths(s.store, made[ref]) == {"review.json"}, name
        assert g.read_review(s.store, name).review == as_9(records[name], "main", head, start), name
        assert g.trailers(s.store, made[ref]) == [f"Head: {head}", f"Merge-Base: {start}", f"Action: {action_of(s.reviews[name])}"], name
    assert g.changed_paths(s.store, made[COMMENTS]) == {"comments.json"}
    assert json.loads(g.read_blob(s.store, made[COMMENTS], "comments.json") or "{}") == comments_before | {"format": 3}
    assert g.trailers(s.store, made[COMMENTS]) == [f"Action: {action_of(s.comments[COMMENTS])}"]
    assert g.refs(s.store, (sf.MAIN, g.review_ref(current))) == untouched


def test_the_clone_of_each_record_goes_into_the_registry(repo, coduck, note, isolated, start_server, tmp_path):
    s = written_before(repo, coduck, note, isolated, start_server)
    other = g.make_repo(tmp_path / "others", "other", origin=OTHER)
    elsewhere = g.as_format_8(s.store, coduck.opened(coduck(other.worktree, "review", "new", note("# Change the other repo\n"))), other.root)
    registry(isolated).unlink(missing_ok=True)

    result = migrate(coduck, tmp_path)

    assert sf.outcome(result) == (0, f"{NOTHING_LEFT}\n{brought(3, 1)}\n", "")
    assert json.loads(registry(isolated).read_text()) == {"format": 1, "clones": {sf.REVIEWED_PRODUCT: [git_dir_of(repo)], "2-other": [git_dir_of(other)]}}
    assert [name for name in [*s.reviews, elsewhere] if "clone" in g.read_review(s.store, name).review] == []
    assert [g.read_review(s.store, name).review["format"] for name in [*s.reviews, elsewhere]] == [9, 9, 9]
    shown = [coduck(worktree, "review", "show") for worktree in (repo.worktree, other.worktree)]
    assert [(r.status, r.err) for r in shown] == [(0, "")] * 2


def test_a_review_whose_clone_is_gone_takes_its_span_from_its_trailers_unchecked(repo, coduck, note, isolated, tmp_path):
    sf.seed(isolated, FILES, remote=False)
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    old = g.as_format_8(store, name, repo.root)
    record = g.read_review(store, old).review
    # Commits that name no commit any repository holds, as the span is taken unchecked.
    head, start, same = "1" * 40, "2" * 40, "3" * 40
    g.rewrite_review(store, old, record, message=f"reply by oracle-agent\n\nHead: {head}\nMerge-Base: {start}\nRole: agent\nCoduck: 1.4.1\n")
    # As 1.4.1 wrote while the clone was missing, and while the branch stood at its base.
    g.rewrite_review(store, old, record, message="note by oracle-agent\n\nRole: agent\nCoduck: 1.4.1\n")
    tip = g.rewrite_review(store, old, record, message=f"reply by oracle-agent\n\nHead: {same}\nMerge-Base: {same}\nRole: agent\nCoduck: 1.4.1\n")
    shutil.rmtree(repo.root.parent)
    registry(isolated).unlink(missing_ok=True)

    result = migrate(coduck, tmp_path)

    assert sf.outcome(result) == (0, f"{NOTHING_LEFT}\n{brought(1, 0)}\n", "")
    migrated = g.read_review(store, old)
    assert g.commit_info(store, migrated.commit).parents == [tip]
    assert migrated.review == as_9(record, "main", head, start)
    assert g.trailers(store, migrated.commit) == [f"Head: {head}", f"Merge-Base: {start}", f"Action: {action_of(tip)}"]


def test_two_copies_that_migrate_make_the_same_commits(repo, coduck, note, isolated, start_server, tmp_path):
    s = written_before(repo, coduck, note, isolated, start_server)
    copy = tmp_path / "copy"
    shutil.copytree(isolated.state, copy, symlinks=True)
    copied = copy / "coduck" / sf.FOLDER

    here = migrate(coduck, tmp_path)
    g.wait_past(int(time.time()))
    # The other copy's machine has the clone elsewhere, another clock and another zone, and names its remote otherwise.
    g.git(repo.root, "remote", "rename", "origin", "upstream")
    shutil.move(repo.root.parent, tmp_path / "moved")
    there = migrate(coduck, tmp_path, {"XDG_STATE_HOME": str(copy), "TZ": "Asia/Tokyo"})

    assert [sf.outcome(r) for r in (here, there)] == [(0, f"{NOTHING_LEFT}\n{brought(2, 1)}\n", "")] * 2
    kept = (sf.MAIN, "refs/coduck/")
    assert g.refs(copied, kept) == g.refs(s.store, kept)
    assert {ref: g.commit_info(s.store, g.commit_of(s.store, ref)).parents for ref in s.tips} == {ref: [old] for ref, old in s.tips.items()}


def test_migrate_refuses_a_state_repository_that_differs_from_its_remote(repo, coduck, note, isolated, start_server, tmp_path):
    s = written_before(repo, coduck, note, isolated, start_server)
    remote = g.init_bare(tmp_path / "remotes" / "state.git")
    g.git(s.store, "config", "remote.origin.url", str(remote))
    g.git(s.store, "push", "-q", str(remote), f"{sf.MAIN}:{sf.MAIN}", "refs/coduck/*:refs/coduck/*")
    ahead, behind = (g.review_ref(name) for name in s.reviews)
    records = {name: g.read_review(s.store, name).review for name in s.reviews}
    first, second = s.reviews
    # A write of 1.4.1 the remote never got, and one the remote got from another copy that this one never fetched.
    g.rewrite_review(s.store, first, records[first], message="reply by oracle-agent\n\nRole: agent\nCoduck: 1.4.1\n")
    moved_on = g.git(s.store, "commit-tree", f"{s.reviews[second]}^{{tree}}", "-p", s.reviews[second], input="reply by Eva\n\nRole: reviewer\nCoduck: 1.4.1\n").strip()
    g.git(s.store, "push", "-q", str(remote), f"{moved_on}:{behind}")
    lacking_tree = g.branch_worktree(repo, "lacking", {"lacking.txt": "lacking\n"}, "Add lacking")
    lacking = g.as_format_8(s.store, coduck.opened(coduck(lacking_tree, "review", "new", note("# Add lacking\n"))), repo.root)
    registry(isolated).unlink(missing_ok=True)
    sf.hand_commit(s.store, {"products/3-late.md": sf.product("Late")})
    before = g.refs(s.store, (sf.MAIN, "refs/coduck/"))

    result = migrate(coduck, tmp_path)

    # The one the remote holds further is taken in, and the one it lacks commits of refuses the rewriting of all.
    assert sf.outcome(result) == (1, f"{NOTHING_LEFT}\n{took('1 review')}\n", f"{refused(ahead)}\n")
    assert g.refs(s.store, (sf.MAIN, "refs/coduck/")) == before | {behind: moved_on}
    assert not registry(isolated).exists()

    g.git(s.store, "push", "-q", str(remote), f"{ahead}:{ahead}")
    main = sf.main(s.store)
    again = migrate(coduck, tmp_path)

    assert sf.outcome(again) == (0, f"{NOTHING_LEFT}\n{brought(3, 1)}\n", "")
    assert [g.read_review(s.store, name).review["format"] for name in [*s.reviews, lacking]] == [9, 9, 9]
    assert g.commit_info(s.store, behind).parents == [moved_on]
    assert sf.main(s.store) == main


def test_an_approval_of_before_holds_after_the_base_is_shortened(repo, coduck, note, isolated, start_server, tmp_path):
    sf.seed(isolated, FILES, remote=False)
    store = sf.state_path(isolated)
    g.create_branch(repo.root, "release", "main")
    main = g.commit_of(repo.root, "main")
    g.fetched(repo.root, "origin/main", main)
    g.git(repo.root, "config", "remote.upstream.url", UPSTREAM)
    g.fetched(repo.root, "upstream/release/1.5", main)
    kinds = {"ready": (), "rebased": (), "tracked": ("-b", "origin/main"), "elsewhere": ("-b", "upstream/release/1.5")}
    worktrees = {"approved": repo.worktree} | {kind: g.branch_worktree(repo, kind, {f"{kind}.txt": f"{kind}\n"}, f"Add {kind}") for kind in kinds}
    server = start_server()
    opened = {kind: coduck.opened(coduck(path, "review", "new", *kinds.get(kind, ()), note(f"# Review {kind}\n"))) for kind, path in worktrees.items()}
    for name in opened.values():
        server.post_all(name, "approve", "Fine.").expect_ok()
    g.pushed(worktrees["ready"])
    coduck.ok(worktrees["ready"], "review", "ready")
    coduck.ok(worktrees["rebased"], "review", "set", "base", "release")
    server.stop()
    old = {kind: g.as_format_8(store, name, repo.root) for kind, name in opened.items()}
    local = {"approved": "refs/heads/main", "ready": "refs/heads/main", "rebased": "refs/heads/release"}
    assert {kind: g.read_review(store, name).review["base"] for kind, name in old.items()} == local | {"tracked": "refs/remotes/origin/main", "elsewhere": "refs/remotes/upstream/release/1.5"}

    result = migrate(coduck, tmp_path)

    assert result.status == 0, result.err
    # Rules 356 and 361: a remote's branch keeps the remote by its URL, from how the product was found or else from the clone.
    assert {kind: (g.read_review(store, name).review["base"], g.read_review(store, name).review.get("baseRemote")) for kind, name in old.items()} == {
        "approved": ("main", None),
        "ready": ("main", None),
        "rebased": ("release", None),
        "tracked": ("main", g.ORIGIN),
        "elsewhere": ("release/1.5", UPSTREAM),
    }
    server = start_server()
    assert {kind: server.entry(name)["status"] for kind, name in old.items()} == {"approved": "approved", "ready": "ready", "rebased": "needs-input", "tracked": "approved", "elsewhere": "approved"}

    coduck.ok(worktrees["approved"], "review", "set", "base", "release")
    moved_away = server.entry(old["approved"])["status"]
    coduck.ok(worktrees["approved"], "review", "set", "base", "main")

    assert (moved_away, server.entry(old["approved"])["status"]) == ("needs-input", "approved")
    assert server.review(old["ready"])["status"] == "ready"


def test_migrate_run_twice_writes_nothing_the_second_time(repo, coduck, note, isolated, start_server, tmp_path):
    s = written_before(repo, coduck, note, isolated, start_server)
    first = migrate(coduck, tmp_path)
    settled = (g.refs(s.store), registry(isolated).read_text())

    again = migrate(coduck, tmp_path)

    assert sf.outcome(first) == (0, f"{NOTHING_LEFT}\n{brought(2, 1)}\n", "")
    assert sf.outcome(again) == (0, f"{NOTHING_LEFT}\n{IN_FORMAT}\n", "")
    assert (g.refs(s.store), registry(isolated).read_text()) == settled

    late_tree = g.branch_worktree(repo, "late", {"late.txt": "late\n"}, "Add late")
    late = g.as_format_8(s.store, coduck.opened(coduck(late_tree, "review", "new", note("# Add late\n"))), repo.root)
    tip = g.commit_of(s.store, g.review_ref(late))
    others = {ref: sha for ref, sha in g.refs(s.store).items() if ref != g.review_ref(late)}
    left = migrate(coduck, tmp_path)

    assert sf.outcome(left) == (0, f"{NOTHING_LEFT}\n{brought(1, 0)}\n", "")
    assert {ref: sha for ref, sha in g.refs(s.store).items() if ref != g.review_ref(late)} == others
    assert g.commit_info(s.store, g.review_ref(late)).parents == [tip]
    done = (g.refs(s.store), registry(isolated).read_text())
    assert sf.outcome(migrate(coduck, tmp_path)) == (0, f"{NOTHING_LEFT}\n{IN_FORMAT}\n", "")
    assert (g.refs(s.store), registry(isolated).read_text()) == done


def test_every_thread_log_and_edit_is_byte_for_byte_as_it_was(repo, coduck, note, isolated, start_server, tmp_path):
    s = written_before(repo, coduck, note, isolated, start_server, described=True)
    records = {g.review_ref(name): "review.json" for name in s.reviews} | {COMMENTS: "comments.json"}
    files = {ref: g.tree_files(s.store, tip) for ref, tip in s.tips.items()}
    histories = {ref: g.history(s.store, tip) for ref, tip in s.tips.items()}
    (first, _) = s.reviews
    described = [events[0]["anchor"] for events in g.read_review(s.store, first).threads.values() if events[0]["type"] == "open" and "path" not in events[0]["anchor"]]
    kinds = {path.split("/")[0] for path in files[g.review_ref(first)]}

    result = migrate(coduck, tmp_path)

    assert result.status == 0, result.err
    assert kinds >= {"threads", "edits", "notes"}
    assert [set(anchor) for anchor in described] == [{"side", "startLine", "endLine", "commit"}]
    for ref, record in records.items():
        tip = g.commit_of(s.store, ref)
        after = g.tree_files(s.store, tip)
        assert {path: blob for path, blob in after.items() if path != record} == {path: blob for path, blob in files[ref].items() if path != record}, ref
        assert g.history(s.store, tip)[1:] == histories[ref], ref


# ==== two machines on one remote


OTHER_ISSUE = "2-keep-the-titles-short"
SHARED = FILES | {f"issues/{OTHER_ISSUE}.md": sf.issue("Keep the titles short", text="A title holds at most ten words.")}
OTHER_COMMENTS = sf.comments_ref("issues", OTHER_ISSUE)
KEPT = (sf.MAIN, "refs/coduck/")
FETCHED = "refs/fetched/"
ASKED = "Is the limit a hundred words?"


@dataclass
class Machines:
    """Two machines on one remote as 1.7.2 left them, each server having pushed and fetched everything before it was
    stopped: the state repository of the first, the test's own; the state folder of the second, a copy of the first's;
    the remote, a bare repository that holds every ref as both do; each ref of comments, in format 2, with its tip; and
    the review of the repo's branch, which both hold in the format this version reads."""

    store: Path
    second: Path
    remote: Path
    comments: dict[str, str]
    review: str

    @property
    def env(self) -> dict[str, str | None]:
        """What a command of the second machine runs with."""
        return {"XDG_STATE_HOME": str(self.second)}

    @property
    def copy(self) -> Path:
        """The state repository of the second machine."""
        return self.second / "coduck" / sf.FOLDER


def two_machines(repo: g.Repo, coduck, note, isolated, start_server, tmp_path: Path) -> Machines:
    """A state repository with a review and a thread with its answer on each of two issues, written by this version,
    its comments then made into the form 1.7.2 kept them in; its remote set, which pushes every ref there; and a copy
    of its state folder, the second machine."""
    sf.seed(isolated, SHARED, remote=False)
    store = sf.state_path(isolated)
    server = start_server()
    review = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    for name in (ISSUE, OTHER_ISSUE):
        asked = server.new_comment("issues", name, ASKED)
        server.comment("issues", name, "reply", thread=asked, body="Yes, a hundred.").expect_ok()
    server.stop()
    comments = {ref: g.comments_as_format_2(store, ref) for ref in (COMMENTS, OTHER_COMMENTS)}
    remote = g.init_bare(tmp_path / "remotes" / "state.git")
    coduck.ok(tmp_path, "state", "remote", "set", remote)
    second = tmp_path / "second"
    shutil.copytree(isolated.state, second, symlinks=True)
    return Machines(store, second, remote, comments, review)


def waiting(store: Path, remote: Path) -> list[str]:
    """Each ref of the state repository at store, or of its remote, that a turn of the server's sync would push or
    take in: one whose commit here, whose copy of what the remote holds and whose commit at the remote are not one
    commit."""
    here, there = g.refs(store, "refs/"), g.refs(remote, KEPT)
    names = sorted({ref for ref in here if ref.startswith(KEPT)} | set(there))
    return [ref for ref in names if len({here.get(ref), here.get(f"{FETCHED}{ref.removeprefix('refs/')}"), there.get(ref)}) != 1]


def asked_in(coduck, cwd: Path, name: str, env: dict | None = None) -> list[str]:
    """The first message of each thread on the issue, as the command of a machine reads its comments."""
    shown = coduck.ok(cwd, "issue", "comments", "-j", name, env=env)
    return [next(event["body"] for event in thread["events"] if event["type"] == "message") for thread in json.loads(shown.out)["threads"]]


def test_a_second_machine_takes_in_what_the_first_migrated_and_pushed(repo, coduck, note, isolated, start_server, tmp_path):
    m = two_machines(repo, coduck, note, isolated, start_server, tmp_path)
    first = migrate(coduck, tmp_path)
    g.git(m.store, "push", "-q", str(m.remote), *(f"{ref}:{ref}" for ref in m.comments))
    held = g.refs(m.remote)
    unread = coduck(tmp_path, "issue", "comments", ISSUE, env=m.env)

    second = migrate(coduck, tmp_path, m.env)
    settled = g.refs(m.copy, "refs/")
    again = migrate(coduck, tmp_path, m.env)

    # The first machine, whose remote holds every ref as it does, takes nothing in and says nothing of it.
    assert sf.outcome(first) == (0, f"{NOTHING_LEFT}\n{brought(0, 2)}\n", "")
    assert (unread.status, "in format 3" in unread.err) == (1, True)
    assert sf.outcome(second) == (0, f"{NOTHING_LEFT}\n{took('2 refs of comments')}\n{IN_FORMAT}\n", "")
    assert g.refs(m.copy, KEPT) == g.refs(m.store, KEPT)
    assert {ref: g.commit_info(m.copy, tip).parents for ref, tip in g.refs(m.copy, sf.COMMENTS).items()} == {ref: [old] for ref, old in m.comments.items()}
    assert [asked_in(coduck, tmp_path, name, m.env) for name in (ISSUE, OTHER_ISSUE)] == [[ASKED]] * 2
    assert g.refs(m.remote) == held
    assert waiting(m.copy, m.remote) == []
    assert "pending: 0, held back: 0" in coduck.ok(tmp_path, "held", "list", env=m.env).out
    assert sf.outcome(again) == (0, f"{NOTHING_LEFT}\n{IN_FORMAT}\n", "")
    assert g.refs(m.copy, "refs/") == settled


def test_a_second_machine_takes_in_main_and_a_review_too_and_rewrites_what_the_remote_holds_in_the_older_format(repo, coduck, note, isolated, start_server, tmp_path):
    m = two_machines(repo, coduck, note, isolated, start_server, tmp_path)
    # The first machine migrates and writes on, and the remote gets all of it but one ref of comments.
    assert migrate(coduck, tmp_path).status == 0
    coduck.ok(repo.worktree, "review", "note", "add", note("Waits for the parser."))
    coduck.ok(tmp_path, "issue", "new", "-p", sf.REVIEWED_PRODUCT, "-t", "Written after the upgrade")
    late_tree = g.branch_worktree(repo, "late", {"late.txt": "late\n"}, "Add late")
    late = g.review_ref(coduck.opened(coduck(late_tree, "review", "new", note("# Add late\n"))))
    review = g.review_ref(m.review)
    g.git(m.store, "push", "-q", str(m.remote), f"{sf.MAIN}:{sf.MAIN}", f"{review}:{review}", f"{late}:{late}", f"{COMMENTS}:{COMMENTS}")
    held = g.refs(m.remote)
    before = g.refs(m.copy, KEPT)

    second = migrate(coduck, tmp_path, m.env)

    assert sf.outcome(second) == (0, f"{NOTHING_LEFT}\n{took('main', '1 review', '1 ref of comments')}\n{brought(0, 1)}\n", "")
    assert sorted(ref for ref, tip in g.refs(m.copy, KEPT).items() if before.get(ref) != tip) == sorted([sf.MAIN, review, COMMENTS, OTHER_COMMENTS])
    # The ref it rewrote itself holds the commit the first machine made of it, and the review that is new at the
    # remote is left for the server's first turn, with no copy.
    assert g.refs(m.copy, KEPT) == {ref: tip for ref, tip in g.refs(m.store, KEPT).items() if ref != late}
    assert f"{FETCHED}{late.removeprefix('refs/')}" not in g.refs(m.copy, FETCHED)
    assert g.refs(m.remote) == held
    assert waiting(m.copy, m.remote) == sorted([late, OTHER_COMMENTS])
    assert [asked_in(coduck, tmp_path, name, m.env) for name in (ISSUE, OTHER_ISSUE)] == [[ASKED]] * 2


def test_a_ref_that_holds_what_the_remote_lacks_is_refused_and_one_that_parted_from_the_remote_says_so(repo, coduck, note, isolated, start_server, tmp_path):
    m = two_machines(repo, coduck, note, isolated, start_server, tmp_path)
    tip = m.comments[COMMENTS]
    # A write of 1.7.2 on the second machine that its server never pushed.
    here = g.git(m.copy, "commit-tree", f"{tip}^{{tree}}", "-p", tip, input="reply by oracle-agent\n\nRole: agent\nCoduck: 1.7.2\n").strip()
    g.git(m.copy, "update-ref", COMMENTS, here, tip)
    written = (*KEPT, FETCHED)
    before = g.refs(m.copy, written)

    ahead = migrate(coduck, tmp_path, m.env)
    after_ahead = g.refs(m.copy, written)
    # And one of another machine, which the remote got meanwhile.
    there = g.git(m.copy, "commit-tree", f"{tip}^{{tree}}", "-p", tip, input="reply by Eva\n\nRole: reviewer\nCoduck: 1.7.2\n").strip()
    g.git(m.copy, "push", "-q", str(m.remote), f"{there}:{COMMENTS}")
    apart = migrate(coduck, tmp_path, m.env)

    assert sf.outcome(ahead) == (1, f"{NOTHING_LEFT}\n", f"{refused(COMMENTS)}\n")
    assert sf.outcome(apart) == (1, f"{NOTHING_LEFT}\n", f"{parted(COMMENTS)}\n")
    assert after_ahead == before == g.refs(m.copy, written)


def test_a_refusal_keeps_what_was_taken_in_and_rewrites_nothing(repo, coduck, note, isolated, start_server, tmp_path):
    m = two_machines(repo, coduck, note, isolated, start_server, tmp_path)
    tip = m.comments[COMMENTS]
    here = g.git(m.copy, "commit-tree", f"{tip}^{{tree}}", "-p", tip, input="reply by oracle-agent\n\nRole: agent\nCoduck: 1.7.2\n").strip()
    g.git(m.copy, "update-ref", COMMENTS, here, tip)
    # The first machine migrated and pushed meanwhile, so one ref here parted from the remote and one is behind it.
    assert migrate(coduck, tmp_path).status == 0
    g.git(m.store, "push", "-q", str(m.remote), *(f"{ref}:{ref}" for ref in m.comments))
    before = g.refs(m.copy, KEPT)

    result = migrate(coduck, tmp_path, m.env)

    assert sf.outcome(result) == (1, f"{NOTHING_LEFT}\n{took('1 ref of comments')}\n", f"{parted(COMMENTS)}\n")
    assert g.refs(m.copy, KEPT) == before | {OTHER_COMMENTS: g.commit_of(m.remote, OTHER_COMMENTS)}
