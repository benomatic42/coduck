// The comments on an issue or a project, as the page of an issue, the Brief tab of a project and the preview of the
// inbox show them: the section of the threads that no block of the text holds, with the composer of a new comment;
// under each block of the text the threads on its lines, the composer of a comment on its words and the marks of what
// they quote; replies, Resolve and Open again; the fold of a thread, resolved or open, and of a long text; the thread
// or comment an address names; what is typed and not sent, kept for the tab; the mirrored thread of an issue in a
// block of its own above the others, with the two ways to start it, the messages not synced yet and the earlier
// versions of a message; and the marks of open threads and of those waiting for the reviewer on rows and cards.
// Takes CoDuck from core.js, esc, plural, lineWords, messagesOf and the icons from state.js, the shell of a message,
// its time, the line of a resolve or a reopen, the lines an outdated thread was written on, the numbers of a thread's
// messages, the head of a thread that folds from threads.js, the requests and FOLDER from things.js and the pieces and
// behaviours from ui.js. Offers commentsFor, wireComments, threadMarks, readMarks, keptUpload and addressMoved.
import { CoDuck as R } from "./core.js";
import { esc, plural, lineWords, messagesOf, I } from "./state.js";
import { messageShell, messageLink, stateEventHtml, outdatedHtml, messageNumbers, foldHead } from "./threads.js";
import { comments as readComments, summary, comment, readAgain, href, newest, FOLDER } from "./things.js";
import { IC, toast, copy, failed, failedLine, failedRead, edited, on, attachButton, uploadingIn } from "./ui.js";

export { commentsFor, wireComments, threadMarks, readMarks, keptUpload, addressMoved };

// A text longer than this many characters is folded, so that the comments below it stay in reach.
const LONG = 2400;
// The server counts a quote in code points.
const QUOTE = 300;
const BLOCKS = /^(P|H[1-6]|BLOCKQUOTE|PRE|TABLE)$/;
const WORDS = {
  issue: { head: "Comments", placeholder: "Comment on the issue", text: "the text" },
  project: { head: "Conversation", placeholder: "Comment on the brief", text: "the brief" },
};
// What a post says it committed, by the kind of action; a mark of the mirrored thread says its own words, in told.
const DONE = { thread: "a new comment", reply: "a reply", resolve: "thread resolved", reopen: "thread opened again" };
// What the page added to a text it shows, taken out again before it is drawn anew and skipped when its words are read.
const ADDED = ".comments-under, [data-cd=passage-comment], [data-cd=passage]";
// The words not sent are kept for the tab under this prefix, the thing and the composer.
const STORED = "coduck.comment ";

// The comments of each thing the page showed, by kind and name, and what redraws the view that holds them.
const things = new Map();
let redrawHost = () => {};
let arriveHost = () => {};
let wired = false;
// The path of the address as the comments last knew it: a move of the history that keeps it is the browser's own.
let at = location.pathname;
const addressMoved = () => {
  at = location.pathname;
};
// The selection as it was when a passage's button was pressed, before the press could change it.
let pressed = null;

// The comments of the thing of that kind and name while the page of that thing shows them, or null: the inbox's
// preview of an issue is no page of its own, so a link there opens the issue's.
function shownThing(kind, name) {
  const c = things.get(`${kind} ${name}`);
  const page = R.thingHere(location.pathname);
  if (!c || !page || page.kind !== kind || page.name !== name) return null;
  return document.querySelector(`[data-cd=comments][data-kind="${CSS.escape(kind)}"][data-name="${CSS.escape(name)}"]`) ? c : null;
}

// The thread an address names, marked and brought into view as an address opened anew does, or none.
function moveTo(c, thread, message) {
  c.address(thread, message);
  redrawHost(c);
}

function commentsFor(kind, name) {
  const id = `${kind} ${name}`;
  if (!things.has(id)) things.set(id, made(kind, name, id));
  return things.get(id);
}

// got is the comments as the server answered them, problem the refusal of a ref this version cannot read, failure a
// read that failed while nothing was read before, textAt the version of main the text shown with them was read at.
// A composer is known within its thing as "new", "reply ID" or "passage A-B", the lines of the text it is on counted
// from the text's first line; it holds what is typed in it, the refusal of its last post, and for a passage its
// quote, and the blob of the thing's file and the line of the file where the text began when it was opened, rule 482.
// unfolded holds the threads that show unfolded once resolved: those the reader unfolded, opened the address of, or
// opened, typed in, posted from or cancelled a reply box of, until the reader folds them or resolves them with no
// reply box open. folded holds the threads the reader folded, open or resolved, with the number of comments each held
// then, until the reader unfolds them or opens their address; a new comment in an open one leaves it folded, its row
// marked new. A thread is in one of the two at most: the reader's last fold or unfold. versions holds the messages
// whose earlier versions the reader unfolded, each as its thread and its id.
function made(kind, name, id) {
  const c = { kind, name, id, got: null, problem: null, failure: null, textAt: undefined, source: null, composers: new Map([["new", { text: "", error: null }]]), whole: false, mark: null, scrolled: false, unfolded: new Set(), folded: new Map(), versions: new Set() };
  restore(c);
  // Each read is numbered as it begins, and take drops the answer of one that began before the read it kept last, so
  // that the read a post makes at once is never undone by an older one that answers after it.
  let began = 0;
  let took = 0;
  // The toasts the writes owe, each given once, in the order written, by the first draw of comments kept from its
  // read at once or from a later read, which hold its write; a read that failed holds nothing.
  let owed = [];
  const numbered = (read) => {
    const n = (began += 1);
    return read.then(
      (got) => (got ? { view: got, n } : null),
      (err) => (err.status === 409 ? { problem: err, n } : { failure: err, n }),
    );
  };
  const ask = newest(() => readComments(kind, name));
  c.read = () => numbered(ask());
  // The read after a write of the page's own, which no later read makes answer null.
  c.readNow = () => numbered(readComments(kind, name));
  // Keeps what read() answered, with the version of main of the text read beside it, and gives the failure of a
  // refresh, which keeps what was read before, for the view to say. Comments of another commit than the text are read
  // again, with the text.
  c.take = (a, at) => {
    if (at !== undefined) c.textAt = at;
    if (!a || a.n < took) return null;
    if (a.failure) {
      if (c.got || c.problem) return a.failure;
      c.failure = a.failure;
      return null;
    }
    took = a.n;
    Object.assign(c, a.view ? { got: a.view, problem: null, failure: null } : { got: null, problem: a.problem, failure: null });
    if (a.view && at !== undefined && a.view.main !== at) readAgain();
    return null;
  };
  c.owe = (words, from) => {
    owed.push({ words, from });
  };
  // The words of the toasts owed whose writes the comments kept hold, each answered once.
  c.paid = () => {
    const due = c.got ? owed.filter((o) => took >= o.from) : [];
    owed = owed.filter((o) => !due.includes(o));
    return due.map((o) => o.words);
  };
  // What the comments are drawn from as read, for a view that draws nothing when a refresh read the same.
  c.drawnFrom = () => JSON.stringify([c.got, c.problem && c.problem.message, c.failure && c.failure.message, c.textAt]);
  c.open = () => (c.got ? c.got.threads.filter((t) => t.state === "open").length : null);
  c.address = (thread, message) => {
    c.mark = thread ? { thread, message: message == null ? null : message } : null;
    c.scrolled = false;
    if (thread) {
      c.unfolded.add(thread);
      c.folded.delete(thread);
    }
  };
  c.paint = (scope, o) => paint(c, scope, o || {});
  // Words that become the text of a comment on the thing, after what its composer holds.
  c.hold = (words) => {
    const s = c.composers.get("new");
    s.text = s.text.trim() ? `${s.text}\n\n${words}` : words;
    store(c, "new", s);
  };
  return c;
}

// ==== the words not sent, kept for the tab

const storeKey = (c, key) => `${STORED}${c.id}|${key}`;
function store(c, key, s) {
  try {
    if (s && s.text) sessionStorage.setItem(storeKey(c, key), JSON.stringify({ text: s.text, thread: s.thread, lines: s.lines, quote: s.quote, blob: s.blob, textLine: s.textLine, mirrored: s.mirrored }));
    else sessionStorage.removeItem(storeKey(c, key));
  } catch {
    // A storage that is full or switched off keeps the words for this load alone.
  }
}
function restore(c) {
  const prefix = `${STORED}${c.id}|`;
  try {
    for (let i = 0; i < sessionStorage.length; i += 1) {
      const name = sessionStorage.key(i);
      if (!name || !name.startsWith(prefix)) continue;
      const kept = JSON.parse(sessionStorage.getItem(name));
      if (kept && typeof kept.text === "string") c.composers.set(name.slice(prefix.length), { ...kept, error: null });
    }
  } catch {
    // Words that cannot be read back are left where they are.
  }
}
const close = (c, key) => {
  c.composers.delete(key);
  store(c, key, null);
};

// ==== the controls, registered by each view that shows comments, in its mount

// A control names its thing in data-thing and its composer in data-key, so that the controls of two things are never
// one control, and a field is known by its thing and its composer.
const keepOf = (c, key) => `cmp ${c.id} ${key}`;
const fieldOf = (c, key) => document.querySelector(`textarea[data-keep="${CSS.escape(keepOf(c, key))}"]`);
const owner = (c) => `data-thing="${esc(c.id)}"`;

// redraw(c) draws the view again with the comments c, keeping the reader's place.
// redraw draws the view anew; arrive, where a view gives it, shows what the address names after a step of the
// history, before the comments mark the thread it names.
function wireComments(redraw, arrive) {
  redrawHost = redraw;
  arriveHost = arrive || (() => {});
  // A view wires once in a load, after the router wrote a name given short in full: the address known is the one
  // shown, and a place an entry kept for the Back of the page that left it is no place of this load.
  at = location.pathname;
  if (history.state && history.state.left) {
    const rest = { ...history.state };
    delete rest.left;
    history.replaceState(rest, "");
  }
  if (!wired) {
    wired = true;
    document.addEventListener(
      "mousedown",
      (e) => {
        const b = e.target.closest && e.target.closest("[data-cd=passage-comment]");
        pressed = b ? { button: b, range: selected() } : null;
      },
      true,
    );
    // What an address names stays marked until the reader's next click or key, as on a review.
    const unmark = () => {
      if (![...things.values()].some((c) => c.mark)) return;
      for (const c of things.values()) c.mark = null;
      for (const el of document.querySelectorAll("[data-cd=thread].addressed, [data-cd=message].addressed")) el.classList.remove("addressed");
      for (const el of document.querySelectorAll("[data-cd=address-missing]")) el.remove();
    };
    window.addEventListener("click", unmark, true);
    window.addEventListener("keydown", unmark, true);
    // A plain click on the address of a thread of a thing whose comments the page shows moves to it in place, as a
    // review's thread does on its review, and Back comes back; any other opens the address.
    // The entry left keeps what the move changes and where the reader stood, and the Back that follows undoes the one
    // and puts back the other, once: the move may unfold a long text or a thread, after which the same scroll alone
    // is another place. The place is the link itself, by its address and its order among the links to it, with the
    // scroll for a link that is gone. A move within the page to an anchor, which keeps the path and leaves no such
    // entry, is the browser's own.
    const scroller = () => document.querySelector(".ck-main");
    const linksTo = (address) => Array.from(document.querySelectorAll("a[data-cd=thing-link][data-thread]")).filter((x) => x.getAttribute("href") === address);
    document.addEventListener("click", (e) => {
      const a = e.target.closest && e.target.closest("a[data-cd=thing-link][data-thread]");
      if (!a || e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || a.target === "_blank") return;
      const c = shownThing(a.dataset.kind, a.dataset.name);
      if (!c) return;
      e.preventDefault();
      // A link to the thread the address names already marks it again and leaves no step to go back over.
      if (new URL(a.getAttribute("href"), location.href).pathname !== location.pathname) {
        const box = scroller();
        const address = a.getAttribute("href");
        const link = box ? { address, n: linksTo(address).indexOf(a), at: a.getBoundingClientRect().top - box.getBoundingClientRect().top } : null;
        const to = a.dataset.thread;
        const folded = c.folded.has(to) ? { thread: to, held: c.folded.get(to) } : null;
        const left = { top: box ? box.scrollTop : 0, whole: c.whole, opened: c.unfolded.has(to) ? null : to, folded, link };
        history.replaceState({ ...(history.state || {}), left }, "");
        history.pushState({ thread: true }, "", address);
        at = location.pathname;
      }
      moveTo(c, a.dataset.thread, a.dataset.message == null ? null : Number(a.dataset.message));
    });
    window.addEventListener("popstate", (e) => {
      // The view first shows what the address names, as a project its brief for a thread.
      arriveHost();
      const left = e.state && e.state.left;
      if (location.pathname === at && !left) return;
      at = location.pathname;
      const page = R.thingHere(location.pathname);
      const c = page && shownThing(page.kind, page.name);
      if (!c) return;
      c.address(page.thread || null, page.message == null ? null : page.message);
      if (left) {
        // The reader comes back to where they left, not to the thread the address names, which is marked.
        c.whole = left.whole;
        if (left.opened && left.opened !== page.thread) c.unfolded.delete(left.opened);
        if (left.folded && left.folded.thread !== page.thread) c.folded.set(left.folded.thread, left.folded.held);
        c.scrolled = true;
        const rest = { ...e.state };
        delete rest.left;
        history.replaceState(rest, "");
      }
      redrawHost(c);
      const box = scroller();
      if (!left || !box) return;
      requestAnimationFrame(() => {
        const link = left.link && linksTo(left.link.address)[left.link.n];
        if (link && link.getClientRects().length) box.scrollTop += link.getBoundingClientRect().top - box.getBoundingClientRect().top - left.link.at;
        else box.scrollTop = left.top;
      });
    });
  }
  const thingOf = (el) => things.get(el.dataset.thing);
  const click = (fn) => (el, e) => e.type === "click" && !!thingOf(el) && fn(thingOf(el), el, e);
  on("cmp-text", (el, e) => {
    const c = e.type === "input" && thingOf(el);
    const s = c && c.composers.get(el.dataset.key);
    if (!s) return;
    s.text = el.value;
    if (s.thread) c.unfolded.add(s.thread);
    store(c, el.dataset.key, s);
    const submit = el.closest("[data-cd=composer]").querySelector("[data-cd=cmp-submit]");
    if (submit) submit.disabled = !!s.sending || uploadingIn(s.text);
  });
  on("cmp-submit", click(post));
  on(
    "cmp-cancel",
    click((c, el) => {
      const s = c.composers.get(el.dataset.key);
      if (s && s.thread) c.unfolded.add(s.thread);
      close(c, el.dataset.key);
      redraw(c);
    }),
  );
  on(
    "thread-reply",
    click((c, el) => {
      const key = `reply ${el.dataset.thread}`;
      c.unfolded.add(el.dataset.thread);
      if (!c.composers.has(key)) c.composers.set(key, { text: "", error: null, thread: el.dataset.thread });
      if (el.closest(".comments-under")) c.whole = true;
      redraw(c);
      const field = fieldOf(c, key);
      if (field) field.focus();
    }),
  );
  // The reader's last fold or unfold of a thread holds whoever resolves or reopens it afterwards.
  const turn = (c, id, fold) => {
    const t = c.got && c.got.threads.find((x) => x.id === id);
    if (fold) {
      c.folded.set(id, t ? messagesOf(t).length : 0);
      c.unfolded.delete(id);
    } else {
      c.folded.delete(id);
      c.unfolded.add(id);
    }
    redraw(c);
  };
  on(
    "thread-fold",
    click((c, el) => turn(c, el.dataset.thread, c.unfolded.has(el.dataset.thread))),
  );
  // An open thread folds from its chat icon, which shows the fold's arrow while the pointer or the focus is on it,
  // and unfolds from its folded row.
  on(
    "thread-fold-open",
    click((c, el) => turn(c, el.dataset.thread, !c.folded.has(el.dataset.thread))),
  );
  // A reply box that holds words keeps its thread unfolded through the resolve; one that holds none closes with it,
  // unless words were typed in it while the resolve was on its way, and the thread folds.
  on(
    "thread-resolve",
    click((c, el) => {
      const thread = el.dataset.thread;
      const key = `reply ${thread}`;
      const box = c.composers.get(key);
      const words = !!(box && box.text);
      if (words) c.unfolded.add(thread);
      else c.unfolded.delete(thread);
      const closing = () => {
        const s = c.composers.get(key);
        if (!words && s && !s.text && !s.sending) close(c, key);
      };
      return act(c, { kind: "resolve", thread }, closing).catch(failed);
    }),
  );
  on(
    "thread-reopen",
    click((c, el) => act(c, { kind: "reopen", thread: el.dataset.thread }).catch(failed)),
  );
  // Rule 611: the mark of the mirrored thread on a thread that exists, which sends all its messages to the twin.
  on(
    "mirror-thread",
    click((c, el) => act(c, { kind: "mirror", thread: el.dataset.thread }).catch(failed)),
  );
  // The checkbox of a new comment that starts the mirrored thread, kept with what the composer holds.
  on("mirror-new", (el, e) => {
    const c = e.type === "change" && thingOf(el);
    const s = c && c.composers.get(el.dataset.key);
    if (!s) return;
    s.mirrored = el.checked;
    store(c, el.dataset.key, s);
  });
  on(
    "versions-toggle",
    click((c, el) => {
      if (!c.versions.delete(el.dataset.message)) c.versions.add(el.dataset.message);
      redraw(c);
    }),
  );
  on("passage-comment", click(openPassage));
  on(
    "text-fold",
    click((c, el) => {
      c.whole = !c.whole;
      const card = el.closest("[data-cd=text]");
      redraw(c);
      if (!c.whole && card && card.isConnected) card.scrollIntoView({ block: "nearest" });
    }),
  );
  on(
    "message-link",
    click((c, el, e) => {
      if (e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      copy(location.origin + el.getAttribute("href"));
    }),
  );
}

// Rule 303: the composer whose kept words hold an upload's placeholder while its field is not drawn, as after the
// inbox's preview moved on, takes put's words, also in session storage; answers whether one held it.
function keptUpload(placeholder, put) {
  for (const c of things.values()) {
    for (const [key, s] of c.composers) {
      if (!s.text.includes(placeholder)) continue;
      s.text = put(s.text);
      store(c, key, s);
      return true;
    }
  }
  return false;
}

// One action as one commit on the thing's comments ref; done changes the composers in the draw that shows it.
const act = (c, action, done) => comment(c.kind, c.name, action).then(() => shown(c, action, done));

// What a write committed is drawn from the comments read as soon as the write and its read of the watch have
// answered, not when the view has read again all it shows, and only then said; done changes the composers first, so
// that one draw shows both. When that read fails, the write is said by the first draw of comments that hold it, and
// the failure as every failed read is.
async function shown(c, action, done) {
  const a = await c.readNow();
  const failure = c.take(a);
  if (done) done();
  c.owe(told(c, action), a.n);
  redrawHost(c);
  // What the page holds is said also where the thing is not shown, as after the inbox moved on.
  const due = c.paid();
  for (const words of due) toast(words);
  if (!due.length && failure) failedRead(null, failure, true);
}

// Whether the page offers to start the mirrored thread, rule 611: on an issue that has a twin, as the view of its
// comments says, while none of its threads is mirrored. Whether a mark lands is the server's to say.
const mirrors = (c) => c.kind === "issue" && !!c.got && c.got.twinned === true && !c.got.threads.some((t) => t.mirrored);

// What the toast of a write says. A mark of the mirrored thread, on a thread or with a new comment, is confirmed as
// a request, with the messages of the thread as the comments read after the write hold them.
function told(c, action) {
  if (action.kind !== "mirror" && !action.mirrored) return `the comments ref of ${esc(c.kind)} <code>${esc(c.name)}</code>: ${DONE[action.kind]}`;
  const t = c.got && c.got.threads.find((x) => (action.thread ? x.id === action.thread : x.mirrored));
  return `<span data-cd="mirror-confirm">requested this thread (${esc(plural(t ? messagesOf(t).length : 1, "message"))}) to be mirrored</span>`;
}

// A post of white space alone sends nothing. While a post is on its way its composer says so and posts nothing more.
// Once it is written, a composer whose field still holds what it posted is emptied, or closed for a reply or a
// passage, in the draw that shows the comment; one written in meanwhile keeps what it holds. A refusal keeps the
// text, with its words.
function post(c, el) {
  const key = el.dataset.key;
  const s = c.composers.get(key);
  if (!s || s.sending) return;
  const body = s.text;
  if (!body.trim()) {
    const field = fieldOf(c, key);
    if (field) field.focus();
    return;
  }
  if (s.thread) c.unfolded.add(s.thread);
  let action = { kind: "reply", thread: s.thread, body };
  // A tick is sent as it stands, also once the page offers the mirror no more: the server says why it does not land.
  if (key === "new") action = s.mirrored ? { kind: "thread", body, mirrored: true } : { kind: "thread", body };
  else if (key.startsWith("passage ")) {
    const at = (line) => line + s.textLine - 1;
    action = { kind: "thread", body, anchor: { startLine: at(s.lines[0]), endLine: at(s.lines[1]), blob: s.blob } };
    if (s.quote) action.quote = s.quote;
  }
  Object.assign(s, { sending: true, error: null });
  redrawHost(c);
  return comment(c.kind, c.name, action).then(
    () =>
      shown(c, action, () => {
        s.sending = false;
        if (c.composers.get(key) !== s || s.text !== body) return;
        if (key === "new") {
          s.text = "";
          s.mirrored = false;
          store(c, key, s);
        } else close(c, key);
        // The field drawn now, of this thing alone, is emptied too, so that the redraw keeps nothing of it.
        const field = fieldOf(c, key);
        if (field) field.value = "";
      }),
    (err) => {
      Object.assign(s, { sending: false, error: err.message, status: err.status });
      redrawHost(c);
    },
  );
}

// ==== a comment on a passage: the words selected in a block, or its first sentence

function selected() {
  const sel = getSelection();
  return sel && sel.rangeCount && !sel.isCollapsed ? sel.getRangeAt(0).cloneRange() : null;
}

// A composer on other lines that holds no words gives way to the one opened; one that holds words stays.
function openPassage(c, el, e) {
  if (!c.got || c.got.textLine == null) return;
  const block = el.parentElement;
  const range = e.detail && pressed && pressed.button === el ? pressed.range : selected();
  pressed = null;
  const p = passageOf(block, range, c.source);
  if (!p) return;
  const key = `passage ${p.lines[0]}-${p.lines[1]}`;
  for (const [other, s] of [...c.composers]) if (other.startsWith("passage ") && other !== key && !s.text) close(c, other);
  const was = c.composers.get(key);
  // A composer on its way stays as it is; another takes the quote and the text of this press, so that words
  // selected again comment on the text as it is now.
  const s = was && was.sending ? was : Object.assign(was || { text: "" }, { error: null, lines: p.lines, quote: p.quote, blob: c.got.blob, textLine: c.got.textLine });
  c.composers.set(key, s);
  store(c, key, s);
  c.whole = true;
  redrawHost(c);
  const field = fieldOf(c, key);
  if (field) field.focus();
}

// The pieces of text of the root inside the range, each a text node with the part of it that is inside, leaving out
// what the page added.
function pieces(root, range) {
  const out = [];
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    if (n.parentElement.closest(ADDED) || !range.intersectsNode(n)) continue;
    const from = n === range.startContainer ? range.startOffset : 0;
    const to = n === range.endContainer ? range.endOffset : n.nodeValue.length;
    if (to > from) out.push({ node: n, from, to });
  }
  return out;
}
const textOf = (parts) => parts.map((p) => p.node.nodeValue.slice(p.from, p.to)).join("");
const normal = (words) => words.replace(/\s+/g, " ").trim();
const cut = (words) => [...words].slice(0, QUOTE).join("").trim();
const linesOf = (el) => [Number(el.dataset.ls), Number(el.dataset.le)];

// The line of the text a point in a block is on, as [line, own lines]: the line its innermost block starts on, and
// the line breaks before the point in that block's own words; a block of one line, as a row of a table, is that
// line, and a fenced code block starts after its fence. The own words of a block are those outside the blocks nested
// in it, which are their own, and its own lines run from its first line to its last line of own words, before the
// first block nested in it; source is the text the blocks were rendered from, whose blank lines, as a list item keeps
// at its end, hold no words. Own words whose rendered text holds fewer line breaks than their lines hold line
// endings, as where a code span or a link's title crosses one, tell no line of a word: the line is null, and the
// block's own lines stand for it.
function ownLines(holder, source) {
  const [ls, le] = linesOf(holder);
  const nested = holder.querySelector("[data-ls]");
  let last = nested ? Math.max(ls, Number(nested.dataset.ls) - 1) : le;
  while (source && last > ls && !(source[last - 1] || "").trim()) last -= 1;
  return [ls, last];
}
const ownText = (holder, range) =>
  textOf(pieces(holder, range).filter((p) => p.node.parentElement.closest("[data-ls]") === holder));
const breaks = (words) => (words.match(/\n/g) || []).length;
function lineAt(block, node, offset, source) {
  const near = (node.nodeType === 1 ? node : node.parentElement).closest("[data-ls]");
  const holder = near && block.contains(near) ? near : block;
  const [ls, le] = linesOf(holder);
  if (ls === le) return [ls, [ls, ls]];
  const own = ownLines(holder, source);
  const all = document.createRange();
  all.selectNodeContents(holder);
  if (holder.tagName !== "PRE" && breaks(ownText(holder, all).trim()) < own[1] - own[0]) return [null, own];
  const before = document.createRange();
  before.selectNodeContents(holder);
  before.setEnd(node, offset);
  let fence = 0;
  if (holder.tagName === "PRE") fence = le - ls + 1 > holder.textContent.replace(/\n$/, "").split("\n").length ? 1 : 0;
  return [Math.min(le, ls + fence + breaks(ownText(holder, before))), own];
}

// The lines of the text and the quote of a comment on the block: of the words of the range inside it, or of its
// first sentence (a table's first row, a code block's first line) when the range holds none of it.
function passageOf(block, range, source) {
  const all = document.createRange();
  all.selectNodeContents(block);
  let parts = [];
  if (range && range.compareBoundaryPoints(Range.END_TO_START, all) < 0 && range.compareBoundaryPoints(Range.START_TO_END, all) > 0) {
    const inside = range.cloneRange();
    if (inside.compareBoundaryPoints(Range.START_TO_START, all) < 0) inside.setStart(all.startContainer, all.startOffset);
    if (inside.compareBoundaryPoints(Range.END_TO_END, all) > 0) inside.setEnd(all.endContainer, all.endOffset);
    parts = pieces(block, inside);
  }
  if (!normal(textOf(parts))) parts = firstSentence(block, all);
  const text = textOf(parts);
  if (!normal(text)) return null;
  // The lines are those of the first and the last character that is not white space, or the own lines of the block
  // that holds one when its words tell no line.
  const start = parts.findIndex((p) => /\S/.test(p.node.nodeValue.slice(p.from, p.to)));
  const end = parts.findLastIndex((p) => /\S/.test(p.node.nodeValue.slice(p.from, p.to)));
  const first = parts[start];
  const last = parts[end];
  const [from, opens] = lineAt(block, first.node, first.from + first.node.nodeValue.slice(first.from, first.to).search(/\S/), source);
  const tail = last.node.nodeValue.slice(last.from, last.to);
  const [to, closes] = lineAt(block, last.node, last.from + tail.trimEnd().length, source);
  const a = from == null ? opens[0] : from;
  const b = to == null ? closes[1] : to;
  return { lines: [Math.min(a, b), Math.max(a, b)], quote: cut(normal(text)) };
}

function firstSentence(block, all) {
  const scope = block.tagName === "TABLE" ? block.querySelector("tr") || block : block;
  const whole = document.createRange();
  whole.selectNodeContents(scope);
  const parts = pieces(scope, scope === block ? all : whole);
  const text = textOf(parts);
  const from = text.search(/\S/);
  if (from < 0) return [];
  let to = text.length;
  if (block.tagName === "PRE") {
    const end = text.indexOf("\n", from);
    if (end >= 0) to = end;
  } else if (scope === block) {
    const m = /[.!?](?=\s|$)/.exec(text.slice(from));
    if (m) to = from + m.index + 1;
  }
  // The parts again, cut to the characters from..to of their joined text.
  const out = [];
  let at = 0;
  for (const p of parts) {
    const size = p.to - p.from;
    const lo = Math.max(from, at);
    const hi = Math.min(to, at + size);
    if (hi > lo) out.push({ node: p.node, from: p.from + lo - at, to: p.from + hi - at });
    at += size;
  }
  return out;
}

// ==== where each thread sits, and the drawing

const firstAt = (t) => Date.parse((t.events[0] || {}).at) || 0;
const byTime = (a, b) => firstAt(a) - firstAt(b) || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
const placeOf = (t) => (t.anchor ? (t.outdated ? t.place : t.position) : null);

// The blocks of the shown text that take comments, each top level block and each item of a top level list.
function blockList(md) {
  const out = [];
  for (const el of md.children) {
    if (el.tagName === "UL" || el.tagName === "OL") out.push(...el.querySelectorAll(":scope > li"));
    else if (BLOCKS.test(el.tagName) && !el.matches("[data-cd=header]")) out.push(el);
  }
  return out.filter((b) => b.dataset.ls);
}

// The last block that holds any of the lines of the text, counted from its first line.
function blockOf(blocks, lines) {
  let found = null;
  for (const b of blocks) {
    const [ls, le] = linesOf(b);
    if (ls <= lines[1] && le >= lines[0]) found = b;
  }
  return found;
}

// What the page added to a text it drew before is taken out, so that a text is decorated once whoever drew it.
function strip(md) {
  for (const el of md.querySelectorAll(ADDED)) el.remove();
  for (const mark of md.querySelectorAll("mark.comments-mark")) {
    const holder = mark.parentNode;
    mark.replaceWith(...mark.childNodes);
    holder.normalize();
  }
}

// What the address names, as the comments read: the thread, the message, and what is missing.
function target(c) {
  if (!c.mark || !c.got) return null;
  const { thread, message } = c.mark;
  const t = c.got.threads.find((x) => x.id === thread);
  if (!t) return { missing: `This ${c.kind} holds no thread ${thread}.` };
  if (message == null) return { thread: t };
  if (message < 1 || message > messagesOf(t).length) return { thread: t, missing: `Thread ${thread} of this ${c.kind} holds no comment ${message}.` };
  return { thread: t, message };
}

// Draws the comments into a scope a view has just drawn, or drew before: its .comments-slot gets the section, and its
// text body the threads on lines under their blocks. o.text is the text the body was rendered from; o.fold the text
// of an issue, which folds when it is long; o.at the version of main the text was read at, where the view reads the
// text apart from the comments. A passage takes comments, and a thread on lines sits under its block, only while the
// text and the comments are of one commit, since its lines are those of the comments' commit; until then, and while
// the text is being edited, the threads on lines stand in the section. Last it gives the toast a write owes.
function paint(c, scope, o) {
  if (o.at !== undefined) c.textAt = o.at;
  if (o.text !== undefined) c.source = o.text == null ? null : o.text.split("\n");
  const body = scope.querySelector("[data-cd=text-body]");
  const md = body ? body.querySelector(":scope > .cd-md") || body : null;
  if (md) strip(md);
  const editing = !!body && edited(body);
  const placed = !!c.got && c.got.textLine != null && !editing;
  const blocks = md && placed ? blockList(md) : [];
  const open = placed && c.got.main === c.textAt;
  if (md) md.classList.toggle("comments-text", open && blocks.length > 0);
  const toText = (place) => [place.startLine - c.got.textLine + 1, place.endLine - c.got.textLine + 1];
  const under = new Map();
  const loose = [];
  for (const t of c.got ? [...c.got.threads].sort(byTime) : []) {
    const at = placeOf(t);
    const b = at && open ? blockOf(blocks, toText(at)) : null;
    if (!b) loose.push(t);
    else under.set(b, [...(under.get(b) || []), t]);
  }
  const passages = new Map();
  const astray = [];
  for (const [key, s] of c.composers) {
    if (!key.startsWith("passage ")) continue;
    // A composer kept by a page of before 1.5.0 names a commit and no text; its lines are drawn on the text shown.
    if (open && s.blob == null && !s.sending) {
      s.blob = c.got.blob;
      s.textLine = c.got.textLine;
      delete s.commit;
      store(c, key, s);
    }
    const b = c.got ? blockOf(blocks, s.lines) : null;
    if (b) passages.set(b, [...(passages.get(b) || []), [key, s]]);
    else astray.push([key, s]);
  }
  const aim = target(c);
  const inText = passages.size > 0 || [...under.values()].some((list) => list.some((t) => c.composers.has(`reply ${t.id}`)));
  if (aim && aim.thread && [...under.values()].some((list) => list.includes(aim.thread))) c.whole = true;

  const slot = scope.querySelector(".comments-slot");
  if (slot) slot.innerHTML = sectionHtml(c, loose, astray, aim);

  for (const b of blocks) {
    const list = under.get(b) || [];
    const mine = passages.get(b) || [];
    if (open) {
      // Made as an element, since HTML parsed into a table would put a button outside it.
      const button = Object.assign(document.createElement("button"), { type: "button", className: "comments-pbtn", title: "Comment on this passage: the words you selected in it, or its first sentence", innerHTML: IC.comment });
      Object.assign(button.dataset, { cd: "passage-comment", do: "passage-comment", line: String(linesOf(b)[0]), thing: c.id });
      button.setAttribute("aria-label", "Comment on this passage");
      b.classList.add("comments-blk");
      b.append(button);
    }
    for (const t of list) if (t.quote) markQuote(b, t.quote, t.id, t.state === "resolved");
    if (!list.length && !mine.length) continue;
    const html = `<div class="comments-under" data-keep="under:${linesOf(b)[0]}">${list.map((t) => threadHtml(c, t, aim)).join("")}${mine.map(([key, s]) => passageHtml(c, key, s)).join("")}</div>`;
    b.insertAdjacentHTML(b.tagName === "LI" ? "beforeend" : "afterend", html);
  }
  if (body && o.fold != null) fold(c, body, o.fold, inText);
  for (const field of scope.querySelectorAll("textarea[data-cd=cmp-text]")) field.addEventListener("keydown", submitOnKeys);
  if (aim && !c.scrolled) {
    c.scrolled = true;
    const find = () => (aim.message ? document.querySelector(`[data-cd=thread][data-thread="${CSS.escape(aim.thread.id)}"] [data-cd=message][data-number="${aim.message}"]`) : aim.thread ? document.querySelector(`[data-cd=thread][data-thread="${CSS.escape(aim.thread.id)}"]`) : document.querySelector("[data-cd=address-missing]"));
    // After the redraw that may hold this one has kept the reader's place.
    requestAnimationFrame(() => {
      const el = find();
      if (el) el.scrollIntoView({ block: "center" });
    });
  }
  for (const words of c.paid()) toast(words);
}

// Ctrl or Cmd with Enter posts what the composer holds, as its button does.
function submitOnKeys(e) {
  if (!(e.ctrlKey || e.metaKey) || e.key !== "Enter") return;
  e.preventDefault();
  const button = e.target.closest("[data-cd=composer]").querySelector("[data-cd=cmp-submit]");
  if (button) button.click();
}

// A text that holds a composer, or the thread an address names, is shown whole, and no fold is offered over a
// composer.
function fold(c, body, text, holds) {
  const card = body.parentElement;
  for (const old of card.querySelectorAll(":scope > .comments-fold")) old.remove();
  body.classList.remove("comments-folded");
  if (text.length <= LONG || holds) return;
  if (!c.whole) body.classList.add("comments-folded");
  const lines = text.replace(/\n+$/, "").split("\n").length;
  body.insertAdjacentHTML("afterend", `<div class="comments-fold"><button type="button" class="btn sm" data-cd="text-fold" data-do="text-fold" ${owner(c)} aria-expanded="${c.whole}">${c.whole ? "Fold the text" : `Show the whole text, ${esc(plural(lines, "line"))}`}</button></div>`);
}

// The words a thread quotes, marked where the block holds them first, a piece in each text node they run through.
function markQuote(block, quote, id, resolved) {
  const all = document.createRange();
  all.selectNodeContents(block);
  const parts = pieces(block, all);
  const text = textOf(parts);
  const found = new RegExp(quote.split(" ").map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("\\s+"), "u").exec(text);
  if (!found) return;
  const from = found.index;
  const to = from + found[0].length;
  let at = 0;
  for (const p of parts) {
    const size = p.to - p.from;
    const lo = Math.max(from, at) - at;
    const hi = Math.min(to, at + size) - at;
    at += size;
    if (hi <= lo) continue;
    let node = p.node;
    if (lo > 0) node = node.splitText(lo);
    if (hi - lo < node.nodeValue.length) node.splitText(hi - lo);
    const mark = document.createElement("mark");
    mark.className = `comments-mark${resolved ? " resolved" : ""}`;
    mark.dataset.cd = "passage-mark";
    mark.dataset.thread = id;
    node.replaceWith(mark);
    mark.append(node);
  }
}

function sectionHtml(c, loose, astray, aim) {
  const w = WORDS[c.kind];
  const all = c.got ? c.got.threads : [];
  const open = all.filter((t) => t.state === "open").length;
  const inText = all.length - loose.length;
  const counts = all.length ? [open ? plural(open, "open thread") : "", all.length > open ? `${all.length - open} resolved` : ""].filter(Boolean).join(", ") : "none yet";
  const placed = inText ? `. ${plural(inText, "thread")} on ${w.text} ${inText === 1 ? "stands" : "stand"} above, under ${inText === 1 ? "its passage" : "their passages"}` : "";
  const said = c.got ? `${counts}${placed}` : "";
  const head = `<h3 class="comments-h" data-cd="comments-head">${IC.comment}${w.head}<span class="muted">${esc(said)}</span></h3>`;
  const missing = aim && aim.missing ? `<p class="notice comments-missing" data-cd="address-missing">${esc(aim.missing)}</p>` : "";
  const section = (inner) => `<section class="comments" data-cd="comments" data-kind="${esc(c.kind)}" data-name="${esc(c.name)}">${head}${inner}</section>`;
  if (c.problem) {
    // A composer that holds text stays, with it, while the comments cannot be read; no other control to comment shows.
    const kept = [...c.composers].filter(([, s]) => s.text).map(([key, s]) => keptHtml(c, key, s)).join("");
    return section(`<p class="notice fail comments-problem" data-cd="comments-problem">${esc(c.problem.message)}</p>${kept}`);
  }
  const failure = c.failure ? failedLine("the comments", c.failure) : "";
  const ids = new Set(all.map((t) => t.id));
  // A reply to a thread the comments no longer hold stays with what is typed in it, to be copied or cancelled.
  const orphans = [...c.composers].filter(([key, s]) => key.startsWith("reply ") && c.got && !ids.has(s.thread)).map(([key, s]) => keptHtml(c, key, s)).join("");
  const elsewhere = astray.map(([key, s]) => passageHtml(c, key, s)).join("");
  // Rule 611: the mirrored thread stands in a block of its own above the other threads.
  const mirrored = loose.filter((t) => t.mirrored).map((t) => mirroredHtml(c, t, aim)).join("");
  const threads = loose.filter((t) => !t.mirrored).map((t) => threadHtml(c, t, aim)).join("");
  return section(`${missing}${failure}${mirrored}${threads ? `<div class="comments-list">${threads}</div>` : ""}${orphans}${elsewhere}<div class="comments-new">${composerHtml(c, "new", c.composers.get("new"))}</div>`);
}

// The block of the mirrored thread: its caption, how many of its messages are not synced yet, and the thread, which
// folds as every open thread does.
function mirroredHtml(c, t, aim) {
  const waiting = messagesOf(t).filter((m) => !m.comment).length;
  const left = waiting ? `<span class="comments-mirrored-left" data-cd="mirrored-left">${esc(plural(waiting, "message"))} not synced</span>` : "";
  return `<div class="comments-mirrored" data-cd="mirrored-thread" data-thread="${esc(t.id)}"><p class="comments-mirrored-cap">${IC.loop}<b>Mirrored thread</b><span class="muted">Its messages are also the comments of this issue's twin.</span><span class="grow"></span>${left}</p>${threadHtml(c, t, aim)}</div>`;
}

// A composer kept without its thread or its block, under the words of what it was for.
function keptHtml(c, key, s) {
  const what = key === "new" ? "" : key.startsWith("passage ") ? `Your comment on "${esc(s.quote)}"` : `Your reply in thread ${esc(s.thread)}`;
  return `<div class="comments-kept">${what ? `<p class="comments-kept-cap">${what}</p>` : ""}${composerHtml(c, key, s)}</div>`;
}

function passageHtml(c, key, s) {
  const quote = s.quote ? `<span class="comments-on" data-cd="thread-quote"><span class="th-loc">On</span><span class="th-quote" title="${esc(s.quote)}">"${esc(s.quote)}"</span></span>` : `<span class="th-loc">On ${esc(lineWords(s.lines[0] + s.textLine - 1, s.lines[1] + s.textLine - 1))}</span>`;
  return `<div class="comments-passage" data-cd="passage"><div class="thread comments-thread comments-new-thread"><div class="th-head static"><span class="comments-icon">${IC.comment}</span>${quote}<span class="grow"></span><span class="th-n">a new thread</span></div><div class="comments-pcmp">${composerHtml(c, key, s)}</div></div></div>`;
}

function composerHtml(c, key, s) {
  const reply = key.startsWith("reply ");
  const passage = key.startsWith("passage ");
  const placeholder = key === "new" ? WORDS[c.kind].placeholder : passage ? "Comment on this passage" : "Write a reply";
  const k = esc(key);
  const mine = `${owner(c)} data-key="${k}"`;
  const thing = `${FOLDER[c.kind]}/${c.name}`;
  const again = s.error && passage && s.status === 400 ? '<p class="ck-hint comments-again">To comment on the text as it is now, select the words again and press the button of their paragraph.</p>' : "";
  const error = s.error ? `<p class="notice fail comments-err" data-cd="cmp-error">${esc(s.error)}</p>${again}` : "";
  const cancel = key === "new" ? "" : `<button type="button" class="btn sm" data-cd="cmp-cancel" data-do="cmp-cancel" ${mine}>Cancel</button>`;
  const sending = s.sending ? ' data-state="sending" aria-busy="true"' : "";
  // A box the reader ticked stays, ticked, where the page offers the mirror no more, so that it can be unticked.
  const mirror = key === "new" && (mirrors(c) || s.mirrored) ? `<label class="comments-mirror-new" title="Post this comment as the first message of the mirrored thread: its messages are also the comments of this issue's twin"><input type="checkbox" data-cd="mirror-new" data-do="mirror-new" ${mine}${s.mirrored ? " checked" : ""}${s.sending ? " disabled" : ""}>Mirror this thread</label>` : "";
  // The parser drops the first line break after the opening tag of a textarea, so one is given to it.
  return `<div class="composer comments-cmp" data-cd="composer" data-thread="${reply ? esc(s.thread) : ""}" ${mine}${sending}>${error}<textarea class="cmp-text" data-cd="cmp-text" data-do="cmp-text" ${mine} data-keep="${esc(keepOf(c, key))}" data-attach="${esc(thing)}" rows="3" placeholder="${esc(placeholder)}" aria-label="${esc(placeholder)}">\n${esc(s.text)}</textarea><div class="cmp-foot">${attachButton(thing, `data-do="attach" ${mine}`)}<span class="cmp-hint">Markdown. Kept in the comments ref of the ${esc(c.kind)}, not in its file.</span><span class="grow"></span>${mirror}${cancel}<button type="button" class="btn sm primary" data-cd="cmp-submit" data-do="cmp-submit" ${mine}${s.sending || uploadingIn(s.text) ? " disabled" : ""}>${s.sending ? "Sending" : reply ? "Reply" : "Comment"}</button></div></div>`;
}

function threadHtml(c, t, aim) {
  const resolved = t.state === "resolved";
  const at = placeOf(t) || (t.anchor ? t.anchor : null);
  let where = '<span class="th-loc">A comment</span>';
  if (t.anchor && t.quote) where = `<span class="comments-on" data-cd="thread-quote"><span class="th-loc">On</span><span class="th-quote" title="${esc(t.quote)}">"${esc(t.quote)}"</span></span>`;
  else if (at) where = `<span class="th-loc">On ${esc(lineWords(at.startLine, at.endLine))}</span>`;
  const labels = [];
  if (t.outdated) labels.push(`<span class="lbl lbl-outdated" data-cd="thread-outdated" title="Its lines have changed since it was written">${t.place ? "outdated: its lines changed" : "outdated: its lines are gone"}</span>`);
  if (resolved) labels.push(`<span class="lbl lbl-resolved" data-cd="thread-resolved">${IC.check}Resolved</span>`);
  if (t.mirrored) labels.push('<span class="lbl comments-mirror-lbl" data-cd="thread-mirrored" title="Its messages are also the comments of the twin">Mirrored</span>');
  if (t.waiting) labels.push('<span class="lbl comments-waiting" data-cd="thread-waiting" title="Its last word is the agent\'s, so it waits on you">waiting for you</span>');
  const key = `reply ${t.id}`;
  const rc = c.composers.get(key);
  const id = esc(t.id);
  // A resolved thread folds as on a review, and an open one that the reader folded from its chat icon, but never over
  // its open reply box, so that no box is ever hidden.
  const folds = resolved && !rc;
  const shut = !resolved && !rc && c.folded.has(t.id);
  const open = shut ? false : !folds || c.unfolded.has(t.id);
  const count = `<span class="grow"></span><span class="th-n">${esc(plural(messagesOf(t).length, "comment"))}</span>`;
  const fold = `${owner(c)} data-thread="${id}"`;
  const said = t.anchor && t.quote ? `on "${t.quote}"` : at ? `on ${lineWords(at.startLine, at.endLine)}` : "on the whole";
  const icon = resolved || rc ? `<span class="comments-icon">${IC.comment}</span>` : `<button type="button" class="comments-foldicon" data-cd="thread-fold-open" data-do="thread-fold-open" ${fold} aria-expanded="true" aria-label="${esc(`Fold the thread ${said}`)}" title="Fold the thread"><span class="comments-fi-talk">${IC.comment}</span><span class="comments-fi-fold">${I.down}</span></button>`;
  let head = `<div class="th-head static">${icon}${where}${labels.join("")}${count}</div>`;
  if (folds) head = foldHead(t, open, `data-cd="thread-fold" data-do="thread-fold" ${fold}`, `${where}${labels.join("")}${open ? count : ""}`, "comment");
  // A comment of the agent's side that came in since the reader folded the thread marks its row, as a review marks a
  // thread with the agent's news: one past the comments the thread held then, by its number in the thread's log.
  const news = shut && messagesOf(t).some((m) => m.number > c.folded.get(t.id) && m.role === "agent");
  const dot = '<span class="tdot" data-cd="thread-new" title="New since you folded it"></span>';
  if (shut) head = foldHead(t, false, `data-cd="thread-fold-open" data-do="thread-fold-open" ${fold}`, `${news ? dot : ""}${where}${labels.join("")}`, "comment");
  const marked = aim && aim.thread === t && !aim.message && !aim.missing ? " addressed" : "";
  const attrs = `data-cd="thread" data-thread="${id}" data-state="${esc(t.state)}"${t.outdated ? ' data-outdated="true"' : ""} data-keep="thread:${id}"`;
  const cls = `thread comments-thread${resolved ? " resolved" : ""}${t.outdated ? " outdated" : ""}${open ? "" : " collapsed"}${marked}`;
  if (!open) return `<div class="${cls}" ${attrs}>${head}</div>`;
  const numbers = messageNumbers(t);
  const events = t.events
    .map((e, i) => {
      if (e.type === "message") return messageHtml(c, t, e, numbers.get(i), aim);
      return e.type === "resolve" || e.type === "reopen" ? stateEventHtml(e) : "";
    })
    .join("");
  // Rule 611: a mirrored thread does not resolve, so it has no Resolve; an open thread on the whole issue takes the
  // mark while the page offers it.
  let toggle = resolved ? `<button type="button" class="btn sm" data-cd="thread-reopen" data-do="thread-reopen" ${owner(c)} data-thread="${id}">Open again</button>` : `<button type="button" class="btn sm" data-cd="thread-resolve" data-do="thread-resolve" ${owner(c)} data-thread="${id}">Resolve</button>`;
  if (t.mirrored) toggle = "";
  const mark = !resolved && !t.anchor && mirrors(c) ? `<button type="button" class="btn sm" data-cd="mirror-thread" data-do="mirror-thread" ${owner(c)} data-thread="${id}" title="Make this the mirrored thread: all its messages are posted as comments of this issue's twin">Mirror</button>` : "";
  const reply = rc ? composerHtml(c, key, rc) : resolved ? '<span class="grow"></span>' : `<button type="button" class="reply-fake" data-cd="thread-reply" data-do="thread-reply" ${owner(c)} data-thread="${id}">Write a reply</button>`;
  return `<div class="${cls}" ${attrs}>${head}${t.outdated ? outdatedHtml(t) : ""}<div class="th-msgs">${events}</div><div class="th-foot${rc ? " has-cmp" : resolved ? " end" : ""}">${reply}${mark}${toggle}</div></div>`;
}

// A message in the shell of a review's, its time a link to its address, whose click copies it. Rule 611: a message
// of the mirrored thread that holds no address of its comment says that it is not synced, and a message that an
// edit changed shows its earlier versions, the oldest first, once the reader unfolds them.
function messageHtml(c, t, e, number, aim) {
  const address = `${href(c.kind, c.name)}/thread/${encodeURIComponent(t.id)}/${number}`;
  const marked = aim && aim.thread === t && aim.message === number ? " addressed" : "";
  const render = (text) => R.renderBody(text || "", [], { doc: c.got.path, things: true, assets: true });
  const pending = t.mirrored && !e.comment ? '<span class="lbl comments-notsynced" data-cd="not-synced" title="Not posted as a comment of the twin yet">not synced</span>' : "";
  return messageShell(e, { cls: marked, attrs: ` data-number="${number}"`, when: messageLink(e.at, address, `data-do="message-link" ${owner(c)}`), after: pending, body: `${render(e.body)}${versionsHtml(c, t, e, render)}` });
}

function versionsHtml(c, t, e, render) {
  const earlier = e.versions || [];
  if (!earlier.length) return "";
  const key = `${t.id} ${e.id}`;
  const open = c.versions.has(key);
  const texts = open ? earlier.map((text, i) => `<div class="comments-version" data-cd="message-version"><span class="comments-version-n">Version ${i + 1}</span>${render(text)}</div>`).join("") : "";
  return `<div class="comments-versions" data-cd="message-versions"><button type="button" class="comments-versions-btn" data-cd="versions-toggle" data-do="versions-toggle" ${owner(c)} data-message="${esc(key)}" aria-expanded="${open}">${open ? I.down : I.right}Edited: ${esc(plural(earlier.length, "earlier version"))}</button>${texts}</div>`;
}

// ==== for the views

// The counts of every thing's threads, as GET /api/comments gives them, or the failure of the read: a view keeps the
// marks it drew while the read fails.
const readMarks = () =>
  summary().then(
    (marks) => ({ marks }),
    (failure) => ({ failure }),
  );

// The marks of a row or a card, from what GET /api/comments counts for its thing: its open threads and those whose
// last word is the agent's, which wait on the reviewer; nothing while none is open.
function threadMarks(n) {
  if (!n || !n.open) return "";
  const open = `<span class="ck-mark comments-rmark" data-cd="threads-mark" data-n="${n.open}" title="Open threads in its comments">${IC.comment}${esc(plural(n.open, "open thread"))}</span>`;
  const waiting = n.waiting ? `<span class="ck-mark comments-rwait" data-cd="waiting-mark" data-n="${n.waiting}" title="Open threads whose last word is the agent's: they wait on you">${n.waiting} waiting for you</span>` : "";
  return open + waiting;
}
