"""The command line where the oracle tests do not decide, each read from the table the parser is built of: every
command of the top level in one group of the help, every word of a command but its last a group of verbs, the
words a review stores among those the review knows, the walk that refuses what stands where a verb must, an option
by its own name, and stops at -h, a near miss of the third level, the help of every group of verbs on standard error
when it is given no verb, the words passed to git after the top options, the remote of a state repository that has
none as null in JSON, the changelog of a version with no section, the commands each hint of product register names,
the loops, and the commands that read no screen names as the table and the documents name them."""

import json
import re
import shutil
from pathlib import Path

import pytest

import gitfixtures as g
import repositoryfixtures as rp
import statefixtures as sf
from coduck import cli, review
from conftest import CLIUSER, PRODUCT, WEBUSER, git_config

ROOT = Path(__file__).resolve().parents[1]
TOP = [word for _, words in cli.SECTIONS for word in words]
TEAM_URL = "https://example.test/team/state.git"
# The words a command is refused with where the two screen names are equal.
EQUAL_NAMES = "the same name as coduck.webuser"


def test_every_command_of_the_top_level_stands_in_one_group_of_the_help():
    """Rule 510: SECTIONS names each word that starts a command once, and no other."""
    starting = {command.words[0] for command in cli.COMMANDS}

    assert sorted(TOP) == sorted(starting)
    assert len(TOP) == len(set(TOP))


def test_every_word_of_a_command_but_its_last_is_a_group_of_verbs():
    """Rule 507: a group holds verbs alone, so no command is a group and no group is missing its one line."""
    prefixes = {command.words[:n] for command in cli.COMMANDS for n in range(1, len(command.words))}

    assert prefixes == set(cli.GROUPS)
    assert [command.words for command in cli.COMMANDS if command.words in cli.GROUPS] == []
    assert len(cli.ROWS) == len(cli.COMMANDS)


def test_every_word_a_review_stores_is_a_word_the_review_knows():
    """Rule 516: a command that names the word of its write to a review names one of review.CHANGES, and the word of
    1.5.0: describe for text, and the verb itself for the other four."""
    stored = {command.words: command.stores for command in cli.COMMANDS if command.stores}

    assert stored == {("review", "text"): "describe", ("review", "comment"): "comment", ("review", "reply"): "reply", ("review", "resolve"): "resolve", ("review", "reopen"): "reopen"}
    assert set(stored.values()) <= set(review.CHANGES)


@pytest.mark.parametrize(
    ("argv", "said"),
    [
        (["-C", "elsewhere", "-n", "zed", "frob"], "coduck: frob is no command; coduck -h lists them"),
        (["-nzed", "issues", "list"], "coduck: issues is no command, did you mean issue? coduck -h lists them"),
        (["review", "-x", "frob"], "coduck: -x is no verb of review; coduck review -h lists them"),
        (["review", "note", "remve", "1"], "coduck: remve is no verb of review note, did you mean remove? coduck review note -h lists them"),
        (["state", "remote", "shwo"], "coduck: shwo is no verb of state remote; coduck state remote -h lists them"),
        (["held", "-t", "3f2a"], "coduck: -t is no verb of held; coduck held -h lists them"),
        (["-n", "zed", "state", "remote", "-d"], "coduck: -d is no verb of state remote; coduck state remote -h lists them"),
        (["-w", "review", "reply"], None),
        (["review", "-h", "frob"], None),
        (["review", "note", "-h"], None),
        (["-n"], None),
        (["review", "show", "frob"], None),
    ],
    ids=[
        "top options",
        "a joined name",
        "an option where a verb must stand",
        "a near miss of the third level",
        "no near miss",
        "an option of 1.5.0 where a verb must stand",
        "an option where a verb of the third level must stand",
        "an option before the command",
        "help first",
        "help on the third level",
        "a name and nothing",
        "the words of a command",
    ],
)
def test_the_walk_refuses_what_stands_where_a_command_or_a_verb_must(argv, said):
    """Rule 509: the word where a verb must stand is the one refused, an option there by its own name, -h aside;
    an option before the command is argparse's to refuse, as the command's own -C and -n are its to read."""
    assert cli.refusal(argv) == said


def test_an_option_where_a_verb_must_stand_is_refused_by_its_name(coduck, tmp_path):
    refused = coduck(tmp_path, "held", "-t", "3f2a")
    before_the_command = coduck(tmp_path, "-w", "review", "reply", "conversation", "answer.md")

    assert (refused.status, refused.out, refused.err) == (2, "", "coduck: -t is no verb of held; coduck held -h lists them\n")
    assert (before_the_command.status, before_the_command.out) == (2, "")
    assert "unrecognized arguments: -w" in before_the_command.err
    assert not (tmp_path / "state").exists()


def test_a_state_repository_without_a_remote_has_a_null_remote_in_json(coduck, isolated, tmp_path):
    """Rule 508: in JSON no remote is null, in the list of state list and in state remote show alike, while the
    plain lines keep their words."""
    sf.seed(isolated, sf.PRODUCTS, remote=False)
    rp.made(isolated, "team", sf.PRODUCTS, url=TEAM_URL, letter="b")

    listed = coduck.ok(tmp_path, "state", "list", "-j")
    shown = coduck.ok(tmp_path, "state", "remote", "show", "-j")
    lines = coduck.ok(tmp_path, "state", "list").out.split("\n")

    assert json.loads(listed.out) == {"current": "default", "repositories": [{"name": "default", "remote": None, "ids": "ids of digits"}, {"name": "team", "remote": TEAM_URL, "ids": "instance b"}]}
    assert json.loads(shown.out) == {"remote": None}
    assert [line.split() for line in lines if line] == [["*", "default", "no", "remote", "ids", "of", "digits"], ["team", TEAM_URL, "instance", "b"]]


@pytest.mark.parametrize("group", [("held",), ("review", "note"), ("state", "remote"), ("server",)])
def test_a_group_without_its_verb_prints_its_help_on_standard_error(coduck, tmp_path, group):
    """Rule 501: the help of the group, listing each of its verbs, on standard error, with exit 2, as for a thing."""
    given = coduck(tmp_path, *group)
    verbs = cli.after(group)

    assert (given.status, given.out) == (2, "")
    assert given.err.startswith(f"usage: coduck {' '.join(group)} [-h] VERB ...\n")
    assert [verb for verb in verbs if f"\n    {verb} " not in given.err] == []


def test_the_words_after_add_pass_to_git_after_the_top_options():
    """Rule 519: -C and -n before worktree, and CoDuck's own -b with the value add, leave the first add that is no
    value as the word, and everything after it git's, an option CoDuck also has among them."""
    given = ["-C", "work", "-n", "zed", "worktree", "-b", "add", "-l", "slow", "add", "-b", "topic", "../topic"]

    assert cli.split_wrapped(given) == (given[:10], ["-b", "topic", "../topic"])
    assert cli.split_wrapped(["-n", "worktree", "list"]) == (["-n", "worktree", "list"], None)


def test_changes_refuses_where_the_version_installed_has_no_section(coduck, tmp_path):
    """Rule 512: where the changelog holds no section of the version installed, changes says so and prints
    nothing, and with -s it prints what it holds."""
    root = tmp_path / "installed"
    shutil.copytree(cli.CHANGELOG.parent, root / "coduck", ignore=shutil.ignore_patterns("__pycache__"))
    (root / "coduck" / "CHANGELOG.md").write_text("# Changes\n\n## 1.5.0, 2026-12-09\n\nOne state repository on several machines.\n")
    (root / "coduck-1.5.1.dist-info").mkdir()
    (root / "coduck-1.5.1.dist-info" / "METADATA").write_text("Metadata-Version: 2.1\nName: coduck\nVersion: 1.5.1\n")
    env = {"PYTHONPATH": str(root)}

    refused = coduck(tmp_path, "changes", env=env)
    since = coduck(tmp_path, "changes", "-s", "1.4.0", env=env)

    assert (refused.status, refused.out, refused.err) == (1, "", "coduck: the changelog holds no section of 1.5.1, the version installed\n")
    assert (since.status, since.err) == (0, "")
    assert since.out == "## 1.5.0, 2026-12-09\n\nOne state repository on several machines.\n\nthe changelog starts at 1.5.0\n"


def named_commands(text: str) -> list[list[str]]:
    """Each command a text names after coduck: the longest words that are a command of the tree, then each
    placeholder, as PRODUCT, and each option with its value that follow them."""
    found = []
    for start in re.finditer(r"\bcoduck ", text):
        words = [word.rstrip(".,;:)") for word in text[start.end() :].split()]
        length = max((n for n in range(1, len(words) + 1) if tuple(words[:n]) in cli.ROWS), default=0)
        call, rest = words[:length], words[length:]
        while length and rest and (rest[0].isupper() or rest[0].startswith("-")):
            taken = 1 if rest[0].isupper() else 2
            call, rest = call + rest[:taken], rest[taken:]
        if length:
            found.append(call)
    return found


def test_every_hint_of_product_register_names_the_product_as_register_takes_it(repo, coduck, isolated, tmp_path):
    """Rules 504 and 514: register takes the product by position, so each refusal of it that says how to name the
    product names it as coduck product register PRODUCT, and every command such a hint names is one the parser
    takes, with a product in the place of PRODUCT."""
    fork = g.make_repo(tmp_path / "forks", "fork", origin="https://example.test/ada/coduck-fork")
    lone = g.make_repo(tmp_path / "lone", "lone", origin=None)
    sf.hand_commit(sf.state_path(isolated), {"products/2-coduck-again.md": sf.product("CoDuck again", origin="git@example.test:coduck.git")})

    refused = {where: coduck(folder, "product", "register") for where, folder in (("no origin fits", fork.worktree), ("no remote", lone.worktree), ("two fit", repo.worktree))}
    named = {where: named_commands(ran.err) for where, ran in refused.items()}

    assert {where: (ran.status, ran.out) for where, ran in refused.items()} == dict.fromkeys(refused, (1, ""))
    assert {where: " -p" in ran.err for where, ran in refused.items()} == dict.fromkeys(refused, False)
    assert {where: ["product", "register", "PRODUCT"] in calls for where, calls in named.items()} == dict.fromkeys(refused, True)
    for calls in named.values():
        for call in calls:
            filled = [PRODUCT if word.isupper() else word for word in call]
            parsed = cli.parser().parse_args(filled)
            assert (cli.refusal(filled), filled[: len(parsed.command.words)]) == (None, list(parsed.command.words)), call


def test_the_loops_are_the_commands_rule_519_names():
    """Rules 519, 528, 535, 568, 736 and 787: the commands that read git anew at each look and run in no single
    operation."""
    assert {command.words for command in cli.COMMANDS if command.loop} == {("server", "run"), ("watch",), ("state", "migrate"), ("state", "join"), ("review", "wait"), ("issue", "wait"), ("project", "wait"), ("gh", "pr", "watch"), ("gh", "sync", "setup"), ("gh", "sync", "run"), ("gh", "sync", "watch"), ("herdr", "marks", "watch"), ("upgrade",)}


def no_names_named(text: str) -> set[tuple[str, ...]]:
    """The commands the sentence of a document on equal screen names names as those that read no names."""
    found = re.search(r"every command but (.*?), which read no names", " ".join(text.split()))
    assert found is not None, "the sentence on equal names is there"
    return {tuple(span.split()) for span in re.findall(r"`([^`]+)`", found[1])}


def test_the_documents_name_the_commands_that_read_no_names_as_the_table_marks_them():
    """Rule 511: docs/reference.md and deploy/install.md name the commands that run whatever the screen names are,
    exactly those whose row reads no names, so that the sentence follows the table."""
    reading_none = {command.words for command in cli.COMMANDS if not command.names}

    assert no_names_named((ROOT / "docs" / "reference.md").read_text()) == reading_none
    assert no_names_named((ROOT / "deploy" / "install.md").read_text()) == reading_none
    assert [command.words for command in cli.COMMANDS if command.caller and not command.names] == []


ISSUE, PROJECT = "19-x", "3-y"
NO_NAMES = {
    ("review", "list"): (),
    ("issue", "list"): (),
    ("issue", "inbox"): (),
    ("issue", "show"): (ISSUE,),
    ("issue", "comments"): (ISSUE,),
    ("project", "list"): (),
    ("project", "show"): (PROJECT,),
    ("project", "comments"): (PROJECT,),
    ("product", "list"): (),
    ("product", "show"): (PRODUCT,),
    ("server", "key"): (),
    ("state", "list"): (),
    ("state", "folder"): (),
    ("state", "switch"): ("default",),
    ("state", "join"): ("team", "NOWHERE"),
    ("state", "remote", "show"): (),
    ("state", "remote", "set"): ("NOWHERE",),
    ("state", "remote", "remove"): (),
    ("state", "backup"): ("backed-up",),
    ("state", "migrate"): (),
    ("state", "problems"): (),
    ("held", "list"): (),
    ("held", "retry"): ("3f2a",),
    ("held", "drop"): ("3f2a",),
    ("link",): ("doc.md",),
    ("changes",): (),
    ("skill",): (),
    ("docs",): (),
    ("version",): (),
    # A usage error, so that no upgrade of the machine the tests run on can start.
    ("upgrade",): ("x",),
    # Each ends in a usage error before it could start gh or herdr, which no test runs but its stand-in.
    ("gh", "pr", "link"): ("-R", "pond", "-b", "main", "-H", "drake:split", "-t", "Split", "-"),
    ("gh", "pr", "watch"): ("-R", "pond/ducks", "-H", "drake"),
    ("herdr", "marks", "watch"): ("-p", "x"),
    ("herdr", "marks", "once"): ("-p", "x"),
    ("herdr", "marks", "line"): ("session", "x", "0"),
    # The commands of coduck gh sync that read no names, in the order of its help.
    # No sync config is registered, so show, status, log and retire refuse in words of their own, and so do diff,
    # take and retry, which find no pair of the issue; none of them runs gh.
    ("gh", "sync", "show"): ("work",),
    ("gh", "sync", "status"): ("work",),
    ("gh", "sync", "diff"): (ISSUE,),
    ("gh", "sync", "take"): (ISSUE, "title", "local"),
    ("gh", "sync", "retry"): (ISSUE,),
    ("gh", "sync", "log"): ("work",),
    ("gh", "sync", "retire"): ("work",),
}


def test_the_commands_that_read_no_names_run_while_the_names_are_equal(coduck, isolated, tmp_path):
    """Rule 511: each command whose row reads no names runs or refuses in words of its own where the two screen names
    are equal, and a command that reads them refuses there."""
    sf.seed(isolated, sf.PRODUCTS | {f"issues/{ISSUE}.md": sf.issue("X"), f"projects/{PROJECT}.md": sf.project("Y")})
    equal = git_config({CLIUSER: "Eva", WEBUSER: "eva"})
    nowhere = str(tmp_path / "nowhere.git")

    ran = {words: coduck(tmp_path, *words, *(nowhere if arg == "NOWHERE" else arg for arg in args), env=equal, timeout=30) for words, args in NO_NAMES.items()}
    reading = coduck(tmp_path, "issue", "new", "-t", "Z", env=equal)

    assert set(NO_NAMES) == {command.words for command in cli.COMMANDS if not command.names}
    assert {words: result.err for words, result in ran.items() if EQUAL_NAMES in result.err} == {}
    assert (reading.status, EQUAL_NAMES in reading.err) == (1, True)
