"""Phase 8, build 8c (block B of build F): relief and the shading pictures.

K13 three sizes of relief. Large (folds, lines) stays the head's own normal map (from the target, as head.bake makes
    it). Pores: one small tiling height picture made by rule (a cell pattern: each pore a soft pit at a jittered cell's
    middle, with fine noise between), turned into a tiling normal map the engine lays as its detail layer, scaled by
    region with a mask (finer on the forehead, coarser on the nose and cheeks, none on the lips, lids and brows). The
    pores' spacing is fitted to a patch of the portrait's own cheek where it is sharp enough (the first peak of its
    radially averaged autocorrelation, after the 2025 paper's idea of fitting a few meaningful numbers to the picture's
    own skin), else the rule's default (0.35 mm on the cheek).
K14 wrinkles that move. For each expression shape: where the surface is squeezed (each triangle's area at the shape
    against at rest) and across which way (the triangle's most shortened direction); lines laid across the squeeze
    as height, grouped into six shared sets (brows up, brows down, squint, smile, nose, lips), each one channel of two
    RGB pictures, and the rule (which shapes drive which set, by their weights) written for the engine.
K15 shading by rule. Thickness by a ray inward from each vertex along its normal (how far until it leaves the head):
    light through ears, nostrils and lids follows it; occlusion in folds; roughness by region (forehead and nose
    oilier, cheeks drier, the lips and the lid's wet line their own), with the pores' oil.
"""
from __future__ import annotations

import math

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

PORE_DEFAULT_MM = 0.35
PORE_REGION_SCALE = {"forehead": 0.8, "nose": 1.4, "cheeks": 1.25, "chin": 1.0, "rest": 1.0}
WRINKLE_SETS = {
    "brows_up": ["browInnerUp", "browOuterUp_L", "browOuterUp_R"],
    "brows_down": ["browDown_L", "browDown_R"],
    "squint": ["eyeSquint_L", "eyeSquint_R", "cheekSquint_L", "cheekSquint_R"],
    "smile": ["mouthSmile_L", "mouthSmile_R"],
    "nose": ["noseSneer_L", "noseSneer_R"],
    "lips": ["mouthPucker", "mouthFunnel"],
}
SQUEEZE_MIN = 0.12         # a triangle shrinking by more than this at the shape's full weight carries lines
# build R, R2.2: brought into a living range (the bare head read glossy: forehead 0.42 and nose 0.38 drew as wet skin under
# the kit's light); oilier regions stay a little smoother than the cheeks, lips the smoothest
ROUGH_BY_REGION = {"forehead": 0.52, "nose": 0.48, "cheeks": 0.62, "chin": 0.56, "lips": 0.42, "rest": 0.6}


# ------------------------------------------------------------------------------------------------ K13 pores
def pore_tile(size: int = 512, cell_px: float = 9.0, seed: int = 3) -> np.ndarray:
    """A tiling height picture (0..1): soft pits at jittered cells, fine noise between. Tiles exactly (wraps)."""
    rng = np.random.default_rng(seed)
    n = int(round(size / cell_px))
    cell = size / n
    cy, cx = np.mgrid[0:n, 0:n]
    py = (cy + 0.5 + rng.uniform(-0.35, 0.35, (n, n))) * cell
    px = (cx + 0.5 + rng.uniform(-0.35, 0.35, (n, n))) * cell
    depth = rng.uniform(0.5, 1.0, (n, n))
    rad = cell * rng.uniform(0.18, 0.3, (n, n))
    yy, xx = np.mgrid[0:size, 0:size].astype(float)
    h = np.zeros((size, size))
    for dy in (-size, 0, size):
        for dx in (-size, 0, size):
            for y0, x0, dp, r in zip((py + dy).ravel(), (px + dx).ravel(), depth.ravel(), rad.ravel()):
                if not (-2 * r <= y0 <= size + 2 * r and -2 * r <= x0 <= size + 2 * r):
                    continue
                ys = slice(max(0, int(y0 - 2 * r)), min(size, int(y0 + 2 * r) + 1))
                xs = slice(max(0, int(x0 - 2 * r)), min(size, int(x0 + 2 * r) + 1))
                d2 = (yy[ys, xs] - y0) ** 2 + (xx[ys, xs] - x0) ** 2
                h[ys, xs] -= dp * np.exp(-d2 / (2 * r * r))
    fine = rng.normal(0, 1, (size, size))
    fine = np.real(np.fft.ifft2(np.fft.fft2(fine) * _wrap_gauss(size, 1.2)))
    h = h + 0.15 * fine / max(fine.std(), 1e-9)
    h -= h.min()
    return h / max(h.max(), 1e-9)


def _wrap_gauss(size: int, sigma: float) -> np.ndarray:
    f = np.fft.fftfreq(size)
    fy, fx = np.meshgrid(f, f, indexing="ij")
    return np.exp(-2 * (math.pi * sigma) ** 2 * (fx * fx + fy * fy))


def tile_normal(h: np.ndarray, strength: float = 3.0) -> np.ndarray:
    """A height picture to a tiling tangent-space normal map (uint8 RGB), differences taken across the wrap."""
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * strength
    gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * strength
    n = np.dstack([-gx, -gy, np.ones_like(h)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return np.clip((n * 0.5 + 0.5) * 255, 0, 255).astype(np.uint8)


def pore_spacing_mm(patch: np.ndarray, mm_per_px: float) -> tuple[float, str]:
    """The pores' spacing on a sharp patch of the portrait's cheek: the first peak of the radially averaged
    autocorrelation of its fine detail. Returns (mm, how)."""
    g = np.asarray(patch, float)
    if g.ndim == 3:
        g = g.mean(2)
    if min(g.shape) < 24:
        return PORE_DEFAULT_MM, "the rule's default (the patch is too small)"
    hp = g - ndimage.gaussian_filter(g, 3.0)
    sharp = float(np.std(hp))
    if sharp < 1.0:
        return PORE_DEFAULT_MM, f"the rule's default (the patch is not sharp enough: {sharp:.2f})"
    F = np.fft.fft2(hp - hp.mean())
    ac = np.real(np.fft.ifft2(F * np.conj(F)))
    ac = np.fft.fftshift(ac) / ac.max()
    cy, cx = np.array(ac.shape) // 2
    yy, xx = np.indices(ac.shape)
    r = np.hypot(yy - cy, xx - cx).astype(int)
    prof = ndimage.mean(ac, r, range(0, min(cy, cx)))
    for k in range(2, len(prof) - 1):
        if prof[k] > prof[k - 1] and prof[k] >= prof[k + 1] and prof[k] > 0:
            mm = k * mm_per_px
            if 0.12 <= mm <= 1.2:
                return float(mm), "fitted to the portrait's own cheek"
    return PORE_DEFAULT_MM, "the rule's default (no clear spacing in the portrait)"


def pore_mask(masks: dict) -> np.ndarray:
    """Per texel: the pores' strength (0 on lips, lids, brows) and their scale (in the green channel, 0..255 maps to
    0.5..2 times the tile's own size)."""
    strength = np.clip(1.0 - masks["lips"] - masks["upper_lid"] - masks["lid_margin"] - masks["brows"], 0, 1)
    scale = np.ones_like(strength)
    tot = np.zeros_like(strength)
    for r, s in PORE_REGION_SCALE.items():
        if r in masks:
            scale += (s - 1.0) * masks[r]
            tot += masks[r]
    return np.stack([strength, np.clip((scale - 0.5) / 1.5, 0, 1)], -1)


# ------------------------------------------------------------------------------------------------ K14 wrinkles
def squeeze(P: np.ndarray, F: np.ndarray, delta: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per triangle: how much it shrinks at the shape's full weight (1 - area ratio, 0 when it grows) and the direction
    it is most shortened along (unit, in 3D)."""
    A = P[F]
    B = (P + delta)[F]
    a0 = np.linalg.norm(np.cross(A[:, 1] - A[:, 0], A[:, 2] - A[:, 0]), axis=1)
    a1 = np.linalg.norm(np.cross(B[:, 1] - B[:, 0], B[:, 2] - B[:, 0]), axis=1)
    sq = np.clip(1.0 - a1 / np.maximum(a0, 1e-18), 0, 1)
    best = np.zeros((len(F), 3))
    worst = np.full(len(F), np.inf)
    for i, j in ((0, 1), (1, 2), (2, 0)):
        e0 = A[:, j] - A[:, i]
        r = np.linalg.norm(B[:, j] - B[:, i], axis=1) / np.maximum(np.linalg.norm(e0, axis=1), 1e-18)
        take = r < worst
        worst[take] = r[take]
        best[take] = e0[take] / np.maximum(np.linalg.norm(e0[take], axis=1, keepdims=True), 1e-18)
    return sq, best


def wrinkle_sets(t: dict, P: np.ndarray, shapes: dict, tx: dict, X: np.ndarray, line_mm: float, mm_per_unit: float) -> dict:
    """Per set: a height per texel (0..1), lines across the squeeze where its shapes squeeze the skin. Lines are a
    sine across the shortened direction at `line_mm` spacing, faded by how much the skin shrinks."""
    F = t["F"]
    fi = tx["face"]
    out, drivers = {}, {}
    period_units = line_mm / mm_per_unit
    for name, keys in WRINKLE_SETS.items():
        have = [k for k in keys if k in shapes]
        drivers[name] = have
        if not have:
            out[name] = np.zeros(len(X))
            continue
        sq_all = np.zeros(len(F))
        dir_all = np.zeros((len(F), 3))
        for k in have:
            sq, d = squeeze(P, F, np.asarray(shapes[k]))
            take = sq > sq_all
            sq_all[take] = sq[take]
            dir_all[take] = d[take]
        s = sq_all[fi]
        dv = dir_all[fi]
        phase = (X * dv).sum(1) / period_units * 2 * math.pi
        lines = 0.5 + 0.5 * np.cos(phase)
        out[name] = np.clip((s - SQUEEZE_MIN) / 0.25, 0, 1) * lines ** 3
    return {"heights": out, "drivers": drivers}


# ------------------------------------------------------------------------------------------------ K15 thickness
def thickness(P: np.ndarray, F: np.ndarray, verts: np.ndarray, max_units: float, steps: int = 40) -> np.ndarray:
    """Per vertex in `verts`: how far a ray inward along the vertex's normal travels before it leaves the surface
    (a point is outside when the nearest vertex's normal faces it). Capped at max_units."""
    fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    N = np.zeros_like(P)
    for k in range(3):
        np.add.at(N, F[:, k], fn)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-18)
    if float(((P - P.mean(0)) * N).sum(1).mean()) < 0:      # wound inward: turn the normals out
        N = -N
    tree = cKDTree(P)
    out = np.full(len(verts), max_units)
    alive = np.ones(len(verts), bool)
    first_out = np.zeros(len(verts), bool)
    for s in range(1, steps + 1):
        d = max_units * s / steps
        q = P[verts] - N[verts] * d
        _, j = tree.query(q)
        outside = ((q - P[j]) * N[j]).sum(1) > 0
        # leaving: outside after having been inside, and not just the start (the vertex itself)
        hit = alive & outside & (s > 1) & ~first_out
        out[hit] = d
        alive &= ~hit
        first_out |= (s == 1) & outside
    return out


def roughness(masks: dict, pore_strength: np.ndarray) -> np.ndarray:
    r = np.full(len(next(iter(masks.values()))), ROUGH_BY_REGION["rest"])
    for k, v in ROUGH_BY_REGION.items():
        if k in masks:
            r = r * (1 - masks[k]) + v * masks[k]
    return np.clip(r - 0.04 * pore_strength, 0.4, 0.9)
