import { runLine, readOutput, writeOutput, outputLabel, outputParts, readBox, compareOutputs, differentCells, diffLines, countParts, runs, readRunBlocks, putOutputs, printable, imports, runBlockAt, codeBlockAt, codeBlocks, fenceLeftOpen, movedBy, readWritten, runBlockText, keepRunChoices, keyOf, outputsHtml, keepRunState, blockOutputsHtml, runBlockHtml, plainNote } from "./blocks.js";

export { escapeHtml, splitLines, codeFenceHtml, bare, mdPlain, CoDuck };

const ENTITY = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ENTITY[c]);
}

function splitLines(text) {
  if (text == null) return [];
  const lines = text.split("\n");
  if (lines.length && lines[lines.length - 1] === "") lines.pop();
  return lines;
}

function highlightWhole(text, language) {
  if (language && language !== "plaintext" && window.hljs.getLanguage(language)) {
    return window.hljs.highlight(text, { language, ignoreIllegals: true }).value;
  }
  return escapeHtml(text);
}

// Highlighting runs on the whole text so multi line strings and comments keep their colors;
// the spans are then closed and reopened at every line break.
function highlightLines(text, language) {
  if (text == null) return [];
  const html = highlightWhole(text, language);
  const out = [];
  const open = [];
  let cur = "";
  const re = /(<span[^>]*>)|(<\/span>)|(\n)|([^<\n]+)/g;
  let m;
  while ((m = re.exec(html)) !== null) {
    if (m[1]) {
      open.push(m[1]);
      cur += m[1];
    } else if (m[2]) {
      open.pop();
      cur += m[2];
    } else if (m[3]) {
      out.push(cur + "</span>".repeat(open.length));
      cur = open.join("");
    } else {
      cur += m[4];
    }
  }
  if (!text.endsWith("\n")) out.push(cur + "</span>".repeat(open.length));
  return out;
}

function hunkRows(hunk, index) {
  return hunk.lines.map((l) => ({
    type: l.type === "+" ? "add" : l.type === "-" ? "del" : "ctx",
    oldNo: l.oldNo == null ? null : l.oldNo,
    newNo: l.newNo == null ? null : l.newNo,
    text: l.text,
    hunk: index,
  }));
}

function numberChanges(rows) {
  let change = -1;
  let inRun = false;
  for (const r of rows) {
    const changed = r.type === "add" || r.type === "del";
    if (changed && !inRun) change += 1;
    inRun = changed;
    r.change = changed ? change : null;
  }
  return change + 1;
}

// mode "hunks": hunk header rows plus the hunks; mode "full": every line of the file. A change can have more rows
// than a call takes arguments, so rows are appended one at a time.
function fileRows(file, mode) {
  const rows = [];
  if (mode === "hunks") {
    file.hunks.forEach((h, i) => {
      rows.push({ type: "hunk", header: h.header, oldStart: h.oldStart, newStart: h.newStart, hunk: i, oldNo: null, newNo: null, text: "" });
      for (const r of hunkRows(h, i)) rows.push(r);
    });
    numberChanges(rows);
    return rows;
  }
  const newLines = splitLines(file.newText);
  let o = 1;
  let n = 1;
  file.hunks.forEach((h, i) => {
    const stop = h.newLines === 0 ? h.newStart + 1 : h.newStart;
    while (n < stop && n <= newLines.length) {
      rows.push({ type: "ctx", oldNo: o, newNo: n, text: newLines[n - 1], hunk: null });
      o += 1;
      n += 1;
    }
    for (const r of hunkRows(h, i)) {
      rows.push(r);
      if (r.oldNo != null) o = r.oldNo + 1;
      if (r.newNo != null) n = r.newNo + 1;
    }
  });
  while (n <= newLines.length) {
    rows.push({ type: "ctx", oldNo: o, newNo: n, text: newLines[n - 1], hunk: null });
    o += 1;
    n += 1;
  }
  numberChanges(rows);
  return rows;
}

function sideBySide(rows) {
  const out = [];
  let i = 0;
  while (i < rows.length) {
    const r = rows[i];
    if (r.type === "add" || r.type === "del") {
      const dels = [];
      const adds = [];
      while (i < rows.length && rows[i].type === "del") dels.push(rows[i++]);
      while (i < rows.length && rows[i].type === "add") adds.push(rows[i++]);
      const k = Math.max(dels.length, adds.length);
      for (let j = 0; j < k; j += 1) {
        out.push({ type: "change", left: dels[j] || null, right: adds[j] || null, change: (dels[0] || adds[0]).change });
      }
    } else {
      out.push({ type: r.type, left: r, right: r, change: null, header: r.header });
      i += 1;
    }
  }
  return out;
}

const prepared = new WeakMap();
function prepareFile(file) {
  let p = prepared.get(file);
  if (!p) {
    const newHtml = highlightLines(file.newText, file.language);
    p = { oldHtml: file.oldText === file.newText ? newHtml : highlightLines(file.oldText, file.language), newHtml };
    prepared.set(file, p);
  }
  return p;
}
function rowHtml(file, row, side) {
  const p = prepareFile(file);
  const useOld = side === "old" || (side == null && row.type === "del");
  if (useOld) return row.oldNo == null ? "" : p.oldHtml[row.oldNo - 1] || "";
  return row.newNo == null ? "" : p.newHtml[row.newNo - 1] || "";
}

function codeFenceHtml(content, lang) {
  if (lang && window.hljs.getLanguage(lang)) {
    return window.hljs.highlight(content, { language: lang, ignoreIllegals: true }).value;
  }
  return escapeHtml(content);
}

// href gives a review's file its address; things gives a file of the state repository the address of its page, or
// null for a path that is no product, project or issue, and serves the texts rendered with env.things.
let fileHref = () => "";
let thingHref = () => null;
function linkFiles(href, things) {
  fileHref = href;
  if (things) thingHref = things;
}

const SCHEME = /^(?:[a-z][a-z\d+.-]*:|\/\/)/i;
// The forges whose addresses CoDuck reads and makes, the entries of links.FORGES in the server, as
// tests/test_forges_more.py checks: a host and four templates, each variable in braces one whole path segment, the
// variables of the file template but {rest} naming the repository, and {rest}, the ref and the path, ending it.
const FORGES = [
  {
    host: "github.com",
    file: "https://github.com/{owner}/{repo}/blob/{rest}",
    issue: "https://github.com/{owner}/{repo}/issues/{number}",
    pull: "https://github.com/{owner}/{repo}/pull/{number}",
    remote: "github.com/{owner}/{repo}",
  },
];
// A repository named without a host, as OWNER/REPO#N, is on the first forge, as links.default_forge says too.
const defaultForge = () => FORGES[0];
const VARIABLES = /\{([a-z]+)\}/g;
const VARIABLE = /^\{([a-z]+)\}$/;
const repoNames = (forge) => [...forge.file.matchAll(VARIABLES)].map((v) => v[1]).filter((v) => v !== "rest");
// The address of a template of the forge, file, issue, pull or remote, for the repository OWNER/REPO, with each
// value written in place as it is.
function forgeAddress(forge, kind, owner, repo, values = {}) {
  const [first, second] = repoNames(forge);
  const all = { ...values, [first]: owner, [second]: repo };
  return forge[kind].replace(VARIABLES, (_, v) => all[v]);
}

// Rule 155, as links.github_file reads it in the server, by the same table of forges. The address is read as
// Python's urlsplit reads it, which drops white space and control characters before it and every tab and line end
// in it: https and the host of a forge in any case, with no user, password or port; the path split at its slashes
// before each segment is decoded, as unquote decodes, so that %2F stays inside its segment, each literal segment of
// the forge's file template as written and two segments at least for {rest}; and no segment that is empty, a dot or
// two dots, or holds a control character once decoded. raw holds the segments as the address writes them.
const ADDRESS = /^([a-z][a-z\d+.-]*):\/\/([^/?#]*)([^?#]*)/i;
const CONTROL = /[\x00-\x1f\x7f]/;
function githubFile(href) {
  const m = ADDRESS.exec((href || "").replace(/^[\x00-\x20]+/, "").replace(/[\t\r\n]/g, ""));
  const forges = m ? FORGES.filter((forge) => m[2].toLowerCase() === forge.host) : [];
  if (!forges.length || m[1].toLowerCase() !== "https") return null;
  const raw = m[3].split("/").slice(1);
  if (!raw.every(Boolean)) return null;
  const parts = raw.map(unquote);
  if (parts.some((x) => x === "" || x === "." || x === ".." || CONTROL.test(x))) return null;
  for (const forge of forges) {
    const fixed = forge.file.split("://")[1].split("/").slice(1, -1);
    if (raw.length < fixed.length + 2 || fixed.some((s, i) => !VARIABLE.test(s) && s !== raw[i])) continue;
    const values = Object.fromEntries(fixed.flatMap((s, i) => (VARIABLE.test(s) ? [[VARIABLE.exec(s)[1], parts[i]]] : [])));
    const [owner, repo] = repoNames(forge).map((name) => values[name]);
    return { owner, repo, segments: parts.slice(fixed.length), raw, forge };
  }
  return null;
}

// Rule 275, as the server reads the address of a download (assets.served): a path from the root of exactly four
// segments, assets, one of the four folders, the thing's name and the file, or, for a review named by its branch,
// assets, branches, the path of its ref after refs/coduck/branches/ and the file (rule 347); each decoded as unquote
// decodes and none empty, a dot or two dots, or holding a slash or a control character once decoded; the server
// reads no query and no fragment. from is the file of a thing whose text or comments hold the address, from whose
// folder a relative path resolves, rule 276; null in every other text, where a relative path names no file attached.
const ASSET_FOLDERS = ["products", "projects", "issues", "reviews"];
// Rule 277, as assets.IMAGES in the server.
const IMAGE_SUFFIXES = ["png", "jpg", "jpeg", "gif", "webp"];
function assetOf(href, from) {
  const path = (href || "").split(/[?#]/)[0];
  if (path.startsWith("/")) return path.startsWith("//") ? null : assetAt(path.slice(1).split("/"));
  if (!from || SCHEME.test(path)) return null;
  const parts = from.split("/").slice(0, -1);
  for (const part of path.split("/")) {
    if (part === "..") {
      if (!parts.length) return null;
      parts.pop();
    } else if (part !== ".") parts.push(part);
  }
  return assetAt(parts);
}
function assetAt(raw) {
  if (raw.length < 4) return null;
  const parts = raw.map(unquote);
  const [top, folder, ...rest] = parts;
  if (top !== "assets" || parts.some((x) => x === "" || x === "." || x === ".." || x.includes("/") || CONTROL.test(x))) return null;
  const file = rest.pop();
  const name = folder === "branches" ? branchNamed(rest) : ASSET_FOLDERS.includes(folder) && rest.length === 1 ? rest[0] : null;
  if (name == null) return null;
  const dot = file.lastIndexOf(".");
  return { folder, name, file, address: `/assets/${parts.slice(1).map(encodeURIComponent).join("/")}`, image: dot > 0 && IMAGE_SUFFIXES.includes(file.slice(dot + 1).toLowerCase()) };
}

// Rules 340 to 342, as names.name_of reads a ref: the name of the review whose ref is refs/coduck/branches/ and
// these segments, its product, its branch's components with each @ written @@, and @ with its round; null where no
// name has that ref.
const PRODUCT_NAME = /^[a-z]*(?:0|[1-9][0-9]*)(?:-[a-z0-9]+)*$/;
const ROUND = /^[1-9][0-9]*$/;
function branchNamed(segments) {
  if (segments.length < 3) return null;
  const product = segments[0];
  const round = segments[segments.length - 1];
  const kept = segments.slice(1, -1);
  if (!PRODUCT_NAME.test(product) || !round.startsWith("@") || !ROUND.test(round.slice(1))) return null;
  const components = kept.map((c) => c.replace(/@@/g, "@"));
  if (components.some((c, i) => c.replace(/@/g, "@@") !== kept[i])) return null;
  const branch = components.join("/");
  if (!isBranch(branch)) return null;
  return round === "@1" ? `${product}:${branch}` : `${product}:${branch}:${round.slice(1)}`;
}

// Rule 341, as names.is_branch holds git's rules for a branch name.
const NOT_IN_BRANCH = /[\x00-\x1f\x7f ~^:?*[\\]/;
function isBranch(text) {
  if (text === "" || text === "HEAD" || text.startsWith("-") || text.endsWith("/") || text.endsWith(".")) return false;
  if (text.includes("..") || text.includes("@{") || NOT_IN_BRANCH.test(text)) return false;
  return text.split("/").every((part) => part !== "" && !part.startsWith(".") && !part.endsWith(".lock"));
}
const assetIn = (env, href) => (env.assets ? assetOf(href, env.things ? env.doc : null) : null);

// Each run of escapes is read as UTF-8, a byte that is no part of a character as U+FFFD, as unquote does.
// The byte order mark stays in what is decoded, as the server keeps it.
const UTF8 = new TextDecoder("utf-8", { ignoreBOM: true });
const unquote = (s) => s.replace(/(?:%[0-9a-f]{2})+/gi, (run) => UTF8.decode(Uint8Array.from(run.match(/%../g), (x) => parseInt(x.slice(1), 16))));
const REFERENCE = /(?<![\w/.#-])([a-z\d][a-z\d-]*\/[\w.-]+)#(\d+)(?![\w-])/gi;
const LOCAL = ["localhost", "127.0.0.1"];

function decoded(text) {
  try {
    return decodeURIComponent(text);
  } catch {
    return text;
  }
}

// The id a name starts with, as 447 of 447-cast-1e15-as-decimal or coduck4 of coduck4-fix-the-split; a name that
// follows no rule is its own id. A review named by its branch is known by what follows its product, the branch and
// any round, rule 478, the short form the command takes.
const LEADING_ID = /^([a-z]*(?:0|[1-9][0-9]*))(?=-|$)/;
function idOf(name) {
  const colon = (name || "").indexOf(":");
  if (colon >= 0) return name.slice(colon + 1);
  const found = LEADING_ID.exec(name || "");
  return found ? found[1] : name;
}

// The review, the thread and the comment that an address of this server names, rule 58, or null. The server
// answers under both of its names and decodes each part of a path, so the page reads an address the same way.
function threadAddress(href) {
  let url;
  try {
    url = new URL(href, location.href);
  } catch {
    return null;
  }
  const here = url.origin === location.origin || (url.protocol === location.protocol && url.port === location.port && LOCAL.includes(url.hostname) && LOCAL.includes(location.hostname));
  const [top, name, word, thread, ...rest] = url.pathname.split("/").slice(1).map(decoded);
  const named = top === "reviews" && name && word === "thread" && thread && rest.length <= 1 && rest.every((k) => /^\d{1,6}$/.test(k));
  return here && named ? { name, thread, message: rest.length ? Number(rest[0]) : null } : null;
}

const threadName = (to) => `review ${idOf(to.name)} thread ${to.thread}${to.message == null ? "" : `, comment ${to.message}`}`;

// Rule 499: the kind and the name of the page of a product, a project or an issue that a root relative address names,
// its name one segment, decoded, with nothing after it but an anchor, or null. A name with .md is the path of the
// thing's file, which a text of a thing links by its path. The address of a thread of an issue or a project, and of
// one comment in it, names the page with the thread and the comment's number, as the server serves it.
const PAGE_KINDS = { products: "product", projects: "project", issues: "issue" };
function thingPage(href) {
  const m = /^\/(products|projects|issues)\/([^/?#]+)(?:#.*)?$/s.exec(href || "");
  const name = m && decoded(m[2]);
  return name && !name.endsWith(".md") ? { kind: PAGE_KINDS[m[1]], name } : null;
}

// The thread of an issue or a project, and the comment in it, that the path of an address names, as the router reads
// it: each segment decoded after the split, with no more segments after the comment's number; a query, as the
// project's ?tab=brief, and an anchor do not count.
function thingThread(path) {
  const [top, name, word, thread, number, ...rest] = path.split("/").slice(1).map(decoded);
  if ((top !== "issues" && top !== "projects") || !name || word !== "thread" || !thread || rest.length) return null;
  if (number !== undefined && !/^\d{1,6}$/.test(number)) return null;
  return { kind: PAGE_KINDS[top], name, thread, message: number === undefined ? null : Number(number) };
}

// The page of a thing that a root relative address names, or a thread of one that an address of this server names,
// root relative or in full.
function thingHere(href) {
  const full = SCHEME.test(href || "");
  if (!full && !(href || "").startsWith("/")) return null;
  let url;
  try {
    url = new URL(href, location.href);
  } catch {
    return null;
  }
  const here = !full || url.origin === location.origin || (url.protocol === location.protocol && url.port === location.port && LOCAL.includes(url.hostname) && LOCAL.includes(location.hostname));
  if (!here) return null;
  return thingThread(url.pathname) || (full ? null : thingPage(href));
}

// The review the page shows, whose thread addresses move in place; any other opens in a tab of its own.
let shown = null;
function showReview(review) {
  shown = review;
}

// The path from the repo's root that a link names from the file doc, or null when it leaves the repo. In a text
// that is no file of the repo, as the description, and after a leading slash, a link starts at the root, as on GitHub.
function repoPath(doc, link) {
  const parts = link.startsWith("/") || !doc ? [] : doc.split("/").slice(0, -1);
  for (const part of link.split("/")) {
    if (part === "..") {
      if (!parts.length) return null;
      parts.pop();
    } else if (part && part !== ".") parts.push(part);
  }
  return parts.join("/");
}

const FENCE = "-".repeat(3);
const KEY = /^([A-Za-z][A-Za-z0-9-]*):(?: (.*))?$/s;
const ITEM = /^ {2}- ([^ \t].*)$/s;
// Only the space and the tab are space in a header, in the page and in the command alike.
const bare = (text) => text.replace(/^[ \t]+|[ \t]+$/g, "");

function unquoted(value) {
  const text = bare(value);
  const quote = text[0];
  return text.length >= 2 && (quote === '"' || quote === "'") && text[text.length - 1] === quote ? text.slice(1, -1) : text;
}

function whyUnreadable(line) {
  if (!bare(line)) return "an empty line inside the header";
  if (bare(line).startsWith("#")) return "a comment, which the header does not take";
  if (line[0] === " " || line[0] === "\t") return "an indented line that is no list item";
  return "not a field in the form key: value";
}

// The header of a file, as the command reads it in tasks.py: rule 24. A file has one when its first line is three
// hyphens and a later line is too; end is that later line, counted from 0. A field knows its line, counted from 1,
// and a problem is a line and a reason. A first line of three hyphens with no later one is an unclosed header, and
// one that ends in a carriage return opens a file with Windows line endings: neither is a header.
function parseHeader(text) {
  const lines = (text || "").split("\n");
  const none = { present: false, unclosed: false, crlf: lines[0] === FENCE + "\r", ok: false, end: -1, fields: [], problems: [] };
  if (lines[0] !== FENCE) return none;
  const end = lines.indexOf(FENCE, 1);
  if (end < 0) return Object.assign(none, { unclosed: true });
  const fields = [];
  const problems = [];
  const seen = new Set();
  let at = 1;
  while (at < end) {
    const m = KEY.exec(lines[at]);
    if (!m) {
      problems.push([at + 1, whyUnreadable(lines[at])]);
      at += 1;
      continue;
    }
    const key = m[1];
    const rest = bare(m[2] || "");
    if (seen.has(key)) problems.push([at + 1, `the field ${key} appears twice`]);
    seen.add(key);
    if (!rest) {
      const items = [];
      while (at + 1 + items.length < end && ITEM.test(lines[at + 1 + items.length])) items.push(unquoted(ITEM.exec(lines[at + 1 + items.length])[1]));
      fields.push({ key, line: at + 1, items });
      at += 1 + items.length;
    } else if (rest.startsWith("[")) {
      if (!rest.endsWith("]")) problems.push([at + 1, "a list that opens with [ and never closes"]);
      const inside = bare(rest.replace(/^\[/, "").replace(/\]$/, ""));
      fields.push({ key, line: at + 1, items: inside ? inside.split(",").map(unquoted) : [] });
      at += 1;
    } else {
      fields.push({ key, line: at + 1, value: unquoted(rest) });
      at += 1;
    }
  }
  return { present: true, unclosed: false, crlf: false, ok: !problems.length, end, fields, problems };
}

// A header is the first block of a file, and of nothing else: the description, comments and a part of a file below
// its header, as the text of an issue, have none. Lines that look like a header and cannot be read are the Markdown
// they always were, a rule and what follows it. A file with Windows line endings has no header, and one whose
// header's last line ends that way has an unclosed one.
function headerBlock(state, startLine, endLine, silent) {
  const env = state.env || {};
  if (startLine !== 0 || state.level !== 0 || !env.doc || env.comment || env.part) return false;
  // The header is read from the file's own text: Markdown has turned every line end into a line feed by now.
  const header = parseHeader(env.raw == null ? state.src : env.raw);
  if (!header.ok) return false;
  if (silent) return true;
  // Markdown also ends a line at a carriage return, so the header's lines are counted as Markdown counts them.
  const raw = env.raw == null ? state.src : env.raw;
  const end = raw.split("\n").slice(0, header.end + 1).join("\n").split(/\r\n?|\n/).length;
  const token = state.push("coduck_header", "", 0);
  token.block = true;
  token.map = [0, end];
  token.meta = { header };
  state.line = end;
  return true;
}

// GitHub forwards the issue address of a number to the pull request when the number is one.
const referenceUrl = (repo, n) => forgeAddress(defaultForge(), "issue", ...repo.split("/"), { number: n });
const referenced = (text) => escapeHtml(text).replace(REFERENCE, (ref, repo, n) => `<a href="${referenceUrl(repo, n)}" target="_blank" rel="noopener noreferrer">${ref}</a>`);

function headerHtml(token, where) {
  const header = token.meta.header;
  const value = (f) => (f.items ? f.items.map((item) => `<span class="cd-hv">${referenced(item)}</span>`).join("") || '<span class="cd-hnone">none</span>' : referenced(f.value));
  const rows = header.fields.map((f) => `<tr><th>${escapeHtml(f.key)}</th><td>${value(f)}</td></tr>`).join("");
  return `<table class="cd-header" data-cd="header"${where}><tbody>${rows}</tbody></table>\n`;
}

// A list item that starts with [ ] or [x] shows a checkbox, which cannot be ticked.
function boxes(state) {
  const tokens = state.tokens;
  for (let i = 2; i < tokens.length; i += 1) {
    if (tokens[i].type !== "inline" || tokens[i - 1].type !== "paragraph_open" || tokens[i - 2].type !== "list_item_open") continue;
    // The box is read from the item's source, since an escape or an entity that Markdown turned into a bracket was
    // written to be text.
    const first = tokens[i].children[0];
    const m = first && first.type === "text" && first.content.startsWith(tokens[i].content.slice(0, 4)) ? /^\[([ xX])\] /.exec(tokens[i].content) : null;
    if (!m) continue;
    first.content = first.content.slice(4);
    const box = new state.Token("html_inline", "", 0);
    const line = tokens[i].map ? tokens[i].map[0] + 1 : 0;
    box.content = `<input type="checkbox" class="cd-box" data-cd="checkbox" data-line="${line}"${m[1] === " " ? "" : " checked"} disabled>`;
    tokens[i].children.unshift(box);
    tokens[i - 2].attrJoin("class", "cd-boxed");
  }
}

const textToken = (state, content) => Object.assign(new state.Token("text", "", 0), { content });

function references(state) {
  for (const block of state.tokens) {
    if (block.type !== "inline") continue;
    let inLink = false;
    block.children = block.children.flatMap((t) => {
      if (t.type === "link_open" || t.type === "link_close") inLink = t.type === "link_open";
      if (t.type !== "text" || inLink) return [t];
      const out = [];
      let at = 0;
      for (const m of t.content.matchAll(REFERENCE)) {
        const open = new state.Token("link_open", "a", 1);
        open.attrs = [["href", referenceUrl(m[1], m[2])]];
        out.push(textToken(state, t.content.slice(at, m.index)), open, textToken(state, m[0]), new state.Token("link_close", "a", -1));
        at = m.index + m[0].length;
      }
      return out.length ? [...out, textToken(state, t.content.slice(at))] : [t];
    });
  }
}

function links(state) {
  const doc = state.env && state.env.doc;
  for (const block of state.tokens) {
    let open = null;
    const kids = block.type === "inline" ? block.children : [];
    for (const [i, t] of kids.entries()) {
      if (t.type === "link_close") t.tag = open.tag;
      if (t.type !== "link_open") continue;
      open = t;
      const href = t.attrGet("href");
      // A link written out is one as GitHub takes it: an address with its scheme, one that starts with www., or an
      // email address. A bare name with a dot, as MORNING.md, notes.py or notes.py:42, whose ending is also a country's
      // domain, stays text: markdown-it's linkify would send it to http://MORNING.md. So does a bare domain.
      const written = kids[i + 1] && kids[i + 1].type === "text" ? kids[i + 1].content : "";
      if (t.markup === "linkify" && !/^mailto:/i.test(href) && !/^(?:[a-z][a-z\d+.-]*:\/\/|www\.)/i.test(written)) {
        t.tag = "span";
        t.attrs = null;
        continue;
      }
      const asset = assetIn(state.env, href);
      if (asset) {
        t.attrSet("href", asset.address);
        t.attrSet("download", "");
        t.attrSet("data-cd", "asset-file");
        continue;
      }
      const to = (SCHEME.test(href) || href.startsWith("/")) && threadAddress(href);
      if (to) {
        const text = kids[i + 1];
        if ((t.markup === "linkify" || t.markup === "autolink") && text && text.type === "text") text.content = threadName(to);
        // Only the review's own tabs move in place: a preview or a dialog opens a thread in a new tab, so that what
        // it holds stays.
        if (!state.env.newTab && shown && shown.name === to.name) {
          t.attrSet("data-thread-link", "");
          continue;
        }
      }
      const page = thingHere(href);
      if (!to && page && page.thread) {
        const text = kids[i + 1];
        if ((t.markup === "linkify" || t.markup === "autolink") && text && text.type === "text") text.content = `${page.kind} ${idOf(page.name)} thread ${page.thread}${page.message == null ? "" : `, comment ${page.message}`}`;
      }
      if (to || (SCHEME.test(href) && !(page && page.thread))) {
        t.attrSet("target", "_blank");
        t.attrSet("rel", "noopener noreferrer");
        if (!to && githubFile(href)) t.attrSet("data-cd", "gh-link");
        continue;
      }
      if (page) {
        t.attrSet("data-cd", "thing-link");
        t.attrSet("data-kind", page.kind);
        t.attrSet("data-name", page.name);
        if (page.thread) {
          // A thread of a thing is linked by its address on this server, however the text wrote it.
          const url = new URL(href, location.href);
          t.attrSet("href", url.pathname + url.hash);
          t.attrSet("data-thread", page.thread);
          if (page.message != null) t.attrSet("data-message", String(page.message));
        }
        // A review keeps what is not sent in its memory alone, so a thing's page opens in a tab of its own from there.
        if (!state.env.things) {
          t.attrSet("target", "_blank");
          t.attrSet("rel", "noopener noreferrer");
        }
        continue;
      }
      const [target, anchor] = href.split(/#(.*)/s);
      const link = target.split("?")[0];
      if (state.env.hosted) {
        hostedLink(t, doc, link, anchor, state.env.hosted);
        continue;
      }
      if (!link) {
        if (state.env.things) t.attrSet("href", anchor ? `#user-content-${anchor}` : "#");
        else t.attrSet("href", doc && !state.env.comment ? fileHref(doc, anchor, state.env.review) : `#${anchor || ""}`);
        t.attrSet("data-anchor", decoded(anchor || ""));
        continue;
      }
      if (anchor != null) t.attrSet("data-anchor", decoded(anchor));
      const path = repoPath(doc, decoded(link));
      if (state.env.things) {
        const page = path == null ? null : thingHref(path, anchor);
        if (page) t.attrSet("href", page);
        else {
          t.tag = "span";
          t.attrs = [["class", "cd-nolink"], ["data-note", "not in the state repository"]];
        }
        continue;
      }
      if (path == null) {
        t.tag = "span";
        t.attrs = [["class", "cd-nolink"], ["data-note", "outside the repo"]];
      } else {
        t.attrSet("href", fileHref(path, anchor, state.env.review));
        t.attrSet("data-path", path);
      }
    }
    if (block.type === "inline" && state.env.assets) block.children = assetImages(state, block.children);
  }
}

// Rule 277: an image of a file attached whose suffix is one of IMAGE_SUFFIXES fits the text and opens whole in a new
// tab, by a link of its own where it stands in none; any other is a link that downloads the file, its text the alt
// text, and the alt text alone inside a link, which holds no second one.
function assetImages(state, kids) {
  let inLink = false;
  const link = (attrs, inner) => [Object.assign(new state.Token("link_open", "a", 1), { attrs }), ...inner, new state.Token("link_close", "a", -1)];
  return kids.flatMap((t) => {
    if (t.type === "link_open") inLink = t.tag === "a";
    if (t.type === "link_close") inLink = false;
    const asset = t.type === "image" && assetIn(state.env, t.attrGet("src"));
    if (!asset) return [t];
    if (!asset.image) {
      const alt = textToken(state, state.md.renderer.renderInlineAsText(t.children || [], state.md.options, state.env));
      return inLink ? [alt] : link([["href", asset.address], ["download", ""], ["data-cd", "asset-file"]], [alt]);
    }
    t.attrSet("src", asset.address);
    t.attrJoin("class", "cd-asset");
    return inLink ? [t] : link([["href", asset.address], ["target", "_blank"], ["rel", "noopener noreferrer"], ["data-cd", "asset-image"]], [t]);
  });
}

// Rule 162, in the view of a file of a forge whose folder is hosted, as https://github.com/OWNER/REPO/blob/REF: a
// relative link is the address of its target at that ref, an anchor alone a heading of the file, and a link that
// leaves the repo no link.
function hostedLink(t, doc, link, anchor, hosted) {
  if (!link) {
    t.attrSet("href", anchor ? `#user-content-${anchor}` : "#");
    return;
  }
  const path = repoPath(doc, decoded(link));
  if (path == null) {
    t.tag = "span";
    t.attrs = [["class", "cd-nolink"], ["data-note", "outside the repo"]];
    return;
  }
  t.attrSet("href", `${hosted}/${path.split("/").map(encodeURIComponent).join("/")}${anchor == null ? "" : `#${anchor}`}`);
  t.attrSet("data-cd", "gh-link");
  t.attrSet("target", "_blank");
  t.attrSet("rel", "noopener noreferrer");
}

// GitHub's heading ids: the text in lowercase with only letters (Ⅳ too), digits, underscores, hyphens and spaces kept, each
// space a hyphen, and a repeated id followed by -1, -2 and so on, counted over all renderings that share an env;
// with GitHub's prefix, which keeps them apart from the page's own ids.
function headingIds(state) {
  if (!state.env.headings) state.env.headings = new Map();
  const seen = state.env.headings;
  state.tokens.forEach((t, i) => {
    if (t.type !== "heading_open") return;
    const text = state.tokens[i + 1].children.filter((c) => c.type === "text" || c.type === "code_inline").map((c) => c.content).join("");
    const base = text.toLowerCase().replace(/[^\p{L}\p{M}\p{Nd}\p{Nl}\p{Pc} -]/gu, "").replace(/ /g, "-");
    let id = base;
    while (seen.has(id)) {
      seen.set(base, seen.get(base) + 1);
      id = `${base}-${seen.get(base)}`;
    }
    seen.set(id, 0);
    t.attrSet("id", `user-content-${id}`);
  });
}

function makeMd(withLines) {
  const md = window.markdownit({ html: false, linkify: true, typographer: false });
  md.core.ruler.push("coduck_references", references);
  md.core.ruler.push("coduck_links", links);
  md.core.ruler.push("coduck_headings", headingIds);
  md.core.ruler.push("coduck_boxes", boxes);
  md.core.ruler.push("coduck_runs", runs);
  md.block.ruler.before("table", "coduck_header", headerBlock);
  if (withLines) {
    md.core.ruler.push("coduck_lines", (state) => {
      for (const t of state.tokens) {
        if (t.map && t.nesting >= 0 && t.type !== "inline") {
          t.attrSet("data-ls", String(t.map[0] + 1));
          t.attrSet("data-le", String(t.map[1]));
        }
      }
    });
  }
  const where = (t) => (t.attrGet && t.attrGet("data-ls") ? ` data-ls="${t.attrGet("data-ls")}" data-le="${t.attrGet("data-le")}"` : "");
  md.renderer.rules.fence = (tokens, idx) => {
    const t = tokens[idx];
    const meta = t.meta || {};
    if (meta.output) return "";
    // A block's own lines are its code block, and each output has its own, as the outputs in the diff together. The
    // block over all their lines takes what sits on a line none of them shows.
    if (meta.run) return runBlockHtml(meta.run, !!where(t));
    const lang = (t.info || "").trim().split(/\s+/)[0];
    const note = plainNote(meta);
    const noted = (html) => (note ? `<div class="cd-noted"${where(t)}><p class="cd-block-note" data-cd="block-note">${escapeHtml(note)}</p>${html("")}</div>\n` : html(where(t)));
    if (lang === "mermaid") return noted((at) => `<div class="cd-mermaid"${at}><pre class="mermaid">${escapeHtml(t.content)}</pre></div>\n`);
    const cls = lang ? ` language-${escapeHtml(lang)}` : "";
    return noted((at) => `<pre class="cd-code"${at}><code class="hljs${cls}">${codeFenceHtml(t.content, lang)}</code></pre>\n`);
  };
  md.renderer.rules.coduck_header = (tokens, idx) => headerHtml(tokens[idx], where(tokens[idx]));
  md.renderer.rules.code_block = (tokens, idx) => {
    const t = tokens[idx];
    return `<pre class="cd-code"${where(t)}><code class="hljs">${escapeHtml(t.content)}</code></pre>\n`;
  };
  return md;
}
const mdLines = makeMd(true);
const mdPlain = makeMd(false);

// doc is the path of the file the text is, whose folder its relative links start from; more is added to what the
// rendering reads of the text, as the key its runnable blocks are known by, or part, that the text is the part of
// that file below its header.
function renderMarkdown(text, doc, more) {
  const el = document.createElement("div");
  el.className = "cd-md";
  el.innerHTML = mdLines.render(text || "", fileEnv(text, doc, more));
  return el;
}

const fileEnv = (text, doc, more) => Object.assign({ doc, raw: text || "" }, more);

function lineRange(el) {
  return [Number(el.dataset.ls), Number(el.dataset.le)];
}

function leafBlocks(root) {
  return Array.from(root.querySelectorAll("[data-ls]")).filter((el) => !el.querySelector("[data-ls]"));
}

function blockForLine(root, line) {
  let best = null;
  let bestSpan = Infinity;
  let after = null;
  let before = null;
  for (const el of root.querySelectorAll("[data-ls]")) {
    const [ls, le] = lineRange(el);
    if (ls <= line && line <= le && le - ls < bestSpan) {
      best = el;
      bestSpan = le - ls;
    }
    if (ls > line && (!after || ls < lineRange(after)[0])) after = el;
    if (le < line && (!before || le > lineRange(before)[1])) before = el;
  }
  return best || after || before;
}

// A block's own lines are those no mapped block inside it covers, so a list item's own text counts
// even when the item holds a nested list.
function ownLines(el) {
  const [ls, le] = lineRange(el);
  const own = new Set();
  for (let l = ls; l <= le; l += 1) own.add(l);
  for (const inner of el.querySelectorAll("[data-ls]")) {
    const [a, b] = lineRange(inner);
    for (let l = a; l <= b; l += 1) own.delete(l);
  }
  return Array.from(own);
}

// A block is "added" when all its own lines are new, and "changed" when some are new or lines were
// removed inside it or right before it. A removal belongs to the block of the next new line, the next
// block when that line renders none, and the last block when no block follows.
function markBlocks(root, rows) {
  const added = new Set();
  const removalsBefore = [];
  let pendingRemoval = false;
  for (const r of rows) {
    if (r.type === "del") pendingRemoval = true;
    else if (r.newNo != null) {
      if (r.type === "add") added.add(r.newNo);
      if (pendingRemoval) removalsBefore.push(r.newNo);
      pendingRemoval = false;
    }
  }
  const blocks = Array.from(root.querySelectorAll("[data-ls]"))
    .map((el) => [el, ownLines(el)])
    .filter(([, own]) => own.length > 0);
  const lastLine = ([, own]) => own[own.length - 1];
  const ordered = blocks.slice().sort((a, b) => a[1][0] - b[1][0]);
  const holder = (line) => {
    const found = blocks.find(([, own]) => own.includes(line)) || ordered.find(([, own]) => own[0] > line);
    return found ? found[0] : null;
  };
  const last = blocks.length ? blocks.reduce((a, b) => (lastLine(b) > lastLine(a) ? b : a))[0] : null;
  const removedIn = new Set(removalsBefore.map((line) => holder(line) || last));
  if (pendingRemoval) removedIn.add(last);
  for (const [el, own] of blocks) {
    const removed = removedIn.has(el);
    const allAdded = own.every((l) => added.has(l));
    el.classList.remove("cd-block-added", "cd-block-changed");
    if (removed || own.some((l) => added.has(l))) el.classList.add(allAdded && !removed ? "cd-block-added" : "cd-block-changed");
  }
}

let mermaidReady = false;
function renderMermaid(root, dark) {
  const nodes = root.querySelectorAll("pre.mermaid:not([data-processed])");
  if (!nodes.length || !window.mermaid) return Promise.resolve();
  if (!mermaidReady) {
    window.mermaid.initialize({ startOnLoad: false, theme: dark ? "dark" : "neutral", securityLevel: "strict" });
    mermaidReady = true;
  }
  return window.mermaid.run({ nodes: Array.from(nodes) }).catch(() => {});
}

// Mermaid draws a diagram it cannot read as a picture of the error, which it marks with this role.
const drawnDiagram = (block) => block.querySelector("pre.mermaid svg:not([aria-roledescription=error])");

// The attributes whose value is a list of identifiers.
const ID_LISTS = new Set(["id", "aria-activedescendant", "aria-controls", "aria-describedby", "aria-details", "aria-errormessage", "aria-flowto", "aria-labelledby", "aria-owns"]);

// A copy of a drawn diagram that can stand in the page beside it: every identifier inside it gains the prefix, and
// so does every reference to one, so that nothing in it names an element of the original. A reference is the value
// of an href after its #, a url(#...) anywhere, a name in an attribute that lists identifiers, and a #name in a
// selector of the style sheet; a colour or a text that only looks like one stays as it is.
function renamedCopy(svg, prefix) {
  const copy = svg.cloneNode(true);
  const all = [copy, ...copy.querySelectorAll("*")];
  const ids = new Set(all.map((el) => el.id).filter(Boolean));
  const named = (id) => (ids.has(id) ? prefix + id : id);
  const urls = (text) => text.replace(/url\(\s*(["']?)#([^"')]+)\1\s*\)/g, (whole, quote, id) => (ids.has(id) ? `url(${quote}#${prefix}${id}${quote})` : whole));
  const selectors = (text) =>
    text.replace(/#((?:\\[^\n]|[\w-]|[^\x00-\x7f])+)/g, (whole, raw) => {
      const id = raw.replace(/\\(.)/g, "$1");
      return ids.has(id) ? `#${CSS.escape(prefix + id)}` : whole;
    });
  for (const el of all) {
    if (el.localName === "style") el.textContent = renamedSheet(el.textContent, selectors, urls);
    for (const a of el.attributes) {
      const value = ID_LISTS.has(a.name) ? a.value.replace(/\S+/g, named) : a.localName === "href" && a.value.startsWith("#") ? `#${named(a.value.slice(1))}` : urls(a.value);
      if (value !== a.value) a.value = value;
    }
  }
  return copy;
}

// A style sheet's runs end at a brace: a run before { is a selector or an at-rule's prelude, whose quoted strings
// name nothing, and a run before } holds declarations.
function renamedSheet(text, selectors, urls) {
  let out = "";
  let run = [];
  for (const part of text.split(/("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[{}])/)) {
    if (part !== "{" && part !== "}") {
      run.push(part);
      continue;
    }
    out += (part === "{" ? run.map((p) => (/^["']/.test(p) ? p : selectors(p))).join("") : urls(run.join(""))) + part;
    run = [];
  }
  return out + urls(run.join(""));
}

function anchorLines(text, anchor) {
  return splitLines(text).slice(anchor.startLine - 1, anchor.endLine);
}
function rowMatchesAnchor(row, anchor) {
  if (anchor.side === "old") return row.type !== "add" && row.oldNo === anchor.endLine;
  return row.type !== "del" && row.newNo === anchor.endLine;
}

// A suggestion is a top level fenced block whose info string is exactly suggestion, found the way Markdown
// finds fences, so a fence inside another block or one named suggestion-something is plain Markdown.
function parseBody(body) {
  const lines = (body || "").split("\n");
  const segments = [];
  const text = (from, to) => {
    const part = lines.slice(from, to).join("\n");
    if (part.trim()) segments.push({ kind: "md", text: part });
  };
  let at = 0;
  for (const t of mdPlain.parse(body || "", {})) {
    if (t.type !== "fence" || t.level !== 0 || !t.map || t.info.trim() !== "suggestion") continue;
    text(at, t.map[0]);
    segments.push({ kind: "suggestion", lines: splitLines(t.content) });
    at = t.map[1];
  }
  text(at, lines.length);
  return segments;
}

// The parts of a script are counted over the whole text, which a suggestion splits into pieces rendered apart.
function renderBody(body, lines, opts) {
  const o = opts || {};
  const env = { doc: o.doc, comment: true, newTab: o.newTab, textKey: o.textKey, things: o.things, assets: o.assets, runTotals: countParts(readRunBlocks(body)) };
  return parseBody(body)
    .map((s) => {
      if (s.kind === "md") return mdPlain.render(s.text, env);
      // Rule 122: a thread on a file as a whole has no lines a suggestion could replace, so it is only code there.
      if (o.asCode) return `<pre class="cd-code"><code>${escapeHtml(s.lines.join("\n"))}</code></pre>`;
      const del = (lines || []).map((l) => `<div class="cd-sg-line cd-sg-del"><span class="cd-sg-sign">-</span>${escapeHtml(l) || " "}</div>`).join("");
      const add = s.lines.map((l) => `<div class="cd-sg-line cd-sg-add"><span class="cd-sg-sign">+</span>${escapeHtml(l) || " "}</div>`).join("");
      const button = o.applied
        ? '<span class="cd-sg-applied">Applied</span>'
        : o.canApply
          ? '<button type="button" class="cd-apply" data-act="apply" data-cd="apply">Apply suggestion</button>'
          : "";
      return `<div class="cd-suggestion"><div class="cd-sg-head"><span>Suggested change</span>${button}</div><div class="cd-sg-body">${del}${add}</div></div>`;
    })
    .join("");
}

// One line of a comment's text without a block around it, with the link definitions of the whole text and links
// into the review given: the first line of a note on the list's row, rule 56.
function renderInline(text, line, review) {
  const env = { comment: true, review };
  mdPlain.parse(text || "", env);
  return mdPlain.renderInline(line || "", env);
}

function renderMarkdownPlain(text, doc, more) {
  return mdPlain.render(text || "", fileEnv(text, doc, more));
}

// Rule 476: a text with git's markers in its parts, in order: runs of lines outside every conflict, {text}, and each
// conflict, {sides}, the side of its opening marker and that of its closing one, each {label, text} with the label
// its marker gives. A base section, as git's diff3 style writes, is no side, and a marker that no other closes is a
// line of text.
function conflicts(text) {
  const lines = (text || "").split("\n");
  const bare = (i) => lines[i].replace(/\r$/, "");
  const marker = (i, mark) => {
    const found = new RegExp(`^${mark}{7}(?: (.*))?$`).exec(bare(i));
    return found ? found[1] || "" : null;
  };
  const after = (from, test) => {
    for (let i = from; i < lines.length; i += 1) if (test(i)) return i;
    return -1;
  };
  const parts = [];
  let plain = [];
  for (let i = 0; i < lines.length; ) {
    const mine = marker(i, "<");
    const middle = mine == null ? -1 : after(i + 1, (j) => bare(j) === "=======");
    const end = middle < 0 ? -1 : after(middle + 1, (j) => marker(j, ">") != null);
    if (end < 0) {
      plain.push(lines[i]);
      i += 1;
      continue;
    }
    if (plain.join("\n")) parts.push({ text: plain.join("\n") });
    plain = [];
    const base = after(i + 1, (j) => j >= middle || marker(j, "\\|") != null);
    parts.push({ sides: [{ label: mine, text: lines.slice(i + 1, base).join("\n") }, { label: marker(end, ">"), text: lines.slice(middle + 1, end).join("\n") }] });
    i = end + 1;
  }
  if (plain.join("\n")) parts.push({ text: plain.join("\n") });
  return parts;
}

// The fence is longer than any run of backticks in the lines, so lines that hold a fence of their own stay inside;
// the lines can be more than a call takes arguments, so they are not spread into one.
function suggestionBlock(lines) {
  let longest = 2;
  for (const l of lines) for (const run of l.match(/`+/g) || []) longest = Math.max(longest, run.length);
  const fence = "`".repeat(longest + 1);
  return `${fence}suggestion\n${lines.join("\n")}\n${fence}\n`;
}

function relTime(iso) {
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return Math.floor(s / 60) + "m ago";
  if (s < 86400) return Math.floor(s / 3600) + "h ago";
  return Math.floor(s / 86400) + "d ago";
}

// Keeps two independently scrolling panes aligned: the diff row at the top of one pane and
// the rendered block holding that source line at the top of the other. diffPane holds rows
// carrying data-new (new side line number); renderedRoot holds blocks with data-ls/data-le.
function syncScroll(diffPane, renderedPane, renderedRoot) {
  const quietUntil = new WeakMap();
  const quiet = (el) => performance.now() < (quietUntil.get(el) || 0);
  const setTop = (el, top) => {
    quietUntil.set(el, performance.now() + 120);
    el.scrollTop = Math.max(0, top);
  };
  const rowsWithLine = () => Array.from(diffPane.querySelectorAll("[data-new]"));
  // The block at the top of the rendered pane and how far down the pane's content it starts, so that when the
  // rendered content changes size by itself, the pane can follow how far that block moved and the reader's text
  // stays put. It is taken after each scroll of the pane, at once for the pane's own scrolls, whose events may only
  // come after a later change of size.
  let shown = null;
  const depth = (block) => block.getBoundingClientRect().top - renderedPane.getBoundingClientRect().top + renderedPane.scrollTop;
  function remember() {
    const block = topBlock();
    shown = block ? { block, depth: depth(block) } : null;
  }
  // The first block whose own text reaches below the top of the rendered pane: the part of it before any mapped
  // block inside it, so that a list item counts by its own words above its nested list.
  function topBlock() {
    const paneTop = renderedPane.getBoundingClientRect().top;
    const ownBottom = (b) => {
      const inner = b.querySelector("[data-ls]");
      return inner ? inner.getBoundingClientRect().top : b.getBoundingClientRect().bottom;
    };
    return Array.from(renderedRoot.querySelectorAll("[data-ls]")).find((b) => ownBottom(b) > paneTop + 1 && ownLines(b).length > 0);
  }
  function keepRendered() {
    const moved = shown && shown.block.isConnected ? depth(shown.block) - shown.depth : 0;
    if (Math.abs(moved) >= 1) setTop(renderedPane, renderedPane.scrollTop + moved);
    remember();
  }
  function fromDiff() {
    const paneTop = diffPane.getBoundingClientRect().top;
    const row = rowsWithLine().find((r) => r.getBoundingClientRect().bottom > paneTop + 1);
    if (!row) return;
    const block = blockForLine(renderedRoot, Number(row.dataset.new));
    if (!block) return;
    const offset = row.getBoundingClientRect().top - paneTop;
    const delta = block.getBoundingClientRect().top - renderedPane.getBoundingClientRect().top - offset;
    setTop(renderedPane, renderedPane.scrollTop + delta);
    remember();
  }
  function fromRendered() {
    const paneTop = renderedPane.getBoundingClientRect().top;
    const block = topBlock();
    if (!block) return;
    const ls = Number(block.dataset.ls);
    const row = rowsWithLine().find((r) => Number(r.dataset.new) >= ls);
    if (!row) return;
    const offset = block.getBoundingClientRect().top - paneTop;
    const delta = row.getBoundingClientRect().top - diffPane.getBoundingClientRect().top - offset;
    setTop(diffPane, diffPane.scrollTop + delta);
  }
  const onDiff = () => {
    if (!quiet(diffPane)) requestAnimationFrame(fromDiff);
  };
  const onRendered = () => {
    if (quiet(renderedPane)) return;
    remember();
    requestAnimationFrame(fromRendered);
  };
  diffPane.addEventListener("scroll", onDiff, { passive: true });
  renderedPane.addEventListener("scroll", onRendered, { passive: true });
  remember();
  return {
    fromDiff,
    fromRendered,
    keepRendered,
    destroy() {
      diffPane.removeEventListener("scroll", onDiff);
      renderedPane.removeEventListener("scroll", onRendered);
    },
  };
}

// The text the file editor opens on, for files that the reviewer's changes wait on, rules 22 and 23: the files at
// the head, as a map from path to text, with those changes laid over them, on every file or on those that shows
// names. Each shows a current draft's text; else the text of the last edit that coduck review pull took in, while that
// edit is current: the change is in the worktree and not on the branch yet; else its one pending edit's, when that edit
// is current and the review holds its text. A draft built on an edit that pull took in counts as not current. A
// pending edit that a draft withdraws is as good as gone. A file with several such edits, or one that is not current,
// shows as the head has it. Each path a change waits on has a mark: draft, the edit draft, which the editor opens and
// changes; builds, the pending edits the shown text holds, which the editor's edit replaces; taken, that the shown
// text was pulled and is not committed yet, so that the editor takes no change of the file.
function overlay(head, edits, drafts, shows) {
  const wanted = shows || (() => true);
  const files = new Map(head);
  const marks = new Map();
  const mark = (path) => {
    if (!marks.has(path)) marks.set(path, { draft: null, builds: [], taken: false });
    return marks.get(path);
  };
  const lay = (path, text) => {
    if (text == null) files.delete(path);
    else files.set(path, text);
  };
  const withdrawn = new Set(drafts.filter((d) => d.kind === "withdraw").map((d) => d.edit));
  const known = new Map(edits.map((e) => [e.id, e]));
  // Whether pull took in the edit or one of those that replaced it in turn.
  const pulled = (id) => {
    for (let e = known.get(id), n = 0; e && n <= edits.length; e = known.get(e.replacedBy), n += 1) if (e.state === "taken") return true;
    return false;
  };
  const latest = new Map();
  const waiting = new Map();
  for (const e of edits) {
    if (!wanted(e.path)) continue;
    if (e.state === "taken" && (!latest.has(e.path) || (e.seq || 0) >= (latest.get(e.path).seq || 0))) latest.set(e.path, e);
    if (e.state !== "pending") continue;
    mark(e.path);
    if (!withdrawn.has(e.id)) waiting.set(e.path, [...(waiting.get(e.path) || []), e]);
  }
  for (const [path, pending] of waiting) {
    const m = mark(path);
    const only = pending.length === 1 ? pending[0] : null;
    if (only && only.current && "after" in only) {
      lay(path, only.after);
      m.builds = [only.id];
    }
  }
  for (const [path, e] of latest) {
    if (!e.current) continue;
    const m = mark(path);
    m.taken = true;
    if ("after" in e) {
      lay(path, e.after);
      m.builds = [];
    }
  }
  for (const d of drafts) {
    if (d.kind !== "edit" || !wanted(d.path)) continue;
    const m = mark(d.path);
    m.draft = d.id;
    // A draft built on an edit that pull took in meanwhile cannot be posted: rule 23.
    if (d.current && !(d.replaces || []).some(pulled)) {
      lay(d.path, d.text);
      m.builds = d.replaces || [];
    }
  }
  return { files, marks };
}

const CoDuck = {
  escapeHtml,
  splitLines,
  highlightLines,
  fileRows,
  sideBySide,
  rowHtml,
  decoded,
  idOf,
  threadAddress,
  thingHere,
  FORGES,
  defaultForge,
  forgeAddress,
  githubFile,
  assetOf,
  showReview,
  parseHeader,
  linkFiles,
  renderMarkdown,
  renderMarkdownPlain,
  conflicts,
  leafBlocks,
  lineRange,
  blockForLine,
  markBlocks,
  renderMermaid,
  drawnDiagram,
  renamedCopy,
  anchorLines,
  rowMatchesAnchor,
  parseBody,
  renderBody,
  renderInline,
  suggestionBlock,
  overlay,
  relTime,
  syncScroll,
  runLine,
  readOutput,
  writeOutput,
  readRunBlocks,
  outputLabel,
  readBox,
  outputParts,
  compareOutputs,
  differentCells,
  diffLines,
  keepRunChoices,
  keepRunState,
  blockOutputsHtml,
  outputsHtml: (outputs, key, names) => outputsHtml({ outputs }, key, false, names),
  putOutputs,
  printable,
  imports,
  runBlockAt,
  codeBlockAt,
  codeBlocks,
  fenceLeftOpen,
  movedBy,
  readWritten,
  runBlockText,
  keyOf,
};
window.CoDuck = CoDuck;
