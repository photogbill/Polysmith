"""The head set's stills judged as pictures (build R, block R1's part of R0: R0.2, R0.4, R0.5 and R0.6 on the head).

A number that passes while a still is plainly wrong is a bug in the number. These are measured on the engine's own
stills, beside the portrait, after the face's points are found in both (MediaPipe, as head.landmarks):

    R0.2  a picture   inside the skin (the face's outline less the eyes, brows, lips and nostrils): the share clipped to
                      white and the share at black. Over 2% white or 5% black fails by name.
    R0.4  likeness    the face's outline against the portrait's after aligning on the eye corners (overlap); the
                      proportions that make a face read (width to height, jaw to cheek, nose to lip, lip to chin) each as a
                      ratio of the portrait's; the colour of cheek, forehead and lips against the portrait's (CIELAB, the
                      lightness taken relative to the cheek, so the scene's light is not judged as the face); the band
                      round each eye, its darkness relative to the cheek against the portrait's same band.
    R0.5  eyes        where each iris sits in its opening (a share of the corner-to-corner width), the two compared
                      mirrored and each against the portrait's; how coloured the iris is against the portrait's.
    R0.6  patches     hard colour steps on the skin longer than 20 mm that are not a feature's edge (the pale patches on
                      the temples and the jaw; the seam).

The shared helpers for these (polysmith\\look\\) were not written when this file was; the measures live here, in the
head's own lane, to be folded into the shared ones later. Every number and every reason is returned and logged.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from . import landmarks as lmk

# MediaPipe face-mesh numbers used here
BROW_L = [276, 283, 282, 295, 285, 300, 293, 334, 296, 336]
BROW_R = [46, 53, 52, 65, 55, 70, 63, 105, 66, 107]
LIPS_OUTER = [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185]
NOSTRILS = [98, 327]
CHEEKS = [50, 280]
FOREHEAD = 151
IRIS_L, IRIS_R = 473, 468              # centres (the face's left eye is 362..263, its right 33..133)
PUPIL_MM = 63.0                        # the distance between the pupils, for millimetres in a still

LIMITS = {
    "white_share": 0.02, "black_share": 0.05,           # R0.2
    "outline_overlap": 0.90,                            # R0.4
    "ratio_off": 0.08,                                  # each proportion within 8% of the portrait's
    "skin_dE": 12.0, "lips_dE": 14.0,                   # CIELAB, the lightness relative to the cheek
    "eye_band_darker_L": 12.0,                          # the band round an eye no darker (against the cheek) than the portrait's by this
    "iris_share_apart": 0.08, "iris_share_off": 0.10, "iris_down_apart": 0.15, "eye_white_more": 0.15,   # R0.5
    "iris_chroma_share": 0.55,                          # the iris keeps at least this share of the portrait's chroma
    "patch_mm": 20.0, "patch_dE": 9.0,                  # R0.6
}
KIT_NAMES = {"three_quarter_left": "three_quarter", "eyes_close": "cheek_close"}
FACE_STILLS = ("front", "three_quarter_left", "three_quarter_right", "eyes_close", "smile")


# ------------------------------------------------------------------------------------------------ small pieces
def to_lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB 0..255 (..., 3) to CIELAB (D65)."""
    c = np.asarray(rgb, float)[..., :3] / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    M = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
    xyz = c @ M.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def polygon_mask(shape, pts) -> np.ndarray:
    from PIL import Image, ImageDraw
    im = Image.new("L", (int(shape[1]), int(shape[0])), 0)
    if len(pts) >= 3:
        ImageDraw.Draw(im).polygon([tuple(map(float, p)) for p in pts], fill=1)
    return np.asarray(im, bool)


def disc_mask(shape, c, r) -> np.ndarray:
    yy, xx = np.mgrid[:shape[0], :shape[1]]
    return (xx - c[0]) ** 2 + (yy - c[1]) ** 2 <= r * r


def grow(pts: np.ndarray, k: float) -> np.ndarray:
    c = pts.mean(0)
    return c + (pts - c) * k


def pupil_px(p: np.ndarray) -> float:
    return float(np.linalg.norm(p[IRIS_L] - p[IRIS_R]))


def masks(shape, p: np.ndarray) -> dict:
    """The face's regions in one picture from its 478 points."""
    face = polygon_mask(shape, p[lmk.FACE_OVAL])
    io = pupil_px(p)
    feat = np.zeros(shape[:2], bool)
    eyes = {}
    for side, ring in (("L", lmk.EYE_L_RING), ("R", lmk.EYE_R_RING)):
        opening = polygon_mask(shape, p[ring])
        band = polygon_mask(shape, grow(p[ring], 1.9)) & ~polygon_mask(shape, grow(p[ring], 1.15))
        eyes[side] = {"opening": opening, "band": band}
        feat |= polygon_mask(shape, grow(p[ring], 1.3))
    for brow in (BROW_L, BROW_R):
        feat |= polygon_mask(shape, grow(p[brow], 1.4))
    lips = polygon_mask(shape, p[LIPS_OUTER]) & ~polygon_mask(shape, p[lmk.LIPS_INNER])
    feat |= polygon_mask(shape, grow(p[LIPS_OUTER], 1.12))
    for k in NOSTRILS:
        feat |= disc_mask(shape, p[k], 0.14 * io)
    skin = face & ~feat
    cheeks = np.zeros(shape[:2], bool)
    for k in CHEEKS:
        cheeks |= disc_mask(shape, p[k], 0.12 * io)
    return {"face": face, "skin": skin, "features": feat, "lips": lips, "cheek": cheeks & skin,
            "forehead": disc_mask(shape, p[FOREHEAD], 0.15 * io) & skin, "eyes": eyes,
            "iris_L": disc_mask(shape, p[IRIS_L], 0.11 * io), "iris_R": disc_mask(shape, p[IRIS_R], 0.11 * io)}


def ratios(p: np.ndarray) -> dict:
    d = lambda a, b: float(np.linalg.norm(p[a] - p[b]))
    io = d(33, 263)
    return {"width_to_height": d(234, 454) / d(10, 152), "jaw_to_cheek": d(172, 397) / d(234, 454),
            "nose_to_lip": d(2, 13) / io, "lip_to_chin": d(14, 152) / io}


RATIO_WORDS = {"width_to_height": ("narrower", "wider"), "jaw_to_cheek": ("narrower in the jaw", "wider in the jaw"),
               "nose_to_lip": ("shorter from nose to lip", "longer from nose to lip"),
               "lip_to_chin": ("shorter from lip to chin", "longer from lip to chin")}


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


def outline_overlap(p: np.ndarray, q: np.ndarray, size: int = 600) -> float:
    """The face outlines' overlap (intersection over union) after p is laid onto q by the eye corners."""
    eyes = [33, 133, 362, 263]
    s, R, t = similarity_2d(p[eyes], q[eyes])
    pa = (s * p[lmk.FACE_OVAL] @ R.T) + t
    qa = q[lmk.FACE_OVAL]
    lo = np.minimum(pa.min(0), qa.min(0))
    k = (size - 1) / max(float((np.maximum(pa.max(0), qa.max(0)) - lo).max()), 1e-9)
    A = polygon_mask((size, size), (pa - lo) * k)
    B = polygon_mask((size, size), (qa - lo) * k)
    return float((A & B).sum() / max((A | B).sum(), 1))


def iris_share(p: np.ndarray) -> dict:
    """Where each iris sits between its corners: 0 at the outer corner, 1 at the inner (mirrored, so the two compare)."""
    out = {}
    for side, c, outer, inner in (("L", IRIS_L, 263, 362), ("R", IRIS_R, 33, 133)):
        a, b = p[outer], p[inner]
        v = b - a
        out[side] = float(np.dot(p[c] - a, v) / max(float(np.dot(v, v)), 1e-9))
    return out


LID_UP = {"L": 386, "R": 159}
LID_DOWN = {"L": 374, "R": 145}


def iris_from_pixels(lab: np.ndarray, p: np.ndarray, opening: np.ndarray, side: str) -> dict | None:
    """Where the iris is drawn in the still, found in the pixels (the detector's own iris points follow its idea of a
    face, not the picture): inside the opening, the coloured pixels that are neither the white of the eye nor black,
    weighted by their chroma. Returns its place as shares: across (0 outer corner, 1 inner) and down (0 the upper lid's
    middle, 1 the lower's)."""
    L, C = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    sclera = (L > 65) & (C < 14)
    cand = opening & ~sclera & (L > 14) & (C > 8)
    if cand.sum() < 15:
        return None
    ys, xs = np.nonzero(cand)
    w = C[cand]
    c = np.array([float((xs * w).sum() / w.sum()), float((ys * w).sum() / w.sum())])
    outer, inner = (263, 362) if side == "L" else (33, 133)
    a, b = p[outer], p[inner]
    v = b - a
    across = float(np.dot(c - a, v) / max(float(np.dot(v, v)), 1e-9))
    up, dn = p[LID_UP[side]], p[LID_DOWN[side]]
    u = dn - up
    down = float(np.dot(c - up, u) / max(float(np.dot(u, u)), 1e-9))
    return {"across": round(across, 3), "down": round(down, 3), "centre_px": [round(c[0], 1), round(c[1], 1)],
            "chroma": round(float(np.median(C[cand])), 1), "lab": [round(float(x), 1) for x in np.median(lab[cand], 0)],
            "pixels": int(cand.sum()), "white_share": round(float((opening & sclera).sum() / max(opening.sum(), 1)), 3)}


def mean_lab(lab: np.ndarray, m: np.ndarray):
    return None if m.sum() < 12 else lab[m].mean(0)


def chroma(lab) -> float:
    return float(math.hypot(lab[1], lab[2]))


def long_steps(rgb: np.ndarray, skin: np.ndarray, px_per_mm: float, dE: float, min_mm: float) -> dict:
    """Hard colour steps on the skin: pixels where the colour changes by more than dE across 3 pixels, joined into
    pieces; a piece longer than min_mm that is not a feature's edge is a patch's edge or a seam."""
    from scipy import ndimage
    lab = ndimage.gaussian_filter(to_lab(rgb), sigma=(1.0, 1.0, 0))
    gx = np.linalg.norm(lab[:, 3:] - lab[:, :-3], axis=-1)
    gy = np.linalg.norm(lab[3:] - lab[:-3], axis=-1)
    g = np.zeros(skin.shape)
    g[:, 1:-2] = np.maximum(g[:, 1:-2], gx)
    g[1:-2] = np.maximum(g[1:-2], gy)
    inner = ndimage.binary_erosion(skin, iterations=max(3, int(round(2 * px_per_mm))))
    edge = (g > dE) & inner
    lab_, n = ndimage.label(edge, structure=np.ones((3, 3)))
    pieces = []
    if n:
        for sl, i in zip(ndimage.find_objects(lab_), range(1, n + 1)):
            ys, xs = np.nonzero(lab_[sl] == i)
            if len(ys) < 5:
                continue
            ext = math.hypot(np.ptp(ys) + 1, np.ptp(xs) + 1) / px_per_mm
            if ext >= min_mm:
                pieces.append({"mm": round(ext, 1), "at_px": [int(sl[1].start + xs.mean()), int(sl[0].start + ys.mean())],
                               "pixels": int(len(ys))})
    pieces.sort(key=lambda d: -d["mm"])
    return {"pieces": pieces[:12], "count": len(pieces), "edge_share": round(float(edge.sum() / max(inner.sum(), 1)), 4)}


# ------------------------------------------------------------------------------------------------ one still
def judge_still(name: str, rgb: np.ndarray, p: np.ndarray, portrait: np.ndarray | None, q: np.ndarray | None,
                shape: bool, eyes: bool, front_lit: bool = True) -> dict:
    """The numbers for one still (p: its points) against the portrait (q: its points). Fails each by name."""
    L = LIMITS
    fails, says = [], []
    m = masks(rgb.shape, p)
    lab = to_lab(rgb)
    skin = m["skin"]
    n = max(int(skin.sum()), 1)
    white = float((rgb[..., :3].min(-1) >= 250)[skin].sum() / n)
    black = float((rgb[..., :3].max(-1) <= 20)[skin].sum() / n)
    r = {"still": name, "skin_pixels": int(skin.sum()), "white_share": round(white, 4), "black_share": round(black, 4)}
    if white > L["white_share"]:
        fails.append(f"{name}: skin clipped to white on {white:.1%} (limit {L['white_share']:.0%})")
    if black > L["black_share"]:
        fails.append(f"{name}: skin at black on {black:.1%} (limit {L['black_share']:.0%})")
    px_mm = pupil_px(p) / PUPIL_MM
    st = long_steps(rgb, m["face"] & ~m["features"], px_mm, L["patch_dE"], L["patch_mm"])
    r["patches"] = st
    if st["count"]:
        big = st["pieces"][0]
        fails.append(f"{name}: {st['count']} hard colour step(s) on the skin longer than {L['patch_mm']:.0f} mm "
                     f"(longest {big['mm']} mm at pixel {big['at_px']}): a patch's edge or a seam")
    if portrait is None or q is None:
        return {**r, "fails": fails, "says": says}
    mq = masks(portrait.shape, q)
    plab = to_lab(portrait)
    # colour, lightness against the cheek (the scene's light is not the face's colour)
    cs, cq = mean_lab(lab, m["cheek"]), mean_lab(plab, mq["cheek"])
    col = {}
    if cs is not None and cq is not None:
        for part, lim in (("forehead", L["skin_dE"]), ("lips", L["lips_dE"])):
            a, b = mean_lab(lab, m[part]), mean_lab(plab, mq[part])
            if a is None or b is None:
                continue
            a_rel, b_rel = a - [cs[0], 0, 0], b - [cq[0], 0, 0]
            if not front_lit:
                # a turned view: the key light falls on one side of the face, so its lightness against the cheek is the
                # scene's, not the skin's; the hue and the colour's strength are judged there, not the lightness
                a_rel, b_rel = a_rel * [0, 1, 1], b_rel * [0, 1, 1]
            dE = float(np.linalg.norm(a_rel - b_rel))
            col[part] = round(dE, 2)
            if dE > lim:
                fails.append(f"{name}: the {part}'s colour is {dE:.1f} from the portrait's (CIELAB, against the cheek; limit {lim:.0f})")
        dC = float(np.linalg.norm(cs[1:] - cq[1:]))
        col["cheek_ab"] = round(dC, 2)
        col["cheek_L_still_vs_portrait"] = [round(float(cs[0]), 1), round(float(cq[0]), 1)]
        if dC > L["skin_dE"]:
            fails.append(f"{name}: the cheek's hue is {dC:.1f} from the portrait's (CIELAB a*b*; limit {L['skin_dE']:.0f})")
        # the band round each eye, against the cheek
        bands = {}
        for side in ("L", "R") if front_lit else ():          # the band's darkness: the views lit from the front
            a = mean_lab(lab, m["eyes"][side]["band"] & ~m["eyes"][side]["opening"])
            b = mean_lab(plab, mq["eyes"][side]["band"] & ~mq["eyes"][side]["opening"])
            if a is None or b is None:
                continue
            darker = float((cq[0] - b[0]) - (cs[0] - a[0]))     # negative: the still's band is darker than the portrait's
            bands[side] = round(-darker, 2)
            if -darker > L["eye_band_darker_L"]:
                fails.append(f"{name}: the band round the face's {'left' if side == 'L' else 'right'} eye is {-darker:.0f} "
                             f"lightness units darker (against the cheek) than the portrait's: a dark ring")
        col["eye_band_darker_than_portrait"] = bands
    r["colour"] = col
    if shape:
        # proportions and the outline
        rs, rq = ratios(p), ratios(q)
        rat = {}
        for k in rs:
            share = rs[k] / max(rq[k], 1e-9)
            rat[k] = {"still": round(rs[k], 3), "portrait": round(rq[k], 3), "share": round(share, 3)}
            if abs(share - 1) > L["ratio_off"]:
                w = RATIO_WORDS[k][0 if share < 1 else 1]
                fails.append(f"{name}: the face is {w} than the portrait's ({k.replace('_', ' ')} {rs[k]:.3f} against "
                             f"{rq[k]:.3f}, {share - 1:+.0%})")
        r["proportions"] = rat
        ov = outline_overlap(p, q)
        r["outline_overlap"] = round(ov, 3)
        if ov < L["outline_overlap"]:
            fails.append(f"{name}: the face's outline overlaps the portrait's by {ov:.0%} (limit {L['outline_overlap']:.0%})")
    if eyes:
        # R0.5 the eyes from the still
        es, eq = iris_share(p), iris_share(q)
        r["iris_share"] = {"still": {k: round(v, 3) for k, v in es.items()}, "portrait": {k: round(v, 3) for k, v in eq.items()}}
        if abs(es["L"] - es["R"]) > L["iris_share_apart"]:
            fails.append(f"{name}: the eyes do not look the same way (iris at {es['L']:.2f} and {es['R']:.2f} of the "
                         f"opening, mirrored): one eye is turned")
        for side, wd in (("L", "left"), ("R", "right")):
            if abs(es[side] - eq[side]) > L["iris_share_off"]:
                fails.append(f"{name}: the face's {wd} iris sits at {es[side]:.2f} of its opening, the portrait's at "
                             f"{eq[side]:.2f}")
        # the iris as drawn (pixels), the two eyes mirrored and each against the portrait's
        px = {sd: iris_from_pixels(lab, p, m["eyes"][sd]["opening"], sd) for sd in ("L", "R")}
        pq = {sd: iris_from_pixels(plab, q, mq["eyes"][sd]["opening"], sd) for sd in ("L", "R")}
        r["iris_drawn"] = {"still": px, "portrait": pq}
        if px["L"] and px["R"]:
            da = abs(px["L"]["across"] - px["R"]["across"])
            dd = abs(px["L"]["down"] - px["R"]["down"])
            if da > L["iris_share_apart"]:
                fails.append(f"{name}: the irises as drawn sit at {px['L']['across']:.2f} and {px['R']['across']:.2f} "
                             f"across their openings (mirrored): the eyes do not look the same way")
            if dd > L["iris_down_apart"]:
                fails.append(f"{name}: the irises as drawn sit at {px['L']['down']:.2f} and {px['R']['down']:.2f} "
                             f"from lid to lid: one eye looks up or down against the other")
            for sd, wd in (("L", "left"), ("R", "right")):
                if pq[sd] and px[sd]["white_share"] - pq[sd]["white_share"] > L["eye_white_more"]:
                    fails.append(f"{name}: the face's {wd} eye shows white on {px[sd]['white_share']:.0%} of its opening, "
                                 f"the portrait's on {pq[sd]['white_share']:.0%}: the white too bright or too much of it (a staring eye: "
                                 f"the lids' shadow too weak, the iris too small or set off)")
                if pq[sd] and abs(px[sd]["across"] - pq[sd]["across"]) > L["iris_share_off"]:
                    fails.append(f"{name}: the face's {wd} iris is drawn at {px[sd]['across']:.2f} across its opening, "
                                 f"the portrait's at {pq[sd]['across']:.2f}")
        ir = {}
        for side in ("L", "R"):
            a, b = px.get(side), pq.get(side)
            if not a or not b:
                continue
            share = a["chroma"] / max(b["chroma"], 1e-6)
            ir[side] = {"still_lab": a["lab"], "portrait_lab": b["lab"], "chroma_share": round(share, 3)}
            if share < L["iris_chroma_share"]:
                fails.append(f"{name}: the face's {'left' if side == 'L' else 'right'} iris is greyer than the portrait's "
                             f"(chroma {a['chroma']:.0f} against {b['chroma']:.0f}, its own pixels)")
        r["iris"] = ir
    return {**r, "fails": fails, "says": says}


# ------------------------------------------------------------------------------------------------ a run
def judge_run(run_dir: Path, portrait_file: Path | None, portrait_pts=None, say=None, det=None) -> dict:
    """Every face still of a head-set run judged; writes look_numbers.json beside the stills."""
    from PIL import Image
    say = say or (lambda m: None)
    run_dir = Path(run_dir)
    portrait = q = None
    if portrait_file and Path(portrait_file).is_file():
        portrait = np.asarray(Image.open(portrait_file).convert("RGB"))
        q = np.asarray(portrait_pts, float) if portrait_pts is not None else lmk.detect(portrait, det)
    det = det or lmk.detector()
    stills, fails, says = {}, [], []
    for name in FACE_STILLS:
        f = run_dir / f"{name}.png"
        if not f.is_file():                          # the engine kit's own stills carry a prefix (kit_front.png ...)
            f = run_dir / f"kit_{KIT_NAMES.get(name, name)}.png"
        if not f.is_file():
            continue
        rgb = np.asarray(Image.open(f).convert("RGB"))
        p = lmk.detect(rgb, det)
        if p is None:
            says.append(f"{name}: no face found in the still: not measured as a picture")
            stills[name] = {"found": False}
            continue
        # the front judges everything; the eyes' close-up its eyes; the three-quarters and the smile colour and picture
        r = judge_still(name, rgb, p, portrait, q, shape=(name == "front"), eyes=name in ("front", "eyes_close"),
                        front_lit=name in ("front", "eyes_close", "smile"))
        r["points"] = np.round(p, 1).tolist()
        stills[name] = r
        fails += r["fails"]
        says += r["says"]
        say(f"look_head: {name}: {len(r['fails'])} fail(s)" + (f" - {r['fails'][0]}" if r["fails"] else ""))
    out = {"limits": LIMITS, "stills": stills, "fails": fails, "says": says,
           "portrait": None if portrait_file is None else Path(portrait_file).name}
    (run_dir / "look_numbers.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    return out
