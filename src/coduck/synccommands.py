"""The commands of the GitHub sync, coduck gh sync: for each of setup, new, list, show, plan, run, watch, status,
diff, take, retry, log and retire, the function that adds its arguments and the one that runs it, with the texts of
its help and what it prints, as text and as JSON. cli.py holds only the rows of these commands."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from coduck import common, syncconfig, syncdb, syncplan, syncrun
from coduck.syncconfig import Config

# The version of the form of every JSON document a command of the GitHub sync prints.
FORMAT = 1
READS_ONLY = "It asks GitHub nothing, needs no gh, and works while a sync run goes."


def printed(document: dict) -> None:
    """Section 4.7 of the design: the one JSON document a command prints in the place of its text."""
    print(json.dumps(document, indent=2, ensure_ascii=False))


def columns(rows: list[tuple[str, ...]]) -> None:
    """Prints rows as coduck review list does, every column but the last padded to its widest cell, two spaces
    between, and no blanks at the end of a line."""
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]) - 1)] if rows else []
    for row in rows:
        print("  ".join([*(cell.ljust(width) for cell, width in zip(row, widths, strict=False)), row[-1]]).rstrip())


@contextmanager
def writing() -> Generator[None]:
    """Rule 726: a write of the database of the GitHub sync by a command. Where another process holds a write of it
    open for longer than the database waits, the command is refused in words, with nothing written, since the
    write of a command is one transaction that had not begun."""
    try:
        yield
    except sqlite3.OperationalError as error:
        if error.sqlite_errorcode not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            raise
        raise common.Refused(f"another process is writing the database of the GitHub sync, as a sync run does, and did not end its write within {syncdb.TIMEOUT:g} seconds; nothing was written, so run this command again") from None


def as_kept(db: syncdb.Db, row: dict) -> tuple[bytes | None, str]:
    """Rule 627: the bytes of the file that a sync config was registered from, as it is kept beside the database,
    read once; or None, with why in a few words, where that file is gone, cannot be read or no longer has the digest
    it was registered with."""
    try:
        raw = db.file_of(row["name"]).read_bytes()
    except FileNotFoundError:
        return None, "its file is gone"
    except OSError as error:
        return None, f"its file cannot be read: {error.strerror or error}"
    if syncconfig.digest(raw) != row["digest"]:
        return None, "its file changed since it was registered"
    return raw, ""


# The functions of the commands of coduck gh sync, in the order of its help.
# The GitHub sync: setup.


def new_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Register the sync config in FILE, a TOML file of format 1, under NAME, and write nothing to either side: no issue, no file and nothing on GitHub. "
        "After the line of the registration it prints what a first sync run would do, as coduck gh sync plan does; where that plan cannot be made just then, as where gh does not reach GitHub, it says so in a line and ends with 0 all the same, since the sync config is registered. "
        "It is refused where a check fails: the file fits the format; no sync config has the name, retired or not; the product it names, and the one a new local issue gets, are products of the current state repository, "
        "or for files the folder that the pattern starts from exists; no other sync config of the same local issue store, not retired, maps a value of the same sync attribute to another value; "
        "gh reads the repository it names and the one in which it creates twins, each has issues, and the login of gh may push there or triage its issues; "
        "and every issue status that a row names is one of the repository. Where the repository in which it creates twins is public, it is refused without -y. "
        "This version registers a sync config rooted in a product, and refuses one rooted in a project. "
        "A sync config never changes once it is registered: to change one, register a new one with -r OLD. "
        "One for CoDuck belongs to the state repository that is current now, and one for files reads and writes no state repository. "
        "It needs gh, GitHub's command line program, on the PATH."
    )
    sub.add_argument("-r", dest="replaces", metavar="OLD", help="the sync config that NAME takes the place of: OLD is retired, and NAME goes on from the time up to which OLD read GitHub")
    sub.add_argument("-y", dest="public", action="store_true", help="register it though the repository in which it creates twins is public, where anyone can read everything that is synced")
    sub.add_argument("name", metavar="NAME", help="the name of the sync config: a to z, digits and single hyphens, at most 40 characters")
    sub.add_argument("file", metavar="FILE", help="the sync config, a TOML file")


def new_command(args: argparse.Namespace) -> int:
    """Rules 715 to 721: registers the sync config in FILE under NAME."""
    with writing():
        return syncrun.register(args.name, Path(args.file), args.replaces, args.public, sys.stdout)


def list_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Print every sync config of this machine, by name, a line each: whether it is a product sync or a project sync, its local side, for CoDuck with the state repository it belongs to, "
        "its side of GitHub, the time its last sync run ended, how many open items it has, and whether it is retired. "
        "A sync config whose file beside the database is gone or changed since it was registered is listed too, with what is wrong in the place of its two sides. "
        "With ISSUE, print only the sync configs that have that issue in one of their sets, each with the names of those sets: local, paired or missing_remote for a local issue, and gh or missing_local for an issue on GitHub. "
        "The local side is read as it is and GitHub as a sync run last read it. A sync config that is retired, or whose file cannot be read, has no sets, "
        "and a sync config for CoDuck is asked only where it belongs to the current state repository. An ISSUE that names no issue is refused. "
        f"{READS_ONLY} Without ISSUE it reads no screen name and no state repository; with ISSUE it reads both where a sync config is for the current state repository."
    )
    sub.add_argument(
        "-j",
        dest="json",
        action="store_true",
        help="print JSON: format, and configs, each with name, kind (product or project), store (coduck or files), local (the product, the project or the pattern), github (the repository or the GitHub Project), "
        "both null where its file cannot be read, retired, registered, last_run, a time or null, open_items, a number, and with ISSUE sets, the names of its sets that hold the issue",
    )
    sub.add_argument(
        "issue",
        nargs="?",
        metavar="ISSUE",
        help="an issue, to print only the sync configs that have it in one of their sets, with those sets: an issue on GitHub as OWNER/NAME#N, or a local issue, for CoDuck by its name, its id or its words and for files by its path",
    )


def entry_of(db: syncdb.Db, row: dict, config: Config | None) -> dict:
    """Rule 722: one sync config as list -j gives it, its two sides null where its file cannot be read."""
    last = syncrun.last_run(db, row["name"])
    return {
        "name": row["name"],
        "kind": row["kind"],
        "store": row["store"],
        "local": None if config is None else config.glob if config.store == "files" else config.product if config.root == "product" else config.project,
        "github": None if config is None else syncrun.github_side(config),
        "retired": row["retired"] is not None,
        "registered": row["registered"],
        "last_run": None if last is None else last["at"],
        "open_items": len(db.open_items(row["name"])),
    }


def line_of(entry: dict, local: str) -> tuple[str, ...]:
    """Rule 722: the cells of the line of one sync config, with its sets where list was given an issue. `local` is
    its local side, or what is wrong with its file."""
    items = entry["open_items"]
    return (
        entry["name"],
        f"{entry['kind']} sync",
        local,
        entry["github"] or "",
        "never run" if entry["last_run"] is None else f"last run {entry['last_run']}",
        "no open items" if items == 0 else "1 open item" if items == 1 else f"{items} open items",
        *(["in " + ", ".join(entry["sets"])] if "sets" in entry else []),
        "retired" if entry["retired"] else "",
    )


def list_command(args: argparse.Namespace) -> int:
    """Rule 722: every sync config of the machine, by name, and with ISSUE those that have it in one of their sets,
    each with the names of those sets. A sync config whose file cannot be read as it was registered is a problem of
    that sync config alone: it is listed with what is wrong, and the others are listed as ever."""
    db = syncdb.Db()
    held = None if args.issue is None else syncrun.holding(args.issue)
    entries, lines = [], []
    for row in db.configs():
        if held is not None and row["name"] not in held:
            continue
        raw, wrong = as_kept(db, row)
        config = None
        if raw is not None:
            try:
                config = syncconfig.checked(syncconfig.parsed(raw.decode()), Path.home())
            except common.Refused:
                wrong = "its file is no sync config that this version reads"
        entry = entry_of(db, row, config) | ({} if held is None else {"sets": held[row["name"]]})
        entries.append(entry)
        lines.append(line_of(entry, wrong if config is None else syncrun.local_side(config, row["repository"])))
    if args.json:
        printed({"format": FORMAT, "configs": entries})
    else:
        columns(lines)
    return 0


def show_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Print the sync config NAME as it was registered: its digest, the time it was registered, for CoDuck the state repository it belongs to, the sync config it took the place of, whether it is retired, "
        "its last sync run with the exit status it ended with, and after an empty line the file it was registered from, byte for byte. "
        f"It is refused for a name that is not registered, and where that file is gone or changed since. {READS_ONLY} It reads no screen name."
    )
    sub.add_argument(
        "-j",
        dest="json",
        action="store_true",
        help="print JSON: format, name, digest, registered, retired, replaces, the sync config it took the place of or null, config, the sync config as data, and last_run, null or its at and its status, the exit status it ended with",
    )
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def show_command(args: argparse.Namespace) -> int:
    """Rule 723: one sync config as it was registered, with its digest, when it was registered and its last sync
    run. The bytes of its file are read once, held to the digest, and printed as they are."""
    db = syncdb.Db()
    row = syncrun.registered(db, args.name)
    raw, wrong = as_kept(db, row)
    if raw is None:
        mend = "" if row["retired"] is not None else f"; coduck gh sync new -r {args.name} NAME FILE registers its file again, under a new name in its place"
        raise common.Refused(f"the sync config {args.name} cannot be shown as it was registered: {wrong} ({db.file_of(args.name)}){mend}")
    last = syncrun.last_run(db, args.name)
    if args.json:
        printed({"format": FORMAT, "name": args.name, "digest": row["digest"], "registered": row["registered"], "retired": row["retired"] is not None, "replaces": row["replaces"], "config": syncconfig.parsed(raw.decode()), "last_run": last})
        return 0
    lines = [
        f"sync config {args.name}",
        f"digest: {row['digest']}",
        f"registered: {row['registered']}",
        *([] if row["repository"] is None else [f"state repository: {row['repository']}"]),
        *([] if row["replaces"] is None else [f"replaces: {row['replaces']}"]),
        *([] if row["retired"] is None else ["retired"]),
        "last run: never" if last is None else f"last run: {last['at']}, exit {last['status']}",
        "",
    ]
    sys.stdout.write("\n".join(lines) + "\n")
    sys.stdout.flush()
    sys.stdout.buffer.write(raw)
    return 0


def plan_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Print what a sync run of the sync config NAME would do, and write nothing: not to GitHub, not locally, and not to the database of the GitHub sync or its sync log. "
        "It reads both sides, the local issues as they are and of GitHub what changed since the sync config last read it, and prints the sizes of the sets of the sync config and every step a sync run would take, in the order it would take them: "
        "the pairs it would take into the pairs cache or drop from it, each issue it would create, with the repository of a new twin and the product or the path of a new local issue, and each sync attribute it would write to either side, with its value before and after. "
        "Where it would create issues, it prints a link for each side to look at them first: for issues in CoDuck the Issues list of CoDuck's page at http://localhost:8090 with the product and the labels of the sync config, "
        "which can show more than a sync run would create, as proposed issues and issues that have a twin, and it says how many; for issues on GitHub the list of the repository's issues with a search text of the filters. For files there is no link, and the paths are printed. "
        "The steps it prints are the exact ones; the links are for looking. It is refused as coduck gh sync run is, but that it takes no lock: it also works while a sync run goes. It needs gh, GitHub's command line program, on the PATH."
    )
    sub.add_argument(
        "-j",
        dest="json",
        action="store_true",
        help="print JSON: format, config, sets, with gh, local, paired, missing_remote and missing_local, each a list of issues, a local issue as local and an issue on GitHub as github; steps, each with step, local, github, attribute, from, to and where; "
        "links, with local and github, each an address or null, and shown_too_many; not_issue_files, each with path, problem and github; and creates_left",
    )
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def plan_command(args: argparse.Namespace) -> int:
    """Rule 733: prints the plan of a sync run of the sync config NAME, and writes nothing."""
    plan, links = syncrun.plan_of(args.name)
    document = syncplan.plan_json(plan, links)
    if args.json:
        printed(document)
    else:
        sys.stdout.write("".join(f"{line}\n" for line in syncplan.plan_lines(document, syncrun.status_names())))
    return 0


def run_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Make one sync run of the sync config NAME. It first finishes what an earlier sync run of NAME began and did not complete, which writes a twin field and commits a pair and nothing else, then reads both sides and works out its plan, as coduck gh sync plan prints it. "
        "Without -y it prints the plan and asks Write this? [y/N], and writes after y or yes alone, what the plan showed and no more: an issue that changed on either side after the plan was made is skipped and named, and the next sync run shows it. "
        "A plan that holds no write to either side is carried out without a question. Where standard input is no terminal, as for an agent, a script or a timer, it prints the plan, writes nothing and ends with 3 where the plan holds a write. "
        "With -y it prints no plan, asks nothing, and goes round, reading both sides again after it wrote, until a round writes nothing, three rounds at most. "
        "It writes one request at a time, with a second after each write to GitHub, and creates 400 issues on GitHub in an hour at most; the creates beyond that are left for a later sync run. "
        "A conflict or a failure does not stop it: every other sync attribute and pair is merged. It then prints its report: what it wrote to each side, what it created, the pairs it found, dropped or followed to another repository, "
        "what it skipped, what failed, and the open items it left, with the folder that holds them. "
        "Exit 0 where nothing is left, and 3 where something is: an open item, a plan that holds a write and was not carried out, a step that failed or stayed open, an issue that was skipped, or creates left for a later sync run. "
        "It is refused, exit 1, while another sync run goes on this machine, where gh cannot reach GitHub or the repository, where the product that the sync config names is gone, for files where the folder that the pattern starts from is gone, "
        "for a sync config for CoDuck while another state repository is the current one, for a sync config that is retired, "
        "and where an earlier sync run left a create without an answer and gh cannot list the issues its login created, to see whether GitHub made the twin. It needs gh, GitHub's command line program, on the PATH."
    )
    sub.add_argument(
        "-j",
        dest="json",
        action="store_true",
        help="print JSON, one document: where the sync run printed its plan and wrote nothing, that of coduck gh sync plan -j; else its report, with format, config, run, status, pushed and pulled, each with local, github, attribute, from and to, "
        "created, with local and github, each a list with local, github and where, posted, received, conflicts, left, edits, moved, renamed, dropped, skipped, not_issue_files, open_items, failures, each with local, github, attribute, step and answer, creates_left and folder. "
        "At a terminal the plan and the question then go to standard error",
    )
    sub.add_argument("-y", dest="yes", action="store_true", help="write without asking, and go round until nothing is left to write")
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def run_command(args: argparse.Namespace) -> int:
    """Rules 730 to 732: one sync run of the sync config NAME, which asks at a terminal, writes without asking with
    -y, and prints its plan and writes nothing where nobody can answer."""
    asked = syncrun.Asked("yes" if args.yes else "terminal" if sys.stdin.isatty() else "none")
    return syncrun.run(args.name, asked, args.json, sys.stdout)


def watch_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Run until stopped, and make a sync run of the sync config NAME, one for issues in CoDuck, whenever something changed: one as it starts; "
        "one for each change of a local issue that the sync config syncs, an issue that its last sync run had in its sync set or merged with its twin, or that is in its sync set after the change, "
        "made under another name than gh-sync, under which the sync itself writes; "
        "for a project sync, one for each change of the board of its project; one at every poll of GitHub, the poll_interval of the sync config in seconds after its last sync run ended; "
        "and one at once when a choice for an open item of such an issue is recorded from another terminal, as take and retry of coduck gh sync record one. "
        "A change of any other issue starts none, as one of an issue that only another sync config syncs. "
        "Each sync run writes without asking and goes round as coduck gh sync run -y does, and waits while another sync run goes on this machine, where coduck gh sync run is refused. "
        "It never makes the first creates of a sync config: until one coduck gh sync run NAME was agreed to, at its question or with -y, it creates no issue on either side and says so once, on standard error, "
        "and a sync run of it that held a create back ends with 3, as coduck gh sync show says of the last sync run. A sync run whose plan held nothing to write is no agreement. "
        "It prints one line for each step of a sync run once the step ended, the line that coduck gh sync log prints for the entry that says done or failed, "
        "and one line for each open item when it arises: open item, its kind, the local issue, the twin and the sync attribute. A sync run that had nothing to do prints nothing. "
        "An open item does not stop it: settle it from another terminal. Exit 130 on an interrupt, and 1, with the reason on standard error, once it can no longer work: gh is no longer on the PATH; "
        "GitHub refuses gh the repository or the GitHub Project, or the list of the issues its login created where an earlier sync run left a create without an answer; "
        "the product or the project that the sync config names is gone; the sync config was retired; or its output was closed, "
        "where a sync run that goes then is carried to its end first. A gh that got no answer from GitHub, as one that is off the network or not logged in, is waited out, "
        "also where it is that list which got no answer: one line on standard error, and no sync run before the next poll. "
        "It works on the state repository that was current when it started. It is refused for a sync config for files: run coduck gh sync run NAME at an interval, as from a timer, or from a watcher of the files. "
        "It needs gh, GitHub's command line program, on the PATH."
    )
    sub.add_argument(
        "-j",
        dest="json",
        action="store_true",
        help="print each entry of the sync log that a sync run writes, as it is written, one JSON object on a line: config, the sync config, and the fields of an entry of coduck gh sync log -j, "
        "at, run, digest, step, step_id, local, github, attribute, from, to, login, result and answer; and nothing else: no line for an open item, "
        "of which a conflict, a merged text that waits and a twin that is gone each are an entry, and which coduck gh sync list counts",
    )
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def watch_command(args: argparse.Namespace) -> int:
    """Rules 785 to 790: the watch of the sync config NAME. Before each sync run it checks again what the row of
    the command checks before anything else, that gh is on the PATH: no module of the GitHub sync looks a program
    up, so the check comes from the row."""
    command = args.command

    def present() -> None:
        if command.first is not None:
            command.first(command.words)

    return syncrun.watch(args.name, args.json, sys.stdout, present)


# The GitHub sync: status, diff, take and retry.


def log_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Print the sync log of the sync config NAME, every entry in the order it was written, or with -s those written at TIME or later. The sync log holds every step of every sync run of a sync config, and no entry of it is ever changed or removed. "
        "A step is one entry or several that share its number: the first, begun, is written before a write to GitHub or to a local issue and says what the sync run is about to do; answered follows where GitHub made a new twin, with its number; "
        "and the last says done or failed, with what GitHub answered where it failed. A step that changes neither side, as a pair found or dropped, a conflict or an issue skipped, is one entry, which says done. "
        "A step whose last entry says neither done nor failed is open, and the next sync run of the sync config finishes it first, with entries that hold that sync run. "
        "A line holds the time, the sync run, the number of the step, the step, what its entry says of it, the local issue, the twin, and the sync attribute with its value before and after, a text as the number of its lines. "
        f"The log is on this machine, in the database of the GitHub sync, and nothing backs it up. It is printed for a retired sync config as well. {READS_ONLY}"
    )
    sub.add_argument(
        "-j",
        dest="json",
        action="store_true",
        help="print JSON: format, config, and entries, each with at, run, digest, the digest of the sync config, step, step_id, which the entries of one step share, local, github, attribute, from, to, a text as its lines and its digest, "
        "login, the login a write to GitHub was made under, result, begun, answered, done or failed, and answer",
    )
    sub.add_argument("-s", dest="since", metavar="TIME", help="print the entries written at this time or later, a time as 2026-12-15T16:03:35+00:00; one without an offset is read in UTC")
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def log_command(args: argparse.Namespace) -> int:
    """Rule 744: prints the entries of the sync log of the sync config NAME, from the time -s gives on."""
    db = syncdb.Db()
    if all(row["name"] != args.name for row in db.configs()):
        raise common.Refused(syncdb.unknown(args.name))
    entries = [syncrun.entry_shown(entry) for entry in db.log(args.name, args.since)]
    if args.json:
        printed({"format": FORMAT, "config": args.name, "entries": entries})
        return 0
    names = syncrun.status_names()
    for entry in entries:
        print(syncrun.entry_line(entry, names))
    return 0


def retire_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "End the sync config NAME: no sync run is made for it any more. Its pairs stay in the pairs cache, each twin field stays in its issue, and its sync log stays; nothing is closed or deleted on either side, and the name stays taken. "
        "It is refused for a name that is not registered and for a sync config that is retired already. It asks GitHub nothing, needs no gh and reads no screen name. "
        "It writes the database, so while a sync run has a write of it open it waits, and is refused where that write does not end."
    )
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def retire_command(args: argparse.Namespace) -> int:
    """Rule 724: retires the sync config NAME, whose pairs and sync log stay."""
    db = syncdb.Db()
    if syncrun.registered(db, args.name)["retired"] is not None:
        raise common.Refused(f"the sync config {args.name} is retired already")
    with writing():
        db.retire(args.name)
    print(f"retired sync config {args.name}")
    return 0
