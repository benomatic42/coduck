"""The page's threads: drafts shown and changed, live updates, thread keys, and where a comment can start."""

from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

import gitfixtures as g
import statefixtures as sf

expect.set_options(timeout=10_000)


@pytest.fixture
def name(repo, coduck, note) -> str:
    """The name of the review of the demo repo's branch, opened before the page."""
    return coduck.opened(coduck(repo.worktree, "review", "new", note(g.DESCRIPTION)))


@pytest.fixture
def store(isolated) -> Path:
    return sf.state_path(isolated)


@pytest.fixture
def page(name):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1400, "height": 900})
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            yield page
            assert errors == []
        finally:
            browser.close()


def open_files(page, server, name: str) -> None:
    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-cd=tab][data-tab=files]").click()


def doc(page):
    return page.locator('[data-cd=file][data-path="doc.md"]')


def test_a_draft_shows_as_pending_and_can_be_changed_and_dropped(repo, server, name, store, page):
    open_files(page, server, name)
    ref_before = g.rev_parse(store, g.review_ref(name))

    doc(page).locator('[data-cd=line][data-side=new][data-line="21"]').click()
    doc(page).locator("[data-cd=composer] textarea").fill("The first wording.")
    doc(page).locator("[data-cd=composer-submit]").click()

    draft = doc(page).locator("[data-cd=draft]")
    expect(draft).to_contain_text("The first wording.")
    draft.locator("[data-act=draft-edit]").click()
    draft.locator("[data-cd=composer] textarea").fill("The second wording.")
    draft.locator("[data-cd=composer-submit]").click()

    expect(draft).to_contain_text("The second wording.")
    assert [d["body"] for d in server.drafts(name)] == ["The second wording."]
    draft.locator("[data-act=draft-delete]").click()

    expect(doc(page).locator("[data-cd=draft]")).to_have_count(0)
    assert server.drafts(name) == []
    assert g.rev_parse(store, g.review_ref(name)) == ref_before


def test_the_page_follows_replies_the_description_and_the_branch_head(repo, coduck, server, note, name, page):
    page.goto(server.url(f"/reviews/{name}"))
    composer = page.locator('textarea[data-key="conv"]')
    composer.fill("Half a thought.")

    coduck.ok(repo.worktree, "review", "reply", "conversation", note("A reply while the page is open."))
    expect(page.locator(".timeline")).to_contain_text("A reply while the page is open.")
    coduck.ok(repo.worktree, "review", "text", note(g.DESCRIPTION + "\nA paragraph added later.\n"))
    expect(page.locator(".desc-inner")).to_contain_text("A paragraph added later.")
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")
    page.locator("[data-cd=tab][data-tab=files]").click()

    expect(page.locator('[data-cd=file][data-path="notes.txt"]')).to_contain_text("epsilon")
    page.locator("[data-cd=tab][data-tab=overview]").click()
    expect(page.locator('textarea[data-key="conv"]')).to_have_value("Half a thought.")


def test_j_and_k_step_through_the_threads(repo, coduck, server, note, name, page):
    head = g.head(repo.worktree)
    server.new_thread(name, path="calc.py", side="new", lines=(13, 13), commit=head, body="On the mean.")
    server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body="On delta.")
    open_files(page, server, name)
    expect(page.locator("[data-cd=thread]")).to_have_count(2)
    page.locator("#col").click(position={"x": 5, "y": 5})

    steps = []
    for key in ("j", "j", "j", "k"):
        page.keyboard.press(key)
        steps.append(page.locator("#navpos").inner_text())

    assert steps == ["Thread 1 of 2", "Thread 2 of 2", "No more threads below", "Thread 1 of 2"]


def test_only_removed_lines_start_a_thread_on_the_old_side(repo, server, name, store, page):
    open_files(page, server, name)
    removed = g.line_number(g.DOC, "Run the command in a worktree.")
    expect(doc(page).locator(f'[data-cd=line][data-side=old][data-line="{removed - 1}"]')).to_have_count(0)
    expect(doc(page).locator(f'[data-cd=line][data-side=new][data-line="{removed - 1}"]')).to_have_count(1)
    page.locator("[data-cd=mode] [data-mode=direct]").click()

    doc(page).locator(f'[data-cd=line][data-side=old][data-line="{removed}"]').click()
    doc(page).locator("[data-cd=composer] textarea").fill("Why drop it?")
    doc(page).locator("[data-cd=composer-submit]").click()

    thread = doc(page).locator("[data-cd=thread]")
    expect(thread).to_contain_text("Why drop it?")
    review = g.read_review(store, name)
    anchor = review.threads[review.thread_with("Why drop it?")][0]["anchor"]
    assert anchor == {"path": "doc.md", "side": "old", "startLine": removed, "endLine": removed, "commit": g.merge_base(repo.root, "main", "feature")}


def test_a_thread_starts_on_a_block_of_the_description(repo, server, name, store, page):
    page.goto(server.url(f"/reviews/{name}"))
    blob = server.review(name)["descriptionBlob"]
    line = g.line_number(g.DESCRIPTION, "The notes gain a fourth item.")
    page.locator("[data-cd=mode] [data-mode=direct]").click()

    page.locator(".desc-inner p", has_text="The notes gain a fourth item.").hover()
    page.locator(".desc-inner .hovertool [data-act=block-comment]").click()
    page.locator(".desc-inner [data-cd=composer] textarea").fill("Say which item.")
    page.locator(".desc-inner [data-cd=composer-submit]").click()

    expect(page.locator(".desc-inner [data-cd=thread]")).to_contain_text("Say which item.")
    review = g.read_review(store, name)
    assert review.threads[review.thread_with("Say which item.")][0]["anchor"] == {"side": "new", "startLine": line, "endLine": line, "blob": blob}


def test_a_drafted_thread_on_a_file_the_review_stopped_changing_stays_in_sight(repo, server, name, page):
    head = g.head(repo.worktree)
    server.act_ok(name, "scratch", "thread", anchor={"path": "notes.txt", "side": "new", "startLine": 4, "endLine": 4, "commit": head}, body="Why delta?")
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES}, "Take the notes back")
    open_files(page, server, name)

    draft = page.locator('[data-cd=file][data-path="notes.txt"] [data-cd=draft]')
    expect(draft).to_contain_text("Why delta?")
    draft.locator("[data-act=draft-delete]").click()

    expect(page.locator("[data-cd=draft]")).to_have_count(0)
    assert server.drafts(name) == []


def wait_for(page, check, timeout: float = 10) -> None:
    for _ in range(int(timeout * 10)):
        if check():
            return
        page.wait_for_timeout(100)
    raise AssertionError(f"not true within {timeout} seconds")


def test_an_action_keeps_the_mode_it_was_made_in(repo, server, name, store, page):
    draft = server.act_ok(name, "scratch", "reply", thread="conversation", body="An old draft.").json["id"]
    ref_before = g.rev_parse(store, g.review_ref(name))
    page.goto(server.url(f"/reviews/{name}"))
    held = []
    page.route("**/drafts/**", lambda route: held.append(route))
    page.locator(f'[data-act=draft-delete][data-id="{draft}"]').click()
    wait_for(page, lambda: held)

    page.locator("[data-cd=tab][data-tab=files]").click()
    doc(page).locator('[data-cd=line][data-side=new][data-line="21"]').click()
    doc(page).locator("[data-cd=composer] textarea").fill("Made in scratch mode.")
    doc(page).locator("[data-cd=composer-submit]").click()
    page.locator("[data-cd=mode] [data-mode=direct]").click()
    held[0].continue_()

    wait_for(page, lambda: [d["body"] for d in server.drafts(name)] == ["Made in scratch mode."])
    assert g.rev_parse(store, g.review_ref(name)) == ref_before


def test_a_failed_refresh_after_a_save_is_made_good(repo, server, name, page):
    open_files(page, server, name)
    calls = []

    def fail_once(route):
        calls.append(route.request.url)
        if len(calls) == 1:
            route.fulfill(status=500, content_type="application/json", body='{"error": "down for a moment"}')
        else:
            route.continue_()

    page.route(f"**/api/reviews/{name}", fail_once)
    doc(page).locator('[data-cd=line][data-side=new][data-line="21"]').click()
    doc(page).locator("[data-cd=composer] textarea").fill("Saved once.")
    doc(page).locator("[data-cd=composer-submit]").click()

    expect(doc(page).locator("[data-cd=composer]")).to_have_count(0)
    expect(doc(page).locator("[data-cd=draft]")).to_contain_text("Saved once.")
    assert len(calls) >= 2


def test_a_drafted_edit_of_a_file_the_review_does_not_change_can_be_dropped(repo, server, name, page):
    g.commit_on_main(repo, {"same.txt": "same\n"}, "Add a file both sides keep")
    g.merge_into_branch(repo.worktree, "main")
    server.act_ok(name, "scratch", "edit", path="same.txt", commit=g.head(repo.worktree), text="changed\n")
    open_files(page, server, name)

    same = page.locator('[data-cd=file][data-path="same.txt"]')
    expect(same.locator("[data-cd=edit-draft]")).to_have_count(1)
    same.locator("[data-act=draft-delete]").click()

    expect(same).to_have_count(0)
    assert server.drafts(name) == []


def test_text_typed_while_a_message_is_sent_stays(repo, server, name, page):
    page.goto(server.url(f"/reviews/{name}"))
    held = []
    page.route("**/actions", lambda route: held.append(route))
    composer = page.locator('textarea[data-key="conv"]')
    composer.fill("First words.")
    page.locator('.composer[data-key="conv"] [data-cd=composer-submit]').click()
    wait_for(page, lambda: held)

    composer.fill("First words. Second words.")
    held[0].continue_()

    expect(page.locator(".timeline")).to_contain_text("First words.")
    expect(page.locator('textarea[data-key="conv"]')).to_have_value(" Second words.")
    assert [d["body"] for d in server.drafts(name)] == ["First words."]


def test_post_all_waits_for_a_draft_being_edited(repo, server, name, store, page):
    server.act_ok(name, "scratch", "reply", thread="conversation", body="Saved wording.")
    ref_before = g.rev_parse(store, g.review_ref(name))
    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-act=draft-edit]").click()
    page.locator('textarea[data-key^="draft:"]').fill("Unsaved wording.")

    page.locator("[data-cd=post-all]").click()

    expect(page.locator("[data-cd=post-held]")).to_be_visible()
    expect(page.locator("[data-cd=post-confirm]")).to_be_disabled()
    page.locator(".modal-head [data-act=modal-close]").click()
    page.locator('.composer[data-key^="draft:"] [data-cd=composer-submit]').click()
    expect(page.locator(".timeline")).not_to_contain_text("Saved wording.")
    page.locator("[data-cd=post-all]").click()
    expect(page.locator("[data-cd=post-held]")).to_have_count(0)
    page.locator("[data-cd=post-confirm]").click()

    wait_for(page, lambda: g.rev_parse(store, g.review_ref(name)) != ref_before)
    assert g.read_review(store, name).messages("conversation") == ["Unsaved wording."]


def test_an_open_composer_takes_its_lines_at_the_head_and_keeps_changed_ones(repo, server, name, store, page):
    open_files(page, server, name)
    page.locator("[data-cd=mode] [data-mode=direct]").click()
    doc(page).locator('[data-cd=line][data-side=new][data-line="21"]').click()
    doc(page).locator("[data-cd=composer] textarea").fill("On the line as I read it.")
    moved = g.commit_files(repo.worktree, {"doc.md": "A new first line.\n" + g.DOC_ON_BRANCH}, "Add a first line")

    expect(doc(page)).to_contain_text("A new first line.")
    composer = doc(page).locator("[data-cd=composer]")
    expect(composer).to_contain_text("When the command fails, it says why on its error output")
    expect(composer).to_contain_text(f"Line 22 at {moved[:7]}")
    composer.locator("[data-cd=composer-submit]").click()

    expect(doc(page).locator("[data-cd=thread]")).to_contain_text("On the line as I read it.")
    review = g.read_review(store, name)
    tid = review.thread_with("On the line as I read it.")
    assert review.threads[tid][0]["anchor"] == {"path": "doc.md", "side": "new", "startLine": 22, "endLine": 22, "commit": moved}
    assert server.thread(name, tid)["position"] == {"startLine": 22, "endLine": 22}

    second = g.head(repo.worktree)
    doc(page).locator('[data-cd=line][data-side=new][data-line="23"]').click()
    doc(page).locator("[data-cd=composer] textarea").fill("On a line about to change.")
    g.commit_files(repo.worktree, {"doc.md": ("A new first line.\n" + g.DOC_ON_BRANCH).replace("and exits with a status", "and exits, with a status")}, "Reword a line")
    expect(doc(page)).to_contain_text("and exits, with a status")
    expect(doc(page).locator("[data-cd=composer]")).to_contain_text(f"Line 23 at {second[:7]}")
    doc(page).locator("[data-cd=composer-submit]").click()

    expect(page.locator("#toast")).to_contain_text("outdated at once")
    expect(doc(page).locator("[data-cd=composer] textarea")).to_have_value("On a line about to change.")
    assert second != g.head(repo.worktree)


def test_the_page_follows_drafts_made_elsewhere_and_a_moved_merge_base(repo, server, name, page):
    g.commit_files(repo.worktree, {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note")
    first = g.history(repo.root, "feature")[1]
    page.goto(server.url(f"/reviews/{name}"))

    server.act_ok(name, "scratch", "reply", thread="conversation", body="From another tab.")
    expect(page.locator(".timeline")).to_contain_text("From another tab.")
    page.locator("[data-cd=tab][data-tab=files]").click()
    expect(page.locator('[data-cd=file][data-path="calc.py"]')).to_have_count(1)
    g.git(repo.root, "update-ref", "refs/heads/main", first)

    expect(page.locator('[data-cd=file][data-path="calc.py"]')).to_have_count(0)
    expect(page.locator('[data-cd=file][data-path="notes.txt"]')).to_contain_text("epsilon")


def test_a_refresh_keeps_the_text_being_read_in_place(repo, coduck, server, note, name, page):
    head = g.head(repo.worktree)
    above = server.new_thread(name, path="doc.md", side="new", lines=(21, 22), commit=head, body="Above the reader.")
    below = server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=head, body="Where the reader is.")
    open_files(page, server, name)
    thread = page.locator(f'[data-cd=thread][data-thread="{below}"]')
    offset = "(el) => el.getBoundingClientRect().top - document.getElementById('col').getBoundingClientRect().top"
    thread.evaluate("(el) => { const col = document.getElementById('col'); col.scrollTop += el.getBoundingClientRect().top - col.getBoundingClientRect().top - 150; }")
    before = thread.evaluate(offset)

    coduck.ok(repo.worktree, "review", "reply", above, note("".join(f"A long answer, line {n}.\n\n" for n in range(30))))

    expect(page.locator(f'[data-cd=thread][data-thread="{above}"]')).to_contain_text("A long answer, line 29.")
    assert abs(thread.evaluate(offset) - before) <= 2


def test_a_refresh_keeps_a_textarea_scrolled_where_it_was(repo, coduck, note, server, name, page):
    page.goto(server.url(f"/reviews/{name}"))
    composer = page.locator('textarea[data-key="conv"]')
    composer.fill("".join(f"Line {n} of a long draft.\n" for n in range(60)))
    composer.evaluate("(ta) => { ta.scrollTop = 300; }")
    before = composer.evaluate("(ta) => ta.scrollTop")
    assert before == 300

    coduck.ok(repo.worktree, "review", "reply", "conversation", note("A reply while Eva types."))

    expect(page.locator(".timeline")).to_contain_text("A reply while Eva types.")
    assert page.locator('textarea[data-key="conv"]').evaluate("(ta) => ta.scrollTop") == before


def rendered(page, path: str):
    section = page.locator(f'[data-cd=file][data-path="{path}"]')
    section.locator("[data-cd=view][data-view=rendered]").click()
    return section


def test_a_thread_on_a_removal_at_the_end_sits_by_the_last_block(repo, server, name, page):
    g.commit_on_main(repo, {"end.md": "# Title\n\nFirst.\n\nLast.\n"}, "Add a short document")
    g.merge_into_branch(repo.worktree, "main")
    g.commit_files(repo.worktree, {"end.md": "# Title\n\nFirst.\n"}, "Drop the last paragraph")
    tid = server.new_thread(name, path="end.md", side="old", lines=(5, 5), commit=g.merge_base(repo.root, "main", "feature"), body="Keep the last one?")
    open_files(page, server, name)

    thread = rendered(page, "end.md").locator(f'[data-cd=thread][data-thread="{tid}"]')

    expect(thread).to_have_count(1)
    assert thread.evaluate("(el) => el.closest('.flow-items').previousElementSibling.textContent.trim()") == "First."


def test_threads_on_a_list_item_or_a_table_row_sit_by_it(repo, server, name, page):
    lists = "- first item\n- second item\n- third item\n\n| a | b |\n| - | - |\n| 1 | 2 |\n| 3 | 4 |\n\n1. One\n2. Two\n   - nested\n3. Three\n"
    g.commit_files(repo.worktree, {"list.md": lists}, "Add lists and a table")
    head = g.head(repo.worktree)
    on_item = server.new_thread(name, path="list.md", side="new", lines=(1, 1), commit=head, body="On the first item.")
    on_row = server.new_thread(name, path="list.md", side="new", lines=(7, 7), commit=head, body="On the first row.")
    on_counted = server.new_thread(name, path="list.md", side="new", lines=(10, 10), commit=head, body="On the first counted item.")
    on_parent = server.new_thread(name, path="list.md", side="new", lines=(11, 11), commit=head, body="On the item with a nested list.")
    open_files(page, server, name)
    section = rendered(page, "list.md")

    item = section.locator(f'[data-cd=thread][data-thread="{on_item}"]')
    row = section.locator(f'[data-cd=thread][data-thread="{on_row}"]')
    counted = section.locator(f'[data-cd=thread][data-thread="{on_counted}"]')
    parent = section.locator(f'[data-cd=thread][data-thread="{on_parent}"]')

    expect(item).to_have_count(1)
    assert item.evaluate("(el) => el.closest('li').firstChild.textContent.trim()") == "first item"
    assert row.evaluate("(el) => [...el.closest('tr.flow-tr').previousElementSibling.children].map((c) => c.textContent.trim())") == ["1", "2"]
    expect(section.locator("ol > li")).to_have_count(3)
    assert counted.evaluate("(el) => [...el.closest('ol').children].indexOf(el.closest('li'))") == 0
    assert parent.evaluate("(el) => el.closest('.flow-items').nextElementSibling.tagName") == "UL"


def test_thread_keys_step_through_description_threads_and_a_review_without_changes(repo, server, name, store, page):
    for line, body in ((3, "On the guide."), (6, "On the notes.")):
        server.new_thread(name, path=None, side="new", lines=(line, line), blob=server.review(name)["descriptionBlob"], body=body)
    server.new_thread(name, path="notes.txt", side="new", lines=(4, 4), commit=g.head(repo.worktree), body="Why delta?")
    page.goto(server.url(f"/reviews/{name}"))
    expect(page.locator(".desc-inner [data-cd=thread]")).to_have_count(2)
    page.locator("#ov").click(position={"x": 5, "y": 5})

    on_overview = []
    for key in ("j", "j"):
        page.keyboard.press(key)
        on_overview.append(page.locator("#navpos").inner_text())
    g.commit_files(repo.worktree, dict(g.MAIN_FILES), "Take every change back")
    page.locator("[data-cd=tab][data-tab=files]").click()
    expect(page.locator("[data-cd=no-changes]")).to_be_visible()
    expect(page.locator('[data-cd=file][data-path="notes.txt"] [data-cd=thread]')).to_have_count(1)
    page.keyboard.press("j")

    assert on_overview == ["Thread 1 of 2", "Thread 2 of 2"]
    expect(page.locator("#navpos")).to_have_text("Thread 1 of 1")


def test_editing_a_drafted_reply_keeps_its_suggestion(repo, server, name, page):
    tid = server.new_thread(name, path="doc.md", side="new", lines=(21, 22), commit=g.head(repo.worktree), body="Say which status.")
    server.act_ok(name, "scratch", "reply", thread=tid, body="Shorter:\n\n```suggestion\nIt fails with status 1.\n```")
    open_files(page, server, name)
    thread = page.locator(f'[data-cd=thread][data-thread="{tid}"]')

    thread.locator("[data-act=draft-edit]").click()
    composer = thread.locator("[data-cd=composer]")
    expect(composer.locator("[data-act=cmp-suggest]")).to_have_count(1)
    composer.locator("[data-act=cmp-tab][data-tab=preview]").click()

    expect(composer.locator(".cd-sg-del")).to_contain_text(["When the command fails, it says why on its error output", "and exits with a status other than zero."])


LONG = "".join(f"Paragraph {n} stands alone.\n\n" for n in range(1, 61))

OFFSET_OF = """(text) => {
  const el = [...document.querySelectorAll('[data-path="long.md"] tr.ln, [data-path="long.md"] .cd-md p')].find((x) => x.textContent.includes(text));
  return el.getBoundingClientRect().top - document.getElementById("col").getBoundingClientRect().top;
}"""


@pytest.mark.parametrize("view", ["diff", "rendered"])
def test_a_refresh_keeps_the_text_being_read_when_text_is_inserted_above(repo, server, name, page, view):
    g.commit_files(repo.worktree, {"long.md": LONG}, "Add a long document")
    open_files(page, server, name)
    section = page.locator('[data-cd=file][data-path="long.md"]')
    if view == "rendered":
        section.locator("[data-cd=view][data-view=rendered]").click()
    expect(section).to_contain_text("Paragraph 30 stands alone.")
    page.evaluate("(at) => { document.getElementById('col').scrollTop += at - 150; }", page.evaluate(OFFSET_OF, "Paragraph 30 stands alone."))
    before = page.evaluate(OFFSET_OF, "Paragraph 30 stands alone.")

    g.commit_files(repo.worktree, {"long.md": "An inserted paragraph.\n\n" + LONG}, "Insert a paragraph at the top")

    expect(section).to_contain_text("An inserted paragraph.")
    assert abs(before - 150) <= 2
    assert abs(page.evaluate(OFFSET_OF, "Paragraph 30 stands alone.") - before) <= 2


def test_an_open_composer_stays_in_sight_when_its_file_leaves_the_diff(repo, server, name, page):
    open_files(page, server, name)
    page.locator("[data-cd=mode] [data-mode=direct]").click()
    notes = page.locator('[data-cd=file][data-path="notes.txt"]')
    notes.locator('[data-cd=line][data-side=new][data-line="4"]').click()
    notes.locator("[data-cd=composer] textarea").fill("Is delta needed?")

    g.commit_files(repo.worktree, {"notes.txt": g.NOTES}, "Drop delta")

    expect(page.locator('[data-cd=file][data-path="notes.txt"]')).to_have_count(0)
    stray = page.locator(".card.stray")
    expect(stray).to_contain_text("notes.txt")
    expect(stray.locator("[data-cd=composer] textarea")).to_have_value("Is delta needed?")
    stray.locator("[data-cd=composer-submit]").click()
    expect(page.locator("#toast")).to_contain_text("outdated at once")
    expect(page.locator(".card.stray [data-cd=composer] textarea")).to_have_value("Is delta needed?")


def test_a_draft_editor_keeps_its_whole_text_typed_during_a_save(repo, server, name, page):
    server.act_ok(name, "scratch", "reply", thread="conversation", body="Saved.")
    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-act=draft-edit]").click()
    editor = page.locator('textarea[data-key^="draft:"]')
    editor.fill("Saved. First addition.")
    held = []
    page.route("**/drafts/**", lambda route: held.append(route))
    page.locator('.composer[data-key^="draft:"] [data-cd=composer-submit]').click()
    wait_for(page, lambda: held)

    editor.fill("Saved. First addition. Second addition.")
    held[0].continue_()

    wait_for(page, lambda: [d["body"] for d in server.drafts(name)] == ["Saved. First addition."])
    expect(page.locator('textarea[data-key^="draft:"]')).to_have_value("Saved. First addition. Second addition.")
    page.unroute("**/drafts/**")
    page.locator('.composer[data-key^="draft:"] [data-cd=composer-submit]').click()
    wait_for(page, lambda: [d["body"] for d in server.drafts(name)] == ["Saved. First addition. Second addition."])
    expect(page.locator('textarea[data-key^="draft:"]')).to_have_count(0)


def drop_every_draft(server, name: str) -> None:
    for draft in server.drafts(name):
        server.delete(f"/api/reviews/{name}/drafts/{draft['id']}").expect_ok()


def test_editors_of_drafts_that_went_keep_their_text_beside_the_composers_open_there(repo, server, name, page):
    head = g.head(repo.worktree)
    server.act_ok(name, "scratch", "thread", anchor=server.anchor("notes.txt", "new", (1, 1), head), body="Saved on line 1.")
    tid = server.new_thread(name, path="notes.txt", side="new", lines=(3, 3), commit=head, body="A thread to answer.")
    server.act_ok(name, "scratch", "reply", thread=tid, body="Saved reply.")
    open_files(page, server, name)
    notes = page.locator('[data-cd=file][data-path="notes.txt"]')
    thread = notes.locator(f'[data-cd=thread][data-thread="{tid}"]')
    notes.locator("[data-cd=draft] [data-act=draft-edit]").click()
    notes.locator("[data-cd=draft] textarea").fill("Changed on line 1.")
    thread.locator("[data-act=draft-edit]").click()
    thread.locator('textarea[data-key^="draft:"]').fill("Changed reply.")
    notes.locator('[data-cd=line][data-side=new][data-line="4"]').click()
    page.locator('textarea[data-key="new:notes.txt"]').fill("Typed on line 4.")
    thread.locator("[data-act=open-reply]").click()
    page.locator(f'textarea[data-key="reply:{tid}"]').fill("Typed reply.")

    drop_every_draft(server, name)

    expect(page.locator('textarea[data-key^="kept:"]')).to_have_count(2)
    expect(page.locator('textarea[data-key="new:notes.txt"]')).to_have_value("Typed on line 4.")
    expect(page.locator(f'textarea[data-key="reply:{tid}"]')).to_have_value("Typed reply.")
    expect(thread.locator('textarea[data-key^="kept:"]')).to_have_value("Changed reply.")
    kept = notes.locator('.composer[data-key^="kept:"]').filter(has_text="Line 1 at")
    expect(kept.locator("textarea")).to_have_value("Changed on line 1.")
    kept.locator("[data-cd=composer-submit]").click()
    wait_for(page, lambda: [(d["anchor"]["startLine"], d["body"]) for d in server.drafts(name)] == [(1, "Changed on line 1.")])
    expect(page.locator('textarea[data-key="new:notes.txt"]')).to_have_value("Typed on line 4.")


def test_an_editor_of_a_conversation_draft_that_went_keeps_its_text_beside_the_composer(repo, server, name, page):
    server.act_ok(name, "scratch", "reply", thread="conversation", body="Saved message.")
    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-act=draft-edit]").click()
    page.locator('textarea[data-key^="draft:"]').fill("Changed message.")
    page.locator('textarea[data-key="conv"]').fill("Typed message.")

    drop_every_draft(server, name)

    kept = page.locator('textarea[data-key^="kept:"]')
    expect(kept).to_have_value("Changed message.")
    expect(page.locator('textarea[data-key="conv"]')).to_have_value("Typed message.")
    page.locator('.composer[data-key^="kept:"] [data-cd=composer-submit]').click()
    wait_for(page, lambda: [d["body"] for d in server.drafts(name)] == ["Changed message."])
    expect(kept).to_have_count(0)
    expect(page.locator('textarea[data-key="conv"]')).to_have_value("Typed message.")


def test_a_composer_kept_from_a_draft_that_went_during_its_save_can_be_sent(repo, server, name, page):
    server.act_ok(name, "scratch", "reply", thread="conversation", body="Saved message.")
    page.goto(server.url(f"/reviews/{name}"))
    page.locator("[data-act=draft-edit]").click()
    page.locator('textarea[data-key^="draft:"]').fill("Updated message.")
    held = []
    page.route(f"**/api/reviews/{name}", lambda route: route.continue_() if held or route.request.method != "GET" else held.append(route))
    page.locator('.composer[data-key^="draft:"] [data-cd=composer-submit]').click()
    wait_for(page, lambda: held)

    drop_every_draft(server, name)
    held[0].continue_()

    submit = page.locator('.composer[data-key^="kept:"] [data-cd=composer-submit]')
    expect(page.locator('textarea[data-key^="kept:"]')).to_have_value("Updated message.")
    expect(submit).to_be_enabled()
    submit.click()
    wait_for(page, lambda: [d["body"] for d in server.drafts(name)] == ["Updated message."])


def test_a_composer_kept_from_a_drafted_thread_sits_where_the_thread_sits_now(repo, server, name, page):
    head = g.head(repo.worktree)
    server.act_ok(name, "scratch", "thread", anchor=server.anchor("notes.txt", "new", (2, 2), head), body="Saved on beta.")
    open_files(page, server, name)
    notes = page.locator('[data-cd=file][data-path="notes.txt"]')
    notes.locator("[data-cd=draft] [data-act=draft-edit]").click()
    notes.locator("[data-cd=draft] textarea").fill("Changed on beta.")
    g.commit_files(repo.worktree, {"notes.txt": "zero\n" + g.NOTES_ON_BRANCH}, "Put a line above the notes")
    moved = g.head(repo.worktree)
    expect(notes.locator("[data-cd=draft] .th-loc")).to_have_text("Line 3")

    drop_every_draft(server, name)

    kept = notes.locator('.composer[data-key^="kept:"]')
    expect(kept).to_contain_text(f"Line 3 at {moved[:7]}")
    expect(notes.locator('.unplaced .composer[data-key^="kept:"]')).to_have_count(0)
    kept.locator("[data-cd=composer-submit]").click()
    wait_for(page, lambda: [(d["anchor"]["startLine"], d["anchor"]["commit"], d["body"]) for d in server.drafts(name)] == [(3, moved, "Changed on beta.")])


def test_a_composer_kept_from_a_draft_that_went_with_the_head_it_sat_on_sits_where_a_thread_would(repo, server, name, page):
    head = g.head(repo.worktree)
    server.act_ok(name, "scratch", "thread", anchor=server.anchor("notes.txt", "new", (2, 2), head), body="Saved on beta.")
    open_files(page, server, name)
    notes = page.locator('[data-cd=file][data-path="notes.txt"]')
    notes.locator("[data-cd=draft] [data-act=draft-edit]").click()
    notes.locator("[data-cd=draft] textarea").fill("Changed on beta.")
    held: list = []
    released: list = []
    page.route(f"**/api/reviews/{name}/version", lambda route: route.continue_() if released else held.append(route))
    wait_for(page, lambda: held)

    # Both land in one read of the review, so the editor's draft goes at a head the page never showed it at.
    g.commit_files(repo.worktree, {"notes.txt": "zero\n" + g.NOTES_ON_BRANCH}, "Put a line above the notes")
    drop_every_draft(server, name)
    released.append(True)
    for route in held:
        route.continue_()

    kept = notes.locator('.composer[data-key^="kept:"]')
    expect(notes).to_contain_text("zero")
    expect(kept.locator("textarea")).to_have_value("Changed on beta.")
    expect(kept).to_contain_text(f"Line 3 at {g.head(repo.worktree)[:7]}")
    expect(notes.locator('.unplaced .composer[data-key^="kept:"]')).to_have_count(0)
    assert kept.evaluate("(el) => Number(el.closest('tr.item').previousElementSibling.querySelector('[data-cd=line][data-side=new]').dataset.line)") == 3


def test_a_composer_kept_after_post_all_moved_the_description_keeps_its_anchor_as_written(repo, server, name, store, page):
    target = "The notes gain a fourth item."
    line = g.DESCRIPTION.split("\n").index(target) + 1
    server.act_ok(name, "scratch", "thread", anchor=server.anchor(None, "new", (line, line), blob=server.review(name)["descriptionBlob"]), body="Saved on the notes line.")
    server.act_ok(name, "scratch", "describe", text=g.DESCRIPTION.replace(target, f"An inserted paragraph.\n\n{target}"))
    page.goto(server.url(f"/reviews/{name}"))
    draft = page.locator("[data-cd=draft]").filter(has_text="Saved on the notes line.")
    draft.locator("[data-act=draft-edit]").click()
    draft.locator("textarea").fill("Changed on the notes line.")

    server.post_all(name, "comment").expect_ok()

    kept = page.locator('.composer[data-key^="kept:"]')
    expect(kept).to_have_count(1)
    kept.locator("[data-cd=composer-submit]").click()
    wait_for(page, lambda: len(server.drafts(name)) == 1)
    (made,) = server.drafts(name)
    description = server.review(name)["description"].split("\n")
    assert (made["body"], description[made["position"]["startLine"] - 1]) == ("Changed on the notes line.", target)


@pytest.mark.parametrize("side", ["new", "old"])
def test_an_editor_of_a_drafted_thread_keeps_its_lines_when_a_change_of_base_takes_its_file_out_of_the_diff(repo, coduck, server, note, page, side):
    followup = g.branch_worktree(repo, "followup", {"notes.txt": g.NOTES_ON_BRANCH + "epsilon\n"}, "Add a fifth note", start="feature")
    followup_name = coduck.opened(coduck(followup, "review", "new", note("# Add a fifth note\n")))
    removed = g.line_number(g.DOC, "Run the command in a worktree.")
    lines, commit, quoted = ((21, 22), g.head(followup), "When the command fails, it says why on its error output") if side == "new" else ((removed, removed), g.merge_base(repo.root, "main", "followup"), "Run the command in a worktree.")
    server.act_ok(followup_name, "scratch", "thread", anchor=server.anchor("doc.md", side, lines, commit), body="Saved on the guide.")
    page.goto(server.url(f"/reviews/{followup_name}"))
    page.locator("[data-cd=tab][data-tab=files]").click()
    doc(page).locator("[data-cd=draft] [data-act=draft-edit]").click()
    doc(page).locator("[data-cd=draft] textarea").fill("Changed on the guide.")

    server.post(f"/api/reviews/{followup_name}/base", {"base": "feature"}).expect_ok()
    expect(doc(page).locator(".card-head [data-cd=unchanged]")).to_have_count(1)
    assert [d["position"] is None for d in server.drafts(followup_name)] == [side == "old"]
    for draft in server.drafts(followup_name):
        server.delete(f"/api/reviews/{followup_name}/drafts/{draft['id']}").expect_ok()

    kept = page.locator('.composer[data-key^="kept:"]')
    expect(kept.locator("textarea")).to_have_value("Changed on the guide.")
    expect(kept).to_contain_text(quoted)
    expect(kept.locator("[data-act=cmp-suggest]")).to_have_count(1 if side == "new" else 0)


def walk_to_the_plus(page, scope, block, below: float | None = None) -> None:
    """Hovers the block's text, then moves the pointer a few pixels at a time to the plus beside it, as a hand does,
    at the plus's middle or at below pixels under the block's top, checking that the plus stays on the way, and
    clicks it."""
    plus = scope.locator(".hovertool [data-act=block-comment]")
    text = block.bounding_box()
    assert text is not None
    page.mouse.move(text["x"] + 12, text["y"] + min(6, text["height"] / 2))
    expect(plus).to_be_visible()
    target = plus.bounding_box()
    assert target is not None
    x, y = text["x"] + 12, target["y"] + target["height"] / 2 if below is None else text["y"] + below
    page.mouse.move(x, y)
    while x > target["x"] + target["width"] / 2:
        x -= 4
        page.mouse.move(x, y)
        assert plus.is_visible(), f"the plus went away with the pointer at {x - text['x']:.0f} px from the text"
    page.mouse.click(target["x"] + target["width"] / 2, y)


@pytest.mark.parametrize("where", ["description", "file"])
def test_the_plus_beside_a_rendered_block_stays_in_reach_on_the_way_from_the_text(repo, server, name, page, where):
    if where == "description":
        page.goto(server.url(f"/reviews/{name}"))
        scope = page.locator(".desc-inner")
        line = g.line_number(g.DESCRIPTION, "The notes gain a fourth item.")
        lines = f"Line {line} at"
        block = scope.locator("p", has_text="The notes gain a fourth item.")
    else:
        open_files(page, server, name)
        doc(page).locator("[data-cd=view][data-view=rendered]").click()
        scope = doc(page).locator(".ren-inner")
        line = g.line_number(g.DOC_ON_BRANCH, "Install the tool and run it once.")
        lines = f"Lines {line} to {line + 1} at"
        block = scope.locator("p", has_text="Install the tool and run it once.")

    walk_to_the_plus(page, scope, block)

    composer = scope.locator("[data-cd=composer]")
    expect(composer).to_contain_text(lines)
    expect(composer.locator("textarea")).to_be_focused()


def test_the_plus_on_a_hovered_diff_row_opens_a_composer_on_its_line(repo, server, name, page):
    open_files(page, server, name)
    row = doc(page).locator("tr.ln", has=page.locator('[data-cd=line][data-side=new][data-line="21"]'))
    plus = row.locator("[data-cd=line-plus]")
    expect(plus).to_be_hidden()

    row.locator("td.code").hover()
    expect(plus).to_be_visible()
    plus.click()

    composer = doc(page).locator("[data-cd=composer]")
    expect(composer).to_contain_text("Line 21 at")
    expect(composer.locator("textarea")).to_be_focused()


def test_a_shift_click_on_another_line_widens_a_composer_opened_with_the_plus(repo, server, name, page):
    open_files(page, server, name)
    first = doc(page).locator("tr.ln", has=page.locator('[data-cd=line][data-side=new][data-line="19"]'))
    first.locator("td.code").hover()
    first.locator("[data-cd=line-plus]").click()
    expect(doc(page).locator("[data-cd=composer]")).to_contain_text("Line 19 at")

    doc(page).locator('[data-cd=line][data-side=new][data-line="22"]').click(modifiers=["Shift"])

    composer = doc(page).locator("[data-cd=composer]")
    expect(composer).to_have_count(1)
    expect(composer).to_contain_text("Lines 19 to 22 at")


def test_the_editor_of_a_drafted_thread_opened_after_it_went_outdated_has_the_lines_it_was_written_on(repo, server, name, page):
    head = g.head(repo.worktree)
    server.act_ok(name, "scratch", "thread", anchor=server.anchor("doc.md", "new", (21, 22), head), body="Shorter:\n\n```suggestion\nIt fails loudly.\n```")
    g.commit_files(repo.worktree, {"doc.md": g.DOC_ON_BRANCH.replace("and exits with a status", "and exits, with a status")}, "Reword a line")
    open_files(page, server, name)

    doc(page).locator("[data-cd=draft] [data-act=draft-edit]").click()
    editor = doc(page).locator('.composer[data-key^="draft:"]')
    expect(editor.locator("[data-act=cmp-suggest]")).to_have_count(1)
    editor.locator("[data-act=cmp-tab][data-tab=preview]").click()
    expect(editor.locator(".cd-sg-del")).to_contain_text(["When the command fails, it says why on its error output", "and exits with a status other than zero."])
    editor.locator("[data-act=cmp-tab][data-tab=write]").click()
    editor.locator("textarea").fill("Changed after it went outdated.")
    drop_every_draft(server, name)

    kept = page.locator('.composer[data-key^="kept:"]')
    expect(kept.locator("textarea")).to_have_value("Changed after it went outdated.")
    expect(kept).to_contain_text("When the command fails, it says why on its error output")


def test_the_plus_of_a_block_shorter_than_the_plus_stays_in_reach(repo, server, name, page):
    server.act_ok(name, "direct", "describe", text=g.DESCRIPTION + "\n***\n\nAfter the rule.\n")
    rule = g.line_number(g.DESCRIPTION + "\n***\n", "***")
    page.goto(server.url(f"/reviews/{name}"))
    scope = page.locator(".desc-inner")
    block = scope.locator("hr")
    after = scope.locator("p", has_text="After the rule.").bounding_box()
    box = block.bounding_box()
    assert box is not None and after is not None and box["height"] < 6 and after["y"] - box["y"] > 6

    walk_to_the_plus(page, scope, block, below=(box["height"] + after["y"] - box["y"]) / 2)

    expect(scope.locator("[data-cd=composer]")).to_contain_text(f"Line {rule} at")


def test_the_plus_of_a_block_taller_than_the_view_sits_in_its_visible_part(repo, server, name, page):
    code = "".join(f"line {n} of the listing\n" for n in range(1, 201))
    g.commit_files(repo.worktree, {"listing.md": f"# Listing\n\n```\n{code}```\n\nAfter the listing.\n"}, "Add a listing")
    open_files(page, server, name)
    card = page.locator('[data-cd=file][data-path="listing.md"]')
    card.locator("[data-cd=view][data-view=rendered]").click()
    block = card.locator(".ren-inner pre")
    block.evaluate("(el) => el.scrollIntoView({ block: 'center' })")
    col = page.locator("#col").bounding_box()
    box = block.bounding_box()
    assert col is not None and box is not None and box["y"] < col["y"]

    page.mouse.move(box["x"] + 40, col["y"] + col["height"] / 2)

    plus = card.locator(".hovertool [data-act=block-comment]")
    expect(plus).to_be_visible()
    at = plus.bounding_box()
    assert at is not None and col["y"] <= at["y"] <= col["y"] + col["height"] - at["height"]
    plus.click()
    expect(card.locator("[data-cd=composer]")).to_contain_text("Lines 3 to 204 at")


def test_the_plus_of_a_tall_block_is_not_above_its_visible_part_where_the_file_stands_at_a_part_of_a_pixel(repo, server, name, page):
    code = "".join(f"line {n} of the listing\n" for n in range(1, 201))
    g.commit_files(repo.worktree, {"listing.md": f"# Listing\n\n```\n{code}```\n\nAfter the listing.\n"}, "Add a listing")
    open_files(page, server, name)
    card = page.locator('[data-cd=file][data-path="listing.md"]')
    card.locator("[data-cd=view][data-view=rendered]").click()
    block = card.locator(".ren-inner pre")
    block.evaluate("(el) => el.scrollIntoView({ block: 'center' })")
    col = page.locator("#col").bounding_box()
    # Other fonts than this machine's put the top of the file a quarter of a pixel under a whole one, as this does.
    inner = card.locator(".ren-inner")
    inner.evaluate("(el, top) => { el.style.position = 'relative'; el.style.top = `${(((top - el.getBoundingClientRect().top - 0.25) % 1) + 1) % 1}px`; }", col["y"] if col else 0)
    box, top = block.bounding_box(), inner.bounding_box()
    assert col is not None and box is not None and top is not None and box["y"] < col["y"]
    assert (col["y"] - top["y"]) % 1 == 0.25

    page.mouse.move(box["x"] + 40, col["y"] + col["height"] / 2)

    plus = card.locator(".hovertool [data-act=block-comment]")
    expect(plus).to_be_visible()
    at = plus.bounding_box()
    assert at is not None and col["y"] <= at["y"] <= col["y"] + col["height"] - at["height"]


def test_a_refresh_keeps_the_text_being_read_in_a_drafted_description(repo, server, name, page):
    text = "# A long description\n\n" + LONG
    draft = server.act_ok(name, "scratch", "describe", text=text).json["id"]
    page.goto(server.url(f"/reviews/{name}"))
    preview = page.locator("[data-cd=describe-draft-text]")
    expect(preview).to_contain_text("Paragraph 30 stands alone.")
    offset = """(text) => {
      const el = [...document.querySelectorAll('[data-cd=describe-draft-text] p')].find((x) => x.textContent.includes(text));
      return el.getBoundingClientRect().top - document.querySelector('#body .ov').getBoundingClientRect().top;
    }"""
    page.evaluate("(at) => { document.querySelector('#body .ov').scrollTop += at - 150; }", page.evaluate(offset, "Paragraph 30 stands alone."))
    before = page.evaluate(offset, "Paragraph 30 stands alone.")

    server.put(f"/api/reviews/{name}/drafts/{draft}", {"kind": "describe", "text": text.replace("Paragraph 1 stands", "An inserted paragraph.\n\nParagraph 1 stands")}).expect_ok()

    expect(preview).to_contain_text("An inserted paragraph.")
    assert abs(before - 150) <= 2
    assert abs(page.evaluate(offset, "Paragraph 30 stands alone.") - before) <= 2

