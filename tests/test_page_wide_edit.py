"""The width of a page, Zoom and Preview, and tables. The column of every page grows with the window up to a limit. Zoom,
in the head of a text and in the foot of an editor's dialog, and z on the pages that show such a text, lays that one
text, with its editor, or that dialog over the whole window until a second press, Escape or the text leaving the page;
it is kept nowhere. Preview hides the preview beside an editor's text, is kept in the browser for every editor and
every tab, holds in memory where the browser keeps nothing, and spares the editor that mends a conflict. A table never
breaks a word, in code and links neither, scrolls sideways beyond its column and keeps its place through a redraw,
leaves room for the button that comments on it, and keeps its column's width around a thread on one of its rows."""

import re

from playwright.sync_api import Locator, Page, expect

import gitfixtures as g
import pagefixtures as pf
import relationpage as rel
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

expect.set_options(timeout=10_000)

ISSUE = "1-the-board-forgets-its-filter"
OTHER = "2-another-issue"
PROJECT = "1-the-board"
LONG = "".join(f"Paragraph {n} of a text long enough to be folded on its page.\n\n" for n in range(60))
TABLE = """Some prose before the table.

| # | requirement | done when | pri |
| - | - | - | - |
| 1 | One command runs any suite anywhere, on a laptop, in a sandbox and in CI, with the same result every time, whatever the suite holds and wherever it runs, so that nobody needs to know which runner a suite was written for | no config is needed for a plain tree, and the verdicts are the same as the old runners give | P0 |
| 2 | Green means it ran, with no silent skips, and a run that stopped is a failure and never a pass | each skip is listed with its reason | P1 |
"""
WIDE = "| " + " | ".join(f"column_number_{n}_of_a_wide_table" for n in range(12)) + " |\n|" + " - |" * 12 + "\n| " + " | ".join(f"cell_{n}" for n in range(12)) + " |\n"
PATHS = "| file | what |\n| - | - |\n| `src/coduck/page/a/very/long/path/that/goes/on/and/on/and/on/through/many/many/folders/of/a/deep/tree/to/a/file/named/like/this/one/whose/name/runs/on/as/well.js` | the page |\n"
SHORT = "| key | value |\n| - | - |\n| a | b |\n"
BOX = "(el) => { const r = el.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }"
WORD_LINES = "(el) => { const x = document.createRange(); x.selectNodeContents(el); return new Set([...x.getClientRects()].map((q) => Math.round(q.top))).size; }"
FOCUS = "(el) => [el === document.activeElement, el.hasAttribute('tabindex'), el.matches(':focus-visible')]"
LINES = "(t) => [...t.querySelectorAll('tr')].map((r) => { const x = document.createRange(); x.selectNodeContents(r.lastElementChild); return new Set([...x.getClientRects()].map((q) => Math.round(q.top))).size; })"


def box_of(locator: Locator) -> list[float]:
    return locator.evaluate(BOX)


def width_of(locator: Locator) -> float:
    left, _, right, _ = box_of(locator)
    return right - left


def covers_the_window(page: Page, locator: Locator) -> bool:
    left, top, right, bottom = box_of(locator)
    size = page.viewport_size
    assert size is not None
    return left <= 16 and top <= 16 and right >= size["width"] - 16 and bottom >= size["height"] - 16


def seeded(isolated, text: str = LONG, brief: str = LONG) -> None:
    rp.seeded(
        isolated,
        {
            f"issues/{ISSUE}.md": sf.issue("The board forgets its filter", state="todo", text=text),
            f"issues/{OTHER}.md": sf.issue("Another issue", state="todo", text="Another text."),
            f"projects/{PROJECT}.md": sf.project("The board", text=brief),
        },
    )


def text_card(page: Page) -> Locator:
    return page.locator(".issue-text")


# ==== the width of a page


def test_the_column_grows_with_the_window_up_to_a_limit(server, isolated, tab):
    seeded(isolated)
    for window, column in ((1300, 1240), (1600, 1240), (1920, 1560), (2400, 1680)):
        tab.set_viewport_size({"width": window, "height": 900})
        tab.goto(server.url(f"/issues/{ISSUE}"))
        expect(text_card(tab)).to_be_visible()
        assert abs(width_of(tab.locator(".ck-wrap").first) - min(column, window)) <= 2, window


# ==== Zoom of a text


def test_zoom_lays_the_text_of_an_issue_over_the_window_until_pressed_again_or_escape(server, isolated, tab):
    seeded(isolated)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    card = text_card(tab)
    button = card.locator(cd("zoom"))
    expect(button).to_have_attribute("aria-pressed", "false")
    expect(card.locator(".comments-folded")).to_have_count(1)
    assert not covers_the_window(tab, card)

    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")
    pf.until(lambda: covers_the_window(tab, card), what="the text over the window")
    # Zoomed, the whole text shows, and its head stays at the top while it scrolls.
    body = card.locator(".comments-folded")
    assert body.evaluate("(el) => getComputedStyle(el).maxHeight") == "none"
    expect(card.locator(".comments-fold")).to_be_hidden()
    card.evaluate("(el) => { el.scrollTop = 2000; }")
    assert box_of(card.locator(".desc-head"))[1] - box_of(card)[1] <= 2

    button.click()
    pf.until(lambda: not covers_the_window(tab, card), what="the text back in the page")
    tab.keyboard.press("z")
    pf.until(lambda: covers_the_window(tab, card), what="z zooms the text")
    tab.keyboard.press("Escape")
    pf.until(lambda: not covers_the_window(tab, card), what="Escape ends the zoom")

    # Zoom is the page's alone: a reload, and another issue, show the text in the page.
    button.click()
    pf.until(lambda: covers_the_window(tab, card), what="the text over the window")
    tab.reload()
    expect(text_card(tab).locator(cd("zoom"))).to_have_attribute("aria-pressed", "false")
    assert not covers_the_window(tab, text_card(tab))


def test_the_editor_of_a_zoomed_text_fills_the_window_and_saves_as_ever(server, isolated, tab):
    seeded(isolated, text="A short text.")
    tab.goto(server.url(f"/issues/{ISSUE}"))
    card = text_card(tab)
    card.locator(cd("zoom")).click()
    card.locator(cd("text-edit")).click()
    field = card.locator(cd("text-input"))
    expect(field).to_be_visible()
    pf.until(lambda: box_of(field)[3] >= (tab.viewport_size or {"height": 0})["height"] - 80, what="the text down to the foot of the window")
    field.fill("A text written zoomed.")
    card.locator(cd("text-save")).click()
    expect(card.locator(cd("text-body"))).to_contain_text("A text written zoomed.")
    assert covers_the_window(tab, card)


def test_a_zoom_ends_when_its_text_leaves_the_page_and_z_acts_on_brief_alone(server, isolated, tab):
    seeded(isolated)
    tab.goto(server.url(f"/projects/{PROJECT}?tab=brief"))
    brief = tab.locator(".ck-card.project-brief")
    expect(brief).to_be_visible()
    tab.keyboard.press("z")
    pf.until(lambda: covers_the_window(tab, brief), what="z zooms the brief")
    tab.keyboard.press("1")
    expect(tab.locator(".ck-card.project-brief")).to_have_count(0)
    tab.keyboard.press("2")
    brief = tab.locator(".ck-card.project-brief")
    expect(brief).to_be_visible()
    assert not covers_the_window(tab, brief)
    expect(brief.locator(cd("zoom"))).to_have_attribute("aria-pressed", "false")
    # On the board, z does nothing.
    tab.keyboard.press("1")
    tab.keyboard.press("z")
    assert tab.evaluate("() => document.documentElement.dataset.zoom") is None


def test_the_buttons_of_the_board_stay_its_own(server, isolated, tab):
    seeded(isolated)
    tab.goto(server.url(f"/projects/{PROJECT}"))
    layouts = tab.locator(cd("board-layout"))
    expect(layouts).to_have_count(2)
    before = layouts.evaluate_all("(found) => found.map((b) => b.getAttribute('aria-pressed'))")
    tab.keyboard.press("z")
    tab.keyboard.press("2")
    tab.locator(".ck-card.project-brief").locator(cd("zoom")).click()
    tab.keyboard.press("Escape")
    tab.keyboard.press("1")
    assert tab.locator(cd("board-layout")).evaluate_all("(found) => found.map((b) => b.getAttribute('aria-pressed'))") == before
    tab.locator(cd("board-layout") + "[data-layout=state]").click()
    expect(tab.locator(cd("board-layout") + "[data-layout=state]")).to_have_attribute("aria-pressed", "true")
    assert tab.evaluate("() => localStorage.getItem('coduck.preview')") is None


def test_a_product_zooms_its_text(server, isolated, tab):
    seeded(isolated)
    tab.goto(server.url(f"/products/{rp.PRODUCT}"))
    card = tab.locator(".products-text")
    button = card.locator(cd("zoom"))
    expect(button).to_be_visible()
    assert "(z)" not in (button.get_attribute("title") or "")
    button.click()
    pf.until(lambda: covers_the_window(tab, card), what="the product's text over the window")


def test_a_review_zooms_its_description_on_overview_and_its_dialogs(repo, server, coduck, note, tab):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    tab.goto(server.url(f"/reviews/{name}"))
    card = tab.locator("#ov .desc-card")
    expect(card).to_be_visible()
    tab.locator("#ov").click(position={"x": 5, "y": 5})
    tab.keyboard.press("z")
    pf.until(lambda: covers_the_window(tab, card), what="z zooms the description")
    expect(card.locator(cd("zoom"))).to_have_attribute("aria-pressed", "true")
    tab.keyboard.press("Escape")
    pf.until(lambda: not covers_the_window(tab, card), what="Escape ends the zoom")

    # A note's dialog zooms from its foot, and a closed dialog leaves no zoom for the next one.
    tab.locator(cd("note-add")).click()
    dialog = tab.locator(cd("note-editor"))
    expect(dialog.locator(cd("note-text"))).to_be_visible()
    assert not covers_the_window(tab, dialog)
    dialog.locator(cd("zoom")).click()
    pf.until(lambda: covers_the_window(tab, dialog), what="the note's dialog over the window")
    tab.keyboard.press("Escape")
    pf.until(lambda: not covers_the_window(tab, dialog), what="Escape ends the zoom of the dialog")
    tab.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    tab.locator(cd("note-add")).click()
    expect(dialog.locator(cd("note-text"))).to_be_visible()
    assert not covers_the_window(tab, dialog)
    tab.keyboard.press("Escape")

    # The editor of a file is a dialog too; on Files changed z does nothing.
    tab.locator("[data-cd=tab][data-tab=files]").click()
    tab.keyboard.press("z")
    assert tab.evaluate("() => document.documentElement.dataset.zoom") is None
    tab.locator(cd("edit-file")).first.click()
    editor = tab.locator(".modal:has(> .modal-body > .editor)")
    expect(editor).to_be_visible()
    assert not covers_the_window(tab, editor)
    editor.locator(cd("zoom")).click()
    pf.until(lambda: covers_the_window(tab, editor), what="the file's editor over the window")


# ==== Preview


def test_preview_hides_the_preview_of_every_editor_and_is_kept(server, isolated, tab):
    seeded(isolated, text="A short text.")
    tab.goto(server.url(f"/issues/{ISSUE}"))
    text_card(tab).locator(cd("text-edit")).click()
    editor = tab.locator(cd("text-editor"))
    field = editor.locator(cd("text-input"))
    preview = editor.locator(cd("editor-preview"))
    expect(preview).to_have_attribute("aria-pressed", "true")
    field.focus()
    preview.click()
    expect(preview).to_have_attribute("aria-pressed", "false")
    expect(editor.locator(cd("text-preview"))).to_be_hidden()
    expect(field).to_be_focused()
    pf.until(lambda: box_of(field)[2] >= box_of(editor)[2] - 2, what="the text across the whole editor")

    # Another tab of the same browser follows.
    other = tab.context.new_page()
    other.goto(server.url(f"/issues/{OTHER}"))
    other.locator(".issue-text").locator(cd("text-edit")).click()
    expect(other.locator(cd("text-preview"))).to_be_hidden()
    other.locator(cd("editor-preview")).click()
    expect(editor.locator(cd("text-preview"))).to_be_visible()
    expect(preview).to_have_attribute("aria-pressed", "true")
    other.close()


def test_preview_changes_where_the_browser_keeps_nothing(server, isolated, tab):
    seeded(isolated, text="A short text.")
    tab.add_init_script("Storage.prototype.setItem = function () { throw new Error('full'); };")
    tab.goto(server.url(f"/issues/{ISSUE}"))
    text_card(tab).locator(cd("text-edit")).click()
    tab.locator(cd("editor-preview")).click()
    expect(tab.locator(cd("text-preview"))).to_be_hidden()


def test_the_editor_that_mends_a_conflict_keeps_its_preview(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note, rel.DESCRIPTION)
    tab.goto(rp.address(server, name))
    rp.direct(tab)
    rel.edit_description(tab)
    tab.locator(cd("editor-preview")).click()
    expect(tab.locator(".desc-card .de-preview")).to_be_hidden()
    rel.editor_text(tab).fill(rel.NEW)
    coduck.ok(repo.worktree, "review", "text", note(rel.RIVAL))
    rel.save_button(tab).click()
    expect(rel.strip(tab)).to_be_visible()
    expect(tab.locator(".desc-card .de-preview")).to_be_visible()
    expect(tab.locator(".desc-card").locator(cd("conflict-side"))).not_to_have_count(0)


# ==== tables


def test_a_table_never_breaks_a_short_word(server, isolated, tab):
    seeded(isolated, text=TABLE)
    tab.set_viewport_size({"width": 1100, "height": 900})
    tab.goto(server.url(f"/issues/{ISSUE}"))
    table = text_card(tab).locator("table").first
    expect(table).to_be_visible()
    assert table.evaluate(LINES) == [1, 1, 1]
    assert width_of(table) <= width_of(text_card(tab).locator(cd("text-body"))) + 1


def test_a_wide_table_scrolls_and_keeps_its_place_through_a_redraw(server, isolated, tab):
    seeded(isolated, text=WIDE)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    table = text_card(tab).locator("table").first
    expect(table).to_be_visible()
    assert table.evaluate("(t) => t.scrollWidth > t.clientWidth + 100")
    table.evaluate("(t) => { t.scrollLeft = 400; t.dataset.before = '1'; }")
    server.new_comment("issues", OTHER, "A comment elsewhere redraws this page.")
    pf.until(lambda: tab.evaluate("() => { const t = document.querySelector('.issue-text table'); return !!t && !t.dataset.before; }"), what="the table drawn anew")
    assert abs(text_card(tab).locator("table").first.evaluate("(t) => t.scrollLeft") - 400) <= 1


def test_a_long_path_in_a_cell_stays_whole_and_its_table_scrolls(server, isolated, tab):
    seeded(isolated, text=PATHS)
    tab.set_viewport_size({"width": 1100, "height": 900})
    tab.goto(server.url(f"/issues/{ISSUE}"))
    table = text_card(tab).locator("table").first
    expect(table).to_be_visible()
    assert table.evaluate(f"(t) => ({WORD_LINES})(t.querySelector('code'))") == 1
    assert table.evaluate("(t) => t.scrollWidth > t.clientWidth + 1")


def test_a_short_word_in_code_or_in_a_link_stays_whole_beside_a_long_cell(server, isolated, tab):
    long = "a description long enough to wrap over several lines in its cell, " * 4
    seeded(isolated, text=f"| name | what it does |\n| - | - |\n| `to_parquet` | {long} |\n| [reference](https://example.test/reference) | {long} |\n")
    for width in (1100, 1400, 1700):
        tab.set_viewport_size({"width": width, "height": 900})
        tab.goto(server.url(f"/issues/{ISSUE}"))
        table = text_card(tab).locator("table").first
        expect(table).to_be_visible()
        assert table.evaluate(f"(t) => [t.querySelector('code'), t.querySelector('a')].map({WORD_LINES})") == [1, 1], width
        assert table.evaluate("(t) => t.scrollWidth <= t.clientWidth + 1"), width


def test_the_button_that_comments_on_a_table_covers_none_of_its_words(server, isolated, tab):
    seeded(isolated, text=SHORT)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    table = text_card(tab).locator("table").first
    expect(table).to_be_visible()
    table.hover()
    button = table.locator(".comments-pbtn")
    expect(button).to_be_visible()
    words = table.locator("th").last.evaluate("(c) => { const x = document.createRange(); x.selectNodeContents(c); const r = x.getBoundingClientRect(); return r.right; }")
    assert box_of(button)[0] >= words


def test_a_table_with_a_thread_on_a_row_keeps_its_columns_width(repo, server, coduck, note, tab):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    g.commit_files(repo.worktree, {"small.md": "A line before.\n\n| a | b |\n| - | - |\n| 1 | 2 |\n| 3 | 4 |\n\nA line after.\n"}, "Add a small table")
    tid = server.new_thread(name, path="small.md", side="new", lines=(5, 5), commit=g.head(repo.worktree), body="On the row.")
    tab.goto(server.url(f"/reviews/{name}"))
    tab.locator("[data-cd=tab][data-tab=files]").click()
    section = tab.locator('[data-cd=file][data-path="small.md"]')
    section.locator("[data-cd=view][data-view=rendered]").click()
    thread = section.locator(f'[data-cd=thread][data-thread="{tid}"]')
    expect(thread).to_have_count(1)
    table = thread.locator("xpath=ancestor::table[1]")
    assert width_of(table) >= width_of(section.locator(".cd-md").first) - 2


# ==== a zoom among the layers of the page, and what a redraw keeps


CORNERS = "(pts) => pts.map(([x, y]) => { const el = document.elementFromPoint(x, y); return !el ? null : el.closest('.issue-text, #ov .desc-card') ? 'zoomed' : el.id || el.tagName; })"


def test_the_other_columns_grow_with_the_window_too(repo, server, coduck, note, isolated, tab):
    seeded(isolated)
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    tab.set_viewport_size({"width": 1920, "height": 900})
    tab.goto(server.url("/reviews"))
    pf.until(lambda: tab.locator(".list.rl-page").count() == 1 and abs(width_of(tab.locator(".list.rl-page")) - 1560) <= 2, what=".list.rl-page 1560px wide")
    tab.goto(server.url("/"))
    pf.until(lambda: tab.locator(".home-page").count() == 1 and abs(width_of(tab.locator(".home-page")) - 1660) <= 2, what=".home-page 1660px wide")
    tab.goto(server.url(f"/reviews/{name}"))
    grid = tab.locator(".ov-grid")
    pf.until(lambda: grid.count() == 1 and abs(width_of(grid) - 1560) <= 2, what="the review's column 1560px wide")
    # The tab row and the first line stand in the column of the body under them.
    tabs_left = tab.locator("nav.tabs .tabs-l").evaluate("(el) => el.getBoundingClientRect().left")
    assert abs(tabs_left - (box_of(grid)[0] + 28)) <= 2


def test_a_zoomed_text_is_on_top_and_a_click_beside_it_ends_it(server, isolated, tab):
    seeded(isolated)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    card = text_card(tab)
    card.locator(cd("zoom")).click()
    pf.until(lambda: covers_the_window(tab, card), what="the text over the window")
    assert tab.evaluate(CORNERS, [[700, 450], [6, 6]]) == ["zoomed", "ck-zoom-back"]
    tab.mouse.click(6, 6)
    pf.until(lambda: not covers_the_window(tab, card), what="a click beside the text ends the zoom")
    expect(tab.locator(cd("zoom-back"))).to_have_count(0)


def test_a_zoomed_text_keeps_its_place_through_a_redraw_and_the_page_under_it_too(server, isolated, tab):
    seeded(isolated)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    main = tab.locator(".ck-main")
    card = text_card(tab)
    expect(card).to_be_visible()
    main.evaluate("(el) => { el.scrollTop = 600; }")
    below = main.evaluate("(el) => el.scrollTop")
    assert below > 100
    tab.keyboard.press("z")
    pf.until(lambda: covers_the_window(tab, card), what="the text over the window")
    card.evaluate("(el) => { el.scrollTop = 1500; el.dataset.before = '1'; }")
    server.new_comment("issues", OTHER, "A comment elsewhere redraws this page.")
    pf.until(lambda: tab.evaluate("() => { const c = document.querySelector('.issue-text'); return !!c && !c.dataset.before; }"), what="the text drawn anew")
    assert abs(text_card(tab).evaluate("(el) => el.scrollTop") - 1500) <= 12
    tab.keyboard.press("Escape")
    pf.until(lambda: not covers_the_window(tab, text_card(tab)), what="Escape ends the zoom")
    assert abs(main.evaluate("(el) => el.scrollTop") - below) <= 2


def test_escape_closes_a_dialog_over_a_zoom_first(server, isolated, tab):
    seeded(isolated)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    card = text_card(tab)
    card.locator(cd("zoom")).click()
    pf.until(lambda: covers_the_window(tab, card), what="the text over the window")
    tab.keyboard.press("?")
    expect(pf.dialog(tab, "shortcuts")).to_be_visible()
    tab.keyboard.press("Escape")
    expect(pf.dialog(tab, "shortcuts")).to_have_count(0)
    assert covers_the_window(tab, card)
    tab.keyboard.press("Escape")
    pf.until(lambda: not covers_the_window(tab, card), what="the second Escape ends the zoom")


def test_a_zoomed_review_rests_its_keys_and_escape_leaves_a_zoomed_note_open(repo, server, coduck, note, tab):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    tab.goto(server.url(f"/reviews/{name}"))
    card = tab.locator("#ov .desc-card")
    expect(card).to_be_visible()
    tab.locator("#ov").click(position={"x": 5, "y": 5})
    # A key held down zooms once.
    tab.keyboard.down("z")
    tab.keyboard.down("z")
    tab.keyboard.up("z")
    pf.until(lambda: covers_the_window(tab, card), what="z zooms the description")
    tab.keyboard.press("f")
    expect(tab.locator("#ov")).to_be_visible()
    expect(tab.locator("[data-cd=tab][data-tab=overview]")).to_have_class(re.compile(r"\bon\b"))
    # Editing in the zoom fills the window under its head.
    card.locator(cd("edit-description")).click()
    area = card.locator("textarea")
    expect(area).to_be_visible()
    pf.until(lambda: box_of(area)[3] >= 900 - 120, what="the editor down to the foot of the window")
    card.locator(cd("editor-preview")).click()
    expect(card.locator(".de-preview")).to_be_hidden()
    tab.locator("body").press("Escape")
    pf.until(lambda: not covers_the_window(tab, card), what="Escape ends the zoom")

    tab.locator(cd("note-add")).click()
    dialog = tab.locator(cd("note-editor"))
    text = dialog.locator(cd("note-text"))
    text.fill("A note typed before the zoom.")
    expect(dialog.locator(cd("note-preview"))).to_be_hidden()
    dialog.locator(cd("editor-preview")).click()
    expect(dialog.locator(cd("note-preview"))).to_be_visible()
    dialog.locator(cd("zoom")).click()
    pf.until(lambda: covers_the_window(tab, dialog), what="the note's dialog over the window")
    text.press("Escape")
    pf.until(lambda: not covers_the_window(tab, dialog), what="Escape ends the zoom of the dialog")
    expect(text).to_have_value("A note typed before the zoom.")


def test_a_rendered_files_table_keeps_its_place_through_a_redraw_and_scrolls_with_a_thread(repo, server, coduck, note, tab):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    g.commit_files(repo.worktree, {"wide.md": f"A line before.\n\n{WIDE}\nA paragraph after the table.\n"}, "Add a wide table")
    head = g.head(repo.worktree)
    on_row = server.new_thread(name, path="wide.md", side="new", lines=(5, 5), commit=head, body="On the row.")
    after = server.new_thread(name, path="wide.md", side="new", lines=(7, 7), commit=head, body="On the paragraph.")
    tab.goto(server.url(f"/reviews/{name}"))
    tab.locator("[data-cd=tab][data-tab=files]").click()
    section = tab.locator('[data-cd=file][data-path="wide.md"]')
    section.locator("[data-cd=view][data-view=rendered]").click()
    expect(section.locator(f'[data-cd=thread][data-thread="{on_row}"]')).to_have_count(1)
    table = section.locator(".cd-md table").first
    assert table.evaluate("(t) => t.scrollWidth > t.clientWidth + 100")
    assert width_of(table) >= width_of(section.locator(".cd-md").first) - 2
    table.evaluate("(t) => { t.scrollLeft = 300; t.dataset.before = '1'; }")
    section.locator(f'[data-cd=thread][data-thread="{after}"] [data-act=open-reply]').click()
    pf.until(lambda: tab.evaluate("() => { const t = document.querySelector('[data-path=\"wide.md\"] .cd-md table'); return !!t && !t.dataset.before; }"), what="the card drawn anew")
    assert abs(section.locator(".cd-md table").first.evaluate("(t) => t.scrollLeft") - 300) <= 1
    section.locator(".cd-md table").first.evaluate("(t) => { t.dataset.before = '1'; }")
    server.new_thread(name, path="wide.md", side="new", lines=(1, 1), commit=head, body="A thread from elsewhere.")
    pf.until(lambda: tab.evaluate("() => { const t = document.querySelector('[data-path=\"wide.md\"] .cd-md table'); return !!t && !t.dataset.before; }"), what="the review drawn anew")
    assert abs(section.locator(".cd-md table").first.evaluate("(t) => t.scrollLeft") - 300) <= 1


def test_the_mending_editor_has_no_preview_button(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note, rel.DESCRIPTION)
    tab.goto(rp.address(server, name))
    rp.direct(tab)
    rel.edit_description(tab)
    expect(tab.locator(".desc-card").locator(cd("editor-preview"))).to_have_count(1)
    rel.editor_text(tab).fill(rel.NEW)
    coduck.ok(repo.worktree, "review", "text", note(rel.RIVAL))
    rel.save_button(tab).click()
    expect(rel.strip(tab)).to_be_visible()
    expect(tab.locator(".desc-card").locator(cd("editor-preview"))).to_have_count(0)


DIAGRAM = "```mermaid\ngraph LR\n  A[Read the change] ==> B[Write a comment]\n```\n"


def test_escape_closes_a_diagram_over_a_zoomed_description_first(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION + "\n" + DIAGRAM)
    tab.goto(rp.address(server, name))
    card = tab.locator("#ov .desc-card")
    card.locator(cd("zoom")).click()
    pf.until(lambda: covers_the_window(tab, card), what="the description over the window")
    card.locator(".cd-mermaid pre.mermaid > svg").click()
    diagram = tab.locator(cd("diagram-dialog"))
    expect(diagram).to_be_visible()
    tab.keyboard.press("Escape")
    expect(diagram).to_have_count(0)
    assert covers_the_window(tab, card)
    tab.keyboard.press("Escape")
    pf.until(lambda: not covers_the_window(tab, card), what="the second Escape ends the zoom")


# ==== the page under a zoom, the focus, and threads on the rows of a table


def test_the_page_under_a_zoomed_description_is_where_it_was_after_a_redraw(repo, server, coduck, note, tab):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION + "\n" + LONG)))
    for n in range(6):
        coduck.ok(repo.worktree, "review", "reply", "conversation", note(f"Message {n} of the conversation."))
    tab.goto(server.url(f"/reviews/{name}"))
    ov = tab.locator("#ov")
    card = tab.locator("#ov .desc-card")
    expect(card).to_be_visible()
    ov.evaluate("(el) => { el.scrollTop = el.scrollHeight; }")
    below = ov.evaluate("(el) => el.scrollTop")
    assert below > 300
    tab.keyboard.press("z")
    pf.until(lambda: covers_the_window(tab, card), what="z zooms the description")
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("A reply while the description is zoomed."))
    expect(tab.locator(".timeline")).to_contain_text("A reply while the description is zoomed.")
    tab.keyboard.press("Escape")
    pf.until(lambda: not covers_the_window(tab, tab.locator("#ov .desc-card")), what="Escape ends the zoom")
    assert abs(tab.locator("#ov").evaluate("(el) => el.scrollTop") - below) <= 40


def test_a_zoomed_text_takes_the_focus_and_a_click_that_closes_a_popover_keeps_the_zoom(server, isolated, tab):
    seeded(isolated)
    tab.goto(server.url(f"/projects/{PROJECT}?tab=brief"))
    composer = tab.locator(cd("cmp-text")).last
    composer.focus()
    card = tab.locator(".ck-card.project-brief")
    card.locator(cd("zoom")).click()
    pf.until(lambda: covers_the_window(tab, card), what="the text over the window")
    assert card.evaluate("(el) => el.contains(document.activeElement)")
    # The words of a question mark, pinned, close first; the next click beside ends the zoom.
    card.locator(cd("help")).first.click()
    expect(tab.locator("#ck-help")).to_be_visible()
    tab.mouse.click(6, 6)
    expect(tab.locator("#ck-help")).to_be_hidden()
    assert covers_the_window(tab, card)
    tab.mouse.click(6, 6)
    pf.until(lambda: not covers_the_window(tab, card), what="the next click beside ends the zoom")


def test_a_table_added_above_takes_nothing_of_the_place_of_a_scrolled_one(repo, coduck, note, server, isolated, tab):
    seeded(isolated, text=f"Before.\n\n{WIDE}")
    tab.goto(server.url(f"/issues/{ISSUE}"))
    table = text_card(tab).locator("table").first
    expect(table).to_be_visible()
    table.evaluate("(t) => { t.scrollLeft = 400; }")
    coduck.ok(repo.worktree, "issue", "text", ISSUE, note(f"{WIDE}\nBefore.\n\n{WIDE}"))
    expect(text_card(tab).locator("table")).to_have_count(2)
    assert text_card(tab).locator("table").first.evaluate("(t) => t.scrollLeft") == 0


def test_a_thread_on_a_row_of_a_table_in_the_description_has_the_column(repo, server, coduck, note, tab):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note("# A table\n\n| a | b |\n| - | - |\n| 1 | 2 |\n| 3 | 4 |\n\nAfter.\n")))
    tid = server.new_thread(name, path=None, side="new", lines=(5, 5), blob=server.review(name)["descriptionBlob"], body="On the row.")
    tab.goto(server.url(f"/reviews/{name}"))
    thread = tab.locator(f'.desc-inner [data-cd=thread][data-thread="{tid}"]')
    expect(thread).to_have_count(1)
    table = thread.locator("xpath=ancestor::table[1]")
    column = width_of(tab.locator(".desc-inner .cd-md").first)
    assert width_of(table) >= column - 2
    assert abs(width_of(thread) - (column - 22)) <= 24


def test_a_thread_on_a_row_of_a_wide_table_stays_in_view_as_wide_as_the_column(repo, server, coduck, note, tab):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    two_rows = WIDE + "| " + " | ".join(f"more_{n}" for n in range(12)) + " |\n"
    g.commit_files(repo.worktree, {"wide.md": f"A line before.\n\n{two_rows}\nAfter.\n"}, "Add a wide table")
    tid = server.new_thread(name, path="wide.md", side="new", lines=(5, 5), commit=g.head(repo.worktree), body="On the row.")
    tab.goto(server.url(f"/reviews/{name}"))
    tab.locator("[data-cd=tab][data-tab=files]").click()
    section = tab.locator('[data-cd=file][data-path="wide.md"]')
    section.locator("[data-cd=view][data-view=rendered]").click()
    thread = section.locator(f'[data-cd=thread][data-thread="{tid}"]')
    expect(thread).to_have_count(1)
    table = thread.locator("xpath=ancestor::table[1]")
    column = box_of(section.locator(".cd-md").first)
    assert width_of(thread) <= column[2] - column[0]
    table.evaluate("(t) => { t.scrollLeft = 900; }")
    left, _, right, _ = box_of(thread)
    assert left >= column[0] - 1 and right <= column[2] + 1


# ==== the end of a zoom, the reader's place in a zoomed text, and a run over a zoomed editor


def test_a_zoomed_text_keeps_the_focus_through_a_redraw_and_gives_it_up_at_the_end(server, isolated, tab):
    seeded(isolated)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    card = text_card(tab)
    expect(card).to_be_visible()
    tab.keyboard.press("z")
    pf.until(lambda: covers_the_window(tab, card), what="the text over the window")
    assert card.evaluate(FOCUS)[:2] == [True, True]
    card.evaluate("(el) => { el.dataset.before = '1'; }")

    server.new_comment("issues", ISSUE, "A comment that draws the page anew.")

    pf.until(lambda: tab.evaluate("() => { const c = document.querySelector('.issue-text'); return !!c && !c.dataset.before; }"), what="the text drawn anew")
    assert text_card(tab).evaluate(FOCUS)[:2] == [True, True]
    tab.keyboard.press("Escape")
    pf.until(lambda: not covers_the_window(tab, text_card(tab)), what="Escape ends the zoom")
    assert text_card(tab).evaluate(FOCUS) == [False, False, False]


def test_a_zoomed_text_stays_under_the_reader_when_a_thread_comes_above(server, isolated, tab):
    seeded(isolated)
    file = sf.issue("The board forgets its filter", state="todo", text=LONG)
    above = file.splitlines().index("Paragraph 3 of a text long enough to be folded on its page.") + 1
    tab.goto(server.url(f"/issues/{ISSUE}"))
    card = text_card(tab)
    expect(card).to_be_visible()
    tab.keyboard.press("z")
    pf.until(lambda: covers_the_window(tab, card), what="the text over the window")
    read = card.locator("p", has_text="Paragraph 30 of a text")
    read.evaluate("(p) => p.scrollIntoView({ block: 'center' })")
    before = box_of(read)[1]
    assert 100 < before < 800

    thread = server.new_comment("issues", ISSUE, "A thread on a paragraph above the reader.", lines=(above, above), blob=server.comments("issues", ISSUE)["blob"])

    expect(card.locator(f"[data-keep='thread:{thread}']")).to_be_visible()
    assert abs(box_of(card.locator("p", has_text="Paragraph 30 of a text"))[1] - before) <= 2


def test_an_item_of_a_long_list_stays_under_the_reader_when_a_thread_comes_above_in_the_list(server, isolated, tab):
    items = "".join(f"- Item {n} of a list long enough to scroll in a zoomed text.\n" for n in range(60))
    seeded(isolated, text=items)
    file = sf.issue("The board forgets its filter", state="todo", text=items)
    above = file.splitlines().index("- Item 3 of a list long enough to scroll in a zoomed text.") + 1
    tab.set_viewport_size({"width": 1280, "height": 500})
    tab.goto(server.url(f"/issues/{ISSUE}"))
    card = text_card(tab)
    expect(card).to_be_visible()
    tab.keyboard.press("z")
    pf.until(lambda: covers_the_window(tab, card), what="the text over the window")
    read = card.locator("li", has_text="Item 30 of a list")
    read.evaluate("(li) => li.scrollIntoView({ block: 'center' })")
    before = box_of(read)[1]
    assert 60 < before < 440

    thread = server.new_comment("issues", ISSUE, "A thread on an item above the reader.", lines=(above, above), blob=server.comments("issues", ISSUE)["blob"])

    expect(card.locator(f"[data-keep='thread:{thread}']")).to_be_visible()
    assert abs(box_of(card.locator("li", has_text="Item 30 of a list"))[1] - before) <= 2


def test_a_reply_in_the_thread_being_read_moves_nothing_in_a_zoomed_text(server, isolated, tab):
    seeded(isolated)
    file = sf.issue("The board forgets its filter", state="todo", text=LONG)
    on = file.splitlines().index("Paragraph 10 of a text long enough to be folded on its page.") + 1
    thread = server.new_comment("issues", ISSUE, "The first message of a thread.", lines=(on, on), blob=server.comments("issues", ISSUE)["blob"])
    tab.set_viewport_size({"width": 1280, "height": 500})
    tab.goto(server.url(f"/issues/{ISSUE}"))
    card = text_card(tab)
    expect(card).to_be_visible()
    tab.keyboard.press("z")
    pf.until(lambda: covers_the_window(tab, card), what="the text over the window")
    shown = card.locator(f"[data-keep='thread:{thread}']")
    expect(shown).to_be_visible()
    # The paragraph of the thread is above the view, and the thread at its top.
    card.evaluate("(el, key) => { const t = el.querySelector(`[data-keep='${key}']`); el.scrollTop += t.getBoundingClientRect().top - el.firstElementChild.getBoundingClientRect().bottom - 4; }", f"thread:{thread}")
    before = box_of(shown)[1]

    server.comment("issues", ISSUE, "reply", thread=thread, body="A reply in the thread being read.").expect_ok()

    expect(card.locator(f"[data-keep='thread:{thread}']")).to_contain_text("A reply in the thread being read.")
    assert abs(box_of(card.locator(f"[data-keep='thread:{thread}']"))[1] - before) <= 2


def test_a_zoomed_description_stays_under_the_reader_when_a_thread_comes_above_and_a_draft_stands_over_it(repo, server, coduck, note, tab):
    description = g.DESCRIPTION + "\n" + LONG
    above = description.splitlines().index("Paragraph 3 of a text long enough to be folded on its page.") + 1
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(description)))
    server.act_ok(name, "scratch", "describe", text=description + "\nA drafted last paragraph.\n")
    tab.goto(server.url(f"/reviews/{name}"))
    card = tab.locator("#ov .desc-card")
    expect(card.locator(cd("describe-draft-change"))).to_be_visible()
    tab.keyboard.press("z")
    pf.until(lambda: covers_the_window(tab, card), what="z zooms the description")
    # The zoomed card squeezes none of the draft, which clips what overflows it.
    assert card.locator(cd("describe-draft-change")).evaluate("(el) => el.clientHeight >= el.scrollHeight - 1")
    read = card.locator(".desc-inner p", has_text="Paragraph 30 of a text")
    read.evaluate("(p) => p.scrollIntoView({ block: 'center' })")
    before = box_of(read)[1]
    assert 100 < before < 800

    tid = server.new_thread(name, path=None, side="new", lines=(above, above), blob=server.review(name)["descriptionBlob"], body="A thread on a paragraph above the reader.")

    expect(card.locator(f'[data-cd=thread][data-thread="{tid}"]')).to_be_visible()
    assert abs(box_of(card.locator(".desc-inner p", has_text="Paragraph 30 of a text"))[1] - before) <= 2


def test_a_draft_that_comes_over_a_zoomed_description_read_at_its_top_shows(repo, server, coduck, note, tab):
    description = g.DESCRIPTION + "\n" + LONG
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(description)))
    tab.goto(server.url(f"/reviews/{name}"))
    card = tab.locator("#ov .desc-card")
    expect(card).to_be_visible()
    tab.keyboard.press("z")
    pf.until(lambda: covers_the_window(tab, card), what="z zooms the description")

    server.act_ok(name, "scratch", "describe", text=description + "\nA drafted last paragraph.\n")

    expect(card.locator(cd("describe-draft"))).to_be_visible()
    assert card.evaluate("(el) => el.scrollTop") == 0
    assert box_of(card.locator(cd("describe-draft")))[1] < 200


def test_a_zoomed_text_has_the_focus_after_a_comment_posted_from_inside_it(server, isolated, tab):
    seeded(isolated)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    card = text_card(tab)
    expect(card).to_be_visible()
    tab.keyboard.press("z")
    pf.until(lambda: covers_the_window(tab, card), what="the text over the window")
    card.locator(cd("passage-comment")).first.click(force=True)
    field = card.locator(cd("cmp-text"))
    expect(field).to_be_focused()
    field.fill("A comment on a passage, posted from the zoomed text.")

    field.press("Control+Enter")

    expect(text_card(tab).locator(cd("thread"))).to_contain_text("A comment on a passage, posted from the zoomed text.")
    expect(text_card(tab).locator(cd("cmp-text"))).to_have_count(0)
    pf.until(lambda: text_card(tab).evaluate(FOCUS)[:2] == [True, True], what="the zoomed text has the focus again")


def test_a_reply_in_a_thread_above_the_one_being_read_moves_nothing_in_a_zoomed_text(server, isolated, tab):
    seeded(isolated)
    file = sf.issue("The board forgets its filter", state="todo", text=LONG)
    on = file.splitlines().index("Paragraph 10 of a text long enough to be folded on its page.") + 1
    blob = server.comments("issues", ISSUE)["blob"]
    first = server.new_comment("issues", ISSUE, "The first thread under the paragraph.", lines=(on, on), blob=blob)
    second = server.new_comment("issues", ISSUE, "The second thread under the paragraph.", lines=(on, on), blob=blob)
    tab.set_viewport_size({"width": 1280, "height": 500})
    tab.goto(server.url(f"/issues/{ISSUE}"))
    card = text_card(tab)
    expect(card).to_be_visible()
    tab.keyboard.press("z")
    pf.until(lambda: covers_the_window(tab, card), what="the text over the window")
    read = card.locator(f"[data-keep='thread:{second}']")
    expect(read).to_be_visible()
    card.evaluate("(el, key) => { const t = el.querySelector(`[data-keep='${key}']`); el.scrollTop += t.getBoundingClientRect().top - el.firstElementChild.getBoundingClientRect().bottom + 4; }", f"thread:{second}")
    before = box_of(read)[1]

    server.comment("issues", ISSUE, "reply", thread=first, body="A reply in the thread above the one being read.").expect_ok()

    expect(card.locator(f"[data-keep='thread:{first}']")).to_contain_text("A reply in the thread above the one being read.")
    assert abs(box_of(card.locator(f"[data-keep='thread:{second}']"))[1] - before) <= 2


def test_a_zoomed_description_with_a_runnable_block_at_its_top_stays_through_redraws(repo, server, coduck, note, tab):
    block = "```sql run\n" + "select 1;\n" * 12 + "```\n\n"
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION + "\n" + "".join(f"An opening paragraph, number {n}.\n\n" for n in range(10)) + block + LONG)))
    tab.goto(server.url(f"/reviews/{name}"))
    card = tab.locator("#ov .desc-card")
    expect(card).to_be_visible()
    tab.keyboard.press("z")
    pf.until(lambda: covers_the_window(tab, card), what="z zooms the description")
    card.evaluate("(el) => { const b = el.querySelector('.desc-inner .cd-run'); el.scrollTop += b.getBoundingClientRect().top - el.firstElementChild.getBoundingClientRect().bottom + 30; }")
    read = card.locator(".desc-inner p", has_text="Paragraph 2 of a text")
    before = box_of(read)[1]

    for n in range(4):
        coduck.ok(repo.worktree, "review", "reply", "conversation", note(f"Reply {n}, which draws the review anew."))
        expect(tab.locator(".timeline")).to_contain_text(f"Reply {n}, which draws the review anew.")

    assert abs(box_of(card.locator(".desc-inner p", has_text="Paragraph 2 of a text"))[1] - before) <= 1


def test_a_zoomed_text_drawn_anew_while_the_focus_is_elsewhere_takes_it_by_a_click(server, isolated, tab):
    seeded(isolated)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    card = text_card(tab)
    expect(card).to_be_visible()
    tab.keyboard.press("z")
    pf.until(lambda: covers_the_window(tab, card), what="the text over the window")
    card.evaluate("(el) => { el.blur(); el.dataset.before = '1'; }")

    server.new_comment("issues", ISSUE, "A comment that draws the page anew.")

    pf.until(lambda: tab.evaluate("() => { const c = document.querySelector('.issue-text'); return !!c && !c.dataset.before; }"), what="the text drawn anew")
    assert text_card(tab).evaluate(FOCUS)[1]
    text_card(tab).locator("p", has_text="Paragraph 2 of a text").click()
    assert text_card(tab).evaluate(FOCUS)[0]


def test_a_dialog_of_running_over_a_zoomed_editor_gives_the_zoom_back(repo, server, coduck, note, tab):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    block = "```sql run\nselect 1;\n```\n"
    tab.goto(server.url(f"/reviews/{name}"))
    tab.locator(cd("note-add")).click()
    dialog = tab.locator(cd("note-editor"))
    text = dialog.locator(cd("note-text"))
    text.fill(block)
    dialog.locator(cd("zoom")).click()
    pf.until(lambda: covers_the_window(tab, dialog), what="the note's dialog over the window")
    text.evaluate("(f) => { f.focus(); f.selectionStart = f.selectionEnd = 14; }")
    text.press("Shift+Enter")
    over = tab.locator("[data-cd=key-dialog], [data-cd=run-picker], [data-cd=trust-dialog], [data-cd=spec-dialog]")
    expect(over).to_be_visible()
    expect(dialog).to_have_count(0)

    tab.keyboard.press("Escape")

    expect(over).to_have_count(0)
    pf.until(lambda: covers_the_window(tab, dialog), what="the note's dialog zoomed again")
    expect(text).to_have_value(block)
