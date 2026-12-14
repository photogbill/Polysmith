"""Build P, P3.3: the body's close-up level made finer where it is coarse, inside the tier's triangle budget.

The first subject's body arrives at about 34,000 triangles with a median edge of 10 mm (its own mesh, not a decimated
one): wherever the surface curves tighter than about 50 mm (the arms, the chest's sides, the back) neighbouring faces
meet at more than 12 degrees, and 48% of the drawn surface was faceted in its shape. Smoothing all of it (Taubin)
stopped at 36% and moved a worn piece 83 mm.

Two steps here. soften_spikes: small sharp lumps the model was made with (a shard down the breastbone, a brooch drawn
as a cone) are smoothed where they are, and only there, no point further than 20 mm; a crease the model means, a long line, (a
belt's edge) stays. refine: the faces either side of an edge where the surface turns past 12 degrees are split,
the sharpest-turning and largest first, until the tier's budget. Each new point is laid on the curve its two ends'
normals describe (a cubic Hermite curve, as a PN triangle's edge), not on the straight edge; the old points do not
move. A face with one, two or three of its edges split becomes two, three or four; an edge shared across a material's
border or a picture seam is split on both sides at one place, so nothing opens. Each new point's picture coordinate is
its edge's middle on the face's own side, its skin weights the two ends' merged (the four heaviest kept), its shading
normal made again from the new surface. The hands (template parts) are held. Levels other than the close-up, and
other meshes, are not touched. On the first subject: 48% faceted in shape before, 33% after, at 60,000 faces.
"""
from __future__ import annotations

import numpy as np

FACET_DEG = 12.0


def _weld(P: np.ndarray, tol: float = 1e-5) -> np.ndarray:
    key = np.round(P / tol).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    return inv.ravel()


def _face_normals(P, F):
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-18)


def edge_angles(P: np.ndarray, F: np.ndarray):
    """Every welded edge with two faces: (a, b) welded ids, its dihedral angle in degrees. Returns (w, E, ang)."""
    w = _weld(P)
    Fw = w[F]
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    area = 0.5 * np.linalg.norm(n, axis=1)
    fn = n / np.maximum(2 * area[:, None], 1e-18)
    e = []
    for i, j in ((0, 1), (1, 2), (2, 0)):
        a, b = Fw[:, i], Fw[:, j]
        e.append(np.stack([np.minimum(a, b), np.maximum(a, b), np.arange(len(F))], 1))
    E = np.concatenate(e)
    o = np.lexsort((E[:, 1], E[:, 0]))
    E = E[o]
    same = (E[1:, 0] == E[:-1, 0]) & (E[1:, 1] == E[:-1, 1])
    i1 = np.nonzero(same)[0]
    fa, fb = E[i1, 2], E[i1 + 1, 2]
    ang = np.degrees(np.arccos(np.clip((fn[fa] * fn[fb]).sum(1), -1, 1)))
    return w, E[i1, :2], ang, area[fa] + area[fb]


LIFT_FULL_DEG = 25.0
LIFT_NONE_DEG = 45.0
CREASE_DEG = 50.0     # an edge sharper than this is a crease the model means (a belt's edge, a boot's welt): left


def refine(B: dict, budget_faces: int, held: np.ndarray | None = None, min_deg: float = FACET_DEG,
           max_deg: float = CREASE_DEG, normals: str = "shading", select: str = "faces") -> dict:
    """normals: the ones the new points' curves are drawn from: "shading" (the model's own, welded; the same the new
    points shade with) or "geometry" (each place's from its faces: 0.003 less of the surface left faceted, but a curve
    that does not follow the shading)."""
    """B: one mesh's arrays as body.mend's merge gives them (P, N, UV, J, W, F, fm). Changed in place. held: a vertex
    mask that is never split round (the hands). Returns what was done."""
    P, F = B["P"], B["F"]
    n0 = len(F)
    room = int(budget_faces) - n0
    if room <= 0:
        return {"split_edges": 0, "faces_before": n0, "faces_after": n0, "why": "already at the budget"}
    w, Ew, ang, ar = edge_angles(P, F)
    nw = int(w.max()) + 1
    if held is not None and held.any():
        hw = np.zeros(nw, bool)
        hw[w[held]] = True
        ok = ~(hw[Ew[:, 0]] | hw[Ew[:, 1]])
    else:
        ok = np.ones(len(Ew), bool)
    cand = np.nonzero(ok & (ang > min_deg) & (ang <= max_deg))[0]
    Fw0 = w[F]
    if select == "faces":
        # the faces on each side of a sharp edge are split across, all three of their edges: splitting the sharp edge
        # alone, along its length, leaves the turn across it where it was (a tube's long edges: no change at all).
        # The faces touching the sharpest turn, by area, first, until the budget (each split edge two faces more).
        fturn = np.zeros(len(F))
        e3 = [np.sort(Fw0[:, [i, j]], 1) for i, j in ((0, 1), (1, 2), (2, 0))]
        key_ang = {tuple(k): a for k, a in zip(Ew[cand].tolist(), ang[cand].tolist())}
        for e in e3:
            v = np.fromiter((key_ang.get((a, b), 0.0) for a, b in e.tolist()), float, len(F))
            fturn = np.maximum(fturn, v)
        area = 0.5 * np.linalg.norm(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]), axis=1)
        if held is not None and held.any():
            fturn[held[F].any(1)] = 0.0
        order = np.nonzero(fturn > 0)[0]
        order = order[np.lexsort((-area[order], -np.minimum(fturn[order], 4 * min_deg)))]
        split_key = set()
        for f in order:
            new = {(int(e[f, 0]), int(e[f, 1])) for e in e3} - split_key
            if 2 * (len(split_key) + len(new)) > room:          # each split edge two faces more: never past the budget
                break
            split_key |= new
        take = np.arange(len(split_key))
    else:
        # the sharp edges themselves, the largest faces' first (on the first subject, its lumps smoothed: 0.349 of
        # the surface left faceted at 53,000 faces, against 0.328 by faces at the budget)
        cand = cand[np.argsort(-ar[cand])]
        take = cand[: max(0, room // 2)]
        split_key = set(map(tuple, Ew[take].tolist()))
    # the welded normals (one per place, so both sides of a seam put a new point in one place)
    Nw = np.zeros((nw, 3))
    if normals == "geometry":
        gn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
        for k_ in range(3):
            np.add.at(Nw, w[F[:, k_]], gn)
    else:
        np.add.at(Nw, w, B["N"])
    Nw /= np.maximum(np.linalg.norm(Nw, axis=1, keepdims=True), 1e-12)
    Pw = np.zeros((nw, 3))
    Pw[w] = P

    def mid_pos(a, b):
        p0, p1, n0_, n1_ = Pw[a], Pw[b], Nw[a], Nw[b]
        d = p1 - p0
        t0 = d - (d * n0_).sum(-1, keepdims=True) * n0_
        t1 = d - (d * n1_).sum(-1, keepdims=True) * n1_
        # where the two ends' normals part by more than LIFT_FULL_DEG (a crease, a flap's edge, a material's
        # border) the curve is let down toward the straight edge, flat past LIFT_NONE_DEG: lifted there, a belt's
        # lower edge grew a row of teeth
        c = np.clip((n0_ * n1_).sum(-1), -1, 1)
        deg_ = np.degrees(np.arccos(c))
        k = np.clip((LIFT_NONE_DEG - deg_) / (LIFT_NONE_DEG - LIFT_FULL_DEG), 0.0, 1.0)[..., None]
        return 0.5 * (p0 + p1) + k * (t0 - t1) / 8.0

    # one new vertex per (face-side) edge: keyed by the two unwelded vertices, so faces sharing those share it
    mids: dict = {}
    newP, newN, newUV, ua, ub = [], [], [], [], []
    nv0 = len(P)

    def mid(u, v):
        k = (u, v) if u < v else (v, u)
        if k in mids:
            return mids[k]
        i = nv0 + len(ua)
        mids[k] = i
        ua.append(k[0])
        ub.append(k[1])
        return i

    Fw = w[F]
    out_F, out_m = [], []
    fm = B["fm"]
    for f in range(len(F)):
        a, b, c = F[f]
        wa, wb, wc = Fw[f]
        s_ab = (min(wa, wb), max(wa, wb)) in split_key
        s_bc = (min(wb, wc), max(wb, wc)) in split_key
        s_ca = (min(wc, wa), max(wc, wa)) in split_key
        k = s_ab + s_bc + s_ca
        if k == 0:
            out_F.append((a, b, c))
            out_m.append(fm[f])
            continue
        # turned so the split edges come first from a: (ab), (ab, bc), or all
        if k == 1:
            if s_bc:
                a, b, c = b, c, a
            elif s_ca:
                a, b, c = c, a, b
            m1 = mid(a, b)
            tris = [(a, m1, c), (m1, b, c)]
        elif k == 2:
            if not s_ab:                       # bc and ca split: turned so they are ab and bc
                a, b, c = b, c, a
            elif not s_bc:                     # ca and ab split: turned so they are ab and bc
                a, b, c = c, a, b
            # now ab and bc are split, ca is not
            m1, m2 = mid(a, b), mid(b, c)
            tris = [(a, m1, m2), (m1, b, m2), (a, m2, c)]
        else:
            m1, m2, m3 = mid(a, b), mid(b, c), mid(c, a)
            tris = [(a, m1, m3), (m1, b, m2), (m3, m2, c), (m1, m2, m3)]
        out_F.extend(tris)
        out_m.extend([fm[f]] * len(tris))
    if not ua:
        return {"split_edges": 0, "faces_before": n0, "faces_after": n0}
    ua_, ub_ = np.asarray(ua), np.asarray(ub)
    MP = mid_pos(w[ua_], w[ub_])
    MUV = 0.5 * (B["UV"][ua_] + B["UV"][ub_])
    # skin weights: the two ends merged, the four heaviest kept
    J2 = np.c_[B["J"][ua_], B["J"][ub_]].astype(np.int64)
    W2 = 0.5 * np.c_[B["W"][ua_], B["W"][ub_]].astype(np.float64)
    nb = max(int(J2.max()) + 1, 4)
    D = np.zeros((len(ua_), nb))
    rows = np.repeat(np.arange(len(ua_)), J2.shape[1])
    np.add.at(D, (rows, J2.ravel()), W2.ravel())
    o = np.argsort(-D, 1)[:, :4]
    MJ = o
    MW = np.take_along_axis(D, o, 1)
    MW /= np.maximum(MW.sum(1, keepdims=True), 1e-12)
    B["P"] = np.vstack([P, MP])
    B["UV"] = np.vstack([B["UV"], MUV])
    B["J"] = np.vstack([B["J"], MJ.astype(B["J"].dtype)])
    B["W"] = np.vstack([B["W"], MW.astype(B["W"].dtype)])
    B["N"] = np.vstack([B["N"], 0.5 * (B["N"][ua_] + B["N"][ub_])])
    B["F"] = np.asarray(out_F, np.int64)
    B["fm"] = np.asarray(out_m)
    # shading normals: the old points keep the model's own; each new point takes its two ends' (welded, so both
    # sides of a seam shade as one), halfway. Made again from the new surface instead, the model's own unevenness
    # (smoothed over by its normals) showed as a crumpled sheen over the chest, while the measure passed.
    nn = Nw[w[ua_]] + Nw[w[ub_]]
    nn /= np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-12)
    B["N"][nv0:] = nn.astype(B["N"].dtype)
    return {"split_edges": int(len(take)), "candidates": int(len(cand)), "new_points": int(len(ua_)),
            "faces_before": n0, "faces_after": int(len(B["F"])), "budget": int(budget_faces),
            "select": select}


SPIKE_RATIO = 0.15      # a point standing off its neighbours' middle by more than this share of its edges is a spike
SPIKE_RINGS = 3         # the rings round a spike smoothed with it
SPIKE_ROUNDS = 20
SPIKE_MOVE_M = 0.020    # no point moves further than this
CREASE_LINE_M = 0.15    # a crease the model means runs at least this far (a belt, a hem); a shard's ridge is shorter
SPIKE_TIP_RATIO = 0.6   # a point on a crease line standing off this far is a spike's tip, not the crease


def _rings(Fw: np.ndarray, nw: int):
    import scipy.sparse as sp
    r = np.r_[Fw[:, 0], Fw[:, 1], Fw[:, 2], Fw[:, 1], Fw[:, 2], Fw[:, 0]]
    c = np.r_[Fw[:, 1], Fw[:, 2], Fw[:, 0], Fw[:, 0], Fw[:, 1], Fw[:, 2]]
    A = sp.csr_matrix((np.ones(len(r)), (r, c)), shape=(nw, nw))
    A.data[:] = 1.0
    return A


def soften_spikes(B: dict, held: np.ndarray | None = None, ratio: float = SPIKE_RATIO, rings: int = SPIKE_RINGS,
                  rounds: int = SPIKE_ROUNDS, move_m: float = SPIKE_MOVE_M) -> dict:
    """Small sharp lumps the model was made with (a shard down the breastbone, a brooch drawn as a cone) are smoothed
    where they are and nowhere else: a point whose neighbours' middle lies off it, along its normal, by more than
    `ratio` of its edges' length is a spike; it and `rings` rings round it are moved toward their neighbours' middle
    (Laplacian, a few rounds), no point further than `move_m`. The rest of the body, and the hands, do not move; a
    spread of smoothing over the whole body (Taubin) moved worn pieces 83 mm."""
    P, F = B["P"], B["F"]
    w = _weld(P)
    nw = int(w.max()) + 1
    Pw = np.zeros((nw, 3))
    Pw[w] = P
    Fw = w[F]
    A = _rings(Fw, nw)
    deg = np.asarray(A.sum(1)).ravel()
    gn = np.cross(Pw[Fw[:, 1]] - Pw[Fw[:, 0]], Pw[Fw[:, 2]] - Pw[Fw[:, 0]])
    Nw = np.zeros((nw, 3))
    for k in range(3):
        np.add.at(Nw, Fw[:, k], gn)
    Nw /= np.maximum(np.linalg.norm(Nw, axis=1, keepdims=True), 1e-18)
    # the open edges' points stay (a hem, a cut)
    e = np.sort(np.r_[Fw[:, [0, 1]], Fw[:, [1, 2]], Fw[:, [2, 0]]], 1)
    u, cnt = np.unique(e, axis=0, return_counts=True)
    rim = np.zeros(nw, bool)
    rim[u[cnt == 1].ravel()] = True
    # a crease the model means (a belt's edge, a welt) is a line: a point with exactly two edges sharper than
    # CREASE_DEG, running on nearly straight through it, stays, unless it stands off its neighbours like a spike's
    # tip (SPIKE_TIP_RATIO). A spike's tip has more sharp edges, or two that turn, or stands far off.
    _, Ew, ang, _ = edge_angles(P, F)
    sharp = Ew[ang > CREASE_DEG]
    ncrease = np.bincount(sharp.ravel(), minlength=nw)
    two = np.nonzero(ncrease == 2)[0]
    straight = np.zeros(nw, bool)
    if len(two):
        ends = np.concatenate([sharp, sharp[:, ::-1]])
        o = np.argsort(ends[:, 0], kind="stable")
        ends = ends[o]
        first = np.searchsorted(ends[:, 0], two)
        d1 = Pw[ends[first, 1]] - Pw[two]
        d2 = Pw[ends[first + 1, 1]] - Pw[two]
        c = (d1 * d2).sum(1) / np.maximum(np.linalg.norm(d1, axis=1) * np.linalg.norm(d2, axis=1), 1e-18)
        straight[two] = c < -0.85
    # and it is long: a line of sharp edges shorter than CREASE_LINE_M (a shard's ridge, a cone's seam) is a lump's
    if len(sharp):
        import scipy.sparse as sp
        from scipy.sparse.csgraph import connected_components
        G = sp.coo_matrix((np.ones(len(sharp)), (sharp[:, 0], sharp[:, 1])), shape=(nw, nw))
        _, lab = connected_components(G, directed=False)
        ln = np.bincount(lab[sharp[:, 0]], weights=np.linalg.norm(Pw[sharp[:, 0]] - Pw[sharp[:, 1]], axis=1),
                         minlength=int(lab.max()) + 1)
        straight &= ln[lab] >= CREASE_LINE_M
    mid = (A @ Pw) / np.maximum(deg[:, None], 1)
    elen = np.sqrt((A.multiply((Pw ** 2).sum(1)[None, :])).sum(1).A.ravel() / np.maximum(deg, 1)
                   - 2 * ((A @ Pw) * Pw).sum(1) / np.maximum(deg, 1) + (Pw ** 2).sum(1))
    off = np.abs(((mid - Pw) * Nw).sum(1)) / np.maximum(elen, 1e-9)
    fixed = rim | (straight & (off < SPIKE_TIP_RATIO))
    if held is not None and held.any():
        fixed[w[held]] = True
    spike = (off > ratio) & ~fixed & (deg >= 3)
    region = spike.copy()
    for _ in range(rings):
        region = region | (A @ region.astype(float) > 0)
    region &= ~fixed
    P0 = Pw.copy()
    X = Pw.copy()
    # the strong spikes' own neighbourhoods (the weak ones join into one region over a whole chest)
    off_m = off * elen
    strong = ((off > LUMP_RATIO) | (off_m > LUMP_OFF_M)) & ~fixed & (deg >= 3)
    lump_region = strong.copy()
    for _ in range(rings):
        lump_region = lump_region | (A @ lump_region.astype(float) > 0)
    lumps = _flatten_lumps(X, A, lump_region & ~fixed, fixed, move_m)
    for _ in range(rounds):
        m = (A @ X) / np.maximum(deg[:, None], 1)
        X[region] = 0.5 * X[region] + 0.5 * m[region]
        d = X - P0
        n = np.linalg.norm(d, axis=1)
        over = n > move_m
        X[over] = P0[over] + d[over] * (move_m / n[over])[:, None]
    B["P"] = X[w].astype(P.dtype)
    # the smoothed points shade as their new shape does (one normal per place): a lump smoothed but still shaded by
    # its old facets' normals kept its facets in the picture. Elsewhere the model's own normals stay.
    gn = np.cross(X[Fw[:, 1]] - X[Fw[:, 0]], X[Fw[:, 2]] - X[Fw[:, 0]])
    Nx = np.zeros((nw, 3))
    for k in range(3):
        np.add.at(Nx, Fw[:, k], gn)
    ok = region & (np.linalg.norm(Nx, axis=1) > 1e-18)
    Nx[ok] /= np.linalg.norm(Nx[ok], axis=1, keepdims=True)
    redo = ok[w]
    B["N"][redo] = Nx[w[redo]].astype(B["N"].dtype)
    moved = np.linalg.norm(X - P0, axis=1)
    return {"spikes": int(spike.sum()), "points_smoothed": int(region.sum()), "lumps_laid_flat": lumps,
            "moved_mm_median": round(float(np.median(moved[region]) * 1000), 1) if region.any() else 0.0,
            "moved_mm_max": round(float(moved.max() * 1000), 1), "ratio": ratio, "limit_mm": move_m * 1000}


LUMP_RATIO = 0.35       # a point standing off its neighbours by this share of its edges is a lump's, not a crumple's
LUMP_OFF_M = 0.008      # ... or by this much, whatever its edges (a cone of few large faces stands off by a small share)
LUMP_M = 0.09           # a smoothed region no wider than this is a lump (a brooch's cone, a shard): laid onto the
                        # surface round it first


def _flatten_lumps(X, A, region, fixed, move_m) -> int:
    """Each small region (LUMP_M across) laid onto a smooth surface fitted to the two rings round it: a plane through
    them by their spread, the height over it a quadric. Laplacian rounds alone, a few millimetres a round and capped,
    left a 15 mm cone a ragged crystal. No point moves further than move_m. Returns how many were laid."""
    import scipy.sparse as sp
    from scipy.sparse.csgraph import connected_components
    idx = np.nonzero(region)[0]
    if not len(idx):
        return 0
    sub = A[idx][:, idx]
    n, lab = connected_components(sub, directed=False)
    done_ = 0
    for c in range(n):
        pts = idx[lab == c]
        Q = X[pts]
        if np.linalg.norm(Q.max(0) - Q.min(0)) > LUMP_M or len(pts) < 3:
            continue
        m = np.zeros(len(X), bool)
        m[pts] = True
        ring = m.copy()
        for _ in range(2):
            ring = ring | (A @ ring.astype(float) > 0)
        ring &= ~m
        R = X[ring]
        if len(R) < 8:
            continue
        o = R.mean(0)
        _, _, vt = np.linalg.svd(R - o, full_matrices=False)
        ex, ey, ez = vt[0], vt[1], vt[2]
        u, v, h = (R - o) @ ex, (R - o) @ ey, (R - o) @ ez
        M = np.c_[u * u, u * v, v * v, u, v, np.ones_like(u)]
        coef, *_ = np.linalg.lstsq(M, h, rcond=None)
        uq, vq = (Q - o) @ ex, (Q - o) @ ey
        hq = np.c_[uq * uq, uq * vq, vq * vq, uq, vq, np.ones_like(uq)] @ coef
        new = o + uq[:, None] * ex + vq[:, None] * ey + hq[:, None] * ez
        d = new - Q
        dn = np.linalg.norm(d, axis=1)
        sc = np.minimum(1.0, move_m / np.maximum(dn, 1e-12))
        free = ~fixed[pts]
        X[pts[free]] = Q[free] + d[free] * sc[free, None]
        done_ += 1
    return done_
