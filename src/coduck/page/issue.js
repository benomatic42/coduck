// The view of one issue, at /issues/NAME and at the address of one of its threads: what does not fit in its file and
// whether it is blocked, its head with its star, its text edited as Markdown beside a preview, the header as written,
// the comments, and beside them what it names and what names it. Taking a name out of a section goes through a menu on its row,
// never one click. A row of a section that opens a thing records where it was opened from, and the way back marks
// it again.
// Takes CoDuck from core.js, esc and plural from state.js, the requests and names from things.js, the pieces and
// behaviours from ui.js, the comments from comments.js, the origin of the way back from way.js and command and
// clicking from commands.js, for its commands in the palette. Offers mount, refresh, keys and key.
import { CoDuck as R } from "./core.js";
import { esc, plural } from "./state.js";
import { viewAt, rows, stars, loops, text, add, remove, move, create, href, pathOf, idOf, newest } from "./things.js";
import { wrote, failed, IC, isOpen, pill, dot, chip, num, head, star, starClicked, facts, sideHead, problemBox, renderText, keepPlace, timeless, timesNow, failedRead, readWorked, nameHint, formError, productField, on, pick, dialog, editText, menu, closeMenu, closesOwn, zoomButton, zoom } from "./ui.js";
import { commentsFor, wireComments } from "./comments.js";
import { opens, taken } from "./way.js";
import { command, clicking } from "./commands.js";

export { mount, refresh, keys, key };

const keys = { title: "An issue", rows: [["z", "zoom the text, or go back"]] };

// z: Zoom of the text, as the button in its head.
function key(e) {
  return keyed(e.key);
}
// What a key does, which the palette's commands run too.
function keyed(k) {
  if (k !== "z") return false;
  zoom("issue");
  return true;
}
const KNOWN = new Set(["product", "state", "labels", "children", "reviews", "blocked-by", "pull-requests"]);
const PRODUCT_NOTE = "Another product moves the issue: its file stays where it is, and it keeps its labels.";
const PULL = /^([\w.-]+)\/([\w.-]+)#(\d+)$/;
// Rule 6.5: the sections whose rows record an origin, with the kind of thing they open and the words of its label.
const SIDES = { reviews: ["review", "reviews"], children: ["issue", "children"], part: ["issue", "part of"], "blocked-by": ["issue", "blocked by"], blocks: ["issue", "blocks"] };

let root = null;
let name = "";
let v = null;
let byName = new Map();
let loop = null;
let drawn = false;
let fieldsOpen = false;
let fetchView = null;
let talk = null;
// The listing's entries of the reviews by name: how far an open review is, which the issue's view does not say.
let listed = new Map();
// Rule 186: whether the reviewer starred the issue, or the refusal of a pins file CoDuck cannot read; a read that
// failed otherwise keeps what was read before.
let starred = { on: false, problem: null };
// What the page shows, from what it read: a refresh that read the same draws nothing, so that the one after a post,
// which drew its comment at once, keeps the selection and the controls under the reader.
let shown = "";
// Rule 6.3: the row the way back left, {kind, name, side}, marked while the page shows it and brought into sight once;
// side is null until the first draw finds the first section of its kind that holds it.
let marked = null;
let landing = false;

// The view is read before the redraw, which is one step; only the newest read draws. Answers whether this read is
// the one to draw.
async function load() {
  const got = await fetchView();
  if (!got) return false;
  const [one, issues, found, said, entries, marks] = got;
  listed = new Map(entries.map((r) => [r.name, r]));
  if (marks) starred = marks;
  v = one.view;
  // A refresh of the comments that failed keeps the threads drawn, and says so as every read of the view does.
  const failure = talk.take(said, one.version);
  if (failure && drawn) failedRead(root, failure, true);
  else readWorked();
  byName = new Map(issues.map((r) => [r.name, r]));
  const ring = (found.loops || []).find((l) => l.field === "blocked-by" && l.names.includes(name));
  const at = ring ? ring.names.indexOf(name) : -1;
  loop = ring ? [...ring.names.slice(at), ...ring.names.slice(0, at)] : null;
  return true;
}

async function mount(el, params) {
  root = el;
  name = params.name;
  talk = commentsFor("issue", name);
  talk.address(params.thread, params.message);
  const marks = () =>
    stars().then(
      (s) => ({ on: s.issues.includes(name), problem: null }),
      (err) => (err.status === 409 ? { on: false, problem: err } : null),
    );
  fetchView = newest(() => Promise.all([viewAt("issue", name), rows("issue"), loops().catch(() => ({ loops: [] })), talk.read(), rows("review").catch(() => []), marks()]));
  const back = taken();
  if (back) {
    const side = Object.keys(SIDES).find((s) => SIDES[s][0] === back.kind && back.label === labelOf(s));
    marked = { kind: back.kind, name: back.name, side: side || null };
    landing = true;
  }
  opens(root, originOf);
  on("star", starClicked);
  command({ id: "issue-zoom", where: "An issue", title: "Zoom the text, or go back", words: "full window wide", keys: "z", field: true, when: () => !!v && !v.unreadable, run: () => keyed("z") });
  command({ id: "issue-star", where: "An issue", title: "Star the issue, or unstar it", words: "favorite", ...clicking("[data-cd=head] [data-cd=star]") });
  command({ id: "issue-title", where: "An issue", title: "Change the title", words: "rename", ...clicking("[data-cd=head] [data-cd=title-edit]") });
  command({ id: "issue-edit", where: "An issue", title: "Edit the text", words: "markdown write", ...clicking("[data-cd=text-edit]") });
  wire();
  wireComments(() => v && keepPlace(root, draw));
  try {
    if (!(await load())) return;
  } catch (err) {
    failedRead(root, err, false, { kind: "issue", name });
    return;
  }
  draw();
  drawn = true;
}

async function refresh() {
  try {
    if (!(await load())) return;
  } catch (err) {
    // An issue that is gone says so; a read that began after the first one takes its place, and so draws what the
    // first would have drawn.
    if (err.status === 404) drawn = false;
    failedRead(root, err, drawn, { kind: "issue", name });
    return;
  }
  if (!drawn) {
    draw();
    drawn = true;
    return;
  }
  if (shownOf(pageHtml()) !== shown) keepPlace(root, draw);
  else timesNow(root);
}

const shownOf = (html) => JSON.stringify([timeless(html), v.unreadable ? null : v.text, talk.drawnFrom()]);


const ref = (n) => {
  const r = byName.get(n);
  return r ? { name: n, title: r.title, state: r.state, product: r.product, unreadable: r.unreadable } : { name: n, missing: true };
};
const children = () => (v.board || []).map((c) => c.name);

const pageHtml = () => `<div class="ck-wrap issue-page">${problemBox(v)}${blockedHtml()}${headHtml()}<div class="issue-grid"><div class="issue-main">${textHtml()}${fieldsHtml()}<div class="issue-comments comments-slot"></div></div><aside class="issue-side" aria-label="What it names and what names it">${sidesHtml()}</aside></div></div>`;

function draw() {
  document.title = `${idOf(v.name)}: ${v.title}: CoDuck`;
  if (marked && !marked.side) marked.side = Object.keys(SIDES).find((s) => SIDES[s][0] === marked.kind && sideNames(s).includes(marked.name)) || null;
  const html = pageHtml();
  root.innerHTML = html;
  const slot = root.querySelector("[data-f=text-body]");
  if (slot) slot.replaceWith(textBody());
  talk.paint(root, { fold: v.unreadable ? null : v.text, text: v.unreadable ? null : v.text });
  const details = root.querySelector("[data-cd=fields]");
  if (details) details.addEventListener("toggle", () => (fieldsOpen = details.open));
  shown = shownOf(html);
  if (!landing) return;
  landing = false;
  const row = root.querySelector('[data-cd=side-row][aria-current="true"]');
  if (row) row.scrollIntoView({ block: "center" });
}

// ==== the way back

const labelOf = (side) => `Issue ${idOf(name)}: ${SIDES[side][1]}`;

// Rule 6.5: the names of a section's rows in their order, those that open a thing.
function sideNames(side) {
  if (v.unreadable && side !== "part" && side !== "blocks") return [];
  if (side === "reviews") return v.reviews.filter((r) => r.here).map((r) => r.name);
  if (side === "children") return (v.board || []).filter((c) => !c.missing).map((c) => c.name);
  if (side === "part") return v.partOf.issues.filter((i) => !i.missing).map((i) => i.name);
  if (side === "blocked-by") return v.blockedBy.filter((b) => !b.missing).map((b) => b.name);
  return v.blocks.filter((n) => !ref(n).missing);
}

// Rule 6.5: a row's own link records its section, by a plain click or Enter; what else the page links to records
// nothing, rule 6.7.
function originOf(link, thing) {
  const sec = link.closest("[data-cd=side]");
  const row = link.closest("[data-cd=side-row]");
  const side = sec && SIDES[sec.dataset.side] ? sec.dataset.side : null;
  if (!v || !side || !row || row.dataset.name !== thing.name || SIDES[side][0] !== thing.kind) return null;
  return { label: labelOf(side), href: href("issue", name), kind: thing.kind, rows: sideNames(side) };
}

const isMarked = (side, n, kind) => !!marked && marked.side === side && marked.name === n && marked.kind === kind;

// ==== the head, the notices, the text and the header

function headHtml() {
  const triage = !v.unreadable && v.state === "inbox" ? `<a class="issue-triage" data-cd="triage-link" href="${esc(href("inbox", null, { issue: v.name }))}" title="Open the inbox with this issue shown">${IC.inbox}Triage it in the inbox</a>` : "";
  return head("issue", v, {
    state: v.unreadable ? pill.issue(null, { name: v.name }) : pill.issue(v.state, { menu: v.name }),
    star: star("issue", v.name, { on: starred.on, problem: starred.problem, words: true }),
    side: triage,
    line: [facts.product("issue", v, v.unreadable ? "" : PRODUCT_NOTE)],
    quiet: [facts.name("issue", v), facts.history(v)],
  });
}

function blockedHtml() {
  if (v.unreadable) return "";
  const open = v.blockedBy.filter((b) => b.open);
  const code = (n) => `<code title="${esc(n)}">${esc(idOf(n))}</code>`;
  const line = loop ? `<p class="issue-loop" data-cd="loop-notice">It is in a loop: ${code(loop[0])} is blocked by ${[...loop.slice(1), loop[0]].map(code).join(", which is blocked by ")}. Every issue in the loop shows as blocked until someone breaks it.</p>` : "";
  if (!open.length) return line ? `<div class="notice issue-blocked soft">${IC.loop}<div>${line}</div></div>` : "";
  const what = open.length === 1 ? "an issue it names in blocked-by is open" : `${open.length} issues it names in blocked-by are open`;
  return `<div class="notice issue-blocked" data-cd="blocked-notice">${IC.block}<div><b>Blocked:</b> ${what}. It stays blocked until ${open.length === 1 ? "that one is" : "each of them is"} complete or cancelled.<div class="ck-chips issue-blocked-by">${open.map((b) => chip.issue(b, { max: 70 })).join("")}</div>${line}</div></div>`;
}

function textHtml() {
  if (v.unreadable) return "";
  const has = !!v.text.trim();
  return `<section class="desc-card issue-text" data-cd="text" data-keep="text"><div class="desc-head">${IC.file}<code class="issue-path">${esc(v.path)}</code><span class="grow"></span>${zoomButton("issue", `data-do="zoom"`, "btn sm", "z")}<button type="button" class="btn sm" data-do="text-edit" data-cd="text-edit" title="Edit the text in Markdown, beside a preview">${IC.pencil}${has ? "Edit" : "Write a text"}</button></div><div data-f="text-body"></div></section>`;
}

// Each block of the rendered text is a place the reader can be at, kept through a redraw.
function textBody() {
  const el = v.text.trim() ? renderText(v.text, v.path) : Object.assign(document.createElement("div"), { className: "cd-md", innerHTML: '<p class="muted">The file has no text below its title.</p>' });
  el.classList.add("issue-md");
  el.dataset.cd = "text-body";
  for (const block of el.querySelectorAll("[data-ls]")) block.dataset.keep = `text:${block.tagName}:${block.dataset.ls}`;
  return el;
}

function fieldsHtml() {
  if (v.unreadable) return "";
  const unknown = v.fields.filter((x) => !KNOWN.has(x.key)).length;
  const table = v.fields.length ? `<table class="issue-ftable">${v.fields.map(fieldRow).join("")}</table>` : '<p class="muted-sm">The file has no header.</p>';
  return `<details class="issue-fields" data-cd="fields"${fieldsOpen ? " open" : ""}><summary>The header of the file, as written <span class="muted-sm">${esc(plural(v.fields.length, "field"))}${unknown ? `, ${unknown} that the format does not name and CoDuck keeps as they are` : ""}</span></summary><div class="issue-fields-body">${table}</div></details>`;
}

function fieldRow(x) {
  const values = x.items || [x.value];
  const known = KNOWN.has(x.key);
  return `<tr><th${known ? "" : ' title="A field the format does not name: kept and shown as written"'}>${esc(x.key)}</th><td><div class="ck-chips">${values.map((value) => fieldValue(x.key, value)).join("")}</div></td></tr>`;
}

function fieldValue(key, value) {
  if (key === "product") return chip.product(v.product && v.product.name === value ? v.product : { name: value, title: null });
  if (key === "state") return `<span class="issue-fv">${dot(value)}${esc(value)}</span>`;
  if (key === "labels") return chip.label(value, { offered: v.offered });
  if (key === "children" || key === "blocked-by") return chip.issue(ref(value));
  if (key === "reviews") return v.reviews.some((r) => r.name === value && r.here) ? `<a class="issue-fv" href="${esc(href("review", value))}">${esc(value)}</a>` : chip.review(value);
  return `<span class="issue-fv">${esc(value)}</span>`;
}

// ==== the side column: one section per relation

// A review the issue names, in the state its head shows, how far an open one is and how its code here stands from the
// listing.
const reviewState = (r) => (listed.has(r.name) ? pill.review(r.state, listed.get(r.name).status, listed.get(r.name).relation, listed.get(r.name).head, (listed.get(r.name).recorded || {}).head) : pill.review(r.state, null));
const titled = (to, r, meta) => `<div class="ck-tl"><a class="issue-r-t" href="${esc(to)}" title="${esc(r.title)}">${esc(r.title)}</a>${num(r.name)}</div>${meta ? `<div class="issue-r-m">${meta}</div>` : ""}`;
// kind is the kind of thing the row stands for, since a project and an issue of one name may share Part of.
const sideRow = (side, n, lead, body, tools, kind) => `<div class="issue-r" data-cd="side-row" data-name="${esc(n)}" data-keep="row:${esc(side)}:${esc(n)}"${isMarked(side, n, kind) ? ' aria-current="true"' : ""}><span class="issue-r-lead">${lead}</span><div class="issue-r-b">${body}</div><span class="issue-r-tools">${tools || ""}</span></div>`;
const adder = (hook, label, title) => `<button type="button" class="btn xs" data-do="${hook}" data-cd="${hook}" title="${esc(title)}">${IC.plus}${esc(label)}</button>`;
const tool = (hook, n, glyph, title, off) => `<button type="button" class="issue-tb" data-do="${hook}" data-cd="${hook}" data-name="${esc(n)}" title="${esc(title)}"${off ? " disabled" : ""}>${glyph}</button>`;
const remover = (hook, n) => `<button type="button" class="issue-tb issue-rm" data-do="row-menu" data-cd="row-menu" data-remove="${hook}" data-name="${esc(n)}" title="More" aria-haspopup="menu">${IC.more}</button>`;

function section(id, title, count, note, list, none, adds) {
  return `<section class="issue-sec" data-cd="side" data-side="${id}" data-n="${count}" data-keep="side:${id}">${sideHead(title, count, note, adds)}${list.length ? `<div class="issue-rows">${list.join("")}</div>` : `<p class="issue-none">${none}</p>`}</section>`;
}

// A row of an issue a field names: its state and title, or what stands in the place of a name that leads nowhere.
function issueLine(side, r, o) {
  const opts = o || {};
  const more = opts.extra ? `<div class="issue-r-m">${opts.extra}</div>` : "";
  if (r.missing) return sideRow(side, r.name, "", `${chip.issue(r)}${more}`, opts.tools, "issue");
  if (r.unreadable) return sideRow(side, r.name, pill.issue(null, { name: r.name }), `${chip.issue(r)}${more}`, opts.tools, "issue");
  const other = r.product && v.product && r.product.name !== v.product.name ? chip.product(r.product, { link: false }) : "";
  const lead = opts.menu ? pill.issue(r.state, { menu: r.name }) : pill.issue(r.state, { name: r.name });
  return sideRow(side, r.name, lead, titled(href("issue", r.name), r, `${other}${opts.extra || ""}`), opts.tools, "issue");
}

// Rule 237: the labels open the column, before Part of.
const LABELS_NOTE = "The <code>labels</code> field of its file. Add label offers those its product offers first; any other words are a label too.";
function labelsHtml() {
  const n = v.unreadable ? 0 : v.labels.length;
  return `<section class="issue-sec" data-cd="side" data-side="labels" data-n="${n}" data-keep="side:labels">${sideHead("Labels", v.unreadable ? "" : n, LABELS_NOTE)}${facts.labels("issue", v)}</section>`;
}

function sidesHtml() {
  const out = [labelsHtml()];
  const parts = [
    ...v.partOf.projects.map((p) => sideRow("part", p.name, pill.project(p.state, { name: p.name }), titled(href("project", p.name), p, `${IC.project}<span>project</span>`), remover("unpart-project", p.name), "project")),
    ...v.partOf.issues.map((i) => issueLine("part", i, { extra: "<span>has it as a child</span>", tools: remover("unpart-issue", i.name) })),
  ];
  out.push(
    section("part", "Part of", parts.length, "Read from the projects and issues that name it; its own file does not say. Adding it or removing it changes the other file.", parts, "No project includes it, and no issue names it as a child.", adder("add-project", "Add to a project", "Add it to an open project: the project's file changes, this one's does not") + adder("add-parent", "Add to an issue", "Make it a child of another issue: that issue's file changes, this one's does not")),
  );
  if (v.unreadable) {
    out.push(`<section class="issue-sec">${sideHead("What it names", "", "")}<p class="issue-none">CoDuck cannot read the file, so it uses none of its fields: no children, reviews, blocked-by or pull requests.</p></section>`);
  } else {
    const kids = v.board || [];
    const kidRows = kids.map((c, at) => {
      const r = c.missing ? { name: c.name, missing: true } : c;
      const tools = tool("child-up", c.name, IC.up, "Move it up", at === 0) + tool("child-down", c.name, IC.down, "Move it down", at === kids.length - 1) + remover("child-rm", c.name);
      return issueLine("children", r, { menu: !c.missing && !c.unreadable, tools, extra: c.loop ? `<span class="ck-mark loopm">${IC.loop}this issue itself: a loop</span>` : "" });
    });
    out.push(section("children", "Children", kids.length, "In the order its board shows them. A new child is created as proposed.", kidRows, "No children.", adder("add-child", "Add issue", "Add an existing issue as a child, at the end") + adder("new-child", "New issue", "Create a new issue as a child, in the state proposed")));

    const reviews = v.reviews.map((r) => (r.here ? sideRow("reviews", r.name, reviewState(r), titled(href("review", r.name), r, chip.product(r.product, { link: false })), remover("review-remove", r.name), "review") : sideRow("reviews", r.name, "", chip.review(r.name), remover("review-remove", r.name), "review")));
    out.push(section("reviews", "Reviews", reviews.length, "The <code>reviews</code> field of its file names these, in this order. A review can be of any product, and shows its own; a name that is no review in this copy shows as not here and stays in the file as written.", reviews, "No review is added to it.", adder("add-review", "Add review", "Name a review of any product in the issue's reviews, at the end")));

    const why = (b) => (b.missing ? "does not block" : b.unreadable ? "does not block: CoDuck cannot read it" : b.open ? "blocks it" : `no longer blocks: ${b.state}`);
    const blockers = v.blockedBy.map((b) => issueLine("blocked-by", b.missing ? { name: b.name, missing: true } : { ...ref(b.name), ...b }, { extra: `<span class="issue-blocks${b.open ? " yes" : ""}" data-cd="blocks-why">${esc(why(b))}</span>`, tools: remover("blocker-rm", b.name) }));
    const lost = v.blockedBy.some((b) => b.missing);
    out.push(section("blocked-by", "Blocked by", blockers.length, `Its <code>blocked-by</code> field. An open issue there blocks this one; a complete or cancelled one no longer does.${lost ? " A name that leads nowhere shows as not found and does not block; it stays in the file as written." : ""}`, blockers, "Nothing blocks it.", adder("add-blocker", "Add issue", "Name an issue that blocks this one")));
  }
  const waits = !v.unreadable && isOpen(v.state);
  const blocks = v.blocks.map((n) => {
    const r = ref(n);
    return issueLine("blocks", r, { extra: waits && isOpen(r.state) ? '<span class="issue-blocks yes" data-cd="blocks-why">waits for this one</span>' : "", tools: remover("blocks-rm", n) });
  });
  out.push(section("blocks", "Blocks", blocks.length, "Read from the issues that name it in blocked-by; its own file does not say.", blocks, "It blocks no issue.", adder("add-blocks", "Add issue", "Say that this issue blocks another: that issue's blocked-by gains it")));
  if (!v.unreadable) {
    const prs = v.pullRequests.map((pr) => {
      const m = PULL.exec(pr);
      return m
        ? sideRow("prs", pr, IC.ext, `<a class="issue-r-t mono" href="${esc(R.forgeAddress(R.defaultForge(), "pull", m[1], m[2], { number: m[3] }))}" target="_blank" rel="noopener" title="Opens the pull request on GitHub">${esc(pr)}</a>`, "")
        : sideRow("prs", pr, IC.alert, `<span class="ck-mark bad">${esc(pr)}: not of the form owner/repo#N</span>`, "");
    });
    out.push(section("prs", "Pull requests", prs.length, "Names in the <code>pull-requests</code> field. CoDuck reads nothing of their state or their checks.", prs, "None in its pull-requests field.", ""));
  }
  return out.join("");
}

// ==== what the controls do

// What taking a name out of a section changes, said in its menu above Remove.
function removal(hook, n) {
  const id = idOf(n);
  if (hook === "unpart-project") {
    const p = v.partOf.projects.find((x) => x.name === n);
    return { what: `Takes it out of the issues of ${esc(p ? p.title : n)}: <code>${esc(pathOf("project", n))}</code> changes, and this issue's own file does not.`, run: () => remove("project", n, "issues", [name]).then(() => wrote("project", n, `issues loses ${esc(name)}; the issue stays an issue`)) };
  }
  if (hook === "unpart-issue") return { what: `Takes it out of the children of ${esc(id)}: <code>${esc(pathOf("issue", n))}</code> changes, and this issue's own file does not.`, run: () => remove("issue", n, "children", [name]).then(() => wrote("issue", n, `children loses ${esc(name)}`)) };
  if (hook === "child-rm") return { what: `Takes ${esc(id)} out of the children; it stays an issue, and its own file does not change.`, run: () => remove("issue", name, "children", [n]).then(() => wrote("issue", name, `children loses ${esc(n)}`)) };
  if (hook === "blocker-rm") return { what: `Takes ${esc(id)} out of blocked-by; that issue's own file does not change.`, run: () => remove("issue", name, "blocked-by", [n]).then(() => wrote("issue", name, `blocked-by loses ${esc(n)}`)) };
  if (hook === "review-remove") return { what: `Takes <code>${esc(n)}</code> out of the reviews of this issue; the review itself does not change.`, run: () => remove("issue", name, "reviews", [n]).then(() => wrote("issue", name, `reviews loses ${esc(n)}`)) };
  return { what: `Takes this issue out of the blocked-by of ${esc(id)}: <code>${esc(pathOf("issue", n))}</code> changes, and this issue's own file does not.`, run: () => remove("issue", n, "blocked-by", [name]).then(() => wrote("issue", n, `blocked-by loses ${esc(name)}`)) };
}

function startText() {
  editText(root.querySelector("[data-cd=text-body]"), {
    text: v.text,
    path: v.path,
    save: (to, over) => text("issue", name, to, over),
    saved: () => wrote("issue", name, "the text below the title changes"),
    onCancel: () => keepPlace(root, draw),
  });
}

function wire() {
  const click = (hook, fn) => on(hook, (el, e) => e.type === "click" && fn(el));
  // The threads on the text stand in the comments while it is edited.
  click("text-edit", () => {
    startText();
    keepPlace(root, draw);
  });
  click("add-project", async (el) => {
    if (closesOwn(el, "project")) return;
    let projects;
    try {
      projects = await rows("project");
    } catch (err) {
      return failed(err);
    }
    const holders = new Set(v.partOf.projects.map((p) => p.name));
    pick.project(el, {
      exclude: projects.filter((p) => p.state !== "open" || holders.has(p.name)).map((p) => p.name),
      caption: "Open projects, of any product. The project names the issue; this issue's file does not change.",
      onPick: (p) => add("project", p, "issues", [name]).then(() => wrote("project", p, `issues gains ${esc(name)}; the issue's own file does not change`), failed),
    });
  });
  click("add-parent", (el) => {
    if (closesOwn(el, "issue")) return;
    pick.issue(el, {
      exclude: v.partOf.issues.map((i) => i.name),
      parentOf: name,
      open: true,
      caption: "Open issues, of any product. The one you pick names this issue in its children; this issue's file does not change.",
      onPick: (p) => add("issue", p, "children", [name]).then(() => wrote("issue", p, `children gains ${esc(name)}`), failed),
    });
  });
  click("add-child", (el) => {
    if (closesOwn(el, "issue")) return;
    pick.issue(el, {
      exclude: children(),
      childOf: name,
      caption: "An existing issue, of any product. It goes at the end of the children.",
      onPick: (c) => add("issue", name, "children", [c]).then(() => wrote("issue", name, `children gains ${esc(c)}`), failed),
    });
  });
  click("new-child", () => newChild());
  click("add-review", (el) => {
    if (closesOwn(el, "review")) return;
    return pick.review(el, {
      exclude: v.reviews.map((r) => r.name),
      again: true,
      caption: "Reviews of any product. It goes at the end of the issue's reviews; the review itself does not change.",
      onPick: (r) => add("issue", name, "reviews", [r]).then(() => wrote("issue", name, `reviews gains ${esc(r)}`), failed),
    });
  });
  click("child-up", (el) => shift(el.dataset.name, -1));
  click("child-down", (el) => shift(el.dataset.name, 1));
  click("add-blocker", (el) => {
    if (closesOwn(el, "issue")) return;
    pick.issue(el, {
      exclude: [name, ...v.blockedBy.map((b) => b.name)],
      caption: "The issue that blocks this one, of any product. It blocks while it is open.",
      onPick: (b) => add("issue", name, "blocked-by", [b]).then(() => wrote("issue", name, `blocked-by gains ${esc(b)}`), failed),
    });
  });
  click("add-blocks", (el) => {
    if (closesOwn(el, "issue")) return;
    pick.issue(el, {
      exclude: [name, ...v.blocks],
      caption: "An issue that this one blocks. That issue's blocked-by gains this one; this file does not change.",
      onPick: (b) => add("issue", b, "blocked-by", [name]).then(() => wrote("issue", b, `blocked-by gains ${esc(name)}`), failed),
    });
  });
  click("row-menu", (el) => {
    if (closesOwn(el, "row")) return;
    const hook = el.dataset.remove;
    const r = removal(hook, el.dataset.name);
    const m = menu(el, `<div class="tk-cap issue-rm-cap">${r.what}</div><button type="button" class="tk-mi" data-cd="${esc(hook)}" data-name="${esc(el.dataset.name)}">${IC.x}<span class="t">Remove</span></button>`, { id: "row", cls: "wide issue-rm-menu" });
    const go = m.querySelector(".tk-mi");
    go.addEventListener("click", () => {
      closeMenu();
      r.run().catch(failed);
    });
    go.focus();
  });
}

function shift(child, by) {
  const list = children();
  const at = list.indexOf(child);
  if (at < 0 || at + by < 0 || at + by >= list.length) return;
  const before = by < 0 ? list[at - 1] : list[at + 2];
  return move("issue", name, "children", child, before).then(() => wrote("issue", name, "children in a new order"), failed);
}

// A new issue as the last child of this one, created as proposed.
async function newChild() {
  let products;
  let issues;
  try {
    [products, issues] = await Promise.all([rows("product"), rows("issue")]);
  } catch (err) {
    return failed(err);
  }
  const usable = products.filter((p) => !p.unreadable);
  const own = v.product && usable.some((p) => p.name === v.product.name) ? v.product.name : usable[0] ? usable[0].name : "";
  dialog({
    id: "new-child",
    title: `A new child of ${idOf(name)}`,
    ok: "Create the child",
    hint: `Writes a new file in issues/, and ${esc(v.path)} names it`,
    body:
      `<label class="ck-field"><span>Title</span><input class="ck-input" data-cd="field" data-field="title" placeholder="What the part is, in one line" autocomplete="off"></label>` +
      `<p class="ck-hint" data-cd="name-hint"></p>` +
      productField(usable, { chosen: own, cls: "issue-gap" }) +
      `<p class="ck-hint">It is created as <b>proposed</b>: written while work is scoped, it shows on the board marked as proposed and never in the inbox, and it is accepted by giving it todo.</p>` +
      `<p class="ck-hint warn" data-cd="ck-error" hidden></p>`,
    onOpen(box) {
      nameHint(box, issues);
      box.querySelector("[data-field=title]").focus();
    },
    async onOk(box) {
      const fail = (words) => formError(box, words);
      const title = box.querySelector("[data-field=title]").value.trim();
      if (!title) return fail("A child needs a title.");
      let made;
      try {
        made = await create("issue", { title, product: box.querySelector("[data-field=product]").value, state: "proposed", parents: [name] });
      } catch (err) {
        return fail(err.message);
      }
      wrote("issue", made.name, `a new issue in the state ${esc(made.state)}, and <code>${esc(v.path)}</code> names it`);
      return true;
    },
  });
}
