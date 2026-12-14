"""Build P, P0.5: a face's outline and proportions, measured where the light cannot move them.

Build R's R0.4 judges a face's shape from the points a face finder lays on the engine's front still: the outline from
temple to chin against the portrait's (overlap), and four proportions (width to height, jaw to cheek, nose to lip,
lip to chin). On a lit still those points follow the shading: the finder puts the face's edge where the light falls
off, so the same head measured width to height 0.93 under one preset and 0.77 under another. A number that moves
with the lamp is not a measure of the head.

Every set that draws through the shared scene now also draws `front_flat` (the front view with no light: every
surface in its own colour). The shape is measured there:

    shape(p, q, name, limits)          the proportions and the outline of points p against the portrait's q, fails by name
    light_moves(p_flat, p_lit)         how far the lit still's proportions stand from the flat still's; a lit still
                                       more than 4% off on any is said, with the number, and is why it is not used
    flat_still(run)                    the run's front_flat.png (or the kit's kit_front_flat.png), or None
    judge(run, portrait_pts, detect)   the whole of it on a run's folder: {"shape", "light", "fails", "says", "on"}

Points are a face finder's 478 (MediaPipe's numbering), in pixels, x right and y down. The finder is the caller's
(the head lane's polysmith/head/landmarks.py): nothing is imported from a lane here.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .. import log

LOG = log.get("polysmith.look.face")

FACE_OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176,
             149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
EYE_CORNERS = [33, 133, 362, 263]
LIMITS = {"outline_overlap": 0.90, "ratio_off": 0.08,      # R0.4's own
          "light_moves": 0.04,                             # a lit still's proportion this far from the flat one's: said
          "light_outline": 0.95}                           # ... or its outline overlapping the flat one's by less
RATIO_WORDS = {"width_to_height": ("narrower", "wider"), "jaw_to_cheek": ("narrower in the jaw", "wider in the jaw"),
               "nose_to_lip": ("shorter from nose to lip", "longer from nose to lip"),
               "lip_to_chin": ("shorter from lip to chin", "longer from lip to chin")}


def ratios(p: np.ndarray) -> dict:
    d = lambda a, b: float(np.linalg.norm(p[a] - p[b]))          # noqa: E731
    io = d(33, 263)
    return {"width_to_height": d(234, 454) / d(10, 152), "jaw_to_cheek": d(172, 397) / d(234, 454),
            "nose_to_lip": d(2, 13) / io, "lip_to_chin": d(14, 152) / io}


def similarity_2d(A: np.ndarray, B: np.ndarray):
    """s, R, t taking A onto B (Umeyama, 2D)."""
    ma, mb = A.mean(0), B.mean(0)
    a, b = A - ma, B - mb
    U, S, Vt = np.linalg.svd(b.T @ a / len(A))
    D = np.eye(2)
    if np.linalg.det(U @ Vt) < 0:
        D[1, 1] = -1
    R = U @ D @ Vt
    s = float(np.trace(np.diag(S) @ D) / (a ** 2).sum(1).mean())
    return s, R, mb - s * R @ ma


def polygon_mask(shape, pts) -> np.ndarray:
    from PIL import Image, ImageDraw
    im = Image.new("L", (int(shape[1]), int(shape[0])), 0)
    if len(pts) >= 3:
        ImageDraw.Draw(im).polygon([tuple(map(float, p)) for p in pts], fill=1)
    return np.asarray(im, bool)


def outline_overlap(p: np.ndarray, q: np.ndarray, size: int = 600) -> float:
    """The face outlines' overlap (intersection over union) after p is laid onto q by the eye corners."""
    s, R, t = similarity_2d(p[EYE_CORNERS], q[EYE_CORNERS])
    pa = (s * p[FACE_OVAL] @ R.T) + t
    qa = q[FACE_OVAL]
    lo = np.minimum(pa.min(0), qa.min(0))
    k = (size - 1) / max(float((np.maximum(pa.max(0), qa.max(0)) - lo).max()), 1e-9)
    A = polygon_mask((size, size), (pa - lo) * k)
    B = polygon_mask((size, size), (qa - lo) * k)
    return float((A & B).sum() / max((A | B).sum(), 1))


def shape(p: np.ndarray, q: np.ndarray, name: str = "front_flat", limits: dict | None = None) -> dict:
    """The proportions and the outline of a still's points against the portrait's, each failing by name."""
    L = {**LIMITS, **(limits or {})}
    p, q = np.asarray(p, float), np.asarray(q, float)
    fails, rat = [], {}
    rs, rq = ratios(p), ratios(q)
    for k in rs:
        share = rs[k] / max(rq[k], 1e-9)
        rat[k] = {"still": round(rs[k], 3), "portrait": round(rq[k], 3), "share": round(share, 3)}
        if abs(share - 1) > L["ratio_off"]:
            w = RATIO_WORDS[k][0 if share < 1 else 1]
            fails.append(f"{name}: the face is {w} than the portrait's ({k.replace('_', ' ')} {rs[k]:.3f} against "
                         f"{rq[k]:.3f}, {share - 1:+.0%})")
    ov = outline_overlap(p, q)
    if ov < L["outline_overlap"]:
        fails.append(f"{name}: the face's outline overlaps the portrait's by {ov:.0%} (limit {L['outline_overlap']:.0%})")
    return {"proportions": rat, "outline_overlap": round(ov, 3), "fails": fails}


def light_moves(p_flat: np.ndarray, p_lit: np.ndarray, name: str = "front", limits: dict | None = None) -> dict:
    """How far the light moves the measure: each proportion on the lit still as a share of the flat still's, and the
    two outlines' overlap. `moved` names those over the limit; `says` puts it in a sentence. Never a fail of the head:
    it is the reason the lit still's shape is not the one judged."""
    L = {**LIMITS, **(limits or {})}
    rf, rl = ratios(np.asarray(p_flat, float)), ratios(np.asarray(p_lit, float))
    rows, moved = {}, []
    for k in rf:
        share = rl[k] / max(rf[k], 1e-9)
        rows[k] = {"flat": round(rf[k], 3), "lit": round(rl[k], 3), "share": round(share, 3)}
        if abs(share - 1) > L["light_moves"]:
            moved.append(k)
    ov = outline_overlap(np.asarray(p_lit, float), np.asarray(p_flat, float))
    says = []
    if ov < L["light_outline"]:
        moved.append("outline")
    if moved:
        k = max(rows, key=lambda x: abs(rows[x]["share"] - 1))
        says.append(f"{name}: the light moves the face's measured shape (the lit still's outline overlaps the unlit "
                    f"one's by {ov:.0%}; {k.replace('_', ' ')} {rows[k]['lit']} lit against {rows[k]['flat']} with no "
                    f"light, {rows[k]['share'] - 1:+.0%}): the shape is judged on the still with no light")
    return {"proportions": rows, "outline_overlap": round(ov, 3), "moved": moved, "says": says}


def flat_still(run_dir) -> Path | None:
    for n in ("front_flat.png", "kit_front_flat.png", "look_front_flat.png"):
        f = Path(run_dir) / n
        if f.is_file():
            return f
    return None


def judge(run_dir, portrait_pts, detect, lit_pts=None, limits: dict | None = None) -> dict:
    """A run's face shape, from its flat still. `detect(rgb) -> points or None` is the caller's face finder;
    `lit_pts` the points already found on the lit front still (for light_moves). When the run has no flat still, or no
    face is found in it, `on` says "lit" and the caller's own lit measure stands, said."""
    from PIL import Image
    out = {"on": "lit", "shape": None, "light": None, "fails": [], "says": []}
    f = flat_still(run_dir)
    if f is None:
        out["says"].append("front: this run drew no still without light (front_flat): the face's shape is measured on "
                           "the lit still, which moves with the light")
        return out
    rgb = np.asarray(Image.open(f).convert("RGB"))
    p = detect(rgb)
    if p is None:
        out["says"].append(f"{f.stem}: no face found in the still without light: the shape is measured on the lit still")
        return out
    out["on"] = f.stem
    out["points"] = np.round(np.asarray(p, float), 1).tolist()
    if portrait_pts is not None:
        out["shape"] = shape(p, portrait_pts, f.stem, limits)
        out["fails"] += out["shape"]["fails"]
    if lit_pts is not None:
        out["light"] = light_moves(p, lit_pts, "front", limits)
        out["says"] += out["light"]["says"]
    LOG.info("face shape %s: on %s, fails %s, light moved %s", run_dir, out["on"], out["fails"],
             (out["light"] or {}).get("moved"))
    return out
