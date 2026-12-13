"""Half-edge collapses ordered by quadric error (Garland and Heckbert 1997, Carnegie Mellon). Copied from Polysmith's own
head.lod (polysmith/head/lod.py, the same project and licence) without its shape term, so the hair does not depend on
the head's module staying as it is. Ledger: polysmith_head_lod (the method and its patent look), polysmith_hair_shell.

    collapse(P, F, locked, target) -> F on the same vertices (only vertices P already has are kept)
"""
from __future__ import annotations

import heapq

import numpy as np

FLIP_COS = 0.2


def _plane_quadrics(P: np.ndarray, F: np.ndarray, n_vert: int) -> np.ndarray:
    a, b, c = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]
    n = np.cross(b - a, c - a)
    area = np.linalg.norm(n, axis=1)
    n = n / np.maximum(area, 1e-18)[:, None]
    d = -(n * a).sum(1)
    p = np.c_[n, d]
    K = np.einsum("fi,fj->fij", p, p) * (area / 2)[:, None, None]
    Q = np.zeros((n_vert, 4, 4))
    for k in range(3):
        np.add.at(Q, F[:, k], K)
    return Q


def collapse(P: np.ndarray, F: np.ndarray, locked: np.ndarray, target: int) -> np.ndarray:
    F = F.copy()
    alive = np.ones(len(F), bool)
    vf: dict[int, set] = {}
    for fi, tri in enumerate(F.tolist()):
        for v in tri:
            vf.setdefault(v, set()).add(fi)
    Q = _plane_quadrics(P, F, len(P))
    h = np.c_[P, np.ones(len(P))]

    def nbrs(v):
        out = set()
        for fi in vf[v]:
            out.update(F[fi].tolist())
        out.discard(v)
        return out

    def on_edge(x):
        # a vertex on an open edge: some edge from it has only one face
        cnt = {}
        for fi in vf[x]:
            for y in F[fi].tolist():
                if y != x:
                    cnt[y] = cnt.get(y, 0) + 1
        return any(c == 1 for c in cnt.values())

    def cost(u, v):
        q = Q[u] + Q[v]
        return float(h[v] @ q @ h[v])

    stamp = {v: 0 for v in vf}
    heap = []

    def push_all(u):
        if locked[u]:
            return
        for v in nbrs(u):
            heapq.heappush(heap, (cost(u, v), u, v, stamp[u], stamp[v]))

    for u in list(vf):
        push_all(u)
    faces_left = len(F)
    while faces_left > target and heap:
        _c, u, v, su, sv = heapq.heappop(heap)
        if stamp.get(u) != su or stamp.get(v) != sv or u not in vf or v not in vf:
            continue
        shared = vf[u] & vf[v]
        if len(shared) == 1:
            # an open edge (the hair's ragged edge or a hole): collapsed along itself, so the edge keeps its line, only
            # when both ends lie on it and the result stays a plain surface
            if not (on_edge(u) and on_edge(v)) or len(nbrs(u) & nbrs(v)) != 1:
                continue
        elif len(shared) != 2 or len(nbrs(u) & nbrs(v)) != 2:
            continue
        moved = vf[u] - shared
        ok = True
        for fi in moved:
            tri = F[fi]
            p0 = P[tri]
            n0 = np.cross(p0[1] - p0[0], p0[2] - p0[0])
            p1 = p0.copy()
            p1[tri == u] = P[v]
            n1 = np.cross(p1[1] - p1[0], p1[2] - p1[0])
            l0, l1 = np.linalg.norm(n0), np.linalg.norm(n1)
            if l1 < 1e-18 or (n0 @ n1) < FLIP_COS * l0 * l1:
                ok = False
                break
        if not ok:
            continue
        for fi in shared:
            alive[fi] = False
            for x in F[fi].tolist():
                vf[x].discard(fi)
        faces_left -= len(shared)
        for fi in moved:
            k = F[fi].tolist().index(u)
            F[fi, k] = v
            vf[v].add(fi)
        del vf[u]
        Q[v] += Q[u]
        stamp[v] += 1
        for w in nbrs(v) | {v}:
            stamp[w] = stamp.get(w, 0) + 1
        for w in nbrs(v) | {v}:
            push_all(w)
    return F[alive]



def cluster(P: np.ndarray, F: np.ndarray, locked: np.ndarray, target: int) -> tuple[np.ndarray, np.ndarray]:
    """When edge collapse stalls (a generated mesh's hair has thin folded locks where no edge can collapse and keep a
    plain surface), vertices are merged on a grid (vertex clustering, Rossignac and Borrel 1993) grown until the faces
    fit the budget; locked vertices keep their own place. Returns new (P, F)."""
    span = float(np.ptp(P, 0).max())
    cell = span / 200.0
    best = (P, F)
    for _ in range(30):
        key = np.floor(P / cell).astype(np.int64)
        key[locked] = -1 - np.arange(int(locked.sum()))[:, None]           # each locked vertex its own cell
        _u, lab, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True)
        lab = lab.ravel()
        Pn = np.zeros((len(cnt), 3))
        np.add.at(Pn, lab, P)
        Pn /= cnt[:, None]
        Fn = lab[F]
        ok = (Fn[:, 0] != Fn[:, 1]) & (Fn[:, 1] != Fn[:, 2]) & (Fn[:, 0] != Fn[:, 2])
        Fn = Fn[ok]
        Fn = np.unique(np.sort(Fn, 1), axis=0, return_index=True)[1]
        Fn = lab[F][ok][np.sort(Fn)]
        best = (Pn, Fn)
        if len(Fn) <= target:
            break
        cell *= 1.15
    Pn, Fn = best
    used, inv = np.unique(Fn.ravel(), return_inverse=True)
    return Pn[used], inv.reshape(-1, 3)
