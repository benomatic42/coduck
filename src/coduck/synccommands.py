"""The commands of the GitHub sync, coduck gh sync: for each of setup, new, list, show, plan, run, watch, status,
diff, take, retry, log and retire, the function that adds its arguments and the one that runs it, with the texts of
its help and what it prints, as text and as JSON. cli.py holds only the rows of these commands."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping
from pathlib import Path

from coduck import common, issues, syncconfig, syncdb, syncplan, syncrun, syncvalues
from coduck.syncconfig import Config

# The version of the form of every JSON document a command of the GitHub sync prints.
FORMAT = 1
READS_ONLY = "It asks GitHub nothing, needs no gh, reads no screen name, and works while a sync run goes."


def printed(document: dict) -> None:
    """Section 4.7 of the design: the one JSON document a command prints in the place of its text."""
    print(json.dumps(document, indent=2, ensure_ascii=False))


def columns(rows: list[tuple[str, ...]]) -> None:
    """Prints rows as coduck review list does, every column but the last padded to its widest cell, two spaces
    between, and no blanks at the end of a line."""
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]) - 1)] if rows else []
    for row in rows:
        print("  ".join([*(cell.ljust(width) for cell, width in zip(row, widths, strict=False)), row[-1]]).rstrip())


def new_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Register the sync config in FILE, a TOML file of format 1, under NAME, and write nothing to either side: no issue, no file and nothing on GitHub. "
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
    return syncrun.register(args.name, Path(args.file), args.replaces, args.public, sys.stdout)


def list_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Print every sync config of this machine, by name, a line each: whether it is a product sync or a project sync, its local side, for CoDuck with the state repository it belongs to, "
        "its side of GitHub, the time its last sync run ended, how many open items it has, and whether it is retired. "
        f"{READS_ONLY} ISSUE is refused in this version, which does not work out the sets of a sync config yet."
    )
    sub.add_argument(
        "-j",
        dest="json",
        action="store_true",
        help="print JSON: format, and configs, each with name, kind (product or project), store (coduck or files), local (the product, the project or the pattern), github (the repository or the GitHub Project), retired, registered, last_run, a time or null, and open_items, a number",
    )
    sub.add_argument("issue", nargs="?", metavar="ISSUE", help="an issue, to print only the sync configs that have it in one of their sets, with those sets: a local issue as coduck issue names one, or by its path for a file, or an issue on GitHub as OWNER/NAME#N")


def entry_of(db: syncdb.Db, row: dict, config: Config) -> dict:
    """Rule 722: one sync config as list -j gives it."""
    last = syncrun.last_run(db, row["name"])
    return {
        "name": row["name"],
        "kind": config.root,
        "store": config.store,
        "local": config.glob if config.store == "files" else config.product if config.root == "product" else config.project,
        "github": syncrun.github_side(config),
        "retired": row["retired"] is not None,
        "registered": row["registered"],
        "last_run": None if last is None else last["at"],
        "open_items": len(db.open_items(row["name"])),
    }


def line_of(entry: dict, local: str) -> tuple[str, ...]:
    """Rule 722: the cells of the line of one sync config, with its sets where list was given an issue."""
    items = entry["open_items"]
    return (
        entry["name"],
        f"{entry['kind']} sync",
        local,
        entry["github"],
        "never run" if entry["last_run"] is None else f"last run {entry['last_run']}",
        "no open items" if items == 0 else "1 open item" if items == 1 else f"{items} open items",
        *(["in " + ", ".join(entry["sets"])] if "sets" in entry else []),
        "retired" if entry["retired"] else "",
    )


def list_command(args: argparse.Namespace) -> int:
    """Rule 722: every sync config of the machine, by name, and with ISSUE those that have it in one of their sets,
    each with the names of those sets."""
    db = syncdb.Db()
    held = None if args.issue is None else syncrun.holding(args.issue)
    found = [db.config(row["name"]) for row in db.configs() if held is None or row["name"] in held]
    entries = [entry_of(db, row, config) | ({} if held is None else {"sets": held[row["name"]]}) for row, config in found]
    if args.json:
        printed({"format": FORMAT, "configs": entries})
    else:
        columns([line_of(entry, syncrun.local_side(config, row["repository"])) for entry, (row, config) in zip(entries, found, strict=True)])
    return 0


def show_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "Print the sync config NAME as it was registered: its digest, the time it was registered, for CoDuck the state repository it belongs to, the sync config it took the place of, whether it is retired, "
        f"its last sync run with the exit status it ended with, and after an empty line the file it was registered from, byte for byte. {READS_ONLY}"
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
    run."""
    db = syncdb.Db()
    row, config = db.config(args.name)
    last = syncrun.last_run(db, args.name)
    if args.json:
        printed({"format": FORMAT, "name": args.name, "digest": row["digest"], "registered": row["registered"], "retired": row["retired"] is not None, "replaces": row["replaces"], "config": config.data, "last_run": last})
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
    sys.stdout.write("\n".join(lines) + "\n" + db.file_of(args.name).read_text(encoding="utf-8"))
    return 0


# What waits for the user: status, diff, take and retry.

RECORDS_ONLY = "It only records the choice: it writes neither side, asks GitHub nothing, needs no gh, reads no screen name and takes no lock, so it also works while a sync run goes."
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
        "then the folder of open items, which that sync run wrote, and how each kind among them is settled. "
        "The marks: C, a conflict, a sync attribute that both sides changed to different values or that differs in a pair with no sync base; W, a text that merged by lines and waits, with text_merge = \"confirm\"; "
        "F, a failure that stays, a write that GitHub or the local issue store refused, or a twin that gh may not read; G, a twin that is gone; "
        "H, a paired file that is no issue file any more, or an issue with a twin that CoDuck cannot read; and T, a twin that two or more local issues name. "
        "The folder holds the file STATUS, a line for each open item and for each thing that sync run wrote or created, and for each pair whose text is open a folder with local.md, github.md, base.md and merged.md. "
        f"Exit 3 while an open item remains, and 0 otherwise. {READS_ONLY}"
    )
    sub.add_argument("-j", dest="json", action="store_true", help="print JSON: format, config, folder, the path of the folder of open items, and open_items, each with kind (conflict, waits, failure, gone, not-issue-file or named-twice), local, github, attribute and since, the time it arose")
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def status_command(args: argparse.Namespace) -> int:
    """Rules 755 and 757: prints the open items that the last sync run of the sync config NAME left, and ends with
    3 while one remains."""
    db = syncdb.Db()
    if all(row["name"] != args.name for row in db.configs()):
        raise common.Refused(syncdb.unknown(args.name))
    items = db.open_items(args.name)
    folder = str(syncdb.open_folder(args.name))
    if args.json:
        printed(syncplan.status_json(args.name, folder, items))
        return 3 if items else 0
    print(f"sync config {args.name}: {'no open items' if not items else '1 open item' if len(items) == 1 else f'{len(items)} open items'}")
    columns([(syncplan.MARKS[item["kind"]], item["local"] or "-", item["github"] or "-", item["attribute"] or "-", f"since {item['since']}") for item in items])
    print(f"folder: {folder}")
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
    sub.add_argument("-j", dest="json", action="store_true", help="print JSON: format, local, github, and attributes, each with attribute, local, github and base, null or its local and its github, the values in full, a set as a sorted list and an issue status by its id; a text also with merged, the merge by lines, and clashes")
    sub.add_argument("issue", metavar="ISSUE", help=ISSUE)
    sub.add_argument("attribute", nargs="?", metavar="ATTRIBUTE", choices=attributes(True), help=f"the sync attribute to print, one of {', '.join(attributes(True))}")


def full(value: object) -> object:
    """A value as diff -j gives it, in full: a set as a sorted list."""
    return sorted(value) if isinstance(value, frozenset) else value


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
    if args.json:
        document = []
        for one in found:
            base = None if one.base is None else {"local": full(one.base.local), "github": full(one.base.github)}
            document.append({"attribute": one.attribute, "local": full(one.local), "github": full(one.github), "base": base} | ({} if one.merged is None else {"merged": one.merged, "clashes": one.clashes}))
        printed({"format": FORMAT, "local": local, "github": twin, "attributes": document})
        return 0
    if not found:
        print(f"{local} and {twin}: no sync attribute differs")
        return 0
    names = {status.id: status.name for listed in syncdb.Db().status_lists().values() for status in listed or ()}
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
        "local or github for the value of that side; for a text also merged, the merge by lines of a text that waits, or the path of a file that holds the text you made of the two, "
        "as the merged.md of the pair in the folder of open items once you mended it. The text of the file is read now, as UTF-8, and kept with the choice, so the file may be removed after. "
        "A later choice for the same sync attribute takes the place of the first. It is refused where the last sync run left no conflict and no merged text that waits for ATTRIBUTE of the pair, "
        f"for the merge of two texts that clash, and for merged or a file where ATTRIBUTE is no text. {RECORDS_ONLY}"
    )
    sub.add_argument("issue", metavar="ISSUE", help=ISSUE)
    sub.add_argument("attribute", metavar="ATTRIBUTE", choices=attributes(True), help=f"the sync attribute of the open item, one of {', '.join(attributes(True))}")
    sub.add_argument("side", metavar="SIDE", help="local, github, or for a text merged or the path of a file; a file named as one of the three words is given with its folder, as ./merged")


def take_command(args: argparse.Namespace) -> int:
    """Rule 759: records the side taken for an open item, which the next sync run writes to both sides."""
    _, local, twin = syncrun.found(args.issue)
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
        "Make the next sync run try again what failed for good for the pair of ISSUE, or with ATTRIBUTE for that sync attribute alone: a write that GitHub or the local issue store refused, a twin that GitHub refused to create, and a twin that gh could not read. "
        "A failure that stays is otherwise tried again only once one of the two sides changes. Take the cause of the failure away first, as a right the login of gh lacks. "
        f"It is refused where nothing failed for good for the pair, or for ATTRIBUTE. {RECORDS_ONLY}"
    )
    sub.add_argument("issue", metavar="ISSUE", help=ISSUE)
    sub.add_argument("attribute", nargs="?", metavar="ATTRIBUTE", choices=attributes(False), help=f"the sync attribute to try again, one of {', '.join(attributes(False))}; without it, everything that failed for the pair")


def retry_command(args: argparse.Namespace) -> int:
    """Rule 760: records that the next sync run tries again what failed for the pair that ISSUE names."""
    _, local, failed = syncrun.failed_for(args.issue, args.attribute)
    syncrun.retry(args.issue, args.attribute)
    named = [one for one in failed if one is not None]
    print(f"the next sync run tries again what failed for {local}" + (f": {issues.joined(named)}" if named else ""))
    return 0


def retire_arguments(sub: argparse.ArgumentParser) -> None:
    sub.description = (
        "End the sync config NAME: no sync run is made for it any more. Its pairs stay in the pairs cache, each twin field stays in its issue, and its sync log stays; nothing is closed or deleted on either side, and the name stays taken. "
        "It is refused for a name that is not registered and for a sync config that is retired already. It asks GitHub nothing, needs no gh and reads no screen name."
    )
    sub.add_argument("name", metavar="NAME", help="the sync config, by its name")


def retire_command(args: argparse.Namespace) -> int:
    """Rule 724: retires the sync config NAME, whose pairs and sync log stay."""
    db = syncdb.Db()
    if any(row["name"] == args.name and row["retired"] is not None for row in db.configs()):
        raise common.Refused(f"the sync config {args.name} is retired already")
    db.retire(args.name)
    print(f"retired sync config {args.name}")
    return 0
