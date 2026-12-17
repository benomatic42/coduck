"""The remote of the state repository where the oracle leaves the code free: a run of git with a time limit leaves
nothing of its process group running, and opens a temporary file only for input it gives git; setting a remote
pushes a test first, or asks the remote for its refs while there is nothing to push, and sets nothing when the test
fails; a product's origin in another spelling is refused; a failed push is not tried again for its own sake, while
the next change and Try again push; the view is pending while the fetch before a push of every ref goes; a removal
stops a push in flight; a look that fails never loops; and the page's notice, its Try again and the remote's dialog.
Every remote is a bare repository or a folder in the test's own folder, and git takes no protocol but local paths."""

import threading
import time

import pytest
from playwright.sync_api import expect

import pagefixtures as pf
import remotefixtures as rf
import runfixtures
import statefixtures as sf
import syncfixtures as sync
from pagefixtures import cd
from remotefixtures import ISSUE, ISSUE_REF, SLACK

PRODUCT_WORDS = "{} is the origin of product {}, and nothing of CoDuck's state goes to a product's repository"
NO_REPOSITORY = "does not appear to be a git repository"
DECLINED = "[remote rejected] (pre-receive hook declined)"


def hanging(tmp_path, name: str) -> list[str]:
    """git's arguments for an alias that starts a child of its own, notes both in a file each and sleeps."""
    folder = tmp_path / name
    folder.mkdir()
    return ["-c", f"alias.hang=!sleep 60 & echo $! > {folder}/child; echo $$ > {folder}/shell; sleep 60", "hang"]


def noted(tmp_path, name: str, parts: tuple[str, ...] = ("child", "shell")) -> list[int]:
    folder = tmp_path / name
    rf.until(lambda: all((folder / part).is_file() and (folder / part).read_text().strip() for part in parts), timeout=SLACK, what="the alias's notes")
    return [int((folder / part).read_text()) for part in parts]


# ==== a run of git with a time limit


def test_a_run_past_its_time_limit_is_stopped_with_its_whole_group(tmp_path):
    git = sf.coduck_module("git")
    begun = time.monotonic()

    with pytest.raises(git.Stopped) as stopped:
        git.run(hanging(tmp_path, "late"), cwd=tmp_path, timeout=1)

    assert stopped.value.seconds == 1
    assert time.monotonic() - begun < 1 + git.GRACE
    assert [runfixtures.gone(pid) for pid in noted(tmp_path, "late")] == [True, True]


def test_a_run_stopped_by_its_caller_ends_at_once_and_names_no_time(tmp_path):
    git = sf.coduck_module("git")
    stop = threading.Event()
    threading.Timer(0.5, stop.set).start()

    with pytest.raises(git.Stopped) as stopped:
        git.run(hanging(tmp_path, "asked"), cwd=tmp_path, timeout=60, stop=stop)

    assert stopped.value.seconds is None
    assert [runfixtures.gone(pid) for pid in noted(tmp_path, "asked")] == [True, True]


def test_what_a_run_left_running_in_its_group_is_ended_when_it_ends(tmp_path):
    git = sf.coduck_module("git")
    folder = tmp_path / "left"
    folder.mkdir()
    leaving = ["-c", f"alias.leave=!sleep 60 < /dev/null > /dev/null 2>&1 & echo $! > {folder}/child; exit 0", "leave"]
    begun = time.monotonic()

    found = git.run(leaving, cwd=tmp_path, timeout=30)

    assert found.returncode == 0
    assert time.monotonic() - begun < 2 * git.GRACE
    assert [runfixtures.gone(pid) for pid in noted(tmp_path, "left", ("child",))] == [True]


def test_a_run_with_a_time_limit_and_no_input_opens_no_temporary_file(tmp_path, monkeypatch):
    git = sf.coduck_module("git")

    def refused(*args, **kwargs):
        raise AssertionError("a temporary file was opened")

    monkeypatch.setattr(git.tempfile, "TemporaryFile", refused)

    found = git.run(["version"], cwd=tmp_path, timeout=30)

    assert found.returncode == 0 and found.stdout.startswith(b"git version")


def test_a_run_with_a_time_limit_gives_git_its_input(tmp_path):
    git = sf.coduck_module("git")
    hashing = ["hash-object", runfixtures.DOUBLE + "stdin"]

    found = git.run(hashing, cwd=tmp_path, input=b"given\n", timeout=30)

    assert found.stdout == git.run(hashing, cwd=tmp_path, input=b"given\n").stdout
    assert len(found.stdout.strip()) in (40, 64)


# ==== the test of a setting


def test_setting_a_remote_pushes_what_there_is_first(isolated, note, coduck, tmp_path):
    store = rf.seeded(isolated)
    coduck.ok(tmp_path, "issue", "comment", ISSUE, note("Goes with the test push."))
    remote = rf.bare(tmp_path)

    set_up = rf.command(tmp_path, "state", "remote", "set", remote, env=rf.configured())

    assert sf.outcome(set_up) == (0, f"the state repository pushes to {remote}\n", "")
    assert rf.refs_of(remote) == rf.pushable(store)
    assert rf.config_of(store)[rf.KEY] == str(remote)


def test_with_no_state_repository_the_test_asks_the_remote_for_its_refs(isolated, tmp_path):
    remote = rf.bare(tmp_path)
    git = rf.logging_git(tmp_path)

    gone = rf.command(tmp_path, "state", "remote", "set", tmp_path / "remotes" / "gone.git", env=git.env)
    assert not sf.state_path(isolated).exists()
    set_up = rf.command(tmp_path, "state", "remote", "set", remote, env=git.env)

    assert (gone.status, gone.out) == (1, "")
    assert gone.err.startswith(f"coduck: {rf.NOT_SET}") and NO_REPOSITORY in gone.err
    assert sf.outcome(set_up) == (0, f"the state repository pushes to {remote}\n", "")
    assert rf.config_of(sf.state_path(isolated))[rf.KEY] == str(remote)
    assert [call["sub"] for call in git.calls() if call["sub"] in ("ls-remote", "push")] == ["ls-remote", "ls-remote"]
    assert rf.refs_of(remote) == {}


@pytest.mark.parametrize("kind", ["gone", "declines"])
def test_a_test_that_fails_sets_nothing_and_says_gits_words(kind, isolated, tmp_path):
    store = rf.seeded(isolated)
    first = rf.bare(tmp_path, "first.git")
    assert rf.command(tmp_path, "state", "remote", "set", first, env=rf.configured()).status == 0
    other = tmp_path / "remotes" / "other.git"
    if kind == "declines":
        rf.declining(other)

    refused = rf.command(tmp_path, "state", "remote", "set", other, env=rf.configured())

    assert (refused.status, refused.out) == (1, "")
    assert refused.err.startswith(f"coduck: {rf.NOT_SET}")
    assert (DECLINED if kind == "declines" else NO_REPOSITORY) in refused.err
    assert rf.config_of(store)[rf.KEY] == str(first)


def test_a_test_that_hangs_is_stopped_within_its_limit(isolated, tmp_path):
    store = rf.seeded(isolated)
    git = rf.logging_git(tmp_path)
    git.hang()

    refused = rf.command(tmp_path, "state", "remote", "set", rf.bare(tmp_path), test=2, env=git.env)

    assert sf.outcome(refused) == (1, "", f"coduck: {rf.NOT_SET}the test push did not end within 2 seconds, so it was stopped\n")
    assert [runfixtures.gone(pid) for pid in git.hung()] == [True, True]
    assert rf.KEY not in rf.config_of(store)


def test_put_answers_after_its_test_with_the_test_as_the_last_push(start_server, isolated, tmp_path):
    store = rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    server = start_server(rf.configured(), argv=rf.quick(soon=60))

    put = server.put("/api/remote", {"url": str(remote)})
    refused = server.put("/api/remote", {"url": str(tmp_path / "remotes" / "gone.git")})

    assert put.status == 200
    assert (put.json["url"], put.json["pending"], put.json["last"]["ok"], put.json["last"]["sent"]) == (str(remote), False, True, 1)
    assert rf.refs_of(remote) == rf.pushable(store)
    assert refused.status == 409 and refused.json["error"].startswith(rf.NOT_SET) and NO_REPOSITORY in refused.json["error"]
    assert rf.view(server)["url"] == str(remote)


def test_the_servers_stop_ends_a_test_of_a_new_setting_in_flight(start_server, isolated, tmp_path):
    rf.seeded(isolated)
    git = rf.logging_git(tmp_path)
    git.hang()
    server = start_server(git.env, argv=rf.quick(soon=1, test=300))
    asked = threading.Thread(target=lambda: server.put("/api/remote", {"url": str(rf.bare(tmp_path))}), daemon=True)
    asked.start()
    rf.until(lambda: len(git.hung()) >= 2, timeout=SLACK, what="the test push hanging with its child")
    hung = git.hung()[:2]

    begun = time.monotonic()
    server.stop()

    assert time.monotonic() - begun < 20
    assert [runfixtures.gone(pid) for pid in hung] == [True, True]


# ==== what a URL must not be


def test_a_products_origin_is_refused_in_any_case_and_any_spelling_of_its_path(isolated, tmp_path):
    tool = rf.bare(tmp_path, "tool.git")
    linked = tmp_path / "tool-link"
    linked.symlink_to(tool)
    store = rf.seeded(isolated, {"products/3-coducks-own-code.md": sf.product("CoDuck's own code", origin="https://example.test/Ada/CoDuck"), "products/4-a-local-tool.md": sf.product("A local tool", origin=str(tool))})
    refusals = {
        "git@EXAMPLE.test:ada/coduck.git": "3-coducks-own-code",
        "ssh://git@example.test:22/ADA/coduck/": "3-coducks-own-code",
        f"{tool}/.git": "4-a-local-tool",
        f"file://{tool}": "4-a-local-tool",
        str(linked): "4-a-local-tool",
    }

    refused = {url: rf.command(tmp_path, "state", "remote", "set", url, env=rf.configured()) for url in refusals}

    assert {url: sf.outcome(found) for url, found in refused.items()} == {url: (1, "", f"coduck: {PRODUCT_WORDS.format(url, product)}\n") for url, product in refusals.items()}
    assert rf.KEY not in rf.config_of(store)


@pytest.mark.parametrize(
    ("url", "origin", "same"),
    [
        ("https://example.test/ada/coduck", "git@EXAMPLE.test:Ada/CoDuck.git", True),
        ("ssh://git@example.test:2222/ada/coduck/", "https://example.test/ada/coduck.git", True),
        ("https://example.test/ada/coduck", "https://example.test/ada/coduck-state", False),
        ("https://example.test/ada/coduck", "https://other.example.test/ada/coduck", False),
        ("/srv/git/tool.git/", "/srv/git/tool", True),
        ("/srv/git/tool/.git", "file:///srv/git/tool", True),
        ("/srv/git/tool", "https://example.test/srv/git/tool", False),
    ],
)
def test_origins_name_one_repository_by_host_and_path(url, origin, same):
    assert sf.coduck_module("issues").one_repository(url, origin) is same


# ==== what the server pushes


def until_pushes(git: rf.Git, count: int, timeout: float, what: str) -> None:
    rf.until(lambda: len(git.pushes()) >= count, timeout=timeout, what=what)


def test_a_failed_push_is_not_tried_again_but_the_next_change_and_try_again_push(coduck, start_server, isolated, note, tmp_path):
    store = rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    git = rf.logging_git(tmp_path)
    assert rf.command(tmp_path, "state", "remote", "set", remote, env=git.env).status == 0
    server = start_server(git.env, argv=rf.quick(soon=1))
    rf.until_view(server, rf.went, SLACK, "the push at the start")
    rf.declining(remote)

    coduck.ok(tmp_path, "issue", "comment", ISSUE, note("Refused by the remote."))
    told = rf.until_view(server, rf.failed, 1 + SLACK, "the refused push")
    tried = len(git.pushes())
    rf.accepting(remote)
    time.sleep(3)

    assert (len(git.pushes()), rf.view(server)) == (tried, told)
    assert told["last"]["refused"] == [[ISSUE_REF, DECLINED]]
    assert told["pending"] is False

    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "The next change brings what the push before did not")
    rf.landed(remote, store, 1 + SLACK, "the push of the next change")
    rf.until_view(server, rf.went, SLACK, "the push that went through")

    rf.declining(remote)
    server.new_comment("issues", ISSUE, "Refused again.")
    failed = rf.until_view(server, rf.failed, SLACK, "the second refused push")
    rf.accepting(remote)
    again = server.post("/api/remote/push")

    assert (again.status, again.json["url"], again.json["pending"], again.json["last"]) == (200, str(remote), True, failed["last"])
    rf.landed(remote, store, SLACK, "the push of Try again")
    assert rf.until_view(server, rf.went, SLACK, "Try again went through")["pending"] is False


def test_the_view_is_pending_while_the_fetch_before_a_push_of_every_ref_goes(start_server, isolated, tmp_path):
    """Rule 398: a start and a Try again push every ref after their fetch, so that push is about to start while the
    fetch goes, also where every ref stands at its copy already."""
    rf.seeded(isolated)
    git = rf.logging_git(tmp_path)
    assert rf.command(tmp_path, "state", "remote", "set", rf.bare(tmp_path), env=git.env).status == 0
    git.hold("fetch")
    server = start_server(git.env, argv=sync.NO_FETCH_BY_PACE.argv())
    rf.until(lambda: git.held("fetch") == 1, timeout=SLACK, what="the fetch of the start, held")
    at_start = rf.view(server)
    git.release("fetch")
    rf.until_view(server, lambda found: rf.went(found) and not found["pending"], SLACK, "the push of the start")
    pushed = len(git.pushes())
    git.hold("fetch")
    server.post("/api/remote/push").expect_ok()
    rf.until(lambda: git.held("fetch") == 2, timeout=SLACK, what="the fetch of Try again, held")
    on_try_again = rf.view(server)
    git.release("fetch")
    after = rf.until_view(server, lambda found: not found["pending"], SLACK, "the push of Try again")

    assert (at_start["pending"], on_try_again["pending"]) == (True, True)
    assert (after["fetched"]["ok"], after["last"]["ok"]) == (True, True)
    assert len(git.pushes()) > pushed


def test_try_again_without_a_remote_is_refused(server, isolated):
    rf.seeded(isolated)

    refused = server.post("/api/remote/push")

    assert (refused.status, refused.json) == (409, {"error": "the state repository has no remote to push to"})


def test_taking_the_remote_away_stops_a_push_in_flight_and_shows_no_outcome(coduck, start_server, isolated, tmp_path):
    rf.seeded(isolated)
    stuck = rf.bare(tmp_path, "stuck.git")
    assert rf.command(tmp_path, "state", "remote", "set", stuck, env=rf.configured()).status == 0
    git = rf.logging_git(tmp_path)
    git.hang()
    server = start_server(git.env, argv=rf.quick(soon=1, timeout=300))
    rf.until(lambda: len(git.hung()) >= 2, timeout=SLACK, what="the push hanging with its child")
    hung = git.hung()[:2]

    deleted = server.delete("/api/remote")

    assert (deleted.status, rf.of_the_remote(deleted.json)) == (200, rf.NOTHING)
    assert [runfixtures.gone(pid) for pid in hung] == [True, True]
    git.unhang()
    time.sleep(3)
    assert len(git.pushes()) == 1
    assert rf.of_the_remote(rf.view(server)) == rf.NOTHING


def test_an_outcome_for_the_remote_before_never_shows_for_a_new_one(start_server, isolated, tmp_path):
    store = rf.seeded(isolated)
    assert rf.command(tmp_path, "state", "remote", "set", rf.bare(tmp_path, "first.git"), env=rf.configured()).status == 0
    git = rf.logging_git(tmp_path)
    git.hang()
    server = start_server(git.env, argv=rf.quick(soon=1, timeout=300))
    rf.until(lambda: len(git.hung()) >= 2, timeout=SLACK, what="the push to the first remote hanging")
    hung = git.hung()[:2]
    git.unhang()
    second = rf.bare(tmp_path, "second.git")

    put = server.put("/api/remote", {"url": str(second)})
    time.sleep(2)

    assert [runfixtures.gone(pid) for pid in hung] == [True, True]
    assert rf.view(server) == put.json
    assert (put.json["url"], put.json["last"]["ok"]) == (str(second), True)
    assert rf.refs_of(second) == rf.pushable(store)


def test_a_look_that_fails_waits_before_the_next(coduck, start_server, isolated, tmp_path):
    store = rf.seeded(isolated)
    assert rf.command(tmp_path, "state", "remote", "set", rf.bare(tmp_path), env=rf.configured()).status == 0
    git = rf.logging_git(tmp_path)
    start_server(git.env, argv=rf.quick(soon=1))
    rf.until(lambda: len(git.ended()) >= 1, timeout=SLACK, what="the push at the start")
    kept = (store / "config").read_text()
    (store / "config").write_text(kept + "[this is no line of git's\n")
    try:
        counted = len(git.calls())
        time.sleep(3)
        looked = len(git.calls()) - counted
    finally:
        (store / "config").write_text(kept)

    assert 1 <= looked <= 12


def test_a_push_that_leaves_a_process_behind_leaves_nothing_running(coduck, start_server, isolated, tmp_path):
    rf.seeded(isolated)
    assert rf.command(tmp_path, "state", "remote", "set", rf.bare(tmp_path), env=rf.configured()).status == 0
    git = rf.logging_git(tmp_path)
    git.linger()

    server = start_server(git.env, argv=rf.quick(soon=1))

    rf.until(lambda: bool(git.lingered()), timeout=SLACK, what="the push that leaves a child")
    rf.until_view(server, rf.went, SLACK, "the push at the start")
    assert [runfixtures.gone(pid) for pid in git.lingered()] == [True]


# ==== the page


def test_the_notice_band_takes_no_height_with_a_remote(server, example_state, tab):
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("issue-row")).first).to_be_visible()

    assert tab.locator("#ck-notices").evaluate("(el) => el.getBoundingClientRect().height") == 0


def test_try_again_in_the_notice_pushes_now(coduck, start_server, isolated, note, tab, tmp_path):
    store = rf.seeded(isolated)
    remote = rf.bare(tmp_path)
    assert rf.command(tmp_path, "state", "remote", "set", remote, env=rf.configured()).status == 0
    server = start_server(rf.configured(), argv=rf.quick(soon=1))
    rf.until_view(server, rf.went, SLACK, "the push at the start")
    rf.declining(remote)
    coduck.ok(tmp_path, "issue", "comment", ISSUE, note("Refused by the remote."))
    tab.goto(server.url("/issues"))
    notice = tab.locator(cd("remote-notice"))
    expect(notice).to_have_attribute("data-why", "failed", timeout=(1 + 2 * SLACK) * 1000)
    expect(notice).to_contain_text(DECLINED)
    rf.accepting(remote)

    notice.locator(cd("remote-retry")).click()

    expect(notice).to_have_count(0, timeout=(1 + 2 * SLACK) * 1000)
    expect(pf.app_bar(tab).locator(cd("settings-count"))).to_have_attribute("data-n", "0")
    rf.landed(remote, store, SLACK, "the push of Try again")


def test_a_refused_setting_keeps_the_dialog_with_gits_words(server, isolated, tab, tmp_path):
    store = rf.seeded(isolated)
    tab.goto(server.url("/issues"))
    notice = tab.locator(cd("remote-notice"))
    notice.locator(cd("remote-setup")).click()
    box = pf.dialog(tab, "remote")
    gone = str(tmp_path / "remotes" / "gone.git")

    box.locator(cd("field", field="remote")).fill(gone)
    box.locator(cd("dialog-ok")).click()

    expect(box.locator(cd("ck-error"))).to_contain_text(rf.NOT_SET)
    expect(box.locator(cd("ck-error"))).to_contain_text(NO_REPOSITORY)
    expect(box.locator(cd("field", field="remote"))).to_have_value(gone)
    expect(box.locator(cd("remote-testing"))).to_be_hidden()
    assert rf.KEY not in rf.config_of(store)
    expect(notice).to_have_attribute("data-why", "none")


def test_a_removal_that_answers_late_closes_no_other_dialog(coduck, server, isolated, tab, tmp_path):
    rf.seeded(isolated)
    assert rf.command(tmp_path, "state", "remote", "set", rf.bare(tmp_path), env=rf.configured()).status == 0
    held = []
    tab.route("**/api/remote", lambda route: held.append(route) if route.request.method == "DELETE" else route.continue_())
    tab.goto(server.url("/issues"))
    pf.app_bar(tab).locator(cd("settings")).click()
    expect(tab.locator(cd("settings-item", item="remote"))).to_have_attribute("data-state", "set")
    tab.locator(cd("settings-item", item="remote")).click()
    box = pf.dialog(tab, "remote")
    expect(box.locator(cd("remote-remove"))).to_be_visible()
    box.locator(cd("remote-remove")).click()
    pf.until(lambda: bool(held) or (tab.wait_for_timeout(50) is None and bool(held)), timeout=SLACK, what="the removal held")

    tab.keyboard.press("Escape")
    expect(box).to_have_count(0)
    tab.locator("body").press("?")
    shortcuts = pf.dialog(tab, "shortcuts")
    expect(shortcuts).to_be_visible()
    held[0].continue_()

    expect(tab.locator(cd("remote-notice"))).to_have_attribute("data-why", "none", timeout=SLACK * 1000)
    expect(shortcuts).to_be_visible()
