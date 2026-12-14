"""Build P, P0.5: the teeth's row, measured in the file against the lips' line.

From a still the measure took the pale inner lip for teeth (build R's ruling: the wrong tool). In the file there is no
doubt which points are teeth and which are lip. Seen straight from the front with the mouth open, the lips' inner
line is the mouth's opening; a row of teeth shows when the upper teeth come down past the upper lip's line across
most of the opening's width, and lie behind the lips. The faults this is written for:

    white line    the lips at rest do not quite seal and a row's edge stands in the slit: teeth show in a shut mouth
    no teeth      the upper row sits wholly above the upper lip's line: an open mouth shows a dark hole
    two points    only a tooth or two (the canines' tips) pass the line: points, not a row
    through       teeth in front of the lips' own surface (they would show through a shut mouth)

    row(P, upper, lower, lip_ring, mm_per_unit, name, lips=) -> numbers and fails by name for one mouth pose
    judge(P, shapes, upper, lower, lip_ring, mm_per_unit, poses, lips=) -> every pose named, {"poses", "fails", "says"}

P: every point of the head as the file has it (x to the face's left, y up, z out of the face). upper, lower: the
points of the upper and the lower teeth. lip_ring: the inner lip line's points in order round the mouth, starting at
one corner, the upper lip first, the other corner half way (a face finder's inner-lip ring laid on the mesh has this
order). pose: the same points with a mouth shape applied (rest + the shape's own movement). No lane is imported: the
caller brings the points.
"""
from __future__ import annotations

import numpy as np

from .. import log

LOG = log.get("polysmith.look.teeth")

LIMITS = {
    "open_mm": 8.0,          # a mouth open less than this between the lips' lines is not judged for a row
    "show_mm": 1.0,          # a column of the opening shows teeth when they pass the lip's line by this much
    "row_share": 0.45,       # of the opening's middle 70%, the share of columns that must show upper teeth: a row
    "points_share": 0.20,    # under this, what shows is points
    "through_mm": 0.5,       # teeth further forward than the lips' own line by more than this come through the lips
    "shut_slit_mm": 0.15,    # in a shut mouth: a slit between the lips this high, with a row's edge this far into it,
    "shut_share": 0.20,      # across this share of the mouth's middle, draws a white line between the lips
}
COLUMNS = 14
# the poses judged by default: the jaw dropped, the two open vowels a sung line holds, and the upper lip raised over a
# half-open jaw (where any head with teeth must show a full row)
POSES = {"jaw_open": {"jawOpen": 1.0}, "viseme_aa": {"viseme_aa": 1.0}, "viseme_oh": {"viseme_oh": 1.0},
         "lip_raised": {"jawOpen": 0.5, "mouthUpperUp_L": 1.0, "mouthUpperUp_R": 1.0}}


def _line(xs: np.ndarray, pts: np.ndarray) -> np.ndarray:
    """y of a polyline (pts sorted by x) at each x."""
    o = np.argsort(pts[:, 0])
    return np.interp(xs, pts[o, 0], pts[o, 1])


def row(P: np.ndarray, upper: np.ndarray, lower: np.ndarray, lip_ring: np.ndarray, mm_per_unit: float,
        name: str = "open", limits: dict | None = None, lips: np.ndarray | None = None) -> dict:
    """One pose. P already carries the mouth shape. `lips`: the points of the face's skin (all of it will do: only
    those round the mouth are read). With them the opening is what a front view sees: in each column, the gap in the
    skin about the middle of the lips' inner line, so a lip that bulges over its own inner line hides what it would
    hide in a still. Without them the inner line itself is the opening's edge (a thin-lipped reading)."""
    L = {**LIMITS, **(limits or {})}
    P = np.asarray(P, float)
    ring = P[np.asarray(lip_ring)]
    n = len(ring)
    half = n // 2
    up_lip, lo_lip = ring[: half + 1], np.vstack([ring[half:], ring[:1]])
    x0, x1 = sorted((float(ring[0, 0]), float(ring[half, 0])))
    width = (x1 - x0) * mm_per_unit
    mid = (x0 + x1) / 2
    xs = mid + (np.arange(COLUMNS) + 0.5 - COLUMNS / 2) / COLUMNS * 0.70 * (x1 - x0)       # the middle 70%
    y_up, y_lo = _line(xs, up_lip[:, :2]), _line(xs, lo_lip[:, :2])
    half_col = 0.70 * (x1 - x0) / COLUMNS / 2
    z_front = np.full(COLUMNS, np.nan)
    if lips is not None:
        S = P[np.asarray(lips)]
        reach = 30.0 / mm_per_unit
        S = S[(np.abs(S[:, 0] - mid) <= (x1 - x0)) & (np.abs(S[:, 1] - float(ring[:, 1].mean())) <= reach + (y_up - y_lo).max())]
        yc = (y_up + y_lo) / 2
        for k, x in enumerate(xs):
            c = S[np.abs(S[:, 0] - x) <= half_col * 1.5]
            if not len(c):
                continue
            above, below = c[c[:, 1] > yc[k]], c[c[:, 1] < yc[k]]
            if len(above):
                y_up[k] = min(y_up[k], float(above[:, 1].min()))        # the upper lip's lowest skin in this column
            if len(below):
                y_lo[k] = max(y_lo[k], float(below[:, 1].max()))
            near = c[(c[:, 1] > y_lo[k] - 12.0 / mm_per_unit) & (c[:, 1] < y_up[k] + 12.0 / mm_per_unit)]
            if len(near):
                z_front[k] = float(near[:, 2].max())                    # the lips' own front in this column
    opening = float(np.median(y_up - y_lo)) * mm_per_unit
    out = {"pose": name, "opening_mm": round(opening, 1), "opening_width_mm": round(width, 1),
           "edge": "the skin's own gap, as a front view sees it" if lips is not None else "the lips' inner line",
           "fails": [], "says": []}
    U, Lw = P[np.asarray(upper)], P[np.asarray(lower)]
    shows_u, shows_l, drop_u, rise_l, thru = [], [], [], [], []
    raw_u, raw_l = [], []
    for k, x in enumerate(xs):
        cu = U[np.abs(U[:, 0] - x) <= half_col]
        cl = Lw[np.abs(Lw[:, 0] - x) <= half_col]
        gap = max(float(y_up[k] - y_lo[k]) * mm_per_unit, 0.0)
        # how far the upper teeth's lowest edge hangs under the upper lip's edge (+: showing), inside the opening
        du = (y_up[k] - cu[:, 1].min()) * mm_per_unit if len(cu) else -99.0
        dl = (cl[:, 1].max() - y_lo[k]) * mm_per_unit if len(cl) else -99.0
        raw_u.append(du)
        raw_l.append(dl)
        du, dl = min(du, gap), min(dl, gap)
        drop_u.append(du)
        rise_l.append(dl)
        shows_u.append(du >= L["show_mm"])
        shows_l.append(dl >= L["show_mm"])
        if np.isfinite(z_front[k]):
            for c in (cu, cl):
                if len(c):
                    thru.append((float(c[:, 2].max()) - z_front[k]) * mm_per_unit)
    out["upper_shows_share"] = round(float(np.mean(shows_u)), 2)
    out["lower_shows_share"] = round(float(np.mean(shows_l)), 2)
    out["upper_under_lip_mm"] = round(float(np.median(drop_u)), 1)        # median over the columns; negative: hidden
    out["lower_over_lip_mm"] = round(float(np.median(rise_l)), 1)
    # the same two numbers not held to the opening's own height: where each row's edge stands against its lip's edge
    # even when the lips are shut over it (what a head's maker reads to seat the rows; nothing is judged by them)
    out["upper_edge_under_lip_mm"] = round(float(np.median(raw_u)), 2)
    out["lower_edge_over_lip_mm"] = round(float(np.median(raw_l)), 2)
    # ... and where each stands furthest past its lip's edge, of the columns that have teeth (the column that would
    # show first in a slit)
    out["upper_edge_under_lip_most_mm"] = round(float(max(raw_u)), 2)
    out["lower_edge_over_lip_most_mm"] = round(float(max(raw_l)), 2)
    out["teeth_before_lips_mm"] = round(float(max(thru)), 1) if thru else None
    if out["teeth_before_lips_mm"] is not None and out["teeth_before_lips_mm"] > L["through_mm"]:
        out["fails"].append(f"teeth ({name}): the teeth stand {out['teeth_before_lips_mm']} mm in front of the lips' own "
                            "front: they come through the lips")
    if opening < L["open_mm"]:
        # a shut mouth (or nearly): nothing of a row may stand in the slit the lips leave
        gaps = np.maximum((y_up - y_lo) * mm_per_unit, 0.0)
        in_slit = [(g > L["shut_slit_mm"]) and (min(max(a, b), g) > L["shut_slit_mm"]) for g, a, b in zip(gaps, raw_u, raw_l)]
        out["shut_slit_mm"] = round(float(np.median(gaps)), 2)
        out["teeth_in_slit_share"] = round(float(np.mean(in_slit)), 2)
        if opening < 3.0 and out["teeth_in_slit_share"] >= L["shut_share"]:
            out["fails"].append(f"teeth ({name}): a row's edge stands in the slit between the shut lips across "
                                f"{out['teeth_in_slit_share']:.0%} of the mouth's middle (the slit {out['shut_slit_mm']} mm): "
                                "a white line in a shut mouth")
        out["says"].append(f"teeth ({name}): the mouth is open {opening:.1f} mm between the lips: too little to judge a row")
        return out
    su = out["upper_shows_share"]
    if su < L["points_share"]:
        if su == 0:
            out["fails"].append(f"teeth ({name}): no upper teeth show in the open mouth ({opening:.0f} mm open): the row "
                                f"sits {-out['upper_under_lip_mm']:.1f} mm above the upper lip's edge")
        else:
            out["fails"].append(f"teeth ({name}): the upper teeth show as points, not a row ({su:.0%} of the opening's "
                                f"width; a row is {L['row_share']:.0%} or more)")
    elif su < L["row_share"]:
        out["fails"].append(f"teeth ({name}): the upper teeth show across {su:.0%} of the opening's width, not a row "
                            f"({L['row_share']:.0%} or more)")
    return out


def judge(P: np.ndarray, shapes: dict, upper, lower, lip_ring, mm_per_unit: float,
          poses: dict | None = None, limits: dict | None = None, lips=None) -> dict:
    """Every pose: {"name": {shape: weight}}; `shapes` maps a shape's name to its movement (the same points as P;
    absolute positions are told from movements by their size and turned into movements). Default poses: the jaw open,
    and an open vowel when the head has one, and the mouth at rest (no teeth in the slit of shut lips)."""
    P = np.asarray(P, float)

    def moved(nm):
        D = np.asarray(shapes[nm], float)
        # positions, not movements, when the shape's points lie nearer the head's own points than nearer nothing
        if float(np.median(np.linalg.norm(D - P, axis=1))) < float(np.median(np.linalg.norm(D, axis=1))):
            D = D - P
        return D
    poses = poses or {"rest": {}, **POSES}
    out = {"poses": {}, "fails": [], "says": []}
    for nm, mix in poses.items():
        if any(k not in shapes for k in mix):
            out["says"].append(f"teeth ({nm}): the head has no shape {', '.join(k for k in mix if k not in shapes)}: not judged")
            continue
        Q = P.copy()
        for k, w in mix.items():
            Q = Q + float(w) * moved(k)
        r = row(Q, upper, lower, lip_ring, mm_per_unit, nm, limits, lips)
        out["poses"][nm] = r
        out["fails"] += r["fails"]
        out["says"] += r["says"]
    LOG.info("teeth: %s", {k: (v["upper_shows_share"], v["upper_under_lip_mm"]) for k, v in out["poses"].items()})
    return out
