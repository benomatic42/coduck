"""Rules 275 to 279 and 298 to 304 in the page: pictures and files attached to things. Every text box of the state
repository offers Attach, by its button and by a paste or a drop of files: at the caret each file puts a placeholder,
then the answer's Markdown, and the file is on main under its thing's folder. A paste that carries text pastes the
text; a refusal takes its placeholder out and keeps what was typed; an upload finds its place again after a redraw. An
asset image fits the text and opens whole in a new tab, every other asset downloads, an SVG among them; an image that
is no asset stays as 1.2.0 has it; a link to an asset that is not there shows broken. A review's texts know assets by
their path from the root, a branch's Markdown files do not, and a thing's text and comments resolve a relative path
from the thing's file. No Attach where the text cannot be saved or the thing has no name yet. Driven through the
data-cd hooks; a paste and a drop are events made in the page that carry their files, the button goes through the
file chooser, and no request leaves the test's server."""

import base64
import re
import struct
import time
import zlib
from collections.abc import Sequence
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Locator, Page, Route, expect

import assetcases as ac
import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
import statefixtures as sf
from pagefixtures import cd

ISSUE = ac.ISSUE
PAGER = "13-the-pager"
PROJECT = "1-the-feed"
PRODUCT = rp.PRODUCT
ISSUE_TEXT = "The board forgets its filter after a reload.\n\nIt shows every issue again."
BRIEF = "The feed shows the latest issues.\n\nIt folds what is old."
PRODUCT_TEXT = "Code reviews kept in git."
FILES = {
    f"products/{PRODUCT}.md": sf.product("CoDuck", origin=g.ORIGIN, labels=["core", "page"], text=PRODUCT_TEXT),
    f"projects/{PROJECT}.md": sf.project("The feed", issues=[ISSUE], text=BRIEF),
    f"issues/{ISSUE}.md": sf.issue("The board forgets its filter", state="todo", text=ISSUE_TEXT),
}
BEFORE, AFTER = "Before the picture.\n", "\nAfter the picture."
TITLE = "Attach a file; or paste or drop it into the text"
NOT_ATTACHED = "Not attached: "
TOO_BIG = "a file attached holds at most 5,242,880 bytes (5 MB)"


def png(width: int, height: int) -> bytes:
    """A picture of width by height pixels of one colour."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    rows = b"".join(b"\x00" + b"\x80\x40\x20" * width for _ in range(height))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


CRASH = png(4, 3)
WIDE = png(3000, 4)
NOTES = b"Notes taken while the board was slow.\n"
FLAME = b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10"/></svg>\n'
PDF = b"%PDF-1.4\n% an invented plan\n"


# ==== files carried by an event made in the page


def file_of(name: str, kind: str, data: bytes | None = None, size: int = 0) -> list:
    """A file as the page builds it: its name, its type, and its bytes, or size bytes of zero when data is None."""
    return [name, kind, None if data is None else base64.b64encode(data).decode(), size]


CARRY = """(files) => {
  const data = new DataTransfer();
  for (const [name, type, b64, size] of files) {
    const bytes = b64 === null ? new Uint8Array(size) : Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
    data.items.add(new File([bytes], name, { type }));
  }
  return data;
}"""
PASTE = f"""([files, text, at]) => {{
  const data = ({CARRY})(files);
  if (text !== null) data.setData("text/plain", text);
  const field = document.activeElement;
  if (at !== null) field.setSelectionRange(at, at);
  return field.dispatchEvent(new ClipboardEvent("paste", {{ clipboardData: data, bubbles: true, cancelable: true }}));
}}"""
DROP = f"""(field, [files, at]) => {{
  const data = ({CARRY})(files);
  field.focus();
  if (at !== null) field.setSelectionRange(at, at);
  field.dispatchEvent(new DragEvent("dragover", {{ dataTransfer: data, bubbles: true, cancelable: true }}));
  return field.dispatchEvent(new DragEvent("drop", {{ dataTransfer: data, bubbles: true, cancelable: true }}));
}}"""


def paste(field: Locator, files: Sequence[list], text: str | None = None, at: int | None = None) -> bool:
    """Pastes the files, and the text when given, at the caret, at at when given; answers whether the page left the
    paste to the browser. As a reader's paste, it goes to the field that has the focus when it happens, which a
    redraw of the page keeps, never to the field as found a moment before, which a redraw may have replaced."""
    field.focus()
    return field.page.evaluate(PASTE, [list(files), text, at])


def drop(field: Locator, files: Sequence[list], at: int | None = None) -> None:
    field.evaluate(DROP, [list(files), at])


def placeholder(name: str) -> str:
    return f"![Uploading {name}…]()"


def typed(field: Locator, before: str = BEFORE, after: str = AFTER) -> int:
    """Types the words before and after into the field, and answers the place of the caret between them."""
    expect(field).to_be_visible()
    field.fill(before + after)
    return len(before)


def expect_inserted(field: Locator, lines: Sequence[str], before: str = BEFORE, after: str = AFTER, timeout: float = 10) -> None:
    """Waits until the field holds the words before, then these lines, one per line, then the words after; the line
    breaks around what went in are not pinned."""
    value = ""
    deadline = time.monotonic() + timeout
    while True:
        value = field.input_value()
        if value.startswith(before) and value.endswith(after) and len(value) >= len(before) + len(after):
            middle = value[len(before) : len(value) - len(after)]
            if [line for line in middle.split("\n") if line.strip()] == list(lines) and all(line.strip() == line for line in middle.split("\n") if line.strip()):
                return
        if time.monotonic() > deadline:
            raise AssertionError(f"the field holds {value!r}, not {before!r}, then {list(lines)}, then {after!r}")
        time.sleep(0.05)


def route_of(folder: str, name: str) -> str:
    return f"/api/{folder}/{name}/assets"


def stored(isolated, path: str) -> bytes | None:
    """The bytes of the file at path on main of the test's state repository, None while there is none."""
    try:
        return sf.git_bytes(sf.state_path(isolated), "cat-file", "blob", f"{sf.MAIN}:{path}")
    except g.GitError:
        return None


def assets_on_main(isolated) -> list[str]:
    return sorted(path for path in sf.entries_at(sf.state_path(isolated)) if path.startswith("assets/"))


def uploads(page: Page) -> list[str]:
    """The path of every upload the page sends from now on."""
    found: list[str] = []
    page.on("request", lambda request: found.append(urlsplit(request.url).path) if request.method == "POST" and urlsplit(request.url).path.endswith("/assets") else None)
    return found


def asset_image(scope: Locator, address: str) -> Locator:
    return scope.locator(f'{cd("asset-image")}[href="{address}"]')


def asset_file(scope: Locator, address: str) -> Locator:
    return scope.locator(f'{cd("asset-file")}[href="{address}"]')


def asset_at(folder: str, name: str, file: str) -> str:
    return f"/assets/{folder}/{name}/{file}"


def offline(page: Page, stubs: dict[str, bytes] | None = None) -> tuple[list[str], list[str]]:
    """Routes every request of the page's context: one to the test's server goes on, one to a stubbed address gets
    its picture, and any other is refused; answers the stubbed addresses asked and the others, which fail the test."""
    asked: list[str] = []
    strays: list[str] = []

    def handle(route: Route) -> None:
        url = route.request.url
        if (urlsplit(url).hostname or "") == "127.0.0.1":
            route.fallback()
        elif stubs and url in stubs:
            asked.append(url)
            route.fulfill(status=200, content_type="image/png", body=stubs[url])
        else:
            strays.append(url)
            route.abort()

    page.context.route("**/*", handle)
    return asked, strays


def seeded(isolated, files: dict[str, str] | None = None) -> pf.State:
    return rp.seeded(isolated, FILES | dict(files or {}))


# ==== the boxes of rule 298


class Box:
    """A text box of rule 298: how a test opens it on a seeded page, the thing its files go to, and the kind the
    subject of an attach names."""

    def __init__(self, case: str, folder: str, kind: str, review: bool = False) -> None:
        self.case, self.folder, self.kind, self.review = case, folder, kind, review


BOXES = [
    Box("the text of an issue", "issues", "issue"),
    Box("the text of a project", "projects", "project"),
    Box("the text of a product", "products", "product"),
    Box("a new comment on an issue", "issues", "issue"),
    Box("a reply on an issue", "issues", "issue"),
    Box("a comment on a passage of an issue", "issues", "issue"),
    Box("a new comment on a project", "projects", "project"),
    Box("a reply on a project", "projects", "project"),
    Box("a comment on a passage of a project", "projects", "project"),
    Box("a review's thread on lines", "reviews", "review", True),
    Box("a review's thread on a file as a whole", "reviews", "review", True),
    Box("a reply in a review", "reviews", "review", True),
    Box("the conversation of a review", "reviews", "review", True),
    Box("a drafted thread changed", "reviews", "review", True),
    Box("the summary of Post all", "reviews", "review", True),
    Box("the description of a review", "reviews", "review", True),
    Box("a note of a review", "reviews", "review", True),
]


def opened_box(box: Box, page: Page, server, threads: dict[str, str], review: str | None) -> tuple[Locator, str]:
    """Opens the box on its page and answers its field and the name of the thing its files go to."""
    comments = page.locator(cd("comments"))
    if box.folder in ("issues", "projects") or box.folder == "products":
        address = {"issues": f"/issues/{ISSUE}", "projects": f"/projects/{PROJECT}?tab=brief", "products": f"/products/{PRODUCT}"}[box.folder]
        name = {"issues": ISSUE, "projects": PROJECT, "products": PRODUCT}[box.folder]
        page.goto(server.url(address))
        if box.case.startswith("the text"):
            page.locator(cd("text-edit")).first.click()
            return page.locator(cd("text-input")), name
        if box.case.startswith("a new comment"):
            return comments.locator(cd("composer", thread="")).locator(cd("cmp-text")), name
        if box.case.startswith("a reply"):
            thread = page.locator(cd("thread", thread=threads[box.folder]))
            thread.locator(cd("thread-reply")).click()
            return thread.locator(cd("composer", thread=threads[box.folder])).locator(cd("cmp-text")), name
        first = BRIEF.split("\n")[0] if box.folder == "projects" else ISSUE_TEXT.split("\n")[0]
        page.locator(cd("text-body")).locator("p", has_text=first).locator(cd("passage-comment")).click()
        return page.locator(cd("passage")).locator(cd("composer", thread="")).locator(cd("cmp-text")), name
    assert review is not None
    page.goto(rp.address(server, review))
    expect(rp.head(page)).to_have_attribute("data-name", review)
    calc = rp.card(page, "calc.py")
    if box.case == "a review's thread on lines":
        rp.tab_button(page, "files").click()
        calc.locator('[data-cd=line][data-side=new][data-line="13"]').click()
        return calc.locator(cd("composer")).first.locator("textarea"), review
    if box.case == "a review's thread on a file as a whole":
        rp.tab_button(page, "files").click()
        calc.locator(cd("file-comment")).click()
        return calc.locator(cd("composer")).first.locator("textarea"), review
    if box.case == "a reply in a review":
        rp.tab_button(page, "files").click()
        page.locator(f'[data-act=open-reply][data-id="{threads["reviews"]}"]').click()
        return rp.thread(calc, threads["reviews"]).locator("textarea"), review
    if box.case == "the conversation of a review":
        return page.locator('textarea[data-key="conv"]'), review
    if box.case == "a drafted thread changed":
        rp.tab_button(page, "files").click()
        page.locator("[data-cd=draft] [data-act=draft-edit]").first.click()
        return page.locator('textarea[data-key^="draft:"]'), review
    if box.case == "the summary of Post all":
        rp.head(page).locator(cd("post-all")).click()
        return page.locator('textarea[data-key="summary"]'), review
    if box.case == "the description of a review":
        page.locator(cd("edit-description")).click()
        return page.locator('textarea[data-key="desc"]'), review
    page.locator(cd("note-add")).click()
    return page.locator(cd("note-text")), review


def thing_text(page: Page, server, address: str) -> Locator:
    """Loads the page of a thing and answers the rendered text, once drawn."""
    page.goto(server.url(address))
    body = page.locator(cd("text-body")).first
    expect(body).to_be_visible()
    return body


def loaded(image: Locator) -> int | None:
    """The natural width of the image once it is loaded or failed, None while it loads."""
    return image.evaluate("(img) => (img.complete ? img.naturalWidth : null)")


def text_editor(page: Page, server) -> Locator:
    page.goto(server.url(f"/issues/{ISSUE}"))
    page.locator(cd("text")).locator(cd("text-edit")).click()
    field = page.locator(cd("text-input"))
    expect(field).to_be_visible()
    return field


# ==== the tests


@pytest.mark.parametrize("box", BOXES, ids=[box.case for box in BOXES])
def test_a_pasted_picture_goes_in_at_the_caret_in_every_text_box(box, repo, coduck, note, server, isolated, tab):
    seeded(isolated)
    threads = {"issues": server.new_comment("issues", ISSUE, "Which filter does it forget?"), "projects": server.new_comment("projects", PROJECT, "Which issues are old?")}
    review = None
    if box.review:
        review = rp.opened(coduck, repo.worktree, note)
        threads["reviews"] = server.new_thread(review, path="calc.py", side="new", lines=(13, 13), commit=g.head(repo.worktree), body="Refuse an empty list?")
        server.act_ok(review, "scratch", "thread", anchor=server.anchor("doc.md", "new", (21, 21), g.head(repo.worktree)), body="A draft to change.")
    _, strays = offline(tab)
    field, name = opened_box(box, tab, server, threads, review)
    at = typed(field)
    expect(field).to_have_attribute("data-attach", f"{box.folder}/{name}")
    held = rp.held(tab, "POST", route_of(box.folder, name))

    paste(field, [file_of("crash.png", "image/png", CRASH)], at=at)

    expect_inserted(field, [placeholder("crash.png")])
    rp.pumped(tab, lambda: held.seen >= 1, what="the upload sent")
    held.release()

    expect_inserted(field, [ac.markdown(box.folder, name, "crash.png")])
    path = ac.path_of(box.folder, name, "crash.png")
    rp.pumped(tab, lambda: stored(isolated, path) == CRASH, what=f"{path} on main")
    assert sf.subjects(sf.state_path(isolated))[0] == f"attach crash.png to {box.kind} {name}"
    assert held.seen == 1
    assert strays == []


def test_a_drop_and_the_button_attach_as_a_paste_does_one_line_per_file(server, isolated, tab):
    seeded(isolated)
    _, strays = offline(tab)
    field = text_editor(tab, server)
    at = typed(field)

    drop(field, [file_of("crash.png", "image/png", CRASH), file_of("notes.txt", "text/plain", NOTES)], at=at)

    expect_inserted(field, [ac.markdown("issues", ISSUE, "crash.png"), ac.markdown("issues", ISSUE, "notes.txt")])
    rp.pumped(tab, lambda: (stored(isolated, f"assets/issues/{ISSUE}/crash.png"), stored(isolated, f"assets/issues/{ISSUE}/notes.txt")) == (CRASH, NOTES), what="both files on main")
    assert sorted(sf.subjects(sf.state_path(isolated))[:2]) == [f"attach crash.png to issue {ISSUE}", f"attach notes.txt to issue {ISSUE}"]
    button = tab.locator(cd("text")).locator(cd("attach"))
    expect(button).to_have_attribute("data-attach", f"issues/{ISSUE}")
    expect(button).to_have_attribute("title", TITLE)
    at = typed(field)
    field.evaluate("(el, at) => el.setSelectionRange(at, at)", at)

    with tab.expect_file_chooser() as chooser:
        button.click()
    chooser.value.set_files([{"name": "plan.pdf", "mimeType": "application/pdf", "buffer": PDF}, {"name": "wide.png", "mimeType": "image/png", "buffer": WIDE}])

    expect_inserted(field, [ac.markdown("issues", ISSUE, "plan.pdf"), ac.markdown("issues", ISSUE, "wide.png")])
    rp.pumped(tab, lambda: (stored(isolated, f"assets/issues/{ISSUE}/plan.pdf"), stored(isolated, f"assets/issues/{ISSUE}/wide.png")) == (PDF, WIDE), what="both files on main")
    assert strays == []


def test_a_paste_that_holds_text_pastes_the_text_and_attaches_nothing(server, isolated, tab):
    seeded(isolated)
    offline(tab)
    sent = uploads(tab)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    field = tab.locator(cd("comments")).locator(cd("composer", thread="")).locator(cd("cmp-text"))
    field.fill("Typed.")

    # Cells copied from a spreadsheet carry a picture of themselves beside their text.
    left = paste(field, [file_of("cells.png", "image/png", CRASH)], text="a, b\n1, 2", at=len("Typed."))

    assert left, "the page took a paste that holds text away from the browser"
    tab.wait_for_timeout(500)
    expect(field).to_have_value("Typed.")
    assert sent == []
    assert assets_on_main(isolated) == []

    left = paste(field, [file_of("cells.png", "image/png", CRASH)], at=len("Typed."))

    assert not left
    rp.pumped(tab, lambda: sent == [route_of("issues", ISSUE)], what="the upload of a paste of a file alone")


def test_a_refused_upload_takes_out_its_place_and_keeps_the_typed_text(server, isolated, tab):
    seeded(isolated)
    offline(tab)
    field = text_editor(tab, server)
    field.fill("Kept words.")
    held = rp.held(tab, "POST", route_of("issues", ISSUE))

    paste(field, [file_of("big.mp4", "video/mp4", size=ac.LIMIT + 1)], at=len("Kept words."))

    expect(field).to_have_value(re.compile(re.escape(placeholder("big.mp4"))))
    rp.pumped(tab, lambda: held.seen >= 1, what="the upload sent")
    field.evaluate("(el) => el.setSelectionRange(el.value.length, el.value.length)")
    tab.keyboard.type(" And more.")
    held.release()

    expect(pf.toast(tab)).to_contain_text(NOT_ATTACHED + TOO_BIG)
    # The line breaks that came with the placeholder go with it; every character typed stays.
    pf.until(lambda: field.input_value().replace("\n", "") == "Kept words. And more.", what="the typed text without the placeholder")
    assert placeholder("big.mp4") not in field.input_value()

    paste(field, [file_of("empty.txt", "text/plain", b"")], at=len("Kept words."))

    expect(pf.toast(tab)).to_contain_text(NOT_ATTACHED + "the file is empty, so there is nothing to attach")
    pf.until(lambda: field.input_value().replace("\n", "") == "Kept words. And more.", what="the typed text without the placeholder")
    assert assets_on_main(isolated) == []


def test_an_upload_survives_a_redraw_and_a_closed_box_gets_no_link(server, isolated, tab):
    state = seeded(isolated)
    tid = server.new_comment("issues", ISSUE, "Which filter does it forget?")
    offline(tab)
    tab.goto(server.url(f"/issues/{ISSUE}"))
    composer = tab.locator(cd("comments")).locator(cd("composer", thread="")).locator(cd("cmp-text"))
    at = typed(composer)
    held = rp.held(tab, "POST", route_of("issues", ISSUE))
    paste(composer, [file_of("crash.png", "image/png", CRASH)], at=at)
    expect_inserted(composer, [placeholder("crash.png")])
    rp.pumped(tab, lambda: held.seen >= 1, what="the upload sent")

    state.commit({f"issues/{ISSUE}.md": sf.issue("The board forgets its filter", state="todo", text="Changed while the picture uploaded.")})

    expect(tab.locator(cd("text-body"))).to_contain_text("Changed while the picture uploaded.")
    expect_inserted(composer, [placeholder("crash.png")])
    held.release()

    expect_inserted(composer, [ac.markdown("issues", ISSUE, "crash.png")])

    thread = tab.locator(cd("thread", thread=tid))
    thread.locator(cd("thread-reply")).click()
    reply = thread.locator(cd("composer", thread=tid))
    reply.locator(cd("cmp-text")).fill("A reply that goes.")
    second = rp.held(tab, "POST", route_of("issues", ISSUE))
    paste(reply.locator(cd("cmp-text")), [file_of("shot.png", "image/png", WIDE)], at=len("A reply that goes."))
    expect(reply.locator(cd("cmp-text"))).to_have_value(re.compile(re.escape(placeholder("shot.png"))))
    rp.pumped(tab, lambda: second.seen >= 1, what="the second upload sent")

    reply.locator(cd("cmp-cancel")).click()
    expect(reply).to_have_count(0)
    second.release()

    expect(pf.toast(tab)).to_have_text("Attached shot.png; its place is gone from the text, so no link was put in")
    rp.pumped(tab, lambda: stored(isolated, f"assets/issues/{ISSUE}/shot.png") == WIDE, what="the file on main all the same")


def test_an_asset_image_fits_the_text_and_opens_whole_and_another_file_downloads(server, isolated, tab):
    wide, notes, flame, crash = (asset_at("issues", ISSUE, file) for file in ("wide.png", "notes.txt", "flame.svg", "crash.png"))
    text = f"![wide]({wide})\n\n[the notes]({notes})\n\n![flame]({flame})\n\n[![linked]({crash})](https://example.test/page)\n"
    table = "\n\n".join(f"![kind {n}]({asset_at('issues', PAGER, file)})" for n, (file, _) in enumerate(ac.SUFFIXES))
    state = seeded(isolated, {f"issues/{ISSUE}.md": sf.issue("The board forgets its filter", state="todo", text=text), f"issues/{PAGER}.md": sf.issue("The pager", state="todo", text=table)})
    sf.hand_commit(state.path, {wide[1:]: WIDE, notes[1:]: NOTES, flame[1:]: FLAME, crash[1:]: CRASH})
    _, strays = offline(tab)

    body = thing_text(tab, server, f"/issues/{ISSUE}")

    link = asset_image(body, wide)
    expect(link).to_have_attribute("target", "_blank")
    expect(link).to_have_attribute("rel", re.compile(r"\S"))
    image = link.locator("img.cd-asset")
    expect(image).to_have_attribute("alt", "wide")
    pf.until(lambda: loaded(image) == 3000, what="the wide picture loaded")
    assert rp.box(image)["width"] <= rp.box(body)["width"] + 1
    expect(asset_file(body, notes)).to_have_text("the notes")
    expect(asset_file(body, notes)).to_have_attribute("download", re.compile(".*"))
    expect(asset_file(body, flame)).to_have_text("flame")
    expect(body.locator(f'img[src="{flame}"]')).to_have_count(0)
    inside = body.locator(f'a[href="https://example.test/page"] img[src="{crash}"]')
    expect(inside).to_have_class(re.compile(r"\bcd-asset\b"))
    expect(asset_image(body, crash)).to_have_count(0)

    with tab.context.expect_page() as opening:
        link.click()
    whole = opening.value
    whole.wait_for_url(server.url(wide))
    whole.close()
    for address, file in ((notes, "notes.txt"), (flame, "flame.svg")):
        with tab.expect_download() as downloading:
            asset_file(body, address).click()
        assert downloading.value.suggested_filename == file

    pager = thing_text(tab, server, f"/issues/{PAGER}")
    for file, kind in ac.SUFFIXES:
        address = asset_at("issues", PAGER, file)
        expect(asset_image(pager, address) if kind else asset_file(pager, address)).to_have_count(1)
        expect(asset_file(pager, address) if kind else asset_image(pager, address)).to_have_count(0)
    assert strays == []


def test_an_image_that_is_no_asset_shows_as_in_1_2_0(server, isolated, tab):
    inline = "data:image/png;base64," + base64.b64encode(CRASH).decode()
    remote = "https://example.test/pic.png"
    text = f"![remote]({remote})\n\n![relative](pic.png)\n\n![inline]({inline})\n\n![script](javascript:alert(1))\n\n![root](/static/favicon.svg)\n"
    seeded(isolated, {f"issues/{ISSUE}.md": sf.issue("The board forgets its filter", state="todo", text=text)})
    asked, strays = offline(tab, {remote: CRASH})

    body = thing_text(tab, server, f"/issues/{ISSUE}")

    for src in (remote, "pic.png", inline, "/static/favicon.svg"):
        expect(body.locator(f'img[src="{src}"]')).to_have_count(1)
    expect(body.locator('img[src^="javascript:"]')).to_have_count(0)
    expect(body).to_contain_text("javascript:alert(1)")
    expect(body.locator("[data-cd=asset-image], [data-cd=asset-file], img.cd-asset")).to_have_count(0)
    assert body.locator("img").evaluate_all("(found) => found.map((img) => getComputedStyle(img).maxWidth)") == ["none"] * 4
    pf.until(lambda: loaded(body.locator(f'img[src="{remote}"]')) == 4, what="the picture of another host fetched by the browser")
    pf.until(lambda: loaded(body.locator('img[src="pic.png"]')) == 0, what="the relative picture broken")
    assert asked == [remote]
    assert strays == []


def test_a_link_to_an_asset_that_is_not_there_shows_broken(server, isolated, tab):
    gone, gone_file = asset_at("issues", ISSUE, "gone.png"), asset_at("issues", ISSUE, "gone.txt")
    seeded(isolated, {f"issues/{ISSUE}.md": sf.issue("The board forgets its filter", state="todo", text=f"![gone]({gone})\n\n[gone file]({gone_file})\n")})
    offline(tab)
    asked: list[tuple[str, str]] = []
    tab.on("request", lambda request: asked.append((urlsplit(request.url).path, request.resource_type)) if urlsplit(request.url).path.startswith("/assets/") else None)

    body = thing_text(tab, server, f"/issues/{ISSUE}")

    image = asset_image(body, gone).locator("img")
    expect(image).to_have_attribute("alt", "gone")
    pf.until(lambda: loaded(image) == 0, what="the picture broken")
    expect(asset_file(body, gone_file)).to_have_text("gone file")
    # The page never asks whether an asset exists: the browser fetched the picture, and nothing asked for the file.
    assert set(asked) == {(gone, "image")}
    assert server.get(gone_file).status == 404

    with tab.expect_download() as downloading:
        asset_file(body, gone_file).click()

    assert downloading.value.failure() is not None


SHOTS = "1-coduck:screenshots"


def test_an_asset_address_is_the_state_repositorys_in_a_review_text_and_not_in_a_branch_file(repo, coduck, note, server, isolated, tab):
    state = seeded(isolated)
    shot, log = ac.address_of("reviews", SHOTS, "crash.png"), ac.address_of("reviews", SHOTS, "run.log")
    worktree = g.branch_worktree(repo, "screenshots", {"docs/shots.md": f"# Shots\n\n![shot]({shot})\n"}, "Attach the screenshots")
    name = rp.opened(coduck, worktree, note, f"# Attach the screenshots\n\n![shot]({shot})\n\n![relative](..{shot})\n")
    assert name == SHOTS
    coduck.ok(worktree, "review", "reply", "conversation", note(f"[the log]({log})"))
    coduck.ok(worktree, "review", "note", "add", note(f"![noted]({shot})"))
    sf.hand_commit(state.path, {ac.path_of("reviews", SHOTS, "crash.png"): CRASH, ac.path_of("reviews", SHOTS, "run.log"): b"A log of the run.\n"})
    _, strays = offline(tab)

    tab.goto(rp.address(server, name))

    description = tab.locator(".desc-inner")
    expect(asset_image(description, shot).locator("img.cd-asset")).to_have_attribute("alt", "shot")
    # In a review's text a relative path names a file of the branch.
    expect(description.locator(cd("asset-image"))).to_have_count(1)
    expect(description.locator("img.cd-asset")).to_have_count(1)
    expect(asset_file(rp.conversation(tab), log)).to_have_text("the log")
    expect(asset_image(tab.locator(cd("note")), shot)).to_be_visible()

    rp.tab_button(tab, "files").click()
    card = rp.card(tab, "docs/shots.md")
    card.locator(cd("view", view="rendered")).click()

    rendered = card.locator(".ren-inner")
    expect(rendered.locator(f'img[src="{shot}"]')).to_have_count(1)
    expect(rendered.locator("[data-cd=asset-image], [data-cd=asset-file], img.cd-asset")).to_have_count(0)
    assert strays == []


def test_a_relative_asset_link_in_an_issue_text_is_the_asset(server, isolated, tab):
    def text_of(thing: str) -> str:
        return "\n\n".join(f"![r{n}]({href})" for n, (file, href, _) in enumerate(ac.RELATIVE) if file == thing)

    expected = {thing: [to for file, _, to in ac.RELATIVE if file == thing and to] for thing in {file for file, _, _ in ac.RELATIVE}}
    files = {
        f"products/{PRODUCT}.md": sf.product("CoDuck", origin=g.ORIGIN, text=text_of(f"products/{PRODUCT}.md")),
        f"projects/{PROJECT}.md": sf.project("The feed", issues=[ISSUE], text=text_of(f"projects/{PROJECT}.md")),
        f"issues/{ISSUE}.md": sf.issue("The board forgets its filter", state="todo", text=text_of(f"issues/{ISSUE}.md")),
    }
    seeded(isolated, files)
    server.new_comment("issues", ISSUE, f"![in a comment](../assets/issues/{ISSUE}/crash.png)")
    _, strays = offline(tab)

    for thing, address in ((f"issues/{ISSUE}.md", f"/issues/{ISSUE}"), (f"projects/{PROJECT}.md", f"/projects/{PROJECT}?tab=brief"), (f"products/{PRODUCT}.md", f"/products/{PRODUCT}")):
        body = thing_text(tab, server, address)
        found = expected[thing]
        expect(body.locator("[data-cd=asset-image], [data-cd=asset-file]")).to_have_count(len(found))
        for to in found:
            image = to.rpartition(".")[2] in ac.IMAGES
            expect((asset_image if image else asset_file)(body, to)).to_have_count(found.count(to))

    tab.goto(server.url(f"/issues/{ISSUE}"))
    expect(asset_image(tab.locator(cd("comments")), asset_at("issues", ISSUE, "crash.png"))).to_be_visible()
    assert strays == []


def test_the_preview_shows_the_picture_once_uploaded(repo, coduck, note, server, isolated, tab):
    seeded(isolated)
    name = rp.opened(coduck, repo.worktree, note)
    offline(tab)
    field = text_editor(tab, server)
    preview = tab.locator(cd("text-preview"))
    at = typed(field)
    held = rp.held(tab, "POST", route_of("issues", ISSUE))

    paste(field, [file_of("crash.png", "image/png", CRASH)], at=at)

    expect(preview.locator(f'img[alt="{placeholder("crash.png")[2:-3]}"]')).to_have_count(1)
    rp.pumped(tab, lambda: held.seen >= 1, what="the upload sent")
    held.release()

    image = asset_image(preview, asset_at("issues", ISSUE, "crash.png")).locator("img.cd-asset")
    expect(image).to_be_visible()
    pf.until(lambda: loaded(image) == 4, what="the picture in the preview")

    tab.goto(rp.address(server, name))
    conversation = tab.locator('textarea[data-key="conv"]')
    at = typed(conversation)
    paste(conversation, [file_of("crash.png", "image/png", CRASH)], at=at)
    expect_inserted(conversation, [ac.markdown("reviews", name, "crash.png")])

    tab.locator('[data-act=cmp-tab][data-key="conv"][data-tab=preview]').click()

    shown = asset_image(tab.locator('[data-cd=composer][data-key="conv"] .cmp-preview'), ac.address_of("reviews", name, "crash.png"))
    expect(shown.locator("img.cd-asset")).to_be_visible()


def test_a_scratch_draft_has_its_picture_on_main_at_the_paste(repo, coduck, note, server, isolated, tab):
    seeded(isolated)
    name = rp.opened(coduck, repo.worktree, note)
    before = rp.tip(isolated, name)
    path = ac.path_of("reviews", name, "crash.png")
    offline(tab)
    tab.goto(rp.address(server, name))
    expect(tab.locator("[data-cd=mode] [data-mode=scratch]")).to_have_class(re.compile(rp.ON))
    rp.tab_button(tab, "files").click()
    calc = rp.card(tab, "calc.py")
    calc.locator('[data-cd=line][data-side=new][data-line="13"]').click()
    composer = calc.locator(cd("composer")).first
    field = composer.locator("textarea")
    at = typed(field)

    paste(field, [file_of("crash.png", "image/png", CRASH)], at=at)

    expect_inserted(field, [ac.markdown("reviews", name, "crash.png")])
    rp.pumped(tab, lambda: stored(isolated, path) == CRASH, what="the picture on main before the comment is posted")
    assert rp.tip(isolated, name) == before

    composer.locator(cd("composer-submit")).click()

    rp.pumped(tab, lambda: [ac.markdown("reviews", name, "crash.png") in d["body"] for d in server.drafts(name)] == [True], what="the draft holding the picture's line")
    assert rp.tip(isolated, name) == before

    calc.locator("[data-cd=draft] [data-act=draft-delete]").click()

    rp.pumped(tab, lambda: server.drafts(name) == [], what="the draft deleted")
    assert stored(isolated, path) == CRASH


def test_no_attach_where_the_text_cannot_be_saved_nor_in_the_dialogs_that_make_a_thing(repo, coduck, note, server, isolated, tab):
    seeded(isolated, {"projects/2-a-board.md": sf.project("A board", issues=[ISSUE])})
    sent = uploads(tab)
    offline(tab)
    live = rp.opened(coduck, repo.worktree, note)
    finished, _ = rp.branch_review(repo, coduck, note, "notes-tidy", "Tidy the notes")
    server.done(finished).expect_ok()

    # A finished review still takes messages and notes, so only its description, which has no Edit, offers none.
    tab.goto(rp.address(server, finished))
    expect(rp.head(tab)).to_have_attribute("data-name", finished)
    expect(tab.locator(cd("edit-description"))).to_have_count(0)
    expect(tab.locator(".desc-card").locator(cd("attach"))).to_have_count(0)
    expect(tab.locator(".desc-card").locator("textarea")).to_have_count(0)
    attaching = tab.locator(f'{cd("attach")}[data-attach="reviews/{finished}"]')
    done_conversation = tab.locator('[data-cd=composer][data-key="conv"]')
    expect(done_conversation.locator(cd("attach"))).to_have_count(1)
    expect(done_conversation.locator("textarea")).to_have_attribute("data-attach", f"reviews/{finished}")
    expect(attaching).to_have_count(1)
    tab.locator(cd("note-add")).click()
    expect(tab.locator(cd("note-text"))).to_have_attribute("data-attach", f"reviews/{finished}")
    expect(attaching).to_have_count(2)

    tab.goto(rp.address(server, live))
    conversation = tab.locator('[data-cd=composer][data-key="conv"]')
    expect(conversation.locator(cd("attach"))).to_have_count(1)
    tab.locator('[data-act=cmp-tab][data-key="conv"][data-tab=preview]').click()
    expect(conversation.locator(".cmp-preview")).to_be_visible()
    expect(conversation.locator(cd("attach"))).to_have_count(0)
    rp.tab_button(tab, "files").click()
    rp.card(tab, "doc.md").locator(cd("edit-file")).click()
    editor = tab.locator(cd("editor"))
    expect(editor.locator("textarea")).to_be_visible()
    expect(editor.locator("textarea[data-attach]")).to_have_count(0)
    expect(editor.locator(cd("attach"))).to_have_count(0)

    for address, opens, which in (
        ("/issues", lambda: tab.locator(cd("new-issue")).click(), "new-issue"),
        ("/projects", lambda: tab.locator(cd("new-project")).click(), "new-project"),
        ("/inbox", lambda: tab.locator(cd("report")).click(), "report"),
        ("/projects/2-a-board", None, "project-issue"),
    ):
        tab.goto(server.url(address))
        if opens is None:
            tab.locator(cd("add-issue")).first.click()
            pf.menu(tab, "add-issue").locator(cd("ck-find")).fill("A new plan for the board")
            pf.menu(tab, "add-issue").locator(cd("ck-new")).click()
        else:
            opens()
        dialog = pf.dialog(tab, which)
        text = dialog.locator("textarea").first
        expect(text).to_be_visible()
        expect(dialog.locator(cd("attach"))).to_have_count(0)
        expect(dialog.locator("textarea[data-attach]")).to_have_count(0)
        paste(text, [file_of("crash.png", "image/png", CRASH)], at=0)
        tab.wait_for_timeout(300)
        tab.keyboard.press("Escape")
    assert sent == []
    assert assets_on_main(isolated) == []
