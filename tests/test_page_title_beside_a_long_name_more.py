"""A row that shows a title with the short form of a name beside it keeps its title: where the title of a review and
its long branch do not fit one line, in the side column of an issue and in a project's Reviews, the branch goes below
the title, which stays the row's link at the row's width, and the branch is cut at that width; where they fit, the
branch stands beside the title as before. A short id beside a long title is never cut."""

from playwright.sync_api import Locator, Page, expect

import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

BRANCH = "fix/remote-view-pending-while-its-fetch-goes"
TITLE = "Keep the view of the remote pending while its fetch goes"
# Longer than any row of a side column or of a narrow window.
ENDLESS = "fix/the-view-of-the-remote-says-pending-for-as-long-as-a-fetch-of-it-is-still-under-way-and-not-a-moment-longer"
ENDLESS_TITLE = "Say pending for as long as the fetch goes"
ISSUE = "3-the-nightly-fails"
LONG_ISSUE = "4-the-view-of-the-remote-says-nothing-while-a-fetch-of-it-is-still-under-way"
BOARD = "5-the-nightly"
FILES = {
    f"issues/{ISSUE}.md": sf.issue("The nightly fails", state="todo"),
    f"issues/{LONG_ISSUE}.md": sf.issue("The view of the remote says nothing while a fetch of it is still under way", state="todo"),
    f"projects/{BOARD}.md": sf.project("The nightly", issues=[ISSUE, LONG_ISSUE]),
}
# About eight letters of a title, below which a title is no link a reader can read or hit.
TITLE_FLOOR = 96


def whole(found: Locator) -> bool:
    return found.evaluate("(el) => el.scrollWidth <= el.clientWidth")


def cut(found: Locator) -> bool:
    """Wider than its box, which hides the rest behind an ellipsis and paints nothing beyond it."""
    return found.evaluate("(el) => el.scrollWidth > el.clientWidth && getComputedStyle(el).overflowX === 'hidden' && getComputedStyle(el).textOverflow === 'ellipsis'")


def in_its_line(branch: Locator) -> bool:
    """The branch's box ends within the line it shares with the title, so it reaches no tool at the row's edge."""
    return branch.evaluate("(el) => el.getBoundingClientRect().right <= el.parentElement.getBoundingClientRect().right + 0.5")


def below_its_title(title: Locator, branch: Locator) -> bool:
    """The title at least TITLE_FLOOR wide, and the branch under it and within their line. A redraw takes the row away
    for a moment, which is no answer yet."""
    link, name = title.bounding_box(), branch.bounding_box()
    if link is None or name is None:
        return False
    return link["width"] >= TITLE_FLOOR and name["y"] >= link["y"] + link["height"] - 1 and in_its_line(branch)


def beside_its_title(title: Locator, branch: Locator) -> bool:
    link, name = title.bounding_box(), branch.bounding_box()
    if link is None or name is None:
        return False
    return name["x"] >= link["x"] + link["width"] and name["y"] < link["y"] + link["height"] and whole(branch)


def opened_by_its_title(tab: Page, title: Locator, name: str) -> None:
    title.click()
    expect(rp.head(tab)).to_have_attribute("data-name", name)


def test_a_review_of_a_long_branch_keeps_its_title_in_the_side_column_of_an_issue(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated, FILES)
    name, _ = rp.branch_review(repo, coduck, note, BRANCH, TITLE, "-c", ISSUE)
    endless, _ = rp.branch_review(repo, coduck, note, ENDLESS, ENDLESS_TITLE, "-c", ISSUE)

    tab.goto(server.url(f"/issues/{ISSUE}"))

    row = tab.locator(cd("side", side="reviews")).locator(cd("side-row", name=name))
    title = row.get_by_role("link", name=TITLE, exact=True)
    branch = row.locator(cd("num"))
    expect(title).to_be_visible()
    expect(branch).to_have_text(BRANCH)
    pf.until(lambda: below_its_title(title, branch), what="the title at its width with the branch below it")

    row = tab.locator(cd("side", side="reviews")).locator(cd("side-row", name=endless))
    title = row.get_by_role("link", name=ENDLESS_TITLE, exact=True)
    branch = row.locator(cd("num"))
    expect(branch).to_have_text(ENDLESS)
    pf.until(lambda: below_its_title(title, branch) and cut(branch), what="the title at its width with the branch below it, cut at their line")
    opened_by_its_title(tab, title, endless)


def test_a_review_of_a_long_branch_keeps_its_title_in_a_narrow_list_of_a_projects_reviews(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated, FILES)
    name, _ = rp.branch_review(repo, coduck, note, BRANCH, TITLE, "-i", BOARD)
    tab.set_viewport_size({"width": 520, "height": 800})

    tab.goto(server.url(f"/projects/{BOARD}?tab=reviews"))

    row = tab.locator(cd("review-row", name=name))
    title = row.get_by_role("link", name=TITLE, exact=True)
    branch = row.locator(cd("num"))
    expect(title).to_be_visible()
    expect(branch).to_have_text(BRANCH)
    pf.until(lambda: below_its_title(title, branch), what="the title at its width with the branch below it")

    tab.set_viewport_size({"width": 1400, "height": 800})

    pf.until(lambda: beside_its_title(title, branch), what="the branch whole beside its title in a wide window")
    opened_by_its_title(tab, title, name)


def test_a_short_id_beside_a_long_title_is_never_cut(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated, FILES)
    tab.set_viewport_size({"width": 520, "height": 800})

    tab.goto(server.url(f"/projects/{BOARD}"))

    number = tab.locator(cd("board-row", name=LONG_ISSUE)).locator(cd("num")).first
    expect(number).to_have_text("4")
    assert whole(number)
