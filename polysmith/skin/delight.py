"""skin.delight (K4): the light taken out of the portrait's skin, in three steps.

  1. The broad light: head.delight's rule as it stands (polysmith/head/delight.py, unchanged): the skin's log-brightness
     smoothed over a quarter of the face's width and divided out.
  2. Highlights: skin brighter than the skin round it (a masked average a fortieth of the face wide, with the bright
     pixels themselves left out of it, twice) and paler (less saturated) than it, or far brighter. They are filled from
     the skin beside them: the surrounding skin's colour, with a little of the pixel's own finest texture kept. A soft
     mask, so no edge is drawn where a highlight was.
  3. Hard shadow edges: skin darker than the skin round it by more than 15%, in a region whose edge is a sharp step
     (a cast shadow: under the nose, the jaw on the neck; form shading turns slowly and is left alone). Each shadow is
     lifted by the ratio of the lit skin just across its edge to its own just inside, per colour channel (a shadow on
     skin is redder, not only darker), at most 1.6, and its edge softened. Multiplied, so the skin's texture inside
     the shadow stays.

Each step is the textbook one (a mask-normalised average, a region's gain from its lit neighbours); written here, no
code taken (ledger: polysmith_skin_delight, with its patent look). The features (eyes, brows, lips, nostrils) are
never treated as shine or shadow.

Route `model` runs a model that takes the light off a face (OpenDelight first, Marigold for skin that is not a face)
outside Polysmith's environment, by a command the owner names in local/settings.json; the ledger decides whether its
output may be kept (K1). The rule stays the route with no model; `shine_left` and `shadow_edges` say which did better.

    rule(rgb, lm) -> {"rgb", "highlight", "shadow", "numbers"}
    shine(rgb, skin, lm) / shadow_edges(rgb, skin, lm): the measures, used by skin.source and the gate too
"""
from __future__ import annotations

import numpy as np

from . import common as C

HIGHLIGHT_RATIO = 1.14       # brighter than the skin round it by this much, and paler: a highlight
STRONG_RATIO = 1.28          # this much brighter: a highlight whatever its colour
EDGE_LOG = 0.035             # a sharp step: this change of log brightness per pixel at 1/600 of the face's width
GAIN_MAX = 1.6


def _skin_and_features(rgb, lm):
    from ..head import delight as hd
    parts = hd.skin_mask(rgb, lm, parts=True)
    fm = C.feature_masks(rgb.shape, lm)
    from scipy.ndimage import binary_dilation, binary_erosion
    fw = C.face_width(lm)
    feat = binary_dilation(fm["features"], iterations=max(1, int(0.012 * fw)))
    skin = parts["skin"] & ~feat
    skin = binary_erosion(skin, iterations=1)
    return skin, parts, fm, feat


def _lum(lin):
    return np.maximum(lin @ C.LUMA, 1e-5)


def highlight_mask(rgb, skin, lm) -> np.ndarray:
    """0..1: how surely each skin pixel is a highlight (brighter and paler than the skin round it)."""
    lin = C.srgb_to_lin(rgb)
    logl = np.log(_lum(lin))
    sat = 1 - lin.min(2) / np.maximum(lin.max(2), 1e-5)
    sig = max(3.0, C.face_width(lm) / 40)
    use = skin.astype(float)
    for _ in range(2):                                    # the bright pixels left out of their own surround
        mu, _d = C.fast_masked_mean(logl, use, sig)
        use = skin & (logl - mu < np.log(HIGHLIGHT_RATIO))
    mu, _d = C.fast_masked_mean(logl, use, sig)
    su, _d = C.fast_masked_mean(sat, use, sig)
    ex = logl - mu
    pale = C.smoothstep(0.02, 0.14, su - sat)
    m = np.maximum(C.smoothstep(np.log(HIGHLIGHT_RATIO), np.log(HIGHLIGHT_RATIO) + 0.10, ex) * pale,
                   C.smoothstep(np.log(STRONG_RATIO), np.log(STRONG_RATIO) + 0.12, ex))
    return m * skin


def _shadow_regions(rgb, skin, lm):
    """Cast shadows: skin darker than the skin round it (a masked average a 25th of the face wide) by more than 15%,
    in regions whose edge is a sharp step: the brightness just across the edge (a 150th of the face wide) differs by
    most of what it differs further out (a 40th). Form shading (the side of a cheek turning from the light) changes
    slowly and is left alone. Returns ([(mask of the region, gain per channel)], the candidate mask)."""
    from scipy.ndimage import distance_transform_edt, label, binary_erosion, find_objects
    lin = C.srgb_to_lin(rgb)
    logl = np.log(_lum(lin))
    fw = C.face_width(lm)
    inner = binary_erosion(skin, iterations=max(2, int(fw / 150)))
    local, _d = C.fast_masked_mean(logl, inner, fw / 25)
    cand = inner & (logl - local < np.log(0.85))
    lab, n = label(cand)
    if n == 0:
        return [], cand
    sizes = np.bincount(lab.ravel(), minlength=n + 1)
    order = [k for k in np.argsort(-sizes) if k > 0 and sizes[k] > (fw / 50) ** 2][:30]
    r1, r2 = max(2.0, fw / 150), max(6.0, fw / 40)
    out = []
    boxes = find_objects(lab)
    H, W = cand.shape
    for k in order:
        sl = boxes[k - 1]
        pad = int(r2) + 2
        y0, y1 = max(0, sl[0].start - pad), min(H, sl[0].stop + pad)
        x0, x1 = max(0, sl[1].start - pad), min(W, sl[1].stop + pad)
        reg = lab[y0:y1, x0:x1] == k
        sk = inner[y0:y1, x0:x1] & ~cand[y0:y1, x0:x1]
        d_out = distance_transform_edt(~reg)
        d_in = distance_transform_edt(reg)
        L = logl[y0:y1, x0:x1]
        a_out, a_in = sk & (d_out <= r1), reg & (d_in <= r1)
        b_out, b_in = sk & (d_out > r1) & (d_out <= r2), reg & (d_in > r1) & (d_in <= r2)
        if min(a_out.sum(), a_in.sum(), b_out.sum()) < 20:
            continue
        step_n = float(np.median(L[a_out]) - np.median(L[a_in]))
        step_w = float(np.median(L[b_out]) - np.median(L[b_in] if b_in.sum() >= 20 else L[a_in]))
        if step_n < np.log(1 / 0.85) or step_n < 0.6 * step_w:
            continue
        li = lin[y0:y1, x0:x1]
        g = np.clip(li[a_out].mean(0) / np.maximum(li[a_in].mean(0), 1e-4), 1.0, GAIN_MAX)
        full = np.zeros_like(cand)
        full[y0:y1, x0:x1] = reg
        out.append((full, g))
    return out, cand


def shadow_mask(rgb, skin, lm) -> np.ndarray:
    """0..1: skin in a cast shadow (see _shadow_regions)."""
    regs, _c = _shadow_regions(rgb, skin, lm)
    m = np.zeros(skin.shape)
    for r, _g in regs:
        m[r] = 1.0
    return m


def shine(rgb, skin, lm) -> dict:
    m = highlight_mask(rgb, skin, lm)
    return {"shine_share": round(float((m > 0.5).sum() / max(skin.sum(), 1)), 4),
            "shine_strength": round(float(m[skin].mean()), 4) if skin.any() else 0.0}


def shadow_edges(rgb, skin, lm) -> dict:
    lin = C.srgb_to_lin(rgb)
    fw = C.face_width(lm)
    g = C.blur(np.log(_lum(lin)), max(1.0, fw / 600))
    gy, gx = np.gradient(g)
    e = np.hypot(gx, gy) * (fw / 600)
    s = shadow_mask(rgb, skin, lm)
    return {"shadow_share": round(float((s > 0.5).sum() / max(skin.sum(), 1)), 4),
            "hard_edge_share": round(float(((e > EDGE_LOG) & skin).sum() / max(skin.sum(), 1)), 4)}


def rule(rgb, lm) -> dict:
    from ..head import delight as hd
    rgb = np.asarray(rgb[..., :3])
    lm = np.asarray(lm, float)
    fw = C.face_width(lm)
    broad = hd.rule_delight(rgb, lm)
    out = broad["rgb"].astype(np.float64)
    skin, parts, fm, feat = _skin_and_features(out.astype(np.uint8), lm)
    before = {**shine(rgb, skin, lm), **shadow_edges(rgb, skin, lm)}
    # highlights, filled from the skin beside them
    hm = highlight_mask(out, skin, lm)
    lin = C.srgb_to_lin(out)
    sig = max(3.0, fw / 40)
    clean = skin & (hm < 0.2)
    fill, _d = C.fast_masked_mean(lin, clean, sig)
    logl = np.log(_lum(lin))
    fine = logl - C.blur(logl, max(1.0, fw / 500))
    fill = fill * np.exp(0.4 * np.clip(fine, -0.15, 0.15))[..., None]
    hm_s = C.blur(hm, max(1.0, fw / 400))
    lin = lin * (1 - hm_s[..., None]) + fill * hm_s[..., None]
    # hard shadow edges: each shadow lifted by the lit skin just across its edge, per channel, its edge softened
    out1 = C.lin_to_srgb(lin)
    regs, _cand = _shadow_regions(out1, skin, lm)
    sm = np.zeros(skin.shape)
    gmap = np.ones(lin.shape)
    for r, g in regs:
        sm[r] = 1.0
        gmap[r] = g
    gain_info = [[round(float(x), 3) for x in g] for _r, g in regs[:8]]
    if regs:
        soft = C.blur(sm, max(1.5, fw / 150))
        gsoft = C.fast_masked_mean(gmap, sm > 0.5, max(1.5, fw / 150))[0] if sm.any() else gmap
        lin = lin * (1 + soft[..., None] * (np.where(sm[..., None] > 0, gmap, gsoft) - 1))
    res = np.clip(np.round(C.lin_to_srgb(lin)), 0, 255).astype(np.uint8)
    after = {**shine(res, skin, lm), **shadow_edges(res, skin, lm)}
    return {"rgb": res, "highlight": hm, "shadow": sm, "skin": skin,
            "numbers": {"broad": broad["numbers"], "before": before, "after": after,
                        "highlight_pixels": int((hm > 0.5).sum()), "shadow_pixels": int((sm > 0.5).sum()),
                        "shadow_gain_rgb": gain_info, "shadows": len(regs)}}


def model_route(picture_path, out_path, settings: dict, say=None) -> dict:
    """Route `model`: a command named in local/settings.json under skin.delight_model, run outside Polysmith's own
    environment (a model that takes the light off a face needs PyTorch: a ComfyUI or its own small runner):
        {"skin": {"delight_model": {"key": "opendelight_model", "command": ["...python.exe", "run.py", "{in}", "{out}"]}}}
    It must write a picture the size of the one it was given. Nothing is downloaded or installed here."""
    import subprocess
    from PIL import Image
    spec = ((settings or {}).get("skin") or {}).get("delight_model") or {}
    cmd = spec.get("command")
    if not cmd:
        raise ValueError("route model: no command is named in local/settings.json (skin.delight_model.command); "
                         "the rule is the route with no model")
    cmd = [str(c).replace("{in}", str(picture_path)).replace("{out}", str(out_path)) for c in cmd]
    if say:
        say("skin.delight: route model: " + " ".join(cmd))
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    if p.returncode != 0 or not out_path.is_file():
        raise ValueError(f"route model: the command ended {p.returncode} and wrote no picture: {(p.stderr or p.stdout)[-800:]}")
    a, b = Image.open(picture_path), Image.open(out_path)
    if a.size != b.size:
        raise ValueError(f"route model: the picture came back {b.size}, not {a.size}")
    return {"key": spec.get("key") or "", "command": cmd}
