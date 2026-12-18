# The CoDuck CLI, for agents and humans

The `coduck` command reads and writes everything CoDuck keeps: products, projects, issues and reviews, as
[Concepts](concepts.md) describes them. What you do in the page, an agent does with the command, and each sees what the
other did within a second. That is what makes CoDuck a place to work with agents: you read, comment and decide in the
page, and your agents open reviews, answer your comments, report what they find and keep the work up to date from
their own terminals.

This page describes the command and the ways of working with agents it supports. An agent gets its own instructions
from the skill that ships with the command, which `coduck skill` prints, and `coduck docs` prints this page and the
others in a terminal.

## The shape of the command

```
coduck [-C DIR] [-n NAME] THING VERB ...
```

A command names a thing and then what to do with it:

| Thing | What its verbs do |
|-|-|
| `review` | open, read and answer the reviews of branches |
| `issue` | report, read and change issues, and read and write their comments |
| `project` | make, read and change projects, their briefs, boards and comments |
| `product` | make and change products, and tell CoDuck which clone belongs to which |
| `server` | run the server of the page |
| `state` | CoDuck's own repository: its remote, joining it from another machine, backing it up |

Two commands start work with git or gh and open the review in the same step, `coduck worktree add` and
`coduck gh pr checkout`, and `coduck clone` clones a repository and remembers the clone for its product. A few cut
across things: `coduck watch`, `coduck held`, `coduck changes`, `coduck skill`, `coduck docs`, `coduck link`,
`coduck version` and `coduck upgrade`, which a person runs and an agent never does unless asked, as
[Upgrading](upgrading.md) says. Two groups work with a program beside CoDuck, `coduck gh` and `coduck herdr`, as
[Integrations](#integrations) says.

Every level has `-h`: `coduck -h` lists the things, `coduck issue -h` the verbs of an issue, and
`coduck issue new -h` says what that verb takes and does. A word that is no command is refused, with the command
you probably meant when there is one:

```
coduck: issues is no command, did you mean issue? coduck -h lists them
```

## Who writes: the name

Everything shows who made it. The page writes under your name. A command writes under the name its session gives
with `-n`, before the thing:

```sh
coduck -n builder issue set 5 state "in progress"
```

Give each agent session a name of its own. It is how you tell your agents apart in the page, and how an agent tells
news from its own writes: `coduck review wait` wakes on what another name wrote, never on the caller's own. A command
without `-n` writes under one shared name, `agent` unless the git setting `coduck.cliuser` gives another. No command
can take the page's name with `-n`.

## Naming a thing

- A product, a project and an issue are named by their id, `5`, by the words of their first title, or in full,
  `5-search-misses-notes-with-accents`. The id is short and never changes.
- A review is named by its product and its branch, `1-lantern:accent-search`, or by the branch alone. A command run
  in the worktree that has the branch checked out needs no name at all: it works on the open review of that branch.
  `-r REVIEW` names another.
- `-C DIR` runs a command as if it was started in that folder.

## Reading

`list` and `show` print for a person, one thing or one field to a line:

```sh
coduck issue show 5
```

```
issue 5-search-misses-notes-with-accents: Search misses notes with accents
product: 1-lantern (Lantern)
state: todo
labels: defect, search
reviews: 1-lantern:accent-search (open)
```

Who made it and who changed it last, its text and a last line `version: ...` follow. With `-j` the same commands print
JSON, for a script or an agent that wants fields and not lines: `coduck issue list -p lantern -s todo -j`.

## Writing

A verb that takes a text takes it from a Markdown file, or from standard input with `-` in the file's place. For an
issue, a project and a product, the first heading of level one in the file is the title, or `-t` gives it; the
description of a review starts with its title.

```sh
coduck -n scout issue new -p lantern -t "Search misses notes with accents" defect.md
```

Every change is one commit in CoDuck's repository, made at once. A command's change is made over whatever is there:
of two commands that set the same field, the last one stands, and the history keeps both. The page is more careful
with a text that someone else changed while you edited it: it merges what was changed in other lines and refuses to
save over the same lines.

## The loop: read what waits, act, wait

An agent that works with you on a review, an issue or a project goes round one loop.

**Read what waits on it.** `show -u` prints only that: the open threads whose last word is someone else's, and on a
review the edits you made that it has not taken in.

```sh
coduck -n builder review show -u
```

```
thread 226eff0a on search.py, line 9, open, now line 9
  on search.py, line 9 at 5267f295817735e743ee2d2beaf706334f7a1c15:
  |     return [n for n in notes if plain(words) in plain(n)]
  Ada at 2026-12-10T20:51:47+00:00:
    Should a search for "strasse" find "Straße" too?

version: 84bd44972d625d7ad422fddddcb3da01
```

**Act.** It changes the branch, takes your edits in with `coduck review pull` and commits them, and answers each
thread:

```sh
coduck -n builder review reply 226eff0a answer.md
```

**Wait**, from the version it read:

```sh
coduck -n builder review wait -s 84bd44972d625d7ad422fddddcb3da01
```

`wait` returns as soon as there is news, prints what arrived and exits 0. News is what someone else wrote in the
review, a message, a resolve, an edit, a new description, and the review being marked done; a note or a label is
none. Because it counts from the version the agent read, nothing that arrived while the agent acted is missed. It
costs next to nothing while it waits, so an agent leaves it running, for hours if that is how long you take.
`-t SECONDS` gives it a limit, after which it exits 1.

The comments on an issue and on a project work the same way: `coduck issue show -u 5`, `coduck issue reply`,
`coduck issue wait`, and the same verbs of `project`.

## Working with agents

### An agent brings you a change

The agent commits its work on a branch and opens a review, as a part of the issue it worked on:

```sh
coduck -n builder review new -c 5 description.md
```

You read the change in the page, comment and edit; the agent goes round the loop above. When you approve, the agent
pushes the branch and says that nothing more is in flight with `coduck review ready`. You mark the review done once
the work has landed. [Managing work](managing-work.md#reviews-in-the-work) shows the review beside the issue.

An agent can also start the work and the review in one step: `coduck worktree add` makes a worktree with git and
opens the review of its branch, and `coduck gh pr checkout` checks out a pull request with gh and opens its review.

### An agent scopes work with you

You say what you want; the agent proposes a project, its brief and its issues in the conversation, and once you
agree it writes them: `coduck project new`, `coduck issue new -i PROJECT` for an issue on the board,
`coduck issue new -c ISSUE` for a part of an issue, and `coduck issue add ISSUE blocked-by OTHER`. The issues arrive
as `proposed`, and you accept them in the page. [Managing work](managing-work.md#running-a-project) walks through it.

### Agents report what they find

An agent that comes across a defect outside its task reports it and goes on with its own work:

```sh
coduck -n scout issue new -p lantern -t "Search misses notes with accents" defect.md
```

It lands in the inbox, where you triage it. Nothing an agent finds is lost in a transcript.

### An agent looks after the issues

An agent that keeps a product's issues in order reads the inbox with `coduck issue inbox` and a product's issues
with `coduck issue list -p PRODUCT`, and follows every change as it happens:

```sh
coduck -n keeper watch -k issue -p lantern
```

`watch` prints one line of JSON for each change, by anyone but the caller, and runs until it is stopped:

```
{"at": "2026-12-10T16:57:38+00:00", "kind": "issue", "name": "5-search-misses-notes-with-accents", "event": "file", "action": "create", "by": "scout", "role": "agent", "state": "todo", "product": "1-lantern", "labels": ["defect", "search"]}
```

The line is shortened here: it also holds the commit and its subject. `state`, `product` and `labels` are the issue's
as it is when the line is printed. Without `-k`, `watch` follows issues, projects and reviews alike: a line of the
kind `project` says that the project's file changed, as when an issue is put onto its board or taken off it, and
`-k project` prints those lines alone.

### An agent speaks for you, when you tell it to

From your own conversation with an agent you can have it post your words into a review: `coduck review reply -w` and
`coduck review comment -w` post a message as yours, and record the session it came through. It is your word in the
review, so an agent does this only when you told it to.

A message with `-i` carries the mark "needs input": it ends an approval, so that the review comes back to you. An
agent uses it when it needs you again after you approved, as when a check fails after the push.

### Several agents and several machines

- **Several agents** work on one thing at once, each under its own name. What one writes is news for the others.
- **Several machines** share the work once CoDuck's repository has a remote: `coduck state remote set URL` on the
  first machine and `coduck state join NAME URL` on each other one. The server pushes every change and brings in what
  the other machines pushed.
- **A change that could not be merged** with what another machine wrote is held back and not lost:
  `coduck held list` shows it, and `coduck held retry ID` and `coduck held drop ID` decide it.

## Integrations

Some commands work with a program beside CoDuck and are named after it: `coduck gh` runs gh, GitHub's command
line program, and `coduck herdr` works with herdr, a terminal workspace for coding agents. CoDuck needs neither:
without the program, a command that runs it says so, and everything else works as before. `coduck gh pr link` and
`coduck herdr marks line` run no program and need none.

- **gh.** `coduck gh pr checkout` checks a pull request out and opens its review. `coduck gh pr link` prints the
  address that opens GitHub's form for a new pull request, filled in, so that you open it with one click.
  `coduck gh pr watch` waits for news on a branch's pull request, a check that failed, a review, a merge, so that
  an agent carries it into the review.
- **The GitHub sync.** `coduck gh sync` keeps the issues of a product, those on the board of a project, or the
  Markdown files of a folder of your own, equal to the issues of a repository on GitHub or of a GitHub Project, in
  both directions. A sync config, a TOML file, says which issues and how. `coduck gh sync setup` builds one by
  questions at a terminal, and registers it after your yes. `coduck gh sync new NAME FILE` checks one that you
  wrote against both sides and registers it under a name,
  writing nothing to either side; `coduck gh sync list` and `coduck gh sync show NAME` print what is registered,
  `coduck gh sync list ISSUE` says which sync configs select an issue, and `coduck gh sync retire NAME` ends one.
  `coduck gh sync run NAME` makes one sync run: it prints its plan and asks before it writes, or with `-y` writes
  without asking, and ends with 3 where something is left, as a conflict. `coduck gh sync plan NAME` prints what a
  sync run would do and writes nothing, and `coduck gh sync log NAME` prints what the sync runs did.
  `coduck gh sync watch NAME` runs until it is stopped and makes a sync run whenever something changed, on this
  machine or on GitHub, writing without asking; it creates nothing until one `coduck gh sync run NAME` was agreed
  to. `coduck gh sync status NAME` lists what a sync run left for you to settle, and ends with 3 while anything
  waits; `coduck gh sync diff ISSUE` prints both values of a pair, `coduck gh sync take ISSUE ATTRIBUTE SIDE`
  chooses one for the next sync run to write, and `coduck gh sync retry ISSUE` makes it try a failure again.
  `setup`, `new`, `plan`, `run` and `watch` run gh. [The GitHub sync](sync.md) explains it.
- **herdr.** `coduck herdr marks watch`, run as a service, shows in herdr's sidebar which sessions have open
  reviews and which of those wait on you, and `coduck herdr marks line` gives a session's status line the links
  to its reviews. `coduck herdr discuss ADDRESS` takes one thread of a review into a discussion with you in a new
  tab, in a fork of the review's own session.

## Giving an agent the command

- **Install** CoDuck where the agent runs, as the [Quickstart](../README.md#quickstart) says.
- **Give it the skill.** `coduck skill` prints the instructions for an agent, for the version installed: how to open
  a review, the loop, what an agent never does. Write it where your agent reads its skills, as
  [the installation guide](../deploy/install.md#the-skill-for-agents) shows, and again after each upgrade.
- **Give it a name**, and tell it to pass that name with `-n`.
- **After an upgrade**, `coduck changes -s VERSION` prints what changed in the command since the version an agent
  knew.

For what every verb takes and prints, ask the command with `-h`, or read [The command](reference.md#the-command) in
the reference.
