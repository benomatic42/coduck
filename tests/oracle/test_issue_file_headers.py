"""Rules 590 to 593: the form of a header is a specification of its own, the Issue File Header Specification, the
page docs/headers.md, which coduck docs headers prints and coduck docs lists; its cases ship in the package as
stored/issuefile/1/cases.json, which holds every case of the table HEADERS of tests/statecases.py, read from it, on
which test_state_cases.py holds the reader of the command and test_page_headers.py the reader of the page, with the
cases whose header by the words of the specification neither reader gives, each an expected failure here, and the
files that are no text beside them; header.schema.json there, the schema the page shows as the file holds it, is a
JSON Schema of draft 2020-12 that takes three headers and refuses ten; and the installed package holds the two files
byte for byte and prints the page."""

import base64
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from test_page_headers import READ
from test_state_cases import as_read

import gitfixtures as g
import statecases as cases
from coduck import tasks
from runfixtures import REAL_UV

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "docs" / "headers.md"
STORED = ROOT / "src" / "coduck" / "stored" / "issuefile" / "1"
SCHEMA = STORED / "header.schema.json"
CASES = STORED / "cases.json"
IN_THE_PACKAGE = "stored/issuefile/1"
F = "-" * 3
DOUBLE = "-" * 2
TITLE = "Issue File Header Specification"
PARTS = ["The file", "Where the header is", "The lines of a header", "What is an error", "The fields", "How CoDuck writes a header", "It is not YAML", "The cases"]
GRAMMAR = ['field      = key ":" [ " " rest ]', 'key        = letter *( letter / digit / "-" )', 'item line  = "  - " item']
# What CoDuck calls each error, as the page lists them; KEY stands for the key of the field.
NO_TEXT = "a file that is no text"
WINDOWS = "Windows line endings"
NEVER_CLOSED = "a header that is never closed"
OF_A_LINE = [
    "an empty line inside the header",
    "a comment, which the header does not take",
    "an indented line that is no list item",
    "not a field in the form key: value",
    "the field KEY appears twice",
    "a list that opens with [ and never closes",
]
WHYS = ["it holds a NUL byte", "it is not UTF-8"]
JSON_BLOCK = re.compile(r"^```json\n(.*?)^```$", re.MULTILINE | re.DOTALL)
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
TWICE = re.compile(r"the field [A-Za-z][A-Za-z0-9-]* appears twice")
# The cases whose header by the words of the specification neither reader gives, each with what the readers do.
UNMET = {
    "blanks alone between the brackets are one empty item": "both readers drop the blanks between the brackets before they split at the commas, and read an empty list",
    "two spaces, a hyphen, a space and nothing is an item line with an empty item": "both readers take an item line only where its item holds a character, and call the line an indented line that is no list item",
}
EACH_UNMET = [pytest.param(name, id=name, marks=pytest.mark.xfail(strict=True, raises=AssertionError, reason=why)) for name, why in UNMET.items()]


def header(*lines: str) -> str:
    return "\n".join([F, *lines, F, "", "# Title", ""])


# name, the text of a file, and for one the schema refuses the place of the one thing wrong and the rule it breaks
TAKEN = [
    ("a state alone", header("state: todo")),
    ("every field the schema names", header("state: in progress", "labels:", "  - defect", "  - search", "assignees: [ada, grace]", "milestone: 1.8.0", "twin: octo/widgets#12")),
    ("other fields as one text and as a list, and a list with no items", header("state: todo", "product: 1-lantern", "children:", "  - 2-a-part", "labels: []", "assignees:")),
]
REFUSED = [
    ("no header", "# Title\n\nstate: todo\n", [], "required"),
    ("no state", header("labels: [defect]"), [], "required"),
    ("an empty state", header('state: ""'), ["state"], "minLength"),
    ("a state that is a list", header("state: [todo]"), ["state"], "type"),
    ("labels as one text", header("state: todo", "labels: defect"), ["labels"], "type"),
    ("a label twice", header("state: todo", "labels: [defect, search, defect]"), ["labels"], "uniqueItems"),
    ("an empty label", header("state: todo", "labels: [defect, ]"), ["labels", 1], "minLength"),
    ("an empty milestone", header("state: todo", "milestone: ''"), ["milestone"], "minLength"),
    ("a twin without a number", header("state: todo", "twin: octo/widgets"), ["twin"], "pattern"),
    ("a twin as an address", header("state: todo", "twin: https://example.test/octo/widgets/issues/12"), ["twin"], "pattern"),
]


def stored_cases() -> dict:
    return json.loads(CASES.read_text(encoding="utf-8"))


def unmet(name: str) -> dict:
    return next(case for case in stored_cases()["unmet"] if case["name"] == name)


def schema() -> dict:
    return json.loads(SCHEMA.read_text(encoding="utf-8"))


def headings(text: str, level: int) -> list[str]:
    """The headings of one level of a Markdown text, outside its fenced blocks."""
    outside = re.sub(r"^```.*?^```$", "", text, flags=re.MULTILINE | re.DOTALL)
    return re.findall(rf"^{'#' * level} (.+)$", outside, re.MULTILINE)


def fields_of(text: str) -> dict:
    """The fields of a file as data, which the schema is given: a field of one value as a string and a list as a list
    of strings, and no field of a file without a header that reads."""
    read = tasks.parse_header(text)
    return {field.key: field.value if field.items is None else list(field.items) for field in read.fields} if read.ok else {}


def broken(text: str) -> list[tuple[list, str]]:
    """Each rule of the schema that the fields of a file break, as the place of the value and the rule's keyword."""
    return sorted((list(error.absolute_path), str(error.validator)) for error in Draft202012Validator(schema()).iter_errors(fields_of(text)))


def test_the_page_is_the_issue_file_header_specification():
    """Rule 590: the page has the parts of the specification in their order, the grammar of a line, what CoDuck calls
    each error, the schema as the file of the package holds it, character for character, the two files by their path
    in the package and each part of the cases file by its name; the index of the pages and the reference's part on the
    format lead to it."""
    page = PAGE.read_text(encoding="utf-8")
    index = (ROOT / "docs" / "index.md").read_text(encoding="utf-8")
    reference = (ROOT / "docs" / "reference.md").read_text(encoding="utf-8")
    the_format = reference.partition("\n### The format, version 1\n")[2].partition("\n### ")[0]
    shown = JSON_BLOCK.findall(page)

    assert page.split("\n", 1)[0] == f"# {TITLE}"
    assert headings(page, 2) == PARTS
    assert [line for line in GRAMMAR if line not in page.split("\n")] == []
    assert [words for words in (NO_TEXT, WINDOWS, NEVER_CLOSED, *OF_A_LINE) if words not in page] == []
    assert shown == [SCHEMA.read_text(encoding="utf-8")]
    assert [name for name in (f"{IN_THE_PACKAGE}/header.schema.json", f"{IN_THE_PACKAGE}/cases.json") if name not in page] == []
    assert [part for part in stored_cases() if f"`{part}`" not in page] == []
    assert "headers.md" in LINK.findall(index)
    assert the_format and "headers.md" in LINK.findall(the_format)


def test_docs_prints_the_specification_and_lists_it(coduck, tmp_path):
    """Rule 590: coduck docs headers prints the page as docs/ holds it, and coduck docs lists it with its title."""
    printed = coduck(tmp_path, "docs", "headers")
    listed = coduck(tmp_path, "docs", "-j")

    assert (printed.status, printed.err) == (0, "")
    assert printed.out == PAGE.read_text(encoding="utf-8")
    assert (listed.status, listed.err) == (0, "")
    assert {"name": "headers", "title": TITLE} in json.loads(listed.out)


def test_the_cases_of_the_package_are_the_cases_both_readers_are_tested_on():
    """Rule 591: the file holds its format, the cases, the cases neither reader gives and the files that are no text,
    and nothing else; the table HEADERS is its cases, each a name, a text and the header a reader gives, in the
    file's order; the cases neither reader gives have that form, are the ones named here, and none of their texts is
    the text of a case; and no name stands twice."""
    stored = stored_cases()
    names = [case["name"] for case in (*stored["cases"], *stored["unmet"], *stored["files"])]
    texts = {case["text"] for case in stored["cases"]}

    assert list(stored) == ["format", "cases", "unmet", "files"]
    assert stored["format"] == 1
    assert [sorted(case) for case in (*stored["cases"], *stored["unmet"]) if sorted(case) != ["header", "name", "text"]] == []
    assert [(case["name"], case["text"], case["header"]) for case in stored["cases"]] == cases.HEADERS
    assert [case["name"] for case in stored["unmet"]] == list(UNMET)
    assert [case["name"] for case in stored["unmet"] if case["text"] in texts] == []
    assert sorted(name for name in set(names) if names.count(name) > 1) == []


@pytest.mark.parametrize("name", EACH_UNMET)
def test_the_command_reads_a_header_as_the_specification_says(name):
    """Rule 591: the reader of the command gives the header that the words of the specification give, also for a
    case that neither reader gives today."""
    case = unmet(name)

    assert as_read(tasks.parse_header(case["text"])) == case["header"]


@pytest.mark.parametrize("name", EACH_UNMET)
def test_the_page_reads_a_header_as_the_specification_says(name, repo, coduck, note, server, tab):
    """Rule 591: the reader of the page gives the header that the words of the specification give, also for a case
    that neither reader gives today."""
    case = unmet(name)
    review = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    tab.goto(server.url(f"/reviews/{review}"))
    tab.wait_for_function("() => window.CoDuck")

    assert tab.evaluate(READ, [case["text"]]) == [case["header"]]


def test_a_case_says_what_a_reader_gives_in_one_shape():
    """Rule 591: the header of a case is what a reader gives of its text: whether the file has a header, whether one
    is never closed, whether the file has Windows line endings, whether the header reads, its fields, each a key and
    its line with one value or a list of items, and its problems, each a line and what CoDuck calls it. A file is at
    most one of the three, a header that reads has no problem, and only a file with a header has fields."""
    misshapen = []
    stored = stored_cases()
    for case in (*stored["cases"], *stored["unmet"]):
        read = case["header"]
        shaped = (
            list(read) == ["present", "unclosed", "crlf", "ok", "fields", "problems"]
            and all(isinstance(read[flag], bool) for flag in ("present", "unclosed", "crlf", "ok"))
            and all(list(field) in (["key", "line", "value"], ["key", "line", "items"]) and isinstance(field["key"], str) and isinstance(field["line"], int) for field in read["fields"])
            and all(isinstance(field.get("value", ""), str) and all(isinstance(item, str) for item in field.get("items", [])) for field in read["fields"])
            and all(len(problem) == 2 and isinstance(problem[0], int) and isinstance(problem[1], str) for problem in read["problems"])
            and read["present"] + read["unclosed"] + read["crlf"] <= 1
            and read["ok"] == (read["present"] and not read["problems"])
            and (read["present"] or not (read["fields"] or read["problems"]))
        )
        if not shaped:
            misshapen.append(case["name"])

    assert misshapen == []


def test_every_error_of_the_specification_has_a_case():
    """Rule 591: among the cases are a file with no header, a header with no field, a header that is never closed, a
    file with Windows line endings, and each error of a line under the words the page gives it; the cases name no
    error that the page does not list."""
    read = [case["header"] for case in stored_cases()["cases"]]
    said = {TWICE.sub("the field KEY appears twice", words) for one in read for _, words in one["problems"]}
    page = PAGE.read_text(encoding="utf-8")

    assert any(not (one["present"] or one["unclosed"] or one["crlf"]) for one in read)
    assert any(one["ok"] and not one["fields"] for one in read)
    assert any(one["unclosed"] for one in read)
    assert any(one["crlf"] for one in read)
    assert sorted(said) == sorted(OF_A_LINE)
    assert [words for words in said if words not in page] == []


def test_a_file_that_is_no_text_is_a_case_of_its_own():
    """Rule 591: the bytes of a file that is no text are no JSON string, so the file holds them in base64, each with
    the words tasks.why_no_text gives: one for a NUL byte in text that is UTF-8, one for bytes that are not UTF-8 and
    hold no NUL byte."""
    files = stored_cases()["files"]
    data = {one["why"]: base64.b64decode(one["base64"], validate=True) for one in files}

    assert [sorted(one) for one in files if sorted(one) != ["base64", "name", "why"]] == []
    assert [one["why"] for one in files] == WHYS
    assert [tasks.why_no_text(base64.b64decode(one["base64"], validate=True)) for one in files] == WHYS
    assert b"\0" in data[WHYS[0]] and data[WHYS[0]].decode("utf-8")
    assert b"\0" not in data[WHYS[1]]
    assert [tasks.why_no_text(found.replace(b"\0", b"")) for found in data.values()] == [None, WHYS[1]]


def test_the_schema_is_a_schema_of_draft_2020_12_that_requires_the_state_alone():
    """Rule 592: the schema of the fields of an issue file is valid in the draft it names, requires state alone, names
    the five fields of the specification and takes any other field as one text or a list of texts."""
    held = schema()

    Draft202012Validator.check_schema(held)

    assert held["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert (held["type"], held["required"]) == ("object", ["state"])
    assert list(held["properties"]) == ["state", "labels", "assignees", "milestone", "twin"]
    assert [broken(F + f"\nstate: todo\nother: {value}\n" + F + "\n") for value in ("x", "[x, y]", "[]", '""')] == [[]] * 4


@pytest.mark.parametrize("text", [text for _, text in TAKEN], ids=[name for name, _ in TAKEN])
def test_the_schema_takes_a_header(text):
    """Rule 592: the three headers the schema takes."""
    assert tasks.parse_header(text).ok
    assert broken(text) == []


@pytest.mark.parametrize(("text", "place", "rule"), [case[1:] for case in REFUSED], ids=[case[0] for case in REFUSED])
def test_the_schema_refuses_a_header(text, place, rule):
    """Rule 592: the ten headers the schema refuses, each for the one thing wrong in it."""
    assert broken(text) == [(place, rule)]


def test_the_installed_package_holds_the_schema_and_the_cases_and_prints_the_page(tmp_path):
    """Rule 593: the package built and installed, as the sdist and from it the wheel, holds header.schema.json and
    cases.json under stored/issuefile/1/ byte for byte and nothing else there, and its coduck docs headers prints the
    page."""
    uv = shutil.which("uv")
    assert uv, "the check builds and installs the package with uv"
    source = tmp_path / "source"
    shutil.copytree(ROOT / "src", source / "src", symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "docs", source / "docs", ignore=shutil.ignore_patterns("pictures"))
    for named_by_the_metadata in ("LICENSE", "README.md", "pyproject.toml"):
        shutil.copy(ROOT / named_by_the_metadata, source / named_by_the_metadata)
    # A source tree on the import path would stand in for the installed package.
    env = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"} | (REAL_UV or {})
    built = subprocess.run([uv, "build", "-q", f"{DOUBLE}offline", "-o", str(tmp_path / "dist"), str(source)], env=env, capture_output=True, text=True, timeout=60, check=False)
    assert built.returncode == 0, built.stderr
    (wheel,) = (tmp_path / "dist").glob("*.whl")
    isolated_run = [uv, "run", "-q", f"{DOUBLE}offline", f"{DOUBLE}no-project", f"{DOUBLE}isolated", f"{DOUBLE}python", sys.executable, f"{DOUBLE}with", str(wheel)]

    located = subprocess.run([*isolated_run, "python", "-c", "import coduck; print(coduck.__file__)"], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=False)
    printed = subprocess.run([*isolated_run, "coduck", "docs", "headers"], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False)

    assert located.returncode == 0, located.stderr
    package = Path(located.stdout.strip()).parent
    assert not package.resolve().is_relative_to(ROOT)
    shipped = package / IN_THE_PACKAGE
    assert sorted(path.name for path in shipped.iterdir()) == ["cases.json", "header.schema.json"]
    assert [(shipped / name).read_bytes() for name in ("cases.json", "header.schema.json")] == [CASES.read_bytes(), SCHEMA.read_bytes()]
    assert (printed.returncode, printed.stdout) == (0, PAGE.read_bytes())
