# CoDuck invariants

What must stay true of CoDuck, and what is easy to get wrong, by subject. `AGENTS.md` says which part to read for
which change, and `LAYOUT.md` where each module, page file and test is. The specification is `tests/oracle/`, and
the rules by number are in `plan.md`: where this file differs from the code and the oracle tests, those hold, and
the difference goes to the maintainer. Keep the part you touch true when you change what it says.

## Reviews: where they live, their clone and their name

- A review lives only in the state repository, as the ref `refs/coduck/branches/PRODUCT/BRANCH/@N` (rule 342), or
  `refs/coduck/reviews/NAME` for one opened before 1.5.0, and changes only by the commit of an entry of the log of
  actions, one new commit on that ref for each entry, set under the one write lock by compare and swap
  (`review.written`), which on a clash by hand cuts the unanswered entry out of the log (`actions.withdrawn`) and makes
  the write again from a new read, judged anew, as a new entry; the migration's commits alone are no entries
  (`review.update`). Nothing of a review is in a clone: no ref, no object, no file; the review names the commits of its
  branch as text alone, in its trailers and anchors. In git, the server writes nothing but review refs, commits on
  `main` of the state repository, commits on its comments refs and on its pins ref, the copies of the remote's refs
  and what the remote was last seen to hold (`refs/fetched/`, `refs/incoming/`), the refs it takes in from the
  remote and, in the state
  repository's own configuration, the one key `remote.origin.url`: it never merges, pushes, fetches or moves a branch of
  a repo it reviews. Three commands, and no route of the server, make something in a clone, and only by running git or
  gh as the user typed them: `coduck worktree add`, `coduck clone` and `coduck gh pr checkout` (`src/coduck/wrappers.py`
  and `src/coduck/gh.py`).
  `coduck review pull` writes the worktree it runs in and its index, and marks the edits taken in the review; it commits
  nothing.
- Every function of `review.py` works on the review's place, `review.Place`: the store, always the state repository, the
  ref, and the clone, the git directory that holds the branch, which `review.clone_of` finds in this machine's registry
  of clones (rule 360). A read or write of the review ref, its commits, trees and blobs goes to the store; a read of the
  branch, the base, a merge base, a head or the code goes to the clone. An edit is made in the store, and the server
  writes no object into a clone; the one write of a review into a clone's objects is `coduck review pull`'s, which
  writes the base blob of each edit it applies before git's three way merge. `tests/test_seam.py` keeps store and clone
  apart, so that a call sent to the wrong one fails: rule 111.
- A review's clone is a fact of the machine, never of its record: the registry of clones, `clones.json` of the state
  repository's folder, `{"format": 1, "clones": {"PRODUCT": [GIT_DIR, ...]}}`, names each product's clones by their
  shared git directories, and `src/coduck/clones.py` alone reads and writes it, replaced by a temporary file, `fsync`
  and a rename under the write lock, `write.lock`, each write moving the signal of a change. A clone enters it by an
  open, by a command that finds its review there, `review wait` among them, which reads no code and asks for the clone
  all the same (`review.clone_found`), by `coduck product register`, by `coduck clone` and by the migration, and a gone
  one, whose folder holds no file `HEAD`, is passed over and left out at the next write; a file this version cannot read
  is an empty registry for every reader and refused by every write (`clones.writable`), repaired by nothing (rule 430),
  so a command run in a clone that finds its review there, which adds the clone, refuses too, while one run outside
  every clone reads on. The products of a clone are those the registry names, else those whose origin is one of its
  remotes (`review.clone_products`). A command reads its review's code in the clone it runs in where that has its branch
  and is one of its product's, or fits no product of the review and holds its recorded head, as `review.here` found the
  review from it, a clone that enters no registry (`review.command_clone`), else in `review.clone_of`'s, as the server
  does: of the clones of its product that have its branch as a local branch, the first whose branch holds its recorded
  head, else the first of them; where none has the branch, the first that holds its recorded head, else the first clone
  of any other product that holds its recorded head. That order is held in one place, `review.chosen`, which `clone_of`
  takes for one review and the listing and its version for all of them, from each clone's branches read once
  (`review.Registry`), so the two never choose apart. With none, `Place.clone` is None and the review reads as one whose
  branch is gone: an open one shows no code, its span empty, and gives its recorded span beside it (`recorded`, rule
  355), and a finished one shows the span it recorded, unchecked. Where no clone of the machine has the branch, what
  needs code refuses with the words of `review.code_of`, which name the product and the branch, and what needs none
  works. `product register` puts the clone it runs in in the registry and commits nothing; which clone a user registers
  for a product is the user's.
- A review is named by its product, its branch and its round, `PRODUCT:BRANCH` for the first and `PRODUCT:BRANCH:N`
  from 2 (`names.py`, rule 340). An open takes FILE or no description, its title then the branch's name, and its
  product from `-p` or from the products of its clone (`review.product_for_open`); it never makes a product. It
  takes the next round under the write lock, `write.lock` in the state folder, and creates the ref in a
  transaction on the condition that it does not exist; it is refused while a review of that product and branch is
  open, one named before 1.5.0 among them, whichever clone opened it, so of two opens at once one makes the review.
  The holders that `-i` and `-c` name gain the review in the same transaction, by one commit on `main` made with
  `state.applied` and `state.committed`. A name never changes; a review named before 1.5.0 keeps its name, and no
  review is named so any more (rules 114, 344).
- A review is named in full, by its branch, or by its branch and round, and one opened before 1.5.0 by its id or its
  words, through `issues.lookup` on the review refs of both families whose names follow a rule, read or not:
  `PRODUCT:BRANCH:1` as `PRODUCT:BRANCH`, a branch alone or `BRANCH:N` in the one product that has it (rule 346);
  `REPO/N` names nothing, in words that say how a review is named. Without `-r`, a command takes the open review of
  the current branch for its clone's product, so every clone of a product, and every worktree of each, shares the
  review of a branch; `review.open_in` is the one expression of those reviews, which the view of a linked file takes
  too. Where none of the clone's products has one, it takes the one open review of that branch, of any
  product, whose recorded head the clone holds (rules 344, 360, 433 and 434). Every reader of review refs reads both
  families: `state.REVIEW_PREFIXES`, `state.named_reviews` and `state.review_ref` (rule 343).
- The tree route, `GET /api/reviews/NAME/tree`, reads one tree object of the head it names, in the clone, without
  asking whether the review had that head, as `/file` reads the span it is given, and writes nothing. It reads no
  blob, so it cannot tell a binary file; the card a file opened from the tree gets is a card of rule 88.

## Writes of a review and its state

- An approval and a done check the request before they are made (rule 373), under the lock, on the review as the
  write read it, in this machine's clone of the review, the command's own for a command: `review.approval_refused`,
  through `review.refusals_of`, the one source of the view's `refusals` too, so that the two never disagree, refuses
  an approval in the words of `model.approval_request`, and `review.done_refused` a done on an open review in those
  of `model.done_request`, by the branch relation alone.
- Every write records its side: the `role` of each event, the `Role` trailer of each review ref commit and the `Role`
  trailer of each commit on `main` of the state repository, `reviewer` for the server and for a message that a command
  posts for the reviewer with `-w`, and `agent` for every other write of a command; a migration, the commit that makes
  the state repository and the one that takes a letter, write for neither side and record none. A message posted for the
  reviewer also records the name the command runs under, `through` on its events and the trailer `Through` on its
  commit, and `review wait` and `review show -u` count it as that name's own. Whatever tells the two sides apart reads
  that side and compares no name with a setting. The one reading by name is of a write from before sides were recorded:
  it is the reviewer's when its author is among the `reviewers` that the review's migration pinned.
- A write of a review is an entry of the log of actions before it is a commit (rules 369, 380 and 381), in
  `review.written`: under the one lock, a maker reads the review and answers its part, what the write was given and
  copied by value, what it was made over and the ids it made; the part's landing rule judges it (`model.lands`, on
  the review as `review.now_of` reads it) before the checks of the write that copy anything, so that a write on a
  finished review is refused in the rule's words for its kind, and a write that changes nothing appends no entry,
  makes no commit and answers as the write that set the value did, the version as it is; then the entry is appended,
  durable, its commit set and the mark written. The commit comes of the entry alone, through `review.applied` and
  the function of its kind in `review.CHANGES`: its ids, its times, its writer, the lines and files it copied, both
  its dates the entry's and its `Coduck` trailer the entry's version, so that `actions.APPLY["review"]`
  (`review.applied_part`) makes the same commit again from the same entry and parent, whichever CoDuck runs it, as
  recovery and the replay do, which `tests/test_review_entries_more.py` holds for every kind. A new kind of write of
  a review gets a maker, a row in `CHANGES` and a row of the landing rules, and its function in `CHANGES` reads no
  clock, clone or setting. What a write reads to make its part, as the span `record_head` records, it reads of the
  record it is made on, under the lock, never of an earlier read.
- A describe is made over the text it started from, which the page sends as `over` and a drafted describe keeps;
  where the description is another text by then, the two are merged by lines with `git.merge_file`, outside the model,
  and a merge with conflicts is refused with 409, `conflict` (git's merged text with its markers) and `value` (the
  description now), and for a drafted describe of a Post all its `draft` (rule 371); a clean merge is judged again,
  so that one that gives the description as it is writes nothing. A replay that holds such a describe keeps the same
  two in its held entry's `shows`, `conflict` and `value` (`review.Conflict.shows`), and the page's mending of it is
  made over that `value`, never over the description it shows by then, so that a change made since on another
  instance is merged in and not undone (rule 475). An approval carries `showed`,
  the four values the page showed (the description's blob, the recorded head, the base, with `baseRemote` for a
  remote's branch, and the number of marks needs input), which the route requires and nothing fills in (rules 370 and
  373). A drafted resolve or reopen keeps the number of messages its thread held when it was drafted, and Post all
  judges it over that (rule 370). A Post all's entry names the drafts it consumes and keeps them whole; they leave
  the drafts file only once the review's ref holds the post's commit, before the mark, and where that fails the
  entry stays for the next holder's recovery, which takes them out (`actions.FINISHED["review"]`, `review.consumed`),
  so that no draft is lost and none is posted twice. A held one goes back to drafts in one step that recovery
  finishes: the record `back` first, then the drafts put back by their ids, then the drop (`review.drafts_back`,
  `actions.RESTORE["review"]`, `review.restored`, rules 390 and 395), among the drafts of the review its ref holds
  then (`review.restored_under`), whichever came first of the return and the join below. An open a replay holds back
  because its ref
  holds a review of another opening version, opened on another instance, brings the drafts kept under its version
  to that review's, after them in their order, and its drafts file goes, in the same step under the lock, also at
  recovery (`actions.HELD["review"]`, `review.joined`, rule 395).
- A command writes under the name its `-n` gives, or else under `coduck.cliuser`, and the server as `coduck.webuser`;
  with `-w`, `review reply` and `review comment` write as `coduck.webuser` through the command's name, those of issues
  and projects as the web user of the state repository. News for a waiting caller is every commit on the review ref by
  another name, a commit's name being its `Through` trailer when it has one beside `Role: reviewer` and its author
  otherwise, plus a Done by anyone, and never a migration, a note or a commit of an entry that changed nothing; where a
  replay built the ref again after the version waited from, the news are the commits after the two part but those whose
  action ids the chain up to that version holds (`review.news`, rule 394); for the `wait` of issues and projects it is
  every commit on the comments ref by another name, read the same way, and never a change of the thing's file on `main`.
  The state of a review and what is new for the reviewer come from the side each write recorded and from the word that
  names each commit's action in its message, so the names of the actions are part of the behavior: `NO_WRITE`, `NO_NEWS`
  and `NO_ACTIVITY` in `review.py` list those words, and a new action goes into them on purpose. A run specification
  (`spec`) is in the last three: it changes no state, is news for no one and does not move the review's last activity.
  The facts of a review, `FACTS`, a change of its product, of its labels, of its clone (`register`, which commits of
  before 1.5.0 name) and of the remote it names for the ready signal (`remote`), are in the first two, and `register`
  and `remote` in the third too: they change no state, are news for no one, end no approval and no mark of the ready
  signal, and are no look of the reviewer's. The recorded head (`head`) is in the first two and in no other: it is news
  for no one and no look of the reviewer's, but it ends an approval and, where a person recorded it, moves the review's
  last activity; one the server recorded by itself, for neither side (rule 354), does not, since the commit time of the
  branch's head counts already (`review.acted_at`), so that every instance reads the same activity. A message the
  reviewer posted through a session answers the author's messages and is no look at the review: what else is new for the
  reviewer counts from their last write of their own.
- A review has no turn. Its state (needs input, approved, ready) says how far it is, read by the review machine,
  `model.review_state`, from the review's record and history alone, never from a clone, so that every machine that
  holds the same commits reads the same state; and three things end an approval: another recorded head (`head` in
  `review.json`) than the one the approval saw, a description or base other than the approval's, and a message with
  the mark needs input, an event `needs-input` in the conversation written in the message's commit. A message
  without the mark, a later Post all with Comment and a reopened thread end nothing. Heads are compared, not times,
  so a reset and a rebase end it too once their head is recorded: a write of the author's side records the head its
  branch moved to first, in an entry and a commit `head` of its own, which stays when the write is then refused, and
  every commit names the recorded span in its `Head` and
  `Merge-Base` trailers, read from the record and never from a clone. A note is a fact about the review: it changes
  no state and is new for no one, and it moves the time of the review's last activity. The ready signal is marked
  for the reviewer until either side writes again, an author's note included.
- A ready is refused until a remote branch that the clone of the command knows, `refs/remotes/R/B` as the last push
  or fetch left it, holds the approved commit: CoDuck never pushes or fetches for it, so a plain `git push R B` is
  enough. Which remote it checks is chosen in one place, `model.ready_remote`, from what `review.chosen_remote` reads
  in the clone: `-o`, the record's remote, the branch's upstream of its own name, the one remote that holds it. A
  URL of the record, or an upstream given as a URL, that no remote of the clone is ends the choice with a refusal,
  whether the upstream was set before the open or after, since no remote branch of the clone can show a push there.
  The remote it checked is recorded by an entry `remote` just before the `ready`, the two judged together before
  either enters the log (the first maker of `review.written`), and a refused ready records none, so a ready records
  no remote of the upstream first as the other writes of the author's side do; a head it recorded first stays.
- What a command stores never comes from the word typed. The five writes to a review that go through `review.act`,
  `review text`, `review comment`, `review reply`, `review resolve` and `review reopen`, store the word that `stores`
  of their row in `cli.COMMANDS` gives, the word 1.5.0 stored (`review text` stores `describe`), and every other write
  of a review stores the word its own function in `review.py` names; a verb of an issue, a project or a product takes
  its kind from its row; and the folders of the state repository stay `issues`, `projects` and `products`, so that a
  review written by one version reads the same on the other.
## Threads and anchors

- A thread's log only grows, and no write is lost: every write is a ref update on the condition of the ref's old
  value, tried again on a clash.
- A thread follows its lines by git's plain line diff from the commit it was written on to the head, and a thread on
  a text of the state repository, the description or a thing's file, from the blob of the text it was written on,
  where that blob is a text of the ref's history, to the text now (rule 353). Where a thread's part is applied on a
  ref whose history lacks the text it was written on, as after a replay that merged it, its anchor is written moved
  by that diff to the text there, naming that text's blob, or as written where its lines are gone
  (`review.anchor_where_applied`, `comments.anchor_on_main`, `review.moved_on_text`). There is no
  matching by likeness, no diff that ignores white space and no rename detection, on purpose. An outdated thread
  sits where that same diff put its lines, its `place`, while its `position` stays empty: what needs exact lines,
  a suggestion for one, reads `position` only. A thread on a file as a whole follows its path and no lines: its
  `position` is `{}` while it is current and null when it is outdated, its `place` is always null, and no
  suggestion applies to it (rule 122).
- `review show -u`, and `show -u` of an issue or a project, also list a resolved thread whose last message is another
  name's and came after the caller's last write to the review or the comments ref, marked `"answered": true` and in its
  heading; a caller who never wrote there is shown none, and `wait` is unchanged. `review.answered` resolves the version
  it is given to its commit among the ref's history, compares commits by that history, reading each such thread's log at
  the caller's last write, never by times.
- Threads are given in the order they were opened, by the commit that added each one's log (`review.opened_threads`,
  one `git log` of the review ref), those that one commit adds, as a Post all does, in the order of their ids, which
  are random. `review show` and the page read that order and keep it; never sort threads by their ids or their times.
- A message of a thread on a file as a whole shows a suggestion block as code (`renderBody` with `asCode`), with no
  Apply, and the server refuses to apply one: the thread has no lines to replace.

## Products, projects, issues and `main`

- Products, projects and issues live only in the state repository, the bare git repository `state.git` in the state
  folder, as Markdown files on its branch `main`. CoDuck reads them from the commit `main` points at, never from a
  worktree, and changes them only by a new commit on `main`, each the commit of an entry of the log of actions whose
  one part holds its changes as data (rule 391): the name of each change's maker and its arguments, from which
  `state.change_of` makes the change back, every maker being in `state.MAKERS`, the name of a thing it creates and
  the bytes of a file it attaches, and the subject of its commit. The write is judged, logged, applied and marked
  under the one write lock, and its compare and swap on the branch's old value meets only a hand: then the entry,
  never answered, leaves the log and the write is made again from its changes with a new entry. Only a replay and
  recovery build a commit from an entry's data (`state.replayed`, the applier of `main`), each change made over what
  it was made over, a batch as one commit and held back as a whole, every review a change names (a list of `reviews`,
  an attach to a review) read at its ref as the replay built it. The commit of an entry, made now or built again
  (`state.entry_commit`), takes from the entry alone its action id, its writer, its time and the version of CoDuck
  that made it, and from its part the line of what it was made over, so that the same entry on the same parent is
  the same commit whichever version builds it and whatever its changes write then. Reads write nothing; the first
  change makes the repository.
- CoDuck never deletes, renames or moves a file of the state repository. A commit it makes changes only the files
  its action names, and in a file only the field, the title or the text it names: every other byte, a field it does
  not know among them, stays as it was. Once a file is on `main` under `assets/`, CoDuck never changes, renames,
  moves or deletes it either: every attach adds one new file in one commit, under a name no file of the thing's
  folder holds in any case, and bytes that a file of the folder holds already under a stored name attach nothing.
- A file of the state repository that CoDuck cannot read is a problem of that file alone: CoDuck lists it, shows it
  as it is, offers no change of its header and goes on with the rest. What CoDuck writes is valid; it repairs
  nothing it did not set out to change and removes no name that leads nowhere.
- The header of an issue may hold three fields that it may also leave out (rules 585 to 589, which
  `tests/oracle/test_issue_fields.py` pins): `twin`, one value, the issue on GitHub that the issue is paired with,
  as `owner/repo#N` with N of 1 or more (`issues.TWIN`, stricter in its number than `tasks.PULL_REQUEST`);
  `milestone`, one value; and `assignees`, a list of texts. They made no new format: a version that does not name
  them keeps them as written, and the state repository stays in format 1. The tables of `issues.py` hold them,
  `SET`, `LISTS`, `KNOWN` and `ONE_VALUE`, with `OPTIONAL` for the values a file may leave out and `EMPTIED` for
  those a change may take away with None, the origin of a product and the twin and the milestone of an issue. A file
  whose twin has another form, whose twin or milestone holds two values or a value in brackets, or whose milestone holds blanks
  alone is unusable, a problem of the group `field` as a state of no kind is one of the group `state`
  (`issues.file_problems`), so that no reader takes an issue for paired by a twin it cannot read. The twin and the
  milestone are read as every field of one value is (rule 93, `issues.held`): a list on lines of one item gives that
  item as the value, and an empty value, in quotes too, is none, as a field left out is. An assignee is checked as a
  label is, when it is added and not when it is read. `issue set` takes the twin and `issue unset` empties it, and
  no command takes the milestone (`cli.NO_COMMAND`), though the routes of the server do, since they take whatever
  `issues.SETS` holds. What can be taken away is said in two tables beside each other: `issues.EMPTIED`, which the
  change (`set_value_change`) reads, and of those `issues.EMPTIED_BY_USERS`, which the choices of `unset` and the
  routes (`server.value_of`) read, so that null takes the twin away in a route as it takes the origin, and takes no
  other value away. The milestone is in the first alone: the GitHub sync takes it away through the maker, and no
  command and no route does. The view of an issue (`issues.issue_view`) holds
  `twin`, `milestone` and `assignees` only where the issue holds them, so that the view of an issue without them,
  and what `issue show -j` prints of it, is what it was before 1.8.0: an upgrade keeps what every read printed (rule
  578, `tests/oracle/test_upgrade.py`), and a key that every view gained would be a change of every such read. The
  page's own table of the fields it knows, `KNOWN` in `page/issue.js`, does not name the three: the page shows them
  as it shows every field it does not know, as written.
- A change of a value (a title, a state, a product, an origin, a twin or a milestone), a text or a list may name the
  value or the list it was made over (`over`), and is refused when the thing holds another by then, for a list
  another sequence of items where the change would change it; a text over another text is merged by lines with it
  (`git.merge_file`, the sides
  labelled by `model.WORDS`), written where the merge is clean and refused with `conflict`, the merged text with
  git's markers, where it is not (rules 371 and 391). The compare runs inside the change that `state.write` or
  `state.write_many` makes, so that the compare and the commit are one step under the lock; in a batch a change is
  compared with what the changes before it made. A change without `over`, as every command makes, is made over
  whatever is there, and its data records the value it read as its `over`, which a replay compares; a change of a
  list made over none is made over none in its data too, since adding always lands. On a replay a create lands while
  no thing of its kind holds the id of the name it made, and an attach under the name its write handed out alone:
  it lands while no name of its folder is that name in any case, the same bytes under another name among them, is
  NOTHING where a file of exactly that name holds the same bytes, and is held where one holds other bytes; a part
  held back gives the words the same write is refused with when it is made now, a batch's after the kind and the
  name of the change's thing, and a text whose merge conflicts its merged text after them and as the refusal's
  `conflict` (`state.Conflicted`), which the list of held actions shows. The line of what a commit on `main` was made
  over is `{"over": {"changes": [...]}}`, what each change of its entry was made over, a text by the id git gives it
  as a blob (`git.blob_named`, the one reckoning of it, with no git).
- The first word of the subject of every commit CoDuck writes on `main` of the state repository names its action,
  one of `state.ACTIONS`; a commit made by hand may say anything. A change of many things has one action, so the
  joined subjects of its changes start with that word too. The first word of a commit on a comments ref is
  `comment`, `reply`, `resolve`, `reopen`, `mirror`, `receive` or `edit`, or `migrate` for the migration's step to
  format 2 or to format 3, and no such commit is ever made on `main`; `watch.COMMENT_EVENTS` holds the seven, and
  `state.ACTIONS`, the first words on `main`, none of them. The first word of a commit on the pins ref is `pin`,
  `unpin`, `rename`, `star` or `unstar`, the kind of its entry, the migration's included, which brings a pins file
  of before in as pins.

## Comments on issues and projects

- The comments on an issue or a project live only in the state repository, in a ref of the thing's own,
  `refs/coduck/comments/issues/NAME` or `refs/coduck/comments/projects/NAME`, and nothing of them is written on
  `main`: a comment moves no version of `main` and changes no review. It is its thing's latest activity, by the
  newest commit of its ref, which `issues.commented` reads with the refs of each request and never keeps in the
  catalog, so a ref this version cannot read counts by its newest commit too. The tree of a comments ref holds
  `comments.json`, in format 3, and `threads/ID.jsonl` and nothing else, and a thread's log only grows. Every write is
  one commit on the ref, the commit of an entry of the log of actions (rule 392), judged by the landing rules of
  `model.Comments`, those of a review's threads: a new thread while the thing's file is on `main` and its id is free,
  a reply while its thread exists, a resolve or a reopen while the thread holds the number of messages it was made
  over, and NOTHING, which writes nothing, where the thread is in the state it sets already. Its compare and swap
  meets only a hand under the lock: then the entry leaves the log and the write reads the ref again and is made
  again, and refuses a ref that another hand replaced meanwhile, one that is gone or no longer holds the commit an
  earlier try read. The events of a commit made of an entry take the entry's time, and `comments.replayed`, the
  applier of the comments refs, builds the same commit again from the same entry on the same parent. A comment needs
  the thing's file in `main`,
  whether it can be read or not; the ref of a thing whose file is gone stays and shows nowhere. A thread on lines
  counts them over the whole file, its header included, names the text it was written on by its blob, and follows
  its lines from that blob, a text the file held along `main`, to the file's text at the `main` read (rule 353). A
  comments ref this version cannot read, by what its newest commit holds, is refused as a
  whole, by every read, every write and `wait` at each poll, and left out of the summary; nothing repairs it. A ref
  of format 1 or 2 is such a ref until `coduck state migrate` brought it to format 3 (rule 600).
- From format 3 a message holds an id, eight hex digits that no message of the comments has, made with its entry
  (`made.message`), and a message written before is named `#N` by its place among the messages of its thread,
  counted from 1 (rule 601). An `edit` event names its message by that id and changes its body, gives it `comment`,
  the address of its comment, or both: the log of a thread still only grows, and `comments.events_read` gives the
  body a message has now with its earlier ones, which the view shows as `versions`, and each edit with `of`, the
  name and the time of its message, and `was`, the body it replaced (rule 602). The command names an edited message
  by that name and time, which the line of the message shows, and prints each text of a message once: in a listing
  the message's line holds the text it has now and the edit's the text it replaced, and in the news of `wait`, which
  holds the edit alone, the edit's line holds the text it gave. The address is a
  text that CoDuck keeps as it is given and never takes apart, and nothing of the stored form, neither the mark of
  a thread nor a message's address, names a forge or reaches one: `comments.py` talks to no twin, and the actions
  `receive` and `edit`, which bring in what a twin holds, are for the code that does (rule 607).
- One thread of an issue that has a twin carries the mark of the mirrored thread, a `mirror` event in its log,
  since `comments.json` never changes after its first commit. Whether the issue has a twin is read from its file at
  the commit of `main` a write is judged on (`comments.has_twin`: a `twin` in a header that reads, one value that
  `issues.twin_value` takes, so that the form of a twin is that of rule 586 alone), which on a replay is `main` as
  the replay built it; a project has none. The landing rules are rows
  of `model.RULES` as every write's (rule 612), so a replay judges each as when it was made: the mark, on a thread
  or with a new one, lands only on an open thread on the whole issue while no other thread carries it, and is
  NOTHING on the thread that carries it (rule 603); a resolve of a mirrored thread is held (rule 604); a message in
  it is held while the issue has no twin, the thread keeping its mark and its messages (rule 605); a comment that
  arrives (`receive`) is a message in the mirrored thread, the one it names or else the one the comments hold, under
  the name and at the time it was written under and on the agent's side, whatever the entry's writer and time, opens
  that thread where the issue has none, and is NOTHING where a message of the thread holds its address; an address
  is one message's, so an `edit` gives its message none that another message of the thread holds
  (`model.address_held`), changes the body alone where it gives one beside such an address, and is NOTHING where it
  changes nothing (rule 608); an `edit` needs its thread and its message alone. Where a replay writes a comment
  that had opened a thread here into the mirrored thread another instance marked, the thread it had opened is not
  built, and a later part that names it is held as every part whose thread did not land (rule 392); no message
  lands in another thread than the one its part names but that comment, which holds its address, so none is left
  to be posted twice. `comments.act` refuses the mark from every writer but the reviewer's own,
  one on the reviewer's side with no `through`, and the route refuses `receive` and `edit`, so that no command
  starts a mirrored thread and no request brings anything in (rule 606). The view gives the messages of the
  mirrored thread in the order of their times, every other event at its place in the log (rule 609). That order is
  the reader's alone: each message of the view holds `number`, its place among the messages of the log, by which
  the page's address of a message names it and `comments.logged` gives the log's order back, and who a thread
  waits on, in the view's `waiting`, in the summary's counts and in `show -u`, is who did not write the message that
  came in last, read from the log. The mark and an edit are no one's word in a thread. The news of `wait`
  (`comments.news`) says of each thread whether it is the mirrored one, read from its whole log at the commit of
  the news, so that its heading says so as that of a listing does (rule 610).
- A message over the limit that GitHub names for a comment is refused where it is written, since what stands in
  the mirrored thread is posted to the twin as it is and GitHub says that a comment holds no more than 65536
  characters, `comments.COMMENT_LENGTH`, the one place that names the limit. It is what GitHub says where it
  refuses a comment, `Body is too long (maximum is 65536 characters)`, and not what it holds: it took a comment
  of 66,040 plain letters the one time that was measured.
  A write that is made now (`comments.judged`, which the command and the route both
  go through) refuses a reply in the mirrored thread and the message of a new thread that starts as the mirrored
  one where it holds more, in words that name the limit and say that the thread is mirrored, and the mark on a
  thread that holds such a message without the address of a comment (`comments.unpostable`). It is no landing
  rule: a replay judges no length, so a message that was written before stays where it is; a comment that
  arrives and an edit hold what the twin holds and are never refused for their length; and every other thread
  takes a message of any length (rule 830).

## Pins and stars

- The pins are the reviewer's and live in the state repository, in the ref `refs/coduck/pins/home` (`pins.REF`, rule
  415), whose tree holds `pins.json` alone: `{"format": 1, "projects": [...]}`, the names in the order they were pinned;
  while a view is pinned, `{"format": 2, "projects": [...], "views": [{"name", "page", "query"}, ...]}`, the views of
  Issues and of the Reviews list in the order they were pinned, no two of one name and no two of one page of one query;
  and while a star is set, `{"format": 3, "projects": [...], "views": [...], "stars": {"issues": [...], "reviews":
  [...]}}`, the full names starred of each kind, each once, in the order starred. It is written in format 3 while a star
  is set, else in format 2 while a view is pinned, else in format 1, so pins no star touched stay what 1.1.0 reads and
  pins no view touched what 1.0.0 reads, and `pins_in` reads the three formats and nothing else. A view's query is the
  text after the `?` of its page's address, which the server keeps without reading it. Every pin, unpin, pin of a view,
  rename and unpin of a view, star and removal of a star is an entry of the log of actions and one commit on the pins
  ref, whose subject names it (`pin project NAME`, `pin view NAME`, `rename view OLD to NEW`, `unpin view NAME`, `star
  review NAME`, `unstar issue NAME`), made by `pins.write` under the write lock on the pins at the ref's tip and judged
  by the landing rules of `model.Pins` when it is made and on a replay (rule 416), whose applier, `pins.replayed`,
  builds the same commit again from the same entry and parent: a pin and a star always land, and so do an unpin and the
  removal of a star, each NOTHING where it is set or gone already; a pin of a view is held back where a view holds its
  name by then, and is NOTHING where a view holds its page and query, under any name; a rename is made over the old name
  and lands while a view of that name is pinned and no other holds the new one, is NOTHING where a view holds the new
  name and none the old one, as after the same rename made on another instance, and else is held back, in the words its
  write is refused with when it is made now. Made now, a write that changes nothing writes nothing and answers the
  version the ref has, but an unpin or a removal of what is not set, and a pin of a view whose page and query another
  view holds under another name, are refused in the words they had. A pin or a star moves no version of `main`, of a
  review or of a comments ref; the watch's pins digest, the version of the pins ref (rule 418), moves, and every write
  of the pins answers that version. It reads only what the schema of `pins.json` allows, and of that not two views of
  one name or two views of one page with one query, which the schema cannot say, and refuses anything else as a whole, a
  tree with anything but `pins.json` as a plain file among it, in the words `pins.UNREADABLE_WORDS`, repairing nothing;
  a name that is no project stays until it is unpinned, and a star on a name the listing lacks until its star is taken
  away. The pins stop nothing else: the routes of pins, views and stars refuse such a ref, but `GET /api/feed` answers
  its refusal as `pinsProblem` with no pins, the watch gives it the digest `pins.UNREADABLE`, and Projects and a
  project's page draw without the pins; a replay holds an entry of the pins back on such a ref, in those words, so that
  nothing overwrites it. An entry of the pins shows, as a change of `main` does, its words (`pins.words_of`): its
  subject and, for a pin of a view, the view's page and query, which `GET /api/held`, `coduck held list` and the page
  give, so that the writer of a held one can tell what it asked for. A `pins.json` in the state folder, left by a
  version before 1.5.0, is read by the migration's step alone, and only while nothing but the migration wrote the pins
  (rule 417).

## Attached files

- A file attached to a thing is a plain file on `main` at `assets/FOLDER/NAME/FILE`, or, for a review named by its
  branch, at `assets/branches/`, the path of its ref after `refs/coduck/branches/` and FILE, whose address encodes
  each segment (rule 347), which its path alone ties to its thing, of 1 to 5,242,880 bytes; the state repository stays
  in format 1. The upload, `POST
  /api/FOLDER/NAME/assets`, is known by `respond` before its body is read: one without `Content-Length` is refused
  with 411 and one above the limit with 413 at once, its body then taken off the connection in pieces, never held
  whole. The download, `GET /assets/FOLDER/NAME/FILE`, serves only the plain file at exactly that path of `main`,
  refuses a segment that is empty, `.` or `..`, or holds a slash or a control character once decoded, follows no
  link, never guesses a type, serves the four image types of `assets.IMAGES` alone as images and every other file,
  an SVG among them, to download, and carries `assets.GUARDS` on every answer. An attach is no commit on a review's
  ref and no news for `wait`.
- The address of a file attached is read in two places, `assets.served` behind the download and `assetOf` in the
  page's `core.js`, and the suffixes shown as pictures are kept twice, `assets.IMAGES` and `IMAGE_SUFFIXES` in
  `core.js`: change them together. `tests/test_page_assets_more.py` holds the two to every row of the tables of
  `tests/assetcases.py`. A review named by its branch has its files under `assets/branches/` at the path of its ref,
  whose name both read as `names.name_of` reads the ref, `branchNamed` and `isBranch` in `core.js`;
  `tests/test_page_names_more.py` holds the two to every ref of `tests/namecases.py`. The address is split at its
  slashes before each segment is decoded, as the server decodes it, and its query and fragment are not read, since
  the server reads neither. A text of the state repository is
  rendered with the env field `assets`, and a thing's text and its comments with `things` and the thing's file,
  from whose folder a relative path resolves; a Markdown file of a branch, the linked view and the editor of a file
  of the branch get neither.

## The log of actions and recovery

- The log of actions, `actions.log` in the state folder, is a write ahead log (rules 380 to 385), and
  `src/coduck/actions.py` alone reads or writes it. Every write of the server and of every command is an entry there
  first, appended and made durable (an `fsync` of the file, and of the folder where the file is new) before any ref it
  names moves, under the one write lock, an `fcntl` lock on `write.lock` beside it, which every write, every write of
  the drafts, of the registry and of the pins, the pusher's acceptance, a replay and recovery take (`actions.locked()`,
  taken once by a thread however often it nests); the write then moves its refs, through `git.update_ref` or
  `git.transaction` alone, and writes the mark `applied`. Each record is one line: the length of its payload in hex, its
  SHA-256, and the payload, JSON that names its kind and the log's format, 1; the first record is the header, which
  names the state repository by the first commit of its `main`. Recovery runs first for every holder of the lock: it
  cuts a torn tail, a last record with no newline, and finishes a step whose last record is not the mark, building its
  refs again from their copies and the log (`actions.APPLY`, which `state.py`, `review.py`, `comments.py` and `pins.py`
  fill as they load, makes a part's commit on a parent, the same commit from the same entry and parent). A whole record
  that cannot be read, or a log of another state repository or another format, stops every record being written, with
  words that name the file and the record, and reads go on; nothing after it is ever dropped. The local ref of anything
  is its copy under `refs/fetched/`, what the remote took, with the parts pending on it applied in the log's order (rule
  383); an entry leaves the log once the remote is seen to hold a commit with its action id, or, where no remote is set,
  once its mark is written. A ref with a commit no entry made between its copy and its tip is never built again, and
  `coduck state problems` names it. The records of one step are one unit (rule 384 (a)): the records one call of
  `actions.written` appends go into the file as one frame, a record `step` that holds them, which the reader reads back
  as the records it holds, so that a stop inside the append leaves a torn tail; a log of the older form, a step's
  records each in a frame of its own, is read as it stands, every whole record a record of the step, since recovery
  finishes a step from any part of it. An acceptance is one record `accepted` that names every part it accepts, read
  from the whole chain between the copy and the commit the remote took; it sets the copy and `refs/incoming/` of each
  ref in one transaction, and so does recovery after a stopped acceptance, which also accepts every pending entry that
  commit holds, so the ref reads as the remote's either way; a copy is put only at a commit the state repository holds,
  and moves only forward (e). What the remote is seen to hold, `refs/incoming/`, a fetch moves outside every lock, so no
  step under the lock fails because a fetch moved it: an acceptance and recovery move it on to the commit the remote
  took only where that comes after it, never back past what a fetch brought, each move on the condition of the tip just
  read, and the transaction is made again on what a fetch moved meanwhile (`actions.forwarded`); the migration empties
  it by deletes that name no tip. A mark that cannot be appended refuses nothing: the write stands, and the next
  holder's recovery writes it (b). Once a step's records may be in the file, as after a rename of the log or an fsync
  that failed, a failure cuts them back out, durable, and refuses the write; where the cut fails too, the process says
  that the log may hold a write it refused and writes or recovers no more there (`actions.POISONED`, (c)); so does a
  holder whose withdrawal of its unmarked entry fails, in the place of its own refusal. A ref is durable before its mark
  (f): `git.settled` makes durable the folder of each loose ref git moved and every folder git made on its way to it,
  and a folder whose fsync fails fails the step with `git.NotDurable`, which no compare and swap retries, its entry left
  for recovery, which makes durable before it marks the folders of every ref its step moved, the copies and
  `refs/incoming/` among them. A replay moves no ref whose rebuilt tip is the tip it has, puts no copy at a commit that
  is no descendant of it, and checks before its record that every ref it judged is its incoming tip with the parts that
  landed applied (g); it builds again in the same step every ref with parts pending, also one whose incoming tip did not
  move or that the remote lacks, on its copy, so that a part that reads another ref, as a comment's anchor reads `main`,
  reads it as the replay built it (rule 389). Its record names the refs it judged, by their copies, and the other refs
  it built again (`others`), and recovery of a stopped replay finishes it as it would have ended: every ref it judged
  built on the copy its record names and every other one built again on its copy with every part pending on it, also a
  ref no live part is on any more, as one whose head of the server's it dropped, and one whose commits carry their ids
  already, as a comment whose anchor reads the text of `main` that the replay merged. Taking in (`actions.take_in`, rule
  387) is a step of its own: one record `taken`, durable, that names the incoming tip it puts each copy and each local
  ref at and the pending parts that tip carries, which it accepts, then one transaction, then the mark; it takes in only
  a ref whose incoming tip descends from its copy and from its local tip, or that is new here, and whose incoming chain
  carries every part pending on it, and the first taking in of a state repository with no log, as a join's, writes the
  log, whose header names the first commit of the incoming `main`. An entry nobody asked for, the head the server
  records (rule 354), carries `actions.UNASKED`, and a replay or recovery where it does not land drops it, in the record
  `replayed`'s `dropped` or a record `dropped`, rather than hold it back. The log is rewritten only by
  `actions.log.new`, `fsync`, a rename and an `fsync` of the folder, between two steps and never inside one (d): once it
  holds no live entry, by the next append, and past 1,000 records only where it holds more dead records than live ones;
  one whose header names another state repository is written anew so while it holds nothing to apply, and otherwise
  stops every write. Every command and the server read the log as they start, with no lock, and take the lock for
  recovery only where it ends in a torn tail or a step with no mark. An entry that does not land on what the remote
  holds is held back, with what its refusal carried beyond its words (a refusal's `shows`, else its `conflict`, git's
  merged text, which `GET /api/held` gives as `shows.conflict`), listed by `GET /api/held` and `coduck held list`, with
  the watch's digest `held`, tried again (`retried`) or dropped (`dropped`) by the user alone; a held Post all goes back
  to drafts by a record `back` first (`actions.back`), then its drafts, then its drop, a stop between them finished by
  recovery through `actions.RESTORE`. Recovery runs `actions.FINISHED` of each entry of the step it finishes, after its
  refs moved and before its mark, as the drafts a Post all consumed taken out. Every entry is made by `actions.entry`,
  its time the committer date of git's environment where it is set, read as git reads it, a form the reader does not
  know asked of git (`git.committer_seconds`) and one git refuses refused, else the clock (rule 358). A write whose
  compare and swap met a move by hand withdraws its entry (`actions.withdrawn`) and appends a new one in the same hold.

## Git as the record: the server's memory, the signal, the catalog and `coduck watch`

- Git is the only record of the state; the log of actions holds only what the remote has not taken yet. The server keeps
  no database, queue or change feed; the page and `coduck review wait` read the review refs, the `wait` of issues and
  projects reads the comments refs, `coduck watch` reads `main`, the comments refs of issues and the review refs that
  moved, and the page polls the server's watch twice a second while its tab is shown and every three seconds while it is
  hidden, which answers the signal of a change and the digests of `main`, the comments refs, the review refs, the pins
  ref, the remote and the held actions, to know when a page must read again; the page reads the version of the review it
  shows and the listing's version when the signal moved, and every three seconds while its tab is shown, for a branch
  moved in a clone, which moves no signal. The only state the server keeps outside git is the reviewer's drafts, keyed
  by a review's opening version, the registry of clones, the key that guards runs, and the folders of runs while they
  go, under `~/.local/state/coduck/` (`CODUCK_STATE_HOME`, the key `folder` of `[state]` in `config.toml` and
  `XDG_STATE_HOME` move it, in that order), beside `write.lock`, which holds nothing, the log of
  actions, `repos`, the list of registered repos of the versions before 1.0.0, which nothing writes and only the
  migration reads, and `changed`, the signal of a change, which is no record. That folder is the machine's
  (`common.state_dir`): the key, the folders of runs, `repos`, the folder of the GitHub sync, `gh-sync/` (rule 675),
  and `current`, one line that names the current state repository, `default` where there is none, are its own and of
  no state repository, and every other file is of a state repository: of `default` in
  the folder itself, so that nothing of before moves, and of every other in `repositories/NAME/`
  (`common.repository_dir`, rules 405 to 407), from which every path of a state repository is taken, so that the log,
  the lock, the signal, the drafts, the registry and the letter of one are never read for another. Every command and the
  server read `current` once as they start (`common.chosen`, which `cli.main` enters) and work on that one alone, a
  server for its life, whatever `coduck state switch` writes meanwhile, and they find the state folder then, once
  (`common.state_place`), whatever the config file says meanwhile; `state backup DIR NAME` works on NAME, and
  leaves in DIR of the files of a state repository's folder only those NAME holds, taking out the `pins.json` a backup
  of a version before 1.5.0 copied, so that DIR holds one state repository of one moment whatever an earlier backup
  wrote there, and a join that builds a folder before it renames it into place points every path at it
  (`common.located`). A `current` that names no state repository here refuses what needs one, and `state switch` mends
  it. A run lives in the server's memory: nothing of it is written to git, its folder is removed when it ends, and what
  the server remembers of finished runs (the last twenty, for the page to read) is gone when the server stops. So is the
  outcome of the last push to the remote, which a new server learns again with its first push. The browser keeps the
  key, the authors whose code the reader agreed to run, the reader's private results, whether the editors
  show their preview (Preview, as `coduck.preview`) and the files the reader marked viewed, in local storage as
  `coduck.viewed.OPENING`, none of which the server stores.
- The signal of a change, rule 422, is a hint and never a record: `changed` in the state folder, one line of 16 hex
  digits drawn at random, which `common.signal` writes anew in place, with no `fsync`, once a ref of the state
  repository, the drafts or the registry moved: by every holder of the write lock that wrote, as it releases
  it, after the mark of the log of actions (`actions.locked`), which every write of a ref holds, and also in
  `review.swapped`, in `review.save_drafts` and in `clones.save`; `coduck state migrate` and the first commit
  of `state.make` move refs and write none, and the fallbacks find them. It never fails the write it follows: one that
  cannot be written is left as it is. `common.signalled` reads it, None where it cannot, and a reader only compares it
  with the value it read before. Each reader reads it before what it guards, so that a write it misses moved its ref
  after that was read, and has a fallback for a ref moved by hand, which moves no signal (rule 423): the server's watch
  (`server.Watch`) answers from memory for `server.FALLBACK` seconds at most, while two keys hold: the signal, and
  `remote.Pusher.stamp`, what the remote's digest is made of, read with no git (the stat of the state repository's
  configuration, the URL, the last outcomes of a push and of a fetch and the problems the pusher holds, and the stamp of
  the log of actions, whose counts the digest gives), since a setting of the remote and the end of a push or a fetch
  change that digest and move no signal, and a signal for them would wake every `wait` a second time after each write.
  `remote.Pusher.digest` answers the digest with the stamp it was made from, in one step under the pusher's lock, so
  that its own read of the configuration costs no second read of git. The memory holds only what costs a git start, the
  versions and digests read from refs; what is read from a file of the state folder with no git, as the digest of the
  entries held back, is read at every poll and never kept, so that a file written by hand, which moves no signal,
  shows at once. `wait` reads
  it every `cli.LOOK_SECONDS` and asks git again every `cli.POLL_SECONDS`, and once more at its time limit where it
  slept since it last asked, so that news the signal did not tell of is never answered as none; `coduck watch` reads it
  every `watch.PAUSE` and looks at the refs every `watch.FALLBACK`; the pusher reads it every `remote.LOOK` and looks
  every `SOON` seconds. Every write route of a review, the drafts, `main`, the comments, the pins, the views and the
  stars, and the upload, answers `signal` beside what it answers, through `server.written` (rule 421); the routes of the
  remote and of runs do not.
- `coduck watch` writes nothing and reads the state repository alone: it lists the refs it watches when the signal of a
  change moved and every three seconds, reads the new commits of those that moved with git (`old..new`), and builds its
  lines from the catalog. Of `main` it reads the commits that changed a file of an issue, a file of a project or an
  attached file (`watch.log_of`), and a commit gives the lines of the issues it changed, then of the projects it
  changed, then of the files it attached, each in the order of names or of paths (rule 595), so that the lines of
  issues and of attached files stand in the order they had before a project had lines; the comments of a project are
  watched by no kind, and a line is known by its commit, kind, name, event and asset together. A commit a replay made
  again keeps its action id, so the watch reads each ref and action id
  once, a commit of an entry that changed nothing not at all, one made by hand as ever, and forgets an id only from the
  look after the one whose read of the log of actions no longer held its entry, the log being read before the refs are
  listed, since only then the refs it holds hold that commit as the remote took it (`watch.Seen`, rule 394). As it
  starts, after what `-s` prints, it counts as read the action id of every commit that a listed ref holds at its
  listed tip and its copy, read then, lacks, whatever the log holds by then, so that a write made before it started is
  told no second time when a replay makes it again, also where the remote took the write made again before the watch
  counted (`Seen.seed`, rule 209); the next look keeps those ids, as ids the log held. It names a
  change's author as `wait` does (`review.poster`) and leaves out the actions of `review.NO_NEWS`, as `wait` does; no
  other reader of those exists. It ends on an interrupt with 130 and on a closed output with 0, and leaves no process
  behind: beside the batch of `cat-file` it reads objects through (`git.Batch`), it runs one git at a time; an interrupt
  ends the git that runs, and the batch ends as every command's does, from `cli.main` and from `atexit`.
- The server holds the catalog of the state repository, with the stamps of its history, for the last commit of
  `main` it read (`issues.current()`, under a lock), with the reviews it knows: their names, summaries and the refs it
  cannot read. It is a cache of a pure function of that commit and of the review refs, not state: it is keyed by the
  state folder, the commit and the digest of the review refs, and the first read after a commit on `main` or a write
  to a review, by anyone, makes the next one from it (`issues.followed`, rule 428): the things of the files the move
  changed read again from the trees of the two commits, their stamps and the attaches from one log of the new
  commits, and the records of the review refs that moved, so that it holds what a catalog read anew holds. A move of
  `main` that is no line of commits each the one parent of the next, as a merge or a move back, or that touches
  anything in a kind's folder but a thing's file, at its end or at any commit on the way, as a file made a folder and
  a file again between two reads, is read anew, since only a whole read can say what it changed.
  What is derived from it when first asked for, as its problems, who names whom and the newest attach of a file to
  each thing along its commit (`attached`), is part of it, and nothing else writes into it. Hang nothing on it that
  those do not decide: the comments refs move no version of `main`, so `issues.commented` reads them with the refs
  of each request and keeps only the stamp of each newest commit it read, by the commit's id, which no write makes
  stale, so that every answer is the one a fresh read gives, a ref moved by hand among them; `issues.said_of` joins
  the two. The projects of an issue through its parents (`boards_of`) are part of it.

## The sync, the remote, instances and their ids

- The id of a product, a project or an issue is made once, in the entry of its create, under the write lock, and no
  replay changes it (rule 404). The instance a state repository started on makes ids of digits alone, and every instance
  that joined it later its letter and a number, `b1`, one more than the highest of exactly that letter
  (`issues.next_id`), so that two instances never make one id (rules 400 and 402). The letter is the file `letter` of
  the state repository's folder, which `common.letter_of` reads: none for digits, a letter from `b` to `z`, or `pending`
  and the instance's id while a join has not taken it, and then nothing is created (rule 403). On `main`,
  `instances/LETTER` names by its id the instance that took each letter; no older version reads it. `coduck state join
  NAME URL` (`remote.join`, rule 408) builds the folder of NAME whole beside its place, the remote fetched and taken in
  and the letter pending, makes it durable and renames it into place, makes NAME current, and takes the letter last
  (rule 401): the first free one, by one commit `make instance LETTER` pushed straight to the remote's `main` outside
  the log and moving no ref here, made again on what came in where `main` moved, and found again by the instance's id
  after a stop. So a second run of the same join finishes one that stopped anywhere, a race lost leaves no ref at a
  commit no entry made, and no letter is held by two instances or by none. Its folder beside the place of NAME is named
  `.join.NAME.PID.` and what `tempfile` draws, and a join of NAME first takes away each such folder whose process runs
  no more, never one of a join at work. A join writes nothing of another state repository of the machine; each of its
  rounds checks what the fetch brought before it takes any of it in, and takes in nothing and takes no letter from a
  remote whose `main` this version does not read or starts at another first commit than the one taken in; it confirms a
  push of its letter by the next fetch, the last round's too; it checks the URL against the origins of the products of
  the current state repository where one can be read, and with none goes on; and it prints a URL, git's words about it
  among them, without the user, password, query and fragment of the URL given or of the one the folder keeps.
- The state repository's remote is an ordinary git remote: the key `remote.origin.url` of its own configuration, which
  `coduck state remote set`, `coduck state remote remove` and the routes of the remote write and take away, changing no
  other key. CoDuck reads no other setting of the remote and owns no credentials: what git's configuration and
  environment hold, credentials, push addresses and rewrites of addresses among them, is the user's, used as it is, and
  git's words are shown as git gave them. A URL is checked for two things alone: one line without white space or control
  characters, and not the origin of a product, by host and path without regard to case (`issues.one_repository`).
  Setting a remote first pushes what there is to the URL within `TEST` seconds, or runs `git ls-remote` while the state
  repository holds nothing to push, and writes the key only when that went through; otherwise it is refused with git's
  words and nothing changes.
- Besides that test, only the server pushes, from the sync, the turn of the pusher's thread in `src/coduck/remote.py`
  (`Pusher.look`, rules 386 to 389, 397 and 398): `git push origin` with `main`, each comments ref, each review ref and
  the pins ref named as `SHA:REF`, never forcing, deleting or sending tags, at a turn that runs once when it starts, at
  once after a write of the server, within `LOOK` seconds of a move of the signal of a change, within `SOON` seconds of
  the turn before and when a fetch is due, one turn at a time; a test of a new setting runs beside it, and two settings
  at once run two tests, which harm nothing since none forces. A turn records first the heads that moved ahead in this
  machine's clones (`review.recorded_heads`, rule 354), with or without a remote; where one is set, it fetches
  (`remote.fetch`, rule 386): `git fetch origin` with the refspecs of `remote.REFSPECS` on its command line, into
  `refs/incoming/` alone, with no setting, tag, `FETCH_HEAD`, prune or maintenance, every `FETCH_SHOWN` seconds while
  the server answered a page within `SHOWN` seconds, every `FETCH_IDLE` seconds otherwise, at once when it starts and on
  Try again (rule 430); then, under the write lock and with no network, it reads each ref's step, `model.sync_step` of
  the local tip against the incoming tip, takes in and replays (`remote.take_in`, through `actions.take_in` and
  `actions.replay`), and outside both locks pushes every ref whose step is to push, all in one push, every ref at a
  start, Try again or a new setting. Each ref of a push ends by git's porcelain words (`remote.outcome_of`): taken,
  recorded accepted; refused because the remote moved, which fetches and replays at once, at most `common.ATTEMPTS`
  rounds in one turn, after which the next turn, `SOON` seconds later, fetches and goes on (rule 397); refused by the
  remote's own rule, said with git's words and pushed again only after the next change of any local ref, written here or
  taken in (a taking in or a replay that moves a ref clears every ref's outcome, `remote.take_in`), Try again, a new
  setting or a start; a push that fails as a whole, pushed again also after the next fetch that reaches the remote. A
  fetch that cannot reach the remote ends no turn: the push says for itself whether the remote is there. A turn that
  cannot run, where the state repository is in another format or the log stops every write, says why and waits `SOON`
  seconds for the next, never a fetch that came due meanwhile; a clone git cannot read costs the heads of its own
  reviews alone, and the server's log says each such failure once (`Pusher.say`). The words of a failed fetch or push
  reach the view, the page, a command and the log without the user, password, query and fragment of any URL in them
  (`remote.unsecret`). The pusher's thread takes every path of a state repository from the folder of the one its server
  started on (`common.located`) until it has ended, also once the server's own hold of it ended before a turn did. A
  turn with nothing to take in or replay reads the steps without the write lock, and the write lock is never held across
  the network. A ref a hand rewrote at the remote, one that holds a commit no entry made while the remote moved on, and
  one a hand took away here that has a copy, is never taken in, since the sync undoes no move of a hand, and the view
  and `coduck state problems` name it (`actions.remote_problems`). The view, `GET /api/remote`, gives the URL, the last
  push and the last fetch with how long each took, `pending`, true while a push goes or is about to start, the counts of
  the log, and those problems. Besides the sync, two commands fetch and no other: `coduck state migrate` fetches into
  `refs/incoming/` before the step to format 9, takes in what the remote holds further by `actions.take_in`, with no
  replay and no push, and compares what is left (rule 361), and `coduck state join` fetches the remote it joins. The
  pusher reads the configuration and decides to start a turn under its lock, so that no turn starts for a remote taken
  away meanwhile. A fetch or a push is stopped with its process group after `TIMEOUT`, when the server ends and when the
  server sets the remote anew, and a test of a new setting after `TEST` and when the server ends; nothing of their
  groups is left running once they have ended, and no wait on their processes is without a bound. `SOON`, `LOOK`,
  `TIMEOUT`, `TEST`, `FETCH_SHOWN`, `FETCH_IDLE` and `SHOWN` are read from the module each time they are used and copied
  nowhere while it loads, as a default argument would copy them, and `remote.py` imports neither `server.py` nor
  `cli.py`: the tests set them on the module before a server starts.
- Never configure a fetch that writes into `refs/coduck/` of the state repository: with pruning on it deletes every
  review and comments ref the remote lacks. CoDuck itself never fetches into it. The migration's fetch from a
  clone's path stores no ref and turns pruning off by its option, since a user's `fetch.prune` would apply; its
  fetch of the state repository's remote (`git.fetch_refs`) names its refspecs on the command line, into
  `refs/incoming/`, with the same options and with git's option that sets aside every refspec of the
  configuration.

## Formats and migration

- The state repository has a format, the number in its file `format`, 1 today. A CoDuck that finds another number,
  or none, reads and writes nothing there. A change to what a valid state repository is makes a new format, with a
  step in `src/coduck/migrations.py`.
- A review's stored form has a format, the `format` of `review.json`, 9 today. Any change to what a valid stored
  review is makes a new format, with a step in `src/coduck/migrations.py` and the schemas of the new format under
  `src/coduck/schema/<format>/`. Readers know the current format only and hold no fallback for an older one: a review
  ref of the state repository in another format is no review this version reads, and is refused with its reason,
  listed with its refusal and named by `coduck state problems`, while every other review reads as ever.
- Formats 1 to 7 were kept in the clone of each review's branch, as `refs/coduck/N`. `coduck state migrate` brings them
  into the state repository in this order, and in no other: it brings each clone's reviews to format 7 in place;
  plans, by reading alone, every refusal before anything is written; builds the objects; writes the state
  repository in one `git.transaction`, every review ref and the chain on `main` of its projects and issues, made
  again when `main` or a review ref moved meanwhile; checks what it wrote, and touches no clone when anything does
  not hold; and last deletes the clones' refs, one transaction per clone, each delete on the condition that the ref
  still holds the commit it copied. Moving in never pushes, and never fetches from a remote: its one fetch takes
  objects from a clone's path, stores no ref and turns pruning off (rule 123). Only the epic files that a review's
  branch adds, against its merge base, become issues. Then, unless anything was refused, `migrations.in_store` takes
  the step to format 9 inside the state repository (rule 361): it plans by reading alone every review of format 8
  and every comments ref of format 1 or 2, which it brings to format 3 by a commit that changes `comments.json`
  alone (rule 600), and with none writes nothing; where a remote is set, it fetches the remote's
  refs into `refs/incoming/`, emptied first; takes in, as a turn of the sync does, what the remote holds further
  (`migrations.taken_in`): each ref this state repository holds whose step, by `remote.steps_of`, is to take in,
  `main` and every other ref of the sync beside those it would rewrite, set with its copy to the remote's commit by
  `actions.take_in` under the write lock, the one implementation of a taking in, so that a machine which migrates
  after another machine of its remote did holds what that one pushed, one commit further on each ref and in the
  newer format; a ref new at the remote it leaves to the server's first turn, with no copy, so that the pins file is
  read as before while this state repository has no pins ref; it replays nothing there,
  since a replay would apply this version's appliers to a ref of an older format, and pushes nothing; it says what
  it took in one line, `took main, 1 review and 83 refs of comments in from the remote of the state repository`,
  the pins named last, and no line where no ref moved, and plans again; it refuses, rewriting nothing, while the
  remote still holds one of the refs it would rewrite at another commit, in the words of how the two stand
  (`migrations.DIFFERS`): this state repository holds commits the remote lacks, which the server of the version that
  wrote them pushes, each holds commits the other lacks, or the remote holds commits that could not be taken in; and
  it keeps the remote's commits under `refs/fetched/`; it builds one
  commit `migrate by coduck` on each ref, a function of the state repository, so that two copies of one state
  make the same commits (author and committer `coduck`, both dates its parent's, its action id made of its parent's
  id, no `Coduck` trailer, and a span taken from the record or the trailers, never from a clone); the one fact it may
  read in a clone is the URL of the remote a base under `refs/remotes/R/` names, `found.url` where R is
  `found.remote`, else the remote R of the record's clone where that clone is on this machine, else none, the base
  then read as a local branch and named in the output for `coduck review set base` to mend; it puts the clone
  of each record into this machine's registry; it writes every ref in one transaction, each on the condition of the
  commit the plan read; and it checks what it wrote. It rewrites nothing of a history and never pushes. Run again,
  it does what is left. Last, unless it refused anything, it brings the pins file in (`pinned`, rule 417), only
  while nothing but the migration wrote the pins, the pins ref absent or each of its commits by `MIGRATOR`, which
  `pins_by_migration` reads in one `git.authored`: where `pins.json` beside the state repository can be read, one
  entry of the log for each pinned project, pinned view and star, in the file's order, each made by `pins.write` as
  a pin of the page is, so a run after one that stopped goes on where it stopped; an item its landing rule refuses is
  named in a line of its own and the rest go on, while a broken log stops them all; a file this version cannot read
  it names in its lines. Once a person wrote the pins, here or on another instance, a run reads no pins file and
  says so where one is there, so an upgrade brings back nothing unpinned since. The file stays as it was, and
  nothing but this step reads it.
- Through format 5 CoDuck was named redline: a review was the ref `refs/redline/<number>`, its commits named the
  version in the trailer `Redline`, and the state folder was `~/.local/state/redline/`. A review still under that
  ref is in an older format; only a migration reads it, and moves it. The old name stands in `migrations.py` (the
  former ref and state folder), in the help of `state migrate` in `cli.py`, in `tests/gitfixtures.py`, in the schemas of
  formats 1 to 5, and where `docs/reference.md` and `deploy/install.md` tell how to move. A test names those files and
  counts the lines in the code.
- Reviews written by older versions are migrated, not read differently. What an older version wrote and the
  current format still allows stays as it is: the states `merged` and `closed`, events without a `role`, edits
  without a `change` field, drafts without a time, the event `project`. A migration adds a commit; it rewrites
  nothing in a thread's log or in the ref's history, and the move into the state repository copies the chain whole,
  so its opening commit, by which the drafts and the page's marks of what was seen are kept, stays. The step to
  format 3 turned the note of a done review into a note. The step to format 6 moved the refs: the commit of each
  review, then one transaction for all the reviews of a repo that creates each ref under the new name and deletes
  the old one. A commit written before it keeps its `Redline` trailer, which nothing reads: no version trailer is
  read back.

## Git

- The batch of a repository (`git.Batch`, rule 426) is given an object's full id, with a path after a colon or none, and
  never a ref's name, which a git of its own reads, so that no reader sees a ref the batch holds an old copy of. It
  answers for the repository as it is: it is ended and started anew when its folder was replaced or a pack it may have
  opened is gone, as after a gc that pruned, since git keeps a pack it opened, while a pack added restarts nothing; a
  request waits on it `git.READ_SECONDS` at most, by `git.CLOCK`, taken as the module loads, and then fails as a git
  that timed out (`Stopped`); and a batch retired by the cap of `git.LIVE` starts no more, its reader asking `git.batch`
  anew. It reads git's answers `missing`, `ambiguous` and `submodule` as no object, the last being what git 2.51 and
  later say of a submodule entry whose commit the repository lacks, and takes any other answer it cannot read for a
  batch that died. A command's batches end when it ends, refused or failed, from `cli.main` and from `atexit`, and the
  server's when it stops; ending them never waits on a stalled one, which is killed after `GRACE`. A new reader of
  objects, trees and blobs reads through `read_objects`, `object_ids` or the readers built on them, and a write writes
  its blobs in one `hash_blobs` and its trees in one `built_tree`, so that a commit costs four starts (rule 427).
  Neither needs the system's temporary folder: the batch keeps no file, its git's words coming through a pipe, and the
  files of a write's blobs stand in a folder of CoDuck's own in the git directory they are written to, removed after,
  also when the write fails.
- Within an operation (`git.operation`, which `cli.main` enters for every command and `server.py` for every request) the
  refs under `git.KNOWN` are listed once and followed by the operation's own writes through `update_ref` and
  `transaction`; a write that fails forgets them, so that a compare and swap reads them again, and so does the write
  lock when it is taken where any CoDuck process wrote since they were listed (`git.forget_written`), which it knows
  with no git from the stat of the log of actions, taken just before the refs were listed (`git.STAMP`,
  `actions.stamp`): every write appends to the log, a holder that moved a ref with no record sets the log's times as it
  releases the lock, and a ref moved by hand fails the compare and swap, which forgets. git and gh run as the user typed
  them forget the refs and the configuration of every repository (`git.forget_all`), since they may have changed any of
  them. A write that must see what another process wrote meanwhile reads its refs with `git.read_anew`, as
  `comments.write` reads main and the comments ref at each try. A command that reads again and again, as `server run`,
  `review wait`, `watch` and the `wait` of issues and projects do, or that reads refs again to check what it wrote, as
  `state migrate` does, is no one operation (`loop` of its row in `cli.COMMANDS`); a new one of those kinds is marked
  so there. A review's
  clone is found when it is first asked for (`review.Found`), so that what needs no code reads no clone.
- Build a state tree with `git.tree_with`, never `write_tree`, which writes every file with one mode and would turn
  a link or a submodule that a hand commit added into a plain file. `tree_with` writes a path at any depth, keeps
  every other entry, and refuses, writing nothing, a folder on the way that is no folder and a path that holds
  anything but a plain file.

## Settings, screen names and addresses

- CoDuck's settings are the git configuration keys `coduck.webuser`, `coduck.cliuser`, `coduck.runseconds`,
  `coduck.runmemory`, `coduck.rundisk` and `coduck.skillpath`, which may repeat and which `coduck upgrade` alone
  reads, with git's `user.name` for the reviewer's name where `coduck.webuser` is not set. They are read in one place,
  `common.settings`: the git configuration of the state repository, with git's own
  layers (its own configuration, the user's, the machine's, and git's environment over all of them), never the
  configuration of a clone or of the folder a command runs in, by the server, the commands and the runs alike. Within
  one operation, a command or one request of the server, git reads that configuration once, so that a change of any
  of its layers reaches the next command and the next request (rule 425). Its one environment variable,
  `CODUCK_STATE_HOME`, and its config file, `config.toml`, are no settings: they say where the state folder is and
  nothing that is written into the data, and are read in one place, `common.state_place`. The remote of the state
  repository is git's own key `remote.origin.url`, in the state repository's own configuration alone.
- Addresses are compared in one place: `issues.origin_key` reads an address of a host as its host and path, without
  regard to case and without the scheme, a user, a password, a port, the query and the fragment of a URL with a
  scheme, the slashes at either end and a closing `.git`, so that an address and what `issues.without_secrets` keeps
  of it compare as one, and a local path as the repository it resolves to, and `issues.one_repository` compares two.
  Finding a review's
  product from its clone's remotes (`issues.products_for`) and refusing a remote that is a product's origin both
  call it, so the two can never disagree. The registry of clones takes precedence over the remotes: where it names a
  product for a clone, the remotes are not read. An origin or a URL that CoDuck copies into a review's record is stored
  without its credentials (`issues.without_secrets`), since the record is pushed; so is the URL a product that
  `coduck clone` makes takes its origin and its title from, and every URL a message of `coduck clone` names, its
  query and its fragment left out with them, where a token can sit.
- The repository the page names for a review's branch (`review.branch_repository`) comes from the record first, its
  `remote.url`, its `origin` and its `found.url`, and only where the record names none of them from the clone's
  configuration, the remote of the branch's upstream whatever branch it tracks there (`review.upstream_remote`, where
  the ready signal's `upstream_of` takes only a branch of the same name) and then its remote `origin`, else the
  clone's folder. That configuration is read once in the operation, so the view of such a review starts at most
  one more git than a review whose record names an address, and it keeps nothing between requests. A URL of the
  clone is given without its credentials; those of the record were stored so.
- The forges whose addresses CoDuck reads and makes, github.com alone, are one table kept twice, each a literal in the
  code, `links.FORGES` and `FORGES` in the page's `core.js`: a host and four templates, of a file, an issue, a pull
  request and the repository a remote names, each variable in braces a whole path segment and `{rest}`, the ref and the
  path, last of the file template. No reader or builder of these addresses names a host of its own, but the integration
  with gh (`gh.py`), which speaks to GitHub alone and holds GitHub's own shapes; the page imports no file and asks no
  route for the table, so that it loads in every browser and no table that cannot be read stops the command or the page.
  `tests/test_forges_more.py` holds the two tables equal, checks every forge with `links.broken` rather than at import,
  and reads the addresses of an invented second forge on both sides alike; change the two tables together. A repository
  named without a host, as in `owner/repo#N` and an issue's pull requests, is on the first forge, `links.default_forge`
  and `defaultForge`. The refusals that name the hosts and the shape are built from the table, and say what they said
  before it only while it has one entry.
- An address of a file on a forge is read in two places, `links.github_file` and `githubFile` in the page's
  `core.js`, by the file templates of the table. Its path is split at its slashes before each segment is decoded, so
  that `%2F` stays inside its segment, and which leading segments are the ref is the clone's to say, the longest ref it
  holds winning. A repository is known only through the remotes of the clones of the registry, read as their
  configuration holds them at each read; nothing caches them, and a remote that is a path of this machine names no
  repository there.
- Every command reads the screen names, and the server and the runs every setting, through `common.settings`,
  never in the clone or the folder they run in; the commands of the state repository that write nothing leave `-n`
  unread. Whether a command reads the screen names at all, and so refuses to run while they are equal, is `names` of
  its row in `cli.COMMANDS`: `docs/reference.md` and `deploy/install.md` name the commands that read none, and
  `tests/test_command_line_more.py` holds both lists and the commands themselves to the rows.

## The server, the network and runs

- The server listens on 127.0.0.1 only. It runs code from a review in one case alone: a run that a person asked for in
  the page, where it starts DuckDB or a Python interpreter on what the page sent. Only for such a run does CoDuck itself
  reach the network, through `uv`, which may fetch a release or the packages of a run specification while the run
  prepares; what the script then does on the network is the script's own business. To say what a block can run on, the
  server asks `uv` which Pythons are installed, offline, and systemd whether it can make a scope: neither runs anything
  of a review. Reading a review runs none of its code and fetches nothing, and neither does any command but the three
  that run git or gh as the user typed them and `coduck gh pr watch`, which runs plain gh to read a pull request,
  whose git and gh reach the network as the user asked; in a partial clone,
  one made with a filter, git itself fetches what the clone lacks when it is read, which is the user's choice of clone
  and not CoDuck's doing. The view of a file that a text links on github.com (`links.linked_view`) reads only the
  objects and the configuration of the clones of the registry, writes nothing, and names a remote by its name: no answer
  or refusal holds a remote's URL or repeats the address (rule 165). Besides a run, CoDuck reaches the network only
  through git: when the server pushes the state repository to its remote and fetches from it, when `coduck state remote
  set URL` or the server tests a new remote, when `coduck state migrate` fetches that remote to compare it with the
  state repository before the step to format 9, and when `coduck state join` fetches the remote it joins and pushes the
  commit that takes its letter. The server pushes the state repository, setting a remote pushes it once as its test, and
  a join pushes that one commit; nothing else pushes.
- A run has the permissions of the user the server runs as and is no sandbox against that user's own files. What
  must hold is narrower: only a program of the kinds rule 72 names can be started (an installed or built DuckDB,
  a released version by its number, the branch's `.venv`, a run specification), every request about runs carries
  the key (`key` in the state folder, readable by the user alone, printed by `coduck server key`), a run stays within
  its limits, and a run can always be stopped, with every process of it.
- The form of a runnable block and of an output block is read by the page alone (`blocks.js`), on the table of cases
  in `tests/outputcases.py`; the server never reads Markdown for it. It returns the fields of an output's header
  and the text, and the page writes the block. Change the form with a case in the table.
- An output stands alone and proves nothing: CoDuck never marks one as stale or as verified, and anyone may write
  one by hand. Do not add a check that ties an output to its code.
- A run is stopped by its process group and its scope, asked first and killed after a grace period. Never wait on
  a process, a pipe or `systemctl` without a bound, and never let the end of a run skip its bookkeeping: a run
  that reads as going for good holds one of the two places.

## Integrations: gh and herdr

- CoDuck needs no program but git. An integration is a command group named after its program, `gh` and `herdr`
  (rule 547), whose program one module named after it runs, `src/coduck/gh.py` and `src/coduck/herdr.py`, and no
  other module, with the standard library and CoDuck's own modules and no dependency: it runs its program
  for the user and reads CoDuck as the page and the command do, so nothing the server, the stored state or any other
  command does depends on whether that program is installed. An integration may have more modules beside that one,
  as the GitHub sync has beside `gh.py`: they take no dependency either, start no program of their own, and reach
  the integration's program through the module named after it alone (rule 580, under "The GitHub sync"), for gh
  through `gh.api`, one request to GitHub's API that `gh api` carries, read from what gh printed whatever gh ends
  with. No module the server imports reaches either, or a module of the GitHub sync (rules 548 and 581,
  `tests/test_seam.py`). A command that runs its program refuses without it, exit 1, after its own usage errors,
  exit 2, and before anything else (rule 549); `gh pr link` and `herdr marks line` run none and need none.
  `gh pr link`, `gh pr watch` and the three commands
  of `herdr marks` read no state repository and no screen name and run with `recovers=False`, so that a status line
  that runs `herdr marks line` at each refresh never takes the lock of the log (rule 550). What the integration with
  herdr keeps lives in `herdr/` of the state folder (`marks.json`, `discussions/FORK.json`, `owners.json`, rule 531),
  of no state repository, backup or migration; the shape of `marks.json`, a non empty list under `sessions` for a
  session with reviews, and the file `discussions/NAME.json` of a session that discusses a thread are a contract with
  the user's status line from 1.7.0 on, which reads them to call `herdr marks line` only where something shows (rule
  537), so they change only as a change of the command does.
- `coduck herdr marks line` runs at every refresh of a status line: it reads `marks.json` and the session's file of
  `discussions/` alone, runs neither git nor herdr, and its row runs no recovery of the log and reads no screen names
  (rule 550), so that it never takes the lock of the log. A round of the marks that cannot read the server's listing,
  no answer and an answer of another shape alike, asks nothing of herdr and leaves `marks.json` as it is (rule 534).
  The label of a review in the line is its short form as the page's `idOf` gives it (`herdr.id_of`): the branch with
  its round for a name by its branch, the id for a name of before 1.5.0.

## The GitHub sync

- The GitHub sync, `coduck gh sync`, is a part of the integration with gh, and its code is eight modules of its own
  beside `gh.py`: `syncconfig.py`, `syncvalues.py`, `syncplan.py`, `syncdb.py`, `syncstores.py`, `syncgithub.py`,
  `syncrun.py` and `synccommands.py`. The documentation, the docstrings and the tests call it the GitHub sync, never
  the sync alone, which is that of a state repository with its remote. `gh.py` stays the one module that runs gh
  (rule 580): the modules of the GitHub sync start no process of their own, look no program up and open no
  connection. Git they run through `git.py`, as every module does, and gh through `gh.api` alone, the one function
  they name of those of `gh.py` that start a program or look one up, so that every request to GitHub is one that
  `gh api` carries with the login the user gave gh. The GitHub sync holds no credential: none of its modules names a
  variable that gh reads a token from, or the header `Authorization`. And they import nothing but the standard
  library and CoDuck's own modules. No module of the server imports a module of the GitHub sync, itself or through
  another, and the server has no route for it (rule 581, `tests/test_seam.py`). `syncconfig.py`, `syncvalues.py` and
  `syncplan.py` are pure, as `model.py` is (rule 582): functions of the values they are given, which run no git and
  read no file, no clock, no setting and no database, so that their tests read tables with no repository, no
  database and no GitHub. What one of them needs of the outside, as the home folder, the time or the merger of a
  text, its caller passes in. Their test holds what a search of their source can tell: of CoDuck's modules each
  imports `common`, `model`, `tasks` and those of the three that stand before it alone; of `common` it names nothing
  that runs git or that reads the clock, the environment or a file, as `settings`, `now` and `state_dir` do; and of
  the standard library it imports no module that reads or writes outside the process, as `os`, `time` and `sqlite3`,
  and it names no `open`. What a path that such a module is given would read, no search tells. Since none of the
  three may import `issues`, `syncvalues.STATES` repeats `issues.ISSUE_STATES`, and `tests/test_seam.py` holds the
  two equal.
- What pairs a local issue with an issue on GitHub stands in the issue's own header, the field `twin`, and so do its
  `assignees` and its `milestone` (rules 585 to 589, under "Products, projects, issues and `main`"). The core reads,
  checks, shows and writes the three with no module of the GitHub sync, and none of them names GitHub: a twin holds
  an address. The modules of the GitHub sync read them through the catalog (`Thing.value`, `Thing.items`) and write
  them through the makers of `issues.py` alone, `set_value_change`, where None empties the twin or the milestone,
  `add_items_change` and `remove_items_change`, each over what it read. An issue whose twin cannot be read is
  unusable, so the GitHub sync never meets a twin in another form than `owner/repo#N`. No command sets the
  milestone of an issue, so where it is written by hand is said once, in `docs/issue.md` under "Twin, assignees
  and milestone": in the file of the issue, in a clone of the state repository, and for a folder of files in the
  header of the file; `docs/sync.md` and `docs/reference.md` point there (rule 846).
- The form of a header is a specification of its own, the Issue File Header Specification, version 1 (rules 590 to
  593), since the files of a user's own that the GitHub sync takes follow it: the page `docs/headers.md`, which
  `coduck docs headers` prints, and two files of data that the package ships under `stored/issuefile/1/`.
  `header.schema.json` is the JSON Schema of the fields of an issue file, which the page shows as the file holds
  it; it is given the fields as one object, a field with one value as a string and a list as an array of strings,
  and a file without a header that reads has none. `cases.json` is `{"format": 1, "cases": [...], "files": [...]}`:
  a case is `{name, text, header}`, the header what a reader gives of the text (`present`, `unclosed`, `crlf`,
  `ok`, `fields`, `problems`), with the fields as read also where the header has an error, and a file is
  `{name, base64, why}`, bytes that are no text with the words of `tasks.why_no_text`. The cases stand there alone:
  `tests/statecases.py` reads `HEADERS` from the file, so a change of a reader comes with a case in `cases.json`,
  and a change of what a header is changes the page, the cases and both readers together. No file of `src/` holds
  two hyphens in a row, so every second hyphen of a run in that file is written as its JSON escape. CoDuck itself
  reads neither file: the tests do, and so may another program.
- The watch of a sync of a project hears that an issue was put onto the board or taken off it from `coduck watch`,
  which prints a line for each commit on `main` that changed a project's file (rules 595 and 596): `kind` is
  `project` and `event` is `file`, with the keys of an issue's `file` line, `action` among them, and the project's
  `state`, `product` and `labels` as its file holds them when the line is printed, also for an older change that
  `-s` prints, null where the file is gone or cannot be read (`watch.project_fields`). `-k project` selects these
  lines, `-p` and `-l` hold for them, judged on the project as it is then too, `-i` keeps the lines of the project
  it names, a project being in itself, and the changes made under the caller's name are left out, so that what the
  GitHub sync writes under its own name starts nothing. `watch.KINDS` holds `project`, and `watch.Filters`,
  `watch.tips`, `watch.changes`, `watch.lines` and `watch.run` keep their signatures, since the watch of the GitHub
  sync may drive them itself.
- The comments that the GitHub sync mirrors are the mirrored thread of an issue, kept by the core in format 3 of
  the comments ref (rules 600 to 612, under "Comments on issues and projects"): the mark of the thread, the id of
  each message, the address of its comment that a message holds, and the edit event are the core's, and the GitHub
  sync reaches them through `comments.view`, with `comments.summary` to know which issues have comments at all, and
  through the actions `receive` and `edit` of `comments.act` alone, all in the store of CoDuck
  (`CoduckStore.threads`, `receive`, `posted`, `edited`). The address a message holds is the truth of the pairing:
  a message without one has not been posted, and no database of the GitHub sync decides which comment a message is.
- A sync config is plain data: the TOML of its file as `syncconfig.parsed` reads it, which `syncconfig.checked`
  checks with no repository, no database and no GitHub and reads into a `Config` (rules 620 to 625). The command
  validates nothing with a schema, so the first of those checks, `syncconfig.shaped`, is the schema
  `stored/syncconfig/1/syncconfig.schema.json` written by hand: the two take and refuse the same sync configs, and a
  refusal names the key of the first error that jsonschema finds, which `tests/oracle/test_gh_sync_config.py` holds
  for every case of `tests/syncconfigcases.py`. Change the schema, the checks and the table together. A pattern of
  the schema is read as JSON Schema reads it, the whole string, so a repository with a line ending after it fits
  none, where Python's own reading of the pattern's end lets it pass. Beyond the schema, a sync config is refused
  where a value stands in two rows of one side of an attribute value mapping, a label and an assignee in any case,
  so that two rows that name `bug` and `Bug` on one side name one value twice and the refusal names both
  spellings, while a milestone and a state are compared as written and one row may name a label in two cases
  (rules 810 and 811), where for CoDuck a local value of a state row is none of the seven states, where a path of
  a sync config for files starts with neither a slash nor
  `~/`, where `create_in` holds no `{number}`, the number of the issue on GitHub, without which two issues can get
  one path, since the words of a title can be empty and two titles can give the same words (`{slug}` it may leave
  out), where a path that `create_in` makes is not matched by `glob` or lies in `archive`, where `fields` names
  `comments` for files, and where `fields`, a filter or a mapping names a sync attribute outside
  `syncconfig.BUILT`, the sync attributes this version syncs; `BUILT` is read from the module at each check, and a
  sync attribute enters it with the change that builds it. A registered sync config is read wherever a command
  runs, so a path from the folder a command runs in would name another local issue store there under one key of
  `syncconfig.store_key`, and is refused. Beyond its start a path is compared as written, without a slash written
  twice, a slash at its end and a folder written as one dot: a folder written as two dots and a link stay what the
  text says, since only the file system tells what they name. `create_in` makes a path for every issue, so its
  check (rule 623) makes one of each number of `syncconfig.NUMBERS`, of one digit and of several, with each of the
  words of `syncconfig.SLUGS`, the three forms in which `issues.words` gives the words of a title: letters, nothing
  and digits alone, which the test holds; each must match `glob` and lie outside `archive`. `syncconfig.STATE_ROWS`
  is the built-in table of states, held there because `syncconfig.py` stands before `syncvalues.py` in the order of
  the modules, and `syncvalues.BUILT_IN` is the same table, which the test holds. A registered sync config never
  changes (rule 627): it is known by its name and by `syncconfig.digest`, the SHA-256 of the bytes of its file, so
  what keeps a registered sync config keeps those bytes and reads no others under that name. Two sync configs of
  one local issue store, which `syncconfig.store_key` names, map no value of a sync attribute differently (rule
  626): `syncconfig.clash` gives the first value they do, by what a sync run writes to the other side for it under
  each. A label and an assignee are one value there in every case, and the two sync configs map it alike where what
  they write for it differs in case alone, which a sync run writes nowhere; a milestone and a state are compared as
  written (rules 810 and 811). It compares the rows and the built-in table of states alone: the login that the
  reviewer's name stands for in CoDuck, `username` or the login that gh runs as, is no row, and gh's login is known
  to the caller of `clash` alone, so `clash` does not compare it. The page `docs/sync.md` shows one whole sync
  config with each of the three filters written out (rule 845), which is `THREE_FILTERS` of
  `tests/syncconfigcases.py` byte for byte, a sync config the table holds as taken: change the two together.
- One sync attribute of one pair is merged by `syncvalues.merge`, a function of its own values alone (rules 643 to
  653): the local value, the value on GitHub and the sync base. The base keeps both halves (`Base`), the value each
  side held when the two were last equal, and each side is compared with its own half, so nothing is ever translated
  back: where several local values map to one value on GitHub, as `todo` and `paused` to Todo, the base says which
  of them the local issue held, a change among them writes nothing and moves the local half alone, and a write takes
  the first value of its row. Which values mean the same is said in one place, the `ValueMap` that
  `syncvalues.value_map` makes of the rows of the sync config (rules 635 to 642): those rows come before the built-in
  rows, each built-in row without the values a row of the sync config names, and the same string on both sides
  counts as a built-in row for each label, assignee and milestone. A value left with no counterpart takes no part in
  the merge: it is never written to the other side, never removed from its own, also not by a value written over
  it, and it is named once, in `Merged.unmapped`, by the merge that takes it into the base. Only the half of its own
  side takes it. The half of the other side stays, so what that side changed while the value stands, which was written
  nowhere, is no part of the base and stays a change: once the value with no counterpart goes it is equal to what
  comes after it or a conflict with it, and nothing is written over it without the user's choice. A pair with no base
  has no half to keep, and its base takes both values. On GitHub a state is the id of an issue status, which a row is
  bound to by the id its name had when the list of the repository was first read, or one of the words of
  `syncvalues.PLAIN`, open or closed with a reason, where the repository or the issue has no issue status, a
  repository whose list holds none among them; a state is written as an id wherever the repository has issue statuses,
  and never as a duplicate. A value is compared, kept as the base and written in one form, `syncvalues.form`: a text
  with its line endings made equal and no blank lines at its two ends, the blanks at the end of a line kept, and a
  title with each run of blanks made one, a blank being a space or a tab and no other white space. The outcome of a
  `Merged` says which sides are written, since a value written can be None, a milestone taken away: `push`, `pull`,
  and `merged` for both, whatever was merged. Of the merges that write nothing, `both`, `moved` and `equal` say that
  both halves of the base move, one or none, and `equal` is also the merge of a change that waits behind a value with
  no counterpart. `Merged.merged_text` is the merge by lines and nothing else, so a text was merged by lines and
  written exactly where an outcome that writes has it. A conflict and a merged text that waits write nothing and leave
  the base as it is until the user's choice (`Taken`) settles them, and a choice is read only where the merge would
  leave such an open item; labels and assignees merge as sets, one value at a time, and never conflict in a pair that
  has a base. The module runs no git: a text is merged by lines through the `Merger` passed in, asked only where both
  sides changed the text of a pair that has a base.
- GitHub knows a label and a login without regard to the case of their letters, so the names of labels and the
  logins of assignees are compared that way, by `str.casefold`, in one place, `syncconfig.folded`, and every other
  value as it is written, a milestone and a state among them, since nothing is known of how GitHub compares the
  title of a milestone (rules 810 and 811). `syncconfig.CASELESS` names what is compared so: `labels`, `assignees`
  and the `author` of a filter, a login too. The function stands in the first of the three pure modules, so the
  checks of a sync config, the attribute value mappings, the merge and the filters all call it, and no other
  function of the three changes the case of a letter, which the test holds: a change of how a name is compared is
  made there alone. A local label and a label on GitHub that differ in case alone are the
  same label, and so are an assignee and a login, the reviewer's name among them. A `ValueMap` of `labels` or of
  `assignees` counts them as the same, a row holds for every spelling of the values it names, and a value that no
  row names is written to the other side in the spelling it has. The merge of a set writes nothing for a
  difference of case alone: a side added a name where its half of the sync base holds that name in no case and
  removed one where it holds the name in no case itself, each side keeps its own spelling, which the half of its
  side takes, and what one side removes is removed on the other in the spelling it has there. So the label that
  GitHub attached in its own spelling after a write is no change made on GitHub. Two local labels that differ in
  case alone are one label for GitHub: it is written there once, in the spelling that sorts first, taking one of
  them away locally removes nothing while the other stands, and removing the label on GitHub takes both away. The
  local side holds each spelling it is given, so nothing is made one there. A merge given no map for labels or
  assignees compares them so all the same, by the map of no rows, as for a twin in a repository of which the World
  holds no attribute value mapping. An answer of GitHub to a write is
  compared with what was sent by `syncvalues.as_sent` (rule 812): each in its form, labels and assignees as the
  same names without regard to case, every other value as it is written. A sync run compares an answer with what
  it sent through that function alone, so that the label GitHub attached in its own spelling fails no step: in
  `Run.write`, which then keeps the twin in the spelling of GitHub, and in `syncrun.holds`, by which the next sync
  run finds the write of labels or assignees that an earlier one left open made. What a local issue store reads
  back is compared in its form, as written.
- The plan of a sync run is a function of its World alone (`syncplan.plan`, rules 655 to 669): the local issues of
  one local issue store, the issues on GitHub that a look read, the pairs of that store in the pairs cache, the
  attribute value mappings of each repository, the choices of the user, the failures that stay and what the open
  steps of other sync configs name. It reads nothing and writes nothing, so that `plan` shows what `run` would do,
  and the sync run that builds the World takes the steps in the order the plan gives them (rule 668): the edits of
  the pairs cache, the creates on GitHub, the creates of local issues, then each pair by itself, then the project
  of a project sync, then the comments. The twin fields are the truth (rule 657): a local issue and an issue on
  GitHub are a pair exactly when the field of the local issue names the issue on GitHub, which `syncplan.read_pairs`
  reads by the seven rows of the design, the first that fits holding, as the table of `tests/syncpaircases.py`
  gives them. The pairs cache makes no pair and keeps none that no field names, but for a file that is there, is no
  issue file and has no twin field that can be read; it adds the sync base and where each local issue was, by which
  a renamed file keeps its pair. A sync run plans for its own local issue store alone (rule 655). Local issues
  that name one twin are in no set, with that twin (rule 656). A twin is one issue on GitHub, so it is named twice
  also where one field names it by the address it had and another by the one it moved to, which the reading of a
  World knows (`syncplan.read_world`), and where a field names the twin of a pair that the pairs cache keeps for a
  file that is no issue file. Nothing of the pairs cache changes for a pair that holds such a twin with a local
  issue that names it or that is not there; every other pair that no field names is dropped, also where it holds
  that twin or one of those local issues. So the edits and the creates of a plan never leave a local issue or a
  twin in two pairs, which `tests/oracle/test_gh_sync_pairs.py` holds for every case of the table. An issue gets a
  counterpart only while it has none (rule 662), a pair is merged where one of its two issues is in a sync set
  (rule 663), and a pair without a sync base writes nothing where its issues differ (rule 661). An issue on GitHub
  is in the sync set by the address it has now and by the attribute value mappings of the repository it is in: the
  filter of both sides passes it where it holds a value that the mapping counts as the same as a local value the
  filter names (rule 667), while the GitHub filter is compared with the values an issue read on GitHub holds.
  Every filter, that of both sides, the local one and the one of GitHub, names a label and a login, of an assignee
  or of the author of an issue, without regard to case, as the merge compares them and through the same
  `syncconfig.folded` (rules 810 and 811): a local issue labelled `bug` and its twin labelled `Bug` pass the same
  filter, so the two issues of a pair never fall into different sets over the case of a letter, also where the
  World holds no attribute value mapping of the twin's repository. A state, a milestone and a project a filter
  names as they are written. A
  plan knows no issue status by its name, so the sync run that builds the World gives the `state` of that filter
  in those values, the ids of issue statuses or the words of `syncvalues.PLAIN`, and a filter that still held the
  names would pass no issue. The local keys and the addresses have one order, a run of digits read as its number
  and two keys that tie by it taken by their text, so that a plan never follows the order in which its World holds
  its issues. A step of a create holds where it creates and no values, which the sync run takes from the side it
  reads just before it creates. Each kind of step is a part of its own that `plan` calls, as `membership_steps`
  and `comment_steps` are, and the words `conflict`, `waits` and `merged` stand in the sync log alone: a plan
  holds the first two as open items, and what moves a sync base without a write is no step either, which
  `syncplan.merges` gives, so the sync run takes those sync bases from it.
- What the GitHub sync keeps on a machine lives in `gh-sync/` of the state folder (`syncdb.home`), the machine's as
  the folders of runs are and of no state repository, whichever is current and whether there is one (rule 675): one
  SQLite database, `sync.db`, for every sync config and every local issue store, which `syncdb.Db` alone opens, and
  beside it the sync configs as registered, `configs/NAME.toml`, the lock of a sync run, `lock`, and the folder of
  open items, `open/NAME/`. `syncdb.py` runs no program, reads no state repository and loads no module that reads one,
  so that a user who syncs files needs neither a state repository nor git for it. No backup, upgrade or migration
  takes or touches that folder (rule 676): `coduck state backup`, the backup that `coduck upgrade` takes, which is the
  same function, and `deploy/backup.sh` copy named files of the folder of a state repository alone, and nothing backs
  the database up. Losing it is accepted and costs the sync log, the sync bases, the choices not written yet with the
  time up to which each sync config read GitHub, and the pair of a file whose twin field cannot be read;
  `deploy/install.md` says so. The database has a format, its `user_version`, `syncdb.FORMAT`, 1 today: opening it
  brings an older one to this format step by step in one transaction (`syncdb.STEPS`), with no command of the user's,
  and refuses a newer one, which it leaves as it is. A change to what the database holds is a new step and a new
  format, never a change of a step that was released, and a new format of a sync config brings the registered ones
  along as such a step does, since nothing else migrates what the GitHub sync keeps. Whoever makes or raises the
  database holds an `fcntl` lock on its folder meanwhile, since SQLite fails the change to a write ahead log at once
  where two processes make it; a database that stands takes no lock. It keeps a write ahead log, so that a writer
  never keeps a reader out. The sync log, its table `log`, only grows (rule 677): triggers refuse every UPDATE and
  DELETE on it and every INSERT that would take the place of an entry, as an INSERT OR REPLACE, for which SQLite
  fires no trigger of a DELETE, for any connection; a step is the entries that share its `step_id`, the largest so far
  plus one; `begin` writes the first entry and `note` each next one, which repeats what the last one held but for what
  it is given, a value after of None among it, which is a value, as where no milestone is left; an entry says of its
  step one of `syncdb.RESULTS`, and any other word is refused; and what became of a step is read from its last entry
  alone, a step being open while that says neither `done` nor `failed`, whatever an earlier entry says. Since no entry
  ever leaves the log, it holds no text: `begin` and `note` keep a value of the sync
  attribute `text` as the number of its lines and its digest, as `syncvalues.described` gives them. Writes of several
  tables that must hold together, as the entry that says a step is done and the pair it leaves, are made inside one
  `Db.transaction()`, of which every writing method called inside is a part. One sync run goes at a time on a machine
  (rule 678), through `syncdb.lock`, an `fcntl` lock on `lock`, which holds nothing and which the thread that holds it
  takes again; a command that only reads takes no lock and reads what was committed, also while a sync run has a
  transaction open. The issue statuses of each repository are kept as they were last listed, with id, number, name and
  category (rule 679), and a sync config stays bound, in `config_statuses`, to the id that the name of a status had
  when it was first read: at registration for the repository it names, and through `bind` for another one when a sync
  run first meets it, which never replaces a binding that exists. A registered sync config never changes (rule 627):
  `register` refuses a name that exists, retired or not, and one that differs from a registered name only in the case
  or the form of its letters (`syncdb.folded`), on every machine alike, since a file system that ignores those, as
  that of macOS, would keep the two in one file; it writes the file before the row, inside the row's transaction, so
  that a stop leaves no row without its file, and `config` refuses a sync config whose file is gone or no longer has
  the digest it was registered with.
- Every request of the GitHub sync is one call of `gh.api` (rule 685): `gh api` with its option `-i`, the method,
  each header and the body as JSON on standard input, run as the user's own gh with the user's environment and
  stopped with its group after `API_SECONDS`. It answers what GitHub answered, the status of the status line, the
  headers and the body, whatever gh ends with, since gh ends with 1 for an answer of 304 and for one of 400 or more
  and prints the answer all the same; only a gh that could not run, ran out of its time or printed no status line
  got no answer (`Unreached`), but for one that ended with 4, which has no login (`NoLogin`, rule 827).
  `syncgithub.GitHub` builds every request and reads every answer, and sends nothing
  but the requests its methods name (rule 697). None deletes an issue, a comment or an item of a GitHub Project,
  the only removals being those of a label and of assignees of an issue, and none transfers an issue (rules 686 and
  687). Labels and assignees go as additions and removals and never in an update (rule 695). A create names no
  issue status and no state, and an issue status is written by its node id in a request of its own, which
  `set_status` sends only for one that the issue statuses it read or was given with `known` name: one of the
  category duplicate, and one that no list names, whose category it cannot tell, are refused before they are sent
  (rule 696). That list of requests is kept twice, built in `syncgithub.py` and answered in `tests/ghapi.py`,
  which answers anything else 400 and notes it as unknown, and notes as well a start of `gh api` whose arguments
  it does not take and a request it fails on, which the side of GitHub would read as a failure that goes away;
  after every test, each request that came to a stand-in for GitHub must be one the GitHub sync may send, and
  none of those two (`ghfixtures.checked`). Change the two together, and give a new request its place in both.
  The stand-in knows a label and a login without regard to case, as GitHub does (rule 814): a label added to an
  issue, in an add or a create, in another case than the repository has it in is the repository's label, one
  that the repository has in no case is created with the spelling given, a label is taken off an issue by its
  name in any case, and a login is assigned, taken away and listed in any case and answered as its
  account spells it. Of these the trial on GitHub saw two: an add of `Kind-Docs` attached the repository's
  `kind-docs`, and a read of the label by the name `Kind-Docs` answered `kind-docs`. That a label is taken off an
  issue by its name in another case follows from that read and was not seen; the GitHub sync does not rest on it,
  since the merge removes a label in the spelling that GitHub holds. Of a login in another case two things were
  seen on GitHub since (rule 841): an add of assignees with a login in capitals assigned the account, and the
  question whether the login in capitals can be assigned, `GET repos/OWNER/NAME/assignees/LOGIN`, answered 404
  where the login as its account spells it answered 204. So the
  stand-in answers that one question exactly in case, and gives the list of the logins that can be assigned,
  `GET repos/OWNER/NAME/assignees`, each as its account spells it, by pages. What a test makes or changes there
  as a colleague would goes by the same rule, so the stand-in never holds a label in two cases.
- A request that fails is `Passing` where the failure goes away by itself, a gh that got no answer, a status of
  500 or more, 429, and a 403 or an error of GraphQL that names a rate limit, and a `Refusal` with the status and
  GitHub's words for any other. An answer that a method reads is neither: the 304 of a tag (`changed`, `issue`),
  the 301, 403, 404 and 410 of a read by number, which `issue` answers as `moved`, `unreadable` and `gone` (rules
  688 to 690), and the 404 of a login that cannot be assigned. A transfer shows as a 301 or, since gh follows
  GitHub, as an issue of another repository than the one asked for; two addresses that differ in case alone are
  one issue, since GitHub reads an owner and a repository without regard to case. A write whose answer is the
  issue at another place wrote nothing and is a `Refusal` of 301, as GitHub's own 301 for a write is; whether gh
  follows that answer for a write as it does for a read was never seen. A pull request, which GitHub answers
  where an issue is asked for by its number, is `unreadable`: the GitHub sync reads and writes none. The state of
  an issue on GitHub is the node id
  of its issue status, which GitHub's GraphQL API names, while the answer for an issue names it by a number of
  GitHub's REST API and by its name: `GitHub` keeps the issue statuses of each repository, which `known` seeds,
  reads them with one request the first time an issue names one and once more for each one the list lacks, and
  gives what it read anew with `listed` (rule 679). GitHub's GraphQL type of an issue status has no number, its
  field `databaseId` being one that GitHub refuses a query for as a whole, so the request asks for none, a
  `Status` that was read holds none, and the issue status of an issue is found in the list by its name, the one
  thing the two answers share (rule 813). A rename breaks no row of an attribute value mapping, since the list
  that lacks the new name is read again and the node id stays; until it is read again, a new issue status that
  took the name of a renamed one is taken for that one. The stand-in refuses a query that names the field as
  GitHub does. An issue without an issue status has a word of `syncvalues.PLAIN`. `paced` wraps the call so that
  the request after a write starts no sooner than the pause, a query of GraphQL being no write (rule 694);
  `syncgithub.py` stands before `syncrun.py` in the order, so the pause comes as a function and no constant is
  imported.
- A list on GitHub is read page by page, and the address of each page after the first is GitHub's to give
  (`GitHub.answers`, `next_page`, rule 691). The first request of a list carries its query and names no page, and
  each one after it carries the query of the address that the `Link` header of the answer before it marks
  `rel="next"`, as GitHub wrote it, with the path of the first request, since the address names the repository by
  its number. `syncgithub.py` counts no pages and builds no cursor, so only that address moves a read on: an answer
  whose next address holds a query already sent in the same read of the list, as a cursor that does not move, is
  a `Refusal`, where it would otherwise be asked for without end. That holds for every list it reads: the issues
  that changed, the issues a login created, the milestones, the logins that can be assigned and the comments of an
  issue. GitHub names the next page of the list of a repository's issues by a cursor, `after`, and writes a page
  number beside it that it counts on from the request: `page=2` in the first answer, the number after the
  request's in an answer to a request that named one, and none in an answer to a request with a cursor alone.
  After the next page such an answer names the page before, under `before`, and the answer for the last page
  names that one alone. A cursor gives the same page whatever page number stands beside it, and a page number
  with no cursor deep into a long list is answered 422, `Pagination with the page parameter is not supported for
  large datasets, please use cursor based pagination (after/before)`. All of that was seen on a repository of
  26,000 issues and pull requests, where page 250 was refused so, one cursor gave its page with `page=250`
  beside it, with `page=3` and with no page number alike, and `answers` read the whole list in 265 requests, each
  issue and pull request once. A cursor of GitHub holds the update time and the id of an issue, for `after` those of the last issue of
  the page before, so the page after it holds what comes after that issue when the request comes; that follows
  from what the cursor holds and was not seen on a list that changed between two requests. The stand-in pages
  that list in this way, for the issues that changed and for those a login created, with cursors that hold the
  time the list is sorted by and the number of an issue, and answers every page number above 1 that comes with no
  cursor with that 422, whatever the length of the list; its other lists name the next page by its number, and
  how GitHub names theirs was not seen. It takes a request for a list only as the GitHub sync sends one:
  with no page number, or with what an answer named as the next page, a number above 1 and, for the list of
  issues, a cursor.
- The list of the issues that changed comes oldest change first, so a change puts its issue at the end of the
  list, and `changed` holds the two things that follow from that (rules 691 and 692), for the whole list and for
  one that is asked with a selection alike (rule 850). A first page that is full
  stays as it is whatever changes after it, and its tag would be answered 304 for a list that changed: a `Listing`
  names a tag only where its first page held fewer issues than a page takes, and the look after a longer list
  sends none and reads every page. And an issue of a page already read that changes before the last page is read
  goes to the end of the list, after the cursor of every page read, and so comes twice: the list is then read
  again from its first page with no tag, `READS` times at most, after which the look is `Passing`. A cursor
  keeps its place by the issue it holds, so a change, a deletion or a transfer between two pages puts no other
  issue out of reach, as it did under a page number, where it moved the first issue of the next page into a page
  that was not read again. The time a look read up to is one minute before the newest change
  that it listed (rule 693), kept for what its lists were asked with (rule 851). Where a look read several lists,
  which it reads one after another, the seconds that reading them all took, rounded up, come off that time too
  (`looked`): the newest change of a later list can be later than the moment an earlier list was read, and an
  issue that entered that earlier list in between is in no list of the look.
- The cost of a look of a product sync follows its sync set, never the size of the repository or how much changes
  in it (rules 850 to 853). Every look, the first and every later one, asks the list of the repository's issues
  with what the sync config can select (rule 850): `syncrun.selections` builds a `syncgithub.Selection` for each
  list from the GitHub filter and the filter of both sides, in the parameters that GitHub's list takes, `labels`,
  `milestone`, `assignee`, `creator` and `state`, and `changed` sends it beside the time, which is the later of the
  time the sync config read up to and the start of the day `since` of the sync config (`sent_since`). The one law:
  together the lists never lack an issue that changed since that time and that `syncplan.selected_on_github`
  passes. The plan applies the filters itself, as before, so a selection may pass more than the filters and never
  less, and a field that cannot keep the law is not sent: the labels of the filter of both sides where a local
  name has no single counterpart on GitHub (`syncvalues.ValueMap.githubs_of`, which names exactly the values that
  `same` counts as the same, `syncrun.counterparts`), a choice of labels with a name that holds a comma, and a
  state while the sync holds no issue statuses of the repository or cannot tell from their categories whether
  the issues that pass are open (`openness`). The selection is built from the attribute value mappings as the
  sync config has them before GitHub is asked what it can take (`asked_of`): those that a plan is made with
  (`Checks.fitted`) mean the same, since a value that GitHub cannot take keeps its row. A look asks for no issue
  statuses to build it, and reads the milestones of the repository only where a filter names one.
  At most one field is split into several lists (rule 851): the first of labels, milestone, assignees and author
  that names several values, and `SPLIT` of them at most; any other that names several is not sent, a field that
  passes no issue, as a milestone the repository lacks, gives no list at all, and a sync config that can send
  nothing asks for the whole list (`syncgithub.WHOLE`), as every look did before. The lists of a look are united,
  an issue once, and the tag of rule 692 is sent and kept only where the look reads one list. The time a sync
  config read up to holds for what its lists were asked with, so the database keeps it under the repository with
  those parameters after it, and under the repository alone for the whole list (`source_of`): a selection that
  became another, as with another login for the reviewer's name, a milestone the repository has since, or the
  sync config that takes the place of one with other filters, starts from no time and reads everything it asks
  for, and `syncrun.kept` hands over to a sync config that replaces another each time of the repository under the
  source it was kept under.
  A list that is asked with more than a time lacks an issue that passes it no more, as a twin that lost its
  label or was closed (rule 852). So such a look asks GitHub for the update time of every issue of the repository
  that the database holds and that its lists lack, by their node ids, `syncgithub.NODES` in one query of GraphQL
  (`GitHub.update_times`), which GitHub counts as one point whatever the number of ids, and reads by its number
  each one whose update time is another than the database holds, that resolves to nothing, or that is in another
  repository now, as the look reads a twin: with the tag of its last read, and with what that read does for an
  issue that moved, was deleted or cannot be read. An id that GitHub cannot resolve comes as null with an error of
  the type NOT_FOUND beside the data of the others, for which gh ends with 1 and prints the answer; `update_times`
  takes that one error and no other. A twin that a local issue of the sync set names and that neither the
  database nor a list holds is read by its number, as before. A look that reads the whole list sends no such
  query. The database holds every issue that a list of any sync config of the repository held, so where a sync
  config without a filter read a whole repository, a sync config with a filter of the same repository asks for
  the update times of all of them, a request for each hundred.
  `setup` reads no list of issues for what it shows of a repository (rule 853): the number of its issues is the
  `total_count` of one search that asks for one entry (`GitHub.count`), and its labels are those of the first page
  of their list (`GitHub.labels`), of which it shows `synccommands.SHOWN` and says how many more there are, with no
  count of their use. The number of issues in the sync set that it prints after the filters is counted on the lists
  that a look of the answers so far reads (`Setup.passing_on_github`, through `syncrun.selections`), and the plan
  before its last question goes through `looked`. The stand-in for GitHub applies the parameters of the list as
  GitHub does, answers the search and the list of labels, and answers the query for update times as GitHub was
  seen to; a list with a parameter that the GitHub sync does not send is unknown to it, as before.
- A sync run reads and writes local issues through a local issue store alone (`syncstores.py`, rules 705 to 712). The
  store of CoDuck works while the state repository it was given is the current one, and changes `main` only through
  the makers of `issues.py`, those of `issue new`, `set`, `text`, `add` and `remove`, and for the board of a
  project sync those of `project add` and `project remove`, as `gh-sync` (`syncstores.WRITER`) on the agent's side. Each
  change is made inside the write of `state.write_many`, under the
  write lock, over the value the issue holds then, and is skipped (`Skipped`) where that is another value than the
  sync read, both in their one form; a text that is another by then goes to its maker over the text the sync read, so
  that CoDuck merges the two by lines and the write is skipped only where they clash. A text that opens with a heading
  of level one of its own goes below the title, as a file takes it: the store passes `headed` to the makers of
  `issue text` and `issue new`, which lets such a text stand below a title the file holds or is given, and which their
  entries keep where it is set, so that a replay makes the same commit; the commands and the routes never pass it and
  refuse such a text as before (rule 92). Any other refusal of a maker stays the refusal it is, as that of a text with
  such a heading for an issue whose file has no title line (`issues.Unfit`). A write of the value an issue holds
  already, in its one form, changes nothing in either store, however its file writes that value. A new issue takes its
  assignees, its milestone and its twin as `fields` of `create_issue_change`, written in the same commit, and its
  entry keeps them, so that a replay makes the same commit; an entry without `fields` is made as before. The store of
  files reads every header with `tasks.parse_header` alone, and its `state`, `milestone` and `twin` as the catalog
  reads a field of one value (`issues.held`, rule 93): a list of one item on its own line gives that item, and an
  empty value, in quotes too, is none, so that both stores read one header alike, the twin of both through
  `syncstores.twin_in`. It then checks by hand what the schema of the header of an issue file says
  (`stored/issuefile/1/header.schema.json`) of the fields so read, a list with no items counting as a field that is
  not there and a list where one value goes (`issues.several`) staying an error, and the state against the words the
  sync knows; a file that does not fit is given with what is wrong and no sync attributes, and is never written. It
  writes a field with `tasks.with_field`, a title and a text with the writers of `issues.py`, and a file whole, by a
  new file beside it, made with the permissions of the old one so that it is at no moment open to more than that file,
  and a rename, only while the bytes it read and the time the file was modified then still hold, which it looks at
  before it writes the new file and once more after; and it skips a write made over another value than the file holds,
  which is what stops a write once a later read took up the bytes a user saved. It makes a new file only at a path
  that is free. Both stores give a text in one form (rule 710): everything below the line of the title, or below the
  header where there is no heading of level one, without the blank lines at its two ends and with its line ends made
  equal, the blanks at the end of a line kept; and a title with each run of blanks made one and none at its ends, the
  space and the tab alone being blanks: each value a store gives, compares or merges is in the form that
  `syncvalues.form` makes (rule 651), which the stores call and repeat nowhere, as they take their keys from
  `syncconfig.store_key`. `git.merge_texts` merges such texts by lines in a folder of the system's temporary folder
  and reads no repository.
- A sync config is registered by `syncrun.register` alone (rules 715 to 721), which `coduck gh sync new` runs. Its
  checks are `syncrun.registration`, which writes nothing anywhere, so that whatever registers a sync config runs
  the same checks first: it makes every check that asks GitHub nothing before its first request and sends requests
  that read alone (the login, the GitHub Projects it names, the repository, its issue statuses). The login gh runs as
  is the first of them, since in a sync config for CoDuck that names no `username` the reviewer's name stands for
  it: two sync configs of one state repository that both sync assignees are refused where that name stands for
  another login in each (`syncrun.reviewer_clash`, rule 780), as two that map any other value differently are (rule
  626), since they share the issues and their pairs. `register` changes the database only once every check held and
  a public repository was agreed to, in one transaction, so that a refused registration leaves nothing registered
  and a registration writes nothing to either side. It creates no product, no project, no repository and no GitHub
  Project. It registers a sync config for CoDuck under the state repository that is current then, read
  after the recovery of its log of actions, which no row of `coduck gh sync` runs as it starts (`recovers=False`),
  and a sync config for files without reading or writing a state repository, its screen names among them (rule
  720), so that a machine with no state repository, or with a `current` that names none, syncs files. The name of
  a sync config is the name of its file in `configs/`, so `register` holds it to the form of the name of a state
  repository, `common.REPOSITORY_NAME`, before anything else. A command that plans or makes a sync run takes its
  sync config from `syncrun.active`, which refuses a name that is not registered and a sync config that is retired
  (rule 724), the retired one before its file is read; retiring keeps the pairs and the sync log. After the line
  of the registration `register` prints the plan of a first sync run, which reads what the registration never
  asks for, the list of the repository's issues: a plan that cannot be made then is one line that says so, and the
  command ends with 0 all the same, since an exit status of 1 says that nothing was registered.
- `gh sync list` and `gh sync show` only read: they run no gh and take no lock, so that they work while a sync run
  goes (rule 725). A sync config whose file in `configs/` is gone or no longer has its digest is a problem of that
  sync config alone, as a file of the state repository that CoDuck cannot read is: `list` names it with what is
  wrong and goes on with the rest, and `show`, which reads the bytes of the file once, holds them to the digest and
  prints those bytes, refuses that one. `list` with ISSUE names the sets of each sync config that hold the issue
  (`syncrun.holding`, rule 722), and sends no request: it builds the World of each sync config from its local
  issue store as it is, the pairs cache, and what the database holds of GitHub since a sync run last read it, with
  the attribute value mappings of each repository and the state of the GitHub filter in the values an issue holds,
  and reads the sets from `syncplan.sets`, so that it names what a sync run would work out from the same reads. A
  sync config for which no sync run is made, a retired one and one whose file cannot be read, has no sets. A sync
  config for CoDuck is asked only where it belongs to the current state repository, after the screen names were
  read and the log of actions recovered; where none does, the command reads no state repository and no name, so a
  machine that syncs files alone runs it. `gh sync new` and `gh sync retire` write the database, each in one
  transaction that waits `syncdb.TIMEOUT` seconds for the transaction of another process: a command turns a
  database that stayed busy into a refusal (`synccommands.writing`), with nothing written, and every command of
  `coduck gh sync` but `run`, `status` and `watch` ends with 0, 1 or 2 (rule 726).
- One sync run goes at a time on a machine (`syncrun.run`, rules 730 to 738): it holds `syncdb.lock` for as long as
  it goes, and `plan_of`, which `coduck gh sync plan` and `coduck gh sync new` call, takes none. A sync run writes
  nothing before the user agreed, but for finishing the open steps of an earlier sync run of its sync config, which
  that sync run was agreed to: a look at both sides (`looked`) keeps nothing, not what it read of GitHub, not the
  time it read up to, and it binds no issue status; only `Run.keep` does, after the agreement, or where the plan
  holds no step of `syncplan.WRITES`, which needs none. So `plan_of` writes nothing anywhere, the database of the
  GitHub sync among it. The World of a look holds the sync config with the state of its GitHub filter in the values
  an issue read on GitHub holds (`syncrun.as_github_holds`, rule 667): the id that a status name was bound to, and
  for a name that is bound to none the id it has in the list of the repository, since only the names of the rows of
  states and of the built-in table are bound, and a filter can name any issue status that the repository has, as
  one that its owner made. A step that makes a file holds the path of that file, which `planned` makes of the number
  and the title of the issue on GitHub, since a plan knows the pattern alone and shows the step a sync run takes.
  So does a step that moves a file of the archive of which the pairs cache holds no path, to the path of a new file.
  An interrupt at the question (rule 842) is caught where the question is written and its answer is read, and
  nowhere else: `Run.agreed` ends the line of the question and raises `syncrun.Interrupted`, and `Run.go` ends the sync run with 130, the status
  of an interrupted `coduck gh sync watch`, after one line on standard error, `syncrun.INTERRUPTED`, and with
  nothing of the plan written; a sync run that has a number by then, since it finished a step of an earlier one,
  keeps 130 as its status. `coduck gh sync setup` keeps its own end: 1 for an interrupt and for the end of its
  input, at any question (rules 805 to 809).
  After a yes at a terminal a sync run makes one round and writes no more than the plan held: a local issue of the
  plan that changed since is skipped (`Run.held_to`), and so is a pair whose twin reads otherwise just before a
  step of the pair, a local write among them. With the agreement given beforehand it goes round until a round wrote
  nothing, `MAX_ROUNDS` at most. The twin field is the truth for as long as a sync run goes: the sync run keeps the
  field of each local issue as it read it when it started or wrote it since (`Run.expected`), reads the field
  again before each pair and each create (`Run.changed`), and skips for all its rounds an issue whose field reads
  otherwise. The exit status is read from the report (`syncplan.left_over`): 3 where an open item remains, a step
  failed or stayed open, an issue was skipped or creates are left, and where a plan that holds a write was not
  carried out. `MAX_ROUNDS`, `CREATES_PER_HOUR`, `WRITE_PAUSE`, `DOUBT_SECONDS`, `MARGIN_SECONDS`, `SPLIT` and
  `ORIGIN` are read from the module each time they are used and copied nowhere while it loads: a test sets them on
  the module in the child Python that runs the command.
- A step of a sync run is in the sync log before it is taken (rules 739 to 744). Before a write to GitHub or to a
  local issue, the first entry of the step, `begun`, is committed. For a create on GitHub the second, `answered`,
  holds the number of the new twin once GitHub answered; then the twin field of the local issue is written; and
  only then, in one transaction, the entry that says `done` and the pair with its sync base (`Run.commit`). A local
  issue is created with its twin field at once, and one that the local issue store refuses has failed in that
  sync run alone: the next plans it again. A step that changes neither side is one entry, which says `done`.
  A write that got no answer has not failed: its step stays open, for a later round of the same sync run or for
  the next sync run. A later round takes it up under the same step only where it writes the value of that step
  over the value of that step (`Run.unanswered`), so that the entries of a step never say another value than was
  written; a write of another value is a step of its own. `failed` is said of a write that GitHub or the local
  issue store refused, of one whose answer or whose value read back holds another value than was sent (rule 745),
  and of a step that an earlier sync run left open and that did not happen. What finishing an open step does is
  the table `syncplan.recovery`, which takes the seconds of doubt from its caller at each call, and the next sync
  run of the same sync config follows it before its plan, each entry it writes holding that sync run (`run=` of
  `Db.note`): a create whose step holds the twin is given its field and its pair, one in doubt is looked up among
  the issues the login created since, once its first entry is `DOUBT_SECONDS` old, and created anew only where the
  list holds none, and a write is ended, as done where its side holds the value and as one that never happened
  otherwise, so that the plan merges its pair again. Finishing a create writes the twin field and commits the pair
  and nothing else (`Run.adopt`): what the twin differs in, as the state that a create cannot give, has the sync
  base the twin was made with and is a write of the plan, which waits for the agreement as every write does. For a
  project sync, finishing also puts the new twin into the GitHub Project where that holds no item of it
  (`Run.joined`) and takes an open step of the project that was not made (`Run.finish_memberships`), as the rows of
  an item, a board and a move in the table of the design say, before the plan and with no agreement of its own. The
  twin is taken as GitHub holds it now, one that moved at its new place; where it cannot be read, or its local
  issue cannot, the step stays open with the twin, and only a twin that was deleted ends it. `World.held` holds
  the issues of the open creates and the open posts of the sync config itself (`syncrun.HOLDING`) beside what the
  open steps of other sync configs name, so that no issue ever gets a second counterpart and no comment that a
  post made is brought in as a message of its own. A create in doubt names no twin, so a look would take the issue
  that GitHub may have made for one without a local issue: where the lookup cannot be made, the sync run ends
  before it plans anything, with 1 (`Run.unfinished`, rule 824), or, where a watch makes it, which prints no
  report, by the refusal that the watch waits out or ends on (`Away`, `Unreachable`), and a sync run whose own
  create stays without an answer creates no further twin and makes no further round: `Run.doubt` says each of the
  two, and no open step of another kind that could not be finished keeps a sync run from its plan. Never send a
  create again without that
  lookup, and never plan while a create of the sync config is in doubt. The report counts as a failure a step that
  failed or stayed open, but for a step of an earlier sync run that this one ended as one that never happened,
  whose entries of this sync run do not start with `begun`: the plan takes up anew what is left of it
  (`syncplan.report_json`). The sync log holds which pairs are in a sync set of a sync config (`Run.leaving`): a
  pair is in one from a step that merged it or from `back`, until `left`. A step `found` says nothing of the sync
  sets, since a sync run finds every pair of its local issue store, so a pair of the sync sets that the log does
  not hold as in one gets `back`, also the first time, and a pair outside them that it holds as in one gets
  `left`.
- The sync base of a sync attribute moves only once both sides hold the value, read back (rule 741): in the
  transaction of the entry that says the last write of that sync attribute in the sync run is done (`Run.write`),
  after the value that GitHub answered or that the local issue store read back was compared with what was sent. A
  text that was merged by lines is marked there, by a step `merged`, wherever the step that was written holds the
  merge, whether it went to both sides or to one. A sync base that moves without a write is in no step: it is one
  of the merges of the pair whose outcome writes to neither side (`syncrun.moving`, of `syncplan.merges`), and is
  committed after the steps of its pair. Which sides a merge writes is read from its outcome alone, never from a
  value that is None. A new pair has the sync base of each sync attribute in which the twin holds what the local
  issue holds; where a new twin holds another value, as the state of a twin that GitHub made open, its sync base
  is what the twin was made with (`syncrun.as_made`), so that the local value reads as changed and is written by a
  step of its own, also by the next sync run where this one stops first, and never reads as a conflict. Just
  before a write to a twin the sync run reads the twin by its number, with the tag of its last read
  (`Run.read_again`, rule 746), and merges the pair again where it changed. A twin that moved, was deleted or
  cannot be read is taken out of what the database holds of GitHub (`syncrun.forget`), since a look takes the
  issues of a repository from there, and an issue that is no longer of the repository would get a local issue. So
  is a twin that GitHub answers at another place when it is written, or when a message is posted to it
  (`Run.post`), a `Refusal` of 301: nothing was written, the step has failed, and no failure is kept to wait for a
  change or a try again, so that the next look reads the twin by its number and follows it, and the message is
  posted where the twin is. An issue status is the one write that reaches a twin which moved, since it goes by the node id of
  the issue, which GitHub takes wherever the issue is (`Run.send`): where its read back by the number answers the
  twin at another place, the twin is forgotten as well, and the value it holds there is compared as every answer
  is, so that the step is done where GitHub holds what was sent; the database is then not given the twin again at
  the place it left (`Paired.moved`). Where the twin cannot be read at its new place, nobody knows whether it holds
  the issue status, and the step has failed with the 301 of that read, with no failure kept either. The report of
  a sync run is made from the entries of the sync log that the sync run wrote (`syncplan.report_json`, rule 751),
  and so is its text: a value is in both as the log keeps it, a text as the number of its lines and its digest,
  but for an issue status, which a document names (rule 820). The
  rows of `runs`, the time `configs.agreed` and the issues taken out of `github_issues` are written by the sync run
  through `Db.transaction`, for which `syncdb.Db` has no method of its own.
- What a sync run cannot settle by itself it leaves as an open item (rules 755 to 762), which is always something the
  user can settle: a `conflict`, a merged text that `waits`, a `failure` that stays, a twin that is `gone`, a paired
  file that is a `not-issue-file`, and a twin that is `named-twice`. A sync run finishes every pair before it asks
  anything, keeps the open items it leaves in the table `open_items`, replaced whole when it ends, and ends with 3
  while one remains; `coduck gh sync status` reads that table alone and ends the same way. A file that is no issue
  file and has no twin is named in the plan and the report and is no open item. The folder of open items,
  `open/NAME/`, is written whole at the end of every sync run that carried a plan out (`syncdb.write_open_folder`):
  built beside its place and renamed into it, so that a stop leaves the old folder or none and never a part of the new
  one. No command names a folder that is not there: the report of a sync run names the one it wrote, in a line of its
  own whether an open item is left or not (`syncplan.report_lines`), and `status` names it only where it stands, with
  null for it in its JSON otherwise. Its file `STATUS` is made from the open items and from the entries of the sync
  log that the sync run wrote (`syncplan.status_lines`), and the four texts of a pair (`syncplan.text_sides`) are the
  local text as the sync run read it, the text on GitHub as the database holds it, the text of the sync base and the
  merge by lines of the two over that base, which is what `coduck gh sync diff` shows too; for a merge that was
  written they are the texts from before its first write. The mark `M` and those texts are for a merge by lines alone,
  which a write names by its `merged_text`: the text of a file that the user gave is none, and shows as its writes.
  `coduck gh sync take` and `coduck gh sync retry` record and never write either side (`syncrun.take`,
  `syncrun.retry`): each is a row of the table `waiting`, made with no request and no lock, so that it works while a
  sync run goes, and `status` and `diff` send no request and take no lock either. `take` and `retry` each write the
  database in one transaction, and are refused in words, with nothing recorded, where the database stayed busy for
  longer than it waits, as `new` and `retire` are (`synccommands.writing`, rule 726). A take and a retry of one sync
  attribute are two rows, and a sync run that carried one out takes out that one alone (`Db.drop_waiting` with its
  kind): the write that failed may be the write of the choice. A look reads a choice into its World, where the merge
  reads it only where it would leave the open item. The sync run takes it out of `waiting` in the transaction that
  moves the sync base of its sync attribute, or at its end where it has nothing left to settle
  (`syncrun.choices_dropped`), each time with an entry `take` of the sync log, which holds the side in a mapping, as
  the value after where it was written and as the value before where it was dropped. A choice waits while a sync
  config of its local issue store has an open item for its local issue and its sync attribute, a conflict, a merged
  text that waits or the failure of its write, while the plan of the sync run holds a write of that sync attribute
  which is not done, as for an issue that was skipped, and while the sync run keeps the write of that sync attribute
  back (`Run.keeps_back`), as a milestone that the repository of the twin lacks, which is in no step and leaves no
  open item (rule 782). It is never left to wait once nothing of that is left, as where
  the two sides came to hold the same or the pair left the sync sets, since it would settle a later conflict that the
  user never saw. A try again takes its failure out of those that stay, with an entry `retry`, once a sync run may
  write. The failure of a step of the project of a project sync is tried again under the sync attribute `projects`,
  whichever two projects the database keeps it under (`syncrun.failed_as`), and by a sync run of its own sync
  config alone: a look of another sync config reads that try only where no sync config of the store keeps such a
  failure for the issue any more, so that it does not wait for good. The ISSUE of `diff`, `take` and `retry` is read
  in one place, `syncrun.located`: a path that a sync config for files selects, and else an issue of the current
  state repository. A pattern names its files under the path it
  was written with, symbolic links and all, and a folder that was reached through a symbolic link has two names, so
  a path from the folder the command runs in is read under both (`syncrun.spelled`): first under the folder as the
  user reached it (`syncrun.here`), then under the folder as the system names it, and the one that a pattern selects
  is the key of the local issue. With `-j`, `diff` gives an issue status by its name, as its text does: the id that
  GitHub knows it by says nothing to a reader.
- A project sync keeps one more sync attribute equal, `projects`, for its one project alone (rules 765 to 777): whether
  an issue is in the project. A local issue is in where it stands on the board of the project in CoDuck, the list
  `issues` of the project's file, `Catalog.projects_of` and never `boards_of`, which counts an issue through the issues
  it is a part of; a file is in where the pattern matches it and it does not lie in the archive (`syncplan.inside`); and
  a twin is in where it is an item of the GitHub Project that is not archived (`syncplan.member`). The value is merged
  as every sync attribute is, each side against its own half of the sync base (`syncplan.membership`), and the steps
  that follow, `put-in`, `take-out` and `move`, stand in a plan after the writes of every pair. A pair whose sync base
  says nothing of `projects`, with one issue in and the other out, is put in on the side that is out; a pair of the
  pairs cache whose two issues both left the project is in no sync set, and its sync base then takes both as out, with
  no step, so that an issue put back later is put back on the other side and not taken out again. Every other sync
  attribute of a pair has one sync base, which the sync configs of its local issue store share; whether its issues are
  in a project is a value of the two projects that one project sync pairs, so the pairs cache keeps that sync base under
  those two (`syncplan.projects_key`), and the database keeps a failure of a step of the project under the same name
  (`syncrun.failure_name`), with whether each of the two issues was in the project as its two forms. The database holds
  one failure of a name for a local issue: under the one name `projects`, the failure of a second project sync of the
  same local issue store would take the place of the first, and a failure that one of them mended would take the other's
  away. A look reads its own as a failure of `projects` and leaves every other as it is. A product sync merges no
  `projects`, and neither does a project sync that leaves it out of what it syncs, which still puts the new counterpart
  of a create into the project. No other project of either issue is read for this or changed. A twin is taken out by
  archiving its item and put back by restoring that item, and added only where the GitHub Project holds no item of it
  (`Run.set_member`): no request deletes an item, and the stand-in for GitHub knows none that does, while it holds every
  type of item that GitHub's schema has, a redacted one among them. The items of the twin are read before such a write
  and after it, and a write after which GitHub holds another than was sent has failed. A file moves only into the
  archive and from the archive to a path that the pattern selects (`FilesStore.put`), to a path that is free, while it
  is as the store read it, and by a link and an unlink, or where the system links none by a copy and an unlink, so that
  a move that stopped between the two is finished by the same move made again: a file at the new path that is a second
  name of the file, or that holds exactly its bytes, is the move begun. The pairs cache keeps the path a file in the
  archive had (`Cached.archived_from`, `syncplan.archived_from`), also for a file that the user moved there. A new twin
  of a project sync is put into the GitHub Project by a request of its own once its twin field is written and before its
  pair is committed (`Run.joined`), so that the next sync run finishes a create that stopped between the two, and a
  refusal of that request commits the pair and is a failed step of its own. That request is sent only where the GitHub
  Project holds no item of the twin: an item that is there is left as it is, so a sync run that finishes a create never
  restores an item that was archived since, and the pair is committed as in on both sides, which the plan then reads as
  a twin taken out. An open step of the project is finished before the plan of the next sync run
  (`Run.finish_memberships`): the side it writes is read, the step is taken where that side is not yet as its first
  entry says, and the pair is committed with both sides as the step left them, so that whatever changed since reads as a
  change and is carried by the plan. The twin field is the truth there as everywhere: a step whose local issue is gone,
  or names another twin than the step by now, is not taken, so that the pairs cache gets no pair that no field names:
  it is ended with a last entry that says `failed`, which is no failure of that sync run, so the sync run can end with
  0. Each entry that finishes such a step holds the sync run that wrote it, as for every open step (`run=`
  of `Db.note`), also the one that says a request got no answer, after which the step stays open and a round of that
  sync run takes it up under the same step where it writes the same (`Run.unanswered`). So the report of that sync run
  holds a step it finished among what was written, one it left open as a failure, and one it ended as failed not at
  all (`syncplan.report_json`); without the entry of its own, a step that it took up again would stand under the sync
  run that began it, and a sync run that left a step open would end with 0.
  After a yes at a terminal, whether a local issue is in the project is a part of what the plan read of it
  (`Run.held_to`), so an issue put onto the board or taken off it since is skipped. A look reads the list of the
  items of each GitHub Project that the sync config names, the one a project sync is rooted in and those of its GitHub
  filter (`syncrun.read_items`), since GitHub gives no list of what changed: the whole list of each that a GitHub
  filter names, and of the one a project sync is rooted in the items that its filters can pass, or the whole list where
  nothing can be sent (rules 860 to 863, in the next bullet). It gives every issue with the GitHub Projects it is an
  item of now, never with those the database kept; pull requests and drafts among the items are dropped there, and
  nothing names them. An issue that was transferred is an item still, under the address it has now,
  which no twin field names: where a field names an address that is no item, and the node id the database keeps for that
  address is the node id of an item, the look gives that item under the address of the field too, as a twin that a read
  by its number found moved, with no request, so that the plan follows it and creates no local issue for it (rule 662),
  also where its local issue is in no sync set and no read by number asks for its twin: one function does that for the
  items of a GitHub Project and for the issues of a repository (`syncrun.known_again`). The address a twin left is taken
  out of the database once its field followed (`Run.follow`), and not by the look, which could not know the twin again
  at a later look without it. That an issue keeps its node id and its item when it is transferred is the stand-in's, and
  no more than that was run. A project sync for CoDuck names no product for a new local issue, so `at_home` gives it the
  product of its project (`syncrun.with_product`). The sync of a project was built against GitHub's published schema and
  the stand-in alone: nothing of it has been run against GitHub.
- A look of a project sync asks GitHub for what its sync set needs, whatever the GitHub Project holds (rules 860 to
  863). Rule 860: it lists the items of its GitHub Project with what the filters of the sync config can select, as the
  `query` of that list, which GitHub reads in the words of a filter of a project view (`syncrun.item_queries`,
  `syncgithub.item_query`, `GitHub.items`). The one law: together the lists never lack an item that
  `syncplan.selected_on_github` passes. The plan applies the filters itself, so a query may select more than they do,
  never less, and what cannot keep the law is not sent. Rule 861: four qualifiers are sent, and no other, in one
  query: `label:` with names in quotes, one for each label of a choice of every and one with commas between the names
  for a choice of any; `is:open` and `is:closed`; `assignee:` with logins, one with commas between the logins for a
  choice of any, however many, and one for each login of a choice of every; and one `milestone:` with the titles in
  quotes and commas between them. They were tried on a GitHub Project of 7,575 items on 2026-12-18, where each request
  cost one point: one label selected 131 items, 56 of them open and 75 closed, two labels with a comma between them an
  item that holds either, and two `label:` an item that holds both; one assignee selected 90 items and another 106, the
  two with a comma between them 196, and two `assignee:` none; a milestone selected 183 items, and so did its title
  with one that is not there after a comma. GitHub answered a qualifier that it does not know, and a milestone that is
  not there, with no item and with no error. So an answer does not tell a query that GitHub cannot read from one that
  selects nothing, and a qualifier that was not tried would empty a sync set without a word: none is ever sent. Not
  sent: an author, since `author:` with a login gave no item and it is not known whether GitHub knows the qualifier;
  `updated:`, which reads the time of the item and not of its issue, and takes a day alone; a label and a title of a
  milestone that hold a double quote, and with them those that hold a comma (`syncgithub.QUOTABLE`), and a login of
  other characters than `syncgithub.LOGIN`. A choice of any with a name that cannot be sent is not sent, a milestone
  with such a title is not, and of a choice of every such a name is left out. The GitHub filter goes in the names of
  GitHub, and a label, an assignee and a milestone of the filter of both sides as the one counterpart that the
  attribute value mapping gives (`syncrun.counterparts`), which is the same in every repository: a choice of any with a
  name that has none or several is not sent, and of a choice of every assignee such a name is left out. Where both
  filters name labels or assignees, both are sent, and where both name a milestone, the titles of both, and no
  milestone where there is none. The state is sent for the
  GitHub filter alone, by the issue statuses of the repository that the sync config creates twins in, in whose values a
  plan reads that filter (`as_github_holds`): which issue statuses a local state of the filter of both sides stands
  for is a matter of each repository, and the items of a GitHub Project are of any, so the law cannot be kept for it.
  No time is sent: every look lists every item that passes, and an item has an update time of its own, which is not
  that of its issue. Rule 862: a list that was asked with a query lacks an issue that passes it no more, and such an
  issue is an item still, so a look never takes an issue for no item because such a list lacks it. It asks GitHub
  about each issue that it knows as one of the GitHub Project and that its lists lack (`syncrun.known_to`), by its
  node id, `syncgithub.NODES` in a request, for its update time and its item in each GitHub Project
  (`GitHub.memberships`): the twins that the local issues of the sync set name; the twins of the pairs whose sync base
  of projects the pairs cache keeps for the sync config, and of the local issues with a failure of a step of its
  project, since `syncplan.membership` and the look read of those whether the twin is an item, also for a pair in no
  sync set; and the issues that the database holds as items with values that pass the filters
  (`syncrun.kept_items`, by `syncplan.selected_on_github`, with the attribute value mappings and the issue statuses that
  the database holds, and no request). The database holds every issue that a look once read as an item, as each item
  of a look at the whole list before the sync config had a filter, so asking about each of those would cost a request
  for every hundred items of the GitHub Project at every look. What a look asks about follows the sync set: an issue
  held as an item that did not pass the filters when it was last read and passes them now is in the list, and of any
  other a plan reads nothing. An issue whose update time is the
  one the database holds is taken from there. One whose update time is another, that is in another repository now, or
  that GitHub cannot resolve, for which it gives null and an error of the type NOT_FOUND beside the data of the
  others, is read by its number as a twin is (`by_number` in `looked`). Whether an issue is an item comes from that
  answer alone: `read_items` answers the issues that the lists hold, and `looked` adds those of which the answer holds
  an item of the GitHub Project that is not archived. A twin of the sync set that the database does not hold is read
  by its number, as before, and asked about by the node id of that read. What the database holds of the GitHub
  Projects of an issue is what the look that last read it by its number gave, and no write to a GitHub Project
  changes it: it names issues to ask about, and is never the answer. Rule 863: where nothing can be sent, the look
  reads the whole list, by the request that names no query, and asks about no issue, since what the whole list lacks
  is no item; and every other GitHub Project that a filter names is listed whole. The stand-in for GitHub filters the
  items as GitHub was seen to, and answers every other word of a query with no item and no error. The request by node
  ids is that of rule 852 with the field `projectItems` of GitHub's published schema, which the request for the items
  of one issue asks for as well, and was not run against GitHub with it.
- The GitHub sync sends GitHub no assignee and no milestone that it cannot take (rules 780 to 782): GitHub refuses a
  whole create that names a login it cannot assign, and a whole update that names a milestone the repository lacks.
  What GitHub can take is asked and never assumed (`syncrun.Checks`): whether a login can be assigned to the issues
  of a repository, and the milestones of a repository with the number of each, each asked once for a sync run, which
  starts with nothing asked (`Sides.anew`), so that the next sync run asks anew, also where one command makes
  several. Only what the sync would send stays local, and what GitHub holds is read as ever. For an assignee the
  answer goes into the attribute value mappings of that repository (`Checks.fitted`, which `Sides.maps` calls): a
  local assignee whose login cannot be assigned there has no counterpart (`syncrun.without`), while the login an
  issue on GitHub holds still means that name. GitHub answers the question exactly in case and assigns a login
  written in any case, so a no is not the last word (rule 841): `Checks.assignable` then reads the list of the
  logins that can be assigned in the repository (`GitHub.assignees`), once in a sync run and only where a login
  was answered 404, and answers a login that the list holds in another case in the spelling of the list. Such a
  login does not stay local: `syncrun.as_github_spells` gives the mapping in which the rows that name it hold it
  as GitHub spells it, and a login that no row named a row of its own, with that spelling on both sides, so that
  the spelling of the list is the one sent, in a create and in an add, while the local side keeps its own spelling
  and the login on GitHub means what it meant, since a login is compared without regard to case: it arrives as
  GitHub spells it, whatever case the local issues of the sync run write it in. A list that GitHub refuses holds
  no login, and the login stays local as before. So the plan, a function of its World, holds no write of such a login,
  a create leaves it out (`syncrun.carried`), and the merge leaves it where it is and names it as its sync base
  takes it in (`Merged.unmapped`); since the sync base then holds it beside what the two sides share,
  `syncrun.taking_part` takes it out of the sync base a sync run merges with once GitHub can assign it, so that the
  merge reads it as gained since and the sync run writes it. A milestone is one value, and its sync base holds
  nothing but what the two sides last shared: a milestone whose title the repository lacks keeps its counterpart,
  and only its write to a twin is kept back (`Checks.keeps_back`). A create leaves it out (`Checks.creating`), the
  commit of a new pair makes no write of it, and for a pair whose merge would write it `taking_part` gives the merge
  a sync base that holds what the two sides hold now, so that the plan holds no write, while the pairs cache keeps
  the sync base as it was, also for a file under a new path (`Run.edit`). So a milestone that both sides held and
  GitHub renamed or deleted arrives as any change made there, and one that stays local while GitHub changes the
  milestone of the twin is a conflict, never a write over that change. A pair with no sync base of its milestone, as
  one found through its twin field, keeps a milestone that the repository lacks back as well, where its twin holds
  another or none: it is no conflict while GitHub cannot take the local one, and the conflict of rule 653 once the
  repository has it. The World of a plan holds no pair for one that the plan finds, so `syncplan.plan` keeps no
  milestone of such a pair back. `syncrun.planned`, from which `plan`, `new` and a sync run take the plan, therefore
  puts the steps and the open items of the merge of such a pair by `taking_part` in the place of those the plan
  holds for it (`syncrun.as_a_sync_run_merges`): a plan holds the writes a sync run makes and the open items it
  leaves, and the sync run merges such a pair no second time. What stays local `Run.stay_local` writes as the entry
  `stays-local` of the sync log: once, and again only after the value changed, which for a milestone it reads from
  the last entry of the sync log about the milestone of the local issue. The report of a sync run names each such
  entry that the sync run wrote, in `stays_local` and in a line `stays local` (`syncplan.report_json`, rule 638),
  whatever its sync attribute, since a report is made from the sync log. It is no open item and no failure, and
  changes no exit status. The values asked about are the assignees and the milestones of the local issues that a
  sync run may write, those that have a twin or are in the local sync set (`syncrun.may_send`), for every repository
  a look meets, so that a twin elsewhere is asked about in its own repository; a command that makes the mappings
  before its first look, as one that finishes a create, reads the local issues for it. A milestone goes to GitHub by
  its number (`Checks.number`), which refuses a title the repository lacks and never sends it, and the sync creates
  no milestone: no request of `syncgithub.py` does. Assignees go as additions and removals (rule 695), and an answer
  that leaves a login out is a step that failed (rule 745). In a sync config for CoDuck the reviewer's name stands
  for a login (`syncrun.stands_for`), `username` or else the login gh runs as, in the mapping and so in the filter
  of both sides; for files no name does. A local assignee written as that login is the reviewer (rule 840): the
  built-in row of the reviewer's name holds the login as a second local value (`syncvalues.own_row`), so both
  local spellings are written to GitHub as the login, once, the login arrives as the reviewer's name, the first
  of the two, and a local issue that names either holds the login already, so that the merge writes nothing and
  names nobody twice. The login stands there as a spelling of the name: where a row of the sync config names the
  reviewer's name, the row holds the name alone and the login is left with no counterpart, as before, and a row
  that names the login takes it over on the side it names it on, as it takes any value (rule 637). A sync base
  that an earlier version left with the login in its local half alone gives it up as one that stayed local does
  (`syncrun.without_what_stayed`), so the next sync run writes it to the twin.
- `coduck gh sync watch` is a loop of sync runs of one sync config for issues in CoDuck (`syncrun.watch`, rules 785
  to 790), refused for files. It reads the state repository that its command chose as it started, so a switch
  changes nothing of what it works on. It starts a sync run only for what changed: as it starts; for a line that
  `coduck watch` gives, read in its own process through `watch.tips`, `watch.changes` and `watch.lines` by the
  signal of a change and the fallback of `coduck watch`, where the line is of the project of a project sync, or of
  a local issue that the last plan of the watch had in the sync set of its sync config or among the pairs it merges
  (`Run.synced`), or that is in the sync set as it is now (`syncrun.heard`); at a poll, `POLL_SECONDS` or else the
  `poll_interval` of the sync config after the last sync run ended, read from the module at each turn; and for a
  choice in `waiting` for one of those local issues that was not there when its last sync run started, read with no
  lock. That an issue has a twin, or a pair in the pairs cache, starts nothing: the pairs cache and the choices of
  a state repository hold those of every sync config of it. Its filter leaves out the changes made under
  `syncstores.WRITER`, so what a sync run writes starts none; what the sync writes under another name, as a comment
  under the login of its author, starts one more. A sync run of the watch (`syncrun.turn`) is a `Run` with
  `Asked("watch")` inside `syncdb.lock(True)`, so it waits where `run` is refused, and it takes its sync config
  again once it holds the lock (`at_home`), since `coduck gh sync retire` takes no lock: a sync config retired
  during the wait gets no sync run, and an agreement that came meanwhile holds. Its database is `Told`, which
  prints each entry of the sync log once the transaction that wrote it is committed, so a line never tells of a
  step that was undone. A watch never makes the first creates of a sync config: while `agreed` is not set, such a
  sync run carries out its plan without the creates (`Run.allowed`) and ends with 3 where it held one back, as a
  sync run that leaves creates for a later one, and only a sync run that the user agreed to sets `agreed`. The
  watch ends with 130 on an interrupt, and by a refusal, exit 1, once a sync run of it is refused for another
  reason than `Away`, a gh that got no answer from GitHub, which it waits out: until the next poll it starts no
  sync run, whatever changed meanwhile, since the sync run of the poll reads all of it. A gh that has no login
  (`gh.NoLogin`, rule 827) is no kind of `Away`, so the watch ends with 1 for it, in its words. `Away` is the
  refusal of
  a sync run for a request that failed in a way that goes away (`Passing`), wherever a sync run is refused for a
  request: in `reached`, in `planned`, and in `Run.finish_creates`, where a create in doubt cannot be looked up;
  where GitHub refused the request (`Refusal`), the refusal is `Unreachable` alone and ends the watch. It ends by a
  refusal as well once its output is closed, which it learns between two sync runs as `coduck watch` does
  (`watch.closed`) and during one from the write that fails (`syncrun.Output`): such a write is turned to the null
  device, which reads as open ever after, so the watch must keep that it failed, and ends once the sync run is over.
  No module of the GitHub sync may look a program up (rule 580), so the watch learns that gh is gone from its row:
  before each sync run it runs again what the row checks first (`Command.first`), which `synccommands.watch_command`
  hands it.
- The sync of comments (rules 792 to 800) is for CoDuck alone, where the sync config syncs `comments`, and works on
  the mirrored thread of each pair that a sync run merges. Its plan is a function of the World as every plan is:
  `syncplan.comment_sets` reads the three sets of a thread from the addresses its messages hold and the comments of
  the twin, so a message that holds an address counts as posted whatever issue its comment is on, and a comment is
  brought in only while no message holds its address. A message and a comment are paired by the number of the
  comment (`syncplan.comment_number`, the digits at the end of the address), never by the whole address, which
  changes when GitHub transfers the issue; compare a message with a comment through that function alone. A message
  takes the text of its comment (`syncplan.edited_comments`) where the two differ and the comment was made or
  edited at or after the update time of the twin at which its comments were last read (`World.comments_since`),
  or those comments were never read: so an edit on GitHub and a text that GitHub keeps otherwise than it was sent
  are both followed, once. A step of the comments holds ids and addresses and never a text, so the sync log holds
  none: the sync run takes the text of a message from the thread and that of a comment from the comments its look
  read.
- The sync posts a message once. The first entry of a `post` is committed before the request, and the request is
  sent once, with the text as it is. Its answer is compared with that text, as every answer is (rule 745), but a
  post whose answer holds another text is `done` and not `failed`, since a step that failed after GitHub made the
  comment would post it again: its address is written into the message, its last entry says that GitHub keeps
  another text, and the message takes that text as an edit at the next read of the comments. A post that got no
  answer stays open. While a post is open, the local issue and the twin of its step are in `World.held`, whichever
  sync config began it, and `syncplan.comment_steps` makes no step on the thread of a pair that `World.held`
  names, nor does a look read the comments of its twin (`syncrun.conversing`): the post may have made a comment
  that no message holds the address of yet, and a `receive` of it would leave a second message and, after the
  lookup found no comment free, a second post. That holds in a later round, in a later sync run and for another
  sync config alike. The next sync run of its sync config finishes an open post before its plan
  (`Run.finish_comments`, on the row of `syncplan.recovery`), each entry it writes holding that sync run, so that
  its report holds the post in `posted` as it holds a write that it finished in `pushed`: from the address its
  entry holds, or, once its first entry is `DOUBT_SECONDS` old, since GitHub listed a new comment at once the one
  time that was measured and promises nothing, from the comments that its own login wrote on the twin since the
  step began, by the text of the
  message, never a comment that a message of the thread holds. A `receive` that was left open is `done` where a
  message holds the address of its comment, and an `edit-message` once both sides are read and the message has the
  text of its comment (`Run.close_edits`); each is `failed` otherwise and made again by the plan. A post that
  GitHub refused is a failure of `comments` of its issue, kept with the id of its message: while that message is
  the first of the thread without an address, the failure stays and nothing of the thread is posted, and comments
  still arrive; the look judges it on the thread of its issue whether a sync run merges the pair or not, as it
  judges every failure that stays. `coduck gh sync retry` takes it out of the failures that stay as it takes any
  (`Look.retried`), and the plan then posts the message and those behind it.
- What the database adds to the comments is only when to read: under the source `syncrun.comments_of` of a twin,
  `reads` keeps for a sync config the update time of the twin at which its comments were read and every step they
  gave was done, and a look reads the comments of a twin whose update time is another (rule 698); so a sync run
  that stopped before those steps reads them again, and a database that was lost costs one read of each twin. A
  comment that arrives is written under the login of its author, as `common.Writer(login, common.AGENT)`, which is
  why `coduck watch` names it though the sync wrote it; an address and an edit are written as `syncstores.WRITER`.
- `coduck gh sync setup` is the guided way to a sync config, for a person at a terminal (rules 805 to 809): it is
  refused where its standard input is none, in words that name `new`. It reads both sides to show what is there and
  writes nothing, anywhere, before the yes to its last question: no file, no project, no sync config, and no request
  that writes to GitHub. Before that question it runs `syncrun.registration`, the checks of `new` and no others, on
  the text it built, so that a sync config that `new` refuses makes no project and no file, and prints the end of
  the plan of a first sync run (`syncrun.first_plan`, `syncplan.summary_lines`), which writes nothing as `plan_of`
  writes nothing; a public repository gets a question of its own before the last one. A local project that the user
  asked for is not there when those checks run, so `registration` is given its name (`making`), and the check that
  the project of a project sync is there takes that one as there (`syncrun.state_repository`); no look can read
  the board of a project that is not there, so setup says that its board starts empty in the place of the plan.
  What setup shows at a question is what a person who has never seen the sync needs to answer it (rule 844): the
  line of a repository counts its issues as `counting closed ones`, since a sync brings the closed ones along, a
  number that one search gives (rule 853); a line each of
  `synccommands.FILTERS_ARE` says what the three filters are, printed once, above the first question which one to
  set; the line of the default filter is printed for a part of the issues as for all of them, wherever the local
  filter names no state, and counts the issues in inbox or proposed that the filters of the answers pass, so that
  it and the number in the sync set add up to those; the reviewer's name is shown above the question of the login
  it stands for; and where a sync config has the name that would be the default, a line above the question of the
  name says so. Each of these is a line with two blanks before it, so that the line of the question stays the
  last one without.
  A GitHub Project is not read where the answers of GitHub name the scopes of the login of gh and `project` is
  none of them (rule 843): `Setup.project` refuses it first, in `syncrun.NO_SCOPE`, the one sentence that
  `registration` refuses such a sync config with, so that setup prints nothing of the answer of GitHub, which
  says the same once for each field it asked for, and asks its question again.
  Only after the yes it
  makes that project, by the maker of `coduck project new` under the command user's name, with the name it gave it
  in the sync config, then writes the file, which it never writes over, runs `syncrun.registration` again on the
  bytes of the file, and registers them through `syncrun.kept`, the one write of a registration, which
  `syncrun.register` makes too, so that what it registers is what `new` would. A refusal after the yes says what was
  left: the file, which `coduck gh sync new NAME FILE` registers, also where the database was busy (`writing` with
  the words of setup), since the words of `new`, nothing was written, would be untrue there. The row that setup
  writes for an issue status that the owner of a repository made (`Setup.status_row`) changes how no other value is
  carried where a row can say so: the state the user chose keeps its row of the built-in table, with the issue
  status after its own, and `paused` alone, which stands behind `todo`, gets a row of its own. A state word of the
  files without a row is no state the sync config knows, so its question has no default, and after every row setup
  says what the row changed, from the attribute value mapping itself (`Setup.carried`). The state of the GitHub
  filter is asked for as issue statuses and checked against those of the repository, since a local state named there
  passes no issue. The sync config is the data that the answers hold, and its text a function of that data alone
  (`synccommands.toml_of`): the format, the local side, the side of GitHub, each with its filter, then `[sync]`, the
  rows and the filter of both sides, every key in the order of the schema; so both ways in, from GitHub and from
  this machine, give the same bytes for the same answers. A filter, what is synced, a setting and a row enter the
  data only where `syncconfig.checked` takes the sync config with them, and a question whose answer the earlier ones
  settled is not asked. What it sends GitHub are requests that read, those of a registration and of a look, through
  `syncgithub.GitHub`; it makes no product, no repository and no GitHub Project. Its row is a loop, since it waits
  on a person and what it reads when it registers must be read then, and it runs no recovery of the log of actions
  as it starts: it reads the state repository as a registration does, when it asks for the local side, to see
  whether CoDuck holds a product there, and takes one that it cannot read as one that holds none, so that a machine
  without a state repository sets up a sync of files.
- What a plan, a report and the sync log tell their reader (rules 820 to 829). The sync knows an issue status by
  its id, and the sync log, the sync base and every plan keep that id. A document that a command prints with `-j`
  names it as the lines do, by the name that the list of the repository of the twin gives the id, through one
  function, `syncplan.status_name` (rule 820), with the names by repository of `syncrun.names_by_repository`:
  `syncplan.in_names` calls it for the steps `write-github` of a plan and for what a report pushed,
  `syncrun.entry_shown` for an entry `write-github` of the sync log, which is what `log -j` and `watch -j` print
  and what the line of `log` and of `watch` is made from (`syncrun.entry_line`), and `diff -j` for the state of
  the twin and of its sync base. A new document that holds a state of GitHub goes through it as well. A local
  write holds local states, which stay, and so do a word of `syncvalues.PLAIN` and an id that no list holds.
  `coduck gh sync plan` takes the names from the lists that its look read (`syncrun.plan_document`), and the
  commands that ask GitHub nothing, as `coduck gh sync log`, from those the database holds, as a watch does for
  what it prints. A step that writes nothing, as `conflict`, `waits` and `merged`, holds a sync attribute and
  no value before or after: a line names that sync attribute alone (`syncplan.change_words`, rule 821), and a
  document holds its `from` and its `to` as null. The number of a sync run, the row of `runs`, and the number of a
  step, its `step_id`, count for the machine, over all its sync configs (rule 822): the docs say so where they
  first show such a number, and no example of theirs shows the first sync run or the first step of a sync config
  as number 1.
  A conflict and a merged text that waits are no steps, so a plan shows its open items as well (rule 823):
  `syncplan.plan_json` holds them in `open_items`, each as the report of a sync run gives one, with `since` null,
  since a plan keeps nothing, and `syncplan.plan_lines` prints them after the steps, in the lines of the report.
  `coduck gh sync plan` ends with 0 all the same: only a sync run ends with 3 for an open item. A sync run that
  cannot finish an open step of an earlier one, since its lookup on GitHub failed, says so through `Run.unfinished`
  (rule 824), whatever the step is, a create, the post of a comment or a step of the project: an entry of this
  sync run repeats what the step says of itself, with why, once for each cause: where the last entry of the step
  says the same already, as that of a sync run before which failed alike, nothing is added, so that sync runs
  which fail alike do not fill the sync log while GitHub is away. The report, which is made from the entries of
  the sync run, names the step among its failures all the same, by that last entry (`Run.stuck`), and the sync run
  ends with 1, never with 0 and the words that nothing is left. What calls that function is the code that finishes
  an open step by a lookup
  which alone tells whether the step was made, where that lookup fails: the list of the issues the login created,
  for a create in doubt (`Run.finish_creates`), the comments of the twin for the post of a comment
  (`Run.finish_comments`), and the items of the twin for a step of the project, where it gets no answer
  (`Run.finish_memberships`). It is not every request that fails over an open step. A create whose twin is known and
  cannot be read stays open with the twin and what GitHub answered, and its sync run ends with 3 (`Run.adopt`); an
  open write whose twin the look could not read is ended as one that never happened, since its pair is merged again
  (`Run.close_writes`). Over a create that it could not look up a sync run plans nothing
  (rule 743): its report then holds the open items as the sync run before left them. It read neither side, so it
  keeps those open items and the choices of the user as they are, dropping no choice as one with nothing left to
  settle (`choices_dropped` is for a sync run that carried a plan out, `Run.report`), and it writes the folder of
  open items anew from those items and the local issues as they are (`Run.told`). That is said by `Run.doubt`
  and not by `Run.stuck`, so a step of another kind that could not be finished, as the post of a comment, is named
  and ends the sync run with 1 after its plan was carried out, wherever the code that finishes it stands, while it
  is open still at the end: a step of the project that the plan took up under its number and ended is none. Only a
  sync run of its own sync config finishes an open step (rule 742), and a retired sync config gets none, so what
  retires a sync config is refused while it has an open step that a sync run can finish (rule 825), in words that
  name the first and say that a sync run finishes it: the step would hold its issue back from every other sync
  config for good (rule 669). `syncrun.retirable` is that check, for `coduck gh sync retire` and for `coduck gh
  sync new -r OLD` alike, and whatever comes to retire a sync config calls it, in the transaction that retires;
  `registration` calls it as well, before GitHub is asked anything. A sync config whose file is gone or no longer
  has its digest gets no sync run (rule 627), so nothing can finish its step: there the check refuses nothing,
  since retiring is the one way on from such a sync config, and the step stays open and holds its issue back. A look
  reads by its number only the twin of a local issue it selected, so a twin that was transferred into the
  repository of the sync config while its local issue is in no sync set would read as an issue with no pair and
  get a second local issue. `syncrun.known_again` knows it again with no request (rule 826), as it knows an item of
  the GitHub Project of a project sync again (rule 662): where a twin field
  names an address the look did not read, and the node id that the database keeps for that address is that of an
  issue the look read which no field names, the look holds that issue under the address the field names too, as
  it holds a twin that a read by its number found moved, and the plan follows it. The address it left stays in
  the database until then, since it alone ties the field to the node id: `Run.follow` takes it out in the
  transaction that commits the pair at its new place. A gh that has no login for GitHub ends with 4, gh's own
  status for that, and sends nothing: `gh.api` tells it from a gh that printed no answer because it did not reach
  GitHub and raises `gh.NoLogin` (rule 827), a `common.Refused` whose words name `gh auth login` and no kind of
  `gh.Unreached`, of `syncgithub.Passing` or of `syncrun.Unreachable`. It is no failure that goes away, so
  `syncgithub.GitHub.sent` leaves it as it is, `attempt` sends nothing again for it, and no code of a sync run
  takes it for a refusal of GitHub or of a local issue store: it ends the command where it arises, as a refusal,
  and a step that was begun stays open for the next sync run (`Run.write`). A sync run that it ends is refused as
  any command is: it prints no report, its row of `runs` gets no end, as that of a sync run that was killed, and
  what it wrote until then is in the sync log alone. Whatever waits out a GitHub that was
  not reached tells the two apart by that type and never waits this one out. `configs.agreed` is
  the time of the first sync run of a sync config that the user agreed to, by which what writes without asking
  knows that the first creates were agreed to. `Run.agreed` sets it for a sync run that was given `-y` and for
  one whose question was answered with yes, the first also where its plan holds nothing to write (rule 828), and
  never moves a time that is set; a sync run without `-y` whose plan holds no write asks nothing and sets none.
  A registration holds the `state` of the GitHub filter to what an issue of the repository can hold
  (`syncrun.filter_states`, rule 829): where the repository has issue statuses, the name of one of them, any that
  it has, and a name that it lacks is refused with the list of those it has, as a row that names one is; where
  it has none, the plain words of `syncrun.PLAINLY`, open and closed, or the name of an issue status of the
  built-in table, which stands for open or closed as in a row. `as_github_holds` reads those plain words, closed
  as closed with each reason, so that a filter on closed passes no open issue.
- The failures of a pair go with the pair (rule 831). `Run.edit` takes out every failure that the database keeps
  for the local issue of a pair that it drops, that of each sync attribute and of its comments
  (`Db.drop_failures`), in the transaction that drops the pair and writes the entry of the sync log. And a look
  gives the World no failure kept for a pair that its plan drops (`syncrun.looked`, by `Reading.unpaired` and
  `Reading.gone`), so that the plan holds no open item of it and the sync run that drops the pair leaves none. A
  failure of the look itself, as a twin that cannot be read, is no kept failure and stays an open item, and a
  pair that only left its sync sets keeps its failures.
- The report names an edit that was taken (rule 832). `syncplan.report_json` holds in `edited`, a list of its
  own, each step `edit-message` that the entries of the sync run say is done, with the local issue, its twin,
  the address of the comment and the id of the message, as `posted` and `received` hold theirs; `edits` holds
  the pairs found alone, so that no list holds two kinds of things. `syncplan.report_lines` prints a
  line `edit taken` for it, so that a sync run which took an edit does not print `nothing to write`. An edit that
  an earlier sync run began and this one ended is in the report of this one, as every step that it finished.
- A post that failed names its message (rule 833), by its id in the form `message ID`
  (`syncplan.message_words`). The failure of a `post` in the report holds `message`, the `before` of its step,
  and its line names it after the sync attribute. `coduck gh sync status` names it in the line of the open item
  of the comments of an issue, and as `message` with `-j`: an open item holds no message, so status reads it
  from the failure that the database keeps for those comments (`syncrun.refused_messages`), and an open item of
  comments that cannot be read, which keeps no failure, names none. The line of the sync log
  (`syncrun.entry_line`) names the message of every entry of a `post` in the place of the sync attribute, with
  the address of its comment once the entry holds one. The lines of the file `STATUS` stay as rule 756 has them.
- One form of a time (rule 834). CoDuck writes the time of an event in the form `common.now` gives, a date and a
  time of day in UTC with the offset `+00:00`, as `2026-12-18T06:19:48+00:00`. GitHub gives a time with `Z`, so
  `CoduckStore.receive` gives the action `receive` the time of a comment as `common.iso` writes its moment, and
  the message, the opening and the mark of a thread that the comment starts, and through the message the line of
  an edit that names it, carry that form; the moment does not change. A reader takes both forms, and any
  offset: an event's time is a date and a time of day with an offset or `Z` (`comments.TIME`, and `time` in the
  schema of an event), which `comments.act` takes as it is given and every reader reads through
  `common.seconds`, so that a state repository that holds a message brought in with `Z` is read as before and
  its mirrored thread orders its messages by their moments. No stored time is rewritten.

## `coduck upgrade`

- `coduck upgrade` brings this machine to T, the version of the command that runs it, and T holds all it must know of
  an older version, so that no older version needs to know anything of upgrading: every version from 1.6.0 on is a
  start, those released before the command among them (rule 560). Before its role, in this order, the command
  refuses where it runs from no installed package, where its own version is not three numbers, where its record of
  where it came from cannot be read or names no source, where `uv` is not on the PATH, and where uv names no folder
  of tools (rule 563). It has two roles, told by where it runs (rule 561). Where its `sys.prefix`, resolved, is
  `TOOLDIR/coduck` of `uv tool dir` and that folder holds uv's receipt, it is the installed command; run anywhere
  else it is the driver, which takes no VERSION but its own. The installed command takes the driver's steps itself,
  without the install, where the version asked for is its own: VERSION is its own, or without VERSION the highest
  tag `vX.Y.Z` of its git source is not newer than it, as for an install from a commit past that tag, or it came from
  a wheel file or a folder, which names no other version. A newer VERSION, or none from an index, it hands over to a
  driver, from its own source as its `direct_url.json` names it (`coduck==VERSION`, or `coduck@latest` without
  VERSION; the tag `vVERSION` for git), always through uvx with its isolated option, since uvx runs the installed
  tool itself wherever that tool fits the request and a hand-over must never reach the installed command again; it
  passes its options on and exits with that status, and without `uvx` on the PATH it is refused. An older VERSION is
  refused, and so is a newer one for a wheel file or a folder. The driver then refuses, before anything of its own
  changes, an editable install, a checkout under development, which is no release to install; holds `upgrade.lock`
  of the state folder for its whole run, so that one upgrade runs at a time, though other commands do not wait for
  it; and counts the command in uv's folder of commands as installed only where a tool of this uv owns it, its tool
  folder holding uv's receipt. The installed command's `version`, which the driver runs, may finish at its start a
  write its log of actions left undone, as any command does; that is its own, not the upgrade's (rule 563). The
  service is found by its file, never by the platform: the systemd user unit under the config folder first, else
  the one launch agent in `~/Library/LaunchAgents/` whose `ProgramArguments` run `coduck` with `server` and `run`,
  more than one being a refusal, its label the plist's own, so that the source, the help and the pages name no
  label; the port from `-p`, else the last `-p` of the service's command line, else 8090. Whether the service runs is
  its manager's word, systemd's `is-active` or launchd's `print`, read before the stop: a server that answers on the
  port while the service does not run is refused with nothing stopped and nothing started, with what the manager
  answered; a service that runs is stopped, and after the stop command the manager is asked until it says the
  service runs no more, then the port until it falls silent, each for at most 10 seconds, a service still running
  being a refusal that changed nothing and a port still answered one after which the service is started again,
  either leaving things as they were. The service is started again only where it ran before the stop, and the words
  say whether that start went through; the unit and the launch agent's file are never written (rule 564). Any other
  failure before the stop, of uv, of git or of the state folder, is refused in the words of what failed. The
  driver's steps go in the order of the steps by hand of "Upgrading" in `deploy/install.md`, each decided from what
  is there and none from a record of an earlier run, so that a run after one that stopped does what is left (rule
  573): the stop and, only while I is not T, the backup of the current state repository into `backups/before-T/` of
  the state folder as `coduck state backup` makes it, written beside its place and moved there once whole, which a
  later run after the install leaves alone and whose failure starts the service again with an earlier backup as it
  was and nothing else changed (rule 566); while I is not T, the install of the driver's own source, the one the line
  typed names, with `uv tool install`, never with uv's option that forces, since a failed install then leaves the
  older command as it was, and with the Python of the tool's receipt, after which the installed command must print
  T: another version leaves the server stopped and names the upgrade that finishes, and after a failure, which shows
  uv's last ten lines, still I starts the service again and names the backup taken, while a command gone, one that
  cannot be run or another version leaves it stopped with the backup named (rule 567); the driver's own migration of
  the current state repository, in an empty folder made before anything changes, which must lie inside the working
  tree of no git repository, after whose refusal or other failure the server stays stopped and the words name the
  backup and the two ways on (rule 568), and the line for the other machines on the remote whenever the migration
  moved a ref, also when it then refused, before the start (rule 574); the start, confirmed once `GET /api/state`
  answers `release` T within 30 seconds, a start not confirmed ending the run with what the start command said where
  it failed, and with a start alone the unit of the marks restarted where it ran, a restart that fails being one
  line, so that a run stopped between the two, or one that finds everything in place, leaves the marks to a restart
  by hand, which the page `upgrading` gives (rules 569 and 570); and the skill of T written to each value of
  `coduck.skillpath` whose file differs, through a link to the file the link names, a link that cannot be followed
  and a value that is no absolute path once its `~` is read being named as files it cannot write while the others
  are written (rule 571). Where I is T, the server answers as T and nothing in the state repository is in an older
  format, it stops, migrates and starts nothing. It prints a line per step as it is done, its last line naming T
  alone where I was T already, and one line alone where every step found nothing to do on a machine with a service,
  which says where no skill file is set; on a machine with no service it says again that it started no server. A
  last line names the machine's other state repositories, each to be brought along with `coduck state switch NAME`
  and `coduck state migrate` (rules 566 and 572). The pages say only what the code does: a restore after going back
  is needed where the migration's own lines of that run said it brought anything to a newer format, never by the
  version (rule 575).

## The page: structure

- Every address is a load of the page of its own: `app.js` asks `router.js` which view the address shows, draws
  the top bar and starts that one view, and nothing goes from one view to another without a load. The top bar is
  `header#appbar.appbar` in `index.html`, outside `#app`, and `shell.js` draws it on every page. The Reviews list
  and a review draw `#app`. A review keeps its own bar under the top bar, in `#chrome`: its first line,
  `.topbar`, which holds after the state's pill the mark of how the code here stands to the recorded head
  (`review-relation`), whose words give way after the word Comments (`fitTopbar`), and under it the tab row,
  `nav.tabs` (`review-tabs`), which is no `.topbar`; both stay, and the head of two lines, where the review belongs
  and where it lands, scrolls with the body, in `#rv-top` at the top of `#ov` on Overview and of `#col` on Files
  changed, fitted to its width (`fitHead`) whenever that changes, by the window or by the file tree, which a
  `ResizeObserver` on `#rv-top` follows, since no event of the window tells of the tree.
  `renderChrome` draws the bar from the page's state alone, the words of the last step from `S.navWords`, and
  nothing before the review is read, since it also runs when the stars answer. Every other view draws into
  `main#ck-main` inside `#app`. On the page of an issue and of a review, `way.js` puts the line of the way back,
  `nav#ck-way`, between the notices under the top bar and `#app`, outside both.
- A view offers `mount(root, params)`, `refresh(change)` and `keys`, the literal table of its keys for the
  shortcuts dialog, and may offer `key(event)`, which gets the keys no field, menu or dialog took. `app.js`
  mounts the one view of the address and calls its `refresh` after every change the watch hears of, by anyone,
  but a move of the signal or of the remote alone, which no read of a view follows, and after a read that answered
  another version of `main` than the watch last told, or got no answer; so a poll whose answer moved nothing reads
  nothing more and draws nothing. The view
  draws again in place with `keepPlace`, which keeps the focused control and the open editors, and never
  reloads. The page of an issue, the tab Brief of a project and the comments of the inbox's preview draw nothing
  when a refresh read what they drew, so that the refresh after a post, which drew its comment at once, keeps the
  selection and the control under the reader. The page of an issue and the Brief compare the HTML they drew,
  without the words of the times that `time` of `ui.js` draws (`timeless`), since those step as the clock goes by,
  and the comments they read (`drawnFrom` in `comments.js`); the inbox's preview compares the comments it read. A
  refresh that draws nothing brings up to now in place (`timesNow`) the words of the times that `time` draws and of
  those that `threads.js` draws for messages and for their lines of a resolve or a reopen. A read that fails once
  the view has drawn leaves it as it is, with
  one toast for a run of failures (`failedRead` in `ui.js`). Every request of the page goes through `getJson` of
  `state.js`, those of `things.js` and of a review alike, and fails after 20 seconds without an answer, so that a
  write or the read after it that gets none says so and frees the queue of the review's writes; a caller may ask
  for another limit or for none, as the requests of runs do, which keep their own six seconds through the signal
  they give, which ends a request too, and wait for a start however long it takes.
- Controls of the review page carry `data-act`, which `app.js` dispatches to `ACT` in `actions.js` from its
  listeners on the document, but for those of its head, its labels and About this review ("+N", Change the product,
  the labels, Copy name, the help marks, Add to an issue, Add to a project and the crosses), which carry `data-do`
  and write
  through `things.js`, from the listener that `listen(#app)` puts there. Controls of the other pages carry
  `data-do`, which `ui.js` dispatches through `on(name, fn)` from the listener that `listen(root)` puts on the
  view's root, and the top bar's are handled by `shell.js` on the bar itself. The two stand side by side, and
  neither handles the other's controls. A `data-do`
  control whose handler gives a promise ignores another click or Enter until it ends, and a control is known
  across a redraw by `controlOf`: its tag and its `data-` attributes but the count it shows.
- Keys: the shell stops no key event and changes nothing of the keys of a review or of the review list, which act
  as they always did. On the other pages a key held down reaches the view once, but for `j`, `k` and the arrows,
  and Enter on a focused control is that control's.
- A name a file imports is read only there, so a variable lives in the file whose code changes it.
- The files load in one order, which follows from the imports starting at `app.js`: `blocks.js`, `core.js`,
  `state.js`, then the rest, `app.js` last. Functions may call across files freely, since a call
  happens after everything has loaded. A value that is built while a file loads (a top level `const` that reads
  another file's name) may read only files that loaded before it: today such values in the files of the review
  page read `blocks.js`, `core.js` and `state.js` and nothing else, `app.js`, which loads last, holds the table
  of the views, and the modules of the top bar and of the other pages may hold none (see the bullet on top level
  values below). `core.js` and `blocks.js` import each other: `core.js` puts
  `blocks.js`'s functions into `CoDuck` while it loads, which works because `app.js` is the one way in. Load
  nothing of the page from another starting point, and add no such value that reads a file later in the order.
- The stylesheets, joined in the order `index.html` links them, are one cascade: `style.css`, `files.css`,
  `threads.css`, `dialogs.css`, `list.css`, `runs.css`, then those of the top bar and the other
  pages, which come last: `shell.css`, `ui.css`, `lists.css`, `board.css`, `issue.css`, `inbox.css`,
  `projects.css`, `home.css`, `products.css`, `problems.css`, `comments.css`. `style.css` makes `body` the column
  that holds the top bar above `#app`. A new stylesheet must be linked, and where it stands in that order decides
  which rule wins.
- No top level value of a view, or of any module of the top bar and the other pages, reads another module: their
  tables are literals, and `IC`, the lists of states and the like are read inside functions. `app.js` imports
  every view, so every view module loads on every page, in an order the imports decide.
- A view registers its `data-do` handlers with `on()` in its `mount`, never while the module loads. `on` keeps one
  table for the whole page, so a handler registered at load would take a name over on every page, and the last
  module to load would win; registered in `mount`, a view replaces a shared default of `ui.js`, as `title-edit`,
  on its own page alone.
- The top bar is `.appbar`, `#appbar`, never `.topbar`: `.topbar` is the review bar, which `fitTopbar` narrows and
  tests find by that class.
- New rows never carry `data-cd=row`: on a plain click anywhere in such a row, the document handler of `app.js`
  goes to its `data-href`, as a row of the review list does. A row of the other pages has a hook of its own, as
  `issue-row` or `board-row`, and its controls use `data-do`, so that `ACT` and the document handlers of the
  review page stay as they are.
- The page names a review in full everywhere: `S.name` on the review page, `data-name` on every hook that stands for
  a review, `name` in the listing, and the addresses built from it by `reviewUrl`, `apiUrl`, `threadUrl` and
  `blobUrl` alone, which write it as one segment (`nameSegment`). An id, words, or a branch and its round alone in an
  address are looked up with `GET /api/names/reviews/TEXT` and replaced by the full name, as for an issue; a bare
  address of a thread shows short by the review's short form (`CoDuck.idOf`). What the page keeps of a review in the
  browser is keyed by its opening version, `opening`, the action id of its first commit or, opened before 1.5.0,
  that commit's id, never by its name.
- In a row of one line, `.ck-line` on Issues and Home and `.r-top` on the Reviews list, the title's column is as
  wide as the title (`max-content`) and the chip of the name after it (`num`) takes the rest (`1fr`), down to the
  least width of `ui.css`, so the chip is cut before the title is: the grid gives its room to columns of content
  first and to a flexible one last, which no weights of flex do exactly. A new row of one line keeps the two columns
  so, and `tests/test_page_home_more.py` holds them on a long branch.
- `.ck-tl` is the line a title shares with the short form of a name after it (`num`): a short id stands beside the
  title and is never cut (`flex: none`). The short form of a review named by its branch, which `num` marks
  `by-branch`, can be as long as a title. In the two rows that show a review's title on such a line, the Reviews of an
  issue's side column (`titled` in `issue.js`) and of a project (`reviewRow` in `project.js`), where the title and the
  branch do not fit one line the branch wraps below the title, which keeps the line as the row's link, and is cut
  where it is wider than the line; where they fit, it stands beside the title. The wrap needs `:has()`; without it
  the two shrink together. `tests/test_page_title_beside_a_long_name_more.py` holds the two rows and the short id.
- The way back keeps nothing on the server: the origin and the return live in the tab's session storage as
  `coduck.origin` and `coduck.return`, which only `way.js` reads and writes. A view records only when one of its rows
  opens a thing, through `opens` on its root, which sees the click before the browser follows the link, or by
  `record` just before it sets `location.href`; it records the names of every row of that row's section, all its
  pages, from its own state, never the rows of one page, and none of a row that leads nowhere. A view that lands
  calls `taken()` before its first draw: the return is the next load's alone, whatever its page, so a redraw, the
  watch and a reload never land again. `drawWay` runs before the view of an issue mounts and leaves the return for
  it, since the page of an issue lands too.

## The page: reads, writes and their draw

- A post of a comment or a reply, a Resolve and an Open again are drawn from the comments read once the write and
  the page's watch read after it have answered (`readNow` in `comments.js`), never from the view's refresh that the
  write starts, and only then said in the toast; the composer keeps its words until that draw, which empties it.
  When that read fails the composer is emptied all the same, since the server holds the words, and the failure is
  said as every failed read is. Each write owes its toast (`owe` and `paid`), and every toast owed is kept until it
  is given, once, in the order written: by the first draw of comments that hold its write, those kept from its read
  or a later one, or, when its own read was kept, right after that read also where its thing is not shown; toasts
  given at one moment show as the last of them. `take` drops the
  answer of a read that began before the one it kept last, and only a read whose comments or refusal it keeps counts,
  never one that failed, so that an older read that answers late cannot take the post away again. While a post is on
  its way its composer carries `data-state="sending"` and its button says Sending and is off, through every redraw
  and a press of its paragraph's button, which leaves a composer on its way as it is; its field stays open to
  typing, and what is typed there meanwhile stays after the post.
- That is the case of comments of the rule of every write of the page (rule 488): while it goes, its composer or
  control carries `data-state="sending"` and its button says Sending and is off, through every redraw, and its field
  stays open to typing; once it is answered, which gives `version` and the signal and no view, the page reads at
  once what it moved, and a read begun before that answer never replaces what that read drew; it is drawn in one
  turn, its result in place, the text it sent taken out of its box and what was typed after it kept, the busy state
  ended, and then its toast; and the refresh that its signal starts draws nothing where it read what is drawn and
  never tells the writer's own message, comment or reply as news. A refusal leaves the text in its box with the
  refusal's words beside it. On a review the read is `reload`, run in the queue of `queued` after the write, so that
  no poll's reload runs beside it; a composer of a message keeps the refusal in `composer-error`, and the note's
  dialog stays open to typing while its note goes and keeps what was typed meanwhile as a change of the note saved.
  A control of one click, Resolve, Reopen, Withdraw, Apply and a draft's Delete, hands itself to `write` of
  `review.js` (`o.control`), which keeps it pressed, `data-state="sending"`, off and saying Sending, through every
  redraw until the
  draw that shows what it wrote, and so the control a redraw puts in its place, Reopen in Resolve's once another read
  saw the resolve land, so that a second click meant for the first does nothing; `pressKey` knows a control across
  redraws by its action or the actions that share its place, its `data-id` and the thread and message it stands in.
- A new action on many things goes through `commit` in `ui.js` and `POST /api/changes`, one change per row: one
  commit, its message, its Undo and its turn. Never write many things by a loop of single writes.
- An Undo, and every inverse change, is built from the answer of the write, the results' `wrote`, `was` and `items`
  and the `over` the forward change carried, never from a read: a read can be of another commit than the one the
  write made. It inverts only the changes that wrote, in the reverse order, each over what the write left.
- A lock on a control, and the turn of a pick or a move, ends when the page shows the result (`drawn()`), not when
  the server answers: a second pick before the rows are drawn again would act on rows as they were.
- The page writes no header of a state file: the server does, through `tasks.with_field`.
- A page test waits for what a request brings before it reads the page: a view draws once its reads have come
  back, the counts of the inbox and of the settings once `GET /api/feed` has, and the count of the Reviews tab once
  the listing has. Read a row, a count or a notice through `expect`, which
  waits, never at once after `goto` or a click.
- The Reviews list draws itself again in place on every change, as every list of the list pattern does, keeping the
  reader's place, an open menu, the focus and what is typed; no bar waits for a click before the rows move.
- The page of a review reads its version when the watch's signal moved, also while its tab is hidden, and every three
  seconds while the tab is shown, for its branch, whose moves in a clone move no signal, the poll's reads of it one at
  a time (the read of the version that `reload` makes itself runs beside them), and reads the review again when that
  version moved, its `remote` among it, the digest of the clone's record of the remote
  branch, which a fetch moves with no write and which the branch relation and the refusals follow; a move of the
  signal heard while a write, a reload or a read of the version runs is read once they ended. It reads
  the review again too when the watch hears of a change of `main` or of a write of its own through `things.js`, draws
  its own write from the read after the write's answer, and drops a read that answers after a newer one was drawn;
  the pages of issues and projects read again on a change of the review refs too, since they show the titles and
  states of reviews.

## The page: boxes of a text of the state repository

- A box of a text of the state repository is a `textarea` with `data-attach`, the FOLDER/NAME its files go to, and a
  button Attach (`data-cd=attach`, `data-do` on the other pages and `data-act` on the review) in its foot, both drawn
  only while what the box holds can still be saved or posted. The listeners of `app.js` know a box by that attribute
  alone, and an upload finds its place again by its placeholder in any such box, wherever a redraw put it, or else in
  the text of a review's composer whose field is not drawn, as in its Preview tab, which `tookUpload` of
  `threads.js` takes it into on the event `coduck-attach`, or in the kept words of a composer of comments, which
  `keptUpload` of `comments.js` takes it into; the box's own state follows the bubbling `input` event that
  `attachFiles` sends, as it follows typing. A box's Save, Comment, Reply or Post is off, and its keys do nothing,
  while `uploadingIn` of `ui.js` finds the placeholder of an upload under way in its text, so that no text is ever
  saved or posted with a placeholder in it; a new way to save or post such a text asks it too. A new box of such a
  text gives its field the attribute and the button, and a box of another text, as the dialogs that make a thing,
  gives neither.
- The finder of issues (`issuefinder.js`, rules 491 to 500) works in every box of a text of the state repository,
  and also in the Text or Brief field of a dialog that makes a thing and in the Why of the inbox's Cancel, which
  take no files. It knows them by its one selector, `BOXES`, alone, so a new box of such a text is a
  `textarea[data-attach]` or a field that `BOXES` names. It opens only on text typed, an `input` event of the
  browser that inserts, which a deletion is not, and never on one the page sends, which moves it with its `#`
  instead; it writes nothing but the link a choice puts in, through `swap`, whose `input` event the box's state,
  its kept words and its Save or Post follow, so an upload under way in the box is left as it is. The browser tells
  of caret moves by keys one after another only once, so it also looks at the caret on every key. Its keys are taken
  by a listener on the document in the capture phase, so the box's own keys, a
  dialog's Enter and the review's keys never see them; Escape is the shell's, which closes the finder's popover
  first as the topmost, and the finder closes with its popover, while an Escape that an input method composes is
  neither's. A redraw that draws its box anew keeps it open where
  the new box has the focus with its caret at the same `#`, which it checks once a frame while it is open. It stands
  under the line of the caret, from the `#` or, where the query wrapped, from the start of that line, and `queryAt`
  takes the query as one run of letters, digits, hyphens and spaces and checks its single spaces apart, since a
  pattern that took words and spaces apart would try every split of a long query that a full stop ends, on every
  key.

## The page: comments

- A composer of comments belongs to one thing, and in it to one place: a new comment, a reply to a thread, or the
  lines of a passage. Its identity holds the thing: its element, field and buttons carry `data-thing` (`KIND NAME`)
  and `data-key`, its field's `data-keep` is `cmp KIND NAME KEY`, and its field is looked up by that identity, so
  that the press-once rule, `keepPlace` and a post on one issue never take the composer of another for its own,
  also where the inbox's preview moves from one issue to the next.
- What is typed in a composer and not sent is kept for the tab in session storage, one entry per composer,
  `coduck.comment KIND NAME|KEY`, until it is posted or cancelled; a redraw, a reload, a link and the inbox moving
  on all read it back from there. A refused why of the inbox's Cancel goes there too, as the text of a new comment.
- The text and the comments a page shows are of one commit of `main`: `passage-comment` is offered, and a thread on
  lines sits under its block, only while the comments' `main` is the version the text was read at, since a thread's
  lines are those of the comments' commit; until then such threads stand in the section, and when the two differ
  both are read again. The composers of passages stay under their blocks either way. A passage is
  posted on the lines, the `blob` and the `textLine` of the comments it was opened with (rule 482); one kept by a page
  of before 1.5.0, which names the commit of `main` and no blob, takes the blob of the text shown once the text and
  the comments are of one commit, since its lines are drawn on that text.
- A comment on a passage is judged on the innermost block that holds the selected words, by that block's own
  words: its rendered text outside the blocks nested in it, and its own lines, from its first line to its last line
  of own words before the first nested block. While the own words hold as many line breaks as the own lines hold
  line endings, the comment is on the lines of the selected words, a word's line being the block's first line plus
  the breaks before it. Where they hold fewer, as where a code span or a link's title crosses a line ending and
  CommonMark makes a space of it, the comment is on the block's own lines, never on those of the blocks nested in
  it. The quote is the selected words either way. `lineAt` in `comments.js` is the code. A change to the rendering
  of Markdown that swallows or adds a line break moves a block from one case to the other.
- A thread of comments has the same form as one of a review: the shell of a message and its time, the line of a
  resolve or a reopen, the lines an outdated thread was written on and the row a resolved thread folds to
  (`foldHead`) are those of `threads.js`, which both draw with. Change them there, once, and keep no second copy in
  `comments.js`. A resolved thread of comments folds unless it is in `unfolded`, where the reader's unfold, its
  address and every open, keystroke, post and cancel of its reply box put it, and never while its reply box is open,
  words or none, so that no box is ever hidden and `inText` counts only boxes shown; the reader's Resolve takes it
  out of `unfolded` and closes an empty reply box, so it folds at once, but keeps it there while the box holds words.
  An open thread folds from its chat icon (`thread-fold-open`) into `folded`, with the number of its comments then,
  and never while its reply box is open; the reader's last fold or unfold wins across a resolve and a reopen by
  another writer: a fold, of an open thread or of a resolved row, puts the thread in `folded` and takes it out of
  `unfolded`, and an unfold does the reverse. The reader's own Resolve is no fold: it folds the thread at once, as
  above, and a reopen by another writer shows it unfolded.
- The mirrored thread of an issue (rule 611) is drawn by `sectionHtml` of `comments.js` in a block of its own,
  `data-cd=mirrored-thread`, above the list of the other threads, and nowhere else; it is a thread as every other,
  drawn by `threadHtml`, so it folds from its chat icon as an open thread does, and it has no Resolve. The page
  reads of the sync only what the view gives: a message of the mirrored thread without `comment` carries
  `not-synced`, and a message with `versions` its earlier texts in `message-versions`. It offers the two ways to
  start the mirror, `mirror-new` in the composer of a new comment and `mirror-thread` in the foot of an open thread
  on the whole issue, only while the view says `twinned` and no thread is mirrored, and never decides itself
  whether a write lands: a refusal shows in the server's words. So `mirror-new`, once the reader ticked it, stays
  drawn, ticked, where the page offers the mirror no more, as once a comment that arrived opened the mirrored
  thread, and a post sends the tick as it stands; the page never posts a local thread in the place of the mirrored
  one the reader asked for. The toast of a mark, or of a new thread posted as the mirrored one, is the confirmation
  of the request, `mirror-confirm`, which counts the messages of the thread as the comments read after the write
  hold them. The order of the messages of the mirrored thread, by their times,
  is for the eye alone: a message is numbered by the `number` the view gives it, its place in the thread's log
  (`messageNumbers` of `threads.js`), on its element and in its address, so that an address keeps its message
  whatever arrives, and what came in since the reader folded the thread is told by those numbers too.
