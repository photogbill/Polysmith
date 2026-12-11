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
NECK_CHIN_ABOVE_NECK_JOINT_M = 0.10   # the chin at most this far above the neck joint (scaled by the body's height)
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
         overlap_m: float = 0.015, head_tex=None, P_clean: np.ndarray | None = None) -> dict:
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
    cx = ring[0]["cx"] if ring else float(body["joints"][neck_n][0])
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
    if s * float(chin[1]) + ty > chin_most:
        ty = chin_most - s * float(chin[1])
        how_y += f", lowered to a natural neck ({NECK_CHIN_ABOVE_NECK_JOINT_M * 100:.0f} cm chin over the neck joint at 1.70 m)"
    # front-to-back: the head's neck front onto the body's at the collar (the head's front at the collar height)
    tz = b_front - s * h_front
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
    if len(rings) >= 5:
        wy = np.array([r_["y"] for r_ in rings])
        ww = np.array([r_["width"] for r_ in rings])
        waist_y = float(wy[int(np.argmin(ww))])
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
        Q, conformed = _conform_neck(Q, t, sel, R_, zc, y_top)
    drop_below = cut_y
    shapes = {k: v_ * s for k, v_ in (state.get("shapes") or {}).items()}
    eye_c = {sd: (np.asarray(state["eye_centres"][sd]) * s + T).tolist() for sd in ("L", "R")} if state.get("eye_centres") \
        else {sd: Q[t["parts"]["eyeball_" + sd]].mean(0).tolist() for sd in ("L", "R")}
    return {"collar_y": zc, "collar_share": round((zc - yN) / max(yH - yN, 1e-9), 3), "collar_from_skeleton_y": zc_skeleton,
            "head_neck_bottom_y": neck_bottom, "neck_joint": neck_n, "head_joint": head_n,
            "body_height_m": h, "scale": s, "translation": T.tolist(), "placed_by": how_y, "chin_found": chin_y is not None,
            "cut_y": drop_below, "P": Q, "shapes": shapes, "eye_centres": eye_c, "body_neck_width_m": neck_w,
            "ipd_m": ipd_m, "ipd_before_m": ipd_now, "neck_stretch": round(float(stretch), 3), "neck_waist_y": waist_y,
            "neck_vertices_conformed": conformed}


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


def _conform_neck(Q: np.ndarray, t: dict, sel: np.ndarray, R_: np.ndarray, zc: float, y_top: float):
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
        R_[:, 1] = np.maximum(R_[:, 1], w_head)
    D = np.zeros_like(Q)
    D[band] = _ellipse_target(Q, band, R_) - Q[band]
    free = np.setdiff1d(sel, band)
    D = fill(D, free)
    Q = Q + D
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
               jaw_y: float) -> tuple[np.ndarray, dict]:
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
    vm = np.full(len(Pb), -1)
    vm[body["F"].ravel()] = np.repeat(body["fm"], 3)
    cols = []
    for k, tx in enumerate(body["texs"]):
        s = band & (vm == k)
        if tx is not None and s.any():
            cols.append(render.sample(tx, body["UV"][s, 0], body["UV"][s, 1])[:, :3])
    if not cols:
        return tex, {"matched": False, "why": "no body colour at the collar"}
    allc = np.concatenate(cols)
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
    skinlike = np.linalg.norm(allc - hcol, axis=1) < 110
    if skinlike.sum() < 20:
        return tex, {"matched": False, "why": "no skin-coloured body at the collar (hair or cloth there): left as baked"}
    bcol = np.median(allc[skinlike], 0)
    gain = np.clip(bcol / np.maximum(hcol, 1), 0.5, 2.0)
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
        "matched": True, "body_rgb": bcol.round(1).tolist(), "head_rgb": hcol.round(1).tolist(),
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
