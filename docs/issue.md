# An issue

An issue is something to do or decide about a product, as [Concepts](concepts.md#issue) says. Its page holds its text
and the conversation about it, and a column of how it relates to the rest of the work: what it is a part of, its
children, its reviews, what it waits for and what waits for it. This page shows what the page of an issue lets you do,
and the inbox, where new issues are triaged; the reference's [An issue](reference.md#an-issue) and
[The inbox](reference.md#the-inbox) say exactly what each control does.

![The page of the issue Keep a local copy of every note: its state todo, its title and Star; its text, with one
passage marked and a thread under it waiting for you, and a resolved thread folded to one row; at the right the
column Labels, Part of the project Offline mode, two Children, Reviews, Blocked by, Blocks with the issue that waits
for this one, and Pull requests.](pictures/issue-page.png)

## The head

- **The state**, a button that opens the state menu: the seven states, each with what it means. A pick writes it
  at once.
- **The title**, with its id, the star, Star or Starred, and a pencil that edits the title in place: Enter saves and
  Escape gives up.
- **The product**, with Change, which gives the issue another product. Its file stays where it is and keeps its
  labels.
- **The name**, which a click copies, and who made the issue and who changed it last.
- For an issue in the inbox, **Triage it in the inbox**, which opens the inbox at it.

## Its text

The text below the head is the issue's own, in Markdown, with what every text can hold: pictures and files you
attach, links to other issues, links to files of a repository. [Writing](writing.md) shows them.

**Edit**, or Write a text when there is none, opens the Markdown beside its preview. Save, or Ctrl or Cmd with
Enter, writes it, and Cancel gives it up. Zoom in the head of the text, or `z`, lays the text over the whole window,
its editor too, and Preview hides the editor's preview ([Writing](writing.md)). Where another writer changed other
lines while you edited, Save merges the two; where they changed the same lines, it writes nothing and keeps your
words, with Show the stored text beside them.

Under the text, "The header of the file, as written" unfolds the fields of the issue's file as they stand. A text
longer than about 2,400 characters folds, with "Show the whole text", so that the comments stay in reach.

## Comments

The issue takes comments in threads, posted at once:

- **on a passage**: select words in a paragraph, an item or a heading and press the comment button of that block.
  The thread sits under the block with the words marked, as the yellow line above.
- **on the whole issue**: the field "Comment on the issue" under the text, in the section Comments.

A resolved thread folds to one row that says where it is, "Resolved", and the first words of its first comment; a
click unfolds it. An open thread folds the same way from its chat icon, which shows the arrow of a fold under the
pointer. The rows of the inbox and of a board show "N open threads" and "N waiting for you", a row of
Issues "N threads waiting". An issue that has a twin on GitHub can have one mirrored thread, whose messages are also
the comments of the twin; it stands in a block of its own above the other threads, and takes no message of more
than 65536 characters, since GitHub says that a comment holds no more.
[Comments](comments.md#on-issues-and-project-briefs) says more.

## Its states

An issue is in one of seven states: five open, `inbox`, `proposed`, `todo`, `in progress` and `paused`, and two
closed, `complete` and `cancelled`. You set the state by hand, on the page's head, on its row of Issues, of the inbox
and of a board, or with the command:

```sh
coduck -n planner issue set 8 state todo
```

```
state of issue 8-export-a-notebook-as-markdown: todo
```

No state follows from another thing: closing an issue closes none of its children, and a review that is done
changes no issue.

## Labels

The column starts with the labels, each with a cross that takes it away, and Add label, which offers the product's
labels first and takes any other word too. A label's words are a link to Issues narrowed to that label.

## The relations

The column then holds one section for each way the issue relates to others, each with its count and a question mark
that says where it comes from:

- **Part of**: the projects whose board names the issue and the issues that have it as a child. Add to a project
  and Add to an issue change that other project or issue, never this one.
- **Children**: the issues that are a part of this one, in their order, each with its state menu and arrows that
  move it up and down. Add issue adds an existing issue at the end, and New issue makes a new one, proposed, as its
  child.
- **Reviews**: the reviews that do its work, each with its state, a link to the review. Add review finds any review
  by its title, name, product or branch, the open ones first.
- **Blocked by**: the issues it waits for, each saying whether it still blocks. While one is open, a notice above
  the head says so, and the board shows the issue as blocked.
- **Blocks**: the issues that wait for this one, each marked "waits for this one". Add issue there makes another
  issue wait for this one.
- **Pull requests**: the pull requests of its work, each a link to it on GitHub. CoDuck reads nothing of a pull
  request itself.

A row of Part of, Children, Reviews, Blocked by or Blocks has "More", three dots that show when the pointer is on the
row; it says which file a removal changes, and Remove takes the name out at once.

Every relation can be written with the command too, as an agent does when it scopes work:

```sh
coduck -n planner issue add 4 blocked-by 1
coduck -n planner issue add 1 pull-requests owner/repo#12
```

```
blocked-by of issue 4-send-local-changes-when-the-connection-is-back: 1-keep-a-local-copy-of-every-note
pull-requests of issue 1-keep-a-local-copy-of-every-note: owner/repo#12
```

`coduck issue show` prints the same column for an agent:

```sh
coduck issue show 1
```

```
issue 1-keep-a-local-copy-of-every-note: Keep a local copy of every note
product: 1-lantern (Lantern)
state: todo
labels: offline
part of: project 1-offline-mode (Offline mode)
children:
  2-choose-where-the-copies-are-stored  todo  Choose where the copies are stored
  3-write-a-note-to-the-local-copy-first  in progress  Write a note to the local copy first
blocks: 4-send-local-changes-when-the-connection-is-back
pull requests: owner/repo#12
```

Who made and last changed it, its text and its version follow, left out here.

## Twin, assignees and milestone

The header of an issue's file can hold three more fields, each of which may be left out:

- **`twin`**: the issue on GitHub that this issue is paired with, as `owner/repo#12`. The GitHub sync keeps the
  two equal, and writes the twin itself when it pairs them.
- **`assignees`**: the people the issue is assigned to, a list of names as text.
- **`milestone`**: its milestone, one value. No command sets it: it is written by hand or by the GitHub sync.

**Writing a milestone by hand.** An issue of CoDuck is a file of the state repository, `issues/NAME.md` on its
`main`, and the milestone is the line `milestone: 1.8.0` in the header of that file. To write it, clone the state
repository, add or change that line in the file of the issue, commit and push, as the reference describes a change
by hand under [The state repository](reference.md#the-state-repository); leave the other fields as they are. To
take the milestone away, take the line out. For an issue in a folder of your own files, which the GitHub sync can
keep equal to GitHub too, write the same line in the header of the file.

The page shows them under "The header of the file, as written", as they stand in the file; they have no control of
their own yet. `coduck issue show` prints each on a line of its own, as `assignees: ada, grace hopper`,
`milestone: 1.8.0` and `twin: owner/repo#12`, and the command writes two of them:

```sh
coduck -n planner issue add 1 assignees ada "grace hopper"
coduck -n planner issue set 1 twin owner/repo#12
coduck -n planner issue unset 1 twin
```

```
assignees of issue 1-keep-a-local-copy-of-every-note: ada, grace hopper
twin of issue 1-keep-a-local-copy-of-every-note: owner/repo#12
twin of issue 1-keep-a-local-copy-of-every-note: none
```

`coduck issue remove 1 assignees ada` takes an assignee out. A twin names its issue by owner, repository and a
number from 1 up; a file whose twin has another form is a file CoDuck cannot read, shown with its problem until it is
mended by hand, so that nothing takes it for paired with an issue it does not name.

## The star

The star, Star or Starred after the title, is your own mark on the issue. On Issues a starred issue stands under
Starred, also once it is closed; the lists of Home, which hold open issues alone, show their starred rows first. A
star changes nothing of the issue, and every browser shows the same stars. [Finding things](finding-things.md#stars)
says more.

## The inbox and triage

The inbox, the icon of the top bar, holds every issue in the state `inbox`, of every product: what was reported and
nobody has looked at yet. An agent that comes across a defect reports it there and goes on with its work, and you
triage the issues one after the other.

![The inbox with four issues, grouped by product: the facets Product, Label, Reported by and Projects at the left,
the list in the middle, and at the right the issue shown, with Accept, Cancel, Add label, Add to a project and Add
to an issue, its name, product, labels, who reported it, and its text.](pictures/inbox.png)

- **The facets** at the left narrow the list: by product, by label, by who reported it, and by whether a project
  holds it. The field above the list narrows by words.
- **The list** groups the issues by product, or shows them in one list, the newest or the oldest first.
- **The issue shown**, at the right, has the buttons of triage and its text and comments.

Then decide:

- **Accept** gives the issue `todo`. **Cancel** gives it `cancelled`, with a few words on why if you like, which
  become a comment of yours on the issue. Either way it leaves the inbox and the next one shows.
- **Add label**, **Add to a project** and **Add to an issue** leave it in the inbox, so that you can sort it before
  you decide.

Each step is one change, and its message offers Undo; the head counts what you triaged, with Undo the last. The keys
make it quick: `a` accepts, `c` cancels, `l` adds a label, `p` adds it to a project, `m` to an issue, `u` undoes the
last, and `j` and `k` move through the list. Rows can be checked, and then `a`, `c`, `l`, `p` and `m` act on all of
them. Report an issue, at the right of the head, makes a new issue in the inbox.

An agent reads the inbox with the command:

```sh
coduck issue inbox
```

```
9-the-editor-loses-what-is-typed-during-a-save  inbox  1-lantern       The editor loses what is typed during a save
10-a-title-can-hold-a-line-break                inbox  1-lantern       A title can hold a line break
8-export-a-notebook-as-markdown                 inbox  1-lantern       Export a notebook as Markdown
7-sync-stops-after-the-laptop-sleeps            inbox  2-lantern-sync  Sync stops after the laptop sleeps
```

[Managing work](managing-work.md#triaging-what-comes-in) shows how an inbox fits into the work.
