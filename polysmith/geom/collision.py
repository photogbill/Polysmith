"""Collision shapes (Phase 5, O11 mesh.collision): the simplest shape that fits, else a few convex hulls, else (for a
building piece) the surface itself for static use. Fitting is Polysmith's own; the hulls are CoACD's (MIT).

    fit(P, F, kind)  ->  {"shapes": [...], "chose": "box" | "cylinder" | "capsule" | "sphere" | "hulls" | "mesh", "why"}

A shape fits when it holds every point of the model's convex hull and is at most `tolerance` bigger than that hull by
volume. The candidates are measured against the hull and the smallest that fits wins; their numbers are all kept, so the
choice can be read. Each shape is also given as a mesh (a box's eight corners, a cylinder's rings ...) named as the game
engine's importer expects: `<name>-convcolonly` (a convex shape, not drawn) or `<name>-colonly` (a triangle mesh for
static use), so the delivered .glb carries working collision with no extra step; the exact numbers (centre, half sizes,
radius, axis) go into collision.json for any engine that builds its own shapes.
"""
from __future__ import annotations

import numpy as np

TOLERANCE = {"crowd": 0.35, "named": 0.20, "principal": 0.12, "film": 0.12}
MAX_HULLS = {"crowd": 4, "named": 8, "principal": 16, "film": 24}


def _hull(P: np.ndarray):
    from scipy.spatial import ConvexHull
    h = ConvexHull(P)
    return h, P[h.vertices], float(h.volume)


def _frame(Q: np.ndarray, keep_up: bool) -> np.ndarray:
    """Rows: three axes. With keep_up the first stays +Y (things stand), the other two follow the footprint's spread."""
    c = Q - Q.mean(0)
    if keep_up:
        xz = c[:, [0, 2]]
        w, v = np.linalg.eigh(xz.T @ xz)
        a = v[:, np.argmax(w)]
        ax = np.array([a[0], 0.0, a[1]])
        return np.stack([np.array([0.0, 1.0, 0.0]), ax, np.cross(np.array([0.0, 1.0, 0.0]), ax)])
    w, v = np.linalg.eigh(c.T @ c)
    R = v[:, np.argsort(w)[::-1]].T
    if np.linalg.det(R) < 0:
        R[2] *= -1
    return R


def box(H: np.ndarray, R: np.ndarray) -> dict:
    L = H @ R.T
    lo, hi = L.min(0), L.max(0)
    half = (hi - lo) / 2
    centre = ((lo + hi) / 2) @ R
    return {"type": "box", "centre": centre.tolist(), "half": half.tolist(), "axes": R.tolist(),
            "volume": float(np.prod(hi - lo))}


def cylinder(H: np.ndarray, axis: np.ndarray, capsule: bool = False) -> dict:
    axis = axis / np.linalg.norm(axis)
    t = H @ axis
    c0 = H.mean(0)
    perp = (H - c0) - np.outer((H - c0) @ axis, axis)
    # the centre line: the middle of the cross-section's spread (good enough for turned shapes; the hull bounds it)
    off = (perp.max(0) + perp.min(0)) / 2
    off = off - axis * (off @ axis)
    r = float(np.linalg.norm(perp - off, axis=1).max())
    lo, hi = float(t.min()), float(t.max())
    centre = c0 - axis * (c0 @ axis) + off + axis * (lo + hi) / 2
    h = hi - lo
    if not capsule:
        return {"type": "cylinder", "centre": centre.tolist(), "axis": axis.tolist(), "radius": r, "height": h,
                "volume": float(np.pi * r * r * h)}
    # a capsule: the straight part shortened so its round ends still hold the points near the tips
    d = np.linalg.norm(perp - off, axis=1)
    tt = t - (lo + hi) / 2
    need = np.abs(tt) + np.sqrt(np.maximum(r * r - d * d, 0.0))
    half_len = max(float(need.max()) - r, 0.0)
    return {"type": "capsule", "centre": centre.tolist(), "axis": axis.tolist(), "radius": r, "height": 2 * half_len + 2 * r,
            "volume": float(np.pi * r * r * 2 * half_len + 4 / 3 * np.pi * r ** 3)}


def sphere(H: np.ndarray) -> dict:
    c = (H.max(0) + H.min(0)) / 2
    for _ in range(20):                                      # walk toward the farthest point (Ritter-like)
        d = np.linalg.norm(H - c, axis=1)
        far = H[np.argmax(d)]
        c = c + (far - c) * 0.05
    r = float(np.linalg.norm(H - c, axis=1).max())
    return {"type": "sphere", "centre": c.tolist(), "radius": r, "volume": float(4 / 3 * np.pi * r ** 3)}


def mesh_of(s: dict, seg: int = 16) -> tuple[np.ndarray, np.ndarray]:
    """A shape as triangles (its convex hull), for the engine's importer and for drawing it over the model."""
    from scipy.spatial import ConvexHull
    if s["type"] == "box":
        R, c, h = np.asarray(s["axes"]), np.asarray(s["centre"]), np.asarray(s["half"])
        pts = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]) * h
        pts = pts @ R + c
    elif s["type"] in ("cylinder", "capsule"):
        a, c, r = np.asarray(s["axis"]), np.asarray(s["centre"]), s["radius"]
        u = np.cross(a, [1.0, 0, 0] if abs(a[0]) < 0.9 else [0, 1.0, 0])
        u /= np.linalg.norm(u)
        v = np.cross(a, u)
        ang = np.linspace(0, 2 * np.pi, seg, endpoint=False)
        ring = np.outer(np.cos(ang), u) + np.outer(np.sin(ang), v)
        if s["type"] == "cylinder":
            hh = s["height"] / 2
            pts = np.concatenate([c + ring * r + a * hh, c + ring * r - a * hh])
        else:
            hl = s["height"] / 2 - r
            rows = []
            for k in range(0, 5):
                phi = k / 4 * np.pi / 2
                rows.append(c + a * (hl + r * np.sin(phi)) + ring * r * np.cos(phi))
                rows.append(c - a * (hl + r * np.sin(phi)) + ring * r * np.cos(phi))
            pts = np.concatenate(rows)
    elif s["type"] == "sphere":
        c, r = np.asarray(s["centre"]), s["radius"]
        g = np.random.default_rng(0).normal(size=(200, 3))
        pts = c + g / np.linalg.norm(g, axis=1, keepdims=True) * r
    elif s["type"] in ("hull", "mesh"):
        return np.asarray(s["P"]), np.asarray(s["F"])
    else:
        raise ValueError(s["type"])
    h = ConvexHull(pts)
    F = h.simplices.copy()
    cen = pts.mean(0)
    for i, f in enumerate(F):                               # outward winding
        n = np.cross(pts[f[1]] - pts[f[0]], pts[f[2]] - pts[f[0]])
        if n @ (pts[f[0]] - cen) < 0:
            F[i] = f[[0, 2, 1]]
    return pts, F


def fit(P: np.ndarray, F: np.ndarray, kind: str = "prop", tier: str = "named", hulls: int | None = None,
        force: str = "") -> dict:
    tol = TOLERANCE.get(tier, 0.2)
    if kind == "piece" and force in ("", "mesh"):
        return {"chose": "mesh", "why": "a building piece keeps its surface as a triangle mesh for static use (section 4)",
                "shapes": [{"type": "mesh", "name": "collision_mesh"}], "candidates": {}}
    hull, H, hv = _hull(P)
    cands = {}
    R_up = _frame(H, True)
    cands["box"] = box(H, R_up)
    R_free = _frame(H, False)
    bf = box(H, R_free)
    if bf["volume"] < cands["box"]["volume"] * 0.97:
        cands["box"] = bf
    ext = H.max(0) - H.min(0)
    for name, ax in (("cylinder", np.array([0.0, 1.0, 0.0])), ("cylinder", R_free[0])):
        c = cylinder(H, ax)
        if name not in cands or c["volume"] < cands[name]["volume"]:
            cands[name] = c
    cands["capsule"] = cylinder(H, R_free[0], capsule=True)
    cands["sphere"] = sphere(H)
    for k, c in cands.items():
        c["excess"] = round(c["volume"] / max(hv, 1e-12) - 1, 4)
    order = sorted(cands, key=lambda k: cands[k]["excess"])
    if force and force in cands:
        best = force
    else:
        best = order[0] if cands[order[0]]["excess"] <= tol else None
    numbers = {k: {"excess": v["excess"], "volume_m3": round(v["volume"], 6)} for k, v in cands.items()}
    numbers["_hull_volume_m3"] = round(hv, 6)
    if best:
        s = cands[best]
        s["name"] = f"collision_{best}"
        return {"chose": best, "why": f"a {best} holds the whole model and is {s['excess'] * 100:.0f}% bigger than its "
                f"convex hull (the {tier} tier allows {tol * 100:.0f}%)", "shapes": [s], "candidates": numbers}
    import coacd
    coacd.set_log_level("error")
    n = int(hulls or MAX_HULLS.get(tier, 8))
    parts = coacd.run_coacd(coacd.Mesh(np.asarray(P, np.float64), np.asarray(F, np.int32)), threshold=0.05,
                            max_convex_hull=n, preprocess_mode="auto", resolution=1000, seed=0)
    shapes = []
    vol = 0.0
    for i, (v, f) in enumerate(parts):
        v, f = np.asarray(v), np.asarray(f)
        try:
            _h, _HH, hvol = _hull(v)
        except Exception:  # noqa: BLE001 - a flat sliver: kept, with no volume
            hvol = 0.0
        vol += hvol
        shapes.append({"type": "hull", "name": f"collision_hull_{i:02d}", "P": v.tolist(), "F": f.tolist(),
                       "volume": hvol})
    return {"chose": "hulls", "why": f"no single shape fits within {tol * 100:.0f}% (the closest, a {order[0]}, is "
            f"{cands[order[0]]['excess'] * 100:.0f}% bigger than the hull); {len(shapes)} convex hull(s) by CoACD",
            "shapes": shapes, "candidates": numbers, "hulls_volume_m3": round(vol, 6)}
