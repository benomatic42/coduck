"""Rules 755 to 762: what a sync run of the GitHub sync leaves for the user, and how the user settles it.

A sync run finishes every pair before it asks anything, and leaves an open item for each conflict, merged text that
waits, failure that stays, twin that is gone, paired file that is no issue file any more and twin that is named
twice; run and status end with 3 while one remains. After every sync run the folder of open items of the sync config
is written anew, with its file STATUS and the four texts of each pair whose text is open. status lists what waits,
diff shows the two values and the sync base of a pair, take records a choice that the next sync run writes to both
sides, and retry makes the next sync run try a failure again. With text_merge = "confirm" a text that merged by
lines waits, and with "auto" it is written and marked. A file that is no issue file and has no twin is named in the
plan and the report and changes no exit status.

GitHub is the stand-in of tests/ghapi.py behind the stand-in for gh of tests/ghfixtures.py, and no test reaches
GitHub."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import ghsyncfixtures as gs
import statefixtures as sf
from coduck import cli, common, syncconfig, syncdb, syncplan, syncrun, syncstores
from coduck.syncplan import Cached, Remote
from coduck.syncvalues import Base, Status
from conftest import Result

PRODUCT, REPO = gs.PRODUCT, gs.REPO
STORE = "coduck:default"
T0 = "2026-12-15T16:03:35+00:00"
T1 = "2026-12-16T09:00:00+00:00"
# The eight issue statuses of a repository, as the database keeps them once a sync run listed them.
STATUSES = tuple(
    Status(f"S_{number}", number, name, category)
    for number, (name, category) in enumerate(
        (("Draft", "backlog"), ("Backlog", "backlog"), ("Todo", "planned"), ("In progress", "started"), ("In review", "started"), ("Done", "completed"), ("Not planned", "not_planned"), ("Duplicate", "duplicate")),
        start=1,
    )
)
FIRST, SECOND, THIRD = "1-fold-accents", "2-sort-by-date", "3-crash-on-paste"
WAS = "One.\n\nTwo.\n\nThree."
# Three issues of the product: one whose title, text, state and labels all differ from its twin, the text of the two
# merging by lines; one whose text clashes with that of its twin; and one that is equal to its twin.
ISSUES = {
    FIRST: sf.issue("Fold accents", product=PRODUCT, state="in progress", labels=["search"], text="One, here.\n\nTwo.\n\nThree."),
    SECOND: sf.issue("Sort by date", product=PRODUCT, state="todo", text="One, here.\n\nTwo."),
    THIRD: sf.issue("Crash on paste", product=PRODUCT, state="todo", text="It crashes."),
}
TWINS = {FIRST: f"{REPO}#1", SECOND: f"{REPO}#2", THIRD: f"{REPO}#3"}
ON_GITHUB = {
    FIRST: {"title": "Fold all accents", "text": "One.\n\nTwo.\n\nThree, there.", "state": "S_3", "labels": frozenset({"search", "ui"})},
    SECOND: {"title": "Sort by date", "text": "One, there.\n\nTwo.", "state": "S_3", "labels": frozenset()},
    THIRD: {"title": "Crash on paste", "text": "It crashes.", "state": "S_3", "labels": frozenset()},
}
BASES = {
    FIRST: {"title": Base("Fold accent", "Fold accent"), "text": Base(WAS, WAS), "state": Base("todo", "S_3"), "labels": Base(frozenset({"search"}), frozenset({"search"}))},
    SECOND: {"text": Base("One.\n\nTwo.", "One.\n\nTwo.")},
    THIRD: {},
}
MERGED = "One, here.\n\nTwo.\n\nThree, there."
CLASH = "<<<<<<< local\nOne, here.\n=======\nOne, there.\n>>>>>>> GitHub\n\nTwo."
# What holds the lock of a sync run until a line comes on its standard input.
HOLDER = "import sys\nfrom coduck import syncdb\nwith syncdb.lock(False):\n    print('held', flush=True)\n    sys.stdin.readline()\n"
SETTLES = {
    "C": "C: a conflict. coduck gh sync diff ISSUE ATTRIBUTE prints both values and the sync base, and coduck gh sync take ISSUE ATTRIBUTE local, or github, takes one of them; for a text, a file of your own can take their place.",
    "W": "W: a merged text that waits. coduck gh sync take ISSUE text merged takes the merge, and local, github or a file of your own takes another text.",
    "F": "F: a failure that stays. Take its cause away, then coduck gh sync retry ISSUE makes the next sync run try again.",
    "G": "G: a twin that is gone. Empty the twin field of the local issue to get a new twin, or write another issue into it.",
    "H": "H: a paired file that is no issue file any more, or an issue with a twin that CoDuck cannot read. Mend its header.",
    "T": "T: a twin that is named twice. Change or empty the twin fields until one local issue names it.",
}


@pytest.fixture
def typed(monkeypatch, capsys, tmp_path):
    """A command of coduck typed in the folder of the test and run in the test's own process, as a version that
    syncs the title, the text, the state and the labels."""
    monkeypatch.setattr(syncconfig, "BUILT", frozenset({"title", "text", "state", "labels"}))
    monkeypatch.chdir(tmp_path)

    def run(*args: object) -> Result:
        try:
            status = cli.main([str(arg) for arg in args])
        except SystemExit as usage:
            status = int(usage.code or 0)
        said = capsys.readouterr()
        return Result(status, said.out, said.err)

    return run


@pytest.fixture
def clock(monkeypatch):
    """The time that common.now gives, which a test sets."""

    class Clock:
        now = T0

    monkeypatch.setattr(common, "now", lambda: Clock.now)
    return Clock


def paired(isolated, more: str = "") -> syncdb.Db:
    """A state repository with the three issues, a sync config work for them, registered by hand, and what a sync
    run would have kept: the issue statuses of the repository, the pair of each issue with its sync base, and the
    twin of each as it was last read. Answers the database."""
    gs.seeded(isolated, ISSUES)
    gs.kept("work", gs.coduck_config(more=more), "default")
    db = syncdb.Db()
    db.keep_statuses(REPO, STATUSES)
    for at, (name, twin) in enumerate(TWINS.items(), start=1):
        db.keep_pair(STORE, Cached(name, twin, BASES[name], None))
        db.keep_remote(Remote(twin, ON_GITHUB[name], f"I_{at}", "ada", T0, frozenset()), f'"tag-{at}"')
    return db


def item(kind: str, local: str | None, github: str | None, attribute: str | None = None, since: str | None = None) -> dict:
    return {"kind": kind, "local": local, "github": github, "attribute": attribute, "since": since}


def entry(step_id: int, step: str, local: str | None, github: str | None, attribute: str | None = None, result: str = "done") -> dict:
    """An entry of the sync log, with what the lines of STATUS read of one."""
    return {"step_id": step_id, "step": step, "local": local, "github": github, "attribute": attribute, "result": result}


def folder_of(name: str = "work") -> Path:
    return syncdb.home() / "open" / name


def held(folder: Path) -> dict[str, str]:
    """Every file of a folder, at any depth, by its path from the folder, with its text."""
    return {str(path.relative_to(folder)): path.read_text() for path in sorted(folder.rglob("*")) if path.is_file()}


def beside(folder: Path) -> list[str]:
    """The names of what stands in the folder that holds the folders of open items."""
    return sorted(path.name for path in folder.parent.iterdir())


# Rule 756: the folder of open items.


def test_a_line_of_status_is_the_mark_the_local_issue_its_twin_and_the_sync_attribute():
    """STATUS holds a line for each open item, with the mark of its kind, and for each thing the sync run did, read
    from the entries of the sync log it wrote: > for a sync attribute written to GitHub, < for one written locally,
    + for an issue created, and M for a text that merged by lines and was written to both sides, which has no line
    of its two writes. A step that failed or stayed open has no line. The lines stand pair by pair in the order of
    the local issues, and those of one pair by sync attribute; a hyphen stands where there is no twin or no sync
    attribute."""
    items = [
        item("failure", "8-h", None),
        item("named-twice", "6-f", f"{REPO}#6"),
        item("named-twice", "7-g", f"{REPO}#6"),
        item("not-issue-file", "5-e", f"{REPO}#5"),
        item("gone", "4-d", f"{REPO}#4"),
        item("failure", "3-c", f"{REPO}#3", "labels"),
        item("waits", "2-b", f"{REPO}#2", "text"),
        item("conflict", "1-a", f"{REPO}#1", "title"),
    ]
    entries = [
        entry(1, "found", "1-a", f"{REPO}#1"),
        entry(2, "write-local", "1-a", f"{REPO}#1", "labels", "begun"),
        entry(2, "write-local", "1-a", f"{REPO}#1", "labels"),
        entry(3, "write-github", "1-a", f"{REPO}#1", "state", "begun"),
        entry(3, "write-github", "1-a", f"{REPO}#1", "state"),
        entry(4, "conflict", "1-a", f"{REPO}#1", "title"),
        entry(5, "create-github", "9-i", None, None, "begun"),
        entry(5, "create-github", "9-i", f"{REPO}#9", None, "answered"),
        entry(5, "create-github", "9-i", f"{REPO}#9"),
        entry(6, "create-local", None, f"{REPO}#10", None, "begun"),
        entry(6, "create-local", "10-j", f"{REPO}#10"),
        entry(7, "write-github", "11-k", f"{REPO}#11", "text"),
        entry(8, "write-local", "11-k", f"{REPO}#11", "text"),
        entry(9, "merged", "11-k", f"{REPO}#11", "text"),
        entry(10, "write-github", "3-c", f"{REPO}#3", "labels", "begun"),
        entry(10, "write-github", "3-c", f"{REPO}#3", "labels", "failed"),
        entry(11, "write-github", "12-l", f"{REPO}#12", "title", "begun"),
    ]

    assert syncplan.status_lines(items, entries) == [
        f"C 1-a {REPO}#1 title",
        f"> 1-a {REPO}#1 state",
        f"< 1-a {REPO}#1 labels",
        f"W 2-b {REPO}#2 text",
        f"F 3-c {REPO}#3 labels",
        f"G 4-d {REPO}#4 -",
        f"H 5-e {REPO}#5 -",
        f"T 6-f {REPO}#6 -",
        f"T 7-g {REPO}#6 -",
        "F 8-h - -",
        f"+ 9-i {REPO}#9 -",
        f"+ 10-j {REPO}#10 -",
        f"M 11-k {REPO}#11 text",
    ]
    assert syncplan.status_lines([], []) == []


def test_the_folder_of_open_items_holds_status_and_the_four_texts_of_each_pair_whose_text_is_open(isolated):
    """The folder of a sync config is open/NAME among the files of the GitHub sync. It holds STATUS, a line for each
    line given, and for each pair given a folder with the local text, the text on GitHub, the text of the sync base
    and the merge by lines, each ending in a line end. The folder of an issue in CoDuck has its name, and that of a
    file its stem, a hyphen and the first 8 hex digits of the SHA-256 of its path."""
    path = "/home/ada/issues/14 add y.md"
    lines = [f"C {FIRST} {REPO}#1 text", f"W {path} {REPO}#14 text"]
    texts = {
        FIRST: {"local": "One, here.\n\nTwo.", "github": "One, there.\n\nTwo.", "base": "One.\n\nTwo.", "merged": CLASH},
        path: {"local": "Here.", "github": "There.", "base": "", "merged": "Here.\nThere."},
    }

    folder = syncdb.write_open_folder("work", lines, texts)

    of_file = f"14 add y-{hashlib.sha256(path.encode()).hexdigest()[:8]}"
    assert folder == folder_of() == syncdb.open_folder("work")
    assert held(folder) == {
        "STATUS": f"C {FIRST} {REPO}#1 text\nW {path} {REPO}#14 text\n",
        f"{FIRST}/local.md": "One, here.\n\nTwo.\n",
        f"{FIRST}/github.md": "One, there.\n\nTwo.\n",
        f"{FIRST}/base.md": "One.\n\nTwo.\n",
        f"{FIRST}/merged.md": f"{CLASH}\n",
        f"{of_file}/local.md": "Here.\n",
        f"{of_file}/github.md": "There.\n",
        f"{of_file}/base.md": "",
        f"{of_file}/merged.md": "Here.\nThere.\n",
    }
    assert beside(folder) == ["work"]


def test_the_folder_of_open_items_is_written_whole_and_holds_only_what_is_open_then(isolated):
    """A second write replaces the folder as a whole: what the first held and the second does not is gone, the
    folder of another sync config stays as it was, and nothing is left beside them. With nothing open, STATUS is
    empty."""
    syncdb.write_open_folder("work", [f"C {FIRST} {REPO}#1 text", f"W {SECOND} {REPO}#2 text"], {name: dict.fromkeys(("local", "github", "base", "merged"), "Text.") for name in (FIRST, SECOND)})
    syncdb.write_open_folder("notes", [f"> {THIRD} {REPO}#3 title"], {})

    folder = syncdb.write_open_folder("work", [f"W {SECOND} {REPO}#2 text"], {SECOND: {"local": "A.", "github": "B.", "base": "C.", "merged": "D."}})
    after = held(folder)
    emptied = held(syncdb.write_open_folder("work", [], {}))

    assert after == {"STATUS": f"W {SECOND} {REPO}#2 text\n", f"{SECOND}/local.md": "A.\n", f"{SECOND}/github.md": "B.\n", f"{SECOND}/base.md": "C.\n", f"{SECOND}/merged.md": "D.\n"}
    assert emptied == {"STATUS": ""}
    assert held(folder_of("notes")) == {"STATUS": f"> {THIRD} {REPO}#3 title\n"}
    assert beside(folder) == ["notes", "work"]


@pytest.mark.parametrize("stopped_at", [1, 2])
def test_a_stop_while_the_folder_of_open_items_is_written_leaves_no_half_folder(isolated, monkeypatch, stopped_at):
    """The folder is built beside its place and renamed into it. A writer that is stopped as the old folder is
    moved away, or as the new one is moved into its place, leaves the old folder whole or no folder, never a part of
    the new one; and the next write puts the new folder there and takes away what the stopped one left beside it."""
    old = {"STATUS": f"C {FIRST} {REPO}#1 text\n", **{f"{FIRST}/{name}.md": "Old.\n" for name in ("local", "github", "base", "merged")}}
    new = {"STATUS": f"W {SECOND} {REPO}#2 text\n", **{f"{SECOND}/{name}.md": "New.\n" for name in ("local", "github", "base", "merged")}}
    syncdb.write_open_folder("work", [f"C {FIRST} {REPO}#1 text"], {FIRST: dict.fromkeys(("local", "github", "base", "merged"), "Old.")})
    rename, calls = os.rename, []

    def stopping(source, target):
        calls.append(source)
        if len(calls) == stopped_at:
            raise KeyboardInterrupt
        rename(source, target)

    monkeypatch.setattr(syncdb.os, "rename", stopping)
    with pytest.raises(KeyboardInterrupt):
        syncdb.write_open_folder("work", [f"W {SECOND} {REPO}#2 text"], {SECOND: dict.fromkeys(("local", "github", "base", "merged"), "New.")})
    left = held(folder_of()) if folder_of().exists() else None
    monkeypatch.setattr(syncdb.os, "rename", rename)
    again = held(syncdb.write_open_folder("work", [f"W {SECOND} {REPO}#2 text"], {SECOND: dict.fromkeys(("local", "github", "base", "merged"), "New.")}))

    assert left == (old if stopped_at == 1 else None)
    assert again == new
    assert beside(folder_of()) == ["work"]


def test_the_four_texts_of_a_pair_are_its_two_texts_its_sync_base_and_their_merge_by_lines():
    """The texts of a pair whose text is open: the local text, the text on GitHub, the text of the sync base and
    the merge by lines of the two over that base, with git's markers around each clash. A pair that has no sync
    base has an empty one, over which the two texts clash as a whole."""
    clean, clean_clashes = syncplan.text_sides("One, here.\n\nTwo.\n\nThree.\n", "\nOne.\n\nTwo.\n\nThree, there.", Base(WAS, WAS), syncstores.merge_texts)
    clash, clash_clashes = syncplan.text_sides("One, here.\n\nTwo.", "One, there.\n\nTwo.", Base("One.\n\nTwo.", "One.\n\nTwo."), syncstores.merge_texts)
    apart, apart_clashes = syncplan.text_sides("Here.", "There.", None, syncstores.merge_texts)

    assert (clean, clean_clashes) == ({"local": "One, here.\n\nTwo.\n\nThree.", "github": "One.\n\nTwo.\n\nThree, there.", "base": WAS, "merged": MERGED}, False)
    assert (clash, clash_clashes) == ({"local": "One, here.\n\nTwo.", "github": "One, there.\n\nTwo.", "base": "One.\n\nTwo.", "merged": CLASH}, True)
    assert (apart, apart_clashes) == ({"local": "Here.", "github": "There.", "base": "", "merged": "<<<<<<< local\nHere.\n=======\nThere.\n>>>>>>> GitHub"}, True)


# Rule 757: status.


def test_status_lists_what_waits_with_its_marks_and_the_folder_and_ends_with_3(isolated, typed, clock):
    """status prints each open item that the last sync run of the sync config left, a line each: its mark, the
    local issue, the twin, the sync attribute and since when it waits; then the folder of open items, and for each
    kind among them how it is settled. It ends with 3."""
    db = paired(isolated)
    db.keep_open_items("work", [item("conflict", FIRST, TWINS[FIRST], "title"), item("waits", FIRST, TWINS[FIRST], "text")])
    clock.now = T1
    db.keep_open_items("work", [item("conflict", FIRST, TWINS[FIRST], "title"), item("waits", FIRST, TWINS[FIRST], "text"), item("failure", SECOND, TWINS[SECOND], "labels"), item("gone", THIRD, TWINS[THIRD])])

    ran = typed("gh", "sync", "status", "work")

    assert sf.outcome(ran) == (
        3,
        "sync config work: 4 open items\n"
        f"C  {FIRST}    {TWINS[FIRST]}  title   since {T0}\n"
        f"W  {FIRST}    {TWINS[FIRST]}  text    since {T0}\n"
        f"F  {SECOND}    {TWINS[SECOND]}  labels  since {T1}\n"
        f"G  {THIRD}  {TWINS[THIRD]}  -       since {T1}\n"
        f"folder: {folder_of()}\n" + "".join(f"{SETTLES[mark]}\n" for mark in "CWFG"),
        "",
    )


def test_status_ends_with_0_where_nothing_waits_and_says_one_open_item_as_one(isolated, typed, clock):
    """With no open item status says so, names the folder and ends with 0, also for a sync config that never ran;
    and one open item is one."""
    db = paired(isolated)

    nothing = typed("gh", "sync", "status", "work")
    db.keep_open_items("work", [item("named-twice", FIRST, TWINS[FIRST]), item("not-issue-file", SECOND, TWINS[SECOND])])
    db.keep_open_items("work", [item("named-twice", FIRST, TWINS[FIRST])])
    one = typed("gh", "sync", "status", "work")

    assert sf.outcome(nothing) == (0, f"sync config work: no open items\nfolder: {folder_of()}\n", "")
    assert sf.outcome(one) == (3, f"sync config work: 1 open item\nT  {FIRST}  {TWINS[FIRST]}  -  since {T0}\nfolder: {folder_of()}\n{SETTLES['T']}\n", "")


def test_status_j_prints_the_open_items_as_one_document(isolated, typed, clock):
    """With -j status prints one JSON document: format, config, folder, and open_items, each with its kind, local,
    github, attribute and since, in the order the sync run left them; the exit status is the same."""
    db = paired(isolated)
    items = [item("conflict", FIRST, TWINS[FIRST], "title"), item("not-issue-file", SECOND, TWINS[SECOND]), item("named-twice", THIRD, TWINS[THIRD])]
    db.keep_open_items("work", items)

    waiting = typed("gh", "sync", "status", "-j", "work")
    db.keep_open_items("work", [])
    nothing = typed("gh", "sync", "status", "-j", "work")

    assert (waiting.status, waiting.err, json.loads(waiting.out)) == (3, "", {"format": 1, "config": "work", "folder": str(folder_of()), "open_items": [one | {"since": T0} for one in items]})
    assert (nothing.status, nothing.err, json.loads(nothing.out)) == (0, "", {"format": 1, "config": "work", "folder": str(folder_of()), "open_items": []})
    assert syncplan.status_json("work", "/somewhere", [one | {"since": T0, "more": 1} for one in items]) == {"format": 1, "config": "work", "folder": "/somewhere", "open_items": [one | {"since": T0} for one in items]}


def test_status_is_refused_for_a_name_that_is_not_registered_and_reads_a_retired_sync_config(isolated, typed, clock):
    """A name that no sync config has is refused, exit 1. A retired sync config has no sync run any more, and status
    still prints what its last one left."""
    db = paired(isolated)
    db.keep_open_items("work", [item("gone", THIRD, TWINS[THIRD])])
    db.retire("work")

    unknown = typed("gh", "sync", "status", "nowhere")
    retired = typed("gh", "sync", "status", "work")

    assert sf.outcome(unknown) == (1, "", "coduck: there is no sync config nowhere; coduck gh sync list lists them\n")
    assert (retired.status, retired.out.splitlines()[:2]) == (3, ["sync config work: 1 open item", f"G  {THIRD}  {TWINS[THIRD]}  -  since {T0}"])


# Rule 758: diff.


def test_diff_prints_the_two_values_and_the_sync_base_of_each_sync_attribute_that_differs(isolated, typed):
    """diff of an issue prints, for each sync attribute in which the issue and its twin differ, the local value, the
    value on GitHub and the sync base: an issue status by its name, a set by its values, the two halves of a sync
    base where they read differently, and for a text the number of lines of each and the merge by lines."""
    paired(isolated)

    ran = typed("gh", "sync", "diff", FIRST)

    said = (
        f"{FIRST} and {TWINS[FIRST]}\n"
        "title\n"
        "  local   Fold accents\n"
        "  github  Fold all accents\n"
        "  base    Fold accent\n"
        "text\n"
        "  local   5 lines\n"
        "  github  5 lines\n"
        "  base    5 lines\n"
        "  merged  by lines, and the two sides do not clash:\n"
        "    One, here.\n"
        "\n"
        "    Two.\n"
        "\n"
        "    Three, there.\n"
        "state\n"
        "  local   in progress\n"
        "  github  Todo\n"
        "  base    todo locally, Todo on GitHub\n"
        "labels\n"
        "  local   search\n"
        "  github  search, ui\n"
        "  base    search\n"
    )
    assert sf.outcome(ran) == (0, said, "")


def test_diff_of_a_text_that_clashes_prints_the_merge_with_the_marks_of_git(isolated, typed):
    """Where the two texts clash, diff prints the merge by lines with git's markers around the clash. A sync
    attribute that has no sync base says so. An issue is named by its id and by its words as well."""
    paired(isolated)

    by_id = typed("gh", "sync", "diff", "2")
    by_words = typed("gh", "sync", "diff", "sort-by-date")
    title = typed("gh", "sync", "diff", SECOND, "title")

    said = (
        f"{SECOND} and {TWINS[SECOND]}\n"
        "text\n"
        "  local   3 lines\n"
        "  github  3 lines\n"
        "  base    3 lines\n"
        "  merged  by lines, with the marks of git where the two sides clash:\n"
        "    <<<<<<< local\n"
        "    One, here.\n"
        "    =======\n"
        "    One, there.\n"
        "    >>>>>>> GitHub\n"
        "\n"
        "    Two.\n"
    )
    assert sf.outcome(by_id) == sf.outcome(by_words) == (0, said, "")
    assert sf.outcome(title) == (0, f"{SECOND} and {TWINS[SECOND]}\ntitle\n  local   Sort by date\n  github  Sort by date\n  base    none: the pair has no sync base for it\n", "")


def test_diff_of_one_sync_attribute_prints_it_whether_it_differs_or_not(isolated, typed):
    """diff ISSUE ATTRIBUTE prints that sync attribute alone, also where the two sides hold the same; without one,
    a pair in which nothing differs says so."""
    paired(isolated)

    state = typed("gh", "sync", "diff", FIRST, "state")
    equal = typed("gh", "sync", "diff", THIRD, "state")
    nothing = typed("gh", "sync", "diff", THIRD)
    unknown = typed("gh", "sync", "diff", THIRD, "colour")

    assert sf.outcome(state) == (0, f"{FIRST} and {TWINS[FIRST]}\nstate\n  local   in progress\n  github  Todo\n  base    todo locally, Todo on GitHub\n", "")
    assert sf.outcome(equal) == (0, f"{THIRD} and {TWINS[THIRD]}\nstate\n  local   todo\n  github  Todo\n  base    none: the pair has no sync base for it\n", "")
    assert sf.outcome(nothing) == (0, f"{THIRD} and {TWINS[THIRD]}: no sync attribute differs\n", "")
    assert (unknown.status, unknown.out) == (2, "")


def test_diff_j_prints_the_values_in_full_as_one_document(isolated, typed):
    """With -j diff prints one JSON document: format, local, github, and attributes, each with its attribute, the
    values local and github in full, a set as a sorted list and an issue status as GitHub names it to the sync, by
    its id, and base with its two halves, or null; a text also holds merged, the merge by lines, and clashes."""
    paired(isolated)

    first = typed("gh", "sync", "diff", "-j", FIRST)
    second = typed("gh", "sync", "diff", "-j", SECOND, "text")
    third = typed("gh", "sync", "diff", "-j", THIRD)

    assert (first.status, first.err, json.loads(first.out)) == (
        0,
        "",
        {
            "format": 1,
            "local": FIRST,
            "github": TWINS[FIRST],
            "attributes": [
                {"attribute": "title", "local": "Fold accents", "github": "Fold all accents", "base": {"local": "Fold accent", "github": "Fold accent"}},
                {"attribute": "text", "local": "One, here.\n\nTwo.\n\nThree.", "github": "One.\n\nTwo.\n\nThree, there.", "base": {"local": WAS, "github": WAS}, "merged": MERGED, "clashes": False},
                {"attribute": "state", "local": "in progress", "github": "S_3", "base": {"local": "todo", "github": "S_3"}},
                {"attribute": "labels", "local": ["search"], "github": ["search", "ui"], "base": {"local": ["search"], "github": ["search"]}},
            ],
        },
    )
    assert json.loads(second.out) == {
        "format": 1,
        "local": SECOND,
        "github": TWINS[SECOND],
        "attributes": [{"attribute": "text", "local": "One, here.\n\nTwo.", "github": "One, there.\n\nTwo.", "base": {"local": "One.\n\nTwo.", "github": "One.\n\nTwo."}, "merged": CLASH, "clashes": True}],
    }
    assert json.loads(third.out) == {"format": 1, "local": THIRD, "github": TWINS[THIRD], "attributes": []}


def test_diff_reads_the_local_side_as_it_is_and_github_as_the_sync_last_read_it(isolated, typed, coduck, tmp_path, monkeypatch):
    """diff reads the local issue as it is now, so a change made since the last sync run shows, and takes the twin
    as the database holds it: it sends no request and starts no gh, also where one is on the PATH, and works while
    another process holds the lock of a sync run."""
    sync = gs.started(tmp_path)
    paired(isolated)
    coduck.ok(tmp_path, "issue", "set", THIRD, "title", "Crash", "on", "every", "paste")
    for name, value in sync.stand_in.env().items():
        monkeypatch.setenv(name, value)
    holder = subprocess.Popen([sys.executable, "-c", HOLDER], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout is not None and holder.stdout.readline() == "held\n"
        with pytest.raises(syncdb.Busy), syncdb.lock(False):
            pass
        ran = typed("gh", "sync", "diff", THIRD)
        status = typed("gh", "sync", "status", "work")
    finally:
        holder.communicate("\n", timeout=30)

    assert sf.outcome(ran) == (0, f"{THIRD} and {TWINS[THIRD]}\ntitle\n  local   Crash on every paste\n  github  Crash on paste\n  base    none: the pair has no sync base for it\n", "")
    assert (status.status, status.err) == (0, "")
    assert (sync.github.requests(), sync.stand_in.starts()) == ([], [])


def test_diff_is_refused_for_an_issue_that_has_no_pair_or_whose_twin_was_never_read(isolated, typed):
    """An issue that the pairs cache holds no pair of is refused, and so is one whose twin the GitHub sync has not
    read, one that is no issue of the state repository, and one whose id several issues share no more than any other
    command takes it. Each ends with 1."""
    db = paired(isolated)
    db.drop_pair(STORE, THIRD)
    with db.transaction() as connection:
        connection.execute("DELETE FROM github_issues WHERE address = ?", (TWINS[SECOND],))

    no_pair = typed("gh", "sync", "diff", THIRD)
    unread = typed("gh", "sync", "diff", SECOND)
    nowhere = typed("gh", "sync", "diff", "99")

    assert sf.outcome(no_pair) == (1, "", f"coduck: the GitHub sync holds no pair of {THIRD}: a sync run pairs an issue with the twin that its twin field names\n")
    assert sf.outcome(unread) == (1, "", f"coduck: the GitHub sync has not read {TWINS[SECOND]}, the twin of {SECOND}; a sync run reads it\n")
    assert (nowhere.status, nowhere.out, nowhere.err.startswith(f"coduck: 99 names no local issue of a sync config: no sync config for files selects the file {Path.cwd() / '99'}, and there is no issue 99")) == (1, "", True)


# The issue that diff, take and retry are given.


def test_an_issue_in_coduck_is_named_in_full_by_its_id_or_by_its_words(isolated, typed):
    """found gives the local issue store, the local issue and the twin of the pair that an issue of the current
    state repository names, in full, by its id or by its words."""
    paired(isolated)

    assert [syncrun.found(given) for given in (FIRST, "1", "fold-accents")] == [(STORE, FIRST, TWINS[FIRST])] * 3


def test_a_file_is_named_by_its_path_from_the_folder_the_command_runs_in(isolated, typed, tmp_path):
    """A file is named by its path, absolute or from the folder the command runs in, where a sync config for files
    selects it or holds it in its archive; found gives the store of that sync config, the absolute path and the
    twin. A file that two sync configs of two local issue stores select names no one issue, and is refused with
    both."""
    folder = tmp_path / "issues"
    folder.mkdir()
    file = folder / "12-fix-x.md"
    file.write_text("- state: todo\n- twin: acme/work#12\n\n# Fix x\n")
    gs.kept("notes", gs.files_config(folder))
    key = f"files:{folder}/*.md|"
    syncdb.Db().keep_pair(key, Cached(str(file), f"{REPO}#12", {}, None))

    found = [syncrun.found(given) for given in (str(file), "issues/12-fix-x.md", "./issues/../issues/12-fix-x.md")]
    gs.kept("more", gs.files_config(folder).replace("*.md", "1*.md").replace("{number}-{slug}.md", "1{number}-{slug}.md"))
    twice = typed("gh", "sync", "diff", "issues/12-fix-x.md")

    assert found == [(key, str(file), f"{REPO}#12")] * 3
    assert sf.outcome(twice) == (1, "", f"coduck: {file} is a file of more than one local issue store, that of the sync config more and that of the sync config notes, so it names no one local issue\n")


# Rule 759: take.


def test_take_records_the_side_taken_for_the_next_sync_run(isolated, typed, clock):
    """take ISSUE ATTRIBUTE local, or github, records the side for an open item of that sync attribute and says what
    the next sync run writes; it writes neither side. A later choice for the same sync attribute takes the place of
    the first."""
    db = paired(isolated)
    db.keep_open_items("work", [item("conflict", FIRST, TWINS[FIRST], "title"), item("conflict", FIRST, TWINS[FIRST], "labels")])
    before = sf.main(sf.state_path(isolated))

    local = typed("gh", "sync", "take", "1", "title", "local")
    labels = typed("gh", "sync", "take", FIRST, "labels", "github")
    clock.now = T1
    github = typed("gh", "sync", "take", "fold-accents", "title", "github")

    assert sf.outcome(local) == (0, f"the next sync run writes the local title of {FIRST} to {TWINS[FIRST]}\n", "")
    assert sf.outcome(labels) == (0, f"the next sync run writes the labels of {TWINS[FIRST]} to {FIRST}\n", "")
    assert sf.outcome(github) == (0, f"the next sync run writes the title of {TWINS[FIRST]} to {FIRST}\n", "")
    assert db.waiting(STORE) == [
        {"local": FIRST, "attribute": "labels", "kind": "take", "side": "github", "text": None, "at": T0},
        {"local": FIRST, "attribute": "title", "kind": "take", "side": "github", "text": None, "at": T1},
    ]
    assert sf.main(sf.state_path(isolated)) == before
    assert [one["kind"] for one in db.open_items("work")] == ["conflict", "conflict"]


def test_take_of_a_text_takes_the_merge_or_a_file_of_the_users_own(isolated, typed, tmp_path, clock):
    """For a text that merged by lines and waits, take ISSUE text merged records the merge. A file is taken for a
    text, a conflict or one that waits: its text is read as UTF-8 and kept whole with the choice, so that the file
    may be removed after."""
    db = paired(isolated)
    db.keep_open_items("work", [item("waits", FIRST, TWINS[FIRST], "text"), item("conflict", SECOND, TWINS[SECOND], "text")])
    made = tmp_path / "made.md"
    made.write_text("One, as I want it.\n\nTwo.\n")

    merged = typed("gh", "sync", "take", FIRST, "text", "merged")
    file = typed("gh", "sync", "take", SECOND, "text", "made.md")
    made.unlink()

    assert sf.outcome(merged) == (0, f"the next sync run writes the merge by lines to the text of {FIRST} and of {TWINS[FIRST]}\n", "")
    assert sf.outcome(file) == (0, f"the next sync run writes the text of made.md to the text of {SECOND} and of {TWINS[SECOND]}\n", "")
    assert db.waiting(STORE) == [
        {"local": FIRST, "attribute": "text", "kind": "take", "side": "merged", "text": None, "at": T0},
        {"local": SECOND, "attribute": "text", "kind": "take", "side": "file", "text": "One, as I want it.\n\nTwo.\n", "at": T0},
    ]


def test_take_is_refused_without_an_open_item(isolated, typed, tmp_path):
    """take is refused, exit 1, and records nothing: where the sync attribute of the pair has no conflict and no
    text that waits, as for a failure; for an issue without a pair; for the merge of a text whose two sides clash;
    for the merge or a file where the sync attribute is no text; and for a file that is not there or is no text in
    UTF-8."""
    db = paired(isolated)
    db.keep_open_items("work", [item("failure", FIRST, TWINS[FIRST], "labels"), item("conflict", FIRST, TWINS[FIRST], "title"), item("conflict", SECOND, TWINS[SECOND], "text")])
    db.drop_pair(STORE, THIRD)
    binary = tmp_path / "binary.md"
    binary.write_bytes(b"One.\xff\xfe")

    refused = {
        "no item": typed("gh", "sync", "take", FIRST, "state", "local"),
        "a failure": typed("gh", "sync", "take", FIRST, "labels", "github"),
        "no pair": typed("gh", "sync", "take", THIRD, "title", "local"),
        "a clash": typed("gh", "sync", "take", SECOND, "text", "merged"),
        "no text": typed("gh", "sync", "take", FIRST, "title", "merged"),
        "a file for a title": typed("gh", "sync", "take", FIRST, "title", "made.md"),
        "no file": typed("gh", "sync", "take", SECOND, "text", "nowhere.md"),
        "no UTF-8": typed("gh", "sync", "take", SECOND, "text", "binary.md"),
    }

    assert {why: sf.outcome(ran) for why, ran in refused.items()} == {
        "no item": (1, "", f"coduck: there is no open item to settle for the state of {FIRST}: no conflict, and no merged text that waits; coduck gh sync status NAME lists what waits\n"),
        "a failure": (1, "", f"coduck: there is no open item to settle for the labels of {FIRST}: no conflict, and no merged text that waits; coduck gh sync status NAME lists what waits\n"),
        "no pair": (1, "", f"coduck: the GitHub sync holds no pair of {THIRD}: a sync run pairs an issue with the twin that its twin field names\n"),
        "a clash": (1, "", f"coduck: the text of {SECOND} and that of {TWINS[SECOND]} clash, so there is no merge to take: take local or github, or mend merged.md in {folder_of() / SECOND} and give that file\n"),
        "no text": (1, "", "coduck: merged is taken for a text alone: for the title, take local or github\n"),
        "a file for a title": (1, "", "coduck: a file is taken for a text alone: for the title, take local or github\n"),
        "no file": (1, "", "coduck: the text cannot be read from nowhere.md: No such file or directory\n"),
        "no UTF-8": (1, "", "coduck: binary.md is no text in UTF-8\n"),
    }
    assert db.waiting(STORE) == []


# Rule 760: retry.


def test_retry_records_that_the_next_sync_run_tries_again_what_failed(isolated, typed, clock):
    """retry ISSUE records, for each failure that stays for the pair, that the next sync run tries it again, and
    retry ISSUE ATTRIBUTE for that sync attribute alone; it writes neither side and leaves the failure where it
    is until that sync run."""
    db = paired(isolated)
    db.fail(STORE, FIRST, "labels", "GitHub answered 422: Validation Failed", ["search"], ["search", "ui"])
    db.fail(STORE, FIRST, "title", "GitHub answered 422: Validation Failed", "Fold accents", "Fold all accents")
    db.fail(STORE, SECOND, "state", "GitHub answered 403: Forbidden", "todo", "S_3")
    db.keep_open_items("work", [item("failure", FIRST, TWINS[FIRST], "title"), item("failure", FIRST, TWINS[FIRST], "labels"), item("failure", SECOND, TWINS[SECOND], "state")])

    one = typed("gh", "sync", "retry", "2", "state")
    every = typed("gh", "sync", "retry", FIRST)

    assert sf.outcome(one) == (0, f"the next sync run tries again what failed for {SECOND}: state\n", "")
    assert sf.outcome(every) == (0, f"the next sync run tries again what failed for {FIRST}: title and labels\n", "")
    assert db.waiting(STORE) == [
        {"local": SECOND, "attribute": "state", "kind": "retry", "side": None, "text": None, "at": T0},
        {"local": FIRST, "attribute": "title", "kind": "retry", "side": None, "text": None, "at": T0},
        {"local": FIRST, "attribute": "labels", "kind": "retry", "side": None, "text": None, "at": T0},
    ]
    assert [(failure["local"], failure["attribute"]) for failure in db.failures(STORE)] == [(FIRST, "labels"), (FIRST, "title"), (SECOND, "state")]


def test_retry_takes_a_failure_of_the_pair_as_a_whole_and_an_issue_that_has_no_pair_yet(isolated, typed, clock):
    """A failure that names no sync attribute, as a twin that GitHub refused to create or one that cannot be read,
    is retried by retry ISSUE, also for an issue that has no pair yet."""
    db = paired(isolated)
    db.drop_pair(STORE, THIRD)
    db.fail(STORE, THIRD, None, "GitHub answered 422: Validation Failed", {"title": "Crash on paste"}, None)
    db.keep_open_items("work", [item("failure", THIRD, None), item("failure", SECOND, TWINS[SECOND])])

    create = typed("gh", "sync", "retry", THIRD)
    unread = typed("gh", "sync", "retry", SECOND)

    assert sf.outcome(create) == (0, f"the next sync run tries again what failed for {THIRD}\n", "")
    assert sf.outcome(unread) == (0, f"the next sync run tries again what failed for {SECOND}\n", "")
    assert db.waiting(STORE) == [
        {"local": THIRD, "attribute": None, "kind": "retry", "side": None, "text": None, "at": T0},
        {"local": SECOND, "attribute": None, "kind": "retry", "side": None, "text": None, "at": T0},
    ]


def test_retry_is_refused_where_nothing_failed(isolated, typed):
    """retry is refused, exit 1, and records nothing for a pair of which no failure stays, for a sync attribute of
    which none does, and for a conflict, which take settles."""
    db = paired(isolated)
    db.fail(STORE, FIRST, "labels", "GitHub answered 422: Validation Failed", ["search"], ["search", "ui"])
    db.keep_open_items("work", [item("failure", FIRST, TWINS[FIRST], "labels"), item("conflict", SECOND, TWINS[SECOND], "text")])

    nothing = typed("gh", "sync", "retry", THIRD)
    other = typed("gh", "sync", "retry", FIRST, "title")
    conflict = typed("gh", "sync", "retry", SECOND)

    assert sf.outcome(nothing) == (1, "", f"coduck: nothing failed for good for {THIRD}, so there is nothing to try again; coduck gh sync status NAME lists what waits\n")
    assert sf.outcome(other) == (1, "", f"coduck: nothing failed for good for the title of {FIRST}, so there is nothing to try again; coduck gh sync status NAME lists what waits\n")
    assert sf.outcome(conflict) == (1, "", f"coduck: nothing failed for good for {SECOND}, so there is nothing to try again; coduck gh sync status NAME lists what waits\n")
    assert db.waiting(STORE) == []
