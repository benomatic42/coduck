import { CoDuck as R } from "./core.js";
import { esc, CONVERSATION, S, I, plural, baseName, short, threadUrl, apiUrl, fileOf, cssEsc, docOf, isWhole, newKey, wholeKey, fmtDate, lineWords, locLabel, excerpt, getJson, send, toast, isReviewer, mine, avatar, agentTag, throughTag, finished, modeNow, threadById, draftById, draftsOn, firstEvent, messagesOf, textOf, composersOf } from "./state.js";
import { rerender, focusComposer, refreshPlace, reload, HELD, write, act, syncFinish } from "./review.js";
import { canSave, saveEditor, heldHtml } from "./edits.js";
import { STOPPED_BY_SAVE, stripHtml, syncCaret, closeText, abandonRuns } from "./runs.js";
import { IC, attachButton, uploadingIn } from "./ui.js";

export { itemsFor, wholeHtml, knows, sitting, placeComposers, followLines, forgetOtherReads, placeTheRest, marked, itemHtml, looseHtml, draftTools, whenHtml, messageLink, numberAttrs, addressed, messageNumbers, messageShell, stateEventHtml, outdatedHtml, copyLinkHtml, freshIn, newDot, newSince, foldHead, threadHtml, draftContext, draftThreadHtml, composerHtml, syncButtons, composer, endedHtml, postModalHtml, forgetMark, reconcile, seen, submitComposer, openNewComment, openWholeComment, insertSuggestion, copyCode, replaceComposer, syncSubmit, placeOfComposer, postAll, tookUpload };

// An item's at is where it sits at the head the page shows, or null when it sits nowhere there. A thread on a file
// as a whole sits on no lines, and stands apart, at the top of its file (wholeHtml).
function itemsFor(doc) {
  const out = [];
  const at = (side, place) => place && { side, startLine: place.startLine, endLine: place.endLine };
  for (const t of S.rv.threads) {
    if (t.anchor && docOf(t.anchor) === doc && !isWhole(t.anchor)) out.push({ kind: "thread", t, at: at(t.anchor.side, t.place) });
  }
  for (const d of S.rv.drafts) {
    if (d.kind === "thread" && docOf(d.anchor) === doc && !isWhole(d.anchor)) out.push({ kind: "draft", d, at: at(d.anchor.side, d.place) });
  }
  for (const c of composersOf("comment", (x) => x.place === doc)) {
    const sits = sitting(c);
    out.push({ kind: "composer", c, at: sits && at(c.anchor.side, sits.place) });
  }
  return out;
}

// Rule 62: an open composer of a new comment sits where a thread with its anchor would, which only the description
// shown can change for one on the description, the branch head for one on a file, and the merge base too for one
// on removed lines.
function readingOf(anchor, v) {
  if (!("path" in anchor)) return v.description;
  return anchor.side === "old" ? `${v.mergeBase} ${v.head}` : v.head;
}
const lineSpan = (anchor) => ({ startLine: anchor.startLine, endLine: anchor.endLine });
// A composer keeps where its anchor sits for each read it was asked about, so that an answer for one read never
// stands in for another's.
const openedHere = (anchor) => new Map([[readingOf(anchor, S.rv), { position: lineSpan(anchor), place: lineSpan(anchor) }]]);
const knows = (c, v) => !!c.places && c.places.has(readingOf(c.anchor, v));

function sitting(c) {
  return (c.places && c.places.get(readingOf(c.anchor, S.rv))) || null;
}

// The request names the read it asks about, so the answer holds for that read whatever the review did since; an
// anchor the server refuses would be refused when posted too, and sits nowhere. A request that fails otherwise
// holds no read back: the composer is unplaced for that read, and the next poll reads and asks again.
function askPlace(c, v) {
  const a = c.anchor;
  const reading = readingOf(a, v);
  if (c.asking && c.asking.anchor === a && c.asking.reading === reading) return c.asking.run;
  const state = { head: v.head || "", mergeBase: v.mergeBase || "", version: v.version };
  const query = new URLSearchParams(Object.assign("path" in a ? { path: a.path } : {}, { side: a.side, startLine: a.startLine, endLine: a.endLine }, "blob" in a ? { blob: a.blob } : { commit: a.commit }, state));
  const keep = (sits) => {
    if (c.anchor === a) c.places.set(reading, sits);
  };
  const run = getJson(`${apiUrl(S.name)}/place?${query}`)
    .then(
      (got) => keep({ position: got.position, place: got.place }),
      (err) => {
        if (err.status >= 400 && err.status < 500) keep({ position: null, place: null });
      },
    )
    .finally(() => {
      if (c.asking && c.asking.run === run) c.asking = null;
    });
  c.asking = { anchor: a, reading, run };
  return run;
}

// Asked before a review read is shown, so that the page shows it with the place of every composer for it, also of
// one opened while the answers were on their way; it answers the composers it asked about.
async function placeComposers(v, asked = new Set()) {
  for (;;) {
    const due = composersOf("comment", (c) => !asked.has(c) && !knows(c, v));
    if (!due.length) return asked;
    for (const c of due) asked.add(c);
    await Promise.all(due.map((c) => askPlace(c, v)));
  }
}

// Rule 353: what a new anchor names the text it is written on by: the description by the blob of its text as the
// view gave it, and a file of the branch by the commit shown.
function writtenOn(anchor) {
  return !("path" in anchor) ? { blob: S.rv.descriptionBlob } : { commit: anchor.side === "old" ? S.rv.mergeBase : S.rv.head };
}

// The anchor on lines at the text shown, written on it as writtenOn says and on nothing else.
function anchoredAt(anchor, lines) {
  const { commit, blob, ...rest } = anchor;
  return Object.assign(rest, lines, writtenOn(anchor));
}

// Rule 62: a comment whose lines are unchanged at the head shown takes them there, so that a post records that
// head; one whose lines changed keeps the commit and lines it was opened on.
function followLines() {
  for (const c of composersOf("comment", () => true)) {
    const sits = sitting(c);
    if (!sits || !sits.position) continue;
    const at = writtenOn(c.anchor);
    if (Object.keys(at).every((k) => c.anchor[k] === at[k]) && c.anchor.startLine === sits.position.startLine && c.anchor.endLine === sits.position.endLine) continue;
    c.anchor = anchoredAt(c.anchor, sits.position);
    c.places = openedHere(c.anchor);
  }
}

// Only the read shown needs its answers: the next read asks for its own.
function forgetOtherReads() {
  for (const c of composersOf("comment", () => true)) {
    const sits = sitting(c);
    c.places = sits ? new Map([[readingOf(c.anchor, S.rv), sits]]) : new Map();
  }
}

// A composer kept from a draft that went is made after the read is shown, so it waits under the heading for its
// answer; one the read asked about already is not asked twice for it.
function placeTheRest(asked) {
  const v = S.rv;
  const rest = composersOf("comment", (c) => !sitting(c) && !asked.has(c));
  if (!rest.length) return;
  Promise.all(rest.map((c) => askPlace(c, v))).then(() => {
    if (S.rv !== v) return;
    if (rest.some((c) => !knows(c, v))) S.stale = true;
    if (!rest.some(sitting)) return;
    followLines();
    rerender();
  });
}

// A place is no position, so a composer whose lines changed marks no rows.
function marked(c) {
  const sits = c && sitting(c);
  return sits && sits.position ? Object.assign({ side: c.anchor.side }, sits.position) : null;
}

function itemHtml(it) {
  if (it.kind === "thread") return threadHtml(it.t);
  if (it.kind === "draft") return draftThreadHtml(it.d);
  return `<div class="new-wrap">${composerHtml(it.c)}</div>`;
}

function looseHtml(items, caption, hook) {
  return items.length ? `<div class="unplaced" data-cd="${hook}"><div class="unplaced-cap">${caption}</div>${items.map(itemHtml).join("")}</div>` : "";
}

// Rule 122: the threads on a file as a whole stand at the top of its card, or of the read only view of the file, in
// the order they were opened, current or outdated, then the drafted ones, then the comments on the file being written,
// one kept from an editor of a draft that went among them. They stand in one place: in the view while it shows the
// file, so that a field opened in them takes the keys where the reader sees it, and else in the card. inView asks for
// the view's.
const openedAt = (t) => Date.parse(firstEvent(t).at) || 0;
const viewedFile = () => (S.modal === "blob" && S.blob ? S.blob.path : null);
function wholeHtml(path, inView = false) {
  if ((viewedFile() === path) !== inView) return "";
  const threads = S.rv.threads.filter((t) => isWhole(t.anchor) && t.anchor.path === path).sort((a, b) => openedAt(a) - openedAt(b));
  const drafts = S.rv.drafts.filter((d) => d.kind === "thread" && isWhole(d.anchor) && d.anchor.path === path);
  const writing = composersOf("whole", (c) => c.place === path && c.key !== wholeKey(path));
  const c = S.comp.get(wholeKey(path));
  const parts = [...threads.map((t) => threadHtml(t)), ...drafts.map(draftThreadHtml), ...[...writing, ...(c ? [c] : [])].map((x) => `<div class="new-wrap">${composerHtml(x)}</div>`)].join("");
  return parts ? `<div class="whole-items" data-cd="whole-items">${parts}</div>` : "";
}

// Where a thread or a draft is in its file, as its head says it.
const placeLabel = (anchor, at) => (isWhole(anchor) ? `The whole file${anchor.side === "old" ? ", as the merge base has it" : ""}` : locLabel(anchor.side, at.startLine, at.endLine));

// Rule 486: on a finished review, which takes no draft, a draft is deleted, and a drafted reply posted as a message.
function draftTools(id) {
  const remove = `<button type="button" class="btn xs danger" data-act="draft-delete" data-id="${esc(id)}">Delete</button>`;
  if (finished()) {
    const d = draftById(id);
    const post = !d || d.kind !== "reply" ? "" : S.posted.has(id) ? '<span class="draft-posted" data-cd="draft-posted">Posted as a message; the draft stays until you delete it.</span>' : `<button type="button" class="btn xs" data-act="draft-post-now" data-cd="draft-post-now" data-id="${esc(id)}" title="Post its text at once as a message, and then delete the draft">Post as a message</button>`;
    return `<span class="grow"></span>${post}${remove}`;
  }
  return `<span class="grow"></span><button type="button" class="btn xs" data-act="draft-edit" data-id="${esc(id)}">Edit</button>${remove}`;
}

const timeOf = (at) => `<time datetime="${esc(at)}" title="${esc(fmtDate(at))}">${R.relTime(at)}</time>`;
// The time of a message as a link to its address; act is the attribute that dispatches a click on it.
const messageLink = (at, href, act) => `<a class="msg-link" href="${esc(href)}" ${act} data-cd="message-link">${timeOf(at)}</a>`;
function whenHtml(m, o) {
  if (o.draft) return '<span class="lbl lbl-draft">Draft</span>';
  return o.number ? messageLink(m.at, threadUrl(o.thread, o.number), 'data-act="copy-link"') : timeOf(m.at);
}
const numberAttrs = (o) => (o.number ? ` data-number="${o.number}"` : "");
const addressed = (thread, number) => (S.mark && S.mark.thread === thread && S.mark.message === number ? " addressed" : "");

// A thread's messages are numbered from 1 in the order the page shows them, a verdict's summary among them. A message
// that says its number keeps it: the comments of an issue give each its place in the thread's log, so that the
// address of a message of the mirrored thread, which stands in the order of the times, names it whatever arrives.
function messageNumbers(t) {
  const out = new Map();
  (t ? t.events : []).forEach((e, i) => {
    if (e.type === "message" || (e.type === "verdict" && e.summary)) out.set(i, e.number || out.size + 1);
  });
  return out;
}

const copyLinkHtml = (id) => `<button type="button" class="th-copy" data-act="copy-thread-link" data-cd="copy-thread-link" data-thread="${esc(id)}" title="Copy the address of this thread">${I.link}Copy link</button>`;

function msgHtml(m, o) {
  const body = R.renderBody(m.body, o.lines || [], { canApply: o.canApply, applied: o.applied, doc: o.doc, textKey: o.textKey, asCode: o.asCode, assets: true });
  const mi = o.index == null ? "" : ` data-mi="${o.index}"`;
  const mark = o.fresh ? '<span class="lbl lbl-new" data-cd="message-new">New</span>' : "";
  const marked = o.number ? addressed(o.thread, o.number) : "";
  return messageShell(m, { cls: `${o.draft ? " pending" : ""}${o.fresh ? " fresh" : ""}${marked}`, attrs: `${mi}${numberAttrs(o)}`, when: whenHtml(m, o), after: `${mark}${o.tools || ""}`, body });
}

// The shell of a message, on a review and in the comments of an issue or a project: the author's avatar and name, the
// session a message posted for the reviewer came through, its time, and its body. o: cls and attrs, added to the
// message's element; when and after, HTML of its head; body, the HTML of its text.
function messageShell(m, o) {
  return `<div class="msg ${isReviewer(m) ? "human" : "agent"}${o.cls || ""}" data-cd="message"${o.attrs || ""}>${avatar(m)}<div class="msg-main"><div class="msg-head"><span class="who" data-cd="person" data-name="${esc(m.author)}">${esc(m.author)}</span>${throughTag(m)}${agentTag(m)}${o.when}${o.after || ""}</div><div class="msg-body prose">${o.body}</div></div></div>`;
}

// Rule 358: the place among the thread's messages of the one an apply names, by its id, or by its place for an apply
// of before 1.5.0.
const messagePlace = (t, named) => (typeof named === "number" ? named : messagesOf(t).findIndex((m) => m.id === named));

// t, the thread, names the message of an apply.
function stateEventHtml(e, t) {
  const what = { resolve: "resolved the thread", reopen: "reopened the thread", apply: `applied the suggestion of message ${e.type === "apply" ? messagePlace(t, e.message) + 1 : ""} as a pending edit` }[e.type];
  return `<div class="th-event">${e.type === "reopen" ? I.comment : I.check}<span><b>${esc(e.author)}</b> ${what}</span><time datetime="${esc(e.at)}" title="${esc(fmtDate(e.at))}">${R.relTime(e.at)}</time></div>`;
}

const lineRows = (lines, first) => lines.map((text, i) => `<div class="od-line"><span class="od-n">${first + i}</span><span class="od-t">${esc(text) || " "}</span></div>`).join("");

function outdatedHtml(t) {
  const a = t.anchor;
  if (isWhole(a)) {
    const why = a.side === "old" ? "The merge base has moved, or the head holds the file again." : "The head of the branch holds no file at this path any more.";
    return `<div class="od-src" data-cd="written-on"><div class="od-cap">Written on the whole file at <code>${esc(short(a.commit))}</code>. ${why}</div></div>`;
  }
  const rows = lineRows(firstEvent(t).lines || [], a.startLine);
  const what = a.side === "old" ? "The merge base has moved, or the branch no longer removes them." : "They have changed since.";
  return `<div class="od-src" data-cd="written-on"><div class="od-cap">Written on ${a.side === "old" ? "old " : ""}${lineWords(a.startLine, a.endLine)} at <code>${esc(short(a.commit || a.blob))}</code>. ${what}</div>${rows}</div>`;
}

// A suggestion is applied from a message holding exactly one, on a file's new side lines that are current; the
// server finds the suggestion the same way. An apply names its message by the message's id, rule 358, and one of
// before, which carries none, by its place.
function applyState(t, index, body, id) {
  const names = (named) => named === index || (id != null && named === id);
  if (t.events.some((e) => e.type === "apply" && names(e.message))) return "applied";
  const fits = !finished() && t.anchor && "path" in t.anchor && !isWhole(t.anchor) && t.anchor.side === "new" && t.position;
  const found = R.parseBody(body).filter((seg) => seg.kind === "suggestion");
  const anchored = firstEvent(t).lines || [];
  const changes = found.length === 1 && (found[0].lines.length !== anchored.length || found[0].lines.some((line, i) => line !== anchored[i]));
  return fits && changes && !draftsOn(t.id, ["apply"]).some((d) => names(d.message)) ? "open" : null;
}

// A thread that is still current and has no card, as while the review has no changes to show, has no code above it,
// so it shows the lines it is on.
function onLinesHtml(t) {
  const rows = lineRows(firstEvent(t).lines || [], (t.place || t.anchor).startLine);
  return rows && `<div class="od-src current" data-cd="on-lines">${rows}</div>`;
}

function freshIn(t) {
  const cut = t.events.length - (t.newEvents || 0);
  return new Set(t.events.map((e, i) => (i >= cut && e.role === "agent" ? i : -1)).filter((i) => i >= 0));
}
const newDot = '<span class="tdot" data-cd="thread-new" title="New since you last looked"></span>';
const newSince = () => (S.seenBefore ? "New since you last looked" : "New: you have not opened this review here before");

// The head of a thread that folds, on a review and in the comments of an issue or a project: a button whose arrow
// says whether the thread is unfolded, before inner, which says where it is and its labels; folded, it adds the
// author and the words of the first message and how many messages it holds, each called noun. attrs dispatch it.
function foldHead(t, open, attrs, inner, noun = "message") {
  const first = messagesOf(t)[0];
  const sum = open || !first ? "" : `<span class="th-sum"><b>${esc(first.author)}</b> ${throughTag(first)} ${esc(excerpt(first.body))}</span><span class="th-n">${plural(messagesOf(t).length, noun)}</span>`;
  return `<button type="button" class="th-head" ${attrs} aria-expanded="${open}">${open ? I.down : I.right}${inner}${sum}</button>`;
}

function threadHtml(t, bare = false) {
  const resolved = t.state === "resolved";
  const fresh = freshIn(t);
  const open = S.threadOpen.has(t.id) ? S.threadOpen.get(t.id) : !resolved;
  const replies = draftsOn(t.id, ["reply"]);
  const pendingState = draftsOn(t.id, ["resolve", "reopen", "apply"]);
  const lines = firstEvent(t).lines || [];
  const at = t.place || t.anchor;
  const labels = [];
  if (t.outdated) labels.push('<span class="lbl lbl-outdated">Outdated</span>');
  if (resolved) labels.push(`<span class="lbl lbl-resolved">${I.check}Resolved</span>`);
  if (replies.length) labels.push(`<span class="lbl lbl-draft">${plural(replies.length, "draft reply", "draft replies")}</span>`);
  for (const d of pendingState) labels.push(`<span class="lbl lbl-draft">${{ resolve: "Resolve", reopen: "Reopen", apply: "Apply" }[d.kind]} drafted</span>`);
  if (t.events.some((e) => e.type === "apply")) labels.push(`<span class="lbl lbl-applied">${I.check}Suggestion applied</span>`);
  const whole = isWhole(t.anchor);
  const head = foldHead(t, open, `data-act="toggle-thread" data-id="${t.id}"`, `${fresh.size ? newDot : ""}<span class="th-loc" data-cd="thread-lines">${placeLabel(t.anchor, at)}</span>${labels.join("")}`);
  const attrs = `data-cd="thread" data-thread="${t.id}"${t.place ? ` data-line="${t.place.endLine}"` : ""}${whole ? ' data-whole="true"' : ""}${t.outdated ? ' data-outdated="true"' : ""}${staysOpen(t) ? " data-nav-thread" : ""} id="thread-${t.id}"`;
  const cls = `thread${whole ? " whole" : ""}${resolved ? " resolved" : ""}${t.outdated ? " outdated" : ""}${open ? "" : " collapsed"}${fresh.size ? " has-news" : ""}${addressed(t.id, null)}`;
  if (!open) return `<div class="${cls}" ${attrs}>${head}${copyLinkHtml(t.id)}</div>`;
  let index = -1;
  const numbers = messageNumbers(t);
  const events = t.events
    .map((e, i) => {
      if (e.type !== "message") return ["resolve", "reopen", "apply"].includes(e.type) ? stateEventHtml(e, t) : "";
      index += 1;
      const state = applyState(t, index, e.body, e.id);
      return msgHtml(e, { lines, index, canApply: state === "open", applied: state === "applied", asCode: whole, doc: docOf(t.anchor), fresh: fresh.has(i), thread: t.id, number: numbers.get(i), textKey: ["msg", t.id, i] });
    })
    .join("");
  const drafted = replies
    .map((d) => {
      const c = S.comp.get(`draft:${d.id}`);
      if (c) return `<div class="msg-edit">${composerHtml(c)}</div>`;
      return msgHtml(mine({ body: d.body }), { lines, draft: true, asCode: whole, tools: draftTools(d.id), doc: docOf(t.anchor), textKey: ["draft", d.id] });
    })
    .join("");
  const pendingWhat = (d) => (d.kind === "apply" ? `Applies the suggestion of message ${messagePlace(t, d.message) + 1} as a pending edit` : `${d.kind === "resolve" ? "Resolves" : "Reopens"} the thread`);
  const drafts = pendingState
    .map((d) => `<div class="th-event pending" data-cd="draft-state" data-draft="${esc(d.id)}"><span class="lbl lbl-draft">Draft</span><span>${pendingWhat(d)} when you post</span><span class="grow"></span><button type="button" class="btn xs danger" data-act="draft-delete" data-id="${esc(d.id)}">Delete</button></div>`)
    .join("");
  const rc = S.comp.get(`reply:${t.id}`);
  const kept = composersOf("reply", (c) => c.thread === t.id && c !== rc)
    .map((c) => `<div class="msg-edit">${composerHtml(c)}</div>`)
    .join("");
  const reply = rc ? composerHtml(rc) : `<button type="button" class="reply-fake" data-act="open-reply" data-id="${t.id}">Write a reply</button>`;
  const toggle = finished() || draftsOn(t.id, ["resolve", "reopen"]).length ? "" : `<button type="button" class="btn" data-act="${resolved ? "reopen" : "resolve"}" data-id="${t.id}">${resolved ? "Reopen" : "Resolve"}</button>`;
  return `<div class="${cls}" ${attrs}>${head}${copyLinkHtml(t.id)}${t.outdated ? outdatedHtml(t) : bare && !whole ? onLinesHtml(t) : ""}<div class="th-msgs">${events}${drafted}${drafts}${kept}</div><div class="th-foot${rc ? " has-cmp" : ""}">${reply}${toggle}</div></div>`;
}

// The anchor and lines a draft's suggestions replace: a drafted thread's own while it is current, and a drafted
// reply's thread's, as for a reply not drafted.
function draftContext(d) {
  if (d.kind === "thread" && isWhole(d.anchor)) return { anchor: d.anchor, lines: [] };
  if (d.kind === "thread") return readable(d) ? { anchor: Object.assign({}, d.anchor, d.position), lines: R.anchorLines(textOf(docOf(d.anchor), d.anchor.side), d.position) } : { anchor: d.anchor, lines: d.lines || [] };
  const t = threadById(d.thread);
  return t && t.anchor && t.position ? { anchor: Object.assign({}, t.anchor, t.position), lines: firstEvent(t).lines || [] } : { anchor: null, lines: [] };
}

function draftThreadHtml(d) {
  const c = S.comp.get(`draft:${d.id}`);
  const whole = isWhole(d.anchor);
  const at = d.place || d.anchor;
  const gone = whole ? `New thread on the whole file at <code>${esc(short(d.anchor.commit))}</code>, which is not where it was any more` : `New thread on ${lineWords(d.anchor.startLine, d.anchor.endLine)} at <code>${esc(short(d.anchor.commit || d.anchor.blob))}</code>, which have changed since`;
  const note = d.position ? "New thread, held until you post" : gone;
  const head = `<div class="th-head static"><span class="th-loc">${placeLabel(d.anchor, at)}</span><span class="lbl lbl-draft">Draft</span><span class="th-note">${note}</span></div>`;
  const lines = draftContext(d).lines;
  const body = c ? `<div class="msg-edit">${composerHtml(c)}</div>` : `<div class="th-msgs">${msgHtml(mine({ body: d.body }), { lines, draft: true, asCode: whole, tools: draftTools(d.id), doc: docOf(d.anchor), textKey: ["draft", d.id] })}</div>`;
  return `<div class="thread draft${whole ? " whole" : ""}" data-cd="draft" data-draft="${esc(d.id)}"${whole ? ' data-whole="true"' : ""} data-nav-thread>${head}${body}</div>`;
}

const SUBMIT = {
  comment: ["Save draft", "Comment"],
  whole: ["Save draft", "Comment"],
  reply: ["Save draft reply", "Reply"],
  conv: ["Save draft", "Comment"],
};
// A composer that starts a thread: on lines, or on a file as a whole.
const starts = (c) => c.kind === "comment" || c.kind === "whole";
const MARK = "needs-input";
const MARK_LABEL = "Comment and mark not ready";

// Rule 85: the mark needs input is offered where it ends something, on an approved or a ready review.
const canMark = () => !finished() && (S.rv.status === "approved" || S.rv.status === "ready");
// A composer that posts at once can carry the mark; one that saves a draft, or edits one, cannot.
const offersMark = (c) => canMark() && modeNow() === "direct" && c.kind in SUBMIT;

function submitLabel(c) {
  if (c.sending) return "Sending";
  if (c.kind === "draft") return "Update draft";
  return SUBMIT[c.kind][modeNow() === "scratch" ? 0 : 1];
}
function hintFor(c) {
  if (c.kind === "draft") return "Still a draft until Post all.";
  if (finished()) return starts(c) ? `The review is ${S.rv.review.state} and takes no new threads; copy the text or cancel.` : `The review is ${S.rv.review.state}: messages post at once.`;
  return S.mode === "scratch" ? "Scratch mode: kept as a draft until Post all." : "Direct mode: posts at once.";
}
function placeholderFor(c) {
  if (c.kind === "reply") return "Write a reply";
  if (c.kind === "conv") return "Add to the conversation";
  if (c.kind === "summary") return "Sum up the review (optional)";
  return "Leave a comment";
}

// The lines a suggestion replaces: those of a new side anchor at the head the page shows, on an open review.
function suggestLines(c) {
  return !finished() && c.anchor && c.anchor.side === "new" && c.lines && c.lines.length ? c.lines : null;
}

function quoteHtml(c) {
  const a = c.anchor;
  if (c.kind === "whole") return `<div class="cmp-ctx">${esc(placeLabel(a))} at <code>${esc(short(a.commit))}</code></div>`;
  const rows = lineRows(c.lines, a.startLine);
  return `<div class="cmp-ctx">${c.place == null ? "Description, " : ""}${locLabel(a.side, a.startLine, a.endLine)} at <code>${esc(short(a.commit || a.blob))}</code></div><div class="od-src cmp-quote">${rows}</div>`;
}

// The file a comment's thread is on, whose folder the comment's relative links start from.
function commentDoc(c) {
  if (starts(c)) return c.place;
  const d = c.draft && draftById(c.draft);
  if (d && d.kind === "thread") return docOf(d.anchor);
  const t = threadById(c.thread || (d && d.thread));
  return t ? docOf(t.anchor) : null;
}

// Rule 81: the python or sql block of a Markdown text, the description or a Markdown file, that an anchor's lines
// are, or lie in, at their position at the head shown; else null, also when they have no position there. Removed
// lines are the merge base's code, not the author's, so only the branch's side offers a copy, as for a suggestion.
function codeAt(anchor, position) {
  const place = docOf(anchor);
  const f = place == null ? null : fileOf(place);
  if (!position || anchor.side !== "new" || (place != null && (!f || f.language !== "markdown"))) return null;
  const text = textOf(place, "new");
  return text == null ? null : R.codeBlockAt(text, position.startLine, position.endLine);
}

function codeOn(c) {
  if (c.kind === "comment") return codeAt(c.anchor, marked(c));
  const d = c.kind === "draft" ? draftById(c.draft) : null;
  return d && d.kind === "thread" ? codeAt(d.anchor, d.position) : null;
}

const holdsRuns = (text) => R.readRunBlocks(text).length > 0;
// Rule 81: a block marked run in a suggestion runs no more than the rest of the suggestion does.
const suggestsRun = (text) => R.parseBody(text).some((s) => s.kind === "suggestion" && holdsRuns(s.lines.join("\n")));
const RUN_HINT = "<kbd>Shift</kbd> <kbd>Enter</kbd> in Write runs the block the caret is in.";

function composerHtml(c) {
  const k = esc(c.key);
  const tab = (id, label) => `<button type="button" class="cmp-tab${c.tab === id ? " on" : ""}" data-act="cmp-tab" data-key="${k}" data-tab="${id}">${label}</button>`;
  const suggest = suggestLines(c) ? `<button type="button" class="btn xs ghost" data-act="cmp-suggest" data-key="${k}" title="Insert a suggestion block with the anchored lines">${I.suggest}Suggest change</button>` : "";
  const code = codeOn(c);
  const copy = code ? `<button type="button" class="btn xs ghost" data-act="cmp-copy-code" data-cd="run-this-code" data-key="${k}" title="Put a copy of the block's code into the comment as a block that runs, with the caret in it, for Shift Enter; what you comment on does not change">${I.play}Run this code</button>` : "";
  const ctx = starts(c) ? quoteHtml(c) : "";
  const rows = Math.min(Math.max(c.text.split("\n").length + 1, c.kind === "summary" ? 4 : 5), 16);
  const preview = c.text.trim() ? R.renderBody(c.text, suggestLines(c) || [], { doc: commentDoc(c), newTab: true, textKey: ["comp", c.key], assets: true }) : '<p class="muted">Nothing to preview.</p>';
  const attaching = c.tab === "write" && attachable(c);
  const area = c.tab === "preview" ? `<div class="cmp-preview prose">${preview}</div>` : `<textarea class="cmp-text" data-key="${k}"${attaching ? ` data-attach="reviews/${esc(S.name)}"` : ""} rows="${rows}" placeholder="${placeholderFor(c)}">${esc(c.text)}</textarea>`;
  const attach = attaching ? attachButton(`reviews/${S.name}`, `data-act="attach" data-key="${k}"`, "btn") : "";
  const runsNot = `<p class="cmp-note" data-cd="suggestion-runs-not"${suggestsRun(c.text) ? "" : " hidden"}>A suggestion is a change of lines and never runs, also when a block in it is marked run. ${code ? "Run this code puts a copy of the code into the comment, where Shift Enter runs it." : "To run code, write it in a block of its own outside the suggestion."}</p>`;
  const cancel = `<button type="button" class="btn" data-act="cmp-cancel" data-key="${k}"${c.key === "conv" && !c.text ? " hidden" : ""}>${c.key === "conv" ? "Clear" : "Cancel"}</button>`;
  const hidden = holdsRuns(c.text) ? "" : " hidden";
  const foot =
    c.kind === "summary"
      ? attach
        ? `<div class="cmp-foot">${attach}<span class="cmp-run-hint" data-cd="run-hint"${hidden}>${RUN_HINT}</span></div>`
        : `<div class="cmp-foot cmp-run-hint" data-cd="run-hint"${hidden}>${RUN_HINT}</div>`
      : `<div class="cmp-foot">${attach}<span class="cmp-hints"><span class="cmp-hint">${hintFor(c)}</span><span class="cmp-run-hint" data-cd="run-hint"${hidden}>${RUN_HINT}</span></span><span class="grow"></span>${cancel}${markHtml(c)}<button type="button" class="btn primary" data-act="cmp-submit" data-cd="composer-submit" data-key="${k}"${canSubmit(c) ? "" : " disabled"}>${submitLabel(c)}</button></div>`;
  const scratch = modeNow() === "scratch" || c.kind === "draft" ? " scratch" : "";
  const block = (kind, label) => `<button type="button" class="btn xs ghost" data-act="cmp-block" data-kind="${kind}" data-key="${k}" data-cd="insert-${kind}" title="Put an empty ${label} block that runs into the text; Shift Enter in it runs it">${I.plus}${label}</button>`;
  const blocks = `<span class="cmp-blocks"><span class="muted">Code that runs:</span>${block("sql", "SQL")}${block("python", "Python")}</span>`;
  const strip = c.tab === "write" ? `<div class="cd-run-strip" data-cd="run-strip" data-key="${k}">${stripHtml(c.key)}</div>` : "";
  // Rule 488: a composer on its way says so through every redraw, and a refusal stands in it beside the text it kept.
  const sending = c.sending ? ' data-state="sending" aria-busy="true"' : "";
  const error = c.error ? `<p class="notice fail cmp-error" data-cd="composer-error">${esc(c.error)}</p>` : "";
  return `<div class="composer kind-${c.kind}${scratch}" data-cd="composer" data-key="${k}"${sending}><div class="cmp-tabs">${tab("write", "Write")}${tab("preview", "Preview")}<span class="grow"></span><span class="cmp-tools">${blocks}${copy}${suggest}</span></div>${ctx}${error}${area}${runsNot}${strip}${foot}</div>`;
}

const canSubmit = (c) => !c.sending && !!c.text.trim() && !(finished() && starts(c)) && !uploadingIn(c.text);
// Rule 304: a box offers Attach while what it holds can still be posted, as canSubmit and Post all say.
const attachable = (c) => !(finished() && (starts(c) || c.kind === "summary"));

function markHtml(c) {
  if (!offersMark(c)) return "";
  return `<button type="button" class="btn" data-act="cmp-mark" data-cd="composer-mark" data-key="${esc(c.key)}" title="Post it at once and mark that the review needs input: it ends the approval"${canSubmit(c) ? "" : " disabled"}>${MARK_LABEL}</button>`;
}

// A submit button is disabled while its text is on its way, so that a click then is not lost without a word.
function syncButtons(c) {
  for (const btn of document.querySelectorAll(`[data-act="cmp-submit"][data-key="${cssEsc(c.key)}"], [data-act="cmp-mark"][data-key="${cssEsc(c.key)}"], [data-act="editor-save"][data-key="${cssEsc(c.key)}"]`)) {
    btn.disabled = btn.dataset.act === "editor-save" ? !canSave(c) : !canSubmit(c);
    if (btn.dataset.act === "cmp-submit") btn.textContent = submitLabel(c);
  }
  for (const el of document.querySelectorAll(`.composer[data-key="${cssEsc(c.key)}"]`)) {
    if (c.sending) {
      el.dataset.state = "sending";
      el.setAttribute("aria-busy", "true");
    } else {
      delete el.dataset.state;
      el.removeAttribute("aria-busy");
    }
    const error = el.querySelector("[data-cd=composer-error]");
    if (error && !c.error) error.remove();
  }
}

function composer(key, init) {
  if (!S.comp.has(key)) S.comp.set(key, Object.assign({ key, text: "", tab: "write" }, init));
  return S.comp.get(key);
}

const DRAFT_KIND = { thread: "New thread", resolve: "Resolve", reopen: "Reopen", apply: "Apply suggestion", edit: "Edit", withdraw: "Withdraw edit", describe: "Description" };
function draftWhere(d) {
  if (d.kind === "withdraw") return (S.rv.edits.find((e) => e.id === d.edit) || { path: d.edit }).path;
  if (d.kind === "thread") return `${d.anchor.path == null ? "Description" : baseName(d.anchor.path)}, ${isWhole(d.anchor) ? "the whole file" : lineWords(d.anchor.startLine, d.anchor.endLine)}`;
  if (d.kind === "edit") return d.path;
  if (d.kind === "describe") return "Description";
  if (d.thread === CONVERSATION) return "Conversation";
  const t = threadById(d.thread);
  return t && t.anchor ? threadWhere(t) : d.thread;
}

function threadWhere(t) {
  const at = t.position || t.anchor;
  return `${t.anchor.path == null ? "Description" : baseName(t.anchor.path)}, ${t.outdated ? "outdated" : isWhole(t.anchor) ? "the whole file" : lineWords(at.startLine, at.endLine)}`;
}

// A thread is unresolved as the review will be once the drafts are posted, for Approve and for j and k: rules 54
// and 55.
const draftedOn = (t, kind) => S.rv.drafts.some((d) => d.kind === kind && d.thread === t.id);
const staysOpen = (t) => t.id !== CONVERSATION && (t.state === "open" ? !draftedOn(t, "resolve") : draftedOn(t, "reopen"));
function unresolvedItems() {
  const threads = S.rv.threads.filter(staysOpen).map((t) => ({ id: t.id, hook: `data-thread="${esc(t.id)}"`, where: threadWhere(t), body: (messagesOf(t).pop() || {}).body }));
  const drafted = S.rv.drafts.filter((d) => d.kind === "thread").map((d) => ({ id: d.id, hook: `data-draft="${esc(d.id)}"`, where: draftWhere(d), body: d.body }));
  return [...threads, ...drafted];
}

// Post all writes the drafts as saved, so a draft open in an editor with changes not saved holds it back.
function unsavedDrafts() {
  return Array.from(S.comp.values()).filter((c) => {
    const d = c.draft && draftById(c.draft);
    return d && c.text !== (d.kind === "edit" || d.kind === "describe" ? d.text : d.body);
  });
}

// A choice of the mark that the review stopped offering becomes Comment for good, so that a later approval does not
// bring it back to end that approval.
function forgetMark() {
  if (S.verdict === MARK && !canMark()) S.verdict = "comment";
}

function canPost() {
  const c = S.comp.get("summary");
  return !finished() && !S.posting && !unsavedDrafts().length && !(c && uploadingIn(c.text)) && (S.rv.drafts.length > 0 || S.verdict === "approve" || !!(c && c.text.trim()));
}

// A dialog left open while the review was finished elsewhere keeps what was typed in it, to be copied.
const endedHtml = (hook, what) => (finished() ? `<p class="notice" data-cd="${hook}">The review is ${esc(S.rv.review.state)} now and takes no ${what}; what you typed here stays to be copied.</p>` : "");

function postModalHtml() {
  const drafts = S.rv.drafts;
  const list = drafts
    .map((d) => {
      const kind = d.kind === "reply" ? (d.thread === CONVERSATION ? "Comment" : "Reply") : DRAFT_KIND[d.kind] || d.kind;
      return `<li><span class="pl-kind">${esc(kind)}</span><span class="pl-where">${esc(draftWhere(d))}</span><span class="pl-ex">${esc(excerpt(d.body || d.text || "", 70))}</span>${heldHtml(d)}</li>`;
    })
    .join("");
  const n = drafts.length;
  const unsaved = unsavedDrafts().map((c) => draftWhere(draftById(c.draft)));
  const held = unsaved.length ? `<p class="notice" data-cd="post-held">Update or cancel the draft you are editing first: ${esc(unsaved.join(", "))}.</p>` : "";
  const intro = `${endedHtml("post-finished", "Post all")}${held}<p class="muted">${n ? `${plural(n, "draft")} will post together, in one commit:` : "No drafts. You can still post a summary or approve."}</p>`;
  // Rule 463: Approve is off while the view says an approval would be refused, and a choice of it made before becomes
  // Comment, so that what posts is what the dialog shows.
  const refused = S.rv.refusals ? S.rv.refusals.approve : null;
  if (refused && S.verdict === "approve") S.verdict = "comment";
  const verdict = (v, title, text, off) => `<button type="button" class="verdict${S.verdict === v ? " on" : ""}${off ? " off" : ""}" role="radio" aria-checked="${S.verdict === v}"${off ? ' aria-disabled="true"' : ""} data-act="verdict" data-val="${v}" data-cd="verdict" data-verdict="${v}"><span class="radio"></span><span><b>${title}</b><span class="muted">${text}</span></span></button>`;
  const marking = canMark() ? verdict(MARK, MARK_LABEL, "Post them and the summary, and mark that the review needs input.") : "";
  const waits = refused ? `<p class="notice refused" data-cd="verdict-refused">${IC.alert}<span>Approve waits: ${esc(refused)}.</span></p>` : "";
  const c = composer("summary", { kind: "summary" });
  const open = S.verdict === "approve" ? unresolvedItems() : [];
  const links = open.map((x) => `<li><button type="button" class="link pl-where" data-act="post-goto-thread" data-cd="unresolved-thread" ${x.hook} title="Close the dialog and show the thread">${esc(x.where)}</button><span class="pl-ex">${esc(excerpt(x.body, 70))}</span></li>`).join("");
  const ask = open.length ? `<div class="notice ask" data-cd="unresolved"><p>${open.length === 1 ? "1 thread is" : `${open.length} threads are`} not resolved. Approve anyway, or look at them first:</p><ul class="post-list">${links}</ul></div>` : "";
  // Rules 474 and 481: a refusal keeps the dialog open with the server's words, and one for a drafted description
  // that met another change in the same lines offers its mending instead.
  const mend = S.postError && S.postConflict ? `<div class="notice post-conflict" data-cd="post-conflict"><span>The description changed since you drafted yours, in the same lines. Mend your draft, then post.</span><button type="button" class="btn xs" data-act="post-mend" data-cd="post-mend" title="Close the dialog and open your drafted description with both changes marked">Mend the description</button></div>` : "";
  const unread = S.postError && (S.stale || S.postRefused) && !S.postConflict ? `<p class="notice fail" data-cd="post-error">${esc(S.postError)}</p>` : "";
  const sending = S.posting ? ' data-state="sending"' : "";
  return `<div class="modal-back" data-act="modal-bg"><div class="modal" role="dialog" aria-modal="true" aria-label="Post your review"${sending}><header class="modal-head"><h2>Post your review</h2><button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header><div class="modal-body">${intro}${n ? `<ul class="post-list">${list}</ul>` : ""}<div class="fld">Summary <span class="muted">optional</span></div>${composerHtml(c)}<div class="fld">Verdict</div><div class="verdicts" role="radiogroup">${verdict("comment", "Comment", "Post the drafts and the summary, no verdict.")}${verdict("approve", "Approve", "Post them and approve the branch.", !!refused)}${marking}</div>${waits}${ask}${mend}${unread}</div><footer class="modal-foot"><button type="button" class="btn" data-act="modal-close">Cancel</button><button type="button" class="btn primary" data-act="post-submit" data-cd="post-confirm"${sending}${canPost() ? "" : " disabled"}>${postLabel()}</button></footer></div></div>`;
}

const postLabel = () => (S.posting ? "Sending" : S.verdict === "approve" && unresolvedItems().length ? "Approve anyway" : "Post review");

// Rule 488: Post all says Sending while it is on its way, drawn in place, so that the summary keeps its caret.
function drawPosting() {
  const post = document.querySelector('[data-act="post-submit"]');
  if (!post) return;
  for (const el of [post, post.closest(".modal")].filter(Boolean)) {
    if (S.posting) el.dataset.state = "sending";
    else delete el.dataset.state;
  }
  post.textContent = postLabel();
  post.disabled = !canPost();
}

// An editor whose draft went (posted or dropped, here or in another tab) keeps the text it holds: an editor of a
// whole text then saves it as a new action, and an editor of a drafted message turns into a composer of a new one,
// a composer of its own beside any composer already open in the same place.
function reconcile() {
  for (const [key, c] of Array.from(S.comp)) {
    if (!c.draft) continue;
    if (draftById(c.draft)) {
      if (c.kind === "draft") Object.assign(c, readable(draftById(c.draft)) ? seen(draftById(c.draft)) : { origin: draftById(c.draft) });
      continue;
    }
    const d = c.origin;
    if (c.kind !== "draft" && c.text !== c.base) c.draft = null;
    else if (c.kind !== "draft" || !d || c.text === d.body) {
      closeText(JSON.stringify(["comp", key]));
      S.comp.delete(key);
      if (S.modal === key) S.modal = null;
    }
    else {
      closeText(JSON.stringify(["comp", key]));
      S.comp.delete(key);
      const kept = `kept:${d.id}`;
      const fresh = { key: kept, text: c.text, tab: "write" };
      if (d.kind === "thread" && isWhole(d.anchor)) S.comp.set(kept, Object.assign(fresh, { kind: "whole", place: d.anchor.path, anchor: d.anchor }));
      else if (d.kind === "thread") S.comp.set(kept, Object.assign(fresh, { kind: "comment" }, anchorNow(c)));
      else S.comp.set(kept, Object.assign(fresh, { kind: d.thread === CONVERSATION ? "conv" : "reply", thread: d.thread, anchor: c.anchor, lines: c.lines }));
    }
  }
}

const shownAt = () => `${S.rv.head} ${S.rv.mergeBase} ${S.rv.version}`;

// A drafted thread that sits nowhere now, or on a file the diff no longer holds, as after a change of base, has no
// lines to read, so an editor of it keeps the lines it read last, with the head, merge base and version it read
// them at.
const readable = (d) => d.kind !== "thread" || isWhole(d.anchor) || (!!d.position && textOf(docOf(d.anchor), d.anchor.side) != null);

// An editor of a drafted message knows its draft as last seen: what it says, where it sat, on which lines, and the
// head, merge base and version that place was worked out at.
function seen(d) {
  const lines = d.kind !== "thread" || isWhole(d.anchor) ? [] : readable(d) ? R.anchorLines(textOf(docOf(d.anchor), d.anchor.side), d.position) : d.lines || [];
  return { origin: d, originAt: shownAt(), originLines: lines };
}

// A drafted thread seen current at the head, merge base and version the page still shows is anchored where it sat,
// as a comment started there would be; otherwise it keeps the anchor it was written on, which the server moves
// with its lines or refuses as outdated.
function anchorNow(c) {
  const d = c.origin;
  const place = docOf(d.anchor);
  if (!d.position || c.originAt !== shownAt()) return { place, anchor: d.anchor, lines: c.originLines, places: new Map() };
  const anchor = anchoredAt(d.anchor, d.position);
  return { place, anchor, lines: c.originLines, places: openedHere(anchor) };
}

// A composer of a new message sent while its text grew keeps what was typed meanwhile; an editor of a draft, which
// replaces the draft whole, keeps its whole latest text.
function submitComposer(key, withMark = false) {
  const c = S.comp.get(key);
  if (c && (c.kind === "file" || c.kind === "desc")) {
    saveEditor(key);
    return;
  }
  const d = c && c.kind === "draft" ? draftById(c.draft) : null;
  if (!c || !canSubmit(c) || (c.kind === "draft" && !d)) return;
  c.sending = true;
  c.error = null;
  const stopped = abandonRuns(JSON.stringify(["comp", key]));
  syncButtons(c);
  const body = c.text;
  const mode = modeNow();
  let run;
  if (d) {
    const fields = Object.assign({}, d, { body });
    delete fields.id;
    delete fields.at;
    delete fields.position;
    delete fields.place;
    delete fields.lines;
    run = () => send("PUT", `/drafts/${encodeURIComponent(d.id)}`, fields);
  } else {
    const mark = withMark ? { needsInput: true } : {};
    if (starts(c)) run = () => act(Object.assign({ kind: "thread", anchor: c.anchor, body }, mark), mode);
    else run = () => act(Object.assign({ kind: "reply", thread: c.thread, body }, mark), mode);
  }
  // Rule 488: the draw that shows the write ends the composer's busy state, and a refusal stays in the composer.
  write(
    run,
    () => {
      c.sending = false;
      if (stopped) toast(STOPPED_BY_SAVE);
      if (S.comp.get(key) !== c || (d && c.text !== body)) return;
      if (c.text.startsWith(body) && c.text !== body) c.text = c.text.slice(body.length);
      else if (c.text !== body) return;
      else if (key === "conv") {
        c.text = "";
        c.tab = "write";
      } else S.comp.delete(key);
      if (mode === "scratch" && !d && !stopped) toast("Saved as a draft until Post all.");
    },
    {
      refused: (err) => {
        c.sending = false;
        if (S.comp.get(key) !== c || !document.querySelector(`.composer[data-key="${cssEsc(key)}"]`)) return false;
        c.error = err.message;
        return true;
      },
    },
  ).finally(() => {
    c.sending = false;
    syncButtons(c);
  });
}

function openNewComment(place, anchor) {
  const key = newKey(place);
  const prev = S.comp.get(key);
  const lines = R.anchorLines(textOf(place, anchor.side) || "", anchor);
  S.comp.set(key, { key, kind: "comment", place, anchor, lines, places: openedHere(anchor), text: prev ? prev.text : "", tab: "write" });
  refreshPlace(place);
  focusComposer(key);
}

// Rule 122: a comment on a file as a whole, on the head's file or, for a file the branch deletes, on the merge base's;
// it opens at the top of the file's card, or in the read only view of the file when that shows it.
function openWholeComment(path) {
  const f = fileOf(path);
  const old = !!f && f.status === "D";
  const blob = S.modal === "blob" && S.blob && S.blob.path === path ? S.blob : null;
  const head = blob && blob.data && blob.data.head ? blob.data.head : S.rv.head;
  const key = wholeKey(path);
  const prev = S.comp.get(key);
  S.comp.set(key, { key, kind: "whole", place: path, anchor: { path, side: old ? "old" : "new", commit: old ? S.rv.mergeBase : head }, text: prev ? prev.text : "", tab: "write" });
  S.fileClosed.delete(path);
  refreshPlace(path);
  focusComposer(key);
}

function insertSuggestion(key) {
  const c = S.comp.get(key);
  const lines = c && suggestLines(c);
  if (!lines) return;
  const block = R.suggestionBlock(lines);
  const ta = document.querySelector(`textarea[data-key="${cssEsc(key)}"]`);
  const at = ta ? ta.selectionStart : c.text.length;
  const before = c.text.slice(0, at);
  const lead = before && !before.endsWith("\n") ? "\n" : "";
  c.text = before + lead + block + c.text.slice(ta ? ta.selectionEnd : at);
  c.tab = "write";
  replaceComposer(key);
  const caret = before.length + lead.length + block.indexOf("\n") + 1;
  focusComposer(key, { start: caret, end: caret });
}

// Rule 81: Run this code puts the code into the comment once, after what it says and outside a fence it leaves open,
// and a copy that stands there already takes the caret instead.
function copyCode(key) {
  const c = S.comp.get(key);
  const code = c && codeOn(c);
  if (!code) return;
  const block = R.runBlockText(code.kind, null, code.code);
  const read = R.readRunBlocks(block)[0];
  const there = R.readRunBlocks(c.text).find((b) => !b.name && b.kind === read.kind && b.code === read.code);
  let caret;
  if (there) caret = c.text.split("\n").slice(0, there.lines[0]).join("\n").length + 1;
  else {
    const open = R.fenceLeftOpen(c.text);
    const before = open ? `${c.text}${c.text.endsWith("\n") ? "" : "\n"}${open}\n` : c.text;
    const lead = !before || before.endsWith("\n\n") ? "" : before.endsWith("\n") ? "\n" : "\n\n";
    caret = before.length + lead.length + block.indexOf("\n") + 1;
    c.text = before + lead + block;
  }
  c.tab = "write";
  replaceComposer(key);
  focusComposer(key, { start: caret, end: caret });
  const ta = document.querySelector(`textarea[data-key="${cssEsc(key)}"]`);
  if (ta) syncSubmit(ta, c);
}

function replaceComposer(key) {
  const c = S.comp.get(key);
  const el = document.querySelector(`.composer[data-key="${cssEsc(key)}"]`);
  if (c && el) el.outerHTML = composerHtml(c);
}

// Rule 303: the composer or editor whose text holds an upload's placeholder while its field is not drawn, as in the
// Preview tab or a dialog closed, takes put's text and is drawn again; answers whether one held it.
function tookUpload(placeholder, put) {
  const c = Array.from(S.comp.values()).find((x) => typeof x.text === "string" && x.text.includes(placeholder));
  if (!c) return false;
  c.text = put(c.text);
  replaceComposer(c.key);
  syncButtons(c);
  const post = document.querySelector('[data-act="post-submit"]');
  if (post) post.disabled = !canPost();
  syncFinish();
  return true;
}

function syncSubmit(ta, c) {
  const box = ta.closest(".composer");
  syncButtons(c);
  const said = (hook, shows) => {
    const el = box && box.querySelector(`[data-cd=${hook}]`);
    if (el) el.hidden = !shows;
  };
  said("run-hint", holdsRuns(c.text));
  said("suggestion-runs-not", suggestsRun(c.text));
  syncCaret(c.key);
  const clear = box && box.querySelector('[data-act="cmp-cancel"]');
  if (clear && c.key === "conv") clear.hidden = !c.text;
  const post = document.querySelector('[data-act="post-submit"]');
  if (post) post.disabled = !canPost();
  syncFinish();
}

function placeOfComposer(c) {
  if (starts(c)) return c.place;
  if (c.kind === "reply") return docOf(threadById(c.thread).anchor);
  if (c.kind === "draft") {
    const d = draftById(c.draft);
    if (!d) return null;
    if (d.kind === "thread") return docOf(d.anchor);
    const t = threadById(d.thread);
    return t && t.anchor ? docOf(t.anchor) : null;
  }
  return null;
}

// What an approval is made over, rules 356 and 370: the review as the page shows it when it posts, read after a
// reload, its base with the remote whose branch it is.
function showedNow() {
  return Object.assign({ description: S.rv.descriptionBlob, head: S.rv.recorded.head, base: S.rv.review.base, marks: S.rv.marks }, S.rv.review.baseRemote ? { baseRemote: S.rv.review.baseRemote } : {});
}

// Rule 488: each Post all owns its Sending, so that the end of one never frees the control while another is under
// way or queued, and none is sent while one is.
let postsMade = 0;

function postAll() {
  if (!canPost() || S.posting) return;
  const mine = (postsMade += 1);
  S.posting = mine;
  const ended = () => {
    if (S.posting === mine) S.posting = false;
  };
  Object.assign(S, { postError: null, postRefused: false, postConflict: null });
  drawPosting();
  const c = S.comp.get("summary");
  const summary = c && c.text.trim() ? c.text : null;
  const withMark = S.verdict === MARK;
  const body = Object.assign({ verdict: withMark ? "comment" : S.verdict }, summary == null ? {} : { summary }, withMark ? { needsInput: true } : {});
  const approved = S.verdict === "approve";
  const asked = approved ? unresolvedItems().map((x) => x.id).join(" ") : null;
  const n = S.rv.drafts.length;
  const posted = new Set(S.rv.drafts.map((d) => d.id));
  const sent = Array.from(S.comp.values()).filter((x) => posted.has(x.draft)).map((x) => [x, x.text]);
  const summaryText = c ? c.text : null;
  // A write on its way when Approve was pressed can bring threads the dialog did not name: then it asks again. After
  // a refresh that failed the page's threads may be old ones, so the review is read again before anything is posted.
  write(
    async () => {
      if (S.stale) {
        try {
          await reload();
        } catch (err) {
          ended();
          S.postError = `The review could not be read again, so nothing was posted: ${err.message}. Reload the page before you post.`;
          if (S.modal !== "post") toast(S.postError);
          return HELD;
        }
      }
      if (approved && unresolvedItems().map((x) => x.id).join(" ") !== asked) {
        ended();
        return HELD;
      }
      try {
        return await send("POST", "/post", approved ? Object.assign({}, body, { showed: showedNow() }) : body);
      } catch (err) {
        if (!err.status) throw err;
        // Rules 474 and 481: a refusal keeps the dialog open with the server's words, and the review is read again
        // at once, so that the dialog shows what came in before the reviewer posts again; it says Sending until then.
        const conflict = err.body && typeof err.body.conflict === "string" && err.body.draft ? { draft: err.body.draft, conflict: err.body.conflict, value: err.body.value } : null;
        Object.assign(S, { postError: err.message, postRefused: true, postConflict: conflict });
        if (S.modal !== "post") toast(err.message);
        try {
          await reload();
        } catch {
          S.stale = true;
        }
        ended();
        return HELD;
      }
    },
    () => {
      const stopped = [abandonRuns(JSON.stringify(["comp", "summary"])), ...sent.map(([x]) => abandonRuns(JSON.stringify(["comp", x.key])))].some(Boolean);
      ended();
      S.modal = null;
      S.verdict = "comment";
      if (c && S.comp.get("summary") === c && c.text === summaryText) S.comp.delete("summary");
      for (const [x, text] of sent) if (S.comp.get(x.key) === x && x.text === text) S.comp.delete(x.key);
      toast(`Review posted${n ? ` with ${plural(n, "draft")}` : ""}${approved ? ", approved" : withMark ? ", marked as needing input" : ""}.${stopped ? ` ${STOPPED_BY_SAVE}` : ""}`);
    },
  ).finally(() => {
    ended();
    drawPosting();
  });
}
