"""Hands N1 to N3 (section 5.3 of the plan): find the wrists, graft the template hand, carry the skin.

N1  find   From the body's skeleton when it has one (its Hand, ForeArm and finger joints, Mixamo names), else from the
           mesh alone: each arm's far end is found, and the wrist is the narrowest cross-section between 6 and 14% of
           the body's height back from the fingertips.
N2  graft  The body is cut at each wrist (a plane across the forearm a little past the Hand joint; only the piece
           joined to the hand is taken off, so hair or a hip that lies beyond the plane stays). The template hand is
           placed on the body's own hand joints: one similarity from the template's wrist, knuckles and thumb base to
           the body's, then each finger bone turned and sized onto the body's finger bone by the template's own
           weights (its skinning), so the body's skeleton is kept exactly and the new fingers sit on its finger bones.
           The template's forearm stub is cut at a second plane just past the body's, its open edge shaped to the
           body's own wrist section angle by angle (the change eased out over the stub), and the two loops are bridged
           with a strip of triangles. The template's tested weights are renamed onto the body's bones and blended into
           the forearm's own over the stub.
N3  skin   The hand's colour: MakeHuman's CC0 skin picture (nails, creases, its light-free tone), each hand's part of it
           re-toned so its average is the body's own skin there (the hand the generator made, else the forearm), on
           one sheet for both hands (left half, right half). `"hands": "as made"` keeps a glove or gauntlet: no graft.

Methods written here (ledger: polysmith_hand_graft); the template's mesh, rig and weights are MakeHuman's (CC0).
"""
from __future__ import annotations

import numpy as np

from ..body import topo
from . import template as ht

SIDES = {"L": "Left", "R": "Right"}
KNUCKLE_PTS = ["Hand", "Index1", "Middle1", "Ring1", "Pinky1", "Thumb1"]
CUT_M = 0.004            # the body is cut this far past its Hand joint (towards the fingers)
GAP_M = 0.006            # the template is cut this much further on: the bridge's width
BLEND_M = 0.035          # the template's weights are eased into the forearm's over this much of the stub
SEG_SCALE = (0.78, 1.28)  # a finger bone is sized onto the body's by at most this much
TURN_WARN_DEG = 40.0


def find_joint(names, *want):
    from ..head.join import find_joint as fj           # the head join's own name matcher
    return fj(names, *want)


def _short(side: str, nm: str) -> str:
    """'Hand' -> 'LeftHand', 'Index1' -> 'LeftHandIndex1', 'ForeArm' -> 'LeftForeArm'."""
    S = SIDES[side]
    if nm in ("Hand", "ForeArm", "Arm", "Shoulder"):
        return S + nm
    return S + "Hand" + nm


# ------------------------------------------------------------------------------------------------ N1
def find(s, height_m: float | None = None) -> dict:
    """The wrists. `s` is a Skinned body (or a dict with P, F for a mesh with no skeleton)."""
    names = s.bone_names() if hasattr(s, "bone_names") else []
    out = {}
    if names:
        jp = s.joint_positions()
        for side in "LR":
            got = {}
            for nm in ["ForeArm", "Hand"] + [f"{f}{k}" for f in ht.FINGERS for k in (1, 2, 3)]:
                full = find_joint(names, _short(side, nm))
                if full:
                    got[nm] = {"bone": full, "at": jp[full]}
            if "Hand" not in got or "ForeArm" not in got:
                continue
            axis = got["Hand"]["at"] - got["ForeArm"]["at"]
            axis = axis / np.linalg.norm(axis)
            out[side] = {"route": "skeleton", "wrist": got["Hand"]["at"], "axis": axis,
                         "joints": {k: v["at"] for k, v in got.items()}, "bones": {k: v["bone"] for k, v in got.items()},
                         "fingers_found": sorted({k[:-1] for k in got if k[-1].isdigit()})}
        if out:
            return out
    # the mesh alone: the far end of each arm, the wrist the narrowest section behind it
    P = s.P if hasattr(s, "P") else np.asarray(s["P"])
    h = height_m or float(np.ptp(P[:, 1]))
    floor = P[:, 1].min()
    chest = P[(P[:, 1] > floor + 0.55 * h) & (P[:, 1] < floor + 0.8 * h)]
    cx = float(np.median(chest[:, 0])) if len(chest) else 0.0
    for side, sgn in (("L", 1), ("R", -1)):
        q = P[(P[:, 1] > floor + 0.3 * h) & ((P[:, 0] - cx) * sgn > 0.12 * h)]
        if len(q) < 50:
            continue
        tip = q[np.argmax((q[:, 0] - cx) * sgn - 0.3 * np.abs(q[:, 1] - np.median(q[:, 1])))]
        sh = np.array([cx + sgn * 0.11 * h, floor + 0.81 * h, np.median(chest[:, 2]) if len(chest) else 0.0])
        axis = tip - sh
        axis /= np.linalg.norm(axis)
        best = None
        for back in np.linspace(0.06, 0.14, 17) * h:
            c = tip - axis * back
            d = (P - c) @ axis
            ring = P[(np.abs(d) < 0.004 * h) & (np.linalg.norm(P - c, axis=1) < 0.06 * h)]
            if len(ring) < 8:
                continue
            r = float(np.median(np.linalg.norm((ring - c) - np.outer((ring - c) @ axis, axis), axis=1)))
            if best is None or r < best[0]:
                best = (r, c, back)
        if best:
            out[side] = {"route": "mesh", "wrist": best[1], "axis": axis, "joints": {"Hand": best[1]},
                         "wrist_radius_m": round(best[0], 4), "back_from_tip_m": round(float(best[2]), 4),
                         "fingers_found": []}
    return out


# ------------------------------------------------------------------------------------------------ N2 pieces
def _rot_between(u, v):
    u = u / np.linalg.norm(u)
    v = v / np.linalg.norm(v)
    c = float(np.dot(u, v))
    ax = np.cross(u, v)
    sn = float(np.linalg.norm(ax))
    if sn < 1e-9:
        if c > 0:
            return np.eye(3), 0.0
        p = np.cross(u, [1, 0, 0]) if abs(u[0]) < 0.9 else np.cross(u, [0, 1, 0])
        p /= np.linalg.norm(p)
        return 2 * np.outer(p, p) - np.eye(3), 180.0
    ax /= sn
    K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
    ang = np.arctan2(sn, c)
    return np.eye(3) + np.sin(ang) * K + (1 - np.cos(ang)) * K @ K, float(np.degrees(ang))


def _basis(axis):
    a = axis / np.linalg.norm(axis)
    e1 = np.cross(a, [0, 1, 0]) if abs(a[1]) < 0.9 else np.cross(a, [1, 0, 0])
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(a, e1)
    return a, e1, e2


def place_template(t: dict, body_joints: dict) -> dict:
    """The template hand on the body's joints: a similarity on wrist, knuckles and thumb base, then every finger bone
    onto the body's by the template's own skinning. Returns placed positions and what was done per bone."""
    from ..head.fit import similarity
    names = [n for n in KNUCKLE_PTS if n in body_joints and n in t["joints"]]
    if len(names) < 4:
        raise ValueError("the body's hand has too few joints to place a template hand on (needs the Hand joint and at "
                         "least three knuckles)")
    A = np.asarray([t["joints"][n] for n in names])
    B = np.asarray([body_joints[n] for n in names])
    s, R, tv = similarity(A, B)
    Q0 = s * t["P"] @ R.T + tv
    Jt = {k: s * R @ np.asarray(v) + tv for k, v in t["joints"].items()}
    resid = float(np.sqrt(((s * A @ R.T + tv - B) ** 2).sum(1).mean()))
    # per finger bone: the placed template segment onto the body's
    bones = t["bones"]
    T = {b: (np.eye(3), np.zeros(3), np.zeros(3)) for b in bones}     # x -> M (x - a) + A
    turns = {}
    for f in ht.FINGERS:
        prev_ratio = 1.0
        for k in (1, 2, 3):
            nm = f"{f}{k}"
            if nm not in bones or nm not in body_joints:
                continue
            a, b = Jt[nm], Jt[f"{f}{k + 1}"]
            A_ = body_joints[nm]
            nxt = f"{f}{k + 1}"
            if nxt in body_joints:
                B_ = body_joints[nxt]
            else:                                                  # the tip: the body's last bone's line, template length
                prv = body_joints.get(f"{f}{k - 1}")
                d = (A_ - prv) if prv is not None else (b - a)
                d = d / np.linalg.norm(d)
                B_ = A_ + d * np.linalg.norm(b - a) * prev_ratio
            Rk, ang = _rot_between(b - a, B_ - A_)
            ratio = float(np.clip(np.linalg.norm(B_ - A_) / max(np.linalg.norm(b - a), 1e-9), *SEG_SCALE))
            prev_ratio = ratio
            T[nm] = (Rk * ratio, a, A_)
            turns[nm] = {"turn_deg": round(ang, 1), "scale": round(ratio, 3)}
    Q = np.zeros_like(Q0)
    for c, b in enumerate(bones):
        M, a, A_ = T[b]
        if b in turns:
            Q += t["W"][:, c, None] * ((Q0 - a) @ M.T + A_)
        else:
            Q += t["W"][:, c, None] * Q0
    joints_placed = dict(Jt)
    for nm, (M, a, A_) in T.items():
        if nm in turns:
            joints_placed[nm] = A_
    return {"P": Q, "scale": float(s), "R": R, "t": tv, "knuckle_rms_m": round(resid, 4), "turns": turns,
            "joints": joints_placed,
            "warn": [f"{k} turned {v['turn_deg']} degrees to meet the body's bone" for k, v in turns.items()
                     if v["turn_deg"] > TURN_WARN_DEG]}


def _angles(P, c, e1, e2):
    d = P - c
    return np.arctan2(d @ e2, d @ e1)


def _radius_at(theta_q, theta, r):
    o = np.argsort(theta)
    th, rr = theta[o], r[o]
    th = np.r_[th[-1] - 2 * np.pi, th, th[0] + 2 * np.pi]
    rr = np.r_[rr[-1], rr, rr[0]]
    return np.interp(theta_q, th, rr)


def _bridge(Lb, Lt, ab, at_):
    """Zip two loops (vertex ids, each sorted by angle) into triangles: body loop Lb, template loop Lt."""
    ob, ot = np.argsort(ab), np.argsort(at_)
    Lb, Lt, ab, at_ = Lb[ob], Lt[ot], ab[ob], at_[ot]
    # start the template loop at the vertex nearest the body loop's first angle
    st = int(np.argmin(np.abs(np.angle(np.exp(1j * (at_ - ab[0]))))))
    Lt, at_ = np.roll(Lt, -st), np.roll(at_, -st)
    ub = np.unwrap(ab)
    ut = np.unwrap(at_)
    ut = ut - 2 * np.pi * np.round((ut[0] - ub[0]) / (2 * np.pi))
    nb, nt = len(Lb), len(Lt)
    i = j = 0
    tris = []
    while i < nb or j < nt:
        bi, bn = Lb[i % nb], Lb[(i + 1) % nb]
        tj, tn = Lt[j % nt], Lt[(j + 1) % nt]
        nb_ang = ub[(i + 1) % nb] + (2 * np.pi if i + 1 >= nb else 0)
        nt_ang = ut[(j + 1) % nt] + (2 * np.pi if j + 1 >= nt else 0)
        if j >= nt or (i < nb and nb_ang <= nt_ang):
            tris.append((bi, bn, tj))
            i += 1
        else:
            tris.append((bi, tn, tj))
            j += 1
    return np.asarray(tris, np.int64)


def graft_side(s, side: str, found: dict, t: dict, cut_m: float = CUT_M, gap_m: float = GAP_M,
               blend_m: float = BLEND_M, welded=None) -> dict:
    """One hand. Returns what the assembly needs: which body faces go, the new hand's vertices and faces, the bridge."""
    Pw, back, Fw, wfirst = welded
    wrist, axis = np.asarray(found["wrist"]), np.asarray(found["axis"])
    a, e1, e2 = _basis(axis)
    c = wrist + a * cut_m
    names = s.bone_names()
    # what goes: the body's piece past the plane that is joined to the hand and belongs to this arm's bones
    side_bones = {i for i, n in enumerate(names) if n.lower().split(":")[-1].startswith(SIDES[side].lower() + "hand")
                  or n.lower().split(":")[-1] == SIDES[side].lower() + "forearm"}
    dom = s.J[wfirst, s.W[wfirst].argmax(1)]
    d = (Pw - c) @ a
    reach = 0.32
    cand = (d > 0) & (np.linalg.norm(Pw - wrist, axis=1) < reach) & np.isin(dom, list(side_bones))
    sub = Fw[cand[Fw].all(1)]
    lab = topo.components(sub, len(Pw))
    seeds = np.nonzero(cand)[0]
    if not len(seeds):
        raise ValueError(f"nothing of the {SIDES[side].lower()} hand lies past the wrist")
    near = seeds[np.argmin(np.linalg.norm(Pw[seeds] - (wrist + a * 0.05), axis=1))]
    region = cand & (lab == lab[near])
    drop_w = region[Fw].any(1)
    keep_F = Fw[~drop_w]
    loops = topo.boundary_loops(keep_F)
    if not loops:
        raise ValueError("cutting the wrist left no open edge (the hand is not joined to the arm?)")
    Lb = min(loops, key=lambda L: float(np.linalg.norm(Pw[L].mean(0) - c)))
    if np.linalg.norm(Pw[Lb].mean(0) - c) > 0.06:
        raise ValueError("no open loop near the wrist after the cut")
    # the body's loop laid onto the plane
    Pw = Pw.copy()
    db = (Pw[Lb] - c) @ a
    Pw[Lb] -= np.outer(db, a)
    cb = Pw[Lb].mean(0)
    ab = _angles(Pw[Lb], cb, e1, e2)
    rb = np.linalg.norm((Pw[Lb] - cb) - np.outer((Pw[Lb] - cb) @ a, a), axis=1)
    # the template, placed
    pl = place_template(t, found["joints"])
    Q = pl["P"]
    ct = c + a * gap_m
    # cut the template's stub at ct (on its welded surface: base vertices)
    bF = t["base"][t["F"]]
    dq = (Q - ct) @ a
    keep_t = (dq[t["F"]] > 0).all(1)
    Ft = t["F"][keep_t]
    tl = topo.boundary_loops(t["base"][Ft])
    if not tl:
        raise ValueError("the template's stub did not open at the cut")
    # its loop: base ids -> one split id each
    first = {}
    for i, b in enumerate(t["base"]):
        first.setdefault(int(b), i)
    Lt_base = min(tl, key=lambda L: float(((Q[[first[int(x)] for x in L]] - ct) @ a).mean()))
    Lt = np.asarray([first[int(x)] for x in Lt_base], np.int64)
    # every split copy of a loop vertex moves with it
    loop_base = set(int(x) for x in Lt_base)
    Q = Q.copy()
    dl = (Q[Lt] - ct) @ a
    Q[Lt] -= np.outer(dl, a)
    ct_c = Q[Lt].mean(0)
    at_ = _angles(Q[Lt], ct_c, e1, e2)
    # shape the template's loop to the body's section, angle by angle, centred where the body's is
    target = np.zeros((len(Lt), 3))
    rt_want = _radius_at(at_, ab, rb)
    for k, th in enumerate(at_):
        target[k] = cb + a * gap_m + rt_want[k] * (np.cos(th) * e1 + np.sin(th) * e2)
    disp_loop = target - Q[Lt]
    # ease the change out over the stub: each template vertex takes its angle's loop displacement, fading with depth
    av = _angles(Q, ct_c, e1, e2)
    dv = (Q - ct) @ a
    fade = np.clip(1 - dv / max(blend_m, 1e-6), 0, 1) ** 2
    o = np.argsort(at_)
    th = np.r_[at_[o][-1] - 2 * np.pi, at_[o], at_[o][0] + 2 * np.pi]
    disp = np.zeros_like(Q)
    for ax_ in range(3):
        dd = disp_loop[o, ax_]
        disp[:, ax_] = np.interp(av, th, np.r_[dd[-1], dd, dd[0]])
    Q += disp * fade[:, None]
    # copies of loop vertices land on the very same point
    for i, b in enumerate(t["base"]):
        if int(b) in loop_base:
            Q[i] = Q[first[int(b)]]
    at_ = _angles(Q[Lt], ct_c, e1, e2)
    ab2 = _angles(Pw[Lb], cb, e1, e2)
    bridge = _bridge(Lb, Lt + 10_000_000, ab2, at_)          # template ids tagged; the assembly re-indexes them
    # how far each template vertex lies from the bridge, for the weights' blend
    return {"drop_welded_faces": drop_w, "Pw": Pw, "loop_body": Lb, "loop_tmpl": Lt, "Q": Q, "Ft": Ft,
            "bridge": bridge, "depth": dv, "place": pl, "cut_point": c, "axis": a,
            "radii": {"body_mean_m": round(float(rb.mean()), 4)},
            "removed_vertices": int(region.sum())}


# ------------------------------------------------------------------------------------------------ N3
def hand_sheet(s, sides_done: dict, side_templates: dict, removed: dict, skin_name: str = "young_caucasian_female",
               size: int = 1024) -> dict:
    """One sheet for both hands: each half MakeHuman's skin picture under that hand's UVs, re-toned to the body's skin."""
    from PIL import Image
    from ..head.render import sample
    pic = ht.skin_texture(skin_name)
    if pic is None:
        raise FileNotFoundError("no MakeHuman skin picture found (fetch.bat fetches templates\\makehuman)")
    mh = Image.open(pic).convert("RGB")
    W_, H_ = mh.size
    sheet = Image.new("RGB", (2 * size, size), (0, 0, 0))
    body_tex = None
    try:
        mats = s.g.j.get("materials", [])
        img = s.g.texture_image(mats[0], "baseColorTexture") if mats else None
        body_tex = None if img is None else np.asarray(img.convert("RGB"))
    except Exception:  # noqa: BLE001
        body_tex = None
    report = {"skin_picture": pic.name}
    for k, side in enumerate(("L", "R")):
        t = side_templates.get(side)
        if t is None:
            continue
        u0, v0, u1, v1 = t["skin_uv_box"]
        crop = mh.crop((int(u0 * W_), int(v0 * H_), int(np.ceil(u1 * W_)), int(np.ceil(v1 * H_)))).resize((size, size),
                                                                                                         Image.LANCZOS)
        arr = np.asarray(crop).astype(np.float64)
        # the template hand's own average colour (under its vertices' UVs)
        uvn = (t["UV"] - [u0, v0]) / [max(u1 - u0, 1e-9), max(v1 - v0, 1e-9)]
        mh_mean = np.median(sample(arr, uvn[:, 0], uvn[:, 1]), 0)
        target = None
        src = "none"
        if body_tex is not None and side in removed and len(removed[side]):
            cols = sample(body_tex, s.UV[removed[side], 0], s.UV[removed[side], 1])
            lum = cols @ [0.299, 0.587, 0.114]
            sat = cols.max(1) - cols.min(1)
            ok = (lum > 40) & (lum < 245) & (cols[:, 0] >= cols[:, 2]) & (sat < 120)
            if ok.sum() > 30:
                target = np.median(cols[ok], 0)
                src = f"the generated hand ({int(ok.sum())} of {len(cols)} vertices read as skin)"
        if target is None:
            target = mh_mean
            src = "MakeHuman's own tone (no skin found on the body's hand)"
        gain = np.clip(target / np.maximum(mh_mean, 1), 0.3, 3.0)
        out = np.clip(arr * gain, 0, 255).astype(np.uint8)
        sheet.paste(Image.fromarray(out), (k * size, 0))
        report[side] = {"tone_from": src, "target_rgb": np.round(target, 1).tolist(),
                        "template_rgb": np.round(mh_mean, 1).tolist(), "gain": np.round(gain, 3).tolist()}
    return {"image": sheet, "report": report}


def hand_uv(t: dict, side: str) -> np.ndarray:
    u0, v0, u1, v1 = t["skin_uv_box"]
    uvn = (t["UV"] - [u0, v0]) / [max(u1 - u0, 1e-9), max(v1 - v0, 1e-9)]
    uvn = np.clip(uvn, 0, 1)
    return np.c_[uvn[:, 0] * 0.5 + (0.0 if side == "L" else 0.5), uvn[:, 1]]


# ------------------------------------------------------------------------------------------------ N2: the whole body
def graft(s, sides=("L", "R"), found: dict | None = None, skin_name: str = "young_caucasian_female",
          cut_m: float = CUT_M, gap_m: float = GAP_M, blend_m: float = BLEND_M) -> dict:
    """Both hands onto a Skinned body. Returns the new body's primitives (for glbedit.write) and a report."""
    found = found or find(s)
    names = s.bone_names()
    Pw, back, Fw = topo.weld(s.P, s.F)
    wfirst = np.full(len(Pw), -1, np.int64)
    wfirst[back[::-1]] = np.arange(len(back))[::-1]
    welded = (Pw, back, Fw, wfirst)
    per = {}
    tmpls = {}
    report = {"sides": {}}
    drop_w = np.zeros(len(Fw), bool)
    for side in sides:
        if side not in found:
            report["sides"][side] = "no wrist found"
            continue
        if found[side].get("route") != "skeleton":
            report["sides"][side] = "found from the mesh alone: a graft needs the body's hand joints (rig it first)"
            continue
        t = ht.load(side)
        tmpls[side] = t
        g = graft_side(s, side, found[side], t, cut_m, gap_m, blend_m, welded=(Pw, back, Fw, wfirst))
        Pw = g["Pw"]                                           # the loop laid on the plane
        welded = (Pw, back, Fw, wfirst)
        drop_w |= g["drop_welded_faces"]
        per[side] = g
    if not per:
        raise ValueError("no hand was grafted: " + "; ".join(f"{k}: {v}" for k, v in report["sides"].items()))
    # the body's split faces that stay
    Fws = back[s.F]
    wkey = {tuple(sorted(f)): i for i, f in enumerate(Fw)}
    drop_split = np.zeros(len(s.F), bool)
    for i, f in enumerate(Fws):
        k = wkey.get(tuple(sorted(f)))
        if k is not None and drop_w[k]:
            drop_split[i] = True
    removed_vertices = {}
    for side in per:
        # the generated hand's own vertices (for the skin tone): the split vertices of dropped faces on this side
        cut = per[side]["cut_point"]
        a = per[side]["axis"]
        vv = np.unique(s.F[drop_split])
        removed_vertices[side] = vv[((s.P[vv] - cut) @ a > 0) & (np.linalg.norm(s.P[vv] - cut, axis=1) < 0.3)]
    keepF = s.F[~drop_split]
    used = np.unique(keepF)
    reB = -np.ones(len(s.P), np.int64)
    reB[used] = np.arange(len(used))
    P_body = Pw[back[used]]                                     # the loops laid on their planes reach every copy
    UV_body = s.UV[used]
    J_body, W_body = s.J[used], s.W[used]
    F_body = reB[keepF]
    mat_body = s.face_material[~drop_split]
    # dense weights help the blend; columns are skin joints
    nj = len(names)

    def dense(J, W):
        D = np.zeros((len(J), nj))
        for cc in range(J.shape[1]):
            np.add.at(D, (np.arange(len(J)), J[:, cc]), W[:, cc])
        return D
    hand_P, hand_UV, hand_W, hand_F = [], [], [], []
    bridge_F = []
    nbody = len(P_body)
    nh = 0
    for side, g in per.items():
        t = tmpls[side]
        cols = []
        for b in t["bones"]:
            nm = {"Arm": "ForeArm"}.get(b, b)
            full = find_joint(names, _short(side, nm)) or find_joint(names, _short(side, "Hand"))
            cols.append(names.index(full))
        Wt = np.zeros((len(t["P"]), nj))
        for ci, jc in enumerate(cols):
            Wt[:, jc] += t["W"][:, ci]
        # the stub's weights eased into the forearm's own (the body's loop vertex at each angle)
        Lb = g["loop_body"]
        bw = dense(s.J[wfirst[Lb]], s.W[wfirst[Lb]])
        a, e1, e2 = _basis(g["axis"])
        ab = _angles(Pw[Lb], Pw[Lb].mean(0), e1, e2)
        av = _angles(g["Q"], Pw[Lb].mean(0), e1, e2)
        nearest = np.argmin(np.abs(np.angle(np.exp(1j * (av[:, None] - ab[None, :])))), 1)
        u = np.clip(g["depth"] / max(blend_m, 1e-6), 0, 1)[:, None]
        Wt = u * Wt + (1 - u) * bw[nearest]
        # the kept part of the template
        usedT = np.unique(g["Ft"])
        reT = -np.ones(len(t["P"]), np.int64)
        reT[usedT] = np.arange(len(usedT)) + nh
        hand_P.append(g["Q"][usedT])
        hand_UV.append(hand_uv(t, side)[usedT])
        hand_W.append(Wt[usedT])
        hand_F.append(reT[g["Ft"]])
        # the bridge, in the hand's material: copies of the body's loop vertices (the body's weights, the hand's UV
        # at the same angle) and of the template's loop vertices (their own UV and weights). The sleeve or the
        # forearm's own colour ends at the body's loop; the strip is skin.
        br = g["bridge"]
        tmask = br >= 10_000_000
        tids = np.unique(br[tmask] - 10_000_000)
        bids = np.unique(br[~tmask])
        huv = hand_uv(t, side)
        start = nh + len(usedT)
        loc_t = {int(v): start + k for k, v in enumerate(tids)}
        loc_b = {int(v): start + len(tids) + k for k, v in enumerate(bids)}
        at_ = _angles(g["Q"][tids], Pw[Lb].mean(0), e1, e2)
        abb = _angles(Pw[bids], Pw[Lb].mean(0), e1, e2)
        nt_ = np.argmin(np.abs(np.angle(np.exp(1j * (abb[:, None] - at_[None, :])))), 1)
        hand_P.append(np.r_[g["Q"][tids], Pw[bids]])
        hand_UV.append(np.r_[huv[tids], huv[tids][nt_]])
        hand_W.append(np.r_[Wt[tids], dense(s.J[wfirst[bids]], s.W[wfirst[bids]])])
        F2 = np.zeros_like(br)
        for (r, cc) in zip(*np.nonzero(tmask)):
            F2[r, cc] = loc_t[int(br[r, cc] - 10_000_000)]
        for (r, cc) in zip(*np.nonzero(~tmask)):
            F2[r, cc] = loc_b[int(br[r, cc])]
        # the strip faces outwards
        bridge_F.append((F2, g))
        nh += len(tids) + len(bids)
        nh += len(usedT)
    Pbody_all, UVbody_all = P_body, UV_body
    Wbody_all = dense(J_body, W_body)
    Fbody_all = F_body
    HP = np.concatenate(hand_P)
    # the bridges, turned to face outwards
    for F2, g in bridge_F:
        a = g["axis"]
        cc_ = Pw[g["loop_body"]].mean(0)
        cen = HP[F2].mean(1)
        nrm = np.cross(HP[F2[:, 1]] - HP[F2[:, 0]], HP[F2[:, 2]] - HP[F2[:, 0]])
        rad = (cen - cc_) - np.outer((cen - cc_) @ a, a)
        flip = np.einsum("ij,ij->i", rad, nrm) < 0
        F2[flip] = F2[flip][:, ::-1]
        hand_F.append(F2)
    HP = np.concatenate(hand_P)
    HUV = np.concatenate(hand_UV)
    HW = np.concatenate(hand_W)
    HF = np.concatenate(hand_F)
    # normals over the joined surface (welded by position across the two materials)
    allP = np.r_[Pbody_all, HP]
    allF = np.r_[Fbody_all, HF + len(Pbody_all)]
    Pw2, back2, Fw2 = topo.weld(allP, allF, 2e-5)
    Nw = topo.vertex_normals(Pw2, Fw2)
    N_all = Nw[back2]
    from ..body.glbedit import dense_to_j4
    Jb, Wb = dense_to_j4(Wbody_all, np.arange(nj))
    Jh, Wh = dense_to_j4(HW, np.arange(nj))
    hand_mat = int(max(s.face_material.max(), 0) + 1)
    # one primitive per body material (the generated body has one), and the hands
    prims = []
    fm_all = mat_body
    for m in np.unique(fm_all):
        Fm = Fbody_all[fm_all == m]
        u_ = np.unique(Fm)
        re = -np.ones(len(Pbody_all), np.int64)
        re[u_] = np.arange(len(u_))
        prims.append({"mesh": "Body", "P": Pbody_all[u_], "N": N_all[u_], "UV": UVbody_all[u_], "J": Jb[u_],
                      "W": Wb[u_], "F": re[Fm], "material": int(m) if m >= 0 else None})
    prims.append({"mesh": "Body", "P": HP, "N": N_all[len(Pbody_all):], "UV": HUV, "J": Jh, "W": Wh, "F": HF,
                  "material": hand_mat, "role": "hands"})
    sheet = hand_sheet(s, per, tmpls, removed_vertices, skin_name)
    for side, g in per.items():
        report["sides"][side] = {"route": found[side]["route"], "cut_at_m": np.round(g["cut_point"], 4).tolist(),
                                 "body_vertices_removed": g["removed_vertices"],
                                 "knuckle_fit_rms_m": g["place"]["knuckle_rms_m"],
                                 "template_scale": round(g["place"]["scale"], 4),
                                 "finger_bones": g["place"]["turns"], "warnings": g["place"]["warn"],
                                 "wrist_radius_m": g["radii"]["body_mean_m"],
                                 "bridge_triangles": int(len(g["bridge"])),
                                 "hand_triangles": int(len(g["Ft"]))}
    report["skin"] = sheet["report"]
    return {"prims": prims, "hand_material": hand_mat, "hand_sheet": sheet["image"], "report": report,
            "found": found}
