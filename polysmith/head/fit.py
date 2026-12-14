"""head.fit (stages H3 and H4): the template wrapped to the likeness target.

Written here from published ideas (no code taken): a similarity fit on landmarks (Umeyama 1991), the template's own
identity shapes fitted to the landmarks by regularised least squares (a morphable-model fit, as in Blanz and Vetter 1999),
then non-rigid fitting of the skin with a smoothness term, coarse to fine (optimal-step non-rigid ICP, Amberg, Romdhani
and Vetter 2007; here with a Laplacian smoothness term as in Sorkine et al. 2004). Ledger key: polysmith_head_fit.

    1  align       rigid fit and one scale from the stable landmarks (eye corners, nose, jaw line)
    2  identity    the template's 100 identity shapes fitted to all landmarks (keeps the skull and the proportions human)
    3  wrap        the skin (face, back of head, neck) pulled onto the target: closest points, compatible normals, a
                   shrinking distance limit and a smoothness weight that falls stage by stage; the landmarks held
    4  carry       every other part follows: sockets, lashes and overlays by the skin round them; eyeballs and teeth as
                   rigid pieces (their shape is kept, only placed)

Masks (the template keeps its own shape there, moved only by its neighbours): the lid rims, the inner lips and the mouth
socket, the ears, and wherever the target shows hair (from the target's colour, against the skin colour sampled at the
cheek, nose and forehead landmarks).

    5  under the hair (build 2d, under_hair.py) the hair's outer surface measured along each scalp vertex's normal (D1);
                   where the template's skull stands closer than 3 mm under it or outside it, the skull is drawn in
                   smoothly, never inside the template's own skull shrunk by 12% (D2)
"""
from __future__ import annotations

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree

from . import landmarks as lmk
from . import template as tm

SCHEDULE = [(120.0, 3, 2.5), (50.0, 3, 1.6), (20.0, 3, 1.0), (9.0, 3, 0.6), (5.0, 3, 0.45)]   # (smoothness, iterations, reach)
LANDMARK_WEIGHT = 1.0
PORTRAIT_LANDMARK_GAIN = 4.0   # build R: on the portrait route the landmarks weigh this much more against the surface
EYE_ZONE_IO = 0.30       # build R: round each eye, a template with no identity shapes keeps its own shape
CONTOUR_WEIGHT = 0.5      # lid and inner-lip points: they place the eye and mouth openings, the template keeps their shape
SKIN_SAMPLE_POINTS = [10, 151, 9, 4, 5, 205, 425, 50, 280, 117, 346, 101, 330, 18, 200]


# ------------------------------------------------------------------------------------------------ small pieces
def similarity(A: np.ndarray, B: np.ndarray, w: np.ndarray | None = None):
    """s, R, t minimising sum w |s R A + t - B|^2 (Umeyama)."""
    w = np.ones(len(A)) if w is None else np.asarray(w, float)
    w = w / w.sum()
    ma, mb = w @ A, w @ B
    a, b = A - ma, B - mb
    C = (b * w[:, None]).T @ a
    U, S, Vt = np.linalg.svd(C)
    D = np.eye(3)
    D[2, 2] = np.sign(np.linalg.det(U @ Vt))
    R = U @ D @ Vt
    va = float((w * (a ** 2).sum(1)).sum())
    s = float(np.trace(np.diag(S) @ D) / max(va, 1e-18))
    t = mb - s * R @ ma
    return s, R, t


def apply(s, R, t, P):
    return s * P @ R.T + t


def edges_of(F: np.ndarray) -> np.ndarray:
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    E = np.sort(E, 1)
    return np.unique(E, axis=0)


def laplacian(n: int, E: np.ndarray) -> sparse.csr_matrix:
    """The graph Laplacian D - A over n vertices and edges E (both ends inside 0..n-1)."""
    i, j = E[:, 0], E[:, 1]
    A = sparse.coo_matrix((np.ones(len(E) * 2), (np.r_[i, j], np.r_[j, i])), shape=(n, n)).tocsr()
    A.data[:] = 1.0
    d = np.asarray(A.sum(1)).ravel()
    return (sparse.diags(d) - A).tocsr()


def vertex_normals(P, F):
    return tm.vertex_normals(P, F)


# ------------------------------------------------------------------------------------------------ the target
def target_surface(P: np.ndarray, F: np.ndarray, colour_of_vertex: np.ndarray | None):
    """Dense points on the target (vertices and face middles) with normals and colours, and a tree over them."""
    Nf = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    Nf /= np.maximum(np.linalg.norm(Nf, axis=1, keepdims=True), 1e-12)
    Nv = tm.vertex_normals(P, F)
    pts = np.r_[P, P[F].mean(1)]
    nrm = np.r_[Nv, Nf]
    col = None
    if colour_of_vertex is not None:
        col = np.r_[colour_of_vertex, colour_of_vertex[F].mean(1)]
    return {"pts": pts, "nrm": nrm, "col": col, "tree": cKDTree(pts)}


def skin_model(colours: np.ndarray):
    """Mean and inverse covariance of skin colours (RGB 0..255), for a distance that says 'not skin'."""
    c = np.asarray(colours, float)
    mu = c.mean(0)
    cov = np.cov(c.T) + np.eye(3) * 80.0
    return mu, np.linalg.inv(cov)


def not_skin(col: np.ndarray, model, limit: float = 5.0) -> np.ndarray:
    mu, icov = model
    d = col - mu
    m = np.sqrt(np.einsum("ij,jk,ik->i", d, icov, d))
    dark = col.mean(1) < 0.4 * mu.mean()
    return (m > limit) | dark


# ------------------------------------------------------------------------------------------------ masks on the template
NOSE_CORE_IO = 0.22     # the nose's base within this share of the eye distance of its landmarks moves as one piece
NOSE_BLEND_IO = 0.16    # ... and goes over to the wrap's own result over this much further out


def template_masks(t: dict, tpl_pts: np.ndarray, tpl_vid: np.ndarray) -> dict:
    """Template vertices whose shape the fit keeps: lid rims, inner lips, ears. Sizes scale with the template's eyes."""
    P = t["P"]
    io = lmk.interocular(tpl_pts)
    out = {}
    def dist_to(ids):
        ok = [i for i in ids if tpl_vid[i] >= 0]
        if not ok:
            return np.full(len(P), np.inf)
        return cKDTree(P[[tpl_vid[i] for i in ok]]).query(P)[0]

    def near(ids, r):
        return dist_to(ids) < r
    out["lids"] = near(lmk.EYE_L_RING + lmk.EYE_R_RING, 0.08 * io)
    out["inner_lips"] = near(lmk.LIPS_INNER, 0.07 * io)
    # the nostrils' insides: near the nose's base and facing down or back (closest points would turn them inside out)
    Nv = t["N"] if "N" in t else None
    nose_ids = [79, 309, 64, 294, 98, 327, 2, 59, 289, 60, 290, 20, 250]
    nose = near(nose_ids, 0.12 * io)
    # the nose's base as a whole (wings, the creases beside them, the nostrils' rims) is pulled to the target only
    # softly: nothing within NOSE_CORE_IO of the eye distance of its landmarks, fully NOSE_BLEND_IO further out. Pulled hard, the wings' outsides
    # went onto the target's (narrower, generated) nose while the nostrils' floors kept the template's shape, and each
    # wing folded through its floor: a flap with a hard rim and a cast shadow, its inside showing. The landmarks still
    # place the base (its width, the wings' corners); the template's own form carries it between them.
    nd = dist_to(nose_ids)
    out["nose_soft"] = np.clip((nd - NOSE_CORE_IO * io) / (NOSE_BLEND_IO * io), 0.0, 1.0)
    if Nv is not None:
        out["nostrils"] = nose & ((Nv[:, 1] < -0.25) | (Nv[:, 2] < 0.15))
    else:
        out["nostrils"] = nose
    # ears: beyond the outer eye corners by more than half the eye distance, and behind them
    eL, eR = tpl_pts[lmk.NAMED["eye_L_outer"]], tpl_pts[lmk.NAMED["eye_R_outer"]]
    cx = (eL[0] + eR[0]) / 2
    half = abs(eL[0] - eR[0]) / 2
    ey = (eL[1] + eR[1]) / 2
    ez = (eL[2] + eR[2]) / 2
    out["ears"] = (np.abs(P[:, 0] - cx) > half + 0.45 * io) & (P[:, 2] < ez - 0.35 * io) & \
                  (P[:, 1] < ey + 0.45 * io) & (P[:, 1] > ey - 1.1 * io)
    return out


# ------------------------------------------------------------------------------------------------ the fit
def fit(t: dict, tpl: dict, tgt_pts: np.ndarray, tgt_w: np.ndarray, TP: np.ndarray, TF: np.ndarray,
        tcol: np.ndarray | None, say=None, schedule=None, use_identity: bool = True, hair_faces: np.ndarray | None = None,
        skull: str = "hair", portrait_pts: np.ndarray | None = None, portrait_views: list | None = None,
        cranium: str = "settle") -> dict:
    """The template fitted to the target. tpl: {"points", "weight", "vertex"} (template landmarks); tgt_pts, tgt_w: the
    target's landmarks; TP, TF: the target mesh; tcol: the target's colour per vertex (for the hair mask) or None.
    hair_faces: a mask over TF of the target's hair (the hair lane's split, read only), else the hair by colour.
    skull: "hair" (build 2d: the skull drawn in under the hair) or "template" (the template's skull kept, as before).
    Returns {"P": all template vertices fitted, "stages": numbers per stage, "masks": ..., "rigid": ..., "identity": ...}."""
    say = say or (lambda m: None)
    schedule = schedule or SCHEDULE
    # build R, R1.1: the portrait first. Its 2D points lead the face's shape (a camera and the template's identity shapes
    # fitted to them); the generated model is moved across the view to them and gives only depth (fit_portrait.py)
    portrait_first = None
    TP0, tgt_pts0 = np.asarray(TP, float).copy(), np.asarray(tgt_pts, float).copy()      # as they came (build Q)
    P_neutral = t["P"].copy()                                # build P, P1.3: the template's own nose, kept for its base
    if portrait_pts is not None:
        from . import fit_portrait as fpm
        pf = fpm.prepare(t, tpl, np.asarray(tgt_pts, float), np.asarray(tgt_w, float), TP, portrait_pts, say,
                         views=portrait_views)
        portrait_first = pf["report"]
        tgt_pts, TP = pf["tgt_pts"], pf["TP"]
        if pf["P0"] is not None:
            t = {**t, "P": pf["P0"]}
            use_identity = False                              # the identity is the portrait's, not the target's
        schedule = [x for x in schedule if x[0] >= fpm.SCHEDULE_HELD[-1][0]]
    P0 = t["P"].copy()
    vid = np.asarray(tpl["vertex"], np.int64)
    tw = np.asarray(tpl["weight"], float)
    pair = (vid >= 0) & (tw > 0) & (np.asarray(tgt_w) > 0) & ~np.isnan(tgt_pts[:, 0])
    if portrait_first is None:
        pair[lmk.FACE_OVAL] = False                          # outline points: where the view's edge falls, not the face
    # (build R, R1.1: on the portrait route the outline's points are where the portrait puts the face's edge, at the
    # generated model's depth: they hold the face's width, at the contour's weight; left out, the wrap drew the face back
    # in to 0.77 of its height against the portrait's 0.85)
    pair[lmk.IRISES] = False                                 # the template's irises sit under a clear cornea
    if pair.sum() < 30:
        raise ValueError(f"only {int(pair.sum())} landmarks are found on both the template and the target; 30 are needed")
    stable = np.zeros(len(pair), bool)
    stable[lmk.STABLE] = True
    use = pair & stable if (pair & stable).sum() >= 12 else pair
    # 1 align
    s, R, tvec = similarity(P0[vid[use]], tgt_pts[use], np.minimum(tw[use], 1) * np.minimum(tgt_w[use], 1))
    P = apply(s, R, tvec, P0)
    rig = {"scale": s, "rotation": R.tolist(), "translation": tvec.tolist()}
    io_tgt = lmk.interocular(np.nan_to_num(tgt_pts))
    def lm_err(PP):
        d = np.linalg.norm(PP[vid[pair]] - tgt_pts[pair], axis=1)
        return float(np.mean(d) / io_tgt), float(np.percentile(d, 95) / io_tgt)
    stages = [{"stage": "align", "scale": round(s, 5), "landmark_error_mean": round(lm_err(P)[0], 4)}]
    say(f"head.fit: aligned (scale {s:.4f}); landmark error {lm_err(P)[0]:.4f} of the eye distance")
    # 2 identity shapes (the template's own scans): fitted to every paired landmark, regularised
    idn = None
    if use_identity and "identity" in t:
        I = t["identity"]                                    # (k, n, 3) in template space (metres), one scan shape each
        k = I.shape[0]
        sigma = 0.03 * io_tgt                                # how far a landmark may be off (metres): the prior's weight
        for _ in range(2):
            B = (s * np.einsum("knj,ij->kni", I[:, vid[pair]], R)).reshape(k, -1).T     # (3p, k), aligned frame
            r = (tgt_pts[pair] - P[vid[pair]]).reshape(-1)
            c = np.linalg.solve(B.T @ B + (sigma ** 2) * np.eye(k), B.T @ r)
            idn = np.clip(c, -3.0, 3.0)                      # each shape within three of its own sizes
            P_id = P0 + np.tensordot(idn, I, 1)
            s, R, tvec = similarity(P_id[vid[use]], tgt_pts[use])
            P = apply(s, R, tvec, P_id)
        rig = {"scale": s, "rotation": R.tolist(), "translation": tvec.tolist()}
        stages.append({"stage": "identity", "shapes": int(len(idn)), "landmark_error_mean": round(lm_err(P)[0], 4)})
        say(f"head.fit: identity shapes fitted; landmark error {lm_err(P)[0]:.4f}")
    P_ref = P.copy()                                         # the template as aligned: its local shape is kept
    # masks
    tpl_pts_now = P[np.clip(vid, 0, None)]
    masks = template_masks({"P": P, "N": tm.vertex_normals(P, t["F"])}, tpl_pts_now, vid)
    # build F, A2: the ears found on the template's own neutral (a vertex mask, the same on every head), not on the
    # aligned head: the box beside the eye corners is square to the template's own axes, and a head turned or tilted
    # in the target's frame left most of one ear outside it (16 of its vertices on the first subject against 1,103 on
    # the other side), so the wrap pulled that ear out to the generated hair hanging over it: the lump at the ear
    masks["ears"] = template_masks(t, t["P"][np.clip(vid, 0, None)], vid)["ears"]
    skin_idx = np.nonzero(t["skin"])[0]
    keep = masks["lids"] | masks["inner_lips"] | masks["ears"] | masks["nostrils"]
    ts = target_surface(TP, TF, tcol)
    hair_model = None
    if tcol is not None:
        ok = [k for k in SKIN_SAMPLE_POINTS if not np.isnan(tgt_pts[k, 0]) and tgt_w[k] > 0]
        if len(ok) >= 5:
            _, nn = cKDTree(TP).query(tgt_pts[ok], k=6)
            hair_model = skin_model(tcol[nn.ravel()])
    hair_pts = not_skin(ts["col"], hair_model) if hair_model is not None else np.zeros(len(ts["pts"]), bool)
    # 3 wrap: unknowns are the skin vertices
    n = len(skin_idx)
    loc = -np.ones(len(P), np.int64)
    loc[skin_idx] = np.arange(n)
    Fs = t["F"][(loc[t["F"]] >= 0).all(1)]
    L = laplacian(n, loc[edges_of(Fs)])
    LtL = (L.T @ L).tocsc()
    delta_ref = L @ P_ref[skin_idx]
    LtD = L.T @ delta_ref
    lm_local = loc[vid[pair]]
    lm_ok = lm_local >= 0
    lm_rows, lm_tgt = lm_local[lm_ok], tgt_pts[pair][lm_ok]
    contour = np.zeros(len(pair), bool)
    contour[lmk.EYE_L_RING + lmk.EYE_R_RING + lmk.LIPS_INNER + lmk.FACE_OVAL] = True
    lw = np.where(contour[pair][lm_ok], CONTOUR_WEIGHT, LANDMARK_WEIGHT)
    if portrait_first is not None:
        # build R, R1.1: the portrait's points lead; the target's surface gives depth. Not the lids' and inner lips'
        # rings: held four times as hard, the second template's lid was pulled 1.25 open on one eye, its rim 25 units off
        # the ball (a shut eye and a pale disc round it)
        ring = np.zeros(len(pair), bool)
        ring[lmk.EYE_L_RING + lmk.EYE_R_RING + lmk.LIPS_INNER] = True
        lw = lw * np.where(ring[pair][lm_ok], 1.0, PORTRAIT_LANDMARK_GAIN)
    S_lm = sparse.coo_matrix((lw, (lm_rows, lm_rows)), shape=(n, n)).tocsc()
    rhs_lm = np.zeros((n, 3))
    np.add.at(rhs_lm, lm_rows, lw[:, None] * lm_tgt)
    X = P_ref[skin_idx].copy()
    data_w_base = np.where(keep[skin_idx], 0.0, 1.0) * masks["nose_soft"][skin_idx]
    if "identity" not in t:
        # build R, R1.6: with no identity shapes to set the eye's surroundings, the wrap pulled the skin round each eye
        # into the generated model's painted, sculpted sockets while the lids kept the template's shape: a swollen ring
        # round each eye. Round the eyes the template keeps its own shape, moved by the landmarks and its neighbours
        Pz = P_ref[skin_idx]
        zone = np.zeros(len(skin_idx), bool)
        for ring in (lmk.EYE_L_RING, lmk.EYE_R_RING):
            rv = vid[ring]
            rv = rv[rv >= 0]
            if len(rv):
                c_e = P_ref[rv].mean(0)
                zone |= np.linalg.norm(Pz - c_e, axis=1) < EYE_ZONE_IO * io_tgt
        data_w_base = data_w_base * np.where(zone, 0.0, 1.0)
    reach0 = 0.25 * io_tgt
    # real millimetres: the target's frame is the generated model's own (not metres); a 63 mm pupil distance sets it
    from .under_hair import scale_m
    m_per_unit = scale_m(t, P_ref)
    for alpha, iters, reach_k in schedule:
        for _ in range(iters):
            Pfull = P.copy()
            Pfull[skin_idx] = X
            Nall = tm.vertex_normals(Pfull, t["F"][(loc[t["F"]] >= 0).all(1)])
            Nx = Nall[skin_idx]
            d, j = ts["tree"].query(X, k=1)
            c = ts["pts"][j]
            cn = ts["nrm"][j]
            compat = (np.einsum("ij,ij->i", Nx, cn) > 0.4)
            near = d < reach0 * reach_k
            w = data_w_base * compat * near * ~hair_pts[j]
            # point-to-plane, half: slide along the target's surface
            proj = X + np.einsum("ij,ij->i", c - X, cn)[:, None] * cn
            ctarget = 0.5 * c + 0.5 * proj
            W = sparse.diags(w).tocsc()
            A = (alpha * LtL + W + S_lm).tocsc()
            rhs = alpha * LtD + w[:, None] * ctarget + rhs_lm
            lu = splu(A)
            X = np.stack([lu.solve(rhs[:, k]) for k in range(3)], 1)
        Pfull = P.copy()
        Pfull[skin_idx] = X
        dd, _ = ts["tree"].query(X)
        used = w > 0
        stages.append({"stage": f"wrap smoothness {alpha}", "used": int(used.sum()),
                       "distance_mean_mm": round(float(dd[used].mean()) * m_per_unit * 1000, 3) if used.any() else None,
                       "landmark_error_mean": round(lm_err(Pfull)[0], 4)})
        say(f"head.fit: wrap at smoothness {alpha}: {int(used.sum())} vertices pulled, "
            f"mean distance {stages[-1]['distance_mean_mm']} mm, landmark error {stages[-1]['landmark_error_mean']}")
    # the nose's base as one piece: where nose_soft < 1 (its wings, the creases beside them, the nostrils' rims) the
    # displacement from the template as aligned is replaced by the smoothest one its surroundings allow (a harmonic
    # fill, the region's edge held). The target's wing landmarks lie up to 8 mm inside the template's, and a single
    # vertex pinned there in a tight fold dragged each wing's outer wall inside its nostril's inner wall (the gate's
    # hard-edged rings: the inner wall showing through, the wing's rim standing off). Moved as one piece, the base
    # keeps its own form; it still follows the cheeks, lip and tip round it, so it keeps the target's place and breadth.
    soft = masks["nose_soft"][skin_idx]
    region = soft < 1.0
    # build P, P1.3: the base's own form from the template as it ships (aligned as the fit aligned its identity), not
    # from the identity fitted to the portrait: the identity's nose base was melted (the wings round open rings, the
    # nostrils open to the front in every still), the template's is clean. Its place and breadth still come from the
    # ring round it (the map below), so it is the portrait's nose's size on a clean form
    P_base = apply(s, R, tvec, P_neutral) if portrait_first is not None and P_neutral.shape == P_ref.shape else P_ref
    ring = (soft > 0.4) & region                 # the base's outer ring: cheek and lip skin, pulled by the target
    if ring.sum() >= 12 and (~region).any():
        # the core moves as one piece (a map fitted to how its ring moved); the rest of the region goes over from
        # that to the wrap's own result (below)
        # an affine map (it may narrow the base, as a target's nose is often narrower than the template's, and never
        # turns a face over while its determinant is positive); a similarity where it would mirror
        Ar = np.c_[P_base[skin_idx][ring], np.ones(ring.sum())]
        M_n = np.linalg.lstsq(Ar, X[ring], rcond=None)[0]           # (4, 3)
        if np.linalg.det(M_n[:3]) > 1e-12:
            Xr = np.c_[P_base[skin_idx], np.ones(len(skin_idx))] @ M_n
            s_n = float(abs(np.linalg.det(M_n[:3])) ** (1 / 3))
        else:
            s_n, R_n, t_n = similarity(P_base[skin_idx][ring], X[ring])
            Xr = apply(s_n, R_n, t_n, P_base[skin_idx])
        # inside the region, the positions whose local shape (Laplacian coordinates) goes over from the mapped
        # template's in the core to the wrap's at the region's edge, the edge held: a blend of shape, not of position
        # (positions blended leave a crease where the target's surface and the template's meet at different slopes)
        Lc = L.tocsr()
        ri, ki = np.nonzero(region)[0], np.nonzero(~region)[0]
        e = np.clip(soft[ri], 0, 1)
        e = (e * e * (3 - 2 * e))[:, None]
        delta = (1 - e) * (Lc @ Xr)[ri] + e * (Lc @ X)[ri]
        Lrr = (Lc[ri][:, ri] + sparse.identity(len(ri)) * 1e-9).tocsc()
        rhs_r = delta - Lc[ri][:, ki] @ X[ki]
        lu_r = splu(Lrr)
        X = X.copy()
        X[ri] = np.stack([lu_r.solve(np.asarray(rhs_r[:, k]).ravel()) for k in range(3)], 1)
        stages.append({"stage": "nose base carried as one piece", "vertices": int(region.sum()),
                       "scale": round(float(s_n), 4),
                       "form_from": "the template as it ships" if P_base is not P_ref else "the identity fitted"})
    P_fit = P.copy()
    P_fit[skin_idx] = X
    # 4 carry the other parts
    P_fit, carried = carry(t, P_ref, P_fit, s)
    if t.get("made_here"):
        # build R, R1.6: each ball of the second template placed where the template has it against its own eye's
        # landmark ring (as fitted), turned and scaled as the fit's alignment (the lid-ring similarity put one ball 15 mm
        # forward of the other on the first subject); then kept behind the skin
        for sd, ring in (("L", lmk.EYE_L_RING), ("R", lmk.EYE_R_RING)):
            rv = vid[ring]
            rv = rv[rv >= 0]
            if len(rv) < 8:
                continue
            ball = t["parts"]["eyeball_" + sd]
            off_t = t["P"][ball].mean(0) - t["P"][rv].mean(0)
            want = P_fit[rv].mean(0) + s * (R @ off_t)
            mv = want - P_fit[ball].mean(0)
            P_fit[ball] += mv
            carried[f"eyeball_{sd}"]["placed_by_ring_mm"] = round(float(np.linalg.norm(mv)) * scale_m(t, P_fit) * 1000, 2)
        carried["eyeballs_set_back"] = seat_balls_behind_skin(t, P_fit, masks["lids"])
        if carried["eyeballs_set_back"]:                     # the cups go behind the balls where they now are
            rebuild_made(t, P_fit)
            put_back_inside(t, P_fit)
    # 5 (build 2d) the skull under the hair. D1 measures how far the hair lies under the skin; D2 draws the skull in to
    # lie under the hair's outer surface, never inside a floor of plausible skull. After the carry, so the parts
    # carried by the skin round them (the mouth's socket reaches deep, to skin of the neck) keep where the wrap left them
    from . import under_hair as uh
    if hair_faces is not None:
        hf_mask, hf_from = np.asarray(hair_faces, bool), "the hair lane's split"
    else:
        hf_mask = uh.hair_faces_by_colour(TP, TF, tcol, hair_model) if tcol is not None else np.zeros(len(TF), bool)
        hf_from = "colour"
    # build Q, Q4.2: the hair is where the target's is once the target lies on the fitted face. A head fitted to its
    # portrait is smaller or larger than the generated model: measured against the model where it stood, the skull was
    # drawn in under hair 26% too large, and stood through the hair as the hair lane places it (a bare patch behind
    # the crown)
    # (the target as it came, and its own face points: the portrait-led fit moves the target's face across the view
    # and leaves its hair the size it was, so the moved target says nothing of where the hair lies on this head)
    TPh = TP
    onto = uh.target_onto_head(np.asarray(tgt_pts0, float), np.asarray(tgt_w, float), P_fit,
                               np.asarray(tpl["vertex"], np.int64), np.asarray(tpl["weight"], float),
                               1000.0 * uh.scale_m(t, P_fit))
    if onto is not None:
        TPh = onto["scale"] * (np.asarray(TP0, float) @ np.asarray(onto["R"]).T) + np.asarray(onto["t"])
        say(f"head.fit: the target laid on the fitted face for the hair (scale {onto['scale']}, its face points "
            f"{onto['face_points_off_mm']['before']} -> {onto['face_points_off_mm']['after']} mm off)")
    fs = 1.0 if onto is None else float(onto["scale"])
    d1_before = uh.measure(t, P_fit, TPh, TF, hf_mask, hf_from, masks["ears"], face_scale=fs)
    under = {"hair_from": hf_from, "skull": skull, "before": d1_before["numbers"]}
    if skull == "hair" and hf_mask.any():
        P_fit, d2 = uh.draw_in(t, P_ref, P_fit, skin_idx, L, TPh, TF, hf_mask, masks["ears"], say, face_scale=fs)
        under["draw_in"] = d2
    # 5b (build Q, Q1.6) the skull's height over the eyes held to the face's length under them (under_hair.py)
    cran = {"moved": False, "why": "left as the template's (cranium: template)"}
    if cranium == "settle":
        vtx = np.asarray(tpl["vertex"], np.int64)
        eye_y = float(np.mean([P_fit[t["parts"]["eyeball_" + s_]][:, 1].mean() for s_ in ("L", "R")]))
        if vtx[152] >= 0:
            top_y = float(P_fit[vtx[10], 1]) if vtx[10] >= 0 else eye_y
            P_fit, cran = uh.settle_cranium(P_fit, skin_idx, eye_y, float(P_fit[vtx[152], 1]), top_y)
            if cran["moved"]:
                say(f"head.fit: the skull's crown stood {cran['crown_over_eyes']} of the face's length over the eyes; "
                    f"brought to {cran['crown_over_eyes_after']} (the eyes at {cran['eyes_at_share_of_head']} of the head)")
        else:
            cran = {"moved": False, "why": "the chin's point is not on the template"}
    under["cranium"] = cran
    d1 = uh.measure(t, P_fit, TPh, TF, hf_mask, hf_from, masks["ears"], face_scale=fs)
    under["after"] = d1["numbers"]
    under["target_onto_the_fitted_head"] = None if onto is None else {k_: onto[k_] for k_ in ("scale", "pairs",
                                                                                              "face_points_off_mm")}
    say(f"head.fit: hair under the skin by more than {uh.UNDER_MM} mm: {under['before']['under_share']} of the scalp "
        f"before, {under['after']['under_share']} after (hair from {hf_from})")
    # 6 (build F, A2) each ear carried as one piece: the template's own ear (its shape is kept by the wrap's mask, but
    # it rode wherever the skin round its root was pulled: on the first subject the generated hair hanging over one ear
    # pulled that ear's root out to the locks, and the ear stood 37 mm out of the head as a lump) placed by a
    # similarity fitted on the skin round it, going over to the wrap's own result across its root
    P_fit, ears_info = carry_ears(t, P_ref, P_fit, masks["ears"], io_tgt)
    stages.append({"stage": "ears carried as one piece", **ears_info})
    e_mean, e95 = lm_err(P_fit)
    return {"P": P_fit, "P_aligned": P_ref, "stages": stages, "rigid": rig, "identity": None if idn is None else idn.tolist(),
            "masks": {k: int(v[skin_idx].sum()) for k, v in masks.items()},
            "hair_points": int(hair_pts.sum()), "hair_share": round(float(hair_pts.mean()), 3),
            "landmark_error_mean": round(e_mean, 4), "landmark_error_p95": round(e95, 4),
            "landmark_pairs": int(pair.sum()), "interocular_m": round(io_tgt, 5), "carried": carried,
            "under_hair": under, "under_hair_height_mm": d1["height_mm"], "under_hair_faces": hf_mask,
            "portrait_first": portrait_first}


EAR_BAND_IO = (0.3, 0.6)     # the skin round an ear its similarity is fitted on (eye distances from the ear)
EAR_ROOT_IO = (0.1, 0.3)     # the ear and its root up to the first carried whole; over to the wrap's by the second


def carry_ears(t: dict, P_ref: np.ndarray, P_fit: np.ndarray, ears: np.ndarray, io: float):
    """Build F, A2: each ear (and its root) put where the skin round it says, as one piece of the template's own."""
    skin = np.zeros(len(P_fit), bool)
    skin[np.nonzero(t["skin"])[0]] = True
    out = P_fit.copy()
    info = {}
    for side, sel in (("its right", P_ref[:, 0] < np.median(P_ref[skin, 0])),
                      ("its left", P_ref[:, 0] >= np.median(P_ref[skin, 0]))):
        ear = ears & sel & skin
        if ear.sum() < 10:
            continue
        d = cKDTree(P_ref[ear]).query(P_ref)[0] / max(io, 1e-12)
        band = skin & ~ear & (d > EAR_BAND_IO[0]) & (d < EAR_BAND_IO[1])
        if band.sum() < 20:
            continue
        A, B = P_ref[band], P_fit[band]
        ma, mb = A.mean(0), B.mean(0)
        U, S_, Vt = np.linalg.svd((A - ma).T @ (B - mb))
        D = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))])
        R = (U @ D @ Vt).T
        sc = float((S_ * np.diag(D)).sum() / max(((A - ma) ** 2).sum(), 1e-18))
        moved = (ear | (skin & (d <= EAR_ROOT_IO[1])))
        Q = (P_ref[moved] - ma) @ R.T * sc + mb
        e = np.clip((d[moved] - EAR_ROOT_IO[0]) / (EAR_ROOT_IO[1] - EAR_ROOT_IO[0]), 0, 1)
        e = (e * e * (3 - 2 * e))[:, None]                          # 0 on the ear, 1 at the root band's far edge
        before = float(np.linalg.norm(P_fit[ear] - ((P_ref[ear] - ma) @ R.T * sc + mb), axis=1).max())
        out[moved] = Q * (1 - e) + P_fit[moved] * e
        info[side] = {"vertices": int(moved.sum()), "moved_most_units": round(before, 5)}
    return out, info


SHELLS = ("mouth_socket", "eye_socket_L", "eye_socket_R")
SHELL_OUT_MM = -1.5      # a shell vertex less than this behind the skin (negative: behind) is out
SHELL_GAP_MM = 2.0       # and goes back to this behind it


def put_back_inside(t: dict, P: np.ndarray) -> dict:
    """Shell vertices standing in front of SHELL_OUT_MM along the fitted skin's normal (less than 1.5 mm behind it) (along the skin's normal) moved back to
    SHELL_GAP_MM behind it, in place (P is changed). Returns how many, per shell."""
    skin, N, tree, unit_mm = _skin_frame(t, P)
    res = {}
    for nm in SHELLS:
        ids = t["parts"].get(nm, np.zeros(0, np.int64))
        if not len(ids):
            continue
        _, j = tree.query(P[ids], k=1)
        d = ((P[ids] - P[skin][j]) * N[j]).sum(1) * unit_mm
        out_ = d > SHELL_OUT_MM
        if out_.any():
            P[ids[out_]] -= ((d[out_] + SHELL_GAP_MM) / unit_mm)[:, None] * N[j[out_]]
        res[nm] = int(out_.sum())
    return res


def carry(t: dict, P_ref: np.ndarray, P_fit: np.ndarray, s_global: float):
    """Every non-skin part follows the skin: soft parts by the skin round them (inverse-distance over the 8 nearest skin
    vertices, measured on the aligned template), eyeballs and teeth rigidly (their own shape kept)."""
    parts = t["parts"]
    skin = np.nonzero(t["skin"])[0]
    disp = P_fit[skin] - P_ref[skin]
    tree = cKDTree(P_ref[skin])
    out = P_fit.copy()
    soft = ["mouth_socket", "eye_socket_L", "eye_socket_R", "lacrimal_L", "lacrimal_R", "eye_blend_L", "eye_blend_R",
            "eye_occlusion_L", "eye_occlusion_R", "lashes_L", "lashes_R"]
    for nm in soft:
        ids = parts.get(nm, np.zeros(0, np.int64))
        if not len(ids):
            continue
        d, j = tree.query(P_ref[ids], k=8)
        w = 1.0 / np.maximum(d, 1e-5) ** 2
        w /= w.sum(1, keepdims=True)
        out[ids] = P_ref[ids] + np.einsum("ik,ikj->ij", w, disp[j])
    info = {}
    # eyeballs: rigid, placed by their sockets (which followed the lids)
    for side in ("L", "R"):
        sock = parts[f"eye_socket_{side}"]
        if t.get("eye_seat") == "lid_ring":          # a template whose sockets are not its own: the lids round the eye
            ball0 = t["P"][parts[f"eyeball_{side}"]]
            c0 = ball0.mean(0)
            r0 = float(np.median(np.linalg.norm(ball0 - c0, axis=1)))
            d0 = np.linalg.norm(t["P"][skin] - c0, axis=1)
            ring = skin[(d0 < 1.6 * r0) & (t["P"][skin, 2] > c0[2] - 0.3 * r0)]
            if len(ring) >= 8:
                sock = ring
        s, R, tv = similarity(P_ref[sock], out[sock])
        s_use = float(np.clip(s, 0.92, 1.08))                  # an eyeball keeps its size within a few per cent
        ball = parts[f"eyeball_{side}"]
        c_ref = P_ref[ball].mean(0)
        c_new = apply(s, R, tv, c_ref[None])[0]
        out[ball] = (P_ref[ball] - c_ref) @ R.T * s_use + c_new
        info[f"eyeball_{side}"] = {"scale": round(s_use, 4), "moved_mm": round(float(np.linalg.norm(c_new - c_ref)) * 1000, 2)}
    # teeth: upper with the upper mouth socket, lower with the lower (the mouth is closed in the template)
    ms = parts["mouth_socket"]
    mid_y = float(np.median(P_ref[ms, 1]))
    gt = parts["gums_tongue"]
    t_mid = float(np.median(P_ref[parts["teeth"], 1]))
    for half, ids in (("upper", parts["teeth_upper"]), ("lower", parts["teeth_lower"])):
        sel = ms[(P_ref[ms, 1] >= mid_y) if half == "upper" else (P_ref[ms, 1] < mid_y)]
        s, R, tv = similarity(P_ref[sel], out[sel])
        # build R: a made bag reads the mouth's own size; never larger than the template's own teeth (at 1.05 the first
        # template's teeth showed through its lips on the shut-lip shape once the portrait had widened the face)
        s_use = float(np.clip(s, 0.75 if t.get("made_here") else 0.9, 1.0))
        # the gums and tongue go with their teeth as rigid pieces (carried by the skin round them they came out crumpled)
        g = gt[(P_ref[gt, 1] >= t_mid) if half == "upper" else (P_ref[gt, 1] < t_mid)]
        ids = np.r_[ids, g]
        c_ref = P_ref[ids].mean(0)
        c_new = apply(s, R, tv, c_ref[None])[0]
        out[ids] = (P_ref[ids] - c_ref) @ R.T * s_use + c_new
        info[f"teeth_{half}"] = {"scale": round(s_use, 4), "with_gums_tongue": int(len(g))}
    # build R, R1.6: a made socket or shell carried through a wrap that moved the skin far (the second template has no
    # identity shapes: its skin moved 34 mm at the 95th percentile on the first subject) came out through the skin, its
    # dark inside drawn as black shards under the eyes and round the mouth. Whatever stands clearly in front of the
    # fitted skin is put back just behind it
    if t.get("made_here"):
        info["made_rebuilt"] = rebuild_made(t, out)
    info["shells_put_back"] = put_back_inside(t, out)
    return out, info


def _skin_frame(t: dict, P: np.ndarray):
    from .under_hair import scale_m
    skin = np.nonzero(t["skin"])[0]
    Fs = t["F"][np.isin(t["F"], skin).all(1)]
    N = tm.vertex_normals(P, Fs)[skin]
    # only the skin that faces forward: the lips' inner side and the mouth's own skin face back, and measured against
    # them the teeth stood "in front" and were pushed out through the lips
    fwd = N[:, 2] > 0.15
    skin, N = skin[fwd], N[fwd]
    return skin, N, cKDTree(P[skin]), scale_m(t, P) * 1000.0


def seat_balls_behind_skin(t: dict, P: np.ndarray, lids: np.ndarray) -> dict:
    """Build R, R1.6: each eyeball of a template whose eyes are seated by its lid ring (the second) moved straight back,
    as one piece, until no part of it outside its opening (the hull of its lids, seen from the front) stands in front of
    the forward-facing skin (at most 8 mm). Carried through a large wrap, one ball came 15 mm forward and showed through
    the cheek as a pale disc. In place; returns the moves in millimetres."""
    from scipy.spatial import Delaunay
    skin, N, tree, unit_mm = _skin_frame(t, P)
    res = {}
    lid_v = np.nonzero(lids)[0]
    for sd in ("L", "R"):
        ball = t["parts"]["eyeball_" + sd]
        c = P[ball].mean(0)
        r = float(np.median(np.linalg.norm(P[ball] - c, axis=1)))
        near = lid_v[np.linalg.norm(P[lid_v] - c, axis=1) < 2.5 * r]
        if len(near) < 6:
            continue
        ring2 = P[near][:, :2]
        hull = Delaunay(ring2)
        outside = hull.find_simplex(P[ball][:, :2]) < 0
        if not outside.any():
            continue
        _, j = tree.query(P[ball[outside]], k=1)
        d = ((P[ball[outside]] - P[skin][j]) * N[j]).sum(1) * unit_mm
        if d.max() > 0.3:                                   # standing out of the skin round its opening
            back = min(float(d.max() + 0.8), 8.0) / unit_mm
            P[ball, 2] -= back
            res[sd] = round(back * unit_mm, 2)
    return res


def rebuild_made(t: dict, P: np.ndarray) -> dict:
    """Build R, R1.6: the pieces a template had made for it (the second template's mouth bag and eye cups, made at its
    own neutral from its teeth's bounds and its eyeballs) made again on the fitted head, in place (P is changed): carried
    through a large wrap they came out through the skin. The teeth with their gums and tongue are first moved back as one
    piece until nothing of them stands in front of the skin; then the bag from the teeth's bounds and each cup behind its
    eyeball, the same recipe as at the template's making (template_mh.py), and each kept 2 mm inside the skin."""
    from .template_mh import _ellipsoid
    parts = t["parts"]
    skin, N, tree, unit_mm = _skin_frame(t, P)
    res = {}
    tt = np.r_[parts["teeth"], parts["gums_tongue"]]
    _, j = tree.query(P[tt], k=1)
    d = ((P[tt] - P[skin][j]) * N[j]).sum(1) * unit_mm
    gap = 1.5
    if (d > -gap).any():
        out_ = d > -gap
        n_avg = np.array([0.0, 0.0, 1.0])                  # straight back into the head
        back = min(float(d[out_].max() + gap), 8.0) / unit_mm      # never more than 8 mm
        P[tt] -= back * n_avg
        res["teeth_moved_back_mm"] = round(back * unit_mm, 2)
    lo, hi = P[tt].min(0), P[tt].max(0)
    c = (lo + hi) / 2
    rad = (hi - lo) / 2 * np.array([1.18, 1.35, 1.0])
    c = c + [0, 0, -0.08 * rad[2]]
    rad[2] *= 1.12
    Xb, _ = _ellipsoid(c, rad, open_front_deg=38.0)
    ms = parts.get("mouth_socket", np.zeros(0, np.int64))
    if len(Xb) == len(ms):
        P[ms] = Xb
        res["mouth_socket"] = "made again from the teeth's bounds"
    for sd in ("L", "R"):
        eb = P[parts["eyeball_" + sd]]
        ce = eb.mean(0)
        re_ = float(np.median(np.linalg.norm(eb - ce, axis=1)))
        Xe, _ = _ellipsoid(ce, np.full(3, re_ * 1.06), nu=20, nv=14, back_only=True, back_from_deg=112.0)
        ids = parts.get("eye_socket_" + sd, np.zeros(0, np.int64))
        if len(Xe) == len(ids):
            P[ids] = Xe
            res["eye_socket_" + sd] = "made again behind its eyeball"
    return res


def landmark_vertices(tpl: dict) -> np.ndarray:
    return np.asarray(tpl["vertex"], np.int64)
