"""Rules 487 to 489 beyond the oracle. A write of one click on a review's page says Sending and is off through every
redraw while it goes, and so is the Reopen that a redraw puts in its place once another read saw the write land, so
that a second click meant for Resolve does nothing; after the draw that shows the write, the new control works, and
a refusal frees it. A review's write, and the read of the review after it, that get no answer within 20 seconds say
so and free the page's queue. A fetch of the remote branch alone reaches an open review. The review's version is
read one request at a time. A write of a thing that waits for its answer counts toward a lost watch."""

import json
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

import gitfixtures as g
import landingcases as lc
import latencypage as lp
import pagefixtures as pf
import relationpage as rel
import reviewpage as rp
import statefixtures as sf
import syncfixtures as sync
from outputcases import block
from pagefixtures import cd
from runfixtures import keyed, run_environment, standin_duckdb, standin_uv

QUESTION = "Is this line still needed?"
REFUSED = "the state repository could not be read"
NO_ANSWER = "the server did not answer within 20 seconds"
BODY = "Seen at once, see https://example.test/notes for the timings."
ISSUE = "41-the-watch-asks-twice-a-second"
FILES = sf.REVIEWED | {f"issues/{ISSUE}.md": sf.issue("The watch asks twice a second", state="todo", text="The page asks the watch twice a second.")}
# Rule 488: a request the server does not answer fails after 20 seconds, here with a moment more.
LIMIT_MS = 20_500
# Rule 487: a move of the remote branch moves no signal and shows by the review's own read every three seconds, here
# with the slack a loaded machine needs.
BRANCH_WITHIN_MS = 8_000
SHOWN_MS = 500


@pytest.fixture
def quiet(isolated) -> pf.State:
    """The product of the repos of the tests and one issue in a state repository with no remote, so that no push
    moves the watch."""
    return pf.State(sf.state_path(isolated), [sf.seed(isolated, FILES, remote=False)])


def thread_on_files(tab, server, repo, coduck, note):
    """A review with one thread on a line of doc.md, opened on Files changed in Direct mode; answers its name, the
    thread's id, the thread, and its two controls Resolve and Reopen."""
    name = rp.opened(coduck, repo.worktree, note)
    tid = server.new_thread(name, path="doc.md", side="new", lines=(21, 21), commit=g.head(repo.worktree), body=QUESTION)
    rp.files_tab(tab, server, name, direct_mode=True)
    thread = tab.locator(cd("thread", thread=tid))
    expect(thread).to_be_visible()
    return name, tid, thread, thread.locator(f'[data-act="resolve"][data-id="{tid}"]'), thread.locator(f'[data-act="reopen"][data-id="{tid}"]')


def posts_to(tab, path: str) -> list[str]:
    sent: list[str] = []
    tab.on("request", lambda request: sent.append(request.url) if request.method == "POST" and urlsplit(request.url).path == path else None)
    return sent


def expect_pressed(control) -> None:
    expect(control).to_have_attribute("data-state", "sending")
    expect(control).to_be_disabled()
    expect(control).to_have_text("Sending")


def expect_free(control, words: str) -> None:
    expect(control).not_to_have_attribute("data-state", "sending")
    expect(control).to_be_enabled()
    expect(control).to_have_text(words)


def test_a_resolve_on_its_way_stays_pressed_through_a_redraw_that_shows_reopen(repo, coduck, note, quiet, server, tab):
    name, tid, thread, resolve, reopen = thread_on_files(tab, server, repo, coduck, note)
    route = f"{server.at(name)}/actions"
    sent = posts_to(tab, route)
    answer = pf.late(tab, lambda method, url: method == "POST" and urlsplit(url).path == route, count=1)

    resolve.click()
    rp.pumped(tab, lambda: len(answer.held) == 1, what="the resolve written, its answer held")
    expect_pressed(resolve)
    resolve.click(force=True)

    # A change of main makes the page read the review again, which draws the thread resolved, and folded, while the
    # answer waits; opened, it shows Reopen where Resolve stood.
    server.post("/api/issues", {"title": "Drawn again meanwhile", "product": sf.REVIEWED_PRODUCT}).expect_ok()
    expect(resolve).to_have_count(0)
    thread.locator("[data-act=toggle-thread]").click()
    expect_pressed(reopen)
    reopen.click(force=True)
    tab.wait_for_timeout(600)

    assert len(sent) == 1, sent
    assert server.thread(name, tid)["state"] == "resolved"

    answer.deliver()

    expect_free(reopen, "Reopen")
    reopen.click()
    expect_free(resolve, "Resolve")
    assert len(sent) == 2, sent
    assert server.thread(name, tid)["state"] == "open"


def test_a_refused_resolve_frees_its_control(repo, coduck, note, quiet, server, tab):
    name, tid, _, resolve, reopen = thread_on_files(tab, server, repo, coduck, note)
    route = f"{server.at(name)}/actions"
    rp.failed(tab, "POST", route, error=REFUSED)
    held = rp.held(tab, "POST", route)

    resolve.click()
    rp.pumped(tab, lambda: held.seen == 1, what="the resolve on its way")
    expect_pressed(resolve)
    held.release()

    expect(rp.say(tab, REFUSED)).to_be_visible()
    expect_free(resolve, "Resolve")
    expect(reopen).to_have_count(0)
    assert server.thread(name, tid)["state"] == "open"


# ==== rule 488: a write of a review, or the read after it, that gets no answer


def conversation_box(tab, server, repo, coduck, note):
    """A review opened in Direct mode with the page's clock installed; answers its name, the composer of the
    conversation, its field and its button."""
    tab.clock.install()
    name = rp.opened(coduck, repo.worktree, note)
    tab.goto(rp.address(server, name))
    expect(rp.head(tab)).to_have_attribute("data-name", name)
    rp.direct(tab)
    box = tab.locator('[data-cd=composer][data-key="conv"]')
    return name, box, box.locator("textarea"), box.locator(cd("composer-submit"))


def test_a_reply_that_gets_no_answer_says_so_after_twenty_seconds_and_the_next_write_goes(repo, coduck, note, quiet, server, tab):
    name, box, field, button = conversation_box(tab, server, repo, coduck, note)
    field.fill(BODY)
    post = rp.held(tab, "POST", f"{server.at(name)}/actions")
    button.click()
    rp.pumped(tab, lambda: post.seen == 1, what="the reply on its way")
    expect(box).to_have_attribute("data-state", "sending")

    tab.clock.run_for(LIMIT_MS)

    expect(box).to_contain_text(NO_ANSWER)
    expect(box).not_to_have_attribute("data-state", "sending")
    expect(field).to_have_value(BODY)
    expect(button).to_be_enabled()
    expect(button).to_have_text("Comment")
    button.click()
    expect(rp.conversation(tab).locator(cd("message"), has_text=BODY)).to_have_count(1)
    expect(field).to_have_value("")


def test_a_reply_whose_read_after_gets_no_answer_frees_its_composer(repo, coduck, note, quiet, server, tab):
    name, box, field, button = conversation_box(tab, server, repo, coduck, note)
    field.fill(BODY)
    route = f"{server.at(name)}/actions"
    seen = {"posted": False}

    def matches(method: str, url: str) -> bool:
        path = urlsplit(url).path
        if method == "POST" and path == route:
            seen["posted"] = True
        return seen["posted"] and method == "GET" and path == server.at(name)

    read = pf.hold(tab, matches)
    button.click()
    rp.pumped(tab, lambda: read.seen == 1, what="the read after the reply, held")
    expect(box).to_have_attribute("data-state", "sending")

    tab.clock.run_for(LIMIT_MS)

    expect(box).not_to_have_attribute("data-state", "sending")
    expect(button).to_have_text("Comment")
    expect(field).to_have_value("")
    expect(rp.say(tab, "could not refresh")).to_be_visible()
    tab.clock.run_for(3_500)
    expect(rp.conversation(tab).locator(cd("message"), has_text=BODY)).to_have_count(1)


# ==== rule 487: a fetch of the remote branch alone reaches an open review


def test_a_fetch_of_the_remote_branch_alone_refuses_done_on_an_open_review(repo, coduck, note, server, tab):
    sync.tracking(repo)
    name = rp.opened(coduck, repo.worktree, note)
    head = g.head(repo.worktree)
    g.pushed(repo.worktree)
    done = tab.locator(cd("finish")).locator(cd("done"))
    tab.goto(rp.address(server, name))
    expect(done).to_be_enabled()

    rel.remote_branch_at(repo.root, head, 2)

    assert server.review(name)["refusals"]["done"] == lc.DONE_BEHIND_WORDS
    expect(done).to_be_disabled(timeout=BRANCH_WITHIN_MS)
    expect(tab.locator(cd("finish")).locator(cd("done-refused"))).to_contain_text(rel.refusal(lc.DONE_BEHIND_WORDS))


# ==== rule 487: the review's version is read one request at a time


def test_the_reviews_version_is_read_one_request_at_a_time(repo, coduck, note, quiet, server, tab):
    asked = lp.asked(tab)
    name = rp.opened(coduck, repo.worktree, note)
    tab.goto(rp.address(server, name))
    expect(rp.head(tab)).to_have_attribute("data-name", name)
    version = f"{server.at(name)}/version"
    lp.next_answer(tab, version)
    held = rp.held(tab, "GET", version)
    server.act_ok(name, "direct", "reply", thread="conversation", body="The first of two replies.")
    rp.pumped(tab, lambda: held.seen == 1, timeout=15, what="a read of the version held")
    start = asked.count(version)
    server.act_ok(name, "direct", "reply", thread="conversation", body="The second of two replies.")
    # The watch hears the second reply, and the read of every three seconds comes, while the first read waits.
    tab.wait_for_timeout(3_500)
    during = asked.count(version) - start

    held.release()

    expect(rp.conversation(tab).locator(cd("message"), has_text="The second of two replies.")).to_have_count(1)
    assert during == 0, f"{during} more reads of the version while one waited for its answer"


# ==== rule 489: a write of a thing that waits counts toward a lost watch


def test_a_write_that_waits_for_its_answer_shows_the_mark_of_a_lost_watch(quiet, server, tab):
    tab.clock.install()
    asked = lp.asked(tab)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    section = tab.locator(cd("comments", kind="issue", name=ISSUE))
    field = section.locator(cd("composer", key="new")).locator(cd("cmp-text"))
    expect(field).to_have_value("")
    field.fill(BODY)
    lp.pause(tab, asked)
    lp.steps(tab, asked, 2)
    mark = pf.app_bar(tab).locator(cd("watch-lost"))
    post = rp.held(tab, "POST", f"/api/issues/{ISSUE}/comments")

    field.press("Meta+Enter")
    rp.pumped(tab, lambda: post.seen == 1, what="the comment on its way")
    lp.steps(tab, asked, 12, SHOWN_MS)

    expect(mark).to_be_visible()
    post.release()
    lp.steps(tab, asked, 2, SHOWN_MS)
    expect(mark).to_have_count(0)
    expect(section.locator(cd("thread"), has_text=BODY)).to_have_count(1)


# ==== rule 487: a write's version, where the watch's read after it failed, is taken for the digest it belongs to


def test_a_star_whose_watch_read_fails_tells_no_move_of_main_on_the_next_poll(quiet, server, tab):
    tab.clock.install()
    asked = lp.asked(tab)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    section = tab.locator(cd("comments", kind="issue", name=ISSUE))
    expect(section.locator(cd("composer", key="new")).locator(cd("cmp-text"))).to_have_value("")
    star = tab.locator(cd("head")).locator(cd("star", kind="issue", name=ISSUE))
    expect(star).to_have_attribute("aria-pressed", "false")
    lp.pause(tab, asked)
    lp.steps(tab, asked, 2)
    seen = {"put": False}

    def matches(method: str, url: str) -> bool:
        path = urlsplit(url).path
        if method == "PUT" and path.startswith("/api/pins/stars/"):
            seen["put"] = True
            return False
        return seen["put"] and method == "GET" and path == lp.WATCH

    failed = pf.fail(tab, matches)
    star.click()
    # The page's clock stands, so the draw that follows the write runs when the clock moves on by a moment.
    rp.pumped(tab, lambda: len(failed) == 1, what="the watch's read after the star failed")

    def drawn() -> bool:
        lp.step(tab, asked, 1)
        return star.get_attribute("aria-pressed") == "true"

    pf.until(drawn, what="the star drawn once the page took the failed read")
    reads = asked.count(f"/api/issues/{ISSUE}")

    lp.steps(tab, asked, 4, SHOWN_MS)

    assert len(failed) == 1
    assert asked.count(f"/api/issues/{ISSUE}") == reads, "a poll after the star read the issue again as if main had moved"


# ==== rule 488 beside the runs: a request of a run keeps its own limit, or none


def run_page(tab, start_server, isolated, tmp_path, coduck, repo, note):
    """A review whose conversation's composer holds a block that runs, shown in its Preview tab, on a server that
    runs code with stand-ins; answers the review's name, the block and the file whose making ends its run."""
    standin_duckdb(isolated.home / ".duckdb" / "cli" / "1.5.6" / "duckdb", "1.5.6")
    name = rp.opened(coduck, repo.worktree, note)
    server = start_server(run_environment(tmp_path, path=(standin_uv(tmp_path / "uv-bin"),)))
    tab.add_init_script(f"localStorage.setItem('coduck.key', {json.dumps(keyed()['X-Coduck-Key'])})")
    tab.clock.install()
    tab.goto(rp.address(server, name))
    expect(rp.head(tab)).to_have_attribute("data-name", name)
    go = tmp_path / "go"
    composer = tab.locator('[data-cd=composer][data-key="conv"]')
    composer.locator("textarea").fill(block("sql run", f"echo held\nwait for {go}"))
    composer.locator('[data-act=cmp-tab][data-tab="preview"]').click()
    return name, composer.locator("[data-cd=runnable]"), go


def test_a_read_of_a_run_that_gets_no_answer_ends_at_its_own_six_seconds(repo, coduck, start_server, note, isolated, tmp_path, tab):
    _, shown, go = run_page(tab, start_server, isolated, tmp_path, coduck, repo, note)
    shown.locator("[data-cd=run-block]").click()
    expect(shown.locator("[data-cd=run-lines]")).to_have_text("held")

    asked: list[str] = []
    tab.route("**/api/runs/*", lambda route: asked.append(route.request.url))
    # The page's clock stands from here, so that only the clock moved on ends a read, never the time the test waits.
    tab.clock.pause_at(tab.evaluate("Date.now()") / 1000 + 1)
    tab.clock.run_for(13_000)

    expect(shown.locator("[data-cd=run-unanswered]")).to_contain_text("The server does not answer (no answer within 6 s)", timeout=5_000)
    assert len(asked) >= 2, "the read that got no answer was not asked again"
    tab.unroute("**/api/runs/*")
    tab.clock.resume()
    go.touch()
    expect(shown.locator("[data-cd=output-text]")).to_have_text("held", timeout=20_000)


def test_a_start_of_a_run_answered_after_twenty_seconds_is_waited_for(repo, coduck, start_server, note, isolated, tmp_path, tab):
    name, shown, go = run_page(tab, start_server, isolated, tmp_path, coduck, repo, note)
    held: list = []

    def hold(route) -> None:
        if route.request.method == "POST":
            held.append((route, route.fetch()))
        else:
            route.continue_()

    tab.route(f"**/api/reviews/{name}/runs", hold)
    shown.locator("[data-cd=run-block]").click()
    rp.pumped(tab, lambda: len(held) == 1, what="the start sent, its answer held")

    tab.clock.run_for(21_000)

    expect(shown.locator("[data-cd=run-unanswered]")).to_contain_text("The server has not answered the start yet")
    expect(shown.locator("[data-cd=run-row]")).to_have_attribute("data-phase", "starting")
    ((route, answer),) = held
    route.fulfill(response=answer)
    expect(shown.locator("[data-cd=run-lines]")).to_have_text("held")
    go.touch()
    expect(shown.locator("[data-cd=output-text]")).to_have_text("held", timeout=20_000)


# ==== rule 488: a toast that speaks of what the read after a write shows waits for a read that succeeded


def test_record_this_head_whose_read_after_fails_says_only_that_the_head_was_recorded(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note)
    old = g.head(repo.worktree)
    g.commit_on_main(repo, {"extra.txt": "extra\n"}, "Add an unrelated file")
    g.rebase(repo.worktree)
    assert server.review(name)["relation"] == "diverged"
    tab.goto(rp.address(server, name))
    button = tab.locator(cd("record-head"))
    expect(button).to_have_text("Record this head")
    seen = {"posted": False}

    def matches(method: str, url: str) -> bool:
        path = urlsplit(url).path
        if method == "POST" and path == f"{server.at(name)}/head":
            seen["posted"] = True
            return False
        return seen["posted"] and method == "GET" and path == server.at(name)

    failed = pf.fail(tab, matches, error=REFUSED)
    button.click()

    expect(rp.say(tab, "The head is recorded")).to_be_visible()
    assert len(failed) == 1
    expect(tab.get_by_text(f"The review reads {old[:7]} now.")).to_have_count(0)
