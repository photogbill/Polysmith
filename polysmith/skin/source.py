"""skin.source (K2): a portrait measured against the start picture (docs/START_PICTURE.md, "A head's skin"): flat,
soft, frontal light; matte skin; hair off the face and the neck; eyes open; mouth shut; the face square to the camera.

Every number is measured on the portrait as given, from its own 478 points, and said against a limit. Nothing is
refused: a portrait that misses a limit still runs, and skin.delight and the gate's numbers say what it cost.

    measure(rgb, lm) -> {"numbers": {...}, "checks": [{"name", "value", "limit", "ok", "says"}], "ok": bool}
"""
from __future__ import annotations

import numpy as np

from . import common as C
from . import delight as D

LIMITS = {
    "shine_share": 0.04,            # of the skin, highlights (brighter and paler than the skin round them)
    "hard_shadow_share": 0.02,      # of the skin, in cast shadows with a sharp edge
    "light_side_ratio": 1.4,        # the brighter cheek over the darker (their middles and cheekbones), in linear light
    "broad_light_spread": 0.12,     # head.delight's measure of the broad light across the skin (log brightness)
    "skin_showing_min": 0.80,       # of the face oval and the neck below it, skin that shows
    "hair_over_face_max": 0.04,     # of the face oval (features left out), hair over it
    "eye_open_min": 0.18,           # each eye's opening, height over width
    "mouth_open_max": 0.06,         # the lips' gap over the mouth's width
    "turn_max": 0.06,               # how far the nose sits off the middle of the eyes, over the eyes' span
    "tilt_max_deg": 3.0,            # the eye line's slope
}


def _eye_ratio(lm, up, lo, a, b):
    return float(np.linalg.norm(lm[up] - lm[lo]) / max(np.linalg.norm(lm[a] - lm[b]), 1e-6))


def measure(rgb, lm) -> dict:
    from ..head import delight as hd
    rgb = np.asarray(rgb[..., :3])
    lm = np.asarray(lm, float)
    h, w = rgb.shape[:2]
    fw = C.face_width(lm)
    from scipy.ndimage import binary_dilation
    skin, parts, fm, _feat = D._skin_and_features(rgb, lm)      # the same skin skin.delight measures
    n = {}
    n.update(D.shine(rgb, skin, lm))
    se = D.shadow_edges(rgb, skin, lm)
    n["hard_shadow_share"] = se["shadow_share"]
    n["hard_edge_share"] = se["hard_edge_share"]
    lin = C.srgb_to_lin(rgb)
    lum = lin @ C.LUMA
    cl = C.sample_points(lum[..., None], lm[[205, 50]], 6)
    cr = C.sample_points(lum[..., None], lm[[425, 280]], 6)
    if len(cl) and len(cr):
        a, b = float(np.median(cl)), float(np.median(cr))
        n["light_side_ratio"] = round(max(a, b) / max(min(a, b), 1e-5), 3)
    logl = np.log(np.maximum(lum, 1e-4))
    msk = skin.astype(float)
    low, _d = C.fast_masked_mean(logl, msk, max(4.0, fw / 4))
    n["broad_light_spread"] = round(float(np.std(low[skin])), 4) if skin.any() else None
    region = parts["region"]
    n["skin_showing"] = round(float((parts["skin"] | (fm["features"] & region)).sum() / max(region.sum(), 1)), 4)
    oval_bare = fm["oval"] & ~binary_dilation(fm["features"], iterations=max(1, int(0.02 * fw)))
    dark = rgb.mean(2) < 0.55 * float(np.median(rgb[skin].mean(1))) if skin.any() else np.zeros((h, w), bool)
    n["hair_over_face"] = round(float((oval_bare & ~parts["skin"] & dark).sum() / max(oval_bare.sum(), 1)), 4)
    n["eye_open_R"] = round(_eye_ratio(lm, 159, 145, 33, 133), 3)
    n["eye_open_L"] = round(_eye_ratio(lm, 386, 374, 263, 362), 3)
    n["mouth_open"] = round(float(np.linalg.norm(lm[13] - lm[14]) / max(np.linalg.norm(lm[61] - lm[291]), 1e-6)), 3)
    eyes_mid = (lm[33] + lm[263]) / 2
    span = float(np.linalg.norm(lm[33] - lm[263]))
    n["turn"] = round(float(abs(lm[1][0] - eyes_mid[0]) / max(span, 1e-6)), 3)
    v = lm[263] - lm[33]
    n["tilt_deg"] = round(float(abs(np.degrees(np.arctan2(v[1], v[0])))), 2)
    n["face_width_px"] = round(fw, 1)
    n["picture"] = [int(w), int(h)]
    checks = []

    def chk(name, value, limit, ok, says):
        checks.append({"name": name, "value": value, "limit": limit, "ok": bool(ok), "says": "" if ok else says})
    chk("shine", n["shine_share"], LIMITS["shine_share"], n["shine_share"] <= LIMITS["shine_share"],
        "shine on the skin: skin.delight fills it; a matte face (powder, soft light) gives cleaner skin")
    chk("hard shadows", n["hard_shadow_share"], LIMITS["hard_shadow_share"], n["hard_shadow_share"] <= LIMITS["hard_shadow_share"],
        "cast shadows with hard edges: skin.delight lifts them; a soft frontal light gives cleaner skin")
    if "light_side_ratio" in n:
        chk("light from one side", n["light_side_ratio"], LIMITS["light_side_ratio"],
            n["light_side_ratio"] <= LIMITS["light_side_ratio"], "one cheek is lit more than the other: the light is not frontal")
    if n["broad_light_spread"] is not None:
        chk("broad light", n["broad_light_spread"], LIMITS["broad_light_spread"],
            n["broad_light_spread"] <= LIMITS["broad_light_spread"], "the light across the face is uneven: not flat")
    chk("skin showing", n["skin_showing"], LIMITS["skin_showing_min"], n["skin_showing"] >= LIMITS["skin_showing_min"],
        "too little of the face and neck shows as skin (hair, a collar, a hand): the base layer stands in there")
    chk("hair over the face", n["hair_over_face"], LIMITS["hair_over_face_max"], n["hair_over_face"] <= LIMITS["hair_over_face_max"],
        "hair lies over the face: those parts take the base layer")
    chk("eyes open", min(n["eye_open_R"], n["eye_open_L"]), LIMITS["eye_open_min"],
        min(n["eye_open_R"], n["eye_open_L"]) >= LIMITS["eye_open_min"], "an eye is nearly shut: its lid is painted shut")
    chk("mouth shut", n["mouth_open"], LIMITS["mouth_open_max"], n["mouth_open"] <= LIMITS["mouth_open_max"],
        "the mouth is open: teeth or the inside are painted on the lips")
    chk("square to the camera", n["turn"], LIMITS["turn_max"], n["turn"] <= LIMITS["turn_max"],
        "the face is turned: its far side is seen at a slant and comes out stretched")
    chk("level", n["tilt_deg"], LIMITS["tilt_max_deg"], n["tilt_deg"] <= LIMITS["tilt_max_deg"], "the head is tilted")
    return {"numbers": n, "checks": checks, "ok": all(c["ok"] for c in checks),
            "missed": [c["name"] for c in checks if not c["ok"]]}


def picture(rgb, lm, res: dict, path) -> None:
    """The portrait with its checks written beside it."""
    from PIL import Image, ImageDraw
    im = Image.fromarray(np.asarray(rgb[..., :3]))
    im.thumbnail((900, 1100))
    sheet = Image.new("RGB", (im.width + 620, max(im.height, 40 + 26 * len(res["checks"]))), (36, 36, 40))
    sheet.paste(im, (0, 0))
    d = ImageDraw.Draw(sheet)
    y = 14
    for c in res["checks"]:
        col = (140, 230, 140) if c["ok"] else (255, 150, 110)
        d.text((im.width + 14, y), f"{'ok  ' if c['ok'] else 'MISS'}  {c['name']}: {c['value']} (limit {c['limit']})", fill=col)
        y += 26
    sheet.save(path)
