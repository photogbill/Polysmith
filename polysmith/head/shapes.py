"""head.eyes (H6), head.mouth (H7) and head.shapes (H8): the eyes and mouth set, and the template's expression shapes
carried onto the wrapped head and checked.

Carrying a shape: the template's shapes are movements on the template's neutral face. Each vertex's movement is turned
and scaled as the fit turned and scaled the whole template, then scaled by its own neighbourhood's change of size (a
narrow face's smile is shorter). Turning each vertex by its own neighbourhood's rotation was tried on the first subject
and tore the lips: at the lip margin the rings take in the mouth socket, which is carried more loosely, and their
rotations come out wrong by up to a right angle.
Written here from the idea of deformation transfer (Sumner and Popovic 2004, university authors) in its simplest
per-vertex form; no code taken. Ledger key: polysmith_head_shapes, with its patent look (a family of patents on
real-time face tracking claims expression transfer inside a tracking system; this is not that, and its claims were not
read: recorded, no judgement made).

Names (section 5.1): the 52 ARKit names and 15 visemes. The kit has a left and right browInnerUp and cheekPuff (summed
into ARKit's one), no tongueOut (made here by rule: the tongue's front pushed forward with the jaw a little open), and
no visemes (made here by rule as mixes of the ARKit shapes, the usual mapping for the Oculus viseme set). Rule-made
shapes are listed as such in every answer.
"""
from __future__ import annotations

import numpy as np

from . import landmarks as lmk
from . import template as tm

# Oculus/Meta viseme set as ARKit mixes (made by rule)
VISEMES = {
    "viseme_sil": {},
    "viseme_PP": {"mouthClose": 0.6, "mouthPress_L": 0.5, "mouthPress_R": 0.5, "jawOpen": 0.05},
    "viseme_FF": {"mouthRollLower": 0.55, "mouthUpperUp_L": 0.25, "mouthUpperUp_R": 0.25, "jawOpen": 0.1},
    "viseme_TH": {"jawOpen": 0.2, "tongueOut": 0.35, "mouthUpperUp_L": 0.1, "mouthUpperUp_R": 0.1},
    "viseme_DD": {"jawOpen": 0.25, "mouthStretch_L": 0.15, "mouthStretch_R": 0.15},
    "viseme_kk": {"jawOpen": 0.3, "mouthStretch_L": 0.2, "mouthStretch_R": 0.2},
    "viseme_CH": {"jawOpen": 0.15, "mouthFunnel": 0.45, "mouthShrugUpper": 0.2},
    "viseme_SS": {"jawOpen": 0.08, "mouthStretch_L": 0.35, "mouthStretch_R": 0.35, "mouthSmile_L": 0.15, "mouthSmile_R": 0.15},
    "viseme_nn": {"jawOpen": 0.18, "mouthClose": 0.1, "mouthStretch_L": 0.1, "mouthStretch_R": 0.1},
    "viseme_RR": {"jawOpen": 0.15, "mouthFunnel": 0.3, "mouthPucker": 0.25},
    "viseme_aa": {"jawOpen": 0.6, "mouthLowerDown_L": 0.2, "mouthLowerDown_R": 0.2},
    "viseme_E": {"jawOpen": 0.3, "mouthStretch_L": 0.35, "mouthStretch_R": 0.35, "mouthSmile_L": 0.15, "mouthSmile_R": 0.15},
    "viseme_ih": {"jawOpen": 0.2, "mouthStretch_L": 0.25, "mouthStretch_R": 0.25},
    "viseme_oh": {"jawOpen": 0.4, "mouthFunnel": 0.55, "mouthPucker": 0.15},
    "viseme_ou": {"jawOpen": 0.15, "mouthPucker": 0.75, "mouthFunnel": 0.25},
}
EYE_COVER = ["face", "head_neck", "eye_socket_L", "eye_socket_R"]   # a template names its own (template "eye_cover")
GAMEPLAY_SHAPES = ["eyeBlink_L", "eyeBlink_R", "jawOpen", "mouthSmile_L", "mouthSmile_R", "browInnerUp", "browDown_L",
                   "browDown_R", "mouthFunnel", "mouthPucker", "viseme_aa", "viseme_E", "viseme_oh", "viseme_PP"]


# ------------------------------------------------------------------------------------------------ local frames
def ring_rotations(P_ref: np.ndarray, P_new: np.ndarray, F: np.ndarray):
    """Per vertex: the rotation and scale that take its one-ring on P_ref onto its one-ring on P_new."""
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]], F[:, [1, 0]], F[:, [2, 1]], F[:, [0, 2]]])
    a, b = E[:, 0], E[:, 1]
    er = P_ref[b] - P_ref[a]
    en = P_new[b] - P_new[a]
    n = len(P_ref)
    C = np.zeros((n, 3, 3))
    np.add.at(C, a, np.einsum("ei,ej->eij", en, er))
    lr = np.zeros(n)
    ln = np.zeros(n)
    np.add.at(lr, a, (er ** 2).sum(1))
    np.add.at(ln, a, (en ** 2).sum(1))
    U, S, Vt = np.linalg.svd(C)
    d = np.sign(np.linalg.det(U @ Vt))
    U[:, :, 2] *= d[:, None]
    R = U @ Vt
    scale = np.sqrt(ln / np.maximum(lr, 1e-18))
    lonely = lr <= 0
    R[lonely] = np.eye(3)
    scale[lonely] = 1.0
    return R, np.clip(scale, 0.75, 1.33)


def carry_shapes(t: dict, P_ref: np.ndarray, P_fit: np.ndarray, rig: dict) -> dict:
    """Every template shape carried onto the fitted head. rig: the fit's similarity (scale, rotation) that took the
    template into the aligned frame (P_ref)."""
    s0 = float(rig["scale"])
    R0 = np.asarray(rig["rotation"], float)
    _, sc = ring_rotations(P_ref, P_fit, t["F"])
    out = {}
    for name, d in t["shapes"].items():
        out[name] = (s0 * d @ R0.T) * sc[:, None]               # the fit's own turn and scale, then the ring's size
    return out


def arkit_set(shapes: dict, t: dict, P: np.ndarray) -> tuple[dict, list[str]]:
    """The 52 ARKit names (and the kit's pupil shapes kept under their own names), plus which were made by rule."""
    out, rule = {}, []
    for k, v in shapes.items():
        if k in tm.ARKIT:
            out[k] = v
        elif k.startswith("PupilDilate"):
            out[k] = v
    for both in ("browInnerUp", "cheekPuff"):
        if f"{both}_L" in shapes and f"{both}_R" in shapes:
            out[both] = shapes[f"{both}_L"] + shapes[f"{both}_R"]
    if "tongueOut" not in out:
        out["tongueOut"] = tongue_out(t, P, shapes.get("jawOpen"))
        rule.append("tongueOut")
    return out, rule


def tongue_out(t: dict, P: np.ndarray, jaw_open: np.ndarray | None) -> np.ndarray:
    """By rule: the jaw a third open, and the tongue's front half pushed forward and a little down, most at the tip."""
    d = np.zeros_like(P)
    if jaw_open is not None:
        d += 0.35 * jaw_open
    gt = t["parts"]["gums_tongue"]
    teeth = P[t["parts"]["teeth"]]
    mid_y = float(np.median(teeth[:, 1]))
    width = float(np.ptp(teeth[:, 0]))
    cx = float(np.mean(teeth[:, 0]))
    G = P[gt]
    # the tongue: the gums-and-tongue vertices below the teeth's middle and inside the lower teeth's arch
    tongue = (G[:, 1] < mid_y) & (np.abs(G[:, 0] - cx) < 0.32 * width)
    if tongue.any():
        z0, z1 = float(G[tongue, 2].min()), float(G[tongue, 2].max())
        f = np.clip((G[:, 2] - z0) / max(z1 - z0, 1e-9), 0, 1) ** 1.5 * tongue
        push = 0.55 * width
        d[gt, 2] += f * push
        d[gt, 1] -= f * 0.12 * width
        if jaw_open is not None:
            d[gt] += (f[:, None] * 0.35) * jaw_open[gt]
    return d


def visemes(arkit: dict) -> dict:
    out = {}
    for name, mix in VISEMES.items():
        d = None
        for k, w in mix.items():
            if k in arkit:
                d = arkit[k] * w if d is None else d + arkit[k] * w
        out[name] = d if d is not None else np.zeros_like(next(iter(arkit.values())))
    return out


# ------------------------------------------------------------------------------------------------ eyes and mouth
def eyeball_sphere(P: np.ndarray, ids: np.ndarray):
    c = P[ids].mean(0)
    r = float(np.median(np.linalg.norm(P[ids] - c, axis=1)))
    return c, r


def place_eyeballs(t: dict, P: np.ndarray, tpl_vid, rig: dict) -> tuple[np.ndarray, dict]:
    """Each eyeball set where the template has it relative to its own lid margin (the ring of the eye's opening), scaled
    and turned as the fit scaled and turned the template: the lids then close over it as the template's do."""
    P = P.copy()
    s0 = float(rig.get("scale") or 1.0)
    R0 = np.asarray(rig.get("rotation") or np.eye(3), float)
    info = {}
    for side, ring in (("L", lmk.EYE_L_RING), ("R", lmk.EYE_R_RING)):
        ids = np.array([tpl_vid[k] for k in ring if tpl_vid[k] >= 0])
        if len(ids) < 8:
            continue
        ball = t["parts"][f"eyeball_{side}"]
        off_t = t["P"][ball].mean(0) - t["P"][ids].mean(0)          # the template's ball centre from its margin ring
        want = P[ids].mean(0) + s0 * (R0 @ off_t)
        now = P[ball].mean(0)
        P[ball] += want - now
        info[side] = {"moved_mm": round(float(np.linalg.norm(want - now)) * 1000, 2)}
    return P, info


def seat_lids(t: dict, P: np.ndarray, tpl_vid, gap_m: float = 0.0004) -> tuple[np.ndarray, dict]:
    """The lids closed onto the eyeballs: each lid-rim and eye-socket vertex inside an eyeball's sphere is pushed out to it
    (no poke-through); each lid-rim vertex standing off the ball by more than a little is drawn back to it (no gap)."""
    P = P.copy()
    info = {}
    for side, ring in (("L", lmk.EYE_L_RING), ("R", lmk.EYE_R_RING)):
        c, r = eyeball_sphere(P, t["parts"][f"eyeball_{side}"])
        rim = np.array([tpl_vid[k] for k in ring if tpl_vid[k] >= 0])
        # the rims' near neighbours too (the lid's inner edge is several vertices deep)
        near = np.nonzero(np.linalg.norm(P - c, axis=1) < r * 1.35)[0]
        near = near[np.isin(near, np.r_[t["parts"]["face"], t["parts"][f"eye_socket_{side}"]])]
        d = np.linalg.norm(P[near] - c, axis=1)
        inside = d < r + gap_m * 0.5
        P[near[inside]] = c + (P[near[inside]] - c) / d[inside, None] * (r + gap_m)
        dr = np.linalg.norm(P[rim] - c, axis=1)
        off = dr - r
        far = (off > 3 * gap_m) & (off < 0.25 * r)
        P[rim[far]] = c + (P[rim[far]] - c) / dr[far, None] * (r + gap_m)
        info[side] = {"pushed_out": int(inside.sum()), "drawn_in": int(far.sum()), "radius_mm": round(r * 1000, 2),
                      "rim_gap_mm_max_after": round(float((np.linalg.norm(P[rim] - c, axis=1) - r).max()) * 1000, 3)}
    return P, info


def clear_sockets(t: dict, P: np.ndarray, gap_m: float = 0.0004) -> tuple[np.ndarray, dict]:
    """No eye socket inside its eyeball. An eyeball set deeper (seat_eyeball_depth) runs into the socket's lining
    behind it, and through the pupil, which is a hole into the ball, the lining showed as a pale dot. Every socket
    vertex inside its ball's sphere is moved out onto it, a little past."""
    P = P.copy()
    info = {}
    for side in ("L", "R"):
        key = f"eye_socket_{side}"
        if key not in t["parts"] or not len(t["parts"][key]):
            continue
        from .export import eye_axis
        ax = eye_axis(t, P, side)                         # the outer shell's own sphere (the cornea's bulge left out)
        c, r = ax["c"], ax["r_outer"]
        ids = t["parts"][key]
        d = np.linalg.norm(P[ids] - c, axis=1)
        # only behind the ball's middle (where a look through the pupil lands); the socket's front meets the lids and
        # stays where head.eyes seated it
        behind = (P[ids] - c) @ ax["fwd"] < 0
        inside = (d < r + gap_m) & behind
        P[ids[inside]] = c + (P[ids[inside]] - c) / np.maximum(d[inside, None], 1e-9) * (r + gap_m)
        info[side] = int(inside.sum())
    return P, info


def iris_colour(portrait: np.ndarray, lm2d: np.ndarray) -> tuple[list, dict]:
    """The iris colour from the portrait: the ring between the pupil and the iris's edge (MediaPipe's iris points 468..477),
    its median, leaving out the brightest tenth (reflections) and the darkest fifth (pupil, lashes)."""
    h, w = portrait.shape[:2]
    cols = []
    for c_id, edge in ((468, (469, 470, 471, 472)), (473, (474, 475, 476, 477))):
        c = lm2d[c_id]
        r = float(np.mean([np.linalg.norm(lm2d[k] - c) for k in edge]))
        if r < 2:
            continue
        ys, xs = np.mgrid[max(0, int(c[1] - r)): min(h, int(c[1] + r) + 1), max(0, int(c[0] - r)): min(w, int(c[0] + r) + 1)]
        dd = np.hypot(xs - c[0], ys - c[1])
        ring = (dd > 0.45 * r) & (dd < 0.92 * r)
        px = portrait[ys[ring], xs[ring]].astype(float)
        if len(px) < 10:
            continue
        lum = px.mean(1)
        keep = (lum > np.percentile(lum, 20)) & (lum < np.percentile(lum, 90))
        cols.append(np.median(px[keep], 0))
    if not cols:
        return [90, 70, 55], {"found": False}
    c = np.mean(cols, 0)
    return [float(x) for x in c], {"found": True, "eyes_sampled": len(cols)}


def _incisor_gap(t: dict, P: np.ndarray, tpl_vid) -> float:
    """How far the upper lip's inner middle (MediaPipe 13) stands in front of the upper incisors' front."""
    up = t["parts"]["teeth_upper"]
    tz = P[up]
    cx = float(np.median(P[t["parts"]["teeth"], 0]))
    mid = np.abs(tz[:, 0] - cx) < 0.25 * float(np.ptp(tz[:, 0]))
    front = float(tz[mid, 2].max()) if mid.any() else float(tz[:, 2].max())
    v = tpl_vid[13]
    return float(P[v, 2]) - front if v >= 0 else 0.0


def seat_teeth(t: dict, P: np.ndarray, tpl_vid, scale: float = 1.0) -> tuple[np.ndarray, dict]:
    """Teeth behind the lips: the template's own gap between the upper lip's inside and the incisors (scaled as the fit
    scaled the template) is the measure; if the fitted head keeps less than half of it, the teeth, gums and tongue move
    back until three quarters of it is there."""
    P = P.copy()
    base = _incisor_gap(t, t["P"], tpl_vid) * scale
    gap = _incisor_gap(t, P, tpl_vid)
    moved = 0.0
    if base > 0 and gap < 0.5 * base:
        need = 0.75 * base - gap
        ids = np.r_[t["parts"]["teeth"], t["parts"]["gums_tongue"]]
        P[ids, 2] -= need
        moved = need
    k = 1000.0 / max(scale, 1e-9)                         # millimetres at real size (the fitted head is at the target's)
    return P, {"lip_to_incisors_mm": round(gap * k, 2), "template_gap_mm": round(base * k, 2),
               "moved_back_mm": round(moved * k, 2)}


# ------------------------------------------------------------------------------------------------ checks
def eye_showing(t: dict, P: np.ndarray, side: str, size: int = 256) -> int:
    """How many pixels of the eyeball show from the front, close on that eye (Polysmith's own renderer, the lids in front
    of it). Only what is opaque covers: the lashes are cut-out strands and the lids' shadow is see-through, so neither
    hides an eyeball in the engine (counting the lash cards as solid let a blink that left a slit pass its check)."""
    from ..geom import cameras
    ball = t["parts"][f"eyeball_{side}"]
    c = P[ball].mean(0)
    r = float(np.median(np.linalg.norm(P[ball] - c, axis=1)))
    fi = tm.faces_of(t, list(t.get("eye_cover") or EYE_COVER) + [f"eyeball_{side}"])
    cam = {"kind": "ortho", "eye": (c + [0, 0, r * 8]).tolist(), "target": c.tolist(), "up": [0, 1, 0],
           "ortho_size": r * 3.0, "size": size}
    face_at, _ = cameras.id_buffer(P, t["F"][fi], cam)
    is_ball = np.isin(fi, tm.faces_of(t, [f"eyeball_{side}"]))
    return int(is_ball[face_at[face_at >= 0]].sum())


def fit_blinks(t: dict, P: np.ndarray, shapes: dict, limit: float = 1.8) -> dict:
    """Each eyeBlink checked by looking (the eyeball's pixels seen from the front must be under 2% of the open eye's) and,
    if it falls short, lengthened in steps of 12% up to `limit`. head.eyes has already set each eyeball's depth so the
    template's own blink covers it. Changes `shapes` in place."""
    out = {}
    for side in ("L", "R"):
        k = f"eyeBlink_{side}"
        if k not in shapes:
            continue
        base = shapes[k].copy()
        open_px = max(eye_showing(t, P, side), 1)
        f = 1.0
        share = eye_showing(t, P + base, side) / open_px
        while share >= 0.02 and f * 1.12 <= limit:
            f *= 1.12
            share = eye_showing(t, P + base * f, side) / open_px
        shapes[k] = base * f
        out[side] = {"lengthened_by": round(f, 3), "share_left": round(share, 4)}
    return out


def seat_eyeball_depth(t: dict, P: np.ndarray, blink: dict, scale: float, step_m: float = 0.0005,
                       most_m: float = 0.004) -> tuple[np.ndarray, dict]:
    """Each eyeball moved back, half a millimetre at a time (real size: times the fit's scale) and at most 4 mm, until the
    template's own blink, carried onto this face, covers it (under 2% of the open eye's pixels still showing)."""
    P = P.copy()
    out = {}
    for side in ("L", "R"):
        k = f"eyeBlink_{side}"
        if k not in blink:
            continue
        ball = t["parts"][f"eyeball_{side}"]
        back = 0.0
        open_px = max(eye_showing(t, P, side), 1)
        share = eye_showing(t, P + blink[k], side) / open_px
        while share >= 0.02 and back + step_m <= most_m + 1e-9:
            back += step_m
            P[ball, 2] -= step_m * scale
            share = eye_showing(t, P + blink[k], side) / open_px
        out[side] = {"moved_back_mm_real_size": round(back * 1000, 2), "share_left_in_blink": round(share, 4)}
    return P, out


def checks(t: dict, P: np.ndarray, shapes: dict, tpl_vid, scale: float = 1.0) -> dict:
    """Millimetres are at real size: the fitted head is at the likeness target's scale, `scale` times the template's.
    Each shape checked (section 5.1, H8): a blink closes and no eyeball shows through a lid (the eyeball's pixels seen
    from the front, close: under 2% of the open eye's left in the blink); the jaw opens the lips; the teeth do not cross
    the lips at rest or with the jaw open."""
    v = lambda k: tpl_vid[lmk.NAMED[k]]
    io = float(np.linalg.norm(P[v("eye_L_outer")] - P[v("eye_R_outer")])) * 0.75
    out = {}
    for side in ("L", "R"):
        k = f"eyeBlink_{side}"
        if k in shapes:
            open_px = eye_showing(t, P, side)
            shut_px = eye_showing(t, P + shapes[k], side)
            share = shut_px / max(open_px, 1)
            out[k] = {"eyeball_pixels_open": open_px, "eyeball_pixels_in_blink": shut_px, "share_left": round(share, 4),
                      "closes": share < 0.02, "clean": share < 0.02}
    if "jawOpen" in shapes and v("lip_upper") >= 0:
        Q = P + shapes["jawOpen"]
        g0 = float(np.linalg.norm(P[v("lip_upper")] - P[v("lip_lower")]))
        g1 = float(np.linalg.norm(Q[v("lip_upper")] - Q[v("lip_lower")]))
        k = 1000.0 / max(scale, 1e-9)                     # millimetres at real size
        out["jawOpen"] = {"lip_gap_rest_mm": round(g0 * k, 2), "lip_gap_open_mm": round(g1 * k, 2),
                          "opens": g1 - g0 > 0.25 * io, "clean": g1 - g0 > 0.25 * io}
    for nm, Q in (("rest", P), ("jawOpen", P + shapes.get("jawOpen", 0))):
        _, info = seat_teeth(t, Q, tpl_vid, scale)
        out[f"teeth_{nm}"] = {"lip_to_incisors_mm": info["lip_to_incisors_mm"], "clean": info["moved_back_mm"] == 0}
    out["all_clean"] = all(x.get("clean", True) for x in out.values() if isinstance(x, dict))
    return out
