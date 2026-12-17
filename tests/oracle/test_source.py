"""Rules 14 and 469: double hyphens only where git and gh need them, and in a page of the documentation where another
program's long option stands as deploy/ lets it stand (rule 575); and the commands the command offers, those of the
tree of rule 501 as `tests/commandcases.py` holds it, `check` not among them (rule 110), nor from 1.0.0 `bundle` and
`push`, with `product register` putting the clone it runs in in the registry of a product (rule 436), and `worktree`,
`clone`, `pr` and `review head` (rule 467)."""

import argparse
import ast
import io
import tokenize
from pathlib import Path

import commandcases as cc
import gitfixtures as g
import hyphens
from coduck import cli

ROOT = Path(__file__).resolve().parents[2]
DOUBLE = "-" * 2
# Rules 469, 547 and 576: the files whose string literals hold the arguments passed to git, gh, herdr, uv and
# systemctl, long options among them.
PASSED_ARGUMENT_FILES = {
    ROOT / "src" / "coduck" / "git.py",
    ROOT / "src" / "coduck" / "wrappers.py",
    ROOT / "src" / "coduck" / "gh.py",
    ROOT / "src" / "coduck" / "herdr.py",
    ROOT / "src" / "coduck" / "upgrade.py",
    ROOT / "tests" / "gitfixtures.py",
    ROOT / "tests" / "ghfixtures.py",
    ROOT / "tests" / "herdrfixtures.py",
}
VENDORED = ROOT / "src" / "coduck" / "page" / "vendor"
SKILL = ROOT / "src" / "coduck" / "SKILL.md"
FENCE = "-" * 3
LAYOUT = [
    "src/coduck/git.py",
    "src/coduck/review.py",
    "src/coduck/cli.py",
    "src/coduck/server.py",
    "src/coduck/page/index.html",
    "src/coduck/page/app.js",
    "src/coduck/page/style.css",
    "src/coduck/page/core.js",
    "src/coduck/SKILL.md",
    "src/coduck/tasks.py",
    "src/coduck/state.py",
    "src/coduck/issues.py",
    "src/coduck/page/blocks.js",
    "src/coduck/page/state.js",
    "src/coduck/page/list.js",
    "src/coduck/page/review.js",
    "src/coduck/page/files.js",
    "src/coduck/page/threads.js",
    "src/coduck/page/edits.js",
    "src/coduck/page/runs.js",
    "src/coduck/page/picker.js",
    "src/coduck/page/actions.js",
    "src/coduck/page/files.css",
    "src/coduck/page/threads.css",
    "src/coduck/page/dialogs.css",
    "src/coduck/page/list.css",
    "src/coduck/page/runs.css",
]
COMMANDS = list(cc.TOP)
# The commands that 1.0.0 took away, with no stand in; project is a thing of the tree again.
GONE = ["bundle", "push"]
# The verbs of each thing and of each group of verbs of the tree, in the order of the help.
VERBS = {
    group: list(dict.fromkeys(one.words[len(group)] for one in cc.TREE if one.words[: len(group)] == group and len(one.words) > len(group)))
    for group in sorted(cc.PREFIXES - {one.words for one in cc.TREE})
}
SKIPPED_DIRS = {"__pycache__", ".pytest_cache"}
OLD_NAME = "red" + "line"
OLD_NAMES = (OLD_NAME, OLD_NAME.capitalize(), OLD_NAME.upper())
FORMATS_UNDER_THE_OLD_NAME = [ROOT / "src" / "coduck" / "schema" / str(number) for number in range(1, 6)]
# The code that names what the versions through format 5 left behind, with its number of lines that do, and the
# documents that tell how to move from them.
OLD_NAME_IN_CODE = {"src/coduck/migrations.py": 2, "src/coduck/cli.py": 1, "tests/gitfixtures.py": 3}
OLD_NAME_IN_TEXT = {"src/coduck/docs/reference.md", "INVARIANTS.md", "deploy/install.md", "src/coduck/SKILL.md"}
STRING_TOKENS = {tokenize.STRING, tokenize.FSTRING_MIDDLE}


def checked_files() -> list[Path]:
    return [
        path
        for top in ("src", "tests")
        for path in sorted((ROOT / top).rglob("*"))
        if path.is_file() and not SKIPPED_DIRS & set(path.relative_to(ROOT).parts) and not path.is_relative_to(VENDORED)
    ]


def docstring_lines(tree: ast.Module) -> set[int]:
    lines: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                lines.update(range(first.lineno, (first.end_lineno or first.lineno) + 1))
    return lines


def outside_string_literals(path: Path) -> list[str]:
    """Every double hyphen of a Python file that is not inside a string literal, or is inside a docstring."""
    source = path.read_text()
    starts = [0]
    for line in source.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    docstrings = docstring_lines(ast.parse(source))
    literals = [
        (starts[token.start[0] - 1] + token.start[1], starts[token.end[0] - 1] + token.end[1])
        for token in tokenize.generate_tokens(io.StringIO(source).readline)
        if token.type in STRING_TOKENS and token.start[0] not in docstrings
    ]
    found = []
    index = source.find(DOUBLE)
    while index != -1:
        if not any(begin <= index and index + len(DOUBLE) <= end for begin, end in literals):
            found.append(f"{path.relative_to(ROOT)}:{source.count(chr(10), 0, index) + 1}")
        index = source.find(DOUBLE, index + 1)
    return found


def anywhere(path: Path) -> list[str]:
    try:
        text = path.read_text()
    except UnicodeDecodeError:
        return []
    return [f"{path.relative_to(ROOT)}:{n}" for n, line in enumerate(text.splitlines(), start=1) if DOUBLE in line]


def outside_front_matter(path: Path) -> list[str]:
    """Every double hyphen of the skill file outside the two lines that open and close its front matter, which the
    skill format requires."""
    lines = path.read_text().splitlines()
    closing = next((n for n in range(1, len(lines)) if lines[n] == FENCE), None) if lines[:1] == [FENCE] else None
    fences = set() if closing is None else {0, closing}
    return [f"{path.relative_to(ROOT)}:{n + 1}" for n, line in enumerate(lines) if DOUBLE in line and n not in fences]


# Rule 575: the pages of the documentation, by the links the package holds them by.
PAGES = sorted((ROOT / "src" / "coduck" / "docs").glob("*.md"))
CHECKS = dict.fromkeys(PASSED_ARGUMENT_FILES, outside_string_literals) | {SKILL: outside_front_matter} | dict.fromkeys(PAGES, hyphens.violations)


def test_no_double_hyphens_outside_git_arguments():
    missing = [path for path in LAYOUT if not (ROOT / path).is_file()]
    assert missing == [], "the check needs the files of the code layout to look at"

    found = [hit for path in checked_files() for hit in CHECKS.get(path, anywhere)(path)]

    assert found == []


def test_command_has_no_long_options(coduck, tmp_path):
    top = coduck(tmp_path, "-h")
    per_command = {name: coduck(tmp_path, name, "-h") for name in COMMANDS}
    long_help = coduck(tmp_path, DOUBLE + "help")

    assert top.status == 0, top.err
    assert [name for name in COMMANDS if name not in top.out] == []
    assert DOUBLE not in top.out + top.err
    assert {name: r.status for name, r in per_command.items() if r.status != 0} == {}
    assert [name for name, r in per_command.items() if DOUBLE in r.out + r.err] == []
    assert long_help.status == 2


def test_the_command_offers_the_listed_commands_and_no_other():
    (offered,) = [action.choices for action in cli.parser()._actions if isinstance(action, argparse._SubParsersAction)]

    assert sorted(offered) == sorted(COMMANDS)


def test_check_is_refused_as_any_unknown_command_is(repo, coduck):
    g.write_files(repo.worktree, {"plan/coduck.epic.md": "# CoDuck\n\n- [One](tasks/one.task.md)\n", "plan/tasks/one.task.md": "# One, with no header\n"})
    asked = [("check",), ("check", "plan"), ("check", "-h")]

    checked = [coduck(repo.worktree, *args) for args in asked]
    unknown = [coduck(repo.worktree, "nothing-here", *args[1:]) for args in asked]

    assert [(r.status, r.out) for r in checked] == [(2, "")] * len(asked)
    assert [r.err for r in checked] == [r.err.replace("nothing-here", "check") for r in unknown]


def test_bundle_and_push_are_refused_as_any_unknown_command_is(coduck, tmp_path):
    asked = [(name, *rest) for name in GONE for rest in ((), ("x",), ("-h",))]

    gone = [coduck(tmp_path, *args) for args in asked]
    unknown = [coduck(tmp_path, "nothing-here", *args[1:]) for args in asked]

    assert [(r.status, r.out) for r in gone] == [(2, "")] * len(asked)
    assert [r.err for r in gone] == [r.err.replace("nothing-here", args[0]) for r, args in zip(unknown, asked, strict=True)]


def test_register_records_the_clone_of_a_review(coduck, tmp_path):
    helped = {verb: coduck(tmp_path, "product", verb, "-h") for verb in ("register", "unregister")}

    assert {verb: r.status for verb, r in helped.items()} == {"register": 0, "unregister": 0}, helped
    said = {verb: " ".join(r.out.split()) for verb, r in helped.items()}
    assert "Put the clone this command runs in in the registry of this machine, for the product PRODUCT names or else the one whose origin is a remote of it. A command run in a clone of a product finds its reviews there. It commits nothing." in said["register"]
    assert "Take the clone this command runs in out of the registry of this machine, for the product PRODUCT names or else for every product it is in the registry for. It commits nothing." in said["unregister"]
    assert {verb: ("[PRODUCT]" in r.out, "-d" in r.out.split(), "-p PRODUCT" in r.out, "-r REVIEW" in r.out) for verb, r in helped.items()} == dict.fromkeys(helped, (True, False, False, False))


def test_every_verb_has_help_without_long_options(coduck, tmp_path):
    per_verb = {(*group, verb): coduck(tmp_path, *group, verb, "-h") for group, verbs in VERBS.items() for verb in verbs}
    per_group = {group: coduck(tmp_path, *group, "-h") for group in VERBS}

    assert {key: r.status for key, r in per_verb.items() if r.status != 0} == {}
    assert [key for key, r in per_verb.items() if DOUBLE in r.out + r.err] == []
    assert [(group, verb) for group, verbs in VERBS.items() for verb in verbs if verb not in per_group[group].out] == []
    assert [group for group in VERBS if per_group[group].status != 0 or DOUBLE in per_group[group].out + per_group[group].err] == []


def test_old_name_stays_only_where_it_is_history():
    """CoDuck was named otherwise through format 5. That name stays in the schemas of the formats written under it,
    in the few lines of code that name where those versions kept a review, its version trailer and its state
    folder, and in the documents that tell how to move; it is in no path and in no other line of the source, the
    tests, the documentation or the deployment files."""
    beside = [ROOT / "README.md", ROOT / "AGENTS.md", ROOT / "INVARIANTS.md", ROOT / "LAYOUT.md", ROOT / "pyproject.toml", *sorted(path for path in (ROOT / "deploy").rglob("*") if path.is_file())]
    files = [path for path in [*checked_files(), *beside] if not any(path.is_relative_to(kept) for kept in FORMATS_UNDER_THE_OLD_NAME)]

    def lines(path: Path) -> list[str]:
        try:
            return path.read_text().splitlines()
        except UnicodeDecodeError:
            return []

    named = [str(path.relative_to(ROOT)) for path in files if any(name in str(path.relative_to(ROOT)) for name in OLD_NAMES)]
    found = {str(path.relative_to(ROOT)): sum(any(name in line for name in OLD_NAMES) for line in lines(path)) for path in files}
    in_code = {path: count for path, count in found.items() if count and path not in OLD_NAME_IN_TEXT}

    assert named == []
    assert in_code == OLD_NAME_IN_CODE
