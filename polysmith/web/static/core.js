// Polysmith's window: the shared pieces. Everything the page shows comes from an operation (the same ones the
// connector calls); nothing here decides anything about a model.

export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const $ = (sel, el = document) => el.querySelector(sel);
export const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
export const fileUrl = rel => '/file?path=' + encodeURIComponent(rel);
export const sleep = ms => new Promise(r => setTimeout(r, ms));

// ---------------------------------------------------------------- talking to the service
export async function get(url) {
  const r = await fetch(url);
  try { return await r.json(); } catch { return { status: 'error', message: `${url}: HTTP ${r.status}` }; }
}
/** A read operation. Answers its result, or throws with the operation's own words. */
export async function read(name, input = {}) {
  const a = await get('/api/op?name=' + encodeURIComponent(name) + '&input=' + encodeURIComponent(JSON.stringify(input)));
  if (a.status !== 'done') throw new Error(a.message || a.status || 'no answer');
  return a.result;
}
/** Any operation, signed as the window's person. Answers the whole answer (done, running, dry_run, error). */
export async function call(op, input = {}, dry_run = false) {
  const r = await fetch('/api/call', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ op, input, dry_run }) });
  try { return await r.json(); } catch { return { status: 'error', message: `HTTP ${r.status}` }; }
}
/** A file from the browser, kept in local\uploads\; answers its path on this computer. */
export async function upload(file) {
  const r = await fetch('/api/upload', { method: 'POST', headers: { 'X-Filename': encodeURIComponent(file.name) }, body: file });
  const a = await r.json();
  if (a.status !== 'done') throw new Error(a.message || 'the upload failed');
  return a.result.path;
}

let catalogue = null;
export async function ops() {
  if (!catalogue) {
    const a = await get('/api/ops');
    catalogue = Object.fromEntries((a.operations || []).map(o => [o.op, o]));
  }
  return catalogue;
}

// ---------------------------------------------------------------- toasts, lightbox
export function toast(msg, kind = '', ms = 5000) {
  const t = document.createElement('div');
  t.className = 'toast ' + kind; t.innerHTML = msg;
  $('#toasts').appendChild(t);
  setTimeout(() => t.remove(), ms);
}
export function lightbox(src, cap = '') {
  const lb = $('#lightbox');
  $('img', lb).src = src; $('.cap', lb).textContent = cap;
  lb.classList.add('show');
}
document.addEventListener('click', e => {
  const lb = $('#lightbox');
  if (lb && (e.target === lb || e.target.closest('#lightbox .x'))) lb.classList.remove('show');
});
document.addEventListener('keydown', e => { if (e.key === 'Escape') $('#lightbox')?.classList.remove('show'); });

// ---------------------------------------------------------------- jobs: a small tray while anything runs
const watching = new Map();       // job id -> {op, onDone}
let trayTimer = null;
export function watch(job, op, onDone) {
  watching.set(job, { op, onDone });
  pollTray();
}
async function pollTray() {
  clearTimeout(trayTimer);
  let list = [];
  try { list = (await get('/api/jobs?n=12')).jobs || []; } catch { /* the service is busy: ask again */ }
  const tray = $('#jobs');
  const live = list.filter(j => j.state === 'running' || j.state === 'pending');
  for (const [jid, w] of [...watching]) {
    const j = list.find(x => x.id === jid);
    if (j && (j.state === 'done' || j.state === 'failed')) {
      watching.delete(jid);
      let full = null;
      try { full = await get('/api/job?id=' + encodeURIComponent(jid)); } catch { /* shown as failed below */ }
      const ans = (full && full.answer) || {};
      if (ans.status === 'done') toast(`<b>${esc(w.op)}</b> finished.`, 'ok');
      else toast(`<b>${esc(w.op)}</b>: ${esc(ans.message || j.state)}`, 'bad', 12000);
      try { w.onDone && w.onDone(ans, full); } catch (e) { console.error(e); }
    }
  }
  tray.innerHTML = live.map(j => `<div class="j"><span class="spin"></span><b>${esc(j.op)}</b>
    <span class="dim">${esc(j.asset || '')} · ${esc(j.state)}</span></div>`).join('');
  tray.classList.toggle('show', live.length > 0);
  if (live.length || watching.size) trayTimer = setTimeout(pollTray, 2500);
}
export function startTray() { pollTray(); }

/** Run an operation from a button: dry runs, long work becoming a job, errors in words. */
export async function runOp(op, input, { dry = false, onDone = null, quiet = false } = {}) {
  const ans = await call(op, input, dry);
  if (ans.status === 'running') {
    if (!quiet) toast(`<b>${esc(op)}</b> is running as a job; it goes on if you leave this page.`);
    watch(ans.job, op, onDone);
  } else if (ans.status === 'done') {
    if (!quiet) toast(`<b>${esc(op)}</b>: done.`, 'ok');
    onDone && onDone(ans);
  } else if (ans.status === 'dry_run') {
    toast(`<b>${esc(op)}</b> would: ${esc(ans.would || '')}`, '', 9000);
  } else {
    toast(`<b>${esc(op)}</b>: ${esc(ans.message || ans.status)}${ans.next ? `<div class="dim small">${esc(ans.next)}</div>` : ''}`, 'bad', 14000);
  }
  return ans;
}

// ---------------------------------------------------------------- small pieces of page
export const ORIGIN_VAR = { 'generated': '--o-generated', 'template': '--o-template', 'library': '--o-library', 'baked': '--o-baked',
  'made by rule': '--o-rule', 'hand-edited': '--o-hand', 'script': '--o-script', 'brought in': '--o-in' };
export const originColour = o => `var(${ORIGIN_VAR[o] || '--o-in'})`;
export function originChips(list) {
  return (list || []).map(o => `<span class="origin"><i style="background:${originColour(o)}"></i>${esc(o)}</span>`).join('');
}
export function legendHtml(legend) {
  return Object.entries(legend || {}).map(([k, v]) => `<div title="${esc(v.means)}"><i style="background:${esc(v.colour)}"></i>${esc(k)}</div>`).join('');
}
export function gateChip(state) {
  const s = state || 'not run';
  const cls = s === 'passed' ? 'ok' : s === 'failed' ? 'bad' : s.startsWith('waiting') ? 'wait' : '';
  return `<span class="chip ${cls}"><span class="dot" style="background:currentColor"></span>gate: ${esc(s)}</span>`;
}
export function stateChip(state) {
  const s = String(state || '');
  const cls = s === 'ready' || s === 'done' || s === 'ok' ? 'ok' : s === 'nearly' || s === 'pending' || s === 'running' ? 'wait' :
    s === 'not here' || s === 'failed' || s === 'error' ? 'bad' : '';
  return `<span class="chip ${cls}">${esc(s)}</span>`;
}
export function laneOf(c) { return c.lane || (c.kind === 'person' ? 'people' : 'things'); }
export function hrefOf(c) {
  const lane = laneOf(c);
  return lane === 'hair' ? `#hair/${c.id}` : lane === 'people' ? `#people/${c.id}` : `#things/${c.id}`;
}
export function cardHtml(c) {
  const origins = c.origins || [];
  return `<div class="card" data-href="${esc(hrefOf(c))}" data-id="${esc(c.id)}">
    <div class="made">${origins.map(o => `<i style="background:${originColour(o)}" title="${esc(o)}"></i>`).join('') || '<i style="background:var(--line2)"></i>'}</div>
    <div class="pic">${c.picture ? `<img loading="lazy" src="${fileUrl(c.picture)}" alt="">` : '<span class="none">no picture yet</span>'}</div>
    <div class="body"><div class="t">${esc(c.name || c.id)}</div>
      <div class="s">${esc(c.kind)} · ${esc(c.tier)} · ${esc(c.stage || 'no stage')}</div>
      <div class="badges">${gateChip(c.gate)}${c.test_only ? '<span class="chip test">test only</span>' : ''}${c.exportable ? '<span class="chip ok">exportable</span>' : ''}</div>
      <div style="margin-top:7px">${originChips(origins)}</div></div></div>`;
}
export function bindCards(root) {
  $$('.card[data-href]', root).forEach(c => c.onclick = () => { location.hash = c.dataset.href; });
}
export function gallery(files, { big = false, square = false, caption = f => f.split('/').pop() } = {}) {
  if (!files || !files.length) return '<div class="dim small">no pictures</div>';
  return `<div class="gallery ${big ? 'big' : ''} ${square ? 'square' : ''}">${files.map(f => `<figure data-src="${esc(fileUrl(f))}" data-cap="${esc(f)}">
    <img loading="lazy" src="${esc(fileUrl(f))}" alt=""><figcaption>${esc(caption(f))}</figcaption></figure>`).join('')}</div>`;
}
export function bindGallery(root) {
  $$('.gallery figure[data-src]', root).forEach(f => f.onclick = () => lightbox(f.dataset.src, f.dataset.cap));
}
/** Any JSON an operation returned, as a readable tree: numbers and words as they are, nothing invented. */
export function tree(v, depth = 0) {
  if (v === null || v === undefined) return '<span class="faint">—</span>';
  if (typeof v !== 'object') {
    const s = String(v);
    if (/\.(png|jpg|jpeg|webp)$/i.test(s) && /^(work|logs)\//.test(s)) return `<a href="${fileUrl(s)}" target="_blank">${esc(s.split('/').pop())}</a>`;
    return esc(s);
  }
  if (Array.isArray(v)) {
    if (!v.length) return '<span class="faint">none</span>';
    if (v.every(x => typeof x !== 'object' || x === null)) return esc(v.join(', '));
    return `<div class="tree">${v.map((x, i) => `<details ${depth < 1 && i < 6 ? 'open' : ''}><summary>${i + 1}</summary><div class="leaf">${tree(x, depth + 1)}</div></details>`).join('')}</div>`;
  }
  const keys = Object.keys(v);
  if (!keys.length) return '<span class="faint">none</span>';
  return `<div class="kv">${keys.map(k => `<div>${esc(k)}</div><div>${typeof v[k] === 'object' && v[k] !== null && depth > 2
    ? `<details><summary>…</summary>${tree(v[k], depth + 1)}</details>` : tree(v[k], depth + 1)}</div>`).join('')}</div>`;
}
/** Pictures named anywhere in an answer (paths under work/ or logs/). */
export function picturesIn(v, out = []) {
  if (typeof v === 'string') { if (/^(work|logs)\/.*\.(png|jpg|jpeg|webp)$/i.test(v)) out.push(v); }
  else if (Array.isArray(v)) v.forEach(x => picturesIn(x, out));
  else if (v && typeof v === 'object') Object.values(v).forEach(x => picturesIn(x, out));
  return [...new Set(out)];
}

/** A form made from an operation's own input description (ops.search), so every operation is reachable as it is. */
export function opForm(o, preset = {}, { hide = [] } = {}) {
  const fields = Object.entries(o.input || {}).filter(([k]) => !hide.includes(k));
  return `<div class="form" data-op="${esc(o.op)}">${fields.map(([k, d]) => {
    const req = String(d).startsWith('required');
    const val = preset[k] !== undefined ? (typeof preset[k] === 'object' ? JSON.stringify(preset[k]) : preset[k]) : '';
    const isFile = /path|file|picture|portrait|target|body\b/i.test(k) && !/head_asset|stage/.test(k);
    return `<label class="f ${String(d).length > 90 ? 'wide' : ''}" title="${esc(d)}">${esc(k)}${req ? ' <span class="warn">*</span>' : ''}
      <span class="row" style="margin:0;flex-wrap:nowrap"><input data-k="${esc(k)}" value="${esc(val)}" placeholder="${esc(String(d).replace(/^(required|optional):?\s*/, ''))}" style="flex:1;min-width:0">
      ${isFile ? `<button class="sm ghost" data-pick="${esc(k)}" title="pick a file from this computer">Pick…</button>` : ''}</span></label>`;
  }).join('')}<div class="row wide" style="margin-top:2px">
    <button class="primary" data-go="run">${o.kind === 'change' ? 'Run' : 'Ask'}</button>
    ${o.kind === 'change' ? '<button data-go="dry">Dry run</button>' : ''}
    <span class="dim small">${o.long ? 'long work: it becomes a job and goes on if you leave the page' : ''}</span></div>
    <div class="answer" style="margin-top:10px"></div></div>`;
}
function parseVal(s) {
  const t = s.trim();
  if (t === '') return undefined;
  if (/^[\[{]/.test(t) || t === 'true' || t === 'false' || t === 'null' || /^-?\d+(\.\d+)?$/.test(t)) { try { return JSON.parse(t); } catch { /* a word */ } }
  return t;
}
export function bindOpForm(root, { fixed = {}, onDone = null } = {}) {
  $$('.form[data-op]', root).forEach(form => {
    const op = form.dataset.op;
    $$('[data-pick]', form).forEach(b => b.onclick = () => pickFile(path => { $(`input[data-k="${b.dataset.pick}"]`, form).value = path; }));
    $$('[data-go]', form).forEach(b => b.onclick = async () => {
      const input = { ...fixed };
      $$('input[data-k]', form).forEach(i => { const v = parseVal(i.value); if (v !== undefined) input[i.dataset.k] = v; });
      const box = $('.answer', form);
      box.innerHTML = '<span class="spin"></span>';
      const ans = await runOp(op, input, { dry: b.dataset.go === 'dry', quiet: true, onDone: a => {
        if (a && a.status === 'done') showAnswer(box, a); onDone && onDone(a); } });
      if (ans.status === 'running') box.innerHTML = `<div class="dim">running as job <span class="mono">${esc(ans.job)}</span> (the tray below shows it)</div>`;
      else showAnswer(box, ans);
    });
  });
}
export function showAnswer(box, ans) {
  if (!box) return;
  if (ans.status === 'done') {
    const r = ans.result || {};
    const pics = picturesIn(r);
    box.innerHTML = `<div class="ok small" style="margin-bottom:6px">done${ans.next ? ` · <span class="dim">next: ${esc(ans.next)}</span>` : ''}</div>
      ${(r.lines || []).length ? `<div class="lines">${r.lines.map(l => `<div>${esc(l)}</div>`).join('')}</div>` : tree(r)}
      ${pics.length ? `<div style="margin-top:10px">${gallery(pics.slice(0, 24))}</div>` : ''}`;
    bindGallery(box);
  } else if (ans.status === 'dry_run') {
    box.innerHTML = `<div class="info small">dry run: nothing changed</div><div>${esc(ans.would || '')}</div>`;
  } else if (ans.status !== 'running') {
    box.innerHTML = `<div class="bad">${esc(ans.message || ans.status)}</div>${ans.next ? `<div class="dim small">${esc(ans.next)}</div>` : ''}`;
  }
}
/** A file from this computer: kept in local\uploads\ by the service, its path handed back. */
export function pickFile(then, accept = '') {
  const i = document.createElement('input');
  i.type = 'file'; if (accept) i.accept = accept;
  i.onchange = async () => {
    const f = i.files[0]; if (!f) return;
    toast(`Bringing in ${esc(f.name)}…`);
    try { then(await upload(f)); toast(`${esc(f.name)} is here.`, 'ok'); } catch (e) { toast(esc(e.message), 'bad'); }
  };
  i.click();
}
export function page(title, sub = '', right = '') {
  return `<div class="head"><div><h1>${title}</h1>${sub ? `<div class="sub">${sub}</div>` : ''}</div><div class="right">${right}</div></div>`;
}
export function when(iso) {
  if (!iso) return '';
  const d = new Date(iso); if (isNaN(d)) return esc(iso);
  const s = (Date.now() - d.getTime()) / 1000;
  if (s < 90) return 'just now'; if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return d.toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) + ' ' + d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
}
export function failBox(el, e) {
  el.innerHTML = `<div class="page"><div class="empty"><b>The service did not answer that</b>${esc(e.message || e)}</div></div>`;
}
