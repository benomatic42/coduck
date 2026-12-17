import { CoDuck as R } from "./core.js";
import { esc, S, I, apiUrl, cssEsc, getJson, send, toast, andList } from "./state.js";
import { renderModal, rerender, reload, queued } from "./review.js";
import { zoom, zoomedNow } from "./ui.js";
import { KEY_ITEM, KEY_FORM, VERSION_FORM, UV_INSTALL, DUCKDB_INSTALL, RUN, RUN_DIALOGS, onKey, store, scriptAt, refreshScript, confirmRun, pump, settle, listRuns, cancelOther } from "./runs.js";

export { loadRuntimes, chosenFor, nothingFor, onLabel, runLabel, outputWords, openRunDialog, closeRunDialog, openPicker, pickedScript, choose, addTyped, pickerHtml, openSpec, specHtml, saveSpec, trustHtml, askKey, keyHtml, saveKey, giveUpKey };

function loadRuntimes() {
  if (RUN.asking) return RUN.asking;
  RUN.asking = getJson(`${apiUrl(S.name)}/runtimes`)
    .then(
      (got) => {
        RUN.runtimes = got;
        RUN.error = null;
      },
      (err) => {
        RUN.error = err.message;
      },
    )
    .finally(() => {
      RUN.asking = null;
    });
  return RUN.asking;
}

const versionOrder = (a, b) => {
  const [x, y] = [a.split(".").map(Number), b.split(".").map(Number)];
  for (let i = 0; i < 3; i += 1) if (x[i] !== y[i]) return x[i] - y[i];
  return 0;
};

// The releases the picker offers, newest first: those uv can fetch that are not installed, and versions typed by
// hand.
function releasesOffered() {
  const rt = RUN.runtimes;
  const have = new Set(rt.sql.installed.map((p) => p.version));
  return Array.from(new Set([...rt.sql.releases, ...RUN.typed]))
    .filter((v) => !have.has(v))
    .sort((a, b) => versionOrder(b, a));
}

// Every configuration a block of the kind can run on, in the order the picker lists them.
function offered(kind) {
  const rt = RUN.runtimes;
  if (!rt || rt.off) return [];
  if (kind === "sql") return [...rt.sql.installed.map((p) => ({ source: "installed", version: p.version })), ...rt.sql.builds.map((b) => ({ source: "build", build: b.build })), ...(rt.uv ? releasesOffered().map((version) => ({ source: "release", version })) : [])];
  return [...(rt.python.venv ? [{ source: "venv" }] : []), ...(rt.uv ? S.rv.specs.map((s) => ({ source: "spec", spec: s.id })) : [])];
}

function inOrder(kind, list) {
  const all = offered(kind).map(onKey);
  const keys = new Set(list.map(onKey));
  return offered(kind).filter((on, i) => keys.has(all[i]));
}

// What a script runs on: what its reader chose for it in the page; else, for SQL, the DuckDB versions its block's
// outputs say they ran on, where they can run here; else what the reader ran a block of the kind on last; else the
// newest DuckDB installed, the branch's build or the newest release, or the branch's .venv or the first
// specification.
function chosenFor(id, kind, outputs) {
  const can = offered(kind);
  const has = (on) => can.some((c) => onKey(c) === onKey(on));
  const kept = RUN.choices.get(id);
  if (kept) return inOrder(kind, kept.filter(has));
  const said = kind === "sql" ? outputs.map(R.outputLabel).filter((v) => VERSION_FORM.test(v)) : [];
  const fromOutputs = said.map((version) => [{ source: "installed", version }, { source: "release", version }].find(has)).filter(Boolean);
  if (fromOutputs.length) return inOrder(kind, fromOutputs);
  const last = (RUN.last[kind] || []).filter(has);
  if (last.length) return inOrder(kind, last);
  const rt = RUN.runtimes;
  if (!rt || rt.off) return [];
  if (kind === "sql") {
    const installed = rt.sql.installed;
    if (installed.length) return [{ source: "installed", version: installed[installed.length - 1].version }];
    if (rt.sql.builds.length) return [{ source: "build", build: rt.sql.builds[0].build }];
    const releases = can.filter((on) => on.source === "release");
    return releases.length ? [releases[0]] : [];
  }
  return can.length ? [can[0]] : [];
}

// Why nothing can run a block of the kind, or null.
function nothingFor(kind) {
  const rt = RUN.runtimes;
  if (!rt) return null;
  if (rt.off) return rt.off;
  if (kind === "sql" && !rt.uv && !rt.sql.installed.length && !rt.sql.builds.length) return "Nothing here runs SQL: no DuckDB program is installed or built, and uv, which fetches DuckDB, is not on the server's path";
  if (kind === "python" && !rt.uv && !rt.python.venv) return "Nothing here runs Python: the branch has no worktree with a .venv, and uv, which makes environments from run specifications, is not on the server's path";
  return null;
}

function onLabel(on) {
  if (on.source === "installed") return `DuckDB ${on.version}`;
  if (on.source === "release") return `DuckDB ${on.version} through uv`;
  if (on.source === "build") return `the branch's build/${on.build}`;
  if (on.source === "venv") return "the branch's .venv";
  const spec = S.rv.specs.find((x) => x.id === on.spec);
  return spec ? spec.name : "a run specification that is gone";
}

// What Run says it runs on: a version, the branch, a specification's name, or how many.
function runLabel(chosen) {
  if (chosen.length > 1) return `Run on ${chosen.length}`;
  if (!chosen.length) return "Run";
  const on = chosen[0];
  if (on.source === "installed" || on.source === "release") return `Run on ${on.version}`;
  if (on.source === "build" || on.source === "venv") return "Run on this branch";
  const spec = S.rv.specs.find((x) => x.id === on.spec);
  return spec ? `Run on ${spec.name}` : "Run";
}

// What an output says it ran on, in a sentence.
function outputWords(o) {
  const label = R.outputLabel(o);
  return /^\d/.test(label) ? `duckdb ${label}` : label === "not said" ? "what it does not say" : label;
}

// A dialog of running opens over the dialog that was open, and closing it gives that one back as it was: its text,
// caret and scroll, and its zoom, which ends when the dialog leaves the page.
function openRunDialog(kind) {
  if (!RUN_DIALOGS.includes(S.modal)) RUN.under = { modal: S.modal, back: keptView() };
  S.modal = kind;
  S.menu = null;
  renderModal();
}

function closeRunDialog() {
  const under = RUN.under;
  RUN.under = null;
  S.modal = under ? under.modal : null;
  renderModal();
  if (under) under.back();
}

const SCROLLED = ["#overlay .modal-body", "#overlay .de-preview", "#overlay .de-text", "#overlay [data-cd=note-text]", "#overlay [data-cd=note-preview]"];
function fieldSelector(el) {
  if (!el || !el.isConnected || !el.matches("textarea, input")) return null;
  if (el.dataset.key) return `${el.tagName.toLowerCase()}[data-key="${cssEsc(el.dataset.key)}"]`;
  return el.dataset.cd ? `[data-cd="${cssEsc(el.dataset.cd)}"]` : null;
}

function keptView() {
  const zoomedDialog = zoomedNow() === "dialog";
  const active = document.activeElement;
  const field = fieldSelector(active) ? active : RUN.lastField && RUN.lastField.isConnected ? RUN.lastField : null;
  const selector = fieldSelector(field);
  const caret = field ? [field.selectionStart, field.selectionEnd] : null;
  const fieldTop = field ? field.scrollTop : 0;
  const tops = SCROLLED.map((s) => {
    const el = document.querySelector(s);
    return el ? el.scrollTop : null;
  });
  return () => {
    if (zoomedDialog && zoomedNow() !== "dialog") zoom("dialog");
    SCROLLED.forEach((s, n) => {
      const el = document.querySelector(s);
      if (el && tops[n] != null) el.scrollTop = tops[n];
    });
    const again = selector && document.querySelector(selector);
    if (!again) return;
    again.focus({ preventScroll: true });
    if (caret && caret[0] != null) again.setSelectionRange(caret[0], caret[1]);
    again.scrollTop = fieldTop;
  };
}

function openPicker(textKey, index) {
  RUN.pick = { textKey, index, typed: "", error: null };
  openRunDialog("run-pick");
  const drawn = () => {
    if (S.modal === "run-pick" && RUN.pick && RUN.pick.textKey === textKey) renderModal();
    const s = scriptAt(textKey, index);
    if (s) refreshScript(textKey, s.kind, s.name, s.block.index);
  };
  loadRuntimes().then(drawn);
  listRuns().then(drawn);
}

function pickedScript() {
  return RUN.pick ? scriptAt(RUN.pick.textKey, RUN.pick.index) : null;
}

// The configurations a picker shows checked, which a click changes for the script as a whole.
function choose(on, checked) {
  const s = pickedScript();
  if (!s) return;
  const now = chosenFor(s.id, s.kind, s.block.outputs).filter((c) => onKey(c) !== onKey(on));
  RUN.choices.set(s.id, inOrder(s.kind, checked ? [...now, on] : now));
  renderModal();
  refreshScript(s.textKey, s.kind, s.name, s.block.index);
}

function addTyped() {
  const p = RUN.pick;
  const s = pickedScript();
  if (!p || !s || !RUN.runtimes) return;
  const version = p.typed.trim().replace(/^v/, "");
  const rt = RUN.runtimes;
  p.error = null;
  if (!VERSION_FORM.test(version)) p.error = "A DuckDB version is three numbers, as 1.5.3.";
  else if (rt.sql.installed.some((x) => x.version === version)) {
    p.typed = "";
    choose({ source: "installed", version }, true);
    return;
  } else if (!rt.uv) p.error = `DuckDB ${version} is not installed, and uv, which would fetch it, is not on the server's path.`;
  else {
    RUN.typed.add(version);
    p.typed = "";
    choose({ source: "release", version }, true);
    return;
  }
  renderModal();
}

// A path under the server's home folder, which runtimes gives, shows as ~/...
function shownPath(path) {
  const home = ((RUN.runtimes && RUN.runtimes.home) || "").replace(/\/+$/, "");
  return home && path && path.startsWith(`${home}/`) ? `~${path.slice(home.length)}` : path;
}

// Without a scope nothing holds a run's memory but DuckDB's own setting, so the page does not name the server's.
const limitsWords = (l) => (l.scope ? `A run here has ${l.seconds} s and ${l.memory} of memory, preparing aside.` : `A run here has ${l.seconds} s, preparing aside. No scope holds its memory here, so DuckDB's own memory setting is its limit, not ${l.memory}.`);

function pickerHtml() {
  const s = pickedScript();
  const frame = (title, body, foot) => `<div class="modal-back" data-act="modal-bg"><div class="modal cd-picker" role="dialog" aria-modal="true" aria-label="${esc(title)}" data-cd="run-picker"><header class="modal-head"><h2>${esc(title)}</h2><button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header><div class="modal-body">${body}</div><footer class="modal-foot">${foot}</footer></div></div>`;
  const close = '<button type="button" class="btn" data-act="modal-close" data-cd="pick-cancel">Cancel</button>';
  const look = '<button type="button" class="btn" data-act="run-look" data-cd="run-look" title="Ask the server again what the block can run on">Look again</button>';
  if (!s) return frame("Run on", '<p class="muted">The block is no longer where it was.</p>', close);
  const rt = RUN.runtimes;
  const title = s.name ? `${s.name} runs on` : "Run on";
  if (!rt) {
    const body = RUN.error ? `<p class="notice fail" data-cd="run-off">The page could not ask the server what the block can run on: ${esc(RUN.error)}</p>` : '<p class="muted" data-cd="run-looking">Asking the server what the block can run on.</p>';
    return frame(title, body, `<span class="grow"></span>${look}${close}`);
  }
  const chosen = chosenFor(s.id, s.kind, s.block.outputs);
  const on = (c) => chosen.some((x) => onKey(x) === onKey(c));
  const box = (c, label, sub, state, more) => `<label class="cd-pick-row"><input type="checkbox" data-cd="run-choice" data-on="${esc(onKey(c))}"${on(c) ? " checked" : ""}><span class="cd-pick-name">${esc(label)}</span><span class="cd-pick-sub">${sub}</span><span class="cd-pick-state">${state}</span>${more || ""}</label>`;
  const section = (hook, head, note, body) => `<section class="cd-pick-sec" data-cd="${hook}"><h3>${head}${note ? ` <span class="muted">${note}</span>` : ""}</h3>${body}</section>`;
  const code = (path) => `<code>${esc(shownPath(path))}</code>`;
  const why = nothingFor(s.kind);
  let body;
  if (rt.off) body = `<p class="notice fail" data-cd="run-off">${esc(rt.off)}</p>`;
  else if (s.kind === "sql") {
    const installed = rt.sql.installed.map((p) => box({ source: "installed", version: p.version }, `DuckDB ${p.version}`, code(p.path), "ready")).join("");
    const builds = rt.sql.builds.map((b) => box({ source: "build", build: b.build }, `build/${b.build}`, code(b.path), "ready")).join("");
    const noBuild = rt.worktree == null ? "The branch is checked out in no worktree, so nothing of it is built." : `No DuckDB program is built in <code>build/</code> of ${code(rt.worktree)}, as <code>build/release/duckdb</code>.`;
    const chips = releasesOffered().map((v) => `<label class="cd-pick-chip"><input type="checkbox" data-cd="run-choice" data-on="${esc(onKey({ source: "release", version: v }))}"${on({ source: "release", version: v }) ? " checked" : ""}>${esc(v)}</label>`).join("");
    const typed = `<div class="cd-pick-typed"><span>Another version</span><input type="text" class="base-input" data-cd="run-version" placeholder="for example 1.5.3" autocomplete="off" spellcheck="false" value="${esc(RUN.pick.typed)}"><button type="button" class="btn sm" data-act="run-version-add" data-cd="run-version-add">Add</button></div>${RUN.pick.error ? `<p class="notice fail" data-cd="run-version-error">${esc(RUN.pick.error)}</p>` : ""}`;
    const releases = rt.uv ? `<div class="cd-pick-chips">${chips}</div>${typed}` : `<p class="muted">uv is not on the server's path; with it, any release from 1.5.0 on would run here, fetched the first time.</p>${rt.sql.installed.length ? typed : ""}`;
    body =
      section("pick-installed", "On this machine", "run at once", installed || '<p class="muted">No DuckDB program is installed as <code>~/.duckdb/cli/VERSION/duckdb</code>.</p>') +
      section("pick-builds", "This branch", builds ? "run at once" : "", builds || `<p class="muted">${noBuild}</p>`) +
      section("pick-releases", "Released", rt.uv ? "fetched with uv the first time" : "", releases);
  } else {
    const venv = rt.python.venv;
    const sub = venv ? `Python ${esc(venv.python || "of unknown version")}${venv.duckdb ? `, duckdb ${esc(venv.duckdb)}` : ", no duckdb"}${venv.editable ? ", an editable install: its first import after a change of the branch builds it, before the script runs" : ""}` : "";
    const noVenv = rt.worktree == null ? "The branch is checked out in no worktree, so it has no .venv." : `The worktree ${code(rt.worktree)} has no .venv.`;
    const change = (x) => `<button type="button" class="btn xs" data-act="spec-change" data-cd="spec-change" data-spec="${esc(x.id)}">Change</button>`;
    const what = (x) => `Python ${esc(x.python)} · ${esc(x.requirements.join(", "))}`;
    const off = (x) => `<div class="cd-pick-row cd-pick-off" data-cd="spec-unrunnable"><span></span><span class="cd-pick-name">${esc(x.name)}</span><span class="cd-pick-sub">${what(x)}</span><span class="cd-pick-state">needs uv, which is not on the server's path</span>${change(x)}</div>`;
    const specs = S.rv.specs.map((x) => (rt.uv ? box({ source: "spec", spec: x.id }, x.name, what(x), "fetched the first time", change(x)) : off(x))).join("");
    const make = `<button type="button" class="link" data-act="spec-new" data-cd="spec-new">${I.plus}New run specification from this block</button>`;
    body =
      section("pick-venv", "This branch", venv ? (venv.editable ? "may build first" : "runs at once") : "", venv ? box({ source: "venv" }, "The branch's .venv", sub, venv.editable ? "may build first" : "ready") : `<p class="muted">${noVenv}</p>`) +
      section("pick-specs", "Run specifications of this review", "kept in the review for everyone in it", rt.uv ? `${specs}${make}` : `${specs}<p class="muted">A run specification runs through uv, which is not on the server's path.</p>`);
  }
  if (why && !rt.off) body += whatToInstall(s.kind, why);
  const limits = RUN.limits ? `<p class="muted cd-pick-limits" data-cd="run-limits">${esc(limitsWords(RUN.limits))}</p>` : "";
  const foot = `<span class="cmp-hint">Check two or more to compare their outputs.</span><span class="grow"></span>${look}${close}<button type="button" class="btn primary" data-act="run-start" data-cd="run-start"${chosen.length ? "" : " disabled"}>${I.play}${esc(runLabel(chosen))}</button>`;
  return frame(title, body + limits, foot);
}

function whatToInstall(kind, why) {
  const command = (text) => `<pre class="cd-install"><code>${esc(text)}</code></pre>`;
  const sql = `<p>To run SQL, install uv, which fetches DuckDB releases, or DuckDB's command line program, which then runs at once:</p>${command(UV_INSTALL)}${command(DUCKDB_INSTALL)}<p class="muted">The page finds uv on the server's path and a program in <code>~/.duckdb/cli/VERSION/duckdb</code> once they are there: Look again asks the server.</p>`;
  const python = `<p>To run Python, install uv, and make a run specification here, or check the branch out in a worktree with a .venv:</p>${command(UV_INSTALL)}<p class="muted">The page finds uv on the server's path once it is there: Look again asks the server.</p>`;
  return `<div class="notice cd-nothing" data-cd="run-nothing"><p><b>${esc(why)}.</b></p>${kind === "sql" ? sql : python}</div>`;
}

// Rule 73: a run specification made from a block: the newest Python uv has, duckdb pinned to the newest release,
// and the packages the block imports.
function openSpec(spec) {
  const s = pickedScript();
  const rt = RUN.runtimes;
  if (spec) RUN.spec = { id: spec.id, name: spec.name, python: spec.python, requirements: spec.requirements.join("\n"), error: null, sending: false };
  else {
    const pythons = Array.from(new Set((rt ? rt.python.pythons : []).map((p) => p.version.split(".").slice(0, 2).join(".")))).sort((a, b) => versionOrder(`${b}.0`, `${a}.0`));
    const newest = rt ? rt.sql.releases[rt.sql.releases.length - 1] : null;
    const imported = s ? Array.from(new Set(s.parts.flatMap((p) => R.imports(p.code)))) : [];
    const others = imported.filter((name) => name !== "duckdb");
    const requirements = [newest ? `duckdb==${newest}` : "duckdb", ...others];
    const name = [newest ? `duckdb ${newest}` : "duckdb", others.length ? `with ${others.join(", ")}` : ""].filter(Boolean).join(" ");
    RUN.spec = { id: null, name, python: pythons[0] || "", requirements: requirements.join("\n"), imported, error: null, sending: false };
  }
  openRunDialog("run-spec");
  const name = document.querySelector("[data-cd=spec-name]");
  if (name) name.focus();
}

function specHtml() {
  const d = RUN.spec;
  const rt = RUN.runtimes;
  const pythons = Array.from(new Set((rt ? rt.python.pythons : []).map((p) => p.version.split(".").slice(0, 2).join("."))));
  const held = d.sending ? " disabled" : "";
  const from = d.imported ? `<p class="muted" data-cd="spec-from">${d.imported.length ? `From the block's imports: ${esc(d.imported.join(", "))}.` : "The block imports no package."} A package without a version gets the newest release on each machine; every output says which version it got.</p>` : "";
  const body = `<p class="muted">A Python version and the packages to install with it, kept in the review so that everyone in it can run on it. An output does not name it: it says what it ran on.</p><div class="fld">Name <span class="muted">how it is listed where one runs</span></div><input type="text" class="base-input" data-cd="spec-name" value="${esc(d.name)}" autocomplete="off"${held}><div class="fld">Python <span class="muted">${pythons.length ? `${esc(andList(pythons))} ${pythons.length === 1 ? "is" : "are"} on this machine; uv fetches any other` : "uv fetches the version named"}</span></div><input type="text" class="base-input" data-cd="spec-python" value="${esc(d.python)}" placeholder="for example 3.13" list="cd-pythons" autocomplete="off"${held}><datalist id="cd-pythons">${pythons.map((v) => `<option value="${esc(v)}"></option>`).join("")}</datalist><div class="fld">Packages, one per line, as for pip</div><textarea class="cmp-text mono cd-spec-text" data-cd="spec-requirements" rows="5" spellcheck="false"${held}>${esc(d.requirements)}</textarea>${from}${d.error ? `<p class="notice fail" data-cd="spec-error">${esc(d.error)}</p>` : ""}`;
  const remove = d.id ? `<button type="button" class="btn danger" data-act="spec-remove" data-cd="spec-remove"${held}>Remove</button>` : "";
  const foot = `${remove}<span class="grow"></span><button type="button" class="btn" data-act="spec-back" data-cd="spec-cancel">Cancel</button><button type="button" class="btn" data-act="spec-save" data-cd="spec-save"${held}>Save</button><button type="button" class="btn primary" data-act="spec-save-run" data-cd="spec-save-run"${held}>${I.play}Save and run</button>`;
  const title = d.id ? "Change the run specification" : "New run specification";
  return `<div class="modal-back" data-act="modal-bg"><div class="modal" role="dialog" aria-modal="true" aria-label="${title}" data-cd="spec-dialog"><header class="modal-head"><h2>${title}</h2><button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header><div class="modal-body">${body}</div><footer class="modal-foot">${foot}</footer></div></div>`;
}

// A specification is written at once in both comment modes, as a note is; the picker then has it checked.
function saveSpec(remove, thenRun) {
  const d = RUN.spec;
  if (!d || d.sending) return;
  d.sending = true;
  d.error = null;
  renderModal();
  const fields = { name: d.name, python: d.python.trim(), requirements: d.requirements.split("\n").map((r) => r.trim()).filter(Boolean) };
  queued(async () => {
    let made;
    try {
      if (remove) await send("DELETE", `/specs/${encodeURIComponent(d.id)}`);
      else made = d.id ? await send("PUT", `/specs/${encodeURIComponent(d.id)}`, fields) : await send("POST", "/specs", fields);
    } catch (err) {
      d.sending = false;
      d.error = err.message;
      if (RUN.spec === d && S.modal === "run-spec") renderModal();
      else toast(err.message);
      return;
    }
    try {
      await reload();
    } catch (err) {
      S.stale = true;
    }
    const s = pickedScript();
    const id = d.id || (made && made.spec);
    if (s && id) {
      const now = chosenFor(s.id, s.kind, s.block.outputs).filter((c) => !(c.source === "spec" && c.spec === id));
      RUN.choices.set(s.id, remove ? now : [...now, { source: "spec", spec: id }]);
    }
    RUN.spec = null;
    if (thenRun) closeRunDialog();
    else S.modal = "run-pick";
    rerender();
    toast(remove ? "The run specification is removed for everyone in the review." : "The run specification is saved in the review, for everyone in it.");
    if (thenRun && s) confirmRun(s, chosenFor(s.id, s.kind, s.block.outputs));
  });
}

function trustHtml() {
  const a = RUN.ask;
  const body = `<p class="cd-trust">This block is from ${esc(a.where)}, written by <b>${esc(a.author)}</b>. It runs on this machine as you, with your own permissions: it can read and change any of your files, start programs and reach the network. It runs in a folder made for the run, which is removed afterwards.</p><pre class="cd-trust-code" data-cd="trust-code">${esc(a.code)}</pre><p class="muted">The page asks once for code by ${esc(a.author)} in this review, and keeps your answer in this browser.</p>`;
  const foot = `<span class="grow"></span><button type="button" class="btn" data-act="modal-close" data-cd="trust-cancel">Cancel</button><button type="button" class="btn primary" data-act="trust-run" data-cd="trust-run">${I.play}Run it</button>`;
  return `<div class="modal-back" data-act="modal-bg"><div class="modal" role="dialog" aria-modal="true" aria-label="Run code you did not write" data-cd="trust-dialog"><header class="modal-head"><h2>Run code you did not write?</h2><button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header><div class="modal-body">${body}</div><footer class="modal-foot">${foot}</footer></div></div>`;
}

// Rule 79: the first run in a browser asks for the key, and a refused key asks again.
function askKey(error) {
  RUN.waitingKey = true;
  if (error) {
    store(KEY_ITEM, null);
    RUN.key = null;
  }
  RUN.keyAsk = { error, typed: RUN.keyAsk ? RUN.keyAsk.typed : "", wrong: null };
  if (S.modal === "run-key") renderModal();
  else openRunDialog("run-key");
  const field = document.querySelector("[data-cd=key-input]");
  if (field) field.focus();
}

function keyHtml() {
  const k = RUN.keyAsk;
  const refused = k.error ? '<p class="notice fail" data-cd="key-error">The server refused this key. Run coduck server key in a terminal on the machine the server runs on, and paste what it prints.</p>' : "";
  const wrong = k.wrong ? `<p class="notice fail" data-cd="key-wrong">${esc(k.wrong)}</p>` : "";
  const body = `<p>Running code on this machine takes the key of this server, so that no other account or program can make it run code as you. Run <code>coduck server key</code> in a terminal on the machine the server runs on, and paste what it prints here. The page keeps it in this browser and sends it with each request about a run.</p>${refused}<input type="text" class="base-input mono" data-cd="key-input" placeholder="64 hexadecimal digits" autocomplete="off" spellcheck="false" value="${esc(k.typed)}">${wrong}`;
  const foot = `<span class="grow"></span><button type="button" class="btn" data-act="modal-close" data-cd="key-cancel">Cancel</button><button type="button" class="btn primary" data-act="key-save" data-cd="key-save">Save the key and run</button>`;
  return `<div class="modal-back" data-act="modal-bg"><div class="modal" role="dialog" aria-modal="true" aria-label="The key for running code" data-cd="key-dialog"><header class="modal-head"><h2>The key for running code</h2><button type="button" class="icon-btn" data-act="modal-close" title="Close">${I.x}</button></header><div class="modal-body">${body}</div><footer class="modal-foot">${foot}</footer></div></div>`;
}

// The server's key is in small letters, so the page sends it so, however it was typed.
function saveKey() {
  const k = RUN.keyAsk;
  if (!k) return;
  const key = k.typed.trim().toLowerCase();
  if (!KEY_FORM.test(key)) {
    k.wrong = "A key is the 64 hexadecimal digits that coduck server key prints.";
    renderModal();
    return;
  }
  RUN.key = key;
  store(KEY_ITEM, key);
  RUN.keyAsk = null;
  RUN.waitingKey = false;
  if (S.modal === "run-key") closeRunDialog();
  const again = Array.from(RUN.cancelLater);
  RUN.cancelLater.clear();
  again.forEach(cancelOther);
  pump();
  listRuns();
}

// Without the key nothing queued starts, and a run already going can no longer be read.
function giveUpKey() {
  RUN.keyAsk = null;
  RUN.waitingKey = false;
  RUN.cancelLater.clear();
  const touched = new Set();
  for (const [batch, r] of RUN.queue.splice(0)) {
    if (r.state !== "queued" && r.state !== "waiting") continue;
    r.state = "unstarted";
    r.error = "no key was given";
    touched.add(batch);
  }
  for (const batch of RUN.batches.values()) {
    for (const r of batch.runs) {
      if (r.state !== "going") continue;
      r.state = "lost";
      r.error = "The page cannot read the run without the key; the server ends it as it would";
      RUN.going -= 1;
      touched.add(batch);
    }
  }
  for (const batch of touched) settle(batch);
}
