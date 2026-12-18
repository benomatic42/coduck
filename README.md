# CoDuck

CoDuck is a code review tool for one machine. The author of a branch, usually an agent, opens a review with the
`coduck` command; the reviewer reads it in a web page served on localhost, comments on lines and on files, edits
Markdown files and approves. Every review lives in a git repository of CoDuck's own, the state repository, which also
holds products, projects and issues, as Markdown files, and comments on issues and projects, and CoDuck never merges,
never fetches and never moves a branch of a repo it reviews. In a partial clone, one made with a filter, git itself
fetches what the clone lacks when it is read: that is the user's choice of clone, not CoDuck's doing.

This file is the quickstart; the pages of the documentation, which [Documentation](#documentation) names, say what
CoDuck does, and the last of them, the [reference](https://github.com/evertlammerts/coduck/blob/main/docs/reference.md),
every feature in detail. Every command also explains itself with `-h`, `coduck skill` prints the instructions for agents
that ship with the installed version, `coduck docs` the pages of the documentation that ship with it, and `coduck
changes` what changed in it.

## Quickstart

You need git, Python 3.12 or newer, and [uv](https://docs.astral.sh/uv/). CoDuck is developed on Linux and runs on
macOS too; [Platforms](#platforms) says what macOS lacks. It does not run on Windows, which lacks the file locks and
process groups it uses.

1. **Install the command** from PyPI. `-p 3.12` picks the Python CoDuck is tested with:

   ```sh
   uv tool install -p 3.12 coduck
   coduck -h
   ```

   If your shell says `coduck: command not found`, uv has linked the command into a folder your path lacks. Run
   `uv tool update-shell` and open a new shell.

   Or from a release tag of a clone of CoDuck's repository, the newest tag in place of `v1.8.2`. An install from a
   tag, not from the working files, keeps a running server on code that does not change under it.

   ```sh
   git clone https://github.com/evertlammerts/coduck coduck
   uv tool install -p 3.12 "git+file://$PWD/coduck@v1.8.2"
   ```

   To upgrade later, run `coduck upgrade`; [Upgrading](https://github.com/evertlammerts/coduck/blob/main/docs/upgrading.md)
   says what it does, and what to type from a version before 1.7.1.

2. **Give the reviewer a name.** The server writes what you do in the page under a name, and refuses to start while
   git has neither `coduck.webuser` nor `user.name` set. `git config` sets a name for your user only with a long
   option, which has no short form:

   ```sh
   git config --global coduck.webuser YOURNAME
   ```

3. **Install the skill for your agents.** The author of a review is usually an agent, and it learns the `coduck`
   command from the skill that ships with the installed version. Write it where your agent reads its skills, in
   place of `FOLDER`; the skill section of
   [deploy/install.md](https://github.com/evertlammerts/coduck/blob/main/deploy/install.md#the-skill-for-agents)
   names the folders of the agents it knows:

   ```sh
   mkdir -p FOLDER/coduck && coduck skill > FOLDER/coduck/SKILL.md
   ```

   Write it again after every upgrade, so that the agents read the skill of the version that runs. An agent that
   may write only inside its workspace cannot write the state repository under `~/.local/state/coduck`, where
   every command writes, so allow that folder to it.

4. **Start the server** in a terminal of its own, since it holds that terminal while it runs. It serves the reviews,
   products, projects and issues of the state repository, on 127.0.0.1 only.

   ```sh
   coduck server run
   ```

   It prints `listening on http://127.0.0.1:8090/`. When another program holds the port it says so, and `coduck server
   run -p PORT` starts it on another; tell your agents that port, since they read it as 8090 unless you say otherwise.
   Until you give the state repository a remote the page says, under its bar, that nothing is backed up: the reviews are
   on this machine alone; `coduck state remote set URL` gives it one. To keep the server running without a terminal, as
   a user service of systemd on Linux, which also survives a logout where lingering is on, or as a launch agent on
   macOS, which runs while you are logged in, to back up the state repository and to reach the page from another machine
   through an ssh port forward, see
   [deploy/install.md](https://github.com/evertlammerts/coduck/blob/main/deploy/install.md).

5. **Make a product** for the repository whose branches you review, with the repository's URL as its origin, from
   any folder. A review is for a product, and `coduck review new` finds it by the remotes of the clone it runs in, so
   write in place of `ORIGIN` the URL of the clone's own remote, which `git remote get-url origin` prints there:

   ```sh
   coduck product new -o ORIGIN -t CoDuck
   ```

   It prints `created product 1-coduck`.

6. **Open a review**, as the author, in the worktree that has the branch checked out. Commit the work first, write
   the description to a Markdown file outside the worktree, so that no `git add` can commit it, whose first line is
   the title, a few words that name the change in at most 60 characters, and run:

   ```sh
   coduck -n docs-session review new /tmp/description.md
   ```

   It prints `opened review 1-coduck:split-height of split-height for product 1-coduck`: the review's name, made
   of its product and its branch, its branch and its product. The review is against the
   default branch of the repo; name another base with `-b`. `-n` gives the name the command writes under, here
   `docs-session`; see [Names](https://github.com/evertlammerts/coduck/blob/main/docs/reference.md#names).

7. **Review it**, as the reviewer, at `http://localhost:8090/`. Home shows the review among the other open reviews,
   marked as new for you, and so does the review list at `/reviews`. Open it, read the description on the Overview
   tab and the diffs on the Files changed tab, and click a line number to comment, or Comment on the file at the
   head of a file's card. In Scratch mode, the default, your comments and edits are drafts until you press Post all.

8. **Answer**, as the author, under the same name. `review show -u` prints what waits on you and ends with the
   review's version; `review wait` returns when the reviewer, or another session under another name, has added
   something other than a note or a change of the product or the labels after that version. In place of `THREAD`
   write the id of a thread that `review show -u` prints, and in place of `<version>` the version it ends with.

   ```sh
   coduck -n docs-session review show -u
   coduck -n docs-session review reply THREAD /tmp/answer.md
   coduck -n docs-session review wait -s <version>
   ```

   When the reviewer edited a file in the page, take the edit into your worktree and commit it, here for a reviewer
   called Ada:

   ```sh
   coduck -n docs-session review pull
   git commit -m "[Ada] Shorter troubleshooting paragraph"
   ```

9. **Finish.** When the reviewer is satisfied they approve, which keeps the review open for later changes. The
   author finishes what is still in flight, such as a push for a pull request, and then says so:

   ```sh
   coduck -n docs-session review ready
   ```

   Once the branch has landed, by a pull request or an ordinary `git merge` outside CoDuck, or the work is
   dropped, the reviewer presses Done. The review leaves the open sections of the list and its branch is free for a
   new review.

10. **Report and triage issues**, from any folder. An agent reports a defect it found, which lands in the inbox;
    triage reads the inbox and gives an issue its state. The report file starts with a line `# Title`, or the command
    takes the title with `-t`, and `-p` names the product of step 5:

    ```sh
    coduck -n docs-session issue new -p coduck -l defect /tmp/report.md
    coduck issue inbox
    coduck issue set 1 state todo
    ```

    The page shows the inbox too, at `http://localhost:8090/inbox`, where Accept and Cancel triage the issue shown; see
    [The inbox](https://github.com/evertlammerts/coduck/blob/main/docs/reference.md#the-inbox) and [Products, projects
    and issues](https://github.com/evertlammerts/coduck/blob/main/docs/reference.md#products-projects-and-issues).

## Platforms

CoDuck works on Linux and on macOS: the commands, the server and the page behave alike on both, and the tests run on
both. What macOS lacks is what systemd gives a run of a code block on Linux: the limits on its memory, its CPU share
and its number of processes. A run there is still bound by its time limit, its disk limit and its output limit, and
DuckDB's own memory setting is its memory limit, so a run that takes too much memory is not stopped for it. On macOS
the server runs as a launch agent of your user in place of a systemd service, as
[deploy/install.md](https://github.com/evertlammerts/coduck/blob/main/deploy/install.md) shows.

## Documentation

The pages of CoDuck's documentation are in `docs/` and ship with the package: `coduck docs` lists them, and
`coduck docs PAGE` prints one, as `coduck docs concepts`.

- [CoDuck](https://github.com/evertlammerts/coduck/blob/main/docs/index.md): where to start, and what each page says.
- [Concepts](https://github.com/evertlammerts/coduck/blob/main/docs/concepts.md): the four kinds of things CoDuck keeps,
  what each one is and how they relate.
- [Managing work](https://github.com/evertlammerts/coduck/blob/main/docs/managing-work.md): ways to use them, as a
  project, as an inbox to triage, or straight under a product, with the commands and what they print.
- [The CoDuck CLI, for agents and humans](https://github.com/evertlammerts/coduck/blob/main/docs/cli.md): the `coduck`
  command, and the ways of working with agents it supports.
- [A product](https://github.com/evertlammerts/coduck/blob/main/docs/product.md): its page, its origin, the labels it
  offers and its counts.
- [A project](https://github.com/evertlammerts/coduck/blob/main/docs/project.md): the brief, the board in its two
  layouts and its order, and the reviews of the work.
- [An issue](https://github.com/evertlammerts/coduck/blob/main/docs/issue.md): its text, its states and relations, the
  star, and the inbox where new issues are triaged.
- [A review](https://github.com/evertlammerts/coduck/blob/main/docs/review.md): reading a branch's change, commenting,
  suggesting, editing and approving it.
- [Writing](https://github.com/evertlammerts/coduck/blob/main/docs/writing.md): Markdown, diagrams, the files you
  attach, and links to issues and to files.
- [Running code](https://github.com/evertlammerts/coduck/blob/main/docs/running-code.md): blocks of SQL and Python that
  run from a review, on a version of DuckDB or a Python environment you choose.
- [Comments](https://github.com/evertlammerts/coduck/blob/main/docs/comments.md): threads on reviews, issues and briefs,
  and what an agent sees of them.
- [Finding things](https://github.com/evertlammerts/coduck/blob/main/docs/finding-things.md): the top bar, Home and its
  pins, the stars, the search, the lists and the way back.
- [The GitHub sync](https://github.com/evertlammerts/coduck/blob/main/docs/sync.md): keeping the issues of a product,
  the board of a project, or the Markdown files of a folder, equal to the issues of a repository or of a GitHub
  Project with `coduck gh sync`: a sync config, setting one up by questions with `coduck gh sync setup`,
  registering, listing, reading and retiring one, a sync run with its plan, its report and its log, what a sync run
  leaves for you to settle, a project sync, assignees and milestones, the watch that makes a sync run whenever
  something changed, and the comments of a mirrored thread.
- [Upgrading](https://github.com/evertlammerts/coduck/blob/main/docs/upgrading.md): the line that upgrades CoDuck, what
  the upgrade does in order, what it refuses and how to go back.
- [Issue File Header Specification](https://github.com/evertlammerts/coduck/blob/main/docs/headers.md): the form of
  the header that opens an issue's file, the fields it holds with their schema, and the cases a reader of headers
  can be checked against.
- [Reference](https://github.com/evertlammerts/coduck/blob/main/docs/reference.md): the exact description of every part
  of the page, every command, every format and every route, for looking things up.

## What CoDuck does not do

- It does not merge, push or fetch branches, and it never writes to a branch or a worktree, except for
  `coduck review pull`, which writes the worktree it runs in and the old text of each edit into the clone's objects, and
  for its own state repository. It pushes only the state repository's `main`, reviews and comments refs to its
  remote: the server, the test of a new remote, and `coduck state join`, for the one commit that takes its letter.
- It brings the state of two machines together only through the remote of the state repository, and never by a merge of
  histories: the server fetches what other instances pushed there, takes it in, and makes what this instance wrote
  meanwhile again on it, each write landing or held back with its reason (see [The remote of the state
  repository](https://github.com/evertlammerts/coduck/blob/main/docs/reference.md#the-remote-of-the-state-repository));
  it never forces a push, never prunes, and deletes nothing at the remote or here. Besides the server, only `coduck
  state join` and `coduck state migrate`, before [the step to format
  9](https://github.com/evertlammerts/coduck/blob/main/docs/reference.md#the-step-to-format-9), fetch from that remote
  and take in what it holds further than this machine; no other command does.
- It has one reviewer and no accounts: whoever reaches the page writes as `coduck.webuser`.
- It reviews branches of repos on the machine the server runs on.
- It runs a code block only when someone asks for it in the page, never for a command and never on reading; it
  installs nothing for a run and keeps no environment of its own.

## Licence

CoDuck is released under the MIT licence; see `LICENSE`. The page ships three libraries, unchanged, under
`src/coduck/page/vendor/`, each with its licence beside it: Highlight.js with its GitHub theme (BSD 3-Clause),
markdown-it (MIT) and Mermaid (MIT). The Mermaid file holds the code of the projects it is built from, and lists
their licences at its end.
