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

from .. import log
from . import landmarks as lmk
from . import template as tm

LOG = log.get("polysmith.head.shapes")

# Oculus/Meta viseme set as ARKit mixes (made by rule)
VISEMES = {
    "viseme_sil": {},
    # build P: mouthClose is jawOpen's own counterpart (it shuts the lips over a jaw that is open by the same weight) and
    # is never given more weight than jawOpen has: at 0.6 over a jaw open 0.05 it drove the lips 10 mm through each other
    # on the template as it ships (15 mm on a fitted head), the "smeared, swollen" shut-lip shape
    "viseme_PP": {"mouthClose": 0.05, "mouthPress_L": 0.5, "mouthPress_R": 0.5, "jawOpen": 0.05},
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


def mirror_twins(t: dict, tol: float = 0.15) -> np.ndarray:
    """Each template vertex's mirror twin across its middle (x), or -1; tol as a share of the median edge length."""
    from scipy.spatial import cKDTree
    P = t["P"]
    E = t["F"][:, [0, 1]]
    edge = float(np.median(np.linalg.norm(P[E[:, 0]] - P[E[:, 1]], axis=1)))
    mid = float(np.median(P[:, 0]))
    M = P.copy()
    M[:, 0] = 2 * mid - M[:, 0]
    d, j = cKDTree(P).query(M)
    return np.where(d < tol * edge, j, -1)


MOUTH_ONE_SIZE = {"whole": 0.7,     # within this many mouth widths of the lips' inner line the mouth moves at one size
                  "none": 1.2,      # and each point at its own again beyond this
                  "read_from": 0.35,  # the one size is the skin's median between this
                  "read_to": 0.9}     # and this many mouth widths from the line (off the lips themselves)


def mouth_one_size(t: dict, P_ref: np.ndarray, sc: np.ndarray, tpl_vid) -> tuple[np.ndarray, dict]:
    """Round the mouth every point takes one size, the skin's own round the lips, and the mouth's lining takes it whole.
    A fit leaves the rings on the lips' inner line stretched or crushed (0.78 to the limit of 1.33 on one head, side by
    side), and a shape carried by each point's own ring then tears the mouth: the open jaw took the lower lip's inner
    line down half as far again as the lower teeth, in a notch, and the lining it is joined to came out through the skin
    under the lip. The jaw is one turn: lips, lining and teeth must open by the same measure."""
    ring = np.asarray(tpl_vid)[lmk.LIPS_INNER]
    if (ring < 0).any():
        return sc, {"done": False, "why": "the lips' inner line is not all on the template"}
    L = MOUTH_ONE_SIZE
    width = float(np.ptp(P_ref[ring, 0]))
    skin = np.asarray(t["parts"]["face"])
    d = np.sqrt(((P_ref[skin][:, None, :] - P_ref[ring][None, :, :]) ** 2).sum(-1)).min(1) / max(width, 1e-9)
    read = (d >= L["read_from"]) & (d <= L["read_to"])
    if int(read.sum()) < 20:
        return sc, {"done": False, "why": "too little skin round the lips to read a size from"}
    one = float(np.median(sc[skin[read]]))
    u = np.clip((d - L["whole"]) / (L["none"] - L["whole"]), 0.0, 1.0)
    w = 1.0 - u * u * (3 - 2 * u)
    out = sc.copy()
    before = sc[ring].copy()
    out[skin] = w * one + (1.0 - w) * sc[skin]
    lining = np.asarray(t["parts"].get("mouth_socket", np.zeros(0, np.int64)), np.int64)
    out[lining] = one
    return out, {"done": True, "size": round(one, 4), "lips_line_before": [round(float(before.min()), 3),
                                                                             round(float(before.max()), 3)],
                 "skin_points_whole": int((w >= 1.0).sum()), "lining_points": int(len(lining))}


def carry_shapes(t: dict, P_ref: np.ndarray, P_fit: np.ndarray, rig: dict, tpl_vid=None, said: dict | None = None) -> dict:
    """Every template shape carried onto the fitted head. rig: the fit's similarity (scale, rotation) that took the
    template into the aligned frame (P_ref). With tpl_vid (the template's own landmark vertices) the mouth is carried at
    one size (mouth_one_size); `said`, when given, is filled with what that did."""
    s0 = float(rig["scale"])
    R0 = np.asarray(rig["rotation"], float)
    _, sc = ring_rotations(P_ref, P_fit, t["F"])
    # build R, R1.5: the ring's size taken as the mean of each vertex's and its mirror twin's (on the template's own
    # neutral, which is mirror-true), so a shape that is symmetric on the template stays symmetric on the head: a fit
    # that is a little wider on one side had pulled the jaw and the visemes toward it
    sc = sc * 1.0
    tw = mirror_twins(t)
    ok = tw >= 0
    sc[ok] = 0.5 * (sc[ok] + sc[tw[ok]])
    if tpl_vid is not None:
        sc, did = mouth_one_size(t, P_ref, sc, tpl_vid)
        if said is not None:
            said.update(did)
        LOG.info("carry_shapes: the mouth at one size: %s", did)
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


def _behind_skin(t: dict, P: np.ndarray, ball: np.ndarray, ring_ids: np.ndarray, most_mm: float = 10.0) -> float:
    from scipy.spatial import Delaunay
    from .fit import _skin_frame
    skin, N, tree, unit_mm = _skin_frame(t, P)
    ring2 = P[ring_ids][:, :2]
    hull = Delaunay(ring2)
    outside = hull.find_simplex(P[ball][:, :2]) < 0
    if not outside.any():
        return 0.0
    _, j = tree.query(P[ball[outside]], k=1)
    d = ((P[ball[outside]] - P[skin][j]) * N[j]).sum(1) * unit_mm
    if d.max() <= 0.3:                                       # nothing of it stands out of the skin round its opening
        return 0.0
    back = min(float(d.max() + 0.8), most_mm) / unit_mm
    P[ball, 2] -= back
    return round(back * unit_mm, 2)


def seat_lids(t: dict, P: np.ndarray, tpl_vid, gap_m: float = 0.0004) -> tuple[np.ndarray, dict]:
    """The lids closed onto the eyeballs: each lid-rim and eye-socket vertex inside an eyeball's sphere is pushed out to it
    (no poke-through); each lid-rim vertex standing off the ball by more than a little is drawn back to it (no gap)."""
    P = P.copy()
    info = {}
    for side, ring in (("L", lmk.EYE_L_RING), ("R", lmk.EYE_R_RING)):
        rim = np.array([tpl_vid[k] for k in ring if tpl_vid[k] >= 0])
        back = 0.0
        if t.get("made_here") and len(rim) >= 6:
            # build R, R1.6: on the second template the ball stood through the cheek and the skin round it was pushed
            # out over it (a pale disc round the eye): the ball goes back behind the skin first
            back = _behind_skin(t, P, t["parts"][f"eyeball_{side}"], rim)
        c, r = eyeball_sphere(P, t["parts"][f"eyeball_{side}"])
        # the rims' near neighbours too (the lid's inner edge is several vertices deep)
        near = np.nonzero(np.linalg.norm(P - c, axis=1) < r * 1.35)[0]
        near = near[np.isin(near, np.r_[t["parts"]["face"], t["parts"][f"eye_socket_{side}"]])]
        if t.get("made_here") and len(rim) >= 6:            # only what lies within the opening, seen from the front
            from scipy.spatial import Delaunay
            inside_ring = Delaunay(P[rim][:, :2]).find_simplex(P[near][:, :2]) >= 0
            near = near[inside_ring | np.isin(near, t["parts"][f"eye_socket_{side}"])]
        d = np.linalg.norm(P[near] - c, axis=1)
        inside = d < r + gap_m * 0.5
        P[near[inside]] = c + (P[near[inside]] - c) / d[inside, None] * (r + gap_m)
        dr = np.linalg.norm(P[rim] - c, axis=1)
        off = dr - r
        far = (off > 3 * gap_m) & (off < 0.25 * r)
        P[rim[far]] = c + (P[rim[far]] - c) / dr[far, None] * (r + gap_m)
        info[side] = {"pushed_out": int(inside.sum()), "drawn_in": int(far.sum()), "radius_mm": round(r * 1000, 2),
                      "ball_set_back_mm": back,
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


# build P, P1/P7: the teeth's rows by the lips' line
ROWS = {
    "hidden_mm": 0.3,       # at rest each row's edge stays this far behind its own lip's edge: lips that do not quite
                            # seal (a slit under a millimetre) must show the mouth's dark, not a white line (build P:
                            # 1.2 was tried for the tips seen in the refitted head's slit; they stayed, and a half-open
                            # mouth then showed the upper row on 43% of its width, not a row: taken back)
    "most_teeth_mm": 4.0,   # a row never comes toward the opening further than this as the jaw opens
    "show_mm": 5.0,         # with the jaw full open the upper row clears its lip by this much (a shape is played at
                            # part weight too: the open vowels hold the jaw 0.4 to 0.6 open and must still show a row)
    "show_lower_mm": 3.5,   # and the lower row its lip by this much
    "lip_over_mm": 2.5,     # a lip is put back at most this far past where it rests against its row
    "near_mm": 6.0,         # a lip's skin this near its inner line moves whole with the correction
    "far_mm": 20.0,         # and none of it beyond this
}


def _upper_half(t: dict, ids: np.ndarray) -> np.ndarray:
    """Which of the gums-and-tongue points go with the upper teeth (the fit's own split: above the teeth's middle on the
    template as it ships)."""
    T = t["P"]
    return ids[T[ids, 1] >= float(np.median(T[t["parts"]["teeth"], 1]))]


def rows_by_lips(t: dict, P: np.ndarray, shapes: dict, tpl_vid, mm_per_unit: float, limits: dict | None = None):
    """The teeth placed by the lips' line so an open mouth shows a row (build R's ruling). Measured in the file by the
    shared measure (look/teeth.py), no still read. What is done, each said in millimetres:

    1. at rest a row only ever goes away from the lips' line: an edge that stands past its own lip's edge (the upper
       row's under the upper lip, the lower row's over the lower) is drawn back to sit `hidden_mm` behind it (lips
       that do not quite seal then show the mouth's dark, not teeth). A row that sits further back is left where
       the fit put it;
    2. jawOpen is a turn of the jaw, but a carried shape moves each point by its own neighbourhood's size, so the lips
       came away from the teeth they frame: the upper lip was drawn down over the upper row and the lower lip stood up
       over the lower. In jawOpen the lips' own skin (and the mouth's lining with it) is put back by what each row
       lacks to clear its lip (`show_mm`, `show_lower_mm`), never more than `lip_over_mm` past where the lip rests;
    3. what a row still lacks after that, it comes toward the opening by as the jaw opens (in jawOpen itself, with its
       gum, never more than `most_teeth_mm`): at rest it stays hidden, open it shows.

    mouthClose, which shuts the lips over an open jaw, has the same correction taken from it.

    Returns (P, shapes, what was done). P and shapes["jawOpen"] are new arrays; the visemes are mixes of jawOpen and
    are made after this."""
    from ..look import teeth as lt
    L = {**ROWS, **(limits or {})}
    P = np.asarray(P, float).copy()
    parts = t["parts"]
    if "teeth_upper" not in parts or "jawOpen" not in shapes:
        return P, shapes, {"done": False, "why": "the template has no upper and lower teeth named, or no jawOpen"}
    up, lo, face = np.asarray(parts["teeth_upper"]), np.asarray(parts["teeth_lower"]), np.asarray(parts["face"])
    ring = np.asarray(tpl_vid)[lmk.LIPS_INNER]
    if (ring < 0).any():
        return P, shapes, {"done": False, "why": "the lips' inner line is not all on the template"}
    k = float(mm_per_unit)
    gt = np.asarray(parts["gums_tongue"])
    upper_gt = _upper_half(t, gt)
    upper_all = np.r_[up, upper_gt]
    lower_all = np.r_[lo, np.setdiff1d(gt, upper_gt)]

    def read(Q, nm):
        return lt.row(Q, up, lo, ring, k, nm, {"open_mm": -1.0}, lips=face)
    res = {"done": True, "limits": L}
    r0 = read(P, "rest")
    # by the column that stands furthest past the lip (the one that would show first in a slit), not the middle one
    raise_ = float(max(r0["upper_edge_under_lip_most_mm"] + L["hidden_mm"], 0.0))
    if raise_ > 0:
        P[upper_all, 1] += raise_ / k
    sink = float(max(r0["lower_edge_over_lip_most_mm"] + L["hidden_mm"], 0.0))
    if sink > 0:
        P[lower_all, 1] -= sink / k
    r1 = read(P, "rest") if (raise_ > 0 or sink > 0) else r0
    res["upper_row_at_rest"] = {"edge_under_lip_mm": {"before": r0["upper_edge_under_lip_mm"],
                                                      "after": r1["upper_edge_under_lip_mm"]},
                                "raised_mm": round(raise_, 2)}
    res["lower_row_at_rest"] = {"edge_over_lip_mm": {"before": r0["lower_edge_over_lip_mm"],
                                                     "after": r1["lower_edge_over_lip_mm"]},
                                "lowered_mm": round(sink, 2)}
    D0 = np.asarray(shapes["jawOpen"], float)
    D = D0.copy()
    o0 = read(P + D, "jaw_open")
    # how far each lip moved against its own row in the shape as it arrives
    lo_rest, up_rest = r1["lower_edge_over_lip_mm"], r1["upper_edge_under_lip_mm"]
    came_up = max(up_rest - o0["upper_edge_under_lip_mm"], 0.0)
    came_lo = max(lo_rest - o0["lower_edge_over_lip_mm"], 0.0)
    lift = float(np.clip(L["show_mm"] - o0["upper_edge_under_lip_mm"], 0.0, came_up + L["lip_over_mm"]))
    drop = float(np.clip(L["show_lower_mm"] - o0["lower_edge_over_lip_mm"], 0.0, came_lo + L["lip_over_mm"]))
    if lift > 0 or drop > 0:
        ids = np.r_[face, np.asarray(parts.get("mouth_socket", np.zeros(0, np.int64)), np.int64)]
        n = len(ring)
        half = n // 2
        upl, lol = P[ring[: half + 1]], P[np.r_[ring[half:], ring[:1]]]

        def dist(X, line):
            return np.sqrt(((X[:, None, :] - line[None, :, :]) ** 2).sum(-1)).min(1)
        x0, x1 = sorted((float(P[ring[0], 0]), float(P[ring[half], 0])))
        mid, hw = (x0 + x1) / 2, max((x1 - x0) / 2, 1e-9)
        box = ids[(np.abs(P[ids, 0] - mid) < hw + L["far_mm"] / k)
                  & (np.abs(P[ids, 1] - float(P[ring, 1].mean())) < (L["far_mm"] + 12.0) / k)]
        X = P[box]
        du, dl = dist(X, upl) * k, dist(X, lol) * k
        # which lip a point is of is read with the jaw open, where the two stand apart (shut, the lower lip's top
        # lies as near the upper lip's inner line as its own)
        Q = P + D
        of_upper = dist(Q[box], Q[ring[: half + 1]]) <= dist(Q[box], Q[np.r_[ring[half:], ring[:1]]])

        def fall(d):
            u = np.clip((d - L["near_mm"]) / (L["far_mm"] - L["near_mm"]), 0.0, 1.0)
            return 1.0 - u * u * (3 - 2 * u)
        # nothing at the corners, where the two lips are one skin: whole across the middle 70%, none at the corner
        cu = np.clip((np.abs(X[:, 0] - mid) / hw - 0.7) / 0.3, 0.0, 1.0)
        corner = 1.0 - cu * cu * (3 - 2 * cu)
        w_up = np.where(of_upper, fall(du), 0.0) * corner
        w_lo = np.where(~of_upper, fall(dl), 0.0) * corner
        D[box, 1] += (w_up * lift - w_lo * drop) / k
    o1 = read(P + D, "jaw_open")
    down = float(np.clip(L["show_mm"] - o1["upper_edge_under_lip_mm"], 0.0, L["most_teeth_mm"]))
    if down > 0.05:
        D[upper_all, 1] -= down / k
    else:
        down = 0.0
    rise = float(np.clip(L["show_lower_mm"] - o1["lower_edge_over_lip_mm"], 0.0, L["most_teeth_mm"]))
    if rise > 0.05:
        D[lower_all, 1] += rise / k
    else:
        rise = 0.0
    o2 = read(P + D, "jaw_open") if (down > 0 or rise > 0) else o1
    res["jaw_open"] = {"upper_lip_put_back_mm": round(lift, 2), "lower_lip_put_back_mm": round(drop, 2),
                       "upper_lip_had_come_down_mm": round(came_up, 2), "lower_lip_had_come_up_mm": round(came_lo, 2),
                       "upper_row_comes_down_mm": round(down, 2), "lower_row_comes_up_mm": round(rise, 2),
                       "upper_row_under_lip_mm": {"before": o0["upper_edge_under_lip_mm"], "after": o2["upper_edge_under_lip_mm"]},
                       "lower_row_over_lip_mm": {"before": o0["lower_edge_over_lip_mm"], "after": o2["lower_edge_over_lip_mm"]},
                       "upper_shows_share": {"before": o0["upper_shows_share"], "after": o2["upper_shows_share"]},
                       "lower_shows_share": {"before": o0["lower_shows_share"], "after": o2["lower_shows_share"]}}
    out = dict(shapes)
    out["jawOpen"] = D
    if "mouthClose" in shapes:
        # mouthClose shuts the lips over the open jaw: what was added to jawOpen is taken from it, so the two together
        # still bring the lips (and the upper row) to where they were
        out["mouthClose"] = np.asarray(shapes["mouthClose"], float) - (D - D0)
        res["mouth_close"] = "kept as jawOpen's counterpart (the correction taken from it)"
    LOG.info("rows_by_lips: upper row raised %.2f mm at rest; jawOpen upper lip back %.2f mm, lower %.2f mm, upper row down "
             "%.2f mm; upper shows %s -> %s", raise_, lift, drop, down, o0["upper_shows_share"], o2["upper_shows_share"])
    return P, out, res


LINING = {"under_mm": 1.5,     # the mouth's lining and gums lie at least this far behind the skin that covers them
          "hold_mm": 4.0,      # a lining point this near the lips' inner line is left (it is joined to the lip there)
          "free_mm": 8.0,      # and moved whole beyond this
          "weights": (1.0, 0.6),  # judged with the jaw this far open
          "size": 640}


def _lining_before_skin(t: dict, Q: np.ndarray, tpl_vid, mm_per_unit: float, L: dict):
    """With the head in a pose Q, seen from the front: for each point of the mouth's lining and gums that lies outside
    the lips' inner line, how far it stands before `under_mm` behind the skin that covers it there (millimetres, 0
    where it is well under), and how many pixels of lining or gum show outside the line."""
    from PIL import Image, ImageDraw
    from ..geom import cameras
    parts = t["parts"]
    k = float(mm_per_unit)
    ring = np.asarray(tpl_vid)[lmk.LIPS_INNER]
    lin = np.r_[np.asarray(parts.get("mouth_socket", np.zeros(0, np.int64)), np.int64),
                np.asarray(parts.get("gums_tongue", np.zeros(0, np.int64)), np.int64)]
    size = int(L["size"])
    c = Q[ring].mean(0)
    span = float(np.ptp(Q[parts["face"]][:, 0])) * 0.9
    cam = {"kind": "ortho", "eye": (c + [0, 0, span * 4]).tolist(), "target": c.tolist(), "up": [0, 1, 0],
           "ortho_size": span, "size": size}
    skin_f = t["F"][tm.faces_of(t, ["face", "head_neck"])]
    _, depth = cameras.id_buffer(Q, skin_f, cam)
    scr = cameras.project(Q, cam)
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).polygon([tuple(map(float, x)) for x in scr[ring, :2]], fill=255)
    opening = np.asarray(m) > 0
    # the nearest skin over each pixel and its eight neighbours (a face of the lining spans more than its corners)
    pad = np.pad(depth, 1, constant_values=np.inf)
    near = np.min([pad[1 + dy: 1 + dy + size, 1 + dx: 1 + dx + size] for dy in (-1, 0, 1) for dx in (-1, 0, 1)], axis=0)
    px = np.clip(np.round(scr[lin, 0]).astype(int), 0, size - 1)
    py = np.clip(np.round(scr[lin, 1]).astype(int), 0, size - 1)
    covered = np.isfinite(near[py, px]) & ~opening[py, px]
    lack = np.where(covered, near[py, px] + L["under_mm"] / k - scr[lin, 2], 0.0)       # +: the point is too far forward
    d_ring = np.sqrt(((Q[lin][:, None, :] - Q[ring][None, :, :]) ** 2).sum(-1)).min(1) * k
    u = np.clip((d_ring - L["hold_mm"]) / (L["free_mm"] - L["hold_mm"]), 0.0, 1.0)
    lack = np.maximum(lack, 0.0) * (u * u * (3 - 2 * u)) * k
    # what a front view shows of them outside the line
    fi = tm.faces_of(t, ["face", "head_neck", "mouth_socket", "gums_tongue"])
    fa, _ = cameras.id_buffer(Q, t["F"][fi], cam)
    inner = np.isin(fi, tm.faces_of(t, ["mouth_socket", "gums_tongue"]))
    ok = fa >= 0
    shown = int((inner[fa[ok]] & ~opening[ok]).sum())
    return lin, lack, shown


def lining_behind_skin(t: dict, P: np.ndarray, shapes: dict, tpl_vid, mm_per_unit: float, limits: dict | None = None):
    """Build Q2: nothing of the mouth's inside comes through the skin when the jaw opens. The lining is a bag joined to
    the lips' inner line; with the jaw open its floor came out through the skin under the lower lip (a red shape on the
    chin). In jawOpen every lining and gum point that a front view finds outside the lips' line and less than
    `under_mm` behind the skin over it is moved straight back until it is, read with the jaw wholly and partly open (a
    shape is one movement: what the half-open jaw needs is doubled). Points on the lips' line are left: they are the
    lip's own edge. The teeth are not touched. Returns (shapes, what was done)."""
    L = {**LINING, **(limits or {})}
    if "jawOpen" not in shapes or (np.asarray(tpl_vid)[lmk.LIPS_INNER] < 0).any():
        return shapes, {"done": False, "why": "no jawOpen, or the lips' inner line is not all on the template"}
    k = float(mm_per_unit)
    D = np.asarray(shapes["jawOpen"], float).copy()
    res = {"done": True, "limits": {a: b for a, b in L.items()}, "passes": []}
    for _ in range(3):
        back = None
        said = {}
        for w in L["weights"]:
            lin, lack, shown = _lining_before_skin(t, P + w * D, tpl_vid, k, L)
            said[f"jaw_{w:g}"] = {"pixels_showing": shown, "points_before_skin": int((lack > 0).sum()),
                                  "most_mm": round(float(lack.max()) if len(lack) else 0.0, 2)}
            need = lack / w
            back = need if back is None else np.maximum(back, need)
        res["passes"].append(said)
        if back is None or float(back.max()) <= 0.0:
            break
        D[lin, 2] -= back / k
    for w in L["weights"]:
        _, lack, shown = _lining_before_skin(t, P + w * D, tpl_vid, k, L)
        res[f"after_jaw_{w:g}"] = {"pixels_showing": shown, "points_before_skin": int((lack > 0).sum())}
    out = dict(shapes)
    moved = D - np.asarray(shapes["jawOpen"], float)
    out["jawOpen"] = D
    if "mouthClose" in shapes:
        out["mouthClose"] = np.asarray(shapes["mouthClose"], float) - moved
    res["points_moved"] = int((np.abs(moved[:, 2]) > 0).sum())
    res["most_moved_mm"] = round(float(np.abs(moved[:, 2]).max()) * k, 2)
    LOG.info("lining_behind_skin: %s", {a: b for a, b in res.items() if a != "limits"})
    return out, res


def mouth_inside_showing(t: dict, P: np.ndarray, shapes: dict, tpl_vid, mm_per_unit: float,
                         poses=("jawOpen", "viseme_aa", "viseme_oh")) -> dict:
    """The check beside inner_parts_showing, which reads the face at rest: lining or gum seen outside the lips' inner
    line with the mouth open, in pixels of a front view, pose by pose."""
    out = {"poses": {}, "limit_pixels": 12}
    for nm in poses:
        if nm in shapes:
            _, _, shown = _lining_before_skin(t, P + np.asarray(shapes[nm], float), tpl_vid, float(mm_per_unit), LINING)
            out["poses"][nm] = shown
    out["clean"] = all(v <= out["limit_pixels"] for v in out["poses"].values())
    return out


# ------------------------------------------------------------------------------------------------ checks
SEAL = {"over_mm": 0.2,     # at rest the lips lie this far into each other: nothing behind them can be seen
        "most_mm": 1.5,     # a lip is never moved further than this to meet the other (a wider gap is an open mouth)
        "near_mm": 2.5,     # a lip's skin this near the line the lips meet on moves whole
        "far_mm": 9.0}      # and none of it beyond this


def lips_gap(t: dict, P: np.ndarray, open_shape: np.ndarray, tpl_vid, mm_per_unit: float, columns: int = 24) -> dict:
    """The gap between the lips' skin as a front view sees it, column by column across the middle 80% of the mouth:
    the upper lip's lowest skin over the lower lip's highest (millimetres; negative where they lie into each other).
    Which lip a point is of is read with the jaw open, where the two stand apart."""
    ring = np.asarray(tpl_vid)[lmk.LIPS_INNER]
    face = np.asarray(t["parts"]["face"])
    half = len(ring) // 2
    k = float(mm_per_unit)
    x0, x1 = sorted((float(P[ring[0], 0]), float(P[ring[half], 0])))
    mid, hw = (x0 + x1) / 2, max((x1 - x0) / 2, 1e-9)
    y_mid = float(P[ring, 1].mean())
    box = face[(np.abs(P[face, 0] - mid) < hw * 1.3) & (np.abs(P[face, 1] - y_mid) < 30.0 / k)]
    Q = P + np.asarray(open_shape, float)

    def dist(X, line):
        return np.sqrt(((X[:, None, :] - line[None, :, :]) ** 2).sum(-1)).min(1)
    of_upper = dist(Q[box], Q[ring[: half + 1]]) <= dist(Q[box], Q[np.r_[ring[half:], ring[:1]]])
    xs = mid + hw * np.linspace(-0.8, 0.8, columns)
    hc = 1.6 * hw / columns
    gap = np.full(columns, np.nan)
    y_up, y_lo = np.full(columns, np.nan), np.full(columns, np.nan)
    for c, x in enumerate(xs):
        m = np.abs(P[box, 0] - x) <= hc
        u, lw = box[m & of_upper], box[m & ~of_upper]
        if len(u) and len(lw):
            y_up[c], y_lo[c] = float(P[u, 1].min()), float(P[lw, 1].max())
            gap[c] = (y_up[c] - y_lo[c]) * k
    return {"xs": xs, "gap_mm": gap, "y_up": y_up, "y_lo": y_lo, "box": box, "of_upper": of_upper, "mid": mid, "hw": hw}


def seal_lips(t: dict, P: np.ndarray, shapes: dict, tpl_vid, mm_per_unit: float, limits: dict | None = None):
    """Build Q, Q1.5: the lips shut at rest. A fitted head's lips left a slit of a few tenths of a millimetre and the
    teeth's tips stood in it as white points; drawing the teeth back far enough to hide them took the upper row out of
    a half-open mouth (tried in build P at 1.2 mm, taken back). So the slit itself is closed: in each column each lip's
    skin is moved half the gap toward the other, and `over_mm` into it, whole near the line the lips meet on and
    eased to nothing `far_mm` away, never more than `most_mm`. The teeth stay where speech needs them, and every
    shape still starts from this rest. Returns (P, what was done)."""
    L = {**SEAL, **(limits or {})}
    ring = np.asarray(tpl_vid)[lmk.LIPS_INNER]
    if (ring < 0).any() or "jawOpen" not in shapes:
        return P, {"done": False, "why": "the lips' inner line is not all on the template, or no jawOpen"}
    k = float(mm_per_unit)
    P = np.asarray(P, float).copy()
    g0 = lips_gap(t, P, shapes["jawOpen"], tpl_vid, k)
    res = {"done": True, "limits": L, "gap_mm_before": {"median": round(float(np.nanmedian(g0["gap_mm"])), 2),
                                                        "most": round(float(np.nanmax(g0["gap_mm"])), 2)}}
    for _ in range(3):
        g = lips_gap(t, P, shapes["jawOpen"], tpl_vid, k)
        ok = ~np.isnan(g["gap_mm"])
        if not ok.any() or float(np.nanmax(g["gap_mm"])) <= -0.5 * L["over_mm"]:
            break
        box, of_upper = g["box"], g["of_upper"]
        X = P[box]
        move = np.interp(X[:, 0], g["xs"][ok], np.clip((g["gap_mm"][ok] + L["over_mm"]) / 2, 0.0, L["most_mm"]))
        line = np.interp(X[:, 0], g["xs"][ok], ((g["y_up"] + g["y_lo"]) / 2)[ok])
        d = np.abs(X[:, 1] - line) * k
        u = np.clip((d - L["near_mm"]) / (L["far_mm"] - L["near_mm"]), 0.0, 1.0)
        fall = 1.0 - u * u * (3 - 2 * u)
        cu = np.clip((np.abs(X[:, 0] - g["mid"]) / g["hw"] - 0.8) / 0.2, 0.0, 1.0)     # none at the corners: one skin
        w = fall * (1.0 - cu * cu * (3 - 2 * cu))
        P[box, 1] += np.where(of_upper, -1.0, 1.0) * w * move / k
    g1 = lips_gap(t, P, shapes["jawOpen"], tpl_vid, k)
    res["gap_mm_after"] = {"median": round(float(np.nanmedian(g1["gap_mm"])), 2), "most": round(float(np.nanmax(g1["gap_mm"])), 2)}
    return P, res


def eye_showing(t: dict, P: np.ndarray, side: str, size: int = 256, cull: bool = True) -> int:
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
    is_ball = np.isin(fi, tm.faces_of(t, [f"eyeball_{side}"]))
    if cull:
        # the engine draws the skin one-sided: a lid face turned away from the camera (a fold in a closed lid) hides
        # nothing there. Counted as covering, MakeHuman's blink passed here while the engine showed a pupil through it
        Ff = t["F"][fi]
        n = np.cross(P[Ff[:, 1]] - P[Ff[:, 0]], P[Ff[:, 2]] - P[Ff[:, 0]])
        front = n[:, 2] > 0                                  # the camera looks down -Z: a face toward it has +Z
        keep = front | is_ball
        fi, is_ball = fi[keep], is_ball[keep]
    face_at, _ = cameras.id_buffer(P, t["F"][fi], cam)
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


def checks(t: dict, P: np.ndarray, shapes: dict, tpl_vid, scale: float = 1.0, iris_share: float = 0.42) -> dict:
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
    # P5: the eyes at rest, by what shows from the front (the template's lid points sit on the lid skin, millimetres
    # outside the opening): the opening's height over its width, and no white above the iris
    k = 1000.0 / max(scale, 1e-9)
    for side in ("L", "R"):
        if f"iris_{side}" not in t["parts"]:
            continue
        v = eye_view(t, P, side, iris_share)
        if v is None:
            continue
        out[f"eye_{side}_at_rest"] = {"opening_height_per_width": round(v["ratio"], 3), "range": list(EYE_OPENING),
                                      "white_above_iris_mm": round(max(v["white_above"], 0) * k, 2),
                                      "clean": EYE_OPENING[0] <= v["ratio"] <= EYE_OPENING[1] and v["white_above"] <= 0}
    # build G1: what a look named, measured, so the same defect cannot pass the numbers twice
    out["folds"] = folds(t, P, tpl_vid)
    out["inner_parts_showing"] = inner_parts_showing(t, P, tpl_vid)
    out["all_clean"] = all(x.get("clean", True) for x in out.values() if isinstance(x, dict))
    return out


EYE_PTS = {"L": (386, 374, 263, 362), "R": (159, 145, 33, 133)}    # MediaPipe: upper lid, lower lid, two corners
BLINK_AT_REST_MOST = 0.35        # of eyeBlink moved into the rest pose, in all
SQUINT_AT_REST_MOST = 0.8        # of eyeSquint moved into the rest pose (the rest of it stays the shape's own range)
EYE_OPENING = (0.28, 0.40)        # the eye's opening at rest, height over width (a starting range, tuned at the gate)
IRIS_SHARE_RANGE = (0.42, 0.52)   # the iris's radius against the ball's (the template's inner sphere)
FOLD_LIMIT = 0.003                # skin turned away from a front camera, as a share of the face's pixels
INNER_LIMIT = 0.0005              # inner parts showing outside the mouth and eyes, as a share of the face's pixels
INNER_PARTS = ["teeth", "gums_tongue", "mouth_socket", "eye_socket_L", "eye_socket_R"]


def _front_face_cam(t: dict, P: np.ndarray, size: int = 384) -> dict:
    skin = P[tm.faces_of_vertices(t, ["face"])] if hasattr(tm, "faces_of_vertices") else P[t["parts"]["face"]]
    lo, hi = skin.min(0), skin.max(0)
    c = (lo + hi) / 2
    span = float(max(hi[0] - lo[0], hi[1] - lo[1])) * 1.05
    return {"kind": "ortho", "eye": (c + [0, 0, span * 4]).tolist(), "target": c.tolist(), "up": [0, 1, 0],
            "ortho_size": span, "size": size}


def folds(t: dict, P: np.ndarray, tpl_vid=None) -> dict:
    """Skin turned inside out, seen from the front: the face's own faces turned away from a front camera among the
    pixels they show (a wing folded through its nostril, a lid through its eye: the gate's melted detail and dead eyes).
    The ears are left out: an ear's rim and hollows curl away from a front camera on any real ear (on the first subject
    they were most of what this counted)."""
    from ..geom import cameras
    fi = tm.faces_of(t, ["face"] + [p for p in INNER_PARTS + ["eyeball_L", "eyeball_R"] if p in t["parts"]])
    F = t["F"][fi]
    cam = _front_face_cam(t, P)
    fa, _ = cameras.id_buffer(P, F, cam)
    skin_f = np.isin(fi, tm.faces_of(t, ["face"]))
    if tpl_vid is not None:
        from .fit import template_masks
        vid = np.asarray(tpl_vid)
        ears = template_masks({"P": P}, P[np.clip(vid, 0, None)], vid)["ears"]
        skin_f &= ~ears[F].any(1)
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    away = n[:, 2] <= 0
    vis = fa[fa >= 0]
    sk = skin_f[vis]
    share = float((sk & away[vis]).sum()) / max(int(sk.sum()), 1)
    return {"share": round(share, 5), "limit": FOLD_LIMIT, "clean": share <= FOLD_LIMIT}


def inner_parts_showing(t: dict, P: np.ndarray, tpl_vid) -> dict:
    """Inner parts (teeth, gums and tongue, the mouth's and eyes' linings) showing from the front at rest anywhere but
    through the mouth's and the eyes' openings (grown by a fifth): they have come through the skin (the gate's parts
    crossing: black shards round the eyes, a grey patch under the nose)."""
    from PIL import Image, ImageDraw
    from ..geom import cameras
    names = ["face", "head_neck"] + [p for p in INNER_PARTS if p in t["parts"] and len(t["parts"][p])]
    fi = tm.faces_of(t, names)
    F = t["F"][fi]
    cam = _front_face_cam(t, P)
    fa, _ = cameras.id_buffer(P, F, cam)
    inner_f = np.isin(fi, tm.faces_of(t, [p for p in names if p in INNER_PARTS]))
    scr = cameras.project(P, cam)
    m = Image.new("L", (cam["size"], cam["size"]), 0)
    d = ImageDraw.Draw(m)
    for ring in (lmk.LIPS_INNER, lmk.EYE_L_RING, lmk.EYE_R_RING):
        ids = [tpl_vid[k] for k in ring if tpl_vid[k] >= 0]
        if len(ids) < 6:
            continue
        q = scr[ids, :2]
        c = q.mean(0)
        q = c + (q - c) * 1.2
        d.polygon([tuple(map(float, x)) for x in q], fill=255)
    opening = np.asarray(m) > 0
    ys, xs = np.nonzero(fa >= 0)
    shown = inner_f[fa[ys, xs]] & ~opening[ys, xs]
    share = float(shown.sum()) / max(len(ys), 1)
    return {"pixels": int(shown.sum()), "share": round(share, 5), "limit": INNER_LIMIT, "clean": share <= INNER_LIMIT}


def iris_share_from_portrait(t: dict, P: np.ndarray, tpl_vid, lm2d: np.ndarray) -> tuple[float, dict]:
    """The iris's size from the portrait: its width against the eye's corners there (MediaPipe's iris points), laid on
    this head's own eye corners, as a share of the ball's radius, held to IRIS_SHARE_RANGE."""
    from .export import IRIS_SHARE, eye_axis
    shares = []
    for side, cid, edge in (("L", 473, (474, 475, 476, 477)), ("R", 468, (469, 470, 471, 472))):
        c1, c2 = EYE_PTS[side][2], EYE_PTS[side][3]
        if tpl_vid[c1] < 0 or tpl_vid[c2] < 0 or f"iris_{side}" not in t["parts"]:
            continue
        ri_px = float(np.mean([np.linalg.norm(lm2d[k] - lm2d[cid]) for k in edge]))
        w_px = float(np.linalg.norm(lm2d[c1] - lm2d[c2]))
        if ri_px < 1 or w_px < 5:
            continue
        w_head = float(np.linalg.norm(P[tpl_vid[c1]] - P[tpl_vid[c2]]))
        shares.append(ri_px / w_px * w_head / eye_axis(t, P, side)["r_inner"])
    if not shares:
        return IRIS_SHARE, {"from": "the template's own (no portrait irises)"}
    raw = float(np.mean(shares))
    share = float(np.clip(raw, *IRIS_SHARE_RANGE))
    return share, {"from": "the portrait", "measured": round(raw, 4), "used": round(share, 4)}


def eye_view(t: dict, P: np.ndarray, side: str, iris_share: float, size: int = 400) -> dict | None:
    """One eye from the front, as it shows between the lids: the visible eyeball's top (in the head's units), its
    height over its width, and how far its top stands above the iris's (white above the iris when positive)."""
    from ..geom import cameras
    from .export import eye_axis
    ball = t["parts"][f"eyeball_{side}"]
    ax = eye_axis(t, P, side)
    c = ax["c"]
    r = float(np.median(np.linalg.norm(P[ball] - P[ball].mean(0), axis=1)))
    span = r * 4.0
    cam = {"kind": "ortho", "eye": (c + [0, 0, r * 8]).tolist(), "target": c.tolist(), "up": [0, 1, 0],
           "ortho_size": span, "size": size}
    fi = tm.faces_of(t, list(t.get("eye_cover") or EYE_COVER) + [f"eyeball_{side}"])
    fa, _ = cameras.id_buffer(P, t["F"][fi], cam)
    isb = np.isin(fi, tm.faces_of(t, [f"eyeball_{side}"]))
    m = np.zeros(fa.shape, bool)
    m[fa >= 0] = isb[fa[fa >= 0]]
    ys, xs = np.nonzero(m)
    if len(ys) < 20:
        return None
    top = float(c[1] + (size / 2 - ys.min() - 0.5) / size * span)
    iris_top = float(c[1] + iris_share * ax["r_inner"])
    return {"top": top, "ratio": float(np.ptp(ys) + 1) / float(np.ptp(xs) + 1), "white_above": top - iris_top,
            "iris_radius": iris_share * ax["r_inner"]}


def lids_at_rest(t: dict, P: np.ndarray, shapes: dict, tpl_vid, iris_share: float) -> tuple[np.ndarray, dict]:
    """The upper lid at rest over the iris's top tenth, by what shows from the front (a lid resting above the iris
    leaves white over it: a stare). Part of each blink is moved into the rest pose (found by halving, at most 0.4 of
    it) and the blink keeps the rest, so the shut lid is where it was."""
    info = {}
    for side in ("L", "R"):
        k = f"eyeBlink_{side}"
        if k not in shapes or f"iris_{side}" not in t["parts"]:
            continue
        v0 = eye_view(t, P, side, iris_share)
        if v0 is None:
            continue
        want = v0["top"] - v0["white_above"] - 0.2 * v0["iris_radius"]     # the iris's top tenth (of its height) covered
        B = np.asarray(shapes[k])
        if v0["top"] <= want:
            info[side] = {"blink_moved_into_rest": 0.0, "white_above_before": round(v0["white_above"], 5)}
            continue
        lo_, hi_ = 0.0, 0.4
        for _ in range(7):
            mid = (lo_ + hi_) / 2
            v = eye_view(t, P + mid * B, side, iris_share)
            if v is None or v["top"] <= want:
                hi_ = mid
            else:
                lo_ = mid
        a = hi_
        P = P + a * B
        shapes[k] = B * (1 - a)
        info[side] = {"blink_moved_into_rest": round(a, 3), "white_above_before": round(v0["white_above"], 5)}
    # the lower lid: an opening taller than EYE_OPENING's top shows white under the iris (the first subject's 0.45 and
    # 0.52); part of eyeSquint (ARKit's lower-lid raise) is moved into the rest pose the same way, at most SQUINT_AT_REST_MOST
    for side in ("L", "R"):
        k = f"eyeSquint_{side}"
        if k not in shapes or f"iris_{side}" not in t["parts"]:
            continue
        v0 = eye_view(t, P, side, iris_share)
        want = EYE_OPENING[1] - 0.02
        if v0 is None or v0["ratio"] <= want:
            info.setdefault(side, {})["squint_moved_into_rest"] = 0.0
            continue
        S = np.asarray(shapes[k])
        lo_, hi_ = 0.0, SQUINT_AT_REST_MOST
        for _ in range(7):
            mid = (lo_ + hi_) / 2
            v = eye_view(t, P + mid * S, side, iris_share)
            if v is None or v["ratio"] <= want:
                hi_ = mid
            else:
                lo_ = mid
        P = P + hi_ * S
        shapes[k] = S * (1 - hi_)
        v1 = eye_view(t, P, side, iris_share)
        info.setdefault(side, {}).update({"squint_moved_into_rest": round(hi_, 3), "opening_before": round(v0["ratio"], 3),
                                          "opening_after": None if v1 is None else round(v1["ratio"], 3)})
        # still too tall: the upper lid down a little further over the iris (1 to 2 mm over it is natural), at most
        # BLINK_AT_REST_MOST of the blink in all
        kb = f"eyeBlink_{side}"
        if v1 is not None and v1["ratio"] > want and kb in shapes:
            done_a = float(info[side].get("blink_moved_into_rest", 0.0))
            B = np.asarray(shapes[kb]) / max(1 - done_a, 1e-6)        # the blink as it was
            lo_, hi_ = done_a, BLINK_AT_REST_MOST
            for _ in range(7):
                mid = (lo_ + hi_) / 2
                v = eye_view(t, P + (mid - done_a) * B, side, iris_share)
                if v is None or v["ratio"] <= want:
                    hi_ = mid
                else:
                    lo_ = mid
            P = P + (hi_ - done_a) * B
            shapes[kb] = B * (1 - hi_)
            v2 = eye_view(t, P, side, iris_share)
            info[side].update({"blink_moved_into_rest": round(hi_, 3),
                               "opening_after": None if v2 is None else round(v2["ratio"], 3)})
    return P, info
