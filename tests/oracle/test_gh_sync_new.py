"""Rules 715 to 726: the sync configs of the GitHub sync, registered, listed, shown and retired.

coduck gh sync new runs the checks of a sync config against both sides and registers it under a name, writing
nothing to either side; it is refused where a check fails or the name is taken. With -r OLD it retires OLD and goes
on from the time up to which OLD read GitHub. A public repository needs -y. The product and the repository must
exist, and gh must read the repository with a login that may write issues there; for files, the folder that the
pattern starts from must exist. A sync config for CoDuck belongs to the state repository that is current when it is
registered, and one for files touches no state repository. The ids of the issue statuses are found at registration,
and a row that names an issue status the repository lacks is refused. list prints the sync configs, and with an
issue those that have it in one of their sets, from the local side as it is and GitHub as the database last read it;
show prints one as it was registered, and retire ends one, whose pairs and sync log stay. The commands that only
read work while a sync run goes, and each of these commands ends with 0, 1 or 2.

GitHub is the stand-in of tests/ghapi.py behind the stand-in for gh of tests/ghfixtures.py, and no test reaches
GitHub."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

import ghfixtures as gh
import ghsyncfixtures as gs
import repositoryfixtures as rp
import statefixtures as sf
from coduck import cli, common, syncconfig, syncdb, syncrun
from coduck.syncplan import Cached, Remote, Step
from coduck.syncvalues import Base
from conftest import CLIUSER, REVIEWER, WEBUSER, Result, environment, git_config

PRODUCT, REPO = gs.PRODUCT, gs.REPO
OTHER_REPO = "acme/notes"
NO_GH = "coduck: coduck gh sync new runs gh, GitHub's command line program, which is not on the PATH; install it from https://cli.github.com and log in with gh auth login\n"
BLOCKED = '[[sync.value_mappings.state]]\nlocal = "paused"\ngithub = "Blocked"\n'
IN_REVIEW = '[[sync.value_mappings.state]]\nlocal = "paused"\ngithub = "In review"\n'
# Fields that name a sync attribute which this version does not sync yet, so that it reads no sync config that holds
# them: every sync attribute that takes a row is synced by now.
NEXT = '[sync]\nfields = ["title", "projects"]\n'
# What the stand-in takes the queries of GraphQL for, which read alone.
QUERIES = ("statuses", "project", "items", "items-of")
# The eight issue statuses of a repository of the stand-in, each with its id.
STATUS_IDS = {"Draft": "S_1", "Backlog": "S_2", "Todo": "S_3", "In progress": "S_4", "In review": "S_5", "Done": "S_6", "Not planned": "S_7", "Duplicate": "S_8"}


@pytest.fixture
def sync(tmp_path: Path) -> gs.Sync:
    return gs.started(tmp_path)


@pytest.fixture
def every_attribute(sync, monkeypatch, capsys):
    """The command run in the test's own process as a version that syncs every sync attribute, with the stand-in for
    gh first on its PATH: for a sync config with an attribute value mapping, which a version that does not sync the
    attribute yet refuses."""
    monkeypatch.setattr(syncconfig, "BUILT", frozenset(syncconfig.ATTRIBUTES))
    for name, value in sync.stand_in.env().items():
        monkeypatch.setenv(name, value)

    def run(*args: object) -> Result:
        status = cli.main([str(arg) for arg in args])
        said = capsys.readouterr()
        return Result(status, said.out, said.err)

    return run


def registered() -> dict[str, dict]:
    """Every sync config the database of the test holds, by its name."""
    return {row["name"]: row for row in syncdb.Db().configs()}


def before_the_plan(ran: Result, lines: int = 1) -> tuple[int, str, str]:
    """What new ended with, the lines it printed before the plan of a first sync run, and its standard error."""
    return ran.status, "".join(ran.out.splitlines(keepends=True)[:lines]), ran.err


def kept_files() -> list[str]:
    """The names of the sync configs kept as files beside the database."""
    folder = syncdb.home() / "configs"
    return sorted(path.name for path in folder.iterdir()) if folder.is_dir() else []


def writes(github: gh.GitHub) -> list[str]:
    """The requests that came to the stand-in and are no reads, each as its method, its path and what the stand-in
    took it for: any but a GET and a query of GraphQL."""
    return [f"{request.method} {request.path} ({request.op})" for request in github.requests() if request.method != "GET" and request.op not in QUERIES]


def line(name: str, local: str, github: str = REPO, last: str = "never run", items: str = "no open items", retired: bool = False) -> tuple[str, ...]:
    """One line of coduck gh sync list, as its cells."""
    return (name, "product sync", local, github, last, items, "retired" if retired else "")


def listed(*rows: tuple[str, ...]) -> str:
    """What coduck gh sync list prints for the rows: columns as coduck review list pads them, and no blanks at the
    end of a line."""
    return "".join(f"{text.rstrip()}\n" for text in sf.aligned(rows).splitlines())


# Rule 715: new checks, registers and writes nothing to either side.


def test_new_registers_a_sync_config_and_writes_nothing_to_either_side(sync, isolated, tmp_path):
    """The smallest sync config for CoDuck is registered under its name: the database holds it with the digest of
    the file, the file is kept byte for byte beside it, and the command says what it pairs. Nothing of the state
    repository changed, no request wrote to GitHub, and the issues there are as they were."""
    store = gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.issue(REPO, "Search is slow")
    before = (rp.kept(rp.state_folder(isolated), leave_out=(syncdb.FOLDER,)), sync.github.holds())
    file = sync.written("work", gs.coduck_config())

    ran = sync.run(tmp_path, "gh", "sync", "new", "work", file)

    assert before_the_plan(ran) == (0, f"registered sync config work: product {PRODUCT} in default with {REPO}\n", "")
    row = registered()["work"]
    assert (row["digest"], row["kind"], row["store"], row["repository"], bool(row["retired"]), row["replaces"]) == (hashlib.sha256(file.read_bytes()).hexdigest(), "product", "coduck", "default", False, None)
    assert kept_files() == ["work.toml"] and (syncdb.home() / "configs" / "work.toml").read_bytes() == file.read_bytes()
    assert (rp.kept(rp.state_folder(isolated), leave_out=(syncdb.FOLDER,)), sync.github.holds()) == before
    assert sf.main(store) is not None and writes(sync.github) == []


def test_new_prints_what_a_first_sync_run_would_do(sync, isolated, tmp_path):
    """After the line of the registration, new prints the plan of a first sync run, as plan does, with the same
    links: each local issue that would get a twin and each issue on GitHub that would get a local issue. The two
    issues that the default filter keeps local are not among them."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    arriving = [sync.github.issue(REPO, "Search is slow"), sync.github.issue(REPO, "Export to PDF")]

    ran = sync.run(tmp_path, "gh", "sync", "new", "work", sync.written("work", gs.coduck_config()))
    planned = sync.run(tmp_path, "gh", "sync", "plan", "work")

    assert (ran.status, ran.err) == (0, "")
    assert (planned.status, ran.out.splitlines(keepends=True)[1:]) == (0, planned.out.splitlines(keepends=True))
    assert [name for name in ("1-fold-accents", "2-sort-by-date", *arriving) if name not in ran.out] == []
    assert [name for name in ("3-crash-on-paste", "4-dark-mode") if name in ran.out] == []


def test_new_registers_also_where_the_plan_of_a_first_sync_run_cannot_be_made(sync, isolated, tmp_path):
    """The registration asks GitHub for the login, the repository and its issue statuses, and never for the list of
    its issues, which the plan of a first sync run reads. Where gh cannot read that list just then, the sync config
    is registered all the same: new says in a line that the plan cannot be made now and which command prints it,
    and ends with 0, since an exit status of 1 would say that nothing was registered."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.refuse("issues", 500, "Server Error", times=3)

    ran = sync.run(tmp_path, "gh", "sync", "new", "work", sync.written("work", gs.coduck_config()))
    planned = sync.run(tmp_path, "gh", "sync", "plan", "work")

    unmade = "the plan of a first sync run cannot be made now: gh cannot reach GitHub: GitHub answered 500: Server Error; coduck gh sync plan work prints it\n"
    assert sf.outcome(ran) == (0, f"registered sync config work: product {PRODUCT} in default with {REPO}\n{unmade}", "")
    assert (list(registered()), planned.status, "create on GitHub  1-fold-accents" in planned.out) == (["work"], 0, True)


def test_new_refuses_a_file_that_is_no_sync_config_and_a_name_that_is_none(sync, isolated, tmp_path):
    """A file that does not fit the format is refused with the key at fault, a file that cannot be read with its
    path, one that is no text, and a name of another form than a to z, digits and single hyphens. Nothing is
    registered, and GitHub is asked nothing."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    no_repository = sync.written("lacking", f'format = 1\n\n[product.coduck]\nproduct = "{PRODUCT}"\n\n[product.github]\n')
    good = sync.written("work", gs.coduck_config())
    binary = tmp_path / "binary.toml"
    binary.write_bytes(b"format = 1\n\xff\xfe")

    lacking = sync.run(tmp_path, "gh", "sync", "new", "work", no_repository)
    missing = sync.run(tmp_path, "gh", "sync", "new", "work", tmp_path / "nowhere.toml")
    no_text = sync.run(tmp_path, "gh", "sync", "new", "work", binary)
    named = {name: sync.run(tmp_path, "gh", "sync", "new", name, good) for name in ("Work", "work_2", "a" * 41, "..", "x/y")}

    assert (lacking.status, lacking.out, lacking.err.startswith("coduck: product.github.repo")) == (1, "", True)
    assert sf.outcome(missing) == (1, "", f"coduck: the sync config cannot be read from {tmp_path / 'nowhere.toml'}: No such file or directory\n")
    assert sf.outcome(no_text) == (1, "", "coduck: the sync config is no text in UTF-8\n")
    assert {name: sf.outcome(ran) for name, ran in named.items()} == {name: (1, "", f"coduck: {name} is no name of a sync config: a to z, digits and single hyphens, at most 40 characters\n") for name in named}
    assert (registered(), kept_files(), sync.github.requests()) == ({}, [], [])


def test_new_refuses_a_sync_config_that_fails_a_check_of_its_own(sync, every_attribute, isolated, tmp_path):
    """Each check of a sync config that needs neither side refuses the registration with the key at fault: a path
    that create_in makes and glob does not match, comments among the fields of a sync config for files, a value in
    two rows of one side of a mapping, and for CoDuck a local value of a state row that is none of the seven
    states. Nothing is registered, and GitHub is asked nothing."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    folder = tmp_path / "issues"
    folder.mkdir()
    twice = '[[sync.value_mappings.state]]\nlocal = "paused"\ngithub = "Todo"\n\n[[sync.value_mappings.state]]\nlocal = "todo"\ngithub = "Todo"\n'
    wrong = {
        "product.files.create_in": f'format = 1\n\n[product.files]\nglob = "{folder}/*.md"\ncreate_in = "{folder}/{{number}}.txt"\n\n[product.github]\nrepo = "{REPO}"\n',
        "sync.fields.1": gs.files_config(folder, more='[sync]\nfields = ["comments"]\n'),
        "sync.value_mappings.state.2.github": gs.coduck_config(more=twice),
        "sync.value_mappings.state.1.local": gs.coduck_config(more='[[sync.value_mappings.state]]\nlocal = "doing"\ngithub = "In progress"\n'),
    }

    refused = {key: every_attribute("gh", "sync", "new", f"wrong-{at}", sync.written(f"wrong-{at}", text)) for at, (key, text) in enumerate(wrong.items())}

    assert {key: (ran.status, ran.out, ran.err.startswith(f"coduck: {key}")) for key, ran in refused.items()} == dict.fromkeys(wrong, (1, "", True))
    assert (registered(), kept_files(), sync.github.requests()) == ({}, [], [])


def test_new_refuses_a_name_that_is_taken_also_by_a_retired_sync_config(sync, isolated, tmp_path):
    """A name is used once: a second sync config under it is refused, with -r NAME named as the way to take its
    place, and so is one under the name of a sync config that is retired."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    file = sync.registered("work", gs.coduck_config())
    asked = len(sync.github.requests())

    again = sync.run(tmp_path, "gh", "sync", "new", "work", file)
    sync.run(tmp_path, "gh", "sync", "retire", "work")
    after = sync.run(tmp_path, "gh", "sync", "new", "work", file)

    assert sf.outcome(again) == (1, "", "coduck: there is a sync config work already, and a sync config never changes; register this one under another name, with -r work where it takes its place\n")
    assert sf.outcome(after) == (1, "", "coduck: there was a sync config work, which is retired, and its name stays taken; register this one under another name\n")
    assert (sorted(registered()), kept_files(), len(sync.github.requests())) == (["work"], ["work.toml"], asked)


def test_new_refuses_a_sync_config_rooted_in_a_project(sync, isolated, tmp_path):
    """This version syncs products alone: a project sync is refused before either side is read."""
    gs.seeded(isolated, products={PRODUCT: sf.product("Work")})
    project = sync.written("rewrite", 'format = 1\n\n[project.coduck]\nproject = "12-parser-rewrite"\n\n[project.github]\nproject = "orgs/acme/projects/7"\ncreate_in = "acme/work"\n')

    refused = sync.run(tmp_path, "gh", "sync", "new", "rewrite", project)

    assert sf.outcome(refused) == (1, "", "coduck: the sync config is rooted in a project, and this version of the GitHub sync syncs products alone\n")
    assert (registered(), kept_files(), sync.github.requests()) == ({}, [], [])


def test_new_runs_gh_and_refuses_without_it_before_anything_else(sync, isolated, tmp_path):
    """Rule 549 for new: on a PATH of git alone it is refused in the words that name gh, before the screen names,
    which are equal here, and before the state folder is made, while a usage error of its own comes first."""
    alone = {"PATH": str(gh.only_git(tmp_path / "git-alone")), **git_config({CLIUSER: "Eva", WEBUSER: "eva"})}
    file = sync.written("work", gs.coduck_config())

    refused = sync.run(tmp_path, "gh", "sync", "new", "work", file, env=alone)
    misused = sync.run(tmp_path, "gh", "sync", "new", "work", env=alone)

    assert sf.outcome(refused) == (1, "", NO_GH)
    assert (misused.status, misused.out) == (2, "")
    assert not isolated.state.exists()


# Rule 718: both sides must exist, and gh must read the repository with the rights the sync config needs.


def test_new_refuses_a_product_that_does_not_exist_and_creates_none(sync, isolated, tmp_path):
    """The product of a sync config for CoDuck, and the one a new local issue gets, are products of the current
    state repository, by their full names; where one is missing the sync config is refused before GitHub is asked,
    and no product is made."""
    store = gs.seeded(isolated)
    sync.github.repo(REPO)
    main = sf.main(store)
    lost = sync.written("lost", gs.coduck_config(product="7-lost"))
    by_id = sync.written("short", gs.coduck_config(product="1"))
    elsewhere = sync.written("elsewhere", f'format = 1\n\n[product.coduck]\nproduct = "{PRODUCT}"\ncreate_in = "9-triage"\n\n[product.github]\nrepo = "{REPO}"\n')

    refused = {name: sync.run(tmp_path, "gh", "sync", "new", name, file) for name, file in (("lost", lost), ("short", by_id), ("elsewhere", elsewhere))}

    said = "coduck: there is no product {} in the state repository default; the GitHub sync makes no product, and coduck product list lists them\n"
    assert {name: sf.outcome(ran) for name, ran in refused.items()} == {"lost": (1, "", said.format("7-lost")), "short": (1, "", said.format("1")), "elsewhere": (1, "", said.format("9-triage"))}
    assert (registered(), kept_files(), sync.github.requests(), sf.main(store)) == ({}, [], [], main)


def test_new_refuses_a_repository_that_gh_cannot_read_and_creates_none(sync, isolated, tmp_path):
    """A repository that does not exist, or that the login of gh may not see, is refused with what GitHub answered,
    for the repository of the sync config and for the one in which it creates twins; so is one whose issues are
    turned off, one that GitHub cannot answer for now, and a gh whose login GitHub refuses. Nothing is registered,
    and no request wrote."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.repo(OTHER_REPO)
    with sync.github.changing() as hub:
        hub["repos"][OTHER_REPO]["has_issues"] = False
    before = sync.github.holds()
    absent = sync.written("absent", gs.coduck_config(repo="acme/absent"))
    creating = sync.written("creating", f'format = 1\n\n[product.coduck]\nproduct = "{PRODUCT}"\n\n[product.github]\nrepo = "{REPO}"\ncreate_in = "acme/absent"\n')
    closed = sync.written("closed", gs.coduck_config(repo=OTHER_REPO))

    refused = {name: sync.run(tmp_path, "gh", "sync", "new", name, file) for name, file in (("absent", absent), ("creating", creating), ("closed", closed))}
    sync.github.refuse("repository", 502, "Bad Gateway")
    unreached = sync.run(tmp_path, "gh", "sync", "new", "work", sync.written("work", gs.coduck_config()))
    sync.github.refuse("user", 401, "Bad credentials")
    logged_out = sync.run(tmp_path, "gh", "sync", "new", "work", sync.written("work", gs.coduck_config()))

    gone = f"coduck: gh cannot read the repository acme/absent as {gh.LOGIN}: GitHub answered 404, Not Found; the GitHub sync makes no repository\n"
    assert {name: sf.outcome(ran) for name, ran in refused.items()} == {
        "absent": (1, "", gone),
        "creating": (1, "", gone),
        "closed": (1, "", f"coduck: the repository {OTHER_REPO} has no issues: they are turned off in its settings on GitHub\n"),
    }
    assert sf.outcome(unreached) == (1, "", f"coduck: gh cannot read the repository {REPO} as {gh.LOGIN} now: GitHub answered 502: Bad Gateway\n")
    assert sf.outcome(logged_out) == (1, "", "coduck: gh cannot read the login of gh: GitHub answered 401, Bad credentials\n")
    assert (registered(), kept_files(), writes(sync.github), sync.github.holds()) == ({}, [], [], before)


def test_new_refuses_a_repository_whose_login_may_not_write_issues(sync, isolated, tmp_path):
    """The login of gh must be allowed to push to the repository or to triage its issues: one that may only read is
    refused, for the repository of the sync config and for the one in which it creates twins, and one that may triage
    is taken."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.repo("acme/read", permission="read")
    sync.github.repo("acme/triage", permission="triage")
    reading = sync.written("reading", gs.coduck_config(repo="acme/read"))
    creating = sync.written("creating", f'format = 1\n\n[product.coduck]\nproduct = "{PRODUCT}"\n\n[product.github]\nrepo = "{REPO}"\ncreate_in = "acme/read"\n')

    refused = {name: sync.run(tmp_path, "gh", "sync", "new", name, file) for name, file in (("reading", reading), ("creating", creating))}
    triaging = sync.run(tmp_path, "gh", "sync", "new", "triaging", sync.written("triaging", gs.coduck_config(repo="acme/triage")))

    said = f"coduck: {gh.LOGIN}, the login of gh, may not write issues in the repository acme/read: the GitHub sync needs the right to push there or to triage its issues\n"
    assert {name: sf.outcome(ran) for name, ran in refused.items()} == dict.fromkeys(refused, (1, "", said))
    assert (triaging.status, triaging.err) == (0, "")
    assert (sorted(registered()), kept_files(), writes(sync.github)) == (["triaging"], ["triaging.toml"], [])


# Rule 717: a public repository needs -y.


def test_a_public_repository_is_refused_without_y_and_taken_with_it(sync, isolated, tmp_path):
    """Where the repository in which the sync config creates twins is public, new is refused until -y agrees to it,
    and the refusal keeps nothing of what it read of GitHub, the issue statuses of the repository among it; a public
    repository whose issues are only read, with twins created in a private one, needs no -y."""
    gs.seeded(isolated)
    sync.github.repo(REPO, private=False)
    sync.github.repo(OTHER_REPO)
    file = sync.written("work", gs.coduck_config())
    reading = sync.written("reading", f'format = 1\n\n[product.coduck]\nproduct = "{PRODUCT}"\n\n[product.github]\nrepo = "{REPO}"\ncreate_in = "{OTHER_REPO}"\n')

    refused = sync.run(tmp_path, "gh", "sync", "new", "work", file)
    nothing = (registered(), kept_files(), syncdb.Db().statuses(REPO))
    agreed = sync.run(tmp_path, "gh", "sync", "new", "-y", "work", file)
    read_only = sync.run(tmp_path, "gh", "sync", "new", "reading", reading)

    assert sf.outcome(refused) == (1, "", f"coduck: the repository {REPO}, in which the sync config creates twins, is public, so anyone can read everything that is synced there; agree to that with -y\n")
    assert nothing == ({}, [], None)
    assert (agreed.status, agreed.err, read_only.status, read_only.err) == (0, "", 0, "")
    assert (sorted(registered()), writes(sync.github)) == (["reading", "work"], [])


# Rule 716: -r OLD.


def test_new_with_r_retires_the_old_sync_config_and_goes_on_from_its_read_time(sync, isolated, tmp_path):
    """new -r OLD NAME FILE registers NAME in the place of OLD: OLD is retired, NAME names it as the one it replaces,
    and the time up to which OLD read the repository, with the tag of that read, is NAME's. An OLD that is not
    registered, or is retired already, is refused and nothing is registered."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.registered("work", gs.coduck_config())
    syncdb.Db().keep_read("work", REPO, "2026-12-01T09:00:00+00:00", 'W/"tag"')
    file = sync.written("work2", gs.coduck_config(more='[sync]\ntext_merge = "confirm"\n'))

    unknown = sync.run(tmp_path, "gh", "sync", "new", "-r", "wrok", "work2", file)
    replaced = sync.run(tmp_path, "gh", "sync", "new", "-r", "work", "work2", file)
    retired = sync.run(tmp_path, "gh", "sync", "new", "-r", "work", "work3", file)

    assert sf.outcome(unknown) == (1, "", "coduck: there is no sync config wrok; coduck gh sync list lists them\n")
    assert before_the_plan(replaced, 2) == (0, f"registered sync config work2: product {PRODUCT} in default with {REPO}\nretired sync config work, from whose last read of GitHub work2 goes on\n", "")
    assert sf.outcome(retired) == (1, "", "coduck: the sync config work is retired already, so no sync config takes its place\n")
    rows = registered()
    assert {name: (bool(row["retired"]), row["replaces"]) for name, row in rows.items()} == {"work": (True, None), "work2": (False, "work")}
    assert syncdb.Db().read_of("work2", REPO) == ("2026-12-01T09:00:00+00:00", 'W/"tag"')


def test_new_with_r_that_is_refused_after_github_was_read_leaves_the_old_sync_config_as_it_was(sync, isolated, tmp_path):
    """OLD is retired, and hands over the time up to which it read the repository, only once NAME is registered: a
    registration that GitHub refuses, by a repository gh cannot read or a public one that was not agreed to, leaves
    OLD not retired with its read time, and registers nothing."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.repo(OTHER_REPO, private=False)
    sync.registered("work", gs.coduck_config())
    syncdb.Db().keep_read("work", REPO, "2026-12-01T09:00:00+00:00", 'W/"tag"')
    before = registered()
    absent = sync.written("absent", gs.coduck_config(repo="acme/absent"))
    public = sync.written("public", f'format = 1\n\n[product.coduck]\nproduct = "{PRODUCT}"\n\n[product.github]\nrepo = "{REPO}"\ncreate_in = "{OTHER_REPO}"\n')

    refused = [sync.run(tmp_path, "gh", "sync", "new", "-r", "work", "work2", file) for file in (absent, public)]

    db = syncdb.Db()
    assert [(ran.status, ran.out) for ran in refused] == [(1, ""), (1, "")]
    assert ["GitHub answered 404" in refused[0].err, "agree to that with -y" in refused[1].err] == [True, True]
    assert registered() == before and before["work"]["retired"] is None and kept_files() == ["work.toml"]
    assert (db.read_of("work", REPO), db.read_of("work2", REPO), db.statuses(OTHER_REPO)) == (("2026-12-01T09:00:00+00:00", 'W/"tag"'), (None, None), None)
    assert writes(sync.github) == []


# Rule 719: for files, the folder that the pattern starts from.


def test_new_for_files_needs_the_folder_that_the_pattern_starts_from(sync, tmp_path):
    """A sync config for files is refused while the path of its glob up to the first wildcard is no folder, so that
    a folder absent as a whole is never taken for files that are gone; once the folder is there it is registered."""
    sync.github.repo(REPO)
    folder = tmp_path / "work" / "issues"
    file = sync.written("notes", gs.files_config(folder))

    refused = sync.run(tmp_path, "gh", "sync", "new", "notes", file)
    nothing = (registered(), kept_files(), sync.github.requests())
    folder.mkdir(parents=True)
    taken = sync.run(tmp_path, "gh", "sync", "new", "notes", file)

    assert sf.outcome(refused) == (1, "", f"coduck: the folder that the pattern {folder}/*.md starts from, {folder}, does not exist; the GitHub sync makes no such folder\n")
    assert nothing == ({}, [], [])
    assert before_the_plan(taken) == (0, f"registered sync config notes: files {folder}/*.md with {REPO}\n", "")


# Rule 720: the state repository of a sync config.


def test_a_sync_config_for_coduck_belongs_to_the_state_repository_current_when_it_is_registered(sync, coduck, isolated, tmp_path):
    """A sync config for CoDuck records the state repository that is current when it is registered. After a switch
    to another one, a sync config for a product of that one is registered there, one for a product that only the
    first holds is refused, and list names the state repository of each."""
    gs.seeded(isolated)
    rp.made(isolated, "team", {"products/3-pond.md": sf.product("Pond")})
    sync.github.repo(REPO)
    sync.github.repo(OTHER_REPO)
    sync.registered("work", gs.coduck_config())

    coduck.ok(tmp_path, "state", "switch", "team")
    pond = sync.run(tmp_path, "gh", "sync", "new", "pond", sync.written("pond", gs.coduck_config(product="3-pond", repo=OTHER_REPO)))
    foreign = sync.run(tmp_path, "gh", "sync", "new", "foreign", sync.written("foreign", gs.coduck_config()))
    listing = sync.run(tmp_path, "gh", "sync", "list")

    assert before_the_plan(pond) == (0, f"registered sync config pond: product 3-pond in team with {OTHER_REPO}\n", "")
    assert sf.outcome(foreign) == (1, "", f"coduck: there is no product {PRODUCT} in the state repository team; the GitHub sync makes no product, and coduck product list lists them\n")
    assert {name: (row["repository"], row["store_key"]) for name, row in registered().items()} == {"work": ("default", "coduck:default"), "pond": ("team", "coduck:team")}
    assert sf.outcome(listing) == (0, listed(line("pond", "product 3-pond in team", OTHER_REPO), line("work", f"product {PRODUCT} in default")), "")


def test_a_sync_config_for_files_touches_no_state_repository(sync, coduck, isolated, tmp_path):
    """A sync config for files is registered on a machine with no state repository at all, and makes none: the state
    folder then holds the folder of the GitHub sync alone. With a state repository there, every file of it is as it
    was after, also where current names a state repository that is not there and the screen names are equal, which
    a command that reads the state repository refuses. list with a file as ISSUE reads no more of it: it names the
    sets of the sync configs for files that hold the file."""
    sync.github.repo(REPO)
    sync.github.repo(OTHER_REPO)
    folder = tmp_path / "issues"
    folder.mkdir()
    equal = git_config({CLIUSER: "Eva", WEBUSER: "eva"})

    first = sync.run(tmp_path, "gh", "sync", "new", "notes", sync.written("notes", gs.files_config(folder)), env=equal)
    alone = sorted(path.name for path in rp.state_folder(isolated).iterdir())
    gs.seeded(isolated)
    (rp.state_folder(isolated) / rp.CURRENT).write_text("gone\n")
    before = rp.kept(rp.state_folder(isolated), leave_out=(syncdb.FOLDER,))
    second = sync.run(tmp_path, "gh", "sync", "new", "more", sync.written("more", gs.files_config(folder, repo=OTHER_REPO)), env=equal)
    file = folder / "7-export.md"
    file.write_text(sf.thing([("state", "todo")], "Export to PDF", None))
    selecting = sync.run(tmp_path, "gh", "sync", "list", "-j", file, env=equal)
    reading = coduck(tmp_path, "issue", "list")

    assert before_the_plan(first) == (0, f"registered sync config notes: files {folder}/*.md with {REPO}\n", "")
    assert alone == [syncdb.FOLDER]
    assert before_the_plan(second) == (0, f"registered sync config more: files {folder}/*.md with {OTHER_REPO}\n", "")
    assert (selecting.status, selecting.err) == (0, "")
    assert [(config["name"], config["sets"]) for config in json.loads(selecting.out)["configs"]] == [("more", ["local", "missing_remote"]), ("notes", ["local", "missing_remote"])]
    assert rp.kept(rp.state_folder(isolated), leave_out=(syncdb.FOLDER,)) == before
    assert {name: (row["store"], row["repository"]) for name, row in registered().items()} == {"notes": ("files", None), "more": ("files", None)}
    assert (reading.status, "gone" in reading.err) == (1, True)


def test_a_sync_config_for_coduck_reads_the_screen_names(sync, isolated, tmp_path):
    """A sync config for CoDuck is refused while the two screen names are equal, as every command that reads them
    is, before GitHub is asked."""
    gs.seeded(isolated)
    sync.github.repo(REPO)

    refused = sync.run(tmp_path, "gh", "sync", "new", "work", sync.written("work", gs.coduck_config()), env=git_config({CLIUSER: "Eva", WEBUSER: "eva"}))

    assert (refused.status, refused.out, "the same name as coduck.webuser" in refused.err) == (1, "", True)
    assert (registered(), sync.github.requests()) == ({}, [])


# Rule 721: the ids of the issue statuses are found at registration.


def test_the_ids_of_the_issue_statuses_are_bound_at_registration(sync, every_attribute, isolated, tmp_path):
    """Registering reads the issue statuses of the repository once, keeps them in the database, and binds the id of
    each one that a row or the built-in table of states names, also one that the repository gained beside the eight
    and a row names; a repository without issue statuses binds none and refuses no row. A rename on GitHub after
    that leaves the binding as it is."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    blocked = sync.github.add_status(REPO, "Blocked", "started")
    sync.github.repo(OTHER_REPO, statuses=False)
    folder = tmp_path / "issues"
    folder.mkdir()

    taken = every_attribute("gh", "sync", "new", "work", sync.written("work", gs.coduck_config(more=BLOCKED)))
    plain = every_attribute("gh", "sync", "new", "plain", sync.written("plain", gs.files_config(folder, repo=OTHER_REPO, more=BLOCKED)))
    sync.github.rename_status(REPO, "Blocked", "Stuck")

    db = syncdb.Db()
    assert (taken.status, taken.err, plain.status, plain.err) == (0, "", 0, "")
    assert db.bound("work", REPO) == STATUS_IDS | {"Blocked": blocked}
    assert {status.name: (status.id, status.number) for status in db.statuses(REPO) or ()} == {name: (ident, None) for name, ident in STATUS_IDS.items()} | {"Blocked": (blocked, None)}
    assert (db.statuses(OTHER_REPO), db.bound("plain", OTHER_REPO)) == (None, None)
    assert [request.op for request in sync.github.requests() if request.op == "statuses"] == ["statuses", "statuses"]
    assert writes(sync.github) == []


def test_an_issue_status_of_the_built_in_table_that_the_repository_lacks_is_not_bound_and_refuses_nothing(sync, every_attribute, isolated, tmp_path):
    """Only a row of the sync config must name issue statuses that the repository has. Of the built-in table of
    states the repository may lack some, as one whose owner removed three of them: the sync config is registered,
    and the ids of the issue statuses the repository has are bound, those a row names among them, and no other."""
    gs.seeded(isolated)
    having = ("Backlog", "Todo", "In progress", "Done", "Not planned")
    sync.github.repo(REPO, statuses=having)
    todo = '[[sync.value_mappings.state]]\nlocal = ["todo", "paused"]\ngithub = "Todo"\n'

    taken = every_attribute("gh", "sync", "new", "work", sync.written("work", gs.coduck_config(more=todo)))

    db = syncdb.Db()
    assert before_the_plan(taken) == (0, f"registered sync config work: product {PRODUCT} in default with {REPO}\n", "")
    assert [status.name for status in db.statuses(REPO) or ()] == list(having)
    assert db.bound("work", REPO) == {status.name: status.id for status in db.statuses(REPO) or ()}
    assert sorted(db.bound("work", REPO) or ()) == sorted(having) and writes(sync.github) == []


def test_a_row_naming_an_issue_status_the_repository_lacks_is_refused(sync, every_attribute, isolated, tmp_path):
    """A row of the mapping of state that names an issue status which the repository of the sync config does not
    have is refused, with the issue statuses it has, and nothing is registered, the list of its issue statuses
    among it."""
    gs.seeded(isolated)
    sync.github.repo(REPO)

    refused = every_attribute("gh", "sync", "new", "work", sync.written("work", gs.coduck_config(more=BLOCKED)))

    assert sf.outcome(refused) == (1, "", f"coduck: sync.value_mappings.state names the issue status Blocked, which the repository {REPO} lacks; its issue statuses are {', '.join(STATUS_IDS)}\n")
    assert (registered(), kept_files(), syncdb.Db().statuses(REPO), writes(sync.github)) == ({}, [], None, [])


# Rule 626 in use: two sync configs of one local issue store map every value alike.


def test_a_second_sync_config_of_one_store_that_maps_a_value_differently_is_refused(sync, every_attribute, isolated, tmp_path):
    """A sync config is refused where another one of the same local issue store, not retired, maps a value of the
    same sync attribute to another value, before GitHub is asked; one of another store with the same rows is
    registered, and so is the same one once the other is retired or is the one it replaces."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.repo(OTHER_REPO)
    folder = tmp_path / "issues"
    folder.mkdir()
    sync.registered("work", gs.coduck_config())
    asked = len(sync.github.requests())
    differing = sync.written("differing", gs.coduck_config(repo=OTHER_REPO, more=IN_REVIEW))

    refused = every_attribute("gh", "sync", "new", "differing", differing)
    unasked = len(sync.github.requests())
    of_files = every_attribute("gh", "sync", "new", "notes", sync.written("notes", gs.files_config(folder, repo=OTHER_REPO, more=IN_REVIEW)))
    replacing = every_attribute("gh", "sync", "new", "-r", "work", "differing", differing)

    assert (refused.status, refused.out) == (1, "")
    assert refused.err.startswith("coduck: the sync config work is of the same local issue store and maps a value differently: ") and "paused" in refused.err
    assert refused.err.endswith("; two sync configs of one local issue store map every value alike\n")
    assert unasked == asked
    assert (of_files.status, of_files.err, replacing.status, replacing.err) == (0, "", 0, "")
    assert {name: bool(row["retired"]) for name, row in registered().items()} == {"work": True, "notes": False, "differing": False}


# Rules 722 and 723: list and show.


def run_of(name: str, ended: str, status: int) -> None:
    """Keeps a sync run of the sync config that ended at the time with the exit status, as a sync run keeps it."""
    with syncdb.Db().transaction() as connection:
        connection.execute("INSERT INTO runs (config, started, ended, status) VALUES (?, ?, ?, ?)", (name, ended, ended, status))


def test_list_prints_every_sync_config_as_text_and_as_json(sync, isolated, tmp_path):
    """list prints a line for each sync config, by name: its kind, its local side, for CoDuck with its state
    repository, its side of GitHub, when its last sync run ended, its open items, and whether it is retired; with -j
    one document with the same of each. With none registered it prints nothing, and as JSON an empty list."""
    empty = (sync.run(tmp_path, "gh", "sync", "list"), sync.run(tmp_path, "gh", "sync", "list", "-j"))
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.repo(OTHER_REPO)
    folder = tmp_path / "issues"
    folder.mkdir()
    sync.registered("work", gs.coduck_config())
    sync.registered("work2", gs.coduck_config(), "-r", "work")
    sync.registered("notes", gs.files_config(folder, repo=OTHER_REPO))
    run_of("work2", "2026-12-15T16:03:35+00:00", 3)
    run_of("work2", "2026-12-16T08:00:00+00:00", 0)
    syncdb.Db().keep_open_items("work2", [{"kind": "conflict", "local": "1-fold-accents", "github": f"{REPO}#1", "attribute": "title", "since": "2026-12-16T08:00:00+00:00"}])
    asked = len(sync.github.requests())

    text = sync.run(tmp_path, "gh", "sync", "list")
    as_json = sync.run(tmp_path, "gh", "sync", "list", "-j")

    rows = registered()
    assert [sf.outcome(ran) for ran in empty] == [(0, "", ""), (0, json.dumps({"format": 1, "configs": []}, indent=2) + "\n", "")]
    assert sf.outcome(text) == (
        0,
        listed(
            line("notes", f"files {folder}/*.md", OTHER_REPO),
            line("work", f"product {PRODUCT} in default", retired=True),
            line("work2", f"product {PRODUCT} in default", last="last run 2026-12-16T08:00:00+00:00", items="1 open item"),
        ),
        "",
    )
    assert (as_json.status, as_json.err) == (0, "")
    assert json.loads(as_json.out) == {
        "format": 1,
        "configs": [
            {"name": "notes", "kind": "product", "store": "files", "local": f"{folder}/*.md", "github": OTHER_REPO, "retired": False, "registered": rows["notes"]["registered"], "last_run": None, "open_items": 0},
            {"name": "work", "kind": "product", "store": "coduck", "local": PRODUCT, "github": REPO, "retired": True, "registered": rows["work"]["registered"], "last_run": None, "open_items": 0},
            {"name": "work2", "kind": "product", "store": "coduck", "local": PRODUCT, "github": REPO, "retired": False, "registered": rows["work2"]["registered"], "last_run": "2026-12-16T08:00:00+00:00", "open_items": 1},
        ],
    }
    assert len(sync.github.requests()) == asked
    assert common.seconds(rows["work"]["registered"]) <= common.seconds(rows["work2"]["registered"])


def test_a_sync_config_whose_file_is_gone_or_changed_is_listed_with_what_is_wrong(sync, every_attribute, isolated, tmp_path):
    """A sync config whose file beside the database is gone, or changed since it was registered, is a problem of
    that sync config alone: list prints it with what is wrong in the place of its two sides, as JSON with both
    null, and every other sync config as ever, and ends with 0; with ISSUE such a sync config has no sets. show
    refuses it with the file it was kept as, and names new -r as the way on unless it is retired. A retired sync
    config whose file is gone is told as retired to what plans or makes a sync run. One that a version which syncs
    more registered is listed so too by a version that does not read it, and shown as it was registered."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.github.repo(OTHER_REPO)
    folder = tmp_path / "issues"
    folder.mkdir()
    (tmp_path / "more").mkdir()
    sync.registered("notes", gs.files_config(folder, repo=OTHER_REPO))
    sync.registered("work", gs.coduck_config())
    sync.registered("gone", gs.files_config(folder))
    sync.run(tmp_path, "gh", "sync", "retire", "gone")
    newer = every_attribute("gh", "sync", "new", "newer", sync.written("newer", gs.files_config(tmp_path / "more", more=NEXT)))
    kept_issue(f"{REPO}#1", "Search is slow")
    configs = syncdb.home() / "configs"
    with open(configs / "work.toml", "a") as file:
        file.write("# a note\n")
    (configs / "gone.toml").unlink()

    text = sync.run(tmp_path, "gh", "sync", "list")
    as_json = sync.run(tmp_path, "gh", "sync", "list", "-j")
    selecting = sync.run(tmp_path, "gh", "sync", "list", f"{REPO}#1")
    shown = {name: sync.run(tmp_path, "gh", "sync", "show", *options, name) for name, options in (("work", ()), ("gone", ("-j",)), ("notes", ()), ("newer", ()))}

    rows = registered()
    assert (newer.status, newer.err) == (0, "")
    assert sf.outcome(text) == (
        0,
        listed(
            line("gone", "its file is gone", "", retired=True),
            line("newer", "its file is no sync config that this version reads", ""),
            line("notes", f"files {folder}/*.md", OTHER_REPO),
            line("work", "its file changed since it was registered", ""),
        ),
        "",
    )
    assert (as_json.status, as_json.err) == (0, "")
    assert json.loads(as_json.out) == {
        "format": 1,
        "configs": [
            {"name": "gone", "kind": "product", "store": "files", "local": None, "github": None, "retired": True, "registered": rows["gone"]["registered"], "last_run": None, "open_items": 0},
            {"name": "newer", "kind": "product", "store": "files", "local": None, "github": None, "retired": False, "registered": rows["newer"]["registered"], "last_run": None, "open_items": 0},
            {"name": "notes", "kind": "product", "store": "files", "local": f"{folder}/*.md", "github": OTHER_REPO, "retired": False, "registered": rows["notes"]["registered"], "last_run": None, "open_items": 0},
            {"name": "work", "kind": "product", "store": "coduck", "local": None, "github": None, "retired": False, "registered": rows["work"]["registered"], "last_run": None, "open_items": 0},
        ],
    }
    assert sf.outcome(selecting) == (0, "", "")
    assert sf.outcome(shown["work"]) == (
        1,
        "",
        f"coduck: the sync config work cannot be shown as it was registered: its file changed since it was registered ({configs / 'work.toml'}); coduck gh sync new -r work NAME FILE registers its file again, under a new name in its place\n",
    )
    assert sf.outcome(shown["gone"]) == (1, "", f"coduck: the sync config gone cannot be shown as it was registered: its file is gone ({configs / 'gone.toml'})\n")
    assert [(shown[name].status, shown[name].err) for name in ("notes", "newer")] == [(0, ""), (0, "")]
    assert shown["newer"].out.endswith(f"\n\n{(configs / 'newer.toml').read_text()}")
    with pytest.raises(common.Refused, match="the sync config gone is retired, and no sync run is made for it any more"):
        syncrun.active("gone")
    with pytest.raises(common.Refused, match="the sync config work is no longer as it was registered"):
        syncrun.active("work")


def kept_issue(address: str, title: str, state: str = "S_2", labels: tuple[str, ...] = (), assignees: tuple[str, ...] = ()) -> None:
    """Keeps an issue on GitHub in the database as a sync run keeps one it read, its state the id of an issue
    status."""
    values = {"title": title, "text": "", "state": state, "labels": frozenset(labels), "assignees": frozenset(assignees), "milestone": None}
    syncdb.Db().keep_remote(Remote(address, values, f"I_{address.rpartition('#')[2]}", gh.LOGIN, "2026-12-16T08:00:00Z", frozenset()), None)


def held(name: str, local: str, sets: str, github: str = REPO) -> str:
    """The line of coduck gh sync list ISSUE for the one sync config that holds the issue, in the sets named."""
    return listed((*line(name, local, github)[:-1], f"in {sets}", ""))


def test_list_with_an_issue_prints_the_sync_configs_that_hold_it_and_asks_github_nothing(sync, isolated, tmp_path):
    """With ISSUE, list prints only the sync configs that have the issue in one of their sets, each with those sets:
    a local issue, in CoDuck by its name, its id or its words and for files by its path, in LOCAL, PAIRED or
    MISSING_REMOTE, and an issue on GitHub, as OWNER/NAME#N, in GH or MISSING_LOCAL, as the database last read it.
    An issue that the default filter keeps local is in PAIRED alone once its twin is in the sync set, and that twin
    gets no local issue. An issue in no set prints nothing, and so does an issue on GitHub that no sync run read.
    It sends no request."""
    gs.seeded(isolated, gs.ISSUES | {"5-export-to-pdf": sf.issue("Export to PDF", product=PRODUCT, state="inbox", twin=f"{REPO}#2")})
    sync.github.repo(REPO)
    sync.github.repo(OTHER_REPO)
    folder = tmp_path / "issues"
    folder.mkdir()
    file = folder / "7-export.md"
    file.write_text(sf.thing([("state", "todo")], "Export to PDF", None))
    sync.registered("work", gs.coduck_config())
    sync.registered("notes", gs.files_config(folder, repo=OTHER_REPO))
    kept_issue(f"{REPO}#1", "Search is slow")
    kept_issue(f"{REPO}#2", "Export to PDF")
    asked = len(sync.github.requests())

    issues = ("1-fold-accents", "2", "crash-on-paste", "5", str(file), f"{REPO}#1", f"{REPO}#2", f"{REPO}#99")
    found = {issue: sync.run(tmp_path, "gh", "sync", "list", issue) for issue in issues}
    by_path = sync.run(folder, "gh", "sync", "list", "7-export.md")
    as_json = sync.run(tmp_path, "gh", "sync", "list", "-j", "1")

    work, notes = f"product {PRODUCT} in default", f"files {folder}/*.md"
    assert {issue: sf.outcome(ran) for issue, ran in found.items()} == {
        "1-fold-accents": (0, held("work", work, "local, missing_remote"), ""),
        "2": (0, held("work", work, "local, missing_remote"), ""),
        "crash-on-paste": (0, "", ""),
        "5": (0, held("work", work, "paired"), ""),
        str(file): (0, held("notes", notes, "local, missing_remote", OTHER_REPO), ""),
        f"{REPO}#1": (0, held("work", work, "gh, missing_local"), ""),
        f"{REPO}#2": (0, held("work", work, "gh"), ""),
        f"{REPO}#99": (0, "", ""),
    }
    assert sf.outcome(by_path) == sf.outcome(found[str(file)])
    assert (as_json.status, as_json.err) == (0, "")
    rows = registered()
    assert json.loads(as_json.out) == {
        "format": 1,
        "configs": [
            {"name": "work", "kind": "product", "store": "coduck", "local": PRODUCT, "github": REPO, "retired": False, "registered": rows["work"]["registered"], "last_run": None, "open_items": 0, "sets": ["local", "missing_remote"]},
        ],
    }
    assert len(sync.github.requests()) == asked


def test_list_with_an_issue_refuses_what_names_no_issue_and_leaves_out_a_retired_sync_config(sync, isolated, tmp_path):
    """An ISSUE that is no issue on GitHub as OWNER/NAME#N, no file, and no issue of the current state repository by
    its name, its id or its words is refused, and so is an id that several issues have. A sync config that is
    retired makes no sync run, so it has no sets."""
    gs.seeded(isolated, gs.ISSUES | {"1-other": sf.issue("Other", product=PRODUCT, state="todo")})
    sync.github.repo(REPO)
    sync.registered("work", gs.coduck_config())
    kept_issue(f"{REPO}#1", "Search is slow")

    nowhere = sync.run(tmp_path, "gh", "sync", "list", "nowhere")
    twice = sync.run(tmp_path, "gh", "sync", "list", "1")
    before = sync.run(tmp_path, "gh", "sync", "list", f"{REPO}#1")
    sync.run(tmp_path, "gh", "sync", "retire", "work")
    after = {issue: sync.run(tmp_path, "gh", "sync", "list", issue) for issue in (f"{REPO}#1", "2-sort-by-date")}

    assert sf.outcome(nowhere) == (1, "", "coduck: nowhere names no issue: it is no file, no issue on GitHub as OWNER/NAME#N, and no issue of the state repository default by its name, its id or its words\n")
    assert (twice.status, twice.out, twice.err.startswith("coduck: issue 1 is the id of ")) == (1, "", True)
    assert sf.outcome(before) == (0, held("work", f"product {PRODUCT} in default", "gh, missing_local"), "")
    assert {issue: sf.outcome(ran) for issue, ran in after.items()} == {
        f"{REPO}#1": (0, "", ""),
        "2-sort-by-date": (1, "", "coduck: 2-sort-by-date names no issue that a sync config could hold: it is no file and no issue on GitHub as OWNER/NAME#N, and no sync config is for the issues of the current state repository of CoDuck\n"),
    }


def test_list_with_an_issue_asks_the_sync_configs_for_coduck_of_the_current_state_repository(sync, coduck, isolated, tmp_path):
    """With ISSUE, a sync config for CoDuck is asked where it belongs to the current state repository, whose issues
    the command reads: after a switch to another one it is left out, and a name of an issue is looked up in no state
    repository. Where such a sync config is asked, the command reads the screen names, and is refused while the two
    are equal, as every command that reads them."""
    gs.seeded(isolated)
    rp.made(isolated, "team", {"products/3-pond.md": sf.product("Pond")})
    sync.github.repo(REPO)
    sync.registered("work", gs.coduck_config())
    kept_issue(f"{REPO}#1", "Search is slow")
    equal = git_config({CLIUSER: "Eva", WEBUSER: "eva"})

    here = sync.run(tmp_path, "gh", "sync", "list", f"{REPO}#1")
    named_alike = sync.run(tmp_path, "gh", "sync", "list", f"{REPO}#1", env=equal)
    coduck.ok(tmp_path, "state", "switch", "team")
    elsewhere = {issue: sync.run(tmp_path, "gh", "sync", "list", issue, env=equal) for issue in (f"{REPO}#1", "1-fold-accents")}

    assert sf.outcome(here) == (0, held("work", f"product {PRODUCT} in default", "gh, missing_local"), "")
    assert (named_alike.status, named_alike.out, "the same name as coduck.webuser" in named_alike.err) == (1, "", True)
    assert {issue: (ran.status, ran.out) for issue, ran in elsewhere.items()} == {f"{REPO}#1": (0, ""), "1-fold-accents": (1, "")}
    assert elsewhere[f"{REPO}#1"].err == "" and "no sync config is for the issues of the current state repository of CoDuck" in elsewhere["1-fold-accents"].err


def test_list_with_an_issue_reads_github_through_the_mappings_and_the_filters_of_each_sync_config(sync, every_attribute, isolated, tmp_path):
    """The sets that list ISSUE names are those a sync run works out. The filter of both sides names local values
    and passes an issue on GitHub that holds a value which the attribute value mapping counts as the same, for an
    assignee the login that the reviewer's name stands for, which the sync config names as username. The GitHub
    filter names an issue status by its name, and passes an issue that holds the id that name was bound to."""
    gs.seeded(isolated, gs.ISSUES | {"5-a-defect": sf.issue("A defect", product=PRODUCT, state="todo", labels=["bug"])})
    sync.github.repo(REPO)
    labels = '[[sync.value_mappings.labels]]\nlocal = "bug"\ngithub = "defect"\n'
    github = f'[product.github]\nrepo = "{REPO}"\nusername = "octo"\n\n[product.github.filters]\nstate = ["Todo"]\n'
    root = f'format = 1\n\n[product.coduck]\nproduct = "{PRODUCT}"\n\n{github}\n'
    by_label = sync.written("defects", f'{root}[sync.filters]\nlabels = {{ any = ["bug"] }}\n\n{labels}')
    by_reviewer = sync.written("mine", f'{root}[sync.filters]\nassignees = {{ any = ["{REVIEWER}"] }}\n\n{labels}')
    registering = [every_attribute("gh", "sync", "new", name, file) for name, file in (("defects", by_label), ("mine", by_reviewer))]
    kept_issue(f"{REPO}#1", "Mapped label, in Todo", "S_3", labels=("defect",))
    kept_issue(f"{REPO}#2", "Mapped label, in Backlog", "S_2", labels=("defect",))
    kept_issue(f"{REPO}#3", "The local label, in Todo", "S_3", labels=("bug",))
    kept_issue(f"{REPO}#4", "Of the login, in Todo", "S_3", assignees=("octo",))
    kept_issue(f"{REPO}#5", "Of the reviewer's name, in Todo", "S_3", assignees=(REVIEWER,))
    asked = len(sync.github.requests())

    found = {issue: every_attribute("gh", "sync", "list", "-j", issue) for issue in (*(f"{REPO}#{number}" for number in range(1, 6)), "5-a-defect", "1-fold-accents")}

    assert [(ran.status, ran.err) for ran in registering] == [(0, ""), (0, "")]
    assert {issue: (ran.status, ran.err) for issue, ran in found.items()} == dict.fromkeys(found, (0, ""))
    assert {issue: {config["name"]: config["sets"] for config in json.loads(ran.out)["configs"]} for issue, ran in found.items()} == {
        f"{REPO}#1": {"defects": ["gh", "missing_local"]},
        f"{REPO}#2": {},
        f"{REPO}#3": {},
        f"{REPO}#4": {"mine": ["gh", "missing_local"]},
        f"{REPO}#5": {},
        "5-a-defect": {"defects": ["local", "missing_remote"]},
        "1-fold-accents": {},
    }
    assert len(sync.github.requests()) == asked


def test_show_prints_a_sync_config_as_it_was_registered_as_text_and_as_json(sync, isolated, tmp_path):
    """show prints the name, the digest, when it was registered, the state repository of a sync config for CoDuck,
    what it replaces, whether it is retired and its last sync run, then an empty line and the file byte for byte;
    with -j one document with the sync config as data. A name that is not registered is refused."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    folder = tmp_path / "issues"
    folder.mkdir()
    old = sync.registered("work", gs.coduck_config())
    new = sync.registered("work2", gs.coduck_config(more='[sync]\ntext_merge = "confirm"\n'), "-r", "work")
    notes = sync.registered("notes", gs.files_config(folder))
    run_of("work2", "2026-12-16T08:00:00+00:00", 3)
    asked = len(sync.github.requests())

    shown = {name: sync.run(tmp_path, "gh", "sync", "show", name) for name in ("work", "work2", "notes")}
    as_json = sync.run(tmp_path, "gh", "sync", "show", "-j", "work2")
    unknown = sync.run(tmp_path, "gh", "sync", "show", "wrok")

    rows = registered()
    digests = {name: hashlib.sha256(file.read_bytes()).hexdigest() for name, file in (("work", old), ("work2", new), ("notes", notes))}
    assert {name: sf.outcome(ran) for name, ran in shown.items()} == {
        "work": (0, f"sync config work\ndigest: {digests['work']}\nregistered: {rows['work']['registered']}\nstate repository: default\nretired\nlast run: never\n\n{old.read_text()}", ""),
        "work2": (0, f"sync config work2\ndigest: {digests['work2']}\nregistered: {rows['work2']['registered']}\nstate repository: default\nreplaces: work\nlast run: 2026-12-16T08:00:00+00:00, exit 3\n\n{new.read_text()}", ""),
        "notes": (0, f"sync config notes\ndigest: {digests['notes']}\nregistered: {rows['notes']['registered']}\nlast run: never\n\n{notes.read_text()}", ""),
    }
    assert (as_json.status, as_json.err) == (0, "")
    assert json.loads(as_json.out) == {
        "format": 1,
        "name": "work2",
        "digest": digests["work2"],
        "registered": rows["work2"]["registered"],
        "retired": False,
        "replaces": "work",
        "config": {"format": 1, "product": {"coduck": {"product": PRODUCT}, "github": {"repo": REPO}}, "sync": {"text_merge": "confirm"}},
        "last_run": {"at": "2026-12-16T08:00:00+00:00", "status": 3},
    }
    assert sf.outcome(unknown) == (1, "", "coduck: there is no sync config wrok; coduck gh sync list lists them\n")
    assert len(sync.github.requests()) == asked


def test_show_prints_the_file_of_a_sync_config_byte_for_byte(sync, isolated, tmp_path):
    """The file that show prints after the empty line is the bytes that were registered, whose digest stands above
    them: line endings of a carriage return and a line feed, and letters beyond ASCII, come out as they went in."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    raw = (gs.coduck_config() + "# gehört zu Wörk\n").replace("\n", "\r\n").encode()
    file = tmp_path / "crlf.toml"
    file.write_bytes(raw)
    registering = sync.run(tmp_path, "gh", "sync", "new", "crlf", file)

    shown = subprocess.run(gh.syncing("gh", "sync", "show", "crlf"), cwd=tmp_path, env=environment(sync.stand_in.env()), stdin=subprocess.DEVNULL, capture_output=True, check=False)

    digest = hashlib.sha256(raw).hexdigest()
    assert (registering.status, registering.err) == (0, "")
    assert (shown.returncode, shown.stderr) == (0, b"")
    head, _, printed = shown.stdout.partition(b"\n\n")
    assert head.decode().splitlines() == ["sync config crlf", f"digest: {digest}", f"registered: {registered()['crlf']['registered']}", "state repository: default", "last run: never"]
    assert printed == raw and b"\r\n" in printed and hashlib.sha256(printed).hexdigest() == digest


# Rule 724: retire.


def test_retire_ends_a_sync_config_and_keeps_its_pairs_and_its_log(sync, isolated, tmp_path):
    """retire marks the sync config retired and says so. The pairs of its local issue store and its sync log stay
    as they were, the command that plans or makes a sync run is refused it from then on, and a second retire and a
    retire of a name that is not registered are refused."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.registered("work", gs.coduck_config())
    db = syncdb.Db()
    row, _ = syncrun.active("work")
    db.keep_pair(row["store_key"], Cached("1-fold-accents", f"{REPO}#1", {"title": Base("Fold accents", "Fold accents")}, None))
    db.begin(1, "work", row["digest"], Step("create-github", "1-fold-accents", None, None, None, None, REPO, None), gh.LOGIN)
    before = (db.pairs(row["store_key"]), db.log("work"))
    asked = len(sync.github.requests())

    retired = sync.run(tmp_path, "gh", "sync", "retire", "work")
    again = sync.run(tmp_path, "gh", "sync", "retire", "work")
    unknown = sync.run(tmp_path, "gh", "sync", "retire", "wrok")

    assert sf.outcome(retired) == (0, "retired sync config work\n", "")
    assert sf.outcome(again) == (1, "", "coduck: the sync config work is retired already\n")
    assert sf.outcome(unknown) == (1, "", "coduck: there is no sync config wrok; coduck gh sync list lists them\n")
    after = syncdb.Db()
    assert (after.pairs(row["store_key"]), after.log("work")) == before and before[0] != [] and before[1] != []
    assert bool(registered()["work"]["retired"]) and kept_files() == ["work.toml"]
    with pytest.raises(common.Refused, match="the sync config work is retired, and no sync run is made for it any more"):
        syncrun.active("work")
    with pytest.raises(common.Refused, match="there is no sync config wrok"):
        syncrun.active("wrok")
    assert len(sync.github.requests()) == asked


# Rule 725: the commands that only read work while a sync run goes.


def test_list_and_show_work_while_the_lock_of_a_sync_run_is_held(sync, isolated, tmp_path):
    """While another process holds the lock that a sync run holds, and holds a transaction of the database open,
    list, also with an issue, and show print what they print without either, as text and as JSON."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.registered("work", gs.coduck_config())
    asked = (("list",), ("show", "work"), ("list", "-j"), ("show", "-j", "work"), ("list", "1-fold-accents"))
    free = [sync.run(tmp_path, "gh", "sync", *words) for words in asked]

    with syncdb.lock(False), syncdb.Db().transaction() as connection:
        connection.execute("INSERT INTO runs (config, started) VALUES (?, ?)", ("work", common.now()))
        held = [sync.run(tmp_path, "gh", "sync", *words) for words in asked]

    assert [sf.outcome(ran) for ran in held] == [sf.outcome(ran) for ran in free]
    assert [(ran.status, ran.err, ran.out != "") for ran in free] == [(0, "", True)] * len(asked)


def test_retire_and_new_are_refused_in_words_while_another_process_holds_a_write_of_the_database_open(sync, every_attribute, isolated, tmp_path, monkeypatch):
    """retire and new write the database, so they are no commands that only read: where another writer holds a
    transaction of it open for longer than the database waits, each is refused with exit 1 and its reason on standard
    error, and nothing is written; once that transaction ended each does what it was asked."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    sync.registered("work", gs.coduck_config())
    file = sync.written("work2", gs.coduck_config())
    monkeypatch.setattr(syncdb, "TIMEOUT", 0.2)
    said = "coduck: another process is writing the database of the GitHub sync, as a sync run does, and did not end its write within 0.2 seconds; nothing was written, so run this command again\n"

    with syncdb.Db().transaction() as connection:
        connection.execute("INSERT INTO runs (config, started) VALUES (?, ?)", ("work", common.now()))
        waiting = [every_attribute("gh", "sync", "retire", "work"), every_attribute("gh", "sync", "new", "-r", "work", "work2", file)]
        meanwhile = (registered(), kept_files())
    after = [every_attribute("gh", "sync", "new", "-r", "work", "work2", file), every_attribute("gh", "sync", "retire", "work2")]

    assert [sf.outcome(ran) for ran in waiting] == [(1, "", said), (1, "", said)]
    assert (sorted(meanwhile[0]), bool(meanwhile[0]["work"]["retired"]), meanwhile[1]) == (["work"], False, ["work.toml"])
    assert [(ran.status, ran.err) for ran in after] == [(0, ""), (0, "")]
    assert {name: bool(row["retired"]) for name, row in registered().items()} == {"work": True, "work2": True}


# Rule 726: every command ends with 0, 1 or 2.


def test_each_command_ends_with_0_1_or_2(sync, isolated, tmp_path):
    """Each of new, list, show and retire ends with 0 when it did what was asked, also list with an issue that no
    sync config has in a set, with 1 and its reason on standard error when it was refused, as list with an ISSUE that
    names no issue, and with 2 when it was not typed as a command."""
    gs.seeded(isolated)
    sync.github.repo(REPO)
    file = sync.written("work", gs.coduck_config())

    done = {
        "new": sync.run(tmp_path, "gh", "sync", "new", "work", file),
        "list": sync.run(tmp_path, "gh", "sync", "list"),
        "list ISSUE": sync.run(tmp_path, "gh", "sync", "list", "3-crash-on-paste"),
        "show": sync.run(tmp_path, "gh", "sync", "show", "work"),
        "retire": sync.run(tmp_path, "gh", "sync", "retire", "work"),
    }
    refused = {
        "new": sync.run(tmp_path, "gh", "sync", "new", "work", file),
        "list": sync.run(tmp_path, "gh", "sync", "list", "nowhere"),
        "show": sync.run(tmp_path, "gh", "sync", "show", "wrok"),
        "retire": sync.run(tmp_path, "gh", "sync", "retire", "work"),
    }
    misused = {
        "new": sync.run(tmp_path, "gh", "sync", "new", "work"),
        "list": sync.run(tmp_path, "gh", "sync", "list", "-x"),
        "show": sync.run(tmp_path, "gh", "sync", "show"),
        "retire": sync.run(tmp_path, "gh", "sync", "retire", "work", "more"),
    }

    assert {verb: (ran.status, ran.err) for verb, ran in done.items()} == dict.fromkeys(done, (0, ""))
    assert {verb: (ran.status, ran.out, ran.err.startswith("coduck: ")) for verb, ran in refused.items()} == dict.fromkeys(refused, (1, "", True))
    assert {verb: (ran.status, ran.out, ran.err.startswith("usage: coduck ")) for verb, ran in misused.items()} == dict.fromkeys(misused, (2, "", True))
