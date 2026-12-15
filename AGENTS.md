# Working on CoDuck

CoDuck keeps reviews in a state repository, apart from code clones. Authors use `coduck`; reviewers use a page
on localhost. Read `docs/concepts.md` and `docs/reference.md` for behavior and words.

## Where the truth is

- **`tests/oracle/` is the specification.** Propose expectation changes to the maintainer; never change one to
  get a test to pass. For a case no test decides, stop with a recommendation.
- **Rules** are cited by number ("Rule 383"). When `plan.md` is present, read the rule and its tests before
  changing code; otherwise search `src/` and `tests/` for the number.
- **`INVARIANTS.md`** holds detailed rules by subject, routed below. Code and oracle tests prevail over it and
  `plan.md`; report differences to the maintainer.
- **Docstrings** describe modules and fixtures; read them and a page module's imports and exports. Keep them current.
- **Schemas**: `src/coduck/schema/<format>/` for reviews, `src/coduck/stored/<what>/` for comments and pins;
  the state repository's format is its file `format` on `main`.

## What must stay true everywhere

**Where state lives**

- Read both `state.REVIEW_PREFIXES`: `refs/coduck/branches/PRODUCT/BRANCH/@N` and, for reviews opened before
  1.5.0, `refs/coduck/reviews/NAME`; encode branch refs with `names.py`.
  Products, projects and issues are Markdown files on `main`, read from commits, never a worktree.
  Comments have their own refs and pins one ref; neither moves `main`.
- Use `review.Place` to keep review state in the store and code reads in the clone (`tests/test_seam.py`).
  Clone choice is this machine's (`clones.py`, `review.chosen`), never the record's.
- The server never writes to a clone or merges, pushes or fetches its branches. `coduck worktree add`,
  `coduck clone` and `coduck gh pr checkout` run git or gh as typed; `coduck review pull` writes the worktree,
  index and merge blobs, and commits nothing in the clone.
- Take repository paths from `common.repository_dir` and scope caches to that repository; a server stays with
  the repository it started on.
- Git is the record; keep no database, queue or change feed for state. The log holds unaccepted actions.
  Treat `changed` as a hint, with a fallback for refs moved by hand.

**How a write is made**

- For a logged write, append durably under `actions.locked()`, move refs by compare and swap through
  `git.update_ref` or `git.transaction`, then mark. Only `actions.py` touches `actions.log`.
  On a clash with a hand, withdraw the entry and make a fresh write.
- The same entry on the same parent must build the same commit: commit builders read no clock, clone or setting.
  A new kind of review write needs a maker, a row of `review.CHANGES` and a landing rule in `model.py`.
- A part that changes nothing makes no entry. Compare `over` under the lock; merge texts with `git.merge_file`.
  Hold back a replayed action that cannot land; only an unasked head recording may be dropped automatically.
- Action words are behavior: a new one goes on purpose into `NO_WRITE`, `NO_NEWS` and `NO_ACTIVITY` of
  `review.py`, and stored words do not follow command spellings (`state.ACTIONS`). Read recorded sides,
  never names against settings; derive review state from record and history (`model.review_state`).
- Use action versions for identities that must survive replay, accepting the older commit-id form where versions
  are read; replay can change a commit's hash without changing its action.

**Keep what was stored**

- Never delete, rename or move files on `main`; change only the named field or text, keeping every other byte.
  Files under `assets/` never change. Thread logs only grow; migrations add commits.
- Keep unreadable files and refs intact: report them without repairing them or blocking unrelated reads.
- A change to a valid review or state repository format needs a new format and a step in `migrations.py`;
  update the affected schemas. Review readers know the current format only.
- Ids are made once, in the entry of their create; replay keeps them.

**Git, network, processes, code**

- Run git only through `git.py`; its plumbing pins settings, disables hooks and makes writes durable, while
  `git.passed` and `git.clone_passed` keep the user's settings and hooks. Read objects through `git.Batch` by full
  id. Build trees of `main` with `git.tree_with`, never `write_tree`.
  Never configure a fetch into `refs/coduck/`.
- Keep network work on existing paths. Only the sync, a remote's test and a join push the state repository,
  never by force; never hold the write lock across the network.
- The server listens on 127.0.0.1 and runs review code only on an explicit request with the key, within limits.
  Bound waits for runs and remote processes, and stop their whole process groups and any run scope.
- Scrub copied and displayed URLs with `issues.without_secrets` and `remote.unsecret`; compare them with
  `issues.origin_key`. Read settings from the state repository's git configuration, never a clone's
  (`common.settings` for single values). Add no CoDuck environment variables.
  Read constants tests change from their module at use.
- Server: standard library only. Page: plain JavaScript, no build; `page/vendor/` copied unchanged. Modules import
  only those before them: `git`, `common`, `names`, `model`, `tasks`, `actions`, `state`, `clones`, `assets`,
  `pins`, `issues`, `review`, `links`, `comments`, `watch`, `remote`, `migrations`, `runs`, `server`, `wrappers`,
  `gh`, `herdr`, `upgrade`, `cli`. `model.py` reads no git, file, clock or setting.
- Change paired Python and page readers with their shared cases: headers, forges, linked and attached files and
  review names; keep host comparison in `issues.origin_key` and `page/products.js`'s `originKey` in step.

## Before you change an area

Read each named part of `INVARIANTS.md`, module docstrings and tests, plus those of the affected view.
Modules are under `src/coduck/`; `test_NAME` means `tests/oracle/test_NAME.py`.

- **Reviews: where they live, their clone and their name**: `review.py`, `clones.py`, `names.py`;
  `test_review_store`, `test_clones`, `test_registry`, `test_review_names_by_branch`, `test_tree`.
- **Writes of a review and its state**: `review.py`, `model.py`; `test_review_entries`, `test_model_landing`,
  `test_model_machines`, `test_states`, `test_ready_remote`, `test_recorded_head`, `test_versions`, `test_drafts`.
- **Threads and anchors**: `review.py`, `comments.py`; `test_anchors`, `test_follow`, `test_places`,
  `test_file_threads`, `test_answered`.
- **Products, projects, issues and `main`**: `state.py`, `issues.py`, `tasks.py`; `test_state_repository`,
  `test_products`, `test_projects`, `test_issues`, `test_state_cases`, `test_changes_route`, `test_main_entries`.
- **Comments on issues and projects**: `comments.py`, `model.py`; `test_comments`, `test_comment_routes`,
  `test_comment_entries`.
- **Pins and stars**: `pins.py`, `model.py`; `test_pins_ref`, `test_pinned_views`, `test_stars`.
- **Attached files**: `assets.py`, `page/core.js`; `test_assets`, `test_page_assets`.
- **The log of actions and recovery**: `actions.py`; `test_log_of_actions`, `test_held_back`.
- **Git as the record**: `server.py`, `common.py`, `issues.py`, `watch.py`, `cli.py`;
  `test_latency`, `test_watch`, `test_wait`, `test_state_repositories`.
- **The sync, the remote, instances and their ids**: `remote.py`, `model.py`, `common.py`, `issues.py`;
  `test_sync`, `test_sync_cases`, `test_remote`, `test_letters`, `test_state_repositories`.
- **Formats and migration**: `migrations.py`; `test_format`, `test_moving_in`, `test_migration_to_9`,
  `test_stored_form`.
- **Git**: `git.py`; `test_git_starts`.
- **Settings, screen names and addresses**: `common.py`, `issues.py`, `links.py`, `page/products.js`;
  `test_settings`, `test_names`, `test_linked_files`, `test_link_command`.
- **The server, the network and runs**: `server.py`, `runs.py`, `driver.py`, `page/blocks.js`;
  `test_server`, `test_runs`, `test_runtimes`, `test_page_blocks`.
- **Integrations: gh and herdr**: `wrappers.py`, `gh.py`, `herdr.py`; `test_integrations`, `test_worktree_command`,
  `test_clone_command`, `test_pr_command`, `test_gh`, `test_herdr_marks`, `test_herdr_discuss`.
- **`coduck upgrade`**: `upgrade.py`; `test_upgrade`; root: `deploy/install.md`.
- **The page: structure**: `page/app.js`, `page/router.js`, `page/shell.js`, `page/state.js`, `page/ui.js`,
  `page/way.js`; `test_page_shell`, `test_page_review_shell`, `test_page_lists`, `test_page_names_by_branch`,
  `test_page_way_back`.
- **The page: reads, writes and their draw**: `page/ui.js`, `page/things.js`, `page/review.js`, `page/comments.js`;
  `test_page_latency`, `test_page_selection`, `test_page_board_moves`, `test_page_sends_what_it_showed`.
- **The page: boxes of a text**: `page/ui.js`, `page/issuefinder.js`, `page/threads.js`, `page/comments.js`;
  `test_page_assets`, `test_page_issue_finder`.
- **The page: comments**: `page/comments.js`, `page/threads.js`; `test_page_comments`.

## The page

- Enter through `app.js`; each address loads the page. New views offer `mount`, `refresh` and `keys`, redrawing
  with `keepPlace`. Add modules to `index.html`'s preloads and stylesheets to its cascade.
  `.appbar` is the top bar; `.topbar` is the review's.
- Modules of other pages and the top bar read no imported values at load; review modules may read `blocks.js`, `core.js`
  and `state.js`, and `app.js` builds its view table last. Register a view's `data-do` handlers with `on()` in
  `mount`, never at load.
- Review controls use `data-act`; its head, labels and About controls and other pages use `data-do`.
  The top bar uses `shell.js`. Keep `data-cd` hooks and give new controls one; new rows never carry `data-cd=row`.
- Keep a write `data-state="sending"` through the read after its answer and the draw of its result, then toast;
  no older read replaces it (Rule 488). End busy states on failure too. Keep unsent text through redraws and
  refusals, including typing during a write.
- Batch changes through `commit` in `ui.js` and `POST /api/changes`; build Undo from the write's answer, never
  a read, and hold the control's lock until `drawn()` completes.
- Use `getJson`, full review names and `reviewUrl` and its siblings; key saved review state by opening version.
  The server writes state file headers (`tasks.with_field`).
- Page tests read through `expect`, which waits, never at once after `goto` or a click.

## Keep the documentation current

A behavior change is done when the affected documentation agrees:

- `README.md`, `docs/reference.md` and affected pages of `docs/`, including `docs/cli.md` for commands.
  A new page needs `src/coduck/docs/NAME.md` linked to `../../../docs/NAME.md` to ship with `coduck docs`.
- `INVARIANTS.md` for the area, and this file where an invariant changes.
- Help in `src/coduck/cli.py` (`COMMANDS`, `GROUPS` and argument builders): run `uv run coduck -h` and the `-h`
  of each command touched; read them against the reference.
- `src/coduck/SKILL.md` (`coduck skill`) and `src/coduck/CHANGELOG.md` (`coduck changes`).
- `deploy/install.md` for installing, upgrading, settings, backup or archive; keep `docs/upgrading.md` in step
  with its section "Upgrading".

Commands use `coduck THING VERB`, the same verb for the same action.
Add commands to `cli.COMMANDS` and `TREE` in `tests/commandcases.py`, and to `READS` when they print a thing or
list; keep the `-w` coverage in `tests/oracle/test_through.py` complete. Put removed spellings in `GONE` and the
version's changelog table. Mark commands that poll or recheck refs with `loop=True` in `cli.COMMANDS`, so they
do not reuse one operation's cached refs.

## Rules on text and form

- No double hyphen in `src/` or `tests/`, except non-docstring string literals in `PASSED_ARGUMENT_FILES` of
  `tests/oracle/test_source.py`, the two front matter fences of `SKILL.md`, and vendor files. Build a needed run
  of hyphens in a test as `"-" * 3`.
- In `docs/` and `deploy/`, another tool's long option may appear in a fenced `sh` command, or in a shell command
  in `deploy/`, only with the explanation just above that `tests/hyphens.py` requires, including "long option".
- Hold `README.md`, `INVARIANTS.md` and this file to the rule by hand; no test checks their double hyphens.
  Use Markdown lists in place of tables.
- CoDuck options are single letters or plain words; help is `-h`. Arguments after `add` in `coduck worktree add`,
  and gh's arguments after CoDuck's options in `coduck gh pr checkout`, pass as given.
- The former name belongs only in the historical passages of `INVARIANTS.md` and the places allowed by
  `tests/oracle/test_source.py`.

## Checks

```sh
uv run pytest -q -n 12
uv run ty check
uvx ruff check
```

All three must be clean; each code change gets a test that fails without it. Run a failure seen only in parallel
alone before calling it flaky. CI tests Linux and macOS; use `tests/system.py` for process and socket checks.
Page tests need Chromium (`uv run playwright install chromium`); upgrade tests need repository tags and offline
build tools in uv's cache. Run tests use stand-ins or installed runtimes, never fetch or build a runtime.
The suite keeps gigabytes until it ends; put pytest's `basetemp` on disk where `/tmp` is small.

`tests/conftest.py` checks ref schemas and placement after each test. Invalid review or comments refs opt out by
name in `INVALID_ON_PURPOSE`; unreadable pins use `UNREADABLE_PINS_ON_PURPOSE`.
Leave no run's process, scope or folder behind.

For manual trials, set `XDG_STATE_HOME` to a scratch folder, use a scratch repo and the checkout's explicit path,
`<checkout>/.venv/bin/coduck` (`uv sync` makes it), with `server run -p 0`. A bare `coduck` may run the installed
release and, without scratch state, write to the real state repository. Run `coduck state migrate` by hand from
outside every git repository.

## Releasing

The live server runs a tagged release, never this checkout. Set `version` in `pyproject.toml`, add its section in
`src/coduck/CHANGELOG.md`, update versions in `deploy/install.md` and the quickstart, and tag with a message
(`git tag -m "coduck 1.7.1" v1.7.1`). Follow `deploy/install.md`: stop the service before installing and migrating,
then restart it and refresh the installed skill. Pushing a matching release tag publishes to PyPI through
`.github/workflows/publish.yml`; that version cannot be uploaded again.
Committing, tagging, pushing and installing each need the maintainer's word.
