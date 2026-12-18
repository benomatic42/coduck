"""Rules 705 to 712: the two local issue stores of the GitHub sync. The store of CoDuck gives every issue of the
current state repository with its sync attributes, its twin, its product, the boards that name it and when its file
was last changed by a commit; it writes through the makers of issues.py alone, as gh-sync on the agent's side, each
change over the value it read, so that a value changed meanwhile is skipped and a text changed meanwhile is merged
by lines; and it makes a new issue as issue new does, with its twin in the same commit. The store of files gives the
files of a pattern, read with the one reader of headers; a file that is no issue file is reported with what is
wrong and keeps a twin that can be read; a write changes one field or the title or the text and keeps every other
byte, and is skipped where the file changed since it was read; a new file is made only at a free path. Both give a
text in one form: everything below the title, without the blank lines at its two ends, its line ends made equal."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path

import pytest

import entryfixtures as ef
import gitfixtures as g
import logfixtures as lf
import statefixtures as sf
import storedfixtures as st
from coduck import common, issues, state, syncconfig, syncstores, syncvalues, tasks
from coduck import git as coduck_git
from coduck.syncconfig import ATTRIBUTES, Config, Filter, Row
from coduck.syncplan import Local
from conftest import VERSION
from statecases import F

MAIN = sf.MAIN
KNOWN = frozenset(syncvalues.STATES)
BLANK = Config(
    data={},
    root="product",
    store="files",
    product=None,
    project=None,
    create_product=None,
    glob=None,
    create_path=None,
    archive=None,
    repo="acme/work",
    github_project=None,
    create_repo="acme/work",
    username=None,
    poll_interval=300,
    fields=frozenset(ATTRIBUTES[:6]),
    rows={},
    both=Filter(),
    local=Filter(),
    github=Filter(),
    since=None,
    text_merge="auto",
)
LABELS = ("mine", "base", "theirs")
BASE = "One.\nTwo.\nThree.\n"


def values_of(local: Local) -> Mapping[str, object]:
    assert local.values is not None, f"{local.key} is no issue: {local.problem}"
    return local.values


# ==== a merge of texts that are in no repository


def test_texts_in_no_repository_merge_by_lines():
    """Two texts that changed other lines of the base merge with no conflict."""
    merged = coduck_git.merge_texts(BASE, "One, mine.\nTwo.\nThree.\n", "One.\nTwo.\nThree, theirs.\n", LABELS)

    assert merged == ("One, mine.\nTwo.\nThree, theirs.\n", 0)


def test_texts_that_changed_the_same_lines_come_back_with_markers_and_their_count():
    """Each run of lines that both changed stands between git's markers, labelled as asked, and is counted."""
    between = "".join(f"Line {n}.\n" for n in range(2, 9))
    ours = f"First, mine.\n{between}Last, mine.\n"
    theirs = f"First, theirs.\n{between}Last, theirs.\n"

    merged = coduck_git.merge_texts(f"First.\n{between}Last.\n", ours, theirs, LABELS)

    assert merged == (f"<<<<<<< mine\nFirst, mine.\n=======\nFirst, theirs.\n>>>>>>> theirs\n{between}<<<<<<< mine\nLast, mine.\n=======\nLast, theirs.\n>>>>>>> theirs\n", 2)


def test_a_merge_of_texts_reads_no_repository_and_leaves_no_folder_behind(tmp_path, monkeypatch):
    """The three texts stand in a folder of the system's temporary folder for the merge alone, and where that folder
    lies inside a repository, the settings of that repository change nothing."""
    around = tmp_path / "around"
    around.mkdir()
    g.git(around, "init", "-q", ".")
    g.git(around, "config", "merge.conflictStyle", "diff3")
    temporary = around / "tmp"
    temporary.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temporary))

    merged = coduck_git.merge_texts(BASE, "One.\nTwo, mine.\nThree.\n", "One.\nTwo, theirs.\nThree.\n", LABELS)

    assert merged == ("One.\n<<<<<<< mine\nTwo, mine.\n=======\nTwo, theirs.\n>>>>>>> theirs\nThree.\n", 1)
    assert list(temporary.iterdir()) == []


def test_the_merger_of_the_stores_merges_texts_in_their_one_form():
    """What a sync run merges a text with takes and gives texts in their one form, which ends in no line end, and
    labels the local side and that of GitHub."""
    base = "One.\nTwo.\nThree."

    clean = syncstores.merge_texts(base, "One, here.\nTwo.\nThree.", "One.\nTwo.\nThree, there.")
    clash = syncstores.merge_texts(base, "One.\nTwo, here.\nThree.", "One.\nTwo, there.\nThree.")
    gone = syncstores.merge_texts(base, "", "One.\nTwo.\nThree.")
    grown = syncstores.merge_texts("", "", "A new text.")

    assert clean == ("One, here.\nTwo.\nThree, there.", 0)
    assert clash == ("One.\n<<<<<<< local\nTwo, here.\n=======\nTwo, there.\n>>>>>>> GitHub\nThree.", 1)
    assert (gone, grown) == (("", 0), ("A new text.", 0))


# ==== the store of files


def issue_file(*fields: str, body: str = "# A title\n\nThe text.\n") -> str:
    """A file with a header of the lines given, and its body."""
    return "".join(f"{line}\n" for line in (F, *fields, F)) + body


def files_store(folder: Path, known: frozenset[str] = KNOWN, **named) -> syncstores.FilesStore:
    return syncstores.FilesStore(replace(BLANK, glob=str(folder / "*.md"), **named), known)


def folder_of(tmp_path: Path, files: Mapping[str, str | bytes]) -> Path:
    folder = tmp_path / "work" / "issues"
    folder.mkdir(parents=True)
    for name, data in files.items():
        (folder / name).write_bytes(data if isinstance(data, bytes) else data.encode())
    return folder


def names_in(folder: Path) -> list[str]:
    return sorted(path.name for path in folder.iterdir())


WHEN = 1_780_000_000
FIRST = issue_file(
    "state: todo",
    "labels:",
    "  - bug",
    "  - ui",
    "assignees: [eva, adam]",
    "milestone: 1.8.0",
    "twin: acme/work#3",
    "estimate: 3",
    body="# The \t first \n\n\nIts text.  \nSecond line.\n\n",
)
FIRST_VALUES = {"title": "The first", "text": "Its text.  \nSecond line.", "state": "todo", "labels": frozenset({"bug", "ui"}), "assignees": frozenset({"eva", "adam"}), "milestone": "1.8.0"}


def test_the_store_of_files_gives_each_file_of_the_pattern_with_its_sync_attributes_its_twin_and_when_it_was_modified(tmp_path):
    """Rules 707 and 712: a file under the pattern is a local issue named by its path, with its title, its text, its
    state, its labels, its assignees and its milestone, the twin its header names, and the time the file was last
    modified. A file has no product and stands on no board. A file outside the pattern and a folder that the pattern
    matches are not read."""
    folder = folder_of(tmp_path, {"1-first.md": FIRST, "2-second.md": issue_file("state: inbox", body="No heading here.\n"), "notes.txt": "Not under the pattern.\n"})
    (folder / "folder.md").mkdir()
    for name in ("1-first.md", "2-second.md"):
        os.utime(folder / name, (WHEN, WHEN))
    store = files_store(folder)

    read = store.read()

    assert store.key == f"files:{folder}/*.md|"
    assert read == [
        Local(str(folder / "1-first.md"), "acme/work#3", FIRST_VALUES, None, float(WHEN), None, frozenset(), False),
        Local(str(folder / "2-second.md"), None, {"title": "2-second", "text": "No heading here.", "state": "inbox", "labels": frozenset(), "assignees": frozenset(), "milestone": None}, None, float(WHEN), None, frozenset(), False),
    ]
    assert store.text(str(folder / "1-first.md")) == "Its text.  \nSecond line."


NO_HEADER = "line 1: an issue file opens with a header: its fields between two lines of three hyphens"
NO_NUMBER = "is no twin in the form owner/repo#N, with N of 1 or more"
STATES_KNOWN = "its states are cancelled, complete, in progress, inbox, paused, proposed, todo"
# name, the file, why it is no issue file, and the twin that can still be read.
NOT_ISSUE_FILES: list[tuple[str, str | bytes, str, str | None]] = [
    ("no header", "# About these issues\n\nOne file per issue.\n", NO_HEADER, None),
    ("a field twice, and a twin", issue_file("state: todo", "state: paused", "twin: acme/work#4"), "line 3: the field state appears twice", None),
    ("a comment in the header", issue_file("# the state", "state: todo", "twin: acme/work#4"), "line 2: a comment, which the header does not take", None),
    ("a header never closed", f"{F}\nstate: todo\n\n# A title\n", "line 1: the header that opens here is never closed by a second line of three hyphens", None),
    ("Windows line endings", issue_file("state: todo").replace("\n", "\r\n"), "line 1: the file has Windows line endings, and a header needs lines that end in a line feed alone", None),
    ("bytes that are no UTF-8", b"\xff\xfe is no UTF-8\n", "the file is no text: it is not UTF-8", None),
    ("a NUL byte", issue_file("state: todo").encode() + b"\0", "the file is no text: it holds a NUL byte", None),
    ("a state word the sync does not know, and a twin", issue_file("state: doing", "twin: acme/work#5"), f'line 2: "doing" is no state the sync config knows; {STATES_KNOWN}', "acme/work#5"),
    ("no state, and a twin", issue_file("labels: []", "twin: acme/work#6"), "the header has no state", "acme/work#6"),
    ("a state with nothing", issue_file("state:"), "the header has no state", None),
    ("an empty state in quotes, which is no state", issue_file('state: ""'), "the header has no state", None),
    ("a state that is a list in brackets", issue_file("state: [todo]"), "line 2: state takes one value", None),
    ("a state on two item lines", issue_file("state:", "  - todo", "  - paused", "twin: acme/work#8"), "line 2: state takes one value", "acme/work#8"),
    ("labels as one text", issue_file("state: todo", "labels: bug", "twin: acme/work#7"), "line 3: labels takes a list", "acme/work#7"),
    ("a label twice", issue_file("state: todo", "labels:", "  - bug", "  - ui", "  - bug"), "line 6: labels names bug twice", None),
    ("an empty label", issue_file("state: todo", "labels: [bug, , ui]"), "line 3: labels holds an empty item", None),
    ("assignees as one text", issue_file("state: todo", "assignees: eva"), "line 3: assignees takes a list", None),
    ("an assignee twice", issue_file("state: todo", "assignees: [eva, eva]"), "line 3: assignees names eva twice", None),
    ("a milestone that is a list", issue_file("state: todo", "milestone: [1.8.0, 1.9.0]"), "line 3: milestone takes one value", None),
    ("a milestone on two item lines", issue_file("state: todo", "milestone:", "  - 1.8.0", "  - 1.9.0"), "line 3: milestone takes one value", None),
    ("a twin without a number", issue_file("state: todo", "twin: acme/work"), f'line 3: "acme/work" {NO_NUMBER}', None),
    ("a twin of the number 0", issue_file("state: todo", "twin: acme/work#0"), f'line 3: "acme/work#0" {NO_NUMBER}', None),
    ("a twin as an address", issue_file("state: todo", "twin: https://github.com/acme/work/issues/3"), f'line 3: "https://github.com/acme/work/issues/3" {NO_NUMBER}', None),
    ("a twin that is a list", issue_file("state: todo", "twin: [acme/work#3, acme/work#4]"), "line 3: twin takes one value", None),
    ("a twin of one item in brackets", issue_file("state: todo", "twin: [acme/work#3]"), "line 3: twin takes one value", None),
    ("two things wrong, the first of which is said", issue_file("state: doing", "labels: bug"), f'line 2: "doing" is no state the sync config knows; {STATES_KNOWN}', None),
]


@pytest.mark.parametrize(("file", "problem", "twin"), [case[1:] for case in NOT_ISSUE_FILES], ids=[case[0] for case in NOT_ISSUE_FILES])
def test_a_file_that_is_no_issue_file_is_reported_with_what_is_wrong_and_keeps_a_twin_that_can_be_read(tmp_path, file, problem, twin):
    """Rule 708: a file under the pattern that is no text, whose header has an error or does not hold what the
    header of an issue file holds, or whose state is a word the sync does not know, is given with no sync attributes
    and with what is wrong with it, and the other files are read as ever. Its twin is given where its header can be
    read and names one, and never from a header with an error."""
    folder = folder_of(tmp_path, {"1-first.md": FIRST, "2-other.md": file})
    store = files_store(folder)

    first, other = store.read()

    assert (first.values, first.problem) == (FIRST_VALUES, None)
    assert other == Local(str(folder / "2-other.md"), twin, None, problem, (folder / "2-other.md").stat().st_mtime, None, frozenset(), False)
    assert store.twin_now(other.key) == twin


# name, the header, and the state, the labels, the milestone and the twin it gives.
ISSUE_FILES = [
    ("a state alone", ("state: todo",), ("todo", frozenset(), None, None)),
    ("a state in quotes and fields of the user's own", ('state: "in progress"', "estimate: 3", "links:", "  - https://example.test/a", "owner: [eva, eva]"), ("in progress", frozenset(), None, None)),
    ("a state word of a row of the sync config", ("state: doing", "twin: acme/work#5"), ("doing", frozenset(), None, "acme/work#5")),
    ("lists in brackets and on lines", ("state: paused", "labels: [bug, 'ui']", "assignees:", "  - eva"), ("paused", frozenset({"bug", "ui"}), None, None)),
    ("fields with nothing, which are fields that are not there", ("state: todo", "labels:", "assignees: []", "milestone:", "twin:"), ("todo", frozenset(), None, None)),
    ("a milestone and a twin in another repository", ("state: complete", "milestone: The first release", "twin: Acme-2/work.py_x#120"), ("complete", frozenset(), "The first release", "Acme-2/work.py_x#120")),
    ("a state, a milestone and a twin each on one item line", ("state:", "  - todo", "milestone:", "  - 1.8.0", "twin:", "  - acme/work#3"), ("todo", frozenset(), "1.8.0", "acme/work#3")),
    ("an empty milestone and an empty twin in quotes, which are none", ("state: todo", "milestone: ''", 'twin: ""'), ("todo", frozenset(), None, None)),
]


@pytest.mark.parametrize(("header", "expected"), [case[1:] for case in ISSUE_FILES], ids=[case[0] for case in ISSUE_FILES])
def test_an_issue_file_holds_a_state_the_sync_knows_and_may_hold_labels_assignees_a_milestone_and_a_twin(tmp_path, header, expected):
    """Rules 707 and 708: a state that is one word of those the sync knows makes an issue file. Its labels and its
    assignees are lists, its milestone and its twin one value each, a field with nothing counts as one that is not
    there, and any other field is left unread. The state, the milestone and the twin are read as CoDuck reads a field
    of one value, before the schema of an issue file holds them: such a field may be a list of one item on its own
    line, and an empty value, in quotes too, is none."""
    folder = folder_of(tmp_path, {"1-first.md": issue_file(*header)})
    store = files_store(folder, KNOWN | {"doing"})

    (read,) = store.read()

    assert read.problem is None
    assert (values_of(read)["state"], values_of(read)["labels"], values_of(read)["milestone"], read.twin) == expected


def test_a_field_of_one_value_read_as_coduck_reads_it_is_written_over_as_the_value_it_reads_as(tmp_path):
    """Rules 707 and 709: a state written as a list of one item on its own line, and a milestone and a twin that are
    empty in quotes, are written over as the values they read as, each field then as CoDuck writes it, and every
    other byte stays."""
    folder = folder_of(tmp_path, {"1-first.md": issue_file("state:", "  - todo", "milestone: ''", 'twin: ""', "estimate: 3")})
    path = folder / "1-first.md"
    store = files_store(folder)
    (read,) = store.read()

    answers = [store.write(read.key, "state", "todo", "paused"), store.write(read.key, "milestone", None, "1.8.0")]
    store.write_twin(read.key, None, "acme/work#3")

    assert answers == ["paused", "1.8.0"]
    assert path.read_text() == issue_file("state: paused", "milestone: 1.8.0", "twin: acme/work#3", "estimate: 3")


def test_every_header_of_a_file_is_read_by_the_one_reader_of_headers(tmp_path, monkeypatch):
    """Rule 707: the store of files takes the fields of a file from tasks.parse_header alone: with that reader
    answering another header for every text, each file reads as that header says, whatever its own lines hold."""
    folder = folder_of(tmp_path, {"1-first.md": FIRST, "2-readme.md": "# About these issues\n", "3-broken.md": issue_file("state: todo", "state: paused")})
    answered = issue_file("state: paused", "labels: [seen]", "twin: acme/work#9")
    real = tasks.parse_header
    asked: list[str] = []

    def fixed(text: str) -> tasks.Header:
        asked.append(text)
        return real(answered)

    monkeypatch.setattr(tasks, "parse_header", fixed)
    store = files_store(folder)

    read = store.read()
    twins = [store.twin_now(local.key) for local in read]

    assert [(local.twin, local.problem, values_of(local)["state"], values_of(local)["labels"]) for local in read] == [("acme/work#9", None, "paused", frozenset({"seen"}))] * 3
    assert twins == ["acme/work#9"] * 3
    assert {(folder / name).read_text() for name in names_in(folder)} <= set(asked)


def test_a_file_in_the_archive_is_read_as_archived_once(tmp_path):
    """A file in the folder archive of a project sync is a local issue of the store too, marked as archived, also
    where the archive lies under the pattern and the pattern matches the file."""
    folder = folder_of(tmp_path, {"1-first.md": FIRST})
    inside = folder / "archive.md"
    inside.mkdir()
    (inside / "2-done.md").write_text(issue_file("state: complete", "twin: acme/work#8"))
    (inside / ".hidden.md").write_text(issue_file("state: complete"))
    beside = tmp_path / "work" / "archive"
    beside.mkdir()
    (beside / "3-old.md").write_text(issue_file("state: cancelled"))
    under = syncstores.FilesStore(replace(BLANK, root="project", glob=str(folder / "*" / "*.md"), archive=str(inside)), KNOWN)
    apart = files_store(folder, root="project", archive=str(beside))

    assert under.key == f"files:{folder}/*/*.md|{inside}"
    assert [(local.key, local.archived, local.twin) for local in under.read()] == [(str(inside / "2-done.md"), True, "acme/work#8")]
    assert [(local.key, local.archived) for local in apart.read()] == [(str(beside / "3-old.md"), True), (str(folder / "1-first.md"), False)]


KEPT = issue_file(
    "owner: 'Team \"A\" '",
    "state: todo",
    "labels: [bug, ui]",
    "links:",
    "  - https://example.test/a",
    "milestone: 1.8.0",
    "estimate: 3",
    body="Kept above the title.\n\n# The first\n\nIts text.  \nSecond line.\n",
)


def test_a_write_to_a_file_changes_what_it_names_and_keeps_every_other_byte(tmp_path):
    """Rule 709: a write of one sync attribute or of the twin writes the file whole with that field, the line of the
    title or the text below it changed and every other byte as it was: the fields of the user's own, the lines above
    the title and the order of the fields. A value stands on its key's line and a list one item per line, a value in
    quotes only where reading it back would lose something, a new field before the closing line of the header, and a
    list or a value that became empty leaves with its key. Each write answers the value read back."""
    folder = folder_of(tmp_path, {"1-first.md": KEPT})
    path = folder / "1-first.md"
    key = str(path)
    store = files_store(folder)
    store.read()
    expected = KEPT
    seen = []

    def written(answer: object, old: str, new: str) -> None:
        nonlocal expected
        assert old in expected
        expected = expected.replace(old, new)
        seen.append((answer, path.read_text() == expected))

    written(store.write(key, "state", "todo", "in progress"), "state: todo\n", "state: in progress\n")
    written(store.write(key, "labels", frozenset({"bug", "ui"}), frozenset({"ui", "core", "area"})), "labels: [bug, ui]\n", "labels:\n  - ui\n  - area\n  - core\n")
    written(store.write(key, "assignees", frozenset(), frozenset({"eva"})), f"estimate: 3\n{F}\n", f"estimate: 3\nassignees:\n  - eva\n{F}\n")
    written(store.write(key, "milestone", "1.8.0", "[beta]"), "milestone: 1.8.0\n", 'milestone: "[beta]"\n')
    written(store.write(key, "milestone", "[beta]", None), 'milestone: "[beta]"\n', "")
    written(store.write(key, "title", "The first", "The second"), "# The first\n", "# The second\n")
    written(store.write(key, "text", "Its text.  \nSecond line.", "A new text.\n\nIn two paragraphs."), "Its text.  \nSecond line.\n", "A new text.\n\nIn two paragraphs.\n")
    written(store.write_twin(key, None, "acme/work#12"), f"  - eva\n{F}\n", f"  - eva\ntwin: acme/work#12\n{F}\n")
    written(store.write_twin(key, "acme/work#12", "acme/other#2"), "twin: acme/work#12\n", "twin: acme/other#2\n")
    written(store.write_twin(key, "acme/other#2", None), "twin: acme/other#2\n", "")
    written(store.write(key, "labels", frozenset({"ui", "core", "area"}), frozenset()), "labels:\n  - ui\n  - area\n  - core\n", "")

    assert seen == [(answer, True) for answer in ("in progress", frozenset({"ui", "core", "area"}), frozenset({"eva"}), "[beta]", None, "The second", "A new text.\n\nIn two paragraphs.", None, None, None, frozenset())]
    assert names_in(folder) == ["1-first.md"]
    assert expected == issue_file("owner: 'Team \"A\" '", "state: in progress", "links:", "  - https://example.test/a", "estimate: 3", "assignees:", "  - eva", body="Kept above the title.\n\n# The second\n\nA new text.\n\nIn two paragraphs.\n")


def test_a_write_to_a_file_keeps_the_mode_of_the_file_and_a_value_it_holds_writes_nothing(tmp_path):
    """Rule 709: the file written in the place of the old one has the permissions the old one had, and a write of
    the value the file holds leaves the file as it is, its time of modification too. A store that did not read the
    file writes it over the bytes it holds then."""
    folder = folder_of(tmp_path, {"1-first.md": FIRST})
    path = folder / "1-first.md"
    path.chmod(0o640)
    os.utime(path, (WHEN, WHEN))
    store = files_store(folder)

    same = store.write(str(path), "state", "todo", "todo")
    untouched = path.stat().st_mtime
    other = store.write(str(path), "state", "todo", "paused")

    assert (same, untouched, other) == ("todo", float(WHEN), "paused")
    assert (path.stat().st_mode & 0o777, path.read_text()) == (0o640, FIRST.replace("state: todo", "state: paused"))


# A file that writes each field otherwise than CoDuck would: values in quotes, lists in brackets, a heading with a
# run of blanks and a closing hash, and line ends of Windows below the header.
OTHERWISE = issue_file('state: "todo"', "labels: [bug, ui]", "assignees: ['eva']", "milestone: '1.8.0'", "twin: 'acme/work#3'", body="# The \t first #\r\n\r\nIts text.\r\n\r\n")


def test_a_write_of_the_value_a_file_holds_leaves_the_file_as_it_is_however_the_file_writes_it(tmp_path):
    """Rule 709: a write of the value a file holds already, in its one form, changes no byte of the file and leaves
    the time it was modified, also where the file writes the value in another way than CoDuck would write it: in
    quotes, as a list in brackets, with a run of blanks or a closing hash in its heading, or with other line ends."""
    folder = folder_of(tmp_path, {"1-first.md": OTHERWISE})
    path = folder / "1-first.md"
    key = str(path)
    os.utime(path, (WHEN, WHEN))
    store = files_store(folder)
    (read,) = store.read()

    answers = [store.write(key, attribute, value, value) for attribute, value in values_of(read).items()]
    store.write_twin(key, "acme/work#3", "acme/work#3")

    assert answers == ["The first", "Its text.", "todo", frozenset({"bug", "ui"}), frozenset({"eva"}), "1.8.0"]
    assert (path.read_bytes(), path.stat().st_mtime, names_in(folder)) == (OTHERWISE.encode(), float(WHEN), ["1-first.md"])


@pytest.mark.parametrize(("mode", "umask"), [(0o600, 0o022), (0o664, 0o077)], ids=["a file kept to its user", "a umask that takes more than the file lacks"])
def test_the_new_file_beside_a_file_is_at_no_moment_open_to_more_than_the_file_is(tmp_path, monkeypatch, mode, umask):
    """Rule 709: the new file that a write puts beside the old one is made with the permissions of the old one,
    less what the umask takes, before a byte of the text is in it, so that a file its user keeps to themselves is
    at no moment readable by others. The file in its place has the permissions the old one had, also those the
    umask took from the new one."""
    folder = folder_of(tmp_path, {"1-first.md": FIRST})
    path = folder / "1-first.md"
    path.chmod(mode)
    store = files_store(folder)
    store.read()
    real = syncstores.written_beside
    beside: list[int] = []

    def looked_at(target: Path, data: bytes, given: int) -> Path:
        new = real(target, data, given)
        beside.append(new.stat().st_mode & 0o777)
        return new

    monkeypatch.setattr(syncstores, "written_beside", looked_at)
    before = os.umask(umask)
    try:
        store.write(str(path), "state", "todo", "paused")
    finally:
        os.umask(before)

    assert beside == [mode & ~umask]
    assert (path.stat().st_mode & 0o777, path.read_text()) == (mode, FIRST.replace("state: todo", "state: paused"))


def test_a_write_through_a_link_writes_the_file_it_leads_to(tmp_path):
    """Rule 709: where the path of an issue is a link to a file, the file is written and the link stays one."""
    folder = folder_of(tmp_path, {})
    kept = tmp_path / "kept" / "1-first.md"
    kept.parent.mkdir()
    kept.write_text(FIRST)
    link = folder / "1-first.md"
    link.symlink_to(kept)
    store = files_store(folder)
    store.read()

    answer = store.write(str(link), "state", "todo", "paused")

    assert (answer, link.is_symlink(), kept.read_text()) == ("paused", True, FIRST.replace("state: todo", "state: paused"))
    assert (names_in(folder), names_in(kept.parent)) == (["1-first.md"], ["1-first.md"])


def test_a_file_that_cannot_be_read_is_reported_and_the_others_are_read(tmp_path, monkeypatch):
    """Rule 708: a file under the pattern that the system does not let the store read is no issue file, with the
    system's words, and stops no other file."""
    folder = folder_of(tmp_path, {"1-first.md": FIRST, "2-locked.md": FIRST})
    real = syncstores.looked

    def locked(path: str | Path) -> tuple[bytes, os.stat_result]:
        if Path(path).name == "2-locked.md":
            raise PermissionError(13, "Permission denied")
        return real(path)

    monkeypatch.setattr(syncstores, "looked", locked)

    first, second = files_store(folder).read()

    assert (first.values, first.problem) == (FIRST_VALUES, None)
    assert second == Local(str(folder / "2-locked.md"), None, None, "the file cannot be read: Permission denied", 0.0, None, frozenset(), False)


@pytest.mark.parametrize("change", ["edited", "saved again with the same bytes", "gone"])
def test_a_write_to_a_file_is_skipped_where_the_file_changed_since_it_was_read(tmp_path, change):
    """Rule 705: a file whose bytes or whose time of modification are not those the store read, or that is gone, is
    not written: the write is skipped, the file stays as its user left it, and no file is left beside it. The next
    read takes the file up as it is, and a write over that goes."""
    folder = folder_of(tmp_path, {"1-first.md": FIRST})
    path = folder / "1-first.md"
    store = files_store(folder)
    store.read()
    edited = FIRST.replace("Its text.", "Its text, edited.")
    if change == "edited":
        path.write_text(edited)
    elif change == "gone":
        path.unlink()
    else:
        was = path.stat()
        os.utime(path, ns=(was.st_atime_ns, was.st_mtime_ns + 1_000_000_000))
    left = path.read_text() if path.exists() else None

    with pytest.raises(syncstores.Skipped):
        store.write(str(path), "state", "todo", "paused")
    with pytest.raises(syncstores.Skipped):
        store.write_twin(str(path), "acme/work#3", "acme/work#4")
    after = path.read_text() if path.exists() else None
    beside = names_in(folder)
    again = [store.write(local.key, "state", "todo", "paused") for local in store.read()]

    assert (after, beside) == (left, [] if change == "gone" else ["1-first.md"])
    assert again == ([] if change == "gone" else ["paused"])


def test_an_edit_saved_while_the_new_file_was_written_is_kept(tmp_path, monkeypatch):
    """Rule 705: the store looks at the file once more after it wrote the new one beside it, so that an edit saved
    in between stays: the write is skipped and the new file is taken away."""
    folder = folder_of(tmp_path, {"1-first.md": FIRST})
    path = folder / "1-first.md"
    store = files_store(folder)
    store.read()
    edited = FIRST.replace("Its text.", "Its text, edited.")
    real = syncstores.written_beside

    def then_edited(target: Path, data: bytes, mode: int) -> Path:
        new = real(target, data, mode)
        path.write_text(edited)
        return new

    monkeypatch.setattr(syncstores, "written_beside", then_edited)

    with pytest.raises(syncstores.Skipped):
        store.write(str(path), "state", "todo", "paused")

    assert (path.read_text(), names_in(folder)) == (edited, ["1-first.md"])


def test_a_write_to_a_file_over_a_value_the_file_holds_no_more_is_skipped_also_after_the_store_read_it_again(tmp_path):
    """Rule 705: a write is made over the value the sync read. A sync run reads its store more than once, and a read
    takes up the bytes of the file as they are then. So where the user saved another value before a later read, the
    bytes the store kept are the user's, and what skips the write is that the file holds another value than the one
    the write was made over: of a field, of a set and of the twin. The file stays as its user left it, with no file
    beside it, and a write over the value it holds goes."""
    folder = folder_of(tmp_path, {"1-first.md": FIRST})
    path = folder / "1-first.md"
    key = str(path)
    store = files_store(folder)
    store.read()
    edited = FIRST.replace("state: todo", "state: paused").replace("  - ui\n", "  - ui\n  - p1\n").replace("twin: acme/work#3", "twin: acme/work#9")
    path.write_text(edited)
    store.read()

    with pytest.raises(syncstores.Skipped, match="holds another state than the sync read"):
        store.write(key, "state", "todo", "in progress")
    with pytest.raises(syncstores.Skipped, match="holds another labels than the sync read"):
        store.write(key, "labels", frozenset({"bug", "ui"}), frozenset({"bug"}))
    with pytest.raises(syncstores.Skipped, match="holds another twin than the sync read"):
        store.write_twin(key, "acme/work#3", "acme/work#4")
    left = (path.read_text(), names_in(folder))
    over_what_it_holds = store.write(key, "state", "paused", "in progress")

    assert left == (edited, ["1-first.md"])
    assert (over_what_it_holds, path.read_text()) == ("in progress", edited.replace("state: paused", "state: in progress"))


def test_the_twin_of_a_file_is_read_anew_from_the_file(tmp_path):
    """The twin of a file is read from the file as it is when it is asked for, never from what the store read
    before: a twin written or changed by hand since the read is given, and none once the field is taken out or the
    file is gone."""
    folder = folder_of(tmp_path, {"1-first.md": FIRST, "2-second.md": issue_file("state: todo")})
    first, second = folder / "1-first.md", folder / "2-second.md"
    store = files_store(folder)
    read = [local.twin for local in store.read()]

    first.write_text(FIRST.replace("twin: acme/work#3", "twin: acme/work#9"))
    second.write_text(issue_file("state: todo", "twin: acme/work#4"))
    changed = (store.twin_now(str(first)), store.twin_now(str(second)))
    first.write_text(FIRST.replace("twin: acme/work#3\n", ""))
    second.unlink()
    gone = (store.twin_now(str(first)), store.twin_now(str(second)))

    assert read == ["acme/work#3", None]
    assert changed == ("acme/work#9", "acme/work#4")
    assert gone == (None, None)


def test_a_file_that_is_no_issue_file_is_not_written(tmp_path):
    """Rule 708: the store leaves a file that is no issue file alone: a write to it is refused with what is wrong
    with the file, and so is a write that would leave an issue file as none."""
    broken = issue_file("state: todo", "state: paused")
    folder = folder_of(tmp_path, {"1-first.md": FIRST, "2-broken.md": broken, "3-bytes.md": b"\xff\xfe is no UTF-8\n"})
    store = files_store(folder)
    store.read()

    with pytest.raises(common.Refused, match="is no issue file: line 3: the field state appears twice"):
        store.write(str(folder / "2-broken.md"), "state", "todo", "paused")
    with pytest.raises(common.Refused, match="is no issue file: line 3: the field state appears twice"):
        store.write_twin(str(folder / "2-broken.md"), None, "acme/work#4")
    with pytest.raises(common.Refused, match='would be no issue file: line 2: "doing" is no state the sync config knows'):
        store.write(str(folder / "1-first.md"), "state", "todo", "doing")
    with pytest.raises(common.Refused, match="3-bytes.md cannot be read as a text"):
        store.text(str(folder / "3-bytes.md"))

    assert ((folder / "1-first.md").read_text(), (folder / "2-broken.md").read_text(), names_in(folder)) == (FIRST, broken, ["1-first.md", "2-broken.md", "3-bytes.md"])


NEW = {"title": "Read the record once", "text": "First.\n\nSecond.", "state": "todo", "labels": frozenset({"ui", "bug"}), "assignees": frozenset({"eva"}), "milestone": "1.8.0"}


def test_a_new_file_is_made_only_at_a_free_path(tmp_path):
    """Rule 706: where a file is at the path of a new file, the create fails, the file there stays as it was and
    nothing else is written. Neither is a file that would be no issue file, nor a folder for it."""
    folder = folder_of(tmp_path, {"7-taken.md": "Mine.\n"})
    store = files_store(folder)

    with pytest.raises(common.Refused, match="7-taken.md is there already"):
        store.create(NEW, "acme/work#7", str(folder / "7-taken.md"))
    with pytest.raises(common.Refused, match='8-new.md would be no issue file: line 2: "doing" is no state the sync config knows'):
        store.create(NEW | {"state": "doing"}, "acme/work#8", str(folder / "new" / "8-new.md"))

    assert ((folder / "7-taken.md").read_text(), names_in(folder)) == ("Mine.\n", ["7-taken.md"])


def test_a_new_file_is_made_under_a_folder_that_was_missing_with_its_header_its_title_and_its_text(tmp_path):
    """Rules 706 and 709: a new file is written at the path given, a folder on the way that is missing made, with
    the state, the labels, the assignees, the milestone and the twin in its header, in that order and as CoDuck
    writes a header, then the heading of the title and the text. The store answers its path, reads it as the issue
    it was given, and writes it again."""
    folder = folder_of(tmp_path, {})
    where = folder / "2026" / "new" / "7-read-the-record-once.md"
    bare = folder / "8-bare.md"
    store = syncstores.FilesStore(replace(BLANK, glob=str(folder / "*" / "*" / "*.md")), KNOWN)

    keys = [store.create(NEW, "acme/work#7", str(where)), store.create({"title": "Bare", "text": "", "state": "inbox"}, "acme/work#8", str(bare))]
    written = store.write(str(bare), "state", "inbox", "todo")

    assert keys == [str(where), str(bare)]
    assert where.read_text() == issue_file("state: todo", "labels:", "  - bug", "  - ui", "assignees:", "  - eva", "milestone: 1.8.0", "twin: acme/work#7", body="# Read the record once\n\nFirst.\n\nSecond.\n")
    assert (written, bare.read_text()) == ("todo", issue_file("state: todo", "twin: acme/work#8", body="# Bare\n"))
    assert [(local.key, local.twin, local.values) for local in store.read() if local.key == str(where)] == [(str(where), "acme/work#7", NEW)]


# ==== the bounds of a text, for both stores

NEW_TEXT = "A new text.\n\nIn two paragraphs."
# name, the body of the file below its header, the text it gives, and the body after a write of NEW_TEXT.
TEXTS = [
    ("blank lines after the heading and at the end", "# A title\n\n\nFirst.\nSecond.\n\n\n", "First.\nSecond.", f"# A title\n\n{NEW_TEXT}\n"),
    ("lines between the header and the title", "Kept above.\n\n# A title\n\nFirst.\n", "First.", f"Kept above.\n\n# A title\n\n{NEW_TEXT}\n"),
    ("no heading of level one", "First.\n\n## No title\n\nLast.\n", "First.\n\n## No title\n\nLast.", f"{NEW_TEXT}\n"),
    ("no heading of level one and blank lines around", "\n\nFirst.\n\n", "First.", f"{NEW_TEXT}\n"),
    ("line ends of Windows", "# A title\r\n\r\nFirst.\r\nSecond.\r\n", "First.\nSecond.", f"# A title\r\n\n{NEW_TEXT}\n"),
    ("a carriage return alone as a line end", "# A title\n\nFirst.\rSecond.\n", "First.\nSecond.", f"# A title\n\n{NEW_TEXT}\n"),
    ("blanks at the end of a line", "# A title\n\nFirst.  \nSecond.\t\n", "First.  \nSecond.\t", f"# A title\n\n{NEW_TEXT}\n"),
    ("lines of blanks at the two ends", "# A title\n  \n\t\nFirst.\n \n\t \n", "First.", f"# A title\n\n{NEW_TEXT}\n"),
    ("no final line end", "# A title\n\nFirst.", "First.", f"# A title\n\n{NEW_TEXT}\n"),
    ("a title alone", "# A title\n", "", f"# A title\n\n{NEW_TEXT}\n"),
    ("a title alone and blank lines", "# A title\n\n\n", "", f"# A title\n\n{NEW_TEXT}\n"),
    ("a heading of level one inside a fence, and the title after it", "```\n# no title\n```\n\n# A title\n\nFirst.\n", "First.", f"```\n# no title\n```\n\n# A title\n\n{NEW_TEXT}\n"),
]


@pytest.mark.parametrize(("body", "text", "after"), [case[1:] for case in TEXTS], ids=[case[0] for case in TEXTS])
def test_the_text_of_a_file_is_what_stands_below_its_title_in_one_form(tmp_path, body, text, after):
    """Rule 710: the text of a file is everything after the line of its title, or after its header where it has no
    heading of level one, without the blank lines at its two ends and with its line ends made equal; blanks at the
    end of a line stay. A write of a text leaves the header and the lines up to the title as they were."""
    head = issue_file("state: todo", "estimate: 3", body="")
    folder = folder_of(tmp_path, {"1-first.md": head + body})
    path = folder / "1-first.md"
    store = files_store(folder)

    (read,) = store.read()
    now = store.text(str(path))
    written = store.write(str(path), "text", text, NEW_TEXT)

    assert (values_of(read)["text"], now) == (text, text)
    assert (written, path.read_bytes().decode()) == (NEW_TEXT, head + after)


def test_a_text_that_would_become_the_title_of_a_file_without_one_is_refused(tmp_path):
    """Rule 710: in a file with no heading of level one the text is the whole body, so a text that holds such a
    heading would read back as a title and another text: the write is refused and the file stays."""
    file = issue_file("state: todo", body="First.\n")
    folder = folder_of(tmp_path, {"1-first.md": file})
    store = files_store(folder)
    store.read()

    with pytest.raises(common.Refused, match="holds a heading of level one"):
        store.write(str(folder / "1-first.md"), "text", "First.", "Above.\n\n# A heading\n\nBelow.")

    assert (folder / "1-first.md").read_text() == file


HEADED = "# Summary\n\nWhat happened."


def test_a_text_that_opens_with_a_heading_of_level_one_stands_below_the_title_of_a_file(tmp_path):
    """Rule 710: the text of a file is everything below the line of its title, so a text that opens with a heading
    of level one of its own is written there as it is, in a write and in a new file, and reads back as the text it
    was, the title being the first such heading."""
    folder = folder_of(tmp_path, {"1-first.md": issue_file("state: todo")})
    path, new = folder / "1-first.md", folder / "2-new.md"
    store = files_store(folder)
    store.read()

    written = store.write(str(path), "text", "The text.", HEADED)
    store.create({"title": "A new one", "text": HEADED, "state": "todo"}, "acme/work#7", str(new))

    assert (written, path.read_text()) == (HEADED, issue_file("state: todo", body=f"# A title\n\n{HEADED}\n"))
    assert new.read_text() == issue_file("state: todo", "twin: acme/work#7", body=f"# A new one\n\n{HEADED}\n")
    assert [(values_of(local)["title"], values_of(local)["text"]) for local in store.read()] == [("A title", HEADED), ("A new one", HEADED)]


# ==== the one form of a title, for both stores

# name, the title as its heading holds it, and the title in its one form.
TITLES = [
    ("runs of the space and the tab", "The \t first  one ", "The first one"),
    ("a no break space, which is no blank", "Run 10\u00a0km  a\u00a0 day", "Run 10\u00a0km a\u00a0 day"),
    ("ideographic spaces, which are no blanks", "\u3000Read\u3000the header\u3000", "\u3000Read\u3000the header\u3000"),
    ("an em space and a thin space, which are no blanks", "Left\u2003right \u2009 on", "Left\u2003right \u2009 on"),
]
RENAMED = "Walk 5\u00a0km a day"


@pytest.mark.parametrize(("heading", "title"), [case[1:] for case in TITLES], ids=[case[0] for case in TITLES])
def test_the_title_of_a_file_is_its_heading_with_each_run_of_the_space_and_the_tab_made_one(tmp_path, heading, title):
    """Rules 651 and 710: the title of a file is given in the form in which the sync compares a title: each run of
    blanks made one blank and none at its ends, where the space and the tab alone are blanks. Any other white space
    is a character of the title and stays, so that a title reads the same here as on GitHub, and one written with
    such a character reads back as it was written."""
    folder = folder_of(tmp_path, {"1-first.md": issue_file("state: todo", body=f"# {heading}\n\nThe text.\n")})
    store = files_store(folder)

    (read,) = store.read()
    written = store.write(read.key, "title", title, RENAMED)

    assert (values_of(read)["title"], written) == (title, RENAMED)
    assert (folder / "1-first.md").read_text() == issue_file("state: todo", body=f"# {RENAMED}\n\nThe text.\n")


@pytest.mark.parametrize(("heading", "title"), [case[1:] for case in TITLES], ids=[case[0] for case in TITLES])
def test_the_title_of_an_issue_in_coduck_is_its_heading_with_each_run_of_the_space_and_the_tab_made_one(isolated, heading, title):
    """Rules 651 and 710: the title of an issue in CoDuck has the form of the title of a file: the space and the tab
    alone are blanks, and any other white space stays as it is written."""
    where = sf.state_path(isolated)
    sf.seed(isolated, sf.PRODUCTS | {"issues/1-a.md": issue_file("product: 1-coduck", "state: todo", body=f"# {heading}\n")})
    store = coduck_store()

    (read,) = store.read()
    written = store.write("1-a", "title", title, RENAMED)

    assert (values_of(read)["title"], written) == (title, RENAMED)
    assert sf.file_at(where, "issues/1-a.md") == issue_file("product: 1-coduck", "state: todo", body=f"# {RENAMED}\n")


# ==== the store of CoDuck

TEXT = "One.\nTwo.\nThree."
FILES = sf.PRODUCTS | {
    "issues/1-a.md": sf.issue("A", state="todo", text=TEXT, labels=["bug", "ui"], assignees=["eva"], milestone="1.8.0", twin="acme/work#3", children=["3-c"]),
    "issues/2-b.md": sf.issue("B", product="2-coducks-page"),
    "issues/3-c.md": sf.issue("C", state="proposed"),
    "issues/5-e.md": sf.issue("E", state="paused", twin=["acme/work#5"]),
    "issues/4-d.md": "# D, with no header\n",
    "projects/1-board.md": sf.project("Board", issues=["1-a", "2-b"]),
    "projects/2-other.md": sf.project("Other", issues=["1-a"]),
}
A_VALUES = {"title": "A", "text": TEXT, "state": "todo", "labels": frozenset({"bug", "ui"}), "assignees": frozenset({"eva"}), "milestone": "1.8.0"}
EMPTY = {"labels": frozenset(), "assignees": frozenset(), "milestone": None}
CODUCK = replace(BLANK, store="coduck", product="1-coduck", create_product="1-coduck")


def coduck_store() -> syncstores.CoduckStore:
    return syncstores.CoduckStore("default", CODUCK)


def offline(isolated) -> tuple[Path, str]:
    """The state repository of FILES, whose writes stay in the log of actions, and its first commit."""
    where = ef.offline(isolated, FILES)
    return where, sf.head(where)


def written_by(where: Path, sha: str) -> tuple[str, tuple[str, ...]]:
    """The author of a commit and its trailers but Action."""
    commit = g.commit_info(where, sha)
    return commit.author_name, tuple(st.without_action_trailer(st.parts_of(commit.message)[2]))


BY_THE_SYNC = ("gh-sync", ("Role: agent", f"Coduck: {VERSION}"))


def test_the_store_of_coduck_gives_every_issue_with_its_values_its_twin_its_boards_and_its_last_commit(isolated):
    """Rules 711 and 712: every issue of the state repository is a local issue named by its name, with its sync
    attributes, its twin as CoDuck reads the field, a list on lines of one item among it, its product, the projects
    whose issues name it, never through an issue it is a part of, and the time of the last commit that changed its
    file. An issue that CoDuck cannot read has no sync attributes and says what is wrong with it, and it keeps its
    twin where its header can be read and names one, so that its pair is not taken for one whose local issue is
    gone."""
    where = sf.state_path(isolated)
    sf.seed(isolated, FILES | {"issues/6-f.md": sf.issue("F", state="doing", twin="acme/work#6")})
    sf.hand_commit(where, {"issues/2-b.md": sf.issue("B, renamed", product="2-coducks-page")})
    store = coduck_store()

    read = store.read()

    assert store.key == "coduck:default"
    assert read == [
        Local("1-a", "acme/work#3", A_VALUES, None, float(sf.T0), "1-coduck", frozenset({"1-board", "2-other"}), False),
        Local("2-b", None, {"title": "B, renamed", "text": "", "state": "inbox"} | EMPTY, None, float(sf.T1), "2-coducks-page", frozenset({"1-board"}), False),
        Local("3-c", None, {"title": "C", "text": "", "state": "proposed"} | EMPTY, None, float(sf.T0), "1-coduck", frozenset(), False),
        Local("4-d", None, None, "line 1: an issue's file opens with a header: its fields between two lines of three hyphens", float(sf.T0), None, frozenset(), False),
        Local("5-e", "acme/work#5", {"title": "E", "text": "", "state": "paused"} | EMPTY, None, float(sf.T0), "1-coduck", frozenset(), False),
        Local("6-f", "acme/work#6", None, f'line 3: "doing" is no state; an issue\'s state is one of {", ".join(syncvalues.STATES)}', float(sf.T0), None, frozenset(), False),
    ]
    assert store.text("1-a") == TEXT
    assert (store.twin_now("4-d"), store.twin_now("6-f")) == (None, "acme/work#6")


def test_each_write_to_coduck_is_the_change_of_a_maker_by_gh_sync_on_the_agents_side(isolated):
    """Rule 711: a write of a sync attribute is one commit on main that a maker of issues.py makes, as the commands
    issue set, issue text, issue add and issue remove make theirs, written by gh-sync on the agent's side, and its
    entry in the log of actions names that maker. Each write answers the value read back."""
    where, first = offline(isolated)
    store = coduck_store()
    store.read()

    answers = [
        store.write("1-a", "title", "A", "A, renamed"),
        store.write("1-a", "text", TEXT, "One.\nTwo, changed.\nThree."),
        store.write("1-a", "state", "todo", "in progress"),
        store.write("1-a", "labels", frozenset({"bug", "ui"}), frozenset({"ui", "core"})),
        store.write("1-a", "assignees", frozenset({"eva"}), frozenset({"eva", "adam"})),
        store.write("1-a", "milestone", "1.8.0", "1.9.0"),
        store.write("1-a", "state", "in progress", "in progress"),
    ]
    made = ef.after(where, MAIN, first)

    assert answers == ["A, renamed", "One.\nTwo, changed.\nThree.", "in progress", frozenset({"ui", "core"}), frozenset({"eva", "adam"}), "1.9.0", "in progress"]
    assert [ef.subject(where, sha) for sha in made] == [
        "set title of issue 1-a",
        "set text of issue 1-a",
        "set state of issue 1-a to in progress",
        "add core to labels of issue 1-a; remove bug from labels of issue 1-a",
        "add adam to assignees of issue 1-a",
        "set milestone of issue 1-a to 1.9.0",
    ]
    assert {written_by(where, sha) for sha in made} == {BY_THE_SYNC}
    assert syncstores.WRITER == "gh-sync"
    assert [[change["maker"] for change in entry["parts"][0]["inputs"]["changes"]] for entry in lf.entries()] == [["set_value"], ["set_text"], ["set_value"], ["add_items", "remove_items"], ["add_items"], ["set_value"]]
    assert sf.file_at(where, "issues/1-a.md") == sf.issue("A, renamed", state="in progress", text="One.\nTwo, changed.\nThree.", labels=["ui", "core"], assignees=["eva", "adam"], milestone="1.9.0", twin="acme/work#3", children=["3-c"])


# The sync attribute, the value the sync read, the value it writes, and what a hand changed in the file meanwhile.
CHANGED_MEANWHILE = [
    ("title", "A", "A, from GitHub", ("# A\n", "# A, by hand\n")),
    ("state", "todo", "in progress", ("state: todo\n", "state: paused\n")),
    ("labels", frozenset({"bug", "ui"}), frozenset({"ui"}), ("  - ui\n", "  - ui\n  - p1\n")),
    ("assignees", frozenset({"eva"}), frozenset({"adam"}), ("  - eva\n", "  - eva\n  - bo\n")),
    ("milestone", "1.8.0", "1.9.0", ("milestone: 1.8.0\n", "milestone: 2.0.0\n")),
]


@pytest.mark.parametrize(("attribute", "over", "value", "by_hand"), CHANGED_MEANWHILE, ids=[case[0] for case in CHANGED_MEANWHILE])
def test_a_write_to_coduck_over_a_value_that_changed_meanwhile_is_skipped(isolated, attribute, over, value, by_hand):
    """Rule 705: a write is made over the value the sync read. Where the issue holds another by then, as after a
    commit made between the read and the write, nothing is written and the write is skipped."""
    where, _ = offline(isolated)
    store = coduck_store()
    store.read()
    assert by_hand[0] in FILES["issues/1-a.md"]
    sf.hand_commit(where, {"issues/1-a.md": FILES["issues/1-a.md"].replace(*by_hand)})
    head = sf.head(where)

    with pytest.raises(syncstores.Skipped):
        store.write("1-a", attribute, over, value)

    assert sf.head(where) == head


def test_a_write_to_coduck_is_compared_inside_the_write_under_its_lock(isolated, monkeypatch):
    """Rule 705: the value an issue holds is compared with the value the sync read in the write itself, under the
    lock of the write, and never before it. Where main moves after the store made its change and before main is
    set, the change is made again from the new main, finds another value there and is skipped: main stays where the
    other writer left it, and the entry of the write that was not made leaves the log."""
    where, _ = offline(isolated)
    store = coduck_store()
    store.read()
    update_ref = coduck_git.update_ref
    rival: list[str] = []

    def a_rival_first(*args, **kwargs):
        if not rival:
            rival.append(sf.hand_commit(where, {"issues/1-a.md": FILES["issues/1-a.md"].replace("state: todo\n", "state: paused\n")}))
        return update_ref(*args, **kwargs)

    monkeypatch.setattr(coduck_git, "update_ref", a_rival_first)

    with pytest.raises(syncstores.Skipped, match="issue 1-a holds another state than the sync read"):
        store.write("1-a", "state", "todo", "in progress")

    assert rival == [sf.head(where)]
    assert lf.entries() == []


def test_a_write_of_the_value_an_issue_in_coduck_holds_in_its_one_form_makes_no_commit(isolated):
    """Rule 711: a write of the value an issue holds already, in its one form, makes no commit, also where the file
    of the issue writes the value in another way than CoDuck would write it: a heading with a run of blanks and a
    closing hash, a text with other line ends, a value in quotes."""
    where = sf.state_path(isolated)
    first = sf.seed(isolated, sf.PRODUCTS | {"issues/1-a.md": issue_file("product: 1-coduck", 'state: "todo"', "labels: [bug, ui]", "milestone: '1.8.0'", "twin: 'acme/work#3'", body="# The \t first #\r\n\r\nIts text.\r\n\r\n")})
    store = coduck_store()
    (read,) = store.read()

    answers = [store.write("1-a", attribute, value, value) for attribute, value in values_of(read).items()]
    store.write_twin("1-a", "acme/work#3", "acme/work#3")

    assert answers == ["The first", "Its text.", "todo", frozenset({"bug", "ui"}), frozenset(), "1.8.0"]
    assert sf.head(where) == first


def test_the_milestone_of_an_issue_in_coduck_is_taken_away_as_its_twin_is(isolated):
    """Rule 711: a milestone is a text or none, so a write of none takes the field out of the issue, by the maker of
    issue set, as that maker takes a twin away, and its entry is made again as the same commit. An issue with no
    milestone is given one, and none written where there is none writes nothing."""
    where, first = offline(isolated)
    store = coduck_store()
    store.read()

    answers = [store.write("1-a", "milestone", "1.8.0", None), store.write("1-a", "milestone", None, None), store.write("3-c", "milestone", None, "2.0.0")]
    made = ef.after(where, MAIN, first)
    taken, given = lf.entries()

    assert answers == [None, None, "2.0.0"]
    assert [ef.subject(where, sha) for sha in made] == ["remove milestone of issue 1-a", "set milestone of issue 3-c to 2.0.0"]
    assert {written_by(where, sha) for sha in made} == {BY_THE_SYNC}
    assert [entry["parts"][0]["inputs"]["changes"] for entry in (taken, given)] == [
        [{"maker": "set_value", "args": {"kind": "issue", "name": "1-a", "field": "milestone", "value": None, "over": "1.8.0"}}],
        [{"maker": "set_value", "args": {"kind": "issue", "name": "3-c", "field": "milestone", "value": "2.0.0", "over": ""}}],
    ]
    assert state.replayed(where, taken, taken["parts"][0], first) == made[0]
    assert sf.file_at(where, "issues/1-a.md") == sf.issue("A", state="todo", text=TEXT, labels=["bug", "ui"], assignees=["eva"], twin="acme/work#3", children=["3-c"])
    assert sf.file_at(where, "issues/3-c.md") == sf.issue("C", state="proposed", milestone="2.0.0")


def test_a_text_that_opens_with_a_heading_of_level_one_stands_below_the_title_of_an_issue_in_coduck(isolated):
    """Rules 92, 710 and 711: the store of CoDuck writes a text that opens with a heading of level one of its own
    below the title, as a file takes it, in a write and in a new issue, through the makers of issue text and issue
    new with the argument that lets such a text stand below a title the file holds or is given. The text reads back
    as it was written and the title stays the title. Each entry holds that argument, so that a replay makes the same
    commit, while the makers as the commands and the routes call them, without it, refuse such a text as before."""
    where, first = offline(isolated)
    store = coduck_store()
    store.read()

    written = store.write("1-a", "text", TEXT, HEADED)
    name = store.create(NEW | {"text": HEADED}, "acme/work#7", "1-coduck")
    made = ef.after(where, MAIN, first)
    entries = lf.entries()
    with pytest.raises(issues.Unfit) as as_text:
        issues.set_text_change("issue", "1-a", HEADED)
    with pytest.raises(issues.Unfit) as as_new:
        issues.create_issue_change("A title", HEADED, "1-coduck")

    assert written == HEADED
    assert sf.file_at(where, "issues/1-a.md") == FILES["issues/1-a.md"].replace(TEXT, HEADED)
    assert sf.file_at(where, f"issues/{name}.md") == sf.issue("Read the record once", state="todo", text=HEADED, labels=["bug", "ui"], assignees=["eva"], milestone="1.8.0", twin="acme/work#7")
    assert [(values_of(local)["title"], values_of(local)["text"]) for local in store.read() if local.key in ("1-a", name)] == [("A", HEADED), ("Read the record once", HEADED)]
    assert [entry["parts"][0]["inputs"]["changes"][0]["args"]["headed"] for entry in entries] == [True, True]
    assert [state.replayed(where, entry, entry["parts"][0], parent) for entry, parent in zip(entries, (first, made[0]))] == made
    assert (as_text.value.case, as_new.value.case) == ("title in text", "two titles")


def test_a_text_that_would_become_the_title_of_an_issue_in_coduck_without_one_is_refused(isolated):
    """Rule 711: an issue whose file has no heading of level one holds its text as its whole body, so a text that
    holds such a heading would read back as its title: the maker refuses it, issues.Unfit, which the store passes on
    as it is, and nothing is written."""
    where = sf.state_path(isolated)
    first = sf.seed(isolated, sf.PRODUCTS | {"issues/1-a.md": sf.issue(None, state="todo", text="First.")})
    store = coduck_store()
    (read,) = store.read()

    with pytest.raises(issues.Unfit, match="has no title, so it would become its title") as refused:
        store.write("1-a", "text", values_of(read)["text"], HEADED)

    assert (refused.value.case, sf.head(where)) == ("title in text", first)


def test_a_text_that_changed_on_other_lines_meanwhile_is_merged_by_coduck(isolated):
    """Rule 705: a text is written over the text the sync read. Where the issue holds another by then, CoDuck
    merges the two by lines, and the write answers the merged text."""
    where, _ = offline(isolated)
    store = coduck_store()
    store.read()
    sf.hand_commit(where, {"issues/1-a.md": FILES["issues/1-a.md"].replace("One.", "One, by hand.")})

    merged = "One, by hand.\nTwo.\nThree, from GitHub."

    answer = store.write("1-a", "text", TEXT, "One.\nTwo.\nThree, from GitHub.")

    assert answer == merged
    assert sf.file_at(where, "issues/1-a.md") == FILES["issues/1-a.md"].replace(TEXT, merged)
    assert ef.subject(where, sf.head(where)) == "set text of issue 1-a"


def test_a_text_that_changed_on_the_same_lines_meanwhile_is_skipped(isolated):
    """Rule 705: where the text the issue holds by then and the text of the write changed the same lines, the merge
    clashes, nothing is written and the write is skipped."""
    where, _ = offline(isolated)
    store = coduck_store()
    store.read()
    sf.hand_commit(where, {"issues/1-a.md": FILES["issues/1-a.md"].replace("Two.", "Two, by hand.")})
    head = sf.head(where)

    with pytest.raises(syncstores.Skipped):
        store.write("1-a", "text", TEXT, "One.\nTwo, from GitHub.\nThree.")

    assert sf.head(where) == head


def test_a_new_issue_in_coduck_is_made_as_issue_new_makes_one_with_its_twin_in_the_same_commit(isolated):
    """Rule 711: a new issue is one commit by gh-sync on the agent's side, made by the maker of issue new: named by
    the next id and the words of its title, of the product given, in the state given, with its labels, and after
    them its assignees, its milestone and its twin. But for those three fields its file is the one that issue new
    writes."""
    where, first = offline(isolated)
    store = coduck_store()

    name = store.create(NEW, "acme/work#7", "2-coducks-page")
    made = ef.after(where, MAIN, first)
    by_command = issues.create_issue(common.Writer("someone", common.AGENT), "Read the record once", "First.\n\nSecond.", "2-coducks-page", "todo", ["bug", "ui"])["name"]
    extra = "assignees:\n  - eva\nmilestone: 1.8.0\ntwin: acme/work#7\n"

    assert (name, by_command) == ("6-read-the-record-once", "7-read-the-record-once")
    assert [ef.subject(where, sha) for sha in made] == ["create issue 6-read-the-record-once"]
    assert written_by(where, made[0]) == BY_THE_SYNC
    assert sf.file_at(where, f"issues/{name}.md") == sf.issue("Read the record once", product="2-coducks-page", state="todo", text="First.\n\nSecond.", labels=["bug", "ui"], assignees=["eva"], milestone="1.8.0", twin="acme/work#7")
    assert sf.file_at(where, f"issues/{name}.md").replace(extra, "") == sf.file_at(where, f"issues/{by_command}.md")
    assert [(local.key, local.twin, local.values, local.product) for local in store.read() if local.key == name] == [(name, "acme/work#7", NEW, "2-coducks-page")]


def test_the_entry_of_a_new_issue_holds_its_twin_and_is_made_again_as_the_same_commit(isolated, coduck, tmp_path):
    """Rule 711: the entry of a new issue of the sync holds the fields the sync gave it, and that its text is headed,
    with the arguments of its maker, so that a replay makes the same commit of it. The entry of an issue that issue
    new makes holds neither, as before."""
    where, first = offline(isolated)
    name = coduck_store().create(NEW, "acme/work#7", "1-coduck")
    made = sf.head(where)
    coduck.ok(tmp_path, "issue", "new", "-p", "1", "-t", "Check the log")
    ours, theirs = lf.entries()
    part = ours["parts"][0]

    again = state.replayed(where, ours, part, first)

    assert part["inputs"]["changes"] == [{"maker": "create_issue", "args": {"title": "Read the record once", "text": "First.\n\nSecond.", "product": "1-coduck", "state": "todo", "labels": ["bug", "ui"], "projects": [], "parents": [], "source": "the text", "name": name, "fields": {"assignees": ["eva"], "milestone": "1.8.0", "twin": "acme/work#7"}, "headed": True}}]
    assert again == made
    assert sorted(theirs["parts"][0]["inputs"]["changes"][0]["args"]) == ["labels", "name", "parents", "product", "projects", "source", "state", "text", "title"]


# name, the fields a new issue is given, and the words it is refused with.
NO_FIELDS = [
    ("a field of another name", {"labels": ["bug"]}, "a new issue may be given its assignees, milestone and twin, the assignees as a list"),
    ("assignees as one text", {"assignees": "eva"}, "a new issue may be given its assignees, milestone and twin, the assignees as a list"),
    ("an assignee of blanks", {"assignees": ["eva", " "]}, "an assignee is one line without control characters that holds more than space"),
    ("a milestone of blanks", {"milestone": "  "}, "a milestone is one line without control characters that holds more than space"),
    ("a twin in another form", {"twin": "acme/work"}, '"acme/work" is no twin in the form owner/repo#N, with N of 1 or more'),
]


def test_a_new_issue_takes_its_assignees_its_milestone_and_its_twin_alone_each_checked_as_a_change_of_it(isolated):
    """Rule 711: the maker of a new issue takes three fields beside the product, the state and the labels: the
    assignees, each once, the milestone and the twin, each checked as a change of it is. A field that is None is
    left out, and what does not fit is refused before anything is made."""
    where = sf.state_path(isolated)
    first = sf.seed(isolated, FILES)
    someone = common.Writer("someone", common.AGENT)
    refused = {}
    for name, fields, _ in NO_FIELDS:
        with pytest.raises(common.Malformed) as refusal:
            issues.create_issue(someone, "With fields", "", "1-coduck", fields=fields)
        refused[name] = str(refusal.value)
    before = sf.head(where)

    made = issues.create_issue(someone, "With fields", "", "1-coduck", fields={"twin": "acme/work#7", "assignees": ["eva", " bo ", "eva"], "milestone": None})["name"]

    assert {name: words in refused[name] for name, _, words in NO_FIELDS} == {name: True for name, _, _ in NO_FIELDS}
    assert before == first
    assert sf.file_at(where, f"issues/{made}.md") == sf.issue("With fields", assignees=["eva", "bo"], twin="acme/work#7")


def test_the_twin_of_an_issue_in_coduck_is_read_anew_and_written_over_what_was_read(isolated):
    """Rules 705 and 711: the twin of an issue is read from main as it is now, also within one operation that read
    main before. It is written by the maker of issue set, over the twin the sync read, and the write is skipped
    where the issue names another by then."""
    where, first = offline(isolated)
    store = coduck_store()

    with coduck_git.operation():
        store.read()
        sf.hand_commit(where, {"issues/2-b.md": sf.issue("B", product="2-coducks-page", twin="acme/work#9")})
        anew = (store.twin_now("2-b"), store.twin_now("3-c"), store.twin_now("9-not-there"))
        with pytest.raises(syncstores.Skipped):
            store.write_twin("2-b", None, "acme/work#10")
    store.write_twin("2-b", "acme/work#9", "acme/other#2")
    store.write_twin("3-c", None, "acme/work#11")
    followed = (store.twin_now("2-b"), store.twin_now("3-c"))
    store.write_twin("3-c", "acme/work#11", None)

    assert anew == ("acme/work#9", None, None)
    assert followed == ("acme/other#2", "acme/work#11")
    assert [ef.subject(where, sha) for sha in ef.after(where, MAIN, first)[1:]] == ["set twin of issue 2-b to acme/other#2", "set twin of issue 3-c to acme/work#11", "remove twin of issue 3-c"]
    assert sf.file_at(where, "issues/3-c.md") == FILES["issues/3-c.md"]


def test_the_store_of_coduck_works_on_the_state_repository_it_was_given_alone(isolated):
    """A sync config for CoDuck belongs to one state repository: while another is current, its store reads and
    writes nothing."""
    where, first = offline(isolated)
    store = syncstores.CoduckStore("work", CODUCK)

    refusals = []
    for call in (store.read, lambda: store.twin_now("1-a"), lambda: store.text("1-a"), lambda: store.write("1-a", "state", "todo", "paused"), lambda: store.write_twin("1-a", "acme/work#3", None), lambda: store.create(NEW, "acme/work#7", "1-coduck")):
        with pytest.raises(common.Refused) as refusal:
            call()
        refusals.append(str(refusal.value))

    assert set(refusals) == {"the sync config belongs to the state repository work, and the current one is default"}
    assert sf.head(where) == first


def test_a_write_that_coduck_refuses_for_another_reason_is_refused_in_its_words(isolated):
    """A refusal of CoDuck that is no value changed meanwhile, as a state of no issue or an issue that is not there,
    is no skipped write: it comes as the refusal it is."""
    where, first = offline(isolated)
    store = coduck_store()

    with pytest.raises(common.Refused, match='"doing" is no state of an issue'):
        store.write("1-a", "state", "todo", "doing")
    with pytest.raises(common.Refused, match="9-not-there"):
        store.write("9-not-there", "state", "todo", "paused")

    assert sf.head(where) == first


@pytest.mark.parametrize(("body", "text", "after"), [case[1:] for case in TEXTS], ids=[case[0] for case in TEXTS])
def test_the_text_of_an_issue_in_coduck_is_what_stands_below_its_title_in_one_form(isolated, body, text, after):
    """Rule 710: the text of an issue in CoDuck has the bounds and the form of the text of a file, and a write of a
    text leaves the header and the lines up to the title as they were."""
    head = issue_file("product: 1-coduck", "state: todo", body="")
    where = sf.state_path(isolated)
    sf.seed(isolated, sf.PRODUCTS | {"issues/1-a.md": head + body})
    store = coduck_store()

    (read,) = store.read()
    now = store.text("1-a")
    written = store.write("1-a", "text", text, NEW_TEXT)

    assert (values_of(read)["text"], now) == (text, text)
    assert (written, sf.file_at(where, "issues/1-a.md")) == (NEW_TEXT, head + after)


# ==== which store a sync config has


def test_a_sync_config_has_the_store_it_names(isolated, tmp_path):
    """A sync config for CoDuck has the store of the state repository it is given, and one for files the store of
    its pattern, which knows the seven states of CoDuck and the local values of the rows of states."""
    folder = folder_of(tmp_path, {"1-first.md": issue_file("state: doing"), "2-second.md": issue_file("state: paused"), "3-third.md": issue_file("state: waiting")})
    rows = {"state": (Row(("doing", "started"), ("In progress",)),), "labels": (Row(("waiting",), ("blocked",)),)}

    of_coduck = syncstores.store_of(CODUCK, "default")
    of_files = syncstores.store_of(replace(BLANK, glob=str(folder / "*.md"), rows=rows), None)

    assert (type(of_coduck), of_coduck.key) == (syncstores.CoduckStore, "coduck:default")
    assert (type(of_files), of_files.key) == (syncstores.FilesStore, f"files:{folder}/*.md|")
    assert [local.problem is None for local in of_files.read()] == [True, True, False]


# ==== the form of a value and the key of a store, each from one place


def shouted(attribute: str, value: object, real=syncvalues.form) -> object:
    """Another form of a value than the real one, which gives a title and a text in capitals and stays the same
    when it is made again."""
    formed = real(attribute, value)
    return formed.upper() if attribute in ("title", "text") and isinstance(formed, str) else formed


def test_both_stores_give_and_compare_a_title_and_a_text_in_the_form_of_syncvalues(isolated, tmp_path, monkeypatch):
    """Rules 651 and 710: a store holds no form of a title or a text of its own. What it gives of them, a title that
    a file takes from its name among it, what it merges, and what it compares a write with, is what syncvalues.form
    makes, so that where that form is another, both stores give and compare that other one."""
    body = "# The \t first #\n\nIts text.  \nSecond line.\n"
    folder = folder_of(tmp_path, {"1-first.md": issue_file("state: todo", body=body), "2-second.md": issue_file("state: todo", body="No heading here.\n")})
    where = sf.state_path(isolated)
    first = sf.seed(isolated, sf.PRODUCTS | {"issues/1-a.md": issue_file("product: 1-coduck", "state: todo", body=body)})
    files = (folder / "1-first.md").read_bytes()
    stores = [(files_store(folder), str(folder / "1-first.md")), (coduck_store(), "1-a")]
    monkeypatch.setattr(syncvalues, "form", shouted)

    read = [[(values_of(local)["title"], values_of(local)["text"]) for local in store.read()] for store, _ in stores]
    texts = [store.text(local) for store, local in stores]
    answers = [store.write(local, attribute, value, value) for store, local in stores for attribute, value in (("title", "THE FIRST"), ("text", "ITS TEXT.  \nSECOND LINE."))]
    merged = syncstores.merge_texts("One.\nTwo.\nThree.", "One, here.\nTwo.\nThree.", "One.\nTwo.\nThree, there.")

    assert read == [[("THE FIRST", "ITS TEXT.  \nSECOND LINE."), ("2-SECOND", "NO HEADING HERE.")], [("THE FIRST", "ITS TEXT.  \nSECOND LINE.")]]
    assert texts == ["ITS TEXT.  \nSECOND LINE."] * 2
    assert answers == ["THE FIRST", "ITS TEXT.  \nSECOND LINE."] * 2
    assert ((folder / "1-first.md").read_bytes(), sf.head(where)) == (files, first)
    assert merged == ("ONE, HERE.\nTWO.\nTHREE, THERE.", 0)


def test_both_stores_take_their_key_from_the_sync_config(isolated, tmp_path, monkeypatch):
    """A store's key, which names it in the pairs cache, is the one that syncconfig.store_key gives its sync config,
    so that a store and the cache never name one store in two ways."""
    real = syncconfig.store_key
    monkeypatch.setattr(syncconfig, "store_key", lambda config, repository: f"named:{real(config, repository)}")
    files = replace(BLANK, glob=str(tmp_path / "*.md"), archive=str(tmp_path / "done"))

    keys = [syncstores.store_of(CODUCK, "default").key, syncstores.store_of(files, None).key]

    assert keys == ["named:coduck:default", f"named:files:{tmp_path}/*.md|{tmp_path}/done"]
