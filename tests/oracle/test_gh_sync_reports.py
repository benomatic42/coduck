"""Rules 820 to 829: what a plan, a report and the sync log of the GitHub sync tell their reader, and what a sync
config is held to so that they can.

A document that a command prints with -j names an issue status as the lines do, by its name, while the sync knows
it by its id (820). The line of the log for a step that writes nothing ends with its sync attribute (821). Sync runs
and steps are numbered for the machine, over all its sync configs, and the docs say so (822). A plan lists the open
items that a sync run would leave (823). A sync run that cannot finish an open step of an earlier one, since its
lookup on GitHub failed, names that step in its report and ends with 1 (824). A sync config is not retired while it
has an open step (825). A twin that was transferred into the repository of a sync config is known again by its node
id (826). A gh that has no login for GitHub is a refusal of its own kind, which names the login and which nothing
waits out (827). A sync run that was given -y is the agreement of the user, whatever its plan held (828). new holds
the states that a GitHub filter names to those the repository has (829).

Four rules that stood already are held here as a sync run and the docs hold them: the step merged, which marks a
text that was merged by lines, is in the lists of steps of the docs (741); a sync run compares an answer of GitHub
with what it sent without regard to the case of a label (812); the built-in table of states and the same string
count as a part of every attribute value mapping where two sync configs are checked against each other, which the
docs say (626); and the changelog and the skill call the GitHub sync by its name (580).

Every command runs in the child Python of tests/ghsyncfixtures.py, with no pause after a write, against the stand-in
for GitHub of tests/ghapi.py; no test reaches GitHub."""

from __future__ import annotations

import json
import os
import re
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

import ghfixtures as gh
import ghsyncfixtures as gs
import statefixtures as sf
from coduck import cli, common, syncconfig, syncdb, syncgithub, syncrun
from coduck import gh as coduck_gh
from coduck.syncplan import Step
from conftest import Result

PRODUCT, REPO = gs.PRODUCT, gs.REPO
OTHER = "acme/notes"
NAME = "work"
STORE = "coduck:default"
KILLED = -9
# What the stand-in takes the queries of GraphQL for, which read alone.
QUERIES = ("statuses", "project", "items", "items-of", "update-times")
# What gh prints, and ends with, where it has no login for GitHub, after it noted its start with its arguments in
# a file beside itself, and what CoDuck then refuses a command with.
GH_WITHOUT_LOGIN = (
    "import sys\n"
    "with open(__file__ + '.starts', 'a') as starts:\n"
    "    starts.write(' '.join(sys.argv[1:]) + '\\n')\n"
    "sys.stderr.write('To get started with GitHub CLI, please run:  gh auth login\\n')\n"
    "sys.exit(4)\n"
)
NO_LOGIN = "gh is not logged in to GitHub, so it asked GitHub nothing: log in with gh auth login, and run this command again"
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


def test_diff_names_an_issue_status_by_the_list_of_the_repository_of_its_twin(sync, isolated, tmp_path):
    """One function names an issue status in every document, by the list of the repository of the twin, and diff -j
    gives the state of a twin through it, as plan -j does. Here another repository of the machine calls the issue
    status of the same id by another name: the twin is named by the list of its own repository, in what it holds
    and in the sync base."""
    notes = "2-notes"
    store = gs.seeded(isolated, {"1-fold-accents": issue("Fold accents"), "2-export-to-pdf": sf.issue("Export to PDF", product=notes, state="todo")}, {PRODUCT: sf.product("Work"), notes: sf.product("Notes")})
    sync.github.repo(REPO)
    sync.github.repo(OTHER)
    with sync.github.changing() as hub:
        for status in hub["repos"][REPO]["statuses"]:
            status["name"] = f"{status['name']} of work"
    sync.registered(NAME, gs.coduck_config())
    sync.registered("notes", gs.coduck_config(product=notes, repo=OTHER))
    twin = f"{OTHER}#1"
    report(sync, tmp_path, name="notes", status=(0,))
    edited(store, "2-export-to-pdf", sf.issue("Export to PDF", product=notes, state="in progress", twin=twin))

    differs = sync.run(tmp_path, "gh", "sync", "diff", "-j", "2-export-to-pdf", "state")
    plan = planned(sync, tmp_path, "notes")

    assert (differs.status, differs.err) == (0, "")
    assert json.loads(differs.out)["attributes"] == [{"attribute": "state", "local": "in progress", "github": "Todo", "base": {"local": "todo", "github": "Todo"}}]
    assert [(step["step"], step["from"], step["to"]) for step in plan["steps"]] == [("write-github", "Todo", "In progress")]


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


# Rule 824: an open step that could not be finished is named, and its sync run ends with 1.


def test_a_sync_run_that_cannot_look_up_an_open_create_names_the_step_and_ends_with_1(sync, isolated, tmp_path):
    """A create that was cut off is in doubt, and the next sync run looks its issue up among those the login
    created. Where that list cannot be read, the sync run cannot finish the step and plans nothing over it: it
    prints a report that names the step among its failures, with what GitHub answered, as text and with -j, ends
    with 1, and never with a report that says nothing is left. The step stays open, with one entry for each cause:
    a sync run that fails as the one before it did adds none, and names the step in its report all the same, so
    that sync runs which fail alike do not fill the sync log, and one that fails otherwise adds its own. No local
    issue is made for the issue that GitHub holds, and the open items stay as they were. The next sync run that can
    read the list finishes the step."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    twin = f"{REPO}#1"
    sync.github.cut("create", "after")
    cut = run(sync, tmp_path, "-y")
    sync.github.refuse("created", 500, "Server Error", times=6)

    as_json = run(sync, tmp_path, "-j", "-y")
    as_text = run(sync, tmp_path, "-y")
    sync.github.refuse("created", 403, "Forbidden")
    otherwise = json.loads(run(sync, tmp_path, "-j", "-y").out)
    left = ([(entry["run"], entry["result"], entry["answer"]) for entry in syncdb.Db().log(NAME)], [name for name in sf.files_at(store) if name.startswith("issues/")], syncdb.Db().pairs(STORE))
    found = report(sync, tmp_path, status=(0,))

    unlisted = f"it got no answer, and gh cannot list the issues that {gh.LOGIN} created in {REPO} to see whether GitHub made the twin: GitHub answered"
    answer, refused = f"{unlisted} 500: Server Error", f"{unlisted} 403: Forbidden"
    document = json.loads(as_json.out)
    assert (cut.status, as_json.status, as_json.err, as_text.status, as_text.err) == (KILLED, 1, "", 1, "")
    assert (document["status"], document["failures"]) == (1, [{"local": "1-fold-accents", "github": None, "attribute": None, "step": "create-github", "answer": answer}])
    assert (document["created"], document["pushed"], document["open_items"]) == ({"local": [], "github": []}, [], [])
    assert as_text.out == (
        f"sync run {document['run'] + 1} of {NAME}\n"
        f"  failed             create-github  1-fold-accents: {answer}\n"
        f"folder: {syncdb.open_folder(NAME)}\n"
        "A step that an earlier sync run left open could not be finished: this sync run ends with 1.\n"
    )
    assert (otherwise["status"], [one["answer"] for one in otherwise["failures"]]) == (1, [refused])
    assert left == ([(document["run"] - 1, "begun", None), (document["run"], "begun", answer), (otherwise["run"], "begun", refused)], ["issues/1-fold-accents.md"], [])
    assert (found["created"]["github"], found["failures"], text_of(store, "1-fold-accents")) == ([{"local": "1-fold-accents", "github": twin, "where": REPO}], [], issue("Fold accents", twin=twin))
    assert len([one for one in sync.github.requests() if one.op == "create"]) == 1


def test_the_docs_and_the_help_of_log_say_that_a_step_left_open_can_hold_begun_more_than_once(sync, tmp_path):
    """A sync run that could not finish an open step adds an entry that repeats what the step said last, with why,
    once for each cause, so the log of one create can hold begun several times, as above. A reader of the log meets
    such an entry with nothing else to explain it, so the page on the GitHub sync, the reference and the help of log
    say what it is."""
    helped = sync.run(tmp_path, "gh", "sync", "log", "-h")

    said_so = "a later sync run that could not finish the step"
    assert [name for name in ("sync.md", "reference.md") if said_so not in said(DOCS / name)] == []
    assert (helped.status, said_so in " ".join(helped.out.split())) == (0, True)
    assert [name for name in ("sync.md", "reference.md") if "once for each cause" not in said(DOCS / name)] == [] and "once for each cause" in " ".join(helped.out.split())


def test_a_sync_run_that_plans_nothing_over_a_create_in_doubt_keeps_the_open_items_as_they_were(sync, isolated, tmp_path):
    """A sync run that cannot look up an open create plans nothing, so it works out no open items of its own: its
    report holds those that the sync run before left, each with the time since which it waits, and they stay the
    open items of the sync config. Here a conflict waits when the create of a second issue is cut off. The sync run
    that ends with 1 names the conflict as the one before left it, and it is an open item still after that sync
    run, which wrote nothing to the pair."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    twin = f"{REPO}#1"
    report(sync, tmp_path, status=(0,))
    sync.github.edit(twin, title="Fold accents and case")
    edited(store, "1-fold-accents", issue("Fold all accents", twin=twin))
    waiting = report(sync, tmp_path, status=(3,))["open_items"]
    edited(store, "2-sort-by-date", issue("Sort by date"))
    sync.github.cut("create", "after")
    cut = run(sync, tmp_path, "-y")
    sync.github.refuse("created", 500, "Server Error", times=3)

    found = report(sync, tmp_path, status=(1,))
    kept = syncdb.Db().open_items(NAME)

    assert (cut.status, [(item["kind"], item["local"], item["github"], item["attribute"], bool(item["since"])) for item in waiting]) == (KILLED, [("conflict", "1-fold-accents", twin, "title", True)])
    assert ([one["step"] for one in found["failures"]], found["open_items"], kept) == (["create-github"], waiting, waiting)
    assert (text_of(store, "1-fold-accents"), sync.github.state_of(twin)["title"]) == (issue("Fold all accents", twin=twin), "Fold accents and case")


def test_a_sync_run_that_plans_nothing_writes_the_folder_of_open_items_with_the_texts_of_an_open_text(sync, isolated, tmp_path):
    """Every sync run that ends with a report writes the folder of open items anew, and so does one that plans
    nothing over a create in doubt. The open items it leaves are those of the sync run before, so the folder holds
    their lines in STATUS and, for a pair whose text is open, its four texts, made of the local text as it is and of
    the twin as the sync last read it."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", text="One.\n\nTwo.\n\nThree.")})
    twin = f"{REPO}#1"
    report(sync, tmp_path, status=(0,))
    sync.github.edit(twin, body="One, on GitHub.\n\nTwo.\n\nThree.")
    edited(store, "1-fold-accents", issue("Fold accents", text="One, locally.\n\nTwo.\n\nThree.", twin=twin))
    report(sync, tmp_path, status=(3,))

    def held() -> dict[str, str]:
        folder = syncdb.open_folder(NAME)
        return {str(path.relative_to(folder)): path.read_text() for path in sorted(folder.rglob("*")) if path.is_file()}

    before = held()
    edited(store, "2-sort-by-date", issue("Sort by date"))
    sync.github.cut("create", "after")
    cut = run(sync, tmp_path, "-y")
    sync.github.refuse("created", 500, "Server Error", times=3)

    found = report(sync, tmp_path, status=(1,))

    assert (cut.status, found["folder"], [(item["kind"], item["attribute"]) for item in found["open_items"]]) == (KILLED, str(syncdb.open_folder(NAME)), [("conflict", "text")])
    assert sorted(before) == ["1-fold-accents/base.md", "1-fold-accents/github.md", "1-fold-accents/local.md", "1-fold-accents/merged.md", "STATUS"]
    assert (before["1-fold-accents/local.md"], before["1-fold-accents/github.md"]) == ("One, locally.\n\nTwo.\n\nThree.\n", "One, on GitHub.\n\nTwo.\n\nThree.\n")
    assert held() == before | {"STATUS": f"C 1-fold-accents {twin} text\n"}


def test_a_sync_run_that_plans_nothing_drops_no_choice_of_the_user(sync, isolated, tmp_path):
    """A choice of coduck gh sync take waits until its write is done. A sync run drops a choice that has nothing left
    to settle, which it tells from its plan and the open items it leaves. A sync run that plans nothing over a
    create in doubt read neither side and made no plan, so it drops none: here the choice of a side for a conflict
    whose write got no answer in the sync run before, so that no open item holds it any more. The sync run that can
    look the create up writes the choice."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    twin = f"{REPO}#1"
    report(sync, tmp_path, status=(0,))
    sync.github.edit(twin, title="Fold accents and case")
    edited(store, "1-fold-accents", issue("Fold all accents", twin=twin))
    report(sync, tmp_path, status=(3,))
    took = sync.run(tmp_path, "gh", "sync", "take", "1-fold-accents", "title", "local")
    sync.github.refuse("update", 0, "error connecting to api.github.com", times=syncrun.TRIES)
    unanswered = report(sync, tmp_path, status=(3,))
    edited(store, "2-sort-by-date", issue("Sort by date"))
    sync.github.cut("create", "after")
    cut = run(sync, tmp_path, "-y")
    sync.github.refuse("created", 500, "Server Error", times=3)

    def waits() -> list[tuple[str, str, str, str]]:
        return [(choice["local"], choice["attribute"], choice["kind"], choice["side"]) for choice in syncdb.Db().waiting(STORE)]

    found = report(sync, tmp_path, status=(1,))
    kept = waits()
    later = report(sync, tmp_path, status=(0,))

    assert (took.status, unanswered["open_items"], cut.status) == (0, [], KILLED)
    assert ([one["step"] for one in found["failures"]], kept) == (["create-github"], [("1-fold-accents", "title", "take", "local")])
    assert ([(one["attribute"], one["to"]) for one in later["pushed"] if one["local"] == "1-fold-accents"], waits(), sync.github.state_of(twin)["title"]) == ([("title", "Fold all accents")], [], "Fold all accents")


def test_any_open_step_that_a_sync_run_could_not_finish_is_named_and_ends_it_with_1(sync, isolated, tmp_path, monkeypatch, capsys):
    """What says that an open step could not be finished is one function of a sync run, for a step of any kind:
    it writes an entry of this sync run that repeats what the step says of itself, with why, and the report, which is
    made from the entries of the sync run, names the step among its failures and ends with 1. Here a step that
    plans may go on over, as the post of a comment, could not be looked up where the open posts are finished,
    before the plan: only a create in doubt keeps a sync run from its plan, so the sync run carries its plan, and
    ends with 1 all the same, also where nothing else is left."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents"), "2-sort-by-date": issue("Sort by date")})
    first = f"{REPO}#1"
    report(sync, tmp_path, status=(0,))
    edited(store, "2-sort-by-date", issue("Sort by date and title", twin=f"{REPO}#2"))
    db = syncdb.Db()
    posted = db.begin(1, NAME, str(db.config(NAME)[0]["digest"]), Step("post", "1-fold-accents", first, "comments", None, None, None, None), gh.LOGIN)
    for name, value in sync.stand_in.env().items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(syncrun, "WRITE_PAUSE", 0)

    def unlisted(self):
        self.unfinished(self.db.open_steps(NAME)[0], "gh cannot list the comments of its twin: GitHub answered 500: Server Error")

    monkeypatch.setattr(syncrun.Run, "finish_comments", unlisted)

    status = cli.main(["gh", "sync", "run", "-j", "-y", NAME])

    found = json.loads(capsys.readouterr().out)
    assert (status, found["status"], [one["local"] for one in found["pushed"]], found["open_items"]) == (1, 1, ["2-sort-by-date"], [])
    assert found["failures"] == [{"local": "1-fold-accents", "github": first, "attribute": "comments", "step": "post", "answer": "gh cannot list the comments of its twin: GitHub answered 500: Server Error", "message": None}]
    assert [(entry["run"], entry["result"]) for entry in syncdb.Db().log(NAME) if entry["step_id"] == posted] == [(1, "begun"), (found["run"], "begun")]


# Rule 825: retire and new -r wait for the open steps.

# What retiring the sync config of the tests is refused with while the create of its first issue is open.
HAS_OPEN_STEP = (
    "coduck: the sync config work has an open step, step 1, create-github of 1-fold-accents, and is not retired while it has one: "
    "a sync run finishes it, and the open step of a retired sync config would hold its issue back from every other sync config for good; run coduck gh sync run work first\n"
)


def test_retire_is_refused_while_the_sync_config_has_an_open_step(sync, isolated, tmp_path):
    """Only a sync run of its own sync config finishes an open step, and a retired sync config gets none: its open
    step would hold the issue it names back from every other sync config for good. So retire is refused while the
    sync config has an open step, in words that name the step and say that a sync run finishes it, and nothing is
    retired. Once a sync run has finished the step, retire ends the sync config."""
    started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    sync.github.cut("create", "after")
    cut = run(sync, tmp_path, "-y")

    refused = sync.run(tmp_path, "gh", "sync", "retire", NAME)
    held = [(row["name"], row["retired"]) for row in syncdb.Db().configs()]
    finished = report(sync, tmp_path, status=(0,))
    retired = sync.run(tmp_path, "gh", "sync", "retire", NAME)

    assert (cut.status, sf.outcome(refused), held) == (KILLED, (1, "", HAS_OPEN_STEP), [(NAME, None)])
    assert (finished["created"]["github"], syncdb.Db().open_steps(NAME)) == ([{"local": "1-fold-accents", "github": f"{REPO}#1", "where": REPO}], [])
    assert sf.outcome(retired) == (0, "retired sync config work\n", "") and syncdb.Db().configs()[0]["retired"] is not None


def test_new_with_r_is_refused_while_the_sync_config_it_retires_has_an_open_step(sync, isolated, tmp_path):
    """new -r OLD retires OLD, so it is held to what retire is: while OLD has an open step, it is refused in the
    words of retire, before it asks GitHub anything, nothing is registered and OLD is not retired. Once a sync run
    of OLD has finished the step, new -r OLD registers the sync config in the place of OLD, and a sync run of that
    one has the pair and creates no second twin."""
    started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    file = sync.written("work2", gs.coduck_config())
    sync.github.cut("create", "after")
    cut = run(sync, tmp_path, "-y")
    asked = len(sync.github.requests())

    refused = sync.run(tmp_path, "gh", "sync", "new", "-r", NAME, "work2", file)
    held = ([(row["name"], row["retired"]) for row in syncdb.Db().configs()], len(sync.github.requests()) - asked)
    report(sync, tmp_path, status=(0,))
    replaced = sync.run(tmp_path, "gh", "sync", "new", "-r", NAME, "work2", file)
    later = report(sync, tmp_path, name="work2", status=(0,))

    assert (cut.status, sf.outcome(refused), held) == (KILLED, (1, "", HAS_OPEN_STEP), ([(NAME, None)], 0))
    assert (replaced.status, replaced.err, {row["name"]: row["retired"] is not None for row in syncdb.Db().configs()}) == (0, "", {NAME: True, "work2": False})
    assert (later["created"], sorted(sync.github.holds()["issues"])) == ({"local": [], "github": []}, [f"{REPO}#1"])


def test_a_sync_config_whose_file_is_gone_or_changed_is_retired_over_an_open_step(sync, isolated, tmp_path):
    """A sync run is made only for a sync config whose file is as it was registered. While it is, retire and new -r
    OLD are refused for an open step. Once that file is gone or changed, no sync run can finish the step, and
    retiring the sync config is the way on from it: neither command is refused for the step, which stays open in the
    sync log."""
    notes = "2-notes"
    gs.seeded(isolated, {"1-fold-accents": issue("Fold accents"), "2-export-to-pdf": sf.issue("Export to PDF", product=notes, state="todo")}, {PRODUCT: sf.product("Work"), notes: sf.product("Notes")})
    sync.github.repo(REPO)
    sync.github.repo(OTHER)
    sync.registered(NAME, gs.coduck_config())
    sync.registered("notes", gs.coduck_config(product=notes, repo=OTHER))
    file = sync.written("notes2", gs.coduck_config(product=notes, repo=OTHER))
    db = syncdb.Db()
    for name, local, repo in ((NAME, "1-fold-accents", REPO), ("notes", "2-export-to-pdf", OTHER)):
        db.begin(1, name, str(db.config(name)[0]["digest"]), Step("create-github", local, None, None, None, None, repo, None), gh.LOGIN)
    commands = (("retire", NAME), ("new", "-r", "notes", "notes2", file))
    refused = [sync.run(tmp_path, "gh", "sync", *words) for words in commands]
    configs = syncdb.home() / "configs"
    (configs / f"{NAME}.toml").unlink()
    with open(configs / "notes.toml", "a") as kept:
        kept.write("# a note\n")

    retired, replaced = (sync.run(tmp_path, "gh", "sync", *words) for words in commands)

    assert [(one.status, one.out, "has an open step, step" in one.err) for one in refused] == [(1, "", True)] * 2
    assert sf.outcome(retired) == (0, "retired sync config work\n", "")
    assert (replaced.status, replaced.err, replaced.out.splitlines()[:2]) == (0, "", [f"registered sync config notes2: product {notes} in default with {OTHER}", "retired sync config notes, from whose last read of GitHub notes2 goes on"])
    assert {row["name"]: row["retired"] is not None for row in syncdb.Db().configs()} == {"notes": True, "notes2": False, NAME: True}
    assert [(step[0]["config"], step[-1]["result"]) for step in syncdb.Db().open_steps(None)] == [(NAME, "begun"), ("notes", "begun")]


# Rule 580, as the changelog and the skill hold it: the GitHub sync is called by its name.


def test_the_changelog_and_the_skill_name_the_github_sync_where_they_say_what_it_keeps_and_pairs():
    """The sync alone is that of a state repository with its remote, so the changelog says what the GitHub sync
    keeps on a machine, and the skill that the GitHub sync pairs issues by the twin field."""
    changelog, skill = said(ROOT / "src" / "coduck" / "CHANGELOG.md"), said(ROOT / "src" / "coduck" / "SKILL.md")

    assert ("What the GitHub sync keeps is in `gh-sync/`" in changelog, "What the sync keeps" in changelog) == (True, False)
    assert ("the GitHub sync pairs issues by that field" in skill, "and the sync pairs issues" in skill) == (True, False)


# Rule 826: a twin that was transferred into the repository is known again by its node id.


def test_a_twin_that_was_transferred_into_the_repository_gets_no_second_local_issue(sync, isolated, tmp_path):
    """A look reads by its number only the twin of a local issue that is in the sync set. Here the local issue of a
    pair left the sync set, as an issue in inbox does, and its twin, an issue of another repository, was transferred
    into the repository of the sync config: the list of that repository holds it under an address that no twin field
    names. The look knows it again by the node id that the database keeps for the address the field names, with no
    request, so the plan follows the twin and creates no second local issue for it. The pair is merged, since its
    twin is in the sync set now, and the place the twin left is taken out of what the database holds of GitHub."""
    sync.github.repo(REPO)
    sync.github.repo(OTHER)
    far = sync.github.issue(OTHER, "Fold accents", status="Todo")
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents", twin=far)})
    report(sync, tmp_path, status=(0,))
    edited(store, "1-fold-accents", issue("Fold accents", "inbox", twin=far))
    moved = sync.github.transfer(far, REPO)
    before = len(sync.github.requests())

    plan = planned(sync, tmp_path)
    found = report(sync, tmp_path, status=(0,))
    later = report(sync, tmp_path, status=(0,))

    assert [(step["step"], step["local"], step["github"], step["to"]) for step in plan["steps"]] == [("follow", "1-fold-accents", far, moved), ("write-github", "1-fold-accents", moved, "Backlog")]
    assert (found["created"], found["moved"]) == ({"local": [], "github": []}, [{"local": "1-fold-accents", "from": far, "to": moved}])
    assert [(one["github"], one["attribute"], one["to"]) for one in found["pushed"]] == [(moved, "state", "Backlog")]
    assert ([name for name in sf.files_at(store) if name.startswith("issues/")], text_of(store, "1-fold-accents")) == (["issues/1-fold-accents.md"], issue("Fold accents", "inbox", twin=moved))
    assert [one.op for one in sync.github.requests()[before:] if one.address == far] == []
    assert ({pair.local: pair.twin for pair in syncdb.Db().pairs(STORE)}, syncdb.Db().remote(far), sync.github.state_of(moved)["status"]) == ({"1-fold-accents": moved}, None, "Backlog")
    assert (later["created"], later["moved"], later["pushed"], later["pulled"]) == ({"local": [], "github": []}, [], [], [])


# Rule 827: a gh that has no login for GitHub.


def logged_out(sync: gs.Sync, folder: Path) -> dict[str, str]:
    """The PATH of a command whose gh has no login for GitHub: a gh of the test's own, which prints what gh prints
    then and ends with 4, in a folder before the one that holds git alone."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "gh").write_text(f"#!{sys.executable} -sS\n{GH_WITHOUT_LOGIN}")
    (folder / "gh").chmod(0o755)
    return {"PATH": f"{folder}{os.pathsep}{sync.stand_in.git_folder}"}


def starts_of(folder: Path) -> list[str]:
    """The starts of the gh that has no login, in the folder `logged_out` made it in, each as its arguments."""
    noted = folder / "gh.starts"
    return noted.read_text().splitlines() if noted.exists() else []


def test_a_gh_that_has_no_login_is_told_from_one_that_did_not_reach_github(sync, tmp_path, monkeypatch):
    """gh ends with 4 where a command needs a login and it has none, and sends nothing. gh.api tells that from a gh
    that printed no answer because it did not reach GitHub: it fails as NoLogin, a refusal that names gh auth login
    and that is no kind of Unreached, so the side of GitHub does not take it for a failure that goes away and no
    request is sent again for it. A gh that printed an answer is read as ever, whatever it ends with."""
    sync.github.repo(REPO)
    answered = tmp_path / "answered"
    answered.mkdir()
    (answered / "gh").write_text(f"#!{sys.executable} -sS\nimport sys\nsys.stdout.write('HTTP/2.0 200 OK\\r\\n\\r\\n{{\"login\": \"drake\"}}')\nsys.exit(4)\n")
    (answered / "gh").chmod(0o755)
    sync.github.refuse("user", 0, "error connecting to api.github.com")
    for name, value in sync.stand_in.env().items():
        monkeypatch.setenv(name, value)
    with pytest.raises(coduck_gh.Unreached):
        coduck_gh.api("GET", "user")
    monkeypatch.setenv("PATH", logged_out(sync, tmp_path / "out")["PATH"])

    with pytest.raises(coduck_gh.NoLogin) as refused:
        coduck_gh.api("GET", "user")
    with pytest.raises(coduck_gh.NoLogin):
        syncgithub.GitHub().login()
    monkeypatch.setenv("PATH", str(answered))

    assert (str(refused.value), isinstance(refused.value, common.Refused), issubclass(coduck_gh.NoLogin, coduck_gh.Unreached)) == (NO_LOGIN, True, False)
    assert (issubclass(coduck_gh.NoLogin, syncrun.Unreachable), issubclass(syncrun.Unreachable, coduck_gh.NoLogin)) == (False, False)
    assert coduck_gh.api("GET", "user").body == {"login": "drake"}


def test_plan_run_and_new_are_refused_for_a_gh_that_has_no_login_in_words_that_name_it(sync, isolated, tmp_path):
    """Where gh has no login for GitHub, plan, run and new are refused in words that name gh auth login, each after
    one start of gh, which the gh of the test counts: nothing is tried again, as the request of a GitHub that gh did
    not reach is, three times, nothing is written to either side or registered, and the refusal is not the one for
    a GitHub that gh did not reach, which goes away."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    file = sync.written("notes", gs.coduck_config())
    out = logged_out(sync, tmp_path / "out")
    before = (len(sync.github.requests()), syncdb.Db().log(None))

    refused, starts = [], []
    for words in (("plan", NAME), ("run", "-y", NAME), ("new", "notes", file)):
        refused.append(sync.run(tmp_path, "gh", "sync", *words, env=out))
        starts.append(starts_of(tmp_path / "out"))
    sync.github.refuse("user", 0, "error connecting to api.github.com", times=3)
    unreached = sync.run(tmp_path, "gh", "sync", "plan", NAME)

    assert [sf.outcome(one) for one in refused] == [(1, "", f"coduck: {NO_LOGIN}\n")] * 3
    assert starts == [["api -i -X GET user"] * count for count in (1, 2, 3)]
    assert (unreached.status, "gh cannot reach GitHub: " in unreached.err, "gh auth login" in unreached.err) == (1, True, False)
    assert (before[0], syncdb.Db().log(None), [row["name"] for row in syncdb.Db().configs()]) == (len(sync.github.requests()) - 3, before[1], [NAME])
    assert text_of(store, "1-fold-accents") == issue("Fold accents")


def test_a_login_that_is_lost_while_a_sync_run_writes_refuses_the_sync_run_and_fails_no_step(sync, isolated, tmp_path, monkeypatch, capsys):
    """A gh that loses its login while a sync run goes refuses that sync run where it is, in the words that name the
    login: the write it was about to make is started once and not again, is no failure that stays, as a refusal of
    GitHub or of the local issue store is, and its step stays open. It is refused as any command is: it prints no
    report, and the sync run before it stays the last one that ended. The next sync run, with a login, ends that
    step and makes the write."""
    store = started(sync, isolated, {"1-fold-accents": issue("Fold accents")})
    twin = f"{REPO}#1"
    report(sync, tmp_path, status=(0,))
    ended = syncrun.last_run(syncdb.Db(), NAME)
    edited(store, "1-fold-accents", issue("Fold all accents", twin=twin))
    for name, value in sync.stand_in.env().items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(syncrun, "WRITE_PAUSE", 0)
    api = coduck_gh.api
    tried = []

    def lost(method, path, body=None, headers=None):
        if method == "PATCH":
            tried.append(path)
            raise coduck_gh.NoLogin(NO_LOGIN)
        return api(method, path, body, headers)

    monkeypatch.setattr(coduck_gh, "api", lost)

    status = cli.main(["gh", "sync", "run", "-j", "-y", NAME])

    said_then = capsys.readouterr()
    left = ([(entry["step"], entry["attribute"], entry["result"]) for entry in syncdb.Db().open_steps(NAME)[0]], syncdb.Db().failures(STORE), sync.github.state_of(twin)["title"])
    last = syncrun.last_run(syncdb.Db(), NAME)
    monkeypatch.setattr(coduck_gh, "api", api)
    found = report(sync, tmp_path, status=(0,))
    assert (status, said_then.out, said_then.err, tried) == (1, "", f"coduck: {NO_LOGIN}\n", [f"repos/{REPO}/issues/1"])
    assert left == ([("write-github", "title", "begun")], [], "Fold accents")
    assert ended is not None and last == ended
    assert ([one["to"] for one in found["pushed"]], found["failures"], sync.github.state_of(twin)["title"]) == (["Fold all accents"], [], "Fold all accents")


# Rule 828: a sync run that was given -y is the agreement.


def agreed() -> str | None:
    """The time of the first sync run of the sync config of the tests that the user agreed to, None for none."""
    return syncdb.Db().configs()[0]["agreed"]


def test_a_sync_run_given_y_is_the_agreement_also_where_its_plan_holds_nothing_to_write(sync, isolated, tmp_path):
    """The database keeps the time of the first sync run that the user agreed to, by which what writes without
    asking knows that the first creates of the sync config were agreed to. A sync run without -y whose plan holds
    nothing to write asks no question, and is no agreement. A sync run that was given -y is one, also where its plan
    held nothing to write, and the time of the first agreement stays."""
    store = started(sync, isolated, {})

    unasked = run(sync, tmp_path)
    before = agreed()
    given = run(sync, tmp_path, "-y")
    first = agreed()
    edited(store, "1-fold-accents", issue("Fold accents"))
    wrote = run(sync, tmp_path, "-y")

    assert (unasked.status, "nothing to write" in unasked.out, before) == (0, True, None)
    assert (given.status, "nothing to write" in given.out, first is not None) == (0, True, True)
    assert (wrote.status, agreed(), sync.github.state_of(f"{REPO}#1")["title"]) == (0, first, "Fold accents")


# Rule 829: the states that a GitHub filter names are those the repository has.


def filtered(states: Sequence[str], repo: str = REPO) -> str:
    """The smallest sync config for CoDuck whose GitHub filter names the states."""
    return gs.coduck_config(repo=repo, more=f"[product.github.filters]\nstate = {json.dumps(list(states))}\n")


def test_new_refuses_a_github_filter_on_a_state_that_the_repository_does_not_have(sync, isolated, tmp_path):
    """A GitHub filter on a state that names what no issue of the repository can hold would pass no issue, or, as
    a word like closed in a repository without issue statuses, another set than its writer meant. So new checks the
    values. Where the repository has issue statuses, each is the name of one of them, also of one that its owner
    made; a name that it lacks, the plain word open among them, is refused in words that name the value and list
    the issue statuses the repository has, as a row that names such a name is. Where the repository has none, the
    values are the plain words open and closed, and the name of an issue status of the built-in table, which stands
    for one of them as in a row; any other value is refused. A refusal registers nothing."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.repo(OTHER, statuses=False)
    names = "Draft, Backlog, Todo, In progress, In review, Done, Not planned, Duplicate"

    def new(name: str, states: Sequence[str], repo: str = REPO) -> Result:
        return sync.run(tmp_path, "gh", "sync", "new", name, sync.written(name, filtered(states, repo)))

    refused = [new("lacking", ["Todo", "Blocked"]), new("plain", ["open"]), new("none", ["Blocked"], OTHER), new("cased", ["Closed"], OTHER)]
    sync.github.add_status(REPO, "Blocked", "planned")
    taken = [new("made", ["Todo", "Blocked"]), new("open", ["open"], OTHER), new("closed", ["closed"], OTHER), new("done", ["Done"], OTHER)]

    without = "and the repository acme/notes has no issue statuses: there the values are open and closed, and the name of an issue status of the built-in table stands for one of them as in a row"
    assert [sf.outcome(one) for one in refused] == [
        (1, "", f"coduck: product.github.filters.state names the issue status Blocked, which the repository {REPO} lacks; its issue statuses are {names}\n"),
        (1, "", f"coduck: product.github.filters.state names the issue status open, which the repository {REPO} lacks; its issue statuses are {names}\n"),
        (1, "", f"coduck: product.github.filters.state names Blocked, {without}\n"),
        (1, "", f"coduck: product.github.filters.state names Closed, {without}\n"),
    ]
    assert ([one.status for one in taken], [row["name"] for row in syncdb.Db().configs()]) == ([0] * 4, ["closed", "done", "made", "open"])


def test_in_a_repository_without_issue_statuses_a_github_filter_names_open_and_closed(sync, isolated, tmp_path):
    """Where the repository has no issue statuses, an issue read there is open or closed with a reason. A GitHub
    filter on closed takes the issues that are closed, whatever the reason, and one on open those that are open."""
    gs.seeded(isolated, {})
    sync.github.repo(REPO, statuses=False)
    waiting = sync.github.issue(REPO, "Search is slow")
    done = sync.github.issue(REPO, "Crash on paste", state="closed:completed")
    dropped = sync.github.issue(REPO, "Sort by size", state="closed:not_planned")
    sync.registered("closed", filtered(["closed"]))
    sync.registered("open", filtered(["open"]))

    found = {name: [one["github"] for one in planned(sync, tmp_path, name)["sets"]["gh"]] for name in ("closed", "open")}

    assert found == {"closed": [done, dropped], "open": [waiting]}
