"""skin.tone (K6): the person's skin tone, measured once, and used by everything that is skin: the head's base layer
now; the neck, the hands and bare body skin through `match` (build 8e's body takes it in whole).

Measured on the portrait with its light taken out (skin.delight): its face skin inside the oval, the features and any
shine left out, the 25th to 85th percentile of its lightness (the sides turning from the light and what shine is left
are not the tone). Kept as plain colour (sRGB, linear and
CIELAB) until build 8b splits it into melanin and blood (K8); every use goes through this module, so that split
changes one place.

    measure(rgb, lm, skin=None) -> {"srgb", "linear", "lab", "spread_lab", "pixels", "from"}
    match(rgb, mask, tone, amount=1.0) -> the picture's skin moved to the tone (its own texture kept)
"""
from __future__ import annotations

import numpy as np

from . import common as C


def measure(rgb, lm, skin=None) -> dict:
    from . import delight as D
    rgb = np.asarray(rgb[..., :3])
    lm = np.asarray(lm, float)
    fw = C.face_width(lm)
    if skin is None:
        skin, _p, _fm, _f = D._skin_and_features(rgb, lm)
    hm = D.highlight_mask(rgb, skin, lm)
    from scipy.ndimage import binary_erosion
    oval = binary_erosion(C.poly_mask(rgb.shape[0], rgb.shape[1], lm[C.FACE_OVAL]), iterations=max(1, int(fw / 25)))
    good = skin & oval & (hm < 0.2)
    # the face's own lit skin: the middle 60% of its lightness (the shaded sides and any shine left out)
    L = C.srgb_to_lab(rgb.astype(np.float64))[..., 0]
    if good.sum() > 500:
        lo, hi = np.percentile(L[good], [25, 85])
        good &= (L >= lo) & (L <= hi)
    pix = [rgb[good]]
    if good.sum() < 500:
        pts = np.asarray(lm)[C.CHEEKS + C.FOREHEAD + C.NOSE_BRIDGE]
        r = max(3, int(fw / 40))
        pix = []
        for p in pts:
            x, y = int(round(p[0])), int(round(p[1]))
            sl = (slice(max(0, y - r), y + r + 1), slice(max(0, x - r), x + r + 1))
            if skin[sl].sum() > 4:
                pix.append(rgb[sl][skin[sl]])
    px = np.concatenate(pix).astype(np.float64)
    lin = C.srgb_to_lin(px)
    med_lin = np.median(lin, 0)
    lab = C.srgb_to_lab(px)
    srgb = C.lin_to_srgb(med_lin)
    return {"srgb": [round(float(x), 1) for x in srgb], "linear": [round(float(x), 5) for x in med_lin],
            "lab": [round(float(x), 2) for x in C.srgb_to_lab(srgb)],
            "spread_lab": [round(float(x), 2) for x in lab.std(0)], "pixels": int(len(px)),
            "from": "the delit portrait's lit face skin (inside the face oval, features and shine left out, the middle of its lightness)",
            "kind": "plain colour (K8 splits it into melanin and blood)"}


def match(rgb, mask, tone: dict, amount: float = 1.0, keep_contrast: float = 1.0) -> np.ndarray:
    """Move the skin under mask (0..1) to the tone: CIELAB, the masked median shifted onto the tone's, the texture's
    spread round it kept (times keep_contrast). Returns float sRGB 0..255."""
    rgb = np.asarray(rgb[..., :3], np.float64)
    m = np.asarray(mask, np.float64)
    lab = C.srgb_to_lab(rgb)
    sel = m > 0.5
    if sel.sum() < 10:
        return rgb
    med = np.median(lab[sel], 0)
    want = np.asarray(tone["lab"], float)
    new = want + (lab - med) * np.array([keep_contrast, 1.0, 1.0])
    out = C.lab_to_srgb(lab + (new - lab) * (amount * m)[..., None])
    return np.clip(out, 0, 255)
