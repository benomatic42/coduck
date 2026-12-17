// The view Projects, at /projects: the pinned projects as tiles, then every project in one flat list by latest
// activity, each with the bar of its issues by state and how many of them are blocked; and what the page of one
// project shares with it: that bar, the blocked count and the pin.
// Takes esc and plural from state.js, the requests from things.js, the pieces from ui.js, the list pattern from
// listbar.js and command from commands.js, which it gives its keys as commands of the palette. Offers mount,
// refresh, keys, key, and progressHtml, blockedHtml, pinButton, wirePins and pinsTold for project.js and board.js.
import { esc, plural } from "./state.js";
import { rows, pins, problems, create, pin, href, newest } from "./things.js";
import { failed, wrote, look, productField, IC, ISSUE_STATES, OPEN_STATES, MEANS, matchesWords, chip, pill, num, person, time, help, empty, dialog, toast, keepPlace, failedRead, readWorked, nameHint, formError, on, productWords } from "./ui.js";
import { listSearch, listBar, readParams, writeParams, passes, counts, step, productKey, productChoices } from "./listbar.js";
import { command } from "./commands.js";

export { mount, refresh, keys, key, progressHtml, blockedHtml, pinButton, wirePins, pinsTold };

const keys = { title: "Projects", rows: [["j k", "move"], ["Enter", "open the project"], ["p", "pin or unpin it"], ["/", "search"], ["n", "new project"]] };

// The bar reads from what is done to what is not started, with the inbox and the cancelled ones last.
const BAR_ORDER = ["complete", "in progress", "paused", "todo", "proposed", "inbox", "cancelled"];
const SORTS = [
  { value: "activity", label: "Latest activity" },
  { value: "created", label: "Created" },
];
const DEFAULTS = { q: "", state: "open", product: "", label: [], sort: "activity" };
const TESTS = {
  state: (r, f) => r.state === f.state,
  product: (r, f) => !f.product || productKey(r) === f.product,
  label: (r, f) => f.label.every((l) => r.labels.includes(l)),
  q: (r, f) => matchesWords(`${r.name} ${r.title}`, f.q),
};
const UNREADABLE = "CoDuck cannot read this file, so it uses none of its fields and shows none of its parts. Its issues are still issues.";
const ABOUT = "A project is a unit of work on one product, with a brief. It names its issues, in the order of its board, and its reviews; those can be of any product.";

let root = null;
let f = null;
let all = [];
let pinned = [];
let pinsProblem = null;
let products = [];
let said = new Map();
let cur = null;
let fetchAll = null;

// ==== what the page of one project shares

// The bar of a project's issues by state, from the counts of its row, each issue of its board counted once; o.lead
// gives the words before the counts from the number of issues, o.wide lays the bar and its counts in one line.
function progressHtml(c, o) {
  const opts = o || {};
  const by = c || {};
  const total = ISSUE_STATES.reduce((a, s) => a + (by[s] || 0), 0);
  const shown = BAR_ORDER.filter((s) => by[s]);
  const segs = shown.map((s) => `<i class="projects-seg ${look(s)}" data-cd="progress-seg" data-state="${esc(s)}" data-n="${by[s]}" style="flex-grow:${by[s]}" title="${by[s]} ${esc(s)}: ${esc(MEANS[s].toLowerCase())}"></i>`).join("");
  const summary = total ? shown.map((s) => `${by[s]} ${s}`).join(", ") : "No issues yet";
  const open = OPEN_STATES.reduce((a, s) => a + (by[s] || 0), 0);
  const ip = by["in progress"] || 0;
  const dot = ' <span class="projects-dot" aria-hidden="true">·</span> ';
  const one = (html) => `<span class="projects-c">${html}</span>`;
  const words = total
    ? `${one(`<b>${open}</b> open${ip ? ` <span class="projects-sub">(${ip} in progress)</span>` : ""}`)}${dot}${one(`<b>${by.complete || 0}</b> complete`)}${by.cancelled ? `${dot}${one(`<b>${by.cancelled}</b> cancelled`)}` : ""}`
    : `<span class="projects-sub">${by.missing || by.unreadable ? "No issue it names can be read" : "Names no issues yet"}</span>`;
  const lead = opts.lead && total ? `<span class="projects-lead">${esc(opts.lead(total))}</span>` : "";
  return `<div class="projects-prog${opts.wide ? " wide" : ""}"><div class="projects-bar${total ? "" : " empty"}" data-cd="progress" data-total="${total}" title="${esc(summary)}">${segs}</div><div class="projects-counts" data-cd="progress-counts">${lead}${words}</div></div>`;
}

// How many open issues of the board an open issue blocks: a link to the board with only those, or the words that
// none is. o.do makes the link a control of the page it is on, o.cls adds to its classes.
function blockedHtml(r, o) {
  const opts = o || {};
  if (!r.blocked) return `<span class="projects-none" data-cd="none-blocked">${IC.block}none blocked</span>`;
  const act = opts.do ? ` data-do="${esc(opts.do)}"` : "";
  return `<a class="ck-mark blocked${opts.cls ? ` ${opts.cls}` : ""}" data-cd="blocked-link"${act} data-n="${r.blocked}" href="${esc(href("project", r.name, { blocked: true }))}" title="Open issues on its board that an open issue blocks; opens the board with only these">${IC.block}${r.blocked} blocked</a>`;
}

// The pin of a project, with the title its toast names; o.label says Pin or Pinned beside it, as a project's head.
function pinButton(name, title, isOn, o) {
  const labelled = o && o.label;
  const what = isOn ? "Unpin it: it leaves the top of Projects and Home" : "Pin it: it shows at the top of Projects and on Home";
  return `<button type="button" class="projects-pin${isOn ? " on" : ""}${labelled ? " btn sm" : ""}" data-cd="pin" data-do="pin" data-name="${esc(name)}" data-title="${esc(title || "")}" aria-pressed="${!!isOn}" title="${what}">${IC.pin}${labelled ? (isOn ? "Pinned" : "Pin") : ""}</button>`;
}

// The pins as Projects and a project read them: the names, or none and the refusal of a pins file CoDuck cannot
// read, which says why in place of the tiles, so that the pins file never keeps a page from drawing.
const pinsTold = () => pins().then((names) => ({ names, problem: null }), (err) => (err.status === 409 ? { names: [], problem: err.message } : Promise.reject(err)));

// A pin writes the pins file on the box alone; the page follows it through the watch like any other change.
function setPin(name, title, want) {
  return pin(name, want).then(
    () => toast(want ? `Pinned <b>${esc(title)}</b>: it shows at the top of Projects and on Home.` : title ? `Unpinned <b>${esc(title)}</b>. It stays in the list of projects.` : `Unpinned <code>${esc(name)}</code>, the name of no project.`),
    failed,
  );
}

function wirePins() {
  on("pin", (el, e) => {
    if (e.type === "click") return setPin(el.dataset.name, el.dataset.title, el.getAttribute("aria-pressed") !== "true");
  });
}

// ==== the list

// The problems are read beside the rows, so that a row CoDuck cannot read can say why without a second round.
async function load() {
  const [found, told, made, listed] = await Promise.all([rows("project"), pinsTold(), rows("product"), problems().catch(() => [])]);
  const paths = new Set(found.filter((r) => r.unreadable).map((r) => r.path));
  const words = new Map();
  for (const p of listed) if (paths.has(p.path) && !words.has(p.path)) words.set(p.path, p.words);
  return { found, told, made, words };
}

async function mount(el) {
  root = el;
  fetchAll = newest(load);
  f = readParams(DEFAULTS);
  if (!SORTS.some((s) => s.value === f.sort)) f.sort = DEFAULTS.sort;
  if (!["open", "closed"].includes(f.state)) f.state = DEFAULTS.state;
  wirePins();
  on("new-project", (b, e) => e.type === "click" && newProject());
  command({ id: "projects-new", where: "Projects", title: "New project", words: "create add", keys: "n", run: () => keyed("n") });
  command({ id: "projects-search", where: "Projects", title: "Search the projects", words: "filter find", keys: "/", when: () => !!root.querySelector("[data-cd=list-search]"), run: () => keyed("/") });
  const row = () => !!root.querySelector("[data-f=card] [data-cd=project-row][aria-current=true]");
  command({ id: "projects-open", where: "Projects", title: "Open the project marked", words: "row cursor page", keys: "Enter", when: row, run: () => keyed("Enter") });
  command({ id: "projects-pin", where: "Projects", title: "Pin the project marked, or unpin it", words: "row cursor home", keys: "p", when: row, run: () => keyed("p") });
  on("project-open", (row, e) => {
    if (e.type !== "click" || e.target.closest("a, button, input, select, textarea")) return;
    location.href = href("project", row.dataset.name);
  });
  await reload();
}

async function refresh() {
  if (root) await reload();
}

// The rows are read first, so that the redraw itself is one step and keeps the reader's place; only the newest
// read draws, and the first one that does draws the page around the list.
async function reload() {
  let data;
  try {
    data = await fetchAll();
  } catch (err) {
    failedRead(root, err, !!root.querySelector("[data-f=card]"), { title: "Projects" });
    return;
  }
  if (!data) return;
  readWorked();
  take(data);
  if (root.querySelector("[data-f=card]")) return keepPlace(root, draw);
  root.innerHTML = `<div class="ck-wrap projects-page">
    <div class="ck-head"><h1 data-cd="page-title">Projects</h1>${help(ABOUT, "About projects")}<span class="muted" data-cd="page-count" data-f="count"></span><span class="grow"></span><button type="button" class="btn primary" data-cd="new-project" data-do="new-project" title="Make a new project (n)">${IC.plus}New project</button></div>
    <div data-f="pins"></div>
    ${listSearch("projects", f.q, "Search the projects by title or name")}
    <div class="ck-lcard projects-list" data-f="card"></div>
  </div>`;
  draw();
}

function take(data) {
  all = data.found;
  pinned = data.told.names;
  pinsProblem = data.told.problem;
  products = data.made.filter((r) => !r.unreadable);
  said = data.words;
}

// Rule 201: Latest activity counts the comments too.
const atOf = (r) => ((f.sort === "created" ? r.created : r.activity || r.active || r.changed) || {}).at || "";

function draw() {
  const usable = all.filter((r) => !r.unreadable);
  const open = usable.filter((r) => r.state === "open").length;
  root.querySelector("[data-f=count]").textContent = `${plural(open, "open project")}, ${usable.length - open} closed`;
  root.querySelector("[data-f=pins]").innerHTML = pinsHtml();
  root.querySelector("[data-f=card]").innerHTML = cardHtml(usable);
  writeParams(f, DEFAULTS);
}

function cardHtml(usable) {
  const shown = usable.filter((r) => passes(r, f, TESTS)).sort((a, b) => (atOf(b) > atOf(a) ? 1 : atOf(b) < atOf(a) ? -1 : 0));
  const byState = counts(usable, f, TESTS, "state", (r) => r.state);
  const byProduct = counts(usable, f, TESTS, "product", productKey);
  const byLabel = counts(usable, f, TESTS, "label", (r) => r.labels);
  for (const l of f.label) if (!byLabel.has(l)) byLabel.set(l, 0);
  const bar = listBar({
    id: "projects",
    states: [
      { value: "open", label: "Open", n: byState.get("open") || 0, icon: IC.project },
      { value: "closed", label: "Closed", n: byState.get("closed") || 0, icon: IC.check },
    ],
    state: f.state,
    menus: [
      { id: "product", label: "Product", choices: productChoices(products, byProduct, f.product), chosen: f.product ? [f.product] : [] },
      { id: "labels", label: "Labels", multi: true, placeholder: "Filter labels", choices: [...byLabel.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([l, n]) => ({ value: l, label: l, n })), chosen: f.label },
    ],
    sort: { id: "sort", label: "Sort", choices: SORTS, chosen: [f.sort], def: DEFAULTS.sort },
    onState: (v) => change({ state: v }),
    onMenu: (id, values) => change(id === "product" ? { product: values[0] || "" } : id === "labels" ? { label: values } : { sort: values[0] || DEFAULTS.sort }),
    onSearch: (q) => change({ q: q.trim() }),
  });
  const filtered = !!(f.q || f.product || f.label.length);
  const none = empty(filtered ? `No ${f.state} project matches the filters.` : `No ${f.state} project.`, filtered || f.state !== "open" ? "" : "New project makes one.");
  const bad = f.state === "open" && !f.product && !f.label.length ? all.filter((r) => r.unreadable && matchesWords(`${r.name} ${r.title}`, f.q)) : [];
  const badHtml = bad.length
    ? `<div class="ck-lgroup projects-bad" data-cd="list-group" data-group="unreadable" data-n="${bad.length}"><div class="ck-lgroup-h projects-bad-h">${IC.alert}Files CoDuck cannot read<span class="muted">${plural(bad.length, "project")}</span></div>${bad.map(badRow).join("")}</div>`
    : "";
  return `${bar}${shown.map(row).join("") || none}${badHtml}`;
}

const current = (name) => (cur === name ? ' aria-current="true"' : "");

function row(p) {
  const closed = p.state === "closed";
  const labels = p.labels.length ? `<span class="ck-labels">${chip.labels(p.labels, { max: 4 })}</span>` : "";
  const act = p.activity || p.active || p.changed;
  const when = act ? `<span>active ${time(act.at)}</span><span class="projects-by">by ${person(act.by, { role: act.role })}</span>` : "";
  return `<div class="projects-row${closed ? " closed" : ""}" data-cd="project-row" data-do="project-open" data-name="${esc(p.name)}" data-state="${esc(p.state)}" data-keep="project:${esc(p.name)}"${current(p.name)}>
    <div class="projects-main">
      <div class="projects-top ck-tl"><a class="projects-t" data-cd="row-title" href="${esc(href("project", p.name))}" title="${esc(p.title)}">${esc(p.title)}</a>${num(p.name)}${closed ? pill.project("closed", { name: p.name }) : ""}${pinButton(p.name, p.title, pinned.includes(p.name))}</div>
      <div class="projects-meta">${chip.product(p.product)}${labels}</div>
    </div>
    ${progressHtml(p.counts, { lead: (n) => `${plural(n, "issue")}:` })}
    <div class="projects-marks">${blockedHtml(p)}</div>
    <div class="projects-when" data-cd="when" title="The latest change of its file or of an issue on its board">${when}</div>
  </div>`;
}

function badRow(p) {
  const what = said.get(p.path) || "CoDuck cannot read this file.";
  return `<div class="projects-row problem" data-cd="project-row" data-do="project-open" data-name="${esc(p.name)}" data-state="" data-keep="project:${esc(p.name)}"${current(p.name)}>
    <div class="projects-main">
      <div class="projects-top ck-tl"><a class="projects-t" data-cd="row-title" href="${esc(href("project", p.name))}" title="${esc(p.title)}">${esc(p.title)}</a>${num(p.name)}${pill.project(null, { name: p.name })}<code class="ck-id">${esc(p.path)}</code></div>
      <div class="projects-meta"><span class="ck-mark bad">${IC.alert}${esc(what)}</span></div>
    </div>
    <div class="projects-span">${UNREADABLE}</div>
  </div>`;
}

// The pinned projects as a row of square tiles, as a browser keeps its pinned sites; a pin of a name that is no
// project stays until it is unpinned.
function pinsHtml() {
  const byName = new Map(all.map((r) => [r.name, r]));
  const tiles = pinned.map((name) => tile(name, byName.get(name)));
  const body = pinsProblem ? `<p class="projects-nopin ck-bad" data-cd="pins-problem">${esc(pinsProblem)}</p>` : tiles.length ? `<div class="projects-tiles">${tiles.join("")}</div>` : `<p class="projects-nopin">${IC.pin}No project is pinned. The pin on a row puts the project here and on Home.</p>`;
  return `<section class="projects-pinned" data-cd="pins" data-n="${pinned.length}" aria-label="Pinned projects"><h2 class="projects-sec-h">Pinned<span class="muted">${pinned.length}</span><span class="lsec-hint">yours: they stand here and on Home, and stay in the list below</span></h2>${body}</section>`;
}

function tile(name, p) {
  if (!p) {
    return `<div class="projects-tile missing" data-cd="project-tile" data-name="${esc(name)}" data-missing="1" title="The pins name ${esc(name)}, which is the name of no project"><span class="projects-tile-ic">${IC.alert}</span><span class="projects-tile-t"><code>${esc(name)}</code></span><span class="projects-tile-m ck-bad">not found</span>${pinButton(name, "", true)}</div>`;
  }
  const meta = p.unreadable ? '<span class="ck-bad">cannot be read</span>' : `${esc(productWords(p.product))}${p.blocked ? `<span class="projects-tile-b" title="${p.blocked} blocked">${IC.block}${p.blocked}</span>` : ""}`;
  return `<div class="projects-tile${p.state === "closed" ? " closed" : ""}" data-cd="project-tile" data-do="project-open" data-name="${esc(name)}"><span class="projects-tile-ic">${IC.project}</span><a class="projects-tile-t" href="${esc(href("project", name))}" title="${esc(p.title)}">${esc(p.title)}</a><span class="projects-tile-m">${meta}</span>${pinButton(name, p.title, true)}</div>`;
}

function change(to) {
  Object.assign(f, to);
  keepPlace(root, draw);
}

function newProject() {
  const def = f.product && products.some((p) => p.name === f.product) ? f.product : products[0] && products[0].name;
  dialog({
    id: "new-project",
    title: "New project",
    ok: "Create the project",
    hint: "Writes one file in projects/, in the state open",
    body: `${productField(products, { chosen: def })}
      <p class="ck-hint projects-fhint">The one product the project is about. Its issues and reviews can be of any product.</p>
      <label class="ck-field"><span>Title</span><input class="ck-input" data-cd="field" data-field="title" placeholder="What the project is called" autocomplete="off"></label>
      <p class="ck-hint projects-fhint" data-cd="name-hint"></p>
      <label class="ck-field"><span>Brief <span class="muted">Markdown, optional</span></span><textarea class="ck-input projects-brief" data-cd="field" data-field="text" rows="6" placeholder="What the project is for, in a few sentences"></textarea></label>
      <p class="ck-hint">It names no issues yet: add them on its board, existing ones of any product or new ones.</p>
      <p class="ck-hint warn" data-cd="ck-error" hidden></p>`,
    onOpen(box) {
      nameHint(box, all, { tail: "The name never changes; the title can.", empty: "Its name is made from the title when it is created, and never changes after." });
      box.querySelector("[data-field=title]").focus();
    },
    async onOk(box) {
      const field = (k) => box.querySelector(`[data-field=${k}]`);
      const fail = (words) => formError(box, words);
      const title = field("title").value.trim();
      if (!title) {
        field("title").focus();
        return fail("A project needs a title.");
      }
      if (!field("product").value) return fail("A project needs a product; add one under Products first.");
      try {
        const made = await create("project", { product: field("product").value, title, text: field("text").value });
        cur = made.name;
        Object.assign(f, { q: "", label: [], state: "open" });
        if (f.product && f.product !== field("product").value) f.product = "";
        const search = root.querySelector("[data-cd=list-search]");
        if (search) search.value = "";
        wrote("project", made.name, "a new open project");
        return true;
      } catch (err) {
        return fail(err.message);
      }
    },
  });
}

function key(e) {
  return keyed(e.key);
}
// What a key does, which the palette's commands run too.
function keyed(k) {
  const list = [...root.querySelectorAll("[data-f=card] [data-cd=project-row]")];
  const at = list.find((r) => r.getAttribute("aria-current") === "true");
  if (k === "j" || k === "k") {
    const now = step(list, k === "j" ? 1 : -1);
    if (now) cur = now.dataset.name;
    return !!now;
  }
  if (k === "Enter" && at) {
    location.href = href("project", at.dataset.name);
    return true;
  }
  if (k === "p" && at) {
    const b = at.querySelector("[data-cd=pin]");
    if (b) setPin(b.dataset.name, b.dataset.title, b.getAttribute("aria-pressed") !== "true");
    return !!b;
  }
  const search = root.querySelector("[data-cd=list-search]");
  if (k === "/" && search) {
    search.focus();
    return true;
  }
  if (k === "n") {
    newProject();
    return true;
  }
  return false;
}
