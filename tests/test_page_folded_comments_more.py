"""A resolved thread of the comments on an issue or a project folds to one row, as a resolved thread of a review does,
wherever it shows: under a passage of the text, in the comments section, in the inbox's preview and on the tab Brief.
A click on the row, or Enter or Space on it, unfolds it in place and folds it again, and what the reader unfolded
stays so until the page loads again, through every read of the comments. Resolve folds a thread at once and Open
again shows it; the address of a thread or of a comment in it shows it unfolded; a thread whose reply box is open
never folds, and opening, typing in, posting from or cancelling a reply box keeps its thread unfolded after, so a
resolve by another writer folds only a thread the reader left alone; the reader's own Resolve closes an empty reply
box and folds, and leaves one that holds words open; and the counts, what the command prints, what is stored and a
review's own folded row stay as they were. An open thread folds from its chat icon, which shows the arrow of a fold
under the pointer or the keyboard's focus, to a row of its own, which unfolds it; a comment that comes in leaves it
folded, its row counting it and marked new as a review marks a thread with news, its address unfolds it, a thread
whose reply box is open offers no fold, and the fold writes nothing and lasts until the page loads again."""

import re
from dataclasses import dataclass

import pytest
from playwright.sync_api import expect

import gitfixtures as g
import latencypage as lp
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

ISSUE = "71-the-export-drops-empty-rows"
ISSUE_FIRST = "The export to a spreadsheet leaves out every row whose cells are all empty."
ISSUE_LAST = "Keep the empty rows, or say in the header how many were left out."
INBOXED = "72-a-sheet-loses-its-header"
INBOXED_FIRST = "A sheet exported twice loses the row of its header."
INBOXED_LAST = "The second export starts at the first row of data."
NEXT = "73-a-sheet-loses-its-footer"
LONG = "74-a-long-export-report"
LONG_PARAGRAPHS = [f"Paragraph {n} of a report on exports, long enough that the page folds it above its comments." for n in range(1, 41)]
PROJECT = "6-exports-that-keep-everything"
BRIEF_FIRST = "Every export keeps what the table holds, empty rows among it."
BRIEF_LAST = "The header of an export names the table and when it was taken."
FILES = sf.PRODUCTS | {
    f"issues/{ISSUE}.md": sf.issue("The export drops empty rows", state="todo", text=f"{ISSUE_FIRST}\n\n{ISSUE_LAST}"),
    f"issues/{INBOXED}.md": sf.issue("A sheet loses its header", text=f"{INBOXED_FIRST}\n\n{INBOXED_LAST}"),
    f"issues/{NEXT}.md": sf.issue("A sheet loses its footer", text="A sheet exported twice loses the row of its footer."),
    f"issues/{LONG}.md": sf.issue("A long export report", state="todo", text="\n\n".join(LONG_PARAGRAPHS)),
    f"projects/{PROJECT}.md": sf.project("Exports that keep everything", text=f"{BRIEF_FIRST}\n\n{BRIEF_LAST}"),
}
WATCH = "/api/state/watch"
ASKED = "Which tables have empty rows at all?"
ANSWERED = "The tables of a survey, where a person skipped a page."
COLLAPSED = re.compile(r"\bcollapsed\b")


@dataclass(frozen=True)
class Place:
    address: str
    folder: str
    name: str
    # The words of the paragraph a thread on lines quotes, or None for a thread on the whole thing.
    words: str | None = None

    @property
    def kind(self) -> str:
        return "issue" if self.folder == "issues" else "project"


ON_ISSUE = Place(f"/issues/{ISSUE}", "issues", ISSUE)
ON_LONG = Place(f"/issues/{LONG}", "issues", LONG, LONG_PARAGRAPHS[2])
IN_INBOX = Place(f"/inbox?group=off&issue={INBOXED}", "issues", INBOXED)
ON_BRIEF = Place(f"/projects/{PROJECT}?tab=brief", "projects", PROJECT)
WHERE = {
    "the comments section of an issue": ON_ISSUE,
    "under a passage of an issue": Place(ON_ISSUE.address, "issues", ISSUE, ISSUE_FIRST),
    "the comments section of the inbox's preview": IN_INBOX,
    "under a passage of the inbox's preview": Place(IN_INBOX.address, "issues", INBOXED, INBOXED_FIRST),
    "the conversation of the tab Brief": ON_BRIEF,
    "under a passage of the tab Brief": Place(ON_BRIEF.address, "projects", PROJECT, BRIEF_FIRST),
}
PAGES = {"an issue's page": ON_ISSUE, "the inbox's preview": IN_INBOX, "the tab Brief": ON_BRIEF}

# The form of an element as drawn: its tag, its classes, the styles that make how it looks, and the same of each
# element in it. Left out are the room the row keeps at its right, which a review's row keeps for Copy link, and the
# gap inside a label, which the comments drew a pixel narrower before their threads folded.
DRAWN = r"""(el) => {
  const looks = ["display", "align-items", "gap", "padding-top", "padding-bottom", "padding-left", "border-radius", "border-bottom-width", "background-color", "color", "font-size", "font-weight", "cursor", "white-space", "text-overflow"];
  const form = (n, inner) => {
    const style = getComputedStyle(n);
    return [n.tagName, [...n.classList].sort().join(" "), looks.filter((p) => !inner || p !== "gap").map((p) => style.getPropertyValue(p)), [...n.children].map((c) => form(c, true))];
  };
  return form(el, false);
}"""


@pytest.fixture
def state(isolated) -> pf.State:
    """An issue with a text of two paragraphs, two issues in the inbox, one of two paragraphs, an issue whose text is
    long enough to fold, and a project with a brief of two paragraphs, in one commit on main."""
    return pf.State(sf.state_path(isolated), [sf.seed(isolated, FILES)])


def thread(page, tid: str):
    return page.locator(cd("thread", thread=tid))


def fold_of(page, tid: str):
    """The row of a resolved thread, the control that folds and unfolds it."""
    return thread(page, tid).locator(cd("thread-fold"))


def comments(page, place: Place):
    return page.locator(cd("comments", kind=place.kind, name=place.name))


def expect_folded(page, tid: str) -> None:
    expect(thread(page, tid)).to_have_attribute("data-state", "resolved")
    expect(thread(page, tid)).to_have_class(COLLAPSED)
    expect(fold_of(page, tid)).to_have_attribute("aria-expanded", "false")
    expect(thread(page, tid).locator(cd("message"))).to_have_count(0)
    expect(thread(page, tid).locator(cd("thread-reopen"))).to_have_count(0)


def expect_unfolded(page, tid: str, messages: int) -> None:
    expect(thread(page, tid)).to_have_attribute("data-state", "resolved")
    expect(thread(page, tid)).not_to_have_class(COLLAPSED)
    expect(fold_of(page, tid)).to_have_attribute("aria-expanded", "true")
    expect(thread(page, tid).locator(cd("message"))).to_have_count(messages)
    expect(thread(page, tid).locator(cd("thread-reopen"))).to_be_visible()


def line_of(place: Place, words: str) -> int:
    lines = FILES[f"{place.folder}/{place.name}.md"].split("\n")
    return next(n for n, line in enumerate(lines, start=1) if words in line)


def asked(state: pf.State, server, coduck, note, tmp_path, place: Place, resolved: bool = True) -> str:
    """A thread of two comments on the place, the reviewer's question and the agent's answer, on the paragraph of the
    place's words when it names some, resolved by the reviewer unless told otherwise; answers its id."""
    on = {}
    if place.words is not None:
        line = line_of(place, place.words)
        blob = g.git(state.path, "rev-parse", f"{state.version}:{place.folder}/{place.name}.md").strip()
        on = {"lines": (line, line), "blob": blob, "quote": " ".join(place.words.split()[:4])}
    tid = server.new_comment(place.folder, place.name, ASKED, **on)
    coduck.ok(tmp_path, place.kind, "reply", place.name, tid, note(ANSWERED))
    if resolved:
        server.comment(place.folder, place.name, "resolve", thread=tid).expect_ok()
    return tid


def opened(page, server, place: Place) -> None:
    page.goto(server.url(place.address))
    expect(comments(page, place).locator(cd("comments-head"))).not_to_contain_text("none yet")


def read_again(server, place: Place, words: str) -> str:
    """A comment another writer starts on the thing, which makes the page read the comments again; answers its id."""
    return server.new_comment(place.folder, place.name, words)


@pytest.mark.parametrize("where", WHERE)
def test_a_resolved_thread_shows_folded_to_one_row(where, state, server, coduck, note, tmp_path, tab):
    place = WHERE[where]
    tid = asked(state, server, coduck, note, tmp_path, place)
    still = asked(state, server, coduck, note, tmp_path, Place(place.address, place.folder, place.name), resolved=False)
    opened(tab, server, place)

    expect_folded(tab, tid)
    row = fold_of(tab, tid)
    for words in ("Resolved", pf.REVIEWER, ASKED, "2 comments"):
        expect(row).to_contain_text(words)
    expect(row).not_to_contain_text(ANSWERED)
    on_the_whole = thread(tab, tid).locator("xpath=ancestor::*[@data-cd='comments']")
    expect(on_the_whole).to_have_count(0 if place.words else 1)
    if place.words:
        expect(row.locator(cd("thread-quote"))).to_contain_text(" ".join(place.words.split()[:4]))
    expect(thread(tab, still)).to_have_attribute("data-state", "open")
    expect(thread(tab, still).locator(cd("message"))).to_have_count(2)
    expect(fold_of(tab, still)).to_have_count(0)


def test_the_folded_row_is_drawn_as_on_a_review(repo, coduck, server, state, tab, note, tmp_path):
    name = coduck.opened(coduck(repo.worktree, "review", "new", "-p", sf.REVIEWED_PRODUCT, note(g.DESCRIPTION)))
    # A thread of the reviewer alone, so that no message of the agent is new on the review and marks its row.
    on_file = server.new_thread(name, path="calc.py", side="new", lines=(13, 13), commit=g.head(repo.worktree), body=ASKED)
    server.act_ok(name, "direct", "resolve", thread=on_file)
    tid = asked(state, server, coduck, note, tmp_path, ON_ISSUE)
    on_review = rp.thread(tab, on_file)
    review_row = on_review.locator("button.th-head")
    tab.goto(rp.address(server, name))
    rp.tab_button(tab, "files").click()
    expect(on_review).to_have_class(COLLAPSED)
    expect(review_row).to_have_attribute("aria-expanded", "false")
    drawn = review_row.evaluate(DRAWN)
    arrow = review_row.locator("svg").first.evaluate("(el) => el.outerHTML")

    opened(tab, server, ON_ISSUE)

    expect_folded(tab, tid)
    assert fold_of(tab, tid).evaluate(DRAWN) == drawn
    assert fold_of(tab, tid).locator("svg").first.evaluate("(el) => el.outerHTML") == arrow
    assert sorted(thread(tab, tid).evaluate("(el) => [...el.classList]")) == sorted(["thread", "comments-thread", "resolved", "collapsed"])


@pytest.mark.parametrize("where", ["the comments section of an issue", "under a passage of an issue", "the comments section of the inbox's preview", "the conversation of the tab Brief"])
def test_a_click_enter_and_space_unfold_in_place_and_fold_again(where, state, server, coduck, note, tmp_path, tab):
    place = WHERE[where]
    tid = asked(state, server, coduck, note, tmp_path, place)
    row = fold_of(tab, tid)
    opened(tab, server, place)
    expect_folded(tab, tid)
    top = thread(tab, tid).bounding_box()
    assert top is not None

    row.click()

    expect_unfolded(tab, tid, 2)
    expect(thread(tab, tid).locator(cd("message", number="2"))).to_contain_text(ANSWERED)
    assert (thread(tab, tid).bounding_box() or {})["y"] == top["y"]
    expect(row).to_be_focused()

    row.click()

    expect_folded(tab, tid)
    expect(row).to_be_focused()

    row.press("Enter")

    expect_unfolded(tab, tid, 2)
    expect(row).to_be_focused()

    row.press("Enter")

    expect_folded(tab, tid)

    row.press(" ")

    expect_unfolded(tab, tid, 2)

    row.press(" ")

    expect_folded(tab, tid)
    row.click()
    expect_unfolded(tab, tid, 2)

    later = read_again(server, place, "Does an empty column stay as well?")

    expect(thread(tab, later)).to_be_visible()
    expect_unfolded(tab, tid, 2)


@pytest.mark.parametrize("where", PAGES)
def test_resolve_folds_at_once_and_open_again_shows_the_thread(where, state, server, coduck, note, tmp_path, tab):
    place = PAGES[where]
    tid = asked(state, server, coduck, note, tmp_path, place, resolved=False)
    opened(tab, server, place)
    expect(thread(tab, tid).locator(cd("message"))).to_have_count(2)
    expect(fold_of(tab, tid)).to_have_count(0)

    thread(tab, tid).locator(cd("thread-resolve")).click()

    expect_folded(tab, tid)
    expect(pf.toast(tab)).to_have_text(f"the comments ref of {place.kind} {place.name}: thread resolved")

    fold_of(tab, tid).click()
    expect_unfolded(tab, tid, 2)
    thread(tab, tid).locator(cd("thread-reopen")).click()

    expect(thread(tab, tid)).to_have_attribute("data-state", "open")
    expect(pf.toast(tab)).to_have_text(f"the comments ref of {place.kind} {place.name}: thread opened again")
    expect(thread(tab, tid).locator(cd("message"))).to_have_count(2)
    expect(thread(tab, tid).locator(cd("thread-resolve"))).to_be_visible()
    expect(fold_of(tab, tid)).to_have_count(0)

    thread(tab, tid).locator(cd("thread-resolve")).click()

    expect_folded(tab, tid)


def test_the_address_of_a_resolved_thread_or_of_a_comment_in_it_shows_it_unfolded(state, server, coduck, note, tmp_path, tab):
    tid = asked(state, server, coduck, note, tmp_path, ON_ISSUE)
    other = asked(state, server, coduck, note, tmp_path, ON_ISSUE)
    on_brief = asked(state, server, coduck, note, tmp_path, ON_BRIEF)

    for address, number in ((f"/issues/{ISSUE}/thread/{tid}", None), (f"/issues/{ISSUE}/thread/{tid}/2", 2)):
        tab.goto(server.url(address))

        expect_unfolded(tab, tid, 2)
        marked = thread(tab, tid) if number is None else thread(tab, tid).locator(cd("message", number=str(number)))
        expect(marked).to_have_class(re.compile(r"\baddressed\b"))
        expect_folded(tab, other)

    tab.keyboard.press("Shift")
    expect(tab.locator(".addressed")).to_have_count(0)
    later = read_again(server, ON_ISSUE, "Does an empty column stay as well?")

    expect(thread(tab, later)).to_be_visible()
    expect_unfolded(tab, tid, 2)
    expect_folded(tab, other)

    fold_of(tab, tid).click()

    expect_folded(tab, tid)

    tab.goto(server.url(f"/projects/{PROJECT}/thread/{on_brief}/1"))

    expect(tab.locator(cd("project-tab", tab="brief"))).to_have_attribute("aria-selected", "true")
    expect_unfolded(tab, on_brief, 2)
    expect(thread(tab, on_brief).locator(cd("message", number="1"))).to_have_class(re.compile(r"\baddressed\b"))


@pytest.mark.parametrize("where", PAGES)
def test_a_resolve_by_another_writer_folds_only_what_the_reader_left_alone(where, state, server, coduck, note, tmp_path, tab):
    place = PAGES[where]
    left = asked(state, server, coduck, note, tmp_path, place, resolved=False)
    unfolded = asked(state, server, coduck, note, tmp_path, place)
    typed = asked(state, server, coduck, note, tmp_path, place, resolved=False)
    reply = thread(tab, typed).locator(cd("composer", thread=typed)).locator(cd("cmp-text"))
    opened(tab, server, place)
    expect_folded(tab, unfolded)
    fold_of(tab, unfolded).click()
    expect_unfolded(tab, unfolded, 2)
    coduck.ok(tmp_path, place.kind, "reopen", place.name, unfolded)
    expect(thread(tab, unfolded)).to_have_attribute("data-state", "open")
    thread(tab, typed).locator(cd("thread-reply")).click()
    reply.press_sequentially("Both, as long as the table holds them")
    reply.evaluate("(el) => el.setSelectionRange(5, 9)")

    for tid in (left, unfolded, typed):
        coduck.ok(tmp_path, place.kind, "resolve", place.name, tid)

    expect_folded(tab, left)
    expect_unfolded(tab, unfolded, 2)
    expect(thread(tab, typed)).to_have_attribute("data-state", "resolved")
    expect(thread(tab, typed)).not_to_have_class(COLLAPSED)
    expect(thread(tab, typed).locator(cd("message"))).to_have_count(2)
    expect(reply).to_have_value("Both, as long as the table holds them")
    expect(reply).to_be_focused()
    assert reply.evaluate("(el) => [el.selectionStart, el.selectionEnd]") == [5, 9]

    reply.press_sequentially(".")
    thread(tab, typed).locator(cd("composer", thread=typed)).locator(cd("cmp-submit")).click()

    expect(thread(tab, typed).locator(cd("message"))).to_have_count(3)
    expect_unfolded(tab, typed, 3)
    later = read_again(server, place, "Does an empty column stay as well?")
    expect(thread(tab, later)).to_be_visible()
    expect_folded(tab, left)
    expect_unfolded(tab, unfolded, 2)
    expect_unfolded(tab, typed, 3)


def test_after_a_reload_a_thread_resolved_meanwhile_folds_unless_a_reply_kept_for_the_tab_holds_words(state, server, coduck, note, tmp_path, tab):
    bare = asked(state, server, coduck, note, tmp_path, ON_ISSUE, resolved=False)
    tid = asked(state, server, coduck, note, tmp_path, ON_ISSUE, resolved=False)
    reply = thread(tab, tid).locator(cd("composer", thread=tid)).locator(cd("cmp-text"))
    opened(tab, server, ON_ISSUE)
    thread(tab, tid).locator(cd("thread-reply")).click()
    reply.fill("Half a reply, kept for the tab.")
    for which in (bare, tid):
        coduck.ok(tmp_path, "issue", "resolve", ISSUE, which)

    tab.reload()

    expect_folded(tab, bare)
    expect(thread(tab, tid)).to_have_attribute("data-state", "resolved")
    expect(thread(tab, tid)).not_to_have_class(COLLAPSED)
    expect(reply).to_have_value("Half a reply, kept for the tab.")
    expect(thread(tab, tid).locator(cd("message"))).to_have_count(2)


def test_folding_changes_no_count_nothing_the_command_prints_and_nothing_stored(state, server, coduck, note, tmp_path, tab):
    shown = {}
    for place in (ON_ISSUE, ON_BRIEF):
        asked(state, server, coduck, note, tmp_path, place, resolved=False)
        shown[place.name] = asked(state, server, coduck, note, tmp_path, place)
    printed = {place.name: coduck.ok(tmp_path, place.kind, "comments", place.name).out for place in (ON_ISSUE, ON_BRIEF)}
    tips = {place.name: sf.comment_tip(state.path, place.folder, place.name) for place in (ON_ISSUE, ON_BRIEF)}
    main = state.version
    writes: list[str] = []
    tab.on("request", lambda request: writes.append(request.url) if request.method != "GET" else None)

    for place in (ON_ISSUE, ON_BRIEF):
        tid = shown[place.name]
        opened(tab, server, place)
        head = comments(tab, place).locator(cd("comments-head"))
        expect(head).to_contain_text("1 open thread, 1 resolved")
        before = head.inner_text()
        brief = tab.locator(cd("project-tab", tab="brief"))
        if place is ON_BRIEF:
            expect(brief).to_have_attribute("data-n", "1")

        fold_of(tab, tid).click()
        expect_unfolded(tab, tid, 2)
        assert head.inner_text() == before
        fold_of(tab, tid).click()
        expect_folded(tab, tid)

        assert head.inner_text() == before
        if place is ON_BRIEF:
            expect(brief).to_have_attribute("data-n", "1")
    # A write a fold started would have gone out before the page's next poll of the watch is answered.
    lp.next_answer(tab, WATCH)

    assert writes == []
    assert state.version == main
    assert {place.name: sf.comment_tip(state.path, place.folder, place.name) for place in (ON_ISSUE, ON_BRIEF)} == tips
    assert {place.name: coduck.ok(tmp_path, place.kind, "comments", place.name).out for place in (ON_ISSUE, ON_BRIEF)} == printed
    assert all(ASKED in out and ANSWERED in out for out in printed.values())


def reply_box(page, tid: str):
    return thread(page, tid).locator(cd("composer", thread=tid))


def field_of(page, tid: str):
    return reply_box(page, tid).locator(cd("cmp-text"))


def expect_kept_open(page, tid: str, messages: int, words: str) -> None:
    """A resolved thread shown unfolded with its reply box open, holding the words, and with no fold to offer."""
    expect(thread(page, tid)).to_have_attribute("data-state", "resolved")
    expect(thread(page, tid)).not_to_have_class(COLLAPSED)
    expect(fold_of(page, tid)).to_have_count(0)
    expect(thread(page, tid).locator(cd("message"))).to_have_count(messages)
    expect(field_of(page, tid)).to_be_visible()
    expect(field_of(page, tid)).to_have_value(words)


@pytest.mark.parametrize("where", PAGES)
def test_an_open_reply_box_keeps_its_thread_unfolded_when_another_writer_resolves(where, state, server, coduck, note, tmp_path, tab):
    place = PAGES[where]
    opened_only = asked(state, server, coduck, note, tmp_path, place, resolved=False)
    typing = asked(state, server, coduck, note, tmp_path, place, resolved=False)
    main = state.version
    opened(tab, server, place)
    thread(tab, opened_only).locator(cd("thread-reply")).click()
    thread(tab, typing).locator(cd("thread-reply")).click()
    expect(field_of(tab, typing)).to_be_focused()

    for tid in (opened_only, typing):
        coduck.ok(tmp_path, place.kind, "resolve", place.name, tid)

    for tid in (opened_only, typing):
        expect_kept_open(tab, tid, 2, "")
    expect(field_of(tab, typing)).to_be_focused()
    # Typed where the focus is: in the inbox, the key a reaching the page would accept the issue.
    tab.keyboard.type("a fix landed")
    expect(field_of(tab, typing)).to_have_value("a fix landed")
    expect(field_of(tab, opened_only)).to_have_value("")

    for tid in (opened_only, typing):
        reply_box(tab, tid).locator(cd("cmp-cancel")).click()
        expect_unfolded(tab, tid, 2)
    if place is IN_INBOX:
        expect(tab.locator(cd("inbox-row", name=INBOXED))).to_be_visible()
    assert state.version == main


def test_no_reply_box_is_ever_hidden_so_the_fold_of_a_long_text_comes_back(state, server, coduck, note, tmp_path, tab):
    tid = asked(state, server, coduck, note, tmp_path, ON_LONG, resolved=False)
    text_fold = tab.locator(cd("text")).locator(cd("text-fold"))
    opened(tab, server, ON_LONG)
    text_fold.click()
    expect(text_fold).to_have_attribute("aria-expanded", "true")
    thread(tab, tid).locator(cd("thread-reply")).click()
    expect(field_of(tab, tid)).to_be_focused()
    expect(text_fold).to_have_count(0)

    coduck.ok(tmp_path, "issue", "resolve", LONG, tid)

    expect_kept_open(tab, tid, 2, "")
    expect(text_fold).to_have_count(0)

    reply_box(tab, tid).locator(cd("cmp-cancel")).click()

    expect_unfolded(tab, tid, 2)
    expect(text_fold).to_have_count(1)

    fold_of(tab, tid).click()

    expect_folded(tab, tid)
    expect(text_fold).to_have_count(1)


@pytest.mark.parametrize("then", ["posted", "cancelled"])
@pytest.mark.parametrize("where", PAGES)
def test_the_readers_own_resolve_keeps_a_reply_that_holds_words_and_its_thread_unfolded_after(where, then, state, server, coduck, note, tmp_path, tab):
    place = PAGES[where]
    tid = asked(state, server, coduck, note, tmp_path, place, resolved=False)
    opened(tab, server, place)
    thread(tab, tid).locator(cd("thread-reply")).click()
    field_of(tab, tid).fill("Done, see the fix.")

    thread(tab, tid).locator(cd("thread-resolve")).click()

    expect(pf.toast(tab)).to_have_text(f"the comments ref of {place.kind} {place.name}: thread resolved")
    expect_kept_open(tab, tid, 2, "Done, see the fix.")

    if then == "posted":
        reply_box(tab, tid).locator(cd("cmp-submit")).click()
        expect_unfolded(tab, tid, 3)
        expect(thread(tab, tid).locator(cd("message", number="3"))).to_contain_text("Done, see the fix.")
    else:
        reply_box(tab, tid).locator(cd("cmp-cancel")).click()
        expect_unfolded(tab, tid, 2)
    expect(reply_box(tab, tid)).to_have_count(0)

    fold_of(tab, tid).click()

    expect_folded(tab, tid)


def test_a_reply_kept_through_a_reload_keeps_its_resolved_thread_unfolded_once_posted_or_cancelled(state, server, coduck, note, tmp_path, tab):
    posted = asked(state, server, coduck, note, tmp_path, ON_ISSUE, resolved=False)
    cancelled = asked(state, server, coduck, note, tmp_path, ON_ISSUE, resolved=False)
    opened(tab, server, ON_ISSUE)
    for tid in (posted, cancelled):
        thread(tab, tid).locator(cd("thread-reply")).click()
        field_of(tab, tid).fill(f"Half a reply, kept for {tid}.")
    for tid in (posted, cancelled):
        coduck.ok(tmp_path, "issue", "resolve", ISSUE, tid)
        expect(thread(tab, tid)).to_have_attribute("data-state", "resolved")

    tab.reload()

    for tid in (posted, cancelled):
        expect_kept_open(tab, tid, 2, f"Half a reply, kept for {tid}.")
    reply_box(tab, posted).locator(cd("cmp-submit")).click()
    reply_box(tab, cancelled).locator(cd("cmp-cancel")).click()

    expect_unfolded(tab, posted, 3)
    expect_unfolded(tab, cancelled, 2)


@pytest.mark.parametrize("where", PAGES)
def test_the_readers_own_resolve_closes_an_empty_reply_box_and_folds_at_once(where, state, server, coduck, note, tmp_path, tab):
    place = PAGES[where]
    tid = asked(state, server, coduck, note, tmp_path, place, resolved=False)
    opened(tab, server, place)
    thread(tab, tid).locator(cd("thread-reply")).click()
    expect(field_of(tab, tid)).to_be_focused()

    thread(tab, tid).locator(cd("thread-resolve")).click()

    expect_folded(tab, tid)
    expect(pf.toast(tab)).to_have_text(f"the comments ref of {place.kind} {place.name}: thread resolved")

    fold_of(tab, tid).click()

    expect_unfolded(tab, tid, 2)
    expect(reply_box(tab, tid)).to_have_count(0)

    thread(tab, tid).locator(cd("thread-reopen")).click()

    expect(thread(tab, tid)).to_have_attribute("data-state", "open")
    expect(thread(tab, tid).locator(cd("thread-reply"))).to_be_visible()
    expect(reply_box(tab, tid)).to_have_count(0)


def test_an_unfold_lasts_until_the_page_loads_again(state, server, coduck, note, tmp_path, tab):
    in_inbox = asked(state, server, coduck, note, tmp_path, IN_INBOX)
    on_next = asked(state, server, coduck, note, tmp_path, Place(f"/inbox?group=off&issue={NEXT}", "issues", NEXT))
    on_brief = asked(state, server, coduck, note, tmp_path, ON_BRIEF)
    opened(tab, server, IN_INBOX)
    fold_of(tab, in_inbox).click()
    expect_unfolded(tab, in_inbox, 2)

    tab.locator(cd("inbox-row", name=NEXT)).click()
    expect_folded(tab, on_next)
    tab.locator(cd("inbox-row", name=INBOXED)).click()

    expect_unfolded(tab, in_inbox, 2)

    tab.reload()

    expect_folded(tab, in_inbox)

    opened(tab, server, ON_BRIEF)
    fold_of(tab, on_brief).click()
    expect_unfolded(tab, on_brief, 2)
    tab.locator(cd("project-tab", tab="board")).click()
    expect(thread(tab, on_brief)).to_have_count(0)
    tab.locator(cd("project-tab", tab="brief")).click()

    expect_unfolded(tab, on_brief, 2)

    tab.reload()

    expect_folded(tab, on_brief)


# ==== an open thread folds from its chat icon


def icon_of(page, tid: str):
    """The chat icon of an open thread, the control that folds it, and its folded row, which unfolds it."""
    return thread(page, tid).locator(cd("thread-fold-open"))


ARROW = "M4 6l4 4 4-4"


def shown_icon(page, tid: str) -> str:
    """What the chat icon of an open thread shows: the arrow of a fold, the same as a folded row's, or the chat icon."""
    return icon_of(page, tid).evaluate(f"(b) => [...b.children].filter((c) => getComputedStyle(c).display !== 'none').map((c) => c.innerHTML.includes('{ARROW}') ? 'arrow' : c.className).join(' ')")


@pytest.mark.parametrize("where", WHERE)
def test_an_open_threads_chat_icon_turns_into_a_fold_and_folds_it(where, state, server, coduck, note, tmp_path, tab):
    place = WHERE[where]
    tid = asked(state, server, coduck, note, tmp_path, place, resolved=False)
    opened(tab, server, place)
    icon = icon_of(tab, tid)
    expect(icon).to_have_attribute("aria-expanded", "true")
    expect(fold_of(tab, tid)).to_have_count(0)
    assert shown_icon(tab, tid) == "comments-fi-talk"
    size = "(b) => [b.getBoundingClientRect().width, b.getBoundingClientRect().height]"
    assert icon.evaluate(size) == [16, 16]
    icon.hover()
    pf.until(lambda: shown_icon(tab, tid) == "arrow", what="the arrow of a fold under the pointer")
    assert icon.evaluate(size) == [16, 16]
    # The arrow is the one a folded row draws.
    assert icon.locator(".comments-fi-fold svg").get_attribute("width") == "16"

    icon.click()

    expect(thread(tab, tid)).to_have_attribute("data-state", "open")
    expect(thread(tab, tid)).to_have_class(COLLAPSED)
    row = icon_of(tab, tid)
    expect(row).to_have_attribute("aria-expanded", "false")
    expect(thread(tab, tid).locator(cd("message"))).to_have_count(0)
    for words in (pf.REVIEWER, ASKED, "2 comments"):
        expect(row).to_contain_text(words)
    expect(row).not_to_contain_text("Resolved")

    row.click()

    expect(thread(tab, tid)).not_to_have_class(COLLAPSED)
    expect(thread(tab, tid).locator(cd("message"))).to_have_count(2)
    expect(thread(tab, tid).locator(cd("thread-resolve"))).to_be_visible()


def test_the_keyboard_folds_an_open_thread_and_shows_the_arrow_on_focus(state, server, coduck, note, tmp_path, tab):
    tid = asked(state, server, coduck, note, tmp_path, ON_ISSUE, resolved=False)
    opened(tab, server, ON_ISSUE)
    icon = icon_of(tab, tid)
    icon.focus()
    tab.keyboard.press("Tab")
    tab.keyboard.press("Shift+Tab")
    pf.until(lambda: shown_icon(tab, tid) == "arrow", what="the arrow of a fold under the keyboard's focus")
    tab.keyboard.press("Enter")
    expect(thread(tab, tid)).to_have_class(COLLAPSED)
    # The focus stays on the control, the folded row now, through the redraw.
    expect(icon_of(tab, tid)).to_be_focused()
    tab.keyboard.press("Space")
    expect(thread(tab, tid)).not_to_have_class(COLLAPSED)
    expect(icon_of(tab, tid)).to_be_focused()
    expect(icon_of(tab, tid)).to_have_attribute("aria-label", re.compile(r"^Fold the thread on "))


def test_a_folded_open_thread_stays_folded_when_a_comment_comes_and_its_address_unfolds_it(state, server, coduck, note, tmp_path, tab):
    tid = asked(state, server, coduck, note, tmp_path, ON_ISSUE, resolved=False)
    opened(tab, server, ON_ISSUE)
    icon_of(tab, tid).click()
    expect(thread(tab, tid)).to_have_class(COLLAPSED)
    expect(icon_of(tab, tid).locator(cd("thread-new"))).to_have_count(0)

    coduck.ok(tmp_path, "issue", "reply", ISSUE, tid, note("A third comment while it is folded."))

    expect(icon_of(tab, tid)).to_contain_text("3 comments")
    expect(thread(tab, tid)).to_have_class(COLLAPSED)
    expect(icon_of(tab, tid)).to_contain_text("waiting for you")
    expect(icon_of(tab, tid).locator(cd("thread-new"))).to_have_count(1)
    # Unfolded and folded again, it holds nothing new.
    icon_of(tab, tid).click()
    expect(thread(tab, tid)).not_to_have_class(COLLAPSED)
    icon_of(tab, tid).click()
    expect(thread(tab, tid)).to_have_class(COLLAPSED)
    expect(icon_of(tab, tid).locator(cd("thread-new"))).to_have_count(0)

    tab.goto(server.url(f"/issues/{ISSUE}/thread/{tid}"))
    expect(thread(tab, tid)).not_to_have_class(COLLAPSED)
    expect(thread(tab, tid).locator(cd("message"))).to_have_count(3)


def test_an_open_thread_with_its_reply_box_open_offers_no_fold(state, server, coduck, note, tmp_path, tab):
    tid = asked(state, server, coduck, note, tmp_path, ON_ISSUE, resolved=False)
    opened(tab, server, ON_ISSUE)
    thread(tab, tid).locator(cd("thread-reply")).click()
    expect(field_of(tab, tid)).to_be_visible()
    expect(icon_of(tab, tid)).to_have_count(0)
    reply_box(tab, tid).locator(cd("cmp-cancel")).click()
    expect(icon_of(tab, tid)).to_have_count(1)


def test_a_fold_of_an_open_thread_writes_nothing_and_lasts_until_the_page_loads_again(state, server, coduck, note, tmp_path, tab):
    tid = asked(state, server, coduck, note, tmp_path, ON_BRIEF, resolved=False)
    before = server.comments(ON_BRIEF.folder, ON_BRIEF.name)
    opened(tab, server, ON_BRIEF)
    icon_of(tab, tid).click()
    expect(thread(tab, tid)).to_have_class(COLLAPSED)
    tab.locator(cd("project-tab", tab="board")).click()
    tab.locator(cd("project-tab", tab="brief")).click()
    expect(thread(tab, tid)).to_have_class(COLLAPSED)
    assert server.comments(ON_BRIEF.folder, ON_BRIEF.name) == before
    tab.reload()
    expect(thread(tab, tid)).not_to_have_class(COLLAPSED)


def test_the_readers_last_fold_or_unfold_wins_across_a_resolve_and_a_reopen(state, server, coduck, note, tmp_path, tab):
    tid = asked(state, server, coduck, note, tmp_path, ON_ISSUE, resolved=False)
    tab.goto(server.url(f"/issues/{ISSUE}/thread/{tid}"))
    expect(thread(tab, tid).locator(cd("message"))).to_have_count(2)
    # Opened from its address, and so unfolded once resolved, the thread folded from its icon stays folded.
    icon_of(tab, tid).click()
    expect(thread(tab, tid)).to_have_class(COLLAPSED)
    server.comment("issues", ISSUE, "resolve", thread=tid).expect_ok()
    expect_folded(tab, tid)
    # Unfolded as a resolved thread, Open again shows it unfolded.
    fold_of(tab, tid).click()
    expect_unfolded(tab, tid, 2)
    thread(tab, tid).locator(cd("thread-reopen")).click()
    expect(thread(tab, tid)).to_have_attribute("data-state", "open")
    expect(thread(tab, tid)).not_to_have_class(COLLAPSED)
    expect(thread(tab, tid).locator(cd("message"))).to_have_count(2)


def test_only_a_comment_of_the_agents_side_marks_a_folded_open_thread(state, server, coduck, note, tmp_path, tab):
    tid = asked(state, server, coduck, note, tmp_path, ON_ISSUE, resolved=False)
    opened(tab, server, ON_ISSUE)
    icon_of(tab, tid).click()
    expect(thread(tab, tid)).to_have_class(COLLAPSED)
    server.comment("issues", ISSUE, "reply", thread=tid, body="The reviewer's own word, from another tab.").expect_ok()
    expect(icon_of(tab, tid)).to_contain_text("3 comments")
    expect(icon_of(tab, tid).locator(cd("thread-new"))).to_have_count(0)
    coduck.ok(tmp_path, "issue", "reply", ISSUE, tid, note("The agent's word."))
    expect(icon_of(tab, tid)).to_contain_text("4 comments")
    expect(icon_of(tab, tid).locator(cd("thread-new"))).to_have_count(1)


def test_a_fold_of_an_open_thread_in_the_inbox_lasts_while_another_issue_shows(state, server, coduck, note, tmp_path, tab):
    tid = asked(state, server, coduck, note, tmp_path, IN_INBOX, resolved=False)
    asked(state, server, coduck, note, tmp_path, Place(f"/inbox?group=off&issue={NEXT}", "issues", NEXT), resolved=False)
    opened(tab, server, IN_INBOX)
    icon_of(tab, tid).click()
    expect(thread(tab, tid)).to_have_class(COLLAPSED)
    tab.locator(cd("inbox-row", name=NEXT)).click()
    expect(thread(tab, tid)).to_have_count(0)
    coduck.ok(tmp_path, "issue", "reply", INBOXED, tid, note("The agent's word while another issue shows."))
    tab.locator(cd("inbox-row", name=INBOXED)).click()
    expect(thread(tab, tid)).to_have_class(COLLAPSED)
    expect(icon_of(tab, tid)).to_contain_text("3 comments")
    expect(icon_of(tab, tid).locator(cd("thread-new"))).to_have_count(1)


def test_an_unfold_of_a_folded_open_thread_holds_when_it_is_resolved_elsewhere(state, server, coduck, note, tmp_path, tab):
    tid = asked(state, server, coduck, note, tmp_path, ON_ISSUE, resolved=False)
    opened(tab, server, ON_ISSUE)
    icon_of(tab, tid).click()
    expect(thread(tab, tid)).to_have_class(COLLAPSED)
    icon_of(tab, tid).click()
    expect(thread(tab, tid)).not_to_have_class(COLLAPSED)

    server.comment("issues", ISSUE, "resolve", thread=tid).expect_ok()

    expect_unfolded(tab, tid, 2)


def test_a_fold_of_a_resolved_thread_holds_when_it_is_reopened_elsewhere(state, server, coduck, note, tmp_path, tab):
    tid = asked(state, server, coduck, note, tmp_path, ON_ISSUE)
    opened(tab, server, ON_ISSUE)
    fold_of(tab, tid).click()
    expect_unfolded(tab, tid, 2)
    fold_of(tab, tid).click()
    expect_folded(tab, tid)

    coduck.ok(tmp_path, "issue", "reopen", ISSUE, tid)

    expect(thread(tab, tid)).to_have_attribute("data-state", "open")
    expect(thread(tab, tid)).to_have_class(COLLAPSED)
    expect(icon_of(tab, tid)).to_have_attribute("aria-expanded", "false")


def test_the_head_of_an_open_thread_stays_in_place_when_its_reply_box_opens(state, server, coduck, note, tmp_path, tab):
    tid = asked(state, server, coduck, note, tmp_path, ON_ISSUE, resolved=False)
    opened(tab, server, ON_ISSUE)
    # What follows the icon in a head: the place the thread is on, or the quote of a passage being commented.
    left = "(el) => el.querySelector('.th-head > :is(.comments-foldicon, .comments-icon)').nextElementSibling.getBoundingClientRect().left"
    before = thread(tab, tid).evaluate(left)

    thread(tab, tid).locator(cd("thread-reply")).click()

    expect(reply_box(tab, tid)).to_be_visible()
    assert abs(thread(tab, tid).evaluate(left) - before) < 0.5
    # The head of a comment being written on a passage stands in line with it.
    tab.locator(cd("text")).locator(cd("passage-comment")).first.click(force=True)
    expect(tab.locator(cd("passage"))).to_be_visible()
    assert abs(tab.locator(cd("passage")).evaluate(left) - tab.locator(cd("passage")).evaluate("(el) => el.querySelector('.th-head').getBoundingClientRect().left") - (before - thread(tab, tid).evaluate("(el) => el.querySelector('.th-head').getBoundingClientRect().left"))) < 0.5

