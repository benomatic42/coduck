// The app bar above every page, outside #app: the mark, which goes Home; the tabs Reviews, with the count of the
// reviews new for you, Projects, Issues and Products; the search with its popup; the inbox with its count; the
// settings with the number of what needs attention and its menu. The notice under the bar when the state repository
// has no remote or the last push to it failed, and the remote's dialog. The keyboard shortcuts dialog, the key ?,
// the keys of the page that is shown, and Escape, which closes the topmost menu, panel or dialog before the page sees
// the key.
// Takes S, esc, plural and LOGO from state.js, the count of what is new and New for you from list.js, the pieces
// from ui.js, the requests from things.js and command from commands.js, which it gives the commands of every page.
// Offers mountShell, drawNewCount, searchAgain, registerKeys, openShortcuts, overPage.
import { S, esc, plural, LOGO } from "./state.js";
import { newCount, showNew } from "./list.js";
import { IC, pill, num, time, dialog, closeDialog, dialogOpen, menuOpen, escape, matchesWords, formError, toast, failed, on, listen } from "./ui.js";
import { command } from "./commands.js";
import { feed, search, href, watch, watchRemote, watchLost, newest, remote, setRemote, dropRemote, pushAgain, held, about } from "./things.js";

export { mountShell, drawNewCount, searchAgain, registerKeys, openShortcuts, overPage };

let nav = "";
let page = "";
let settingsIs = false;
// What GET /api/feed told last, which the bar reads for the counts of the inbox and of the settings alone.
let told = null;
let askFeed = null;
let closeSearch = () => false;
// The search's reviews come from the listing, so an open popup draws again when a listing lands.
let searchAgain = () => {};
// The pusher's view of the remote, {url, last, pending, fetched, waiting, held, log, problems}, as last read; null
// until then.
let pushes = null;
let askRemote = null;
let statePath = null;
// Rule 483: the name of the state repository the server serves, from GET /api/state.
let stateName = null;
// Rule 466: the id of the newest held entry, read while the remote counts one, for the notice closed on it.
let heldNewest = null;
let askHeld = null;
let noticeShown = "";
const keyTables = new Map();
const keyHandlers = new Map();
// The notices a reader closed, for the browser tab's session: the one of no remote, and the one of a failure, by the
// URL it was about, until a push and a fetch went through; and the one of held actions, by the newest entry it was
// closed on.
const CLOSED_NONE = "coduck.notice.none";
const CLOSED_FAILED = "coduck.notice.failed";
const CLOSED_HELD = "coduck.notice.held";

const bar = () => document.getElementById("appbar");
const notices = () => document.getElementById("ck-notices");

// nav names the tab or icon that is on (reviews, projects, issues, products, inbox, settings, or none); this names
// the page whose keys the shortcuts dialog shows first.
function mountShell(onTab, thisPage) {
  nav = onTab || "";
  page = thisPage || "";
  const el = bar();
  if (!el) return;
  el.innerHTML = barHtml();
  el.insertAdjacentHTML("afterend", '<div id="ck-notices" class="ck-notices"></div>');
  listen(notices());
  on("remote-setup", () => openRemote());
  on("notice-close", closeNotice);
  on("remote-remove", takeAway);
  on("remote-retry", tryAgain);
  askFeed = newest(feed);
  askRemote = newest(remote);
  wireSearch(el.querySelector("[data-cd=search]"));
  el.addEventListener("click", clicked);
  watch(() => readFeed());
  watchRemote(readRemote);
  watchLost(drawLost);
  readFeed();
  drawNewCount();
  wireCommands();
}

// The commands of every page in the palette: the pages of the bar, the search, and the items of the settings.
function wireCommands() {
  const go = (to) => () => {
    location.href = to;
  };
  const pages = [
    ["home", "Home", "start"],
    ["reviews", "Reviews", "list"],
    ["projects", "Projects", "boards"],
    ["issues", "Issues", "list"],
    ["products", "Products", ""],
    ["inbox", "the inbox", "triage"],
  ];
  for (const [id, title, words] of pages) command({ id: `go-${id}`, title: `Go to ${title}`, words: `open page ${words}`, when: () => page !== id, run: go(href(id)) });
  command({ id: "search", title: "Search by title or name", words: "find issue project review product", run: () => bar().querySelector("[data-cd=search]").focus() });
  command({
    id: "remote",
    title: "The remote",
    words: "settings backup push fetch sync",
    run: () => {
      closeSettings();
      openRemote();
    },
  });
  command({ id: "go-held", title: "Go to Held back", words: "settings actions retry drop", when: () => page !== "held", run: go("/held") });
  command({ id: "go-problems", title: "Go to Problems", words: "settings broken files", when: () => page !== "problems", run: go(href("problems")) });
  command({
    id: "shortcuts",
    title: "Keyboard shortcuts",
    words: "keys help",
    keys: "?",
    run: () => {
      closeSettings();
      openShortcuts();
    },
  });
}

const SETTINGS_TITLE = "Settings: the remote, held back actions, problems and keyboard shortcuts";

// A tab is its word's link and, for Reviews, the slot of its count, which is a link of its own, both inside the
// tab's underline.
function barHtml() {
  const tab = (id, label, to, icon, slot = "") => `<span class="ck-tab${nav === id ? " on" : ""}"><a class="ck-tab-w" href="${to}" data-cd="app-tab" data-tab="${id}"${nav === id ? ' aria-current="page"' : ""}>${icon}${label}</a>${slot}</span>`;
  const tabs = `<nav class="ck-nav" aria-label="Pages">${tab("reviews", "Reviews", "/reviews", IC.review, '<span class="ck-tab-slot" data-f="new-slot"></span>')}${tab("projects", "Projects", "/projects", IC.project)}${tab("issues", "Issues", "/issues", IC.issue)}${tab("products", "Products", "/products", IC.product)}</nav>`;
  const brand = `<a class="brand" href="/" data-cd="brand" title="Home"${page === "home" ? ' aria-current="page"' : ""}>${LOGO}<span>CoDuck</span></a>`;
  const find = `<div class="ck-searchwrap"><label class="search ck-search">${IC.search}<input type="search" data-cd="search" placeholder="Search" aria-label="Search by title or name" title="Search by title or name" autocomplete="off" spellcheck="false"></label></div>`;
  const inbox = `<a class="icon-btn ck-ibtn${nav === "inbox" ? " on" : ""}" href="/inbox" data-cd="inbox" aria-label="Inbox" title="The inbox"${nav === "inbox" ? ' aria-current="page"' : ""}>${IC.inbox}<b class="ck-ib-n zero" data-cd="inbox-count" data-n="0">0</b></a>`;
  const cog = `<span class="ck-setwrap"><button type="button" class="icon-btn ck-ibtn${nav === "settings" ? " on" : ""}" data-cd="settings" aria-label="Settings" aria-expanded="false" title="${SETTINGS_TITLE}"${nav === "settings" ? ' aria-current="page"' : ""}>${IC.cog}<b class="ck-ib-n warn zero" data-cd="settings-count" data-n="0">0</b></button></span>`;
  return `<div class="ck-bar">${brand}${tabs}${lostHtml()}${find}${inbox}${cog}</div>`;
}

// The count of the reviews new for you on the Reviews tab, which New for you on the Reviews list keeps with no other
// filter. It is not in the page while it is 0 or before the listing was read once, and a read that failed leaves it
// as it was; it changes in place, so that a focus on it stays, and moves with no announcement.
function drawNewCount() {
  const slot = bar() && bar().querySelector("[data-f=new-slot]");
  if (!slot || !S.listing) return;
  const n = newCount();
  let link = slot.querySelector("[data-cd=new-count]");
  if (!n) {
    if (link) link.remove();
    return;
  }
  if (!link) {
    slot.innerHTML = '<a class="ck-new-n" href="/reviews?state=new" data-cd="new-count"></a>';
    link = slot.firstElementChild;
  }
  const words = n === 1 ? "1 review has" : `${n} reviews have`;
  link.dataset.n = String(n);
  link.title = `${words} something new for you. Opens the Reviews list at New for you`;
  link.setAttribute("aria-label", n === 1 ? "1 review new for you" : `${n} reviews new for you`);
  link.textContent = n > 99 ? "99+" : String(n);
}

// Rule 489: the mark of a watch that has not answered, left of the search, while it is lost.
const LOST_CLOCK = new Intl.DateTimeFormat(undefined, { timeStyle: "medium" });
let lostAt = null;
const lostHtml = () =>
  lostAt === null
    ? ""
    : `<span class="ck-lost" data-cd="watch-lost" data-since="${esc(new Date(lostAt).toISOString())}" title="Not following changes. The page has not heard from the server since ${esc(LOST_CLOCK.format(new Date(lostAt)))}. It shows what it read then, and reads everything again once the server answers.">${IC.loop}<span class="ck-lost-w">Not following changes</span></span>`;
function drawLost(since) {
  lostAt = since;
  const el = bar();
  if (!el) return;
  const was = el.querySelector("[data-cd=watch-lost]");
  if (was) was.remove();
  if (since !== null) el.querySelector(".ck-searchwrap").insertAdjacentHTML("beforebegin", lostHtml());
}

// The counts follow every change of main, from the newest read only; a read that fails keeps what was told before.
async function readFeed() {
  try {
    const got = await askFeed();
    if (!got) return;
    told = got;
  } catch {
    return;
  }
  drawCounts();
  drawNotice();
  drawRemoteRow();
  const shown = settingsIs && bar().querySelector("[data-f=problems-state]");
  if (shown) shown.innerHTML = problemsState();
}

// The settings count the problems as one, however many, a missing remote as one and a failing push as one; neither
// of the last two counts while there is no state repository.
function drawCounts() {
  const el = bar();
  if (!el || !told) return;
  const count = (hook, n, title) => {
    const b = el.querySelector(`[data-cd=${hook}]`);
    b.textContent = String(n);
    b.dataset.n = String(n);
    b.classList.toggle("zero", !n);
    b.parentElement.title = title;
  };
  count("inbox-count", told.inbox, `The inbox: ${plural(told.inbox, "issue")} that nobody has triaged yet`);
  const remoteIs = remoteState();
  const failure = remoteIs === "failed" ? (pushFailed() ? "a failed push" : "a failed fetch") : "";
  const holding = heldCount();
  const needs = [told.problems ? plural(told.problems, "problem") : "", remoteIs === "none" ? "no remote" : failure, holding ? `${plural(holding, "action")} held back` : ""].filter(Boolean);
  count("settings-count", (told.problems ? 1 : 0) + (remoteIs === "none" || remoteIs === "failed" ? 1 : 0) + (holding ? 1 : 0), `${SETTINGS_TITLE}${needs.length ? `. Needs attention: ${needs.join(" and ")}` : ""}`);
}

// none, set or failed while the state repository exists and the remote has been read; null otherwise. Rule 485: a
// failed fetch alone is a failure too.
function remoteState() {
  if (!pushes || !told || told.version == null) return null;
  if (pushes.url == null) return "none";
  return pushFailed() || fetchFailed() ? "failed" : "set";
}
const pushFailed = () => !!(pushes && pushes.last && !pushes.last.ok);
const fetchFailed = () => !!(pushes && pushes.fetched && !pushes.fetched.ok);
// Rule 466: how many entries are held back, as the remote's view counts them; 0 before it was read.
const heldCount = () => (pushes && pushes.held) || 0;

// A move of the watch's digest of the remote reads the remote again, and nothing else; a read that fails keeps what
// was shown.
async function readRemote() {
  let got;
  try {
    got = await askRemote();
  } catch {
    return;
  }
  if (got) showRemote(got);
}

// The row's state comes from the remote's answer and the feed's, in whichever order they came.
function drawRemoteRow() {
  const row = settingsIs && bar().querySelector("[data-cd=settings-item][data-item=remote]");
  if (row) {
    row.dataset.state = remoteState() || "";
    row.innerHTML = remoteRow();
  }
  const heldItem = settingsIs && bar().querySelector("[data-cd=settings-item][data-item=held]");
  if (heldItem) heldItem.innerHTML = heldRow();
}

function showRemote(got) {
  pushes = got;
  // A closed notice of a failure stays closed while the pushes or the fetches of that URL fail, and comes back for a
  // failure after a push and a fetch that went through, or for another URL.
  const closed = kept(CLOSED_FAILED);
  if (closed !== null && (got.url !== closed || !(pushFailed() || fetchFailed()))) keep(CLOSED_FAILED, null);
  if (statePath == null || stateName == null) {
    about().then(
      (a) => {
        statePath = a.path;
        stateName = a.name;
        drawNotice();
        drawRemoteRow();
        drawSync();
      },
      () => {},
    );
  }
  if (got.held) readHeld();
  else heldNewest = null;
  drawCounts();
  drawNotice();
  drawRemoteRow();
  drawSync();
}

// Rule 466: the newest held entry, which the notice of held actions is closed on; a read that fails keeps the one
// read before.
async function readHeld() {
  if (!askHeld) askHeld = newest(held);
  let list;
  try {
    list = await askHeld();
  } catch {
    return;
  }
  if (!list) return;
  heldNewest = list.length ? list[0].id : null;
  drawNotice();
}

function kept(key) {
  try {
    return sessionStorage.getItem(key);
  } catch {
    return null;
  }
}
function keep(key, value) {
  try {
    if (value === null) sessionStorage.removeItem(key);
    else sessionStorage.setItem(key, value);
  } catch {
    // A storage that is full or switched off closes the notice for this load alone.
  }
}

// Rule 466: one notice at a time, the one of held actions before the others, which show once it is closed or gone.
function noticeWhy() {
  if (heldCount() && heldNewest !== null && kept(CLOSED_HELD) !== heldNewest) return "held";
  const remoteIs = remoteState();
  if (remoteIs === "none") return statePath != null && kept(CLOSED_NONE) === null ? "none" : null;
  if (remoteIs === "failed") return kept(CLOSED_FAILED) !== pushes.url ? "failed" : null;
  return null;
}

// What a failed push or fetch said: git's words for one that failed as a whole, else the words of each ref refused.
function failedWords(last) {
  const words = last.error || (last.refused || []).map(([ref, why]) => `${ref}: ${why}`).join("; ");
  return words.replace(/\.$/, "");
}

// Rule 485: how many changes written here wait for a push.
function waitWords() {
  const n = pushes.waiting || 0;
  if (!n) return "The next change is pushed as ever.";
  return n === 1 ? "1 change waits here and goes with the next push that reaches it." : `${n} changes wait here and go with the next push that reaches it.`;
}

function drawNotice() {
  const slot = notices();
  if (!slot) return;
  const why = noticeWhy();
  const close = `<button type="button" class="icon-btn ck-notice-x" data-do="notice-close" data-cd="notice-close" aria-label="Close the notice" title="Close the notice in this browser tab. The settings still count it.">${IC.x}</button>`;
  let html = "";
  if (why === "held") {
    const n = heldCount();
    const words = n === 1 ? "<b>1 action you wrote here did not land.</b> The state changed at the remote before it reached it; it waits for you to try it again or drop it." : `<b>${n} actions you wrote here did not land.</b> The state changed at the remote before they reached it; each waits for you to try it again or drop it.`;
    html = `<div class="ck-notice" role="note" data-cd="held-notice" data-n="${n}">${IC.alert}<span>${words}</span><a class="btn xs" href="/held" data-cd="held-show">${n === 1 ? "Show it" : "Show them"}</a>${close}</div>`;
  } else if (why === "none") {
    html = `<div class="ck-notice" role="note" data-cd="remote-notice" data-why="none">${IC.alert}<span><b>Nothing is backed up.</b> The state repository ${stateNameHtml()}at <code>${esc(statePath)}</code> has no remote, so your products, projects, issues and reviews are on this machine alone.</span><button type="button" class="btn xs" data-do="remote-setup" data-cd="remote-setup">Set up a remote</button>${close}</div>`;
  } else if (why === "failed" && pushFailed()) {
    html = `<div class="ck-notice" role="note" data-cd="remote-notice" data-why="failed">${IC.alert}<span>The last push to <code>${esc(pushes.url)}</code> failed at ${time(pushes.last.at, true)}: ${esc(failedWords(pushes.last))}. ${waitWords()}</span>${retryButton("xs")}${close}</div>`;
  } else if (why === "failed") {
    html = `<div class="ck-notice" role="note" data-cd="remote-notice" data-why="failed">${IC.alert}<span>The last fetch from <code>${esc(pushes.url)}</code> failed at ${time(pushes.fetched.at, true)}: ${esc(failedWords(pushes.fetched))}. Changes made on other instances show here once a fetch reaches it.</span>${retryButton("xs")}${close}</div>`;
  }
  if (html === noticeShown) return;
  noticeShown = html;
  slot.innerHTML = html;
}

// Rule 483: the name of the state repository, with the space after it, or nothing before it is read.
const stateNameHtml = () => (stateName == null ? "" : `<b data-cd="state-name">${esc(stateName)}</b> `);

function closeNotice(el) {
  if (el.closest("[data-cd=held-notice]")) {
    keep(CLOSED_HELD, heldNewest);
    drawNotice();
    toast("The notice stays closed in this browser tab until another action is held back. The settings still count them.");
    return;
  }
  const none = el.closest("[data-cd=remote-notice]").dataset.why === "none";
  const pushing = pushFailed();
  if (none) keep(CLOSED_NONE, "1");
  else keep(CLOSED_FAILED, pushes.url);
  drawNotice();
  if (none) toast("The notice stays closed in this browser tab. The settings still count it, and set up a remote.");
  else if (pushing) toast("The notice stays closed in this browser tab while the pushes fail. The settings still count it until a push goes through.");
  else toast("The notice stays closed in this browser tab while the fetches fail. The settings still count it until a fetch goes through.");
}

const retryButton = (size, words = "Try again") => `<button type="button" class="btn ${size}" data-do="remote-retry" data-cd="remote-retry">${words}</button>`;

// Try again fetches and pushes now; the server answers at once, and the notice, the settings and the open dialog's
// lines show the outcome when it ends.
async function tryAgain() {
  let got;
  try {
    got = await pushAgain();
  } catch (err) {
    return failed(err);
  }
  askRemote.drop();
  showRemote(got);
  toast(`Fetching from <code>${esc(got.url)}</code> and pushing to it now.`);
}

// One click handler for the bar: the icons carry their numbers inside them, so a click on a number is a click on
// its icon, but for the count of the Reviews tab, a link of its own. On the Reviews list a plain click on that
// count shows New for you in place, as the list's own state does.
function clicked(e) {
  const b = e.target.closest("[data-cd=new-count], [data-cd=settings], [data-cd=settings-item]");
  if (!b) return;
  const hook = b.dataset.cd;
  if (hook === "new-count") {
    if (!e.button && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey && showNew()) e.preventDefault();
    return;
  }
  if (hook === "settings") return settingsIs ? closeSettings() : openSettings();
  if (b.dataset.item === "keys") {
    closeSettings();
    openShortcuts();
  }
  if (b.dataset.item === "remote") {
    closeSettings();
    openRemote();
  }
}

function openSettings() {
  settingsIs = true;
  const btn = bar().querySelector("[data-cd=settings]");
  btn.setAttribute("aria-expanded", "true");
  const item = (id, inner, to, more = "") => (to ? `<a class="sw-item ck-set-item" href="${to}" data-cd="settings-item" data-item="${id}"${more} role="menuitem">${inner}</a>` : `<button type="button" class="sw-item ck-set-item" data-cd="settings-item" data-item="${id}"${more} role="menuitem">${inner}</button>`);
  const remoteItem = item("remote", remoteRow(), null, ` data-state="${remoteState() || ""}"`);
  btn.insertAdjacentHTML(
    "afterend",
    `<div class="menu ck-settings" data-cd="settings-menu" role="menu">${remoteItem}${item("held", heldRow(), "/held")}${item("problems", `<span class="sw-t">${IC.alert}Problems<span data-f="problems-state">${problemsState()}</span></span><span class="sw-m">What CoDuck could not use as written in the state repository</span>`, "/problems")}${item("keys", `<span class="sw-t">${IC.keyboard}Keyboard shortcuts<kbd class="ck-set-kbd">?</kbd></span><span class="sw-m">The keys of this page, and of the others</span>`)}</div>`,
  );
}

// The count of problems in the settings menu, from the feed; an open menu gets it when the feed answers.
function problemsState() {
  const n = told ? told.problems : null;
  return n == null ? "" : n ? `<span class="ck-set-state warn">${n}</span>` : '<span class="ck-set-state ok">none</span>';
}

function closeSettings() {
  if (!settingsIs) return;
  settingsIs = false;
  const el = bar();
  const m = el.querySelector("[data-cd=settings-menu]");
  if (m) m.remove();
  el.querySelector("[data-cd=settings]").setAttribute("aria-expanded", "false");
}

// The row Remote of the settings: whether there is a remote, where it is, how the last push went and, rules 483 and
// 485, the name of the state repository and how many changes wait while a push or a fetch fails.
function remoteRow() {
  const badge = (cls, words) => `<span class="ck-set-state ${cls}">${esc(words)}</span>`;
  const row = (icon, state, line) => `<span class="sw-t">${icon}Remote${state}</span><span class="sw-m"><span>${line}</span></span>`;
  const to = () => `The state repository ${stateNameHtml()}pushes to <code class="ck-set-url">${esc(pushes.url)}</code>`;
  const waiting = () => (pushes.waiting === 1 ? "1 change waits" : `${pushes.waiting || 0} changes wait`);
  const remoteIs = remoteState();
  if (remoteIs === "none") return row(IC.alert, badge("warn", "not set up"), `Nothing is backed up: the state repository ${stateNameHtml()}is on this machine alone.`);
  if (remoteIs === "failed" && pushFailed()) return row(IC.alert, badge("warn", "failing"), `${to()}; the last push failed; ${waiting()}`);
  if (remoteIs === "failed") return row(IC.alert, badge("warn", "failing"), `${to()}; the last fetch failed, so changes made on other instances do not show here yet`);
  if (remoteIs === "set") return row(IC.check, badge("ok", "set up"), pushes.last ? `${to()} within seconds of every change; the last push went through ${time(pushes.last.at)}` : `${to()} within seconds of every change; the first push is under way`);
  return row(IC.alert, "", "Where the state repository is backed up");
}

// Rule 466: the row Held back, a link to the page of held actions, with their count or none, which stands also
// while nothing is held.
function heldRow() {
  const n = heldCount();
  const state = pushes == null ? "" : n ? `<span class="ck-set-state warn" data-cd="held-count" data-n="${n}">${n}</span>` : '<span class="ck-set-state ok" data-cd="held-count" data-n="0">none</span>';
  return `<span class="sw-t">${IC.clock}Held back${state}</span><span class="sw-m">What you wrote here that did not land, to try again or drop</span>`;
}

// Rule 484: how long a push or a fetch took, and the size of the log of actions.
function secondsWords(s) {
  const r = Math.max(0.1, Math.round((s || 0) * 10) / 10);
  return r === 1 ? "1 second" : `${r} seconds`;
}
function sizeWords(bytes) {
  if (bytes < 1000) return bytes === 1 ? "1 byte" : `${bytes} bytes`;
  return bytes < 1000000 ? `${(bytes / 1000).toFixed(1)} kB` : `${(bytes / 1000000).toFixed(1)} MB`;
}

// Rule 484: the lines of the remote's dialog, how the last push and the last fetch went, what waits, what is held and
// the size of the log, with Fetch and push now while either failed.
function syncLines() {
  const pushed = pushes.last;
  const fetched = pushes.fetched;
  const push = !pushed ? "Not pushed yet" : pushed.ok ? `Pushed ${time(pushed.at)}, in ${secondsWords(pushed.seconds)}` : `The push at ${time(pushed.at, true)} failed: ${esc(failedWords(pushed))}`;
  const fetch = !fetched ? "Not fetched yet" : fetched.ok ? `Fetched ${time(fetched.at)}, in ${secondsWords(fetched.seconds)}; the next fetch comes within 10 seconds while a page is open, and within 2 minutes otherwise` : `The fetch at ${time(fetched.at, true)} could not reach the remote: ${esc(failedWords(fetched))}`;
  const n = pushes.waiting || 0;
  const waits = !n ? "Everything written here is at the remote." : n === 1 ? "1 change written here waits to be pushed." : `${n} changes written here wait to be pushed.`;
  const h = heldCount();
  const heldLine = h ? `<dt>Held back</dt><dd class="warn" data-cd="remote-held">${h === 1 ? "1 action did not land" : `${h} actions did not land`}: <a href="/held" data-cd="remote-held-show">${h === 1 ? "Show it" : "Show them"}</a></dd>` : "";
  const log = pushes.log || { entries: 0, bytes: 0 };
  const retry = pushFailed() || fetchFailed() ? `<div class="sync-retry">${retryButton("sm", "Fetch and push now")}</div>` : "";
  return `<dl class="sync-lines"><dt>Push</dt><dd data-cd="remote-push"${pushed && !pushed.ok ? ' class="warn"' : ""}>${push}</dd><dt>Fetch</dt><dd data-cd="remote-fetch"${fetched && !fetched.ok ? ' class="warn"' : ""}>${fetch}</dd><dt>Waiting</dt><dd data-cd="remote-waiting">${waits}</dd>${heldLine}</dl>${retry}<p class="ck-hint sync-log" data-cd="remote-log">The log of actions holds ${plural(log.entries, "entry", "entries")}, ${sizeWords(log.bytes)}.</p>`;
}

// The open dialog follows the sync by its lines and its first line alone, so that an address typed in its field
// stays.
function drawSync() {
  const lines = document.querySelector("[data-cd=remote-sync]");
  if (lines) {
    const html = remoteNow();
    if (lines.shown !== html) {
      lines.innerHTML = html;
      lines.shown = html;
    }
  }
  const first = document.querySelector("[data-cd=remote-state]");
  if (first) first.innerHTML = stateLine();
}

// The remote's address with Take the remote away, and its lines, from one read of the remote, or nothing while there
// is none, so that the lines of one remote never stand under the address of another.
const remoteNow = () =>
  pushes && pushes.url != null ? `<div class="ck-remote-now"><span>Pushes to <code data-cd="remote-url">${esc(pushes.url)}</code></span><button type="button" class="btn sm" data-do="remote-remove" data-cd="remote-remove">Take the remote away</button></div>${syncLines()}` : "";

// Rule 483: the first line of the remote's dialog.
const stateLine = () => `The state repository ${stateNameHtml().trim()}${stateName == null ? "" : ","} ${statePath == null ? "in the state folder" : `at <code>${esc(statePath)}</code>`}.`;

// The dialog of the remote, from the notice and the settings: it names the state repository, sets the remote, or
// changes it and takes it away, and says how the sync stands, rule 484, with Fetch and push now after a failure.
// Setting it waits for the test push, whose refusal keeps the dialog open with git's words.
function openRemote() {
  const there = pushes && pushes.url != null;
  const now = `<div class="ck-sync" data-cd="remote-sync">${remoteNow()}</div>`;
  dialog({
    id: "remote",
    title: there ? "The remote of the state repository" : "Set up a remote for the state repository",
    ok: there ? "Change the remote" : "Set up the remote",
    hint: there ? "" : "Nothing leaves this machine until you do",
    body: `<p class="ck-remote-state" data-cd="remote-state">${stateLine()}</p>
      ${now}
      <p class="ck-remote-p">A remote is a git repository elsewhere that the server pushes the state repository to, within seconds of every change. It is the backup: until there is one, everything CoDuck keeps there is on this machine alone, and a lost disk loses it.</p>
      <ul class="ck-remote-list">
        <li>The state repository holds your products, projects and issues as Markdown files, and the comments on them.</li>
        <li>It is an ordinary git remote, and git pushes there as your git configuration says: an ssh key or git's credential helper lets it in. CoDuck keeps no password.</li>
        <li>The server pushes within a second of every change and fetches what other instances wrote, every 10 seconds while a page is open. It never forces a push and never deletes anything there. A push or a fetch that fails is said here and under the bar, and the next change is pushed as ever.</li>
        <li>None of it goes to the repository of a product. Keep the remote private: an empty private repository on any git host will do.</li>
      </ul>
      <label class="ck-field"><span>${there ? "Another address" : "Address of the remote"}</span><input class="ck-input" data-cd="field" data-field="remote" placeholder="git@example.test:you/coduck-state.git" autocomplete="off" spellcheck="false"></label>
      <p class="ck-hint">CoDuck first pushes what there is to the address, as a test, and sets the remote only when that went through.</p>
      <p class="ck-hint" data-cd="remote-testing" hidden>Pushing to the address to test it</p>
      <p class="ck-hint warn" data-cd="ck-error" hidden></p>`,
    onOpen(box) {
      listen(box);
    },
    async onOk(box) {
      const value = box.querySelector("[data-field=remote]").value.trim();
      if (!value) return formError(box, "Give the address of a git repository to push to.");
      const testing = box.querySelector("[data-cd=remote-testing]");
      box.querySelector("[data-cd=ck-error]").hidden = true;
      testing.hidden = false;
      let got;
      try {
        got = await setRemote(value);
      } catch (err) {
        testing.hidden = true;
        return formError(box, err.message);
      }
      askRemote.drop();
      showRemote(got);
      toast(`The test push went through: the state repository pushes to <code>${esc(got.url)}</code> from now on.`);
    },
  });
}

// A removal closes its own dialog alone: one that answers after the reader closed it, and opened another, leaves that.
async function takeAway(el) {
  const box = el.closest(".modal");
  let got;
  try {
    got = await dropRemote();
  } catch (err) {
    if (box.isConnected) formError(box, err.message);
    else failed(err);
    return;
  }
  if (box.isConnected) closeDialog();
  askRemote.drop();
  showRemote(got);
  toast("The state repository has no remote now, and nothing of it is pushed anywhere.");
}

// The settings close as the page goes, so that a page the browser brings back shows them closed.
window.addEventListener("pagehide", () => {
  closeSettings();
});

// A click outside the open settings, and outside their button, closes them.
document.addEventListener("click", (e) => {
  if (!e.target.closest) return;
  if (settingsIs && !e.target.closest("[data-cd=settings-menu], [data-cd=settings]")) closeSettings();
});

// The search asks the server for products, projects and issues by the words of their titles and names, and looks
// through the reviews the page holds; arrows move, Enter opens, Escape closes.
const KIND_WORD = { issue: "Issue", project: "Project", review: "Review", product: "Product" };
function wireSearch(input) {
  const ask = newest(search);
  let pop = null;
  let popFor = "";
  const remove = () => {
    if (pop) pop.remove();
    pop = null;
  };
  // A popup closed drops the answer on its way, which would open it again.
  const close = () => {
    ask.drop();
    remove();
  };
  const line = (x, i) => {
    const st = x.kind === "issue" ? pill.issue(x.r.unreadable ? null : x.r.state) : x.kind === "project" ? pill.project(x.r.unreadable ? null : x.r.state) : `<span class="ck-kind">${x.kind === "review" ? IC.review : IC.product}</span>`;
    const id = num(x.name);
    return `<a class="ck-sr${i === 0 ? " on" : ""}" href="${esc(x.to)}" data-cd="search-result" data-kind="${x.kind}" data-name="${esc(x.name)}" aria-selected="${i === 0}"><span class="ck-sr-k">${KIND_WORD[x.kind]}</span>${st}<span class="ck-sr-t">${esc(x.r.title)}</span>${id}</a>`;
  };
  const draw = async () => {
    const q = input.value.trim();
    if (!q) {
      ask.drop();
      return close();
    }
    let found;
    try {
      found = await ask(q);
    } catch (err) {
      found = { issues: [], projects: [], products: [], error: err.message };
    }
    if (!found || input.value.trim() !== q || document.activeElement !== input) return;
    const reviews = (S.listing ? S.listing.reviews : [])
      .filter((r) => !r.refused && matchesWords(`${r.title} ${r.name} ${r.branch}`, q))
      .slice(0, 4)
      .map((r) => ({ kind: "review", name: r.name, r, to: href("review", r.name) }));
    const of = (kind, list) => (list || []).map((r) => ({ kind, name: r.name, r, to: href(kind, r.name) }));
    const all = [...of("issue", found.issues), ...of("project", found.projects), ...reviews, ...of("product", found.products)];
    remove();
    popFor = q;
    pop = document.createElement("div");
    pop.className = "ck-search-pop";
    pop.dataset.cd = "search-pop";
    pop.setAttribute("role", "listbox");
    pop.innerHTML = all.length ? all.map(line).join("") : `<div class="ck-sr-cap" data-cd="search-none">${found.error ? esc(found.error) : "Nothing matches."}</div>`;
    // A press on a result keeps the focus in the field, whose blur would take the result away before the click.
    pop.addEventListener("mousedown", (e) => e.preventDefault());
    input.closest(".ck-searchwrap").appendChild(pop);
  };
  let closing = 0;
  input.addEventListener("input", draw);
  // A field that has the focus again, with words in it, shows their results again, and searches them again when its
  // popup is of other words.
  input.addEventListener("focus", () => {
    clearTimeout(closing);
    const q = input.value.trim();
    if (q && (!pop || popFor !== q)) draw();
  });
  input.addEventListener("blur", () => {
    closing = setTimeout(close, 150);
  });
  input.addEventListener("keydown", (e) => {
    if (!pop) return;
    const all = [...pop.querySelectorAll("[data-cd=search-result]")];
    const at = all.findIndex((a) => a.classList.contains("on"));
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const next = all[Math.max(0, Math.min(all.length - 1, at + (e.key === "ArrowDown" ? 1 : -1)))];
      for (const a of all) {
        a.classList.toggle("on", a === next);
        a.setAttribute("aria-selected", String(a === next));
      }
    } else if (e.key === "Enter" && all[at]) {
      e.preventDefault();
      location.href = all[at].getAttribute("href");
    }
  });
  closeSearch = () => {
    const was = !!pop;
    close();
    return was;
  };
  searchAgain = () => {
    if (pop) draw();
  };
}

// table: {title, rows: [[keys, what]]}, the keys of a page for the dialog; handler(event), for the page that is
// shown, takes a key no field, menu, panel or dialog has, and gives true when it used it.
function registerKeys(id, table, handler) {
  if (table) keyTables.set(id, table);
  if (handler) keyHandlers.set(id, handler);
}

const EVERYWHERE = { title: "On every page", rows: [["?", "these shortcuts"], ["Alt+/ Ctrl+Q", "the commands of the page, found by a part of their name; Option+/ on a Mac, and Alt+/ in Firefox on Linux, which keeps Ctrl+Q"], ["Escape", "close a menu, a panel or a dialog, or end a zoom"]] };
function openShortcuts() {
  const kbd = (k) => k.split(" ").map((x) => `<kbd>${esc(x)}</kbd>`).join(" ");
  const table = (rows) => `<table class="ck-keys-t">${rows.map(([k, w]) => `<tr data-cd="shortcut" data-keys="${esc(k)}"><th>${kbd(k)}</th><td>${esc(w)}</td></tr>`).join("")}</table>`;
  const section = (id, heading, rows) => `<section class="ck-keys-sec" data-cd="shortcut-section" data-page="${esc(id)}">${heading}${table(rows)}</section>`;
  const mine = keyTables.get(page);
  const others = [...keyTables.entries()].filter(([id]) => id !== page);
  const body = `${mine ? section(page, `<h3 class="ck-keys-h">On this page: ${esc(mine.title)}</h3>`, mine.rows) : '<p class="ck-hint">This page has no keys of its own.</p>'}${section("everywhere", `<h3 class="ck-keys-h">${EVERYWHERE.title}</h3>`, EVERYWHERE.rows)}<h3 class="ck-keys-h">On the other pages</h3><div class="ck-keys-grid">${others.map(([id, t]) => section(id, `<h4>${esc(t.title)}</h4>`, t.rows)).join("")}</div>`;
  dialog({ id: "shortcuts", title: "Keyboard shortcuts", ok: false, wide: true, body });
}

const typing = (e) => !!(e.target.closest && e.target.closest("input, textarea, select, [contenteditable]"));
// A checkbox takes no typing: `?` and the keys of a page of products, projects and issues act from it, and Enter
// on it is its own.
const box = (e) => !!(e.target.matches && e.target.matches("input[type=checkbox]"));
const control = (e) => !!(e.target.closest && e.target.closest("a[href], button, [role=link], [role=button], [role=menuitem], [role=tab]"));

// What stands over the page, so that no key of the page or of a review acts under it: "dialog" for a dialog, one of
// the review's or the large diagram, under which ? does nothing either; "panel" for a popover or the settings, over
// which ? still opens the shortcuts; null for nothing.
function overPage() {
  if (dialogOpen() || document.querySelector(".modal-back, [data-cd=diagram-backdrop]")) return "dialog";
  if (menuOpen() || settingsIs) return "panel";
  return null;
}

// Escape and ? are the shell's before any page sees them; a key the shell does not use goes on to the page. An Escape
// while an input method composes is the input method's, which drops what it composes with it.
window.addEventListener(
  "keydown",
  (e) => {
    if (e.isComposing || e.keyCode === 229) return;
    if (e.key === "Escape") {
      let closed = escape() || closeSearch();
      if (!closed && settingsIs) {
        closeSettings();
        bar().querySelector("[data-cd=settings]").focus();
        closed = true;
      }
      if (closed) {
        e.preventDefault();
        e.stopPropagation();
      }
      return;
    }
    if (e.key === "?" && !e.ctrlKey && !e.metaKey && !e.altKey && !(typing(e) && !box(e)) && overPage() !== "dialog") {
      e.preventDefault();
      e.stopPropagation();
      closeSettings();
      openShortcuts();
    }
  },
  true,
);

// On a page of products, projects and issues a key held down acts once, but for moving the cursor, and Enter on a
// focused control is that control's: the page's Enter, as opening the row of the cursor, needs the focus on no
// control. The keys of the reviews list act as they always did.
const MOVES = new Set(["j", "k", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"]);
document.addEventListener("keydown", (e) => {
  const ours = page !== "reviews";
  if (ours && e.repeat && !MOVES.has(e.key)) return;
  const handler = keyHandlers.get(page);
  const field = typing(e) && !(ours && box(e));
  if (!handler || e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || field || overPage() || (ours && e.key === "Enter" && (control(e) || box(e)))) return;
  if (handler(e)) e.preventDefault();
});
