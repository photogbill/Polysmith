"""R5, hair.field: the direction hair runs, on its surface and through its volume.

The graph (about ten thousand points): points on the hair's surface (the split hair, thinned on a grid), points on the
scalp under the hair (the template's skin), and points between the two. Each point is joined to its nearest neighbours;
a join that crosses the parting is cut, the barrier running from the parting line down to the scalp.

Three passes, written here from the older published pieces (orientation lifted from pictures, Paris et al. 2004; a 3D
orientation field grown into strands, Luo et al. 2012 and 2013), in the outline of arXiv 2608.13679:

  lift   each hair pixel of each view (hair.flow) is cast along its camera ray onto the triangle it shows; its picture
         direction becomes the 3D direction in that triangle's plane whose picture is that direction (the line where the
         plane through the ray and the picture direction meets the triangle's plane). Kept without sign, as d d^T,
         weighted by the coherence squared and by how square on the view saw the surface; summed per surface point.
  I      fill: the surface's tensors smoothed over the graph, the seen points held by how sure they were, so unseen parts
         take their neighbours'; near the parting the hair is held running away from it. The main eigenvector is the
         direction (no sign yet).
  II     sign, by rule: hair runs away from the parting near it and down with gravity elsewhere; gathered hair runs
         toward its tie, tied hair away from it. Where the rule cannot tell (the direction lies across it) the
         neighbours decide.
  III    volume: every point's direction solved over the graph, softly tied to the signed surface answer and firmly
         tied, at the scalp, to leaving it (outward, leaning the way the hair above runs). Conjugate gradients.
"""
from __future__ import annotations

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import cg
from scipy.spatial import cKDTree

from ..geom import cameras
from . import common as C

SURFACE_POINTS = 6000
KNN = 8
FILL_SMOOTH = 4.0          # pass I: how much neighbours count against a point's own (sure) data
PART_HOLD_MM = 15.0        # pass I: within this of the parting, the hair is held running away from it
PART_CUT_MM = 45.0         # the barrier reaches this far either side of the parting line
VOLUME_LAYERS = (0.35, 0.7)
SURFACE_TIE = 4.0          # pass III: how firmly the volume keeps the surface's answer
SCALP_TIE = 25.0           # pass III: how firmly it leaves the scalp


def _thin(P: np.ndarray, n: int) -> np.ndarray:
    """About n points of P, evenly spread (one per grid cell)."""
    lo, hi = P.min(0), P.max(0)
    vol = float(np.prod(np.maximum(hi - lo, 1e-9)))
    cell = (vol / (n * 4.0)) ** (1 / 3)
    for _ in range(12):
        key = np.floor((P - lo) / cell).astype(np.int64)
        _, first = np.unique(key, axis=0, return_index=True)
        if abs(len(first) - n) < 0.1 * n:
            break
        cell *= (len(first) / n) ** 0.5
    return np.sort(first)


def surface_samples(Ph: np.ndarray, Fh: np.ndarray, n: int):
    """Points on the hair surface (face middles and vertices, thinned) with their normals."""
    Nf = C.face_normals(Ph, Fh)
    Nv = C.vertex_normals(Ph, Fh)
    pts = np.r_[Ph, Ph[Fh].mean(1)]
    nrm = np.r_[Nv, Nf]
    keep = _thin(pts, n)
    return pts[keep], nrm[keep]


def parting_frame(Ph, Fh, faces: np.ndarray):
    """Points along the parting with the line's direction and the surface normal there."""
    if faces is None or not len(faces):
        return None
    Q = Ph[Fh[faces]].mean(1)
    Nq = C.face_normals(Ph, Fh)[faces]
    tree = cKDTree(Q)
    T = np.zeros_like(Q)
    span = float(np.ptp(Q, 0).max())
    for i in range(len(Q)):
        idx = tree.query_ball_point(Q[i], max(span * 0.15, 1e-6))
        X = Q[idx] - Q[idx].mean(0)
        if len(idx) < 3:
            T[i] = [0, 0, 1]
            continue
        T[i] = np.linalg.svd(X, full_matrices=False)[2][0]
    side = np.cross(Nq, T)
    side /= np.maximum(np.linalg.norm(side, axis=1, keepdims=True), 1e-12)
    return {"Q": Q, "N": Nq, "T": T, "side": side, "tree": tree}


def side_of(X: np.ndarray, pf) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """For each point: which side of the parting (+1/-1), the distance to it, the direction away from it."""
    d, j = pf["tree"].query(X)
    rel = X - pf["Q"][j]
    s = np.sign((rel * pf["side"][j]).sum(1))
    s[s == 0] = 1
    return s, d, pf["side"][j] * s[:, None]


def lift(views: list[dict], S_P: np.ndarray, S_F: np.ndarray, hair_faces: np.ndarray, nodes: np.ndarray, stride: int = 2):
    """Each view's sure hair pixels cast onto the target and summed as tensors on the nearest surface node.
    views: [{"camera", "angle", "coherence", "mask", "face_at"}]. Returns (tensors (n,3,3), weight (n,), per-view counts)."""
    tree = cKDTree(nodes)
    T = np.zeros((len(nodes), 3, 3))
    W = np.zeros(len(nodes))
    Nf_all = C.face_normals(S_P, S_F)
    counts = []
    for v in views:
        cam = v["camera"]
        right, up, fwd = cameras.basis(cam)
        m = v["mask"]
        sel = np.zeros_like(m)
        sel[::stride, ::stride] = True
        ys, xs = np.nonzero(m & sel & (v["coherence"] > 0.08))
        f = v["face_at"][ys, xs]
        ok = f >= 0
        ys, xs, f = ys[ok], xs[ok], f[ok]
        size = float(cam["size"])
        s = float(cam["ortho_size"])
        o = np.asarray(cam["eye"], float)[None, :] + right[None, :] * ((xs + 0.5) / size - 0.5)[:, None] * s \
            + up[None, :] * (0.5 - (ys + 0.5) / size)[:, None] * s
        n = Nf_all[f]
        a = S_P[S_F[f, 0]]
        den = n @ fwd
        good = np.abs(den) > 0.05
        o, n, a, den, f, ys, xs = o[good], n[good], a[good], den[good], f[good], ys[good], xs[good]
        tt = ((a - o) * n).sum(1) / den
        X = o + tt[:, None] * fwd[None, :]
        ang = v["angle"][ys, xs].astype(np.float64)
        coh = v["coherence"][ys, xs].astype(np.float64)
        dimg = np.cos(ang)[:, None] * right[None, :] - np.sin(ang)[:, None] * up[None, :]
        m_ = np.cross(dimg, np.broadcast_to(fwd, dimg.shape))
        t3 = np.cross(n, m_)
        t3 /= np.maximum(np.linalg.norm(t3, axis=1, keepdims=True), 1e-12)
        w = coh ** 2 * np.abs(den)
        _, j = tree.query(X)
        np.add.at(T, j, w[:, None, None] * np.einsum("ni,nj->nij", t3, t3))
        np.add.at(W, j, w)
        counts.append({"view": cam["name"], "pixels_cast": int(len(xs))})
    return T, W, counts


def graph(X: np.ndarray, k: int = KNN):
    tree = cKDTree(X)
    d, j = tree.query(X, k=k + 1)
    i = np.repeat(np.arange(len(X)), k)
    jj = j[:, 1:].ravel()
    E = np.sort(np.stack([i, jj], 1), 1)
    E = np.unique(E, axis=0)
    E = E[E[:, 0] != E[:, 1]]
    return E


def lap(n: int, E: np.ndarray, w: np.ndarray | None = None) -> sparse.csr_matrix:
    w = np.ones(len(E)) if w is None else w
    A = sparse.coo_matrix((np.r_[w, w], (np.r_[E[:, 0], E[:, 1]], np.r_[E[:, 1], E[:, 0]])), shape=(n, n)).tocsr()
    d = np.asarray(A.sum(1)).ravel()
    return (sparse.diags(d) - A).tocsr()


def eig_main(T: np.ndarray, N: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """The main eigenvector of each tensor (projected into the surface when normals are given) and its anisotropy."""
    w, V = np.linalg.eigh(T)
    e = V[:, :, 2]
    aniso = (w[:, 2] - w[:, 1]) / np.maximum(w[:, 2] + w[:, 1], 1e-12)
    if N is not None:
        e = e - N * (e * N).sum(1, keepdims=True)
    e /= np.maximum(np.linalg.norm(e, axis=1, keepdims=True), 1e-12)
    return e, np.clip(aniso, 0, 1)


def solve(split: dict, scalp_P: np.ndarray, scalp_N: np.ndarray, views: list[dict], S: dict, marks: dict, k: float,
          say=None) -> dict:
    say = say or (lambda m: None)
    mm = 0.001 / k
    Ph, Fh = split["P"], split["F"]
    # ---- the nodes
    SP, SN = surface_samples(Ph, Fh, SURFACE_POINTS)
    ns = len(SP)
    hq, hf, hd = C.closest_on_mesh(Ph, Fh, scalp_P, k=6) if len(scalp_P) else (np.zeros((0, 3)),) * 2 + (np.zeros(0),)
    vol = []
    if len(scalp_P):
        thick = hd > 2 * mm
        for a in VOLUME_LAYERS:
            vol.append(scalp_P[thick] + a * (hq[thick] - scalp_P[thick]))
    VP = np.concatenate(vol) if vol else np.zeros((0, 3))
    if len(VP):
        VP = VP[_thin(VP, min(len(VP), 3500))]
    X = np.r_[SP, VP, scalp_P]
    kind = np.r_[np.zeros(ns, int), np.ones(len(VP), int), np.full(len(scalp_P), 2)]
    n = len(X)
    say(f"hair.field: {ns:,} surface points, {len(VP):,} inside, {len(scalp_P):,} on the scalp")
    # ---- the parting and its barrier
    part = None
    pfaces = [m["faces"] for m in marks.values() if m["role"] == "parting"]
    if pfaces:
        part = parting_frame(Ph, Fh, np.concatenate(pfaces))
    E = graph(X)
    cut = 0
    side = np.ones(n)
    pd = np.full(n, np.inf)
    away = np.zeros((n, 3))
    if part is not None:
        side, pd, away = side_of(X, part)
        near = (pd[E[:, 0]] < PART_CUT_MM * mm) & (pd[E[:, 1]] < PART_CUT_MM * mm)
        crossing = near & (side[E[:, 0]] != side[E[:, 1]])
        cut = int(crossing.sum())
        E = E[~crossing]
    # ---- lift
    Tdata, Wd, counts = lift(views, S["P"], S["F"], split["src_faces"], SP)
    seen = Wd > 0
    say(f"hair.field: {int(seen.sum()):,} of {ns:,} surface points seen")
    # ---- pass I: fill the surface's tensors
    Es = E[(E[:, 0] < ns) & (E[:, 1] < ns)]
    L = lap(ns, Es)
    med = float(np.median(Wd[seen])) if seen.any() else 1.0
    data_w = np.clip(Wd / max(med, 1e-12), 0, 4.0)
    Tn = Tdata / np.maximum(Wd, 1e-12)[:, None, None]
    target = Tn.copy()
    if part is not None:
        hold = pd[:ns] < PART_HOLD_MM * mm
        a = away[:ns] - SN * (away[:ns] * SN).sum(1, keepdims=True)
        a /= np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-12)
        target[hold] = np.einsum("ni,nj->nij", a[hold], a[hold])
        data_w[hold] = 4.0
    A = (FILL_SMOOTH * L + sparse.diags(data_w + 1e-4)).tocsc()
    Tf = np.zeros_like(target)
    flat = (data_w[:, None, None] * target).reshape(ns, 9)
    from scipy.sparse.linalg import splu
    lu = splu(A)
    for c in range(9):
        Tf.reshape(ns, 9)[:, c] = lu.solve(flat[:, c])
    e, aniso = eig_main(Tf, SN)
    # ---- pass II: signs by rule
    down = np.array([0.0, -1.0, 0.0])
    g = down - SN * (SN @ down)[:, None]
    crown = scalp_P[np.argmax(scalp_P[:, 1])] if len(scalp_P) else SP[np.argmax(SP[:, 1])]
    if part is not None:
        a = away[:ns] - SN * (away[:ns] * SN).sum(1, keepdims=True)
        a /= np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-12)
        beta = 2.0 * np.exp(-pd[:ns] / (60 * mm))
        g = g + beta[:, None] * a
    else:
        a = SP - crown
        a = a - SN * (a * SN).sum(1, keepdims=True)
        a /= np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-12)
        g = g + 0.6 * a
    ties = [m for m in marks.values() if m["role"] == "tie"]
    tie_info = []
    for m in ties:
        tc = Ph[Fh[m["faces"]]].mean(1)
        tpt = tc[np.argmax(tc[:, 1])] if len(tc) else None    # the tie's band: its highest marked part, nearest the head
        if tpt is None:
            continue
        in_tie = cKDTree(tc).query(SP)[0] < 6 * mm
        to_tie = tpt - SP
        gath = (~in_tie) & (np.linalg.norm(to_tie, axis=1) < 0.25 / k)
        g[gath] = to_tie[gath] / np.maximum(np.linalg.norm(to_tie[gath], axis=1, keepdims=True), 1e-12)
        g[in_tie] = -to_tie[in_tie] / np.maximum(np.linalg.norm(to_tie[in_tie], axis=1, keepdims=True), 1e-12)
        tie_info.append({"faces": int(len(m["faces"])), "tied_points": int(in_tie.sum()), "gathered_points": int(gath.sum())})
    g /= np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-12)
    dot = (e * g).sum(1)
    sgn = np.where(dot >= 0, 1.0, -1.0)
    sure = np.abs(dot) > 0.25
    adjm = (sparse.diags(L.diagonal()) - L).tocsr()
    for _ in range(30):
        v = e * sgn[:, None]
        nb = adjm @ v
        flip = (~sure) & ((nb * e).sum(1) * sgn < 0)
        if not flip.any():
            break
        sgn[flip] *= -1
    vs = e * sgn[:, None]
    # ---- pass III: the volume
    is_surf = kind == 0
    is_scalp = kind == 2
    rhs = np.zeros((n, 3))
    diag = np.zeros(n)
    w_s = SURFACE_TIE * (0.3 + 0.7 * aniso)
    diag[:ns] += w_s
    rhs[:ns] += w_s[:, None] * vs
    if is_scalp.any():
        sp_idx = np.nonzero(is_scalp)[0]
        _, jn = cKDTree(SP).query(X[sp_idx])
        lean = vs[jn] - scalp_N * (vs[jn] * scalp_N).sum(1, keepdims=True)
        o = scalp_N + 1.5 * lean
        o /= np.maximum(np.linalg.norm(o, axis=1, keepdims=True), 1e-12)
        diag[sp_idx] += SCALP_TIE
        rhs[sp_idx] += SCALP_TIE * o
    Lg = lap(n, E)
    A = (Lg + sparse.diags(diag + 1e-6)).tocsr()
    V = np.zeros((n, 3))
    iters = []
    for c in range(3):
        x0 = np.r_[vs[:, c], np.zeros(n - ns)]
        try:
            sol, info = cg(A, rhs[:, c], x0=x0, maxiter=2000, rtol=1e-6)
        except TypeError:                              # scipy before 1.12 names it tol
            sol, info = cg(A, rhs[:, c], x0=x0, maxiter=2000, tol=1e-6)
        V[:, c] = sol
        iters.append(int(info))
    nrm = np.linalg.norm(V, axis=1)
    bad = nrm < 1e-6                                   # a point the solve left with nothing takes its nearest neighbour's
    V /= np.maximum(nrm, 1e-12)[:, None]
    if bad.any() and (~bad).any():
        _, jj = cKDTree(X[~bad]).query(X[bad])
        V[bad] = V[~bad][jj]
    # ---- how it came out
    agree = float(np.mean(np.abs((V[:ns] * vs).sum(1))))
    down_share = float(np.mean((V[:ns] @ down) > 0))
    res = {"points": {"surface": int(ns), "inside": int(len(VP)), "scalp": int(len(scalp_P)), "joins": int(len(E)),
                      "joins_cut_at_parting": cut},
           "seen_share": round(float(seen.mean()), 3), "views": counts,
           "anisotropy_mean": round(float(aniso.mean()), 3), "signs_settled_by_rule": round(float(sure.mean()), 3),
           "volume_keeps_surface": round(agree, 3), "surface_running_down_share": round(down_share, 3),
           "parting": None if part is None else {"points": int(len(part["Q"]))}, "ties": tie_info,
           "cg_info": iters, "points_filled_from_a_neighbour": int(bad.sum())}
    return {"X": X, "V": V, "kind": kind, "E": E, "surface_N": SN, "aniso": aniso, "seen": seen, "side": side,
            "parting_d": pd, "crown": crown, "res": res}


def at(Xq: np.ndarray, X: np.ndarray, V: np.ndarray, tree=None, k: int = 6):
    """The field at query points: the nearest points' directions, inverse-distance weighted, normalised."""
    tree = tree or cKDTree(X)
    d, j = tree.query(Xq, k=k)
    w = 1.0 / np.maximum(d, 1e-9) ** 2
    ref = V[j[:, 0]]
    vv = V[j]
    sgn = np.sign((vv * ref[:, None, :]).sum(2))
    sgn[sgn == 0] = 1
    out = (w[:, :, None] * vv * sgn[:, :, None]).sum(1)
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-12)
