"""The coduck command."""

from __future__ import annotations

import argparse
import contextlib
import difflib
import json
import math
import os
import re
import shutil
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from functools import partial, wraps
from importlib import metadata
from pathlib import Path

from coduck import (
    actions,
    assets,
    comments,
    common,
    gh,
    git,
    herdr,
    issues,
    links,
    migrations,
    remote,
    review,
    runs,
    server,
    state,
    synccommands,
    upgrade,
    watch,
    wrappers,
)

SKILL = Path(__file__).resolve().parent / "SKILL.md"
CHANGELOG = Path(__file__).resolve().parent / "CHANGELOG.md"
DOCS = Path(__file__).resolve().parent / "docs"
POLL_SECONDS = 2
# Seconds between two reads of the signal of a change by wait, rule 423.
LOOK_SECONDS = 0.25
KEPT = "Products, projects and issues are Markdown files in CoDuck's state repository, state.git in its state folder, which the first change makes."
AS_JSON = "print JSON, as the server answers it"
ORDERED_ONLY = "-b places an item among children, issues or reviews, whose order a board shows"
NEW_USAGE = "(-t TITLE [FILE] | FILE)"
# How the command line gives right what a change refused, by the case of the refusal, after the model's words.
ENDINGS = {
    "no title": "; give the title with -t",
    "header": "; give the fields with the options, and the title and text in {source}",
    "two titles": "; give the title with -t or in {source}, not both",
    "title in text": "; change the title with set",
    "no product": "; name the product with -p, or make the issue a part of one that has one",
}
REVIEW_HELP = "the review, in full, by its branch, or by its branch and round, or one opened before 1.5.0 by its id or its words, in the place of the open review of the branch checked out here"
FACTS = "It changes no state, is new for no one and wakes no waiting caller."


class Parser(argparse.ArgumentParser):
    """A parser whose help is the short option alone."""

    def __init__(self, **kwargs) -> None:
        super().__init__(add_help=False, allow_abbrev=False, **kwargs)
        self.add_argument("-h", action="help", help="show this help and exit")


def port(value: str) -> int:
    if not value.isascii() or not value.isdigit() or int(value) > 65535:
        raise argparse.ArgumentTypeError(f"not a port number: {value}")
    return int(value)


def seconds(value: str) -> int:
    if not value.isascii() or not value.isdigit():
        raise argparse.ArgumentTypeError(f"not a number of seconds: {value}")
    return int(value)


def moment(value: str) -> int:
    """Rule 209: a time as a line of the watch gives it, with its offset from UTC, in seconds since the epoch."""
    try:
        found = datetime.fromisoformat(value)
    except ValueError:
        found = None
    if found is None or found.tzinfo is None:
        raise argparse.ArgumentTypeError(f"not a time in the form of the at of a line of watch, with its offset from UTC, as 2026-12-04T09:12:00+00:00: {value}")
    return int(found.timestamp())


class Top(Parser):
    """The parser of the command itself, whose help lists the commands of the top level in the groups of rule 510,
    each with its one line, between the sentence of what CoDuck is and the options."""

    def format_help(self) -> str:
        formatter = self._get_formatter()
        formatter.add_usage(self.usage, self._actions, self._mutually_exclusive_groups)
        formatter.add_text(self.description)
        for heading, words in SECTIONS:
            formatter.start_section(heading)
            formatter.add_arguments([argparse.Action([], word, help=summary_of((word,))) for word in words])
            formatter.end_section()
        formatter.start_section(self._optionals.title)
        formatter.add_arguments(self._optionals._group_actions)
        formatter.end_section()
        return formatter.format_help()


def parser() -> argparse.ArgumentParser:
    """Rules 501, 510 and 511: the parser of the tree, built from COMMANDS and GROUPS, the commands of the top level in
    the order of SECTIONS and the verbs of each in the order of COMMANDS. The parser of a command holds its row of
    COMMANDS as command and itself as parser; that of a group of verbs holds itself as group, so that a group given no
    verb is known after the parse."""
    top = Top(prog="coduck", description="Code reviews of branches, and products, projects and issues, all kept in a git repository of CoDuck's own, the state repository.")
    top.add_argument("-C", dest="directory", metavar="DIR", help="run as if CoDuck was started in DIR")
    top.add_argument("-n", dest="caller", metavar="NAME", help="write under NAME, or with -w on reply and comment as the reviewer through NAME, and count what NAME wrote or posted as the caller's own for wait, show -u and watch (default: the git setting coduck.cliuser)")
    verbs: dict[tuple[str, ...], argparse._SubParsersAction] = {(): top.add_subparsers(required=True, metavar="COMMAND", parser_class=Parser)}

    def under(words: tuple[str, ...]) -> argparse._SubParsersAction:
        if words not in verbs:
            summary, description = GROUPS[words]
            group = under(words[:-1]).add_parser(words[-1], help=summary, description=description)
            group.set_defaults(group=group)
            verbs[words] = group.add_subparsers(metavar="VERB", parser_class=Parser)
        return verbs[words]

    def made(command: Command) -> None:
        sub = under(command.words[:-1]).add_parser(command.words[-1], help=command.summary)
        command.arguments(sub)
        sub.set_defaults(command=command, parser=sub)

    for _, words in SECTIONS:
        for word in words:
            if (word,) in GROUPS:
                under((word,))
            else:
                made(ROWS[(word,)])
    for command in COMMANDS:
        if len(command.words) > 1:
            made(command)
    return top


def summary_of(words: tuple[str, ...]) -> str:
    return GROUPS[words][0] if words in GROUPS else ROWS[words].summary


def reviewed(sub: argparse.ArgumentParser) -> None:
    """Rule 502: the option that names the review a verb of a review works on."""
    sub.add_argument("-r", dest="review", metavar="REVIEW", help=REVIEW_HELP)


def opening_options(sub: argparse.ArgumentParser, based: bool) -> None:
    """The options of what opens a review: its base where based, its product, its labels and what names it."""
    if based:
        sub.add_argument("-b", dest="base", metavar="BASE", help="the local or remote tracking branch to review against, by its short or full name (default origin's HEAD, else main, else master)")
    sub.add_argument("-p", dest="product", metavar="PRODUCT", help="the product the review is for, in full, by its id or by its words, needed once where no product fits this clone, or more than one")
    sub.add_argument("-l", dest="labels", action="append", metavar="LABEL", help="a label of the review, once per label")
    sub.add_argument("-i", dest="projects", action="append", metavar="PROJECT", help="name the review in PROJECT's reviews, at their end, once per project")
    sub.add_argument("-c", dest="parents", action="append", metavar="ISSUE", help="name the review in ISSUE's reviews, at their end, once per issue")


def review_new_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Open a review of the current branch, in the state repository, for a product: the one -p names, or the one this clone was named for on this machine, or the one whose origin is a remote of this clone. FILE is the description, and with none the title is the branch's name until coduck review text gives one. It prints the review's name, the branch and the product."
    opening_options(sub, True)
    sub.add_argument("file", nargs="?", metavar="FILE", help="the description, or - for standard input")


def review_list_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "List the open reviews, and with -a the finished ones too, by id: the name, the state, the product, branch into base, its first project and the title. A review this version cannot read is listed after them, with why."
    sub.add_argument("-j", dest="json", action="store_true", help=AS_JSON)
    sub.add_argument("-a", dest="all", action="store_true", help="the finished reviews too")
    sub.add_argument("-p", dest="product", metavar="PRODUCT", help="only those of PRODUCT, in full, by its id or by its words")


def review_show_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Show the review: its title; its name, product and author; its branch, base and state, needs-input, approved or ready while it is open; the clone this machine reads its code in, or no clone on this machine; its labels, its projects and the head and merge base it compares, and, where that head is not the head the review recorded, the recorded head and how the head here stands to it. The last line is its version. The notes come before the threads, the oldest first, each with its id. Each thread says where its lines are now, or that it is outdated, with the lines it sits on now when the diff that outdated it put its lines somewhere; a thread on a file as a whole says so."
    reviewed(sub)
    sub.add_argument("-u", dest="unanswered", action="store_true", help="only what waits on the caller: the open threads whose last word is another name's, a message the caller posted for the reviewer being the caller's own word, the resolved threads another name answered in after the caller's last write to the review, and the pending edits")
    sub.add_argument("-j", dest="json", action="store_true", help="print JSON, in which review is the record, each thread carries position, its lines while it is current, and place, the lines it sits on, notes holds the notes and specs the run specifications")


def review_comments_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Show the threads of the review, the conversation among them, each with its messages as show prints it: where its lines are now, or that it is outdated, with the lines it sits on now when the diff that outdated it put its lines somewhere; a thread on a file as a whole says so. It shows nothing of the description, the notes or the pending edits. The last line is the review's version."
    reviewed(sub)
    sub.add_argument("-j", dest="json", action="store_true", help="print JSON, in which threads holds the threads as show -j holds them, each carrying position, its lines while it is current, and place, the lines it sits on, and version the review's version")


def review_text_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Replace the description, and with it the title; the name of the review stays."
    reviewed(sub)
    sub.add_argument("file", metavar="FILE", help="the description, or - for standard input")


def review_set_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Change the base or the product of the review, and print it. The base is the branch the review is against, a local or remote tracking branch of the clone the command reads the review's code in, by its short or full name, and the review records the branch's name. The product changes on a review opened before 1.5.0, and a review named by its product keeps it; a change of the product changes no state, is new for no one and wakes no waiting caller."
    reviewed(sub)
    sub.add_argument("field", choices=("base", "product"), metavar="FIELD", help="base or product")
    sub.add_argument("value", metavar="VALUE", help="the new base, or the product, in full, by its id or by its words")


def review_labels_arguments(removing: bool, sub: argparse.ArgumentParser) -> None:
    said = f"Take labels out of the review, and print its labels. {FACTS}" if removing else f"Add labels to the review, and print its labels. A label is any one line, whether or not the review's product offers it; a backport is a label. {FACTS}"
    sub.description = said
    reviewed(sub)
    sub.add_argument("field", choices=("labels",), metavar="FIELD", help="labels")
    sub.add_argument("items", nargs="+", metavar="ITEM", help="a label to take out" if removing else "a label to add")


def attach_description(what: str) -> str:
    return f"Attach FILE to {what}, as a file on main of the state repository at assets/FOLDER/NAME/FILE, by one commit, and print the line of Markdown that puts it into a text: an image for a .png, .jpg, .jpeg, .gif or .webp file, a link otherwise. The name stored is made from the name of FILE in a to z, 0 to 9 and single dots and hyphens, with -2, -3 and on where the thing's folder holds that name already in any case; bytes that a file of the folder holds already under such a name attach nothing and print the line of that file. A file holds 1 to {assets.LIMIT:,} bytes (5 MB). Nothing attached is ever changed or deleted: it stays in the history of main, on the remote and in every backup for good, so attach no secret and no large data."


def review_attach_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = attach_description("the review")
    reviewed(sub)
    sub.add_argument("file", metavar="FILE", help="the file to attach")


FOR_REVIEWER = "Only a message can be posted for the reviewer, and only where git names the reviewer for the state repository, by coduck.webuser or else user.name."
MARKING = "With -i, the message carries the mark needs input, recorded in the conversation: it ends the approval of an approved or ready review, and the ready signal with it, and changes the state of no other open review; a finished review refuses it. A message without the mark ends no approval."
MARK_HELP = "mark the message needs input, for one that asks something of the reviewer or reports what needs their action; it ends an approval"


def review_comment_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = f"Start a thread on lines N to M of a file of the branch head, or with old of the merge base; or, with PATH alone, on the file as a whole, which with old is a file the branch deletes. A PATH whose part after its last colon is digits, or digits, a hyphen and digits, is read as a path with lines. With -w, start it for the reviewer: it is the reviewer's thread, under the reviewer's name and on their side, and it records the caller's name as the one it was posted through. {FOR_REVIEWER} {MARKING}"
    sub.usage = "%(prog)s [-h] [-r REVIEW] [-w] [-i] PATH[:N[-M]] [old] FILE"
    reviewed(sub)
    sub.add_argument("-w", dest="for_reviewer", action="store_true", help="start the thread for the reviewer, through the caller's name")
    sub.add_argument("-i", dest="needs_input", action="store_true", help=MARK_HELP)
    sub.add_argument("where", metavar="PATH[:N[-M]]", help="the file and its lines N to M, or the file alone for the file as a whole")
    sub.add_argument("rest", nargs="+", metavar="[old] FILE", help="old for the merge base; the message, or - for standard input")


def review_reply_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = f"Add a message to a thread, or to the conversation. With -w, post it for the reviewer: it is the reviewer's message, under the reviewer's name and on their side, and it records the caller's name as the one it was posted through. {FOR_REVIEWER} {MARKING}"
    reviewed(sub)
    sub.add_argument("-w", dest="for_reviewer", action="store_true", help="post the message for the reviewer, through the caller's name")
    sub.add_argument("-i", dest="needs_input", action="store_true", help=MARK_HELP)
    sub.add_argument("thread", metavar="THREAD", help="a thread id, or conversation")
    sub.add_argument("file", metavar="FILE", help="the message, or - for standard input")


def review_mark_arguments(word: str, sub: argparse.ArgumentParser) -> None:
    sub.description = f"{word} a thread."
    reviewed(sub)
    sub.add_argument("thread", metavar="THREAD", help="a thread id")


def review_wait_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Return once the review holds news for the caller, what a name other than the caller's wrote, a message the caller posted for the reviewer counting as the caller's own, or a Done by anyone; a migration, a note, a run specification, a change of the product or the labels, and a head or a remote that the review records are no news. Exit 0 on news; exit 1 when the time that -t gives runs out."
    reviewed(sub)
    sub.add_argument("-s", dest="since", metavar="VERSION", help="count news after this version, as show printed it")
    sub.add_argument("-t", dest="timeout", type=seconds, metavar="SECONDS", help="give up after this many seconds (default: no limit)")


NOTE_IS = "A note is a fact about the review that nobody needs to answer, such as where its pull request is, in Markdown of at most 10000 characters. A review of any state takes notes. A note changes no state, is new for no one and wakes no waiting caller."


def note_add_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = f"Add a note to the review, and print its id. {NOTE_IS}"
    reviewed(sub)
    sub.add_argument("file", metavar="FILE", help="the note's Markdown, or - for standard input")


def note_edit_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = f"Change note ID of the review to the Markdown of FILE. {NOTE_IS}"
    reviewed(sub)
    sub.add_argument("id", metavar="ID", help="the note's id")
    sub.add_argument("file", metavar="FILE", help="the note's new Markdown, or - for standard input")


def note_remove_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = f"Remove note ID from the review. {NOTE_IS}"
    reviewed(sub)
    sub.add_argument("id", metavar="ID", help="the note's id")


def review_pull_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Apply the review's pending edits to the worktree and its index, oldest first, and mark them taken; committing them is yours. It runs in a worktree of a clone of the review's product that has the review's branch checked out, also with -r, and prints a line per edit; the line of an edit that replaced earlier ones ends with the edits it replaces, oldest first."
    reviewed(sub)


def review_head_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Record the head of the review's branch, as the clone this command reads the review's code in has it, with its merge base, as the head the review recorded, whatever the branch holds: a rebase, a reset or a head behind the recorded one. The server records a branch that moved ahead within seconds, and the next write of the author's side a rebased one; a branch reset to an earlier commit is recorded by head alone. On the recorded head it writes nothing; a finished review refuses it. It is news for no one."
    reviewed(sub)


def review_ready_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Give the ready signal on an approved review: say that nothing more is in flight and that the approved commit is at a remote. Given on a review that is approved and whose approved commit a remote branch of this clone holds, as the last push or fetch left it, and refused on any other: CoDuck never pushes or fetches, so push the branch first. It checks the remote -o names, else the one the review names, else the branch's upstream where that is the branch of its own name on a remote, else the one remote whose branch of that name holds the approved commit, and the review names that remote from then on. On a review that is ready already it writes nothing, but with -o it records that remote where its branch holds the approved commit. Another head recorded for the branch, a new description or base, or a message with the mark needs input (reply -i, comment -i) after it takes the review back to needs input; a message without the mark does not."
    reviewed(sub)
    sub.add_argument("-o", dest="remote", metavar="REMOTE", help="the remote of this clone the ready signal checks, and the review names from then on")


def review_done_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "End the review, once its work has landed or is dropped. Done takes no note: say where the work landed in a note."
    reviewed(sub)


NOUNS = {"product": "PRODUCT", "project": "PROJECT", "issue": "ISSUE"}


def named_thing(kind: str, sub: argparse.ArgumentParser) -> None:
    sub.add_argument("name", metavar=NOUNS[kind], help=f"the {kind}, in full, by its id or by its words")


def thing_list_arguments(kind: str, sub: argparse.ArgumentParser) -> None:
    sub.description = list_description(kind)
    sub.add_argument("-j", dest="json", action="store_true", help=AS_JSON)
    if kind != "product":
        sub.add_argument("-p", dest="products", action="append", metavar="PRODUCT", help="only those of PRODUCT, once per product")
    if kind == "issue":
        sub.add_argument("-s", dest="states", action="append", metavar="STATE", help="only those in STATE, once per state; a closed state needs no -a")
        sub.add_argument("-l", dest="labels", action="append", metavar="LABEL", help="only those with LABEL, once per label: an issue needs them all")
    if kind != "product":
        sub.add_argument("-a", dest="all", action="store_true", help=f"closed {issues.FOLDERS[kind]} too")


def inbox_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "List the issues in the state inbox, those reported that nobody has triaged yet, of every product, in the columns of list."
    sub.add_argument("-j", dest="json", action="store_true", help=AS_JSON)
    sub.add_argument("-p", dest="products", action="append", metavar="PRODUCT", help="only those of PRODUCT, once per product")


UNANSWERED = "the open threads whose last word is another name's, a message the caller posted for the reviewer being the caller's own word, and the resolved threads another name answered in after the caller's last write to the comments"


def thing_show_arguments(kind: str, sub: argparse.ArgumentParser) -> None:
    sub.description = show_description(kind)
    if kind in comments.KINDS:
        sub.description += f" With -u, it shows only the threads on {issues.ARTICLE[kind]} that wait on the caller, as comments shows them, and the version of the comments as its last line."
        sub.add_argument("-u", dest="unanswered", action="store_true", help=f"only what waits on the caller: {UNANSWERED}")
    sub.add_argument("-j", dest="json", action="store_true", help=AS_JSON)
    named_thing(kind, sub)


def new_file_arguments(sub: argparse.ArgumentParser) -> None:
    sub.add_argument("-t", dest="title", metavar="TITLE", help="the title, when FILE holds no heading of level one or there is no FILE")
    sub.add_argument("file", nargs="?", metavar="FILE", help="the Markdown, or - for standard input: its first heading of level one is the title and the rest the text, or with -t it is the text alone")


def thing_new_arguments(kind: str, sub: argparse.ArgumentParser) -> None:
    if kind == "product":
        sub.description = "Make a product, with a header only when it has an origin or labels, and print its name."
        sub.usage = f"%(prog)s [-h] [-o ORIGIN] [-l LABEL] {NEW_USAGE}"
        sub.add_argument("-o", dest="origin", metavar="ORIGIN", help="the URL of the repository that holds its code")
        sub.add_argument("-l", dest="labels", action="append", metavar="LABEL", help="a label it offers, once per label")
    elif kind == "project":
        sub.description = "Make a project in the state open, about a product, and print its name."
        sub.usage = f"%(prog)s [-h] -p PRODUCT [-l LABEL] {NEW_USAGE}"
        sub.add_argument("-p", dest="product", required=True, metavar="PRODUCT", help="the product it is about")
        sub.add_argument("-l", dest="labels", action="append", metavar="LABEL", help="a label of the project, once per label")
    else:
        sub.description = "Report or write an issue and print its name and state. A reported issue, such as a defect you found, goes to the inbox. One made with -i or -c while work is scoped is proposed. -s gives another state. Without -p the product is that of the project or parent."
        sub.usage = f"%(prog)s [-h] [-p PRODUCT] [-s STATE] [-l LABEL] [-i PROJECT] [-c ISSUE] {NEW_USAGE}"
        sub.add_argument("-p", dest="product", metavar="PRODUCT", help="the product it is about")
        sub.add_argument("-s", dest="state", metavar="STATE", help="its state: inbox, proposed, todo, in progress, paused, complete or cancelled")
        sub.add_argument("-l", dest="labels", action="append", metavar="LABEL", help="a label of the issue, once per label")
        sub.add_argument("-i", dest="projects", action="append", metavar="PROJECT", help="make it an issue of PROJECT, at the end of its board, once per project")
        sub.add_argument("-c", dest="parents", action="append", metavar="ISSUE", help="make it a part of ISSUE, at the end of its children, once per issue")
    new_file_arguments(sub)


# Rule 586: the values of a thing that no command takes: a milestone is written by hand or by the GitHub sync.
NO_COMMAND = {"issue": ("milestone",)}


def commanded(kind: str, fields: tuple[str, ...]) -> list[str]:
    return [field for field in fields if field not in NO_COMMAND.get(kind, ())]


def thing_set_arguments(kind: str, sub: argparse.ArgumentParser) -> None:
    if kind == "product":
        sub.description = "Change the title or the origin of a product, and print the value; unset drops the origin."
    elif kind == "project":
        sub.description = "Change the title, the state (open, closed) or the product of a project, and print the value."
    else:
        states = "inbox, proposed, todo, in progress, paused, complete, cancelled"
        sub.description = f"Change the title, the state ({states}), the product or the twin of an issue, and print the value. The twin is the issue on GitHub that the issue is paired with, as OWNER/NAME#N; unset empties it."
    fields = commanded(kind, issues.SET[kind])
    sub.add_argument("name", metavar=NOUNS[kind], help=f"the {kind}")
    sub.add_argument("field", choices=fields, metavar="FIELD", help=f"{', '.join(fields[:-1])} or {fields[-1]}")
    sub.add_argument("value", nargs="+", metavar="VALUE", help="the value, its words joined by single spaces")


# What unset says it does to the one value of a kind that can be taken away.
UNSET = {"product": "Drop the origin of a product, and print it as none.", "issue": "Empty the twin of an issue, and print it as none."}


def thing_unset_arguments(kind: str, sub: argparse.ArgumentParser) -> None:
    fields = commanded(kind, issues.EMPTIED_BY_USERS[kind])
    sub.description = UNSET[kind]
    sub.add_argument("name", metavar=NOUNS[kind], help=f"the {kind}")
    sub.add_argument("field", choices=fields, metavar="FIELD", help=issues.joined(fields, "or"))


def ordered_of(kind: str) -> list[str]:
    return [field for field in issues.LISTS[kind] if field in issues.ORDERED]


def thing_items_arguments(kind: str, removing: bool, sub: argparse.ArgumentParser) -> None:
    lists, ordered = issues.LISTS[kind], ordered_of(kind)
    named = ", ".join(lists[:-1]) + f" or {lists[-1]}" if len(lists) > 1 else lists[0]
    among = issues.joined(ordered, "or") if ordered else ""
    if removing:
        sub.description = f"Take items out of a list of {issues.ARTICLE[kind]}, and print the whole list.{names_help(kind, True)}"
    else:
        placed = f", or with -b before an item it holds among {among}" if ordered else ""
        sub.description = f"Add items to a list of {issues.ARTICLE[kind]}, at its end{placed}, and print the whole list. An item the list holds already stays where it is.{names_help(kind, False)}"
        if ordered:
            sub.add_argument("-b", dest="before", metavar="ITEM", help=f"place the items before ITEM (default: at the end), with {among} only")
    sub.add_argument("name", metavar=NOUNS[kind], help=f"the {kind}")
    sub.add_argument("field", choices=lists, metavar="FIELD", help=named)
    sub.add_argument("items", nargs="+", metavar="ITEM", help="an item to take out" if removing else "an item to add")


def thing_move_arguments(kind: str, sub: argparse.ArgumentParser) -> None:
    ordered = ordered_of(kind)
    moves = "an issue on the board of a project before another of its issues" if kind == "project" else "a child of an issue before another of its children"
    sub.description = f"Move {moves}, or a review before another of its reviews, or to the end, and print the whole list. Both are named as the list holds them, or else in full, by their id or by their words."
    sub.usage = f"%(prog)s [-h] [-b ITEM] {NOUNS[kind]} FIELD ITEM"
    sub.add_argument("-b", dest="before", metavar="ITEM", help="place it before ITEM (default: at the end)")
    sub.add_argument("name", metavar=NOUNS[kind], help=f"the {kind}")
    sub.add_argument("field", choices=ordered, metavar="FIELD", help=issues.joined(ordered, "or"))
    sub.add_argument("item", metavar="ITEM", help="the item to move")


def thing_text_arguments(kind: str, sub: argparse.ArgumentParser) -> None:
    below = "brief" if kind == "project" else "text"
    sub.description = f"Replace everything below the title of {issues.ARTICLE[kind]} with the Markdown of FILE, which opens with no heading of level one: the title changes with set."
    sub.add_argument("name", metavar=NOUNS[kind], help=f"the {kind}")
    sub.add_argument("file", metavar="FILE", help=f"the new {below}, or - for standard input")


def thing_attach_arguments(kind: str, sub: argparse.ArgumentParser) -> None:
    sub.description = attach_description(f"the {kind} {NOUNS[kind]}")
    named_thing(kind, sub)
    sub.add_argument("file", metavar="FILE", help="the file to attach")


POSTED = f"Only a message can be posted for the reviewer, and only where git names the reviewer for the state repository, by {common.WEBUSER} or else user.name."


# Rule 610: what the help of the verbs of comments says of the mirrored thread, which only an issue has.
MIRRORED_SAID = {"issue": " The mirrored thread of an issue, whose messages are also the comments of the issue's twin, says so after where it is, and gives its messages in the order of their times.", "project": ""}
MIRRORED_REPLY = {"issue": " A message in the mirrored thread of an issue is posted to the issue's twin as it is, and is refused while the issue has no twin, and where it holds more than 65536 characters, since GitHub says that a comment holds no more.", "project": ""}
MIRRORED_RESOLVE = {"issue": " The mirrored thread of an issue does not resolve.", "project": ""}


def thing_comments_arguments(kind: str, sub: argparse.ArgumentParser) -> None:
    sub.description = f"Show the threads on {issues.ARTICLE[kind]}, in the order of their ids, each with its messages: on the whole {kind}, or on the lines of its file it was written on, and then whether it is open or resolved and, for a thread on lines, where they are on main now, or that it is outdated, with the lines it sits on now when the diff that outdated it put them somewhere.{MIRRORED_SAID[kind]} The last line is the version of the comments, none before the first. To see only those that wait on the caller, run show -u."
    sub.add_argument("-j", dest="json", action="store_true", help="print JSON, as the server answers it, in which each thread carries position, its lines while it is current, and place, the lines it sits on")
    named_thing(kind, sub)


def thing_comment_arguments(kind: str, sub: argparse.ArgumentParser) -> None:
    sub.description = f"Start a thread with the message of FILE, and print its id: on the whole {kind}, or with -l on lines of its file as main holds it now, which the thread follows as main changes. Lines count the whole file, its header included, as coduck state problems counts them. With -w, start it for the reviewer: it is the reviewer's thread, under the reviewer's name and on their side, and it records the caller's name as the one it was posted through. {POSTED}"
    sub.usage = f"%(prog)s [-h] [-w] [-l N[-M]] {NOUNS[kind]} FILE"
    sub.add_argument("-w", dest="for_reviewer", action="store_true", help="start the thread for the reviewer, through the caller's name")
    sub.add_argument("-l", dest="lines", type=line_span, metavar="N[-M]", help="line N, or lines N to M, of the file")
    named_thing(kind, sub)
    sub.add_argument("file", metavar="FILE", help="the message, or - for standard input")


def thing_reply_arguments(kind: str, sub: argparse.ArgumentParser) -> None:
    sub.description = f"Add the message of FILE to a thread. With -w, post it for the reviewer: it is the reviewer's message, under the reviewer's name and on their side, and it records the caller's name as the one it was posted through. {POSTED}{MIRRORED_REPLY[kind]}"
    sub.add_argument("-w", dest="for_reviewer", action="store_true", help="post the message for the reviewer, through the caller's name")
    named_thing(kind, sub)
    sub.add_argument("thread", metavar="THREAD", help="the thread's id")
    sub.add_argument("file", metavar="FILE", help="the message, or - for standard input")


def thing_mark_arguments(kind: str, word: str, sub: argparse.ArgumentParser) -> None:
    sub.description = f"{word} a thread." + (MIRRORED_RESOLVE[kind] if word == "Resolve" else "")
    named_thing(kind, sub)
    sub.add_argument("thread", metavar="THREAD", help="the thread's id")


def thing_wait_arguments(kind: str, sub: argparse.ArgumentParser) -> None:
    sub.description = f"Return once the comments on the {kind} hold news for the caller: what a name other than the caller's wrote, a message the caller posted for the reviewer counting as the caller's own. A change of the {kind}'s file is no news. Without -s it counts from the caller's own last write, or else from the first comment, which may be still to come. Exit 0 on news; exit 1 when the time that -t gives runs out."
    sub.add_argument("-s", dest="since", metavar="VERSION", help="count news after this version, as comments or show -u printed it")
    sub.add_argument("-t", dest="timeout", type=seconds, metavar="SECONDS", help="give up after this many seconds (default: no limit)")
    named_thing(kind, sub)


def product_register_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Put the clone this command runs in in the registry of this machine, for the product PRODUCT names or else the one whose origin is a remote of it. A command run in a clone of a product finds its reviews there. It commits nothing."
    sub.add_argument("product", nargs="?", metavar="PRODUCT", help="the product, in full, by its id or by its words (default: the one whose origin is a remote of this clone)")


def product_unregister_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Take the clone this command runs in out of the registry of this machine, for the product PRODUCT names or else for every product it is in the registry for. It commits nothing."
    sub.add_argument("product", nargs="?", metavar="PRODUCT", help="the product, in full, by its id or by its words (default: every product)")


def server_run_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Run the review server on 127.0.0.1. It runs a code block of a review only when someone asks for it in the page, within the limits that coduck.runseconds, coduck.runmemory and coduck.rundisk set for the state repository, and stops the runs still going when it stops."
    sub.add_argument("-p", dest="port", type=port, default=8090, metavar="PORT", help="the port (default 8090; 0 picks a free one)")


def server_key_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Print the key that the page asks for the first time someone runs a code block in a browser, and sends with every request about runs. The server makes it in the state folder when it first starts, readable by the user alone. It is the reviewer's: an agent never runs this command."


def state_list_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "List the state repositories on this machine, the current one marked, each with its remote and its ids."
    sub.add_argument("-j", dest="json", action="store_true", help="print JSON: current, the name of the current one, and repositories, each with its name, the URL of its remote or null where there is none, and its ids as the list says them")


def state_folder_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Print the state folder of this machine, which holds every state repository, on one line: the folder CODUCK_STATE_HOME names, else the key folder of the table state in CoDuck's config file, $XDG_CONFIG_HOME/coduck/config.toml or ~/.config/coduck/config.toml, else $XDG_STATE_HOME/coduck, else ~/.local/state/coduck."
    sub.add_argument("-j", dest="json", action="store_true", help="print JSON: folder, the state folder, and from, what put it there: env, config or default")


def state_switch_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Make the state repository NAME the current one, which every command works on from then on. A server started before keeps serving the one it started on."
    sub.add_argument("name", metavar="NAME", help="the state repository to make current")


def state_join_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Make the state repository NAME on this machine from the remote at URL, as another instance of it: fetch everything, make NAME the current state repository, and take a letter for the ids this instance makes. A join that stopped is finished by running it again. A server started before keeps serving the one it started on."
    sub.add_argument("name", metavar="NAME", help="the name of the state repository on this machine: a to z, digits and single hyphens, at most 40 characters, and not default")
    sub.add_argument("url", metavar="URL", help="the remote, as git takes it: an address, or the path of a bare repository on this machine")


def remote_show_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Show the remote of the state repository, or that it has none."
    sub.add_argument("-j", dest="json", action="store_true", help="print JSON: remote, its URL, or null where there is none")


def remote_set_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Set the remote of the state repository to URL. Setting it first pushes what there is to URL as a test, within 15 seconds, and sets nothing when the test fails, which says git's words. The origin of a product is refused."
    sub.add_argument("url", metavar="URL", help="the remote, as git takes it: an address, or the path of a bare repository on this machine")


def remote_remove_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Take the remote of the state repository away."


def state_backup_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Back up the state repository NAME, by default the current one, as one moment's state into DIR: a git bundle of main, every ref under refs/coduck/, the pins among them, and the copies of the remote's refs, as state.bundle; the log of actions, the drafts, the registry of clones and the letter of this machine, where each is, copied whole under their own names, and each the state repository lacks taken out of DIR, so that nothing an earlier backup wrote there stays; and the URL of the remote, in remote, empty where there is none. It holds the lock every write takes for its whole run, so no write lands between the bundle and the files. Without a state repository it writes nothing."
    sub.add_argument("folder", metavar="DIR", help="the folder to write the backup into, made where it is missing")
    sub.add_argument("name", nargs="?", metavar="NAME", help="the state repository to back up, as coduck state list lists them (default: the current one)")


def state_migrate_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Bring every review that a clone still keeps into the state repository: those of every repo of the list that versions before 1.0.0 kept, and of the clone this command runs in, a review that a version before format 6 kept under refs/redline/ among them, after the list and the drafts of the state folder of those versions are taken over. FILE maps a project name of those reviews to a product, one PROJECT PRODUCT per line, * for the reviews no line and no remote of their clone gives a product. It writes everything into the state repository in one step, checks it, and only then removes the reviews from the clones. Then it brings every review and every ref of comments of the state repository in an older format to the format this version reads, with every server of it stopped: where the state repository has a remote, it first fetches it and takes in what the remote holds further than this machine, as the server does and with nothing pushed, which it says in a line that starts with took, so that a machine which upgrades after another machine of its remote did has nothing left to rewrite; it refuses while the remote still holds one of those refs at another commit, in words that say which of the two holds commits the other lacks. Last, while nothing but the migration wrote the pins, it brings in the pinned projects, the pinned views and the stars of the pins file pins.json of a version before 1.5.0, where it can be read, each as a pin made now; it leaves the file as it was, and once a person pinned, unpinned, starred or renamed anything it reads the file no more. Run again, it does what is left. Exit 1 when it refused anything."
    sub.add_argument("-m", dest="map", metavar="FILE", help="the map of project names to products")


def state_problems_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Print every file of the state repository that breaks the format, every name that leads nowhere, and every review ref this version cannot read, one per line as path:line: problem, without the line where there is none: exit 0 when nothing is wrong, 1 when something is. It writes nothing."
    sub.add_argument("-j", dest="json", action="store_true", help=AS_JSON)


def worktree_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Run git worktree add with every ARGUMENT after add, as given and in its order, git's options among them, and open a review of the new worktree's branch, as review new does without FILE. CoDuck's options stand before add; everything after it is git's, which CoDuck reads none of, so coduck worktree add -h prints git's own help. The product, the base, the projects and the issues are found, the labels checked and the registry of clones found writable before git runs, so a wrong option makes no worktree, and the new worktree is the one git worktree list names after git and not before. When git fails nothing is opened and the command exits with git's code; a branch with an open review already gets its worktree and no second review. CoDuck never takes away what git made."
    sub.usage = "%(prog)s [-h] [-b BASE] [-p PRODUCT] [-l LABEL] [-i PROJECT] [-c ISSUE] add ARGUMENT ..."
    opening_options(sub, True)
    sub.add_argument("wrapped", nargs="?", metavar="add", help="the word add, after which every ARGUMENT is passed to git worktree add as given")


def gh_checkout_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Run gh pr checkout with every ARGUMENT, as given and in its order, then gh pr view of the branch gh checked out, and open its review: against the pull request's base, the branch of the remote of this clone that is the pull request's repository as the clone last fetched it, never a local branch, with its title and text as the description and its address as a note; the remote it names for the ready signal is the upstream gh set, where that is the branch of its own name. CoDuck's options stand right after checkout, each letter with its value as the next argument or joined to it; the first argument that is none of them and no value of one is gh's first, and from there on every argument is gh's, which CoDuck reads none of, its letters among them, so -h right after checkout prints this help and after gh's first argument gh's own. With no ARGUMENT, gh lets you choose the pull request. It needs gh, GitHub's command line program, on the PATH, and without it refuses before it reads a review, a product or a clone, after a usage error of its own options. When gh fails nothing is opened and the command exits with gh's code; a branch with an open review already is only checked out."
    sub.usage = "%(prog)s [-h] [-p PRODUCT] [-l LABEL] [-i PROJECT] [-c ISSUE] ARGUMENT ..."
    opening_options(sub, False)
    sub.add_argument("passed", nargs="*", metavar="ARGUMENT", help="an argument of gh pr checkout, passed to it as given, as the number of the pull request")


def gh_link_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Print the address that opens GitHub's form for a new pull request of OWNER:BRANCH into BASE of OWNER/NAME, filled in with the title, the description and the labels; nothing exists until someone who may open pull requests there opens the address and creates it. Push the branch first. It runs no gh and needs none, reads no state repository and writes nothing. A value that cannot make the address is refused as a usage error, the first of them alone, and an address longer than the 8,000 characters GitHub is known to take is refused with exit 1."
    sub.add_argument("-R", dest="repository", required=True, metavar="OWNER/NAME", help="the repository the pull request goes to")
    sub.add_argument("-b", dest="base", required=True, metavar="BASE", help="the branch of that repository the pull request is to be merged into")
    sub.add_argument("-H", dest="head", required=True, metavar="OWNER:BRANCH", help="the branch to merge, after the owner of the repository it was pushed to, that repository or a fork of it")
    sub.add_argument("-t", dest="title", required=True, metavar="TITLE", help="the title of the pull request")
    sub.add_argument("-l", dest="labels", action="append", metavar="LABEL", help="a label of the pull request, once per label")
    sub.add_argument("file", metavar="FILE", help="the description, or - for standard input")


def gh_watch_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Say how the pull request of OWNER:BRANCH in OWNER/NAME stands, as gh reads it with the credentials you gave it: the open pull request of that head with the highest number, else the one with the highest number. It prints whether it is open, merged or closed, with its address, its head, its checks, each counted by its run that started last, the failed ones by name, its reviews and how many comments it has, or that the branch has no pull request; the last line is state: STATE, which stands for what of these is news. Without -s it prints that at once. With -s, it looks every two minutes and prints at the first look whose state is another: a pull request that appeared, was merged or closed, another head, another set of failed checks, its checks all finished, a review or a comment; a check that passes while others still run is no news. Each look is compared with the state given alone, so a change undone between two looks, as a pull request closed and opened again, is no news; run it again with the state it printed, so that what changed after that run is told. It starts no look once -t ran out, but finishes the one under way. Exit 0 when it printed, 1 when -t ran out without news, and 2 when the pull request cannot be read: at once without -s, and with -s after five looks in a row failed or when -t ran out before any look worked. It needs gh, GitHub's command line program, on the PATH, reads no state repository and writes nothing."
    sub.add_argument("-R", dest="repository", required=True, metavar="OWNER/NAME", help="the repository the pull request goes to")
    sub.add_argument("-H", dest="head", required=True, metavar="OWNER:BRANCH", help="the branch, after the owner of the repository it was pushed to")
    sub.add_argument("-s", dest="state", metavar="STATE", help="the state an earlier run printed last, the value or the whole line: wait until the pull request's is another")
    sub.add_argument("-t", dest="timeout", type=seconds, metavar="SECONDS", help="end the wait after this many seconds without news")


def docs_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Print the page PAGE of CoDuck's documentation as the package holds it, PAGE being its name or its name with .md after it, as a link between pages writes it; without PAGE, list the pages, each by its name and its title, index first. A link between pages names the other page's file, so concepts.md#the-four-kinds reads as the page coduck docs concepts prints, at that heading. It reads no state repository and writes nothing."
    sub.add_argument("-j", dest="json", action="store_true", help="print JSON: the list of the pages, each with name and title, or the page with name, title and text")
    sub.add_argument("page", nargs="?", metavar="PAGE", help="the page, by its name, as index or concepts, or with .md after it")


def whole(value: str) -> int:
    if not value.isascii() or not value.isdigit():
        raise argparse.ArgumentTypeError(f"not a whole number: {value}")
    return int(value)


NEEDS_HERDR = "It needs herdr, which HERDR_BIN_PATH names or else the PATH holds, and reads no state repository."


def herdr_marks_arguments(watching: bool, sub: argparse.ArgumentParser) -> None:
    if watching:
        sub.description = f"Keep the marks of each agent session's open reviews in herdr current until it is stopped, as coduck herdr marks once sets them: every five seconds it reads the version of the review server's listing and herdr's list of panes, and sets the marks again when either changed or half a minute after it last set them, well within the 90 seconds a mark lasts. Whatever fails it says on standard error and goes on, and the marks fade by their own age meanwhile. The unit deploy/coduck-herdr-marks.service of CoDuck's repository runs it as a user service of systemd. Exit 130 on an interrupt. {NEEDS_HERDR}"
    else:
        sub.description = f"Set the marks of each agent session's open reviews in herdr once, from the listing of the review server at 127.0.0.1:PORT and herdr's list of panes. Each open review is one glyph, ◆ while it needs input or is approved and ✓ once it is ready, in the slot rv while it is new for the reviewer and rq otherwise, on the row of its session's pane in herdr's sidebar and on that of the pane's workspace, for 90 seconds; a slot that emptied since the last time is cleared. A review's session is the one owners.json in the folder herdr of the state folder names for its full name, else its author, the name it was opened under; a pane's session is its terminal title. What it found it keeps in marks.json there, which coduck herdr marks line reads. Exit 0 when the server answered and herdr refused nothing, else 1 with a line on standard error for each refusal; while the server does not answer it asks nothing of herdr. It prints nothing. {NEEDS_HERDR}"
    sub.add_argument("-p", dest="port", type=port, default=8090, metavar="PORT", help="the port of the review server, as server run -p takes it; the marks link the reviews at http://localhost:PORT (default: 8090)")


def herdr_line_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Print the review part of the status line of the session called NAME, for a status line that calls it at each refresh: the thread the session discusses, when coduck herdr discuss opened it for one, in dim grey; then its open reviews, those new for the reviewer first, the one new the longest first, in peach with the word of why, as new, message, commits, updated, ready or drafts, then the others, the oldest opened first, in grey; each by its short form as the page shows it, the branch with its round where it has one, or for a review named before 1.5.0 its id, as a link to its page. It prints the widest form that fits a line COLUMNS wide whose first USED columns are taken, ending four columns before the edge: every review, the grey ones folded into a count, the peach ones after the first folded too, the two slots as the sidebar shows them, and last the thread alone; and nothing where nothing fits or there is nothing to show. It shows no reviews once marks.json is more than 90 seconds old. It reads marks.json and the session's file of discussions in the folder herdr of the state folder and nothing else, and runs no herdr and needs none. Give a NAME that starts with a hyphen after the marker that ends the options, two hyphens."
    sub.add_argument("name", metavar="NAME", help="the session's name")
    sub.add_argument("columns", type=whole, metavar="COLUMNS", help="the width of the status line")
    sub.add_argument("used", type=whole, metavar="USED", help="the columns of the line taken already")


def herdr_discuss_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Take one thread of a review into a discussion with the reviewer in a new tab of herdr. ADDRESS is the thread's address in the page, ORIGIN/reviews/REVIEW/thread/ID with /K after it or not, or its path, which stands for http://localhost:8090; REVIEW is the review as -r takes it. Without -k it opens a fork of the review's session, the one Claude Code session herdr runs whose terminal title is the session's name, in that session's workspace and folder; with -k KIND a fresh session of that kind of agent, as claude or codex, in the workspace HERDR_WORKSPACE_ID names and the folder the command runs in, with the thread's messages in its first prompt. The first prompt sets the rules of the discussion, which coduck skill prints too. The review's session is the one owners.json in the folder herdr of the state folder names for its full name, else its author. It prints opened FORK for ADDRESS, and records the discussion in that folder for the session's status line. It refuses a finished review, a thread the review lacks and a thread whose discussion still runs, each in one line with exit 1, and a step of herdr that fails says what it leaves behind. It needs herdr, which HERDR_BIN_PATH names or else the PATH holds."
    sub.add_argument("-k", dest="kind", metavar="KIND", help="start a fresh session of this kind of agent, in place of a fork of the review's session")
    sub.add_argument("address", metavar="ADDRESS", help="the thread's address in the page, or its path")


def clone_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Run git clone with URL, and DIR where given, and put the new clone in the registry of clones of this machine: for the product -p names, else for the one product whose origin is the clone's remote; where no product has that origin, it makes the product first, with the title -t gives or else the last segment of URL, and the remote's URL as its origin; where several have it, it puts the clone in the list of none. No other argument reaches git: clone with git's own options by hand, and run coduck product register in the clone. When git fails nothing is made and the command exits with git's code."
    sub.usage = "%(prog)s [-h] [-p PRODUCT | -t TITLE] URL [DIR]"
    sub.add_argument("-p", dest="product", metavar="PRODUCT", help="the product the clone is of, in full, by its id or by its words, as for the clone of a fork (default: the one product whose origin is the clone's remote, made where none has it)")
    sub.add_argument("-t", dest="title", metavar="TITLE", help="the title of the product made where no product has the clone's remote as its origin (default: the last segment of URL)")
    sub.add_argument("url", metavar="URL", help="the repository, as git clone takes it")
    sub.add_argument("folder", nargs="?", metavar="DIR", help="the folder to clone into (default: the one git makes)")


def watch_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Print one line of JSON for each change of an issue, a project or a review that the filters keep, as it happens, and run until stopped: exit 130 on an interrupt, 0 once its output is closed, and 1 when it cannot read the state repository. It looks at main, the comments refs of issues and the review refs within a quarter of a second of a change CoDuck made and within three seconds of one made by hand, reads the state repository alone and writes nothing. A line holds at, the time of the change's commit; kind, issue, project or review; name, the thing's full name; event; by, the name the change was made under, as wait reads it; role, reviewer, agent or null; commit, the commit's id; subject, the first line of its message; and for an issue or a project its state, product and labels, for a review its status, as its ref records it, product and labels, as the thing is when the line is printed, also for a line -s prints of an older change, null where it cannot be read. The filters are judged on the thing as it is then too. The events of an issue are file, a commit on main that changed its file, one line for each issue it changed, a merge by what it changed against its first parent and the commits it merged not at all, with action, the first word of a commit CoDuck made and null for one made by hand; comment, reply, resolve, reopen, mirror, receive and edit, with thread; and attach, a file a commit on main added to its folder of attached files, one line for each file, with asset, its address. The one event of a project is file, a commit on main that changed its file, as putting an issue onto its board or taking one off it does, with action, one line for each project it changed, after the lines of the issues it changed and before those of the files it attached. Those of a review are open and the word of each action that wait counts as news, with thread where the action is on one, and attach as for an issue. The lines of one commit share its commit, so a line is known by its commit, its kind, its name, its event and, for an attach, its asset together. Changes made under the caller's name are left out."
    sub.add_argument("-k", dest="kinds", action="append", choices=watch.KINDS, metavar="KIND", help="watch issues, projects or reviews alone, as issue, project or review, once per kind (default: all three)")
    sub.add_argument("-p", dest="products", action="append", metavar="PRODUCT", help="keep what is of PRODUCT, in full, by its id or by its words, once per product, any of them")
    sub.add_argument("-i", dest="projects", action="append", metavar="PROJECT", help="keep what is in PROJECT, in full, by its id or by its words, once per project, any of them: the project itself, an issue its board holds, also through the issues it is a part of, and a review it names or an issue on its board names")
    sub.add_argument("-l", dest="labels", action="append", metavar="LABEL", help="keep what carries LABEL, once per label, every one of them")
    sub.add_argument("-s", dest="since", type=moment, metavar="TIME", help="first print every change at TIME or later, oldest first, TIME as a line's at gives it; after a restart, give the at of the last line read and drop the lines whose commit, kind, name, event and asset were read")
    sub.add_argument("-a", dest="all", action="store_true", help="print the changes made under the caller's name too")


def held_list_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "List every action of this machine that the remote of the state repository has not taken in and that could not land on what came in, newest first, each with why and, for a change of main or of the pins, what it asked for."
    sub.add_argument("-j", dest="json", action="store_true", help="print the held actions as JSON, as the server gives them")


def held_retry_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Try the held action ID again now, as its own writer, and print what landed."
    sub.add_argument("id", metavar="ID", help="the held action, as held list names it")


def held_drop_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Drop the held action ID for good, and print what it was. A dropped action is gone for good."
    sub.add_argument("id", metavar="ID", help="the held action, as held list names it")


def link_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Print the address on github.com of the file at PATH, read from the folder this command runs in, on the current branch as the remote holds it, with HEADING after a # as given. Write it in a text of an issue, a project or a review to link a file of a repository: the page shows the file from a clone a review names, and anyone else reads it on github.com. Never link a file of another repository by a relative path or a path of this machine. It fetches nothing: a branch the remote lacks as this clone knows it is refused, so push it first, or name another ref with -a."
    sub.usage = "%(prog)s [-h] [-a REF] [-o REMOTE] PATH[#HEADING]"
    sub.add_argument("-a", dest="at", metavar="REF", help="a branch, a tag, HEAD or a full commit id of the remote instead of the current branch")
    sub.add_argument("-o", dest="remote", metavar="REMOTE", help="the remote on github.com (default: the upstream remote of the branch the address names, else origin)")
    sub.add_argument("where", metavar="PATH[#HEADING]", help="the file, from the folder this command runs in, and the heading the address opens at")


def changes_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Print what changed for the one who runs the command in the version of CoDuck that is installed, from the changelog that ships with it: what to type now where something else was typed before, what is new and what is refused. With -s, print every version newer than VERSION, newest first. The changelog starts at 1.5.0."
    sub.add_argument("-s", dest="since", type=version_of, metavar="VERSION", help="every version newer than this one, as X.Y.Z")
    sub.add_argument("-j", dest="json", action="store_true", help="print JSON, a list of the versions, each with version, date and text")


def skill_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Print the skill that tells agents how to work with this version of CoDuck, for the folder an agent reads its skills from."


def version_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Print the version of CoDuck that is installed."


def version_given(value: str) -> str:
    version_of(value)
    return value


def upgrade_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = "Bring CoDuck on this machine to this version, the one that runs the command, in the order of the steps by hand of the page upgrading: read what the upgrade needs, then, where its manager says it runs, stop the server's service, the systemd user unit coduck.service or else the launch agent of CoDuck's server in ~/Library/LaunchAgents, each found by its file, and wait up to 10 seconds each for the manager to say it runs no more and for the port to fall silent; where the version installed is another, back up the current state repository into backups/before-VERSION of the state folder and install this version as the uv tool, from where this version came from and with the Python the tool had, and check that the installed command is this version; run its migration of the current state repository from a new empty folder outside every repository, and say there where other machines on its remote must follow; start the service and wait up to 30 seconds for the server to answer as this version, then restart the marks of herdr where their unit runs, saying in one line where that fails; and write the skill to each file the git setting coduck.skillpath names, through a link to the file it names, where its content differs. One upgrade runs at a time, holding upgrade.lock in the state folder. It prints a line for each step it took and then the version it came from, or one line where every step found nothing to do, and last the other state repositories of the machine, each to be brought along with coduck state switch NAME and coduck state migrate. Each step is decided from what is there, so a run after one that stopped does what is left, and coduck upgrade VERSION, VERSION being the version installed, finishes an upgrade that stopped after the install. The installed command, the uv tool's own, takes these steps itself, with no install, for its own version; for a newer one it hands over to the upgrade of VERSION, by default the newest, run through uvx outside every tool's environment from where it was installed, an index such as PyPI or a git repository, whose highest tag vX.Y.Z is the newest. One installed from a wheel file or a folder names no other version, so without VERSION it takes the steps itself, and a newer VERSION is refused. It refuses, changing nothing, where its version is not three numbers or its record of where it came from cannot be read, where it runs from a checkout under development, an editable install and no release, without uv on the PATH, and for a hand-over without uvx there, while another upgrade runs, where CoDuck is no uv tool here or the command in uv's folder of commands belongs to no tool of this uv, where the version installed is older than 1.6.0 or newer than this one, where VERSION is older than the installed command's or, for any other run, not its own version, while a server answers on the port that no service runs, the service's manager saying it does not run, where more than one launch agent runs CoDuck's server, while an action of this machine is held back or not pushed to its remote yet, where the migration's empty folder would lie inside a git repository, as TMPDIR may put it, and where the service still runs 10 seconds after its stop. A backup or an install that fails starts the service again where it ran and the older version is still installed, saying whether that start went through; an install that leaves no usable command or another version than this one, and a migration that refuses, leave it stopped; each ends with exit 1, and so does a server that does not answer as this version; a skill file it cannot write, a skill path that is no absolute path among them, is named and ends the upgrade with exit 1 once the rest is done. It reads no screen names and writes nothing under a name."
    sub.add_argument("-p", dest="port", type=port, metavar="PORT", help="the port the server answers on, which the upgrade asks before the stop and after the start (default: the -p of the service's command, else 8090)")
    sub.add_argument("version", nargs="?", type=version_given, metavar="VERSION", help="the version to upgrade to, as X.Y.Z: the one the installed command hands over to (default: the newest), and for any other run its own alone")


def line_span(value: str) -> tuple[int, int]:
    """Line N or lines N to M, as -l gives them, counted from 1 with N at most M."""
    first, dash, last = value.partition("-")
    numbers = [first, last] if dash else [first]
    if not all(n.isascii() and n.isdigit() and len(n) <= 9 and int(n) >= 1 for n in numbers) or int(numbers[0]) > int(numbers[-1]):
        raise argparse.ArgumentTypeError(f"not line N or lines N-M, counted from 1 with N at most M: {value}")
    return int(first), int(numbers[-1])


def list_description(kind: str) -> str:
    if kind == "product":
        return "List every product: its name, its origin or no origin, and its title."
    if kind == "project":
        return "List the open projects, and with -a the closed ones too: the name, the state, the product, how many issues of the board are open and closed, and the title, newest first. A project that cannot be read is listed last."
    return "List the open issues, and with -a or -s closed ones too: the name, the state, followed by blocked while an issue that blocks it is open, the product and the title, by state, then newest first. An issue that cannot be read is listed last."


def show_description(kind: str) -> str:
    known = {
        "product": "its origin, the labels it offers and those in use, how many of its issues and projects are open",
        "project": "its product, its state, its labels, its board, its reviews, each with its state or not here",
        "issue": "its product, its state, its labels, its assignees, its milestone, what it is a part of, its children, what blocks it and what it blocks, its pull requests, its twin and its reviews, each with its state or not here",
    }[kind]
    return f"Show {issues.ARTICLE[kind]}: {known}, its other fields, who created and changed it, its problems and its text; the last line is the version of the state repository. One that cannot be read shows its problems and its file as it is."


def names_help(kind: str, removing: bool) -> str:
    """What the help of add and remove says of how their items are named."""
    if kind == "product":
        return " A label is taken as written."
    literal = "labels are taken as written" if kind == "project" else "labels and assignees are taken as written, and so are pull requests, as owner/repo#N"
    named = "named as the list holds it, so that a name that leads nowhere can be taken out, or else" if removing else "named"
    return f" An issue or a review is {named} in full, by its id or by its words; {literal}."


def read_text(file: str) -> str:
    try:
        return sys.stdin.read() if file == "-" else Path(file).read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise common.Refused(f"{'standard input' if file == '-' else file} is not UTF-8 text: {error}") from None


def read_as_it_is(file: str) -> str:
    """Rule 92: the text of FILE, or of standard input for -, with every line end as it stands, since a file of the
    state repository keeps the bytes a text was given in."""
    try:
        return (sys.stdin.buffer.read() if file == "-" else Path(file).read_bytes()).decode("utf-8")
    except UnicodeDecodeError as error:
        raise common.Refused(f"{source_of(file)} is not UTF-8 text: {error}") from None


def target(given: str | None, cat: issues.Catalog | None = None) -> review.Place:
    """Rules 116, 433 and 434: the review that -r names, in full, by its branch, by its branch and round, or one opened
    before 1.5.0 by its id or by its words, or without -r the open review of the current branch for a product of the
    clone the command runs in, refused with the ref of the branch's review that the clone still keeps under a prefix
    of before, where the migration would find one; its code read in the clone the command runs in where that has it."""
    cwd = Path.cwd()
    return review.here(cwd, (migrations.CLONE_REFS, migrations.FORMER_REF_PREFIX), cat) if given is None else review.found(given, cat, cwd)


def writer_of(names: common.Names, name: str, for_reviewer: bool) -> common.Writer:
    """Who a command writes as: the caller's name on the agent's side, or with -w the reviewer through that name,
    refused where the settings name no web user."""
    return common.for_reviewer(names, name) if for_reviewer else common.Writer(name, common.AGENT)


@dataclass(frozen=True)
class Passing:
    """Rules 442 and 525: of a command that passes arguments to git or gh as given, the word of its own after which
    every argument is the program's, CoDuck's options standing before it, or None where CoDuck's options follow the
    command's words and the first argument that is none of them and no value of one is the program's first; the
    program's command they go to; and CoDuck's options that take a value, as the next argument or joined to the
    letter."""

    word: str | None
    program: str
    valued: tuple[str, ...]

    def own(self, argument: str) -> bool:
        """Whether an argument where CoDuck's options may stand is one of them, -h among them."""
        return argument == "-h" or any(argument.startswith(option) for option in self.valued)


@dataclass(frozen=True)
class Command:
    """Rules 501, 511, 516 and 519: a command of the tree, and everything the command line decides by it: its words,
    the thing first; its one line in the help; what gives its parser its description and its arguments; what runs
    it, given the parse and, where it reads the caller's name, the Caller, read before anything else; whether it
    reads the screen names at all, and so refuses to run while the two are equal, given none of its options that read
    them, as -u of show does, which docs/reference.md and deploy/install.md list from this field; whether it is a loop, which reads its refs and settings anew each time and is no one operation; the argument that names the
    state repository it works on in the place of the current one; whether it first finishes what the log of actions
    of the current state repository left unfinished, as every command but one that makes another state repository
    does; what it checks before anything is read, given its words, as that the program an integration runs is there
    (rule 549), and the usage errors argparse leaves to it, refused with exit 2; where every argument after
    CoDuck's options is git's or gh's; and, for an action written to a review, the word the review stores as its
    commit's action and its entry's kind, as 1.5.0 stored it whatever is typed now."""

    words: tuple[str, ...]
    summary: str
    arguments: Callable[[argparse.ArgumentParser], None]
    runs: Callable[..., int]
    caller: bool = False
    names: bool = True
    loop: bool = False
    chooses: str | None = None
    recovers: bool = True
    first: Callable[[tuple[str, ...]], None] | None = None
    usage: Callable[[argparse.Namespace], None] | None = None
    passes: Passing | None = None
    stores: str = ""


@dataclass(frozen=True)
class Caller:
    """Rule 511: who runs a command that reads the caller's name: the screen names of the settings, the name the
    command writes under and counts as its caller's, and the writer it writes as, with -w the reviewer through that
    name."""

    names: common.Names
    name: str
    writer: common.Writer


def caller_of(args: argparse.Namespace) -> Caller:
    """The caller, refused where the screen names are equal, where -n gives the web user's name or no screen name,
    and with -w where the settings name no web user."""
    names = common.screen_names()
    name = common.caller_name(names, args.caller)
    return Caller(names, name, writer_of(names, name, getattr(args, "for_reviewer", False)))


def run(args: argparse.Namespace) -> int:
    """Rules 501 and 511: the command the parse found, run in the folder -C names, or else where it started, with
    its caller read before anything else where it reads the caller's name."""
    if args.directory is not None:
        try:
            os.chdir(args.directory)
        except OSError:
            raise common.Refused(f"cannot run in {args.directory}, which is no directory CoDuck can enter") from None
    command: Command = args.command
    return command.runs(args, caller_of(args)) if command.caller else command.runs(args)


def thing_attach(kind: str, args: argparse.Namespace) -> int:
    """Rules 268, 280 and 297: attaches FILE to the thing of the kind that NAME names, under the name -n gives or
    else coduck.cliuser, on the agent's side, and prints the line of Markdown that puts it into a text."""
    by = state.writer(args.caller)
    cat = issues.catalog(state.read(), stamps=False)
    return attached(by, kind, issues.lookup(cat, kind, args.name), args.file)


def review_attach(args: argparse.Namespace) -> int:
    """Rules 268, 280 and 297: attaches FILE to the review -r names, as attach names a thing, or else to the open
    review of the branch checked out where the command runs."""
    by = state.writer(args.caller)
    cat = issues.catalog(state.read(), stamps=False)
    if args.review is not None:
        return attached(by, "review", issues.lookup(cat, "review", args.review), args.file)
    place = target(None, cat)
    return attached(by, "review", state.review_name(place.ref) or place.ref, args.file)


def attached(by: common.Writer, kind: str, name: str, file: str) -> int:
    print(assets.attach(by, kind, name, file, attached_bytes(file))["markdown"])
    return 0


def attached_bytes(file: str) -> bytes:
    """Rule 297: the bytes of FILE, refused by its size before they are read where it holds more than a file attached
    may, and read to one byte past that limit at most."""
    with open(file, "rb") as found:
        size = os.fstat(found.fileno()).st_size
        if size > assets.LIMIT:
            raise common.Refused(assets.too_large(size, file))
        data = found.read(assets.LIMIT + 1)
    if len(data) > assets.LIMIT:
        raise common.Refused(assets.too_large(len(data), file))
    return data


def watch_command(args: argparse.Namespace, caller: Caller) -> int:
    """Rules 203, 204, 208, 518 and 596: the watch of the kinds -k names by their things, with the products and the
    projects that -p and -i name looked up before it starts, a name that fits none or several refused, and the
    caller's own changes left out unless -a."""
    try:
        cat = issues.current()
        filters = watch.Filters(
            kinds=frozenset(args.kinds or watch.KINDS),
            products=frozenset(issues.lookup(cat, "product", given) for given in args.products or ()),
            projects=frozenset(issues.lookup(cat, "project", given) for given in args.projects or ()),
            labels=frozenset(args.labels or ()),
            caller=None if args.all else caller.name,
            since=args.since,
        )
        return watch.run(filters, sys.stdout)
    except KeyboardInterrupt:
        return watch.INTERRUPTED


def review_show(args: argparse.Namespace, caller: Caller) -> int:
    """Rules 118 to 122 and 152 to 154: the review -r names, or else the open review of the branch checked out, as
    show prints it, or with -u what waits on the caller alone, as lines or as JSON."""
    cat = issues.catalog(state.read(), stamps=False)
    place = target(args.review, cat)
    view = review.state_view(place, review.load(place), cat)
    name = caller.name if args.unanswered else None
    show(view, name, args.json, set() if name is None else review.answered(place.store, place.ref, view["version"], view["threads"], name))
    return 0


def review_comments(args: argparse.Namespace, caller: Caller) -> int:
    """Rule 503: the threads of the review, the conversation among them, each as show prints it, and its version
    last, or with -j the threads and the version as show -j holds them; nothing of the description, the notes or
    the pending edits. It reads the screen names as show does."""
    cat = issues.catalog(state.read(), stamps=False)
    place = target(args.review, cat)
    view = review.state_view(place, review.load(place), cat)
    if args.json:
        print_json({"threads": view["threads"], "version": view["version"]})
        return 0
    print(with_version([], [thread_lines(thread) for thread in view["threads"]], view["version"]))
    return 0


def review_text(args: argparse.Namespace, caller: Caller) -> int:
    place = target(args.review)
    return review_acted(args, caller, place, {"kind": "describe", "text": read_text(args.file)})


def review_comment(args: argparse.Namespace, caller: Caller) -> int:
    place = target(args.review)
    old, file = len(args.rest) == 2, args.rest[-1]
    record = review.load(place).review
    return review_acted(args, caller, place, {"kind": "thread", "anchor": review.agent_anchor(place, record, args.where, old), "body": read_text(file)})


def review_reply(args: argparse.Namespace, caller: Caller) -> int:
    place = target(args.review)
    return review_acted(args, caller, place, {"kind": "reply", "thread": args.thread, "body": read_text(args.file)}, args.thread)


def review_mark(args: argparse.Namespace, caller: Caller) -> int:
    """resolve and reopen, whose action on a review is named as the word they store."""
    place = target(args.review)
    return review_acted(args, caller, place, {"kind": args.command.stores, "thread": args.thread})


def review_acted(args: argparse.Namespace, caller: Caller, place: review.Place, action: dict, thread: str | None = None) -> int:
    """Rules 516 and 517: writes the action to the review under the word its command stores, with -i the mark needs
    input, and prints the verb typed and the review, and the thread the action made or names."""
    command: Command = args.command
    made = review.act(place, caller.writer, command.stores, review.action_of(action), getattr(args, "needs_input", False))
    written = made.get("thread", thread)
    print(f"{command.words[-1]}: {place.shown}" + ("" if written is None else f", thread {written}"))
    return 0


def review_set(args: argparse.Namespace, caller: Caller) -> int:
    """Rule 503: the base or the product of the review, changed, and printed as the review records it."""
    place = target(args.review)
    if args.field == "base":
        print(f"{place.shown} is against {review.change_base(place, caller.writer, args.value)['base']}")
        return 0
    cat = issues.catalog(state.read(), stamps=False)
    print(f"product of {place.shown}: {review.change_product(place, caller.writer, issues.lookup(cat, 'product', args.value), cat)['product']}")
    return 0


def review_labels(removing: bool, args: argparse.Namespace, caller: Caller) -> int:
    """Rule 503: labels added to the review, or taken out of it, and its labels printed."""
    place = target(args.review)
    made = review.change_labels(place, caller.writer, remove=args.items) if removing else review.change_labels(place, caller.writer, add=args.items)
    print(f"labels of {place.shown}: {', '.join(made['labels']) or 'none'}")
    return 0


def review_wait(args: argparse.Namespace, caller: Caller) -> int:
    return wait(target(args.review), caller.name, args.since, args.timeout)


def note_add(args: argparse.Namespace, caller: Caller) -> int:
    """Rule 56: adds a note to the review."""
    place = target(args.review)
    text = review.note_text(read_text(args.file))
    print(f"added note {review.add_note(place, caller.writer, text)['note']} to {place.shown}")
    return 0


def note_edit(args: argparse.Namespace, caller: Caller) -> int:
    """Rule 56: changes a note of the review."""
    place = target(args.review)
    text = review.note_text(read_text(args.file))
    review.change_note(place, caller.writer, args.id, text)
    print(f"changed note {args.id} of {place.shown}")
    return 0


def note_remove(args: argparse.Namespace, caller: Caller) -> int:
    """Rule 56: removes a note of the review."""
    place = target(args.review)
    review.remove_note(place, caller.writer, args.id)
    print(f"removed note {args.id} from {place.shown}")
    return 0


def review_pull(args: argparse.Namespace, caller: Caller) -> int:
    return pull(target(args.review), caller.writer)


def review_head(args: argparse.Namespace, caller: Caller) -> int:
    place = target(args.review)
    before = review.load(place).review
    made = review.record_head(place, caller.writer)
    kept = (made["head"], made["mergeBase"]) == (before["head"], before["mergeBase"])
    print(f"{place.shown} has head {made['head']} recorded already" if kept else f"{place.shown} records head {made['head']}")
    return 0


def review_ready(args: argparse.Namespace, caller: Caller) -> int:
    place = target(args.review)
    review.ready(place, caller.writer, args.remote)
    print(f"{place.shown} is ready")
    return 0


def review_done(args: argparse.Namespace, caller: Caller) -> int:
    place = target(args.review)
    review.done(place, caller.writer)
    print(f"{place.shown} is done")
    return 0


def product_register(args: argparse.Namespace, caller: Caller) -> int:
    """Rule 436: puts the clone the command runs in in the registry, for the product named or the one whose origin
    is a remote of it, and prints a line for each product; it commits nothing and refuses outside a clone with git's
    words. It reads the screen names as every command that reads a clone's registry does."""
    clone = git.common_dir(Path.cwd())
    cat = issues.catalog(state.read(), stamps=False)
    product = None if args.product is None else issues.lookup(cat, "product", args.product)
    print("\n".join(f"clone {clone} is a clone of product {name} on this machine" for name in review.register_clone(clone, product, cat)))
    return 0


def product_unregister(args: argparse.Namespace, caller: Caller) -> int:
    """Rule 436: takes the clone the command runs in out of the registry, of the product named or of every one, and
    prints a line for each product; it commits nothing."""
    clone = git.common_dir(Path.cwd())
    cat = issues.catalog(state.read(), stamps=False)
    product = None if args.product is None else issues.lookup(cat, "product", args.product)
    dropped = review.unregister_clone(clone, product)
    print("\n".join(f"clone {clone} is no longer a clone of product {name} on this machine" for name in dropped) or (f"clone {clone} is in the registry for no product" if product is None else f"clone {clone} is not in the registry for product {product}"))
    return 0


def open_review(args: argparse.Namespace, caller: Caller) -> int:
    """Rules 114, 118, 119, 121 and 438 to 441: opens a review of the branch checked out where the command runs, with
    the description of FILE or none, for the product that -p names, or else the product of the clone, with the labels
    of -l, named in the reviews of the projects of -i and the issues of -c, and prints its name, its product and what
    names it."""
    cwd = Path.cwd()
    branch = git.current_branch(cwd)
    if branch is None:
        raise common.Refused("HEAD is detached; check out the branch to review")
    clone = git.common_dir(cwd)
    base, base_remote = review.base_of(clone, args.base)
    text = None if args.file is None else read_text(args.file)
    cat = issues.catalog(state.read(), stamps=False)
    product, found = review.product_for_open(clone, cat, args.product)
    projects = issues.unique(issues.lookup(cat, "project", given) for given in args.projects or ())
    parents = issues.unique(issues.lookup(cat, "issue", given) for given in args.parents or ())
    holders = [("project", held) for held in projects] + [("issue", held) for held in parents]
    name = review.open_review(clone, branch, base, text, caller.writer, product, args.labels or (), found, holders, base_remote)
    print(f"opened review {name} of {branch} for product {product}" + "".join(f", in project {p}" for p in projects) + "".join(f", a part of issue {p}" for p in parents))
    return 0


def replacing(ids: list[str]) -> str:
    """The end of the line of an edit that counts as taken: the edits it replaced, or nothing when it replaced none."""
    if not ids:
        return ""
    return f"; it replaces edit {ids[0]}" if len(ids) == 1 else f"; it replaces edits {', '.join(ids[:-1])} and {ids[-1]}"


def pull(place: review.Place, writer: common.Writer) -> int:
    """Rule 5: exits 1 when an edit clashed or could not be applied at all. The line of an edit that counts as taken
    names the edits it replaced, oldest first."""
    outcomes = review.pull(place, Path.cwd(), writer)
    if not outcomes:
        print(f"{place.shown} has no pending edits")
    for edit in outcomes:
        what = f"edit {edit['id']} of {edit['path']} by {edit['author']}"
        if edit["outcome"] == "taken":
            print(f"took {what} into the worktree and its index{replacing(edit['replaced'])}")
        elif edit["outcome"] == "clash":
            print(f"{what} clashes with the branch: resolve the conflict markers in {edit['path']}; the edit counts as taken{replacing(edit['replaced'])}", file=sys.stderr)
        else:
            print(f"{what} was not taken in, so it stays pending: {edit['reason']}", file=sys.stderr)
        if edit.get("state") == "withdrawn":
            print(f"{what} was withdrawn while it was taken in; undo its change if the withdrawal stands", file=sys.stderr)
    return 0 if all(edit["outcome"] == "taken" and edit["state"] == "taken" for edit in outcomes) else 1


def lines_words(start: int, end: int) -> str:
    return f"line {start}" if start == end else f"lines {start} to {end}"


def where(anchor: dict | None) -> str:
    if anchor is None:
        return "conversation"
    if review.is_whole(anchor):
        return f"{anchor['path']} as a whole"
    place = anchor.get("path", "the description")
    side = "old " if anchor["side"] == "old" else ""
    return f"{place}, {side}{lines_words(anchor['startLine'], anchor['endLine'])}"


def indented(text: str, by: str) -> list[str]:
    return [f"{by}{line}" if line else "" for line in text.rstrip("\n").split("\n")]


def event_lines(item: dict, news: bool = False) -> list[str]:
    """The lines of one event of a thread. Rule 602: an edit names its message by the name and the time it was
    written under, which the line of that message shows, where the event says them, else by its id; in a listing,
    where the line of the message holds the text it has now, the edit gives the text it replaced, and as news, which
    holds the edit alone, the text it gave."""
    kind, at = item["type"], item["at"]
    who = item["author"] + (f" (through {item['through']})" if "through" in item else "")
    if kind == "message":
        return [f"  {who} at {at}:", *indented(item["body"], "    ")]
    if kind == "verdict":
        said = "approved" if item["verdict"] == "approve" else "reviewed"
        return [f"  {who} {said} at {at}" + (":" if item.get("summary") else ""), *indented(item.get("summary", ""), "    ")]
    if kind == "open":
        if "anchor" not in item:
            return []
        quoted = indented("\n".join(item["lines"]), "  | ") if "lines" in item else []
        return [f"  on {where(item['anchor'])} at {item['anchor'].get('commit') or item['anchor']['blob']}:", *quoted]
    if kind == "apply":
        return [f"  {who} applied the suggestion of message {item['message']} at {at}"]
    if kind == "base":
        return [f"  {who} changed the base from {review.short_ref(item['from'])} to {review.short_ref(item['to'])} at {at}"]
    if kind == review.PRODUCT:
        return [f"  {who} changed the product from {item['from']} to {item['to']} at {at}"]
    if kind == review.LABELS:
        said = [f"{verb} the labels {', '.join(item[key])}" for key, verb in (("added", "added"), ("removed", "took out")) if item.get(key)]
        return [f"  {who} {' and '.join(said)} at {at}"]
    if kind == "project":
        return [f"  {who} changed the project from {item.get('from', 'none')} to {item.get('to', 'none')} at {at}"]
    if kind == review.READY:
        return [f"  {who} gave the ready signal at {at}"]
    if kind == review.NEEDS_INPUT:
        return [f"  {who} marked the review as needing input at {at}"]
    if kind == "mirror":
        return [f"  {who} marked it as mirrored at {at}"]
    if kind == "edit":
        named = f"the message of {item['of']['author']} at {item['of']['at']}" if "of" in item else f"message {item['message']}"
        said, text = ("which now says", item.get("body")) if news else ("which said", item.get("was"))
        changed = [] if text is None else [f"  {who} edited {named} at {at}, {said}:", *indented(text, "    ")]
        return [*changed, *([f"  {who} recorded {item['comment']} as the comment of {named} at {at}"] if "comment" in item else [])]
    return [f"  {who} {'resolved' if kind == 'resolve' else 'reopened'} it at {at}"]


def heading(thread: dict) -> str:
    return "conversation" if thread["id"] == review.CONVERSATION else f"thread {thread['id']} on {where(thread['anchor'])}"


def comment_heading(kind: str) -> Callable[[dict], str]:
    """How a thread on an issue or a project is headed: on the whole thing, or on the lines of its file it was
    written on, and, rule 610, that it is the mirrored thread where it is."""

    def head(thread: dict) -> str:
        anchor = thread["anchor"]
        return f"thread {thread['id']} on " + (f"the {kind}" if anchor is None else lines_words(anchor["startLine"], anchor["endLine"])) + (", mirrored" if thread.get("mirrored") else "")

    return head


def thread_lines(thread: dict, head: Callable[[dict], str] = heading) -> list[str]:
    """A thread as show prints it: its heading, with its state and where its lines are now or that it is outdated,
    and a thread on a file as a whole, rule 122, with whether it is on a file the branch deletes and is outdated; then
    its events."""
    said = head(thread)
    if thread["id"] != review.CONVERSATION:
        said += f", {thread['state']}"
        anchor, position, place = thread["anchor"], thread["position"], thread["place"]
        if anchor is not None and review.is_whole(anchor):
            said += (", deleted by the branch" if anchor["side"] == "old" else "") + (", outdated" if position is None else "")
        elif position is not None:
            said += f", now {lines_words(position['startLine'], position['endLine'])}"
        elif anchor is not None:
            said += ", outdated" + ("" if place is None else f", placed at {lines_words(place['startLine'], place['endLine'])}")
        if thread.get("answered"):
            said += ", shown for the answer after your last write"
    return [said, *[line for item in thread["events"] for line in event_lines(item)]]


def note_lines(note: dict) -> list[str]:
    changed = f", changed by {note['changedBy']} at {note['changedAt']}" if "changedAt" in note else ""
    return [f"note {note['id']} by {note['author']} at {note['at']}{changed}", *indented(note["text"], "  ")]


def edit_lines(edit: dict) -> list[str]:
    head = f"edit {edit['id']} of {edit['path']} by {edit['author']} at {edit['at']}, {edit['state']}"
    return [head, *(indented(edit["patch"], "  ") if edit.get("patch") else [])]


def waits_on(thread: dict, caller: str) -> bool:
    """Whether the thread is open and its last word is another name's than caller's; a message that caller posted for
    the reviewer is its own word, rule 59."""
    said = review.words(thread["events"])
    return thread["state"] == "open" and bool(said) and said[-1].get("through", said[-1]["author"]) != caller


def recorded_line(view: dict) -> list[str]:
    """Rule 463: where the head shown is not the head the review recorded, the line of the recorded span and how the
    head here stands to it, by the relation of the view, or that no head is recorded; nothing where the two agree."""
    recorded = view["recorded"]
    if view["head"] == recorded["head"]:
        return []
    if recorded["head"] is None:
        return ["no head recorded"]
    stands = {"behind": "is behind it", "ahead": "is ahead of it", "diverged": "has diverged from it"}.get(view["relation"], "cannot be compared with it here")
    return [f"recorded head {recorded['head']}, merge base {recorded['mergeBase'] or 'none'}; the head here {stands}"]


def head_lines(view: dict) -> list[str]:
    """Rules 118 to 121 and 463: the head of a review as show prints it: the title; the name, the product with its
    title, or no such product where its file is gone, and who opened it when; the branch into the base, the state and
    the status; the clone this machine reads its code in, or none; the labels, the projects, those through an issue
    with the issues, and the address of before of a migrated review, each where there is one; the head and the merge
    base shown, and the recorded span where the head shown is another."""
    record, product = view["review"], view["product"]
    title = "no such product" if product["title"] is None else product["title"]
    through = {entry["project"]: entry["issues"] for entry in view["through"]}

    def projected(name: str) -> str:
        issued = through.get(name)
        return name if not issued else f"{name} (through {'issue' if len(issued) == 1 else 'issues'} {issues.joined(issued)})"

    return [
        record["title"],
        f"{view['name']}, product {product['name']} ({title}), opened by {record['author']} at {record['opened']}",
        f"{record['branch']} into {review.short_ref(record['base'])}, {record['state']}" + (f", {view['status']}" if view["status"] else ""),
        f"clone {view['clone']['path']}" if view["clone"] else "no clone on this machine",
        *([f"labels: {', '.join(view['labels'])}"] if view["labels"] else []),
        *([f"projects: {', '.join(map(projected, view['projects']))}"] if view["projects"] else []),
        *([f"formerly {view['formerly']}"] if "formerly" in view else []),
        f"head {view['head'] or 'gone'}, merge base {view['mergeBase'] or 'none'}",
        *recorded_line(view),
    ]


def waiting_threads(threads: list[dict], caller: str, answered: set[str], logged: Callable[[list[dict]], list[dict]] = list) -> list[dict]:
    """Rules 152 to 154: what waits on the caller among the threads, in their order: those waits_on passes, and the
    resolved ones that review.answered gives, each marked answered. logged gives the events of a thread in the order
    of its log, where the threads give them in another, as the mirrored thread of an issue gives its messages by
    their times, rule 609: its last word is the one that came in last."""
    return [thread | {"answered": True} if thread["id"] in answered else thread for thread in threads if waits_on(thread | {"events": logged(thread["events"])}, caller) or thread["id"] in answered]


def show(view: dict, caller: str | None, as_json: bool, answered: set[str]) -> None:
    """The review as show prints it, or with a caller, as -u gives one, what waits on that caller alone: the threads
    of waiting_threads, among them those answered, and the pending edits."""
    threads = view["threads"] if caller is None else waiting_threads(view["threads"], caller, answered)
    edits = [e for e in view["edits"] if e["state"] == "pending"]
    if as_json:
        found = {"review": view["review"], "threads": threads, "edits": edits, "version": view["version"]}
        print(json.dumps(found if caller else view | found, indent=2, ensure_ascii=False))
        return
    out = [] if caller is not None else [*head_lines(view), "", "description", *indented(view["description"], "  ")]
    notes = view["notes"] if caller is None else []
    print(with_version(out, [note_lines(n) for n in notes] + [thread_lines(t) for t in threads] + [edit_lines(e) for e in edits], view["version"]))


def with_version(out: list[str], blocks: list[list[str]], version: str) -> str:
    """The lines of out, then each block after a blank line, and the version last, after a blank line where anything
    comes before it."""
    for block in blocks:
        out = [*out, "", *block] if out else block
    return "\n".join([*out, "", f"version: {version}"] if out else [f"version: {version}"])


def news_lines(item: dict, head: Callable[[dict], str] = heading) -> list[str]:
    out = [item["subject"]]
    for thread in item["threads"]:
        out += [f"  {head(thread)}", *[f"  {line}" for e in thread["events"] for line in event_lines(e, True)]]
    for edit in item["edits"]:
        out += [f"  {line}" for line in edit_lines(edit)]
    if item["description"] is not None:
        out += ["  the description now reads:", *indented(item["description"], "    ")]
    if item["state"] is not None:
        out += [f"  the review is {item['state']} now"]
    return out


def wait(place: review.Place, caller: str, since: str | None, timeout: int | None) -> int:
    """Returns 0 once the review holds news for caller after since, checking as waited does, and 1 once the
    timeout runs out, when there is one. It reads the state repository alone, so a clone that moves meanwhile ends
    no wait; it finds the clone it runs in first, which then enters the registry where it finds its review there, as
    every command does, rule 432."""
    review.clone_found(place)
    deadline = math.inf if timeout is None else time.monotonic() + timeout
    review.load(place)
    if since is None:
        start = review.own_last(place, caller)
        since = state.version_at(place.store, start)
    else:
        start = review.check_version(place, since)

    def news() -> tuple[str | None, list[dict]]:
        head = review.head_of(place)
        found = review.news(place, start, caller, head)
        return (state.version_at(place.store, head) if found else head), found

    if waited(news, deadline):
        return 0
    print(f"no news on {place.shown} since {since}", file=sys.stderr)
    return 1


def waited(news: Callable[[], tuple[str | None, list[dict]]], deadline: float, head: Callable[[dict], str] = heading) -> bool:
    """Prints the news that news finds with the version it answers, each thread headed by head, and answers True as
    soon as there is any; answers False once the deadline, a time.monotonic(), passes. Rule 423: it asks news again
    when the signal of a change moved, which it reads every LOOK_SECONDS, every POLL_SECONDS for a ref moved by hand,
    and once more at the deadline where it slept since it last asked, so that news the signal did not tell of is never
    answered as none."""
    while True:
        # Read before the news, so that a write this value misses moved its ref after news read it.
        moved, asked = common.signalled(), time.monotonic()
        version, found = news()
        if found:
            print("\n".join([line for item in found for line in news_lines(item, head)] + [f"version: {version}"]))
            return True
        slept = False
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                if slept:
                    break
                return False
            time.sleep(min(LOOK_SECONDS, left))
            slept = True
            if time.monotonic() - asked >= POLL_SECONDS or common.signalled() != moved:
                break


def list_reviews(args: argparse.Namespace) -> int:
    """Rules 115, 117 and 118: the open reviews, and with -a the finished ones too, of the product -p names when it
    names one, as rows by id, a column that no row fills left out, then each review ref this version cannot read, in
    the order of the listing, unless -p names a product; or with -j the listing's entries those filters keep, as the
    server answers them. It reads no screen name."""
    cat = issues.catalog(state.read(), stamps=False)
    product = None if args.product is None else issues.lookup(cat, "product", args.product)
    entries = [
        entry
        for entry in review.listing(cat)["reviews"]
        if ("refused" in entry and product is None) or ("refused" not in entry and (args.all or entry["state"] == "open") and (product is None or entry["product"]["name"] == product))
    ]
    if args.json:
        print_json({"reviews": entries})
        return 0
    read = sorted((entry for entry in entries if "refused" not in entry), key=lambda entry: issues.order(entry["name"]))
    rows = [
        (entry["name"], entry["status"] or entry["state"], entry["product"]["name"], f"{entry['branch']} into {review.short_ref(entry['base'])}", (entry["projects"] or [""])[0], entry["title"])
        for entry in read
    ]
    widths = [max((len(row[i]) for row in rows), default=0) for i in range(5)]
    for row in rows:
        print("  ".join([*(cell.ljust(width) for cell, width in zip(row, widths, strict=False) if width), row[-1]]))
    for entry in entries:
        if "refused" in entry:
            print(f"{entry['name']}: {entry['refused']}")
    return 0


def migrate(map_file: str | None) -> int:
    """Rule 123: brings the reviews the clones keep into the state repository, with the products of the map file when
    one is given, prints what the migration did and, on standard error, what it refused, and exits 1 when it refused
    anything. It reads no screen name."""
    report = migrations.migrate(None if map_file is None else Path(map_file))
    for line in report.lines:
        print(line)
    for words in report.refusals:
        print(f"coduck: {words}", file=sys.stderr)
    return 1 if report.refused else 0


def server_run(args: argparse.Namespace, caller: Caller) -> int:
    if caller.names.web is None:
        raise common.Refused(f"git has neither {common.WEBUSER} nor user.name set, and the server needs a name to write as; set {common.WEBUSER} for your user in git, as the Quickstart shows")
    server.serve(args.port)
    return 0


def server_key(args: argparse.Namespace) -> int:
    print(runs.read_key(runs.key_file()))
    return 0


def remote_show(args: argparse.Namespace) -> int:
    """Rules 112 and 508: the remote of the state repository, or that it has none, or with -j its URL under remote,
    null where there is none; it reads no name."""
    found = remote.url()
    if args.json:
        print_json({"remote": found})
    else:
        print("no remote" if found is None else f"remote: {found}")
    return 0


def remote_set(args: argparse.Namespace) -> int:
    """Rule 112: sets the remote of the state repository once a test push to it went through; it reads no name."""
    print(f"the state repository pushes to {remote.set_url(args.url)}")
    return 0


def remote_remove(args: argparse.Namespace) -> int:
    """Rule 112: takes the remote of the state repository away; it reads no name."""
    remote.set_url(None)
    print("the state repository has no remote")
    return 0


def held_words(entry: dict) -> str:
    """Rule 464 of the commands: KIND on THING of a held entry, its held parts' things joined."""
    things = []
    for part in entry["parts"]:
        thing = actions.thing_of(part["ref"])
        things.append("main" if part["ref"] == actions.MAIN else "the pins" if part["ref"].startswith(actions.PINS) else part["ref"] if thing is None else f"{thing['kind']} {thing['name']}")
    return f"{entry['kind']} on {' and '.join(dict.fromkeys(things))}"


def drafts_of(shows: dict, entry: dict) -> int:
    """How many drafts a held Post all consumed: those it shows, else the ids its entry names of them."""
    if isinstance(shows.get("drafts"), list):
        return len(shows["drafts"])
    drafts = entry.get("drafts")
    return len(drafts.get("ids") or []) if isinstance(drafts, dict) else len(drafts or [])


def held_list(args: argparse.Namespace) -> int:
    """Rules 390 and 464: lists the held actions of this machine, newest first, with -j as GET /api/held gives them;
    it reads no name."""
    view = actions.held_view()
    if args.json:
        print(json.dumps(view, indent=2, ensure_ascii=False))
        return 0
    blocks = []
    for item in view["held"]:
        entry = actions.held_entry(item["id"]).entry
        lines = [f"held {item['id']}: {held_words({'kind': item['kind'], 'parts': item['parts']})}, made by {entry['by'].get('name')} at {item['at']}"]
        lines += [f"  {line}" for reason in item["reasons"] for line in reason.split("\n")]
        shows = item["shows"]
        if item["kind"] == "post":
            lines.append(f"  a Post all of {drafts_of(shows, entry)} drafts, verdict {shows.get('verdict')}")
        elif isinstance(shows.get("words"), str):
            lines.append(f"  {shows['words']}")
        blocks.append("\n".join(lines))
    found = actions.counts()
    print("\n\n".join([*blocks]) + ("\n" if blocks else "") + f"pending: {found['pending']}, held back: {found['held']}, log: {found['bytes']} bytes")
    return 0


def held_retry(args: argparse.Namespace) -> int:
    """Rules 390 and 464: tries the held action ID again, as its own writer; it reads no name."""
    entry = actions.held_entry(args.id).entry
    try:
        actions.retry(args.id)
    except actions.HeldAgain as again:
        raise common.Refused(f"{args.id} is held back again: {again}") from None
    print(f"{args.id} landed: {held_words(entry)}")
    return 0


def held_drop(args: argparse.Namespace) -> int:
    """Rules 390 and 464: drops the held action ID for good; it reads no name."""
    print(f"dropped {args.id}: {held_words(actions.drop(args.id))}")
    return 0


def backup_command(folder: Path) -> int:
    where = backed_up(folder)
    if where is None:
        print(f"nothing to back up: there is no state repository at {state.path()}")
    else:
        print(f"backed up the state repository {where} into {folder.resolve()}")
    return 0


def backed_up(folder: Path) -> Path | None:
    """Rule 412: backs up the state repository the command works on, the one NAME names or else the current one, as
    one moment's state, under the write lock for the whole run: a bundle of main, every ref under refs/coduck/ and the
    copies under refs/fetched/, the files of its folder that git does not hold, each copied whole by a new file and a
    rename, and the remote's URL. Each of those files the state repository lacks is taken out of the folder, where an
    earlier backup, of it or of another state repository, left one, so that the folder holds one state repository of
    one moment. Answers the state repository, None where there is none, and then writes nothing."""
    where = state.repository()
    if where is None:
        return None
    folder = folder.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    home = common.repository_dir()
    with actions.locked():
        refs = [ref for ref in (actions.MAIN, *sorted(git.listing(where, ["refs/coduck/", actions.FETCHED]))) if ref == actions.MAIN or ref.startswith(("refs/coduck/", actions.FETCHED))]
        git.bundle(where, folder / "state.bundle", refs)
        actions.copied_to(folder / actions.FILE)
        if not actions.path().is_file():
            (folder / actions.FILE).unlink(missing_ok=True)
        for file in ("clones.json", "letter"):
            if (home / file).is_file():
                copied(home / file, folder / file)
            else:
                (folder / file).unlink(missing_ok=True)
        # A backup of a version before 1.5.0 copied the pins file, whose pins this one holds in the bundle.
        (folder / "pins.json").unlink(missing_ok=True)
        if (home / "drafts").is_dir():
            kept = folder / ".drafts.new"
            shutil.rmtree(kept, ignore_errors=True)
            shutil.copytree(home / "drafts", kept)
            shutil.rmtree(folder / "drafts", ignore_errors=True)
            os.replace(kept, folder / "drafts")
        else:
            shutil.rmtree(folder / "drafts", ignore_errors=True)
        url = git.own_config(where, remote.KEY)
        (folder / ".remote.new").write_text("" if url is None else f"{url}\n", encoding="utf-8")
        os.replace(folder / ".remote.new", folder / "remote")
    return where


def copied(source: Path, target: Path) -> None:
    new = target.with_name(f".{target.name}.new")
    shutil.copyfile(source, new)
    os.replace(new, target)


def state_repositories(args: argparse.Namespace) -> int:
    """Rules 407 and 508, and rule 466 of the commands: a line for each state repository of this machine, default
    first and the others by name, the current one marked, with its remote and its ids; or with -j the name of the
    current one and each repository's name, the URL of its remote, null where there is none, and its ids in the
    words of its line. It reads no screen name."""
    try:
        was = common.current()
    except common.Refused:
        was = None
    rows = [(each, *repository_line(each)) for each in common.repositories()]
    if args.json:
        print_json({"current": was, "repositories": [{"name": name, "remote": url, "ids": ids} for name, url, _, ids in rows]})
    else:
        columns([(f"{'*' if name == was else ' '} {name}", shown, ids) for name, _, shown, ids in rows])
    return 0


def state_folder(args: argparse.Namespace) -> int:
    """Rule 405: the state folder of this machine, and what put it there, so that a script, as deploy/backup.sh, and a
    person find it as every command does. It reads no screen name."""
    folder = common.state_dir()
    if args.json:
        table = common.tool_config().get("state")
        source = "env" if os.environ.get(common.STATE_HOME) else "config" if isinstance(table, dict) and "folder" in table else "default"
        print_json({"folder": str(folder), "from": source})
    else:
        print(folder)
    return 0


def switch_command(name: str) -> int:
    """Rules 407, 409 and 410: makes the state repository NAME current, by a new file and a rename of current, and
    says what a server started before serves. It reads no screen name."""
    try:
        was = common.current()
    except common.Refused:
        was = None
    if not common.is_repository(name):
        raise common.Refused(common.no_repository(name))
    if name == was:
        print(f"the current state repository is {name} already")
        return 0
    common.make_current(name)
    print(f"the current state repository is {name}")
    if was is not None:
        print(f"a server started before serves {was} until it is started again")
    return 0


def repository_line(name: str) -> tuple[str | None, str, str]:
    """Rule 466 of the commands: the remote's URL of the state repository NAME, without its credentials, or None;
    that URL as its line says it, or no remote; and its ids as its letter reads, rule 403."""
    folder = common.repository_dir(name)
    store = folder / "state.git"
    try:
        url = git.own_config(store, remote.KEY) if os.path.lexists(store) else None
    except git.GitError as error:
        url, shown = None, f"no remote read: {error}"
    else:
        url = None if url is None else issues.without_secrets(url)
        shown = "no remote" if url is None else url
    try:
        found = common.letter_of(folder)
    except common.Refused as refusal:
        return url, shown, str(refusal)
    if found.letter is None:
        return url, shown, f"letter pending: run coduck state join {name} {url or 'URL'} again"
    return url, shown, f"instance {found.letter}" if found.letter else "ids of digits"


def join_command(name: str, url: str) -> int:
    """Rules 401 and 408, and rule 465 of the commands: makes the state repository NAME on this machine from the
    remote at URL, makes it current and takes its letter, or finishes a join that stopped, and, where it made another
    state repository current than the one that was, says that a server started before serves that one. It reads no
    screen name, and names the URL without its credentials."""
    letter, was = remote.join(name, url)
    print(f"joined {name} from {issues.without_secrets(url)} as instance {letter}; it is the current state repository now")
    if was is not None:
        print(f"a server started before serves {was} until it is started again")
    return 0


def thing_comment(kind: str, args: argparse.Namespace) -> int:
    """Rule 353: starts a thread on the issue or the project, on the whole thing or with -l on lines of its file, and
    prints its id. The names it writes under are read in the state repository; the writer's name first, then the
    thing, named in full, by its id or by its words."""
    by = comment_writer(args)
    cat = issues.catalog(state.read(), stamps=False)
    name = issues.lookup(cat, kind, args.name)
    at = {} if args.lines is None else {"anchor": {"startLine": args.lines[0], "endLine": args.lines[1], "blob": comments.text_blob(cat, issues.found_thing(cat, kind, name))}}
    made = comments.act(by, kind, name, comments.action_of({"kind": "thread", "body": read_text(args.file)} | at), cat)
    print(f"thread {made['thread']} on {kind} {name}" + ("" if args.lines is None else f", {lines_words(*args.lines)}"))
    return 0


def thing_reply(kind: str, args: argparse.Namespace) -> int:
    by = comment_writer(args)
    cat = issues.catalog(state.read(), stamps=False)
    name = issues.lookup(cat, kind, args.name)
    comments.act(by, kind, name, comments.action_of({"kind": "reply", "thread": args.thread, "body": read_text(args.file)}), cat)
    print(f"reply in thread {args.thread} of {kind} {name}")
    return 0


# The state a thread is in after each action that marks it.
MARKED = {"resolve": "resolved", "reopen": "open"}


def thing_mark(kind: str, action: str, args: argparse.Namespace) -> int:
    """Resolves or reopens a thread on the issue or the project, by the action of comments the verb is."""
    by = comment_writer(args)
    cat = issues.catalog(state.read(), stamps=False)
    name = issues.lookup(cat, kind, args.name)
    comments.act(by, kind, name, comments.action_of({"kind": action, "thread": args.thread}), cat)
    print(f"thread {args.thread} of {kind} {name}: {MARKED[action]}")
    return 0


def thing_show(kind: str, args: argparse.Namespace) -> int:
    """Rules 504 and 513: the issue or the project, or with -u the threads on it that wait on the caller, whose name
    alone this reads, as comments shows them."""
    if args.unanswered:
        return comments_shown(kind, args, state.writer(args.caller).name)
    return state_show(kind, args)


def thing_comments(kind: str, args: argparse.Namespace) -> int:
    """Rule 504: the threads on the issue or the project; it reads no name."""
    return comments_shown(kind, args, None)


def comments_shown(kind: str, args: argparse.Namespace, caller: str | None) -> int:
    """The threads on the thing, those that wait on the caller where one is given, or the server's view with -j, and
    the version of the comments last."""
    cat = issues.catalog(state.read(), stamps=False)
    name = issues.lookup(cat, kind, args.name)
    view = comments.view(kind, name, cat)
    answered = set() if caller is None or view["version"] is None else review.answered(state.path(), comments.ref(kind, name), view["version"], view["threads"], caller)
    shown = view if caller is None else view | {"threads": waiting_threads(view["threads"], caller, answered, comments.logged)}
    if args.json:
        print_json(shown)
        return 0
    threads = [line for thread in shown["threads"] for line in thread_lines(thread, comment_heading(kind))]
    print("\n".join([f"{kind} {name}: {cat.things[kind][name].title}", *threads, f"version: {view['version'] or 'none'}"]))
    return 0


def thing_wait(kind: str, args: argparse.Namespace) -> int:
    """Rule 513: waits for news on the comments of the thing for the caller, whose name it reads first."""
    deadline = math.inf if args.timeout is None else time.monotonic() + args.timeout
    caller = state.writer(args.caller).name
    cat = issues.catalog(state.read(), stamps=False)
    return comment_wait(kind, issues.lookup(cat, kind, args.name), caller, args.since, deadline)


def comment_writer(args: argparse.Namespace) -> common.Writer:
    """The writer of a comment: the caller on the agent's side, or with -w the reviewer through the caller, by the
    names of the settings."""
    names = state.names()
    return writer_of(names, common.caller_name(names, args.caller), getattr(args, "for_reviewer", False))


def comment_wait(kind: str, name: str, caller: str, since: str | None, deadline: float) -> int:
    """Returns 0 once the comments on the thing hold news for caller after since, or else after the caller's own last
    write, or from the first comment when the caller made none, checking as waited does; 1 once the deadline
    passes."""
    if since is None:
        start = comments.own_last(kind, name, caller)
        since = None if start is None else state.version_at(state.path(), start)
    else:
        start = comments.check_version(kind, name, since)
    if waited(lambda: comments.news(kind, name, start, caller), deadline, comment_heading(kind)):
        return 0
    print(f"no news on {kind} {name}" + ("" if since is None else f" since {since}"), file=sys.stderr)
    return 1


def counted(number: int, word: str) -> str:
    return f"{number} {word}" if number == 1 else f"{number} {word}s"


def print_json(data: object) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def problems(json_wanted: bool) -> int:
    """Rule 93: every problem of the state repository, or how much it holds when there is none; exits 1 when there is
    one."""
    cat = issues.catalog(state.read(), stamps=False)
    found = [*cat.problems, *issues.log_problems()]
    if json_wanted:
        print_json(issues.problems_view(cat))
    elif found:
        print("\n".join(problem.shown() for problem in found))
    else:
        things = [counted(len(cat.things[kind]), kind) for kind in ("product", "project", "issue")]
        print(f"no problems in {things[0]}, {things[1]} and {things[2]}")
    return 1 if found else 0


def columns(rows: list[tuple[str, ...]]) -> None:
    """Prints rows as list_reviews does: every column but the last padded to its widest cell, two spaces between."""
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]) - 1)] if rows else []
    for row in rows:
        print("  ".join([*(cell.ljust(width) for cell, width in zip(row, widths, strict=False)), row[-1]]))


def state_words(row: dict) -> str:
    if row.get("unreadable"):
        return "cannot be read"
    return row["state"] + (", blocked" if row.get("blocked") else "")


def product_name(row: dict) -> str:
    return row["product"]["name"] if row["product"] and row["product"]["title"] is not None else "no product"


def kept(kind: str, row: dict, args: argparse.Namespace, products: set[str], states: list[str]) -> bool:
    """Rule 95: whether a row is listed: of a product -p names, in a state -s names or else open or unreadable unless
    -a lists them all, and with every label -l names."""
    if products and (row["product"] is None or row["product"]["name"] not in products):
        return False
    if states:
        if row["state"] not in states:
            return False
    elif not getattr(args, "all", False) and not row["unreadable"] and row["state"] not in (issues.OPEN if kind == "issue" else ("open",)):
        return False
    return all(label in row["labels"] for label in getattr(args, "labels", None) or ())


def state_list(kind: str, args: argparse.Namespace, inbox: bool = False) -> int:
    """Rule 95: the rows of a kind that the filters keep, in the listing's order, as columns or as the server's JSON;
    of the inbox, the issues in the state inbox alone."""
    cat = issues.catalog(state.read())
    products = {issues.lookup(cat, "product", given) for given in getattr(args, "products", None) or ()}
    states = ["inbox"] if inbox else [issues.state_value("issue", given) for given in getattr(args, "states", None) or ()]
    found = issues.listing(kind, cat)
    plural = issues.FOLDERS[kind]
    rows = found[plural] if kind == "product" else [row for row in found[plural] if kept(kind, row, args, products, states)]
    if args.json:
        print_json({"version": found["version"], plural: rows})
    elif kind == "issue":
        columns([(row["name"], "unreadable" if row["unreadable"] else state_words(row), product_name(row), row["title"]) for row in rows])
    elif kind == "project":
        columns([(row["name"], "unreadable" if row["unreadable"] else row["state"], product_name(row), opened_and_closed(row["counts"]), row["title"]) for row in rows])
    else:
        columns([(row["name"], row["origin"] or "no origin", row["title"]) for row in rows])
    return 0


def opened_and_closed(counts: dict[str, int]) -> str:
    opened = sum(counts[state] for state in issues.OPEN)
    return f"{opened} open, {counts['complete'] + counts['cancelled']} closed"


def problem_text(problem: dict) -> str:
    return f"{problem['path']}: {problem['words']}" if problem["line"] is None else f"{problem['path']}:{problem['line']}: {problem['words']}"


def board_lines(rows: list[dict]) -> list[str]:
    """Rule 94: a board as show prints it, one row a line, each level of children two spaces deeper."""
    out = []
    work = [(row, 1) for row in reversed(rows)]
    while work:
        row, depth = work.pop()
        pad = "  " * depth
        if row["missing"]:
            out.append(f"{pad}{row['name']}  not found")
            continue
        mark = " (loop)" if row["loop"] else " (shown above)" if row["repeat"] else ""
        out.append(f"{pad}{row['name']}  {state_words(row)}  {row['title']}{mark}")
        work += [(child, depth + 1) for child in reversed(row["children"])]
    return out


def field_text(field: dict) -> str:
    return field["value"] if "value" in field else ", ".join(field["items"])


def product_line(view: dict) -> str:
    if view["product"] is not None and view["product"]["title"] is not None:
        return f"product: {view['product']['name']} ({view['product']['title']})"
    named = next((field_text(field) for field in view["fields"] if field["key"] == "product"), None)
    return f"product: none, {named} names no product" if named else "product: none"


def label_use(use: dict) -> str:
    said = [counted(use[key], word) for key, word in (("issues", "issue"), ("projects", "project")) if use[key]]
    return f"{use['label']} ({', '.join([*said, *([] if use['offered'] else ['not offered'])])})"


def issue_lines(view: dict) -> list[str]:
    lines = [product_line(view), f"state: {state_words(view)}"]
    if view["labels"]:
        lines.append(f"labels: {', '.join(view['labels'])}")
    if "assignees" in view:
        lines.append(f"assignees: {', '.join(view['assignees'])}")
    if "milestone" in view:
        lines.append(f"milestone: {view['milestone']}")
    holders = [f"project {p['name']} ({p['title']})" for p in view["partOf"]["projects"]] + [f"issue {p['name']} ({p['title']})" for p in view["partOf"]["issues"]]
    if holders:
        lines.append(f"part of: {', '.join(holders)}")
    if view["board"]:
        lines += ["children:", *board_lines(view["board"])]
    if view["blockedBy"]:
        lines.append("blocked by:")
        for blocker in view["blockedBy"]:
            lines.append(f"  {blocker['name']}  not found" if blocker["missing"] else f"  {blocker['name']}  {state_words(blocker)}  {blocker['title']}")
    if view["blocks"]:
        lines.append(f"blocks: {', '.join(view['blocks'])}")
    if view["pullRequests"]:
        lines.append(f"pull requests: {', '.join(view['pullRequests'])}")
    if "twin" in view:
        lines.append(f"twin: {view['twin']}")
    return lines


def project_lines(view: dict) -> list[str]:
    lines = [product_line(view), f"state: {view['state']}"]
    if view["labels"]:
        lines.append(f"labels: {', '.join(view['labels'])}")
    if view["board"]:
        lines += ["board:", *board_lines(view["board"])]
    return lines


def product_lines(view: dict) -> list[str]:
    lines = []
    if view["origin"]:
        lines.append(f"origin: {view['origin']}")
    if view["labels"]:
        lines.append(f"labels offered: {', '.join(view['labels'])}")
    if view["labelsInUse"]:
        lines.append(f"labels in use: {', '.join(label_use(use) for use in view['labelsInUse'])}")
    return [*lines, *(f"{kind}: {view[kind]['open']} open, {view[kind]['closed']} closed" for kind in ("issues", "projects"))]


def thing_lines(kind: str, view: dict) -> list[str]:
    """Rules 95 and 121: what show prints of a thing above its version: the title line, then for one that cannot be
    read its problems and its file as it is, and for any other the lines of its kind, its reviews, each with its state
    or not here, the fields that kind gives no meaning, who created and changed it, its problems, and its text. A line
    without a value is left out."""
    head = f"{kind} {view['name']}: {view['title']}"
    problems = [f"  {problem_text(problem)}" for problem in view["problems"]]
    if view["unreadable"]:
        return [head, "cannot be read:", *problems, *(["", *indented(view["raw"], "  ")] if view["raw"] else [])]
    lines = [head, *{"issue": issue_lines, "project": project_lines, "product": product_lines}[kind](view)]
    if view.get("reviews"):
        lines.append("reviews: " + ", ".join(f"{found['name']} ({found['state'] if found['here'] else 'not here'})" for found in view["reviews"]))
    other = [field for field in view["fields"] if field["key"] not in issues.KNOWN[kind]]
    if other:
        lines += ["other fields:", *(f"  {field['key']}: {field_text(field)}".rstrip(" ") for field in other)]
    for key in ("created", "changed"):
        if view[key] is not None:
            lines.append(f"{key} by {view[key]['by']} at {view[key]['at']}")
    if problems:
        lines += ["problems:", *problems]
    if view["text"]:
        lines += ["", *indented(view["text"], "  ")]
    return lines


def state_show(kind: str, args: argparse.Namespace) -> int:
    """Rule 95: one thing, named in full, by its id or by its words, as lines or as the server's JSON."""
    cat = issues.catalog(state.read())
    found = issues.one(kind, issues.lookup(cat, kind, args.name), cat)
    if args.json:
        try:
            shown = json.dumps(found, indent=2, ensure_ascii=False)
        except RecursionError:
            name = found[kind]["name"]
            raise common.Refused(f"the board of {kind} {name} nests deeper than the command prints as JSON; the server may answer it at /api/{issues.FOLDERS[kind]}/{name}") from None
        print(shown)
        return 0
    print("\n".join([*thing_lines(kind, found[kind]), "", f"version: {found['version']}"]))
    return 0


def fitted(change: Callable[..., int]) -> Callable[..., int]:
    """Rule 95: a change of a thing whose text or title the model refuses, said in the model's words and then how to
    give it right on the command line."""

    @wraps(change)
    def said(*given: object) -> int:
        try:
            return change(*given)
        except issues.Unfit as unfit:
            raise common.Malformed(f"{unfit}{ENDINGS[unfit.case].format(source=unfit.source)}") from None

    return said


@fitted
def thing_new(kind: str, args: argparse.Namespace) -> int:
    return state_new(kind, state.writer(args.caller), args)


def changing(kind: str, args: argparse.Namespace) -> tuple[common.Writer, issues.Catalog, str]:
    """Rule 95: what a change of a thing reads first: the writer's name, then the catalog of main as it is before the
    change, and the thing in it, named in full, by its id or by its words, which the change checks again as it
    writes."""
    by = state.writer(args.caller)
    cat = issues.catalog(state.read(), stamps=False)
    return by, cat, issues.lookup(cat, kind, args.name)


@fitted
def thing_text(kind: str, args: argparse.Namespace) -> int:
    by, _, name = changing(kind, args)
    issues.set_text(by, kind, name, read_as_it_is(args.file), source_of(args.file))
    print(f"{kind} {name} has a new text")
    return 0


@fitted
def thing_set(kind: str, args: argparse.Namespace) -> int:
    by, cat, name = changing(kind, args)
    value = " ".join(args.value)
    if args.field == "product":
        value = issues.lookup(cat, "product", value)
    return said_value(kind, name, args.field, issues.set_value(by, kind, name, args.field, value))


@fitted
def thing_unset(kind: str, args: argparse.Namespace) -> int:
    by, _, name = changing(kind, args)
    return said_value(kind, name, args.field, issues.set_value(by, kind, name, args.field, None))


def said_value(kind: str, name: str, field: str, made: dict) -> int:
    print(f"{field} of {kind} {name}: {'none' if made['value'] is None else made['value']}")
    return 0


def items_of(kind: str, args: argparse.Namespace, cat: issues.Catalog, name: str) -> Callable[..., str]:
    """Rule 95: how an item of the list a change names is named: as the list holds it, or a short form of the name of
    what the field names."""
    target = issues.REFERENCES[kind].get(args.field)
    held = cat.things[kind][name].items(args.field)

    def item(given: str, as_written: bool = True) -> str:
        if target is None or (as_written and given in held):
            return given
        return issues.lookup(cat, target, given)

    return item


def before_of(args: argparse.Namespace, item: Callable[..., str]) -> str | None:
    return None if getattr(args, "before", None) is None else item(args.before)


@fitted
def thing_add(kind: str, args: argparse.Namespace) -> int:
    by, cat, name = changing(kind, args)
    item = items_of(kind, args, cat, name)
    before = before_of(args, item)
    return said_items(kind, name, args.field, issues.add_items(by, kind, name, args.field, [item(given, False) for given in args.items], before))


@fitted
def thing_remove(kind: str, args: argparse.Namespace) -> int:
    by, cat, name = changing(kind, args)
    item = items_of(kind, args, cat, name)
    return said_items(kind, name, args.field, issues.remove_items(by, kind, name, args.field, [item(given) for given in args.items]))


@fitted
def thing_move(kind: str, args: argparse.Namespace) -> int:
    by, cat, name = changing(kind, args)
    item = items_of(kind, args, cat, name)
    before = before_of(args, item)
    return said_items(kind, name, args.field, issues.move_item(by, kind, name, args.field, item(args.item), before))


def said_items(kind: str, name: str, field: str, made: dict) -> int:
    print(f"{field} of {kind} {name}: {', '.join(made['items']) or 'none'}")
    return 0


def new_usage(args: argparse.Namespace) -> None:
    if args.title is None and args.file is None:
        args.parser.error("give the title with -t, or a FILE whose first heading of level one is the title")


def before_usage(args: argparse.Namespace) -> None:
    if args.before is not None and args.field not in issues.ORDERED:
        args.parser.error(ORDERED_ONLY)


def comment_usage(args: argparse.Namespace) -> None:
    if len(args.rest) > 2 or (len(args.rest) == 2 and args.rest[0] != "old"):
        args.parser.error("give the message FILE, after the word old for the merge base")


def source_of(file: str) -> str:
    return "standard input" if file == "-" else file


def state_new(kind: str, by: common.Writer, args: argparse.Namespace) -> int:
    """Rules 91 and 95: a new product, project or issue, its title from -t or from FILE's first heading, its product,
    projects and parents named by their short forms."""
    text = "" if args.file is None else read_as_it_is(args.file)
    source = issues.DEFAULT_SOURCE if args.file is None else source_of(args.file)
    labels = args.labels or ()
    if kind == "product":
        made = issues.create_product(by, args.title, text, args.origin, labels, source)
        print(f"created product {made['name']}")
        return 0
    cat = issues.catalog(state.read(), stamps=False)
    if kind == "project":
        made = issues.create_project(by, issues.lookup(cat, "product", args.product), args.title, text, labels, source)
        print(f"created project {made['name']}, open")
        return 0
    product = None if args.product is None else issues.lookup(cat, "product", args.product)
    projects = issues.unique(issues.lookup(cat, "project", given) for given in args.projects or ())
    parents = issues.unique(issues.lookup(cat, "issue", given) for given in args.parents or ())
    made = issues.create_issue(by, args.title, text, product, args.state, labels, projects, parents, source)
    print(f"created issue {made['name']}, {made['state']}" + "".join(f", in project {p}" for p in projects) + "".join(f", a part of issue {p}" for p in parents))
    return 0


def state_switch(args: argparse.Namespace) -> int:
    return switch_command(args.name)


def state_join(args: argparse.Namespace) -> int:
    return join_command(args.name, args.url)


def state_backup(args: argparse.Namespace) -> int:
    return backup_command(Path(args.folder))


def state_migrate(args: argparse.Namespace) -> int:
    return migrate(args.map)


def state_problems(args: argparse.Namespace) -> int:
    return problems(args.json)


def worktree_command(args: argparse.Namespace, caller: Caller) -> int:
    """Rules 442 to 449: git worktree add with the arguments after add, as given, and the review of the new
    worktree's branch, under the name the command writes as."""
    return wrappers.worktree_add(args.passed, caller.writer, args.product, args.base, args.labels or (), args.projects or (), args.parents or ())


def gh_checkout_command(args: argparse.Namespace, caller: Caller) -> int:
    """Rules 450 to 455 and 525: gh pr checkout with the arguments after CoDuck's options, as given, and the review of
    its branch."""
    return gh.pr_checkout(args.passed, caller.writer, args.product, args.labels or (), args.projects or (), args.parents or ())


def gh_link_usage(args: argparse.Namespace) -> None:
    """Rule 527: the first value that cannot make the address, refused before anything is read."""
    try:
        gh.link_values(args.repository, args.base, args.head, args.title, args.labels or ())
    except gh.Misused as error:
        args.parser.error(str(error))


def gh_link_command(args: argparse.Namespace) -> int:
    """Rule 527: the address, with the description read in the folder the command runs in, the one -C names, a FILE
    that cannot be read or holds only blanks being a usage error too."""
    try:
        body = gh.description(args.file)
    except gh.Misused as error:
        args.parser.error(str(error))
    print(gh.pr_link(args.repository, args.base, args.head, args.title, args.labels or (), body))
    return 0


def gh_watch_usage(args: argparse.Namespace) -> None:
    try:
        gh.head_of(args.head)
    except gh.Misused as error:
        args.parser.error(str(error))


def gh_watch_command(args: argparse.Namespace) -> int:
    return gh.watched(args.repository, args.head, args.state, args.timeout)


def herdr_watch_command(args: argparse.Namespace) -> int:
    return herdr.marks_watch(args.port)


def herdr_once_command(args: argparse.Namespace) -> int:
    return herdr.marks_once(args.port)


def herdr_line_command(args: argparse.Namespace) -> int:
    sys.stdout.write(herdr.marks_line(args.name, args.columns, args.used))
    return 0


def herdr_discuss_command(args: argparse.Namespace, caller: Caller) -> int:
    """Rules 539 to 543: the discussion of a thread, which reads the review as review show does, the caller's name
    among what it reads."""
    return herdr.open_discussion(args.address, args.kind)


def clone_command(args: argparse.Namespace, caller: Caller) -> int:
    """Rule 446: git clone of URL into DIR, and the new clone in the registry."""
    return wrappers.clone(args.url, args.folder, caller.writer, args.product, args.title)


def passed_usage(args: argparse.Namespace) -> None:
    """Rule 442: worktree without its word, refused before anything is read."""
    passes: Passing = args.command.passes
    if args.passed is None:
        args.parser.error(f"{args.parser.prog} takes {passes.word}, then the arguments of {passes.program}")


def clone_usage(args: argparse.Namespace) -> None:
    if args.product is not None and args.title is not None:
        args.parser.error("-p names a product that exists and -t the title of one to make: give one of them")


def link_command(args: argparse.Namespace) -> int:
    print(links.address(Path.cwd(), args.where, args.at, args.remote))
    return 0


def skill_command(args: argparse.Namespace) -> int:
    sys.stdout.buffer.write(SKILL.read_bytes())
    return 0


def pages() -> dict[str, Path]:
    """Rule 521: the pages of the documentation the package holds, by name, index first and the others by name."""
    found = {path.name.removesuffix(".md"): path for path in DOCS.glob("*.md")}
    return {name: found[name] for name in sorted(found, key=lambda name: (name != "index", name))}


def title_of(text: str) -> str:
    """Rule 521: a page's title, the text of its first line after its #."""
    return text.split("\n", 1)[0].removeprefix("#").strip()


def docs_command(args: argparse.Namespace) -> int:
    """Rules 521 and 522: the list of the pages, or the page PAGE names, by its name or by its file's name, byte for
    byte; a PAGE that names none of them is refused, and no path is ever made of it, so no file outside the folder is
    read."""
    held = pages()
    if args.page is None:
        listed: list[tuple[str, ...]] = [(name, title_of(path.read_text(encoding="utf-8"))) for name, path in held.items()]
        if args.json:
            print_json([{"name": name, "title": title} for name, title in listed])
        else:
            columns(listed)
        return 0
    name = args.page.removesuffix(".md")
    if name not in held:
        raise common.Refused(f"there is no page {args.page}; coduck docs lists them")
    data = held[name].read_bytes()
    if args.json:
        text = data.decode("utf-8")
        print_json({"name": name, "title": title_of(text), "text": text})
    else:
        sys.stdout.buffer.write(data)
    return 0


def installed() -> str:
    """The version of CoDuck that is installed, refused where it runs from its source and not from a package."""
    try:
        return metadata.version("coduck")
    except metadata.PackageNotFoundError:
        raise common.Refused("CoDuck runs from its source here, not from an installed package, so it has no version to print") from None


def version_command(args: argparse.Namespace) -> int:
    print(f"coduck {installed()}")
    return 0


def upgrade_command(args: argparse.Namespace) -> int:
    """Rules 560 to 572: the upgrade, which backs up as state backup does; a VERSION the driver cannot take is a
    usage error."""
    parser: argparse.ArgumentParser = args.parser
    try:
        return upgrade.upgrade(args.port, args.version, backed_up)
    except upgrade.Misused as error:
        parser.error(str(error))


VERSION = re.compile(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}")
SECTION = re.compile(rf"## ({VERSION.pattern}), ([0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}})")


def version_of(value: str) -> tuple[int, ...]:
    """Rule 512: a version as -s of changes takes it, X.Y.Z, as numbers to compare."""
    if VERSION.fullmatch(value) is None:
        raise argparse.ArgumentTypeError(f"not a version X.Y.Z: {value}")
    return tuple(map(int, value.split(".")))


@dataclass(frozen=True)
class Section:
    """A section of the changelog: its version, its date and the text below its heading."""

    version: str
    date: str
    text: str


def sections() -> list[Section]:
    """Rule 512: the sections of the changelog that ships with the package, in the order it holds them, each a heading
    of level two with its version and its date and the text below it up to the next such heading."""
    found: list[tuple[str, str, list[str]]] = []
    for line in CHANGELOG.read_text(encoding="utf-8").splitlines():
        heading = SECTION.fullmatch(line)
        if heading is not None:
            found.append((heading[1], heading[2], []))
        elif found:
            found[-1][2].append(line)
    return [Section(version, date, "\n".join(lines).strip("\n")) for version, date, lines in found]


def changes_command(args: argparse.Namespace) -> int:
    """Rule 512: the section of the version installed, or with -s every section newer than VERSION, newest first,
    and where VERSION is older than every section, all of them and the version the changelog starts at; with -j a
    list of each section's version, date and text."""
    every = sections()
    if args.since is None:
        version = installed()
        chosen = [section for section in every if section.version == version]
        if not chosen:
            raise common.Refused(f"the changelog holds no section of {version}, the version installed")
    else:
        chosen = sorted((section for section in every if version_of(section.version) > args.since), key=lambda section: version_of(section.version), reverse=True)
    first = min(every, key=lambda section: version_of(section.version), default=None)
    before = args.since is not None and first is not None and args.since < version_of(first.version)
    if args.json:
        print_json([{"version": section.version, "date": section.date, "text": section.text} for section in chosen])
        return 0
    shown = [f"## {section.version}, {section.date}\n\n{section.text}" for section in chosen]
    if before and first is not None:
        shown.append(f"the changelog starts at {first.version}")
    if shown:
        print("\n\n".join(shown))
    return 0


# Rule 509: a word more alike than this to a command or a verb of its place, by difflib's ratio, is answered with its
# name. At 0.8 itself review open would be sent to reopen, and view, close and start to review, clone and state.
NEAR = 0.8


def after(words: tuple[str, ...]) -> list[str]:
    """The words that may follow words: the commands of the top level after none, and else the verbs of the group
    that words names, in the order of the help."""
    if not words:
        return [word for _, top in SECTIONS for word in top]
    return list(dict.fromkeys(command.words[len(words)] for command in COMMANDS if command.words[: len(words)] == words and len(command.words) > len(words)))


def refusal(argv: list[str]) -> str | None:
    """Rule 509: the refusal of the first word of argv that stands where a command or a verb must and is none of
    them, an option standing where a verb must among them, or None where each is one. The options of the command
    itself before its first word, with the value -C or -n gives, are argparse's to read or refuse; the walk ends at a
    command, at -h, which argparse answers, or where argv ends."""
    at = 0
    while at < len(argv) and argv[at].startswith("-"):
        if argv[at] == "-h":
            return None
        at += 2 if argv[at] in TOP_VALUED else 1
    words: tuple[str, ...] = ()
    while at < len(argv) and argv[at] != "-h":
        names = after(words)
        if argv[at] not in names:
            return refused(argv[at], words, names)
        words += (argv[at],)
        if words not in GROUPS:
            return None
        at += 1
    return None


def refused(word: str, words: tuple[str, ...], names: list[str]) -> str:
    """Rule 509: why word is refused where it stands, after words, among names, with the most alike of them where it
    is a near miss."""
    alike = {name: difflib.SequenceMatcher(None, word, name).ratio() for name in names}
    near = max(names, key=alike.__getitem__)
    meant = f", did you mean {near}?" if alike[near] > NEAR else ";"
    if not words:
        return f"coduck: {word} is no command{meant} coduck -h lists them"
    thing = " ".join(words)
    return f"coduck: {word} is no verb of {thing}{meant} coduck {thing} -h lists them"


def split_wrapped(argv: list[str]) -> tuple[list[str], list[str] | None]:
    """Rules 442 and 525: the arguments argparse reads, and those passed to git or gh as given, which never pass
    through argparse, so that git's end of options marker among them reaches git. The command's words start at the
    first argument that is neither an option of the command nor the value of -C or -n. Of a command that passes after
    a word of its own, argparse reads up to and with the first such word after the command's that is no value of one
    of CoDuck's options, and the rest is passed; where no such word follows, argparse reads them all and None is
    passed. Of one whose options follow its words, argparse reads them and the rest, from the first argument that is
    none of them and no value of one, is passed, which may be nothing. Of every other command argparse reads them all
    and None is passed."""
    at = 0
    while at < len(argv) and argv[at].startswith("-"):
        at += 2 if argv[at] in TOP_VALUED else 1
    words: tuple[str, ...] = ()
    while at < len(argv) and (*words, argv[at]) in GROUPS:
        words, at = (*words, argv[at]), at + 1
    command = ROWS.get((*words, *argv[at : at + 1]))
    passes = None if command is None else command.passes
    if passes is None:
        return argv, None
    at += 1
    while at < len(argv):
        if passes.word is None and not passes.own(argv[at]):
            return argv[:at], argv[at:]
        if argv[at] == passes.word:
            return argv[: at + 1], argv[at + 1 :]
        at += 2 if argv[at] in passes.valued else 1
    return (argv, []) if passes.word is None else (argv, None)


# Rules 510 and 551: the groups the help lists the commands of the top level in, and their order.
SECTIONS = (
    ("Things", ("review", "issue", "project", "product", "server", "state")),
    ("Starting work with git", ("worktree", "clone")),
    ("Across things", ("watch", "held", "link", "changes", "skill", "docs", "version", "upgrade")),
    ("Integrations", ("gh", "herdr")),
)
# Rule 510: the commands that hold verbs, each with its one line and what it is.
GROUPS = {
    ("review",): (
        "open, read and change the reviews of branches",
        "A review is of one branch of a clone against its base, kept in the state repository, and the reviewer reads and answers it in the page. A verb works on the review -r names, in full, by its branch, or by its branch and round, or one opened before 1.5.0 by its id or its words, and else on the open review of the branch checked out where the command runs.",
    ),
    ("review", "note"): (
        "add, change or remove a note",
        "A note is a fact about the review that nobody needs to answer, such as where its pull request is, in Markdown of at most 10000 characters. A review of any state takes notes. A note changes no state, is new for no one and wakes no waiting caller.",
    ),
    ("issue",): ("report, read and change issues", f"{KEPT} An issue is something to do or decide about a product. Name one in full (19-wait-never-returns), by its id (19) or by its words when no other issue has them."),
    ("project",): ("make, read and change projects", f"{KEPT} A project is a unit of work with a brief; it names its issues in the order of its board. Name one in full, by its id or by its words."),
    ("product",): (
        "make, read and change the products of the state repository",
        f"{KEPT} A product is a piece of software that projects and issues are about. Name a product in full (1-coduck), by its id (1) or by the words of its name (coduck) when no other product has them.",
    ),
    ("server",): (
        "run the review server and print its key",
        "The review server serves the page on 127.0.0.1, in which the reviewer reads and answers the reviews and the issues of the state repository, and pushes to and fetches from its remote. Its key lets the page run the code blocks of a review.",
    ),
    ("state",): (
        "list, switch, join, back up and check the state repositories",
        "The state repository is CoDuck's own git repository, state.git in the state folder, which holds every review, product, project and issue. A machine can hold several, one of them current, which every command works on; each can have a remote that other instances join.",
    ),
    ("state", "remote"): (
        "show, set or take away the remote of the state repository",
        "The remote of the state repository is the key remote.origin.url of its own configuration, an ordinary git remote: git's own means, as an ssh key or a credential helper, let it push there. The server pushes main, the comments refs and the review refs there within seconds of every change, never forcing, and fetches what other instances pushed there, every 10 seconds while a page is open and every 2 minutes otherwise.",
    ),
    ("held",): (
        "list, try again or drop the actions held back",
        "An action is held back when the remote of the state repository has not taken it in and it could not land on what came in. It stays in the log of actions of this machine until it is tried again and lands, or is dropped.",
    ),
    ("gh",): (
        "work with pull requests on GitHub and sync issues with it, through gh",
        "Commands that run gh, GitHub's command line program, with the credentials you gave it: the pull requests of repositories on github.com, and the GitHub sync, which keeps local issues equal to issues on GitHub. gh must be on the PATH.",
    ),
    ("gh", "pr"): (
        "check out, link and watch pull requests",
        "A pull request of a repository on github.com, checked out and read through gh, or opened by the address of GitHub's form, which needs no gh.",
    ),
    ("gh", "sync"): (
        "keep local issues equal to issues on GitHub",
        "The GitHub sync keeps a set of local issues equal to a set of issues on GitHub, in both directions, by sync configs. A sync config is a TOML file, registered under a name, that says which local issues, those of a product in CoDuck, those on the board of a project there or those in a folder of Markdown files, are synced with which issues of a repository on GitHub or of a GitHub Project, and how; it never changes once it is registered. Every request to GitHub is one that gh carries with the credentials you gave it.",
    ),
    ("herdr",): (
        "show reviews in herdr and discuss a thread in a new tab",
        "Commands that work with herdr, the terminal workspace for coding agents: the marks of each session's open reviews in herdr's sidebar and under its chat, and the discussion of one thread of a review in a new tab. herdr must be on the PATH or named by HERDR_BIN_PATH.",
    ),
    ("herdr", "marks"): (
        "show the open reviews of each session in herdr",
        "The marks of a session are its open reviews, in the slots of its pane and its workspace in herdr's sidebar and in the line under its chat.",
    ),
}
# Rule 501: every command of the tree, the verbs of a thing in the order its help lists them.
COMMANDS = (
    Command(("review", "new"), "open a review of the current branch", review_new_arguments, open_review, caller=True),
    Command(("review", "list"), "list the reviews", review_list_arguments, list_reviews, names=False),
    Command(("review", "show"), "show the description, notes, threads and pending edits", review_show_arguments, review_show, caller=True),
    Command(("review", "comments"), "show the threads", review_comments_arguments, review_comments, caller=True),
    Command(("review", "text"), "replace the description", review_text_arguments, review_text, caller=True, stores="describe"),
    Command(("review", "set"), "change the base or the product", review_set_arguments, review_set, caller=True),
    Command(("review", "add"), "add labels", partial(review_labels_arguments, False), partial(review_labels, False), caller=True),
    Command(("review", "remove"), "take labels out", partial(review_labels_arguments, True), partial(review_labels, True), caller=True),
    Command(("review", "attach"), "attach a file to the review", review_attach_arguments, review_attach),
    Command(("review", "comment"), "start a thread on lines or a file of the branch", review_comment_arguments, review_comment, caller=True, usage=comment_usage, stores="comment"),
    Command(("review", "reply"), "add a message to a thread", review_reply_arguments, review_reply, caller=True, stores="reply"),
    Command(("review", "resolve"), "resolve a thread", partial(review_mark_arguments, "Resolve"), review_mark, caller=True, stores="resolve"),
    Command(("review", "reopen"), "reopen a thread", partial(review_mark_arguments, "Reopen"), review_mark, caller=True, stores="reopen"),
    Command(("review", "wait"), "wait for news on the review", review_wait_arguments, review_wait, caller=True, loop=True),
    Command(("review", "note", "add"), "add a note", note_add_arguments, note_add, caller=True),
    Command(("review", "note", "edit"), "change a note", note_edit_arguments, note_edit, caller=True),
    Command(("review", "note", "remove"), "remove a note", note_remove_arguments, note_remove, caller=True),
    Command(("review", "pull"), "take in the pending edits", review_pull_arguments, review_pull, caller=True),
    Command(("review", "head"), "record the head of the branch", review_head_arguments, review_head, caller=True),
    Command(("review", "ready"), "say that nothing more is in flight", review_ready_arguments, review_ready, caller=True),
    Command(("review", "done"), "end the review", review_done_arguments, review_done, caller=True),
    Command(("issue", "list"), "list the open issues", partial(thing_list_arguments, "issue"), partial(state_list, "issue"), names=False),
    Command(("issue", "inbox"), "list the inbox, across products", inbox_arguments, partial(state_list, "issue", inbox=True), names=False),
    Command(("issue", "show"), "show an issue, or what waits on the caller", partial(thing_show_arguments, "issue"), partial(thing_show, "issue"), names=False),
    Command(("issue", "new"), "report or write an issue", partial(thing_new_arguments, "issue"), partial(thing_new, "issue"), usage=new_usage),
    Command(("issue", "set"), "change the title, state, product or twin", partial(thing_set_arguments, "issue"), partial(thing_set, "issue")),
    Command(("issue", "unset"), "empty the twin", partial(thing_unset_arguments, "issue"), partial(thing_unset, "issue")),
    Command(("issue", "add"), "add labels, assignees, children, blocked-by, pull-requests or reviews", partial(thing_items_arguments, "issue", False), partial(thing_add, "issue"), usage=before_usage),
    Command(("issue", "remove"), "take labels, assignees, children, blocked-by, pull-requests or reviews out", partial(thing_items_arguments, "issue", True), partial(thing_remove, "issue")),
    Command(("issue", "move"), "move a child or a review", partial(thing_move_arguments, "issue"), partial(thing_move, "issue"), usage=before_usage),
    Command(("issue", "text"), "replace the text below the title", partial(thing_text_arguments, "issue"), partial(thing_text, "issue")),
    Command(("issue", "attach"), "attach a file to an issue", partial(thing_attach_arguments, "issue"), partial(thing_attach, "issue")),
    Command(("issue", "comments"), "show the comments", partial(thing_comments_arguments, "issue"), partial(thing_comments, "issue"), names=False),
    Command(("issue", "comment"), "start a thread", partial(thing_comment_arguments, "issue"), partial(thing_comment, "issue")),
    Command(("issue", "reply"), "answer a thread", partial(thing_reply_arguments, "issue"), partial(thing_reply, "issue")),
    Command(("issue", "resolve"), "resolve a thread", partial(thing_mark_arguments, "issue", "Resolve"), partial(thing_mark, "issue", "resolve")),
    Command(("issue", "reopen"), "reopen a thread", partial(thing_mark_arguments, "issue", "Reopen"), partial(thing_mark, "issue", "reopen")),
    Command(("issue", "wait"), "wait for a comment by another name", partial(thing_wait_arguments, "issue"), partial(thing_wait, "issue"), loop=True),
    Command(("project", "list"), "list the open projects", partial(thing_list_arguments, "project"), partial(state_list, "project"), names=False),
    Command(("project", "show"), "show a project, its brief and its board, or what waits on the caller", partial(thing_show_arguments, "project"), partial(thing_show, "project"), names=False),
    Command(("project", "new"), "make a project, open", partial(thing_new_arguments, "project"), partial(thing_new, "project"), usage=new_usage),
    Command(("project", "set"), "change the title, state or product", partial(thing_set_arguments, "project"), partial(thing_set, "project")),
    Command(("project", "add"), "name issues, labels or reviews", partial(thing_items_arguments, "project", False), partial(thing_add, "project"), usage=before_usage),
    Command(("project", "remove"), "take issues, labels or reviews out", partial(thing_items_arguments, "project", True), partial(thing_remove, "project")),
    Command(("project", "move"), "move an issue on the board or a review", partial(thing_move_arguments, "project"), partial(thing_move, "project"), usage=before_usage),
    Command(("project", "text"), "replace the brief below the title", partial(thing_text_arguments, "project"), partial(thing_text, "project")),
    Command(("project", "attach"), "attach a file to a project", partial(thing_attach_arguments, "project"), partial(thing_attach, "project")),
    Command(("project", "comments"), "show the comments", partial(thing_comments_arguments, "project"), partial(thing_comments, "project"), names=False),
    Command(("project", "comment"), "start a thread", partial(thing_comment_arguments, "project"), partial(thing_comment, "project")),
    Command(("project", "reply"), "answer a thread", partial(thing_reply_arguments, "project"), partial(thing_reply, "project")),
    Command(("project", "resolve"), "resolve a thread", partial(thing_mark_arguments, "project", "Resolve"), partial(thing_mark, "project", "resolve")),
    Command(("project", "reopen"), "reopen a thread", partial(thing_mark_arguments, "project", "Reopen"), partial(thing_mark, "project", "reopen")),
    Command(("project", "wait"), "wait for a comment by another name", partial(thing_wait_arguments, "project"), partial(thing_wait, "project"), loop=True),
    Command(("product", "list"), "list the products", partial(thing_list_arguments, "product"), partial(state_list, "product"), names=False),
    Command(("product", "show"), "show a product, its labels and its text", partial(thing_show_arguments, "product"), partial(state_show, "product"), names=False),
    Command(("product", "new"), "make a product", partial(thing_new_arguments, "product"), partial(thing_new, "product"), usage=new_usage),
    Command(("product", "set"), "change the title or the origin", partial(thing_set_arguments, "product"), partial(thing_set, "product")),
    Command(("product", "unset"), "drop the origin", partial(thing_unset_arguments, "product"), partial(thing_unset, "product")),
    Command(("product", "add"), "offer labels", partial(thing_items_arguments, "product", False), partial(thing_add, "product")),
    Command(("product", "remove"), "stop offering labels", partial(thing_items_arguments, "product", True), partial(thing_remove, "product")),
    Command(("product", "text"), "replace the text below the title", partial(thing_text_arguments, "product"), partial(thing_text, "product")),
    Command(("product", "attach"), "attach a file to a product", partial(thing_attach_arguments, "product"), partial(thing_attach, "product")),
    Command(("product", "register"), "put this clone in the registry of a product", product_register_arguments, product_register, caller=True),
    Command(("product", "unregister"), "take this clone out of the registry", product_unregister_arguments, product_unregister, caller=True),
    Command(("server", "run"), "run the review server", server_run_arguments, server_run, caller=True, loop=True),
    Command(("server", "key"), "print the key that running code needs", server_key_arguments, server_key, names=False),
    Command(("state", "list"), "list the state repositories on this machine", state_list_arguments, state_repositories, names=False),
    Command(("state", "folder"), "print the state folder of this machine", state_folder_arguments, state_folder, names=False),
    Command(("state", "switch"), "change the current state repository", state_switch_arguments, state_switch, names=False),
    # A join writes nothing of the state repository that is current as it starts, its recovery among them.
    Command(("state", "join"), "join a state repository from its remote", state_join_arguments, state_join, names=False, loop=True, recovers=False),
    Command(("state", "remote", "show"), "show the remote", remote_show_arguments, remote_show, names=False),
    Command(("state", "remote", "set"), "set the remote", remote_set_arguments, remote_set, names=False),
    Command(("state", "remote", "remove"), "take the remote away", remote_remove_arguments, remote_remove, names=False),
    Command(("state", "backup"), "back up a state repository into a folder", state_backup_arguments, state_backup, names=False, chooses="name"),
    Command(("state", "migrate"), "bring the reviews of the clones into the state repository", state_migrate_arguments, state_migrate, names=False, loop=True),
    Command(("state", "problems"), "list what does not fit in the state repository", state_problems_arguments, state_problems, names=False),
    Command(
        ("worktree",),
        "make a worktree with git and open a review of its branch",
        worktree_arguments,
        worktree_command,
        caller=True,
        usage=passed_usage,
        passes=Passing("add", "git worktree add", ("-b", "-p", "-l", "-i", "-c")),
    ),
    Command(("clone",), "clone a repository with git and put the clone in the registry", clone_arguments, clone_command, caller=True, usage=clone_usage),
    Command(("watch",), "print each change of issues, projects and reviews", watch_arguments, watch_command, caller=True, loop=True),
    Command(("held", "list"), "list the actions held back", held_list_arguments, held_list, names=False),
    Command(("held", "retry"), "try a held action again", held_retry_arguments, held_retry, names=False),
    Command(("held", "drop"), "drop a held action for good", held_drop_arguments, held_drop, names=False),
    Command(("link",), "print the address on github.com of a file", link_arguments, link_command, names=False),
    Command(("changes",), "print what changed in this version, or since another", changes_arguments, changes_command, names=False),
    Command(("skill",), "print the skill for agents", skill_arguments, skill_command, names=False),
    Command(("docs",), "print a page of the documentation, or list the pages", docs_arguments, docs_command, names=False, recovers=False),
    Command(("version",), "print the version", version_arguments, version_command, names=False),
    Command(("upgrade",), "upgrade CoDuck on this machine to this version", upgrade_arguments, upgrade_command, names=False, loop=True, recovers=False),
    # Rules 547 to 551: the integrations. A command that reads no state repository runs no recovery of its log, so
    # that one a status line runs at each refresh never takes the log's lock.
    Command(
        ("gh", "pr", "checkout"),
        "check out a pull request with gh and open its review",
        gh_checkout_arguments,
        gh_checkout_command,
        caller=True,
        first=gh.gh_on_path,
        passes=Passing(None, "gh pr checkout", ("-p", "-l", "-i", "-c")),
    ),
    Command(("gh", "pr", "link"), "print the address that opens a pull request filled in", gh_link_arguments, gh_link_command, names=False, recovers=False, usage=gh_link_usage),
    Command(("gh", "pr", "watch"), "say how a branch's pull request stands, or wait for news on it", gh_watch_arguments, gh_watch_command, names=False, loop=True, recovers=False, first=gh.gh_on_path, usage=gh_watch_usage),
    # The rows of the commands of coduck gh sync, in the order of its help. None runs the recovery of the log of
    # actions as it starts: a sync config for files reads and writes no state repository, rule 720, and what reads the
    # state repository of a sync config for CoDuck runs that recovery itself.
    Command(("gh", "sync", "setup"), "build a sync config by questions and register it", synccommands.setup_arguments, synccommands.setup_command, loop=True, recovers=False, first=gh.gh_on_path),
    Command(("gh", "sync", "new"), "register a sync config", synccommands.new_arguments, synccommands.new_command, recovers=False, first=gh.gh_on_path),
    Command(("gh", "sync", "list"), "list the sync configs", synccommands.list_arguments, synccommands.list_command, recovers=False),
    Command(("gh", "sync", "show"), "show a sync config as it was registered", synccommands.show_arguments, synccommands.show_command, names=False, recovers=False),
    Command(("gh", "sync", "plan"), "print what a sync run would do, and write nothing", synccommands.plan_arguments, synccommands.plan_command, recovers=False, first=gh.gh_on_path),
    Command(("gh", "sync", "run"), "make one sync run of a sync config", synccommands.run_arguments, synccommands.run_command, loop=True, recovers=False, first=gh.gh_on_path),
    Command(("gh", "sync", "watch"), "make a sync run whenever something changed", synccommands.watch_arguments, synccommands.watch_command, loop=True, recovers=False, first=gh.gh_on_path),
    Command(("gh", "sync", "status"), "list what waits for you", synccommands.status_arguments, synccommands.status_command, names=False, recovers=False),
    Command(("gh", "sync", "diff"), "show both values and the sync base of a pair", synccommands.diff_arguments, synccommands.diff_command, names=False, recovers=False),
    Command(("gh", "sync", "take"), "choose a side for an open item", synccommands.take_arguments, synccommands.take_command, names=False, recovers=False),
    Command(("gh", "sync", "retry"), "try again what failed for a pair", synccommands.retry_arguments, synccommands.retry_command, names=False, recovers=False),
    Command(("gh", "sync", "log"), "print the sync log of a sync config", synccommands.log_arguments, synccommands.log_command, names=False, recovers=False),
    Command(("gh", "sync", "retire"), "end a sync config", synccommands.retire_arguments, synccommands.retire_command, names=False, recovers=False),
    Command(("herdr", "marks", "watch"), "keep the marks of the reviews in herdr current", partial(herdr_marks_arguments, True), herdr_watch_command, names=False, loop=True, recovers=False, first=herdr.herdr_on_path),
    Command(("herdr", "marks", "once"), "set the marks once", partial(herdr_marks_arguments, False), herdr_once_command, names=False, recovers=False, first=herdr.herdr_on_path),
    Command(("herdr", "marks", "line"), "print the reviews of a session for its status line", herdr_line_arguments, herdr_line_command, names=False, recovers=False),
    Command(("herdr", "discuss"), "discuss one thread in a new tab of herdr", herdr_discuss_arguments, herdr_discuss_command, caller=True, first=herdr.herdr_on_path),
)
ROWS = {command.words: command for command in COMMANDS}
# The options of the command itself that take a value, as the next argument or joined to the letter.
TOP_VALUED = ("-C", "-n")


def main(argv: list[str] | None = None) -> int:
    """Rules 501, 509 and 519: a word that is no command or no verb refused, a group given no verb answered with its
    help, and every usage error refused, each with exit 2 before anything is read; then the command, on the state
    repository it works on, in one operation of git unless it is a loop, after what it checks first and the recovery
    of the log of actions where it runs one."""
    given = sys.argv[1:] if argv is None else argv
    top = parser()
    refused_word = refusal(given)
    if refused_word is not None:
        top.exit(2, f"{refused_word}\n")
    given, passed = split_wrapped(given)
    args = top.parse_args(given)
    if not hasattr(args, "command"):
        args.group.print_help(sys.stderr)
        top.exit(2)
    command: Command = args.command
    if command.passes is not None:
        args.passed = passed
    if command.usage is not None:
        command.usage(args)
    try:
        with common.chosen(None if command.chooses is None else getattr(args, command.chooses)), git.remembering(), contextlib.nullcontext() if command.loop else git.operation():
            if command.first is not None:
                command.first(command.words)
            if command.recovers:
                actions.started()
            return run(args)
    except (common.Refused, git.GitError, OSError) as error:
        print(f"coduck: {error}", file=sys.stderr)
        return 1
    finally:
        git.end_batches()
