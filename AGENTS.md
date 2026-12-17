# Working on CoDuck

CoDuck is a local code review tool: the author of a branch, usually an agent, opens a review with the `coduck`
command, and the reviewer reads and answers it in a web page served on localhost. Each review lives in CoDuck's own
git repository, the state repository, as the ref `refs/coduck/branches/PRODUCT/BRANCH/@N`, or
`refs/coduck/reviews/NAME` for one opened before 1.5.0, and the clones of its branch hold nothing of it. `README.md` is
the opening and the quickstart of the user documentation, and `docs/reference.md` the description of every feature;
read the reference first for what CoDuck does and the words it uses.

## Keep the documentation current

A change to how CoDuck behaves is not done until all of these say what CoDuck now does:

- **`README.md`**, for the opening and the quickstart, and **`docs/reference.md`**, for the description of every
  feature, with the other pages of `docs/` beside it.
- **The help output**, `coduck -h`, `coduck THING -h` and the `-h` of each command, all built in
  `src/coduck/cli.py`: the one line of each command in its row of `COMMANDS`, the one line and the description of
  each thing and each group of verbs in `GROUPS`, and each command's description and argument help in the function of
  its row that adds its arguments.
- **`src/coduck/SKILL.md`**, the instructions for agents that use CoDuck, printed by `coduck skill`.
- **`src/coduck/CHANGELOG.md`**, what changed for someone who runs the command, printed by `coduck changes`: the
  section of the version being made says what to type now where a command changed, what is new and what is refused.
- **`deploy/install.md`**, when the change touches installing, upgrading, the settings, the backup or the archive;
  for upgrading also **`docs/upgrading.md`**, whose steps are those of the section "Upgrading", in the same order.
- **The pages of `docs/`**, which `coduck docs` prints: `docs/cli.md` for a change of a command, and every page
  whose words the change makes untrue. A new page gets its link in the package, `src/coduck/docs/NAME.md` to
  `../../../docs/NAME.md`, or it does not ship.

Check them for every change of a command, an option, an exit code, a default, a page control or label, a file
format or a setting, and after the change run `uv run coduck -h` and the `-h` of each command you touched and
read the output against the reference. A command names its thing first and its verb second, `coduck THING VERB`, and
the same action has the same verb on every thing. A new command is one row of `COMMANDS` in `src/coduck/cli.py`,
from which the parser, the help, the refusal of a word that is no command and every rule keyed on a command are
built; it also goes into `TREE` in `tests/commandcases.py`,
which the lists of commands in `tests/oracle/test_source.py` follow, into `READS` there when it prints a thing or a
list, and into `others` in `tests/oracle/test_through.py`; a spelling that stops being a command goes into `GONE`
there, with the version it went in as `since`, and into the table of that version's section of
`src/coduck/CHANGELOG.md`.

## What must stay true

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
- CoDuck never deletes, renames or moves a file of the state repository. A commit it makes changes only the files
  its action names, and in a file only the field, the title or the text it names: every other byte, a field it does
  not know among them, stays as it was. Once a file is on `main` under `assets/`, CoDuck never changes, renames,
  moves or deletes it either: every attach adds one new file in one commit, under a name no file of the thing's
  folder holds in any case, and bytes that a file of the folder holds already under a stored name attach nothing.
- The state repository has a format, the number in its file `format`, 1 today. A CoDuck that finds another number,
  or none, reads and writes nothing there. A change to what a valid state repository is makes a new format, with a
  step in `src/coduck/migrations.py`.
- A file of the state repository that CoDuck cannot read is a problem of that file alone: CoDuck lists it, shows it
  as it is, offers no change of its header and goes on with the rest. What CoDuck writes is valid; it repairs
  nothing it did not set out to change and removes no name that leads nowhere.
- The comments on an issue or a project live only in the state repository, in a ref of the thing's own,
  `refs/coduck/comments/issues/NAME` or `refs/coduck/comments/projects/NAME`, and nothing of them is written on
  `main`: a comment moves no version of `main` and changes no review. It is its thing's latest activity, by the
  newest commit of its ref, which `issues.commented` reads with the refs of each request and never keeps in the
  catalog, so a ref this version cannot read counts by its newest commit too. The tree of a comments ref holds
  `comments.json`, in format 2, and `threads/ID.jsonl` and nothing else, and a thread's log only grows. Every write is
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
  whole, by every read, every write and `wait` at each poll, and left out of the summary; nothing repairs it.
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
- Git is the only record of the state; the log of actions holds only what the remote has not taken yet. The server keeps
  no database, queue or change feed; the page and `coduck review wait` read the review refs, the `wait` of issues and
  projects reads the comments refs, `coduck watch` reads `main`, the comments refs of issues and the review refs that
  moved, and the page polls the server's watch twice a second while its tab is shown and every three seconds while it is
  hidden, which answers the signal of a change and the digests of `main`, the comments refs, the review refs, the pins
  ref, the remote and the held actions, to know when a page must read again; the page reads the version of the review it
  shows and the listing's version when the signal moved, and every three seconds while its tab is shown, for a branch
  moved in a clone, which moves no signal. The only state the server keeps outside git is the reviewer's drafts, keyed
  by a review's opening version, the registry of clones, the key that guards runs, and the folders of runs while they
  go, under `~/.local/state/coduck/` (`XDG_STATE_HOME` moves it), beside `write.lock`, which holds nothing, the log of
  actions, `repos`, the list of registered repos of the versions before 1.0.0, which nothing writes and only the
  migration reads, and `changed`, the signal of a change, which is no record. That folder is the machine's
  (`common.state_dir`): the key, the folders of runs, `repos` and `current`, one line that names the current state
  repository, `default` where there is none, are its own, and every other file is of a state repository: of `default` in
  the folder itself, so that nothing of before moves, and of every other in `repositories/NAME/`
  (`common.repository_dir`, rules 405 to 407), from which every path of a state repository is taken, so that the log,
  the lock, the signal, the drafts, the registry and the letter of one are never read for another. Every command and the
  server read `current` once as they start (`common.chosen`, which `cli.main` enters) and work on that one alone, a
  server for its life, whatever `coduck state switch` writes meanwhile; `state backup DIR NAME` works on NAME, and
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
- `coduck watch` writes nothing and reads the state repository alone: it lists the refs it watches when the signal of a
  change moved and every three seconds, reads the new commits of those that moved with git (`old..new`), and builds its
  lines from the catalog. A commit a replay made again keeps its action id, so the watch reads each ref and action id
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
- A change of a value (a title, a state, a product or an origin), a text or a list may name the value or the list it
  was made over (`over`), and is refused when the thing holds another by then, for a list another sequence of items
  where the change would change it; a text over another text is merged by lines with it (`git.merge_file`, the sides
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
- A thread's log only grows, and no write is lost: every write is a ref update on the condition of the ref's old
  value, tried again on a clash.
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
- CoDuck needs no program but git. An integration is a command group named after its program, `gh` and `herdr`
  (rule 547), whose code is one module named after it, `src/coduck/gh.py` and `src/coduck/herdr.py`, the one module
  that runs that program, with the standard library and CoDuck's own modules and no dependency: it runs its program
  for the user and reads CoDuck as the page and the command do, so nothing the server, the stored state or any other
  command does depends on whether that program is installed. No module the server imports reaches either (rule 548,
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
  `refs/incoming/` to compare before the step to format 9, and `coduck state join` fetches the remote it joins. The
  pusher reads the configuration and decides to start a turn under its lock, so that no turn starts for a remote taken
  away meanwhile. A fetch or a push is stopped with its process group after `TIMEOUT`, when the server ends and when the
  server sets the remote anew, and a test of a new setting after `TEST` and when the server ends; nothing of their
  groups is left running once they have ended, and no wait on their processes is without a bound. `SOON`, `LOOK`,
  `TIMEOUT`, `TEST`, `FETCH_SHOWN`, `FETCH_IDLE` and `SHOWN` are read from the module each time they are used and copied
  nowhere while it loads, as a default argument would copy them, and `remote.py` imports neither `server.py` nor
  `cli.py`: the tests set them on the module before a server starts.
- An approval and a done check the request before they are made (rule 373), under the lock, on the review as the
  write read it, in this machine's clone of the review, the command's own for a command: `review.approval_refused`,
  through `review.refusals_of`, the one source of the view's `refusals` too, so that the two never disagree, refuses
  an approval in the words of `model.approval_request`, and `review.done_refused` a done on an open review in those
  of `model.done_request`, by the branch relation alone.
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
- A run has the permissions of the user the server runs as and is no sandbox against that user's own files. What
  must hold is narrower: only a program of the kinds rule 72 names can be started (an installed or built DuckDB,
  a released version by its number, the branch's `.venv`, a run specification), every request about runs carries
  the key (`key` in the state folder, readable by the user alone, printed by `coduck server key`), a run stays within
  its limits, and a run can always be stopped, with every process of it.
- The server side uses the Python standard library alone. The page is plain JavaScript with no build step; the
  files in `src/coduck/page/vendor/` are copied unchanged from their projects, each library with its licence
  beside it, which `pyproject.toml` names so that the package carries them.
- CoDuck's settings are the git configuration keys `coduck.webuser`, `coduck.cliuser`, `coduck.runseconds`,
  `coduck.runmemory`, `coduck.rundisk` and `coduck.skillpath`, which may repeat and which `coduck upgrade` alone
  reads, with git's `user.name` for the reviewer's name where `coduck.webuser` is not set. They are read in one place,
  `common.settings`: the git configuration of the state repository, with git's own
  layers (its own configuration, the user's, the machine's, and git's environment over all of them), never the
  configuration of a clone or of the folder a command runs in, by the server, the commands and the runs alike. Within
  one operation, a command or one request of the server, git reads that configuration once, so that a change of any
  of its layers reaches the next command and the next request (rule 425). It has no environment variables of its
  own. The remote of the state repository is git's own key `remote.origin.url`, in the
  state repository's own configuration alone.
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
- Every write records its side: the `role` of each event, the `Role` trailer of each review ref commit and the `Role`
  trailer of each commit on `main` of the state repository, `reviewer` for the server and for a message that a command
  posts for the reviewer with `-w`, and `agent` for every other write of a command; a migration, the commit that makes
  the state repository and the one that takes a letter, write for neither side and record none. A message posted for the
  reviewer also records the name the command runs under, `through` on its events and the trailer `Through` on its
  commit, and `review wait` and `review show -u` count it as that name's own. Whatever tells the two sides apart reads
  that side and compares no name with a setting. The one reading by name is of a write from before sides were recorded:
  it is the reviewer's when its author is among the `reviewers` that the review's migration pinned.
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
  and every comments ref of format 1, and with none writes nothing; where a remote is set, it fetches the remote's
  refs into `refs/incoming/`, emptied first, refuses while the remote holds one of the refs it would rewrite at
  another commit, and keeps the remote's commits under `refs/fetched/`; it builds one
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

## Layout

- `src/coduck/git.py`: the only module that runs git. `git.passed` and `git.clone_passed` run git as the user typed
  it, for the wrapper commands alone, with none of the options of `git.run`, `git.worktrees` lists the worktrees of
  a repo, which they read before and after it, and `git.own_repository` says whether a folder is the top of a
  repository of its own, as the clone `coduck clone` registers must be. It keeps one `git cat-file` open in its batch
  command mode for
  each repository a process reads (`Batch`, rule 426), which every reader of objects shares; the facts a process
  remembers while a command or the server runs (`remembering`, rule 425), each beside a stat of its folder, of the
  file HEAD there and of its configuration file, and asked of git again when one of them differs: the variables that
  name a repository, the shared git directory of a folder, where a repository is and that the state repository is
  bare; and what one operation, a command or one request of the server, reads once (`operation`, rule 427): the refs
  of each repository and the configuration of each git directory.
- `src/coduck/common.py`: what every module shares: the refusals, the state folder of the machine (`state_dir`),
  its state repositories (`repositories`, `is_repository`), the current one, read once as a command starts
  (`current`, `chosen`, `make_current`), the folder of each (`repository_dir`, `located`) and the path of the state
  repository in it, the signal of a change there, written and read (`signal`, `signalled`), the settings, read there
  alone (`settings`), the screen names and the writer with its side,
  times, the version of the package, the tries of a compare and swap, and a commit's message: the action id that
  names a write, the one line of what it was made over and the trailers; the letter of this instance as its state
  repository's folder holds it (`letter_of`), and a file written anew durably (`durably_written`). It
  imports `git` alone, and the other modules take these names from it, never from `review.py`, so that `review.py`
  can import `state` without a circle: a module imports only those before it in the order
  `git`, `common`, `names`, `model`, `tasks`, `actions`, `state`, `clones`, `assets`, `pins`, `issues`, `review`,
  `links`,
  `comments`,
  `watch`, `remote`, `migrations`, `runs`, `server`, `wrappers`, `gh`, `herdr`, `upgrade`, `cli`.
- `src/coduck/names.py`: the names of reviews named by their branch, `PRODUCT:BRANCH` for the first round and
  `PRODUCT:BRANCH:N` for a later one: a name made and read back (`name_for`, `parts`), git's rules for a branch name,
  held here with no git run (`is_branch`), whether a text is a review's name of either form (`is_review_name`), the
  ref of such a name under `refs/coduck/branches/` and the name of such a ref (`ref_of`, `name_of`), the round a new
  review of a branch takes (`next_round`), what a short form of a name stands for (`in_full`, `by_branch`), and the
  branch name of a base given as a full ref (`base_name`), which the migration reads. It imports no other module of
  CoDuck, so that nothing it loads runs git, and so holds the rule of a name of before 1.5.0 itself, the rule of
  `issues.NAME`, which `tests/test_names_rule_more.py` keeps the same.
- `src/coduck/model.py`: the model of what a write does when several instances share one state repository, as
  functions of values: how two commits stand to each other (`relation`), what the sync does next for one ref of the
  state repository (`sync_step`, on the table `SYNC`), whether one part of a write lands where it would apply
  (`lands`, on the table `RULES`, a review's rows on a `Review` and those of a comments ref on `Comments`, and
  `merged` for a text merged by lines), what a request checks before a write is
  made at all (`approval_request`, `done_request`, `ready_remote`), and the state of a review, read from its own
  record and history by walking the history through the table `TRANSITIONS` (`review_state`), with every word they
  give the user in `WORDS`. The model runs no git and reads no file, no clock and no setting: it imports `common`
  alone, and none of the names of `common` that run git, which `tests/test_seam.py` checks, and the code that reads
  git builds its inputs and acts on its answers.
- `src/coduck/actions.py`: the log of actions, rules 380 to 385: its records read and checked (`read`, `parsed`),
  the write lock with recovery first (`locked`), an entry appended (`append`) and the mark (`applied`), how a part's
  commit is made (`APPLY`, by the family of its ref) and what a step building refs has built so far (`built`), the
  readers (`pending`, `held`, `held_items`, `counts`), the one maker of an entry (`entry`), what each family does
  once recovery finished an entry or a way back to drafts, or a replay held an entry back (`FINISHED`, `RESTORE`,
  `HELD`), and the records of later steps: a
  push the remote took (`accepted`), a taking in of what the remote holds (`take_in`), a replay on it (`replay`), a
  try again (`retry`), the first step of a way back to drafts (`back`) and a drop (`drop`); and what the sync reads
  of the log (`ref_states`, `remote_problems`). It imports
  `git`, `common` and `names` alone, and none of the modules whose parts it builds, so that `state.py`, which comes
  after it, writes through it. A process that lives reads at each hold only what was appended to the log since it
  last read it, where the file is the one it read, only grew and still holds its last record where it read it
  (`actions.SEEN`), and else the whole file.
- `src/coduck/clones.py`: the registry of clones of this machine, `clones.json` in the state folder: the clones of
  a product (`of`) and the products of a clone (`products_of`), adding one under the lock (`add`, and `added` for a
  holder of the lock) and taking one out (`drop`), read and written whole, a file this version cannot read being
  empty for a reader (`read`) and refused for a write (`writable`).
- `src/coduck/review.py`: a review in the state repository: its place, its ref, this machine's clone of it
  (`clone_of`, by the order of `chosen`, which the listing takes from each clone's branches read once in a
  `Registry`), finding it by a name, an id, words or a branch (`found`), as the open review of a branch of a clone's
  product (`here`), and the clone a command reads its code in (`command_clone`); the products of a clone
  (`clone_products`) and the product of an open (`product_for_open`); opening one, named by its product, branch and
  round, under the lock; its product and its labels (`change_product`, `change_labels`); the registry's writes of a
  command (`register_clone`, `unregister_clone`); the remote the ready signal checks (`remotes_holding`, with
  `model.ready_remote`); the versions of its ref, by action
  id or commit (`version_of`, `in_chain`, `check_version`); events, anchors in their three forms and
  how they move, threads in the order they were opened (`opened_threads`), edits, notes, drafts, the listing and its
  version, the state of a review and what is new for the reviewer, the state as the ref records it, which the
  watch reads (`recorded_status`), the resolved threads answered after a caller's last write (`answered`), and the
  views the command and the server show, one level of the tree of a head (`tree_view`) among them.
- `src/coduck/links.py`: links to files of other repositories on a forge: the table of forges (`FORGES`, whose one
  entry is github.com) and the rules its templates keep (`broken`), the shape of such an address (`github_file`), the
  clones that reviews name whose remotes name its repository (`known`), the ref and the path a clone reads it as
  (`resolved`), the view of the file the page shows (`linked_view`), the repository of a remote's URL
  (`remote_repository`), and the address that `coduck link` prints (`address`).
- `src/coduck/migrations.py`: the steps of formats 1 to 7, which run in a clone, the step to format 8 (`to_8`), the step
  to format 9 inside the state repository (`in_store`, with `to_9` for a review's record and `pinned` for the pins file
  of before 1.5.0), and `coduck state migrate`: the clones of the list of registered repos of before 1.0.0, the map
  file, the plan, the reader of epic and task files, the build and the one transaction in the state repository, its
  checks, and taking the reviews out of the clones; and the names of before, the ref and state folder of formats 1 to 5
  and that list.
- `src/coduck/schema/<format>/`: the JSON Schemas of `review.json`, of one event of a thread's log, of an
  edit's record and, from format 3, of a note, for each format, 9 the current one. CoDuck itself validates nothing
  with them; the tests do. This folder holds the formats of a review and nothing else.
- `src/coduck/stored/<what>/<format>/`: the JSON Schemas of what CoDuck stores besides reviews, as
  `stored/pins/1/pins.schema.json`, `stored/pins/2/pins.schema.json` and `stored/pins/3/pins.schema.json` for the
  three formats of `pins.json` in the pins ref, and
  `stored/comments/1/` and `stored/comments/2/`, each with `comments.schema.json` and
  `event.schema.json`, for the `comments.json` of a comments ref and one event of a thread's log there in the two
  formats of comments, 2 the current one. The package
  ships them as it ships the review formats, and again only the tests validate with them.
- `src/coduck/tasks.py`: the header of a Markdown file, read and written, what is wrong with one, and why a file's
  bytes are no text, which the files of the state repository are read and written with.
- `src/coduck/state.py`: the state repository: where it is, making it, its format, reading the commit on `main`
  with the tips and records of the review refs (`Snapshot.reviews`, `Snapshot.records`), or of a commit a replay
  built (`snapshot_at`), writing one commit as an entry of the log of actions under the write lock, and the history
  of each file (`history`, from a log read by `stamps_of`). `write_many` makes many changes into one commit, each in
  its order on what the ones before it made, and `write` is a batch of one; `applied` and `committed` build such a
  commit without setting `main`, for a transaction that sets it with other refs, as an open does, `part_of` the
  part on `main` of its entry and `entry_commit` the commit of that part from the entry alone. A batch changes files
  that `main` holds and no other: creating a thing is a write of its own. It is the one place the writes of `main`
  and of the comments refs reach the log through (`locked`, `entry`, which `actions.entry` makes, `logged`,
  `unlogged`, `marked`, `applier`, `built_tip`), holds the makers of changes by name (`MAKERS`, filled by
  `issues.py` and `assets.py` as they load, and `change_of`, which makes a change of an entry back) and the applier
  of `main` (`replayed`, which reads every review a change names at its ref as the replay built it,
  `reviews_named` and `with_reviews`).
- `src/coduck/assets.py`: the files attached to things: the name made of a given one (`made_name`, `numbered`), the
  limit, the one commit of an attach through `state.write_many` (`attach`, of the change `attach_change`, whose data
  holds the file's bytes in base64 and the name it chose), the stamps of the newest attach of each
  thing along a commit of `main` (`attached`, `attached_at`, from a log read by `attaches_in`), which the server's
  catalog keeps with its commit, and what the download serves (`served`, `read_served`, `download_headers`, `GUARDS`).
- `src/coduck/issues.py`: products, projects and issues: names, ids and words, titles and texts, the fields of each
  kind, references, `reviews` among them, the board, what blocks an issue, the problems, the views the command and
  the server show, and every change, each made by a maker (`set_value_change`, `create_issue_change`,
  `add_items_change` and the like) that the command, the single routes and `POST /api/changes` all run, each giving
  its data, the maker's name and the arguments that make it again over what it read, which `change_of` makes back,
  and a text merged by lines (`merged_text`), with the catalog a change reads, which a batch
  keeps up to date between its changes by reading again only the files written (`change_catalog`). The catalog
  knows the reviews too: their records read, the refs that are no review this version reads, who names each review
  and the projects it belongs to, and `lookup` names a review as it names a thing. It holds the one comparison of
  addresses (`origin_key`, `one_repository`, `products_for`), `REVIEW_FORMAT`, and the reading of a review's record
  that the catalog and `review.py` share, since `issues.py` comes before `review.py`; also what only the page asks
  for: the search, `GET /api/feed`, the watch, the loops, and the memo of the catalog (`current()`), made from the one
  before after a move (`followed`). The rows and views of issues and projects carry their latest activity, from the
  stamps of the comments refs that `commented` reads with the refs of each request, and an issue's row its projects,
  those whose board holds it, also through its parents.
- `src/coduck/comments.py`: the comments on issues and projects: their refs in the state repository, reading one and
  the refusal of one this version cannot read, the view the command and the server show, the actions, each judged
  (`judged`) and an entry of the log, and the one commit each writes (`built`), which the applier of the comments
  refs builds again (`replayed`), the summary that the page's rows count from, and what the `wait` of issues and
  projects reads.
- `src/coduck/remote.py`: the remote of the state repository: its URL, checked, tested, set and taken away, each ref a
  push or a test took recorded accepted in the log of actions; the fetch (`fetch`) and the taking in with the replay
  (`take_in`), which a join calls too; and the pusher, the server's thread whose turn is the sync, with Try again, the
  view the page reads and the digest of the watch; and `coduck state join` (`join`), the folder of a state repository
  built from its remote and the letter this instance takes there (rules 401 and 408).
- `src/coduck/pins.py`: the reviewer's pins in the pins ref of the state repository: what a commit of it holds
  (`content`), the projects and the views pinned and the issues and reviews starred at its tip, each change of them
  an entry of the log of actions (`entry_of`, made under the lock by `write`), pinned, renamed, unpinned, starred
  and its star taken away, its commit (`built`), built again by the applier of the pins (`replayed`), and the
  watch's digest of the ref (`digest`).
- `src/coduck/watch.py`: `coduck watch`: the refs it watches (`tips`), the commits of those that moved (`changes`)
  or since a time (`since`), the line of a change (`line`) with the fields of its issue or review, the filters, and
  the loop (`run`), whose pause between two reads of the signal, `PAUSE`, and the seconds after which it looks at
  the refs though the signal held, `FALLBACK`, are read from the module at each turn.
- `src/coduck/wrappers.py`: the two commands that run git as the user typed it and then open a review or register a
  clone, `worktree add` and `clone`: finding the new worktree or clone and the product a clone makes; and what an open
  after git or gh shares, which `gh.py` uses too. No module of the server imports it (rule 468).
- `src/coduck/gh.py`: the integration with gh (rule 547), the one module that runs gh. `coduck gh pr checkout`, gh
  run as the user typed it and the review of its branch opened (rules 450 to 455), with the split of CoDuck's options
  after `checkout` from gh's words (rule 525), `gh_on_path`, `pull_base` and `viewed`; `coduck gh pr link`, the address
  of GitHub's form for a new pull request, which runs no gh (rule 527); and `coduck gh pr watch`, which at each look
  runs plain gh twice, `pr list` and `pr view`, each stopped with its group after `GH_SECONDS`, and looks every
  `LOOK_SECONDS`, both read from the module at each turn (rule 528). No module of the server imports it (rule 548).
- `src/coduck/herdr.py`: the integration with herdr (rule 547), the one module that runs herdr, the program
  `HERDR_BIN_PATH` names, else `herdr` on the PATH (rule 530): the marks of the open reviews in herdr's sidebar, one
  round (`herdr marks once`, rules 532 to 534) and the loop that renews them (`herdr marks watch`, rule 535, its
  `POLL_SECONDS` and `RENEW_SECONDS` read from the module at each turn); the review part of a session's status line
  (`herdr marks line`, rule 536), which reads `marks.json` and the session's discussion file alone and runs no herdr;
  and `herdr discuss`, the discussion of one thread in a fork of the review's session or a fresh session of a kind,
  its steps, its names and its opening prompt (rules 539 to 544, `SHELL_SECONDS`). It keeps its files in `herdr/` of
  the state folder (rule 531). No module of the server imports it (rule 548).
- `src/coduck/cli.py`: the command, also run as `python -m coduck`: the table of the commands, `COMMANDS`, the
  things and groups of verbs, `GROUPS`, and the groups of the help, `SECTIONS`, from which the parser is built, with
  a function that adds the arguments of each command and one that runs it. A command of an integration is a row of
  `COMMANDS` under the group named after its program, whose `first` refuses it without that program (rule 549), after
  its usage errors.
- `src/coduck/server.py`: the HTTP server and its routes, with what the watch keeps (`Watch`) and the answer of a
  write (`written`).
- `src/coduck/upgrade.py`: `coduck upgrade` (rules 560 to 574): the two roles (`upgrade`, `handed_over`), where a
  distribution came from (`source_of`), the service found by its file (`service_of`, `servers_agents`), one upgrade
  at a time (`alone`), the migration's empty folder (`empty_folder`), the checks before anything changes and the
  steps in their order (`driven`, `Run`, `steps`), the lines of the steps (`Said`), and `STOPPED_SECONDS` and
  `CONFIRM_SECONDS`, read at each use. It passes uv, git, systemctl and launchctl their own long options. No module
  of the server imports it (rule 576).
- `src/coduck/runs.py`: what a block can run on, the key, the limits, read from the settings, the folders of runs,
  and the runs themselves: SQL through DuckDB's command line program, Python through the driver.
- `src/coduck/driver.py`: the program that runs a Python script's parts inside the interpreter of the run. It
  uses the standard library alone, is started as a file and is never imported by CoDuck.
- `src/coduck/page/`: the page, plain JavaScript modules that the browser loads as they are, with no build step.
  `index.html` links the stylesheets and loads `app.js`, which imports the rest; each file names at its top what
  it takes from the others and what it offers them. `index.html` also names every module in a `modulepreload`
  link, so that the browser fetches them in one round: a new file gets a line there. The mark, a C around a
  ring with an orange bill, is drawn twice: in `state.js` for the top bar, in the page's text colour with no box,
  and in `favicon.svg` for the browser's tab, white on a dark tile.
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
  - `core.js` holds logic without page state (the table of forges, `FORGES`, diff rows, highlighting, Markdown and
    its links, those to a file of a forge among them, read by `githubFile` and marked `gh-link`, with the env field
    `hosted` for the relative
    links of a linked file, those to a file attached, read by `assetOf` under the env field `assets`, and those to the
    address of the page of a product, a project or an issue, read by `thingPage` before the path and marked
    `thing-link`, which open in a tab of their own from a review's text, headers and
    checkboxes, aligned scrolling, copies of drawn diagrams, the reviewer's
    waiting changes laid over the files of the head, the short form of a name, `idOf`, the id of a name or, for a
    review named by its branch, what follows its product, and `conflicts`, the reader of git's markers in a text,
    which gives each conflict its two sides) and offers it as one object, `CoDuck`, also `window.CoDuck`.
    `blocks.js` holds runnable blocks and the `output v1` block, DuckDB's drawn table read into cells and the
    comparison of outputs, reached through `CoDuck`.
  - The page itself: `state.js` (the state, icons, small helpers, requests, the toast, and the addresses of a review by
    its name, `reviewUrl`, `apiUrl`, `threadUrl` and `blobUrl`, which write the name by `nameSegment` as one segment,
    its slashes `%2F` and its colons as they are, and `linkedUrl`, the view of a file of github.com), `list.js` (the
    Reviews list at `/reviews`, on the list pattern of `listbar.js` with the states New for you, Open, Done and All, the
    facets Product, Project and Labels, Pin this view, and the sections Starred and Everything else with the stars of
    their rows and their labels that add themselves to the filters, and `keptBy`; how many reviews are new for you
    (`newCount`), which the count on the Reviews tab shows and New for you keeps with no other filter, the one test of
    what is new for you that both read, New for you shown in place by a plain click on that count (`showNew`), and the
    keys of the list), `review.js` (reading and writing a review, its first line with its star and the mark of the
    relation and no id, the tab row with its steps and the words of the last one, its head of two lines: where the
    review belongs, the product and the entries of what names it (`whereEntries`), the first two and "+N", and where it
    lands, the repository, the branch and the base, with who opened it and the commits, each line fitted to its width in
    the order of its rules, the titles cut by widths it sets (`fitWhere`, `fitLands`), the focus on a control of the
    head or of Part of kept through a redraw and a fit, or given to the next control (`holdFocus`); the sentence of the
    relation on a
    line of its own with Record this head, the line of no clone here, the words beside Done while the view says it would
    be refused, a change of the description held back, on its card, the line of its own held actions, read from
    `S.held`, every held entry as the page read it last, read again when the watch's `held` moves, and the notice of
    drafts on a review done elsewhere, the order of the files, the tree's (`treeOrder`), which the cards and Overview's
    list follow, the Overview and its column, whose sections each carry `data-sec` in the order notes, yours, labels,
    about, files, threads, commits, with the labels there alone and About this review, which never folds: Part of, Code
    here, Change base, Change the product and Copy name; the notes, the dialogs, the redraw that keeps the reader's
    place), `files.js` (Files changed: cards, tree, diff, folds, rendered and split views, diagrams, and Comment on the
    file; the bars of the cards, which give way as room runs out (`fitBars`, again whenever the files column changes
    width), Viewed and the marks of files viewed, kept in the browser's local storage as `coduck.viewed.OPENING` by the
    two sides of each file, and the file in view, which the tree marks and `v` acts on (`inView`); and All files, the
    tree over the head's listings, read one folder at a time and kept by head in the page's memory alone, whose files
    open as cards with every line; and `blobHtml`, the body of a file read only, which `linked.js` draws with too),
    `threads.js` (threads, those on a file as a whole among them, composers, drafts, Post all, and the pieces that
    `comments.js` draws with too: the shell of a message and its time, the line of a resolve or a reopen, the lines an
    outdated thread was written on, the numbers of a thread's messages and the head of a thread that folds, `foldHead`),
    `edits.js` (edits, what waits on a file and the editor of a whole text, which becomes the mending editor of the
    description where a save met another change of the same lines, with git's markers in its text, each conflict's two
    sides in its preview and Save off while a marker line remains, and mends a held change of the description,
    `mendHeld`), `runs.js` and `picker.js` (running blocks: the runs; what a block runs on and its dialogs),
    `actions.js` (what each control does), `app.js` (the events, the one listener on every page that opens the view of a
    linked file, those on every page of a paste, a dragover and a drop in a box of a text of the state repository, the
    keys of a review and moving through its changes, threads and files, the poll, the start, and which view an address
    starts).
  - The top bar and the pages of products, projects and issues: `things.js` (the requests to the routes of the state
    repository, their answers kept until `main`, the reviews, the comments or the pins move, the writes, `changes`, many
    changes as one commit, `attach`, the upload of a file, which is no write, so that the watch goes on while the file
    is sent, the watch that polls `/api/state/watch` twice a second while the tab is shown and every three seconds while
    it is hidden or the watch is lost, one request at a time, and tells the views what moved, the watchers of the signal
    (`watchSignal`) that the signal moved, and those of a lost watch (`watchLost`) that it has not answered for five
    seconds and that it answers again, the reads and writes of the remote, which follow the watch's `remote` alone and
    make no view read again, the held actions, which no read keeps, with their writes (`held`, `retryHeld`, `dropHeld`,
    `heldToDrafts`), a read of them or of the state repository that failed being read again at the next answer of the
    watch, the pinned views of Issues and of the Reviews list and the stars of issues and reviews (`stars` and `star`),
    which follow the pins, and `viewHref`, the address a view opens, `drawn`, which resolves once every view has drawn
    what the page read after the last write, and the addresses of things; a review is a kind there, whose rows are the
    listing, each read of the reviews numbered as it is sent, so that one sent before a read kept already is dropped
    and an older listing never replaces a newer one (`listing`, `listed`), and whose product and labels are written as
    a thing's fields are), `router.js` (the table of addresses, `/`
    Home, `/reviews` the Reviews list (and `/` with a query of 1.2.0, which it replaces with `/reviews` and that query),
    `/reviews/NAME` and its threads and files and `/linked` among them, and a name given by its id or its words turned
    into the full name, or the notice that none or several fit), `shell.js` (the top bar with the mark, the tabs
    Reviews, Projects, Issues and Products, the count of what is new for you on the Reviews tab, a link of its own drawn
    and changed in place from the listing (`drawNewCount`), and the counts of the inbox and of the settings from `GET
    /api/feed`, the settings menu with the row of the remote, which names the state repository, and the row Held back,
    the notice under the bar, one at a time, that of held actions before those of the remote, and the remote's dialog
    with the state repository's name and the lines of the last push, the last fetch, what waits, what is held and the
    size of the log, which follow the sync while it is open (`syncLines`), the mark of a lost watch left of the search
    (`drawLost`), the search, the keyboard shortcuts dialog with `?`, the keys of the page shown, and Escape, which
    closes the shell's own popovers first and leaves a key that an input method composes to it), `way.js` (the way back:
    `record` and `opens`, the origin a view keeps when one of its rows opens a thing, `drawWay`, the line of an issue's
    and a review's page with N of M, or the thing's own place alone where the origin's rows do not hold it or there is
    none, a review's own place following the first of what names it (`firstEntry`), an origin of a shape this version
    does not read counted as none, `taken`, the return that the view at its address takes once, with the label of the
    line it left, to bring its row back in that list, and `here`, the thing the page shows), `ui.js` (every piece the
    views share, as pills, chips, heads, rows, the problem box and the labels editor, the pill of a review's state with
    the mark of how the code here stands to the recorded head (`pill.review` and `RELATION_WORDS`, the words the
    review's first line shares), an open review's small link `chip.reviewLink`, and every shared behaviour: menus, a
    menu under a rectangle of the window in the place of its control (`menu` with `o.at`), finders and pickers, the
    picker of reviews among them, a finder that swallows the second press of a double click on the choice it closed,
    dialogs, toasts, the editors of a title and of a text, the button Attach of every box of a text of the state
    repository, the review's among them, and the files it attaches (`attachButton`, `attachFiles`, `pickFiles`), `swap`,
    which puts text into a box so that the box's state follows, `keepPlace`, which keeps the reader's place through a
    redraw, and `keepScrolls`, which keeps what scrolls on its own, a table sideways and a zoomed text, Preview and Zoom
    (`previewButton`, `zoomButton`, `zoom`, `zoomedElement`), the `data-do` dispatcher, `commit`, the one writer of many
    changes as one commit with its message and its Undo, and `inTurn`, the one turn such writes share, which ends when
    the page has drawn the write), `issuefinder.js`
    (the finder of issues that `#` opens at the caret of every box of a text of the state repository, which every page
    loads through one import of `app.js`: `BOXES`, the boxes it works in, `queryAt`, where typing opens it, `ranked`,
    its rows, `caretRect`, where it stands, and its listeners on the document), `listbar.js` (the list pattern: the
    search field, the bar with its states, toggles, filter menus and sort, the facets in a panel at the left that folds
    (`listFacets`), the sections Starred and Everything else with their pagers (`listSections` and `pageOf`), the
    filters read from the address or from a view's query and written to the address, `queryOf`, the query of the address
    that a pinned view keeps, the bar's `tail`, Pin this view at its end for Issues and the Reviews list (`pinnedViews`,
    which keeps the views read before while a read fails, `viewsOff`, why the controls of a view are off then,
    `pinnedOf`, which finds the view whose filters are those shown, `viewPin` and `viewPinClicked`), the unpin of a view
    with its Undo (`viewUnpin`), the pencil of a view and the dialog that renames it (`viewPencil` and
    `viewRenameClicked`), which Home and the head of a list at a pinned view share, the counts, the cursor of `j` and
    `k`, the rows checked of each bar, Select all and the action menus, and `selectAll`, the one place that draws an
    open action panel again from the rows checked now, or closes it), `board.js` (a project's board in its two layouts,
    its filters, Accept, Accept all, Add issue, the drags of rows and cards, Shift+J and Shift+K, and each issue's open
    reviews from the listing, on its line and its card), `comments.js` (the comments on an issue or a project wherever a
    view shows that thing, on the page of an issue, on the tab Brief of a project and in the preview of the inbox: the
    section of the comments, the threads and composers under the blocks of the text, the fold of a resolved thread, kept
    for the page's life in `unfolded`, and of an open thread, in `folded`, and of a long text, the thread an address
    names, the words not sent, and the marks of open and waiting threads on rows and cards), and one module per view:
    `home.js` (Home at `/`, with
    `home.css`: the pinned projects as cards, a list for each pinned view, whose head unpins and renames it, and the
    other open items, each starred first and five at a time; a view's list is what `keptBy` of `issues.js` or of
    `list.js` keeps, the code by which each list keeps its own rows, so that the two cannot differ), `issues.js` (every
    issue outside the inbox, on the list pattern as the Reviews list is, each in one line by `issueLine` of `ui.js` with
    its star, `star` of `ui.js`, whose clicks every view that draws one hands to `starClicked`, and its labels that add
    themselves to the filters), `issue.js` (with its column, the labels first, its Reviews and its star, the origin a
    row of its sections records and the row the way back marks there), `inbox.js`, `projects.js` (with the pins),
    `project.js` (with its tab Reviews and the issues on the board that name each review), `products.js` (the list and
    one product, with the counts of their open reviews from the listing, by the product the Product filter of the
    Reviews list keeps a review under), `problems.js` (with the reviews CoDuck cannot read), `held.js` (the actions
    written here that did not land, at `/held`, a card each with Try again, Drop and its question, and Back to drafts,
    styled in `problems.css`; a page, so that nothing on it closes by accident) and `linked.js` (the view of a linked
    file at `/linked`, which reads once, when it opens, and goes on to a review's file or to github.com in its own place
    in the history).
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
    of the views, and the modules of the top bar and of the other pages may hold none (see "Things that are easy to
    get wrong"). `core.js` and `blocks.js` import each other: `core.js` puts
    `blocks.js`'s functions into `CoDuck` while it loads, which works because `app.js` is the one way in. Load
    nothing of the page from another starting point, and add no such value that reads a file later in the order.
  - The stylesheets, joined in the order `index.html` links them, are one cascade: `style.css`, `files.css`,
    `threads.css`, `dialogs.css`, `list.css`, `runs.css`, then those of the top bar and the other
    pages, which come last: `shell.css`, `ui.css`, `lists.css`, `board.css`, `issue.css`, `inbox.css`,
    `projects.css`, `home.css`, `products.css`, `problems.css`, `comments.css`. `style.css` makes `body` the column
    that holds the top bar above `#app`. A new stylesheet must be linked, and where it stands in that order decides
    which rule wins.
- `src/coduck/SKILL.md`: the skill for agents, shipped in the package.
- `docs/`: the pages of the documentation, one Markdown file each, `index.md` among them, which stay at the root so
  that GitHub Pages publishes them from the branch. Each starts with `# TITLE`; a link between pages names the other
  page's file, a link to the README or to `deploy/install.md` names its path in the repository, as
  `../README.md#quickstart`, and no page holds an address of the repository on github.com, since the pages ship in
  the package, where `tests/oracle/test_names.py` refuses the account it names; a picture, in `docs/pictures/`, says
  in its alt text what it shows, since it does not ship (rules 521 to 523).
- `src/coduck/docs/`: for each page of `docs/`, the file link `NAME.md` to `../../../docs/NAME.md`, which the build
  follows into the wheel and the sdist and `coduck docs` reads, and nothing else; `tests/test_docs.py` holds every page
  to its link and every link to its page, and `tests/test_deploy.py` the installed package to each page's text.
- `deploy/`: the user services of the server and of the marks in herdr (`coduck.service`,
  `coduck-herdr-marks.service`), the launch agent of the server, the install and upgrade steps, and the backup script,
  which backs up every state
  repository of the machine by `coduck state backup DIR NAME`, `default` into `FOLDER/state/` and each other one into
  `FOLDER/state/repositories/NAME/`, as the state folder holds them, whichever is current.
- `tests/oracle/`: the tests that state the behavior CoDuck must have, one file per group of rules. `tests/`: tests of
  the implementation. `tests/gitfixtures.py` builds the temporary repos. `tests/statecases.py` is the table of names,
  words, titles, headers as read, header writes, lookups, boards and the broken set; `tests/statefixtures.py` builds
  state repositories. `tests/storedfixtures.py` reads the message of a commit CoDuck writes without the line of what its
  action was made over and without its `Action` trailer, checking the form of both, so that a test pins the rest of a
  message, and records a review's head by the explicit action of the server. `tests/reviewcases.py` is the table of the
  names of reviews: the names titles give, the letters of migrated ids, lookups, the next id and records of format 7
  with the records of format 8 that `to_8` makes of them. `tests/namecases.py` is the table of the names of reviews by
  their branch: names with their product, branch and round, the names of before and texts that are no names, the
  branches git takes and those it refuses, which `tests/test_names_more.py` holds to `git check-ref-format` itself, the
  refs of names and the refs no name maps to, and the round a new review takes. `tests/migrationcases.py` holds the
  forms of epic and task files, links, map files and the remotes that fit a product's origin, which the tests of the
  migration read, and `tests/filecases.py` the cases of a thread on a file as a whole following its path.
  `tests/pagefixtures.py` holds what the tests of the pages of products, projects and issues share: a Chromium of each
  test's own and a tab that fails the test on any error the page raises, the example state, the state of 500 issues, and
  the helpers that find the `data-cd` hooks. `tests/listcases.py` is the table of the list bar on Issues, and
  `tests/boardcases.py` the table of a project's board in its two layouts. `tests/machinecases.py` holds the tables of
  the model's machines, which its tests read with no repository: the relations of two commits, the next step of the sync
  of one ref with its transitions, and reviews made write by write, each with the state the review machine must read
  after each of its commits. `tests/landingcases.py` is the table of the landing rules of the model: for each kind of
  write of a review, a part and the review as it is where the part would apply, with what its rule answers; the sixteen
  combinations of the branch relation and the state relation for an approval and for a done; the merges of a
  description; the refusals of the requests; and a replay after a done, each part judged as it was made and as the
  replay built the review. `tests/entrycases.py` is the table of the same writes made with the commands and the routes
  on one machine: each case names the row of `tests/landingcases.py` it stands for, whose verdict and words
  `tests/oracle/test_review_entries.py` holds the write and the entry it leaves in the log to. The tests' client
  approves as the page does: `Server.post_all` with the verdict approve sends as `showed` the values the view of the
  review gives (`showed_of` in `tests/conftest.py`), read just before it, `Server.approve` sends the values a test
  chooses, or none, and `storedfixtures.approval_over` gives what an approval made in the test's own process with
  `review.post_all` is made over. `rival_git` in `tests/conftest.py` lets a rival command run just before a write's
  first ref update; since the writer holds the one write lock, the rival moves the refs as a hand does, through a state
  folder of its own with its own lock and log, and a test that holds the lock itself takes it as every writer does,
  `actions.locked()`. A test that compares the state folder or every ref before and after a read first waits with
  `Server.settled()` until the pusher has nothing left to record, since an accepted push writes the log, the signal and
  the copies after the write was answered; and a fixture that makes the state repository anew takes its log away with it
  (`statefixtures.started_over`), as a person who starts over does. `tests/readycases.py` is the table of the remote
  branch a ready signal checks, rules 456 to 458: what the caller read in the clone (the remote `-o` names, the remote
  the record names, the branch's upstream and the remotes whose branch holds the approved commit), with the remote
  `model.ready_remote` chooses and whether the record follows it, or the words of the refusal. A test that gives the
  ready signal first sets the clone's record of the remote branch with `gitfixtures.pushed`, as a plain push leaves it,
  since the signal is refused until a remote branch holds the approved commit and CoDuck never pushes.
  `tests/gitstarts.py` is the one stand-in for git of the tests: first on the path of a command or a server under test,
  it notes each start of git with its process id, its parent's and its arguments and then becomes git as that same
  process, as it was asked, or refuses the one git command a test names (`Starts.refuse`); and it counts the starts of
  one process in one operation, which `tests/oracle/test_git_starts.py` holds to the bounds of rule 429; it counts a
  server's starts on a server whose pusher's thread does not run, so that they are the route's alone.
  `tests/ghfixtures.py` is the stand-in for gh, the only gh a test runs (rule 455): an executable `gh` in a folder of
  the test that notes each start with its arguments, its folder, its variables of gh and what it could read of its
  standard input; refuses an option `gh pr checkout` does not take, as gh does, and prints gh's help for its `-h`;
  answers `pr checkout` and `pr view` of the branch from a scenario by running git alone on the test's folders, and
  `pr list` and `pr view` of a number from files it reads at each start, so that a test changes them while
  `coduck gh pr watch` waits (rule 529); and ends with 64 for anything else. Behind it the PATH of the command holds a
  folder with a link to git and nothing else, and `isolated` in `tests/conftest.py` takes gh's tokens out of every
  test's environment and points `GH_CONFIG_DIR` into its home. A test of the wait of `coduck gh pr watch` starts the
  command in a child Python that sets `gh.LOOK_SECONDS` to 1 first (`ghfixtures.watching`); the package holds no
  variable of the environment for it.
  `tests/herdrfixtures.py` is the stand-in for herdr in the same form (rule 546), the only herdr a test runs: an
  executable `herdr` in a folder of the test that notes each start with its arguments and what it read on standard
  input, answers `pane list`, `agent list`, `tab create`, `agent start`, `agent prompt` and the reports of a pane's or
  a workspace's metadata from files the test changes, refuses or answers any step as a test asks and ends with 64 for
  anything else, with git alone behind it on the PATH; beside it a stand-in for the server's listing,
  `/api/reviews` and `/api/version` on 127.0.0.1 at a free port, the readers of what the marks reported and of the
  pieces of a status line, and `watching`, which starts a command in a child Python that sets the constants of
  `coduck.herdr` first, as a test of a loop needs. `isolated` takes every `HERDR_` variable out of every test's
  environment, so that a run inside herdr never reaches the real one. `tests/latencyfixtures.py` holds what the tests of
  latency and of the batch of cat-file share besides it: when a process has read git and waits for its next look
  (`settled`, from the log of `tests/gitstarts.py`), and the signal of a change as the state folder holds it.
  `tests/latencypage.py` holds what the page tests of the poll and of the draw of a write share, rules 487 to 490: the
  tab hidden and shown again as a browser hides it, the page's own clock paused and moved on while its requests run,
  what the page asks of the server counted by path with what waits for its answer, a watch kept from answering, and what
  the page draws and toasts as it draws it. `tests/heldpage.py` holds what the page tests of held back actions and of
  the remote's sync share, rules 466 to 472 and 483 to 486: a review that the first of two instances on one remote
  opened and both hold (`served`); writes the second makes while it is cut off from the remote over what the first
  changes meanwhile, so that its replay holds them back for real (`held_back`, and with it `notes_held` and
  `resolve_held`); one instance alone on a remote it can be cut off from (`alone`), and a Try again of its server whose
  fetch alone cannot reach the remote (`fetch_failed_alone`); and the hooks of the notices under the app bar, the
  settings, the page `/held` and the remote's dialog. `tests/newpage.py` holds what the page tests of the top bar of
  1.7.0 and of New for you share: the count on the Reviews tab and a tab of the bar by its hook, the count's tooltip, a
  listing of many reviews new for you, and some that cannot be read, made from the first review the server lists, and
  a mark that a page was not loaded again. `tests/entryfixtures.py` holds what the tests of the entries of
  `main` and of the comments refs share: a state repository whose remote no push reaches, so that every write stays
  pending in the log of actions, its copy of `main` at its first commit; a commit of `main` another instance made,
  brought in under `refs/incoming/`; another instance in a state folder of its own, whose comments ref comes in the same
  way; and the replay and the entries held back, read through `tests/logfixtures.py`. `tests/logfixtures.py` holds what
  the tests of the log of actions share: the log's records read, written and damaged as rule 384 frames them; the copy
  and the incoming ref of a ref, which a test moves by hand as a fetch would, with the commits another instance made;
  the replay run in a process of its own with every module of the command loaded, so that each family of refs has its
  applier; the check that every local ref is its copy with the pending parts applied, rule 383; and a stand-in for git
  on the path of a process under test that notes each ref it moves, with a copy of the log as the move starts, and stops
  that process by a kill just before or just after a ref move, or holds it there, so that a test reaches every place
  between a record and its mark. `tests/syncfixtures.py` holds what the tests of the sync share, rules 386 to 398 and
  430: two instances of one state repository on one remote, a bare repository of the test's folder (`pair`), each with a
  state folder of its own, a clone of the reviewed repository and a git first on its path that notes each fetch, push
  and ref update and cuts the instance off from the remote while its URL stays set (`offline`, `online`), and a server
  where a test starts one, whose limits, the pace of the fetch among them, are set on the modules before it reads them
  (`Pace`); the wait until an instance has nothing left to do with the remote, every ref its copy, its incoming ref and
  the remote's alike (`at_rest`, and `turned`, which asks for a turn by Try again first); and what two instances read of
  a review, of `main` and of a comments ref (`reads_alike`). Since a turn of the server records a head that moved ahead
  (rule 354), a test that commits on a review's branch and then approves it or marks it done with no write of the
  author's between records the head first (`syncfixtures.head_first`), and one that reads a review's record after such a
  commit while a server runs moves the branch as no turn records it, behind its recorded head or rewritten, or starts
  its server with `syncfixtures.ASKED`, whose turns come only when something asks for one. `tests/synccasefixtures.py`
  holds what the cases of two instances that meet share beside it: the entries an instance made since a moment, by their
  action ids, which a rewrite of its log does not lose (`known`, `made_since`); the action ids each ref of the remote
  carries; the promise of the sync, that every write landed once or is held back with exactly its words, that nothing
  waits, and that both instances read alike (`promised`); and the stopper of `tests/logfixtures.py` put in front of an
  instance's own git (`stopper_of`, `stopped_server`), so that its server can be held at a ref move while it reaches the
  remote only through the git that can cut it off. `tests/joinfixtures.py` holds what the tests of joining a state
  repository and of the letters of its instances share: another machine, a state folder of its own that `coduck state
  join` and the commands of the test run in, read for the folder, the letter and `current` that a join leaves there; the
  first instance, the test's own state folder, whose state `coduck state remote set` pushed to a bare repository of the
  test's folder; a remote made by plumbing; and the commits that take a letter, `make instance LETTER`. A test of a stop
  of the join kills it with the stand-in for git of `tests/logfixtures.py`, which watches its fetch, its push and its
  ref moves there. `tests/repositoryfixtures.py` holds what the tests of the state repositories of a machine share: the
  folder of each in the test's own state folder, the state folder itself for `default` and `repositories/NAME/` for
  every other; a second state repository made there by the layout of rule 405, with its remote's URL and its letter
  where given; what `current` holds; every file of a folder with its bytes and its times, so that a test tells that a
  command wrote nothing there; and the lines `coduck state list` and `coduck state switch` print. A test that makes
  another state repository current makes it in its own state folder and runs `coduck state switch` there alone.
  `tests/pinsfixtures.py` holds what the tests of the pins share, rules 415 to 419: what the pins ref holds, read from
  it, with the text and the subject of each of its commits; a commit made on it by hand, its tree `pins.json` alone or
  one given, and the ref taken away by hand, each moving the signal as another CoDuck process would; the words of pins
  this version cannot read and the digest the watch gives them; a restore from a backup's bundle as `deploy/install.md`
  says; and what a server answers of the pins, the views and the stars. A test that needs pins of a version before
  1.5.0, or pins a hand left, writes them there with `written`, since this version reads no pins file but in its
  migration. The helpers of `tests/gitfixtures.py`, `tests/statefixtures.py` and `tests/remotefixtures.py` that move a
  ref of the state repository by hand stand for another CoDuck process, and move the signal of a change as it would
  (`gitfixtures.move_signal`, `update_ref`); a test of the fallbacks that find a move by hand makes its moves within
  `gitfixtures.by_hand`, and a move a test makes with git itself moves no signal. `gitfixtures.refs` with no prefix
  lists every ref but those of the remote's side, `refs/fetched/` and `refs/incoming/`, which move whenever a push is
  accepted; a test that means them names a prefix, as `refs/`.

## The specification

The tests in `tests/oracle/` are the specification. Changing what one of them expects is a change of design:
propose it to the maintainer, and do not make it to get a test to pass. When the work meets a case that no test
decides, stop and bring it to the maintainer with a recommendation.

Docstrings cite rules by number, such as "Rule 5". The rules are in `plan.md`, the maintainer's untracked notes on
the design, present in some checkouts; when it is there, read the rule and the tests it names before you change the
code under it. `plan.md` also holds the history of the design, and parts of it no longer hold: CoDuck no longer
merges, for one. Where it differs from the code and the tests in `tests/oracle/`, the code and the tests hold, and
the difference goes to the maintainer.

## Checks

```sh
uv run pytest -q -n 12
uv run ty check
uvx ruff check
```

All three must be clean before a change is ready. The suite takes about three minutes with twelve workers and
about half an hour one test at a time (`uv run pytest -q`); every test has a home folder, a repo and a server of
its own, so they run side by side. A test that fails only when run in parallel is run alone before it is called
flaky: a failure that depends on load is worth knowing. The page tests drive Chromium through Playwright; where it is
missing, `uv run playwright install chromium` fetches it. Each change of code gets a test that fails without it.

The suite runs on Linux and on macOS, and CI runs it on both, every night on `main` and by hand
(`.github/workflows/tests.yml`). `tests/system.py` is the one place that asks the system about processes and sockets:
`/proc` on Linux, `ps` and `lsof` on macOS, so a test that needs such an answer calls it and reads no `/proc` itself.
The tests that need systemd's user manager or a DuckDB release are skipped where the machine has none, as on macOS.
Chromium needs system libraries on a fresh Linux machine, which `uv run playwright install-deps chromium` installs; on
macOS `uv run playwright install chromium` is enough. The tests that build the package offline find the build backend
only if uv's cache holds it: one `uv build -o SOMEFOLDER` outside the tree fetches it. The tests of `coduck upgrade`
install each released version from its tag `vX.Y.Z` of this repository, from `v1.6.0` on, so a clone without its
tags fails them, and the workflow checks the repository out with its whole history and its tags (rule 577).

The suite keeps what every test wrote until it ends. With ten workers it took 1.5 GB of temporary space on macOS and
3 GB on Linux, and about 24 minutes on a MacBook with an M3 Max and 6 minutes on a 12 core Linux machine, where the
page tests could not start Chromium. Where `/tmp` is in memory and small, point pytest's base temp option, `basetemp`,
at a folder on disk (`uv run pytest -h` names its flag).

The tests of runs use stand-in programs for DuckDB and `uv` (`tests/runfixtures.py`); the ones that need the real
thing run when the machine has it and are skipped with a reason otherwise: DuckDB 1.5.6 and 2.0.1 under
`~/.duckdb/cli/` in the real home, and for a run specification what `uv` holds in its cache. No test fetches or
builds anything, and after every test nothing of a run may be left: no process, no scope, no folder.

After every test, every review ref the test left in a repo must be valid in the schemas of its format, those of the
state repository and those an older version left in a clone alike, every comments ref in the schemas of comments of
its format, under `src/coduck/stored/comments/`, every pins ref the one of rule 415, `refs/coduck/pins/home`, whose
tree holds `pins.json` alone in a format CoDuck reads, and nothing may be kept where it does not belong: no review
of format 8 or later in a clone, and no ref under `refs/coduck/` of the state repository that is no review, under
`refs/coduck/reviews/` or `refs/coduck/branches/`, no comments ref and no pins ref (rule 415). A test that writes an
invalid review or comments ref on purpose opts out by name, in `INVALID_ON_PURPOSE` in `tests/conftest.py`, and one
that leaves pins this version cannot read in `UNREADABLE_PINS_ON_PURPOSE`.

The tests run in a home and a state folder of their own. When you try CoDuck by hand, do the same: set
`XDG_STATE_HOME` to a scratch folder, work in a scratch repo, and run the checkout's own command there by its full
path, `<checkout>/.venv/bin/coduck`, which `uv sync` makes; start the server with its `server run -p 0`. A bare
`coduck` is the installed release, not this checkout, and so is a server that runs as the service. Without the
scratch state folder, a command writes into the real state repository: an open makes a review there, which the
server pushes to its remote. Run `coduck state migrate` by hand from a folder inside no git repository, or it brings the
reviews of the repo it runs in along.

## Rules on text and form

Tests enforce these, except where a line says otherwise.

- **No double hyphen** anywhere in `src/` and `tests/`, in code, comments, CSS, JavaScript or text. The exceptions:
  string literals that are no docstrings in `src/coduck/git.py`, `src/coduck/wrappers.py`, `src/coduck/gh.py`,
  `src/coduck/herdr.py`, `src/coduck/upgrade.py`, `tests/gitfixtures.py`, `tests/ghfixtures.py` and
  `tests/herdrfixtures.py`, which hold the arguments passed to git, gh, herdr, uv, systemctl and launchctl
  (`PASSED_ARGUMENT_FILES`, rules 547 and 576); the two lines of three hyphens around the front matter of `SKILL.md`;
  and the vendored
  libraries. In `deploy/` and in the pages of `docs/`, another tool's long option may stand in a command line inside
  a fenced `sh` block, and in `deploy/` in a line of a shell file that is no comment, when the paragraph just above
  the block, or the comment just above the line, holds the words "long option" and says why; `tests/hyphens.py` holds
  that one check for both (rule 575). Build such a string in a test as `"-" * 3`.
- **`README.md` and this file** are checked for double hyphens by no test: hold them to the same rule by hand.
  Write Markdown lists where a table would need a row of hyphens, and describe a header's lines of three hyphens in
  words.
- **The command has no long options.** Options are single letters or plain words, and help is `-h` only. What
  follows `add` in `coduck worktree add` is git's, and what follows CoDuck's options after `checkout` in
  `coduck gh pr checkout` is gh's, from the first word that is none of them and no value of one (rule 525), passed as
  given, long options among them.
- **The page's test hooks** are `data-cd` attributes. Keep them when you change the page, and give a new control
  one.
- **Headers are read twice**, by `tasks.py` for the command and by `core.js` for the page, and both are tested on
  the table `HEADERS` in `tests/statecases.py`. Change the two readers together, with a case in the table.

## Things that are easy to get wrong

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
- Every git call goes through `git.py`, which runs git with hooks and replacement objects off and a pinned diff
  format, so that a repo's own configuration cannot change what a review reads or writes, and with
  `core.fsync=committed,reference` and `core.fsyncMethod=fsync` (`git.DURABLE`), so that the objects and the ref files
  it writes are durable; `git.update_ref` and `git.transaction` then make durable the folder of each loose ref they
  moved and each folder git made on its way to it (`git.settled`, `git.standing`), rule 381, and fail with
  `git.NotDurable` where one cannot be. The one exception is
  `git.passed` and `git.clone_passed`, which run the user's own `git worktree add` and `git clone` as typed, with the
  user's hooks, settings, environment and terminal; read nothing from their output. Do not call git from another
  module.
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
- The repository the page names for a review's branch (`review.branch_repository`) comes from the record first, its
  `remote.url`, its `origin` and its `found.url`, and only where the record names none of them from the clone's
  configuration, the remote of the branch's upstream whatever branch it tracks there (`review.upstream_remote`, where
  the ready signal's `upstream_of` takes only a branch of the same name) and then its remote `origin`, else the
  clone's folder. That configuration is read once in the operation, so the view of such a review starts at most
  one more git than a review whose record names an address, and it keeps nothing between requests. A URL of the
  clone is given without its credentials; those of the record were stored so.
- What a command stores never comes from the word typed. The five writes to a review that go through `review.act`,
  `review text`, `review comment`, `review reply`, `review resolve` and `review reopen`, store the word that `stores`
  of their row in `cli.COMMANDS` gives, the word 1.5.0 stored (`review text` stores `describe`), and every other write
  of a review stores the word its own function in `review.py` names; a verb of an issue, a project or a product takes
  its kind from its row; and the folders of the state repository stay `issues`, `projects` and `products`, so that a
  review written by one version reads the same on the other.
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
- The tree route, `GET /api/reviews/NAME/tree`, reads one tree object of the head it names, in the clone, without
  asking whether the review had that head, as `/file` reads the span it is given, and writes nothing. It reads no
  blob, so it cannot tell a binary file; the card a file opened from the tree gets is a card of rule 88.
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
- Threads are given in the order they were opened, by the commit that added each one's log (`review.opened_threads`,
  one `git log` of the review ref), those that one commit adds, as a Post all does, in the order of their ids, which
  are random. `review show` and the page read that order and keep it; never sort threads by their ids or their times.
- Reviews written by older versions are migrated, not read differently. What an older version wrote and the
  current format still allows stays as it is: the states `merged` and `closed`, events without a `role`, edits
  without a `change` field, drafts without a time, the event `project`. A migration adds a commit; it rewrites
  nothing in a thread's log or in the ref's history, and the move into the state repository copies the chain whole,
  so its opening commit, by which the drafts and the page's marks of what was seen are kept, stays. The step to
  format 3 turned the note of a done review into a note. The step to format 6 moved the refs: the commit of each
  review, then one transaction for all the reviews of a repo that creates each ref under the new name and deletes
  the old one. A commit written before it keeps its `Redline` trailer, which nothing reads: no version trailer is
  read back.
- The form of a runnable block and of an output block is read by the page alone (`blocks.js`), on the table of cases
  in `tests/outputcases.py`; the server never reads Markdown for it. It returns the fields of an output's header
  and the text, and the page writes the block. Change the form with a case in the table.
- An output stands alone and proves nothing: CoDuck never marks one as stale or as verified, and anyone may write
  one by hand. Do not add a check that ties an output to its code.
- A run is stopped by its process group and its scope, asked first and killed after a grace period. Never wait on
  a process, a pipe or `systemctl` without a bound, and never let the end of a run skip its bookkeeping: a run
  that reads as going for good holds one of the two places.
- Never configure a fetch that writes into `refs/coduck/` of the state repository: with pruning on it deletes every
  review and comments ref the remote lacks. CoDuck itself never fetches into it. The migration's fetch from a
  clone's path stores no ref and turns pruning off by its option, since a user's `fetch.prune` would apply; its
  fetch of the state repository's remote (`git.fetch_refs`) names its refspecs on the command line, into
  `refs/incoming/`, with the same options and with git's option that sets aside every refspec of the
  configuration.
- Build a state tree with `git.tree_with`, never `write_tree`, which writes every file with one mode and would turn
  a link or a submodule that a hand commit added into a plain file. `tree_with` writes a path at any depth, keeps
  every other entry, and refuses, writing nothing, a folder on the way that is no folder and a path that holds
  anything but a plain file.
- The first word of the subject of every commit CoDuck writes on `main` of the state repository names its action,
  one of `state.ACTIONS`; a commit made by hand may say anything. A change of many things has one action, so the
  joined subjects of its changes start with that word too. The first word of a commit on a comments ref is
  `comment`, `reply`, `resolve` or `reopen`, or `migrate` for the migration's step to format 2, and no such commit
  is ever made on `main`. The first word of a commit on the pins ref is `pin`, `unpin`, `rename`, `star` or
  `unstar`, the kind of its entry, the migration's included, which brings a pins file of before in as pins.
- The page writes no header of a state file: the server does, through `tasks.with_field`.
- Every command reads the screen names, and the server and the runs every setting, through `common.settings`,
  never in the clone or the folder they run in; the commands of the state repository that write nothing leave `-n`
  unread. Whether a command reads the screen names at all, and so refuses to run while they are equal, is `names` of
  its row in `cli.COMMANDS`: `docs/reference.md` and `deploy/install.md` name the commands that read none, and
  `tests/test_command_line_more.py` holds both lists and the commands themselves to the rows.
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
- A composer of comments belongs to one thing, and in it to one place: a new comment, a reply to a thread, or the
  lines of a passage. Its identity holds the thing: its element, field and buttons carry `data-thing` (`KIND NAME`)
  and `data-key`, its field's `data-keep` is `cmp KIND NAME KEY`, and its field is looked up by that identity, so
  that the press-once rule, `keepPlace` and a post on one issue never take the composer of another for its own,
  also where the inbox's preview moves from one issue to the next.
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
- A new action on many things goes through `commit` in `ui.js` and `POST /api/changes`, one change per row: one
  commit, its message, its Undo and its turn. Never write many things by a loop of single writes.
- An Undo, and every inverse change, is built from the answer of the write, the results' `wrote`, `was` and `items`
  and the `over` the forward change carried, never from a read: a read can be of another commit than the one the
  write made. It inverts only the changes that wrote, in the reverse order, each over what the write left.
- A lock on a control, and the turn of a pick or a move, ends when the page shows the result (`drawn()`), not when
  the server answers: a second pick before the rows are drawn again would act on rows as they were.
- A page test waits for what a request brings before it reads the page: a view draws once its reads have come
  back, the counts of the inbox and of the settings once `GET /api/feed` has, and the count of the Reviews tab once
  the listing has. Read a row, a count or a notice through `expect`, which
  waits, never at once after `goto` or a click.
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
- A message of a thread on a file as a whole shows a suggestion block as code (`renderBody` with `asCode`), with no
  Apply, and the server refuses to apply one: the thread has no lines to replace.
- The way back keeps nothing on the server: the origin and the return live in the tab's session storage as
  `coduck.origin` and `coduck.return`, which only `way.js` reads and writes. A view records only when one of its rows
  opens a thing, through `opens` on its root, which sees the click before the browser follows the link, or by
  `record` just before it sets `location.href`; it records the names of every row of that row's section, all its
  pages, from its own state, never the rows of one page, and none of a row that leads nowhere. A view that lands
  calls `taken()` before its first draw: the return is the next load's alone, whatever its page, so a redraw, the
  watch and a reload never land again. `drawWay` runs before the view of an issue mounts and leaves the return for
  it, since the page of an issue lands too.
- `coduck herdr marks line` runs at every refresh of a status line: it reads `marks.json` and the session's file of
  `discussions/` alone, runs neither git nor herdr, and its row runs no recovery of the log and reads no screen names
  (rule 550), so that it never takes the lock of the log. A round of the marks that cannot read the server's listing,
  no answer and an answer of another shape alike, asks nothing of herdr and leaves `marks.json` as it is (rule 534).
  The label of a review in the line is its short form as the page's `idOf` gives it (`herdr.id_of`): the branch with
  its round for a name by its branch, the id for a name of before 1.5.0.

## Releasing

The live server runs a release installed from a tag, never this checkout. A release sets `version` in `pyproject.toml`
and writes that version's section of `src/coduck/CHANGELOG.md`, which a test asks for and which is the notice to the
sessions that use CoDuck, tags that commit with a message (`git tag -m "coduck 1.7.1" v1.7.1`; where git signs tags, a
tag without a message fails), stops the service, installs from the tag, takes the steps that `deploy/install.md` gives
for that version, as `coduck state migrate` and the new command of the service for 1.6.0, starts the service, and
refreshes the copy of the skill that agents read with `coduck skill`. The service is stopped first so that no server of
the older version writes into a review of the new format. The steps are in `deploy/install.md`; update the version
numbers in its examples and in the quickstart of `README.md`. Committing, tagging, pushing and installing each need the
maintainer's word.

Pushing a release tag publishes: the workflow `.github/workflows/publish.yml` builds the package from a pushed tag
`vX.Y.Z` and uploads it to PyPI as `coduck`, by trusted publishing, with no token stored anywhere. It refuses a tag
that is not the version in `pyproject.toml`. A version on PyPI can never be uploaded again or taken back, only
yanked, so a tag is pushed only when the release is meant for everyone. The same workflow can be run by hand for a
tag that is already there.
