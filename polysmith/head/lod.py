"""H9 (section 5.1 of the plan): the gameplay head, made from the close-up head by collapsing edges, so it keeps only
vertices the close-up head already has. That is what lets every shape carry over exactly (a kept vertex keeps its own
movement) and the texture stay the close-up head's own sheet (a kept vertex keeps its own texture coordinates).

The collapse is written here from Garland and Heckbert's 1997 paper ("Surface Simplification Using Quadric Error
Metrics", Carnegie Mellon University): each vertex carries the sum of its faces' plane quadrics, and the edge whose
collapse adds least error goes first. Two things are added for a face that moves:

  - a shape term: collapsing u onto v also costs how differently u and v move in the gameplay shapes (a lid's edge does
    not merge with the brow above it, a lip's margin with the cheek), so the shapes that ship still read;
  - locks: a vertex on an open edge (the lid rims, the lips' margins, the neck's foot), on a texture seam, between two
    parts or two materials, or in a part kept whole (lashes, the lids' shadow, the cornea), never moves.

Every collapse is a half-edge collapse (u goes onto v, v stays where it is), checked so that no face turns over and the
surface stays a surface (the two ends share exactly two neighbours). Ledger key: polysmith_head_lod (patent look there).

    gameplay(t, P, shapes, targets) -> {"F", "FT", "face_mat", "groups": {name: {"before", "after"}}}
"""
from __future__ import annotations

import heapq

import numpy as np

from . import template as tm

# the gameplay head's starting budgets (section 2's tier table: about 6,000 head triangles; tuned at the gate)
GAMEPLAY_TARGETS = {"Head": 4000, "Eye_L": 640, "Eye_R": 640, "Teeth": 1000, "Tongue": 700}
KEEP_WHOLE = ["lashes_L", "lashes_R", "eye_occlusion_L", "eye_occlusion_R"]
SHAPE_WEIGHT = 0.5       # how much moving differently counts against a collapse, against the surface's own error (both
                         # are an area times a squared length: a millimetre's difference in movement, summed over the
                         # gameplay shapes, counts as half a millimetre off the surface)
FLIP_COS = 0.2           # a face may turn at most about 78 degrees in one collapse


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


def _collapse_group(P: np.ndarray, F: np.ndarray, FT: np.ndarray, FM: np.ndarray, locked: np.ndarray, S: np.ndarray,
                    target: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """One mesh's faces collapsed toward `target` triangles. F, FT: (m, 3) template vertex and texture ids."""
    F = F.copy()
    FT = FT.copy()
    alive = np.ones(len(F), bool)
    vf: dict[int, set] = {}
    for fi, tri in enumerate(F):
        for v in tri:
            vf.setdefault(int(v), set()).add(fi)
    Q = _plane_quadrics(P, F, len(P))
    h = np.c_[P, np.ones(len(P))]
    tri = P[F]
    fa = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1) / 2
    area = np.zeros(len(P))
    for k in range(3):
        np.add.at(area, F[:, k], fa / 3)

    def nbrs(v):
        out = set()
        for fi in vf[v]:
            out.update(int(x) for x in F[fi])
        out.discard(v)
        return out

    def cost(u, v):
        q = Q[u] + Q[v]
        e = float(h[v] @ q @ h[v])
        if S is not None:
            e += SHAPE_WEIGHT * (area[u] + area[v]) * float(((S[u] - S[v]) ** 2).sum())
        return e

    stamp = {v: 0 for v in vf}
    heap = []

    def push_all(u):
        if locked[u]:
            return
        for v in nbrs(u):
            heapq.heappush(heap, (cost(u, v), u, v, stamp[u], stamp[v]))

    for u in vf:
        push_all(u)
    faces_left = len(F)
    while faces_left > target and heap:
        c, u, v, su, sv = heapq.heappop(heap)
        if stamp.get(u) != su or stamp.get(v) != sv or u not in vf or v not in vf:
            continue
        shared = vf[u] & vf[v]
        if len(shared) != 2:
            continue
        if len(nbrs(u) & nbrs(v)) != 2:                 # the link condition: the result stays a surface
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
            if l1 < 1e-14 or (n0 @ n1) < FLIP_COS * l0 * l1:
                ok = False
                break
        if not ok:
            continue
        # v's texture id on u's side (u is not on a seam: all its faces lie on one side of any seam at v)
        f0 = next(iter(shared))
        vt = int(FT[f0][list(F[f0]).index(v)])
        for fi in shared:
            alive[fi] = False
            for x in F[fi]:
                vf[int(x)].discard(fi)
        faces_left -= 2
        for fi in moved:
            k = list(F[fi]).index(u)
            F[fi, k] = v
            FT[fi, k] = vt
            vf[v].add(fi)
        del vf[u]
        Q[v] += Q[u]
        area[v] += area[u]
        stamp[v] += 1
        for w in nbrs(v) | {v}:
            stamp[w] = stamp.get(w, 0) + 1
        for w in nbrs(v) | {v}:
            push_all(w)
    return F[alive], FT[alive], FM[alive]


def gameplay(t: dict, P: np.ndarray, shapes: dict, shape_names: list[str], targets: dict | None = None) -> dict:
    """The gameplay head's faces on the template's own vertices: {"F", "FT", "face_mat", "groups"}."""
    targets = targets or GAMEPLAY_TARGETS
    F_all, FT_all, FM_all = t["F"], t["FT"], t["face_mat"]
    part = tm.part_of_vertex(t)
    whole = np.zeros(len(P), bool)
    for nm in KEEP_WHOLE:
        whole[t["parts"].get(nm, np.zeros(0, np.int64))] = True
    # the pupil's tube kept whole (the cornea is chosen again by angle when the head is written; the iris is painted)
    from .export import IRIS_SHARE, PUPIL_SHARE, eye_axis
    for side in ("L", "R"):
        ax = eye_axis(t, P, side)
        ids = t["parts"]["eyeball_" + side]
        rel = P[ids] - ax["c"]
        along = rel @ ax["fwd"]
        perp = np.linalg.norm(rel - np.outer(along, ax["fwd"]), axis=1)
        whole[ids[(along > 0) & (perp < ax["r_inner"] * IRIS_SHARE * PUPIL_SHARE * 1.8)]] = True
    S = None
    have = [k for k in shape_names if k in shapes]
    if have:
        S = np.concatenate([np.asarray(shapes[k], float) for k in have], 1)
    keep = np.ones(len(F_all), bool)
    newF, newFT, newFM = [], [], []
    groups = {}
    for mesh_name, target in targets.items():
        fi = tm.faces_of(t, t["meshes"][mesh_name])
        fi = fi[~whole[F_all[fi]].all(1)]               # parts kept whole stay as they are
        if not len(fi):
            continue
        F, FT, FM = F_all[fi], FT_all[fi], FM_all[fi]
        locked = whole.copy()
        E = np.sort(np.r_[F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]], 1)
        u_, cnt = np.unique(E, axis=0, return_counts=True)
        locked[np.unique(u_[cnt != 2])] = True          # open edges (and any edge not shared by exactly two faces)
        # texture seams: a vertex with more than one texture id
        pairs = np.unique(np.c_[F.ravel(), FT.ravel()], axis=0)
        ids, n = np.unique(pairs[:, 0], return_counts=True)
        locked[ids[n > 1]] = True
        # between parts or materials
        mixed = (part[F] != part[F][:, :1]).any(1)
        locked[np.unique(F[mixed])] = True
        for m in np.unique(FM):
            other = FM != m
            a = np.zeros(len(P), bool)
            a[F[FM == m].ravel()] = True
            b = np.zeros(len(P), bool)
            b[F[other].ravel()] = True
            locked |= a & b
        f2, ft2, fm2 = _collapse_group(P, F, FT, FM, locked, S, target)
        keep[fi] = False
        newF.append(f2)
        newFT.append(ft2)
        newFM.append(fm2)
        groups[mesh_name] = {"before": int(len(fi)), "after": int(len(f2)), "locked_vertices": int(locked[np.unique(F)].sum())}
    F_out = np.concatenate([F_all[keep]] + newF)
    FT_out = np.concatenate([FT_all[keep]] + newFT)
    FM_out = np.concatenate([FM_all[keep]] + newFM)
    return {"F": F_out, "FT": FT_out, "face_mat": FM_out, "groups": groups, "shapes_weighed": have}
