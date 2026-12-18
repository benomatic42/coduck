"""The command line as a tree of things and verbs, rules 501 to 519 and 547: every command with its usage line, in the
order the help lists them; every spelling of 1.5.0 or of a later version that is no command any more, with what to
type for it now and the version whose changelog section holds its row, rule 526; and the commands that print a thing
or a list, which take -j. The tests of the command line read these tables, and the table of the changelog section of
each version holds the rows of GONE that name it.

A usage line is the first line of the command's -h without its "usage: " and without the [-h] every command has, its
words joined by single spaces where the terminal wraps them. A command's words are those of its usage line after
coduck, up to its first option or placeholder.

A spelling of GONE is two tuples of words, old and new, from the command's first word on; the options that stand
before it, -n NAME and -C DIR, stay where they stand. A word in capitals is a placeholder for one word of the call,
and ... stands for every other word of the call, options and positionals alike, in their order. A call of 1.5.0 is of
a spelling when it starts with the spelling's first words, those before its first option or placeholder; holds each
option of old anywhere after them, with the word old gives after it where it gives one, a placeholder or a word that
must stand there as written; holds a positional word for each placeholder of old that is no option's value, in
their order; and holds nothing more where old has no .... The more particular spellings of a command come first, so a
call's spelling is the first it is of. Its words now are new, each placeholder the word it took and ... the words old
did not take, in their order. Where the first words of new are those of old, as for watch, the call may hold another
spelling yet. An example is a whole call of the spelling as the version before the one it went in took it, with
invented words."""

from __future__ import annotations

import re
from typing import NamedTuple

REST = "..."
# The options of the command itself, before its first word, and whether each takes a value.
TOP_VALUED = ("-C", "-n")


class Command(NamedTuple):
    words: tuple[str, ...]
    usage: str


class Gone(NamedTuple):
    old: tuple[str, ...]
    new: tuple[str, ...]
    example: tuple[str, ...]
    since: str


def command(usage: str) -> Command:
    words = []
    for word in usage.split()[1:]:
        if not word.isalpha() or not word.islower():
            break
        words.append(word)
    return Command(tuple(words), usage)


def gone(old: str, new: str, example: str, since: str = "1.6.0") -> Gone:
    return Gone(tuple(old.split()), tuple(new.split()), tuple(example.split()), since)


TREE = tuple(
    map(
        command,
        (
            "coduck review new [-b BASE] [-p PRODUCT] [-l LABEL] [-i PROJECT] [-c ISSUE] [FILE]",
            "coduck review list [-j] [-a] [-p PRODUCT]",
            "coduck review show [-r REVIEW] [-u] [-j]",
            "coduck review comments [-r REVIEW] [-j]",
            "coduck review text [-r REVIEW] FILE",
            "coduck review set [-r REVIEW] FIELD VALUE",
            "coduck review add [-r REVIEW] FIELD ITEM [ITEM ...]",
            "coduck review remove [-r REVIEW] FIELD ITEM [ITEM ...]",
            "coduck review attach [-r REVIEW] FILE",
            "coduck review comment [-r REVIEW] [-w] [-i] PATH[:N[-M]] [old] FILE",
            "coduck review reply [-r REVIEW] [-w] [-i] THREAD FILE",
            "coduck review resolve [-r REVIEW] THREAD",
            "coduck review reopen [-r REVIEW] THREAD",
            "coduck review wait [-r REVIEW] [-s VERSION] [-t SECONDS]",
            "coduck review note add [-r REVIEW] FILE",
            "coduck review note edit [-r REVIEW] ID FILE",
            "coduck review note remove [-r REVIEW] ID",
            "coduck review pull [-r REVIEW]",
            "coduck review head [-r REVIEW]",
            "coduck review ready [-r REVIEW] [-o REMOTE]",
            "coduck review done [-r REVIEW]",
            "coduck issue list [-j] [-p PRODUCT] [-s STATE] [-l LABEL] [-a]",
            "coduck issue inbox [-j] [-p PRODUCT]",
            "coduck issue show [-u] [-j] ISSUE",
            "coduck issue new [-p PRODUCT] [-s STATE] [-l LABEL] [-i PROJECT] [-c ISSUE] (-t TITLE [FILE] | FILE)",
            "coduck issue set ISSUE FIELD VALUE [VALUE ...]",
            "coduck issue unset ISSUE FIELD",
            "coduck issue add [-b ITEM] ISSUE FIELD ITEM [ITEM ...]",
            "coduck issue remove ISSUE FIELD ITEM [ITEM ...]",
            "coduck issue move [-b ITEM] ISSUE FIELD ITEM",
            "coduck issue text ISSUE FILE",
            "coduck issue attach ISSUE FILE",
            "coduck issue comments [-j] ISSUE",
            "coduck issue comment [-w] [-l N[-M]] ISSUE FILE",
            "coduck issue reply [-w] ISSUE THREAD FILE",
            "coduck issue resolve ISSUE THREAD",
            "coduck issue reopen ISSUE THREAD",
            "coduck issue wait [-s VERSION] [-t SECONDS] ISSUE",
            "coduck project list [-j] [-p PRODUCT] [-a]",
            "coduck project show [-u] [-j] PROJECT",
            "coduck project new -p PRODUCT [-l LABEL] (-t TITLE [FILE] | FILE)",
            "coduck project set PROJECT FIELD VALUE [VALUE ...]",
            "coduck project add [-b ITEM] PROJECT FIELD ITEM [ITEM ...]",
            "coduck project remove PROJECT FIELD ITEM [ITEM ...]",
            "coduck project move [-b ITEM] PROJECT FIELD ITEM",
            "coduck project text PROJECT FILE",
            "coduck project attach PROJECT FILE",
            "coduck project comments [-j] PROJECT",
            "coduck project comment [-w] [-l N[-M]] PROJECT FILE",
            "coduck project reply [-w] PROJECT THREAD FILE",
            "coduck project resolve PROJECT THREAD",
            "coduck project reopen PROJECT THREAD",
            "coduck project wait [-s VERSION] [-t SECONDS] PROJECT",
            "coduck product list [-j]",
            "coduck product show [-j] PRODUCT",
            "coduck product new [-o ORIGIN] [-l LABEL] (-t TITLE [FILE] | FILE)",
            "coduck product set PRODUCT FIELD VALUE [VALUE ...]",
            "coduck product unset PRODUCT FIELD",
            "coduck product add PRODUCT FIELD ITEM [ITEM ...]",
            "coduck product remove PRODUCT FIELD ITEM [ITEM ...]",
            "coduck product text PRODUCT FILE",
            "coduck product attach PRODUCT FILE",
            "coduck product register [PRODUCT]",
            "coduck product unregister [PRODUCT]",
            "coduck server run [-p PORT]",
            "coduck server key",
            "coduck state list [-j]",
            "coduck state folder [-j]",
            "coduck state switch NAME",
            "coduck state join NAME URL",
            "coduck state remote show [-j]",
            "coduck state remote set URL",
            "coduck state remote remove",
            "coduck state backup DIR [NAME]",
            "coduck state migrate [-m FILE]",
            "coduck state problems [-j]",
            "coduck worktree [-b BASE] [-p PRODUCT] [-l LABEL] [-i PROJECT] [-c ISSUE] add ARGUMENT ...",
            "coduck clone [-p PRODUCT | -t TITLE] URL [DIR]",
            "coduck watch [-k KIND] [-p PRODUCT] [-i PROJECT] [-l LABEL] [-s TIME] [-a]",
            "coduck held list [-j]",
            "coduck held retry ID",
            "coduck held drop ID",
            "coduck link [-a REF] [-o REMOTE] PATH[#HEADING]",
            "coduck changes [-s VERSION] [-j]",
            "coduck skill",
            "coduck docs [-j] [PAGE]",
            "coduck version",
            "coduck upgrade [-p PORT] [VERSION]",
            "coduck gh pr checkout [-p PRODUCT] [-l LABEL] [-i PROJECT] [-c ISSUE] ARGUMENT ...",
            "coduck gh pr link -R OWNER/NAME -b BASE -H OWNER:BRANCH -t TITLE [-l LABEL] FILE",
            "coduck gh pr watch -R OWNER/NAME -H OWNER:BRANCH [-s STATE] [-t SECONDS]",
            # The usage lines of the commands of coduck gh sync, in the order of its help.
            "coduck gh sync setup",
            "coduck gh sync new [-r OLD] [-y] NAME FILE",
            "coduck gh sync list [-j] [ISSUE]",
            "coduck gh sync show [-j] NAME",
            "coduck gh sync plan [-j] NAME",
            "coduck gh sync run [-j] [-y] NAME",
            "coduck gh sync watch [-j] NAME",
            "coduck gh sync status [-j] NAME",
            "coduck gh sync diff [-j] ISSUE [ATTRIBUTE]",
            "coduck gh sync take ISSUE ATTRIBUTE SIDE",
            "coduck gh sync retry ISSUE [ATTRIBUTE]",
            "coduck gh sync log [-j] [-s TIME] NAME",
            "coduck gh sync retire NAME",
            "coduck herdr marks watch [-p PORT]",
            "coduck herdr marks once [-p PORT]",
            "coduck herdr marks line NAME COLUMNS USED",
            "coduck herdr discuss [-k KIND] ADDRESS",
        ),
    )
)

GONE = (
    gone("open ...", "review new ...", "open -b main -p 1-coduck -l slow description.md"),
    gone("product ...", "review set product ...", "product -r 1-coduck:topic other"),
    gone("label -d ...", "review remove labels ...", "label -r 1-coduck:topic -d slow backport"),
    gone("label ...", "review add labels ...", "label slow backport"),
    gone("base ...", "review set base ...", "base -r 1-coduck:topic release/1.5"),
    gone("describe ...", "review text ...", "describe description.md"),
    gone("show ...", "review show ...", "show -r 1-coduck:topic -u -j"),
    gone("reply ...", "review reply ...", "reply -w -i conversation answer.md"),
    gone("resolve ...", "review resolve ...", "resolve a1b2c3d4"),
    gone("reopen ...", "review reopen ...", "reopen -r 1-coduck:topic a1b2c3d4"),
    gone("comment ...", "review comment ...", "comment -i src/coduck/cli.py:10-12 old comment.md"),
    gone("pull ...", "review pull ...", "pull"),
    gone("ready ...", "review ready ...", "ready -o origin"),
    gone("head ...", "review head ...", "head -r 1-coduck:topic"),
    gone("note -e ID ...", "review note edit ID ...", "note -r 1-coduck:topic -e 2 note.md"),
    gone("note -d ID ...", "review note remove ID ...", "note -d 2"),
    gone("note ...", "review note add ...", "note note.md"),
    gone("done ...", "review done ...", "done"),
    gone("wait ...", "review wait ...", "wait -s 0123abcd -t 5"),
    gone("register -d -p PRODUCT ...", "product unregister PRODUCT ...", "register -p 1-coduck -d"),
    gone("register -d ...", "product unregister ...", "register -d"),
    gone("register -p PRODUCT ...", "product register PRODUCT ...", "register -p 1-coduck"),
    gone("register ...", "product register ...", "register"),
    gone("list ...", "review list ...", "list -j -a -p 1-coduck"),
    gone("migrate ...", "state migrate ...", "migrate -m map.txt"),
    gone("serve ...", "server run ...", "serve -p 0"),
    gone("key ...", "server key ...", "key"),
    gone("products list ...", "product list ...", "products list -j"),
    gone("products show ...", "product show ...", "products show -j 1-coduck"),
    gone("products new ...", "product new ...", "products new -o https://example.test/coduck.git -t CoDuck"),
    gone("products set -d ...", "product unset ...", "products set -d 1-coduck origin"),
    gone("products set ...", "product set ...", "products set 1-coduck title CoDuck itself"),
    gone("products add ...", "product add ...", "products add 1-coduck labels slow"),
    gone("products remove ...", "product remove ...", "products remove 1-coduck labels slow"),
    gone("products text ...", "product text ...", "products text 1-coduck text.md"),
    gone("projects list ...", "project list ...", "projects list -j -p 1-coduck -a"),
    gone("projects show ...", "project show ...", "projects show -j 3-launch"),
    gone("projects new ...", "project new ...", "projects new -p 1-coduck -l slow -t Launch"),
    gone("projects set ...", "project set ...", "projects set 3-launch state closed"),
    gone("projects add ...", "project add ...", "projects add -b 4-other 3-launch issues 2-wait-never-returns"),
    gone("projects remove ...", "project remove ...", "projects remove 3-launch issues 2-wait-never-returns"),
    gone("projects move ...", "project move ...", "projects move 3-launch issues 2-wait-never-returns"),
    gone("projects text ...", "project text ...", "projects text 3-launch brief.md"),
    gone("projects comments -u ...", "project show -u ...", "projects comments -u -j 3-launch"),
    gone("projects comments ...", "project comments ...", "projects comments -j 3-launch"),
    gone("projects comment ...", "project comment ...", "projects comment -w -l 3-4 3-launch comment.md"),
    gone("projects reply ...", "project reply ...", "projects reply 3-launch a1b2c3d4 answer.md"),
    gone("projects resolve ...", "project resolve ...", "projects resolve 3-launch a1b2c3d4"),
    gone("projects reopen ...", "project reopen ...", "projects reopen 3-launch a1b2c3d4"),
    gone("projects wait ...", "project wait ...", "projects wait -s 0123abcd -t 5 3-launch"),
    gone("issues list ...", "issue list ...", "issues list -j -p 1-coduck -s todo -l slow -a"),
    gone("issues inbox ...", "issue inbox ...", "issues inbox -j -p 1-coduck"),
    gone("issues show ...", "issue show ...", "issues show -j 2-wait-never-returns"),
    gone("issues new ...", "issue new ...", "issues new -p 1-coduck -s todo -l slow -i 3-launch -t Hang"),
    gone("issues set ...", "issue set ...", "issues set 2-wait-never-returns state in progress"),
    gone("issues add ...", "issue add ...", "issues add -b 5-first 2-wait-never-returns children 6-part"),
    gone("issues remove ...", "issue remove ...", "issues remove 2-wait-never-returns labels slow"),
    gone("issues move ...", "issue move ...", "issues move -b 5-first 2-wait-never-returns children 6-part"),
    gone("issues text ...", "issue text ...", "issues text 2-wait-never-returns text.md"),
    gone("issues comments -u ...", "issue show -u ...", "issues comments -u 2-wait-never-returns"),
    gone("issues comments ...", "issue comments ...", "issues comments -j 2-wait-never-returns"),
    gone("issues comment ...", "issue comment ...", "issues comment -l 3 2-wait-never-returns comment.md"),
    gone("issues reply ...", "issue reply ...", "issues reply -w 2-wait-never-returns a1b2c3d4 answer.md"),
    gone("issues resolve ...", "issue resolve ...", "issues resolve 2-wait-never-returns a1b2c3d4"),
    gone("issues reopen ...", "issue reopen ...", "issues reopen 2-wait-never-returns a1b2c3d4"),
    gone("issues wait ...", "issue wait ...", "issues wait -t 5 2-wait-never-returns"),
    gone("problems ...", "state problems ...", "problems -j"),
    gone("attach review NAME ...", "review attach -r NAME ...", "attach review 1-coduck:topic shot.png"),
    gone("attach issue ...", "issue attach ...", "attach issue 2-wait-never-returns shot.png"),
    gone("attach project ...", "project attach ...", "attach project 3-launch shot.png"),
    gone("attach product ...", "product attach ...", "attach product 1-coduck shot.png"),
    gone("watch -k reviews ...", "watch -k review ...", "watch -k reviews -p 1-coduck"),
    gone("watch -k issues ...", "watch -k issue ...", "watch -k issues -a"),
    gone("remote -d", "state remote remove", "remote -d"),
    gone("remote URL", "state remote set URL", "remote https://example.test/state.git"),
    gone("remote", "state remote show", "remote"),
    gone("held -t ID ...", "held retry ID ...", "held -t 3f2a"),
    gone("held -d ID ...", "held drop ID ...", "held -d 3f2a"),
    gone("held ...", "held list ...", "held -j"),
    gone("backup ...", "state backup ...", "backup backups/state default"),
    gone("switch NAME", "state switch NAME", "switch work"),
    gone("switch", "state list", "switch"),
    gone("join ...", "state join ...", "join work https://example.test/state.git"),
    gone("pr checkout ...", "gh pr checkout ...", "pr checkout 12", since="1.7.0"),
)

READS = (
    ("review", "list"),
    ("review", "show"),
    ("review", "comments"),
    ("issue", "list"),
    ("issue", "inbox"),
    ("issue", "show"),
    ("issue", "comments"),
    ("project", "list"),
    ("project", "show"),
    ("project", "comments"),
    ("product", "list"),
    ("product", "show"),
    ("held", "list"),
    ("state", "list"),
    ("state", "folder"),
    ("state", "problems"),
    ("state", "remote", "show"),
    ("changes",),
    ("docs",),
    # The commands of coduck gh sync that print a thing or a list, in the order of its help.
    ("gh", "sync", "list"),
    ("gh", "sync", "show"),
    ("gh", "sync", "plan"),
    ("gh", "sync", "status"),
    ("gh", "sync", "diff"),
    ("gh", "sync", "log"),
)


def is_placeholder(word: str) -> bool:
    return word.isalpha() and word.isupper()


def is_value(words: tuple[str, ...], at: int) -> bool:
    return at < len(words) and words[at] != REST and not words[at].startswith("-")


class Spelling(NamedTuple):
    first: tuple[str, ...]
    options: tuple[tuple[str, str | None], ...]
    positionals: tuple[str, ...]
    rest: bool


def spelling(words: tuple[str, ...]) -> Spelling:
    """The parts of the old or the new words of a spelling of GONE."""
    at = 0
    while is_value(words, at) and not is_placeholder(words[at]):
        at += 1
    first, options, positionals, rest = words[:at], [], [], False
    while at < len(words):
        if words[at] == REST:
            rest, at = True, at + 1
        elif words[at].startswith("-"):
            value = words[at + 1] if is_value(words, at + 1) else None
            options.append((words[at], value))
            at += 1 if value is None else 2
        else:
            positionals.append(words[at])
            at += 1
    return Spelling(first, tuple(options), tuple(positionals), rest)


def taken(call: tuple[str, ...], old: tuple[str, ...]) -> dict[str, str | list[str]] | None:
    """The words of the call that each placeholder of old takes, and under REST those it leaves; None where the call
    is not of old."""
    parts = spelling(old)
    if call[: len(parts.first)] != parts.first:
        return None
    left = list(call[len(parts.first) :])
    found: dict[str, str | list[str]] = {}
    for option, value in parts.options:
        at = next((n for n, word in enumerate(left) if word == option and (value is None or (n + 1 < len(left) and (is_placeholder(value) or left[n + 1] == value)))), None)
        if at is None:
            return None
        if value is not None and is_placeholder(value):
            found[value] = left[at + 1]
        del left[at : at + (1 if value is None else 2)]
    for placeholder in parts.positionals:
        at = next((n for n, word in enumerate(left) if not word.startswith("-")), None)
        if at is None:
            return None
        found[placeholder] = left.pop(at)
    if left and not parts.rest:
        return None
    found[REST] = left
    return found


def spelled_now(words: tuple[object, ...]) -> tuple[str, ...]:
    """A call of 1.5.0, its words from the first on, as it is typed now; the words as they are where no spelling of
    GONE is theirs."""
    call = tuple(map(str, words))
    at = 0
    while at < len(call) and call[at].startswith("-"):
        at += 2 if call[at] in TOP_VALUED else 1
    for one in GONE:
        found = taken(call[at:], one.old)
        if found is None:
            continue
        now = [*call[:at]]
        for word in one.new:
            value = found.get(word, word) if word == REST or is_placeholder(word) else word
            now += value if isinstance(value, list) else [value]
        return spelled_now(tuple(now)) if spelling(one.new).first == spelling(one.old).first else tuple(now)
    return call


TOP = tuple(dict.fromkeys(one.words[0] for one in TREE))
PREFIXES = {one.words[:n] for one in TREE for n in range(1, len(one.words) + 1)}


def searched() -> tuple[tuple[str, ...], ...]:
    """The spellings of GONE as a text names them after coduck: the first word where it is no command now, or else the
    first words with the options that chose the spelling, where those are no command now."""
    found = []
    for one in GONE:
        parts = spelling(one.old)
        if parts.first[0] not in TOP:
            words = parts.first[:1]
        else:
            words = parts.first
            for option, value in parts.options:
                words += (option,) if value is None or is_placeholder(value) else (option, value)
        if words not in PREFIXES:
            found.append(words)
    return tuple(dict.fromkeys(found))


SEARCHED = searched()


def named_gone(text: str) -> list[str]:
    """Every spelling of SEARCHED that the text names after coduck, -n NAME and -C DIR between them allowed, with the
    words of the text joined by single spaces."""
    joined = " ".join(text.split())
    return [
        f"coduck {' '.join(words)}"
        for words in SEARCHED
        if re.search(r"\bcoduck(?: -[nC] \S+)* " + re.escape(" ".join(words)) + r"(?![\w-])", joined)
    ]
