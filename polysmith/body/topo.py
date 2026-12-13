"""Mesh topology for the body and hands lanes (numpy and scipy only).

A generated or rigged .glb usually splits its vertices wherever a texture seam or a hard normal runs (the subject's
body has 114,081 vertices for 39,994 triangles). Cutting, bridging and smoothing need the surface as one piece, so the
work is done on a welded copy and carried back to the split vertices through `weld`'s map.

    weld(P, tol)                -> (Pw, back, F_welded)   back[i] is split vertex i's welded vertex
    edges(F), boundary_loops(F) -> the open edges joined into ordered loops
    components(F, n)            -> a component label per vertex
    laplacian(F, n)             -> the graph Laplacian (uniform weights), sparse
    vertex_normals(P, F)        -> area-weighted normals
    rings(F, seed, k)           -> the vertices within k edges of the seed set
"""
from __future__ import annotations

import numpy as np
from scipy import sparse
from scipy.sparse.csgraph import connected_components


def weld(P: np.ndarray, F: np.ndarray | None = None, tol: float = 1e-5):
    """Vertices closer than `tol` (metres) become one. Returns the welded positions, the map from each original vertex
    to its welded one, and F re-indexed onto the welded vertices (when F is given)."""
    q = np.round(np.asarray(P, np.float64) / tol).astype(np.int64)
    _, first, back = np.unique(q, axis=0, return_index=True, return_inverse=True)
    back = back.ravel()
    Pw = np.asarray(P, np.float64)[first]
    Fw = None if F is None else back[np.asarray(F)]
    if Fw is not None:
        ok = (Fw[:, 0] != Fw[:, 1]) & (Fw[:, 1] != Fw[:, 2]) & (Fw[:, 0] != Fw[:, 2])
        Fw = Fw[ok]
    return Pw, back, Fw


def edges(F: np.ndarray) -> np.ndarray:
    return np.r_[F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]


def boundary_edges(F: np.ndarray) -> np.ndarray:
    """Directed open edges (each kept in the direction its one triangle walks it)."""
    E = edges(F)
    key = np.sort(E, 1)
    _, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    return E[cnt[inv.ravel()] == 1]


def boundary_loops(F: np.ndarray) -> list[np.ndarray]:
    """The open edges joined into closed loops, longest first. A vertex where two loops touch is walked once each."""
    B = boundary_edges(F)
    nxt: dict[int, list[int]] = {}
    for a, b in B:
        nxt.setdefault(int(a), []).append(int(b))
    used = set()
    loops = []
    for a0, b0 in B:
        if (int(a0), int(b0)) in used:
            continue
        loop = [int(a0)]
        a, b = int(a0), int(b0)
        used.add((a, b))
        while b != loop[0]:
            loop.append(b)
            cand = [c for c in nxt.get(b, []) if (b, c) not in used]
            if not cand:
                break
            a, b = b, cand[0]
            used.add((a, b))
        if len(loop) >= 3:
            loops.append(np.asarray(loop, np.int64))
    return sorted(loops, key=len, reverse=True)


def adjacency(F: np.ndarray, n: int) -> sparse.csr_matrix:
    E = edges(F)
    A = sparse.coo_matrix((np.ones(len(E)), (E[:, 0], E[:, 1])), shape=(n, n)).tocsr()
    A = ((A + A.T) > 0).astype(np.float64)
    return A.tocsr()


def components(F: np.ndarray, n: int) -> np.ndarray:
    return connected_components(adjacency(F, n), directed=False)[1]


def laplacian(F: np.ndarray, n: int) -> sparse.csr_matrix:
    A = adjacency(F, n)
    return (sparse.diags(np.asarray(A.sum(1)).ravel()) - A).tocsr()


def vertex_normals(P: np.ndarray, F: np.ndarray) -> np.ndarray:
    fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    N = np.zeros_like(P, dtype=np.float64)
    for k in range(3):
        np.add.at(N, F[:, k], fn)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


def rings(F: np.ndarray, n: int, seed, k: int) -> np.ndarray:
    A = adjacency(F, n)
    m = np.zeros(n, bool)
    m[np.asarray(seed, np.int64)] = True
    for _ in range(k):
        m = m | (A @ m.astype(np.float64) > 0)
    return m


def smooth(P: np.ndarray, F: np.ndarray, sel: np.ndarray, iters: int = 10, lam: float = 0.5) -> np.ndarray:
    """Plain Laplacian smoothing of the selected vertices only (the rest held)."""
    A = adjacency(F, len(P))
    deg = np.maximum(np.asarray(A.sum(1)).ravel(), 1)
    Q = P.copy()
    for _ in range(iters):
        avg = (A @ Q) / deg[:, None]
        Q[sel] += lam * (avg[sel] - Q[sel])
    return Q


def compact(P: np.ndarray, F: np.ndarray, *per_vertex):
    """Drop unused vertices; every extra per-vertex array is cut the same way."""
    used = np.unique(F)
    re = -np.ones(len(P), np.int64)
    re[used] = np.arange(len(used))
    return (P[used], re[F], *[None if a is None else a[used] for a in per_vertex])
