"""Rules 501 to 511, 515 to 519, 526 and 551: the command line is a tree of things and their verbs, with the same verb
for the same action on every thing; no flag chooses what a command does; a word that is no command is refused, and
only a near miss is named; the help lists the tree in its four groups; the caller's name and the folder stand before
the thing; and what a command of 1.5.0 printed, stored and decided by its word, its command in the tree prints, stores
and decides alike. The tree, the spellings that are gone and the commands that print JSON are the tables of
tests/commandcases.py; what 1.5.0 printed and stored is written here as its tests and tests/entrycases.py hold it."""

from __future__ import annotations

import contextlib
import difflib
import json
import os
import re
import select
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Generator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, NamedTuple

import pytest

import commandcases as cc
import entrycases as ec
import ghfixtures as gh
import ghsyncfixtures as gy
import gitfixtures as g
import gitstarts as gs
import joinfixtures as jf
import landingcases as lc
import logfixtures as lf
import remotefixtures as rf
import repositoryfixtures as rp
import statefixtures as sf
from conftest import AGENT, PRODUCT, REVIEWER, CoDuck, Result, Server, environment

NAME = f"{PRODUCT}:{g.BRANCH}"
OTHER_PRODUCT = "2-pond"
RELEASE = "release/1.5"
EDITED = g.NOTES_ON_BRANCH + "epsilon\n"
MOVED = g.NOTES_ON_BRANCH + "zeta\n"
NEW_TEXT = "# Read the record once\n\nThe record of a review is read from its ref once.\n"
SHOT = b"\x89PNG\r\n\x1a\n" + b"0" * 32
ISSUE, PROJECT = lf.ISSUE, rf.PROJECT
HEADINGS = {
    "Things": ("review", "issue", "project", "product", "server", "state"),
    "Starting work with git": ("worktree", "clone"),
    "Across things": ("watch", "held", "link", "changes", "skill", "docs", "version", "upgrade"),
    "Integrations": ("gh", "herdr"),
}
# Every part of the tree that has verbs of its own, by its words: the things, held, review note and state remote.
NODES = tuple(dict.fromkeys(one.words[:n] for one in cc.TREE for n in range(1, len(one.words))))
NO_GH = "coduck gh pr checkout runs gh, GitHub's command line program, which is not on the PATH; install it from https://cli.github.com and log in with gh auth login"
NOTHING_LEFT = "every review of the clones is in the state repository\n"
IN_FORMAT = "every review and every ref of comments of the state repository is in the format this version reads\n"
DIGITS = "ids of digits"
TEAM_URL = "https://example.test/team/state.git"
# Seconds a wait is given to start and read once before the news it must see is made.
STARTED = 3
WATCHER = "watching-session"


def verbs(node: tuple[str, ...]) -> tuple[str, ...]:
    """The verbs of a part of the tree, in the order of its help."""
    return tuple(dict.fromkeys(one.words[len(node)] for one in cc.TREE if one.words[: len(node)] == node and len(one.words) > len(node)))


def usage_line(text: str) -> str:
    """The usage a help opens with, without usage: and the [-h] every command has, its words joined by single
    spaces."""
    return " ".join(text.split("\n\n", 1)[0].split()).removeprefix("usage: ").replace(" [-h]", "", 1)


LISTED = re.compile(r" {2,}([a-z]+)(?: [a-z]+)?(?: {2,}\S.*)?")


def listed(lines: Sequence[str]) -> list[str]:
    """The commands or verbs a help lists, in its order: the first word of each line that holds a name of lowercase
    letters, alone or with a second word, and then nothing or its summary after two spaces or more, of those indented
    the least, so that a summary carried over to a line of its own is no name."""
    found = [(len(line) - len(line.lstrip(" ")), match[1]) for line in lines if (match := LISTED.fullmatch(line))]
    least = min((indent for indent, _ in found), default=0)
    return list(dict.fromkeys(word for indent, word in found if indent == least))


def under(text: str, heading: str) -> list[str]:
    """The lines of a help below the line of a heading, up to the next line that starts in its first column."""
    lines = text.split("\n")
    start = next(n for n, line in enumerate(lines) if line.strip().rstrip(":") == heading)
    end = next((n for n in range(start + 1, len(lines)) if lines[n] and not lines[n].startswith(" ")), len(lines))
    return lines[start + 1 : end]


def sentences(text: str) -> int:
    return len(re.findall(r"[.?!](?:\s|$)", text))


def refusal(word: str, names: Sequence[str], thing: tuple[str, ...] = ()) -> str:
    """Rule 509: the line that refuses word, where names are the commands of the top level or else the verbs of
    thing, with the most alike named where it is more than 0.8 alike."""
    near = max(names, key=lambda name: difflib.SequenceMatcher(None, word, name).ratio())
    said = f", did you mean {near}?" if difflib.SequenceMatcher(None, word, near).ratio() > 0.8 else ";"
    where = " ".join(thing)
    return f"coduck: {word} is no verb of {where}{said} coduck {where} -h lists them\n" if thing else f"coduck: {word} is no command{said} coduck -h lists them\n"


def last_version(out: str) -> str:
    last = out.rstrip("\n").rsplit("\n", 1)[-1]
    assert last.startswith("version: "), f"the output ends with {last!r}, not with a version"
    return last.removeprefix("version: ")


def subjects_since(store: Path, ref: str, before: str | None) -> list[str]:
    """The subjects of the commits ref holds that before does not, oldest first."""
    found = []
    for sha in g.history(store, ref) if g.rev_parse(store, ref) is not None else []:
        if sha == before:
            break
        found.append(g.commit_info(store, sha).message.split("\n", 1)[0])
    return found[::-1]


def logged() -> list[dict]:
    return lf.entries() if lf.log_file().exists() else []


def kinds_since(before: list[dict]) -> list[str]:
    seen = {entry["id"] for entry in before}
    return [entry["kind"] for entry in logged() if entry["id"] not in seen]


# Rule 501, the tree.


def test_the_top_level_holds_exactly_these_commands(coduck, tmp_path):
    helped = coduck(tmp_path, "-h")
    each = {word: coduck(tmp_path, word, "-h") for word in cc.TOP}

    assert (helped.status, helped.err) == (0, "")
    assert [word for heading in HEADINGS for word in listed(under(helped.out, heading))] == list(cc.TOP)
    assert cc.TOP == tuple(word for group in HEADINGS.values() for word in group)
    assert {word: ran.status for word, ran in each.items() if ran.status != 0} == {}


def test_each_thing_holds_exactly_these_verbs(coduck, tmp_path):
    helped = {one.words: coduck(tmp_path, *one.words, "-h") for one in cc.TREE}
    nodes = {node: coduck(tmp_path, *node, "-h") for node in NODES}

    assert {words: ran.status for words, ran in helped.items() if ran.status != 0} == {}
    assert {words: usage_line(ran.out) for words, ran in helped.items()} == {one.words: one.usage for one in cc.TREE}
    assert {node: listed(ran.out.split("\n")) for node, ran in nodes.items()} == {node: list(verbs(node)) for node in NODES}


def test_a_thing_without_a_verb_prints_its_help_and_exits_2(coduck, tmp_path):
    bare = {node: coduck(tmp_path, *node) for node in NODES}
    helped = {node: coduck(tmp_path, *node, "-h") for node in NODES}

    assert {node: (ran.status, ran.out, ran.err) for node, ran in bare.items()} == {node: (2, "", helped[node].out) for node in NODES}
    assert {node: helped[node].status for node in NODES} == dict.fromkeys(NODES, 0)


# Rules 503 and 516 of a review: each verb, a short run of it, and what its command of 1.5.0 printed and stored.


@dataclass
class Bench:
    """A review of the branch of the repo of the tests and its worktree, the server and the command, and the ids the
    steps made."""

    repo: g.Repo
    coduck: CoDuck
    note: Callable[[str], Path]
    server: Server
    store: Path
    tmp_path: Path
    name: str = NAME
    ids: dict[str, str] = field(default_factory=dict)

    @property
    def ref(self) -> str:
        return g.review_ref(self.name)

    def tip(self) -> str | None:
        return g.rev_parse(self.store, self.ref)

    def record(self) -> g.ReviewTree:
        return g.read_review(self.store, self.name)

    def run(self, *words: object, cwd: Path | None = None) -> Result:
        return self.coduck(cwd or self.repo.worktree, *words)

    def values(self) -> dict[str, str]:
        return {"name": self.name, "agent": AGENT, "reviewer": REVIEWER, "title": g.TITLE, **self.ids}

    def word(self, given: str) -> object:
        """A word of a call: a file holding the text after TEXT:, the picture for SHOT, or the word with the values of
        the bench in the place of their names."""
        if given.startswith("TEXT:"):
            return self.note(given.removeprefix("TEXT:"))
        if given == "SHOT":
            shot = self.tmp_path / "shot.png"
            shot.write_bytes(SHOT)
            return shot
        return given.format(**self.values())


@pytest.fixture
def bench(repo, coduck, note, start_server, isolated, tmp_path) -> Bench:
    return Bench(repo, coduck, note, start_server(argv=gs.quiet_server()), sf.state_path(isolated), tmp_path)


def opened(bench: Bench) -> None:
    bench.name = bench.coduck.opened(bench.run("review", "new", bench.note(g.DESCRIPTION)))


def named_before(bench: Bench) -> None:
    sf.hand_commit(bench.store, {f"products/{OTHER_PRODUCT}.md": sf.product("Pond")})
    g.move_signal(bench.store)
    bench.name = g.named_before(bench.store, bench.name)


STEPS: dict[str, Callable[[Bench], object]] = {
    "opened": opened,
    "release": lambda b: g.create_branch(b.repo.root, RELEASE, "main"),
    "named before": named_before,
    "labelled": lambda b: b.server.labels(b.name, add=["slow", "backport"]).expect_ok(),
    "thread": lambda b: b.ids.update(thread=b.server.new_thread(b.name, path="notes.txt", side="new", lines=(1, 1), commit=g.head(b.repo.worktree), body="Why alpha?")),
    "resolved": lambda b: b.server.act_ok(b.name, "direct", "resolve", thread=b.ids["thread"]),
    "note": lambda b: b.ids.update(note=b.server.post(f"{b.server.at(b.name)}/notes", {"text": "Measured once."}).expect_ok().json["note"]),
    "edit": lambda b: b.ids.update(edit=b.server.act_ok(b.name, "direct", "edit", path="notes.txt", commit=g.head(b.repo.worktree), text=EDITED).json["edit"]),
    "stopped": lambda b: b.server.stop(),
    "moved": lambda b: b.ids.update(head=g.commit_files(b.repo.worktree, {"notes.txt": MOVED}, "Add zeta")),
    "approved": lambda b: b.server.post_all(b.name, "approve").expect_ok(),
    "pushed": lambda b: g.pushed(b.repo.worktree),
    "seen": lambda b: b.ids.update(version=g.version_of(b.store, b.ref)),
    "asked": lambda b: b.server.act_ok(b.name, "direct", "reply", thread="conversation", body="Which status?"),
}


def thread_blocks(shown: str) -> list[str]:
    """The blocks of what review show printed that are threads, the conversation among them, in their order."""
    return [block for block in shown.rstrip("\n").split("\n\n") if block.startswith(("thread ", "conversation"))]


def comments_of(bench: Bench) -> str:
    """Rule 503: what review comments prints, the threads as review show prints them and its version."""
    shown = bench.coduck.ok(bench.repo.worktree, "review", "show").out
    return "\n\n".join([*thread_blocks(shown), f"version: {last_version(shown)}"]) + "\n"


class Verb(NamedTuple):
    """A run of a verb of a review: the steps before it and the words after coduck; what its command of 1.5.0
    printed, the words given with the values of the bench, or as a pattern, or as a reader of the bench gives it;
    the subjects of the commits it put on the review's ref, oldest first; and what the review holds after it, by a
    reader of the bench and the value it must give."""

    steps: tuple[str, ...]
    words: tuple[str, ...]
    out: str | Callable[[Bench], str]
    subjects: tuple[str, ...] = ()
    holds: Callable[[Bench], object] | None = None
    value: Callable[[Bench], object] | None = None
    pattern: bool = False


OPENED = ("opened",)
REVIEW_VERBS = {
    "new": Verb((), ("review", "new", "TEXT:" + g.DESCRIPTION), "opened review {name} of feature for product 1-coduck\n", ("open review {name} by {agent}",), lambda b: b.record().review["branch"], lambda b: g.BRANCH),
    "list": Verb(OPENED, ("review", "list"), "{name}  needs-input  1-coduck  feature into main  {title}\n"),
    "show": Verb((*OPENED, "seen"), ("review", "show"), "{title}\n{name}, product 1-coduck \\(CoDuck\\), opened by {agent} at \\S+\n(?:.*\n)*\ndescription\n(?:.*\n)*\nversion: {version}\n", pattern=True),
    "show -u": Verb((*OPENED, "asked"), ("review", "show", "-u"), "conversation\n  {reviewer} at \\S+:\n    Which status\\?\n\nversion: [0-9a-f]{{32}}\n", pattern=True),
    "comments": Verb((*OPENED, "thread", "asked"), ("review", "comments"), comments_of),
    "text": Verb(OPENED, ("review", "text", "TEXT:" + NEW_TEXT), "text: review {name}\n", ("describe by {agent}",), lambda b: b.record().description, lambda b: NEW_TEXT),
    "set base": Verb((*OPENED, "release"), ("review", "set", "base", RELEASE), "review {name} is against release/1.5\n", ("base by {agent}",), lambda b: b.record().review["base"], lambda b: RELEASE),
    "set product": Verb((*OPENED, "named before"), ("review", "set", "-r", "{name}", "product", OTHER_PRODUCT), f"product of review {{name}}: {OTHER_PRODUCT}\n", ("product by {agent}",), lambda b: b.record().review["product"], lambda b: OTHER_PRODUCT),
    "add labels": Verb(OPENED, ("review", "add", "labels", "slow", "backport"), "labels of review {name}: slow, backport\n", ("labels by {agent}",), lambda b: b.server.review(b.name)["labels"], lambda b: ["slow", "backport"]),
    "remove labels": Verb((*OPENED, "labelled"), ("review", "remove", "labels", "slow"), "labels of review {name}: backport\n", ("labels by {agent}",), lambda b: b.server.review(b.name)["labels"], lambda b: ["backport"]),
    "attach": Verb(OPENED, ("review", "attach", "SHOT"), "![shot.png](/assets/branches/1-coduck/feature/%401/shot.png)\n", (), lambda b: sf.subjects(b.store)[0], lambda b: f"attach shot.png to review {b.name}"),
    "comment": Verb(OPENED, ("review", "comment", "notes.txt:1", "TEXT:Why alpha?"), "comment: review {name}, thread [0-9a-f]{{8}}\n", ("comment by {agent}",), lambda b: [b.record().messages(tid) for tid in b.record().threads if tid != "conversation"], lambda b: [["Why alpha?"]], pattern=True),
    "reply": Verb(OPENED, ("review", "reply", "conversation", "TEXT:Pushed."), "reply: review {name}, thread conversation\n", ("reply by {agent}",), lambda b: b.record().messages("conversation"), lambda b: ["Pushed."]),
    "resolve": Verb((*OPENED, "thread"), ("review", "resolve", "{thread}"), "resolve: review {name}\n", ("resolve by {agent}",), lambda b: b.server.thread(b.name, b.ids["thread"])["state"], lambda b: "resolved"),
    "reopen": Verb((*OPENED, "thread", "resolved"), ("review", "reopen", "{thread}"), "reopen: review {name}\n", ("reopen by {agent}",), lambda b: b.server.thread(b.name, b.ids["thread"])["state"], lambda b: "open"),
    "wait": Verb((*OPENED, "seen", "asked"), ("review", "wait", "-s", "{version}", "-t", "20"), "reply by {reviewer}\n  conversation\n    {reviewer} at \\S+:\n      Which status\\?\nversion: [0-9a-f]{{32}}\n", pattern=True),
    "note add": Verb(OPENED, ("review", "note", "add", "TEXT:Measured once."), "added note [0-9a-f]{{8}} to review {name}\n", ("note by {agent}",), lambda b: [note["text"] for note in b.server.review(b.name)["notes"]], lambda b: ["Measured once."], pattern=True),
    "note edit": Verb((*OPENED, "note"), ("review", "note", "edit", "{note}", "TEXT:Measured twice."), "changed note {note} of review {name}\n", ("note by {agent}",), lambda b: [note["text"] for note in b.server.review(b.name)["notes"]], lambda b: ["Measured twice."]),
    "note remove": Verb((*OPENED, "note"), ("review", "note", "remove", "{note}"), "removed note {note} from review {name}\n", ("note by {agent}",), lambda b: b.server.review(b.name)["notes"], lambda b: []),
    "pull": Verb((*OPENED, "edit"), ("review", "pull"), "took edit {edit} of notes.txt by {reviewer} into the worktree and its index\n", ("pull by {agent}",), lambda b: (b.repo.worktree / "notes.txt").read_text(), lambda b: EDITED),
    "head": Verb((*OPENED, "stopped", "moved"), ("review", "head"), "review {name} records head {head}\n", ("head by {agent}",), lambda b: b.record().review["head"], lambda b: b.ids["head"]),
    "ready": Verb((*OPENED, "approved", "pushed"), ("review", "ready"), "review {name} is ready\n", ("remote by {agent}", "ready by {agent}"), lambda b: b.server.review(b.name)["status"], lambda b: "ready"),
    "done": Verb(OPENED, ("review", "done"), "review {name} is done\n", ("done by {agent}",), lambda b: b.record().review["state"], lambda b: "done"),
}


def performed(bench: Bench, case: Verb) -> tuple[Result, str | None, list[dict]]:
    """Makes the steps, then runs the verb: answers its result, the tip of the review's ref and the log before it."""
    for step in case.steps:
        STEPS[step](bench)
    before, entries = bench.tip(), logged()
    return bench.run(*(bench.word(word) for word in case.words)), before, entries


def printed(bench: Bench, case: Verb, out: str) -> bool:
    if callable(case.out):
        return out == case.out(bench)
    if case.pattern:
        return re.fullmatch(case.out.format(**{key: re.escape(value) for key, value in bench.values().items()}), out) is not None
    return out == case.out.format(**bench.values())


@pytest.mark.parametrize("verb", list(REVIEW_VERBS))
def test_every_verb_of_a_review_does_what_its_command_of_1_5_0_did(bench, verb):
    case = REVIEW_VERBS[verb]

    ran, before, _ = performed(bench, case)

    assert (ran.status, ran.err) == (0, ""), ran.err
    assert printed(bench, case, ran.out), ran.out
    assert subjects_since(bench.store, bench.ref, before) == [subject.format(**bench.values()) for subject in case.subjects]
    if case.holds is not None and case.value is not None:
        assert case.holds(bench) == case.value(bench)


def test_review_comments_prints_the_threads_alone(bench):
    opened(bench)
    head = g.head(bench.repo.worktree)
    tid = bench.server.new_thread(bench.name, path="notes.txt", side="new", lines=(2, 2), commit=head, body="Why beta?")
    bench.run("review", "reply", tid, bench.note("Beta stays."))
    bench.server.act_ok(bench.name, "direct", "reply", thread="conversation", body="Which status?")
    bench.server.act_ok(bench.name, "direct", "edit", path="notes.txt", commit=head, text=EDITED)
    bench.run("review", "note", "add", bench.note("Measured once."))
    shown = bench.coduck.ok(bench.repo.worktree, "review", "show").out
    as_json = json.loads(bench.coduck.ok(bench.repo.worktree, "review", "show", "-j").out)

    comments = bench.run("review", "comments")
    from_outside = bench.run("review", "comments", "-r", bench.name, cwd=bench.tmp_path)
    comments_json = bench.run("review", "comments", "-j")

    blocks = thread_blocks(shown)
    assert sorted(block.split("\n", 1)[0] for block in blocks) == ["conversation", f"thread {tid} on notes.txt, line 2, open, now line 2"]
    assert sf.outcome(comments) == (0, "\n\n".join([*blocks, f"version: {last_version(shown)}"]) + "\n", "")
    assert sf.outcome(from_outside) == sf.outcome(comments)
    for left_out in ("description", "Measured once.", "edit ", g.TITLE):
        assert left_out not in comments.out
    assert (comments_json.status, json.loads(comments_json.out)) == (0, {"threads": as_json["threads"], "version": as_json["version"]})


# Rule 504: the verbs of an issue, a project and a product.


@pytest.mark.parametrize(("kind", "name", "title"), [("issue", ISSUE, "Push the state"), ("project", PROJECT, "A remote for the state")])
def test_show_u_of_an_issue_and_a_project_prints_what_waits_on_the_caller(server, coduck, isolated, note, tmp_path, kind, name, title):
    """Rules 504 and 513: show -u prints what comments -u printed, the head line of the thing, the threads that wait
    on the caller and the version of the comments, and with -j the comments as the server answers them with those
    threads alone; the loop of an agent is show -u, then wait -s with the version it printed."""
    sf.seed(isolated, lf.FILES)
    folder = f"{kind}s"
    coduck.ok(tmp_path, kind, "comment", name, note("Is the remote set?"))
    waiting = server.new_comment(folder, name, "Which remote?")
    every = coduck.ok(tmp_path, kind, "comments", name).out
    every_json = json.loads(coduck.ok(tmp_path, kind, "comments", "-j", name).out)

    shown = coduck(tmp_path, kind, "show", "-u", name)
    shown_json = coduck(tmp_path, kind, "show", "-u", "-j", name)
    plain = coduck(tmp_path, kind, "show", name)
    server.new_comment(folder, name, "And which branch?")
    woke = coduck(tmp_path, kind, "wait", "-s", last_version(shown.out), "-t", "20", name)

    lines = every.rstrip("\n").split("\n")
    starts = [n for n, line in enumerate(lines) if line.startswith("thread ")]
    blocks = {lines[n].split(" ", 2)[1]: lines[n : (starts + [len(lines) - 1])[i + 1]] for i, n in enumerate(starts)}
    assert sf.outcome(shown) == (0, "\n".join([f"{kind} {name}: {title}", *blocks[waiting], lines[-1]]) + "\n", "")
    assert (shown_json.status, json.loads(shown_json.out)) == (0, every_json | {"threads": [thread for thread in every_json["threads"] if thread["id"] == waiting]})
    assert (plain.status, plain.out.split("\n", 1)[0]) == (0, f"{kind} {name}: {title}")
    assert (woke.status, "And which branch?" in woke.out) == (0, True), woke.err
    assert woke.out.rstrip("\n").rsplit("\n", 1)[-1].startswith("version: ")


@pytest.mark.parametrize(("kind", "name"), [("issue", ISSUE), ("project", PROJECT)])
def test_comments_takes_no_u(coduck, isolated, note, tmp_path, kind, name):
    sf.seed(isolated, lf.FILES)
    coduck.ok(tmp_path, kind, "comment", name, note("Is the remote set?"))

    refused = [coduck(tmp_path, kind, "comments", *words, name) for words in (("-u",), ("-u", "-j"))]
    every = coduck(tmp_path, kind, "comments", name)

    assert [(ran.status, ran.out) for ran in refused] == [(2, "")] * 2
    assert ["-u" in ran.err for ran in refused] == [True, True]
    assert (every.status, "Is the remote set?" in every.out) == (0, True), every.err


def test_a_product_registers_and_unregisters_a_clone(repo, coduck, isolated):
    clone = str(repo.git_dir.resolve())
    registry = isolated.state / "coduck" / "clones.json"
    named = f"clone {clone} is a clone of product {PRODUCT} on this machine\n"
    dropped = f"clone {clone} is no longer a clone of product {PRODUCT} on this machine\n"

    found = coduck(repo.worktree, "product", "register")
    held = registry.read_text()
    out = coduck(repo.worktree, "product", "unregister")
    none_left = coduck(repo.worktree, "product", "unregister")
    by_name = coduck(repo.worktree, "product", "register", PRODUCT)
    by_words = coduck(repo.worktree, "product", "register", "coduck")
    out_by_name = coduck(repo.worktree, "product", "unregister", PRODUCT)
    not_there = coduck(repo.worktree, "product", "unregister", PRODUCT)
    refused = [coduck(repo.worktree, "product", *words) for words in (("register", "-p", PRODUCT), ("register", "-d"), ("unregister", "-p", PRODUCT), ("register", "-r", NAME))]

    assert [sf.outcome(ran) for ran in (found, out, none_left)] == [(0, named, ""), (0, dropped, ""), (0, f"clone {clone} is in the registry for no product\n", "")]
    assert clone in held
    assert [sf.outcome(ran) for ran in (by_name, by_words, out_by_name, not_there)] == [(0, named, ""), (0, named, ""), (0, dropped, ""), (0, f"clone {clone} is not in the registry for product {PRODUCT}\n", "")]
    assert [(ran.status, ran.out) for ran in refused] == [(2, "")] * len(refused)


def test_unset_drops_a_products_origin(coduck, isolated, tmp_path):
    sf.seed(isolated, {f"products/{PRODUCT}.md": sf.product("CoDuck", origin=g.ORIGIN)})
    store = sf.state_path(isolated)
    before = sf.main(store)

    dropped = coduck(tmp_path, "product", "unset", PRODUCT, "origin")
    refused = [coduck(tmp_path, "product", *words) for words in (("unset", PRODUCT, "title"), ("unset", PRODUCT, "origin", g.ORIGIN), ("set", "-d", PRODUCT, "origin"), ("set", PRODUCT, "origin"))]
    after = sf.main(store)

    assert sf.outcome(dropped) == (0, f"origin of product {PRODUCT}: none\n", "")
    assert subjects_since(store, sf.MAIN, before) == [f"remove origin of product {PRODUCT}"]
    assert sf.file_at(store, f"products/{PRODUCT}.md") == sf.product("CoDuck")
    assert [(ran.status, ran.out) for ran in refused] == [(2, "")] * len(refused)
    assert sf.main(store) == after


def test_attach_is_a_verb_of_each_thing(repo, coduck, isolated, note, tmp_path):
    sf.seed(isolated, lf.FILES)
    store = sf.state_path(isolated)
    shot = tmp_path / "shot.png"
    shot.write_bytes(SHOT)
    other = tmp_path / "other.png"
    other.write_bytes(SHOT + b"1")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))

    attached = [
        coduck(repo.worktree, "review", "attach", shot),
        coduck(tmp_path, "review", "attach", "-r", name, other),
        coduck(tmp_path, "issue", "attach", ISSUE, shot),
        coduck(tmp_path, "project", "attach", PROJECT, shot),
        coduck(tmp_path, "product", "attach", PRODUCT, shot),
    ]
    refused = [coduck(tmp_path, "attach", kind, thing, shot) for kind, thing in (("review", name), ("issue", ISSUE), ("project", PROJECT), ("product", PRODUCT))]

    assert [sf.outcome(ran) for ran in attached] == [
        (0, "![shot.png](/assets/branches/1-coduck/feature/%401/shot.png)\n", ""),
        (0, "![other.png](/assets/branches/1-coduck/feature/%401/other.png)\n", ""),
        (0, f"![shot.png](/assets/issues/{ISSUE}/shot.png)\n", ""),
        (0, f"![shot.png](/assets/projects/{PROJECT}/shot.png)\n", ""),
        (0, f"![shot.png](/assets/products/{PRODUCT}/shot.png)\n", ""),
    ]
    assert [path for path in sf.files_at(store) if path.startswith("assets/")] == sorted(
        ["assets/branches/1-coduck/feature/@1/shot.png", "assets/branches/1-coduck/feature/@1/other.png", f"assets/issues/{ISSUE}/shot.png", f"assets/projects/{PROJECT}/shot.png", f"assets/products/{PRODUCT}/shot.png"]
    )
    assert [(ran.status, ran.out, ran.err) for ran in refused] == [(2, "", refusal("attach", cc.TOP))] * len(refused)


# Rule 505: the server and the state repository.


def server_run(coduck, start_server, isolated, tmp_path) -> None:
    sf.seed(isolated, sf.PRODUCTS)
    served = start_server(argv=[sys.executable, "-m", "coduck", "server", "run", "-p", "0"])

    assert served.get("/api/state").expect_ok().json["name"] == "default"
    assert served.first_line.startswith("listening on http://127.0.0.1:")


def server_key(coduck, start_server, isolated, tmp_path) -> None:
    sf.seed(isolated, sf.PRODUCTS)
    start_server(argv=gs.quiet_server()).stop()

    printed_key = coduck(tmp_path, "server", "key")

    assert sf.outcome(printed_key) == (0, (rp.state_folder(isolated) / "key").read_text().strip() + "\n", "")


def state_list(coduck, start_server, isolated, tmp_path) -> None:
    sf.seed(isolated, sf.PRODUCTS)
    rp.made(isolated, "team", sf.PRODUCTS, url=TEAM_URL, letter="b")

    listing = coduck(tmp_path, "state", "list")

    assert sf.outcome(listing) == (0, rp.listed([("default", str(sf.seeded_remote(isolated)), DIGITS), ("team", TEAM_URL, "instance b")], "default"), "")


def state_switch(coduck, start_server, isolated, tmp_path) -> None:
    sf.seed(isolated, sf.PRODUCTS)
    rp.made(isolated, "team", sf.PRODUCTS)

    switched = coduck(tmp_path, "state", "switch", "team")
    again = coduck(tmp_path, "state", "switch", "team")

    assert sf.outcome(switched) == (0, rp.switched("team", "default"), "")
    assert sf.outcome(again) == (0, "the current state repository is team already\n", "")
    assert rp.current(isolated) == "team\n"


def state_join(coduck, start_server, isolated, tmp_path) -> None:
    sf.seed(isolated, sf.PRODUCTS, remote=False)
    remote = jf.remote_of(tmp_path, jf.FILES | {"format": "1\n"}, "pond.git")

    joined = coduck(tmp_path, "state", "join", "pond", remote, env=rf.configured())

    assert sf.outcome(joined) == (0, jf.joined("pond", remote, "b"), "")
    assert rp.current(isolated) == "pond\n"


def state_remote(coduck, start_server, isolated, tmp_path) -> None:
    sf.seed(isolated, sf.PRODUCTS)
    bare = g.init_bare(tmp_path / "remotes" / "state.git")

    shown = coduck(tmp_path, "state", "remote", "show")
    made = coduck(tmp_path, "state", "remote", "set", bare)
    shown_again = coduck(tmp_path, "state", "remote", "show")
    removed = coduck(tmp_path, "state", "remote", "remove")
    none_left = coduck(tmp_path, "state", "remote", "show")

    assert sf.outcome(shown) == (0, f"remote: {sf.seeded_remote(isolated)}\n", "")
    assert sf.outcome(made) == (0, f"the state repository pushes to {bare}\n", "")
    assert sf.outcome(shown_again) == (0, f"remote: {bare}\n", "")
    assert sf.outcome(removed) == (0, "the state repository has no remote\n", "")
    assert sf.outcome(none_left) == (0, "no remote\n", "")


def state_backup(coduck, start_server, isolated, tmp_path) -> None:
    sf.seed(isolated, sf.PRODUCTS)
    store = sf.state_path(isolated)
    folder = tmp_path / "backup"

    made = coduck(tmp_path, "state", "backup", folder)

    assert sf.outcome(made) == (0, f"backed up the state repository {store} into {folder}\n", "")
    assert rp.bundled(tmp_path, folder / "state.bundle") == {sf.MAIN: sf.main(store)}
    assert (folder / "remote").read_text() == f"{sf.seeded_remote(isolated)}\n"


def state_migrate(coduck, start_server, isolated, tmp_path) -> None:
    sf.seed(isolated, sf.PRODUCTS)

    migrated = coduck(tmp_path, "state", "migrate")

    assert sf.outcome(migrated) == (0, NOTHING_LEFT + IN_FORMAT, "")


def state_problems(coduck, start_server, isolated, tmp_path) -> None:
    sf.seed(isolated, sf.PRODUCTS)

    found = coduck(tmp_path, "state", "problems")
    broken = sf.hand_commit(sf.state_path(isolated), {"issues/7-no-header.md": "no heading\n"})
    found_again = coduck(tmp_path, "state", "problems")

    assert sf.outcome(found) == (0, "no problems in 2 products, 0 projects and 0 issues\n", "")
    assert broken and (found_again.status, found_again.err) == (1, "")
    assert "issues/7-no-header.md" in found_again.out


SERVER_AND_STATE = {
    "server run": server_run,
    "server key": server_key,
    "state list": state_list,
    "state switch": state_switch,
    "state join": state_join,
    "state remote show, set and remove": state_remote,
    "state backup": state_backup,
    "state migrate": state_migrate,
    "state problems": state_problems,
}


@pytest.mark.parametrize("row", list(SERVER_AND_STATE))
def test_the_server_and_the_state_have_these_verbs(row, coduck, start_server, isolated, tmp_path):
    SERVER_AND_STATE[row](coduck, start_server, isolated, tmp_path)


# Rule 506: held lists, retries and drops by verb.


def held_notes(bench: lf.Bench, count: int) -> tuple[str, list[str], list[str]]:
    """A review with count notes, each changed by another instance's reviewer, whose commit the remote holds, and here
    by the agent from the text it was made with, so that the replay holds each change back: answers the review's
    name, the notes and the ids of the held entries."""
    name = bench.open()
    ref = g.review_ref(name)
    notes = []
    for n in range(count):
        added = bench.ok("review", "note", "add", bench.note(f"Waits for the base {n + 1}.")).out
        found = re.fullmatch(rf"added note (\S+) to review {re.escape(name)}\n", added)
        assert found is not None, added
        notes.append(found[1])
    before = bench.tip(ref)
    files = {}
    for nid in notes:
        record = json.loads(g.read_blob(bench.store, before, f"notes/{nid}.json") or "{}")
        files[f"notes/{nid}.json"] = json.dumps(record | {"text": "Waits for the other review.", "changedBy": "Ada", "changedRole": "reviewer", "changedAt": "2026-12-08T09:30:00+00:00"}, indent=2, ensure_ascii=False) + "\n"
    theirs = lf.instance_commit(bench.store, before, files, "note by Ada", "Ada", "reviewer")
    ids = []
    for nid in notes:
        bench.ok("review", "note", "edit", nid, bench.note("Waits for the release."))
        ids.append(lf.action_of(bench.store, bench.tip(ref)))
    lf.fetched(bench.store, ref, theirs)
    ran = lf.replay(bench.tmp_path, [ref])
    assert (ran.status, ran.err) == (0, "")
    return name, notes, ids


def test_held_lists_retries_and_drops_by_verb(repo, coduck, isolated, note, start_server, tmp_path):
    bench = lf.bench_maker(repo, coduck, isolated, note, tmp_path)()
    name, notes, ids = held_notes(bench, 2)
    made = {lf.entry_id(entry): entry["at"] for entry in lf.actions().held()}
    server = start_server(None, gs.quiet_server())
    answer = server.get("/api/held").expect_ok().json

    listed_now = bench.run("held", "list", cwd=tmp_path)
    as_json = bench.run("held", "list", "-j", cwd=tmp_path)
    retried = bench.run("held", "retry", ids[0], cwd=tmp_path)
    dropped = bench.run("held", "drop", ids[1], cwd=tmp_path)
    refused = [bench.run("held", *words, cwd=tmp_path) for words in (("-t", ids[0]), ("-d", ids[0]), ("-j",), ("list", "-t", ids[0]), ("drop", "-d", ids[0]))]
    bare = bench.run("held", cwd=tmp_path)
    helped = bench.run("held", "-h", cwd=tmp_path)

    blocks = [f"held {eid}: note on review {name}, made by {AGENT} at {made[eid]}\n  note {nid} changed meanwhile\n" for nid, eid in reversed(list(zip(notes, ids, strict=True)))]
    assert (listed_now.status, listed_now.err) == (0, "")
    assert listed_now.out.startswith("\n".join(blocks) + "pending: 0, held back: 2, log: ")
    assert (as_json.status, json.loads(as_json.out)) == (0, answer)
    assert sf.outcome(retried) == (1, "", f"coduck: {ids[0]} is held back again: note {notes[0]} changed meanwhile\n")
    assert sf.outcome(dropped) == (0, f"dropped {ids[1]}: note on review {name}\n", "")
    assert [(ran.status, ran.out) for ran in refused] == [(2, "")] * len(refused)
    assert (bare.status, bare.out, bare.err) == (2, "", helped.out)
    assert lf.held_ids() == [ids[0]]


# Rule 507: no flag chooses what a command does.

GONE_FLAGS = {"-d", "-e"}
# The two pairs of options that exclude each other and stay: a title beside a file of new, and -p beside -t of clone.
EXCLUDING = ("(-t TITLE [FILE] | FILE)", "[-p PRODUCT | -t TITLE]")


def chooser(one: cc.Command, usage: str) -> list[str]:
    """What in a usage line lets a flag choose what the command does: an option that went, -t of held, -u of
    comments, or a choice between options other than those of EXCLUDING."""
    options = set(re.findall(r"(?<![\w-])-[a-zA-Z](?![\w-])", usage))
    found = sorted(options & GONE_FLAGS)
    if one.words[0] == "held" and "-t" in options:
        found.append("-t")
    if one.words[-1] == "comments" and "-u" in options:
        found.append("-u")
    rest = usage
    for allowed in EXCLUDING:
        rest = rest.replace(allowed, "")
    return found + (["|"] if "|" in rest else [])


def test_no_flag_of_the_tree_chooses_what_a_command_does(coduck, tmp_path):
    went = [one for one in cc.TREE if one.words[0] in ("held",) or one.words[:2] in (("review", "note"), ("state", "remote"), ("review", "add"), ("review", "remove")) or one.words[-1] in ("comments", "register", "unregister", "set", "unset")]
    printed_usage = {one.words: usage_line(coduck(tmp_path, *one.words, "-h").out) for one in went}

    assert {one.words: chooser(one, one.usage) for one in cc.TREE if chooser(one, one.usage)} == {}
    assert {one.words: chooser(one, printed_usage[one.words]) for one in went if chooser(one, printed_usage[one.words])} == {}
    assert [one.words for one in cc.TREE if one.usage.count("|") > 0] == [("issue", "new"), ("project", "new"), ("product", "new"), ("clone",)]


# Rule 508: every command that prints a thing or a list takes -j.


def test_every_command_that_prints_a_thing_takes_j_and_prints_json(repo, coduck, isolated, note, start_server, tmp_path):
    sf.seed(isolated, lf.FILES)
    server = start_server(None, gs.quiet_server())
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    server.new_thread(name, path="notes.txt", side="new", lines=(1, 1), commit=g.head(repo.worktree), body="Why alpha?")
    for folder, thing in (("issues", ISSUE), ("projects", PROJECT)):
        server.new_comment(folder, thing, "Which remote?")
    sync = gy.started(tmp_path)
    sync.github.repo(gy.REPO)
    (tmp_path / "issue-files").mkdir()
    gy.kept("notes", gy.files_config(tmp_path / "issue-files"))
    named: dict[tuple[str, ...], tuple[str, ...]] = {("issue", "show"): (ISSUE,), ("issue", "comments"): (ISSUE,), ("project", "show"): (PROJECT,), ("project", "comments"): (PROJECT,), ("product", "show"): (PRODUCT,)}
    named |= dict.fromkeys((("gh", "sync", "show"), ("gh", "sync", "plan"), ("gh", "sync", "status"), ("gh", "sync", "log")), ("notes",))
    gy.paired("notes", tmp_path / "issue-files" / "1-fold.md", f"{gy.REPO}#1")
    named[("gh", "sync", "diff")] = (str(tmp_path / "issue-files" / "1-fold.md"),)

    ran = {words: coduck(repo.worktree, *words, "-j", *named.get(words, ()), env={**sync.stand_in.env()}) for words in cc.READS}
    plain = {words: coduck(repo.worktree, *words, *named.get(words, ())) for words in (("state", "list"), ("state", "remote", "show"))}
    shown = json.loads(coduck.ok(repo.worktree, "review", "show", "-j").out)

    assert {words: result.status for words, result in ran.items() if result.status != 0} == {}
    found: dict[tuple[str, ...], Any] = {}
    for words, result in ran.items():
        try:
            found[words] = json.loads(result.out)
        except json.JSONDecodeError:
            found[words] = None
    assert [words for words, value in found.items() if value is None] == []
    assert found[("review", "comments")] == {"threads": shown["threads"], "version": shown["version"]}
    assert found[("held", "list")] == server.get("/api/held").expect_ok().json
    assert (found[("issue", "list")]["issues"][0]["name"], found[("project", "list")]["projects"][0]["name"]) == (ISSUE, PROJECT)
    states, remote_shown = found[("state", "list")], found[("state", "remote", "show")]
    assert isinstance(states, dict) and "default" in json.dumps(states) and str(sf.seeded_remote(isolated)) in json.dumps(states)
    assert (plain[("state", "remote", "show")].out, remote_shown) == (f"remote: {sf.seeded_remote(isolated)}\n", {"remote": str(sf.seeded_remote(isolated))})


# Rule 509: a word that is no command is refused, and only a near miss is named.


@pytest.mark.parametrize("words", [("frobnicate",), ("frobnicate", "x"), ("frobnicate", "-h"), ("-n", "other-agent", "frobnicate"), ("reply", "conversation", "answer.md"), ("open",), ("Show",)])
def test_a_word_that_is_no_command_is_refused_with_exit_2(coduck, tmp_path, words):
    word = next(given for n, given in enumerate(words) if not given.startswith("-") and (n == 0 or words[n - 1] != "-n"))

    refused = coduck(tmp_path, *words)

    assert sf.outcome(refused) == (2, "", refusal(word, cc.TOP))
    assert not (tmp_path / "state").exists()


@pytest.mark.parametrize("one", [pytest.param(one, id=" ".join(one.old)) for one in cc.GONE])
def test_every_command_of_1_5_0_that_is_gone_is_refused(coduck, tmp_path, one):
    """Rules 509, 515 and 526: each spelling that is gone, of 1.5.0 or of a later version, a whole call as the version
    before took it, is refused with exit 2 before anything runs; a word that is no command or no verb is refused as
    any such word is, and a name that a refusal gives is the one the call has now. What it is now is a command of the
    tree."""
    now = cc.spelled_now(one.example)
    first = one.example[0]
    thing = next((node for node in NODES if node[0] == first), None)
    verb = next((word for word in one.example[1:] if not word.startswith("-")), None) if thing == (first,) else None

    refused = coduck(tmp_path, *one.example, timeout=20)

    assert any(now[: len(command.words)] == command.words for command in cc.TREE), now
    assert (refused.status, refused.out) == (2, "")
    if first not in cc.TOP:
        assert refused.err == refusal(first, cc.TOP)
    elif verb is not None and verb not in verbs((first,)) and one.example[1] == verb:
        assert refused.err == refusal(verb, verbs((first,)), (first,))
    assert [said for said in re.findall(r"did you mean (\S+)\?", refused.err) if said not in now] == []
    assert not (tmp_path / "state").exists()


NAMED = [
    (("issues", "list"), "coduck: issues is no command, did you mean issue? coduck -h lists them\n"),
    (("projects", "show", "1"), "coduck: projects is no command, did you mean project? coduck -h lists them\n"),
    (("products", "list"), "coduck: products is no command, did you mean product? coduck -h lists them\n"),
    (("serve", "-p", "0"), "coduck: serve is no command, did you mean server? coduck -h lists them\n"),
    (("reveiw", "show"), "coduck: reveiw is no command, did you mean review? coduck -h lists them\n"),
    (("isue", "list"), "coduck: isue is no command, did you mean issue? coduck -h lists them\n"),
    (("prodcut", "list"), "coduck: prodcut is no command, did you mean product? coduck -h lists them\n"),
    (("review", "resovle", "a1b2c3d4"), "coduck: resovle is no verb of review, did you mean resolve? coduck review -h lists them\n"),
    (("state", "swtich", "work"), "coduck: swtich is no verb of state, did you mean switch? coduck state -h lists them\n"),
]
UNNAMED = [
    (("review", "open"), "coduck: open is no verb of review; coduck review -h lists them\n"),
    *[((word,), f"coduck: {word} is no command; coduck -h lists them\n") for word in ("view", "close", "start", "head", "wait", "switch", "done", "resolve", "wacth", "shwo")],
]


@pytest.mark.parametrize(("words", "said"), [pytest.param(*case, id=" ".join(case[0])) for case in NAMED + UNNAMED])
def test_only_a_near_miss_is_named(coduck, tmp_path, words, said):
    refused = coduck(tmp_path, *words, timeout=20)

    assert sf.outcome(refused) == (2, "", said)


def test_a_word_that_is_no_verb_names_its_thing(coduck, tmp_path):
    refused = {node: coduck(tmp_path, *node, "frob", "x") for node in NODES}

    assert {node: sf.outcome(ran) for node, ran in refused.items()} == {node: (2, "", f"coduck: frob is no verb of {' '.join(node)}; coduck {' '.join(node)} -h lists them\n") for node in NODES}


# Rule 510: the help.


def test_the_help_lists_the_commands_in_four_groups(coduck, tmp_path):
    helped = coduck(tmp_path, "-h")

    lines = helped.out.split("\n")
    at = {heading: next((n for n, line in enumerate(lines) if line.strip().rstrip(":") == heading), None) for heading in HEADINGS}
    assert (helped.status, helped.err) == (0, "")
    assert helped.out.startswith("usage: coduck ")
    assert sentences(helped.out.split("\n\n")[1]) == 1
    places = [n for n in at.values() if n is not None]
    assert len(places) == len(HEADINGS) and places == sorted(places)
    assert {heading: listed(under(helped.out, heading)) for heading in HEADINGS} == {heading: list(group) for heading, group in HEADINGS.items()}
    after = "\n".join(lines[max(places) :])
    assert [option for option in ("-C DIR", "-n NAME", "-h") if not re.search(rf"^ +{re.escape(option)}(?: |$)", after, re.MULTILINE)] == []


def test_a_things_help_lists_its_verbs_in_order(coduck, tmp_path):
    helped = {node: coduck(tmp_path, *node, "-h") for node in NODES}

    assert {node: (ran.status, ran.err) for node, ran in helped.items()} == dict.fromkeys(NODES, (0, ""))
    assert {node: listed(ran.out.split("\n")) for node, ran in helped.items()} == {node: list(verbs(node)) for node in NODES}
    things = [node for node in NODES if node[0] in HEADINGS["Things"] and len(node) == 1]
    assert {node: sentences(helped[node].out.split("\n\n")[1]) in (2, 3) for node in things} == dict.fromkeys(things, True)


def bare_spellings() -> list[str]:
    """The spellings of GONE that hold an option of 1.5.0 as a help names them without coduck: the word before the
    first option, and the option, with its value where it is a word of its own."""
    found = []
    for one in cc.GONE:
        parts = cc.spelling(one.old)
        for option, value in parts.options[:1]:
            found.append(" ".join([parts.first[-1], option, *([value] if value is not None and not cc.is_placeholder(value) else [])]))
    return list(dict.fromkeys(found))


def test_no_help_names_a_command_that_is_gone(coduck, tmp_path):
    helps = {(): coduck(tmp_path, "-h").out} | {node: coduck(tmp_path, *node, "-h").out for node in NODES} | {one.words: coduck(tmp_path, *one.words, "-h").out for one in cc.TREE}
    bare = bare_spellings()

    assert {words: cc.named_gone(text) for words, text in helps.items() if cc.named_gone(text)} == {}
    found = {words: [spelled for spelled in bare if re.search(rf"(?<![\w-]){re.escape(spelled)}(?![\w-])", " ".join(text.split()))] for words, text in helps.items()}
    assert {words: spelled for words, spelled in found.items() if spelled} == {}
    assert "comments -u" in bare and "held -t" in bare


# Rule 511: a name stays where it was.


def test_the_callers_name_and_the_folder_stand_before_the_thing(repo, coduck, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))

    replied = coduck(tmp_path, "-C", repo.worktree, "-n", "other-agent", "review", "reply", "conversation", note("Pushed."))
    shown = coduck(tmp_path, "-n", "other-agent", "review", "show", "-r", name)
    misplaced = [
        coduck(repo.worktree, *words)
        for words in (("review", "-n", "other-agent", "show"), ("review", "show", "-n", "other-agent"), ("review", "-C", repo.worktree, "show"), ("review", "-r", name, "show"), ("issue", "-n", "other-agent", "list"), ("state", "-C", tmp_path, "list"))
    ]
    as_the_reviewer = coduck(repo.worktree, "-n", REVIEWER, "review", "reply", "conversation", note("Not written."))
    listing_as_the_reviewer = coduck(repo.worktree, "-n", REVIEWER, "review", "list")
    issue_as_the_reviewer = coduck(tmp_path, "-n", REVIEWER, "issue", "new", "-p", PRODUCT, "-t", "Not made")

    assert sf.outcome(replied) == (0, f"reply: review {name}, thread conversation\n", "")
    assert [event.get("author") for event in g.read_review(store, name).threads["conversation"] if event["type"] == "message"] == ["other-agent"]
    assert (shown.status, shown.out.split("\n", 1)[0]) == (0, g.TITLE)
    assert [(ran.status, ran.out) for ran in misplaced] == [(2, "")] * len(misplaced)
    assert (as_the_reviewer.status, as_the_reviewer.out, "-n" in as_the_reviewer.err) == (1, "", True)
    assert (listing_as_the_reviewer.status, name in listing_as_the_reviewer.out) == (0, True)
    assert (issue_as_the_reviewer.status, issue_as_the_reviewer.out, "-n" in issue_as_the_reviewer.err) == (1, "", True)


# Rule 516: what is stored keeps its words.

# The writes of entrycases whose words each verb of a review that writes stores, a command's own or else the server's.
STORED = {
    "new": "command open",
    "text": "command describe",
    "comment": "command comment",
    "reply": "command reply",
    "pull": "command pull",
    "ready": "command ready",
    "set base": "base",
    "set product": "product",
    "add labels": "label",
    "remove labels": "label out",
    "resolve": "resolve",
    "reopen": "reopen",
    "note add": "note",
    "note edit": "note change",
    "note remove": "note remove",
    "head": "head",
    "done": "done",
}
ROWS = {row.name: row for row in lc.LANDINGS}


def stored_words(write: str) -> list[str]:
    """The words a write of entrycases stores, by the first case of it that lands: the kinds of the entries it makes,
    which are the first words of their commits."""
    case = next(case for case in ec.CASES if case.write == write and ROWS[case.row].verdict == lc.LANDS)
    return [*case.first, case.kind or ROWS[case.row].part["kind"], *case.then]


class Write(NamedTuple):
    """A write of an issue, a project or a product: the steps before it, its words after coduck, and what 1.5.0
    stored for it: the subjects of the commits on main or on the thing's comments ref, and the kinds of its
    entries."""

    words: tuple[str, ...]
    subjects: tuple[str, ...]
    kinds: tuple[str, ...]
    ref: str = sf.MAIN
    steps: tuple[str, ...] = ()


THINGS = {
    f"products/{PRODUCT}.md": sf.product("CoDuck", origin=g.ORIGIN, labels=["slow"]),
    "issues/1-first.md": sf.issue("First", state="todo", children=["2-second", "3-third"]),
    "issues/2-second.md": sf.issue("Second", state="todo"),
    "issues/3-third.md": sf.issue("Third", state="todo"),
    "projects/1-launch.md": sf.project("Launch", issues=["1-first", "2-second"]),
}


def thing_writes(kind: str, name: str, field_name: str, kept: str, moved: str, before: str) -> dict[str, Write]:
    comments = sf.comments_ref(f"{kind}s", name)
    return {
        f"{kind} new": Write((kind, "new", "-p", PRODUCT, "-t", "Made"), (f"create {kind} {'4' if kind == 'issue' else '2'}-made",), ("create",)),
        f"{kind} set": Write((kind, "set", name, "title", "A", "new", "title"), (f"set title of {kind} {name}",), ("set",)),
        f"{kind} add": Write((kind, "add", name, "labels", "fast"), (f"add fast to labels of {kind} {name}",), ("add",)),
        f"{kind} remove": Write((kind, "remove", name, field_name, kept), (f"remove {kept} from {field_name} of {kind} {name}",), ("remove",)),
        f"{kind} move": Write((kind, "move", "-b", before, name, field_name, moved), (f"move {moved} in {field_name} of {kind} {name}",), ("move",)),
        f"{kind} text": Write((kind, "text", name, "TEXT:New text.\n"), (f"set text of {kind} {name}",), ("set",)),
        f"{kind} attach": Write((kind, "attach", name, "SHOT"), (f"attach shot.png to {kind} {name}",), ("attach",)),
        f"{kind} comment": Write((kind, "comment", name, "TEXT:Why?"), (f"comment on {kind} {name}",), ("comment",), comments),
        f"{kind} reply": Write((kind, "reply", name, "{thread}", "TEXT:Because."), ("reply to thread {thread} of " + f"{kind} {name}",), ("reply",), comments, ("thread",)),
        f"{kind} resolve": Write((kind, "resolve", name, "{thread}"), ("resolve thread {thread} of " + f"{kind} {name}",), ("resolve",), comments, ("thread",)),
        f"{kind} reopen": Write((kind, "reopen", name, "{thread}"), ("reopen thread {thread} of " + f"{kind} {name}",), ("reopen",), comments, ("thread", "resolved")),
    }


THING_WRITES = {
    **thing_writes("issue", "1-first", "children", "2-second", "3-third", "2-second"),
    **thing_writes("project", "1-launch", "issues", "2-second", "2-second", "1-first"),
    "product new": Write(("product", "new", "-t", "Made"), ("create product 2-made",), ("create",)),
    "product set": Write(("product", "set", PRODUCT, "title", "CoDuck", "itself"), (f"set title of product {PRODUCT}",), ("set",)),
    "product unset": Write(("product", "unset", PRODUCT, "origin"), (f"remove origin of product {PRODUCT}",), ("remove",)),
    "product add": Write(("product", "add", PRODUCT, "labels", "fast"), (f"add fast to labels of product {PRODUCT}",), ("add",)),
    "product remove": Write(("product", "remove", PRODUCT, "labels", "slow"), (f"remove slow from labels of product {PRODUCT}",), ("remove",)),
    "product text": Write(("product", "text", PRODUCT, "TEXT:New text.\n"), (f"set text of product {PRODUCT}",), ("set",)),
    "product attach": Write(("product", "attach", PRODUCT, "SHOT"), (f"attach shot.png to product {PRODUCT}",), ("attach",)),
}
WRITES = [pytest.param(("review", verb), id=f"review {verb}") for verb in STORED] + [pytest.param(("thing", write), id=write) for write in THING_WRITES]


def thing_word(word: str, ids: dict[str, str], note: Callable[[str], Path], tmp_path: Path) -> object:
    if word.startswith("TEXT:"):
        return note(word.removeprefix("TEXT:"))
    if word == "SHOT":
        shot = tmp_path / "shot.png"
        shot.write_bytes(SHOT)
        return shot
    return word.format(**ids)


@pytest.mark.parametrize("write", WRITES)
def test_every_write_stores_the_word_of_1_5_0(repo, coduck, note, start_server, isolated, tmp_path, write):
    """Each writing verb of the tree stores what its command of 1.5.0 stored: a write of a review the words its write
    of entrycases stores, as the first words of its commits and the kinds of its entries; a write of an issue, a
    project or a product the subjects of its commits on main or on the thing's comments ref and the kinds of its
    entries, as 1.5.0 wrote them."""
    side, which = write
    if side == "review":
        bench = Bench(repo, coduck, note, start_server(argv=gs.quiet_server()), sf.state_path(isolated), tmp_path)
        ran, before, entries = performed(bench, REVIEW_VERBS[which])
        made = [subject.split(" ", 1)[0] for subject in subjects_since(bench.store, bench.ref, before)]
        expected = stored_words(STORED[which])
        assert (ran.status, ran.err) == (0, "")
        assert (made, kinds_since(entries)) == (expected, expected)
        return
    case = THING_WRITES[which]
    sf.seed(isolated, THINGS)
    store = sf.state_path(isolated)
    kind, name = case.words[0], case.words[2]
    ids: dict[str, str] = {}
    if "thread" in case.steps:
        said = coduck.ok(tmp_path, kind, "comment", name, note("Why?")).out
        found = re.fullmatch(rf"thread (\S+) on {kind} {re.escape(name)}\n", said)
        assert found is not None, said
        ids["thread"] = found[1]
    if "resolved" in case.steps:
        coduck.ok(tmp_path, kind, "resolve", name, ids["thread"])
    before, entries = g.rev_parse(store, case.ref), logged()

    ran = coduck(tmp_path, *(thing_word(word, ids, note, tmp_path) for word in case.words))

    assert (ran.status, ran.err) == (0, "")
    assert subjects_since(store, case.ref, before) == [subject.format(**ids) for subject in case.subjects]
    assert kinds_since(entries) == list(case.kinds)


def created(kind: str, out: str) -> str:
    found = re.match(rf"created {kind} ([^,\s]+)", out)
    assert found is not None, out
    return found[1]


def test_a_things_folder_is_the_plural_of_1_5_0(repo, coduck, isolated, note, tmp_path):
    store = sf.state_path(isolated)
    shot = tmp_path / "shot.png"
    shot.write_bytes(SHOT)
    made = [coduck(tmp_path, *words) for words in (("product", "new", "-t", "Pond"), ("project", "new", "-p", PRODUCT, "-t", "Launch"), ("issue", "new", "-p", PRODUCT, "-t", "First"))]
    names = {kind: created(kind, ran.out) for kind, ran in zip(("product", "project", "issue"), made, strict=True)}
    for kind in ("issue", "project"):
        coduck.ok(tmp_path, kind, "comment", names[kind], note("Why?"))
    for kind in ("issue", "project", "product"):
        coduck.ok(tmp_path, kind, "attach", names[kind], shot)
    listings = {kind: json.loads(coduck.ok(tmp_path, kind, "list", "-j").out) for kind in ("issue", "project", "product")}

    files = sf.files_at(store)
    assert {f"products/{names['product']}.md", f"projects/{names['project']}.md", f"issues/{names['issue']}.md"} <= set(files)
    assert {f"assets/{kind}s/{names[kind]}/shot.png" for kind in ("issue", "project", "product")} <= set(files)
    assert [path for path in files if path.split("/", 1)[0] in ("issue", "project", "product") or path.startswith(("assets/issue/", "assets/project/", "assets/product/"))] == []
    assert sorted(g.refs(store, sf.COMMENTS)) == sorted(sf.comments_ref(f"{kind}s", names[kind]) for kind in ("issue", "project"))
    assert {kind: sorted(listing) for kind, listing in listings.items()} == {kind: sorted(["version", f"{kind}s"]) for kind in listings}


# Rule 517: the line a write prints.


def test_a_write_prints_its_verb_and_its_review(bench):
    opened(bench)
    tid = bench.server.new_thread(bench.name, path="notes.txt", side="new", lines=(1, 1), commit=g.head(bench.repo.worktree), body="Why alpha?")

    lines = [
        bench.run("review", "text", bench.note(NEW_TEXT)),
        bench.run("review", "reply", "conversation", bench.note("Pushed.")),
        bench.run("review", "resolve", tid),
        bench.run("review", "reopen", tid),
        bench.run("review", "text", "-r", bench.name, bench.note(NEW_TEXT + "\nOnce more.\n"), cwd=bench.tmp_path),
    ]
    commented = bench.run("review", "comment", "notes.txt:2", bench.note("Why beta?"))

    assert [sf.outcome(ran) for ran in lines] == [
        (0, f"text: review {bench.name}\n", ""),
        (0, f"reply: review {bench.name}, thread conversation\n", ""),
        (0, f"resolve: review {bench.name}\n", ""),
        (0, f"reopen: review {bench.name}\n", ""),
        (0, f"text: review {bench.name}\n", ""),
    ]
    assert (commented.status, commented.err) == (0, "")
    assert re.fullmatch(rf"comment: review {re.escape(bench.name)}, thread [0-9a-f]{{8}}\n", commented.out), commented.out


# Rule 518: a kind is named as its thing.


@contextlib.contextmanager
def watching(coduck: CoDuck, cwd: Path, *words: object) -> Generator[subprocess.Popen[bytes]]:
    """A watch in a process group of its own, ended with its whole group."""
    proc = subprocess.Popen(coduck.command(*words), cwd=cwd, env=environment(None), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        yield proc
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(timeout=20)
        for stream in (proc.stdout, proc.stderr):
            if stream is not None:
                stream.close()


def lines_of(proc: subprocess.Popen[bytes], count: int, seconds: float) -> list[dict]:
    """The lines of JSON a watch prints until it printed count of them or the seconds have passed."""
    assert proc.stdout is not None
    found: list[dict] = []
    buffer, deadline = b"", time.monotonic() + seconds
    while len(found) < count and (left := deadline - time.monotonic()) > 0:
        ready, _, _ = select.select([proc.stdout], [], [], left)
        if not ready:
            break
        chunk = os.read(proc.stdout.fileno(), 65536)
        if not chunk:
            break
        buffer += chunk
        *whole, buffer = buffer.split(b"\n")
        found += [json.loads(line) for line in whole]
    return found


def test_watch_takes_the_name_of_a_thing_as_its_kind(repo, coduck, server, isolated, note, tmp_path):
    sf.seed(isolated, lf.FILES)
    start = sf.iso(int(time.time()) - 1)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    tid = server.new_comment("issues", ISSUE, "Is this one an issue's?")

    with watching(coduck, tmp_path, "-n", WATCHER, "watch", "-k", "review", "-s", start) as reviews, watching(coduck, tmp_path, "-n", WATCHER, "watch", "-k", "issue", "-s", start) as issues:
        seen = {"review": lines_of(reviews, 1, 30), "issue": lines_of(issues, 1, 30)}
        more = {"review": lines_of(reviews, 1, 2), "issue": lines_of(issues, 1, 2)}
    plural = [coduck(tmp_path, "watch", "-k", kind, "-s", start, timeout=20) for kind in ("reviews", "issues")]

    assert {kind: [(line["kind"], line["name"], line["event"]) for line in lines] for kind, lines in seen.items()} == {"review": [("review", name, "open")], "issue": [("issue", ISSUE, "comment")]}
    assert seen["issue"][0]["thread"] == tid
    assert more == {"review": [], "issue": []}
    assert [(ran.status, ran.out) for ran in plural] == [(2, "")] * 2


# Rule 519: what the code decided by a command's word, it decides by the command.


@dataclass(frozen=True)
class Tools:
    repo: g.Repo
    coduck: CoDuck
    note: Callable[[str], Path]
    start_server: Callable[..., Server]
    isolated: sf.Isolated
    tmp_path: Path


def a_review_wait_sees_news_made_after_it_started(t: Tools) -> None:
    server = t.start_server()
    name = t.coduck.opened(t.coduck(t.repo.worktree, "review", "new", t.note(g.DESCRIPTION)))
    version = last_version(t.coduck.ok(t.repo.worktree, "review", "show").out)

    waiting = t.coduck.spawn(t.repo.worktree, "review", "wait", "-s", version, "-t", "40")
    time.sleep(STARTED)
    still = waiting.poll()
    server.act_ok(name, "direct", "reply", thread="conversation", body="Made after the wait began.")
    woke = t.coduck.finish(waiting, timeout=35)

    assert still is None, woke.err
    assert woke.status == 0, woke.err
    assert "Made after the wait began." in woke.out


def a_wait_of_a_thing_sees_news_made_after_it_started(t: Tools, kind: str, name: str) -> None:
    sf.seed(t.isolated, lf.FILES)
    server = t.start_server()
    t.coduck.ok(t.tmp_path, kind, "comment", name, t.note("Is the remote set?"))
    version = last_version(t.coduck.ok(t.tmp_path, kind, "show", "-u", name).out)

    waiting = t.coduck.spawn(t.tmp_path, kind, "wait", "-s", version, "-t", "40", name)
    time.sleep(STARTED)
    still = waiting.poll()
    server.new_comment(f"{kind}s", name, "Made after the wait began.")
    woke = t.coduck.finish(waiting, timeout=35)

    assert still is None, woke.err
    assert woke.status == 0, woke.err
    assert "Made after the wait began." in woke.out


def a_backup_of_a_named_state_repository_holds_its_refs(t: Tools) -> None:
    team = rp.made(t.isolated, "team", sf.PRODUCTS | {"issues/7-kept-with-the-team.md": sf.issue("Kept with the team")}, url=TEAM_URL, letter="b")
    default = sf.state_path(t.isolated)
    t.coduck.opened(t.coduck(t.repo.worktree, "review", "new", t.note(g.DESCRIPTION)))
    folder = t.tmp_path / "backup"

    made = t.coduck(t.tmp_path, "state", "backup", folder, "team")

    bundled = rp.bundled(t.tmp_path, folder / "state.bundle")
    assert sf.outcome(made) == (0, f"backed up the state repository {team} into {folder}\n", "")
    assert bundled == {ref: sha for ref, sha in g.refs(team, "refs/").items() if ref == sf.MAIN or ref.startswith(("refs/coduck/", lf.FETCHED))}
    assert bundled[sf.MAIN] != sf.main(default)
    assert ((folder / "remote").read_text(), (folder / "letter").read_text()) == (f"{TEAM_URL}\n", "b\n")
    assert rp.current(t.isolated) is None


def a_join_leaves_the_current_state_repository_as_it_is(t: Tools) -> None:
    """A join runs no recovery of the state repository that is current as it starts: a log that ends in a record cut
    short, which the recovery of any other command cuts back, stays as it is."""
    second = jf.machine(t.coduck, t.tmp_path)
    sf.seed(second, lf.FILES)
    second.ok("issue", "comment", lf.ISSUE, t.note("Pending in the log of default."))
    log = second.folder / lf.LOG
    whole = log.read_bytes()
    frame = lf.framed({"kind": "entry", "format": 1, "entry": lf.entries(log)[-1] | {"id": "f" * 32}})
    log.write_bytes(whole + frame[: len(frame) - 1])
    torn = log.read_bytes()
    remote = jf.remote_of(t.tmp_path, jf.FILES | {"format": "1\n"}, "pond.git")

    joined = second.join(remote, name="pond")

    assert sf.outcome(joined) == (0, jf.joined("pond", remote, "b"), "")
    assert log.read_bytes() == torn
    assert second.current() == "pond\n"


def gh_pr_checkout_looks_for_gh_first(t: Tools) -> None:
    alone = gh.only_git(t.tmp_path / "git-alone")
    asked = [("gh", "pr", "checkout", "12"), ("-n", "other-agent", "gh", "pr", "checkout", "-p", "nothing", "12")]

    made = [t.coduck(t.repo.root, *words, env={"PATH": str(alone)}) for words in asked]
    listing = t.coduck(t.repo.worktree, "review", "list", "-a")

    assert [sf.outcome(ran) for ran in made] == [(1, "", f"coduck: {NO_GH}\n")] * len(asked)
    assert sf.outcome(listing) == (0, "", "")


def worktree_add_passes_gits_options_to_git(t: Tools) -> None:
    """A -b after add is git's new branch, and CoDuck's own -b, the base, stands before add."""
    g.create_branch(t.repo.root, "release", "main")

    made = t.coduck(t.repo.root, "worktree", "add", "-b", "split-height", "../split-height")
    based = t.coduck(t.repo.root, "worktree", "-b", "release", "add", "-b", "keep-split", "../keep-split")
    shown = [t.coduck(t.repo.root.parent / branch, "review", "show") for branch in ("split-height", "keep-split")]

    assert (made.status, based.status) == (0, 0), made.err + based.err
    assert made.out.endswith(f"opened review {PRODUCT}:split-height of split-height for product {PRODUCT}\n")
    assert based.out.endswith(f"opened review {PRODUCT}:keep-split of keep-split for product {PRODUCT}\n")
    assert [ran.out.split("\n")[2].split(",")[0] for ran in shown] == ["split-height into main", "keep-split into release"]


KEYED = {
    "a review wait sees news made after it started": a_review_wait_sees_news_made_after_it_started,
    "an issue wait sees news made after it started": lambda t: a_wait_of_a_thing_sees_news_made_after_it_started(t, "issue", ISSUE),
    "a project wait sees news made after it started": lambda t: a_wait_of_a_thing_sees_news_made_after_it_started(t, "project", PROJECT),
    "a state backup DIR NAME holds the refs of NAME": a_backup_of_a_named_state_repository_holds_its_refs,
    "a state join leaves the current state repository as it is": a_join_leaves_the_current_state_repository_as_it_is,
    "gh pr checkout looks for gh first": gh_pr_checkout_looks_for_gh_first,
    "worktree add passes git's options to git": worktree_add_passes_gits_options_to_git,
}


@pytest.mark.parametrize("case", list(KEYED))
def test_the_rules_keyed_on_a_command_hold_under_the_tree(case, repo, coduck, note, start_server, isolated, tmp_path):
    KEYED[case](Tools(repo, coduck, note, start_server, isolated, tmp_path))
