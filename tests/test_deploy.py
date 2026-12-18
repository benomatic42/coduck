"""The files under deploy/: the backup script, run as a timer runs it, the unit as the install guide shows it, and
rule 14's check applied to them with the exceptions the plan states. Also the package as it is installed, with the
pages of the documentation, and the checkout of the workflow of the tests, rule 577."""

import os
import plistlib
import shutil
import subprocess
import sys
import tarfile
import textwrap
import tomllib
from pathlib import Path

import pytest

import gitfixtures as g
import remotefixtures as rf
import statefixtures as sf
from hyphens import fenced, violations
from runfixtures import REAL_UV

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "deploy"
DOUBLE = "-" * 2


def executable(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


def run_script(*args: Path | str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["bash", str(DEPLOY / "backup.sh"), *map(str, args)], stdin=subprocess.DEVNULL, capture_output=True, text=True, cwd=cwd, timeout=60, check=False)


def backup(isolated, *args: Path | str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    """Runs the backup script on the folder of bundles with the isolated home's CoDuck in its place, as an install
    leaves it."""
    executable(isolated.home / ".local" / "bin" / "coduck", f'#!/bin/sh\nexec {sys.executable} -m coduck "$@"\n')
    return run_script(*args, cwd=cwd)


def failures(ran: subprocess.CompletedProcess[str]) -> list[str]:
    return [line for line in ran.stderr.splitlines() if line.startswith("FAILED")]


def bundle_of_the_store(folder: Path) -> Path:
    return folder / "state" / "state.bundle"


def test_backup_script_says_what_the_bundle_of_the_state_repository_holds(repo, coduck, note, isolated, tmp_path):
    coduck.ok(tmp_path, "issue", "new", "-p", "1", "-t", "Reported")
    folders = [tmp_path / f"bundles-{n}" for n in range(1, 5)]
    ran = [backup(isolated, folders[0])]
    coduck.ok(tmp_path, "issue", "comment", "1", note("Is this reported twice?"))
    ran.append(backup(isolated, folders[1]))
    coduck.ok(repo.worktree, "review", "new", note(g.DESCRIPTION))
    ran.append(backup(isolated, folders[2]))
    second = g.branch_worktree(repo, "second", {"extra.txt": "extra\n"}, "Add an unrelated file")
    coduck.ok(second, "review", "new", note("# Add an unrelated file\n"))
    coduck.ok(tmp_path, "project", "new", "-p", "1", "-t", "Planned")
    coduck.ok(tmp_path, "project", "comment", "1", note("Which issues does it take?"))
    ran.append(backup(isolated, folders[3]))

    assert [(r.returncode, r.stderr) for r in ran] == [(0, "")] * 4
    assert [r.stdout for r in ran] == [
        f"wrote main of the state repository to {bundle_of_the_store(folders[0])}\n",
        f"wrote main of the state repository and its 1 ref of comments to {bundle_of_the_store(folders[1])}\n",
        f"wrote main of the state repository, its 1 review and its 1 ref of comments to {bundle_of_the_store(folders[2])}\n",
        f"wrote main of the state repository, its 2 reviews and its 2 refs of comments to {bundle_of_the_store(folders[3])}\n",
    ]


def test_backup_script_reads_no_list_of_repos(repo, coduck, note, isolated, tmp_path):
    coduck.ok(repo.worktree, "review", "new", note(g.DESCRIPTION))
    isolated.repos_file.parent.mkdir(parents=True, exist_ok=True)
    isolated.repos_file.write_text(f"{repo.git_dir.resolve()}\n{tmp_path / 'gone' / '.git'}\n")
    # A list nobody may read stops any script that reads it.
    isolated.repos_file.chmod(0)
    bundles = tmp_path / "bundles"

    ran = backup(isolated, bundles)

    assert (ran.returncode, ran.stderr) == (0, "")
    assert ran.stdout == f"wrote main of the state repository and its 1 review to {bundle_of_the_store(bundles)}\n"
    assert sorted(path.relative_to(bundles).as_posix() for path in bundles.rglob("*")) == ["state", "state/actions.log", "state/clones.json", "state/remote", "state/state.bundle"]


def test_backup_script_reads_relative_paths_from_the_folder_it_starts_in(repo, coduck, note, isolated, tmp_path, monkeypatch):
    coduck.ok(repo.worktree, "review", "new", note(g.DESCRIPTION))
    start = tmp_path / "start here"
    start.mkdir()
    # A folder a plain cd would look up elsewhere, or take for an option.
    (tmp_path / "elsewhere" / "-bundles").mkdir(parents=True)
    monkeypatch.setenv("CDPATH", str(tmp_path / "elsewhere"))

    ran = backup(isolated, "-bundles", cwd=start)

    assert (ran.returncode, ran.stderr) == (0, "")
    assert ran.stdout == f"wrote main of the state repository and its 1 review to {bundle_of_the_store(start / '-bundles')}\n"
    assert list((tmp_path / "elsewhere" / "-bundles").iterdir()) == []


def test_backup_script_with_no_state_repository_has_nothing_to_do(isolated, tmp_path):
    isolated.repos_file.parent.mkdir(parents=True, exist_ok=True)
    isolated.repos_file.write_text(f"{tmp_path / 'somewhere' / '.git'}\n")

    ran = backup(isolated, tmp_path / "bundles")

    state = isolated.state / "coduck" / "state.git"
    assert (ran.returncode, ran.stdout, ran.stderr) == (0, f"nothing to back up: there is no state repository at {state}\n", "")
    assert not state.exists()


def test_backup_script_bundles_the_comments_refs_beside_main(coduck, note, isolated, tmp_path):
    coduck.ok(tmp_path, "product", "new", "-t", "CoDuck")
    coduck.ok(tmp_path, "issue", "new", "-p", "1", "-t", "Reported")
    coduck.ok(tmp_path, "project", "new", "-p", "1", "-t", "Planned")
    coduck.ok(tmp_path, "issue", "comment", "1", note("Is this reported twice?"))
    coduck.ok(tmp_path, "project", "comment", "1", note("Which issues does it take?"))
    state = isolated.state / "coduck" / "state.git"
    bundle = tmp_path / "bundles" / "state" / "state.bundle"

    ran = backup(isolated, tmp_path / "bundles")
    restored = g.init_bare(tmp_path / "restored.git")
    g.git(restored, "fetch", "-q", str(bundle), "refs/heads/main:refs/heads/main", "refs/coduck/comments/*:refs/coduck/comments/*")

    assert (ran.returncode, ran.stderr) == (0, "")
    assert sorted(g.bundle_heads(restored, bundle)) == ["refs/coduck/comments/issues/1-reported", "refs/coduck/comments/projects/1-planned", "refs/heads/main"]
    assert g.refs(restored) == g.refs(state)


def test_backup_script_says_a_state_repository_it_cannot_bundle_and_exits_1(coduck, isolated, tmp_path):
    # The state folder in a repo of its own, as in a home kept in git: that repo's main is no state repository.
    folder = isolated.state / "coduck"
    folder.mkdir(parents=True)
    g.git(folder, "init", "-q", "-b", "main")
    g.git(folder, "update-ref", "refs/heads/main", g.lone_commit(folder, "Keep the home in git"))
    state = folder / "state.git"
    state.mkdir()
    (state / "notes.txt").write_text("Mine.\n")
    bundles = tmp_path / "bundles"

    ran = backup(isolated, bundles)

    assert (ran.returncode, ran.stdout) == (1, "")
    assert failures(ran) == [f"FAILED bundle of the state repository {state}"]
    assert sorted(path.name for path in bundles.iterdir()) == ["state"]
    assert list((bundles / "state").iterdir()) == []


def test_backup_script_runs_the_coduck_of_the_home_and_fails_where_there_is_none(coduck, isolated, tmp_path):
    """Rules 405 and 412: the script asks coduck state folder where the state folder is and runs coduck state backup,
    by the command an install leaves in the home before one on the path, so that it finds the folder as every command
    does and the backup holds the write lock; where no coduck can be found it says it cannot find the folder and exits
    1."""
    coduck.ok(tmp_path, "product", "new", "-t", "CoDuck")
    ran_by = tmp_path / "ran-by-the-home"
    executable(isolated.home / ".local" / "bin" / "coduck", f'#!/bin/sh\necho "$@" >> {ran_by}\nexec {sys.executable} -m coduck "$@"\n')
    # A path with what the script needs but coduck: a folder of links to bash's own tools.
    tools = tmp_path / "tools"
    tools.mkdir()
    for tool in ("git", "grep", "mkdir", "cat", "dirname"):
        found = shutil.which(tool)
        assert found is not None, tool
        (tools / tool).symlink_to(found)

    ran = run_script(tmp_path / "bundles")
    (isolated.home / ".local" / "bin" / "coduck").unlink()
    bash = shutil.which("bash")
    assert bash is not None
    alone = subprocess.run([bash, str(DEPLOY / "backup.sh"), str(tmp_path / "alone")], stdin=subprocess.DEVNULL, capture_output=True, text=True, env=os.environ | {"PATH": str(tools)}, timeout=60, check=False)

    assert (ran.returncode, ran.stdout, ran.stderr) == (0, f"wrote main of the state repository to {bundle_of_the_store(tmp_path / 'bundles')}\n", "")
    assert ran_by.read_text() == f"state folder\nstate backup {tmp_path / 'bundles' / 'state'} default\n"
    assert (alone.returncode, alone.stdout) == (1, "")
    assert failures(alone) == ["FAILED to find the state folder"]
    assert not bundle_of_the_store(tmp_path / "alone").exists()


@pytest.mark.parametrize("args", [(), ("bundles", "archive.git")])
def test_backup_script_given_no_folder_or_more_says_its_usage(isolated, tmp_path, args):
    ran = run_script(*args, cwd=tmp_path)

    assert (ran.returncode, ran.stdout, ran.stderr) == (2, "", "usage: backup.sh FOLDER\n")
    assert not (tmp_path / "bundles").exists()


def test_install_guide_shows_the_unit_of_the_service_as_deploy_holds_it():
    lines = (DEPLOY / "install.md").read_text().splitlines()
    blocks: dict[int, list[str]] = {}
    for n, opened in fenced(lines).items():
        blocks.setdefault(opened, []).append(lines[n])
    shown = [textwrap.dedent("\n".join(block) + "\n") for block in blocks.values()]

    assert (DEPLOY / "coduck.service").read_text() in shown


def test_install_guide_shows_the_launch_agent_as_deploy_holds_it_and_names_what_it_runs():
    text = (DEPLOY / "install.md").read_text()
    blocks: dict[int, list[str]] = {}
    lines = text.splitlines()
    for n, opened in fenced(lines).items():
        blocks.setdefault(opened, []).append(lines[n])
    shown = [textwrap.dedent("\n".join(block) + "\n") for block in blocks.values()]
    held = (DEPLOY / "coduck.plist").read_text()

    agent = plistlib.loads(held.encode())

    assert held in shown
    assert agent["Label"] == "com.evertlammerts.coduck"
    program, *arguments = agent["ProgramArguments"]
    assert (program, arguments) == ("/Users/USER/.local/bin/coduck", ["server", "run"])
    assert agent["StandardOutPath"] == agent["StandardErrorPath"] == "/Users/USER/Library/Logs/coduck.log"
    assert agent["EnvironmentVariables"]["PATH"].split(":")[:2] == ["/Users/USER/.local/bin", "/opt/homebrew/bin"]
    assert (agent["RunAtLoad"], agent["KeepAlive"], agent["ThrottleInterval"]) == (True, {"SuccessfulExit": False}, 5)
    for said in (
        "~/Library/LaunchAgents/com.evertlammerts.coduck.plist",
        "~/Library/Logs/coduck.log",
        "launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.evertlammerts.coduck.plist",
        "launchctl bootout gui/$(id -u)/com.evertlammerts.coduck",
        "launchctl print gui/$(id -u)/com.evertlammerts.coduck",
    ):
        assert said in text


def test_the_unit_and_the_launch_agent_both_tell_the_user_to_write_their_own_path():
    unit = (DEPLOY / "coduck.service").read_text()
    marks = (DEPLOY / MARKS_UNIT).read_text()
    guide = (DEPLOY / "install.md").read_text()

    assert "Write your own PATH here" in unit and "Write your own PATH here" in marks
    assert "where uv lives" not in unit and "where uv lives" not in marks and "where uv lives" not in guide
    assert "write your own PATH in the one line that holds a path" in " ".join(guide.split())


MARKS_UNIT = "coduck-herdr-marks.service"


def unit_settings(text: str) -> dict[str, list[tuple[str, str]]]:
    """The settings of a unit of systemd by its sections, each key with its value in their order, comments left out."""
    found: dict[str, list[tuple[str, str]]] = {}
    section = None
    for line in text.splitlines():
        if line.startswith("[") and line.endswith("]"):
            section = found.setdefault(line[1:-1], [])
        elif line.strip() and not line.startswith("#") and section is not None:
            key, _, value = line.partition("=")
            section.append((key, value))
    return found


def test_install_guide_shows_the_unit_of_the_marks_as_deploy_holds_it():
    """Rule 545: the section on the marks in herdr shows the unit as deploy holds it, its install as for the server's
    unit, and an example of herdr's sidebar that names the tokens of both slots and of the thread a session discusses."""
    lines = (DEPLOY / "install.md").read_text().splitlines()
    blocks: dict[int, list[str]] = {}
    for n, opened in fenced(lines).items():
        blocks.setdefault(opened, []).append(lines[n])
    shown = [textwrap.dedent("\n".join(block) + "\n") for block in blocks.values()]
    titled = [n for n, line in enumerate(lines) if line == "## The marks in herdr"]
    assert len(titled) == 1, "the guide has one section on the marks in herdr"
    end = next((n for n in range(titled[0] + 1, len(lines)) if lines[n].startswith("## ")), len(lines))
    section = "\n".join(lines[titled[0] : end])

    assert (DEPLOY / MARKS_UNIT).read_text() in shown
    assert f"~/.config/systemd/user/{MARKS_UNIT}" in section
    assert all(f"systemctl {'-' * 2}user {verb} {MARKS_UNIT}" in section for verb in ("enable", "start"))
    assert [block for opened, block in blocks.items() if titled[0] < opened < end and all(token in "\n".join(block) for token in ("$rv", "$rq", "$of"))] != []


def test_the_unit_of_the_marks_runs_the_installed_command():
    """Rule 545: the unit starts the installed command's marks watch after the server's unit, as a user service that
    restarts on failure as the server's does, and no exit status of a program between systemd and the command counts as
    success."""
    settings = unit_settings((DEPLOY / MARKS_UNIT).read_text())
    service = dict(settings["Service"])
    helped = subprocess.run([sys.executable, "-m", "coduck", "herdr", "marks", "watch", "-h"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=False)

    assert settings["Unit"][1:] == [("After", "coduck.service")] and settings["Unit"][0][0] == "Description"
    assert service["ExecStart"] == "%h/.local/bin/coduck herdr marks watch"
    assert service["Environment"].startswith("PATH=%h/.local/bin:")
    assert (service["Restart"], service["RestartSec"]) == ("on-failure", "5")
    assert "SuccessExitStatus" not in service
    assert settings["Install"] == [("WantedBy", "default.target")]
    assert (helped.returncode, helped.stdout.split("\n", 1)[0].startswith("usage: coduck herdr marks watch")) == (0, True), helped.stderr


RESTORING = "## Restoring the state repository from"


def restore_recipes() -> dict[str, str]:
    """The commands of the first fenced block of each section of the install guide that restores the state
    repository, by the word that stands in it for its source: BUNDLE for a bundle of the backup, REMOTE for the
    remote."""
    lines = (DEPLOY / "install.md").read_text().splitlines()
    inside = fenced(lines)
    blocks: dict[str, tuple[int, list[str]]] = {}
    section = None
    for n, line in enumerate(lines):
        if line.startswith("## "):
            section = line if line.startswith(RESTORING) else None
        elif section is not None and n in inside:
            opened, kept = blocks.setdefault(section, (inside[n], []))
            if inside[n] == opened:
                kept.append(line)
    found = {}
    for _, kept in blocks.values():
        text = "\n".join(kept) + "\n"
        found["BUNDLE" if "BUNDLE" in text else "REMOTE"] = text
    return found


def restored(isolated, tmp_path, word: str, source: Path) -> subprocess.CompletedProcess[str]:
    """Runs the recipe of the source as a person pastes it into a shell, which runs every line whether the one before
    failed or not, with this checkout's command as coduck and the state folder under the test's home."""
    executable(tmp_path / "recipe-bin" / "coduck", f'#!/bin/sh\nexec {sys.executable} -m coduck "$@"\n')
    env = {key: value for key, value in os.environ.items() if key != "XDG_STATE_HOME"}
    env |= {"HOME": str(isolated.home), "PATH": f"{tmp_path / 'recipe-bin'}:{os.environ['PATH']}", "GIT_ALLOW_PROTOCOL": "file"}
    script = restore_recipes()[word].replace(word, str(source))
    return subprocess.run(["bash", "-c", script], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)


def restore_source(isolated, coduck, note, tmp_path, word: str) -> tuple[dict[str, str], Path]:
    """A state repository with a comment, and its bundle or a remote that holds it: the refs a restore brings back,
    and the source."""
    store = rf.seeded(isolated)
    coduck.ok(tmp_path, "issue", "comment", rf.ISSUE, note("Restored with main."))
    refs = rf.pushable(store)
    if word == "BUNDLE":
        source = tmp_path / "backup" / "state.bundle"
        source.parent.mkdir()
        g.git(store, "bundle", "create", "-q", str(source), *refs)
    else:
        source = rf.bare(tmp_path)
        g.git(store, "push", "-q", str(source), *(f"{ref}:{ref}" for ref in refs))
    return refs, source


@pytest.mark.parametrize("word", ["BUNDLE", "REMOTE"])
def test_the_restore_of_the_state_repository_brings_back_main_and_the_comments(word, coduck, note, isolated, tmp_path):
    refs, source = restore_source(isolated, coduck, note, tmp_path, word)
    target = isolated.home / ".local" / "state" / "coduck" / "state.git"

    ran = restored(isolated, tmp_path, word, source)

    assert ran.returncode == 0, ran.stderr
    assert rf.pushable(target) == refs
    if word == "REMOTE":
        assert rf.config_of(target)[rf.KEY] == str(source)


@pytest.mark.parametrize("word", ["BUNDLE", "REMOTE"])
def test_a_restore_replaces_no_newer_comment_without_saying_so(word, coduck, note, isolated, tmp_path):
    refs, source = restore_source(isolated, coduck, note, tmp_path, word)
    target = g.init_bare(isolated.home / ".local" / "state" / "coduck" / "state.git")
    g.git(target, "fetch", "-q", str(sf.state_path(isolated)), *(f"+{ref}:{ref}" for ref in refs))
    older = refs[rf.ISSUE_REF]
    tree = g.git(target, "rev-parse", f"{older}^{{tree}}").strip()
    newer = sf.make_commit(target, tree, [older], "comment written after the backup\n", sf.HAND, sf.T2)
    g.git(target, "update-ref", rf.ISSUE_REF, newer, older)

    ran = restored(isolated, tmp_path, word, source)
    kept = [path for path in (target, target.parent / "before-restore" / "state.git") if path.is_dir() and g.rev_parse(path, rf.ISSUE_REF) == newer]

    assert kept or ran.returncode != 0, ran.stdout + ran.stderr


def test_deploy_files_keep_double_hyphens_to_the_stated_exceptions():
    files = sorted(path for path in DEPLOY.rglob("*") if path.is_file())
    assert {path.name for path in files} >= {"coduck.service", "coduck.plist", "install.md", "backup.sh"}

    assert [hit for path in files for hit in violations(path)] == []


def test_the_installed_command_prints_the_skill_and_the_pages(tmp_path):
    """Rules 520 and 522 with the pages kept in docs/: the package's links to the pages are followed into the sdist,
    and from it into the wheel, so that the installed package holds each page byte for byte and no picture, and its
    coduck docs PAGE prints each page."""
    uv = shutil.which("uv")
    assert uv, "the check builds and installs the package with uv"
    # The package is built from a copy whose version no constant in the source can hold, so that the version the
    # installed command prints can only come from the package's metadata.
    source = tmp_path / "source"
    shutil.copytree(ROOT / "src", source / "src", symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
    # The links of the package point into docs/, which the copy holds beside src/ as the repository does, with a
    # picture that nothing may ship.
    shutil.copytree(ROOT / "docs", source / "docs")
    (source / "docs" / "pictures").mkdir(exist_ok=True)
    (source / "docs" / "pictures" / "board.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    pages = sorted(page.name for page in (ROOT / "docs").glob("*.md"))
    for named_by_the_metadata in ("LICENSE", "README.md"):
        shutil.copy(ROOT / named_by_the_metadata, source / named_by_the_metadata)
    pyproject = (ROOT / "pyproject.toml").read_text()
    released, unreleased = tomllib.loads(pyproject)["project"]["version"], "99.98.97"
    (source / "pyproject.toml").write_text(pyproject.replace(f'version = "{released}"', f'version = "{unreleased}"', 1))
    assert tomllib.loads((source / "pyproject.toml").read_text())["project"]["version"] == unreleased
    # A source tree on the import path would stand in for the installed package.
    env = {name: value for name, value in os.environ.items() if name != "PYTHONPATH"} | (REAL_UV or {})
    # Without an option of what to build, uv builds the sdist and then the wheel from the sdist, as an install from
    # the sdist does.
    built = subprocess.run([uv, "build", "-q", f"{DOUBLE}offline", "-o", str(tmp_path / "dist"), str(source)], env=env, capture_output=True, text=True, timeout=60, check=False)
    assert built.returncode == 0, built.stderr
    (wheel,) = (tmp_path / "dist").glob("*.whl")
    (sdist,) = (tmp_path / "dist").glob("*.tar.gz")
    in_the_sdist: dict[str, bytes | None] = {}
    with tarfile.open(sdist) as archive:
        for member in archive.getmembers():
            name = member.name.partition("/")[2]
            if name.startswith("src/coduck/docs/"):
                held = archive.extractfile(member) if member.isfile() else None
                in_the_sdist[name] = None if held is None else held.read()
    isolated_run = [uv, "run", "-q", f"{DOUBLE}offline", f"{DOUBLE}no-project", f"{DOUBLE}isolated", f"{DOUBLE}python", sys.executable, f"{DOUBLE}with", str(wheel)]

    located = subprocess.run([*isolated_run, "python", "-c", "import coduck; print(coduck.__file__)"], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=False)
    printed = subprocess.run([*isolated_run, "coduck", "skill"], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False)
    versioned = subprocess.run([*isolated_run, "coduck", "version"], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=False)
    paged = {page: subprocess.run([*isolated_run, "coduck", "docs", page.removesuffix(".md")], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False) for page in pages}

    assert located.returncode == 0, located.stderr
    assert not Path(located.stdout.strip()).resolve().is_relative_to(ROOT)
    assert printed.returncode == 0, printed.stderr.decode()
    assert printed.stdout == (ROOT / "src" / "coduck" / "SKILL.md").read_bytes()
    assert versioned.returncode == 0, versioned.stderr
    assert versioned.stdout == f"coduck {unreleased}\n"
    shipped, source_schemas = Path(located.stdout.strip()).parent / "schema", ROOT / "src" / "coduck" / "schema"
    schemas = sorted(p.relative_to(source_schemas) for p in source_schemas.rglob("*.schema.json"))
    assert schemas, "the source holds the schemas of every format"
    assert sorted(p.relative_to(shipped) for p in shipped.rglob("*.schema.json")) == schemas
    assert [(shipped / p).read_bytes() for p in schemas] == [(source_schemas / p).read_bytes() for p in schemas]
    # The driver of Python runs is started as a file of the installed package, never imported.
    assert (shipped.parent / "driver.py").read_bytes() == (ROOT / "src" / "coduck" / "driver.py").read_bytes()
    assert (shipped.parent / "CHANGELOG.md").read_bytes() == (ROOT / "src" / "coduck" / "CHANGELOG.md").read_bytes()
    # Each vendored library ships with its licence beside it, and the package's metadata carries them with its own.
    vendored = ["highlight.js.LICENSE", "markdown-it.LICENSE", "mermaid.LICENSE"]
    assert sorted(p.name for p in (shipped.parent / "page" / "vendor").glob("*.LICENSE")) == vendored
    (info,) = shipped.parent.parent.glob("coduck-*.dist-info")
    assert (info / "licenses" / "LICENSE").read_bytes() == (ROOT / "LICENSE").read_bytes()
    assert sorted(p.name for p in (info / "licenses").rglob("*.LICENSE")) == vendored
    assert "License-Expression: MIT\n" in (info / "METADATA").read_text()
    # The pages pass through the sdist as files and reach the wheel, without the pictures.
    assert "index.md" in pages
    assert in_the_sdist == {f"src/coduck/docs/{page}": (ROOT / "docs" / page).read_bytes() for page in pages}
    installed = shipped.parent / "docs"
    assert (sorted(p.relative_to(installed).as_posix() for p in installed.rglob("*")) if installed.is_dir() else None) == pages
    assert [page for page in pages if (installed / page).read_bytes() != (ROOT / "docs" / page).read_bytes()] == []
    assert {page: (ran.returncode, ran.stdout) for page, ran in paged.items()} == {page: (0, (ROOT / "docs" / page).read_bytes()) for page in pages}


def test_the_package_names_macos_among_its_systems():
    classifiers = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["classifiers"]

    assert {"Operating System :: MacOS", "Operating System :: POSIX :: Linux"} <= set(classifiers)


def step_settings(lines: list[str], at: int) -> dict[str, str]:
    """The settings under `with:` of the step of a workflow whose line is at, as text, comments left out."""
    depth = len(lines[at]) - len(lines[at].lstrip(" -"))
    found: dict[str, str] = {}
    for line in lines[at + 1 :]:
        if line.strip() and len(line) - len(line.lstrip(" -")) <= depth and line.lstrip().startswith("-"):
            break
        key, colon, value = line.split("#", 1)[0].strip().partition(":")
        if colon and value.strip():
            found[key] = value.strip()
    return found


def test_the_test_workflow_checks_out_the_whole_history_and_its_tags_on_both_platforms():
    """Rule 577: the tests of the upgrade install every released version from its tag, so the one job of the tests,
    which runs on Linux and on macOS, checks the repository out with its whole history and its tags."""
    lines = (ROOT / ".github" / "workflows" / "tests.yml").read_text().splitlines()
    checkouts = [n for n, line in enumerate(lines) if line.lstrip(" -").startswith("uses: actions/checkout@")]

    assert len(checkouts) == 1
    assert {key: step_settings(lines, checkouts[0]).get(key) for key in ("fetch-depth", "fetch-tags")} == {"fetch-depth": "0", "fetch-tags": "true"}
    assert [line.strip() for line in lines if line.strip().startswith(("os:", "runs-on:"))] == ["os: [ubuntu-latest, macos-latest]", "runs-on: ${{ matrix.os }}"]


def test_the_test_workflow_installs_a_python_that_uv_manages_before_the_project():
    """The tests of the upgrade run uv offline with a PATH of their own, which ends in /usr/bin and /bin, so the Python
    they install with is there or one that uv manages: the workflow fetches one before uv makes the project's
    environment, which then takes it too."""
    lines = (ROOT / ".github" / "workflows" / "tests.yml").read_text().splitlines()
    runs = [line.split("run:", 1)[1].strip() for line in lines if line.strip().startswith("run:")]

    assert 'UV_PYTHON: "3.12"' in [line.strip() for line in lines]
    assert runs[:2] == ['uv python install "$UV_PYTHON"', "uv sync"]
