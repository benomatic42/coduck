"""Rule 514: every text of the package and of the documents names a command as the tree of rule 501 spells it; the
changelog, which maps each spelling of 1.5.0 to what it became, is the one file that names what is gone."""

import re
from pathlib import Path

import commandcases as cc

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "src" / "coduck"
VENDORED = PACKAGE / "page" / "vendor"
DOCUMENTS = ("src/coduck/SKILL.md", "README.md", "docs/reference.md", "AGENTS.md", "INVARIANTS.md", "LAYOUT.md", "deploy/install.md", "deploy/backup.sh", "deploy/coduck.service", "deploy/coduck.plist")
# The groups of verbs of 1.5.0, whose verbs a text named without the group in front.
GROUPS_OF_1_5_0 = ("products", "projects", "issues")
OLD = tuple((*old, cc.REST) if cc.REST not in old else old for old in (*(one.old for one in cc.GONE), *(one.old[1:] for one in cc.GONE if one.old[0] in GROUPS_OF_1_5_0)))
CHOSEN_BY_AN_OPTION = tuple(old for old in OLD if cc.spelling(old).options)
CHOSEN_BY_A_VALUE = tuple(old for old in OLD if any(value is not None and not cc.is_placeholder(value) for _, value in cc.spelling(old).options))
OPTION = re.compile(r"-[A-Za-z]")
SPAN = re.compile(r"`((?:[^`\n]|\n(?!\s*\n))+)`|<code>(.*?)</code>", re.DOTALL)
FENCE_LINE = re.compile(r"^\s*(?:```|~~~).*$", re.MULTILINE)
TAG = re.compile(r"<[^>]*>")
# A shell script that runs the program from a variable, and the arguments of a launch agent, one string each.
IN_A_VARIABLE = re.compile(r'"\$coduck"|\$coduck\b')
STRINGS_APART = re.compile(r"</string>\s*<string>")
EDGES = "\"'()[]{},.;:!?`"
COMMANDS_NOW = frozenset(one.words for one in cc.TREE)
# The groups of the tree that were a whole command in 1.5.0, as held and product, with the verbs each has now.
WHOLE_IN_1_5_0 = {
    first: frozenset(one.words[len(first)] for one in cc.TREE if one.words[: len(first)] == first and len(one.words) > len(first))
    for first in (cc.spelling(one.old).first for one in cc.GONE)
    if first in cc.PREFIXES and first not in COMMANDS_NOW
}


def options_of(usage: str) -> frozenset[str]:
    return frozenset(re.findall(r"(?<![\w-])-[A-Za-z](?![\w-])", usage)) | {"-h"}


# Each command of the tree by its words from the first, and from the verb on where it has a thing before it.
NOW = tuple((one.words[start:], options_of(one.usage)) for one in cc.TREE for start in range(min(2, len(one.words))))


def words(text: str) -> tuple[str, ...]:
    return tuple(word for word in (word.strip(EDGES) for word in text.split()) if word)


def spelled_now(said: tuple[str, ...]) -> bool:
    return any(said[: len(first)] == first and all(not OPTION.fullmatch(word) or word in options for word in said[len(first) :]) for first, options in NOW)


def bare_and_gone(said: tuple[str, ...], olds: tuple[tuple[str, ...], ...]) -> bool:
    if not any(cc.taken(said, old) is not None for old in olds):
        return False
    return any(cc.taken(said, old) is not None for old in CHOSEN_BY_A_VALUE) or not spelled_now(said)


def shaped_as_a_command(said: tuple[str, ...]) -> bool:
    return len(said) >= 2 and (OPTION.fullmatch(said[1]) is not None or any(said[:2] == cc.spelling(old).first[:2] for old in OLD if len(cc.spelling(old).first) >= 2))


def readable(text: str) -> str:
    return FENCE_LINE.sub("", STRINGS_APART.sub(" ", IN_A_VARIABLE.sub("coduck", text)))


def named(text: str) -> list[str]:
    """The commands that are gone which the text names, each as it names it."""
    text = readable(text)
    found = cc.named_gone(text)
    joined = " ".join(text.split())
    for first, verbs in WHOLE_IN_1_5_0.items():
        pattern = r"\bcoduck(?: -[nC] \S+)* " + re.escape(" ".join(first)) + r" ([^\s`<>\"'()\[\]{},;:!?]+)"
        found += [f"coduck {' '.join(first)} {word}" for word in (word.strip(EDGES) for word in re.findall(pattern, joined)) if word and not word.startswith("-") and word not in verbs]
    for span in SPAN.finditer(text):
        said = words(span[1] or span[2] or "")
        if said[:1] != ("coduck",) and shaped_as_a_command(said) and bare_and_gone(said, OLD):
            found.append(" ".join(said))
    prose = words(TAG.sub(" ", text).replace("`", " "))
    for at in range(len(prose) - 1):
        said = prose[at : at + 6]
        if OPTION.fullmatch(prose[at + 1]) and "coduck" not in prose[max(0, at - 4) : at] and bare_and_gone(said, CHOSEN_BY_AN_OPTION):
            found.append(" ".join(said))
    return found


def texts() -> list[Path]:
    page = sorted(path for path in (PACKAGE / "page").rglob("*") if path.is_file() and not path.is_relative_to(VENDORED))
    return [*sorted(PACKAGE.rglob("*.py")), *page, *(ROOT / document for document in DOCUMENTS)]


NAMED_IN_A_SAMPLE = [
    "Answer, then run `coduck -n NAME show -u` again.",
    "there is no held action 3f2a; coduck held -t 3f2a tries it again",
    "there is no held action 3f2a; coduck held lists them",
    "here or with coduck product 1-coduck",
    "```sh\ncoduck -C clone -n NAME issues list -p 1-coduck\n```",
    'if ! "$coduck" backup "$target" "$name" < /dev/null; then',
    "ExecStart=%h/.local/bin/coduck serve",
    "<array>\n        <string>/Users/USER/.local/bin/coduck</string>\n        <string>serve</string>\n    </array>",
    '<p class="notice">No review is open yet. <code>coduck open</code> in a clone opens one.</p>',
    "`coduck watch -k reviews -p 1-coduck`",
    "and `remove` in place of `add` takes it out, as `open -i` and `-c` do",
    "what was decided goes into its text with `issues text`.",
    "count what NAME wrote as the caller's own for wait, show -u, comments -u and watch",
]
NAMED_IN_NO_SAMPLE = [
    "CoDuck reads its code; coduck.service and refs/coduck/reviews/; coduck: there is no review 1-coduck",
    "git made no worktree that coduck can find, so no review was opened",
    "`coduck -n NAME review show -u`, `coduck held list`, `coduck product register 1-coduck` and `coduck state remote set URL`",
    "`coduck held` and `coduck product` each have verbs; coduck held -h lists them",
    "a thread is `open` or `resolved`; `open NAME AUTHOR` is a line of the log; `show -u` and `reply -i` stay verbs",
    "name the product with -p, and the label -l names, on `issues/2-wait-never-returns.md`",
    "<array>\n        <string>/Users/USER/.local/bin/coduck</string>\n        <string>server</string>\n        <string>run</string>\n    </array>",
]


def test_no_text_of_the_package_or_the_documents_names_a_command_that_is_gone():
    """A command line is `coduck` and the words after it, -n NAME and -C DIR allowed between, wherever it stands: in
    a code span, a block, plain prose, a string of the code, a comment, a shell line that runs the program from a
    variable, or the arguments of a launch agent, one string each. It names a command that is gone where its words
    start with a spelling of `commandcases.SEARCHED`, or with a group of the tree that was a whole command in 1.5.0
    and then a word that is none of its verbs, as coduck held lists them or coduck product 1-coduck; the group alone,
    as `coduck held`, names a part of the tree and is let through. A text also names a command without `coduck`: a
    code span whose words are of a spelling of GONE, or of one of a group of 1.5.0 without the group, with an option
    or the group's verb second, and are no spelling of the tree, as `open -i`, `issues text` or `comments -u`; and
    words of prose that hold an option which chose what a command of 1.5.0 did, as held -t ID or comments -u. A span
    of one word is passed over, since `open`, `head` and `issues` are also a state, a field and a folder, and so is
    a word of prose with no option after it, which reads as English. The vendored libraries are no text of CoDuck.
    The changelog is left out: its section of 1.6.0 maps each spelling that is gone to what it became, and its
    section of 1.5.0 is written in the spellings of 1.5.0."""
    unseen = [sample for sample in NAMED_IN_A_SAMPLE if not named(sample)]
    let_through = {sample: named(sample) for sample in NAMED_IN_NO_SAMPLE if named(sample)}
    files = texts()
    missing = [str(path.relative_to(ROOT)) for path in files if not path.is_file()]

    assert (unseen, let_through) == ([], {}), "the search finds every form of a command line and nothing else"
    assert missing == [], "the check needs every text it names"
    assert {PACKAGE / "cli.py", PACKAGE / "page" / "review.js"} <= set(files)

    found = {str(path.relative_to(ROOT)): hits for path in files if (hits := named(path.read_text()))}

    assert found == {}
