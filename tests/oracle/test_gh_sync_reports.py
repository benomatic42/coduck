"""Rules 820 to 829: what a plan, a report and the sync log of the GitHub sync tell their reader, and what a sync
config is held to so that they can.

A document that a command prints with -j names an issue status as the lines do, by its name, while the sync knows
it by its id (820). The line of the log for a step that writes nothing ends with its sync attribute (821). Sync runs
and steps are numbered for the machine, over all its sync configs, and the docs say so (822).
The step merged, which marks a text that was merged by lines (741), is in the lists of steps of the docs.
A plan lists the open items that a sync run would leave (823).
A sync run compares an answer of GitHub with what it sent without regard to the case of a label (812). The built-in
table of states and the same string count as a part of every attribute value mapping where two sync configs are
checked against each other (626), which the docs say.

Every command runs in the child Python of tests/ghsyncfixtures.py, with no pause after a write, against the stand-in
for GitHub of tests/ghapi.py; no test reaches GitHub."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from pathlib import Path

import pytest

import ghfixtures as gh
import ghsyncfixtures as gs
import statefixtures as sf
from coduck import syncconfig, syncdb
from conftest import Result

PRODUCT, REPO = gs.PRODUCT, gs.REPO
OTHER = "acme/notes"
NAME = "work"
STORE = "coduck:default"
KILLED = -9
# What the stand-in takes the queries of GraphQL for, which read alone.
QUERIES = ("statuses", "project", "items", "items-of")
# The pages of the documentation, the changelog and the skill.
ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"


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
    found = json.loads(ran.out)
    assert found["status"] == ran.status
    return found


def planned(sync: gs.Sync, cwd: Path, name: str = NAME) -> dict:
    """The document of the plan of a sync run."""
    ran = sync.run(cwd, "gh", "sync", "plan", "-j", name)
    assert (ran.status, ran.err) == (0, ""), (ran.status, ran.out, ran.err)
    return json.loads(ran.out)


def logged(sync: gs.Sync, cwd: Path, name: str = NAME) -> list[dict]:
    """The entries of the sync log as log -j gives them."""
    return json.loads(sync.run(cwd, "gh", "sync", "log", "-j", name).out)["entries"]


def said(path: Path) -> str:
    """The text of a page, each run of white space made one space, so that a search does not depend on where its
    lines break."""
    return " ".join(path.read_text().split())


def text_of(store: Path, name: str) -> str:
    return sf.file_at(store, f"issues/{name}.md")


def edited(store: Path, name: str, text: str) -> None:
    """Changes the file of a local issue as a person does, by a commit on main of the state repository."""
    sf.hand_commit(store, {f"issues/{name}.md": text}, when=None)


def writes(github: gh.GitHub, since: int = 0) -> list[str]:
    """The requests that came to the stand-in after the first `since` and that are no reads, each as what the
    stand-in took it for with the address of its issue."""
    return [f"{one.op} {one.address}" for one in github.requests()[since:] if one.method != "GET" and one.op not in QUERIES]


# Rule 820: an issue status in a document is its name.


def test_an_issue_status_is_its_name_in_the_documents_of_plan_run_and_log(sync, isolated, tmp_path):
    """The sync knows an issue status by its id, and the sync log and the sync base keep that id. The documents
    that plan, run and log print with -j give the state of a write to GitHub as the lines of those commands do, by
    the name of the issue status: in the steps of a plan, also the plan that a sync run prints where nobody can
    agree to it, in what a report pushed, and in the entries of the log. The values of a local write are local
    states, and stay."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    twin = f"{REPO}#1"
    report(sync, tmp_path, status=(0,))
    edited(store, "1-fold-accents", issue("Fold accents", "in progress", twin=twin))

    plan = planned(sync, tmp_path)
    unasked = json.loads(run(sync, tmp_path, "-j").out)
    found = report(sync, tmp_path, status=(0,))
    sync.github.edit(twin, status="Done")
    pulled = report(sync, tmp_path, status=(0,))["pulled"]
    entries = logged(sync, tmp_path)

    step = {"step": "write-github", "local": "1-fold-accents", "github": twin, "attribute": "state", "from": "Todo", "to": "In progress", "where": None}
    assert (plan["steps"], unasked["steps"]) == ([step], [step])
    assert found["pushed"] == [{"local": "1-fold-accents", "github": twin, "attribute": "state", "from": "Todo", "to": "In progress"}]
    assert pulled == [{"local": "1-fold-accents", "github": twin, "attribute": "state", "from": "in progress", "to": "complete"}]
    assert [(entry["step"], entry["from"], entry["to"]) for entry in entries if entry["attribute"] == "state"] == [
        *[("write-github", "Backlog", "Todo")] * 2,
        *[("write-github", "Todo", "In progress")] * 2,
        *[("write-local", "in progress", "complete")] * 2,
    ]
    kept = [(entry["before"], entry["after"]) for entry in syncdb.Db().log(NAME) if entry["step"] == "write-github" and entry["attribute"] == "state"]
    assert (kept, syncdb.Db().pairs(STORE)[0].base["state"].github) == ([("S_2", "S_3")] * 2 + [("S_3", "S_4")] * 2, "S_6")


# Rule 821: a step that writes nothing names its sync attribute alone.


def test_a_step_that_writes_nothing_names_its_sync_attribute_alone_in_the_log(sync, isolated, tmp_path):
    """A conflict and the mark of a text that was merged by lines write nothing, so their entries hold a sync
    attribute and no value before or after. The line that log prints for such a step ends with the sync attribute,
    as the report of a sync run prints a conflict, and not with a change from none to none; with -j its from and its
    to are null. The line of a write holds the change as before."""
    base = "One.\n\nTwo.\n\nThree."
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", text=base)})
    twin = f"{REPO}#1"
    report(sync, tmp_path, status=(0,))
    sync.github.edit(twin, title="Fold accents and case", body="One.\n\nTwo.\n\nThree, on GitHub.")
    edited(store, "1-fold-accents", issue("Fold all accents", text="One, locally.\n\nTwo.\n\nThree.", twin=twin))
    report(sync, tmp_path, status=(3,))

    printed = sync.run(tmp_path, "gh", "sync", "log", NAME)
    entries = logged(sync, tmp_path)

    lines = dict(zip([(entry["step"], entry["result"]) for entry in entries], printed.out.splitlines(), strict=True))
    silent = {entry["step"]: entry for entry in entries if entry["step"] in ("conflict", "merged")}
    assert {word: (entry["attribute"], entry["from"], entry["to"]) for word, entry in silent.items()} == {"merged": ("text", None, None), "conflict": ("title", None, None)}
    assert {word: lines[(word, "done")] for word in silent} == {word: f"{entry['at']}  run {entry['run']}  step {entry['step_id']}  {word}  done  1-fold-accents  {twin}  {entry['attribute']}" for word, entry in silent.items()}
    assert lines[("write-local", "done")].endswith(f"  write-local  done  1-fold-accents  {twin}  text: 5 lines to 5 lines")
    assert (printed.status, printed.err, "none to none" in printed.out) == (0, "", False)


# Rule 822: the numbers of sync runs and of steps count for the machine.


def test_sync_runs_and_steps_are_numbered_over_all_sync_configs_and_the_docs_say_so(sync, isolated, tmp_path):
    """A sync run and a step of the sync log have a number of the machine, not of their sync config: the first sync
    run of a second sync config is not number 1, and its steps go on from those of the first. The page on the
    GitHub sync and the reference say so, and no example of the page shows a first sync run or a first step of a
    sync config as number 1."""
    notes = "2-notes"
    gs.seeded(isolated, {"1-fold-accents": issue("Fold accents"), "2-export-to-pdf": sf.issue("Export to PDF", product=notes, state="todo")}, {PRODUCT: sf.product("Work"), notes: sf.product("Notes")})
    sync.github.repo(REPO)
    sync.github.repo(OTHER)
    sync.registered(NAME, gs.coduck_config())
    sync.registered("notes", gs.coduck_config(product=notes, repo=OTHER))

    first = report(sync, tmp_path, status=(0,))
    second = run(sync, tmp_path, "-y", name="notes")

    assert (first["run"], second.status, second.out.splitlines()[0]) == (1, 0, "sync run 2 of notes")
    assert [(entry["run"], entry["step_id"]) for entry in logged(sync, tmp_path, "notes")] == [(2, 3)] * 3 + [(2, 4)] * 2
    assert [name for name in ("sync.md", "reference.md") if "numbered over all sync configs of the machine" not in said(DOCS / name)] == []
    assert re.findall(r"sync run 1 of|run 1  step 1\b", (DOCS / "sync.md").read_text()) == []


# Rule 741, as the docs hold it: the step merged.


def test_the_docs_and_the_help_of_log_list_the_step_merged_with_what_it_means(sync, tmp_path):
    """The sync log marks a text that both sides changed and that was merged by lines and written, by a step merged.
    The page on the GitHub sync and the reference name that step in their lists of the steps, each in a sentence
    that says what it means, and the help of log names it among the steps that change neither side."""
    helped = sync.run(tmp_path, "gh", "sync", "log", "-h")

    for name in ("sync.md", "reference.md"):
        sentences = [sentence for sentence in said(DOCS / name).split(". ") if "`merged`" in sentence and "`conflict`" in sentence]
        assert [sentence for sentence in sentences if "a text that both sides changed" in sentence and "merged by lines" in sentence] != [], name
    assert (helped.status, "a text that both sides changed and that was merged by lines" in " ".join(helped.out.split())) == (0, True)


# Rule 823: a plan lists the open items a sync run would leave.


def test_plan_lists_the_open_items_that_a_sync_run_would_leave(sync, isolated, tmp_path):
    """A conflict and a merged text that waits are no steps, so a plan that held the steps alone said of a pair with
    a conflict only that a sync run would write nothing. plan prints the open items that a sync run would leave,
    after its steps, in the lines that the report of a sync run prints for them, and plan -j holds them in
    open_items, each with the fields that the report gives an open item, since null, as a plan keeps nothing. plan
    ends with 0 all the same, and the database holds no open item until a sync run left it."""
    base = "One.\n\nTwo.\n\nThree."
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date", text=base)}, gs.coduck_config(more='[sync]\ntext_merge = "confirm"\n'))
    first, second = f"{REPO}#1", f"{REPO}#2"
    report(sync, tmp_path, status=(0,))
    sync.github.edit(first, title="Fold accents and case")
    edited(store, "1-fold-accents", issue("Fold all accents", twin=first))
    sync.github.edit(second, body="One.\n\nTwo.\n\nThree, on GitHub.")
    edited(store, "2-sort-by-date", issue("Sort by date", text="One, locally.\n\nTwo.\n\nThree.", twin=second))

    printed = sync.run(tmp_path, "gh", "sync", "plan", NAME)
    found = planned(sync, tmp_path)
    kept = syncdb.Db().open_items(NAME)
    left = report(sync, tmp_path, status=(3,))

    items = [{"kind": "conflict", "local": "1-fold-accents", "github": first, "attribute": "title", "since": None}, {"kind": "waits", "local": "2-sort-by-date", "github": second, "attribute": "text", "since": None}]
    assert sf.outcome(printed) == (
        0,
        (
            "sync config work: 2 issues on GitHub and 2 local issues in its sync sets, 2 pairs\n"
            "A sync run would write nothing to either side.\n"
            "A sync run would leave 2 open items:\n"
            f"  C 1-fold-accents {first} title\n"
            f"  W 2-sort-by-date {second} text\n"
        ),
        "",
    )
    assert (list(found), found["steps"], found["open_items"], kept) == (["format", "config", "sets", "steps", "links", "not_issue_files", "open_items", "creates_left"], [], items, [])
    assert [item | {"since": None} for item in left["open_items"]] == items and all(item["since"] for item in left["open_items"])


# Rule 812, as a sync run holds it: an answer of GitHub is compared with what was sent through syncvalues.as_sent.


def labelled(sync: gs.Sync, isolated, cwd: Path, label: str) -> Path:
    """A pair that one sync run made, in a repository that has the label; answers the state repository."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    with sync.github.changing() as hub:
        hub["repos"][REPO]["labels"].append(label)
    report(sync, cwd, status=(0,))
    return store


def test_a_label_that_github_attaches_in_its_own_spelling_is_the_label_that_was_sent(sync, isolated, tmp_path):
    """GitHub knows a label without regard to case: the repository has kind-docs, the local issue gets Kind-Docs,
    and GitHub attaches kind-docs for the add of Kind-Docs. The answer holds the value that was sent, so the step is
    done in one sync run, with one write: nothing failed, nothing is an open item, the label GitHub attached does not
    come back as a second local label, each side keeps its own spelling, and the next sync run writes nothing. The
    page on the GitHub sync says so."""
    store = labelled(sync, isolated, tmp_path, "kind-docs")
    twin = f"{REPO}#1"
    edited(store, "1-fold-accents", issue("Fold accents", labels=["Kind-Docs"], twin=twin))
    before = len(sync.github.requests())

    found = report(sync, tmp_path, status=(0,))
    later = report(sync, tmp_path, status=(0,))

    assert found["pushed"] == [{"local": "1-fold-accents", "github": twin, "attribute": "labels", "from": [], "to": ["Kind-Docs"]}]
    assert (found["failures"], found["open_items"], found["pulled"], writes(sync.github, before)) == ([], [], [], [f"add-labels {twin}"])
    assert (sync.github.state_of(twin)["labels"], text_of(store, "1-fold-accents")) == (["kind-docs"], issue("Fold accents", labels=["Kind-Docs"], twin=twin))
    assert (later["pushed"], later["pulled"], later["failures"], syncdb.Db().failures(STORE)) == ([], [], [], [])
    page = said(DOCS / "sync.md")
    assert "compared without regard to case" in page and "each side keeps its own spelling" in page


def test_a_write_of_a_label_that_was_cut_off_is_found_made_in_the_spelling_of_github(sync, isolated, tmp_path):
    """A sync run that was killed after GitHub took the add of a label left its step open. The next sync run reads
    the twin, which holds the label in the spelling of the repository, and compares it with the label that the step
    sent as an answer is compared: the write was made, which that sync run reports, and it sends none."""
    store = labelled(sync, isolated, tmp_path, "kind-docs")
    twin = f"{REPO}#1"
    edited(store, "1-fold-accents", issue("Fold accents", labels=["Kind-Docs"], twin=twin))
    sync.github.cut("add-labels", "after")
    cut = run(sync, tmp_path, "-y")
    before = len(sync.github.requests())

    found = report(sync, tmp_path, status=(0,))

    assert (cut.status, sync.github.state_of(twin)["labels"]) == (KILLED, ["kind-docs"])
    assert found["pushed"] == [{"local": "1-fold-accents", "github": twin, "attribute": "labels", "from": [], "to": ["Kind-Docs"]}]
    assert (found["failures"], found["pulled"], writes(sync.github, before)) == ([], [], [])
    assert text_of(store, "1-fold-accents") == issue("Fold accents", labels=["Kind-Docs"], twin=twin)


# Rule 626, as the docs hold it: what counts as the attribute value mapping of a sync config in the clash check.


def test_the_built_in_table_and_the_same_string_count_in_the_clash_check_and_the_docs_say_so():
    """Two sync configs of one local issue store map no value differently. What a sync config leaves to the built-in
    table of states, and to the rule that a label keeps its name, is a part of its attribute value mapping there: a
    sync config with no rows clashes with one whose row maps paused to In review, since the built-in table maps it
    to Todo, and with one whose row maps the label bug to defect, since without a row bug is bug. The page on the
    GitHub sync and the reference say so."""
    rows = {"state": '[[sync.value_mappings.state]]\nlocal = "paused"\ngithub = "In review"\n', "labels": '[[sync.value_mappings.labels]]\nlocal = "bug"\ngithub = "defect"\n'}
    plain = syncconfig.checked(syncconfig.parsed(gs.coduck_config()), Path.home())
    mapped = {attribute: syncconfig.checked(syncconfig.parsed(gs.coduck_config(more=more)), Path.home()) for attribute, more in rows.items()}

    clashes = {attribute: syncconfig.clash(config, plain) or "" for attribute, config in mapped.items()}

    assert syncconfig.clash(plain, plain) is None
    assert {attribute: [word in words for word in named] for (attribute, words), named in zip(clashes.items(), (("state:", "paused", "In review", "Todo"), ("labels:", "bug", "defect")), strict=True)} == {"state": [True] * 4, "labels": [True] * 3}
    said_so = "the built-in table of states, and the same string for a label, an assignee and a milestone, count as a part of"
    assert [name for name in ("sync.md", "reference.md") if said_so not in said(DOCS / name)] == []
