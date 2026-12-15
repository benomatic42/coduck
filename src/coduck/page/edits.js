import { CoDuck as R } from "./core.js";
import { esc, S, I, short, fileOf, cssEsc, docOf, send, toast, finished, modeNow, threadById, draftById } from "./state.js";
import { renderModal, rerender, focusComposer, HELD, write, act, syncFinish } from "./review.js";
import { syncButtons } from "./threads.js";
import { STOPPED_BY_SAVE, branchOwns, abandonRuns } from "./runs.js";
import { switchTab } from "./app.js";
import { dropHeld } from "./things.js";
import { attachButton, uploadingIn, previewButton, zoomButton } from "./ui.js";

export { editCount, patchHtml, editOf, editsHtml, editorHtml, editorFootHtml, canSave, fileModalHtml, saveEditor, editStart, fileMark, takenNote, heldHtml, openFileEditor, openDescriptionEditor, mendHeld, syncEditor };

// What waits on a file that no change of the reviewer's waits on: the editor opens on the head and replaces nothing.
const NO_MARK = { draft: null, builds: [], taken: false };

// The edits that wait on a file for the agent: pending ones in the review, and drafted edits and applied
// suggestions; on a finished review nothing waits.
function editCount(path) {
  if (finished()) return 0;
  const pending = S.rv.edits.filter((e) => e.path === path && e.state === "pending").length;
  const applying = S.rv.drafts.filter((d) => d.kind === "apply" && docOf((threadById(d.thread) || {}).anchor) === path).length;
  return pending + applying + S.rv.drafts.filter((d) => d.kind === "edit" && d.path === path).length;
}

// A pending edit's change as the rows of its hunks, without the patch's headers.
function patchHtml(patch) {
  const lines = (patch || "").replace(/\n$/, "").split("\n");
  const start = lines.findIndex((l) => l.startsWith("@@"));
  const rows = (start < 0 ? [] : lines.slice(start)).map((l) => {
    if (l.startsWith("@@")) return `<div class="cd-sg-line cd-sg-ctx ep-hunk">${esc(l)}</div>`;
    const cls = { "+": "cd-sg-add", "-": "cd-sg-del" }[l[0]] || "cd-sg-ctx";
    return `<div class="cd-sg-line ${cls}"><span class="cd-sg-sign">${l[0] === "+" || l[0] === "-" ? l[0] : ""}</span>${esc(l.slice(1)) || " "}</div>`;
  });
  return `<div class="edit-diff">${rows.join("")}</div>`;
}

const editOf = (id) => S.rv.edits.find((e) => e.id === id) || { id, path: null, state: "gone" };

// The edit under a drafted edit that Post all refuses it for, as the server does, rule 23: one the draft replaces
// that coduck review pull took in, while that edit waits for its commit and the head does not hold the file as it left it.
function heldBy(d) {
  if (d.kind !== "edit") return null;
  const head = headText(d.path);
  const under = S.rv.edits.find((e) => (d.replaces || []).includes(e.id) && e.state === "taken" && e.current && !("after" in e && e.after === head));
  return under ? under.id : null;
}

function heldHtml(d) {
  const id = heldBy(d);
  return id ? `<p class="notice held-note" data-cd="draft-held">This draft was built on edit ${esc(id)}, which coduck review pull took in and the branch does not hold yet; it can be posted once that edit is committed.</p>` : "";
}

function editsHtml(path) {
  const pending = S.rv.edits.filter((e) => e.path === path && e.state === "pending");
  const drafted = S.rv.drafts.filter((d) => d.kind === "edit" && d.path === path);
  const boxes = pending.map((e) => {
    const withdraw = S.rv.drafts.find((d) => d.kind === "withdraw" && d.edit === e.id);
    // Rule 486: a drafted withdrawal keeps its Delete on a review finished elsewhere meanwhile.
    const tools = withdraw
      ? `<span class="lbl lbl-draft">Withdraw drafted</span><button type="button" class="btn xs danger" data-act="draft-delete" data-id="${esc(withdraw.id)}">Delete draft</button>`
      : finished()
        ? ""
        : `<button type="button" class="btn xs" data-act="withdraw" data-cd="withdraw" data-id="${esc(e.id)}" title="Take the edit back before the agent takes it in">Withdraw</button>`;
    return `<div class="thread editcard" data-cd="pending-edit" data-edit="${esc(e.id)}"><div class="th-head static"><span class="lbl lbl-edit">${I.pencil}Edit by ${esc(e.author)}</span><span class="th-note">${{ add: "Adds the file. ", remove: "Removes the file. " }[e.change] || ""}${finished() ? `Never taken in: the review is ${esc(S.rv.review.state)}` : "Pending: the agent takes it in with coduck review pull"}</span><span class="grow"></span>${tools}</div>${patchHtml(e.patch)}</div>`;
  });
  for (const d of S.rv.drafts.filter((x) => x.kind === "withdraw" && editOf(x.edit).path === path && editOf(x.edit).state !== "pending")) {
    boxes.push(`<div class="thread editcard draft" data-cd="withdraw-draft" data-draft="${esc(d.id)}"><div class="th-head static"><span class="lbl lbl-draft">Draft</span><span class="th-note">A withdraw of an edit that is ${esc(editOf(d.edit).state)} now; posting it changes nothing</span><span class="grow"></span><button type="button" class="btn xs danger" data-act="draft-delete" data-id="${esc(d.id)}">Delete</button></div></div>`);
  }
  for (const d of drafted) {
    const edit = `<button type="button" class="btn xs" data-act="edit-file" data-path="${esc(path)}">Edit</button>`;
    boxes.push(`<div class="thread editcard draft" data-cd="edit-draft" data-draft="${esc(d.id)}"><div class="th-head static"><span class="lbl lbl-draft">Draft</span><span class="th-note">${d.text == null ? "A removal of the file" : "An edit of the whole file"} at <code>${esc(short(d.commit))}</code>, held until you post</span><span class="grow"></span>${d.text == null || finished() ? "" : edit}<button type="button" class="btn xs danger" data-act="draft-delete" data-id="${esc(d.id)}">Delete</button></div>${heldHtml(d)}${d.patch ? patchHtml(d.patch) : ""}</div>`);
  }
  return boxes.length ? `<div class="unplaced">${boxes.join("")}</div>` : "";
}

// Rule 476: while the mending editor's text holds git's markers, each conflict previews as its two sides, each
// rendered apart, so that a marker line never turns the line above it into a heading.
function editorPreview(c) {
  if (!c.text.trim()) return '<p class="muted">Nothing to preview.</p>';
  const o = { newTab: true, assets: c.kind === "desc" };
  if (!mending(c) || !holdsMarkers(c.text)) return `<div class="cd-md">${R.renderMarkdownPlain(c.text, c.path, Object.assign({ textKey: ["comp", c.key] }, o))}</div>`;
  const side = (s, i) => `<div class="cf-side" data-cd="conflict-side" data-side="${i ? "theirs" : "mine"}"><div class="cf-cap">${esc(s.label)}</div>${R.renderMarkdownPlain(s.text, c.path, o)}</div>`;
  return `<div class="cd-md">${R.conflicts(c.text)
    .map((p) => (p.sides ? `<div class="cf-box">${p.sides.map(side).join("")}</div>` : R.renderMarkdownPlain(p.text, c.path, o)))
    .join("")}</div>`;
}
// Rule 304: the description takes files while it can be saved; a file of the branch never does.
const attachable = (c) => c.kind === "desc" && !finished();

// Rules 473 to 475: an editor of the description becomes the mending editor when a save met another change in the
// same lines; its text then holds git's markers, and a line that starts with one holds the save.
const mending = (c) => c.kind === "desc" && c.conflict != null;
const holdsMarkers = (text) => /^(<{7}|>{7}) /m.test(text);
const MEND_STRIP = "<b>The description changed while you edited it, in the same lines.</b> Your lines stand between <code>&lt;&lt;&lt;&lt;&lt;&lt;&lt; this instance</code> and <code>=======</code>, the other change's between <code>=======</code> and <code>&gt;&gt;&gt;&gt;&gt;&gt;&gt; the remote</code>. Keep the lines you want and take the three marker lines out; saving makes the text the description.";

// An editor replaces a whole text: a file of the branch, at the commit it was opened on, or the description. Rule
// 488: while its save is on its way it says Sending, and its field stays open to typing.
function editorHtml(c) {
  const k = esc(c.key);
  const preview = editorPreview(c);
  const strip = mending(c) ? `<div class="cf-strip" data-cd="describe-conflict"><div>${MEND_STRIP}</div><button type="button" class="btn xs" data-act="conflict-mine" data-cd="conflict-mine" data-key="${k}" title="Put back the text as you saved it, without the other change">Put back my text</button></div>` : "";
  return `${strip}<div class="editor" data-cd="editor" data-key="${k}"${c.sending ? ' data-state="sending"' : ""}><div class="de-col"><div class="de-cap">Markdown</div><textarea class="cmp-text mono de-text" data-key="${k}"${attachable(c) ? ` data-attach="reviews/${esc(S.name)}"` : ""} spellcheck="false"${c.locked ? " readonly" : ""}>${esc(c.text)}</textarea></div><div class="de-col"><div class="de-cap">Preview</div><div class="de-preview prose">${preview}</div></div></div>`;
}

const editsDraft = (c) => !!c.draft && !!draftById(c.draft);
// Rule 475: a mended held description saves at once in both modes, since it ends a write that was posted already.
const savesNow = (c) => !!c.held && !editsDraft(c);

function editorHint(c) {
  if (finished()) return `The review is ${esc(S.rv.review.state)}, so this can no longer be saved; copy the text or cancel.`;
  const waits = mending(c) && holdsMarkers(c.text) ? "Save waits until the markers are out. " : "";
  if (savesNow(c)) return `${waits}A mended description saves at once, also in Scratch mode, and the held change is then dropped.`;
  if (editsDraft(c)) return `${waits}Still a draft until Post all.`;
  const what = c.kind === "file" ? "a pending edit for the agent to take in" : "the new description";
  return waits + (modeNow() === "scratch" ? `Scratch mode: kept as a draft until Post all, then ${what}.` : `Direct mode: saving makes ${what} at once.`);
}

function saveLabel(c) {
  if (c.sending) return "Sending";
  if (editsDraft(c)) return "Update draft";
  if (savesNow(c)) return "Save description";
  return modeNow() === "scratch" ? "Save draft" : c.kind === "file" ? "Save edit" : "Save description";
}

function editorFootHtml(c, place) {
  const k = esc(c.key);
  const attach = attachable(c) ? attachButton(`reviews/${S.name}`, `data-act="attach" data-key="${k}"`, "btn") : "";
  const scratch = (modeNow() === "scratch" && !savesNow(c)) || editsDraft(c);
  return `<div class="${place || "cmp-foot"}${scratch ? " scratch" : ""}">${attach}<span class="cmp-hint">${editorHint(c)}</span><span class="grow"></span>${mending(c) ? "" : previewButton(`data-act="editor-preview"`, "btn")}${c.kind === "file" ? zoomButton("dialog", `data-act="zoom"`, "btn") : ""}<button type="button" class="btn" data-act="editor-cancel" data-key="${k}">Cancel</button><button type="button" class="btn primary" data-act="editor-save" data-cd="editor-save" data-key="${k}"${c.sending ? ' data-state="sending"' : ""}${canSave(c) ? "" : " disabled"}>${saveLabel(c)}</button></div>`;
}

// Rule 488: the Sending state of an editor drawn in place, as its save starts and ends.
function drawSending(c) {
  const mark = (el) => {
    if (c.sending) el.dataset.state = "sending";
    else delete el.dataset.state;
  };
  for (const box of document.querySelectorAll(`.editor[data-key="${cssEsc(c.key)}"]`)) mark(box);
  for (const btn of document.querySelectorAll(`[data-act="editor-save"][data-key="${cssEsc(c.key)}"]`)) {
    btn.textContent = saveLabel(c);
    mark(btn);
  }
}

const canSave = (c) => !finished() && !c.sending && c.text !== c.base && (c.kind !== "desc" || !!c.text.trim()) && !uploadingIn(c.text) && !(mending(c) && holdsMarkers(c.text));

function fileModalHtml(c) {
  return `<div class="modal-back" data-act="modal-bg"><div class="modal wide" role="dialog" aria-modal="true" aria-label="Edit ${esc(c.path)}"><header class="modal-head"><h2>Edit <code>${esc(c.path)}</code></h2><span class="muted">at <code>${esc(short(c.commit))}</code></span><button type="button" class="icon-btn" data-act="modal-close" title="Close; the text stays until you cancel it">${I.x}</button></header><div class="modal-body fill">${editorHtml(c)}</div>${editorFootHtml(c, "modal-foot")}</div></div>`;
}

// An editor opened on a drafted edit or description changes that draft; one opened on the text the page shows
// follows the mode. It keeps its whole latest text when it changed while a save was on its way.
function saveEditor(key) {
  const c = S.comp.get(key);
  if (!c || !canSave(c)) return;
  if (!editsDraft(c)) c.draft = null;
  let text = c.text;
  const mode = savesNow(c) ? "direct" : modeNow();
  const held = savesNow(c) ? c.held : null;
  const over = c.over;
  const fieldsOf = (sent) => (c.kind === "file" ? Object.assign({ kind: "edit", path: c.path, commit: c.commit, text: sent }, c.replaces && c.replaces.length ? { replaces: c.replaces } : {}) : Object.assign({ kind: "describe", text: sent }, over == null ? {} : { over }));
  // A file saved back as the head has it needs no edit: its draft is dropped and the pending edit withdrawn.
  // What waits on the file is read now, not when the editor opened: a pull may have come between.
  const waits = c.kind === "file" ? fileMark(c.path) : NO_MARK;
  if (waits.taken) {
    toast(takenNote(c.path));
    return;
  }
  // The editor's text holds the pending edit it opened on; a change of the file it has not seen would be left beside it.
  const drafted = c.kind === "file" && c.draft ? draftById(c.draft) : null;
  if (c.kind === "file" && (waits.builds.some((id) => !(c.replaces || []).includes(id)) || (waits.draft && waits.draft !== c.draft) || (drafted && drafted.text !== c.base))) {
    toast(`Another change of ${c.path} was made since this editor opened. Copy what you typed, cancel, and open the file again to build on that change.`);
    return;
  }
  c.sending = true;
  syncButtons(c);
  drawSending(c);
  const restores = c.kind === "file" && text === headText(c.path);
  const restore = async () => {
    if (c.draft) await send("DELETE", `/drafts/${encodeURIComponent(c.draft)}`);
    for (const id of waits.builds) await act({ kind: "withdraw", edit: id }, mode);
  };
  const sent = restores ? restore : c.draft ? () => send("PUT", `/drafts/${encodeURIComponent(c.draft)}`, fieldsOf(text)) : () => act(fieldsOf(text), mode);
  let unheld = null;
  // Rule 473: a describe whose merge with the description now conflicts turns the editor into the mending editor,
  // made over that description, so that a third change refuses it again in the same way; a conflict made from
  // another text than the box holds when it comes is not drawn, and what the box holds is saved again over the same
  // text, until the two are one. Rule 475: a mended held description drops its held entry once it has landed, so
  // that a save that fails leaves the entry held.
  const run = async () => {
    let made;
    for (;;) {
      try {
        made = await sent();
        break;
      } catch (err) {
        if (c.kind !== "desc" || err.status !== 409 || !err.body || typeof err.body.conflict !== "string") throw err;
        if (S.comp.get(key) !== c) return HELD;
        if (c.text !== text) {
          text = c.text;
          continue;
        }
        Object.assign(c, { conflict: err.body.conflict, mine: text, text: err.body.conflict, base: err.body.value, over: err.body.value, sending: false, toMarker: true });
        return HELD;
      }
    }
    if (held)
      await dropHeld(held).then(
        () => (S.held = S.held.filter((e) => e.id !== held)),
        (err) => (unheld = err),
      );
    return made;
  };
  const stopped = abandonRuns(JSON.stringify(["comp", key]));
  const drafting = !!c.draft || mode === "scratch";
  c.locked = !drafting && c.kind === "file";
  const ta = document.querySelector(`textarea[data-key="${cssEsc(key)}"]`);
  if (ta && c.locked) ta.readOnly = true;
  write(run, (made) => {
    if (S.comp.get(key) !== c) return;
    c.sending = false;
    if (c.text === text) {
      S.comp.delete(key);
      if (S.modal === key) S.modal = null;
    } else {
      Object.assign(c, { base: text, conflict: null, held: null });
      if (!drafting) c.over = text;
      if (mode === "scratch" && made && made.id) c.draft = made.id;
    }
    const saved = unheld ? `The description is saved, but its held change could not be dropped: ${unheld.message}` : "The description is saved.";
    toast(stopped ? STOPPED_BY_SAVE : restores ? (c.draft || waits.builds.length ? "The file is as the branch has it again." : "The file is as the branch has it, and nothing of yours waited on it.") : drafting ? "Saved as a draft until Post all." : c.kind === "file" ? "Saved as a pending edit for the agent to take in." : saved);
  }).finally(() => {
    c.sending = false;
    c.locked = false;
    const now = document.querySelector(`textarea[data-key="${cssEsc(key)}"]`);
    if (now) now.readOnly = false;
    syncButtons(c);
    drawSending(c);
    if (c.toMarker && S.comp.get(key) === c) focusMarker(c);
  });
}

// Rule 473: the caret of the mending editor at its first marker.
function focusMarker(c) {
  c.toMarker = false;
  const at = Math.max(0, c.text.search(/^<{7}( |$)/m));
  focusComposer(c.key, { start: at, end: at });
}

// What an editor of a file starts from: the reviewer's draft of the file, else their one pending edit of it when
// that edit is current, else the file at the head; and the pending edits that text holds, which the editor's
// edit then replaces: rule 23.
function editStart(path) {
  const d = S.rv.drafts.find((x) => x.kind === "edit" && x.path === path);
  if (d) return { text: d.text, commit: d.commit, draft: d.id, replaces: d.replaces || [] };
  const head = headText(path);
  const lay = R.overlay(new Map(head == null ? [] : [[path, head]]), S.rv.edits, S.rv.drafts, (p) => p === path);
  const m = lay.marks.get(path);
  return { text: lay.files.has(path) ? lay.files.get(path) : null, commit: S.rv.head, draft: null, replaces: m ? m.builds : [] };
}

// What waits on one file: rule 23.
function fileMark(path) {
  const head = headText(path);
  return R.overlay(new Map(head == null ? [] : [[path, head]]), S.rv.edits, S.rv.drafts, (p) => p === path).marks.get(path) || NO_MARK;
}

const takenNote = (path) => `coduck review pull took your last change of ${path} into the worktree, and it is not committed yet; the page changes the file again once it is.`;

function headText(path) {
  const f = fileOf(path);
  return f ? f.newText : null;
}

function openFileEditor(path) {
  const key = `file:${path}`;
  if (!S.comp.has(key) && !finished() && fileMark(path).taken) {
    toast(takenNote(path));
    return;
  }
  if (!S.comp.has(key)) {
    const from = editStart(path);
    if (from.text == null) {
      toast(`${path} has no text to edit: it is not on the branch, or a change of yours removes it.`);
      return;
    }
    S.comp.set(key, { key, kind: "file", path, commit: from.commit, text: from.text, base: from.text, by: branchOwns(), draft: from.draft, replaces: from.replaces });
  }
  S.modal = key;
  S.menu = null;
  renderModal();
  focusComposer(key, { start: 0, end: 0 });
}

// Rules 473 to 475: mend, where given, opens the mending editor on its conflict text, made over its value, the
// description that conflict was merged with: of the drafted description it names, or of a held one, which a save
// then drops.
function openDescriptionEditor(mend) {
  if (mend) S.comp.set("desc", { key: "desc", kind: "desc", text: mend.conflict == null ? mend.mine : mend.conflict, base: mend.value, over: mend.value, by: branchOwns(), draft: mend.draft || null, conflict: mend.conflict, mine: mend.mine, held: mend.held || null });
  else if (!S.comp.has("desc")) {
    const d = S.rv.drafts.find((x) => x.kind === "describe");
    const text = d ? d.text : S.rv.description;
    // Rule 371: a describe is made over the text it started from, which a drafted one keeps from when it was made.
    S.comp.set("desc", { key: "desc", kind: "desc", text, base: text, over: d ? d.over : S.rv.description, by: branchOwns(), draft: d ? d.id : null });
  }
  if (S.tab !== "overview") switchTab("overview");
  else rerender();
  if (mend) focusMarker(S.comp.get("desc"));
  else focusComposer("desc", { start: 0, end: 0 });
}

// Rule 475: Mend it on a held description, on the conflict text the replay held it with, made over the description
// that conflict was merged with, so that the server merges a change made since; an entry held before it kept that
// description is made over the description now.
function mendHeld(entry) {
  const shows = entry.shows || {};
  const mine = typeof shows.text === "string" ? shows.text : S.rv.description;
  const value = typeof shows.value === "string" ? shows.value : S.rv.description;
  openDescriptionEditor({ conflict: typeof shows.conflict === "string" ? shows.conflict : null, value, mine, held: entry.id });
}

function syncEditor(ta, c) {
  const box = document.querySelector(`.editor[data-key="${cssEsc(c.key)}"]`);
  const preview = box && box.querySelector(".de-preview");
  if (preview) preview.innerHTML = editorPreview(c);
  // Rule 473: the hint says that Save waits while a marker line remains.
  const save = document.querySelector(`[data-act="editor-save"][data-key="${cssEsc(c.key)}"]`);
  const hint = save && save.parentElement.querySelector(".cmp-hint");
  if (hint) hint.innerHTML = editorHint(c);
  syncButtons(c);
  syncFinish();
}
