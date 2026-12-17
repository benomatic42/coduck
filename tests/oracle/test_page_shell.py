"""The app bar on every page: its tabs, the mark, the inbox icon and the settings with their numbers, the settings
menu, the shortcuts dialog and the question mark, Escape, the help of a question mark, an address that leads
nowhere, and the bar following the state repository without a reload; through the page's data-cd hooks."""

import time
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

import pagefixtures as pf
import statefixtures as sf
from pagefixtures import cd

PAGES = {
    "/": None,
    "/reviews": "reviews",
    "/projects": "projects",
    "/projects/1-the-feed": "projects",
    "/issues": "issues",
    "/issues/14-keep-the-pins-in-a-file": "issues",
    "/inbox": None,
    "/products": "products",
    "/products/1-coduck": "products",
    "/problems": None,
}
TABS = [("reviews", "Reviews", "/reviews"), ("projects", "Projects", "/projects"), ("issues", "Issues", "/issues"), ("products", "Products", "/products")]
ISSUES_KEYS = ["j k", "x", "Enter", "s", "/", "n"]
EVERYWHERE_KEYS = ["?", "Alt+/ Ctrl+Q", "Escape"]
OTHER_PAGES = ["home", "reviews", "projects", "project", "issue", "inbox"]


@pytest.mark.parametrize("address", sorted(PAGES))
def test_every_page_has_the_bar_with_its_tab_on(address, server, example_state, tab):
    bar = pf.app_bar(tab)

    tab.goto(server.url(address))

    expect(bar).to_be_visible()
    expect(bar).to_have_attribute("data-cd", "appbar")
    assert bar.evaluate("(el) => el.tagName === 'HEADER' && !el.closest('#app') && !el.classList.contains('topbar')")
    expect(bar.locator(cd("app-tab"))).to_have_count(4)
    assert bar.locator(cd("app-tab")).evaluate_all("(found) => found.map((el) => el.dataset.tab)") == [tab_id for tab_id, _, _ in TABS]
    for tab_id, words, href in TABS:
        link = bar.locator(cd("app-tab", tab=tab_id))
        expect(link).to_have_text(words)
        expect(link).to_have_attribute("href", href)
        if tab_id == PAGES[address]:
            expect(link).to_have_attribute("aria-current", "page")
        else:
            expect(link).not_to_have_attribute("aria-current", "page")
    for hook in ("brand", "search", "inbox", "settings"):
        expect(bar.locator(cd(hook))).to_have_count(1)
    expect(bar.locator(cd("menu"))).to_have_count(0)
    on_inbox = address == "/inbox"
    on_settings = address.startswith("/problems")
    for hook, on in (("inbox", on_inbox), ("settings", on_settings)):
        if on:
            expect(bar.locator(cd(hook))).to_have_attribute("aria-current", "page")
        else:
            expect(bar.locator(cd(hook))).not_to_have_attribute("aria-current", "page")


def test_the_mark_goes_home(server, example_state, tab):
    brand = pf.app_bar(tab).locator(cd("brand"))

    tab.goto(server.url("/issues"))

    expect(brand).to_have_attribute("href", "/")
    expect(brand).to_have_attribute("title", "Home")
    expect(brand.locator(cd("mark"))).to_have_count(1)
    expect(brand).to_contain_text("CoDuck")

    brand.click()

    tab.wait_for_url(server.url("/"))
    expect(tab.locator(cd("page-title"))).to_have_text("Home")
    expect(pf.app_bar(tab).locator(cd("app-tab"))).to_have_count(4)
    expect(pf.app_bar(tab).locator(f'{cd("app-tab")}[aria-current="page"]')).to_have_count(0)


def test_the_inbox_icon_counts_the_inbox_and_hides_zero(server, example_state, tab):
    icon = pf.app_bar(tab).locator(cd("inbox"))
    count = icon.locator(cd("inbox-count"))

    tab.goto(server.url("/projects"))

    expect(icon).to_have_attribute("href", "/inbox")
    expect(count).to_be_visible()
    expect(count).to_have_text(str(len(pf.INBOX)))
    expect(count).to_have_attribute("data-n", str(len(pf.INBOX)))

    example_state.commit({f"issues/{issue.name}.md": issue.file.replace("state: inbox\n", "state: todo\n") for issue in pf.ISSUES if issue.name in pf.INBOX})
    tab.reload()

    expect(count).to_have_attribute("data-n", "0")
    expect(count).to_be_hidden()


def test_the_settings_number_counts_problems_as_one(server, example_state, tab):
    cog = pf.app_bar(tab).locator(cd("settings"))
    count = cog.locator(cd("settings-count"))
    problems = server.get("/api/problems").expect_ok().json["problems"]

    tab.goto(server.url("/issues"))

    assert len(problems) == 4
    expect(count).to_be_visible()
    expect(count).to_have_text("1")
    expect(count).to_have_attribute("data-n", "1")
    expect(cog).to_have_attribute("aria-label", "Settings")

    example_state.commit(
        {
            "issues/i1-no-state.md": None,
            "projects/6-no-state.md": None,
            "issues/6-an-issue-of-a-product-that-is-gone.md": None,
            "issues/12-fold-the-feed-sections.md": sf.issue("Fold the sections of the feed", state="todo", labels=["page"], children=["13-count-the-folded-rows"]),
        }
    )
    tab.reload()

    expect(count).to_have_attribute("data-n", "0")
    expect(count).to_be_hidden()


def test_the_settings_menu_holds_the_remote_problems_and_shortcuts(server, example_state, tab):
    cog = pf.app_bar(tab).locator(cd("settings"))
    settings = tab.locator(cd("settings-menu"))
    items = settings.locator(cd("settings-item"))
    tab.goto(server.url("/issues"))

    expect(settings).to_have_count(0)
    cog.click()

    expect(settings).to_be_visible()
    expect(cog).to_have_attribute("aria-expanded", "true")
    assert items.evaluate_all("(found) => found.map((el) => el.dataset.item)") == ["remote", "held", "problems", "keys"]
    problems = settings.locator(cd("settings-item", item="problems"))
    keys = settings.locator(cd("settings-item", item="keys"))
    expect(problems).to_have_attribute("href", "/problems")
    expect(problems).to_contain_text("Problems")
    expect(problems).to_contain_text("4")
    expect(problems).to_contain_text("What CoDuck could not use as written in the state repository")
    expect(keys).to_contain_text("Keyboard shortcuts")
    expect(keys).to_contain_text("The keys of this page, and of the others")
    expect(settings.locator(cd("settings-item", item="remote"))).to_contain_text("Remote")

    keys.click()

    expect(settings).to_have_count(0)
    expect(pf.dialog(tab, "shortcuts")).to_be_visible()


def test_a_click_on_an_icons_number_is_a_click_on_the_icon(server, example_state, tab):
    bar = pf.app_bar(tab)
    tab.goto(server.url("/issues"))

    bar.locator(cd("settings-count")).click()

    expect(tab.locator(cd("settings-menu"))).to_be_visible()

    bar.locator(cd("settings-count")).click()

    expect(tab.locator(cd("settings-menu"))).to_have_count(0)

    bar.locator(cd("inbox-count")).click()

    tab.wait_for_url(server.url("/inbox"))


def shortcut_keys(section) -> list[str]:
    return section.locator(cd("shortcut")).evaluate_all("(found) => found.map((el) => el.dataset.keys)")


def test_question_mark_opens_the_shortcuts_with_this_page_first(server, example_state, tab):
    shortcuts = pf.dialog(tab, "shortcuts")
    sections = shortcuts.locator(cd("shortcut-section"))
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("page-title"))).to_have_text("Issues")

    tab.keyboard.press("?")

    expect(shortcuts).to_be_visible()
    expect(shortcuts).to_contain_text("Keyboard shortcuts")
    pages = sections.evaluate_all("(found) => found.map((el) => el.dataset.page)")
    assert pages[:2] == ["issues", "everywhere"]
    assert sorted(pages[2:]) == sorted(OTHER_PAGES)
    expect(sections.first).to_contain_text("On this page: Issues")
    assert shortcut_keys(sections.nth(0)) == ISSUES_KEYS
    assert shortcut_keys(sections.nth(1)) == EVERYWHERE_KEYS
    expect(sections.nth(0).locator(cd("shortcut", keys="Enter"))).to_contain_text("open the issue")
    expect(sections.nth(0).locator(cd("shortcut", keys="s"))).to_contain_text("star or unstar")
    expect(sections.nth(0).locator(cd("shortcut", keys="n"))).to_contain_text("new issue")
    expect(sections.nth(1).locator(cd("shortcut", keys="Escape"))).to_contain_text("close a menu, a panel or a dialog")

    tab.keyboard.press("Escape")
    expect(shortcuts).to_have_count(0)
    tab.goto(server.url("/problems"))
    expect(tab.locator(cd("page-title"))).to_have_text("Problems")
    tab.keyboard.press("?")

    expect(shortcuts).to_contain_text("This page has no keys of its own.")
    assert sections.evaluate_all("(found) => found.map((el) => el.dataset.page)")[0] == "everywhere"


def test_question_mark_is_typed_in_a_field(server, example_state, tab):
    search = pf.app_bar(tab).locator(cd("search"))
    tab.goto(server.url("/issues"))

    search.click()
    tab.keyboard.type("why?")

    expect(search).to_have_value("why?")
    tab.wait_for_timeout(300)
    expect(pf.dialog(tab, "shortcuts")).to_have_count(0)


def test_escape_closes_the_topmost_menu_panel_or_dialog(server, example_state, tab):
    bar = pf.app_bar(tab)
    shortcuts = pf.dialog(tab, "shortcuts")
    sort = pf.menu(tab, "sort")
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("page-title"))).to_have_text("Issues")

    tab.keyboard.press("?")
    expect(shortcuts).to_be_visible()

    tab.keyboard.press("Escape")

    expect(shortcuts).to_have_count(0)

    bar.locator(cd("settings")).click()
    expect(tab.locator(cd("settings-menu"))).to_be_visible()

    tab.keyboard.press("Escape")

    expect(tab.locator(cd("settings-menu"))).to_have_count(0)

    pf.bar(tab, "issues").locator(cd("bar-menu", menu="sort")).click()
    expect(sort).to_be_visible()

    tab.keyboard.press("Escape")

    expect(sort).to_have_count(0)
    assert urlsplit(tab.url).path == "/issues"


def test_help_opens_on_hover_click_and_key(server, example_state, tab):
    help_button = tab.locator(f"#app {cd('help')}").first
    tip = tab.locator(cd("ck-help"))
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("page-title"))).to_have_text("Issues")

    help_button.hover()

    expect(tip).to_be_visible()
    expect(tip).to_contain_text("in a project or in none")

    tab.locator(cd("page-title")).hover()

    expect(tip).to_have_count(0)

    help_button.click()

    expect(tip).to_be_visible()
    expect(help_button).to_have_attribute("aria-expanded", "true")
    tab.locator(cd("page-title")).hover()
    tab.wait_for_timeout(400)
    expect(tip).to_be_visible()

    tab.locator(cd("page-title")).click()

    expect(tip).to_have_count(0)
    expect(help_button).to_have_attribute("aria-expanded", "false")

    help_button.focus()

    expect(tip).to_be_visible()

    tab.keyboard.press("Escape")

    expect(tip).to_have_count(0)
    expect(help_button).to_be_focused()


@pytest.mark.parametrize("address", ["/nothing-here", "/issues/", "/issues/14-keep-the-pins-in-a-file/more", "/products/1-coduck/x", "/inbox/x"])
def test_an_unknown_address_says_nothing_is_there(address, server, example_state, tab):
    known = server.get(address.rsplit("/", 1)[0] if address.count("/") > 2 else "/issues")
    answer = server.get(address)

    shown = tab.goto(server.url(address))

    assert (known.status, known.headers.get("Content-Type", "").split(";")[0]) == (200, "text/html")
    assert answer.status == 404
    assert answer.json == {"error": f"nothing at GET {address}"}
    assert shown is not None
    assert shown.status == 404
    expect(tab.locator("body")).to_contain_text(f"nothing at GET {address}")


def test_the_bar_follows_a_command_without_a_reload(coduck, server, example_state, tab, tmp_path):
    bar = pf.app_bar(tab)
    count = bar.locator(cd("inbox-count"))
    settings = bar.locator(cd("settings-count"))
    tab.goto(server.url("/projects"))
    expect(count).to_have_attribute("data-n", "8")
    expect(settings).to_have_attribute("data-n", "1")
    tab.evaluate("() => { window.keptAcrossPolls = true; }")

    coduck.ok(tmp_path, "issue", "new", "-p", "1-coduck", "-t", "Reported from the command")

    expect(count).to_have_attribute("data-n", "9")
    expect(count).to_have_text("9")

    example_state.commit(
        {
            "issues/i1-no-state.md": None,
            "projects/6-no-state.md": None,
            "issues/6-an-issue-of-a-product-that-is-gone.md": None,
            "issues/12-fold-the-feed-sections.md": sf.issue("Fold the sections of the feed", state="todo", labels=["page"], children=["13-count-the-folded-rows"]),
        }
    )

    expect(settings).to_have_attribute("data-n", "0")
    expect(count).to_have_attribute("data-n", "8")
    assert tab.evaluate("() => window.keptAcrossPolls === true")


def test_no_page_logs_an_error(server, example_state, tab):
    logged: list[str] = []
    tab.on("console", lambda message: logged.append(message.text) if message.type == "error" else None)
    addresses = [
        "/",
        "/reviews",
        "/issues",
        "/issues?state=closed",
        *(f"/issues/{name}" for name in pf.ISSUE_NAMES),
        "/inbox",
        "/projects",
        "/projects?state=closed",
        *(f"/projects/{name}" for name in pf.PROJECTS),
        "/projects/1-the-feed?layout=state&state=all",
        "/projects/1-the-feed?tab=brief",
        "/projects/1-the-feed?tab=reviews",
        "/products",
        *(f"/products/{name}" for name in pf.PRODUCTS),
        "/problems",
    ]

    for address in addresses:
        tab.goto(server.url(address))
        expect(pf.app_bar(tab).locator(cd("inbox-count"))).to_have_attribute("data-n", "8")

    assert logged == []


WATCH = "/api/state/watch"
NEW_ISSUE = "40-written-while-the-page-looked-away"


def watching(method: str, url: str) -> bool:
    return method == "GET" and WATCH in url


def pumped(page, check, what: str, timeout: float = 15) -> None:
    """Waits until check holds while the page runs, so that its routed requests reach their handlers."""
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError(f"{what} did not hold within {timeout} seconds")
        page.wait_for_timeout(50)


def written_by_hand(state) -> None:
    state.commit({f"issues/{NEW_ISSUE}.md": sf.issue("Written while the page looked away", state="todo")})


def test_a_failed_first_watch_is_tried_again_and_reads_the_rows_again(server, example_state, tab):
    # The second watch is held until the commit has landed, so that it is the first answer the page gets.
    held = pf.hold(tab, watching)
    failed = pf.fail(tab, watching)
    new = tab.locator(cd("issue-row", name=NEW_ISSUE))
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("issue-row", name="19-move-the-cog"))).to_be_visible()
    pumped(tab, lambda: held.seen == 1, "a second watch after the failed one")

    written_by_hand(example_state)
    held.release()

    assert len(failed) == 1
    expect(new).to_be_visible()


def test_a_commit_between_the_reads_and_the_first_watch_answer_is_read(server, example_state, tab):
    held = pf.hold(tab, watching)
    new = tab.locator(cd("issue-row", name=NEW_ISSUE))
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("issue-row", name="19-move-the-cog"))).to_be_visible()
    pumped(tab, lambda: held.seen == 1, "the first watch")

    written_by_hand(example_state)
    held.release()

    expect(new).to_be_visible()


def test_a_redraw_keeps_the_focus_of_a_link_and_of_a_button(server, example_state, tab):
    link = tab.locator(cd("issue-row", name="19-move-the-cog")).locator(cd("row-title"))
    button = tab.locator(cd("issue-row", name="18-a-label-nobody-offers")).locator(cd("issue-state"))
    tab.goto(server.url("/issues"))
    expect(link).to_be_visible()

    link.focus()
    written_by_hand(example_state)

    expect(tab.locator(cd("issue-row", name=NEW_ISSUE))).to_be_visible()
    expect(link).to_be_focused()

    button.focus()
    example_state.commit({"issues/41-written-later-still.md": sf.issue("Written later still", state="todo")})

    expect(tab.locator(cd("issue-row", name="41-written-later-still"))).to_be_visible()
    expect(button).to_be_focused()


# ==== the second round of fixes


def api_read(method: str, url: str) -> bool:
    """A read of the state repository by a view or the bar: every GET of the routes but the watch."""
    path = urlsplit(url).path
    return method == "GET" and path.startswith("/api/") and path != WATCH


def test_a_read_answered_after_the_first_watch_on_an_older_version_is_read_again(server, example_state, tab):
    watch = pf.hold(tab, watching)
    reads = pf.late(tab, api_read)
    new = tab.locator(cd("issue-row", name=NEW_ISSUE))
    tab.goto(server.url("/issues"))
    pumped(tab, lambda: watch.seen == 1 and {"/api/issues", "/api/products"} <= set(reads.paths()), "the rows read and the first watch asked")

    written_by_hand(example_state)
    with tab.expect_response(lambda answer: WATCH in answer.url):
        watch.release()
    # The page takes the watch's answer before the rows arrive, the order in which their version was never compared.
    tab.wait_for_timeout(300)
    reads.deliver()

    expect(tab.locator(cd("issue-row", name="19-move-the-cog"))).to_be_visible()
    expect(new).to_be_visible()


def test_a_store_made_after_the_first_reads_of_none_is_read(server, isolated, tab):
    held = pf.hold(tab, watching)
    new = tab.locator(cd("issue-row", name=NEW_ISSUE))
    tab.goto(server.url("/issues"))
    expect(pf.section(tab, pf.REST).locator(cd("empty"))).to_be_visible()
    pumped(tab, lambda: held.seen == 1, "the first watch")

    sf.seed(isolated, {"products/1-coduck.md": sf.product("CoDuck"), f"issues/{NEW_ISSUE}.md": sf.issue("Written while the page looked away", state="todo")})
    held.release()

    expect(new).to_be_visible()


# Each page of the state repository, and what it shows once its first read has come back.
SHOWN = {
    "/issues": cd("issue-row", name="19-move-the-cog"),
    "/issues/14-keep-the-pins-in-a-file": cd("head", kind="issue", name="14-keep-the-pins-in-a-file"),
    "/projects": cd("project-row", name="1-the-feed"),
    "/projects/1-the-feed": cd("head", kind="project", name="1-the-feed"),
    "/products": cd("product-card", name="1-coduck"),
    "/problems": cd("problem-group", group="reference"),
    "/inbox": cd("inbox-row", name="8-names-in-addresses-ignore-case"),
}
FAILED = "a git call failed"
TOASTS = "() => { window.toasts = []; const t = document.getElementById('ck-toast'); new MutationObserver(() => window.toasts.push(t.textContent)).observe(t, { childList: true }); }"


def view_read(method: str, url: str) -> bool:
    """A read of a view: every GET of the routes but the watch and the feed of the bar."""
    return api_read(method, url) and urlsplit(url).path != "/api/feed"


def watch_answers(page) -> list[int]:
    """Counts every answer of the watch from now on: one entry per answer."""
    seen: list[int] = []
    page.on("response", lambda answer: seen.append(1) if answer.request.method == "GET" and urlsplit(answer.url).path == WATCH else None)
    return seen


def toasts(page) -> list[str]:
    return page.evaluate("() => window.toasts")


@pytest.mark.parametrize("address", sorted(SHOWN))
def test_a_refresh_that_fails_says_so_once_and_keeps_the_page(address, server, example_state, tab):
    shown = tab.locator(SHOWN[address])
    tab.goto(server.url(address))
    expect(shown).to_be_visible()
    tab.evaluate(TOASTS)
    answers = watch_answers(tab)
    reads = pf.failing(tab, view_read, error=FAILED)

    written_by_hand(example_state)
    pumped(tab, lambda: len(reads.failed) > 0, "the refresh after the commit")
    first, polls = len(reads.failed), len(answers)
    pumped(tab, lambda: len(answers) >= polls + 3, "three more polls")

    assert len(reads.failed) > first
    assert len(toasts(tab)) == 1
    assert FAILED in toasts(tab)[0]
    expect(shown).to_be_visible()
    expect(tab.locator(cd("read-failed"))).to_have_count(0)


def test_a_refresh_that_fails_again_after_one_that_worked_says_so_again(server, example_state, tab):
    later = "41-written-after-the-reads-came-back"
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("issue-row", name="19-move-the-cog"))).to_be_visible()
    tab.evaluate(TOASTS)
    answers = watch_answers(tab)
    reads = pf.failing(tab, view_read, error=FAILED)

    written_by_hand(example_state)
    pumped(tab, lambda: len(reads.failed) > 0, "the refresh after the commit")
    polls = len(answers)
    pumped(tab, lambda: len(answers) >= polls + 2, "two more polls")
    assert len(toasts(tab)) == 1

    reads.on = False

    expect(tab.locator(cd("issue-row", name=NEW_ISSUE))).to_be_visible()
    assert len(toasts(tab)) == 1

    reads.on = True
    failed = len(reads.failed)
    example_state.commit({f"issues/{later}.md": sf.issue("Written after the reads came back", state="todo")})
    pumped(tab, lambda: len(reads.failed) > failed, "the refresh after the second commit")
    polls = len(answers)
    pumped(tab, lambda: len(answers) >= polls + 2, "two more polls")

    assert len(toasts(tab)) == 2
    assert FAILED in toasts(tab)[1]
    expect(tab.locator(cd("issue-row", name=NEW_ISSUE))).to_be_visible()
    expect(tab.locator(cd("issue-row", name=later))).to_have_count(0)


def test_a_watch_that_never_answers_ends_as_failed_and_the_next_one_is_asked(server, example_state, tab):
    # The page's limit is a timer of its own, which the fake clock lets pass at once.
    tab.clock.install()
    held = pf.hold(tab, watching)
    new = tab.locator(cd("issue-row", name=NEW_ISSUE))
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("issue-row", name="19-move-the-cog"))).to_be_visible()
    pumped(tab, lambda: held.seen == 1, "the first watch")

    written_by_hand(example_state)
    tab.clock.fast_forward(20_000)

    expect(new).to_be_visible()
    assert held.seen >= 2


# ==== the third round of fixes

OTHER_FORMAT = "the state repository has format 2, and this version reads format 1"


def requests_to(page, path: str) -> list[str]:
    """Every GET of the path the page sends from now on."""
    sent: list[str] = []
    page.on("request", lambda request: sent.append(request.url) if request.method == "GET" and urlsplit(request.url).path == path else None)
    return sent


def test_a_refresh_refused_by_a_store_of_another_format_is_asked_again_on_later_polls(server, example_state, tab):
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("issue-row", name="19-move-the-cog"))).to_be_visible()
    tab.evaluate(TOASTS)
    answers = watch_answers(tab)
    asked = requests_to(tab, "/api/issues")
    refused: list[int] = []
    tab.on("response", lambda answer: refused.append(answer.status) if urlsplit(answer.url).path == "/api/issues" and answer.status == 409 else None)

    example_state.commit({"format": "2\n"})
    pumped(tab, lambda: len(refused) > 0, "the refresh refused")
    first, polls = len(asked), len(answers)
    pumped(tab, lambda: len(answers) >= polls + 3, "three more polls")

    assert len(asked) >= first + 2, f"{len(asked) - first} reads of the issues over three polls after the refusal"
    assert len(toasts(tab)) == 1
    expect(tab.locator(cd("issue-row", name="19-move-the-cog"))).to_be_visible()


def test_a_refused_refresh_draws_once_the_store_answers_again_with_main_where_it_was(server, example_state, tab):
    new = tab.locator(cd("issue-row", name=NEW_ISSUE))
    tab.goto(server.url("/issues"))
    expect(tab.locator(cd("issue-row", name="19-move-the-cog"))).to_be_visible()
    tab.evaluate(TOASTS)
    reads = pf.failing(tab, view_read, status=409, error=OTHER_FORMAT)

    written_by_hand(example_state)
    pumped(tab, lambda: len(toasts(tab)) == 1, "the refused refresh said so")
    version = sf.main(example_state.path)
    reads.on = False

    expect(new).to_be_visible()
    assert sf.main(example_state.path) == version
    assert len(toasts(tab)) == 1


def test_an_issue_that_is_gone_is_not_asked_for_on_every_poll(server, example_state, tab):
    name = "19-move-the-cog"
    tab.goto(server.url(f"/issues/{name}"))
    expect(tab.locator(cd("head", kind="issue", name=name))).to_be_visible()
    answers = watch_answers(tab)
    asked = requests_to(tab, f"/api/issues/{name}")

    example_state.commit({f"issues/{name}.md": None})
    expect(tab.locator(cd("not-found"))).to_be_visible()
    first, polls = len(asked), len(answers)
    pumped(tab, lambda: len(answers) >= polls + 3, "three more polls")

    assert len(asked) == first
