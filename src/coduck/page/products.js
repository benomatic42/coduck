// The views Products, at /products, and of one product, at /products/NAME: each product with its origin and the
// counts that open the lists it narrows, and Add a product; one product with its head, its origin, its text, the
// labels it offers and those in use that it does not offer, and the tiles of its inbox, projects, issues and
// reviews.
// Takes S, esc and plural from state.js, the requests from things.js, the listing of reviews from list.js, the
// product a review counts under from listbar.js and the pieces from ui.js. Offers mount, refresh and keys.
import { S, esc, plural } from "./state.js";
import { rows, view, problems, create, set, text, add, remove, href, idOf, newest } from "./things.js";
import { loadListing } from "./list.js";
import { productKey } from "./listbar.js";
import { wrote, failed, closesOwn, IC, num, help, chip, head, facts, problemBox, renderText, empty, dialog, pick, keepPlace, editText, failedRead, readWorked, nameHint, formError, on, zoomButton } from "./ui.js";

export { mount, refresh, keys };

const keys = null;
const ORIGIN_FORM = "https://github.com/owner/repository";
const LIST_OF = { inbox: "inbox", projects: "project", issues: "issue", reviews: "review" };
const ABOUT = "A product is a piece of software we work on. It has one origin, the repository that holds its code, or none yet. Its projects and issues are kept in CoDuck's state repository either way.";

let root = null;
let one = null;
let got = null;
let fetchAll = null;
let editingOrigin = false;
let writingOrigin = false;
let made = null;

async function mount(el, params) {
  root = el;
  one = params.name || null;
  fetchAll = newest(load);
  takeOver();
  let found;
  try {
    found = await fetchAll();
  } catch (err) {
    failedRead(root, err, false, failure());
    return;
  }
  if (!found) return;
  readWorked();
  got = found;
  draw();
}

// The rows are read first, so that the redraw itself is one step and keepPlace can keep the reader's place.
async function refresh() {
  let found;
  try {
    found = await fetchAll();
  } catch (err) {
    // A product that is gone says so; a read that began after the first one takes its place, and so draws what the
    // first would have drawn.
    failedRead(root, err, !!got && !(one && err.status === 404), failure());
    return;
  }
  if (!found) return;
  readWorked();
  got = found;
  redraw();
}

function redraw() {
  keepPlace(root, draw);
  const input = root.querySelector("[data-cd=origin-input]");
  if (input) warn(root.querySelector("[data-f=same]"), sameOrigin(input.value, one));
}

async function load() {
  const [products, issues, reviews, troubles, product] = await Promise.all([rows("product"), rows("issue"), listingNow(), one ? [] : problems(), one ? view("product", one) : null]);
  return { products, troubles, product, tally: tally(issues, reviews) };
}

// The counts of reviews are the listing's, the one the Reviews list and its tab count from, waited for until it was
// read once and read again with it, so that Products reads no listing of its own; a refresh follows it once it moved.
async function listingNow() {
  if (!S.listing) await loadListing();
  return S.listing ? S.listing.reviews : [];
}

const failure = () => (one ? { kind: "product", name: one } : { title: "Products" });

// The reviews count under the product the Reviews list's Product filter keeps them under, so that a count and the
// list it opens agree.
function tally(issues, reviews) {
  const by = new Map();
  const of = (name) => by.get(name) || by.set(name, { inbox: 0, outside: 0, open: 0, reviews: 0 }).get(name);
  for (const r of issues) if (!r.unreadable && r.product && r.state === "inbox") of(r.product.name).inbox += 1;
  for (const r of issues) if (!r.unreadable && r.open && r.product && r.state !== "inbox" && !r.projects.length) of(r.product.name).outside += 1;
  for (const r of reviews) {
    if (r.refused) continue;
    const c = of(productKey(r));
    c.reviews += 1;
    if (r.state === "open") c.open += 1;
  }
  return by;
}
const countsOf = (name) => got.tally.get(name) || { inbox: 0, outside: 0, open: 0, reviews: 0 };

function draw() {
  if (one) drawOne();
  else drawList();
}

// Gives false, which an onOk passes on to keep its dialog open.
function warn(el, html) {
  if (!el) return false;
  el.hidden = !html;
  el.innerHTML = html || "";
  return false;
}

// An origin of another scheme than the web's, as javascript:, would run in the page if it were a link.
function originLink(origin, shown, title) {
  if (!/^https?:\/\//i.test(origin)) return `<code data-cd="origin" title="${esc(title)}">${shown}</code>`;
  return `<a data-cd="origin" href="${esc(origin)}" target="_blank" rel="noopener" title="${esc(title)}">${shown}</a>`;
}

// Two origins name one repository when their hosts and their paths agree without regard to case, whatever the
// scheme, a user name, a port, the slashes at either end of the path or a closing .git, as issues.origin_key on the
// server compares them; an origin with no host, as a path, by what it says less closing slashes and .git, since the
// page cannot resolve a path as the server does.
function originKey(origin) {
  const s = String(origin || "").trim();
  const colon = s.indexOf(":");
  const web = /^[a-z][a-z0-9+.-]*:\/\/(?:[^/?#]*@)?([^/?#]*)([^?#]*)(?:[?#].*)?$/is.exec(s);
  const scp = colon > 0 && !s.slice(0, colon).includes("/") ? /^(?:[^@/:]*@)?([^@/:]+):(.*)$/s.exec(s) : null;
  const found = web || scp;
  if (!found || !found[1]) return s.replace(/\/+$/, "").replace(/\.git$/, "") || null;
  const host = found[1].replace(/:\d*$/, "");
  const path = found[2].replace(/^\/+|\/+$/g, "").replace(/\.git$/, "");
  return host && path ? `${host}/${path}`.toLowerCase() : null;
}

function sameOrigin(origin, except) {
  const key = originKey(origin);
  const other = key && got.products.find((p) => p.name !== except && !p.unreadable && originKey(p.origin) === key);
  return other ? `Another product has this origin already: ${esc(other.title)}, <code>${esc(other.name)}</code>.` : null;
}

function drawList() {
  const all = got.products;
  root.innerHTML = `<div class="ck-wrap"><div class="ck-head"><h1 data-cd="page-title">Products</h1>${help(ABOUT, "About products")}<span class="muted" data-cd="page-count">${plural(all.length, "product")}</span><span class="grow"></span><button type="button" class="btn primary" data-do="add-product" data-cd="add-product">${IC.plus}Add a product</button></div><section class="products-list">${all.map(card).join("") || empty("No product yet.")}</section></div>`;
  const fresh = made && root.querySelector(`[data-cd=product-card][data-name="${CSS.escape(made)}"]`);
  if (fresh) {
    fresh.classList.add("fresh");
    fresh.scrollIntoView({ block: "nearest" });
    made = null;
  }
}

function stat(id, n, words, to, title) {
  return `<a class="products-stat${id === "inbox" ? " inbox" : ""}${n ? "" : " zero"}" href="${esc(to)}" data-cd="stat" data-stat="${id}" data-n="${n}" title="${esc(title)}"><b>${n}</b><span>${esc(words)}</span></a>`;
}

function card(p) {
  const c = countsOf(p.name);
  const parts = [];
  if (p.unreadable) {
    for (const t of got.troubles.filter((t) => t.path === p.path)) parts.push(`<span class="ck-mark bad">${IC.alert}${esc(t.words)}</span>`);
  } else {
    const web = /^https?:\/\//i;
    parts.push(p.origin ? originLink(p.origin, `${IC.branch}${esc(p.origin.replace(web, ""))}${web.test(p.origin) ? IC.ext : ""}`, "The origin: the one repository that holds the product's code") : '<span class="products-norepo" data-cd="no-origin" title="This product has no origin: its code has no repository yet, or none that others can reach">No repository yet</span>');
    parts.push(p.labels.length ? `<span data-cd="offers">offers ${plural(p.labels.length, "label")}</span>` : '<span class="muted" data-cd="offers">offers no labels</span>');
  }
  const open = p.projects.open;
  const stats = [
    stat("inbox", c.inbox, "in the inbox", href("inbox", null, { product: p.name }), "Issues of this product that nobody has triaged yet"),
    stat("projects", open, open === 1 ? "open project" : "open projects", href("project", null, { product: p.name }), `${p.projects.closed} closed`),
    stat("issues", c.outside, "in no project", href("issue", null, { product: p.name, project: "none" }), `Open issues that no project includes and that are not in the inbox, of ${plural(p.issues.open, "open issue")} in all`),
    stat("reviews", c.open, c.open === 1 ? "open review" : "open reviews", href("review", null, { product: p.name }), `${c.open} open of ${plural(c.reviews, "review")} of this product`),
  ];
  return `<div class="products-card" data-cd="product-card" data-name="${esc(p.name)}" data-keep="product:${esc(p.name)}"><span class="products-ic">${IC.product}</span><div class="products-top"><a class="products-t" href="${esc(href("product", p.name))}" data-cd="row-title">${esc(p.title)}</a>${num(p.name)}</div><div class="products-o">${parts.join("")}</div><div class="products-stats">${stats.join("")}</div></div>`;
}

function addProduct() {
  dialog({
    id: "add-product",
    title: "Add a product",
    ok: "Add the product",
    hint: "Writes one file in products/",
    body: `<label class="ck-field"><span>Title</span><input class="ck-input" data-cd="field" data-field="title" placeholder="What the product is called" autocomplete="off"></label><p class="ck-hint products-name" data-cd="name-hint"></p><label class="ck-field products-gap"><span>Origin <span class="muted">optional</span></span><input class="ck-input" data-cd="field" data-field="origin" placeholder="${ORIGIN_FORM}" autocomplete="off" spellcheck="false"></label><p class="ck-hint">The one git repository that holds the product's code. Leave it empty for a product whose code has no repository yet: its projects and issues can be written all the same.</p><p class="ck-hint warn" data-f="same" hidden></p><p class="ck-hint warn products-error" data-cd="ck-error" hidden></p>`,
    onOpen(box) {
      const origin = box.querySelector("[data-field=origin]");
      nameHint(box, got.products, { tail: "The name never changes; the title can.", empty: "Its name is made from the title when it is added, and never changes after." });
      const same = () => warn(box.querySelector("[data-f=same]"), sameOrigin(origin.value, null));
      origin.addEventListener("input", same);
      same();
    },
    async onOk(box) {
      const title = box.querySelector("[data-field=title]").value.trim();
      const origin = box.querySelector("[data-field=origin]").value.trim();
      if (!title) return formError(box, "A product needs a title.");
      try {
        const answer = await create("product", origin ? { title, origin } : { title });
        made = answer.name;
        wrote("product", answer.name, `a new product${origin ? "" : " with no repository yet"}`);
      } catch (err) {
        return formError(box, err.message);
      }
    },
  });
}

function drawOne() {
  const v = got.product;
  document.title = `${idOf(v.name)}: ${v.title}: CoDuck`;
  const line = v.unreadable ? [] : [originPart(v)];
  root.innerHTML = `<div class="ck-wrap">${problemBox(v)}${head("product", v, { line, quiet: [facts.name("product", v), facts.history(v)] })}<div class="products-body">${tiles(v)}${v.unreadable ? "" : textCard(v) + labelsCard(v)}</div></div>`;
  const body = root.querySelector("[data-cd=text-body]");
  if (body) body.replaceChildren(v.text && v.text.trim() ? renderText(v.text, v.path) : Object.assign(document.createElement("p"), { className: "muted", textContent: "The file has no text below its title." }));
  const input = root.querySelector("[data-cd=origin-input]");
  if (input) {
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        saveOrigin();
      } else if (e.key === "Escape") {
        e.stopPropagation();
        closeOrigin();
      }
    });
  }
}

function originPart(v) {
  if (editingOrigin) {
    const drop = v.origin ? '<button type="button" class="btn sm" data-do="origin-remove" data-cd="origin-remove">Remove the origin</button>' : "";
    return `<span class="ck-hpart products-horigin products-oform">${IC.ext}<input class="ck-input" data-cd="origin-input" data-do="origin-typed" data-keep="origin-input" aria-label="The origin" placeholder="${ORIGIN_FORM}" autocomplete="off" spellcheck="false" value="${esc(v.origin || "")}"><button type="button" class="btn sm primary" data-do="origin-save" data-cd="origin-save">Save</button><button type="button" class="btn sm" data-do="origin-cancel" data-cd="origin-cancel">Cancel</button>${drop}<span class="ck-hint warn products-same" data-f="same" hidden></span></span>`;
  }
  const shown = v.origin
    ? `${originLink(v.origin, esc(v.origin), "The one repository that holds the product's code")}${help("The origin: the one repository that holds the product's code.", "About the origin")}`
    : `<span class="products-norepo" data-cd="no-origin">No repository yet</span>${help("The product has no origin: its code has no repository yet, or none that others can reach. Nothing else follows from that.", "About the origin")}`;
  const edit = `<button type="button" class="btn xs" data-do="origin-edit" data-cd="origin-edit" title="${v.origin ? "Change the origin, or remove it" : "Give the product the repository that holds its code"}">${v.origin ? "Change" : "Set the origin"}</button>`;
  return `<span class="ck-hpart products-horigin">${IC.ext}${shown}${edit}</span>`;
}

function tiles(v) {
  const c = countsOf(v.name);
  const to = (id) => href(LIST_OF[id], null, id === "issues" ? { product: v.name, project: "none" } : { product: v.name });
  const tile = (id, icon, label, n, words) => `<a class="products-view${id === "inbox" && n ? " inbox" : ""}" href="${esc(to(id))}" data-cd="view-tile" data-view="${id}" data-n="${n}"><span class="products-view-l">${icon}${esc(label)}</span><span class="products-view-n">${n}</span><span class="products-view-h">${esc(words)}</span></a>`;
  const shown = [
    tile("inbox", IC.inbox, "Inbox", c.inbox, c.inbox === 1 ? "issue that nobody has triaged yet" : "issues that nobody has triaged yet"),
    tile("projects", IC.project, "Projects", v.projects.open, `open, and ${v.projects.closed} closed`),
    tile("issues", IC.issue, "Issues", c.outside, "open, in no project and not in the inbox"),
    tile("reviews", IC.review, "Reviews", c.open, `open, of ${c.reviews}`),
  ];
  const total = `${plural(v.issues.open, "open issue")} of ${v.issues.open + v.issues.closed} in all${help("An open issue is in the inbox, on the board of a project, or on the Issues page when no project includes it.", "About the count")}`;
  return `<div class="products-views">${shown.join("")}</div><p class="ck-hquiet products-total">${total}</p>`;
}

function textCard(v) {
  const edit = `<button type="button" class="btn xs" data-do="text-edit" data-cd="text-edit">${IC.pencil}${v.text && v.text.trim() ? "Edit" : "Write a text"}</button>`;
  return `<section class="ck-card products-text" data-cd="text"><div class="ck-card-head">${IC.file}<code class="products-path">${esc(v.path)}</code>${help("What the product is: the text below the title of its file.", "About the text")}<span class="grow"></span>${zoomButton("product", `data-do="zoom"`, "btn xs")}${edit}</div><div class="ck-card-body" data-cd="text-body"></div></section>`;
}

function labelsCard(v) {
  const use = new Map(v.labelsInUse.map((u) => [u.label, u.issues + u.projects]));
  const stray = v.labelsInUse.filter((u) => !u.offered);
  const offered = v.labels.length ? v.labels.map((l) => chip.label(l, { count: use.get(l) || 0, remove: { kind: "product", name: v.name } })).join("") : '<span class="muted-sm">It offers no labels yet.</span>';
  const offerOne = (l) => `<button type="button" class="link muted-sm" data-do="offer-one" data-cd="offer-one" data-label="${esc(l)}" title="Offer ${esc(l)} for this product">offer</button>`;
  const strays = stray.length ? stray.map((u) => `<span class="products-stray">${chip.label(u.label, { offered: v.labels, count: u.issues + u.projects })}${offerOne(u.label)}</span>`).join("") : '<span class="muted-sm">Every label in use is one it offers.</span>';
  const offeredHead = `<div class="ck-card-head">${IC.tag}Labels it offers<span class="muted">${v.labels.length}</span>${help("The page offers these for the product's issues and projects; each count says how many of them carry it. Any of them can carry another label too, and a label belongs to no product.", "About the labels it offers")}<span class="grow"></span><button type="button" class="btn xs" data-do="offer-label" data-cd="offer-label">${IC.plus}Offer label</button></div>`;
  const strayHead = `<h3 class="products-labels-h">In use, not offered <span class="muted">${stray.length}</span>${help("Labels on this product's issues and projects that it does not offer. A label written with a slip stands out here.", "About the labels not offered")}</h3>`;
  return `<section class="ck-card products-labels"><div data-cd="offered">${offeredHead}<div class="ck-card-body products-offered"><div class="ck-chips">${offered}</div></div></div><div class="ck-card-body products-strays" data-cd="stray-labels">${strayHead}<div class="ck-chips">${strays}</div></div></section>`;
}

const said = (what) => wrote("product", one, what);

// The editor stands in the place of the text; a redraw opens it again with what was typed.
function editTextOf(v) {
  const body = root.querySelector("[data-cd=text-body]");
  if (!body) return;
  editText(body, {
    text: v.text || "",
    path: v.path,
    save: (to, over) => text("product", v.name, to, over),
    saved: () => said("the text below the title changes"),
  });
}

function closeOrigin() {
  editingOrigin = false;
  redraw();
  const edit = root.querySelector("[data-cd=origin-edit]");
  if (edit) edit.focus();
}

// Enter and Save both save, and the form stays until the redraw after the write, so one write goes at a time.
async function writeOrigin(to) {
  if (writingOrigin) return;
  writingOrigin = true;
  try {
    await set("product", one, "origin", to);
    editingOrigin = false;
    said(to == null ? "origin removed: the product has no repository" : `origin becomes ${esc(to)}`);
  } catch (err) {
    failed(err);
  } finally {
    writingOrigin = false;
  }
}

function saveOrigin() {
  const to = root.querySelector("[data-cd=origin-input]").value.trim();
  if (to === (got.product.origin || "")) return closeOrigin();
  return writeOrigin(to || null);
}

const offer = (label) => add("product", one, "labels", [label]).then(() => said(`labels gains ${esc(label)}, which the product now offers`), failed);

function openOrigin() {
  editingOrigin = true;
  redraw();
  const input = root.querySelector("[data-cd=origin-input]");
  input.focus();
  input.select();
}

// The controls are given their actions at mount, since one given while the module loads would act on every page.
function takeOver() {
  const click = (fn) => (el, e) => e.type === "click" && fn(el, e);
  on("add-product", click(addProduct));
  on("origin-edit", click(openOrigin));
  on("origin-save", click(saveOrigin));
  on("origin-cancel", click(closeOrigin));
  on("origin-remove", click(() => writeOrigin(null)));
  on("origin-typed", (el, e) => e.type === "input" && warn(root.querySelector("[data-f=same]"), sameOrigin(el.value, one)));
  on("text-edit", click(() => editTextOf(got.product)));
  on("offer-label", click((el) => closesOwn(el, "label") || pick.label(el, { exclude: got.product.labels, caption: `A label for ${esc(got.product.title)} to offer`, onPick: offer })));
  on("offer-one", click((el) => offer(el.dataset.label)));
  on("label-remove", click((el) => remove("product", one, "labels", [el.dataset.label]).then(() => said(`labels loses ${esc(el.dataset.label)}, which the product no longer offers; things that carry it keep it`), failed)));
}
