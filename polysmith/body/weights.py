"""Weights for the whole person (section 5.4 of the plan): B4's match and fill, and B5's seams and smoothing.

B4  match_and_fill   A target surface (our own mesh kept through a rigger, loose clothing, a hair shell, an accessory)
                     takes the weights of a source surface (the rigger's mesh, or the body itself) in two steps, after
                     Abdrashitov et al. 2023, "Robust Skin Weights Transfer via Weight Inpainting" (ledger key
                     robust_skin_weights_transfer, patent look recorded): copied only where the closest point of the
                     source lies close and faces the same way, then solved smoothly (a harmonic fill over the target's
                     own surface) everywhere in between. The head join (Phase 2, polysmith/head/join.py) does the same
                     for the head alone, its own way (its parts, its eye bones); this is the general form, for any
                     surface, and the head's weights are never made twice: a joined head keeps the ones head.join gave.
B5  locked parts     template parts (the hands' and the head's tested weights) are held;
    seam             a band round each held part is solved smoothly between it and the rest;
    smoothing        the rest by pose-interpolation smoothness, written here from the PIS paper's abstract (Yin, Lei and
                     Liu, arXiv 2612.10443; ledger key pis): for pairs of random poses within each joint's range, the
                     skin at the poses' rotational midpoint should be where the average of the two posed skins is; the
                     weights are refined per vertex towards that (a small least-squares problem each, on the joints the
                     vertex already uses and their parents and children, kept convex), held near the rigger's own
                     weights. No training. Then a light Laplacian pass across joints.

Dense weight tables (vertices x skin joints) throughout; glbedit.dense_to_j4 makes the four-a-vertex form at the end.
"""
from __future__ import annotations

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree

from . import topo


def dense(J: np.ndarray, W: np.ndarray, nj: int) -> np.ndarray:
    D = np.zeros((len(J), nj))
    for c in range(J.shape[1]):
        np.add.at(D, (np.arange(len(J)), J[:, c]), W[:, c])
    return D


def _closest_on_tris(X, A, B, C):
    """Closest points on triangles (one triangle a point), and the barycentrics (Ericson's method, vectorised)."""
    ab, ac, ap = B - A, C - A, X - A
    d1, d2 = (ab * ap).sum(1), (ac * ap).sum(1)
    bp = X - B
    d3, d4 = (ab * bp).sum(1), (ac * bp).sum(1)
    cp = X - C
    d5, d6 = (ab * cp).sum(1), (ac * cp).sum(1)
    va = d3 * d6 - d5 * d4
    vb = d5 * d2 - d1 * d6
    vc = d1 * d4 - d3 * d2
    den = np.where(np.abs(va + vb + vc) > 1e-30, va + vb + vc, 1e-30)
    v = vb / den
    w = vc / den
    u = 1 - v - w
    bc = np.stack([u, v, w], 1)
    # regions outside the face: fall back to the nearest of the three edges' clamped points
    out = (u < 0) | (v < 0) | (w < 0)
    if out.any():
        best = np.full(out.sum(), np.inf)
        bb = np.zeros((out.sum(), 3))
        Xo = X[out]
        for (P0, P1, i0, i1) in ((A[out], B[out], 0, 1), (B[out], C[out], 1, 2), (C[out], A[out], 2, 0)):
            e = P1 - P0
            t = np.clip(((Xo - P0) * e).sum(1) / np.maximum((e * e).sum(1), 1e-30), 0, 1)
            q = P0 + t[:, None] * e
            d = np.linalg.norm(Xo - q, axis=1)
            m = d < best
            best[m] = d[m]
            nb = np.zeros((m.sum(), 3))
            nb[:, i0] = 1 - t[m]
            nb[:, i1] = t[m]
            bb[m] = nb
        bc[out] = bb
    Q = bc[:, :1] * A + bc[:, 1:2] * B + bc[:, 2:3] * C
    return Q, bc


def closest_points(src_P, src_F, X, k: int = 6):
    """For every point X, the closest point on the source surface (searching the faces round its k nearest vertices)."""
    tree = cKDTree(src_P)
    _, nn = tree.query(X, k=k)
    vf = [[] for _ in range(len(src_P))]
    for fi, f in enumerate(src_F):
        for v in f:
            vf[v].append(fi)
    best_d = np.full(len(X), np.inf)
    best_f = np.zeros(len(X), np.int64)
    best_bc = np.zeros((len(X), 3))
    best_q = np.zeros((len(X), 3))
    maxdeg = max(len(x) for x in vf) if vf else 0
    table = -np.ones((len(src_P), maxdeg), np.int64)
    for i, x in enumerate(vf):
        table[i, :len(x)] = x
    for kk in range(nn.shape[1]):
        for c in range(maxdeg):
            fi = table[nn[:, kk], c]
            ok = fi >= 0
            if not ok.any():
                continue
            F = src_F[fi[ok]]
            Q, bc = _closest_on_tris(X[ok], src_P[F[:, 0]], src_P[F[:, 1]], src_P[F[:, 2]])
            d = np.linalg.norm(X[ok] - Q, axis=1)
            idx = np.nonzero(ok)[0]
            m = d < best_d[idx]
            best_d[idx[m]] = d[m]
            best_f[idx[m]] = fi[ok][m]
            best_bc[idx[m]] = bc[m]
            best_q[idx[m]] = Q[m]
    return best_d, best_f, best_bc, best_q


def harmonic_fill(F: np.ndarray, n: int, Wd: np.ndarray, known: np.ndarray, prior: np.ndarray | None = None,
                  reg: float = 1e-6) -> np.ndarray:
    """Unknown rows solved so each is the average of its neighbours (the known rows held); pieces with no known row
    lean on `prior` (default: the nearest known row by position is not available here, so a tiny pull to prior)."""
    L = topo.laplacian(F, n)
    unk = np.nonzero(~known)[0]
    kn = np.nonzero(known)[0]
    out = Wd.copy()
    if not len(unk):
        return out
    Luu = L[unk][:, unk].tocsc()
    rhs = -(L[unk][:, kn] @ Wd[kn])
    pr = prior[unk] if prior is not None else np.zeros((len(unk), Wd.shape[1]))
    sol = spsolve((Luu + sparse.identity(len(unk)) * reg).tocsc(), rhs + reg * pr)
    sol = np.asarray(sol).reshape(len(unk), -1)
    out[unk] = np.clip(sol, 0, None)
    s = out.sum(1, keepdims=True)
    return out / np.maximum(s, 1e-12)


def match_and_fill(src_P, src_F, src_Wd, tgt_P, tgt_F, dist_m: float, angle_deg: float = 35.0,
                   held: np.ndarray | None = None, held_W: np.ndarray | None = None) -> dict:
    """B4. The target's weights from the source's. `held`: target vertices whose weights are given (held_W) and kept."""
    Pw, back, Fw = topo.weld(tgt_P, tgt_F)
    nW = len(Pw)
    Nt = topo.vertex_normals(Pw, Fw)
    sP, sback, sF = topo.weld(src_P, src_F)
    sW = np.zeros((len(sP), src_Wd.shape[1]))
    sW[sback] = src_Wd
    Ns = topo.vertex_normals(sP, sF)
    d, fi, bc, _ = closest_points(sP, sF, Pw)
    Fs = sF[fi]
    Wc = (bc[:, :, None] * sW[Fs]).sum(1)
    Nc = (bc[:, :, None] * Ns[Fs]).sum(1)
    Nc /= np.maximum(np.linalg.norm(Nc, axis=1, keepdims=True), 1e-12)
    cosang = (Nc * Nt).sum(1)
    ok = (d < dist_m) & (cosang > np.cos(np.radians(angle_deg)))
    Wd = np.where(ok[:, None], Wc, 0.0)
    known = ok.copy()
    if held is not None:
        hw = np.zeros(nW, bool)
        hw[back[np.nonzero(held)[0]]] = True
        Hd = np.zeros((nW, src_Wd.shape[1]))
        Hd[back[np.nonzero(held)[0]]] = held_W[np.nonzero(held)[0]]
        Wd[hw] = Hd[hw]
        known |= hw
    out = harmonic_fill(Fw, nW, Wd, known, prior=Wc)
    return {"W": out[back], "matched": int(ok.sum()), "filled": int((~known).sum()), "welded_vertices": nW,
            "held": int(0 if held is None else held.sum())}


# ------------------------------------------------------------------------------------------------ B5
def seam_blend(F, P, Wd, held: np.ndarray, band_m: float = 0.03) -> np.ndarray:
    """A band round the held parts solved smoothly between them and the rest (both sides of the band held)."""
    Pw, back, Fw = topo.weld(P, F)
    hw = np.zeros(len(Pw), bool)
    hw[back[held]] = True
    Ww = np.zeros((len(Pw), Wd.shape[1]))
    np.add.at(Ww, back, Wd)
    cnt = np.bincount(back, minlength=len(Pw))[:, None]
    Ww /= np.maximum(cnt, 1)
    if not hw.any():
        return Wd
    tree = cKDTree(Pw[hw])
    dd, _ = tree.query(Pw)
    band = (~hw) & (dd < band_m)
    known = ~band
    out = harmonic_fill(Fw, len(Pw), Ww, known, prior=Ww)
    return out[back]


def _neighbours(s) -> dict:
    """Each joint with its parent and children (by skin index)."""
    names = s.bone_names()
    idx = {n: i for i, n in enumerate(names)}
    nb = {i: {i} for i in range(len(names))}
    for i, n in enumerate(names):
        p = s.parent_name(n)
        if p in idx:
            nb[i].add(idx[p])
            nb[idx[p]].add(i)
    return nb


def random_pairs(s, k: int, deg: float, rng) -> list:
    """k pairs of random poses: each joint turned by up to `deg` about a random axis (local), the root left alone."""
    names = s.bone_names()
    from .skinned import axis_angle
    pairs = []
    for _ in range(k):
        pr = []
        for _side in range(2):
            rot = {}
            for n in names[1:]:
                ax = rng.normal(size=3)
                rot[n] = axis_angle(ax, float(rng.uniform(-deg, deg)))
            pr.append(rot)
        pairs.append(pr)
    return pairs


def _midpoint(qa, qb):
    """The rotational midpoint of two local rotations (the polar projection of their mean, exact for two)."""
    if float(np.dot(qa, qb)) < 0:
        qb = -qb
    q = qa + qb
    return q / np.linalg.norm(q)


def pis_refine(s, Wd: np.ndarray, held: np.ndarray, pairs: int = 12, deg: float = 50.0, prior: float = 0.5,
               seed: int = 7, verts: np.ndarray | None = None) -> dict:
    """Pose-interpolation smoothness (from the PIS abstract): per vertex, weights w that make the skin at each pair's
    midpoint pose match the average of the two posed skins, held near the given weights (prior), convex, on the joints
    the vertex already uses and their neighbours. `held` vertices are not changed."""
    rng = np.random.default_rng(seed)
    nj = Wd.shape[1]
    sel = np.nonzero(~held)[0] if verts is None else np.asarray(verts)
    sel = sel[Wd[sel].max(1) < 0.999]          # a vertex on one bone alone has nothing to refine
    if not len(sel):
        return {"W": Wd, "refined": 0}
    Ph = np.c_[s.P[sel], np.ones(len(sel))]
    # per vertex: its candidate joints (up to 6)
    K = 6
    cand = -np.ones((len(sel), K), np.int64)
    for r, v in enumerate(sel):
        # only the joints the vertex already uses: with its neighbours' joints added, the objective is met trivially by
        # moving the flesh onto a bone that hardly turns (found on the subject: every joint "lost" no volume because
        # nothing bent any more)
        js = sorted(np.nonzero(Wd[v] > 1e-3)[0].tolist(), key=lambda j: -Wd[v, j])[:K]
        cand[r, :len(js)] = js
    A = np.zeros((len(sel), K, K))
    for qa, qb in random_pairs(s, pairs, deg, rng):
        qm = {n: _midpoint(qa[n], qb[n]) for n in qa}
        Ma = s.skin_matrices(None, 0.0, qa, "after")
        Mb = s.skin_matrices(None, 0.0, qb, "after")
        Mm = s.skin_matrices(None, 0.0, qm, "after")
        Dm = Mm - 0.5 * (Ma + Mb)                       # (j, 4, 4)
        c = np.maximum(cand, 0)
        dvec = np.einsum("nkij,nj->nki", Dm[c][:, :, :3, :], Ph)          # (n, K, 3)
        dvec[cand < 0] = 0
        A += np.einsum("nki,nli->nkl", dvec, dvec)
    w0 = np.take_along_axis(Wd[sel], np.maximum(cand, 0), 1) * (cand >= 0)
    scale = np.maximum(np.trace(A, axis1=1, axis2=2) / K, 1e-12)
    lam = prior * scale
    Areg = A + lam[:, None, None] * np.eye(K)
    for r in range(K):
        unused = cand[:, r] < 0
        Areg[unused, r, :] = 0
        Areg[unused, :, r] = 0
        Areg[unused, r, r] = 1
    b = lam[:, None] * w0
    one = (cand >= 0).astype(float)
    x1 = np.linalg.solve(Areg, b[..., None])[..., 0]
    x2 = np.linalg.solve(Areg, one[..., None])[..., 0]
    mu = (1 - x1.sum(1)) / np.maximum(x2.sum(1), 1e-12)
    w = x1 + mu[:, None] * x2
    w = np.clip(w, 0, None) * one
    w /= np.maximum(w.sum(1, keepdims=True), 1e-12)
    out = Wd.copy()
    rows = np.zeros((len(sel), nj))
    for r in range(K):
        ok = cand[:, r] >= 0
        rows[np.nonzero(ok)[0], cand[ok, r]] += w[ok, r]
    out[sel] = rows
    change = float(np.abs(out[sel] - Wd[sel]).sum(1).mean())
    return {"W": out, "refined": int(len(sel)), "mean_change": round(change, 4), "pairs": pairs, "range_deg": deg}


def laplacian_smooth(F, P, Wd, held: np.ndarray, iters: int = 3, lam: float = 0.4) -> np.ndarray:
    Pw, back, Fw = topo.weld(P, F)
    A = topo.adjacency(Fw, len(Pw))
    deg = np.maximum(np.asarray(A.sum(1)).ravel(), 1)
    Ww = np.zeros((len(Pw), Wd.shape[1]))
    np.add.at(Ww, back, Wd)
    Ww /= np.maximum(np.bincount(back, minlength=len(Pw))[:, None], 1)
    hw = np.zeros(len(Pw), bool)
    hw[back[held]] = True
    for _ in range(iters):
        avg = (A @ Ww) / deg[:, None]
        Ww[~hw] += lam * (avg[~hw] - Ww[~hw])
    Ww /= np.maximum(Ww.sum(1, keepdims=True), 1e-12)
    out = Ww[back]
    out[held] = Wd[held]
    return out
