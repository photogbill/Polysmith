"""R0.2, a still must be a picture: the share of black and of clipped white inside the subject's own outline, and the
grey card that says whether a set's light is right.

Every set calls the same two helpers on its stills, so a still that is plainly not a picture (a head drawn solid black,
a cheek burnt to white) fails by name before any other number is read:

    from polysmith.look import picture
    r = picture.check("work/<id>/gate/<run>/front.png")           # one still: {"black_share", "clipped_share", "fails"}
    j = picture.judge_run("work/<id>/gate/<run>")                 # every still of a run, and its card; writes picture.json

The subject's outline is found from the picture alone: the background is the colour most of the picture's border has
(the gate's backgrounds are flat), and the subject is everything not joined to the border through that colour. A crop
with no background in it is the subject whole. Black is a pixel whose brightest channel is at most 10 of 255; clipped
white is a pixel whose darkest channel is at least 250. A still fails over 5% black or over 2% clipped white.

The grey card (drawn by the shared scene, gate's `card.png`): an 18% grey card facing the camera under the set's light
must read middle grey, 118 of 255 in sRGB, within 5 levels; else the set's light is wrong and the set fails before
anything else is judged. The skin patch beside it (the ColorChecker's light skin, 194, 150, 130 in sRGB) is read and
said, and fails only when it is black or clipped.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import numpy as np

LOG = logging.getLogger("polysmith.look.picture")

LIMITS = {
    "black_level": 10,          # brightest channel at or under this: black
    "clip_level": 250,          # darkest channel at or over this: clipped white
    "black_share": 0.05,        # of the subject's pixels
    "clipped_share": 0.02,
    "background_tolerance": 14,  # levels (largest channel difference) from the border's colour
    "card_target": 118,         # 18% reflectance in sRGB, 8 bits
    "card_tolerance": 5,
    "min_subject_share": 0.01,  # a still whose subject is under 1% of the picture is said, not judged
}
SKIN_PATCH_SRGB = (194, 150, 130)      # the ColorChecker's "light skin" patch: a published reference colour
CARD_SRGB = 0.4613                     # 0.18 linear, as an sRGB fraction (the card's albedo in the engine)
BACKLIT = ("backlit", "against_light")      # stills meant to be mostly dark: black is not judged on them
NOT_JUDGED = ("card", "light_sweep", "moving_light", "ruler", "levels", "collision", "uv", "_beside_portrait")


def load_rgb(img) -> np.ndarray:
    """A picture as an H x W x 3 uint8 array, from a path, a PIL image or an array."""
    if isinstance(img, np.ndarray):
        a = img
    else:
        from PIL import Image
        im = img if hasattr(img, "convert") else Image.open(img)
        a = np.asarray(im.convert("RGB"))
    if a.ndim == 2:
        a = np.repeat(a[..., None], 3, axis=2)
    return np.ascontiguousarray(a[..., :3]).astype(np.uint8)


def border_colour(a: np.ndarray) -> tuple[np.ndarray, float]:
    """The colour most of the border has (the median) and the share of the border within tolerance of it. Black and
    clipped white are never a background: a subject drawn black that runs off the picture's edge is still subject."""
    b = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]]).astype(np.int16)
    keep = (b.max(axis=1) > LIMITS["black_level"]) & (b.min(axis=1) < LIMITS["clip_level"])
    if keep.sum() < 0.2 * len(b):
        return np.median(b, axis=0), 0.0
    med = np.median(b[keep], axis=0)
    near = np.abs(b - med).max(axis=1) <= LIMITS["background_tolerance"]
    return med, float(near.mean())


def subject_mask(img, background=None, tol: int | None = None) -> tuple[np.ndarray, dict]:
    """The subject's outline: True inside. Returns (mask, how) where how says what was found."""
    a = load_rgb(img)
    tol = LIMITS["background_tolerance"] if tol is None else tol
    h, w = a.shape[:2]
    if background is None:
        med, share = border_colour(a)
        if share < 0.3:
            return np.ones((h, w), bool), {"outline": "whole picture", "why": f"only {share:.0%} of the border is one "
                                           "colour: no flat background, the crop is the subject whole"}
        background = med
    bg = np.asarray(background, np.int16)
    like = np.abs(a.astype(np.int16) - bg).max(axis=2) <= tol
    # the background is what is like the border's colour and joined to the border; holes in the subject stay subject
    try:
        from scipy import ndimage
        lab, _n = ndimage.label(like)
    except Exception:  # noqa: BLE001 - numpy alone (slower)
        from .texels import _label
        lab, _n = _label(like)
    edge_ids = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    edge_ids = edge_ids[edge_ids > 0]
    m = ~np.isin(lab, edge_ids)
    return m, {"outline": "found", "background": [int(v) for v in bg], "subject_share": round(float(m.mean()), 4)}


OWN_DARK_LEVEL = 40          # build P: a surface whose own colour (drawn without light) has no channel over this is
                             # black by its own colour: black there is the surface, not the light
OWN_DARK_MIN_LEFT = 0.05     # under this share of the subject left to judge, black is not judged (and said)


def check(img, name: str = "", mask=None, limits: dict | None = None, dark_ok: str = "", own_colour=None) -> dict:
    """R0.2 on one still. `mask`: None finds the outline; "all" takes the whole picture; or a boolean array.
    own_colour: the same view drawn without light (a path or an array): black is then judged only where the surface's
    own colour is not black (build P: a figure in black clothes read as a black still)."""
    L = {**LIMITS, **(limits or {})}
    a = load_rgb(img)
    if name == "" and isinstance(img, (str, Path)):
        name = Path(img).stem
    how = {}
    if mask is None:
        mask, how = subject_mask(a)
    elif isinstance(mask, str) and mask == "all":
        mask, how = np.ones(a.shape[:2], bool), {"outline": "whole picture", "why": "asked"}
    n = int(mask.sum())
    out = {"name": name, "size": [int(a.shape[1]), int(a.shape[0])], "subject_pixels": n, **how, "fails": [], "says": []}
    if n < L["min_subject_share"] * mask.size:
        out["says"].append(f"{name}: the subject is {n / mask.size:.1%} of the picture; not judged")
        out["black_share"] = out["clipped_share"] = None
        return out
    px = a[mask]
    black_px = px.max(axis=1) <= L["black_level"]
    black = float(black_px.mean())
    if own_colour is not None:
        oc = load_rgb(own_colour)
        if oc.shape[:2] == a.shape[:2]:
            lit_surface = oc[mask].max(axis=1) > OWN_DARK_LEVEL
            share = float(lit_surface.mean())
            out["own_colour"] = {"judged_share": round(share, 4), "black_by_own_colour": round(
                float((black_px & ~lit_surface).mean()), 4)}
            if share >= OWN_DARK_MIN_LEFT:
                black = float(black_px[lit_surface].mean())
            else:
                dark_ok = dark_ok or "the subject's own colour is black almost everywhere"
            out["says"].append(f"{name}: black judged on the {share:.0%} of the subject whose own colour is not black")
        else:
            out["says"].append(f"{name}: the still without light is another size; black judged on the whole subject")
    clipped = float((px.min(axis=1) >= L["clip_level"]).mean())
    out["black_share"], out["clipped_share"] = round(black, 4), round(clipped, 4)
    lit_from_behind = any(k in name for k in BACKLIT) or bool(dark_ok)
    if lit_from_behind:
        out["says"].append(f"{name}: {dark_ok or 'lit from behind'}, so black is not judged; only clipped white is")
    if black > L["black_share"] and not lit_from_behind:
        out["fails"].append(f"{name}: black still: {black:.0%} of the subject is black (over {L['black_share']:.0%})")
    if clipped > L["clipped_share"]:
        out["fails"].append(f"{name}: clipped white: {clipped:.1%} of the subject is clipped to white "
                            f"(over {L['clipped_share']:.0%})")
    LOG.info("picture %s: black %.4f clipped %.4f over %d pixels (%s)", name, black, clipped, n, how.get("outline"))
    return out


def card(img, card_box, patch_box=None, limits: dict | None = None, key_patch_box=None) -> dict:
    """The grey card in the shared scene's card still: its mean must be middle grey. Boxes are [x0, y0, x1, y1] in
    pixels (the engine writes them); the middle half of each box is read, away from its edges.
    key_patch_box (build P, P0.5): the skin patch turned to face the key light. The card says the camera's exposure is
    right; this says whether skin that faces the key squarely (the back of a lit hand) stays a colour under it. A
    preset that clips it fails by name as the preset's fault: stills of lit skin under it will clip whatever the skin."""
    L = {**LIMITS, **(limits or {})}
    a = load_rgb(img).astype(np.float64)

    def inner(box):
        x0, y0, x1, y1 = [int(round(v)) for v in box]
        dx, dy = (x1 - x0) // 4, (y1 - y0) // 4
        reg = a[max(0, y0 + dy):max(0, y1 - dy), max(0, x0 + dx):max(0, x1 - dx)]
        return reg.reshape(-1, 3)

    c = inner(card_box)
    out = {"fails": [], "says": [], "target": L["card_target"], "tolerance": L["card_tolerance"]}
    if c.size == 0:
        out["fails"].append("grey card: not in the card still (the scene drew no card)")
        return out
    mean = c.mean(axis=0)
    level = float(mean.mean())
    out["card_rgb"] = [round(float(v), 1) for v in mean]
    out["card_level"] = round(level, 1)
    out["card_off"] = round(level - L["card_target"], 1)
    out["card_cast"] = round(float(mean.max() - mean.min()), 1)
    if abs(level - L["card_target"]) > L["card_tolerance"]:
        out["fails"].append(f"grey card: reads {level:.0f}, not middle grey ({L['card_target']} within "
                            f"{L['card_tolerance']}): the set's light is wrong")
    if patch_box is not None:
        p = inner(patch_box)
        if p.size:
            pm = p.mean(axis=0)
            out["skin_patch_rgb"] = [round(float(v), 1) for v in pm]
            out["skin_patch_reference"] = list(SKIN_PATCH_SRGB)
            if pm.max() <= L["black_level"] or pm.min() >= L["clip_level"]:
                out["fails"].append(f"skin patch: reads {[int(v) for v in pm]}: black or clipped under the set's light")
            else:
                out["says"].append(f"skin patch reads {[int(v) for v in pm]} (reference {list(SKIN_PATCH_SRGB)})")
    if key_patch_box is not None:
        x0, y0, x1, y1 = [int(round(v)) for v in key_patch_box]
        k = a[max(0, y0):max(0, y1), max(0, x0):max(0, x1)].reshape(-1, 3)
        if k.size:
            km = k.mean(axis=0)
            clipped = float((k.min(axis=1) >= L["clip_level"]).mean())
            top = float((k.max(axis=1) >= 254).mean())
            out["key_patch_rgb"] = [round(float(v), 1) for v in km]
            out["key_patch_clipped_share"] = round(clipped, 4)
            out["key_patch_channel_at_top_share"] = round(top, 4)
            if clipped > L["clipped_share"] or top > 0.5:
                out["fails"].append(f"light: skin facing the key reads {[int(v) for v in km]} "
                                    + ("(clipped to white)" if clipped > L["clipped_share"] else "(a channel at its top)")
                                    + ": the preset's key is too strong for skin, so lit skin (the back of a hand, a "
                                    "brow) draws white under it whatever its colour")
            else:
                out["says"].append(f"skin facing the key reads {[int(v) for v in km]}: it keeps its colour")
    LOG.info("card: %s", out)
    return out


def judge_run(run_dir, stills: list | None = None, card_info: dict | None = None, skip=NOT_JUDGED,
              limits: dict | None = None, write: bool = True, dark_ok: dict | None = None) -> dict:
    """R0.2 over every still of a gate run (its result.json's stills by default, else every .png in the folder),
    and the grey card when the run drew one (`card` in result.json: {"file", "card_box", "patch_box"}).
    Writes <run>/picture.json and returns {"fails", "says", "rows", "card"}. Fails are by name, ready for a set's
    measurement_fails. dark_ok: {part of a still's name: why black is not judged on it} (a figure in dark clothes, a
    sleeve in a hand's close-up): clipped white still is."""
    run = Path(run_dir)
    res = {}
    if (run / "result.json").is_file():
        try:
            res = json.loads((run / "result.json").read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001 - judged from the folder instead, and said
            LOG.warning("result.json of %s not read: %s", run, e)
    if stills is None:
        stills = [Path(s["file"]) if isinstance(s, dict) else Path(s) for s in res.get("stills") or []]
        stills = [s if s.is_file() else run / s.name for s in stills] or sorted(run.glob("*.png"))
    out = {"run": run.name, "fails": [], "says": [], "rows": [], "limits": {**LIMITS, **(limits or {})}}
    card_info = card_info if card_info is not None else res.get("card")
    if card_info:
        cf = Path(card_info.get("file") or run / "card.png")
        cf = cf if cf.is_file() else run / cf.name
        if cf.is_file():
            c = card(cf, card_info.get("card_box"), card_info.get("patch_box"), limits, card_info.get("key_patch_box"))
            out["card"] = c
            out["fails"] += c["fails"]
            out["says"] += c["says"]
        else:
            out["fails"].append("grey card: the run names a card still that is not there")
    else:
        out["says"].append("this run drew no grey card (not through the shared scene)")
    for s in stills:
        s = Path(s)
        if not s.is_file() or any(k in s.stem for k in skip):
            continue
        try:
            why = next((v for k, v in (dark_ok or {}).items() if k in s.stem), "")
            r = check(s, s.stem, limits=limits, dark_ok=why)
        except Exception as e:  # noqa: BLE001 - one unreadable still is said, the rest are judged
            out["says"].append(f"{s.name}: not read ({e})")
            continue
        out["rows"].append({k: r.get(k) for k in ("name", "black_share", "clipped_share", "outline", "subject_share")})
        out["fails"] += r["fails"]
        out["says"] += r["says"]
    if write:
        (run / "picture.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    LOG.info("judge_run %s: %d stills, %d fails", run.name, len(out["rows"]), len(out["fails"]))
    return out
