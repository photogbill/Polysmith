"""Measurements copied from RPG_Forge's model checks (forge/threed/checks.py), unchanged in what they measure: which way
is up (`check_level`: the plane it rests on against the way its own walls say), loose pieces (`check_loose`), white
mirrors that render blank (`check_glass`), and the helpers they share. glTF space: metres, Y up, front +Z.

Every number is a setting (`DEFAULTS`); `settings(over)` lays a dict of overrides on them.
"""
from __future__ import annotations

import numpy as np

from .meshio import Glb, quat_between

DEFAULTS = {
    "level_max_deg": 2.0,          # more than 2 degrees off level is a fail
    "loose_min_size": 0.04,        # a floating piece at least this share of the model's size counts
    "loose_gap": 0.012,            # how close (share of the size) a piece must come to the rest, or the ground, to touch it
    "glass_max_share": 0.003,      # more than 0.3 % of the surface as a white mirror
    "loose_fix": True,
    "loose_fix_max_share": 0.10,
    "loose_sink_max": 0.06,
    "loose_sink_own": 0.34,
    "loose_hang_gap": 0.04,
}
NAMES = {"level": "Sits level", "loose": "Loose pieces", "glass": "Blank glass"}


def settings(over: dict | None = None) -> dict:
    s = dict(DEFAULTS)
    s.update(over or {})
    return s


# ------------------------------------------------------------------------------------------------ geometry helpers
def face_normals(P: np.ndarray, F: np.ndarray):
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    area = np.linalg.norm(n, axis=1) / 2
    return n / np.maximum(2 * area, 1e-18)[:, None], area


def ground_plane(P: np.ndarray, cells: int = 16, band: float = 0.02, iters: int = 10) -> dict:
    """The plane the thing stands on: per footprint cell its lowest point, then a least-squares plane through the lower
    envelope (cells more than `band` x height above the plane are dropped and the fit repeated).
    Returns {"tilt_deg", "normal", "coef" (y = a x + b z + c), "cells_used", "cells"}."""
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    h = max(float(np.ptp(y)), 1e-9)
    ix = np.clip(((x - x.min()) / max(float(np.ptp(x)), 1e-9) * cells).astype(np.int64), 0, cells - 1)
    iz = np.clip(((z - z.min()) / max(float(np.ptp(z)), 1e-9) * cells).astype(np.int64), 0, cells - 1)
    key = ix * cells + iz
    order = np.lexsort((y, key))
    ks = key[order]
    sel = order[np.r_[True, ks[1:] != ks[:-1]]]
    pts = P[sel]
    keep = np.ones(len(pts), bool)
    coef = np.array([0.0, 0.0, float(y.min())])

    def fit(q):
        """y = a x + b z + c through q; along a line-like footprint (a fence, a rail) only the slope along it is known,
        so across it the plane is taken as level rather than guessed."""
        xz = q[:, [0, 2]] - q[:, [0, 2]].mean(0)
        w, V = np.linalg.eigh(xz.T @ xz / max(len(q), 1))
        if len(q) < 3 or w[0] < (0.2 ** 2) * max(w[1], 1e-18):
            ax = V[:, 1]
            t = xz @ ax
            if np.ptp(t) < 1e-12:
                return np.array([0.0, 0.0, float(q[:, 1].mean())])
            a1, c1 = np.polyfit(t, q[:, 1], 1)
            mx, mz = q[:, 0].mean(), q[:, 2].mean()
            return np.array([a1 * ax[0], a1 * ax[1], c1 - a1 * (ax[0] * mx + ax[1] * mz)])
        A = np.c_[q[:, 0], q[:, 2], np.ones(len(q))]
        return np.linalg.lstsq(A, q[:, 1], rcond=None)[0]
    if len(pts) >= 2:
        for _ in range(iters):
            coef = fit(pts[keep])
            resid = pts[:, 1] - (coef[0] * pts[:, 0] + coef[1] * pts[:, 2] + coef[2])
            new = resid <= band * h
            if new.sum() < 2 or (new == keep).all():
                break
            keep = new
    n = np.array([-coef[0], 1.0, -coef[1]])
    n /= np.linalg.norm(n)
    return {"tilt_deg": float(np.degrees(np.arccos(np.clip(n[1], -1, 1)))), "normal": n, "coef": coef,
            "cells_used": int(keep.sum()), "cells": int(len(pts))}


def components(P: np.ndarray, F: np.ndarray, tol_rel: float = 1e-5) -> np.ndarray:
    """A label per face: faces sharing a vertex (positions welded within tol_rel x size) have the same label."""
    if not len(F):
        return np.zeros(0, dtype=np.int64)
    diag = float(np.linalg.norm(P.max(0) - P.min(0))) or 1.0
    q = np.round(P / max(diag * tol_rel, 1e-12)).astype(np.int64)
    _, vid = np.unique(q, axis=0, return_inverse=True)
    vid = vid.ravel()
    FV = vid[F]
    a = np.r_[FV[:, 0], FV[:, 1], FV[:, 2]]
    b = np.r_[FV[:, 1], FV[:, 2], FV[:, 0]]
    lab = np.arange(int(vid.max()) + 1)
    for _ in range(500):
        m = np.minimum(lab[a], lab[b])
        new = lab.copy()
        np.minimum.at(new, a, m)
        np.minimum.at(new, b, m)
        new = new[new]
        new = new[new]
        if np.array_equal(new, lab):
            break
        lab = new
    return lab[FV[:, 0]]


# ------------------------------------------------------------------------------------------------ the four checks
def support_tilt(P: np.ndarray, eps: float = 0.012, keep: float = 0.85, sample: int = 6000) -> dict:
    """The plane a thing would rest on: of every way up (to 50 degrees off vertical), the one whose contact patch — the
    points within eps of the lowest along it — is widest; among near-widest (keep), the one closest to vertical."""
    rng = np.random.default_rng(0)
    Q = P if len(P) <= sample else P[rng.choice(len(P), sample, replace=False)]
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    cells = 32                                             # the lowest point under each part of the footprint: feet are small
    ix = np.clip(((x - x.min()) / max(float(np.ptp(x)), 1e-9) * cells).astype(np.int64), 0, cells - 1)
    iz = np.clip(((z - z.min()) / max(float(np.ptp(z)), 1e-9) * cells).astype(np.int64), 0, cells - 1)
    key = ix * cells + iz
    order = np.lexsort((y, key))
    ks = key[order]
    Q = np.vstack([Q, P[order[np.r_[True, ks[1:] != ks[:-1]]]]])
    def patch(t: float, phi: float):
        tr, pr = np.radians(t), np.radians(phi)
        u = np.array([np.sin(tr) * np.cos(pr), np.cos(tr), np.sin(tr) * np.sin(pr)])
        h = Q @ u
        c = Q[h <= h.min() + eps * max(float(np.ptp(h)), 1e-12)]
        if len(c) < 3:
            return 0.0, u
        e1 = np.cross(u, [0.0, 0.0, 1.0])
        e1 /= np.linalg.norm(e1)
        e2 = np.cross(u, e1)
        w = np.clip(np.linalg.eigvalsh(np.cov(np.vstack([c @ e1, c @ e2]))), 0, None)
        return 12 * float(np.sqrt(w[0] * w[1])), u               # a uniform rectangle's area from its two spreads

    cands = []
    for t in list(np.arange(0, 4.01, 0.5)) + list(np.arange(5, 50.1, 1.5)):
        for phi in ([0.0] if t == 0 else np.arange(0, 360, 12)):
            a, u = patch(float(t), float(phi))
            cands.append((a, float(t), float(phi), u))
    top = max(c[0] for c in cands) or 1e-12
    area, t, phi, u = min((c for c in cands if c[0] >= keep * top), key=lambda c: c[1])
    if t > 0:                                                    # a lean: find it to a quarter of a degree
        near = [(*patch(tt, pp), tt, pp) for tt in np.arange(max(0.0, t - 1.5), t + 1.51, 0.25)
                for pp in np.arange(phi - 12, phi + 12.1, 3)]
        a2, u2, t2, _ = max(near, key=lambda c: c[0])
        if a2 >= area:
            t, u = float(t2), u2
    return {"tilt_deg": float(t), "up": u}


def structure_tilt(P: np.ndarray, F: np.ndarray, cone: float = 30.0, iters: int = 8) -> dict:
    """The way up a thing's own surfaces say: floors and roofs face up, walls face sideways (area weighted, refined)."""
    n, a = face_normals(P, F)
    u = np.array([0.0, 1.0, 0.0])
    cv, sh = np.cos(np.radians(cone)), np.sin(np.radians(cone))
    for _ in range(iters):
        d = n @ u
        flat, wall = np.abs(d) > cv, np.abs(d) < sh
        parts = []
        if a[flat].sum() > 0:
            v = (n[flat] * np.sign(d[flat])[:, None] * a[flat][:, None]).sum(0)
            parts.append((v / np.linalg.norm(v), float(a[flat].sum())))
        if a[wall].sum() > 0:
            M = (n[wall, :, None] * n[wall, None, :] * a[wall][:, None, None]).sum(0)
            w, V = np.linalg.eigh(M)
            v = V[:, 0] * (np.sign(V[:, 0] @ u) or 1.0)
            parts.append((v, float(a[wall].sum())))
        if not parts:
            break
        u2 = sum(v * w for v, w in parts)
        u2 = u2 / np.linalg.norm(u2)
        if np.allclose(u2, u, atol=1e-7):
            break
        u = u2
    return {"tilt_deg": float(np.degrees(np.arccos(min(1.0, abs(float(u[1])))))), "up": u}


def check_level(m: dict, s: dict) -> dict:
    lim = float(s["level_max_deg"])
    sup = support_tilt(_parts(m, s)["assembly"])          # the floor of the thing itself, never of a piece floating under it
    st = structure_tilt(m["P"], m["F"])
    tilt, own = round(sup["tilt_deg"], 1), round(st["tilt_deg"], 1)
    between = float(np.degrees(np.arccos(min(1.0, abs(float(sup["up"] @ st["up"]))))))
    fix = quat_between(sup["up"], [0.0, 1.0, 0.0])
    base = {"check": "level", "tilt_deg": tilt, "structure_deg": own, "between_deg": round(between, 1), "straighten": fix}
    if tilt <= lim:
        return {**base, "ok": True, "line": f"{NAMES['level']}: {tilt}° off level — passes (the limit is {lim:g}°)."}
    if own <= max(2 * lim, 4.0) and (between > 8.0 or own <= lim):
        return {**base, "ok": True, "rests_on_slope": True,
                "line": f"{NAMES['level']}: upright by its own walls and posts ({own}° off); it rests {tilt}° off level on a slope "
                        "or on parts that hang lower (a stair, a wall-mounted box) — passes, not straightened."}
    if between <= 8.0:
        return {**base, "ok": False, "leans_as_whole": True,
                "line": f"{NAMES['level']}: {tilt}° off level, and its own walls lean the same way (the limit is {lim:g}°) — a fail. "
                        "It leans as a whole, so Straighten fixes it without remaking it."}
    return {**base, "ok": False,
            "line": f"{NAMES['level']}: which way is up isn't clear — it rests {tilt}° off level, its own walls say {own}° — a fail. "
                    "Look at it: Straighten turns it onto the plane it rests on."}


def _parts(m: dict, s: dict) -> dict:
    """The mesh's pieces: the main body, which pieces are joined to it, and the points of that assembly (cached in m)."""
    if "_parts" in m:
        return m["_parts"]
    P, F = m["P"], m["F"]
    lab = components(P, F)
    ids = np.unique(lab)
    area = face_normals(P, F)[1]
    carea = np.bincount(np.searchsorted(ids, lab), weights=area, minlength=len(ids))
    main = ids[int(np.argmax(carea))]
    diag = float(np.linalg.norm(P.max(0) - P.min(0))) or 1.0
    res = diag * float(s["loose_gap"])
    lo = P.min(0)
    main_v = P[np.unique(F[lab == main].ravel())]
    occ = set(map(tuple, np.unique(np.floor((main_v - lo) / res).astype(np.int64), axis=0)))
    offs = [(i, j, k) for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1)]
    # which pieces are joined to the main body: a real share of their surface lies against it, not one grazing corner
    pieces = []
    for n_, k in enumerate(ids):
        if k == main:
            continue
        pts = P[np.unique(F[lab == k].ravel())]
        size = float(np.linalg.norm(pts.max(0) - pts.min(0))) / diag
        vox = np.unique(np.floor((pts - lo) / res).astype(np.int64), axis=0)
        near = sum(1 for v in vox if any((v[0] + o[0], v[1] + o[1], v[2] + o[2]) in occ for o in offs))
        pieces.append({"n": n_, "label": k, "pts": pts, "size": size, "joined": near >= max(3, 0.02 * len(vox))})
    assembly = np.vstack([main_v] + [p["pts"] for p in pieces if p["joined"]])
    m["_parts"] = {"lab": lab, "ids": ids, "area": area, "carea": carea, "main": main, "pieces": pieces,
                   "assembly": assembly, "res": res}
    return m["_parts"]


TIDY_SCRAPS = 0.02        # tidy (Blender) takes off every loose piece with fewer than this share of the largest piece's points
HANG_SCRAPS = 0.002       # ... but a thing that hangs keeps its drops: only dust goes (world.place_final)


def _gap(pts: np.ndarray, others: np.ndarray, sample: int = 500) -> float:
    """The nearest distance between a piece's points and the rest's (plain numpy; the piece is sampled)."""
    if not len(pts) or not len(others):
        return float("inf")
    a = pts[np.linspace(0, len(pts) - 1, min(sample, len(pts))).astype(np.int64)].astype(np.float32)
    b = others.astype(np.float32)
    best = np.inf
    for i in range(0, len(a), 24):
        d = a[i: i + 24, None, :] - b[None, :, :]
        best = min(best, float(np.einsum("ijk,ijk->ij", d, d).min()))
    return float(np.sqrt(best))


def _loose_rows(m: dict, s: dict, hangs: bool = False) -> tuple[list[dict], dict]:
    """Every loose piece with the faces it is made of (`sel`) and, where the queue may put it right by itself, how
    (`fix`: "off" — it lies wholly under the floor; "lift" — it stands a little through the floor, with `lift`, how far
    up it must go, in the model's own units). Also what a hanging thing's separate pieces measured (`hung`)."""
    P, F = m["P"], m["F"]
    pt = _parts(m, s)
    lab, carea, pieces, assembly, res = pt["lab"], pt["carea"], pt["pieces"], pt["assembly"], pt["res"]
    tot = float(pt["area"].sum()) or 1.0
    h = max(float(np.ptp(P[:, 1])), 1e-9)
    diag = float(np.linalg.norm(P.max(0) - P.min(0))) or 1.0
    # the floor is the floor of the main body and what is joined to it (a free-floating slab must not become the floor)
    g = None if hangs else ground_plane(assembly)
    tol = max(0.02 * h, res)
    main_faces = max(int((lab == pt["main"]).sum()), 1)
    rows, hung = [], []
    for p in pieces:
        if p["joined"] or p["size"] < float(s["loose_min_size"]):
            continue
        pts = p["pts"]
        row = {}
        if hangs:
            # a thing that hangs has no floor to stand on: a crystal drop on a wire too thin to model hangs BY the frame,
            # a finger's width from it — it is loose only when it is far from everything else
            gap = _gap(pts, assembly) / diag
            if gap <= float(s["loose_hang_gap"]):
                hung.append(gap)
                continue
            where = "in the air"
        else:
            low = pts[np.argmin(pts[:, 1])]
            dist = float(low[1] - (g["coef"][0] * low[0] + g["coef"][1] * low[2] + g["coef"][2]))
            if abs(dist) <= tol:
                continue                                       # it stands on the ground by itself (a post, a bollard)
            d = pts[:, 1] - (g["coef"][0] * pts[:, 0] + g["coef"][1] * pts[:, 2] + g["coef"][2])
            top, sunk, own = float(d.max()), float(-d.min()), max(float(np.ptp(pts[:, 1])), 1e-9)
            where = "below the floor" if dist < 0 else "in the air"
            if top <= tol:
                row.update(fix="off", why="under the floor")   # nothing of it reaches up to the floor
            elif dist < 0 and top > tol and sunk <= float(s["loose_sink_max"]) * h and sunk <= float(s["loose_sink_own"]) * own:
                row.update(fix="lift", why="a little through the floor", lift=round(sunk, 6),
                           sunk=round(sunk / h, 4))            # it stands by itself, a little through the floor
        sel = lab == p["label"]
        rows.append({"size": round(p["size"], 3), "surface": round(float(carea[p["n"]]) / tot, 4), "faces": int(sel.sum()),
                     "of_main": round(float(sel.sum()) / main_faces, 4), "where": where, **row, "sel": sel})
    rows.sort(key=lambda r: -r["size"])
    return rows, {"pieces": int(len(pt["ids"])), "hung": hung}


def _can_fix(rows: list[dict], s: dict) -> tuple[bool, float]:
    """Whether the queue may put right what it can (and the share of the surface it would take off)."""
    off = float(sum(r["surface"] for r in rows if r.get("fix") == "off"))
    some = any(r.get("fix") for r in rows)
    return bool(some and s.get("loose_fix") and off < float(s["loose_fix_max_share"])), off


MADE_FAR = 0.04      # BUILD 131: a modelled thing's part is named as "sitting apart" when this far from the rest (share of
MADE_BIG = 0.05      # its size) and this big a share of its surface; it is never held (a separate panel is its maker's)


def check_loose(m: dict, s: dict, hangs: bool = False, made_by_hand: bool = False) -> dict:
    P, F = m["P"], m["F"]
    if not len(F):
        return {"check": "loose", "ok": True, "pieces": 0, "loose": [], "line": f"{NAMES['loose']}: no surface to check."}
    rows, info = _loose_rows(m, s, hangs)
    if made_by_hand and rows:
        # BUILD 131 (Part 1a): a model found on a shelf or built part by part has separate parts by design — a side panel,
        # a top, a bolt — touching the rest. Image-to-3D's floor rule read them as pieces "in the air" (and the check
        # picture painted them orange, which a review read as lost materials). Held only when a big part is far off.
        pt = _parts(m, s)
        diag = float(np.linalg.norm(P.max(0) - P.min(0))) or 1.0
        kept = []
        for r in rows:
            pts = P[np.unique(F[r["sel"]].ravel())]
            if r["surface"] >= MADE_BIG and _gap(pts, pt["assembly"]) / diag > MADE_FAR:
                kept.append(r)
        # Never held, never painted: a column fitted into a head, a drawer in its frame measure as "far" point to point
        # (seen on the drill press and the tool cart of 2026-12-03). The parts that look apart are named for a glance.
        n = len(rows)
        return {"check": "loose", "ok": True, "pieces": info["pieces"], "loose": [], "made_by_hand": True,
                "look_apart": len(kept),
                "line": f"{NAMES['loose']}: {n} separate part{'s' if n > 1 else ''} — a modelled thing's own parts, as its "
                        "maker made them; not held" + (f" ({len(kept)} sit apart from the rest: glance at the picture)." if kept
                                                       else ".")}
    faces = np.zeros(len(F), dtype=bool)
    for r in rows:
        faces |= r["sel"]
    loose = [{k: v for k, v in r.items() if k != "sel"} for r in rows]
    can, share = _can_fix(rows, s)
    ok = not loose
    if ok and hangs and info["hung"]:
        n = len(info["hung"])
        line = (f"{NAMES['loose']}: none — it hangs, so it has no floor to stand on: its {n} separate piece{'s' if n > 1 else ''} "
                f"hang{'s' if n == 1 else ''} close by the rest (the furthest {max(info['hung']) * 100:.1f}% of its size away).")
    elif ok:
        line = f"{NAMES['loose']}: none — every part is joined to the rest or stands on the ground."
    else:
        big = loose[0]
        line = (f"{NAMES['loose']}: {len(loose)} piece{'s' if len(loose) > 1 else ''} not joined to the rest "
                f"(the largest, {big['where']}, is {big['size'] * 100:.0f}% of the model's size and {big['surface'] * 100:.1f}% "
                "of its surface) — a fail.")
        if any(r.get("fix") == "off" for r in loose) and not can and s.get("loose_fix"):
            line += f" (What lies under the floor is {share * 100:.0f}% of the surface: too much to take off unasked.)"
    out = {"check": "loose", "ok": ok, "pieces": info["pieces"], "loose": loose, "line": line, "faces": faces}
    if any(r.get("fix") for r in loose):
        out.update(can_fix=can, fix_share=round(share, 4))
    if hangs:
        out.update(hangs=True, hung=[round(x, 4) for x in info["hung"]])
    return out




def _face_colours(F: np.ndarray, UV: np.ndarray, img, samples=((1 / 3, 1 / 3), (0.6, 0.2), (0.2, 0.6), (0.2, 0.2))) -> np.ndarray:
    T = np.asarray(img.convert("RGB"), dtype=np.float32)
    th, tw = T.shape[:2]
    out = []
    for w0, w1 in samples:
        w2 = 1 - w0 - w1
        u = w0 * UV[F[:, 0], 0] + w1 * UV[F[:, 1], 0] + w2 * UV[F[:, 2], 0]
        v = w0 * UV[F[:, 0], 1] + w1 * UV[F[:, 1], 1] + w2 * UV[F[:, 2], 1]
        out.append(T[np.clip((v * th).astype(np.int64), 0, th - 1), np.clip((u * tw).astype(np.int64), 0, tw - 1)])
    return np.stack(out, 1)


def check_glass(m: dict, g: Glb, s: dict) -> dict:
    P, F, UV = m["P"], m["F"], m["UV"]
    area = face_normals(P, F)[1]
    tot = float(area.sum()) or 1.0
    white_mirror = np.zeros(len(F), bool)
    flat_white = np.zeros(len(F), bool)
    for mi, mat in enumerate(m["materials"] or []):
        sel = m["face_material"] == mi
        if not sel.any():
            continue
        pbr = mat.get("pbrMetallicRoughness") or {}
        base = g.texture_image(mat, "baseColorTexture")
        bf = np.array((pbr.get("baseColorFactor") or [1, 1, 1, 1])[:3], dtype=np.float32) * 255
        if base is not None:
            C = _face_colours(F[sel], UV, base) * (bf / 255.0)
        else:
            C = np.broadcast_to(bf, (int(sel.sum()), 4, 3))
        mean = C.mean(1)
        spread = C.max(axis=(1, 2)) - C.min(axis=(1, 2))
        bright = (mean.min(1) > 200) & (spread < 18)
        mr = g.texture_image(mat, "metallicRoughnessTexture")
        metal_f, rough_f = float(pbr.get("metallicFactor", 1.0)), float(pbr.get("roughnessFactor", 1.0))
        if mr is not None:
            M = _face_colours(F[sel], UV, mr).mean(1)
            metal, rough = M[:, 2] / 255 * metal_f, M[:, 1] / 255 * rough_f
        else:
            metal, rough = np.full(int(sel.sum()), metal_f), np.full(int(sel.sum()), rough_f)
        mirror = (metal > 0.9) & (rough < 0.1)
        idx = np.nonzero(sel)[0]
        white_mirror[idx] = bright & mirror
        flat_white[idx] = bright & (mean.min(1) > 245) & (spread < 4)
    share = float(area[white_mirror].sum()) / tot
    ok = share <= float(s["glass_max_share"])
    line = (f"{NAMES['glass']}: none." if share == 0 else
            f"{NAMES['glass']}: {share * 100:.2f}% of the surface is a white mirror — passes (the limit is {float(s['glass_max_share']) * 100:.1f}%)."
            if ok else
            f"{NAMES['glass']}: {share * 100:.1f}% of the surface is a white mirror (windows, lamps, glass, polished metal) — "
            "in a plain room it renders blank white. A fail.")
    return {"check": "glass", "ok": ok, "share": round(share, 4), "faces": white_mirror, "line": line}



def jsonable(v, _depth: int = 0):
    """BUILD 78 (after the queue failed every released body, 2026-11-18 00:24: "Object of type ndarray is not JSON
    serializable" — BUILD 73's head_pairs had been left in the colour check's result): a check's result made safe to write.
    numpy numbers become plain numbers; a small array becomes a list; an array of more than 64 values (pixels) is left
    out — it was never meant to be written. Tuples become lists."""
    if _depth > 12:
        return None
    if isinstance(v, dict):
        out = {}
        for k, x in v.items():
            if isinstance(x, np.ndarray) and x.size > 64:
                continue
            out[str(k)] = jsonable(x, _depth + 1)
        return out
    if isinstance(v, (list, tuple)):
        return [jsonable(x, _depth + 1) for x in v if not (isinstance(x, np.ndarray) and x.size > 64)]
    if isinstance(v, np.ndarray):
        return jsonable(v.tolist(), _depth + 1)
    if isinstance(v, np.bool_):
        return bool(v)
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.floating):
        return float(v)
    return v
