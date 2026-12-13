// The Hair lab: the six renders with the marks drawn on them (a person can draw or move a mark), the flow, the
// strands, the cards, the bones and the gate, each step one operation (plan section 6).
import { esc, $, $$, read, call, runOp, toast, page, cardHtml, bindCards, gallery, bindGallery, tree, fileUrl, when, failBox,
  ops, opForm, bindOpForm, gateChip, originChips } from './core.js';
import { MarkPad } from './markpad.js';
import { Viewer, viewerHtml } from './viewer.js';
import { runCard, bindRun } from './pages_gate.js';

const ROLES = [   // the marks hair.mark takes: its name, the kind it is drawn as, its colour, what it is for
  { role: 'parting', kind: 'line', colour: '#fbbf24', what: 'a line where the hair parts' },
  { role: 'tie', kind: 'region', colour: '#f472b6', what: 'anything tied: a ponytail, a bun' },
  { role: 'braid', kind: 'region', colour: '#a78bfa', what: 'a braid: it stays solid and sways' },
  { role: 'hair', kind: 'region', colour: '#34d399', what: 'hair the colours cannot tell from skin' },
  { role: 'not_hair', kind: 'region', colour: '#fb7185', what: 'hair-coloured but not hair: a collar, a strap' },
];
const roleOf = name => {          // as hair.mark reads a name: parting, tie[_n], braid[_n], not_hair[_n], hair[_n]
  const n = String(name || '');
  if (n === 'not_hair' || n.startsWith('not_hair_')) return ROLES[4];
  return ROLES.find(r => n === r.role || n.startsWith(r.role + '_')) || null;
};
const freeName = (role, taken) => {
  if (role === 'parting') return 'parting';
  if (!taken.has(role)) return role;
  let i = 2; while (taken.has(`${role}_${i}`)) i++;
  return `${role}_${i}`;
};
const STEPS = [
  ['hair.split', 'R1', 'which of the target is hair, and the scalp'], ['hair.shell', 'R2', 'a smoothed shell at the tier\'s budget'],
  ['hair.flow', 'R3', 'six renders, the direction of the hair in each'], ['hair.field', 'R5', 'the directions on the surface and through the volume'],
  ['hair.strands', 'R6', 'strands traced along the field'], ['hair.curves', '', 'the strands as Blender hair curves'],
  ['hair.cards', 'R7', 'strips with their own atlas, and the cap'], ['hair.bones', 'R8', 'sway chains, weights and colliders'],
  ['hair.route', '', 'cards, or the library for tight curls'], ['hair.fallback', 'R9', 'a library hairstyle fitted to the head'],
  ['hair.gate', 'R10', 'the numbers first, then the engine\'s stills'],
];

export async function hairPage(main, id, arg) {
  if (!id) return hairList(main);
  if (id === 'new') return hairNew(main, arg);
  main.innerHTML = `<div class="page">${page(`<a href="#hair" class="faint">Hair lab</a> <span class="faint">/</span> ${esc(id)}`, 'marks drawn by hand, then the flow, the strands, the cards')}<div id="lab"><div class="dim">…</div></div></div>`;
  const lab = $('#lab', main);
  let a, made, cat;
  try { [a, made, cat] = await Promise.all([read('asset.get', { asset: id }), read('asset.made', { asset: id }).catch(() => null), ops()]); }
  catch (e) { return failBox(main, e); }
  const live = (a.stages || []).filter(s => !s.rolled_back);
  const lastOf = op => live.slice().reverse().find(s => s.stage.replace(/^\d+_/, '') === op);
  lab.innerHTML = `<div class="row" style="margin:0 0 14px">${gateChip((a.gate || {}).state)}<span class="chip">${esc(a.tier)} tier</span>${a.test_only ? '<span class="chip test">test only</span>' : ''}
      <span class="dim small">now at ${esc(a.current || '—')}</span><span style="margin-left:auto">${originChips(made?.origins)}</span>
      ${cat['recipe.hair'] ? '<button class="sm primary" data-op="recipe.hair">Run every step (recipe.hair)</button>' : ''}</div>
    <div class="split"><div>${viewerHtml('hv')}</div><div>
      <h2 style="margin-top:0">Marks: drawn by hand</h2>
      <div class="panel"><div class="row" style="margin-top:0"><div class="seg" id="on"><button data-on="target">on the target (before the split)</button><button data-on="split">on the split hair</button></div>
        <button class="sm" id="draw">Draw the mark views</button></div>
        <div class="dim small">Mark what the colours alone cannot tell: the parting, anything tied or braided, hair that looks like skin, clothing that looks like hair. No marks: loose hair parted nowhere.</div>
        <div class="row">${ROLES.map(r => `<button class="sm" data-role="${r.role}" title="${esc(r.what)}"><span class="markrole"><i style="background:${r.colour}"></i>${r.role.replace('_', ' ')}</span></button>`).join('')}</div>
        <div id="pad"><div class="empty small" style="padding:18px">Draw the mark views first.</div></div>
        <div class="views-strip" id="strip" style="margin-top:8px"></div>
        <div class="row"><button class="primary" id="save" disabled>Save the marks</button><span class="dim small" id="pending"></span></div>
        <div id="marklist" class="small" style="margin-top:6px"></div></div>
    </div></div>
    <h2>The steps</h2><div class="lane" id="steps">${STEPS.filter(([op]) => cat[op]).map(([op, code, what], i) => {
      const st = lastOf(op);
      return `<div class="stp ${st ? 'done' : ''}" data-step="${esc(op)}"><div class="top"><div class="no">${esc(code || i + 1)}</div>
        <div><div class="nm">${esc(op)}</div><div class="what">${esc(what)}${st ? ` · <span class="ok">${esc(st.stage)}</span> ${when(st.finished)}` : ' · <span class="faint">not run</span>'}</div></div>
        <div class="right"><button class="sm" data-open="${esc(op)}">${st ? 'Show' : 'Settings'}</button><button class="sm ${st ? '' : 'primary'}" data-run="${esc(op)}">Run</button></div></div>
        <div class="body"></div></div>`; }).join('')}</div>
    <h2>The gate</h2><div id="hgate"></div>`;
  const v = new Viewer($('#hv', lab)); v.setMade(made);
  if (a.model) v.load(fileUrl(a.model));
  // the steps: each opens on its newest stage's pictures and what it said
  $$('[data-open]', lab).forEach(b => b.onclick = async () => {
    const box = $('.body', b.closest('.stp'));
    if (box.innerHTML) { box.innerHTML = ''; return; }
    const op = b.dataset.open, st = lastOf(op);
    box.innerHTML = `<div style="margin-top:12px"><div class="dim small" style="margin-bottom:8px">${esc(cat[op].what)}</div>${opForm(cat[op], {}, { hide: ['asset'] })}</div><div class="res"></div>`;
    bindOpForm(box, { fixed: { asset: id }, onDone: () => setTimeout(() => hairPage(main, id), 500) });
    if (!st) return;
    try {
      const s = await read('asset.stage', { asset: id, stage: st.stage.split('_')[0] });
      const pics = s.files.pictures.map(f => f.file);
      $('.res', box).innerHTML = `<div style="margin-top:12px">${gallery(pics, { big: pics.length <= 3 })}</div>
        <details style="margin-top:8px"><summary class="dim small">what ${esc(st.stage)} says</summary><div style="margin-top:8px">${tree(s.result)}</div></details>
        <div class="row"><button class="sm" data-load3d="${esc(s.files.models.find(f => f.name === 'model.glb')?.file || '')}">show this stage in 3D</button></div>`;
      bindGallery(box);
      $('[data-load3d]', box).onclick = e => { if (e.target.dataset.load3d) v.load(fileUrl(e.target.dataset.load3d)); };
    } catch (e) { $('.res', box).innerHTML = `<div class="bad small">${esc(e.message)}</div>`; }
  });
  $$('[data-run]', lab).forEach(b => b.onclick = () => runOp(b.dataset.run, { asset: id }, { onDone: () => hairPage(main, id) }));
  const rh = $('[data-op="recipe.hair"]', lab);
  if (rh) rh.onclick = () => runOp('recipe.hair', { asset: id }, { onDone: () => hairPage(main, id) });
  read('gate.runs', { asset: id, n: 1 }).then(g => {
    $('#hgate', lab).innerHTML = g.runs.length ? runCard(g.runs[0], g.defects) : '<div class="dim small">hair.gate gives the numbers first, then the engine\'s stills.</div>';
    bindRun($('#hgate', lab), () => hairPage(main, id));
  }).catch(() => {});
  marksUi(lab, id, a);
}

// ---------------------------------------------------------------- drawing the marks
async function marksUi(lab, id, a) {
  const hasSplit = (a.stages || []).some(s => !s.rolled_back && s.stage.endsWith('hair.split'));
  let on = hasSplit ? 'split' : 'target', views = [], viewName = 'front', stageName = '', pad = null, role = null;
  let all = [];      // marks on this asset: {mark, kind, views: [{view, points, stage, width}]}
  const edits = new Map();    // mark name -> {view, points, kind}
  const removed = new Set();
  $$('[data-on]', lab).forEach(b => { b.classList.toggle('on', b.dataset.on === on); b.disabled = b.dataset.on === 'split' && !hasSplit;
    b.onclick = () => { on = b.dataset.on; $$('[data-on]', lab).forEach(x => x.classList.toggle('on', x === b)); views = []; draw(); }; });
  const pending = () => { const n = edits.size + removed.size; $('#save', lab).disabled = !n; $('#pending', lab).textContent = n ? `${n} change(s) not saved yet` : ''; };
  const listMarks = () => {
    $('#marklist', lab).innerHTML = all.length ? all.map(m => {
      const r = roleOf(m.mark); return `<span class="chip" style="margin:2px"><span class="dot" style="background:${r ? r.colour : '#999'}"></span>${esc(m.mark)} · ${esc(m.views.map(v => v.view).join(', '))}
        <button class="sm ghost danger" data-rmmark="${esc(m.mark)}" style="padding:0 4px;border:0">✕</button></span>`; }).join('') : '<span class="dim">no hair marks yet</span>';
    $$('[data-rmmark]', lab).forEach(b => b.onclick = () => { removed.add(b.dataset.rmmark); edits.delete(b.dataset.rmmark);
      all = all.filter(m => m.mark !== b.dataset.rmmark); if (pad) pad.remove(b.dataset.rmmark); listMarks(); pending(); });
  };
  const loadMarks = async () => {
    try { all = (await read('mark.get', { asset: id })).marks.filter(m => m.purpose === 'hair' || roleOf(m.mark)); } catch { all = []; }
    listMarks();
  };
  const showView = name => {
    viewName = name; $$('#strip figure', lab).forEach(f => f.classList.toggle('on', f.dataset.v === name));
    const v = views.find(x => x.view === name); if (!v) return;
    const here = all.flatMap(m => m.views.filter(x => x.view === name && (!stageName || x.stage === stageName))
      .map(x => ({ name: m.mark, kind: m.kind, points: x.points, width: x.width, colour: (roleOf(m.mark) || {}).colour })))
      .filter(m => !edits.has(m.name) || edits.get(m.name).view !== name)
      .concat([...edits].filter(([, e]) => e.view === name).map(([n, e]) => ({ name: n, kind: e.kind, points: e.points, colour: (roleOf(n) || {}).colour, edited: true })));
    pad = new MarkPad($('#pad', lab), { src: fileUrl(v.picture), size: 768, marks: here, onChange: ms => {
      for (const m of ms.filter(x => x.edited)) edits.set(m.name, { view: name, points: m.points, kind: m.kind });
      if (role && role.name !== 'parting' && edits.has(role.name)) {          // the next region drawn is a new mark
        const r = roleOf(role.name); role = { ...role, name: freeName(r.role, new Set([...all.map(x => x.mark), ...edits.keys()])) };
        pad.setTool(role);
      }
      pending();
    } });
    if (role) pad.setTool(role);
  };
  const draw = () => {
    if (!views.length) { $('#pad', lab).innerHTML = '<div class="empty small" style="padding:18px">Draw the mark views first.</div>'; $('#strip', lab).innerHTML = ''; return; }
    $('#strip', lab).innerHTML = views.map(v => `<figure data-v="${esc(v.view)}"><img src="${fileUrl(v.picture)}"><figcaption>${esc(v.view.replace('_', ' '))}</figcaption></figure>`).join('');
    $$('#strip figure', lab).forEach(f => f.onclick = () => showView(f.dataset.v));
    showView(views.some(v => v.view === viewName) ? viewName : views[0].view);
  };
  $('#draw', lab).onclick = async () => {
    $('#pad', lab).innerHTML = '<div class="empty small" style="padding:18px"><span class="spin"></span> drawing the seven views…</div>';
    const ans = await call('hair.mark', { asset: id, on });
    if (ans.status !== 'done') { $('#pad', lab).innerHTML = `<div class="bad">${esc(ans.message)}</div>`; return; }
    stageName = ans.result.stage;
    views = ans.result.views.map(p => ({ view: p.split('/').pop().replace('.png', ''), picture: p }));
    await loadMarks(); draw();
  };
  $$('[data-role]', lab).forEach(b => b.onclick = () => {
    const r = ROLES.find(x => x.role === b.dataset.role);
    const name = freeName(r.role, new Set([...all.map(m => m.mark), ...edits.keys()]));
    role = { name, kind: r.kind, colour: r.colour, width: 8 };
    $$('[data-role]', lab).forEach(x => x.classList.toggle('on', x === b));
    if (pad) pad.setTool(role); else toast('Draw the mark views first.');
  });
  $('#save', lab).onclick = async () => {
    $('#save', lab).disabled = true;
    const clear = [...removed, ...[...edits.keys()].filter(n => all.some(m => m.mark === n))];
    if (clear.length) { const c = await call('mark.clear', { asset: id, names: clear }); if (c.status !== 'done') return toast(esc(c.message), 'bad'); }
    let ok = 0;
    for (const [name, e] of edits) {
      const keep = (all.find(m => m.mark === name)?.views || []).filter(x => x.view !== e.view && x.stage === stageName);   // its other views on these pictures go back as they were
      for (const v of [...keep.map(x => ({ view: x.view, points: x.points })), { view: e.view, points: e.points }]) {
        const ans = await call('hair.mark', { asset: id, name, on, view: v.view, points: v.points });
        if (ans.status !== 'done') { toast(`${esc(name)}: ${esc(ans.message)}`, 'bad', 14000); continue; }
        ok++;
      }
    }
    toast(`Saved: ${ok} mark view(s) lifted onto the ${on === 'target' ? 'target' : 'split hair'}${removed.size ? `, ${removed.size} taken off (kept aside, never deleted)` : ''}.`, 'ok', 8000);
    edits.clear(); removed.clear(); pending(); await loadMarks(); draw();
  };
  await loadMarks();
}

// ---------------------------------------------------------------- the list, and a new hair asset
async function hairList(main) {
  let c; try { c = await read('asset.cards', { n: 500 }); } catch (e) { return failBox(main, e); }
  const hair = c.cards.filter(x => x.lane === 'hair'), heads = c.cards.filter(x => x.template);
  main.innerHTML = `<div class="page">${page('Hair lab', 'hair from a head: marks drawn by hand, flow, strands, cards, bones, the gate')}
    <div class="panel" style="margin-bottom:16px"><div class="row" style="margin-top:0"><b>Start hair from a head</b>
      <select id="hd">${heads.map(h => `<option value="${esc(h.id)}">${esc(h.name)} (${esc(h.id)})</option>`).join('') || '<option value="">no heads yet: make one on People</option>'}</select>
      <button class="primary" id="go" ${heads.length ? '' : 'disabled'}>Start</button><span class="dim small">The head must have been through head.fit: its fitted template is the scalp.</span></div></div>
    ${hair.length ? `<div class="cards">${hair.map(cardHtml).join('')}</div>` : '<div class="empty"><b>No hair yet</b>Hair starts from a head.</div>'}</div>`;
  bindCards(main);
  $('#go', main).onclick = () => { location.hash = 'hair/new/' + $('#hd', main).value; };
}
async function hairNew(main, head) {
  const cat = await ops();
  main.innerHTML = `<div class="page">${page(`<a href="#hair" class="faint">Hair lab</a> <span class="faint">/</span> new hair`, `from the head ${esc(head || '')}`)}
    <div class="panel">${opForm(cat['hair.new'], { head: head || '' })}</div></div>`;
  bindOpForm(main, { onDone: a => { if (a?.result?.asset) location.hash = 'hair/' + a.result.asset; } });
}
