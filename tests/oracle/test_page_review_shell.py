"""A review and the list of reviews under the app bar: the review keeps its own bar, the first line of its head, below it, its keys
work and the shortcuts list them, drafted threads stand under Open threads, an agent shows as its icon alone, and
the list of reviews takes j, k, Enter and /; an entry of the history that names a tab the review does not have shows
the Overview. Rule 110: a review has no Tasks tab, and its epic and task files are Markdown files as any other."""

import re
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

import gitfixtures as g
import pagefixtures as pf
import reviewpage as rp
from pagefixtures import cd

LINE = 21
F = "-" * 3
EPIC = "plan/coduck.epic.md"
TASK = "plan/tasks/drop-the-tab.task.md"
BROKEN = "plan/tasks/broken.task.md"
PLAN = {
    EPIC: f"{F}\nproject: coduck\n{F}\n\n# Drop the Tasks tab\n\n- [Drop the tab](tasks/drop-the-tab.task.md)\n\n  What the tab drew goes with it.\n",
    TASK: f"{F}\nstate: in progress\nwaits-for:\n  - broken.task.md\npull-requests: [example/coduck#1]\n{F}\n\n# Drop the tab\n\n- [ ] take the module out\n",
    BROKEN: f"{F}\nstate: todo\nreview:\n  number: 3\n{F}\n\n# A header no reader takes\n",
}
# Beside each, a file with the same bytes whose name ends in .md alone.
TWINS = {path: path.replace(".epic.md", ".md").replace(".task.md", ".md") for path in PLAN}
REMOVED = ("/static/tasks.js", "/static/tasktab.js", "/static/tasks.css")
CARD_HOOKS = "(card) => [...card.querySelectorAll('.card-head [data-cd]')].map((el) => el.dataset.cd)"
SHOWN = """() => ({
  tabs: [...document.querySelectorAll('[data-cd=tab]')].map((el) => [el.dataset.tab, el.classList.contains('on')]),
  cards: [...document.querySelectorAll('#body [data-cd=file]')].map((el) => el.dataset.path),
})"""


def opened(repo, coduck, note, count: int = 1) -> list[str]:
    names = [rp.opened(coduck, repo.worktree, note)]
    for n in range(2, count + 1):
        branch = g.branch_worktree(repo, f"more-{n}", {f"more-{n}.txt": f"{n}\n"}, f"Add more {n}")
        names.append(rp.opened(coduck, branch, note, f"# Add more {n}\n"))
    return names


def thread_on_doc(server, repo, name: str, mode: str, body: str) -> None:
    anchor = server.anchor("doc.md", "new", (LINE, LINE), g.head(repo.worktree))
    server.act_ok(name, mode, "thread", anchor=anchor, body=body)


def planned(repo, coduck, note) -> str:
    """A review whose branch adds an epic, a task, a task whose header cannot be read, and the twin of each."""
    g.commit_files(repo.worktree, PLAN | {TWINS[path]: text for path, text in PLAN.items()}, "Add the plan")
    return rp.opened(coduck, repo.worktree, note)


def rendered(page, path: str):
    card = page.locator(cd("file", path=path))
    card.locator(cd("view", view="rendered")).click()
    shown = card.locator(".ren-inner .cd-md").first
    expect(shown).to_be_attached()
    return shown


def coming_back_to(page, view: str) -> dict:
    """What a load shows that comes back to an entry of the history holding the view: the tabs, which of them is
    on, and the cards of Files changed in the body."""
    page.evaluate("(view) => history.replaceState({ tab: view, top: 0 }, '')", view)
    page.reload()
    expect(page.locator("#app .topbar").locator(cd("top-title"))).to_have_text(g.TITLE)
    expect(page.locator("#body > *").first).to_be_attached()
    return page.evaluate(SHOWN)


def test_the_review_keeps_its_head_below_the_app_bar(repo, coduck, note, server, tab):
    [name] = opened(repo, coduck, note)
    app_bar = pf.app_bar(tab)
    review_bar = tab.locator("#app .topbar")

    tab.goto(rp.address(server, name))

    expect(review_bar).to_have_attribute("data-cd", "review-head")
    for hook in ("base", "branch"):
        expect(tab.locator(cd("review-facts")).locator(cd("review-branch")).locator(cd(hook))).to_have_count(1)
    for hook in ("new-count", "brand", "app-tab", "search", "inbox", "settings"):
        expect(review_bar.locator(cd(hook))).to_have_count(0)
        expect(app_bar.locator(cd(hook)).first).to_be_attached()
    expect(app_bar.locator(cd("app-tab", tab="reviews"))).to_have_attribute("aria-current", "page")
    above = app_bar.bounding_box()
    below = review_bar.bounding_box()
    assert above is not None and below is not None
    assert above["y"] + above["height"] <= below["y"] + 0.5
    assert tab.evaluate("() => document.querySelectorAll('.topbar').length") == 1


def test_a_review_has_no_tasks_tab(repo, coduck, note, server, tab):
    name = planned(repo, coduck, note)
    tab.goto(rp.address(server, name))

    pf.expect_attrs(tab.locator(cd("tab")), "data-tab", ["overview", "files"])

    tab.locator(cd("tab", tab="files")).click()
    for path, twin in TWINS.items():
        card, beside = tab.locator(cd("file", path=path)), tab.locator(cd("file", path=twin))
        expect(card.locator(cd("edit-file"))).to_be_visible()
        expect(beside.locator(cd("edit-file"))).to_be_visible()
        assert card.evaluate(CARD_HOOKS) == beside.evaluate(CARD_HOOKS), path
        assert rendered(tab, path).inner_html() == rendered(tab, twin).inner_html(), path
    expect(rendered(tab, EPIC).locator(cd("header"))).to_contain_text("coduck")
    expect(rendered(tab, BROKEN).locator("h1")).to_have_text("A header no reader takes")
    expect(tab.locator(cd("header-problem"))).to_have_count(0)

    # A browser tab opened under a version with the Tasks tab can come back to an entry of the history that names it.
    former = coming_back_to(tab, "tasks")

    assert former == {"tabs": [["overview", True], ["files", False]], "cards": []}


def test_a_history_entry_of_a_tab_the_review_has_not_shows_the_overview(repo, coduck, note, server, tab):
    [name] = opened(repo, coduck, note)
    tab.goto(rp.address(server, name))
    expect(tab.locator(cd("tab", tab="overview"))).to_have_class(re.compile(r"\bon\b"))
    as_it_opens = tab.evaluate(SHOWN)

    unknown = coming_back_to(tab, "nothing-here")

    assert unknown == as_it_opens == {"tabs": [["overview", True], ["files", False]], "cards": []}


def test_the_page_asks_for_nothing_of_the_tasks(repo, coduck, note, server, tab):
    name = planned(repo, coduck, note)
    asked: list[str] = []
    tab.on("request", lambda request: asked.append(urlsplit(request.url).path))
    tab.goto(rp.address(server, name))
    tab.locator(cd("tab", tab="files")).click()
    expect(tab.locator(cd("file", path=EPIC)).locator(cd("edit-file"))).to_be_visible()

    assert [path for path in asked if path in REMOVED or path.endswith("/tasks")] == []
    assert tab.evaluate("() => 'CoDuckTasks' in window") is False


def test_an_epic_and_a_task_file_are_edited_and_pulled_as_any_markdown_file(repo, coduck, note, server, tab):
    name = planned(repo, coduck, note)
    changed = {EPIC: PLAN[EPIC] + "\nA line the reviewer adds.\n", TASK: PLAN[TASK].replace("state: in progress", "state: complete")}
    tab.goto(rp.address(server, name))
    tab.locator("[data-cd=mode] [data-mode=direct]").click()
    tab.locator(cd("tab", tab="files")).click()

    for path, text in changed.items():
        card = tab.locator(cd("file", path=path))
        card.locator(cd("edit-file")).click()
        tab.locator("[data-cd=editor] textarea").fill(text)
        tab.locator(cd("editor-save")).click()
        expect(card.locator(cd("pending-edit"))).to_have_count(1)

    assert {e["path"]: (e["state"], e["after"]) for e in server.review(name)["edits"]} == {path: ("pending", text) for path, text in changed.items()}

    pulled = coduck(repo.worktree, "review", "pull")

    assert pulled.status == 0, pulled.err
    assert {path: (repo.worktree / path).read_text() for path in changed} == changed
    assert g.staged_paths(repo.worktree) == sorted(changed)


def test_review_keys_work_and_the_shortcuts_list_them(repo, coduck, note, server, tab):
    [name] = opened(repo, coduck, note)
    thread_on_doc(server, repo, name, "direct", "Say which status.")
    shortcuts = pf.dialog(tab, "shortcuts")
    tab.goto(rp.address(server, name))
    tab.locator(cd("tab", tab="files")).click()
    expect(tab.locator('[data-cd=file][data-path="doc.md"] [data-cd=thread]')).to_have_count(1)

    tab.locator("#col").click(position={"x": 5, "y": 5})
    tab.keyboard.press("j")

    expect(tab.locator("#navpos")).to_have_text("Thread 1 of 1")

    tab.keyboard.press("?")

    expect(shortcuts).to_be_visible()
    first = shortcuts.locator(cd("shortcut-section")).first
    expect(first).to_have_attribute("data-page", "review")
    expect(first).to_contain_text("On this page: A review")
    assert first.locator(cd("shortcut")).evaluate_all("(found) => found.map((el) => el.dataset.keys)") == ["o f", "n p", "j k", "] [", "v", "z"]
    expect(first.locator(cd("shortcut", keys="n p"))).to_contain_text("the next or the previous change")
    expect(first.locator(cd("shortcut", keys="j k"))).to_contain_text("the next or the previous thread")
    expect(first.locator(cd("shortcut", keys="o f"))).to_contain_text("Overview or Files changed")
    expect(first.locator(cd("shortcut", keys="] ["))).to_contain_text("the next or the previous file")
    expect(first.locator(cd("shortcut", keys="v"))).to_contain_text("mark the file in view viewed, or unmark it")

    tab.keyboard.press("Escape")

    expect(shortcuts).to_have_count(0)
    tab.keyboard.press("k")
    expect(tab.locator("#navpos")).to_have_text("No more threads above")


def test_drafted_threads_under_open_threads(repo, coduck, note, server, tab):
    [name] = opened(repo, coduck, note)
    thread_on_doc(server, repo, name, "direct", "Posted at once.")
    thread_on_doc(server, repo, name, "scratch", "Kept as a draft.")
    side = tab.locator(cd("side-thread"))

    tab.goto(rp.address(server, name))

    expect(side).to_have_count(2)
    posted = tab.locator(cd("side-thread"), has_text="Posted at once.")
    drafted = tab.locator(cd("side-thread"), has_text="Kept as a draft.")
    expect(posted).not_to_have_attribute("data-draft", "1")
    expect(drafted).to_have_attribute("data-draft", "1")
    expect(drafted).to_contain_text("draft")
    expect(drafted).to_contain_text("doc.md")

    drafted.click()

    expect(tab.locator(cd("tab", tab="files"))).to_have_class(re.compile(r"\bon\b"))
    expect(tab.locator('[data-cd=file][data-path="doc.md"] [data-cd=draft]')).to_be_in_viewport()


def test_no_agent_pill_the_icon_says_agent(repo, coduck, note, server, tab):
    [name] = opened(repo, coduck, note)
    coduck.ok(repo.worktree, "review", "reply", "conversation", note("Ready for another look."))
    server.act_ok(name, "direct", "reply", thread="conversation", body="Looking now.")
    conversation = tab.locator('[data-cd=thread][data-thread="conversation"]')
    by_agent = conversation.locator("[data-cd=message]", has_text="Ready for another look.")
    by_reviewer = conversation.locator("[data-cd=message]", has_text="Looking now.")

    tab.goto(rp.address(server, name))

    expect(by_agent.locator('[title="Agent"]')).to_have_count(1)
    expect(by_agent).not_to_contain_text("Agent")
    expect(by_reviewer.locator('[title="Agent"]')).to_have_count(0)
    expect(tab.locator(".tag-agent")).to_have_count(0)


def test_the_reviews_list_keys(repo, coduck, note, server, tab):
    names = opened(repo, coduck, note, 3)
    rows = tab.locator(cd("row"))
    tab.goto(server.url("/reviews"))
    expect(rows).to_have_count(3)
    order = rows.evaluate_all("(found) => found.map((el) => el.dataset.review)")
    assert sorted(order) == sorted(names)

    expect(tab.locator(cd("key-hints"))).to_have_text("j k move · Enter opens the review · s stars or unstars it · / filter")
    expect(tab.locator(f'{cd("row")}[aria-current="true"]')).to_have_count(0)

    tab.keyboard.press("j")
    expect(rows.nth(0)).to_have_attribute("aria-current", "true")
    tab.keyboard.press("j")
    expect(rows.nth(1)).to_have_attribute("aria-current", "true")
    expect(rows.nth(0)).not_to_have_attribute("aria-current", "true")
    tab.keyboard.press("j")
    tab.keyboard.press("j")
    expect(rows.nth(2)).to_have_attribute("aria-current", "true")
    tab.keyboard.press("k")
    expect(rows.nth(1)).to_have_attribute("aria-current", "true")

    tab.keyboard.press("Enter")

    tab.wait_for_url(rp.address(server, order[1]))
    assert urlsplit(tab.url).path == f"/reviews/{order[1]}"

    tab.goto(server.url("/reviews"))
    expect(rows).to_have_count(3)
    tab.keyboard.press("/")

    expect(tab.locator(cd("list-search"))).to_be_focused()

    tab.keyboard.type("j")

    expect(tab.locator(cd("list-search"))).to_have_value("j")
    expect(tab.locator(f'{cd("row")}[aria-current="true"]')).to_have_count(0)


DIAGRAM = "```mermaid\ngraph LR\n  A[Read the change] ==> B[Write a comment]\n```\n"
ON = re.compile(r"\bon\b")


def shortcuts_open(page) -> None:
    page.keyboard.press("?")


def settings_open(page) -> None:
    pf.app_bar(page).locator(cd("settings")).click()


OVERLAYS = {"shortcuts": (shortcuts_open, cd("ck-dialog", dialog="shortcuts")), "settings": (settings_open, cd("settings-menu"))}


@pytest.mark.parametrize("overlay", sorted(OVERLAYS))
def test_review_keys_do_nothing_under_a_dialog_or_menu_of_the_app_bar(overlay, repo, coduck, note, server, tab):
    [name] = opened(repo, coduck, note)
    opens, shown = OVERLAYS[overlay]
    overview = tab.locator(cd("tab", tab="overview"))
    files = tab.locator(cd("tab", tab="files"))
    tab.goto(rp.address(server, name))
    expect(overview).to_have_class(ON)

    opens(tab)
    expect(tab.locator(shown)).to_be_visible()
    for key in ("n", "j", "p", "k"):
        tab.keyboard.press(key)
    tab.wait_for_timeout(300)

    expect(overview).to_have_class(ON)
    expect(files).not_to_have_class(ON)
    expect(tab.locator("#navpos")).to_have_text("")

    tab.keyboard.press("Escape")
    expect(tab.locator(shown)).to_have_count(0)
    tab.keyboard.press("n")

    expect(files).to_have_class(ON)
    expect(tab.locator("#navpos")).to_have_text(re.compile(r"^Change 1 of \d+$"))


def test_question_mark_does_nothing_under_an_open_diagram(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION + "\n" + DIAGRAM)
    diagram = tab.locator(cd("diagram-dialog"))
    tab.goto(rp.address(server, name))
    tab.locator(".desc-inner .cd-mermaid pre.mermaid > svg").click()
    expect(diagram).to_be_visible()

    tab.keyboard.press("?")
    tab.wait_for_timeout(300)

    expect(pf.dialog(tab, "shortcuts")).to_have_count(0)
    expect(diagram).to_be_visible()

    tab.keyboard.press("Escape")

    expect(diagram).to_have_count(0)
    expect(pf.dialog(tab, "shortcuts")).to_have_count(0)


def test_a_drafted_thread_whose_lines_are_gone_says_outdated(repo, coduck, note, server, tab):
    [name] = opened(repo, coduck, note)
    thread_on_doc(server, repo, name, "direct", "Posted on the old lines.")
    thread_on_doc(server, repo, name, "scratch", "Drafted on the old lines.")
    g.commit_files(repo.worktree, {"doc.md": g.DOC_ON_BRANCH.replace("When the command fails", "When it fails")}, "Reword the troubleshooting")
    posted = tab.locator(cd("side-thread"), has_text="Posted on the old lines.")
    drafted = tab.locator(cd("side-thread"), has_text="Drafted on the old lines.")

    tab.goto(rp.address(server, name))

    expect(posted).to_contain_text("outdated")
    expect(drafted).to_have_attribute("data-draft", "1")
    expect(drafted).to_contain_text("outdated")
    expect(drafted).not_to_contain_text(f"line {LINE}")


# ==== the second round of fixes


def test_a_held_n_moves_through_the_changes(repo, coduck, note, server, tab):
    [name] = opened(repo, coduck, note)
    tab.goto(rp.address(server, name))
    expect(tab.locator(cd("tab", tab="overview"))).to_have_class(ON)

    for _ in range(4):
        tab.keyboard.down("n")
    tab.keyboard.up("n")

    expect(tab.locator("#navpos")).to_have_text(re.compile(r"^Change 4 of \d+$"))


def test_a_held_tab_stays_inside_an_open_diagram(repo, coduck, note, server, tab):
    name = rp.opened(coduck, repo.worktree, note, g.DESCRIPTION + "\n" + DIAGRAM)
    diagram = tab.locator(cd("diagram-dialog"))
    tab.goto(rp.address(server, name))
    tab.locator(".desc-inner .cd-mermaid pre.mermaid > svg").click()
    expect(diagram).to_be_visible()

    inside = []
    for _ in range(12):
        tab.keyboard.down("Tab")
        inside.append(tab.evaluate("() => !!document.activeElement.closest('[data-cd=diagram-dialog], [data-cd=diagram-backdrop]')"))
    tab.keyboard.up("Tab")

    assert inside == [True] * 12
    expect(diagram).to_be_visible()


def test_a_held_j_moves_on_through_the_reviews(repo, coduck, note, server, tab):
    opened(repo, coduck, note, 3)
    rows = tab.locator(cd("row"))
    tab.goto(server.url("/reviews"))
    expect(rows).to_have_count(3)

    for _ in range(3):
        tab.keyboard.down("j")
    tab.keyboard.up("j")

    expect(rows.nth(2)).to_have_attribute("aria-current", "true")
    expect(tab.locator(f'{cd("row")}[aria-current="true"]')).to_have_count(1)
