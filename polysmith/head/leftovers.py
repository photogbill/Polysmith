"""Build F, blocks A2 and A3: nothing of the likeness target left on the head; whole brows.

A2. The engine's stills showed a dark glossy lump at one ear. Found (Polysmith's renderer on the gate's own file): the
generated target's hair, hanging over that ear and down the side of the neck, was baked onto the template's skin as
colour (head.bake's fill takes the target's texture where the portrait cannot see, and its seam rule carries skin only
into skin-coloured texels, so hair stays hair), and the wrap pulled the skin round the ear's root and behind the jaw out
toward the hanging locks. Two numbers, each failing by name:

- `geometry`: skin vertices at the ears, the jaw behind the cheek and the neck further than GEOM_MM outside the
  template's own fitted surface (head.fit's aligned template, before the wrap) and not within reach of a landmark the
  fit was pulled to;
- `colour`: texels of the skin sheet on the ears and the neck whose colour is the hair's or far from the skin tone
  (CIE76 over COLOUR_DE from the tone K6 measured), as a share of those texels.

A3. The torn outline round the brows is where the bake's portrait weight runs out across a brow: the portrait's brow
hairs blend into the target's own brows and base along a ragged line. `torn` counts sharp lightness steps on closed
rings round each brow (2 to 7 mm outside it) per 100 texels of ring; the fix in head.bake keeps each brow and its ring
whole from one source (`brow_zone`).
"""
from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree

GEOM_MM = 6.0
COLOUR_DE = 25.0
COLOUR_SHARE = 0.03          # of the ear and neck texels
TORN_PER_100 = 1.5           # sharp steps per 100 texels of ring round a brow
TORN_STEP_L = 14.0           # a sharp step: lightness (CIELAB L) changing this much within two texels
LANDMARK_REACH_IO = 0.12     # a vertex this near (in eye distances) to a landmark the fit used is explained by it
BROW_R = (70, 63, 105, 66, 107, 55, 65, 52, 53, 46)          # MediaPipe: its right brow
BROW_L = (300, 293, 334, 296, 336, 285, 295, 282, 283, 276)  # its left
BROW_RING_MM = (2.0, 7.0)


def _lab(rgb: np.ndarray) -> np.ndarray:
    c = np.asarray(rgb, float) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = c @ M.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def regions(t: dict, tpl_pts: np.ndarray, tpl_vid: np.ndarray) -> dict:
    """Template vertex masks (on the template's own neutral, so the same vertices on every head): `ears` (head.fit's
    own, grown by 0.08 of the eye distance round its root), `jaw` (below the mouth's corners, further out than them,
    behind the cheek), `neck` (below the chin), each held to the skin."""
    from . import fit, landmarks as lmk
    P = t["P"]
    skin = np.zeros(len(P), bool)
    skin[t["skin"]] = True
    io = lmk.interocular(tpl_pts)
    ears = fit.template_masks(t, tpl_pts, tpl_vid)["ears"]
    if ears.any():
        d = cKDTree(P[ears]).query(P)[0]
        ears = d < 0.08 * io
    mL, mR = tpl_pts[291], tpl_pts[61]
    chin = tpl_pts[152]
    cx = (mL[0] + mR[0]) / 2
    my = (mL[1] + mR[1]) / 2
    jaw = (P[:, 1] < my) & (P[:, 1] > chin[1] - 0.1 * io) & (np.abs(P[:, 0] - cx) > abs(mL[0] - mR[0]) / 2 + 0.35 * io) & \
          (P[:, 2] < mL[2] - 0.25 * io)
    neck = P[:, 1] < chin[1] - 0.1 * io
    return {"ears": ears & skin, "jaw": jaw & skin & ~ears, "neck": neck & skin & ~ears, "io_template": io}


def _vertex_normals(P: np.ndarray, F: np.ndarray) -> np.ndarray:
    fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    N = np.zeros_like(P)
    for k in range(3):
        np.add.at(N, F[:, k], fn)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


def _similarity(A: np.ndarray, B: np.ndarray):
    ma, mb = A.mean(0), B.mean(0)
    U, S_, Vt = np.linalg.svd((A - ma).T @ (B - mb))
    D = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))])
    Rm = (U @ D @ Vt).T
    sc = float((S_ * np.diag(D)).sum() / max(((A - ma) ** 2).sum(), 1e-18))
    return lambda X: (X - ma) @ Rm.T * sc + mb


def geometry(t: dict, P: np.ndarray, P_aligned: np.ndarray, reg: dict, mm_per_unit: float,
             used_landmark_vertices: np.ndarray | None = None) -> dict:
    """A2's shape number: skin vertices at each ear (and the jaw behind the cheek) further than GEOM_MM outside the
    template's own fitted surface. That surface is head.fit's aligned template brought onto this head by a similarity
    fitted on the skin round each region (a band from a fifth to half an eye distance round it): the identity shapes,
    the wrap and the skull's draw-in move a head's sides by centimetres, which is the likeness; what is measured is the
    shape the region took that its surroundings did not. (One similarity over the whole skin was tried first: it
    failed both ears, the clean one too.) The neck below the jaw is left to the join, which rebuilds it."""
    io_units = reg["io_template"] * (float(np.median(np.linalg.norm(P_aligned[t["skin"]] - P_aligned[t["skin"]].mean(0), axis=1))) /
                                     float(np.median(np.linalg.norm(t["P"][t["skin"]] - t["P"][t["skin"]].mean(0), axis=1))))
    explained = np.zeros(len(P), bool)
    if used_landmark_vertices is not None and len(used_landmark_vertices):
        dd = cKDTree(P_aligned[np.asarray(used_landmark_vertices, int)]).query(P_aligned)[0]
        explained = dd < LANDMARK_REACH_IO * io_units
    skin = np.zeros(len(P), bool)
    skin[t["skin"]] = True
    d_mm = np.zeros(len(P))
    out = {"limit_mm": GEOM_MM}
    fails = []
    sides = {"ear (its right)": reg["ears"] & (t["P"][:, 0] < 0), "ear (its left)": reg["ears"] & (t["P"][:, 0] > 0),
             "jaw": reg["jaw"]}
    for name, m0 in sides.items():
        if m0.sum() < 10:
            continue
        dist = cKDTree(P_aligned[m0]).query(P_aligned)[0]
        band = skin & ~m0 & (dist > 0.2 * io_units) & (dist < 0.5 * io_units) & ~reg["neck"]
        if band.sum() < 20:
            band = skin & ~m0
        S = _similarity(P_aligned[band], P[band])
        Q = S(P_aligned)
        N = _vertex_normals(Q, t["F"])
        dm = ((P - Q) * N).sum(1) * mm_per_unit
        d_mm[m0] = dm[m0]
        m = m0 & ~explained
        over = m & (dm > GEOM_MM)
        out[name] = {"vertices": int(m.sum()), "outside_over_limit": int(over.sum()),
                     "most_outside_mm": round(float(dm[m].max()), 2) if m.any() else 0.0,
                     "p99_outside_mm": round(float(np.percentile(dm[m], 99)), 2) if m.any() else 0.0}
        if over.any():
            fails.append(f"target left on the head: {int(over.sum())} skin vertices at the {name} stand more than "
                         f"{GEOM_MM:g} mm outside the template's own surface (most {out[name]['most_outside_mm']:.1f} mm)")
    out["fails"] = fails
    out["_d_mm"] = d_mm
    return out


def sheet_points(t: dict, W: int, H: int, P: np.ndarray):
    """The 3D point and the template face under every texel of the skin sheet (head.bake's own map)."""
    from . import bake as hb
    tx = hb.texel_map(t, W, H)
    X = np.einsum("ij,ijk->ik", tx["w"], P[t["F"][tx["face"]]])
    return tx, X


def colour(t: dict, sheet: np.ndarray, reg: dict, tone_lab, hair_lab=None, tx=None) -> dict:
    """A2's colour number: on the ears and neck, texels the hair's colour or far from the skin tone."""
    from . import bake as hb
    H, W = sheet.shape[:2]
    if tx is None:
        tx = hb.texel_map(t, W, H)
    w = tx["w"]
    Fv = t["F"][tx["face"]]
    out = {"limit_de": COLOUR_DE, "limit_share": COLOUR_SHARE}
    fails = []
    lab = _lab(sheet[tx["ys"], tx["xs"]])
    tone = np.asarray(tone_lab, float)
    for name in ("ears", "neck"):
        on = (w * reg[name][Fv]).sum(1) > 0.5
        if on.sum() < 50:
            out[name] = {"texels": int(on.sum())}
            continue
        de = np.linalg.norm(lab[on] - tone, axis=1)
        bad = de > COLOUR_DE
        if hair_lab is not None:
            bad |= np.linalg.norm(lab[on] - np.asarray(hair_lab, float), axis=1) < 12.0
        share = float(bad.mean())
        out[name] = {"texels": int(on.sum()), "off_tone_share": round(share, 4), "median_de": round(float(np.median(de)), 2)}
        if share > COLOUR_SHARE:
            fails.append(f"target left on the head: {share:.0%} of the {name}' skin sheet is hair-coloured or far from "
                         f"the skin tone (limit {COLOUR_SHARE:.0%})")
    out["fails"] = fails
    return out


def brow_zone(X: np.ndarray, P: np.ndarray, tpl_vid: np.ndarray, mm_per_unit: float, grow_mm: float):
    """Per point of X: its distance (real mm) to the nearest brow, along the brow's line (its landmarks, densely
    joined), and which brow (0 its right, 1 its left, -1 none)."""
    dist = np.full(len(X), np.inf)
    which = np.full(len(X), -1)
    for k, brow in enumerate((BROW_R, BROW_L)):
        ids = [tpl_vid[i] for i in brow if tpl_vid[i] >= 0]
        if len(ids) < 4:
            continue
        Q = P[ids]
        # the brow's two lines (upper and lower edges), each run joined densely
        seg = []
        half = len(Q) // 2
        for run in (Q[:half], Q[half:]):
            for a, b in zip(run[:-1], run[1:]):
                seg.append(a[None] + np.linspace(0, 1, 12)[:, None] * (b - a)[None])
        S = np.concatenate(seg + [Q])
        d = cKDTree(S).query(X)[0] * mm_per_unit
        # inside the brow (between its two lines) counts as 0
        inside = cKDTree(Q).query(X)[0] * mm_per_unit < np.linalg.norm(Q[:half].mean(0) - Q[half:].mean(0)) * mm_per_unit * 0.6
        d = np.where(inside, 0.0, d)
        better = d < dist
        dist[better] = d[better]
        which[better] = k
    return dist, which


def torn(t: dict, sheet: np.ndarray, P: np.ndarray, tpl_vid: np.ndarray, mm_per_unit: float, tx=None) -> dict:
    """A3: sharp lightness steps on rings round each brow (BROW_RING_MM outside it), per 100 texels of ring. Measured
    texel by texel along each ring's texels sorted by their angle round the brow's middle."""
    from . import bake as hb
    H, W = sheet.shape[:2]
    if tx is None:
        tx = hb.texel_map(t, W, H)
    X = np.einsum("ij,ijk->ik", tx["w"], P[t["F"][tx["face"]]])
    dist, which = brow_zone(X, P, tpl_vid, mm_per_unit, BROW_RING_MM[1])
    L = _lab(sheet[tx["ys"], tx["xs"]])[:, 0]
    out = {"limit_per_100": TORN_PER_100, "step_l": TORN_STEP_L}
    fails = []
    for k, name in ((0, "right"), (1, "left")):
        ring = (which == k) & (dist >= BROW_RING_MM[0]) & (dist <= BROW_RING_MM[1])
        if ring.sum() < 100:
            out[name] = {"texels": int(ring.sum())}
            continue
        # neighbours on the sheet: texels of the ring next to each other (4-neighbourhood), lightness step between them
        idx = -np.ones((H, W), np.int64)
        idx[tx["ys"][ring], tx["xs"][ring]] = np.nonzero(ring)[0]
        steps, pairs = 0, 0
        ys, xs = tx["ys"][ring], tx["xs"][ring]
        for dy, dx in ((0, 1), (1, 0), (0, 2), (2, 0)):
            y2, x2 = ys + dy, xs + dx
            okp = (y2 < H) & (x2 < W)
            j = np.full(len(ys), -1)
            j[okp] = idx[y2[okp], x2[okp]]
            have = j >= 0
            i0 = np.nonzero(ring)[0][have]
            dl = np.abs(L[i0] - L[j[have]])
            pairs += int(have.sum())
            steps += int((dl > TORN_STEP_L).sum())
        per100 = 100.0 * steps / max(pairs, 1)
        out[name] = {"texels": int(ring.sum()), "steps_per_100": round(per100, 3)}
        if per100 > TORN_PER_100:
            fails.append(f"torn edge round the {name} brow: {per100:.1f} sharp steps per 100 texels of its ring "
                         f"(limit {TORN_PER_100:g})")
    out["fails"] = fails
    return out


TORN_TILT_STEP_DEG = 14.0    # a sharp step in the relief: neighbouring texels' normals this far apart


def torn_relief(t: dict, normal_sheet: np.ndarray, P: np.ndarray, tpl_vid: np.ndarray, mm_per_unit: float, tx=None) -> dict:
    """A3 on the relief: the torn outline in the engine's stills is a ridge in the normal map along the edge of the
    mask the bake cuts the target's relief with (the target's brows read as hair, where no relief is taken), so the
    relief steps from something to nothing along a ragged line. Counted as sharp steps between neighbouring texels'
    normals (TORN_TILT_STEP_DEG) on the rings round each brow, per 100 texel pairs."""
    from . import bake as hb
    H, W = normal_sheet.shape[:2]
    if tx is None:
        tx = hb.texel_map(t, W, H)
    X = np.einsum("ij,ijk->ik", tx["w"], P[t["F"][tx["face"]]])
    dist, which = brow_zone(X, P, tpl_vid, mm_per_unit, BROW_RING_MM[1])
    n = normal_sheet[tx["ys"], tx["xs"]].astype(float) / 127.5 - 1.0
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    cos_lim = np.cos(np.radians(TORN_TILT_STEP_DEG))
    out = {"limit_per_100": TORN_PER_100, "step_deg": TORN_TILT_STEP_DEG}
    fails = []
    for k, name in ((0, "right"), (1, "left")):
        ring = (which == k) & (dist <= BROW_RING_MM[1])
        if ring.sum() < 100:
            out[name] = {"texels": int(ring.sum())}
            continue
        idx = -np.ones((H, W), np.int64)
        rid = np.nonzero(ring)[0]
        idx[tx["ys"][ring], tx["xs"][ring]] = rid
        ys, xs = tx["ys"][ring], tx["xs"][ring]
        steps = pairs = 0
        for dy, dx in ((0, 1), (1, 0)):
            y2, x2 = ys + dy, xs + dx
            okp = (y2 < H) & (x2 < W)
            j = np.full(len(ys), -1)
            j[okp] = idx[y2[okp], x2[okp]]
            have = j >= 0
            c = (n[rid[have]] * n[j[have]]).sum(1)
            pairs += int(have.sum())
            steps += int((c < cos_lim).sum())
        per100 = 100.0 * steps / max(pairs, 1)
        out[name] = {"texels": int(ring.sum()), "steps_per_100": round(per100, 3)}
        if per100 > TORN_PER_100:
            fails.append(f"torn edge round the {name} brow (relief): {per100:.1f} sharp steps per 100 texels of its ring "
                         f"(limit {TORN_PER_100:g})")
    out["fails"] = fails
    return out


def feather_mask(mask_sheet: np.ndarray, have: np.ndarray, sigma_px: float) -> np.ndarray:
    """A 0..1 mask on a sheet softened over sigma_px texels within the sheet's islands (what is outside them is not
    counted): the relief fades out over a few millimetres instead of stopping on a ragged line."""
    from scipy.ndimage import gaussian_filter
    m = gaussian_filter(mask_sheet.astype(np.float32) * have, sigma_px)
    w = gaussian_filter(have.astype(np.float32), sigma_px)
    out = np.where(w > 1e-4, m / np.maximum(w, 1e-4), 0.0)
    # only ever lowered: a texel the mask kept out stays out at its middle, its edge eased
    return np.clip(np.minimum(out * 1.0, 1.0), 0.0, 1.0) * have
