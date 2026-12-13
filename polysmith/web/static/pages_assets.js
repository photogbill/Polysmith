// Assets, People, Things, and one asset's page (its 3D view coloured by how it was made, its stages, its pictures,
// what can be done to it, its gate, marks, notes and licences).
import { esc, $, $$, read, call, runOp, toast, page, cardHtml, bindCards, gallery, bindGallery, gateChip, tree, picturesIn,
  pickFile, fileUrl, when, failBox, ops, opForm, bindOpForm, originChips, originColour, showAnswer } from './core.js';
import { Viewer, viewerHtml } from './viewer.js';
import { runCard, bindRun } from './pages_gate.js';

export const LANE_OPS = {
  things: ['recipe.run', 'mesh.mend', 'mesh.straighten', 'mesh.tidy', 'mesh.measure', 'mesh.retopo', 'mesh.uv', 'mesh.bake',
    'mesh.texture_up', 'mesh.lod', 'mesh.collision', 'mesh.delight', 'mesh.repaint', 'mark.views', 'mark.add', 'mark.lift',
    'mark.parts', 'mesh.split_part', 'mesh.articulate', 'gate.run', 'asset.export', 'forge.handoff', 'asset.rollback', 'asset.checkpoint'],
  head: ['recipe.head_only', 'head.landmarks', 'head.fit', 'head.delight', 'head.bake', 'head.skin_detail', 'head.eyes', 'head.mouth',
    'head.shapes', 'head.lod', 'head.join', 'head.gate', 'head.export', 'asset.rollback'],
  hands: ['hands.find', 'hands.graft', 'hands.skin', 'hands.poses', 'hands.gate', 'asset.rollback'],
  body: ['recipe.person_principal', 'body.join_head', 'body.atlas', 'body.rig', 'body.rig_compare', 'body.weights_transfer', 'body.weights',
    'body.correctives', 'body.bones', 'body.wear', 'body.bake_sim', 'body.lod', 'body.gate', 'gate.run', 'asset.export', 'asset.rollback'],
  motions: ['body.motions', 'body.bake_sim'],
};
const STAGE_PREFIX = { head: ['in', 'head.'], hands: ['hands.'], body: ['in', 'body.', 'recipe.', 'mesh.', 'gate.'], motions: ['body.motions', 'body.bake_sim', 'hands.poses'], things: null };

// ---------------------------------------------------------------- Assets
export async function assetsPage(main) {
  main.innerHTML = `<div class="page">${page('Assets', 'every asset as a card: its tier, its stage, its last gate result, and how it was made')}<div class="dim">…</div></div>`;
  let c; try { c = await read('asset.cards', { n: 500 }); } catch (e) { return failBox(main, e); }
  main.innerHTML = `<div class="page">${page('Assets', 'every asset as a card: its tier, its stage, its last gate result, and how it was made',
    '<button class="primary" id="takein">Take a model in</button>')}
    <div class="panel" id="tibox" style="display:none;margin-bottom:16px"><h3>Take a model in</h3><div class="dim small">From any tool: .glb, .gltf, .fbx, .obj or .blend. It is copied in; your file is never changed.</div>
      <div class="form" style="margin-top:10px">
        <label class="f wide">the model<span class="row" style="margin:0"><input id="tf" style="flex:1" placeholder="its full path, or Pick…"><button class="sm" id="tfp">Pick…</button></span></label>
        <label class="f">name<input id="tn" placeholder="from the file's name"></label>
        <label class="f">kind<select id="tk">${['prop', 'piece', 'vehicle', 'creature', 'person'].map(k => `<option>${k}</option>`).join('')}</select></label>
        <label class="f">tier<select id="tt">${['named', 'crowd', 'principal', 'film'].map(k => `<option>${k}</option>`).join('')}</select></label>
        <label class="f">real height (m)<input id="th" placeholder="e.g. 0.45"></label>
        <div class="row"><button class="primary" id="tgo">Take it in</button></div></div></div>
    <div class="row"><div class="seg" id="lanes">${['all', 'people', 'things', 'hair'].map(l => `<button data-l="${l}" class="${l === 'all' ? 'on' : ''}">${l}</button>`).join('')}</div>
      <div class="seg" id="gates">${['any gate', 'passed', 'failed', 'waiting for a look', 'not run'].map(l => `<button data-g="${l}" class="${l === 'any gate' ? 'on' : ''}">${l}</button>`).join('')}</div>
      <input id="q" placeholder="find by name" style="margin-left:auto;width:220px"></div>
    <div class="cards" id="grid" style="margin-top:12px"></div></div>`;
  let lane = 'all', gate = 'any gate';
  const draw = () => {
    const q = $('#q', main).value.toLowerCase();
    const list = c.cards.filter(x => (lane === 'all' || x.lane === lane) && (gate === 'any gate' || (x.gate || 'not run') === gate)
      && (!q || (x.name + ' ' + x.id).toLowerCase().includes(q)));
    $('#grid', main).innerHTML = list.map(cardHtml).join('') || '<div class="empty"><b>Nothing here</b>Take a model in, or make one from a picture on Things.</div>';
    bindCards(main);
  };
  $$('#lanes button', main).forEach(b => b.onclick = () => { lane = b.dataset.l; $$('#lanes button', main).forEach(x => x.classList.toggle('on', x === b)); draw(); });
  $$('#gates button', main).forEach(b => b.onclick = () => { gate = b.dataset.g; $$('#gates button', main).forEach(x => x.classList.toggle('on', x === b)); draw(); });
  $('#q', main).oninput = draw;
  $('#takein', main).onclick = () => { const t = $('#tibox', main); t.style.display = t.style.display === 'none' ? 'block' : 'none'; };
  $('#tfp', main).onclick = () => pickFile(p => { $('#tf', main).value = p; }, '.glb,.gltf,.fbx,.obj,.blend');
  $('#tgo', main).onclick = async () => {
    const h = parseFloat($('#th', main).value);
    const input = { file: $('#tf', main).value.trim(), kind: $('#tk', main).value, tier: $('#tt', main).value };
    if ($('#tn', main).value.trim()) input.name = $('#tn', main).value.trim();
    if (h > 0) input.size = { height: h };
    const ans = await runOp('asset.new', input);
    if (ans.status === 'done') location.hash = (input.kind === 'person' ? 'people/' : 'things/') + ans.result.asset;
  };
  draw();
}

// ---------------------------------------------------------------- one asset
/** The shared asset view. lane: things | head | hands | body | motions. */
export async function assetView(el, id, lane = 'things') {
  el.innerHTML = '<div class="dim">Loading the asset…</div>';
  let a, made;
  try { [a, made] = await Promise.all([read('asset.get', { asset: id }), read('asset.made', { asset: id }).catch(() => null)]); }
  catch (e) { el.innerHTML = `<div class="empty"><b>${esc(id)}</b>${esc(e.message)}</div>`; return; }
  const pre = STAGE_PREFIX[lane];
  const stages = (a.stages || []).filter(s => !pre || pre.some(p => s.stage.replace(/^\d+_/, '').startsWith(p)));
  const cat = await ops();
  const actions = (LANE_OPS[lane] || LANE_OPS.things).filter(o => cat[o]);
  el.innerHTML = `<div class="row" style="margin:0 0 14px">${gateChip((a.gate || {}).state)}<span class="chip">${esc(a.kind)}</span><span class="chip">${esc(a.tier)} tier</span>
      ${a.test_only ? '<span class="chip test">test only</span>' : ''}${a.exportable?.ok ? '<span class="chip ok">exportable</span>' : `<span class="chip" title="${esc((a.exportable?.why || []).join('; '))}">not exportable yet</span>`}
      <span class="dim small">now at ${esc(a.current || '—')} · metres, Y up, front +Z</span><span style="margin-left:auto">${originChips(made?.origins)}</span></div>
    <div class="split"><div>${viewerHtml('v3d_' + id)}
        <h2>Looks from Blender</h2><div class="row">${['front', 'left', 'back', 'right', 'three_quarter', 'top'].map(v => `<button class="sm" data-v="${v}">${v.replace('_', ' ')}</button>`).join('')}
          <select id="shade">${['clay', 'wire', 'textured', 'normals', 'uv'].map(s => `<option>${s}</option>`).join('')}</select></div>
        <div id="looks"></div>
        <h2>How it was made, by part</h2><div class="panel tight">${(made?.parts || []).length ? `<table><tr><th>part</th><th>shape</th><th>surface</th></tr>${made.parts.map(p => `<tr><td class="mono">${esc(p.mesh)}</td>
          <td><span class="origin"><i style="background:${originColour(p.shape)}"></i>${esc(p.shape)}</span></td><td><span class="origin"><i style="background:${originColour(p.surface)}"></i>${esc(p.surface)}</span></td></tr>`).join('')}
          ${(made.also || []).map(p => `<tr><td>${esc(p.part)}</td><td colspan="2"><span class="origin"><i style="background:${originColour(p.shape)}"></i>${esc(p.shape)}</span> <span class="dim small">${esc(p.note)}</span></td></tr>`).join('')}</table>`
          : '<div class="dim small">—</div>'}</div></div>
      <div>
        <h2 style="margin-top:0">Stages</h2><div class="panel tight"><div class="timeline">${stages.length ? stages.slice().reverse().map(s => `<div class="st ${s.rolled_back ? 'back' : ''} ${s.stage === a.current ? 'on' : ''}" data-stage="${esc(s.stage)}">
          <span class="n">${esc(s.stage.split('_')[0])}</span><div><div class="op">${esc(s.stage.replace(/^\d+_/, ''))}${s.rolled_back ? ' <span class="faint">(rolled back)</span>' : ''}</div>
          <div class="w">${esc(s.who || '')} · ${when(s.finished)}</div></div><span class="faint small">${esc((s.tools || []).filter(t => t !== 'polysmith').slice(0, 3).join(', '))}</span></div>`).join('') : '<div class="dim small">no stages in this part yet</div>'}</div></div>
        <div id="stagebox"></div>
        <h2>Do</h2><div class="panel tight"><div class="row" style="margin-top:0">${actions.map(o => `<button class="sm" data-do="${esc(o)}">${esc(o)}</button>`).join('')}</div><div id="doform"></div></div>
        <h2>The gate</h2><div id="gatebox"><div class="dim small">…</div></div>
        <h2>Marks</h2><div id="marksbox" class="panel tight"><div class="dim small">…</div></div>
        <h2>Notes</h2><div class="panel tight"><div id="notes">${(a.notes || []).length ? a.notes.slice().reverse().map(n => `<div class="lines"><div><span class="dim small">${when(n.at)} · ${esc(n.who)}</span><br>${esc(n.text)}</div></div>`).join('') : '<div class="dim small">none</div>'}</div>
          <div class="row"><input id="note" placeholder="a note about this asset, for whoever works on it next" style="flex:1"><button id="notego">Add</button></div></div>
        <h2>Licences in its history</h2><div class="panel tight small">${Object.entries(a.licences || {}).map(([k, v]) => `<div class="lines"><div><span class="mono">${esc(k)}</span> <span class="dim">${esc(v)}</span></div></div>`).join('') || '<span class="dim">—</span>'}
          ${(a.exportable?.why || []).length ? `<div class="warn" style="margin-top:6px">not exportable: ${esc(a.exportable.why.join('; '))}</div>` : ''}</div>
      </div></div>`;
  // 3D view, with levels and collision when the current stage carries them
  const v = new Viewer($('#v3d_' + CSS.escape(id), el));
  v.setMade(made);
  let extras = {};
  try {
    const cur = await read('asset.stage', { asset: id });
    const models = cur.files.models.map(f => f.file);
    extras = { lods: models.filter(f => /\/lods\/lod\d+\.glb$/.test(f)).sort(), collision: models.find(f => /\/collision\.glb$/.test(f)) || null };
  } catch { /* the model alone */ }
  if (a.model) v.load(fileUrl(a.model), extras); else $('.loading', el).textContent = 'No model yet.';
  // looks
  $$('[data-v]', el).forEach(b => b.onclick = async () => {
    const sh = $('#shade', el).value; b.disabled = true;
    toast(`Asking Blender for ${esc(b.dataset.v)} in ${esc(sh)}…`, '', 3000);
    const ans = await call('look', { asset: id, view: b.dataset.v, shading: sh }); b.disabled = false;
    if (ans.status !== 'done') return toast(esc(ans.message || 'no picture'), 'bad', 10000);
    const box = $('#looks', el); const g = box.querySelector('.gallery');
    const fig = `<figure data-src="${fileUrl(ans.result.picture)}" data-cap="${esc(ans.result.view)} · ${esc(ans.result.shading)}"><img src="${fileUrl(ans.result.picture)}"><figcaption>${esc(ans.result.view)} · ${esc(ans.result.shading)} · ${esc(ans.result.stage)}</figcaption></figure>`;
    if (g) g.insertAdjacentHTML('afterbegin', fig); else box.innerHTML = `<div class="gallery">${fig}</div>`;
    bindGallery(box);
  });
  // stages
  const showStage = async s => {
    $$('.timeline .st', el).forEach(x => x.classList.toggle('on', x.dataset.stage === s));
    const box = $('#stagebox', el); box.innerHTML = '<div class="dim small" style="margin-top:10px">…</div>';
    try {
      const st = await read('asset.stage', { asset: id, stage: s.split('_')[0] });
      const pics = st.files.pictures.map(f => f.file);
      box.innerHTML = `<div class="panel" style="margin-top:12px"><div class="row" style="margin-top:0"><b>${esc(st.stage)}</b><span class="dim small">${esc(st.who || '')} · ${when(st.finished)}</span>
        <span style="margin-left:auto"></span><button class="sm" data-load="${esc(s)}">show this stage in 3D</button></div>
        ${pics.length ? gallery(pics.slice(0, 30), { caption: f => f.split('/').slice(-1)[0] }) : ''}
        <details ${pics.length ? '' : 'open'} style="margin-top:10px"><summary class="dim small">what it says (its whole result)</summary><div style="margin-top:8px">${tree(st.result)}</div></details>
        <details style="margin-top:6px"><summary class="dim small">parameters and tools</summary><div style="margin-top:8px">${tree({ params: st.params, tools: st.tools, run: st.run })}</div></details></div>`;
      bindGallery(box);
      $('[data-load]', box).onclick = () => {
        const m = st.files.models.find(f => f.name === 'model.glb');
        if (m) v.load(fileUrl(m.file), { lods: st.files.models.filter(f => /^lods\/lod\d+\.glb$/.test(f.name)).map(f => f.file),
          collision: (st.files.models.find(f => f.name === 'collision.glb') || {}).file });
        read('asset.made', { asset: id, stage: s.split('_')[0] }).then(mm => v.setMade(mm)).catch(() => {});
      };
    } catch (e) { box.innerHTML = `<div class="bad">${esc(e.message)}</div>`; }
  };
  $$('.timeline .st', el).forEach(x => x.onclick = () => showStage(x.dataset.stage));
  // actions: each operation's own form
  $$('[data-do]', el).forEach(b => b.onclick = () => {
    const o = cat[b.dataset.do]; $$('[data-do]', el).forEach(x => x.classList.toggle('on', x === b));
    const preset = b.dataset.do === 'recipe.run' ? { recipe: a.tier === 'principal' || a.tier === 'film' ? 'prop_hero' : 'prop_finish' } : {};
    $('#doform', el).innerHTML = `<div style="margin-top:10px"><div class="dim small" style="margin-bottom:8px">${esc(o.what)}</div>${opForm(o, preset, { hide: ['asset'] })}</div>`;
    bindOpForm($('#doform', el), { fixed: { asset: id }, onDone: a => { if (o.kind === 'change' && a && a.status === 'done') setTimeout(() => assetView(el, id, lane), 1500); } });
  });
  // gate, marks, notes
  read('gate.runs', { asset: id, n: 4 }).then(g => {
    const box = $('#gatebox', el);
    box.innerHTML = g.runs.length ? g.runs.slice(0, 1).map(r => runCard(r, g.defects)).join('') +
      (g.runs.length > 1 ? `<a class="small" href="#gate/${esc(id)}">all ${g.runs.length}${g.runs.length >= 4 ? '+' : ''} runs of this asset on the Gate page</a>` : '')
      : '<div class="dim small">Not through the gate yet. The gate is the game engine: a model passes only when it looks right there.</div>';
    bindRun(box, () => assetView(el, id, lane));
  }).catch(e => { $('#gatebox', el).innerHTML = `<div class="bad small">${esc(e.message)}</div>`; });
  read('mark.get', { asset: id }).then(m => {
    $('#marksbox', el).innerHTML = m.marks.length ? `<table><tr><th>mark</th><th>kind</th><th>purpose</th><th>views</th><th>landed</th></tr>${m.marks.map(x => `<tr><td>${esc(x.mark)}</td><td>${esc(x.kind)}</td><td>${esc(x.purpose || '')}</td>
      <td class="small">${esc(x.views.map(v => v.view).join(', '))}</td><td class="small">${x.lifted ? `${esc(x.lifted.triangles)} triangles${x.lifted.on_current_model ? '' : ' <span class="warn">(on an earlier model)</span>'}` : '<span class="faint">not lifted</span>'}</td></tr>`).join('')}</table>`
      : '<div class="dim small">none. Marks are drawn on the mark views (mark.views, then mark.add), or by hand in the Hair lab.</div>';
  }).catch(() => {});
  $('#notego', el).onclick = async () => {
    const t = $('#note', el).value.trim(); if (!t) return;
    const ans = await runOp('asset.note', { asset: id, text: t }, { quiet: true });
    if (ans.status === 'done') { $('#notes', el).insertAdjacentHTML('afterbegin', `<div class="lines"><div><span class="dim small">just now · ${esc(ans.result.who)}</span><br>${esc(t)}</div></div>`); $('#note', el).value = ''; }
    else toast(esc(ans.message), 'bad');
  };
  if (a.current) showStage(a.current);
}

// ---------------------------------------------------------------- Things
export async function thingsPage(main, id) {
  if (id) {
    main.innerHTML = `<div class="page">${page(`<a href="#things" class="faint">Things</a> <span class="faint">/</span> ${esc(id)}`, 'one thing: its stages, levels of detail and collision')}<div id="av"></div></div>`;
    return assetView($('#av', main), id, 'things');
  }
  let c; try { c = await read('asset.cards', { lane: 'things', n: 500 }); } catch (e) { return failBox(main, e); }
  const cat = await ops();
  main.innerHTML = `<div class="page">${page('Things', 'props, furniture, vehicles, building pieces: finished to a tier and judged by the gate',
    '<button class="primary" id="gen">Make one from a picture</button><a class="btn" href="#assets">Take a model in</a>')}
    <div class="panel" id="genbox" style="display:none;margin-bottom:16px"><h3>A picture to a model</h3>
      <div class="dim small">One job on the first ComfyUI ready for it (Connect shows which), only when its card and queue are free. One thing on a plain ground works best.</div>
      <div style="margin-top:10px">${cat['generate.model'] ? opForm(cat['generate.model'], { tier: 'named', kind: 'prop' }) : '<div class="warn">generate.model is not here</div>'}</div></div>
    ${c.cards.length ? `<div class="cards">${c.cards.map(cardHtml).join('')}</div>` : '<div class="empty"><b>No things yet</b>Make one from a picture, or take a model in.</div>'}</div>`;
  bindCards(main);
  $('#gen', main).onclick = () => { const b = $('#genbox', main); b.style.display = b.style.display === 'none' ? 'block' : 'none'; };
  bindOpForm($('#genbox', main), { onDone: a => { if (a?.result?.asset) location.hash = 'things/' + a.result.asset; } });
}

// ---------------------------------------------------------------- People
function groups(cards) {
  const by = new Map();
  const key = c => c.head_asset || c.id;
  for (const c of cards) {
    if (c.lane === 'hair') continue;
    const isHead = !!c.template;
    const k = isHead ? c.id : key(c);
    const g = by.get(k) || { key: k, head: null, body: null, hair: [], cards: [] };
    if (isHead) g.head = c; else g.body = c;
    g.cards.push(c); by.set(k, g);
  }
  for (const c of cards.filter(c => c.lane === 'hair')) {
    const g = by.get(c.head_asset) || { key: c.head_asset || c.id, head: null, body: null, hair: [], cards: [] };
    g.hair.push(c); by.set(g.key, g);
  }
  return [...by.values()];
}
export async function peoplePage(main, id, tab) {
  let c; try { c = await read('asset.cards', { n: 500 }); } catch (e) { return failBox(main, e); }
  const people = groups(c.cards.filter(x => x.lane === 'people' || x.lane === 'hair'));
  const g = id ? people.find(p => p.key === id || p.head?.id === id || p.body?.id === id || p.hair.some(h => h.id === id)) : null;
  if (!g) {
    const cat = await ops();
    main.innerHTML = `<div class="page">${page('People', 'one person: head, hair, hands, body and motions, each with its stages, its 3D view and its stills',
      '<button class="primary" id="newhead">A new head</button><button id="newbody">A new body</button>')}
      <div class="panel" id="nh" style="display:none;margin-bottom:14px"><h3>A head from a portrait</h3><div class="dim small">The portrait, a likeness target (a head-and-shoulders model made from it) and, to join it, the person's rigged body.</div>
        <div style="margin-top:10px">${cat['head.new'] ? opForm(cat['head.new'], { tier: 'principal' }) : ''}</div></div>
      <div class="panel" id="nb" style="display:none;margin-bottom:14px"><h3>A body</h3><div class="dim small">A body from anywhere, rigged or not; name its head asset to join them.</div>
        <div style="margin-top:10px">${cat['body.new'] ? opForm(cat['body.new'], { tier: 'principal' }) : ''}</div></div>
      ${people.length ? `<div class="cards">${people.map(p => { const lead = p.head || p.body || p.hair[0];
        return cardHtml({ ...lead, name: (p.head || p.body || lead).name }).replace(`data-href="`, `data-person="${esc(p.key)}" data-href="`); }).join('')}</div>`
        : '<div class="empty"><b>No people yet</b>A person starts with a head (from a portrait) or a body.</div>'}</div>`;
    $$('.card', main).forEach(x => x.onclick = () => { location.hash = 'people/' + x.dataset.person; });
    $('#newhead', main).onclick = () => { const b = $('#nh', main); b.style.display = b.style.display === 'none' ? 'block' : 'none'; };
    $('#newbody', main).onclick = () => { const b = $('#nb', main); b.style.display = b.style.display === 'none' ? 'block' : 'none'; };
    bindOpForm(main, { onDone: a => { if (a?.result?.asset) location.hash = 'people/' + a.result.asset; } });
    return;
  }
  const tabs = [['head', 'Head', g.head], ['hair', 'Hair', g.hair[0]], ['hands', 'Hands', g.body], ['body', 'Body', g.body], ['motions', 'Motions', g.body]];
  const t = tab || (g.head ? 'head' : 'body');
  const name = (g.head || g.body || g.hair[0]).name;
  main.innerHTML = `<div class="page">${page(`<a href="#people" class="faint">People</a> <span class="faint">/</span> ${esc(name)}`,
    `head ${esc(g.head?.id || '—')} · body ${esc(g.body?.id || '—')} · hair ${esc(g.hair.map(h => h.id).join(', ') || '—')}`)}
    <div class="tabs">${tabs.map(([k, l, a]) => `<button data-t="${k}" class="${k === t ? 'on' : ''}">${l}${a ? ` ${gateChip(a.gate).replace('gate: ', '')}` : ' <span class="faint small">none</span>'}</button>`).join('')}</div>
    <div id="pv"></div></div>`;
  $$('.tabs button', main).forEach(b => b.onclick = () => { location.hash = `people/${g.key}/${b.dataset.t}`; });
  const pv = $('#pv', main);
  if (t === 'hair') {
    pv.innerHTML = g.hair.length ? `<div class="cards">${g.hair.map(cardHtml).join('')}</div><div class="dim small" style="margin-top:10px">Hair is made in the Hair lab: marks drawn by hand, the flow, the strands, the cards.</div>`
      : `<div class="empty"><b>No hair yet</b>${g.head ? `Make it in the Hair lab from this head. <div class="row" style="justify-content:center"><a class="btn" href="#hair/new/${esc(g.head.id)}">Start the hair</a></div>` : 'Hair is made from a head.'}</div>`;
    bindCards(pv); return;
  }
  const asset = t === 'head' ? g.head : g.body;
  if (!asset) { pv.innerHTML = `<div class="empty"><b>No ${t === 'head' ? 'head' : 'body'} for this person yet</b>${t === 'head' ? 'A head is made from a portrait: head.new on the People page.' : 'body.new takes in a body, and names this head to join it.'}</div>`; return; }
  return assetView(pv, asset.id, t);
}
export { showAnswer, picturesIn };
