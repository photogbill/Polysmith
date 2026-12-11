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
def template_masks(t: dict, tpl_pts: np.ndarray, tpl_vid: np.ndarray) -> dict:
    """Template vertices whose shape the fit keeps: lid rims, inner lips, ears. Sizes scale with the template's eyes."""
    P = t["P"]
    io = lmk.interocular(tpl_pts)
    out = {}
    def near(ids, r):
        ok = [i for i in ids if tpl_vid[i] >= 0]
        if not ok:
            return np.zeros(len(P), bool)
        tree = cKDTree(P[[tpl_vid[i] for i in ok]])
        d, _ = tree.query(P)
        return d < r
    out["lids"] = near(lmk.EYE_L_RING + lmk.EYE_R_RING, 0.08 * io)
    out["inner_lips"] = near(lmk.LIPS_INNER, 0.07 * io)
    # the nostrils' insides: near the nose's base and facing down or back (closest points would turn them inside out)
    Nv = t["N"] if "N" in t else None
    nose = near([79, 309, 64, 294, 98, 327, 2, 59, 289, 60, 290, 20, 250], 0.12 * io)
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
        tcol: np.ndarray | None, say=None, schedule=None, use_identity: bool = True) -> dict:
    """The template fitted to the target. tpl: {"points", "weight", "vertex"} (template landmarks); tgt_pts, tgt_w: the
    target's landmarks; TP, TF: the target mesh; tcol: the target's colour per vertex (for the hair mask) or None.
    Returns {"P": all template vertices fitted, "stages": numbers per stage, "masks": ..., "rigid": ..., "identity": ...}."""
    say = say or (lambda m: None)
    schedule = schedule or SCHEDULE
    P0 = t["P"].copy()
    vid = np.asarray(tpl["vertex"], np.int64)
    tw = np.asarray(tpl["weight"], float)
    pair = (vid >= 0) & (tw > 0) & (np.asarray(tgt_w) > 0) & ~np.isnan(tgt_pts[:, 0])
    pair[lmk.FACE_OVAL] = False                              # outline points: where the view's edge falls, not the face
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
    contour[lmk.EYE_L_RING + lmk.EYE_R_RING + lmk.LIPS_INNER] = True
    lw = np.where(contour[pair][lm_ok], CONTOUR_WEIGHT, LANDMARK_WEIGHT)
    S_lm = sparse.coo_matrix((lw, (lm_rows, lm_rows)), shape=(n, n)).tocsc()
    rhs_lm = np.zeros((n, 3))
    np.add.at(rhs_lm, lm_rows, lw[:, None] * lm_tgt)
    X = P_ref[skin_idx].copy()
    data_w_base = np.where(keep[skin_idx], 0.0, 1.0)
    reach0 = 0.25 * io_tgt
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
                       "distance_mean_mm": round(float(dd[used].mean()) * 1000, 3) if used.any() else None,
                       "landmark_error_mean": round(lm_err(Pfull)[0], 4)})
        say(f"head.fit: wrap at smoothness {alpha}: {int(used.sum())} vertices pulled, "
            f"mean distance {stages[-1]['distance_mean_mm']} mm, landmark error {stages[-1]['landmark_error_mean']}")
    P_fit = P.copy()
    P_fit[skin_idx] = X
    # 4 carry the other parts
    P_fit, carried = carry(t, P_ref, P_fit, s)
    e_mean, e95 = lm_err(P_fit)
    return {"P": P_fit, "P_aligned": P_ref, "stages": stages, "rigid": rig, "identity": None if idn is None else idn.tolist(),
            "masks": {k: int(v[skin_idx].sum()) for k, v in masks.items()},
            "hair_points": int(hair_pts.sum()), "hair_share": round(float(hair_pts.mean()), 3),
            "landmark_error_mean": round(e_mean, 4), "landmark_error_p95": round(e95, 4),
            "landmark_pairs": int(pair.sum()), "interocular_m": round(io_tgt, 5), "carried": carried}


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
        ids = parts[nm]
        d, j = tree.query(P_ref[ids], k=8)
        w = 1.0 / np.maximum(d, 1e-5) ** 2
        w /= w.sum(1, keepdims=True)
        out[ids] = P_ref[ids] + np.einsum("ik,ikj->ij", w, disp[j])
    info = {}
    # eyeballs: rigid, placed by their sockets (which followed the lids)
    for side in ("L", "R"):
        sock = parts[f"eye_socket_{side}"]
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
        s_use = float(np.clip(s, 0.9, 1.1))
        # the gums and tongue go with their teeth as rigid pieces (carried by the skin round them they came out crumpled)
        g = gt[(P_ref[gt, 1] >= t_mid) if half == "upper" else (P_ref[gt, 1] < t_mid)]
        ids = np.r_[ids, g]
        c_ref = P_ref[ids].mean(0)
        c_new = apply(s, R, tv, c_ref[None])[0]
        out[ids] = (P_ref[ids] - c_ref) @ R.T * s_use + c_new
        info[f"teeth_{half}"] = {"scale": round(s_use, 4), "with_gums_tongue": int(len(g))}
    return out, info


def landmark_vertices(tpl: dict) -> np.ndarray:
    return np.asarray(tpl["vertex"], np.int64)
