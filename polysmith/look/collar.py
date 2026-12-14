"""Build P, P0.5: a collar's bulge and its thickness, along the line from the neck to its rim.

Build R's R0.8 judges a collar piece (the fallback a join lays over the shoulders) by its lower rim: how far the rim
stands off the body it ends on. A collar whose rim was met and stitched to the body passes that, and can still read
as a thick shelf round the neck: a tube that leaves the neck sideways, domes out and comes down onto its rim. The rim
number says nothing about the surface between the neck and the rim. These two do:

    bulge       In each of eight sectors round the neck, the collar's outer line from its top (at the neck) down to
                its rim, in the plane of height and distance from the neck's axis. A neck runs into its shoulders
                along a line that is straight or hollow; a shelf stands outside the straight line from top to rim.
                The bulge is how far, in millimetres, the collar's outer line stands outside that straight line.
    thickness   Where something lies under the collar (the body's own shoulders, the neck), how far the collar's
                surface stands over it along the collar's own normal, over the middle half of the line. A collar that
                is the only surface there (the body cut away under it) has no thickness to measure: said, not failed.

    measure(P, F, collar_faces, others=[(P, F), ...]) -> {"by_sector", "bulge_mm", "thickness_mm", "fails", "says"}

P in metres, y up; F triangles; collar_faces a boolean a face (the collar piece: the body lane's look_body.find_collar
finds it); others: every other surface near it (the head's neck). The collar's faces are told from the body's by the
mask; nothing of a lane is imported here.
"""
from __future__ import annotations

import numpy as np

from .. import log

LOG = log.get("polysmith.look.collar")

SECTORS = 8
LIMITS = {
    "bulge_mm": 10.0,            # the outer line this far outside the straight line from top to rim, in any sector
    "bulge_median_mm": 6.0,      # ... or this far in the median sector
    "thickness_mm": 8.0,         # the collar this far over what lies under it (median over the middle of the line)
    "under_share": 0.20,         # thickness is judged when at least this share of the collar has something under it
}
BINS = 10
SLICES = 5                       # each sector's line is read in this many slices
HEM_ON_BODY_M = 0.008            # collar lying this near the body is its hem, not its line (a hem's faces span the
                                 # body's unevenness between its own points: 4 mm left half a hem in the line)


def _samples(P: np.ndarray, F: np.ndarray, per_face: int = 4, seed: int = 3):
    """Points on the faces (their corners' weighted means) and each point's face normal."""
    rng = np.random.default_rng(seed)
    w = rng.dirichlet(np.ones(3), size=(len(F), per_face))
    pts = np.einsum("fkc,fcd->fkd", w, P[F])
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-18)
    return pts.reshape(-1, 3), np.repeat(n, per_face, axis=0)


def measure(P: np.ndarray, F: np.ndarray, collar_faces: np.ndarray, others: list | None = None,
            limits: dict | None = None) -> dict:
    L = {**LIMITS, **(limits or {})}
    P, F, cf = np.asarray(P, float), np.asarray(F, np.int64), np.asarray(collar_faces, bool)
    if not cf.any():
        return {"measured": False, "why": "no collar piece", "fails": [], "says": []}
    C, N = _samples(P, F[cf], 8)
    # the neck's own middle: the middle of the collar's top (its highest tenth, where it leaves the neck), by its
    # extent. The middle of all its points lies toward wherever the shoulders are widest, and a straight line from
    # the neck read from a middle that is not the neck's reads as curved
    topc = C[C[:, 1] >= np.percentile(C[:, 1], 90)]
    axis = np.array([(topc[:, 0].min() + topc[:, 0].max()) / 2, (topc[:, 2].min() + topc[:, 2].max()) / 2])
    # the normals turned outward (away from the neck's axis, or up)
    out_dir = np.stack([C[:, 0] - axis[0], np.full(len(C), 0.0), C[:, 2] - axis[1]], 1)
    flip = (N * out_dir).sum(1) + N[:, 1] * np.linalg.norm(out_dir, axis=1) * 0.5 < 0
    N[flip] *= -1
    r = np.hypot(C[:, 0] - axis[0], C[:, 2] - axis[1])
    ang = np.degrees(np.arctan2(C[:, 0] - axis[0], C[:, 2] - axis[1]))
    # what lies under the collar: every face that is not the collar's, and the other surfaces given
    under, under_n = [], []
    if (~cf).any():
        u_, n_ = _samples(P, F[~cf], 3)
        under.append(u_)
        under_n.append(n_)
    for oP, oF in others or []:
        if len(oF):
            u_, n_ = _samples(np.asarray(oP, float), np.asarray(oF, np.int64), 3)
            under.append(u_)
            under_n.append(n_)
    dist = along = same_way = None
    if under:
        U, UN = np.vstack(under), np.vstack(under_n)
        near_h = (U[:, 1] > C[:, 1].min() - 0.12) & (U[:, 1] < C[:, 1].max() + 0.12)
        U, UN = U[near_h], UN[near_h]
        if len(U):
            try:
                from scipy.spatial import cKDTree
                dist, j = cKDTree(U).query(C)
            except Exception:  # noqa: BLE001 - numpy alone (slower, in pieces)
                dist, j = np.empty(len(C)), np.empty(len(C), np.int64)
                for s in range(0, len(C), 500):
                    d2 = ((C[s:s + 500, None, :] - U[None, :, :]) ** 2).sum(-1)
                    j[s:s + 500] = d2.argmin(1)
                    dist[s:s + 500] = np.sqrt(d2.min(1))
            v = C - U[j]
            along = (v * N).sum(1) / np.maximum(dist, 1e-9)          # 1: the other surface lies straight under it
            # a layer laid on a surface faces the way that surface does. A neck standing inside a yoke faces sideways
            # where the yoke faces up: hidden under it, not a surface the yoke is laid on
            same_way = np.abs((UN[j] * N).sum(1)) >= 0.8
    # the hem: what of the collar lies on the body itself (within 8 mm of it) is not the line from the neck. A yoke
    # that comes onto the body's wall and runs a hem down it was read as a shelf by the hem's foot
    line_ok = np.ones(len(C), bool)
    if dist is not None:
        on_body = dist < HEM_ON_BODY_M
        if (~on_body).mean() >= 0.5:
            line_ok = ~on_body
    rows, bulges, thick = [], [], []
    for k in range(SECTORS):
        a0 = -180 + k * 360 / SECTORS
        sel = (ang >= a0) & (ang < a0 + 360 / SECTORS)
        if sel.sum() < 40:
            rows.append({"sector_deg": a0, "measured": False})
            continue
        # the line is read in narrow slices of the sector and the sector takes their middle: shoulders are far
        # from round, and one line drawn from the widest points of 45 degrees mixed directions (a straight yoke read
        # 19 mm bulged)
        found = []
        for q_ in range(SLICES + 1):
            if q_ < SLICES:
                s_sel = sel & line_ok & (ang >= a0 + q_ * 360 / SECTORS / SLICES) & (ang < a0 + (q_ + 1) * 360 / SECTORS / SLICES)
            else:
                if len(found) >= 2:
                    break
                found, s_sel = [], sel & line_ok                 # too few points for slices: the whole sector, as before
            if s_sel.sum() < 40:
                continue
            y, rr = C[s_sel, 1], r[s_sel]
            lo, hi = np.percentile(y, 3), np.percentile(y, 97)
            if hi - lo < 0.005:
                continue
            edges = np.linspace(lo, hi, BINS + 1)
            env = []
            for i in range(BINS):
                s2 = (y >= edges[i]) & (y <= edges[i + 1])
                if s2.sum() >= 3:
                    # a slice's own middle line; the whole sector's outer line (its widest tenth), as before
                    env.append((float(np.median(rr[s2]) if q_ < SLICES else np.percentile(rr[s2], 90)),
                                float(np.median(y[s2]))))
            if len(env) < 4:
                continue
            env = np.array(env)                              # (distance from the axis, height), rim first, top last
            top, rim = env[-1], env[0]
            chord = rim - top
            ln = float(np.linalg.norm(chord))
            nrm = np.array([-chord[1], chord[0]]) / max(ln, 1e-9)
            if nrm[0] < 0:
                nrm = -nrm                                   # outward: away from the axis
            off = (env - top) @ nrm
            found.append((float(off.max() * 1000), float(-off.min() * 1000), top, rim, ln, lo, hi))
        if not found:
            rows.append({"sector_deg": a0, "measured": False})
            continue
        found.sort(key=lambda x: x[0])
        b, hol, top, rim, ln, lo, hi = found[len(found) // 2]
        off_min_mm = hol
        row = {"sector_deg": a0, "measured": True, "top": [round(float(top[0]), 4), round(float(top[1]), 4)],
               "rim": [round(float(rim[0]), 4), round(float(rim[1]), 4)], "line_mm": round(ln * 1000, 1),
               "bulge_mm": round(b, 1), "hollow_mm": round(off_min_mm, 1), "slices": len(found)}
        bulges.append(b)
        if dist is not None:
            mid = sel & (C[:, 1] >= lo + 0.25 * (hi - lo)) & (C[:, 1] <= lo + 0.75 * (hi - lo))
            lies = mid & (along >= 0.7) & same_way
            row["under_share"] = round(float(lies.sum() / max(mid.sum(), 1)), 2)
            if lies.sum() >= 10:
                row["thickness_mm"] = round(float(np.median(dist[lies]) * 1000), 1)
                thick.append((row["thickness_mm"], row["under_share"]))
        rows.append(row)
    out = {"measured": bool(bulges), "by_sector": rows, "fails": [], "says": [],
           "sectors_from": "angles round the neck's axis from -180 (behind) through 0 (front), each 45 degrees",
           "limits": L}
    if not bulges:
        out["why"] = "the collar is too small to draw a line from its top to its rim"
        return out
    out["bulge_mm"] = {"worst": round(max(bulges), 1), "median": round(float(np.median(bulges)), 1)}
    if max(bulges) > L["bulge_mm"] or float(np.median(bulges)) > L["bulge_median_mm"]:
        w = max(rows, key=lambda x: x.get("bulge_mm", -1))
        out["fails"].append(f"the collar bulges: its surface stands {out['bulge_mm']['worst']} mm outside the straight "
                            f"line from the neck to its rim (sector {w['sector_deg']:.0f}; median over the sectors "
                            f"{out['bulge_mm']['median']} mm; limits {L['bulge_mm']:.0f} and {L['bulge_median_mm']:.0f} mm): "
                            "it reads as a shelf round the neck, not as shoulders")
    if thick:
        share = float(np.mean([s for _t, s in thick]))
        med = float(np.median([t for t, _s in thick]))
        out["thickness_mm"] = {"median": round(med, 1), "worst": round(max(t for t, _s in thick), 1),
                               "under_share": round(share, 2)}
        if share >= L["under_share"] and med > L["thickness_mm"]:
            out["fails"].append(f"the collar is thick: it stands {med:.1f} mm over the surface under it (median along "
                                f"the middle of the line from neck to rim; limit {L['thickness_mm']:.0f} mm): a layer "
                                "laid on, not the shoulders' own surface")
        elif share < L["under_share"]:
            out["says"].append(f"the collar has something under it on {share:.0%} of its middle: mostly it is the only "
                               "surface there, so its thickness is not judged (its bulge is)")
    else:
        out["says"].append("nothing lies under the collar along its own normal: it is the only surface there, so its "
                           "thickness is not judged (its bulge is)")
    LOG.info("collar: bulge %s, thickness %s, fails %s", out.get("bulge_mm"), out.get("thickness_mm"), out["fails"])
    return out
