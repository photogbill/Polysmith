"""mesh.mend (Phase 5, O4): crumbs off, near pieces closed onto the body, which way is up proposed; a real loose part is
never touched. Copied from RPG_Forge (forge/threed/mend.py and checks.fix_loose), where it is proven on the held list of
hundreds of image-to-3D models; only where its settings come from has changed (Polysmith's checks.settings).

  floor        a piece wholly under the floor (a slab of ground the image-to-3D step left) is taken off; a piece a little
               through the floor is stood on it (checks.fix_loose)
  crumb        a piece in the air under `mend_crumb_share` of the surface is taken off, while all crumbs together stay
               under `mend_crumbs_max_share` (more: nothing is taken off unasked)
  near         a piece within `mend_near_gap` of the body (share of the model's size), under `mend_near_max_share` of the
               surface, is moved onto the body, a little into it so it is joined
  a real part  anything else: never touched, and said with its numbers

Which way is up (`choose_up`): every candidate turn is scored by rule (centre of mass over its support, the widest flat
support, level by its own walls; the picture it was made from, when there is one, as the first say). It is proposed,
never applied: mesh.tidy's turn applies it.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from . import checks, raster
from .meshio import Glb, quat_between, quat_matrix

DEFAULTS = {
    "mend_crumb_share": 0.01,
    "mend_crumbs_max_share": 0.03,
    "mend_near_gap": 0.04,
    "mend_near_max_share": 0.25,
    "mend_near_drop_share": 0.02,
}


def settings(over: dict | None = None) -> dict:
    s = dict(checks.settings())
    s.update(DEFAULTS)
    s.update(over or {})
    return s


# ------------------------------------------------------------------------------------------------ the floor (checks.fix_loose)
def fix_loose(src: Path, dst: Path, s: dict, hangs: bool = False) -> dict:
    g = Glb.load(src)
    m = g.mesh()
    if not len(m["F"]):
        return {"ok": True, "changed": False, "left": 0}
    rows, _ = checks._loose_rows(m, s, hangs)
    can, share = checks._can_fix(rows, s)
    if not can:
        return {"ok": not rows, "changed": False, "left": len(rows), "share": round(share, 4)}
    plain = lambda r: {k: v for k, v in r.items() if k != "sel"}   # noqa: E731
    lifted = [r for r in rows if r.get("fix") == "lift"]
    for r in lifted:
        g.move_faces(r["sel"], (0.0, float(r["lift"]), 0.0))
    off = [r for r in rows if r.get("fix") == "off"]
    if off:
        drop = np.zeros(len(m["F"]), dtype=bool)
        for r in off:
            drop |= r["sel"]
        g.drop_faces(drop)
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    g.save(dst)
    after = checks.check_loose(Glb.load(dst).mesh(), s, hangs)
    return {"ok": after["ok"], "changed": True, "share": round(share, 4), "left": len(after["loose"]),
            "removed": [plain(r) for r in off], "lifted": [plain(r) for r in lifted]}


def loose_words(fr: dict) -> list[str]:
    out = []
    off, up = fr.get("removed") or [], fr.get("lifted") or []
    if off:
        n = len(off)
        out.append(f"Under the floor: {n} piece{'s' if n > 1 else ''} taken off ({sum(r['surface'] for r in off) * 100:.1f}% of "
                   f"the surface, {sum(r['faces'] for r in off):,} triangles): ground the image-to-3D step left there.")
    if up:
        n = len(up)
        out.append(f"Through the floor: {n} piece{'s' if n > 1 else ''} stood on the floor (sunk "
                   f"{max(r['sunk'] for r in up) * 100:.1f}% of the model's height at most).")
    return out


# ------------------------------------------------------------------------------------------------ the pieces in the air
def _closest(pts: np.ndarray, others: np.ndarray, sample: int = 600, rest: int = 20000) -> tuple[float, np.ndarray]:
    a = pts[np.linspace(0, len(pts) - 1, min(sample, len(pts))).astype(np.int64)].astype(np.float64)
    b = others[np.linspace(0, len(others) - 1, min(rest, len(others))).astype(np.int64)].astype(np.float64)
    best, vec = np.inf, np.zeros(3)
    for i in range(0, len(a), 24):
        d = b[None, :, :] - a[i: i + 24, None, :]
        dd = np.einsum("ijk,ijk->ij", d, d)
        j = np.unravel_index(int(np.argmin(dd)), dd.shape)
        if dd[j] < best:
            best, vec = float(dd[j]), d[j]
    return float(np.sqrt(best)), vec


def plan_pieces(m: dict, s: dict, hangs: bool = False) -> dict:
    rows, _ = checks._loose_rows(m, s, hangs)
    pt = checks._parts(m, s)
    P = m["P"]
    diag = float(np.linalg.norm(P.max(0) - P.min(0))) or 1.0
    air = [r for r in rows if not r.get("fix")]
    out = []
    for r in air:
        pts = P[np.unique(m["F"][r["sel"]].ravel())]
        gap, vec = _closest(pts, pt["assembly"])
        row = {k: v for k, v in r.items() if k != "sel"}
        row["gap"] = round(gap / diag, 4)
        if r["surface"] < float(s["mend_crumb_share"]):
            row["do"], row["as"] = "drop", "crumb"
        elif gap / diag <= float(s["mend_near_gap"]) and r["surface"] <= float(s["mend_near_max_share"]):
            n = np.linalg.norm(vec)
            push = (vec / n) * pt["res"] * 2.0 if n > 0 else np.zeros(3)
            row.update(do="close", offset=[round(float(x), 6) for x in (vec + push)])
            row["as"] = "near"
        else:
            row["do"], row["as"] = "keep", "part"
        row["_sel"] = r["sel"]
        out.append(row)
    crumbs = sum(r["surface"] for r in out if r["do"] == "drop")
    too_many = crumbs >= float(s["mend_crumbs_max_share"])
    if too_many:
        for r in out:
            if r["do"] == "drop":
                r.update(do="keep", why="the crumbs together are too much of the surface to take off unasked")
    return {"pieces": out, "crumb_share": round(crumbs, 4), "too_many_crumbs": too_many, "floor_rows": len(rows) - len(air)}


def mend_glb(src: Path, dst: Path, over: dict | None = None, hangs: bool = False, passes: int = 3) -> dict:
    """Mend one model, up to `passes` times (taking crumbs off can leave a bit loose that hung on them). `src` is never
    changed; `dst` is written only when something changed."""
    src, dst = Path(src), Path(dst)
    res = _mend_once(src, dst, over, hangs)
    n = 1
    while res["changed"] and not res["ok"] and n < passes:
        tmp = dst.with_name(dst.stem + f"__pass{n + 1}" + dst.suffix)
        r2 = _mend_once(dst, tmp, over, hangs)
        if not (r2["dropped"] or r2["closed"]) or not tmp.exists():
            break
        tmp.replace(dst)
        res = {**r2, "changed": True, "dropped": res["dropped"] + r2["dropped"], "closed": res["closed"] + r2["closed"],
               "floor_words": res.get("floor_words", [])}
        n += 1
    res["passes"] = n
    res["words"] = res.get("floor_words", []) + mend_words(res)
    return res


def _mend_once(src: Path, dst: Path, over: dict | None, hangs: bool) -> dict:
    s = settings(over)
    base = src
    fr = fix_loose(src, dst, s, hangs)
    words = loose_words(fr) if fr.get("changed") else []
    if fr.get("changed"):
        base = dst
    g = Glb.load(base)
    m = g.mesh()
    if not len(m["F"]):
        return {"changed": bool(fr.get("changed")), "ok": True, "dropped": [], "closed": [], "kept": [], "left": 0,
                "floor_words": words}
    p = plan_pieces(m, s, hangs)
    plain = lambda r: {k: v for k, v in r.items() if k != "_sel"}  # noqa: E731
    closed, dropped, kept = [], [], []
    drop = np.zeros(len(m["F"]), dtype=bool)
    for r in p["pieces"]:
        if r["do"] == "close":
            try:
                g.move_faces(r["_sel"], r["offset"])
                closed.append(plain(r))
                continue
            except ValueError as ex:
                if r["surface"] < float(s["mend_near_drop_share"]):
                    r = {**r, "do": "drop", "why": f"could not be moved ({ex}); small enough to take off"}
                else:
                    kept.append({**plain(r), "do": "keep", "why": f"could not be moved: {ex}"})
                    continue
        if r["do"] == "drop":
            drop |= r["_sel"]
            dropped.append(plain(r))
        else:
            kept.append(plain(r))
    changed = bool(fr.get("changed")) or bool(closed) or bool(dropped)
    if not (closed or dropped):
        return {"changed": changed, "ok": not kept and bool(fr.get("ok", True)), "dropped": [], "closed": [], "kept": kept,
                "left": len(kept), "floor_words": words}
    if drop.any():
        g.drop_faces(drop)
    dst.parent.mkdir(parents=True, exist_ok=True)
    g.save(dst)
    after = checks.check_loose(Glb.load(dst).mesh(), s, hangs)
    return {"changed": changed, "ok": after["ok"], "dropped": dropped, "closed": closed, "kept": kept,
            "left": len(after["loose"]), "after_line": after["line"], "floor_words": words}


def mend_words(r: dict) -> list[str]:
    out = []
    d, c, k = r.get("dropped") or [], r.get("closed") or [], r.get("kept") or []
    bits = []
    if d:
        bits.append(f"{len(d)} crumb{'s' if len(d) > 1 else ''} taken off ({sum(x['surface'] for x in d) * 100:.1f}% of the surface)")
    if c:
        bits.append(f"{len(c)} piece{'s' if len(c) > 1 else ''} closed onto the body (the widest gap "
                    f"{max(x['gap'] for x in c) * 100:.1f}% of its size)")
    if bits:
        out.append("Mended: " + "; ".join(bits) + ".")
    for x in k:
        out.append(f"Not mended: a piece {x.get('where', '')}, {x.get('size', 0) * 100:.0f}% of the model's size and "
                   f"{x['surface'] * 100:.1f}% of its surface, {x.get('gap', 0) * 100:.1f}% of its size from the body: "
                   + (x.get("why") or "a real part, not a crumb (it needs a look, or mesh.split_part)") + ".")
    if not out:
        out.append("Nothing to mend: no crumbs, no near pieces, nothing under the floor.")
    return out


# ------------------------------------------------------------------------------------------------ which way is up
def _cross2(a, b) -> float:
    """The 2D cross product (numpy 2 no longer takes 2-vectors in np.cross)."""
    return float(a[0] * b[1] - a[1] * b[0])


def _hull(xy: np.ndarray) -> np.ndarray:
    pts = np.unique(np.round(xy, 9), axis=0)
    if len(pts) < 3:
        return pts
    pts = pts[np.lexsort((pts[:, 1], pts[:, 0]))]

    def half(seq):
        h = []
        for p in seq:
            while len(h) >= 2 and _cross2(h[-1] - h[-2], p - h[-2]) <= 0:
                h.pop()
            h.append(p)
        return h
    lo, hi = half(pts), half(pts[::-1])
    return np.array(lo[:-1] + hi[:-1])


def _inside(pt: np.ndarray, hull: np.ndarray, margin: float = 0.0) -> bool:
    if len(hull) < 3:
        return False
    for i in range(len(hull)):
        a, b = hull[i], hull[(i + 1) % len(hull)]
        e = b - a
        if _cross2(e, pt - a) < -margin * float(np.linalg.norm(e)):
            return False
    return True


def _area(h: np.ndarray) -> float:
    if len(h) < 3:
        return 0.0
    x, y = h[:, 0], h[:, 1]
    return 0.5 * abs(float(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1))))


def area_points(P: np.ndarray, F: np.ndarray, n: int = 6000) -> np.ndarray:
    """Points spread over the surface by area (from the forge's hold.py)."""
    tri = P[F]
    a = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    if a.sum() <= 0:
        return P
    rng = np.random.default_rng(0)
    idx = rng.choice(len(F), size=n, p=a / a.sum())
    u, v = rng.random(n), rng.random(n)
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    t = tri[idx]
    return t[:, 0] + u[:, None] * (t[:, 1] - t[:, 0]) + v[:, None] * (t[:, 2] - t[:, 0])


def score_turn(P: np.ndarray, F: np.ndarray, R: np.ndarray, eps: float = 0.02) -> dict:
    Q = P @ R.T
    y = Q[:, 1]
    h = max(float(np.ptp(y)), 1e-9)
    low = Q[y <= y.min() + eps * h][:, [0, 2]]
    hull = _hull(low)
    sup = _area(hull)
    foot = max(float(np.ptp(Q[:, 0]) * np.ptp(Q[:, 2])), 1e-12)
    tri = Q[F]
    a = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    com = ((tri.mean(1) * a[:, None]).sum(0) / max(float(a.sum()), 1e-12))[[0, 2]]
    width = max(float(np.ptp(Q[:, 0])), float(np.ptp(Q[:, 2])), 1e-9)
    own = checks.structure_tilt(Q, F)["tilt_deg"]
    return {"support": round(sup / foot, 4), "support_area": sup, "stable": _inside(com, hull, margin=0.01 * width),
            "own_deg": round(float(own), 1), "aspect": round(h / width, 4)}


def picture_mask(img, size: int = 384, thresh: float = 28.0) -> np.ndarray:
    from PIL import Image
    im = np.asarray(img.convert("RGB").resize((size, size), Image.LANCZOS), dtype=np.float32)
    border = np.concatenate([im[:4].reshape(-1, 3), im[-4:].reshape(-1, 3), im[:, :4].reshape(-1, 3), im[:, -4:].reshape(-1, 3)])
    bg = np.median(border, axis=0)
    d = np.linalg.norm(im - bg, axis=2)
    chroma = im.max(2) - im.min(2)
    drop = bg.mean() - im.mean(2)
    shadow = (chroma < 12) & (drop > 0) & (drop < 40) & (d < 45)
    return (d > thresh) & ~shadow


def _align(P: np.ndarray, target_small: np.ndarray, size: int = 128) -> tuple[float, float, float]:
    target = raster.dilate(raster.closing(target_small, 2), 2)
    box = raster.robust_box(target)

    def score(az, el):
        s_ = raster.fit_into(raster.dilate(raster.splat(P, az, el, size), 1), box, size)
        s_ = raster.dilate(raster.closing(s_, 2), 2)
        return float((s_ & target).sum()) / max(int((s_ | target).sum()), 1)
    best = max((score(az, el), az, el) for el in (0, 15, 30, 45) for az in range(0, 360, 15))
    _, az0, el0 = best
    best = max([best] + [(score(az0 + da, el0 + de), az0 + da, el0 + de) for de in (-8, -4, 0, 4, 8) for da in (-8, -4, 0, 4, 8)])
    return best


def candidates(P: np.ndarray, F: np.ndarray, s: dict | None = None) -> list[dict]:
    s = s or settings()
    m = {"P": P, "F": F}
    sup = checks.support_tilt(checks._parts(m, s)["assembly"])
    own = checks.structure_tilt(P, F)
    ups = [("rests", "on the plane it rests on", sup["up"]), ("walls", "by its own walls", own["up"]),
           ("as_made", "as it was made", np.array([0.0, 1.0, 0.0]))]
    for name, v in (("x+", (1, 0, 0)), ("x-", (-1, 0, 0)), ("z+", (0, 0, 1)), ("z-", (0, 0, -1)), ("y-", (0, -1, 0))):
        ups.append((name, f"turned a quarter onto its side ({name})" if name[0] != "y" else "upside down", np.array(v, float)))
    out = []
    for key, name, u in ups:
        u = np.asarray(u, float) / np.linalg.norm(u)
        if any(float(u @ c["_up"]) > 0.996 for c in out):
            continue
        q = quat_between(u, [0.0, 1.0, 0.0])
        out.append({"choice": key, "name": name, "rotation": [round(float(x), 6) for x in q], "_up": u})
    return out


OUTLINE_STEP = 0.03
OUTLINE_SURE = 0.45


def choose_up(P: np.ndarray, F: np.ndarray, picture=None, s: dict | None = None) -> dict:
    cands = candidates(P, F, s)
    target = None
    asp = None
    if picture is not None:
        try:
            from PIL import Image
            img = picture if hasattr(picture, "convert") else Image.open(picture)
            pm = picture_mask(img, 320)
            ys, xs = np.nonzero(pm)
            if len(xs):
                asp = float(np.ptp(ys) + 1) / float(np.ptp(xs) + 1)
            if pm.sum() >= 50:
                target = np.asarray(Image.fromarray(pm.astype(np.uint8) * 255).resize((128, 128), Image.BILINEAR)) > 60
        except Exception:  # noqa: BLE001 - no picture, no first say
            target, asp = None, None
    surf = area_points(P, F) if len(F) else P
    for c in cands:
        R = quat_matrix(c["rotation"])
        c.update(score_turn(P, F, R))
        c["picture_miss"] = round(abs(np.log(max(c["aspect"], 1e-6) / asp)), 3) if asp else None
        if target is not None:
            Q = surf @ R.T
            iou, az, el = _align(Q, target)
            c.update(outline=round(float(iou), 3), view_az=az, view_el=el)
    best_sup = max(c["support"] for c in cands) or 1e-9
    best_outline = max((c.get("outline") or 0.0) for c in cands)
    use_outline = target is not None and best_outline >= OUTLINE_SURE

    def key(c):
        o = (c.get("outline") or 0.0) < best_outline - OUTLINE_STEP if use_outline else False
        return (o, not c["stable"], c["support"] < 0.85 * best_sup, round(c["own_deg"] / 5.0),
                c["picture_miss"] if c["picture_miss"] is not None else 0.0, -c["support"])
    ranked = sorted(cands, key=key)
    win = ranked[0]
    why = [("its centre of mass stands over its support" if win["stable"] else "nothing stands it steadily; the least bad"),
           f"its support is {win['support'] * 100:.0f}% of its footprint (the widest is {best_sup * 100:.0f}%)",
           f"its own walls say {win['own_deg']} degrees off level"]
    if use_outline:
        why.insert(0, f"turned this way it matches its picture's outline among the best ({win['outline'] * 100:.0f}% overlap)")
    plain = lambda c: {k: v for k, v in c.items() if not k.startswith("_")}  # noqa: E731
    return {"choice": win["choice"], "name": win["name"], "rotation": win["rotation"], "why": why,
            "picture_aspect": round(asp, 3) if asp else None, "candidates": [plain(c) for c in ranked]}
