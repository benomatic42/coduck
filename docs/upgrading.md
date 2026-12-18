# Upgrading

## The line to type

From 1.7.1 on, installed from PyPI or from a tag of a clone:

```sh
coduck upgrade
```

From a clone, fetch in it first, with its full path in place of `CLONE`: the upgrade goes to the newest tag the clone
has, and where that is no newer than the version installed, it finishes what is left or finds nothing to do.

```sh
git -C CLONE fetch
coduck upgrade
```

From 1.6.0, 1.6.1 or 1.7.0, installed from PyPI:

```sh
uvx coduck@latest upgrade
```

From 1.6.0, 1.6.1 or 1.7.0, installed from a tag of a clone: fetch in the clone as above, and type this line, with
the clone's full path in place of `CLONE` and the newest tag in place of `v1.8.1`. uv names the source of the
command it runs with a long option, which has no short form:

```sh
uvx --from "git+file://CLONE@v1.8.1" coduck upgrade
```

From 1.6.0 on, installed from a wheel file or a folder: run the upgrade from the new file or folder, with its path in
place of `FILE`, by the same long option of uv:

```sh
uvx --from FILE coduck upgrade
```

If you started the server yourself, with `coduck server run` as the Quickstart does, stop it first with Ctrl-C in its
terminal, run the upgrade, and start the server again:

```sh
coduck server run
```

From 1.7.1 on, `coduck upgrade VERSION` upgrades to that version rather than to the newest, as
`coduck upgrade 1.8.1`.

## What it does

The new version does the upgrade. `coduck upgrade` has uv run the version you upgrade to, the newest or the one you
name, from where your CoDuck came, and that version takes these steps, in this order. Where the version asked for is
the one installed already, the installed command takes them itself, without the install. One upgrade runs at a time.

1. **It checks, and changes nothing of its own yet.** uv is on the path, CoDuck is installed as a uv tool, the version
   installed is 1.6.0 or later and not newer than the one that upgrades, the state repository's log of actions holds
   nothing held back and nothing that waits to be pushed to its remote, and the empty folder its migration runs in
   lies inside the working tree of no git repository. The installed command, asked for its version, may finish a
   write that its log of actions left undone, as any command does at its start. What does not hold is a refusal,
   below.
2. **It stops the server**, where its service runs. It finds the service by its file: the unit
   `~/.config/systemd/user/coduck.service` that the installation guide writes, in `$XDG_CONFIG_HOME/systemd/user/`
   where that is set, or else the launch agent of CoDuck's server: the file in `~/Library/LaunchAgents/` whose
   `ProgramArguments` run `coduck` with `server` and `run`, as [On macOS](../deploy/install.md#on-macos) writes it.
   It asks the service's manager, systemd or launchd, whether the service runs, stops it where it does, and waits up
   to 10 seconds each for the manager to say that it runs no more and for the port to fall silent. It never writes
   the unit or the launch agent's file. With neither, it stops nothing and starts nothing, and says at its end that
   it started no server.
3. **It backs up the current state repository** into `backups/before-VERSION/` of CoDuck's state folder, as
   `~/.local/state/coduck/backups/before-1.7.1/`, as `coduck state backup` does.
4. **It installs the new version** with uv, in place of the one installed, with the Python that one was installed
   with, and checks that the installed command is then the new version. It installs from where the version that
   upgrades came, the source that the line you typed names: PyPI, a tag of a clone, or a file. `coduck upgrade` takes
   that source from the version installed, so the two are the same; a line with `uvx` names its own, and CoDuck
   follows it, so a line for PyPI typed where CoDuck came from a clone moves it to PyPI.
5. **It migrates the current state repository**, as `coduck state migrate` does, and prints the migration's lines.
   Where another machine on the state repository's remote upgraded first, the migration takes in what that machine
   pushed there, and one of its lines says so; see [Several machines on one remote](#several-machines-on-one-remote).
   Where the migration moved anything and the state repository has a remote, the next line says that every other
   machine on that remote must be upgraded too, also when the migration then refused.
6. **It starts the server**, and waits up to 30 seconds for it to answer as the new version. Where the unit of the
   marks in herdr is installed and was running, it restarts that with this start; where that restart fails, one line
   says so and the upgrade goes on.
7. **It writes the skill** of the new version to each file that the git setting `coduck.skillpath` names; see
   [The skill](#the-skill).

Where the machine has other state repositories than the current one, as one that `coduck state join` made, the
upgrade backs up and migrates the current one alone, and one of its last lines names the others. Bring each along
yourself, from a folder inside no git repository, here for one named `team`, and then make the one you work on
current again:

```sh
coduck state switch team
coduck state migrate
coduck state switch default
```

What the GitHub sync, `coduck gh sync`, keeps is in `gh-sync/` of the state folder, `~/.local/state/coduck/gh-sync/`:
the registered sync configs, the sync database and the folder of open items. That folder is the machine's and no part
of a state repository, so no backup takes it, also not the one of step 3, and neither `coduck upgrade` nor
`coduck state migrate` changes it: the GitHub sync brings its own database to a newer format when one of its commands
first opens it. Losing the folder is accepted: a sync config comes back when the file it was registered from is
registered again, and the pairs come back from the `twin` fields of the local issues;
[Backing up the state repository](../deploy/install.md#backing-up-the-state-repository) says what it costs. The
GitHub sync needs gh, GitHub's command line program, on the path and logged in with `gh auth login`; nothing else of
CoDuck needs it but `coduck gh pr checkout` and `coduck gh pr watch`.

A machine with no state repository yet has nothing to check, to back up or to migrate: the upgrade installs and
restarts alone. The server's port is the last `-p` of the service's command line, else 8090; `coduck upgrade -p PORT`
names another. The upgrade prints one line for each step as it is done, and last the versions it went from and to:

```
stopped the server
backed up the state repository into /home/ada/.local/state/coduck/backups/before-1.7.1
installed coduck 1.7.1
every review of the clones is in the state repository
every review and every ref of comments of the state repository is in the format this version reads
started the server, which answers as 1.7.1
wrote the skill to /home/ada/.claude/skills/coduck/SKILL.md
coduck is now 1.7.1, from 1.7.0; coduck changes -s 1.7.0 prints what changed
```

Run again when every step is done already, it leaves the server running, prints one line that says so, or that no
skill file is set where none is, and exits 0. On a machine with no service it says again that it started no server,
and names the version it is now. Where other state repositories are there, their line follows.

## When it refuses

A refusal is one line on standard error that starts with `coduck:`, and exit 1. Before it stops anything, and changing
nothing of its own, the upgrade refuses when:

- **The upgrade runs from a checkout under development**, an editable install, as in a clone of CoDuck that you work
  in, or from its source with no installed package, or it cannot read where it came from, or its version is not three
  numbers as a release's is. That is no release to install: run the upgrade of a release, with a line above.
- **uv is not on the path.** Install uv, or upgrade by hand, below.
- **uvx is not on the path**, when the installed command hands the upgrade over to a newer version. uv installs uvx
  beside itself: install uv again, or upgrade by hand.
- **Another upgrade runs on this machine.** Wait until it ends, and run the upgrade again if it did not finish.
- **CoDuck is not installed as a uv tool here**, as after an install with pip or pipx, or the `coduck` in uv's folder
  of commands belongs to no tool of this uv. The words give the Quickstart's line; or upgrade by hand.
- **You name a newer version, and CoDuck was installed from a wheel file or a folder.** A file names no other
  version: run the newer one from its own file, with the line for a file above.
- **The clone CoDuck was installed from holds no tag of the form `vX.Y.Z`.** Fetch in the clone, and run the
  upgrade again.
- **The version installed cannot be read.** The words show what it printed, or why it could not be run.
- **The version installed is older than 1.6.0.** Upgrade to 1.6.0 by hand first, as
  [Upgrading](../deploy/install.md#upgrading) says.
- **The version installed is newer than the one that upgrades, or the version you name is older than the one
  installed.** CoDuck does not go back by itself; see [Going back](#going-back).
- **A server answers on the port while no service of CoDuck's runs**, by what the service's manager says, as one you
  started yourself. Nothing is stopped and nothing is started, and where a service file is there, the words give
  what its manager answered: stop the server, run the upgrade again, and start the server yourself after.
- **More than one launch agent in `~/Library/LaunchAgents/` runs CoDuck's server.** The words name each file. Take
  out all but the one you use, as [On macOS](../deploy/install.md#on-macos) takes an agent out, move their files out
  of that folder, and run the upgrade again.
- **The empty folder the migration runs in would lie inside the working tree of a git repository**, as where
  `TMPDIR` names a folder in a clone. Set `TMPDIR` to a folder outside every repository, and run the upgrade again.
- **The log of actions holds an action held back.** `coduck held list` lists it, with its reason. Try it again or
  drop it, and run the upgrade again.
- **An action waits to be pushed to the remote.** Wait for the server's next push and run the upgrade again.

Any other failure before the stop, of uv, of git or of the state folder, as a clone CoDuck came from that is gone, a
log of actions that cannot be read or a state folder that cannot be written, is refused in the words of what failed,
with nothing changed.

A version you name that is not three numbers joined by dots, as `1.7`, exits 2, and so does a port that is none, as
`-p 65536`. The upgrade that a line with `uvx` runs as a new version, before that version is installed, takes no
version but its own: another exits 2, with words that name both. Name a version to `coduck upgrade` alone; the lines
with `uvx` above need none, since each names the version it runs.

After the stop command, the upgrade refuses, leaving things as they were, when:

- **The service still runs 10 seconds after its stop command.** Nothing has changed, and the words give its
  manager's own: mend what they say, and run the upgrade again.
- **Something still answers on the port 10 seconds after the stop.** The upgrade starts the service again, says
  whether that start went through, and refuses with the words for a server that no service runs.

Once it has changed something:

- **The backup fails**, as for want of room or of permission. The upgrade starts the server again, where its service
  ran, says whether that start went through, and gives the reason; a backup an earlier run left there stays as it
  was, and nothing else changed. Mend the reason and run the upgrade again.
- **The install fails.** The upgrade shows uv's last ten lines and exits 1. Where the old version is still installed,
  the upgrade starts its server again, where its service ran, says whether that start went through, and names the
  backup it took, the one thing that changed: mend what uv says and run the upgrade again. Where no usable
  command of CoDuck is left installed, as one that cannot be run at all, the server stays stopped and the words name
  the backup: install a version again as [Going back](#going-back) shows, then run the upgrade again. The same holds
  where uv reports the install done but no usable command is left.
- **uv installs another version than the one that upgrades**, as from a folder or a branch of a clone that moved on
  meanwhile. The server stays stopped, and the words name the version installed: `coduck upgrade X.Y.Z`, with that
  version, finishes the upgrade.
- **The migration refuses, or fails otherwise**, as on a file it cannot read. The server stays stopped, and the last
  lines say so, name the backup and give the two ways on: mend what the migration named and run
  `coduck upgrade 1.7.1` again, with the version you upgrade to, or go back, below. Exit 1.
- **The server does not answer as the new version within 30 seconds.** Exit 1, and the words say what the start
  command said, where it failed, and give the command that shows the service's log. The upgrade ends there: mend
  what the log says and run the upgrade again, which starts the server, restarts the marks in herdr with it, and
  writes the skill.
- **A file of `coduck.skillpath` cannot be written**, as through a link that cannot be followed, or a value of it is
  no absolute path once a `~` at its start is read as your home folder. The words name it, the other files are
  still written, and the upgrade ends with exit 1 after its other steps. Mend the value or the file's place and run
  the upgrade again.

## Running it again

The upgrade decides each step from what it finds: the version installed, the formats in the state repository, the
version the server answers as and the files of the skill. It keeps no record of a run. So a run that stopped, or
that you stopped, is finished by running the upgrade again: a server left stopped is started, a migration not run is
run, and a skill not written is written. Typed again with the version installed, a line with `uvx` that names it or
`coduck upgrade 1.7.1`, the upgrade installs nothing and takes no backup, so the backup from before the migration
stays, and the line of the versions names only the version installed. `coduck upgrade` without a version looks for
the newest again, and where a newer one came out meanwhile, it upgrades to that one.

The marks in herdr are restarted with a start of the server alone. A run that ended between the start and the marks,
or a run that finds everything in place already, does not restart them: where their unit is installed, restart them
yourself once the server answers. systemctl reaches your own service manager with a long option, which has no short
form:

```sh
systemctl --user restart coduck-herdr-marks.service
```

## The skill

`coduck.skillpath` is a git setting, read as CoDuck reads its other settings (see [Settings](reference.md#settings)),
and it may be given more than once: each value is a file the skill is written to, as one for Claude Code and one for
Codex. A `~` at its start is your home folder, and folders that are missing are made; a value that is then no
absolute path the upgrade cannot write. Where the file a value names is a link, it writes the file the link names,
and leaves the link as it is. It writes a file only where its text differs from the new skill, and says for each
file whether it wrote it or it was current. With no value set, it prints the line that sets one for your user.
`git config` sets the setting for your user, and adds each file beside the others, with long options, which have no
short form; here for Claude Code and for Codex:

```sh
git config --global --add coduck.skillpath ~/.claude/skills/coduck/SKILL.md
git config --global --add coduck.skillpath ~/.agents/skills/coduck/SKILL.md
```

## Going back

The backup is the folder `backups/before-VERSION/` of CoDuck's [state folder](reference.md#where-the-state-folder-is), by default
`~/.local/state/coduck/`: the bundle `state.bundle` and the files beside it, as
`coduck state backup` writes them. A later upgrade to the same version replaces it, but a run after the install,
which takes no backup, leaves it as it is.

CoDuck does not go back by itself. To go back to the version you came from, or to install a version again after an
install that failed:

1. Stop the server, as step 1 of [Upgrading](../deploy/install.md#upgrading) shows.
2. Install that version from where it came, with its number in place of `X.Y.Z`, the clone's full path in place of
   `CLONE`, or the path of the wheel file or the folder in place of `FILE`. uv puts the version asked for in place of
   the one installed, an older one too. From PyPI, from a tag of a clone, or from a file:

   ```sh
   uv tool install -p 3.12 coduck==X.Y.Z
   uv tool install -p 3.12 "git+file://CLONE@vX.Y.Z"
   uv tool install -p 3.12 FILE
   ```

3. The migration's lines of the upgrade say whether a restore is needed. Where they said that it brought reviews or
   comments to a newer format, or that it took them in from the remote, restore the state repository from the
   backup, as
   [Restoring the state repository from the backup](../deploy/install.md#restoring-the-state-repository-from-the-backup)
   says, with `~/.local/state/coduck/backups/before-1.7.1/state.bundle` in place of `BUNDLE`; what was written after
   the upgrade is not in the backup. Where they said only that everything is in the format this version reads, the
   older version reads the state as it is, and this step is not needed.
4. Start the server again.

## While it runs

The upgrade holds a lock of its own, which keeps a second upgrade out; other commands do not wait for it. A command
that you or an agent runs meanwhile may fail, as while the server is stopped or while uv replaces the command; it
works again once the upgrade has ended, so run it again then.

## Several machines on one remote

The upgrade changes this machine alone and reaches no other. Upgrade the machines that share a state repository
through its remote one at a time, each with a run of its own. When a migration moves anything, the line right after
its lines says that every other machine on the remote must be upgraded before it can read what this one writes from
then on.

The upgrade to 1.8.0 is such a one wherever an issue or a project has comments. 1.8.0 keeps comments in format 3,
in which a message has an id and one thread of an issue can be the mirrored thread, and its migration brings every
ref of comments over, as `brought 7 refs of comments to format 3 in the state repository`. A version before 1.8.0
reads none of those comments from then on, and 1.8.0 reads none that a version before still writes, until its
`coduck state migrate` ran again: so upgrade every machine on the remote, and run no server of a version before
beside one of 1.8.0.

The first machine that upgrades rewrites those refs, and its server pushes them to the remote. A machine that
upgrades after it holds each of them one commit behind the remote, where they are in the newer format already. Its
migration fetches the remote, takes those commits in as its server would, and pushes nothing. It prints what it
took in one line, as `took 7 refs of comments in from the remote of the state repository`, which names `main` and
the reviews too where the remote moved them, and then rewrites only what is still in an older format, as the
comments of an issue that the remote does not hold. This needs no step of yours, whether the server of this machine
ran until its upgrade or was stopped before the first machine upgraded.

The migration refuses a ref that it would rewrite and of which this machine holds commits that the remote lacks. Its
line says so, and the way on is to install the version that wrote them again, as [Going back](#going-back) shows, to
start its server, so that it pushes them, and to upgrade again. Where this machine and the remote each hold commits
of such a ref that the other lacks, the line says that, and the ref is mended by hand.

## Upgrading by hand

With pip or pipx, or without uv, follow the steps by hand in [Upgrading](../deploy/install.md#upgrading) of the
installation guide. The upgrade takes the same steps in the same order, and a backup besides.
