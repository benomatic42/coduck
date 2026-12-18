"""A link to a thread of an issue or a project, or to a comment in it, by its address on this server, root relative or
in full, is a link to that thread wherever a text of a thing holds it: on the page of that thing a plain click moves
to the thread in place, marking it as its address does, and Back comes back; on another page it opens the thread's
address. The inbox's preview of an issue is no page of that issue, so a link there opens the address."""

import re

from playwright.sync_api import expect

import pagefixtures as pf
import statefixtures as sf
from pagefixtures import cd

ISSUE = "81-the-sync-drops-a-label"
OTHER = "82-the-sync-drops-a-field"
PROJECT = "7-a-sync-that-keeps-everything"
FILES = sf.PRODUCTS | {
    f"issues/{ISSUE}.md": sf.issue("The sync drops a label", state="todo", text="A label set on one side is gone on the other."),
    f"issues/{OTHER}.md": sf.issue("The sync drops a field", state="todo", text="A field set on one side is gone on the other."),
    f"projects/{PROJECT}.md": sf.project("A sync that keeps everything", text="Every field and label goes both ways."),
}
ADDRESSED = re.compile(r"\baddressed\b")
COLLAPSED = re.compile(r"\bcollapsed\b")
PARAGRAPH = "Paragraph {n} of a text long enough that the page folds it above its comments."
FOLDED = "".join(PARAGRAPH.format(n=n) + "\n\n" for n in range(1, 41))
LONG = "".join(f"Line {n} of a comment long enough to push the next thread below the fold.\n\n" for n in range(30))


def thread(page, tid: str):
    return page.locator(cd("thread", thread=tid))


def test_a_root_relative_link_to_a_thread_of_the_same_issue_moves_to_it_in_place(isolated, server, tab):
    sf.seed(isolated, FILES)
    target = server.new_comment("issues", ISSUE, "The question.")
    server.new_comment("issues", ISSUE, f"A long thread between the two.\n\n{LONG}{LONG}{LONG}")
    linking = server.new_comment("issues", ISSUE, f"See [the question](/issues/{ISSUE}/thread/{target}) and [its first comment](/issues/{ISSUE}/thread/{target}/1).")
    tab.set_viewport_size({"width": 1400, "height": 420})
    tab.goto(server.url(f"/issues/{ISSUE}"))
    link = thread(tab, linking).locator(cd("thing-link", kind="issue", name=ISSUE)).first
    expect(link).to_have_attribute("href", f"/issues/{ISSUE}/thread/{target}")
    expect(link).to_have_attribute("data-thread", target)
    link.scroll_into_view_if_needed()
    before = tab.locator(".ck-main").evaluate("(el) => el.scrollTop")
    tab.evaluate("() => { window.loadedOnce = true; }")

    link.click()

    expect(tab).to_have_url(re.compile(rf"/issues/{ISSUE}/thread/{target}$"))
    expect(thread(tab, target)).to_have_class(ADDRESSED)
    expect(thread(tab, target)).to_be_in_viewport()
    assert tab.evaluate("() => window.loadedOnce") is True

    # Back comes back to where the page stood, the mark gone, and Forward goes to the thread again.
    tab.go_back()
    expect(tab).to_have_url(re.compile(rf"/issues/{ISSUE}$"))
    expect(thread(tab, target)).not_to_have_class(ADDRESSED)
    pf.until(lambda: abs(tab.locator(".ck-main").evaluate("(el) => el.scrollTop") - before) <= 2, what="the place before the move")
    tab.go_forward()
    expect(thread(tab, target)).to_have_class(ADDRESSED)
    assert tab.evaluate("() => window.loadedOnce") is True

    thread(tab, linking).locator(cd("thing-link", kind="issue", name=ISSUE)).nth(1).click()
    expect(tab).to_have_url(re.compile(rf"/issues/{ISSUE}/thread/{target}/1$"))
    expect(thread(tab, target).locator(cd("message", number="1"))).to_have_class(ADDRESSED)


def test_a_link_to_an_anchor_on_a_thread_address_stays_the_browsers(isolated, server, tab):
    sf.seed(isolated, FILES | {f"issues/{ISSUE}.md": sf.issue("The sync drops a label", state="todo", text=f"[see the end](#the-end)\n\n{LONG}\n## The end\n\nDone.")})
    target = server.new_comment("issues", ISSUE, "The question.")
    tab.goto(server.url(f"/issues/{ISSUE}/thread/{target}"))
    expect(thread(tab, target)).to_have_class(ADDRESSED)
    fold = tab.locator(cd("text-fold"))
    if fold.count():
        fold.click()
    tab.locator(cd("text-body")).get_by_text("see the end").click()
    expect(tab).to_have_url(re.compile(r"#user-content-the-end$"))
    # The thread of the path is not addressed again: the move to an anchor is no move to a thread.
    tab.wait_for_timeout(300)
    expect(thread(tab, target)).not_to_have_class(ADDRESSED)


def test_a_link_to_an_anchor_stays_the_browsers_on_an_issue_opened_by_its_id(isolated, server, tab):
    sf.seed(isolated, FILES | {f"issues/{ISSUE}.md": sf.issue("The sync drops a label", state="todo", text=f"[see the end](#the-end)\n\n{LONG}\n## The end\n\nDone.")})
    target = server.new_comment("issues", ISSUE, "The question.")
    # The router writes the name in full once the page has loaded at the id.
    tab.goto(server.url(f"/issues/81/thread/{target}"))
    expect(tab).to_have_url(re.compile(rf"/issues/{ISSUE}/thread/{target}$"))
    expect(thread(tab, target)).to_have_class(ADDRESSED)
    fold = tab.locator(cd("text-fold"))
    if fold.count():
        fold.click()
    tab.locator(cd("text-body")).get_by_text("see the end").click()
    expect(tab).to_have_url(re.compile(r"#user-content-the-end$"))
    tab.wait_for_timeout(300)
    expect(thread(tab, target)).not_to_have_class(ADDRESSED)


def test_a_place_an_entry_kept_is_no_place_of_a_later_load(isolated, server, tab):
    file = sf.issue("The sync drops a label", state="todo", text=f"[see the end](#the-end)\n\n{FOLDED}\n## The end\n\nDone.")
    sf.seed(isolated, FILES | {f"issues/{ISSUE}.md": file})
    line = file.splitlines().index(PARAGRAPH.format(n=30)) + 1
    target = server.new_comment("issues", ISSUE, "A thread inside the folded text.", lines=(line, line), blob=server.comments("issues", ISSUE)["blob"])
    linking = server.new_comment("issues", ISSUE, f"See [the thread in the text](/issues/{ISSUE}/thread/{target}).")
    tab.goto(server.url(f"/issues/{ISSUE}"))
    fold = tab.locator(cd("text-fold"))
    expect(fold).to_have_attribute("aria-expanded", "false")
    thread(tab, linking).locator(cd("thing-link", kind="issue", name=ISSUE)).click()
    expect(thread(tab, target)).to_have_class(ADDRESSED)

    # From another page the reader goes two steps back at once: the entry that kept the place is loaded anew.
    tab.goto(server.url(f"/issues/{OTHER}"))
    expect(tab.locator(cd("text-body"))).to_contain_text("A field set on one side")
    # From a timer, so that the evaluate has answered before the load that takes its page away begins.
    tab.evaluate("() => { setTimeout(() => history.go(-2)); }")
    expect(tab).to_have_url(re.compile(rf"/issues/{ISSUE}$"))
    expect(fold).to_have_attribute("aria-expanded", "false")

    # The reader unfolds the text, follows an anchor in it and comes back: the text stays as they have it now.
    fold.click()
    expect(fold).to_have_attribute("aria-expanded", "true")
    tab.locator(cd("text-body")).get_by_text("see the end").click()
    expect(tab).to_have_url(re.compile(r"#user-content-the-end$"))
    tab.go_back()
    expect(tab).to_have_url(re.compile(rf"/issues/{ISSUE}$"))
    tab.wait_for_timeout(300)
    expect(fold).to_have_attribute("aria-expanded", "true")


def test_a_link_to_a_thread_of_another_thing_opens_its_address(isolated, server, tab):
    sf.seed(isolated, FILES)
    there = server.new_comment("projects", PROJECT, "Does the brief cover labels?")
    full = server.url(f"/issues/{OTHER}/thread/THREAD")
    on_other = server.new_comment("issues", OTHER, "Where is the field kept?")
    linking = server.new_comment("issues", ISSUE, f"Asked on [the project](/projects/{PROJECT}/thread/{there}), and {full.replace('THREAD', on_other)}")
    tab.goto(server.url(f"/issues/{ISSUE}"))
    links = thread(tab, linking).locator(cd("thing-link"))
    expect(links).to_have_count(2)
    # A full address of this server is linked by its address here, named as a thread.
    expect(links.nth(1)).to_have_attribute("href", f"/issues/{OTHER}/thread/{on_other}")
    expect(links.nth(1)).to_have_text(f"issue 82 thread {on_other}")
    expect(thread(tab, linking).locator("span.cd-nolink")).to_have_count(0)

    links.first.click()

    expect(thread(tab, there)).to_have_class(ADDRESSED)
    expect(tab).to_have_url(re.compile(rf"/projects/{PROJECT}/thread/{there}(\?tab=brief)?$"))

    tab.go_back()
    thread(tab, linking).locator(cd("thing-link")).nth(1).click()
    expect(tab).to_have_url(re.compile(rf"/issues/{OTHER}/thread/{on_other}$"))
    expect(thread(tab, on_other)).to_have_class(ADDRESSED)


def test_a_link_to_a_thread_in_the_text_of_the_issue_moves_in_place_too(isolated, server, tab):
    target = "0000aaaa"
    sf.seed(isolated, FILES | {f"issues/{OTHER}.md": sf.issue("The sync drops a field", state="todo", text=f"Asked in [a thread](/issues/{OTHER}/thread/{target}).")})
    tab.goto(server.url(f"/issues/{OTHER}"))
    link = tab.locator(cd("text-body")).locator(cd("thing-link", kind="issue", name=OTHER))
    expect(link).to_have_attribute("data-thread", target)
    tab.evaluate("() => { window.loadedOnce = true; }")
    link.click()
    expect(tab).to_have_url(re.compile(rf"/issues/{OTHER}/thread/{target}$"))
    expect(tab.locator(cd("address-missing"))).to_be_visible()
    assert tab.evaluate("() => window.loadedOnce") is True


def test_a_link_in_the_inboxs_preview_opens_the_issues_page(isolated, server, tab):
    sf.seed(isolated, FILES | {f"issues/{OTHER}.md": sf.issue("The sync drops a field", text="A field set on one side is gone on the other.")})
    target = server.new_comment("issues", OTHER, "The question.")
    linking = server.new_comment("issues", OTHER, f"See [the question](/issues/{OTHER}/thread/{target}).")
    tab.goto(server.url(f"/inbox?group=off&issue={OTHER}"))
    link = thread(tab, linking).locator(cd("thing-link", kind="issue", name=OTHER))
    expect(link).to_be_visible()
    tab.evaluate("() => { window.loadedOnce = true; }")
    link.click()
    # The address is the issue's own only once its page is loaded: the inbox's preview has a text body too.
    expect(tab).to_have_url(re.compile(rf"/issues/{OTHER}/thread/{target}$"))
    expect(tab.locator(cd("text-body"))).to_be_visible()
    assert tab.evaluate("() => window.loadedOnce") is None
    expect(thread(tab, target)).to_have_class(ADDRESSED)


def test_a_ctrl_click_on_a_link_to_a_thread_of_the_shown_issue_is_the_browsers(isolated, server, tab):
    sf.seed(isolated, FILES)
    target = server.new_comment("issues", ISSUE, "The question.")
    linking = server.new_comment("issues", ISSUE, f"See [the question](/issues/{ISSUE}/thread/{target}).")
    tab.goto(server.url(f"/issues/{ISSUE}"))
    link = thread(tab, linking).locator(cd("thing-link", kind="issue", name=ISSUE))
    expect(link).to_be_visible()
    with tab.context.expect_page() as opened:
        link.click(modifiers=["Control"])
    opened.value.close()
    expect(tab).to_have_url(re.compile(rf"/issues/{ISSUE}$"))
    expect(thread(tab, target)).not_to_have_class(ADDRESSED)


def test_back_from_a_thread_in_a_folded_text_returns_to_the_link_that_was_clicked(isolated, server, tab):
    file = sf.issue("The sync drops a label", state="todo", text=FOLDED)
    sf.seed(isolated, FILES | {f"issues/{ISSUE}.md": file})
    line = file.splitlines().index(PARAGRAPH.format(n=30)) + 1
    target = server.new_comment("issues", ISSUE, "A thread inside the folded text.", lines=(line, line), blob=server.comments("issues", ISSUE)["blob"])
    linking = server.new_comment("issues", ISSUE, f"See [the thread in the text](/issues/{ISSUE}/thread/{target}).")
    tab.set_viewport_size({"width": 1400, "height": 800})
    tab.goto(server.url(f"/issues/{ISSUE}"))
    link = thread(tab, linking).locator(cd("thing-link", kind="issue", name=ISSUE))
    expect(link).to_be_visible()
    expect(tab.locator(cd("text-fold"))).to_be_visible()
    link.evaluate("(a) => a.scrollIntoView({ block: 'center' })")

    def top() -> float:
        return thread(tab, linking).locator(cd("thing-link", kind="issue", name=ISSUE)).evaluate("(a) => a.getBoundingClientRect().top")

    before = top()

    link.click()
    # The move unfolds the text, so the page above the link is taller than it was.
    expect(thread(tab, target)).to_have_class(ADDRESSED)
    expect(thread(tab, target)).to_be_in_viewport()
    tab.go_back()

    expect(tab).to_have_url(re.compile(rf"/issues/{ISSUE}$"))
    pf.until(lambda: abs(top() - before) <= 2, what="the link where it stood before the move")


def test_a_link_to_an_open_thread_the_reader_folded_unfolds_it_and_back_folds_it_again(isolated, server, tab):
    sf.seed(isolated, FILES)
    target = server.new_comment("issues", ISSUE, "The question.")
    linking = server.new_comment("issues", ISSUE, f"See [the question](/issues/{ISSUE}/thread/{target}).")
    tab.goto(server.url(f"/issues/{ISSUE}"))
    thread(tab, target).locator(cd("thread-fold-open")).click()
    expect(thread(tab, target)).to_have_class(COLLAPSED)

    thread(tab, linking).locator(cd("thing-link", kind="issue", name=ISSUE)).click()

    expect(thread(tab, target)).to_have_class(ADDRESSED)
    expect(thread(tab, target)).not_to_have_class(COLLAPSED)
    tab.go_back()
    expect(tab).to_have_url(re.compile(rf"/issues/{ISSUE}$"))
    expect(thread(tab, target)).to_have_class(COLLAPSED)
    expect(thread(tab, target)).not_to_have_class(ADDRESSED)


def test_a_second_click_on_the_link_of_the_thread_shown_adds_no_step_back(isolated, server, tab):
    sf.seed(isolated, FILES)
    target = server.new_comment("issues", ISSUE, "The question.")
    linking = server.new_comment("issues", ISSUE, f"See [the question](/issues/{ISSUE}/thread/{target}).")
    tab.goto(server.url(f"/issues/{ISSUE}"))
    link = thread(tab, linking).locator(cd("thing-link", kind="issue", name=ISSUE))
    link.click()
    expect(thread(tab, target)).to_have_class(ADDRESSED)
    steps = tab.evaluate("() => history.length")

    link.click()

    expect(thread(tab, target)).to_have_class(ADDRESSED)
    assert tab.evaluate("() => history.length") == steps
    tab.go_back()
    expect(tab).to_have_url(re.compile(rf"/issues/{ISSUE}$"))
    expect(thread(tab, target)).not_to_have_class(ADDRESSED)


def test_a_project_shows_the_brief_for_a_threads_address_and_its_own_address_on_another_tab(isolated, server, tab):
    sf.seed(isolated, FILES)
    target = server.new_comment("projects", PROJECT, "The question on the brief.")
    linking = server.new_comment("projects", PROJECT, f"See [the question](/projects/{PROJECT}/thread/{target}).")
    tab.goto(server.url(f"/projects/{PROJECT}?tab=brief"))
    thread(tab, linking).locator(cd("thing-link", kind="project", name=PROJECT)).click()
    expect(thread(tab, target)).to_have_class(ADDRESSED)
    expect(tab).to_have_url(re.compile(rf"/projects/{PROJECT}/thread/{target}\?tab=brief$"))

    # Back, another tab, Forward: the thread's address shows the brief again, the thread marked.
    tab.go_back()
    expect(tab).to_have_url(re.compile(rf"/projects/{PROJECT}\?tab=brief$"))
    tab.keyboard.press("1")
    expect(tab.locator(cd("brief"))).to_have_count(0)
    tab.go_forward()
    expect(tab).to_have_url(re.compile(rf"/projects/{PROJECT}/thread/{target}\?tab=brief$"))
    expect(tab.locator(cd("brief"))).to_be_visible()
    expect(thread(tab, target)).to_have_class(ADDRESSED)

    # On another tab the address is the project's own, not the thread's.
    tab.keyboard.press("1")
    expect(tab.locator(cd("brief"))).to_have_count(0)
    expect(tab).to_have_url(re.compile(rf"/projects/{PROJECT}$"))


BRIEF = "".join(f"Paragraph {n} of the brief of a sync that keeps everything.\n\n" for n in range(1, 13))


def test_back_returns_to_a_link_in_a_brief_after_the_move_unfolded_a_resolved_thread_above_it(isolated, server, coduck, note, tmp_path, tab):
    file = sf.project("A sync that keeps everything", text=BRIEF)
    sf.seed(isolated, FILES | {f"projects/{PROJECT}.md": file})
    line = file.splitlines().index("Paragraph 1 of the brief of a sync that keeps everything.") + 1
    target = server.new_comment("projects", PROJECT, "A thread on the first paragraph.", lines=(line, line), blob=server.comments("projects", PROJECT)["blob"])
    server.comment("projects", PROJECT, "resolve", thread=target).expect_ok()
    coduck.ok(tmp_path, "project", "text", PROJECT, note(f"{BRIEF}See [the thread on the first paragraph](/projects/{PROJECT}/thread/{target}).\n"))
    tab.set_viewport_size({"width": 1400, "height": 500})
    tab.goto(server.url(f"/projects/{PROJECT}?tab=brief"))
    link = tab.locator(cd("brief")).locator(cd("thing-link", kind="project", name=PROJECT))
    expect(link).to_be_visible()
    expect(thread(tab, target)).to_have_class(re.compile(r"\bcollapsed\b"))
    link.evaluate("(a) => a.scrollIntoView({ block: 'center' })")

    def top() -> float:
        return tab.locator(cd("brief")).locator(cd("thing-link", kind="project", name=PROJECT)).evaluate("(a) => a.getBoundingClientRect().top")

    before = top()

    link.click()
    expect(thread(tab, target)).to_have_class(ADDRESSED)
    expect(thread(tab, target)).not_to_have_class(re.compile(r"\bcollapsed\b"))
    tab.go_back()

    # Back puts the page back as it was left: the thread folded again, the link where it stood.
    expect(tab).to_have_url(re.compile(rf"/projects/{PROJECT}\?tab=brief$"))
    expect(thread(tab, target)).to_have_class(re.compile(r"\bcollapsed\b"))
    pf.until(lambda: abs(top() - before) <= 2, what="the link where it stood before the move")


def test_a_project_comes_to_an_address_of_its_history_as_a_load_does(isolated, server, tab):
    sf.seed(isolated, FILES)
    first = server.new_comment("projects", PROJECT, "The first question.")
    second = server.new_comment("projects", PROJECT, "The second question.")
    linking = server.new_comment("projects", PROJECT, f"See [the first](/projects/{PROJECT}/thread/{first}) and [the second](/projects/{PROJECT}/thread/{second}).")
    tab.goto(server.url(f"/projects/{PROJECT}?tab=brief"))
    links = thread(tab, linking).locator(cd("thing-link", kind="project", name=PROJECT))
    links.nth(0).click()
    expect(thread(tab, first)).to_have_class(ADDRESSED)
    # The board laid out by state while a thread's entry is the one shown, then Back: the entry before names no layout.
    tab.keyboard.press("1")
    tab.keyboard.press("v")
    expect(tab).to_have_url(re.compile(rf"/projects/{PROJECT}\?layout=state$"))
    tab.go_back()
    expect(tab.locator(cd("brief"))).to_be_visible()
    expect(tab).to_have_url(re.compile(rf"/projects/{PROJECT}\?tab=brief$"))

    # Three entries of threads, the last left for another tab and back: two steps back is the first thread again.
    links.nth(0).click()
    links.nth(1).click()
    links.nth(0).click()
    expect(thread(tab, first)).to_have_class(ADDRESSED)
    tab.keyboard.press("1")
    expect(tab.locator(cd("brief"))).to_have_count(0)
    tab.keyboard.press("2")
    expect(tab.locator(cd("brief"))).to_be_visible()
    tab.evaluate("() => history.go(-2)")
    expect(tab).to_have_url(re.compile(rf"/projects/{PROJECT}/thread/{first}\?tab=brief$"))
    expect(thread(tab, first)).to_have_class(ADDRESSED)


def test_back_to_the_address_of_a_thread_returns_to_where_the_reader_left_it(isolated, server, tab):
    sf.seed(isolated, FILES)
    first = server.new_comment("issues", ISSUE, "The first question.")
    server.new_comment("issues", ISSUE, f"A long thread between the two.\n\n{LONG}{LONG}")
    second = server.new_comment("issues", ISSUE, "The second question.")
    linking = server.new_comment("issues", ISSUE, f"See [the second question](/issues/{ISSUE}/thread/{second}).")
    tab.set_viewport_size({"width": 1400, "height": 420})
    tab.goto(server.url(f"/issues/{ISSUE}/thread/{first}"))
    expect(thread(tab, first)).to_have_class(ADDRESSED)
    link = thread(tab, linking).locator(cd("thing-link", kind="issue", name=ISSUE))
    link.evaluate("(a) => a.scrollIntoView({ block: 'center' })")
    before = link.evaluate("(a) => a.getBoundingClientRect().top")

    link.click()
    expect(thread(tab, second)).to_have_class(ADDRESSED)
    tab.go_back()

    # The entry is the first thread's address: it is marked again, and the reader stands at the link they clicked.
    expect(tab).to_have_url(re.compile(rf"/issues/{ISSUE}/thread/{first}$"))
    expect(thread(tab, first)).to_have_class(ADDRESSED)
    pf.until(lambda: abs(link.evaluate("(a) => a.getBoundingClientRect().top") - before) <= 2, what="the link where it stood before the move")


def test_back_to_a_brief_from_another_tab_returns_to_where_the_reader_left_it(isolated, server, tab):
    sf.seed(isolated, FILES | {f"projects/{PROJECT}.md": sf.project("A sync that keeps everything", text=BRIEF)})
    target = server.new_comment("projects", PROJECT, "The question on the brief.")
    server.new_comment("projects", PROJECT, f"A long thread between the two.\n\n{LONG}{LONG}")
    linking = server.new_comment("projects", PROJECT, f"See [the question](/projects/{PROJECT}/thread/{target}).")
    tab.set_viewport_size({"width": 1400, "height": 420})
    tab.goto(server.url(f"/projects/{PROJECT}?tab=brief"))
    link = thread(tab, linking).locator(cd("thing-link", kind="project", name=PROJECT))
    link.evaluate("(a) => a.scrollIntoView({ block: 'center' })")
    before = link.evaluate("(a) => a.getBoundingClientRect().top")
    link.click()
    expect(thread(tab, target)).to_have_class(ADDRESSED)
    tab.keyboard.press("1")
    expect(tab.locator(cd("brief"))).to_have_count(0)

    tab.go_back()

    expect(tab.locator(cd("brief"))).to_be_visible()
    expect(tab).to_have_url(re.compile(rf"/projects/{PROJECT}\?tab=brief$"))
    pf.until(lambda: abs(link.evaluate("(a) => a.getBoundingClientRect().top") - before) <= 2, what="the link where it stood before the move")


def test_the_place_an_entry_keeps_is_put_back_once(isolated, server, tab):
    sf.seed(isolated, FILES)
    words = "A label set on one side is gone on the other."
    line = FILES[f"issues/{ISSUE}.md"].splitlines().index(words) + 1
    # The thread stands under the text, at the top of the page, and the link at the end of a long comment far below.
    target = server.new_comment("issues", ISSUE, "The question.", lines=(line, line), blob=server.comments("issues", ISSUE)["blob"])
    linking = server.new_comment("issues", ISSUE, f"{LONG}{LONG}See [the question](/issues/{ISSUE}/thread/{target}).")
    tab.set_viewport_size({"width": 1400, "height": 420})
    tab.goto(server.url(f"/issues/{ISSUE}"))
    main = tab.locator(".ck-main")
    link = thread(tab, linking).locator(cd("thing-link", kind="issue", name=ISSUE))
    link.evaluate("(a) => a.scrollIntoView({ block: 'center' })")
    first = main.evaluate("(el) => el.scrollTop")
    link.click()
    expect(thread(tab, target)).to_have_class(ADDRESSED)
    tab.go_back()
    pf.until(lambda: abs(main.evaluate("(el) => el.scrollTop") - first) <= 2, what="the place before the move")

    # Forward and Back again: nothing takes the reader to the place of the first click a second time.
    tab.go_forward()
    expect(thread(tab, target)).to_have_class(ADDRESSED)
    expect(thread(tab, target)).to_be_in_viewport()
    at_thread = main.evaluate("(el) => el.scrollTop")
    assert first - at_thread > 200
    tab.go_back()
    expect(thread(tab, target)).not_to_have_class(ADDRESSED)
    tab.wait_for_timeout(300)
    assert abs(main.evaluate("(el) => el.scrollTop") - at_thread) <= 2


def test_a_project_marks_no_thread_once_another_tab_took_its_address(isolated, server, tab):
    sf.seed(isolated, FILES)
    target = server.new_comment("projects", PROJECT, "The question on the brief.")
    tab.goto(server.url(f"/projects/{PROJECT}/thread/{target}#an-anchor"))
    expect(thread(tab, target)).to_have_class(ADDRESSED)

    tab.keyboard.press("1")
    expect(tab.locator(cd("brief"))).to_have_count(0)
    expect(tab).to_have_url(re.compile(rf"/projects/{PROJECT}$"))
    tab.keyboard.press("2")

    expect(tab.locator(cd("brief"))).to_be_visible()
    expect(tab).to_have_url(re.compile(rf"/projects/{PROJECT}\?tab=brief$"))
    expect(thread(tab, target)).not_to_have_class(ADDRESSED)

