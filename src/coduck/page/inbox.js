// The view Inbox, at /inbox: the issues in the state inbox, of every product, worked through in a list beside the
// issue chosen, with facets that narrow the list and a key for each step of triage. Issues can be checked, and then
// the head of the list offers the actions on them, and the keys of triage act on them, each as one commit.
// Takes esc and plural from state.js, the requests from things.js, the pieces and behaviours from ui.js, the
// search, the address, the counts of the list pattern and the actions on the rows checked from listbar.js, the
// comments of the issue shown from comments.js, the way back from way.js and command from commands.js, which it
// gives its keys as commands of the palette. Offers mount, refresh, keys, key.
import { esc, plural } from "./state.js";
import { rows, view, viewAt, set, add, remove, create, comment, change, readAgain, href, newest } from "./things.js";
import { IC, chip, person, num, nameBox, help, fact, time, problemBox, labelsEditor, renderText, empty, matchesWords, pick, finder, closesOwn, keepFocus, keepPlace, dialog, toast, wrote, unwritten, failed, commit, pending, inTurn, productField, failedRead, readWorked, nameHint, formError, labelsFieldHtml, labelsField, timesNow, on } from "./ui.js";
import { listSearch, listBar, readParams, writeParams, passes, counts, NO_PRODUCT, productKey, rowCheck, selectAll, checked, toggleCheck, clearChecks, openAction, stateAction, labelAction, projectAction, parentAction } from "./listbar.js";
import { commentsFor, wireComments, threadMarks, readMarks } from "./comments.js";
import { record, opens, taken } from "./way.js";
import { command } from "./commands.js";

export { mount, refresh, keys, key };

const keys = {
  title: "Inbox",
  rows: [["j k", "move"], ["x", "select the row"], ["a", "accept"], ["c", "cancel"], ["l", "labels"], ["L", "labels, to remove one"], ["p", "add to a project"], ["m", "add to an issue"], ["o", "open the issue"], ["u", "undo"], ["/", "filter"], ["n", "report an issue"]],
};
const DEFAULTS = { product: "", label: [], by: "", inproject: "", q: "", sort: "newest", group: "on", issue: "" };
const WHYS = ["A duplicate", "Not a defect", "Cannot reproduce", "Not for this product"];
const SHOWN_LABELS = 10;
const GROUP_HEAD = 30;

// The group of the issues under no product is the hook's "", as context-hooks.md has it.
const groupHook = (key) => (key === NO_PRODUCT ? "" : key);
const byOf = (r) => (r.created ? r.created.by : "");
const createdAt = (r) => (r.created ? r.created.at : "");
const inProject = (r) => r.partOf.projects.length > 0;
const TESTS = {
  product: (r, f) => !f.product || productKey(r) === f.product,
  label: (r, f) => f.label.every((l) => r.labels.includes(l)),
  by: (r, f) => !f.by || byOf(r) === f.by,
  inproject: (r, f) => !f.inproject || inProject(r) === (f.inproject === "yes"),
  q: (r, f) => matchesWords(`${r.name} ${r.title}`, f.q),
};

let root = null;
let el = null;
let f = null;
let all = [];
let inbox = new Map();
let every = new Map();
let products = [];
let projects = new Map();
let talks = {};
let order = [];
let before = [];
let loads = 0;
let fetchRows = null;
let drawn = false;
let follow = false;
let named = false;
let allLabels = false;
let shownFor = null;
let shownKey = null;
const folded = new Set();
const opened = new Set();
const undos = [];
// The view of each issue that the preview shows or may show next, with the version it was read at; one of an older
// version stays shown until the newer one is read, so that a change elsewhere does not blank the preview.
const views = new Map();
const asked = new Set();
let viewGen = 0;
// The read of views each issue's comments were last asked for in, and the one whose answer came.
const talked = new Map();
const told = new Map();
let againAt = -1;
// Whether the comments of the issue shown failed at their last read: a run of failures goes on until they answer.
let talkFails = false;

async function mount(r) {
  root = r;
  f = readParams(DEFAULTS);
  if (!["yes", "no"].includes(f.inproject)) f.inproject = "";
  named = new URLSearchParams(location.search).has("issue");
  // Rule 197: the way back shows the issue it left, which the address then names.
  const back = taken();
  if (back && back.kind === "issue") {
    f.issue = back.name;
    named = true;
  }
  follow = true;
  fetchRows = newest(() => Promise.all([rows("issue"), rows("product"), rows("project"), readMarks()]));
  wire();
  inboxCommands();
  opens(root, (link, thing) => (link.matches("[data-cd=open-issue]") && thing.name === f.issue ? origin() : null));
  wireComments(repaintComments);
  root.innerHTML = skeleton();
  const x = (k) => root.querySelector(`[data-f="${k}"]`);
  el = { count: x("count"), done: x("done"), q: root.querySelector("[data-cd=list-search]"), active: x("active"), empty: x("empty"), layout: x("layout"), facets: x("facets"), lhead: x("lhead"), rows: x("rows"), detail: x("detail") };
  el.q.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === "Escape") el.q.blur();
  });
  await reread(false);
}

// The commands of the inbox in the palette, each its key: on the issues checked while some are, else on the issue
// shown.
function inboxCommands() {
  const one = (k, id, title, words, when) => command({ id: `inbox-${id}`, where: "Inbox", title, words, keys: k, when, run: () => keyed(k) });
  const some = () => !!chosen() || checkedRows().length > 0;
  one("a", "accept", "Accept", "triage todo", some);
  one("c", "cancel", "Cancel the issue", "triage reject drop", some);
  one("l", "label", "Add a label", "tag", some);
  one("L", "unlabel", "Take a label away", "tag remove", () => checkedRows().length > 0 || (!!chosen() && chosen().labels.length > 0));
  one("p", "project", "Add to a project", "board", some);
  one("m", "child", "Add to an issue, as a child", "parent", some);
  one("o", "open", "Open the issue", "page", () => !!chosen());
  one("x", "check", "Select the issue shown, or let it go", "check", () => !!chosen());
  one("u", "undo", "Undo the last triage", "back", () => undos.length > 0);
  one("/", "filter", "Filter the inbox", "search find", null);
  one("n", "report", "Report an issue", "new create", null);
}

// Every write by anyone lands here; the rows are read first, so that the redraw itself is one step.
const refresh = () => reread(true);

async function reread(again) {
  const mine = (loads += 1);
  let got = null;
  let failure = null;
  try {
    got = await fetchRows();
  } catch (err) {
    failure = err;
  }
  if (!got && !failure) return;
  if (failure) {
    if (!drawn) {
      el.layout.hidden = true;
      el.empty.hidden = false;
    }
    failedRead(el.empty, failure, drawn);
    // A write that waits for this read keeps waiting: the rows shown are older than it, and the watch reads them
    // again on the next poll.
    return;
  }
  // A refresh of the counts of comments that failed keeps the marks drawn, and says so as a failed read does.
  const marks = got[3];
  if (marks.failure && drawn) failedRead(el.empty, marks.failure, true);
  else if (!marks.failure && !talkFails) readWorked();
  try {
    take(got);
    if (again) {
      viewGen += 1;
      asked.clear();
    }
    // An address that names an issue no longer in the inbox does not become the address of another.
    if (!drawn && !inbox.has(f.issue)) named = false;
    draw();
  } finally {
    // A write that waits for this read goes on even when drawing failed, so that no later action waits for good.
    settle(mine);
  }
}

function take([issues, prods, projs, said]) {
  if (said.marks) talks = said.marks.issues;
  every = new Map(issues.map((r) => [r.name, r]));
  all = issues.filter((r) => !r.unreadable && r.state === "inbox");
  inbox = new Map(all.map((r) => [r.name, r]));
  products = prods;
  projects = new Map(projs.map((r) => [r.name, r]));
}

function skeleton() {
  return `<div class="ck-wrap inbox-wrap">
    <div class="ck-head inbox-head"><h1 data-cd="page-title">Inbox</h1>${help("Accept gives an issue <b>todo</b>, cancel gives it <b>cancelled</b>; either way it leaves the inbox. An issue can be in a project and still be in the inbox.", "About inbox")}<span class="muted" data-cd="page-count" data-f="count"></span><span class="grow"></span><span class="inbox-done" data-cd="triaged" data-f="done"></span><button type="button" class="btn primary sm" data-cd="report" data-do="inbox-report" title="Report an issue: it lands in the inbox">${IC.plus}Report an issue<kbd>n</kbd></button></div>
    <div class="inbox-bar">${listSearch("inbox", f.q, "Filter by title or name", { cls: "inbox-q", label: "Filter by words in the title or the name", onSearch: (q) => narrow({ q: q.trim() }) })}<div class="inbox-active" data-cd="active-filters" data-f="active"></div></div>
    <div class="inbox-empty" data-f="empty" hidden></div>
    <div class="inbox-layout" data-f="layout">
      <aside class="inbox-facets" data-f="facets" aria-label="Narrow the inbox"></aside>
      <section class="inbox-list" aria-label="The issues in the inbox"><div class="inbox-lhead" data-f="lhead"></div><div class="inbox-rows" data-f="rows"></div></section>
      <section class="inbox-detail" data-cd="preview" data-name="" data-f="detail" aria-label="The issue that is shown"></section>
    </div>
  </div>`;
}

// ==== the list

const grouped = () => !f.product && f.group !== "off";
const chosen = () => inbox.get(f.issue) || null;
const productRow = (name) => products.find((p) => p.name === name) || null;
const offeredOf = (r) => (r.product && productRow(r.product.name) ? productRow(r.product.name).labels : []);
const roleOf = (name) => {
  const r = all.find((x) => byOf(x) === name);
  return r ? r.created.role : null;
};
const newestFirst = (a, b) => (createdAt(a) < createdAt(b) ? 1 : createdAt(a) > createdAt(b) ? -1 : 0);
const byName = (a, b) => a.name.localeCompare(b.name, "en", { numeric: true });
const projectRef = (name) => ({ name, title: projects.has(name) ? projects.get(name).title : null });
function issueRef(name) {
  const r = every.get(name);
  return r ? { name, title: r.title, state: r.state, unreadable: r.unreadable } : { name, missing: true };
}

function groupsOf(list) {
  if (!grouped()) return [{ key: null, items: list }];
  return [...products.map((p) => p.name), NO_PRODUCT].map((key) => ({ key, items: list.filter((r) => productKey(r) === key) })).filter((g) => g.items.length);
}

// When the issue that was shown leaves the list, the one after it in the list as it was is shown, else the one
// before.
function neighbour(name) {
  const at = before.indexOf(name);
  if (at < 0) return null;
  for (let i = at + 1; i < before.length; i += 1) if (order.includes(before[i])) return before[i];
  for (let i = at - 1; i >= 0; i -= 1) if (order.includes(before[i])) return before[i];
  return null;
}

function draw() {
  if (f.product && f.product !== NO_PRODUCT && !productRow(f.product)) f.product = "";
  drawn = true;
  const scope = f.product ? all.filter((r) => productKey(r) === f.product) : all;
  const sign = f.sort === "oldest" ? -1 : 1;
  const list = all.filter((r) => passes(r, f, TESTS)).sort((a, b) => sign * newestFirst(a, b) || byName(a, b));
  const groups = groupsOf(list);
  order = groups.filter((g) => g.key === null || !folded.has(g.key)).flatMap((g) => g.items.map((r) => r.name));
  if (!order.includes(f.issue)) f.issue = neighbour(f.issue) || order[0] || "";
  before = order.slice();
  const p = productRow(f.product);
  const triaged = undos.reduce((n, u) => n + (u.names ? u.names.length : 1), 0);
  keepFocus(root, () => {
    el.count.textContent = `${scope.length ? `${plural(scope.length, "issue")} that nobody has triaged yet` : "nothing waits for triage"}${p ? `, in ${p.title}` : f.product === NO_PRODUCT ? ", under no product" : ", across all products"}`;
    el.done.innerHTML = triaged ? `${plural(triaged, "issue")} triaged since you opened the inbox <button type="button" class="link" data-cd="undo" data-do="inbox-undo" title="Put the last you accepted or cancelled back in the inbox">Undo the last<kbd>u</kbd></button>` : "";
    el.active.innerHTML = activeHtml(p);
    el.layout.hidden = !scope.length;
    el.empty.hidden = !!scope.length;
    if (scope.length) {
      el.empty.innerHTML = "";
      kept(el.facets, () => (el.facets.innerHTML = facetsHtml()));
      el.lhead.innerHTML = lheadHtml(list, scope, groups);
      el.lhead.classList.toggle("selecting", checked("inbox").length > 0);
      kept(el.rows, () => (el.rows.innerHTML = rowsHtml(groups, list)));
      drawPreview();
      if (follow) scrollToChosen();
    } else {
      selectAll("inbox", { rows: [], all: [], actions, onSelect: () => draw() });
      el.empty.innerHTML = emptyHtml(p);
      for (const pane of [el.facets, el.lhead, el.rows, el.detail]) pane.innerHTML = "";
      el.detail.dataset.name = "";
      shownKey = null;
    }
  });
  follow = false;
  remember();
}

function kept(pane, fn) {
  const top = pane.scrollTop;
  fn();
  pane.scrollTop = top;
}

// The address names the issue shown once the reader chose one or the address named one; until then the first row
// is shown without being named.
const remember = () => writeParams(named ? f : { ...f, issue: "" }, DEFAULTS);

// Rule 193: the issues of the list as they stand, those of a folded group left out.
const origin = () => ({ label: "The inbox", kind: "issue", rows: order });

function emptyHtml(p) {
  const others = f.product ? all.length : 0;
  return `<div class="inbox-empty-card" data-cd="empty">${IC.inbox}<h2>The inbox is empty${p ? ` for ${esc(p.title)}` : f.product === NO_PRODUCT ? " under no product" : ""}.</h2><p>Every issue that was reported has been triaged: nothing waits for you here.${others ? ` Other products have ${plural(others, "issue")} in their inbox: <button type="button" class="link" data-cd="show-all-products" data-do="inbox-drop" data-facet="product">show all products</button>.` : ""}</p><p class="muted-sm">An issue that someone reports, in the page or through the command, lands here in the state inbox.</p></div>`;
}

function activeHtml(p) {
  const x = `<span class="inbox-x">${IC.x}</span>`;
  const one = (facet, value, inner, title) => `<button type="button" class="inbox-af" data-cd="active-filter" data-do="inbox-drop" data-facet="${facet}" data-value="${esc(value)}" title="${esc(title)}">${inner}${x}</button>`;
  const chips = [];
  if (p) chips.push(one("product", p.name, `${IC.product}<span>${esc(p.title)}</span>`, "Show every product"));
  if (f.product === NO_PRODUCT) chips.push(one("product", NO_PRODUCT, `${IC.alert}<span>Under no product</span>`, "Show every product"));
  for (const l of f.label) chips.push(one("label", l, `${IC.tag}<span>${esc(l)}</span>`, "Drop this label from the filter"));
  if (f.by) chips.push(one("by", f.by, `<span>reported by ${esc(f.by)}</span>`, "Drop the reporter from the filter"));
  if (f.inproject) chips.push(one("inproject", f.inproject, `${IC.project}<span>${f.inproject === "yes" ? "in a project" : "in no project"}</span>`, "Drop this from the filter"));
  if (f.q) chips.push(one("q", f.q, `${IC.search}<span>"${esc(f.q)}"</span>`, "Drop the words from the filter"));
  if (!chips.length) return '<span class="muted-sm">No filter: every issue in the inbox, of every product. The facets on the left narrow it, and the address keeps what you choose.</span>';
  return `<span class="muted-sm">Showing only</span>${chips.join("")}<button type="button" class="link inbox-clear" data-cd="clear-all" data-do="inbox-clear">Clear all</button>`;
}

// Each facet counts the issues that pass every other facet, its own choice left out.
function facetsHtml() {
  const value = (facet, v, n, on, inner, title) =>
    `<button type="button" class="inbox-fv${on ? " on" : ""}" data-cd="facet-value" data-do="inbox-facet" data-facet="${facet}" data-value="${esc(v)}" data-n="${n}" aria-pressed="${on}" title="${esc(title)}">${inner}<span class="inbox-fn">${n}</span></button>`;
  const section = (facet, title, body) => {
    const any = facet === "label" ? f.label.length > 0 : !!f[facet];
    return `<div class="inbox-facet" data-cd="facet" data-facet="${facet}"><div class="inbox-fh"><span>${esc(title)}</span>${any ? `<button type="button" class="link" data-cd="facet-clear" data-do="inbox-drop" data-facet="${facet}" title="Clear this facet">clear</button>` : ""}</div>${body}</div>`;
  };

  const pc = counts(all, f, TESTS, "product", productKey);
  const prods = products
    .filter((p) => pc.get(p.name) || p.name === f.product)
    .map((p) => value("product", p.name, pc.get(p.name) || 0, f.product === p.name, `${IC.product}<span class="inbox-fl">${esc(p.title)}</span>`, f.product === p.name ? "Show every product" : `Show only ${p.title}`));
  const none = f.product === NO_PRODUCT;
  if (pc.get(NO_PRODUCT) || none) prods.push(value("product", NO_PRODUCT, pc.get(NO_PRODUCT) || 0, none, `${IC.alert}<span class="inbox-fl">Under no product</span>`, none ? "Show every product" : "Only the issues whose product field names no product. The Problems page lists them."));

  const lc = counts(all, f, TESTS, "label", (r) => r.labels);
  const rest = [...lc.entries()].filter(([l]) => !f.label.includes(l)).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  const label = (l, n, on) => value("label", l, n, on, `${IC.tag}<span class="inbox-fl">${esc(l)}</span>`, on ? "Drop this label from the filter" : "Only issues that carry this label too");
  const labels = [...f.label.map((l) => label(l, lc.get(l) || 0, true)), ...(allLabels ? rest : rest.slice(0, SHOWN_LABELS)).map(([l, n]) => label(l, n, false))];
  const more = rest.length > SHOWN_LABELS ? `<button type="button" class="link inbox-fmore" data-cd="facet-more" data-do="inbox-more">${allLabels ? "Show fewer" : `Show all ${rest.length} labels`}</button>` : "";
  const note = f.label.length > 1 ? '<p class="inbox-fnote">An issue shows when it carries every one of them.</p>' : "";

  const bc = [...counts(all, f, TESTS, "by", byOf).entries()].filter(([n]) => n).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  if (f.by && !bc.some(([n]) => n === f.by)) bc.unshift([f.by, 0]);
  const by = bc.map(([n, c]) => value("by", n, c, f.by === n, `<span class="inbox-fl">${person(n, { role: roleOf(n) })}</span>`, f.by === n ? "Show every reporter" : `Only what ${n} reported`));

  const ic = counts(all, f, TESTS, "inproject", (r) => (inProject(r) ? "yes" : "no"));
  const ip = (v, words, title) => value("inproject", v, ic.get(v) || 0, f.inproject === v, `${IC.project}<span class="inbox-fl">${words}</span>`, title);

  return [
    section("product", "Product", prods.join("")),
    section("label", "Label", `${note}${labels.join("") || '<p class="inbox-fnote">No label on these issues.</p>'}${more}`),
    section("by", "Reported by", by.join("")),
    section("inproject", "Projects", ip("yes", "In a project", "Only issues that a project already includes") + ip("no", "In no project", "Only issues that no project includes yet")),
  ].join("");
}

// The head of the list: Select all, the count, the grouping and the sort; while an issue is checked, the bar of the
// actions on the issues checked in their place. The boxes take every issue the facets let through, those of a
// folded group too, in the order of the list.
function lheadHtml(list, scope, groups) {
  const names = groups.flatMap((g) => g.items.map((r) => r.name));
  const sel = { rows: names, all: names, actions, onSelect: () => draw() };
  const box = selectAll("inbox", sel);
  if (checked("inbox").length) return listBar({ id: "inbox", select: sel });
  const seg = (hook, act, v, on, words, title) => `<button type="button" class="${on ? "on" : ""}" data-cd="${hook}" data-do="${act}" data-value="${v}" aria-pressed="${on}" title="${esc(title)}">${words}</button>`;
  const group = f.product ? "" : `<span class="seg" role="group" aria-label="Group">${seg("group-by", "inbox-group", "on", grouped(), "By product", "Group the list by product")}${seg("group-by", "inbox-group", "off", !grouped(), "One list", "One list, with the product on each row")}</span>`;
  const old = f.sort === "oldest";
  const sort = `<span class="seg" role="group" aria-label="Sort">${seg("sort-by", "inbox-sort", "newest", !old, "Newest", "Newest reported first")}${seg("sort-by", "inbox-sort", "oldest", old, "Oldest", "Oldest reported first")}</span>`;
  const inside = list.filter(inProject).length;
  return `${box}<span class="inbox-lcount" data-cd="list-count" data-n="${list.length}"><b>${list.length}</b> ${list.length === 1 ? "issue" : "issues"}${list.length !== scope.length ? ` of ${scope.length}` : ""}${inside && !f.inproject ? `<span class="muted-sm">, ${inside} in a project</span>` : ""}</span><span class="grow"></span>${group}${sort}`;
}

const checkedRows = () => checked("inbox").map((name) => inbox.get(name)).filter(Boolean);

// The actions on the issues checked: Accept and Cancel, their labels, the projects that name them, and a parent.
function actions(names) {
  const list = names.map((name) => inbox.get(name)).filter(Boolean);
  const offers = [...new Set(list.flatMap(offeredOf))];
  const known = [...new Set([...every.values()].flatMap((r) => r.labels || []))];
  // A pick runs in the inbox's turn of writes, so it writes at once and waits for nothing of the queue itself.
  const turn = { run: (begin) => one(begin), landed: () => landed() };
  const choice = (value, label, words) => ({ value, label, html: `${esc(label)}<span class="muted-sm ck-mi-note">${esc(words)}</span>` });
  const state = stateAction(list, {
    ...turn,
    choices: [choice("todo", "Accept", "todo: accepted, and work has not started"), choice("cancelled", "Cancel", "cancelled, with a word why if you like")],
    pick: (s) => (s === "todo" ? triageMany(list, "todo") : cancelIssue(list)),
  });
  return [state, labelAction(list, { ...turn, offered: offers, known }), projectAction(list, { ...turn, projects: [...projects.values()] }), parentAction(list, { ...turn, issues: [...every.values()] })];
}

function rowsHtml(groups, list) {
  if (!list.length) return `<div class="inbox-none">${empty("No issue in the inbox matches these filters.")}<button type="button" class="btn sm" data-cd="clear-filters" data-do="inbox-clear">Clear all filters</button></div>`;
  const mine = new Set(checked("inbox"));
  return groups
    .map((g) => {
      if (g.key === null) return g.items.map(rowHtml).join("");
      const shut = folded.has(g.key);
      const p = productRow(g.key);
      const title = p ? p.title : "Under no product";
      const none = g.key === NO_PRODUCT;
      const ticked = g.items.filter((r) => mine.has(r.name)).length;
      const head = `<div class="inbox-group${none ? " bad" : ""}" data-cd="group-head" data-do="inbox-fold" data-group="${esc(groupHook(g.key))}" title="${shut ? "Unfold" : "Fold"} the issues of ${esc(title)}"><button type="button" class="inbox-gfold" data-cd="group-fold" aria-expanded="${!shut}" aria-label="${shut ? "Unfold" : "Fold"} them">${shut ? IC.right : IC.down}</button>${none ? IC.alert : IC.product}<span>${esc(title)}</span><span class="inbox-gn">${g.items.length}</span>${ticked ? `<span class="muted-sm">${ticked} checked</span>` : ""}</div>`;
      return `<div class="inbox-g" data-cd="list-group" data-group="${esc(groupHook(g.key))}" data-n="${g.items.length}">${head}${shut ? "" : g.items.map(rowHtml).join("")}</div>`;
    })
    .join("");
}

function rowHtml(r) {
  const meta = [];
  if (!grouped() && !f.product) meta.push(chip.product(r.product, { link: false }));
  meta.push(`<span class="inbox-by">${person(byOf(r), { role: r.created ? r.created.role : null })}</span>`);
  const ps = r.partOf.projects;
  if (ps.length) meta.push(`${chip.project(projectRef(ps[0]))}${ps.length > 1 ? `<span class="ck-more" title="${esc(ps.slice(1).map((n) => projectRef(n).title || n).join(", "))}">+${ps.length - 1}</span>` : ""}`);
  if (r.problems) meta.push(`<span class="ck-mark bad" title="What does not fit in its file">${IC.alert}${plural(r.problems, "problem")}</span>`);
  if (r.labels.length) meta.push(`<span class="ck-labels">${chip.labels(r.labels, { max: 3, offered: offeredOf(r) })}</span>`);
  meta.push(threadMarks(talks[r.name]));
  const at = createdAt(r);
  return `<div class="inbox-row" data-cd="inbox-row" data-do="inbox-pick" data-name="${esc(r.name)}" data-keep="inbox:${esc(r.name)}"${r.name === f.issue ? ' aria-current="true"' : ""}>${rowCheck("inbox", r.name, "Check it, to act on many at once; Shift checks a run (x)")}<div class="inbox-rb"><div class="inbox-l1"><span class="inbox-t" title="${esc(r.title)}">${esc(r.title)}</span>${num(r.name)}<span class="inbox-when">${at ? time(at) : ""}</span></div><div class="inbox-m">${meta.join("")}</div></div></div>`;
}

// ==== the issue shown

// The preview is drawn anew only when what it shows changed, so that a menu opened from it keeps its anchor and a
// selection of its text stays; then where it was scrolled and the control that had the focus stay.
function drawPreview() {
  const r = chosen();
  const had = r ? views.get(r.name) : null;
  const html = previewHtml(r, had && had.v ? had.v : null);
  const key = `${r ? r.name : ""}\n${html}\n${had ? `${fromView(had.v)}\n${had.error || ""}` : ""}`;
  if (key !== shownKey) {
    const same = !!r && shownFor === r.name;
    const draw = () => {
      el.detail.dataset.name = r ? r.name : "";
      el.detail.innerHTML = html;
      const text = el.detail.querySelector("[data-cd=text-body]");
      if (text && had) text.replaceChildren(textOf(had, r.path));
      if (r) commentsFor("issue", r.name).paint(el.detail, { at: had && had.v ? had.version : null, text: had && had.v ? had.v.text : null });
    };
    // The same issue drawn again keeps where its preview was scrolled and what is typed in it; another starts at its
    // top, and the focus goes into no field of it.
    if (same) keepPlace(el.detail, draw, { scroller: ".inbox-dbody" });
    else {
      keepFocus(el.detail, draw);
      const again = el.detail.querySelector(".inbox-dbody");
      if (again) again.scrollTop = 0;
    }
    shownKey = key;
    shownFor = r ? r.name : null;
  }
  if (r) {
    // The text shown is of the version its view was read at last, drawn again or not.
    const c = commentsFor("issue", r.name);
    const at = had && had.v ? had.version : null;
    if (c.textAt !== at) {
      c.textAt = at;
      repaintComments();
    }
    wantViews();
    wantComments(r.name);
    oneCommit(r.name);
  }
}

// The comments of the issue shown are read once for each read of the views, and drawn in the preview as they come,
// in place, where it is scrolled.
function wantComments(name) {
  if (talked.get(name) === viewGen) return;
  talked.set(name, viewGen);
  const gen = viewGen;
  const c = commentsFor("issue", name);
  c.read().then((got) => {
    if (!got || gen !== viewGen) return;
    const was = c.drawnFrom();
    const failure = c.take(got);
    // A read that failed is no answer to compare with the text: the next poll reads again.
    talkFails = !!failure;
    if (failure) {
      failedRead(el.empty, failure, true);
      return;
    }
    told.set(name, gen);
    if (f.issue !== name) return;
    // A read that brought what is drawn draws nothing, so that the one after a post keeps what the reader is on.
    if (c.drawnFrom() !== was) repaintComments();
    else timesNow(el.detail);
    oneCommit(name);
  });
}

function repaintComments() {
  const r = chosen();
  if (!r || el.detail.dataset.name !== r.name) return;
  keepPlace(el.detail, () => commentsFor("issue", r.name).paint(el.detail), { scroller: ".inbox-dbody" });
}

// The text of the preview and its comments are read apart: once both of this read of the views have come, and they
// are of other commits, both are read again.
function oneCommit(name) {
  const had = views.get(name);
  const c = commentsFor("issue", name);
  if (againAt === viewGen || !had || !had.v || had.gen !== viewGen || told.get(name) !== viewGen || !c.got || c.got.main === had.version) return;
  againAt = viewGen;
  readAgain();
}

function textOf(had, path) {
  const line = (words) => Object.assign(document.createElement("p"), { className: "muted", textContent: words });
  if (!had.v) return line(`CoDuck could not read the issue: ${had.error}`);
  return had.v.text.trim() ? renderText(had.v.text, path) : line("The file has no text below its title.");
}

// What the preview draws from the view rather than from the row.
const fromView = (v) => (v ? JSON.stringify([v.text, v.problems, v.blockedBy, v.fields]) : null);

// Reads the view of the issue shown and of its neighbours, so that j and k show the next one at once, and forgets
// the others.
function wantViews() {
  const at = order.indexOf(f.issue);
  const wanted = [f.issue, order[at + 1], order[at - 1]].filter(Boolean);
  for (const name of views.keys()) {
    if (wanted.includes(name)) continue;
    views.delete(name);
    asked.delete(`${viewGen} ${name}`);
  }
  for (const name of wanted) {
    const had = views.get(name);
    const ask = `${viewGen} ${name}`;
    if ((had && had.gen === viewGen) || asked.has(ask)) continue;
    asked.add(ask);
    const gen = viewGen;
    const got = (now) => {
      if (gen !== viewGen) return;
      views.set(name, now);
      if (name === f.issue) drawPreview();
    };
    viewAt("issue", name).then(
      (a) => got({ v: a.view, version: a.version, gen }),
      (err) => got({ v: null, error: err.message, gen }),
    );
  }
}

function previewHtml(r, v) {
  if (!r) return `<div class="inbox-dnone"><p class="lsec-empty ck-empty">${order.length ? "Choose an issue on the left." : "No issue to show."}</p></div>`;
  // While issues are checked the keys act on them, and the buttons on this issue alone.
  const many = checked("inbox").length > 0;
  const k = (key) => (many ? "" : `<kbd>${key}</kbd>`);
  const parts = [...r.partOf.projects.map((n) => chip.project(projectRef(n))), ...r.partOf.issues.map((n) => chip.issue(issueRef(n), { max: 48 }))];
  const partOf = parts.length ? `${parts.join("")}${help("Read from the files that name it; its own file does not say.", "About Part of")}` : '<span class="muted-sm">No project includes it, and no issue names it as a child.</span>';
  const blocking = v ? v.blockedBy.filter((b) => b.open) : [];
  const blocked = blocking.length ? `<div class="notice inbox-blocked">${IC.block}<span><b>Blocked.</b> ${blocking.length === 1 ? "An issue it names in blocked-by is open" : `${blocking.length} issues it names in blocked-by are open`}: ${blocking.map((b) => chip.issue(b, { max: 48 })).join(" ")}</span></div>` : "";
  const long = r.title.length > 240;
  const by = byOf(r);
  return `
    <div class="inbox-acts">
      <button type="button" class="btn sm primary" data-cd="triage-accept" data-do="inbox-accept" title="Give it the state todo: accepted, and work has not started">${IC.check}Accept${k("a")}</button>
      <button type="button" class="btn sm" data-cd="triage-cancel" data-do="inbox-cancel" title="Give it the state cancelled: not done, and not to be done">${IC.x}Cancel${k("c")}</button>
      <span class="inbox-break"></span>
      <button type="button" class="btn sm" data-cd="preview-label" data-do="inbox-label" title="Add a label: the labels its product offers come first, and any text is a label">${IC.plus}Add label${k("l")}</button>
      <button type="button" class="btn sm" data-cd="preview-project" data-do="inbox-project" title="Add it to an open project: the project's file changes, this issue's does not">${IC.plus}Add to a project${k("p")}</button>
      <button type="button" class="btn sm" data-cd="preview-child" data-do="inbox-child" title="Make it a child of another issue: that issue's file changes, this one's does not">${IC.plus}Add to an issue${k("m")}</button>
      ${many ? '<span class="inbox-bnote">These buttons act on this issue; the keys act on the issues checked.</span>' : ""}
    </div>
    <div class="inbox-dbody">
      ${v ? problemBox(v) : ""}
      <h2 class="inbox-dt${long ? " long" : ""}${long && opened.has(r.name) ? " open" : ""}" data-cd="preview-title"${long ? ` data-do="inbox-title" title="${opened.has(r.name) ? "" : "Click to show the whole title"}"` : ""}>${esc(r.title)} ${num(r.name)}</h2>
      <div class="ck-facts inbox-facts">
        ${fact("Name", `${nameBox(r.name)}<span class="grow"></span><a class="inbox-open" data-cd="open-issue" href="${esc(href("issue", r.name))}" title="Open the page of the issue, with its relations">Open the issue${k("o")}</a>`)}
        ${fact("Product", chip.product(r.product))}
        ${fact("Labels", labelsEditor("issue", { name: r.name, labels: r.labels, offered: offeredOf(r) }, { links: false }))}
        ${fact("Part of", partOf)}
        ${fact("Reported", by ? `<span>by</span>${person(by, { role: r.created.role, at: r.created.at })}${help("From the history of the state repository; the file does not say.", "About who reported it")}` : '<span class="muted-sm">The history of the state repository does not say.</span>')}
      </div>
      ${blocked}
      <section class="ck-card inbox-text" data-cd="text"><div class="ck-card-head">${IC.file}<code class="inbox-path">${esc(r.path)}</code></div><div class="ck-card-body cd-md" data-cd="text-body"></div></section>
      <div class="inbox-comments comments-slot"></div>
    </div>`;
}

const rowEl = (name) => (name ? el.rows.querySelector(`[data-cd="inbox-row"][data-name="${CSS.escape(name)}"]`) : null);

function select(name, scroll) {
  if (!inbox.has(name)) return;
  f.issue = name;
  named = true;
  for (const x of el.rows.querySelectorAll('[data-cd="inbox-row"][aria-current="true"]')) x.removeAttribute("aria-current");
  const row = rowEl(name);
  if (row) row.setAttribute("aria-current", "true");
  drawPreview();
  if (scroll) scrollToChosen();
  remember();
}

// The head of a product's group stays at the top of the list as it scrolls, so a row is brought out from under it.
function scrollToChosen() {
  const row = rowEl(f.issue);
  if (!row) return;
  const box = el.rows.getBoundingClientRect();
  const at = row.getBoundingClientRect();
  const top = box.top + (grouped() ? GROUP_HEAD : 0);
  if (at.top < top) el.rows.scrollTop -= top - at.top + 4;
  else if (at.bottom > box.bottom) el.rows.scrollTop += at.bottom - box.bottom + 4;
}

function move(by) {
  const at = order.indexOf(f.issue);
  const next = order[at < 0 ? 0 : Math.max(0, Math.min(order.length - 1, at + by))];
  if (next && next !== f.issue) select(next, true);
}

function narrow(to, scroll) {
  Object.assign(f, to);
  follow = !!scroll;
  draw();
}

// ==== writes: one at a time, each said in the toast as what it committed; the redraw comes with refresh

// A write waits until the one before it has been read back and drawn, and an action that keys or buttons start
// waits as well, so that each acts on the issue the reader sees, as a quick a, a, a accepts one issue after another.
let queue = Promise.resolve();
let landing = null;
const after = (fn) => queue.then(() => fn());
function one(fn) {
  const run = after(fn);
  queue = run.then(
    () => {},
    () => {},
  );
  return run;
}
// Resolves once a read of the rows that began after it has been drawn: the read that follows the write just made.
const landed = () => new Promise((resolve) => (landing = { after: loads, resolve }));
function settle(mine) {
  if (!landing || mine <= landing.after) return;
  const { resolve } = landing;
  landing = null;
  resolve();
}

// The toast of a write comes once the page shows what it committed, so that what it offers, as its Undo, acts on
// what the reader sees.
const commitOne = (write, kind, name, what) =>
  one(async () => {
    await write();
    await landed();
    wrote(kind, name, what);
    return true;
  }).catch(failed);

// A key accepts the issue shown when it runs. A click accepts the issue whose preview held the button, and only on
// the first click of a double click, whose second would land on the button drawn for the next issue.
function accept(x, e) {
  if (e && e.detail > 1) return null;
  const clicked = e ? el.detail.dataset.name : null;
  return one(() => triage(clicked && clicked !== f.issue ? null : chosen(), "todo")).catch(failed);
}
const undo = () => one(() => undoTriage(undos[undos.length - 1])).catch(failed);

// Answers true when it wrote, null when the issue had left the inbox, and throws what refused the write. A why
// becomes a thread on the whole issue, after the state is written: a refusal of it leaves the state as written.
async function triage(r, to, why) {
  if (!r) return null;
  if (!inbox.has(r.name)) {
    unwritten("issue", r.name, "is no longer in the inbox, so nothing is written.");
    return null;
  }
  await set("issue", r.name, "state", to);
  // The triage has landed once the state is set, whatever comes of the why after it.
  const back = landed();
  named = true;
  const done = { name: r.name, state: to, why: false };
  undos.push(done);
  let said = "";
  let lost = null;
  if (why) {
    try {
      await comment("issue", r.name, { kind: "thread", body: why });
      said = ", and the comment why goes to its comments ref";
      done.why = true;
    } catch (err) {
      // The why refused stays as the text of a comment on the issue, to be posted from its page.
      lost = err;
      commentsFor("issue", r.name).hold(why);
    }
  }
  await back;
  const missed = lost ? `; the comment why is not written: ${esc(lost.message)}` : "";
  wrote("issue", r.name, `state inbox becomes ${esc(to)}, so it leaves the inbox${said}${missed}.`, { undo: () => undoOf(done), fail: !!lost });
  return true;
}

// The issues checked given todo or cancelled as one commit, over inbox, those no longer in the inbox left out; a why
// becomes a thread on each of them, after the states are written, also on one whose state another writer set
// already. Only the issues whose change wrote count as triaged and go back with the Undo. Answers true when the
// commit was made, false when it was refused or failed, so that a dialog stays open with its why, and null when no
// issue of the list is in the inbox still.
async function triageMany(list, to, why) {
  const now = list.filter((r) => inbox.has(r.name));
  if (!now.length) return null;
  const entry = { names: [], state: to, back: null, why: false };
  let said = "";
  const got = await commit(
    now.map((r) => change.set("issue", r.name, "state", to, "inbox")),
    {
      what: (done) => `state inbox becomes ${esc(to)}${done.length > 1 ? ` on ${plural(done.length, "issue")}, so they leave` : ", so it leaves"} the inbox${said}.`,
      nothing: () => `Nothing is written: ${now.length > 1 ? "the issues have" : "the issue has"} the state ${esc(to)} already${said}.`,
      // The triage has landed once the states are set, whatever comes of the why after it.
      landed: async (back, done) => {
        const drawn = landed();
        named = true;
        entry.back = back;
        entry.names = done.map((c) => c.name);
        if (back.length) undos.push(entry);
        if (why) {
          const lost = await whyOn(now.map((r) => r.name), why);
          entry.why = lost.length < now.length;
          said = lost.length ? `; the comment why is not written on ${plural(lost.length, "issue")}: ${esc(lost[0].message)}` : ", and the comment why goes to their comments refs";
        }
        await drawn;
      },
      undo: () => undoOf(entry),
    },
  );
  return got ? !!got.answer : false;
}

// A why as a thread on each issue; one refused stays as the text of a comment on that issue, to be posted from its
// page. Answers what refused them.
async function whyOn(names, why) {
  const lost = [];
  for (const name of names) {
    try {
      await comment("issue", name, { kind: "thread", body: why });
    } catch (err) {
      lost.push(err);
      commentsFor("issue", name).hold(why);
    }
  }
  return lost;
}

// What Undo the last and u undo is the last triage; the Undo of a toast is that of the triage the toast is about,
// whatever came after it.
const drop = (u) => {
  const at = undos.indexOf(u);
  if (at >= 0) undos.splice(at, 1);
};
const undoOf = (u) => one(() => undoTriage(u)).catch(failed);

// The Undo of a triage of many: one commit over the states it wrote, refused as a whole when another writer changed
// one of them since, which leaves the triage done and its Undo gone; a failure, or a refusal of another kind, keeps it.
async function undoMany(u) {
  const got = await commit(u.back, {
    what: (done) => `state ${esc(u.state)} becomes inbox${done.length > 1 ? ` on ${plural(done.length, "issue")}, so they are` : ", so it is"} back in the inbox.${u.why ? " The comments why stay; resolve them if they no longer hold." : ""}`,
    undo: false,
    undoing: true,
    landed: () => {
      const drawn = landed();
      drop(u);
      f.issue = u.names[0];
      named = true;
      follow = true;
      return drawn;
    },
  });
  if (got && got.refused) {
    drop(u);
    draw();
  }
  return !!(got && got.answer);
}

async function undoTriage(u) {
  if (!u || !undos.includes(u)) {
    toast(u ? "That triage is undone already." : "Nothing to undo: you accepted or cancelled nothing in this visit to the inbox.");
    return false;
  }
  if (u.back) return undoMany(u);
  // The undo is made over the state the triage wrote, and the server, which compares in the same write, refuses it
  // when the issue has another by then.
  let back;
  try {
    await set("issue", u.name, "state", "inbox", u.state);
    back = landed();
  } catch (err) {
    if (err.status !== 409 || !err.body || typeof err.body.value !== "string") throw err;
    drop(u);
    draw();
    let by = "someone else";
    try {
      const now = await view("issue", u.name);
      if (now.changed && now.changed.by) by = now.changed.by;
    } catch {
      // The words go without the name of who changed it.
    }
    unwritten("issue", u.name, `has the state ${esc(err.body.value)} now: ${esc(by)} changed it after the triage, so nothing is written.`);
    return false;
  }
  drop(u);
  f.issue = u.name;
  named = true;
  follow = true;
  await back;
  wrote("issue", u.name, `state ${esc(u.state)} becomes inbox, so it is back in the inbox.${u.why ? " The comment why stays; resolve it if it no longer holds." : ""}`);
  return true;
}

// The cancel dialog of the issue shown, or of the issues checked, list, which are cancelled as one commit.
function cancelIssue(list) {
  const r = chosen();
  if (!list && !r) return;
  const many = !!list && list.length > 1;
  const titles = list ? list.map((x) => `<li>${esc(x.title)} ${num(x.name)}</li>`).join("") : "";
  dialog({
    id: "cancel",
    title: many ? `Cancel ${list.length} issues` : "Cancel this issue",
    ok: many ? `Cancel ${list.length} issues` : "Cancel the issue",
    cancel: many ? "Keep them" : "Keep it",
    hint: `The state becomes cancelled: not done, and not to be done.${many ? " One commit for all of them." : ""} No file is deleted.`,
    body: `${list ? `<ul class="inbox-dlg-list">${titles}</ul>` : `<p class="inbox-dlg-t">${esc(r.title)} ${num(r.name)}</p>`}<label class="ck-field"><span>Why <span class="muted">optional</span></span><input class="ck-input" data-cd="field" data-field="why" placeholder="A word why, as a duplicate of 12" autocomplete="off"></label><div class="inbox-whys">${WHYS.map((w) => `<button type="button" class="btn xs" data-cd="cancel-why" data-why="${esc(w)}">${esc(w)}</button>`).join("")}</div><p class="ck-hint">${many ? "A why becomes a comment on each of them, in its comments ref and not in its file. Enter cancels them." : "A why becomes a comment on the issue, in its comments ref and not in its file. Enter cancels it."}</p>`,
    onOpen(box) {
      const why = box.querySelector("[data-field=why]");
      box.addEventListener("click", (e) => {
        const b = e.target.closest("[data-why]");
        if (!b) return;
        why.value = b.dataset.why;
        why.focus();
      });
    },
    // Cancelling the issues checked is an action on them, which takes the one turn; one while another is written
    // keeps the dialog.
    onOk: (box) => {
      const why = box.querySelector("[data-field=why]").value.trim();
      if (!list) return one(() => triage(r, "cancelled", why)).catch(failed);
      if (pending()) return false;
      return inTurn(one(() => triageMany(list, "cancelled", why)).catch(failed));
    },
  });
}

const anchor = (hook) => el.detail.querySelector(`[data-cd="${hook}"]`) || el.detail;

function addLabel(from) {
  const r = chosen();
  const at = anchor(from || "preview-label");
  if (!r || closesOwn(at, "label")) return;
  pick.label(at, {
    exclude: r.labels,
    offered: offeredOf(r),
    caption: "The labels its product offers come first; any text is a label.",
    onPick: (l) => commitOne(() => add("issue", r.name, "labels", [l]), "issue", r.name, `labels gains ${esc(l)}`),
  });
}

function removeLabel() {
  const r = chosen();
  if (!r || closesOwn(anchor("preview-label"), "label-remove")) return;
  if (!r.labels.length) return toast("This issue carries no label.");
  finder(anchor("preview-label"), {
    id: "label-remove",
    caption: "Remove one of its labels",
    placeholder: "Find a label",
    items: r.labels.map((l) => ({ value: l, words: l, html: `${IC.tag}<span class="t">${esc(l)}</span>` })),
    onPick: (l) => commitOne(() => remove("issue", r.name, "labels", [l]), "issue", r.name, `labels loses ${esc(l)}`),
  });
}

function toProject() {
  const r = chosen();
  if (!r || closesOwn(anchor("preview-project"), "project")) return;
  const closed = [...projects.values()].filter((p) => p.state !== "open").map((p) => p.name);
  pick.project(anchor("preview-project"), {
    exclude: [...closed, ...r.partOf.projects],
    caption: "Open projects, of any product. The project names the issue; its own file does not change.",
    onPick: (p) => commitOne(() => add("project", p, "issues", [r.name]), "project", p, `issues gains ${esc(r.name)}; the issue's own file does not change`),
  });
}

function toParent() {
  const r = chosen();
  if (!r || closesOwn(anchor("preview-child"), "issue")) return;
  pick.issue(anchor("preview-child"), {
    exclude: r.partOf.issues,
    parentOf: r.name,
    open: true,
    caption: "Open issues, of any product. The one you pick names this issue in its children; this issue's file does not change.",
    onPick: (p) => commitOne(() => add("issue", p, "children", [r.name]), "issue", p, `children gains ${esc(r.name)}`),
  });
}

function report() {
  let chosen = () => [];
  const def = f.product === NO_PRODUCT ? "" : f.product;
  const field = (box, k) => box.querySelector(`[data-field="${k}"]`);
  dialog({
    id: "report",
    title: "Report an issue",
    ok: "Report it",
    hint: "Writes one file in issues/, in the state inbox",
    body: `${productField(products, { chosen: def, none: "Choose the product it is about" })}
      <label class="ck-field inbox-tight"><span>Title</span><input class="ck-input" data-cd="field" data-field="title" placeholder="What is wrong or wanted, in one line" autocomplete="off"></label>
      <p class="ck-hint" data-cd="name-hint"></p>
      <label class="ck-field inbox-gap"><span>Text <span class="muted">optional, Markdown</span></span><textarea class="ck-input inbox-ta" data-cd="field" data-field="text" rows="5" placeholder="What happens, what you expected, and how to see it"></textarea></label>
      ${labelsFieldHtml()}
      <p class="ck-hint warn" data-cd="ck-error" hidden></p>`,
    onOpen(box) {
      chosen = labelsField(box, () => productRow(field(box, "product").value) || null);
      nameHint(box, [...every.values()], { tail: "The name never changes; the title can." });
      if (def) field(box, "title").focus();
    },
    async onOk(box) {
      const fail = (words) => formError(box, words);
      const product = field(box, "product").value;
      const title = field(box, "title").value.trim();
      if (!product) return fail("An issue needs a product: choose the one it is about.");
      if (!title) return fail("An issue needs a title.");
      const sent = chosen();
      let made = null;
      try {
        await one(async () => {
          made = await create("issue", { product, title, text: field(box, "text").value, labels: sent, state: "inbox" });
          const back = landed();
          f.issue = made.name;
          named = true;
          follow = true;
          folded.delete(product);
          await back;
        });
      } catch (e) {
        return fail(e.message);
      }
      const hidden = !order.includes(made.name);
      wrote("issue", made.name, `a new issue in the state ${esc(made.state)}${hidden ? ". The filters hide it; clear them to see it." : ""}`);
      return true;
    },
  });
}

// ==== the controls and the keys

function wire() {
  const click = (fn) => (x, e) => e.type === "click" && fn(x, e);
  const toggle = (list, v) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);
  on("inbox-facet", click(({ dataset: d }) => narrow(d.facet === "label" ? { label: toggle(f.label, d.value) } : { [d.facet]: f[d.facet] === d.value ? "" : d.value })));
  on(
    "inbox-drop",
    click(({ dataset: d }) => {
      if (d.facet === "label") return narrow({ label: d.value == null ? [] : f.label.filter((l) => l !== d.value) });
      if (d.facet === "q") el.q.value = "";
      narrow({ [d.facet]: "" });
    }),
  );
  on(
    "inbox-clear",
    click(() => {
      el.q.value = "";
      narrow({ product: "", label: [], by: "", inproject: "", q: "" });
    }),
  );
  on(
    "inbox-more",
    click(() => {
      allLabels = !allLabels;
      draw();
    }),
  );
  on("inbox-group", click((x) => narrow({ group: x.dataset.value }, true)));
  on("inbox-sort", click((x) => narrow({ sort: x.dataset.value }, true)));
  on(
    "inbox-fold",
    click((x) => {
      const g = x.dataset.group || NO_PRODUCT;
      if (!folded.delete(g)) folded.add(g);
      draw();
    }),
  );
  on("inbox-pick", click((x, e) => !e.target.closest("a") && select(x.dataset.name, false)));
  on(
    "inbox-title",
    click((x) => {
      const name = el.detail.dataset.name;
      if (!opened.delete(name)) opened.add(name);
      x.classList.toggle("open", opened.has(name));
      x.title = opened.has(name) ? "" : "Click to show the whole title";
    }),
  );
  for (const [id, fn] of Object.entries(ACTS)) on(`inbox-${id}`, click(fn));
  // The labels of the preview are written in their turn too, as every other write of the inbox.
  on("label-add", click(() => after(() => addLabel("label-add"))));
  on(
    "label-remove",
    click(({ dataset: d }) => commitOne(() => remove(d.kind, d.name, "labels", [d.label]), d.kind, d.name, `labels loses ${esc(d.label)}`)),
  );
}

// What a control of the preview or of the head does, the same as its key: each waits for a write under way.
const ACTS = {
  accept,
  cancel: () => after(cancelIssue),
  label: () => after(addLabel),
  unlabel: () => after(removeLabel),
  project: () => after(toProject),
  child: () => after(toParent),
  undo,
  report: () => after(report),
};
const KEYS = { a: "accept", c: "cancel", l: "label", L: "unlabel", p: "project", m: "child", u: "undo", n: "report" };
// The keys of triage while issues are checked: on them, as one commit, or the panel of the action on them.
// a takes the one turn, as a pick does, and reads the issues checked when its turn comes, not when it was pressed.
const MANY = {
  a: () => (pending() ? null : inTurn(one(() => triageMany(checkedRows(), "todo")).catch(failed))),
  c: () => (pending() ? null : after(() => cancelIssue(checkedRows()))),
  l: () => openAction("inbox", "labels"),
  L: () => openAction("inbox", "labels"),
  p: () => openAction("inbox", "projects"),
  m: () => openAction("inbox", "issue"),
};

function key(e) {
  return keyed(e.key);
}
// What a key does, which the palette's commands run too.
function keyed(k) {
  if (!el || !f) return false;
  const many = checkedRows();
  // Escape, once no menu or dialog took it, lets every issue checked go.
  if (k === "Escape") {
    if (!many.length) return false;
    clearChecks("inbox");
    return true;
  }
  if (k === "x") {
    if (!chosen()) return false;
    toggleCheck("inbox", f.issue);
    return true;
  }
  if (many.length && MANY[k]) MANY[k](many);
  else if (KEYS[k]) ACTS[KEYS[k]]();
  else if (k === "/") {
    el.q.focus();
    el.q.select();
  } else if (!chosen()) return false;
  else if (k === "j" || k === "ArrowDown") move(1);
  else if (k === "k" || k === "ArrowUp") move(-1);
  else if (k === "o") {
    record(origin());
    location.href = href("issue", f.issue);
  } else return false;
  return true;
}
