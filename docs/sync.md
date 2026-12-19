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
`stored/syncconfig/1/syncconfig.schema.json` among its files. Keys are spelled with underscores. You write the file
by hand, as this page shows, or have `coduck gh sync setup` build it from your answers
([Setting a sync config up by questions](#setting-a-sync-config-up-by-questions)).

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
row, and the plain words `open` and `closed` are the values: `closed` passes an issue that is closed, whatever the
reason. A value that the repository does not have is refused when the sync config is registered.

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

A sync config with each of the three filters written out. It syncs the issues that carry the label `python`, on
either side; of the local issues those in `todo` or `in progress` alone; and of the issues of the repository
those alone that `ada` or `octocat` opened:

```toml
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
```

The local filter stands under `coduck`, or under `files` for a folder of files, the GitHub filter under `github`,
and the filter of both sides under `sync`.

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
its text, its labels, its assignees and its milestone, with the state that its issue status maps to, and with the
issue on GitHub in `twin`. An issue that nobody looked at yet is in Backlog on GitHub and arrives as `inbox`. From
then on `coduck gh sync watch work` keeps both sides equal for as long as it runs, or you type `coduck gh sync run
work` when it suits: what a colleague changes on GitHub arrives in the issue, and what you change reaches GitHub.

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
  the built-in table of states, and the same string for a label, an assignee and a milestone, count as a part of
  the mapping of every sync config in that check. So a sync config with no row for `paused`, which the built-in
  table maps to Todo, is refused beside one whose row maps `paused` to In review, and one that leaves the label
  `bug` as it is beside one whose row maps it to `defect`;
- for CoDuck, where the sync config syncs assignees: in no other sync config of the same state repository that
  syncs them, not retired, your own name stands for another login, by its `username` or by the login gh runs as
  where it names none;
- gh can read the repository it names and the one in which it creates twins, each has issues, and the login of gh
  may push there or triage its issues;
- for a project sync, gh can read the GitHub Project and the login of gh may change it, as [A project
  sync](#a-project-sync) says; and gh can read each GitHub Project that the GitHub filter names;
- every issue status that a row of `sync.value_mappings.state` names is one of the repository, which for a project
  sync is the one it creates twins in. The sync finds the id of each issue status it knows by name then, and keeps
  it, so that a rename on GitHub breaks no row;
- every value that a `state` of the GitHub filter names is an issue status of the repository. The refusal names
  the value and lists the issue statuses the repository has. Where it has none, the value is `open` or `closed`,
  or the name of an issue status of the built-in table;
- where the repository in which it creates twins is public, you gave `-y`.

Neither the command nor the sync creates a product, a project, a repository or a GitHub Project.

With `-r OLD`, NAME takes the place of the sync config OLD: OLD is retired, and NAME goes on from the time up to
which OLD had read GitHub, where its filters ask GitHub for the same issues as those of OLD; where they ask for
others, its first look reads all that they can pass. It is refused while OLD has an open step, as `coduck gh sync
retire OLD` is, and for the same reason.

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

It is refused as well while the sync config has an open step, one that a sync run began and did not complete: the
refusal names the step, and `coduck gh sync run NAME` finishes it. Only a sync run of its own sync config finishes
an open step, and a retired sync config gets none, so that step would hold its issue back from every other sync
config for good. `coduck gh sync new -r NAME` retires NAME too, and is refused in the same words.

A sync config whose file beside the database is gone or changed gets no sync run, so nothing can finish its open
step. Such a sync config is retired all the same, by `retire` and by `new -r`, which is the way on from it. Its
open step then stays in the sync log, and no sync config creates a counterpart for the issue that the step names.

`retire` and `new` write the database of the sync. While another process holds a write of it open, as a sync run
does at each of its steps, they wait, and where that write does not end within 30 seconds they are refused, with
nothing written: run the command again.

## What the sync keeps on this machine

The sync keeps its own files in the folder `gh-sync` of CoDuck's [state folder](reference.md#where-the-state-folder-is), by default
`~/.local/state/coduck/gh-sync/`:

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

`coduck gh sync run [-j] [-y] NAME` makes one sync run of the sync config NAME: it reads both sides, works out what
each side changed, writes that to the other side, and prints a report. `coduck gh sync plan [-j] NAME` prints what a
sync run would do and writes nothing. `coduck gh sync log [-j] [-s TIME] NAME` prints what the sync runs of NAME
did. This version syncs the title, the text, the state, the labels, the assignees and the milestone of an issue,
for a project sync whether an issue is in the project, and for issues in CoDuck its comments, which "Comments"
below explains.

**What a sync run does**, in this order:

1. It takes the lock. One sync run goes at a time on a machine, whatever its sync config, and a second one is
   refused while the first goes.
2. It finishes what an earlier sync run of NAME began and did not complete (see "A sync run that was cut off").
3. It reads both sides: the local issues with their `twin` fields, and of GitHub the issues of the repository that
   the filters of the sync config can pass and that changed since its last look. Its first look reads all that
   they can pass, open and closed, which for a sync config without a filter is every issue of the repository (see
   "What a look of a product sync costs"). A twin that these lists cannot hold, as one in another repository or
   one that the GitHub filter does not pass, is read by its number. An issue that was transferred into
   the repository is in that list under a new address, and the sync knows it again as the twin it is, by the id
   GitHub gave the issue, which a transfer keeps: the `twin` field follows it, and it gets no second local issue,
   also where its local issue is in no sync set. A project sync reads the items of its GitHub Project in the place
   of that list (see "A project sync").
4. It works out its plan. The pairs come from the `twin` fields. A local issue of the sync config without a twin
   gets one, and an issue of the repository that no local issue names gets a local issue. For each pair and each
   sync attribute, what one side changed since the two were last equal is written to the other; what both changed
   to different values is a conflict, which is written nowhere.
5. It asks whether to write, or goes ahead (see below).
6. It carries the plan out, one request to GitHub at a time, with a second after each write: first the pairs cache
   is brought in line with the `twin` fields, then the twins are created, then the local issues, then pair by pair
   the writes to GitHub and the local ones, then, for a project sync, what puts an issue into the project or takes
   it out, and last the comments.
7. It prints its report, and ends with 0 where nothing is left and with 3 where something is.

**What a look of a product sync costs.** The cost of a look follows the sync set, not the size of the repository
and not how much changes in it. Every look, the first and every later one, asks GitHub for the issues of the
repository with what the GitHub filter and the filter of both sides can pass, as far as GitHub's list of issues
takes it: labels, a milestone, an assignee, an author, open or closed issues, and a time, which is the later of
the time up to which the sync config read the repository and the start of the day `since` in UTC. The sync applies
the filters itself to what comes back, so what it asks for may pass more than the filters do, and never less.

- GitHub gives the issues that hold every label it is asked for. So `{ all = [...] }` of labels is one list, and
  `{ any = [...] }` a list for each label. A label of the filter of both sides, which is a local value, goes as
  the one label on GitHub that means the same; where its attribute value mapping names several for it, or none,
  the labels of that filter are not sent.
- GitHub takes one milestone, one assignee and one author with a list. Several milestones, several authors and
  `any` of several assignees are a list for each, and of `all` of several assignees one is sent. A milestone that
  the repository lacks passes no issue, and the reviewer's name goes as the login it stands for.
- Where every state that the filters pass is one of an open issue, the lists hold open issues alone, and where
  every one is one of a closed issue, closed ones alone.
- Only one of labels, milestone, assignees and author is split into several lists: the first of them, in that
  order, that names several values, and ten at most. Another one that would need several lists is not sent, and
  the sync filters by it after it read.
- The local filter, a filter on `projects`, and a state that the filters pass for open and for closed issues
  alike ask GitHub for nothing.

An issue that passes what the sync asked for no more, as a twin that lost its label or was closed, is in none of
these lists. So every such look also asks GitHub when the issues it knows of the repository last changed, a
hundred of them in one request, and reads by its number each one that changed, was deleted or was transferred
since, and that its lists lack.

A sync config whose filters ask GitHub for nothing but a time reads the whole repository at its first look, a
hundred issues and pull requests at a request, and what changed since at each later one. On a repository of tens
of thousands of issues, give the sync config a filter that GitHub can take.

**The plan and the question.** A sync run writes nothing before you agreed, but for what an earlier sync run
began.

- Without `-y`, at a terminal, it prints its plan, as `plan` does, and asks `Write this? [y/N]`. After `y` or `yes`
  it writes what the plan showed, and no more, in one round. An issue that changed on either side after the plan
  was made is skipped and named, and the next sync run shows it. After any other answer it writes nothing. An
  interrupt at the question, Ctrl-C, ends it with 130 and one line that says nothing of the plan was written.
- Where standard input is no terminal, as for an agent, a script or a timer, it does not ask: it prints the plan,
  writes nothing, and ends with 3.
- A plan that holds no write to either side needs no yes: the sync run brings the pairs cache in line with the
  `twin` fields and ends.
- With `-y` it prints no plan and asks nothing. It then goes round: after a round that wrote, it reads both sides
  again and carries out what is left, so that what changed while it wrote is taken up, for three rounds at most.
- A sync run that you gave `-y`, as one whose question you answered with yes, is kept as your agreement to what
  the sync config creates, also where its plan held nothing to write. A sync run without `-y` whose plan holds no
  write asks nothing, and is no agreement.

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
sync run 4 of client
  created on GitHub  1-fold-accents  acme/client-work#1  in acme/client-work
  created on GitHub  2-sort-by-date  acme/client-work#2  in acme/client-work
  pushed             1-fold-accents  acme/client-work#1  state: Backlog to Todo
  pushed             2-sort-by-date  acme/client-work#2  state: Backlog to In progress
folder: /home/ada/.local/state/coduck/gh-sync/open/client
Nothing is left.
```

The number of a sync run counts for the machine: sync runs, and the steps of the sync log, are numbered over all
sync configs of the machine. So the first sync run of `client` is `sync run 4` here, after three sync runs of other
sync configs, and a first sync run has number 1 only where no sync config made one before it.

**The plan.** `plan` prints the sizes of the sets of the sync config and every step a sync run would take, in the
order it would take them: the pairs it would take into the pairs cache or drop from it, each issue it would create,
with the repository of a new twin and the product or the path of a new local issue, each sync attribute it would
write, with its value before and after, for a project sync each issue it would put into the project or take out of
it, and for issues in CoDuck each message it would post and each comment it would bring in. It writes nothing: not
to GitHub, not locally, and not to the database of the sync or its log. It takes no lock, so it also works while a
sync run goes.

After the steps, `plan` lists the open items that a sync run would leave, each in the line that the report of a
sync run prints for it: a mark, the local issue, the twin and the sync attribute. The mark is `C` for a conflict,
`W` for a merged text that waits for you, `F` for a write that failed for good, `G` for a twin that is gone, `H` for
a paired file that is no issue file, and `T` for a twin that two local issues name. A conflict is no step, so a pair
with a conflict and nothing to write shows here, under `A sync run would write nothing to either side.` `plan` ends
with 0 also where it lists open items: only `run` ends with 3 for them.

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
`create-local`, `write-github`, `write-local`, `put-in`, `take-out`, `move`, `post`, `receive` or `edit-message`),
`local`, `github`, `attribute`, `from`, `to`, and `where`, for a create and for a step of a project; `links`, with
`local` and `github`, each an address or null, and `shown_too_many`; `not_issue_files`, the files under the pattern
that are no issue files, each with `path`, `problem` and `github`; `open_items`, the open items a sync run would
leave, each with `kind`, `local`, `github`, `attribute` and `since`, as in the report, with `since` null, since a
plan keeps nothing; and `creates_left`. A text in `from` and `to` is the number of its lines and its digest,
`{"lines": 2, "digest": "..."}`, never the text, and a set of labels is a sorted list. An issue status is its name,
as `Todo`, in every document that `plan`, `run`, `log`, `watch` and `diff` print, as in their lines: the id by
which the sync knows an issue status stays inside the sync.

**What is written, and how.**

- A twin is created in the repository that the sync config creates in, and a twin that exists is written where it
  is, by its number, also in a repository that the sync config does not name.
- A twin is created open, with its title, its text, its labels, and the assignees and the milestone that GitHub
  can take there (see "Assignees and milestone"). Where the repository has issue statuses, the state of the local
  issue is then written as an issue status, by a request of its own: so the twin of an issue that is `complete` is
  created and then closed.
- Just before it writes to a twin, the sync run reads that twin again by its number. Where it changed since the
  look, the pair is merged again before anything is written; where it moved to another repository, the `twin` field
  follows it; where it was deleted, the pair is left alone and is an open item. After a yes at a terminal it reads
  the twin of every pair that the plan holds a step of, also of one that it writes locally alone, and skips the
  pair where the twin changed. A twin that moves between that read and the write is not written: the step fails,
  nothing is kept to wait for, and the next sync run follows the twin. An issue status is the one write that
  reaches such a twin, since GitHub takes it wherever the issue is: its step is done where the twin holds the
  issue status at its new place, and the twin is followed all the same, with `-y` by the next round.
- Every answer of GitHub is compared with what was sent, and so is what the local issue reads back after a write.
  Where a side holds another value after, the step has failed, but for a post, which [Comments](#comments) says
  more of.
- The names of labels and the logins of assignees are compared without regard to case, as GitHub knows them: in
  the merge, in the filters, and where an answer of GitHub is compared with what was sent. A local label
  `Kind-Docs` and the label `kind-docs` of the repository are one label: GitHub attaches its own for the one that
  was sent, the step is done, nothing is written for a difference of case alone, and each side keeps its own
  spelling.
- A text that both sides changed is merged by lines and written to each side that holds another text. The sync log
  marks such a text once it is written (`merged`), whether the merge went to both sides or to one.
- A request that fails in a way that goes away, as a network error or an answer of 500, is sent three times at
  most; a write that still got no answer is left open. A later round takes it up where it writes the same value
  still, and else writes by a step of its own, and the next sync run ends the step that stayed open. A write that
  GitHub refuses has failed for good: it is not sent again until either side changes, or until you ask for it with
  `coduck gh sync retry` (see "What waits for you").
- A local issue that cannot be created, as where the path of its file is taken, has failed in that sync run alone:
  the next sync run plans it again.
- The `twin` field is read again just before each pair is merged and each twin is created. An issue whose field
  changed while the sync run went is skipped and named, and the next sync run takes it up.
- No more than 400 issues are created on GitHub in an hour, over all sync configs of the machine. The creates
  beyond that are left for a later sync run, and the report says how many.
- A conflict or a failure does not stop a sync run: every other sync attribute and every other pair is carried.

**The report.** A sync run prints what it did: what it created on each side and where, what it wrote to GitHub
(`pushed`) and locally (`pulled`), the messages it posted, the comments it brought in and the edits of comments
that it took into their messages, the conflicts it found, the assignees and the milestones that stay local because
GitHub cannot take them, the pairs it found in a `twin` field and had not seen, the twins it followed to another
repository, the files it found under a new path, the pairs it dropped from the pairs cache, the pairs that are in
no sync set any more, the issues it skipped, the steps that failed or stayed open, the files that are no issue
files, the open items it left, the folder of open items, and how many creates are left. The report is made from
the sync log, so it holds what the log holds: a text as the number of its lines and its digest. A step that an
earlier sync run began and this one finished is in the report of this one, as a twin that was created, a write
that GitHub had taken or a message that was posted. One that this sync run found had never happened is no failure:
its plan takes up anew what is left of it.

With `-j`, `run` prints one JSON document. Where it printed its plan and wrote nothing, that is the document of
`plan -j`. Else it is the report: `format`, `config`, `run`, the number of the sync run, `status`, the exit status,
`pushed` and `pulled`, each a list with `local`, `github`, `attribute`, `from` and `to`; `created`, with `local` and
`github`, each a list with `local`, `github` and `where`; `posted`, `received` and `edited`, the edits of comments
taken into their messages, each a list with `local`,
`github`, `comment` and `message`; `conflicts`, with `local`, `github` and `attribute`, the conflicts that arose in
this sync run; `stays_local`, with `local`, `github`, `attribute` and `value`, what this sync run found that GitHub
cannot take, a list of names for `assignees` and the title for `milestone`; `left` and `edits`, with `local` and
`github`; `moved`, with `local`, `from` and `to`; `renamed`, with `from`, `to` and `github`; `dropped`, with
`local`, `github` and `why`, which is `unpaired` or `gone`; `skipped`, with `local` and `why`; `not_issue_files`;
`open_items`, every open item that waits, each with `kind`, `local`, `github`, `attribute` and `since`; `failures`,
with `local`, `github`, `attribute`, `step` and `answer`, and for a post that failed `message`, the id of its
message; `creates_left`; and `folder`, the folder of the open items of the sync config. At a terminal the plan and
the question then go to standard error, so that standard output holds the one document.

**The exit status.** `run` ends with 0 where nothing is left: nothing more to write, and no open item. It ends with
3 where something is left: an open item, also while there is nothing to write; a plan that holds a write and was
not carried out; a step that failed or stayed open; an issue that was skipped; or creates that are left for a later
sync run. It is refused, with 1 and nothing written: while another sync run goes on this machine; without gh, or
where gh cannot reach GitHub, the repository or the GitHub Project; where the product or the project that the sync
config names is gone; for files, where the folder that the pattern starts from is gone; for a sync config for
CoDuck while another state repository is the current one; and for a sync config that is retired. `plan` is refused
for the same, but for the lock.

Where gh has no login for GitHub, `run`, `plan` and `new` are refused in words that name it: `gh is not logged in
to GitHub, so it asked GitHub nothing: log in with gh auth login, and run this command again`. That is no failure
that goes away, as a GitHub that gh did not reach is: no request is sent again for it, a watch does not wait it
out and ends with 1 in those words, and a sync run that loses
the login while it writes ends there, with its step open for the next sync run. It is refused as any command is,
so it prints no report, with `-j` no document either: what it wrote until then is in the sync log, which `coduck
gh sync log NAME` prints, and `list` and `show` still give the sync run before it as the last one.

`run` ends with 1 as well, after its report, where it could not finish a step that an earlier sync run left open,
since its lookup on GitHub failed: as a create without an answer, where gh cannot list the issues its login created,
to see whether GitHub made the twin. The report names that step among the steps that failed, with what GitHub
answered, and its last line says so; it never says that nothing is left. Over such a create the sync run plans
nothing, and the next sync run looks the step up again: the open items stay as they were, with their texts in the
folder of open items, and so do the choices you made with `take`. The sync log gets one entry for each cause: a sync
run that fails as the one before it did names the step in its report and adds no entry. The same holds for the post of
a message without an answer, where gh cannot read the comments of the twin to see whether GitHub made the comment, and
for a step of the project of a project sync whose lookup gets no answer: the sync run carries out its plan, which
leaves the thread of that post alone, and ends with 1 while the step is open still.

**The sync log.** Every step of every sync run of a sync config is in the sync log, in the database of the sync,
and no entry of it is ever changed or removed. `coduck gh sync log NAME` prints it, a line for each entry, in the
order the entries were written, and with `-s TIME` the entries written at that time or later.

```
$ coduck gh sync log client
2026-12-18T09:30:02+00:00  run 4  step 8  create-github  begun  1-fold-accents
2026-12-18T09:30:03+00:00  run 4  step 8  create-github  answered  1-fold-accents  acme/client-work#1
2026-12-18T09:30:03+00:00  run 4  step 8  create-github  done  1-fold-accents  acme/client-work#1
2026-12-18T09:30:03+00:00  run 4  step 9  write-github  begun  1-fold-accents  acme/client-work#1  state: Backlog to Todo
2026-12-18T09:30:04+00:00  run 4  step 9  write-github  done  1-fold-accents  acme/client-work#1  state: Backlog to Todo
```

A step is one entry or several that share its number. Before a write to GitHub or to a local issue, the sync run
commits the first entry, `begun`, which says what it is about to do. For a create, `answered` follows once GitHub
made the twin, with its number, and for a post once GitHub made the comment, with its address. The last entry says
`done`, or `failed` with what GitHub answered. A step that changes neither side is one entry, which says `done`: a
pair found (`found`) or dropped (`drop`), a file under a new path (`renamed`), a conflict (`conflict`), a twin that
is gone (`gone`), an issue skipped (`skip`), a text that both sides changed and that was merged by lines and
written, to each side that held another text (`merged`), an assignee or a milestone that GitHub cannot take and
that stays local (`stays-local`), a choice of yours that the sync run took up (`take`), a failure it tried again
because you asked (`retry`), and a pair that left every sync set of the sync config (`left`) or came into one
(`back`): one that had left, and one that the sync config did not make, as a pair made by hand, the first time it
merges it. A step whose last entry says neither `done` nor `failed` is open. Each entry holds the sync run that
wrote it, so the entries of a step that one sync run began and the next finished name both. A step that stays open
can hold `begun` or `answered` more than once: a write that got no answer adds an entry that repeats what the step
said last, with why at the end of its line, and so does a later sync run that could not finish the step, once for
each cause: where the step says the same already, as after a sync run that failed alike, nothing is added. The line
of a write ends with the sync attribute and its value before and after. A step that writes nothing, as a conflict
and the mark of a merged text, holds no value: its line ends with the sync attribute alone, as `title`, and with
`-j` its `from` and its `to` are null.

With `-j`, `log` prints `format`, `config`, and `entries`, a list with for each entry `at`, `run`, `digest`, the
digest of the sync config, `step`, `step_id`, which the entries of one step share, `local`, `github`, `attribute`,
`from`, `to`, `login`, the login a write to GitHub was made under, `result` (`begun`, `answered`, `done` or
`failed`) and `answer`, which says why the step failed, as what GitHub answered, or why the entry left it open.
`log` asks GitHub nothing, needs no gh, and works while a sync run goes and for a sync
config that is retired. The log is on this machine alone, and nothing backs it up.

**A sync run that was cut off.** A write to GitHub cannot be undone, so a sync run does not commit at its end
alone: it commits step by step, and the log says how far it came. The next sync run of the same sync config
finishes the open steps before it plans, also where it then writes nothing more because nobody could agree to its
plan. Finishing a create writes the `twin` field and commits the pair, and no more: what the twin differs in from
its local issue, as the state, which a create cannot give, is a write of the plan, shown and agreed to as every
write. For a project sync, finishing also puts a new twin into the GitHub Project and takes a step of the project
that was begun and not made (see "A project sync"), and a post that was cut off is finished as "Comments" says. A
sync run of another sync config leaves the open steps alone: it creates no counterpart for an issue that such a
step names, and takes no step on the mirrored thread of one.

- **A create.** GitHub has no way to make a create safe to repeat. So the first entry of a create is committed
  before the request, and creates go one at a time. Where the step holds the number of the twin, the next sync run
  writes the `twin` field and commits the pair. Where it does not, the create is in doubt: the next sync run waits
  until the first entry is 15 seconds old, since a list of GitHub shows a new issue only some seconds after it was
  made, lists the issues that its login created in that repository since the step began, and takes the one with the
  title of the step as the twin. Where there is none, the create never happened, and the twin is created as usual.
  So no create is made twice. Where gh cannot list those issues, nobody knows whether GitHub made the twin, and
  the sync run ends before it plans anything, since its plan would hold a local issue for that twin: its report
  names the step, and it ends with 1. A create that gets no answer while a sync run goes, and cannot be looked up
  either, ends the creates and the rounds of that sync run, which ends with 3. The twin is taken as GitHub holds it
  now: one that moved since at its new place. Where the twin cannot be read, or the local issue cannot, the step
  stays open and the sync run ends with 3; a twin that was deleted ends the step.
- **The twin field.** For a new pair the sync run writes the `twin` field of the local issue first, and only then
  commits the pair with what both issues held. A stop between the two loses neither: the next sync run finds the
  field and the step, and commits the pair.
- **A write.** The next sync run reads both sides and merges the pair again. What both sides held when they were
  last equal moves only once both hold the new value, read back from GitHub's answer or from the local issue: so a
  write that GitHub took before the stop is not sent again, and one that it did not take is. The step ends with an
  entry of the sync run that finished it: `done` where the side holds the value, which that sync run reports as
  written, and `failed` where the write never happened, which is no failure of that sync run.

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
  to create, a message of a mirrored thread that GitHub refused to take, or a twin that the login of gh may not
  read. A write that was refused is not sent again until one of the two sides changes, and a message that was
  refused not before you ask. Take the cause away, then `coduck gh sync retry ISSUE`. A failure goes with its
  pair: the sync run that drops a pair from the pairs cache, as after you emptied the `twin` field, takes the
  failures kept for it out, and leaves no open item of them. A pair that only left the sync sets keeps them.
- `G`, **a twin that is gone**: a twin that was deleted on GitHub. Empty the `twin` field of the local issue to
  get a new twin, or write another issue into it.
- `H`, **a paired file that is no issue file any more**: a file that has a twin and whose header does not comply
  any more, or an issue in CoDuck with a twin that CoDuck cannot read. Mend the header.
- `T`, **a twin that is named twice**: an issue on GitHub that the `twin` fields of two or more local issues name.
  Change or empty the fields until one local issue names it.

`coduck gh sync run` and `coduck gh sync status` end with 3 while an open item remains.

Some things are reported and are no open item. A text that merged by lines with `text_merge = "auto"`, the default,
is written to each side that holds another text, and the sync run marks it `M` all the same, so that you can read
what the merge made of it. A file under the pattern that is no issue file and has no twin, as a README, is named in
the plan and in the report of every sync run, with what is wrong with it, and skipped; it changes no exit status.

**The folder of open items.** After every sync run the sync writes a folder among its own files,
`gh-sync/open/NAME/` in CoDuck's state folder, and `run` and `status` print its path, in a line `folder: PATH`:
`run` after every sync run that wrote it, also where no open item is left, and `status` once a sync run wrote one.
It is written anew as a whole each time, so it holds what the last sync run left and nothing older; a sync run
that only printed its plan and wrote nothing leaves it as it was. It holds:

- a file `STATUS`, with a line for each open item and for each thing the sync run did: the mark, the local issue,
  its twin and the sync attribute, each after a blank, with a hyphen where there is none. Besides the six marks
  above, `M` is a text that merged by lines and was written, to both sides or to the one that held another text,
  `>` a sync attribute written to GitHub, `<` one written locally, and `+` an issue created. A text of a file of
  your own that the sync run wrote for a choice is no merge by lines: it shows as its writes, `>` and `<`. An issue
  that a project sync put into its project or took out is a write of `projects`: `>` for the GitHub Project, and
  `<` for the board or the move of a file;
- for each pair with a `C`, a `W` or an `M` on its text, a folder with four files: `local.md`, the local text,
  `github.md`, the text on GitHub, `base.md`, the text of the sync base, and `merged.md`, the merge by lines of the
  two, with the marks of git where they clash. A pair that has no sync base has an empty `base.md`. The folder of an
  issue in CoDuck has its name, and that of a file the name of the file without `.md`, a hyphen and eight
  characters made from its path.

To settle a text with one you make of the two, mend a copy of `merged.md` and give that copy to `take`: the
next sync run writes the folder anew, and what you changed inside it goes with that.

**`coduck gh sync status [-j] NAME`** prints the open items that the last sync run of NAME left, a line each with
since when it waits, then the folder, or that there is none where no sync run wrote one yet, and how each kind
among them is settled. It ends with 3 while there is one, and with 0 otherwise. With `-j` it prints `format`,
`config`, `folder`, which is null where there is none, and `open_items`, each with its `kind` (`conflict`, `waits`,
`failure`, `gone`, `not-issue-file` or `named-twice`), `local`, `github`, `attribute` and `since`. The line of a
post that GitHub refused also names its message, as `message 5be07d21`, which `-j` gives as `message`.

**`coduck gh sync diff [-j] ISSUE [ATTRIBUTE]`** prints, for one pair, the local value, the value on GitHub and the
sync base of each sync attribute in which the two differ, or of the one you name. For a text it prints the merge by
lines. It reads the local issue as it is now and its twin as the sync last read it, so it asks GitHub nothing.
With `-j` it prints the values in full, an issue status by its name, as the text does.

**`coduck gh sync take ISSUE ATTRIBUTE SIDE`** settles a conflict or a merged text that waits. SIDE is `local` or
`github` for the value of that side, `merged` for the merge of a text that waits, or the path of a file that holds
the text you made of the two. It records the choice, and the next sync run writes it to both sides. `merged` is
the merge by lines as that sync run makes it, of the two texts as they are then. The text of a file is read when
you type the command, and written as it is, so the file may go after. A choice whose write is refused stays, with
the failure, and so does a choice of `local` for a milestone that the repository lacks, until the repository has
it. A choice that has nothing left to settle by the end of a sync run, as where the two sides came to hold the same
or the pair left the sync sets, is dropped: it never settles a later conflict that you did not see.

**`coduck gh sync retry ISSUE [ATTRIBUTE]`** makes the next sync run try again what failed for good for that pair,
or for one sync attribute of it. A choice of `take` for that sync attribute stays, so a choice whose write was
refused is written by that try.

ISSUE names the local issue of the pair: an issue in CoDuck as `coduck issue` names one, in full, by its id or by
its words, in the current state repository; a file by its path, absolute or from the folder you are in. Where you
reached that folder through a symbolic link, a path from it is read under the link first, as your shell names the
folder, and then under the folder the link leads to: the pattern of a sync config may name its files with either.
`status` and `diff` only read, and `take` and `retry` only record: none of the four needs gh, and all work while a
sync run goes. `take` and `retry` write the database of the sync, so they wait for a write of another process and
are refused where it does not end, as `retire` and `new` are.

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
take 14 text merged`. To change it first, mend a copy and give the copy, by its path from the folder you are in:

```
$ cp /home/ada/.local/state/coduck/gh-sync/open/work/14-add-y/merged.md add-y.md
$ coduck gh sync take 14 text add-y.md
the next sync run writes the text of add-y.md to the text of 14-add-y and of acme/work#43
```

The next sync run writes both choices to both sides, and ends with 0 once nothing else is left.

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

**Registering one.** Both projects must exist: neither `coduck gh sync new` nor a sync run makes one, and
`coduck gh sync setup` makes only a local project that you ask it for, after its last yes. Beside what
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

**What a look costs.** The cost of a look follows the sync set, not the size of the GitHub Project. Every look
asks GitHub for the list of the items of the GitHub Project, a hundred at a request, and sends with it what the
filters of the sync config can select, so that GitHub leaves the other items out:

- the labels of a filter: with `{ all = [...] }` the items that hold each of them, with `{ any = [...] }` those
  that hold one of them;
- open or closed, where every state that `[project.github.filters]` names is one of an open issue, or one of a
  closed issue;
- the assignees of a filter: with `{ any = [...] }` the items that are assigned to one of the logins, with
  `{ all = [...] }` those that are assigned to each;
- the milestones of a filter: the items that are in one of them.

All of it goes in one request for the list. The filter of GitHub is sent in its own names. A label, an assignee and
a milestone of `[sync.filters]` are sent as the name on GitHub that the value mapping gives them, where that is one
name. The look then reads by its number each issue of
the list whose update time is not the one the sync last read it with. So a first look reads one issue for each
item that the filters can pass, and a look after which nothing changed sends the request for the list and reads no
issue. The sync still applies every filter itself: what it sends only keeps GitHub from listing what no filter
passes.

An issue that the sync knows and that the list holds no more is asked about itself, a hundred in one request:
whether it changed, and whether it is an item of the GitHub Project still. That is the twin of a local issue of the
sync set, and an issue that the sync read as an item before and that passed its filters then. So a twin that lost
its label is read once more and stays in the project, and a twin that a colleague took out is known as taken out.
The sync never takes an issue for taken out because a list that was asked with a filter lacks it.

Not sent are an author, the states of `[sync.filters]`, and a label and a milestone whose name holds a double
quote or a comma. GitHub answers a word of a filter that it does not know with an empty list and no error, so the
sync sends only the words that were tried on GitHub: labels, open or closed, assignees and milestones. And which
issue statuses a local state stands for depends on the repository, while the items of a GitHub Project are of any
repository. A sync config whose filters name nothing that is sent, as one with no filter or with an author alone,
reads the whole list of items at every look, and at its first look every
issue of it: on a GitHub Project of 7,575 items that is 76 requests at every look and about 7,600 at the first.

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
failure a step that got no answer again and so stays open, with which it ends with 1, as for every step that an
earlier sync run left open and that it could not finish. It takes no such step for a local issue that is gone or
whose `twin` field names the twin no more: that step ends as `failed`, which is no failure of that sync run, as a
write that never happened is none. A new twin that was created and not yet put into the GitHub Project is put in
by the next sync run, where the GitHub Project holds no item of it. An item that a colleague archived meanwhile is
left archived, also that of an issue on GitHub whose new local issue was not committed yet: the sync run then takes
the local issue off the board, as for any twin that was taken out. A move that stopped once the file stood at its
new path and before it left the old one is finished, whether the file there is a second name of the file or a copy
of it.

## Assignees and milestone

`assignees` and `milestone` are sync attributes as `labels` and `state` are: a sync config syncs them unless its
`fields` leave them out or its `excluded_fields` name them.

**Assignees.** Locally an assignee is a line of text, in the field `assignees` of the header of an issue, and on
GitHub it is a login. The sync carries it as the text it is, in both directions: the local assignee `ada` is the
login `ada`. Two things change that.

- In CoDuck, your own name, the name the page writes under (`coduck.webuser`, else git's `user.name`), stands for a
  login: the one that `username` names under `github` in the sync config, or the login gh runs as where the sync
  config names none. So an issue that is assigned to you in CoDuck is assigned to that login on GitHub, and one
  that is assigned to that login on GitHub is assigned to you in CoDuck. That login, written as a local assignee
  in any case of its letters, is you as well: it reaches the twin as the login, and where the twin holds the
  login, a local issue that names the login or your name holds it already, so nothing is written and nobody is
  named twice. A folder of files has no such name: `username` does nothing there, and an assignee of a file is
  copied as the text it is.
- A row under `sync.value_mappings.assignees` maps another local name to a login:

  ```toml
  [[sync.value_mappings.assignees]]
  local = "Grace Hopper"
  github = "grace"
  ```

  A row that names your own name takes it over: it then stands for the login of that row, and the login it stood
  for has no counterpart any more, so that login written as a local assignee is not sent to the twin. A row that
  names your login for another name takes the login over, on both sides.

The assignees of a pair are merged one at a time: one that either side added is added on the other, and one that
either side took away is taken away there. They go to GitHub as additions and removals, never as a whole list.

Two sync configs of one state repository share its issues. So `coduck gh sync new` refuses a sync config that
syncs assignees where another one of the same state repository does and your name stands for another login there.

**Milestone.** Locally a milestone is one line of text, in the field `milestone`, and on GitHub it is a milestone
of the repository, which the sync knows by its title. The same title means the same on both sides, unless a row
under `sync.value_mappings.milestone` maps a local milestone to another title. A milestone that one side changed
is changed on the other, and one that one side took away is taken away there. No command of CoDuck sets the
milestone of an issue: it is written by hand, in the file, or by the sync.
[Writing a milestone by hand](issue.md#twin-assignees-and-milestone) says where: for an issue in CoDuck in its
file, in a clone of the state repository, and for a folder of files in the header of the file.

**What stays local.** GitHub refuses a whole request that names a login it cannot assign or a milestone the
repository does not have: the issue is not created, and nothing of the update is written. So the sync sends
neither.

- Before it sends a login, the sync asks GitHub whether that login can be assigned to the issues of the repository
  of the twin, once in a sync run for each login. GitHub answers that question exactly in case, though it assigns
  a login written in any case. So where it says no, the sync reads the list of the logins that can be assigned
  there, once in a sync run and only then, and a login that the list holds in another case is sent as the list
  spells it. The local issue keeps its own spelling.
- It reads the milestones of that repository, once in a sync run, and sends a milestone by the number GitHub gave
  it. It creates no milestone.

A local assignee that GitHub cannot assign, and a local milestone that the repository lacks, is not sent. It
stays in the local issue, the twin is created and written without it, and everything else of the issue is synced
as usual. The sync run that first finds it says so in its report, in a line `stays local`, and with `-j` in
`stays_local`:

```
  stays local        1-fold-accents  acme/work#1  milestone: 2.0
```

It also says so in the sync log, in an entry `stays-local` with the local issue, its twin, the sync attribute and
the values, which `coduck gh sync log` prints. A later sync run says it again only once the value changed:

```
2026-12-18T09:30:05+00:00  run 1  step 4  stays-local  done  1-fold-accents  acme/work#1  milestone: 2.0 stays local
```

It is no open item, and a sync run ends with 0 all the same. Once GitHub can take the value, because the login was
given access or the milestone was created there, the next sync run writes it. A twin in another repository than
the one the sync config names is asked about in its own repository.

Only what the sync would send stays local. A login or a milestone that the twin holds already is read as any
other, so what GitHub does with it arrives: a milestone that is renamed on GitHub gets its new title in the local
issue, one that is deleted there is taken out of the local issue, and an assignee that GitHub took off the twin is
taken off the local issue. And where a colleague gives the twin another milestone while yours stays local, both
sides changed: that is a conflict, which writes nothing, also once the repository has your milestone. You settle it
with `coduck gh sync take ISSUE milestone local`, or `github`; a choice of `local` waits while the repository lacks
your milestone, and is written once it has it.

A pair of which the sync does not know what its two issues last shared is no exception: one you made by writing
`twin` yourself, and every pair on another machine or after the folder of the sync was lost. A milestone that the
repository lacks stays local there too, whatever the twin holds, and is no conflict. Once the repository has it,
the two issues of such a pair hold milestones that differ, which is a conflict, as everything else is in which
they differ.

Should GitHub leave a login out of an addition all the same, the answer holds other assignees than the sync sent:
that step has failed, as any step whose answer differs from what was sent.

**In a filter.** The filters can name `assignees` and `milestone`. The filter of both sides is written with local
values, so there your own name stands for its login, and a local milestone for the title a row maps it to. The
local filter names the values as the local issues hold them, and the GitHub filter logins and titles.

**An assignment can move an issue status.** GitHub's documentation says that GitHub itself moves an issue with no
issue status, or in Backlog, to Todo when a person is assigned to it. The sync does nothing of its own for that:
where GitHub makes such a move, also after an assignee that the sync wrote, it arrives as a change made on GitHub,
and with the built-in table of states an issue in `inbox` then becomes `todo` in the next sync run.

## Watching for changes

`coduck gh sync watch [-j] NAME` runs until it is stopped, and makes a sync run of the sync config NAME whenever
something changed, so that the two sides stay equal without anyone typing `run`. It is for issues in CoDuck alone.

**What starts a sync run.** The watch makes one sync run as it starts, and from then on:

- one for each change of a local issue that the sync config syncs: an issue that its last sync run had in its
  sync set or merged with its twin, or that is in its sync set after the change. A change of any other issue starts
  none, as one of an issue that only another sync config syncs. The watch hears of a change as `coduck watch` does,
  within a quarter of a second of one that CoDuck made and within three seconds of one made by hand;
- for a project sync, one for each change of the board of its project, as when an issue is put onto the board or
  taken off it;
- one at every poll of GitHub: `poll_interval` seconds after its last sync run ended, 300 where the sync config
  names none. What a colleague changes on GitHub arrives then;
- one at once when you settle an open item of one of those issues from another terminal, with `take` or `retry`,
  which only record your choice.

What the sync itself writes starts no sync run. It writes into CoDuck under the name `gh-sync`, and the watch leaves
the changes made under that name out, as `coduck watch` leaves out those of its caller. A comment that the sync
brings in is the one thing it writes under another name, the login of its author: the watch hears it as anyone's
change and makes one more sync run, which finds nothing to write.

**It writes without asking**, and goes round as `run -y` does. **It never makes the first creates** of a sync
config. Until one `coduck gh sync run NAME` was agreed to, at its question or with `-y`, the watch creates no issue
on either side, says so once on standard error, and writes only what needs no create, as the pairs that `twin`
fields make. A sync run that you gave `-y` is that agreement also where its plan held nothing to write; one
without `-y` whose plan held nothing to write asked nothing and is none. A sync run of the watch that held a
create back ends with 3, as one that leaves
creates for a later sync run, so `coduck gh sync show NAME` says that something is left. Once a sync run was agreed
to, also while the watch goes, the watch creates by itself: a twin for a local issue that comes into the sync set,
a local issue for an issue that a colleague opens, and the creates that the limit of an hour left over.

**What it prints.** For each step that a sync run takes, the watch prints one line once the step ended, the line
that `coduck gh sync log` prints for the entry that ended it. For each open item it prints one line when the open
item arises and none while it waits: `open item`, its kind (`conflict`, `waits`, `failure`, `gone`,
`not-issue-file` or `named-twice`), the local issue, the twin and the sync attribute. A sync run that had nothing to
do prints nothing.

```
$ coduck gh sync watch work
2026-12-18T09:41:07+00:00  run 3  step 5  write-github  done  2-sort-by-date  acme/work#2  state: Todo to In progress
2026-12-18T09:52:31+00:00  run 4  step 6  conflict  done  1-fold-accents  acme/work#1  title
open item  conflict  1-fold-accents  acme/work#1  title
2026-12-18T10:03:44+00:00  run 5  step 7  write-github  done  2-sort-by-date  acme/work#2  labels: none to search
2026-12-18T10:03:45+00:00  run 5  step 8  write-local  done  2-sort-by-date  acme/work#2  text: 1 line to 1 line
```

With `-j` it prints each entry of the sync log that its sync runs write, as it is written, one JSON object on a
line: `config`, the sync config, and then the fields of an entry of `log -j`, `at`, `run`, `digest`, `step`,
`step_id`, `local`, `github`, `attribute`, `from`, `to`, `login`, `result` and `answer`. It then prints nothing
else on standard output.

**An open item does not stop the watch.** It prints the open item and goes on with everything else. Settle it from
another terminal while the watch runs, and the watch makes a sync run for your choice at once. A watch that runs out
of sight, as a service, shows its open items in what it prints, in `status`, in `coduck gh sync list`, which
counts them, and to an agent that follows the lines of `watch -j`. There a conflict, a merged text that waits and a
twin that is gone each are an entry of their own, and a failure that stays is a step whose last entry says
`failed`. Not every such step is an open item: a step that an earlier sync run left open, and that the sync run
takes up again, says `failed` as well. A twin that is named twice and a paired issue that is no issue file are in
no entry of the sync log. So an agent that follows `watch -j` reads `coduck gh sync list` to tell whether an open
item waits. CoDuck's page does not show them.

**One sync run at a time.** While another sync run goes on this machine the watch is not refused: it waits for its
turn. It holds the lock only while it makes a sync run, so `coduck gh sync run` works beside a watch, between two
of its sync runs.

**How it ends.** Stop the watch with an interrupt, Ctrl-C at a terminal, which ends it with 130. It ends by itself
with 1, and the reason on standard error, once it can no longer work: gh is no longer on the PATH; gh has no
login for GitHub, which the watch says in the words that name `gh auth login`, as `run` does; GitHub refuses gh the
repository or the GitHub Project of the sync config; the product or the project that the sync config names is
gone; the sync config was retired, also while the watch waited for its turn; or its output was closed, as when the
program that read it is gone. Where the output is closed while a sync run goes, the watch carries that sync run to
its end first. A gh that got no answer from GitHub, as one that is off the network, is no reason to end: the watch
says so in one line on standard error, with what gh said, starts no sync run before its next poll, whatever
changes meanwhile, and goes on then. The same holds where an earlier sync run left
a create without an answer and gh gets no answer when it lists the issues that its login created: the watch waits
for a poll at which the list comes, and its sync run then finishes that create. It ends with 1 only where GitHub
refuses that list.

The watch works on the state repository that was current when it started, whatever `coduck state switch` makes
current later.

**Files.** For a sync config for files `watch` is refused. Run `coduck gh sync run NAME` at an interval, as from a
timer, or from a watcher of the files; `poll_interval` does nothing for files.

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
  message holds the address of its comment, and the page no longer says "not synced". GitHub says that a comment
  holds no more than 65536 characters, so CoDuck refuses a longer message where it is written into a mirrored
  thread, by `coduck issue reply` and on the page alike, and Mirror on a thread that holds one; every other thread
  takes a message of any length. On GitHub a comment of 66,040 plain letters was taken and one of 270,044 was
  refused, as `Body is too long (maximum is 65536 characters)`, each seen once: the limit that GitHub holds is not
  the one it names, and CoDuck holds to the one it names.
- It brings in every comment of the twin whose address no message holds, as a message under the GitHub login of
  its author, at the time of the comment. The thread shows its messages by time. A comment that arrives is never
  refused for its length. Its time is written in the form that every other message has, as
  `2026-12-18T06:19:48+00:00`, whatever form GitHub gave it in.
- It follows an edit: where a comment that was made or edited since the comments of the twin were last read holds
  another text than its message, the message takes that text, and the page shows the earlier ones. That is an edit
  on GitHub, and also a text that GitHub keeps otherwise than the sync sent it. A comment that was deleted on
  GitHub keeps its message. A message is not edited locally.

The address that a message holds is what pairs it with its comment, as the `twin` field pairs two issues. It is
kept with the message, in the state repository, and travels with it to every machine. The sync reads the number of
the comment from it, the digits at its end: GitHub keeps that number when it transfers the issue to another
repository, and changes the rest of the address, so the comments of a twin that moved do not arrive a second time.
The database of the sync decides no pairing: nothing is posted twice and nothing arrives twice, also after that
database was lost. A message that holds an address counts as posted for good. After the issue got another twin it
is not posted there again, and the comments of the new twin arrive after it. Where the `twin` field is emptied, the
thread keeps its messages and the sync leaves it alone.

The sync reads the comments of a twin where a look found that the twin changed since its comments were last read,
as a new comment does, and for every twin at the first look. So an edit of a comment is followed once the update
time of its issue moves. On GitHub an edit of a comment and a deletion of one both moved that time, to the time of
the edit or the deletion, and the list of changed issues, which a look reads, showed the issue 6 to 11 seconds
later: so a sync run made within those seconds does not see the edit, and the next one follows it. The list of an
issue's comments showed a new comment at once, less than a second after it was made. Each was seen on GitHub and
measured once, and is no promise of GitHub. A twin whose comments cannot
be read is an open item of that sync run, which then takes no step on its thread.

**The plan, the report and the log.** `plan` names each step: `post` with the id of the message, `receive` with
the address of the comment, and `edit-message` with both. The report of a sync run holds `posted` and `received`,
each with `local`, `github`, `comment`, the address of the comment, and `message`, the id of the message, and
names each edit of a comment that it took into its message the same way, in `edited`:

```
sync run 4 of client
  posted             1-fold-accents  acme/client-work#1  message 5be07d21 as https://github.com/acme/client-work/issues/1#issuecomment-31
  received           1-fold-accents  acme/client-work#1  https://github.com/acme/client-work/issues/1#issuecomment-30 as message 9c1f0a2e
  edit taken         1-fold-accents  acme/client-work#1  https://github.com/acme/client-work/issues/1#issuecomment-12 into message 41d0c7be
folder: /home/ada/.local/state/coduck/gh-sync/open/client
Nothing is left.
```

The sync log holds a step for each, and never the text of a message: a `post` as `begun`, `answered` with the
address that GitHub gave, and `done`; a `receive` as `begun` and `done`, which names the message; and an
`edit-message` as `begun` and `done`.

**A post that was cut off, and one that fails.** GitHub has no way to make a post safe to repeat. So the first
entry of a post is committed before the request, posts go one at a time, and a post that got no answer is not sent
again by the same sync run: its step stays open. While a post of a thread is open, no sync run takes a step on that
thread, in a later round or a later sync run, whichever sync config began the post: nothing more of it is posted,
and no comment of its twin is brought in, since the post may have made a comment that no message holds the address
of yet. The next sync run of the sync config that began the post, before it plans, waits until the first entry of
the step is 15 seconds old, as for a create in doubt, and reads the comments that its own login wrote on the twin
since the step began. Where one of them has the text of the message and is the comment of no other message, that is
its comment, and its address is written into the message; where none has, the message is posted as usual; and where
the comments cannot be read, the post stays open, and the sync run names it in its report and ends with 1, as for a
create that it cannot look up, once it carried out its plan. So no message is posted twice. The wait stays, though
the list of comments showed a new comment at once the one time that was measured. A comment that was brought in
and whose step was cut off is brought in again, which writes nothing where its message is there, and an edit whose
step was cut off is followed again where its message does not have the text of its comment.

The answer of a post is compared with the text that was sent, as every answer is. Where GitHub keeps another text,
the post is done all the same, since its comment is there and a step that failed would have the message posted
again: the last entry of the step says that GitHub keeps another text, and the message takes that text as an edit
once the comments of the twin are read.

A post that GitHub refuses has failed for good: it is an open item of the kind `failure`, and the sync run ends
with 3. The line of the failure names the message, as `message 5be07d21`, in the report of the sync run, in
`status` and in `log`, and with `-j` the failure of the report and the open item of `status` hold its id as
`message`. The messages behind it in the thread wait, so that the comments keep the order of the thread, while
comments still arrive. `retry` of the issue makes the next sync run post it again. A twin that was transferred
between the look of a sync run and its post is another matter: GitHub answers with where the issue went and makes
no comment, so that step has failed and the sync run ends with 3, but no failure stays, and the next sync run
follows the twin and posts the message there.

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
   `~/work/issues/*.md`, and it shows how many files match, which of them are no issue files and why, and the states
   and the labels in use. A repository or a GitHub Project is typed, as `acme/work` or `orgs/acme/projects/7`, and
   it shows the login that gh runs as and what is there: for a repository whether it is private or public, how many
   issues it holds, the closed ones among them, since they are synced too, what that login may do in it, its issue
   statuses and its labels, ten of them and how many more there are; it asks GitHub for that number and for the
   labels, and reads no issue for either, so a repository of any size is shown as fast; for a
   GitHub Project its issues by repository, and the pull requests, the drafts and the items that login may not see,
   which a sync leaves out. Where gh lacks the scope `project`, it says so in one sentence, which names
   `gh auth refresh -s project`, and asks again.
3. Its counterpart on the other side, in the same way. For a local project that is missing, choose "a new project":
   `setup` asks for its title and its product. It makes no product, no repository and no GitHub Project.
4. Where a new issue is made, where that is still open: for a project sync the repository of a new twin, by default
   the one that holds most issues of the GitHub Project; for files the path of a new file, and for a project sync
   the folder `archive`.
5. Which issues: all of them by default, or a part, by any of the three filters, one sync attribute at a time.
   Before it asks which filter you set, it says in a line each what the three are. For CoDuck it says how many
   issues in `inbox` or `proposed` the default filter keeps local, also for a part, where these are the issues
   that your filters pass; a local filter that names a state sets the default filter aside, and then it says
   nothing of it. After the filters it says how many issues of each side are in the sync set: the local ones, and
   those of the repository, for which it asks GitHub for the issues that your filters can pass, as a look does. The
   state of the GitHub filter holds issue statuses, which it names, and it takes no other name there.
6. What is synced: everything this version syncs by default, or a choice of the sync attributes that are synced
   and of those that are left out.
7. Which values mean the same. It asks nothing where the built-in table of states fits. For an issue status that the
   owner of a repository made, it offers the local states. The return key leaves the issue status without a
   counterpart; a state you choose gets a row by which the issue status arrives as that state and nothing else
   changes, but for `paused`, which is written as that issue status from then on. For a state word of your files
   that is none of the seven states, it offers the issue statuses of the repository, with no default: without a row
   the files in that state are no issue files, and the sync leaves them out. After each row it says what the row
   changed.
8. More settings, only after a yes: `since`, `text_merge`, `poll_interval`, for CoDuck `username`, with your name
   in CoDuck shown above the question, for a product sync another product for a new local issue and another
   repository for a new twin, and rows of an attribute
   value mapping. The return key leaves a setting out of the sync config. A value that holds a comma is typed as
   TOML writes a string or a list, as `["a, b", "c"]`.
9. The name, by default the words of the local side, and the file the sync config is kept in, by default
   `NAME.toml` in the folder `setup` runs in. Where a sync config has that name already, a line says so and the
   question has no default. A file that is there already is not taken. The file is yours to keep.

**The last question.** `setup` then prints the sync config it built and runs the checks of `coduck gh sync new`: a
sync config that `new` would refuse is refused here, with nothing written. It prints how many issues a first sync
run would create on each side, with the links of `coduck gh sync plan` to look at those issues first. Where the
repository in which twins are made is public, it asks about that in a question of its own, whose default is no. Its
last question is `Register it? [yes]`. Nothing is written anywhere before the yes to it. After the yes it makes the
local project you asked for, as `coduck project new` makes one, writes the file, and registers the sync config, as
`new` would register that file. A no ends `setup` with 0, and an end of the input or an interrupt at any question
with 1, each with nothing written and nothing registered. No issue is created by any of this: `coduck gh sync run
NAME` makes the first sync run.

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
  private, no issues yet. octocat may write issues and create labels there.
  The repository has the issue statuses Draft, Backlog, Todo, In progress, In review, Done, Not planned and Duplicate.
  Labels: bug, documentation, duplicate, enhancement, good first issue, help wanted, invalid, question, wontfix.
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

A sync run would create 21 issues on GitHub and 0 issues locally.
To look at them first:
  on this machine  http://localhost:8090/issues?product=2-python-client&state=all
                   (also shows 75 issues that a sync run would not create)
Register it? [yes]
>
wrote /home/ada/python-client.toml
registered sync config python-client: product 2-python-client in default with acme/python-client-work
```
