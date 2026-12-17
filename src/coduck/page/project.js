// The view of one project, at /projects/NAME: its head, with its state, title, product, labels, name, history, pin
// and the bar of its issues by state; then the tabs Board, Brief and Reviews. A project CoDuck cannot read shows
// what is wrong with its file and no board.
// Takes CoDuck from core.js, esc and plural from state.js, the requests from things.js, the pieces from ui.js, the bar,
// the blocked count, the pin and the pins from projects.js, the board from board.js, the comments on the brief and
// the word that the address moved from comments.js, the way back from way.js and command and clicking from
// commands.js, for its commands in the palette. Offers mount, refresh, keys, key.
import { CoDuck as R } from "./core.js";
import { esc, plural } from "./state.js";
import { viewAt, rows, set, text, add, remove, href, idOf, newest } from "./things.js";
import { wrote, failed, IC, ISSUE_STATES, OPEN_STATES, pill, chip, num, head, facts, help, empty, problemBox, renderText, editText, keepPlace, timeless, timesNow, readFailed, failedRead, readWorked, on, pick, closesOwn, zoomButton, zoom } from "./ui.js";
import { progressHtml, blockedHtml, pinButton, wirePins, pinsTold } from "./projects.js";
import { readBoard, boardQuery, setBoard, wireBoard, boardHtml, boardKey, onlyBlocked, boardOrigin, landBoard, boardNames, moreMark } from "./board.js";
import { commentsFor, wireComments, readMarks, addressMoved } from "./comments.js";
import { opens, taken } from "./way.js";
import { command, clicking } from "./commands.js";

export { mount, refresh, keys, key };

const keys = { title: "A project's board", rows: [["j k", "move"], ["x", "select the row"], ["Enter", "open the issue"], ["s", "state"], ["a", "accept a proposed issue"], ["Left Right", "fold or unfold its children"], ["Shift+J Shift+K", "move it down or up in its list"], ["n", "add an issue"], ["v", "switch the layout"], ["1 2 3", "Board, Brief, Reviews"], ["z", "on Brief, zoom the brief, or go back"]] };
const TABS = ["board", "brief", "reviews"];
const PRODUCT_NOTE = "The one product the project is about; its issues and reviews can be of any product.";
const NO_BOARD = "CoDuck shows none of the parts of a project whose file it cannot read, and offers no control that would rewrite it. The issues it names are still issues: they are found in the inbox, on their products and through the search.";
const NOT_HERE = "is not in this copy: it may be in another copy whose refs have not arrived. It stays in the file as written.";

let root = null;
let name = "";
let v = null;
let pinned = false;
let through = new Map();
// The listing's entries of the reviews by name: how far an open review is, which the project's view does not say.
let listed = new Map();
// The issue rows by name, for the issues that name a review on the tab Reviews.
let issueRows = new Map();
let tab = "board";
// The brief as the reader is writing it, or null while it is not being edited, and the options its editor is
// opened with on each draw, which keep the text it opened over.
let draft = null;
let brief = {};
let reopening = false;
let fetchAll = null;
let talk = null;
let counts = {};
// What the brief was last drawn from, or nothing while another tab or no brief is drawn.
let shown = "";
// Rule 197: the row the way back left, brought into sight on the first draw; the review it left stays marked.
let landing = null;
let marked = null;

const said = (what) => wrote("project", name, what);

async function load() {
  const [found, issues, told, products, projects, said, marks, entries] = await Promise.all([viewAt("project", name), rows("issue"), pinsTold(), rows("product"), rows("project"), talk.read(), readMarks(), rows("review").catch(() => [])]);
  return { found: found.view, version: found.version, issues, names: told.names, products, projects, said, marks, entries };
}

// The reviews the issues of the board name, each with those issues, as the project's view gives them. A refresh of
// the comments or of their counts that failed keeps what was drawn, and is the failure the view says.
function take(data) {
  v = data.found;
  pinned = data.names.includes(name);
  issueRows = new Map(data.issues.map((r) => [r.name, r]));
  through = new Map((v.reviewsThrough || []).map((r) => [r.name, { review: r, issues: r.issues.map((n) => issueRows.get(n) || { name: n, missing: true }) }]));
  listed = new Map(data.entries.map((r) => [r.name, r]));
  const failure = talk.take(data.said, data.version);
  if (data.marks.marks) counts = data.marks.marks;
  setBoard({ project: v, issues: data.issues, products: data.products, projects: data.projects, marks: counts.issues || {}, reviews: data.entries });
  return failure || data.marks.failure || null;
}

async function mount(el, params) {
  root = el;
  name = params.name;
  fetchAll = newest(load);
  const p = new URLSearchParams(location.search);
  tab = TABS.includes(p.get("tab")) ? p.get("tab") : "board";
  talk = commentsFor("project", name);
  talk.address(params.thread, params.message);
  // The address of a thread opens the brief, where the comments are.
  if (params.thread) tab = "brief";
  readBoard(p);
  const back = taken();
  if (back && back.kind === "issue" && tab === "board") {
    landBoard(back.name);
    landing = back.name;
  }
  if (back && back.kind === "review" && tab === "reviews") marked = landing = back.name;
  opens(root, origin);
  projectCommands();
  wirePins();
  wireBoard(root, redraw);
  wireComments(redraw, fromAddress);
  const click = (fn) => (b, e) => e.type === "click" && fn(b, e);
  on(
    "project-tab",
    click((b) => setTab(b.dataset.tab)),
  );
  on(
    "project-close",
    click(() => set("project", name, "state", "closed").then(() => said("state open becomes closed"), failed)),
  );
  on(
    "project-reopen",
    click(() => set("project", name, "state", "open").then(() => said("state closed becomes open"), failed)),
  );
  on(
    "blocked-link",
    click((b, e) => {
      e.preventDefault();
      tab = "board";
      onlyBlocked();
      redraw();
    }),
  );
  on(
    "to-reviews",
    click((b, e) => {
      e.preventDefault();
      setTab("reviews");
    }),
  );
  on(
    "add-review",
    click((b) => {
      if (closesOwn(b, "review")) return;
      return pick.review(b, {
        exclude: v.reviews.map((r) => r.name),
        again: true,
        caption: "Reviews of any product. It goes at the end of the project's reviews; the review itself does not change.",
        onPick: (r) => add("project", name, "reviews", [r]).then(() => said(`reviews gains ${esc(r)}`), failed),
      });
    }),
  );
  on(
    "review-remove",
    click((b) => remove("project", name, "reviews", [b.dataset.name]).then(() => said(`reviews loses ${esc(b.dataset.name)}`), failed)),
  );
  on(
    "brief-edit",
    click(() => {
      draft = v.text || "";
      brief = {};
      redraw();
    }),
  );
  await reload(false);
}

async function refresh() {
  if (root) await reload(true);
}

async function reload(again) {
  let data;
  try {
    data = await fetchAll();
  } catch (err) {
    // A read that fails for a moment keeps what is shown; a project that is gone says so.
    if (v && err.status !== 404) failedRead(root, err, true);
    else gone(err);
    return;
  }
  if (!data) return;
  const drawnBefore = !!v;
  const failure = take(data);
  if (failure && drawnBefore) failedRead(root, failure, true);
  else readWorked();
  if (!again) draw();
  else if (tab === "brief" && !v.unreadable && briefKey(`${headHtml()}${tabsHtml()}${briefHtml()}`) === shown) timesNow(root);
  else redraw();
  land();
}

// The brief, which holds the comments, as it was drawn from what was read: a refresh that read the same draws it not
// again, so that the one after a post, which drew its comment at once, keeps the selection and the controls under
// the reader. The board and the reviews draw again on every change, as every list does.
const briefKey = (html) => JSON.stringify([timeless(html), v.text, talk.drawnFrom()]);

// The first draw may be the watch's, whose read overtook the one of mount.
function land() {
  if (!landing || !v || v.unreadable) return;
  const hooks = tab === "board" ? "[data-cd=board-row], [data-cd=board-card]" : "[data-cd=review-row]";
  const at = [...root.querySelectorAll(hooks)].find((x) => x.dataset.name === landing);
  landing = null;
  if (at) at.scrollIntoView({ block: "center" });
  else if (tab === "board") landBoard(null);
  else marked = null;
}

// Rule 193: a row of the board or of the tab Reviews that opens its own thing records the tab's rows.
function origin(el, thing) {
  const row = el.closest("[data-cd=board-row], [data-cd=board-card], [data-cd=review-row]");
  if (!v || !row || row.dataset.name !== thing.name) return null;
  if (tab === "board" && thing.kind === "issue") return boardOrigin();
  if (tab === "reviews" && thing.kind === "review") return { label: `${v.title}: reviews`, kind: "review", rows: tabReviews().filter((r) => r.here).map((r) => r.name) };
  return null;
}

function gone(err) {
  v = null;
  root.innerHTML = readFailed(err, { kind: "project", name });
}

const redraw = () => v && keepPlace(root, draw);

// The query of the address as syncUrl wrote it last.
let written = "";
function syncUrl() {
  const q = new URLSearchParams();
  if (tab !== "board") q.set("tab", tab);
  boardQuery(q);
  const query = q.toString();
  // A thread's address names the brief; on another tab the address is the project's own, with no thread marked and
  // no anchor of the thread's.
  const page = R.thingHere(location.pathname);
  const leaves = tab !== "brief" && !!(page && page.thread);
  if (leaves) talk.address(null);
  written = query ? `?${query}` : "";
  history.replaceState(history.state, "", `${leaves ? href("project", name) : location.pathname}${written}${leaves ? "" : location.hash}`);
  addressMoved();
}

// Back and Forward within the page come to an address as a load does: the tab it names, the brief for a thread, and
// the board as the address filters it. An address whose tab and query are those drawn needs no draw. The comments call
// this before they mark the thread and put the reader's place back.
function fromAddress() {
  if (!root || !root.isConnected || !v || v.unreadable) return;
  const p = new URLSearchParams(location.search);
  const page = R.thingHere(location.pathname);
  const to = page && page.thread ? "brief" : TABS.includes(p.get("tab")) ? p.get("tab") : "board";
  if (to === tab && location.search === written) return;
  readBoard(p);
  if (page && page.thread) talk.address(page.thread, page.message);
  tab = to;
  redraw();
}

function setTab(to) {
  if (!TABS.includes(to) || to === tab) return;
  tab = to;
  redraw();
}

const total = () => ISSUE_STATES.reduce((a, s) => a + ((v.counts || {})[s] || 0), 0);
const named = () => [...new Set(v.reviews.map((r) => r.name))];
const reviewCount = () => named().length + through.size;

function draw() {
  document.title = `${idOf(v.name)}: ${v.title}: CoDuck`;
  shown = "";
  if (v.unreadable) {
    root.innerHTML = `<div class="ck-wrap project-page">${problemBox(v)}${head("project", v, {
      state: pill.project(null, { name: v.name }),
      line: [facts.product("project", v), facts.labels("project", v)],
      quiet: [facts.name("project", v), facts.history(v)],
    })}<div class="project-body"><p class="project-hint" data-cd="no-board">${NO_BOARD}</p></div></div>`;
    return;
  }
  const typed = root.querySelector("[data-cd=brief] [data-cd=text-input]");
  if (draft !== null && typed) draft = typed.value;
  // An editor open when the page is drawn again is opened again by keepPlace, with its caret, its scroll and the focus.
  reopening = !!typed;
  const body = tab === "board" ? boardHtml() : tab === "brief" ? briefHtml() : reviewsHtml();
  const top = `${headHtml()}${tabsHtml()}`;
  root.innerHTML = `<div class="ck-wrap project-page${v.state === "closed" ? " project-isclosed" : ""}">${top}<div class="project-body project-${tab}">${body}</div></div>`;
  if (tab === "brief") {
    placeBrief();
    talk.paint(root, { text: v.text || "" });
    shown = briefKey(`${top}${body}`);
  }
  syncUrl();
}

function headHtml() {
  const closed = v.state === "closed";
  const stateButton = closed
    ? '<button type="button" class="btn sm" data-cd="project-reopen" data-do="project-reopen" title="Set the state open">Open again</button>'
    : '<button type="button" class="btn sm" data-cd="project-close" data-do="project-close" title="Set the state closed. Its issues keep their states.">Close the project</button>';
  const open = OPEN_STATES.reduce((a, s) => a + ((v.counts || {})[s] || 0), 0);
  const kept = open ? `${plural(open, "issue")} on its board ${open === 1 ? "is" : "are"} still open, as written in ${open === 1 ? "its file" : "their files"}.` : "closing it changed none of its issues.";
  const notice = closed ? `<div class="project-closed" data-cd="closed-notice">${IC.project}<span><b>This project is closed.</b> It can still be read and changed, and opened again. Its state is its own: ${kept}</span><button type="button" class="btn sm" data-cd="project-reopen" data-do="project-reopen">Open again</button></div>` : "";
  const n = reviewCount();
  const here = [...named(), ...through.keys()].filter((r) => listed.has(r));
  const live = here.filter((r) => listed.get(r).state === "open").length;
  const words = here.length ? `${plural(live, "open review")} of ${n}` : `${plural(n, "review")} named, none in this copy`;
  const reviews = n ? `<a class="ck-mark project-link" data-cd="reviews-named" data-do="to-reviews" data-n="${n}" href="${esc(href("project", name, { tab: "reviews" }))}" title="${plural(named().length, "review")} named by the project, ${through.size} by its issues">${IC.review}${words}</a>` : "";
  return `${problemBox(v)}${notice}${head("project", v, {
    state: pill.project(v.state, { menu: v.name }),
    side: `${pinButton(v.name, v.title, pinned, { label: true })}${stateButton}`,
    line: [facts.product("project", v, PRODUCT_NOTE), facts.labels("project", v)],
    quiet: [facts.name("project", v), facts.history(v)],
  })}<div class="project-prog">${progressHtml(v.counts, { wide: true, lead: (k) => `${plural(k, "issue")} on the board:` })}${blockedHtml(v, { do: "blocked-link", cls: "project-link" })}${reviews}</div>`;
}

// The open threads on the project, from its comments, or from the counts of all comments while its own cannot be
// read.
const briefCount = () => (talk.open() != null ? talk.open() : (counts.projects && counts.projects[name] ? counts.projects[name].open : 0));

function tabsHtml() {
  const tabs = [
    ["board", IC.tree, "Board", total(), "The issues of the project, in its order"],
    ["brief", IC.file, "Brief", briefCount(), "The brief: what the project is for, and its open threads"],
    ["reviews", IC.review, "Reviews", reviewCount(), "The reviews the project names, and those its issues name"],
  ];
  const one = ([k, icon, label, n, title], i) =>
    `<button type="button" role="tab" class="tab${tab === k ? " on" : ""}" data-cd="project-tab" data-do="project-tab" data-tab="${k}"${n != null ? ` data-n="${n}"` : ""} aria-selected="${tab === k}" title="${esc(title)} (${i + 1})">${icon}${label}${n != null ? `<span class="cnt">${n}</span>` : ""}</button>`;
  return `<div class="project-tabs" role="tablist">${tabs.map(one).join("")}</div>`;
}

function briefHtml() {
  const edit = draft === null ? `<button type="button" class="btn xs" data-cd="text-edit" data-do="brief-edit" title="Edit the brief as Markdown">${IC.pencil}Edit</button>` : "";
  return `<section class="ck-card project-brief" data-cd="brief"><div class="ck-card-head">${IC.file}<code class="project-path">${esc(v.path)}</code>${help("The brief: the text below the title of the project's file, as Markdown. Its links to other files of the state repository open their pages. To comment on a passage, select its words and press the button beside its paragraph; without a selection the thread is on the paragraph's first sentence. A thread shows under its paragraph.", "About the brief")}<span class="grow"></span>${zoomButton("brief", `data-do="zoom"`, "btn xs", "z")}${edit}</div><div class="ck-card-body"><div class="project-md" data-cd="text-body"></div></div></section><div class="project-comments comments-slot"></div>`;
}

// The brief is drawn as an element, and while it is edited the editor stands in its place.
function placeBrief() {
  const body = root.querySelector("[data-cd=text-body]");
  if (!body) return;
  if ((v.text || "").trim()) body.append(renderText(v.text, v.path));
  else body.innerHTML = '<p class="muted">The project has no brief yet. Edit writes one below its title.</p>';
  if (draft === null || reopening) return;
  editText(body, Object.assign(brief, {
    text: draft,
    path: v.path,
    save: (to, over) => text("project", name, to, over),
    saved: () => {
      draft = null;
      said("the text below the title changes");
    },
    onCancel: () => {
      draft = null;
      redraw();
    },
  }));
}

// A review the project's tab lists: here, its state, title, id and product, and what the row says it is named by; a
// name that is no review in this copy, not here. tools stand at the right edge.
function reviewRow(r, by, tools) {
  const right = tools ? `<div class="ck-row-side">${tools}</div>` : "";
  if (!r.here) return `<div class="ck-row project-rrow bad" data-cd="review-row" data-name="${esc(r.name)}" data-keep="review:${esc(r.name)}"><div class="ck-row-body"><div class="ck-row-meta">${chip.review(r.name)}<span>${NOT_HERE}</span>${by}</div></div>${right}</div>`;
  const entry = listed.get(r.name);
  const state = pill.review(r.state, entry ? entry.status : null, entry ? entry.relation : null, entry ? entry.head : null, entry && entry.recorded ? entry.recorded.head : null);
  const title = `<a class="ck-row-t" href="${esc(href("review", r.name))}" title="${esc(r.title)}">${esc(r.title)}</a>${num(r.name)}`;
  return `<div class="ck-row project-rrow${r.state === "open" ? "" : " closed"}" data-cd="review-row" data-name="${esc(r.name)}" data-keep="review:${esc(r.name)}"${r.name === marked ? ' aria-current="true"' : ""}><div class="ck-row-state">${state}</div><div class="ck-row-body"><div class="ck-row-top ck-tl">${title}</div><div class="ck-row-meta">${chip.product(r.product)}${by}</div></div>${right}</div>`;
}

// The reviews of the tab Reviews in the order they stand: those the project names, then those its issues name.
const ownReviews = () => [...new Map(v.reviews.map((r) => [r.name, r])).values()];
const tabReviews = () => [...ownReviews(), ...[...through.values()].map((x) => x.review)];

// Rule 241: the issues on the board that name a review, in the board's order, two of them and "+N".
function namedByHtml(names) {
  const order = boardNames();
  const on = order.filter((n) => names.includes(n));
  if (!on.length) return "";
  const row = (n) => issueRows.get(n) || { name: n, missing: true };
  const others = on.slice(2).map((n) => `${n}: ${row(n).title || n}`);
  return `<span class="project-by-list" data-cd="review-issues" data-n="${on.length}"><span class="project-by">named by</span>${on.slice(0, 2).map((n) => chip.issue(row(n), { max: 44 })).join("")}${moreMark(others)}</span>`;
}

function reviewsHtml() {
  const own = ownReviews();
  const cross = (n) => `<button type="button" class="icon-btn project-rm" data-do="review-remove" data-cd="review-remove" data-name="${esc(n)}" title="Take it out of the reviews of ${esc(v.path)}; the review itself does not change">${IC.x}</button>`;
  const naming = (r) => {
    const entry = listed.get(r.name);
    return entry && !entry.refused ? entry.partOf.issues : [];
  };
  const ownRows = own.map((r) => reviewRow(r, r.here ? namedByHtml(naming(r)) : "", cross(r.name))).join("");
  const byRows = [...through].map(([, x]) => reviewRow(x.review, namedByHtml(x.issues.map((i) => i.name)), "")).join("");
  const add = `<span class="grow"></span><button type="button" class="btn sm" data-do="add-review" data-cd="add-review" title="Name a review of any product in the project's reviews, at the end">${IC.plus}Add review</button>`;
  const section = (which, title, n, note, rowsHtml, none, tools) =>
    `<section class="project-sec" data-cd="reviews-section" data-section="${which}" data-n="${n}"><h2 class="project-sec-h">${title}<span class="muted">${n}</span>${help(note, `About ${title.toLowerCase()}`)}${tools || ""}</h2>${rowsHtml || empty(none)}</section>`;
  return (
    section("named", "Named by the project", own.length, `The <code>reviews</code> field of <code>${esc(v.path)}</code> names these, in this order. A review can be of any product, and shows its own; a name that is no review in this copy ${esc(NOT_HERE)}`, ownRows, "The project names no review itself.", add) +
    section("through", "Through its issues", through.size, "Reviews that the issues on its board name, children included, each written in the file of the issue that names it, where it is taken out.", byRows, "No issue on the board names a review.")
  );
}

function key(e) {
  return keyed(e.key);
}
// What a key does, which the palette's commands run too.
function keyed(k) {
  if (!v || v.unreadable) return false;
  if (k === "z" && tab === "brief") {
    zoom("brief");
    return true;
  }
  if (["1", "2", "3"].includes(k)) {
    setTab(TABS[Number(k) - 1]);
    return true;
  }
  return tab === "board" ? boardKey(k) : false;
}

// The commands of a project in the palette, each its key or a control of the page.
function projectCommands() {
  const one = (k, id, title, words, when, field = false) => command({ id: `project-${id}`, where: "A project", title, words, keys: k, field, when: () => !!v && !v.unreadable && when(), run: () => keyed(k) });
  one("1", "board", "Board", "tab issues", () => tab !== "board");
  one("2", "brief", "Brief", "tab text comments", () => tab !== "brief");
  one("3", "reviews", "Reviews of the project", "tab", () => tab !== "reviews");
  one("n", "add-issue", "Add an issue to the board", "new create", () => tab === "board");
  one("v", "layout", "Switch the layout of the board", "order state columns cards", () => tab === "board");
  one("z", "zoom", "Zoom the brief, or go back", "full window wide", () => tab === "brief", true);
  const row = () => tab === "board" && !!root.querySelector("[data-cd=board-row][aria-current=true], [data-cd=board-card][aria-current=true]");
  one("Enter", "open", "Open the issue marked", "row cursor page", row);
  one("s", "state", "The state of the issue marked", "row cursor", row);
  one("a", "accept", "Accept the issue marked", "row cursor proposed triage", () => row() && !!root.querySelector("[aria-current=true] [data-cd=accept]"));
  one("x", "check", "Select the issue marked, or let it go", "row cursor check", row);
  command({ id: "project-accept-all", where: "A project", title: "Accept all the proposed issues", words: "triage todo", ...clicking("[data-cd=accept-all]") });
  command({ id: "project-pin", where: "A project", title: "Pin the project, or unpin it", words: "home", ...clicking("[data-cd=head] [data-cd=pin]") });
  command({ id: "project-title", where: "A project", title: "Change the title", words: "rename", ...clicking("[data-cd=head] [data-cd=title-edit]") });
  command({ id: "project-edit", where: "A project", title: "Edit the brief", words: "text markdown write", ...clicking("[data-cd=brief] [data-cd=text-edit]") });
}
