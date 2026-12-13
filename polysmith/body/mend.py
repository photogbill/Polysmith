"""Build R, block R3 (docs/BUILD_REFINE.md): the present body mended where a join leaves it, on the processor, every
step measured before and after (look_body.py). Run by body.mend (ops_body_mend.py), after body.join_head and body.yoke.

R3.7  worn pieces: geometry that sticks out of the body (takein.sticking_out) at the belt's height, in the clothing's
      colour and compact, is a worn piece (a pouch, a sheath): it is made rigid on the bone it hangs from and marked on
      the asset, so the flap measure leaves it out. Anything else that sticks out stays a flap.
R3.3  what is left of the body's own hair after the join is taken off whole: its faces are laid onto the body as a
      membrane spanning the edge where they meet the clothing (positions relaxed with that edge held: a flap folds flat
      onto the line it hangs from, a patch on the back becomes the back's own surface), coloured from the clothing beside
      (each face from the nearest clothing texel, so no hair colour is left), weighted as the nearest clothing.
R3.4  torn edges at the armpits and chest (holes the join's cut left) are closed: every open loop shorter than
      HOLE_MAX_M that is not inside the head's neck nor the collar's rim, filled from its middle, coloured and weighted
      from its own edge.
R3.2  the collar piece (the join's yoke) laid on the body: its lower rim brought onto the body's surface below it (half
      a millimetre out), the rest of it following smoothly up to the neck; it wears the clothing's own picture (each
      face from the clothing where its column lands) and a copy of that clothing's material named *_collar (so the gate
      finds it, and body.roughness gives it the clothing's own shine).
"""
from __future__ import annotations

import numpy as np

from . import look_body as lb

HOLE_MAX_M = 0.60
RIM_OUT_M = 0.0005
ACC_BAND_BELOW_HIPS_M = 0.18
ACC_MAX_EXTENT_M = 0.35


# ------------------------------------------------------------------------------------------------ the Body's arrays
def merge(prims: list, mesh: str = "Body") -> tuple[dict, list, list]:
    """The named mesh's primitives as one set of arrays (vertices in the primitives' own order) and the rest."""
    keep, rest, offs = [], [], []
    base = 0
    for p in prims:
        if (p.get("mesh") or "Body") == mesh:
            keep.append(p)
            offs.append(base)
        else:
            rest.append(p)
        base += len(p["P"])
    if not keep:
        raise ValueError(f"no {mesh} mesh")
    P = np.concatenate([np.asarray(p["P"], float) for p in keep])
    N = np.concatenate([np.asarray(p["N"] if p.get("N") is not None else np.zeros((len(p["P"]), 3)), float)
                        for p in keep])
    UV = np.concatenate([np.asarray(p["UV"] if p.get("UV") is not None else np.zeros((len(p["P"]), 2)), float)
                         for p in keep])
    J = np.concatenate([np.asarray(p["J"]) for p in keep])
    W = np.concatenate([np.asarray(p["W"], float) for p in keep])
    F, fm, b = [], [], 0
    for p in keep:
        F.append(np.asarray(p["F"], np.int64) + b)
        fm.append(np.full(len(p["F"]), -1 if p.get("material") is None else int(p["material"])))
        b += len(p["P"])
    # where each merged vertex sits in the whole Skinned order (for measures taken on the Skinned)
    whole = np.concatenate([np.arange(o, o + len(p["P"])) for o, p in zip(offs, keep)])
    return {"P": P, "N": N, "UV": UV, "J": J, "W": W, "F": np.concatenate(F), "fm": np.concatenate(fm),
            "whole": whole, "mesh": mesh}, rest, keep


def split(B: dict) -> list:
    """Back into one primitive per material (each primitive's own vertices)."""
    out = []
    for m in np.unique(B["fm"]):
        Fm = B["F"][B["fm"] == m]
        u = np.unique(Fm)
        re = -np.ones(len(B["P"]), np.int64)
        re[u] = np.arange(len(u))
        out.append({"mesh": B["mesh"], "P": B["P"][u], "N": B["N"][u], "UV": B["UV"][u], "J": B["J"][u],
                    "W": B["W"][u], "F": re[Fm], "material": None if m < 0 else int(m), "targets": None})
    return out


def _append(B: dict, P, N, UV, J, W) -> np.ndarray:
    n0 = len(B["P"])
    B["P"] = np.vstack([B["P"], P])
    B["N"] = np.vstack([B["N"], N])
    B["UV"] = np.vstack([B["UV"], UV])
    B["J"] = np.vstack([B["J"], J])
    B["W"] = np.vstack([B["W"], W])
    return np.arange(n0, n0 + len(P))


def _unweld_faces(B: dict, sel: np.ndarray) -> None:
    """The selected faces get vertices of their own (so each can carry its own picture coordinates)."""
    idx = np.nonzero(sel)[0]
    if not len(idx):
        return
    V = B["F"][idx].ravel()
    new = _append(B, B["P"][V], B["N"][V], B["UV"][V], B["J"][V], B["W"][V])
    B["F"][idx] = new.reshape(-1, 3)


def _laplacian_relax(Pw: np.ndarray, Fw: np.ndarray, free: np.ndarray, rounds: int = 300) -> np.ndarray:
    """Positions of the free welded vertices relaxed (uniform Laplacian), every other vertex held: a membrane."""
    from scipy.sparse import coo_matrix, diags
    n = len(Pw)
    r = np.r_[Fw[:, 0], Fw[:, 1], Fw[:, 2], Fw[:, 1], Fw[:, 2], Fw[:, 0]]
    c = np.r_[Fw[:, 1], Fw[:, 2], Fw[:, 0], Fw[:, 0], Fw[:, 1], Fw[:, 2]]
    A = coo_matrix((np.ones(len(r)), (r, c)), shape=(n, n)).tocsr()
    A.data[:] = 1.0
    deg = np.asarray(A.sum(1)).ravel()
    M = diags(1.0 / np.maximum(deg, 1)) @ A
    X = Pw.copy()
    for _ in range(rounds):
        Y = M @ X
        X[free] = Y[free]
    return X


def _weld_view(B: dict, tol: float = 1e-4):
    w = lb.weld(B["P"], tol)
    Pw = np.zeros((int(w.max()) + 1, 3))
    Pw[w] = B["P"]
    return w, Pw


# ------------------------------------------------------------------------------------------------ R3.7
def worn_pieces(s, B: dict, hair_rgb, say) -> list:
    """Sticking-out geometry at the belt's height, not in the hair's colour, compact: a worn piece. Made rigid on the
    bone its base hangs from; returned as marks {centre, radius_m, bone, vertices}."""
    from . import takein as ti
    so = ti.sticking_out(s)
    flag = so["flag"]
    names = s.bone_names()
    jp = s.joint_positions()
    B_ = lambda short: next((n for n in names if n.endswith(short)), None)  # noqa: E731
    hips_y = float(jp[B_("Hips")][1])
    sp2 = B_("Spine2")
    top_y = float(jp[sp2][1]) if sp2 else hips_y + 0.3
    pos = {int(k): i for i, k in enumerate(B["whole"])}
    fl = np.array([pos[i] for i in np.nonzero(flag)[0] if i in pos], int)
    marks = []
    if not len(fl):
        return marks
    # cluster the flagged vertices by distance (5 cm)
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree
    Q = B["P"][fl]
    pairs = cKDTree(Q).query_pairs(0.05, output_type="ndarray")
    from scipy.sparse import coo_matrix
    A = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])) if len(pairs) else ([], ([], [])),
                   shape=(len(Q), len(Q)))
    _, lab_ = connected_components(A, directed=False)
    dom = np.array([names[j] for j in B["J"][np.arange(len(B["J"])), B["W"].argmax(1)]], dtype=object)
    for c in np.unique(lab_):
        v = fl[lab_ == c]
        X = B["P"][v]
        ctr = X.mean(0)
        ext = float(np.ptp(X, 0).max())
        why = []
        if not (hips_y - ACC_BAND_BELOW_HIPS_M <= ctr[1] <= top_y):
            why.append("not at the belt's height")
        if ext > ACC_MAX_EXTENT_M:
            why.append(f"too large ({ext:.2f} m)")
        if hair_rgb is not None:
            col = _vertex_colours(B, s, v)
            from . import takein as ti2
            if ti2.colour_like(col / 255.0, np.asarray(hair_rgb, float) / 255.0).mean() > 0.5:
                why.append("in the hair's colour")
        if why:
            say(f"body.mend: something sticks out at {np.round(ctr, 3).tolist()} ({len(v)} vertices): a flap, not "
                f"a worn piece ({'; '.join(why)})")
            continue
        # its base: the piece and everything within 4 cm of it; rigid on the bone most of the base hangs from
        d, _ = cKDTree(X).query(B["P"])
        region = np.nonzero(d < 0.04)[0]
        base = region[~np.isin(region, v)]
        bones, cnt = np.unique(dom[base if len(base) else region], return_counts=True)
        bone = str(bones[cnt.argmax()])
        bi = names.index(bone)
        B["J"][region] = [bi, 0, 0, 0]
        B["W"][region] = [1.0, 0.0, 0.0, 0.0]
        r = float(np.linalg.norm(B["P"][region] - ctr, axis=1).max()) + 0.01
        marks.append({"centre": np.round(ctr, 4).tolist(), "radius_m": round(r, 3), "bone": bone,
                      "vertices": int(len(region)), "sticking_out": int(len(v)), "extent_m": round(ext, 3)})
        say(f"body.mend: a worn piece at {np.round(ctr, 3).tolist()} ({len(v)} vertices stick out, {ext:.2f} m): "
            f"made rigid on {bone.split(':')[-1]} ({len(region)} vertices) and marked")
    return marks


def _vertex_colours(B, s, v):
    texs = _textures(s)
    out = []
    fm_v = {}
    for fi, tri in enumerate(B["F"]):
        for x in tri:
            fm_v.setdefault(int(x), B["fm"][fi])
    for x in v:
        m = fm_v.get(int(x), -1)
        img = texs[m] if 0 <= m < len(texs) else None
        if img is None:
            out.append([128, 128, 128])
            continue
        out.append(lb._sample(img, B["UV"][x][None])[0])
    return np.asarray(out, float)


def _textures(s):
    if getattr(s, "_texs", None) is None:
        t = []
        for m in s.g.j.get("materials", []):
            try:
                im = s.g.texture_image(m, "baseColorTexture")
                t.append(None if im is None else np.asarray(im.convert("RGB")))
            except Exception:  # noqa: BLE001
                t.append(None)
        s._texs = t
    return s._texs


def face_colours(B: dict, s) -> np.ndarray:
    texs = _textures(s)
    C = np.full((len(B["F"]), 3), 128.0)
    uv = B["UV"][B["F"]].mean(1)
    for m in np.unique(B["fm"]):
        if m < 0 or m >= len(texs) or texs[m] is None:
            continue
        sel = B["fm"] == m
        C[sel] = lb._sample(texs[m], uv[sel])
    return C


# ------------------------------------------------------------------------------------------------ R3.3
GROW_BELOW_M = 0.15


def grow_hair(B: dict, C: np.ndarray, seed: np.ndarray, allowed: np.ndarray) -> np.ndarray:
    """The hair's own faces: from those in the take-in's hair colour, grown across neighbouring faces that are not the
    clothing's dark and not skin (a dyed hair's lighter ends: lavender, grey, white), no lower than GROW_BELOW_M under
    the lowest seed. The stills showed the first subject's ends left as flaps when only the root colour was taken."""
    from collections import deque
    w = lb.weld(B["P"])
    Fw = w[B["F"]]
    vf = {}
    for fi, tri in enumerate(Fw):
        for v in tri:
            vf.setdefault(int(v), []).append(fi)
    cen = B["P"][B["F"]].mean(1)
    lo = float(np.percentile(cen[seed, 1], 2)) - GROW_BELOW_M
    r, g, b = C[:, 0], C[:, 1], C[:, 2]
    dark = C.max(1) < 58
    warm_skin = (r - b > 30) & (r > 120)
    # pieces of the hair's ends not joined to the rest (shards left at the armpits): blue or purple, or pale and grey,
    # behind the body's front (the chest's light pieces are clothing), at the hair's height
    z_mid = float(np.median(cen[:, 2]))
    bluish = (b > r + 6) & (b > g + 4)
    # pale and grey ends (lavender to white), behind the body's front (the chest's light plate is in front)
    pale = (C.min(1) > 70) & (np.ptp(C, axis=1) < 45) & (C[:, 2] >= C[:, 0] - 14) & (cen[:, 2] < z_mid + 0.04)
    loose = allowed & (bluish | pale) & ~warm_skin & (cen[:, 1] >= lo) & \
        (cen[:, 1] <= float(cen[seed, 1].max()) + 0.02)
    # growth only into the hair's own colours (a first version grew into anything not dark and took the chest's plate)
    can = allowed & ~dark & ~warm_skin & (cen[:, 1] >= lo) & (bluish | pale)
    out = seed | loose
    q = deque(np.nonzero(out)[0].tolist())
    while q:
        fi = q.popleft()
        for v in Fw[fi]:
            for fj in vf[int(v)]:
                if not out[fj] and can[fj]:
                    out[fj] = True
                    q.append(fj)
    return out


def hair_off(B: dict, s, hair_rgb, hands_m: set, say) -> dict:
    """The body's own hair left after the join, laid flat as a membrane and coloured from the clothing beside."""
    from scipy.spatial import cKDTree
    from . import takein as ti
    if hair_rgb is None:
        return {"faces": 0, "why": "no hair colour from the take-in"}
    C = face_colours(B, s)
    not_hands = ~np.isin(B["fm"], list(hands_m))
    seed = ti.colour_like(C / 255.0, np.asarray(hair_rgb, float) / 255.0) & not_hands
    if not seed.any():
        return {"faces": 0}
    hair = grow_hair(B, C, seed & not_hands, not_hands)
    w, Pw = _weld_view(B)
    Fw = w[B["F"]]
    in_hair = np.zeros(len(Pw), bool)
    in_hair[Fw[hair].ravel()] = True
    in_other = np.zeros(len(Pw), bool)
    in_other[Fw[~hair].ravel()] = True
    free = in_hair & ~in_other
    held = in_hair & in_other
    if not held.any():
        # a piece of hair on its own (not joined to the clothing): it is nothing but hair, laid into nothing
        say("body.mend: the hair left is not joined to the body; its faces are dropped")
        B["F"] = B["F"][~hair]
        B["fm"] = B["fm"][~hair]
        return {"faces": int(hair.sum()), "dropped": True}
    before = Pw[free].copy()
    X = _laplacian_relax(Pw, Fw, free, rounds=400)
    moved = np.linalg.norm(X[free] - before, axis=1)
    B["P"] = X[w]
    # weights: each moved vertex as the nearest clothing vertex (not hair)
    cloth_v = np.unique(B["F"][~hair])
    t = cKDTree(B["P"][cloth_v])
    mv = np.nonzero(free[w])[0]
    _, k = t.query(B["P"][mv])
    B["J"][mv] = B["J"][cloth_v[k]]
    B["W"][mv] = B["W"][cloth_v[k]]
    B["N"][mv] = B["N"][cloth_v[k]]
    # colour: each hair face takes the clothing texel nearest its middle
    _unweld_faces(B, hair)
    cen = B["P"][B["F"][hair]].mean(1)
    # the colour comes from the clothing's own dark (not the chest's plate or its emblem beside it)
    dark_f = (~hair) & (C.max(1) < 70) & ~np.isin(B["fm"], list(hands_m))
    cloth_f = np.nonzero(dark_f if dark_f.sum() > 100 else ~hair)[0]
    tf = cKDTree(B["P"][B["F"][cloth_f]].mean(1))
    _, kf = tf.query(cen)
    src = cloth_f[kf]
    B["UV"][B["F"][hair]] = B["UV"][B["F"][src]].mean(1)[:, None, :]
    B["fm"][hair] = B["fm"][src]
    out = {"faces": int(hair.sum()), "vertices_laid": int(free.sum()), "held_at_the_edge": int(held.sum()),
           "moved_mm": {"median": round(float(np.median(moved) * 1000), 1), "max": round(float(moved.max() * 1000), 1)}}
    say(f"body.mend: the body's own hair left over: {out['faces']} faces laid flat onto the clothing "
        f"({out['vertices_laid']} vertices moved, median {out['moved_mm']['median']} mm, most {out['moved_mm']['max']} mm),"
        f" coloured and weighted from the clothing beside")
    return out


# ------------------------------------------------------------------------------------------------ R3.4
def close_holes(B: dict, head_floor_y: float | None, collar_f: np.ndarray, say) -> dict:
    """Open loops shorter than HOLE_MAX_M, not inside the head's neck and not the collar's own edges: filled from the
    middle. Each new face takes the colour and material of the face along its edge; the middle point the loop's
    average weights."""
    from . import glbedit
    loops, w, Pw = lb.boundary_loops(B["P"], B["F"])
    collar_v = np.zeros(len(Pw), bool)
    collar_v[w[B["F"][collar_f]].ravel()] = True
    # the face along each boundary edge (welded edge -> a face and its own vertex ids)
    Fw = w[B["F"]]
    edge_face = {}
    for fi in range(len(Fw)):
        a, b_, c = Fw[fi]
        for e, raw in (((a, b_), (0, 1)), ((b_, c), (1, 2)), ((c, a), (2, 0))):
            edge_face.setdefault(tuple(sorted(e)), []).append((fi, raw))
    filled, skipped = [], []
    newF, newfm = [], []
    for lp in loops:
        if head_floor_y is not None and lp["P"][:, 1].min() > head_floor_y:
            skipped.append({"centre_m": np.round(lp["centre"], 3).tolist(), "why": "inside the head's neck"})
            continue
        if collar_v[lp["ids"]].mean() > 0.5:
            skipped.append({"centre_m": np.round(lp["centre"], 3).tolist(), "why": "the collar's own edge"})
            continue
        if lp["length_m"] > HOLE_MAX_M:
            skipped.append({"centre_m": np.round(lp["centre"], 3).tolist(), "length_m": round(lp["length_m"], 3),
                            "why": f"longer than {HOLE_MAX_M} m (a cut, not a hole)"})
            continue
        # ordered edges with their face's own vertex ids, oriented as the face has them
        tris = []
        for a, b_ in lp["edges"]:
            fi, _ = edge_face[tuple(sorted((int(a), int(b_))))][0]
            tri = B["F"][fi]
            tw = Fw[fi]
            # the face's own order of a then b; the fill runs the other way round
            ia = int(np.nonzero(tw == a)[0][0])
            ib = int(np.nonzero(tw == b_)[0][0])
            va, vb = tri[ia], tri[ib]
            if (ia + 1) % 3 == ib:
                tris.append((vb, va, fi))
            else:
                tris.append((va, vb, fi))
        ids = np.unique(np.array([[x, y] for x, y, _ in tris]).ravel())
        ctr = B["P"][ids].mean(0)
        # the middle pulled a little toward the surface's bulge: the loop's own normal
        Wd = np.zeros((len(ids), int(B["J"].max()) + 1))
        for k, v in enumerate(ids):
            Wd[k, B["J"][v]] += B["W"][v]
        J4, W4 = glbedit.dense_to_j4(Wd.mean(0)[None], np.arange(Wd.shape[1]))
        nrm = B["N"][ids].mean(0)
        nrm = nrm / max(np.linalg.norm(nrm), 1e-9)
        for x, y, fi in tris:
            # each new face gets vertices of its own (its colour from the face along its edge)
            uv = B["UV"][B["F"][fi]].mean(0)
            Pn = np.vstack([B["P"][x], B["P"][y], ctr])
            Jn = np.vstack([B["J"][x], B["J"][y], J4[0]])
            Wn = np.vstack([B["W"][x], B["W"][y], W4[0]])
            ix = _append(B, Pn, np.tile(nrm, (3, 1)), np.tile(uv, (3, 1)), Jn, Wn)
            newF.append(ix)
            newfm.append(B["fm"][fi])
        filled.append({"centre_m": np.round(lp["centre"], 3).tolist(), "length_m": round(lp["length_m"], 3),
                       "faces": len(tris)})
    if newF:
        B["F"] = np.vstack([B["F"], np.array(newF)])
        B["fm"] = np.r_[B["fm"], np.array(newfm)]
    say(f"body.mend: {len(filled)} holes closed ({sum(f['faces'] for f in filled)} faces); "
        f"{len(skipped)} open loops left as they are: "
        + "; ".join(f"{x['centre_m']} {x['why']}" for x in skipped[:6]))
    return {"filled": filled, "left": skipped}


# ------------------------------------------------------------------------------------------------ R3.2
def _onto_segments(X: np.ndarray, A: np.ndarray, Bp: np.ndarray) -> np.ndarray:
    """Each point onto its nearest point of the segments A->B."""
    out = np.empty_like(X)
    AB = Bp - A
    L2 = np.maximum((AB ** 2).sum(1), 1e-18)
    for s0 in range(0, len(X), 256):
        x = X[s0:s0 + 256]
        t = np.clip(((x[:, None, :] - A[None]) * AB[None]).sum(-1) / L2[None], 0, 1)
        Q = A[None] + t[..., None] * AB[None]
        k = ((Q - x[:, None, :]) ** 2).sum(-1).argmin(1)
        out[s0:s0 + 256] = Q[np.arange(len(x)), k]
    return out


def _order(edges: np.ndarray, n: int):
    """A closed loop's points in order round it (None if it is not one simple loop)."""
    nb = [[] for _ in range(n)]
    for a, b in edges:
        nb[a].append(b)
        nb[b].append(a)
    if any(len(x) != 2 for x in nb):
        return None
    out, prev, cur = [0], -1, 0
    while True:
        nxt = nb[cur][0] if nb[cur][0] != prev else nb[cur][1]
        if nxt == 0:
            break
        out.append(nxt)
        prev, cur = cur, nxt
        if len(out) > n:
            return None
    return np.array(out) if len(out) == n else None


def _bridge(A: np.ndarray, Bq: np.ndarray) -> list:
    """Faces joining two closed loops (point lists in order): the same way round, started at the nearest pair, then
    marching on whichever side's next step is shorter. Each face: (kinds, three indices into A or Bq), kinds a string
    of 'r' (A) and 'c' (Bq)."""
    def turn(X):
        c = X.mean(0)
        return float(np.cross(X - c, np.roll(X, -1, 0) - c)[:, 1].sum())
    nb_ = len(Bq)
    order = np.arange(nb_)
    if turn(A) * turn(Bq) < 0:
        order = order[::-1]
    Bo = Bq[order]
    j0 = int(np.linalg.norm(Bo - A[0], axis=1).argmin())
    i, j, faces = 0, 0, []
    na = len(A)
    while i < na or j < nb_:
        a0, a1 = i % na, (i + 1) % na
        b0, b1 = (j0 + j) % nb_, (j0 + j + 1) % nb_
        step_a = np.linalg.norm(A[a1] - Bo[b0]) if i < na else np.inf
        step_b = np.linalg.norm(Bo[b1] - A[a0]) if j < nb_ else np.inf
        if step_a <= step_b:
            faces.append(("rrc", a0, a1, int(order[b0])))
            i += 1
        else:
            faces.append(("rcc", a0, int(order[b1]), int(order[b0])))
            j += 1
    return faces


def lay_collar(B: dict, collar_f: np.ndarray, mats: list, say) -> dict:
    """The collar's rim onto the body's surface below it, the rest following up to the neck; the clothing's picture
    and a *_collar copy of its material."""
    from scipy.spatial import cKDTree
    if not collar_f.any():
        return {"laid": False, "why": "no collar piece"}
    loops, w, Pw = lb.boundary_loops(B["P"], B["F"][collar_f])
    if len(loops) < 1:
        return {"laid": False, "why": "the collar has no open edge"}
    rim = min(loops, key=lambda d: d["centre"][1])
    top = max(loops, key=lambda d: d["centre"][1]) if len(loops) > 1 else None
    body_f = ~collar_f
    cv = np.unique(B["F"][collar_f])
    Pts = lb._surface_points(B["P"], B["F"][body_f])
    face_of_pt = np.repeat(np.nonzero(body_f)[0], 10)
    t = cKDTree(Pts)
    # the body's cut under the collar: its longest open loop near the rim (not inside the neck, not the collar's)
    bl, bw, bPw = lb.boundary_loops(B["P"], B["F"][body_f])
    cut = None
    for lp in bl:
        if np.linalg.norm(lp["centre"] - rim["centre"]) < 0.06 and lp["length_m"] > 0.3:
            cut = lp
            break
    d, k = t.query(rim["P"])
    if cut is not None:
        # rim and cut met: each rim point onto the cut's line, then each cut point onto the rim's new line, so the two
        # edges lie on one another all the way round (no step, no gap, nothing open to see)
        seg_a, seg_b = bPw[cut["edges"][:, 0]], bPw[cut["edges"][:, 1]]
        tgt = _onto_segments(rim["P"], seg_a, seg_b)
        d = np.linalg.norm(tgt - rim["P"], axis=1)
        k = t.query(tgt)[1]
    else:
        # no cut beside it: the nearest body surface point, half a millimetre out along the way from it to the rim
        tgt = Pts[k]
        out_dir = rim["P"] - tgt
        nn = np.linalg.norm(out_dir, axis=1, keepdims=True)
        tgt = tgt + RIM_OUT_M * out_dir / np.maximum(nn, 1e-9)
    disp = np.zeros_like(Pw)
    rim_ids = rim["ids"]
    disp[rim_ids] = tgt - Pw[rim_ids]
    # the rest of the collar follows smoothly (harmonic, rim moved, top ring held)
    Fw = w[B["F"][collar_f]]
    free = np.zeros(len(Pw), bool)
    free[np.unique(Fw)] = True
    free[rim_ids] = False
    if top is not None:
        free[top["ids"]] = False
    D = _laplacian_relax(disp, Fw, free, rounds=500)
    strip = None
    ctr_ = rim["centre"]
    moved = np.linalg.norm(D, axis=1)
    cw = w[cv]
    B["P"][cv] = B["P"][cv] + D[cw]
    cut_moved = None
    if cut is not None:
        # rim and cut brought onto one line: three rounds of each onto the other's present line (the cut's points are
        # the body's vertices sitting on it, found by position)
        bv = np.unique(B["F"][body_f])
        key = {tuple(np.round(x / 1e-4).astype(np.int64)): i for i, x in enumerate(bPw[cut["ids"]])}
        cut_v = [[] for _ in range(len(cut["ids"]))]
        for v in bv:
            i = key.get(tuple(np.round(B["P"][v] / 1e-4).astype(np.int64)))
            if i is not None:
                cut_v[i].append(v)
        rim_v = [[] for _ in range(len(rim_ids))]
        rkey = {int(x): i for i, x in enumerate(rim_ids)}
        for v in cv:
            i = rkey.get(int(w[v]))
            if i is not None:
                rim_v[i].append(v)
        cutP0 = bPw[cut["ids"]].copy()
        cutP = cutP0.copy()
        rimP = np.array([B["P"][vs[0]] for vs in rim_v])
        cid = {int(x): i for i, x in enumerate(cut["ids"])}
        ce = np.array([[cid[int(a)], cid[int(b)]] for a, b in cut["edges"]])
        re_ = np.array([[rkey[int(a)], rkey[int(b)]] for a, b in rim["edges"]])
        # the cut's own zigzag (a cut by faces) smoothed along the loop first, so the rim's straighter line can lie on it
        nb = [[] for _ in range(len(cutP))]
        for a, b in ce:
            nb[a].append(b)
            nb[b].append(a)
        for _ in range(40):
            cutP = 0.5 * cutP + 0.5 * np.array([cutP[n].mean(0) if n else cutP[i] for i, n in enumerate(nb)])
        for _ in range(4):
            rimP = _onto_segments(rimP, cutP[ce[:, 0]], cutP[ce[:, 1]])
            cutP = _onto_segments(cutP, rimP[re_[:, 0]], rimP[re_[:, 1]])
        rimP = _onto_segments(rimP, cutP[ce[:, 0]], cutP[ce[:, 1]])
        for i, vs in enumerate(rim_v):
            B["P"][vs] = rimP[i]
        for i, vs in enumerate(cut_v):
            B["P"][vs] = cutP[i]
        cut_moved = np.linalg.norm(cutP - cutP0, axis=1)
        # and stitched: a strip of faces from the rim to the cut all the way round, so no slit is left between them
        ro = _order(re_, len(rimP))
        co = _order(ce, len(cutP))
        if ro is not None and co is not None:
            sf = _bridge(rimP[ro], cutP[co])
            rv = np.array([rim_v[i][0] for i in ro])
            cvv = np.array([cut_v[i][0] if cut_v[i] else -1 for i in co])
            if (cvv >= 0).all():
                tris = []
                for kind, a, b, c in sf:
                    ids = [rv[x] if t_ == "r" else cvv[x] for t_, x in ((kind[0], a), (kind[1], b), (kind[2], c))]
                    tris.append(ids)
                tris = np.array(tris, np.int64)
                # each strip face faces out as the collar's faces do
                fn = np.cross(B["P"][tris[:, 1]] - B["P"][tris[:, 0]], B["P"][tris[:, 2]] - B["P"][tris[:, 0]])
                out_ = B["P"][tris].mean(1) - rim["centre"]
                out_[:, 1] = 0.0
                flip = (fn * out_).sum(1) < 0
                tris[flip] = tris[flip][:, [0, 2, 1]]
                strip = tris
    # the clothing's picture: each collar face from the body face where its column lands (nearest rim target)
    rim_face = face_of_pt[k]
    cen = B["P"][B["F"][collar_f]].mean(1)
    ctr = rim["P"].mean(0)
    ang_rim = np.arctan2(tgt[:, 0] - ctr[0], tgt[:, 2] - ctr[2])
    ang_f = np.arctan2(cen[:, 0] - ctr[0], cen[:, 2] - ctr[2])
    j = np.abs(((ang_f[:, None] - ang_rim[None, :]) + np.pi) % (2 * np.pi) - np.pi).argmin(1)
    src = rim_face[j]
    idx = np.nonzero(collar_f)[0]
    _unweld_faces(B, collar_f)
    B["UV"][B["F"][idx]] = B["UV"][B["F"][src]].mean(1)[:, None, :]
    # the material: a *_collar copy of the clothing's own, per landing material
    made = {}
    for m in np.unique(B["fm"][src]):
        if m < 0:
            continue
        base = mats[m]
        m2 = __import__("json").loads(__import__("json").dumps(base))
        m2["name"] = f"{base.get('name') or 'material'}_collar"
        mats.append(m2)
        made[int(m)] = len(mats) - 1
    B["fm"][idx] = np.array([made.get(int(m), int(m)) for m in B["fm"][src]])
    if strip is not None and len(strip):
        # the strip wears the collar's own material and picture where it meets each rim point
        sm = np.full(len(strip), B["fm"][idx][0])
        _ = sm
        nF0 = len(B["F"])
        B["F"] = np.vstack([B["F"], strip])
        B["fm"] = np.r_[B["fm"], np.full(len(strip), int(B["fm"][idx][0]))]
        sel = np.zeros(len(B["F"]), bool)
        sel[nF0:] = True
        _unweld_faces(B, sel)
        cen_s = B["P"][B["F"][sel]].mean(1)
        tf = __import__("scipy.spatial", fromlist=["cKDTree"]).cKDTree(cen[:])
        _, kk = tf.query(cen_s)
        B["UV"][B["F"][sel]] = B["UV"][B["F"][idx[kk]]].mean(1)[:, None, :]
        B["fm"][sel] = B["fm"][idx[kk]]
    res = {"laid": True, "met_the_cut": cut is not None,
           "cut_moved_mm": None if cut_moved is None else {"median": round(float(np.median(cut_moved) * 1000), 1),
                                                         "max": round(float(cut_moved.max() * 1000), 1)},
           "stitched_faces": 0 if strip is None else int(len(strip)),
           "rim_points": int(len(rim_ids)), "rim_moved_mm": {
        "median": round(float(np.median(d) * 1000), 1), "max": round(float(d.max() * 1000), 1)},
        "collar_moved_mm_max": round(float(moved.max() * 1000), 1),
        "materials": [mats[v]["name"] for v in made.values()]}
    cm = np.zeros(len(B["F"]), bool)
    cm[idx] = True
    cm[len(cm) - (0 if strip is None else len(strip)):] = True if strip is not None else cm[len(cm):]
    res["_collar_f"] = cm
    say(f"body.mend: the collar laid on the body: its rim brought in {res['rim_moved_mm']['median']} mm (most "
        f"{res['rim_moved_mm']['max']} mm) onto the surface below; it wears {', '.join(res['materials'])}")
    return res
