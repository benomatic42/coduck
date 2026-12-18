# The GitHub sync

The GitHub sync keeps a set of local issues equal to a set of issues on GitHub, in both directions. The local
issues are those of a product in CoDuck, those on the board of a project there, or Markdown files in a folder of
your own; the issues on GitHub are those of a repository, or those in a GitHub Project. What says which issues are
synced with which, and how, is a sync config, a file that you register under a name. The commands are those of
`coduck gh sync`.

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
  sync, and one rooted in a project a project sync, which [A project sync](#a-project-sync) below describes;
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
state but `inbox` and `proposed`. A `state` of the GitHub filter names issue statuses by their names: any that the
repository has, also one that no row of `sync.value_mappings.state` and no row of the built-in table names, as one
that its owner made. Where the repository has no issue statuses, a name stands for open or closed as it does in a
row.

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
config above into a file `work.toml`, register it, and make a sync run:

```sh
coduck gh sync new work work.toml
coduck gh sync run work
```

`new` prints what a first sync run would do: how many issues it would create locally. `run` prints that plan and
asks, and after your yes it makes a local issue for every issue of the repository, open and closed: with its title,
its text and its labels, with the state that its issue status maps to, and with the issue on GitHub in `twin`. An
issue that nobody looked at yet is in Backlog on GitHub and arrives as `inbox`. From then on, type `coduck gh sync
run work` when it suits: what a colleague changes on GitHub arrives in the issue, and what you change reaches
GitHub.

**Publish the issues of a product.** The repository must exist, and the login of gh must be allowed to write
issues in it: the sync creates no repository. The sync config is again the smallest one, with that product and that
repository, and `coduck gh sync new client client.toml` registers it. Where the repository is public, anyone can
read everything that is synced there, so the command asks for `-y`. `coduck gh sync run client` then prints its
plan and asks, and after your yes it creates a twin for each issue of the product, one at a time, under the login
of gh. The issues in `inbox` and `proposed` get none: they stay local until you take them on. An issue that is
`complete` or `cancelled` is created and then closed.

**Pair issues that exist on both sides.** Write the issue on GitHub into `twin` of the local issue, with `coduck
issue set ISSUE twin OWNER/NAME#N`. The next sync run overwrites nothing: where the two differ, it leaves a
conflict for each sync attribute that differs, and from then on carries what either side changes.

**A folder of Markdown files.** With the second sync config above, `coduck gh sync run NAME` creates a twin for
every issue file under the pattern and a file for every issue of the repository, and writes `twin` into each
header. A file under the pattern that is no issue file, as a README, is named in every plan and every report, and
skipped.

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
- the product it names, and the one a new local issue gets, are products of the current state repository, or the
  project it names is a project there. For files, the folder that the pattern starts from exists: the path of
  `glob` up to its first wildcard. So a folder that is absent as a whole, as on a disk that is not mounted, is
  never taken for files that are gone;
- no other sync config of the same local issue store, not retired, maps a value of the same sync attribute to
  another value. Two sync configs of one store share its pairs, and would otherwise write against each other;
- gh can read the repository it names and the one in which it creates twins, each has issues, and the login of gh
  may push there or triage its issues;
- for a project sync, gh can read the GitHub Project and the login of gh may change it, as [A project
  sync](#a-project-sync) says; and gh can read each GitHub Project that the GitHub filter names;
- every issue status that a row of `sync.value_mappings.state` names is one of the repository, which for a project
  sync is the one it creates twins in. The sync finds the id of each issue status it knows by name then, and keeps
  it, so that a rename on GitHub breaks no row;
- where the repository in which it creates twins is public, you gave `-y`.

Neither the command nor the sync creates a product, a project, a repository or a GitHub Project.

With `-r OLD`, NAME takes the place of the sync config OLD: OLD is retired, and NAME goes on from the time up to
which OLD had read GitHub.

A sync config for CoDuck belongs to the state repository that is current when it is registered (`coduck state
list` shows which). A sync config for files reads and writes no state repository, whichever one is current, and can
be registered on a machine that has none.

After the line of the registration, the command prints what a first sync run would do, as `coduck gh sync plan`
does, with the same links:

```
$ coduck gh sync new work work.toml
registered sync config work: product 5-work in default with acme/work
sync config work: 2 issues on GitHub and 0 local issues in its sync sets, 0 pairs
  create locally  acme/work#1  in 5-work
  create locally  acme/work#2  in 5-work
A sync run would create 0 issues on GitHub and 2 issues locally.
To look at them first:
  on GitHub        https://github.com/acme/work/issues?q=is%3Aissue
```

The registration itself never reads the list of the repository's issues, and that plan does. Where the plan
cannot be made just then, as where gh does not reach GitHub at that moment, the command prints one line that says
so, and that `coduck gh sync plan NAME` prints the plan, and ends with 0 all the same: the sync config is
registered.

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
`open_items`, a number.

A sync config whose file in `configs/` is gone, or changed since it was registered, is listed all the same, with
what is wrong in the place of its two sides, as `its file changed since it was registered`, and with `-j` with
`local` and `github` null. The other sync configs are listed as ever. `coduck gh sync show NAME` names the file, and
no sync run is made for such a sync config until you register its file again, with `-r NAME`.

**Which sync configs hold an issue.** With ISSUE, the command prints only the sync configs that have that issue in
one of their sets, each with the names of those sets, so that you can ask which sync configs select an issue before
you change it or its `twin`. A sync config has five sets, which a sync run works with:

- `local` and `gh`, its two sync sets: the local issues and the issues on GitHub that pass its filters;
- `paired`, the local issues that a sync run merges with their twins: those that name a twin, where the local
  issue or the twin is in a sync set;
- `missing_remote`, the issues of `local` that have no twin, which get one;
- `missing_local`, the issues of `gh` that no local issue names as its twin, which get a local issue.

ISSUE is an issue on GitHub where it is written as `OWNER/NAME#N`, which can be in `gh` and `missing_local`.
Anything else is a local issue, which can be in `local`, `paired` and `missing_remote`: for CoDuck its name, its id
or its words, as `coduck issue` takes one, and for files its path.

```
$ coduck gh sync list 12-fold-accents
work2  product sync  product 5-work in default  acme/work  never run  no open items  in local, missing_remote
$ coduck gh sync list acme/work#7
work2  product sync  product 5-work in default  acme/work  never run  no open items  in gh, missing_local
```

With `-j` each sync config also has `sets`, the names of its sets that hold the issue. The command sends no
request: it reads the local side as it is, and takes GitHub as a sync run last read it, so an issue on GitHub that
no sync run has read yet is in no set. A sync config that is retired has no sets, since no sync run is made for it,
and neither has one whose file cannot be read. A sync config for CoDuck is asked where it belongs to the current
state repository, whose issues the command reads; the command then reads the two screen names too, since your name
in CoDuck stands for the login that `username` names. An ISSUE that names no issue is refused: one that is no
`OWNER/NAME#N`, no file, and no issue of the current state repository.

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
or null), `config` (the sync config as data), and `last_run`, null or its `at` and its `status`. Where the file in
`configs/` is gone or is no longer the bytes of that digest, the command is refused and names the file.

Both ask GitHub nothing and need no gh, and both work while a sync run goes.

## Retiring a sync config

`coduck gh sync retire NAME` ends a sync config: no sync run is made for it any more. Its pairs stay, each `twin`
field stays in its issue, and its sync log stays. Nothing is closed or deleted on either side, and the name stays
taken. It prints `retired sync config NAME`, and is refused for a name that is not registered and for a sync config
that is retired already.

`retire` and `new` write the database of the sync. While another process holds a write of it open, as a sync run
does at each of its steps, they wait, and where that write does not end within 30 seconds they are refused, with
nothing written: run the command again.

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

`coduck gh sync run [-j] [-y] NAME` makes one sync run of the sync config NAME: it reads both sides, works out what
each side changed, writes that to the other side, and prints a report. `coduck gh sync plan [-j] NAME` prints what a
sync run would do and writes nothing. `coduck gh sync log [-j] [-s TIME] NAME` prints what the sync runs of NAME
did. This version syncs the title, the text, the state and the labels of an issue, and for a project sync whether
an issue is in the project.

**What a sync run does**, in this order:

1. It takes the lock. One sync run goes at a time on a machine, whatever its sync config, and a second one is
   refused while the first goes.
2. It finishes what an earlier sync run of NAME began and did not complete (see "A sync run that was cut off").
3. It reads both sides: the local issues with their `twin` fields, and of GitHub the issues of the repository that
   changed since its last look. Its first look reads every issue of the repository, open and closed. A twin that
   this list cannot hold, as one in another repository, is read by its number. A project sync reads the items of
   its GitHub Project in the place of that list (see "A project sync").
4. It works out its plan. The pairs come from the `twin` fields. A local issue of the sync config without a twin
   gets one, and an issue of the repository that no local issue names gets a local issue. For each pair and each
   sync attribute, what one side changed since the two were last equal is written to the other; what both changed
   to different values is a conflict, which is written nowhere.
5. It asks whether to write, or goes ahead (see below).
6. It carries the plan out, one request to GitHub at a time, with a second after each write: first the pairs cache
   is brought in line with the `twin` fields, then the twins are created, then the local issues, then pair by pair
   the writes to GitHub and the local ones, and last, for a project sync, what puts an issue into the project or
   takes it out.
7. It prints its report, and ends with 0 where nothing is left and with 3 where something is.

**The plan and the question.** A sync run writes nothing before you agreed, but for what an earlier sync run
began.

- Without `-y`, at a terminal, it prints its plan, as `plan` does, and asks `Write this? [y/N]`. After `y` or `yes`
  it writes what the plan showed, and no more, in one round. An issue that changed on either side after the plan
  was made is skipped and named, and the next sync run shows it. After any other answer it writes nothing.
- Where standard input is no terminal, as for an agent, a script or a timer, it does not ask: it prints the plan,
  writes nothing, and ends with 3.
- A plan that holds no write to either side needs no yes: the sync run brings the pairs cache in line with the
  `twin` fields and ends.
- With `-y` it prints no plan and asks nothing. It then goes round: after a round that wrote, it reads both sides
  again and carries out what is left, so that what changed while it wrote is taken up, for three rounds at most.

```
$ coduck gh sync run client
sync config client: 0 issues on GitHub and 2 local issues in its sync sets, 0 pairs
  create on GitHub  1-fold-accents  in acme/client-work
  create on GitHub  2-sort-by-date  in acme/client-work
A sync run would create 2 issues on GitHub and 0 issues locally.
To look at them first:
  on this machine  http://localhost:8090/issues?product=2-client&state=all
                   (also shows 1 issue that a sync run would not create)
Write this? [y/N] y
sync run 1 of client
  created on GitHub  1-fold-accents  acme/client-work#1  in acme/client-work
  created on GitHub  2-sort-by-date  acme/client-work#2  in acme/client-work
  pushed             1-fold-accents  acme/client-work#1  state: Backlog to Todo
  pushed             2-sort-by-date  acme/client-work#2  state: Backlog to In progress
Nothing is left.
```

**The plan.** `plan` prints the sizes of the sets of the sync config and every step a sync run would take, in the
order it would take them: the pairs it would take into the pairs cache or drop from it, each issue it would create,
with the repository of a new twin and the product or the path of a new local issue, and each sync attribute it
would write, with its value before and after. It writes nothing: not to GitHub, not locally, and not to the
database of the sync or its log. It takes no lock, so it also works while a sync run goes.

Where a sync run would create issues, `plan` prints a link for each side that they would be created from, to look
at those issues first. For issues in CoDuck that is the Issues list of CoDuck's page, at `http://localhost:8090`,
with the product and the labels that the filters ask all of. That list leaves out the inbox and knows nothing of a
twin, so it can show more than a sync run would create, as proposed issues and issues that have a twin, and `plan`
says how many. For issues on GitHub it is the list of the repository's issues, with a search text of the labels,
the author and the milestone of the filters. For files there is no link: the plan prints the paths. The steps that
`plan` prints are the exact ones, and the links are for looking.

With `-j`, `plan` prints one JSON document: `format`, 1; `config`; `sets`, with `gh`, `local`, `paired`,
`missing_remote` and `missing_local`, each a list of issues, a local issue as `local` and an issue on GitHub as
`github`; `steps`, a list with for each step its `step` (`found`, `renamed`, `drop`, `follow`, `create-github`,
`create-local`, `write-github`, `write-local`, `put-in`, `take-out` or `move`), `local`, `github`, `attribute`,
`from`, `to`, and `where`, for a create and for a step of a project; `links`, with `local` and `github`, each an address
or null, and `shown_too_many`; `not_issue_files`, the
files under the pattern that are no issue files, each with `path`, `problem` and `github`; and `creates_left`. A
text in `from` and `to` is the number of its lines and its digest, `{"lines": 2, "digest": "..."}`, never the text,
and a set of labels is a sorted list.

**What is written, and how.**

- A twin is created in the repository that the sync config creates in, and a twin that exists is written where it
  is, by its number, also in a repository that the sync config does not name.
- A twin is created open, with its title, its text and its labels. Where the repository has issue statuses, the
  state of the local issue is then written as an issue status, by a request of its own: so the twin of an issue
  that is `complete` is created and then closed.
- Just before it writes to a twin, the sync run reads that twin again by its number. Where it changed since the
  look, the pair is merged again before anything is written; where it moved to another repository, the `twin` field
  follows it; where it was deleted, the pair is left alone and is an open item. After a yes at a terminal it reads
  the twin of every pair that the plan holds a step of, also of one that it writes locally alone, and skips the
  pair where the twin changed. A twin that moves between that read and the write is not written: the step fails,
  nothing is kept to wait for, and the next sync run follows the twin. An issue status is the one write that
  reaches such a twin, since GitHub takes it wherever the issue is: its step is done where the twin holds the
  issue status at its new place, and the twin is followed all the same, with `-y` by the next round.
- Every answer of GitHub is compared with what was sent, and so is what the local issue reads back after a write.
  Where a side holds another value after, the step has failed.
- A text that both sides changed is merged by lines and written to each side that holds another text. The sync log
  marks such a text once it is written (`merged`), whether the merge went to both sides or to one.
- A request that fails in a way that goes away, as a network error or an answer of 500, is sent three times at
  most; a write that still got no answer is left open. A later round takes it up where it writes the same value
  still, and else writes by a step of its own, and the next sync run ends the step that stayed open. A write that
  GitHub refuses has failed for good: it is not sent again until either side changes.
- A local issue that cannot be created, as where the path of its file is taken, has failed in that sync run alone:
  the next sync run plans it again.
- The `twin` field is read again just before each pair is merged and each twin is created. An issue whose field
  changed while the sync run went is skipped and named, and the next sync run takes it up.
- No more than 400 issues are created on GitHub in an hour, over all sync configs of the machine. The creates
  beyond that are left for a later sync run, and the report says how many.
- A conflict or a failure does not stop a sync run: every other sync attribute and every other pair is carried.

**The report.** A sync run prints what it did: what it created on each side and where, what it wrote to GitHub
(`pushed`) and locally (`pulled`), the conflicts it found, the pairs it found in a `twin` field and had not seen,
the twins it followed to another repository, the files it found under a new path, the pairs it dropped from the
pairs cache, the pairs that are in no sync set any more, the issues it skipped, the steps that failed or stayed
open, the files that are no issue files, the open items it left, and how many creates are left. The report is made
from the sync log, so it holds what the log holds: a text as the number of its lines and its digest. A step that an
earlier sync run began and this one finished is in the report of this one, as a twin that was created or a write
that GitHub had taken. One that this sync run found had never happened is no failure: its plan takes up anew what
is left of it.

With `-j`, `run` prints one JSON document. Where it printed its plan and wrote nothing, that is the document of
`plan -j`. Else it is the report: `format`, `config`, `run`, the number of the sync run, `status`, the exit status,
`pushed` and `pulled`, each a list with `local`, `github`, `attribute`, `from` and `to`; `created`, with `local` and
`github`, each a list with `local`, `github` and `where`; `posted` and `received`, which this version leaves
empty; `conflicts`, with `local`, `github` and `attribute`, the conflicts that arose in this sync run; `left` and
`edits`, with `local` and `github`; `moved`, with `local`, `from` and `to`; `renamed`, with `from`, `to` and
`github`; `dropped`, with `local`, `github` and `why`, which is `unpaired` or `gone`; `skipped`, with `local` and
`why`; `not_issue_files`; `open_items`, every open item that waits, each with `kind`, `local`, `github`,
`attribute` and `since`; `failures`, with `local`, `github`, `attribute`, `step` and `answer`; `creates_left`; and
`folder`, the folder of the open items of the sync config. At a terminal the plan and the question then go to
standard error, so that standard output holds the one document.

**The exit status.** `run` ends with 0 where nothing is left: nothing more to write, and no open item. It ends with
3 where something is left: an open item, also while there is nothing to write; a plan that holds a write and was
not carried out; a step that failed or stayed open; an issue that was skipped; or creates that are left for a later
sync run. It is refused, with 1 and nothing written: while another sync run goes on this machine; without gh, or
where gh cannot reach GitHub or the repository; where the product that the sync config names is gone; for files,
where the folder that the pattern starts from is gone; for a sync config for CoDuck while another state repository
is the current one; for a sync config that is retired; and where an earlier sync run left a create without an
answer and gh cannot list the issues its login created, to see whether GitHub made the twin. `plan` is refused for
the same, but for the lock and that create.

**The sync log.** Every step of every sync run of a sync config is in the sync log, in the database of the sync,
and no entry of it is ever changed or removed. `coduck gh sync log NAME` prints it, a line for each entry, in the
order the entries were written, and with `-s TIME` the entries written at that time or later.

```
$ coduck gh sync log client
2026-12-18T09:30:02+00:00  run 1  step 1  create-github  begun  1-fold-accents
2026-12-18T09:30:03+00:00  run 1  step 1  create-github  answered  1-fold-accents  acme/client-work#1
2026-12-18T09:30:03+00:00  run 1  step 1  create-github  done  1-fold-accents  acme/client-work#1
2026-12-18T09:30:03+00:00  run 1  step 2  write-github  begun  1-fold-accents  acme/client-work#1  state: Backlog to Todo
2026-12-18T09:30:04+00:00  run 1  step 2  write-github  done  1-fold-accents  acme/client-work#1  state: Backlog to Todo
```

A step is one entry or several that share its number. Before a write to GitHub or to a local issue, the sync run
commits the first entry, `begun`, which says what it is about to do. For a create, `answered` follows once GitHub
made the twin, with its number. The last entry says `done`, or `failed` with what GitHub answered. A step that
changes neither side is one entry, which says `done`: a pair found (`found`) or dropped (`drop`), a file under a
new path (`renamed`), a conflict (`conflict`), a twin that is gone (`gone`), an issue skipped (`skip`), a text that
was merged by lines and written (`merged`), and a pair that left every sync set of the sync config (`left`) or came
into one (`back`): one that had left, and one that the sync config did not make, as a pair made by hand, the first
time it merges it. A step whose last entry says neither `done` nor `failed` is open. Each entry holds the sync run
that wrote it, so the entries of a step that one sync run began and the next finished name both.

With `-j`, `log` prints `format`, `config`, and `entries`, a list with for each entry `at`, `run`, `digest`, the
digest of the sync config, `step`, `step_id`, which the entries of one step share, `local`, `github`, `attribute`,
`from`, `to`, `login`, the login a write to GitHub was made under, `result` (`begun`, `answered`, `done` or
`failed`) and `answer`. `log` asks GitHub nothing, needs no gh, and works while a sync run goes and for a sync
config that is retired. The log is on this machine alone, and nothing backs it up.

**A sync run that was cut off.** A write to GitHub cannot be undone, so a sync run does not commit at its end
alone: it commits step by step, and the log says how far it came. The next sync run of the same sync config
finishes the open steps before it plans, also where it then writes nothing more because nobody could agree to its
plan. Finishing a create writes the `twin` field and commits the pair, and no more: what the twin differs in from
its local issue, as the state, which a create cannot give, is a write of the plan, shown and agreed to as every
write. For a project sync, finishing also puts a new twin into the GitHub Project and takes a step of the project
that was begun and not made (see "A project sync").
A sync run of another sync config leaves the open steps alone, and creates no counterpart for an issue that
such a step names.

- **A create.** GitHub has no way to make a create safe to repeat. So the first entry of a create is committed
  before the request, and creates go one at a time. Where the step holds the number of the twin, the next sync run
  writes the `twin` field and commits the pair. Where it does not, the create is in doubt: the next sync run waits
  until the first entry is 15 seconds old, since a list of GitHub shows a new issue only some seconds after it was
  made, lists the issues that its login created in that repository since the step began, and takes the one with the
  title of the step as the twin. Where there is none, the create never happened, and the twin is created as usual.
  So no create is made twice. Where gh cannot list those issues, nobody knows whether GitHub made the twin, and
  the sync run is refused before it plans anything, since its plan would hold a local issue for that twin. A
  create that gets no answer while a sync run goes, and cannot be looked up either, ends the creates and the rounds
  of that sync run, which ends with 3. The twin is taken as GitHub holds it now: one that moved since at its new
  place. Where the twin cannot be read, or the local issue cannot, the step stays open and the sync run ends with
  3; a twin that was deleted ends the step.
- **The twin field.** For a new pair the sync run writes the `twin` field of the local issue first, and only then
  commits the pair with what both issues held. A stop between the two loses neither: the next sync run finds the
  field and the step, and commits the pair.
- **A write.** The next sync run reads both sides and merges the pair again. What both sides held when they were
  last equal moves only once both hold the new value, read back from GitHub's answer or from the local issue: so a
  write that GitHub took before the stop is not sent again, and one that it did not take is. The step ends with an
  entry of the sync run that finished it: `done` where the side holds the value, which that sync run reports as
  written, and `failed` where the write never happened, which is no failure of that sync run.

## Open items

## A project sync

A project sync pairs the issues of one project with the issues in one GitHub Project, whatever repository each of
those is in. Its local side is the board of one project in CoDuck, or the Markdown files that a pattern matches,
with a folder `archive` for the files that are out of the project.

The sync of a project has not been run against GitHub yet. It is built against GitHub's published schema for a
GitHub Project and tested against a stand-in that follows that schema, so try it first on a project you can afford
to mend by hand.

**The sync config.**

- `[project.github]` holds `project`, the GitHub Project, as `orgs/NAME/projects/NUMBER` or
  `users/NAME/projects/NUMBER`, and `create_in`, the repository in which a new twin is made, as `OWNER/NAME`. It
  must name one: GitHub makes no issue without a repository, and a GitHub Project names none for new issues.
- `[project.coduck]` holds `project`, the project in CoDuck, by its full name.
- `[project.files]` holds `glob` and `create_in`, as a product sync for files has them, and `archive`, the folder
  to which the sync moves a file whose twin is taken out of the GitHub Project. A path that `create_in` makes
  matches `glob` and does not lie in `archive`.

The smallest project sync, for a project in CoDuck:

```toml
format = 1

[project.coduck]
project = "12-parser-rewrite"

[project.github]
project = "orgs/acme/projects/7"
create_in = "acme/work"
```

A project sync for issues in a folder of files:

```toml
format = 1

[project.files]
glob = "~/work/rewrite/*.md"
create_in = "~/work/rewrite/{number}-{slug}.md"
archive = "~/work/rewrite/archive"

[project.github]
project = "users/ada/projects/3"
create_in = "ada/work"
```

**Registering one.** Both projects must exist: neither `coduck gh sync new` nor a sync run makes one. Beside what
it checks for every sync config, `new` refuses a project sync where the project in CoDuck is not there or its file
cannot be read; where the answers of GitHub name the scopes of the login of gh and `project` is none of them, which
`gh auth refresh -s project` gives; where gh cannot read the GitHub Project; and where GitHub says that the login may
not change it. The repository of `create_in` is checked as the repository of a product sync is.

**What is in the project.** In CoDuck an issue is in the project where it stands on the board, which is the list
`issues` of the project's file. An issue that is on the board only through an issue it is a part of is not in the
sync set, and gets no twin. A file is in the project where the pattern matches its path and it does not lie in
`archive`, whatever the pattern says, so `archive` can lie under the pattern. On GitHub an issue is in the project
where it is an item of the GitHub Project that is not archived. Pull requests and drafts among the items are left
out, and no plan or report names them.

**The first sync run.** Every issue on the board that passes the filters, so by default every one that is not in
`inbox` or `proposed`, gets a twin in the repository of `create_in`, whatever its product, and that twin is then put
into the GitHub Project by a request of its own. Every issue in the GitHub Project, whatever its repository, gets a
local issue: in CoDuck with the product of the project, on its board, at the end; for files at the path that
`create_in` gives. An issue that has a twin or a local issue already gets no second one: the one it has is put
into the project.

**In and out, from then on.** The sync keeps `projects` equal for its one project: an issue stands on the board
exactly when its twin is an item of the GitHub Project, and a file is out of `archive` exactly when its twin is.

- An issue that you take off the board has its twin taken out of the GitHub Project, and one that you put back has
  it put back. For files, moving a file into `archive` and back out of it does the same.
- A twin that a colleague takes out of the GitHub Project, by archiving or deleting its item, has its issue taken
  off the board, and one that is put back has its issue put back, at the end of the board. For files, the file is
  moved into `archive`, under its own name, and back to the path it had; where the sync does not know that path, to
  the path that `create_in` gives for its twin. Two files of one name, as `a/todo.md` and `b/todo.md` under a
  pattern with a wildcard for a folder, cannot both lie in `archive`: the sync writes over no file, so the move of
  the second is refused and is a failure that stays, an open item, until you give that file another name.
- A pair that the project sync meets for the first time with one of its two issues in the project and the other
  out, as one you made by writing `twin`, is put in on the side that is out.
- Once both are out, the pair is in no sync set of the project sync, and sync runs leave it alone until one of the
  two is put back.
- A twin that is transferred to another repository stays an item of the GitHub Project, under its new address. The
  sync knows it again among the items by its node id, GitHub's own id of the issue, which it keeps of every twin it
  read: the `twin` field follows the twin, and the twin gets no second local issue, also where its local issue is
  in no sync set, as a proposed one. This rests on the issue keeping its node id and its item when it is
  transferred, which, as all of a project sync, has not been run against GitHub.

A plan shows such a step as `put into`, `take out of` or `move to`, with the project or the path, and a report
lists it under `pushed`, for the GitHub Project, or `pulled`, for the board or the file, with the sync attribute
`projects`. After a yes at the terminal, an issue that was put onto the board or taken off it since the plan was
shown is skipped and named, as an issue that changed is.

A project sync whose `fields` leave `projects` out, or whose `excluded_fields` name it, still pairs the issues of
its two projects and still puts a new twin into the GitHub Project and a new local issue onto the board. It
carries no taking out, and puts no issue in that exists on both sides already.

**What a project sync never does.** It deletes no item: taking a twin out archives its item, which keeps what the
GitHub Project holds about it, and putting it back restores that same item. It changes no other project of either
issue: not another board that holds the local issue, and not another GitHub Project that holds its twin. It moves a
file only into `archive` and back, writes over no file there, and renames none. It closes and deletes no issue when
one leaves the project, and it syncs nothing of the project itself: not its title, its brief or the order of its
board.

**What a look costs.** GitHub gives no list of the items that changed since a time, so every look reads the whole
list of the items of the GitHub Project, a hundred at a request, and then reads by its number each issue of that
list whose update time is not the one the sync last read it with.

**A product sync and GitHub Projects.** A product sync writes no `projects`. Its GitHub filter can name
`projects`, each as `orgs/NAME/projects/NUMBER` or `users/NAME/projects/NUMBER`, with `{ all = [...] }` or
`{ any = [...] }`: every look then reads the list of the items of each of them, and only the issues of the
repository that are items as the filter asks are in its sync set. `new` refuses such a sync config where gh cannot
read one of those GitHub Projects. The local filter for CoDuck can name `projects` too, the projects in CoDuck
whose boards hold the issue.

**A sync run that was cut off.** Before a sync run puts a twin into the GitHub Project or takes it out, changes a
board or moves a file, it writes into the sync log what it is about to do. The next sync run of the sync config
reads whether the twin is an item, whether the issue stands on the board, or whether the file is still at its old
path, and takes the step only where that is not yet as the log says. Each entry that finishes the step holds the
sync run that wrote it: the report of that sync run lists the step under `pushed` or `pulled`, and names as a
failure a step that got no answer again and so stays open. It takes no such step for a local issue that is gone or
whose `twin` field names the twin no more: that step ends as `failed`, which is no failure of that sync run, as a
write that never happened is none. A new twin that was created and not yet put into the GitHub Project is put in
by the next sync run, where the GitHub Project holds no item of it. An item that a colleague archived meanwhile is
left archived, also that of an issue on GitHub whose new local issue was not committed yet: the sync run then takes
the local issue off the board, as for any twin that was taken out. A move that stopped once the file stood at its
new path and before it left the old one is finished, whether the file there is a second name of the file or a copy
of it.

## Assignees and milestone

## Watching for changes

## Comments

## Setting a sync config up by questions
