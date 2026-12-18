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
import re
import subprocess
import sys
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from pathlib import Path

import pytest

import ghsyncfixtures as gs
import statefixtures as sf
from coduck import cli, common, syncdb, syncplan, syncrun, syncstores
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
    """A command of coduck typed in the folder of the test and run in the test's own process."""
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


@pytest.fixture(autouse=True)
def lock_is_free():
    """After every test the lock of a sync run is free: no command of the test holds it still."""
    yield
    with syncdb.lock(False):
        pass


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


def four(pair: str, local: str, github: str, base: str, merged: str) -> dict[str, str]:
    """The four texts of a pair as the folder of open items holds them, by their paths from it."""
    return {f"{pair}/{name}.md": f"{text}\n" for name, text in (("local", local), ("github", github), ("base", base), ("merged", merged))}


def beside(folder: Path) -> list[str]:
    """The names of what stands in the folder that holds the folders of open items."""
    return sorted(path.name for path in folder.parent.iterdir())


@contextmanager
def held_elsewhere() -> Generator[None]:
    """Another process holds the lock of a sync run for as long as the block goes, as a sync run that goes does."""
    holder = subprocess.Popen([sys.executable, "-c", HOLDER], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout is not None and holder.stdout.readline() == "held\n"
        with pytest.raises(syncdb.Busy), syncdb.lock(False):
            pass
        yield
    finally:
        holder.communicate("\n", timeout=30)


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
    local issue, the twin, the sync attribute and since when it waits; then the folder of open items, which a sync
    run wrote, and for each kind among them how it is settled. It ends with 3."""
    db = paired(isolated)
    syncdb.write_open_folder("work", [], {})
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
    """With no open item status says so and ends with 0, and one open item is one. It names the folder of open items
    only where one is there: for a sync config of which no sync run wrote one, as one that never ran, it says that
    there is none, and names no path that leads nowhere."""
    db = paired(isolated)

    never = typed("gh", "sync", "status", "work")
    syncdb.write_open_folder("work", [], {})
    nothing = typed("gh", "sync", "status", "work")
    db.keep_open_items("work", [item("named-twice", FIRST, TWINS[FIRST]), item("not-issue-file", SECOND, TWINS[SECOND])])
    db.keep_open_items("work", [item("named-twice", FIRST, TWINS[FIRST])])
    one = typed("gh", "sync", "status", "work")

    assert sf.outcome(never) == (0, "sync config work: no open items\nfolder: none: no sync run of work has written one\n", "")
    assert sf.outcome(nothing) == (0, f"sync config work: no open items\nfolder: {folder_of()}\n", "")
    assert sf.outcome(one) == (3, f"sync config work: 1 open item\nT  {FIRST}  {TWINS[FIRST]}  -  since {T0}\nfolder: {folder_of()}\n{SETTLES['T']}\n", "")


def test_status_j_prints_the_open_items_as_one_document(isolated, typed, clock):
    """With -j status prints one JSON document: format, config, folder, and open_items, each with its kind, local,
    github, attribute and since, in the order the sync run left them; the exit status is the same. folder is the
    path of the folder of open items, and null where no sync run wrote one."""
    db = paired(isolated)
    items = [item("conflict", FIRST, TWINS[FIRST], "title"), item("not-issue-file", SECOND, TWINS[SECOND]), item("named-twice", THIRD, TWINS[THIRD])]
    db.keep_open_items("work", items)

    never = typed("gh", "sync", "status", "-j", "work")
    syncdb.write_open_folder("work", [], {})
    waiting = typed("gh", "sync", "status", "-j", "work")
    db.keep_open_items("work", [])
    nothing = typed("gh", "sync", "status", "-j", "work")

    assert (never.status, never.err, json.loads(never.out)) == (3, "", {"format": 1, "config": "work", "folder": None, "open_items": [one | {"since": T0} for one in items]})
    assert (waiting.status, waiting.err, json.loads(waiting.out)) == (3, "", {"format": 1, "config": "work", "folder": str(folder_of()), "open_items": [one | {"since": T0} for one in items]})
    assert (nothing.status, nothing.err, json.loads(nothing.out)) == (0, "", {"format": 1, "config": "work", "folder": str(folder_of()), "open_items": []})
    assert syncplan.status_json("work", "/somewhere", [one | {"since": T0, "more": 1} for one in items]) == {"format": 1, "config": "work", "folder": "/somewhere", "open_items": [one | {"since": T0} for one in items]}
    assert syncplan.status_json("work", None, [])["folder"] is None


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
    values local and github in full, a set as a sorted list, and base with its two halves, or null; a text also
    holds merged, the merge by lines, and clashes. An issue status is given by its name, as the text gives it, and
    not by the id that GitHub knows it by, which says nothing to a reader; a state with no issue status is open or
    closed with its reason, and an id of which the database holds no issue status stays as it is."""
    db = paired(isolated)

    first = typed("gh", "sync", "diff", "-j", FIRST)
    second = typed("gh", "sync", "diff", "-j", SECOND, "text")
    third = typed("gh", "sync", "diff", "-j", THIRD)
    states = []
    for state in ("closed:not_planned", "S_99"):
        db.keep_remote(Remote(TWINS[THIRD], ON_GITHUB[THIRD] | {"state": state}, "I_3", "ada", T0, frozenset()), '"tag-3"')
        states.append(json.loads(typed("gh", "sync", "diff", "-j", THIRD, "state").out)["attributes"])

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
                {"attribute": "state", "local": "in progress", "github": "Todo", "base": {"local": "todo", "github": "Todo"}},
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
    assert states == [[{"attribute": "state", "local": "todo", "github": state, "base": None}] for state in ("closed:not_planned", "S_99")]


def test_diff_reads_the_local_side_as_it_is_and_github_as_the_sync_last_read_it(isolated, typed, coduck, tmp_path, monkeypatch):
    """diff reads the local issue as it is now, so a change made since the last sync run shows, and takes the twin
    as the database holds it: it sends no request and starts no gh, also where one is on the PATH, and works while
    another process holds the lock of a sync run."""
    sync = gs.started(tmp_path)
    paired(isolated)
    coduck.ok(tmp_path, "issue", "set", THIRD, "title", "Crash", "on", "every", "paste")
    for name, value in sync.stand_in.env().items():
        monkeypatch.setenv(name, value)
    with held_elsewhere():
        ran = typed("gh", "sync", "diff", THIRD)
        status = typed("gh", "sync", "status", "work")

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


def test_diff_is_refused_for_a_local_issue_that_is_gone_or_cannot_be_read_and_for_what_no_sync_config_syncs(isolated, typed, tmp_path):
    """diff is refused, exit 1, for a file that is gone while the pairs cache still holds its pair; for a paired file
    whose header broke, the open item H, with what is wrong with it; for a sync attribute that no sync config of the
    store syncs; and for a pair whose sync configs are all retired."""
    paired(isolated)
    folder = tmp_path / "issues"
    folder.mkdir()
    gs.kept("notes", gs.files_config(folder, more='[sync]\nexcluded_fields = ["labels"]\n'))
    gone, broken, whole = (folder / name for name in ("1-gone.md", "2-broken.md", "3-whole.md"))
    for at, one in enumerate((gone, broken, whole), start=1):
        gs.paired("notes", one, f"{REPO}#{at + 10}")
    gone.unlink()
    broken.write_text(file("Fold accents", state="someday", twin=f"{REPO}#12"))

    refused = {
        "gone": typed("gh", "sync", "diff", gone),
        "broken": typed("gh", "sync", "diff", "issues/2-broken.md"),
        "left out": typed("gh", "sync", "diff", whole, "labels"),
        "synced": typed("gh", "sync", "diff", whole, "title"),
    }
    syncdb.Db().retire("work")
    refused["retired"] = typed("gh", "sync", "diff", THIRD)

    assert {why: sf.outcome(ran) for why, ran in refused.items()} == {
        "gone": (1, "", f"coduck: {gone} is gone\n"),
        "broken": (1, "", f"coduck: {broken} cannot be read as an issue: line 2: \"someday\" is no state the sync config knows; its states are cancelled, complete, in progress, inbox, paused, proposed, todo\n"),
        "left out": (1, "", f"coduck: the GitHub sync holds no labels of both {whole} and {REPO}#13: no sync config that is not retired syncs it for them\n"),
        "synced": (0, f"{whole} and {REPO}#13\ntitle\n  local   Fold accents\n  github  Fold all accents\n  base    none: the pair has no sync base for it\n", ""),
        "retired": (1, "", f"coduck: no sync config that is not retired syncs {THIRD}\n"),
    }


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


def test_a_path_is_read_from_the_folder_as_the_user_reached_it(isolated, tmp_path, monkeypatch):
    """The folder a command runs in is the one the shell names, in PWD: where it was reached through a symbolic
    link, a path from it is read under that link, as the pattern of the sync config names its files, where the
    folder the link leads to is one that the pattern does not match. A PWD that names another folder than the one
    the command runs in is not read."""
    real, linked = tmp_path / "real", tmp_path / "linked"
    real.mkdir()
    linked.symlink_to(real, target_is_directory=True)
    file = linked / "12-fix-x.md"
    file.write_text("- state: todo\n- twin: acme/work#12\n\n# Fix x\n")
    gs.kept("notes", gs.files_config(linked))
    key = f"files:{linked}/*.md|"
    syncdb.Db().keep_pair(key, Cached(str(file), f"{REPO}#12", {}, None))
    monkeypatch.chdir(linked)

    monkeypatch.setenv("PWD", str(linked))
    reached = [syncrun.found(given) for given in ("12-fix-x.md", "./12-fix-x.md", str(file))]
    monkeypatch.setenv("PWD", str(tmp_path))
    with pytest.raises(common.Refused, match=re.escape(f"no sync config for files selects the file {real / '12-fix-x.md'}")):
        syncrun.found("12-fix-x.md")

    assert reached == [(key, str(file), f"{REPO}#12")] * 3


def test_a_path_that_no_pattern_selects_under_a_symbolic_link_is_read_under_the_folder_it_leads_to(isolated, tmp_path, monkeypatch):
    """A path from a folder that was reached through a symbolic link names one file under two names of that folder.
    Where no sync config for files selects it under the folder as the shell names it, it is read under the folder
    the link leads to, as a pattern written with that folder names its files, and found gives the path that the
    pattern selects, which is the key of the local issue. A file that no sync config selects under either is refused
    with both paths, and the folder as the shell names it comes first where each names a file of a sync config."""
    real, linked = tmp_path / "real", tmp_path / "linked"
    real.mkdir()
    linked.symlink_to(real, target_is_directory=True)
    file = real / "12-fix-x.md"
    file.write_text("- state: todo\n- twin: acme/work#12\n\n# Fix x\n")
    gs.kept("notes", gs.files_config(real))
    key, under = f"files:{real}/*.md|", f"files:{linked}/*.md|"
    syncdb.Db().keep_pair(key, Cached(str(file), f"{REPO}#12", {}, None))
    monkeypatch.chdir(linked)
    monkeypatch.setenv("PWD", str(linked))

    reached = [syncrun.found(given) for given in ("12-fix-x.md", "./12-fix-x.md", str(file))]
    with pytest.raises(common.Refused, match=re.escape(f"README names no local issue of a sync config: no sync config for files selects the file {linked / 'README'} or {real / 'README'}, and ")):
        syncrun.found("README")
    gs.kept("more", gs.files_config(linked))
    syncdb.Db().keep_pair(under, Cached(str(linked / "12-fix-x.md"), f"{REPO}#13", {}, None))
    first = syncrun.found("12-fix-x.md")

    assert reached == [(key, str(file), f"{REPO}#12")] * 3
    assert first == (under, str(linked / "12-fix-x.md"), f"{REPO}#13")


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
        "a clash": (1, "", f"coduck: the text of {SECOND} and that of {TWINS[SECOND]} clash, so there is no merge to take: take local or github, or mend a copy of {folder_of() / SECOND / 'merged.md'} and give that file\n"),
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


# take and retry while a sync run goes.


def test_take_and_retry_record_while_another_process_holds_the_lock_and_send_no_request(isolated, typed, tmp_path, monkeypatch):
    """take and retry only record: each writes its row of the choices that wait while another process holds the
    lock of a sync run, as from another terminal while a watch goes, and neither sends a request nor starts gh, also
    where one is on the PATH."""
    sync = gs.started(tmp_path)
    db = paired(isolated)
    db.fail(STORE, SECOND, "labels", "GitHub answered 422: Validation Failed", [], ["ui"])
    db.keep_open_items("work", [item("conflict", FIRST, TWINS[FIRST], "title"), item("failure", SECOND, TWINS[SECOND], "labels")])
    for name, value in sync.stand_in.env().items():
        monkeypatch.setenv(name, value)

    with held_elsewhere():
        took = typed("gh", "sync", "take", FIRST, "title", "local")
        again = typed("gh", "sync", "retry", SECOND)

    assert (sf.outcome(took), sf.outcome(again)) == ((0, f"the next sync run writes the local title of {FIRST} to {TWINS[FIRST]}\n", ""), (0, f"the next sync run tries again what failed for {SECOND}: labels\n", ""))
    assert [(one["local"], one["attribute"], one["kind"], one["side"]) for one in db.waiting(STORE)] == [(FIRST, "title", "take", "local"), (SECOND, "labels", "retry", None)]
    assert (sync.github.requests(), sync.stand_in.starts()) == ([], [])


def test_take_and_retry_are_refused_in_words_while_another_process_holds_a_write_of_the_database_open(isolated, typed, monkeypatch):
    """Rule 726: take and retry write the database, each its rows of the choices that wait in one transaction: where
    another writer holds a transaction of it open for longer than the database waits, each is refused with exit 1
    and its reason on standard error, and nothing is recorded; once that transaction ended each records its choice."""
    db = paired(isolated)
    db.fail(STORE, SECOND, "labels", "GitHub answered 422: Validation Failed", [], ["ui"])
    db.keep_open_items("work", [item("conflict", FIRST, TWINS[FIRST], "title"), item("failure", SECOND, TWINS[SECOND], "labels")])
    monkeypatch.setattr(syncdb, "TIMEOUT", 0.2)
    said = "coduck: another process is writing the database of the GitHub sync, as a sync run does, and did not end its write within 0.2 seconds; nothing was written, so run this command again\n"

    with syncdb.Db().transaction() as connection:
        connection.execute("INSERT INTO runs (config, started) VALUES (?, ?)", ("work", common.now()))
        waiting = [typed("gh", "sync", "take", FIRST, "title", "local"), typed("gh", "sync", "retry", SECOND)]
        meanwhile = db.waiting(STORE)
    after = [typed("gh", "sync", "take", FIRST, "title", "local"), typed("gh", "sync", "retry", SECOND)]

    assert [sf.outcome(ran) for ran in waiting] == [(1, "", said), (1, "", said)]
    assert meanwhile == []
    assert [(ran.status, ran.err) for ran in after] == [(0, ""), (0, "")]
    assert [(one["local"], one["attribute"], one["kind"], one["side"]) for one in db.waiting(STORE)] == [(FIRST, "title", "take", "local"), (SECOND, "labels", "retry", None)]


# What a sync run leaves and writes, through the command against the stand-in for GitHub.


@pytest.fixture
def sync(tmp_path: Path) -> gs.Sync:
    return gs.started(tmp_path)


def issue(title: str, state: str = "todo", text: str | None = None, **fields: str | Sequence[str] | None) -> str:
    """The file of an issue of the product of the tests."""
    return sf.issue(title, product=PRODUCT, state=state, text=text, **fields)


def file(title: str, text: str | None = None, state: str = "todo", **fields: str | Sequence[str] | None) -> str:
    """An issue file of a folder of files: its state, then the fields given, its title and its text."""
    return sf.thing([("state", state), *fields.items()], title, text)


def started(sync: gs.Sync, isolated, issues: dict[str, str], more: str = "") -> Path:
    """A state repository with the issues given, the repository of the tests on GitHub, and the smallest sync config
    of the two, with the tables given after it, registered as work; answers the state repository."""
    store = gs.seeded(isolated, issues)
    sync.github.repo(REPO)
    sync.registered("work", gs.coduck_config(more=more))
    return store


def report(sync: gs.Sync, cwd: Path, status: int, name: str = "work") -> dict:
    """One sync run that writes without asking, which must end with the status given; answers its report."""
    ran = sync.run(cwd, "gh", "sync", "run", "-j", "-y", name, timeout=120)
    assert (ran.status, ran.err) == (status, ""), (ran.status, ran.out, ran.err)
    found = json.loads(ran.out)
    assert found["status"] == status
    return found


def edited(store: Path, name: str, text: str) -> None:
    """Changes the file of a local issue as a person does, by a commit on main of the state repository."""
    sf.hand_commit(store, {f"issues/{name}.md": text}, when=None)


def writes(sync: gs.Sync, since: int = 0) -> list[str]:
    """The requests that came to the stand-in after the first `since` and that are no reads, each as what the
    stand-in took it for with the address of its issue."""
    return [f"{one.op} {one.address}" for one in sync.github.requests()[since:] if one.method != "GET" and one.op not in ("statuses", "project", "items", "items-of", "update-times")]


def kinds(items: Sequence[dict]) -> list[tuple]:
    """Open items as their kind, the name of their local issue or of its file, their twin and their sync attribute,
    in the order of the local issues."""
    return sorted((Path(one["local"]).name, one["kind"], one["github"], one["attribute"]) for one in items)


def steps_of(run: int, *words: str, name: str = "work") -> list[tuple]:
    """The entries that a sync run wrote for steps of these words: the step, the local issue by its name or that of
    its file, the sync attribute, and its values before and after."""
    return [(one["step"], Path(one["local"]).name, one["attribute"], one["before"], one["after"]) for one in syncdb.Db().log(name) if one["run"] == run and one["step"] in words]


def status_of(name: str = "work") -> str:
    return (folder_of(name) / "STATUS").read_text()


def test_a_sync_run_leaves_the_six_kinds_of_open_item_and_ends_with_3_until_each_is_settled(sync, isolated, tmp_path):
    """Rules 755 and 756. A folder of issue files, each with its twin, meets all six at once: a title that both
    sides changed, a text that merged by lines with text_merge = "confirm", a write that GitHub refused, a twin that
    was deleted, a paired file whose header broke, and a second file that names the twin of another. The sync run
    and status end with 3 and name each; the folder of open items holds STATUS, exactly, and the four texts of the
    pair whose text waits, in a folder named by the stem of the file and 8 hex digits of the SHA-256 of its path.
    Once each is settled, the next sync run and status end with 0, and the folder holds only what that sync run
    did."""
    folder = tmp_path / "issues"
    folder.mkdir()
    titles = {"1-title": "Fold accents", "2-text": "Sort by date", "3-labels": "Crash on paste", "4-gone": "Dark mode", "5-broken": "Export to PDF", "6-twice": "Search is slow"}
    for stem, title in titles.items():
        (folder / f"{stem}.md").write_text(file(title, WAS if stem == "2-text" else None))
    sync.github.repo(REPO)
    sync.registered("files", gs.files_config(folder, more='[sync]\ntext_merge = "confirm"\n'))
    report(sync, tmp_path, 0, "files")
    twin = {stem: f"{REPO}#{at}" for at, stem in enumerate(titles, start=1)}
    path = {stem: str(folder / f"{stem}.md") for stem in (*titles, "7-twice")}
    sync.github.edit(twin["1-title"], title="Fold accents and case")
    (folder / "1-title.md").write_text(file("Fold all accents", twin=twin["1-title"]))
    sync.github.edit(twin["2-text"], body="One.\n\nTwo.\n\nThree, there.")
    (folder / "2-text.md").write_text(file("Sort by date", "One, here.\n\nTwo.\n\nThree.", twin=twin["2-text"]))
    sync.github.refuse({"op": "add-labels", "address": twin["3-labels"]}, 422, "Validation Failed")
    (folder / "3-labels.md").write_text(file("Crash on paste", labels=["search"], twin=twin["3-labels"]))
    sync.github.delete(twin["4-gone"])
    (folder / "4-gone.md").write_text(file("Dark mode at night", twin=twin["4-gone"]))
    (folder / "5-broken.md").write_text(file("Export to PDF", state="someday", twin=twin["5-broken"]))
    (folder / "7-twice.md").write_text(file("Search is slow, again", twin=twin["6-twice"]))
    six = [
        ("1-title.md", "conflict", twin["1-title"], "title"),
        ("2-text.md", "waits", twin["2-text"], "text"),
        ("3-labels.md", "failure", twin["3-labels"], "labels"),
        ("4-gone.md", "gone", twin["4-gone"], None),
        ("5-broken.md", "not-issue-file", twin["5-broken"], None),
        ("6-twice.md", "named-twice", twin["6-twice"], None),
        ("7-twice.md", "named-twice", twin["6-twice"], None),
    ]

    left = report(sync, tmp_path, 3, "files")
    waiting = sync.run(tmp_path, "gh", "sync", "status", "-j", "files")
    of_text = folder_of("files") / f"2-text-{hashlib.sha256(path['2-text'].encode()).hexdigest()[:8]}"
    held_then = held(folder_of("files"))
    settling = [
        sync.run(folder, "gh", "sync", "take", "1-title.md", "title", "local"),
        sync.run(tmp_path, "gh", "sync", "take", path["2-text"], "text", "merged"),
        sync.run(folder, "gh", "sync", "retry", "3-labels.md"),
    ]
    (folder / "4-gone.md").write_text(file("Dark mode at night"))
    (folder / "5-broken.md").write_text(file("Export to PDF", twin=twin["5-broken"]))
    (folder / "7-twice.md").write_text(file("Search is slow, again"))
    settled = report(sync, tmp_path, 0, "files")
    nothing = sync.run(tmp_path, "gh", "sync", "status", "files")

    assert (kinds(left["open_items"]), left["folder"]) == (six, str(folder_of("files")))
    assert (waiting.status, waiting.err, kinds(json.loads(waiting.out)["open_items"]), json.loads(waiting.out)["folder"]) == (3, "", six, str(folder_of("files")))
    assert held_then == {
        "STATUS": "".join(f"{syncplan.MARKS[kind]} {folder / name} {github} {attribute or '-'}\n" for name, kind, github, attribute in six),
        f"{of_text.name}/local.md": "One, here.\n\nTwo.\n\nThree.\n",
        f"{of_text.name}/github.md": "One.\n\nTwo.\n\nThree, there.\n",
        f"{of_text.name}/base.md": f"{WAS}\n",
        f"{of_text.name}/merged.md": f"{MERGED}\n",
    }
    assert [(one.status, one.err) for one in settling] == [(0, "")] * 3
    assert (settled["open_items"], settled["failures"], sf.outcome(nothing)) == ([], [], (0, f"sync config files: no open items\nfolder: {folder_of('files')}\n", ""))
    new = {stem: f"{REPO}#{at}" for stem, at in (("4-gone", 7), ("7-twice", 8))}
    assert held(folder_of("files")) == {
        "STATUS": f"> {path['1-title']} {twin['1-title']} title\n"
        f"M {path['2-text']} {twin['2-text']} text\n"
        f"> {path['3-labels']} {twin['3-labels']} labels\n"
        f"+ {path['4-gone']} {new['4-gone']} -\n"
        f"> {path['4-gone']} {new['4-gone']} state\n"
        f"+ {path['7-twice']} {new['7-twice']} -\n"
        f"> {path['7-twice']} {new['7-twice']} state\n",
        f"{of_text.name}/local.md": "One, here.\n\nTwo.\n\nThree.\n",
        f"{of_text.name}/github.md": "One.\n\nTwo.\n\nThree, there.\n",
        f"{of_text.name}/base.md": f"{WAS}\n",
        f"{of_text.name}/merged.md": f"{MERGED}\n",
    }
    assert (sync.github.state_of(twin["1-title"])["title"], sync.github.state_of(twin["2-text"])["body"], sync.github.state_of(twin["3-labels"])["labels"]) == ("Fold all accents", MERGED, ["search"])
    assert (folder / "2-text.md").read_text() == file("Sort by date", MERGED, twin=twin["2-text"])
    assert ((folder / "4-gone.md").read_text(), (folder / "7-twice.md").read_text()) == (file("Dark mode at night", twin=new["4-gone"]), file("Search is slow, again", twin=new["7-twice"]))
    assert beside(folder_of("files")) == ["files"]


# Rule 759: the next sync run writes the side taken.


def test_the_next_sync_run_writes_the_side_taken_to_both_sides_and_the_open_item_is_gone(sync, isolated, tmp_path):
    """A conflict of a title settled with local and one settled with github, a merged text that waits settled with
    merged, and a text whose two sides clash settled with a file: the next sync run writes each choice to the side
    or sides that hold another value, names each choice in the sync log as the step take, and leaves no open item
    and no choice. The sync run after it writes nothing.

    Rule 756: the sync run that leaves them writes the four texts of both pairs whose text is open, the merge of
    the two that clash with git's markers, in the file that the refusal of that merge names. After the choices are
    written the folder marks the merge by lines M and keeps its four texts as they were; the text of a file of the
    user's own is no merge by lines, and shows as its two writes, with no texts."""
    names = ("1-fold-accents", "2-sort-by-date", "3-crash-on-paste", "4-dark-mode")
    store = started(sync, isolated, {names[0]: issue("Fold accents"), names[1]: issue("Sort by date"), names[2]: issue("Crash on paste", text=WAS), names[3]: issue("Dark mode", text="One.\n\nTwo.")}, '[sync]\ntext_merge = "confirm"\n')
    report(sync, tmp_path, 0)
    twins = [f"{REPO}#{at}" for at in range(1, 5)]
    sync.github.edit(twins[0], title="Fold accents and case")
    edited(store, names[0], issue("Fold all accents", twin=twins[0]))
    sync.github.edit(twins[1], title="Sort by date, newest first")
    edited(store, names[1], issue("Sort by the date", twin=twins[1]))
    sync.github.edit(twins[2], body="One.\n\nTwo.\n\nThree, there.")
    edited(store, names[2], issue("Crash on paste", text="One, here.\n\nTwo.\n\nThree.", twin=twins[2]))
    sync.github.edit(twins[3], body="One, there.\n\nTwo.")
    edited(store, names[3], issue("Dark mode", text="One, here.\n\nTwo.", twin=twins[3]))
    made = tmp_path / "made.md"
    made.write_text("\nOne, as we agreed.\n\nTwo.\n\n")

    left = report(sync, tmp_path, 3)
    left_then = held(folder_of())
    before = len(sync.github.requests())
    clash = sync.run(tmp_path, "gh", "sync", "take", "4", "text", "merged")
    taking = [
        sync.run(tmp_path, "gh", "sync", "take", "1", "title", "local"),
        sync.run(tmp_path, "gh", "sync", "take", "2", "title", "github"),
        sync.run(tmp_path, "gh", "sync", "take", "3", "text", "merged"),
        sync.run(tmp_path, "gh", "sync", "take", "4", "text", "made.md"),
    ]
    recorded = [(one["local"], one["attribute"], one["side"]) for one in syncdb.Db().waiting(STORE)]
    asked = len(sync.github.requests())
    made.unlink()
    written = report(sync, tmp_path, 0)
    written_then = held(folder_of())
    settled = len(sync.github.requests())
    again = report(sync, tmp_path, 0)

    waited = four(names[2], "One, here.\n\nTwo.\n\nThree.", "One.\n\nTwo.\n\nThree, there.", WAS, MERGED)
    assert kinds(left["open_items"]) == [(names[0], "conflict", twins[0], "title"), (names[1], "conflict", twins[1], "title"), (names[2], "waits", twins[2], "text"), (names[3], "conflict", twins[3], "text")]
    assert left_then == {
        "STATUS": f"C {names[0]} {twins[0]} title\nC {names[1]} {twins[1]} title\nW {names[2]} {twins[2]} text\nC {names[3]} {twins[3]} text\n",
        **waited,
        **four(names[3], "One, here.\n\nTwo.", "One, there.\n\nTwo.", "One.\n\nTwo.", CLASH),
    }
    assert sf.outcome(clash) == (1, "", f"coduck: the text of {names[3]} and that of {twins[3]} clash, so there is no merge to take: take local or github, or mend a copy of {folder_of() / names[3] / 'merged.md'} and give that file\n")
    assert written_then == {
        "STATUS": f"> {names[0]} {twins[0]} title\n< {names[1]} {twins[1]} title\nM {names[2]} {twins[2]} text\n> {names[3]} {twins[3]} text\n< {names[3]} {twins[3]} text\n",
        **waited,
    }
    assert ([one.status for one in taking], asked) == ([0] * 4, before)
    assert recorded == [(names[0], "title", "local"), (names[1], "title", "github"), (names[2], "text", "merged"), (names[3], "text", "file")]
    assert [sync.github.state_of(twin)["title"] for twin in twins[:2]] == ["Fold all accents", "Sort by date, newest first"]
    assert [sync.github.state_of(twin)["body"] for twin in twins[2:]] == [MERGED, "One, as we agreed.\n\nTwo."]
    assert [sf.file_at(store, f"issues/{name}.md") for name in names] == [
        issue("Fold all accents", twin=twins[0]),
        issue("Sort by date, newest first", twin=twins[1]),
        issue("Crash on paste", text=MERGED, twin=twins[2]),
        issue("Dark mode", text="One, as we agreed.\n\nTwo.", twin=twins[3]),
    ]
    assert [(one["local"], one["attribute"]) for one in written["pushed"]] == [(names[0], "title"), (names[2], "text"), (names[3], "text")]
    assert [(one["local"], one["attribute"]) for one in written["pulled"]] == [(names[1], "title"), (names[2], "text"), (names[3], "text")]
    assert steps_of(written["run"], "take") == [("take", name, attribute, None, {"side": side}) for name, attribute, side in recorded]
    assert (written["open_items"], syncdb.Db().waiting(STORE), syncdb.Db().open_items("work")) == ([], [], [])
    assert (again["pushed"], again["pulled"], writes(sync, settled), [one["step"] for one in syncdb.Db().log("work") if one["run"] == again["run"]]) == ([], [], [], [])


def test_a_choice_whose_open_item_went_away_is_dropped_and_named_in_the_sync_log(sync, isolated, tmp_path):
    """A choice is read only where the merge would leave its open item. Where the two sides came to hold the same
    before the next sync run, that sync run writes nothing for it, drops the choice, and names it in the sync log as
    the step take, with the side as the value before and none after."""
    store = started(sync, isolated, {FIRST: issue("Fold accents")})
    report(sync, tmp_path, 0)
    twin = f"{REPO}#1"
    sync.github.edit(twin, title="Fold accents and case")
    edited(store, FIRST, issue("Fold all accents", twin=twin))
    report(sync, tmp_path, 3)
    taken = sync.run(tmp_path, "gh", "sync", "take", FIRST, "title", "github")
    sync.github.edit(twin, title="Fold all accents")
    before = len(sync.github.requests())

    found = report(sync, tmp_path, 0)

    assert (taken.status, found["open_items"], found["pushed"], found["pulled"], writes(sync, before)) == (0, [], [], [], [])
    assert steps_of(found["run"], "take") == [("take", FIRST, "title", {"side": "github"}, None)]
    assert (syncdb.Db().waiting(STORE), sf.file_at(store, f"issues/{FIRST}.md"), sync.github.state_of(twin)["title"]) == ([], issue("Fold all accents", twin=twin), "Fold all accents")


def test_a_choice_whose_pair_left_the_sync_sets_is_dropped_and_settles_no_later_conflict(sync, isolated, tmp_path):
    """A choice waits only while there is something for it to settle. Where its pair leaves every sync set before
    the next sync run, its open item is gone with that: the sync run drops the choice and names it in the sync log.
    When the pair comes back with another conflict of the same sync attribute, which the user never saw, nothing is
    written for it, and it waits as a conflict."""
    store = started(sync, isolated, {FIRST: issue("Fold accents", labels=["shared"])}, '[sync.filters]\nlabels = { all = ["shared"] }\n')
    report(sync, tmp_path, 0)
    twin = f"{REPO}#1"
    sync.github.edit(twin, title="Fold accents and case")
    edited(store, FIRST, issue("Fold all accents", labels=["shared"], twin=twin))
    report(sync, tmp_path, 3)
    taken = sync.run(tmp_path, "gh", "sync", "take", FIRST, "title", "github")
    sync.github.edit(twin, labels=[])
    edited(store, FIRST, issue("Fold all accents", twin=twin))

    out = report(sync, tmp_path, 0)
    waiting = syncdb.Db().waiting(STORE)
    sync.github.edit(twin, labels=["shared"], title="Fold every accent")
    edited(store, FIRST, issue("Fold all accents", labels=["shared"], twin=twin))
    back = report(sync, tmp_path, 3)

    assert (taken.status, out["left"], out["open_items"], out["pulled"], waiting) == (0, [{"local": FIRST, "github": twin}], [], [], [])
    assert steps_of(out["run"], "take") == [("take", FIRST, "title", {"side": "github"}, None)]
    assert (kinds(back["open_items"]), back["pushed"], back["pulled"]) == ([(FIRST, "conflict", twin, "title")], [], [])
    assert (sf.file_at(store, f"issues/{FIRST}.md"), sync.github.state_of(twin)["title"]) == (issue("Fold all accents", labels=["shared"], twin=twin), "Fold every accent")


def test_a_choice_stays_through_the_sync_run_of_another_sync_config_of_its_store(sync, isolated, tmp_path):
    """The choices of a local issue store wait for every sync config of it. A sync run of another sync config, which
    does not sync the sync attribute of the open item, leaves the choice, since the sync config whose sync run left
    the open item still has it; the next sync run of that one writes the choice."""
    store = started(sync, isolated, {FIRST: issue("Fold accents")})
    sync.registered("labels", gs.coduck_config(more='[sync]\nfields = ["labels"]\n'))
    report(sync, tmp_path, 0)
    twin = f"{REPO}#1"
    sync.github.edit(twin, title="Fold accents and case")
    edited(store, FIRST, issue("Fold all accents", twin=twin))
    report(sync, tmp_path, 3)
    taken = sync.run(tmp_path, "gh", "sync", "take", FIRST, "title", "local")

    other = report(sync, tmp_path, 0, "labels")
    waiting = [(one["local"], one["attribute"], one["side"]) for one in syncdb.Db().waiting(STORE)]
    written = report(sync, tmp_path, 0)

    assert (taken.status, other["open_items"], steps_of(other["run"], "take", name="labels"), waiting) == (0, [], [], [(FIRST, "title", "local")])
    assert ([(one["local"], one["attribute"]) for one in written["pushed"]], sync.github.state_of(twin)["title"], syncdb.Db().waiting(STORE)) == ([(FIRST, "title")], "Fold all accents", [])


def test_a_choice_whose_write_got_no_answer_waits_for_the_next_sync_run(sync, isolated, tmp_path):
    """A write that got no answer has not failed, and the choice it carried is not over: its step stays open, no
    open item is left for it, and the choice still waits, since the plan held a write of its sync attribute that is
    not done. The next sync run writes it."""
    store = started(sync, isolated, {FIRST: issue("Fold accents")})
    report(sync, tmp_path, 0)
    twin = f"{REPO}#1"
    sync.github.edit(twin, title="Fold accents and case")
    edited(store, FIRST, issue("Fold all accents", twin=twin))
    report(sync, tmp_path, 3)
    taken = sync.run(tmp_path, "gh", "sync", "take", FIRST, "title", "local")
    sync.github.refuse({"op": "update", "address": twin}, 500, "Server Error", times=3)

    cut = report(sync, tmp_path, 3)
    waiting = [(one["local"], one["attribute"], one["side"]) for one in syncdb.Db().waiting(STORE)]
    written = report(sync, tmp_path, 0)

    assert (taken.status, cut["open_items"], [(one["step"], one["attribute"]) for one in cut["failures"]], steps_of(cut["run"], "take"), waiting) == (0, [], [("write-github", "title")], [], [(FIRST, "title", "local")])
    assert (steps_of(written["run"], "take"), sync.github.state_of(twin)["title"], syncdb.Db().waiting(STORE)) == ([("take", FIRST, "title", None, {"side": "local"})], "Fold all accents", [])


# Rule 760: the next sync run tries again.


def test_retry_makes_the_next_sync_run_try_again_a_failure_that_stays(sync, isolated, tmp_path):
    """A write that GitHub refused is a failure that stays: the next sync run does not send it again while neither
    side changed. After retry, the next sync run sends it again, names the retry in the sync log, and where the
    write goes through nothing is left."""
    store = started(sync, isolated, {FIRST: issue("Fold accents")})
    report(sync, tmp_path, 0)
    twin = f"{REPO}#1"
    edited(store, FIRST, issue("Fold accents", labels=["search"], twin=twin))
    sync.github.refuse("add-labels", 422, "Validation Failed")

    failed = report(sync, tmp_path, 3)
    before = len(sync.github.requests())
    stays = report(sync, tmp_path, 3)
    unsent = writes(sync, before)
    asked = sync.run(tmp_path, "gh", "sync", "retry", "1")
    waits = sync.run(tmp_path, "gh", "sync", "status", "work")
    tried = report(sync, tmp_path, 0)

    assert [kinds(one["open_items"]) for one in (failed, stays)] == [[(FIRST, "failure", twin, "labels")]] * 2
    assert (unsent, sf.outcome(asked), waits.status) == ([], (0, f"the next sync run tries again what failed for {FIRST}: labels\n", ""), 3)
    assert (tried["open_items"], tried["failures"], sync.github.state_of(twin)["labels"], writes(sync, before)) == ([], [], ["search"], [f"add-labels {twin}"])
    assert steps_of(tried["run"], "retry", "write-github") == [("retry", FIRST, "labels", None, None), ("write-github", FIRST, "labels", [], ["search"]), ("write-github", FIRST, "labels", [], ["search"])]
    assert (syncdb.Db().waiting(STORE), syncdb.Db().failures(STORE), status_of()) == ([], [], f"> {FIRST} {twin} labels\n")


def test_a_retry_leaves_the_choice_of_take_for_the_same_sync_attribute(sync, isolated, tmp_path):
    """A choice whose write GitHub refused stays, with the failure. retry of that sync attribute takes the failure
    out and leaves the choice: the next sync run sends the write of the choice again, also after a second refusal
    and a second retry, and the choice is over once GitHub takes it. The conflict that the user settled does not
    come back."""
    store = started(sync, isolated, {FIRST: issue("Fold accents")})
    report(sync, tmp_path, 0)
    twin = f"{REPO}#1"
    sync.github.edit(twin, title="Fold accents and case")
    edited(store, FIRST, issue("Fold all accents", twin=twin))
    report(sync, tmp_path, 3)
    taken = sync.run(tmp_path, "gh", "sync", "take", FIRST, "title", "local")

    def waiting() -> list[tuple]:
        return [(one["attribute"], one["kind"], one["side"]) for one in syncdb.Db().waiting(STORE)]

    sync.github.refuse({"op": "update", "address": twin}, 422, "Validation Failed")
    refused = report(sync, tmp_path, 3)
    after_refusal = waiting()
    first = sync.run(tmp_path, "gh", "sync", "retry", FIRST, "title")
    sync.github.refuse({"op": "update", "address": twin}, 422, "Validation Failed")
    again = report(sync, tmp_path, 3)
    after_retry = waiting()
    second = sync.run(tmp_path, "gh", "sync", "retry", FIRST, "title")
    written = report(sync, tmp_path, 0)

    assert [one.status for one in (taken, first, second)] == [0, 0, 0]
    assert [kinds(one["open_items"]) for one in (refused, again)] == [[(FIRST, "failure", twin, "title")]] * 2
    assert (after_refusal, after_retry) == ([("title", "take", "local")], [("title", "take", "local")])
    assert steps_of(again["run"], "retry", "take") == [("retry", FIRST, "title", None, None)]
    assert steps_of(written["run"], "retry", "take") == [("retry", FIRST, "title", None, None), ("take", FIRST, "title", None, {"side": "local"})]
    assert (written["open_items"], written["failures"], waiting()) == ([], [], [])
    assert (sync.github.state_of(twin)["title"], sf.file_at(store, f"issues/{FIRST}.md")) == ("Fold all accents", issue("Fold all accents", twin=twin))


# Rule 761: a text that merged by lines waits, or is written and marked.


@pytest.mark.parametrize("text_merge", ["confirm", "auto"])
def test_a_text_that_merged_by_lines_waits_with_confirm_and_is_written_and_marked_with_auto(sync, isolated, tmp_path, text_merge):
    """The same pair, whose text both sides changed in lines apart. With text_merge = "confirm" the merge waits:
    nothing is written, STATUS marks the text W, status -j names it as waits, and the sync run ends with 3. With
    "auto" the merge is written to both sides, STATUS marks the text M, the two writes are in pushed and pulled of
    the report, and no open item is left. Either way the folder of open items holds the four texts of the pair as
    they were before the sync run."""
    store = started(sync, isolated, {FIRST: issue("Fold accents", text=WAS)}, f'[sync]\ntext_merge = "{text_merge}"\n')
    report(sync, tmp_path, 0)
    twin = f"{REPO}#1"
    sync.github.edit(twin, body="One.\n\nTwo.\n\nThree, there.")
    changed = issue("Fold accents", text="One, here.\n\nTwo.\n\nThree.", twin=twin)
    edited(store, FIRST, changed)
    before = len(sync.github.requests())
    waits = text_merge == "confirm"

    found = report(sync, tmp_path, 3 if waits else 0)
    status = sync.run(tmp_path, "gh", "sync", "status", "-j", "work")

    both = [{"local": FIRST, "github": twin, "attribute": "text", "to": {"lines": 5, "digest": hashlib.sha256(MERGED.encode()).hexdigest()}}]
    assert kinds(found["open_items"]) == kinds(json.loads(status.out)["open_items"]) == ([(FIRST, "waits", twin, "text")] if waits else [])
    assert status.status == (3 if waits else 0)
    assert [[{key: one[key] for key in ("local", "github", "attribute", "to")} for one in found[side]] for side in ("pushed", "pulled")] == ([[], []] if waits else [both, both])
    assert (writes(sync, before), sync.github.state_of(twin)["body"], sf.file_at(store, f"issues/{FIRST}.md")) == (
        ([], "One.\n\nTwo.\n\nThree, there.", changed) if waits else ([f"update {twin}"], MERGED, issue("Fold accents", text=MERGED, twin=twin))
    )
    assert held(folder_of()) == {
        "STATUS": f"{'W' if waits else 'M'} {FIRST} {twin} text\n",
        f"{FIRST}/local.md": "One, here.\n\nTwo.\n\nThree.\n",
        f"{FIRST}/github.md": "One.\n\nTwo.\n\nThree, there.\n",
        f"{FIRST}/base.md": f"{WAS}\n",
        f"{FIRST}/merged.md": f"{MERGED}\n",
    }


def test_a_merge_by_lines_that_one_side_holds_already_is_written_to_the_other_and_marked(sync, isolated, tmp_path):
    """Both sides changed the text, and the merge by lines of the two is the text that GitHub holds already. With
    text_merge = "auto" it is written locally alone: the write is in pulled of the report alone, STATUS marks the
    text M and holds no line of that write, and the folder of open items holds the four texts of the pair as they
    were before the sync run."""
    store = started(sync, isolated, {FIRST: issue("Fold accents", text=WAS)})
    report(sync, tmp_path, 0)
    twin = f"{REPO}#1"
    here, there = "One, both.\n\nTwo.\n\nThree.", "One, both.\n\nTwo.\n\nThree, there."
    sync.github.edit(twin, body=there)
    edited(store, FIRST, issue("Fold accents", text=here, twin=twin))
    before = len(sync.github.requests())

    found = report(sync, tmp_path, 0)

    assert (found["pushed"], [(one["local"], one["attribute"]) for one in found["pulled"]], found["open_items"]) == ([], [(FIRST, "text")], [])
    assert (writes(sync, before), sync.github.state_of(twin)["body"], sf.file_at(store, f"issues/{FIRST}.md")) == ([], there, issue("Fold accents", text=there, twin=twin))
    assert held(folder_of()) == {"STATUS": f"M {FIRST} {twin} text\n", **four(FIRST, here, there, WAS, there)}


def test_the_report_of_a_sync_run_names_the_folder_of_open_items_whether_an_open_item_is_left_or_not(sync, isolated, tmp_path):
    """Rule 756: run prints the path of the folder of open items after every sync run that wrote it, in a line of
    its own, as status does: also where no open item is left, as after a text that merged by lines with
    text_merge = "auto", whose mark M and whose four texts only the folder holds. The open items stand under their
    count."""
    store = started(sync, isolated, {FIRST: issue("Fold accents", text=WAS)})
    report(sync, tmp_path, 0)
    twin = f"{REPO}#1"
    sync.github.edit(twin, body="One.\n\nTwo.\n\nThree, there.")
    edited(store, FIRST, issue("Fold accents", text="One, here.\n\nTwo.\n\nThree.", twin=twin))

    merged = sync.run(tmp_path, "gh", "sync", "run", "-y", "work", timeout=120)
    marked = status_of()
    sync.github.edit(twin, title="Fold accents and case")
    edited(store, FIRST, issue("Fold all accents", text=MERGED, twin=twin))
    conflict = sync.run(tmp_path, "gh", "sync", "run", "-y", "work", timeout=120)

    assert sf.outcome(merged) == (
        0,
        f"sync run 2 of work\n  pushed             {FIRST}  {twin}  text: 5 lines to 5 lines\n  pulled             {FIRST}  {twin}  text: 5 lines to 5 lines\nfolder: {folder_of()}\nNothing is left.\n",
        "",
    )
    assert marked == f"M {FIRST} {twin} text\n"
    assert sf.outcome(conflict) == (
        3,
        f"sync run 3 of work\n  conflict           {FIRST}  {twin}  title\n1 open item:\n  C {FIRST} {twin} title\nfolder: {folder_of()}\nSomething is left: this sync run ends with 3.\n",
        "",
    )


def test_status_holds_a_write_that_an_earlier_sync_run_began_and_this_one_found_made(sync, isolated, tmp_path):
    """Rule 756: STATUS is made from the entries of the sync log that the sync run wrote, and the entry that ends a
    step holds the sync run that wrote it. A sync run that is killed once GitHub took its write of a title leaves
    the folder of open items as it was; the next one finds the write made, and its STATUS holds it, as its report
    does, though it sent no request that writes."""
    store = started(sync, isolated, {FIRST: issue("Fold accents")})
    report(sync, tmp_path, 0)
    twin = f"{REPO}#1"
    edited(store, FIRST, issue("Fold all accents", twin=twin))
    sync.github.cut("update", "after")

    killed = sync.run(tmp_path, "gh", "sync", "run", "-y", "work", timeout=120)
    left = status_of()
    before = len(sync.github.requests())
    found = report(sync, tmp_path, 0)

    assert (killed.status, left) == (-9, f"+ {FIRST} {twin} -\n> {FIRST} {twin} state\n")
    assert ([(one["local"], one["attribute"], one["to"]) for one in found["pushed"]], writes(sync, before)) == ([(FIRST, "title", "Fold all accents")], [])
    assert status_of() == f"> {FIRST} {twin} title\n"


# Rule 762: a file that is no issue file.


def test_a_file_that_is_no_issue_file_is_named_in_the_plan_and_the_report_and_changes_no_exit_status(sync, isolated, tmp_path):
    """A README under the pattern is no issue file and has no twin: plan -j and run -j name it under
    not_issue_files, with what is wrong with it, the sync run ends with 0 where nothing else is open, it is no open
    item, and STATUS has no line for it."""
    folder = tmp_path / "issues"
    folder.mkdir()
    (folder / "1-fold.md").write_text(file("Fold accents"))
    (folder / "README.md").write_text("# The issues of this folder\n")
    sync.github.repo(REPO)
    sync.registered("files", gs.files_config(folder))
    named = [{"path": str(folder / "README.md"), "problem": "line 1: an issue file opens with a header: its fields between two lines of three hyphens", "github": None}]

    first = report(sync, tmp_path, 0, "files")
    plan = sync.run(tmp_path, "gh", "sync", "plan", "-j", "files", timeout=120)
    second = report(sync, tmp_path, 0, "files")
    status = sync.run(tmp_path, "gh", "sync", "status", "files")

    assert (plan.status, json.loads(plan.out)["not_issue_files"]) == (0, named)
    assert [(one["not_issue_files"], one["open_items"], one["status"]) for one in (first, second)] == [(named, [], 0)] * 2
    assert (status.status, status_of("files"), (folder / "README.md").read_text()) == (0, "", "# The issues of this folder\n")
