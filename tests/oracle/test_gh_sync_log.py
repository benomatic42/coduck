"""Rules 739 to 744: the sync log of the GitHub sync, and a sync run that was cut off.

A sync run commits to the database of the GitHub sync step by step. Before a write to GitHub or to a local issue it
commits the first entry of the step, which says what it is about to do; for a create it commits a second entry with
the number of the new twin; it then writes the twin field of the local issue, and only then commits, in one
transaction, the entry that says the step is done and the pair with its sync base (740). So a sync run that was cut
off can be finished from the log: the next sync run of the same sync config finishes its open steps before its plan,
and a sync run of another sync config leaves alone what they name (742). A create is not made twice (739): one in
doubt is looked up among the issues the login created since the step began, once the first entry of the step is old
enough for a list of GitHub to show the issue (743). The sync base of a sync attribute moves only once both sides
hold the value, read back (741). Every step is in the log, which coduck gh sync log prints (744).

A sync run is cut off here by the stand-in for GitHub, which kills the command that sent a request, before the
request reached GitHub or after GitHub took it and before the command read the answer; no test reaches GitHub."""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

import ghfixtures as gh
import ghsyncfixtures as gs
import statefixtures as sf
from coduck import common, syncdb
from conftest import Result, environment

PRODUCT, REPO = gs.PRODUCT, gs.REPO
OTHER = "acme/notes"
NAME = "work"
STORE = "coduck:default"
KILLED = -9
# What the stand-in takes the queries of GraphQL for, which read alone.
QUERIES = ("statuses", "project", "items", "items-of")
# The child Python of a sync run that waits before it looks up a create in doubt.
DOUBT = 3
DOUBTING = f"import sys\nfrom coduck import cli, syncrun\nsyncrun.WRITE_PAUSE = 0\nsyncrun.DOUBT_SECONDS = {DOUBT}\nsys.exit(cli.main(sys.argv[1:]))\n"
# What holds the lock of a sync run until a line comes on its standard input.
HOLDER = "import sys\nfrom coduck import syncdb\nwith syncdb.lock(False):\n    print('held', flush=True)\n    sys.stdin.readline()\n"
# The fields of an entry of the sync log as log -j gives it.
FIELDS = ["at", "run", "digest", "step", "step_id", "local", "github", "attribute", "from", "to", "login", "result", "answer"]


@pytest.fixture
def sync(tmp_path: Path) -> gs.Sync:
    return gs.started(tmp_path)


def issue(title: str, state: str = "todo", text: str | None = None, **fields: str | Sequence[str] | None) -> str:
    """The file of an issue of the product of the tests."""
    return sf.issue(title, product=PRODUCT, state=state, text=text, **fields)


def started(sync: gs.Sync, isolated, issues: dict[str, str], config: str | None = None, name: str = NAME) -> Path:
    """A state repository with the issues given, the repository of the tests on GitHub where it is not there yet,
    and the smallest sync config of the two, or the one given, registered under the name; answers the state
    repository."""
    store = gs.seeded(isolated, issues)
    if REPO not in sync.github.holds()["repos"]:
        sync.github.repo(REPO)
    sync.registered(name, gs.coduck_config() if config is None else config)
    return store


def run(sync: gs.Sync, cwd: Path, *args: object, name: str = NAME) -> Result:
    return sync.run(cwd, "gh", "sync", "run", *args, name, timeout=120)


def report(sync: gs.Sync, cwd: Path, name: str = NAME, status: tuple[int, ...] = (0, 3)) -> dict:
    """One sync run that writes without asking; answers its report."""
    ran = run(sync, cwd, "-j", "-y", name=name)
    assert ran.status in status, (ran.status, ran.out, ran.err)
    return json.loads(ran.out)


def cut_off(sync: gs.Sync, cwd: Path, match: str | dict, when: str, name: str = NAME) -> None:
    """One sync run that writes without asking and is killed at the request that fits: before the request reached
    GitHub, or after GitHub took it and before the sync run read the answer."""
    sync.github.cut(match, when)
    ran = run(sync, cwd, "-y", name=name)
    assert ran.status == KILLED, (ran.status, ran.out, ran.err)


def text_of(store: Path, name: str) -> str:
    return sf.file_at(store, f"issues/{name}.md")


def edited(store: Path, name: str, text: str) -> None:
    """Changes the file of a local issue as a person does, by a commit on main of the state repository."""
    sf.hand_commit(store, {f"issues/{name}.md": text}, when=None)


def sent(github: gh.GitHub, *ops: str) -> list[gh.Request]:
    return [one for one in github.requests() if one.op in ops]


def steps(name: str = NAME) -> list[tuple]:
    """The steps of the sync log of a sync config, each as its word, its local issue, its twin, its sync attribute
    and what its entries say of it, in the order they were written."""
    found: dict[int, list[dict]] = {}
    for entry in syncdb.Db().log(name):
        found.setdefault(entry["step_id"], []).append(entry)
    return [(step[-1]["step"], step[-1]["local"], step[-1]["github"], step[-1]["attribute"], [entry["result"] for entry in step]) for step in found.values()]


def pair(local: str):
    return next((one for one in syncdb.Db().pairs(STORE) if one.local == local), None)


# Rule 739: a create is not made twice.


@pytest.mark.parametrize("when", ["before", "after"])
def test_a_create_is_not_made_twice_after_a_sync_run_was_cut_off(sync, isolated, tmp_path, when: str):
    """A sync run that is killed at the request that creates a twin leaves an open step with one entry, and a local
    issue without a twin field. The next sync run looks the issue up among those its login created: where GitHub
    took the request it finds the twin, writes the twin field and commits the pair, and where the request never
    reached GitHub it finds none and creates the twin as usual. Either way one issue is created."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", text="When a note is searched.")})
    twin = f"{REPO}#1"

    cut_off(sync, tmp_path, "create", when)
    open_step = steps()
    left = (text_of(store, "1-fold-accents"), pair("1-fold-accents"), sorted(sync.github.holds()["issues"]))
    found = report(sync, tmp_path, status=(0,))

    assert open_step == [("create-github", "1-fold-accents", None, None, ["begun"])]
    assert left == (issue("Fold accents", text="When a note is searched."), None, [twin] if when == "after" else [])
    assert (len(sent(sync.github, "create")), len(sent(sync.github, "created")), sorted(sync.github.holds()["issues"])) == (1, 1, [twin])
    assert found["created"]["github"] == [{"local": "1-fold-accents", "github": twin, "where": REPO}]
    assert (text_of(store, "1-fold-accents"), sync.github.state_of(twin)["status"]) == (issue("Fold accents", text="When a note is searched.", twin=twin), "Todo")
    held = pair("1-fold-accents")
    assert held is not None and (held.twin, sorted(held.base), held.base["state"].github) == (twin, ["assignees", "labels", "milestone", "state", "text", "title"], "S_3")
    assert (found["failures"], report(sync, tmp_path, status=(0,))["created"]) == ([], {"local": [], "github": []})


def test_a_create_that_got_no_answer_is_looked_up_before_it_is_made_again(sync, isolated, tmp_path):
    """A create that gh could not carry is not known to have failed. The sync run looks the issue up before it sends
    the create again, in the same sync run, under the same step: here the first request never reached GitHub, so
    the second creates the twin, once."""
    started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    sync.github.refuse("create", 0, "error connecting to api.github.com")

    found = report(sync, tmp_path, status=(0,))

    assert [one.op for one in sync.github.requests() if one.op in ("create", "created")] == ["create", "created", "create"]
    assert (found["created"]["github"], sorted(sync.github.holds()["issues"])) == ([{"local": "1-fold-accents", "github": f"{REPO}#1", "where": REPO}], [f"{REPO}#1"])
    assert steps()[0] == ("create-github", "1-fold-accents", f"{REPO}#1", None, ["begun", "answered", "done"])


# Rule 740: the twin field is written before the pair is committed.


def test_a_pair_whose_twin_field_was_written_is_committed_by_the_next_sync_run(sync, isolated, tmp_path):
    """A sync run writes the twin field of a new pair before it commits the pair. One that stopped between the two
    leaves a step whose second entry holds the twin, and a field that names it, while the pairs cache holds no such
    pair. The next sync run commits the pair, with its sync base as the twin was made: it sends no create, looks
    nothing up, writes no field, and finds no conflict, which a pair that the sync had not seen would give for the
    state of a twin that GitHub made in Backlog."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    twin = f"{REPO}#1"
    cut_off(sync, tmp_path, "create", "after")
    db = syncdb.Db()
    db.note(db.open_steps(NAME)[0][0]["step_id"], "answered", github=twin)
    edited(store, "1-fold-accents", issue("Fold accents", twin=twin))
    commits = len(sf.log(store))

    found = report(sync, tmp_path, status=(0,))

    assert (found["created"]["github"], found["edits"], found["conflicts"], found["open_items"]) == ([{"local": "1-fold-accents", "github": twin, "where": REPO}], [], [], [])
    assert (len(sent(sync.github, "create")), sent(sync.github, "created"), len(sf.log(store))) == (1, [], commits)
    assert [(one["attribute"], one["to"]) for one in found["pushed"]] == [("state", "S_3")]
    held = pair("1-fold-accents")
    assert held is not None and (held.twin, held.base["state"].local, held.base["state"].github) == (twin, "todo", "S_3")
    assert steps()[0] == ("create-github", "1-fold-accents", twin, None, ["begun", "answered", "done"])


def test_the_twin_field_and_the_pair_are_there_before_the_next_request(sync, isolated, tmp_path):
    """Before a sync run sends its next request after a create, the twin field of the local issue is written and
    the pair is committed with its sync base: killed at the request that gives the new twin its issue status, it
    has lost neither. The next sync run sends that request, since the local state reads as changed against the
    state the twin was made with, and creates nothing."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    twin = f"{REPO}#1"

    cut_off(sync, tmp_path, "set-status", "before")
    left = (text_of(store, "1-fold-accents"), pair("1-fold-accents"), steps())
    found = report(sync, tmp_path, status=(0,))

    held = left[1]
    assert left[0] == issue("Fold accents", twin=twin)
    assert held is not None and (held.twin, held.base["title"].local, held.base["state"].local, held.base["state"].github) == (twin, "Fold accents", "inbox", "S_2")
    assert left[2] == [("create-github", "1-fold-accents", twin, None, ["begun", "answered", "done"]), ("write-github", "1-fold-accents", twin, "state", ["begun"])]
    assert (found["created"], [(one["attribute"], one["to"]) for one in found["pushed"]], found["conflicts"]) == ({"local": [], "github": []}, [("state", "S_3")], [])
    assert (len(sent(sync.github, "create")), sync.github.state_of(twin)["status"]) == (1, "Todo")


# Rule 741: when a sync base moves.


@pytest.mark.parametrize("when", ["before", "after"])
def test_the_sync_base_moves_only_once_both_sides_hold_the_value(sync, isolated, tmp_path, when: str):
    """The sync base of a title moves in the transaction of the entry that says its write is done. A sync run that
    is killed at the write has not moved it, whether GitHub took the write or not. The next sync run ends that step
    and merges the pair again: where GitHub holds the title, both sides are equal and the sync base moves with no
    request that writes; where it does not, the title is written, once."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    report(sync, tmp_path, status=(0,))
    twin = f"{REPO}#1"
    edited(store, "1-fold-accents", issue("Fold all accents", twin=twin))

    cut_off(sync, tmp_path, "update", when)
    left = (pair("1-fold-accents"), sync.github.state_of(twin)["title"], steps()[-1])
    found = report(sync, tmp_path, status=(0,))

    assert left[0] is not None and (left[0].base["title"].local, left[0].base["title"].github) == ("Fold accents", "Fold accents")
    assert left[1:] == ("Fold all accents" if when == "after" else "Fold accents", ("write-github", "1-fold-accents", twin, "title", ["begun"]))
    assert len(sent(sync.github, "update")) == 1
    assert [one["to"] for one in found["pushed"]] == ([] if when == "after" else ["Fold all accents"])
    held = pair("1-fold-accents")
    assert held is not None and (held.base["title"].local, held.base["title"].github, sync.github.state_of(twin)["title"]) == ("Fold all accents", "Fold all accents", "Fold all accents")
    assert next(results for word, _, _, attribute, results in steps() if (word, attribute) == ("write-github", "title")) == ["begun", "done" if when == "after" else "failed"]
    assert (found["failures"], found["status"]) == ([], 0)


def test_the_sync_base_of_a_text_written_to_both_sides_moves_after_the_second_write(sync, isolated, tmp_path):
    """A text that both sides changed is merged by lines and written twice, to GitHub and locally, and its sync base
    moves after the second write. A sync run that is killed after GitHub took the first has left the sync base as it
    was; the next one writes the merge locally, and then both sides and the sync base hold it."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", text="One.\n\nTwo.\n\nThree.")})
    report(sync, tmp_path, status=(0,))
    twin = f"{REPO}#1"
    sync.github.edit(twin, body="One.\n\nTwo.\n\nThree, on GitHub.")
    edited(store, "1-fold-accents", issue("Fold accents", text="One, locally.\n\nTwo.\n\nThree.", twin=twin))
    merged = "One, locally.\n\nTwo.\n\nThree, on GitHub."

    cut_off(sync, tmp_path, "update", "after")
    left = (pair("1-fold-accents"), sync.github.state_of(twin)["body"], text_of(store, "1-fold-accents"))
    found = report(sync, tmp_path, status=(0,))

    assert left[0] is not None and (left[0].base["text"].local, left[0].base["text"].github) == ("One.\n\nTwo.\n\nThree.", "One.\n\nTwo.\n\nThree.")
    assert left[1:] == (merged, issue("Fold accents", text="One, locally.\n\nTwo.\n\nThree.", twin=twin))
    assert ([(one["attribute"], one["to"]["lines"]) for one in found["pulled"]], found["pushed"], len(sent(sync.github, "update"))) == ([("text", 5)], [], 1)
    held = pair("1-fold-accents")
    assert held is not None and (held.base["text"].local, held.base["text"].github, text_of(store, "1-fold-accents")) == (merged, merged, issue("Fold accents", text=merged, twin=twin))


# Rule 742: whose open steps a sync run finishes.


def test_a_sync_run_finishes_the_open_steps_of_its_own_sync_config_alone(sync, isolated, tmp_path):
    """Two sync configs of one product share its pairs. A sync run of the second leaves alone what an open step of
    the first names: it creates no twin for the local issue whose create was cut off, and does not finish that step.
    The next sync run of the first sync config finishes it before its plan, also where nobody could agree to a plan:
    the twin field is written, the pair committed and the twin given its issue status."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    sync.github.repo(OTHER)
    sync.registered("notes", gs.coduck_config(repo=OTHER))
    twin = f"{REPO}#1"
    cut_off(sync, tmp_path, "create", "after")

    other = report(sync, tmp_path, name="notes", status=(0,))
    between = (steps(), text_of(store, "1-fold-accents"), sorted(sync.github.holds()["issues"]))
    finished = run(sync, tmp_path)

    assert (other["created"], steps("notes")) == ({"local": [], "github": []}, [])
    assert between == ([("create-github", "1-fold-accents", None, None, ["begun"])], issue("Fold accents"), [twin])
    assert (finished.status, finished.err, f"  created on GitHub  1-fold-accents  {twin}  in {REPO}\n" in finished.out) == (0, "", True)
    assert (text_of(store, "1-fold-accents"), sync.github.state_of(twin)["status"], sorted(sync.github.holds()["issues"])) == (issue("Fold accents", twin=twin), "Todo", [twin])
    assert [results for word, *_, results in steps() if word == "create-github"] == [["begun", "answered", "done"]]
    assert report(sync, tmp_path, name="notes", status=(0,))["created"] == {"local": [], "github": []}


# Rule 743: a create in doubt.


def test_a_create_in_doubt_is_looked_up_only_once_its_first_entry_is_old_enough(sync, isolated, tmp_path):
    """A list of GitHub shows a new issue only some seconds after it was made. So the sync run that finds a create
    in doubt waits until the first entry of its step is as old as the doubt lasts, and only then lists the issues
    its login created since the step began; it asks for those of that login alone, newest first."""
    started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    cut_off(sync, tmp_path, "create", "after")
    began = common.seconds(syncdb.Db().log(NAME)[0]["at"])

    done = subprocess.run([sys.executable, "-c", DOUBTING, "gh", "sync", "run", "-j", "-y", NAME], cwd=tmp_path, env=environment({**sync.stand_in.env()}), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)

    (looked,) = sent(sync.github, "created")
    assert (done.returncode, json.loads(done.stdout)["created"]["github"]) == (0, [{"local": "1-fold-accents", "github": f"{REPO}#1", "where": REPO}])
    assert looked.at - began >= DOUBT
    assert (looked.path, {key: looked.query[key] for key in ("creator", "sort", "direction", "state")}) == (f"repos/{REPO}/issues", {"creator": gh.LOGIN, "sort": "created", "direction": "desc", "state": "all"})
    assert len(sent(sync.github, "create")) == 1


# Rule 744: every step is in the log, and coduck gh sync log prints it.


def test_every_step_of_a_sync_run_is_in_the_sync_log(sync, isolated, tmp_path):
    """Each step of a sync run is in the sync log, with the sync run, the sync config by its name and its digest,
    and the login a write to GitHub was made under: a create as three entries, begun, answered with the number of
    the new twin, and done; a write as two; and a step that changes neither side, as a pair found and a conflict,
    as one entry that says done. A text is in the log as the number of its lines and its digest."""
    sync.github.repo(REPO)
    paired = sync.github.issue(REPO, "Sort by date, newest first", status="Todo")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", text="When a note is searched."), "2-sort-by-date": issue("Sort by date", twin=paired)})
    twin = f"{REPO}#2"

    found = report(sync, tmp_path, status=(3,))
    edited(store, "1-fold-accents", issue("Fold accents", text="When a note is searched.\nOr sorted.", twin=twin))
    report(sync, tmp_path, status=(3,))

    entries = syncdb.Db().log(NAME)
    digest = syncdb.Db().config(NAME)[0]["digest"]
    assert steps() == [
        ("found", "2-sort-by-date", paired, None, ["done"]),
        ("create-github", "1-fold-accents", twin, None, ["begun", "answered", "done"]),
        ("write-github", "1-fold-accents", twin, "state", ["begun", "done"]),
        ("conflict", "2-sort-by-date", paired, "title", ["done"]),
        ("write-github", "1-fold-accents", twin, "text", ["begun", "done"]),
    ]
    assert {(entry["config"], entry["digest"]) for entry in entries} == {(NAME, digest)}
    assert [entry["run"] for entry in entries] == [found["run"]] * 7 + [found["run"] + 1] * 2
    assert [entry["login"] for entry in entries] == [None, gh.LOGIN, gh.LOGIN, gh.LOGIN, gh.LOGIN, gh.LOGIN, None, gh.LOGIN, gh.LOGIN]
    assert entries[1]["after"] == {"title": "Fold accents", "text": {"lines": 1, "digest": entries[-1]["before"]["digest"]}, "labels": []}
    assert (entries[-1]["before"]["lines"], entries[-1]["after"]["lines"], "searched" in json.dumps(entries)) == (1, 2, False)


def test_log_prints_the_entries_of_a_sync_config_as_text_and_as_json(sync, isolated, tmp_path):
    """coduck gh sync log prints every entry of the sync log of a sync config in the order it was written, a line
    each; with -j one document with the fields of each entry; and with -s those written at that time or later. It
    asks GitHub nothing, works while a sync run goes and for a sync config that is retired, and is refused for a
    name that is not registered and for a time that is none."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    twin = f"{REPO}#1"
    report(sync, tmp_path, status=(0,))
    edited(store, "1-fold-accents", issue("Fold all accents", twin=twin))
    sync.github.refuse("update", 422, "Validation Failed")
    report(sync, tmp_path, status=(3,))
    asked = len(sync.github.requests())
    holder = subprocess.Popen([sys.executable, "-c", HOLDER], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout is not None and holder.stdout.readline() == "held\n"
        printed = sync.run(tmp_path, "gh", "sync", "log", NAME)
        as_json = sync.run(tmp_path, "gh", "sync", "log", "-j", NAME)
    finally:
        holder.communicate("\n", timeout=30)
    found = json.loads(as_json.out)
    entries = found["entries"]
    since = sync.run(tmp_path, "gh", "sync", "log", "-j", "-s", entries[5]["at"], NAME)
    late = sync.run(tmp_path, "gh", "sync", "log", "-s", "2999-01-01T00:00:00+00:00", NAME)
    refused = [sync.run(tmp_path, "gh", "sync", "log", "nowhere"), sync.run(tmp_path, "gh", "sync", "log", "-s", "yesterday", NAME)]
    retired = [sync.run(tmp_path, "gh", "sync", "retire", NAME), sync.run(tmp_path, "gh", "sync", "log", NAME)]

    digest = syncdb.Db().config(NAME)[0]["digest"]
    assert (as_json.status, as_json.err, list(found), [list(entry) for entry in entries]) == (0, "", ["format", "config", "entries"], [FIELDS] * 7)
    assert (found["format"], found["config"]) == (1, NAME)
    assert [{key: value for key, value in entry.items() if key != "at"} for entry in entries[3:]] == [
        {"run": 1, "digest": digest, "step": "write-github", "step_id": 2, "local": "1-fold-accents", "github": twin, "attribute": "state", "from": "S_2", "to": "S_3", "login": gh.LOGIN, "result": "begun", "answer": None},
        {"run": 1, "digest": digest, "step": "write-github", "step_id": 2, "local": "1-fold-accents", "github": twin, "attribute": "state", "from": "S_2", "to": "S_3", "login": gh.LOGIN, "result": "done", "answer": None},
        {"run": 2, "digest": digest, "step": "write-github", "step_id": 3, "local": "1-fold-accents", "github": twin, "attribute": "title", "from": "Fold accents", "to": "Fold all accents", "login": gh.LOGIN, "result": "begun", "answer": None},
        {"run": 2, "digest": digest, "step": "write-github", "step_id": 3, "local": "1-fold-accents", "github": twin, "attribute": "title", "from": "Fold accents", "to": "Fold all accents", "login": gh.LOGIN, "result": "failed", "answer": "GitHub answered 422: Validation Failed"},
    ]
    assert [(entry["step"], entry["result"], entry["github"]) for entry in entries[:3]] == [("create-github", "begun", None), ("create-github", "answered", twin), ("create-github", "done", twin)]
    assert [common.seconds(entry["at"]) for entry in entries] == sorted(common.seconds(entry["at"]) for entry in entries)
    assert (printed.status, printed.err, printed.out) == (
        0,
        "",
        (
            f"{entries[0]['at']}  run 1  step 1  create-github  begun  1-fold-accents\n"
            f"{entries[1]['at']}  run 1  step 1  create-github  answered  1-fold-accents  {twin}\n"
            f"{entries[2]['at']}  run 1  step 1  create-github  done  1-fold-accents  {twin}\n"
            f"{entries[3]['at']}  run 1  step 2  write-github  begun  1-fold-accents  {twin}  state: Backlog to Todo\n"
            f"{entries[4]['at']}  run 1  step 2  write-github  done  1-fold-accents  {twin}  state: Backlog to Todo\n"
            f'{entries[5]["at"]}  run 2  step 3  write-github  begun  1-fold-accents  {twin}  title: "Fold accents" to "Fold all accents"\n'
            f'{entries[6]["at"]}  run 2  step 3  write-github  failed  1-fold-accents  {twin}  title: "Fold accents" to "Fold all accents"  GitHub answered 422: Validation Failed\n'
        ),
    )
    assert [entry["step_id"] for entry in json.loads(since.out)["entries"]] == [entry["step_id"] for entry in entries if entry["at"] >= entries[5]["at"]]
    assert sf.outcome(late) == (0, "", "")
    assert [sf.outcome(one) for one in refused] == [(1, "", "coduck: there is no sync config nowhere; coduck gh sync list lists them\n"), (1, "", f"coduck: 'yesterday' is no time: a time is written as {refused[1].err.rpartition(' ')[2]}")]
    assert (retired[0].status, retired[1].out, sync.github.requests()[asked:]) == (0, printed.out, [])
