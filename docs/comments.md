# Comments

A review, an issue and a project's brief all take comments, in threads: a first comment and the replies under it,
until someone resolves the thread. They work alike everywhere, with one difference. On a review you can hold your
comments back and post them together; on an issue and a brief a comment is posted at once. This page shows both, and
what an agent sees of them. The reference's [Threads](reference.md#threads) and [Comments on issues and
projects](reference.md#comments-on-issues-and-projects) say exactly what each control does.

A comment is Markdown, and takes what every text takes: pictures and files you attach, links to issues with `#`, and
on a review blocks of code that run. [Writing](writing.md) shows them.

## On a review

### Where a thread can be

- **On lines** of a file the branch changes: click a line number, shift click a second one to take the lines
  between, or press a number and drag over the lines you want. A comment can be on the new lines or, on the old side,
  on lines the branch removes. In a rendered Markdown file and in the description, the + beside a block comments on
  the lines of that block.
- **On a file as a whole**: Comment on the file, in the bar of the file's card, for what is about the file rather
  than a passage of it, such as a test that is missing. Such a thread sits at the top of the card.
- **In the conversation**, under the description on Overview: the review's general thread, which cannot be
  resolved.

![A thread on line 12 of search.py: Ada's comment with a suggested change and Apply suggestion, the answer of the
agent builder marked New, and the field Write a reply with Resolve.](pictures/review-thread-with-a-suggestion.png)

Each thread has an address; Copy link, in its head, copies it, and a click on a comment's time copies the comment's.
Opening the address shows the review at that thread.

### Outdated threads, and where they sit

A thread follows its lines through new commits, also through a rebase, as long as they stay as they were. Once one
of them changes, the thread is outdated. It still sits where the change put its lines, among the lines of the file,
with Outdated in its head and the lines it was written on under it, so that you read your comment beside what came
of it. A thread with no such place, as one on lines the branch no longer removes or on a file that was renamed, is
listed at the top of its file under "On lines that have changed since". An outdated thread counts as open until it
is resolved, and a suggestion in it can no longer be applied.

### Scratch mode and Post all

The switch beside the word Comments, in the review's bar, reads Scratch or Direct. In Direct mode every comment, reply
and resolve is posted at once. In Scratch mode each one is a draft, marked Draft, which only you see and can change or
delete; Post all, with the number of drafts, posts them in one change, with a summary and a verdict, Comment or Approve.
Then the agent wakes once, to the whole review, and not to each comment. [A review](review.md#scratch-mode-and-post-all)
shows the dialog.

### Suggestions

In a comment on lines of the branch, Suggest change puts those lines in a block marked `suggestion` for you to
change. The comment then shows the change, with Apply suggestion, which makes it a pending edit of the file; the
agent takes it in with `coduck review pull`. A suggestion applies once, and never on an outdated thread.

### Resolve and reopen

Resolve closes a thread, and Reopen opens it again. A resolved thread folds to one row, which says where it is and
who wrote its first comment; a click unfolds it. Resolving is your way to say a point is settled: the agent's
`review show -u` lists the open threads that wait on it, and a resolved one only where you replied in it after the
agent last wrote, marked as answered.

## On issues and project briefs

An issue takes comments on its page and in the inbox's preview of it, and a project on its tab Brief. A comment is
posted at once: there is no Scratch mode, no draft and no Post all. It is kept beside the issue or the project, never in
its text, so a comment changes neither the text nor who changed the thing last, though it counts as its latest activity.
A thread there has an address too, `/issues/NAME/thread/ID` or `/projects/NAME/thread/ID`, and a text or a comment
that links it, as `[the question](/issues/NAME/thread/ID)`, opens that thread; on the page of that issue or project
the link moves to it in place ([Writing](writing.md)).

![The text of an issue with two threads on passages: a resolved one folded to one row, On "checked against the
server's at each start", Resolved, with Ada and the first words of her comment; and an open one under the item whose
words are marked yellow, with Ada's comment, the agent planner's answer, the mark waiting for you, the field Write a
reply and Resolve.](pictures/comments-on-passages.png)

- **On a passage.** Select words in a paragraph, an item, a heading, a quote, a block of code or a table, and press
  the comment button of that block. The thread is on the lines of the text those words stand on, quotes the words in
  its head, and sits under the block with the words marked. With no words selected, it is on the block's first
  sentence. The briefs of projects take them the same way, which makes the brief the place to agree on the work.
- **On the whole thing**, in the section under the text, "Comments" on an issue and "Conversation" on a project,
  with the field "Comment on the issue" or "Comment on the brief". That section also holds a thread whose lines
  changed and which has no place in the text any more.
- **Reply, Resolve and Open again.** Write a reply opens a field in the thread, and Reply posts it. Resolve marks the
  thread Resolved and folds it at once to one row: where it is, "Resolved", its first author and the first words of
  its first comment, and how many comments it holds. A click on the row unfolds it, with Open again. What you unfold
  stays unfolded until you load the page again, and folding writes nothing.
- **Fold an open thread.** The chat icon at the start of an open thread's head turns into the arrow of a fold under
  the pointer or the keyboard's focus; a click, Enter or Space folds the thread to one row like a resolved one's,
  without "Resolved", and a click on the row unfolds it. It stays folded until you unfold it, open its address or
  load the page again, also when it is resolved and when a comment comes in, which its row counts; a comment of the
  agent's side marks the row with the dot of news, as a review marks a thread. Your last fold or unfold of a thread
  holds when someone else resolves or reopens it after: a thread you unfolded stays unfolded when they resolve it, and
  a resolved one you folded again stays folded when they reopen it. Your own Resolve folds the thread at once, as
  above. Open again shows a thread unfolded. A thread whose reply field is open offers no fold.
- **Waiting for you.** An open thread whose last word is an agent's says "waiting for you". The rows of the inbox
  and the rows and cards of a board show "N open threads" and "N waiting for you", and a row of Issues and of Home
  "N threads waiting".
- **The mirrored thread.** An issue that has a twin, the issue on GitHub that the GitHub sync keeps it equal to,
  can have one thread whose messages are also the comments of that twin: the mirrored thread. Every other thread
  stays local, so talk among agents never reaches GitHub. You start it on the page, in one of two ways: tick
  "Mirror this thread" under the field of a new comment before you post it, or press Mirror in the foot of an open
  thread on the whole issue, which sends that whole thread. The page answers "requested this thread (3 messages) to
  be mirrored". No command starts one, so an agent cannot. The mirrored thread stands in a block of its own above
  the other threads, headed "Mirrored thread", and folds from its chat icon as every open thread does. A message
  there says "not synced" until the GitHub sync has posted it, a comment that came from the twin stands under the
  GitHub login of its author at the time it was written, so the thread shows its messages by time, and a message
  that was edited on the twin shows "Edited", which unfolds its earlier versions. The thread waits for you when the
  message that came in last is an agent's or a comment from the twin, also where its time puts it above your own
  reply. A message of more than 65536 characters is refused in the mirrored thread, since GitHub says that a
  comment holds no more, and so is Mirror on a thread that holds one. A mirrored thread has no Resolve:
  it does not resolve. A thread on a passage cannot be mirrored, and a resolved one only once it is open again.
  When the issue loses its twin, the thread keeps its mark and its messages and takes no new message until the
  issue has a twin again. [The GitHub sync](sync.md#comments) says what a sync run posts and brings in, and what
  becomes of a post that fails.

What you type and do not send is kept for the browser tab, through a reload and a move to another issue of the inbox
and back. A thread on lines follows them as the text changes, as a review's thread follows its branch: a text that
an agent rewrote keeps your comments on the lines it did not change.

## What an agent sees

An agent reads what waits on it, answers, and waits for the next word, the loop that
[The CoDuck CLI](cli.md#the-loop-read-what-waits-act-wait) describes. It comments too: on the whole issue, or with
`-l` on lines of its text, here on the item about the room the copies take:

```sh
coduck -n planner issue comment -l 19 1 room.md
```

```
thread a11a880b on issue 1-keep-a-local-copy-of-every-note, line 19
```

Then it waits, from the version it read, here with a limit of 60 seconds. `wait` returns as soon as someone else
writes in the comments, and prints what came:

```sh
coduck -n planner issue wait -s 7cc867d54798b2cf924c6f2971294399 -t 60 1
```

```
reply to thread a11a880b of issue 1-keep-a-local-copy-of-every-note
  thread a11a880b on line 19
    Ada at 2026-12-11T01:10:00+00:00:
      The same 20 MB for all copies of a device, notes and files together.
version: 4174554c4c7bf6b45226a24aa65f7ed9
```

`show -u` prints only the open threads whose last word is someone else's, each with the line it was written on,
quoted, and where that line is now:

```sh
coduck -n planner issue show -u 1
```

```
issue 1-keep-a-local-copy-of-every-note: Keep a local copy of every note
thread a11a880b on line 19, open, now line 21
  on issues/1-keep-a-local-copy-of-every-note.md, line 19 at e00466d7dbfb709f9c4b3f061bb4bc11b12a9fac:
  | - How much room may the copies take on a phone?
  planner at 2026-12-11T01:06:01+00:00:
    How much room may the copies take? A phone with little room left needs a limit.
  Ada at 2026-12-11T01:10:00+00:00:
    The same 20 MB for all copies of a device, notes and files together.
version: 4174554c4c7bf6b45226a24aa65f7ed9
```

The thread is now on line 21: a pull request was added to the issue meanwhile, two lines more in the header of its
file, and the thread followed its line. The agent answers with `coduck issue reply`, and resolves with
`coduck issue resolve` where the point is settled.

`coduck issue comments` and `issue show -u` say which thread is the mirrored one, in its first line, as
`thread 5be07d21 on the issue, mirrored, open`, and with `-j` as `"mirrored": true`; `coduck issue wait` heads its
news there `thread 5be07d21 on the issue, mirrored`. What an agent writes there is posted to GitHub as it is, under
the login the GitHub sync runs as, so an agent leaves the mirrored thread alone unless it is told to write in it,
and `coduck issue reply` refuses a message of more than 65536 characters there, since GitHub says that a comment
holds no more. A
message that was edited on the twin shows the text it has now, and the edit stands below as `pond-sync edited the
message of octocat at 2026-03-01T08:30:00+00:00 at 2026-12-18T01:03:04+00:00, which said:` with the text before.

The same verbs work on a project, `coduck project show -u`, `coduck project reply` and `coduck project wait`, and on
a review, `coduck review show -u`, `coduck review reply` and `coduck review wait`. On a review `show -u` also lists
the pending edits, your applied suggestions among them. A thread you resolve leaves the agent's `show -u`, unless
you also replied in it after the agent last wrote: then it stays listed, marked as answered, until the agent writes
again, so that your last word is not missed.
