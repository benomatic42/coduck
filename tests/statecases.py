"""The cases that products, projects and issues are read and written by (`coduck/issues.py`, and the header's reader
and writer in `coduck/tasks.py`): names, ids and words, titles, what a header reads as, writes of a header field, of
the title and of the text, the short forms of the command line, boards, blocking, the state of a new issue, and the
problems, with a broken set of files that holds one of each way a file can break, and some that do not. Rules 24 and
91 to 95. Lines count from 1. What a header reads as is read from the cases of the Issue File Header Specification,
`stored/issuefile/1/cases.json` of the package, where a new case goes (rule 591)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

F = "-" * 3
HEADER_CASES = Path(__file__).resolve().parents[1] / "src" / "coduck" / "stored" / "issuefile" / "1" / "cases.json"
ISSUE_STATES = "inbox, proposed, todo, in progress, paused, complete, cancelled"


@dataclass(frozen=True)
class Link:
    """A symbolic link in a state tree, which git keeps as a blob of mode 120000 holding its target."""

    target: str


@dataclass(frozen=True)
class Submodule:
    """A submodule in a state tree, which git keeps as an entry of mode 160000 naming a commit."""

    commit: str = "1" * 40


@dataclass(frozen=True)
class EmptyFolder:
    """A folder in a state tree that holds nothing, an empty tree, which plumbing can make and a checkout cannot."""


@dataclass(frozen=True)
class Refused:
    """What a lookup refuses with: its message, and whether it names nothing, which the server answers with 404."""

    message: str
    not_found: bool = False


# title, its words
WORDS = [
    ("Notes on a finished review", "notes-on-a-finished-review"),
    ("CoDuck's page", "coducks-page"),
    ("don’t panic", "dont-panic"),
    ("A diff of 1e5 lines (or more) hangs the page", "a-diff-of-1e5-lines-or-more-hangs-the-page"),
    ("Café crème", "cafe-creme"),
    ("Straße", "strasse"),
    ("ﬁle", "file"),
    ("x²", "x2"),
    ("C++ & Python", "c-python"),
    ("2.10 release", "2-10-release"),
    ("-" * 2 + "edge" + "-" * 2, "edge"),
    ("!!!", ""),
    ("日本語", ""),
    ("Øre", "re"),
    ("A" * 29 + " " + "b" * 30, "a" * 29 + "-" + "b" * 30),
    ("a" * 60, "a" * 60),
    ("a" * 30 + " " + "b" * 30, "a" * 30),
    ("a" * 29 + " " + "b" * 30 + " c", "a" * 29 + "-" + "b" * 30),
    ("x" * 61, ""),
    ("Short " + "x" * 61, "short"),
    (
        "A thread's anchor follows its lines from the commit it was written on to the head of the branch, so that a reader of the review finds it where the code went after a rebase (or two).",
        "a-threads-anchor-follows-its-lines-from-the-commit-it-was",
    ),
]

VALID_NAMES = ["12", "12-a", "r5", "r5-wait", "0", "12-3", "1-a-b-c", "ab12-x9"]
INVALID_NAMES = ["R5", "007", "r05", "12-", "-12", "abc", "12-A", "12_a", "99.comments", "12-ü", "12" + "-" * 2 + "a", "", "12 a", "1-a.md"]
# name, its id
IDS = [("r5-wait", "r5"), ("12-3", "12"), ("12", "12"), ("0", "0"), ("r5", "r5")]

# the names of a kind, the next id
NEXT_IDS = [
    ([], "1"),
    (["1-a", "2-b", "r5-x"], "3"),
    ([f"r{n}" for n in range(1, 61)], "1"),
    (["7", "7-other"], "8"),
    (["9", "10"], "11"),
    (["0"], "1"),
    (["007", "100x"], "1"),
    (["007", "100x", "3-a"], "4"),
]

ISSUE_HEADER = f"{F}\nproduct: 1-a\nstate: todo\n{F}\n"

# name, the text of issues/5-x.md, its title, None where the title is the name
TITLES = [
    ("a heading", ISSUE_HEADER + "# T\n", "T"),
    ("blanks around it", ISSUE_HEADER + "#  T  \n", "T"),
    ("a tab after the hash", ISSUE_HEADER + "#\tT\n", "T"),
    ("a closing run", ISSUE_HEADER + "# T #\n", "T"),
    ("a closing run of several", ISSUE_HEADER + "# T ###  \n", "T"),
    ("a hash at the end of a word", ISSUE_HEADER + "# C#\n", "C#"),
    ("a closing run after a hash", ISSUE_HEADER + "# Fix # #\n", "Fix #"),
    ("three spaces in", ISSUE_HEADER + "   # T\n", "T"),
    ("no space after the hash", ISSUE_HEADER + "#T\n", None),
    ("four spaces in", ISSUE_HEADER + "    # T\n", None),
    ("a heading of level two", ISSUE_HEADER + "## T\n", None),
    ("inside a fence of backticks", ISSUE_HEADER + "```\n# T\n```\n", None),
    ("inside a fence of tildes", ISSUE_HEADER + "~~~ sql\n# T\n~~~\n", None),
    ("inside a fence that never closes", ISSUE_HEADER + "```\n# T\n", None),
    ("after a fence closes", ISSUE_HEADER + "```\n# Not this\n```\n# T\n", "T"),
    ("a fence is closed only by a run at least as long", ISSUE_HEADER + "````\n```\n# Not this\n````\n# T\n", "T"),
    ("a fence three spaces in", ISSUE_HEADER + "   ```\n# Not this\n```\n# T\n", "T"),
    ("a setext heading", ISSUE_HEADER + "T\n=\n", None),
    ("after a paragraph line", ISSUE_HEADER + "Some words first.\n# T\n", "T"),
    ("two headings, the first counts", ISSUE_HEADER + "# First\n\n# Second\n", "First"),
    ("no header: the body starts at line 1", "# T\n", "T"),
    ("a header that never closes: the whole file is the body", f"{F}\nproduct: 1-a\n# T\n", "T"),
    ("an empty heading", ISSUE_HEADER + "# \n", None),
    ("a hash alone", ISSUE_HEADER + "#\n", None),
    ("a closing run alone", ISSUE_HEADER + "# ###\n", None),
    ("no heading at all", ISSUE_HEADER + "Only words.\n", None),
]

# name, the text, the title given, the text written
TITLE_WRITES = [
    ("replace", f"{F}\nstate: todo\n{F}\n# Old\n\nText\n", "New", f"{F}\nstate: todo\n{F}\n# New\n\nText\n"),
    ("insert", f"{F}\nproduct: 1\n{F}\nText\n", "New", f"{F}\nproduct: 1\n{F}\n# New\n\nText\n"),
    ("insert before an empty line", f"{F}\nproduct: 1\n{F}\n\nText\n", "New", f"{F}\nproduct: 1\n{F}\n# New\n\nText\n"),
    ("insert into an empty body", f"{F}\nproduct: 1\n{F}\n", "New", f"{F}\nproduct: 1\n{F}\n# New\n"),
    ("insert into a file with no header", "Text\n", "New", "# New\n\nText\n"),
    ("insert into an empty file", "", "New", "# New\n"),
    ("replace a heading three spaces in, and keep what stands around it", f"{F}\nstate: todo\n{F}\nBefore.\n   # Old #\nAfter.\n", "New", f"{F}\nstate: todo\n{F}\nBefore.\n# New\nAfter.\n"),
    ("a title that ends in a hash", f"{F}\nstate: todo\n{F}\n# Old\n", "Fix #", f"{F}\nstate: todo\n{F}\n# Fix # #\n"),
    ("a title that is a hash", f"{F}\nstate: todo\n{F}\n# Old\n", "#", f"{F}\nstate: todo\n{F}\n# # #\n"),
    ("a heading in a fence is no title", f"{F}\nstate: todo\n{F}\n```\n# Code\n```\n", "New", f"{F}\nstate: todo\n{F}\n# New\n\n```\n# Code\n```\n"),
]

# title, its heading
HEADINGS = [("T", "# T"), ("Fix #", "# Fix # #"), ("#", "# # #"), ("C#", "# C#"), ("a ##", "# a ## #"), ("# x", "# # x"), ("C# and F#", "# C# and F#")]

# name, text, what the header reads as, by the reader in `coduck/tasks.py` and by the page's in `page/core.js` alike.
HEADERS = [(case["name"], case["text"], case["header"]) for case in json.loads(HEADER_CASES.read_text(encoding="utf-8"))["cases"]]

BASE = f"{F}\nproduct: 1-a\nstate: inbox\n{F}\n# T\n"
COMMENT = "<!" + "-" * 2 + " a comment " + "-" * 2 + ">"

# name, the text, the key, the value (None or an empty list for none), the text written
FIELD_WRITES = [
    ("a value in place", f"{F}\nproduct: 1-a\nstate: inbox\nowner: x\n{F}\n# T\n", "state", "todo", f"{F}\nproduct: 1-a\nstate: todo\nowner: x\n{F}\n# T\n"),
    (
        "a list on lines in place, every other line as it was",
        f"{F}\nproduct: '1-a'\nowner: someone  \nlabels:\n  - a\n  - b\nsource: \"found by hand\"\nstate: inbox\n{F}\n# T\n\nText.\n",
        "labels",
        ["a", "c", "d"],
        f"{F}\nproduct: '1-a'\nowner: someone  \nlabels:\n  - a\n  - c\n  - d\nsource: \"found by hand\"\nstate: inbox\n{F}\n# T\n\nText.\n",
    ),
    ("a list in brackets becomes one item per line", f"{F}\nlabels: [a, b]\nstate: inbox\n{F}\n# T\n", "labels", ["a", "b", "c"], f"{F}\nlabels:\n  - a\n  - b\n  - c\nstate: inbox\n{F}\n# T\n"),
    ("a key with nothing after it gains items", f"{F}\nlabels:\nstate: inbox\n{F}\n# T\n", "labels", ["x"], f"{F}\nlabels:\n  - x\nstate: inbox\n{F}\n# T\n"),
    ("an empty list in brackets gains items", f"{F}\nlabels: []\nstate: inbox\n{F}\n# T\n", "labels", ["x"], f"{F}\nlabels:\n  - x\nstate: inbox\n{F}\n# T\n"),
    ("a new list goes before the closing line", BASE, "labels", ["x"], f"{F}\nproduct: 1-a\nstate: inbox\nlabels:\n  - x\n{F}\n# T\n"),
    ("a new value goes before the closing line", BASE, "owner", "someone", f"{F}\nproduct: 1-a\nstate: inbox\nowner: someone\n{F}\n# T\n"),
    ("the last item taken out takes the field", f"{F}\nproduct: 1-a\nlabels:\n  - x\nstate: inbox\n{F}\n# T\n", "labels", [], BASE),
    ("an empty list takes a key with nothing", f"{F}\nproduct: 1-a\nlabels:\nstate: inbox\n{F}\n# T\n", "labels", [], BASE),
    ("None takes a value", f"{F}\nproduct: 1-a\nstate: inbox\nowner: someone\n{F}\n# T\n", "owner", None, BASE),
    ("a header that loses its last field goes", f"{F}\norigin: https://example.test/p\n{F}\n# P\n", "origin", None, "# P\n"),
    ("a file without a header gains one", "# P\n", "origin", "https://example.test/p", f"{F}\norigin: https://example.test/p\n{F}\n# P\n"),
    ("an empty file gains a header", "", "labels", ["x"], f"{F}\nlabels:\n  - x\n{F}\n"),
    ("a field that is not there taken out changes nothing", BASE, "owner", None, BASE),
    (
        "the last field taken out keeps an empty header before a line of three hyphens in the text",
        f"{F}\norigin: https://old.example\n{F}\n{F}\norigin: https://body.example\n{F}\nbody\n",
        "origin",
        None,
        f"{F}\n{F}\n{F}\norigin: https://body.example\n{F}\nbody\n",
    ),
    ("the last field taken out keeps an empty header before three hyphens and a carriage return", f"{F}\norigin: https://old.example\n{F}\n{F}\r\nbody\n", "origin", None, f"{F}\n{F}\n{F}\r\nbody\n"),
    ("an item in double quotes", BASE, "labels", ['"x"'], f"{F}\nproduct: 1-a\nstate: inbox\nlabels:\n  - '\"x\"'\n{F}\n# T\n"),
    ("an item with a blank first", BASE, "labels", [" a"], f"{F}\nproduct: 1-a\nstate: inbox\nlabels:\n  - \" a\"\n{F}\n# T\n"),
    ("an item in single quotes", BASE, "labels", ["'x'"], f"{F}\nproduct: 1-a\nstate: inbox\nlabels:\n  - \"'x'\"\n{F}\n# T\n"),
    ("a value that opens a bracket", BASE, "owner", "[x]", f"{F}\nproduct: 1-a\nstate: inbox\nowner: \"[x]\"\n{F}\n# T\n"),
    ("an item that opens a bracket needs no quotes", BASE, "labels", ["[x]"], f"{F}\nproduct: 1-a\nstate: inbox\nlabels:\n  - [x]\n{F}\n# T\n"),
    ("a value with a quote at one end alone needs none", BASE, "owner", "\"x'", f"{F}\nproduct: 1-a\nstate: inbox\nowner: \"x'\n{F}\n# T\n"),
    (
        "the body stays, comments and lines of three hyphens in it",
        f"{F}\nstate: inbox\n{F}\n# T\n\n{COMMENT}\n\n{F}\nstate: not this one\n{F}\n",
        "state",
        "todo",
        f"{F}\nstate: todo\n{F}\n# T\n\n{COMMENT}\n\n{F}\nstate: not this one\n{F}\n",
    ),
]

# A value or an item that the header writer must quote, or leave as it is, so that the reader gives it back.
SCALARS_READ_BACK = ['"x"', "'x'", " a", "a ", "\ta", "a\t", " ", "[x]", "[", '"', "'", '""', "''", "\"x'", "'x\"", 'a"b', "#x", "*x", "- x", "x: y", ' "x" ', "\"x ", " x'", "a, b"]
ITEMS_READ_BACK = ['"x"', "'x'", " a", "a ", "\ta", "[x]", '"', "'", "\"x'", "#x", "- x", "x, y", ' "x" ', "]"]

TEXT_HEADER = f"{F}\nstate: todo\n{F}\n"

# name, the text, the new text, the text written
TEXT_WRITES = [
    ("a new text", TEXT_HEADER + "# T\n\nOld text.\n\nMore of it.\n", "New text.\n", TEXT_HEADER + "# T\n\nNew text.\n"),
    ("newlines around the new text are dropped", TEXT_HEADER + "# T\n\nOld text.\n", "\n\nNew text.\n\nIts second paragraph.\n\n\n", TEXT_HEADER + "# T\n\nNew text.\n\nIts second paragraph.\n"),
    ("an empty text", TEXT_HEADER + "# T\n\nOld text.\n", "", TEXT_HEADER + "# T\n"),
    ("a text of blanks is empty", TEXT_HEADER + "# T\n\nOld text.\n", "  \n\t\n", TEXT_HEADER + "# T\n"),
    ("a text where there was none", TEXT_HEADER + "# T\n", "New text.", TEXT_HEADER + "# T\n\nNew text.\n"),
    ("the text before the title stays", TEXT_HEADER + "Before.\n\n# T\nOld text.\n", "New text.", TEXT_HEADER + "Before.\n\n# T\n\nNew text.\n"),
    ("a file with no header", "# P\n\nOld text.\n", "New text.", "# P\n\nNew text.\n"),
]

# name, the kind, the names of that kind, the text given, the name it gives or how it is refused
LOOKUPS = [
    ("the exact name before an id", "issue", ["7", "7-other-words"], "7", "7"),
    ("an id", "issue", ["19-x"], "19", "19-x"),
    ("a full name", "issue", ["19", "19-x"], "19-x", "19-x"),
    ("the words", "issue", ["19-x", "20-y"], "x", "19-x"),
    ("the words of a name whose id has letters", "issue", ["r5-wait-never-returns"], "wait-never-returns", "r5-wait-never-returns"),
    ("an id before the words of another", "issue", ["5-x", "6-5"], "5", "5-x"),
    ("an id held by two", "issue", ["19-a", "19-b"], "19", Refused("issue 19 is the id of 19-a and 19-b; name the issue in full")),
    ("an id held by three", "issue", ["19-a", "19-b", "19-c"], "19", Refused("issue 19 is the id of 19-a, 19-b and 19-c; name the issue in full")),
    ("words held by two", "product", ["1-coduck", "3-coduck"], "coduck", Refused("coduck is the words of 1-coduck and 3-coduck; name the product in full")),
    ("an id in capitals", "issue", ["r5-x"], "R5", Refused("there is no issue R5", not_found=True)),
    ("a path", "issue", ["19-x"], "issues/19-x.md", Refused("there is no issue issues/19-x.md", not_found=True)),
    ("a part of the words", "issue", ["19-wait-never-returns"], "wait", Refused("there is no issue wait", not_found=True)),
    ("nothing of the kind", "project", [], "1", Refused("there is no project 1", not_found=True)),
]

# name, issues by name as (state, children), the project's issues, the board drawn: a row is its name and its marks,
# then its rows in parentheses
BOARDS = [
    ("order", {"1-a": ("todo", []), "2-b": ("inbox", []), "3-c": ("complete", [])}, ["2-b", "1-a", "3-c"], "2-b, 1-a, 3-c"),
    ("nesting", {"1-a": ("todo", ["4-d", "5-e"]), "4-d": ("todo", []), "5-e": ("paused", [])}, ["1-a"], "1-a(4-d, 5-e)"),
    ("deeper nesting", {"1-a": ("todo", ["4-d"]), "4-d": ("todo", ["5-e"]), "5-e": ("todo", [])}, ["1-a"], "1-a(4-d(5-e))"),
    ("a loop", {"8-loop-a": ("inbox", ["9-loop-b"]), "9-loop-b": ("inbox", ["8-loop-a"])}, ["8-loop-a"], "8-loop-a(9-loop-b(8-loop-a loop))"),
    ("its own child", {"5-e": ("todo", ["5-e"])}, ["5-e"], "5-e(5-e loop)"),
    ("shown twice", {"1-a": ("todo", ["2-b"]), "2-b": ("todo", [])}, ["1-a", "2-b"], "1-a(2-b), 2-b repeat"),
    ("a repeat has no children", {"1-a": ("todo", ["2-b"]), "2-b": ("todo", ["3-c"]), "3-c": ("todo", [])}, ["1-a", "2-b"], "1-a(2-b(3-c)), 2-b repeat"),
    ("a name twice in one list", {"1-a": ("todo", [])}, ["1-a", "1-a"], "1-a"),
    ("a name that leads nowhere", {}, ["999-x"], "999-x missing"),
    ("a child that leads nowhere", {"1-a": ("todo", ["999-x"])}, ["1-a"], "1-a(999-x missing)"),
]

# name, issues by name as (state, blocked-by); None for an issue whose header cannot be read; the issue, whether it is
# blocked
BLOCKING = [
    ("an open blocker", {"1-x": ("todo", ["2-y"]), "2-y": ("in progress", [])}, "1-x", True),
    ("a blocker in the inbox", {"1-x": ("todo", ["2-y"]), "2-y": ("inbox", [])}, "1-x", True),
    ("a complete blocker", {"1-x": ("todo", ["2-y"]), "2-y": ("complete", [])}, "1-x", False),
    ("a cancelled blocker", {"1-x": ("todo", ["2-y"]), "2-y": ("cancelled", [])}, "1-x", False),
    ("one of two blockers open", {"1-x": ("todo", ["2-y", "3-z"]), "2-y": ("complete", []), "3-z": ("paused", [])}, "1-x", True),
    ("a name that leads nowhere", {"1-x": ("todo", ["999-x"])}, "1-x", False),
    ("an issue that cannot be read", {"1-x": ("todo", ["i1-no-state"]), "i1-no-state": None}, "1-x", False),
    ("two that block each other, the first", {"1-x": ("todo", ["2-y"]), "2-y": ("todo", ["1-x"])}, "1-x", True),
    ("two that block each other, the second", {"1-x": ("todo", ["2-y"]), "2-y": ("todo", ["1-x"])}, "2-y", True),
    ("one that blocks itself", {"1-x": ("todo", ["1-x"])}, "1-x", True),
    ("nothing blocks it", {"1-x": ("todo", [])}, "1-x", False),
    ("a closed issue with an open blocker", {"1-x": ("complete", ["2-y"]), "2-y": ("todo", [])}, "1-x", True),
]

# name, what `issues new` is given besides its title (project 1-p and issue 1-a exist), the state it is made in
NEW_STATE = [
    ("nothing", ["-p", "1-coduck"], "inbox"),
    ("a project", ["-i", "1"], "proposed"),
    ("a parent", ["-c", "1"], "proposed"),
    ("a state and a project", ["-s", "todo", "-i", "1"], "todo"),
    ("a state of two words", ["-p", "1-coduck", "-s", "in progress"], "in progress"),
    ("a closed state", ["-p", "1-coduck", "-s", "complete"], "complete"),
]
# name, the body of POST /api/issues besides its title, the state it is made in
NEW_STATE_API = [
    ("nothing", {"product": "1-coduck"}, "inbox"),
    ("a project", {"projects": ["1-p"]}, "proposed"),
    ("a parent", {"parents": ["1-a"]}, "proposed"),
    ("a state and a project", {"projects": ["1-p"], "state": "todo"}, "todo"),
]
UNKNOWN_ISSUE_STATE = f'"done" is no state of an issue; a state is one of {ISSUE_STATES}'
UNKNOWN_PROJECT_STATE = '"active" is no state of a project; a state is open or closed'

NO_RULE = "the name follows no rule: a file here is named by an id, as 12 or r5, alone or with a hyphen and words of a to z and digits joined by single hyphens, and .md"
HINT = ": a reference holds the whole name, as 2-another-valid-issue"

# A broken set of files: one of each way a file of the state repository can break, and some that look broken and do
# not, with the state repository's file format.
BROKEN = {
    "format": "1\n",
    "issues/007-leading-zeros.md": f"{F}\nproduct: 1-a-product\nstate: inbox\n{F}\n# Leading zeros\n\nThis file has a name with leading zeros, which is invalid.\n",
    "issues/1-a-valid-issue.md": f"{F}\nproduct: 1-a-product\nstate: inbox\n{F}\n# A valid issue\n\nThis is a valid issue for testing.\n",
    "issues/10-unlisted-label.md": f"{F}\nproduct: 1-a-product\nstate: inbox\nlabels:\n  - unlisted-label\n{F}\n# Issue with unlisted label\n\nThis issue has a label that is not in the product's labels list. This is OK.\n",
    "issues/2-another-valid-issue.md": f"{F}\nproduct: 1-a-product\nstate: todo\n{F}\n# Another valid issue\n\nThis is another valid issue for testing.\n",
    "issues/2025/i10-in-subfolder.md": f"{F}\nproduct: 1-a-product\nstate: inbox\n{F}\n# Issue in subfolder\n\nThis issue is in a subfolder, which is not allowed.\n",
    "issues/7-other-words.md": f"{F}\nproduct: 1-a-product\nstate: inbox\n{F}\n# Same ID example 2\n\nThis file also has ID 7. Having the same ID as another file is OK.\n",
    "issues/7.md": f"{F}\nproduct: 1-a-product\nstate: inbox\n{F}\n# Same ID example 1\n\nThis file has ID 7. It's valid even if another file with ID 7 exists.\n",
    "issues/8-loop-a.md": f"{F}\nproduct: 1-a-product\nstate: inbox\nchildren:\n  - 9-loop-b\n{F}\n# Loop A\n\nThis issue has 9-loop-b as a child, which has this as a child. Circular references are OK.\n",
    "issues/9-loop-b.md": f"{F}\nproduct: 1-a-product\nstate: inbox\nchildren:\n  - 8-loop-a\n{F}\n# Loop B\n\nThis issue has 8-loop-a as a child, which has this as a child. Circular references are OK.\n",
    "issues/99.comments.md": "# Comments on 99\n\n## 2026-12-01\n\nThis comments file is for issue 99, which does not exist.\n",
    "issues/i1-no-state.md": f"{F}\nproduct: 1-a-product\n{F}\n# Issue without state\n\nThis issue is missing the required state field.\n",
    "issues/i2-unknown-state.md": f"{F}\nproduct: 1-a-product\nstate: active\n{F}\n# Issue with unknown state\n\nThis issue has an invalid state 'active'.\n",
    "issues/i3-no-product.md": f"{F}\nstate: inbox\n{F}\n# Issue without product\n\nThis issue is missing the required product field.\n",
    "issues/i4-product-not-found.md": f"{F}\nproduct: 999-nonexistent-product\nstate: inbox\n{F}\n# Issue with nonexistent product\n\nThis issue references a product that does not exist.\n",
    "issues/i5-duplicate-field.md": f"{F}\nproduct: 1-a-product\nstate: inbox\nstate: todo\n{F}\n# Issue with duplicate field\n\nThis issue has the state field twice.\n",
    "issues/i6-empty-line-in-header.md": f"{F}\nproduct: 1-a-product\n\nstate: inbox\n{F}\n# Issue with empty line in header\n\nThis issue has an empty line in its header.\n",
    "issues/i7-bare-id-reference.md": f"{F}\nproduct: 1-a-product\nstate: inbox\nblocked-by:\n  - 2\n{F}\n# Issue with bare id reference\n\nThis issue references issue 2 by bare id, which names nothing.\n",
    "issues/i8-wrong-words-reference.md": f"{F}\nproduct: 1-a-product\nstate: inbox\nblocked-by:\n  - 2-wrong-words\n{F}\n# Issue with wrong words reference\n\nThis issue references 2-wrong-words, which names nothing (the real issue is 2-another-valid-issue).\n",
    "issues/i9-nonexistent-reference.md": f"{F}\nproduct: 1-a-product\nstate: inbox\nblocked-by:\n  - 999-does-not-exist\n{F}\n# Issue with nonexistent reference\n\nThis issue references an issue that does not exist.\n",
    "issues/notes.md": f"{F}\nproduct: 1-a-product\nstate: inbox\n{F}\n# Notes\n\nThis file has a name that follows no rule (no id).\n",
    "products/1-a-product.md": f"{F}\norigin: https://github.com/example/product\nlabels:\n  - bug\n  - feature\n  - custom-label\n{F}\n# A product\n\nThis is a valid product for testing.\n",
    "products/2-no-header.md": "# Product with no header\n\nThis product file has no header at all, which is valid. The title comes from the heading.\n",
    "projects/1-a-project.md": f"{F}\nproduct: 1-a-product\nstate: open\nissues:\n  - 1-a-valid-issue\n  - 2-another-valid-issue\n{F}\n# A project\n\nThis is a valid project for testing.\n",
    "projects/p1-no-state.md": f"{F}\nproduct: 1-a-product\nissues:\n  - 1-a-valid-issue\n{F}\n# Project without state\n\nThis project is missing the required state field.\n",
    "projects/p2-unknown-state.md": f"{F}\nproduct: 1-a-product\nstate: active\nissues:\n  - 1-a-valid-issue\n{F}\n# Project with unknown state\n\nThis project has an invalid state 'active'. Projects can only be 'open' or 'closed'.\n",
}

# Every problem of the broken set, as `coduck problems` prints it, in its order.
BROKEN_PROBLEMS = [
    f"issues/007-leading-zeros.md: {NO_RULE}",
    "issues/2025/: a folder inside issues/, which holds files alone; CoDuck reads nothing in it",
    f"issues/99.comments.md: {NO_RULE}",
    "issues/i1-no-state.md:1: the header has no state",
    f"issues/i2-unknown-state.md:3: \"active\" is no state; an issue's state is one of {ISSUE_STATES}",
    "issues/i3-no-product.md:1: the header has no product",
    "issues/i4-product-not-found.md:2: product names 999-nonexistent-product, which is no product",
    "issues/i5-duplicate-field.md:4: the field state appears twice",
    "issues/i6-empty-line-in-header.md:3: an empty line inside the header",
    f"issues/i7-bare-id-reference.md:5: blocked-by names 2, which is no issue{HINT}",
    f"issues/i8-wrong-words-reference.md:5: blocked-by names 2-wrong-words, which is no issue{HINT}",
    "issues/i9-nonexistent-reference.md:5: blocked-by names 999-does-not-exist, which is no issue",
    f"issues/notes.md: {NO_RULE}",
    "projects/p1-no-state.md:1: the header has no state",
    "projects/p2-unknown-state.md:3: \"active\" is no state; a project's state is open or closed",
]
# The kind and the name of the thing each problem of the broken set belongs to; a problem of the repository belongs
# to none.
BROKEN_OWNERS = [
    (None, None),
    (None, None),
    (None, None),
    ("issue", "i1-no-state"),
    ("issue", "i2-unknown-state"),
    ("issue", "i3-no-product"),
    ("issue", "i4-product-not-found"),
    ("issue", "i5-duplicate-field"),
    ("issue", "i6-empty-line-in-header"),
    ("issue", "i7-bare-id-reference"),
    ("issue", "i8-wrong-words-reference"),
    ("issue", "i9-nonexistent-reference"),
    (None, None),
    ("project", "p1-no-state"),
    ("project", "p2-unknown-state"),
]
# The group of each problem of the broken set, in its order.
BROKEN_GROUPS = ["stray", "stray", "stray", "field", "state", "field", "product", "header", "header", "reference", "reference", "reference", "stray", "field", "state"]
# What each problem of the broken set is about, in its order: its field, and the name as written that leads nowhere.
BROKEN_ABOUT = [
    {},
    {},
    {},
    {"field": "state"},
    {"field": "state"},
    {"field": "product"},
    {"field": "product", "ref": "999-nonexistent-product"},
    {"field": "state"},
    {},
    {"field": "blocked-by", "ref": "2"},
    {"field": "blocked-by", "ref": "2-wrong-words"},
    {"field": "blocked-by", "ref": "999-does-not-exist"},
    {},
    {"field": "state"},
    {"field": "state"},
]
# Every group a problem can be of, each the group of a row of PROBLEMS below.
# The last is the group of a review ref of the state repository that CoDuck cannot read, which no file is.
GROUPS = ["unreadable", "header", "field", "state", "product", "reference", "stray", "repository", "review"]
# The things of the broken set that use no field, and the things that do although a problem shows on them.
BROKEN_UNUSABLE = {
    "issue": ["i1-no-state", "i2-unknown-state", "i3-no-product", "i5-duplicate-field", "i6-empty-line-in-header"],
    "project": ["p1-no-state", "p2-unknown-state"],
    "product": [],
}
BROKEN_USABLE = {
    "issue": ["1-a-valid-issue", "10-unlisted-label", "2-another-valid-issue", "7", "7-other-words", "8-loop-a", "9-loop-b", "i4-product-not-found", "i7-bare-id-reference", "i8-wrong-words-reference", "i9-nonexistent-reference"],
    "project": ["1-a-project"],
    "product": ["1-a-product", "2-no-header"],
}

GOOD_ISSUE = f"{F}\nproduct: 1-a\nstate: todo\n{F}\n# X\n"

# name, files besides products/1-a.md and format, the problems of the whole repository, in their order, and the group
# of each
PROBLEMS = [
    ("an issue without a header", {"issues/5-x.md": "# X\n"}, ["issues/5-x.md:1: an issue's file opens with a header: its fields between two lines of three hyphens"], ["header"]),
    ("a project without a header", {"projects/5-x.md": "# X\n"}, ["projects/5-x.md:1: a project's file opens with a header: its fields between two lines of three hyphens"], ["header"]),
    ("a product without a header is no problem", {"products/5-x.md": "# X\n"}, [], []),
    ("an empty product is no problem", {"products/5-x.md": ""}, [], []),
    ("a header that never closes", {"issues/5-x.md": f"{F}\nproduct: 1-a\nstate: todo\n\n# X\n"}, ["issues/5-x.md:1: the header that opens here is never closed by a second line of three hyphens"], ["header"]),
    ("a product whose header never closes", {"products/5-x.md": f"{F}\norigin: https://example.test/x\n# X\n"}, ["products/5-x.md:1: the header that opens here is never closed by a second line of three hyphens"], ["header"]),
    ("Windows line endings", {"issues/5-x.md": GOOD_ISSUE.replace("\n", "\r\n")}, ["issues/5-x.md:1: the file has Windows line endings, and a header needs lines that end in a line feed alone"], ["header"]),
    ("a comment in the header", {"issues/5-x.md": f"{F}\nproduct: 1-a\n# the state\nstate: todo\n{F}\n# X\n"}, ["issues/5-x.md:3: a comment, which the header does not take"], ["header"]),
    ("an indented line", {"projects/5-x.md": f"{F}\nproduct: 1-a\nstate: open\nreview:\n  number: 3\n{F}\n# X\n"}, ["projects/5-x.md:5: an indented line that is no list item"], ["header"]),
    ("words that are no field", {"products/5-x.md": f"{F}\njust some words\n{F}\n# X\n"}, ["products/5-x.md:2: not a field in the form key: value"], ["header"]),
    ("a list that never closes", {"issues/5-x.md": f"{F}\nproduct: 1-a\nstate: todo\nlabels: [a, b\n{F}\n# X\n"}, ["issues/5-x.md:4: a list that opens with [ and never closes"], ["header"]),
    ("no product", {"projects/5-x.md": f"{F}\nstate: open\n{F}\n# X\n"}, ["projects/5-x.md:1: the header has no product"], ["field"]),
    ("an empty state", {"issues/5-x.md": f"{F}\nproduct: 1-a\nstate:\n{F}\n# X\n"}, ["issues/5-x.md:1: the header has no state"], ["field"]),
    ("an empty list for the product", {"issues/5-x.md": f"{F}\nproduct: []\nstate: todo\n{F}\n# X\n"}, ["issues/5-x.md:1: the header has no product"], ["field"]),
    ("a list for the state", {"issues/5-x.md": f"{F}\nproduct: 1-a\nstate: [todo, paused]\n{F}\n# X\n"}, ["issues/5-x.md:3: state takes one value"], ["field"]),
    ("a list for the product", {"projects/5-x.md": f"{F}\nproduct:\n  - 1-a\n  - 2-b\nstate: open\n{F}\n# X\n"}, ["projects/5-x.md:2: product takes one value"], ["field"]),
    ("a list for the origin", {"products/5-x.md": f"{F}\norigin: [https://a.test/x, https://b.test/x]\n{F}\n# X\n"}, ["products/5-x.md:2: origin takes one value"], ["field"]),
    ("a state of no issue", {"issues/5-x.md": f"{F}\nproduct: 1-a\nstate: done\n{F}\n# X\n"}, [f'issues/5-x.md:3: "done" is no state; an issue\'s state is one of {ISSUE_STATES}'], ["state"]),
    ("a state of no project", {"projects/5-x.md": f"{F}\nproduct: 1-a\nstate: todo\n{F}\n# X\n"}, ['projects/5-x.md:3: "todo" is no state; a project\'s state is open or closed'], ["state"]),
    ("a field twice", {"projects/5-x.md": f"{F}\nproduct: 1-a\nstate: open\nproduct: 1-a\n{F}\n# X\n"}, ["projects/5-x.md:4: the field product appears twice"], ["header"]),
    ("a product of a project that names nothing", {"projects/5-x.md": f"{F}\nproduct: 99-p\nstate: open\n{F}\n# X\n"}, ["projects/5-x.md:2: product names 99-p, which is no product"], ["product"]),
    ("children that name nothing", {"issues/5-x.md": f"{F}\nproduct: 1-a\nstate: todo\nchildren:\n  - 99-gone\n{F}\n# X\n"}, ["issues/5-x.md:5: children names 99-gone, which is no issue"], ["reference"]),
    ("issues of a project that name nothing", {"projects/5-x.md": f"{F}\nproduct: 1-a\nstate: open\nissues: [99-gone]\n{F}\n# X\n"}, ["projects/5-x.md:4: issues names 99-gone, which is no issue"], ["reference"]),
    ("a product is no issue", {"issues/5-x.md": f"{F}\nproduct: 1-a\nstate: todo\nblocked-by:\n  - 1-a\n{F}\n# X\n"}, ["issues/5-x.md:5: blocked-by names 1-a, which is no issue"], ["reference"]),
    (
        "a name twice in one list",
        {"issues/5-x.md": f"{F}\nproduct: 1-a\nstate: todo\nchildren:\n  - 6-y\n  - 6-y\n{F}\n# X\n", "issues/6-y.md": GOOD_ISSUE},
        ["issues/5-x.md:6: children names 6-y twice; it counts once, at its first place"],
        ["reference"],
    ),
    ("a review twice", {"projects/5-x.md": f"{F}\nproduct: 1-a\nstate: open\nreviews: [4-r, 4-r]\n{F}\n# X\n"}, ["projects/5-x.md:4: reviews names 4-r twice; it counts once, at its first place"], ["reference"]),
    ("a review that is not here is no problem", {"issues/5-x.md": f"{F}\nproduct: 1-a\nstate: todo\nreviews:\n  - 4-r\n{F}\n# X\n"}, [], []),
    (
        "a pull request in another form",
        {"issues/5-x.md": f"{F}\nproduct: 1-a\nstate: todo\npull-requests:\n  - example/coduck#1\n  - #136\n{F}\n# X\n"},
        ['issues/5-x.md:6: "#136" is no pull request in the form owner/repo#N'],
        ["field"],
    ),
    ("a file with a NUL byte", {"issues/5-x.md": GOOD_ISSUE.encode() + b"\0"}, ["issues/5-x.md: the file is no text: it holds a NUL byte"], ["unreadable"]),
    ("a file that is not UTF-8", {"issues/5-x.md": GOOD_ISSUE.encode() + b"caf\xe9\n"}, ["issues/5-x.md: the file is no text: it is not UTF-8"], ["unreadable"]),
    ("a link", {"issues/5-x.md": Link("6-y.md"), "issues/6-y.md": GOOD_ISSUE}, ["issues/5-x.md: the file is no plain file but a link"], ["unreadable"]),
    ("a submodule", {"products/5-x.md": Submodule()}, ["products/5-x.md: the file is no plain file but a submodule"], ["unreadable"]),
    ("a file of another suffix", {"issues/5-x.txt": GOOD_ISSUE}, [f"issues/5-x.txt: {NO_RULE}"], ["stray"]),
    ("a folder", {"projects/old/5-x.md": GOOD_ISSUE}, ["projects/old/: a folder inside projects/, which holds files alone; CoDuck reads nothing in it"], ["stray"]),
    ("an empty folder with the name of a file", {"issues/5-x.md": EmptyFolder()}, ["issues/5-x.md/: a folder inside issues/, which holds files alone; CoDuck reads nothing in it"], ["stray"]),
    ("an empty header before three hyphens in the text is no problem", {"products/5-x.md": f"{F}\n{F}\n{F}\norigin: x y\n{F}\n# X\n"}, [], []),
    ("issues is no folder", {"issues": "x\n"}, ["issues: issues is no folder, so CoDuck reads no issues"], ["repository"]),
    ("files at the top that CoDuck does not know", {".github/workflows/x.yml": "on: push\n", "notes.txt": "x\n", "README.md": "# Mine\n"}, [], []),
]
