# Working on CoDuck

CoDuck is a local code review tool: the author of a branch, usually an agent, opens a review with the `coduck`
command, and the reviewer reads and answers it in a web page served on localhost. Each review lives in CoDuck's own
git repository, the state repository, as the ref `refs/coduck/branches/PRODUCT/BRANCH/@N`, or
`refs/coduck/reviews/NAME` for one opened before 1.5.0, and the clones of its branch hold nothing of it. `README.md` is
the opening and the quickstart of the user documentation, and `docs/reference.md` the description of every feature;
read the reference first for what CoDuck does and the words it uses.

This file is read at the start of every session, so it holds only what every change needs: how to work here, and
where the rest is written. The rules that each part of CoDuck must keep are in `INVARIANTS.md`, by subject, and the
map of the modules, the files of the page and the tests is in `LAYOUT.md`. Neither is loaded for you: read the parts
that the next section names before you change code.

## Before you change an area

Find the lines below whose modules you are about to change. For each, read the section of `INVARIANTS.md` of that
name, the entries of those modules in `LAYOUT.md` and their docstrings, and the oracle tests it names: `test_NAME`
is `tests/oracle/test_NAME.py`, and the modules are under `src/coduck/`. `grep -n '^## ' INVARIANTS.md` lists the
sections with their lines. A change of any file of the page, whichever it is, also reads "The page: structure" and
"The page: reads, writes and their draw", and a new or changed test "The tests" in `LAYOUT.md`.

- **Reviews: where they live, their clone and their name**: `review.py`, `clones.py`, `names.py`; `test_review_store`,
  `test_clones`, `test_registry`, `test_review_names_by_branch`, `test_tree`.
- **Writes of a review and its state**: `review.py`, `model.py`, `cli.py`; `test_review_entries`, `test_model_landing`,
  `test_model_machines`, `test_states`, `test_ready_remote`, `test_recorded_head`, `test_versions`, `test_drafts`.
- **Threads and anchors**: `review.py`, `comments.py`; `test_anchors`, `test_follow`, `test_places`,
  `test_file_threads`, `test_answered`.
- **Products, projects, issues and `main`**: `state.py`, `issues.py`, `tasks.py`; `test_state_repository`,
  `test_products`, `test_projects`, `test_issues`, `test_state_cases`, `test_changes_route`, `test_main_entries`.
- **Comments on issues and projects**: `comments.py`, `model.py`; `test_comments`, `test_comment_routes`,
  `test_comment_entries`.
- **Pins and stars**: `pins.py`, `model.py`; `test_pins_ref`, `test_pinned_views`, `test_stars`.
- **Attached files**: `assets.py`, `page/core.js`; `test_assets`, `test_page_assets`.
- **The log of actions and recovery**: `actions.py`, and any module that gains a write of a ref of the state repository;
  `test_log_of_actions`, `test_held_back`.
- **Git as the record: the server's memory, the signal, the catalog and `coduck watch`**: `server.py`, `common.py`,
  `issues.py`, `watch.py`, `cli.py`; `test_latency`, `test_watch`, `test_wait`, `test_state_repositories`.
- **The sync, the remote, instances and their ids**: `remote.py`, `model.py`, `common.py`, `issues.py`; `test_sync`,
  `test_sync_cases`, `test_remote`, `test_letters`, `test_state_repositories`.
- **Formats and migration**: `migrations.py`, `schema/`, `stored/`; `test_format`, `test_moving_in`,
  `test_migration_to_9`, `test_stored_form`.
- **Git**: `git.py`, and any module that starts to read objects or refs, or to build a tree, through it;
  `test_git_starts`.
- **Settings, screen names and addresses**: `common.py`, `issues.py`, `links.py`, `cli.py`, `page/core.js`,
  `page/products.js`; `test_settings`, `test_names`, `test_linked_files`, `test_link_command`.
- **The server, the network and runs**: `server.py`, `runs.py`, `driver.py`, `page/blocks.js`; `test_server`,
  `test_runs`, `test_runtimes`, `test_page_blocks`.
- **Integrations: gh and herdr**: `wrappers.py`, `gh.py`, `herdr.py`, and the modules of the GitHub sync, which run
  no program; `test_integrations`, `test_worktree_command`, `test_clone_command`, `test_pr_command`, `test_gh`,
  `test_herdr_marks`, `test_herdr_discuss`.
- **The GitHub sync**: `syncconfig.py`, `syncvalues.py`, `syncplan.py`, `syncdb.py`, `syncstores.py`, `syncgithub.py`,
  `syncrun.py`, `synccommands.py`, and `gh.py` for its `api`; `test_integrations`, and the tests whose names start
  with `test_gh_sync_`.
- **`coduck upgrade`**: `upgrade.py`; `test_upgrade`; root: `deploy/install.md`.
- **The page: structure**: `page/app.js`, `page/router.js`, `page/shell.js`, `page/state.js`, `page/ui.js`,
  `page/way.js`; `test_page_shell`, `test_page_review_shell`, `test_page_lists`, `test_page_names_by_branch`,
  `test_page_way_back`.
- **The page: reads, writes and their draw**: `page/ui.js`, `page/things.js`, `page/review.js`, `page/comments.js`;
  `test_page_latency`, `test_page_selection`, `test_page_board_moves`, `test_page_sends_what_it_showed`.
- **The page: boxes of a text of the state repository**: `page/ui.js`, `page/issuefinder.js`, `page/threads.js`,
  `page/comments.js`; `test_page_assets`, `test_page_issue_finder`.
- **The page: comments**: `page/comments.js`, `page/threads.js`; `test_page_comments`.

## What holds in every module

Two rules belong to no single part and hold wherever you write code:

- Every git call goes through `git.py`, which runs git with hooks and replacement objects off and a pinned diff
  format, so that a repo's own configuration cannot change what a review reads or writes, and with
  `core.fsync=committed,reference` and `core.fsyncMethod=fsync` (`git.DURABLE`), so that the objects and the ref files
  it writes are durable; `git.update_ref` and `git.transaction` then make durable the folder of each loose ref they
  moved and each folder git made on its way to it (`git.settled`, `git.standing`), rule 381, and fail with
  `git.NotDurable` where one cannot be. The one exception is
  `git.passed` and `git.clone_passed`, which run the user's own `git worktree add` and `git clone` as typed, with the
  user's hooks, settings, environment and terminal; read nothing from their output. Do not call git from another
  module.
- The server side uses the Python standard library alone. The page is plain JavaScript with no build step; the
  files in `src/coduck/page/vendor/` are copied unchanged from their projects, each library with its licence
  beside it, which `pyproject.toml` names so that the package carries them.

The order in which the modules may import each other is in the entry of `common.py` in `LAYOUT.md`.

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
- **`INVARIANTS.md` and `LAYOUT.md`**, when the change makes a rule or an entry there untrue. A new module, page file
  or fixtures file gets its entry in `LAYOUT.md`; a new subject gets its section in `INVARIANTS.md` and its line
  under "Before you change an area".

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
tags fails them, and the workflow checks the repository out with its whole history and its tags (rule 577). They run
uv offline with a PATH of their own, the test's folders and then `/usr/bin` and `/bin`, so they also fail where no
Python 3.12 is in those two or among the Pythons that uv manages: `uv python install 3.12` fetches one, as the
workflow does.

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
`CODUCK_STATE_HOME` to a scratch folder (it wins over the config file, which `XDG_STATE_HOME` does not), work in a
scratch repo, and run the checkout's own command there by its full path, `<checkout>/.venv/bin/coduck`, which `uv
sync` makes; start the server with its `server run -p 0`. A bare `coduck` is the installed release, not this checkout,
and so is a server that runs as the service. Without the scratch state folder, a command writes into the real state
repository: an open makes a review there, which the server pushes to its remote. Run `coduck state migrate` by hand
from a folder inside no git repository, or it brings the reviews of the repo it runs in along.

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
- **`README.md`, this file, `INVARIANTS.md` and `LAYOUT.md`** are checked for double hyphens by no test: hold them to
  the same rule by hand.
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

## Releasing

The live server runs a release installed from a tag, never this checkout. A release sets `version` in `pyproject.toml`
and writes that version's section of `src/coduck/CHANGELOG.md`, which a test asks for and which is the notice to the
sessions that use CoDuck, tags that commit with a message (`git tag -m "coduck 1.7.2" v1.7.2`; where git signs tags, a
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
