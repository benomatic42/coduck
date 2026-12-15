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
    expect(tab.locator(cd("text-body"))).to_be_visible()
    assert tab.evaluate("() => window.loadedOnce") is None
    expect(tab).to_have_url(re.compile(rf"/issues/{OTHER}/thread/{target}$"))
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
