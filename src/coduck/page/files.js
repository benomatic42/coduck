import { CoDuck as R } from "./core.js";
import { esc, MINUS, HEAD_ROOM, BADGE_ROOM, HOVER_BAND, STATUS, S, I, plural, baseName, dirName, short, apiUrl, fileIndex, isMd, isWhole, cssEsc, newKey, lineWords, getJson, finished, threadById, draftById, composersOf, toggle } from "./state.js";
import { missingSpanHtml, topHtml, scroller, panePoints, keepPanes, cloneMissing, queued, reload, rerender } from "./review.js";
import { itemsFor, wholeHtml, marked, itemHtml, looseHtml, threadHtml, draftThreadHtml } from "./threads.js";
import { editCount, editOf, editsHtml } from "./edits.js";
import { reveal, takingOn, gotoFile } from "./app.js";
import { keepScrolls } from "./ui.js";

export { blobHtml, renderMermaid, openDiagram, closeDiagram, fitDiagram, tabInDiagram, mountMarkdown, viewOf, release, fillCard, placeWhole, treeOffered, renderTree, refreshTree, foldDir, setWholeTree, openFromTree, blobModalHtml, renderFiles, showFromBadge, setFile, changedFile, isViewed, keepMark, ownFold, inView, showInView, followMark, endFollow };

// Rule 65: a thread, a draft and a comment being written have as many lines around them shown as git's diff gives
// a change. Rule 66: a fold opens this many lines at a time.
const CONTEXT = 3;
const STEP = 20;

// Rule 88: a file of the head that the review does not change has a card too, with no status.
const changed = (f) => f.status != null;
const UNCHANGED = `<span class="st st-none" data-cd="unchanged" title="Not changed on the branch">${I.file}</span>`;

// Rule 65: the unchanged lines between changes fold, but for the lines the reader opened and those near what sits
// on the file, wherever it sits. Each part left folded is one row, and the last one before a change carries that
// change's heading, so that the heading stays above the change while lines open under it. A file can have more
// rows than a call takes arguments, so rows are appended one at a time.
function rowsFor(file, extent, items) {
  const full = R.fileRows(file, "full");
  if (extent === "full") return full;
  const gaps = [];
  let cur = [];
  let next = 0;
  for (const r of full) {
    if (r.hunk == null) cur.push(r);
    else if (r.hunk >= next) {
      gaps[r.hunk] = cur;
      cur = [];
      next = r.hunk + 1;
    }
  }
  const last = file.hunks.length;
  gaps[last] = cur;
  const opened = S.expanded.get(file.path) || [];
  const at = items.filter((it) => it.at).map((it) => it.at);
  const line = (a, r) => (a.side === "old" ? r.oldNo : r.newNo);
  const shown = (r) => opened.some(([a, b]) => r.oldNo >= a && r.oldNo <= b) || at.some((a) => line(a, r) >= a.startLine - CONTEXT && line(a, r) <= a.endLine + CONTEXT);
  const stretch = (g) => {
    const gap = gaps[g] || [];
    const on = gap.map(shown);
    const out = [];
    for (let i = 0; i < gap.length; ) {
      let j = i + 1;
      while (j < gap.length && on[j] === on[i]) j += 1;
      if (on[i]) for (let k = i; k < j; k += 1) out.push(gap[k]);
      else out.push({ type: "hunk", hunk: null, oldFrom: gap[i].oldNo, oldTo: gap[j - 1].oldNo, newFrom: gap[i].newNo, newTo: gap[j - 1].newNo, first: g === 0 && i === 0, last: g === last && j === gap.length, hidden: j - i, oldNo: null, newNo: null, text: "" });
      i = j;
    }
    return out;
  };
  const out = [];
  for (const r of R.fileRows(file, "hunks")) {
    if (r.type !== "hunk") {
      out.push(r);
      continue;
    }
    const before = stretch(r.hunk);
    const fold = before.findLast((x) => x.type === "hunk");
    if (fold) fold.hunk = r.hunk;
    for (const x of before) out.push(x);
    if (!before.length) out.push(r);
  }
  for (const x of stretch(last)) out.push(x);
  return out;
}

function hunkHtml(file, r, cols) {
  const h = r.hunk == null ? null : file.hunks[r.hunk];
  const heading = h ? `<span class="hrange">@@ -${h.oldStart},${h.oldLines} +${h.newStart},${h.newLines} @@</span><span class="hctx">${esc(h.header || "")}</span>` : "";
  return `<tr class="hunk"><td class="code" colspan="${cols}">${r.hidden ? foldHtml(file, r) : ""}${heading}</td></tr>`;
}

// Rule 66: a fold opens a step next to the rows under it, a step next to those over it, or whole; one at the top
// of the file has nothing over it, one at its end nothing under it, and one no longer than a step opens only whole.
function foldHtml(file, r) {
  const open = (hook, from, to, icon, label) => `<button type="button" class="link hmore" data-act="expand" data-cd="${hook}" data-path="${esc(file.path)}" data-from="${from}" data-to="${to}">${icon}${label}</button>`;
  const steps = r.hidden > STEP;
  const down = steps && !r.first ? open("fold-down", r.oldFrom, r.oldFrom + STEP - 1, I.foldDown, `Show lines ${r.newFrom} to ${r.newFrom + STEP - 1}`) : "";
  const up = steps && !r.last ? open("fold-up", r.oldTo - STEP + 1, r.oldTo, I.foldUp, `Show lines ${r.newTo - STEP + 1} to ${r.newTo}`) : "";
  const all = open("fold-all", r.oldFrom, r.oldTo, I.unfold, `Show all ${plural(r.hidden, "line")}`);
  return `<span class="fold" data-cd="fold" data-hidden="${r.hidden}" data-from="${r.oldFrom}" data-to="${r.oldTo}">${down}${all}${up}</span>`;
}

// A thread on the old side sits on removed lines, so only their numbers start one; and only on an open review.
function numCell(side, row, cls, named) {
  const n = side === "old" ? row.oldNo : row.newNo;
  if (n == null) return `<td class="num${cls}"></td>`;
  const act = finished() ? "" : ' data-act="line"';
  const hook = side === "new" || row.type === "del" ? ` data-cd="line"${act} data-side="${side}" data-line="${n}"` : "";
  const plus = hook && act ? `<button type="button" class="ln-plus" data-cd="line-plus" tabindex="-1" title="Comment on this line; drag over other lines, or shift click one, to take the lines between too">+</button>` : "";
  return `<td class="num${cls}"${hook}${named ? ` data-${side}="${n}"` : ""}>${n}${plus}</td>`;
}
function marker(row) {
  return row.type === "add" ? "+" : row.type === "del" ? "-" : "";
}
function selected(sel, side, n) {
  return !!sel && sel.side === side && n != null && n >= sel.startLine && n <= sel.endLine;
}

// A row names its lines, and a side by side cell its own, so that a drag marks them without drawing the file anew;
// the split's source shows one number, the old one on a removed line.
function uniRow(file, r, start, sel, compact) {
  const on = selected(sel, "old", r.oldNo) || selected(sel, "new", r.newNo);
  const nums = compact ? numCell(r.type === "del" ? "old" : "new", r, "") : numCell("old", r, "") + numCell("new", r, "");
  const line = `${r.oldNo != null ? ` data-old="${r.oldNo}"` : ""}${r.type !== "del" && r.newNo != null ? ` data-new="${r.newNo}"` : ""}`;
  return `<tr class="ln ${r.type}${on ? " sel" : ""}"${line}${start ? " data-nav-change" : ""}>${nums}<td class="code"><span class="mk">${marker(r)}</span>${R.rowHtml(file, r) || " "}</td></tr>`;
}

function sbsRow(file, p, start, sel) {
  const cell = (row, side) => {
    if (!row) return '<td class="num empty"></td><td class="code empty"></td>';
    const on = selected(sel, side, side === "old" ? row.oldNo : row.newNo) ? " sel" : "";
    return `${numCell(side, row, ` ${row.type}${on}`, true)}<td class="code ${row.type}${on}"><span class="mk">${marker(row)}</span>${R.rowHtml(file, row, side) || " "}</td>`;
  };
  return `<tr class="ln pair"${start ? " data-nav-change" : ""}>${cell(p.left, "old")}${cell(p.right, "new")}</tr>`;
}

function diffHtml(file, rows, layout, items) {
  const sbs = layout === "sbs";
  const compact = layout === "compact";
  const cols = sbs ? 4 : compact ? 2 : 3;
  const sel = takingOn(file.path) || marked(S.comp.get(newKey(file.path)));
  const out = [];
  const placed = new Set();
  const emit = (cands) => {
    for (const it of items) {
      if (!it.at || placed.has(it) || !cands.some((r) => r && R.rowMatchesAnchor(r, it.at))) continue;
      placed.add(it);
      out.push(`<tr class="item"><td colspan="${cols}">${itemHtml(it)}</td></tr>`);
    }
  };
  let prev = null;
  for (const r of sbs ? R.sideBySide(rows) : rows) {
    if (r.type === "hunk") {
      out.push(hunkHtml(file, sbs ? r.left : r, cols));
      prev = null;
      continue;
    }
    const start = r.change != null && r.change !== prev;
    out.push(sbs ? sbsRow(file, r, start, sel) : uniRow(file, r, start, sel, compact));
    prev = r.change;
    emit(sbs ? [r.left, r.right] : [r]);
  }
  const colg = sbs ? '<col class="c-num"><col><col class="c-num"><col>' : compact ? '<col class="c-num"><col>' : '<col class="c-num"><col class="c-num"><col>';
  const outdated = items.filter((it) => !it.at);
  const unseen = items.filter((it) => it.at && !placed.has(it));
  return `${looseHtml(outdated, "On lines that have changed since", "changed-since")}${looseHtml(unseen, "On lines this view does not show", "not-shown")}<table class="diff ${layout}"><colgroup>${colg}</colgroup><tbody>${out.join("")}</tbody></table>`;
}

// Mermaid is most of the page's script weight, so it is fetched only for a page that shows a diagram.
let mermaidScript = null;
// What Mermaid drew of each source in a block of each width, which a redraw puts back at once: Mermaid draws only
// after a promise, once the reader's place has been put back, and a Gantt chart takes the width of its block.
const drawings = new Map();
const KEPT = 50;
// Mermaid hangs the handlers of a diagram's click lines on what it draws, and a copy carries none.
const BINDS = /^\s*click\s/m;
let copies = 0;
function renderMermaid(root) {
  if (!root.querySelector("pre.mermaid")) return Promise.resolve();
  // Every width is read before any copy goes in, so that the copies cost one layout and not one each.
  const undrawn = Array.from(root.querySelectorAll("pre.mermaid:not([data-processed])"), (pre) => [pre, BINDS.test(pre.textContent) ? null : `${pre.clientWidth} ${pre.textContent}`]);
  const fresh = [];
  for (const [pre, key] of undrawn) {
    const drawn = key && drawings.get(key);
    if (!drawn) {
      fresh.push([pre, key]);
      continue;
    }
    copies += 1;
    pre.replaceChildren(R.renamedCopy(drawn, `cd-kept-${copies}-`));
    pre.dataset.processed = "true";
  }
  if (!mermaidScript) {
    mermaidScript = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "/static/vendor/mermaid.min.js";
      script.onload = resolve;
      script.onerror = () => reject(new Error("mermaid did not load"));
      document.head.appendChild(script);
    });
  }
  return mermaidScript
    .then(() => R.renderMermaid(root, false))
    .then(() => {
      // Mermaid cannot finish a drawing in a block that a redraw took away meanwhile, and a copy is kept so that the
      // map holds the drawing alone and not the whole page it was drawn in, once a redraw replaced that page.
      for (const [pre, key] of fresh) {
        if (!key || !pre.isConnected || pre.childElementCount !== 1) continue;
        drawings.set(key, pre.firstElementChild.cloneNode(true));
        if (drawings.size > KEPT) drawings.delete(drawings.keys().next().value);
      }
      offerLarge(root);
    })
    .catch(() => {});
}

const ENLARGE = `<button type="button" class="dg-open" data-act="enlarge-diagram" data-cd="enlarge-diagram" aria-label="Enlarge the diagram" title="Enlarge the diagram">${I.enlarge}</button>`;

// Rule 61: a drawn diagram opens large from its control or from a click on it.
function offerLarge(root) {
  for (const block of root.querySelectorAll(".cd-mermaid")) {
    if (!R.drawnDiagram(block) || block.querySelector("[data-cd=enlarge-diagram]")) continue;
    block.dataset.act = "enlarge-diagram";
    block.insertAdjacentHTML("beforeend", ENLARGE);
  }
}

// The dialog stands apart from the overlay of the other dialogs, which it may open over and which a poll redraws.
// A poll may also draw the page anew under it, so the diagram's control is known by its place among the page's.
let diagramsOpened = 0;
const enlargeControls = () => Array.from(document.querySelectorAll("[data-cd=enlarge-diagram]"));
function openDiagram(block) {
  if (S.diagram) return;
  const drawn = R.drawnDiagram(block);
  diagramsOpened += 1;
  const svg = R.renamedCopy(drawn, `cd-large-${diagramsOpened}-`);
  svg.removeAttribute("style");
  const layer = document.createElement("div");
  layer.className = "dg-back";
  layer.dataset.act = "diagram-bg";
  layer.dataset.cd = "diagram-backdrop";
  layer.innerHTML = `<div class="dg" role="dialog" aria-modal="true" aria-label="The diagram, large" data-cd="diagram-dialog" tabindex="-1"><div class="dg-stage" data-cd="diagram-stage"></div><div class="dg-tools"><button type="button" class="btn sm" data-act="diagram-fit" data-cd="diagram-fit" title="Show the whole diagram">Fit</button><button type="button" class="icon-btn" data-act="diagram-close" data-cd="diagram-close" aria-label="Close" title="Close">${I.x}</button></div></div>`;
  const frame = layer.querySelector(".dg");
  const stage = layer.querySelector(".dg-stage");
  stage.append(svg);
  document.body.append(layer);
  const view = drawn.viewBox.baseVal;
  const place = enlargeControls().indexOf(block.querySelector("[data-cd=enlarge-diagram]"));
  const d = { layer, frame, stage, svg, place, w: view.width, h: view.height, fit: 1, s: 1, x: 0, y: 0, pointers: new Map(), pressedOutside: false, releasedOutside: false };
  S.diagram = d;
  // Browsers differ in where they send the click that ends a drag, so a click outside is judged by its press and release.
  layer.addEventListener("pointerdown", (e) => {
    d.pressedOutside = !frame.contains(e.target);
  });
  layer.addEventListener("pointerup", (e) => {
    // A touch delivers its release to the element it pressed, wherever the finger lifts, so the place decides.
    const at = frame.getBoundingClientRect();
    d.releasedOutside = e.clientX < at.left || e.clientX > at.right || e.clientY < at.top || e.clientY > at.bottom;
  });
  layer.addEventListener("wheel", (e) => wheelDiagram(d, e), { passive: false });
  frame.addEventListener("pointerdown", (e) => pressDiagram(d, e));
  frame.addEventListener("pointermove", (e) => moveDiagram(d, e));
  frame.addEventListener("lostpointercapture", (e) => d.pointers.delete(e.pointerId));
  fitDiagram(d);
  frame.focus();
}

function closeDiagram() {
  const d = S.diagram;
  S.diagram = null;
  d.layer.remove();
  const again = enlargeControls()[d.place];
  if (again) again.focus({ preventScroll: true });
}

function fitDiagram(d) {
  const [w, h] = [d.stage.clientWidth, d.stage.clientHeight];
  d.fit = Math.min(w / d.w, h / d.h);
  d.s = d.fit;
  d.x = (w - d.w * d.s) / 2;
  d.y = (h - d.h * d.s) / 2;
  placeDiagram(d);
}

function placeDiagram(d) {
  d.svg.style.width = `${d.w * d.s}px`;
  d.svg.style.height = `${d.h * d.s}px`;
  d.svg.style.transform = `translate(${d.x}px, ${d.y}px)`;
}

// From the whole diagram up to eight times that.
function zoomDiagram(d, x, y, factor) {
  const s = Math.min(8 * d.fit, Math.max(d.fit, d.s * factor));
  d.x = x - ((x - d.x) * s) / d.s;
  d.y = y - ((y - d.y) * s) / d.s;
  d.s = s;
  placeDiagram(d);
}

function wheelDiagram(d, e) {
  e.preventDefault();
  if (!d.frame.contains(e.target)) return;
  const at = d.stage.getBoundingClientRect();
  // Firefox counts a mouse wheel in lines, and a touchpad's pinch comes as a wheel with ctrlKey in small steps.
  const step = e.deltaY * (e.deltaMode === 1 ? 16 : 1) * (e.ctrlKey ? 0.01 : 0.002);
  zoomDiagram(d, e.clientX - at.left, e.clientY - at.top, Math.exp(-step));
}

function spreadOf(pointers) {
  const all = Array.from(pointers.values());
  const x = all.reduce((sum, p) => sum + p[0], 0) / all.length;
  const y = all.reduce((sum, p) => sum + p[1], 0) / all.length;
  return { x, y, apart: all.length > 1 ? Math.hypot(all[0][0] - all[1][0], all[0][1] - all[1][1]) : 0 };
}

function pressDiagram(d, e) {
  if (e.button || e.target.closest(".dg-tools")) return;
  d.frame.setPointerCapture(e.pointerId);
  d.pointers.set(e.pointerId, [e.clientX, e.clientY]);
}

function moveDiagram(d, e) {
  if (!d.pointers.has(e.pointerId)) return;
  const before = spreadOf(d.pointers);
  d.pointers.set(e.pointerId, [e.clientX, e.clientY]);
  const after = spreadOf(d.pointers);
  d.x += after.x - before.x;
  d.y += after.y - before.y;
  const at = d.stage.getBoundingClientRect();
  zoomDiagram(d, after.x - at.left, after.y - at.top, before.apart && after.apart ? after.apart / before.apart : 1);
}

// Tab and Shift+Tab go round the dialog's controls, from the frame that holds the focus first.
function tabInDiagram(d, back) {
  const controls = Array.from(d.layer.querySelectorAll("button"));
  const at = controls.indexOf(document.activeElement);
  const n = controls.length;
  controls[at < 0 ? (back ? n - 1 : 0) : (at + (back ? n - 1 : 1)) % n].focus();
}

// Bars sit in one column left of the text and badges in one right of it, so they are placed by measuring the
// blocks after layout.
function layoutGutter(inner, root, badges) {
  const g = inner.querySelector(".gutter");
  if (!g || !root.isConnected) return;
  const base = inner.getBoundingClientRect();
  const left = root.offsetLeft - 22;
  const bars = Array.from(root.querySelectorAll(".cd-block-added, .cd-block-changed")).map((el) => {
    const r = el.getBoundingClientRect();
    const added = el.classList.contains("cd-block-added");
    return `<div class="gbar ${added ? "added" : "changed"}" style="left:${left}px;top:${Math.round(r.top - base.top)}px;height:${Math.max(Math.round(r.height), 6)}px" title="${added ? "Added" : "Changed"} on this branch"></div>`;
  });
  // Blocks that start too close together for two badges, as a table and its header row, share one.
  const marks = [];
  const tops = Array.from(badges || [], ([block, list]) => ({ top: Math.round(block.getBoundingClientRect().top - base.top), list })).sort((a, b) => a.top - b.top);
  for (const mark of tops) {
    const last = marks[marks.length - 1];
    if (last && mark.top - last.top < BADGE_ROOM) last.list = last.list.concat(mark.list);
    else marks.push(mark);
  }
  const right = root.offsetLeft + root.offsetWidth + 10;
  g.innerHTML = bars.join("") + marks.map((mark) => badgeHtml(mark.list, right, mark.top)).join("");
}

const itemSelector = (it) => (it.kind === "thread" ? `[data-cd=thread][data-thread="${it.t.id}"]` : `[data-cd=draft][data-draft="${it.d.id}"]`);

// A badge stands for the threads and drafted threads on a block of the split's rendered side.
function badgeHtml(list, left, top) {
  const live = list.some((it) => it.kind === "draft" || it.t.state === "open");
  const drafted = list.some((it) => it.kind === "draft");
  const what = plural(list.length, "thread");
  return `<button type="button" class="gbadge${live ? " live" : ""}${drafted ? " has-draft" : ""}" style="left:${left}px;top:${top}px" data-act="badge" data-cd="split-badge" data-items="${esc(list.map(itemSelector).join(", "))}" title="${what} here; show ${list.length === 1 ? "it" : "the first"} in the source">${I.comment}<span>${list.length}</span></button>`;
}

// Rendered text has only new side lines, so an item on removed lines sits by the next line kept.
function renderedLine(at, rows) {
  if (at.side !== "old") return at.endLine;
  const i = rows ? rows.findIndex((r) => R.rowMatchesAnchor(r, at)) : -1;
  for (let j = Math.max(i, 0); rows && j < rows.length; j += 1) if (rows[j].newNo != null && rows[j].type !== "del") return rows[j].newNo;
  return Infinity;
}

// Items sit right after their block, in markup the block's parent takes: inside a list item, so that no item is
// added to the count of an ordered list, and a row after a row.
function placeAfter(block, html) {
  const items = `<div class="flow-items">${html}</div>`;
  if (block.tagName === "LI") {
    const nested = Array.from(block.children).find((c) => c.matches("ul, ol"));
    if (nested) nested.insertAdjacentHTML("beforebegin", items);
    else block.insertAdjacentHTML("beforeend", items);
  }
  else if (block.tagName === "TR") block.insertAdjacentHTML("afterend", `<tr class="flow-tr"><td colspan="${block.children.length}">${items}</td></tr>`);
  else if (block.tagName === "THEAD" || block.tagName === "TBODY") block.closest("table").insertAdjacentHTML("afterend", items);
  else block.insertAdjacentHTML("afterend", items);
}

const spans = (el, y, least) => {
  const r = el.getBoundingClientRect();
  return r.top <= y && y < Math.max(r.bottom, r.top + (least || 0));
};

// The block a comment starts on is the one at the pointer's height, so that the whole band from the button in the
// margin to the text keeps the button; of nested blocks there, as an item in its list, the innermost, which comes
// last in the document. Below a block shorter than the button, as a rule, the band goes on for the button's height
// where no other block is. Threads placed among the blocks hold no button.
function blockAtHeight(root, y, x) {
  if (Array.from(root.querySelectorAll(".flow-items")).some((el) => spans(el, y))) return null;
  let found = null;
  let near = null;
  for (const block of root.querySelectorAll("[data-ls]")) {
    if (spans(block, y)) found = block;
    else if (spans(block, y, HOVER_BAND)) near = block;
  }
  // Outputs side by side share their height: the one under the pointer is meant, or, in the margin, the first.
  const beside = found && found.matches(".cd-cmp-cols > [data-ls]") ? Array.from(found.parentElement.children).filter((el) => spans(el, y)) : [];
  if (beside.length > 1) found = beside.find((el) => el.getBoundingClientRect().left <= x && x < el.getBoundingClientRect().right) || (x < beside[0].getBoundingClientRect().left ? beside[0] : found);
  return found || near;
}

// Rendered text with its threads after their blocks; in a split, where the threads sit in the source beside it,
// with a badge by each block that has threads, and the changes left to the source rows to step through.
function mountMarkdown(inner, text, place, rows, split) {
  if (inner._ro) inner._ro.disconnect();
  inner.innerHTML = '<div class="gutter"></div>';
  const root = R.renderMarkdown(text, place, { textKey: place == null ? ["desc"] : ["file", place], assets: place == null });
  root.dataset.place = place == null ? "" : place;
  inner.appendChild(root);
  if (rows) {
    R.markBlocks(root, rows);
    if (!split) for (const el of root.querySelectorAll(".cd-block-added, .cd-block-changed")) el.setAttribute("data-nav-change", "");
  }
  const items = itemsFor(place).filter((it) => !split || it.kind !== "composer");
  // A badge stands by the part of a runnable block its lines are on, its code or an output, while threads placed in
  // the text follow the whole block. Badges are grouped as the blocks stand when they are laid out, since a block's
  // outputs can be drawn again in another view.
  const grouped = () => {
    const found = new Map();
    const away = [];
    for (const it of items) {
      const at = it.at && R.blockForLine(root, renderedLine(it.at, rows));
      const block = at && (split ? at : at.closest("[data-cd=runnable]") || at);
      if (!block) {
        away.push(it);
        continue;
      }
      if (!found.has(block)) found.set(block, []);
      found.get(block).push(it);
    }
    return { groups: found, loose: away };
  };
  const { groups, loose } = grouped();
  if (!split) {
    for (const [block, list] of groups) placeAfter(block, list.map(itemHtml).join(""));
    if (loose.length) root.insertAdjacentHTML("afterbegin", `<div class="flow-items">${looseHtml(loose, "On lines that have changed since", "changed-since")}</div>`);
  }
  const tool = document.createElement("div");
  tool.className = "hovertool";
  inner.appendChild(tool);
  inner.addEventListener("mousemove", (e) => {
    if (tool.contains(e.target) || finished()) return;
    // In the margin, the plus shown stays while the pointer stays at its block's height, so that it can be reached.
    if (tool._block && tool._block.isConnected && e.clientX < root.getBoundingClientRect().left && spans(tool._block, e.clientY) && tool.classList.contains("show")) return;
    const b = blockAtHeight(root, e.clientY, e.clientX);
    tool._block = b;
    if (!b) {
      tool.classList.remove("show");
      return;
    }
    const [ls, le] = R.lineRange(b);
    const view = (inner.closest(".split-pane") || scroller() || document.documentElement).getBoundingClientRect();
    tool.style.top = `${Math.round(Math.max(b.getBoundingClientRect().top, view.top) - inner.getBoundingClientRect().top)}px`;
    // An output beside another has its plus on its own left edge, where the pointer reaches it from inside the output.
    const left = b.getBoundingClientRect().left - root.getBoundingClientRect().left;
    tool.style.left = `${left > 1 && b.matches(".cd-cmp-cols > [data-ls]") ? root.offsetLeft + left - 14 : root.offsetLeft - 52}px`;
    tool.innerHTML = `<button type="button" class="ht-btn primary" data-act="block-comment" data-place="${place == null ? "" : esc(place)}" data-desc="${place == null}" data-from="${ls}" data-to="${le}" title="Comment on ${lineWords(ls, le)}">${I.plus}</button>`;
    tool.classList.add("show");
  });
  inner.addEventListener("mouseleave", () => tool.classList.remove("show"));
  const layout = () => layoutGutter(inner, root, split ? grouped().groups : null);
  inner._layout = layout;
  const drawn = renderMermaid(root);
  layout();
  drawn.then(layout);
  inner._ro = new ResizeObserver(layout);
  inner._ro.observe(root);
  return root;
}

const legendOf = (f) => (f.hunks.length ? '<span class="legend"><i class="lgd-added"></i>Added</span><span class="legend"><i class="lgd-changed"></i>Changed</span>' : "");

function mountRendered(card, f) {
  const body = card.querySelector(".card-body");
  body.innerHTML += `<div class="flow-cap"><span>Rendered at <code>${esc(short(S.rv.head))}</code></span><span class="grow"></span>${legendOf(f)}</div><div class="ren-inner flow-inner"></div>`;
  mountMarkdown(body.querySelector(".ren-inner"), f.newText, f.path, R.fileRows(f, "full"));
}

// The split fills the files column below the card's head, so that both panes scroll inside the view.
function sizeSplit(card) {
  const split = card.querySelector(".split");
  const col = document.getElementById("col");
  const above = card.querySelector(".card-body > [data-cd=whole-items]");
  if (split && col) split.style.height = `${Math.max(360, col.clientHeight - card.querySelector(".card-head").offsetHeight - (above ? above.offsetHeight : 0) - 2)}px`;
}

// The whole file's source with its threads and pending edits on the left and the file rendered at head on the
// right, each scrolling on its own and kept aligned by source line; the threads on the file as a whole stand above.
function mountSplit(card, f, items, top) {
  const body = card.querySelector(".card-body");
  const rows = R.fileRows(f, "full");
  const span = `${esc(short(S.rv.mergeBase))} to ${esc(short(S.rv.head))}`;
  const source = `<div class="split-col"><div class="split-cap"><b>Source</b><span>the whole file, threads inline</span><span class="grow"></span><code>${span}</code></div><div class="split-pane" data-cd="split-source">${editsHtml(f.path)}${diffHtml(f, rows, "compact", items)}<div class="pane-end"></div></div></div>`;
  const rendered = `<div class="split-col"><div class="split-cap"><b>Rendered</b><span>at <code>${esc(short(S.rv.head))}</code></span><span class="grow"></span>${legendOf(f)}</div><div class="split-pane" data-cd="split-rendered"><div class="ren-inner"></div><div class="pane-end"></div></div></div>`;
  body.innerHTML = `${top}<div class="split">${source}${rendered}</div>`;
  sizeSplit(card);
  const left = body.querySelector("[data-cd=split-source]");
  const right = body.querySelector("[data-cd=split-rendered]");
  const root = mountMarkdown(right.querySelector(".ren-inner"), f.newText, f.path, rows, true);
  left._sync = R.syncScroll(left, right, root);
  // Text wraps anew when the split changes size, so the rendered side aligns again with the source rows; rendered
  // text that grows or shrinks by itself, as when an image or a diagram arrives, keeps the text in view in place.
  // The column changes height without the window, as when the bar above it wraps onto a second line.
  const split = body.querySelector(".split");
  const col = document.getElementById("col");
  const head = card.querySelector(".card-head");
  left._ro = new ResizeObserver((entries) => {
    const of = (el) => entries.some((e) => e.target === el);
    if (of(col) || of(head)) sizeSplit(card);
    if (of(split)) left._sync.fromDiff();
    else if (of(root)) left._sync.keepRendered();
  });
  for (const el of [split, root, col]) left._ro.observe(el);
  left._ro.observe(head, { box: "border-box" });
}

function statBar(f) {
  const total = f.additions + f.deletions;
  const add = total ? Math.round((f.additions / total) * 5) : 0;
  let s = "";
  for (let i = 0; i < 5; i += 1) s += `<i class="${i < add ? "a" : f.deletions && i >= add ? "d" : "n"}"></i>`;
  return `<span class="sbar" aria-hidden="true">${s}</span>`;
}

function seg(name, path, opts, cur, hook) {
  const buttons = opts.map(([v, label]) => {
    const hooked = hook ? ` data-cd="${hook}" data-${hook}="${v}"` : "";
    return `<button type="button" class="${v === cur ? "on" : ""}" data-act="set-${name}" data-path="${path}" data-val="${v}"${hooked}>${label}</button>`;
  });
  return `<div class="seg" role="group">${buttons.join("")}</div>`;
}

function cardHeadHtml(f) {
  const closed = S.fileClosed.has(f.path);
  const p = esc(f.path);
  const ctr = [];
  if (!closed && !f.binary) {
    const v = viewOf(f);
    if (isMd(f)) ctr.push(seg("view", p, [["diff", "Diff"], ["rendered", "Rendered"], ["split", "Split"]], v, "view"));
    if (v === "diff" && f.hunks.length) {
      ctr.push(seg("layout", p, [["unified", "Unified"], ["sbs", "Side by side"]], layoutOf(f), "layout"));
      ctr.push(seg("extent", p, [["hunks", "Changes"], ["full", "Full file"]], extentOf(f), "extent"));
    }
  }
  if (!closed && !finished() && isMd(f)) {
    const editing = S.comp.get(`file:${f.path}`);
    const words = editing && editing.text !== editing.base ? "Continue editing" : "Edit";
    ctr.push(`<button type="button" class="btn sm" data-act="edit-file" data-cd="edit-file" data-path="${p}" aria-label="${words}" title="${words} the file: the change waits as a pending edit until the agent takes it in">${I.pencil}<span class="bar-words">${words}</span></button>`);
  }
  ctr.push(fileCommentHtml(f.path));
  if (changedFile(f.path)) ctr.push(viewedHtml(f.path));
  const open = S.rv.threads.filter((t) => t.anchor && t.anchor.path === f.path && t.state === "open").length;
  const edits = editCount(f.path);
  const chip = (open ? `<span class="chip chip-th" title="${plural(open, "open thread")}">${I.comment}${open}</span>` : "") + (edits ? `<span class="chip chip-edit" title="${plural(edits, "edit")} waiting for the agent">${I.pencil}${plural(edits, "edit")}</span>` : "");
  const del = f.deletions ? `<span class="d">${MINUS}${f.deletions}</span>` : "";
  const status = changed(f) ? `<span class="st st-${esc(f.status)}" title="${STATUS[f.status] || esc(f.status)}">${esc(f.status)}</span>` : UNCHANGED;
  const stat = changed(f) ? `<span class="dstat"><span class="a">+${f.additions}</span>${del}${statBar(f)}</span>` : '<span class="dstat muted">Not changed</span>';
  return `<header class="card-head" data-cd="file-bar" data-give="none"><span class="bar-lead"><button type="button" class="icon-btn" data-act="toggle-file" data-path="${p}" title="${closed ? "Expand" : "Collapse"} this file">${closed ? I.right : I.down}</button>${status}<span class="path" title="${p}"><span class="pdir" data-cd="file-folder">${esc(dirName(f.path))}</span><span class="pbase" data-cd="file-name">${esc(baseName(f.path))}</span></span><span class="bar-counts">${stat}${chip}</span></span><span class="grow"></span><span class="bar-tools">${ctr.join("")}</span></header>`;
}

// Rule 122: every card of an open review, and the read only view of a file, offers a comment on the file as a whole.
function fileCommentHtml(path) {
  if (finished() || !S.rv.head) return "";
  return `<button type="button" class="btn sm" data-act="file-comment" data-cd="file-comment" data-path="${esc(path)}" aria-label="Comment on the file" title="Comment on the file: start a thread on the file as a whole, on no lines of it">${I.comment}<span class="bar-words">Comment on the file</span></button>`;
}

// Rule 322: a button and no checkbox, since the keys of a review take every input for a field.
function viewedHtml(path) {
  const on = isViewed(path);
  return `<button type="button" class="btn sm bar-viewed" data-act="file-viewed" data-cd="file-viewed" data-path="${esc(path)}" aria-pressed="${on}" title="${on ? "Viewed: unmark it to read the file again (v)" : "Mark the file viewed: it folds and counts in the tree (v)"}"><span class="vbox" aria-hidden="true">${on ? I.check : ""}</span>Viewed</button>`;
}

// Rule 321: as room runs out a bar gives way in three steps, each only when the one before is not enough: the
// folder shrinks by itself, then Edit and Comment on the file show their icon alone, then the controls go to a line
// of their own; on a first line that still cannot hold them, the counts and the chips start the next line, before
// the controls. The first line runs past its room once the folder has nothing left to give. Every bar takes each step
// before any is measured, so that many bars cost as many layouts as one bar does.
const GIVE = ["none", "icons", "lines"];
const overrun = (bar) => {
  const lead = bar.querySelector(".bar-lead");
  return lead.lastElementChild.getBoundingClientRect().right - lead.getBoundingClientRect().right > 0.5;
};
function fitBars(bars) {
  for (const bar of bars) {
    bar.querySelector(".bar-lead").append(bar.querySelector(".bar-counts"));
    bar.querySelector("[data-cd=file-folder]").classList.remove("gone");
  }
  let left = bars;
  for (const give of GIVE) {
    for (const bar of left) bar.dataset.give = give;
    left = left.filter(overrun);
  }
  for (const bar of left) bar.querySelector(".bar-tools").prepend(bar.querySelector(".bar-counts"));
  // A folder cut to less than three of its characters shows no ellipsis and reads as the start of the name.
  const slivers = bars.map((bar) => bar.querySelector("[data-cd=file-folder]")).filter((folder) => folder.clientWidth < folder.scrollWidth && folder.clientWidth * folder.textContent.length < 3 * folder.scrollWidth);
  for (const folder of slivers) folder.classList.add("gone");
}

// Rule 321: the bars are fitted again when the files column changes width, by the window or by the tree.
let colWatch = null;
function watchCol(col) {
  if (colWatch) colWatch.disconnect();
  let width = col.clientWidth;
  colWatch = new ResizeObserver(() => {
    if (!col.isConnected || col.clientWidth === width) return;
    width = col.clientWidth;
    fitBars(Array.from(col.querySelectorAll("[data-cd=file-bar]")));
    checkFollow();
    showInView();
  });
  colWatch.observe(col);
}

// Rule 323: the marks of files viewed, kept in the browser by the review's opening, each the two sides the file had
// when it was marked; marks is the value as the last draw of Files changed read it, or as this page last wrote it.
const SIDE_ID = /^(?:[0-9a-f]{40}|[0-9a-f]{64})$/;
const viewedKey = () => `coduck.viewed.${S.opening}`;
let marks = new Map();
// Rule 325: the cards that their mark folded, until the reader takes their fold over, and the opening whose load
// folded the cards of its viewed files.
const markFolded = new Set();
let loadFolded = null;

// A path keeps its own entry, as a file named __proto__ would not in a plain object.
function marksOf(text) {
  let value = null;
  try {
    value = JSON.parse(text);
  } catch {
    return new Map();
  }
  return value && typeof value === "object" && !Array.isArray(value) ? new Map(Object.entries(value)) : new Map();
}

function readMarks() {
  try {
    marks = marksOf(localStorage.getItem(viewedKey()));
  } catch {
    marks = new Map();
  }
}

// The view's entry of a file the review changes, by path, kept per list of files read.
const changedBy = new WeakMap();
function changedFile(path) {
  if (!S.rv) return null;
  if (!changedBy.has(S.rv.files)) changedBy.set(S.rv.files, new Map(S.rv.files.map((f) => [f.path, f])));
  return changedBy.get(S.rv.files).get(path) || null;
}

const sidesOf = (f) => [f.blobs ? f.blobs.base : null, f.blobs ? f.blobs.head : null];
const isSide = (id) => id === null || (typeof id === "string" && SIDE_ID.test(id));
function isViewed(path) {
  const f = changedFile(path);
  const pair = marks.get(path);
  if (!f || !Array.isArray(pair) || pair.length !== 2 || !pair.every(isSide)) return false;
  const now = sidesOf(f);
  return pair[0] === now[0] && pair[1] === now[1];
}

// Rule 323: the value is read again and only the one path set or deleted, so that the marks of another tab stay.
// Answers whether the browser kept the change.
function keepMark(path, on) {
  const f = changedFile(path);
  if (!f || !S.opening) return false;
  try {
    const now = marksOf(localStorage.getItem(viewedKey()));
    if (on) now.set(path, sidesOf(f));
    else now.delete(path);
    if (now.size) localStorage.setItem(viewedKey(), JSON.stringify(Object.fromEntries(now)));
    else localStorage.removeItem(viewedKey());
    marks = now;
  } catch {
    return false;
  }
  if (on) markFolded.add(path);
  else markFolded.delete(path);
  showMarks();
  return true;
}

// Rule 323: the marks read again, some of them another tab's, show on every card as they show in the tree; a card
// that another tab marked is not folded under the reader.
function showMarks() {
  for (const card of document.querySelectorAll("#col .card[data-cd=file]")) {
    const on = isViewed(card.dataset.path);
    if (on) card.dataset.viewed = "true";
    else delete card.dataset.viewed;
    const button = card.querySelector("[data-cd=file-viewed]");
    if (button && button.getAttribute("aria-pressed") !== String(on)) button.outerHTML = viewedHtml(card.dataset.path);
  }
}

const ownFold = (path) => markFolded.delete(path);

// Rule 325, at every draw of Files changed: a load starts the cards of viewed files folded, and a card that its mark
// folded opens once the mark has ended.
function foldByMarks() {
  readMarks();
  if (loadFolded !== S.opening) {
    loadFolded = S.opening;
    for (const f of S.rv.files) {
      if (!isViewed(f.path)) continue;
      S.fileClosed.add(f.path);
      markFolded.add(f.path);
    }
  }
  for (const path of markFolded) {
    if (isViewed(path)) continue;
    markFolded.delete(path);
    S.fileClosed.delete(path);
  }
}

// Rule 327: after v marks a file, the card after it, or the marked one where it is the last, is the file in view
// until the column scrolls or the reader goes elsewhere, whatever the reading line holds. Both are kept by path, with
// where the marked card stood, which a redraw puts back and a scroll does not.
let afterMark = null;
const cardAt = (col, path) => col.querySelector(`.card[data-cd=file][data-path="${cssEsc(path)}"]`);
const standing = (col, card) => card.getBoundingClientRect().top - col.getBoundingClientRect().top;

function followMark(path) {
  const col = document.getElementById("col");
  const cards = col ? Array.from(col.querySelectorAll(".card[data-cd=file]")) : [];
  const i = cards.findIndex((card) => card.dataset.path === path);
  afterMark = i < 0 ? null : { marked: path, next: (cards[i + 1] || cards[i]).dataset.path, at: standing(col, cards[i]) };
}

// A step, a switch of tab, a file opened from the tree or an address ends it too, also where the column cannot move,
// so the reading line says at once what the file in view is.
function endFollow() {
  if (!afterMark) return;
  afterMark = null;
  showInView();
}

// The column has scrolled since v once the marked card no longer stands where v left it.
function checkFollow() {
  const col = document.getElementById("col");
  const card = afterMark && col && cardAt(col, afterMark.marked);
  if (afterMark && (!card || Math.abs(standing(col, card) - afterMark.at) > 1)) afterMark = null;
}

// Rule 327: the card that holds the reading line, else the first card below it, else the last card. A bar folded at
// the top of the column ends on the line, so a card that ends at most a pixel past it counts as above it.
function inView() {
  const col = document.getElementById("col");
  if (!col) return null;
  if (afterMark && cardAt(col, afterMark.marked) && cardAt(col, afterMark.next)) return afterMark.next;
  const line = col.getBoundingClientRect().top + HEAD_ROOM;
  const cards = col.querySelectorAll(".card[data-cd=file]");
  for (const c of cards) if (c.getBoundingClientRect().bottom - 1 > line) return c.dataset.path;
  return cards.length ? cards[cards.length - 1].dataset.path : null;
}

function showInView() {
  const at = inView();
  if (at === S.active) return;
  S.active = at;
  document.querySelectorAll("#tree .tfile").forEach((b) => b.classList.toggle("on", b.dataset.path === at));
}

function viewOf(f) {
  return (isMd(f) && S.view.get(f.path)) || "diff";
}
function layoutOf(f) {
  return S.layout.get(f.path) || "unified";
}
function extentOf(f) {
  return S.extent.get(f.path) || "hunks";
}

function release(el) {
  if (!el) return;
  el.querySelectorAll(".ren-inner").forEach((x) => x._ro && x._ro.disconnect());
  el.querySelectorAll("[data-cd=split-source]").forEach((x) => {
    x._sync.destroy();
    x._ro.disconnect();
  });
}

function fillCard(i) {
  const f = S.files[i];
  const card = document.getElementById(`card-${i}`);
  if (!f || !card) return;
  const panes = panePoints(card);
  const scrolled = keepScrolls(card);
  release(card);
  const closed = S.fileClosed.has(f.path);
  card.classList.toggle("closed", closed);
  if (isViewed(f.path)) card.dataset.viewed = "true";
  else delete card.dataset.viewed;
  card.innerHTML = `${cardHeadHtml(f)}<div class="card-body"></div>`;
  if (!filling) fitBars([card.querySelector("[data-cd=file-bar]")]);
  if (closed) {
    if (!filling) showInView();
    return;
  }
  const body = card.querySelector(".card-body");
  const items = itemsFor(f.path);
  const top = wholeHtml(f.path);
  // Rule 88: a file without changed lines shows the lines around what sits on it, in one column, since its two
  // sides read the same; the head offers no other layout or extent for it.
  const flat = !f.hunks.length;
  if (f.error || f.binary) body.innerHTML = top + editsHtml(f.path) + (f.error ? `<div class="card-note fail">This file did not load: ${esc(f.error)}</div>` : '<div class="card-note">Binary file, not shown.</div>') + looseHtml(items, "Threads on this file", "file-threads");
  else if (viewOf(f) === "split") mountSplit(card, f, items, top);
  else if (viewOf(f) === "rendered") {
    body.innerHTML = top + editsHtml(f.path);
    mountRendered(card, f);
  } else body.innerHTML = top + editsHtml(f.path) + (flat && changed(f) ? '<div class="card-note">No lines changed.</div>' : "") + diffHtml(f, rowsFor(f, flat ? "hunks" : extentOf(f), items), flat ? "compact" : layoutOf(f), items);
  keepPanes(card, panes);
  scrolled();
  if (!filling) showInView();
}

// Rule 89: the balloon counts the threads a reader still has to look at, open ones and drafted ones; counted once per
// draw by path, since a folder of the whole tree can hold thousands of rows.
function threadCounts() {
  const n = new Map();
  const add = (path) => n.set(path, (n.get(path) || 0) + 1);
  for (const t of S.rv.threads) if (t.anchor && t.anchor.path != null && t.state === "open") add(t.anchor.path);
  for (const d of S.rv.drafts) if (d.kind === "thread" && d.anchor.path != null) add(d.anchor.path);
  return n;
}

const indent = (depth, base) => ` style="padding-left:${base + depth * 14}px"`;

function treeFileHtml(f, depth, counts) {
  const del = f.deletions ? `<span class="d">${MINUS}${f.deletions}</span>` : "";
  const edits = editCount(f.path);
  const mark = edits ? `<span class="tedit" data-cd="tree-edit" title="${plural(edits, "edit")} waiting for the agent">${I.pencil}</span>` : "";
  const threads = counts.get(f.path) || 0;
  const balloon = threads ? `<span class="tthreads" data-cd="tree-threads" title="${plural(threads, "thread")}, open or drafted">${threads}</span>` : "";
  const status = changed(f) ? `<span class="st st-${esc(f.status)}">${esc(f.status)}</span>` : UNCHANGED;
  const meta = changed(f) ? `<span class="tmeta"><span class="a">+${f.additions}</span>${del}</span>` : "";
  const viewed = isViewed(f.path);
  const check = viewed ? `<span class="tviewed" data-cd="tree-viewed" title="Viewed">${I.check}</span>` : "";
  return `<button type="button" class="tfile${S.active === f.path ? " on" : ""}" data-cd="tree-file" data-act="goto-file" data-path="${esc(f.path)}" data-kind="file" data-card="true"${viewed ? ' data-viewed="true"' : ""} title="${esc(f.path)}"${indent(depth, 14)}>${status}<span class="tname">${esc(baseName(f.path))}</span>${check}${balloon}${mark}${meta}</button>`;
}

// Rule 129: an entry of the head with no card shows the plain icon alone, as a card of a file without changes does; a
// click gives a file or a link a card, and a submodule, another repository's, opens nothing.
function treeEntryHtml(e, depth) {
  const body = `${UNCHANGED}<span class="tname">${esc(e.name)}</span>`;
  if (e.kind === "submodule") return `<span class="tfile sub" data-cd="tree-file" data-path="${esc(e.path)}" data-kind="submodule" title="${esc(e.path)}: a submodule, whose files are another repository's"${indent(depth, 14)}>${body}</span>`;
  return `<button type="button" class="tfile plain" data-cd="tree-file" data-act="open-file" data-path="${esc(e.path)}" data-kind="${esc(e.kind)}" title="${esc(e.path)}: open it with every line"${indent(depth, 14)}>${body}</button>`;
}

const dirHtml = (full, name, depth, open) => `<button type="button" class="tdir" data-cd="tree-dir" data-act="toggle-dir" data-dir="${esc(full)}" aria-expanded="${open}"${indent(depth, 8)}>${open ? I.down : I.right}${I.folder}<span class="tname">${esc(name)}</span></button>`;

// Rule 128: All files is offered while the review has both ends of its span and its clone is here.
const treeOffered = () => !!(S.rv && S.rv.mergeBase && S.rv.head && !cloneMissing());
const wholeShown = () => S.wholeTree && treeOffered();

// Rule 131: under All files a folder that holds a file with a card starts open and every other one closed; without
// All files a folder is open until it is closed. dir is a folder's path with a closing slash.
const holdsCard = (dir) => S.files.some((f) => f.path.startsWith(dir));
const dirOpen = (dir) => (!wholeShown() ? !S.dirClosed.has(dir) : holdsCard(dir) ? !S.dirClosed.has(dir) : S.dirOpened.has(dir));

// Names in the order git and the server give them, by code point.
function byPoints(a, b) {
  const [x, y] = [Array.from(a), Array.from(b)];
  for (let i = 0; i < x.length && i < y.length; i += 1) if (x[i] !== y[i]) return x[i].codePointAt(0) - y[i].codePointAt(0);
  return x.length - y.length;
}

// The files with a card, each folder holding one folder alone joined with it, as the tree has always shown them.
function changedWalk(out, counts) {
  const root = { dirs: new Map(), files: [] };
  for (const f of S.files) {
    let n = root;
    for (const part of f.path.split("/").slice(0, -1)) {
      if (!n.dirs.has(part)) n.dirs.set(part, { name: part, dirs: new Map(), files: [] });
      n = n.dirs.get(part);
    }
    n.files.push(f);
  }
  const walk = (n, depth, prefix) => {
    for (const d of n.dirs.values()) {
      let node = d;
      let name = d.name;
      let full = `${prefix}${d.name}/`;
      while (node.files.length === 0 && node.dirs.size === 1) {
        const only = node.dirs.values().next().value;
        name += `/${only.name}`;
        full += `${only.name}/`;
        node = only;
      }
      const open = dirOpen(full);
      out.push(dirHtml(full, name, depth, open));
      if (open) walk(node, depth + 1, full);
    }
    for (const f of n.files) out.push(treeFileHtml(f, depth, counts));
  };
  walk(root, 0, "");
}

// Rules 129 to 132: every entry of the head's listing of a folder, every folder a row of its own, with the files of the
// cards beside them, a file the branch deletes among them. A folder is read when its listing at the head shown is
// missing and the listing of the folder holding it, at that head, names it: a folder only cards name, as one the branch
// empties, is no folder of the head and is never asked for. dir is a folder's path with no closing slash, "" the top.
function wholeWalk(dir, depth, inHead, out, counts, wanted) {
  const prefix = dir ? `${dir}/` : "";
  const listing = S.headTree.get(dir);
  const fresh = !!listing && listing.head === S.rv.head;
  const folders = new Map();
  const files = new Map();
  const known = fresh && !listing.loading;
  if (listing && listing.entries) for (const e of listing.entries) (e.kind === "folder" ? folders : files).set(e.name, { e, inHead: known });
  for (const f of S.files) {
    if (!f.path.startsWith(prefix)) continue;
    const rest = f.path.slice(prefix.length);
    const at = rest.indexOf("/");
    if (at < 0) files.set(rest, { f });
    else if (!folders.has(rest.slice(0, at))) folders.set(rest.slice(0, at), { inHead: false });
  }
  if (inHead && (!fresh || listing.loading)) {
    if (!listing || !listing.entries) out.push(`<div class="tnote" data-cd="tree-loading"${indent(depth, 14)}>Loading</div>`);
    wanted.push(dir);
  } else if (fresh && listing.error) out.push(`<div class="tnote fail" data-cd="tree-failed"${indent(depth, 14)}>The folder did not load: ${esc(listing.error)}</div>`);
  for (const name of [...folders.keys()].sort(byPoints)) {
    const full = `${prefix}${name}/`;
    const open = dirOpen(full);
    out.push(dirHtml(full, name, depth, open));
    if (open) wholeWalk(`${prefix}${name}`, depth + 1, folders.get(name).inHead, out, counts, wanted);
  }
  for (const name of [...files.keys()].sort(byPoints)) {
    const x = files.get(name);
    out.push(x.f ? treeFileHtml(x.f, depth, counts) : treeEntryHtml(x.e, depth));
  }
}

function treeHtml(wanted) {
  const out = [];
  const counts = threadCounts();
  if (wholeShown()) wholeWalk("", 0, true, out, counts, wanted);
  else changedWalk(out, counts);
  const add = S.rv.files.reduce((a, f) => a + f.additions, 0);
  const del = S.rv.files.reduce((a, f) => a + f.deletions, 0);
  const all = treeOffered() ? `<button type="button" class="btn xs tree-all" data-cd="tree-all" data-act="tree-all" aria-pressed="${S.wholeTree}" title="${S.wholeTree ? "Show only the files with a card" : "Show every file of the head of the branch"}">All files</button>` : "";
  return `<div class="tree-top"><div class="tree-head"><span class="tree-title">${plural(S.rv.files.length, "file")}</span><span class="tree-tot"><span class="a">+${add}</span><span class="d">${MINUS}${del}</span></span>${all}<span class="grow"></span><button type="button" class="icon-btn" data-act="toggle-tree" title="Hide the file tree">${I.sidebar}</button></div>${viewedCountHtml()}</div><div class="tree-list">${out.join("")}</div>`;
}

// Rule 326: of the files the review changes, as the tree's title counts them, those whose mark holds.
function viewedCountHtml() {
  const all = S.rv.files.length;
  if (!all) return "";
  const n = S.rv.files.filter((f) => isViewed(f.path)).length;
  return `<div class="viewed-count" data-cd="viewed-count" data-n="${n}" data-files="${all}"><span class="viewed-bar" data-cd="viewed-bar" aria-hidden="true"><i style="width:${Math.round((100 * n) / all)}%"></i></span><span>${n} of ${all} viewed</span><span class="viewed-hint"><kbd>v</kbd> marks the file in view</span></div>`;
}

// Rule 141: what the tree shows is drawn anew with its scroll and the focus on the row that had it.
function treeKept(t) {
  const el = document.activeElement;
  const focus = el && t.contains(el) && el.dataset ? (el.dataset.dir != null ? `[data-dir="${cssEsc(el.dataset.dir)}"]` : el.dataset.path != null ? `[data-cd=tree-file][data-path="${cssEsc(el.dataset.path)}"]` : el.dataset.act ? `[data-act="${cssEsc(el.dataset.act)}"]` : null) : null;
  return { top: t.scrollTop, focus };
}

function renderTree(kept) {
  const t = document.getElementById("tree");
  if (!t) return;
  const was = kept || treeKept(t);
  const wanted = [];
  t.innerHTML = treeHtml(wanted);
  t.classList.toggle("hidden", !S.treeOpen);
  t.scrollTop = was.top;
  const again = was.focus && t.querySelector(was.focus);
  if (again) again.focus({ preventScroll: true });
  for (const dir of wanted) loadFolder(dir);
}

// Rule 131: one level of the head is read at a time, once for each head shown; an answer for another head than the
// one shown by then is dropped. A read that failed stays failed until the folder is opened again.
const asking = new Map();
function loadFolder(dir) {
  const head = S.rv.head;
  if (asking.get(dir) === head) return;
  asking.set(dir, head);
  const had = S.headTree.get(dir);
  if (!had || had.head !== head) S.headTree.set(dir, Object.assign({}, had && had.head !== head ? { entries: had.entries } : {}, { head, loading: true }));
  getJson(`${apiUrl(S.name)}/tree?${dir ? `path=${encodeURIComponent(dir)}&` : ""}head=${head}`)
    .then(
      (a) => ({ head, entries: a.entries }),
      (err) => ({ head, error: err.message }),
    )
    .then((got) => {
      if (asking.get(dir) === head) asking.delete(dir);
      if (!S.rv || S.rv.head !== head) return;
      S.headTree.set(dir, got);
      renderTree();
    });
}

// Rule 140: after the head moved, the open folders are read again at the new one, each shown anew as its answer comes.
function refreshTree() {
  if (wholeShown()) renderTree();
}

function foldDir(dir) {
  if (wholeShown()) {
    const open = dirOpen(dir);
    if (holdsCard(dir)) toggle(S.dirClosed, dir);
    else if (open) S.dirOpened.delete(dir);
    else S.dirOpened.add(dir);
    const listing = S.headTree.get(dir.slice(0, -1));
    if (!open && listing && listing.error) S.headTree.delete(dir.slice(0, -1));
  } else toggle(S.dirClosed, dir);
  renderTree();
}

// A listing that failed is read again when All files is turned on again, as a folder's is when the folder is opened
// again; the top has no row to open.
function setWholeTree() {
  S.wholeTree = !S.wholeTree;
  if (S.wholeTree) for (const [dir, listing] of S.headTree) if (listing.error) S.headTree.delete(dir);
  renderTree();
}

// Rule 133: a file of the head without a card gets one, of a file without changes with every line shown, and the
// column goes to it; it stays while the page does (rule 134).
function openFromTree(path) {
  S.treeOpened.add(path);
  S.expanded.set(path, [...(S.expanded.get(path) || []), [1, Infinity]]);
  queued(async () => {
    try {
      await reload();
    } catch {
      S.stale = true;
    }
    rerender();
    gotoFile(path);
  });
}

// more is what the rendering of a Markdown file reads besides its text, as the key its runnable blocks are known by.
function blobHtml(b, more = { newTab: true, textKey: ["blob", b.path] }) {
  if (b.error) return `<p class="notice fail">${esc(b.error)}</p>`;
  if (!b.data) return '<p class="muted">Loading the file.</p>';
  if (b.data.text == null) return '<p class="muted">Binary file, not shown.</p>';
  if (b.data.language === "markdown") return `<div class="cd-md">${R.renderMarkdownPlain(b.data.text, b.path, more)}</div>`;
  return `<div class="cd-md"><pre class="cd-code"><code class="hljs">${R.highlightLines(b.data.text, b.data.language).join("\n")}</code></pre></div>`;
}

function blobModalHtml() {
  const b = S.blob;
  const at = b.data ? `<span class="muted">read only, at <code>${esc(short(b.data.head))}</code></span>` : "";
  const comment = b.data ? fileCommentHtml(b.path) : "";
  return `<div class="modal-back" data-act="modal-bg"><div class="modal wide" role="dialog" aria-modal="true" aria-label="${esc(b.path)}" data-cd="blob" data-path="${esc(b.path)}"><header class="modal-head"><h2><code>${esc(b.path)}</code></h2>${at}<span class="grow"></span>${comment}<button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header><div class="modal-body">${wholeHtml(b.path, true)}${blobHtml(b)}</div></div></div>`;
}

// Threads, drafts, edits and open composers on files that have no card, so that none is out of sight: rule 88 gives a
// card to every file of the head that holds any but a composer or an editor, while the review has both ends of its
// span. Without them no file has a card, and a thread there can still be current.
function strayHtml() {
  const shown = new Set(S.files.map((f) => f.path));
  const paths = new Map();
  const add = (path, html) => {
    if (path == null || shown.has(path)) return;
    if (!paths.has(path)) paths.set(path, [editsHtml(path)]);
    if (html) paths.get(path).push(html);
  };
  const whole = new Set([...S.rv.threads.filter((t) => isWhole(t.anchor)).map((t) => t.anchor.path), ...S.rv.drafts.filter((d) => d.kind === "thread" && isWhole(d.anchor)).map((d) => d.anchor.path), ...composersOf("whole", () => true).map((c) => c.place)]);
  for (const path of whole) if (!shown.has(path) && wholeHtml(path)) add(path, wholeHtml(path));
  for (const t of S.rv.threads) if (t.anchor && !isWhole(t.anchor)) add(t.anchor.path, threadHtml(t, true));
  for (const d of S.rv.drafts) {
    if (d.kind === "thread" && !isWhole(d.anchor)) add(d.anchor.path, draftThreadHtml(d));
    if (d.kind === "edit") add(d.path, "");
  }
  for (const e of S.rv.edits) if (e.state === "pending") add(e.path, "");
  for (const c of S.comp.values()) if (c.kind === "comment" && c.place != null) add(c.place, itemHtml({ kind: "composer", c }));
  for (const c of S.comp.values()) if (c.kind === "file") add(c.path, `<div class="thread editcard draft" data-cd="kept-editor" data-key="${esc(c.key)}"><div class="th-head static"><span class="lbl lbl-draft">Not saved</span><span class="th-note">An edit of the whole file at <code>${esc(short(c.commit))}</code>, open in an editor</span><span class="grow"></span><button type="button" class="btn xs" data-act="edit-file" data-path="${esc(c.path)}">Continue editing</button><button type="button" class="btn xs danger" data-act="editor-cancel" data-key="${esc(c.key)}">Cancel</button></div></div>`);
  for (const d of S.rv.drafts) if (d.kind === "withdraw") add(editOf(d.edit).path, "");
  if (!paths.size) return "";
  const parts = Array.from(paths, ([path, html]) => `<div class="unplaced-cap">${esc(path)}</div>${html.join("")}`);
  const heading = S.rv.head && S.rv.mergeBase ? "Threads and edits on files that are not at the head of the branch" : "Threads and edits, while there are no changes to show";
  return `<section class="card stray"><header class="card-head"><span class="path">${heading}</span></header><div class="card-body"><div class="unplaced">${parts.join("")}</div></div></section>`;
}

// Rule 122: the place of a file's threads on the file as a whole in the body, its card or the card of files with no
// card, drawn again where what it shows of them changed, as when the read only view of the file opens or closes.
function placeWhole(path) {
  if (S.tab !== "files" || path == null) return;
  const i = fileIndex(path);
  if (i >= 0) {
    const card = document.getElementById(`card-${i}`);
    if (card && !!card.querySelector(".card-body > [data-cd=whole-items]") !== !!wholeHtml(path)) fillCard(i);
    return;
  }
  const stray = document.querySelector("#body .card.stray");
  const html = strayHtml();
  if (stray) stray.outerHTML = html;
  else if (html) {
    const end = document.querySelector("#body .cards-end");
    if (end) end.insertAdjacentHTML("beforebegin", html);
    else document.querySelector("#body .cards").insertAdjacentHTML("beforeend", html);
  }
}

const NO_CHANGES = '<p class="notice" data-cd="no-changes">The branch changes no files.</p>';

// Rule 137: with no card the tree still stands while it is offered, beside the words that say why there is none.
function renderFiles() {
  const body = document.getElementById("body");
  if (!S.files.length && !treeOffered()) {
    body.innerHTML = `<div class="ov">${topHtml()}<div class="ov-grid">${missingSpanHtml() || NO_CHANGES}</div><div class="cards">${strayHtml()}</div></div>`;
    return;
  }
  const none = S.rv.files.length ? "" : NO_CHANGES;
  const old = document.getElementById("tree");
  const kept = old ? treeKept(old) : null;
  foldByMarks();
  body.innerHTML = `<div class="files"><aside class="tree${S.treeOpen ? "" : " hidden"}" id="tree"></aside><div class="col" id="col">${topHtml()}<div class="cards">${none}${S.files.map((f, i) => `<section class="card" id="card-${i}" data-cd="file" data-path="${esc(f.path)}"></section>`).join("")}${strayHtml()}<div class="cards-end">End of the changes</div></div></div></div>`;
  renderTree(kept);
  // The bars are fitted once every card is drawn, when the column has the width that the cards leave it.
  filling = true;
  try {
    S.files.forEach((f, i) => fillCard(i));
  } finally {
    filling = false;
  }
  const col = document.getElementById("col");
  fitBars(Array.from(col.querySelectorAll("[data-cd=file-bar]")));
  watchCol(col);
  col.addEventListener("scroll", onColScroll, { passive: true });
  showInView();
  // Whether the column moved since v is judged once a redraw has put the reader's place back.
  onColScroll();
}

let filling = false;

function onColScroll() {
  if (S.colRaf) return;
  S.colRaf = requestAnimationFrame(() => {
    S.colRaf = 0;
    checkFollow();
    showInView();
  });
}

// A badge shows, of the threads it stands for, the one that comes first in the split's source, opened, below the
// first of the lines it is on.
function showFromBadge(el) {
  const card = el.closest("[data-cd=file]");
  const source = () => card.querySelector("[data-cd=split-source]");
  let item = source() && source().querySelector(el.dataset.items);
  if (!item) return;
  const t = item.dataset.thread ? threadById(item.dataset.thread) : null;
  if (t && item.classList.contains("collapsed")) {
    S.threadOpen.set(t.id, true);
    fillCard(fileIndex(card.dataset.path));
    item = source().querySelector(`[data-cd=thread][data-thread="${t.id}"]`);
  }
  const on = t || draftById(item.dataset.draft);
  const at = on && on.anchor.side === "new" && on.place;
  reveal(item, at && source().querySelector(`[data-new="${at.startLine}"]`));
}

function setFile(key, el) {
  S[key].set(el.dataset.path, el.dataset.val);
  fillCard(fileIndex(el.dataset.path));
}
