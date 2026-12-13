"""Build R, block R2: the Skin set's own reads on the engine's stills, beside block R0's shared ones
(polysmith/look/picture.py for black and clipped white, which this calls and never copies).

    ear_glow(img)        R2.4: light through the ear lit from behind is a glow that follows thickness, not a line: the
                         share of the lit skin whose redness stands well above its own neighbourhood's (thin bright
                         red strokes) fails over a small share.
    near_white(img, m)   R0.6's near-white for skin (polysmith/look/texels.py counts only exact fill colours): the
                         share of the subject whose darkest channel is at or above 235 and whose spread across
                         channels is under 18 (white or grey-white, not a pale skin with colour in it).
    tone_pair(img)       one tone, face to hand: the hand_beside_face still is two halves (the face left, the back of
                         the hand right); each half's lit skin (no black, no clipped white, warm: red over blue) has its
                         median taken in CIELAB and the two are compared (CIE76).

Every number is logged; nothing here knows a subject or assumes a light skin (warmth is red over blue, which holds for
every skin tone; lightness is never a gate except at white and black).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .. import log

LOG = log.get("polysmith.skin.look")

EAR = {"ridge": 20.0, "reach_px": 12, "lit_red": 60, "share": 0.005}
NEAR_WHITE = {"level": 235, "spread": 18, "share": 0.02}
TONE = {"de": 6.0}


def _rgb(img) -> np.ndarray:
    from ..look import picture
    return picture.load_rgb(img).astype(np.int32)


def _box(x: np.ndarray, r: int) -> np.ndarray:
    c = np.cumsum(np.cumsum(np.pad(x, ((r + 1, r), (r + 1, r)), mode="edge"), 0), 1)
    return (c[2 * r + 1:, 2 * r + 1:] - c[:-2 * r - 1, 2 * r + 1:] - c[2 * r + 1:, :-2 * r - 1]
            + c[:-2 * r - 1, :-2 * r - 1]) / float((2 * r + 1) ** 2)


def ear_glow(img, name: str = "", limits: dict | None = None) -> dict:
    """Light through the ear as a glow, not a line: redness (red over the mean of green and blue) against its own
    neighbourhood (a box `reach_px` each way); a ridge is redness standing more than `ridge` levels above it, a thin
    bright red stroke. The share of the lit subject in ridges fails over `share`."""
    L = {**EAR, **(limits or {})}
    name = name or (Path(img).stem if isinstance(img, (str, Path)) else "ear_backlit")
    a = _rgb(img).astype(float)
    h, w = a.shape[:2]
    if w >= 1200:
        # a whole Skin set still: the ear is framed in its middle (the set's camera is on the ear's own point)
        a = a[int(h * 0.25):int(h * 0.9), int(w * 0.35):int(w * 0.65)]
    red = a[..., 0] - 0.5 * (a[..., 1] + a[..., 2])
    hp = red - _box(red, int(L["reach_px"]))
    lit = a[..., 0] >= L["lit_red"]
    n = int(lit.sum())
    out = {"name": name, "lit_px": n, "fails": [], "says": []}
    if n < 1000:
        out["ridge_share"] = None
        out["says"].append(f"{name}: too little lit to judge the light through the ear ({n} pixels)")
        return out
    share = float(((hp > L["ridge"]) & lit).sum() / n)
    out["ridge_share"] = round(share, 5)
    out["redness_p99"] = round(float(np.percentile(red[lit], 99)), 1)
    if share > L["share"]:
        out["fails"].append(f"{name}: the light through the ear draws as hard red lines: {share:.2%} of the lit skin "
                            f"stands over {L['ridge']:.0f} levels redder than the skin round it (limit {L['share']:.1%})")
    LOG.info("ear glow %s: lit %d px, ridge share %.5f, redness p99 %s", name, n, share, out["redness_p99"])
    return out


def near_white(img, mask=None, name: str = "", limits: dict | None = None) -> dict:
    L = {**NEAR_WHITE, **(limits or {})}
    a = _rgb(img)
    if mask is None:
        from ..look import picture
        mask, _how = picture.subject_mask(a.astype(np.uint8))
    px = a[mask]
    if not len(px):
        return {"name": name, "share": None, "fails": []}
    nw = (px.min(1) >= L["level"]) & ((px.max(1) - px.min(1)) < L["spread"])
    share = float(nw.mean())
    out = {"name": name, "share": round(share, 4), "fails": []}
    if share > L["share"]:
        out["fails"].append(f"{name}: {share:.1%} of the skin is near white (limit {L['share']:.0%})")
    LOG.info("near white %s: %.4f", name, share)
    return out


def _lab(rgb):
    from .common import srgb_to_lab
    return srgb_to_lab(np.clip(rgb, 0, 255).astype(np.uint8)[None])[0]


def _skin_median(half: np.ndarray):
    from ..look import picture
    m, _h = picture.subject_mask(half.astype(np.uint8))
    px = half[m]
    ok = (px.max(1) > 40) & (px.min(1) < 245) & (px[:, 0] > px[:, 2] + 8)
    if ok.sum() < 500:
        return None, int(ok.sum())
    return np.median(px[ok], 0), int(ok.sum())


def tone_pair(img, name: str = "", limits: dict | None = None) -> dict:
    L = {**TONE, **(limits or {})}
    name = name or (Path(img).stem if isinstance(img, (str, Path)) else "hand_beside_face")
    a = _rgb(img)
    w = a.shape[1] // 2
    f, nf = _skin_median(a[:, :w])
    h, nh = _skin_median(a[:, w:])
    out = {"name": name, "face_px": nf, "hand_px": nh, "fails": [], "says": []}
    if f is None or h is None:
        out["says"].append(f"{name}: too little lit skin in one half to compare tones")
        return out
    de = float(np.linalg.norm(_lab(f[None]) - _lab(h[None])))
    out.update({"face_rgb": [round(float(x), 1) for x in f], "hand_rgb": [round(float(x), 1) for x in h],
                "delta_e": round(de, 2)})
    if de > L["de"]:
        out["fails"].append(f"{name}: face and hand differ in tone by {de:.1f} CIE76 under the same light "
                            f"(limit {L['de']})")
    LOG.info("tone pair %s: face %s hand %s dE %.2f", name, out.get("face_rgb"), out.get("hand_rgb"), de)
    return out
