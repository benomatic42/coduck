# Working on CoDuck

CoDuck keeps reviews in a state repository, apart from the code's clones. The author uses `coduck`, the reviewer
a page on localhost. Read `docs/concepts.md` and `docs/reference.md` for its behavior and words.

## Where the truth is

- **`tests/oracle/` is the specification.** Changing an expectation changes the design: propose it to the
  maintainer, never change it to get a test to pass. For a case no test decides, stop with a recommendation.
- **Rules** are cited by number. When `plan.md`, the untracked design notes, is present, read the rule and its
  tests before changing the code; otherwise search `src/` and `tests/` for the number. Code and oracle tests
  prevail over old notes; report differences.
- **`INVARIANTS.md` holds the detail.** Read its part on the area you change. Code and oracle tests prevail;
  report differences.
- Read and keep true the module or fixture's docstring; for page modules, read their imports and exports.
- Schemas are in `src/coduck/schema/<format>/` for reviews and `src/coduck/stored/<what>/` for comments and pins;
  the state repository's format is its file `format`.

## What must stay true

**Where state lives**

- Reviews are refs under `refs/coduck/branches/PRODUCT/BRANCH/@N`, or `refs/coduck/reviews/NAME` for those opened
  before 1.5.0. Read both families (`state.REVIEW_PREFIXES`). Products, projects and issues are Markdown files
  on `main`, read from commits, never a worktree. Comments have their own refs and pins one ref; neither moves
  `main`.
- Use `review.Place` to keep review reads and writes in the store and code reads in the clone
  (`tests/test_seam.py`). Reviews name code commits as text, without copying their objects. Clone choice belongs
  to this machine's registry (`clones.py`, `review.chosen`), never the review's record.
- The server never writes to a clone or merges, pushes or fetches its branches. `coduck worktree add`,
  `coduck clone` and `coduck gh pr checkout` run git or gh as typed. `coduck review pull` writes the worktree,
  index and base blobs, commits nothing in the clone, and records edits taken in the state repository.
- The server keeps no database, queue or feed. Machine paths come from `common.state_dir`, repository paths
  from `common.repository_dir`. Keep the repository chosen at startup despite later switches of `current`.

**How a write is made**

- Append to `actions.log` durably under `actions.locked()`, move refs by compare and swap through `git.update_ref`
  or `git.transaction`, then mark. Only `actions.py` reads or writes the log; the lock runs recovery first.
  On a clash with a hand, withdraw the entry and judge a fresh write. Initialization, migration and joining
  follow their own rules in `INVARIANTS.md`.
- An entry's commit is a pure function of the entry and parent, identical whichever version builds it. Commit
  makers read no clock, clone or setting; capture inputs under the lock from the record being changed. New review
  actions need a maker, a `review.CHANGES` entry and a landing rule in `model.py`; changes on `main` register
  makers in `state.MAKERS`.
- A new change that does nothing gets no entry or commit of its own. Compare `over` under the lock; merge texts
  by lines with `git.merge_file`. Hold back replayed actions that cannot land for the user to retry or drop;
  only a head the server records unasked may be dropped without them.
- Thread logs only grow; migrations add commits. Replay must not overwrite commits made by hand.
- Git is the record. The log tracks writes awaiting acceptance; `changed` is only a hint. Every reader needs a
  fallback for refs moved by hand, which move no signal.
- Commit subjects' action words are behavior: consider `state.ACTIONS` and `review.py`'s `NO_WRITE`, `NO_NEWS`
  and `NO_ACTIVITY` when adding one. Stored action words and paths do not follow command renames.
- Record the side of a person's write, `reviewer` or `agent` (`Role`, and `Through` for a message posted for the
  reviewer); read that side, never compare a name with settings. `model.review_state` derives state from the
  record and history alone, so machines with the same commits agree.

**Keep what was stored**

- Never delete, rename or move files on `main`; change only the named fields or text and keep every other byte,
  including unknown fields. Files under `assets/` never change. Build trees for `main` with `git.tree_with`,
  never `write_tree`, so other entries keep their modes.
- Keep unreadable files and refs intact; report problems and read the rest where possible. A broken action log
  stops writes and pushes, while reads go on; recovery of torn tails and unfinished steps is `actions.py`'s.
- Changing valid stored forms needs new formats and schemas; follow their migration rules in `migrations.py`
  and `INVARIANTS.md`. Review readers accept only the current format: migrate older reviews, never add fallback
  readers. Pins read several formats. Format refusals appear in `coduck state problems`.
- Allocate ids once in entries; replay keeps them. Instances on one remote keep ids apart by their letter
  (`common.letter_of`, `issues.next_id`).

**Git, network and processes**

- Run git only through `git.py`, which disables hooks and replacement objects, pins the diff format and makes
  writes durable; `git.passed` and `git.clone_passed` run git as typed. Read through `git.Batch` by full object
  id, with a path if needed, never by ref name. Batch a commit's blobs and trees; bounds are in
  `tests/oracle/test_git_starts.py`.
- Never configure a fetch into `refs/coduck/`: pruning would delete local refs the remote lacks. Fetch the state
  remote into `refs/incoming/` alone. Only sync, testing a new remote and joining push state, never by force or
  deletion; never hold the write lock across the network.
- Reading a review runs none of its code. Keep network access in the existing paths: state remote operations,
  git and gh commands, upgrades and preparation of requested runs; a partial clone may fetch as git reads.
- The server listens on 127.0.0.1 alone. Run review code only on a person's request carrying the runs key, within
  its limits; a run has the server user's permissions, not a sandbox against their files. Stop its whole process
  group and scope, with bounded waits and cleanup even on failure.
- Use `issues.without_secrets` for repository URLs copied into reviews and `remote.unsecret` for remote errors;
  git's credentials and configuration remain the user's. Compare repository addresses through `issues.origin_key`.
- Read settings in the state repository's git configuration, with git's layers, never a clone's;
  `common.settings` reads names and run limits. CoDuck has no environment variables of its own. Read constants
  tests change, such as `remote.SOON` and `watch.PAUSE`, from their module at use, never as imported defaults.

**Code**

- Use the standard library on the server, plain JavaScript with no build step on the page. Copy vendor libraries
  unchanged into `src/coduck/page/vendor/`, with licences.
- Modules import only those before them in this order: `git`, `common`, `names`, `model`, `tasks`, `actions`,
  `state`, `clones`, `assets`, `pins`, `issues`, `review`, `links`, `comments`, `watch`, `remote`, `migrations`,
  `runs`, `server`, `wrappers`, `gh`, `herdr`, `upgrade`, `cli`. `model.py` reads no git, file, clock or setting;
  `driver.py` is started as a file, never imported.
- Each integration (`gh`, `herdr`) has one module, the only one that runs its program. The server never imports
  it; other commands work without that program.
- Change paired logic together, with shared cases: `core.js` and `tasks.py` for headers (`HEADERS` in
  `tests/statecases.py`), `links.py` for forges and linked files, `assets.py` for attached files, `names.py` for
  review ref names; also `products.js`'s `originKey` and `issues.origin_key` for host addresses.
- Threads follow git's plain line diff: no likeness matching, ignored white space or rename detection. Keep
  `review.opened_threads`' order, never sort them again by id or time.
- An output block stands alone and proves nothing; never tie it to its code.

## The page

`app.js` is the entry point of `src/coduck/page/`. Add a new module's `modulepreload` to `index.html`; add a new
stylesheet's link in its intended place in the cascade.

- `router.js` selects the view and `shell.js` draws `#appbar.appbar`; `.topbar` is the review's bar. Other page
  views export `mount`, `refresh` and `keys` (a literal or null), and redraw in place with `keepPlace`.
- Follow the imports from `app.js`: values built at load may read only modules already loaded. The review modules
  use `blocks.js`, `core.js` and `state.js`; other views and shell defer such reads to functions. Register a view's
  `data-do` handlers with `on()` in `mount`, never at load.
- Review controls use `data-act` and `ACT` in `actions.js`; their facts and other pages use `data-do` in `ui.js`.
  Keep the dispatchers apart. Preserve `data-cd` hooks and give new controls one; never give a new row
  `data-cd=row`, which makes a plain click navigate.
- A write stays `data-state="sending"` until the read after its answer draws the result, then gives its toast;
  an older read must not replace it (rule 488). Keep text typed meanwhile, and keep refused text with its reason.
- Changes to many things go through `commit` in `ui.js` and `POST /api/changes`, as one commit, never a loop of
  writes. Build Undo from the write's answer and the change it answered, never from a later read; end a control's
  lock at `drawn()`.
- API requests use `getJson` in `state.js`. Name reviews in full; build addresses with `reviewUrl` and its siblings.
  Key browser state for a review by its opening version. The server writes state file headers through
  `tasks.with_field`; the page does not.
- Page tests read what a request brings through `expect`, which waits, never at once after `goto` or a click.

## Keep the documentation current

A behavior change is done when the affected documentation agrees:

- `README.md`, `docs/reference.md` and affected pages of `docs/`, including `docs/cli.md` for commands. New pages
  need a package link, `src/coduck/docs/NAME.md` to `../../../docs/NAME.md`, to ship with `coduck docs`.
- `INVARIANTS.md` and this file where an invariant changes.
- Help from `COMMANDS` and `GROUPS` in `src/coduck/cli.py`: run `uv run coduck -h` and the `-h` of each command
  touched, and read them against the reference.
- `src/coduck/SKILL.md` (`coduck skill`) and `src/coduck/CHANGELOG.md` (`coduck changes`).
- `deploy/install.md` for installing, upgrading, settings, backup or archive; keep `docs/upgrading.md` in step
  with its section "Upgrading".

Commands name their thing before their verb, `coduck THING VERB`, using the same verb for the same action. Add a
command in `cli.COMMANDS` and `TREE` of `tests/commandcases.py`, and in `READS` if it prints a thing or list;
keep the `-w` coverage in `tests/oracle/test_through.py` complete. Put removed spellings in `GONE` of
`tests/commandcases.py` and that version's changelog table.

## Rules on text and form

- No double hyphen in `src/` or `tests/`, except non-docstring string literals in `PASSED_ARGUMENT_FILES` of
  `tests/oracle/test_source.py`, the two front matter fences of `SKILL.md`, and vendor files. Build a needed run
  of hyphens in a test, as `"-" * 3`.
- In `docs/` and `deploy/`, another tool's long option may appear in a fenced `sh` command, or in a shell command
  in `deploy/`, only with the explanation just above that `tests/hyphens.py` requires, including "long option".
- Hold `README.md`, `INVARIANTS.md` and this file to the rule by hand; no test checks their double hyphens. Use
  Markdown lists in place of tables.
- CoDuck options are single letters or plain words; help is `-h`. Arguments after `add` in `coduck worktree add`,
  and gh's arguments after CoDuck's options in `coduck gh pr checkout`, pass as given.
- The old name of formats 1 to 5 appears only where `tests/oracle/test_source.py` allows it.

## Checks

```sh
uv run pytest -q -n 12
uv run ty check
uvx ruff check
```

All three must be clean; each code change gets a test that fails without it. Run a failure seen only in parallel
alone before calling it flaky. CI tests Linux and macOS; process and socket checks use `tests/system.py`. Page
tests need Chromium (`uv run playwright install chromium`); upgrade tests need repository tags and offline build
tools in uv's cache. Run tests use stand-ins or installed runtimes, never fetch or build a runtime. The suite
keeps gigabytes until it ends; put pytest's `basetemp` on disk where `/tmp` is small.

`tests/conftest.py` checks review, comments and pins refs against schemas and placement rules after each test.
Tests leaving invalid review or comments refs opt out by name in `INVALID_ON_PURPOSE`; unreadable pins use
`UNREADABLE_PINS_ON_PURPOSE`. Leave no run's process, scope or folder behind.

For manual trials, set `XDG_STATE_HOME` to a scratch folder, use a scratch repo and run
`<checkout>/.venv/bin/coduck` (`uv sync` makes it), with `server run -p 0` for the server. The bare command and
service run the installed release; without scratch state, writes reach the real state repository and its remote.
Run `coduck state migrate` by hand from outside every git repository.

## Releasing

The live server runs a tagged release, never this checkout. Set `version` in `pyproject.toml`, add its section in
`src/coduck/CHANGELOG.md`, update versions in `deploy/install.md` and the quickstart, and tag with a message
(`git tag -m "coduck 1.7.1" v1.7.1`). Follow `deploy/install.md`, stopping the service before installing and
migrating so an older server cannot write the new format. Pushing `vX.Y.Z` publishes to PyPI for good through
`.github/workflows/publish.yml`. Committing, tagging, pushing and installing each need the maintainer's word.
