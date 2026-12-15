# A review

A review is a branch offered for review against its base, as [Concepts](concepts.md#review) says. Its page is where
you read the change, comment on it, edit it and approve it, while the agent that wrote it answers with the command.
This page shows what the page of a review lets you do, with the review `1-lantern:accent-search` as the example, a
branch that makes search fold accents; the reference's [A review](reference.md#a-review) and the sections after it say
exactly what each control does.

![The Overview of the review Fold accents in search: the bar with Needs input, the title, Starred, the comment mode
Scratch and Post all; under it the tabs Overview and Files changed; the head of two lines, Lantern and issue 5, then
lantern/lantern, accent-search into main, builder opened this review, 3 commits; the description with a block of Python
and its output; and the column with Notes, Your review, Labels and About this review.](pictures/review-overview.png)

## The bar and the head

The review's own bar stays at the top while the page scrolls. Its first line holds the state, "Needs input",
"Approved" or "Ready", the title, the star, and at the right the comment mode, Scratch or Direct, and Post all with
the number of drafts. Its second line holds the two tabs, Overview and Files changed with the number of files, and
the steps: Change and Thread, each with its arrows and keys, which walk through the changes and the open threads.

Under the bar, the head says in two lines where the review stands:

- **Where it belongs**: the product, then what names the review. An issue on the board of one project shows as
  "Offline mode › Write a note to the local copy first", an issue on no board as the issue alone. After two entries,
  "+N" names the rest and shows them in About this review. Each chip opens its page.
- **Where it lands, and who opened it**: the repository as owner and name, the branch, "into", the base, who
  opened the review and when, and the commits, a button that lists them, with "3 new" for those new to you.

A sentence under the head says when the code here is not the code the review records. After a rebase it ends with
Record this head, which makes the branch here the head the review reads.

## About this review

The block About this review, in the column of Overview, never folds. It holds:

- **Part of**: every issue and project that names the review, each with a cross that takes it out, and the
  projects it belongs to through an issue. Add to an issue and Add to a project name it in one more.
- **Code here**: the clone of this machine the review's code is read in.
- **Change base**, to review the branch against another base, as `main` once the branch it was stacked on landed.
- **Copy name**, which copies the review's name, `1-lantern:accent-search`, the name every command takes.

A review opened before 1.5.0 also has Change the product. Above About this review stand the notes, Your review, with
the comment mode and Post all again, and the labels, each with a cross, and Add label, which offers the product's
labels first. Under it come the files changed, the open threads and the commits.

## Overview and Files changed

**Overview** holds the description, the conversation and Done. The conversation is the review's general thread,
for what is about the change as a whole.

**Files changed** holds the file tree and one card for each file the branch changes. A card shows its diff
Unified or Side by side, the Changes only or the Full file, and a Markdown file also Rendered, or Split, the source
beside the rendered text. Viewed, at the right of a card's bar, marks the file read and folds it; `v` marks the file
in view. All files, at the head of the tree, shows every file of the branch, not only those it changes, and opens
any of them as a card that takes comments.

## Comments on lines and on a file

- **On lines**: click a line number, or press one and drag over the lines you want, or shift click a second line.
  In a rendered Markdown file and in the description, the + beside a block comments on its lines.
- **On a file as a whole**: Comment on the file, in the bar of its card, for what is about the file and no passage
  of it.
- **In the conversation**, under the description.

![The card of search.py on Files changed: the diff, and under its last line a thread on line 12. Ada's comment
holds a suggested change with Apply suggestion; the agent builder answers, marked New; under them the field Write a
reply and Resolve.](pictures/review-thread-with-a-suggestion.png)

A thread follows its lines through new commits and rebases; once its lines change it is outdated, and still shows
where those lines went. Resolve closes a thread, Reopen opens it again. [Comments](comments.md#on-a-review) says how
threads behave and what the agent sees of them.

## Suggestions

In a comment on lines of the branch, Suggest change puts those lines in a block marked `suggestion`. Change them to
what you propose. The posted comment shows the change as lines removed and added, with **Apply suggestion**, which
turns it into a pending edit of the file. Nothing changes on the branch until the agent takes the edit in and commits
it:

```sh
coduck -n builder review pull
```

```
took edit e9b43b7a of search.py by Ada into the worktree and its index
```

A suggestion can be made on any text file. It never runs, also where it holds a block marked to run.

## Editing Markdown files and the description

Edit, on the card of a Markdown file, opens the whole file in an editor beside its preview. Saving makes a pending
edit, which the card shows with Withdraw until the agent takes it in with `coduck review pull`. The page edits
Markdown files alone; for any other file, make a suggestion.

The description has its own Edit. A change of it takes effect as soon as it is posted, since the description is a
part of the review and no file of the branch. Where the agent changed the same lines meanwhile, the page shows both
changes and lets you mend them before it saves. Zoom, in the head of the description, or `z`, lays it over the whole
window, its editor too, and the editor of a file has Zoom in its foot; Preview hides an editor's preview.

## Scratch mode and Post all

The switch beside the word Comments, in the bar, reads Scratch or Direct, and the browser remembers it.

- **Direct** posts every comment, reply, resolve and edit at once.
- **Scratch** keeps them as drafts, marked Draft, which only you see and which you can change or delete. Post all
  opens the dialog "Post your review", which lists the drafts and takes a summary and a verdict, and writes them all
  in one change, so that the agent wakes once.

![The dialog Post your review: two drafts that will post together, a reply and a resolve on test_search.py; the
field Summary, optional; and the verdicts Comment, "Post the drafts and the summary, no verdict", and Approve, "Post
them and approve the branch", with Cancel and Post review.](pictures/review-post-all.png)

Drafts are kept on the server's disk, not in the review, and survive a reload. A change of base, of the labels or of
Part of, a note and Done act at once in both modes.

## Approving

**Approve**, a verdict of Post all, says you are satisfied with the branch as it stands. The review stays open:
another commit on the branch, or a change of the description or the base, ends the approval, and the review needs
input again. While approving would be refused, as while the remote branch holds commits this clone lacks, the dialog
says why and Approve is off. Open threads do not stop it: the dialog counts them, and its button reads "Approve
anyway".

After you approve, the agent pushes the branch and gives the ready signal, which says nothing more is in flight:

```sh
coduck -n builder review ready -r local-copy
```

```
review 1-lantern:local-copy is ready
```

The page has no control for it: the signal is the agent's. On an approved or ready review, a comment in Direct
mode has a second button, Comment and mark not ready, which posts it and ends the approval, and Post all has a third
verdict of that name.

## The states

An open review is in one of three states, shown in the pill at the start of the bar and on every row that lists it:

- **Needs input**: every open review that is not approved.
- **Approved**: you approved the head the review records, and nothing since ended it.
- **Ready**: approved, and the agent said nothing more is in flight.

Where the code here is not the code the review records, a mark after the pill says so, as "Not the recorded head".
Once a review is done it has no such state; its pill says how it finished.

## Notes

A note is a fact about the review that nobody is asked to answer, such as where its pull request is or what a
measurement showed. Either side adds one: Add, in the column of Overview, opens the Markdown beside its preview with
Save note, and each note has a pencil and a bin. A note changes no state, wakes no agent and is new for no one. An
agent adds one with the command:

```sh
coduck -n builder review note add -r accent-search note.md
```

```
added note 0b94181a to review 1-lantern:accent-search
```

## Done

**Done**, under the conversation on Overview, ends the review once its work has landed or is dropped. It is
refused while you have drafts, and it says how many pending edits will never be taken in. A done review still takes
messages and notes, and cannot be opened again. Its branch is free: the next review of it gets a round in its name,
as `1-lantern:accent-search:2`. CoDuck does not merge: how the branch lands is git's work, outside CoDuck.

## What is new for you

A review is new for you when something happened in it since you last wrote in it. Its row says why, with how long it
has waited: Not reviewed yet, New messages, New commits, New description or base, Said ready, or Your drafts. Reading
writes nothing, so the mark stays until you write: a comment, a reply, a resolve, an edit or a verdict takes it away,
while a note and a change of the product or of the labels do not.

In the review, the agent's newest messages carry a mark New, and the list of commits marks those you have not seen
in this browser. The count on the tab Reviews of the top bar counts the reviews new for you, and opens the list at
New for you, as [Finding things](finding-things.md#the-reviews-list-and-new-for-you) shows.

## Keys

`o` and `f` show Overview and Files changed, `n` and `p` step through the changes, `j` and `k` through the open
threads, `]` and `[` through the files, `v` marks the file in view, and `z` zooms the description. Ctrl or Cmd with
Enter posts what you typed. `?` shows every key of the page.
