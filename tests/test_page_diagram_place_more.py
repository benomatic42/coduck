"""A redraw of a review keeps the text being read where it was on the screen when a Mermaid diagram drawn before
stands above it: a comment posted at once, drafted, posted with Post all, and a reply, in a Markdown file shown
rendered and in its split view, and a message under a description with a diagram; and the same without a diagram,
and in the diff view, which draws none. A drawing is shown again only where Mermaid would draw it the same: in a
block of the width it was drawn in, and once Mermaid finished it on the page."""

import pytest
from playwright.sync_api import Locator, Page, expect

import gitfixtures as g
import reviewpage as rp
from pagefixtures import cd

DIAGRAM = "```mermaid\ngraph TD\n  A[Read the change] ==> B[Write a comment]\n  B ==> C[Approve the branch]\n  C ==> D[Land it]\n```\n"
# Mermaid draws a picture of the error in the place of a diagram it cannot read.
BROKEN = "```mermaid\ngraph LR\n  A ==>\n```\n"
PARAGRAPHS = "".join(f"Paragraph {n} of the guide, with words enough to fill a line of the page.\n\n" for n in range(1, 121))
PATH = "guide.md"
READ = "Paragraph 80 of the guide"


def guide(diagram: str = DIAGRAM) -> str:
    return f"# A long guide\n\nIntro.\n\n{diagram}\n{PARAGRAPHS}"


LINE = g.line_number(guide(), READ)
CARD = f'[data-cd=file][data-path="{PATH}"]'

# How far the first paragraph or row of the scroller that holds the words stands from the scroller's top.
PLACE = """([scroller, words]) => {
  const box = document.querySelector(scroller);
  const el = Array.from(box.querySelectorAll("p, tr")).find((p) => p.textContent.includes(words));
  return el.getBoundingClientRect().top - box.getBoundingClientRect().top;
}"""
# The words of the first paragraph whose top is in view in the scroller.
FIRST_SHOWN = """(scroller) => {
  const box = document.querySelector(scroller);
  const top = box.getBoundingClientRect().top;
  return Array.from(box.querySelectorAll("p")).find((p) => p.getBoundingClientRect().top >= top).textContent.split(",")[0];
}"""
FRAMES = "() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))"


def diagrams_drawn(scope: Locator, count: int) -> None:
    """Waits until the scope holds the count of drawings, a picture of an error among them."""
    expect(scope.locator(".cd-mermaid pre.mermaid[data-processed] svg")).to_have_count(count)


def held_in_place(tab: Page, watched: list[tuple[str, str]], act, written) -> None:
    """Acts, waits until written says what it wrote is drawn, and checks that the text read in each scroller stands
    where it stood, two frames on, once every late change of size has been laid out."""
    before = [round(tab.evaluate(PLACE, [scroller, words])) for scroller, words in watched]
    act()
    written()
    tab.evaluate(FRAMES)
    after = [round(tab.evaluate(PLACE, [scroller, words])) for scroller, words in watched]
    assert all(abs(a - b) <= 1 for a, b in zip(after, before, strict=True)), f"the text read stood at {before} and stands at {after}"


def written_in_card(tab: Page, hook: str, text: str, diagrams: int = 1):
    def written() -> None:
        expect(tab.locator(CARD).locator(cd(hook), has_text=text)).to_have_count(1)
        diagrams_drawn(tab.locator(CARD), diagrams)

    return written


def review_of(repo, coduck, note, text: str) -> str:
    g.commit_files(repo.worktree, {PATH: text}, "Add a long guide")
    return rp.opened(coduck, repo.worktree, note)


def shown(tab: Page, server, name: str, view: str, direct: bool) -> Locator:
    rp.files_tab(tab, server, name, direct_mode=direct)
    card = rp.card(tab, PATH)
    card.locator(cd("view", view=view)).click()
    return card


def near_the_top(target: Locator, scroller: str) -> None:
    target.evaluate("(el, scroller) => { const box = document.querySelector(scroller); box.scrollTop += el.getBoundingClientRect().top - box.getBoundingClientRect().top - 150; }", scroller)


def typed(composer: Locator, text: str) -> Locator:
    """Types the text into the composer and answers its button scrolled into view, so that the click scrolls nothing."""
    composer.locator("textarea").fill(text)
    button = composer.locator(cd("composer-submit"))
    button.scroll_into_view_if_needed()
    return button


def on_the_paragraph(card: Locator, text: str) -> Locator:
    para = card.locator(".cd-md p", has_text=READ)
    near_the_top(para, "#col")
    para.hover()
    card.locator(".hovertool [data-act=block-comment]").click()
    return typed(card.locator(cd("composer")), text)


@pytest.mark.parametrize("diagram", [DIAGRAM, BROKEN, ""], ids=["with a diagram", "with one Mermaid cannot read", "without one"])
def test_a_comment_posted_on_a_rendered_file_leaves_the_text_read_in_place(diagram, repo, coduck, note, server, tab):
    name = review_of(repo, coduck, note, guide(diagram))
    card = shown(tab, server, name, "rendered", direct=True)
    diagrams_drawn(card, int(bool(diagram)))
    button = on_the_paragraph(card, "On the paragraph.")

    held_in_place(tab, [("#col", READ)], button.click, written_in_card(tab, "thread", "On the paragraph.", int(bool(diagram))))


def test_a_comment_drafted_on_a_rendered_file_leaves_the_text_read_in_place(repo, coduck, note, server, tab):
    name = review_of(repo, coduck, note, guide())
    card = shown(tab, server, name, "rendered", direct=False)
    diagrams_drawn(card, 1)
    button = on_the_paragraph(card, "Held until Post all.")

    held_in_place(tab, [("#col", READ)], button.click, written_in_card(tab, "draft", "Held until Post all."))


def test_a_draft_posted_with_post_all_leaves_the_text_read_in_place(repo, coduck, note, server, tab):
    name = review_of(repo, coduck, note, guide())
    server.act_ok(name, "scratch", "thread", anchor=server.anchor(PATH, "new", (LINE, LINE), g.head(repo.worktree)), body="Held until Post all.")
    card = shown(tab, server, name, "rendered", direct=False)
    diagrams_drawn(card, 1)
    expect(card.locator(cd("draft"), has_text="Held until Post all.")).to_have_count(1)
    near_the_top(card.locator(".cd-md p", has_text=READ), "#col")

    def post_all() -> None:
        rp.head(tab).locator(cd("post-all")).click()
        tab.locator(cd("verdict", verdict="comment")).click()
        tab.locator(cd("post-confirm")).click()

    held_in_place(tab, [("#col", READ)], post_all, written_in_card(tab, "thread", "Held until Post all."))
    expect(card.locator(cd("draft"))).to_have_count(0)


def test_a_reply_on_a_rendered_file_leaves_the_text_read_in_place(repo, coduck, note, server, tab):
    name = review_of(repo, coduck, note, guide())
    tid = server.new_thread(name, path=PATH, side="new", lines=(LINE, LINE), commit=g.head(repo.worktree), body="A thread on the paragraph.")
    card = shown(tab, server, name, "rendered", direct=True)
    diagrams_drawn(card, 1)
    near_the_top(rp.thread(card, tid), "#col")
    rp.thread(card, tid).locator("[data-act=open-reply]").click()
    button = typed(rp.thread(card, tid).locator(cd("composer")), "A reply.")

    held_in_place(tab, [("#col", READ)], button.click, written_in_card(tab, "thread", "A reply."))


@pytest.mark.parametrize("view", ["split", "diff"])
def test_a_comment_on_a_source_line_leaves_the_text_read_in_place(view, repo, coduck, note, server, tab):
    name = review_of(repo, coduck, note, guide())
    card = shown(tab, server, name, view, direct=True)
    diagrams = int(view == "split")
    diagrams_drawn(card, diagrams)
    source = f"{CARD} [data-cd=split-source]" if view == "split" else "#col"
    line = card.locator(f'[data-cd=line][data-side=new][data-line="{LINE}"]')
    near_the_top(line, source)
    line.click()
    button = typed(card.locator(cd("composer")), "On the line.")
    watched = [(source, READ)]
    if view == "split":
        pane = f"{CARD} [data-cd=split-rendered]"
        watched.append((pane, tab.evaluate(FIRST_SHOWN, pane)))

    held_in_place(tab, watched, button.click, written_in_card(tab, "thread", "On the line.", diagrams))


def test_a_message_under_a_description_with_a_diagram_leaves_the_text_read_in_place(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note, f"{g.DESCRIPTION}\n{DIAGRAM}\n{PARAGRAPHS}")
    tab.goto(rp.address(server, name))
    rp.direct(tab)
    diagrams_drawn(tab.locator(".desc-inner"), 1)
    button = typed(tab.locator('[data-cd=composer][data-key="conv"]'), "A message.")

    def written() -> None:
        expect(rp.conversation(tab)).to_contain_text("A message.")
        diagrams_drawn(tab.locator(".desc-inner"), 1)

    held_in_place(tab, [("#ov", "Paragraph 120 of the guide")], button.click, written)


# A Gantt chart is drawn to the width of its block.
GANTT = "```mermaid\ngantt\n  title A plan\n  dateFormat YYYY-MM-DD\n  section Work\n  Read the change :a1, 2026-01-01, 3d\n  Write a comment :after a1, 2d\n```\n"
DRAWN_WIDTH = "(pre) => [pre.clientWidth, Number(pre.querySelector(':scope > svg').getAttribute('viewBox').split(' ')[2])]"


def test_a_diagram_shown_in_a_block_of_another_width_is_drawn_for_that_width(repo, coduck, note, server, tab):
    name = review_of(repo, coduck, note, guide(GANTT))
    card = shown(tab, server, name, "rendered", direct=True)
    diagrams_drawn(card, 1)
    wide, drawn_wide = card.locator(".ren-inner pre.mermaid").evaluate(DRAWN_WIDTH)
    assert drawn_wide == wide

    card.locator(cd("view", view="split")).click()

    diagrams_drawn(card.locator("[data-cd=split-rendered]"), 1)
    narrow, drawn_narrow = card.locator("[data-cd=split-rendered] pre.mermaid").evaluate(DRAWN_WIDTH)
    assert drawn_narrow == narrow < wide


LINKED = "```mermaid\ngantt\n  dateFormat YYYY-MM-DD\n  section Work\n  Read the change :a1, 2026-01-01, 3d\n  click a1 href \"https://example.invalid/plan\"\n```\n"
OPENS = "() => { window.opened = []; window.open = (address) => { window.opened.push(address); return null; }; }"
CLICKED = "(pre) => { window.opened.length = 0; pre.querySelector('rect[id$=a1]').dispatchEvent(new MouseEvent('click')); return window.opened; }"


def test_a_diagram_with_a_link_on_a_task_keeps_the_link_through_a_redraw(repo, coduck, note, server, tab):
    name = review_of(repo, coduck, note, guide(LINKED))
    card = shown(tab, server, name, "rendered", direct=True)
    diagrams_drawn(card, 1)
    tab.evaluate(OPENS)
    drawn = card.locator(".ren-inner pre.mermaid")
    assert drawn.evaluate(CLICKED) == ["https://example.invalid/plan"]

    server.new_thread(name, path=PATH, side="new", lines=(1, 1), commit=g.head(repo.worktree), body="A comment.")

    expect(card.locator(cd("thread"))).to_have_count(1)
    diagrams_drawn(card, 1)
    assert drawn.evaluate(CLICKED) == ["https://example.invalid/plan"]


def test_a_diagram_taken_off_the_page_before_mermaid_drew_it_is_drawn_when_it_comes_back(repo, coduck, note, server, tab):
    name = review_of(repo, coduck, note, guide())
    script = rp.held(tab, "GET", "/static/vendor/mermaid.min.js")
    rp.files_tab(tab, server, name, direct_mode=True)
    card = rp.card(tab, PATH)
    card.locator(cd("view", view="rendered")).click()
    expect(card.locator(".cd-mermaid pre.mermaid")).to_contain_text("graph TD")
    rp.pumped(tab, lambda: len(script.routes) == 1, what="the page asks for Mermaid")
    card.locator(cd("view", view="diff")).click()
    expect(card.locator(".cd-mermaid")).to_have_count(0)

    tab.evaluate("() => document.querySelector('script[src*=mermaid]').addEventListener('load', () => setTimeout(() => { window.mermaidRan = true; }, 0))")

    script.release()

    rp.pumped(tab, lambda: tab.evaluate("() => window.mermaidRan === true"), what="Mermaid loads and runs")
    tab.evaluate(FRAMES)
    card.locator(cd("view", view="rendered")).click()
    drawing = card.locator(".cd-mermaid pre.mermaid > svg")
    expect(drawing).to_have_count(1)
    assert drawing.evaluate("(svg) => svg.viewBox.baseVal.width > 0")
