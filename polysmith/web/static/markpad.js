// Marks drawn by hand over one view: a line, a region, a point or a box, in that picture's own pixels (the same
// [x, y] from its top-left corner that mark.add and hair.mark take). Existing marks are drawn and can be moved: drag a
// corner to move it, drag inside a region or along a line with Shift held to move the whole mark.
import { $ } from './core.js';

export class MarkPad {
  /** opts: {src, size (the picture's pixels, 768), marks: [{name, kind, points, colour, width}], onChange(marks)} */
  constructor(el, opts) {
    this.el = el; this.size = opts.size || 768; this.marks = (opts.marks || []).map(m => ({ ...m, points: m.points.map(p => [...p]) }));
    this.onChange = opts.onChange || (() => {});
    this.tool = null; this.draft = null; this.drag = null; this.hover = null;
    el.classList.add('markpad');
    el.innerHTML = `<img alt="" draggable="false"><canvas></canvas><div class="tag"></div>`;
    this.img = $('img', el); this.cv = $('canvas', el); this.tag = $('.tag', el);
    this.img.onload = () => this.draw();
    this.img.src = opts.src;
    this.ro = new ResizeObserver(() => this.draw()); this.ro.observe(el);
    this.cv.addEventListener('pointerdown', e => this.down(e));
    this.cv.addEventListener('pointermove', e => this.move(e));
    this.cv.addEventListener('pointerup', e => this.up(e));
    this.cv.addEventListener('dblclick', e => { e.preventDefault(); this.finish(); });
    this.keys = e => {
      if (!document.body.contains(el)) { document.removeEventListener('keydown', this.keys); return; }
      if (e.key === 'Enter') this.finish();
      if (e.key === 'Escape') { this.draft = null; this.draw(); }
      if (e.key === 'Backspace' && this.draft && document.activeElement === document.body) { this.draft.points.pop(); this.draw(); e.preventDefault(); }
    };
    document.addEventListener('keydown', this.keys);
  }
  /** what the next drawing makes: {name, kind: line | region | point | box, colour, width} */
  setTool(t) { this.tool = t; this.draft = null; this.tag.textContent = t ? `drawing ${t.name} (${t.kind}) — ${HELP[t.kind]}` : ''; this.draw(); }
  scale() { return this.cv.clientWidth / this.size; }
  at(e) {
    const r = this.cv.getBoundingClientRect(), k = this.size / r.width;
    return [Math.round(Math.max(0, Math.min(this.size, (e.clientX - r.left) * k))), Math.round(Math.max(0, Math.min(this.size, (e.clientY - r.top) * k)))];
  }
  nearVertex(p) {
    const tol = 10 / this.scale();
    for (const m of this.marks) for (let i = 0; i < m.points.length; i++) {
      const q = m.points[i]; if (Math.hypot(q[0] - p[0], q[1] - p[1]) < tol) return { m, i };
    }
    return null;
  }
  inside(p) {
    for (const m of [...this.marks].reverse()) {
      if (m.kind === 'region' && pip(p, m.points)) return m;
      if (m.kind === 'box') { const [a, b] = m.points; if (p[0] >= Math.min(a[0], b[0]) && p[0] <= Math.max(a[0], b[0]) && p[1] >= Math.min(a[1], b[1]) && p[1] <= Math.max(a[1], b[1])) return m; }
      if (m.kind === 'line') for (let i = 1; i < m.points.length; i++) if (segDist(p, m.points[i - 1], m.points[i]) < 8 / this.scale()) return m;
    }
    return null;
  }
  down(e) {
    const p = this.at(e);
    this.cv.setPointerCapture(e.pointerId);
    const v = this.nearVertex(p);
    if (v && !this.draft) { this.drag = { ...v, kind: 'vertex' }; return; }
    if (e.shiftKey && !this.draft) { const m = this.inside(p); if (m) { this.drag = { m, kind: 'whole', from: p }; return; } }
    if (!this.tool) return;
    const t = this.tool;
    if (t.kind === 'point') { this.commit({ ...t, points: [p] }); return; }
    if (t.kind === 'box') { this.draft = { ...t, points: [p, p] }; this.drag = { kind: 'box' }; return; }
    if (!this.draft) this.draft = { ...t, points: [] };
    if (t.kind === 'region' && this.draft.points.length >= 3) {
      const f = this.draft.points[0];
      if (Math.hypot(f[0] - p[0], f[1] - p[1]) < 12 / this.scale()) { this.finish(); return; }
    }
    this.draft.points.push(p); this.draw();
  }
  move(e) {
    const p = this.at(e);
    this.hover = p;
    if (this.drag) {
      if (this.drag.kind === 'vertex') this.drag.m.points[this.drag.i] = p;
      else if (this.drag.kind === 'whole') {
        const dx = p[0] - this.drag.from[0], dy = p[1] - this.drag.from[1];
        this.drag.m.points = this.drag.m.points.map(q => [q[0] + dx, q[1] + dy]); this.drag.from = p;
      } else if (this.drag.kind === 'box' && this.draft) this.draft.points[1] = p;
      this.drag.moved = true;
    }
    this.cv.style.cursor = this.nearVertex(p) ? 'grab' : 'crosshair';
    this.draw();
  }
  up() {
    if (!this.drag) return;
    const d = this.drag; this.drag = null;
    if (d.kind === 'box') { this.finish(); return; }
    if (d.moved) { d.m.edited = true; this.onChange(this.marks); }
  }
  finish() {
    if (!this.draft) return;
    const need = { line: 2, region: 3, box: 2, point: 1 }[this.draft.kind];
    if (this.draft.points.length >= need) this.commit(this.draft);
    this.draft = null; this.draw();
  }
  commit(m) {
    const same = this.marks.findIndex(x => x.name === m.name);
    const mark = { ...m, edited: true, points: m.points.map(p => [...p]) };
    if (same >= 0) this.marks[same] = mark; else this.marks.push(mark);
    this.draft = null; this.draw(); this.onChange(this.marks);
  }
  remove(name) { this.marks = this.marks.filter(m => m.name !== name); this.draw(); this.onChange(this.marks); }
  draw() {
    const cv = this.cv, w = cv.clientWidth, h = cv.clientHeight;
    if (!w) return;
    const dpr = window.devicePixelRatio || 1;
    cv.width = w * dpr; cv.height = h * dpr;
    const c = cv.getContext('2d'); c.setTransform(dpr, 0, 0, dpr, 0, 0); c.clearRect(0, 0, w, h);
    const k = w / this.size;
    const all = [...this.marks, ...(this.draft ? [{ ...this.draft, draft: true }] : [])];
    for (const m of all) {
      const col = m.colour || '#ff8a3d', pts = m.points.map(([x, y]) => [x * k, y * k]);
      c.lineJoin = 'round'; c.lineCap = 'round';
      c.strokeStyle = col; c.fillStyle = col;
      if (m.kind === 'region' || m.kind === 'box') {
        let poly = pts;
        if (m.kind === 'box' && pts.length === 2) { const [a, b] = pts; poly = [a, [b[0], a[1]], b, [a[0], b[1]]]; }
        c.beginPath(); poly.forEach((p, i) => i ? c.lineTo(...p) : c.moveTo(...p));
        if (!m.draft || m.kind === 'box') c.closePath();
        c.globalAlpha = 0.22; if (poly.length > 2) c.fill(); c.globalAlpha = 1; c.lineWidth = 2; c.stroke();
      } else if (m.kind === 'line') {
        c.lineWidth = Math.max(2, (m.width || 8) * k); c.globalAlpha = 0.5;
        c.beginPath(); pts.forEach((p, i) => i ? c.lineTo(...p) : c.moveTo(...p)); c.stroke();
        c.globalAlpha = 1; c.lineWidth = 2; c.stroke();
      }
      if (m.draft && this.hover && m.kind !== 'box' && pts.length) {
        c.setLineDash([5, 5]); c.lineWidth = 1.5; c.beginPath(); c.moveTo(...pts[pts.length - 1]);
        c.lineTo(this.hover[0] * k, this.hover[1] * k); c.stroke(); c.setLineDash([]);
      }
      for (const p of pts) { c.beginPath(); c.arc(p[0], p[1], m.kind === 'point' ? 6 : 4, 0, 7); c.fillStyle = '#fff'; c.fill(); c.lineWidth = 2; c.strokeStyle = col; c.stroke(); }
      if (pts.length && !m.draft) {
        c.font = '600 12px "Segoe UI", system-ui'; const t = m.name + (m.edited ? ' •' : '');
        const tw = c.measureText(t).width; const [x, y] = pts[0];
        c.fillStyle = '#000b'; c.fillRect(x + 8, y - 18, tw + 10, 18); c.fillStyle = col; c.fillText(t, x + 13, y - 5);
      }
    }
  }
}
const HELP = { line: 'click along it, double-click or Enter to end', region: 'click round it, click the first corner or double-click to close',
  point: 'click once', box: 'drag from corner to corner' };
function pip(p, poly) {
  let ins = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j];
    if (((yi > p[1]) !== (yj > p[1])) && (p[0] < (xj - xi) * (p[1] - yi) / (yj - yi) + xi)) ins = !ins;
  }
  return ins;
}
function segDist(p, a, b) {
  const dx = b[0] - a[0], dy = b[1] - a[1], l = dx * dx + dy * dy || 1;
  const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l));
  return Math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy);
}
