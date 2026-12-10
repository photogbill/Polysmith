// Polysmith's window: Home, Assets (each with its 3D view, stages, looks, marks and gate), Runs.
// Every action calls the same operations the connector calls (POST /api/call).
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

const main = document.getElementById('main');
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const get = u => fetch(u).then(r => r.json());
const call = (op, input, dry_run = false) =>
  fetch('/api/call', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                       body: JSON.stringify({ op, input, dry_run }) }).then(r => r.json());
function toast(msg, ms = 4000) {
  const t = document.getElementById('toast'); t.textContent = msg; t.style.display = 'block';
  clearTimeout(toast.h); toast.h = setTimeout(() => (t.style.display = 'none'), ms);
}
function gateBadge(state) {
  const s = state || 'not run';
  const cls = s === 'passed' ? 'b-passed' : s === 'failed' ? 'b-failed' : s.startsWith('waiting') ? 'b-wait' : 'b-none';
  return `<span class="badge ${cls}">gate: ${esc(s)}</span>`;
}
function fileUrl(rel) { return '/file?path=' + encodeURIComponent(rel); }

// ------------------------------------------------------------------ Home
async function home() {
  main.innerHTML = '<h1>Home</h1><div class="dim">Asking the service…</div>';
  const a = await get('/api/status');
  if (a.status !== 'done') { main.innerHTML = `<h1>Home</h1><pre>${esc(JSON.stringify(a, null, 1))}</pre>`; return; }
  const r = a.result;
  const comfy = (r.comfyui || []).map(c => `<div><span class="dot" style="background:${c.up ? 'var(--ok)' : 'var(--none)'}"></span>${esc(c.name)} <span class="dim">${esc(c.url || '')} ${c.up ? esc(c.version || '') : 'not answering'}</span></div>`).join('');
  main.innerHTML = `<h1>Home</h1>
    <div><div class="stat"><div class="k">Jobs waiting</div><div class="v">${r.jobs.pending}</div></div>
    <div class="stat"><div class="k">Running</div><div class="v">${r.jobs.running}</div></div>
    <div class="stat"><div class="k">Done / failed</div><div class="v">${r.jobs.done} / ${r.jobs.failed}</div></div>
    <div class="stat"><div class="k">Disk free</div><div class="v">${r.disk_free_gb ?? '?'} GB</div></div>
    <div class="stat"><div class="k">Blender / engine</div><div class="v">${r.blender.path_exists ? 'yes' : 'no'} / ${r.gate_engine.path_exists ? 'yes' : 'no'}</div></div>
    <div class="stat"><div class="k">Card lock</div><div class="v" style="font-size:13px">${esc(r.card_lock.held === true ? 'held: ' + (r.card_lock.holder || '?') : r.card_lock.file === 'none set' ? 'none set' : 'free')}</div></div></div>
    <h2>ComfyUI</h2>${comfy || '<div class="dim">none listed</div>'}
    <h2>Waiting for a look</h2>${(r.waiting_for_a_look || []).map(id => `<a class="btn" href="#asset/${esc(id)}">${esc(id)}</a>`).join(' ') || '<div class="dim">nothing</div>'}
    <h2>Running and waiting jobs</h2>${(r.running_jobs || []).map(j => `<div>${esc(j.id)} <span class="dim">${esc(j.op)} ${esc(j.asset || '')} (${esc(j.state)})</span></div>`).join('') || '<div class="dim">none</div>'}
    <h2>Newest assets</h2><div class="grid">${(r.assets || []).map(cardHtml).join('')}</div>`;
  bindCards();
}

function cardHtml(x) {
  return `<div class="card" data-id="${esc(x.id)}"><div class="t">${esc(x.name || x.id)}</div>
    <div class="s">${esc(x.kind)} · ${esc(x.tier)} tier · ${esc(x.stage || 'no stage')}</div>
    <div style="margin-top:8px">${gateBadge(x.gate)}${x.test_only ? '<span class="badge b-test">test only</span>' : ''}</div></div>`;
}
function bindCards() { main.querySelectorAll('.card').forEach(c => c.onclick = () => (location.hash = 'asset/' + c.dataset.id)); }

// ------------------------------------------------------------------ Assets
async function assets() {
  main.innerHTML = '<h1>Assets</h1><div class="dim">Loading…</div>';
  const a = await get('/api/assets');
  const list = (a.result || {}).assets || [];
  main.innerHTML = `<h1>Assets</h1>
    <div class="row"><input id="newfile" placeholder="a model's full path (.glb .gltf .fbx .obj .blend)" style="flex:1;min-width:360px;padding:7px;background:#0e1013;color:var(--ink);border:1px solid var(--line);border-radius:7px">
    <input id="newh" placeholder="real height, m" style="width:120px;padding:7px;background:#0e1013;color:var(--ink);border:1px solid var(--line);border-radius:7px">
    <button class="primary" id="take">Take in</button></div>
    <div class="grid">${list.map(cardHtml).join('') || '<div class="dim">No assets yet.</div>'}</div>`;
  bindCards();
  document.getElementById('take').onclick = async () => {
    const file = document.getElementById('newfile').value.trim(), h = parseFloat(document.getElementById('newh').value);
    if (!file) return toast('Give the model\'s path first.');
    const ans = await call('asset.new', { file, ...(h > 0 ? { size: { height: h } } : {}) });
    if (ans.status === 'done') { location.hash = 'asset/' + ans.result.asset; } else toast(ans.message || JSON.stringify(ans));
  };
}

// ------------------------------------------------------------------ one asset
let viewer = null;
function makeViewer(el) {
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(window.devicePixelRatio);
  renderer.setSize(el.clientWidth, el.clientHeight);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  el.appendChild(renderer.domElement);
  const scene = new THREE.Scene(); scene.background = new THREE.Color(0x0e1013);
  const cam = new THREE.PerspectiveCamera(35, el.clientWidth / el.clientHeight, 0.01, 1000);
  const ctl = new OrbitControls(cam, renderer.domElement);
  scene.add(new THREE.HemisphereLight(0xffffff, 0x404048, 1.2));
  const key = new THREE.DirectionalLight(0xffffff, 2.0); key.position.set(2, 4, 3); scene.add(key);
  const grid = new THREE.GridHelper(10, 50, 0x3a3f4a, 0x24272e); scene.add(grid);
  const v = { renderer, scene, cam, ctl, el, model: null, mode: 'textured', originals: new Map() };
  const loop = () => { if (!document.body.contains(el)) { renderer.dispose(); return; }
    ctl.update(); renderer.render(scene, cam); requestAnimationFrame(loop); };
  loop();
  return v;
}
function setMode(v, mode) {
  v.mode = mode;
  if (!v.model) return;
  v.model.traverse(o => {
    if (!o.isMesh) return;
    if (!v.originals.has(o)) v.originals.set(o, o.material);
    if (mode === 'textured') o.material = v.originals.get(o);
    else if (mode === 'clay') o.material = new THREE.MeshStandardMaterial({ color: 0xb8b8b3, roughness: 0.85 });
    else if (mode === 'wire') o.material = new THREE.MeshBasicMaterial({ color: 0xff9b3d, wireframe: true });
    else if (mode === 'normals') o.material = new THREE.MeshNormalMaterial();
  });
}
function loadModel(v, url) {
  new GLTFLoader().load(url, g => {
    if (v.model) v.scene.remove(v.model);
    v.model = g.scene; v.originals.clear(); v.scene.add(v.model);
    const box = new THREE.Box3().setFromObject(v.model), c = box.getCenter(new THREE.Vector3()), s = box.getSize(new THREE.Vector3());
    const r = Math.max(s.length() / 2, 0.05);
    v.cam.position.set(c.x + r * 1.4, c.y + r * 0.6, c.z + r * 2.2); v.ctl.target.copy(c); v.cam.near = r / 100; v.cam.far = r * 100;
    v.cam.updateProjectionMatrix(); setMode(v, v.mode);
  }, undefined, e => toast('The 3D view could not load the model: ' + e));
}

async function asset(id) {
  main.innerHTML = `<h1>${esc(id)}</h1><div class="dim">Loading…</div>`;
  const a = await get('/api/asset?id=' + encodeURIComponent(id));
  if (a.status !== 'done') { main.innerHTML = `<h1>${esc(id)}</h1><pre>${esc(a.message || JSON.stringify(a))}</pre>`; return; }
  const r = a.result;
  const stages = r.stages.map(s => `<tr><td>${esc(s.stage)}${s.rolled_back ? ' <span class="dim">(rolled back)</span>' : ''}</td>
    <td>${esc(s.who || '')}</td><td class="dim">${esc(s.finished || '')}</td><td class="dim">${esc((s.tools || []).join(', '))}</td></tr>`).join('');
  main.innerHTML = `<h1>${esc(r.name || r.id)} <span class="dim" style="font-size:14px">${esc(r.id)}</span></h1>
    <div class="row">${gateBadge((r.gate || {}).state)}<span class="badge b-none">${esc(r.kind)}</span><span class="badge b-none">${esc(r.tier)} tier</span>
      ${r.test_only ? '<span class="badge b-test">test only</span>' : ''}<span class="dim">current: ${esc(r.current || '-')} · Y up, front +Z, metres</span></div>
    <div class="split">
      <div><div id="view3d"><div class="bar">${['textured', 'clay', 'wire', 'normals'].map(m => `<button data-m="${m}">${m}</button>`).join('')}</div></div>
        <h2>Looks (Blender)</h2>
        <div class="row">${['front', 'left', 'back', 'three_quarter', 'top'].map(v => `<button data-v="${v}">${v}</button>`).join('')}
          <select id="shade" style="padding:6px;background:#2a2e37;color:var(--ink);border:1px solid #3a3f4a;border-radius:7px">
          ${['clay', 'wire', 'textured', 'normals', 'uv'].map(s => `<option>${s}</option>`).join('')}</select></div>
        <div class="looks" id="looks"></div></div>
      <div>
        <h2>Do</h2><div class="row">
          <button data-op="mesh.tidy">Tidy</button><button data-op="mesh.measure">Measure</button>
          <button data-op="mark.views">Views for marking</button><button data-op="mark.lift">Lift marks</button>
          <button data-op="gate.run">Gate</button><button data-op="asset.rollback">Roll back one stage</button></div>
        <h2>Stages</h2><table><tr><th>stage</th><th>who</th><th>finished</th><th>tools</th></tr>${stages}</table>
        <h2>Marks</h2><div>${(r.marks || []).map(esc).join(', ') || '<span class="dim">none</span>'}</div>
        <h2>Answer</h2><div id="answer" class="lines dim">Nothing asked yet.</div>
        <h2>Gate</h2><div id="gate" class="dim">${esc(JSON.stringify(r.gate || {}))}</div>
        <h2>Licences</h2><div class="dim">${Object.entries(r.licences || {}).map(([k, v]) => `<div>${esc(k)}: ${esc(v)}</div>`).join('')}</div>
      </div></div>`;
  viewer = makeViewer(document.getElementById('view3d'));
  if (r.model) loadModel(viewer, fileUrl(r.model));
  main.querySelectorAll('[data-m]').forEach(b => b.onclick = () => { setMode(viewer, b.dataset.m);
    main.querySelectorAll('[data-m]').forEach(x => x.classList.toggle('on', x === b)); });
  main.querySelectorAll('[data-v]').forEach(b => b.onclick = async () => {
    const sh = document.getElementById('shade').value;
    toast(`Asking Blender for ${b.dataset.v} in ${sh}…`, 20000);
    const ans = await get(`/api/look?asset=${encodeURIComponent(id)}&view=${b.dataset.v}&shading=${sh}`);
    if (ans.status !== 'done') return toast(ans.message || 'no picture');
    toast('Done.', 800);
    document.getElementById('looks').insertAdjacentHTML('afterbegin',
      `<figure><img src="${fileUrl(ans.result.picture)}"><figcaption>${esc(ans.result.view)} · ${esc(ans.result.shading)} · ${esc(ans.result.stage)}</figcaption></figure>`);
  });
  main.querySelectorAll('[data-op]').forEach(b => b.onclick = async () => {
    const op = b.dataset.op;
    const ans = await call(op, { asset: id });
    const box = document.getElementById('answer');
    if (ans.status === 'running') { box.textContent = `${op}: running as job ${ans.job}…`; return watchJob(ans.job, id); }
    showAnswer(op, ans);
    if (op === 'asset.rollback' && ans.status === 'done') asset(id);
  });
}
function showAnswer(op, ans) {
  const box = document.getElementById('answer'); if (!box) return;
  const res = ans.answer ? ans.answer : ans;
  if (res.status !== 'done') { box.innerHTML = `<div class="bad">${esc(op)}: ${esc(res.message || res.status)}</div>`; return; }
  const lines = res.result.lines || [];
  box.innerHTML = `<div class="ok">${esc(op)}: done</div>` + (lines.length ? lines.map(l => `<div>${esc(l)}</div>`).join('')
    : `<pre>${esc(JSON.stringify(res.result, null, 1)).slice(0, 4000)}</pre>`);
  const stills = res.result.stills || (res.result.views || []).map(v => v.picture);
  if (stills && stills.length) document.getElementById('looks').insertAdjacentHTML('afterbegin',
    stills.map(s => `<figure><img src="${fileUrl(s)}"><figcaption>${esc(s.split('/').pop())}</figcaption></figure>`).join(''));
}
async function watchJob(jid, id) {
  for (let i = 0; i < 400; i++) {
    await new Promise(r => setTimeout(r, 2000));
    const j = await get('/api/job?id=' + encodeURIComponent(jid));
    const st = (j.result || {}).state;
    if (st === 'done' || st === 'failed') { showAnswer(j.result.op, j.result); if (location.hash === '#asset/' + id) setTimeout(() => {}, 0); return; }
  }
}

// ------------------------------------------------------------------ Runs
async function runs() {
  main.innerHTML = '<h1>Runs</h1><div class="dim">Loading…</div>';
  const a = await get('/api/runs');
  main.innerHTML = `<h1>Runs</h1><table><tr><th>run</th><th>what</th><th>who</th><th>result</th><th>seconds</th></tr>
    ${a.runs.map(r => `<tr><td><a href="#run/${esc(r.id)}" style="color:var(--ink)">${esc(r.id)}</a></td><td>${esc(r.name || '')}</td>
      <td class="dim">${esc(r.who || '')}</td><td class="${r.ok === false ? 'bad' : r.ok ? 'ok' : 'dim'}">${esc(r.status || (r.ok === false ? 'failed' : r.ok ? 'ok' : '?'))}</td>
      <td class="dim">${esc(r.seconds ?? '')}</td></tr>`).join('')}</table>`;
}
async function run(id) {
  const r = await get('/api/run?id=' + encodeURIComponent(id));
  main.innerHTML = `<h1>${esc(id)}</h1><h2>Command</h2><pre>${esc(JSON.stringify(r.command || {}, null, 1))}</pre>
    <h2>Result</h2><pre>${esc(JSON.stringify(r.result || {}, null, 1))}</pre><h2>Output (the end)</h2><pre>${esc(r.output_tail || '')}</pre>`;
}

// ------------------------------------------------------------------ routing
function route() {
  const h = location.hash.slice(1) || 'home';
  const [sec, arg] = [h.split('/')[0], decodeURIComponent(h.split('/').slice(1).join('/'))];
  document.querySelectorAll('#side a').forEach(a => a.classList.toggle('on', a.dataset.s === (sec === 'asset' ? 'assets' : sec === 'run' ? 'runs' : sec)));
  if (sec === 'assets') assets(); else if (sec === 'asset') asset(arg); else if (sec === 'runs') runs();
  else if (sec === 'run') run(arg); else home();
}
window.addEventListener('hashchange', route);
route();
