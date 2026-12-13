"""head.bake's last colour step (build R, R1.3 and R1.4): the lids' edges and the skin the portrait cannot see, settled.

What the first full run showed, traced to head.bake:
  - a thick black ring round both eyes: the portrait's liner and lashes, and the generated model's own painted liner
    where the portrait's weight falls off, both baked onto the lids' edge (the eye-opening mask was grown by only 2.5%);
  - hard-edged pale patches on the temples, behind the ear and down the neck, and the neck's seam: wherever the side
    rule (build F, A2) found hair or shadow and nothing seen near, it laid one flat colour (the portrait's median skin)
    with a hard switch (`side_texels_given_the_face_colour`, about a million texels on the first subject);
  - the hair's colour painted on the bare scalp with a jagged edge: the generated model's hair kept as the scalp's
    colour wherever the portrait does not see it.

Here, after the colour is blended:
  1  base skin   a broad colour field of the face's own skin (what the portrait sees as skin, blurred over SKIN_FIELD_MM
                 with the holes filled), so what the portrait cannot see takes the face's own colour, darker or lighter
                 where the face is, never one flat value
  2  bare scalp  texels whose colour came from the generated model's hair, and the flat fills of the side rule, take the
                 base skin, feathered over EDGE_MM so no edge shows; the head is bare (the hair asset brings any colour
                 under the hair, fading at its own hairline)
  3  lids        within LID_MM of each eye opening's rim, the colour is taken from the skin just beyond (LID_MM to
                 LID_MM + LID_FROM_MM), feathered; liner, lashes and the eye itself never stay on the lid's edge
All in the template's UV sheet, with the texels' own positions for distances. Numbers for each are returned.
"""
from __future__ import annotations

import numpy as np

from . import landmarks as lmk

SKIN_FIELD_MM = 18.0
EDGE_MM = 7.0
LID_MM = 3.0
LID_FROM_MM = 4.0
LIP_MM = 1.5                 # R1.5: the lips' inner edge
LIP_FROM_MM = 3.0
DOWN = 8                       # the broad fields are worked at an eighth of the sheet


def _blur_norm(img: np.ndarray, m: np.ndarray, sigma_px: float):
    """Normalised blur at DOWN-th size: the colour of the masked texels spread smoothly, holes filled."""
    from scipy.ndimage import gaussian_filter, zoom
    H, W = m.shape
    h, w = max(1, H // DOWN), max(1, W // DOWN)
    ms = zoom(m.astype(np.float32), (h / H, w / W), order=1)
    s = max(sigma_px / DOWN, 0.5)
    num = np.stack([gaussian_filter(zoom(img[..., c] * m, (h / H, w / W), order=1), s) for c in range(img.shape[-1])], -1)
    den = gaussian_filter(ms, s)[..., None]
    out = num / np.maximum(den, 1e-6)
    ok = den[..., 0] > 1e-3
    return out, ok


def _up(img: np.ndarray, H: int, W: int):
    from scipy.ndimage import zoom
    h, w = img.shape[:2]
    if img.ndim == 3:
        return np.stack([zoom(img[..., c], (H / h, W / w), order=1)[:H, :W] for c in range(img.shape[2])], -1)
    return zoom(img, (H / h, W / w), order=1)[:H, :W]


FEATHER_MM = 15.0             # R1.4: the portrait's weight falls off over at least this much


def feather_weight(tx: dict, weight: np.ndarray, mm_per_texel: float) -> np.ndarray:
    """The portrait's weight on the skin eased out over FEATHER_MM: never more than its own blur, so wherever it stopped
    on a hard line (the portrait's hair at the face's sides, the edge of what it faces) it now falls off smoothly on the
    seen side. Unchanged where it is whole all round."""
    H, W = tx["H"], tx["W"]
    ys, xs = tx["ys"], tx["xs"]
    img = np.zeros((H, W, 1), np.float32)
    img[ys, xs, 0] = weight
    have = np.zeros((H, W), np.float32)
    have[ys, xs] = 1.0
    b, _ = _blur_norm(img, have, 0.5 * FEATHER_MM / max(mm_per_texel, 1e-6))
    wb = _up(b[..., 0], H, W)[ys, xs]
    wb = np.clip((wb - 0.5) * 2.0 + 0.5, 0, 1)           # the ramp's middle kept at the old edge's inner side
    return np.minimum(weight, wb).astype(np.float32)


LOW_MM = 12.0                # R1.4: the broad band's blur; the portrait's weight eased over about twice this
HIGH_MM = 2.0                # the fine band's weight eased over this


def blend_bands(tx: dict, fill: np.ndarray, pc: np.ndarray, weight: np.ndarray, mm_per_texel: float):
    """The portrait and the rest blended by two bands of detail (Burt and Adelson's idea, two levels): the broad colour
    of each over LOW_MM, blended with a weight eased over twice that, the rest's broad colour first moved to the
    portrait's where they overlap; the fine detail blended with a weight eased over HIGH_MM. No hard mask's edge is left
    in the colour, and the fine detail of each side stays sharp. Returns (col, numbers)."""
    H, W = tx["H"], tx["W"]
    ys, xs = tx["ys"], tx["xs"]
    have = np.zeros((H, W), np.float32)
    have[ys, xs] = 1.0
    sig = LOW_MM / max(mm_per_texel, 1e-6)

    def low(v: np.ndarray, m: np.ndarray):
        img = np.zeros((H, W, v.shape[1]), np.float32)
        img[ys, xs] = v
        mm_ = np.zeros((H, W), np.float32)
        mm_[ys, xs] = m
        b, ok = _blur_norm(img, mm_, sig)
        return _up(b, H, W)[ys, xs]
    seen = (weight > 0.5).astype(np.float32)
    pc_low = low(pc, seen) if seen.sum() > 100 else pc
    fill_low = low(fill, np.ones(len(fill), np.float32))
    over = (weight > 0.3) & (weight < 0.9)
    shift = np.median(pc_low[over] - fill_low[over], 0) if over.sum() > 200 else np.zeros(3)
    fill_low_m = fill_low + shift
    w_low = np.clip(low(weight[:, None], np.ones(len(weight), np.float32))[:, 0], 0, 1)
    w_low = np.minimum(w_low, np.clip(weight * 4.0, 0, 1))          # never more of the portrait than it can give
    wh = weight
    col = (fill_low_m * (1 - w_low[:, None]) + pc_low * w_low[:, None]
           + (fill - fill_low) * (1 - wh[:, None]) + (pc - pc_low) * wh[:, None])
    return col.astype(np.float32), {"bands": [LOW_MM, HIGH_MM], "broad_shift_rgb": [round(float(x), 1) for x in shift]}


def settle(t: dict, P: np.ndarray, tx: dict, col: np.ndarray, weight: np.ndarray, from_hair: np.ndarray,
           flat_filled: np.ndarray, tpl_vid, mm_per_texel: float, mm_per_unit: float, say=None) -> tuple[np.ndarray, dict]:
    """col (n, 3) per texel -> settled col, numbers."""
    from scipy.spatial import cKDTree
    say = say or (lambda m: None)
    H, W = tx["H"], tx["W"]
    ys, xs = tx["ys"], tx["xs"]
    n = len(col)
    nums = {}
    # 1 the base skin: what the portrait sees as skin, spread broadly
    img = np.zeros((H, W, 3), np.float32)
    img[ys, xs] = col
    ref = np.median(col[weight > 0.8], 0) if (weight > 0.8).sum() > 100 else np.median(col, 0)
    skinish = (np.linalg.norm(col - ref, axis=1) < 60) & (weight > 0.5) & ~from_hair
    m = np.zeros((H, W), np.float32)
    m[ys, xs] = skinish
    field, ok = _blur_norm(img, m, SKIN_FIELD_MM / max(mm_per_texel, 1e-6))
    field[~ok] = ref
    field = _up(field, H, W)[ys, xs]
    nums["base_skin_from_texels"] = int(skinish.sum())
    # 2 the bare scalp and the side rule's flat fills take the base skin, feathered
    replace = (from_hair & (weight < 0.5)) | flat_filled
    r_img = np.zeros((H, W), np.float32)
    r_img[ys, xs] = replace
    have = np.zeros((H, W), np.float32)
    have[ys, xs] = 1.0
    a_img, _ = _blur_norm(r_img[..., None], have, EDGE_MM / max(mm_per_texel, 1e-6))
    a = np.clip(_up(a_img[..., 0], H, W)[ys, xs] * 2.0, 0, 1)
    a = np.maximum(a, replace.astype(float))
    a = a * a * (3 - 2 * a)
    col = col * (1 - a[:, None]) + field * a[:, None]
    nums["bare_texels"] = int(replace.sum())
    nums["hair_colour_texels_taken_off"] = int((from_hair & (weight < 0.5)).sum())
    nums["flat_fills_replaced"] = int(flat_filled.sum())
    # 3 the lids' edges from the skin just beyond them; 3b (R1.5) the lips' inner edge from the lip beside it (the
    # mouth bag's dark and the target's painted corners were baked along it: a torn, dark corner, worst shut)
    vid = np.asarray(tpl_vid, np.int64) if tpl_vid is not None else None
    lid_n = lip_n = 0
    X = None
    if vid is not None:
        X = np.zeros((n, 3))
        for a0 in range(0, n, 500000):
            sl = slice(a0, min(n, a0 + 500000))
            X[sl] = np.einsum("ij,ijk->ik", tx["w"][sl], P[t["F"][tx["face"][sl]]])

        def from_beside(rings, band_mm, from_mm):
            rims = []
            for ring in rings:
                v = vid[ring]
                if (v < 0).any():
                    continue
                R = P[v]
                Rn = np.roll(R, -1, 0)
                tt = np.linspace(0, 1, 8)[:, None, None]
                rims.append((R[None] * (1 - tt) + Rn[None] * tt).reshape(-1, 3))
            if not rims:
                return 0
            d = cKDTree(np.concatenate(rims)).query(X)[0] * mm_per_unit
            band = d < band_mm + 0.5
            src = (d > band_mm + 0.5) & (d < band_mm + from_mm)
            if not band.any() or src.sum() < 50:
                return 0
            _, j_ = cKDTree(X[src]).query(X[band], k=min(24, int(src.sum())))
            c_src = col[src][j_].mean(1)
            al = np.clip((band_mm + 0.5 - d[band]) / 1.5, 0, 1)[:, None]
            col[band] = col[band] * (1 - al) + c_src * al
            return int(band.sum())
        lid_n = from_beside([lmk.EYE_L_RING, lmk.EYE_R_RING], LID_MM, LID_FROM_MM)
        lip_n = from_beside([lmk.LIPS_INNER], LIP_MM, LIP_FROM_MM)
    nums["lip_texels_from_beside"] = lip_n
    nums["lid_texels_from_beside"] = lid_n
    # 4 (R1.5) the nostrils' inside dark: the skin's own colour, much darker, toward a deep red-brown
    if vid is not None:
        from .skin import nostril_inside, NOSE_BASE
        Pn = t["P"]
        nb = np.zeros(n)
        pts = np.array([Pn[vid[i]] for i in NOSE_BASE if vid[i] >= 0])
        if len(pts):
            io = float(np.linalg.norm(Pn[vid[263]] - Pn[vid[33]])) if vid[263] >= 0 and vid[33] >= 0 else 0.06
            Xn = np.zeros((n, 3))
            for a0 in range(0, n, 500000):
                sl = slice(a0, min(n, a0 + 500000))
                Xn[sl] = np.einsum("ij,ijk->ik", tx["w"][sl], Pn[t["F"][tx["face"][sl]]])
            dn, _ = cKDTree(pts).query(Xn)
            nb = np.clip(1.5 - dn / (0.05 * io), 0, 1)
            ins = nostril_inside(t, Pn, tx, nb)
            dark = np.array([95.0, 55.0, 48.0])        # a deep warm shade, not black: at 0.85 toward near black the
            col = col * (1 - 0.6 * ins[:, None]) + dark * (0.6 * ins[:, None])   # nostrils read as two holes
            nums["nostril_texels_darkened"] = int((ins > 0.5).sum())
    say(f"head.bake: settled - {nums['bare_texels']} texels bare skin (scalp, side fills), {lid_n} lid texels from the "
        f"skin beside them")
    return col.astype(np.float32), nums
