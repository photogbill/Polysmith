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
CUT_FAR_M = 0.020             # a rim further than this from the body's cut (median; three times it at most) is not met to it
RIM_REACH_M = 0.012           # a rim point is brought to the body's surface only from this near
RIM_LIES_M = 0.004            # a collar's rim this near the body (median; 2.5 times it at the 90th percentile) lies on it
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
        # build Q2: what sticks out of a worn piece as a blade (thin, on stretched faces) is folded onto its root
        folded = fold_blade(B, v)
        if folded is not None:
            B["J"][folded["vertices_ids"]] = [bi, 0, 0, 0]
            B["W"][folded["vertices_ids"]] = [1.0, 0.0, 0.0, 0.0]
            marks[-1]["blade_folded"] = {k: x for k, x in folded.items() if k != "vertices_ids"}
            say(f"body.mend: the worn piece's tip was a blade ({folded['thin_mm']} mm thin, on faces "
                f"{folded['edges_over_usual']} times the usual length): folded onto its root "
                f"({folded['points_moved']} points, {folded['most_moved_mm']} mm at most)")
    return marks


BLADE_THIN_M = 0.012          # build Q2: what sticks out is a blade when it is thinner than this ...
BLADE_EDGES = 3.0             # ... and the faces that hold it are this many times the body's usual edge long
BLADE_HOPS = 2                # the blade and this many rings of points round it are laid as a membrane


def fold_blade(B: dict, v: np.ndarray) -> dict | None:
    """Build Q2: a blade a generated model grew out of a worn piece (the first subject's belt pouch: five points
    12 cm out on faces 9 cm long, 5 mm thin, a spike in every full-length still). v: the points that stick out.
    When they are thin and held by stretched faces, they and BLADE_HOPS rings of points round them are relaxed as a
    membrane between the points beyond, which are held: the blade lies down into the surface it grew from. Its faces
    stay (nothing is cut), their normals are made again. None when what sticks out is not a blade."""
    v = np.asarray(v, int)
    if len(v) < 3:
        return None
    w, Pw = _weld_view(B)
    Fw = w[B["F"]]
    tip = np.unique(w[v])
    X = Pw[tip] if len(tip) >= 3 else B["P"][v]
    sv = np.linalg.svd(X - X.mean(0), compute_uv=False)
    thin = 2.0 * float(sv[-1]) / np.sqrt(len(X))
    touch = np.isin(Fw, tip).any(1)
    if not touch.any():
        return None

    def longest(T):
        return np.max([np.linalg.norm(T[:, i] - T[:, (i + 1) % 3], axis=1) for i in range(3)], axis=0)
    usual = float(np.median(longest(Pw[Fw])))
    over = float(np.median(longest(Pw[Fw[touch]]))) / max(usual, 1e-9)
    if thin > BLADE_THIN_M or over < BLADE_EDGES:
        return None
    free = np.zeros(len(Pw), bool)
    free[tip] = True
    for _ in range(BLADE_HOPS):
        f = free[Fw].any(1)
        free[np.unique(Fw[f])] = True
    Xn = _laplacian_relax(Pw, Fw, free, rounds=400)
    ids = np.nonzero(free[w])[0]
    moved = np.linalg.norm(Xn[w[ids]] - B["P"][ids], axis=1)
    B["P"][ids] = Xn[w[ids]]
    smooth_normals(B, free[Fw].any(1))
    return {"thin_mm": round(thin * 1000, 1), "edges_over_usual": round(over, 1), "points_moved": int(len(ids)),
            "most_moved_mm": round(float(moved.max()) * 1000, 1), "vertices_ids": ids}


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


EMBLEM_FRONT_M = 0.04        # a piece this far in front of the body's middle is on its front
EMBLEM_DARK = 70             # clothing darker than this (its brightest channel) is the clothing hair lies on


def hair_pieces(B: dict, C: np.ndarray, hair: np.ndarray) -> tuple[np.ndarray, np.ndarray, dict]:
    """Build Q, Q3.1: the hair's faces piece by piece (pieces joined through a welded point). The largest is the hair.
    Of the others:

    - a piece on the body's front, joined to clothing that is mostly not dark, is not hair: it is an emblem in the
      hair's colours (a violet gem on a pale chest panel was taken for the hair's ends, relaxed into a ragged cone of
      large faces with a hole in it and painted in the clothing's black). It is left as the model made it;
    - a piece joined to nothing but itself has no edge to be held by: relaxed, it drew in to a point and stood as a
      shard with a fan of thin faces round it. Its faces are dropped.

    Returns (hair without the emblems, the faces to drop, what was found)."""
    import scipy.sparse as sp
    from scipy.sparse.csgraph import connected_components
    hair = np.asarray(hair, bool)
    drop = np.zeros(len(hair), bool)
    sel = np.nonzero(hair)[0]
    info = {"pieces": 0, "emblems": [], "loose_faces_dropped": 0}
    if len(sel) < 2:
        return hair, drop, info
    w = lb.weld(B["P"])
    Fw = w[B["F"]]
    nv = int(w.max()) + 1
    G = sp.coo_matrix((np.ones(len(sel) * 3), (np.repeat(np.arange(len(sel)), 3), Fw[sel].ravel())),
                      shape=(len(sel), nv)).tocsr()
    n, lab = connected_components(G @ G.T, directed=False)
    info["pieces"] = int(n)
    if n < 2:
        return hair, drop, info
    T = B["P"][B["F"]]
    cen = T.mean(1)
    area = 0.5 * np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
    main = int(np.argmax(np.bincount(lab, weights=area[sel], minlength=n)))
    z_mid = float(np.median(cen[:, 2]))
    in_other = np.zeros(nv, bool)
    in_other[Fw[~hair].ravel()] = True
    out = hair.copy()
    for c in range(n):
        if c == main:
            continue
        f = sel[lab == c]
        vs = np.unique(Fw[f])
        if not in_other[vs].any():
            drop[f] = True
            continue
        mark = np.zeros(nv, bool)
        mark[vs] = True
        touch = mark[Fw].any(1) & ~hair
        if float(cen[f, 2].mean()) > z_mid + EMBLEM_FRONT_M and touch.any() and \
                float((C[touch].max(1) < EMBLEM_DARK).mean()) < 0.5:
            out[f] = False
            info["emblems"].append({"faces": int(len(f)), "area_cm2": round(float(area[f].sum()) * 1e4, 1),
                                    "centre": [round(float(x), 3) for x in cen[f].mean(0)]})
    info["loose_faces_dropped"] = int(drop.sum())
    return out, drop, info


def hair_off(B: dict, s, hair_rgb, hands_m: set, say, collar_f: np.ndarray | None = None,
             mats: list | None = None) -> dict:
    """The body's own hair left after the join, laid flat as a membrane and coloured from the clothing beside.
    Build P: where the join cut the hair under the collar (behind, where the hair was the body's only surface), the
    hair's open top edge is pinned onto the collar's rim, so the membrane becomes the back's surface from the rim down
    to the clothing. Left free, that edge drew in toward the neck's axis (a free edge does under a relax): the back sank
    into a hollow and the collar's rim hung 85 mm over it."""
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
    hair, loose, pieces = hair_pieces(B, C, hair)
    if pieces["emblems"]:
        say(f"body.mend: {len(pieces['emblems'])} piece(s) in the hair's colours on the body's front are not hair "
            f"(an emblem on light clothing): left as made ({pieces['emblems']})")
    if loose.any():
        say(f"body.mend: {int(loose.sum())} hair faces joined to nothing are dropped (relaxed, they stood as shards)")
        keep = ~loose
        B["F"], B["fm"], C, hair = B["F"][keep], B["fm"][keep], C[keep], hair[keep]
        if collar_f is not None and len(collar_f) == len(keep):
            collar_f = collar_f[keep]
    if not hair.any():
        return {"faces": 0, "pieces": pieces, "_collar_f": collar_f if loose.any() else None}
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
    pinned = _pin_to_rim(B, Pw, Fw, free, collar_f) if collar_f is not None else np.zeros(len(Pw), bool)
    before = Pw[free].copy()
    X = _laplacian_relax(Pw, Fw, free & ~pinned, rounds=400)
    # build P: the relaxed membrane onto the body's own surface round it (the hair's layers had folded into shards and
    # a hollow on the back, and a flap behind the shoulder)
    hull = _onto_hull(X, Pw, free & ~pinned, in_other, pinned)
    if hull is not None:
        X = hull["X"]
    moved = np.linalg.norm(X[free] - before, axis=1)
    B["P"] = X[w]
    flipped = 0
    if hull is not None:
        # every laid face turned to face out from the body's axis: the hair's inner layers, now on the same surface as
        # its outer ones, faced in and drew as dark shards
        T = B["P"][B["F"][hair]]
        fn = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        out_ = T.mean(1) - np.array([hull["axis"][0], 0.0, hull["axis"][1]])
        out_[:, 1] = 0.0
        inward = (fn * out_).sum(1) < 0
        hi = np.nonzero(hair)[0][inward]
        B["F"][hi] = B["F"][hi][:, [0, 2, 1]]
        flipped = int(inward.sum())
    # weights: each moved vertex as the nearest clothing vertex (not hair)
    cloth_v = np.unique(B["F"][~hair])
    t = cKDTree(B["P"][cloth_v])
    mv = np.nonzero(free[w])[0]
    _, k = t.query(B["P"][mv])
    B["J"][mv] = B["J"][cloth_v[k]]
    B["W"][mv] = B["W"][cloth_v[k]]
    B["N"][mv] = B["N"][cloth_v[k]]
    if hull is not None:
        # build P: the laid points' shading normals from the hull's own surface (the clothing's nearest normal, often
        # from a fold or a strap, drew the laid back as shards)
        lw = np.nonzero(free)[0]
        Nw = hull["normal"](X[lw])
        nmap = np.zeros((len(Pw), 3))
        nmap[lw] = Nw
        B["N"][mv] = nmap[w[mv]]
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
    if mats is not None:
        # build P: each laid face reads its picture at one point, so the clothing's relief map read there tilted every
        # face its own way (dark shards over the back): the laid faces wear a copy of the clothing's material
        # without it, named *_laid
        made = {}
        for m in np.unique(B["fm"][hair]):
            if m < 0:
                continue
            m2 = __import__("json").loads(__import__("json").dumps(mats[m]))
            m2["name"] = f"{mats[m].get('name') or 'material'}_laid"
            for k in ("normalTexture", "occlusionTexture"):
                m2.pop(k, None)
            mats.append(m2)
            made[int(m)] = len(mats) - 1
        B["fm"][hair] = np.array([made.get(int(m), int(m)) for m in B["fm"][hair]])
    out = {"faces": int(hair.sum()), "pieces": pieces, "_collar_f": collar_f if loose.any() else None, "vertices_laid": int(free.sum()), "held_at_the_edge": int(held.sum()),
           "top_edge_on_the_collar_rim": int(pinned.sum()),
           "onto_the_body_round_it": None if hull is None else {**hull["said"], "faces_turned_out": flipped},
           "moved_mm": {"median": round(float(np.median(moved) * 1000), 1), "max": round(float(moved.max() * 1000), 1)}}
    say(f"body.mend: the body's own hair left over: {out['faces']} faces laid flat onto the clothing "
        f"({out['vertices_laid']} vertices moved, median {out['moved_mm']['median']} mm, most {out['moved_mm']['max']} mm),"
        f" coloured and weighted from the clothing beside")
    return out


HULL_NEAR_M = 0.10           # build P: the body's own surface within this of the hair is what the membrane is laid on
HULL_ANCHORS = 1500


def _onto_hull(X: np.ndarray, P0: np.ndarray, lay: np.ndarray, body_v: np.ndarray, pinned: np.ndarray) -> dict | None:
    """Build P: the membrane's free points laid on a smooth surface through the body round the hair. Round a vertical
    axis (the middle of the body's points near the hair), each point's angle and height give a radius, fitted (thin-plate,
    smoothed) to the body's own points within HULL_NEAR_M of the hair as it hung and to the points pinned on the collar's
    rim. Each free point keeps its angle and height and takes that radius: overlapping layers of hair end on one
    surface, folded ones lie flat, and nothing hangs off it."""
    from scipy.interpolate import RBFInterpolator
    from scipy.spatial import cKDTree
    li = np.nonzero(lay)[0]
    if len(li) < 10:
        return None
    bi = np.nonzero(body_v & ~lay)[0]
    d, _ = cKDTree(P0[li]).query(P0[bi])
    anc = bi[d <= HULL_NEAR_M]
    if len(anc) < 30:
        return None
    A = np.vstack([P0[anc], X[pinned]])
    ax = np.median(A[:, [0, 2]], axis=0)
    ang0 = np.arctan2(np.mean(np.sin(np.arctan2(X[li, 0] - ax[0], X[li, 2] - ax[1]))),
                      np.mean(np.cos(np.arctan2(X[li, 0] - ax[0], X[li, 2] - ax[1]))))

    def uvr(Q):
        a = (np.arctan2(Q[:, 0] - ax[0], Q[:, 2] - ax[1]) - ang0 + np.pi) % (2 * np.pi) - np.pi
        r = np.hypot(Q[:, 0] - ax[0], Q[:, 2] - ax[1])
        return a, np.c_[a * 0.15, Q[:, 1]], r
    rng = np.random.default_rng(0)
    if len(A) > HULL_ANCHORS:
        keep = np.r_[rng.choice(len(anc), HULL_ANCHORS - min(len(X[pinned]), HULL_ANCHORS // 3), replace=False),
                     len(anc) + np.arange(len(A) - len(anc))[:HULL_ANCHORS // 3]]
        A = A[np.unique(keep)]
    _, ua, ra = uvr(A)
    f = RBFInterpolator(ua, ra, kernel="thin_plate_spline", smoothing=1e-3)
    a, uq, _ = uvr(X[li])
    r = np.clip(f(uq), ra.min() * 0.9, ra.max() * 1.05)
    a_abs = a + ang0
    Y = X.copy()
    Y[li, 0] = ax[0] + r * np.sin(a_abs)
    Y[li, 2] = ax[1] + r * np.cos(a_abs)
    moved = np.linalg.norm(Y[li] - X[li], axis=1)
    def normal(Q):
        """The hull's outward normal at points on it (by its angle and height there)."""
        aq, uq_, _ = uvr(Q)
        h = 1e-3
        rq = f(uq_)
        ra_ = f(uq_ + np.array([h * 0.15, 0.0]))
        ry_ = f(uq_ + np.array([0.0, h]))
        aa = aq + ang0
        S = np.c_[rq * np.sin(aa), Q[:, 1], rq * np.cos(aa)]
        Sa = np.c_[ra_ * np.sin(aa + h), Q[:, 1], ra_ * np.cos(aa + h)] - S
        Sy = np.c_[ry_ * np.sin(aa), Q[:, 1] + h, ry_ * np.cos(aa)] - S
        n = np.cross(Sy, Sa)
        out = np.c_[np.sin(aa), np.zeros(len(aa)), np.cos(aa)]
        n *= np.where((n * out).sum(1) < 0, -1.0, 1.0)[:, None]
        return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    return {"X": Y, "axis": ax, "ang0": float(ang0), "normal": normal, "said": {"anchors": int(len(A)), "moved_mm": {"median": round(float(np.median(moved) * 1000), 1),
                                                                 "max": round(float(moved.max() * 1000), 1)}}}


PIN_TO_RIM_M = 0.04          # build P: the hair's own open edge this near the collar's rim is its top, cut by the join


def collar_rim(B: dict, collar_f: np.ndarray):
    """The collar's rim: the lowest of its long open edges (a ring round the neck, not a nick in a hem)."""
    if collar_f is None or not collar_f.any():
        return None
    loops, _, _ = lb.boundary_loops(B["P"], B["F"][collar_f])
    if not loops:
        return None
    long_ = [d for d in loops if d.get("length_m", 0.0) >= 0.25] or loops
    return min(long_, key=lambda d: d["centre"][1])


def _pin_to_rim(B: dict, Pw: np.ndarray, Fw: np.ndarray, free: np.ndarray, collar_f) -> np.ndarray:
    """Build P: the hair's own open edge (an edge of one face only, on hair-only vertices) that lies within PIN_TO_RIM_M
    of the collar's rim is put onto the rim's line (Pw changed in place); returns which welded vertices are pinned."""
    from scipy.spatial import cKDTree
    pinned = np.zeros(len(Pw), bool)
    rim = collar_rim(B, collar_f)
    if rim is None:
        return pinned
    E = np.sort(np.concatenate([Fw[:, [0, 1]], Fw[:, [1, 2]], Fw[:, [2, 0]]]), 1)
    u, c = np.unique(E, axis=0, return_counts=True)
    bv = np.unique(u[c == 1].ravel())
    bv = bv[free[bv]]
    if not len(bv):
        return pinned
    d, _ = cKDTree(rim["P"]).query(Pw[bv])
    bv = bv[d <= PIN_TO_RIM_M]
    if not len(bv):
        return pinned
    # each point keeps its own angle round the rim's middle and takes the rim's radius and height there (put onto the
    # rim's nearest point instead, several landed on one rim vertex, welded into one, and the cut was no longer a loop)
    ctr = rim["P"].mean(0)
    ar = np.arctan2(rim["P"][:, 0] - ctr[0], rim["P"][:, 2] - ctr[2])
    rr = np.hypot(rim["P"][:, 0] - ctr[0], rim["P"][:, 2] - ctr[2])
    o = np.argsort(ar)
    ar, rr, yr = ar[o], rr[o], rim["P"][o, 1]
    av = np.arctan2(Pw[bv, 0] - ctr[0], Pw[bv, 2] - ctr[2])
    r_ = np.interp(av, ar, rr, period=2 * np.pi)
    y_ = np.interp(av, ar, yr, period=2 * np.pi)
    Pw[bv] = np.c_[ctr[0] + r_ * np.sin(av), y_, ctr[2] + r_ * np.cos(av)]
    pinned[bv] = True
    return pinned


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
        # build P: a loop pinched at a point or two (every point met an even number of times) is walked round once
        # all the same, the pinch visited twice (Hierholzer's circuit); anything else is not one loop
        if any(len(x) % 2 or not x for x in nb):
            return None
        left = [list(x) for x in nb]
        st, circ = [0], []
        while st:
            v = st[-1]
            if left[v]:
                u = left[v].pop()
                left[u].remove(v)
                st.append(u)
            else:
                circ.append(st.pop())
        circ = circ[:-1]
        return np.array(circ) if len(circ) == len(edges) else None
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


UNDER_IN_M = 0.010           # build P: a body point this far outside the rim's radius at its angle is still under it


UNDER_GAP_M = 0.003          # ... and laid this far inside the rim, just under it ...
UNDER_PRESS = 0.05           # ... its height above the rim pressed to this share


def _under_the_collar(B: dict, collar_f: np.ndarray, rim: dict, top) -> int:
    """Build P: the body's points (not the collar's) above the collar's rim at their angle round the rim's middle,
    within UNDER_IN_M outside the rim's radius there and below the collar's top ring: laid onto the rim's line at their
    angle, UNDER_GAP_M inside it and half a millimetre under it. The band of faces between them folds flat under the
    collar's hem, and the body's cut comes with it. B changes in place; returns how many moved. (Drawn in only to the
    collar's own surface, the band still showed through it in the engine; dropped, the cut was no longer one loop.)"""
    ctr = rim["P"].mean(0)
    ar = np.arctan2(rim["P"][:, 0] - ctr[0], rim["P"][:, 2] - ctr[2])
    o = np.argsort(ar)
    ar, rr, yr = ar[o], np.hypot(rim["P"][o, 0] - ctr[0], rim["P"][o, 2] - ctr[2]), rim["P"][o, 1]
    cvs = np.unique(B["F"][collar_f])
    y_top = float(B["P"][cvs][:, 1].max())
    bv = np.setdiff1d(np.unique(B["F"][~collar_f]), cvs)
    P = B["P"][bv]
    a = np.arctan2(P[:, 0] - ctr[0], P[:, 2] - ctr[2])
    r = np.hypot(P[:, 0] - ctr[0], P[:, 2] - ctr[2])
    ry = np.interp(a, ar, yr, period=2 * np.pi)
    rr_ = np.interp(a, ar, rr, period=2 * np.pi)
    idx = np.nonzero((P[:, 1] > ry + 0.0005) & (r < rr_ + UNDER_IN_M) & (P[:, 1] < y_top))[0]
    if not len(idx):
        return 0
    # the band pressed twenty times thinner, not onto one line: points laid on one line welded into one and the
    # body's cut was no longer a loop to stitch (its points keep their order, the cut's the lowest)
    t = P[idx, 1] - ry[idx]
    newr = np.maximum(rr_[idx] - UNDER_GAP_M - UNDER_PRESS * t, 0.01)
    B["P"][bv[idx], 0] = ctr[0] + newr * np.sin(a[idx])
    B["P"][bv[idx], 2] = ctr[2] + newr * np.cos(a[idx])
    B["P"][bv[idx], 1] = ry[idx] - 0.0005 - UNDER_PRESS * t
    return int(len(idx))


def smooth_normals(B: dict, faces: np.ndarray) -> int:
    """Build P: the shading normals of the given faces' vertices made again from their own surface (positions welded,
    so a vertex split for its picture coordinates shades as one). The collar's had stayed as the join made them
    while the mend moved it, and drew as alternating light and dark teeth under the key light."""
    sel = np.nonzero(faces)[0]
    if not len(sel):
        return 0
    w = lb.weld(B["P"], 1e-4)
    Fw = w[B["F"][sel]]
    Pw = np.zeros((int(w.max()) + 1, 3))
    Pw[w] = B["P"]
    n = np.cross(Pw[Fw[:, 1]] - Pw[Fw[:, 0]], Pw[Fw[:, 2]] - Pw[Fw[:, 0]])
    N = np.zeros_like(Pw)
    for k in range(3):
        np.add.at(N, Fw[:, k], n)
    v = np.unique(B["F"][sel])
    Nv = N[w[v]]
    ok = np.linalg.norm(Nv, axis=1) > 1e-12
    B["N"][v[ok]] = Nv[ok] / np.linalg.norm(Nv[ok], axis=1, keepdims=True)
    return int(ok.sum())


DRESS_BAND_M = 0.08           # build P: the clothing within this of the collar's rim is what the collar wears ...
DRESS_DE = 20.0               # ... the colour most of it has (CIELAB bins), and faces within this of it
DRESS_DAB = 8.0               # build Q2: ... and within this of its hue (CIELAB a, b): among dark colours the whole
                              # difference lets a dark violet pass for black (17.8 on the first subject's emblem)


def _dress_faces(B: dict, C: np.ndarray, body_f: np.ndarray, rim_pts: np.ndarray) -> dict | None:
    """The clothing round the collar: body faces within DRESS_BAND_M of its rim, their most common colour by area
    (CIELAB in bins of 10), and every one of them within DRESS_DE of it. None if fewer than 20 faces."""
    from scipy.spatial import cKDTree
    from ..look.texels import srgb_to_lab
    cand = np.nonzero(body_f)[0]
    cen = B["P"][B["F"][cand]].mean(1)
    d, _ = cKDTree(rim_pts).query(cen)
    cand = cand[d <= DRESS_BAND_M]
    if len(cand) < 20:
        return None
    T = B["P"][B["F"][cand]]
    area = 0.5 * np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
    lab = srgb_to_lab(np.clip(C[cand], 0, 255).astype(np.uint8))
    key = np.floor(lab / 10.0).astype(np.int64)
    u, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.ravel()
    best = int(np.bincount(inv, weights=area).argmax())
    ref = np.average(lab[inv == best], axis=0, weights=area[inv == best] + 1e-12)
    ok = (np.linalg.norm(lab - ref, axis=1) <= DRESS_DE) & (np.linalg.norm((lab - ref)[:, 1:], axis=1) <= DRESS_DAB)
    if ok.sum() < 20:
        return None
    return {"faces": cand[ok], "lab": np.round(ref, 1).tolist(), "share_of_the_band": round(float(area[ok].sum() /
                                                                                               max(area.sum(), 1e-12)), 3)}


UNBULGE_KEEP_M = 0.000     # the collar may stand this far outside the straight line from the neck to its rim
UNBULGE_MAX_M = 0.040      # and no point is drawn in further than this


def _unbulge(B: dict, cv: np.ndarray, w: np.ndarray, free: np.ndarray, rim: dict, top: dict | None) -> dict | None:
    """Build P, P3.2: the collar's free points (not its rim, not its top ring) drawn in, toward the neck's axis, to
    the straight line from the top ring down to the rim at their own angle round the neck. Laid by a harmonic relax
    between a rim on the shoulders and a top at the neck, the collar domed out between them and read as a shelf round
    the neck (13 mm outside that line in the median sector, 17 at worst). A point inside the line stays."""
    if top is None or len(top["P"]) < 6 or len(rim["P"]) < 6:
        return None
    c = top["P"].mean(0)

    def polar(Q):
        d = Q[:, [0, 2]] - c[[0, 2]]
        return np.arctan2(d[:, 1], d[:, 0]), np.linalg.norm(d, axis=1)

    def ring(Rp):
        a, r = polar(Rp)
        o = np.argsort(a)
        return a[o], r[o], Rp[o, 1]
    ta, tr, ty = ring(top["P"])
    ra, rr, ry = ring(rim["P"])
    pts = np.unique(cv[free[w[cv]]])
    if not len(pts):
        return None
    Q = B["P"][pts].astype(float)
    a, r = polar(Q)
    per = 2 * np.pi
    rt, yt = np.interp(a, ta, tr, period=per), np.interp(a, ta, ty, period=per)
    rb, yb = np.interp(a, ra, rr, period=per), np.interp(a, ra, ry, period=per)
    t = np.clip((yt - Q[:, 1]) / np.maximum(yt - yb, 1e-6), 0.0, 1.0)
    r_line = rt + t * (rb - rt) + UNBULGE_KEEP_M
    out = r - r_line
    m = out > 0
    if not m.any():
        return {"points": 0, "median_mm": 0.0, "max_mm": 0.0}
    pull = np.minimum(out[m], UNBULGE_MAX_M)
    dirn = np.zeros((m.sum(), 3))
    dirn[:, 0] = np.cos(a[m])
    dirn[:, 2] = np.sin(a[m])
    Q[m] -= dirn * pull[:, None]
    B["P"][pts] = Q.astype(B["P"].dtype)
    # every copy of a moved point (a seam in the collar's picture) moved with it
    for i, v in enumerate(pts):
        if m[i]:
            B["P"][cv[w[cv] == w[v]]] = Q[i]
    return {"points": int(m.sum()), "median_mm": round(float(np.median(pull)) * 1000, 1),
            "max_mm": round(float(pull.max()) * 1000, 1)}


def lay_collar(B: dict, collar_f: np.ndarray, mats: list, say, C: np.ndarray | None = None) -> dict:
    """The collar's rim onto the body's surface below it, the rest following up to the neck; the clothing's picture
    and a *_collar copy of its material."""
    from scipy.spatial import cKDTree
    if not collar_f.any():
        return {"laid": False, "why": "no collar piece"}
    loops, w, Pw = lb.boundary_loops(B["P"], B["F"][collar_f])
    if len(loops) < 1:
        return {"laid": False, "why": "the collar has no open edge"}
    # build P: the rim is a ring round the neck, not a nick in the collar: the lowest of its long open edges (a
    # three-point hole in a hem was taken for the rim, and the mend moved it 76 mm)
    long_ = [d for d in loops if d.get("length_m", 0.0) >= 0.25] or loops
    rim = min(long_, key=lambda d: d["centre"][1])
    top = max(loops, key=lambda d: d["centre"][1]) if len(loops) > 1 else None
    # build P: the body's own points above the rim and inside the collar's reach are drawn in under it. Left there (a
    # band of the body's top between the join's hem and its cut), they stood through the collar and drew as saw teeth
    # in the chest panel's pale and violet (dropping those faces instead left the cut no longer one loop, and torn)
    dropped_under = _under_the_collar(B, collar_f, rim, top)
    if dropped_under:
        say(f"body.mend: {dropped_under} points of the body above the collar's rim laid under it")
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
    # build P, P3.2: a rim that already lies on the body (the join's hem does) is left where it is, and the body's cut
    # with it: bringing the two onto one line moved a rim 26 mm (108 at most) and the body's own cut 14 mm (93 at
    # most) on the third person, and rolled the collar into a thick ring. Each rim point goes to the surface under it
    on_the_body = float(np.median(d)) <= RIM_LIES_M and float(np.percentile(d, 90)) <= 2.5 * RIM_LIES_M
    # ... and so is a rim most of which lies near it (the body's own hair under part of it taken off by this same
    # mend): the same route moved rim and cut 121 mm on that person made again. Its points within RIM_REACH_M of the
    # body go to its surface; the others stay where the join put them. A collar that stands off the body all round (as
    # the join made them before its hem) is still met to the cut and stitched
    near_share = float((d <= RIM_REACH_M).mean())
    d0, k0 = d, k
    meet = True
    if on_the_body and cut is not None:
        # build P: a rim on the body is not moved onto the cut, and the cut not onto it, but the two are still
        # stitched (left open, the body's cut showed as 3.2 m of torn edge under a rim laid on the hair's membrane)
        meet = False
    if cut is not None and meet:
        # rim and cut met: each rim point onto the cut's line, then each cut point onto the rim's new line, so the two
        # edges lie on one another all the way round (no step, no gap, nothing open to see)
        seg_a, seg_b = bPw[cut["edges"][:, 0]], bPw[cut["edges"][:, 1]]
        tgt = _onto_segments(rim["P"], seg_a, seg_b)
        d = np.linalg.norm(tgt - rim["P"], axis=1)
        k = t.query(tgt)[1]
        if float(np.median(d)) > CUT_FAR_M or float(d.max()) > 3 * CUT_FAR_M:
            # the cut is far from the rim: meeting them would drag both (26 and 14 mm in the median, 108 and 93 at most,
            # on the third person; 121 mm on it made again). Not met: the rim's near points go to the body's surface
            say(f"body.mend: the collar's rim is {float(np.median(d)) * 1000:.0f} mm from the body's cut (median; "
                f"{float(d.max()) * 1000:.0f} at most): not met to it")
            meet, d, k = False, d0, k0
    if cut is None or not meet:
        # no cut to meet: the nearest body surface point, half a millimetre out along the way from it to the rim; a
        # rim point further than RIM_REACH_M from the body stays where the join put it
        tgt = Pts[k]
        out_dir = rim["P"] - tgt
        nn = np.linalg.norm(out_dir, axis=1, keepdims=True)
        tgt = tgt + RIM_OUT_M * out_dir / np.maximum(nn, 1e-9)
        if near_share >= 0.5:
            tgt = np.where((d <= RIM_REACH_M)[:, None], tgt, rim["P"])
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
    unbulged = _unbulge(B, cv, w, free, rim, top)
    if unbulged:
        say(f"body.mend: the collar drawn in to the line from the neck to its rim ({unbulged['points']} points, "
            f"median {unbulged['median_mm']} mm, at most {unbulged['max_mm']} mm)")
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
        if meet:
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
        # not met (the cut is far): neither edge is moved; the strip below still closes what lies open between them
        # (behind, where the body's only surface was its own hair and the mend took it off, the collar hung over nothing)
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
    dress = None
    if C is not None:
        # build P: from the clothing that goes round the collar, not whatever its column lands on (the rim reached the
        # chest's pale panel and its emblem, and the collar was streaked pale and violet in saw teeth)
        dress = _dress_faces(B, C, body_f, tgt)
        if dress is not None:
            _, kd = cKDTree(B["P"][B["F"][dress["faces"]]].mean(1)).query(tgt)
            rim_face = dress["faces"][kd]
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
        # build P: each collar face reads its picture at one point, so the clothing's relief map read there gave every
        # face its own random tilt: a chequer of light and dark under the key light. The collar keeps the colour only
        for k in ("normalTexture", "occlusionTexture"):
            m2.pop(k, None)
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
    res = {"laid": True, "met_the_cut": cut is not None and meet, "stitched_without_moving": cut is not None and not meet,
           "body_points_laid_under_the_collar": dropped_under, "rim_already_on_the_body": bool(on_the_body), "rim_points_brought_to_the_body": int((d <= RIM_REACH_M).sum()),
           "cut_moved_mm": None if cut_moved is None else {"median": round(float(np.median(cut_moved) * 1000), 1),
                                                         "max": round(float(cut_moved.max() * 1000), 1)},
           "stitched_faces": 0 if strip is None else int(len(strip)),
           "rim_points": int(len(rim_ids)), "rim_moved_mm": {
        "median": round(float(np.median(d) * 1000), 1), "max": round(float(d.max() * 1000), 1)},
        "collar_moved_mm_max": round(float(moved.max() * 1000), 1),
        "dressed_from": None if dress is None else {k: v for k, v in dress.items() if k != "faces"},
        "materials": [mats[v]["name"] for v in made.values()]}
    cm = np.zeros(len(B["F"]), bool)
    cm[idx] = True
    cm[len(cm) - (0 if strip is None else len(strip)):] = True if strip is not None else cm[len(cm):]
    res["_collar_f"] = cm
    res["normals_made_again"] = smooth_normals(B, cm)
    say(f"body.mend: the collar laid on the body: its rim brought in {res['rim_moved_mm']['median']} mm (most "
        f"{res['rim_moved_mm']['max']} mm) onto the surface below; it wears {', '.join(res['materials'])}")
    return res


# ------------------------------------------------------------------------------------------------ build Q, Q3.1
def shade_places(B: dict, places: list, keep_f: np.ndarray | None, say) -> list:
    """Named places shaded as one smooth surface: for each {"centre": [x, y, z], "radius_m": r} (metres), the body's
    faces whose middle lies within r of the centre have their normals made again (smooth_normals: one normal a place,
    from the faces round it). A shard the model was made with (a fan of thin faces in a slot down the chest, each
    with its own normal, glinting as a blade under a key light) cannot be told from the folds of clothing by its shape
    (build P found 1,700 "spikes" over one body; fans of thin faces are in the hundreds), so the place is named, as a
    worn piece is marked. No point is moved: laid onto a surface fitted round it (tried in build Q, offline), the
    slot's two sides crossed and opened dark notches. Faces in `keep_f` (the collar, the hands) are left. Returns what
    was done."""
    out = []
    cen = B["P"][B["F"]].mean(1)
    free = np.ones(len(B["F"]), bool) if keep_f is None else ~np.asarray(keep_f, bool)
    for pl in places or []:
        c = np.asarray(pl["centre"], float)
        r = float(pl.get("radius_m") or 0.04)
        sel = (np.linalg.norm(cen - c, axis=1) <= r) & free
        n = smooth_normals(B, sel) if sel.any() else 0
        out.append({"centre": [round(float(x), 3) for x in c], "radius_m": r, "faces": int(sel.sum()), "normals_made_again": int(n)})
        say(f"body.mend: the place at {out[-1]['centre']}: {int(sel.sum())} faces within {r} m shaded as one surface")
    return out
