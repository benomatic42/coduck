"""The page of 1.3.0 in cases the oracle leaves open, for a review's Overview column, an issue's column and the
reviews on a project's board: a double click on a choice of a picker, whose second click must land on nothing beneath
the closed picker, while a single click, a key and a double click elsewhere act as before; through the data-cd hooks
of parts 3 and 5 of the 1.3.0 design."""

import re
from urllib.parse import urlsplit

from playwright.sync_api import expect

import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

ON = re.compile(rp.ON)
FIRST, SECOND, THIRD = "5-the-reviews-list", "6-the-review-page", "7-the-feed"
PROJECTS = {
    f"projects/{FIRST}.md": sf.project("The reviews list"),
    f"projects/{SECOND}.md": sf.project("The review page"),
    f"projects/{THIRD}.md": sf.project("The feed"),
}


def add_to_a_project(page, project: str, words: str | None = None):
    rp.part_of(page).locator(cd("hold-project")).click()
    picker = pf.menu(page, "project")
    picker.locator(cd("ck-find")).fill(project if words is None else words)
    return pf.choice(picker, project)


def test_the_second_click_of_a_double_click_on_a_choice_lands_on_nothing_beneath(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated, PROJECTS)
    name = rp.opened(coduck, repo.worktree, note)
    sent: list[str] = []
    tab.on("request", lambda r: sent.append(urlsplit(r.url).path) if r.method == "POST" else None)
    # A window with room for the picker under its control, where it stands over the column and not above it.
    tab.set_viewport_size({"width": 1400, "height": 1100})
    tab.goto(rp.address(server, name))
    expect(rp.part_of(tab).locator(cd("hold-project"))).to_be_visible()
    # The second of two choices, so that it stands over the changed files of the column under About this review.
    choice = add_to_a_project(tab, SECOND, "review")
    box = choice.bounding_box()
    assert box is not None
    beneath = tab.evaluate(
        "([x, y]) => { const m = document.getElementById('ck-menu'); m.style.visibility = 'hidden'; const el = document.elementFromPoint(x, y); m.style.visibility = ''; return !!(el && el.closest('[data-act], [data-do]')); }",
        [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2],
    )
    assert beneath, "the choice stands over a control of the column"

    choice.dblclick()

    expect(rp.holder(tab, "project", SECOND)).to_be_visible()
    expect(rp.tab_button(tab, "overview")).to_have_class(ON)
    tab.wait_for_timeout(700)
    expect(rp.tab_button(tab, "overview")).to_have_class(ON)
    assert urlsplit(tab.url).path == f"/reviews/{name}"
    assert len([p for p in sent if p in (f"/api/projects/{SECOND}/reviews", "/api/changes")]) == 1

    add_to_a_project(tab, FIRST).click()
    tab.keyboard.press("?")

    expect(pf.dialog(tab, "shortcuts")).to_be_visible()
    expect(rp.holder(tab, "project", FIRST)).to_have_count(1)
    tab.keyboard.press("Escape")
    expect(pf.dialog(tab, "shortcuts")).to_have_count(0)

    add_to_a_project(tab, THIRD).click()
    rp.tab_button(tab, "files").click()

    expect(rp.tab_button(tab, "files")).to_have_class(ON)
    assert len([p for p in sent if p.startswith("/api/projects/") or p == "/api/changes"]) == 3


A, C = "1-answer-the-rows", "3-cut-the-titles"
BOARD = "8-the-row-work"
BOARD_FILES = {
    f"issues/{A}.md": sf.issue("Answer the rows", state="todo"),
    f"issues/{C}.md": sf.issue("Cut the titles", state="todo"),
    f"projects/{BOARD}.md": sf.project("The row work", issues=[C, A]),
}


def test_named_by_follows_the_order_of_the_board_not_of_the_names(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated, BOARD_FILES)
    name = coduck.opened(coduck(repo.worktree, "review", "new", "-i", BOARD, "-c", A, "-c", C, note("# Rows and titles\n\nBoth at once.\n")))
    tab.goto(server.url(f"/projects/{BOARD}?tab=reviews"))

    by = tab.locator(cd("reviews-section", section="named")).locator(cd("review-row", name=name)).locator(cd("review-issues"))
    expect(by).to_have_attribute("data-n", "2")
    pf.expect_names(by.locator(cd("issue-ref")), [C, A])
    expect(tab.locator(cd("reviews-section", section="through")).locator(cd("review-row", name=name))).to_have_count(0)


def test_a_board_line_follows_a_review_that_finishes_without_a_reload(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated, BOARD_FILES)
    name = coduck.opened(coduck(repo.worktree, "review", "new", "-c", A, note("# Answer the rows\n\nFrom the server.\n")))
    line = tab.locator(cd("board-row", name=A)).locator(cd("issue-reviews"))
    tab.goto(server.url(f"/projects/{BOARD}"))
    pf.expect_names(line.locator(cd("review-link")), [name])
    expect(tab.locator(cd("board-row", name=C)).locator(cd("issue-reviews"))).to_have_count(0)

    server.done(name).expect_ok()

    expect(line).to_have_count(0)
    tab.goto(server.url(f"/projects/{BOARD}?layout=state"))
    expect(tab.locator(cd("board-card", name=A))).to_be_visible()
    expect(tab.locator(cd("reviews-mark"))).to_have_count(0)
