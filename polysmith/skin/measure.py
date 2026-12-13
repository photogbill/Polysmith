"""K7: the Skin set's numbers, measured on the pictures the engine is given (the colour sheet) and on the file the
engine loads (the joined figure), before anyone looks.

  real_texture   the share of the skin sheet whose colour is real texture, against a fill: what came at least half
                 from a picture of skin (the portrait, or the CC0 base sheet) over the skin texels; and, beside it,
                 how much fine texture the sheet holds against the base sheet itself (a band-pass of the lightness,
                 a blur of 0.8 texels less one of 2.5, its median local spread over the base's): under 1 is softer
                 than real skin
  banding        bands across the cheeks and the neck: seven parallel rows, then seven columns, of the sheet through a
                 cheek point and a point on the front of the neck; along each the lightness smoothed over 3 texels and
                 a step wherever its slope peaks above 0.7 levels a texel; a band is a step the same way in the same
                 place (within 4 texels) on four or more of the seven lines. Bands per 100 texels of line
  shine_left     where the colour came from the portrait, skin only (within 12 of its median colour, lightness counted
                 half): the share brighter than the skin round it by 14% and paler, or by 28% whatever its colour
  tone           face (round the cheeks), neck (round the front of the neck) and, on the joined figure, the hands and
                 the body's skin just under the collar: each one colour, and the differences (CIE76; 2.3 is just
                 noticeable side by side, 5 plainly)
"""
from __future__ import annotations

import numpy as np

from . import common as C

CHEEK_POINTS = (50, 280, 187, 411)     # the cheekbones and the middle of the cheeks: lines there stay off the nose,
                                       # the lids and the lips, whose own edges are lines, not bands
STEP_SLOPE = 0.7


def vertex_texel(t: dict, tx: dict, v: int):
    """Where vertex v sits on the sheet (x, y in texels), or None."""
    from ..head import bake as hb
    fi = tx["faces"]
    F = t["F"][fi]
    rows, cols = np.nonzero(F == v)
    if not len(rows):
        return None
    uv = t["UV"][t["FT"][fi[rows[0]], cols[0]]]
    a = hb.atlas_uv(uv[None, :])[0]
    return float(a[0] * tx["W"]), float(a[1] * tx["H"])


def neck_vertex(t: dict, tpl_vid) -> int | None:
    """A vertex on the front of the neck, 4 to 6 cm under the chin's landmark, on the template's own shape."""
    P = t["P"]
    chin = tpl_vid[152]
    if chin < 0:
        return None
    c = P[chin]
    cand = np.nonzero(t["skin"] & (np.abs(P[:, 0] - c[0]) < 0.012) & (P[:, 1] < c[1] - 0.04) & (P[:, 1] > c[1] - 0.06))[0]
    if not len(cand):
        return None
    return int(cand[np.argmax(P[cand, 2])])


def _lum(sheet):
    return np.asarray(sheet, np.float64)[..., :3] @ np.array([0.299, 0.587, 0.114])


def real_texture(sheet, mask, real_share: float | None, base_sheet=None) -> dict:
    def spread(img):
        L = _lum(img)
        d = C.blur(L, 0.8) - C.blur(L, 2.5)
        return float(np.median(np.sqrt(C.blur(d * d, 3.0))[np.asarray(mask, bool)]))
    out = {"share": None if real_share is None else round(float(real_share), 4)}
    if base_sheet is not None:
        out["fine_texture_vs_base"] = round(spread(sheet) / max(spread(base_sheet), 1e-6), 3)
    return out


def _run(have_line, centre: int) -> tuple[int, int]:
    """The contiguous stretch of True round index centre."""
    n = len(have_line)
    if not (0 <= centre < n) or not have_line[centre]:
        return centre, centre
    a = centre
    while a > 0 and have_line[a - 1]:
        a -= 1
    b = centre
    while b < n - 1 and have_line[b + 1]:
        b += 1
    return a, b


def banding(sheet, have, centres: dict, half: int) -> dict:
    """Bands: steps of lightness that run on. Seven parallel lines 8 texels apart through each centre, rows and then
    columns, each at most 2*half long; along each the lightness smoothed over 3 texels and a step wherever its slope
    peaks above STEP_SLOPE levels a texel. A band is a step the same way (lighter or darker) found within 4 texels of the
    same place on at least four of the seven lines (pores and freckles do not line up; the edges of a fill's rings do). Bands per 100 texels of
    line."""
    from scipy.ndimage import gaussian_filter1d
    L = _lum(sheet)
    H, W = L.shape
    out = {}
    for name, (cx, cy) in centres.items():
        bands, length = 0, 0
        for axis in ("row", "col"):
            hits, lens = [], []
            for off in range(-24, 25, 8):
                if axis == "row":
                    y = int(round(cy)) + off
                    if not 0 <= y < H:
                        continue
                    line, hl, c = L[y], have[y], int(round(cx))
                else:
                    x = int(round(cx)) + off
                    if not 0 <= x < W:
                        continue
                    line, hl, c = L[:, x], have[:, x], int(round(cy))
                a, b = _run(hl, c)
                a, b = max(a, c - half), min(b, c + half)
                if b - a < 40:
                    continue
                p = gaussian_filter1d(line[a:b + 1], 3.0)
                gs = np.diff(p)
                g = np.abs(gs)
                k = np.nonzero((g[1:-1] > g[:-2]) & (g[1:-1] >= g[2:]) & (g[1:-1] > STEP_SLOPE))[0] + 1
                hits.append(((k + a), np.sign(gs[k])))
                lens.append(b - a)
            if len(hits) < 4:
                continue
            allp = np.concatenate([h[0] for h in hits]) if hits else np.zeros(0, int)
            alls = np.concatenate([h[1] for h in hits]) if hits else np.zeros(0)
            counted = np.zeros(0, int)
            for q, sg in sorted(set(zip(allp.tolist(), alls.tolist()))):
                if len(counted) and np.min(np.abs(counted - q)) <= 4:
                    continue
                n_lines = sum(bool(np.any((np.abs(h[0] - q) <= 4) & (h[1] == sg))) for h in hits)
                if n_lines >= 4:
                    counted = np.r_[counted, q]
            bands += len(counted)
            length += int(np.median(lens))
        out[name] = round(100.0 * bands / max(length, 1), 3)
    return out


def shine_left(sheet, weight, have) -> dict:
    lin = C.srgb_to_lin(np.asarray(sheet, np.float64)[..., :3])
    logl = np.log(np.maximum(lin @ C.LUMA, 1e-5))
    sat = 1 - lin.min(2) / np.maximum(lin.max(2), 1e-5)
    m = have & (np.asarray(weight) > 0.5)
    # skin only: lips, brows and lids are their own colours, not shine
    lab = C.srgb_to_lab(np.asarray(sheet, np.float64)[..., :3])
    if m.sum() > 100:
        med = np.median(lab[m], 0)
        m &= np.linalg.norm((lab - med) * [0.5, 1.0, 1.0], axis=-1) < 12
    if m.sum() < 100:
        return {"share": None, "texels": int(m.sum())}
    H = sheet.shape[0]
    sig = max(3.0, H / 100)
    use = m.copy()
    for _ in range(2):
        mu, _d = C.fast_masked_mean(logl, use, sig)
        use = m & (logl - mu < np.log(1.14))
    mu, _d = C.fast_masked_mean(logl, use, sig)
    su, _d = C.fast_masked_mean(sat, use, sig)
    hl = (logl - mu > np.log(1.14)) & (su - sat > 0.02) | (logl - mu > np.log(1.28))
    return {"share": round(float((hl & m).sum() / m.sum()), 4), "texels": int(m.sum())}


def disc_colour(sheet, have, centre, r: int):
    x, y = int(round(centre[0])), int(round(centre[1]))
    H, W = have.shape
    sl = (slice(max(0, y - r), min(H, y + r + 1)), slice(max(0, x - r), min(W, x + r + 1)))
    m = have[sl]
    if m.sum() < 10:
        return None
    return np.median(np.asarray(sheet, np.float64)[sl][m][:, :3], 0)


def sheet_numbers(t, tx, sheet, have, weight, tpl_vid, real_share=None, base_sheet=None) -> dict:
    """Every number that is measured on a colour sheet alone."""
    W, H = tx["W"], tx["H"]
    face_tile = np.zeros_like(have)
    face_tile[:, : (2 * W) // 3] = True
    cheeks = {f"cheek_{k}": vertex_texel(t, tx, int(tpl_vid[k])) for k in CHEEK_POINTS if tpl_vid[k] >= 0}
    nv = neck_vertex(t, tpl_vid)
    neck = vertex_texel(t, tx, nv) if nv is not None else None
    centres = {k: v for k, v in cheeks.items() if v}
    if neck:
        centres["neck"] = neck
    out = {"real_texture": real_texture(sheet, have & face_tile, real_share, base_sheet),
           "bands_per_100": banding(sheet, have, centres, int(0.05 * H)),
           "shine_left": shine_left(sheet, weight, have) if weight is not None else None}
    r = max(4, int(0.012 * H))
    face_cols = [disc_colour(sheet, have, c, r) for k, c in centres.items() if k.startswith("cheek")]
    face_cols = [c for c in face_cols if c is not None]
    tone = {}
    if face_cols:
        tone["face"] = [round(float(x), 1) for x in np.median(face_cols, 0)]
    if neck:
        nc = disc_colour(sheet, have, neck, r)
        if nc is not None:
            tone["neck"] = [round(float(x), 1) for x in nc]
    if "face" in tone and "neck" in tone:
        tone["face_neck_delta_e"] = round(C.delta_e(tone["face"], tone["neck"]), 2)
    out["tone"] = tone
    out["lines_through"] = {k: [round(v[0]), round(v[1])] for k, v in centres.items()}
    return out


def figure_tone(glb_path, head_meshes=("Head",), collar_y: float | None = None) -> dict:
    """On the joined figure: the hands' skin colour (vertices within 6 cm of each hand joint, beyond the wrist), the
    body's skin just under the collar, and the head's neck just above it, each from its own texture."""
    from ..geom.meshio import Glb
    from ..head import render
    g = Glb.load(glb_path)
    j = g.j
    world = g.world_matrices()
    names = {i: n.get("name", "") for i, n in enumerate(j.get("nodes", []))}

    def joint(*keys):
        for i, nm in names.items():
            low = nm.lower()
            if any(low.endswith(k) for k in keys):
                return world[i][:3, 3]
        return None
    res = {}
    # each mesh node's vertices with its own texture
    parts = []
    for i, n in enumerate(j.get("nodes", [])):
        if "mesh" not in n:
            continue
        mname = n.get("name", "") or j["meshes"][n["mesh"]].get("name", "")
        for prim in j["meshes"][n["mesh"]].get("primitives", []):
            at = prim.get("attributes", {})
            if "POSITION" not in at or "TEXCOORD_0" not in at or prim.get("material") is None:
                continue
            mat = j["materials"][prim["material"]]
            try:
                img = g.texture_image(mat, "baseColorTexture")
            except Exception:  # noqa: BLE001
                img = None
            if img is None:
                continue
            P = g.accessor(at["POSITION"]).astype(np.float64)
            if "skin" not in n:
                M = world[i]
                P = (np.c_[P, np.ones(len(P))] @ M.T)[:, :3]
            uv = g.accessor(at["TEXCOORD_0"]).astype(np.float64)
            parts.append({"mesh": mname, "head": any(mname.startswith(h) for h in head_meshes), "P": P, "UV": uv,
                          "img": np.asarray(img.convert("RGB")), "material": mat.get("name", "")})

    def colour_near(centre, radius, want_head, extra=None):
        cols = []
        for p in parts:
            if p["head"] != want_head:
                continue
            sel = np.linalg.norm(p["P"] - centre, axis=1) < radius
            if extra is not None:
                sel &= extra(p["P"])
            if sel.sum() < 5:
                continue
            cols.append(render.sample(p["img"], p["UV"][sel, 0], p["UV"][sel, 1])[:, :3])
        if not cols:
            return None
        c = np.concatenate(cols)
        lab = C.srgb_to_lab(c)
        keep = np.abs(lab[:, 0] - np.median(lab[:, 0])) < 15          # skin, not a ring or a nail's shine
        return np.median(c[keep], 0) if keep.sum() > 5 else np.median(c, 0)
    for side, a_keys, b_keys in (("left", ("lefthand", "hand_l", "l_hand"), ("lefthandmiddle1",)),
                                 ("right", ("righthand", "hand_r", "r_hand"), ("righthandmiddle1",))):
        jp, jm = joint(*a_keys), joint(*b_keys)
        if jp is not None:
            centre = jp if jm is None else (jp + jm) / 2          # the back of the hand, not the wrist
            c = colour_near(centre, 0.05, False)
            if c is not None:
                res[f"hand_{side}"] = [round(float(x), 1) for x in c]
    if collar_y is not None:
        neckj = joint("neck")
        cx = neckj if neckj is not None else np.array([0.0, collar_y, 0.0])
        ring = lambda lo, hi: (lambda P: (P[:, 1] > lo) & (P[:, 1] < hi)
                               & (np.hypot(P[:, 0] - cx[0], P[:, 2] - cx[2]) < 0.12))
        below = colour_near(np.array([cx[0], collar_y, cx[2]]), 0.2, False, ring(collar_y - 0.06, collar_y))
        above = colour_near(np.array([cx[0], collar_y, cx[2]]), 0.2, True, ring(collar_y, collar_y + 0.04))
        if above is not None:
            res["head_neck_over_collar"] = [round(float(x), 1) for x in above]
        if below is not None:
            res["body_under_collar"] = [round(float(x), 1) for x in below]
            if above is not None:
                de = C.delta_e(below, above)
                res["join_delta_e"] = round(de, 2)
                res["under_collar_is"] = "skin" if de < 15 else "not skin (clothes or a yoke): the join meets them"
    return res
