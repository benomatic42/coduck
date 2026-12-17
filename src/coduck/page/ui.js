// The pieces that every page of products, projects and issues draws the same way, and the behaviours they share:
// pills, chips, people, times, ids and names, the question mark help, the head of a thing, side heads, the problem
// box, the labels editor, an issue row and an issue in one line, a star, an empty state, the select of a product;
// menus, finders and pickers, the
// state menu, dialogs, the toast, the editors of a title and of a text, keeping the reader's place across a redraw,
// the button Attach and the files attached from every box of a text, on the review too, Preview in the foot of every
// editor beside a preview and Zoom of a text or an editor's dialog, and the dispatcher of data-do
// controls. A piece returns HTML; a behaviour draws into #ck-layer.
// Takes esc, plural, fmtDate, cssEsc, STATE and STATUSES from state.js, CoDuck from core.js, and rows, set, add,
// remove, change, changes, drawn, readAgain, href, pathOf, idOf, nameFor, above, below, newest, star and attach from
// things.js. Offers what its export line names.
import { CoDuck as R } from "./core.js";
import { esc, plural, fmtDate, cssEsc, STATE, STATUSES } from "./state.js";
import { rows, set, add, remove, change, changes, drawn, readAgain, href, pathOf, idOf, nameFor, above, below, newest, star as starWrite, attach as attachTo } from "./things.js";

export { commit, MOST, pending, inTurn, wrote, unwritten, failed, failedLine, failedRead, readWorked, edited, problemsMark, look, productField, closesOwn, controlOf, keepFocus, IC, ISSUE_STATES, OPEN_STATES, PROJECT_STATES, MEANS, isOpen, words, matchesWords, ago, time, timeless, timesNow, productWords, nameHint, formError, readFailed, labelsFieldHtml, labelsField, num, nameBox, help, RELATION_WORDS, relationWords, pill, dot, chip, person, issueRow, issueLine, star, starClicked, empty, stub, head, fact, facts, sideHead, problemBox, labelsEditor, renderText, menu, closeMenu, menuOpen, finder, pick, stateMenu, dialog, closeDialog, dialogOpen, toast, editTitle, editText, keepPlace, copy, keepScrolls, attachButton, previewButton, zoomButton, togglePreview, zoom, zoomedNow, zoomedElement, attachFiles, pickFiles, uploadingIn, swap, on, listen, escape, closeMenuBack, hideHelp, swallowSecond };

function svg(body, size) {
  const s = size || 14;
  return `<svg class="ic" width="${s}" height="${s}" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
}
const IC = {
  down: svg('<path d="M4 6l4 4 4-4"/>', 12),
  right: svg('<path d="M6 4l4 4-4 4"/>', 12),
  left: svg('<path d="M10 4L6 8l4 4"/>', 12),
  check: svg('<path d="M3 8.5l3 3 7-7"/>', 13),
  x: svg('<path d="M4 4l8 8M12 4l-8 8"/>', 14),
  plus: svg('<path d="M8 3.5v9M3.5 8h9"/>'),
  zoom: svg('<path d="M2.5 6V2.5H6M10 2.5h3.5V6M13.5 10v3.5H10M6 13.5H2.5V10"/>', 13),
  search: svg('<circle cx="7" cy="7" r="4.5"/><path d="M10.5 10.5L14 14"/>', 15),
  project: svg('<path d="M8 2l6 3-6 3-6-3z"/><path d="M2 8l6 3 6-3"/><path d="M2 11l6 3 6-3"/>', 13),
  bot: svg('<rect x="3" y="5.5" width="10" height="7.5" rx="2"/><path d="M8 3.2v2.3"/><circle cx="8" cy="2.6" r="0.9" fill="currentColor" stroke="none"/><circle cx="6.2" cy="9.2" r="1" fill="currentColor" stroke="none"/><circle cx="9.8" cy="9.2" r="1" fill="currentColor" stroke="none"/>', 13),
  comment: svg('<path d="M2.5 3h11v7.5H8.5L5 13.5v-3H2.5z"/>', 13),
  pencil: svg('<path d="M10.5 2.5l3 3L6 13H3v-3z"/><path d="M9 4l3 3"/>', 13),
  copy: svg('<rect x="5.5" y="5.5" width="8" height="8" rx="1.5"/><path d="M10.5 5.5V3.5a1 1 0 0 0-1-1h-6a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2"/>', 13),
  link: svg('<path d="M6.5 9.5l3-3"/><path d="M7.5 4.5l1-1a2.5 2.5 0 0 1 3.5 3.5l-1 1M8.5 11.5l-1 1A2.5 2.5 0 0 1 4 9l1-1"/>', 13),
  inbox: svg('<path d="M2 9l2-6h8l2 6v4H2z"/><path d="M2 9h3.5l1 1.5h3l1-1.5H14"/>', 14),
  review: svg('<circle cx="4.5" cy="3.5" r="1.5"/><circle cx="4.5" cy="12.5" r="1.5"/><circle cx="11.5" cy="12.5" r="1.5"/><path d="M4.5 5v6M11.5 11V6.5a2 2 0 0 0-2-2H7.5M9 3l-1.5 1.5L9 6"/>', 14),
  product: svg('<path d="M8 1.8l5.5 3.1v6.2L8 14.2l-5.5-3.1V4.9z"/><path d="M2.5 4.9L8 8l5.5-3.1M8 8v6.2"/>', 14),
  alert: svg('<path d="M8 1.8l6.2 11H1.8z"/><path d="M8 6.2v3M8 11.2v.1"/>', 13),
  block: svg('<circle cx="8" cy="8" r="5.5"/><path d="M4.2 11.8l7.6-7.6"/>', 13),
  tree: svg('<path d="M3 2.5v11M3 5h4M3 10.5h4"/><rect x="7.5" y="3" width="6" height="4" rx="1"/><rect x="7.5" y="8.5" width="6" height="4" rx="1"/>', 13),
  loop: svg('<path d="M12.5 6.5A4.5 4.5 0 1 0 12 11"/><path d="M12.8 3v3.6H9.2"/>', 13),
  file: svg('<path d="M4 1.5h5l3 3v10H4z"/><path d="M9 1.5v3h3"/>', 13),
  branch: svg('<circle cx="5" cy="3.5" r="1.5"/><circle cx="5" cy="12.5" r="1.5"/><circle cx="11" cy="5" r="1.5"/><path d="M5 5v6M11 6.5c0 3-6 2.5-6 4.5"/>', 13),
  ext: svg('<path d="M9 2.5h4.5V7M13.5 2.5L7 9M11.5 9.5v4h-9v-9h4"/>', 12),
  up: svg('<path d="M4 10l4-4 4 4"/>', 12),
  more: svg('<circle cx="3.5" cy="8" r="1.1" fill="currentColor" stroke="none"/><circle cx="8" cy="8" r="1.1" fill="currentColor" stroke="none"/><circle cx="12.5" cy="8" r="1.1" fill="currentColor" stroke="none"/>', 12),
  tag: svg('<path d="M2.5 2.5h5.5l6 6-5.5 5.5-6-6z"/><circle cx="5.5" cy="5.5" r="1" fill="currentColor" stroke="none"/>', 13),
  lines: svg('<path d="M2.5 4h11M2.5 8h11M2.5 12h11"/>', 18),
  clock: svg('<circle cx="8" cy="8" r="6"/><path d="M8 4.5V8l2.5 1.5"/>', 13),
  issue: svg('<circle cx="8" cy="8" r="5.75"/><circle cx="8" cy="8" r="1.4" fill="currentColor" stroke="none"/>', 14),
  // Rule 234: a push pin drawn tilted, for a pinned project, and the same pin with a list at its foot for a view.
  pin: svg('<g transform="rotate(45 8 8)"><path d="M6.25 2h3.5l-.5.75v3.75L11.5 9h-7l2.25-2.5V2.75z" fill="currentColor"/><path d="M8 9v5"/></g>', 13),
  viewPin: svg('<g transform="rotate(45 8 8)"><path d="M6.25 2h3.5l-.5.75v3.75L11.5 9h-7l2.25-2.5V2.75z" fill="currentColor"/><path d="M8 9v5"/></g><path d="M11.5 10.5h3M11.5 12.75h3M11.5 15h3"/>', 13),
  keyboard: svg('<rect x="1.5" y="4" width="13" height="8.5" rx="1.5"/><path d="M4 7h.5M6.75 7h.5M9.5 7h.5M12 7h.01M4.5 10h7"/>', 14),
  star: svg('<path d="M8 1.9l1.85 3.86 4.2.55-3.07 2.93.77 4.17L8 11.4l-3.75 2.01.77-4.17L1.95 6.31l4.2-.55z"/>', 15),
  starred: svg('<path d="M8 1.9l1.85 3.86 4.2.55-3.07 2.93.77 4.17L8 11.4l-3.75 2.01.77-4.17L1.95 6.31l4.2-.55z" fill="currentColor"/>', 15),
  cog: svg('<path d="M12.84 6.38L14.55 6.61L14.55 9.39L12.84 9.62L12.56 10.28L13.62 11.65L11.65 13.62L10.28 12.56L9.62 12.84L9.39 14.55L6.61 14.55L6.38 12.84L5.72 12.56L4.35 13.62L2.38 11.65L3.44 10.28L3.16 9.62L1.45 9.39L1.45 6.61L3.16 6.38L3.44 5.72L2.38 4.35L4.35 2.38L5.72 3.44L6.38 3.16L6.61 1.45L9.39 1.45L9.62 3.16L10.28 3.44L11.65 2.38L13.62 4.35L12.56 5.72Z"/><circle cx="8" cy="8" r="2.1"/>', 15),
};

const ISSUE_STATES = ["inbox", "proposed", "todo", "in progress", "paused", "complete", "cancelled"];
const OPEN_STATES = ["inbox", "proposed", "todo", "in progress", "paused"];
const PROJECT_STATES = ["open", "closed"];
const MEANS = {
  inbox: "Reported, and nobody has triaged it yet",
  proposed: "Proposed as a part of planned work, and not accepted yet",
  todo: "Accepted, and work has not started",
  "in progress": "Someone works on it",
  paused: "Work started and has stopped for now",
  complete: "Done",
  cancelled: "Not done, and not to be done",
  open: "Open: set by a user, not read from its issues",
  closed: "Closed: set by a user; it can be opened again",
};
const LOOK = { inbox: "s-inbox", proposed: "s-proposed", todo: "s-todo", "in progress": "s-prog", paused: "s-paused", complete: "s-done", cancelled: "s-cancel" };
// The class of a state's look, as pills, dots and bars draw it; one CoDuck cannot read looks bad.
const look = (state) => LOOK[state] || "s-bad";
const isOpen = (state) => OPEN_STATES.includes(state);

const words = (q) => String(q || "").toLowerCase().split(/\s+/).filter(Boolean);
const matchesWords = (hay, q) => words(q).every((w) => String(hay || "").toLowerCase().includes(w));

// One formatter for each form, made once: formatting a date with options is the dearest part of drawing a row.
const LONG_AGO = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });
const CLOCK = new Intl.DateTimeFormat(undefined, { timeStyle: "medium" });
function ago(iso) {
  if (!iso) return "";
  const m = Math.floor(Math.max(0, Date.now() - Date.parse(iso)) / 60000);
  if (m < 1) return "just now";
  if (m < 60) return `${m} ${m === 1 ? "minute" : "minutes"} ago`;
  const hours = Math.floor(m / 60);
  if (hours < 24) return `${hours} ${hours === 1 ? "hour" : "hours"} ago`;
  const d = Math.floor(hours / 24);
  if (d < 31) return d === 1 ? "yesterday" : `${d} days ago`;
  const at = new Date(iso);
  return Number.isNaN(at.getTime()) ? String(at) : LONG_AGO.format(at);
}
// The words of a product in a compact row: its title, or no product for none and for a name of none.
const productWords = (p) => (p && p.title != null ? p.title : "no product");
// A time as ago words it, or with clock as the time of day, for what happened or happens within minutes.
const time = (iso, clock) => (iso ? `<time data-cd="time" datetime="${esc(iso)}" title="${esc(fmtDate(iso))}">${esc(clock ? CLOCK.format(new Date(iso)) : ago(iso))}</time>` : "");
// What a view drew without the words of its times, which step as the clock goes by, for a view that draws nothing
// when a refresh read what it drew; timesNow brings up to now in place, in a root that holds no time of day, the
// words of those times and of the times of messages and their lines of a resolve or a reopen, which threads.js draws
// with relTime and no hook.
const timeless = (html) => html.replace(/(<time data-cd="time"[^>]*>)[^<]*/g, "$1");
function timesNow(root) {
  for (const t of root.querySelectorAll("time[data-cd=time]")) t.textContent = ago(t.getAttribute("datetime"));
  for (const t of root.querySelectorAll("time[datetime]:not([data-cd])")) t.textContent = R.relTime(t.getAttribute("datetime"));
}

const num = (name) => `<span class="ck-num" data-cd="num" title="Its name: ${esc(name)}">${esc(idOf(name))}</span>`;
const nameBox = (name) => `<button type="button" class="ck-namecopy" data-do="copy" data-cd="name-copy" data-name="${esc(name)}" data-text="${esc(name)}" title="Copy the name"><code class="ck-namebox">${esc(name)}</code>${IC.copy}</button>`;

// The text is trusted markup built by the page, kept in an attribute because a button cannot hold another button.
const help = (html, label) => `<button type="button" class="ck-help" data-cd="help" data-help="${esc(html)}" aria-label="${esc(label || "What this means")}" aria-expanded="false">?</button>`;

const dot = (state) => `<i class="ck-dot ${look(state)}" title="${esc(state || "cannot be read")}"></i>`;

// o.menu makes the pill the button that opens the state menu of the thing named; o.name only marks whose it is.
// Rule 460: the words of how the code here stands to the recorded head, wherever it is not that head; the first line
// of a review and the lists share them.
const RELATION_WORDS = { none: "No code here", behind: "Behind the recorded head", diverged: "Not the recorded head", ahead: "Head not recorded yet" };
// A branch here whose recorded head this machine lacks is not the recorded head, as one that parted from it is, and
// one of a review that records no head yet is a head not recorded yet; only with no branch here is there no code here.
const relationWords = (relation, head, recorded) => RELATION_WORDS[relation === "none" && head ? (recorded ? "diverged" : "ahead") : relation];

const pill = {
  issue(state, o) {
    const opts = o || {};
    const label = state || "cannot be read";
    const title = MEANS[state] || "CoDuck cannot read the state of this issue";
    const name = opts.menu || opts.name;
    const attrs = `data-cd="issue-state" data-state="${esc(state || "")}"${name ? ` data-name="${esc(name)}"` : ""}`;
    if (opts.menu) return `<button type="button" class="tk-state ${look(state)}" data-do="issue-state" ${attrs} title="${esc(title)}. Click to change it.">${esc(label)}${IC.down}</button>`;
    return `<span class="tk-state ${look(state)}" ${attrs} title="${esc(title)}">${esc(label)}</span>`;
  },
  // The look of a state with no issue of its own behind it, as the head of a group or a column: it carries no hook.
  plain(state) {
    return `<span class="tk-state ${look(state)}" title="${esc(MEANS[state] || "")}">${esc(state)}</span>`;
  },
  project(state, o) {
    const opts = o || {};
    const look = PROJECT_STATES.includes(state) ? state : "bad";
    const label = { open: "Open", closed: "Closed" }[state] || "cannot be read";
    const title = MEANS[state] || "CoDuck cannot read the state of this project";
    const name = opts.menu || opts.name;
    const attrs = `data-cd="project-state" data-state="${esc(state || "")}"${name ? ` data-name="${esc(name)}"` : ""}`;
    if (opts.menu) return `<button type="button" class="ck-pstate ${look}" data-do="project-state" ${attrs} title="${esc(title)}. Click to change it.">${esc(label)}${IC.down}</button>`;
    return `<span class="ck-pstate ${look}" ${attrs} title="${esc(title)}">${esc(label)}</span>`;
  },
  // A review's state: for an open review how far it is (status, as the listing gives it), else how it ended. The
  // state of an open review holds the status, as the review list has always drawn it. Rule 464: relation, as the
  // listing gives it with the head shown here and the recorded head, marks an open review whose code here is not the
  // recorded head.
  review(state, status, relation, head, recorded) {
    const open = state === "open";
    const is = open ? (STATUSES[status] ? status : "needs-input") : state;
    const [label, title] = open ? STATUSES[is] : [STATE[state] || state || "cannot be read", `The review is ${state || "not readable"}`];
    const inner = open ? `<span class="state ${esc(is)}" data-cd="status" data-status="${esc(is)}" title="${esc(title)}">${is === "needs-input" ? "" : IC.check}${esc(label)}</span>` : `<span class="state ${esc(is || "")}" title="${esc(title)}">${esc(label)}</span>`;
    const words = open && relationWords(relation, head, recorded);
    const mark = words ? `<span class="ck-rel" data-cd="relation-mark" data-relation="${esc(relation)}" title="${esc(words)}">${esc(words.toLowerCase())}</span>` : "";
    return `<span class="ck-rstate" data-cd="review-state" data-state="${esc(is || "")}">${inner}${mark}</span>`;
  },
};

const trim = (s, n) => (s.length > n ? s.slice(0, n - 1).replace(/\s+\S*$/, "") + "..." : s);

const chip = {
  // o.offered: the labels of the product, where a label it does not offer is stray; o.remove: {kind, name} puts a
  // cross on it that takes it off that thing; o.count; o.href makes its words a link, rule 238, and o.filter makes
  // that link a filter of the list the row stands in, rule 239.
  label(label, o) {
    const opts = o || {};
    const stray = Array.isArray(opts.offered) && !opts.offered.includes(label);
    const title = stray ? "Its product does not offer this label; it is kept and shown as written" : "A label: free text, used for filtering";
    const x = opts.remove ? `<button type="button" data-do="label-remove" data-cd="label-remove" data-kind="${esc(opts.remove.kind)}" data-name="${esc(opts.remove.name)}" data-label="${esc(label)}" title="Remove the label ${esc(label)}">${IC.x}</button>` : "";
    const n = opts.count != null ? `<span class="ck-label-n">${opts.count}</span>` : "";
    const filter = opts.filter ? ` data-do="label-filter" data-label="${esc(label)}"` : "";
    const body = opts.href ? `<a href="${esc(opts.href)}" data-cd="label-link"${filter}>${esc(label)}${n}</a>` : `${esc(label)}${n}`;
    const counted = opts.count != null ? ` data-n="${opts.count}"` : "";
    return `<span class="ck-label${stray ? " stray" : ""}${x ? " rm" : ""}" data-cd="label" data-label="${esc(label)}"${stray ? ' data-stray="1"' : ""}${counted} title="${esc(title)}">${body}${x}</span>`;
  },
  // o.hrefOf(label), for labels that are links each to its own address, none for a label that is no link.
  labels(list, o) {
    const opts = o || {};
    const max = opts.max == null ? Infinity : opts.max;
    const more = list.length > max ? `<span class="ck-more" title="${esc(list.slice(max).join(", "))}">+${list.length - max}</span>` : "";
    return list.slice(0, max).map((l) => chip.label(l, opts.hrefOf ? { ...opts, href: opts.hrefOf(l) } : opts)).join("") + more;
  },
  // p is a product as rows give it, {name, title}, or null where the thing names none; a title of null is a name
  // that leads to no product, which a row shows as no product and only the page of the thing itself, with o.full,
  // by its name. Inside another link, o.link false makes it a span the dispatcher opens.
  product(p, o) {
    const opts = o || {};
    if (!p || (p.title == null && !opts.full)) return `<span class="nochip" title="${p ? `product names ${esc(p.name)}, which is the name of no product` : "It names no product CoDuck can read"}">no product</span>`;
    if (p.title == null) return `<span class="nochip ck-bad" title="product names ${esc(p.name)}, which is the name of no product">${esc(p.name)}: no such product</span>`;
    const to = href("product", p.name);
    if (opts.link === false) return `<span class="ck-product" role="link" tabindex="0" data-do="product-open" data-cd="product-pill" data-name="${esc(p.name)}" data-href="${esc(to)}" title="Open the product ${esc(p.title)}">${IC.product}${esc(p.title)}</span>`;
    return `<a class="ck-product" href="${esc(to)}" data-cd="product-pill" data-name="${esc(p.name)}" title="Open the product ${esc(p.title)}">${IC.product}${esc(p.title)}</a>`;
  },
  // p is {name, title}; a title of null is a name that leads to no project. o.cut gives the whole title a span of its
  // own, which the stylesheet of its place cuts with an ellipsis; o.title is its tooltip; o.of names the issue whose
  // board the chip shows, so that two chips of one project beside two issues are told apart.
  project(p, o) {
    const opts = o || {};
    if (p.title == null) return `<span class="nochip ck-bad" data-cd="project-ref" data-name="${esc(p.name)}">${esc(p.name)}: no such project</span>`;
    const words = opts.cut ? `<span class="pchip-t" data-cd="chip-title">${esc(p.title)}</span>` : esc(trim(p.title, 40));
    const of = opts.of ? ` data-of="${esc(opts.of)}"` : "";
    return `<a class="pchip${opts.cut ? " cut" : ""}" href="${esc(href("project", p.name))}" data-cd="project-ref" data-name="${esc(p.name)}"${of} title="${esc(opts.title || p.title)}">${IC.project}${words}</a>`;
  },
  // r is a reference as the views give it, {name, title, state, missing, unreadable}. o.max cuts the title, and o.cut
  // gives it whole, for the stylesheet of its place to cut with an ellipsis; o.title is its tooltip and o.label its
  // accessible name.
  issue(r, o) {
    const opts = o || {};
    const attrs = (why) => `data-cd="issue-ref" data-name="${esc(r.name)}" data-why="${why}"`;
    if (r.missing) return `<span class="ck-ref bad" ${attrs("not found")} title="This name leads to no issue. It stays in the file as written.">${IC.alert}<code>${esc(r.name)}</code> not found</span>`;
    if (r.unreadable) return `<a class="ck-ref bad" ${attrs("cannot be read")} href="${esc(href("issue", r.name))}" title="CoDuck cannot read this issue">${IC.alert}<code>${esc(idOf(r.name))}</code> cannot be read</a>`;
    const open = isOpen(r.state);
    const label = opts.label ? ` aria-label="${esc(opts.label)}"` : "";
    const words = opts.cut ? `<span data-cd="chip-title">${esc(r.title || "")}</span>` : `<span>${esc(trim(r.title || "", opts.max || 60))}</span>`;
    return `<a class="ck-ref${open ? "" : " closed"}" ${attrs(open ? "open" : "closed")} href="${esc(href("issue", r.name))}" title="${esc(opts.title || `${r.title} (${r.state})`)}"${label}>${dot(r.state)}<code>${esc(idOf(r.name))}</code>${words}</a>`;
  },
  // A name a file gives that is no review of this copy of the state repository.
  review(name) {
    return `<span class="ck-ref bad" data-cd="review-ref" data-name="${esc(name)}" title="No review of this name is in this copy; it may be in another copy whose refs have not arrived. It stays in the file as written.">${IC.review}<code>${esc(name)}</code> not here</span>`;
  },
  // Rule 240: an open review as a small link, from its listing entry: the word of how far it is, and its id.
  reviewLink(r) {
    const is = STATUSES[r.status] ? r.status : "needs-input";
    return `<a class="ck-rlink ${esc(is)}" data-cd="review-link" data-name="${esc(r.name)}" data-status="${esc(is)}" href="${esc(href("review", r.name))}" title="${esc(r.title)}">${IC.review}<span>${esc(STATUSES[is][0])}</span><code>${esc(idOf(r.name))}</code></a>`;
  },
};

// o.role is the side a write recorded, "agent" or "reviewer"; o.at a time, o.verb the word before it.
function person(name, o) {
  const opts = o || {};
  const av = opts.role === "agent" ? `<span class="av xs av-agent" title="Agent">${IC.bot}</span>` : `<span class="av xs av-human" title="${opts.role === "reviewer" ? "Reviewer" : esc(name || "")}">${esc(String(name || "?").charAt(0))}</span>`;
  const when = opts.at ? ` ${opts.verb ? `${esc(opts.verb)} ` : ""}${time(opts.at)}` : "";
  return `<span class="ck-person" data-cd="person" data-name="${esc(name || "")}">${av}<b>${esc(name || "")}</b>${when}</span>`;
}

// An issue as a row of a list or a board, from an issue row of the server. o: state ("menu" for the button, false
// for none), product (false leaves the chip out), labels (how many, false for none), offered (the labels of its
// product, for the stray ones), partOf (false leaves it out), titles (a Map of project names to titles, for the
// project chips), blockers (how many open issues block it) and openChildren (how many of its children are open),
// where the row itself holds neither, time (false), lead and side (HTML), meta (HTML at the end of the line),
// depth, current (the cursor stands on it), cls.
function issueRow(r, o) {
  const opts = o || {};
  const lead = opts.lead != null ? `<div class="ck-row-lead">${opts.lead}</div>` : "";
  const side = opts.side ? `<div class="ck-row-side">${opts.side}</div>` : "";
  const depth = opts.depth ? ` style="margin-left:${opts.depth * 24}px"` : "";
  const attrs = `data-cd="issue-row" data-name="${esc(r.name)}" data-state="${esc(r.state || "")}" data-keep="issue:${esc(r.name)}"${opts.current ? ' aria-current="true"' : ""}${depth}`;
  const title = `<a class="ck-row-t" href="${esc(href("issue", r.name))}" data-cd="row-title" title="${esc(r.title)}">${esc(r.title)}</a>`;
  if (r.unreadable) {
    const cls = ["ck-row", "ck-irow", "problem", lead ? "ck-lead" : "", opts.cls || ""].filter(Boolean).join(" ");
    return `<div class="${cls}" ${attrs}>${lead}<div class="ck-row-state">${pill.issue(null, { name: r.name })}</div><div class="ck-row-body"><div class="ck-row-top ck-tl">${title}${num(r.name)}</div><div class="ck-row-meta"><code class="ck-id">${esc(r.path)}</code><span class="ck-mark bad">${IC.alert}CoDuck cannot read this file</span></div></div>${side}</div>`;
  }
  const meta = [];
  if (opts.product !== false) meta.push(chip.product(r.product));
  const blockers = opts.blockers != null ? opts.blockers : r.blockers;
  const openChildren = opts.openChildren != null ? opts.openChildren : r.openChildren;
  if (r.blocked) meta.push(`<span class="ck-mark blocked" data-cd="blocked-mark" title="An issue it names in blocked-by is open">${IC.block}${blockers != null ? `Blocked by ${blockers}` : "Blocked"}</span>`);
  if (r.childCount) meta.push(`<span class="ck-mark" data-cd="children-mark" title="Issues that are a part of this one">${IC.tree}${plural(r.childCount, "child", "children")}${openChildren ? `, ${openChildren} open` : ""}</span>`);
  if (opts.partOf !== false && r.partOf) {
    const titles = opts.titles || new Map();
    const shown = r.partOf.projects.slice(0, 2);
    for (const name of shown) meta.push(chip.project({ name, title: titles.has(name) ? titles.get(name) : name }));
    if (r.partOf.projects.length > 2) meta.push(`<span class="ck-more">+${r.partOf.projects.length - 2}</span>`);
    if (r.partOf.issues.length) meta.push(`<span class="ck-mark" title="A part of ${esc(r.partOf.issues.join(", "))}">part of ${r.partOf.issues.map((n) => `<a href="${esc(href("issue", n))}">${esc(idOf(n))}</a>`).join(", ")}</span>`);
  }
  if (opts.labels !== false && r.labels.length) meta.push(`<span class="ck-labels">${chip.labels(r.labels, { max: opts.labels == null ? 4 : opts.labels, offered: opts.offered })}</span>`);
  meta.push(problemsMark(r));
  if (opts.time !== false && r.changed) meta.push(`<span class="ck-when" data-cd="when">updated ${time(r.changed.at)}</span>`);
  if (opts.meta) meta.push(opts.meta);
  const state = opts.state === false ? "" : `<div class="ck-row-state">${pill.issue(r.state, opts.state === "menu" ? { menu: r.name } : { name: r.name })}</div>`;
  const cls = ["ck-row", "ck-irow", isOpen(r.state) ? "" : "closed", r.state === "proposed" ? "proposed" : "", lead ? "ck-lead" : "", opts.cls || ""].filter(Boolean).join(" ");
  return `<div class="${cls}" ${attrs}>${lead}${state}<div class="ck-row-body"><div class="ck-row-top ck-tl">${title}${num(r.name)}</div><div class="ck-row-meta">${meta.join("")}</div></div>${side}</div>`;
}

// Rule 180: an issue in one line, as Issues lists it: o.lead (its box), its star (o.star), its state with its menu,
// its title cut to the line, its id, its product, its first project (o.titles names the projects), at most two
// labels and how many more, the threads that wait on the reviewer (o.waiting), and the age of its latest activity.
// o.labelHref(label) makes a label a filter of the list, rule 239; on Home, rule 224, o.menu false makes the state a
// plain pill, o.labels false leaves the labels out, o.where false leaves out its product and its project, which a
// project's card says, and o.keep names the row among the lists that hold its issue.
function issueLine(r, o) {
  const opts = o || {};
  const to = href("issue", r.name);
  const titles = opts.titles || new Map();
  const where = [];
  const first = (r.projects || [])[0];
  if (opts.where !== false) where.push(chip.product(r.product));
  if (opts.where !== false && first) where.push(chip.project({ name: first, title: titles.has(first) ? titles.get(first) : first }));
  if (opts.labels !== false && r.labels.length) where.push(`<span class="ck-labels">${chip.labels(r.labels, { max: 2, offered: opts.offered, hrefOf: opts.labelHref, filter: !!opts.labelHref })}</span>`);
  if (opts.waiting) where.push(`<span class="ck-mark blocked" data-cd="waiting-mark" data-n="${opts.waiting}" title="Threads of its comments whose last word is not yours">${IC.comment}${plural(opts.waiting, "thread")} waiting</span>`);
  where.push(problemsMark(r));
  const stamp = r.activity ? r.activity.at : null;
  const cls = ["ck-line", isOpen(r.state) ? "" : "closed", opts.cls || ""].filter(Boolean).join(" ");
  return `<div class="${cls}" data-cd="issue-row" data-name="${esc(r.name)}" data-state="${esc(r.state || "")}" data-keep="${esc(opts.keep || `issue:${r.name}`)}" data-href="${esc(to)}"${opts.current ? ' aria-current="true"' : ""}>${opts.lead || ""}${opts.star || ""}${pill.issue(r.state, opts.menu === false ? { name: r.name } : { menu: r.name })}<a class="ck-line-t" href="${esc(to)}" data-cd="row-title" title="${esc(r.title)}">${esc(r.title)}</a>${num(r.name)}<span class="ck-line-where">${where.join("")}</span><span class="ck-line-when" data-cd="when" title="${stamp ? `Latest activity ${esc(fmtDate(stamp))}` : "No activity recorded"}">${time(stamp)}</span></div>`;
}

// Rule 186: the reviewer's star on an issue or a review, kind issue or review. o.on says it is set, o.words adds
// Star or Starred as on a head, and o.problem, the refusal of a pins file CoDuck cannot read, disables it, rule 190.
function star(kind, name, o) {
  const opts = o || {};
  const on = !!opts.on;
  const title = opts.problem ? opts.problem.message : on ? "Starred: a click takes the star away" : "Star it: it stands under Starred, at the top of its list";
  return `<button type="button" class="ck-star${on ? " on" : ""}${opts.words ? " worded" : ""}" data-cd="star" data-do="star" data-kind="${esc(kind)}" data-name="${esc(name)}" aria-pressed="${on}"${opts.problem ? " disabled" : ""} title="${esc(title)}">${on ? IC.starred : IC.star}${opts.words ? `<span>${on ? "Starred" : "Star"}</span>` : ""}</button>`;
}

// The handler of on("star"), which each view that draws a star registers in its mount. A star makes no toast, rule
// 187; its promise ends once the page shows it, so that a second click meanwhile writes nothing.
const starClicked = (b, e) => (e.type === "click" ? starWrite(b.dataset.kind, b.dataset.name, b.getAttribute("aria-pressed") !== "true").then(drawn, failed) : undefined);

// The mark of what does not fit in a thing's file, on its row and on its card; none for a file that fits.
function problemsMark(r) {
  const n = Array.isArray(r.problems) ? r.problems.length : r.problems || 0;
  return n ? `<span class="ck-mark bad" data-cd="problems-mark" data-n="${n}" title="What does not fit in its file">${IC.alert}${plural(n, "problem")}</span>` : "";
}

const empty = (text, hint) => `<p class="lsec-empty ck-empty" data-cd="empty">${esc(text)}${hint ? ` <span class="muted-sm">${esc(hint)}</span>` : ""}</p>`;

// What a view that is not built yet draws: one line of what goes there, and what the address names.
function stub(root, title, line, params) {
  const p = params || {};
  const asked = [...new URLSearchParams(location.search).entries()];
  root.innerHTML = `<div class="ck-wrap"><div class="ck-stub" data-cd="stub"><h1>${esc(title)}</h1><p class="ck-stub-line">${esc(line)}</p>${p.name ? `<p>The address names <code>${esc(p.name)}</code>.</p>` : ""}<p class="muted-sm">${asked.length ? `The address asks for ${asked.map(([k, v]) => `<code>${esc(k)}=${esc(v)}</code>`).join(", ")}.` : "The address asks for nothing in particular."}</p></div></div>`;
}

// The head of a product, a project or an issue, one element that holds both rows: its state before its title and
// id, then one line of what a reader looks for first, what the page adds, and one muted line of what is rarely
// needed. r is the thing's view or row; o: state (HTML of a pill), side (HTML at the right of the title), line,
// more, quiet (lists of pieces, as facts give them, or HTML), star (HTML after the title).
function head(kind, r, o) {
  const opts = o || {};
  const pen = r.unreadable ? "" : `<button type="button" class="icon-btn" data-do="title-edit" data-cd="title-edit" title="Change the title; the name stays">${IC.pencil}</button>`;
  const side = opts.side ? `<span class="grow"></span>${opts.side}` : "";
  const join = (list) => (list || []).filter(Boolean).join('<span class="ck-hsep" aria-hidden="true"></span>');
  const line = join(opts.line);
  const quiet = join(opts.quiet);
  return `<div class="ck-thing" data-cd="head" data-kind="${esc(kind)}" data-name="${esc(r.name)}" data-path="${esc(r.path || pathOf(kind, r.name))}"><div class="ck-head ck-thead">${opts.state || ""}<h1 class="ck-title"><span class="ck-title-t" data-cd="title">${esc(r.title)}</span> ${num(r.name)}</h1>${opts.star || ""}${pen}${side}</div><div class="ck-facts ck-hmeta">${line ? `<div class="ck-hline">${line}</div>` : ""}${opts.more || ""}${quiet ? `<div class="ck-hquiet">${quiet}</div>` : ""}</div></div>`;
}
const fact = (label, html, title) => `<div class="ck-fact"><span class="ck-fact-k"${title ? ` title="${esc(title)}"` : ""}>${esc(label)}</span><div class="ck-fact-v">${html}</div></div>`;
const facts = {
  // more: what else the name's question mark says.
  name(kind, r, more) {
    return `<span class="ck-hpart ck-hname" data-cd="fact-name">${nameBox(r.name)}${help(`The name never changes, so nothing that refers to the ${esc(kind)} has to; the title can.${more ? ` ${more}` : ""}`, "About the name")}</span>`;
  },
  // A product's Change is for an issue, a project and a review, but one that keeps its product, o.keeps, as a review
  // named by its product does (rule 479); note is what the question mark says about the product.
  product(kind, r, note, o) {
    const can = !r.unreadable && !(o && o.keeps) && (kind === "issue" || kind === "project" || kind === "review");
    const btn = can ? `<button type="button" class="btn xs" data-do="product-change" data-cd="product-change" data-kind="${esc(kind)}" data-name="${esc(r.name)}" data-from="${esc(r.product ? r.product.name : "")}" title="Give the ${esc(kind)} another product">${IC.pencil}Change</button>` : "";
    return `<span class="ck-hpart ck-hprod" data-cd="fact-product">${chip.product(r.product, { full: true })}${btn}${note ? help(note, "About the product") : ""}</span>`;
  },
  labels(kind, r) {
    return `<span class="ck-hpart ck-hlabels" data-cd="fact-labels">${r.unreadable ? '<span class="muted-sm">CoDuck cannot read its labels.</span>' : labelsEditor(kind, r)}</span>`;
  },
  history(r) {
    const one = (word, stamp) => (stamp ? `<span>${word}</span>${person(stamp.by, { at: stamp.at, role: stamp.role })}` : "");
    return `<span class="ck-hpart ck-hhist" data-cd="fact-history">${one("created by", r.created)}${one("last changed by", r.changed)}${help("From the history of the state repository; the file says neither.", "About the history")}</span>`;
  },
};

// The head of a section of a side column: its title and count, the question mark for what it means, its add
// controls at the right.
const sideHead = (title, count, note, adds, icon) =>
  `<h3 class="side-h ck-side-h"><span class="ck-side-t">${icon || ""}${esc(title)}${count != null && count !== "" ? ` <span class="muted">${count}</span>` : ""}${note ? help(note, `About ${title}`) : ""}</span>${adds ? `<span class="ck-side-adds">${adds}</span>` : ""}</h3>`;

// What is wrong with a file, from its view: for a file CoDuck cannot read, its problems and its raw text; otherwise
// the problems of what it holds. Empty when nothing is wrong.
function problemBox(r) {
  const list = r.problems || [];
  if (!list.length && !r.unreadable) return "";
  const items = list.map((p) => `<li>${p.line ? `Line ${p.line}: ` : ""}${esc(p.words)}</li>`).join("");
  if (r.unreadable) return `<div class="cd-header-bad ck-problem-box" data-cd="problem-box"><p><b>CoDuck cannot read ${esc(r.path)}.</b> It uses none of its fields and offers no control that would rewrite its header.</p><ul>${items}</ul><pre class="cd-code ck-raw" data-cd="raw">${esc(r.raw || "")}</pre></div>`;
  return `<div class="notice ck-problem-box" data-cd="problem-box"><p><b>Something in ${esc(r.path)} does not fit.</b> CoDuck shows it as written and repairs nothing.</p><ul>${items}</ul></div>`;
}

// The labels of a thing from its view, each with its cross, and Add label; r.offered are those its product offers.
// Rule 238: the labels of an issue and of a review are links to their list filtered by that label alone, but where
// o.links is false, as in the inbox.
function labelsEditor(kind, r, o) {
  const can = !r.unreadable;
  const list = { issue: "issues", review: "reviews" }[kind];
  const to = (l) => (list && !(o && o.links === false) ? href(list, null, { label: l }) : undefined);
  const chips = r.labels.map((l) => chip.label(l, { offered: kind === "product" ? undefined : r.offered, remove: can ? { kind, name: r.name } : null, href: to(l) })).join("");
  const offered = kind === "product" ? [] : r.offered || [];
  const addBtn = can ? `<button type="button" class="btn xs" data-do="label-add" data-cd="label-add" data-kind="${esc(kind)}" data-name="${esc(r.name)}" data-offered="${esc(JSON.stringify(offered))}">${IC.plus}Add label</button>` : "";
  return `<div class="ck-chips ck-labels-edit">${chips || '<span class="muted-sm">No labels.</span>'}${addBtn}</div>`;
}

// The text of a file of the state repository as Markdown, whose links to other files of it open their pages.
const renderText = (text, path) => R.renderMarkdown(text || "", path, { things: true, part: true, assets: true });

// What a control is, so that the one drawn again after a redraw is the same control: its tag and every data
// attribute it carries but those that say what it shows and not which it is, a count and a state. The pending
// activation, the focus kept through a redraw and the control of an open popover all know a control so.
const SHOWN = new Set(["n", "state"]);
function controlOf(el) {
  if (!el || !el.dataset) return "";
  const keys = Object.keys(el.dataset).filter((k) => !SHOWN.has(k)).sort();
  return [el.tagName, ...keys.map((k) => `${k}=${el.dataset[k]}`)].join("\u0001");
}
// Where a control stands, to find it again after root is drawn anew: what it is, the row marked data-keep around it,
// and among the controls of that row that are the same by controlOf, its place in their order.
const sameIn = (scope, key) => Array.from(scope.querySelectorAll("[data-cd], [data-do]")).filter((x) => controlOf(x) === key);
function placeOf(root, el) {
  const holder = el.parentElement && el.parentElement.closest("[data-keep]");
  const row = holder && root.contains(holder) ? holder : null;
  const key = controlOf(el);
  return { keep: row ? row.dataset.keep : null, key, index: sameIn(row || root, key).indexOf(el) };
}
function foundAt(root, at) {
  const scope = at.keep == null ? root : Array.from(root.querySelectorAll("[data-keep]")).find((x) => x.dataset.keep === at.keep);
  return (scope && sameIn(scope, at.key)[at.index]) || null;
}
// Whether the element, or one around it that carries data attributes, is the control known as key.
function within(el, key) {
  for (let x = el; key && x && x.nodeType === 1; x = x.parentElement) if (Object.keys(x.dataset).length && controlOf(x) === key) return true;
  return false;
}

// The element the last press of the pointer was on, recorded at the press, since a click focuses no button in some
// browsers; a key ends it.
let pressedOn = null;

// A popover under its anchor, in the layer above the page and its dialogs. o.id names it in data-menu; o.cls; o.at,
// a rectangle of the window that it stands under in the place of the anchor's, as the caret's line in a field.
let menuAt = null;
let menuOwner = "";
// Where Escape gives the focus back: to the control whose press opened the popover, else to where the focus was.
// A control drawn anew meanwhile is found again by its place.
let menuFrom = null;
let menuFromAt = null;
function menu(anchor, html, o) {
  const opts = o || {};
  const had = document.activeElement;
  const inside = had && had.closest && had.closest("#ck-menu");
  const from = pressedOn && anchor.contains(pressedOn) ? anchor : inside ? menuFrom : had;
  const fromAt = inside ? menuFromAt : from && from.dataset && (from.dataset.cd || from.dataset.do) ? placeOf(document.body, from) : null;
  closeMenu();
  menuFrom = from;
  menuFromAt = fromAt;
  menuAt = anchor;
  menuOwner = controlOf(anchor);
  const m = document.createElement("div");
  m.className = `tk-menu ck-menu ${opts.cls || ""}`;
  m.id = "ck-menu";
  m.dataset.cd = "ck-menu";
  m.dataset.menu = opts.id || "";
  m.setAttribute("role", "menu");
  m.innerHTML = html;
  layer().appendChild(m);
  placed(m, opts.at || anchor.getBoundingClientRect());
  const input = m.querySelector("input");
  if (input) input.focus();
  return m;
}
// A popover stands inside the window: under r, the place of its control, where its height fits there, else above it.
function placed(m, r, height) {
  const h = height || m.offsetHeight;
  m.style.left = `${Math.max(8, Math.min(r.left, innerWidth - m.offsetWidth - 8))}px`;
  m.style.top = `${r.bottom + 4 + h > innerHeight ? Math.max(8, r.top - h - 4) : r.bottom + 4}px`;
}
function closeMenu() {
  const m = document.getElementById("ck-menu");
  if (m) m.remove();
  menuAt = null;
  menuFrom = null;
  menuFromAt = null;
  menuOwner = "";
}
const menuOpen = () => !!document.getElementById("ck-menu");

// A second press of the control that opened the popover id closes it: closesOwn closes it and says so, and the
// control's action then opens nothing.
function closesOwn(anchor, id) {
  const m = document.getElementById("ck-menu");
  if (!m || m.dataset.menu !== id || menuOwner !== controlOf(anchor)) return false;
  closeMenu();
  return true;
}

const layer = () => document.getElementById("ck-layer") || document.body;

// A list to choose from with a field that narrows it by words. o: id, caption, placeholder, items [{value, html,
// words, checked, part}], create(q) giving the HTML of a last row that makes something new of what was typed, or
// null, max, typed (what the field holds when it opens), onPick(value, made), and again: when onPick gives a promise
// that answers false, as failed does, the finder opens again at its control with the words that were typed. An
// item's part is the words of a line that stands before the first item of that part shown; o.ordered keeps the
// items in their order while words are typed, where else those whose name the words begin come first.
function finder(anchor, o) {
  const control = anchor.getBoundingClientRect();
  let tallest = 0;
  const m = menu(anchor, `${o.caption ? `<div class="tk-cap">${o.caption}</div>` : ""}<input class="tk-find" data-cd="ck-find" placeholder="${esc(o.placeholder || "Filter")}" autocomplete="off" spellcheck="false"><div class="tk-mlist"></div>`, { id: o.id, cls: `wide ck-finder ${o.cls || ""}`, at: control });
  const input = m.querySelector("input");
  const list = m.querySelector(".tk-mlist");
  if (o.typed) {
    input.value = o.typed;
    input.setSelectionRange(o.typed.length, o.typed.length);
  }
  const draw = () => {
    const q = input.value.trim();
    const lq = q.toLowerCase();
    const rank = (it) => (String(it.value).toLowerCase() === lq ? 0 : String(it.value).toLowerCase().startsWith(lq) || String(it.words || "").toLowerCase().startsWith(lq) ? 1 : 2);
    const shown = o.items
      .map((it, i) => ({ it, i }))
      .filter((x) => matchesWords(x.it.words || x.it.value, q))
      .sort((a, b) => (q && !o.ordered ? rank(a.it) - rank(b.it) : 0) || a.i - b.i)
      .slice(0, o.max || 60);
    const extra = o.create && q ? o.create(q) : null;
    const line = (x, k) => (x.it.part && (k === 0 || shown[k - 1].it.part !== x.it.part) ? `<div class="tk-cap grp" data-cd="pick-part" data-part="${esc(x.it.part.toLowerCase())}">${esc(x.it.part)}</div>` : "");
    list.innerHTML =
      shown.map((x, k) => `${line(x, k)}<button type="button" class="tk-mi${k === 0 ? " on" : ""}" data-cd="ck-choice" data-value="${esc(x.it.value)}" data-i="${x.i}"${x.it.checked == null ? "" : ` aria-checked="${!!x.it.checked}"`}>${x.it.html}</button>`).join("") +
      (extra ? `<button type="button" class="tk-mi${shown.length ? "" : " on"}" data-cd="ck-new">${IC.plus}${extra}</button>` : "") +
      (!shown.length && !extra ? '<div class="tk-cap" data-cd="ck-none">Nothing matches.</div>' : "");
    // The finder was placed before it had rows. It stands by the tallest it has been, so that it moves only where
    // its rows would end outside the window, and not as the reader's words make its list shorter.
    tallest = Math.max(tallest, m.offsetHeight);
    placed(m, control, tallest);
  };
  const choose = (b) => {
    if (!b) return;
    const typed = input.value.trim();
    const at = placeOf(document.body, anchor);
    closeMenu();
    const got = b.dataset.cd === "ck-new" ? o.onPick(typed, true) : o.onPick(o.items[Number(b.dataset.i)].value, false);
    if (!o.again || !got || typeof got.then !== "function") return;
    got.then((ok) => {
      const again = ok === false && (anchor.isConnected ? anchor : foundAt(document.body, at));
      if (again && !menuOpen()) finder(again, { ...o, typed });
    });
  };
  input.addEventListener("input", draw);
  input.addEventListener("keydown", (e) => {
    const all = [...list.querySelectorAll(".tk-mi")];
    const at = all.findIndex((b) => b.classList.contains("on"));
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const next = all[Math.max(0, Math.min(all.length - 1, at + (e.key === "ArrowDown" ? 1 : -1)))];
      for (const b of all) b.classList.toggle("on", b === next);
      if (next) next.scrollIntoView({ block: "nearest" });
    } else if (e.key === "Enter") {
      e.preventDefault();
      choose(all[at]);
    }
  });
  list.addEventListener("click", (e) => {
    const b = e.target.closest(".tk-mi");
    if (b && e.detail === 1) swallowSecond();
    choose(b);
  });
  draw();
  return m;
}

// The second press of a double click on a choice comes after the picker closed, on what stood beneath it: its events
// (a count above 1) are swallowed, until a single press, a key or the double click time ends the watch.
function swallowSecond() {
  const kinds = ["mousedown", "mouseup", "click", "dblclick", "keydown"];
  const end = () => {
    clearTimeout(timer);
    for (const k of kinds) document.removeEventListener(k, seen, true);
  };
  const seen = (e) => {
    if (e.type === "keydown" || e.detail < 2) return end();
    e.preventDefault();
    e.stopPropagation();
    if (e.type === "dblclick") end();
  };
  for (const k of kinds) document.addEventListener(k, seen, true);
  const timer = setTimeout(end, 500);
}

// The pickers read the rows they offer, and one whose rows come after an Escape or a click elsewhere does not
// open, nor one whose read failed, which says so in a toast; o: exclude (names or labels to leave out), caption, placeholder, onPick(value, made). pick.issue takes
// o.open (open ones only) and, so that no pick writes a loop of children, o.parentOf (a parent for that issue: it
// and what is under it are left out) or o.childOf (a child of that issue: it and what it is under are left out);
// pick.product o.current; pick.label o.offered, the labels the thing's product offers, which come first, and o.used,
// false to offer only those and what is typed; pick.review the reviews of the listing, refused ones left out, rule
// 212: the open ones, then after a line Finished the finished ones, each part the newest latest activity first. o.typed
// is what the field holds when it opens, and o.again opens the picker again with them when the write fails, as
// finder says. Each gives the popover, or null when it did not open.
let picking = null;
async function rowsFor(...kinds) {
  if (!picking) picking = newest((list) => Promise.all(list.map((kind) => rows(kind))));
  try {
    return await picking(kinds);
  } catch (err) {
    failed(err);
    return null;
  }
}
const dropPicks = () => picking && picking.drop();
const pick = {
  async issue(anchor, o) {
    const skip = new Set(o.exclude || []);
    const found = await rowsFor("issue");
    if (!found) return null;
    if (o.parentOf) for (const n of [o.parentOf, ...below(o.parentOf, found[0])]) skip.add(n);
    if (o.childOf) for (const n of [o.childOf, ...above(o.childOf, found[0])]) skip.add(n);
    const list = found[0].filter((r) => !r.unreadable && !skip.has(r.name) && (!o.open || isOpen(r.state)));
    const items = list.map((r) => ({ value: r.name, words: `${r.name} ${r.title}`, html: `${dot(r.state)}<span class="t">${esc(r.title)}</span>${num(r.name)}` }));
    return finder(anchor, { id: "issue", caption: o.caption, placeholder: o.placeholder || "Find an issue by its title or name", items, typed: o.typed, again: o.again, onPick: o.onPick, cls: "ck-pick-issue" });
  },
  async project(anchor, o) {
    const skip = new Set(o.exclude || []);
    const found = await rowsFor("project");
    if (!found) return null;
    const list = found[0].filter((r) => !r.unreadable && !skip.has(r.name));
    const items = list.map((r) => ({ value: r.name, words: `${r.name} ${r.title}`, html: `${IC.project}<span class="t">${esc(r.title)}</span>${num(r.name)}<span class="muted-sm">${esc(productWords(r.product))}</span>` }));
    return finder(anchor, { id: "project", caption: o.caption, placeholder: o.placeholder || "Find a project", items, typed: o.typed, again: o.again, onPick: o.onPick });
  },
  async product(anchor, o) {
    const found = await rowsFor("product");
    if (!found) return null;
    const list = found[0].filter((r) => !r.unreadable);
    const items = list.map((r) => ({ value: r.name, words: `${r.name} ${r.title}`, checked: r.name === o.current, html: `${r.name === o.current ? IC.check : '<span class="pm-gap"></span>'}<span class="t">${esc(r.title)}</span><code class="muted-sm">${esc(r.name)}</code>` }));
    return finder(anchor, { id: "product", caption: o.caption, placeholder: o.placeholder || "Find a product", items, again: o.again, onPick: o.onPick });
  },
  async label(anchor, o) {
    const skip = new Set(o.exclude || []);
    const found = o.used === false ? [[], []] : await rowsFor("issue", "project");
    if (!found) return null;
    const [issues, projects] = found;
    const offered = (o.offered || []).filter((x) => !skip.has(x));
    const used = [...new Set([...issues, ...projects].flatMap((r) => r.labels || []))].sort().filter((x) => !skip.has(x) && !offered.includes(x));
    const item = (x, note) => ({ value: x, words: x, html: `${IC.tag}<span class="t">${esc(x)}</span><span class="muted-sm">${note}</span>` });
    const items = [...offered.map((x) => item(x, "offered")), ...used.map((x) => item(x, "in use, not offered"))];
    const create = (q) => (items.some((it) => it.value === q) || skip.has(q) ? null : `A new label <b>${esc(q)}</b>`);
    return finder(anchor, { id: "label", caption: o.caption, placeholder: o.placeholder || "Find or type a label", items, create, typed: o.typed, again: o.again, onPick: o.onPick });
  },
  async review(anchor, o) {
    const skip = new Set(o.exclude || []);
    const found = await rowsFor("review");
    if (!found) return null;
    const at = (r) => Date.parse(r.activity || "") || 0;
    const list = found[0].filter((r) => !r.refused && !skip.has(r.name)).sort((a, b) => at(b) - at(a));
    const item = (r) => ({ value: r.name, part: r.state === "open" ? null : "Finished", words: `${r.name} ${r.title} ${productWords(r.product)} ${r.branch}`, html: `${pill.review(r.state, r.status, r.relation, r.head, r.recorded && r.recorded.head)}<span class="t" title="${esc(r.title)}">${esc(r.title)}</span>${num(r.name)}<span class="muted-sm">${esc(productWords(r.product))}</span>` });
    const items = [...list.filter((r) => r.state === "open"), ...list.filter((r) => r.state !== "open")].map(item);
    return finder(anchor, { id: "review", caption: o.caption, placeholder: o.placeholder || "Find a review", items, ordered: true, typed: o.typed, again: o.again, onPick: o.onPick, cls: "ck-pick-review" });
  },
};

// The states of an issue or a project to choose from, the current one checked; choosing one calls onPick(state).
function stateMenu(anchor, kind, current, onPick) {
  const row = (s) => `<button type="button" class="tk-mi${current === s ? " on" : ""}" data-cd="ck-choice" data-value="${esc(s)}" aria-checked="${current === s}" title="${esc(MEANS[s])}">${kind === "project" ? pill.project(s) : `${dot(s)}${esc(s)}`}<span class="muted-sm ck-mi-note">${esc(MEANS[s])}</span></button>`;
  const html =
    kind === "project"
      ? `<div class="tk-cap">The state of the project is its own: nothing reads it from its issues.</div>${PROJECT_STATES.map(row).join("")}`
      : `<div class="tk-cap">The state, in the issue's header. Choosing one commits at once.</div><div class="tk-cap grp">Open</div>${OPEN_STATES.map(row).join("")}<div class="tk-cap grp">Closed</div>${["complete", "cancelled"].map(row).join("")}`;
  const m = menu(anchor, html, { id: `${kind}-state`, cls: "wide" });
  m.addEventListener("click", (e) => {
    const b = e.target.closest("[data-value]");
    if (!b) return;
    closeMenu();
    if (b.dataset.value !== current) onPick(b.dataset.value);
  });
  return m;
}

// A dialog in CoDuck's look. o: id (data-dialog), title, body (HTML), ok (its words, or false for none), cancel,
// hint, wide, onOpen(box), onOk(box), which may be async and gives false to keep the dialog open. The focus goes
// back where it was when the dialog closes.
let dialogFrom = null;
function dialog(o) {
  closeDialog();
  dialogFrom = document.activeElement;
  const back = document.createElement("div");
  back.className = "modal-back";
  back.id = "ck-dialog";
  back.dataset.cd = "ck-dialog";
  back.dataset.dialog = o.id || "";
  const foot = o.ok === false ? "" : `<footer class="modal-foot">${o.hint ? `<span class="cmp-hint">${o.hint}</span>` : ""}<button type="button" class="btn" data-dlg="cancel" data-cd="dialog-cancel">${esc(o.cancel || "Cancel")}</button><button type="button" class="btn primary" data-dlg="ok" data-cd="dialog-ok">${esc(o.ok || "OK")}</button></footer>`;
  back.innerHTML = `<div class="modal${o.wide ? " ck-wide" : ""}" role="dialog" aria-modal="true" aria-label="${esc(o.title)}"><header class="modal-head"><h2>${esc(o.title)}</h2><button type="button" class="icon-btn" data-dlg="cancel" data-cd="${foot ? "dialog-close" : "dialog-cancel"}" title="Close">${IC.x}</button></header><div class="modal-body">${o.body || ""}</div>${foot}</div>`;
  layer().appendChild(back);
  const box = back.querySelector(".modal");
  let busy = false;
  const ok = async () => {
    if (busy) return;
    busy = true;
    try {
      if ((!o.onOk || (await o.onOk(box)) !== false) && back.isConnected) closeDialog();
    } finally {
      busy = false;
    }
  };
  back.addEventListener("click", (e) => {
    const b = e.target.closest("[data-dlg]");
    if (e.target === back || (b && b.dataset.dlg === "cancel")) closeDialog();
    else if (b && b.dataset.dlg === "ok") ok();
  });
  back.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && e.target.tagName === "INPUT") {
      e.preventDefault();
      ok();
    }
  });
  // A dialog without a field takes the focus on its close button, so that a key reaches it.
  const first = box.querySelector("input, textarea, select") || box.querySelector("[data-dlg=cancel]");
  if (first) first.focus();
  if (o.onOpen) o.onOpen(box);
  return box;
}
function closeDialog() {
  const d = document.getElementById("ck-dialog");
  if (!d) return;
  d.remove();
  if (dialogFrom && dialogFrom.isConnected) dialogFrom.focus();
  dialogFrom = null;
}
const dialogOpen = () => !!document.getElementById("ck-dialog");

// What a write committed, or why it was refused. o.fail marks a refusal; o.undo, a function, puts an Undo button
// on it. A toast that offers Undo stays while the pointer is on it, and goes a moment after the pointer leaves.
let toastTimer = 0;
let toastWired = false;
function hideToast() {
  const t = document.getElementById("ck-toast");
  if (t && !t.matches(":hover")) t.classList.remove("show");
}
function toast(html, o) {
  const opts = o || {};
  const t = document.getElementById("ck-toast");
  if (!t) return;
  if (!toastWired) {
    toastWired = true;
    t.addEventListener("mouseleave", () => {
      if (!t.classList.contains("show")) return;
      clearTimeout(toastTimer);
      toastTimer = setTimeout(hideToast, 2000);
    });
  }
  t.innerHTML = `<span class="ck-toast-t">${html}</span>${opts.undo ? '<button type="button" class="tbtn" data-cd="toast-undo">Undo</button>' : ""}`;
  t.classList.toggle("ck-fail", !!opts.fail);
  t.classList.toggle("act", !!opts.undo);
  if (opts.undo) {
    t.querySelector("[data-cd=toast-undo]").addEventListener(
      "click",
      () => {
        t.classList.remove("show");
        opts.undo();
      },
      { once: true },
    );
  }
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(hideToast, opts.undo ? 8000 : 4200);
}

// The editors that are open, each with what it stands in for, so that keepPlace opens one again after a redraw
// with what was typed, and the reader can write on while the page follows a change.
const editors = new Set();
// Whether an editor will stand over the element once the redraw under way ends, as keepPlace opens it again there.
const edited = (el) => [...editors].some((e) => !e.box.isConnected && e.find(document) === el);

// The saves of one editor run one after another, each made over the value the save before it left, so that the
// value that stays is the one saved last. o.save(value, over) writes and throws what refused it, o.saved(value) says
// what was written. The server refuses a save made over a value it no longer holds and answers the one it holds:
// the editor stays open with what was written in it, the next save is made over that value, and the saves asked for
// before the refusal was known are dropped; a refusal that comes after the editor closed says so in a toast. A save
// asked for again with the value of the save under way or waiting is that save. When the last save answers and the
// field holds another value, typed meanwhile, the editor stays open with it, over the value saved. o.live is the
// editor shown now, which keepPlace may have opened again, with value() what its field holds; o.what names the
// value, "text" or "title".
function saveInTurn(o, value) {
  if (o.waiting > 0 && value === o.asked) return o.turn;
  const made = o.refusals || 0;
  o.asked = value;
  o.waiting = (o.waiting || 0) + 1;
  const run = async () => {
    try {
      if (made !== (o.refusals || 0)) return;
      if (value === o.from) {
        if (o.waiting === 1 && o.live) o.live.unchanged();
        return;
      }
      const answer = await o.save(value, o.from);
      o.from = answer && typeof answer.value === "string" ? answer.value : value;
      o.stored = null;
      if (o.waiting === 1 && o.live && o.live.value() === value) o.live.close();
      if (o.saved) o.saved(value);
    } catch (err) {
      o.refusals = made + 1;
      const stored = err.status === 409 && err.body && typeof err.body.value === "string" ? err.body.value : null;
      if (stored == null) {
        failed(err);
        return;
      }
      o.from = stored;
      o.stored = stored;
      if (o.live) o.live.refused();
      else toast(`<code>${esc(o.path)}</code> has another ${esc(o.what)} since you opened the editor, so your save is not written.`, { fail: true });
    } finally {
      o.waiting -= 1;
    }
  };
  o.turn = (o.turn || Promise.resolve()).then(run);
  return o.turn;
}

// The title of a head changed in place: Enter or Save saves, in turn (saveInTurn, with o.save and o.saved); Escape
// or Cancel puts the title back. o: title, the one it opens over, and path.
function editTitle(headEl, o, focus = true) {
  const shown = headEl.querySelector(".ck-thead .ck-title");
  const pen = headEl.querySelector("[data-cd=title-edit]");
  if (o.from == null) o.from = o.title;
  o.what = "title";
  const form = document.createElement("div");
  form.className = "ck-title-edit";
  form.innerHTML = `<input class="ck-input" data-cd="title-input" aria-label="The title" value="${esc(o.title)}"><button type="button" class="btn primary sm" data-cd="title-save">Save</button><button type="button" class="btn sm" data-cd="title-cancel">Cancel</button><p class="ck-hint">The first heading of ${esc(o.path)}. The name stays as it is.</p><p class="ck-hint warn" data-cd="title-conflict" hidden></p>`;
  shown.hidden = true;
  if (pen) pen.hidden = true;
  (pen || shown).after(form);
  const input = form.querySelector("input");
  const conflict = form.querySelector("[data-cd=title-conflict]");
  const gone = () => {
    if (o.live === live) o.live = null;
  };
  const open = { box: form, field: input, again: (to, focus) => editTitle(to, o, focus), gone, find: (root) => root.querySelector(`[data-cd=head][data-kind="${cssEsc(headEl.dataset.kind)}"][data-name="${cssEsc(headEl.dataset.name)}"]`) };
  editors.add(open);
  const done = () => {
    editors.delete(open);
    if (o.live === live) o.live = null;
    form.remove();
    shown.hidden = false;
    if (pen) pen.hidden = false;
  };
  const refused = () => {
    conflict.hidden = o.stored == null;
    if (o.stored != null) conflict.innerHTML = `<code>${esc(o.path)}</code> has another title since you opened it: ${esc(o.stored)}. Save again to replace it with yours, or Cancel to keep it.`;
  };
  const live = { close: done, unchanged: done, refused, value: () => input.value.trim() };
  o.live = live;
  refused();
  const save = () => {
    const title = input.value.trim();
    if (!title) return done();
    return saveInTurn(o, title);
  };
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      save();
    } else if (e.key === "Escape") {
      e.stopPropagation();
      done();
    }
  });
  form.querySelector("[data-cd=title-save]").addEventListener("click", save);
  form.querySelector("[data-cd=title-cancel]").addEventListener("click", done);
  if (focus) {
    input.focus();
    input.select();
  }
  return form;
}

// The text of a file edited as Markdown beside its preview, in place of what el shows, the Edit of its card
// (text-edit) hidden meanwhile. o: text, path (whose links the preview follows), save and saved as saveInTurn takes
// them, onCancel(). Ctrl or Cmd with Enter saves. Opening it again from the same o, as keepPlace does after a
// redraw, keeps the text it opened over, its saves and a refusal with the stored text. A redraw finds el again by
// its data-keep, or else its data-cd.
function editText(el, o, focus = true) {
  const of = /^(products|projects|issues)\/([^/]+)\.md$/.exec(o.path || "");
  const thing = of ? `${of[1]}/${of[2]}` : null;
  const attaching = thing ? ` data-attach="${esc(thing)}"` : "";
  const box = document.createElement("div");
  box.className = "ck-texted";
  box.dataset.cd = "text-editor";
  box.innerHTML = `<div class="ck-texted-conflict" data-cd="text-conflict" hidden></div><div class="ck-texted-panes"><div class="ck-texted-cap">Markdown</div><div class="ck-texted-cap">Preview</div><textarea class="ck-texted-src" data-cd="text-input"${attaching} spellcheck="false" aria-label="The text, as Markdown"></textarea><div class="ck-texted-preview prose" data-cd="text-preview"></div></div><div class="ck-texted-foot">${thing ? attachButton(thing, 'data-do="attach"') : ""}<span class="cmp-hint">Markdown. Saving commits ${esc(o.path)}.</span><span class="grow"></span>${previewButton('data-do="editor-preview"')}<button type="button" class="btn sm" data-cd="text-cancel">Cancel</button><button type="button" class="btn sm primary" data-cd="text-save">Save</button></div>`;
  const ta = box.querySelector("textarea");
  const preview = box.querySelector("[data-cd=text-preview]");
  const conflict = box.querySelector("[data-cd=text-conflict]");
  if (o.from == null) o.from = o.text || "";
  o.what = "text";
  ta.value = o.text || "";
  const show = () => preview.replaceChildren(renderText(ta.value, o.path));
  const which = el.dataset.keep ? `[data-keep="${cssEsc(el.dataset.keep)}"]` : `[data-cd="${cssEsc(el.dataset.cd)}"]`;
  const gone = () => {
    if (o.live === live) o.live = null;
  };
  const open = { box, field: ta, again: (to, focus) => editText(to, Object.assign(o, { text: ta.value }), focus), gone, find: (root) => root.querySelector(which) };
  editors.add(open);
  const edit = (holder) => {
    const card = holder.closest("[data-cd=text], [data-cd=brief]");
    return card ? card.querySelector("[data-cd=text-edit]") : null;
  };
  const close = () => {
    editors.delete(open);
    if (o.live === live) o.live = null;
    if (!box.isConnected) return;
    const button = edit(box);
    if (button) button.hidden = false;
    box.replaceWith(el);
    el.hidden = false;
  };
  const cancel = () => {
    close();
    if (o.onCancel) o.onCancel();
  };
  const refused = () => {
    conflict.hidden = o.stored == null;
    if (o.stored == null) return;
    conflict.innerHTML = `<p class="ck-hint warn"><code>${esc(o.path)}</code> has another text since you opened the editor. Save again to replace it with yours, or Cancel to keep it.</p><button type="button" class="btn xs" data-cd="text-stored-show" aria-expanded="${!!o.storedShown}">Show the stored text</button><pre class="ck-texted-stored" data-cd="text-stored"${o.storedShown ? "" : " hidden"}>${esc(o.stored)}</pre>`;
    conflict.querySelector("[data-cd=text-stored-show]").addEventListener("click", () => {
      o.storedShown = !o.storedShown;
      refused();
    });
  };
  const unchanged = () => {
    toast("The text did not change, so there is nothing to commit.");
    cancel();
  };
  const live = { close, unchanged, refused, value: () => ta.value };
  o.live = live;
  refused();
  const saving = box.querySelector("[data-cd=text-save]");
  const save = () => (uploadingIn(ta.value) ? undefined : saveInTurn(o, ta.value));
  const waits = () => {
    saving.disabled = uploadingIn(ta.value);
  };
  const button = edit(el);
  if (button) button.hidden = true;
  ta.addEventListener("input", show);
  ta.addEventListener("input", waits);
  ta.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      save();
    }
  });
  saving.addEventListener("click", save);
  box.querySelector("[data-cd=text-cancel]").addEventListener("click", cancel);
  el.replaceWith(box);
  show();
  waits();
  if (focus) ta.focus();
  return box;
}

// Redraws root with draw() so that what the reader looked at stays where it was: the element marked data-keep at
// the top of what scrolls, the field written in with its caret, what was typed in fields marked data-keep, the
// control that had the focus (keepFocus), and each editor that was open, opened again where its place is drawn
// again, with what it held, and with the focus only if it had it. o.scroller names what scrolls inside root, found
// again after the redraw, for a part of a page that scrolls on its own, as the preview of the inbox.
function keepPlace(root, draw, o) {
  const inside = o && o.scroller;
  const scrollerOf = () => (inside && root.querySelector(inside)) || root.closest(".ck-main") || root;
  const scroller = scrollerOf();
  const top = scroller.getBoundingClientRect().top;
  let point = null;
  const zoomedCard = zoomedElement();
  for (const el of root.querySelectorAll("[data-keep]")) {
    if (zoomedCard && zoomedCard.contains(el)) continue;
    const at = el.getBoundingClientRect().top - top;
    if (at <= 1 && el.getClientRects().length && (!point || at > point.at)) point = { key: el.dataset.keep, at };
  }
  const pixels = scroller.scrollTop;
  const active = document.activeElement;
  const field = active && root.contains(active) && active.dataset && active.dataset.keep && active.matches("input, textarea") ? { key: active.dataset.keep, start: active.selectionStart, end: active.selectionEnd, scroll: active.scrollTop } : null;
  const typed = new Map(Array.from(root.querySelectorAll("input[data-keep], textarea[data-keep]"), (f) => [f.dataset.keep, f.value]));
  const open = [...editors].filter((e) => root.contains(e.box)).map((e) => ({ e, value: e.field.value, start: e.field.selectionStart, end: e.field.selectionEnd, focused: active === e.field, scroll: e.field.scrollTop }));
  const back = focusKept(root);
  const scrolled = keepScrolls(root);
  draw();
  scrolled();
  const keyed = (key) => Array.from(root.querySelectorAll("[data-keep]")).find((x) => x.dataset.keep === key);
  for (const [key, value] of typed) {
    const again = keyed(key);
    if (again && "value" in again && again.value !== value) again.value = value;
  }
  for (const was of open) {
    if (root.contains(was.e.box)) continue;
    editors.delete(was.e);
    const place = was.e.find(root);
    // An editor whose place the redraw took away is closed, and a refusal of its save says so in a toast.
    if (!place || place.closest("[data-cd=text-editor], .ck-title-edit")) {
      was.e.gone();
      continue;
    }
    const box = was.e.again(place, was.focused);
    const now = [...editors].find((x) => x.box === box);
    now.field.value = was.value;
    now.field.dispatchEvent(new Event("input"));
    now.field.scrollTop = was.scroll;
    if (was.focused) {
      now.field.focus({ preventScroll: true });
      now.field.setSelectionRange(was.start, was.end);
    }
  }
  const scrolls = scrollerOf();
  scrolls.scrollTop = pixels;
  const again = point && keyed(point.key);
  if (again) scrolls.scrollTop += again.getBoundingClientRect().top - scrolls.getBoundingClientRect().top - point.at;
  const f = field && keyed(field.key);
  if (f) {
    f.focus({ preventScroll: true });
    if (field.start != null && f.setSelectionRange) f.setSelectionRange(field.start, field.end);
    f.scrollTop = field.scroll;
  }
  back();
}

// What scrolls on its own in root, which a redraw draws anew: each table of rendered Markdown, sideways, and the text
// zoomed. The returned function puts each back. A table is known by its place: the file or the text it stands in and
// the line it starts at, else its order there, so that a table added above it takes nothing of its place. A zoomed
// text is put back by the reader's place in it, and drawn anew it has the focus again, so that the scroll keys reach it.
function keepScrolls(root) {
  const tables = () => {
    const seen = new Map();
    const of = (t, at, field) => {
      const el = t.closest(at);
      return el ? el.dataset[field] : "";
    };
    return Array.from(root.querySelectorAll(".cd-md table"), (t) => {
      const scope = [of(t, "[data-path]", "path"), of(t, "[data-cd^=split-]", "cd"), of(t, "[data-thread]", "thread"), of(t, "[data-keep]", "keep"), t.closest(".desc-inner") ? "desc" : ""].join("|");
      const n = seen.get(scope) || 0;
      seen.set(scope, n + 1);
      return [`${scope}|${t.dataset.ls == null ? `#${n}` : t.dataset.ls}`, t];
    });
  };
  const was = new Map(tables().filter(([, t]) => t.scrollLeft).map(([k, t]) => [k, t.scrollLeft]));
  const card = zoomedElement();
  const held = !!card && root.contains(card);
  const down = held ? card.scrollTop : 0;
  const point = held ? readingPlace(card) : null;
  const focused = held && card.contains(document.activeElement);
  return () => {
    for (const [k, t] of tables()) if (was.has(k)) t.scrollLeft = was.get(k);
    const now = zoomedElement();
    if (!held || !now) return;
    if (now !== card) {
      now.scrollTop = down;
      if (zoomed !== "dialog") now.tabIndex = -1;
      if (focused) now.focus({ preventScroll: true });
    }
    const place = point && placesIn(now).find((el) => placeKey(el) === point.key);
    if (place) now.scrollTop += place.getBoundingClientRect().top - now.getBoundingClientRect().top - point.at;
  };
}

// The reader's place in a zoomed text: the block of the text itself, or the thread under one, that starts nearest at or
// above the line under the head. Blocks of a drafted text or of a preview beside it carry the same lines and are none.
const ZOOMED_TEXT = "[data-cd=text-body], .desc-inner";
function placesIn(card) {
  const text = card.querySelector(ZOOMED_TEXT);
  return text ? Array.from(text.querySelectorAll("[data-ls], [data-cd=thread]")).filter((el) => !el.parentElement.closest("[data-cd=thread]")) : [];
}
const placeKey = (el) => (el.dataset.cd === "thread" ? `thread ${el.dataset.thread}` : `${el.tagName} ${el.dataset.ls}`);
function readingPlace(card) {
  const top = card.getBoundingClientRect().top;
  const line = card.firstElementChild.getBoundingClientRect().bottom;
  const places = placesIn(card);
  let found = null;
  for (const el of places) {
    if (!el.getClientRects().length) continue;
    const at = el.getBoundingClientRect().top;
    if (at > line + 1) break;
    if (!found || at >= found.at) found = { el, at };
  }
  if (!found) return null;
  // A runnable block and its code share a key: the first of them is the one a redraw finds again.
  const key = placeKey(found.el);
  return { key, at: places.find((el) => placeKey(el) === key).getBoundingClientRect().top - top };
}

// Draws root with draw() and gives the focus back to the control in root that had it, found again by its place.
function keepFocus(root, draw) {
  const back = focusKept(root);
  draw();
  back();
}
// The control in root that has the focus, as what gives it the focus back once root is drawn anew. A field marked
// data-keep and the field of an editor are keepPlace's, with their caret.
function focusKept(root) {
  const active = document.activeElement;
  if (!active || active === root || !root.contains(active) || !(active.dataset.cd || active.dataset.do)) return () => {};
  if (active.matches("input, textarea, select") && (active.dataset.keep || active.closest("[data-cd=text-editor], .ck-title-edit"))) return () => {};
  const at = placeOf(root, active);
  return () => {
    if (active.isConnected) return;
    const again = foundAt(root, at);
    if (again) again.focus({ preventScroll: true });
  };
}

// The hint under the title field of a dialog that makes a thing: the name it will get, from the rows of its kind,
// as the reader types. o.tail follows the name; o.empty stands while the title is empty.
function nameHint(box, list, o) {
  const opts = o || {};
  const title = box.querySelector("[data-field=title]");
  const hint = box.querySelector("[data-cd=name-hint]");
  const show = () => {
    const t = title.value.trim();
    hint.innerHTML = t ? `Its name will be <code>${esc(nameFor(t, list))}</code>.${opts.tail ? ` ${esc(opts.tail)}` : ""}` : esc(opts.empty || "Its name is made from the title, and never changes after.");
  };
  title.addEventListener("input", show);
  show();
}

// The labels of a thing a dialog makes: chips of those chosen, each with its cross, a field where Enter adds one,
// and the labels the chosen product offers to pick from. labelsFieldHtml() draws it; labelsField(box, productOf)
// wires it, productOf() giving the product row the form names (with its labels) or null, and gives a function that
// answers the labels chosen, what is typed in the field among them.
const labelsFieldHtml = () => `<div class="ck-field"><span>Labels <span class="muted">optional</span></span><div class="ck-chips ck-dlg-labels" data-f="chosen"></div><input class="ck-input" data-cd="field" data-field="labels" list="ck-offered" placeholder="Type a label and press Enter" autocomplete="off"><datalist id="ck-offered"></datalist><p class="ck-hint" data-f="offered"></p></div>`;
function labelsField(box, productOf) {
  const chosen = [];
  const field = box.querySelector("[data-field=labels]");
  const draw = () => {
    const p = productOf();
    const offered = p ? p.labels || [] : [];
    box.querySelector("[data-f=chosen]").innerHTML = chosen.map((l) => `<span class="ck-label rm${p && !offered.includes(l) ? " stray" : ""}" data-cd="label" data-label="${esc(l)}">${esc(l)}<button type="button" data-cd="label-remove" data-label="${esc(l)}" data-rm="${esc(l)}" title="Leave this label out">${IC.x}</button></span>`).join("");
    const left = offered.filter((l) => !chosen.includes(l));
    const some = left.slice(0, 6).map((l) => `<button type="button" class="link" data-cd="label-offer" data-label="${esc(l)}" data-add="${esc(l)}">${esc(l)}</button>`).join(", ");
    box.querySelector("[data-f=offered]").innerHTML = !p ? "Choose a product to see the labels it offers. Any text is a label." : offered.length ? `${esc(p.title)} offers ${esc(plural(offered.length, "label"))}; type to find one. ${some}` : `${esc(p.title)} offers no labels; any text is a label.`;
    box.querySelector("#ck-offered").innerHTML = left.map((l) => `<option value="${esc(l)}"></option>`).join("");
  };
  const take = (l) => {
    const v = String(l || "").trim();
    if (v && !chosen.includes(v)) chosen.push(v);
    field.value = "";
    draw();
  };
  // Enter in the field adds the label; anywhere else in the dialog it is the dialog's own.
  field.addEventListener("keydown", (e) => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    e.stopPropagation();
    take(field.value);
  });
  box.addEventListener("click", (e) => {
    const rm = e.target.closest("[data-rm]");
    const ad = e.target.closest("[data-add]");
    if (rm) {
      chosen.splice(chosen.indexOf(rm.dataset.rm), 1);
      draw();
    } else if (ad) take(ad.dataset.add);
  });
  const product = box.querySelector("[data-field=product]");
  if (product) product.addEventListener("change", draw);
  draw();
  return () => {
    const typed = field.value.trim();
    return typed && !chosen.includes(typed) ? [...chosen, typed] : [...chosen];
  };
}

// What a dialog's form refuses, in its error line; gives false, which an onOk passes on to keep the dialog open.
function formError(box, words) {
  const line = box.querySelector("[data-cd=ck-error]");
  line.hidden = false;
  line.textContent = words;
  return false;
}

// What a view draws when its first read fails: for one thing that is not there, that nothing has its name, else the
// server's words; the page draws itself once the state repository answers again. o: kind and name for one thing,
// title for a list page, retry for a Try again (read-retry) whose clicks the caller takes.
function readFailed(err, o) {
  const opts = o || {};
  if (opts.kind && err.status === 404) {
    return `<div class="ck-wrap"><div class="ck-nothing" data-cd="not-found" data-name="${esc(opts.name || "")}"><h1>No such ${esc(opts.kind)}</h1><p>${esc(err.message)}</p><p><a href="${esc(href(opts.kind, null))}">All ${esc(opts.kind)}s</a></p></div></div>`;
  }
  const head = opts.title ? `<div class="ck-head"><h1 data-cd="page-title">${esc(opts.title)}</h1></div>` : "";
  return `<div class="ck-wrap">${head}${failedLine("the state repository", err, opts.retry)}</div>`;
}
// A read of a view that failed: while the view has drawn nothing, its failure in place of the view (readFailed, with
// o); once it has, the view stays as it was and one toast says so when its reads start to fail, none while they
// keep failing. The watch reads again on the next poll; readWorked, after a read that came back, ends the run.
let readsFailing = false;
function failedRead(where, err, drawn, o) {
  if (!drawn) {
    where.innerHTML = readFailed(err, o);
    return;
  }
  if (readsFailing) return;
  readsFailing = true;
  toast(`CoDuck could not read the state repository: ${esc(err.message)}. The page shows what it read before, and reads again on the next poll.`, { fail: true });
}
const readWorked = () => {
  readsFailing = false;
};
// The line of a read that failed: what could not be read and the server's words, with a Try again when retry is set.
const failedLine = (what, err, retry) => `<p class="notice fail" data-cd="read-failed">CoDuck could not read ${esc(what)}: ${esc(err.message)}. The page draws itself once it answers again.${retry ? ' <button type="button" class="btn sm" data-cd="read-retry">Try again</button>' : ""}</p>`;

async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const t = document.createElement("textarea");
    t.value = text;
    document.body.appendChild(t);
    t.select();
    document.execCommand("copy");
    t.remove();
  }
  toast(`Copied <b>${esc(text)}</b>`);
}

// ==== files attached to things, rules 298 to 302

// The button Attach in the foot of a box of a text of the state repository, whose field carries the same thing,
// FOLDER/NAME; attrs are what its page dispatches it by.
const attachButton = (thing, attrs, cls = "btn sm") => `<button type="button" class="${cls}" data-cd="attach" ${attrs} data-attach="${esc(thing)}" title="Attach a file; or paste or drop it into the text">Attach</button>`;

// Preview, in the foot of every editor beside a preview, shows or hides that preview, and is the reader's choice for
// every editor: kept in the browser as coduck.preview, and in memory where the browser keeps nothing, and shown as the
// class ck-edit-nopreview of the root element, so that a redraw, which draws an editor anew, keeps it.
const LAYOUT_ITEM = "coduck.preview";
let layout = null;
function editorLayout() {
  if (layout) return layout;
  let v = {};
  try {
    v = JSON.parse(localStorage.getItem(LAYOUT_ITEM) || "{}") || {};
  } catch {
    v = {};
  }
  layout = { preview: v.preview !== false };
  return layout;
}
function togglePreview() {
  layout = { preview: !editorLayout().preview };
  try {
    localStorage.setItem(LAYOUT_ITEM, JSON.stringify(layout));
  } catch {
    // A browser that keeps nothing still shows the choice on this page.
  }
  showLayout();
}

// Zoom lays one text over the whole window, the page dimmed around it: the text of an issue, a product, a project's
// brief or a review's description, with its editor while it is edited, or the dialog of an editor, which then takes
// nearly the whole window. It is the page's alone and kept nowhere: a second press, Escape, a click beside it, or the
// text or dialog leaving the page ends it, and the page under it is where it was. It is shown as the attribute
// data-zoom of the root element, which names what is zoomed, so that a redraw keeps it.
const ZOOMS = { issue: ".issue-text", product: ".products-text", brief: ".ck-card.project-brief", desc: "#ov .desc-card", dialog: ".modal:has(> .modal-body > .editor), .modal.nt-modal" };
let zoomed = null;
let under = null;
const zoomedElement = () => (zoomed ? document.querySelector(ZOOMS[zoomed]) : null);
const zoomedNow = () => zoomed;
function zoom(what) {
  const to = what && ZOOMS[what] && what !== zoomed ? what : null;
  if (to === zoomed) return;
  const was = zoomed === "dialog" ? null : zoomedElement();
  // Read before the zoom ends: a box that scrolls no more loses the focus in some browsers.
  const held = !!was && was === document.activeElement;
  // The page under a text that leaves its flow grows shorter; its place is given back when the zoom ends, found again
  // by what it is, since a redraw meanwhile may have drawn it anew.
  if (!zoomed && to && to !== "dialog") {
    const el = document.querySelector(ZOOMS[to]);
    const box = el && el.parentElement.closest(UNDER);
    under = box ? { what: UNDER.split(", ").find((s) => box.matches(s)), top: box.scrollTop } : null;
  }
  zoomed = to;
  showLayout();
  if (!zoomed && under) {
    const { what, top } = under;
    under = null;
    const box = document.querySelector(what);
    if (box) box.scrollTop = top;
  }
  // A text zoomed no more gives up the focus it took, so that no focus ring stays around it.
  if (was) {
    if (held) was.blur();
    was.removeAttribute("tabindex");
  }
  // The keys of a zoomed text, the scroll keys among them, go to it.
  const el = zoomedElement();
  if (el && zoomed !== "dialog" && !el.contains(document.activeElement)) {
    el.tabIndex = -1;
    el.focus({ preventScroll: true });
  }
}
const UNDER = "#body .ov, #body .col, .ck-main";

// The pressed state of the two kinds of buttons, set on the page after each draw, so that the HTML a view draws does
// not change with them, and the backdrop of a zoomed text, which takes the clicks beside it.
function showLayout() {
  const root = document.documentElement;
  root.classList.toggle("ck-edit-nopreview", !editorLayout().preview);
  if (zoomed) root.dataset.zoom = zoomed;
  else delete root.dataset.zoom;
  for (const b of document.querySelectorAll(".ck-layout")) {
    const pressed = b.dataset.cd === "editor-preview" ? editorLayout().preview : b.dataset.zoom === zoomed;
    if (b.getAttribute("aria-pressed") !== String(pressed)) b.setAttribute("aria-pressed", String(pressed));
  }
  let back = document.getElementById("ck-zoom-back");
  if (zoomed && zoomed !== "dialog" && !back) {
    back = document.createElement("div");
    back.id = "ck-zoom-back";
    back.dataset.cd = "zoom-back";
    back.addEventListener("click", () => {
      if (backPress) zoom(null);
    });
    document.body.append(back);
  } else if ((!zoomed || zoomed === "dialog") && back) back.remove();
}

// The foot of an editor beside its preview: Preview, and Zoom where the editor is a dialog, since an editor in the
// page is zoomed with its text from the head of the text. attrs dispatch them, data-do or data-act by the caller, as
// for attachButton.
const previewButton = (attrs, cls = "btn sm") =>
  `<button type="button" class="${cls} ck-layout" data-cd="editor-preview" ${attrs} title="Show the preview beside the text, or hide it">Preview</button>`;
// what is a key of ZOOMS; key, the key that does the same on the page, where there is one.
const zoomButton = (what, attrs, cls = "btn sm", key = "") =>
  `<button type="button" class="${cls} ck-layout" data-cd="zoom" data-zoom="${what}" ${attrs} title="Zoom: show this ${what === "dialog" ? "editor" : "text"} across the whole window; press again or Escape to go back${key ? ` (${key})` : ""}">${IC.zoom}Zoom</button>`;

// A press keeps the focus and the caret in the text. A press beside a zoomed text that closes a popover or the words of
// a question mark does that alone, one at a time, as Escape does: this runs before the press closes them.
let backPress = false;
document.addEventListener("mousedown", (e) => {
  if (e.target.closest && e.target.closest(".ck-layout")) e.preventDefault();
});
document.addEventListener(
  "mousedown",
  (e) => {
    backPress = e.target.id === "ck-zoom-back" && !document.getElementById("ck-menu") && !helpPinned;
  },
  true,
);
// Escape closes what is on top, one at a time: a popover of the shell first, which takes the key before this, then a
// layer over the zoom (a dialog over a zoomed text, the large diagram, a menu), and only then the zoom, a zoomed
// dialog's too, which stays open. The review's list of commits, which the zoom covers, waits under it.
const OVER_ZOOM = "[data-cd=diagram-backdrop], .menu:not(.commits-menu)";
document.addEventListener(
  "keydown",
  (e) => {
    if (e.key !== "Escape" || e.defaultPrevented || e.isComposing || e.keyCode === 229 || !zoomed) return;
    if (dialogOpen() || menuOpen() || document.querySelector(OVER_ZOOM)) return;
    if (zoomed !== "dialog" && document.querySelector(".modal-back")) return;
    e.preventDefault();
    e.stopPropagation();
    zoom(null);
  },
  true,
);
window.addEventListener("storage", (e) => {
  if (e.key !== LAYOUT_ITEM) return;
  layout = null;
  showLayout();
});
// After a draw that adds the buttons, their pressed states; and the end of a zoom whose text or dialog is gone.
const drawsButtons = (n) => n.nodeType === 1 && (n.matches(".ck-layout") || !!n.querySelector(".ck-layout"));
new MutationObserver((records) => {
  if (zoomed && !zoomedElement()) zoom(null);
  else if (records.some((r) => Array.prototype.some.call(r.addedNodes, drawsButtons))) showLayout();
}).observe(document.documentElement, { childList: true, subtree: true });
showLayout();

// The placeholders of the uploads under way, so that two of one name at once never stand for each other.
const uploading = new Set();
const holding = (text) => Array.from(document.querySelectorAll("textarea[data-attach]")).find((f) => f.value.includes(text));
// No text is saved or posted while it holds the placeholder of an upload under way: its Save, Comment or Post is off
// until the upload answers, which puts the link in its place or takes the placeholder out.
const uploadingIn = (text) => Array.from(uploading).some((placeholder) => text.includes(placeholder));
function placeholderOf(file) {
  const shown = (file.name || "pasted").replace(/\s+/g, " ").replace(/[\\[\]]/g, "\\$&");
  for (let n = 1; ; n += 1) {
    const text = `![Uploading ${shown}${n > 1 ? ` (${n})` : ""}…]()`;
    if (!uploading.has(text) && !holding(text)) return text;
  }
}

// Puts by in the place of from to to in the field, the caret at caret or else kept where it was among the words
// around them, and tells the box, whose state, kept words and preview follow.
function swap(field, from, to, by, caret) {
  const [start, end] = [field.selectionStart, field.selectionEnd];
  const moved = (at) => (at >= to ? at + by.length - (to - from) : at > from ? from + by.length : at);
  field.setRangeText(by, from, to);
  if (caret == null) field.setSelectionRange(moved(start), moved(end));
  else field.setSelectionRange(caret, caret);
  field.dispatchEvent(new Event("input", { bubbles: true }));
}

// Each file is an upload of its own, which a placeholder stands for at the caret, one per line, until the server
// answers; the answer's Markdown then goes where a box holds the placeholder now, and a refusal takes it out with the
// line breaks it came with. lead and trail are the breaks put before and after a placeholder. A placeholder at the
// start of its line that goes takes the break after it, which was the next one's lead, and the last one's trail
// passes to the one before it that is still there.
function attachFiles(field, files) {
  if (!files.length) return;
  const thing = field.dataset.attach;
  const [folder, name] = [thing.slice(0, thing.indexOf("/")), thing.slice(thing.indexOf("/") + 1)];
  const v = field.value;
  const [start, end] = [field.selectionStart, field.selectionEnd];
  const lead = start > 0 && v[start - 1] !== "\n";
  const trail = end < v.length && v[end] !== "\n";
  const group = [];
  for (const file of files) {
    const text = placeholderOf(file);
    uploading.add(text);
    group.push({ file, text, lead: lead || group.length > 0, trail: false, gone: false });
  }
  group[group.length - 1].trail = trail;
  const lines = group.map((r) => r.text).join("\n");
  swap(field, start, end, `${lead ? "\n" : ""}${lines}${trail ? "\n" : ""}`, start + (lead ? 1 : 0) + lines.length);
  // Puts by in the place of the placeholder, from and to of a text being what ends gives, in the box that holds it now,
  // or else in the text of a box whose field is not drawn, as a composer in its Preview tab, which the page takes in
  // on the event coduck-attach (rule 303); answers whether one held it.
  const place = (r, by, ends) => {
    const there = holding(r.text);
    if (there) {
      swap(there, ...ends(there.value), by);
      return true;
    }
    const put = (text) => {
      const [from, to] = ends(text);
      return text.slice(0, from) + by + text.slice(to);
    };
    return !document.dispatchEvent(new CustomEvent("coduck-attach", { cancelable: true, detail: { text: r.text, put } }));
  };
  const own = (r) => (text) => [text.indexOf(r.text), text.indexOf(r.text) + r.text.length];
  const takeOut = (r) => {
    const at = group.indexOf(r);
    const kept = r.trail ? group.slice(0, at).reverse().find((x) => !x.gone) : null;
    const after = group.slice(at + 1).find((x) => !x.gone);
    const next = !r.lead && after && after.lead ? after : null;
    r.gone = true;
    if (kept) kept.trail = true;
    if (next) next.lead = false;
    place(r, "", (text) => {
      let [from, to] = own(r)(text);
      if (r.lead && text[from - 1] === "\n") from -= 1;
      if (((r.trail && !kept) || next) && text[to] === "\n") to += 1;
      return [from, to];
    });
  };
  for (const r of group) {
    attachTo(folder, name, r.file)
      .then(
        (a) => {
          if (!place(r, a.markdown, own(r))) toast(`Attached ${esc(a.name)}; its place is gone from the text, so no link was put in`);
        },
        (err) => {
          takeOut(r);
          toast(`Not attached: ${esc(err.message)}`, { fail: true });
        },
      )
      .finally(() => uploading.delete(r.text));
  }
}

// The field of the box a button Attach stands in.
function boxField(button) {
  for (let at = button.parentElement; at; at = at.parentElement) {
    const field = at.querySelector("textarea[data-attach]");
    if (field) return field;
  }
  return null;
}

// The files picked go in at the caret the field had when the button was pressed, also into the field a redraw drew in
// its place meanwhile, known as keepPlace knows it.
function pickFiles(button) {
  const was = boxField(button);
  if (!was) return;
  const kept = { value: was.value, start: was.selectionStart, end: was.selectionEnd };
  const input = Object.assign(document.createElement("input"), { type: "file", multiple: true, hidden: true });
  input.addEventListener("cancel", () => input.remove());
  input.addEventListener("change", () => {
    const files = Array.from(input.files);
    input.remove();
    const d = was.dataset;
    const same = d.keep ? `[data-keep="${cssEsc(d.keep)}"]` : d.key ? `[data-key="${cssEsc(d.key)}"]` : `[data-cd="${cssEsc(d.cd)}"]`;
    const field = was.isConnected ? was : document.querySelector(`textarea[data-attach="${cssEsc(d.attach)}"]${same}`);
    if (!field) return;
    if (field !== was && field.value === kept.value) field.setSelectionRange(kept.start, kept.end);
    attachFiles(field, files);
  });
  document.body.append(input);
  input.click();
}

// The data-do dispatcher: on(name, fn) gives the control of that name its action, fn(el, event); a later on() of
// the same name replaces it. listen(root) passes the clicks, inputs and changes inside root to the closest control.
// An action that writes gives the promise of its write: until it ends, another click on the same control, or Enter
// on it, does nothing, so that a double click writes once.
const handlers = new Map();
const on = (name, fn) => handlers.set(name, fn);
const acting = new Set();
function listen(root) {
  if (root.dataset.listening) return;
  root.dataset.listening = "1";
  const pass = (e) => {
    const el = e.target.closest && e.target.closest("[data-do]");
    if (!el || !root.contains(el)) return;
    const fn = handlers.get(el.dataset.do);
    if (!fn) return;
    const activation = e.type === "click" || e.type === "keydown";
    const key = activation ? controlOf(el) : "";
    if (activation && acting.has(key)) return;
    const got = fn(el, e);
    if (!activation || !got || typeof got.then !== "function") return;
    acting.add(key);
    // A rejection stays unhandled, so that the page's errors show it as before.
    got.finally(() => acting.delete(key));
  };
  root.addEventListener("click", pass);
  root.addEventListener("input", pass);
  root.addEventListener("change", pass);
  root.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && e.target.matches && e.target.matches("[role=link][data-do]")) {
      e.preventDefault();
      pass(e);
    }
  });
}

// The popover closes, with the focus back on the control whose press opened it or where the focus was, found again
// by its place where a redraw drew it anew, with no scroll; says whether one was open.
function closeMenuBack() {
  dropPicks();
  if (!menuOpen()) return false;
  const back = menuFrom && !menuFrom.isConnected && menuFromAt ? foundAt(document.body, menuFromAt) : menuFrom;
  closeMenu();
  if (back && back.isConnected && back !== document.body) back.focus({ preventScroll: true });
  return true;
}

// Escape closes the topmost of the help, a popover and a dialog, and says whether it closed one.
function escape() {
  dropPicks();
  if (helpAt) {
    const was = helpAt;
    hideHelp();
    if (was.isConnected) was.focus();
    return true;
  }
  if (closeMenuBack()) return true;
  if (dialogOpen()) {
    closeDialog();
    return true;
  }
  return false;
}

// The question mark's text shows on hover and on focus while it is there, and stays from a click to the next
// click elsewhere or Escape.
let helpAt = null;
let helpPinned = false;
let helpTimer = 0;
function showHelp(btn, pinned) {
  clearTimeout(helpTimer);
  if (helpAt && helpAt !== btn) hideHelp();
  let tip = document.getElementById("ck-help");
  if (!tip) {
    tip = document.createElement("div");
    tip.id = "ck-help";
    tip.className = "ck-help-tip";
    tip.dataset.cd = "ck-help";
    tip.setAttribute("role", "tooltip");
    layer().appendChild(tip);
  }
  tip.innerHTML = btn.dataset.help;
  helpAt = btn;
  helpPinned = !!pinned;
  btn.setAttribute("aria-expanded", "true");
  btn.setAttribute("aria-describedby", "ck-help");
  btn.classList.add("on");
  const r = btn.getBoundingClientRect();
  const left = Math.max(8, Math.min(r.left - 10, document.documentElement.clientWidth - tip.offsetWidth - 8));
  const below = r.bottom + 6 + tip.offsetHeight < innerHeight || r.top - 6 - tip.offsetHeight < 0;
  tip.style.left = `${Math.round(left)}px`;
  tip.style.top = `${Math.round(below ? r.bottom + 6 : r.top - 6 - tip.offsetHeight)}px`;
}
function hideHelp() {
  clearTimeout(helpTimer);
  const tip = document.getElementById("ck-help");
  if (tip) tip.remove();
  if (helpAt) {
    helpAt.setAttribute("aria-expanded", "false");
    helpAt.removeAttribute("aria-describedby");
    helpAt.classList.remove("on");
  }
  helpAt = null;
  helpPinned = false;
}
document.addEventListener("mouseover", (e) => {
  const b = e.target.closest && e.target.closest("[data-cd=help]");
  if (b) {
    if (helpAt === b) clearTimeout(helpTimer);
    else if (!helpPinned) showHelp(b, false);
    return;
  }
  if (e.target.closest && e.target.closest("#ck-help")) return clearTimeout(helpTimer);
  if (helpAt && !helpPinned) helpTimer = setTimeout(hideHelp, 150);
});
document.addEventListener(
  "click",
  (e) => {
    const b = e.target.closest && e.target.closest("[data-cd=help]");
    if (b) {
      e.preventDefault();
      e.stopPropagation();
      if (helpAt === b && helpPinned) hideHelp();
      else showHelp(b, true);
      return;
    }
    if (helpAt && !(e.target.closest && e.target.closest("#ck-help"))) hideHelp();
  },
  true,
);
document.addEventListener("focusin", (e) => {
  const b = e.target.closest && e.target.closest("[data-cd=help]");
  if (b && helpAt !== b) showHelp(b, false);
});
document.addEventListener("focusout", (e) => {
  const b = e.target.closest && e.target.closest("[data-cd=help]");
  if (b && helpAt === b && !helpPinned) hideHelp();
});

// A press outside an open popover and its control closes it; a press on that control, as drawn now, is its own.
document.addEventListener(
  "mousedown",
  (e) => {
    pressedOn = e.target;
    dropPicks();
    const m = document.getElementById("ck-menu");
    if (m && !m.contains(e.target) && !(menuAt && menuAt.contains(e.target)) && !within(e.target, menuOwner)) closeMenu();
  },
  true,
);
document.addEventListener(
  "keydown",
  () => {
    pressedOn = null;
  },
  true,
);

// The controls the pieces above draw, and what they do unless a view gives them another action.
// What another product means for a thing, in the picker that changes it and in the toast after.
const MOVES = {
  issue: { caption: "Another product moves the issue: its file stays where it is, and it keeps its labels.", toast: "the issue keeps its labels and no file moves" },
  project: { caption: "Another product: the project is about that product from then on, and its file stays where it is. Its issues and reviews keep their own products.", toast: "its issues and reviews keep their own products and no file moves" },
};

// The toast of a write: what it committed, as the file and what changed in it, or why the server refused it.
// o goes to the toast, as its undo; failed gives false, which an onSave or an onOk passes on to keep its editor.
// unwritten says why the page wrote nothing to the file it names.
const wrote = (kind, name, what, o) => toast(`<code>${esc(pathOf(kind, name))}</code>: ${what}`, o);
const unwritten = (kind, name, why, o) => toast(`<code>${esc(pathOf(kind, name))}</code> ${why}`, o);
const failed = (err) => {
  toast(esc(err.message), { fail: true });
  return false;
};

// ==== an action on many things as one commit, and its Undo

// The most changes one commit takes, as the route of a change of many things allows.
const MOST = 500;
// The lists whose order a file keeps, where the Undo of a removal puts an item back before the one that followed it.
const ORDERED = { project: "issues", issue: "children" };

// One action on many things at a time, from its pick until the page has drawn what it wrote, or the read after it
// failed: a pick, a move or a drop meanwhile does nothing, and is not kept for later.
let turn = null;
const pending = () => turn !== null;
function inTurn(write) {
  if (!write || typeof write.then !== "function") return write;
  turn = write;
  const free = () => {
    if (turn === write) turn = null;
  };
  write.then(free, free);
  return write;
}

// The item that followed this one in the list as the change found it, of those the list holds after it.
function follower(was, item, now) {
  for (const x of was.slice(was.indexOf(item) + 1)) if (x !== item && now.includes(x)) return x;
  return null;
}

// The changes that undo those of the commit that wrote, in the reverse order, from what the server answered alone:
// a set goes back to the value it was made over, over the value it wrote; an add becomes a remove; a remove becomes
// an add, in an ordered list before the item that followed it in was; a move becomes a move back before the item
// that followed it in was, or to the end. Each change of a list is made over the list the change left, items, so
// that another writer's change of it since refuses the Undo. A set without over, which no action of the page sends,
// has no value to go back to and is not undone. The page sends one item to a change.
function inverse(list, answer) {
  const back = [];
  list.forEach((c, i) => {
    const r = answer.results[i] || {};
    if (!r.wrote) return;
    if ("set" in c) {
      if ("over" in c) back.push(change.set(c.kind, c.name, c.set, c.over, c.value));
      return;
    }
    const was = r.was || [];
    const now = r.items || [];
    if ("add" in c) back.push(change.remove(c.kind, c.name, c.field, c.add, now));
    else if ("remove" in c) back.push(change.add(c.kind, c.name, c.field, c.remove, ORDERED[c.kind] === c.field ? follower(was, c.remove[0], now) : null, now));
    else back.push(change.move(c.kind, c.name, c.field, c.move, follower(was, c.move, now), now));
  });
  return back.reverse();
}

// Who changed a thing last, as its row says, or null when it cannot be read.
async function whoChanged(kind, name) {
  try {
    const r = (await rows(kind)).find((x) => x.name === name);
    return r && r.changed ? r.changed.by : null;
  } catch {
    return null;
  }
}

// What a commit refused by one of its changes, because of what its thing holds, says: the file of that change, who
// changed it since the page showed it, and that nothing is written; the page reads every row again, as a refusal over
// another value already makes it do. Any other refusal or failure says the server's words. Answers whether the
// thing refused it.
async function refusedBy(list, err, undoing) {
  const at = err.body && typeof err.body.change === "number" ? list[err.body.change] : null;
  if (!at || (err.status !== 409 && err.status !== 404)) return failed(err);
  if (!("value" in err.body)) readAgain();
  const path = `<code>${esc(pathOf(at.kind, at.name))}</code>`;
  const what = undoing ? "so the Undo writes nothing" : "so nothing is written";
  if (err.status === 404) {
    toast(`${path} is gone, ${what}: ${esc(err.message)}`, { fail: true });
    return true;
  }
  const by = await whoChanged(at.kind, at.name);
  const now = "value" in err.body && at.set === "state" ? `, and its state is ${esc(err.body.value)} now` : "";
  toast(`${path} was changed by ${esc(by || "someone else")} after ${undoing ? "the commit it undoes" : "the page showed it"}${now}, ${what}.`, { fail: true });
  return true;
}

// The changes, in their order, as one commit, and the toast of what it did, which offers Undo; it ends once the page
// has drawn what it wrote, or the read after it failed. o: what(done, files), the words of what it did, done being the
// changes that wrote and files how many files they changed; nothing(), the words when no change wrote; landed(back,
// done), what to wait for in place of every watcher, as the inbox waits for its rows; undo, false for none or a
// function(back) that undoes in place of the commit of the changes back; undoing, true for the commit of an Undo.
// More than MOST changes are not sent. Answers {answer, back} once written, {refused} when what a thing holds
// refused a change, or null when nothing was sent or the write failed otherwise; it never rejects.
async function commit(list, o) {
  if (!list.length) return null;
  if (list.length > MOST) {
    toast(`That is ${list.length} changes, and one commit takes at most ${MOST}. Nothing is written.`, { fail: true });
    return null;
  }
  let answer;
  try {
    answer = await changes(list);
  } catch (err) {
    const refused = await refusedBy(list, err, o.undoing);
    await drawn();
    return refused ? { refused: err } : null;
  }
  const back = inverse(list, answer);
  const done = list.filter((_, i) => answer.results[i] && answer.results[i].wrote);
  await (o.landed ? o.landed(back, done) : drawn());
  const files = [...new Set(done.map((c) => pathOf(c.kind, c.name)))];
  if (!files.length) {
    toast(o.nothing ? o.nothing() : "Nothing is written: the files hold all of it already.");
    return { answer, back };
  }
  const again = () => inTurn(commit(back, { what: (d, n) => (n === 1 ? "back as it was" : "back as they were"), undo: false, undoing: true }));
  const undo = o.undo === false || !back.length ? null : typeof o.undo === "function" ? () => o.undo(back) : again;
  toast(`${files.length === 1 ? `<code>${esc(files[0])}</code>:` : `${files.length} files in one commit:`} ${o.what(done, files.length)}`, { undo });
  return { answer, back };
}

// The product of a thing a dialog makes, as a select of the products that can be read. o: chosen (a name), none
// (the words of a first choice of no product, which the form then refuses), cls (of the field).
function productField(products, o) {
  const opts = o || {};
  const choices = products.filter((p) => !p.unreadable).map((p) => `<option value="${esc(p.name)}"${p.name === opts.chosen ? " selected" : ""}>${esc(p.title)}</option>`);
  const none = opts.none ? `<option value="">${esc(opts.none)}</option>` : "";
  return `<label class="ck-field${opts.cls ? ` ${opts.cls}` : ""}"><span>Product</span><select class="ck-input" data-cd="field" data-field="product">${none}${choices.join("")}</select></label>`;
}
on("copy", (el, e) => e.type === "click" && copy(el.dataset.text));
on("attach", (el, e) => {
  if (e.type === "click") pickFiles(el);
});
on("editor-preview", (el, e) => {
  if (e.type === "click") togglePreview();
});
on("zoom", (el, e) => {
  if (e.type === "click") zoom(el.dataset.zoom);
});
on("product-open", (el, e) => {
  if (e.type === "click" || e.type === "keydown") location.href = el.dataset.href;
});
on("label-remove", (el, e) => {
  if (e.type !== "click") return;
  const { kind, name, label } = el.dataset;
  return remove(kind, name, "labels", [label]).then(() => wrote(kind, name, `labels loses ${esc(label)}`), failed);
});
on("label-add", async (el, e) => {
  if (e.type !== "click") return;
  if (closesOwn(el, "label")) return;
  const { kind, name } = el.dataset;
  const has = Array.from(el.closest(".ck-labels-edit").querySelectorAll("[data-cd=label]"), (c) => c.dataset.label);
  pick.label(el, {
    exclude: has,
    offered: JSON.parse(el.dataset.offered || "[]"),
    caption: "Labels its product offers come first",
    onPick: (label) => add(kind, name, "labels", [label]).then(() => wrote(kind, name, `labels gains ${esc(label)}`), failed),
  });
});
on("issue-state", (el, e) => {
  if (e.type !== "click") return;
  if (closesOwn(el, "issue-state")) return;
  const { name, state } = el.dataset;
  stateMenu(el, "issue", state, (to) => set("issue", name, "state", to).then(() => wrote("issue", name, `state ${esc(state)} becomes ${esc(to)}`), failed));
});
on("project-state", (el, e) => {
  if (e.type !== "click") return;
  if (closesOwn(el, "project-state")) return;
  const { name, state } = el.dataset;
  stateMenu(el, "project", state, (to) => set("project", name, "state", to).then(() => wrote("project", name, `state ${esc(state)} becomes ${esc(to)}`), failed));
});
on("title-edit", (el, e) => {
  if (e.type !== "click") return;
  const h = el.closest("[data-cd=head]");
  const { kind, name, path } = h.dataset;
  const title = h.querySelector("[data-cd=title]").textContent;
  editTitle(h, {
    title,
    path,
    save: (to, over) => set(kind, name, "title", to, over),
    saved: (to) => wrote(kind, name, `the first heading becomes "${esc(to)}"; the name ${esc(name)} stays`),
  });
});
on("product-change", async (el, e) => {
  if (e.type !== "click") return;
  if (closesOwn(el, "product")) return;
  const { kind, name, from } = el.dataset;
  const means = MOVES[kind];
  pick.product(el, {
    current: from,
    caption: means.caption,
    onPick: (to) => to !== from && set(kind, name, "product", to).then(() => wrote(kind, name, `product ${esc(from || "none")} becomes ${esc(to)}; ${means.toast}`), failed),
  });
});
