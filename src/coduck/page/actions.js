import { S, short, threadUrl, fileIndex, docOf, newKey, send, toast, modeNow, threadById, draftById, firstEvent, messagesOf, toggle } from "./state.js";
import { openNoteEditor, saveNote, removeNote, renderNotes, renderModal, baseShown, changeBase, focusBaseInput, markDone, focusDone, renderChrome, rerender, focusComposer, refreshPlace, reload, HELD, write, act, syncFinish, hidePush, showPushed } from "./review.js";
import { openDiagram, closeDiagram, fitDiagram, fillCard, renderTree, foldDir, setWholeTree, openFromTree, showFromBadge, setFile, changedFile, isViewed, keepMark, ownFold, inView, showInView, followMark, endFollow } from "./files.js";
import { marked, draftContext, composer, seen, submitComposer, openNewComment, openWholeComment, insertSuggestion, copyCode, replaceComposer, placeOfComposer, postAll } from "./threads.js";
import { saveEditor, openFileEditor, openDescriptionEditor, mendHeld } from "./edits.js";
import { copyOutput, chooseRun, RUN, RUN_DIALOGS, refreshScript, refreshBatch, runBlock, confirmRun, answeredYes, cancelRun, closeText, postReply, keepAsEdit, cancelOther, insertBlock, showPart } from "./runs.js";
import { loadRuntimes, chosenFor, closeRunDialog, openPicker, pickedScript, addTyped, openSpec, saveSpec, saveKey, giveUpKey } from "./picker.js";
import { navigate, switchTab, gotoFile, gotoThread, copyLink, gotoDraft } from "./app.js";
import { held as heldNow, dropHeld } from "./things.js";
import { pickFiles, togglePreview, zoom } from "./ui.js";

export { ACT };

// Run and its picker stand on a drawn block, and in the Write tab of a composer for the block the caret is in.
const RUNS_FROM = "[data-cd=runnable], [data-cd=run-at-caret]";

// Rule 68: a file folded from its head stuck at the top of the column keeps that head there, so that the next file
// follows it and not whatever the kept scroll would show.
function foldFile(path, closed) {
  const i = fileIndex(path);
  const card = document.getElementById(`card-${i}`);
  const col = document.getElementById("col");
  const stuck = closed && !S.fileClosed.has(path) && card && col && card.getBoundingClientRect().top < col.getBoundingClientRect().top;
  if (closed) S.fileClosed.add(path);
  else S.fileClosed.delete(path);
  fillCard(i);
  if (stuck) col.scrollTop += card.getBoundingClientRect().top - col.getBoundingClientRect().top;
}

// Rules 323 to 325, 327 and 328: a mark folds its card and an unmark opens it; by v the folded bar goes to the top of
// the column and the card after it becomes the file in view, so that the next v marks that one.
function markViewed(path, on, toTop) {
  if (!keepMark(path, on)) {
    toast(on ? `This browser did not keep the mark, so ${path} is not marked viewed.` : `This browser did not keep the change, so ${path} is still marked viewed.`);
    return;
  }
  foldFile(path, on);
  const card = document.getElementById(`card-${fileIndex(path)}`);
  const col = document.getElementById("col");
  if (on && toTop && card && col) col.scrollTop += card.getBoundingClientRect().top - col.getBoundingClientRect().top;
  if (on && toTop) followMark(path);
  else endFollow();
  renderTree();
  showInView();
}

const ACT = {
  tab: (el) => switchTab(el.dataset.tab),
  "copy-thread-link": (el) => copyLink(threadUrl(el.dataset.thread)),
  "copy-link": (el, e) => {
    if (e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    copyLink(el.getAttribute("href"));
  },
  // The block itself is the drawing, where a click that ends a selection of its text opens nothing.
  "enlarge-diagram": (el) => {
    if (el.matches(".cd-mermaid") && String(window.getSelection())) return;
    openDiagram(el.closest(".cd-mermaid"));
  },
  "run-view": (el) => chooseRun(el.closest("[data-cd=outputs]"), "view", el.dataset.view),
  "run-as": (el) => chooseRun(el.closest("[data-cd=output]"), "as", el.dataset.as),
  "run-fold": (el) => {
    const folded = el.closest("[data-fold]");
    chooseRun(folded, "fold", folded.dataset.fold === "open" ? "shut" : "open");
  },
  "run-copy": (el) => copyOutput(el.dataset.text),
  "run-part": (el) => showPart(el),
  "run-block": (el) => {
    const block = el.closest(RUNS_FROM);
    if (block && block.dataset.textKey) runBlock(block.dataset.textKey, Number(block.dataset.index));
  },
  "run-pick": (el) => {
    const block = el.closest(RUNS_FROM);
    if (block && block.dataset.textKey) openPicker(block.dataset.textKey, Number(block.dataset.index));
  },
  "run-look": () => {
    RUN.runtimes = null;
    renderModal();
    loadRuntimes().then(() => {
      renderModal();
      const s = pickedScript();
      if (s) refreshScript(s.textKey, s.kind, s.name, s.block.index);
    });
  },
  "run-version-add": () => addTyped(),
  "run-start": () => {
    const s = pickedScript();
    if (!s) return;
    const configs = chosenFor(s.id, s.kind, s.block.outputs);
    if (!configs.length) return;
    closeRunDialog();
    confirmRun(s, configs);
  },
  "run-cancel": (el) => {
    const batch = RUN.batches.get(el.dataset.batch);
    if (batch) cancelRun(batch, Number(el.dataset.n));
  },
  "run-discard": (el) => {
    const batch = RUN.batches.get(el.dataset.batch);
    if (!batch || batch.active) return;
    RUN.batches.delete(batch.id);
    refreshBatch(batch);
  },
  "run-reply": (el) => {
    const batch = RUN.batches.get(el.dataset.batch);
    if (batch && batch.result && batch.reply) postReply(batch);
  },
  "run-keep": (el) => {
    const batch = RUN.batches.get(el.dataset.batch);
    if (batch && batch.result && batch.path) keepAsEdit(batch);
  },
  "spec-new": () => openSpec(null),
  "spec-change": (el, e) => {
    e.preventDefault();
    const spec = S.rv.specs.find((x) => x.id === el.dataset.spec);
    if (spec) openSpec(spec);
  },
  "spec-back": () => {
    RUN.spec = null;
    if (RUN.pick) {
      S.modal = "run-pick";
      renderModal();
    } else closeRunDialog();
  },
  "spec-save": () => saveSpec(false, false),
  "spec-save-run": () => saveSpec(false, true),
  "spec-remove": () => saveSpec(true, false),
  "trust-run": () => answeredYes(),
  "key-save": () => saveKey(),
  "other-cancel": (el) => cancelOther(el.dataset.run),
  "cmp-block": (el) => insertBlock(el.dataset.key, el.dataset.kind),
  "diagram-fit": () => fitDiagram(S.diagram),
  "diagram-close": () => closeDiagram(),
  "diagram-bg": () => {
    if (S.diagram.pressedOutside && S.diagram.releasedOutside) closeDiagram();
  },
  "toggle-commits": () => {
    S.menu = S.menu === "commits" ? null : "commits";
    renderChrome();
  },
  "toggle-tree": () => {
    S.treeOpen = !S.treeOpen;
    renderChrome();
    renderTree();
  },
  "toggle-dir": (el) => foldDir(el.dataset.dir),
  "tree-all": () => setWholeTree(),
  "open-file": (el) => openFromTree(el.dataset.path),
  "goto-file": (el) => gotoFile(el.dataset.path),
  "goto-thread": (el) => gotoThread(el.dataset.id),
  "goto-draft": (el) => gotoDraft(el.dataset.id),
  "note-add": () => openNoteEditor(null),
  "note-edit": (el) => {
    const n = S.rv.notes.find((x) => x.id === el.dataset.id);
    if (n) openNoteEditor(n);
  },
  "note-save": () => saveNote(),
  "note-remove": (el) => {
    S.noteRemoving = el.dataset.id;
    renderNotes();
  },
  "note-remove-no": () => {
    S.noteRemoving = null;
    renderNotes();
  },
  "note-remove-yes": (el) => removeNote(el.dataset.id),
  "note-more": (el) => {
    toggle(S.noteOpen, el.dataset.id);
    renderNotes();
  },
  "post-goto-thread": (el) => {
    ACT["modal-close"]();
    if (el.dataset.thread) gotoThread(el.dataset.thread);
    else gotoDraft(el.dataset.draft);
  },
  // Rule 325: a fold by the arrow is the reader's own, which the end of a mark leaves as it is.
  "toggle-file": (el) => {
    ownFold(el.dataset.path);
    endFollow();
    foldFile(el.dataset.path, !S.fileClosed.has(el.dataset.path));
  },
  "file-viewed": (el) => markViewed(el.dataset.path, !isViewed(el.dataset.path), false),
  // Rule 328: on Files changed alone, and only on a file the review changes.
  "mark-in-view": () => {
    const path = S.tab === "files" ? inView() : null;
    if (path != null && changedFile(path)) markViewed(path, !isViewed(path), true);
  },
  "set-view": (el) => {
    setFile("view", el);
    const card = el.dataset.val === "split" && document.getElementById(`card-${fileIndex(el.dataset.path)}`);
    const col = document.getElementById("col");
    if (card && col) col.scrollTop += card.getBoundingClientRect().top - col.getBoundingClientRect().top;
  },
  badge: (el) => showFromBadge(el),
  "set-layout": (el) => setFile("layout", el),
  "set-extent": (el) => setFile("extent", el),
  // Rule 65: opened lines are kept by their numbers on the old side, which a commit on the branch does not move, so
  // they stay the same lines when the agent adds, moves or takes back a change.
  expand: (el) => {
    const p = el.dataset.path;
    const [from, to] = [Number(el.dataset.from), Number(el.dataset.to)];
    const fold = el.closest("[data-cd=fold]");
    const [first, last] = [Number(fold.dataset.from), Number(fold.dataset.to)];
    const rest = from > first ? first : to < last ? last : null;
    const was = el.getBoundingClientRect().top;
    if (!S.expanded.has(p)) S.expanded.set(p, []);
    S.expanded.get(p).push([from, to]);
    fillCard(fileIndex(p));
    // Rule 66: the control of the same step stays where it was on the screen, so that the next step needs no scrolling.
    const card = document.getElementById(`card-${fileIndex(p)}`);
    const left = rest != null && card && Array.from(card.querySelectorAll("[data-cd=fold]")).find((f) => Number(f.dataset.from) <= rest && rest <= Number(f.dataset.to));
    const col = document.getElementById("col");
    const again = left && (left.querySelector(`[data-cd=${el.dataset.cd}]`) || left.querySelector("[data-act=expand]"));
    if (again && col) col.scrollTop += again.getBoundingClientRect().top - was;
  },
  nav: (el) => navigate(el.dataset.kind, Number(el.dataset.dir)),
  "show-pushed": () => showPushed(),
  "toast-close": () => hidePush(),
  "set-mode": (el) => {
    if (S.mode === el.dataset.val) return;
    S.mode = el.dataset.val;
    try {
      localStorage.setItem("coduck.mode", S.mode);
    } catch {
      // A page that may not store keeps the mode until it is reloaded.
    }
    rerender();
    toast(S.mode === "scratch" ? "Scratch mode: comments and edits are drafts until Post all." : "Direct mode: everything posts at once.");
  },
  line: (el, e) => {
    const path = el.closest("[data-cd=file]").dataset.path;
    const side = el.dataset.side;
    const n = Number(el.dataset.line);
    const prev = S.comp.get(newKey(path));
    const commit = side === "old" ? S.rv.mergeBase : S.rv.head;
    // Rule 62: only a comment whose lines have a position in the review shown widens, from where they sit now.
    const sits = e.shiftKey && prev && prev.anchor.side === side ? marked(prev) : null;
    const from = sits ? sits.startLine : n;
    openNewComment(path, { path, side, startLine: Math.min(from, n), endLine: Math.max(from, n), commit });
  },
  "file-comment": (el) => openWholeComment(el.dataset.path),
  "block-comment": (el) => {
    const desc = el.dataset.desc === "true";
    const place = desc ? null : el.dataset.place;
    const lines = { side: "new", startLine: Number(el.dataset.from), endLine: Number(el.dataset.to) };
    openNewComment(place, desc ? Object.assign(lines, { blob: S.rv.descriptionBlob }) : Object.assign({ path: place }, lines, { commit: S.rv.head }));
  },
  "toggle-thread": (el) => {
    const t = threadById(el.dataset.id);
    const open = S.threadOpen.has(t.id) ? S.threadOpen.get(t.id) : t.state !== "resolved";
    S.threadOpen.set(t.id, !open);
    refreshPlace(docOf(t.anchor));
  },
  resolve: (el) => {
    const mode = modeNow();
    S.threadOpen.delete(el.dataset.id);
    write(() => act({ kind: "resolve", thread: el.dataset.id }, mode), null, { control: el });
  },
  reopen: (el) => {
    const mode = modeNow();
    S.threadOpen.delete(el.dataset.id);
    write(() => act({ kind: "reopen", thread: el.dataset.id }, mode), null, { control: el });
  },
  "open-reply": (el) => {
    const t = threadById(el.dataset.id);
    const c = composer(`reply:${t.id}`, { kind: "reply", thread: t.id, anchor: t.position ? Object.assign({}, t.anchor, t.position) : null, lines: firstEvent(t).lines || [] });
    refreshPlace(docOf(t.anchor));
    focusComposer(c.key);
  },
  "draft-edit": (el) => {
    const d = draftById(el.dataset.id);
    if (!d) return;
    const c = composer(`draft:${d.id}`, Object.assign({ kind: "draft", draft: d.id, text: d.body }, draftContext(d), seen(d)));
    refreshPlace(placeOfComposer(c));
    focusComposer(c.key);
  },
  "draft-delete": (el) => {
    const id = el.dataset.id;
    const editors = Array.from(S.comp.values()).filter((c) => c.draft === id);
    for (const c of editors) closeText(JSON.stringify(["comp", c.key]));
    write(
      () => send("DELETE", `/drafts/${encodeURIComponent(id)}`),
      () => {
        for (const c of editors) if (S.comp.get(c.key) === c) S.comp.delete(c.key);
        if (editors.some((c) => c.key === S.modal)) S.modal = null;
      },
      { control: el },
    );
  },
  // Rule 486: a drafted reply on a finished review is posted as a message at once, and its draft is deleted only once
  // the message landed, so that a refused post loses nothing; a draft posted once is posted no more by this load,
  // whether its delete or the read after it failed, and its press stays one until the draw.
  "draft-post-now": (el) => {
    const d = draftById(el.dataset.id);
    if (!d || d.kind !== "reply" || S.posted.has(d.id)) return;
    write(
      async () => {
        await act({ kind: "reply", thread: d.thread, body: d.body }, "direct");
        S.posted.add(d.id);
        try {
          await send("DELETE", `/drafts/${encodeURIComponent(d.id)}`);
        } catch (err) {
          return err;
        }
        return null;
      },
      (kept) => toast(kept ? `Posted as a message, but the draft stays: ${kept.message}` : "Posted as a message, and the draft is deleted."),
      { control: el },
    );
  },
  "cmp-tab": (el) => {
    const c = S.comp.get(el.dataset.key);
    if (!c) return;
    c.tab = el.dataset.tab;
    replaceComposer(c.key);
    if (c.tab === "write") focusComposer(c.key);
  },
  "cmp-suggest": (el) => insertSuggestion(el.dataset.key),
  attach: (el) => pickFiles(el),
  "editor-preview": () => togglePreview(),
  zoom: (el) => zoom(el.dataset.zoom),
  "cmp-copy-code": (el) => copyCode(el.dataset.key),
  "cmp-cancel": (el) => {
    const c = S.comp.get(el.dataset.key);
    if (!c) return;
    closeText(JSON.stringify(["comp", c.key]));
    if (c.key === "conv") {
      c.text = "";
      c.tab = "write";
      replaceComposer(c.key);
      syncFinish();
      return;
    }
    const place = placeOfComposer(c);
    S.comp.delete(c.key);
    refreshPlace(place);
  },
  "cmp-submit": (el) => submitComposer(el.dataset.key),
  "cmp-mark": (el) => submitComposer(el.dataset.key, true),
  "edit-file": (el) => openFileEditor(el.dataset.path),
  "edit-description": () => openDescriptionEditor(),
  "editor-save": (el) => saveEditor(el.dataset.key),
  "editor-cancel": (el) => {
    closeText(JSON.stringify(["comp", el.dataset.key]));
    S.comp.delete(el.dataset.key);
    if (S.modal === el.dataset.key) S.modal = null;
    rerender();
  },
  withdraw: (el) => {
    const mode = modeNow();
    write(() => act({ kind: "withdraw", edit: el.dataset.id }, mode), () => toast(mode === "scratch" ? "Withdraw saved as a draft until Post all." : "The edit is withdrawn."), { control: el });
  },
  apply: (el) => {
    if (el.disabled) return;
    el.disabled = true;
    const mode = modeNow();
    const thread = el.closest("[data-cd=thread]").dataset.thread;
    const index = Number(el.closest(".msg[data-mi]").dataset.mi);
    // Rule 358: an apply names its message by the message's id, and a message of before, which carries none, by its place.
    const named = messagesOf(threadById(thread))[index];
    const message = named && named.id ? named.id : index;
    write(() => act({ kind: "apply", thread, message }, mode), () => toast(mode === "scratch" ? "Apply saved as a draft until Post all." : "Applied as a pending edit for the agent to take in."), { control: el }).finally(() => {
      el.disabled = false;
    });
  },
  "summary-discard": () => {
    closeText(JSON.stringify(["comp", "summary"]));
    S.comp.delete("summary");
    syncFinish();
  },
  "open-done": () => {
    S.modal = "done";
    S.menu = null;
    S.doneError = null;
    renderModal();
    focusDone();
  },
  "done-submit": () => markDone(),
  "open-post": () => {
    S.modal = "post";
    S.menu = null;
    S.postError = null;
    renderModal();
    focusComposer("summary");
  },
  "modal-close": () => {
    if (RUN_DIALOGS.includes(S.modal)) {
      if (S.modal === "run-key") giveUpKey();
      RUN.ask = null;
      RUN.spec = null;
      closeRunDialog();
      return;
    }
    if (S.modal === "note") closeText(JSON.stringify(["note-edit"]));
    S.modal = null;
    renderModal();
  },
  "modal-bg": (el, e) => {
    if (e.target === el) ACT["modal-close"]();
  },
  // Rule 463: a verdict the view says would be refused chooses nothing.
  verdict: (el) => {
    if (el.getAttribute("aria-disabled") === "true") return;
    S.verdict = el.dataset.val;
    renderModal();
  },
  // Rule 474: the drafted description a Post all was refused for, opened as the mending editor on the conflict it met.
  "post-mend": () => {
    const found = S.postConflict;
    if (!found) return;
    const d = draftById(found.draft);
    Object.assign(S, { modal: null, postError: null, postRefused: false, postConflict: null });
    openDescriptionEditor({ conflict: found.conflict, value: found.value, draft: found.draft, mine: d ? d.text : found.conflict });
  },
  // Rule 473: the mending editor takes back the text as the reader saved it, and keeps its strip.
  "conflict-mine": (el) => {
    const c = S.comp.get(el.dataset.key);
    if (!c || c.mine == null || c.sending) return;
    c.text = c.mine;
    rerender();
    focusComposer(c.key, { start: 0, end: 0 });
  },
  // Rule 475: Mend it opens the mending editor on the held description's conflict text.
  "describe-mend": (el) => {
    const entry = S.held.find((e) => e.id === el.dataset.id);
    if (entry) mendHeld(entry);
  },
  // Rules 469 and 475: Drop it asks first, inside the line, and only its second press drops the held entry; the line
  // goes once a read begun after the drop's answer no longer holds it.
  "describe-drop": (el) => {
    const { id, step } = el.dataset;
    if (S.descDropping) return;
    if (step !== "confirm") {
      S.descDrop = step === "keep" ? null : id;
      rerender();
      return;
    }
    S.descDropping = id;
    rerender();
    dropHeld(id)
      .then(
        async () => {
          S.held = await heldNow().catch(() => S.held.filter((e) => e.id !== id));
          S.descDrop = null;
          return "Dropped.";
        },
        (err) => err.message,
      )
      .then((said) => {
        S.descDropping = null;
        rerender();
        toast(said);
      });
  },
  // Rule 462: the branch's head here recorded as the review's, made over the recorded span and the base the page
  // shows; a refusal, as when another head was recorded meanwhile, says why, and the review is read again either way.
  "record-head": () => {
    if (S.recordingHead || !S.rv) return;
    const rv = S.rv;
    const over = Object.assign({ head: rv.recorded.head, mergeBase: rv.recorded.mergeBase, base: rv.review.base }, rv.review.baseRemote ? { baseRemote: rv.review.baseRemote } : {});
    S.recordingHead = true;
    renderChrome();
    write(
      async () => {
        try {
          return await send("POST", "/head", { over });
        } catch (err) {
          S.recordingHead = false;
          toast(err.message);
          try {
            await reload();
          } catch {
            S.stale = true;
          }
          return HELD;
        }
      },
      // The branch can move before the request runs, so the head named is the one the read after the answer gives,
      // and where that read failed none is named.
      (_, unread) => {
        S.recordingHead = false;
        toast(unread ? `The head is recorded, but the page could not refresh: ${unread.message}` : `The review reads ${short(S.rv.recorded.head)} now.`);
      },
    ).finally(() => {
      if (!S.recordingHead) return;
      S.recordingHead = false;
      renderChrome();
    });
  },
  "post-submit": () => postAll(),
  "open-base": () => {
    S.modal = "base";
    S.menu = null;
    S.baseText = baseShown();
    S.baseError = null;
    renderModal();
    focusBaseInput();
  },
  "base-submit": () => changeBase(),
};
