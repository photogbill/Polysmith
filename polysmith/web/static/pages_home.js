// Home, Connect and Settings.
import { esc, $, $$, read, call, runOp, toast, page, cardHtml, bindCards, gallery, bindGallery, stateChip, gateChip,
  pickFile, fileUrl, when, failBox, legendHtml, tree } from './core.js';

// ---------------------------------------------------------------- Home
export async function home(main) {
  main.innerHTML = `<div class="page">${page('Home', 'what is running, what waits for a look, and the newest work')}<div class="dim">Asking the service…</div></div>`;
  let s, cards;
  try { [s, cards] = await Promise.all([read('status'), read('asset.cards', { n: 12 })]); } catch (e) { return failBox(main, e); }
  const up = (s.comfyui || []).filter(c => c.up);
  const waiting = cards.cards.filter(c => (c.gate || '').startsWith('waiting'));
  const lock = s.card_lock || {};
  const tiles = [
    ['Jobs', `${s.jobs.running || 0} running`, `${s.jobs.pending || 0} waiting · ${s.jobs.done || 0} done · ${s.jobs.failed || 0} failed`, s.jobs.running ? 'waiting' : ''],
    ['ComfyUI', up.length ? `${up.length} answering` : 'none', up.map(c => `${c.name} ${c.version || ''}`).join(' · ') || 'Connect finds one, or works without', up.length ? 'good' : ''],
    ['Blender', s.blender.path_exists ? 'found' : s.blender.set ? 'path wrong' : 'looked for', s.blender.path_exists ? 'in the settings' : 'Connect checks it', s.blender.path_exists ? 'good' : ''],
    ['Game engine', s.gate_engine.path_exists ? 'found' : s.gate_engine.set ? 'path wrong' : 'looked for', 'the gate judges models in it', s.gate_engine.path_exists ? 'good' : ''],
    ['The card', lock.file === 'none set' ? 'no lock file' : lock.held === true ? 'held' : 'free', lock.holder ? `by ${lock.holder}` : 'one job on the graphics card at a time', lock.held === true ? 'waiting' : 'good'],
    ['Disk free', `${s.disk_free_gb ?? '?'} GB`, 'on the drive Polysmith is on', (s.disk_free_gb ?? 99) < 20 ? 'badish' : ''],
  ];
  const start = !cards.cards.length ? `<div class="panel" style="margin-top:18px"><h3>Start here</h3>
    <div class="dim">Three ways in, each complete by itself (the Guide has a page for each):</div>
    <div class="cols" style="margin-top:12px">
      <div class="panel tight"><b>A picture and a ComfyUI</b><div class="dim small">Connect finds your ComfyUI and says what it lacks; Things makes a model from a picture.</div><div class="row"><a class="btn" href="#connect">Connect</a><a class="btn" href="#things">Things</a></div></div>
      <div class="panel tight"><b>A model, no ComfyUI</b><div class="dim small">Take in a model from any tool; Polysmith finishes it and the gate judges it.</div><div class="row"><a class="btn" href="#assets">Take one in</a></div></div>
      <div class="panel tight"><b>Your own workflow</b><div class="dim small">Plug your own ComfyUI workflow into any generative step.</div><div class="row"><a class="btn" href="#connect/workflows">Your workflows</a></div></div>
    </div></div>` : '';
  main.innerHTML = `<div class="page">${page('Home', 'what is running, what waits for a look, and the newest work',
    '<a class="btn" href="#assets">All assets</a><a class="btn" href="#gate">The gate</a>')}
    <div class="stats">${tiles.map(([k, v, sub, cls]) => `<div class="stat ${cls}"><div class="k">${esc(k)}</div><div class="v">${esc(v)}</div><div class="s" title="${esc(sub)}">${esc(sub)}</div></div>`).join('')}</div>
    ${start}
    <h2>Waiting for a look <span class="chip wait">${waiting.length}</span></h2>
    ${waiting.length ? `<div class="cards">${waiting.map(cardHtml).join('')}</div>` : '<div class="dim">Nothing waits for a look.</div>'}
    <h2>Running and waiting jobs</h2>
    ${(s.running_jobs || []).length ? `<table><tr><th>job</th><th>operation</th><th>asset</th><th>state</th><th>queued</th></tr>${s.running_jobs.map(j =>
      `<tr><td class="mono">${esc(j.id)}</td><td>${esc(j.op)}</td><td>${esc(j.asset || '')}</td><td>${stateChip(j.state)}</td><td class="dim">${when(j.queued)}</td></tr>`).join('')}</table>`
      : '<div class="dim">None. Long work (tidy, the gate, a recipe) becomes a job here and goes on while you do other things.</div>'}
    <h2>Newest work</h2>
    ${cards.cards.length ? `<div class="cards">${cards.cards.map(cardHtml).join('')}</div>` : '<div class="empty"><b>No assets yet</b>Take a model in, or make one from a picture.</div>'}
    <h2>Colours on the cards and in the 3D view: how each part was made</h2><div class="legend v3dlegend">${legendRow(cards.legend)}</div>`;
  bindCards(main);
}
function legendRow(legend) {
  return Object.entries(legend || {}).map(([k, v]) => `<span class="origin" title="${esc(v.means)}"><i style="background:${esc(v.colour)}"></i>${esc(k)} <span class="faint">— ${esc(v.means)}</span></span>`).join('<br>');
}

// ---------------------------------------------------------------- Connect
export async function connect(main, sub) {
  main.innerHTML = `<div class="page">${page('Connect', 'every ComfyUI found or added, what each can do and the exact fix for each gap; Blender and the game engine on the same page',
    `<div class="seg"><button data-sub="" class="${!sub ? 'on' : ''}">ComfyUI and programs</button><button data-sub="workflows" class="${sub === 'workflows' ? 'on' : ''}">Your own workflows</button></div>`)}
    <div id="cx"></div></div>`;
  $$('[data-sub]', main).forEach(b => b.onclick = () => { location.hash = 'connect' + (b.dataset.sub ? '/' + b.dataset.sub : ''); });
  const cx = $('#cx', main);
  if (sub === 'workflows') return workflows(cx);
  cx.innerHTML = `<h2>This computer</h2><div class="machine" id="machine"><div class="dim">Asking Blender and the engine for their versions…</div></div>
    <h2>ComfyUI</h2><div id="comfy"><div class="dim">Looking on the default addresses and every one you added…</div></div>
    <h2>Add a ComfyUI</h2>
    <div class="panel"><div class="form" id="addc">
      <label class="f">address<input data-k="url" placeholder="http://127.0.0.1:8188"></label>
      <label class="f">name<input data-k="name" placeholder="what to call it"></label>
      <label class="f">its folder (only if on this computer)<input data-k="folder" placeholder="optional"></label>
      <label class="f">key (a hosted service)<input data-k="key" type="password" placeholder="optional"></label>
      <label class="f">route prefix<input data-k="api_prefix" placeholder="/api for Comfy Cloud"></label>
      <label class="f">card lock file<input data-k="lock_file" placeholder="optional, shared with another program"></label>
      <div class="row wide"><button class="primary" id="addgo">Add and ask it</button>
      <span class="dim small">Another computer: start its ComfyUI with --listen, then give its address here. Comfy Cloud: https://cloud.comfy.org, your key, prefix /api (planned, not tried for real yet).</span></div>
      <div class="wide answer"></div></div></div>
    <h2>Make one small test model</h2>
    <div class="panel"><div class="dim">One job on the first ComfyUI ready for image-to-3D, at the proven setting, only when its card and queue are free. Polysmith draws its own test picture (a wooden stool), or use one of yours: one thing, plain ground.</div>
      <div class="row"><input id="tpic" placeholder="your picture (optional)" style="flex:1;min-width:260px"><button id="tpick">Pick…</button>
      <label class="toggle"><input type="checkbox" id="tsmall"> smaller card: try the untested 512 setting</label>
      <button class="primary" id="tgo">Make the test model</button></div><div id="tans"></div></div>
    <h2>Model files the shipped workflows need</h2><div id="models" class="panel"><div class="dim">…</div></div>`;
  $('#addgo', cx).onclick = async () => {
    const input = {}; $$('#addc input[data-k]', cx).forEach(i => { if (i.value.trim()) input[i.dataset.k] = i.value.trim(); });
    const ans = await runOp('comfy.connect', input, { quiet: true });
    const box = $('#addc .answer', cx);
    if (ans.status === 'done') { box.innerHTML = `<div class="${ans.result.answer.up ? 'ok' : 'bad'}">${ans.result.answer.up ? `answered: ComfyUI ${esc(ans.result.answer.version || '')}, ${esc(ans.result.answer.gpu || '')} ${esc(ans.result.answer.vram_gb || '')} GB` : 'saved, but it did not answer: ' + esc(ans.next || '')}</div>`; loadComfy(); }
    else box.innerHTML = `<div class="bad">${esc(ans.message || ans.status)}</div>`;
  };
  $('#tpick', cx).onclick = () => pickFile(p => { $('#tpic', cx).value = p; }, 'image/*');
  $('#tgo', cx).onclick = async () => {
    const input = {}; if ($('#tpic', cx).value.trim()) input.picture = $('#tpic', cx).value.trim();
    if ($('#tsmall', cx).checked) { input.preset = '512'; input.untested_ok = true; }
    const ans = await runOp('comfy.test', input, { onDone: a => {
      const r = a.result || {};
      $('#tans', cx).innerHTML = r.asset ? `<div class="ok" style="margin-top:8px">Made in ${esc(r.seconds)} s: <a href="#things/${esc(r.asset)}">${esc(r.asset)}</a> (a test-only asset). Next: finish it to the gate from its page.</div>` : '';
    } });
    if (ans.picture) $('#tans', cx).innerHTML = `<div style="margin-top:10px;max-width:220px">${gallery([ans.picture], { square: true })}</div>`;
    bindGallery(cx);
  };
  read('programs.check').then(p => machine($('#machine', cx), p)).catch(e => { $('#machine', cx).innerHTML = `<div class="bad">${esc(e.message)}</div>`; });
  const loadComfy = () => read('comfy.check').then(c => comfy($('#comfy', cx), c)).catch(e => { $('#comfy', cx).innerHTML = `<div class="bad">${esc(e.message)}</div>`; });
  loadComfy();
  read('comfy.models').then(m => {
    $('#models', cx).innerHTML = `<table><tr><th>ability</th><th>file</th><th>goes in</th><th>published at</th></tr>${(m.files || []).map(f =>
      `<tr><td>${esc(f.ability)}</td><td class="mono">${esc(f.name)}</td><td class="mono">models/${esc(f.folder)}</td><td class="small">${f.url ? `<a href="${esc(f.url)}" target="_blank" rel="noreferrer">${esc(f.url)}</a>` : ''}</td></tr>`).join('')}</table>
      <div class="dim small" style="margin-top:8px">Polysmith never downloads into a ComfyUI by itself; copy each into its folder, then ask again.</div>`;
  }).catch(e => { $('#models', cx).innerHTML = `<div class="bad">${esc(e.message)}</div>`; });
}
function check(title, good, detail, fix, meh = false) {
  return `<div class="check ${good ? 'good' : meh ? 'meh' : 'no'}"><div class="ic">${good ? '✓' : meh ? '!' : '✕'}</div><div><div class="t">${esc(title)}</div>
    <div class="d">${detail}</div>${!good && fix ? `<div class="fix">${esc(fix)}</div>` : ''}</div></div>`;
}
function machine(el, p) {
  const b = p.blender || {}, g = p.engine || {};
  const core = Object.entries((p.python || {}).core || {}), opt = Object.entries((p.python || {}).optional || {});
  const okMod = v => (v && typeof v === 'object') ? (v.ok ?? v.found ?? !v.error) : !!v;
  const tpl = Object.entries(p.templates || {});
  el.innerHTML = [
    check('Blender', b.found && b.ok !== false, b.found ? `${esc(b.version)} · <span class="mono small">${esc(b.path)}</span>${b.note ? ' · ' + esc(b.note) : ''}` : 'not found', b.fix || b.note),
    check('Game engine (the gate)', g.found && g.ok !== false, g.found ? `${esc(g.version)} · <span class="mono small">${esc(g.path)}</span>` : 'not found', g.fix || g.note),
    check('Polysmith\'s own Python', core.every(([, v]) => okMod(v)), core.map(([k, v]) => `${esc(k)} ${okMod(v) ? '✓' : '✕'}`).join(' · '), p.python?.fix || 'run install.bat again'),
    check('Optional packages', opt.every(([, v]) => okMod(v)), opt.map(([k, v]) => `${esc(k)} ${okMod(v) ? '✓' : '—'}`).join(' · '), 'install.bat tries each; the stages that need one say so', true),
    check('Templates', tpl.every(([, v]) => v.complete), tpl.map(([k, v]) => `${esc(k)} ${v.complete ? '✓' : '—'}`).join(' · ') || 'none listed', 'run fetch.bat'),
    check('The gate project', p.gate_project?.present, esc(p.gate_project?.folder || ''), 'the gate folder is part of the download: get Polysmith again'),
    ...Object.entries(p.card_locks || {}).map(([f, st]) => check('Card lock', !st.error, `${st.held ? 'held by ' + esc(st.holder) : 'free'} · <span class="mono small">${esc(f)}</span>`, st.error)),
  ].join('') + ((p.switched_off || []).length ? `<div class="check no" style="grid-column:1/-1"><div class="ic">—</div><div><div class="t">Switched off until found</div><div class="d">${p.switched_off.map(esc).join('<br>')}</div></div></div>` : '');
}
function comfy(el, c) {
  const found = c.found || [];
  const ab = c.abilities || {};
  const fit = c.workflow_fit || {};
  const cards = found.map(f => {
    const a = ab[f.name] || {};
    return `<div class="panel" style="margin-bottom:14px"><div class="row" style="margin-top:0">
      <span class="dot" style="background:${f.up ? 'var(--ok)' : 'var(--faint)'};width:11px;height:11px"></span>
      <h3 style="margin:0">${esc(f.name)}</h3><span class="mono dim small">${esc(f.url)}</span>
      ${f.default ? '<span class="chip">default address</span>' : '<span class="chip info">in your settings</span>'}
      ${f.managed_elsewhere ? '<span class="chip">another program owns it</span>' : ''}
      <span style="margin-left:auto"></span>${f.up ? `<span class="chip ok">ComfyUI ${esc(f.version || '')}</span><span class="chip">${esc(f.gpu || '')} · ${esc(f.vram_gb)} GB</span>` : '<span class="chip">not answering</span>'}
      ${!f.default ? `<button class="sm ghost danger" data-rm="${esc(f.name)}">take out</button>` : ''}</div>
      ${f.up ? `<div class="abil" style="margin-top:10px">${Object.entries(a).map(([k, r]) => `<div class="a"><div class="nm">${esc(k)} ${stateChip(r.state)}</div>
        <ul>${(r.gaps || []).map((g, i) => `<li>${esc(g)}</li>${r.fixes && r.fixes[i] ? `<li class="fix">→ ${esc(r.fixes[i])}</li>` : ''}`).join('')}
        ${r.preset ? `<li>starts at the ${esc(r.preset)} setting</li>` : ''}${r.note ? `<li class="faint">${esc(r.note)}</li>` : ''}</ul></div>`).join('')}</div>
        ${Object.entries(fit[f.name] || {}).map(([k, probs]) => `<div class="small" style="margin-top:8px">${esc(k)}: the shipped workflow ${probs.length ? `<span class="bad">does not fit: ${esc(probs.slice(0, 3).join('; '))}${probs.length > 3 ? ` … and ${probs.length - 3} more (doctor.bat keeps them all)` : ''}</span>` : '<span class="ok">fits this ComfyUI\'s own node list</span>'}</div>`).join('')}`
        : `<div class="dim small" style="margin-top:6px">${esc(f.error || 'nothing answered here')}</div>`}</div>`;
  }).join('');
  const routes = Object.entries(c.routes || {});
  el.innerHTML = cards + `<div class="cols"><div class="panel"><h3>Where each ability goes</h3><table>${routes.map(([k, v]) => `<tr><td>${esc(k)}</td><td>${v ? `<span class="ok">${esc(v)}</span>` : '<span class="faint">nowhere yet</span>'}</td></tr>`).join('')}</table></div>
    <div class="panel"><h3>Switched off without a ComfyUI that can</h3>${(c.stages_off || []).length ? `<table>${c.stages_off.map(s => `<tr><td>${esc(s.stage)}</td><td class="dim small">needs ${esc((s.needs || []).join(' or '))}${s.alternative ? ' · ' + esc(s.alternative) : ''}</td></tr>`).join('')}</table>` : '<div class="ok">Nothing: every stage has a way.</div>'}
    <div class="dim small" style="margin-top:8px">Every stage that is not generative runs with no ComfyUI at all.</div></div></div>`;
  $$('[data-rm]', el).forEach(b => b.onclick = async () => {
    if (!confirm(`Take the connection ${b.dataset.rm} out of the settings? A copy of the settings is kept first.`)) return;
    await runOp('comfy.connect', { name: b.dataset.rm, remove: true }); location.reload();
  });
}

async function workflows(el) {
  el.innerHTML = '<div class="dim">…</div>';
  let w; try { w = await read('comfy.workflow_list'); } catch (e) { el.innerHTML = `<div class="bad">${esc(e.message)}</div>`; return; }
  const abilities = Object.keys(w.titles || {});
  const rows = Object.entries(w.workflows || {}).flatMap(([ab, list]) => list.map(m => ({ ab, ...m })));
  el.innerHTML = `<div class="panel"><div class="dim">Build the workflow in ComfyUI, export it with <b>Workflow › Export (API)</b>, and title its input and output nodes
    <span class="mono">POLYSMITH_IMAGE</span>, <span class="mono">POLYSMITH_OUT_MODEL</span> and so on. <a href="#guide/docs/WORKFLOWS.md">The guide has a worked example.</a>
    A workflow you bring starts as <b>unread</b>: say what models and node packs are in it, and until each is known and commercial-OK it blocks export.</div>
    <div class="form" style="margin-top:12px">
      <label class="f">the workflow (.json, API format)<span class="row" style="margin:0"><input id="wf" style="flex:1"><button class="sm" id="wfp">Pick…</button></span></label>
      <label class="f">for<select id="wfa">${abilities.map(a => `<option>${esc(a)}</option>`).join('')}</select></label>
      <label class="f">name<input id="wfn" placeholder="a short name"></label>
      <div class="row"><button class="primary" id="wfgo">Bring it in</button></div><div class="wide" id="wfans"></div></div></div>
    <h2>What each ability looks for</h2><div class="abil">${abilities.map(a => `<div class="a"><div class="nm">${esc(a)}</div><ul>
      ${w.titles[a].need.map(t => `<li class="mono">${esc(t)} <span class="warn">needed</span></li>`).join('')}${w.titles[a].may.map(t => `<li class="mono">${esc(t)}</li>`).join('')}</ul></div>`).join('')}</div>
    <h2>Brought so far</h2>${rows.length ? rows.map(m => `<div class="panel tight" style="margin-bottom:10px"><div class="row" style="margin:0">
      <b>${esc(m.name)}</b><span class="chip">${esc(m.ab)}</span>${m.in_use ? '<span class="chip acc">in use</span>' : ''}
      <span class="chip ${m.ledger === 'ok' ? 'ok' : m.ledger === 'unread' ? 'wait' : 'bad'}">ledger: ${esc(m.ledger)}</span>
      <span class="dim small">${esc(m.nodes)} nodes · added ${when(m.added)} by ${esc(m.by)}</span><span style="margin-left:auto"></span>
      <button class="sm" data-chk="${esc(m.ab)}|${esc(m.name)}">Check against a running ComfyUI</button></div>
      <div class="small" style="margin-top:6px">titles: ${Object.entries(m.titles || {}).map(([t, f]) => `<span class="mono">${esc(t)}</span> → node ${esc(f.node)} ${esc(f.class_type)}.${esc(f.field)}`).join(' · ')}</div>
      <div class="small dim">models named: ${esc((m.models || []).join(', ') || 'none')}</div>
      ${(m.not_for_commercial_use || []).length ? `<div class="bad small">not for commercial use: ${esc(m.not_for_commercial_use.join(', '))}</div>` : ''}
      <div class="chk small" style="margin-top:6px"></div>
      <details style="margin-top:6px"><summary class="dim small">Say what is in it</summary>
        <div class="dim small" style="margin:6px 0">One line per model file and node pack: what, licence as read, where read, yes/no for commercial use. Or a ledger key.</div>
        <textarea data-say="${esc(m.ab)}|${esc(m.name)}">${esc(JSON.stringify((m.contents_said || []).length ? m.contents_said : (m.models || []).map(x => ({ what: x, licence: '', read_at: '', commercial_ok: null })), null, 1))}</textarea>
        <div class="row"><button class="sm primary" data-saygo="${esc(m.ab)}|${esc(m.name)}">Save what is in it</button></div></details></div>`).join('')
      : '<div class="dim">None yet: every ability uses the workflow Polysmith ships.</div>'}`;
  $('#wfp', el).onclick = () => pickFile(p => { $('#wf', el).value = p; }, '.json');
  $('#wfgo', el).onclick = async () => {
    const ans = await runOp('comfy.workflow_add', { file: $('#wf', el).value.trim(), ability: $('#wfa', el).value, name: $('#wfn', el).value.trim() }, { quiet: true });
    if (ans.status === 'done') { toast('Brought in: ' + esc(ans.result.said), 'ok', 9000); workflows(el); }
    else $('#wfans', el).innerHTML = `<div class="bad">${esc(ans.message)}</div>`;
  };
  $$('[data-chk]', el).forEach(b => b.onclick = async () => {
    const [ability, name] = b.dataset.chk.split('|'); const box = $('.chk', b.closest('.panel'));
    box.innerHTML = '<span class="spin"></span>';
    try {
      const r = await read('comfy.workflow_check', { ability, name });
      box.innerHTML = !r.checked ? `<span class="warn">${esc(r.said)}</span>` : `${r.fits ? '<span class="ok">fits ' + esc(r.connection) + '</span>' : '<span class="bad">does not fit ' + esc(r.connection) + '</span>'}
        ${r.missing_nodes.length ? `<div class="bad">missing nodes: ${esc(r.missing_nodes.join(', '))}</div>` : ''}${r.missing_files.length ? `<div class="bad">${r.missing_files.map(esc).join('<br>')}</div>` : ''}
        <div class="dim">node packs: ${esc(Object.keys(r.node_packs).join(', ') || 'only ComfyUI\'s own nodes')}</div>`;
    } catch (e) { box.innerHTML = `<span class="bad">${esc(e.message)}</span>`; }
  });
  $$('[data-saygo]', el).forEach(b => b.onclick = async () => {
    const [ability, name] = b.dataset.saygo.split('|');
    let contents; try { contents = JSON.parse($(`textarea[data-say="${b.dataset.saygo}"]`, el).value); } catch (e) { return toast('That is not valid JSON: ' + esc(e.message), 'bad'); }
    const ans = await runOp('comfy.workflow_say', { ability, name, contents }, { quiet: true });
    if (ans.status === 'done') { toast(`Ledger state: ${esc(ans.result.ledger)}`, ans.result.ledger === 'ok' ? 'ok' : ''); workflows(el); }
    else toast(esc(ans.message), 'bad', 12000);
  });
}

// ---------------------------------------------------------------- Settings
export async function settingsPage(main) {
  main.innerHTML = `<div class="page">${page('Settings', 'folders, the ComfyUI addresses, the Blender and engine paths, the card lock, tiers and budgets')}<div class="dim">…</div></div>`;
  let g; try { g = await read('settings.get'); } catch (e) { return failBox(main, e); }
  const s = g.settings, c = s.comfy || {}, w = s.window || {};
  main.innerHTML = `<div class="page">${page('Settings', `this computer's own settings live in <span class="mono">${esc(g.file)}</span> (never pushed); a copy is kept before every change`)}
    <h2>Folders</h2><div class="panel"><div class="kv">${Object.entries(g.folders).map(([k, v]) => `<div>${esc(k)}</div><div class="mono">${esc(v)}</div>`).join('')}</div>
      <div class="dim small" style="margin-top:8px">Everything Polysmith writes stays in its own folder: never on the system drive or in your user folder.</div></div>
    <h2>Programs</h2><div class="panel"><div class="form">
      <label class="f">Blender (empty: look for it)<input data-set="blender" value="${esc(s.blender)}"></label>
      <label class="f">Game engine, Godot 4.4+ (its console program)<input data-set="godot" value="${esc(s.godot)}"></label>
      <label class="f wide">More folders to look in (separate with ;)<input data-set="search_folders" value="${esc((s.search_folders || []).join('; '))}"></label></div></div>
    <h2>ComfyUI</h2><div class="panel"><div class="form">
      <label class="toggle"><input type="checkbox" data-set="comfy.wait_for_others" ${c.wait_for_others ? 'checked' : ''}> wait while someone else's jobs are queued</label>
      <label class="toggle"><input type="checkbox" data-set="comfy.free_after_heavy" ${c.free_after_heavy ? 'checked' : ''}> ask ComfyUI to free its memory after a heavy job</label>
      <label class="f">longest wait for the card (minutes)<input data-set="comfy.wait_minutes" value="${esc(c.wait_minutes)}"></label>
      <label class="f">seconds to wait for an answer when looking<input data-set="comfy.find_timeout" value="${esc(c.find_timeout)}"></label></div>
      <table style="margin-top:12px"><tr><th>connection</th><th>address</th><th>key</th><th>card lock</th><th>other program owns it</th></tr>
      ${(s.connections || []).map(x => `<tr><td>${esc(x.name)}</td><td class="mono">${esc(x.url)}${x.api_prefix ? esc(x.api_prefix) : ''}</td><td>${esc(x.key || '—')}</td><td class="mono small">${esc(x.lock_file || '—')}</td><td>${x.managed_elsewhere ? 'yes' : 'no'}</td></tr>`).join('') || '<tr><td colspan="5" class="dim">none added; the two default addresses are always tried</td></tr>'}</table>
      <div class="row"><a class="btn" href="#connect">Add or take out on Connect</a></div></div>
    <h2>The window</h2><div class="panel"><div class="form">
      <label class="f">signed as (goes into each asset's record)<input data-set="window.who" value="${esc(w.who || '')}" placeholder="a person, in the window"></label>
      <label class="f">port (empty: the first free from 8770)<input data-set="window.port" value="${esc(w.port || '')}"></label></div></div>
    <div class="row" style="margin-top:14px"><button class="primary" id="save">Save the changes</button><span class="dim small" id="said"></span></div>
    <h2>Light presets for the gate</h2><div class="panel">${(g.light_presets || []).map(l => `<span class="chip" style="margin:2px">${esc(l)}</span>`).join('')}
      <div class="dim small" style="margin-top:8px">A game adds its own as local\\gate_lights\\&lt;name&gt;.json, so a model is judged under the light it will be seen in.</div></div>
    <h2>Tiers and their starting budgets</h2><div class="panel"><div class="dim small" style="margin-bottom:8px">${esc(g.budgets_note)}</div>
      <table><tr><th></th>${g.tiers.map(t => `<th>${esc(t)}</th>`).join('')}</tr>${Object.entries(g.budgets).map(([k, v]) =>
        `<tr><td>${esc(k)}</td>${typeof v === 'object' && !Array.isArray(v) && g.tiers.some(t => t in v) ? g.tiers.map(t => `<td>${esc(JSON.stringify(v[t] ?? '—'))}</td>`).join('') : `<td colspan="${g.tiers.length}">${esc(JSON.stringify(v))}</td>`}</tr>`).join('')}</table></div></div>`;
  $('#save', main).onclick = async () => {
    const set = {};
    $$('[data-set]', main).forEach(i => {
      const k = i.dataset.set; const cur = k.includes('.') ? (s[k.split('.')[0]] || {})[k.split('.')[1]] : s[k];
      const v = i.type === 'checkbox' ? i.checked : i.value.trim();
      const was = Array.isArray(cur) ? cur.join('; ') : cur ?? '';
      if (i.type === 'checkbox' ? v !== !!cur : String(v) !== String(was)) set[k] = v;
    });
    if (!Object.keys(set).length) return toast('Nothing changed.');
    const ans = await runOp('settings.set', { set }, { quiet: true });
    if (ans.status === 'done') { $('#said', main).innerHTML = `saved ${esc(ans.result.changed.join(', '))}; the copy before: <span class="mono">${esc(ans.result.kept_copy || 'none (first save)')}</span> ${(ans.result.said || []).map(x => `<div class="warn">${esc(x)}</div>`).join('')}`; toast('Saved.', 'ok'); }
    else toast(esc(ans.message), 'bad', 12000);
  };
}
