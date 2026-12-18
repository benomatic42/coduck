"""The commands of the GitHub sync, coduck gh sync: for each of setup, new, list, show, plan, run, watch, status,
diff, take, retry, log and retire, the function that adds its arguments and the one that runs it, with the texts of
its help and what it prints, as text and as JSON. cli.py holds only the rows of these commands."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from pathlib import Path

from coduck import common, issues, syncconfig, syncdb, syncplan, syncrun, syncvalues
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
        "or the project it names is a project there, or for files the folder that the pattern starts from exists; no other sync config of the same local issue store, not retired, maps a value of the same sync attribute to another value; "
        "gh reads the repository it names and the one in which it creates twins, each has issues, and the login of gh may push there or triage its issues; "
        "for a sync config rooted in a project, gh has the scope project, reads the GitHub Project, and its login may change it; gh reads each GitHub Project that the GitHub filter names; "
        "and every issue status that a row names is one of the repository. Where the repository in which it creates twins is public, it is refused without -y. "
        "The sync of a project has not been run against GitHub yet. "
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
        "the pairs it would take into the pairs cache or drop from it, each issue it would create, with the repository of a new twin and the product or the path of a new local issue, each sync attribute it would write to either side, with its value before and after, "
        "for a sync config rooted in a project each issue it would put into the project or take out of it on either side, and each file it would move into the archive or back, "
        "and for issues in CoDuck each message of a mirrored thread it would post and each comment of a twin it would bring in. "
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
        "Make one sync run of the sync config NAME. It first finishes what an earlier sync run of NAME began and did not complete, which writes a twin field and commits a pair and nothing else, but that for a sync config rooted in a project it also puts a new twin into the GitHub Project and takes a step of the project that was begun and not made; then it reads both sides and works out its plan, as coduck gh sync plan prints it. "
        "Without -y it prints the plan and asks Write this? [y/N], and writes after y or yes alone, what the plan showed and no more: an issue that changed on either side after the plan was made is skipped and named, and the next sync run shows it. "
        "A plan that holds no write to either side is carried out without a question. Where standard input is no terminal, as for an agent, a script or a timer, it prints the plan, writes nothing and ends with 3 where the plan holds a write. "
        "With -y it prints no plan, asks nothing, and goes round, reading both sides again after it wrote, until a round writes nothing, three rounds at most. "
        "It writes one request at a time, with a second after each write to GitHub, and creates 400 issues on GitHub in an hour at most; the creates beyond that are left for a later sync run. "
        "A conflict or a failure does not stop it: every other sync attribute and pair is merged. It then prints its report: what it wrote to each side, what it created, the messages of mirrored threads it posted and the comments it brought in, "
        "what stays local because GitHub cannot take it, the pairs it found, dropped or followed to another repository, what it skipped, what failed, the open items it left, and the folder of open items, which it wrote. "
        "Exit 0 where nothing is left, and 3 where something is: an open item, a plan that holds a write and was not carried out, a step that failed or stayed open, an issue that was skipped, or creates left for a later sync run. "
        "It is refused, exit 1, while another sync run goes on this machine, where gh cannot reach GitHub, the repository or the GitHub Project, where the product or the project that the sync config names is gone, for files where the folder that the pattern starts from is gone, "
        "for a sync config for CoDuck while another state repository is the current one, for a sync config that is retired, "
        "and where an earlier sync run left a create without an answer and gh cannot list the issues its login created, to see whether GitHub made the twin. It needs gh, GitHub's command line program, on the PATH."
    )
    sub.add_argument(
        "-j",
        dest="json",
        action="store_true",
        help="print JSON, one document: where the sync run printed its plan and wrote nothing, that of coduck gh sync plan -j; else its report, with format, config, run, status, pushed and pulled, each with local, github, attribute, from and to, "
        "created, with local and github, each a list with local, github and where, posted and received, each with local, github, comment and message, conflicts, stays_local, with local, github, attribute and value, left, edits, moved, renamed, dropped, skipped, not_issue_files, open_items, failures, each with local, github, attribute, step and answer, creates_left and folder. "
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


# What waits for the user: status, diff, take and retry.

RECORDS_ONLY = (
    "It only records the choice: it writes neither side, asks GitHub nothing, needs no gh, reads no screen name and takes no lock, so it also works while a sync run goes. "
    "It writes the database, so while a sync run has a write of it open it waits, and is refused where that write does not end."
)
ISSUE = "the local issue of the pair: an issue of the current state repository as coduck issue names one, in full, by its id or by its words, or a file by its path, absolute or from this folder"
# How each kind of open item is settled, after its mark.
SETTLES = {
    "conflict": "a conflict. coduck gh sync diff ISSUE ATTRIBUTE prints both values and the sync base, and coduck gh sync take ISSUE ATTRIBUTE local, or github, takes one of them; for a text, a file of your own can take their place.",
    "waits": "a merged text that waits. coduck gh sync take ISSUE text merged takes the merge, and local, github or a file of your own takes another text.",
    "failure": "a failure that stays. Take its cause away, then coduck gh sync retry ISSUE makes the next sync run try again.",
    "gone": "a twin that is gone. Empty the twin field of the local issue to get a new twin, or write another issue into it.",
    "not-issue-file": "a paired file that is no issue file any more, or an issue with a twin that CoDuck cannot read. Mend its header.",
    "named-twice": "a twin that is named twice. Change or empty the twin fields until one local issue names it.",
}


def attributes(valued: bool) -> list[str]:
    """The sync attributes this version syncs, in their order: those in which a pair holds a value on each side, or
    all of them."""
    return [attribute for attribute in (syncplan.VALUED if valued else syncconfig.ATTRIBUTES) if attribute in syncconfig.BUILT]


def status_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Print what waits for you in the sync config NAME: each open item that its last sync run left, a line each, with its mark, the local issue, its twin, the sync attribute, or a hyphen, and since when it waits; "
        "then the folder of open items, which that sync run wrote, or that there is none where no sync run wrote one, and how each kind among them is settled. "
        "The marks: C, a conflict, a sync attribute that both sides changed to different values or that differs in a pair with no sync base; W, a text that merged by lines and waits, with text_merge = \"confirm\"; "
        "F, a failure that stays, a write that GitHub or the local issue store refused, a message of a mirrored thread that GitHub refused to take, or a twin that gh may not read; G, a twin that is gone; "
        "H, a paired file that is no issue file any more, or an issue with a twin that CoDuck cannot read; and T, a twin that two or more local issues name. "
        "The folder holds the file STATUS, a line for each open item and for each thing that sync run wrote or created, and for each pair whose text is open a folder with local.md, github.md, base.md and merged.md. "
        f"Exit 3 while an open item remains, and 0 otherwise. {READS_ONLY}"
    )
    sub.add_argument("-j", dest="json", action="store_true", help="print JSON: format, config, folder, the path of the folder of open items, or null where no sync run wrote one, and open_items, each with kind (conflict, waits, failure, gone, not-issue-file or named-twice), local, github, attribute and since, the time it arose")
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def status_command(args: argparse.Namespace) -> int:
    """Rules 755 and 757: prints the open items that the last sync run of the sync config NAME left, and ends with
    3 while one remains. It names the folder of open items only where one is there: a sync run writes it once it
    carried a plan out, so a sync config that never ran has none."""
    db = syncdb.Db()
    if all(row["name"] != args.name for row in db.configs()):
        raise common.Refused(syncdb.unknown(args.name))
    items = db.open_items(args.name)
    written = syncdb.open_folder(args.name)
    folder = str(written) if written.is_dir() else None
    if args.json:
        printed(syncplan.status_json(args.name, folder, items))
        return 3 if items else 0
    print(f"sync config {args.name}: {'no open items' if not items else '1 open item' if len(items) == 1 else f'{len(items)} open items'}")
    columns([(syncplan.MARKS[item["kind"]], item["local"] or "-", item["github"] or "-", item["attribute"] or "-", f"since {item['since']}") for item in items])
    print(f"folder: {folder}" if folder is not None else f"folder: none: no sync run of {args.name} has written one")
    for kind, mark in syncplan.MARKS.items():
        if any(item["kind"] == kind for item in items):
            print(f"{mark}: {SETTLES[kind]}")
    return 3 if items else 0


def diff_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Print, for the pair of ISSUE, the local value, the value on GitHub and the sync base of each sync attribute in which the two differ, or of ATTRIBUTE alone, whether it differs or not. "
        "The sync base is what each side held when the two were last equal, and a pair that the GitHub sync found in a twin field has none yet. An issue status is printed by its name. "
        "For a text it prints the number of lines of each and the merge by lines of the two over the sync base, with the marks of git where the two sides clash. "
        "The local issue is read as it is now, and its twin as the GitHub sync last read it. It is refused for an issue that the GitHub sync holds no pair of. "
        f"{READS_ONLY}"
    )
    sub.add_argument("-j", dest="json", action="store_true", help="print JSON: format, local, github, and attributes, each with attribute, local, github and base, null or its local and its github, the values in full, a set as a sorted list and an issue status by its name; a text also with merged, the merge by lines, and clashes")
    sub.add_argument("issue", metavar="ISSUE", help=ISSUE)
    sub.add_argument("attribute", nargs="?", metavar="ATTRIBUTE", choices=attributes(True), help=f"the sync attribute to print, one of {', '.join(attributes(True))}")


def full(value: object, names: Mapping[str, str] | None = None) -> object:
    """A value as diff -j gives it, in full: a set as a sorted list, and with the names of the issue statuses the
    state of an issue on GitHub by the name of its issue status, since the id that GitHub knows it by says nothing
    to a reader. A state with no issue status, and an id that the names do not hold, stay as they are."""
    if isinstance(value, frozenset):
        return sorted(value)
    return names.get(value, value) if names is not None and isinstance(value, str) else value


def words(attribute: str, value: object, names: Mapping[str, str]) -> str:
    """A value as diff prints it: a text by the number of its lines, a set by its values, an issue status by its
    name, and none for none."""
    if attribute == "text":
        text = syncvalues.text_form(value)
        lines = text.count("\n") + 1 if text else 0
        return f"{lines} line{'' if lines == 1 else 's'}"
    if isinstance(value, frozenset):
        return ", ".join(sorted(value)) or "none"
    return "none" if value is None else names.get(str(value), str(value))


def diff_command(args: argparse.Namespace) -> int:
    """Rule 758: prints the two values and the sync base of the pair that ISSUE names, for each sync attribute that
    differs or for the one named."""
    local, twin, found = syncrun.differences(args.issue, args.attribute)
    names = syncrun.status_names()
    if args.json:
        document = []
        for one in found:
            statuses = names if one.attribute == "state" else None
            base = None if one.base is None else {"local": full(one.base.local), "github": full(one.base.github, statuses)}
            document.append({"attribute": one.attribute, "local": full(one.local), "github": full(one.github, statuses), "base": base} | ({} if one.merged is None else {"merged": one.merged, "clashes": one.clashes}))
        printed({"format": FORMAT, "local": local, "github": twin, "attributes": document})
        return 0
    if not found:
        print(f"{local} and {twin}: no sync attribute differs")
        return 0
    print(f"{local} and {twin}")
    for one in found:
        halves = None if one.base is None else (words(one.attribute, one.base.local, names), words(one.attribute, one.base.github, names))
        print(one.attribute)
        print(f"  local   {words(one.attribute, one.local, names)}")
        print(f"  github  {words(one.attribute, one.github, names)}")
        print(f"  base    {'none: the pair has no sync base for it' if halves is None else halves[0] if halves[0] == halves[1] else f'{halves[0]} locally, {halves[1]} on GitHub'}")
        if one.merged is not None:
            print(f"  merged  by lines, {'with the marks of git where the two sides clash' if one.clashes else 'and the two sides do not clash'}:")
            for line in one.merged.split("\n") if one.merged else []:
                print(f"    {line}" if line else "")
    return 0


def take_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Settle an open item of one sync attribute of the pair of ISSUE: a conflict, or a text that merged by lines and waits. SIDE says which value the next sync run writes to both sides: "
        "local or github for the value of that side; for a text also merged, the merge by lines of a text that waits, as the next sync run makes it of the two texts as they are then, "
        "or the path of a file that holds the text you made of the two, as a copy of the merged.md of the pair in the folder of open items that you mended; a sync run writes that folder anew, so mend a copy. "
        "The text of the file is read now, as UTF-8, and kept with the choice as it is, so the file may be removed after. "
        "A later choice for the same sync attribute takes the place of the first, and a choice that has nothing left to settle by the end of a sync run is dropped. "
        "It is refused where the last sync run left no conflict and no merged text that waits for ATTRIBUTE of the pair, "
        f"for the merge of two texts that clash, and for merged or a file where ATTRIBUTE is no text. {RECORDS_ONLY}"
    )
    sub.add_argument("issue", metavar="ISSUE", help=ISSUE)
    sub.add_argument("attribute", metavar="ATTRIBUTE", choices=attributes(True), help=f"the sync attribute of the open item, one of {', '.join(attributes(True))}")
    sub.add_argument("side", metavar="SIDE", help="local, github, or for a text merged or the path of a file; a file named as one of the three words is given with its folder, as ./merged")


def take_command(args: argparse.Namespace) -> int:
    """Rule 759: records the side taken for an open item, which the next sync run writes to both sides."""
    _, local, twin = syncrun.found(args.issue)
    with writing():
        syncrun.take(args.issue, args.attribute, args.side)
    if args.side == "local":
        print(f"the next sync run writes the local {args.attribute} of {local} to {twin}")
    elif args.side == "github":
        print(f"the next sync run writes the {args.attribute} of {twin} to {local}")
    else:
        print(f"the next sync run writes the {'merge by lines' if args.side == 'merged' else f'text of {args.side}'} to the text of {local} and of {twin}")
    return 0


def retry_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Make the next sync run try again what failed for good for the pair of ISSUE, or with ATTRIBUTE for that sync attribute alone: a write that GitHub or the local issue store refused, a twin that GitHub refused to create, a message of a mirrored thread that GitHub refused to take, which is a failure of the sync attribute comments, and a twin that gh could not read. "
        "A failure that stays is otherwise tried again only once one of the two sides changes, and a message that was refused not before it is tried again. Take the cause of the failure away first, as a right the login of gh lacks. "
        "A choice of coduck gh sync take for the same sync attribute stays, so a choice whose write was refused is sent again. "
        f"It is refused where nothing failed for good for the pair, or for ATTRIBUTE. {RECORDS_ONLY}"
    )
    sub.add_argument("issue", metavar="ISSUE", help=ISSUE)
    sub.add_argument("attribute", nargs="?", metavar="ATTRIBUTE", choices=attributes(False), help=f"the sync attribute to try again, one of {', '.join(attributes(False))}; without it, everything that failed for the pair")


def retry_command(args: argparse.Namespace) -> int:
    """Rule 760: records that the next sync run tries again what failed for the pair that ISSUE names."""
    _, local, failed = syncrun.failed_for(args.issue, args.attribute)
    with writing():
        syncrun.retry(args.issue, args.attribute)
    named = [one for one in failed if one is not None]
    print(f"the next sync run tries again what failed for {local}" + (f": {issues.joined(named)}" if named else ""))
    return 0


def log_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Print the sync log of the sync config NAME, every entry in the order it was written, or with -s those written at TIME or later. The sync log holds every step of every sync run of a sync config, and no entry of it is ever changed or removed. "
        "A step is one entry or several that share its number: the first, begun, is written before a write to GitHub or to a local issue and says what the sync run is about to do; answered follows where GitHub made a new twin, with its number, or a comment that a post made, with its address; "
        "and the last says done or failed, with what GitHub answered where it failed. A step that changes neither side, as a pair found or dropped, a conflict or an issue skipped, is one entry, which says done. "
        "A step whose last entry says neither done nor failed is open, and the next sync run of the sync config finishes it first, with entries that hold that sync run. "
        "A line holds the time, the sync run, the number of the step, the step, what its entry says of it, the local issue, the twin, the sync attribute with its value before and after, a text as the number of its lines, "
        "and for a step that puts an issue into the project of a sync config rooted in a project or takes it out, the project it changes or the path a file is moved to. "
        "The line of stays-local holds, in the place of a change, the assignees or the milestone of the local issue that GitHub cannot take and that stay local. "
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
    found = db.log(args.name, args.since)
    if args.json:
        printed({"format": FORMAT, "config": args.name, "entries": [syncrun.entry_shown(entry) for entry in found]})
        return 0
    names = syncrun.status_names()
    for entry in found:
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
