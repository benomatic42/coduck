"""The table of the sync configs of the GitHub sync, rules 620 to 627, which `tests/oracle/test_gh_sync_config.py`
reads with no repository, no database and no GitHub. Data alone: each sync config is the text of its TOML file.

`EXAMPLES`, `TAKEN`, `TAKEN_ALL_THE_SAME` and `WRONG` are the sync configs that the schema of format 1 is asked about:
the five examples of the design, more that it takes, those it takes that say no more than a smaller sync config
does, and those it refuses, each with the key and the words of its refusal. `UNREADABLE` are
texts that are no TOML, each with the line its refusal names. `BEYOND` are the sync configs that the schema takes and
that the checks beyond it judge, rules 621 to 625 and where a path starts, each with the sync attributes this version
is taken to build.
`MEANINGS` give what a sync config reads as, `CLASHES` two sync configs of one local issue store with the words of
the first value they map differently, rule 626, and `PATHS` patterns with the paths they select. In `BEYOND` and in
`CLASHES` a label and an assignee are one value in every case, rules 810 and 811, and a milestone and a state are
not.

A key is the path of a value in the TOML, as product.github.repo, with a row of a mapping and a value of a list by
its number from 1; the empty key is the sync config as a whole. The names of accounts, repositories, products and
projects are made up."""

import datetime
from pathlib import Path
from typing import NamedTuple

ATTRIBUTES = ("title", "text", "state", "labels", "assignees", "milestone", "projects", "comments")
EVERY = frozenset(ATTRIBUTES)
# What the product sync of title, text, state and labels builds.
FIRST = frozenset({"title", "text", "state", "labels"})
# The home folder that a ~ in a path of a sync config for files stands for.
HOME = Path("/home/ada")
NO_KEY = "is no key of a sync config of format 1"
EMPTY = "must be a string that is not empty"
NO_SIDE = "must be a value or a list of values, none of them empty and none twice"
NO_REPO = "must be a repository as OWNER/NAME"
NO_PROJECT = "must be a GitHub Project as orgs/NAME/projects/NUMBER or users/NAME/projects/NUMBER"
NO_INTERVAL = "must be a whole number of seconds, 60 or more"
NO_DATE = 'must be a date in quotes, as "2026-01-31"'
NO_FORMAT = "format must be 1, the one format this version reads"
NO_FIELD = "must be a sync attribute, one of title, text, state, labels, assignees, milestone, projects and comments"
NOT_YET = "this version of CoDuck does not sync"
ONE_ROW = "and a value stands in one row only on each side"
SAME_VALUE = "which is the same value without regard to case"
NO_STATE = "is no state of an issue in CoDuck, whose states are inbox, proposed, todo, paused, in progress, complete and cancelled"
NO_ROOT = "must start with / or with ~/, so that it names one folder wherever a command runs"
NO_NUMBER = "must hold {number}, the number of the issue on GitHub, since without it two issues can get one path"
NO_WORDS = "for a title with no letter of a to z and no digit"
DIGITS = "for a title of digits alone"

FORMAT = "format = 1\n"
CODUCK = '\n[product.coduck]\nproduct = "3-coduck"\n'
GITHUB = '\n[product.github]\nrepo = "acme/coduck"\n'
# The smallest product sync, for issues in CoDuck.
PRODUCT = FORMAT + CODUCK + GITHUB
FILES = '\n[product.files]\nglob = "~/work/issues/*.md"\ncreate_in = "~/work/issues/{number}-{slug}.md"\n'
GITHUB_OF_FILES = '\n[product.github]\nrepo = "acme/work"\n'
# The smallest product sync for issues in a folder of files.
PRODUCT_FILES = FORMAT + FILES + GITHUB_OF_FILES
PROJECT_CODUCK = '\n[project.coduck]\nproject = "12-launch"\n'
PROJECT_GITHUB = '\n[project.github]\nproject = "orgs/acme/projects/7"\ncreate_in = "acme/launch"\n'
# The smallest project sync, for a project in CoDuck.
PROJECT = FORMAT + PROJECT_CODUCK + PROJECT_GITHUB
PROJECT_FILES_TABLE = '\n[project.files]\nglob = "~/work/launch/*.md"\ncreate_in = "~/work/launch/{number}-{slug}.md"\narchive = "~/work/launch/archive"\n'
GITHUB_OF_PROJECT_FILES = '\n[project.github]\nproject = "users/ada/projects/3"\ncreate_in = "ada/work"\n'
# A product sync with each of the three filters written out, which docs/sync.md shows byte for byte.
THREE_FILTERS = """\
format = 1

[product.coduck]
product = "5-work"

[product.coduck.filters]
state = ["todo", "in progress"]

[product.github]
repo = "acme/work"

[product.github.filters]
author = ["ada", "octocat"]

[sync.filters]
labels = { any = ["python"] }
"""
# The smallest project sync for issues in a folder of files.
PROJECT_FILES = FORMAT + PROJECT_FILES_TABLE + GITHUB_OF_PROJECT_FILES


class Case(NamedTuple):
    """A sync config and what the schema of format 1 says of it: no key for one it takes, or the key and the words
    of its refusal."""

    name: str
    text: str
    key: str | None = None
    words: str | None = None


class Unreadable(NamedTuple):
    """A text that is no TOML, with the line that its refusal names."""

    name: str
    text: str
    line: int


class Beyond(NamedTuple):
    """A sync config that the schema takes, the sync attributes this version is taken to build, and what the checks
    beyond the schema say of it: no key for one they take, or the key and the words of its refusal."""

    name: str
    text: str
    key: str | None = None
    words: str | None = None
    built: frozenset[str] = EVERY


class Meaning(NamedTuple):
    """A sync config, the sync attributes this version is taken to build, and the fields of the Config it gives,
    each by its name. A field of Row, Choice or Filter is given as a tuple of its values in their order."""

    name: str
    text: str
    gives: dict[str, object]
    built: frozenset[str] = EVERY


class Clash(NamedTuple):
    """A new sync config and one registered for the same local issue store, with the words of the first value the
    two map differently, or None where they map none differently."""

    name: str
    new: str
    other: str
    words: str | None


class Selected(NamedTuple):
    """A path, whether the pattern selects it and whether it lies in the archive."""

    path: str
    selected: bool
    archived: bool


class Paths(NamedTuple):
    """A pattern and an archive, each as a sync config holds it once its ~ is expanded, the folder the pattern
    starts from, and paths with what they are to the two."""

    name: str
    glob: str
    archive: str | None
    root: str
    paths: tuple[Selected, ...]


# The five examples of the design, under made up names.
EXAMPLES = (
    Case(
        "the smallest product sync, for issues in CoDuck",
        """\
format = 1

[product.coduck]
product = "3-coduck"

[product.github]
repo = "acme/coduck"
""",
    ),
    Case(
        "a product sync with all three filters and two attribute value mappings",
        """\
format = 1

[product.coduck]
product = "5-engine"
create_in = "9-triage"

[product.coduck.filters]
projects = { any = ["12-launch"] }

[product.github]
repo = "acme/engine"
username = "ada"
poll_interval = 120

[product.github.filters]
author = ["ada", "octocat"]

[sync]
excluded_fields = ["milestone", "comments"]
since = "2026-01-01"
text_merge = "confirm"

[sync.filters]
labels = { any = ["python"] }

[[sync.value_mappings.state]]
local = ["todo", "paused"]
github = "Todo"

[[sync.value_mappings.labels]]
local = "bug"
github = "defect"
""",
    ),
    Case(
        "a product sync for issues in a folder of files, which syncs four sync attributes",
        """\
format = 1

[product.files]
glob = "~/work/issues/*.md"
create_in = "~/work/issues/{number}-{slug}.md"

[product.github]
repo = "acme/work"

[sync]
fields = ["title", "text", "state", "labels"]
""",
    ),
    Case(
        "the smallest project sync, for a project in CoDuck",
        """\
format = 1

[project.coduck]
project = "12-launch"

[project.github]
project = "orgs/acme/projects/7"
create_in = "acme/launch"
""",
    ),
    Case(
        "a project sync for issues in a folder of files, with state words of its own",
        """\
format = 1

[project.files]
glob = "~/work/launch/*.md"
create_in = "~/work/launch/{number}-{slug}.md"
archive = "~/work/launch/archive"

[project.github]
project = "users/ada/projects/3"
create_in = "ada/work"

[[sync.value_mappings.state]]
local = "doing"
github = "In progress"

[[sync.value_mappings.state]]
local = "done"
github = "Done"
""",
    ),
)

EVERY_FILTER = """
[product.coduck.filters]
state = ["todo", "in progress"]
milestone = ["1.8.0"]
labels = { all = ["bug", "python"] }
assignees = { any = ["ada"] }
projects = { any = ["12-launch", "14-docs"] }

[product.github.filters]
state = ["Todo", "In progress"]
milestone = ["1.8.0", "2.0.0"]
labels = { any = ["defect"] }
assignees = { all = ["ada", "octocat"] }
projects = { all = ["orgs/acme/projects/7"] }
author = ["ada"]

[sync.filters]
state = ["todo"]
milestone = ["1.8.0"]
labels = { all = ["python"] }
assignees = { any = ["ada", "grace"] }
"""
EVERY_MAPPING = """
[[sync.value_mappings.state]]
local = ["paused"]
github = ["Blocked", "On hold"]

[[sync.value_mappings.labels]]
local = "bug"
github = "defect"

[[sync.value_mappings.labels]]
local = ["question", "ask"]
github = "help wanted"

[[sync.value_mappings.assignees]]
local = "grace"
github = "ghopper"

[[sync.value_mappings.milestone]]
local = "next"
github = "1.8.0"
"""

# More sync configs that the schema takes.
TAKEN = (
    Case("the least poll_interval", PRODUCT + "poll_interval = 60\n"),
    Case("another repository for a new twin", PRODUCT + 'create_in = "acme/triage"\n'),
    Case("every filter of every side, for CoDuck", PRODUCT + EVERY_FILTER),
    Case("each of the three filters written out, as the page on the sync shows them", THREE_FILTERS),
    Case("a local filter for files", PRODUCT_FILES + '\n[product.files.filters]\nstate = ["doing"]\nlabels = { any = ["bug"] }\n'),
    Case("a project sync with every key of the side of GitHub", PROJECT + 'username = "ada"\npoll_interval = 3600\n\n[project.github.filters]\nauthor = ["ada"]\n\n[project.coduck.filters]\nstate = ["todo"]\n'),
    Case("every sync attribute excluded", PRODUCT + '\n[sync]\nexcluded_fields = ["title", "text", "state", "labels", "assignees", "milestone", "projects", "comments"]\n'),
    Case("rows of every mapped sync attribute, a side as one value and as a list", PRODUCT + EVERY_MAPPING),
    Case("a text merged without a question", PRODUCT + '\n[sync]\ntext_merge = "auto"\n'),
    Case("a GitHub Project of a user", FORMAT + PROJECT_CODUCK + GITHUB_OF_PROJECT_FILES),
    Case("the sync table before the product, which TOML reads alike", 'format = 1\n\n[sync]\ntext_merge = "confirm"\n' + CODUCK + GITHUB),
)

# Sync configs that the schema takes and that say no more than a smaller one does: a whole number written with a
# fraction of zero, and a table or a list that holds nothing.
TAKEN_ALL_THE_SAME = (
    Case("the format written as 1.0", "format = 1.0\n" + CODUCK + GITHUB),
    Case("a poll_interval written as 60.0", PRODUCT + "poll_interval = 60.0\n"),
    Case("a sync table that holds nothing", PRODUCT + "\n[sync]\n"),
    Case("filters and mappings that hold nothing", PRODUCT + "\n[sync.filters]\n\n[sync.value_mappings]\n\n[product.coduck.filters]\n"),
    Case("no sync attribute in fields", PRODUCT + "\n[sync]\nfields = []\n"),
    Case("a mapping without rows", PRODUCT + "\n[sync.value_mappings]\nstate = []\n"),
)

# The sync configs that the schema refuses, each with the key and the words of its refusal. The first twelve are
# those the design names.
WRONG = (
    Case("a product and a project", PRODUCT + PROJECT_CODUCK + PROJECT_GITHUB, "", "a sync config holds one of product and project, and this one holds both"),
    Case("neither a product nor a project", FORMAT, "", "a sync config holds one of product and project, and this one holds neither"),
    Case("a project sync without create_in for GitHub", FORMAT + PROJECT_CODUCK + '\n[project.github]\nproject = "orgs/acme/projects/7"\n', "project.github.create_in", "project.github.create_in is missing"),
    Case("both coduck and files", FORMAT + CODUCK + FILES + GITHUB, "product", "product holds one of coduck and files, and this one holds both"),
    Case("files without create_in", FORMAT + '\n[product.files]\nglob = "~/work/issues/*.md"\n' + GITHUB_OF_FILES, "product.files.create_in", "product.files.create_in is missing"),
    Case(
        "files of a project without archive",
        FORMAT + '\n[project.files]\nglob = "~/work/launch/*.md"\ncreate_in = "~/work/launch/{number}-{slug}.md"\n' + GITHUB_OF_PROJECT_FILES,
        "project.files.archive",
        "project.files.archive is missing",
    ),
    Case("files of a product with archive", FORMAT + FILES + 'archive = "~/work/issues/archive"\n' + GITHUB_OF_FILES, "product.files.archive", f"product.files.archive {NO_KEY}"),
    Case("projects in the filter of both sides", PRODUCT + '\n[sync.filters]\nprojects = { any = ["12-launch"] }\n', "sync.filters.projects", f"sync.filters.projects {NO_KEY}"),
    Case("an attribute value mapping for title", PRODUCT + '\n[[sync.value_mappings.title]]\nlocal = "Fix"\ngithub = "Repair"\n', "sync.value_mappings.title", f"sync.value_mappings.title {NO_KEY}"),
    Case("all and any together", PRODUCT + '\n[sync.filters]\nlabels = { all = ["bug"], any = ["python"] }\n', "sync.filters.labels", "sync.filters.labels holds one of all and any, and this one holds both"),
    Case("a key the schema does not name", PRODUCT + 'colour = "green"\n', "product.github.colour", f"product.github.colour {NO_KEY}"),
    Case("another format", "format = 2\n" + CODUCK + GITHUB, "format", f"{NO_FORMAT}: 2"),
    Case("no format", CODUCK + GITHUB, "format", "format is missing"),
    Case("the format as a string", 'format = "1"\n' + CODUCK + GITHUB, "format", f'{NO_FORMAT}: "1"'),
    Case("the format as a yes", "format = true\n" + CODUCK + GITHUB, "format", f"{NO_FORMAT}: true"),
    Case("a key at the top that the schema does not name", 'format = 1\nname = "coduck"\n' + CODUCK + GITHUB, "name", f"name {NO_KEY}"),
    Case("two keys the schema does not name, of which the first in the file is named", "format = 1\nzeta = 1\nalpha = 2\n" + CODUCK + GITHUB, "zeta", f"zeta {NO_KEY}"),
    Case("no format and a key the schema does not name, of which the format is named", 'name = "coduck"\n' + CODUCK + GITHUB, "format", "format is missing"),
    Case("a product that is no table", 'format = 1\nproduct = "3-coduck"\n', "product", "product must be a table"),
    Case(
        "a wrong repository and a wrong text_merge, of which the repository is named, wherever the file has it",
        'format = 1\n\n[sync]\ntext_merge = "ask"\n' + CODUCK + '\n[product.github]\nrepo = "coduck"\n',
        "product.github.repo",
        f'product.github.repo {NO_REPO}: "coduck"',
    ),
    Case(
        "a login that is empty and a key the schema does not name, of which the key is named",
        PRODUCT + 'username = ""\ncolour = "green"\n',
        "product.github.colour",
        f"product.github.colour {NO_KEY}",
    ),
    Case("neither coduck nor files", FORMAT + GITHUB, "product", "product holds one of coduck and files, and this one holds neither"),
    Case("a project with both coduck and files", FORMAT + PROJECT_CODUCK + PROJECT_FILES_TABLE + PROJECT_GITHUB, "project", "project holds one of coduck and files, and this one holds both"),
    Case("no side of GitHub", FORMAT + CODUCK, "product.github", "product.github is missing"),
    Case("a product sync without a repository", FORMAT + CODUCK + '\n[product.github]\nusername = "ada"\n', "product.github.repo", "product.github.repo is missing"),
    Case("a repository without a slash", FORMAT + CODUCK + '\n[product.github]\nrepo = "coduck"\n', "product.github.repo", f'product.github.repo {NO_REPO}: "coduck"'),
    Case("a repository with a path after its name", FORMAT + CODUCK + '\n[product.github]\nrepo = "acme/coduck/issues"\n', "product.github.repo", f'product.github.repo {NO_REPO}: "acme/coduck/issues"'),
    Case("a repository with a blank in it", FORMAT + CODUCK + '\n[product.github]\nrepo = "acme/co duck"\n', "product.github.repo", f'product.github.repo {NO_REPO}: "acme/co duck"'),
    Case("a repository that is a number", FORMAT + CODUCK + "\n[product.github]\nrepo = 7\n", "product.github.repo", f"product.github.repo {NO_REPO}: 7"),
    Case("a repository for a new twin as an address", PRODUCT + 'create_in = "https://github.com/acme/triage"\n', "product.github.create_in", f'product.github.create_in {NO_REPO}: "https://github.com/acme/triage"'),
    Case("a login that is empty", PRODUCT + 'username = ""\n', "product.github.username", f"product.github.username {EMPTY}"),
    Case("a poll_interval below 60", PRODUCT + "poll_interval = 59\n", "product.github.poll_interval", f"product.github.poll_interval {NO_INTERVAL}: 59"),
    Case("a poll_interval with a fraction", PRODUCT + "poll_interval = 90.5\n", "product.github.poll_interval", f"product.github.poll_interval {NO_INTERVAL}: 90.5"),
    Case("a poll_interval as a string", PRODUCT + 'poll_interval = "300"\n', "product.github.poll_interval", f'product.github.poll_interval {NO_INTERVAL}: "300"'),
    Case("a poll_interval as a yes", PRODUCT + "poll_interval = true\n", "product.github.poll_interval", f"product.github.poll_interval {NO_INTERVAL}: true"),
    Case("a product without a name", FORMAT + '\n[product.coduck]\nproduct = ""\n' + GITHUB, "product.coduck.product", f"product.coduck.product {EMPTY}"),
    Case("the side of CoDuck without its product", FORMAT + '\n[product.coduck]\ncreate_in = "9-triage"\n' + GITHUB, "product.coduck.product", "product.coduck.product is missing"),
    Case("a product for a new local issue in a project sync", FORMAT + PROJECT_CODUCK + 'create_in = "9-triage"\n' + PROJECT_GITHUB, "project.coduck.create_in", f"project.coduck.create_in {NO_KEY}"),
    Case("the side of CoDuck of a project sync without its project", FORMAT + '\n[project.coduck]\nproduct = "3-coduck"\n' + PROJECT_GITHUB, "project.coduck.project", "project.coduck.project is missing"),
    Case("a pattern that is empty", FORMAT + '\n[product.files]\nglob = ""\ncreate_in = "~/work/issues/{number}.md"\n' + GITHUB_OF_FILES, "product.files.glob", f"product.files.glob {EMPTY}"),
    Case("a GitHub Project without its owner's kind", FORMAT + PROJECT_CODUCK + '\n[project.github]\nproject = "acme/projects/7"\ncreate_in = "acme/launch"\n', "project.github.project", f'project.github.project {NO_PROJECT}: "acme/projects/7"'),
    Case("a GitHub Project with the number 0", FORMAT + PROJECT_CODUCK + '\n[project.github]\nproject = "orgs/acme/projects/0"\ncreate_in = "acme/launch"\n', "project.github.project", f'project.github.project {NO_PROJECT}: "orgs/acme/projects/0"'),
    Case(
        "a GitHub Project as its address",
        FORMAT + PROJECT_CODUCK + '\n[project.github]\nproject = "https://github.com/orgs/acme/projects/7"\ncreate_in = "acme/launch"\n',
        "project.github.project",
        f'project.github.project {NO_PROJECT}: "https://github.com/orgs/acme/projects/7"',
    ),
    Case("a key of the sync table that the schema does not name", PRODUCT + "\n[sync]\ninterval = 300\n", "sync.interval", f"sync.interval {NO_KEY}"),
    Case("fields with a sync attribute twice", PRODUCT + '\n[sync]\nfields = ["title", "text", "title"]\n', "sync.fields", 'sync.fields names "title" twice'),
    Case("fields with a word that is no sync attribute", PRODUCT + '\n[sync]\nfields = ["title", "author"]\n', "sync.fields.2", f'sync.fields.2 {NO_FIELD}: "author"'),
    Case("fields that are one word", PRODUCT + '\n[sync]\nfields = "title"\n', "sync.fields", "sync.fields must be a list of sync attributes"),
    Case("excluded_fields with a word that is no sync attribute", PRODUCT + '\n[sync]\nexcluded_fields = ["twin"]\n', "sync.excluded_fields.1", f'sync.excluded_fields.1 {NO_FIELD}: "twin"'),
    Case("a since that is no day of the calendar", PRODUCT + '\n[sync]\nsince = "2026-02-30"\n', "sync.since", f'sync.since {NO_DATE}: "2026-02-30"'),
    Case("a since in words", PRODUCT + '\n[sync]\nsince = "yesterday"\n', "sync.since", f'sync.since {NO_DATE}: "yesterday"'),
    Case("a since without its hyphens", PRODUCT + '\n[sync]\nsince = "20260101"\n', "sync.since", f'sync.since {NO_DATE}: "20260101"'),
    Case("a since with a time", PRODUCT + '\n[sync]\nsince = "2026-01-01T00:00:00"\n', "sync.since", f'sync.since {NO_DATE}: "2026-01-01T00:00:00"'),
    Case("a since as a date of TOML, without quotes", PRODUCT + "\n[sync]\nsince = 2026-01-01\n", "sync.since", f"sync.since {NO_DATE}: 2026-01-01"),
    Case("a text_merge of another word", PRODUCT + '\n[sync]\ntext_merge = "ask"\n', "sync.text_merge", 'sync.text_merge must be "auto" or "confirm": "ask"'),
    Case("a list of values with a value twice", PRODUCT + '\n[sync.filters]\nstate = ["todo", "paused", "todo"]\n', "sync.filters.state", 'sync.filters.state names "todo" twice'),
    Case("a list of values that is empty", PRODUCT + "\n[sync.filters]\nmilestone = []\n", "sync.filters.milestone", "sync.filters.milestone must hold at least one value"),
    Case("a list of values with an empty value", PRODUCT + '\n[sync.filters]\nstate = ["todo", ""]\n', "sync.filters.state.2", f"sync.filters.state.2 {EMPTY}"),
    Case("a list of values with a number", PRODUCT + "\n[product.github.filters]\nauthor = [7]\n", "product.github.filters.author.1", f"product.github.filters.author.1 {EMPTY}"),
    Case("values that are one word", PRODUCT + '\n[sync.filters]\nstate = "todo"\n', "sync.filters.state", "sync.filters.state must be a list of values"),
    Case("labels of a filter as a list", PRODUCT + '\n[sync.filters]\nlabels = ["bug"]\n', "sync.filters.labels", "sync.filters.labels must be a table"),
    Case("neither all nor any", PRODUCT + "\n[sync.filters]\nassignees = {}\n", "sync.filters.assignees", "sync.filters.assignees holds one of all and any, and this one holds neither"),
    Case("another word than all and any", PRODUCT + '\n[sync.filters]\nlabels = { none = ["bug"] }\n', "sync.filters.labels.none", f"sync.filters.labels.none {NO_KEY}"),
    Case("any with a value twice", PRODUCT + '\n[sync.filters]\nlabels = { any = ["bug", "bug"] }\n', "sync.filters.labels.any", 'sync.filters.labels.any names "bug" twice'),
    Case("an author in the local filter", PRODUCT + '\n[product.coduck.filters]\nauthor = ["ada"]\n', "product.coduck.filters.author", f"product.coduck.filters.author {NO_KEY}"),
    Case("an author in the filter of both sides", PRODUCT + '\n[sync.filters]\nauthor = ["ada"]\n', "sync.filters.author", f"sync.filters.author {NO_KEY}"),
    Case("projects in the local filter for files", PRODUCT_FILES + '\n[product.files.filters]\nprojects = { any = ["12-launch"] }\n', "product.files.filters.projects", f"product.files.filters.projects {NO_KEY}"),
    Case("filters that are a list", PRODUCT + '\n[sync]\nfilters = ["todo"]\n', "sync.filters", "sync.filters must be a table"),
    Case("a row without the side of GitHub", PRODUCT + '\n[[sync.value_mappings.state]]\nlocal = "paused"\n', "sync.value_mappings.state.1.github", "sync.value_mappings.state.1.github is missing"),
    Case("a row with an empty value", PRODUCT + '\n[[sync.value_mappings.labels]]\nlocal = ""\ngithub = "defect"\n', "sync.value_mappings.labels.1.local", f"sync.value_mappings.labels.1.local {NO_SIDE}"),
    Case(
        "a second row with a value twice on one side",
        PRODUCT + '\n[[sync.value_mappings.state]]\nlocal = "paused"\ngithub = "Blocked"\n\n[[sync.value_mappings.state]]\nlocal = "todo"\ngithub = ["Todo", "Todo"]\n',
        "sync.value_mappings.state.2.github",
        f"sync.value_mappings.state.2.github {NO_SIDE}",
    ),
    Case("a row with a side that holds no value", PRODUCT + '\n[[sync.value_mappings.milestone]]\nlocal = []\ngithub = "1.8.0"\n', "sync.value_mappings.milestone.1.local", f"sync.value_mappings.milestone.1.local {NO_SIDE}"),
    Case("a row with a side that is a number", PRODUCT + '\n[[sync.value_mappings.milestone]]\nlocal = "next"\ngithub = 2\n', "sync.value_mappings.milestone.1.github", f"sync.value_mappings.milestone.1.github {NO_SIDE}"),
    Case(
        "a row with a key the schema does not name",
        PRODUCT + '\n[[sync.value_mappings.state]]\nlocal = "paused"\ngithub = "Blocked"\nnote = "ours"\n',
        "sync.value_mappings.state.1.note",
        f"sync.value_mappings.state.1.note {NO_KEY}",
    ),
    Case("rows written as one table", PRODUCT + '\n[sync.value_mappings.state]\nlocal = "paused"\ngithub = "Blocked"\n', "sync.value_mappings.state", "sync.value_mappings.state must be a list of rows"),
    Case("a row that is a word", PRODUCT + '\n[sync.value_mappings]\nlabels = ["bug"]\n', "sync.value_mappings.labels.1", "sync.value_mappings.labels.1 must be a table"),
)

# The twelve wrong sync configs that the design names, by their names in WRONG.
NAMED_BY_THE_DESIGN = (
    "a product and a project",
    "neither a product nor a project",
    "a project sync without create_in for GitHub",
    "both coduck and files",
    "files without create_in",
    "files of a project without archive",
    "files of a product with archive",
    "projects in the filter of both sides",
    "an attribute value mapping for title",
    "all and any together",
    "a key the schema does not name",
    "another format",
)

UNREADABLE = (
    Unreadable("a table whose name is not closed", 'format = 1\n\n[product.coduck\nproduct = "3-coduck"\n', 3),
    Unreadable("a key written twice", "format = 1\nformat = 1\n", 2),
    Unreadable("a key without a value", "format = 1\n\n[product.coduck]\nproduct =\n", 4),
    Unreadable("a string that is not closed, at the end of the text", 'format = 1\n\n[product.coduck]\nproduct = "3-coduck', 4),
    Unreadable("a list that is not closed, at the end of the text", 'format = 1\n\n[sync]\nfields = ["title",\n', 4),
)

STATE_ROW = '\n[[sync.value_mappings.state]]\nlocal = "doing"\ngithub = "In progress"\n'
MILESTONE_IN_FIELDS = '\n[sync]\nfields = ["title", "text", "milestone"]\n'

BEYOND = (
    # Rule 621.
    Beyond(
        "a local value in two rows",
        PRODUCT + '\n[[sync.value_mappings.state]]\nlocal = ["todo", "paused"]\ngithub = "Todo"\n\n[[sync.value_mappings.state]]\nlocal = "paused"\ngithub = "Blocked"\n',
        "sync.value_mappings.state.2.local",
        f'sync.value_mappings.state.2.local: "paused" stands in row 1 as well, {ONE_ROW}',
    ),
    Beyond(
        "a value of GitHub in three rows, of which the second is named",
        PRODUCT
        + '\n[[sync.value_mappings.labels]]\nlocal = "bug"\ngithub = "defect"\n\n[[sync.value_mappings.labels]]\nlocal = "flaw"\ngithub = ["broken", "defect"]\n'
        + '\n[[sync.value_mappings.labels]]\nlocal = "fault"\ngithub = "defect"\n',
        "sync.value_mappings.labels.2.github",
        f'sync.value_mappings.labels.2.github: "defect" stands in row 1 as well, {ONE_ROW}',
    ),
    Beyond("one word on both sides of a row", PRODUCT + '\n[[sync.value_mappings.labels]]\nlocal = "bug"\ngithub = "bug"\n'),
    Beyond("one word on the two sides of two rows", PRODUCT + '\n[[sync.value_mappings.labels]]\nlocal = "bug"\ngithub = "defect"\n\n[[sync.value_mappings.labels]]\nlocal = "defect"\ngithub = "flaw"\n'),
    Beyond("one word in the rows of two sync attributes", PRODUCT + '\n[[sync.value_mappings.labels]]\nlocal = "ada"\ngithub = "defect"\n\n[[sync.value_mappings.assignees]]\nlocal = "ada"\ngithub = "alovelace"\n'),
    # Rule 621 with rules 810 and 811: a label and an assignee are one value in every case.
    Beyond(
        "a local label in two rows, in two cases",
        PRODUCT + '\n[[sync.value_mappings.labels]]\nlocal = "bug"\ngithub = "defect"\n\n[[sync.value_mappings.labels]]\nlocal = "Bug"\ngithub = "flaw"\n',
        "sync.value_mappings.labels.2.local",
        f'sync.value_mappings.labels.2.local: "Bug" stands in row 1 as well, as "bug", {SAME_VALUE}, {ONE_ROW}',
    ),
    Beyond(
        "a label of GitHub in two rows, in two cases",
        PRODUCT + '\n[[sync.value_mappings.labels]]\nlocal = "bug"\ngithub = ["defect", "Kind/Bug"]\n\n[[sync.value_mappings.labels]]\nlocal = "flaw"\ngithub = "kind/bug"\n',
        "sync.value_mappings.labels.2.github",
        f'sync.value_mappings.labels.2.github: "kind/bug" stands in row 1 as well, as "Kind/Bug", {SAME_VALUE}, {ONE_ROW}',
    ),
    Beyond(
        "a local assignee in two rows, in two cases",
        PRODUCT + '\n[[sync.value_mappings.assignees]]\nlocal = "Grace"\ngithub = "ghopper"\n\n[[sync.value_mappings.assignees]]\nlocal = ["hopper", "grace"]\ngithub = "grace-h"\n',
        "sync.value_mappings.assignees.2.local",
        f'sync.value_mappings.assignees.2.local: "grace" stands in row 1 as well, as "Grace", {SAME_VALUE}, {ONE_ROW}',
    ),
    Beyond(
        "a login in two rows, in two cases",
        PRODUCT + '\n[[sync.value_mappings.assignees]]\nlocal = "grace"\ngithub = "ghopper"\n\n[[sync.value_mappings.assignees]]\nlocal = "hopper"\ngithub = "GHopper"\n',
        "sync.value_mappings.assignees.2.github",
        f'sync.value_mappings.assignees.2.github: "GHopper" stands in row 1 as well, as "ghopper", {SAME_VALUE}, {ONE_ROW}',
    ),
    Beyond("a label in two cases on one side of one row, which names one value twice", PRODUCT + '\n[[sync.value_mappings.labels]]\nlocal = ["bug", "Bug"]\ngithub = "defect"\n'),
    Beyond("a label in two cases on the two sides of a row", PRODUCT + '\n[[sync.value_mappings.labels]]\nlocal = "Bug"\ngithub = "bug"\n'),
    Beyond("a milestone in two rows, in two cases, is two milestones", PRODUCT + '\n[[sync.value_mappings.milestone]]\nlocal = "next"\ngithub = "1.8.0"\n\n[[sync.value_mappings.milestone]]\nlocal = "Next"\ngithub = "2.0.0-RC"\n\n[[sync.value_mappings.milestone]]\nlocal = "later"\ngithub = "2.0.0-rc"\n'),
    Beyond("an issue status in two rows, in two cases, is two issue statuses", PRODUCT + '\n[[sync.value_mappings.state]]\nlocal = "todo"\ngithub = "Blocked"\n\n[[sync.value_mappings.state]]\nlocal = "paused"\ngithub = "blocked"\n'),
    Beyond("a state of files in two rows, in two cases, is two states", PRODUCT_FILES + '\n[[sync.value_mappings.state]]\nlocal = "doing"\ngithub = "In progress"\n\n[[sync.value_mappings.state]]\nlocal = "Doing"\ngithub = "In review"\n'),
    # Rule 622.
    Beyond("a state of a row that is none of CoDuck's, for CoDuck", PRODUCT + STATE_ROW, "sync.value_mappings.state.1.local", f'sync.value_mappings.state.1.local: "doing" {NO_STATE}'),
    Beyond(
        "the second state of a second row that is none of CoDuck's, in a project sync for CoDuck",
        PROJECT + '\n[[sync.value_mappings.state]]\nlocal = "paused"\ngithub = "Blocked"\n\n[[sync.value_mappings.state]]\nlocal = ["complete", "done"]\ngithub = "Done"\n',
        "sync.value_mappings.state.2.local",
        f'sync.value_mappings.state.2.local: "done" {NO_STATE}',
    ),
    Beyond("a state of CoDuck in another case", PRODUCT + '\n[[sync.value_mappings.state]]\nlocal = "Todo"\ngithub = "Todo"\n', "sync.value_mappings.state.1.local", f'sync.value_mappings.state.1.local: "Todo" {NO_STATE}'),
    Beyond("each of the seven states in a row, for CoDuck", PRODUCT + '\n[[sync.value_mappings.state]]\nlocal = ["inbox", "proposed", "todo", "in progress", "paused", "complete", "cancelled"]\ngithub = "Todo"\n'),
    Beyond("a state word of its own, for files", PRODUCT_FILES + STATE_ROW),
    Beyond("an issue status that GitHub's API does not name, which only the repository can say", PRODUCT + '\n[[sync.value_mappings.state]]\nlocal = "paused"\ngithub = "Blocked"\n'),
    # A path of a sync config for files starts at the root folder once its ~ is the home folder.
    Beyond(
        "a pattern from the folder a command runs in",
        FORMAT + '\n[product.files]\nglob = "issues/*.md"\ncreate_in = "issues/{number}-{slug}.md"\n' + GITHUB_OF_FILES,
        "product.files.glob",
        f'product.files.glob {NO_ROOT}: "issues/*.md"',
    ),
    Beyond(
        "a pattern from the folder a command runs in, written with a dot",
        FORMAT + '\n[product.files]\nglob = "./issues/*.md"\ncreate_in = "~/issues/{number}-{slug}.md"\n' + GITHUB_OF_FILES,
        "product.files.glob",
        f'product.files.glob {NO_ROOT}: "./issues/*.md"',
    ),
    Beyond(
        "a pattern from the home folder of a user by name, which only the system can find",
        FORMAT + '\n[product.files]\nglob = "~ada/work/issues/*.md"\ncreate_in = "~ada/work/issues/{number}-{slug}.md"\n' + GITHUB_OF_FILES,
        "product.files.glob",
        f'product.files.glob {NO_ROOT}: "~ada/work/issues/*.md"',
    ),
    Beyond(
        "a path for new files from the folder a command runs in, which is named before the pattern is asked about it",
        FORMAT + '\n[product.files]\nglob = "~/work/issues/*.md"\ncreate_in = "work/issues/{number}-{slug}.md"\n' + GITHUB_OF_FILES,
        "product.files.create_in",
        f'product.files.create_in {NO_ROOT}: "work/issues/{{number}}-{{slug}}.md"',
    ),
    Beyond(
        "an archive from the folder a command runs in",
        FORMAT + '\n[project.files]\nglob = "~/work/launch/*.md"\ncreate_in = "~/work/launch/{number}-{slug}.md"\narchive = "archive"\n' + GITHUB_OF_PROJECT_FILES,
        "project.files.archive",
        f'project.files.archive {NO_ROOT}: "archive"',
    ),
    # Rule 623.
    Beyond(
        "a path for new files without a number and without words",
        FORMAT + '\n[product.files]\nglob = "~/work/issues/*.md"\ncreate_in = "~/work/issues/new.md"\n' + GITHUB_OF_FILES,
        "product.files.create_in",
        f"product.files.create_in {NO_NUMBER}",
    ),
    Beyond(
        "a path for new files with the words of a title and without a number, in a project sync",
        FORMAT + '\n[project.files]\nglob = "~/work/launch/*.md"\ncreate_in = "~/work/launch/issue-{slug}.md"\narchive = "~/work/launch/archive"\n' + GITHUB_OF_PROJECT_FILES,
        "project.files.create_in",
        f"project.files.create_in {NO_NUMBER}",
    ),
    Beyond(
        "a path for new files without a number in another folder than the pattern's, which is named for the number",
        FORMAT + '\n[product.files]\nglob = "~/work/issues/*.md"\ncreate_in = "~/work/new/{slug}.md"\n' + GITHUB_OF_FILES,
        "product.files.create_in",
        f"product.files.create_in {NO_NUMBER}",
    ),
    Beyond(
        "a path for new files in another folder than the pattern's",
        FORMAT + '\n[product.files]\nglob = "~/work/issues/*.md"\ncreate_in = "~/work/new/{number}-{slug}.md"\n' + GITHUB_OF_FILES,
        "product.files.create_in",
        "product.files.create_in makes a path as /home/ada/work/new/1-words.md, which product.files.glob does not match",
    ),
    Beyond(
        "a path for new files with another ending than the pattern's",
        FORMAT + '\n[product.files]\nglob = "~/work/issues/*.md"\ncreate_in = "~/work/issues/{number}-{slug}.txt"\n' + GITHUB_OF_FILES,
        "product.files.create_in",
        "product.files.create_in makes a path as /home/ada/work/issues/1-words.txt, which product.files.glob does not match",
    ),
    Beyond(
        "a path for new files one folder below the pattern",
        FORMAT + '\n[product.files]\nglob = "~/work/issues/*.md"\ncreate_in = "~/work/issues/{slug}/{number}.md"\n' + GITHUB_OF_FILES,
        "product.files.create_in",
        "product.files.create_in makes a path as /home/ada/work/issues/words/1.md, which product.files.glob does not match",
    ),
    Beyond(
        "a path for new files whose name starts with a dot, which a star does not match",
        FORMAT + '\n[product.files]\nglob = "~/work/issues/*.md"\ncreate_in = "~/work/issues/.{number}-{slug}.md"\n' + GITHUB_OF_FILES,
        "product.files.create_in",
        "product.files.create_in makes a path as /home/ada/work/issues/.1-words.md, which product.files.glob does not match",
    ),
    Beyond(
        "a path for new files that the pattern matches and that lies in the archive",
        FORMAT + '\n[project.files]\nglob = "~/work/launch/*/*.md"\ncreate_in = "~/work/launch/archive/{number}-{slug}.md"\narchive = "~/work/launch/archive"\n' + GITHUB_OF_PROJECT_FILES,
        "project.files.create_in",
        "project.files.create_in makes a path as /home/ada/work/launch/archive/1-words.md, which lies in project.files.archive",
    ),
    Beyond(
        "a path for new files two folders into the archive",
        FORMAT + '\n[project.files]\nglob = "~/work/*/*/*/*.md"\ncreate_in = "~/work/launch/old/2026/{number}.md"\narchive = "~/work/launch"\n' + GITHUB_OF_PROJECT_FILES,
        "project.files.create_in",
        "project.files.create_in makes a path as /home/ada/work/launch/old/2026/1.md, which lies in project.files.archive",
    ),
    Beyond(
        "an archive under the pattern, and a path for new files in a folder beside it",
        FORMAT + '\n[project.files]\nglob = "~/work/launch/*/*.md"\ncreate_in = "~/work/launch/open/{number}-{slug}.md"\narchive = "~/work/launch/archive"\n' + GITHUB_OF_PROJECT_FILES,
    ),
    Beyond(
        "a pattern with a question mark and a set of characters, which every number and every title fits",
        FORMAT + '\n[product.files]\nglob = "~/work/issue?/[0-9]*-*.md"\ncreate_in = "~/work/issues/{number}-{slug}.md"\n' + GITHUB_OF_FILES,
    ),
    Beyond(
        "a pattern that asks for a letter after the number, which a title without one does not give",
        FORMAT + '\n[product.files]\nglob = "~/work/issues/[0-9]*-[a-z]*.md"\ncreate_in = "~/work/issues/{number}-{slug}.md"\n' + GITHUB_OF_FILES,
        "product.files.create_in",
        f"product.files.create_in makes a path as /home/ada/work/issues/1-.md {NO_WORDS}, which product.files.glob does not match",
    ),
    Beyond(
        "the words of a title as a folder, which a title without words does not give",
        FORMAT + '\n[project.files]\nglob = "~/work/launch/*/*.md"\ncreate_in = "~/work/launch/{slug}/{number}.md"\narchive = "~/work/launch/archive"\n' + GITHUB_OF_PROJECT_FILES,
        "project.files.create_in",
        f"project.files.create_in makes a path as /home/ada/work/launch/1.md {NO_WORDS}, which project.files.glob does not match",
    ),
    Beyond(
        "a pattern that asks for a name that starts with no digit, which a title of digits does not give",
        FORMAT + '\n[product.files]\nglob = "~/work/issues/[!0-9]*.md"\ncreate_in = "~/work/issues/{slug}-{number}.md"\n' + GITHUB_OF_FILES,
        "product.files.create_in",
        f"product.files.create_in makes a path as /home/ada/work/issues/2026-1.md {DIGITS}, which product.files.glob does not match",
    ),
    Beyond(
        "a pattern that takes a number of one digit alone",
        FORMAT + '\n[product.files]\nglob = "~/work/issues/?-*.md"\ncreate_in = "~/work/issues/{number}-{slug}.md"\n' + GITHUB_OF_FILES,
        "product.files.create_in",
        "product.files.create_in makes a path as /home/ada/work/issues/1234567-words.md, which product.files.glob does not match",
    ),
    Beyond(
        "a path for new files that lies in the archive for a title of digits alone",
        FORMAT + '\n[project.files]\nglob = "~/work/launch/*/*.md"\ncreate_in = "~/work/launch/in-{slug}/{number}.md"\narchive = "~/work/launch/in-2026"\n' + GITHUB_OF_PROJECT_FILES,
        "project.files.create_in",
        f"project.files.create_in makes a path as /home/ada/work/launch/in-2026/1.md {DIGITS}, which lies in project.files.archive",
    ),
    Beyond("a pattern and a path that start in no home folder", FORMAT + '\n[product.files]\nglob = "/srv/issues/*.md"\ncreate_in = "/srv/issues/{number}.md"\n' + GITHUB_OF_FILES),
    # Rule 624.
    Beyond(
        "comments in fields, for files",
        PRODUCT_FILES + '\n[sync]\nfields = ["title", "comments"]\n',
        "sync.fields.2",
        "sync.fields.2: comments are not synced for files, since a file has no threads",
    ),
    Beyond(
        "comments in fields of a project sync for files, in a version that does not build them",
        PROJECT_FILES + '\n[sync]\nfields = ["comments"]\n',
        "sync.fields.1",
        "sync.fields.1: comments are not synced for files, since a file has no threads",
        FIRST,
    ),
    Beyond("comments in excluded_fields, for files", PRODUCT_FILES + '\n[sync]\nexcluded_fields = ["comments"]\n'),
    Beyond("comments in fields, for CoDuck", PRODUCT + '\n[sync]\nfields = ["title", "comments"]\n'),
    # Rule 625.
    Beyond("a sync attribute in fields that this version does not build", PRODUCT + MILESTONE_IN_FIELDS, "sync.fields.3", f"sync.fields.3: {NOT_YET} milestone yet", FIRST),
    Beyond(
        "a sync attribute in fields and in excluded_fields that this version does not build",
        PRODUCT + '\n[sync]\nfields = ["assignees"]\nexcluded_fields = ["assignees"]\n',
        "sync.fields.1",
        f"sync.fields.1: {NOT_YET} assignees yet",
        FIRST,
    ),
    Beyond("projects in fields of a product sync, in a version that does not build them", PRODUCT + '\n[sync]\nfields = ["title", "projects"]\n', "sync.fields.2", f"sync.fields.2: {NOT_YET} projects yet", FIRST),
    Beyond("a sync attribute in the filter of both sides that this version does not build", PRODUCT + '\n[sync.filters]\nlabels = { any = ["bug"] }\nassignees = { any = ["ada"] }\n', "sync.filters.assignees", f"sync.filters.assignees: {NOT_YET} assignees yet", FIRST),
    Beyond("a sync attribute in the local filter that this version does not build", PRODUCT + '\n[product.coduck.filters]\nprojects = { any = ["12-launch"] }\n', "product.coduck.filters.projects", f"product.coduck.filters.projects: {NOT_YET} projects yet", FIRST),
    Beyond("a sync attribute in the local filter for files that this version does not build", PRODUCT_FILES + '\n[product.files.filters]\nmilestone = ["1.8.0"]\n', "product.files.filters.milestone", f"product.files.filters.milestone: {NOT_YET} milestone yet", FIRST),
    Beyond("a sync attribute in the GitHub filter that this version does not build", PRODUCT + '\n[product.github.filters]\nmilestone = ["1.8.0"]\n', "product.github.filters.milestone", f"product.github.filters.milestone: {NOT_YET} milestone yet", FIRST),
    Beyond("a sync attribute in a mapping that this version does not build", PRODUCT + '\n[[sync.value_mappings.assignees]]\nlocal = "grace"\ngithub = "ghopper"\n', "sync.value_mappings.assignees", f"sync.value_mappings.assignees: {NOT_YET} assignees yet", FIRST),
    Beyond("a mapping without rows of a sync attribute that this version does not build", PRODUCT + "\n[sync.value_mappings]\nmilestone = []\n", "sync.value_mappings.milestone", f"sync.value_mappings.milestone: {NOT_YET} milestone yet", FIRST),
    Beyond("fields, filters and a mapping of nothing built, of which fields is named", PRODUCT + '\n[sync]\nfields = ["title"]\n\n[sync.filters]\nstate = ["todo"]\n' + '\n[[sync.value_mappings.labels]]\nlocal = "bug"\ngithub = "defect"\n', "sync.fields.1", f"sync.fields.1: {NOT_YET} title yet", frozenset()),
    Beyond("a version that builds nothing and a sync config that names nothing", PRODUCT, None, None, frozenset()),
    Beyond("a sync attribute in excluded_fields that this version does not build", PRODUCT + '\n[sync]\nexcluded_fields = ["milestone", "comments"]\n', None, None, FIRST),
    Beyond("an author in the GitHub filter, which is no sync attribute", PRODUCT + '\n[product.github.filters]\nauthor = ["ada"]\n', None, None, frozenset()),
    Beyond(
        "fields, filters and mappings of what this version builds",
        PRODUCT + '\n[sync]\nfields = ["title", "text", "state", "labels"]\n\n[sync.filters]\nstate = ["todo"]\nlabels = { any = ["bug"] }\n' + '\n[[sync.value_mappings.labels]]\nlocal = "bug"\ngithub = "defect"\n',
        None,
        None,
        FIRST,
    ),
)

NO_FILTER = (None, None, None, None, None, None)
NO_ROWS = {"state": (), "labels": (), "assignees": (), "milestone": ()}

MEANINGS = (
    Meaning(
        "the smallest product sync",
        EXAMPLES[0].text,
        {
            "root": "product",
            "store": "coduck",
            "product": "3-coduck",
            "project": None,
            "create_product": "3-coduck",
            "glob": None,
            "create_path": None,
            "archive": None,
            "repo": "acme/coduck",
            "github_project": None,
            "create_repo": "acme/coduck",
            "username": None,
            "poll_interval": 300,
            "fields": EVERY - {"projects"},
            "rows": NO_ROWS,
            "both": NO_FILTER,
            "local": NO_FILTER,
            "github": NO_FILTER,
            "since": None,
            "text_merge": "auto",
        },
    ),
    Meaning(
        "a product sync with all three filters and two attribute value mappings",
        EXAMPLES[1].text,
        {
            "root": "product",
            "store": "coduck",
            "product": "5-engine",
            "create_product": "9-triage",
            "repo": "acme/engine",
            "create_repo": "acme/engine",
            "username": "ada",
            "poll_interval": 120,
            "fields": frozenset({"title", "text", "state", "labels", "assignees"}),
            "rows": NO_ROWS | {"state": ((("todo", "paused"), ("Todo",)),), "labels": ((("bug",), ("defect",)),)},
            "both": (None, None, (False, ("python",)), None, None, None),
            "local": (None, None, None, None, (False, ("12-launch",)), None),
            "github": (None, None, None, None, None, ("ada", "octocat")),
            "since": datetime.date(2026, 1, 1),
            "text_merge": "confirm",
        },
    ),
    Meaning(
        "a product sync for files",
        EXAMPLES[2].text,
        {
            "root": "product",
            "store": "files",
            "product": None,
            "project": None,
            "create_product": None,
            "glob": "/home/ada/work/issues/*.md",
            "create_path": "/home/ada/work/issues/{number}-{slug}.md",
            "archive": None,
            "repo": "acme/work",
            "create_repo": "acme/work",
            "fields": frozenset({"title", "text", "state", "labels"}),
            "local": NO_FILTER,
        },
    ),
    Meaning(
        "the smallest project sync",
        EXAMPLES[3].text,
        {
            "root": "project",
            "store": "coduck",
            "product": None,
            "project": "12-launch",
            "create_product": None,
            "repo": None,
            "github_project": "orgs/acme/projects/7",
            "create_repo": "acme/launch",
            "poll_interval": 300,
            "fields": EVERY,
        },
    ),
    Meaning(
        "a project sync for files",
        EXAMPLES[4].text,
        {
            "root": "project",
            "store": "files",
            "project": None,
            "glob": "/home/ada/work/launch/*.md",
            "create_path": "/home/ada/work/launch/{number}-{slug}.md",
            "archive": "/home/ada/work/launch/archive",
            "github_project": "users/ada/projects/3",
            "create_repo": "ada/work",
            "fields": EVERY - {"comments"},
            "rows": NO_ROWS | {"state": ((("doing",), ("In progress",)), (("done",), ("Done",)))},
        },
    ),
    Meaning("fields without excluded_fields", PRODUCT + '\n[sync]\nfields = ["title", "text", "state"]\nexcluded_fields = ["state", "milestone"]\n', {"fields": frozenset({"title", "text"})}),
    Meaning("fields left out, in a version that builds four sync attributes", PRODUCT, {"fields": FIRST}, FIRST),
    Meaning("fields left out, for files", PRODUCT_FILES, {"fields": EVERY - {"comments", "projects"}}),
    Meaning("fields left out of a project sync for CoDuck, with one excluded", PROJECT + '\n[sync]\nexcluded_fields = ["comments"]\n', {"fields": EVERY - {"comments"}}),
    Meaning("projects in fields of a product sync, which syncs none", PRODUCT + '\n[sync]\nfields = ["title", "projects"]\n', {"fields": frozenset({"title"})}),
    Meaning("no sync attribute in fields", PRODUCT + "\n[sync]\nfields = []\n", {"fields": frozenset()}),
    Meaning("another repository for a new twin", PRODUCT + 'create_in = "acme/triage"\n', {"repo": "acme/coduck", "create_repo": "acme/triage"}),
    Meaning("a poll_interval written as 60.0", PRODUCT + "poll_interval = 60.0\n", {"poll_interval": 60}),
    Meaning("a text merged without a question", PRODUCT + '\n[sync]\ntext_merge = "auto"\n', {"text_merge": "auto"}),
    Meaning(
        "every filter of every side",
        PRODUCT + EVERY_FILTER,
        {
            "both": (("todo",), ("1.8.0",), (True, ("python",)), (False, ("ada", "grace")), None, None),
            "local": (("todo", "in progress"), ("1.8.0",), (True, ("bug", "python")), (False, ("ada",)), (False, ("12-launch", "14-docs")), None),
            "github": (("Todo", "In progress"), ("1.8.0", "2.0.0"), (False, ("defect",)), (True, ("ada", "octocat")), (True, ("orgs/acme/projects/7",)), ("ada",)),
        },
    ),
    Meaning("a local filter for files", PRODUCT_FILES + '\n[product.files.filters]\nstate = ["doing"]\nlabels = { any = ["bug"] }\n', {"local": (("doing",), None, (False, ("bug",)), None, None, None)}),
    Meaning(
        "a side as one value and as a list",
        PRODUCT + EVERY_MAPPING,
        {
            "rows": {
                "state": ((("paused",), ("Blocked", "On hold")),),
                "labels": ((("bug",), ("defect",)), (("question", "ask"), ("help wanted",))),
                "assignees": ((("grace",), ("ghopper",)),),
                "milestone": ((("next",), ("1.8.0",)),),
            }
        },
    ),
    Meaning(
        "paths written with a slash too many, a folder that is the same folder and a slash at the end",
        FORMAT + '\n[project.files]\nglob = "~//work/./launch/*.md"\ncreate_in = "/home/ada/work//launch/{number}.md"\narchive = "~/work/launch/archive/"\n' + GITHUB_OF_PROJECT_FILES,
        {"glob": "/home/ada/work/launch/*.md", "create_path": "/home/ada/work/launch/{number}.md", "archive": "/home/ada/work/launch/archive"},
    ),
    Meaning(
        "a pattern that starts in no home folder, and a ~ that starts no path",
        FORMAT + '\n[project.files]\nglob = "/srv/~/*.md"\ncreate_in = "/srv/~/{number}.md"\narchive = "~"\n' + GITHUB_OF_PROJECT_FILES,
        {"glob": "/srv/~/*.md", "create_path": "/srv/~/{number}.md", "archive": "/home/ada"},
    ),
)

PAUSED_ROW = '\n[[sync.value_mappings.state]]\nlocal = "paused"\ngithub = "Blocked"\n'
TODO_ROW = '\n[[sync.value_mappings.state]]\nlocal = ["todo", "paused"]\ngithub = "Todo"\n'
BUG_ROW = '\n[[sync.value_mappings.labels]]\nlocal = "bug"\ngithub = "defect"\n'
ASK_ROW = '\n[[sync.value_mappings.labels]]\nlocal = "question"\ngithub = "help wanted"\n'
DOING_ROWS = '\n[[sync.value_mappings.state]]\nlocal = "doing"\ngithub = "In progress"\n\n[[sync.value_mappings.state]]\nlocal = "done"\ngithub = "Done"\n'

CLASHES = (
    Clash("two sync configs without rows", PRODUCT, PROJECT, None),
    Clash("a row of paused and Blocked against none, which keeps the built-in row of Todo", PRODUCT + PAUSED_ROW, PRODUCT, 'state: the local value "paused" maps to "Blocked" on GitHub, and to "Todo" in the other sync config'),
    Clash("no row against a row of paused and Blocked", PRODUCT, PROJECT + PAUSED_ROW, 'state: the local value "paused" maps to "Todo" on GitHub, and to "Blocked" in the other sync config'),
    Clash("the same row in both", PRODUCT + PAUSED_ROW, PROJECT + PAUSED_ROW, None),
    Clash("a row that says what the built-in table says", PRODUCT + TODO_ROW, PRODUCT, None),
    Clash(
        "a row whose first local value is another, which is the one written",
        PRODUCT + '\n[[sync.value_mappings.state]]\nlocal = ["paused", "todo"]\ngithub = "Todo"\n',
        PRODUCT + TODO_ROW,
        'state: the value "Todo" on GitHub maps to "paused" locally, and to "todo" in the other sync config',
    ),
    Clash("rows that agree, written in another order", PRODUCT + BUG_ROW + ASK_ROW + PAUSED_ROW, PRODUCT + PAUSED_ROW + ASK_ROW + BUG_ROW, None),
    Clash("a label row against none", PRODUCT + BUG_ROW, PRODUCT, 'labels: the local value "bug" maps to "defect" on GitHub, and to "bug" in the other sync config'),
    Clash(
        "a label of GitHub that a row takes over, which leaves the local label of that name without a counterpart",
        PRODUCT + '\n[[sync.value_mappings.labels]]\nlocal = "bug"\ngithub = "defect"\n\n[[sync.value_mappings.labels]]\nlocal = "defect"\ngithub = "defect found"\n',
        PRODUCT + BUG_ROW,
        'labels: the local value "defect" maps to "defect found" on GitHub, and to no value in the other sync config',
    ),
    Clash("two sync configs that map different sync attributes", PRODUCT + BUG_ROW, PRODUCT + PAUSED_ROW, 'state: the local value "paused" maps to "Todo" on GitHub, and to "Blocked" in the other sync config'),
    Clash(
        "state words of files against the built-in table, which leaves complete without a counterpart",
        PROJECT_FILES + DOING_ROWS,
        PRODUCT_FILES,
        'state: the local value "complete" maps to no value on GitHub, and to "Done" in the other sync config',
    ),
    Clash("the same state words of files in both", PROJECT_FILES + DOING_ROWS, PRODUCT_FILES + DOING_ROWS, None),
    Clash(
        "a row that says what a built-in row still says, after a row took one of its two issue statuses",
        PROJECT_FILES + STATE_ROW,
        PROJECT_FILES + STATE_ROW + '\n[[sync.value_mappings.state]]\nlocal = "in progress"\ngithub = "In review"\n',
        None,
    ),
    Clash(
        "the issue status that a built-in row keeps against a row of another one",
        PROJECT_FILES + STATE_ROW,
        PROJECT_FILES + STATE_ROW + '\n[[sync.value_mappings.state]]\nlocal = "in progress"\ngithub = "Reviewing"\n',
        'state: the local value "in progress" maps to "In review" on GitHub, and to "Reviewing" in the other sync config',
    ),
    Clash(
        "local values that agree and a value of GitHub that does not",
        PRODUCT + '\n[[sync.value_mappings.assignees]]\nlocal = "grace"\ngithub = ["ghopper", "grace-h"]\n',
        PRODUCT + '\n[[sync.value_mappings.assignees]]\nlocal = "grace"\ngithub = "ghopper"\n',
        'assignees: the value "grace-h" on GitHub maps to "grace" locally, and to "grace-h" in the other sync config',
    ),
    Clash(
        "a milestone row against another",
        PRODUCT + '\n[[sync.value_mappings.milestone]]\nlocal = "next"\ngithub = "1.8.0"\n',
        PRODUCT + '\n[[sync.value_mappings.milestone]]\nlocal = "next"\ngithub = "2.0.0"\n',
        'milestone: the local value "next" maps to "1.8.0" on GitHub, and to "2.0.0" in the other sync config',
    ),
    Clash("fields and text_merge that differ, which is no clash", PRODUCT + '\n[sync]\nfields = ["title"]\ntext_merge = "confirm"\n', PRODUCT + '\n[sync]\nfields = ["text", "state"]\n', None),
    # Rule 626 with rules 810 and 811: a label and a login are one value in every case.
    Clash("label rows that differ in case alone map alike", PRODUCT + BUG_ROW, PRODUCT + '\n[[sync.value_mappings.labels]]\nlocal = "Bug"\ngithub = "Defect"\n', None),
    Clash("a label row whose two sides differ in case alone says what no row says", PRODUCT + '\n[[sync.value_mappings.labels]]\nlocal = "Bug"\ngithub = "bug"\n', PRODUCT, None),
    Clash(
        "a label that the two map differently, each naming it in a case of its own",
        PRODUCT + BUG_ROW,
        PRODUCT + '\n[[sync.value_mappings.labels]]\nlocal = "Bug"\ngithub = "flaw"\n',
        'labels: the local value "Bug" maps to "defect" on GitHub, and to "flaw" in the other sync config',
    ),
    Clash(
        "a label of GitHub that the two map differently, each naming it in a case of its own",
        PRODUCT + '\n[[sync.value_mappings.labels]]\nlocal = ["bug", "flaw"]\ngithub = "defect"\n',
        PRODUCT + '\n[[sync.value_mappings.labels]]\nlocal = ["flaw", "bug"]\ngithub = "Defect"\n',
        'labels: the value "Defect" on GitHub maps to "bug" locally, and to "flaw" in the other sync config',
    ),
    Clash(
        "a label that a row takes over in another case, which leaves the local label of that name without a counterpart",
        PRODUCT + '\n[[sync.value_mappings.labels]]\nlocal = "bug"\ngithub = "defect"\n\n[[sync.value_mappings.labels]]\nlocal = "Defect"\ngithub = "defect found"\n',
        PRODUCT + '\n[[sync.value_mappings.labels]]\nlocal = "bug"\ngithub = "DEFECT"\n',
        'labels: the local value "Defect" maps to "defect found" on GitHub, and to no value in the other sync config',
    ),
    Clash(
        "assignee rows whose names and logins differ in case alone map alike",
        PRODUCT + '\n[[sync.value_mappings.assignees]]\nlocal = "grace"\ngithub = "GHopper"\n',
        PRODUCT + '\n[[sync.value_mappings.assignees]]\nlocal = "Grace"\ngithub = "ghopper"\n',
        None,
    ),
    Clash(
        "a login that the two map differently, each naming it in a case of its own",
        PRODUCT + '\n[[sync.value_mappings.assignees]]\nlocal = ["grace", "hopper"]\ngithub = "ghopper"\n',
        PRODUCT + '\n[[sync.value_mappings.assignees]]\nlocal = ["hopper", "grace"]\ngithub = "GHopper"\n',
        'assignees: the value "GHopper" on GitHub maps to "grace" locally, and to "hopper" in the other sync config',
    ),
    Clash(
        "milestone rows that differ in case alone name two milestones",
        PRODUCT + '\n[[sync.value_mappings.milestone]]\nlocal = "next"\ngithub = "1.8.0"\n',
        PRODUCT + '\n[[sync.value_mappings.milestone]]\nlocal = "Next"\ngithub = "1.8.0"\n',
        'milestone: the local value "Next" maps to "Next" on GitHub, and to "1.8.0" in the other sync config',
    ),
    Clash(
        "state words of files that differ in case alone are two states",
        PROJECT_FILES + STATE_ROW,
        PRODUCT_FILES + '\n[[sync.value_mappings.state]]\nlocal = "Doing"\ngithub = "In progress"\n',
        'state: the local value "Doing" maps to no value on GitHub, and to "In progress" in the other sync config',
    ),
)

PATHS = (
    Paths(
        "a pattern of one folder",
        "/home/ada/work/issues/*.md",
        None,
        "/home/ada/work/issues",
        (
            Selected("/home/ada/work/issues/12-fix-the-parser.md", True, False),
            Selected("/home/ada/work/issues/notes.txt", False, False),
            Selected("/home/ada/work/issues/.hidden.md", False, False),
            Selected("/home/ada/work/issues/old/12-fix-the-parser.md", False, False),
            Selected("/home/ada/work/12-fix-the-parser.md", False, False),
            Selected("/home/ada/work/issues", False, False),
        ),
    ),
    Paths(
        "an archive under the folder of the pattern",
        "/home/ada/work/launch/*.md",
        "/home/ada/work/launch/archive",
        "/home/ada/work/launch",
        (
            Selected("/home/ada/work/launch/7-ship.md", True, False),
            Selected("/home/ada/work/launch/archive/7-ship.md", False, True),
            Selected("/home/ada/work/launch/archive/2026/7-ship.md", False, True),
            Selected("/home/ada/work/launch/archive", False, False),
            Selected("/home/ada/work/launch/archived.md", True, False),
        ),
    ),
    Paths(
        "an archive that the pattern matches",
        "/home/ada/work/launch/*/*.md",
        "/home/ada/work/launch/archive",
        "/home/ada/work/launch",
        (
            Selected("/home/ada/work/launch/open/7-ship.md", True, False),
            Selected("/home/ada/work/launch/archive/7-ship.md", False, True),
            Selected("/home/ada/work/launch/7-ship.md", False, False),
        ),
    ),
    Paths(
        "an archive beside the pattern",
        "/home/ada/work/launch/*.md",
        "/home/ada/work/shelved",
        "/home/ada/work/launch",
        (
            Selected("/home/ada/work/launch/7-ship.md", True, False),
            Selected("/home/ada/work/shelved/7-ship.md", False, True),
            Selected("/home/ada/work/shelved-too/7-ship.md", False, False),
        ),
    ),
    Paths(
        "a wildcard in a folder, a question mark and a set of characters",
        "/home/ada/work/team-*/issue?/[0-9]*.md",
        None,
        "/home/ada/work",
        (
            Selected("/home/ada/work/team-a/issues/12-fix.md", True, False),
            Selected("/home/ada/work/team-a/issue/12-fix.md", False, False),
            Selected("/home/ada/work/team-a/issues/fix.md", False, False),
            Selected("/home/ada/work/team-a/b/issues/12-fix.md", False, False),
            Selected("/home/ada/work/crew-a/issues/12-fix.md", False, False),
        ),
    ),
    Paths(
        "two stars, which stand for one folder as one star does",
        "/home/ada/work/**/*.md",
        None,
        "/home/ada/work",
        (
            Selected("/home/ada/work/issues/12-fix.md", True, False),
            Selected("/home/ada/work/12-fix.md", False, False),
            Selected("/home/ada/work/issues/old/12-fix.md", False, False),
        ),
    ),
    Paths(
        "a name that starts with a dot, which a pattern selects only where it starts with one",
        "/home/ada/.notes/.*.md",
        None,
        "/home/ada/.notes",
        (
            Selected("/home/ada/.notes/.12-fix.md", True, False),
            Selected("/home/ada/.notes/12-fix.md", False, False),
        ),
    ),
    Paths(
        "a pattern without a wildcard, which starts from the folder of its one file",
        "/home/ada/work/issues/one.md",
        None,
        "/home/ada/work/issues",
        (
            Selected("/home/ada/work/issues/one.md", True, False),
            Selected("/home/ada/work/issues/two.md", False, False),
        ),
    ),
    Paths(
        "a pattern in the root folder",
        "/*.md",
        None,
        "/",
        (
            Selected("/one.md", True, False),
            Selected("/issues/one.md", False, False),
        ),
    ),
)

# The path a sync config for files gives a new file: the path of create_in, the number of the issue on GitHub and the
# words of its title, and the path made of them.
NEW_PATHS = (
    ("/home/ada/work/issues/{number}-{slug}.md", 12, "fix-the-parser", "/home/ada/work/issues/12-fix-the-parser.md"),
    ("/home/ada/work/issues/{slug}/{number}.md", 7, "ship", "/home/ada/work/issues/ship/7.md"),
    ("/home/ada/work/issues/{number}.md", 3, "left-out", "/home/ada/work/issues/3.md"),
    ("/home/ada/work/{number}/{number}-{slug}-{slug}.md", 5, "twice", "/home/ada/work/5/5-twice-twice.md"),
    ("/home/ada/work/issues/{number}-{slug}.md", 9, "", "/home/ada/work/issues/9-.md"),
    ("/home/ada/work/{name}/{number}.md", 4, "kept", "/home/ada/work/{name}/4.md"),
)
