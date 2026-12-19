# Installing and upgrading CoDuck

CoDuck runs on a Linux machine as one user service of systemd, or on a Mac as one launch agent of launchd: the review
server, which the reviewer reaches in a browser, beside the `coduck` command that the authors and agents run in their
clones. The steps below are for Linux; "On macOS" below gives the agent in their place. These are the steps for the
first install, for an upgrade, for the upgrade to 1.0.0 and its undo, for the upgrade from the version named
redline, for the marks of the reviews in herdr, and for the backup and restore of the state repository, which holds
the reviews, the products, projects and issues and the comments on them, with its remote. `docs/reference.md` describes
what CoDuck does.

## What it needs

- Linux with systemd, which runs a service manager for each user who is logged in, and for a user with lingering
  on (below) also while nobody is; or macOS, where launchd runs the agent while the user is logged in.
- git, Python 3.12 or newer, and [uv](https://docs.astral.sh/uv/), which installs the command.
- For running code blocks in the page, what [Running code blocks](#running-code-blocks) below names: for SQL a
  DuckDB command line program, installed or built in the branch's worktree, or `uv`; for Python the branch's
  `.venv` or `uv`.
- For the GitHub sync, `coduck gh sync`: gh, GitHub's command line program, on the path and logged in with
  `gh auth login`. Nothing else of CoDuck needs it but `coduck gh pr checkout` and `coduck gh pr watch`.

## First install

1. Install the command, from PyPI or from a release tag of a clone of CoDuck's repository. uv links it as
   `~/.local/bin/coduck`, and the service below runs it from there. Where `UV_TOOL_BIN_DIR`, `XDG_BIN_HOME` or
   `XDG_DATA_HOME` is set, uv links it elsewhere: then put that path in the unit's `ExecStart` line. `-p 3.12` picks
   the Python CoDuck is tested with.

   ```sh
   uv tool install -p 3.12 coduck
   ```

   From a clone, install from a tag, never from the working files, so that the server never runs code that is
   still changing. uv builds the command from the tagged commit, here with the newest tag in place of `v1.8.3`:

   ```sh
   git clone <the URL of CoDuck's repository> coduck
   uv tool install -p 3.12 "git+file://$PWD/coduck@v1.8.3"
   ```

   `coduck version` then prints the version installed.

2. Check that lingering is on for your user, so that the server runs with no session open:

   ```sh
   loginctl show-user "$USER" -p Linger
   ```

   If it prints `Linger=no`, turn lingering on with `sudo loginctl enable-linger "$USER"`.

3. Write the unit of the service as `~/.config/systemd/user/coduck.service`, after `mkdir -p ~/.config/systemd/user`
   where that folder is not there yet. These are the lines of `deploy/coduck.service` in CoDuck's repository; from
   a clone, copy that file:

   ```ini
   [Unit]
   Description=coduck review server on 127.0.0.1:8090

   [Service]
   ExecStart=%h/.local/bin/coduck server run
   # Write your own PATH here: the user manager's lacks the folders of git and uv wherever Homebrew, Nix or a
   # distribution put them, and runs of code blocks use it too.
   Environment=PATH=%h/.local/bin:/usr/local/bin:/usr/bin:/bin
   Restart=on-failure
   RestartSec=5

   [Install]
   WantedBy=default.target
   ```

   The service's path is the one line of the unit that is yours to write: put in it the folders of `git` and of `uv`,
   which `command -v git uv` prints, and of any program a run of a code block needs, before the standard folders.
   Where git lives in none of the folders the unit names, as on NixOS, Homebrew on Linux or a distribution that puts
   it elsewhere, the server cannot start git and says that git is not on its path.

   The server listens on port 8090; for another, add `-p PORT` to the `ExecStart` line. It writes as the reviewer's
   name, `coduck.webuser` or else git's `user.name`, as git gives them for the state repository, and refuses to
   start when git gives neither. Set one of them for your user or in the state repository, as under "Names and
   settings" below.

4. Reload the user manager, enable the service and start it. The systemctl and journalctl lines pass a long
   option, which has no short form, to reach your own service manager and its journal instead of the system's:

   ```sh
   systemctl --user daemon-reload
   systemctl --user enable coduck.service
   systemctl --user start coduck.service
   journalctl --user -u coduck.service
   ```

   The server's journal starts with `listening on http://127.0.0.1:8090/`, and the server restarts by itself when
   it fails. `http://localhost:8090/` then opens Home in a browser on the same machine.

5. Write the skill for agents where they read it, as under "The skill for agents" below.

6. Make a product for each repository whose branches you review, with the URL of that repository as its origin,
   so that `coduck review new` in a clone of it finds the product by the clone's remotes:

   ```sh
   coduck product new -o https://example.test/team/tool -t "The tool"
   ```

7. Give the state repository a remote, as under "The remote of the state repository" below, so that what CoDuck
   keeps there is not on this machine alone; making git able to push there, with an ssh key or a credential helper,
   is yours. Until you do, every page says so under its bar. Then set up the hourly backup, as under "Backing up
   the state repository".

## On macOS

macOS has no systemd, so the server runs as a launch agent of your user, labelled `com.evertlammerts.coduck`. It starts
when you log in, starts again within five seconds when it fails, and writes what it prints to
`~/Library/Logs/coduck.log`. Install the command as in step 1 above, and set the reviewer's name as under "Names and
settings" below, so that the server can start. Then write the agent as
`~/Library/LaunchAgents/com.evertlammerts.coduck.plist`, after `mkdir -p ~/Library/LaunchAgents` where that folder is
not there yet. These are the lines of `deploy/coduck.plist` in CoDuck's repository; from a clone, copy that file.
Launchd reads no `~` and no variable, so write your own home folder in place of `/Users/USER` in the three paths, and
write your own PATH in the one line that holds a path: the folders of `git` and of `uv`, which `command -v git uv`
prints (Homebrew puts them in `/opt/homebrew/bin`), and of any program a run of a code block needs, before the standard
folders. An agent's path is not your shell's, so the folder `~/.local/bin` is in it only because the line names it. The
first path of `ProgramArguments` is where uv linked the command, `~/.local/bin/coduck`; where `UV_TOOL_BIN_DIR`,
`XDG_BIN_HOME` or `XDG_DATA_HOME` is set, uv links it elsewhere, and `command -v coduck` prints where: write that path
there.

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.evertlammerts.coduck</string>
    <key>ProgramArguments</key>
    <array>
        <string>/Users/USER/.local/bin/coduck</string>
        <string>server</string>
        <string>run</string>
    </array>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>/Users/USER/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
    </dict>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <dict>
        <key>SuccessfulExit</key>
        <false/>
    </dict>
    <key>ThrottleInterval</key>
    <integer>5</integer>
    <key>StandardOutPath</key>
    <string>/Users/USER/Library/Logs/coduck.log</string>
    <key>StandardErrorPath</key>
    <string>/Users/USER/Library/Logs/coduck.log</string>
</dict>
</plist>
```

The server listens on port 8090; for another, add `<string>-p</string>` and `<string>PORT</string>` after `run`.
`plutil -lint ~/Library/LaunchAgents/com.evertlammerts.coduck.plist` checks the file. Load the agent once, with
launchctl in your own domain, and take it out again when you stop or upgrade the server:

```sh
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.evertlammerts.coduck.plist
launchctl bootout gui/$(id -u)/com.evertlammerts.coduck
```

`launchctl print gui/$(id -u)/com.evertlammerts.coduck` shows its state and its process, and the log starts with
`listening on http://127.0.0.1:8090/`; the page is `http://localhost:8090/`. To upgrade, take the agent out, install
the new version as in "Upgrading", write the plist again when the new one differs, and load the agent again. Then
write the skill for agents, as under "The skill for agents". The hourly backup below is a timer of systemd; on a
Mac, run the script by hand, or from a launch agent of your own that starts it every hour.

## Reaching the page from another machine

The server listens on 127.0.0.1 only. To read the reviews in a browser on another machine, forward a port of that
machine to the server over ssh, with the same port number on both ends: the server refuses a request whose `Host`
header names another port. Connect from the other machine with the forward, the server's machine in place of
`HOST`:

```sh
ssh -L 8090:localhost:8090 HOST
```

or add `LocalForward 8090 localhost:8090` to the block of that machine in the other machine's `~/.ssh/config`, so
that every connection forwards it. While the connection is open, `http://localhost:8090/` on the other machine opens
Home.

## Upgrading

From 1.6.0 on, CoDuck installed as a uv tool upgrades with one command, run by the version you upgrade to. It takes
the steps below, in their order, with a backup of the state repository after the stop: it stops the service, backs
up, installs the new version, migrates, starts the service again and writes the skill. It installs from the source
that the line you type names, which for `coduck upgrade` is where the installed version came from; a line with
`uvx` names its own, so a line for PyPI typed where CoDuck came from a clone moves it to PyPI. It never writes the
unit or the launch agent's file; where the new version's differs from yours, write it again as step 4 says. From
1.7.1 on, installed from PyPI or from a tag of a clone, once a fetch in the clone brought the new tag:

```sh
coduck upgrade
```

From 1.6.0, 1.6.1 or 1.7.0, installed from PyPI:

```sh
uvx coduck@latest upgrade
```

From 1.6.0, 1.6.1 or 1.7.0, installed from a tag of a clone, once a fetch in the clone brought the new tag, with the
clone's full path in place of `CLONE` and the newest tag in place of `v1.8.3`. uv names the source of the command it
runs with a long option, which has no short form:

```sh
uvx --from "git+file://CLONE@v1.8.3" coduck upgrade
```

From 1.6.0 on, installed from a wheel file or a folder, from the new file or folder, with its path in place of
`FILE`, by the same long option of uv:

```sh
uvx --from FILE coduck upgrade
```

Typed again after the install, each of these lines finishes what is left, or says that nothing is left to do, while
the version it goes to is the one installed; a newer one that came out meanwhile it upgrades to. Stop a server you
started yourself, not as the service, before the upgrade, and start it again after. The upgrade
writes the skill of the new version to each file that the git setting `coduck.skillpath` names, which may be set more
than once. `git config` sets it for your user, and adds each file beside the others, with long options, which have no
short form; here for Claude Code and for Codex:

```sh
git config --global --add coduck.skillpath ~/.claude/skills/coduck/SKILL.md
git config --global --add coduck.skillpath ~/.agents/skills/coduck/SKILL.md
```

`coduck docs upgrading` prints the page of the documentation on the upgrade: what it does, what it refuses and what
to do then, and how to go back. The steps by hand below are for CoDuck installed with pip or pipx, or without uv, and
for an upgrade from a version before 1.6.0.

The upgrade to 1.0.0 from an earlier version has a section of its own below; follow that one for it.

The upgrade to 1.6.0 from an earlier version changes the words of the command: each command names its thing first and
what it does second, and 1.6.0 refuses each spelling of the versions before that changed, so a service, a launch agent
or a backup script that still runs one stops working. `coduck changes -s 1.5.0` prints what each command became. Before
the server starts again: in step 3, run `coduck state migrate`, as for every upgrade; in step 4, write the unit again
from `deploy/coduck.service` of 1.6.0, whose `ExecStart` line runs `coduck server run`, and reload the user manager, or
on a Mac write the plist again from `deploy/coduck.plist`, whose `ProgramArguments` are the command, `server` and `run`;
and put the backup script of 1.6.0 in place of the one before, as under "Backing up the state repository", since it runs
`coduck state backup DIR NAME`. Then write the skill again, as step 5 says.

The upgrade to 1.7.0 changes one spelling of the command: the command that checks out a pull request and opens its
review is now `coduck gh pr checkout`, with CoDuck's own options after `checkout`, and its older spelling is refused,
so a script or the instructions of an agent that run it stop working. `coduck changes -s 1.6.1` prints what changed.
Nothing stored changed, the unit of the server, the launch agent and the backup script stay as they are, and the
migration of step 3 finds nothing to do.
Write the skill of 1.7.0 where agents read it, as step 5 says. To show the open reviews of each agent session in
herdr, install the unit of the marks, as under "The marks in herdr".

1. Where the state repository has a remote, see in the page, under the cog's Remote, that the last push went
   through and refused no ref, so that the remote holds what the state repository holds. Then stop the server, so
   that no server of the older version writes while the new one is installed and its migration runs. The systemctl
   lines of this section pass the same long option as in the first install:

   ```sh
   systemctl --user stop coduck.service
   ```

2. Install the new version, with its number in place of `X.Y.Z`; uv replaces the installed command. From PyPI:

   ```sh
   uv tool install -p 3.12 coduck==X.Y.Z
   ```

   Or from the new tag, once a fetch in your clone brought it, with the clone's full path in place of `CLONE`:

   ```sh
   uv tool install -p 3.12 "git+file://CLONE@vX.Y.Z"
   ```

3. Run the new version's migration, with the server still stopped, from a folder inside no git repository, such as
   a new empty folder: run inside a repo, it would also bring in what that repo still keeps from before 1.0.0.

   ```sh
   mkdir -p ~/coduck-migration && cd ~/coduck-migration
   coduck state migrate
   ```

   A release that changes how reviews or comments are stored brings the step that rewrites them, and the migration
   takes it: one commit on each review and each ref of comments in the older form, which it names in a line such as
   `brought 12 reviews to format 9 and 2 refs of comments to format 3 in the state repository`. Where the state
   repository has a remote, it first fetches it and takes in what the remote holds further than this machine, as
   the server does, and pushes nothing. That is what a machine meets that upgrades after another machine of its
   remote did: the remote holds each of those refs one commit further, in the newer form already, so the migration
   takes them in, says so in a line such as `took 83 refs of comments in from the remote of the state repository`,
   which names `main` and the reviews too where they moved, and rewrites only what is still in the older form. With
   nothing to rewrite it rewrites nothing and prints `every review of the clones is in the state repository` and
   `every review and every ref of comments of the state repository is in the format this version reads`. Where this
   machine holds commits of one of those refs that the remote lacks, the migration refuses, rewrites nothing and
   exits 1, naming the ref: install the older version again and start its server so that it pushes, or mend the ref
   by hand, then run `coduck state migrate` again. Where this machine and the remote each hold commits of a ref that
   the other lacks, the line says so, and the ref is mended by hand. Until it ran, the new version refuses the
   reviews and comments of the older form. Upgrading to 1.8.0 or later, it brings every ref of comments, those on
   issues and on projects, to format 3, in which a message has an id and one thread of an issue can be the mirrored
   thread: a version before 1.8.0 reads none of them from then on, so every machine that shares the state
   repository through its remote is upgraded too, and none of them runs a server of a version before beside one
   of 1.8.0. Upgrading to 1.5.0 or later, it last brings in each pinned project,
   pinned view and star of the `pins.json` that the older version left in `~/.local/state/coduck/`, as a pin made
   now, and says so in a line such as `brought 3 pinned projects, 2 pinned views and 4 stars of PATH into the state
   repository; the file is left as it was`; a file it cannot read it names, and brings nothing of. It does so only
   while nothing but the migration wrote the pins, so a run after one that stopped finishes it; once you pinned,
   unpinned, starred or renamed anything, every later upgrade's migration reads no pins file and says `the pins are
   in the state repository already, so the pins file PATH is left as it was and not read`, so it brings back
   nothing you unpinned since. It leaves the file as it was, so the older version, installed again, finds its pins
   there as it left them.

4. When the new version's `deploy/coduck.service` differs from your unit, write the unit again as in step 3 of the
   first install and reload the user manager. Then start the server again. The systemctl lines pass the same long
   option as in the first install:

   ```sh
   systemctl --user daemon-reload
   systemctl --user start coduck.service
   ```

   The server pushes what the migration wrote at its start, each ref a fast forward of what the remote holds. From
   then on a version before reads none of the rewritten reviews; going back is a restore from the backup taken
   before, as under "Restoring the state repository from the backup".

5. Write the skill of the new version where agents read it, as under "The skill for agents".

The reviews, products, projects and issues live in the state repository, and from 1.5.0 the pins and the stars too,
in its ref `refs/coduck/pins/home`; the drafts live beside it in `~/.local/state/coduck/`, so an upgrade or a restart
loses none of them. A pin or a star made with 1.5.0 or later is in that ref alone: an older version installed again
shows the pins of its own `pins.json`, as they were when it last wrote them. Going back from 1.2.0 to 1.1.0
after a star was set leaves a pins file 1.1.0 cannot read: it says so where the pinned projects would be, until the
file is moved away or the stars are taken away with 1.2.0 first. Going back from 1.1.0 to 1.0.0 after a view was
pinned does the same, until the views are unpinned with 1.1.0 first.

## Upgrading to 1.0.0

1.0.0 keeps every review in the state repository, under a name of its own, as `12-fix-the-split`, and nothing of it in
the clone of its branch. A version before it kept each review in its clone as the ref `refs/coduck/N`, named `REPO/N`.
The command lines of this section and of "Upgrading from redline" are spelled as 1.6.0 and later spell them; for a
version from 1.0.0 to 1.5.0, the table in CoDuck's changelog, `src/coduck/CHANGELOG.md`, gives the spelling of each.
`coduck state migrate` brings those reviews in, from the repos that earlier versions registered, as the list
`~/.local/state/coduck/repos` names them, and from the repo it runs in. It brings each review that a clone keeps in an
older format to format 7 there first, by the steps of the earlier versions. Then it plans by reading alone, copies each
review into the state repository with its whole history and one commit more, makes a project for each project name the
reviews carry and issues of the epic files that the branch of an open review adds and of their tasks, all in one step,
checks what it wrote, and only then takes the reviews out of their clones. It never pushes and never fetches from a
remote. Every review needs a product: the one whose origin is a remote of its clone, or else the one a map file gives.
These are the steps, in this order:

1. Tell every session that waits on a review before you start. A wait of the older version that still runs ends
   when the migration takes its review out of its clone, with exit 1 and `there is no review N`, which a session
   may take for a deleted review; each session starts `coduck review wait` again after the upgrade, with the skill
   of the new version.
2. Stop the service, as in step 1 of "Upgrading". Nothing may write to a review until the migration is done.
3. Back up with the backup script of the version still installed, into a folder that outlives the upgrade, here
   `~/coduck-before-1.0.0`, and copy the drafts beside it. That script writes `REPO.bundle`, a bundle of the reviews
   of each registered repo, and, when there is a state repository, `state/state.bundle`, one of it, from which the
   undo below restores:

   ```sh
   coduck-backup ~/coduck-before-1.0.0
   cp -a ~/.local/state/coduck/drafts ~/coduck-before-1.0.0/drafts
   ```

4. Install 1.0.0, as in step 2 of "Upgrading".
5. Make sure every repository with reviews has its product, with the repository's URL as its origin, as in step 6
   of the first install: `coduck product list` lists them with their origins. For the reviews of a clone whose
   remotes fit no product's origin, or the origins of several, write a map file, as
   `~/coduck-before-1.0.0/products.map`: one line per project name that such a review carries, the name, a space and
   the product, and a line `* PRODUCT` for the rest. A product is named in full, by its id or by its words:

   ```text
   split-view 1-the-tool
   * 2-notes
   ```

6. Run the migration from a folder inside no git repository, such as a new empty folder: run inside a repo, it
   brings that repo's reviews in too. Leave out `-m FILE` when every clone's remotes give a product:

   ```sh
   mkdir -p ~/coduck-migration && cd ~/coduck-migration
   coduck state migrate -m ~/coduck-before-1.0.0/products.map
   ```

   It prints a line per review, as `tool/3: review tool3-fix-the-split, product 1-the-tool`, a line per issue,
   project or addition it makes, and a summary, as `moved 12 reviews of 2 clones into the state repository; made 3
   projects and 4 issues`. What it refuses it says on standard error, after `coduck:`, and exits 1. A refusal while
   it plans writes nothing in the state repository, and one in its checks leaves every clone as it was. Mend what it
   names and run it again: a second run does what is left and no more, and prints `every review of the clones is in
   the state repository` when nothing is. A path of the list where git reads no repository, as a clone that moved,
   is passed over with a line that says so: run `coduck state migrate` once more inside that clone, where it is now.
7. Check what came in before anything else can write: `coduck review list -a` lists every review under its new
   name, `coduck state problems` finds nothing that was not there before, `coduck review show -r NAME` shows a
   review as it was, and
   `git for-each-ref refs/coduck/` in each clone prints nothing. When anything is not as it should be, do not start
   the service: undo the upgrade, below. A run that was stopped, or that failed, is undone from the backup in the
   same way, as "Undoing the upgrade to 1.0.0" says, and then run again.
8. Replace the backup script and the unit of its service with those of 1.0.0, as under "Backing up the state
   repository": the script of 1.0.0 takes the folder alone. Then start the service, as in step 4 of "Upgrading",
   and write the skill of 1.0.0 where agents read it.

What the migration leaves in a clone is its branches, its other refs, its configuration and its objects as they
were; only the refs `refs/coduck/N` go, once their reviews are in the state repository. A review a version before
format 6 kept under `refs/redline/N` comes in the same way. An archive that `coduck push` of an earlier version
filled stays as it is: 1.0.0 neither reads nor writes it.

### Undoing the upgrade to 1.0.0

Decide before the service of 1.0.0 starts: once it has pushed the state repository to its remote, the remote holds
the reviews of 1.0.0 and nothing moves it back. Until then, with the service stopped:

1. Install the version before, as in step 2 of "Upgrading", as `coduck==0.23.0`.
2. In each clone, bring back the refs of the reviews from its bundle, `REPO.bundle` of the backup folder, its path
   in place of `BUNDLE`. The `+` sets each `refs/coduck/N` to the commit the bundle holds, also where the migration
   took the ref out or moved it on to a newer format before it refused:

   ```sh
   git fetch BUNDLE "+refs/coduck/*:refs/coduck/*"
   ```

3. Move the state repository aside, as to `~/.local/state/coduck/state.git.after-1.0.0`, and, when there was a state
   repository before the migration, restore it from its bundle in the backup folder, `state/state.bundle`, as under
   "Restoring the state repository from the backup".
4. Start the service; the page lists the reviews as they were.

## Upgrading from redline

Through 0.14.3 CoDuck was named redline: its command, its service, its settings, its state folder and the refs of
its reviews carried that name. The upgrade from it to 1.0.0 is the upgrade to 1.0.0 above with these differences,
in this order. A clone whose folder you rename, such as a clone named after redline, needs `git worktree repair` for
its worktrees; the migration passes over its old path, so run it once more inside the clone, where it is now.

1. Tell every session that waits on a review before you start, as in step 1 above.
2. Write a bundle of every registered repo's reviews with the old command, `redline bundle FILE`, to a folder that
   outlives the upgrade. A fetch from such a bundle brings the reviews back under `refs/redline/`.
3. Stop the old service and take it out of the user manager, and remove the old command. The systemctl lines pass
   the same long option as in the first install:

   ```sh
   systemctl --user stop redline.service
   systemctl --user disable redline.service
   rm ~/.config/systemd/user/redline.service
   uv tool uninstall redline
   ```

4. Install the new command, as in step 1 of the first install.
5. Where `redline.webuser` or `redline.cliuser` is set in git's configuration, set `coduck.webuser` and
   `coduck.cliuser` to the same values for your user, before the migration: the step to format 2 reads the first of
   them.
6. Make the products and run `coduck state migrate`, as in steps 5 to 7 above. It first takes over
   `~/.local/state/redline/`, the registered repos and the drafts, and removes that folder; then it brings every
   review in, those under `refs/redline/<number>` among them.
7. Put the new unit in place and start it, as in steps 3 and 4 of the first install.
8. Write the skill where agents read it, under its new name, and remove the old one there.
9. Change a backup that runs `redline bundle` or `redline push` to run the backup script below.
10. In the browser, paste the key that `coduck server key` prints when the page asks for it. Every review shows as
    unread once, because the page kept what you had seen under the old name.

From 0.14.3 on, every diff CoDuck makes uses git's default algorithm whatever git's settings say. An earlier
version followed an algorithm that a user's settings name for one of git's rule sets, on files that the attributes
assign that rule set, so for such a user threads may now sit elsewhere than before; `diff.algorithm` alone never
reached CoDuck's diffs.

## Names and settings

CoDuck has six settings, all git configuration keys, and reads them in one place: the git configuration of the state
repository, with git's own layering, so that the state repository's own configuration wins over the user's, and the
user's over the machine's, and a setting in git's environment wins over all of them. The configuration of a clone, or of
the folder a command runs in, is never read. Before the state repository exists, only the user's and the machine's are
read. Two of the settings are names, below; three, `coduck.runseconds`, `coduck.runmemory` and `coduck.rundisk`, are the
limits of a run, under "Running code blocks"; and `coduck.skillpath`, which may be set more than once, names the files
that `coduck upgrade` writes the skill to, under "Upgrading". `coduck.webuser` is the name the server writes as, the
name of whoever acts in the page; it defaults to git's `user.name`, read the same way, and the server refuses to start
when neither is set. `coduck.cliuser` is the name a `coduck` command writes as when its `-n NAME` gives none; it
defaults to `agent`, and the sessions that pass no name share it. A name is one line that git stores as a commit's
author exactly as given: no `<` or `>`, and no white space, control character or one of `,:;"'\` at either end, the
characters git trims from a name (it keeps a `.`). The server and every command but `review list`, `issue list`, `issue
inbox`, `issue show`, `issue comments`, `project list`, `project show`, `project comments`, `product list`, `product
show`, `server key`, `state list`, `state folder`, `state switch`, `state join`, `state remote show`, `state remote
set`, `state remote remove`, `state backup`, `state migrate`, `state problems`, `held list`, `held retry`, `held drop`,
`link`, `changes`, `skill`, `docs`, `version`, `upgrade`, `gh pr link`, `gh pr watch`, `gh sync show`, `gh sync status`,
`gh sync diff`, `gh sync take`, `gh sync retry`, `gh sync log`, `gh sync retire`, `herdr marks watch`, `herdr marks
once` and `herdr marks line`, which read no names (`issue show` and `project show` read them with `-u`, and `state
migrate` for a review in format 1 alone), refuse to run when the two names are equal, ignoring case, so `agent` and
`AGENT` clash; a command refuses the same way a name from `-n` that is the web user's. The one environment variable of
its own, `CODUCK_STATE_HOME`, and its config file name the state folder, as "Where the state folder is" in the reference
says.

Agents that pass their session's name with `-n` need no `coduck.cliuser`. To show the reviewer in the page as `Ada`
rather than as their `user.name`, set `coduck.webuser`, for every user of the machine, for your own user, or in the
state repository alone. `git config` names the first two layers with a long option, which has no short form:

```sh
sudo git config --system coduck.webuser Ada
git config --global coduck.webuser Ada
git -C ~/.local/state/coduck/state.git config coduck.webuser Ada
```

Settings in git's environment, `GIT_CONFIG_COUNT` with `GIT_CONFIG_KEY_0`, `GIT_CONFIG_VALUE_0` and so on, win over
every file; the tests set the names that way.

Every write records its side, the server's the reviewer's, a message that a command posts for the reviewer with
`-w` the reviewer's too, and every other write of a command an agent's, so a change of `coduck.webuser` changes
nothing in the reviews that exist; what the page, and a command with `-w`, writes from then on carries the new name.

The commits on a review ref are not signed: their author and committer are the screen name of whoever acted, with
an empty email.

## Running code blocks

The server runs a `sql run` or `python run` block when someone presses Run on it in the page, and never otherwise.
A run has the permissions of the user the service runs as, and the network as it is. CoDuck itself reaches the
network only through uv, which fetches what a run needs while it prepares; what a block's script does on the
network, as a SQL block's `INSTALL` of an extension, is the script's own. What it needs on the machine, each for
what it runs ("What a block runs on" in `docs/reference.md` has the whole list):

- DuckDB's command line programs installed as `~/.duckdb/cli/VERSION/duckdb`, as DuckDB's install script puts
  them. They run at once.
- `uv` on the service's path, for the released versions that are not installed and for run specifications. uv
  fetches what its cache lacks on the first run that needs it, from the indexes of the user's own uv settings.
- The user's systemd manager, which a user service has, for the scope that holds a run's memory limit and ends
  every process of it. Without one the time and output limits still hold, and DuckDB's own memory setting is the
  limit.
- For a duckdb-python branch, its worktree's `.venv`: a run imports duckdb there once before the script, which
  rebuilds an editable install with the service's own environment and path.

The unit sets the service's path, which you write as in step 3 of the first install, since the user manager's own lacks
the folders of the programs you installed yourself. A run's script, and what a run starts while it prepares, as the
build of an editable install, find programs on that path alone: add the folder of any other program they need to the
unit's `Environment=PATH=` line, then reload the user manager and restart the service. On macOS the same line of the
plist, `PATH`, is that path; after a change, take the agent out with `bootout` and load it again with `bootstrap`, as
[On macOS](#on-macos) shows.

Three settings, git configuration keys read as every setting is, from the state repository's configuration and its
layers, at each run, bound a run: `coduck.runseconds`, the seconds its script may run, 60 by default,
`coduck.runmemory`, the memory it may take, `4G` by default, and `coduck.rundisk`, what it may write into its folder,
`4G` by default: a number of bytes, or a number followed by `K`, `M`, `G` or `T` (powers of 1024), with a `B` after
either if you like and the letters small or capital, as `512m` or `2048KB`. Preparing, a fetch or a build, is outside
all three. To give the runs of your user other limits, `git config` names that layer with a long option, which has no
short form:

```sh
git config --global coduck.runseconds 120
git config --global coduck.runmemory 8G
git config --global coduck.rundisk 8G
```

Every request about runs carries a key, which the server makes at its first start as `key` in the state folder,
`~/.local/state/coduck/key`, readable by you alone. Print it with `coduck server key` and give it to the page the
first time you run a block in a browser; the page keeps it there. Never put it in a file another account can read,
and do not let an agent run `coduck server key`: whoever holds the key can run code as you through the server.

A run's folder is in the state folder, under `~/.local/state/coduck/runs/`, which the server makes for you alone, and
not in `/tmp`, which other accounts share and which on some machines lives in memory. A run may write there what
`coduck.rundisk` allows, 4 GB by default, which is what DuckDB puts aside when a query does not fit in memory. A server
that was killed leaves its runs' folders, and the next one to start removes them. When that folder, or the key, is not
yours alone (a link, another kind of file, another owner, or open to other users), runs are off and the page says why,
while the review server serves as before: remove or fix what the reason names and restart the server.

## The skill for agents

The skill for agents ships with the command: `coduck skill` prints the one of the installed version. After the
first install and after every upgrade, write it where your agents read their skills from, a folder named after
the skill in their skills folder, in place of `SKILLS` here:

```sh
mkdir -p SKILLS/coduck
coduck skill > SKILLS/coduck/SKILL.md
```

Claude Code reads `~/.claude/skills/coduck/SKILL.md` and Codex reads `~/.agents/skills/coduck/SKILL.md`, so for
Claude Code `SKILLS` is `~/.claude/skills`, and for Codex `~/.agents/skills`. An agent that runs in a sandbox which
writes only inside its workspace cannot write the state repository under `~/.local/state/coduck`, where every
command writes, so allow that folder to it.

Two parts of the skill use the integrations of the command. The way from an approved review to a merged pull request
runs `coduck gh pr link` and `coduck gh pr watch`, and the second needs gh where the agent runs, logged in with
`gh auth login`; a discussion of one thread runs `coduck herdr discuss`, which needs herdr and writes its file under
`~/.local/state/coduck/herdr/`. Where an agent has neither program, it follows the rest of the skill as before.

## The marks in herdr

`coduck herdr marks watch` shows in herdr's sidebar which agent sessions have open reviews and which of those wait on
the reviewer, as `docs/reference.md` says under "herdr". It runs as a second user service of systemd beside the
server. Write its unit as `~/.config/systemd/user/coduck-herdr-marks.service`. These are the lines of
`deploy/coduck-herdr-marks.service` in CoDuck's repository; from a clone, copy that file:

```ini
[Unit]
Description=coduck herdr marks: the open reviews of each agent session in herdr
After=coduck.service

[Service]
ExecStart=%h/.local/bin/coduck herdr marks watch
# Write your own PATH here: the user manager's lacks the folder of herdr wherever its installer put it.
Environment=PATH=%h/.local/bin:/usr/local/bin:/usr/bin:/bin
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
```

The unit's path is yours to write: write your own PATH in the one line that holds a path, with the folder of `herdr`,
which `command -v herdr` prints, before the standard folders. Where the server listens on another port than 8090, add
`-p PORT` to the `ExecStart` line. Then reload the user manager, enable the service and start it. The systemctl and
journalctl lines pass the same long option as for the server, which has no short form, to reach your own service
manager and its journal:

```sh
systemctl --user daemon-reload
systemctl --user enable coduck-herdr-marks.service
systemctl --user start coduck-herdr-marks.service
journalctl --user -u coduck-herdr-marks.service
```

The marks are tokens that herdr's sidebar shows where its configuration names them: `$rv` holds a glyph for each open
review of the session that is new for the reviewer, `$rq` one for each other open review, and `$of`, on the pane of a
discussion that `coduck herdr discuss` opened, the session or the review it is of. A slot expires 90 seconds after
the marks last set it, so the marks of a service that stopped fade by themselves. An example of the sidebar's rows in
herdr's configuration, for the agents and for the workspaces, in the colours of `coduck herdr marks line`:

```toml
[ui.sidebar.agents]
rows = [
  [
    "state_icon",
    "terminal_title_stripped",
    { token = "$rv", fg = "#fab387" },
    { token = "$rq", fg = "#9399b2" },
    { token = "$of", fg = "#6c7086" },
  ],
]

[ui.sidebar.spaces]
rows = [
  ["state_icon", "workspace", { token = "$rv", fg = "#fab387" }, { token = "$rq", fg = "#9399b2" }],
]
```

For a session's status line, `coduck herdr marks line NAME COLUMNS USED` prints the links to its reviews, as
`docs/reference.md` says. On a Mac, run `coduck herdr marks watch` in a terminal of its own, or from a launch agent
of your own made as the server's is.

## The remote of the state repository

The server pushes the state repository, its `main`, its reviews and its comments refs, to a remote of its own within
seconds of every change, never forcing, and fetches from it what other instances of yours pushed there, every 10 seconds
while a page is open and every 2 minutes otherwise, into `refs/incoming/` of the state repository, a place of its own;
it then takes in what came and makes what this machine wrote meanwhile again on it. `coduck state join` fetches it too,
while it makes a state repository of it on another machine: to build that state repository, where an earlier run did
not, then before each try to take a letter there and once more to see that the remote took it. `coduck state migrate`
fetches it before the step to format 9, takes in what it holds further than the state repository and compares the
rest; no other command fetches. The remote is
an ordinary git remote of yours elsewhere, private unless you decide otherwise: an empty private repository at a git
host, or a bare repository on another disk. Never use the repository of a product's code, which CoDuck refuses. Set it
with the command, an address of the example host in place of yours, or in the page, with the cog's Remote:

```sh
coduck state remote set git@example.test:you/coduck-state.git
```

The setting is the key `remote.origin.url` of the state repository's own configuration, which the command and the page
write and nothing else; `coduck state remote show` prints it and `coduck state remote remove` takes it away. Before it
writes the key, the command, or the server for the page, pushes what there is to the address as a test, within 15
seconds, and sets nothing when that fails: it says git's words, as `coduck: the remote was not set: WORDS`. The test
sends everything the remote lacks, every review and every attached file among it; where that takes longer than 15
seconds, as with many reviews or many attached files over a slow link, push once by hand, below, and set the remote
after: git then sends only what the remote lacks, and the test passes. Once it is set, the server pushes with `git push
origin`, and the page's settings and its notice say whether each push went through, and if not, git's words.

Making the push work is yours, through git's own means: CoDuck owns no credentials, keeps no password and asks for none.
The service pushes with git in its own environment, which names no ssh agent unless you gave it one, and with nobody
there to answer a question: an ssh address needs a key that ssh can use without an agent and without a passphrase, and
an https address a credential helper of git that answers by itself. A push that waits for an answer is stopped at its
time limit. The test of `coduck state remote set URL` runs in the environment of your shell, which may hold an ssh agent
that the service lacks; setting the remote in the page tests it in the service's own. Whatever your git configuration
says of the remote, as a push address or a rewrite of addresses, git applies. A push by hand from the state repository
shows that git can reach the remote and sends what the server would, its URL in place of `URL`:

```sh
git -C ~/.local/state/coduck/state.git push URL main "refs/coduck/*:refs/coduck/*"
```

A failed push loses nothing: every write waits in the log of actions until the remote takes it. CoDuck shows git's
words. A push that could not reach the remote goes again after the next fetch that reaches it, and a ref the remote's
own rule refused, as a hook's, goes again with the next change of any ref here, a write of this machine or one taken in
from another instance, and never for its own sake; Try again, in the page's notice or the remote's dialog, fetches and
pushes at once. While pushes fail, what was written since the last push that went through is on this machine alone, and
the bundles of the backup script are the only other copy. A ref the remote refuses because it moved, as after a push
there from another instance, is fetched at once, what this machine wrote is made again on what came in, in the order it
was written, and the ref is pushed again.

Several machines of yours share one state repository through this remote: the first sets it, and every other joins it
with `coduck state join NAME URL`, which takes a letter for the ids that machine makes, so that two machines never make
one id. Each server pushes what its machine wrote and takes in what the others pushed. Where two machines changed the
same thing while apart, the one that pushes second makes its writes again on what came in: each lands, or is held back
with its reason, which `coduck held list` and the page list, for you to try again or drop; nothing is lost and nothing
is forced. A ref a hand rewrote at the remote, or took away here, is never taken in, and `coduck state problems` and the
page name it, for you to mend with git.

## Backing up the state repository

`deploy/backup.sh` in CoDuck's repository backs up every state repository of this machine, and is made for a timer to
run. The package does not hold it: take it from the repository, which the package's page on PyPI links to, at the tag
of the version you installed, put it in a place of your own, such as `~/.local/bin/coduck-backup`, and make it
executable. It needs bash, git and the `coduck` command, at `~/.local/bin/coduck` as the install leaves it, else on
the path, since it runs `coduck state backup DIR NAME` for each state repository. It takes the folder of the backup:

```sh
coduck-backup FOLDER
```

- It backs up the state repository `default`, the one the state folder itself holds, into `FOLDER/state/`, and each
  other one, NAME, that `coduck state list` lists, as one a join made, into `FOLDER/state/repositories/NAME/`, as the
  state folder holds them, whichever of them is current. For each it writes `state.bundle`, one git bundle of its branch
  `main`, of every ref under `refs/coduck/`, its reviews, its comments refs and its pins ref, which holds the pinned
  projects, the pinned views and the stars, and of the copies under `refs/fetched/` of what its remote holds, and says
  so, as `wrote main of the state repository, its 12 reviews and its 2 refs of comments to FOLDER/state/state.bundle`,
  or for another one `wrote main of the state repository team to FOLDER/state/repositories/team/state.bundle`. Beside
  each bundle it copies whole the files of that state repository's folder that git does not hold: the log of actions
  `actions.log`, which holds every write the remote has not taken yet, the reviewer's drafts `drafts/`, the registry of
  clones `clones.json` and the letter of this instance `letter`, which a state repository this machine joined has, where
  each is; it takes out of the backup's folder each of them that the state repository lacks, and the `pins.json` that a
  backup of a version before 1.5.0 left, so that the folder holds that one state repository and nothing an earlier
  backup left there; and it writes the remote's URL into `remote`, empty where there is none. All of one state
  repository is of one moment: `coduck state backup` holds the lock that every write to it takes while it runs, so a
  write that comes meanwhile waits for it. git replaces a bundle only once the new one is whole, so a bundle that fails
  leaves the one before it. It is a copy beside the remote, as the state repository was at the hour it ran, also of what
  a failing push has not sent. It holds the files attached to things, which are on `main`, and is written whole each
  run, so it grows with every file attached: nothing attached is ever deleted, and nothing shrinks the history of `main`
  (see "Attached files" in `docs/reference.md`).
- A state repository it cannot bundle is a failure: it says so on standard error, backs up the others all the same,
  and exits 1. While there is no state repository, as before the first change, it says that there is nothing to back
  up and exits 0.
- A relative path for the folder is read from the folder it starts in.
- It takes nothing else of `~/.local/state/coduck/`: not the key, not `current`, not `gh-sync/`, which the GitHub
  sync keeps, and no clone, which holds no review.

The GitHub sync, `coduck gh sync`, keeps what it knows in `gh-sync/` of the state folder,
`~/.local/state/coduck/gh-sync/`: one database, `sync.db`, for every sync config of this machine, the sync configs as
they were registered, in `configs/`, the lock that one sync run holds at a time, and the folder of open items, `open/`.
That folder is the machine's and no part of a state repository, so no backup takes it: not this script, not
`coduck state backup`, and not the backup that `coduck upgrade` takes before it installs. Neither `coduck upgrade` nor
`coduck state migrate` changes it either: the GitHub sync brings its own database to a newer format when one of its
commands first opens it, and a database that a newer version wrote is refused by an older one and left as it is.
Losing the folder is accepted, and costs four things:

- the sync log, the record of what every sync run did;
- the sync bases, the values that each pair of issues last had in common: the pairs come back from the `twin` fields
  of the local issues, and the first sync run after the loss makes a conflict, once, of every sync attribute that
  differs between two paired issues;
- a choice made with `coduck gh sync take` that no sync run had written yet, and the time up to which each sync config
  had read GitHub, so that its next sync run reads again everything that it asks GitHub for;
- the pair of a file whose `twin` field cannot be read, whose twin then gets a new file.

The registered sync configs are lost with it. The file a sync config was registered from is yours to keep, and
registering it again brings the sync config back.

To run it every hour, give it a service and a timer of your user's manager, with your folder in place of the example
one in the `ExecStart` line. The service, as `~/.config/systemd/user/coduck-backup.service`:

```ini
[Unit]
Description=back up the coduck state repository

[Service]
Type=oneshot
ExecStart=%h/.local/bin/coduck-backup %h/coduck-bundles
```

The timer, as `~/.config/systemd/user/coduck-backup.timer`:

```ini
[Unit]
Description=back up the coduck state repository every hour

[Timer]
OnCalendar=hourly
Persistent=true

[Install]
WantedBy=timers.target
```

Then reload the user manager, enable the timer and start it; the systemctl lines pass the long option of the first
install, and journalctl shows what the last runs said:

```sh
systemctl --user daemon-reload
systemctl --user enable coduck-backup.timer
systemctl --user start coduck-backup.timer
journalctl --user -u coduck-backup.service
```

To keep the bundle off the machine, copy the folder onward after each backup, as with `rsync` to another disk or
with your object storage's own client.

## Restoring the state repository from the backup

The backup holds each state repository in a folder of its own: `default`, the one the state folder itself holds, in
`FOLDER/state/`, and each other one, NAME, in `FOLDER/state/repositories/NAME/`. Restore one at a time, with the
server stopped. The lines below restore `default`, with the full path of its bundle, `FOLDER/state/state.bundle`, in
place of `BUNDLE`. For NAME, the first line names its folder instead,
`place=~/.local/state/coduck/repositories/NAME &&`, and `BUNDLE` is `FOLDER/state/repositories/NAME/state.bundle`.
Where the state folder is another than `~/.local/state/coduck`, which `coduck state folder` prints, write that folder
in the first line.
What the folder holds already of a state repository, as of the instance the restore replaces, goes aside first, whole,
into `before-restore` in that folder, so that afterwards the folder holds of a state repository exactly what the
backup holds: a letter, a log of actions, a registry of clones, a pins file or drafts that the backup lacks do not
stay behind to join the restored one. A backup of 1.5.0 or later holds the pins and the stars in its bundle, in the
pins ref, and they come back with it. A backup made before 1.5.0 holds them in `pins.json` beside its bundle, which
the lines put back; `coduck state migrate`, which such a backup needs anyway, then brings that file in as pins, as an
upgrade does. Each line ends in `&&`, so that they are one command, which ends at the first that fails, before
anything after it; the second `mkdir` fails, and nothing moves, where `before-restore` is there already,
as after an earlier restore: look into it, and take it away before you restore again. `git init` names a bare
repository and its permissions with long options, which have no short form:

```sh
place=~/.local/state/coduck &&
aside="$place/before-restore" &&
mkdir -p "$place" &&
mkdir -m 700 "$aside" &&
( for name in state.git actions.log clones.json pins.json letter drafts; do [ ! -e "$place/$name" ] || mv "$place/$name" "$aside" || exit; done ) &&
mkdir -m 700 "$place/state.git" &&
git init -q --bare -b main --shared=0600 "$place/state.git" &&
cd "$place/state.git" &&
git fetch -q BUNDLE main:main "refs/coduck/*:refs/coduck/*" "refs/fetched/*:refs/fetched/*" &&
git config receive.denyNonFastForwards true &&
git config receive.denyDeletes true &&
git config core.logAllRefUpdates true &&
backup=$(dirname BUNDLE) &&
{ [ ! -f "$backup/actions.log" ] || cp "$backup/actions.log" "$place"; } &&
{ [ ! -f "$backup/clones.json" ] || cp "$backup/clones.json" "$place"; } &&
{ [ ! -f "$backup/pins.json" ] || cp "$backup/pins.json" "$place"; } &&
{ [ ! -f "$backup/letter" ] || cp "$backup/letter" "$place"; } &&
{ [ ! -d "$backup/drafts" ] || cp -R "$backup/drafts" "$place"; } &&
{ [ ! -s "$backup/remote" ] || git config remote.origin.url "$(cat "$backup/remote")"; }
```

- The first line names the folder of the state repository: the state folder for `default`, `repositories/NAME/` in
  it for NAME. The second names `before-restore` in that folder.
- The first `mkdir` makes that folder where there is none, and the state folder with it.
- The second makes `before-restore` in it, readable by you alone, and fails where it is there, so that nothing an
  earlier restore set aside is ever written over.
- The line in parentheses moves into `before-restore` each of these that the folder holds: the state repository
  `state.git`, the log of actions `actions.log`, the registry of clones `clones.json`, the pins file `pins.json` that
  a version before 1.5.0 left, the letter of this instance `letter` and the drafts `drafts/`. It ends the restore at
  the first it cannot move. Nothing else of the folder moves, as the key, `current` and the other state repositories
  that the state folder holds beside `default`.
- The third `mkdir` makes the place of the state repository, readable by you alone.
- `git init` makes an empty bare repository there, with `main` as its branch and its files readable by you alone.
- `cd` goes into it, so that the lines after it work there.
- `git fetch` makes `main`, every ref under `refs/coduck/`, the reviews, the comments refs and the pins ref, and the
  copies under `refs/fetched/` of what the remote held, as the bundle holds them.
- The three `git config` lines give the state repository the settings CoDuck gives one it makes: it refuses a push
  that does not fast forward and one that deletes a ref, and keeps a log of the changes of `main`.
- The last seven lines put back, into the folder of the state repository, each file the backup copied from it,
  where the backup holds it: the log of actions, the registry of clones, the pins file of a backup made before
  1.5.0, the letter of this instance and the drafts; and give the state repository its remote again where the backup had one. Each line fails where its copy
  fails, so a log of actions that could not be put back ends the restore there, before anything after it. The first
  command that works on the state repository after that finishes from the log what a write left undone, so that every
  ref is what the remote took with the writes of the log on it; the server's next push sends what the remote has not
  taken, and what was held back stays held back.
- The letter is the one this instance took when it joined, so that the ids it makes are its own (`b1`, `b2`); without
  it the restored instance would make ids of digits, which meet those of the instance the state repository started
  on. The backup of a state repository whose ids are digits holds no letter, and the restored one has none either: a
  letter the folder held before is in `before-restore`. Restore a state repository's backup on one machine only, the
  one whose disk it replaces: two instances that hold one letter make the same ids.

For NAME, `coduck state switch NAME` then makes it the current state repository where it should be. Start the server
again; `coduck review list -a`, `coduck issue list -a`, `coduck state problems` and `coduck issue comments ISSUE` show
what came back. What was written after the bundle was made is not in the restored state repository: where the restore
replaced one, it is in `before-restore`, as it was, until you take that folder away. A bundle of an earlier version
holds no reviews, and the same lines restore what it holds.

## Restoring the state repository from its remote

The remote holds what the last push that went through sent, often newer than the last bundle. Stop the server, move away
what is at `~/.local/state/coduck/state.git` and the log of actions beside it, `~/.local/state/coduck/actions.log`, if
anything, and restore the state repository `default` from the remote as from a bundle, with its URL in place of
`REMOTE`, into an empty place alone. The log goes with the state repository it was written for: what it held that the
remote had not taken is not restored, and a bundle of the backup made later may hold it, as below. The server takes in
what the remote holds only into a state repository that is there, so the first fetch is yours, by hand. A state
repository that this machine joined, NAME, comes back from its remote by `coduck state join NAME URL` instead, once its
folder `~/.local/state/coduck/repositories/NAME/` is moved away: the join makes it anew from the remote and takes a new
letter, since `main` names the instance that was lost as the holder of the letter it had, and what that instance wrote
that the remote had not taken is in its backup alone. `git init` names a bare repository and its permissions with long
options, which have no short form:

```sh
mkdir -p ~/.local/state/coduck &&
mkdir -m 700 ~/.local/state/coduck/state.git &&
git init -q --bare -b main --shared=0600 ~/.local/state/coduck/state.git &&
cd ~/.local/state/coduck/state.git &&
git fetch -q REMOTE main:main "refs/coduck/*:refs/coduck/*" &&
git config receive.denyNonFastForwards true &&
git config receive.denyDeletes true &&
git config core.logAllRefUpdates true &&
coduck state remote set REMOTE
```

These are the lines with which the restore from the backup makes the state repository, but that the fetch sets
`main`, the reviews and the comments refs to what the remote holds, and that `coduck state remote set REMOTE` gives
the state repository its remote again, after a test push that finds the remote up to date.

Then start the server again. What was written after the last push that went through is not on the remote; a bundle
of the backup made later may hold it. With the server stopped, fetch it into the restored state repository, the
bundle's path in place of `BUNDLE`. A fetch without `+` moves each ref only forward, to a commit that holds the one
the ref holds, makes each ref the restored repository lacks, as a review opened after the last push, and refuses,
as `non-fast-forward`, a ref whose bundle commit does not hold the restored one, which keeps what the remote gave:

```sh
git fetch BUNDLE main:main "refs/coduck/*:refs/coduck/*"
```

Then start the server.
