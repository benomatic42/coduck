// The view Issues, at /issues, rules 173 to 185: every readable issue outside the inbox, in a project or in none; the
// search, the bar with the states, the sort, the actions on the rows checked and Pin this view; the facets at the
// left; Starred and Everything else, each paged; an issue in one line, with its box, its star and its state menu; the
// way to the inbox and New issue. A row that opens an issue records where it was opened from, and the way back
// lands on it again, rules 193 and 197.
// Takes esc and plural from state.js, the requests, names and stars from things.js, the pieces from ui.js, the list
// pattern, the actions on the rows checked and the pinned views from listbar.js, the marks of open threads from
// comments.js, the origin of the way back from way.js and command from commands.js, which it gives its keys as
// commands of the palette. Offers mount, refresh, keys, key and keptBy, which Home's
// segments of the views of Issues read.
import { esc, plural } from "./state.js";
import { rows, stars, create, href, newest } from "./things.js";
import { IC, ISSUE_STATES, MEANS, isOpen, issueLine, star, starClicked, help, keepPlace, failedRead, readWorked, nameHint, formError, labelsFieldHtml, labelsField, productField, matchesWords, on, dialog, wrote, failed } from "./ui.js";
import { listSearch, listBar, listFacets, facetsFolded, listSections, pageOf, PER, readParams, queryOf, writeParams, pinnedViews, pinnedOf, viewPin, viewPinClicked, viewPencil, viewRenameClicked, viewsOff, passes, counts, step, NO_PRODUCT, NO_PROJECT, productKey, rowCheck, toggleCheck, stateAction, labelAction, projectAction } from "./listbar.js";
import { readMarks } from "./comments.js";
import { record, opens, taken } from "./way.js";
import { command } from "./commands.js";

export { mount, refresh, keys, key, keptBy };

const keys = { title: "Issues", rows: [["j k", "move"], ["x", "select the row"], ["Enter", "open the issue"], ["s", "star or unstar it"], ["/", "search"], ["n", "new issue"]] };
// The keys of 1.1.0 keep their order, so that a query written by 1.1.0 and one written now name the filters alike.
const DEFAULTS = { q: "", state: "open", product: "", project: "", label: [], sort: "activity", spage: "1", page: "1" };
const VIEW = { q: "", state: "open", product: "", project: "", label: [], sort: "activity" };
const STATES = ["open", "closed", "all"];
const SORTS = [
  { value: "activity", label: "Latest activity" },
  { value: "created", label: "Created" },
];
const TESTS = {
  state: (r, f) => f.state === "all" || isOpen(r.state) === (f.state === "open"),
  product: (r, f) => !f.product || productKey(r) === f.product,
  project: (r, f) => !f.project || (f.project === NO_PROJECT ? !r.projects.length : r.projects.includes(f.project)),
  label: (r, f) => f.label.every((l) => r.labels.includes(l)),
  q: (r, f) => matchesWords(`${r.name} ${r.title}`, f.q),
};
// Rule 183: a state or a sort the list does not know reads as its default.
function fix(g) {
  if (!STATES.includes(g.state)) g.state = "open";
  if (!SORTS.some((s) => s.value === g.sort)) g.sort = "activity";
  return g;
}
const readView = (query) => fix(readParams(VIEW, query));
// A product that is no product readable here is left out, rule 148.
function dropGone(g, things) {
  if (g.product && g.product !== NO_PRODUCT && !things.some((p) => p.name === g.product)) g.product = "";
  return g;
}

// Rule 219: what a view of Issues keeps, by the code that keeps the list's own rows, so that a segment of Home and the
// list at the view's address cannot differ: the query read as Issues reads its address, and the issue rows outside
// the inbox that pass its tests. products are the readable products. Answers {f, rows}.
function keptBy(query, issues, things) {
  const g = dropGone(readView(query), things);
  return { f: g, rows: issues.filter((r) => !r.unreadable && r.state !== "inbox" && passes(r, g, TESTS)) };
}

let root = null;
let f = null;
let all = [];
let inbox = 0;
let products = [];
let projects = [];
let titles = new Map();
let known = [];
let offered = new Map();
let talks = {};
let cursor = null;
let reveal = null;
let drawn = false;
let landing = null;
let fetchRows = null;
// The pinned views and the stars, as their reads answer them; a read that failed keeps those read before.
let pinned = { views: [], problem: null };
let starred = { names: new Set(), problem: null };
// Until the stars were read once no section knows its rows: no page is clamped, the address stays as it is, and the
// way back waits to land.
let starsRead = false;

const readStars = () =>
  stars().then(
    (s) => ({ names: new Set(s.issues), problem: null }),
    (err) => (err.status === 409 ? { names: new Set(), problem: err } : null),
  );

// The rows are read first, so that a redraw is one step and keepPlace can keep the reader's place; only the newest
// read draws. Answers whether this read is the one to draw.
async function load() {
  const got = await fetchRows();
  if (!got) return false;
  const [issues, things, plans, said, told, marks] = got;
  if (told) pinned = told;
  if (marks) {
    starred = marks;
    starsRead = true;
  }
  // A refresh of the counts of comments that failed keeps the marks drawn, and says so as a failed read does.
  if (said.marks) talks = said.marks.issues;
  if (!said.failure) readWorked();
  else if (drawn) failedRead(root, said.failure, true);
  all = issues.filter((r) => !r.unreadable && r.state !== "inbox");
  inbox = issues.filter((r) => r.state === "inbox").length;
  known = [...new Set(issues.flatMap((r) => r.labels || []))];
  projects = plans;
  titles = new Map(plans.filter((p) => !p.unreadable).map((p) => [p.name, p.title]));
  products = things.filter((p) => !p.unreadable);
  offered = new Map(products.map((p) => [p.name, p.labels || []]));
  return true;
}

async function mount(el) {
  root = el;
  fetchRows = newest(() => Promise.all([rows("issue"), rows("product"), rows("project"), readMarks(), pinnedViews(), readStars()]));
  f = fix(readParams(DEFAULTS));
  landing = taken();
  on("new-issue", (b, e) => e.type === "click" && newIssue());
  command({ id: "issues-new", where: "Issues", title: "New issue", words: "create report add", keys: "n", run: () => keyed("n") });
  command({ id: "issues-search", where: "Issues", title: "Search the issues", words: "filter find", keys: "/", when: () => !!root.querySelector("[data-cd=list-search]"), run: () => keyed("/") });
  const row = () => !!root.querySelector("[data-cd=issue-row][aria-current=true]");
  command({ id: "issues-open", where: "Issues", title: "Open the issue marked", words: "row cursor page", keys: "Enter", when: row, run: () => keyed("Enter") });
  command({ id: "issues-star", where: "Issues", title: "Star the issue marked, or unstar it", words: "row cursor favorite", keys: "s", when: () => !!root.querySelector("[data-cd=issue-row][aria-current=true] [data-cd=star]:not([disabled])"), run: () => keyed("s") });
  command({ id: "issues-check", where: "Issues", title: "Select the issue marked, or let it go", words: "row cursor check", keys: "x", when: row, run: () => keyed("x") });
  on("view-pin", (b, e) => (e.type === "click" ? viewPinClicked(b, "issues", queryOf(f, VIEW), pinned) : undefined));
  on("view-rename", viewRenameClicked);
  on("star", starClicked);
  on("label-filter", labelFilter);
  opens(root, (a, t) => (t.kind === "issue" ? originOf(a.closest("[data-cd=section]")) : null));
  root.addEventListener("click", openRow);
  try {
    if (!(await load())) return;
  } catch (err) {
    failedRead(root, err, drawn, { title: "Issues" });
    return;
  }
  if (!drawn) build();
}

function build() {
  dropGone(f, products);
  root.innerHTML = `<div class="ck-wrap issues-page"><div class="ck-head issues-head" data-f="head"></div><div class="ck-listing" data-f="layout"><div class="ck-listing-side" data-f="facets"></div><div class="ck-listing-main">${listSearch("issues", f.q, "Search the issues by title or name")}<div class="ck-lcard issues-card" data-f="bar"></div><div data-f="sections"></div></div></div></div>`;
  draw();
  drawn = true;
  toLanded();
}

async function refresh() {
  try {
    if (!(await load())) return;
  } catch (err) {
    failedRead(root, err, drawn, { title: "Issues" });
    return;
  }
  if (!drawn) return build();
  keepPlace(root, draw);
  toLanded();
  if (reveal) {
    const made = root.querySelector(`[data-cd=issue-row][data-name="${CSS.escape(reveal)}"]`);
    reveal = null;
    if (made) made.scrollIntoView({ block: "center" });
  }
}

// Rule 201: the order and the time of a row are its latest activity, or when it was made under Created; a row with
// neither stands last.
const at = (r) => {
  const stamp = f.sort === "created" ? r.created : r.activity;
  const t = stamp ? Date.parse(stamp.at) : 0;
  return Number.isNaN(t) ? 0 : t;
};

// Starred and Everything else as the filters keep them, in one order; with the stars refused every row is under
// Everything else, rule 190.
function sections() {
  const kept = all.filter((r) => passes(r, f, TESTS));
  const when = new Map(kept.map((r) => [r, at(r)]));
  kept.sort((a, b) => when.get(b) - when.get(a));
  const on = (r) => !starred.problem && starred.names.has(r.name);
  return { starred: kept.filter(on), rest: kept.filter((r) => !on(r)) };
}

// Rule 197: the way back shows the page that holds its row now, in the section it was opened from or else in the
// other, with the row under the cursor; a row no longer kept leaves the address as it is. It lands once the stars
// were read, which decide the section of its row, and then brings the row into sight.
let landed = null;
function land() {
  if (!landing || !starsRead) return;
  const back = landing;
  landing = null;
  if (back.kind !== "issue") return;
  const now = sections();
  for (const sec of back.section === "starred" ? ["starred", "rest"] : ["rest", "starred"]) {
    const i = now[sec].findIndex((r) => r.name === back.name);
    if (i < 0) continue;
    f[sec === "starred" ? "spage" : "page"] = String(Math.floor(i / PER[sec]) + 1);
    cursor = back.name;
    landed = back.name;
    return;
  }
}

function toLanded() {
  const row = landed && root.querySelector(`[data-cd=issue-row][data-name="${CSS.escape(landed)}"]`);
  landed = null;
  if (row) row.scrollIntoView({ block: "center" });
}

// Rule 194: the words of the view a row opens a thing from.
function labelOf(section) {
  const view = pinnedOf("issues", pinned, f, readView);
  const head = `${view ? view.name : "Issues"}${section === "starred" ? ": starred" : ""}`;
  if (view) return head;
  const bits = [];
  if (f.state !== "open") bits.push(f.state === "closed" ? "closed" : "of any state");
  if (f.product) bits.push(f.product === NO_PRODUCT ? "under no product" : (products.find((p) => p.name === f.product) || { title: f.product }).title);
  if (f.project) bits.push(f.project === NO_PROJECT ? "in no project" : titles.get(f.project) || f.project);
  for (const l of f.label) bits.push(`labelled ${l}`);
  if (f.q.trim()) bits.push(`matching ${f.q.trim()}`);
  return bits.length ? `${head} (${bits.join(", ")})` : head;
}

// Rule 193: the origin a row of a section records, every row of that section on every page.
function originOf(sec) {
  if (!sec) return null;
  const section = sec.dataset.section === "starred" ? "starred" : "rest";
  return { label: labelOf(section), kind: "issue", rows: sections()[section].map((r) => r.name), section };
}

// A plain click on a line, but on its controls and links, opens its issue, as a click on its title does.
function openRow(e) {
  if (e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || String(window.getSelection())) return;
  if (e.target.closest("a, button, input, select, label, [role=link]")) return;
  const row = e.target.closest("[data-cd=issue-row][data-href]");
  if (row) location.href = row.dataset.href;
}

function draw() {
  land();
  const now = sections();
  const view = pinnedOf("issues", pinned, f, readView);
  const about = `Every issue that is not in the inbox, in a project or in none; what nobody has triaged yet waits in <a href="${esc(href("inbox"))}">the inbox</a>. <b>Starred</b> holds those you starred, <b>Everything else</b> the others, both in one order. The search, the state and the filters at the left keep the same issues in both.`;
  root.querySelector("[data-f=head]").innerHTML =
    `<h1 data-cd="page-title">Issues</h1>${help(about, "About issues")}<span class="muted" data-cd="page-count">${view ? `the pinned view ${esc(view.name)}` : esc(plural(all.length, "issue"))}</span>${view ? viewPencil(view.name, viewsOff(pinned)) : ""}<span class="grow"></span>` +
    `<a class="btn issues-inbox" href="${esc(href("inbox"))}" data-cd="inbox-button" data-n="${inbox}" title="What nobody has triaged yet">${IC.inbox}The inbox<span class="cnt">${inbox}</span></a>` +
    `<button type="button" class="btn primary" data-do="new-issue" data-cd="new-issue" title="Write a new issue (n)">${IC.plus}New issue</button>`;
  if (starsRead) {
    f.spage = String(pageOf(now.starred.length, PER.starred, f.spage).page);
    f.page = String(pageOf(now.rest.length, PER.rest, f.page).page);
  }
  const order = [...now.starred, ...now.rest].map((r) => r.name);
  root.querySelector("[data-f=layout]").classList.toggle("folded", facetsFolded());
  root.querySelector("[data-f=facets]").innerHTML = listFacets({
    id: "issues",
    kind: "issue",
    rows: all,
    f,
    tests: TESTS,
    products,
    projects: projects.filter((p) => !p.unreadable),
    projectValues: (r) => (r.projects.length ? r.projects : [NO_PROJECT]),
    noProject: "In no project",
    onMenu: (facet, values) => change({ [facet]: facet === "label" ? values : values[0] || "", spage: "1", page: "1" }),
    redraw: () => keepPlace(root, draw),
  });
  root.querySelector("[data-f=bar]").innerHTML = barHtml(order, view);
  root.querySelector("[data-f=sections]").innerHTML = listSections({
    id: "issues",
    kind: "issue",
    rowHtml,
    onPage: (sec, page) => change({ [sec === "starred" ? "spage" : "page"]: String(page) }),
    sections: [
      { id: "starred", title: "Starred", rows: now.starred, page: f.spage, problem: starred.problem ? starred.problem.message : null, hint: `The issues you starred that the filters keep, ${PER.starred} to a page. A star is yours alone, set and taken away on a row or on the issue's page.`, none: "No starred issue is kept by the filters. A star on a row, or s on the row under the cursor, puts it here." },
      { id: "rest", title: "Everything else", rows: now.rest, page: f.page, hint: `Every other issue the filters keep, ${PER.rest} to a page.`, none: "No other issue is kept by the filters." },
    ],
  });
  if (starsRead) writeParams(f, DEFAULTS);
}

function rowHtml(r) {
  const t = talks[r.name];
  return issueLine(r, {
    lead: rowCheck("issues", r.name),
    star: star("issue", r.name, { on: starred.names.has(r.name), problem: starred.problem }),
    offered: r.product ? offered.get(r.product.name) || [] : [],
    titles,
    waiting: t ? t.waiting : 0,
    current: r.name === cursor,
    labelHref,
  });
}

// Rule 239: a label of a row is the list's address with it added to the filters shown, at the first page of each
// section; one among the filters already is no link.
const labelHref = (l) => (f.label.includes(l) ? null : `${href("issues")}?${queryOf({ ...f, label: [...f.label, l], spage: "1", page: "1" }, DEFAULTS)}`);
// A plain click adds the label in place, as a facet's choice does; one with a modifier is the browser's.
function labelFilter(el, e) {
  if (e.type !== "click" || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  change({ label: [...f.label, el.dataset.label], spage: "1", page: "1" });
}

// The actions on the issues checked: their state, their labels and the projects that name them.
function actions(names) {
  const byName = new Map(all.map((r) => [r.name, r]));
  const list = names.map((n) => byName.get(n)).filter(Boolean);
  const offers = [...new Set(list.flatMap((r) => (r.product ? offered.get(r.product.name) || [] : [])))];
  return [stateAction(list), labelAction(list, { offered: offers, known }), projectAction(list, { projects })];
}

function barHtml(order, view) {
  const byState = counts(all, f, TESTS, "state", (r) => [isOpen(r.state) ? "open" : "closed", "all"]);
  return listBar({
    id: "issues",
    states: [
      { value: "open", label: "Open", n: byState.get("open") || 0, icon: IC.issue },
      { value: "closed", label: "Closed", n: byState.get("closed") || 0, icon: IC.check },
      { value: "all", label: "All", n: byState.get("all") || 0, icon: IC.lines },
    ],
    state: f.state,
    sort: { id: "sort", label: "Sort", choices: SORTS, chosen: [f.sort], def: "activity" },
    tail: viewPin(pinned, view),
    select: { rows: order, all: order, actions, onSelect: () => keepPlace(root, draw) },
    onState: (v) => change({ state: v, spage: "1", page: "1" }),
    onMenu: (id, values) => change({ sort: values[0] || "activity", spage: "1", page: "1" }),
    onSearch: (q) => change({ q: q.trim(), spage: "1", page: "1" }),
  });
}

function change(to) {
  Object.assign(f, to);
  keepPlace(root, draw);
}

function key(e) {
  return keyed(e.key);
}
// What a key does, which the palette's commands run too.
function keyed(k) {
  const list = [...root.querySelectorAll("[data-cd=issue-row]")];
  if (k === "j" || k === "k") {
    const now = step(list, k === "j" ? 1 : -1);
    if (now) cursor = now.dataset.name;
    return true;
  }
  if (k === "Enter" || k === "x" || k === "s") {
    const now = list.find((r) => r.getAttribute("aria-current") === "true");
    if (!now) return false;
    if (k === "x") toggleCheck("issues", now.dataset.name);
    else if (k === "s") {
      const b = now.querySelector("[data-cd=star]");
      if (b && !b.disabled) b.click();
    } else {
      const origin = originOf(now.closest("[data-cd=section]"));
      if (origin) record(origin);
      location.href = href("issue", now.dataset.name);
    }
    return true;
  }
  if (k === "/") {
    root.querySelector("[data-cd=list-search]").focus();
    return true;
  }
  if (k === "n") {
    newIssue();
    return true;
  }
  return false;
}

// New issue's reveal: the first page of the section the new issue stands in, with the state that shows it.
function showMade(name, state) {
  cursor = name;
  reveal = name;
  if (f.state !== "all" && isOpen(state) !== (f.state === "open")) f.state = isOpen(state) ? "open" : "closed";
  f[starred.names.has(name) ? "spage" : "page"] = "1";
}

// A new issue of a product, in the state chosen, todo unless another is; one in the inbox goes to the inbox.
async function newIssue() {
  let issues;
  try {
    issues = await rows("issue");
  } catch (err) {
    return failed(err);
  }
  const def = f.product && f.product !== NO_PRODUCT ? f.product : products[0] ? products[0].name : "";
  let chosen = () => [];
  const option = (value, label, on) => `<option value="${esc(value)}"${on ? " selected" : ""}>${esc(label)}</option>`;
  dialog({
    id: "new-issue",
    title: "New issue",
    ok: "Create the issue",
    hint: "Writes one file in issues/",
    body:
      productField(products, { chosen: def }) +
      `<label class="ck-field"><span>Title</span><input class="ck-input" data-cd="field" data-field="title" placeholder="What is to be done or decided, in one line" autocomplete="off"></label>` +
      `<p class="ck-hint issues-name" data-cd="name-hint"></p>` +
      `<label class="ck-field"><span>State</span><select class="ck-input" data-cd="field" data-field="state">${ISSUE_STATES.map((s) => option(s, `${s}: ${MEANS[s].toLowerCase()}`, s === "todo")).join("")}</select></label>` +
      `<p class="ck-hint issues-note">You write it, so you say which it is. One in the state inbox goes to the inbox instead of this list; to report something, use the inbox.</p>` +
      `<label class="ck-field"><span>Text <span class="muted">Markdown, optional</span></span><textarea class="ck-input issues-ta" data-cd="field" data-field="text" rows="5" placeholder="What is to be done or decided"></textarea></label>` +
      labelsFieldHtml() +
      `<p class="ck-hint">It is in no project yet: a project can include it from its board, or from the issue's own page.</p>` +
      `<p class="ck-hint warn" data-cd="ck-error" hidden></p>`,
    onOpen(box) {
      chosen = labelsField(box, () => products.find((x) => x.name === box.querySelector("[data-field=product]").value) || null);
      nameHint(box, issues, { tail: "The name never changes; the title can." });
      box.querySelector("[data-field=title]").focus();
    },
    async onOk(box) {
      const value = (k) => box.querySelector(`[data-field="${k}"]`).value;
      const fail = (words) => formError(box, words);
      const title = value("title").trim();
      if (!title) return fail("An issue needs a title.");
      const labels = chosen();
      let made;
      try {
        made = await create("issue", { title, text: value("text"), product: value("product"), state: value("state"), labels });
      } catch (err) {
        return fail(err.message);
      }
      wrote("issue", made.name, `a new issue in the state ${esc(made.state)}`);
      if (made.state !== "inbox") showMade(made.name, made.state);
      return true;
    },
  });
}
