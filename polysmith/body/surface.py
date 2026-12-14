"""Block C of build F: the body's surface (C1, C2) and its shoulders (C3).

C1 `facets`: on the very file the engine loads, the body's drawn mesh (`Body`, its levels left out): every edge two
faces share (positions welded), the angle between the two faces' own shading normals at the edge's ends; an edge over
FACET_DEG that is not a hard edge (a material's border) is a facet edge. Said: the share of the surface (by area)
touching a facet edge, and the same for the geometry alone (the faces' own normals: a coarse mesh shows its facets in
its outline even when shaded smooth). Limits set so the first subject's body as it stands fails and a smooth cylinder
of the same triangle count passes (tests/test_buildf_body.py).

C2 `smooth_normals`: the processor's half of `body.surface`: shading normals made again from the welded surface (area
and angle weighted), split only where faces meet at more than CREASE_DEG or at a material's border; the mesh itself,
its UVs, weights and every motion untouched. A body that arrives already smooth is measured and left alone. The
Blender half (an even mesh at the tier's budget with the full model's relief baked into a normal map) is
`blender/body_surface.py`, run by finish_test.bat.

C3 `shoulder_profile`: the neck-to-shoulder line from the front: the body's outline height every 5 mm from the neck's
side out to the shoulder joint, against the band a trapezius makes (it rises steeply off the neck and flattens toward
the shoulder: the slope's change from the inner third to the outer third must be at least SLOPE_CHANGE; a straight
cone, one slope all the way, fails), and the collar's edge lying on the body within 3 mm all the way round.
"""
from __future__ import annotations

import numpy as np

FACET_DEG = 12.0
FACET_SHARE_LIMIT = 0.08
GEOM_FACET_SHARE_LIMIT = 0.35
FACET_STEP_MM = 0.5           # build Q, Q3.3: a turn between two faces is a facet of the shape when the outline it draws
                              # steps off the smooth curve by more than this (about a pixel of the set's closest still)
CREASE_DEG = 60.0
SLOPE_CHANGE = 1.6            # the inner third's slope over the outer third's: a trapezius, not a cone


def body_prims(path) -> dict:
    """The Body mesh's primitives (bind space): positions, normals, faces, material index per face."""
    from ..geom.meshio import Glb
    g = Glb.load(path)
    nodes, meshes = g.j.get("nodes", []), g.j.get("meshes", [])
    def _base(nm):                                       # build R, R3.4: "Body.006" as Blender's exporter names it
        return str(nm or "").split(".")[0]
    node = next((n for n in nodes if "mesh" in n and (n.get("name") == "Body" or
                                                     meshes[n["mesh"]].get("name") == "Body")), None)
    if node is None:
        node = next((n for n in nodes if "mesh" in n and "_LOD" not in str(n.get("name", "")) and
                     (_base(n.get("name")) == "Body" or _base(meshes[n["mesh"]].get("name")) == "Body")), None)
    if node is None:
        raise ValueError("no Body mesh in the file")
    P, N, F, M = [], [], [], []
    base = 0
    for prim in meshes[node["mesh"]]["primitives"]:
        p = g.accessor(prim["attributes"]["POSITION"]).astype(np.float64)
        n = g.accessor(prim["attributes"]["NORMAL"]).astype(np.float64) if "NORMAL" in prim["attributes"] else None
        f = g.accessor(prim["indices"]).reshape(-1, 3).astype(np.int64)
        used = np.unique(f)
        remap = -np.ones(len(p), np.int64)
        remap[used] = np.arange(len(used)) + base
        P.append(p[used])
        N.append(n[used] if n is not None else np.zeros((len(used), 3)))
        F.append(remap[f])
        M.append(np.full(len(f), prim.get("material", -1)))
        base += len(used)
    return {"P": np.concatenate(P), "N": np.concatenate(N), "F": np.concatenate(F), "M": np.concatenate(M), "g": g,
            "node": node}


def _weld(P: np.ndarray, tol: float = 1e-5) -> np.ndarray:
    key = np.round(P / tol).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    return inv.ravel()


def facets(P: np.ndarray, N: np.ndarray, F: np.ndarray, M: np.ndarray) -> dict:
    w = _weld(P)
    Fw = w[F]
    fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    area = 0.5 * np.linalg.norm(fn, axis=1)
    fn = fn / np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-18)
    Nn = N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-18)
    e = []
    for i, j in ((0, 1), (1, 2), (2, 0)):
        a, b = Fw[:, i], Fw[:, j]
        e.append(np.stack([np.minimum(a, b), np.maximum(a, b), np.arange(len(F)), F[:, i], F[:, j]], 1))
    E = np.concatenate(e)
    order = np.lexsort((E[:, 1], E[:, 0]))
    E = E[order]
    same = (E[1:, 0] == E[:-1, 0]) & (E[1:, 1] == E[:-1, 1])
    i1 = np.nonzero(same)[0]
    fa, fb = E[i1, 2], E[i1 + 1, 2]
    hard = M[fa] != M[fb]
    # the shading normals at the shared edge's ends, each face's own corner paired by its welded end
    def ends(rows):
        lo_ = np.where(w[E[rows, 3]] == E[rows, 0], E[rows, 3], E[rows, 4])
        hi_ = np.where(w[E[rows, 3]] == E[rows, 0], E[rows, 4], E[rows, 3])
        return lo_, hi_
    alo, ahi = ends(i1)
    blo, bhi = ends(i1 + 1)
    c = np.minimum((Nn[alo] * Nn[blo]).sum(1), (Nn[ahi] * Nn[bhi]).sum(1))
    ang_shade = np.degrees(np.arccos(np.clip(c, -1, 1)))
    ang_geom = np.degrees(np.arccos(np.clip((fn[fa] * fn[fb]).sum(1), -1, 1)))
    facet_e = (ang_shade > FACET_DEG) & ~hard
    # build Q, Q3.3: the shading is smooth, so a turn in the shape shows only as a corner in an outline, and by how
    # far the outline steps off the curve there: about the faces' reach across the edge times the turn over eight. A
    # body refined to its tier's 60,000 faces (edges 4 mm) still had 43% of its area beside a turn over 12 degrees, and
    # 6% beside one that steps the outline a millimetre: the angle alone counted what no still can show
    Pw = np.zeros((int(w.max()) + 1, 3))
    Pw[w] = P
    elen = np.maximum(np.linalg.norm(Pw[E[i1, 0]] - Pw[E[i1, 1]], axis=1), 1e-12)
    reach = np.maximum(2 * area[fa] / elen, 2 * area[fb] / elen)
    step_mm = reach * np.radians(ang_geom) / 8.0 * 1000.0
    geom_all = (ang_geom > FACET_DEG) & ~hard
    geom_e = geom_all & (step_mm > FACET_STEP_MM)
    touch = np.zeros(len(F), bool)
    touch[fa[facet_e]] = touch[fb[facet_e]] = True
    gtouch = np.zeros(len(F), bool)
    gtouch[fa[geom_e]] = gtouch[fb[geom_e]] = True
    tot = max(float(area.sum()), 1e-18)
    share = float(area[touch].sum() / tot)
    gshare = float(area[gtouch].sum() / tot)
    turn_touch = np.zeros(len(F), bool)
    turn_touch[fa[geom_all]] = turn_touch[fb[geom_all]] = True
    turn_share = float(area[turn_touch].sum() / tot)
    fails = []
    if share > FACET_SHARE_LIMIT:
        fails.append(f"body surface: {share:.0%} of it is faceted in its shading (neighbouring faces' normals more than "
                     f"{FACET_DEG:g} degrees apart, limit {FACET_SHARE_LIMIT:.0%})")
    if gshare > GEOM_FACET_SHARE_LIMIT:
        fails.append(f"body surface: {gshare:.0%} of it is faceted in its shape (faces more than {FACET_DEG:g} degrees "
                     f"apart whose outline steps over {FACET_STEP_MM:g} mm, limit {GEOM_FACET_SHARE_LIMIT:.0%}): coarse "
                     "for a close-up")
    return {"shading_facet_share": round(share, 4), "geometry_facet_share": round(gshare, 4),
            "geometry_turn_share": round(turn_share, 4), "facet_step_mm": FACET_STEP_MM, "edges": int(len(i1)),
            "hard_edges": int(hard.sum()), "triangles": int(len(F)), "fails": fails, "_touch": touch}


def smooth_normals(P: np.ndarray, F: np.ndarray, M: np.ndarray, crease_deg: float = CREASE_DEG) -> np.ndarray:
    """Per vertex (as stored, split vertices kept): the area-weighted average of the welded neighbourhood's face
    normals, only over faces of the same material within crease_deg of the vertex's own face."""
    w = _weld(P)
    fn = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    fu = fn / np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-18)
    nw = int(w.max()) + 1
    nmat = int(M.max()) + 2
    # one accumulator per welded position and material
    key = w[F] * nmat + (M[:, None] + 1)
    acc = {}
    flat_key = key.ravel()
    uk, inv = np.unique(flat_key, return_inverse=True)
    S = np.zeros((len(uk), 3))
    np.add.at(S, inv, np.repeat(fn, 3, axis=0))
    Sn = S / np.maximum(np.linalg.norm(S, axis=1, keepdims=True), 1e-18)
    out = np.zeros_like(P)
    cnt = np.zeros(len(P))
    corner_n = Sn[inv].reshape(-1, 3, 3)
    # where the smoothed normal leans past the crease from the face's own, the face's own is kept at that corner
    own = np.repeat(fu[:, None, :], 3, axis=1)
    keep_smooth = (corner_n * own).sum(2) > np.cos(np.radians(crease_deg))
    use = np.where(keep_smooth[..., None], corner_n, own)
    np.add.at(out, F.ravel(), use.reshape(-1, 3))
    np.add.at(cnt, F.ravel(), 1)
    out = out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-18)
    del acc, nw
    return out


def taubin(P: np.ndarray, F: np.ndarray, keep: np.ndarray, rounds: int = 10, lam: float = 0.5, mu: float = -0.53) -> np.ndarray:
    """Taubin's smoothing without shrinking (1995) on the welded surface: each round a step toward the neighbours'
    mean (lam) and one back (mu). Vertices in `keep` (template parts: the hands) do not move; split copies move
    together."""
    from scipy import sparse
    w = _weld(P)
    n = int(w.max()) + 1
    X = np.zeros((n, 3))
    X[w] = P
    kw = np.zeros(n, bool)
    kw[w[keep]] = True
    Fw = w[F]
    I = np.concatenate([Fw[:, 0], Fw[:, 1], Fw[:, 2], Fw[:, 1], Fw[:, 2], Fw[:, 0]])
    J = np.concatenate([Fw[:, 1], Fw[:, 2], Fw[:, 0], Fw[:, 0], Fw[:, 1], Fw[:, 2]])
    A = sparse.coo_matrix((np.ones(len(I)), (I, J)), shape=(n, n)).tocsr()
    A.data[:] = 1.0
    deg = np.asarray(A.sum(1)).ravel()
    Dinv = sparse.diags(1.0 / np.maximum(deg, 1))
    Wm = Dinv @ A
    move = (~kw)[:, None].astype(float)
    for _ in range(rounds):
        X = X + lam * (Wm @ X - X) * move
        X = X + mu * (Wm @ X - X) * move
    return X[w]


def write_surface(src, dst, P_new: np.ndarray | None, N_new: np.ndarray, info: dict) -> None:
    """The Body mesh's positions (when given) and normals replaced, its primitives' own order, all else as it was."""
    write_normals(src, dst, N_new, info, P_new)


def write_normals(src, dst, N_new: np.ndarray, info: dict, P_new: np.ndarray | None = None) -> None:
    """The Body mesh's normals replaced (its primitives' own order), everything else as it was."""
    from ..geom.meshio import Glb
    g = info["g"]
    node = info["node"]
    mesh = g.j["meshes"][node["mesh"]]
    base = 0
    for prim in mesh["primitives"]:
        p = g.accessor(prim["attributes"]["POSITION"])
        f = g.accessor(prim["indices"]).reshape(-1, 3)
        used = np.unique(f)
        n_full = np.zeros((len(p), 3), np.float32)
        old = g.accessor(prim["attributes"]["NORMAL"]) if "NORMAL" in prim["attributes"] else None
        if old is not None:
            n_full[:] = old
        n_full[used] = N_new[base:base + len(used)]
        if P_new is not None:
            p_full = np.asarray(p, np.float32).copy()
            p_full[used] = P_new[base:base + len(used)]
            prim["attributes"]["POSITION"] = g.add_accessor(p_full, "VEC3", minmax=True)
        base += len(used)
        prim["attributes"]["NORMAL"] = g.add_accessor(n_full.astype(np.float32), "VEC3")
    g.save(dst)


def shoulder_profile(P: np.ndarray, neck_x: float, shoulder_x: float, neck_y: float, front_z_max: float | None = None,
                     step: float = 0.005) -> dict:
    """The outline's top from the neck's side out to the shoulder joint (one side), from the front: for each x the
    highest body point within the shoulders' depth. Judged: the slope's change from the inner third to the outer."""
    xs = np.arange(neck_x, shoulder_x, step if shoulder_x > neck_x else -step)
    top = []
    for x in xs:
        sel = (np.abs(P[:, 0] - x) < step) & (P[:, 1] < neck_y + 0.06)
        if front_z_max is not None:
            sel &= P[:, 2] < front_z_max
        top.append(float(P[sel, 1].max()) if sel.any() else np.nan)
    top = np.asarray(top)
    ok = np.isfinite(top)
    if ok.sum() < 6:
        return {"measured": False}
    x, y = np.abs(xs[ok] - neck_x), top[ok]
    k = len(x) // 3
    s_in = abs(np.polyfit(x[:k + 1], y[:k + 1], 1)[0]) if k >= 2 else 0.0
    s_out = abs(np.polyfit(x[-(k + 1):], y[-(k + 1):], 1)[0]) if k >= 2 else 0.0
    ratio = s_in / max(s_out, 1e-6)
    fails = [] if ratio >= SLOPE_CHANGE else [
        f"shoulders: the line from the neck to the shoulder is one slope (inner {s_in:.2f}, outer {s_out:.2f}: "
        f"a cone, not a trapezius; their ratio {ratio:.2f} under {SLOPE_CHANGE})"]
    return {"measured": True, "slope_inner": round(float(s_in), 3), "slope_outer": round(float(s_out), 3),
            "ratio": round(float(ratio), 3), "fails": fails, "profile_m": [[round(float(a), 4), round(float(b), 4)]
                                                                           for a, b in zip(x, y)]}


# ------------------------------------------------------------------------------------------------ build F, C3: the yoke
FLARE_MAX = 0.75        # where the neck's cross-section first reaches YOKE_WIDTH_M wide on its way down to the shoulders,
YOKE_WIDTH_M = 0.17     # its depth over its width: a real neck flattens into the trapezius (MakeHuman's base body 0.46);
                        # a funnel stays round (the first subject's joined figure: 1.04)
FLARE_RADIUS = 0.12     # the slices are taken within this of the neck's axis (metres)


def mesh_base_name(name) -> str:
    """A mesh's or node's name without Blender's numbered suffix (Body.001 is Body)."""
    import re
    return re.sub(r"\.\d+$", "", str(name or ""))


def named_positions(g, names=("Body", "Head")) -> np.ndarray:
    """Every position of the named meshes (bind space), together: the yoke a join lays belongs to the head's mesh."""
    nodes, meshes = g.j.get("nodes", []), g.j.get("meshes", [])
    out = []
    for n in nodes:
        if "mesh" not in n:
            continue
        # build P: a node Blender has renamed (Body.001 after a join) is still the body: the node's and the mesh's
        # names are both read, a ".001" taken off (the yoke went unmeasured on the joined figure, so body.yoke left it)
        if not ({mesh_base_name(n.get("name")), mesh_base_name(meshes[n["mesh"]].get("name"))} & set(names)):
            continue
        for prim in meshes[n["mesh"]]["primitives"]:
            out.append(g.accessor(prim["attributes"]["POSITION"]).astype(np.float64))
    return np.concatenate(out) if out else np.zeros((0, 3))


def yoke_flare(P: np.ndarray, neck: np.ndarray, shoulder_y: float, rows: int = 10, top_y: float | None = None) -> dict:
    """Build F, C3: the funnel the stills showed at the yoke, which the outline's slope did not see. Horizontal slices
    from high on the neck down to the shoulders' joints, within FLARE_RADIUS of the neck's axis: each slice's width (left
    to right) and depth (front to back). Where the section first reaches YOKE_WIDTH_M wide, a neck flattening into the
    trapezius is shallow; a funnel is as deep as it is wide."""
    hs = np.linspace(float(top_y if top_y is not None else neck[1] + 0.06), float(shoulder_y) - 0.01, rows)
    rad = np.hypot(P[:, 0] - neck[0], P[:, 2] - neck[2])
    got = []
    for h in hs:
        sel = (np.abs(P[:, 1] - h) < 0.004) & (rad < FLARE_RADIUS)
        if sel.sum() < 20:
            continue
        x, z = P[sel, 0], P[sel, 2]
        got.append((float(h), float(np.percentile(x, 97) - np.percentile(x, 3)),
                    float(np.percentile(z, 97) - np.percentile(z, 3))))
    if len(got) < 4:
        return {"measured": False}
    G = np.asarray(got)
    wide = np.nonzero(G[:, 1] >= YOKE_WIDTH_M)[0]
    if not len(wide):
        return {"measured": False, "why": f"no slice reaches {YOKE_WIDTH_M} m wide above the shoulders",
                "slices_m": np.round(G, 4).tolist()}
    i = int(wide[0])
    ratio = float(G[i, 2] / G[i, 1])
    fails = [] if ratio <= FLARE_MAX else [
        f"shoulders: the yoke is a funnel (where the neck widens to {G[i, 1]:.2f} m it is still {G[i, 2]:.2f} m deep: "
        f"depth over width {ratio:.2f}; a trapezius flattens, limit {FLARE_MAX})"]
    return {"measured": True, "flare": round(ratio, 3), "at_y_m": round(float(G[i, 0]), 4), "fails": fails,
            "slices_m": [[round(a, 4), round(b, 4), round(c, 4)] for a, b, c in got]}


YOKE_TARGET = 0.62      # build F, C3: the depth over width the yoke is brought to where it is widest above the shoulders
                        # (between MakeHuman's base body, 0.46, and the limit, 0.75)


def flatten_yoke(meshes: dict, neck: np.ndarray, shoulder_y: float, top_y: float) -> dict:
    """Build F, C3: the funnel at the yoke flattened toward a trapezius. meshes: {name: P (n, 3) bind space} of every
    mesh that has the neck and shoulders (Body, Head, their levels). Slices measured on all of them together; where a
    slice is deeper than YOKE_TARGET of its width (blending in from nothing at top_y to all of it where the section is
    YOKE_WIDTH_M wide), its points are drawn toward the slice's own middle front to back, the same for every mesh, so
    nothing that lay outside another comes through it; points further than FLARE_RADIUS from the neck's axis fade out
    over 4 cm. Returns {name: new P} and what was done."""
    allP = np.concatenate(list(meshes.values()))
    hs = np.linspace(top_y, shoulder_y - 0.01, 14)
    rad_all = np.hypot(allP[:, 0] - neck[0], allP[:, 2] - neck[2])
    rows = []
    for h in hs:
        sel = (np.abs(allP[:, 1] - h) < 0.004) & (rad_all < FLARE_RADIUS)
        if sel.sum() < 20:
            continue
        x, z = allP[sel, 0], allP[sel, 2]
        w = float(np.percentile(x, 97) - np.percentile(x, 3))
        dz = float(np.percentile(z, 97) - np.percentile(z, 3))
        zc = float((np.percentile(z, 97) + np.percentile(z, 3)) / 2)
        rows.append((float(h), w, dz, zc))
    if len(rows) < 4:
        return {"moved": 0, "why": "too few slices", "meshes": meshes}
    R = np.asarray(rows)                                    # height, width, depth, middle z (top first)
    wide = np.nonzero(R[:, 1] >= YOKE_WIDTH_M)[0]
    h_wide = float(R[wide[0], 0]) if len(wide) else float(R[-1, 0])
    # the scale per slice: (target depth / its depth), never over 1, ramped in from top_y to h_wide
    # whole a quarter of the way above the first wide slice: the measure's slices fall between these
    ramp = np.clip((top_y - R[:, 0]) / max(0.75 * (top_y - h_wide), 1e-6), 0, 1)
    scale = np.minimum(1.0, (YOKE_TARGET * R[:, 1]) / np.maximum(R[:, 2], 1e-6))
    # below the first wide slice the section soon becomes the chest and back, not the yoke: the wide slice's own scale
    # kept for 1 cm, then eased back to nothing over 1.5 cm (the first subject's chest was otherwise drawn to 43%)
    at_wide = float(scale[R[:, 0] >= h_wide - 1e-9][-1]) if (R[:, 0] >= h_wide - 1e-9).any() else 1.0
    under = R[:, 0] < h_wide
    scale[under] = 1.0 - (1.0 - at_wide) * np.clip(1 - (h_wide - 0.01 - R[under, 0]) / 0.015, 0, 1)
    scale = 1.0 - ramp * (1.0 - scale)
    order = np.argsort(R[:, 0])
    out, moved = {}, 0
    for name, P in meshes.items():
        Q = P.copy()
        inside = (P[:, 1] <= top_y) & (P[:, 1] >= h_wide - 0.03)
        if inside.any():
            hv = P[inside, 1]
            s_ = np.interp(hv, R[order, 0], scale[order])
            zc = np.interp(hv, R[order, 0], R[order, 3])
            rad = np.hypot(P[inside, 0] - neck[0], P[inside, 2] - neck[2])
            fade = np.clip(1 - (rad - FLARE_RADIUS) / 0.04, 0, 1)
            below = np.clip((hv - (h_wide - 0.03)) / 0.005, 0, 1)          # nothing under the eased band
            f = 1 - fade * below * (1 - s_)
            Q[inside, 2] = zc + (P[inside, 2] - zc) * f
            moved += int((np.abs(Q[inside, 2] - P[inside, 2]) > 1e-5).sum())
        out[name] = Q
    return {"moved": moved, "meshes": out, "slices": np.round(R, 4).tolist(), "scale_min": round(float(scale.min()), 3)}
