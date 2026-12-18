"""Rules 560 to 573, 576 and 578: coduck upgrade brings a machine to T, the version of the command that runs it, from
every version from 1.6.0 on. The candidate's driver, run by uvx from the session's wheel, stops the service it finds
by its file, backs the state repository up, installs T, migrates, starts the service and confirms that the server
answers as T, and writes the skill where coduck.skillpath says, one line per step; the installed command hands over to
the driver of the version asked for. Each test runs in a machine of its own (tests/upgradefixtures.py), whose
service manager, uv and uvx are stand-ins that note every call, and whose older versions are installed from their tags
of the repository the tests run in."""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

import gitfixtures as g
import logfixtures as lf
import repositoryfixtures as rp
import statefixtures as sf
import upgradefixtures as uf
from conftest import CLIUSER, VERSION, WEBUSER, Server, git_config
from upgradefixtures import FROM, ISOLATED_RUN, USER, Call, Candidate, Machine

ROOT = Path(__file__).resolve().parents[2]
DOUBLE = "-" * 2
RELEASED = uf.released()
TREE = uf.tree_version()
# The newest version released before the tree's, the start of the tests that need one older version.
OLDER = next((version for version in reversed(RELEASED) if uf.number(version) < uf.number(TREE)), None)
# Rule 578: the version between of the path with a stop on the way, reached from 1.6.0 by the steps by hand.
BETWEEN = "1.7.0"
# Rule 578: the fields of a -j output that an upgrade from a version changes, each with the changelog's sentence that
# says so, keyed by the read, the words of its command before the name of its thing, and the path of the field, a
# star standing for every item of a list. Rule 600: 1.8.0 keeps comments in format 3, so its migration adds a commit
# to each ref of comments, which is their version from then on, and the view of comments has the fields of format 3.
MIGRATED = "The migration adds one commit to each ref of comments, so the `version` that `coduck issue comments` and `coduck project comments` print is another one after the upgrade, and with `-j` the `digest` of the comments too."
FIELDS_OF_3 = "With `-j`, and in what `GET /api/issues/NAME/comments` answers, every message has `id`, `number`, its place among the messages of its thread, `comment`, the address of its comment on the twin or null, and `versions`, its earlier texts; a thread has `mirrored`, and the view `twinned`."
CHANGED: dict[tuple[str, str], str] = {
    (read, path): sentence
    for read in ("issue comments -j", "project comments -j")
    for path, sentence in (
        ("version", MIGRATED),
        ("digest", MIGRATED),
        ("twinned", FIELDS_OF_3),
        ("threads.*.mirrored", FIELDS_OF_3),
        ("threads.*.events.*.id", FIELDS_OF_3),
        ("threads.*.events.*.number", FIELDS_OF_3),
        ("threads.*.events.*.comment", FIELDS_OF_3),
        ("threads.*.events.*.versions", FIELDS_OF_3),
    )
}
SET_ONE = f"git config {DOUBLE}global {DOUBLE}add coduck.skillpath FILE"
EQUAL_NAMES = git_config({CLIUSER: "Eva", WEBUSER: "eva"})
# The product of the state repository of a scene, the first one made.
PRODUCT = "1-lantern"


@pytest.fixture(scope="session")
def candidate(tmp_path_factory: pytest.TempPathFactory, worker_id: str) -> Candidate:
    return uf.session_candidate(tmp_path_factory, worker_id)


@pytest.fixture
def machine(tmp_path: Path, isolated, monkeypatch: pytest.MonkeyPatch) -> Iterator[Machine]:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    made = Machine(tmp_path, isolated.home, isolated.state)
    yield made
    made.end()


def older() -> str:
    assert RELEASED, uf.FETCH_TAGS
    assert OLDER is not None, f"no version from 1.6.0 on was released before {TREE}"
    return OLDER


def scene(machine: Machine, version: str, service: str | None = "unit", running: bool = True) -> None:
    """The version installed from its tag, the service's file written and its server running where asked, and a
    state repository that holds one product."""
    machine.install_tag(version)
    if service == "unit":
        machine.write_unit()
    elif service == "plist":
        machine.write_plist()
    made = machine.installed("product", "new", "-o", uf.ORIGIN, "-t", "Lantern")
    assert made.status == 0, made.err
    if running and service is not None:
        machine.start_service()


def systemd(verb: str, unit: str = uf.UNIT) -> Call:
    return Call("systemctl", [USER, verb, unit])


def service_calls(machine: Machine) -> list[Call]:
    """The calls of the service managers that change anything, their answers on whether the service runs left out."""
    return [call for call in machine.calls("systemctl", "launchctl") if not {"is-active", "print"} & set(call.args[:2])]


def installs(machine: Machine) -> list[Call]:
    return [call for call in machine.calls("uv") if call.args[:2] == ["tool", "install"]]


def changes(machine: Machine) -> list[Call]:
    """The calls of the stand-ins that change anything: of the service managers, an install, and a hand-over to
    uvx; the reads of uv's folders are none."""
    return service_calls(machine) + installs(machine) + machine.calls("uvx")


def migration_lines(machine: Machine) -> list[str]:
    """What the installed command's migration prints for the state as it is, run from a new empty folder."""
    folder = machine.root / f"migration-{time.monotonic_ns()}"
    folder.mkdir()
    ran = machine.installed("state", "migrate", cwd=folder)
    assert ran.status == 0, ran.err
    return uf.lines(ran.out)


def without(value: object, path: list[str]) -> object:
    """A value of JSON without the field the path leads to, a star standing for every item of a list."""
    if path[0] == "*":
        return [without(item, path[1:]) for item in value] if isinstance(value, list) else value
    if not isinstance(value, dict):
        return value
    return {key: without(item, path[1:]) if key == path[0] else item for key, item in value.items() if key != path[0] or len(path) > 1}


def comparable(read: str, output: object) -> object:
    """The output of a read without the fields CHANGED names for it."""
    for named, path in CHANGED:
        if read == named or read.startswith(f"{named} "):
            output = without(output, path.split("."))
    return output


def assert_kept(machine: Machine, fixed: uf.Fixed, before: uf.Kept) -> None:
    after = uf.kept(machine, fixed)
    assert {read: comparable(read, output) for read, output in after.outputs.items()} == {read: comparable(read, output) for read, output in before.outputs.items()}
    assert after.pins == before.pins


def skill_file(machine: Machine, name: str = "SKILL.md") -> Path:
    return machine.home / "agents" / "coduck" / name


# Rule 578.


@pytest.mark.parametrize("version", RELEASED or [None], ids=RELEASED or ["no tag v1.6.0"])
def test_the_candidate_upgrades_each_released_version_to_itself_and_keeps_what_it_held(machine, candidate, version):
    """Rules 560 and 578: each version from 1.6.0 on, installed from its tag, writes the fixed set with its server
    running as the service; the candidate's driver brings the machine to T, after which the installed command prints
    T, the server answers as T, and every read prints what it printed before, but for the fields CHANGED names, each
    with its sentence in the changelog."""
    assert version is not None, uf.FETCH_TAGS
    changelog = (ROOT / "src" / "coduck" / "CHANGELOG.md").read_text()
    assert [sentence for sentence in CHANGED.values() if sentence not in " ".join(changelog.split())] == []
    machine.install_tag(version)
    machine.write_unit()
    machine.start_service()
    fixed = uf.write_fixed_set(machine)
    before = uf.kept(machine, fixed)

    upgraded = uf.upgrade(machine, candidate)

    assert upgraded.status == 0, upgraded.out + upgraded.err
    assert machine.installed_version() == f"coduck {candidate.version}\n"
    assert machine.release() == candidate.version
    assert_kept(machine, fixed, before)


def test_the_candidate_upgrades_a_state_no_server_touched_and_keeps_what_it_held(machine, candidate):
    """Rule 578: the state written by an older version's commands alone, its service never started, is brought to T
    as one a server ran on is."""
    machine.install_tag(older())
    machine.write_unit()
    fixed = uf.write_fixed_set(machine, pin=False)
    before = uf.kept(machine, fixed)

    upgraded = uf.upgrade(machine, candidate)

    assert upgraded.status == 0, upgraded.out + upgraded.err
    assert machine.installed_version() == f"coduck {candidate.version}\n"
    assert machine.release() == candidate.version
    assert_kept(machine, fixed, before)


def test_the_candidate_upgrades_over_a_version_between_reached_by_the_steps_by_hand(machine, candidate):
    """Rule 578: 1.6.0 writes the state with its server running; the steps by hand of deploy/install.md bring it to
    1.7.0 without starting a server, the service stopped, the new version installed from its tag and migrated from an
    empty folder; then the candidate brings it to T, and every read prints what 1.6.0 printed."""
    assert "1.6.0" in RELEASED, uf.FETCH_TAGS
    assert uf.number(BETWEEN) < uf.number(candidate.version), f"the version between, {BETWEEN}, is not older than {candidate.version}"
    machine.install_tag("1.6.0")
    machine.write_unit()
    machine.start_service()
    fixed = uf.write_fixed_set(machine)
    before = uf.kept(machine, fixed)
    machine.stop_service()
    machine.install_tag(BETWEEN)
    migration_lines(machine)
    assert machine.installed_version() == f"coduck {BETWEEN}\n"

    upgraded = uf.upgrade(machine, candidate)

    assert upgraded.status == 0, upgraded.out + upgraded.err
    assert machine.installed_version() == f"coduck {candidate.version}\n"
    assert machine.release() == candidate.version
    assert_kept(machine, fixed, before)


# Rule 561: the two roles.


def tags_repo(machine: Machine, *tags: str) -> str:
    """A repository of the machine's own with the tags given, half of them annotated, and the URL git ls-remote reads
    it by."""
    repo = machine.root / "tagged"
    g.git(machine.root, "init", "-q", "-b", "main", str(repo))
    (repo / "lamp.txt").write_text("lit\n")
    g.git(repo, "add", "lamp.txt")
    g.git(repo, "commit", "-q", "-m", "Light the lamp")
    for n, tag in enumerate(tags):
        g.git(repo, "tag", *(("-a", "-m", f"lantern {tag}") if n % 2 else ()), tag)
    return f"file://{repo}"


def from_git(url: str, version: str) -> dict:
    return {"url": url, "vcs_info": {"vcs": "git", "commit_id": "0123456789abcdef0123456789abcdef01234567", "requested_revision": f"v{version}"}}


def parsed_upgrade(words: list[str]) -> tuple[str | None, str | None]:
    """The port and the version of the words after upgrade, as coduck upgrade [-p PORT] [VERSION] reads them."""
    port = version = None
    rest = list(words)
    while rest:
        word = rest.pop(0)
        if word == "-p" and rest:
            port = rest.pop(0)
        elif version is None and not word.startswith("-"):
            version = word
        else:
            pytest.fail(f"the words after upgrade are no call of coduck upgrade [-p PORT] [VERSION]: {words}")
    return port, version


def newer_than(version: str, minor: int = 0) -> str:
    return f"{uf.number(version)[0] + 1}.{minor}.0"


def handed(machine: Machine, candidate: Candidate, origin: str, asked: str | None) -> tuple[uf.Result, list[Call], str | None]:
    """T installed from the origin given, the stand-in uvx first on the PATH, and the installed command's upgrade
    asked for the version given, or for none; answers the result, the calls of uvx, and the version a git source's
    highest tag names."""
    machine.install_wheel(candidate.wheel)
    highest = None
    if origin == "index":
        machine.came_from(None)
    elif origin == "git":
        highest = newer_than(candidate.version, 10)
        url = tags_repo(machine, "v1.6.0", f"v{newer_than(candidate.version, 9)}", f"v{highest}", f"v{newer_than(candidate.version, 11)[:-2]}", f"v{newer_than(candidate.version, 12)}-rc1", f"release-{newer_than(candidate.version, 99)}")
        machine.came_from(from_git(url, candidate.version))
    machine.stand_in_uvx(7)
    machine.forget_calls()
    ran = uf.upgrade_installed(machine, "-p", machine.port, *(() if asked is None else (asked,)))
    return ran, machine.calls("uvx"), highest


HANDOVERS = ["index with a version", "index without a version", "git with a version", "git without a version"]


@pytest.mark.parametrize("case", HANDOVERS)
def test_the_installed_command_hands_over_to_the_driver_of_the_version_asked_for(machine, candidate, case):
    """Rule 561: the installed command runs uvx isolated, so that its child is a driver whatever is installed, with
    the source it came from and the version it resolved, its own options passed on, ends with that command's status
    and does nothing else: from an index coduck==VERSION, or coduck@latest without a version, so that uv decides;
    from git the tag vVERSION of its URL, or without a version the highest tag of three numbers that git ls-remote
    lists, compared as numbers."""
    origin, _, rest = case.partition(" ")
    asked = newer_than(candidate.version) if rest == "with a version" else None
    url = None

    ran, uvx, highest = handed(machine, candidate, origin, asked)
    if origin == "git":
        url = json.loads((machine.dist_info() / "direct_url.json").read_text())["url"]

    assert ran.status == 7, ran.out + ran.err
    assert len(uvx) == 1, uvx
    words = uvx[0].args
    if origin == "index" and asked is None:
        assert words[:3] == [ISOLATED_RUN, "coduck@latest", "upgrade"]
        assert parsed_upgrade(words[3:]) == (str(machine.port), None)
    else:
        version = asked or highest
        source = f"coduck=={version}" if origin == "index" else f"git+{url}@v{version}"
        assert words[:5] == [ISOLATED_RUN, FROM, source, "coduck", "upgrade"]
        assert parsed_upgrade(words[5:]) == (str(machine.port), version)
    assert (service_calls(machine), installs(machine)) == ([], [])
    assert machine.installed_version() == f"coduck {candidate.version}\n"


@pytest.mark.parametrize("origin", ["a wheel file", "a folder"])
def test_the_installed_command_from_a_file_asked_for_a_newer_version_is_refused_with_the_line_to_type(machine, candidate, origin):
    """Rule 561: an installed command that came from a wheel file or a folder hands a newer version over to nobody:
    it is refused with words that say it was installed from a file and that the newer one is run with uvx from FILE
    running coduck upgrade."""
    machine.install_wheel(candidate.wheel)
    if origin == "a folder":
        machine.came_from({"url": f"file://{machine.root / 'lantern-source'}", "dir_info": {}})
    machine.stand_in_uvx(7)
    machine.forget_calls()

    ran = uf.upgrade_installed(machine, "-p", machine.port, newer_than(candidate.version))

    assert ran.status == 1
    said = uf.refusal(ran)
    assert f"uvx {FROM} " in said and " coduck upgrade" in said, said
    assert changes(machine) == []


def test_the_installed_command_refuses_a_version_older_than_itself(machine, candidate):
    """Rule 561: CoDuck does not go back; the words name both versions and the page upgrading."""
    machine.install_wheel(candidate.wheel)
    machine.came_from(None)
    machine.stand_in_uvx(7)
    machine.forget_calls()

    ran = uf.upgrade_installed(machine, "-p", machine.port, "1.6.0")

    assert ran.status == 1
    said = uf.refusal(ran)
    assert (candidate.version in said, "1.6.0" in said, "upgrading" in said) == (True, True, True), said
    assert changes(machine) == []


OWN = ["typed in an index install", "the highest tag of its git source", "a git source whose highest tag is older", "no version in a wheel file install"]


@pytest.mark.parametrize("origin", OWN)
def test_the_installed_command_asked_for_its_own_version_does_the_steps_itself(machine, candidate, origin):
    """Rules 561 and 572: coduck upgrade T typed in T, a git source whose highest tag is T or older, as for an install
    from a commit past the newest tag, and coduck upgrade with no version in a command installed from a wheel file,
    which names no newer version, hand over to nobody and do the driver's steps without the install: here the skill,
    which is not current; the last line, I being T, is coduck is now T alone."""
    machine.install_wheel(candidate.wheel)
    asked: tuple[str, ...] = ()
    if origin == OWN[0]:
        machine.came_from(None)
        asked = (candidate.version,)
    elif origin == OWN[1]:
        machine.came_from(from_git(tags_repo(machine, "v1.6.0", f"v{candidate.version}", "v1.6.1"), candidate.version))
    elif origin == OWN[2]:
        machine.came_from(from_git(tags_repo(machine, "v1.6.0", "v1.6.1"), candidate.version))
    machine.write_unit()
    assert machine.installed("product", "new", "-t", "Lantern").status == 0
    machine.start_service()
    skill = skill_file(machine)
    skill.parent.mkdir(parents=True)
    skill.write_text("The skill of a version before.\n")
    machine.skill_setting(str(skill))
    machine.stand_in_uvx(7)
    machine.forget_calls()

    ran = uf.upgrade_installed(machine, "-p", machine.port, *asked)

    assert ran.status == 0, ran.out + ran.err
    assert machine.calls("uvx") == []
    assert installs(machine) == []
    assert skill.read_bytes() == candidate.skill
    assert f"wrote the skill to {skill}" in uf.lines(ran.out)
    assert uf.lines(ran.out)[-1] == f"coduck is now {candidate.version}"
    assert machine.release() == candidate.version


def test_the_installed_command_with_no_uvx_on_the_path_is_refused_in_words(machine, candidate):
    """Rule 561: an installed command that must hand over and finds no uvx on the PATH is refused, in words that
    name uvx, with nothing changed."""
    machine.install_wheel(candidate.wheel)
    machine.came_from(None)
    machine.write_unit()
    before = uf.snapshot(machine)

    ran = machine.run(machine.coduck, "upgrade", newer_than(candidate.version), env={"PATH": machine.without_uvx()})

    assert ran.status == 1
    assert "uvx" in uf.refusal(ran)
    assert changes(machine) == []
    assert uf.snapshot(machine) == before


def test_the_driver_refuses_a_version_other_than_its_own_with_exit_2(machine, candidate):
    """Rule 561: the driver given VERSION takes only T; another is refused with exit 2 and words that name both."""
    scene(machine, older())
    before = uf.snapshot(machine)
    other = newer_than(candidate.version)

    ran = uf.upgrade(machine, candidate, other)

    assert ran.status == 2
    assert (ran.out, other in ran.err, candidate.version in ran.err) == ("", True, True), ran.err
    assert service_calls(machine) == []
    assert uf.snapshot(machine) == before


@pytest.mark.parametrize("word", ["1.7", "v1.7.1", "1.7.1.0", "latest", "1.7.x", "1.7.1rc1"])
def test_a_version_that_is_not_three_numbers_is_refused_with_exit_2(machine, candidate, word):
    """Rule 561: VERSION is three numbers joined by dots, for the driver and the installed command alike; anything
    else is refused with exit 2 before anything runs, where a version of three numbers older than the installed
    command is refused with exit 1."""
    machine.install_wheel(candidate.wheel)
    machine.came_from(None)
    machine.stand_in_uvx(7)
    machine.forget_calls()

    by_the_driver = uf.upgrade(machine, candidate, "-p", machine.port, word, again=True)
    by_the_installed = uf.upgrade_installed(machine, "-p", machine.port, word)
    older_one = uf.upgrade_installed(machine, "-p", machine.port, "1.6.0")

    assert [(ran.status, ran.out) for ran in (by_the_driver, by_the_installed)] == [(2, "")] * 2, (by_the_driver.err, by_the_installed.err)
    assert older_one.status == 1, older_one.err
    assert changes(machine) == []


# Rule 562.


def test_upgrade_reads_no_screen_names_and_runs_no_recovery_of_the_log(machine, candidate, coduck, isolated, note):
    """Rule 562: coduck upgrade writes nothing under a name, so it runs while the screen names are equal and with -n
    before it, and runs no recovery of the log of actions before it starts: a log that ends in a record cut short,
    which any other command cuts back, stays as it is when it is refused for want of uv."""
    sf.seed(isolated, lf.FILES)
    coduck.ok(machine.root, "issue", "comment", lf.ISSUE, note("Pending in the log."))
    log = lf.log_file()
    frame = lf.framed({"kind": "entry", "format": lf.FORMAT, "entry": lf.entries(log)[-1] | {"id": "f" * 32}})
    log.write_bytes(log.read_bytes() + frame[: len(frame) - 1])
    torn = log.read_bytes()

    ran = uf.upgrade(machine, candidate, "-p", machine.port, before=("-n", "other-agent"), env={"PATH": machine.without_uv(), **EQUAL_NAMES})

    assert ran.status == 1
    said = uf.refusal(ran)
    assert ("uv" in said, CLIUSER in said) == (True, False), said
    assert log.read_bytes() == torn
    recovered = coduck(machine.root, "issue", "list")
    assert (recovered.status, log.read_bytes() != torn) == (0, True), "the log was one that recovery cuts back"


# Rule 563: what the driver reads first.


def test_a_driver_of_an_editable_install_is_refused_before_anything_else(machine, candidate):
    """Rule 563: a driver whose distribution is an editable install runs from a checkout under development, which
    is no release to install: it is refused first, in words that say to run the upgrade of a release, and nothing is
    called but the reads of uv's tool folder."""
    checkout = machine.source(candidate)
    environment = machine.root / "checkout-env"
    machine.ok("uv", "venv", "-q", "-p", uf.PYTHON, environment)
    machine.ok("uv", "pip", "install", "-q", "-p", environment / "bin" / "python", "-e", checkout)
    origin = json.loads(next(environment.glob("lib/python*/site-packages/coduck-*.dist-info/direct_url.json")).read_text())
    assert origin["dir_info"] == {"editable": True}
    scene(machine, older())
    before = uf.snapshot(machine)

    ran = machine.run(environment / "bin" / "coduck", "upgrade")

    assert ran.status == 1
    assert "release" in uf.refusal(ran)
    assert [call for call in machine.calls() if call.program != "uv" or call.args[:2] != ["tool", "dir"]] == []
    assert uf.snapshot(machine) == before


def test_without_uv_the_upgrade_is_refused_and_changes_nothing(machine, candidate):
    """Rule 563: uv is how the command upgrades; without it on the PATH the upgrade is refused with words that name
    the page upgrading, before anything changes."""
    scene(machine, older())
    before = uf.snapshot(machine)

    ran = uf.upgrade(machine, candidate, env={"PATH": machine.without_uv()})

    assert ran.status == 1
    said = uf.refusal(ran)
    assert ("uv" in said, "upgrading" in said) == (True, True), said
    assert changes(machine) == []
    assert uf.snapshot(machine) == before


def test_a_machine_without_coduck_as_a_uv_tool_is_refused_with_the_quickstarts_line(machine, candidate, isolated):
    """Rule 563: where BINDIR/coduck is missing, CoDuck is not installed as a uv tool here; the words give the line
    of the README's Quickstart."""
    assert uf.QUICKSTART in (ROOT / "README.md").read_text()
    sf.seed(isolated, sf.PRODUCTS)
    refs = uf.state_refs(machine)

    ran = uf.upgrade(machine, candidate, "-p", machine.port)

    assert ran.status == 1
    assert uf.QUICKSTART in uf.refusal(ran)
    assert machine.calls("systemctl", "launchctl") == []
    assert installs(machine) == []
    assert uf.state_refs(machine) == refs


@pytest.mark.parametrize(("printed", "words"), [("lantern three", ("lantern three",)), ("coduck 1.5.0", ("1.5.0", "deploy/install.md", "1.6.0")), ("NEWER", ("NEWER", "T"))])
def test_an_installed_version_the_driver_cannot_upgrade_from_is_refused_and_changes_nothing(machine, candidate, printed, words):
    """Rule 563: a version the installed command does not print readably is refused with what it printed; one below
    1.6.0 with words that deploy/install.md leads to 1.6.0 by hand; one above T because CoDuck does not go back, with
    both versions named."""
    newer = newer_than(candidate.version)
    shown = printed.replace("NEWER", f"coduck {newer}")
    machine.install_tag(older())
    machine.coduck.unlink()
    machine.coduck.write_text(f"#!/bin/sh\necho '{shown}'\n")
    machine.coduck.chmod(0o755)
    machine.write_unit()
    before = uf.snapshot(machine)

    ran = uf.upgrade(machine, candidate)

    assert ran.status == 1
    said = uf.refusal(ran)
    expected = [word.replace("NEWER", newer).replace("T", candidate.version) if word in ("NEWER", "T") else word for word in words]
    assert [word for word in expected if word not in said] == [], said
    assert changes(machine) == []
    assert uf.snapshot(machine) == before


def test_the_tag_v1_5_0_installed_is_refused_and_pointed_to_the_steps_by_hand(machine, candidate):
    """Rules 563 and 578: a version before 1.6.0, here the tag v1.5.0 installed as a tool, is refused; the words say
    that deploy/install.md leads to 1.6.0 by hand."""
    machine.install_tag("1.5.0")
    machine.write_unit()
    before = uf.snapshot(machine)

    ran = uf.upgrade(machine, candidate)

    assert ran.status == 1
    said = uf.refusal(ran)
    assert ("1.5.0" in said, "deploy/install.md" in said, "1.6.0" in said) == (True, True, True), said
    assert changes(machine) == []
    assert uf.snapshot(machine) == before


# Rule 564: the service, found by its file.


def test_the_launch_agent_is_found_by_what_it_runs_and_booted_out_and_bootstrapped_by_its_label(machine, candidate):
    """Rule 564: with no unit, the service is the one plist of ~/Library/LaunchAgents whose ProgramArguments run a
    program named coduck with server and run next, whatever its file and its label are called, beside agents that
    run another program or another command of CoDuck's: launchctl bootout gui/UID/LABEL stops it, LABEL its own, and
    launchctl bootstrap gui/UID PLIST starts it; the port is the -p of its ProgramArguments, and no plist changes."""
    scene(machine, older(), service="plist")
    machine.write_plist("org.example.lamplighter", ["/opt/lamplighter/bin/lamplighter", "server", "run"])
    machine.write_plist("org.example.marks", [str(machine.coduck), "herdr", "marks", "watch", "-p", str(machine.port)])
    agents = uf.snapshot(machine).agents
    domain = f"gui/{os.getuid()}"

    ran = uf.upgrade(machine, candidate)

    assert ran.status == 0, ran.out + ran.err
    assert service_calls(machine) == [Call("launchctl", ["bootout", f"{domain}/{uf.LABEL}"]), Call("launchctl", ["bootstrap", domain, str(machine.plist)])]
    assert machine.release() == candidate.version
    assert uf.snapshot(machine).agents == agents


def test_two_launch_agents_that_run_the_server_refuse_the_upgrade_naming_both(machine, candidate):
    """Rule 564: two plists whose ProgramArguments run coduck server run are a refusal that names both, before
    anything changes."""
    scene(machine, older(), service="plist")
    second = machine.write_plist("org.example.coduck-again")
    before = uf.snapshot(machine)

    ran = uf.upgrade(machine, candidate)

    assert ran.status == 1
    said = uf.refusal(ran)
    assert (str(machine.plist) in said, str(second) in said) == (True, True), said
    assert changes(machine) == []
    assert uf.snapshot(machine) == before


@pytest.mark.parametrize("unloaded", [(3, "Boot-out failed: 3: No such process"), (113, "Boot-out failed: 113: Could not find specified service")], ids=["no such process", "no such service"])
def test_a_launch_agent_that_was_not_loaded_counts_as_stopped(machine, candidate, unloaded):
    """Rule 564: a launch agent that is not loaded, whichever answer launchctl bootout would give, counts as stopped:
    launchctl print says it does not run, so it is not booted out, and the upgrade goes on and bootstraps it."""
    scene(machine, older(), service="plist", running=False)
    (machine.standins / "unloaded.json").write_text(json.dumps(list(unloaded)))
    domain = f"gui/{os.getuid()}"

    ran = uf.upgrade(machine, candidate)

    assert ran.status == 0, ran.out + ran.err
    assert service_calls(machine) == [Call("launchctl", ["bootstrap", domain, str(machine.plist)])]
    assert machine.release() == candidate.version


def test_the_unit_wins_where_both_files_are_there(machine, candidate):
    """Rule 564: where the unit and the plist are both there, the unit is the service."""
    scene(machine, older())
    machine.write_plist()
    plist = machine.plist.read_bytes()

    ran = uf.upgrade(machine, candidate)

    assert ran.status == 0, ran.out + ran.err
    assert service_calls(machine) == [systemd("stop"), systemd("start")]
    assert (machine.release(), machine.plist.read_bytes()) == (candidate.version, plist)


def test_the_port_given_with_p_is_the_one_the_server_is_asked_on(machine, candidate):
    """Rule 564: -p PORT names the port the server answers on, where the unit's ExecStart names none of its own."""
    machine.install_tag(older())
    script = machine.home / "bin" / "serve"
    script.parent.mkdir(parents=True)
    script.write_text(f"#!/bin/sh\nexec {machine.coduck} server run -p {machine.port}\n")
    script.chmod(0o755)
    machine.write_unit(exec_start=str(script))
    assert machine.installed("product", "new", "-t", "Lantern").status == 0
    machine.start_service()

    ran = uf.upgrade(machine, candidate, "-p", machine.port)

    assert ran.status == 0, ran.out + ran.err
    assert service_calls(machine) == [systemd("stop"), systemd("start")]
    assert machine.release() == candidate.version


def test_a_server_no_service_runs_refuses_the_upgrade_and_so_does_one_that_answers_after_the_stop(machine, candidate):
    """Rule 564: with no service file, a server that answers on the port is refused before anything changes; with
    the unit there but its manager saying it does not run, the server by hand is refused with the same words and what
    the manager answered, with nothing stopped and nothing started."""
    scene(machine, older(), service=None)
    machine.serve_by_hand()
    before = uf.snapshot(machine)

    by_hand = uf.upgrade(machine, candidate, "-p", machine.port)
    calls_by_hand = changes(machine)
    machine.write_unit()
    with_unit = uf.snapshot(machine)
    beside_the_unit = uf.upgrade(machine, candidate, "-p", machine.port)

    assert by_hand.status == 1
    said = uf.refusal(by_hand)
    assert str(machine.port) in said, said
    assert calls_by_hand == []
    assert uf.snapshot(machine) == with_unit
    assert with_unit == uf.Snapshot(**{**before.__dict__, "unit": machine.unit.read_bytes()})
    assert beside_the_unit.status == 1
    assert uf.refusal(beside_the_unit) == f"{said}; systemctl {USER} is-active {uf.UNIT} answered: inactive"
    assert service_calls(machine) == []


@pytest.mark.parametrize("service", ["unit", "plist"])
def test_a_server_that_ends_a_second_after_its_stop_returned_is_waited_for(machine, candidate, service):
    """Rule 564: a service manager may return from the stop before the server has ended; the driver asks the port
    again until nothing answers, so a server that ends a second later makes a normal upgrade."""
    scene(machine, older(), service=service)
    machine.arm("late-stop")

    ran = uf.upgrade(machine, candidate)

    assert ran.status == 0, ran.out + ran.err
    assert machine.release() == candidate.version
    assert len(service_calls(machine)) == 2


def test_without_a_service_file_or_a_skill_path_the_upgrade_starts_no_server_and_says_how_to_set_one(machine, candidate):
    """Rules 564 and 571: with no service file and nothing on the port the upgrade goes on, stops and starts nothing
    and says in its last lines that it started no server; with coduck.skillpath unset, one line says how to set
    one."""
    scene(machine, older(), service=None)

    ran = uf.upgrade(machine, candidate, "-p", machine.port)

    assert ran.status == 0, ran.out + ran.err
    assert service_calls(machine) == []
    assert machine.answer() is None
    assert machine.installed_version() == f"coduck {candidate.version}\n"
    printed = uf.lines(ran.out)
    assert [line for line in printed[-3:] if "started no server" in line] != [], printed
    assert [line for line in printed if SET_ONE in line] != [], printed


# Rule 565.


def test_a_machine_with_no_state_repository_yet_installs_and_restarts_alone(machine, candidate):
    """Rule 565: with no state repository there is nothing to check, to back up or to migrate: the upgrade installs
    T and starts the service alone, which did not run, so nothing is stopped."""
    machine.install_tag(older())
    machine.write_unit()
    assert not machine.store.exists()

    ran = uf.upgrade(machine, candidate)

    assert ran.status == 0, ran.out + ran.err
    assert service_calls(machine) == [systemd("start")]
    assert (machine.installed_version(), machine.release()) == (f"coduck {candidate.version}\n", candidate.version)
    assert not (machine.state_folder / "backups").exists()
    assert [line for line in uf.lines(ran.out) if line.startswith("backed up")] == []


def held_back(coduck, note, isolated, tmp_path: Path, count: int) -> None:
    """A review with count notes, each changed by another instance's reviewer, whose commit a fetch brought, and here
    by the agent: the replay holds each change back, as the tests of the log of actions make them."""
    sf.seed(isolated, lf.FILES)
    repo = g.make_repo(tmp_path / "repos")
    store = sf.state_path(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    ref = g.review_ref(name)
    notes = []
    for n in range(count):
        added = coduck.ok(repo.worktree, "review", "note", "add", note(f"Waits for the base {n + 1}.")).out
        found = re.fullmatch(rf"added note (\S+) to review {re.escape(name)}\n", added)
        assert found is not None, added
        notes.append(found[1])
    tip = g.commit_of(store, ref)
    files = {}
    for nid in notes:
        record = json.loads(g.read_blob(store, tip, f"notes/{nid}.json") or "{}")
        files[f"notes/{nid}.json"] = json.dumps(record | {"text": "Waits for the other review.", "changedBy": "Ada", "changedRole": "reviewer", "changedAt": "2026-12-08T09:30:00+00:00"}, indent=2, ensure_ascii=False) + "\n"
    theirs = lf.instance_commit(store, tip, files, "note by Ada", "Ada", "reviewer")
    for nid in notes:
        coduck.ok(repo.worktree, "review", "note", "edit", nid, note("Waits for the release."))
    lf.fetched(store, ref, theirs)
    replayed = lf.replay(tmp_path, [ref])
    assert (replayed.status, replayed.err) == (0, "")
    assert len(lf.held_ids()) == count


def test_an_entry_held_back_refuses_the_upgrade_with_its_count(machine, candidate, coduck, note, isolated, tmp_path):
    """Rule 565: an entry held back in the log of actions refuses the upgrade before the stop, naming the count and
    coduck held list."""
    held_back(coduck, note, isolated, tmp_path, 2)
    machine.install_tag(older())
    machine.write_unit()
    before = uf.snapshot(machine)

    ran = uf.upgrade(machine, candidate)

    assert ran.status == 1
    said = uf.refusal(ran)
    assert (re.search(r"\b2\b", said) is not None, "coduck held list" in said) == (True, True), said
    assert changes(machine) == []
    assert uf.snapshot(machine) == before


def test_an_entry_not_yet_pushed_refuses_the_upgrade_with_its_count(machine, candidate):
    """Rule 565: where a remote is set, an entry not yet pushed refuses the upgrade before the stop, naming the count
    and the server's next push."""
    machine.install_tag(older())
    machine.write_unit()
    bare = g.init_bare(machine.root / "remotes" / "state.git")
    assert machine.installed("product", "new", "-t", "Lantern").status == 0
    assert machine.installed("state", "remote", "set", str(bare)).status == 0
    for title in ("Wick", "Glass", "Oil"):
        assert machine.installed("issue", "new", "-p", PRODUCT, "-t", title).status == 0
    counted = re.search(r"pending: (\d+), held back: 0", machine.installed("held", "list").out)
    assert counted is not None and int(counted[1]) >= 3
    before = uf.snapshot(machine)

    ran = uf.upgrade(machine, candidate)

    assert ran.status == 1
    said = uf.refusal(ran)
    assert (re.search(rf"\b{counted[1]}\b", said) is not None, "push" in said) == (True, True), said
    assert changes(machine) == []
    assert uf.snapshot(machine) == before


# Rules 566 to 569 and 572: the steps.


def test_the_driver_stops_backs_up_installs_migrates_starts_and_writes_the_skill_saying_each_step(machine, candidate):
    """Rules 564 and 566 to 572: the unit is stopped; the state repository is backed up into STATE/backups/before-T/
    as coduck state backup does, replacing a backup an earlier run left there; T is installed with uv tool install,
    without its forcing option, from the wheel's path, with the Python of the tool's receipt; the migration runs and prints its lines;
    the unit is started and the server confirmed as T, its port the unit's; the skill is written; and one line per
    step says it in the past tense, then where the machine came from."""
    version = older()
    scene(machine, version)
    skill = skill_file(machine)
    machine.skill_setting(str(skill))
    backup = machine.backup(candidate.version)
    assert machine.installed("state", "backup", str(backup)).status == 0
    assert machine.installed("issue", "new", "-p", PRODUCT, "-t", "Written after the earlier backup").status == 0
    refs = g.refs(machine.store, ("refs/heads/", "refs/coduck/"))
    unit = machine.unit.read_bytes()

    ran = uf.upgrade(machine, candidate)

    assert ran.status == 0, ran.out + ran.err
    assert service_calls(machine) == [systemd("stop"), systemd("start")]
    assert uf.bundle_refs(backup / "state.bundle") == refs
    (install,) = installs(machine)
    assert (uf.FORCE in install.args, install.args[install.args.index("-p") + 1] if "-p" in install.args else None, Path(install.args[-1]).resolve()) == (False, uf.PYTHON, candidate.wheel.resolve())
    assert machine.receipt()["tool"]["python"] == uf.PYTHON
    assert machine.release() == candidate.version
    assert skill.read_bytes() == candidate.skill
    assert machine.unit.read_bytes() == unit
    assert uf.lines(ran.out) == [
        "stopped the server",
        f"backed up the state repository into {backup}",
        f"installed coduck {candidate.version}",
        *migration_lines(machine),
        f"started the server, which answers as {candidate.version}",
        f"wrote the skill to {skill}",
        f"coduck is now {candidate.version}, from {version}; coduck changes -s {version} prints what changed",
    ]


def test_the_other_state_repositories_of_the_machine_are_named_with_how_to_bring_each_along(machine, candidate, isolated):
    """Rules 566 and 568: the backup and the migration are of the current state repository; where the machine has
    others, one of the last lines names each and says it is brought along with coduck state switch NAME and coduck
    state migrate."""
    scene(machine, older())
    pond = rp.made(isolated, "pond", sf.REVIEWED, letter="b")
    refs = g.refs(machine.store, ("refs/heads/", "refs/coduck/"))
    pond_refs = g.refs(pond, "refs/")

    ran = uf.upgrade(machine, candidate)

    assert ran.status == 0, ran.out + ran.err
    assert uf.bundle_refs(machine.backup(candidate.version) / "state.bundle") == refs
    assert g.refs(pond, "refs/") == pond_refs
    said = [line for line in uf.lines(ran.out)[-4:] if "pond" in line]
    assert len(said) == 1 and "coduck state switch" in said[0] and "coduck state migrate" in said[0], ran.out


def test_an_install_whose_build_fails_leaves_the_older_command_and_starts_its_server_again(machine, candidate):
    """Rule 567: the driver of a folder whose build fails offline, as uv builds it for the install, shows uv's last
    lines; uv without its forcing option leaves the older command as it was, so the service is started again and the
    upgrade ends with exit 1, saying that the older version is still installed, with nothing else changed."""
    version = older()
    scene(machine, version)
    skill = skill_file(machine)
    machine.skill_setting(str(skill))
    source = machine.source(candidate)
    refs = uf.state_refs(machine)
    machine.arm("break-build")

    ran = machine.run(machine.programs / "uvx", "-q", FROM, source, "coduck", "upgrade")

    assert ran.status == 1
    said = " ".join((ran.out + ran.err).split())
    assert ("uv-build" in said or "uv_build" in said, f"{version} " in said + " ", "still installed" in said) == (True, True, True), ran.out + ran.err
    assert [uf.FORCE in call.args for call in installs(machine)] == [False]
    assert service_calls(machine) == [systemd("stop"), systemd("start")]
    assert machine.installed_version() == f"coduck {version}\n"
    # Rule 570: a server says its release from 1.7.1 on, so the older server started again says its own or none.
    assert machine.answer() is not None and machine.release() == (version if uf.number(version) >= (1, 7, 1) else None)
    assert uf.state_refs(machine) == refs
    assert not skill.exists()


def test_an_install_that_fails_and_leaves_no_command_keeps_the_server_stopped_and_names_the_backup(machine, candidate):
    """Rule 567: where the failed install left no usable command, uv's last lines are shown, the service is not
    started, and the words say that no usable command is installed, that the server is stopped, where the backup is,
    and name the page upgrading; exit 1."""
    scene(machine, older())
    machine.arm("remove-and-fail-install")

    ran = uf.upgrade(machine, candidate)

    assert ran.status == 1
    shown = uf.lines(ran.out + ran.err)
    assert [line for line in uf.FAILED_INSTALL if line not in shown] == [], shown
    said = " ".join(shown)
    assert (str(machine.backup(candidate.version)) in said, "upgrading" in said, "stopped" in said) == (True, True, True), said
    assert (service_calls(machine), machine.answer()) == ([systemd("stop")], None)
    assert not machine.coduck.exists()


def old_clone(machine: Machine, name: str) -> g.Repo:
    """A clone that keeps a review of its own in format 7, refs/coduck/1, as CoDuck 0.22.0 kept it."""
    repo = g.make_repo(machine.root / "old-clones", name)
    record = {"format": 7, "reviewers": [], "repo": name, "branch": g.BRANCH, "base": "refs/heads/main", "title": "Trim the wick", "author": "tool-session", "opened": sf.iso(sf.T0), "state": "open"}
    g.review_7(repo.root, 1, record, "# Trim the wick\n\nShorter, so it burns slower.\n")
    return repo


def test_the_migration_runs_in_a_new_empty_folder_outside_every_repository(machine, candidate):
    """Rule 568: run from inside a clone that keeps a review of before 1.0.0, the upgrade brings nothing of that
    clone into the state repository, as a migration run there would, and prints the migration's lines."""
    scene(machine, older())
    clone = old_clone(machine, "wicks")
    reviews = sf.reviews(machine.store)

    ran = uf.upgrade(machine, candidate, cwd=clone.worktree)

    assert ran.status == 0, ran.out + ran.err
    assert sf.reviews(machine.store) == reviews
    assert g.refs(clone.root, "refs/coduck/") != {}
    printed = uf.lines(ran.out)
    migrated = migration_lines(machine)
    assert [printed[n : n + len(migrated)] for n in range(len(printed))].count(migrated) == 1, printed


def test_a_migration_that_refuses_leaves_the_server_stopped_and_names_the_backup_and_the_ways_on(machine, candidate, isolated):
    """Rule 568: when the migration refuses, the server stays stopped and the last lines say so, name the backup and
    give the two ways on, coduck upgrade T once what it named is mended, or back by the page upgrading; exit 1. Once
    mended, coduck upgrade T finishes it."""
    scene(machine, older())
    clone = old_clone(machine, "garbled")
    g.rewrite_review(clone.root, 1, "{not json\n")
    isolated.repos_file.write_text(f"{clone.git_dir.resolve()}\n")

    ran = uf.upgrade(machine, candidate)
    stopped = machine.answer()
    calls = service_calls(machine)
    g.git(clone.root, "update-ref", "-d", g.review_ref(1))
    machine.forget_calls()
    mended = uf.upgrade_installed(machine, candidate.version)

    assert ran.status == 1
    said = " ".join((ran.out + ran.err).split())
    assert (str(machine.backup(candidate.version)) in said, f"coduck upgrade {candidate.version}" in said, "upgrading" in said) == (True, True, True), ran.out + ran.err
    assert (calls, stopped) == ([systemd("stop")], None)
    assert mended.status == 0, mended.out + mended.err
    assert machine.release() == candidate.version


def test_a_machine_that_upgrades_after_another_of_its_remote_takes_in_what_that_one_migrated_and_starts_its_server(machine, candidate, coduck):
    """Rules 361 and 568: a machine of 1.7.2 whose server was stopped before another machine of its remote upgraded
    holds its comments in format 2, and the remote holds each ref of them one commit further, in format 3. The
    migration takes them in and says so, so the upgrade goes on: the server is started, answers as T, and the comments
    read."""
    assert "1.7.2" in RELEASED, uf.FETCH_TAGS
    machine.install_tag("1.7.2")
    machine.write_unit()
    bare = g.init_bare(machine.root / "remotes" / "state.git")
    said = machine.root / "said.md"
    said.write_text("Measured at fifty minutes in a still room.\n")
    assert machine.installed("product", "new", "-t", "Lantern").status == 0
    assert machine.installed("state", "remote", "set", str(bare)).status == 0
    made = re.match(r"created issue ([^\s,]+)", machine.installed("issue", "new", "-p", PRODUCT, "-t", "Wick burns short").out)
    assert made is not None
    assert machine.installed("issue", "comment", made[1], str(said)).status == 0
    # Its server pushes what the commands wrote, and is stopped before the other machine upgrades.
    machine.start_service()
    deadline = time.monotonic() + 30
    while "pending: 0, held back: 0" not in machine.installed("held", "list").out:
        assert time.monotonic() < deadline, "the server of 1.7.2 did not push what the commands wrote within 30 seconds"
        time.sleep(0.2)
    machine.stop_service()
    # The other machine, a copy of this one's state folder, migrates with the tree's command, and the remote gets it.
    other = machine.root / "other-machine"
    shutil.copytree(machine.state, other, symlinks=True)
    elsewhere = machine.root / "elsewhere"
    elsewhere.mkdir()
    first = coduck(elsewhere, "state", "migrate", env={"XDG_STATE_HOME": str(other)})
    assert (first.status, "brought 1 ref of comments to format 3 in the state repository" in first.out) == (0, True), first.out + first.err
    g.git(other / "coduck" / "state.git", "push", "-q", str(bare), "refs/coduck/comments/*:refs/coduck/comments/*")

    ran = uf.upgrade(machine, candidate)

    assert ran.status == 0, ran.out + ran.err
    printed = uf.lines(ran.out)
    assert [line for line in ("took 1 ref of comments in from the remote of the state repository", f"started the server, which answers as {candidate.version}") if line not in printed] == [], printed
    assert machine.release() == candidate.version
    shown = machine.installed("issue", "comments", made[1])
    assert (shown.status, "Measured at fifty minutes in a still room." in shown.out) == (0, True), shown.err


@pytest.mark.parametrize("service", ["unit", "plist", "unit whose start fails"])
def test_a_server_that_does_not_come_up_as_t_fails_the_upgrade_after_30_seconds_with_the_log_command(machine, candidate, service):
    """Rule 569: the driver asks GET /api/state until its release is T, for at most 30 seconds; a server that keeps
    answering as another version, or none where the start failed, is not confirmed, and the upgrade ends with exit 1
    and the command that shows the service's log: journalctl for the unit, the log file the plist names for the
    launch agent; and what the start command said, where it failed."""
    version = older()
    machine.install_tag(version)
    other_tools, other_bin = machine.root / "other" / "tools", machine.root / "other" / "bin"
    machine.install_tag(version, other_tools, other_bin)
    journal = f"journalctl {USER} -u {uf.UNIT}"
    if service == "unit whose start fails":
        machine.write_unit()
        shown = [uf.START_FAILED, journal]
    elif service == "unit":
        machine.write_unit(exec_start=f"{other_bin / 'coduck'} server run -p {machine.port}")
        shown = [journal]
    else:
        machine.write_plist()
        agent = uf.plistlib.loads(machine.plist.read_bytes())
        agent["ProgramArguments"][0] = str(other_bin / "coduck")
        machine.plist.write_bytes(uf.plistlib.dumps(agent))
        shown = [str(machine.agent_log)]
    assert machine.installed("product", "new", "-t", "Lantern").status == 0
    machine.start_service()
    if service == "unit whose start fails":
        machine.arm("fail-start")
    started = time.monotonic()

    ran = uf.upgrade(machine, candidate, timeout=150)
    took = time.monotonic() - started

    assert ran.status == 1
    said = " ".join((ran.out + ran.err).split())
    assert [part for part in shown if part not in said] == [], ran.out + ran.err
    assert 30 <= took < 90, took
    assert machine.installed_version() == f"coduck {candidate.version}\n"


def test_the_marks_unit_is_tried_again_once_the_server_answers_as_t(machine, candidate):
    """Rule 569: where coduck-herdr-marks.service is there beside the server's unit, systemctl try-restart runs it
    again after the server is confirmed, so that the marks run the new version when they ran at all."""
    scene(machine, older())
    machine.write_marks_unit()

    ran = uf.upgrade(machine, candidate)

    assert ran.status == 0, ran.out + ran.err
    assert service_calls(machine) == [systemd("stop"), systemd("start"), systemd("try-restart", uf.MARKS_UNIT)]


# Rule 570.


def test_the_server_says_which_release_it_is(coduck, isolated, tmp_path):
    """Rule 570: GET /api/state gains release, the version of the package as coduck version prints it without the
    word, and keeps every field it gave."""
    sf.seed(isolated, sf.PRODUCTS)
    server = Server(tmp_path / "served")
    try:
        server.start()
        answer = server.get("/api/state").expect_ok().json
    finally:
        server.stop()
    printed = coduck.ok(tmp_path, "version").out

    assert set(answer) == {"version", "name", "path", "format", "problems", "release"}
    assert (answer["release"], printed) == (VERSION, f"coduck {VERSION}\n")


# Rule 571.


def test_the_skill_is_written_where_each_skill_path_says_and_a_current_one_is_left(machine, candidate):
    """Rule 571: for each value of coduck.skillpath the skill of T is written where the file differs, ~ at the start
    being the home folder and missing folders made, and a line says for each whether it was written or current."""
    scene(machine, older())
    current = machine.root / "current" / "SKILL.md"
    current.parent.mkdir()
    current.write_bytes(candidate.skill)
    stamp = current.stat().st_mtime_ns
    machine.skill_setting("~/agents/coduck/SKILL.md", str(current))
    missing = skill_file(machine)

    ran = uf.upgrade(machine, candidate)

    assert ran.status == 0, ran.out + ran.err
    assert (missing.read_bytes(), current.read_bytes(), current.stat().st_mtime_ns) == (candidate.skill, candidate.skill, stamp)
    printed = uf.lines(ran.out)
    assert f"wrote the skill to {missing}" in printed, printed
    assert [line for line in printed if str(current) in line and "current" in line.replace(str(current), "") and not line.startswith("wrote")] != [], printed


def test_a_skill_path_that_cannot_be_written_is_named_and_ends_the_upgrade_with_exit_1_after_the_other_steps(machine, candidate):
    """Rule 571: a path the skill cannot be written to is named, and the upgrade ends with exit 1 once its other
    steps are done."""
    scene(machine, older())
    blocked = machine.root / "a-file"
    blocked.write_text("Not a folder.\n")
    written = skill_file(machine)
    machine.skill_setting(str(blocked / "SKILL.md"), str(written))

    ran = uf.upgrade(machine, candidate)

    assert ran.status == 1
    assert str(blocked / "SKILL.md") in ran.out + ran.err
    assert written.read_bytes() == candidate.skill
    assert (machine.installed_version(), machine.release()) == (f"coduck {candidate.version}\n", candidate.version)


# Rule 572.


@pytest.mark.parametrize("skill", ["current", "none set"])
def test_a_run_that_finds_nothing_to_do_prints_one_line(machine, candidate, skill):
    """Rules 561 and 572: where T is installed from the wheel, the state is in its format, the server runs T and the
    skill is current or no skill file is set, uvx from the wheel typed again, which runs the installed command, says
    so in one line, that no skill file is set where none is, and exits 0, calling no service manager, changing
    nothing and handing over to nobody."""
    machine.install_wheel(candidate.wheel)
    machine.write_unit()
    assert machine.installed("product", "new", "-t", "Lantern").status == 0
    machine.start_service()
    if skill == "current":
        file = skill_file(machine)
        file.parent.mkdir(parents=True)
        file.write_bytes(candidate.skill)
        machine.skill_setting(str(file))
    machine.stand_in_uvx(7)
    machine.forget_calls()
    before = uf.snapshot(machine)

    ran = uf.upgrade(machine, candidate)

    assert ran.status == 0, ran.out + ran.err
    printed = uf.lines(ran.out)
    assert len(printed) == 1 and candidate.version in printed[0], printed
    assert ("no skill file is set" in printed[0]) == (skill == "none set"), printed
    assert changes(machine) == []
    assert uf.snapshot(machine) == before


# Rule 573.


def test_a_run_stopped_after_the_stop_is_finished_by_the_next_run(machine, candidate):
    """Rule 573: a run stopped right after it stopped the service leaves the service down and the older version
    installed; the next run starts from what is there and finishes."""
    version = older()
    scene(machine, version)
    machine.arm("stop-after-stop")

    stopped = uf.upgrade(machine, candidate)
    left = (machine.answer(), machine.installed_version())
    machine.forget_calls()
    finished = uf.upgrade(machine, candidate)

    assert stopped.status != 0
    assert left == (None, f"coduck {version}\n")
    assert finished.status == 0, finished.out + finished.err
    assert (machine.installed_version(), machine.release()) == (f"coduck {candidate.version}\n", candidate.version)
    assert (machine.backup(candidate.version) / "state.bundle").is_file()


@pytest.mark.parametrize("again", ["coduck upgrade T", "uvx from the wheel again"])
def test_a_run_stopped_after_the_install_is_finished_without_a_second_install_or_backup(machine, candidate, again):
    """Rules 561, 566 and 573: a run stopped right after the install leaves T installed and the service down; the
    installed command's coduck upgrade T, or the same line of uvx from the wheel typed again, which uvx runs as the
    installed command, installs nothing, takes no backup, leaving the one of before the migration, migrates, starts
    the service and writes the skill."""
    scene(machine, older())
    skill = skill_file(machine)
    machine.skill_setting(str(skill))
    machine.arm("stop-after-install")

    stopped = uf.upgrade(machine, candidate)
    left = (machine.answer(), machine.installed_version(), skill.exists())
    bundle = machine.backup(candidate.version) / "state.bundle"
    kept = bundle.read_bytes()
    machine.stand_in_uvx(7)
    machine.forget_calls()
    finished = uf.upgrade_installed(machine, candidate.version) if again == "coduck upgrade T" else uf.upgrade(machine, candidate)

    assert stopped.status != 0
    assert left == (None, f"coduck {candidate.version}\n", False)
    assert finished.status == 0, finished.out + finished.err
    assert (machine.calls("uvx"), installs(machine)) == ([], [])
    assert bundle.read_bytes() == kept
    assert machine.release() == candidate.version
    assert skill.read_bytes() == candidate.skill
    assert uf.lines(finished.out)[-1] == f"coduck is now {candidate.version}"


# Rule 576.


def imported(path: Path) -> set[str]:
    """The top modules a file of the package imports, its own relative imports as coduck."""
    found = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            found |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            found.add("coduck" if node.level else (node.module or "").split(".")[0])
    return found


def test_the_upgrade_module_uses_the_standard_library_alone_and_the_server_never_imports_it():
    """Rule 576: src/coduck/upgrade.py imports nothing but the standard library and CoDuck's own modules, and the
    server, loaded with every module it imports, has not loaded it."""
    module = ROOT / "src" / "coduck" / "upgrade.py"
    assert module.is_file(), "the package has the module of the upgrade"
    loaded = subprocess.run([sys.executable, "-c", "import sys, coduck.server; print('coduck.upgrade' in sys.modules)"], capture_output=True, text=True, timeout=60, check=False)

    assert sorted(imported(module) - set(sys.stdlib_module_names) - {"coduck", "__future__"}) == []
    assert "upgrade" not in {name for name in imported(ROOT / "src" / "coduck" / "server.py")}
    assert (loaded.returncode, loaded.stdout) == (0, "False\n"), loaded.stderr
