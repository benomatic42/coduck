"""Rule 611: the mirrored thread of an issue in the page. It stands in a block of its own above the other threads of
the comments, which folds as every open thread does and has no Resolve; a message in it that holds no address of its
comment is marked as not synced; a message that an edit changed shows its earlier versions; and the reviewer starts
the mirror in two ways, with a new comment or on a thread that exists, each offered only on an issue that has a
twin while none of its threads is mirrored, and each confirmed as a request with the number of the thread's
messages; through the page's data-cd hooks.

Nothing here reaches a twin: a comment that arrives and an edit of a message are made by comments.act in a process of
the test's own (statefixtures.comments_act), and the address of a comment is a text the tests invent."""

import json
import re

import pytest
from playwright.sync_api import expect

import pagefixtures as pf
import statefixtures as sf
from pagefixtures import cd

ISSUE = "7-the-pond-floods-in-spring"
TITLE = "The pond floods in spring"
FIRST = "The pond floods when the snow melts."
TEXT = f"{FIRST}\nThe path beside it is closed for a week.\n\nA drain would keep the path open."
ISSUE_PATH = f"issues/{ISSUE}.md"
ISSUE_FILE = sf.issue(TITLE, state="todo", text=TEXT, twin="owner/pond#7")
ALONE = "8-the-reeds-grow-too-tall"
PROJECT = "2-the-pond"
FILES = sf.PRODUCTS | {
    ISSUE_PATH: ISSUE_FILE,
    f"issues/{ALONE}.md": sf.issue("The reeds grow too tall", state="todo", text="They hide the heron."),
    f"projects/{PROJECT}.md": sf.project("The pond", issues=[ISSUE], text="Keep the pond and its path."),
}
ADDRESS = "https://example.test/owner/pond/issues/7#comment-41"
OTHER_ADDRESS = "https://example.test/owner/pond/issues/7#comment-42"
LOGIN = "octocat"
EARLIER = "2026-03-01T08:30:00Z"
SYNC = "pond-sync"
COLLAPSED = re.compile(r"\bcollapsed\b")
ADDRESSED = re.compile(r"\baddressed\b")
# The threads of the comments section in the order the page shows them, each with whether it stands in the block of
# the mirrored thread.
SHOWN = """(section) => [...section.querySelectorAll('[data-cd="thread"]')].map((thread) => [thread.dataset.thread, !!thread.closest('[data-cd="mirrored-thread"]')])"""


def expect_above(page, mirrored: str, others: list[str]) -> None:
    """The mirrored thread stands first among the threads of the comments, in its block, and the others after it,
    outside the block, whichever of them was written first."""
    shown = comments(page).evaluate(SHOWN)
    assert shown[0] == [mirrored, True], shown
    assert sorted(shown[1:]) == sorted([tid, False] for tid in others), shown


@pytest.fixture
def state(isolated) -> pf.State:
    """An issue that has a twin, with a text of two paragraphs, an issue without a twin, and a project, in one commit
    on main."""
    return pf.State(sf.state_path(isolated), [sf.seed(isolated, FILES)])


def brought(tmp_path, action: dict) -> dict:
    """What the code that brings in what a twin holds writes into the comments of the issue: a comment that arrives,
    or an edit of a message."""
    done = sf.comments_act(tmp_path, "issue", ISSUE, action, SYNC)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def arrived(tmp_path, body: str, address: str = ADDRESS, at: str = EARLIER) -> dict:
    return brought(tmp_path, {"kind": "receive", "body": body, "author": LOGIN, "at": at, "comment": address})


def comments(page):
    return page.locator(cd("comments"))


def block(page):
    """The block of the mirrored thread."""
    return comments(page).locator(cd("mirrored-thread"))


def thread(page, tid: str):
    return page.locator(cd("thread", thread=tid))


def new_composer(page):
    return comments(page).locator(cd("composer", thread=""))


def message_ids(state: pf.State, tid: str) -> list[str]:
    return [event["id"] for event in sf.comment_threads(state.path, "issues", ISSUE)[tid] if event["type"] == "message"]


def test_the_mirrored_thread_stands_in_a_block_above_the_other_threads_and_folds(server, state, tab, tmp_path):
    first = server.new_comment("issues", ISSUE, "A local thread, written first.")
    mirrored = server.new_comment("issues", ISSUE, "Does it flood every year?", mirrored=True)
    last = server.new_comment("issues", ISSUE, "A local thread, written last.")
    tab.goto(server.url(f"/issues/{ISSUE}"))
    inside = block(tab).locator(cd("thread"))

    expect(block(tab)).to_have_count(1)
    expect(block(tab)).to_have_attribute("data-thread", mirrored)
    expect(block(tab)).to_contain_text("Mirrored thread")
    expect(inside).to_have_count(1)
    expect(inside).to_have_attribute("data-thread", mirrored)
    expect_above(tab, mirrored, [first, last])
    expect(inside.locator(cd("thread-mirrored"))).to_have_text("Mirrored")
    expect(inside.locator(cd("thread-resolve"))).to_have_count(0)
    expect(inside.locator(cd("thread-reply"))).to_have_count(1)
    expect(thread(tab, first).locator(cd("thread-mirrored"))).to_have_count(0)
    expect(thread(tab, first).locator(cd("thread-resolve"))).to_have_count(1)
    expect(comments(tab).locator(cd("comments-head"))).to_contain_text("3 open threads")
    block(tab).screenshot(path=str(tmp_path / "the-mirrored-thread-in-its-block.png"))

    inside.locator(cd("thread-fold-open")).click()

    expect(inside).to_have_class(COLLAPSED)
    expect(inside.locator(cd("message"))).to_have_count(0)
    expect(block(tab)).to_contain_text("Mirrored thread")
    expect(inside.locator(cd("thread-fold-open"))).to_have_attribute("aria-expanded", "false")
    expect_above(tab, mirrored, [first, last])
    block(tab).screenshot(path=str(tmp_path / "the-mirrored-thread-folded.png"))

    inside.locator(cd("thread-fold-open")).click()

    expect(inside).not_to_have_class(COLLAPSED)
    expect(inside.locator(cd("message"))).to_have_count(1)


def test_a_message_without_an_address_shows_as_not_synced(server, state, tab, tmp_path):
    local = server.new_comment("issues", ISSUE, "A local thread.")
    mirrored = server.new_comment("issues", ISSUE, "Does it flood every year?", mirrored=True)
    arrived(tmp_path, "It floods here too.")
    server.comment("issues", ISSUE, "reply", thread=mirrored, body="Then it needs a drain.").expect_ok()
    asked, _, answered = message_ids(state, mirrored)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    said = block(tab).locator(cd("message"))

    # The comment that arrived was written first, so it stands first, and it alone holds an address.
    expect(said).to_have_count(3)
    expect(said.nth(0)).to_contain_text("It floods here too.")
    expect(said.nth(0).locator(cd("person"))).to_have_attribute("data-name", LOGIN)
    expect(said.nth(0).locator(cd("not-synced"))).to_have_count(0)
    expect(said.nth(1).locator(cd("not-synced"))).to_have_text("not synced")
    expect(said.nth(2).locator(cd("not-synced"))).to_have_text("not synced")
    expect(block(tab).locator(cd("mirrored-left"))).to_have_text("2 messages not synced")
    expect(thread(tab, local).locator(cd("not-synced"))).to_have_count(0)
    block(tab).screenshot(path=str(tmp_path / "messages-not-synced.png"))

    brought(tmp_path, {"kind": "edit", "thread": mirrored, "message": asked, "comment": OTHER_ADDRESS})

    expect(block(tab).locator(cd("not-synced"))).to_have_count(1)
    expect(said.nth(1).locator(cd("not-synced"))).to_have_count(0)
    expect(block(tab).locator(cd("mirrored-left"))).to_have_text("1 message not synced")

    brought(tmp_path, {"kind": "edit", "thread": mirrored, "message": answered, "comment": "https://example.test/owner/pond/issues/7#comment-43"})

    expect(block(tab).locator(cd("not-synced"))).to_have_count(0)
    expect(block(tab).locator(cd("mirrored-left"))).to_have_count(0)


def test_the_address_of_a_message_keeps_its_message_when_an_earlier_comment_arrives(server, state, tab, tmp_path):
    mirrored = server.new_comment("issues", ISSUE, "Does it flood every year?", mirrored=True)
    tab.goto(server.url(f"/issues/{ISSUE}/thread/{mirrored}/1"))
    said = block(tab).locator(cd("message"))

    expect(said).to_have_count(1)
    expect(said.nth(0)).to_have_class(ADDRESSED)

    arrived(tmp_path, "It floods here too.")

    # The comment was written before the message here, so it stands above it, and it is the second of the log.
    expect(said).to_have_count(2)
    expect(said.nth(0)).to_contain_text("It floods here too.")
    expect(said.nth(0)).to_have_attribute("data-number", "2")
    expect(said.nth(1)).to_have_attribute("data-number", "1")
    expect(said.nth(1)).to_have_class(ADDRESSED)
    expect(said.nth(0)).not_to_have_class(ADDRESSED)
    assert said.locator(cd("message-link")).evaluate_all("(links) => links.map((link) => link.getAttribute('href'))") == [f"/issues/{ISSUE}/thread/{mirrored}/{n}" for n in (2, 1)]

    tab.goto(server.url(f"/issues/{ISSUE}/thread/{mirrored}/2"))

    expect(said).to_have_count(2)
    expect(said.nth(0)).to_have_class(ADDRESSED)
    expect(said.nth(1)).not_to_have_class(ADDRESSED)


def test_a_comment_that_arrives_with_an_earlier_time_marks_the_folded_thread_as_new_and_waiting(server, state, tab, tmp_path):
    mirrored = server.new_comment("issues", ISSUE, "Does it flood every year?", mirrored=True)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    inside = block(tab).locator(cd("thread"))

    expect(inside).to_have_attribute("data-thread", mirrored)
    expect(inside.locator(cd("thread-waiting"))).to_have_count(0)
    inside.locator(cd("thread-fold-open")).click()
    expect(inside).to_have_class(COLLAPSED)
    expect(inside.locator(cd("thread-new"))).to_have_count(0)

    arrived(tmp_path, "It floods here too.")

    # It came in last, whatever its time: the thread waits on the reader, and its folded row says there is news.
    expect(inside.locator(cd("thread-new"))).to_have_count(1)
    expect(inside.locator(cd("thread-waiting"))).to_have_text("waiting for you")
    expect(inside).to_have_class(COLLAPSED)


def test_a_message_that_was_edited_shows_its_earlier_versions(server, state, tab, tmp_path):
    mirrored = arrived(tmp_path, "It floods here to.")["thread"]
    (message,) = message_ids(state, mirrored)
    brought(tmp_path, {"kind": "edit", "thread": mirrored, "message": message, "body": "It floods here too."})
    brought(tmp_path, {"kind": "edit", "thread": mirrored, "message": message, "body": "It floods here too, every spring."})
    plain = arrived(tmp_path, "Ours has a drain.", OTHER_ADDRESS, "2026-03-02T09:45:00Z")
    tab.goto(server.url(f"/issues/{ISSUE}"))
    said = block(tab).locator(cd("message"))
    edited = said.nth(0).locator(cd("message-versions"))

    assert plain["thread"] == mirrored
    expect(said).to_have_count(2)
    expect(said.nth(0)).to_contain_text("It floods here too, every spring.")
    expect(edited.locator(cd("versions-toggle"))).to_have_text("Edited: 2 earlier versions")
    expect(edited.locator(cd("versions-toggle"))).to_have_attribute("aria-expanded", "false")
    expect(edited.locator(cd("message-version"))).to_have_count(0)
    expect(said.nth(1).locator(cd("message-versions"))).to_have_count(0)

    edited.locator(cd("versions-toggle")).click()

    expect(edited.locator(cd("versions-toggle"))).to_have_attribute("aria-expanded", "true")
    expect(edited.locator(cd("message-version"))).to_have_count(2)
    expect(edited.locator(cd("message-version")).nth(0)).to_contain_text("It floods here to.")
    expect(edited.locator(cd("message-version")).nth(1)).to_contain_text("It floods here too.")
    block(tab).screenshot(path=str(tmp_path / "the-earlier-versions-of-a-message.png"))

    brought(tmp_path, {"kind": "edit", "thread": mirrored, "message": message, "body": "It floods here too, each spring."})

    # The page follows an edit made behind it, and keeps the versions unfolded.
    expect(edited.locator(cd("versions-toggle"))).to_have_text("Edited: 3 earlier versions")
    expect(edited.locator(cd("message-version"))).to_have_count(3)

    edited.locator(cd("versions-toggle")).click()

    expect(edited.locator(cd("message-version"))).to_have_count(0)


def test_a_new_comment_starts_the_mirrored_thread_and_the_page_confirms_the_request(server, state, tab, tmp_path):
    server.new_comment("issues", ISSUE, "A local thread.")
    tab.goto(server.url(f"/issues/{ISSUE}"))
    composer = new_composer(tab)
    tick = composer.locator(cd("mirror-new"))

    expect(tick).to_have_count(1)
    expect(tick).not_to_be_checked()
    expect(composer).to_contain_text("Mirror this thread")
    expect(block(tab)).to_have_count(0)

    composer.locator(cd("cmp-text")).fill("Does it flood every year?")
    tick.check()
    composer.screenshot(path=str(tmp_path / "a-new-comment-that-starts-the-mirror.png"))
    composer.locator(cd("cmp-submit")).click()

    expect(pf.toast(tab).locator(cd("mirror-confirm"))).to_have_text("requested this thread (1 message) to be mirrored")
    expect(block(tab)).to_have_count(1)
    expect(block(tab).locator(cd("message"))).to_have_count(1)
    expect(block(tab).locator(cd("message"))).to_contain_text("Does it flood every year?")
    expect(block(tab).locator(cd("not-synced"))).to_have_count(1)
    expect(composer.locator(cd("cmp-text"))).to_have_value("")
    # An issue has one mirrored thread, so the page offers no second.
    expect(tab.locator(cd("mirror-new"))).to_have_count(0)
    expect(tab.locator(cd("mirror-thread"))).to_have_count(0)
    threads = sf.comment_threads(state.path, "issues", ISSUE)
    started = sf.thread_with(threads, "Does it flood every year?")
    expect(block(tab)).to_have_attribute("data-thread", started)
    assert sf.untimed(threads[started]) == [
        {"type": "open", "author": pf.REVIEWER, "role": "reviewer"},
        {"type": "mirror", "author": pf.REVIEWER, "role": "reviewer"},
        {"type": "message", "author": pf.REVIEWER, "role": "reviewer", "body": "Does it flood every year?"},
    ]

    composer.locator(cd("cmp-text")).fill("And the reeds?")
    composer.locator(cd("cmp-submit")).click()

    expect(pf.toast(tab)).to_have_text(f"the comments ref of issue {ISSUE}: a new comment")
    expect(block(tab)).to_have_count(1)
    assert [event["type"] for event in sf.comment_threads(state.path, "issues", ISSUE)[sf.thread_with(sf.comment_threads(state.path, "issues", ISSUE), "And the reeds?")]] == ["open", "message"]


def test_a_comment_posted_without_the_tick_starts_no_mirrored_thread(server, state, tab):
    tab.goto(server.url(f"/issues/{ISSUE}"))
    composer = new_composer(tab)

    composer.locator(cd("cmp-text")).fill("A local thread.")
    composer.locator(cd("cmp-submit")).click()

    expect(pf.toast(tab)).to_have_text(f"the comments ref of issue {ISSUE}: a new comment")
    expect(comments(tab).locator(cd("thread"))).to_have_count(1)
    expect(block(tab)).to_have_count(0)
    expect(composer.locator(cd("mirror-new"))).to_have_count(1)
    (events,) = sf.comment_threads(state.path, "issues", ISSUE).values()
    assert [event["type"] for event in events] == ["open", "message"]


def test_a_tick_stays_when_a_mirrored_thread_appears_and_its_post_is_refused_in_the_servers_words(server, state, tab, tmp_path):
    tab.goto(server.url(f"/issues/{ISSUE}"))
    composer = new_composer(tab)
    tick = composer.locator(cd("mirror-new"))
    composer.locator(cd("cmp-text")).fill("Does it flood every year?")
    tick.check()

    mirrored = arrived(tmp_path, "It floods here too.")["thread"]

    # The reader asked for the mirror, so the page keeps the tick and sends it: the server says why it does not land.
    expect(block(tab)).to_have_attribute("data-thread", mirrored)
    expect(tick).to_be_checked()
    composer.locator(cd("cmp-submit")).click()

    expect(composer.locator(cd("cmp-error"))).to_have_text(f"thread {mirrored} of issue {ISSUE} is mirrored already, and an issue has one mirrored thread")
    expect(composer.locator(cd("cmp-text"))).to_have_value("Does it flood every year?")
    expect(tick).to_be_checked()
    assert list(sf.comment_threads(state.path, "issues", ISSUE)) == [mirrored]

    tick.uncheck()
    composer.locator(cd("cmp-submit")).click()

    expect(pf.toast(tab)).to_have_text(f"the comments ref of issue {ISSUE}: a new comment")
    expect(composer.locator(cd("cmp-text"))).to_have_value("")
    expect(tab.locator(cd("mirror-new"))).to_have_count(0)
    local = sf.thread_with(sf.comment_threads(state.path, "issues", ISSUE), "Does it flood every year?")
    assert [event["type"] for event in sf.comment_threads(state.path, "issues", ISSUE)[local]] == ["open", "message"]
    expect_above(tab, mirrored, [local])


def test_a_thread_that_exists_is_mirrored_and_the_page_confirms_the_request(server, coduck, note, state, tab, tmp_path):
    main = sf.head(state.path)
    blob = sf.git_bytes(state.path, "rev-parse", f"{main}:{ISSUE_PATH}").decode().strip()
    whole = server.new_comment("issues", ISSUE, "Does it flood every year?")
    coduck.ok(tmp_path, "issue", "reply", "7", whole, note("Every year since the dam."))
    server.comment("issues", ISSUE, "reply", thread=whole, body="Then it needs a drain.").expect_ok()
    on_lines = server.new_comment("issues", ISSUE, "Which path?", anchor={"startLine": 8, "endLine": 8, "blob": blob}, quote="The path beside it")
    resolved = server.new_comment("issues", ISSUE, "Is the dam old?")
    server.comment("issues", ISSUE, "resolve", thread=resolved).expect_ok()
    tab.goto(server.url(f"/issues/{ISSUE}"))
    mark = thread(tab, whole).locator(cd("mirror-thread"))

    expect(mark).to_have_text("Mirror")
    expect(thread(tab, on_lines).locator(cd("thread-resolve"))).to_have_count(1)
    expect(thread(tab, on_lines).locator(cd("mirror-thread"))).to_have_count(0)
    thread(tab, resolved).locator(cd("thread-fold")).click()
    expect(thread(tab, resolved).locator(cd("thread-reopen"))).to_have_count(1)
    expect(thread(tab, resolved).locator(cd("mirror-thread"))).to_have_count(0)
    expect(block(tab)).to_have_count(0)
    thread(tab, whole).screenshot(path=str(tmp_path / "a-thread-that-can-be-mirrored.png"))

    mark.click()

    expect(pf.toast(tab).locator(cd("mirror-confirm"))).to_have_text("requested this thread (3 messages) to be mirrored")
    expect(block(tab)).to_have_attribute("data-thread", whole)
    expect(block(tab).locator(cd("message"))).to_have_count(3)
    expect(block(tab).locator(cd("not-synced"))).to_have_count(3)
    expect(block(tab).locator(cd("thread-resolve"))).to_have_count(0)
    expect(tab.locator(cd("mirror-thread"))).to_have_count(0)
    expect(tab.locator(cd("mirror-new"))).to_have_count(0)
    events = sf.comment_threads(state.path, "issues", ISSUE)[whole]
    assert sf.untimed(events[-1:]) == [{"type": "mirror", "author": pf.REVIEWER, "role": "reviewer"}]
    tab.locator(cd("comments")).screenshot(path=str(tmp_path / "the-comments-with-the-mirrored-thread.png"))


def test_the_mirror_is_offered_only_on_an_issue_that_has_a_twin(server, state, tab):
    server.new_comment("issues", ALONE, "Do they hide the heron?")
    server.new_comment("projects", PROJECT, "Who keeps the path?")

    tab.goto(server.url(f"/issues/{ALONE}"))
    expect(comments(tab).locator(cd("thread"))).to_have_count(1)
    expect(comments(tab).locator(cd("thread-resolve"))).to_have_count(1)
    expect(tab.locator(cd("mirror-new"))).to_have_count(0)
    expect(tab.locator(cd("mirror-thread"))).to_have_count(0)

    tab.goto(server.url(f"/projects/{PROJECT}?tab=brief"))
    expect(comments(tab).locator(cd("thread"))).to_have_count(1)
    expect(comments(tab).locator(cd("thread-resolve"))).to_have_count(1)
    expect(tab.locator(cd("mirror-new"))).to_have_count(0)
    expect(tab.locator(cd("mirror-thread"))).to_have_count(0)


def test_a_reply_in_the_mirrored_thread_of_an_issue_that_lost_its_twin_is_refused_with_its_words_kept(server, state, tab):
    mirrored = server.new_comment("issues", ISSUE, "Does it flood every year?", mirrored=True)
    local = server.new_comment("issues", ISSUE, "A local thread.")
    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(block(tab)).to_have_count(1)
    state.commit({ISSUE_PATH: sf.issue(TITLE, state="todo", text=TEXT)})

    block(tab).locator(cd("thread-reply")).click()
    composer = block(tab).locator(cd("composer"))
    composer.locator(cd("cmp-text")).fill("Every year since the dam.")
    composer.locator(cd("cmp-submit")).click()

    expect(composer.locator(cd("cmp-error"))).to_have_text(f"issue {ISSUE} has no twin, so its mirrored thread {mirrored} takes no message")
    expect(composer.locator(cd("cmp-text"))).to_have_value("Every year since the dam.")
    # The thread keeps its place, its mark and its messages, and no thread beside it can take the mark.
    expect(block(tab)).to_have_attribute("data-thread", mirrored)
    expect(block(tab).locator(cd("message"))).to_have_count(1)
    expect(thread(tab, local).locator(cd("mirror-thread"))).to_have_count(0)
    assert [event["type"] for event in sf.comment_threads(state.path, "issues", ISSUE)[mirrored]] == ["open", "mirror", "message"]
