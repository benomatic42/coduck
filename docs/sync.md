# The GitHub sync

The GitHub sync keeps a set of local issues equal to a set of issues on GitHub, in both directions. The local
issues are those of a product in CoDuck, or Markdown files in a folder of your own; the issues on GitHub are those of
a repository. What says which issues are synced with which, and how, is a sync config, a file that you register
under a name. The commands are those of `coduck gh sync`.

The sync runs inside the `coduck` command, on one machine. Every request to GitHub is one that gh, GitHub's command
line program, carries with the login you gave it (`gh auth login`), so CoDuck holds no credential. CoDuck's server
has no part in it.

Some words this page uses:

- **Twin.** The issue on the other side that an issue is kept equal to. A local issue names its twin in the field
  `twin` of its header, as `acme/work#12`, and that field is what pairs the two.
- **Pair.** A local issue and its twin, taken together.
- **Sync attribute.** A value of an issue that the sync keeps equal within a pair: `title`, `text`, `state`,
  `labels`, `assignees`, `milestone`, `projects` and `comments`.
- **Local issue store.** Where the local issues are kept: a state repository of CoDuck, or the files that a
  pattern of paths matches.

## A sync config

A sync config is a TOML file. It holds:

- `format`, the version of the format it is written in, 1;
- `[product]` or `[project]`, exactly one of the two, which says what the sync config is rooted in. Each holds the
  side of GitHub, `github`, and one local side, `coduck` or `files`. A sync config rooted in a product is a product
  sync, and one rooted in a project a project sync;
- `[sync]`, which is optional and says what is synced and how.

The package ships the JSON Schema that says exactly what a sync config may hold, as
`stored/syncconfig/1/syncconfig.schema.json` among its files. Keys are spelled with underscores.

**A product sync.**

- `[product.github]` holds `repo`, the repository whose issues are synced, as `OWNER/NAME`, and can hold
  `create_in`, the repository in which a new twin is made where that is another.
- `[product.coduck]` holds `product`, by its full name, and can hold `create_in`, the product that a new local
  issue gets where that is another.
- `[product.files]` holds `glob`, the pattern of the paths of the files that are synced, and `create_in`, the path
  of a file that the sync creates, which holds `{number}`, the number of the issue on GitHub, and `{slug}`, the words
  of its title. That path must match `glob`.

Under `github` a sync config can also hold `username`, the login on GitHub that your name in CoDuck stands for, and
`poll_interval`, the seconds between two requests to GitHub for changes: 300 where it is left out, and at least 60.

**The filters.** A sync config can hold three, each named `filters`: the filter of both sides, in `[sync.filters]`,
written with local values; the local filter, under `coduck` or `files`; and the GitHub filter, under `github`. Each
can name `state` and `milestone`, with a list of values of which an issue must hold one, and `labels` and
`assignees`, with `{ all = [...] }` or `{ any = [...] }`. The local filter for CoDuck can also name `projects`,
and the GitHub filter `projects` and `author`. Where the local filter for CoDuck names no `state`, it passes every
state but `inbox` and `proposed`.

**What is synced, and how.** `[sync]` can hold `fields`, the sync attributes that are synced, and
`excluded_fields`, those that are not; `value_mappings`, rows that say which local values and which values on
GitHub mean the same, for `state`, `labels`, `assignees` and `milestone`; `filters`; `since`, a date as
`"2026-01-01"`; and `text_merge`, which is `"auto"` or `"confirm"`.

The smallest sync config, a product sync for issues in CoDuck:

```toml
format = 1

[product.coduck]
product = "5-work"

[product.github]
repo = "acme/work"
```

A product sync for issues in a folder of files, whose state words are `doing` and `done`:

```toml
format = 1

[product.files]
glob = "~/work/issues/*.md"
create_in = "~/work/issues/{number}-{slug}.md"

[product.github]
repo = "acme/work"

[[sync.value_mappings.state]]
local = "doing"
github = "In progress"

[[sync.value_mappings.state]]
local = "done"
github = "Done"
```

A sync config is registered under a name and never changes after that: it is known by its name and by a digest of
the bytes of its file. To change what is synced, you write a new file and register it in the place of the old one.
The file you registered from is yours to keep where you keep such things: on a new machine, registering it again
brings the sync config back.

## The smallest workflows

**Bring the issues of a repository to this machine.** The repository `acme/work` holds issues, and you want them in
CoDuck. Make a product for them, `coduck product new -t Work`, which CoDuck names `5-work`, write the smallest sync
config above into a file `work.toml`, and register it:

```sh
coduck gh sync new work work.toml
```

**Publish the issues of a product.** The repository must exist, and the login of gh must be allowed to write
issues in it: the sync creates no repository. The sync config is again the smallest one, with that product and that
repository, and `coduck gh sync new client client.toml` registers it. Where the repository is public, anyone can
read everything that is synced there, so the command asks for `-y`.

**Change what is synced.** A sync config never changes. Write a new one and register it in the place of the old
one:

```sh
coduck gh sync new -r work work2 work2.toml
```

The pairs stay, so nothing is created twice, and `work2` goes on from where `work` stopped.

## Registering a sync config

`coduck gh sync new [-r OLD] [-y] NAME FILE` registers the sync config in FILE under NAME. NAME is of the letters
a to z, digits and single hyphens, at most 40 characters. The command writes nothing to either side: no issue, no
file and nothing on GitHub. It is refused, with exit 1 and nothing registered, where one of these does not hold:

- the file is a sync config: TOML that fits the schema. In it a value stands in one row of a mapping only, on each
  side; for CoDuck every local value of a `state` row is one of the seven states; a path that `create_in` makes
  matches `glob`; a sync config for files does not name `comments` in `fields`; and it names no sync attribute that
  this version does not sync. The refusal names the key at fault, as `product.github.repo`;
- no sync config has the name, retired or not. A name is used once;
- the product it names, and the one a new local issue gets, are products of the current state repository. For
  files, the folder that the pattern starts from exists: the path of `glob` up to its first wildcard. So a folder
  that is absent as a whole, as on a disk that is not mounted, is never taken for files that are gone;
- no other sync config of the same local issue store, not retired, maps a value of the same sync attribute to
  another value. Two sync configs of one store share its pairs, and would otherwise write against each other;
- gh can read the repository it names and the one in which it creates twins, each has issues, and the login of gh
  may push there or triage its issues;
- every issue status that a row of `sync.value_mappings.state` names is one of the repository. The sync finds the
  id of each issue status it knows by name then, and keeps it, so that a rename on GitHub breaks no row;
- where the repository in which it creates twins is public, you gave `-y`.

Neither the command nor the sync creates a product or a repository. This version registers a product sync alone: a
sync config rooted in a project is refused.

With `-r OLD`, NAME takes the place of the sync config OLD: OLD is retired, and NAME goes on from the time up to
which OLD had read GitHub.

A sync config for CoDuck belongs to the state repository that is current when it is registered (`coduck state
list` shows which). A sync config for files reads and writes no state repository, whichever one is current, and can
be registered on a machine that has none.

```
$ coduck gh sync new work work.toml
registered sync config work: product 5-work in default with acme/work
```

The command needs gh on the PATH, and without it says so before anything else.

## Listing and reading sync configs

`coduck gh sync list [-j] [ISSUE]` prints every sync config of the machine, by name, a line each: whether it is a
product sync or a project sync, its local side, for CoDuck with the state repository it belongs to, its side of
GitHub, the time its last sync run ended, how many open items it has, and whether it is retired.

```
$ coduck gh sync list
notes  product sync  files /home/ada/work/issues/*.md  acme/notes  never run  no open items
work   product sync  product 5-work in default         acme/work   never run  no open items  retired
work2  product sync  product 5-work in default         acme/work   never run  no open items
```

With `-j` it prints one JSON document: `format`, 1, and `configs`, a list with for each sync config its `name`, its
`kind` (`product` or `project`), its `store` (`coduck` or `files`), `local` (the product, the project or the
pattern), `github` (the repository or the GitHub Project), `retired`, `registered`, `last_run`, a time or null, and
`open_items`, a number. ISSUE is refused in this version, which does not work out the sets of a sync config yet.

`coduck gh sync show [-j] NAME` prints one sync config as it was registered: its digest, the time it was
registered, for CoDuck the state repository it belongs to, the sync config it took the place of, whether it is
retired, its last sync run with the exit status it ended with, and after an empty line the file it was registered
from, byte for byte.

```
$ coduck gh sync show work2
sync config work2
digest: 0ba1132830e68ccd151485d87e4d407773517947718d5cfcf99a0261b4c6022d
registered: 2026-12-18T09:12:00+00:00
state repository: default
replaces: work
last run: never

format = 1

[product.coduck]
product = "5-work"

[product.github]
repo = "acme/work"
```

With `-j`: `format`, `name`, `digest`, `registered`, `retired`, `replaces` (the sync config it took the place of,
or null), `config` (the sync config as data), and `last_run`, null or its `at` and its `status`.

Both ask GitHub nothing and need no gh, and both work while a sync run goes.

## Retiring a sync config

`coduck gh sync retire NAME` ends a sync config: no sync run is made for it any more. Its pairs stay, each `twin`
field stays in its issue, and its sync log stays. Nothing is closed or deleted on either side, and the name stays
taken. It prints `retired sync config NAME`, and is refused for a name that is not registered and for a sync config
that is retired already.

## What the sync keeps on this machine

The sync keeps its own files in the folder `gh-sync` of CoDuck's state folder, `$XDG_STATE_HOME/coduck/gh-sync/`,
else `~/.local/state/coduck/gh-sync/`:

- `sync.db`, one SQLite database for every sync config and every local issue store of the machine. It holds the
  registered sync configs, the pairs with what both issues of each held when they were last equal, what the sync
  last read of GitHub, the issue statuses of each repository, and the sync log, which only grows;
- `configs/NAME.toml`, each sync config as it was registered;
- `lock`, which one sync run holds at a time. A command that only reads, as `coduck gh sync list` and
  `coduck gh sync show`, takes no lock.

The folder is no part of a state repository: a machine that syncs files alone may have none, and a sync config runs
on one machine, so it must not travel to the others on the remote. Nothing backs it up: `coduck state backup`, the
backup script and `coduck upgrade` take a state repository and leave this folder alone. The sync brings its
database to a newer format itself, when one of its commands first opens it, and a database that a newer version
wrote is refused and left as it is.

Losing the folder is accepted. What has to outlast the machine is the file each sync config was registered from,
and the `twin` fields, which travel with the issues: the pairs come back from them. What is lost with the folder is
the sync log, what both issues of each pair held when they were last equal, and the time up to which each sync
config had read GitHub; [the installation guide](../deploy/install.md) says what that costs, under its backup.

## A sync run

## Open items

## A project sync

## Assignees and milestone

## Watching for changes

## Comments

## Setting a sync config up by questions

`coduck gh sync setup` builds a sync config by asking, and registers it. It is for a person at a terminal: where its
standard input is no terminal it is refused, with a line that names `coduck gh sync new`. An agent or a script
writes the sync config as a file and registers it with `new`, as the workflows above do.

**Two ways in.** You start from the side you have in mind, and `setup` asks about that side first:

- from GitHub, "these issues should be on my machine": it asks which repository or which GitHub Project, and then
  where its issues go on this machine, a product or a project in CoDuck or a folder of Markdown files;
- from this machine, "these issues should be on GitHub": it asks which product or which project in CoDuck, or which
  folder of files, and then which repository or which GitHub Project.

Both ways ask the same things in another order, and the same answers give the same sync config, byte for byte. A
sync config has no direction: whichever way you came in, the sync goes both ways. A repository pairs with a product
or with a folder of files, and a GitHub Project with a project or with a folder of files, so the first answer
narrows the second.

**The questions.** `setup` asks them one at a time and leaves out each one that the answers so far have settled.
Before each it reads both sides and shows what is there. The return key takes the default, which the question
shows, and a question that names a thing has none. An answer it cannot use is not taken: it says why and asks
again.

1. Where you start.
2. What on that side. For CoDuck it lists the products with their numbers of issues, or the open projects with the
   issues on their boards, and then the states and the labels in use. For files you type a folder or a pattern, as
   `~/work/issues/*.md`, and it shows how many files match, which of them are no issue files and why, and the
   states and the labels in use. A repository or a GitHub Project is typed, as `acme/work` or
   `orgs/acme/projects/7`, and it shows the login that gh runs as and what is there: for a repository whether it is
   private or public, what that login may do in it, and its issue statuses; for a GitHub Project its issues by
   repository, and the pull requests, the drafts and the items that login may not see, which a sync leaves out.
3. Its counterpart on the other side, in the same way. For a local project that is missing, choose "a new project":
   `setup` asks for its title and its product. It makes no product, no repository and no GitHub Project.
4. Where a new issue is made, where that is still open: for a project sync the repository of a new twin, by default
   the one that holds most issues of the GitHub Project; for files the path of a new file, and for a project sync
   the folder `archive`.
5. Which issues: all of them by default, or a part, by any of the three filters, one sync attribute at a time. For
   CoDuck it says how many issues in `inbox` or `proposed` the default filter keeps local, and after the filters how
   many local issues are in the sync set.
6. What is synced: everything this version syncs by default, or a choice of the sync attributes that are synced
   and of those that are left out.
7. Which values mean the same. It asks nothing where the built-in table of states fits. For an issue status that
   the owner of a repository made, it offers the local states, and for a state word of your files that is none of
   the seven states, the issue statuses of the repository; it writes a row for each counterpart you choose.
8. More settings, only after a yes: `since`, `text_merge`, `poll_interval`, for CoDuck `username`, for a product
   sync another product for a new local issue and another repository for a new twin, and rows of an attribute
   value mapping. The return key leaves a setting out of the sync config. A value that holds a comma is typed as
   TOML writes a string or a list, as `["a, b", "c"]`.
9. The name, by default the words of the local side, and the file the sync config is kept in, by default
   `NAME.toml` in the folder `setup` runs in. A file that is there already is not taken. The file is yours to keep.

**The last question.** `setup` then prints the sync config it built and runs the checks of `coduck gh sync new`: a
sync config that `new` would refuse is refused here, with nothing written. Where the repository in which twins are
made is public, it asks about that in a question of its own, whose default is no. Its last question is `Register
it? [yes]`. Nothing is written anywhere before the yes to it. After the yes it makes the local project you asked
for, as `coduck project new` makes one, writes the file, and registers the sync config from it. A no ends `setup`
with 0, and an end of the input or an interrupt at any question with 1, each with nothing written and nothing
registered.

```
$ coduck gh sync setup
Where do you start?
  1. From GitHub: a repository or a GitHub Project whose issues I want here
  2. From this machine: issues that I want on GitHub
> 2
Where are the local issues?
  1. A product in CoDuck (3 products, 412 issues)    default
  2. A project in CoDuck (4 open projects)
  3. A folder of Markdown files
> 1
Which product?
  1. 1-engine           290 issues
  2. 2-python-client    108 issues
  3. 3-docs             14 issues
> 2
  States in use: inbox (12), proposed (75), todo (9), in progress (4), complete (8).
  Labels in use: bug (31), docs (12).
Which repository on GitHub? gh runs as octocat.
> acme/python-client-work
  private. octocat may write issues and create labels there.
  The repository has the issue statuses Draft, Backlog, Todo, In progress, In review, Done, Not planned and Duplicate.
Which issues of 2-python-client?
  1. all of them                                     default
  2. a part of them
>
  87 issues in inbox or proposed stay local, by the default filter.
What is synced?
  1. everything this version syncs                   default
  2. a choice
>
States: the built-in table fits the issue statuses of this repository.
More settings? [no]
>
Name of the sync config? [python-client]
>
In which file is it kept? [python-client.toml]
>

  format = 1

  [product.coduck]
  product = "2-python-client"

  [product.github]
  repo = "acme/python-client-work"

Register it? [yes]
>
wrote /home/ada/python-client.toml
registered sync config python-client: product 2-python-client in default with acme/python-client-work
```
