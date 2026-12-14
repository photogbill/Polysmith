"""A body at take-in (build 4b): its proportions measured as it arrives, before any head is joined (T1), and how much
of its neck and shoulders its own hair covers; the joints moved at rest to bring the neck and shoulders into the
profile's range (T2); what a join leaves over (T4); roughness by region (T5).

    measure(body, prof)          -> {"values", "shares", "checks", "fails", "says", "hair"}      (T1)
    plan_proportions(body, m, prof, most_m)  -> {"moves": {joint: [dx,dy,dz]}, "why"}            (T2)
    hair_left(model, rgb)        -> {"faces", "share", "where"}                                   (T4)
    stretch(s, poses)            -> {pose: 99.5th percentile of an edge's posed length over rest} (T4)
    stiff_pieces(s)              -> [{"vertices", "bone", "size_m"}]                               (T4)
    surface_classes(body)        -> per face "skin" | "leather" | "cloth" | "hair"                 (T5)

`body` is head.join's `body_skin(path)` dict (read only from polysmith\\head\\join.py: its hair finder and its slices,
so the take-in and the join agree on what is hair and where the neck is). The ranges are build 2b's
(`polysmith\\body\\proportions.py`); a body alone adds one of its own: the shoulder tops' share of stature.
"""
from __future__ import annotations

import numpy as np

from . import proportions as pr

# a body's own ranges (shares of its stature, its hair left out). The acromion of an adult stands at about 0.82 of
# stature; build 2b's first subject's shoulders are at 0.79 and read as low beside a true-size head
BODY_RANGES = {"realistic": {"shoulder_tops": (0.800, 0.860)},
               "heroic": {"shoulder_tops": (0.800, 0.860)}}
BODY_RANGES["as_made"] = BODY_RANGES["realistic"]
MOVE_MOST_M = 0.04          # T2: a joint moved at most this far at rest
HAIR_CLEAR_SHARE = 0.03     # T3: a body whose neck and shoulders are at most this share hair arrives "clear"
STRETCH_LIMIT = 2.5         # T4: an edge's posed length over its rest, 99.5th percentile per pose
HAIR_LEFT_LIMIT = 0.002     # T4: hair-coloured faces still on a joined body, share of its faces
STIFF_MOST_SHARE = 0.03     # T4: a separate piece with at most this share of the body's vertices ...
STIFF_MOST_M = 0.30         # ... and no longer than this across is a stiff piece (a holster, a pouch, a buckle)
# build Q, Q3.5: leather was 0.40. On a broad smooth piece (a yoke over the shoulders) its sheen under a key light
# clipped to white over 2.6% of a close still, every clipped pixel black in its own colour: the sheen, not the colour
ROUGHNESS = {"skin": 0.55, "leather": 0.50, "cloth": 0.85, "hair": 0.60}


def _hj():
    from ..head import join as hj
    return hj


def body_chin(body: dict, hair_v: np.ndarray | None = None) -> float | None:
    """The body's own chin: the most forward slice of its front above the throat's hollow (head.join's own finder,
    written the same way), the body's hair left out."""
    hj = _hj()
    P = body["P"] if hair_v is None or not hair_v.any() else body["P"][~hair_v]
    nn, hn = hj.find_joint(body["names"], "Neck"), hj.find_joint(body["names"], "Head")
    if not nn or not hn:
        return None
    yN, yH = float(body["joints"][nn][1]), float(body["joints"][hn][1])
    zc = yN + 0.15 * (yH - yN)
    ax = body["joints"][nn]
    ring = hj._slices(P, zc - 0.01, zc + 0.01, n=1, axis=ax)
    cx = 0.5 * (float(body["joints"][nn][0]) + float(body["joints"][hn][0]))
    nw = ring[0]["width"] if ring else 0.11
    prof = hj._slices(P, zc, zc + 0.16, n=32, band=0.2 * nw, cx=cx)
    if len(prof) < 6:
        return None
    fr = np.array([p["front"] for p in prof])
    ys = np.array([p["y"] for p in prof])
    k0 = int(np.argmin(fr[: max(3, len(fr) // 2)]))
    k1 = k0 + int(np.argmax(fr[k0:]))
    return float(ys[k1]) if fr[k1] - fr[k0] > 0.01 else None


def _arms(body):
    hj = _hj()
    a = [hj.find_joint(body["names"], n) for n in ("LeftArm", "RightArm")]
    return [body["joints"][x] for x in a] if all(a) else None


def measure(body: dict, prof: str = "realistic") -> dict:
    """T1: the body's shares as it arrives, its own hair left out; said plainly, failed only by the profile."""
    hj = _hj()
    P, F = body["P"], body["F"]
    hair = hj.body_hair(body)
    hv = np.zeros(len(P), bool)
    hv[F[hair["face"]].ravel()] = True
    Pn = P[~hv] if hv.any() and (~hv).sum() > 1000 else P
    floor = float(Pn[:, 1].min())
    hn = hj.find_joint(body["names"], "Head")
    hjp = body["joints"][hn] if hn else Pn[np.argmax(Pn[:, 1])]
    near = Pn[np.hypot(Pn[:, 0] - hjp[0], Pn[:, 2] - hjp[2]) < 0.15]
    crown = float((near if len(near) else Pn)[:, 1].max())
    stature = crown - floor
    arms = _arms(body)
    sh = pr.shoulder_tops(P, arms, F[~hair["face"]]) if arms else None
    if sh is not None and arms:                                 # the shoulder tops from the body's own surface only
        sh = pr.shoulder_tops(Pn, arms)
    chin = body_chin(body, hv)
    R = {**pr.profile(prof), **BODY_RANGES.get(prof, BODY_RANGES["realistic"])}
    # the neck that matters is the one the joined figure will have: the head asset's head is true size (the profile's
    # head height, its middle) and its crown is held to the body's own (build 2b), so its chin will come at
    # crown - head height; that chin over the shoulder tops is the neck. The body's own head (often small: it was made
    # under long hair) and its own chin are said only
    hh = float(np.mean(R["head_height"]))
    shares = {"shoulder_tops": None if sh is None else (sh - floor) / stature,
              "chin_over_shoulders": None if sh is None else (crown - hh * stature - sh) / stature,
              "own_chin_over_shoulders": None if (sh is None or chin is None) else (chin - sh) / stature,
              "head_height": None if chin is None else (crown - chin) / stature}
    R = {**R, "own_chin_over_shoulders": R["chin_over_shoulders"]}
    words = {"shoulder_tops": "shoulder tops",
             "chin_over_shoulders": f"the neck (a true-size head's chin, {hh} of stature under the crown, above the "
                                    "shoulder tops)",
             "own_chin_over_shoulders": "its own head's chin above the shoulder tops",
             "head_height": "its own head's height"}
    checks, fails, says = {}, [], []
    for k, v in shares.items():
        lo, hi = R[k]
        if v is None:
            checks[k] = {"value": None, "range": [lo, hi], "ok": None}
            says.append(f"{words[k]}: not measured")
            continue
        ok = lo <= v <= hi
        checks[k] = {"value": round(float(v), 4), "range": [lo, hi], "ok": ok}
        if not ok:
            msg = f"{words[k]} {v:.3f} of stature, outside {lo}..{hi}"
            (says if prof == "as_made" or k in ("head_height", "own_chin_over_shoulders") else fails).append(msg)
    # the body's own head is replaced by the head asset's: its height is said, never failed
    cover = hair_cover(body, hair["face"], sh, chin)
    clear = cover["share"] is not None and cover["share"] <= HAIR_CLEAR_SHARE
    says.append(f"its own hair covers {cover['share']:.1%} of its neck and shoulders" if cover["share"] is not None
                else "its neck and shoulders: not found")
    if not clear:
        says.append("the join will take that hair off and lay a yoke over the shoulders (a body with the hair up or none, "
                    "its neck and shoulders clear, keeps its own: docs\\START_PICTURE.md)")
    vals = {"stature_m": stature, "floor_m": floor, "crown_m": crown, "shoulder_tops_m": sh, "chin_m": chin,
            "true_head_height_share": hh}
    return {"profile": prof, "values": {k: None if v is None else round(float(v), 4) for k, v in vals.items()},
            "shares": {k: None if v is None else round(float(v), 4) for k, v in shares.items()},
            "checks": checks, "fails": fails, "says": says,
            "hair": {"rgb": hair.get("rgb"), "faces": int(hair["face"].sum()), "why": hair.get("why"), **cover,
                     "clear": bool(clear)}}


def hair_cover(body: dict, hair_face: np.ndarray, sh: float | None, chin: float | None) -> dict:
    """How much of the neck and shoulders the body's own hair covers: of the surface between 12 cm under the shoulder
    tops and the chin, within the shoulders' width, the share (by area) that is hair."""
    hj = _hj()
    P, F = body["P"], body["F"]
    nn = hj.find_joint(body["names"], "Neck")
    arms = _arms(body)
    if sh is None or nn is None or arms is None:
        return {"share": None}
    top = chin if chin is not None else float(body["joints"][nn][1]) + 0.08
    half = 0.5 * abs(float(arms[0][0] - arms[1][0])) + 0.06
    cen = P[F].mean(1)
    ax = body["joints"][nn]
    region = (cen[:, 1] > sh - 0.12) & (cen[:, 1] < top) & (np.abs(cen[:, 0] - ax[0]) < half)
    area = 0.5 * np.linalg.norm(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]), axis=1)
    tot = float(area[region].sum())
    if tot <= 0:
        return {"share": None}
    # seen from outside: a hair face lying over the body's own surface hides it, so the share is of the outermost
    # layer; counted simply by area here, which over-counts only where hair lies on hair
    h = float(area[region & hair_face].sum())
    return {"share": round(h / tot, 4), "region": {"from_m": round(sh - 0.12, 3), "to_m": round(top, 3)}}


def plan_proportions(body: dict, m: dict, prof: str = "realistic", most_m: float = MOVE_MOST_M) -> dict:
    """T2: which joints move at rest, and how far (world metres, up the Y axis), to bring the shoulder tops and the neck
    into the profile's range: the shoulders (each Shoulder joint and all under it) up to the range's floor; then the
    neck (the Neck joint and all above it) shortened or lengthened toward the profile's placing share. At most `most_m`
    each; what is left over is said."""
    hj = _hj()
    R = {**pr.profile(prof), **BODY_RANGES.get(prof, BODY_RANGES["realistic"])}
    st = m["values"]["stature_m"]
    floor = m["values"]["floor_m"]
    sh, chin = m["values"]["shoulder_tops_m"], m["values"]["chin_m"]
    moves, why = {}, []
    if sh is None or st is None:
        return {"moves": {}, "why": ["the shoulders were not found: nothing moved"]}
    d_sh = 0.0
    lo, hi = R["shoulder_tops"]
    share = (sh - floor) / st
    if share < lo:
        d_sh = min(most_m, (lo + 0.004 - share) * st)
    elif share > hi:
        d_sh = -min(most_m, (share - hi + 0.004) * st)
    if abs(d_sh) > 1e-4:
        for n in ("LeftShoulder", "RightShoulder"):
            j = hj.find_joint(body["names"], n)
            if j:
                moves[j] = [0.0, round(d_sh, 4), 0.0]
        why.append(f"shoulders {'up' if d_sh > 0 else 'down'} {abs(d_sh) * 100:.1f} cm (from {share:.3f} of stature)")
    # the neck: the Neck joint and all above it moved by d lowers the crown and the stature by d; with a true-size head
    # (share h of stature) the chin over the shoulders becomes (crown + d - h (st + d) - sh') / (st + d): solved for the
    # profile's placing share
    lo, hi = R["chin_over_shoulders"]
    h = m["values"].get("true_head_height_share") or float(np.mean(R["head_height"]))
    crown = m["values"]["crown_m"]
    sh2 = sh + d_sh
    now = (crown - h * st - sh2) / st
    if not lo <= now <= hi:
        want = R.get("chin_share_to_place", 0.5 * (lo + hi))
        d_n = (want * st - (crown - h * st - sh2)) / (1.0 - h - want)
        d_n = max(-most_m, min(most_m, d_n))
        j = hj.find_joint(body["names"], "Neck")
        if j and abs(d_n) > 1e-4:
            moves[j] = [0.0, round(d_n, 4), 0.0]
            after = (crown + d_n - h * (st + d_n) - sh2) / (st + d_n)
            why.append(f"neck {'lengthened' if d_n > 0 else 'shortened'} {abs(d_n) * 100:.1f} cm (a true-size head's chin "
                       f"over the shoulders {now:.3f} of stature, {after:.3f} after; the profile's {want})")
    if not moves:
        why.append("already in range: nothing moved")
    return {"moves": moves, "why": why}


def rest_moves(s, moves_by_name: dict) -> dict:
    """The rest pose moved: each named joint and everything under it carried rigidly by its move (world metres). The
    skin follows by its own weights: each vertex's rest place moves by its weights' share of its joints' moves, and is
    written back in the mesh's own space through its rest skin matrix. Returns the new vertices, each moved joint's
    world move (for its inverse bind matrix) and each named joint's move in its parent's frame (for its node's
    translation and its translation tracks)."""
    from .skinned import apply
    nodes = s.nodes
    Wd = s.world()                                              # node index -> rest world matrix
    D = np.zeros((len(nodes), 3))
    def walk(k, d):
        d = d + np.asarray(moves_by_name.get(nodes[k].get("name", str(k)), (0.0, 0.0, 0.0)), float)
        D[k] = d
        for c in nodes[k].get("children", []):
            walk(c, d)
    for r in [i for i in range(len(nodes)) if i not in s.parent]:
        walk(r, np.zeros(3))
    local = {}
    for k, n in enumerate(nodes):
        mv = moves_by_name.get(n.get("name"))
        if mv is None:
            continue
        p = s.parent.get(k)
        M = Wd[p][:3, :3] if p is not None else np.eye(3)
        local[n["name"]] = np.linalg.solve(M, np.asarray(mv, float))
    Mj = s.skin_matrices()                                      # the rest skin matrices (usually all one)
    X = apply(Mj, s.P, s.J, s.W)
    Dj = D[np.asarray(s.joints)]
    X2 = X + (s.W[:, :, None] * Dj[s.J]).sum(1)
    Mv = (s.W[:, :, None, None] * Mj[s.J]).sum(1)               # each vertex's blended rest skin matrix
    Xh = np.c_[X2, np.ones(len(X2))]
    P2 = np.einsum("vij,vj->vi", np.linalg.inv(Mv), Xh)[:, :3]
    world = {nodes[k].get("name"): D[k] for k in s.joints if np.any(D[k])}
    return {"P": P2, "X": X2, "world": world, "local": local, "moved_m": float(np.linalg.norm(X2 - X, axis=1).max())}


def moved_body(body: dict, rm: dict) -> dict:
    """head.join's body dict after rest_moves (its vertices in the same order as the skin's: one skinned mesh)."""
    if len(rm["X"]) != len(body["P"]):
        raise ValueError("the body's mesh and its skin differ in vertex count")
    j = {k: (v + rm["world"][k]) if k in rm["world"] else v for k, v in body["joints"].items()}
    return {**body, "P": rm["X"], "joints": j}


def mesh_of_vertex(s) -> np.ndarray:
    """Each vertex's mesh name (a joined person's Head, Eye_L ... apart from its Body)."""
    names = []
    for ni in s.mesh_nodes:
        nm = s.g.j["meshes"][s.nodes[ni]["mesh"]].get("name") or s.nodes[ni].get("name") or ""
        names += [nm] * len(s.g.j["meshes"][s.nodes[ni]["mesh"]]["primitives"])
    return np.array(names, dtype=object)[s.prim_of_vertex]


def body_only(s) -> np.ndarray:
    """The body's own vertices: not the head's meshes, not a hair mesh, not a garment worn apart (Cloth_* bones carry
    those, but a garment's mesh is named by its maker; anything not Body/Hands-like with its own node is left out)."""
    mv = mesh_of_vertex(s)
    return np.array([not (n in pr.HEAD_MESHES or str(n).lower().startswith("hair")) for n in mv])


def hair_left(s, rgb, body_meshes=None) -> dict:
    """T4: faces of a joined body (its head's and hair's meshes left out) in the colour its own hair had at take-in."""
    hj = _hj()
    if rgb is None:
        return {"faces": None, "why": "no hair colour from the take-in"}
    keep_prim = np.array([True] * (int(s.prim_of_vertex.max()) + 1))
    names = []
    for ni in s.mesh_nodes:
        nm = s.g.j["meshes"][s.nodes[ni]["mesh"]].get("name") or s.nodes[ni].get("name") or ""
        for _ in s.g.j["meshes"][s.nodes[ni]["mesh"]]["primitives"]:
            names.append(nm)
    for i, nm in enumerate(names):
        if nm in pr.HEAD_MESHES or nm.lower().startswith("hair"):
            keep_prim[i] = False
    fv = s.prim_of_vertex[s.F[:, 0]]
    fsel = keep_prim[fv]
    texs = []
    for mat in s.g.j.get("materials", []):
        try:
            im = s.g.texture_image(mat, "baseColorTexture")
            texs.append(None if im is None else np.asarray(im.convert("RGB")))
        except Exception:  # noqa: BLE001
            texs.append(None)
    body = {"P": s.P, "F": s.F[fsel], "UV": s.UV, "fm": s.face_material[fsel], "texs": texs}
    C = hj._face_colours(body)
    like = colour_like(C, np.asarray(rgb, float) / 255.0)
    share = float(like.mean()) if len(like) else 0.0
    cen = s.pose()[body["F"]].mean(1)
    where = None
    if like.any():
        y = cen[like, 1]
        where = {"from_m": round(float(np.percentile(y, 5)), 3), "to_m": round(float(np.percentile(y, 95)), 3)}
    return {"faces": int(like.sum()), "share": round(share, 5), "where": where}


def colour_like(C: np.ndarray, sc: np.ndarray) -> np.ndarray:
    """head.join's own test for the hair's colour (by hue when the hair is coloured, by distance when it is black,
    grey or white), skin never counted."""
    hj = _hj()
    hsv = hj._rgb_to_hsv(C)
    ss = hj._rgb_to_hsv(sc[None])[0]
    if ss[1] > 0.3:
        dh = np.abs(((hsv[:, 0] - ss[0]) + 0.5) % 1.0 - 0.5)
        like = (dh < 0.09) & (hsv[:, 1] > 0.45 * ss[1]) & (hsv[:, 2] > 0.3 * ss[2])
    else:
        like = np.linalg.norm(C - sc, axis=1) < 0.16
    skinny = (hsv[:, 0] < 0.11) & (hsv[:, 1] > 0.15) & (hsv[:, 2] > 0.3)
    return like & ~skinny


def edges(F: np.ndarray) -> np.ndarray:
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    E.sort(1)
    return np.unique(E, axis=0)


def stretch(s, poses: dict, E: np.ndarray | None = None) -> dict:
    """T4: per pose, the 99.5th percentile of an edge's posed length over its rest length (a pouch pulled into a spike
    stretches its edges many times over; skin at a bent knee less than twice), and where the worst edge is."""
    E = edges(s.F) if E is None else E
    X0 = s.pose()                                               # at rest, in the world (the mesh's own units may differ)
    L0 = np.linalg.norm(X0[E[:, 0]] - X0[E[:, 1]], axis=1)
    ok = L0 > 1e-5
    out = {}
    for name, rot in poses.items():
        Q = s.pose(None, 0.0, rot)
        L = np.linalg.norm(Q[E[:, 0]] - Q[E[:, 1]], axis=1)
        r = L[ok] / L0[ok]
        k = int(np.argmax(r))
        e = E[ok][k]
        out[name] = {"p99_5": round(float(np.percentile(r, 99.5)), 3), "max": round(float(r[k]), 2),
                     "worst_at": np.round(X0[e[0]], 3).tolist()}
    return out


def stiff_pieces(s) -> list[dict]:
    """T4: separate pieces of the body small enough to be rigid things (a holster, a pouch, a buckle), each with the
    one bone that carries most of it."""
    from . import topo
    nv = len(s.P)
    X0 = s.pose()
    _, vmap, Fw = topo.weld(X0, s.F, 1e-5)                       # pieces split only at UV seams are one piece
    lab = topo.components(Fw, int(vmap.max()) + 1)[vmap]
    lab = np.where(body_only(s), lab, -1)
    out = []
    nv = int(body_only(s).sum())
    for c in (np.nonzero(lab == k)[0] for k in np.unique(lab[lab >= 0])):
        if len(c) < 8 or len(c) > STIFF_MOST_SHARE * nv:
            continue
        size = float(np.ptp(X0[c], axis=0).max())
        if size > STIFF_MOST_M:
            continue
        tot = np.zeros(int(s.J.max()) + 1)
        np.add.at(tot, s.J[c].ravel(), s.W[c].ravel())
        b = int(np.argmax(tot))
        out.append({"vertices": c, "bone": b, "size_m": round(size, 3), "share_on_bone": round(float(tot[b] / tot.sum()), 3)})
    return out


def surface_classes(C: np.ndarray, hair_rgb=None) -> np.ndarray:
    """T5 by rule, from each face's colour: skin (head.join's skin test), hair (the take-in's hair colour), leather
    (dark and little saturated: a generated body's suit, belts, boots), cloth (the rest)."""
    hj = _hj()
    hsv = hj._rgb_to_hsv(C)
    cls = np.full(len(C), "cloth", dtype=object)
    cls[(hsv[:, 2] < 0.28) & (hsv[:, 1] < 0.45)] = "leather"
    if hair_rgb is not None:
        cls[colour_like(C, np.asarray(hair_rgb, float) / 255.0)] = "hair"
    cls[(hsv[:, 0] < 0.11) & (hsv[:, 1] > 0.15) & (hsv[:, 2] > 0.3) & (hsv[:, 1] < 0.75)] = "skin"
    return cls


def correct(s, body: dict, prof: str = "realistic", most_m: float = MOVE_MOST_M, rounds: int = 3) -> dict:
    """T2 whole: plan, move, measure again, until in range or `rounds` (the skin follows a joint's move only by its
    weights' share, so a shoulder top rises less than its joint: the next round asks the rest). No joint moves more
    than `most_m` in all. Returns the moves, the moved rest (rest_moves) and the measures before and after."""
    m0 = measure(body, prof)
    total: dict[str, np.ndarray] = {}
    m, rm, why = m0, None, []
    for _ in range(rounds):
        if not m["fails"]:
            break
        b = moved_body(body, rm) if rm else body
        pl = plan_proportions(b, m, prof, most_m)
        step = False
        for k, v in pl["moves"].items():
            v = np.asarray(v, float)
            cur = total.get(k, np.zeros(3))
            new = cur + v
            n = float(np.linalg.norm(new))
            if n > most_m:
                new = new * (most_m / n)
            if np.linalg.norm(new - cur) > 1e-4:
                step = True
            total[k] = new
        why += pl["why"]
        if not step:
            break
        rm = rest_moves(s, {k: v.tolist() for k, v in total.items()})
        m = measure(moved_body(body, rm), prof)
    return {"moves": {k: np.round(v, 4).tolist() for k, v in total.items()}, "rest": rm, "before": m0, "after": m,
            "why": why}


FAR_HOPS = 4                # a weight on a bone more than this many links from the vertex's main bone reaches across
FAR_WEIGHT = 0.02           # the body (the first subject's left hip pouch carried 0.34 of the left forearm)
FAR_FAIL_VERTICES = 10      # body.gate fails from this many such vertices


def bone_hops(s) -> np.ndarray:
    """Links between every two skin joints along the skeleton."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import shortest_path
    jn = list(s.joints)
    ix = {n: k for k, n in enumerate(jn)}
    r, c = [], []
    for k, n in enumerate(jn):
        p = s.parent.get(n)
        while p is not None and p not in ix:                    # a non-joint node between two joints
            p = s.parent.get(p)
        if p is not None:
            r.append(k)
            c.append(ix[p])
    A = coo_matrix((np.ones(len(r)), (r, c)), shape=(len(jn), len(jn)))
    return shortest_path(A, directed=False, unweighted=True)


def far_weights(s, Wd: np.ndarray | None = None, keep: np.ndarray | None = None) -> dict:
    """T4: weights that reach across the body: a vertex carrying two bones more than FAR_HOPS links apart (a hip flap
    carried by the forearm that hung beside it in the A-pose; fingers stuck together). Which side is wrong is decided by
    the mesh, not the weights: each connected patch of such vertices belongs with the bone that most of the vertices
    round its edge follow, and every weight on a bone more than FAR_HOPS links from that one is dropped (the rest
    renormalised; a vertex left with nothing gets that bone). Returns the cleaned dense weights and where they were."""
    from scipy.sparse.csgraph import connected_components
    from . import topo
    from .weights import dense
    nj = len(s.joints)
    Wd = dense(s.J, s.W, nj) if Wd is None else np.array(Wd, float)
    D = bone_hops(s)
    top = Wd.argmax(1)
    used = Wd > FAR_WEIGHT
    # a vertex reaches across when two of its bones (above FAR_WEIGHT) lie more than FAR_HOPS apart
    far_v = np.zeros(len(Wd), bool)
    for k in range(nj):
        rows = used[:, k]
        if not rows.any():
            continue
        far_cols = D[k] > FAR_HOPS
        far_v |= rows & (used[:, far_cols].any(1))
    if keep is not None:
        far_v &= ~keep
    names = s.bone_names()
    W2 = Wd.copy()
    pairs: dict = {}
    X0 = s.pose()
    if far_v.any():
        _, vmap, Fw = topo.weld(X0, s.F, 1e-5)
        n = int(vmap.max()) + 1
        A = topo.adjacency(Fw, n)
        fw_ = np.zeros(n, bool)
        fw_[vmap[far_v]] = True
        sub = A[fw_][:, fw_]
        nc, lab_w = connected_components(sub, directed=False)
        ids = np.nonzero(fw_)[0]
        lab = np.full(n, -1)
        lab[ids] = lab_w
        # each welded vertex's main bone (the first original vertex standing for it)
        rep = np.zeros(n, np.int64)
        rep[vmap] = np.arange(len(vmap))
        top_w = top[rep]
        for c in range(nc):
            mem = ids[lab_w == c]
            ring = np.unique(A[mem].indices)
            ring = ring[~fw_[ring]]
            ref = int(np.bincount(top_w[ring], minlength=nj).argmax()) if len(ring) else int(
                np.bincount(top_w[mem], minlength=nj).argmax())
            orig = np.nonzero(np.isin(vmap, mem))[0]
            for v in orig:
                bad = (D[ref] > FAR_HOPS) & (W2[v] > 0)
                if bad.any():
                    for j in np.nonzero(bad & used[v])[0]:
                        k_ = f"{names[ref]} + {names[j]}"
                        pairs[k_] = pairs.get(k_, 0) + 1
                    W2[v, bad] = 0.0
                    if W2[v].sum() <= 1e-9:
                        W2[v, ref] = 1.0
    W2 /= np.maximum(W2.sum(1, keepdims=True), 1e-12)
    rows = np.nonzero(far_v)[0]
    where = None
    if len(rows):
        where = {"centre_m": np.round(X0[rows].mean(0), 3).tolist(),
                 "box_m": [np.round(X0[rows].min(0), 3).tolist(), np.round(X0[rows].max(0), 3).tolist()]}
    return {"W": W2, "vertices": int(len(rows)), "pairs": dict(sorted(pairs.items(), key=lambda kv: -kv[1])[:8]),
            "where": where}


OUT_SHARE = 1.6             # a vertex sticks out past this many times its bone's usual reach (90th percentile) ...
OUT_MORE_M = 0.06           # ... and at least this much further out
OUT_FAIL_VERTICES = 10      # body.gate fails from this many


def sticking_out(s, keep: np.ndarray | None = None) -> dict:
    """T4: geometry that sticks out of the body: a vertex further from its main bone's line than OUT_SHARE times that
    bone's usual reach and OUT_MORE_M more (a generated flap or blade: on the first subject 29 vertices at the left hip,
    36 cm from the hips' line where their flesh reaches 21). The hands, the head, the neck and the eyes are left out (a
    hand's fingers and a head's hair reach far by nature)."""
    names = s.bone_names()
    X = s.pose()
    dom = s.dominant()
    jp = s.joint_positions()
    kids: dict = {}
    for n in s.joints:
        p = s.parent.get(n)
        if p in s.joints:
            kids.setdefault(s.nodes[p]["name"], []).append(s.nodes[n]["name"])
    flag = np.zeros(len(X), bool)
    by_bone = []
    ok = body_only(s) if keep is None else keep
    for k, n in enumerate(names):
        v = np.nonzero((dom == k) & ok)[0]
        if len(v) < 200 or any(t in n for t in ("Hand", "Head", "Eye", "Neck", "Helper", "Cloth")):
            continue
        a = jp[n]
        ch = [c for c in kids.get(n, []) if not any(t in c for t in ("Helper", "Twist", "Cloth"))]
        b = np.mean([jp[c] for c in ch], 0) if ch else a
        ab = b - a
        t = np.clip(((X[v] - a) @ ab) / max(float(ab @ ab), 1e-12), 0, 1)
        d = np.linalg.norm(X[v] - (a + t[:, None] * ab), axis=1)
        p90 = float(np.percentile(d, 90))
        f = (d > OUT_SHARE * p90) & (d > p90 + OUT_MORE_M)
        if f.any():
            flag[v[f]] = True
            by_bone.append({"bone": n, "vertices": int(f.sum()), "reach_m": round(p90, 3),
                            "most_m": round(float(d[f].max()), 3), "at_m": np.round(X[v[f]].mean(0), 3).tolist()})
    by_bone.sort(key=lambda r: -r["vertices"])
    return {"vertices": int(flag.sum()), "by_bone": by_bone[:6], "flag": flag}
