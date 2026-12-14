"""head.join (stage B2) and body.weights_transfer (B4) for a head on an existing rigged body.

The head stays its own mesh (section 5.1: the engine keeps every shape for every vertex of a mesh, so shapes live on the
head only). What is done here, in numpy, before Blender puts the pieces together:

  collar   from the body's own skeleton: between its Neck and Head joints (RPG_Forge BUILD 148: long hair hides the neck,
           so the collar comes from the skeleton, never from the outline)
  scale    by the distance between the pupils (an adult's is about 63 mm and varies little; long hair cannot throw it
           off, as it does a height or a neck width)
  place    the head's chin on the body's chin (the most forward point of the body's front, above the collar), centred
           across on the body's neck, front-to-back by the fronts of the two necks (hair at the back ignored)
  neck     the head's neck cut a little below the collar so it reaches into it, and its lowest few centimetres eased onto
           the width of the body's own neck there, so there is neither a gap nor a poke-through
  tone     the head's colour matched to the body's neck at the join, fading out by the jaw
  weights  by match and fill (written here from Abdrashitov et al. 2023, "Robust Skin Weights Transfer via Weight
           Inpainting"; ledger key robust_skin_weights_transfer, patent look recorded): a head vertex takes the weights
           of the body's nearest surface point where the two lie close and face the same way; everywhere else the weights
           are solved smoothly across the head (a harmonic fill on the head's own mesh); eyes go to new Eye_L and Eye_R
           bones under the Head bone

    plan(body_glb, head_state, t, ...) -> everything Blender needs (written to join.json and head_placed.glb)
"""
from __future__ import annotations

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree

from ..geom.meshio import Glb
from . import landmarks as lmk
from . import template as tm

IPD_M = 0.063
SKIN_PARTS = ["face", "head_neck"]
MATCH_DIST_SHARE = 0.012          # of the body's height: closer than this counts as the same surface
MATCH_ANGLE_DEG = 35.0


def body_skin(path) -> dict:
    """The body's bound mesh, its per-vertex joints and weights, and its joints by name (rest positions, metres)."""
    g = Glb.load(path)
    j = g.j
    m = g.mesh()
    sk = j["skins"][0]
    names = [j["nodes"][k].get("name", f"joint{k}") for k in sk["joints"]]
    W = g.world_matrices()
    pos = {names[i]: W[k][:3, 3].copy() for i, k in enumerate(sk["joints"])}
    J, Wt = [], []
    for node in j["nodes"]:
        if "mesh" in node and "skin" in node:
            for prim in j["meshes"][node["mesh"]]["primitives"]:
                at = prim["attributes"]
                if "JOINTS_0" in at:
                    J.append(g.accessor(at["JOINTS_0"]).astype(np.int64))
                    Wt.append(g.accessor(at["WEIGHTS_0"]).astype(np.float64))
    Jv = np.concatenate(J) if J else np.zeros((len(m["P"]), 4), np.int64)
    Wv = np.concatenate(Wt) if Wt else np.zeros((len(m["P"]), 4))
    if len(Jv) != len(m["P"]):
        raise ValueError("the body's skin data does not match its mesh (more than one skinned mesh?)")
    texs = []
    for mat in m["materials"]:
        try:
            im = g.texture_image(mat, "baseColorTexture")
            texs.append(None if im is None else np.asarray(im.convert("RGB")))
        except Exception:  # noqa: BLE001
            texs.append(None)
    return {"P": m["P"], "F": m["F"], "UV": m["UV"], "fm": m["face_material"], "texs": texs, "J": Jv, "W": Wv,
            "names": names, "joints": pos}


def find_joint(names, *want) -> str | None:
    low = {n.lower(): n for n in names}
    for w in want:
        for k, n in low.items():
            if k.endswith(w.lower()) or k.endswith(":" + w.lower()):
                return n
    return None


THROAT_BELOW_CHIN_M = 0.020   # the neck is reshaped only below this (the face above it is the likeness)
CLEAN_NECK_BLEND_M = 0.03     # below the throat the neck goes over to the template's own over these 3 cm
NECK_DEPTH_PER_WIDTH = 1.05   # a neck is about as deep, front to back, as it is wide
NECK_STRETCH_MOST = 1.8        # how far a short neck may be lengthened to reach the skeleton's collar
NECK_WIDTH_PER_IPD = 1.8       # a neck below the throat is never narrower than this many pupil distances (about 11 cm)
NECK_CHIN_ABOVE_NECK_JOINT_M = 0.10   # the chin at most this far above the neck joint (scaled by the body's height)
NECK_TUBE_SHARE = 1.15   # a neck that flares from the throat is drawn in to at most this many times the throat's width
NECK_RADIUS_M = 0.07     # the body's neck is measured within this of the neck joint's axis (long hair hangs further out)


def _slices(P, y0, y1, n=40, band=None, cx=None, axis=None):
    if axis is not None:
        P = P[np.hypot(P[:, 0] - axis[0], P[:, 2] - axis[2]) < NECK_RADIUS_M]
    out = []
    for a in np.linspace(y0, y1, n + 1)[:-1]:
        b = a + (y1 - y0) / n
        sel = (P[:, 1] >= a) & (P[:, 1] < b)
        if band is not None:
            sel &= np.abs(P[:, 0] - cx) <= band
        if sel.sum() < 6:
            continue
        xs = np.sort(P[sel, 0])
        lo, hi = xs[int(len(xs) * 0.02)], xs[int(len(xs) * 0.98) - 1]
        zs = np.sort(P[sel, 2])
        out.append({"y": (a + b) / 2, "width": hi - lo, "cx": (hi + lo) / 2, "front": zs[int(len(zs) * 0.98) - 1],
                    "cz": float(np.median(P[sel, 2]))})
    return out


def plan(body: dict, state: dict, t: dict, tpl_vid: np.ndarray, collar_share: float = 0.15, ipd_m: float = IPD_M,
         overlap_m: float = 0.015, head_tex=None, P_clean: np.ndarray | None = None, placement: str = "proportion",
         prof: str = "realistic", own_crown_y: float | None = None, shoulders_y: float | None = None) -> dict:
    """P_clean: the template as head.fit aligned it (its identity shapes on, before the wrap), in the head's frame. Below
    the throat the head's neck is eased onto it: the wrap pulls the neck toward whatever the likeness target has there
    (long hair, a collar), and a neck made from that is crumpled."""
    Pb = body["P"]
    h = float(Pb[:, 1].max() - Pb[:, 1].min())
    neck_n = find_joint(body["names"], "Neck")
    head_n = find_joint(body["names"], "Head")
    if not neck_n or not head_n:
        raise ValueError(f"the body's skeleton has no Neck and Head joints (it has {', '.join(body['names'][:12])} ...)")
    yN, yH = float(body["joints"][neck_n][1]), float(body["joints"][head_n][1])
    zc = yN + collar_share * (yH - yN)
    # the body's neck at the collar: middle across, and its front (a narrow band down the middle: hair falls at the sides)
    ax = body["joints"][neck_n]
    ring = _slices(Pb, zc - 0.01, zc + 0.01, n=1, axis=ax)
    # across, the head is centred on the skeleton (the Neck and Head joints): a ring's middle is thrown off by whatever
    # is left of the body's neck once its hair is left out (here only its front), by a turned head or a collar
    cx = 0.5 * (float(body["joints"][neck_n][0]) + float(body["joints"][head_n][0]))
    neck_w = ring[0]["width"] if ring else 0.11
    front_band = _slices(Pb, zc - 0.006, zc + 0.006, n=1, band=0.25 * neck_w, cx=cx, axis=ax)
    b_front = front_band[0]["front"] if front_band else float(body["joints"][neck_n][2]) + 0.05
    # the body's chin: the most forward slice of its front between the collar and 16 cm above, after the throat's hollow
    prof = _slices(Pb, zc, zc + 0.16, n=32, band=0.2 * neck_w, cx=cx)
    chin_y = None
    if len(prof) >= 6:
        fr = np.array([p["front"] for p in prof])
        ys = np.array([p["y"] for p in prof])
        k0 = int(np.argmin(fr[: max(3, len(fr) // 2)]))        # the throat: the most recessed in the lower half
        k1 = k0 + int(np.argmax(fr[k0:]))
        if fr[k1] - fr[k0] > 0.01:
            chin_y = float(ys[k1])
    P = np.asarray(state["P"], float)
    v = lambda k: tpl_vid[lmk.NAMED[k]]
    # P4, level: the head's tilt (its eye line against the horizontal) and its turn (against the line of the body's
    # shoulders, the two Arm joints) taken out, about the chin, before it is placed. The first subject's head came 3.9
    # degrees tilted and 5.5 turned from the likeness target
    R_level, level = _level(P, t, body, v)
    pivot = P[v("chin")] if v("chin") >= 0 else P[t["parts"]["face"]][np.argmin(P[t["parts"]["face"], 1])]
    P = (P - pivot) @ R_level.T + pivot
    if P_clean is not None and len(P_clean) == len(P):
        P_clean = (np.asarray(P_clean, float) - pivot) @ R_level.T + pivot
    ipd_now = float(np.linalg.norm(P[t["parts"]["eyeball_L"]].mean(0) - P[t["parts"]["eyeball_R"]].mean(0)))
    s = ipd_m / ipd_now
    chin = P[v("chin")] if v("chin") >= 0 else P[t["parts"]["face"]][np.argmin(P[t["parts"]["face"], 1])]
    head_neck = P[t["parts"]["head_neck"]]
    # the head's own neck: its middle across and its front, on a band at throat height (below the chin)
    io = lmk.interocular(P[np.clip(tpl_vid, 0, None)])
    throat_y = chin[1] - 0.45 * io
    hs = _slices(P[np.r_[t["parts"]["head_neck"], t["parts"]["face"]]], throat_y - 0.004, throat_y + 0.004, n=1)
    hcx = hs[0]["cx"] if hs else float(chin[0])
    hfront_s = _slices(P[np.r_[t["parts"]["head_neck"], t["parts"]["face"]]], throat_y - 0.004, throat_y + 0.004, n=1,
                       band=0.25 * (hs[0]["width"] if hs else 0.1), cx=hcx)
    h_front = hfront_s[0]["front"] if hfront_s else float(chin[2]) - 0.03
    if chin_y is None:                                          # no chin found: the head's top on the body's top less hair
        top_b = float(Pb[Pb[:, 1] > zc, 1].max()) - 0.01
        ty = top_b - s * float(P[t["skin"], 1].max())
        how_y = "top of the body's head less 1 cm of hair (no chin found)"
    else:
        ty = chin_y - s * float(chin[1])
        how_y = "chin on the body's chin"
    # never a neck longer than a person's: a generated body's own neck is often long (it was made under long hair), and
    # a head set on its chin stands on a long thin stalk. The chin goes no higher than a natural neck's length above the
    # neck joint (the base of the neck); the body's head above the cut is dropped, so lowering the head costs nothing
    chin_most = yN + NECK_CHIN_ABOVE_NECK_JOINT_M * (h / 1.70)
    reported = {"body_chin_m": None if chin_y is None else round(chin_y, 4), "neck_joint_limit_m": round(chin_most, 4)}
    if placement == "chin":                     # the old placement, kept as a setting for the test (build 2b)
        if s * float(chin[1]) + ty > chin_most:
            ty = chin_most - s * float(chin[1])
            how_y += f", lowered to a natural neck ({NECK_CHIN_ABOVE_NECK_JOINT_M * 100:.0f} cm chin over the neck joint at 1.70 m)"
    else:
        # P2: the chin at the shoulder tops plus the profile's share of the body's own stature (its own crown, its hair
        # left out). The body's own chin and the Neck joint's limit come from the body's own head (often small, its
        # neck long): they are only reported now
        from ..body import proportions as pr
        floor = float(Pb[:, 1].min())
        own = own_crown_y if own_crown_y is not None else float(Pb[:, 1].max())
        arms = [body["joints"][a] for a in (find_joint(body["names"], "LeftArm"), find_joint(body["names"], "RightArm")) if a]
        sh = shoulders_y if shoulders_y is not None else (pr.shoulder_tops(Pb, arms) if len(arms) == 2 else None)
        if sh is not None:
            # the profile's share to start, then as near the body's own crown as the chin's band allows: a body whose
            # shoulders sit low (its own proportions) would otherwise leave the new crown short of its own height
            Rp = pr.profile(prof)
            stature = own - floor
            head_h = s * float(P[t["skin"], 1].max() - chin[1])
            lo_, hi_ = Rp["chin_over_shoulders"]
            want = (own - head_h - sh) / stature
            share = float(np.clip(want, lo_ + 0.002, hi_ - 0.002))
            chin_target = sh + share * stature
            ty = chin_target - s * float(chin[1])
            how_y = (f"chin at the shoulder tops ({sh:.3f} m) plus {share:.3f} of the body's own stature "
                     f"({stature:.3f} m, its hair left out): the crown as near the body's own as the chin's band "
                     f"({lo_} to {hi_}) allows")
            reported.update({"shoulder_tops_m": round(sh, 4), "own_crown_m": round(own, 4),
                             "chin_m": round(chin_target, 4), "crown_m": round(chin_target - s * float(chin[1]) +
                                                                                s * float(P[t["skin"], 1].max()), 4)})
            if (sh - floor) / max(own - floor, 1e-6) < 0.80:
                reported["says"] = (f"the body's shoulder tops are at {(sh - floor) / (own - floor):.3f} of its stature, "
                                    "under 0.80: the body's own proportions (build 4b)")
        else:
            how_y += " (no Arm joints: placed by the body's chin)"
    # front-to-back: the head's neck front onto the body's at the collar (the head's front at the collar height)
    tz = b_front - s * h_front
    # the collar goes down, never the head up, when the chin would come within 3 cm of it
    chin_placed = s * float(chin[1]) + ty
    if placement != "chin" and chin_placed - zc < 0.03:
        zc_new = max(chin_placed - 0.03, yN - 0.5 * (yH - yN))
        reported["collar_lowered_m"] = round(zc - zc_new, 4)
        zc = zc_new
    tx = cx - s * hcx
    T = np.array([tx, ty, tz])
    Q = P * s + T
    # the collar stays where the skeleton puts it. A head whose own neck stops short of it has its neck lengthened, from
    # the throat down, to reach just past the cut (at most NECK_STRETCH_MOST times; only past that is the collar raised).
    # Raising the collar instead leaves the body's own neck showing between the two: a pale band and a step.
    skin_ids = np.nonzero(t["skin"])[0]
    chin_q = Q[v("chin")] if v("chin") >= 0 else Q[t["parts"]["face"]][np.argmin(Q[t["parts"]["face"], 1])]
    neck_bottom = float(Q[t["parts"]["head_neck"], 1].min())
    zc_skeleton = zc
    overlap_m = 0.015                                   # the head's neck reaches 15 mm below the collar, into the clothes
    y_top = float(chin_q[1]) - THROAT_BELOW_CHIN_M      # nothing above the throat is changed
    if P_clean is not None and len(P_clean) == len(Q):
        Cq = np.asarray(P_clean, float) * s + T
        sel = skin_ids[Q[skin_ids, 1] < y_top]
        e = np.clip((y_top - Q[sel, 1]) / CLEAN_NECK_BLEND_M, 0, 1)
        e = e * e * (3 - 2 * e)
        Q[sel] += (Cq[sel] - Q[sel]) * e[:, None]
        neck_bottom = float(Q[t["parts"]["head_neck"], 1].min())
    want_bottom = zc - overlap_m - 0.004
    # the template's neck flares out at its foot toward the shoulders; that flare is never wanted (the body has its own
    # shoulders), so the neck's waist (its narrowest ring below the throat) is what is brought down to the collar, and
    # what lay below the waist goes below the cut and is dropped
    rings = _slices(Q[skin_ids], neck_bottom, y_top, n=20)
    waist_y = neck_bottom
    flare_drawn_in = False
    if len(rings) >= 5:
        wy = np.array([r_["y"] for r_ in rings])
        ww = np.array([r_["width"] for r_ in rings])
        waist_y = float(wy[int(np.argmin(ww))])
        # a neck whose narrowest ring is in its upper half flares from the throat down (MakeHuman's: 8 cm at the
        # throat, 13 to 18 cm 3.5 cm lower, its cut taking in the trapezius). Dropping all below that ring and
        # stretching what is left cannot reach the collar (the collar went up to 0.81 of the way to the Head joint and
        # the head sat on the clothes). The whole neck is kept instead and drawn in to a tube, from the throat down
        if waist_y > neck_bottom + 0.5 * (y_top - neck_bottom):
            o = np.argsort(-wy)
            w_throat = float(np.median(ww[o[:3]]))
            w_max = max(NECK_TUBE_SHARE * w_throat, NECK_WIDTH_PER_IPD * ipd_m)
            lo_ = skin_ids[Q[skin_ids, 1] < y_top]
            ys_l = Q[lo_, 1]
            edges = np.linspace(ys_l.min() - 1e-6, y_top + 1e-6, 25)
            for a_, b_ in zip(edges[:-1], edges[1:]):
                rg = lo_[(ys_l >= a_) & (ys_l < b_)]
                if len(rg) < 6:
                    continue
                w_now = float(np.percentile(Q[rg, 0], 98) - np.percentile(Q[rg, 0], 2))
                if w_now <= w_max:
                    continue
                cx_, cz_ = float(np.median(Q[rg, 0])), float(np.median(Q[rg, 2]))
                ease = np.clip((y_top - Q[rg, 1]) / 0.02, 0, 1)
                kk = 1.0 + (w_max / w_now - 1.0) * ease
                Q[rg, 0] = cx_ + (Q[rg, 0] - cx_) * kk
                Q[rg, 2] = cz_ + (Q[rg, 2] - cz_) * kk
            waist_y = neck_bottom
            flare_drawn_in = True
    stretch = 1.0
    if waist_y > want_bottom and y_top > waist_y:
        stretch = min((y_top - want_bottom) / (y_top - waist_y), NECK_STRETCH_MOST)
        lo = Q[skin_ids, 1] < y_top
        ids = skin_ids[lo]
        Q[ids, 1] = y_top - (y_top - Q[ids, 1]) * stretch
    waist_y = y_top - (y_top - waist_y) * stretch
    neck_bottom = waist_y
    zc = float(np.clip(max(zc, waist_y + overlap_m + 0.004), yN, yH))
    cut_y = zc - overlap_m
    # the neck's cross-section conformed to the body's, ring by ring, fully at the collar and fading out by the throat:
    # across, its width and middle; front to back, its front, its depth scaled as its width was
    ys_ = np.linspace(cut_y - 0.006, y_top, 26)
    rows = []
    for k in range(len(ys_) - 1):
        a_, b_ = ys_[k], ys_[k + 1]
        br = _slices(Pb, a_, b_, n=1, axis=ax)
        hr = _slices(Q[skin_ids], a_, b_, n=1)
        if br and hr:
            fr_b = _slices(Pb, a_, b_, n=1, band=0.25 * br[0]["width"], cx=br[0]["cx"], axis=ax)
            fr_h = _slices(Q[skin_ids], a_, b_, n=1, band=0.25 * hr[0]["width"], cx=hr[0]["cx"])
            rows.append(((a_ + b_) / 2, br[0]["width"], br[0]["cx"], (fr_b or br)[0]["front"],
                         hr[0]["width"], hr[0]["cx"], (fr_h or hr)[0]["front"]))
    conformed = 0
    if len(rows) >= 3:
        R_ = np.array(rows)
        for i in range(1, 7):                           # each measure smoothed over its neighbours (a ring is noisy)
            col = R_[:, i].copy()
            R_[:, i] = [np.median(col[max(0, k - 2): k + 3]) for k in range(len(col))]
        sel = skin_ids[Q[skin_ids, 1] < y_top]
        Q, conformed = _conform_neck(Q, t, sel, R_, zc, y_top, ipd_m)
    drop_below = cut_y
    shapes = {k: (np.asarray(v_) @ R_level.T) * s for k, v_ in (state.get("shapes") or {}).items()}
    eye_c = {sd: (((np.asarray(state["eye_centres"][sd]) - pivot) @ R_level.T + pivot) * s + T).tolist()
             for sd in ("L", "R")} if state.get("eye_centres") \
        else {sd: Q[t["parts"]["eyeball_" + sd]].mean(0).tolist() for sd in ("L", "R")}
    return {"collar_y": zc, "collar_share": round((zc - yN) / max(yH - yN, 1e-9), 3), "collar_from_skeleton_y": zc_skeleton,
            "head_neck_bottom_y": neck_bottom, "neck_joint": neck_n, "head_joint": head_n,
            "body_height_m": h, "scale": s, "translation": T.tolist(), "placed_by": how_y, "chin_found": chin_y is not None,
            "placement": placement, "placement_numbers": reported, "level": level,
            "level_rotation": R_level.tolist(), "level_pivot": pivot.tolist(),
            "cut_y": drop_below, "P": Q, "shapes": shapes, "eye_centres": eye_c, "body_neck_width_m": neck_w,
            "ipd_m": ipd_m, "ipd_before_m": ipd_now, "neck_stretch": round(float(stretch), 3), "neck_waist_y": waist_y,
            "neck_vertices_conformed": conformed, "neck_flare_drawn_in": flare_drawn_in}


def _level(P: np.ndarray, t: dict, body: dict, v) -> tuple[np.ndarray, dict]:
    """The rotation that levels the head's eye line (no tilt) and squares it to the body's shoulders (no turn)."""
    import math
    eL = P[t["parts"]["eyeball_L"]].mean(0)
    eR = P[t["parts"]["eyeball_R"]].mean(0)
    d = eL - eR
    if d[0] < 0:
        d = -d
    a = None
    al, ar = find_joint(body["names"], "LeftArm"), find_joint(body["names"], "RightArm")
    if al and ar:
        a = np.asarray(body["joints"][al]) - np.asarray(body["joints"][ar])
        if a[0] < 0:
            a = -a
    tilt = math.atan2(d[1], d[0])
    turn = math.atan2(d[2], d[0]) - (math.atan2(a[2], a[0]) if a is not None else 0.0)
    cz, sz = math.cos(-tilt), math.sin(-tilt)
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1.0]])
    cy, sy = math.cos(turn), math.sin(turn)
    Ry = np.array([[cy, 0, sy], [0, 1.0, 0], [-sy, 0, cy]])
    return Rz @ Ry, {"tilt_deg_taken_out": round(math.degrees(tilt), 2), "turn_deg_taken_out": round(math.degrees(turn), 2)}


def _ellipse_target(Q: np.ndarray, ids: np.ndarray, R_: np.ndarray) -> np.ndarray:
    """Each of these vertices put onto the body's neck section at its height: an ellipse its width across, about as deep
    as it is wide, its front where the body's is; each vertex moved along its own direction from the ellipse's middle."""
    y = Q[ids, 1]
    bw, bcx, bfr = (np.interp(y, R_[:, 0], R_[:, i]) for i in (1, 2, 3))
    ha = bw / 2
    hb = ha * NECK_DEPTH_PER_WIDTH
    cz = bfr - hb
    rx, rz = Q[ids, 0] - bcx, Q[ids, 2] - cz
    r = np.hypot(rx / np.maximum(ha, 1e-6), rz / np.maximum(hb, 1e-6))
    out = Q[ids].copy()
    out[:, 0] = bcx + rx / np.maximum(r, 1e-6)
    out[:, 2] = cz + rz / np.maximum(r, 1e-6)
    return out


def _conform_neck(Q: np.ndarray, t: dict, sel: np.ndarray, R_: np.ndarray, zc: float, y_top: float, ipd: float = IPD_M):
    """The neck below the throat brought onto the body's neck section at the collar by a smooth deformation: the collar's
    band (the vertices below the collar, and 4 mm above it) is put onto the body's section; nothing at or above the
    throat moves; everything between takes the displacement that varies least across the head's own mesh (a harmonic
    fill of the displacement, so the change spreads evenly up the neck). Moving each vertex onto a section ring by ring
    folds any part of the surface that runs across the neck (the template's trapezius, the nape under the skull) into a
    crumpled ridge; a smooth displacement cannot."""
    fi = tm.faces_of(t, SKIN_PARTS)
    E = np.unique(np.sort(np.concatenate([t["F"][fi][:, [0, 1]], t["F"][fi][:, [1, 2]], t["F"][fi][:, [2, 0]]]), 1),
                  axis=0)
    n = len(Q)
    A = sparse.coo_matrix((np.ones(2 * len(E)), (np.r_[E[:, 0], E[:, 1]], np.r_[E[:, 1], E[:, 0]])), shape=(n, n)).tocsr()
    A.data[:] = 1
    L = (sparse.diags(np.asarray(A.sum(1)).ravel()) - A).tocsr()

    def fill(D, free):
        if len(free):
            known = np.setdiff1d(np.arange(n), free)
            rhs = -(L[free][:, known] @ D[known])
            reg = sparse.identity(len(free)) * 1e-9
            D[free] = np.asarray(spsolve((L[free][:, free] + reg).tocsc(), rhs)).reshape(len(free), 3)
        return D

    # 1. the neck's open foot brought down to the collar all the way round. A template's neck is cut on a slant (here
    #    its back ends centimetres above its front), so a stretch from the throat cannot reach the collar behind; the
    #    foot's drop is spread up the back of the head as far as the eyes' height, the face held where it is
    Ff = t["F"][fi]
    Ef = np.sort(np.concatenate([Ff[:, [0, 1]], Ff[:, [1, 2]], Ff[:, [2, 0]]]), 1)
    ue, ce = np.unique(Ef, axis=0, return_counts=True)
    bnd = np.unique(ue[ce == 1])
    neck_part = np.zeros(n, bool)
    neck_part[t["parts"]["head_neck"]] = True
    foot = bnd[neck_part[bnd] & (Q[bnd, 1] < y_top - 0.005)]
    want = zc - 0.015 - 0.004
    if len(foot) >= 6:
        D = np.zeros_like(Q)
        D[foot, 1] = np.minimum(want - Q[foot, 1], 0.0)
        if np.abs(D[foot, 1]).max() > 0.002:
            eye_y = float(np.median(Q[np.r_[t["parts"]["eyeball_L"], t["parts"]["eyeball_R"]], 1]))
            face_part = np.zeros(n, bool)
            face_part[t["parts"]["face"]] = True
            movable = np.zeros(n, bool)
            movable[np.unique(Ff)] = True
            movable &= (Q[:, 1] < eye_y) & ~(face_part & (Q[:, 1] >= y_top))
            movable[foot] = False
            D = fill(D, np.nonzero(movable)[0])
            Q = Q + D
    sel = np.nonzero(np.isin(np.arange(n), np.unique(Ff)) & (Q[:, 1] < y_top))[0]
    # 2. the collar's band onto the body's section, the rest of the neck below the throat following smoothly
    band = sel[Q[sel, 1] < zc + 0.004]
    if len(band) < 8:
        return Q, 0
    # the section the band goes onto: the body's, but never thinner than the head's own neck at the throat less a
    # tenth (a narrower body neck stays hidden inside the head's; a neck made as thin as a generated body's upper neck
    # reads as strained)
    thr = sel[Q[sel, 1] > y_top - 0.02]
    if len(thr) > 8:
        w_head = float(np.percentile(Q[thr, 0], 98) - np.percentile(Q[thr, 0], 2)) * 0.9
        R_ = R_.copy()
        R_[:, 1] = np.maximum(R_[:, 1], max(w_head, NECK_WIDTH_PER_IPD * ipd))
    D = np.zeros_like(Q)
    D[band] = _ellipse_target(Q, band, R_) - Q[band]
    free = np.setdiff1d(sel, band)
    D = fill(D, free)
    Q = Q + D
    # a neck as wide as a person's: the likeness target's neck is often thin (it was made under long hair), and a tube
    # thinner than about 1.6 pupil distances reads as a strained stalk. Each ring below the throat is widened about its
    # own middle to that width (and deepened in step), coming in over the first 2.5 cm under the throat
    if len(free):
        w_min = NECK_WIDTH_PER_IPD * ipd
        ys = Q[free, 1]
        edges = np.linspace(ys.min() - 1e-6, ys.max() + 1e-6, 24)
        for a_, b_ in zip(edges[:-1], edges[1:]):
            ring = free[(ys >= a_) & (ys < b_)]
            if len(ring) < 6:
                continue
            x = Q[ring, 0]
            w_now = float(np.percentile(x, 98) - np.percentile(x, 2))
            if w_now >= w_min or w_now <= 1e-4:
                continue
            k = w_min / w_now
            cx_, cz_ = float(np.median(x)), float(np.median(Q[ring, 2]))
            ease = np.clip((y_top - Q[ring, 1]) / 0.025, 0, 1)[:, None]
            kk = 1.0 + (k - 1.0) * ease
            Q[ring, 0] = cx_ + (Q[ring, 0] - cx_) * kk[:, 0]
            Q[ring, 2] = cz_ + (Q[ring, 2] - cz_) * kk[:, 0]
    # (the template's own neck is kept between the throat and the collar's band: drawing everything that stands past
    #  the body's section in made the whole neck the body's thin upper neck, a long strained column)
    # what crumples the wrap or the stretch left below the throat smoothed out (a few gentle passes, none at the throat,
    # none in the collar's band, which stays on the body's section)
    if len(free):
        nb = np.asarray(A.sum(1)).ravel()
        w = np.clip((y_top - Q[free, 1]) / 0.02, 0, 1)[:, None] * 0.5
        for _ in range(12):
            avg = (A @ Q)[free] / np.maximum(nb[free], 1)[:, None]
            Q[free] += (avg - Q[free]) * w
    return Q, int(len(sel))


ALLOWED = ("head", "neck", "spine", "shoulder")


def head_weights(body: dict, P: np.ndarray, t: dict, meshes: dict, neck_n: str, head_n: str,
                 collar_y: float | None = None) -> dict:
    """Weights for every head vertex, by bone name: match and fill. Eyeballs: their eye bone, whole."""
    Pb = body["P"]
    h = float(np.ptp(Pb[:, 1]))
    sel = Pb[:, 1] > P[t["skin"], 1].min() - 0.05
    idx = np.nonzero(sel)[0]
    Nb = tm.vertex_normals(Pb, body["F"])
    Nh = tm.vertex_normals(P, t["F"])
    tree = cKDTree(Pb[idx])
    head_ids = np.unique(np.concatenate([t["parts"][p] for m in ("Head", "Teeth", "Tongue") for p in t["meshes"][m]]))
    d, j = tree.query(P[head_ids])
    bj = idx[j]
    cosang = np.einsum("ij,ij->i", Nb[bj], Nh[head_ids])
    is_skin = t["skin"][head_ids]
    allowed_j = np.array([any(a in n.lower() for a in ALLOWED) for n in body["names"]])
    dom = body["J"][bj, np.argmax(body["W"][bj], 1)]
    ok = (d < MATCH_DIST_SHARE * h) & (cosang > np.cos(np.radians(MATCH_ANGLE_DEG))) & is_skin & allowed_j[dom]
    # the head's neck below the collar (and 1 cm above): the body's own weights there, whatever the normal
    if collar_y is not None:
        low = (P[head_ids, 1] < collar_y + 0.01) & is_skin
        ring = np.nonzero((Pb[:, 1] > collar_y - 0.03) & (Pb[:, 1] < collar_y + 0.01))[0]
        if len(ring) and low.any():
            rt = cKDTree(Pb[ring])
            _, rj = rt.query(P[head_ids[low]])
            bj = bj.copy()
            bj[np.nonzero(low)[0]] = ring[rj]
            ok = ok | (low & allowed_j[body["J"][bj, np.argmax(body["W"][bj], 1)]])
    bones = sorted({body["names"][k] for k in np.unique(body["J"][bj[ok]][body["W"][bj[ok]] > 0])
                    if allowed_j[k]} | {head_n, neck_n})
    bi = {b: i for i, b in enumerate(bones)}
    n = len(head_ids)
    Wm = np.zeros((n, len(bones)))
    for r_, (jj, ww) in enumerate(zip(body["J"][bj], body["W"][bj])):
        if ok[r_]:
            for a, w in zip(jj, ww):
                if w > 0:
                    nm = body["names"][a]
                    if nm in bi and any(x in nm.lower() for x in ALLOWED):
                        Wm[r_, bi[nm]] += w
    # the fill: unknown rows solved by a harmonic fill over the head's own mesh (known rows held)
    loc = -np.ones(len(P), np.int64)
    loc[head_ids] = np.arange(n)
    Fh = t["F"][(loc[t["F"]] >= 0).all(1)]
    E = np.unique(np.sort(np.concatenate([Fh[:, [0, 1]], Fh[:, [1, 2]], Fh[:, [2, 0]]]), 1), axis=0)
    E = loc[E]
    A = sparse.coo_matrix((np.ones(2 * len(E)), (np.r_[E[:, 0], E[:, 1]], np.r_[E[:, 1], E[:, 0]])), shape=(n, n)).tocsr()
    A.data[:] = 1
    L = (sparse.diags(np.asarray(A.sum(1)).ravel()) - A).tocsr()
    known = ok.copy()
    # parts no surface matches (teeth, tongue, sockets, the top of the skull): anchor the very top to the Head bone
    top = P[head_ids, 1] > np.percentile(P[t["skin"], 1], 85)
    anchor = top & ~known
    Wm[anchor] = 0
    Wm[anchor, bi[head_n]] = 1
    known |= anchor
    unk = np.nonzero(~known)[0]
    kn = np.nonzero(known)[0]
    filled = 0
    if len(unk):
        Luu = L[unk][:, unk].tocsc()
        Luk = L[unk][:, kn]
        rhs = -Luk @ Wm[kn]
        # pieces not joined to any known vertex (teeth, tongue) have a singular block: a tiny pull to the Head bone
        reg = sparse.identity(len(unk)) * 1e-6
        prior = np.zeros((len(unk), len(bones)))
        prior[:, bi[head_n]] = 1e-6
        sol = spsolve((Luu + reg).tocsc(), rhs + prior)
        sol = np.asarray(sol).reshape(len(unk), -1)
        Wm[unk] = np.clip(sol, 0, None)
        filled = len(unk)
    Wm /= np.maximum(Wm.sum(1, keepdims=True), 1e-9)
    # at most four bones a vertex (what the engine takes), renormalised
    if Wm.shape[1] > 4:
        order = np.argsort(-Wm, 1)
        cut = np.zeros_like(Wm, bool)
        np.put_along_axis(cut, order[:, 4:], True, 1)
        Wm[cut] = 0
        Wm /= np.maximum(Wm.sum(1, keepdims=True), 1e-9)
    out = {"bones": bones, "vertex": head_ids, "weights": Wm, "matched": int(ok.sum()), "filled": int(filled),
           "anchored_top": int(anchor.sum())}
    return out


def tone_match(tex: np.ndarray, t: dict, P_placed: np.ndarray, texels: dict, body: dict, collar_y: float,
               jaw_y: float, skip_v: np.ndarray | None = None) -> tuple[np.ndarray, dict]:
    """The head's sheet matched in colour to the body's neck at the join, and the neck cleaned of the target's hair.

    The body's neck colour just below the collar against the head's just above it: the whole correction at the join (so
    the two meet in one colour, with no pale band), fading to none by the jaw. Below the jaw, a texel that reads as hair
    rather than skin (much darker than the skin there, or far from it in colour: the likeness target's long hair was
    painted onto its neck's sides) is repainted with the skin colour of its height, from the body's at the collar to the
    face's at the jaw."""
    from . import render
    Pb = body["P"]
    ax = body["joints"][find_joint(body["names"], "Neck")]
    band = (Pb[:, 1] > collar_y - 0.04) & (Pb[:, 1] < collar_y - 0.005) & \
        (np.hypot(Pb[:, 0] - ax[0], Pb[:, 2] - ax[2]) < NECK_RADIUS_M)
    if skip_v is not None:                                      # the body's own hair is never its skin colour
        band &= ~skip_v
    vm = np.full(len(Pb), -1)
    vm[body["F"].ravel()] = np.repeat(body["fm"], 3)
    cols = []
    for k, tx in enumerate(body["texs"]):
        s = band & (vm == k)
        if tx is not None and s.any():
            cols.append(render.sample(tx, body["UV"][s, 0], body["UV"][s, 1])[:, :3])
    allc = np.concatenate(cols) if cols else np.zeros((0, 3))
    X = np.einsum("ij,ijk->ik", texels["w"], P_placed[t["F"][texels["face"]]])
    skin_face = t["skin"][t["F"][texels["face"]]].all(1)
    cur = tex[texels["ys"], texels["xs"]].astype(float)
    lum = cur.mean(1)
    # the face's own skin colour at the jaw: the lower face, its brighter half (hair and shadow left out)
    jw = skin_face & (X[:, 1] > jaw_y) & (X[:, 1] < jaw_y + 0.03)
    if jw.sum() < 50:
        return tex, {"matched": False, "why": "no head texels at the jaw"}
    face_skin = np.median(cur[jw][lum[jw] >= np.median(lum[jw])], 0)
    near = skin_face & (X[:, 1] > collar_y) & (X[:, 1] < collar_y + 0.03)
    if near.sum() < 50:
        return tex, {"matched": False, "why": "no head texels at the collar"}
    hcol = np.median(cur[near][lum[near] >= np.median(lum[near])], 0)
    skinlike = np.linalg.norm(allc - hcol, axis=1) < 110 if len(allc) else np.zeros(0, bool)
    matched = int(skinlike.sum()) >= 20
    # no body skin at the collar (hair or cloth there): the colour is left as baked, but the target's hair painted on
    # the neck is still cleaned, toward the face's own skin (it used to be left on, as dark streaks down the neck)
    # (toward the face's skin, not the head's own colour at the collar: there, on the nape and the neck's sides, that
    # colour is partly the target's hair, and cleaning toward it left flat dark patches)
    bcol = np.median(allc[skinlike], 0) if matched else face_skin
    gain = np.clip(bcol / np.maximum(hcol, 1), 0.5, 2.0) if matched else np.ones(3)
    f = np.clip((jaw_y - X[:, 1]) / max(jaw_y - collar_y, 1e-6), 0, 1)
    f = f * f * (3 - 2 * f)
    out = cur * (1 + (gain - 1) * f[:, None])
    # hair below the jaw, repainted as the skin of its height
    ref = face_skin[None, :] * (1 - f[:, None]) + bcol[None, :] * f[:, None]
    below = skin_face & (X[:, 1] < jaw_y)
    rl = ref.mean(1)
    # how much each texel reads as hair, from 0 to 1 (not a yes or no: a hard mask leaves flat patches with hard edges)
    dark = np.clip((0.70 * rl - out.mean(1)) / (0.16 * rl), 0, 1)
    off = np.clip((np.linalg.norm(out - ref, axis=1) - 65) / 45, 0, 1)
    score = np.where(below, np.maximum(dark, off), 0.0)
    hairy = score > 0.5
    res = tex.astype(float).copy()
    res[texels["ys"], texels["xs"]] = out
    if hairy.any():
        res = _repaint(res, texels, score, ref)
    return np.clip(np.round(res), 0, 255).astype(np.uint8), {
        "matched": matched, "why": "" if matched else "no skin-coloured body at the collar: colour left as baked",
        "body_rgb": bcol.round(1).tolist(), "head_rgb": hcol.round(1).tolist(),
        "face_rgb": face_skin.round(1).tolist(), "gain": gain.round(3).tolist(),
        "hair_texels_repainted": int(hairy.sum()), "neck_texels": int(below.sum())}


def _repaint(img: np.ndarray, texels: dict, score: np.ndarray, ref: np.ndarray) -> np.ndarray:
    """Hair painted on the neck repainted as skin, feathered, keeping the skin's own shading. The skin round each hair
    patch is carried into it (a fill outward from the clean texels, finest first, so the neck's own light and shade run
    on through the patch instead of stopping at a flat colour), moved toward the skin colour of its height where the
    fill comes from far away; then laid over the sheet through the hair score softened over a few texels, so no edge is
    hard."""
    from scipy.ndimage import gaussian_filter
    H, W = img.shape[:2]
    ys, xs = texels["ys"], texels["xs"]
    on = np.zeros((H, W))
    on[ys, xs] = 1.0
    sc = np.zeros((H, W))
    sc[ys, xs] = score
    clean_w = on * (sc < 0.25)
    filled = np.zeros_like(img)
    got = np.zeros((H, W), bool)
    reach = np.zeros((H, W))
    for sig in (2, 4, 8, 16, 32, 64):
        den = gaussian_filter(clean_w, sig)
        num = np.stack([gaussian_filter(img[..., c] * clean_w, sig) for c in range(3)], -1)
        new = (den > 0.02) & ~got
        filled[new] = num[new] / den[new, None]
        reach[new] = sig
        got |= new
    refimg = np.zeros_like(img)
    refimg[ys, xs] = ref
    far = np.clip((reach - 8) / 40, 0, 1)[..., None]              # filled from far away: lean on the skin of its height
    lum_f = filled.mean(-1, keepdims=True)
    lum_r = refimg.mean(-1, keepdims=True)
    toned = filled * (1 - far) + (refimg * np.clip(lum_f / np.maximum(lum_r, 1), 0.85, 1.15)) * far
    toned = np.where(got[..., None], toned, refimg)
    a = np.clip(gaussian_filter(sc, 3) * 1.4, 0, 1)
    a = np.maximum(a, sc) * on
    out = img * (1 - a[..., None]) + toned * a[..., None]
    return out


# ------------------------------------------------------------------------------------------------ the body's shoulders
# A generated body usually wears its own hair, and long hair hangs from its head over the neck, the shoulders and the
# back. One flat cut at the collar slices that curtain and leaves a box of hair stumps standing round the new head's
# neck; the neck then reads as a long stalk rising out of a flat lid. Below the hair there may be clothes (here: a shirt
# in front) or nothing (here: the hair is the body's whole back). So the body is cut just above its shoulder joints, the
# hair that lies over other surface goes, and a yoke (a sloped collar in the clothes' own colour, shaped like a
# trapezius) runs from inside the head's neck down onto the shoulders, covering every cut edge.

SHOULDER_CUT_ABOVE_JOINT_M = 0.015   # the body is cut this far above its shoulder joints (at 1.70 m)
SHOULDER_REACH_M = 0.30              # ... only this far from the neck's axis (the arms are never touched)
YOKE_ANGLES = 72
YOKE_RINGS = 14
YOKE_OUTSIDE_M = 0.002               # the yoke's edge and its hem lie this far outside the body's surface
YOKE_HEM_OUTSIDE_M = 0.0008         # the hem's own points lie this far outside the body (R0.8 reads a rim over 3 mm off as a cape)
YOKE_HEM_M = (0.010, 0.022)          # build P, P3.2: the hem's two rings, this far under the cut, on the body's own wall
                                     # (the cut is by whole faces: its edge is toothed up to a face's size below it)
YOKE_NECK_PULL = 0.15                # the line leaves the neck along the neck for this share of its length (more, and
                                     # it ran steep by the neck and flat to the cut: a plate, where a trapezius runs straight)
YOKE_WALL_PULL = 0.18                # ... and arrives at the cut along the body's own wall for this share
YOKE_BULGE_MOST_M = 0.004            # ... less where the line would stand further than this outside the straight line
YOKE_WALL_LEAN = (-1.5, 0.2)         # the wall's lean (radius gained per metre risen) held to this: from 56 degrees in
                                     # from upright to 11 degrees out
YOKE_MEET_FRONT_M = 0.018            # the yoke meets the neck this far above the neck's foot in front (at the crumpled
                                     # band the conform leaves 1.5 to 1.9 cm up: at 1.2 its ragged edge showed; higher, the neck had not widened yet) ...
YOKE_MEET_BACK_M = 0.036             # ... and this far at the sides and behind
YOKE_STEEP = 2.5                     # the profile from the neck out: (1 - s) to this power (steep by the neck)


def _face_colours(body: dict) -> np.ndarray:
    """Each body face's colour at its middle (0..1 RGB); grey where it has no texture."""
    from . import render
    P, F, UV = body["P"], body["F"], body["UV"]
    C = np.full((len(F), 3), 0.5)
    if UV is None:
        return C
    uvc = UV[F].mean(1)
    for k, tx in enumerate(body["texs"]):
        s = body["fm"] == k
        if tx is not None and s.any():
            C[s] = render.sample(tx, uvc[s, 0], uvc[s, 1])[:, :3] / 255.0
    return C


def _rgb_to_hsv(C: np.ndarray) -> np.ndarray:
    mx, mn = C.max(1), C.min(1)
    d = mx - mn
    h = np.zeros(len(C))
    nz = d > 1e-9
    r, g, b = C[:, 0], C[:, 1], C[:, 2]
    for cond, val in (((mx == r) & nz, ((g - b) / np.where(nz, d, 1)) % 6),
                      ((mx == g) & nz & (mx != r), (b - r) / np.where(nz, d, 1) + 2),
                      ((mx == b) & nz & (mx != r) & (mx != g), (r - g) / np.where(nz, d, 1) + 4)):
        h[cond] = val[cond]
    return np.stack([h / 6.0, np.where(mx > 1e-9, d / np.maximum(mx, 1e-9), 0), mx], 1)


def _face_adjacency(P: np.ndarray, F: np.ndarray):
    """Faces sharing an edge (positions welded: a .glb splits vertices at UV seams)."""
    q = np.round(P / 1e-5).astype(np.int64)
    _, wid = np.unique(q, axis=0, return_inverse=True)
    Fw = wid.ravel()[F]
    E = np.sort(np.r_[Fw[:, [0, 1]], Fw[:, [1, 2]], Fw[:, [2, 0]]], 1)
    fid = np.tile(np.arange(len(F)), 3)
    key = E[:, 0] * (int(Fw.max()) + 1) + E[:, 1]
    o = np.argsort(key, kind="stable")
    ks, fo = key[o], fid[o]
    same = ks[1:] == ks[:-1]
    a, c = fo[:-1][same], fo[1:][same]
    A = sparse.coo_matrix((np.ones(len(a)), (a, c)), shape=(len(F), len(F))).tocsr()
    return (A + A.T).tocsr()


def _hair_over_surface(P, F, hair, cen, ax, y_cut, depth, bins=72, step=0.02) -> np.ndarray:
    """Hair faces (up to `depth` below the cut) lying over the body's own surface: in their direction from the neck's
    axis and at their height, at least as far out as the non-hair surface there (less a centimetre)."""
    hv = np.zeros(len(P), bool)
    hv[F[hair].ravel()] = True
    band = (P[:, 1] <= y_cut) & (P[:, 1] > y_cut - depth) & ~hv
    out = np.zeros(len(F), bool)
    if band.sum() < 50:
        return out
    def cell(x, y, z):
        a = ((np.arctan2(z - ax[2], x - ax[0]) + np.pi) / (2 * np.pi) * bins).astype(int) % bins
        h = np.clip(((y_cut - y) / step).astype(int), 0, int(depth / step))
        return a * 1000 + h
    cv = cell(P[band, 0], P[band, 1], P[band, 2])
    rv = np.hypot(P[band, 0] - ax[0], P[band, 2] - ax[2])
    rmax = {}
    for c_, r_ in zip(cv, rv):
        if r_ > rmax.get(c_, -1):
            rmax[c_] = r_
    cand = np.nonzero(hair & (cen[:, 1] <= y_cut) & (cen[:, 1] > y_cut - depth))[0]
    cf = cell(cen[cand, 0], cen[cand, 1], cen[cand, 2])
    rf = np.hypot(cen[cand, 0] - ax[0], cen[cand, 2] - ax[2])
    lim = np.array([rmax.get(c_, np.inf) for c_ in cf])
    out[cand[rf >= lim - 0.01]] = True
    return out


def body_hair(body: dict) -> dict:
    """The body's own hair, by face: grown over the mesh from the top of its head through faces of the scalp's colour
    (and the light, unsaturated ends of dyed hair), so a patch of the same colour elsewhere (a badge on the chest) is
    never taken. {"face": bool per face, "rgb": the hair's colour, "why": ...}"""
    P, F = body["P"], body["F"]
    out = {"face": np.zeros(len(F), bool)}
    head_n = find_joint(body["names"], "Head")
    if not head_n:
        return {**out, "why": "no Head joint"}
    hj = body["joints"][head_n]
    cen = P[F].mean(1)
    C = _face_colours(body)
    hsv = _rgb_to_hsv(C)
    scalp = (cen[:, 1] > hj[1] + 0.10) & (np.hypot(cen[:, 0] - hj[0], cen[:, 2] - hj[2]) < 0.15)
    if scalp.sum() < 30:
        return {**out, "why": "nothing above the head joint"}
    sc = np.median(C[scalp], 0)
    ss = _rgb_to_hsv(sc[None])[0]
    if ss[1] > 0.3:                                            # coloured hair: by hue
        dh = np.abs(((hsv[:, 0] - ss[0]) + 0.5) % 1.0 - 0.5)
        like = (dh < 0.09) & (hsv[:, 1] > 0.45 * ss[1]) & (hsv[:, 2] > 0.3 * ss[2])
    else:                                                      # black, grey, white: by colour distance
        like = np.linalg.norm(C - sc, axis=1) < 0.16
    skinny = (hsv[:, 0] < 0.11) & (hsv[:, 1] > 0.15) & (hsv[:, 2] > 0.3)
    if (like[scalp] & ~skinny[scalp]).mean() < 0.5:            # the top of the head is mostly not of one colour: bald
        return {**out, "why": "the top of the head is not hair-coloured (bald, or a hat)"}
    ends = (hsv[:, 1] < 0.35) & (hsv[:, 2] > 0.3) & ~skinny
    can = (like | ends) & ~skinny
    A = _face_adjacency(P, F)
    mask = scalp & like
    for _ in range(1000):
        new = ((A @ mask.astype(np.float64)) > 0) & can & ~mask
        if not new.any():
            break
        mask |= new
    return {"face": mask, "rgb": (sc * 255).round(1).tolist(), "faces": int(mask.sum()), "why": "grown from the scalp"}


def shoulder_cap(body: dict, hair: np.ndarray, Q: np.ndarray, t: dict, cut_y_head: float) -> dict:
    """Which body faces go, and the yoke that closes the shoulders round the head's neck.

    Faces that go: everything within SHOULDER_REACH_M of the neck's axis with a corner above the shoulder cut (the body's
    own neck and head, and the hair hanging round them), and hair lying over the front of the body (the clothes under it
    are the body's own; behind, the hair may be the only surface, and stays).
    The yoke: for each of YOKE_ANGLES directions round the neck, from a ring just inside the head's neck 2 cm above its
    foot, out and down to the body's outer surface at the cut, then a hem down the body's own wall over the cut's
    toothed edge. Build P, P3.2: the line is the shoulders' own surface carried on (the body under the yoke made again
    from the shoulders round it): it leaves the cut in the direction the body's wall arrives there and leaves the neck
    along the neck, one smooth line between (a cubic), so nothing stands as a shelf over the cut and no edge shows
    where the yoke meets the body. It had run flat out to the cut and turned down and in: a lid with a rim. It takes one colour of the body's own clothes (a single point of the
    body's texture: the same material, so the same light) and the weights of the body's nearest skin or cloth."""
    P, F = body["P"], body["F"]
    h = float(np.ptp(P[:, 1]))
    k = h / 1.70
    neck_n = find_joint(body["names"], "Neck")
    sh = [find_joint(body["names"], n) for n in ("LeftShoulder", "RightShoulder")]
    arms = [find_joint(body["names"], n) for n in ("LeftArm", "RightArm")]
    ax = body["joints"][neck_n]
    if all(sh):
        y_cut = float(np.mean([body["joints"][s][1] for s in sh])) + SHOULDER_CUT_ABOVE_JOINT_M * k
    else:
        y_cut = float(ax[1])
    y_cut = min(y_cut, cut_y_head - 0.01)
    reach = SHOULDER_REACH_M * k
    cen = P[F].mean(1)
    rv = np.hypot(P[:, 0] - ax[0], P[:, 2] - ax[2])
    above = ((P[F][:, :, 1] > y_cut) & (rv[F] < reach)).any(1)
    front_hair = hair & (cen[:, 2] > ax[2]) & (cen[:, 1] <= y_cut + 0.001)
    # and anywhere round the body (its sides too), hair lying over the body's own clothes or skin: a hair face whose
    # distance from the neck's axis is at least the non-hair surface's in its direction at its height
    # (never behind: there the hair may be the body's only surface, and taking it off opens the back)
    over = _hair_over_surface(P, F, hair, cen, ax, y_cut, 0.35 * k) & (cen[:, 2] > ax[2] - 0.03 * k)
    drop = above | front_hair | over
    keepv = np.zeros(len(P), bool)
    keepv[F[~drop].ravel()] = True
    hairv = np.zeros(len(P), bool)
    hairv[F[hair].ravel()] = True
    # the head's neck: its middle and its radius round it, by direction, 2 cm above its foot
    skin_ids = np.nonzero(t["skin"])[0]
    neck_ids = np.intersect1d(skin_ids, t["parts"]["head_neck"])
    y_in = cut_y_head + 0.02
    band = neck_ids[np.abs(Q[neck_ids, 1] - y_in) < 0.006]
    if len(band) < 12:
        band = skin_ids[np.abs(Q[skin_ids, 1] - y_in) < 0.008]
    if len(band) < 12:
        return {"made": False, "why": "the head's neck was not found 2 cm above its foot", "drop": above}
    c = np.array([0.5 * (np.percentile(Q[band, 0], 2) + np.percentile(Q[band, 0], 98)),     # by its extent: the
                  0.5 * (np.percentile(Q[band, 2], 2) + np.percentile(Q[band, 2], 98))])    # vertices are uneven
    th = np.linspace(-np.pi, np.pi, YOKE_ANGLES, endpoint=False)
    d2 = np.stack([np.cos(th), np.sin(th)], 1)                      # (x, z) directions

    def polar_radius(X, Z, want="max", width=np.pi / YOKE_ANGLES * 2.5):
        a = np.arctan2(Z - c[1], X - c[0])
        r = np.hypot(X - c[0], Z - c[1])
        out = np.full(len(th), np.nan)
        for i, t0 in enumerate(th):
            s = np.abs((a - t0 + np.pi) % (2 * np.pi) - np.pi) < width
            if s.sum():
                out[i] = np.percentile(r[s], 90) if want == "max" else np.median(r[s])
        ok = ~np.isnan(out)
        if ok.sum() < 3:
            return None
        out = np.interp(th, th[ok], out[ok], period=2 * np.pi)
        kern = np.array([1, 2, 3, 2, 1], float) / 9.0           # a ring's radius smoothed round it (a few points a bin)
        for _ in range(2):
            out = sum(np.roll(out, s_ - 2) * kern[s_] for s_ in range(5))
        return out

    # P3: the yoke meets the neck higher at the sides and behind than in front (a trapezius rises to the neck's sides
    # and back; in front the neck runs down to the collarbones), and leaves it steeply
    front = np.clip(d2[:, 1], 0, 1)                                 # 1 straight ahead (+Z), 0 at the sides and behind
    y_in = cut_y_head + YOKE_MEET_FRONT_M + (YOKE_MEET_BACK_M - YOKE_MEET_FRONT_M) * (1 - front)
    a_s = np.arctan2(Q[skin_ids, 2] - c[1], Q[skin_ids, 0] - c[0])
    r_s = np.hypot(Q[skin_ids, 0] - c[0], Q[skin_ids, 2] - c[1])
    win = np.pi / YOKE_ANGLES * 2.5

    def neck_radius(i, y, half=0.005):
        sel = (np.abs((a_s - th[i] + np.pi) % (2 * np.pi) - np.pi) < win) & (np.abs(Q[skin_ids, 1] - y) < half)
        return float(np.percentile(r_s[sel], 90)) if sel.sum() >= 2 else np.nan

    r_in = np.array([neck_radius(i, y_in[i]) for i in range(len(th))])
    ok = ~np.isnan(r_in)
    if ok.sum() < 8:
        return {"made": False, "why": "the head's neck ring has too few directions", "drop": above}
    r_in = np.interp(th, th[ok], r_in[ok], period=2 * np.pi)
    kern = np.array([1, 2, 3, 2, 1], float) / 9.0
    for _ in range(2):
        r_in = sum(np.roll(r_in, s_ - 2) * kern[s_] for s_ in range(5))
    r_in = np.maximum(r_in - 0.003, 0.01)
    # the body's outer surface just under the cut, within reach (what is kept)
    lim = reach * 0.66
    if all(arms):
        lim = min(lim, 1.2 * float(np.mean([np.hypot(body["joints"][a][0] - c[0], body["joints"][a][2] - c[1])
                                            for a in arms])) + 0.03 * k)
    sv = keepv & (P[:, 1] > y_cut - 0.04 * k) & (P[:, 1] <= y_cut) & (np.hypot(P[:, 0] - c[0], P[:, 2] - c[1]) < lim)
    r_out = polar_radius(P[sv, 0], P[sv, 2]) if sv.sum() > 30 else None
    if r_out is None:
        return {"made": False, "why": "no body surface under the shoulder cut", "drop": above}
    # the clothes' own surface wherever there is one (the hair's is wider, and an edge set by it stood out from the
    # shoulders as a brim); the hair's only where it is the only surface (behind)
    svn = sv & ~hairv
    if svn.sum() > 30:
        a_n = np.arctan2(P[svn, 2] - c[1], P[svn, 0] - c[0])
        r_n = np.hypot(P[svn, 0] - c[0], P[svn, 2] - c[1])
        for i, t0 in enumerate(th):
            sel = np.abs((a_n - t0 + np.pi) % (2 * np.pi) - np.pi) < np.pi / YOKE_ANGLES * 2.5
            if sel.sum() >= 4:
                r_out[i] = np.percentile(r_n[sel], 90)
        kern = np.array([1, 2, 3, 2, 1], float) / 9.0
        r_out = sum(np.roll(r_out, s_ - 2) * kern[s_] for s_ in range(5))
    r_out = np.clip(r_out, r_in + 0.02, lim) + YOKE_OUTSIDE_M
    # the body's own top surface under the yoke: its clothes (or skin), the hair only where it is the only surface.
    # The yoke rests on it: its edge pinned to the cut's height stood 2.7 cm over the shoulders at the arm joints (a lid,
    # and the figure's shoulders measured high)
    kv_all = np.nonzero(keepv & (P[:, 1] <= y_cut) & (P[:, 1] > y_cut - 0.15 * k))[0]
    kv_nh = kv_all[~hairv[kv_all]]
    t_all = cKDTree(P[kv_all][:, [0, 2]]) if len(kv_all) else None
    t_nh = cKDTree(P[kv_nh][:, [0, 2]]) if len(kv_nh) else None

    def body_top(q, rad):
        # the clothes' top where they are the surface; the hair's where nothing else is near the top (behind, the only
        # non-hair surface under the hair is deep inside the torso, and resting on it dropped the yoke to the chest)
        tops = []
        for tree_, ids_ in ((t_nh, kv_nh), (t_all, kv_all)):
            nb = tree_.query_ball_point(q, rad) if tree_ is not None else []
            tops.append(min(y_cut, float(P[ids_[nb], 1].max())) if nb else None)
        t_nh_, t_all_ = tops
        if t_nh_ is not None and (t_all_ is None or t_nh_ > t_all_ - 0.04 * k):
            return t_nh_
        return t_all_

    y_out = np.full(len(th), y_cut)
    for i in range(len(th)):
        b_ = body_top(c + d2[i] * (r_out[i] - YOKE_OUTSIDE_M), 0.02 * k)
        if b_ is not None:
            y_out[i] = b_
    # build P, P3.2: the body's own wall under the cut, by direction: its lean (the radius gained for each metre risen,
    # measured between a band just under the cut and one 2 to 4 cm under it), so the yoke can carry the wall on
    nh = np.nonzero(keepv & ~hairv & (P[:, 1] <= y_cut) & (P[:, 1] > y_cut - 0.05 * k)
                    & (np.hypot(P[:, 0] - c[0], P[:, 2] - c[1]) < lim + 0.03))[0]
    lean = np.full(len(th), np.nan)
    if len(nh) > 30:
        a_w = np.arctan2(P[nh, 2] - c[1], P[nh, 0] - c[0])
        r_w = np.hypot(P[nh, 0] - c[0], P[nh, 2] - c[1])
        y_w = P[nh, 1]
        for i, t0 in enumerate(th):
            sel = np.abs((a_w - t0 + np.pi) % (2 * np.pi) - np.pi) < win
            up_ = sel & (y_w > y_cut - 0.012 * k)
            dn_ = sel & (y_w <= y_cut - 0.02 * k) & (y_w > y_cut - 0.04 * k)
            if up_.sum() >= 3 and dn_.sum() >= 3:
                ra, rb = np.percentile(r_w[up_], 90), np.percentile(r_w[dn_], 90)
                lean[i] = (ra - rb) / max(float(np.median(y_w[up_]) - np.median(y_w[dn_])), 0.005)
    okl = ~np.isnan(lean)
    lean = np.interp(th, th[okl], lean[okl], period=2 * np.pi) if okl.sum() >= 3 else np.full(len(th), -0.5)
    for _ in range(2):
        lean = sum(np.roll(lean, s_ - 2) * kern[s_] for s_ in range(5))
    lean = np.clip(lean, *YOKE_WALL_LEAN)
    # the line in each direction, in the plane of (distance from the neck's middle, height): a cubic from the neck's
    # ring to the cut's edge. It leaves the neck down the neck (a little outward) and arrives at the cut down the wall
    N0 = np.stack([r_in, y_in], 1)
    R0 = np.stack([r_out, y_out], 1)
    chord = R0 - N0
    Lc = np.maximum(np.linalg.norm(chord, axis=1), 1e-6)
    u_n = np.array([0.25, -1.0]) / np.hypot(0.25, 1.0)                     # down the neck, a little outward
    u_w = np.stack([lean, np.ones(len(th))], 1)
    u_w /= np.linalg.norm(u_w, axis=1, keepdims=True)                      # up the wall
    nrm_c = np.stack([-chord[:, 1], chord[:, 0]], 1) / Lc[:, None]         # outside the straight line: out and up
    ts = np.linspace(0.0, 1.0, YOKE_RINGS + 1)
    pull_w = np.full(len(th), YOKE_WALL_PULL)

    def lines(pw):
        B1 = N0 + YOKE_NECK_PULL * Lc[:, None] * u_n[None, :]
        B2 = R0 + (pw * Lc)[:, None] * u_w
        tt = ts[None, :, None]
        return ((1 - tt) ** 3 * N0[:, None, :] + 3 * (1 - tt) ** 2 * tt * B1[:, None, :]
                + 3 * (1 - tt) * tt ** 2 * B2[:, None, :] + tt ** 3 * R0[:, None, :])        # (angles, rings, 2)
    for _ in range(8):
        C = lines(pull_w)
        off = ((C - N0[:, None, :]) * nrm_c[:, None, :]).sum(-1).max(1)   # how far the line stands outside the chord
        too_far = off > YOKE_BULGE_MOST_M
        if not too_far.any():
            break
        pull_w[too_far] *= 0.7
    C = lines(pull_w)
    bulge_made = ((C - N0[:, None, :]) * nrm_c[:, None, :]).sum(-1).max(1)
    rows = []
    for j in range(YOKE_RINGS + 1):
        r = C[:, j, 0].copy()
        y = C[:, j, 1].copy()
        for i in range(len(th)):
            if 0 < j < YOKE_RINGS:
                # never into the neck's own widening (kept: the template's neck flares toward the shoulders under the
                # collar), never under a piece of the body still standing inside the cut
                nr = neck_radius(i, y[i])
                if not np.isnan(nr):
                    r[i] = max(r[i], nr + 0.0015)
                if j < YOKE_RINGS - 1:
                    b_ = body_top(c + d2[i] * r[i], 0.015 * k)
                    if b_ is not None and b_ > y_out[i] + 0.002:
                        y[i] = max(y[i], b_ + 0.003)
        rows.append(np.stack([c[0] + d2[:, 0] * r, y, c[1] + d2[:, 1] * r], 1))
    # the head's neck under the yoke stays as it is, but where it would still stand through the yoke's surface at its
    # height it is drawn in to just inside it (hidden there either way)
    Qn = Q.copy()
    R_rows = np.stack([np.hypot(rw[:, 0] - c[0], rw[:, 2] - c[1]) for rw in rows], 1)   # (angles, rings)
    Y_rows = np.stack([rw[:, 1] for rw in rows], 1)
    low = skin_ids[Q[skin_ids, 1] < y_in.max()]
    if len(low):
        a_l = np.arctan2(Q[low, 2] - c[1], Q[low, 0] - c[0])
        r_l = np.hypot(Q[low, 0] - c[0], Q[low, 2] - c[1])
        ia = np.round((a_l + np.pi) / (2 * np.pi) * YOKE_ANGLES).astype(int) % YOKE_ANGLES
        for k_, (ai, yv) in enumerate(zip(ia, Q[low, 1])):
            if yv >= y_in[ai]:
                continue
            below = np.nonzero(Y_rows[ai] <= yv)[0]          # the yoke's radius at that height, between the ring
            if len(below) and below[0] > 0:                  # above it and the first at or below it (from the neck out)
                j1 = below[0]
                y0, y1_ = Y_rows[ai, j1 - 1], Y_rows[ai, j1]
                f0 = (y0 - yv) / max(y0 - y1_, 1e-9)
                rr = R_rows[ai, j1 - 1] + (R_rows[ai, j1] - R_rows[ai, j1 - 1]) * f0
            else:
                rr = R_rows[ai, below[0]] if len(below) else R_rows[ai, -1]
            if r_l[k_] > rr - 0.003:                         # 3 mm inside: the faces between rings cross less
                f_ = (rr - 0.003) / max(r_l[k_], 1e-9)
                Qn[low[k_], 0] = c[0] + (Q[low[k_], 0] - c[0]) * f_
                Qn[low[k_], 2] = c[1] + (Q[low[k_], 2] - c[1]) * f_
    # the hem: two rings down the body's own wall under the cut, each point laid just outside the body's surface where
    # it is (the nearest point of the kept body, the hair left out where anything else is near), so the cut's toothed
    # edge is covered and the hem's own edge lies on the body (an apron hung straight down stood off it as a ledge;
    # tucked into the body, its edge stood 10 mm inside the surface and R0.8 read it as a cape)
    kf = np.nonzero(~drop & (cen[:, 1] <= y_cut + 0.002) & (cen[:, 1] > y_cut - 0.08 * k)
                    & (np.hypot(cen[:, 0] - c[0], cen[:, 2] - c[1]) < lim + 0.05))[0]
    hem_on = 0
    if len(kf):
        rng = np.random.default_rng(5)
        wts = rng.dirichlet(np.ones(3), size=(len(kf), 6))
        S_all = np.einsum("fkc,fcd->fkd", wts, P[F[kf]]).reshape(-1, 3)
        S_hair = np.repeat(hair[kf], 6)
        trees = [(cKDTree(S_all[~S_hair]), S_all[~S_hair])] if (~S_hair).sum() > 10 else []
        trees.append((cKDTree(S_all), S_all))
    else:
        trees = []
    prev = rows[-1]
    for depth in YOKE_HEM_M:
        ring = prev.copy()
        yh = y_out - depth * k
        rh = r_out - lean * depth * k                                    # the wall carried down by its own lean
        ring[:, 0], ring[:, 1], ring[:, 2] = c[0] + d2[:, 0] * rh, yh, c[1] + d2[:, 1] * rh
        # the ring kept under the one over it, then each point laid on the body where the body is (last: a ring
        # smoothed after it was laid stood up to 13 mm off the surface again)
        ring[:, 1] = np.minimum(ring[:, 1], prev[:, 1] - 0.004 * k)
        for i in range(len(th)):
            for tree_, pts_ in trees:
                dd, jj = tree_.query(ring[i])
                if dd < 0.04 * k:
                    # in its own direction (two points laid on one point of the body would close up into a hole), and
                    # looked up again from where it lands, three times, so it ends on the body in that direction
                    for _ in range(3):
                        sp = pts_[jj]
                        rr = float(np.hypot(sp[0] - c[0], sp[2] - c[1])) + YOKE_HEM_OUTSIDE_M
                        ring[i] = [c[0] + d2[i, 0] * rr, min(sp[1], prev[i, 1] - 0.002 * k), c[1] + d2[i, 1] * rr]
                        dd, jj = tree_.query(ring[i])
                    hem_on += 1
                    break
        rows.append(ring)
        prev = ring
    V = np.concatenate(rows)
    n = len(th)
    Fy = []
    for j in range(len(rows) - 1):
        for i in range(n):
            a_, b_ = j * n + i, j * n + (i + 1) % n
            c_, d_ = (j + 1) * n + i, (j + 1) * n + (i + 1) % n
            Fy += [[a_, c_, b_], [b_, c_, d_]]                  # wound outward (up and out)
    Fy = np.array(Fy, np.int64)
    if np.mean(np.cross(V[Fy[:, 1]] - V[Fy[:, 0]], V[Fy[:, 2]] - V[Fy[:, 0]])[:, 1]) < 0:
        Fy = Fy[:, [0, 2, 1]]
    # one colour of the body's clothes: a cloth face (not hair, not skin) on the shoulders, its median brightness
    C = _face_colours(body)
    hsv = _rgb_to_hsv(C)
    skinny = (hsv[:, 0] < 0.11) & (hsv[:, 1] > 0.15) & (hsv[:, 2] > 0.3)
    cloth = ~drop & ~hair & ~skinny & (cen[:, 1] < y_cut) & (cen[:, 1] > y_cut - 0.15 * k) & \
        (np.hypot(cen[:, 0] - c[0], cen[:, 2] - c[1]) < lim)
    if cloth.sum() < 10:
        cloth = ~drop & ~skinny & (cen[:, 1] < y_cut) & (cen[:, 1] > y_cut - 0.2 * k)
    ci = np.nonzero(cloth)[0]
    lum = C[ci].mean(1)
    pick = int(ci[np.argsort(lum)[len(lum) // 2]])
    uv = body["UV"][F[pick]].mean(0).tolist() if body["UV"] is not None else [0.5, 0.5]
    # weights: each yoke vertex takes the nearest kept body vertex's (hair left out: it follows the old head)
    wsrc = np.nonzero(~hairv & (P[:, 1] > y_cut - 0.25 * k))[0]
    if len(wsrc) < 10:
        wsrc = np.arange(len(P))
    _, j = cKDTree(P[wsrc]).query(V)
    bj = wsrc[j]
    allowed = np.array([any(a in nm.lower() for a in ALLOWED) for nm in body["names"]])
    bones = sorted({body["names"][x] for x in np.unique(body["J"][bj][body["W"][bj] > 0]) if allowed[x]} | {neck_n})
    bi = {b: i for i, b in enumerate(bones)}
    Wy = np.zeros((len(V), len(bones)))
    for r_, (jj, ww) in enumerate(zip(body["J"][bj], body["W"][bj])):
        for a_, w_ in zip(jj, ww):
            nm = body["names"][a_]
            if w_ > 0 and nm in bi:
                Wy[r_, bi[nm]] += w_
    Wy[:n] = 0                                                   # the inner ring moves with the head's neck foot
    Wy[:n, bi[neck_n]] = 1.0
    Wy /= np.maximum(Wy.sum(1, keepdims=True), 1e-9)
    Wy[Wy.sum(1) == 0, bi[neck_n]] = 1.0
    return {"made": True, "drop": drop, "P_head": Qn, "y_cut": y_cut, "y_in": float(y_in.min()),
            "y_in_back": float(y_in.max()), "centre_xz": c.tolist(),
            "V": V, "F": Fy, "uv": uv, "uv_face": pick, "uv_face_centroid": cen[pick].tolist(),
            "rgb": (C[pick] * 255).round(1).tolist(), "bones": bones, "W": Wy,
            "faces_dropped": int(drop.sum()), "front_hair_dropped": int((front_hair & ~above).sum()),
            "hair_over_clothes_dropped": int((over & ~above & ~front_hair).sum()),
            "neck_radius_m": [round(float(r_in.min()), 4), round(float(r_in.max()), 4)],
            "outer_radius_m": [round(float(r_out.min()), 4), round(float(r_out.max()), 4)],
            "shoulder_drop_m": round(float(np.median(y_in - y_out)), 4),
            "profile": {"line": "a cubic from the neck's ring to the cut, leaving the cut along the body's own wall",
                        "wall_lean": [round(float(lean.min()), 2), round(float(lean.max()), 2)],
                        "outside_the_straight_line_mm": round(float(bulge_made.max() * 1000), 1),
                        "wall_pull_least": round(float(pull_w.min()), 3)},
            "hem": {"rings_under_the_cut_m": list(YOKE_HEM_M), "points_on_the_body": int(hem_on),
                    "points": int(2 * len(th))}}
