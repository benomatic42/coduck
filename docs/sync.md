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
  `coduck gh sync show`, takes no lock;
- `open/NAME/`, the folder of open items of each sync config, written anew after every sync run of it
  ([What waits for you](#what-waits-for-you)).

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

## What waits for you

A sync run finishes the merge of every pair before it asks anything of you, as git finishes the merge of every
file. It writes what needs no choice, and it leaves an **open item** for what does, so one conflict never keeps the
other issues from syncing. An open item is always something that you can settle. There are six kinds, each with the
mark that the sync prints for it:

- `C`, **a conflict**: a sync attribute that both sides changed to different values, or that differs in a pair
  that has no sync base yet, as one you paired by writing its `twin` field. Nothing is written for it. You settle it
  by taking one side: `coduck gh sync take ISSUE ATTRIBUTE local`, or `github`, and for a text also a file of your
  own.
- `W`, **a merged text that waits**: a text that both sides changed and that merged by lines, in a sync config
  with `text_merge = "confirm"` under `[sync]`. You settle it with `coduck gh sync take ISSUE text merged`, with
  `local` or `github`, or with a file of your own.
- `F`, **a failure that stays**: a write that GitHub or the local issue store refused, a twin that GitHub refused
  to create, or a twin that the login of gh may not read. It is not tried again until one of the two sides changes.
  Take the cause away, then `coduck gh sync retry ISSUE`.
- `G`, **a twin that is gone**: a twin that was deleted on GitHub. Empty the `twin` field of the local issue to
  get a new twin, or write another issue into it.
- `H`, **a paired file that is no issue file any more**: a file that has a twin and whose header does not comply
  any more, or an issue in CoDuck with a twin that CoDuck cannot read. Mend the header.
- `T`, **a twin that is named twice**: an issue on GitHub that the `twin` fields of two or more local issues name.
  Change or empty the fields until one local issue names it.

`coduck gh sync run` and `coduck gh sync status` end with 3 while an open item remains.

Some things are reported and are no open item. A text that merged by lines with `text_merge = "auto"`, the
default, is written to both sides, and the sync run marks it `M` all the same, so that you can read what the merge
made of it. A file under the pattern that is no issue file and has no twin, as a README, is named in the plan and
in the report of every sync run, with what is wrong with it, and skipped; it changes no exit status.

**The folder of open items.** After every sync run the sync writes a folder among its own files,
`gh-sync/open/NAME/` in CoDuck's state folder, and `run` and `status` print its path. It is written anew as a
whole each time, so it holds what the last sync run left and nothing older. It holds:

- a file `STATUS`, with a line for each open item and for each thing the sync run did: the mark, the local issue,
  its twin and the sync attribute, each after a blank, with a hyphen where there is none. Besides the six marks
  above, `M` is a text that merged by lines and was written to both sides, `>` a sync attribute written to GitHub,
  `<` one written locally, and `+` an issue created;
- for each pair with a `C`, a `W` or an `M` on its text, a folder with four files: `local.md`, the local text,
  `github.md`, the text on GitHub, `base.md`, the text of the sync base, and `merged.md`, the merge by lines of the
  two, with the marks of git where they clash. A pair that has no sync base has an empty `base.md`. The folder of an
  issue in CoDuck has its name, and that of a file the name of the file without `.md`, a hyphen and eight
  characters made from its path.

You can edit `merged.md`, or a copy of it, and give it to `take`.

**`coduck gh sync status [-j] NAME`** prints the open items that the last sync run of NAME left, a line each with
since when it waits, then the folder, and how each kind among them is settled. It ends with 3 while there is one,
and with 0 otherwise. With `-j` it prints `format`, `config`, `folder` and `open_items`, each with its `kind`
(`conflict`, `waits`, `failure`, `gone`, `not-issue-file` or `named-twice`), `local`, `github`, `attribute` and
`since`.

**`coduck gh sync diff [-j] ISSUE [ATTRIBUTE]`** prints, for one pair, the local value, the value on GitHub and the
sync base of each sync attribute in which the two differ, or of the one you name. For a text it prints the merge by
lines. It reads the local issue as it is now and its twin as the sync last read it, so it asks GitHub nothing.

**`coduck gh sync take ISSUE ATTRIBUTE SIDE`** settles a conflict or a merged text that waits. SIDE is `local` or
`github` for the value of that side, `merged` for the merge of a text that waits, or the path of a file that holds
the text you made of the two. It records the choice, and the next sync run writes it to both sides. The text of a
file is read when you type the command, so the file may go after.

**`coduck gh sync retry ISSUE [ATTRIBUTE]`** makes the next sync run try again what failed for good for that pair,
or for one sync attribute of it.

ISSUE names the local issue of the pair: an issue in CoDuck as `coduck issue` names one, in full, by its id or by
its words, in the current state repository; a file by its path, absolute or from the folder you are in. `status`
and `diff` only read, and `take` and `retry` only record: none of the four needs gh, and all work while a sync run
goes.

**Settle a conflict, and approve a merged text.** A colleague renamed an issue on GitHub while you renamed it
locally, and both of you edited the text of another, in a sync config with `text_merge = "confirm"`. The sync run
carries everything else, leaves the two open items and ends with 3:

```
$ coduck gh sync status work
sync config work: 2 open items
C  12-fix-x  acme/work#41  title  since 2026-12-18T09:30:00+00:00
W  14-add-y  acme/work#43  text   since 2026-12-18T09:30:00+00:00
folder: /home/ada/.local/state/coduck/gh-sync/open/work
C: a conflict. coduck gh sync diff ISSUE ATTRIBUTE prints both values and the sync base, and coduck gh sync take ISSUE ATTRIBUTE local, or github, takes one of them; for a text, a file of your own can take their place.
W: a merged text that waits. coduck gh sync take ISSUE text merged takes the merge, and local, github or a file of your own takes another text.
$ coduck gh sync diff 12 title
12-fix-x and acme/work#41
title
  local   Fix x and y
  github  Fix x, please
  base    Fix x
$ coduck gh sync take 12 title local
the next sync run writes the local title of 12-fix-x to acme/work#41
```

The merge of the text is in `14-add-y/merged.md` of the folder. Read it, and take it as it is with `coduck gh sync
take 14 text merged`, or edit it and give the file: `coduck gh sync take 14 text merged.md`. The next sync run
writes both choices to both sides, and ends with 0 once nothing else is left.

## A project sync

## Assignees and milestone

## Watching for changes

## Comments

## Setting a sync config up by questions
