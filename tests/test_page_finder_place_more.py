"""A finder stands inside the window with its rows: it is placed before it has any, under its control where it fits
there, and placed again once they are in, above its control where the rows no longer fit under it. There it stays
while the reader's words make its list shorter."""

from playwright.sync_api import expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
from pagefixtures import cd


def test_a_finder_opened_low_in_the_window_stands_inside_it_once_its_rows_are_in(repo, coduck, note, server, isolated, tab):
    rp.seeded(isolated)
    name = g.named_before(rp.store(isolated), rp.opened(coduck, repo.worktree, note))
    tab.goto(rp.address(server, name))
    change = tab.locator(cd("review-about")).locator(cd("product-change"))
    picker = pf.menu(tab, "product")
    change.click()
    expect(picker.locator(cd("ck-choice"))).to_have_count(2)
    whole, rows = picker.bounding_box(), picker.locator(".tk-mlist").bounding_box()
    tab.keyboard.press("Escape")
    expect(picker).to_have_count(0)
    control = change.bounding_box()
    assert whole is not None and rows is not None and control is not None

    # A window under whose edge the finder fits below its control without its rows, and not with them.
    height = round(control["y"] + control["height"] + 4 + whole["height"] - rows["height"] / 2)
    tab.set_viewport_size({"width": 1400, "height": height})
    assert change.bounding_box() == control
    change.click()

    expect(picker.locator(cd("ck-choice"))).to_have_count(2)
    box = picker.bounding_box()
    assert box is not None and 0 <= box["y"] and box["y"] + box["height"] <= height
    assert box["y"] + box["height"] <= control["y"]

    # Words that leave one row make the finder short enough to fit under its control: it stays where it stands.
    field = picker.locator(cd("ck-find"))
    stood = field.bounding_box()
    field.fill("server")
    expect(picker.locator(cd("ck-choice"))).to_have_count(1)
    assert field.bounding_box() == stood
    field.fill("")
    expect(picker.locator(cd("ck-choice"))).to_have_count(2)
    assert field.bounding_box() == stood and picker.bounding_box() == box

    pf.choice(picker, rp.SERVER_PRODUCT).click()
    expect(picker).to_have_count(0)
    expect(rp.product(tab).locator(cd("product-pill"))).to_have_text("CoDuck's server")
