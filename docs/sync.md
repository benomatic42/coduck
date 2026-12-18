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

For issues in CoDuck, the sync keeps one thread of an issue and the comments of its twin as one conversation: the
mirrored thread, which [Comments](comments.md) shows on the page. Its messages are the comments of the twin, and
the comments of the twin are its messages. Every other thread of the issue stays local, so talk among agents never
reaches GitHub. A sync config for CoDuck syncs the comments unless `fields` leaves `comments` out or
`excluded_fields` names them. A file has no threads, so no comments are synced for files: the comments on the twin
of a file stay on GitHub, and a sync config for files that names `comments` in `fields` is refused.

**How a mirrored thread starts.** You start it on the page of an issue that has a twin: with "Mirror this thread"
under the field of a new comment, or with Mirror in the foot of an open thread on the whole issue, which sends that
whole thread. A comment that arrives from the twin starts it where the issue has none. No command starts one, so an
agent cannot. An issue has one mirrored thread.

**What a sync run does**, for each pair that it merges, after everything else:

- It posts every message of the mirrored thread that holds no address of a comment, in the order of the thread,
  one request at a time, under the login of gh. The text goes as it is: the sync puts nothing in front of it,
  whoever wrote the message, so tell an agent to say who it is where that matters. Once GitHub took the post, the
  message holds the address of its comment, and the page no longer says "not synced".
- It brings in every comment of the twin whose address no message holds, as a message under the GitHub login of
  its author, at the time of the comment. The thread shows its messages by time.
- It follows an edit: where a comment was edited on GitHub, its message takes the new text, and the page shows the
  earlier ones. A comment that was deleted on GitHub keeps its message. A message is not edited locally.

The address that a message holds is what pairs it with its comment, as the `twin` field pairs two issues. It is
kept with the message, in the state repository, and travels with it to every machine. The database of the sync
decides no pairing: nothing is posted twice and nothing arrives twice, also after that database was lost. A message
that holds an address counts as posted for good. After the issue got another twin it is not posted there again,
and the comments of the new twin arrive after it. Where the `twin` field is emptied, the thread keeps its messages
and the sync leaves it alone.

The sync reads the comments of a twin where a look found that the twin changed since its comments were last read,
which a new comment, an edit and a deletion of a comment all cause, and for every twin at the first look. A twin
whose comments cannot be read is an open item of that sync run, which then posts nothing of its thread.

**The plan, the report and the log.** `plan` names each step: `post` with the id of the message, `receive` with
the address of the comment, and `edit-message` with both. The report of a sync run holds `posted` and `received`,
each with `local`, `github`, `comment`, the address of the comment, and `message`, the id of the message:

```
sync run 4 of client
  posted             1-fold-accents  acme/client-work#1  message 5be07d21 as https://github.com/acme/client-work/issues/1#issuecomment-31
  received           1-fold-accents  acme/client-work#1  https://github.com/acme/client-work/issues/1#issuecomment-30 as message 9c1f0a2e
Nothing is left.
```

The sync log holds a step for each, and never the text of a message: a `post` as `begun`, `answered` with the
address that GitHub gave, and `done`; a `receive` as `begun` and `done`, which names the message; and an
`edit-message` as `begun` and `done`.

**A post that was cut off, and one that fails.** GitHub has no way to make a post safe to repeat. So the first
entry of a post is committed before the request, posts go one at a time, and a post that got no answer is not sent
again by the same sync run: its step stays open. The next sync run of the sync config, before it plans, reads the
comments that its own login wrote on the twin since the step began. Where one of them has the text of the message
and is the comment of no other message, that is its comment, and its address is written into the message; where
none has, the message is posted as usual. So no message is posted twice. A comment that was brought in and whose
step was cut off is brought in again, which writes nothing where its message is there.

A post that GitHub refuses has failed for good: it is an open item of the kind `failure`, and the sync run ends
with 3. The messages behind it in the thread wait, so that the comments keep the order of the thread, while
comments still arrive. `retry` of the issue makes the next sync run post it again.

## Setting a sync config up by questions
