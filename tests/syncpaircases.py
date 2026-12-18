"""The table of the reading of the pairs of the GitHub sync, rules 655 to 661, which `tests/oracle/test_gh_sync_pairs.py`
holds `syncplan.read_pairs` to with no repository, no database and no GitHub: the local issues of one local issue
store, each with its twin field as read and whether it is an issue file, and the pairs of that store in the pairs
cache, with the reading they must give. Each case names the rows it shows of the table "Reading the pairs" of the
design, whose rows are tried in their order, the first that fits holding: 1, two or more fields name one twin; 2, a
pair the pairs cache knows; 3, a file renamed; 4, a pair the sync has not seen; 5, a pair whose local issue names its
twin no more; 6, a pair whose local issue is gone; 7, a pair whose local issue is there and is no issue file.

Beside the table, what the tests of the plan share, `tests/oracle/test_gh_sync_sets.py` among them: a sync config, local
issues, issues on GitHub, pairs of the pairs cache and a World, each made by hand."""

from __future__ import annotations

from typing import NamedTuple

from coduck import syncconfig, syncplan, syncvalues

# Issues in CoDuck, by their names, and files, by their paths.
A, B, C, D = "12-fix-the-height", "13-read-the-record-once", "14-split-the-list", "15-keep-the-place"
FOLDER = "/work/issues"
FILE, OTHER_FILE, OLD_PATH, NEW_PATH, COPY = (f"{FOLDER}/{name}.md" for name in ("height", "record", "list", "list-of-rows", "list-copy"))
README = f"{FOLDER}/README.md"
# Issues on GitHub, by their addresses.
REPO, ELSEWHERE = "acme/work", "acme/other"
G, H, J = f"{REPO}#41", f"{REPO}#42", f"{REPO}#43"


class Case(NamedTuple):
    """One case of the table. A local issue is its key, its twin field as read, None for none, and whether it is an
    issue file, which an issue CoDuck cannot read is not either; a pair of the pairs cache is its local issue and its
    twin. The reading names the pairs of the pairs cache by their local issues."""

    name: str
    rows: tuple[int, ...]
    locals: tuple[tuple[str, str | None, bool], ...]
    cached: tuple[tuple[str, str], ...]
    named_twice: dict[str, tuple[str, ...]]
    known: tuple[str, ...]
    renamed: dict[str, str]
    unseen: dict[str, str]
    unpaired: tuple[str, ...]
    gone: tuple[str, ...]
    broken: tuple[str, ...]


def case(
    name: str,
    rows: tuple[int, ...],
    locals: tuple[tuple[str, str | None, bool], ...],
    cached: tuple[tuple[str, str], ...],
    *,
    named_twice: dict[str, tuple[str, ...]] | None = None,
    known: tuple[str, ...] = (),
    renamed: dict[str, str] | None = None,
    unseen: dict[str, str] | None = None,
    unpaired: tuple[str, ...] = (),
    gone: tuple[str, ...] = (),
    broken: tuple[str, ...] = (),
) -> Case:
    """A case whose reading holds nothing but what is given."""
    return Case(name, rows, locals, cached, named_twice or {}, known, renamed or {}, unseen or {}, unpaired, gone, broken)


CASES = [
    case("no field names a twin and the pairs cache is empty: nothing to read", (), ((A, None, True), (B, None, True)), ()),
    # Row 1: two or more fields name the same twin. Nothing of the pairs cache changes for a pair that holds that twin
    # with a local issue that names it or that is not there; a pair that no field names any more is dropped by row 5,
    # so that no local issue and no twin is ever left in two pairs.
    case("two issues name one twin", (1,), ((A, G, True), (B, G, True)), (), named_twice={G: (A, B)}),
    case("two issues name one twin, one of them in the pair the pairs cache holds: that pair stays as it is", (1,), ((A, G, True), (B, G, True)), ((A, G),), named_twice={G: (A, B)}),
    case("three issues name one twin and a fourth is a known pair", (1, 2), ((C, G, True), (A, G, True), (B, G, True), (D, H, True)), ((D, H),), named_twice={G: (A, B, C)}, known=(D,)),
    case("one of two that name a twin had another twin in the pairs cache: its field names that twin no more, and the pair is dropped", (1, 5), ((A, G, True), (B, G, True)), ((A, H),), named_twice={G: (A, B)}, unpaired=(A,)),
    case("a file renamed, with two files naming its twin: row 1 and no rename, and the pair of the old path stays", (1,), ((NEW_PATH, G, True), (COPY, G, True)), ((OLD_PATH, G),), named_twice={G: (COPY, NEW_PATH)}),
    case("two issues name the twin of an issue that is gone: the pair of the gone issue stays as it is", (1,), ((A, G, True), (B, G, True)), ((C, G),), named_twice={G: (A, B)}),
    case("an issue file and a file that is none name one twin", (1,), ((FILE, G, True), (OTHER_FILE, G, False)), (), named_twice={G: (FILE, OTHER_FILE)}),
    case("a twin named twice that the pairs cache holds with an issue whose field is empty now: that pair is dropped", (1, 5), ((A, G, True), (B, G, True), (C, None, True)), ((C, G),), named_twice={G: (A, B)}, unpaired=(C,)),
    case("a twin named twice that the pairs cache holds with an issue that names another twin now: that pair is dropped", (1, 4, 5), ((A, G, True), (B, G, True), (C, H, True)), ((C, G),), named_twice={G: (A, B)}, unseen={C: H}, unpaired=(C,)),
    case("a field names the twin of a file whose header broke, its twin field among it: the two name one twin, and the pair is kept", (1, 7), ((FILE, None, False), (OTHER_FILE, G, True)), ((FILE, G),), named_twice={G: (FILE, OTHER_FILE)}, broken=(FILE,)),
    case("an issue names the twin of an issue that CoDuck cannot read any more", (1, 7), ((A, None, False), (B, G, True)), ((A, G),), named_twice={G: (A, B)}, broken=(A,)),
    # Row 2: a field names a twin, and the pairs cache holds that same pair.
    case("a pair the pairs cache knows", (2,), ((A, G, True),), ((A, G),), known=(A,)),
    case("a known pair beside an issue that names no twin", (2,), ((A, G, True), (B, None, True)), ((A, G),), known=(A,)),
    case("a known pair of a file", (2,), ((FILE, G, True),), ((FILE, G),), known=(FILE,)),
    case("a file that is no issue file any more and whose twin field still reads the twin of its pair: row 2 before row 7", (2,), ((FILE, G, False),), ((FILE, G),), known=(FILE,)),
    # Row 3, for files: a field names a twin that the pairs cache holds with a file that is not at its path any more,
    # and the pairs cache holds no pair for the file that now names it.
    case("a file renamed: one file names the twin of a path that is gone", (3,), ((NEW_PATH, G, True),), ((OLD_PATH, G),), renamed={OLD_PATH: NEW_PATH}),
    case("a file renamed beside a file that keeps its pair", (2, 3), ((NEW_PATH, G, True), (FILE, H, True)), ((OLD_PATH, G), (FILE, H)), known=(FILE,), renamed={OLD_PATH: NEW_PATH}),
    case("in CoDuck a name never changes: an issue that names the twin of a gone issue is a pair not seen", (4, 6), ((B, G, True),), ((A, G),), unseen={B: G}, gone=(A,)),
    case("a file that names the twin of a gone file and has a pair of its own in the pairs cache is no rename", (4, 5, 6), ((FILE, G, True),), ((OLD_PATH, G), (FILE, H)), unseen={FILE: G}, unpaired=(FILE,), gone=(OLD_PATH,)),
    case("a file that names the twin of a file that is still at its path is no rename", (4, 5), ((OLD_PATH, None, True), (NEW_PATH, G, True)), ((OLD_PATH, G),), unseen={NEW_PATH: G}, unpaired=(OLD_PATH,)),
    # Row 4: a field names a twin, in any other case.
    case("a pair made by hand, or written on another machine", (4,), ((A, G, True),), (), unseen={A: G}),
    case("the pairs cache was lost: every field is a pair not seen", (4,), ((B, H, True), (A, G, True), (C, None, True)), (), unseen={A: G, B: H}),
    case("a twin changed by hand: the new pair is not seen, and the old one is dropped", (4, 5), ((A, H, True),), ((A, G),), unseen={A: H}, unpaired=(A,)),
    case("a file that is no issue file, whose twin field can be read and that the pairs cache does not hold", (4,), ((FILE, G, False),), (), unseen={FILE: G}),
    # Row 5: the pairs cache holds a pair, its local issue was read, and its field names the twin no more.
    case("an emptied twin", (5,), ((A, None, True),), ((A, G),), unpaired=(A,)),
    case("an emptied twin of a file", (2, 5), ((FILE, None, True), (OTHER_FILE, H, True)), ((FILE, G), (OTHER_FILE, H)), known=(OTHER_FILE,), unpaired=(FILE,)),
    case("a file that is no issue file any more and whose twin field reads another twin: row 5 before row 7", (4, 5), ((FILE, H, False),), ((FILE, G),), unseen={FILE: H}, unpaired=(FILE,)),
    # Row 6: the pairs cache holds a pair, and its local issue is not there.
    case("a local issue that is gone", (6,), (), ((A, G),), gone=(A,)),
    case("a file moved out of the pattern, beside files that stay", (2, 6), ((FILE, H, True), (OTHER_FILE, None, True)), ((OLD_PATH, G), (FILE, H)), known=(FILE,), gone=(OLD_PATH,)),
    case("two local issues that are gone", (6,), ((C, None, True),), ((B, H), (A, G)), gone=(A, B)),
    # Row 7: the pairs cache holds a pair, and its local issue is there and is no issue file.
    case("a file that had a twin and whose header broke, its twin field among it", (7,), ((FILE, None, False),), ((FILE, G),), broken=(FILE,)),
    case("an issue with a twin that CoDuck cannot read any more", (2, 7), ((A, None, False), (B, H, True)), ((A, G), (B, H)), known=(B,), broken=(A,)),
    case("a file that is no issue file and never had a twin is no pair", (2,), ((README, None, False), (FILE, G, True)), ((FILE, G),), known=(FILE,)),
]

PRODUCT, OTHER_PRODUCT = "3-coduck", "5-duckdb"
GLOB = f"{FOLDER}/*.md"
CREATE_PATH = f"{FOLDER}/{{number}}-{{slug}}.md"
# The sync attributes the configs of the tests sync.
FIELDS = frozenset({"title", "text", "state", "labels"})
# 1 November 2026, 12:00 UTC, in seconds since the epoch and as GitHub writes a time.
CHANGED, UPDATED = 1793534400.0, "2026-11-01T12:00:00Z"
NOW = CHANGED + 86400.0
# The built-in table of states with the names of the issue statuses standing for their ids, and labels, which keep
# their names.
STATES = syncvalues.ValueMap("state", syncvalues.BUILT_IN, False)
LABELS = syncvalues.ValueMap("labels", (), True)


def coduck_config(**changes) -> syncconfig.Config:
    """A product sync of the product PRODUCT in CoDuck with the repository REPO, with no filter and no row."""
    return config("coduck", **({"product": PRODUCT, "create_product": PRODUCT} | changes))


def files_config(**changes) -> syncconfig.Config:
    """A product sync of the files under GLOB with the repository REPO, with no filter and no row."""
    return config("files", **({"glob": GLOB, "create_path": CREATE_PATH} | changes))


def config(store: str, **changes) -> syncconfig.Config:
    plain = syncconfig.Filter()
    held: dict = {
        "data": {},
        "root": "product",
        "store": store,
        "product": None,
        "project": None,
        "create_product": None,
        "glob": None,
        "create_path": None,
        "archive": None,
        "repo": REPO,
        "github_project": None,
        "create_repo": REPO,
        "username": None,
        "poll_interval": 300,
        "fields": FIELDS,
        "rows": {},
        "both": plain,
        "local": plain,
        "github": plain,
        "since": None,
        "text_merge": "auto",
    }
    return syncconfig.Config(**(held | changes))


def local(key: str, twin: str | None = None, *, issue: bool = True, product: str | None = PRODUCT, boards: tuple[str, ...] = (), changed: float = CHANGED, **values) -> syncplan.Local:
    """A local issue: an issue in CoDuck of the product, or a file where the key is a path, with the title its key
    gives it, the text Body, the state todo and no labels unless given; with issue False, a file that is no issue
    file, or an issue CoDuck cannot read."""
    held = {"title": f"Title of {key}", "text": "Body", "state": "todo", "labels": frozenset()} | values
    file = key.startswith("/")
    return syncplan.Local(key, twin, held if issue else None, None if issue else "the header has no state", changed, None if file else product, frozenset(boards), False)


def remote(address: str, *, at: str | None = None, author: str = "octocat", updated: str = UPDATED, projects: tuple[str, ...] = (), **values) -> syncplan.Remote:
    """An issue on GitHub at the address, or at the address `at` where it moved there, with the title its address
    gives it, the text Body, the issue status Todo and no labels unless given."""
    held = {"title": f"Title of {address}", "text": "Body", "state": "Todo", "labels": frozenset()} | values
    return syncplan.Remote(at or address, held, f"node of {address}", author, updated, frozenset(projects))


def cached(key: str, twin: str, **base: tuple[object, object]) -> syncplan.Cached:
    """A pair of the pairs cache, with the two halves of the sync base of each sync attribute given."""
    return syncplan.Cached(key, twin, {attribute: syncvalues.Base(*halves) for attribute, halves in base.items()}, None)


def based(issue: syncplan.Local, twin: syncplan.Remote) -> syncplan.Cached:
    """The pair of a local issue and its twin as the pairs cache holds it once the two were merged as they are."""
    assert issue.values is not None
    return syncplan.Cached(issue.key, issue.twin or twin.address, {attribute: syncvalues.Base(issue.values[attribute], twin.values[attribute]) for attribute in FIELDS}, None)


def no_merge(base: str, ours: str, theirs: str) -> tuple[str, int]:
    raise AssertionError("no text of these tests is merged by lines")


def world(config: syncconfig.Config, locals: tuple[syncplan.Local, ...] | list[syncplan.Local], remotes: tuple[syncplan.Remote, ...] | list[syncplan.Remote] = (), pairs: tuple[syncplan.Cached, ...] | list[syncplan.Cached] = (), **changes) -> syncplan.World:
    """A World made by hand: the issues on GitHub by their addresses, a twin that moved by the address `under` names
    for it, and the attribute value mappings of every repository an issue is in."""
    under = changes.pop("under", {})
    by_address = {under.get(issue.address, issue.address): issue for issue in remotes}
    held: dict = {
        "config": config,
        "name": "work",
        "store": f"{config.store}:work",
        "locals": tuple(locals),
        "remotes": by_address,
        "cached": tuple(pairs),
        "maps": {repository: {"state": STATES, "labels": LABELS} for repository in {issue.address.rpartition("#")[0] for issue in remotes} | {REPO}},
        "taken": {},
        "failed": {},
        "held": frozenset(),
        "now": NOW,
        "creates_allowed": 400,
        "merger": no_merge,
    }
    return syncplan.World(**(held | changes))


def shown(steps) -> list[tuple]:
    """The steps of a plan without the sync base each leaves: its word, its local issue, its twin, its sync attribute,
    the value before and after, and where it creates."""
    return [(step.step, step.local, step.github, step.attribute, step.before, step.after, step.where) for step in steps]


def step(word: str, local: str | None = None, github: str | None = None, attribute: str | None = None, before: object = None, after: object = None, where: str | None = None) -> tuple:
    return (word, local, github, attribute, before, after, where)


def items(plan: syncplan.Plan) -> list[tuple]:
    """The open items of a plan: each with its kind, its local issue, its twin and its sync attribute, and no time."""
    assert [sorted(item) for item in plan.open_items] == [["attribute", "github", "kind", "local", "since"]] * len(plan.open_items)
    assert [item["since"] for item in plan.open_items] == [None] * len(plan.open_items)
    return [(item["kind"], item["local"], item["github"], item["attribute"]) for item in plan.open_items]
