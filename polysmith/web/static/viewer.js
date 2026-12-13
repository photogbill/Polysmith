// The window's 3D view (three.js, MIT, kept in static/vendor/three): orbit; textured, clay, wire, normals and
// "how made" shading; a slider for every shape; a bone list that shows each bone's weights; a level-of-detail switch;
// collision drawn over the model; the model's own motions played. It only shows what the file holds.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { esc, $, $$, fileUrl } from './core.js';

const ORIGIN_HEX = { 'generated': 0x8b5cf6, 'template': 0x22d3ee, 'library': 0xa3e635, 'baked': 0xf59e0b,
  'made by rule': 0x38bdf8, 'hand-edited': 0xf472b6, 'script': 0xef4444, 'brought in': 0x9ca3af };

export function viewerHtml(id = 'v3d') {
  return `<div class="v3d" id="${id}"><div class="loading">Loading the model…</div>
    <div class="bar">
      <div class="seg" data-g="mode">${['textured', 'clay', 'wire', 'normals', 'made'].map(m =>
        `<button data-mode="${m}" ${m === 'textured' ? 'class="on"' : ''}>${m === 'made' ? 'how made' : m}</button>`).join('')}</div>
      <div class="seg" data-g="lod" style="display:none"></div>
      <button class="sm" data-t="collision" style="display:none">collision</button>
      <span style="margin-left:auto"></span>
      <button class="sm" data-t="side" style="display:none">shapes · bones · motions</button>
      <button class="sm" data-t="frame" title="frame the model">frame</button>
    </div>
    <div class="legendbox"></div><div class="side"></div><div class="info"></div></div>`;
}

export class Viewer {
  constructor(el) {
    this.el = el;
    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.05;
    el.prepend(this.renderer.domElement);
    this.scene = new THREE.Scene();
    this.cam = new THREE.PerspectiveCamera(32, 1, 0.01, 1000);
    this.ctl = new OrbitControls(this.cam, this.renderer.domElement);
    this.ctl.enableDamping = true;
    this.scene.add(new THREE.HemisphereLight(0xeef2ff, 0x30281f, 1.15));
    const key = new THREE.DirectionalLight(0xfff1e0, 2.4); key.position.set(2.5, 4, 3); this.scene.add(key);
    const rim = new THREE.DirectionalLight(0x9fc4ff, 1.1); rim.position.set(-3, 2.5, -3); this.scene.add(rim);
    this.grid = new THREE.GridHelper(10, 40, 0x3a3f4a, 0x1f232b); this.grid.material.transparent = true; this.grid.material.opacity = 0.55;
    this.scene.add(this.grid);
    this.mode = 'textured'; this.model = null; this.originals = new Map(); this.parts = []; this.extraLods = [];
    this.mixer = null; this.clock = new THREE.Clock(); this.collision = null;
    this.ro = new ResizeObserver(() => this.resize()); this.ro.observe(el);
    this.resize();
    const loop = () => {
      if (!document.body.contains(el)) { this.dispose(); return; }
      const dt = this.clock.getDelta();
      if (this.mixer) this.mixer.update(dt);
      this.ctl.update(); this.renderer.render(this.scene, this.cam); this.raf = requestAnimationFrame(loop);
    };
    loop();
    this.bindBar();
  }
  dispose() { cancelAnimationFrame(this.raf); this.ro.disconnect(); this.renderer.dispose(); }
  resize() {
    const w = this.el.clientWidth, h = this.el.clientHeight;
    if (!w || !h) return;
    this.renderer.setSize(w, h, false); this.cam.aspect = w / h; this.cam.updateProjectionMatrix();
  }
  bindBar() {
    $$('[data-mode]', this.el).forEach(b => b.onclick = () => {
      $$('[data-mode]', this.el).forEach(x => x.classList.toggle('on', x === b)); this.setMode(b.dataset.mode);
    });
    $('[data-t="frame"]', this.el).onclick = () => this.frame();
    $('[data-t="side"]', this.el).onclick = e => { $('.side', this.el).classList.toggle('show'); e.target.classList.toggle('on'); };
    $('[data-t="collision"]', this.el).onclick = e => {
      if (this.collision) { this.collision.visible = !this.collision.visible; e.target.classList.toggle('on', this.collision.visible); }
    };
  }
  /** parts: asset.made's parts ([{mesh, shape, surface}]); legend: asset.made's legend */
  setMade(made) {
    this.parts = (made && made.parts) || []; this.legend = (made && made.legend) || {};
    this.main = made && made.main;
    if (this.mode === 'made') this.setMode('made');
  }
  load(url, { lods = [], collision = null } = {}) {
    $('.loading', this.el).style.display = 'grid';
    return new Promise(res => new GLTFLoader().load(url, g => {
      if (this.model) this.scene.remove(this.model);
      this.model = g.scene; this.originals.clear(); this.scene.add(this.model);
      this.gltf = g;
      $('.loading', this.el).style.display = 'none';
      this.frame(); this.setMode(this.mode); this.buildSide(g); this.buildLods(lods);
      if (collision) this.loadCollision(collision);
      let tris = 0; this.model.traverse(o => { if (o.isMesh && o.visible) tris += (o.geometry.index ? o.geometry.index.count : o.geometry.attributes.position.count) / 3; });
      const s = new THREE.Box3().setFromObject(this.model).getSize(new THREE.Vector3());
      $('.info', this.el).textContent = `${s.x.toFixed(3)} × ${s.y.toFixed(3)} × ${s.z.toFixed(3)} m · ${Math.round(tris).toLocaleString()} triangles · Y up, front +Z`;
      res(g);
    }, undefined, err => { $('.loading', this.el).textContent = 'The model could not be shown: ' + err; res(null); }));
  }
  frame() {
    if (!this.model) return;
    const box = new THREE.Box3().setFromObject(this.model), c = box.getCenter(new THREE.Vector3()), s = box.getSize(new THREE.Vector3());
    const r = Math.max(s.length() / 2, 0.05);
    this.cam.position.set(c.x + r * 1.25, c.y + r * 0.45, c.z + r * 2.3); this.ctl.target.copy(c);
    this.cam.near = r / 200; this.cam.far = r * 200; this.cam.updateProjectionMatrix();
    this.grid.scale.setScalar(Math.max(r / 2.5, 0.1)); this.grid.position.y = box.min.y;
  }
  originOf(o) {
    let n = o; const names = [];
    while (n) { if (n.name) names.push(n.name); n = n.parent; }
    for (const nm of names) {
      const p = this.parts.find(p => p.mesh === nm || p.mesh.replace(/[^A-Za-z0-9_]/g, '') === nm);
      if (p) return p.shape;
    }
    return this.main || 'brought in';
  }
  setMode(mode) {
    this.mode = mode;
    $('.legendbox', this.el).classList.toggle('show', mode === 'made');
    if (!this.model) return;
    const used = new Set();
    const each = f => [this.model, this.lodModel].forEach(m => m && m.traverse(f));
    each(o => {
      if (!o.isMesh) return;
      if (!this.originals.has(o)) this.originals.set(o, o.material);
      if (mode === 'textured') o.material = this.originals.get(o);
      else if (mode === 'clay') o.material = new THREE.MeshStandardMaterial({ color: 0xc9c4ba, roughness: 0.82 });
      else if (mode === 'wire') o.material = new THREE.MeshBasicMaterial({ color: 0xff8a3d, wireframe: true });
      else if (mode === 'normals') o.material = new THREE.MeshNormalMaterial();
      else if (mode === 'made') {
        const org = this.originOf(o); used.add(org);
        o.material = new THREE.MeshStandardMaterial({ color: ORIGIN_HEX[org] ?? 0x9ca3af, roughness: 0.6, metalness: 0.05 });
      } else if (mode === 'weights' && o.userData.weightColors) {
        o.material = new THREE.MeshBasicMaterial({ vertexColors: true });
      }
    });
    if (mode === 'made') {
      $('.legendbox', this.el).innerHTML = Object.entries(this.legend || {}).filter(([k]) => used.has(k))
        .map(([k, v]) => `<div title="${esc(v.means)}"><i style="background:${esc(v.colour)}"></i>${esc(k)}</div>`).join('')
        + `<div class="faint" style="margin-top:4px">by mesh, from the asset's history</div>`;
    }
  }
  buildSide(g) {
    const side = $('.side', this.el);
    const morphs = []; const bones = []; this.skinned = [];
    this.model.traverse(o => {
      if (o.morphTargetDictionary) for (const [nm, i] of Object.entries(o.morphTargetDictionary)) morphs.push({ o, nm, i });
      if (o.isSkinnedMesh) { this.skinned.push(o); o.skeleton.bones.forEach((b, i) => bones.push(b.name)); }
    });
    const names = [...new Set(morphs.map(m => m.nm))];
    const boneNames = [...new Set(bones)];
    const clips = g.animations || [];
    let html = '';
    if (clips.length) html += `<h4>Motions (${clips.length})</h4>${clips.map((c, i) => `<div class="bone" data-clip="${i}">${esc(c.name || 'clip ' + (i + 1))}</div>`).join('')}<div class="bone" data-clip="-1">stop</div>`;
    if (names.length) html += `<h4>Shapes (${names.length})</h4>${names.map(n => `<div class="sl"><span title="${esc(n)}">${esc(n)}</span><input type="range" min="0" max="1" step="0.01" value="0" data-shape="${esc(n)}"></div>`).join('')}`;
    if (boneNames.length) html += `<h4>Bones (${boneNames.length}) · click for weights</h4>${boneNames.map(n => `<div class="bone" data-bone="${esc(n)}">${esc(n)}</div>`).join('')}`;
    side.innerHTML = html;
    $('[data-t="side"]', this.el).style.display = html ? '' : 'none';
    $$('[data-shape]', side).forEach(r => r.oninput = () => {
      morphs.filter(m => m.nm === r.dataset.shape).forEach(m => { m.o.morphTargetInfluences[m.i] = +r.value; });
    });
    $$('[data-bone]', side).forEach(b => b.onclick = () => {
      $$('[data-bone]', side).forEach(x => x.classList.toggle('on', x === b));
      this.showWeights(b.dataset.bone);
    });
    $$('[data-clip]', side).forEach(b => b.onclick = () => {
      const i = +b.dataset.clip;
      if (this.mixer) this.mixer.stopAllAction();
      if (i < 0) return;
      this.mixer = this.mixer || new THREE.AnimationMixer(this.model);
      this.mixer.clipAction(clips[i]).reset().play();
    });
  }
  showWeights(boneName) {
    for (const o of this.skinned) {
      const bi = o.skeleton.bones.findIndex(b => b.name === boneName);
      const g = o.geometry, si = g.attributes.skinIndex, sw = g.attributes.skinWeight;
      if (!si || !sw) continue;
      const col = new Float32Array(si.count * 3);
      for (let v = 0; v < si.count; v++) {
        let w = 0;
        for (let k = 0; k < 4; k++) if (si.getComponent(v, k) === bi) w += sw.getComponent(v, k);
        // dark blue at none, through orange, to white at all
        col[v * 3] = Math.min(1, 0.08 + w * 1.6); col[v * 3 + 1] = 0.1 + Math.max(0, w - 0.35) * 1.3; col[v * 3 + 2] = 0.25 * (1 - w) + Math.max(0, w - 0.7) * 2.4;
      }
      g.setAttribute('color', new THREE.BufferAttribute(col, 3));
      o.userData.weightColors = true;
    }
    this.mode = 'weights'; $$('[data-mode]', this.el).forEach(x => x.classList.remove('on'));
    this.setMode('weights');
  }
  buildLods(extra) {
    const seg = $('[data-g="lod"]', this.el);
    const named = {}; this.model.traverse(o => { const m = /_LOD(\d+)$/i.exec(o.name); if (m) named[+m[1]] = o; });
    this.namedLods = named; this.extraLods = extra || [];
    const levels = Object.keys(named).length ? [0, ...Object.keys(named).map(Number).filter(n => n > 0)] :
      extra.length ? [0, ...extra.map((_, i) => i + 1)] : [];
    if (levels.length < 2) { seg.style.display = 'none'; return; }
    seg.style.display = ''; seg.innerHTML = levels.map(l => `<button data-lod="${l}" ${l === 0 ? 'class="on"' : ''}>LOD${l}</button>`).join('');
    if (Object.keys(named).length) Object.values(named).forEach(o => { o.visible = false; });
    $$('[data-lod]', seg).forEach(b => b.onclick = () => {
      $$('[data-lod]', seg).forEach(x => x.classList.toggle('on', x === b)); this.showLod(+b.dataset.lod);
    });
  }
  showLod(l) {
    if (Object.keys(this.namedLods).length) {
      this.model.traverse(o => { if (o.isMesh) { const m = /_LOD(\d+)$/i.exec(o.name) || /_LOD(\d+)$/i.exec(o.parent?.name || ''); o.visible = l === 0 ? !m : !!m && +m[1] === l; } });
      return;
    }
    if (l === 0) { this.model.visible = true; if (this.lodModel) this.lodModel.visible = false; return; }
    new GLTFLoader().load(fileUrl(this.extraLods[l - 1]), g => {
      if (this.lodModel) this.scene.remove(this.lodModel);
      this.lodModel = g.scene; this.scene.add(this.lodModel); this.model.visible = false; this.setMode(this.mode);
    });
  }
  loadCollision(rel) {
    new GLTFLoader().load(fileUrl(rel), g => {
      this.collision = g.scene; this.collision.visible = false;
      this.collision.traverse(o => { if (o.isMesh) o.material = new THREE.MeshBasicMaterial({ color: 0xff8a3d, transparent: true, opacity: 0.28, depthWrite: false }); });
      this.scene.add(this.collision);
      $('[data-t="collision"]', this.el).style.display = '';
    });
  }
}
