"""Phase 8, build 8e, K19 (block B of build F): the whole person's bare skin on the head's own tone.

The joined figure's colour pictures are read; their skin (pixels whose pigment lies near the head's own: the ratio of
blood to melanin within a band round the head's, the melanin within a factor of the head's, so a suit, leather or hair
is never taken) is moved onto the head's tone in pigment terms (the medians of melanin, blood and shade shifted, each
pixel's own variation kept), and the pictures are written back.

Build R, R2.3: the shade is moved with melanin and blood. On a figure whose skin is darker than the head the split puts
part of the difference in shade and part in melanin; moving melanin alone took the hands' light texels past white (on
the first subject 71% of the hands' skin came out at 255 and the hands moved from 23 to 35 CIE76 off the head). The
move is also eased over the skin's edge (a hard edge between moved and kept texels drew a line), and no channel is
let past what a texel can hold (optical density eased toward zero, never below). Said: how much skin each picture holds, its distance from the
head's tone before and after (CIE76 on the medians), and the hands' tone against the face's.
"""
from __future__ import annotations

import json

import numpy as np

from . import layers as L


def head_tone(rec) -> dict:
    """The head's skin in pigment terms: skin.layers' own numbers when it ran, else the head's measured tone colour."""
    from .. import store
    for s in reversed(store.live_stages(rec)):
        r = s.get("result") or {}
        if isinstance(r.get("tone"), dict) and "melanin" in r["tone"]:
            return {"melanin": r["tone"]["melanin"], "blood": r["tone"]["blood"], "shade": r["tone"].get("shade", 0.0),
                    "from": f"skin.layers ({store.stage_dir(rec, s).name})"}
    from ..head import export as hx
    for s in reversed(store.live_stages(rec)):
        d = store.stage_dir(rec, s)
        if (d / "head.npz").is_file():
            tone = hx.load_state(d).get("skin_tone")
            if tone is not None:
                p = L.split(np.asarray(tone, float)[None, :])
                return {"melanin": float(p["melanin"][0]), "blood": float(p["blood"][0]), "shade": float(p["shade"][0]),
                        "from": f"the head's tone colour ({d.name})"}
    raise ValueError("no head tone found (run skin.layers or head.bake first)")


def _lab(rgb):
    from .common import srgb_to_lab
    return srgb_to_lab(np.clip(np.asarray(rgb, float), 0, 255).astype(np.uint8))


RATIO_BAND = 0.7        # blood to melanin within this factor (in log) of the head's
RATIO_NEAR = 0.06       # ... or, where a ratio is under the floor, within this much of it outright
RATIO_FLOOR = 0.02      # under this a ratio is too small for a factor to mean anything


def skin_pixels(p: dict, tone: dict) -> np.ndarray:
    """Build Q: the ratio band is a factor only where both ratios are large enough to carry one. A pale skin's blood
    term is near zero (0.03 over 0.8), so its ratio to another pale skin's was a factor of six and no texel of a pale
    hand was taken; and two ratios under the floor were both clamped and always agreed. Near the floor the ratios are
    compared outright instead."""
    r_head = tone["blood"] / max(abs(tone["melanin"]), 1e-6)
    mel = p["melanin"]
    ratio = p["blood"] / np.maximum(np.abs(mel), 1e-6)
    near = np.abs(ratio - r_head) < RATIO_NEAR
    if r_head > RATIO_FLOOR:                               # a factor where the texel's ratio can carry one, else outright
        by_factor = np.abs(np.log(np.maximum(ratio, 1e-3) / r_head)) < RATIO_BAND
        near = np.where(ratio > RATIO_FLOOR, by_factor, near)
    return (mel > 0.35 * tone["melanin"]) & (mel < 2.8 * tone["melanin"]) & near & (p["shade"] < tone["shade"] + 1.2)


OD_KNEE = 0.04          # optical density below which a channel is eased toward white, never past it


def compose_held(p: dict) -> np.ndarray:
    """L.compose with every channel's optical density eased toward zero instead of going below it: a move that would
    take a light texel past white leaves it light, with its own variation, not clipped flat."""
    od = np.stack([p["melanin"], p["blood"], p["shade"]], -1) @ L._B.T
    k = OD_KNEE
    held = np.where(od > k, od, k * np.exp(np.minimum(od, k) / k - 1.0))
    return np.clip(np.exp(-held) * 255.0, 0, 255)


def eased_mask(sk: np.ndarray, sigma: float = 1.5) -> np.ndarray:
    """The skin mask eased over its edge (a blur, held to 1 inside), so moved and kept texels meet without a line."""
    from scipy import ndimage
    soft = ndimage.gaussian_filter(sk.astype(float), sigma)
    return np.clip(np.maximum(soft * 1.6, sk * 1.0), 0, 1)


def _n_skin(a, tone) -> int:
    return int(skin_pixels(L.split(a[..., :3]), tone).sum())


def retone_pixels(a: np.ndarray, tone: dict, min_px: int = 200):
    """One picture's skin (skin_pixels) moved onto `tone` in pigment terms, melanin, blood and shade alike, eased over
    the skin's edge and held below white. a: H x W x 3 or 4, 0..255 float. Returns (a, None) when it holds too little
    skin, else (the new picture, {mask, shift, before, after (medians), near_white_before, near_white_after})."""
    a = np.asarray(a, float).copy()
    p = L.split(a[..., :3])
    sk = skin_pixels(p, tone)
    if sk.sum() < min_px:
        return a, None
    before = np.median(a[..., :3][sk], 0)
    shift = {k: tone[k] - float(np.median(p[k][sk])) for k in ("melanin", "blood", "shade")}
    wgt = eased_mask(sk)
    # build P: melanin and blood scaled by the ratio of the medians, not moved by their difference (shade, which can be
    # either sign, is still moved): a texel already light, moved by the median's whole difference, went past the knee
    # toward white, and a hand made paler this way had 13 to 15% of its picture near white (its knuckles' and fingers'
    # light flecks, where its own picture had none)
    new = {}
    for k in ("melanin", "blood", "shade"):
        med = float(np.median(p[k][sk]))
        if k != "shade" and med > 0.05 and tone[k] > 0.0:
            new[k] = p[k] * (1.0 + (tone[k] / med - 1.0) * wgt)
        else:
            new[k] = p[k] + shift[k] * wgt
    rgb = compose_held(new)
    nw = lambda x: float(((x.min(-1) >= 235) & (x.max(-1) - x.min(-1) < 18)).mean())     # noqa: E731
    white_before = nw(a[..., :3][sk])
    a[..., :3] = a[..., :3] * (1 - wgt[..., None]) + rgb * wgt[..., None]
    return a, {"mask": sk, "shift": shift, "before": before, "after": np.median(a[..., :3][sk], 0),
               "near_white_before": white_before, "near_white_after": nw(a[..., :3][sk])}


def retone_body(src, dst, tone: dict, say=None) -> dict:
    from PIL import Image
    from ..geom.meshio import Glb
    say = say or (lambda m: None)
    g = Glb.load(src)
    out = {"tone_from": tone.get("from"), "pictures": []}
    done_tex = set()
    head_rgb = L.compose({k: np.array([tone[k]]) for k in ("melanin", "blood", "shade")})[0]
    for mi, m in enumerate(g.j.get("materials", [])):
        ref = (m.get("pbrMetallicRoughness") or {}).get("baseColorTexture")
        if not ref or ref["index"] in done_tex:
            continue
        if str(m.get("name", "")).lower() in ("skin", "lashes", "eyeocclusion", "teeth", "gumstongue", "iris", "sclera",
                                              "cornea", "lidinner", "mouthinner"):
            continue                                       # the head's own materials keep the head lane's colour
        done_tex.add(ref["index"])
        img = g.texture_image(m, "baseColorTexture").convert("RGBA")
        a = np.asarray(img).astype(float)
        a, r = retone_pixels(a, tone)
        if r is None:
            out["pictures"].append({"material": m.get("name"), "skin_pixels": int(_n_skin(a, tone)), "changed": False})
            continue
        sk, shift, before, after = r["mask"], r["shift"], r["before"], r["after"]
        white_before, white_after = r["near_white_before"], r["near_white_after"]
        g.replace_image(ref["index"], Image.fromarray(np.clip(np.round(a), 0, 255).astype(np.uint8), "RGBA"))
        de_b = float(np.linalg.norm(_lab(before[None, None]) - _lab(head_rgb[None, None])))
        de_a = float(np.linalg.norm(_lab(after[None, None]) - _lab(head_rgb[None, None])))
        out["pictures"].append({"material": m.get("name"), "skin_pixels": int(sk.sum()), "changed": True,
                                "shift": {k: round(v, 4) for k, v in shift.items()},
                                "de_to_head_before": round(de_b, 2), "de_to_head_after": round(de_a, 2),
                                "near_white_share_before": round(white_before, 4),
                                "near_white_share_after": round(white_after, 4)})
        say(f"skin.body: {m.get('name')}: {int(sk.sum())} skin pixels moved onto the head's tone ({de_b:.1f} -> {de_a:.1f}; "
            f"near white {white_before:.1%} -> {white_after:.1%})")
    g.save(dst)
    ch = [x for x in out["pictures"] if x.get("changed")]
    out["joins"] = {"body_skin_to_head_de_after": max([x["de_to_head_after"] for x in ch], default=None),
                    "note": "the hands and any bare body skin against the face's tone, on the pictures' medians; "
                            "the collar's and the wrists' seams in the engine's stills (the Skin set's neck_join and "
                            "hand_beside_face)"}
    return out


def person_tone(g) -> dict | None:
    """Build F, H2: a person's own skin tone in pigment terms, from its head's Skin picture (the middle of the skin-like
    pixels: melanin and blood both present, neither shadow nor highlight)."""
    m = next((m for m in g.j.get("materials", []) if str(m.get("name", "")).lower() == "skin"), None)
    if m is None or not (m.get("pbrMetallicRoughness") or {}).get("baseColorTexture"):
        return None
    a = np.asarray(g.texture_image(m, "baseColorTexture").convert("RGB")).astype(float)
    p = L.split(a)
    ok = (p["melanin"] > 0.05) & (p["blood"] > 0.02) & (a.mean(-1) > 40) & (a.mean(-1) < 235)
    if ok.sum() < 500:
        return None
    return {k: float(np.median(p[k][ok])) for k in ("melanin", "blood", "shade")}


KEEP_OWN = ("lashes", "eyeocclusion", "teeth", "gumstongue", "iris", "sclera", "cornea", "lidinner", "mouthinner")


def retone_person(g, tone: dict, max_side: int | None = None) -> dict:
    """Build F, H2: the whole person (head and body alike) moved from its own tone to `tone` in pigment terms (melanin and
    blood shifted by the same amounts on every skin picture, so face, neck and hands stay one skin), each picture made no
    larger than max_side. In place on g; returns what changed."""
    from PIL import Image
    own = person_tone(g)
    out = {"from": own, "to": tone, "pictures": []}
    if own is None:
        out["said"] = "no Skin picture to take the person's own tone from: nothing retoned"
        return out
    dm, db = tone["melanin"] - own["melanin"], tone["blood"] - own["blood"]
    done_tex = set()
    for m in g.j.get("materials", []):
        pbr = m.get("pbrMetallicRoughness") or {}
        refs = [pbr.get("baseColorTexture"), (m.get("normalTexture") or None), pbr.get("metallicRoughnessTexture")]
        for slot, ref in zip(("base", "normal", "orm"), refs):
            if not ref or ref["index"] in done_tex:
                continue
            done_tex.add(ref["index"])
            img = g.texture_image(m, {"base": "baseColorTexture", "normal": "normalTexture",
                                      "orm": "metallicRoughnessTexture"}[slot])
            changed = False
            if slot == "base" and str(m.get("name", "")).lower() not in KEEP_OWN:
                a = np.asarray(img.convert("RGBA")).astype(float)
                p = L.split(a[..., :3])
                sk = skin_pixels(p, own)
                if sk.sum() > 200:
                    q = L.retone(p, dm, db, sk.astype(float))
                    a[..., :3] = np.where(sk[..., None], L.compose(q), a[..., :3])
                    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGBA")
                    changed = True
            if max_side and max(img.size) > max_side:
                f = max_side / max(img.size)
                img = img.resize((max(1, int(img.size[0] * f)), max(1, int(img.size[1] * f))), Image.LANCZOS)
                changed = True
            if changed:
                g.replace_image(ref["index"], img)
            out["pictures"].append({"material": m.get("name"), "slot": slot, "changed": changed, "size": list(img.size)})
    return out
