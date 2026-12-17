// The commands of the page and the palette over them, as the Tool finder of Google Docs: Alt+/ (Option+/ on a Mac)
// or Ctrl+Q, anywhere, a field included, opens a list of every command that applies to the page shown, which typing a
// part of a name narrows. A command is what a key or a control of the page does, named: the page's keys, the pages
// of the top bar, the settings and some actions of a control. Each view registers its own in mount, beside the code
// they run, never while its module loads, and the top bar those of every page.
// Takes esc from state.js and menu, menuOpen, closeMenuBack, hideHelp, swallowSecond, zoomedElement and toast from
// ui.js.
// Offers command, commands, ranked, openPalette, closePalette, paletteOpen, clicking and isPaletteKey.
import { esc } from "./state.js";
import { menu, menuOpen, closeMenuBack, hideHelp, swallowSecond, zoomedElement, toast } from "./ui.js";

export { command, commands, ranked, openPalette, closePalette, paletteOpen, clicking, isPaletteKey };

// A command: id, which a later command of the same id replaces; title, the words shown; words, more names it is
// found by; keys, the key that does the same, shown beside it as the shortcuts dialog writes it; where, the page it
// belongs to, or none for every page; when(), whether it applies now; run(), what it does; field, true for a command
// of a key that acts in a field too, as a zoom of the text being edited.
const registered = [];

function command(c) {
  const at = registered.findIndex((x) => x.id === c.id);
  if (at >= 0) registered.splice(at, 1);
  registered.push(c);
}

const applies = (c) => !c.when || !!c.when();

// The commands that apply now: those of the page first, in the order registered, then those of every page.
function commands() {
  const now = registered.filter(applies);
  return [...now.filter((c) => c.where), ...now.filter((c) => !c.where)];
}

// Of the commands given, those that the typed words find, the best first: a title that starts with them, then a
// name each typed word begins a word of, then a name that holds each typed word, then a title that holds the
// typed letters in their order, as "zm" finds Zoom. Ties keep the order given.
const WORD = /[\p{L}\p{Nd}]+/gu;
function ranked(list, typed) {
  const q = String(typed || "")
    .toLowerCase()
    .trim();
  if (!q) return list.slice();
  const parts = q.split(/\s+/);
  const letters = q.replace(/\s+/g, "");
  const tier = (c) => {
    const title = c.title.toLowerCase();
    const names = `${title} ${String(c.words || "").toLowerCase()}`;
    const words = names.match(WORD) || [];
    if (title.startsWith(q)) return 0;
    if (parts.every((p) => words.some((w) => w.startsWith(p)))) return 1;
    if (parts.every((p) => names.includes(p))) return 2;
    let i = 0;
    for (const ch of title) if (ch === letters[i]) i += 1;
    return i === letters.length ? 3 : -1;
  };
  return list
    .map((c, i) => ({ c, i, t: tier(c) }))
    .filter((x) => x.t >= 0)
    .sort((a, b) => a.t - b.t || a.i - b.i)
    .map((x) => x.c);
}

// A command that presses the control a selector finds, as a click on it does, while the page shows it, a zoomed
// text does not cover it and it is not off: {when, run}, to spread into a command.
function clicking(selector) {
  const found = () => {
    const el = document.querySelector(selector);
    const over = zoomedElement();
    return el && !el.disabled && el.getClientRects().length && (!over || over.contains(el)) ? el : null;
  };
  return { when: () => !!found(), run: () => found() && found().click() };
}

// The palette's keys, as Google Docs has them: Alt+/, by the character it types, or on a Mac Option+/, which types
// ÷ at the place of the slash; and Ctrl+Q, the Control key on a Mac too, by its letter, or by its place where the
// layout types no Latin letter there. So a layout keeps its own keys at those places, as Ctrl+A on AZERTY or
// Option+- typing an en dash on a German Mac.
function isPaletteKey(e) {
  if (e.metaKey) return false;
  if (e.altKey && !e.ctrlKey) return e.key === "/" || (e.code === "Slash" && e.key === "÷");
  if (e.ctrlKey && !e.altKey && !e.shiftKey) return /^[a-z]$/i.test(e.key) ? e.key.toLowerCase() === "q" : e.code === "KeyQ";
  return false;
}

const kbd = (k) =>
  k
    .split(" ")
    .map((x) => `<kbd>${esc(x)}</kbd>`)
    .join(" ");

const rowId = (c) => `ck-cmd-${c.id}`;
function rowHtml(c, k) {
  const keys = c.keys ? `<span class="ck-cmd-keys" data-cd="command-keys">${kbd(c.keys)}</span>` : "";
  const where = c.where ? `<span class="muted-sm ck-cmd-where">${esc(c.where)}</span>` : "";
  return `<button type="button" class="tk-mi${k === 0 ? " on" : ""}" id="${esc(rowId(c))}" data-cd="command" data-id="${esc(c.id)}" role="option" tabindex="-1" aria-selected="${k === 0}"><span class="t">${esc(c.title)}</span>${where}${keys}</button>`;
}

// The palette's popover while it is open.
let open = null;
const paletteOpen = () => !!(open && open.isConnected);

// The focus goes back where it was, found again where a redraw drew it anew, with no scroll, as a popover's does.
function closePalette() {
  if (!paletteOpen()) return false;
  open = null;
  closeMenuBack();
  return true;
}

const typing = () => !!(document.activeElement && document.activeElement.closest && document.activeElement.closest("input, textarea, select, [contenteditable]"));

// The palette, at the top of the window in its middle. A popover open under it closes first, giving the focus back
// to its control, and the words of a question mark go, the focus left where it is, so that Escape is the palette's. A command runs once the palette has closed and the focus is back, and only where it still applies;
// a command of a key runs as its key does, from no field, so that the keys typed after it are keys and not text in
// a field it moved away from, unless it acts in a field too.
function openPalette() {
  hideHelp();
  closeMenuBack();
  const width = Math.min(560, innerWidth - 16);
  const at = { left: (innerWidth - width) / 2, top: 48, bottom: 56 };
  // An anchor in no page, so that no press on the page counts as a press on the palette's control.
  const m = menu(document.createElement("span"), '<input class="tk-find" data-cd="palette-input" placeholder="A command, by a part of its name" aria-label="Find a command" role="combobox" aria-expanded="true" aria-controls="ck-cmd-list" aria-autocomplete="list" autocomplete="off" spellcheck="false"><div class="tk-mlist" id="ck-cmd-list" data-cd="palette-list" role="listbox" aria-label="Commands"></div>', { id: "commands", cls: "ck-palette", at });
  m.dataset.cd = "palette";
  m.setAttribute("role", "dialog");
  m.setAttribute("aria-label", "Commands");
  const input = m.querySelector("input");
  const list = m.querySelector(".tk-mlist");
  let shown = [];
  const mark = (b) => {
    for (const x of list.querySelectorAll("[data-cd=command]")) {
      x.classList.toggle("on", x === b);
      x.setAttribute("aria-selected", String(x === b));
    }
    if (b) input.setAttribute("aria-activedescendant", b.id);
    else input.removeAttribute("aria-activedescendant");
  };
  // The commands are asked anew on each draw, so that what is typed reads the page as it is then.
  const draw = () => {
    shown = ranked(commands(), input.value);
    list.innerHTML = shown.length ? shown.map(rowHtml).join("") : '<div class="tk-cap" data-cd="palette-none">No command matches.</div>';
    mark(list.querySelector("[data-cd=command]"));
  };
  const run = (b) => {
    const c = b && shown.find((x) => x.id === b.dataset.id);
    if (!c) return;
    closePalette();
    if (!applies(c)) {
      toast(`${esc(c.title)} does not apply here any more.`);
      return;
    }
    if (c.keys && !c.field && typing()) document.activeElement.blur();
    c.run();
  };
  input.addEventListener("input", draw);
  input.addEventListener("keydown", (e) => {
    // A key that an input method composes is the input method's.
    if (e.isComposing || e.keyCode === 229) return;
    const rows = [...list.querySelectorAll("[data-cd=command]")];
    const now = rows.findIndex((b) => b.classList.contains("on"));
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const next = rows[Math.max(0, Math.min(rows.length - 1, now + (e.key === "ArrowDown" ? 1 : -1)))];
      mark(next);
      if (next) next.scrollIntoView({ block: "nearest" });
    } else if (e.key === "Enter") {
      e.preventDefault();
      run(rows[now]);
    }
  });
  // A press in the palette keeps the focus in its field.
  m.addEventListener("mousedown", (e) => {
    if (e.target !== input) e.preventDefault();
  });
  // The second press of a double click on a command falls on nothing beneath the palette.
  list.addEventListener("click", (e) => {
    const b = e.target.closest("[data-cd=command]");
    if (b && e.detail === 1) swallowSecond();
    run(b);
  });
  open = m;
  draw();
  return m;
}

// The keys open the palette, or close it, before any field or page sees them. Over a dialog or the large diagram
// they are the field's, and nothing opens; while an input method composes they are its own; a key held down opens or
// closes the palette once.
window.addEventListener(
  "keydown",
  (e) => {
    if (e.isComposing || e.keyCode === 229 || !isPaletteKey(e)) return;
    if (!paletteOpen() && document.querySelector(".modal-back, [data-cd=diagram-backdrop]")) return;
    e.preventDefault();
    e.stopPropagation();
    if (e.repeat || closePalette()) return;
    openPalette();
  },
  true,
);
