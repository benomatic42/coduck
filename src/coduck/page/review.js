import { CoDuck as R } from "./core.js";
import { esc, MINUS, CONVERSATION, STATE, S, I, plural, baseName, short, shortRef, baseRef, apiUrl, fileIndex, cssEsc, fmtDate, lineWords, excerpt, getJson, send, readSeen, seenQuery, toast, isReviewer, mine, avatar, agentTag, throughTag, FINISHED_TAKES, finished, isWhole, threadById, draftsOn, openThreads, messagesOf, composersOf } from "./state.js";
import { choiceOf } from "./list.js";
import { renderMermaid, mountMarkdown, release, fillCard, placeWhole, refreshTree, blobModalHtml, renderFiles } from "./files.js";
import { knows, placeComposers, followLines, forgetOtherReads, placeTheRest, draftTools, whenHtml, numberAttrs, addressed, messageNumbers, copyLinkHtml, freshIn, newDot, newSince, composerHtml, composer, endedHtml, postModalHtml, forgetMark, reconcile } from "./threads.js";
import { patchHtml, editorHtml, editorFootHtml, fileModalHtml } from "./edits.js";
import { RUN, STOPPED_BY_SAVE, readerOwns, noteOwner, sweepRuns, abandonRuns, othersHtml } from "./runs.js";
import { pickerHtml, specHtml, trustHtml, keyHtml } from "./picker.js";
import { ACT } from "./actions.js";
import { flash, switchTab, taking } from "./app.js";
import { rows, stars, set, add, remove, watch, idOf, href, newest, held as heldEntries } from "./things.js";
import { IC, RELATION_WORDS, relationWords, pill, chip, help, time, star, starClicked, sideHead, labelsEditor, on, pick, closesOwn, controlOf, wrote, failed, toast as tell, attachButton, uploadingIn, previewButton, zoomButton, keepScrolls, zoomedElement } from "./ui.js";

export { TABS, wireReview, whereEntries, topHtml, cloneMissing, baseShown, syncNoteEditor, openNoteEditor, saveNote, removeNote, missingSpanHtml, renderOverview, renderNotes, canChangeBase, renderModal, changeBase, focusBaseInput, markDone, focusDone, renderChrome, fitTopbar, renderBody, renderReview, scroller, nameOf, panePoints, keepPanes, rerender, focusComposer, refreshPlace, renderFailure, shownOf, reload, queued, HELD, write, act, syncFinish, hidePush, showPushed };

// Rule 186: whether the reviewer starred the review, or the refusal of a pins file CoDuck cannot read; a read that
// failed otherwise keeps what was read before. The reads of a reload and of the watch's pins share one reader, which
// takes its answer at once when it is the newest, so that a reload that lands later applies nothing of the stars and
// an older answer never undoes a newer one.
let starred = { on: false, problem: null };
const askStar = newest(() =>
  stars().then(
    (x) => ({ on: x.reviews.includes(S.name), problem: null }),
    (err) => (err.status === 409 ? { on: false, problem: err } : null),
  ),
);
async function readStar() {
  const got = await askStar();
  if (got) starred = got;
  return got;
}

// Rule 124: the first line of a review, which stays under the app bar while the body scrolls: its state, its title,
// which holds no id, since the head and About name the review, its star, and the comment mode with Post all; a page
// without a review has none. It is the first line of the review's bar, .topbar.
function topbarHtml() {
  const rv = S.rv;
  if (!rv) return "";
  const title = `<h1 class="rv-title"><span class="top-t" data-cd="top-title" title="${esc(rv.review.title)}">${esc(rv.review.title)}</span></h1>${star("review", S.name, { on: starred.on, problem: starred.problem, words: true })}`;
  const modeBtn = (m, label, title) => `<button type="button" class="${S.mode === m ? "on" : ""}" data-act="set-mode" data-val="${m}" data-mode="${m}" title="${title}">${label}</button>`;
  const mode = `<div class="mode" data-cd="mode"><span class="mode-l">Comments</span><div class="seg">${modeBtn("scratch", "Scratch", "Comments and edits are drafts until Post all")}${modeBtn("direct", "Direct", "Everything you do posts at once")}</div></div>`;
  const n = rv.drafts.length;
  const post = `<button type="button" class="btn primary post" data-act="open-post" data-cd="post-all" title="Post your drafts together, with a summary and a verdict">Post all<span class="post-n${n ? "" : " zero"}">${n}</span></button>`;
  const done = `<span class="mode-note" data-cd="finished">${STATE[rv.review.state]}: messages post at once</span>`;
  return `<header class="topbar rv-head" data-cd="review-head" data-name="${esc(S.name)}">${pill.review(rv.review.state, rv.status)}${relationHtml()}${title}<span class="grow"></span>${finished() ? done : mode + post}</header>`;
}

// Rule 460, the rows of its table where the branch here is the recorded head: the remote branch keeps an approval
// from being made. Its first rows are RELATION_WORDS, which the lists share.
const BRANCH_WORDS = { behind: "Remote branch is ahead", diverged: "Remote branch parted" };

// Rule 460: how the code here stands, by the first row of its table that holds, or null where nothing is to be said,
// as on a finished review, which shows the span it recorded.
function relationShown() {
  const rv = S.rv;
  if (finished()) return null;
  const branch = rv.branch ? rv.branch.relation : null;
  const words = relationWords(rv.relation, rv.head, rv.recorded.head);
  if (words) return { relation: rv.relation, branch, words, nocode: words === RELATION_WORDS.none };
  if (rv.relation === "same" && BRANCH_WORDS[branch]) return { relation: rv.relation, branch, words: BRANCH_WORDS[branch] };
  return null;
}

// The refusal's words as a sentence of their own.
const sentenceOf = (words) => (words ? `${words.charAt(0).toUpperCase()}${words.slice(1)}${/[.!?]$/.test(words) ? "" : "."}` : "");

// Rule 461: the sentence of how the code here stands, each commit by its first seven digits, as HTML for the branch
// line and as text for the mark's title.
function relationSentence(shown, html) {
  const rv = S.rv;
  const code = html ? (text) => `<code>${esc(text)}</code>` : (text) => text;
  const [here, held] = [code(short(rv.head)), code(short(rv.recorded.head))];
  if (shown.relation === "ahead") return `The branch here is at ${here}, after the recorded head ${held}. The review reads ${held} until the head is recorded, which the server does within seconds.`;
  if (shown.relation === "behind") return `The branch here is at ${here}, before the recorded head ${held}. Fetch the branch to read what the review records.`;
  if (shown.relation === "diverged") return `The branch here is at ${here}, which is neither the recorded head ${held} nor after it, as after a rebase. The review reads ${held}.`;
  if (shown.relation === "none" && !rv.recorded.head) return "The review has no recorded head yet; the server records the branch's head within seconds.";
  if (shown.relation === "none" && rv.head) return `The branch here is at ${here}. The recorded head ${held} is not on this machine: fetch the branch to read what the review records.`;
  if (shown.relation === "none") return `No clone of this machine holds the recorded head ${held}, so the review shows no changes.`;
  const refused = sentenceOf(rv.refusals.approve || rv.refusals.done);
  return html ? esc(refused) : refused;
}

// Rule 460: the mark after the state's pill, which keeps its icon when its words give way.
function relationHtml() {
  const shown = relationShown();
  if (!shown) return "";
  const said = esc(relationSentence(shown, false));
  return `<span class="rv-rel${shown.nocode ? " nocode" : ""}" data-cd="review-relation" data-relation="${esc(shown.relation)}" data-branch="${esc(shown.branch || "")}" data-said="${said}" title="${said}">${I.branch}<span class="rv-rel-w">${esc(shown.words)}</span></span>`;
}

// The head under the review's bar, which scrolls with the body: where the review belongs, where it lands and who
// opened it, then the sentence of the relation and what keeps the review from showing its changes.
function factsHtml() {
  const missing = S.missing ? `<p class="notice addr-missing" data-cd="address-missing">${esc(S.missing)}</p>` : "";
  return `<section class="rv-facts" data-cd="review-facts">${whereHtml()}${landsHtml()}${relationLineHtml()}${cloneHtml()}${heldLineHtml()}${doneDraftsHtml()}${missing}${othersHtml()}</section>`;
}

// What names the review, as the head shows it: each issue that names it, with its board where it stands on exactly
// one, then each project that names it that no issue's entry shows as its board. A name that leads nowhere, or an
// issue CoDuck cannot read, is no entry; About lists them.
function whereEntries() {
  const rv = S.rv;
  const project = (n) => S.things.projects.get(n);
  const entries = [];
  for (const n of rv.partOf.issues) {
    const r = S.things.issues.get(n);
    if (!r || r.unreadable) continue;
    const boards = (r.projects || []).filter(project);
    entries.push({ kind: "issue", name: n, issue: r, boards, board: boards.length === 1 ? boards[0] : null });
  }
  const shown = new Set(entries.map((e) => e.board).filter(Boolean));
  for (const n of rv.partOf.projects) if (project(n) && !shown.has(n)) entries.push({ kind: "project", name: n });
  return entries;
}

const projectWords = (n) => S.things.projects.get(n).title;
// Words joined with commas and a last "and", a comma inside one of them left as it is.
const andJoined = (list) => (list.length > 1 ? `${list.slice(0, -1).join(", ")} and ${list[list.length - 1]}` : list.join(""));
const boardWords = (list) => andJoined(list.map(projectWords));

function entryHtml(e) {
  if (e.kind === "project") return `<span class="rv-entry" role="listitem" data-cd="where-entry" data-kind="project" data-name="${esc(e.name)}">${chip.project({ name: e.name, title: projectWords(e.name) }, { cut: true, title: `Project ${projectWords(e.name)}: opens its board` })}</span>`;
  const r = e.issue;
  const id = idOf(e.name);
  const boards = e.boards.length > 1 ? `. On the boards of ${boardWords(e.boards)}` : "";
  const title = `Issue ${id}: ${r.title}${boards}`;
  const label = e.board ? `Issue ${id}: ${r.title}, on the board of ${projectWords(e.board)}` : null;
  const issue = chip.issue({ name: e.name, title: r.title, state: r.state }, { cut: true, title, label });
  const board = e.board ? `${chip.project({ name: e.board, title: projectWords(e.board) }, { cut: true, of: e.name, title: `Project ${projectWords(e.board)}: opens its board` })} <span class="rv-crumb" data-cd="where-sep" aria-hidden="true">›</span> ` : "";
  return `<span class="rv-entry" role="listitem" data-cd="where-entry" data-kind="issue" data-name="${esc(e.name)}"${e.board ? ` data-board="${esc(e.board)}"` : ""}>${board}${issue}</span>`;
}

// The words of the entries that "+N" stands for, in its tooltip.
function entryWords(e) {
  if (e.kind === "project") return `project ${projectWords(e.name)}`;
  return `issue ${idOf(e.name)}: ${e.issue.title}${e.board ? `, on the board of ${projectWords(e.board)}` : ""}`;
}

function moreHtml(hidden) {
  const n = hidden.length;
  return `<button type="button" class="rv-more" data-do="part-more" data-cd="part-more" data-n="${n}" aria-label="${n} more: show all it is part of" title="${esc(`Also part of ${hidden.map(entryWords).join("; ")}. Shows Part of, in About this review`)}">+${n}</button>`;
}

// Line 1: the product, then the first two entries of what names the review and "+N" for the rest; a line that runs out
// of room cuts its titles and folds its second entry into "+N" (fitWhere).
let whereShown = [];
function whereHtml() {
  const p = S.rv.product;
  const product =
    p && p.title != null
      ? `<span class="rv-wprod" data-cd="review-product"><a class="ck-product" href="${esc(href("product", p.name))}" data-cd="product-pill" data-name="${esc(p.name)}" title="${esc(`Product ${p.title}: opens its page`)}">${IC.product}<span class="rv-prod-t">${esc(p.title)}</span></a></span>`
      : '<span class="rv-wprod rv-quiet" data-cd="review-product">under no product</span>';
  whereShown = whereEntries();
  const dot = '<span class="ck-hsep" aria-hidden="true"></span>';
  const entries = whereShown.length ? whereShown.slice(0, 2).map(entryHtml).join(" ") + (whereShown.length > 2 ? ` ${moreHtml(whereShown.slice(2))}` : "") : '<span class="rv-quiet rv-none" data-cd="where-none">in no project and no issue</span>';
  return `<div class="rv-belongs" role="list" aria-label="Where the review belongs" data-cd="review-where">${product} ${dot}${entries}</div>`;
}

// The last two segments of a repository's path, owner and name, whatever its host.
function repoWords(url) {
  const schemed = /^[A-Za-z][A-Za-z0-9+.-]*:\/\/[^/]*(.*)$/.exec(url);
  const scp = !schemed && /^[^/:]+:(.*)$/.exec(url);
  const path = (schemed ? schemed[1] : scp ? scp[1] : url).replace(/[?#].*$/, "").replace(/\/+$/, "").replace(/\.git$/, "").replace(/\/+$/, "");
  return path.split("/").filter(Boolean).slice(-2).join("/") || url;
}

// The tooltip of the repository, which says where the view read it.
const REPOSITORY_FROM = {
  remote: (url) => `The remote the ready signal checked: ${url}`,
  origin: (url) => `The remote origin of the clone the review was opened in: ${url}`,
  found: (url) => `The remote whose address was the product's origin when the review was opened, ${url}`,
  upstream: (url) => `The remote of the branch's upstream in the clone here, ${url}: the review recorded no repository`,
  "clone-origin": (url) => `The remote origin of the clone here, ${url}: the review recorded no repository`,
};

function repoHtml() {
  const repo = S.rv.repository;
  if (!repo) return '<span class="rv-repo rv-quiet" data-cd="review-repo" data-source="none" title="Neither the review\'s record nor a clone of this machine names the repository of the branch">no repository recorded</span>';
  if (repo.source === "folder") return `<span class="rv-repo" data-cd="review-repo" data-source="folder" title="${esc(`A clone of this machine with no remote: ${repo.path}`)}">${esc(baseName(repo.path))}</span>`;
  const said = REPOSITORY_FROM[repo.source] || ((url) => url);
  return `<span class="rv-repo" data-cd="review-repo" data-source="${esc(repo.source)}" title="${esc(said(repo.url))}">${esc(repoWords(repo.url))}</span>`;
}

// The base by its branch name, as the record holds it, never by a remote's name, with how the clone here reads it in
// its tooltip; it is marked a remote's where the clone reads it from a remote tracking branch, as the lists mark it.
function baseHtml() {
  const rv = S.rv;
  const base = rv.review.base;
  const remote = rv.review.baseRemote;
  const tracking = !!rv.baseRef && rv.baseRef.startsWith("refs/remotes/");
  let title;
  if (remote) title = `${base} of ${repoWords(remote)}${rv.baseRef ? `, read here as ${shortRef(rv.baseRef)}` : cloneMissing() ? "" : ", which no remote of the clone here holds"}`;
  else title = `${base}, a local branch${rv.baseRef ? " of the clone here" : cloneMissing() ? "" : " the clone here does not hold"}`;
  return `<code class="ref" data-cd="base" data-remote="${tracking}" title="${esc(title)}">${esc(base)}</code>`;
}

// Line 2: where the branch lands, its repository, the branch, "into", the base's repository where it is another, and
// the base; then who opened the review, its commits and how a finished review ended. A line that runs out of room
// cuts the branch, then puts who on a line of its own, then cuts the repositories (fitLands).
function landsHtml() {
  const rv = S.rv;
  const menu =
    S.menu === "commits"
      ? `<div class="menu commits-menu">${commitItems(
          (c) => `<div class="cm${c.new ? " fresh" : ""}"><code>${esc(short(c.sha))}</code><span class="cm-s">${esc(c.subject)}</span><time title="${esc(fmtDate(c.at))}">${R.relTime(c.at)}</time></div>`,
          (text) => `<div class="new-div">${esc(text)}</div>`,
        )}</div>`
      : "";
  const fresh = rv.commits.filter((c) => c.new).length;
  const newc = fresh ? `<span class="newc" data-cd="commits-new" title="Commits new since you last looked">${fresh} new</span>` : "";
  const baseRepo = rv.baseRepository ? `<span class="rv-repo" data-cd="base-repo" title="${esc(`The repository of the base: ${rv.baseRepository}`)}">${esc(repoWords(rv.baseRepository))}</span>` : "";
  // The spaces between the parts are no room on the screen, where the flex boxes set it, but keep the words apart in
  // the text that a copy and a screen reader take.
  const where = `<span class="rv-lwhere" data-cd="lands-where">${REPO_ICON}${repoHtml()} <code class="ref" data-cd="branch" title="${esc(rv.review.branch)}">${esc(rv.review.branch)}</code> <span class="rv-into">into</span> ${baseRepo ? `${baseRepo} ` : ""}${baseHtml()}</span>`;
  const ended = finished() && rv.review.finished ? ` <span class="ck-hsep" aria-hidden="true"></span><span class="ck-hpart" data-cd="review-finished">${esc(rv.review.state)} ${time(rv.review.finished)}</span>` : "";
  const who = `<span class="rv-lwho" data-cd="lands-who"><span class="ck-hsep rv-ldot" data-cd="lands-dot" aria-hidden="true"></span><span class="ck-hpart" data-cd="review-author"><span class="av av-agent xs" title="Agent">${I.bot}</span><b>${esc(rv.review.author)}</b> <span>opened this review</span> ${time(rv.review.opened)}</span> <span class="ck-hsep" aria-hidden="true"></span><span class="ck-hpart commits"><button type="button" class="link" data-act="toggle-commits" data-cd="review-commits" aria-expanded="${S.menu === "commits"}">${I.commit}${plural(rv.commits.length, "commit")}</button>${menu}${newc ? ` ${newc}` : ""}</span>${ended}</span>`;
  return `<div class="rv-lands" data-cd="review-branch">${where} ${who}</div>`;
}

// Rules 461 and 462: how the code here stands wherever the first line marks it, a line of its own, with Record this
// head where the branch here parted from the recorded head.
function relationLineHtml() {
  const shown = relationShown();
  if (!shown) return "";
  const sending = S.recordingHead ? ' data-state="sending" disabled' : "";
  const record = shown.relation === "diverged" ? `<button type="button" class="btn xs" data-act="record-head" data-cd="record-head"${sending} title="Record the branch's head here as the review's head: the review then reads it, which ends an approval of another head">${S.recordingHead ? "Sending" : "Record this head"}</button>` : "";
  return `<p class="rv-relsent${shown.nocode ? " nocode" : ""}" data-cd="branch-relation" data-relation="${esc(shown.relation)}">${relationSentence(shown, true)}${record}</p>`;
}

// Rule 472: the entries held back whose thing is the review shown, with a link to the first of them.
function heldLineHtml() {
  const here = S.held.filter((e) => e.thing && e.thing.kind === "review" && e.thing.name === S.name);
  if (!here.length) return "";
  const one = here.length === 1;
  return `<p class="rv-held" data-cd="review-held" data-n="${here.length}">${IC.alert}<span>${plural(here.length, "action")} you wrote on this review did not land. <a href="/held#held-${esc(here[0].id)}" data-cd="review-held-show">${one ? "Show it" : "Show them"}</a></span></p>`;
}

// Rule 486: the drafts of the reader's on a review that was marked done elsewhere, which Done here would not allow.
function doneDraftsHtml() {
  const n = S.rv.drafts.length;
  if (!finished() || !n) return "";
  return `<p class="notice drafts-on-done" data-cd="drafts-on-done">This review was marked done on another instance while you had ${plural(n, "draft")} here. They stay until you drop them, and a drafted reply can still be posted as a message.</p>`;
}

// Rule 465: whether this machine has a clone the review's code is read in, which the view names.
const cloneMissing = () => !S.rv.clone;
// Rule 356: the ref this machine's clone resolved the record's base to, else the branch name the record holds.
const baseShown = () => S.rv.baseRef || S.rv.review.base;
// Rules 345 and 479: a review named by its product, its branch and its round, whose name holds a colon, keeps its
// product.
const namedByBranch = () => S.name.includes(":");
const KEEPS = "The review is named by its product, which it keeps; a review of the branch for another product is opened with the command.";
const eventsOf = (type) => (threadById(CONVERSATION) || { events: [] }).events.filter((e) => e.type === type);
const REPO_ICON = '<svg class="ic" width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3.5 2.5h8.5v10H4.5a1 1 0 0 0-1 1z"/><path d="M3.5 13.5a1 1 0 0 0 1 1H12v-2"/><path d="M6 5.5h3.5"/></svg>';

// How the product was found when the review was opened, by the address of the remote the record names, or that it was
// changed since.
function productNote() {
  const found = S.rv.review.found;
  if (eventsOf("product").length) return "The product was changed since the review was opened, here or with <code>coduck review set product</code>.";
  if (found) return `Found when the review was opened from a remote of its clone, whose address <code>${esc(found.url)}</code> is the origin of this product.`;
  return "Named when the review was opened.";
}

// The name never changes; how the review is named, and where one made before 1.0.0 was made from.
function nameNote() {
  const was = S.rv.formerly || S.rv.review.formerly;
  const how = namedByBranch() ? `Named by its product, its branch and its round; the first round has no number. ${KEEPS}` : "Named by an id and the words of the title it opened with, as CoDuck named reviews before 1.5.0.";
  return [`The name never changes, so nothing that refers to the review has to; the title can.`, how, was ? `Made from the review <code>${esc(was)}</code>, as CoDuck named reviews before 1.0.0.` : ""].filter(Boolean).join(" ");
}

// Rule 236: the labels stand in the column of Overview alone, with Add label, which offers the product's labels.
const LABELS = "The review's own labels, kept in its record. Add label offers those its product offers first; any other words are a label too.";
function labelsHtml() {
  const rv = S.rv;
  return `<section class="side-sec rv-labels" data-sec="labels">${sideHead("Labels", rv.labels.length, LABELS)}<div data-cd="review-labels" data-n="${rv.labels.length}">${labelsEditor("review", { name: S.name, labels: rv.labels, offered: rv.offered })}</div></section>`;
}

function cloneHtml() {
  if (!cloneMissing()) return "";
  return `<p class="notice rv-clone" data-cd="clone-missing">No clone of this machine holds the branch <code>${esc(S.rv.review.branch)}</code> or the review's recorded head, so the review shows no changes. Run <code>coduck product register</code> in a clone that has the branch to put it in the registry.</p>`;
}

// Rule 121: the issues and projects that name the review, each with a cross that takes it out of that file, and the
// projects that hold such an issue without naming the review themselves, which have none. It lists the entries the
// head shows too, since it is the one place they are taken away.
const PART_OF = "Read from the issues and projects that name this review. Adding it writes the file of that issue or project; the review itself names neither.";
function partOfHtml() {
  const rv = S.rv;
  const issue = (n) => {
    const r = S.things.issues.get(n);
    return chip.issue(r ? { name: n, title: r.title, state: r.state, unreadable: r.unreadable } : { name: n, missing: true }, { cut: true });
  };
  const project = (n) => chip.project({ name: n, title: S.things.projects.has(n) ? S.things.projects.get(n).title : n }, { cut: true });
  const cross = (kind, n) => `<button type="button" class="rv-x" data-do="unhold" data-cd="unhold" data-kind="${kind}" data-name="${esc(n)}" title="Take the review out of the reviews of ${esc(kind === "issue" ? "issues" : "projects")}/${esc(n)}.md">${IC.x}</button>`;
  const holder = (kind, n, body, through) => `<div class="rv-holder${through ? " through" : ""}" data-cd="holder" data-kind="${kind}" data-name="${esc(n)}"${through ? ` data-through="${esc(through.join(" "))}"` : ""} data-keep="holder:${kind}:${esc(n)}">${body}</div>`;
  // At most two of the issues a project is reached through, then how many more, every one in the tooltip, so that the
  // words stay inside their chip.
  const by = (t) => {
    const shown = t.issues.slice(0, 2).map((n) => `<a href="/issues/${encodeURIComponent(n)}" data-cd="through-link" data-name="${esc(n)}" data-project="${esc(t.project)}" title="${esc(n)}">${esc(idOf(n))}</a>`);
    const more = t.issues.length > 2 ? ` and ${t.issues.length - 2} more` : "";
    const all = `Through ${t.issues.length === 1 ? "the issue" : "the issues"} ${andJoined(t.issues.map(idOf))}`;
    return `<span class="rv-through" title="${esc(all)}">through ${shown.join(", ")}${more}</span>`;
  };
  const list = [
    ...rv.partOf.issues.map((n) => holder("issue", n, issue(n) + cross("issue", n))),
    ...rv.partOf.projects.map((n) => holder("project", n, project(n) + cross("project", n))),
    ...(rv.through || []).map((t) => holder("project", t.project, project(t.project) + by(t), t.issues)),
  ];
  const counted = [rv.partOf.issues.length ? plural(rv.partOf.issues.length, "issue") : "", rv.partOf.projects.length ? plural(rv.partOf.projects.length, "project") : "", (rv.through || []).length ? `${plural(rv.through.length, "project")} through an issue` : ""].filter(Boolean).join(", ");
  const adds = `<button type="button" class="btn xs" data-do="hold-issue" data-cd="hold-issue" title="Name the review in the reviews of an issue">${IC.plus}Add to an issue</button><button type="button" class="btn xs" data-do="hold-project" data-cd="hold-project" title="Name the review in the reviews of a project">${IC.plus}Add to a project</button>`;
  const head = `<h4 class="rv-part-h" data-cd="part-of-head" tabindex="-1"><span class="rv-part-t">Part of</span>${counted ? `<span class="muted">${counted}</span>` : ""}${help(PART_OF, "About Part of")}</h4>`;
  return `<div class="rv-part" data-cd="part-of">${head}<div class="rv-holders">${list.join("") || '<span class="muted-sm">No issue or project names this review.</span>'}</div><div class="rv-adds">${adds}</div></div>`;
}

// The clone of this machine the review's code is read in, its path cut at its start so that its end shows.
function codeHereHtml() {
  const clone = S.rv.clone;
  const path = clone ? `<code class="rv-code-p" data-cd="code-path" title="${esc(clone.path)}"><bdi>${esc(clone.path)}</bdi></code>` : '<span class="muted-sm">No clone of this machine</span>';
  return `<div class="rv-code" data-cd="code-here"><span class="rv-code-k">Code here</span>${path}</div>`;
}

// Change base, which a finished review and one with no clone here do not offer; Change the product, only where the
// review does not keep its product (rule 479); and Copy name.
function aboutButtonsHtml() {
  const rv = S.rv;
  const base = finished() || cloneMissing() ? "" : `<button type="button" class="btn xs" data-act="open-base" data-cd="change-base" title="Review the branch against another base">Change base</button>`;
  const product = namedByBranch() ? "" : `<span class="rv-about-pair" data-cd="about-product"><button type="button" class="btn xs" data-do="product-change" data-cd="product-change" data-kind="review" data-name="${esc(S.name)}" data-from="${esc(rv.product ? rv.product.name : "")}" title="Give the review another product">${IC.pencil}Change the product</button>${help(productNote(), "About the product")}</span>`;
  const name = `<span class="rv-about-pair" data-cd="about-name"><button type="button" class="btn xs" data-do="copy" data-cd="name-copy" data-name="${esc(S.name)}" data-text="${esc(S.name)}" title="${esc(S.name)}">${IC.copy}Copy name</button>${help(nameNote(), "About the name")}</span>`;
  return `<div class="rv-about-btns" data-cd="about-buttons">${base}${product}${name}</div>`;
}

// About this review, in Overview's column in the place Part of had: Part of, the code here and the buttons. It never
// folds.
function aboutHtml() {
  return `<section class="side-sec rv-about" data-sec="about" data-cd="review-about" aria-labelledby="rv-about-h"><h3 class="side-h" id="rv-about-h">About this review</h3>${partOfHtml()}${codeHereHtml()}${aboutButtonsHtml()}</section>`;
}

// The controls of the head and of Part of, which write the review's product and labels and the files that name the
// review, each through the requests of things.js, whose watch draws the review again once a write is done.
function wireReview() {
  const click = (hook, fn) => on(hook, (el, e) => (e.type === "click" ? fn(el) : undefined));
  const said = (what) => tell(`<code>${esc(S.name)}</code>: ${what}`);
  click("product-change", (el) => {
    if (closesOwn(el, "product")) return;
    const from = el.dataset.from;
    return pick.product(el, {
      current: from,
      again: true,
      caption: "Another product: the review is of that product from then on. It keeps its labels, and marks one the new product does not offer.",
      onPick: (to) => to !== from && set("review", S.name, "product", to).then(() => said(`product ${esc(from || "none")} becomes ${esc(to)}`), failed),
    });
  });
  click("label-add", (el) => {
    if (closesOwn(el, "label")) return;
    return pick.label(el, {
      exclude: S.rv.labels,
      offered: S.rv.offered || [],
      used: false,
      again: true,
      caption: "The labels the review's product offers come first; any other words are a label too.",
      onPick: (label) => add("review", S.name, "labels", [label]).then(() => said(`labels gains ${esc(label)}`), failed),
    });
  });
  click("label-remove", (el) => {
    const label = el.dataset.label;
    return remove("review", S.name, "labels", [label]).then(() => said(`labels loses ${esc(label)}`), failed);
  });
  const hold = (kind) => (el) => {
    if (closesOwn(el, kind)) return;
    const held = kind === "issue" ? S.rv.partOf.issues : S.rv.partOf.projects;
    const o = { exclude: held, again: true, caption: `${kind === "issue" ? "Issues" : "Projects"} of any product. Adding writes the file of the one you pick: its reviews gain this one.`, onPick: (n) => add(kind, n, "reviews", [S.name]).then(() => wrote(kind, n, `reviews gains ${esc(S.name)}`), failed) };
    return kind === "issue" ? pick.issue(el, o) : pick.project(el, o);
  };
  click("hold-issue", hold("issue"));
  click("hold-project", hold("project"));
  click("unhold", (el) => {
    const { kind, name } = el.dataset;
    return remove(kind, name, "reviews", [S.name]).then(() => wrote(kind, name, `reviews loses ${esc(S.name)}`), failed);
  });
  // "+N" shows Overview as o does, then brings Part of, which lists everything, into view with the focus on it.
  click("part-more", () => {
    switchTab("overview");
    const head = document.querySelector("[data-cd=part-of-head]");
    if (!head) return;
    head.scrollIntoView({ block: "center" });
    head.focus({ preventScroll: true });
  });
  // Rule 121: the issues and projects that name the review are read from main, so a change of main draws them again,
  // as does every write of this page; the review's own changes come with its poll.
  watch((change) => (S.shown && (change.version || change.own) ? fresh() : undefined));
  // The star follows the pins file, which no poll of the review reads.
  on("star", starClicked);
  watch((change) => (S.shown && change.pins ? starAgain() : undefined));
  // Rules 472 and 475: the held entries follow the log of actions, which no read of the review follows.
  askHeld = newest(heldEntries);
  watch((change) => (change.held ? heldAgain() : undefined));
  heldAgain();
}

async function starAgain() {
  if (await readStar()) renderChrome();
}

let askHeld = null;
// A read that fails keeps the entries read before; the review is drawn again only when they changed.
async function heldAgain() {
  let list;
  try {
    list = await askHeld();
  } catch {
    return;
  }
  if (!list || JSON.stringify(list) === JSON.stringify(S.held)) return;
  S.held = list;
  if (S.shown) rerender();
}

// A read of the review begun now, drawn when no read begun later was drawn first.
async function fresh() {
  try {
    if (await reload()) rerender();
  } catch {
    S.stale = true;
  }
}

const TABS = ["overview", "files"];

// Rules 310 and 315: the second line of the review's bar, the same on both tabs but for the File tree button.
function tabsHtml() {
  const tree = S.tab === "files" && !S.treeOpen ? `<button type="button" class="btn sm" data-act="toggle-tree" data-cd="tree-show" title="Show the file tree">${I.sidebar}File tree</button>` : "";
  const step = (kind, label, dir, key) =>
    `<button type="button" class="icon-btn" data-act="nav" data-kind="${kind}" data-dir="${dir}" title="${dir > 0 ? "Next" : "Previous"} ${label.toLowerCase()} (${key})">${dir > 0 ? I.dn : I.up}</button><kbd>${key}</kbd>`;
  const group = (kind, label, keys) =>
    `<div class="navgrp" data-cd="nav-group" data-kind="${kind}"><span class="nav-l">${label}</span>${step(kind, label, 1, keys[1])}${step(kind, label, -1, keys[0])}</div>`;
  const nav = `<div class="nav">${tree}${group("change", "Change", ["p", "n"])}${group("thread", "Thread", ["k", "j"])}<span id="navpos" class="navpos">${esc(S.navWords)}</span></div>`;
  const tab = (id, words, title, count) =>
    `<button type="button" class="tab${S.tab === id ? " on" : ""}" data-act="tab" data-cd="tab" data-tab="${id}" title="${title}"><span class="tab-w" data-w="${words}">${words}</span>${count}</button>`;
  const labels = { overview: ["Overview", "Overview (o)", ""], files: ["Files changed", "Files changed (f)", `<span class="cnt">${S.rv.files.length}</span>`] };
  return `<nav class="tabs" data-cd="review-tabs"><div class="tabs-l">${TABS.map((id) => tab(id, ...labels[id])).join("")}</div>${nav}</nav>`;
}

function descHtml() {
  const rv = S.rv;
  const c = S.comp.get("desc");
  const drafted = rv.drafts.filter((d) => d.kind === "describe");
  // Rule 486: a draft on a finished review is deleted, never edited.
  const editDraft = finished() ? "" : '<button type="button" class="btn xs" data-act="edit-description">Edit</button>';
  const note = drafted
    .map((d) => {
      const change = `<div class="desc-draft" data-cd="describe-draft-change">${patchHtml(d.patch)}<div class="desc-draft-ren prose" data-cd="describe-draft-text">${draftPreview(d)}</div></div>`;
      return `<div class="th-event pending" data-cd="describe-draft"><span class="lbl lbl-draft">Draft</span><span>A new description is drafted and replaces this one when you post: its changes, then the text as it will read</span><span class="grow"></span>${editDraft}<button type="button" class="btn xs danger" data-act="draft-delete" data-id="${esc(d.id)}">Delete</button></div>${change}`;
    })
    .join("");
  const edit = c || finished() ? "" : `<button type="button" class="btn sm" data-act="edit-description" data-cd="edit-description" title="Edit the description">${I.pencil}Edit</button>`;
  const head = `<header class="desc-head"><span class="av av-agent sm" title="Agent">${I.bot}</span><span class="who">${esc(rv.review.author)}</span><span class="muted">wrote the description</span><span class="grow"></span>${zoomButton("desc", `data-act="zoom"`, "btn sm", "z")}${edit}</header>`;
  if (c) return `<section class="desc-card editing">${head}${editorHtml(c)}${editorFootHtml(c)}</section>`;
  return `<section class="desc-card">${head}${heldDescHtml()}${note}<div class="ren-inner desc-inner"></div></section>`;
}

// Rule 475: a change of the description that a replay held back, above the text for as long as it is held, with
// Mend it and Drop it, which asks first as the held page does.
function heldDescHtml() {
  const held = S.held.filter((e) => e.kind === "describe" && e.thing && e.thing.kind === "review" && e.thing.name === S.name);
  return held
    .map((e) => {
      const id = esc(e.id);
      const dropping = S.descDropping === e.id;
      const asking = S.descDrop === e.id;
      const tools =
        asking
          ? `<span class="desc-held-ask">Drop it for good? It is written nowhere, here or at the remote.</span><button type="button" class="btn xs" data-act="describe-drop" data-step="keep" data-id="${id}" data-cd="held-drop-keep"${dropping ? " disabled" : ""}>Keep it</button><button type="button" class="btn xs danger" data-act="describe-drop" data-step="confirm" data-id="${id}" data-cd="held-drop-confirm"${dropping ? ' data-state="sending" disabled' : ""}>${dropping ? "Sending" : "Drop"}</button>`
          : `<button type="button" class="btn xs primary" data-act="describe-mend" data-cd="describe-mend" data-id="${id}" title="Open the editor on your change and the other one, marked where they meet">Mend it</button><button type="button" class="btn xs" data-act="describe-drop" data-cd="describe-drop" data-id="${id}" title="Drop your change of the description for good">Drop it</button>`;
      return `<div class="desc-held" data-cd="describe-held" data-id="${id}">${IC.alert}<span class="desc-held-said"><b>Your change of the description, written here at ${esc(fmtDate(e.at))}, did not land:</b> a change at the remote touched the same lines.</span><span class="desc-held-tools${asking ? " asking" : ""}">${tools}</span></div>`;
    })
    .join("");
}

// Rendered with its source lines and a place of its own, so that a refresh keeps the text read in it in place.
function draftPreview(d) {
  const md = R.renderMarkdown(d.text, undefined, { textKey: ["desc-draft", d.id], assets: true });
  md.dataset.place = `draft:${d.id}`;
  return md.outerHTML;
}

// What holds back Done: drafts, which the server refuses it for, and text typed but not saved.
function finishHeld() {
  const n = S.rv.drafts.length;
  if (n) return `Post or drop your ${plural(n, "draft")} first.`;
  const typed = Array.from(S.comp.values()).filter((c) => (c.base == null ? c.text.trim() : c.text !== c.base));
  if (typed.length === 1 && typed[0].kind === "summary") return "Post or discard the summary you wrote for Post all first.";
  return typed.length ? "Send, save or cancel the text you are writing first." : "";
}

const summaryTyped = () => !!(S.comp.get("summary") && S.comp.get("summary").text.trim());

function finishHtml() {
  const rv = S.rv;
  const state = rv.review.state;
  if (state === "done") return `<section class="finish done ended" data-cd="finish">${I.check}<div><b>Done</b>. The review takes only ${FINISHED_TAKES} now, and they post at once.</div></section>`;
  if (state === "merged") return `<section class="finish done merged" data-cd="finish">${I.merge}<div><b>Merged</b> into ${baseRef(baseShown())} as <code>${esc(short(rv.review.mergeCommit))}</code>. The review takes only ${FINISHED_TAKES} now, and they post at once.</div></section>`;
  if (state !== "open") return `<section class="finish done" data-cd="finish">${I.x}<div><b>Closed</b> without merging. The review takes only ${FINISHED_TAKES} now, and they post at once.</div></section>`;
  const held = finishHeld();
  const what = `Mark the review done once its work has landed, upstream or with a merge outside CoDuck, or is dropped. It leaves the open sections of your list, frees <code class="ref">${esc(rv.review.branch)}</code> for a new review, and ends the agent's wait. Say where the work landed in a note, before or after.`;
  const discard = summaryTyped() ? ' <button type="button" class="btn xs" data-act="summary-discard" data-cd="summary-discard">Discard the summary</button>' : "";
  const refused = doneRefused();
  const button = `${refusedHtml("done-refused", "Done", refused)}<span class="grow"></span><button type="button" class="btn primary" data-act="open-done" data-cd="done"${held || refused ? " disabled" : ""}>${I.check}Done</button>`;
  return `<section class="finish" data-cd="finish"><h3 class="fin-h">${I.check}Done</h3><p class="fin-p">${what}</p>${held ? `<p class="notice" data-cd="finish-held">${held}${discard}</p>` : ""}<div class="fin-actions">${button}</div></section>`;
}

// Rule 463: the words a done of the review would be refused with, which the view gives for its own reads.
const doneRefused = () => (finished() || !S.rv.refusals ? null : S.rv.refusals.done);
// Rule 463: why Approve or Done waits, said before either is tried.
const refusedHtml = (hook, what, words) => (words ? `<span class="refused" data-cd="${hook}">${IC.alert}<span>${what} waits: ${esc(words)}.</span></span>` : "");

function tlMsgHtml(m, o) {
  const keep = o.keep ? ` data-keep="${esc(o.keep)}"` : "";
  const mark = o.fresh ? '<span class="lbl lbl-new" data-cd="message-new">New</span>' : "";
  const marked = o.number ? addressed(CONVERSATION, o.number) : "";
  return `<div class="tl-item ${isReviewer(m) ? "human" : "agent"}${o.draft ? " pending" : ""}${o.fresh ? " fresh" : ""}${marked}"${keep} data-cd="message"${numberAttrs(o)}>${avatar(m, "lg")}<div class="tl-card"><div class="tl-head"><span class="who">${esc(m.author)}</span>${throughTag(m)}${agentTag(m)}<span class="muted">commented</span>${whenHtml(m, Object.assign({ thread: CONVERSATION }, o))}${mark}${o.tools || ""}</div><div class="tl-body prose">${R.renderBody(m.body, [], { textKey: o.textKey, assets: true })}</div></div></div>`;
}

function verdictHtml(e, keep, number, i) {
  const ok = e.verdict === "approve";
  const ev = `<div class="tl-event" data-keep="${keep}"><span class="ev-ic${ok ? " ok" : ""}">${ok ? I.check : I.comment}</span><span><b>${esc(e.author)}</b> ${ok ? "approved these changes" : "reviewed"}</span><time title="${esc(fmtDate(e.at))}">${R.relTime(e.at)}</time></div>`;
  return ev + (e.summary ? tlMsgHtml({ author: e.author, role: e.role, at: e.at, body: e.summary }, { keep: `${keep}s`, number, textKey: ["msg", CONVERSATION, i] }) : "");
}

function baseEventHtml(e, keep) {
  return `<div class="tl-event" data-keep="${keep}" data-cd="base-event"><span class="ev-ic">${I.branch}</span><span><b>${esc(e.author)}</b> changed the base from ${baseRef(e.from)} to ${baseRef(e.to)}</span><time title="${esc(fmtDate(e.at))}">${R.relTime(e.at)}</time></div>`;
}

function projectEventHtml(e, keep) {
  const name = (p) => (p ? `<b>${esc(p)}</b>` : "none");
  return `<div class="tl-event" data-keep="${keep}"><span class="ev-ic">${I.project}</span><span><b>${esc(e.author)}</b> changed the project from ${name(e.from)} to ${name(e.to)}</span><time title="${esc(fmtDate(e.at))}">${R.relTime(e.at)}</time></div>`;
}

const productTitle = (name) => (S.things.products.has(name) ? S.things.products.get(name).title : name);

// Rules 118 and 119: a change of the product or the labels is an event of the conversation.
function productEventHtml(e, keep) {
  return `<div class="tl-event" data-keep="${keep}" data-cd="product-event"><span class="ev-ic">${IC.product}</span><span><b>${esc(e.author)}</b> ${throughTag(e)} changed the product from <b>${esc(productTitle(e.from))}</b> to <b>${esc(productTitle(e.to))}</b></span><time title="${esc(fmtDate(e.at))}">${R.relTime(e.at)}</time></div>`;
}

function labelsEventHtml(e, keep) {
  const which = (list) => `${list.length === 1 ? "the label" : "the labels"} ${list.map((l) => `<b>${esc(l)}</b>`).join(", ")}`;
  const what = [e.added && e.added.length ? `added ${which(e.added)}` : "", e.removed && e.removed.length ? `took out ${which(e.removed)}` : ""].filter(Boolean).join(" and ");
  return `<div class="tl-event" data-keep="${keep}" data-cd="labels-event"><span class="ev-ic">${IC.tag}</span><span><b>${esc(e.author)}</b> ${throughTag(e)} ${what}</span><time title="${esc(fmtDate(e.at))}">${R.relTime(e.at)}</time></div>`;
}

function readyEventHtml(e, keep) {
  return `<div class="tl-event" data-keep="${keep}" data-cd="ready-event"><span class="ev-ic ok">${I.check}</span><span><b>${esc(e.author)}</b> gave the ready signal: nothing more is in flight</span><time title="${esc(fmtDate(e.at))}">${R.relTime(e.at)}</time></div>`;
}

function needsInputEventHtml(e, keep) {
  const who = e.through ? `<b>${esc(e.author)}</b> ${throughTag(e)}` : `<b>${esc(e.author)}</b>`;
  return `<div class="tl-event" data-keep="${keep}" data-cd="needs-input-event"><span class="ev-ic mark">${I.comment}</span><span>${who} marked the review as needing input</span><time title="${esc(fmtDate(e.at))}">${R.relTime(e.at)}</time></div>`;
}

function convHtml() {
  const t = threadById(CONVERSATION);
  const shown = { message: (e, k, fresh, number, i) => tlMsgHtml(e, { keep: k, fresh, number, textKey: ["msg", CONVERSATION, i] }), verdict: (e, k, fresh, number, i) => verdictHtml(e, k, number, i), base: baseEventHtml, project: projectEventHtml, product: productEventHtml, labels: labelsEventHtml, ready: readyEventHtml, "needs-input": needsInputEventHtml };
  const fresh = t ? freshIn(t) : new Set();
  const numbers = messageNumbers(t);
  const first = Math.min(...Array.from(fresh).filter((i) => shown[t.events[i].type]));
  const mark = `<div class="new-div tl-news">${newDot}${esc(newSince())}</div>`;
  const items = (t ? t.events : []).map((e, i) => (i === first ? mark : "") + (shown[e.type] ? shown[e.type](e, `m${i}`, fresh.has(i), numbers.get(i), i) : "")).join("");
  const drafts = draftsOn(CONVERSATION, ["reply"])
    .map((d) => {
      const c = S.comp.get(`draft:${d.id}`);
      if (c) return `<div class="tl-item human pending">${avatar(mine({}), "lg")}<div>${composerHtml(c)}</div></div>`;
      return tlMsgHtml(mine({ body: d.body }), { draft: true, tools: draftTools(d.id), keep: `d${d.id}`, textKey: ["draft", d.id] });
    })
    .join("");
  const c = composer("conv", { kind: "conv", thread: CONVERSATION });
  const kept = composersOf("conv", (x) => x !== c)
    .map((x) => `<div class="tl-item human pending">${avatar(mine({}), "lg")}<div>${composerHtml(x)}</div></div>`)
    .join("");
  return `<h2 class="sec-h conv-h">Conversation${copyLinkHtml(CONVERSATION)}</h2><div class="timeline${addressed(CONVERSATION, null)}" data-cd="thread" data-thread="${CONVERSATION}">${items}${drafts}${kept}<div class="tl-item tl-new">${avatar(mine({}), "lg")}<div>${composerHtml(c)}</div></div></div>`;
}

function commitItems(row, divider) {
  const at = S.rv.commits.findIndex((c) => c.new);
  return S.rv.commits.map((c, i) => (i === at ? divider(newSince()) : "") + row(c)).join("");
}

function sideHtml() {
  const rv = S.rv;
  const n = rv.drafts.length;
  const modeText = S.mode === "scratch" ? "Scratch mode: comments and edits stay drafts until you post them all together." : "Direct mode: what you do posts at once.";
  const commits = commitItems(
    (c) => `<li class="s-commit${c.new ? " fresh" : ""}" data-cd="commit" data-sha="${esc(c.sha)}"${c.new ? ' data-new="true"' : ""}><code>${esc(short(c.sha))}</code><span>${esc(c.subject)}</span><time title="${esc(fmtDate(c.at))}">${R.relTime(c.at)}</time></li>`,
    (text) => `<li class="new-div" data-cd="new-divider">${esc(text)}</li>`,
  );
  const files = [...rv.files]
    .sort(treeOrder)
    .map((f) => `<li><button type="button" class="s-file" data-act="goto-file" data-path="${esc(f.path)}" title="${esc(f.path)}"><span class="st st-${esc(f.status)}">${esc(f.status)}</span><span class="s-fn">${esc(baseName(f.path))}</span><span class="a">+${f.additions}</span>${f.deletions ? `<span class="d">${MINUS}${f.deletions}</span>` : ""}</button></li>`)
    .join("");
  const open = openThreads();
  const lines = (a, at) => `${a.side === "old" ? "old " : ""}${isWhole(a) ? "the whole file" : lineWords(at.startLine, at.endLine)}`;
  const threads = open
    .map((t) => {
      const where = t.anchor.path == null ? "Description" : baseName(t.anchor.path);
      const at = t.position || t.anchor;
      const last = messagesOf(t).pop();
      return `<li><button type="button" class="s-thread" data-act="goto-thread" data-id="${t.id}" data-cd="side-thread"><span class="s-loc">${freshIn(t).size ? '<span class="tdot" title="New since you last looked"></span>' : ""}${esc(where)}<span class="muted">${t.outdated ? "outdated" : lines(t.anchor, at)}</span></span><span class="s-ex">${esc(excerpt(last ? last.body : "", 84))}</span></button></li>`;
    })
    .join("");
  const drafted = rv.drafts.filter((d) => d.kind === "thread");
  const draftRows = drafted
    .map((d) => {
      const at = Object.assign({}, d.anchor, d.position);
      const where = at.path == null ? "Description" : baseName(at.path);
      // A drafted thread whose lines are gone has no position, as an outdated thread has none.
      const gone = "position" in d && d.position == null;
      return `<li><button type="button" class="s-thread" data-act="goto-draft" data-id="${esc(d.id)}" data-cd="side-thread" data-draft="1"><span class="s-loc">${esc(where)}<span class="lbl lbl-draft">Draft</span><span class="muted">${gone ? "outdated" : lines(d.anchor, at)}</span></span><span class="s-ex">${esc(excerpt(d.body, 84))}</span></button></li>`;
    })
    .join("");
  const resolved = rv.threads.filter((t) => t.id !== CONVERSATION).length - open.length;
  const yours = finished()
    ? `<p class="side-p">The review is ${esc(rv.review.state)}: it takes only ${FINISHED_TAKES}, and they post at once.</p>`
    : `<p class="side-p">${modeText}</p><div class="side-row"><span class="mc${n ? " has" : ""}"><b>${n}</b> ${n === 1 ? "draft" : "drafts"} waiting</span><button type="button" class="btn sm" data-act="open-post">Post all</button></div>`;
  // Rule 235: the changed files stand under About this review, which holds Part of, above the two parts that grow.
  return `${notesHtml()}<section class="side-sec" data-sec="yours"><h3 class="side-h">Your review</h3>${yours}</section>${labelsHtml()}${aboutHtml()}<section class="side-sec" data-sec="files"><h3 class="side-h">Files changed</h3><ul class="side-list">${files || '<li class="muted">None.</li>'}</ul></section><section class="side-sec" data-sec="threads"><h3 class="side-h">Open threads <span class="muted">${open.length} open${drafted.length ? `, ${drafted.length} ${drafted.length === 1 ? "draft" : "drafts"}` : ""}, ${resolved} resolved</span></h3><ul class="side-list">${threads + draftRows || '<li class="muted">None open.</li>'}</ul></section><section class="side-sec" data-sec="commits"><h3 class="side-h">Commits</h3><ul class="side-list" data-cd="commit-list">${commits || '<li class="muted">None.</li>'}</ul></section>`;
}

function notesHtml() {
  const notes = S.rv.notes;
  const count = notes.length ? ` <span class="muted">${notes.length}</span>` : "";
  const add = `<button type="button" class="btn xs" data-act="note-add" data-cd="note-add" title="Add a fact about this review that nobody needs to answer">${I.plus}Add</button>`;
  const lede = notes.length ? '<p class="nt-side-def">Facts about this review. Nobody answers a note, and a note wakes nobody.</p>' : '<p class="nt-none">None yet. A note keeps a fact about the review that nobody needs to answer, such as where its pull request is.</p>';
  return `<section class="side-sec nt-side" data-sec="notes" data-cd="notes"><h3 class="side-h"><span class="nt-sh">${I.note}Notes${count}</span>${add}</h3>${lede}${notes.map(noteCardHtml).join("")}</section>`;
}

function noteCardHtml(n) {
  const changed = !!n.changedAt;
  const [who, side, when] = changed ? [n.changedBy, n.changedRole, n.changedAt] : [n.author, n.role, n.at];
  const full = `Added by ${n.author} ${fmtDate(n.at)}${changed ? `, changed by ${n.changedBy} ${fmtDate(n.changedAt)}` : ""}`;
  const by = `<span class="nt-by" data-cd="note-by" title="${esc(full)}">${side === "agent" ? I.bot : ""}<b>${esc(who)}</b>, ${changed ? "changed " : ""}<time>${R.relTime(when)}</time></span>`;
  const tools = `<span class="nt-tools"><button type="button" class="icon-btn nt-tool" data-act="note-edit" data-cd="note-edit" data-id="${esc(n.id)}" title="Change the note">${I.pencil}</button><button type="button" class="icon-btn nt-tool" data-act="note-remove" data-cd="note-remove" data-id="${esc(n.id)}" title="Remove the note">${I.trash}</button></span>`;
  const confirm =
    S.noteRemoving === n.id
      ? `<div class="nt-confirm"><span>Remove the note for both sides? It wakes nobody.</span><span class="grow"></span><button type="button" class="btn xs" data-act="note-remove-no" data-cd="note-remove-keep">Keep</button><button type="button" class="btn xs danger-solid" data-act="note-remove-yes" data-cd="note-remove-confirm" data-id="${esc(n.id)}">Remove</button></div>`
      : "";
  const open = S.noteOpen.has(n.id);
  const more = `<button type="button" class="link nt-more" data-act="note-more" data-cd="note-more" data-id="${esc(n.id)}"${open ? "" : " hidden"}>${open ? "Show less" : "Show all"}</button>`;
  return `<article class="nt-card" data-cd="note" data-note="${esc(n.id)}"><div class="nt-body prose${open ? "" : " clamp"}">${R.renderBody(n.text, [], { textKey: ["note", n.id], assets: true })}</div>${more}<footer class="nt-foot">${by}<span class="grow"></span>${tools}</footer>${confirm}</article>`;
}

// A folded note shows Show all only when its text runs past the fold, measured again as its images load.
function measureNotes() {
  for (const body of document.querySelectorAll("[data-cd=note] .nt-body.clamp")) {
    const loading = Array.from(body.querySelectorAll("img")).filter((img) => !img.complete);
    for (const img of loading) img.addEventListener("load", measureNotes, { once: true });
    if (body.scrollHeight > body.clientHeight + 4) body.parentElement.querySelector("[data-cd=note-more]").hidden = false;
    else if (!loading.length) body.classList.remove("clamp");
  }
}

function noteModalHtml() {
  const ed = S.noteEdit;
  const title = ed.id ? "Change the note" : "New note";
  const preview = ed.text.trim() ? R.renderBody(ed.text, [], { newTab: true, textKey: ["note-edit"], assets: true }) : '<p class="muted">Nothing to preview.</p>';
  const error = ed.error ? `<p class="notice fail ne-error" data-cd="note-error">${esc(ed.error)}</p>` : "";
  const head = `<div class="ne-head"><span class="nt-ic">${I.note}</span><b>${title}</b><span class="muted">on review ${esc(S.name)}</span><span class="grow"></span><button type="button" class="icon-btn" data-act="modal-close" title="Close without saving">${I.x}</button></div>`;
  const area = `<textarea class="cmp-text mono ne-text" data-cd="note-text" data-attach="reviews/${esc(S.name)}" spellcheck="false" placeholder="A fact about the review: a link, where the work went, what it waits for.">${esc(ed.text)}</textarea>`;
  const cols = `<div class="ne-cols"><div class="ne-col"><div class="de-cap">Markdown</div>${area}</div><div class="ne-col"><div class="de-cap">Preview</div><div class="ne-preview prose" data-cd="note-preview">${preview}</div></div></div>`;
  const foot = `<div class="ne-foot">${attachButton(`reviews/${S.name}`, 'data-act="attach"', "btn")}<span class="cmp-hint">Saves at once, also in Scratch mode. A note asks nobody for an answer and wakes nobody.</span><span class="grow"></span>${previewButton(`data-act="editor-preview"`, "btn")}${zoomButton("dialog", `data-act="zoom"`, "btn")}<button type="button" class="btn" data-act="modal-close">Cancel</button><button type="button" class="btn nt-save" data-act="note-save" data-cd="note-save"${canSaveNote() ? "" : " disabled"}>${ed.sending ? "Sending" : "Save note"}</button></div>`;
  const sending = ed.sending ? ' data-state="sending" aria-busy="true"' : "";
  return `<div class="modal-back" data-act="modal-bg"><div class="modal nt-modal" role="dialog" aria-modal="true" aria-label="${title}" data-cd="note-editor"${sending}><div class="nt-editor ne-split">${head}${cols}${error}${foot}</div></div></div>`;
}

const canSaveNote = () => !!S.noteEdit && !S.noteEdit.sending && !!S.noteEdit.text.trim() && S.noteEdit.text !== S.noteEdit.base && !uploadingIn(S.noteEdit.text);

function syncNoteEditor() {
  const preview = document.querySelector("[data-cd=note-preview]");
  if (preview) preview.innerHTML = S.noteEdit.text.trim() ? R.renderBody(S.noteEdit.text, [], { newTab: true, textKey: ["note-edit"], assets: true }) : '<p class="muted">Nothing to preview.</p>';
  const save = document.querySelector("[data-cd=note-save]");
  if (save) save.disabled = !canSaveNote();
}

function openNoteEditor(n) {
  S.modal = "note";
  S.menu = null;
  S.noteRemoving = null;
  S.noteEdit = { id: n ? n.id : null, text: n ? n.text : "", base: n ? n.text : "", by: n ? noteOwner(n) : readerOwns(), sending: false, error: null };
  renderModal();
  const area = document.querySelector("[data-cd=note-text]");
  if (area) {
    area.focus();
    area.setSelectionRange(area.value.length, area.value.length);
  }
}

// A note is written at once in both comment modes, rule 56, and its dialog keeps what was typed until it lands. Rule
// 488: the dialog stays open to typing while the note goes, and closes in the draw that shows the note, unless more
// was typed meanwhile, which stays in it as a change of the note saved.
function saveNote() {
  const ed = S.noteEdit;
  if (!canSaveNote()) return;
  ed.sending = true;
  const stopped = abandonRuns(JSON.stringify(["note-edit"]));
  ed.error = null;
  const sent = ed.text;
  renderModal();
  queued(async () => {
    let made;
    try {
      made = await (ed.id ? send("PUT", `/notes/${encodeURIComponent(ed.id)}`, { text: sent }) : send("POST", "/notes", { text: sent }));
    } catch (err) {
      ed.sending = false;
      ed.error = err.message;
      if (S.noteEdit === ed && S.modal === "note") {
        renderModal();
        const area = document.querySelector("[data-cd=note-text]");
        if (area) area.focus();
      } else toast(err.message);
      return;
    }
    let failed = null;
    try {
      await reload();
    } catch (err) {
      S.stale = true;
      failed = err;
    }
    ed.sending = false;
    if (S.noteEdit === ed && ed.text === sent) {
      S.noteEdit = null;
      if (S.modal === "note") S.modal = null;
    } else Object.assign(ed, { id: ed.id || (made && made.note) || null, base: sent });
    rerender();
    toast(failed ? `Note saved, but the page could not refresh: ${failed.message}` : stopped ? STOPPED_BY_SAVE : "Note saved. It wakes no waiting agent and asks nobody for an answer.");
  });
}

function removeNote(id) {
  S.noteRemoving = null;
  write(
    () => send("DELETE", `/notes/${encodeURIComponent(id)}`),
    () => toast("Note removed. It wakes nobody."),
  );
}

// Rule 120: a missing clone says so among the facts, which stand above this on both tabs.
function missingSpanHtml() {
  const rv = S.rv;
  if (cloneMissing()) return S.tab === "files" ? '<p class="notice" data-cd="no-span">No changes to show while the clone is missing.</p>' : "";
  if (rv.head && rv.mergeBase) return "";
  const base = esc(shortRef(baseShown()));
  const why = rv.head ? `${esc(rv.review.branch)} and ${base} share no history, or ${base} is gone; change the base to see them` : `the branch ${esc(rv.review.branch)} is gone`;
  return `<p class="notice" data-cd="no-span">No changes to show: ${why}.</p>`;
}

// Rule 310: the head, at the top of what scrolls on either tab, so that it scrolls with the body under the bar. The
// views draw it into the page right after this returns, so the watch of its width starts once that is done.
function topHtml() {
  queueMicrotask(watchTop);
  return `<div class="rv-top" id="rv-top">${factsHtml()}</div>`;
}

// The head's two lines are fitted again when its width changes, by the window or by the file tree beside it; a change
// of its height alone, which a fit makes, fits nothing again.
let topWatch = null;
let topWidth = -1;
function watchTop() {
  const top = document.getElementById("rv-top");
  if (!topWatch)
    topWatch = new ResizeObserver(() => {
      const now = document.getElementById("rv-top");
      if (!now || now.clientWidth === topWidth) return;
      topWidth = now.clientWidth;
      fitHead();
    });
  topWatch.disconnect();
  topWidth = -1;
  if (top) topWatch.observe(top);
}

// The width of the first characters of an element's text in its own font, an ellipsis the last of them where the
// text is longer, so that a cut keeps that many characters whatever the font.
let measure = null;
function charsWidth(el, chars) {
  const text = el.textContent;
  if (!measure) measure = document.createElement("canvas").getContext("2d");
  const style = getComputedStyle(el);
  measure.font = `${style.fontStyle} ${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
  return Math.ceil(measure.measureText(text.length > chars ? `${text.slice(0, chars - 1)}…` : text).width) + 1;
}

// Takes up to `over` pixels from the widths of the elements, the last first, each down to the characters given or
// its whole width where that is less, and answers what is left to take. Each width is set, so that the cut needs no
// flex sizing of the boxes around it.
function shave(elements, over, chars) {
  for (const el of [...elements].reverse()) {
    if (over <= 0) break;
    const now = el.getBoundingClientRect().width;
    const take = Math.min(over, Math.max(0, now - charsWidth(el, chars)));
    el.style.maxWidth = `${now - take}px`;
    over -= take;
  }
  return over;
}

// Each element back to its own width, or to the characters given at most.
function unshaved(elements, most) {
  for (const el of elements) el.style.maxWidth = most ? `${charsWidth(el, most)}px` : "";
}

// The blocks whose controls keep the focus through a redraw of the head or a fit of line 1: the control itself where
// it is drawn again, else the next one drawn, after a folded one or in the place of one taken away, else Part of's
// heading.
const FOCUS_BLOCKS = ["[data-cd=review-where]", "[data-cd=part-of]"];
const drawnControls = (block) => Array.from(block.querySelectorAll("a, button, [data-cd=part-of-head]")).filter((el) => el.getClientRects().length > 0);
function holdFocus() {
  const el = document.activeElement;
  const at = el && el !== document.body ? FOCUS_BLOCKS.find((selector) => el.closest(selector)) : null;
  if (!at) return () => {};
  const key = controlOf(el);
  const index = drawnControls(el.closest(at)).indexOf(el);
  return () => {
    const now = document.activeElement;
    if (now && now !== document.body && now.isConnected && now.getClientRects().length > 0) return;
    const block = document.querySelector(at);
    const controls = block ? drawnControls(block) : [];
    const next = el.isConnected ? controls.find((c) => el.compareDocumentPosition(c) & Node.DOCUMENT_POSITION_FOLLOWING) : controls[index];
    const target = controls.find((c) => controlOf(c) === key) || next || document.querySelector("[data-cd=part-of-head]");
    if (target) target.focus({ preventScroll: true });
  };
}

// Line 1 never wraps: an issue's title shows 34 characters at most, and as room runs out the issue titles cut first,
// down to 18 characters, then the project titles, down to 12, then the second entry folds into "+N", and last the
// product's title cuts, down to 12, so that the first entry and "+N" always show.
function fitWhere(top) {
  const line = top.querySelector("[data-cd=review-where]");
  if (!line) return;
  const restore = holdFocus();
  const entries = Array.from(line.querySelectorAll("[data-cd=where-entry]"));
  const issues = line.querySelectorAll(".rv-entry > .ck-ref > [data-cd=chip-title]");
  const projects = line.querySelectorAll(".rv-entry .pchip-t");
  const product = line.querySelectorAll(".rv-prod-t");
  const again = () => {
    unshaved(issues, 34);
    unshaved(projects);
    unshaved(product);
  };
  for (const entry of entries) entry.classList.remove("folded");
  again();
  moreAgain(line, whereShown.slice(2));
  const over = () => line.scrollWidth - line.clientWidth;
  const cut = () => over() <= 1 || shave(issues, over(), 18) <= 1 || shave(projects, over(), 12) <= 1;
  if (!cut() && entries.length > 1) {
    again();
    entries[1].classList.add("folded");
    moreAgain(line, whereShown.slice(1));
    cut();
  }
  if (over() > 1) shave(product, over(), 12);
  restore();
}

// "+N" for the entries given, made, changed in place, so that a focus on it stays, or taken away.
function moreAgain(line, hidden) {
  const was = line.querySelector("[data-cd=part-more]");
  if (!hidden.length) {
    if (was) was.remove();
    return;
  }
  const made = document.createElement("template");
  made.innerHTML = moreHtml(hidden);
  const now = made.content.firstElementChild;
  if (!was) {
    line.appendChild(now);
    return;
  }
  for (const name of ["data-n", "aria-label", "title"]) was.setAttribute(name, now.getAttribute(name));
  was.textContent = now.textContent;
}

// Line 2: when it cannot hold both groups, the branch cuts first, down to 10 characters, then who opened the review
// takes a line of its own, and then the repositories cut, down to 14 characters.
function fitLands(top) {
  const line = top.querySelector("[data-cd=review-branch]");
  const where = line && line.querySelector("[data-cd=lands-where]");
  const who = line && line.querySelector("[data-cd=lands-who]");
  if (!where || !who) return;
  const branch = where.querySelectorAll("[data-cd=branch]");
  const repos = where.querySelectorAll(".rv-repo");
  line.classList.remove("who-apart");
  unshaved([...branch, ...repos]);
  // Measured by the two groups' own widths, since the commits' menu, open under Who, runs past the line.
  const over = () => where.scrollWidth + (line.classList.contains("who-apart") ? 0 : who.getBoundingClientRect().width) - line.clientWidth;
  if (over() <= 1 || shave(branch, over(), 10) <= 1) return;
  unshaved(branch);
  line.classList.add("who-apart");
  if (over() > 1 && shave(branch, over(), 10) > 1) shave(repos, over(), 14);
}

function fitHead() {
  const top = document.getElementById("rv-top");
  if (!top || !S.rv) return;
  fitWhere(top);
  fitLands(top);
}

function renderOverview() {
  const body = document.getElementById("body");
  body.innerHTML = `<div class="ov" id="ov">${topHtml()}<div class="ov-grid"><div class="ov-main">${missingSpanHtml()}${descHtml()}${convHtml()}${finishHtml()}</div><aside class="ov-side">${sideHtml()}</aside></div></div>`;
  const desc = body.querySelector(".desc-inner");
  if (desc) mountMarkdown(desc, S.rv.description, null, null);
  measureNotes();
  fitHead();
}

function renderNotes() {
  const el = document.querySelector("[data-cd=notes]");
  if (el) el.outerHTML = notesHtml();
  measureNotes();
}

function baseModalHtml() {
  const error = S.baseError ? `<p class="notice fail" data-cd="base-error">${esc(S.baseError)}</p>` : "";
  const intro = `${endedHtml("base-finished", "change of base")}<p class="muted">The review shows <code class="ref">${esc(S.rv.review.branch)}</code> against ${baseRef(baseShown())} now. Name a local branch, as <code>main</code>, or a remote tracking branch, as <code>origin/main</code>, by its short or full name. The change posts at once, in both modes.</p>`;
  return `<div class="modal-back" data-act="modal-bg"><div class="modal" role="dialog" aria-modal="true" aria-label="Change the base"><header class="modal-head"><h2>Change the base</h2><button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header><div class="modal-body">${intro}<div class="fld">New base</div><input type="text" class="base-input" data-cd="base-input" spellcheck="false" value="${esc(S.baseText)}"${S.baseSending ? " disabled" : finished() ? " readonly" : ""}>${error}</div><footer class="modal-foot"><button type="button" class="btn" data-act="modal-close">Cancel</button><button type="button" class="btn primary" data-act="base-submit" data-cd="base-confirm"${canChangeBase() ? "" : " disabled"}>Change base</button></footer></div></div>`;
}

function linkModalHtml() {
  return `<div class="modal-back" data-act="modal-bg"><div class="modal" role="dialog" aria-modal="true" aria-label="Copy the link"><header class="modal-head"><h2>Copy the link</h2><button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header><div class="modal-body"><p class="muted">The browser did not let the page copy the address. Copy it from the field.</p><input type="text" class="base-input" data-cd="link-field" readonly value="${esc(S.link)}"></div></div></div>`;
}

function canChangeBase() {
  return !!S.baseText.trim() && !S.baseSending && !finished();
}

const pendingEdits = () => S.rv.edits.filter((e) => e.state === "pending").length;

function doneModalHtml() {
  const n = pendingEdits();
  const held = finishHeld();
  const intro = `<p class="muted">The review ends: it takes only ${FINISHED_TAKES} from then on, <code class="ref">${esc(S.rv.review.branch)}</code> can be reviewed again in a new review, and the agent waiting on it learns of it. Done takes no note: say where the work landed, or that it was dropped, in a note.</p>`;
  const pending = n ? `<p class="notice" data-cd="done-pending">${plural(n, "pending edit")} of yours will never be taken in.</p>` : "";
  const why = held ? `<p class="notice" data-cd="done-held">${held}</p>` : "";
  const error = S.doneError ? `<p class="notice fail" data-cd="done-error">${esc(S.doneError)}</p>` : "";
  const refused = doneRefused();
  const go = !held && !refused && !S.doneSending && !finished();
  return `<div class="modal-back" data-act="modal-bg"><div class="modal" role="dialog" aria-modal="true" aria-label="Mark the review done"><header class="modal-head"><h2>Mark the review done</h2><button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header><div class="modal-body">${endedHtml("done-finished", "Done")}${intro}${pending}${why}${error}</div><footer class="modal-foot">${refusedHtml("done-refused", "Done", refused)}<button type="button" class="btn" data-act="modal-close">Cancel</button><button type="button" class="btn primary" data-act="done-submit" data-cd="done-confirm"${go ? "" : " disabled"}>Mark done</button></footer></div></div>`;
}

function renderModal() {
  sweepRuns();
  const ov = document.getElementById("overlay");
  if (!ov) return;
  if (S.modal === "note" && !S.noteEdit) S.modal = null;
  const c = S.modal && S.modal !== "post" && S.modal !== "base" && S.modal !== "done" && S.modal !== "note" && S.comp.get(S.modal);
  // The poll redraws the overlay, which would otherwise put the reader of a dialog back at its top.
  const kept = S.modal && ov._modal === S.modal && ov._blob === S.blob && ov.querySelector(".modal-body");
  const top = kept ? kept.scrollTop : 0;
  const runs = { "run-pick": () => RUN.pick && pickerHtml(), "run-spec": () => RUN.spec && specHtml(), "run-trust": () => RUN.ask && trustHtml(), "run-key": () => RUN.keyAsk && keyHtml() };
  const run = runs[S.modal] ? runs[S.modal]() : null;
  ov.innerHTML = run ? run : S.modal === "post" ? postModalHtml() : S.modal === "base" ? baseModalHtml() : S.modal === "done" ? doneModalHtml() : S.modal === "note" ? noteModalHtml() : S.modal === "blob" ? blobModalHtml() : S.modal === "link" ? linkModalHtml() : c ? fileModalHtml(c) : "";
  ov._modal = S.modal;
  ov._blob = S.blob;
  if (S.modal === "blob") renderMermaid(ov);
  const body = ov.querySelector(".modal-body");
  if (kept && body) body.scrollTop = top;
  // Rule 122: a file's threads on the file as a whole stand in its read only view while that is open, and else in its
  // card, so those two places are drawn again when the view opens, closes or shows another file. Only those: drawing
  // the whole body again would draw its diagrams again while the view's is drawn.
  const viewing = S.modal === "blob" && S.blob ? S.blob.path : null;
  const was = viewWas;
  viewWas = viewing;
  if (viewing !== was && !drawingBody && S.rv) for (const path of [was, viewing]) placeWhole(path);
}
let viewWas = null;
let drawingBody = false;

function changeBase() {
  const base = S.baseText.trim();
  if (!canChangeBase()) return;
  S.baseSending = true;
  renderModal();
  queued(async () => {
    let made;
    try {
      made = await send("POST", "/base", { base });
    } catch (err) {
      S.baseSending = false;
      S.baseError = err.message;
      if (S.modal !== "base") toast(err.message);
      renderModal();
      focusBaseInput();
      return;
    }
    S.baseSending = false;
    if (S.modal === "base") S.modal = null;
    S.baseError = null;
    let failed = null;
    try {
      await reload();
    } catch (err) {
      S.stale = true;
      failed = err;
    }
    rerender();
    const done = `The review is against ${shortRef(made.base)} now`;
    toast(failed ? `${done}, but the page could not refresh and still shows the base before: ${failed.message}` : `${done}.`);
  });
}

function focusBaseInput() {
  const input = document.querySelector("[data-cd=base-input]");
  if (input) input.focus();
}

function markDone() {
  if (S.doneSending || finished()) return;
  const shown = pendingEdits();
  S.doneSending = true;
  S.doneError = null;
  renderModal();
  // Done takes its turn after every write on its way, and reads the review again first, so that it counts what a
  // save made also when that save's own refresh failed.
  queued(async () => {
    const failed = (message) => {
      S.doneSending = false;
      S.doneError = message;
      if (S.modal !== "done") toast(message);
      rerender();
      focusDone();
    };
    try {
      await reload();
    } catch (err) {
      S.stale = true;
      failed(`The page could not read the review again, so Done waits: ${err.message}`);
      return;
    }
    const ended = finished() ? `The review is ${S.rv.review.state} already.` : "";
    const held = ended || finishHeld() || (pendingEdits() !== shown ? "Your pending edits changed while Done waited for its turn; look at what the dialog says now and confirm again." : "");
    if (held) {
      failed(held);
      return;
    }
    try {
      await send("POST", "/done", {});
    } catch (err) {
      failed(err.message);
      return;
    }
    S.doneSending = false;
    if (S.modal === "done") S.modal = null;
    // The page shows the review finished, as it is, until the refresh brings the rest.
    S.rv.review = Object.assign({}, S.rv.review, { state: "done" });
    rerender();
    let message = "The review is done.";
    try {
      await reload();
    } catch (err) {
      S.stale = true;
      message = `The review is done, but the page could not refresh: ${err.message}`;
    }
    rerender();
    toast(message);
  });
}

function focusDone() {
  const button = document.querySelector("[data-cd=done-confirm]");
  if (button) button.focus();
}

const FIELDS = "[data-cd=link-field], [data-cd=base-input], [data-cd=note-text], [data-cd=run-version], [data-cd=spec-name], [data-cd=spec-python], [data-cd=spec-requirements], [data-cd=key-input]";
function keepField() {
  const el = document.activeElement;
  if (!el || !el.matches(FIELDS)) return () => {};
  const hook = el.dataset.cd;
  const [start, end, direction] = [el.selectionStart, el.selectionEnd, el.selectionDirection];
  return () => {
    const again = document.querySelector(`[data-cd=${hook}]`);
    if (!again || again.disabled) return;
    again.focus();
    again.setSelectionRange(start, end, direction);
  };
}

const MENUS = "#chrome .menu, #rv-top .menu";
function keepMenu() {
  const menu = document.querySelector(MENUS);
  const top = menu ? menu.scrollTop : 0;
  const focused = menu && menu.contains(document.activeElement) ? choiceOf(document.activeElement) : null;
  return () => {
    const again = document.querySelector(MENUS);
    if (again) again.scrollTop = top;
    const choice = focused && again && again.querySelector(focused);
    if (choice) choice.focus();
  };
}

// The review's bar of two lines, and the facts in place at the top of the body, which renderBody draws with the rest.
// It reads the page's state alone, since it also runs when the stars answer, and draws nothing before the review.
function renderChrome() {
  const el = document.getElementById("chrome");
  if (!el) return;
  el.innerHTML = S.rv ? topbarHtml() + tabsHtml() : "";
  const restore = holdFocus();
  const top = document.getElementById("rv-top");
  if (top && S.rv) top.innerHTML = factsHtml();
  fitTopbar();
  fitHead();
  restore();
}

// Rules 57 and 460: as room runs out, the first line gives way in this order: the title down to 12 characters, the
// word Comments, the words of the mark of the relation, which then lead its title, and then the rest of the title.
// No floor is wider than the title's whole text, which is measured with nothing given way.
const GIVE_WAY = ["no-label", "no-relation-words", "no-title"];
function fitTopbar() {
  const bar = document.querySelector("#chrome .topbar");
  if (!bar) return;
  bar.classList.remove(...GIVE_WAY);
  const mark = bar.querySelector(".rv-rel");
  if (mark) mark.title = mark.dataset.said;
  const title = bar.querySelector(".top-t");
  if (title) title.style.minWidth = "";
  if (title) title.style.minWidth = `min(12ch, ${title.scrollWidth}px)`;
  // The heading shrinks below its title at 12 characters, which then runs over what follows it; a pixel of rounding
  // is no overflow.
  const heading = bar.querySelector(".rv-title");
  for (const step of GIVE_WAY) {
    if (bar.scrollWidth <= bar.clientWidth && (!heading || heading.scrollWidth <= heading.clientWidth + 1)) return;
    bar.classList.add(step);
    if (step === "no-relation-words" && mark) mark.title = `${mark.textContent}: ${mark.dataset.said}`;
    if (step === "no-title" && title) title.style.minWidth = "0px";
  }
}

function renderBody() {
  release(document.getElementById("body"));
  if (S.tab === "overview") renderOverview();
  else {
    renderFiles();
    // Fitted before anything measures the body, so that a redraw keeps the reader's place under a head of its height.
    fitHead();
  }
  drawingBody = true;
  try {
    renderModal();
  } finally {
    drawingBody = false;
  }
}

function renderReview() {
  S.shown = true;
  document.title = `${S.rv.review.title}: CoDuck`;
  document.getElementById("app").innerHTML = `<div id="chrome"></div><main id="body" class="body"></main><div id="overlay"></div><div id="toast" class="toast" role="status" aria-live="polite"></div><div class="toast act push" data-cd="toast" role="status" aria-live="polite"><span class="toast-msg"></span><button type="button" class="tbtn" data-act="show-pushed" data-cd="toast-show">Show them</button><button type="button" class="tx" data-act="toast-close" title="Dismiss">${I.x}</button></div>`;
  renderChrome();
  renderBody();
}

const KEEPABLE = "[data-keep], [data-cd=thread], [data-cd=draft], [data-cd=file], .composer[data-key], tr.ln, .cd-md [data-ls]";

// The text of a diff row or a rendered block, without the line numbers, the marks of added and removed lines, and
// the threads placed inside it, so that a line keeps its name when it turns from added into context.
function ownText(el) {
  const cells = el.matches("tr.ln") ? el.querySelectorAll("td.code") : [el];
  const parts = [];
  for (const cell of cells) {
    const walk = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT, { acceptNode: (n) => (n.parentElement.closest(".flow-items, .mk") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT) });
    let text = "";
    while (walk.nextNode()) text += walk.currentNode.nodeValue;
    parts.push(text.trim());
  }
  return parts.join("\u0000");
}

// What names an element across a redraw: threads, drafts, files and composers by their ids, and rows and rendered
// blocks by their text, so that text inserted above leaves them their names; a removed row is named apart from a
// kept row of the same text. Each part is a field of its own, so that no text can pass for another kind or place.
// Blank ones are no reading point.
function nameOf(el) {
  if (el.dataset.cd === "thread") return JSON.stringify(["thread", el.dataset.thread]);
  if (el.dataset.cd === "draft") return JSON.stringify(["draft", el.dataset.draft]);
  if (el.dataset.cd === "file") return JSON.stringify(["file", el.dataset.path]);
  if (el.matches(".composer")) return JSON.stringify(["composer", el.dataset.key]);
  if (el.dataset.keep) return JSON.stringify(["kept", el.dataset.keep]);
  const text = ownText(el);
  if (!text.replace(/\u0000/g, "")) return null;
  if (el.matches("tr.ln")) return JSON.stringify([el.matches(".del") ? "removed row" : "row", el.closest("[data-cd=file]").dataset.path, text]);
  const md = el.closest(".cd-md");
  return JSON.stringify(["block", md ? md.dataset.place : "", text]);
}

// Every element that can hold the reading point, named by its name and how many before it share that name; what a
// split pane inside the box holds scrolls with that pane, not with the box.
function named(box) {
  const seen = new Map();
  const out = [];
  for (const el of box.querySelectorAll(KEEPABLE)) {
    const pane = el.closest(".split-pane");
    if (pane && pane !== box) continue;
    const name = nameOf(el);
    if (name == null) continue;
    const n = seen.get(name) || 0;
    seen.set(name, n + 1);
    out.push({ el, key: `${name}#${n}` });
  }
  return out;
}

const scroller = () => document.querySelector("#body .col, #body .ov");

// The element at the top of the view: the nearest one starting at or above it.
function readingPoint(box) {
  const top = box.getBoundingClientRect().top;
  const zoomedBox = zoomedElement();
  let best = null;
  for (const { el, key } of named(box)) {
    if (zoomedBox && zoomedBox.contains(el)) continue;
    const at = el.getBoundingClientRect().top - top;
    if (at <= 1 && (!best || at > best.at) && el.getClientRects().length) best = { key, at };
  }
  return best;
}

function keepPoint(box, kept) {
  box.scrollTop = kept.pixels;
  const found = kept.point && named(box).find((x) => x.key === kept.point.key);
  if (found) box.scrollTop += found.el.getBoundingClientRect().top - box.getBoundingClientRect().top - kept.point.at;
}

// The text at the top of each split's source pane, by file, which a redraw keeps there as it keeps the text read.
function panePoints(scope) {
  return new Map(Array.from(scope.querySelectorAll("[data-cd=split-source]"), (pane) => [pane.closest("[data-cd=file]").dataset.path, { pixels: pane.scrollTop, point: readingPoint(pane) }]));
}

function keepPanes(scope, points) {
  for (const pane of scope.querySelectorAll("[data-cd=split-source]")) {
    const kept = points.get(pane.closest("[data-cd=file]").dataset.path);
    if (!kept) continue;
    keepPoint(pane, kept);
    pane._sync.fromDiff();
  }
}

// Redraws the review so that the text being read stays where it was, whatever grew or went above it.
function rerender() {
  sweepRuns();
  const box = scroller();
  const kept = { pixels: box ? box.scrollTop : 0, point: box && readingPoint(box) };
  const panes = panePoints(document);
  const scrolls = new Map(Array.from(document.querySelectorAll("textarea[data-key]"), (ta) => [ta.dataset.key, ta.scrollTop]));
  const focused = document.activeElement && document.activeElement.matches("textarea[data-key]") ? document.activeElement : null;
  const caret = focused && { key: focused.dataset.key, start: focused.selectionStart, end: focused.selectionEnd };
  const field = keepField();
  const menu = keepMenu();
  const control = holdFocus();
  const scrolled = keepScrolls(document);
  renderChrome();
  renderBody();
  scrolled();
  menu();
  field();
  control();
  const after = scroller();
  if (after) keepPoint(after, kept);
  keepPanes(document, panes);
  if (caret) focusComposer(caret.key, caret);
  for (const ta of document.querySelectorAll("textarea[data-key]")) if (scrolls.has(ta.dataset.key)) ta.scrollTop = scrolls.get(ta.dataset.key);
}

function focusComposer(key, caret) {
  const ta = document.querySelector(`textarea[data-key="${cssEsc(key)}"]`);
  if (!ta) return;
  ta.focus({ preventScroll: !!caret });
  const at = caret ? [caret.start, caret.end] : [ta.value.length, ta.value.length];
  ta.setSelectionRange(at[0], at[1]);
}

// The place a change was made in drawn again: the card of its file, or the whole review; and the read only view of
// the file while it shows that file, where its threads on the file as a whole stand.
function refreshPlace(place) {
  const i = place == null ? -1 : fileIndex(place);
  if (S.tab !== "files" || i < 0) {
    rerender();
    return;
  }
  renderChrome();
  fillCard(i);
  if (S.modal === "blob" && S.blob && S.blob.path === place) renderModal();
}

function renderFailure(err) {
  S.shown = false;
  S.failed = true;
  document.getElementById("app").innerHTML = `<div id="chrome"></div><main id="body" class="body"><div class="ov"><div class="list"><p class="notice fail">${esc(err.message)}</p></div></div></main>`;
  renderChrome();
}

// A version answer and a loaded review compare by these fields alone, so that the page knows what it shows even when
// the review moved between the two reads.
const shownOf = (v, drafts) => JSON.stringify([v.opening, v.version, v.head, v.mergeBase, drafts]);

// The issues, projects and products that the head, Part of and the conversation name by title, as main holds them; a
// read of them that fails keeps those read before.
async function thingsNow() {
  try {
    const [issues, projects, products] = await Promise.all([rows("issue"), rows("project"), rows("product")]);
    const by = (list) => new Map(list.map((r) => [r.name, r]));
    return { issues: by(issues), projects: by(projects), products: by(products) };
  } catch {
    return S.things;
  }
}

// A read answered late never replaces a newer one: only a read begun after every read shown is shown.
let readsBegun = 0;
let readShown = 0;

// Rule 319, the tree's order: where two paths part a folder comes before a file, and names compare by code point,
// since comparing strings orders them by UTF-16 unit, which puts a character past U+FFFF before some below it.
function treeOrder(a, b) {
  const [x, y] = [a.path.split("/"), b.path.split("/")];
  for (let i = 0; ; i += 1) {
    const folder = i < x.length - 1;
    if (folder !== i < y.length - 1) return folder ? -1 : 1;
    const [p, q] = [Array.from(x[i]), Array.from(y[i])];
    for (let j = 0; j < p.length && j < q.length; j += 1) if (p[j] !== q[j]) return p[j].codePointAt(0) - q[j].codePointAt(0);
    if (p.length !== q.length || !folder) return p.length - q.length;
  }
}

// The opening, the pair seen before the visit and the review shown change together, and only from a review read
// with the pair kept under its own opening, so that a review replaced at the address inherits nothing. Answers
// whether this read is the one shown.
async function reload() {
  const mine = (readsBegun += 1);
  const base = apiUrl(S.name);
  const seen = await getJson(`${base}/version`);
  const read = async (opening) => {
    const before = opening === S.opening ? S.seenBefore : readSeen(opening);
    const query = seenQuery(before);
    return { opening, before, rv: await getJson(query ? `${base}?${query}` : base) };
  };
  // The star is drawn when its own read answers, which a held read may delay but never the review.
  starAgain();
  const [first, things] = await Promise.all([read(seen.opening), thingsNow()]);
  let got = first;
  if (got.rv.opening !== got.opening) got = await read(got.rv.opening);
  if (got.rv.opening !== got.opening) throw new Error("the review changed while it was read");
  const { opening, before, rv } = got;
  const replaced = !!S.rv && opening !== S.opening;
  const shown = replaced ? null : S.rv;
  const at = `mergeBase=${rv.mergeBase}&head=${rv.head}`;
  // Rule 140: a file opened from the tree that the head shown lacks answers 404 and loses its card.
  const load = (f) =>
    getJson(`${base}/file?path=${encodeURIComponent(f.path)}&${at}`).catch((err) => {
      if (f.fromTree && err.status === 404) {
        S.treeOpened.delete(f.path);
        return null;
      }
      return Object.assign({}, f, { error: err.message, hunks: [] });
    });
  // Rule 88: a write can give a file a card without moving the head, so the list is read again at every reload, and
  // a file read at the same span is the same file. Rule 134: so are the files opened from the tree.
  const moved = !shown || rv.head !== shown.head || rv.mergeBase !== shown.mergeBase;
  const kept = new Map(moved ? [] : S.files.filter((f) => !f.error).map((f) => [f.path, f]));
  const held = [...rv.files, ...rv.unchangedFiles];
  // Rule 138: without both ends of the span, or without the clone, no file can be read, so the files opened from the
  // tree give no card until the span is back.
  const spanned = !!rv.mergeBase && !!rv.head && !!rv.clone;
  const opened = (spanned ? [...S.treeOpened] : []).filter((path) => !held.some((f) => f.path === path)).map((path) => ({ path, fromTree: true }));
  const wanted = [...held, ...opened].sort(treeOrder);
  const files = (await Promise.all(wanted.map((f) => kept.get(f.path) || load(f)))).filter(Boolean);
  const asked = await placeComposers(rv);
  // A read waits for a drag over line numbers to end, so that the drag takes the lines the reader sees.
  while (taking) {
    await taking.ended;
    await placeComposers(rv, asked);
  }
  if (mine < readShown) return false;
  readShown = mine;
  S.things = things;
  S.files = files;
  S.opening = opening;
  S.seenBefore = before;
  S.rv = rv;
  forgetMark();
  S.seen = shownOf(rv, rv.draftsDigest);
  // Rule 487: the clone's record of the remote branch, which the view gives as its branch relation and refusals and
  // the version as this digest, read before the view.
  S.seenRemote = seen.remote;
  // A composer whose place request failed has the next poll read again, as a file that could not be read does.
  S.stale = S.files.some((f) => f.error) || composersOf("comment", (c) => !knows(c, rv)).length > 0;
  followLines();
  forgetOtherReads();
  reconcile();
  placeTheRest(asked);
  if (!shown) S.visitShas = new Set(rv.commits.map((c) => c.sha));
  // Rule 137: a review that changes no file shows the whole tree at once; after the first read only the reader turns it.
  if (!shown) S.wholeTree = !rv.files.length && !!rv.mergeBase && !!rv.head && !cloneMissing();
  if (shown && moved) refreshTree();
  if (replaced) hidePush();
  const listed = (v) => v.commits.map((c) => c.sha).join(" ");
  if (shown && (rv.head !== shown.head || listed(rv) !== listed(shown))) showPush(rv.head === shown.head);
  return true;
}

// Writes and live reloads run one at a time, so that a click made during a reload waits for it instead of racing it.
let queue = Promise.resolve();
function queued(task) {
  S.busy += 1;
  const run = queue.then(task).finally(() => {
    S.busy -= 1;
  });
  queue = run.catch(() => {});
  return run;
}

// A write that landed retires what it sent after the refresh, so that a text field still shown until the redraw
// stays bound to the page's state; when the reload fails, the next poll reloads whatever the version says. A run
// that answers HELD sent nothing, so there is nothing to refresh or retire. Rule 488: a refusal is a toast, and
// o.refused gives it to the control that wrote too, which keeps its words beside it and answers whether it is drawn;
// o.control, the control a click wrote with, stays pressed until the draw that shows what it wrote. done hears the
// failure of the read after the write, or null, so that it says nothing of what that read did not show.
const HELD = Symbol("held");
function write(run, done, o = {}) {
  const key = o.control ? pressKey(o.control) : null;
  if (key !== null) {
    if (pressed.has(key)) return Promise.resolve();
    press(key, o.control.dataset.act);
  }
  return queued(async () => {
    let made;
    try {
      made = await run();
    } catch (err) {
      unpress(key);
      if ((o.refused && o.refused(err)) || key !== null) rerender();
      toast(err.message);
      return;
    }
    if (made === HELD) {
      unpress(key);
      rerender();
      return;
    }
    let unread = null;
    try {
      await reload();
    } catch (err) {
      S.stale = true;
      unread = err;
      toast(`Saved, but the page could not refresh: ${err.message}`);
    }
    if (done) done(made, unread);
    unpress(key);
    rerender();
  });
}

// Rule 488: a control whose one click writes says Sending and is off through every redraw while its write goes, and
// so is the control a redraw puts in its place, as Reopen in the place of Resolve once another read saw the write
// land, so that a second press meant for the first never lands on the second. A control is known by what it does and
// where: its action, or the actions that share its place, its data-id, and the thread and message it stands in.
const SAME_PLACE = { resolve: ["resolve", "reopen"], reopen: ["resolve", "reopen"] };
const pressed = new Map();
let pressWatch = null;
function pressKey(el) {
  const thread = el.closest("[data-thread]");
  const message = el.closest("[data-mi]");
  return [(SAME_PLACE[el.dataset.act] || [el.dataset.act]).join("/"), el.dataset.id || "", thread ? thread.dataset.thread : "", message ? message.dataset.mi : ""].join(" ");
}
function markPressed() {
  const acts = new Set([...pressed.values()].flat());
  if (!acts.size) return;
  for (const el of document.querySelectorAll([...acts].map((a) => `#app [data-act="${a}"]`).join(", "))) {
    if (!pressed.has(pressKey(el)) || el.dataset.state === "sending") continue;
    el.dataset.state = "sending";
    el.disabled = true;
    // The redraw that ends the press draws the control's own words again.
    el.textContent = "Sending";
  }
}
function press(key, act) {
  pressed.set(key, SAME_PLACE[act] || [act]);
  markPressed();
  if (pressWatch) return;
  pressWatch = new MutationObserver(markPressed);
  pressWatch.observe(document.getElementById("app"), { childList: true, subtree: true });
}
function unpress(key) {
  if (key === null) return;
  pressed.delete(key);
  if (pressed.size || !pressWatch) return;
  pressWatch.disconnect();
  pressWatch = null;
}

function act(action, mode) {
  return send("POST", "/actions", Object.assign({ mode }, action));
}

function syncFinish() {
  const fin = document.querySelector("[data-cd=finish]");
  if (fin) fin.outerHTML = finishHtml();
  if (S.modal !== "done") return;
  const field = keepField();
  renderModal();
  field();
}

let pushTimer = 0;
function showPush(onlyShown) {
  const fresh = S.rv.commits.filter((c) => !S.visitShas.has(c.sha));
  const t = document.querySelector("[data-cd=toast]");
  if (!t || (onlyShown && !t.classList.contains("show"))) return;
  S.pushed = fresh.map((c) => c.sha);
  if (!fresh.length) {
    hidePush();
    return;
  }
  t.querySelector(".toast-msg").textContent = `${S.rv.review.author} pushed ${plural(fresh.length, "commit")}`;
  t.classList.add("show");
  clearTimeout(pushTimer);
  pushTimer = setTimeout(hidePush, 20000);
}

function hidePush() {
  clearTimeout(pushTimer);
  const t = document.querySelector("[data-cd=toast]");
  if (t) t.classList.remove("show");
}

function showPushed() {
  hidePush();
  if (S.modal) ACT["modal-close"]();
  if (S.tab !== "overview") switchTab("overview");
  const list = document.querySelector("[data-cd=commit-list]");
  const rows = S.pushed.map((sha) => list && list.querySelector(`[data-cd=commit][data-sha="${sha}"]`)).filter(Boolean);
  if (!rows.length) return;
  rows[rows.length - 1].scrollIntoView({ block: "nearest" });
  rows[0].scrollIntoView({ block: "nearest" });
  rows.forEach(flash);
}
