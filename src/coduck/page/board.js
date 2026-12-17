// The board of a project, in two layouts on the same data: In order, the project's issues in their order with the
// children of each nested under it, and By state, a column for each state chosen with a card for each issue the
// project names itself. Its filters (Open, All and the State menu as one, Only blocked, Labels) and its layout live
// in the address; folds, Accept and Add issue act on it one write at a time. Rows and cards can be checked, for the
// actions on many; a row moves within its own list by its grip or by Shift+J and Shift+K, a card dropped on a column
// takes its state, and Accept all accepts every proposed issue; each of these is one commit with its Undo.
// Takes esc and plural from state.js, the requests from things.js, the pieces and the commit of many changes from
// ui.js, the bar and the actions on the rows checked from listbar.js, the marks of open threads from comments.js and
// record from way.js. Offers readBoard, boardQuery, setBoard, wireBoard, boardHtml, boardKey, onlyBlocked,
// boardOrigin, landBoard, boardNames and moreMark.
import { esc, plural } from "./state.js";
import { rows, set, add, create, change, drawn, href, pathOf, idOf } from "./things.js";
import { failed, wrote, commit, pending, inTurn, look, productField, closesOwn, problemsMark, IC, ISSUE_STATES, OPEN_STATES, MEANS, isOpen, pill, chip, dot, num, issueRow, empty, help, finder, dialog, toast, nameHint, formError, on, productWords } from "./ui.js";
import { listBar, step, rowCheck, selectAll, toggleCheck, stateAction, labelAction, projectAction } from "./listbar.js";
import { threadMarks } from "./comments.js";
import { record } from "./way.js";

export { readBoard, boardQuery, setBoard, wireBoard, boardHtml, boardKey, onlyBlocked, boardOrigin, landBoard, boardNames, moreMark };

const NO_STATE = "No state is chosen, so the board has no column. Choose Open, All or a state under State.";
const HOW_ORDER = "The order is the project's <code>issues</code>, and under a parent that issue's <code>children</code>. Drag a row by its grip at its right, or press Shift+J or Shift+K on it, to move it within its own list: that writes the project or the parent, never the issue itself. A row that stands in the place of an issue says why: a name that leads nowhere, an issue shown above, or where a loop closes.";
const HOW_STATE = "A card for each issue the project names, with its children as a count; In order shows them under it. Drag a card to a column to give it that state, in the issue's file. The closed states share one column, a part for each.";

const GRIP = '<svg class="ic" width="10" height="14" viewBox="0 0 10 16" fill="currentColor" aria-hidden="true"><circle cx="3" cy="4" r="1.3"/><circle cx="7" cy="4" r="1.3"/><circle cx="3" cy="8" r="1.3"/><circle cx="7" cy="8" r="1.3"/><circle cx="3" cy="12" r="1.3"/><circle cx="7" cy="12" r="1.3"/></svg>';

let root = null;
let redraw = () => {};
let project = null;
let byName = new Map();
let offered = new Map();
let products = [];
let projects = [];
let talks = {};
// Rule 240: the open reviews each issue's name stands in, newest activity first.
let reviewsOf = new Map();
// readBoard fills it when a project mounts.
const f = { layout: "order", states: [], blocked: false, labels: [] };
const folded = new Set();
let cur = null;

const sameSet = (a, b) => a.length === b.length && a.every((x) => b.includes(x));
// Open and All are two views of the State menu: Open is the states that are not closed, All is every state.
const stateView = () => (sameSet(f.states, OPEN_STATES) ? "open" : sameSet(f.states, ISSUE_STATES) ? "all" : null);
const setStates = (list) => (f.states = ISSUE_STATES.filter((s) => list.includes(s)));
const filtering = () => stateView() === null || f.blocked || f.labels.length > 0;

// The address names the states chosen by hand; Open, the default, needs nothing, All is state=all and none at all
// is state=none.
function readBoard(p) {
  f.layout = p.get("layout") === "state" ? "state" : "order";
  const vals = p.getAll("state").map((v) => v.replace(/-/g, " "));
  if (!vals.length) setStates(OPEN_STATES);
  else if (vals.includes("all")) setStates(ISSUE_STATES);
  else if (vals.includes("none")) setStates([]);
  else setStates(vals);
  if (vals.length && !vals.includes("none") && !f.states.length) setStates(OPEN_STATES);
  f.blocked = p.get("blocked") === "1";
  f.labels = [...new Set(p.getAll("label").filter(Boolean))];
}

function boardQuery(q) {
  if (f.layout === "state") q.set("layout", "state");
  const view = stateView();
  if (view === "all") q.set("state", "all");
  else if (!f.states.length) q.set("state", "none");
  else if (!view) for (const s of f.states) q.append("state", s);
  if (f.blocked) q.set("blocked", "1");
  for (const l of f.labels) q.append("label", l);
}

// o: project (its view), issues (the issue rows), products (the product rows), projects (the project rows), marks
// (what GET /api/comments counts for each issue, by name), reviews (the entries of the listing).
function setBoard(o) {
  project = o.project;
  talks = o.marks || {};
  byName = new Map(o.issues.map((r) => [r.name, r]));
  products = o.products.filter((r) => !r.unreadable);
  projects = o.projects || [];
  offered = new Map(products.map((r) => [r.name, r.labels]));
  reviewsOf = new Map();
  const at = (r) => new Date(r.activity).getTime();
  for (const r of (o.reviews || []).filter((x) => !x.refused && x.state === "open").sort((a, b) => at(b) - at(a))) {
    for (const issue of r.partOf.issues) reviewsOf.set(issue, [...(reviewsOf.get(issue) || []), r]);
  }
}

// The names of the board's issues in its order, each once.
const boardNames = () => [...model().walked.keys()];

// "+N" after the two a line shows, the others named in its title.
const moreMark = (others) => (others.length ? `<span class="ck-more" data-cd="more" data-n="${others.length}" title="${esc(others.join("; "))}">+${others.length}</span>` : "");
const named = (r) => `${r.name}: ${r.title}`;

function issueReviews(name) {
  const list = reviewsOf.get(name) || [];
  if (!list.length) return "";
  return `<span class="board-reviews" data-cd="issue-reviews" data-n="${list.length}">${list.slice(0, 2).map(chip.reviewLink).join("")}${moreMark(list.slice(2).map(named))}</span>`;
}

function reviewsMark(name) {
  const list = reviewsOf.get(name) || [];
  if (!list.length) return "";
  return `<span class="ck-mark" data-cd="reviews-mark" data-n="${list.length}" title="${esc(list.map(named).join("; "))}">${IC.review}${plural(list.length, "open review")}</span>`;
}

function onlyBlocked() {
  f.blocked = true;
}

// Rule 193: the issues as they stand in the layout shown, In order down the rows with folded children left out, By
// state column by column.
function boardOrigin() {
  const hook = f.layout === "order" ? "board-row" : "board-card";
  return { label: `${project.title}: board`, kind: "issue", rows: [...root.querySelectorAll(`[data-cd=${hook}]`)].map((x) => x.dataset.name) };
}

// Rule 197: the cursor on the issue the way back left, when the board shows it.
function landBoard(name) {
  cur = name;
}

// ==== what the board shows

// What a row of the server's board is: an issue, or what stands in its place.
const kindOf = (r) => (r.missing ? "missing" : r.loop ? "loop" : r.repeat ? "repeat" : r.unreadable ? "unreadable" : "issue");
// The issue's own row where the page holds it, which counts its blockers and children, else the board's row.
const full = (r) => byName.get(r.name) || r;

// A name that leads nowhere, where a loop closes, an issue shown above and a file that cannot be read have no state
// and no labels: they stand through every choice of states, and drop out when only blocked or a label is asked.
const standsShow = () => !f.blocked && !f.labels.length && f.states.length > 0;
function passes(r, skip) {
  if (skip !== "state" && !f.states.includes(r.state)) return false;
  if (skip !== "blocked" && f.blocked && !(isOpen(r.state) && r.blocked)) return false;
  if (skip !== "labels" && !f.labels.every((l) => r.labels.includes(l))) return false;
  return true;
}

// Each issue of the board once, at the first place it shows with its children.
function model() {
  const top = project.board || [];
  const walked = new Map();
  const visit = (list) => {
    for (const r of list) {
      if (kindOf(r) === "issue" && !walked.has(r.name)) walked.set(r.name, r);
      visit(r.children || []);
    }
  };
  visit(top);
  return { top, walked };
}

function openOf(r, m) {
  if (r.openChildren != null) return r.openChildren;
  const w = m.walked.get(r.name);
  return w ? w.children.filter((c) => c.open).length : 0;
}

// The rows In order. A row that does not match still shows, dimmed, when an issue under it does, so that the
// nesting stays readable; what stands in the place of an issue never makes its parent show. unfolded gives the rows
// under a folded one too, as the filters let them through.
function layoutRows(list, depth, parent, unfolded) {
  const out = [];
  for (const r of list) {
    const kind = kindOf(r);
    if (kind !== "issue") {
      if (standsShow()) out.push({ r, kind, depth, parent, stand: true });
      continue;
    }
    const row = full(r);
    const kids = (r.children || []).length;
    const inner = kids ? layoutRows(r.children, depth + 1, r.name, unfolded) : [];
    const self = passes(row);
    if (!self && !inner.some((e) => !e.stand)) continue;
    const shut = kids > 0 && folded.has(r.name);
    out.push({ r: row, kind, depth, parent, dim: !self, kids, folded: shut });
    if (!shut || unfolded) out.push(...inner);
  }
  return out;
}

// The cards By state in the order of their columns, the open states first and then the parts of Closed.
function cardsOf(m) {
  const cards = m.top.filter((r) => !r.missing && !r.unreadable).map(full).filter((r) => passes(r));
  const states = [...OPEN_STATES, ...ISSUE_STATES.filter((s) => !isOpen(s))].filter((s) => f.states.includes(s));
  return states.flatMap((s) => cards.filter((r) => r.state === s));
}

// What the boxes of the board check: every row that shows, a dimmed one too, and a row under a folded one, in their
// order; Select all leaves the dimmed ones out, since they show only for a row under them.
function selectOf(m) {
  if (f.layout !== "order") {
    const names = cardsOf(m).map((r) => r.name);
    return { rows: names, all: names };
  }
  const shown = f.states.length ? layoutRows(m.top, 0, null, true).filter((e) => !e.stand) : [];
  return { rows: shown.map((e) => e.r.name), all: shown.filter((e) => !e.dim).map((e) => e.r.name) };
}

// The actions on the issues checked: their state, their labels, and the projects that name them.
function actions(names) {
  const list = names.map((n) => byName.get(n)).filter((r) => r && !r.unreadable);
  const offers = [...new Set(list.flatMap((r) => offeredOf(r) || []))];
  const known = [...new Set([...byName.values()].flatMap((r) => r.labels || []))];
  return [stateAction(list), labelAction(list, { offered: offers, known }), projectAction(list, { projects })];
}

// The proposed issues the board shows under its filters, whatever the layout, children included, in its order.
const proposedOf = (m) => [...m.walked.values()].map(full).filter((r) => r.state === "proposed" && passes(r));

const productName = (r) => (r.product ? r.product.name : null);
const differs = (r) => productName(r) !== productName(project);
const offeredOf = (r) => offered.get(productName(r));
const inboxMark = (r) => (r.state === "inbox" ? `<a class="ck-mark board-inbox" href="${esc(href("inbox", null, { issue: r.name }))}" title="Its state is inbox, so it is in the inbox too, until triage gives it todo or cancelled">${IC.inbox}also in the inbox</a>` : "");
const acceptButton = (r) => (r.state === "proposed" ? `<button type="button" class="btn xs board-accept" data-cd="accept" data-do="accept" data-name="${esc(r.name)}" title="Accept it: give it the state todo, accepted and not started (a)">${IC.check}Accept</button>` : "");
const current = (name) => (cur === name ? ' aria-current="true"' : "");

function standHtml(r, kind, depth) {
  const pad = depth ? ` style="margin-left:${depth * 24}px"` : "";
  const ref = () => chip.issue({ name: r.name, title: r.title, state: r.state, unreadable: r.unreadable });
  if (kind === "missing") return `<div class="ck-row board-stand bad"${pad}>${IC.alert}<span><code>${esc(r.name)}</code> is the name of no issue. It stays in the file as written.</span></div>`;
  if (kind === "loop") return `<div class="ck-row board-stand loop"${pad}>${IC.loop}<span>The loop closes here: ${ref()} is above, and is named again as a part of itself.</span></div>`;
  if (kind === "repeat") return `<div class="ck-row board-stand again"${pad}>${ref()}<span>is shown above; a board shows each issue once.</span></div>`;
  return `<div class="ck-row board-stand bad"${pad}>${ref()}<span>CoDuck cannot read its file, so the board shows none of its fields and none of its children.</span></div>`;
}

function stand(r, kind, depth, parent) {
  return `<div class="board-node" data-cd="board-stand" data-name="${esc(r.name)}" data-depth="${depth}" data-parent="${esc(parent || "")}" data-why="${kind}">${standHtml(r, kind, depth)}</div>`;
}

function orderRow(e, m) {
  if (e.stand) return stand(e.r, e.kind, e.depth, e.parent);
  const r = e.r;
  const fold = e.kids ? `<button type="button" class="board-fold" data-cd="board-fold" data-do="board-fold" data-name="${esc(r.name)}" aria-expanded="${!e.folded}" title="${e.folded ? "Unfold" : "Fold"} its ${plural(e.kids, "child", "children")} (Left and Right)">${e.folded ? IC.right : IC.down}</button>` : '<span class="board-fold-gap"></span>';
  const meta = `${issueReviews(r.name)}${inboxMark(r)}${threadMarks(talks[r.name])}${e.folded ? `<span class="ck-mark board-folded" data-cd="board-folded">${plural(e.kids, "child", "children")} folded</span>` : ""}`;
  const where = e.parent ? `the children of ${idOf(e.parent)}` : "the project's issues";
  const grip = `<span class="board-grip" data-cd="board-grip" data-name="${esc(r.name)}" draggable="true" title="Drag to reorder within ${esc(where)}">${GRIP}</span>`;
  const shown = issueRow(r, { state: "menu", product: differs(r) ? undefined : false, partOf: false, time: false, offered: offeredOf(r), openChildren: openOf(r, m), lead: `${rowCheck("board", r.name)}${fold}`, side: `${acceptButton(r)}${grip}`, meta, depth: e.depth, cls: "board-irow" });
  const dim = e.dim ? ' data-dim="1" title="Does not match the filters, and shows because a row under it does"' : "";
  return `<div class="board-node${e.dim ? " dim" : ""}" data-cd="board-row" data-do="board-open" data-name="${esc(r.name)}" data-depth="${e.depth}" data-parent="${esc(e.parent || "")}"${dim}${current(r.name)}>${shown}</div>`;
}

function card(r, m) {
  const marks = [];
  if (r.blocked) marks.push(`<span class="ck-mark blocked" data-cd="blocked-mark" title="An issue it names in blocked-by is open">${IC.block}${r.blockers != null ? `Blocked by ${r.blockers}` : "Blocked"}</span>`);
  if (r.childCount) {
    const open = openOf(r, m);
    marks.push(`<span class="ck-mark" data-cd="children-mark" title="Issues that are a part of this one; In order shows them under it">${IC.tree}${plural(r.childCount, "child", "children")}${open ? `, ${open} open` : ""}</span>`);
  }
  const inbox = inboxMark(r);
  if (inbox) marks.push(inbox);
  const talk = threadMarks(talks[r.name]);
  if (talk) marks.push(talk);
  const reviews = reviewsMark(r.name);
  if (reviews) marks.push(reviews);
  const problems = problemsMark(r);
  if (problems) marks.push(problems);
  const labels = r.labels.length ? `<div class="board-card-l">${chip.labels(r.labels, { max: 3, offered: offeredOf(r) })}</div>` : "";
  const foot = acceptButton(r);
  const cls = ["board-card", isOpen(r.state) ? "" : "closed", r.state === "proposed" ? "proposed" : ""].filter(Boolean).join(" ");
  return `<div class="${cls}" data-cd="board-card" data-do="board-open" data-name="${esc(r.name)}" data-keep="card:${esc(r.name)}" draggable="true"${current(r.name)}>
    <div class="board-card-top">${rowCheck("board", r.name)}${pill.issue(r.state, { menu: r.name })}${differs(r) ? chip.product(r.product, { link: false }) : ""}</div>
    <div class="ck-tl board-card-tl"><a class="board-card-t" data-cd="row-title" href="${esc(href("issue", r.name))}" draggable="false" title="${esc(r.title)}">${esc(r.title)}</a>${num(r.name)}</div>
    ${marks.length ? `<div class="board-card-m">${marks.join("")}</div>` : ""}${labels}${foot ? `<div class="board-card-f">${foot}</div>` : ""}
  </div>`;
}

function stateBoard(m) {
  const strays = standsShow() ? m.top.filter((r) => r.missing || r.unreadable) : [];
  const cards = m.top.filter((r) => !r.missing && !r.unreadable).map(full).filter((r) => passes(r));
  const drop = (list, s) => `<div class="board-drop">${list.map((r) => card(r, m)).join("") || `<p class="board-drop-e">${s === "inbox" ? "None waits for triage" : "None"}</p>`}</div>`;
  const cols = OPEN_STATES.filter((s) => f.states.includes(s)).map((s) => {
    const list = cards.filter((r) => r.state === s);
    return `<div class="board-col" data-cd="board-col" data-col="${esc(s)}" data-n="${list.length}"><div class="board-col-h">${pill.plain(s)}<span class="cnt">${list.length}</span></div><p class="board-col-m">${esc(MEANS[s])}</p>${drop(list, s)}</div>`;
  });
  const closed = ISSUE_STATES.filter((s) => !isOpen(s) && f.states.includes(s));
  if (closed.length) {
    const zones = closed.map((s) => {
      const list = cards.filter((r) => r.state === s);
      return `<div class="board-zone" data-cd="board-zone" data-state="${esc(s)}" data-n="${list.length}"><div class="board-zone-h">${pill.plain(s)}<span class="cnt">${list.length}</span></div>${drop(list, s)}</div>`;
    });
    const n = cards.filter((r) => closed.includes(r.state)).length;
    const note = closed.length > 1 ? "Complete or cancelled" : `${closed[0][0].toUpperCase()}${closed[0].slice(1)} only`;
    cols.push(`<div class="board-col closed" data-cd="board-col" data-col="closed" data-n="${n}"><div class="board-col-h"><span class="board-col-t">Closed</span><span class="cnt">${n}</span></div><p class="board-col-m">${esc(note)}</p>${zones.join("")}</div>`);
  }
  const strip = strays.length ? `<div class="board-strays" data-cd="board-strays">${strays.map((r) => stand(r, kindOf(r), 0, "")).join("")}</div>` : "";
  return `${strip}${cols.length ? `<div class="board-cols">${cols.join("")}</div>` : empty(NO_STATE)}`;
}

// The bar of the board: Open and All, Only blocked, Labels and State. Every count is of the distinct issues on the
// board, children included, through the other filters.
function barHtml(m) {
  const list = [...m.walked.values()].map(full);
  const n = (skip, test) => list.filter((r) => passes(r, skip) && test(r)).length;
  const byLabel = new Map();
  for (const r of list.filter((x) => passes(x, "labels"))) for (const l of r.labels) byLabel.set(l, (byLabel.get(l) || 0) + 1);
  for (const l of f.labels) if (!byLabel.has(l)) byLabel.set(l, 0);
  const view = stateView();
  const stateText = view ? { text: "State", on: false } : f.states.length ? {} : { text: 'State <span class="ck-lmenu-n">0</span>', on: true };
  return listBar({
    id: "board",
    select: { ...selectOf(m), actions, onSelect: () => redraw() },
    states: [
      { value: "open", label: "Open", n: n("state", (r) => isOpen(r.state)), icon: IC.issue },
      { value: "all", label: "All", n: n("state", () => true) },
    ],
    state: view,
    toggles: [{ id: "blocked", label: "Only blocked", n: n("blocked", (r) => isOpen(r.state) && r.blocked), on: f.blocked, icon: IC.block, title: "Show only the open issues that an open issue blocks" }],
    menus: [
      { id: "labels", label: "Labels", multi: true, placeholder: "Filter labels", choices: [...byLabel.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([l, k]) => ({ value: l, label: l, n: k })), chosen: f.labels },
      {
        id: "state",
        label: "State",
        title: "The states the board shows; Open and All choose them too",
        multi: true,
        placeholder: "Filter states",
        choices: ISSUE_STATES.map((s) => ({ value: s, label: s, n: n("state", (r) => r.state === s), html: `<i class="ck-dot ${look(s)}"></i>${esc(s)}` })),
        chosen: f.states,
        def: OPEN_STATES,
        ...stateText,
      },
    ],
    onState(v) {
      setStates(v === "all" ? ISSUE_STATES : OPEN_STATES);
      redraw();
    },
    onToggle(id, isOn) {
      if (id === "blocked") f.blocked = isOn;
      redraw();
    },
    onMenu(id, values) {
      if (id === "labels") f.labels = values;
      else if (id === "state") setStates(values);
      redraw();
    },
  });
}

function boardHtml() {
  const m = model();
  const order = f.layout === "order";
  const parents = [...m.walked.values()].filter((r) => r.children.length);
  const allFolded = parents.length > 0 && parents.every((r) => folded.has(r.name));
  const layout = (value, label, title) => `<button type="button" class="${f.layout === value ? "on" : ""}" data-cd="board-layout" data-do="board-layout" data-layout="${value}" aria-pressed="${f.layout === value}" title="${title}">${label}</button>`;
  const proposed = proposedOf(m).length;
  const acceptAll = proposed ? `<button type="button" class="btn sm" data-cd="accept-all" data-do="accept-all" data-n="${proposed}" title="Give each proposed issue on the board the state todo, in one commit">${IC.check}${proposed === 1 ? "Accept the proposed one" : `Accept all ${proposed} proposed`}</button>` : "";
  const tools = `<div class="board-tools">
    <div class="seg" role="group" aria-label="Layout">${layout("order", "In order", "The project's issues in their order, children under their parent (v)")}${layout("state", "By state", "A column for each state; a card dropped on a column takes its state (v)")}</div>${help(order ? HOW_ORDER : HOW_STATE, "About the board")}
    ${order && parents.length ? `<button type="button" class="btn sm ghost" data-cd="board-fold-all" data-do="board-fold-all">${allFolded ? "Unfold all" : "Fold all"}</button>` : ""}
    <span class="grow"></span>
    ${acceptAll}<button type="button" class="btn primary sm" data-cd="add-issue" data-do="add-issue" title="Add an issue of any product, or make a new one (n)">${IC.plus}Add issue</button>
  </div>`;
  if (!m.top.length) {
    selectAll("board", { rows: [], all: [], actions, onSelect: () => redraw() });
    return `${tools}<div class="board-empty">${empty("The project names no issues yet.", "Add an existing issue of any product, or make a new one: a new one is created as proposed, shows here marked so, and never in the inbox.")}<button type="button" class="btn primary sm" data-cd="add-issue" data-do="add-issue">${IC.plus}Add issue</button></div>`;
  }
  const filt = filtering() ? `<p class="board-filtered" data-cd="filtered">The board is filtered.${order && f.states.length ? " A dimmed row does not match, and shows because a row under it does." : ""}<button type="button" class="btn xs" data-cd="clear-filters" data-do="clear-filters">Clear the filters</button></p>` : "";
  if (!order) return `${tools}${filt}<div class="ck-lcard board-list">${barHtml(m)}</div>${stateBoard(m)}`;
  const shown = f.states.length ? layoutRows(m.top, 0, null) : [];
  const body = !f.states.length ? empty(NO_STATE) : shown.length ? `<div class="board-order">${shown.map((e) => orderRow(e, m)).join("")}</div>` : empty("No issue on the board matches the filters.");
  return `${tools}${filt}<div class="ck-lcard board-list">${barHtml(m)}${body}</div>`;
}

// ==== what the board does

// Every proposed issue the board shows under its filters becomes todo, in the board's order, in one commit.
function acceptAll() {
  if (pending()) return null;
  const list = proposedOf(model());
  return inTurn(
    commit(
      list.map((r) => change.set("issue", r.name, "state", "todo", "proposed")),
      { what: (done) => `state proposed becomes todo${done.length > 1 ? ` on ${plural(done.length, "issue")}` : ""}` },
    ),
  );
}

// The names of a list of the board as the files hold it: the project's issues, or the children of the parent.
function listOf(parent) {
  if (!parent) return (project.board || []).map((r) => r.name);
  const w = model().walked.get(parent);
  return w ? w.children.map((r) => r.name) : [];
}

// An item of a list moved next to another item of the same list, before it or after it; a move that leaves it
// where it stands writes nothing. One move, drop or pick at a time, until the board shows what it wrote, so that
// the next acts on the board as the one before left it.
function moveTo(name, parent, to, after) {
  if (pending()) return null;
  const list = listOf(parent);
  const rest = list.filter((x) => x !== name);
  const at = rest.indexOf(to);
  if (at < 0 || !list.includes(name)) return null;
  const before = after ? rest[at + 1] : to;
  const next = [...rest];
  next.splice(after ? at + 1 : at, 0, name);
  if (next.join("\n") === list.join("\n")) return null;
  const one = parent ? change.move("issue", parent, "children", name, before) : change.move("project", project.name, "issues", name, before);
  return inTurn(commit([one], { what: () => `${one.field} moves ${esc(name)} ${before == null ? "to the end" : `before ${esc(before)}`}` }));
}

// Shift+J and Shift+K: the row past the next or the previous item of its list that the board shows.
function shift(at, by) {
  if (pending()) return null;
  const parent = at.dataset.parent || "";
  const shown = [...root.querySelectorAll("[data-cd=board-row], [data-cd=board-stand]")].filter((x) => (x.dataset.parent || "") === parent).map((x) => x.dataset.name);
  const next = shown[shown.indexOf(at.dataset.name) + by];
  if (next == null) return toast(by > 0 ? "It is the last of its list already." : "It is the first of its list already.");
  return moveTo(at.dataset.name, parent, next, by > 0);
}

// A card dropped on a column takes its state, over the state it had when its drag began, so that another writer's
// change of it during the drag refuses the drop.
function dropOn(name, state, from) {
  if (pending() || !state || from == null || from === state) return null;
  return inTurn(commit([change.set("issue", name, "state", state, from)], { what: () => `state ${esc(from)} becomes ${esc(state)}` }));
}

// What a drag is over: for a card, the column or the part of Closed that takes it (all of Closed when it has one
// part); for a row, another row or what stands in the place of one of its own list, and whether it goes after it.
function dropAt(e, drag) {
  const t = e.target.closest ? e.target : e.target.parentElement;
  if (!t) return null;
  if (drag.card) {
    const zone = t.closest("[data-cd=board-zone]");
    if (zone) return { el: zone, state: zone.dataset.state };
    const col = t.closest("[data-cd=board-col]");
    if (!col) return null;
    if (col.dataset.col !== "closed") return { el: col, state: col.dataset.col };
    const zones = col.querySelectorAll("[data-cd=board-zone]");
    return zones.length === 1 ? { el: col, state: zones[0].dataset.state } : null;
  }
  const row = t.closest("[data-cd=board-row], [data-cd=board-stand]");
  if (!row || (row.dataset.parent || "") !== drag.parent || row.dataset.name === drag.name) return null;
  const box = row.getBoundingClientRect();
  return { el: row, name: row.dataset.name, after: e.clientY > box.top + box.height / 2 };
}

// The drags of the board: a row by its grip, a card anywhere but on its controls. A drag keeps what it took and
// the state the card had when it began, through a redraw. It ends wherever it ends, and every drag the board starts
// starts clean; a redraw can replace the node a drag took, whose own end then reaches nothing, so a drag counts as
// the board's only while what it carries says so, and a drop the board did not start writes nothing. A drag ends
// without a click, so that one that ends on the card or the row it took opens nothing.
const DRAGGED = "application/x-coduck-board";
let dragging = null;
let pressed = null;
let dragEnded = 0;
const ours = (e) => !!dragging && !!e.dataTransfer && [...e.dataTransfer.types].includes(DRAGGED);
function wireDrags(el) {
  if (el.dataset.drags) return;
  el.dataset.drags = "1";
  const unmark = () => {
    for (const x of el.querySelectorAll(".drop-before, .drop-after, .drop-on, .dragging")) x.classList.remove("drop-before", "drop-after", "drop-on", "dragging");
  };
  const end = () => {
    if (dragging) dragEnded = Date.now();
    dragging = null;
    unmark();
  };
  el.addEventListener("mousedown", (e) => (pressed = e.target), true);
  el.addEventListener("dragstart", (e) => {
    end();
    const grip = e.target.closest && e.target.closest("[data-cd=board-grip]");
    const node = grip ? grip.closest("[data-cd=board-row]") : e.target.closest && e.target.closest("[data-cd=board-card]");
    if (!node) return;
    if (!grip && pressed && pressed.closest && pressed.closest("a, button, input, select, textarea, [role=link]")) {
      e.preventDefault();
      return;
    }
    const r = byName.get(node.dataset.name);
    dragging = { name: node.dataset.name, parent: node.dataset.parent || "", card: !grip, state: r ? r.state : null };
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData(DRAGGED, node.dataset.name);
    e.dataTransfer.setData("text/plain", node.dataset.name);
    if (grip) e.dataTransfer.setDragImage(node, 24, 18);
    node.classList.add("dragging");
  });
  el.addEventListener("dragover", (e) => {
    if (!ours(e)) return;
    for (const x of el.querySelectorAll(".drop-before, .drop-after, .drop-on")) x.classList.remove("drop-before", "drop-after", "drop-on");
    const at = dropAt(e, dragging);
    if (!at) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = "move";
    at.el.classList.add(dragging.card ? "drop-on" : at.after ? "drop-after" : "drop-before");
  });
  el.addEventListener("drop", (e) => {
    if (!ours(e)) return;
    const d = dragging;
    const at = dropAt(e, d);
    end();
    if (!at) return;
    e.preventDefault();
    if (d.card) dropOn(d.name, at.state, d.state);
    else moveTo(d.name, d.parent, at.name, at.after);
  });
  document.addEventListener("dragend", end);
  document.addEventListener("drop", end);
}

// Accept, by its button or by a, takes the one turn of the board's writes until the board shows it, as a move does,
// so that a pick meanwhile acts on nothing it has not drawn.
function accept(name) {
  if (pending()) return null;
  const r = byName.get(name);
  if (!r || r.state !== "proposed") {
    toast(`Only a proposed issue is accepted; this one is ${esc(r ? r.state || "a file CoDuck cannot read" : "gone")}.`);
    return null;
  }
  return inTurn(
    set("issue", name, "state", "todo").then(
      () => drawn().then(() => wrote("issue", name, "state proposed becomes todo")),
      failed,
    ),
  );
}

async function addIssue(anchor) {
  if (closesOwn(anchor, "add-issue")) return;
  let list;
  try {
    list = await rows("issue");
  } catch (err) {
    return failed(err);
  }
  const at = anchor && anchor.isConnected ? anchor : root.querySelector("[data-cd=add-issue]");
  if (!at || !project) return;
  const own = new Set((project.board || []).map((r) => r.name));
  const walked = model().walked;
  const items = list
    .filter((r) => !r.unreadable && !own.has(r.name))
    .map((r) => ({
      value: r.name,
      words: `${r.name} ${r.title}`,
      html: `${dot(r.state)}<span class="t">${esc(r.title)}</span>${num(r.name)}<span class="muted-sm board-fi">${walked.has(r.name) ? "on the board under a parent" : esc(productWords(r.product))}</span>`,
    }));
  finder(at, {
    id: "add-issue",
    caption: "Find an issue of any product, or type the title of a new one. The project's issues gain it at the end.",
    placeholder: "Find an issue, or type a new title",
    items,
    cls: "ck-pick-issue",
    create: (q) => `<span class="t">New issue: <b>${esc(q)}</b></span><span class="muted-sm board-fi">created as proposed</span>`,
    onPick: (value, made) => (made ? newIssue(value) : addOne(value)),
  });
}

function addOne(name) {
  const into = project.name;
  add("project", into, "issues", [name]).then(() => {
    cur = name;
    wrote("project", into, `issues gains ${esc(name)}; the issue's own file does not change`);
  }, failed);
}

function newIssue(title) {
  const into = project.name;
  const mine = productName(project);
  const def = products.some((p) => p.name === mine) ? mine : products[0] && products[0].name;
  const known = [...byName.values()];
  dialog({
    id: "project-issue",
    title: "A new issue in this project",
    ok: "Create the issue",
    hint: "Writes the issue's file, and adds its name at the end of the project's issues",
    body: `<label class="ck-field"><span>Title</span><input class="ck-input" data-cd="field" data-field="title" value="${esc(title)}" autocomplete="off"></label>
      <p class="ck-hint board-fhint" data-cd="name-hint"></p>
      ${productField(products, { chosen: def })}
      <p class="ck-hint board-fhint">The project's own product, unless the issue is about another one.</p>
      <label class="ck-field"><span>Text <span class="muted">Markdown, optional</span></span><textarea class="ck-input board-text" data-cd="field" data-field="text" rows="5" placeholder="What is to be done or decided"></textarea></label>
      <p class="ck-hint">It is created as <b>proposed</b>: it shows on this board marked as proposed and never in the inbox, and it is accepted by giving it todo.</p>
      <p class="ck-hint warn" data-cd="ck-error" hidden></p>`,
    onOpen(box) {
      nameHint(box, known);
      box.querySelector("[data-field=title]").focus();
    },
    async onOk(box) {
      const field = (k) => box.querySelector(`[data-field=${k}]`);
      const fail = (words) => formError(box, words);
      const t = field("title").value.trim();
      if (!t) {
        field("title").focus();
        return fail("An issue needs a title.");
      }
      const fields = { title: t, text: field("text").value, state: "proposed", projects: [into] };
      if (field("product").value) fields.product = field("product").value;
      try {
        const made = await create("issue", fields);
        cur = made.name;
        wrote("issue", made.name, `a new issue in the state proposed, and <code>${esc(pathOf("project", into))}</code> names it`);
        return true;
      } catch (err) {
        return fail(err.message);
      }
    },
  });
}

// el is the root of the view; again() draws it anew, keeping the reader's place.
function wireBoard(el, again) {
  root = el;
  redraw = again;
  const click = (fn) => (b, e) => e.type === "click" && fn(b, e);
  on(
    "board-layout",
    click((b) => {
      f.layout = b.dataset.layout === "state" ? "state" : "order";
      redraw();
    }),
  );
  on(
    "board-fold",
    click((b) => {
      const name = b.dataset.name;
      if (folded.has(name)) folded.delete(name);
      else folded.add(name);
      redraw();
    }),
  );
  on(
    "board-fold-all",
    click(() => {
      const parents = [...model().walked.values()].filter((r) => r.children.length).map((r) => r.name);
      const all = parents.every((n) => folded.has(n));
      folded.clear();
      if (!all) for (const n of parents) folded.add(n);
      redraw();
    }),
  );
  on(
    "clear-filters",
    click(() => {
      Object.assign(f, { blocked: false, labels: [] });
      setStates(OPEN_STATES);
      redraw();
    }),
  );
  on(
    "accept",
    click((b) => accept(b.dataset.name)),
  );
  on(
    "accept-all",
    click(() => acceptAll()),
  );
  on(
    "add-issue",
    click((b) => addIssue(b)),
  );
  // The click that may come at the end of a drag opens nothing, and neither does one on a grip.
  on("board-open", (b, e) => {
    if (e.type !== "click" || e.target.closest("a, button, input, select, textarea, [role=link], [data-cd=board-grip]") || Date.now() - dragEnded < 500) return;
    record(boardOrigin());
    location.href = href("issue", b.dataset.name);
  });
  wireDrags(el);
}

// k: the key pressed, or the key of the palette's command.
function boardKey(k) {
  const order = f.layout === "order";
  const list = [...root.querySelectorAll(order ? "[data-cd=board-row]" : "[data-cd=board-card]")];
  const at = list.find((x) => x.getAttribute("aria-current") === "true");
  if (k === "j" || k === "k") {
    const now = step(list, k === "j" ? 1 : -1);
    if (now) cur = now.dataset.name;
    return !!now;
  }
  if (k === "Enter" && at) {
    record(boardOrigin());
    location.href = href("issue", at.dataset.name);
    return true;
  }
  if (k === "s" && at) {
    const b = at.querySelector("[data-cd=issue-state][data-do]");
    if (b) b.click();
    return !!b;
  }
  if (k === "a" && at) {
    accept(at.dataset.name);
    return true;
  }
  if (k === "x" && at) {
    toggleCheck("board", at.dataset.name);
    return true;
  }
  if ((k === "J" || k === "K") && at && order) {
    shift(at, k === "J" ? 1 : -1);
    return true;
  }
  if ((k === "ArrowLeft" || k === "ArrowRight") && at && order) {
    const name = at.dataset.name;
    const parent = !!at.querySelector("[data-cd=board-fold]");
    if (k === "ArrowLeft" && parent && !folded.has(name)) folded.add(name);
    else if (k === "ArrowRight" && parent && folded.has(name)) folded.delete(name);
    else if (k === "ArrowLeft" && at.dataset.parent) cur = at.dataset.parent;
    else return false;
    redraw();
    return true;
  }
  if (k === "n") {
    addIssue(root.querySelector("[data-cd=add-issue]"));
    return true;
  }
  if (k === "v") {
    f.layout = order ? "state" : "order";
    redraw();
    return true;
  }
  return false;
}
