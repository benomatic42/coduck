"""The palette of commands: Alt+/ or Ctrl+Q, on every page and from a field too, opens a list of the commands that
apply to the page shown, those of the page first, each with its key; typing a part of a name narrows it, the best
first; Enter or a click runs one, as its key or its control does, and Escape closes it, the focus back where it was.
Nothing opens over a dialog."""

import re

from playwright.sync_api import Page, expect

import gitfixtures as g
import pagefixtures as pf
from pagefixtures import cd

expect.set_options(timeout=10_000)

ISSUE = "/issues/14-keep-the-pins-in-a-file"
PROJECT = "/projects/1-the-feed"


def palette(page: Page):
    return page.locator(cd("palette"))


def field(page: Page):
    return palette(page).locator(cd("palette-input"))


def ids(page: Page) -> list[str]:
    return (
        palette(page)
        .locator(cd("command"))
        .evaluate_all("(found) => found.map((el) => el.dataset.id)")
    )


def marked(page: Page) -> str:
    return palette(page).locator(f"{cd('command')}.on").get_attribute("data-id") or ""


def opened(page: Page, keys: str = "Alt+/") -> None:
    page.keyboard.press(keys)
    expect(field(page)).to_be_focused()


def ranked(page: Page, titles: list[str], typed: str) -> list[str]:
    script = "async ([titles, typed]) => { const m = await import('/static/commands.js'); return m.ranked(titles.map((title, i) => ({ id: String(i), title })), typed).map((c) => c.title); }"
    return page.evaluate(script, [titles, typed])


def test_the_palette_lists_the_page_first_and_narrows_by_a_part_of_a_name(
    server, example_state, tab
):
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("issue-row")).first).to_be_visible()

    opened(tab)

    expect(palette(tab)).to_be_visible()
    got = ids(tab)
    assert got[:2] == ["issues-new", "issues-search"]
    assert "go-home" in got and "go-projects" in got and "shortcuts" in got
    # The page shown is no place to go to.
    assert "go-issues" not in got
    expect(
        palette(tab).locator(cd("command", id="issues-new")).locator(cd("command-keys"))
    ).to_have_text("n")
    assert marked(tab) == "issues-new"

    field(tab).fill("proj")
    assert ids(tab)[0] == "go-projects"
    field(tab).fill("qqqq")
    expect(palette(tab).locator(cd("palette-none"))).to_be_visible()


def test_enter_runs_the_command_marked_as_its_key_does(server, example_state, tab):
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("issue-row")).first).to_be_visible()

    opened(tab)
    field(tab).fill("new")
    assert marked(tab) == "issues-new"
    tab.keyboard.press("Enter")

    expect(palette(tab)).to_have_count(0)
    expect(pf.dialog(tab, "new-issue")).to_be_visible()


def test_the_arrows_move_the_mark_and_a_click_runs_a_command(
    server, example_state, tab
):
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("issue-row")).first).to_be_visible()

    opened(tab)
    first = ids(tab)
    tab.keyboard.press("ArrowDown")
    assert marked(tab) == first[1]
    tab.keyboard.press("ArrowUp")
    tab.keyboard.press("ArrowUp")
    assert marked(tab) == first[0]

    palette(tab).locator(cd("command", id="go-projects")).click()
    tab.wait_for_url(server.url("/projects"))


def test_ctrl_q_opens_it_from_a_field_and_escape_gives_the_focus_back(
    server, example_state, tab
):
    tab.goto(server.url("/issues"))
    search = pf.app_bar(tab).locator(cd("search"))
    search.click()
    search.press_sequentially("feed")

    opened(tab, "Control+q")
    # The key typed nothing into the field it came from.
    expect(search).to_have_value("feed")
    tab.keyboard.press("Escape")

    expect(palette(tab)).to_have_count(0)
    expect(search).to_be_focused()

    # The key closes the palette it opened, too.
    opened(tab, "Control+q")
    tab.keyboard.press("Alt+/")
    expect(palette(tab)).to_have_count(0)


def test_the_palette_opens_over_no_dialog(server, example_state, tab):
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("issue-row")).first).to_be_visible()
    tab.keyboard.press("n")
    expect(pf.dialog(tab, "new-issue")).to_be_visible()

    tab.keyboard.press("Alt+/")

    expect(palette(tab)).to_have_count(0)
    expect(pf.dialog(tab, "new-issue")).to_be_visible()


def test_a_project_offers_what_applies_on_its_tab(server, example_state, tab):
    tab.goto(server.url(PROJECT))
    expect(tab.locator(cd("project-tab", tab="board"))).to_have_attribute(
        "aria-selected", "true"
    )

    opened(tab)
    got = ids(tab)
    assert (
        "project-add-issue" in got
        and "project-layout" in got
        and "project-brief" in got
    )
    assert "project-board" not in got and "project-zoom" not in got
    field(tab).fill("brief")
    assert marked(tab) == "project-brief"
    tab.keyboard.press("Enter")
    expect(tab.locator(cd("project-tab", tab="brief"))).to_have_attribute(
        "aria-selected", "true"
    )

    opened(tab)
    got = ids(tab)
    assert "project-board" in got and "project-zoom" in got and "project-edit" in got
    assert "project-add-issue" not in got


def test_an_issue_presses_its_controls(server, example_state, tab):
    tab.goto(server.url(ISSUE))
    star = tab.locator(f"{cd('head')} {cd('star')}")
    expect(star).to_have_attribute("aria-pressed", "false")

    opened(tab)
    field(tab).fill("star")
    tab.keyboard.press("Enter")

    expect(star).to_have_attribute("aria-pressed", "true")
    opened(tab)
    field(tab).fill("zoom")
    tab.keyboard.press("Enter")
    pf.until(
        lambda: tab.evaluate("() => document.documentElement.dataset.zoom") == "issue",
        what="the text zoomed",
    )


def test_a_review_runs_its_keys_and_its_controls(repo, server, coduck, note, tab):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    tab.goto(server.url(f"/reviews/{name}"))
    expect(tab.locator("#ov .desc-card")).to_be_visible()

    opened(tab)
    got = ids(tab)
    assert got[0] == "review-files"
    assert "review-overview" not in got and "review-viewed" not in got
    assert "review-zoom" in got and "review-post-all" in got
    field(tab).fill("z")
    assert marked(tab) == "review-zoom"
    tab.keyboard.press("Escape")
    expect(palette(tab)).to_have_count(0)

    opened(tab)
    field(tab).fill("files")
    tab.keyboard.press("Enter")
    expect(tab.locator("[data-cd=tab][data-tab=files]")).to_have_class("tab on")

    opened(tab)
    got = ids(tab)
    assert (
        "review-overview" in got and "review-viewed" in got and "review-zoom" not in got
    )
    field(tab).fill("post")
    tab.keyboard.press("Enter")
    expect(tab.locator(cd("post-confirm"))).to_be_visible()


def test_the_ranking(server, example_state, tab):
    tab.goto(server.url("/issues"))
    titles = [
        "Go to Projects",
        "Zoom the text",
        "New issue",
        "Search the issues",
        "Go to Home",
    ]
    # A title that starts with the words, then a word that each begins, then a name that holds them, then the letters
    # in their order; ties in the order given.
    assert ranked(tab, titles, "z") == ["Zoom the text"]
    assert ranked(tab, titles, "go") == ["Go to Projects", "Go to Home"]
    assert ranked(tab, titles, "iss") == ["New issue", "Search the issues"]
    assert ranked(tab, titles, "sue") == ["New issue", "Search the issues"]
    assert ranked(tab, titles, "zt") == ["Zoom the text"]
    assert ranked(tab, titles, "the iss") == ["Search the issues"]
    assert ranked(tab, titles, "home go") == ["Go to Home"]
    assert ranked(tab, titles, "") == titles
    assert ranked(tab, titles, "xyz") == []


PRESS = "(el, init) => { const e = new KeyboardEvent('keydown', { bubbles: true, cancelable: true, ...init }); el.dispatchEvent(e); return e.defaultPrevented; }"


def pressed(target, **init) -> bool:
    """Dispatches a keydown with the fields given on the element and says whether the page took it."""
    return target.evaluate(PRESS, init)


def test_the_keys_go_by_the_character_so_a_layout_keeps_its_own(
    server, example_state, tab
):
    tab.goto(server.url("/issues"))
    search = pf.app_bar(tab).locator(cd("search"))
    search.click()

    # AZERTY: Ctrl+A, select all, at the place of Q; a German Mac: Option+- types an en dash at the place of the slash.
    assert not pressed(search, key="a", code="KeyQ", ctrlKey=True)
    assert not pressed(search, key="\u2013", code="Slash", altKey=True)
    expect(palette(tab)).to_have_count(0)

    # The letter Q wherever it is, the slash with Shift where the layout needs it, and a US Mac's Option+/.
    assert pressed(search, key="q", code="KeyA", ctrlKey=True)
    expect(palette(tab)).to_be_visible()
    tab.keyboard.press("Escape")
    assert pressed(search, key="/", code="Digit7", altKey=True, shiftKey=True)
    expect(palette(tab)).to_be_visible()
    tab.keyboard.press("Escape")
    assert pressed(search, key="\u00f7", code="Slash", altKey=True)
    expect(palette(tab)).to_be_visible()


def test_a_key_held_down_opens_the_palette_once_and_a_dialog_keeps_the_keys(
    server, example_state, tab
):
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("issue-row")).first).to_be_visible()
    opened(tab)
    for _ in range(3):
        pressed(field(tab), key="/", code="Slash", altKey=True, repeat=True)
    expect(palette(tab)).to_be_visible()
    tab.keyboard.press("Escape")

    tab.keyboard.press("n")
    title = pf.dialog(tab, "new-issue").locator("input").first
    expect(title).to_be_focused()
    assert not pressed(title, key="/", code="Slash", altKey=True)
    expect(palette(tab)).to_have_count(0)


def test_the_key_again_closes_it_with_the_focus_back_and_enter_in_a_composition_runs_nothing(
    server, example_state, tab
):
    tab.goto(server.url("/issues"))
    search = pf.app_bar(tab).locator(cd("search"))
    search.click()
    opened(tab)
    tab.keyboard.press("Control+q")
    expect(palette(tab)).to_have_count(0)
    expect(search).to_be_focused()

    opened(tab)
    field(tab).fill("new")
    assert not pressed(field(tab), key="Enter", isComposing=True)
    expect(palette(tab)).to_be_visible()
    expect(pf.dialog(tab, "new-issue")).to_have_count(0)


def test_the_mark_is_the_fields_active_descendant(server, example_state, tab):
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("issue-row")).first).to_be_visible()
    opened(tab)

    expect(palette(tab)).to_have_attribute("role", "dialog")
    expect(field(tab)).to_have_attribute("role", "combobox")
    expect(field(tab)).to_have_attribute("aria-controls", "ck-cmd-list")
    expect(field(tab)).to_have_attribute("aria-activedescendant", "ck-cmd-issues-new")
    tab.keyboard.press("ArrowDown")
    second = palette(tab).locator(cd("command")).nth(1)
    expect(second).to_have_attribute("aria-selected", "true")
    expect(field(tab)).to_have_attribute(
        "aria-activedescendant", second.get_attribute("id") or ""
    )
    expect(second).to_have_attribute("tabindex", "-1")
    # A press on a row that ends off the palette keeps the focus in the field and runs nothing.
    box = second.bounding_box()
    assert box is not None
    tab.mouse.move(box["x"] + 10, box["y"] + box["height"] / 2)
    tab.mouse.down()
    expect(field(tab)).to_be_focused()
    tab.mouse.move(box["x"] + 10, box["y"] + 600)
    tab.mouse.up()
    expect(field(tab)).to_be_focused()


def test_a_double_click_on_a_command_runs_it_once(server, example_state, tab):
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("issue-row")).first).to_be_visible()
    opened(tab)

    palette(tab).locator(cd("command", id="issues-new")).dblclick()

    expect(pf.dialog(tab, "new-issue")).to_be_visible()
    tab.wait_for_timeout(300)
    expect(pf.dialog(tab, "new-issue")).to_be_visible()


def test_a_command_of_a_row_needs_a_row_marked_and_a_control_under_a_zoom_is_not_offered(
    server, example_state, tab
):
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("issue-row")).first).to_be_visible()
    opened(tab)
    assert "issues-star" not in ids(tab)
    tab.keyboard.press("Escape")
    tab.keyboard.press("j")
    opened(tab)
    assert {"issues-open", "issues-star", "issues-check"} <= set(ids(tab))
    tab.keyboard.press("Escape")

    tab.goto(server.url(ISSUE))
    expect(tab.locator(f"{cd('head')} {cd('title-edit')}")).to_be_visible()
    opened(tab)
    assert "issue-title" in ids(tab)
    tab.keyboard.press("Escape")
    tab.keyboard.press("z")
    pf.until(
        lambda: tab.evaluate("() => document.documentElement.dataset.zoom") == "issue",
        what="the text zoomed",
    )
    opened(tab)
    got = ids(tab)
    assert "issue-title" not in got and "issue-star" not in got and "issue-zoom" in got


def test_the_inbox_offers_undo_only_after_a_triage(server, example_state, tab):
    tab.goto(server.url("/inbox"))
    expect(tab.locator(cd("list-search"))).to_be_visible()
    opened(tab)
    got = ids(tab)
    assert "inbox-report" in got and "inbox-filter" in got and "inbox-accept" in got
    assert "inbox-undo" not in got

    field(tab).fill("accept")
    tab.keyboard.press("Enter")
    expect(pf.toast(tab)).to_contain_text("todo")
    opened(tab)
    assert "inbox-undo" in ids(tab)


KEYS = [
    ({"key": "/", "code": "Slash", "altKey": True}, True),
    ({"key": "\u00f7", "code": "Slash", "altKey": True}, True),
    ({"key": "/", "code": "Digit7", "altKey": True, "shiftKey": True}, True),
    ({"key": "\u2013", "code": "Slash", "altKey": True}, False),
    ({"key": "q", "code": "KeyQ", "ctrlKey": True}, True),
    ({"key": "Q", "code": "KeyQ", "ctrlKey": True}, True),
    ({"key": "q", "code": "KeyA", "ctrlKey": True}, True),
    ({"key": "a", "code": "KeyQ", "ctrlKey": True}, False),
    ({"key": "\u0439", "code": "KeyQ", "ctrlKey": True}, True),
    ({"key": "Q", "code": "KeyQ", "ctrlKey": True, "shiftKey": True}, False),
    ({"key": "q", "code": "KeyQ", "metaKey": True}, False),
    ({"key": "/", "code": "Slash", "ctrlKey": True, "altKey": True}, False),
    ({"key": "@", "code": "KeyQ", "ctrlKey": True, "altKey": True}, False),
    ({"key": "/", "code": "Slash"}, False),
]


def test_the_two_keys_by_the_character_they_type(server, example_state, tab):
    tab.goto(server.url("/issues"))
    script = "async (cases) => { const m = await import('/static/commands.js'); return cases.map((c) => m.isPaletteKey({ altKey: false, ctrlKey: false, shiftKey: false, metaKey: false, ...c })); }"
    assert tab.evaluate(script, [init for init, _ in KEYS]) == [
        want for _, want in KEYS
    ]


def test_a_command_of_a_key_runs_from_no_field_and_a_zoom_keeps_its_field(
    server, example_state, tab
):
    tab.goto(server.url("/issues"))
    search = pf.app_bar(tab).locator(cd("search"))
    search.click()
    opened(tab)
    field(tab).fill("new issue")
    tab.keyboard.press("Enter")
    expect(pf.dialog(tab, "new-issue")).to_be_visible()
    tab.keyboard.press("Escape")
    expect(search).not_to_be_focused()

    tab.goto(server.url(ISSUE))
    tab.locator(cd("text-edit")).click()
    editor = tab.locator(".issue-text textarea")
    expect(editor).to_be_focused()
    opened(tab)
    field(tab).fill("zoom")
    tab.keyboard.press("Enter")
    pf.until(
        lambda: tab.evaluate("() => document.documentElement.dataset.zoom") == "issue",
        what="the text zoomed",
    )
    expect(editor).to_be_focused()


def test_the_reviews_list_opens_and_stars_the_review_marked(
    repo, server, coduck, note, tab
):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    tab.goto(server.url("/reviews"))
    row = tab.locator("#lists [data-cd=row]").first
    expect(row).to_be_visible()
    opened(tab)
    assert "reviews-filter" in ids(tab) and "reviews-open" not in ids(tab)
    tab.keyboard.press("Escape")
    tab.keyboard.press("j")
    expect(row).to_have_attribute("aria-current", "true")
    opened(tab)
    field(tab).fill("star")
    tab.keyboard.press("Enter")
    expect(row.locator(cd("star"))).to_have_attribute("aria-pressed", "true")
    opened(tab)
    field(tab).fill("open the review")
    assert marked(tab) == "reviews-open"
    tab.keyboard.press("Enter")
    tab.wait_for_url(f"**/reviews/{name}")
    # The row opened records its list, as its key does: the way back names it.
    walk = tab.locator(f"#ck-way {cd('walk')}")
    expect(walk).to_have_attribute("data-at", "1")
    expect(walk).to_have_attribute("data-of", "1")
    expect(tab.locator(f"#ck-way {cd('back')}")).to_have_attribute(
        "href", re.compile(r"^/reviews")
    )


def test_escape_closes_the_palette_over_the_words_of_a_question_mark(
    server, example_state, tab
):
    tab.goto(server.url("/issues"))
    search = pf.app_bar(tab).locator(cd("search"))
    search.click()
    mark = tab.locator(f".ck-head {cd('help')}").first
    mark.hover()
    expect(tab.locator("#ck-help")).to_be_visible()

    opened(tab, "Control+q")
    expect(tab.locator("#ck-help")).to_have_count(0)
    tab.keyboard.press("Escape")

    expect(palette(tab)).to_have_count(0)
    expect(search).to_be_focused()
