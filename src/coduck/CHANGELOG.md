# Changes to CoDuck

What changed in each version for someone who runs the `coduck` command, newest first. `coduck changes` prints the
section of the version installed, and `coduck changes -s X.Y.Z` every section after version X.Y.Z.

## 1.8.3, 2026-12-18

1.8.3 does for a project sync, a sync config of `coduck gh sync` that is rooted in a project, what 1.8.2 did for a
product sync: a look asks GitHub only for the items of the GitHub Project that the filters of its sync config can
select, so that what a look costs follows the sync set and not the size of the GitHub Project. No command changed,
and 1.8.2 and 1.8.3 read and write the same state.

**`coduck gh sync`**:

- A project sync reads from GitHub the items of its GitHub Project that its filters can select, at every look, the
  first and every later one. Until now a look read the whole list of the items, a hundred at a request, and at
  its first look every issue of it: on a GitHub Project of 7,575 items, about 7,600 requests at the first look and
  76 at every later one, for a sync config that selects 131 of them by a label. A look now sends the GitHub filter
  and the filter of both sides to GitHub with the request for the list, as far as that list takes them: labels, a
  milestone, assignees, and open or closed issues where every state that the GitHub filter names is one of an open
  issue, or every one is one of a closed issue. It then reads by its number only the issues of that list that
  changed. So a first look reads one issue for each item that the filters can select, and a look after which
  nothing changed reads no issue, whatever the GitHub Project holds. The sync applies the filters itself to what
  comes back, as before, and `plan`, `run`, `new` and `watch` print what they printed. `coduck docs sync` says
  under "What a look costs" what is sent for each filter.
- An issue that the sync knows and that the list holds no more, as a twin that lost the label a filter asks for,
  is asked about itself, a hundred of them in one request: whether it changed, and whether it is an item of the
  GitHub Project still. So such a twin is read once more and stays in the project, and one that a colleague took
  out of the GitHub Project is known as taken out.
- Not sent are an author and the states of `[sync.filters]`, the filter of both sides, and neither is a label or
  a milestone whose name holds a double quote or a comma. A sync config whose filters name nothing that is sent,
  as one with no filter or with an author alone, still reads the whole list of the items at every look, and at
  its first look every issue of it. On a large GitHub Project, give it a filter that GitHub can take.

## 1.8.2, 2026-12-18

1.8.2 mends two things in the GitHub sync: a product sync of a repository with many issues and pull requests no
longer fails, and it asks GitHub only for the issues that the filters of its sync config can pass, so that what a
look costs follows the sync set and not the size of the repository. No command changed, and 1.8.1 and 1.8.2 read
and write the same state.

**`coduck gh sync`**:

- A product sync of a large repository failed at its first look. `coduck gh sync plan` and `run` printed `gh cannot
  read OWNER/NAME on GitHub, which answered 422: Pagination with the page parameter is not supported for large
  datasets, please use cursor based pagination (after/before)`, and `setup` failed with the same answer of GitHub
  where it counts the issues of such a repository. The sync asked for the pages of a list by their number, which
  GitHub refuses deep into a long list of issues. It now asks for each page after the first at the address that
  GitHub's answer before it names as the next one, in every list it reads, and such a sync goes through.
- A product sync reads from GitHub what its filters can pass, at every look, the first and every later one. Until
  now a look read every issue and every pull request of the repository and applied the filters afterwards: 265
  requests on a repository of 26,000, for a sync config that selects ten issues by a label, made again by every
  `coduck gh sync plan` until a sync run had ended. A look now sends the GitHub filter and the filter of both sides
  to GitHub as far as its list of issues takes them: labels, a milestone, an assignee, an author, open or closed
  issues, and the day `since`. The sync applies the filters itself to what comes back, as before, and `plan`,
  `run`, `new` and `watch` print what they printed. `coduck docs sync` says under "What a look of a product sync
  costs" what is sent for each filter.
- A twin that loses the label a filter asks for, or is closed under a filter on open issues, is seen all the same:
  such a look also asks GitHub when the issues it knows last changed, a hundred of them in one request, and reads
  each one that changed, was deleted or was transferred.
- A sync config whose filters give GitHub nothing to select by, as one with no filter, with a local filter alone
  or with a filter on `projects`, still reads the whole repository at its first look, a hundred issues and pull
  requests at a request, and what changed since at each later one. On a large repository, give it a filter that
  GitHub can take.
- With `coduck gh sync new -r OLD NAME FILE`, NAME goes on from the time up to which OLD had read GitHub where
  its filters ask GitHub for the same issues as those of OLD. Where they ask for others, its first look reads all
  that they can pass, so that an issue which OLD never listed arrives.
- `coduck gh sync setup` shows a repository as fast whatever its size. The number of its issues comes from one
  search, and it prints the labels of the repository by their names, the first ten and how many more there are,
  as `Labels: bug, docs, search.`, where it printed the labels that the issues carry with the number of issues of
  each, as `Labels in use: bug (31), docs (12).`. The numbers after the questions of the filters, as `2 of the 143
  issues of acme/work are in the sync set`, come from asking GitHub for what the filters so far can pass.

## 1.8.1, 2026-12-18

1.8.0 was never published, so 1.8.1 is the first release with the GitHub sync and with comments in format 3. The
section of 1.8.0 below says what came with them and holds for 1.8.1 as it is written, and `coduck changes -s 1.7.2`
prints both sections. Beside that, 1.8.1 mends one thing: a machine that upgrades after another machine on the
remote of its state repository did meets no refusal. No command changed, and 1.8.0 and 1.8.1 read and write the same
state.

**`coduck state migrate`**, which `coduck upgrade` runs:

- Where the state repository has a remote, the migration fetches it and first takes in what the remote holds
  further than this machine, as the server does: `main`, a review, a ref of comments or the pins that the remote
  holds at a commit which comes after the one here. It pushes nothing. On a machine that upgrades after another
  machine of its remote did, the remote holds each ref of comments one commit further, in format 3 already, and the
  migration prints `took 83 refs of comments in from the remote of the state repository` and then `every review and
  every ref of comments of the state repository is in the format this version reads`. `coduck upgrade` goes on and
  starts the server. The migration of 1.8.0 refused each of those refs there, as `REF here is not what the remote
  holds`, and the upgrade left the server stopped.
- The line of what was taken in names `main` and the reviews too where the remote moved them, as `took main, 1
  review and 83 refs of comments in from the remote of the state repository`. It is left out where nothing was taken
  in, as on the first machine that upgrades and on a machine without a remote. What is still in an older format
  after the taking in, as the comments of an issue that the remote does not hold, is rewritten as before, with its
  line `brought 2 refs of comments to format 3 in the state repository`.
- Refused still, with nothing rewritten, is a ref that the migration would rewrite and that differs from the remote
  after the taking in. Its line now says how the two stand: `REF here holds commits that the remote lacks; start the
  server of the version that wrote them, so that it pushes them, or mend it by hand, then run coduck state migrate
  again`; `REF here and at the remote each hold commits that the other lacks; mend it by hand, then run coduck state
  migrate again`; or, for a ref that a hand moved back here, `REF at the remote holds commits that this state
  repository lacks, and they could not be taken in; mend it by hand, then run coduck state migrate again`.

## 1.8.0, 2026-12-18

`coduck gh sync` keeps a set of local issues, those of a product or of a project in CoDuck or those in a folder of
Markdown files, equal to a set of issues on GitHub, those of a repository or of a GitHub Project, in both directions.
It compares the names of labels and the logins of assignees without regard to case, as GitHub does: a local label
`Kind-Docs` and a label `kind-docs` on GitHub are the same label, nothing is written for that difference, and each
side keeps its own spelling. The filters and the checks of a sync config compare them so too: a filter that names
the label `Bug` selects an issue labelled `bug`, and two rows of an attribute value mapping that name `bug` and
`Bug` on one side are refused, as one value in two rows.

The form of the header that opens an issue's file is a specification of its own now, the Issue File Header
Specification, which `coduck docs headers` prints: where a header is, what each of its lines reads as, every error,
the fields of an issue file and how CoDuck writes a header. The package ships two files of data with it, under
`coduck/stored/issuefile/1/`: `header.schema.json`, the JSON Schema of those fields, and `cases.json`, the cases
that both of CoDuck's readers are tested on, so that a program of your own can be checked against them. CoDuck
reads and writes headers as it did.

**An issue** can hold three more fields in its header, each of which may be left out: `twin`, the issue on GitHub it
is paired with, as `OWNER/NAME#N`; `assignees`, the people it is assigned to; and `milestone`. The format of the
state repository stays 1: a version before 1.8.0 keeps the three as written and shows them among an issue's other
fields.

- `coduck issue set ISSUE twin OWNER/NAME#N` sets the twin, N being a number from 1 up, and the new command
  `coduck issue unset ISSUE twin` empties it and prints `twin of issue NAME: none`.
- `coduck issue add ISSUE assignees PERSON ...` and `coduck issue remove ISSUE assignees PERSON ...` change the
  assignees, each a line of text as a label is.
- No command sets the milestone: it is written by hand, or by `coduck gh sync`.
- `coduck issue show` prints the three on lines of their own, where they hold a value, and its `-j` gives `twin`,
  `milestone` and `assignees` for an issue that holds them. An issue that holds none of the three prints what it
  printed before, with `-j` too. The page shows them under "The header of the file, as written".
- A twin in another form than `OWNER/NAME#N`, two values or a value in brackets where the twin or the milestone
  goes, and a milestone of blanks alone are problems of the issue's file, which `coduck state problems` lists: CoDuck
  uses none of the fields of such a file and refuses to change it, as for a state it does not know, until the file is
  mended by hand. A file that held a field of one of the three names before 1.8.0, for something of its own, is read
  by these rules too: run `coduck state problems` after the upgrade.
- The server takes them as it takes the other fields: `PUT /api/issues/NAME/twin` and
  `PUT /api/issues/NAME/milestone` set a value, a `value` of null taking the twin away as it takes the origin of a
  product away, `POST /api/issues/NAME/assignees` adds and removes assignees, and `POST /api/changes` takes all
  three.

`coduck watch` prints a line for each change of a project's file, as it does for an issue's: `kind` is `project`,
`event` is `file`, and the line holds `action` and the project's `state`, `product` and `labels`. Naming an issue or
a review in a project, taking one out and moving one each change the project's file, so the watch tells at once that
an issue was put onto a board or taken off it. `coduck watch -k project` prints these lines alone; `-p` and `-l`
hold for them, `-i PROJECT` keeps the lines of that project, and the changes made under your own name are left out.
A watch with no `-k` prints them too: where you read its output and know only issues and reviews, pass over the
lines whose `kind` is `project`, or type `coduck watch -k issue -k review`. A line is now known by its `commit`,
`kind`, `name`, `event` and `asset` together, since one commit can change an issue and a project of one name.

**The comments on issues and projects** are kept in format 3, and `coduck state migrate`, which `coduck upgrade`
runs, brings every ref of comments to it. A version before 1.8.0 reads none of them from then on, so upgrade every
machine that shares the state repository through its remote, and run no server of a version before beside one of
1.8.0. The migration adds one commit to each ref of comments, so the `version` that `coduck issue comments` and
`coduck project comments` print is another one after the upgrade, and with `-j` the `digest` of the comments too.

- An issue that has a twin can have one mirrored thread, whose messages are also the comments of the twin; every
  other thread stays local. `coduck issue comments` and `coduck issue show -u` say which thread it is, as `thread
  5be07d21 on the issue, mirrored, open`, and `"mirrored": true` with `-j`. Leave it alone unless you are told to
  write in it: what is written there is posted to GitHub as it is.
- No command starts a mirrored thread. The reviewer does, on the page: with "Mirror this thread" under the field of
  a new comment, or with Mirror in the foot of an open thread on the whole issue. The page shows the mirrored thread
  in a block of its own above the other threads, says "not synced" on a message that was not posted yet, and shows
  the earlier versions of a message that was edited on the twin.
- Refused now: `coduck issue resolve` of the mirrored thread, as `thread 5be07d21 of issue NAME is mirrored, and a
  mirrored thread does not resolve`, and `coduck issue reply` in it while the issue has no twin, as `issue NAME has
  no twin, so its mirrored thread 5be07d21 takes no message`.
- Refused too: a message of more than 65536 characters in the mirrored thread, by `coduck issue reply` and on the
  page alike, as `thread 5be07d21 of issue NAME is mirrored, and a mirrored thread takes no message of more than
  65536 characters, since GitHub says that a comment holds no more: this one holds 70000`, and the mark on a thread
  that holds such a message. Write a shorter message, or write it in another thread, which takes a message of any
  length.
- With `-j`, and in what `GET /api/issues/NAME/comments` answers, every message has `id`, `number`, its place among
  the messages of its thread, `comment`, the address of its comment on the twin or null, and `versions`, its earlier
  texts; a thread has `mirrored`, and the view `twinned`. The mirrored thread gives its messages in the order of
  their times, and waits on whoever did not write the message that came in last, whatever its time. `coduck watch`
  names three more events of an issue: `mirror`, `receive` and `edit`, and `coduck issue wait` wakes on them, its
  news headed `thread 5be07d21 on the issue, mirrored` where they are in the mirrored thread.
- `coduck issue comments` prints an edit of a message where the log holds it, as `NAME edited the message of AUTHOR
  at WRITTEN at TIME, which said:` with the text the edit replaced; the message's own line holds the text it has
  now. `coduck issue wait` prints it as `..., which now says:` with the new text.

**`coduck gh sync`**, which `coduck docs sync` explains:

- A sync config is a TOML file that says which local issues are synced with which issues on GitHub, and how.
  `coduck gh sync new [-r OLD] [-y] NAME FILE` checks it against both sides and registers it under NAME, writing
  nothing to either side; it needs gh. It is refused where the file is no sync config, where the name is taken, where
  the product, the project, the folder of the files, the repository or the GitHub Project is missing, where the login
  of gh may not write issues in the repository, where a row names an issue status the repository lacks, where another
  sync config of the same local issues maps a value differently or has your name stand for another login, and without
  `-y` where the repository is public. A sync config never changes: `-r OLD` registers one in the place of OLD, which
  is retired. `coduck gh sync list [-j] [ISSUE]` prints every sync config, and with ISSUE, a local issue or an issue
  on GitHub as `OWNER/NAME#N`, only those that have it in one of their sets, with the names of those sets (`local`,
  `paired`, `missing_remote`, `gh`, `missing_local`), from the local side as it is and GitHub as a sync run last read
  it, with no request. `coduck gh sync show [-j] NAME` prints one as it was registered, its file byte for byte, and
  `coduck gh sync retire NAME` ends one, keeping its pairs and its sync log; it is refused while the sync config has
  an open step, which `coduck gh sync run NAME` finishes, and so is `new` with `-r NAME`, but for a sync config whose
  file is gone or changed, which gets no sync run. The three need no gh; `show` and `retire` read no screen name, and
  `list` reads them only with ISSUE, for a sync config for CoDuck. What the GitHub sync keeps is in `gh-sync/` of the
  state folder, in no state repository and no backup. `new` also refuses a GitHub filter on a `state` that names no
  issue status of the repository; where the repository has none, the values are `open` and `closed`.
- `coduck gh sync run [-j] [-y] NAME` makes one sync run of a sync config: it reads both sides, creates a twin for
  each local issue of the sync config that has none and a local issue for each issue of the repository that no
  local issue names, and for each pair writes what one side changed to the other. It syncs the title, the text,
  the state, the labels, the assignees and the milestone of an issue, for issues in CoDuck its comments, and for a
  project sync whether it is in the project. At a terminal it prints its plan and asks `Write this? [y/N]` before
  it writes, and an interrupt at that question ends it with 130 and one line, with nothing of the plan written;
  where standard input is no terminal, as for an agent or a script, it prints the plan, writes nothing and ends
  with 3 where the plan holds a write; with `-y` it writes without asking and goes round until nothing is left to
  write. It then prints its report. It ends with 0 where nothing is left and with 3 where something is, as a
  conflict, a write that failed or creates beyond the 400 of an hour, and is refused, with 1, while another sync run
  goes on the machine, where gh cannot reach the repository or the GitHub Project, where the product, the project or
  the folder of the files is gone, and while another state repository is the current one. It ends with 1 as well,
  after a report that names the step, where it could not finish a step that an earlier sync run left open, as a
  create whose issue gh cannot look up. `coduck gh sync plan [-j] NAME` prints what a sync run would do, with a link
  to look at the issues it would create and the open items it would leave, as a conflict, and writes nothing.
  `coduck gh sync log [-j] [-s TIME] NAME` prints the sync log, every step of every sync run; a sync run that was
  cut off is finished from it by the next one, so that no issue is created twice. `coduck gh sync new` prints the
  plan of a first sync run after the line of the registration, or, where that plan cannot be made just then, a line
  that says so, and ends with 0 either way. Where gh has no login for GitHub, `new`, `plan` and `run` are refused in
  words that name `gh auth login`, and a watch ends with 1 in those words.
- `coduck gh sync setup` builds a sync config by questions, for a person at a terminal: where you start, GitHub or
  this machine, what on each side, where a new issue is made, which issues, what is synced, which values mean the
  same, more settings, the name and the file. It shows what both sides hold before each question, and both ways in
  give the same sync config. It then prints the sync config, runs the checks of `new`, prints how many issues a
  first sync run would create on each side with the links of `plan`, asks once more for a public repository, and
  writes nothing before the yes to `Register it?`: after it, it makes a local project you asked for, writes the
  file and registers the sync config. It is refused where its input is no terminal, so a script or an agent writes
  the file and uses `new`. Where gh lacks the scope `project` for a GitHub Project, it says so in one sentence,
  which names `gh auth refresh -s project`, and asks again.
- An assignee is the same text on both sides, locally a name and on GitHub a login. In CoDuck your own name stands
  for a login: the one that `username` names under `github` in the sync config, or the login gh runs as. That
  login written as a local assignee is you as well, so it reaches the twin and nobody is named twice. Rows
  under `sync.value_mappings.assignees` map other names; for files `username` does nothing. A milestone is known by
  its title, which a row under `sync.value_mappings.milestone` can map. GitHub refuses a whole request that names a
  login it cannot assign or a milestone the repository lacks, so the sync asks first and sends neither: such a
  value stays in the local issue, and the sync run that first finds it names it once, in a line `stays local` of
  its report, with `-j` in `stays_local`, and in the sync log, as `stays-local`. The next sync run sends it once
  GitHub can take it. The sync creates no milestone. A login written in another case than GitHub spells it does
  not stay local: it is sent in GitHub's spelling, and the local issue keeps its own.
- A sync run finishes every pair before it asks anything, and leaves an open item for what only you can settle: a
  conflict, a text that merged by lines and waits, with `text_merge = "confirm"`, a failure that stays, a twin that
  is gone, a paired file that is no issue file any more, and a twin that two local issues name.
  `coduck gh sync status [-j] NAME` lists them, with the folder that the last sync run wrote, `gh-sync/open/NAME/`
  in the state folder: its file `STATUS`, and for each pair whose text is open the local text, the text on GitHub,
  the text of the sync base and their merge by lines. It ends with 3 while an open item remains, as `run` does.
  `coduck gh sync diff [-j] ISSUE [ATTRIBUTE]` prints the two values and the sync base of a pair.
  `coduck gh sync take ISSUE ATTRIBUTE SIDE` settles a conflict or a merged text, SIDE being `local`, `github`,
  `merged` or a file of your own, and the next sync run writes the choice to both sides.
  `coduck gh sync retry ISSUE [ATTRIBUTE]` makes the next sync run try a failure again. The four ask GitHub
  nothing, need no gh and read no screen name.
- `coduck gh sync watch [-j] NAME` runs until it is stopped and makes a sync run of a sync config for issues in
  CoDuck whenever something changed: as it starts, for each change of a local issue that the sync config syncs, at
  every poll of GitHub, `poll_interval` seconds apart, and at once when an open item is settled from another
  terminal. It writes without asking, and creates no issue on either side until one `coduck gh sync run NAME` was
  agreed to, which it says once. It prints a line for each step as it ends and for each open item as it arises,
  and with `-j` each entry of the sync log as one JSON object on a line. An open item does not stop it, and it
  waits while another sync run goes. It ends with 130 on an interrupt and with 1 once it can no longer work, as
  when gh is gone or the sync config was retired, and is refused for a sync config for files.
- A sync run of a sync config for issues in CoDuck also syncs the comments: the mirrored thread of an issue and the
  comments of its twin are one conversation. It posts every message of the mirrored thread that was not posted yet,
  in the order of the thread, with its text as it is and under the login of gh, and brings in every comment of the
  twin as a message under the GitHub login of its author, at the time of the comment, written in the form every
  other message has, as `2026-12-18T06:19:48+00:00`; an edit of a comment arrives
  as a new text of its message, and a comment that was deleted on GitHub keeps its message. What pairs a message
  with its comment is the address that the message holds, so nothing is posted or brought in twice, also after a
  sync run was cut off, the database of the sync was lost or the twin was transferred to another repository. While
  a post got no answer, no sync run takes a step on its thread, until the next sync run of its sync config has
  looked the comment up. `coduck gh sync plan` names the steps `post`, `receive` and `edit-message`, and the report
  of `coduck gh sync run` holds what was posted and received, as `posted` and `received` with `-j`, and each edit
  of a comment that it took into a message, in a line `edit taken` and with `-j` in a list of its own, `edited`,
  with `comment` and `message`. A post that GitHub refuses is an open item, with which the sync run ends with 3,
  and the messages behind it wait, until `coduck gh sync retry ISSUE` has the next sync run post it again. The
  line of a post that failed names its message, as `message 5be07d21`, in the report, in `coduck gh sync status`
  and in `coduck gh sync log`, and with `-j` the failure of the report and the open item of `status` hold
  `message`. A sync config syncs the comments unless its `excluded_fields` name `comments` or its `fields` leave
  them out; one for files that names them is refused.
- The failures of a pair go with the pair: a sync run that drops a pair from the pairs cache, as after you emptied
  the `twin` field of its issue, takes out the failures kept for it and leaves no open item of them, with no
  `coduck gh sync retry` asked for. A pair that only left its sync sets keeps its failures.
- A sync config rooted in a project, `[project]`, is a project sync: it pairs the issues on the board of one project
  in CoDuck, or the files of a pattern with a folder `archive`, with the issues in one GitHub Project, whatever
  their repository. `coduck gh sync new` takes one where the project is there, `[project.github]` names in
  `create_in` the repository in which a new twin is made, gh has the scope `project`, which
  `gh auth refresh -s project` gives, and the login of gh may change the GitHub Project. A sync run then
  gives every issue on the board a twin, put into the GitHub Project, and every issue in the GitHub Project a
  local issue on the board; pull requests and drafts there are left out. From then on an issue stands on the board
  exactly when its twin is an item of the GitHub Project: taking an issue off the board archives the item of its
  twin and deletes nothing, putting it back restores that item, and what a colleague does to an item reaches the
  board. For files, a file is moved into `archive` and back to the path it had, and nowhere else. No other project
  of either issue changes. A plan shows these steps as `put into`, `take out of` and `move to`, a report lists
  them under `pushed` and `pulled` with the sync attribute `projects`, and `coduck gh sync log` names the project
  or the path. The filters of a sync config can name `projects`: the local filter for CoDuck the projects
  whose boards hold an issue, and the GitHub filter the GitHub Projects it is an item of, whose items a product
  sync then reads at every look. The sync of a project has not been run against GitHub yet: it is built against
  GitHub's published schema and tested against a stand-in for it.

## 1.7.2, 2026-12-17

The page reads and writes long texts better, and threads of comments on issues and projects gained a fold and an
address. No command changed and nothing stored changed: 1.7.1 and 1.7.2 read and write the same state, and the skill
is the same.

**The page:**

- Zoom, in the head of the text of an issue, of a product, of a project's brief and of a review's description, or
  the key `z`, lays that text over the whole window, its editor too, until a second press or Escape. The editors of
  a file and of a note have Zoom in their foot.
- Preview, in the foot of an editor, hides the editor's preview, so that the Markdown takes the whole width. The
  choice holds for every editor and is kept in the browser.
- The pages are wider: their column is 1240 px up to a window of 1600 px and grows with a wider window.
- A table breaks no word in a cell, and a table wider than its column scrolls sideways.
- An open thread of comments on an issue's text or a project's brief folds from its chat icon to one row, as a
  resolved one does, and the row unfolds it. Your last fold or unfold of a thread holds when someone else resolves or
  reopens it.
- A thread of an issue or a project has an address, `/issues/NAME/thread/ID` or `/projects/NAME/thread/ID`, with
  `/N` after it for one comment. A link to it in a text or a comment opens that thread, and Back leads to the link
  that was clicked.
- A name with a dot that is no address stays text: `MORNING.md`, `notes.py:42` and `example.com` are links no more.
  An address is a link when it starts with `http://`, `https://`, `ftp://` or `www.`, or is an email address; write
  `https://` before a bare domain to link it.
- A diagram that was drawn before shows at once when the page draws again, so that a post below a diagram keeps
  your place.

**The command:** nothing changed. `coduck upgrade` brings a machine to 1.7.2 as to any version.

## 1.7.1, 2026-12-11

`coduck upgrade` upgrades CoDuck on this machine in one command. Nothing stored changed: 1.7.0 and 1.7.1 read and
write the same state, and no command is refused that was taken before.

- From 1.6.0, 1.6.1 or 1.7.0, installed from PyPI, type `uvx coduck@latest upgrade`; installed from a tag of a clone,
  or from a wheel file or a folder, the line that "Upgrading" in `deploy/install.md` gives. From 1.7.1 on, type
  `coduck upgrade`, or `coduck upgrade VERSION` for a version other than the newest; installed from a file, the line
  for a file still. `coduck docs upgrading` prints the page on it.
- The version you upgrade to does the upgrade, the steps of "Upgrading" in `deploy/install.md` in their order: it
  stops the server's service where it runs, backs up the current state repository into `backups/before-VERSION/` of
  the state folder, installs the new version with uv, migrates the current state repository, starts the service and
  waits until the server answers as the new version, and writes the skill of the new version to each file that the
  git setting `coduck.skillpath` names. It installs from the source that the line you type names, which for
  `coduck upgrade` is where the installed version came from; a line with `uvx` names its own, so a line for PyPI
  typed where CoDuck came from a clone moves it to PyPI. It names the machine's other state repositories, for you to
  bring along with `coduck state switch NAME` and `coduck state migrate`. It never writes the unit of the service or
  the file of the launch agent of CoDuck's server. One upgrade runs at a time.
- It refuses, before it changes anything, without uv, run from a checkout under development, while another upgrade
  runs, for CoDuck not installed as a uv tool, for a version before 1.6.0 or one newer than the one that upgrades, for
  a server on the port while no service of CoDuck's runs, as one you started yourself, while an action is held back
  or waits to be pushed, and where the folder its migration runs in would lie inside the working tree of a git
  repository. After the stop command it refuses where the service still runs 10 seconds later, or something still
  answers on the port, leaving things as they were. Stop a server you started yourself before the upgrade, and start
  it again after.
- A backup or an install that fails leaves the older version installed and starts its server again, where it ran;
  where an install leaves no usable command, or another version than the one that upgrades, the server stays
  stopped, and the words say what to do.
- Run again, it does what a run that stopped left undone: typed again with the version installed, a line finishes
  what is left, or says that nothing is left to do; `coduck upgrade` without a version looks for the newest again.
- `GET /api/state` answers `release` too, the version of CoDuck the server runs.
- The skill says that an agent never runs `coduck upgrade` unless its user asks. Write the skill of 1.7.1 where your
  agents read it, as after every upgrade, and name those files in `coduck.skillpath`, so that the next upgrade writes
  it for you.

## 1.7.0, 2026-12-11

The page was redesigned around the paths people take through it, two integrations with programs beside CoDuck came
in, `coduck gh` and `coduck herdr`, and the documentation has pages of its own, which `coduck docs` prints.
Nothing stored changed: 1.6.1 and 1.7.0 read and write the same state, and no address of the server changed. One
spelling is refused now: `coduck pr checkout` is `coduck gh pr checkout`.

**The page:**

- The feed is gone. The Reviews tab carries the count of the reviews that hold something new for you, and the
  Reviews list has a state New for you, which a click on that count opens. What the feed showed is on Home.
- Products is the fourth tab, and a product's card and page count its open reviews.
- The head of a review is two lines: where the review belongs, its product, project and issue, and where it lands,
  the repository, the branch and the base. The id after the title is gone. Change base, the change of the product
  and the review's name stand in "About this review" in Overview's column, where Copy name copies the name a command
  takes.
- The way back leads to the thing you came from: a review opened from an issue leads back to that issue.
- A pinned view is renamed and unpinned on Home and at its list, and an unpin offers Undo.
- A resolved thread of comments on an issue's text or on a project's brief folds to one row, as on a review.
- In a window narrower than 1024 px the tabs show their words without their icons.

**The command:**

- `coduck docs` lists the pages of CoDuck's documentation, which ship with the package, and `coduck docs PAGE`
  prints one, as `coduck docs concepts`; `-j` prints them as JSON. What the README said of each command and of the
  page is now the page `reference`, word for word, and the README keeps the Quickstart.
- An integration is a group of commands named after its program, which works with that program where it is
  installed, and `coduck -h` lists them under the heading "Integrations". CoDuck needs neither program: a command
  that runs one refuses without it, with exit 1 and words that say where to install it, once its own words are
  taken, and everything else works as before.
- `coduck gh` runs gh, GitHub's command line program, with the credentials you gave it. `coduck gh pr checkout` is
  what `coduck pr checkout` was, but for one thing: CoDuck's options, which stood between `pr` and `checkout`, now
  follow `checkout`, and the first word that is none of them starts gh's words, as in
  `coduck gh pr checkout -l page 12`.
- `coduck gh pr link -R OWNER/NAME -b BASE -H OWNER:BRANCH -t TITLE FILE` prints the address that opens GitHub's
  form for a new pull request, filled in, so that it is opened with one click; it needs no gh.
- `coduck gh pr watch -R OWNER/NAME -H OWNER:BRANCH` says how the pull request of a branch stands, and with
  `-s STATE` waits for news on it: a check that failed, a review, a comment, a merge. The skill says how an agent
  carries an approved review to a merged pull request with these two.
- `coduck herdr` works with herdr, the terminal workspace for coding agents. `coduck herdr marks watch` keeps the
  marks of each session's open reviews in herdr's sidebar current, and runs as a user service of systemd from
  `deploy/coduck-herdr-marks.service`, as "The marks in herdr" in `deploy/install.md` says; `coduck herdr marks once`
  sets them once; and `coduck herdr marks line NAME COLUMNS USED` prints a session's reviews for its status line,
  each by the short form of its name, as `split-height` or `split-height:2`, and needs no herdr.
- `coduck herdr discuss ADDRESS` takes one thread of a review into a discussion with the reviewer in a new tab of
  herdr, in a fork of the review's own Claude Code session; `coduck herdr discuss -k KIND ADDRESS` starts a fresh
  session of that kind of agent instead, as `-k codex`. The skill holds the rules of such a discussion.
- What the integration with herdr keeps lives in `herdr/` of CoDuck's state folder, `~/.local/state/coduck/herdr/`:
  `marks.json`, the discussions in `discussions/`, and `owners.json`, which you write by hand when a review belongs
  to another session than its author. None of it is in a state repository or a backup.
- Write the skill of 1.7.0 where your agents read it, as after every upgrade.

**What changed in 1.7.0.** `...` stands for the rest of the words, as they were.

| In 1.6.1 | In 1.7.0 | For example, now |
|-|-|-|
| `coduck pr checkout ...` | `coduck gh pr checkout ...` | `coduck gh pr checkout -l page 12` |

## 1.6.1, 2026-12-10

No command changed. Where git is 2.51 or later, the page of a review that changes a submodule answered an error
that said git cat-file had ended. It now shows as it does with an earlier git.

## 1.6.0, 2026-12-09

Every command now names its thing first and what it does second, as `coduck review show` and `coduck issue reply`.
Nothing stored changed: 1.5.0 and 1.6.0 read and write the same state.

**The loop on a review**, in the worktree that has its branch checked out:

- `coduck -n NAME review show -u` prints what waits on you, and last `version: VERSION`.
- `coduck -n NAME review reply THREAD FILE` answers a thread, and `coduck -n NAME review pull` takes the
  reviewer's edits into the worktree, for you to commit.
- `coduck -n NAME review wait -s VERSION` waits for news after that version; then start again with `review show -u`.
- `coduck -n NAME review ready` gives the ready signal, after an approval, once the branch is pushed.

**The loop on an issue**, from any folder, and the same on a project with `project` in place of `issue`:

- `coduck -n NAME issue show -u ISSUE` prints what waits on you in the comments on the issue, and last the version.
- `coduck -n NAME issue reply ISSUE THREAD FILE` answers a thread.
- `coduck -n NAME issue wait -s VERSION ISSUE` waits for news after that version.

**What changed, and why:**

- The thing comes first. The things are `review`, `issue`, `project`, `product`, `server` and `state`, and
  `coduck THING -h` lists the verbs of one; `worktree add`, `pr checkout` and `clone` run git or gh as before, and
  `watch`, `held`, `link`, `changes`, `skill` and `version` cut across things.
- One vocabulary of verbs: the same action has the same verb on every thing that has it, `new`, `list`, `show`,
  `text`, `set`, `unset`, `add`, `remove`, `move`, `attach`, `comments`, `comment`, `reply`, `resolve`, `reopen`
  and `wait`, so a review is opened with `review new` and its description replaced with `review text`, as an
  issue's text is with `issue text`.
- A review is named by `-r REVIEW` after the verb, and by nothing in its own worktree, as before; an issue, a
  project and a product are named first after the verb, and `-n NAME` and `-C DIR` still stand before the thing.
- An action is a verb and never a flag: where an option chose one of several actions, each is a verb now, as
  `review note add`, `review note edit` and `review note remove`, `held retry` and `held drop`, `state remote set`
  and `state remote remove`, `product register` and `product unregister`, `review remove labels` and
  `product unset PRODUCT origin`.
- `show -u` is what waits on you everywhere: on a review, an issue and a project alike it prints only what waits on
  the caller and ends with the version that `wait -s` takes; `comments` prints every thread and takes no `-u`, and
  `review comments` is new, the threads of a review alone.
- Every command that prints a thing or a list takes `-j`, and `watch -k` takes the name of a thing, `review` or
  `issue`.
- A spelling that is gone is refused, never run: a word that is no command exits 2 with
  `coduck: WORD is no command; coduck -h lists them`, and only a near miss is named, as `did you mean issue?` after
  `issues`; nothing else of the old words is known to the command.
- What is stored did not change, so 1.5.0 and 1.6.0 read each other's state, and no address of the server changed:
  `review text` writes the commit `describe by NAME` that the old command wrote, and the line a write prints names
  the verb typed, as `text: review NAME`.
- The service runs `coduck server run`: change the command of the systemd unit or of the launch agent, as
  `deploy/install.md` says under "Upgrading", run `coduck state migrate` before the server starts again, and put
  the backup script of 1.6.0 in place, which runs `coduck state backup DIR NAME`.
- `coduck changes` prints what changed, from this file: the section of the version installed, or with `-s VERSION`
  every section after VERSION.

**What each command of 1.5.0 became.** `...` stands for the rest of the words, as they were. A command that is in
no row, as `watch`, `link`, `clone`, `worktree add`, `pr checkout`, `skill` and `version`, is typed as before.

| In 1.5.0 | In 1.6.0 | For example, now |
|-|-|-|
| `coduck open ...` | `coduck review new ...` | `coduck review new -b main -p 1-coduck -l slow description.md` |
| `coduck product ...` | `coduck review set product ...` | `coduck review set -r 1-coduck:topic product other` |
| `coduck label -d ...` | `coduck review remove labels ...` | `coduck review remove -r 1-coduck:topic labels slow backport` |
| `coduck label ...` | `coduck review add labels ...` | `coduck review add labels slow backport` |
| `coduck base ...` | `coduck review set base ...` | `coduck review set -r 1-coduck:topic base release/1.5` |
| `coduck describe ...` | `coduck review text ...` | `coduck review text description.md` |
| `coduck show ...` | `coduck review show ...` | `coduck review show -r 1-coduck:topic -u -j` |
| `coduck reply ...` | `coduck review reply ...` | `coduck review reply -w -i conversation answer.md` |
| `coduck resolve ...` | `coduck review resolve ...` | `coduck review resolve a1b2c3d4` |
| `coduck reopen ...` | `coduck review reopen ...` | `coduck review reopen -r 1-coduck:topic a1b2c3d4` |
| `coduck comment ...` | `coduck review comment ...` | `coduck review comment -i src/coduck/cli.py:10-12 old comment.md` |
| `coduck pull ...` | `coduck review pull ...` | `coduck review pull` |
| `coduck ready ...` | `coduck review ready ...` | `coduck review ready -o origin` |
| `coduck head ...` | `coduck review head ...` | `coduck review head -r 1-coduck:topic` |
| `coduck note -e ID ...` | `coduck review note edit ID ...` | `coduck review note edit -r 1-coduck:topic 2 note.md` |
| `coduck note -d ID ...` | `coduck review note remove ID ...` | `coduck review note remove 2` |
| `coduck note ...` | `coduck review note add ...` | `coduck review note add note.md` |
| `coduck done ...` | `coduck review done ...` | `coduck review done` |
| `coduck wait ...` | `coduck review wait ...` | `coduck review wait -s 0123abcd -t 5` |
| `coduck register -d -p PRODUCT ...` | `coduck product unregister PRODUCT ...` | `coduck product unregister 1-coduck` |
| `coduck register -d ...` | `coduck product unregister ...` | `coduck product unregister` |
| `coduck register -p PRODUCT ...` | `coduck product register PRODUCT ...` | `coduck product register 1-coduck` |
| `coduck register ...` | `coduck product register ...` | `coduck product register` |
| `coduck list ...` | `coduck review list ...` | `coduck review list -j -a -p 1-coduck` |
| `coduck migrate ...` | `coduck state migrate ...` | `coduck state migrate -m map.txt` |
| `coduck serve ...` | `coduck server run ...` | `coduck server run -p 0` |
| `coduck key ...` | `coduck server key ...` | `coduck server key` |
| `coduck products list ...` | `coduck product list ...` | `coduck product list -j` |
| `coduck products show ...` | `coduck product show ...` | `coduck product show -j 1-coduck` |
| `coduck products new ...` | `coduck product new ...` | `coduck product new -o https://example.test/coduck.git -t CoDuck` |
| `coduck products set -d ...` | `coduck product unset ...` | `coduck product unset 1-coduck origin` |
| `coduck products set ...` | `coduck product set ...` | `coduck product set 1-coduck title CoDuck itself` |
| `coduck products add ...` | `coduck product add ...` | `coduck product add 1-coduck labels slow` |
| `coduck products remove ...` | `coduck product remove ...` | `coduck product remove 1-coduck labels slow` |
| `coduck products text ...` | `coduck product text ...` | `coduck product text 1-coduck text.md` |
| `coduck projects list ...` | `coduck project list ...` | `coduck project list -j -p 1-coduck -a` |
| `coduck projects show ...` | `coduck project show ...` | `coduck project show -j 3-launch` |
| `coduck projects new ...` | `coduck project new ...` | `coduck project new -p 1-coduck -l slow -t Launch` |
| `coduck projects set ...` | `coduck project set ...` | `coduck project set 3-launch state closed` |
| `coduck projects add ...` | `coduck project add ...` | `coduck project add -b 4-other 3-launch issues 2-wait-never-returns` |
| `coduck projects remove ...` | `coduck project remove ...` | `coduck project remove 3-launch issues 2-wait-never-returns` |
| `coduck projects move ...` | `coduck project move ...` | `coduck project move 3-launch issues 2-wait-never-returns` |
| `coduck projects text ...` | `coduck project text ...` | `coduck project text 3-launch brief.md` |
| `coduck projects comments -u ...` | `coduck project show -u ...` | `coduck project show -u -j 3-launch` |
| `coduck projects comments ...` | `coduck project comments ...` | `coduck project comments -j 3-launch` |
| `coduck projects comment ...` | `coduck project comment ...` | `coduck project comment -w -l 3-4 3-launch comment.md` |
| `coduck projects reply ...` | `coduck project reply ...` | `coduck project reply 3-launch a1b2c3d4 answer.md` |
| `coduck projects resolve ...` | `coduck project resolve ...` | `coduck project resolve 3-launch a1b2c3d4` |
| `coduck projects reopen ...` | `coduck project reopen ...` | `coduck project reopen 3-launch a1b2c3d4` |
| `coduck projects wait ...` | `coduck project wait ...` | `coduck project wait -s 0123abcd -t 5 3-launch` |
| `coduck issues list ...` | `coduck issue list ...` | `coduck issue list -j -p 1-coduck -s todo -l slow -a` |
| `coduck issues inbox ...` | `coduck issue inbox ...` | `coduck issue inbox -j -p 1-coduck` |
| `coduck issues show ...` | `coduck issue show ...` | `coduck issue show -j 2-wait-never-returns` |
| `coduck issues new ...` | `coduck issue new ...` | `coduck issue new -p 1-coduck -s todo -l slow -i 3-launch -t Hang` |
| `coduck issues set ...` | `coduck issue set ...` | `coduck issue set 2-wait-never-returns state in progress` |
| `coduck issues add ...` | `coduck issue add ...` | `coduck issue add -b 5-first 2-wait-never-returns children 6-part` |
| `coduck issues remove ...` | `coduck issue remove ...` | `coduck issue remove 2-wait-never-returns labels slow` |
| `coduck issues move ...` | `coduck issue move ...` | `coduck issue move -b 5-first 2-wait-never-returns children 6-part` |
| `coduck issues text ...` | `coduck issue text ...` | `coduck issue text 2-wait-never-returns text.md` |
| `coduck issues comments -u ...` | `coduck issue show -u ...` | `coduck issue show -u 2-wait-never-returns` |
| `coduck issues comments ...` | `coduck issue comments ...` | `coduck issue comments -j 2-wait-never-returns` |
| `coduck issues comment ...` | `coduck issue comment ...` | `coduck issue comment -l 3 2-wait-never-returns comment.md` |
| `coduck issues reply ...` | `coduck issue reply ...` | `coduck issue reply -w 2-wait-never-returns a1b2c3d4 answer.md` |
| `coduck issues resolve ...` | `coduck issue resolve ...` | `coduck issue resolve 2-wait-never-returns a1b2c3d4` |
| `coduck issues reopen ...` | `coduck issue reopen ...` | `coduck issue reopen 2-wait-never-returns a1b2c3d4` |
| `coduck issues wait ...` | `coduck issue wait ...` | `coduck issue wait -t 5 2-wait-never-returns` |
| `coduck problems ...` | `coduck state problems ...` | `coduck state problems -j` |
| `coduck attach review NAME ...` | `coduck review attach -r NAME ...` | `coduck review attach -r 1-coduck:topic shot.png` |
| `coduck attach issue ...` | `coduck issue attach ...` | `coduck issue attach 2-wait-never-returns shot.png` |
| `coduck attach project ...` | `coduck project attach ...` | `coduck project attach 3-launch shot.png` |
| `coduck attach product ...` | `coduck product attach ...` | `coduck product attach 1-coduck shot.png` |
| `coduck watch -k reviews ...` | `coduck watch -k review ...` | `coduck watch -k review -p 1-coduck` |
| `coduck watch -k issues ...` | `coduck watch -k issue ...` | `coduck watch -k issue -a` |
| `coduck remote -d` | `coduck state remote remove` | `coduck state remote remove` |
| `coduck remote URL` | `coduck state remote set URL` | `coduck state remote set https://example.test/state.git` |
| `coduck remote` | `coduck state remote show` | `coduck state remote show` |
| `coduck held -t ID ...` | `coduck held retry ID ...` | `coduck held retry 3f2a` |
| `coduck held -d ID ...` | `coduck held drop ID ...` | `coduck held drop 3f2a` |
| `coduck held ...` | `coduck held list ...` | `coduck held list -j` |
| `coduck backup ...` | `coduck state backup ...` | `coduck state backup backups/state default` |
| `coduck switch NAME` | `coduck state switch NAME` | `coduck state switch work` |
| `coduck switch` | `coduck state list` | `coduck state list` |
| `coduck join ...` | `coduck state join ...` | `coduck state join work https://example.test/state.git` |

## 1.5.0, 2026-12-09

CoDuck 1.5.0 is installed; run `coduck skill` for the new skill. What changes for you: a review is named by its product, branch and round, `3-coduck:split-height`, then `3-coduck:split-height:2`; `-r` takes the full name, the branch, or `BRANCH:N`, and reviews opened before keep their names. Without `-r`, a command takes the open review of your branch for your clone's product, in any clone of it. `open` takes no description when you have none yet; `describe` gives it later. `coduck worktree add PATH -b BRANCH` and `coduck pr checkout N` start a worktree or a pull request with its review. Push the branch before `ready`: it is refused with "push the branch first" until a remote branch holds the approved commit; a plain `git push REMOTE BRANCH` is enough, and `-o REMOTE` names one where two hold it. A clone with only a fork's remote needs `-p PRODUCT` once; never make a product, ask the user. `coduck held` lists writes that did not land; try again or drop only your own. In a page's address, write each slash of a name as `%2F`.
