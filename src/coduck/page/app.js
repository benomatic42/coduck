import { CoDuck as R } from "./core.js";
import { NAV_OFFSET, HEAD_ROOM, PANE_OFFSET, POLL_MS, CONVERSATION, S, threadUrl, apiUrl, blobUrl, linkedUrl, fileIndex, fileOf, isMd, cssEsc, docOf, newKey, getJson, markSeen, toast, threadById, draftById, composersOf } from "./state.js";
import { loadListing, pollListing, patchTitle, patchList, renderList, REVIEWS_KEYS, listKey } from "./list.js";
import { TABS, wireReview, syncNoteEditor, saveNote, renderOverview, canChangeBase, renderModal, changeBase, renderChrome, fitTopbar, renderBody, renderReview, scroller, nameOf, rerender, renderFailure, shownOf, reload, queued } from "./review.js";
import { closeDiagram, tabInDiagram, viewOf, fillCard, renderFiles, endFollow, inView, changedFile } from "./files.js";
import { sitting, marked, messageNumbers, submitComposer, openNewComment, syncSubmit, tookUpload } from "./threads.js";
import { keptUpload } from "./comments.js";
import { syncEditor } from "./edits.js";
import { RUN, RUN_DIALOGS, runBlock, listRuns, refreshAllGo, fieldTextKey, followCaret } from "./runs.js";
import { loadRuntimes, choose, addTyped, saveSpec, saveKey } from "./picker.js";
import { ACT } from "./actions.js";
import { route, resolve, nothingHtml } from "./router.js";
import { mountShell, registerKeys, overPage } from "./shell.js";
import { listen, attachFiles, zoom, zoomedNow, zoomedElement } from "./ui.js";
import { command, clicking } from "./commands.js";
import "./issuefinder.js";
import { watch, watchSignal, href } from "./things.js";
import { drawWay } from "./way.js";
import * as Home from "./home.js";
import * as Issues from "./issues.js";
import * as Issue from "./issue.js";
import * as Inbox from "./inbox.js";
import * as Projects from "./projects.js";
import * as Project from "./project.js";
import * as Products from "./products.js";
import * as Problems from "./problems.js";
import * as Held from "./held.js";
import * as Linked from "./linked.js";

export { flash, reveal, navigate, switchTab, gotoFile, gotoThread, copyLink, gotoDraft, taking, takingOn };

function flash(el) {
  el.classList.remove("flash");
  void el.offsetWidth;
  el.classList.add("flash");
}

// Rule 328a: a target stands as far below its file's bar of two or three lines, which sticks at the top of the column,
// as it stands below the reading line under a bar of one line.
function offsetFor(el) {
  const card = el.closest("[data-cd=file]");
  const bar = card && card.querySelector(":scope > .card-head");
  return bar ? Math.max(NAV_OFFSET, bar.getBoundingClientRect().height + NAV_OFFSET - HEAD_ROOM) : NAV_OFFSET;
}

// A target in a split pane is shown by bringing the split to the top of the column and the target near the top of
// its pane; the pane's other side follows by aligned scrolling.
function reveal(el, target) {
  const at = target || el;
  // A target in the zoomed text is shown in it; one outside it ends the zoom.
  const zoomedBox = zoomedElement();
  if (zoomedBox && !zoomedBox.contains(el)) zoom(null);
  const outer = (zoomedBox && zoomedBox.contains(el) && zoomedBox) || el.closest(".col, .ov");
  const pane = el.closest(".split-pane");
  if (pane && outer) {
    outer.scrollTop += pane.closest("[data-cd=file]").getBoundingClientRect().top - outer.getBoundingClientRect().top;
    pane.scrollTop += at.getBoundingClientRect().top - pane.getBoundingClientRect().top - PANE_OFFSET;
    const bottom = pane.getBoundingClientRect().bottom - 2 * PANE_OFFSET;
    if (el.getBoundingClientRect().top > bottom) pane.scrollTop += el.getBoundingClientRect().top - bottom;
  } else if (outer) outer.scrollTop += at.getBoundingClientRect().top - outer.getBoundingClientRect().top - offsetFor(at);
  flash(el);
}

// How far a target sits below the line where reading goes on: near the top of the column, or near the top of the
// split pane holding it while that pane is in view. Every target of a pane scrolled past is above, and every target
// of a pane further down is below, in the order of the pane's text.
function belowReading(el, col) {
  const view = col.getBoundingClientRect();
  const line = view.top + HEAD_ROOM;
  const top = el.getBoundingClientRect().top;
  const pane = el.closest(".split-pane");
  if (!pane) return top - line;
  const box = pane.getBoundingClientRect();
  const inPane = top - box.top + pane.scrollTop;
  if (box.bottom <= line) return -1e9 + inPane;
  if (box.top >= view.bottom) return box.top - line + inPane;
  return top - box.top - PANE_OFFSET;
}

const scrollState = (col, el) => `${col.scrollTop}/${el.closest(".split-pane") ? el.closest(".split-pane").scrollTop : ""}`;

// Rule 317: the line under the top of the files column where ] and [ put a card's top, as a click in the tree does.
const FILE_LINE = 12;
const fileBelow = (el, col) => el.getBoundingClientRect().top - col.getBoundingClientRect().top - FILE_LINE;

const STEPPED = { change: "[data-nav-change]", thread: "[data-nav-thread]", file: "[data-cd=file]" };

// Rule 314: the words of a step are the page's, so that every redraw of the tab row draws them again.
function say(words) {
  S.navWords = words;
  const pos = document.getElementById("navpos");
  if (pos) pos.textContent = words;
}

// Rule 317: each target by its name and how many targets before it share that name, since a redraw replaces every
// element of the column; the names are those by which a redraw keeps the reader's place.
function targetNames(els) {
  const seen = new Map();
  return els.map((el) => {
    const name = nameOf(el);
    const n = seen.get(name) || 0;
    seen.set(name, n + 1);
    return `${name}#${n}`;
  });
}

// Steps on from the target shown last while nothing has scrolled, because that target is still the first one in view.
// Changes and files are in the Files tab; threads are stepped through in the tab shown, the description's on Overview.
// A file, folded or not, is brought up to the line and opened by nothing.
function navigate(kind, dir) {
  endFollow();
  if (kind !== "thread" && S.tab !== "files") switchTab("files");
  const col = scroller();
  if (!col || !document.getElementById("navpos")) return;
  const els = Array.from(col.querySelectorAll(STEPPED[kind])).filter((el) => el.getClientRects().length > 0);
  if (!els.length) {
    say(`No ${kind}s shown`);
    return;
  }
  const names = targetNames(els);
  const shown = S.navLast && S.navLast.kind === kind ? names.indexOf(S.navLast.name) : -1;
  const last = shown >= 0 && S.navLast.at === scrollState(col, els[shown]) ? shown : -1;
  let idx;
  if (last >= 0) idx = last + dir;
  else if (kind === "file") idx = dir > 0 ? els.findIndex((el) => fileBelow(el, col) > 1) : els.findLastIndex((el) => fileBelow(el, col) < -1);
  else if (dir > 0) idx = els.findIndex((el) => belowReading(el, col) + el.getBoundingClientRect().height > 0);
  else idx = els.findLastIndex((el) => belowReading(el, col) < 0);
  if (idx < 0 || idx >= els.length) {
    say(dir > 0 ? `No more ${kind}s below` : `No more ${kind}s above`);
    return;
  }
  if (kind === "file") col.scrollTop += fileBelow(els[idx], col);
  else reveal(els[idx]);
  S.navLast = { kind, name: names[idx], at: scrollState(col, els[idx]) };
  say(`${kind.charAt(0).toUpperCase() + kind.slice(1)} ${idx + 1} of ${els.length}`);
}

// Rules 314 and 316: a tab shows from its top, and the words of a step on the other tab go with it.
function switchTab(tab) {
  if (S.tab === tab) return;
  endFollow();
  S.tab = tab;
  S.menu = null;
  S.navLast = null;
  S.navWords = "";
  renderChrome();
  renderBody();
}

function gotoFile(path) {
  endFollow();
  switchTab("files");
  const i = fileIndex(path);
  if (i < 0) return;
  if (S.fileClosed.has(path)) {
    S.fileClosed.delete(path);
    fillCard(i);
  }
  const card = document.getElementById(`card-${i}`);
  const col = document.getElementById("col");
  col.scrollTop += card.getBoundingClientRect().top - col.getBoundingClientRect().top - 12;
}

function gotoThread(id) {
  const t = threadById(id);
  if (!t || !t.anchor) return;
  S.threadOpen.set(id, true);
  showIn(t.anchor.path, () => document.getElementById(`thread-${id}`));
}

const threadEl = (id) => document.querySelector(`[data-cd=thread][data-thread="${cssEsc(id)}"]`);
function targetEl(to) {
  const box = threadEl(to.thread);
  return box && to.message != null ? box.querySelector(`[data-cd=message][data-number="${to.message}"]`) : box;
}

// Rule 58: what an address names shows where the review draws it, marked until the reader's next click or key.
// Whether the review holds it is read from the review, since what is held need not be drawn, as under an open
// editor; every review holds its conversation.
function openTarget(to) {
  const t = threadById(to.thread);
  if (!t && to.thread !== CONVERSATION) {
    S.missing = `This review holds no thread ${to.thread}.`;
    renderChrome();
    return;
  }
  const held = to.message == null || (to.message >= 1 && to.message <= messageNumbers(t).size);
  if (t) S.threadOpen.set(t.id, true);
  S.modal = null;
  renderModal();
  S.mark = held ? { thread: to.thread, message: to.message } : null;
  showIn(t && t.anchor ? docOf(t.anchor) : null, () => (held ? targetEl(to) : threadEl(to.thread)));
  if (held) return;
  S.missing = `Thread ${to.thread} of this review holds no comment ${to.message}.`;
  renderChrome();
}

function unmark() {
  if (!S.mark && !S.missing) return;
  S.mark = null;
  S.missing = null;
  for (const el of document.querySelectorAll(".addressed")) el.classList.remove("addressed");
  for (const el of document.querySelectorAll("[data-cd=address-missing]")) el.remove();
}

async function copyLink(path) {
  const address = location.origin + path;
  try {
    await navigator.clipboard.writeText(address);
  } catch {
    S.link = address;
    S.modal = "link";
    renderModal();
    const field = document.querySelector("[data-cd=link-field]");
    field.focus();
    field.select();
    return;
  }
  toast("Link copied");
}

function gotoDraft(id) {
  const d = draftById(id);
  if (d && d.anchor) showIn(d.anchor.path, () => document.querySelector(`[data-cd=draft][data-draft="${cssEsc(id)}"]`));
}

// Brings the tab that shows the file, or the description for null, and the element find gives into view.
function showIn(path, find) {
  endFollow();
  if (path == null) {
    if (S.tab !== "overview") switchTab("overview");
    else renderOverview();
  } else {
    if (S.tab !== "files") switchTab("files");
    S.fileClosed.delete(path);
    if (fileIndex(path) >= 0) fillCard(fileIndex(path));
    else renderFiles();
  }
  const el = find();
  if (el) reveal(el);
}

// Headings in comments placed among a document's blocks have ids of their own, which a link to the document skips.
function showHeading(root, anchor) {
  const heading = root && anchor && Array.from(root.querySelectorAll("[id]")).find((el) => el.id === `user-content-${anchor}` && el.closest(".cd-md, .prose") === root);
  if (!heading) return;
  if (heading.closest(".modal")) heading.scrollIntoView({ block: "start" });
  else reveal(heading);
}

// A link to a heading of a changed Markdown file shows the file rendered, since its diff has no headings.
function openPath(path, anchor) {
  const f = fileOf(path);
  if (!f) return openBlob(path, anchor);
  S.modal = null;
  renderModal();
  if (anchor && isMd(f) && viewOf(f) === "diff") {
    S.view.set(path, "rendered");
    if (S.tab === "files") fillCard(fileIndex(path));
  }
  gotoFile(path);
  showHeading(document.querySelector(`#card-${fileIndex(path)} .ren-inner > .cd-md`), anchor);
}

async function openBlob(path, anchor) {
  const blob = { path, data: null, error: null };
  S.blob = blob;
  S.modal = "blob";
  renderModal();
  try {
    blob.data = await getJson(`${apiUrl(S.name)}/blob?path=${encodeURIComponent(path)}`);
  } catch (err) {
    blob.error = err.message;
  }
  if (S.blob !== blob || S.modal !== "blob") return;
  renderModal();
  showHeading(document.querySelector("#overlay .modal-body > .cd-md"), anchor);
}

// Rule 63: a press on a line number and a move over others of its file and side take the lines between for a
// comment. The drag lives outside the page's markup, so a redraw while it is under way keeps it and its range.
let taking = null;
let escaped = false;
let swallow = false;
const EDGE = 40;
const takingOn = (path) => (taking && taking.moved && taking.path === path ? { side: taking.side, startLine: Math.min(taking.start, taking.end), endLine: Math.max(taking.start, taking.end) } : null);
const numberAt = (el) => (el && el.closest ? el.closest("[data-cd=line][data-act=line]") : null);
const cardOf = (path) => document.querySelector(`[data-cd=file][data-path="${cssEsc(path)}"]`);

// A file may be a thousand lines shown whole, so a drag marks the rows as the page would draw them by their
// classes alone: a row of the unified layouts by its line on the range's side, a side by side cell by its own.
function markRows(path, sel) {
  const card = cardOf(path);
  if (!card) return;
  const inside = (n) => !!sel && n != null && Number(n) >= sel.startLine && Number(n) <= sel.endLine;
  for (const tr of card.querySelectorAll("tr.ln:not(.pair)")) tr.classList.toggle("sel", inside(sel && tr.dataset[sel.side]));
  for (const td of card.querySelectorAll("tr.ln.pair td.num")) {
    const on = inside(sel && td.dataset[sel.side]);
    td.classList.toggle("sel", on);
    td.nextElementSibling.classList.toggle("sel", on);
  }
}
const markTaken = (path) => markRows(path, takingOn(path) || marked(S.comp.get(newKey(path))));

// What scrolls the drag's rows: the files column, or the split view's source pane.
function rowsBox(t) {
  const card = cardOf(t.path);
  const pane = t.split ? card && card.querySelector("[data-cd=split-source]") : scroller();
  if (!pane) return null;
  const box = pane.getBoundingClientRect();
  return { pane, top: box.top, bottom: box.bottom };
}

// The number of the drag's side at that height, or the nearest one where that side has none; the rows are in the
// order they show from top to bottom.
function lineAt(t, y) {
  const card = cardOf(t.path);
  const scope = card && (t.split ? card.querySelector("[data-cd=split-source]") : card);
  const cells = scope ? scope.querySelectorAll(`[data-cd=line][data-act=line][data-side="${t.side}"]`) : [];
  let lo = 0;
  let hi = cells.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (cells[mid].getBoundingClientRect().bottom <= y) lo = mid + 1;
    else hi = mid;
  }
  if (!cells.length) return null;
  if (lo === cells.length) return cells[lo - 1];
  if (lo === 0 || cells[lo].getBoundingClientRect().top <= y) return cells[lo];
  return y - cells[lo - 1].getBoundingClientRect().bottom < cells[lo].getBoundingClientRect().top - y ? cells[lo - 1] : cells[lo];
}

// Once a drag is under way only the pointer's height counts, kept inside what scrolls the rows, so that a hand that
// drifts off the narrow column of numbers loses nothing, and rows under a file's sticky head are still found.
function takeAt(y) {
  const t = taking;
  const box = rowsBox(t);
  const cell = box && lineAt(t, Math.min(Math.max(y, box.top + 1), box.bottom - 1));
  if (!cell) return;
  const n = Number(cell.dataset.line);
  if (n === t.end) return;
  t.end = n;
  t.moved = true;
  markTaken(t.path);
}

// Near the top or bottom of what scrolls the rows, or past it, they scroll faster the closer the pointer is to its
// edge, and the range follows.
function scrollNearEdge() {
  const t = taking;
  if (!t || t.raf) return;
  const step = () => {
    t.raf = 0;
    const box = taking === t && rowsBox(t);
    if (!box) return;
    const by = t.y < box.top + EDGE ? Math.max(t.y - box.top - EDGE, -EDGE) : t.y > box.bottom - EDGE ? Math.min(t.y - box.bottom + EDGE, EDGE) : 0;
    const before = box.pane.scrollTop;
    if (by) box.pane.scrollTop += Math.sign(by) * Math.max(1, Math.round(Math.abs(by) / 2));
    if (box.pane.scrollTop === before) return;
    takeAt(t.y);
    t.raf = requestAnimationFrame(step);
  };
  t.raf = requestAnimationFrame(step);
}

// The click that ends a drag, or a press given up with Escape or by the window losing focus, starts no comment of
// its own; a click comes in the same task as the release that makes it.
function swallowClick() {
  swallow = true;
  setTimeout(() => {
    swallow = false;
  });
}

// A read waiting on the drag goes on only after the click of its press has been handled: a press without a move is
// that click, which a read redrawing the rows first would lose.
function endTaking(cancelled) {
  const t = taking;
  taking = null;
  cancelAnimationFrame(t.raf);
  setTimeout(t.done);
  if (cancelled) {
    if (t.moved) markTaken(t.path);
    return;
  }
  if (!t.moved) return;
  swallowClick();
  openNewComment(t.path, { path: t.path, side: t.side, startLine: Math.min(t.start, t.end), endLine: Math.max(t.start, t.end), commit: t.side === "old" ? S.rv.mergeBase : S.rv.head });
}

document.addEventListener("mousedown", (e) => {
  if (taking) endTaking(true);
  escaped = false;
  const cell = !e.button && !e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey ? numberAt(e.target) : null;
  if (!cell) return;
  // A press that starts no text selection also keeps the focus where it is.
  e.preventDefault();
  let done;
  const ended = new Promise((resolve) => {
    done = resolve;
  });
  const n = Number(cell.dataset.line);
  taking = { path: cell.closest("[data-cd=file]").dataset.path, side: cell.dataset.side, split: !!cell.closest("[data-cd=split-source]"), start: n, end: n, moved: false, y: e.clientY, raf: 0, ended, done };
});
document.addEventListener("mousemove", (e) => {
  if (!taking) return;
  if (!(e.buttons & 1)) {
    endTaking(true);
    return;
  }
  taking.y = e.clientY;
  takeAt(e.clientY);
  scrollNearEdge();
});
document.addEventListener("mouseup", (e) => {
  if (e.button) return;
  if (taking) endTaking(false);
  else if (escaped) {
    escaped = false;
    swallowClick();
  }
});
window.addEventListener("blur", () => {
  if (!taking) return;
  endTaking(true);
  escaped = true;
});
window.addEventListener(
  "click",
  (e) => {
    if (!swallow) return;
    swallow = false;
    e.preventDefault();
    e.stopPropagation();
  },
  true,
);

document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-act]");
  const act = el ? el.dataset.act : null;
  if (S.menu && act !== "toggle-commits" && !e.target.closest(".menu")) {
    S.menu = null;
    renderChrome();
  }
  if (act && ACT[act]) {
    ACT[act](el, e);
    return;
  }
  const row = e.target.closest("[data-cd=row]");
  const plain = !e.button && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey && !String(window.getSelection());
  if (row && plain && !e.target.closest("a, button, input, select")) location.href = row.dataset.href;
});

document.addEventListener("change", (e) => {
  if (e.target.matches("[data-cd=run-choice]")) choose(JSON.parse(e.target.dataset.on), e.target.checked);
});

// The text field written in last, which a dialog of running gives the focus back to, as a click on Run takes it away.
document.addEventListener("focusin", (e) => {
  if (e.target.matches && e.target.matches("textarea, input[type=text]") && !RUN_DIALOGS.includes(S.modal)) RUN.lastField = e.target;
});

document.addEventListener("visibilitychange", () => {
  if (document.hidden) S.hides += 1;
  else if (S.name) poll();
  else patchList();
});
window.addEventListener("pageshow", () => patchList());
window.addEventListener("storage", (e) => {
  if (e.key && !e.key.startsWith("coduck.seen.")) return;
  if (document.hidden) patchTitle();
  else patchList();
});

R.linkFiles(
  (path, anchor, review) => blobUrl(path, review) + (anchor ? `#${anchor}` : ""),
  (path, anchor) => {
    const m = path.match(/^(issues|projects|products)\/([^/]+)\.md$/);
    return m ? href({ issues: "issue", projects: "project", products: "product" }[m[1]], m[2]) + (anchor ? `#user-content-${anchor}` : "") : null;
  },
);
R.keepRunChoices((key, what) => (S.runChoices.get(key) || {})[what] || null);

// The capture runs before the click or key that may mark something new.
window.addEventListener("click", unmark, true);
window.addEventListener("keydown", unmark, true);

document.addEventListener("click", (e) => {
  const a = e.target.closest("a[data-thread-link]");
  if (!a || !S.rv || e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  const to = R.threadAddress(a.getAttribute("href"));
  // The entry left keeps its view, which Back brings back.
  history.replaceState(viewNow(), "");
  history.pushState(null, "", threadUrl(to.thread, to.message));
  openTarget(to);
});

window.addEventListener("popstate", (e) => {
  if (S.diagram) closeDiagram();
  if (!S.rv) return;
  unmark();
  const to = R.threadAddress(location.href);
  if (e.state && e.state.tab) showView(e.state);
  else if (to) openTarget(to);
});

// An entry that holds a view holds the one the page is left with, for a load that comes back to it.
window.addEventListener("pagehide", () => {
  if (S.shown && history.state && history.state.tab) history.replaceState(viewNow(), "");
});

// Rule 156: a plain click on a link to a file on github.com opens CoDuck's view of it in a new tab, opened within the
// click so that no popup blocker stops it; rule 162: inside that view, in the same tab. A click with a modifier, the
// middle button and Copy link keep the address on github.com.
document.addEventListener("click", (e) => {
  const a = e.target.closest && e.target.closest("a[data-cd=gh-link]");
  if (!a || e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  const to = linkedUrl(a.getAttribute("href"));
  if (a.closest("[data-cd=linked]")) location.assign(to);
  else window.open(to, "_blank", "noopener");
});

document.addEventListener("click", (e) => {
  const a = e.target.closest("a[data-path], a[data-anchor]");
  // On the list a link of a row's note opens its own review, so the browser follows it.
  if (!a || !S.rv || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  if (a.dataset.path == null) showHeading(a.closest(".cd-md, .prose"), a.dataset.anchor);
  else openPath(a.dataset.path, a.dataset.anchor);
});

document.addEventListener("input", (e) => {
  const hook = e.target.dataset ? e.target.dataset.cd : null;
  if (hook === "note-text" && S.noteEdit) {
    S.noteEdit.text = e.target.value;
    syncNoteEditor();
    return;
  }
  if (hook === "run-version" && RUN.pick) {
    RUN.pick.typed = e.target.value;
    return;
  }
  if (hook === "key-input" && RUN.keyAsk) {
    RUN.keyAsk.typed = e.target.value;
    return;
  }
  const field = { "spec-name": "name", "spec-python": "python", "spec-requirements": "requirements" }[hook];
  if (field && RUN.spec) {
    RUN.spec[field] = e.target.value;
    return;
  }
  if (e.target.matches && e.target.matches("[data-cd=base-input]")) {
    S.baseText = e.target.value;
    const go = document.querySelector("[data-cd=base-confirm]");
    if (go) go.disabled = !canChangeBase();
    return;
  }
  const ta = e.target.closest && e.target.closest("textarea[data-key]");
  const c = ta && S.comp.get(ta.dataset.key);
  if (!c) return;
  c.text = ta.value;
  if (c.kind === "file" || c.kind === "desc") syncEditor(ta, c);
  else syncSubmit(ta, c);
});

// Rules 298 and 299, on every page: a box of a text of the state repository attaches the files a drop carries, and
// those of a paste that carries no text, so that cells copied with a picture of themselves paste as their text. Any
// other paste or drop is the browser's.
const attachBox = (e) => e.target.closest && e.target.closest("textarea[data-attach]");
document.addEventListener("paste", (e) => {
  const field = attachBox(e);
  const data = e.clipboardData;
  if (!field || !data || !data.files.length || data.getData("text/plain")) return;
  e.preventDefault();
  attachFiles(field, Array.from(data.files));
});
document.addEventListener("dragover", (e) => {
  if (!attachBox(e) || !e.dataTransfer || !e.dataTransfer.types.includes("Files")) return;
  e.preventDefault();
  e.dataTransfer.dropEffect = "copy";
});
document.addEventListener("drop", (e) => {
  const field = attachBox(e);
  if (!field || !e.dataTransfer || !e.dataTransfer.files.length) return;
  e.preventDefault();
  attachFiles(field, Array.from(e.dataTransfer.files));
});
// Rule 303: an upload whose box shows no field takes its answer into the kept text of the composer that holds it.
document.addEventListener("coduck-attach", (e) => {
  if (tookUpload(e.detail.text, e.detail.put) || keptUpload(e.detail.text, e.detail.put)) e.preventDefault();
});

document.addEventListener("keydown", (e) => {
  if (taking && e.key === "Escape") {
    e.preventDefault();
    endTaking(true);
    escaped = true;
    return;
  }
  if (S.diagram) {
    if (e.key === "Escape") closeDiagram();
    if (e.key === "Tab") {
      e.preventDefault();
      tabInDiagram(S.diagram, e.shiftKey);
    }
    return;
  }
  if (e.key === "Escape") {
    if (S.modal) ACT["modal-close"]();
    else if (S.menu) {
      S.menu = null;
      renderChrome();
    }
    return;
  }
  if (!S.rv) return;
  const typing = e.target.closest && e.target.closest("textarea, input, select, [contenteditable]");
  if (typing && e.key === "Enter" && e.target.matches("[data-cd=base-input]")) {
    e.preventDefault();
    changeBase();
    return;
  }
  if (typing && (e.ctrlKey || e.metaKey) && e.key === "Enter" && e.target.matches("[data-cd=note-text]")) {
    e.preventDefault();
    saveNote();
    return;
  }
  if (typing && e.key === "Enter" && e.target.dataset.cd in ENTER) {
    e.preventDefault();
    ENTER[e.target.dataset.cd](e.target);
    return;
  }
  // Rule 78: Shift Enter runs the block the caret is in, and anywhere else makes the line break it always made.
  if (typing && e.key === "Enter" && e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey && e.target.matches("textarea")) {
    const key = fieldTextKey(e.target);
    const index = key ? R.runBlockAt(e.target.value, e.target.selectionStart) : null;
    if (index != null) {
      e.preventDefault();
      runBlock(key, index);
      return;
    }
  }
  if (typing) {
    const ta = e.target.closest("textarea[data-key]");
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && ta && ta.dataset.key !== "summary") {
      e.preventDefault();
      submitComposer(ta.dataset.key);
    }
    return;
  }
  if (e.ctrlKey || e.metaKey || e.altKey || S.modal || overPage()) return;
  // Rule 318: a held key repeats, but v and z, which act once for each press.
  if ((e.key === "v" || e.key === "z") && e.repeat) {
    e.preventDefault();
    return;
  }
  if (reviewKeyed(e.key)) e.preventDefault();
});

// What a key of a review does, which the palette's commands run too; it answers whether the key was the review's.
const TAB_KEYS = { o: "overview", f: "files" };
const STEP_KEYS = { n: ["change", 1], p: ["change", -1], j: ["thread", 1], k: ["thread", -1], "]": ["file", 1], "[": ["file", -1] };
function reviewKeyed(k) {
  if (k === "v") {
    if (ACT["mark-in-view"]) ACT["mark-in-view"]();
    return true;
  }
  if (k === "z") {
    if (S.tab === "overview") zoom("desc");
    return true;
  }
  // Under a zoomed text the review's other keys rest, as under a dialog.
  if (zoomedNow()) return false;
  if (TAB_KEYS[k]) {
    switchTab(TAB_KEYS[k]);
    return true;
  }
  const m = STEP_KEYS[k];
  if (!m) return false;
  navigate(m[0], m[1]);
  return true;
}

// Rule 80: the strip under a composer's text names the block its caret is in, wherever keys, the pointer or the page
// put the caret. Most browsers fire a text control's selection changes at the control; one that fires them at the
// document leaves the focused control to say where the caret went.
document.addEventListener("selectionchange", (e) => {
  const at = e.target.matches ? e.target : document.activeElement;
  if (at && at.matches("textarea[data-key]")) followCaret(at);
});

// What Enter does in a field of a dialog of runs.
const ENTER = {
  "run-version": () => addTyped(),
  "key-input": () => saveKey(),
  "spec-name": () => saveSpec(false, false),
  "spec-python": () => saveSpec(false, false),
};

window.addEventListener("resize", fitTopbar);

// The poll is the one place the pair is written: only a tab that stayed visible while it learned that it shows what
// is current may write, so that an older tab never writes an older pair over a newer one. Rule 487: it runs every
// POLL_MS while the tab is shown, with the runs of others, for a branch moved in a clone, which moves no signal, and
// whenever the watch's signal moved, also while the tab is hidden. One read of the version runs at a time, and a move
// of the signal heard while one runs reads once more right after it, since that one may be older than the move.
let versionAsked = false;
let versionAgain = false;
async function poll(runs = true) {
  if (S.busy || (runs && document.hidden)) {
    if (!runs) heardSignal();
    return;
  }
  if (!S.shown) {
    if (S.failed) recover();
    return;
  }
  if (versionAsked) {
    if (!runs) versionAgain = true;
    return;
  }
  versionAsked = true;
  const hides = S.hides;
  if (runs) listRuns();
  try {
    const now = await getJson(`${apiUrl(S.name)}/version`);
    if (S.busy) {
      if (!runs) heardSignal();
      return;
    }
    if (S.stale || shownOf(now, now.drafts) !== S.seen || now.remote !== S.seenRemote) {
      await queued(async () => {
        const shownBefore = shownState();
        await reload();
        if (shownState() !== shownBefore) rerender();
      });
    }
    if (!document.hidden && S.hides === hides && !S.stale) markSeen();
  } catch {
    // The next poll tries again; a server that is down for a moment loses the page nothing.
  } finally {
    versionAsked = false;
    if (versionAgain) {
      versionAgain = false;
      heardSignal();
    }
  }
}

// A move of the signal heard while a write or a reload runs is read once they ended, since what they read may be
// older than the move.
let signalWaits = false;
function heardSignal() {
  if (!S.busy) {
    poll(false);
    return;
  }
  if (signalWaits) return;
  signalWaits = true;
  queued(() => {}).finally(() => {
    signalWaits = false;
    heardSignal();
  });
}

const shownState = () => JSON.stringify([S.seen, S.seenRemote, S.files.map((f) => f.error || null), composersOf("comment", () => true).map((c) => !!sitting(c))]);

async function recover() {
  try {
    await queued(reload);
  } catch {
    return;
  }
  if (!S.failed) return;
  S.failed = false;
  firstRender();
}

function viewNow() {
  const scroll = scroller();
  return { tab: S.tab, top: scroll ? scroll.scrollTop : 0 };
}

// An entry of the history may name a tab that an earlier version of the page had.
function showView(view) {
  switchTab(TABS.includes(view.tab) ? view.tab : "overview");
  const scroll = scroller();
  if (scroll) scroll.scrollTop = view.top;
}

// A load that comes back to an entry of the history shows the view the entry holds.
function firstRender() {
  renderReview();
  if (history.state && history.state.tab) showView(history.state);
  else {
    if (S.address) openPath(...S.address);
    if (S.target) openTarget(S.target);
  }
  poll();
  loadRuntimes().then(refreshAllGo);
}

// In the order the shortcuts dialog lists the keys of the other pages.
const VIEWS = { home: Home, projects: Projects, project: Project, issues: Issues, issue: Issue, inbox: Inbox, products: Products, problems: Problems, held: Held, linked: Linked };
const REVIEW_KEYS = {
  title: "A review",
  rows: [
    ["o f", "Overview or Files changed"],
    ["n p", "the next or the previous change"],
    ["j k", "the next or the previous thread"],
    ["] [", "the next or the previous file"],
    ["v", "mark the file in view viewed, or unmark it"],
    ["z", "zoom the description, or go back"],
  ],
};
const TITLES = { home: "Home", issues: "Issues", issue: "Issue", inbox: "Inbox", projects: "Projects", project: "Project", products: "Products", product: "Product", problems: "Problems", held: "Held back", linked: "A linked file" };

// The address picks the one view this load shows, under the app bar of every page.
async function start() {
  const at = route();
  registerKeys("reviews", REVIEWS_KEYS, listKey);
  if (at.view === "review") registerKeys("review", REVIEW_KEYS);
  for (const [id, view] of Object.entries(VIEWS)) if (view.keys && id !== at.view) registerKeys(id, view.keys);
  mountShell(at.nav, at.page);
  if (at.view === "reviews") startList();
  else if (at.view === "review") startReview(at);
  else startView(at);
}

async function startView(at) {
  const app = document.getElementById("app");
  app.innerHTML = `<main class="ck-main" id="ck-main" data-view="${at.view}"></main>`;
  const root = app.firstElementChild;
  listen(root);
  followListing();
  loadListing().catch(() => {});
  document.title = `${TITLES[at.page] || "Nothing here"}: CoDuck`;
  if (at.view === "nothing") {
    root.innerHTML = nothingHtml();
    return;
  }
  const view = VIEWS[at.view];
  const params = { ...at.params };
  if (at.kind) {
    params.name = await resolve(at.kind, params.name, root, at.tail);
    if (!params.name) return;
  }
  if (at.view === "issue") drawWay("issue", params.name);
  registerKeys(at.page, view.keys, view.key);
  view.mount(root, params);
  watch((change) => view.refresh(change));
}

function startList() {
  renderList();
  followListing();
}

// The commands of a review in the palette: its keys, each run as the key runs it, and the controls of the review
// that a command presses while the page shows them.
function reviewCommands() {
  const one = (id, title, words, keys, o) => command({ id: `review-${id}`, where: "A review", title, words, keys, ...o });
  const key = (id, title, words, k, when, field = false) => one(id, title, words, k, { field, when: () => !!S.rv && when(), run: () => reviewKeyed(k) });
  const read = () => !zoomedNow();
  key("overview", "Overview", "tab description conversation", "o", () => read() && S.tab !== "overview");
  key("files", "Files changed", "tab diff code", "f", () => read() && S.tab !== "files");
  key("next-change", "Next change", "diff hunk", "n", read);
  key("previous-change", "Previous change", "diff hunk", "p", read);
  key("next-thread", "Next thread", "comment conversation", "j", read);
  key("previous-thread", "Previous thread", "comment conversation", "k", read);
  key("next-file", "Next file", "", "]", read);
  key("previous-file", "Previous file", "", "[", read);
  key("viewed", "Mark the file in view viewed, or unmark it", "seen", "v", () => {
    const path = S.tab === "files" ? inView() : null;
    return path != null && changedFile(path);
  });
  key("zoom", "Zoom the description, or go back", "full window wide", "z", () => S.tab === "overview", true);
  one("star", "Star the review, or unstar it", "favorite", "", clicking("#chrome [data-cd=star]"));
  one("post-all", "Post all", "drafts submit verdict approve", "", clicking("[data-cd=post-all]"));
  one("edit-description", "Edit the description", "text", "", clicking("[data-cd=edit-description]"));
  one("note", "Add a note", "fact", "", clicking("[data-cd=note-add]"));
  one("record-head", "Record this head", "branch commit", "", clicking("[data-cd=record-head]"));
  one("done", "Done", "finish close merge", "", clicking("[data-cd=done]"));
}

// Rule 487: the listing's version is read every POLL_MS while the tab is shown, for a branch moved in a clone, which
// moves no signal, and whenever the watch's signal moved.
function followListing() {
  setInterval(() => {
    if (!document.hidden) pollListing();
  }, POLL_MS);
  watchSignal(pollListing);
}

// Rule 116: an id or the words alone name the review in the address, which the page then names in full.
async function startReview(at) {
  const app = document.getElementById("app");
  // The count of the Reviews tab reads the listing whatever the address names, a review of no such name too.
  followListing();
  loadListing().catch(() => {});
  const name = await resolve("review", at.params.name, app, at.tail);
  if (!name) return;
  S.name = name;
  drawWay("review", name);
  S.address = at.params.blob ? [at.params.blob, R.decoded(location.hash.slice(1))] : null;
  S.target = at.params.thread ? { name, ...at.params.thread } : null;
  R.showReview({ name });
  listen(app);
  wireReview();
  reviewCommands();
  setInterval(poll, POLL_MS);
  watchSignal(heardSignal);
  try {
    await reload();
    firstRender();
  } catch (err) {
    renderFailure(err);
  }
}

start();
