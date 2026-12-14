"""head.skin_detail (stage H5b): pore-scale relief and roughness that no bake at this size can hold, made by rule and laid
under the baked detail.

Written here from the description in VISAGE (arXiv 2611.04712, university authors) and the general procedural-texture
literature (value noise; cellular texturing, Worley 1996): fine noise for pores, a cell pattern for fine lines, slow
unevenness over the whole face; roughness from curvature, cavity and region. No code taken. Ledger key:
polysmith_skin_detail, with its patent look.

The noise is solid (3D, in the template's own neutral space in metres), so it has no seams where the UV tiles meet and
lies the same way on every head made from the template. It is masked to skin: not the lips, the lid rims or the brows.
Strength by tier: off for crowd and named heads (the gameplay head), on for principal and film.
"""
from __future__ import annotations

import numpy as np

from . import template as tm

TIER_STRENGTH = {"crowd": 0.0, "named": 0.0, "principal": 1.0, "film": 1.25}
PORE_M = 0.0011          # pore spacing
CELL_M = 0.0032          # the fine-line cell size
SLOW_M = 0.022           # slow unevenness
LIPS_OUTER = [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185]
BROWS = [70, 63, 105, 66, 107, 46, 53, 52, 65, 55, 300, 293, 334, 296, 336, 276, 283, 282, 295, 285]
T_ZONE = [10, 151, 9, 8, 168, 6, 197, 195, 5, 4, 1]


def _hash3(ix, iy, iz, seed=0):
    h = (ix * 73856093) ^ (iy * 19349663) ^ (iz * 83492791) ^ (seed * 2654435761)
    h = (h ^ (h >> 13)) * 1274126177
    h = h ^ (h >> 16)
    return (h & 0xFFFFFF).astype(np.float64) / float(0xFFFFFF)


def value_noise(X: np.ndarray, cell: float, seed: int = 0) -> np.ndarray:
    """Smooth value noise in -1..1 with features about `cell` metres apart."""
    q = X / cell
    i = np.floor(q).astype(np.int64)
    f = q - i
    f = f * f * (3 - 2 * f)
    out = np.zeros(len(X))
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                out += w * _hash3(i[:, 0] + dx, i[:, 1] + dy, i[:, 2] + dz, seed)
    return out * 2 - 1


def cellular(X: np.ndarray, cell: float, seed: int = 7, chunk: int = 400000) -> np.ndarray:
    """Worley's cellular pattern, F2 - F1 (0 on the cell walls, rising inside), scaled to about 0..1."""
    out = np.empty(len(X))
    for a in range(0, len(X), chunk):
        q = X[a:a + chunk] / cell
        i = np.floor(q).astype(np.int64)
        f1 = np.full(len(q), 9.0)
        f2 = np.full(len(q), 9.0)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    c = i + [dx, dy, dz]
                    fp = c + np.stack([_hash3(c[:, 0], c[:, 1], c[:, 2], seed + k) for k in range(3)], 1)
                    d = np.linalg.norm(q - fp, axis=1)
                    f2 = np.where(d < f1, f1, np.minimum(f2, d))
                    f1 = np.minimum(f1, d)
        out[a:a + chunk] = f2 - f1
    return np.clip(out / 0.6, 0, 1)


def masks_on_texels(t: dict, Pn: np.ndarray, X: np.ndarray, tpl_vid: np.ndarray, tpl_pts: np.ndarray) -> dict:
    """Per texel (its point on the neutral template, X): lips, brows, lid rims and the T-zone as soft 0..1 masks."""
    from scipy.spatial import cKDTree
    from . import landmarks as lmk
    io = lmk.interocular(tpl_pts)
    def near(ids, r):
        pts = np.array([Pn[tpl_vid[i]] for i in ids if tpl_vid[i] >= 0])
        if not len(pts):
            return np.zeros(len(X))
        d, _ = cKDTree(pts).query(X)
        return np.clip(1.5 - d / r, 0, 1)
    return {"lips": near(LIPS_OUTER, 0.12 * io), "brows": near(BROWS, 0.11 * io),
            "lids": near(lmk.EYE_L_RING + lmk.EYE_R_RING, 0.07 * io), "t_zone": near(T_ZONE, 0.18 * io),
            "nose_base": near(NOSE_BASE, 0.05 * io)}


NOSE_BASE = [79, 309, 20, 250, 238, 458]   # the nostrils' own points only (the wings' points reached the cheek beside
                                            # them, and a dark spot was painted there)


def nostril_inside(t: dict, Pn: np.ndarray, texels: dict, nose_base: np.ndarray) -> np.ndarray:
    """Build R, R1.5: 0..1 per texel, the inside of the nostrils: near the nose's base and facing down or back."""
    w, fi = texels["w"], texels["face"]
    Nn = tm.vertex_normals(Pn, t["F"])
    nx = np.einsum("ij,ijk->ik", w, Nn[t["F"][fi]])
    nx /= np.maximum(np.linalg.norm(nx, axis=1, keepdims=True), 1e-12)
    # facing down only: "or facing back" also took the cheek's side beside the nose's wing (a dark spot on the cheek)
    facing = np.clip((-nx[:, 1] - 0.35) / 0.35, 0, 1)
    return np.clip(nose_base, 0, 1) * facing


T_ZONE_SHINE = 0.05     # the forehead and nose this much smoother than the cheek (build Q, Q1.3: at 0.10 the forehead's
                        # shine under a close-up's key light stood 14 to 15 CIELAB over the cheek's, against the portrait)


def make(t: dict, Pn: np.ndarray, Pfit: np.ndarray, texels: dict, tier: str, tpl_vid, tpl_pts) -> dict:
    """The skin detail on the bake's sheet: relief (metres per texel, a picture of heights), roughness 0..1, and the masks.
    Pn: the neutral template (where the noise lives); Pfit: the fitted head (for curvature)."""
    k = TIER_STRENGTH.get(tier, 1.0)
    F = t["F"]
    w, fi = texels["w"], texels["face"]
    Xn = np.einsum("ij,ijk->ik", w, Pn[F[fi]])
    pores = value_noise(Xn, PORE_M, 1)
    cells = cellular(Xn, CELL_M)
    slow = value_noise(Xn, SLOW_M, 3)
    m = masks_on_texels(t, Pn, Xn, np.asarray(tpl_vid), np.asarray(tpl_pts))
    skin = np.clip(1 - np.maximum.reduce([m["lips"], m["brows"], m["lids"]]), 0, 1)
    face_tile = texels["xs"] < (2 * texels["W"]) // 3
    skin = skin * face_tile
    # heights, metres: pores pit 0.06 mm, cell walls 0.04 mm, slow unevenness 0.15 mm
    height = k * skin * (0.00006 * np.minimum(pores, 0) + 0.00004 * (cells - 0.5) + 0.00015 * slow)
    # curvature: each vertex's Laplacian against its normal on the fitted head (cavities rougher, ridges smoother)
    N = tm.vertex_normals(Pfit, F)
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    acc = np.zeros_like(Pfit)
    cnt = np.zeros(len(Pfit))
    np.add.at(acc, E[:, 0], Pfit[E[:, 1]])
    np.add.at(cnt, E[:, 0], 1)
    lap = acc / np.maximum(cnt[:, None], 1) - Pfit
    curv = (lap * N).sum(1)
    curv = curv / max(float(np.percentile(np.abs(curv[t["skin"]]), 95)), 1e-9)
    ct = np.einsum("ij,ij->i", w, np.clip(curv[F[fi]], -1, 1))
    rough = 0.52 + 0.08 * (cells - 0.5) * k + 0.08 * np.clip(ct, -1, 1) - T_ZONE_SHINE * m["t_zone"] - 0.18 * m["lips"]
    # build R, R1.5: the nostrils' inside is matt (the T-zone's shine reached into them: glossy nostrils in the run)
    nos = nostril_inside(t, Pn, texels, m["nose_base"])
    rough = rough * (1 - nos) + 0.85 * nos
    rough = np.where(face_tile, rough, 0.6)
    return {"height": height, "rough": np.clip(rough, 0.25, 0.85), "skin": skin, "strength": k}


def blend_normals(base: np.ndarray, detail: np.ndarray) -> np.ndarray:
    """Two tangent-space normal maps (uint8, OpenGL convention) combined by the whiteout rule: x and y add, z multiplies."""
    a = base.astype(np.float64) / 127.5 - 1
    b = detail.astype(np.float64) / 127.5 - 1
    n = np.stack([a[..., 0] + b[..., 0], a[..., 1] + b[..., 1], a[..., 2] * b[..., 2]], -1)
    n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9)
    return np.clip(np.round((n + 1) * 127.5), 0, 255).astype(np.uint8)


def height_to_normal(hmap: np.ndarray, metres_per_texel: float) -> np.ndarray:
    gy, gx = np.gradient(hmap)
    n = np.stack([-gx / metres_per_texel, gy / metres_per_texel, np.ones_like(hmap)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return np.clip(np.round((n * 0.5 + 0.5) * 255), 0, 255).astype(np.uint8)
