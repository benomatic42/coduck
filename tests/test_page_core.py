"""The page's core.js on files served by a real review: diff rows, highlighting, Markdown blocks and aligned scrolling,
headers and checkboxes as they render, and the reviewer's waiting changes laid over the head."""

from dataclasses import dataclass

import pytest
from playwright.sync_api import Page, expect, sync_playwright

import gitfixtures as g
from coduck.review import suggestions

FILLER = "".join(f"\n## Section {n}\n\nSection {n} says a little, over\ntwo short lines.\n" for n in range(1, 41))

GUIDE = (
    "# Guide\n\nThe introduction stays as it is.\n\n| key | value |\n| - | - |\n| alpha | one |\n| beta | two |\n\n"
    "The second paragraph in its old wording.\n" + FILLER
)

GUIDE_ON_BRANCH = (
    GUIDE.replace("| beta | two |", "| beta | three |").replace("in its old wording.", "in its new wording.")
    + "\n## Added at the end\n\nA new closing paragraph.\n"
)

CODE = '"""A docstring\nover three\nlines."""\n\nVALUE = 1\n'

CODE_ON_BRANCH = CODE.replace("VALUE = 1", "VALUE = 2")

PREPARE = """async (path) => {
  const response = await fetch(location.pathname.replace("/reviews/", "/api/reviews/") + "/file?path=" + encodeURIComponent(path));
  window.testFile = await response.json();
}"""


@pytest.fixture
def core(repo, coduck, server, note):
    """A page with core.js loaded, on a review that changes a long Markdown guide and a Python file."""
    g.commit_on_main(repo, {"guide.md": GUIDE, "code.py": CODE}, "Add the guide and the code")
    g.merge_into_branch(repo.worktree, "main")
    g.commit_files(repo.worktree, {"guide.md": GUIDE_ON_BRANCH, "code.py": CODE_ON_BRANCH}, "Reword the guide and change the code")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1400, "height": 900})
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(server.url(f"/reviews/{name}"))
            page.wait_for_function("() => window.CoDuck && document.querySelector('[data-cd=tab]')")
            yield page
            assert errors == []
        finally:
            browser.close()


def load(page, path: str) -> None:
    page.evaluate(PREPARE, path)


@pytest.mark.parametrize("path", ["guide.md", "code.py"])
def test_rows_and_highlighting_cover_every_line_of_both_sides(core, path):
    load(core, path)

    found = core.evaluate("""() => {
      const R = window.CoDuck, f = window.testFile;
      const full = R.fileRows(f, "full");
      return {
        oldLines: R.splitLines(f.oldText),
        newLines: R.splitLines(f.newText),
        oldHighlighted: R.highlightLines(f.oldText, f.language).length,
        newHighlighted: R.highlightLines(f.newText, f.language).length,
        oldRows: full.filter((r) => r.oldNo != null).map((r) => [r.oldNo, r.text]),
        newRows: full.filter((r) => r.newNo != null).map((r) => [r.newNo, r.text]),
        pairs: R.sideBySide(R.fileRows(f, "hunks")).filter((p) => p.type === "change").map((p) => [p.left && p.left.text, p.right && p.right.text]),
      };
    }""")

    assert found["oldHighlighted"] == len(found["oldLines"])
    assert found["newHighlighted"] == len(found["newLines"])
    assert found["oldRows"] == [[n, line] for n, line in enumerate(found["oldLines"], start=1)]
    assert found["newRows"] == [[n, line] for n, line in enumerate(found["newLines"], start=1)]
    assert found["pairs"]
    assert all(left is not None or right is not None for left, right in found["pairs"])


def test_highlighting_keeps_a_multiline_string_whole(core):
    load(core, "code.py")

    lines = core.evaluate("() => window.CoDuck.highlightLines(window.testFile.newText, 'python')")

    assert [line.count('<span class="hljs-string">') for line in lines[:3]] == [1, 1, 1]
    assert all(line.count("<span") == line.count("</span>") for line in lines)


def test_markdown_blocks_carry_their_source_lines_and_changes(core):
    load(core, "guide.md")
    intro = g.line_number(GUIDE_ON_BRANCH, "The introduction stays")
    closing = g.line_number(GUIDE_ON_BRANCH, "A new closing paragraph.")

    found = core.evaluate(
        r"""([intro, closing]) => {
      const R = window.CoDuck, f = window.testFile;
      const text = (el) => el.textContent.replace(/\s+/g, " ").trim();
      const root = R.renderMarkdown(f.newText);
      document.body.appendChild(root);
      R.markBlocks(root, R.fileRows(f, "full"));
      return {
        rows: root.querySelectorAll("tr").length,
        mappedRows: root.querySelectorAll("tr[data-ls]").length,
        intro: text(R.blockForLine(root, intro)),
        added: [...root.querySelectorAll(".cd-block-added")].map(text),
        changed: [...root.querySelectorAll(".cd-block-changed")].map(text),
        closing: text(R.blockForLine(root, closing)),
      };
    }""",
        [intro, closing],
    )

    assert found["rows"] == found["mappedRows"] == 3
    assert found["intro"] == "The introduction stays as it is."
    assert found["closing"] == "A new closing paragraph."
    assert found["added"] == ["Added at the end", "A new closing paragraph."]
    assert found["changed"] == ["beta three", "The second paragraph in its new wording."]


def test_suggestions_and_old_side_anchors(core):
    load(core, "code.py")
    changed = g.line_number(CODE, "VALUE = 1")

    found = core.evaluate(
        """(line) => {
      const R = window.CoDuck, f = window.testFile;
      const anchor = { path: f.path, side: "old", startLine: line, endLine: line };
      const lines = R.anchorLines(f.oldText, anchor);
      return {
        lines,
        matches: R.fileRows(f, "hunks").filter((r) => R.rowMatchesAnchor(r, anchor)).map((r) => [r.type, r.text]),
        segments: R.parseBody("a\\n```suggestion\\nx\\ny\\n```\\nb").map((s) => s.kind),
        body: R.renderBody("Better:\\n\\n```suggestion\\nVALUE = 3\\n```", lines),
      };
    }""",
        changed,
    )

    assert found["lines"] == ["VALUE = 1"]
    assert found["matches"] == [["del", "VALUE = 1"]]
    assert found["segments"] == ["md", "suggestion", "md"]
    assert 'cd-sg-del"><span class="cd-sg-sign">-</span>VALUE = 1' in found["body"]
    assert 'cd-sg-add"><span class="cd-sg-sign">+</span>VALUE = 3' in found["body"]


def test_suggestions_are_fences_named_suggestion_and_hold_any_backticks(core):
    found = core.evaluate(r"""() => {
      const R = window.CoDuck;
      const kinds = (body) => R.parseBody(body).map((s) => s.kind);
      const fenced = ["```python", "print(1)", "```"];
      return {
        named: kinds("```suggestion-example\nx\n```"),
        inside: kinds("````md\n```suggestion\nx\n```\n````"),
        text: kinds("a\n```suggestion\nx\n```\nb"),
        round: R.parseBody("Better:\n\n" + R.suggestionBlock(fenced)).map((s) => s.lines || s.kind),
        fenced,
      };
    }""")

    assert found["named"] == ["md"]
    assert found["inside"] == ["md"]
    assert found["text"] == ["md", "suggestion", "md"]
    assert found["round"] == ["md", found["fenced"]]


F = "```"

# Suggestion fences in and out of lists, quotes, other fences and code, with lazy lines, tabs and odd info strings.
FENCE_BODIES = [
    f"Shorter.\n\n{F}suggestion\nWhen x.\n{F}",
    f"{F}suggestion\n{F}",
    f"{F}suggestion\na\n\nb\n{F}\n",
    f"{F}suggestion\nunclosed\nlines",
    f"{F}suggestion\nunclosed with a newline\n",
    f"{F}suggestion\nunclosed with a blank line\n\n",
    f"{F} suggestion \nx\n{F}",
    f"{F}suggestion-x\nx\n{F}",
    f"{F}suggestion `x`\nx\n{F}",
    f"~~~suggestion\nwith {F} inside\n~~~",
    "~~~ suggestion `ok`\nx\n~~~",
    f"- a\n  {F}suggestion\n  x\n  {F}",
    f"- a\n{F}suggestion\nx\n{F}",
    f"- a\nlazy\n  {F}suggestion\n  x\n  {F}",
    f"- a\n\nlazy\n  {F}suggestion\n  x\n  {F}",
    f"1. a\n   {F}suggestion\n   x\n   {F}",
    f"1. a\n  {F}suggestion\n  x\n  {F}",
    f"text\n- item\n  {F}suggestion\n  x\n  {F}",
    f"text\n2. item\n   {F}suggestion\n   x\n   {F}",
    f"text\n-\n  {F}suggestion\n  x\n  {F}",
    f"> {F}suggestion\n> x\n> {F}",
    f"> quote\n{F}suggestion\nx\n{F}",
    f"> quote\nlazy\n> {F}suggestion\n> x",
    f"> {F}\n> code\nlazy\n  {F}suggestion\n  x\n  {F}",
    f"{F}{F[0]}\n{F}suggestion\nx\n{F}\n{F}{F[0]}",
    f"    {F}suggestion\n    x\n    {F}",
    f"para\n    {F}suggestion\n    x",
    f"   {F}suggestion\n    four\n  two\n {F}",
    f"\t{F}suggestion\nx\n{F}",
    f"  {F}suggestion\n\t\tx\n   {F}",
    f"{F}suggestion\none\n{F}\n\n{F}suggestion\ntwo\n{F}",
    f"{F}suggestion\nx\n  {F}  \ny\n{F}",
    f"{F}suggestion\nx\n{F}{F[0]}\ny",
    f"{F}{F[0]}suggestion\nx\n{F}\ny\n{F}{F[0]}",
    f"# Heading\n{F}suggestion\nx\n{F}",
    f"- a\n  - b\nlazy\n  {F}suggestion\n  x\n  {F}",
    f"- a\n  - b\n\n    {F}suggestion\n    x\n    {F}",
    f"* * *\n{F}suggestion\nx\n{F}",
    f"-\n\n  {F}suggestion\n  x\n  {F}",
    f"-\n  {F}suggestion\n  x\n  {F}",
    f"- a\n___\n  {F}suggestion\n  x\n  {F}",
    f"| a | b |\n| - | - |\n{F}suggestion\nx\n{F}",
    f"<div>\n{F}suggestion\nx\n{F}\n</div>",
    f"a\r\n{F}suggestion\r\nx\r\n{F}\r\n",
    f"10. a\n    {F}suggestion\n    x\n    {F}",
    f"-    a\n  {F}suggestion\n  x\n  {F}",
    f"-     code\n  {F}suggestion\n  x\n  {F}",
    f"> - a\n>   {F}suggestion\n>   x",
    f"- > a\n  > {F}suggestion\n  > x",
    f"[ref]: /url\n{F}suggestion\nx\n{F}",
    f"a\n=\n{F}suggestion\nx\n{F}",
    f"- a\n\n      code\n  {F}suggestion\n  x",
    f"1) a\n2) b\n   {F}suggestion\n   x",
    f"- a\n+ b\n  {F}suggestion\n  x",
    f"- a\n * b\n   {F}suggestion\n   x",
    f"- {F}\n{F}suggestion\nx\n{F}",
    f"- a\n\n  {F}{F[0]}\n{F}suggestion\nx\n{F}\n  {F}{F[0]}",
    f">\t{F}suggestion\n>\tx",
    f">> {F}suggestion\n>> x",
    f"> a\n- b\n  {F}suggestion\n  x",
    f"  - a\n    {F}suggestion\n    x",
    f"  - a\n  {F}suggestion\n  x",
    f"   - a\n   {F}suggestion\n   x",
    f"- a\n # h\n  {F}suggestion\n  x",
    f"- a\n  b\n\n  c\n {F}suggestion\n x\n {F}",
    f"1. a\n\n   - b\n\n     {F}suggestion\n     x",
    f"text\n1. item\n   {F}suggestion\n   x",
    f"text\n01. item\n   {F}suggestion\n   x",
    f"a\n\n-\n\n  {F}suggestion\n  x",
    f"{F}suggestion\n{F}\n{F}suggestion\nsecond\n{F}",
    "~~~~suggestion\nx\n~~~\ny\n~~~~",
    f"{F}suggestion\nx\n    {F}\ny\n{F}",
    f"{F}suggestion\nx\n   {F}\ny",
    f"- a\n   > {F}suggestion\n   > x",
    f"*\ta\n  {F}suggestion\n  x",
    f"-\ta\n    {F}suggestion\n    x",
    f"- a\n\t{F}suggestion\n\tx",
    f"1.\ta\n    {F}suggestion\n    x",
    "a\n```suggestion\nx\n```\nb",
    f"> a\n>\n{F}suggestion\nx",
    f"- a\n-\n{F}suggestion\nx",
    f"- [ ] task\n  {F}suggestion\n  x",
    f"> - a\nlazy\n>   {F}suggestion\n>   x",
]


def test_the_server_finds_the_suggestions_the_page_finds(core):
    on_page = core.evaluate(
        "(bodies) => bodies.map((b) => window.CoDuck.parseBody(b).filter((s) => s.kind === 'suggestion').map((s) => s.lines))",
        FENCE_BODIES,
    )

    assert {body: found for body, found in zip(FENCE_BODIES, on_page, strict=True) if suggestions(body) != found} == {}
    assert sum(1 for found in on_page if found) > 20


def test_sync_scroll_aligns_the_source_row_and_its_rendered_block(core):
    load(core, "guide.md")
    line = g.line_number(GUIDE_ON_BRANCH, "## Section 30")

    found = core.evaluate(
        """(line) => {
      const R = window.CoDuck, f = window.testFile;
      const style = document.createElement("style");
      style.textContent = ".tpane{position:fixed;top:0;height:400px;width:600px;overflow:auto;background:#fff;z-index:99}.trow{height:20px;white-space:pre;overflow:hidden}";
      document.head.appendChild(style);
      const source = document.createElement("div");
      const rendered = document.createElement("div");
      source.className = rendered.className = "tpane";
      rendered.style.left = "620px";
      document.body.append(source, rendered);
      const rows = R.fileRows(f, "full");
      source.innerHTML = rows.map((r) => `<div class="trow"${r.newNo != null ? ` data-new="${r.newNo}"` : ""}>${R.escapeHtml(r.text)}</div>`).join("");
      const root = R.renderMarkdown(f.newText);
      rendered.appendChild(root);
      const sync = R.syncScroll(source, rendered, root);
      source.scrollTop = source.querySelector(`[data-new="${line}"]`).offsetTop;
      sync.fromDiff();
      const top = rendered.getBoundingClientRect().top;
      const shown = R.leafBlocks(root).find((b) => b.getBoundingClientRect().bottom > top + 1);
      const fromDiff = [Number(shown.dataset.ls), Number(shown.dataset.le), shown.textContent];
      rendered.scrollTop = 0;
      sync.fromRendered();
      return { fromDiff, sourceTop: source.scrollTop };
    }""",
        line,
    )

    assert found["fromDiff"] == [line, line, "Section 30"]
    assert found["sourceTop"] < 60


def test_mermaid_is_not_fetched_for_a_page_without_a_diagram(core):
    core.locator("[data-cd=tab][data-tab=files]").click()
    core.locator('[data-cd=file][data-path="guide.md"] [data-cd=view][data-view=rendered]').click()

    assert core.evaluate("() => [typeof window.mermaid, document.querySelectorAll('script[src*=mermaid]').length]") == ["undefined", 0]


def test_mermaid_is_fetched_once_and_draws_the_diagrams(repo, coduck, server, note):
    diagram = "```mermaid\ngraph LR\n  A ==> B\n```\n"
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION + "\n" + diagram)))
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(server.url(f"/reviews/{name}"))
            page.wait_for_selector(".desc-inner pre.mermaid svg")
            page.locator("[data-cd=tab][data-tab=files]").click()
            page.locator("[data-cd=tab][data-tab=overview]").click()
            page.wait_for_selector(".desc-inner pre.mermaid svg")

            assert page.evaluate("() => document.querySelectorAll('script[src*=mermaid]').length") == 1
        finally:
            browser.close()


@dataclass(frozen=True)
class Watched:
    """A headless page and the errors its scripts threw."""

    page: Page
    errors: list[str]


@pytest.fixture
def watched():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1400, "height": 900})
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            yield Watched(page, errors)
        finally:
            browser.close()


def open_files(page, server, name: str) -> None:
    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-cd=tab][data-tab=files]").click()


CONSTRUCTOR = "".join(f"line {n}\n" for n in range(1, 31))


def test_files_named_like_object_properties_open_and_expand(repo, coduck, server, note, watched):
    g.commit_on_main(repo, {"constructor": CONSTRUCTOR}, "Add a file named constructor")
    g.merge_into_branch(repo.worktree, "main")
    changed = CONSTRUCTOR.replace("line 1\n", "first\n").replace("line 30\n", "last\n")
    g.commit_files(repo.worktree, {"__proto__": "kept in the open\n", "constructor": changed}, "Add and change oddly named files")
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))

    open_files(watched.page, server, name)
    proto = watched.page.locator('[data-cd=file][data-path="__proto__"]')
    constructor = watched.page.locator('[data-cd=file][data-path="constructor"]')
    expect(proto).to_contain_text("kept in the open")
    proto.locator("[data-act=toggle-file]").click()
    expect(proto).not_to_contain_text("kept in the open")
    proto.locator("[data-act=toggle-file]").click()
    expect(proto).to_contain_text("kept in the open")
    expect(constructor.locator('[data-cd=line][data-side=new][data-line="15"]')).to_have_count(0)
    constructor.locator("[data-act=expand]").first.click()

    expect(constructor.locator('[data-cd=line][data-side=new][data-line="15"]')).to_have_count(1)
    assert watched.errors == []


@pytest.fixture
def rendered_reviews(repo, coduck, note):
    """The names of reviews 1 to 3, each changing one Markdown file: a nested list's parent item, a removal after the last block, a new file."""
    g.commit_on_main(repo, {"nested.md": "- old parent\n  - child\n", "trailing.md": "Keep.\n\nRemove.\n"}, "Add two documents")
    branches = [
        ("nested", {"nested.md": "- new parent\n  - child\n"}),
        ("trailing", {"trailing.md": "Keep.\n"}),
        ("added", {"added.md": "# Guide\n"}),
    ]
    names = []
    for branch, files in branches:
        worktree = g.branch_worktree(repo, branch, files, f"Change the {branch} document")
        names.append(coduck.opened(coduck(worktree, "review", "new", note(f"# Change the {branch} document\n"))))
    return names


@pytest.mark.parametrize(
    ("number", "path", "block", "mark"),
    [
        (1, "nested.md", "li", "cd-block-changed"),
        (2, "trailing.md", "p", "cd-block-changed"),
        (3, "added.md", "h1", "cd-block-added"),
    ],
)
def test_rendered_view_marks_and_navigates_every_change(server, rendered_reviews, watched, number, path, block, mark):
    open_files(watched.page, server, rendered_reviews[number - 1])
    section = watched.page.locator(f'[data-cd=file][data-path="{path}"]')
    section.locator("[data-cd=view][data-view=rendered]").click()

    marked = section.locator(f".{mark}")
    expect(marked).to_have_count(1)
    assert marked.evaluate("(el) => el.tagName.toLowerCase()") == block
    watched.page.keyboard.press("n")
    expect(watched.page.locator("#navpos")).to_have_text("Change 1 of 1")
    assert watched.errors == []


REMOVALS = {
    "refdef.md": ("Keep.\n\nRemove.\n\n[ref]: https://example.test\n", "Keep.\n\n[ref]: https://example.test\n", "p", "Keep."),
    "between.md": ("First.\n\nRemove.\n\nSecond.\n", "First.\n\nSecond.\n", "p", "Second."),
    "child.md": ("- parent\n  - removed\n  - child\n", "- parent\n  - child\n", "li", "child"),
}


@pytest.fixture
def removal_reviews(repo, coduck, note):
    """The names of one review per document of REMOVALS, in their order, each removing lines before others that render
    no block of their own."""
    g.commit_on_main(repo, {path: old for path, (old, _, _, _) in REMOVALS.items()}, "Add the documents")
    names = []
    for n, (path, (_, new, _, _)) in enumerate(REMOVALS.items(), start=1):
        worktree = g.branch_worktree(repo, f"remove-{n}", {path: new}, f"Change {path}")
        names.append(coduck.opened(coduck(worktree, "review", "new", note(f"# Change {path}\n"))))
    return names


@pytest.mark.parametrize("number", [1, 2, 3])
def test_a_removal_marks_the_block_of_the_next_line_kept(server, removal_reviews, watched, number):
    path, (_, _, block, text) = list(REMOVALS.items())[number - 1]
    open_files(watched.page, server, removal_reviews[number - 1])
    section = watched.page.locator(f'[data-cd=file][data-path="{path}"]')
    section.locator("[data-cd=view][data-view=rendered]").click()

    marked = section.locator(".cd-block-changed")
    expect(marked).to_have_count(1)
    assert marked.evaluate("(el) => [el.tagName.toLowerCase(), el.firstChild.textContent.trim()]") == [block, text]
    watched.page.keyboard.press("n")
    expect(watched.page.locator("#navpos")).to_have_text("Change 1 of 1")
    assert watched.errors == []


# A little more lines than a call takes arguments in the Chromium these tests drive, which is about 124,000.
PAST_THE_LIMIT = 130_000
HUGE = """(count) => {
  const lines = Array.from({ length: count }, (_, i) => `line ${i + 1}`);
  const hunk = { oldStart: 0, oldLines: 0, newStart: 1, newLines: count, header: "", lines: lines.map((text, i) => ({ type: "+", text, newNo: i + 1 })) };
  const file = { path: "huge.txt", language: "plaintext", oldText: null, newText: lines.join("\\n") + "\\n", hunks: [hunk] };
  const R = window.CoDuck;
  return [R.fileRows(file, "hunks").length, R.fileRows(file, "full").length, R.suggestionBlock(lines).split("\\n").length];
}"""


def test_the_rows_of_a_change_and_a_suggestion_of_more_lines_than_a_call_takes_are_built(core):
    built = core.evaluate(HUGE, PAST_THE_LIMIT)

    assert built == [PAST_THE_LIMIT + 1, PAST_THE_LIMIT, PAST_THE_LIMIT + 3]


def test_a_file_that_fails_to_load_shows_its_error_and_the_rest_of_the_review(repo, coduck, server, note, watched):
    name = coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))
    watched.page.route("**/file?path=calc.py*", lambda route: route.fulfill(status=500, content_type="application/json", body='{"error": "file unavailable"}'))

    watched.page.goto(server.url(f"/reviews/{name}"))
    expect(watched.page.locator("body")).to_contain_text("The notes gain a fourth item.")
    watched.page.locator("[data-cd=tab][data-tab=files]").click()

    expect(watched.page.locator('[data-cd=file][data-path="calc.py"]')).to_contain_text("file unavailable")
    expect(watched.page.locator('[data-cd=file][data-path="notes.txt"]')).to_contain_text("delta")
    assert watched.errors == []


RULE = "-" * 3
RENDERED = "const el = R.renderMarkdown(args[0], args[1]); return [el.querySelectorAll('[data-cd=header]').length, el.querySelectorAll('[data-cd=header-problem]').length];"


def run(page, body: str, *args):
    """Runs a function body on the page's CoDuck, as R, with args."""
    return page.evaluate(f"(args) => {{ const R = window.CoDuck; {body} }}", list(args))


def test_a_header_renders_as_the_readers_read_it(core):
    closed_by_windows = f"{RULE}\nstate: todo\n{RULE}\r\n\n# T\n"
    all_windows = f"{RULE}\r\nstate: todo\r\n{RULE}\r\n\r\n# T\r\n"
    unclosed = f"{RULE}\nstate: todo\n\n# T\n"
    unreadable = f"{RULE}\nstate: todo\nreview:\n  number: 3\n{RULE}\n\n# T\n"
    unread = [closed_by_windows, all_windows, unclosed, unreadable]

    assert run(core, RENDERED, f"{RULE}\nstate: todo\n{RULE}\n\n# T\n", "notes.md") == [1, 0]
    assert [run(core, RENDERED, text, "notes.md") for text in unread] == [[0, 0]] * len(unread)
    assert [[run(core, "return R.renderMarkdown(args[0], args[1]).innerHTML;", text, path) for path in ("t.task.md", "e.epic.md")] for text in unread] == [
        [run(core, "return R.renderMarkdown(args[0], args[1]).innerHTML;", text, "notes.md")] * 2 for text in unread
    ]
    assert run(core, "return [R.parseHeader(args[0]).unclosed, R.parseHeader(args[1]).crlf];", closed_by_windows, all_windows) == [True, True]
    a_return_inside = f"{RULE}\nstate: todo\nnote: a\r\r- [ ] in the header\n{RULE}\n\n- [ ] in the text\n"
    assert run(core, "const el = R.renderMarkdown(args[0], 'notes.md'); return [el.querySelectorAll('[data-cd=header] tr').length, el.querySelectorAll('[data-cd=checkbox]').length];", a_return_inside) == [2, 1]


def test_boxes_are_read_as_markdown_reads_them(core):
    boxes = "const found = [...R.renderMarkdown(args[0], 'notes.md').querySelectorAll('[data-cd=checkbox]')]; return [found.length, found.filter((b) => b.checked).length, found.map((b) => b.dataset.line)];"
    head = f"{RULE}\nstate: todo\n{RULE}\n\n"
    marked = head + "```md\n# In code\n- [x] in code\n```\n\n# The `real` title\n\n- [x] one\n- [ ] two\n> - [x] quoted\n\n[ ] no list\n"
    no_boxes = "- \\[ ] escaped\n- &#91; ] an entity\n- [x]no space\n- [x] a box\n"

    assert run(core, boxes, marked) == [3, 2, ["12", "13", "14"]]
    assert run(core, boxes, head + no_boxes) == [1, 1, ["8"]]


def test_waiting_changes_lie_over_the_head(core):
    def laid(body: str, *args):
        return run(core, body, *args)

    lay = "const [head, edits, drafts] = args; const o = R.overlay(new Map(Object.entries(head)), edits, drafts); return [Object.fromEntries(o.files), Object.fromEntries(o.marks)];"
    head = {"a.md": "A", "b.md": "B", "e.md": "E", "notes.md": "N"}

    def pending(eid, path, after, current=True, **more):
        return {"id": eid, "path": path, "state": "pending", "after": after, "current": current} | more

    def none(**marks):
        return {"draft": None, "builds": [], "taken": False} | marks

    assert laid(lay, head, [], []) == [{k: v for k, v in head.items()}, {}]
    one = laid(lay, head, [pending("e1", "a.md", "A1"), {"id": "e0", "path": "a.md", "state": "taken", "after": "old"}, pending("e9", "notes.md", "N1")], [])
    assert one == [head | {"a.md": "A1", "notes.md": "N1"}, {"a.md": none(builds=["e1"]), "notes.md": none(builds=["e9"])}]
    assert laid(lay, head, [pending("e1", "a.md", "A1"), pending("e2", "a.md", "A2")], []) == [head, {"a.md": none()}]
    assert laid(lay, head, [pending("e1", "a.md", "A1", current=False)], []) == [head, {"a.md": none()}]
    assert laid(lay, head, [{"id": "e1", "path": "a.md", "state": "pending", "current": True}], []) == [head, {"a.md": none()}]
    added = laid(lay, head, [pending("e1", "new.md", "NEW"), pending("e2", "b.md", None)], [])
    assert added == [{"a.md": "A", "e.md": "E", "notes.md": "N", "new.md": "NEW"}, {"new.md": none(builds=["e1"]), "b.md": none(builds=["e2"])}]
    drafted = laid(lay, head, [pending("e1", "a.md", "A1")], [{"id": "d1", "kind": "edit", "path": "a.md", "text": "A2", "current": True, "replaces": ["e1"]}, {"id": "d2", "kind": "reply", "thread": "t", "body": "x"}])
    assert drafted == [head | {"a.md": "A2"}, {"a.md": none(draft="d1", builds=["e1"])}]
    stale_draft = laid(lay, head, [], [{"id": "d1", "kind": "edit", "path": "e.md", "text": "E2", "current": False}])
    assert stale_draft == [head, {"e.md": none(draft="d1")}]
    withdrawn = laid(lay, head, [pending("e1", "a.md", "A1")], [{"id": "d1", "kind": "withdraw", "edit": "e1"}])
    assert withdrawn == [head, {"a.md": none()}]
    two = laid(lay, head, [pending("e1", "a.md", "A1"), pending("e2", "a.md", "A2")], [{"id": "d1", "kind": "withdraw", "edit": "e1"}])
    assert two == [head | {"a.md": "A2"}, {"a.md": none(builds=["e2"])}]
    pulled = {"id": "e1", "path": "a.md", "state": "taken", "after": "A1", "current": True, "seq": 2}
    assert laid(lay, head, [pulled, pulled | {"id": "e0", "path": "b.md", "current": False}], []) == [head | {"a.md": "A1"}, {"a.md": none(taken=True)}]
    assert laid(lay, head, [pulled | {"seq": 1}, pending("e2", "a.md", "A2", seq=2)], []) == [head | {"a.md": "A1"}, {"a.md": none(taken=True)}]
    assert laid(lay, head, [pending("e0", "a.md", "A0", seq=1), pulled], []) == [head | {"a.md": "A1"}, {"a.md": none(taken=True)}]
    replaced_then_pulled = [{"id": "e0", "path": "a.md", "state": "withdrawn", "replacedBy": "e1"}, pulled | {"current": False}]
    assert laid(lay, head, replaced_then_pulled, [{"id": "d1", "kind": "edit", "path": "a.md", "text": "A3", "current": True, "replaces": ["e0"]}]) == [head, {"a.md": none(draft="d1")}]
    on_a_pulled_edit = laid(lay, head, [pulled | {"current": False}], [{"id": "d1", "kind": "edit", "path": "a.md", "text": "A3", "current": True, "replaces": ["e1"]}])
    assert on_a_pulled_edit == [head, {"a.md": none(draft="d1")}]
    before_the_text_was_kept = {k: v for k, v in pulled.items() if k != "after"}
    assert laid(lay, head, [before_the_text_was_kept], []) == [head, {"a.md": none(taken=True)}]
    assert laid(lay, head, [pulled | {"id": "e0", "seq": 1}, pulled | {"after": "A2"}], []) == [head | {"a.md": "A2"}, {"a.md": none(taken=True)}]
    over = laid(lay, head, [pulled], [{"id": "d1", "kind": "edit", "path": "a.md", "text": "A3", "current": True}])
    assert over == [head | {"a.md": "A3"}, {"a.md": none(draft="d1", taken=True)}]
    only_this = "const [head, edits] = args; const o = R.overlay(new Map(Object.entries(head)), edits, [], (path) => path === 'notes.md'); return [o.files.get('notes.md'), Array.from(o.marks.keys())];"
    assert laid(only_this, head, [pending("e9", "notes.md", "N1"), pending("e1", "a.md", "A1")]) == ["N1", ["notes.md"]]
    removed = laid(lay, head, [], [{"id": "d1", "kind": "edit", "path": "b.md", "text": None, "current": True}])
    assert removed == [{k: v for k, v in head.items() if k != "b.md"}, {"b.md": none(draft="d1")}]


# How each text renders a link to each address: its tag, hook, kind, name, address and target, the path of a file of
# the branch it names, and the note of one that leads nowhere.
THING_LINKS = """(hrefs) => {
  const R = window.CoDuck;
  const inside = (html) => Object.assign(document.createElement("div"), { innerHTML: html });
  const texts = {
    thing: (md) => R.renderMarkdown(md, "issues/1-a-thing.md", { things: true, part: true, assets: true }),
    comment: (md) => inside(R.renderBody(md, [], { doc: "issues/1-a-thing.md", things: true, assets: true })),
    description: (md) => R.renderMarkdown(md, undefined, { assets: true }),
    message: (md) => inside(R.renderBody(md, [], { assets: true })),
  };
  const read = (el) => el && { tag: el.tagName.toLowerCase(), cd: el.dataset.cd || null, kind: el.dataset.kind || null, name: el.dataset.name || null, thread: el.dataset.thread || null, message: el.dataset.message || null, href: el.getAttribute("href"), target: el.getAttribute("target"), path: el.dataset.path || null, note: el.dataset.note || null };
  return Object.fromEntries(Object.entries(texts).map(([text, render]) => [text, hrefs.map((href) => read(render(`[it](${href})`).querySelector("a, span.cd-nolink")))]));
}"""
THING_TEXTS = ("thing", "comment")
REVIEW_TEXTS = ("description", "message")
# An address of a thing's page and the kind, the name and the address of the link it is, rule 499.
PAGES = {
    "/issues/12-a": ("issue", "12-a", "/issues/12-a"),
    "/issues/12-a#user-content-x": ("issue", "12-a", "/issues/12-a#user-content-x"),
    "/issues/a%2Fb": ("issue", "a/b", "/issues/a%2Fb"),
    "/projects/1-the-feed": ("project", "1-the-feed", "/projects/1-the-feed"),
    "/products/1-coduck": ("product", "1-coduck", "/products/1-coduck"),
}
# The address of a thread of an issue or a project, and of a comment in it, root relative or in full on this server,
# with the kind, the name, the thread and the comment's number it names and the address of the link it is.
THREADS = {
    "/issues/12-a/thread/5b": ("issue", "12-a", "5b", None, "/issues/12-a/thread/5b"),
    "/issues/12-a/thread/5b/3": ("issue", "12-a", "5b", "3", "/issues/12-a/thread/5b/3"),
    "/projects/1-the-feed/thread/5b": ("project", "1-the-feed", "5b", None, "/projects/1-the-feed/thread/5b"),
    "/issues/a%2Fb/thread/5b#x": ("issue", "a/b", "5b", None, "/issues/a%2Fb/thread/5b#x"),
    "LOCAL/issues/12-a/thread/5b": ("issue", "12-a", "5b", None, "/issues/12-a/thread/5b"),
    "/projects/1-the-feed/thread/5b?tab=brief": ("project", "1-the-feed", "5b", None, "/projects/1-the-feed/thread/5b"),
    "LOCAL/projects/1-the-feed/thread/5b?tab=brief": ("project", "1-the-feed", "5b", None, "/projects/1-the-feed/thread/5b"),
    "/issues/12-a/thread/5b/%31": ("issue", "12-a", "5b", "1", "/issues/12-a/thread/5b/%31"),
}
# An address that is no thing's page and stays as it was: what a text of a thing makes of it, the address of the
# page of its file or None where it leads nowhere, and the path of the file of the branch it names in a review's text.
PATHS = {
    "/products/1-coduck/thread/5b": (None, "products/1-coduck/thread/5b"),
    "issues/12-a": (None, "issues/12-a"),
    "/issues/12-a.md": ("/issues/12-a", "issues/12-a.md"),
}
# Addresses no text reads as a thing's page.
NO_PAGES = ["/issues/12-a?tab=brief", "/issues/12-a/b", "/issues/", "/reviews/12-a", "https://example.test/issues/12-a", "https://example.test/issues/12-a/thread/5b", "/issues/12-a/thread/5b/x", "/issues/12-a/thread/"]


def test_the_address_of_a_things_page_is_read_before_the_path(core):
    here = core.evaluate("() => location.origin")
    threads = {href.replace("LOCAL", here): want for href, want in THREADS.items()}
    hrefs = [*PAGES, *threads, *PATHS, *NO_PAGES]

    found = core.evaluate(THING_LINKS, hrefs)

    wrong = {}
    for text, links in found.items():
        for href, got in zip(hrefs, links, strict=True):
            if href in threads:
                kind, name, tid, number, address = threads[href]
                want = {"cd": "thing-link", "kind": kind, "name": name, "thread": tid, "message": number, "href": address, "target": None if text in THING_TEXTS else "_blank"}
                ok = got is not None and all(got[key] == value for key, value in want.items())
            elif href in PAGES:
                kind, name, address = PAGES[href]
                want = {"cd": "thing-link", "kind": kind, "name": name, "href": address, "target": None if text in THING_TEXTS else "_blank"}
                ok = got is not None and all(got[key] == value for key, value in want.items())
            elif href in PATHS:
                page, path = PATHS[href]
                if text in REVIEW_TEXTS:
                    ok = got is not None and got["tag"] == "a" and got["path"] == path
                elif page is None:
                    ok = got is not None and got["tag"] == "span" and got["note"] == "not in the state repository"
                else:
                    ok = got is not None and got["href"] == page
                ok = ok and got["cd"] != "thing-link"
            else:
                ok = got is None or got["cd"] != "thing-link"
                # An address of another server stays a link of its own, opened in a tab of its own.
                if href.startswith("https://"):
                    ok = got is not None and got["tag"] == "a" and got["href"] == href and got["target"] == "_blank"
            if not ok:
                wrong[f"{href} in a {text}"] = got
    assert wrong == {}


# A link written out is one as GitHub takes it; a bare name with a dot stays text, whatever its ending.
WRITTEN_OUT = {
    "https://example.test/a": "https://example.test/a",
    "http://example.test": "http://example.test",
    "www.example.com": "http://www.example.com",
    "ada@example.com": "mailto:ada@example.com",
    "HTTPS://EXAMPLE.COM": "HTTPS://EXAMPLE.COM",
    "www.example.com:8080": "http://www.example.com:8080",
    "http://127.0.0.1:8090/x": "http://127.0.0.1:8090/x",
}
BARE = ["MORNING.md", "notes.py", "run.sh", "lib.rs", "example.com", "AGENTS.md", "notes.py:42", "MORNING.md:12", "example.com:8080/x", "duckdb.org/docs"]
# A bare name with a percent escape is text too, but shows as markdown-it's linkify spells it, the escape decoded.
RESPELLED = {"example.com/a%20b.pdf": "example.com/a b.pdf", "x.io/a%5Fb": "x.io/a_b"}
LINKIFIED = """(texts) => {
  const R = window.CoDuck;
  const inside = (html) => Object.assign(document.createElement("div"), { innerHTML: html });
  const renders = [
    (md) => R.renderMarkdown(md, "issues/1-a-thing.md", { things: true, part: true, assets: true }),
    (md) => inside(R.renderBody(md, [], { doc: "issues/1-a-thing.md", things: true, assets: true })),
    (md) => R.renderMarkdown(md, undefined, { assets: true }),
    (md) => inside(R.renderBody(md, [], { assets: true })),
    (md) => inside(R.renderInline(md, md)),
  ];
  return texts.map((text) => renders.map((render) => { const el = render(`Read ${text} today.`); const a = el.querySelector("a"); return [a ? a.getAttribute("href") : null, el.textContent]; }));
}"""


def test_a_bare_name_with_a_dot_is_text_and_a_written_out_address_a_link(core):
    texts = [*WRITTEN_OUT, *BARE, *RESPELLED]

    found = core.evaluate(LINKIFIED, texts)

    wrong = {}
    for text, seen in zip(texts, found, strict=True):
        want = WRITTEN_OUT.get(text)
        if any(href != want or RESPELLED.get(text, text) not in shown for href, shown in seen):
            wrong[text] = seen
    assert wrong == {}
