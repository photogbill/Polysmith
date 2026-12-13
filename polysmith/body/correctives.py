"""body.correctives (B5b, section 5.4 of the plan): twist bones, then helper bones fitted from examples. Principal tier.

Plain linear skinning pinches elbows and knees and wrings the forearm flat when the hand turns. Two remedies, both made
by rule from the body itself and both played by the engine as ordinary bones:

Twist bones   One in each forearm and each thigh (`<Side>ForeArmTwist`, `<Side>UpLegTwist`), a child of that bone at
              its middle, pointing the same way. The forearm's flesh shares its weight with the twist bone, more of it
              towards the wrist; the twist bone takes `share` (0.5) of the hand's turn about the forearm's line (for a
              thigh, of the leg's turn about the thigh's line), so the wrist's turn is spread along the forearm.

Helper bones  Written here from Mukai's abstract (2015, "Example-based rigging of helper bones for linear blend
              skinning"; ledger key mukai_helper_bones, patent look recorded): pairs of a skeleton pose and the skin
              wanted in that pose go in; helper bones, their weights and a rule that drives each helper from the main
              skeleton come out. Here the skin wanted is the same body under dual-quaternion skinning, the deformer
              that keeps a bent or twisted limb's volume (the plan's "a better deformer"; Blender's Preserve Volume is
              the same skinning, so the examples are made on the processor without Blender). For each joint served
              (elbows, knees, shoulders): examples sweep its bend (and the shoulder's raise); `count` helper bones
              (2 by default) start at the joint, offset across the bend; the helpers' per-example transformations and
              the flesh's weights are fitted in turn (rigid transformations by Procrustes, weights by a small
              least-squares problem per vertex, convex, the joint's own bones kept in it); then each helper's
              translation, rotation (as a rotation vector) and scale is regressed linearly on the joint's bend and
              twist (cos, sin of each, the joint's own local rotation). The rule is written into the person's
              `correctives.json` for the engine side (section 9.2: the joint watched and the rule), and the helpers
              are posed by it in every clip of the .glb, so any player plays them.

    twist_bones(s, Wd, share)                 -> new bones, new weights, the rule
    fit_helpers(s, Wd, joints, count)         -> helpers, weights, rules, the fit's error before and after
"""
from __future__ import annotations

import numpy as np

from .skinned import apply as skin_apply, axis_angle, mat_quat, quat_mul

TWIST_SHARE = 0.5


def _u(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-12)


def _full(names, short):
    from ..head.join import find_joint
    return find_joint(names, short)


def _child(s, bone):
    jp = s.joint_positions()
    ch = [s.nodes[c].get("name") for c in s.nodes[s.by_name[bone]].get("children", [])]
    ch = [c for c in ch if c in jp]
    return ch[0] if ch else None


# ------------------------------------------------------------------------------------------------ twist bones
def twist_bones(s, Wd: np.ndarray, share: float = TWIST_SHARE) -> dict:
    """The twist bones' places, the forearms' and thighs' weights split with them, and the rule that drives them."""
    names = s.bone_names()
    jp = s.joint_positions()
    new, rules = [], []
    W = np.hstack([Wd, np.zeros((len(Wd), 4))])
    col = Wd.shape[1]
    for side in ("Left", "Right"):
        for limb, end, driver in (("ForeArm", "Hand", "Hand"), ("UpLeg", "Leg", "Leg")):
            b = _full(names, f"{side}{limb}")
            e = _full(names, f"{side}{end}")
            dr = _full(names, f"{side}{driver}")
            if not (b and e):
                continue
            a0, a1 = jp[b], jp[e]
            ax = _u(a1 - a0)
            bi = names.index(b)
            t = np.clip(((s.P - a0) @ ax) / max(np.linalg.norm(a1 - a0), 1e-9), 0, 1)
            # the flesh on this bone gives part of its weight to the twist bone, more towards the far end
            moved = Wd[:, bi] * np.clip((t - 0.15) / 0.85, 0, 1) * 0.85
            W[:, bi] -= moved
            W[:, col] = moved
            name = b.replace(limb, limb + "Twist")
            new.append({"name": name, "parent": b, "head": ((a0 + a1) / 2).tolist(), "axis": ax.tolist(),
                        "column": col})
            rules.append({"bone": name, "kind": "twist", "watches": dr if limb == "ForeArm" else e,
                          "about": "the parent's own line (head to child)", "share": share,
                          "rule": f"rotation = slerp(identity, swing-twist split of {dr if limb == 'ForeArm' else e}'s "
                                  f"local rotation about the {limb} line: its twist part, {share})"})
            col += 1
    return {"bones": new, "W": W[:, :col], "rules": rules}


def swing_twist(q, axis_local):
    """Split a local rotation into swing and twist about an axis (in the same local frame); returns the twist."""
    q = np.asarray(q, float)
    a = _u(axis_local)
    p = np.dot(q[:3], a) * a
    t = np.r_[p, q[3]]
    n = np.linalg.norm(t)
    return np.array([0, 0, 0, 1.0]) if n < 1e-9 else t / n


def twist_rotation(s, rule: dict, child_local_q, parent_bone: str) -> np.ndarray:
    """The twist bone's local rotation for a driver's local rotation (the engine side's rule, the same numbers)."""
    W = s.rest_world()
    Rp = W[parent_bone][:3, :3] / np.linalg.norm(W[parent_bone][:3, :3], axis=0, keepdims=True)
    Rc = W[rule["watches"]][:3, :3] / np.linalg.norm(W[rule["watches"]][:3, :3], axis=0, keepdims=True)
    ax_world = _u(W[rule["watches"]][:3, 3] - W[parent_bone][:3, 3])
    tw = swing_twist(child_local_q, Rc.T @ ax_world)
    ang = 2 * np.arctan2(np.linalg.norm(tw[:3]), tw[3])
    axis_c = tw[:3] / max(np.linalg.norm(tw[:3]), 1e-12)
    axis_p = Rp.T @ (Rc @ axis_c)
    return axis_angle(axis_p, np.degrees(ang) * rule["share"])


# ------------------------------------------------------------------------------------------------ helper bones
JOINTS = {   # joint served: (the bone that bends, its parent, the bend's direction at rest, sweep degrees)
    "elbow": ("ForeArm", "Arm", (0, 0, 1), (0, 30, 60, 90, 120, 140)),
    "knee": ("Leg", "UpLeg", (0, 0, -1), (0, 30, 60, 90, 120, 140)),
    "shoulder": ("Arm", "Shoulder", (0, 1, 0), (-60, -30, 0, 30, 60, 90)),
}


def _procrustes(A, B, w):
    """Rigid R, t minimising sum w |R A + t - B|^2."""
    w = w / max(w.sum(), 1e-12)
    ma, mb = w @ A, w @ B
    C = ((B - mb) * w[:, None]).T @ (A - ma)
    U, _, Vt = np.linalg.svd(C)
    D = np.eye(3)
    D[2, 2] = np.sign(np.linalg.det(U @ Vt))
    R = U @ D @ Vt
    return R, mb - R @ ma


def _features(q) -> np.ndarray:
    """A joint's local rotation as regression features: its rotation vector, and that vector's squares (bends are not
    symmetric), and a constant."""
    q = np.asarray(q, float)
    if q[3] < 0:
        q = -q
    ang = 2 * np.arctan2(np.linalg.norm(q[:3]), q[3])
    v = q[:3] / max(np.linalg.norm(q[:3]), 1e-12) * ang
    return np.r_[v, v ** 2, 1.0]


def fit_helpers(s, Wd: np.ndarray, joints=("elbow", "knee", "shoulder"), count: int = 2, iters: int = 6,
                radius_share: float = 0.07, fold: dict | None = None) -> dict:
    """Helper bones from examples, per side and joint served. Wd may carry extra columns past the skin's joints (the
    twist bones): `fold` names each one's parent joint, which it follows in the examples (no hand turns in them)."""
    from . import checks
    names = s.bone_names()
    jp = s.joint_positions()
    h = float(np.ptp(s.P[:, 1]))
    nj = Wd.shape[1]
    nsk = len(names)
    Fold = np.zeros((nj, nsk))
    Fold[np.arange(min(nj, nsk)), np.arange(min(nj, nsk))] = 1
    for c, pj in (fold or {}).items():
        Fold[int(c), int(pj)] = 1
    helpers, rules, report = [], [], {}
    W_all = np.hstack([Wd, np.zeros((len(Wd), 2 * 3 * count))])
    col = nj
    for side in ("Left", "Right"):
        for jn in joints:
            bend_b, par_b, dir_, sweep = JOINTS[jn]
            b = _full(names, f"{side}{bend_b}")
            p = _full(names, f"{side}{par_b}")
            if not (b and p):
                continue
            centre = jp[b]
            region = np.nonzero(np.linalg.norm(s.P - centre, axis=1) < radius_share * h)[0]
            if len(region) < 50:
                continue
            ex_rot, ex_target, ex_feat = [], [], []
            for deg in sweep:
                for tw in (0.0, 35.0, -35.0) if jn == "elbow" else (0.0,):
                    q = checks.bend_toward(s, b, dir_, float(deg))
                    if tw:
                        q = quat_mul(q, checks.twist(s, b, tw))
                    rot = {b: q}
                    M = s.skin_matrices(None, 0.0, rot)
                    tgt = skin_apply(M, s.P[region], s.J[region], s.W[region], dq=True)
                    ex_rot.append(M)
                    ex_target.append(tgt)
                    ex_feat.append(_features(q))
            E = len(ex_rot)
            X0 = s.P[region]
            Wr = Wd[region]
            Wsk = Wr @ Fold                                       # the same weights on the skin's own joints
            # linear skinning's own error before
            lbs = [skin_apply(M, X0, s.J[region], s.W[region]) for M in ex_rot]
            err0 = float(np.mean([np.sqrt(((l - t) ** 2).sum(1)).mean() for l, t in zip(lbs, ex_target)]))
            # helpers start at the joint, one in front of the bend and one behind it (or spread round it)
            bend_dir = _u(np.cross(_u(jp[_child(s, b)] - centre) if _child(s, b) else [0, 1, 0], dir_))
            starts = [centre + bend_dir * 0.02 * k for k in np.linspace(-1, 1, count)] if count > 1 else [centre]
            # per example, each helper's rigid transformation; start with the joint's own bone's
            T = np.zeros((E, count, 4, 4))
            for e in range(E):
                T[e, :] = ex_rot[e][names.index(b)]
            Wh = np.zeros((len(region), count))
            # the main bones' part of each vertex, kept; helpers take a share of the joint's own two bones
            Wm = Wsk.copy()
            Ph = np.c_[X0, np.ones(len(X0))]
            for _it in range(iters):
                # 1. weights: per vertex, the share given to helpers (least squares, convex, at most 0.6 in all)
                base = np.stack([np.einsum("nb,nbi->ni", Wm, np.einsum("bij,nj->nbi", M[:, :3, :], Ph)) for M in ex_rot])
                hel = np.stack([np.einsum("hij,nj->nhi", T[e][:, :3, :], Ph) for e in range(E)])   # (E,n,h,3)
                # residual target r = target - base; model r ~ sum_h a_h (hel_h - base)
                R_ = np.stack(ex_target) - base                                                     # (E,n,3)
                D = hel - base[:, :, None, :]                                                       # (E,n,h,3)
                A = np.einsum("enhi,enki->nhk", D, D) + 1e-6 * np.eye(count)
                bvec = np.einsum("enhi,eni->nh", D, R_)
                a = np.linalg.solve(A, bvec[..., None])[..., 0]
                a = np.clip(a, 0, None)
                tot = a.sum(1, keepdims=True)
                a = np.where(tot > 0.6, a * 0.6 / np.maximum(tot, 1e-12), a)
                Wh = a
                # 2. transformations: each helper per example, rigid, fitted to what its vertices still miss
                for e in range(E):
                    for k in range(count):
                        wk = Wh[:, k]
                        if wk.sum() < 1e-3:
                            continue
                        others = base[e] * (1 - Wh.sum(1, keepdims=True)) + sum(
                            Wh[:, [kk]] * hel[e][:, kk] for kk in range(count) if kk != k)
                        # vertex positions this helper should carry them to
                        want = (ex_target[e] - others) / np.maximum(wk[:, None], 1e-6)
                        sel = wk > 0.02
                        if sel.sum() < 6:
                            continue
                        Rk, tk = _procrustes(X0[sel], want[sel], wk[sel] ** 2)
                        T[e, k, :3, :3] = Rk
                        T[e, k, :3, 3] = tk
            final = np.stack([base[e] * (1 - Wh.sum(1, keepdims=True)) + np.einsum("nh,nhi->ni", Wh, np.stack(
                [np.einsum("ij,nj->ni", T[e, k, :3, :], Ph) for k in range(count)], 1)) for e in range(E)])
            err1 = float(np.mean(np.sqrt(((final - np.stack(ex_target)) ** 2).sum(2)).mean(1)))
            # 3. the rule: each helper's transformation (relative to its parent bone's) regressed on the joint's rotation,
            #    through the rest (no constant term: at rest every helper is exactly where it was put, so a pose the
            #    joint does not bend in leaves it alone), each output clamped to a sane reach
            Fm = np.stack(ex_feat)                                                 # (E, f)
            rest_e = int(np.argmin(np.abs(Fm[:, :3]).sum(1)))
            F0 = Fm[:, :-1] - Fm[rest_e, :-1]
            parent_i = names.index(b)
            P0 = np.eye(4)
            P0[:3, 3] = centre                                   # a frame at the joint, world axes: rules stay small
            iP0 = np.linalg.inv(P0)
            coefs = []
            for k in range(count):
                Y = []
                for e in range(E):
                    rel = iP0 @ np.linalg.inv(ex_rot[e][parent_i]) @ T[e, k] @ P0
                    q = mat_quat(rel[:3, :3])
                    if q[3] < 0:                       # the short way round (a helper turns well under half a turn)
                        q = -q
                    ang = 2 * np.arctan2(np.linalg.norm(q[:3]), q[3])
                    rv = q[:3] / max(np.linalg.norm(q[:3]), 1e-12) * ang
                    Y.append(np.r_[rel[:3, 3], rv])
                Y = np.asarray(Y)
                Y = Y - Y[rest_e]
                lam = 1e-3
                c6 = np.linalg.solve(F0.T @ F0 + lam * np.eye(F0.shape[1]), F0.T @ Y)        # (f-1, 6)
                coefs.append(np.vstack([c6, np.zeros((1, 6))]))
            # 4. kept only if the helpers, driven by their rules, beat plain skinning on the examples
            def rule_T(e, k):
                y = Fm[e] @ coefs[k]
                y[:3] = np.clip(y[:3], -0.05, 0.05)
                ang = float(np.linalg.norm(y[3:]))
                if ang > np.radians(HELPER_TURN_MOST_DEG):
                    y[3:] *= np.radians(HELPER_TURN_MOST_DEG) / ang
                    ang = np.radians(HELPER_TURN_MOST_DEG)
                q = axis_angle(y[3:] / max(ang, 1e-12), np.degrees(ang)) if ang > 1e-9 else np.array([0, 0, 0, 1.0])
                from .skinned import quat_mat
                rel = np.eye(4)
                rel[:3, :3] = quat_mat(q)
                rel[:3, 3] = y[:3]
                return ex_rot[e][parent_i] @ P0 @ rel @ iP0
            ruled = np.stack([base[e] * (1 - Wh.sum(1, keepdims=True)) + np.einsum("nh,nhi->ni", Wh, np.stack(
                [np.einsum("ij,nj->ni", rule_T(e, k)[:3, :], Ph) for k in range(count)], 1)) for e in range(E)])
            err2 = float(np.mean(np.sqrt(((ruled - np.stack(ex_target)) ** 2).sum(2)).mean(1)))
            key = f"{side} {jn}"
            if err2 > err0 * 0.9:
                report[key] = {"examples": E, "vertices": int(len(region)), "helpers": 0,
                               "error_mm_linear": round(err0 * 1000, 2), "error_mm_fitted": round(err1 * 1000, 2),
                               "error_mm_by_rule": round(err2 * 1000, 2),
                               "dropped": "driven by their rule the helpers did not beat plain skinning"}
                continue
            for k in range(count):
                name = f"{side}{bend_b}Helper{k + 1}"
                helpers.append({"name": name, "parent": b, "head": starts[k].tolist(), "joint": jn, "column": col})
                rules.append({"bone": name, "kind": "helper", "watches": b, "features": "rotvec(3), rotvec^2(3), 1",
                              "pivot": centre.tolist(),
                              "outputs": "translation (3, metres) and rotation vector (3) of the helper's motion over the "
                                         "watched bone's, in a frame at `pivot` (the joint at rest) with the model's axes; "
                                         f"translation clamped to 5 cm, rotation to {HELPER_TURN_MOST_DEG:g} degrees",
                              "coef": np.round(coefs[k], 6).tolist()})
                W_all[region, col] = Wh[:, k]
                col += 1
            # the main bones give up what the helpers took
            keep = 1 - Wh.sum(1, keepdims=True)
            W_all[region, :nj] = Wr * keep
            report[key] = {"examples": E, "vertices": int(len(region)), "helpers": count,
                           "error_mm_linear": round(err0 * 1000, 2), "error_mm_fitted": round(err1 * 1000, 2),
                           "error_mm_by_rule": round(err2 * 1000, 2)}
    return {"helpers": helpers, "W": W_all[:, :col], "rules": rules, "report": report}


# a helper may turn as far as its joint bends: the knee's examples reach 140 degrees and its helper's rule asked 120 at
# the deep squat's 135; held to 90 (build 4's first value) it pulled the knee's front into stretched folds (120 edges
# past 2.5 times their length in the deep squat against 35 at 150)
HELPER_TURN_MOST_DEG = 150.0


def clamp_rule(y):
    """A helper's rule output kept within reach: 5 cm, HELPER_TURN_MOST_DEG (as when it was judged)."""
    y = np.array(y, float)
    y[:3] = np.clip(y[:3], -0.05, 0.05)
    ang = float(np.linalg.norm(y[3:]))
    if ang > np.radians(HELPER_TURN_MOST_DEG):
        y[3:] *= np.radians(HELPER_TURN_MOST_DEG) / ang
    return y


def apply_rules(s, rot: dict, rules: dict) -> tuple[dict, dict]:
    """A pose given as local turns over the rest (rot) with its twist and helper bones set by their rules: the turns to
    add (over the rest) and the helpers' local translations (set outright). What the engine-side script does each
    frame, and what every clip has baked in."""
    rot = dict(rot)
    trn = {}
    if not rules:
        return rot, trn
    q_of = lambda b: np.asarray(rot.get(b, [0, 0, 0, 1.0]), float)
    W = s.rest_world()
    for r in rules.get("twist", []):
        bone = r["bone"]
        par = next((b["parent"] for b in rules.get("bones", []) if b["name"] == bone), None)
        if par is None or bone not in s.by_name:
            continue
        q = twist_rotation(s, r, q_of(r["watches"]), par)
        rot[bone] = q
    for r in rules.get("helpers", []):
        bone = r["bone"]
        b = next((x for x in rules.get("bones", []) if x["name"] == bone), None)
        if b is None or bone not in s.by_name:
            continue
        y = clamp_rule(_features(q_of(r["watches"])) @ np.asarray(r["coef"]))
        ang = float(np.linalg.norm(y[3:]))
        q = axis_angle(y[3:] / max(ang, 1e-12), np.degrees(ang)) if ang > 1e-9 else np.array([0, 0, 0, 1.0])
        from .skinned import quat_mat
        rel = np.eye(4)
        rel[:3, :3] = quat_mat(q)
        rel[:3, 3] = y[:3]
        Wp = W[b["parent"]]
        H0 = np.array(Wp)
        H0[:3, 3] = b["head"]
        P0 = np.eye(4)
        P0[:3, 3] = r.get("pivot", [0, 0, 0])
        local = np.linalg.inv(Wp) @ P0 @ rel @ np.linalg.inv(P0) @ H0
        R = local[:3, :3] / np.linalg.norm(local[:3, :3], axis=0, keepdims=True)
        rot[bone] = mat_quat(R)          # a helper's own rest turn is none (glbedit gives it a place only)
        trn[bone] = local[:3, 3]
    return rot, trn
