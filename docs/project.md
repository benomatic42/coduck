# A project

A project is a unit of work on a product with a brief and a board, as [Concepts](concepts.md#project) says. Its page
is where you agree on the work with your agents and then follow it: the brief says what the work is for, the board
lists its issues in the order you mean the work to go, and the tab Reviews gathers the changes that do it. This page
shows what the page of a project lets you do, with the project Offline mode of Lantern as the example; the reference's
[A project](reference.md#a-project) says exactly what each control does.

## The head

The head of `/projects/1-offline-mode` holds:

- **The state**, Open or Closed, a button that opens the state menu.
- **The title** with its id and a pencil that edits it in place.
- **The product**, with Change, which gives the project another product.
- **The labels**, each with a cross, and Add label, which offers the product's labels first.
- **The name**, which a click copies, and who made and last changed the project.
- **Pin**, or Pinned, and **Close the project**, or Open again.

Under the head a bar counts the issues of the board by state, with "N blocked", which shows the blocked issues
alone, and "1 open review of 1", which opens the tab Reviews. Three tabs follow, Board, Brief and Reviews; the keys
`1`, `2` and `3` choose them too, and the address keeps the one shown, as `?tab=brief`.

## The brief

The brief is the project's text: what the work is for, what it covers and what it leaves out. It is worth writing
before anyone builds, since it is where you and your agents agree on the work. An agent that proposes a project writes
the brief first; you comment on it until it says what you want, and only then does the work go onto the board.

![The tab Brief of the project Offline mode: the brief under the headings What it covers and What it leaves out, one
item marked yellow with a comment of Ada's under it, "A dot on the note in the list is enough for a first version.",
with Write a reply and Resolve; and under the brief the heading Conversation, which counts one open
thread.](pictures/project-brief-with-a-comment.png)

- **Edit** opens the brief in Markdown beside its preview. Save writes it; where someone changed other lines
  meanwhile, the two are merged, and where they changed the same lines, nothing is saved and the editor says so.
- **Zoom**, or `z`, lays the brief over the whole window, its editor too, until a second press or Escape.
- **A comment on a passage**: select words in a paragraph or an item and press the comment button of that block.
  The thread sits under the block, the words it is on marked. With no words selected, it is on the block's first
  sentence.
- **The conversation**, under the brief, holds the threads on the project as a whole, with the field "Comment on
  the brief".

A comment is posted at once and kept beside the brief, never in it, so it changes neither the brief nor the
project. The tab Brief counts the open threads. [Comments](comments.md#on-issues-and-project-briefs) says more,
and what an agent sees of them.

An agent reads what waits for it with `coduck -n planner project show -u offline-mode`, answers with
`coduck project reply`, and puts a new brief in place with `coduck project text`.

## The board

The board is the list of the project's issues, in the order you choose. It has two layouts, In order and By state,
and the address keeps the one shown, as `?layout=state`. `v` switches between them.

![The board of Offline mode In order: five issues, three at the top level, the first with its two children under it;
a row in progress shows its review as "Ready local-copy"; a proposed row shows "Blocked by 1" and Accept, and the head
of the board offers Accept all 2 proposed and Add issue.](pictures/project-board-in-order.png)

**In order** shows the issues in the project's order, each with its children under it, as deep as they go. The
arrow before a parent folds its children, and Fold all folds every parent. A row shows the state menu, the title and
id, the labels, how many children and how many of them are open, the open threads and those waiting for you, "Blocked
by N" while an issue it waits for is open, and its open reviews, each a small link with how far it is, as "Ready
local-copy".

**By state** is a column for each open state, which says what the state means, and one column Closed for the
closed states. Each issue the project names itself is a card in the column of its state, its children shown as a
count.

![The board of Offline mode By state: the columns inbox, proposed, todo, in progress and paused, each with what the
state means; the proposed column holds a card with Blocked by 1 and Accept, the todo column a card with two
children and one thread waiting for you.](pictures/project-board-by-state.png)

The bar above the board narrows it: Open shows the five open states, All the seven, and the menu State any of them;
Only blocked keeps the issues an open issue blocks, and Labels those that carry every label chosen. Every count is of
distinct issues, children included.

### Its order, and how to change it

The order of the board is the order you mean the work to go in. In order, drag a row by the grip at its right to
another place in its own list: the project's own issues, or the children of one issue. `Shift+J` and `Shift+K` move
the row under the cursor down and up. Every move is one change, and its message offers Undo. The command moves an
issue before another, as `coduck -n planner project move offline-mode issues 11 -b 4`, and prints the project's
issues in their new order.

By state, a card dragged to another column takes that column's state. The order of the board is no rule: where one
issue must wait for another, say so with `blocked-by`, below.

### Children under their issue

An issue can have children, the issues that are a part of it, and the board shows them under it. A child is an
issue like any other, with its own state, and can have children of its own. Only the project's own issues are on
its list; a child stands on the board through its parent. The children are added and ordered on the issue's page,
as [An issue](issue.md#the-relations) shows.

### Accept

An issue that an agent proposed waits for you as `proposed`. Accept, on its row or card, gives it `todo`; the
button at the head of the board, "Accept all 2 proposed", or "Accept the proposed one" while there is one, accepts
every proposed issue the board shows, in one change. What you do not want, give `cancelled` from its state menu.

Add issue, at the head of the board, finds any issue by the words of its title and puts it at the end of the board,
or takes the title of a new one, which it makes proposed and adds in the same change.

### Blocked issues

An issue blocked by another shows "Blocked by N" for as long as that one is open, and the bar under the head counts
them, "1 blocked", a link to the board with the blocked issues alone. The switch Only blocked does the same on the
board's bar. An issue is blocked by another when its page, or the command, says so:

```sh
coduck -n planner issue add 4 blocked-by 1
```

```
blocked-by of issue 4-send-local-changes-when-the-connection-is-back: 1-keep-a-local-copy-of-every-note
```

## The tab Reviews

The tab Reviews lists the reviews of the work in two parts. **Named by the project** holds those the project names
itself, each with a cross that takes it out, and Add review, which finds any review by its title, name, product or
branch. **Through its issues** holds the reviews that the issues on its board name, children included, each with
"named by" and those issues; they are taken out on the issue's own page. So you find what waits for you where the
work is described.

## Labels, the pin and closing

- **Labels** are any words, for filtering: Projects has a menu Labels. The product's labels are offered first.
- **The pin**, Pin on the head or the pin on the project's row of Projects, puts the project on Home as a card with
  its open issues and its open reviews, and as a tile at the top of Projects. [Finding things](finding-things.md#home)
  shows Home.
- **Close the project** when the work is done. Closing changes none of its issues: a closed project says so above
  its head, with how many of its issues are still open, and can still be read, changed and opened again with Open
  again. The command does the same:

```sh
coduck -n planner project set offline-mode state closed
```

```
state of project 1-offline-mode: closed
```

## Keys

`1`, `2` and `3` choose the tabs. On the board, `j` and `k` move the cursor, `Enter` opens the issue under it, `x`
checks it, `s` opens its state menu, `a` accepts a proposed one, Left and Right fold and unfold its children, `n`
is Add issue and `v` the other layout. On Brief, `z` zooms the brief. `?` shows every key of the page.
