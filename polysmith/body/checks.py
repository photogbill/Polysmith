"""The measurements of the gate's hands and body sets (section 9.1 of the plan), on the processor, from the very .glb
the game loads (Skinned plays its skin exactly as glTF says). The engine draws the stills; these numbers come first, and
no look can overrule a failed one.

Hands  fingers crossing each other   a vertex of one finger inside another finger's flesh (each finger bone is a capsule
                                     as thick as its own vertices are at rest, 80% of it)
       volume lost at the knuckles   round each knuckle, the flesh's mean distance from the bones' line, posed against at
                                     rest (1 - posed / rest)
Body   volume lost at elbow, knee, shoulder   the same, round those joints, in the poses that bend them
       parts crossing                a limb's vertices inside the torso or the other leg (capsules, as above)
       feet sliding                  in a walk or run, a planted foot's speed along the ground against the motion's own
                                     ground speed (in-place loops move the planted foot backwards at that speed)

Every pose is built by rule from the body's own skeleton (`pose_rotations`): from its rest, which may be a T or an A.
"""
from __future__ import annotations

import numpy as np

from . import topo
from .skinned import quat_mul

LIMITS = {"knuckle_volume_lost": 0.30, "joint_volume_lost": 0.30, "finger_crossing_vertices": 12,
          "parts_crossing_vertices": 60, "foot_slide_share": 0.35}


def _u(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-12)


def _seg_dist(X, a, b):
    ab = b - a
    t = np.clip(((X - a) @ ab) / max(float(ab @ ab), 1e-12), 0, 1)
    return np.linalg.norm(X - (a + t[:, None] * ab), axis=1)


def _full(names, short):
    from ..head.join import find_joint
    return find_joint(names, short)


# ------------------------------------------------------------------------------------------------ poses by rule
def bend_toward(s, bone: str, target_dir, deg: float) -> np.ndarray:
    """The local rotation that swings a bone `deg` towards a direction (world, at rest)."""
    jp = s.joint_positions()
    child = [s.nodes[c].get("name") for c in s.nodes[s.by_name[bone]].get("children", [])]
    child = [c for c in child if c in jp]
    d = _u(jp[child[0]] - jp[bone]) if child else _u(jp[bone] - jp[s.parent_name(bone)])
    ax = np.cross(d, _u(target_dir))
    if np.linalg.norm(ax) < 1e-6:
        ax = np.cross(d, [0, 0, 1.0])
    return s.local_turn(bone, _u(ax), deg)


def twist(s, bone: str, deg: float) -> np.ndarray:
    jp = s.joint_positions()
    child = [s.nodes[c].get("name") for c in s.nodes[s.by_name[bone]].get("children", [])]
    child = [c for c in child if c in jp]
    d = _u(jp[child[0]] - jp[bone]) if child else np.array([0, 1.0, 0])
    return s.local_turn(bone, d, deg)


def arm_down_angle(s, side: str) -> float:
    """How far the rest pose's upper arm already hangs below level (0 for a T-pose, about 45 for an A-pose)."""
    names = s.bone_names()
    jp = s.joint_positions()
    a, f = _full(names, f"{side}Arm"), _full(names, f"{side}ForeArm")
    d = _u(jp[f] - jp[a])
    return float(np.degrees(np.arcsin(np.clip(-d[1], -1, 1))))


def pose_rotations(s, pose: str) -> dict:
    """The body set's poses, from the body's own rest."""
    names = s.bone_names()
    B = lambda short: _full(names, short)
    rot: dict = {}

    def add(bone, q):
        if bone:
            rot[bone] = quat_mul(rot[bone], q) if bone in rot else q
    if pose in ("a_pose", "arms_up"):
        for side in ("Left", "Right"):
            now = arm_down_angle(s, side)
            want = 45.0 if pose == "a_pose" else -80.0
            add(B(f"{side}Arm"), bend_toward(s, B(f"{side}Arm"), [0, -1, 0], want - now))
    elif pose == "deep_squat":
        for side in ("Left", "Right"):
            add(B(f"{side}UpLeg"), bend_toward(s, B(f"{side}UpLeg"), [0, 0, 1], 115))
            add(B(f"{side}Leg"), bend_toward(s, B(f"{side}Leg"), [0, 0, -1], 135))
            add(B(f"{side}Foot"), bend_toward(s, B(f"{side}Foot"), [0, 1, 0], 20))
            add(B(f"{side}Arm"), bend_toward(s, B(f"{side}Arm"), [0, 0, 1], 60))
        add(B("Spine"), bend_toward(s, B("Spine"), [0, 0, 1], 20))
    elif pose == "sit":
        for side in ("Left", "Right"):
            add(B(f"{side}UpLeg"), bend_toward(s, B(f"{side}UpLeg"), [0, 0, 1], 90))
            add(B(f"{side}Leg"), bend_toward(s, B(f"{side}Leg"), [0, 0, -1], 90))
            now = arm_down_angle(s, side)
            add(B(f"{side}Arm"), bend_toward(s, B(f"{side}Arm"), [0, -1, 0], 70 - now))
    elif pose == "twist":
        for b in ("Spine", "Spine1", "Spine2"):
            add(B(b), twist(s, B(b), 18))
        for side in ("Left", "Right"):
            add(B(f"{side}ForeArm"), twist(s, B(f"{side}ForeArm"), 80 if side == "Left" else -80))
    elif pose == "elbows_knees":
        for side in ("Left", "Right"):
            add(B(f"{side}ForeArm"), bend_toward(s, B(f"{side}ForeArm"), [0, 0, 1], 130))
            add(B(f"{side}Leg"), bend_toward(s, B(f"{side}Leg"), [0, 0, -1], 120))
            add(B(f"{side}UpLeg"), bend_toward(s, B(f"{side}UpLeg"), [0, 0, 1], 40))
    elif pose == "rest":
        pass
    else:
        raise KeyError(f"no body pose {pose!r}")
    return {k: v for k, v in rot.items() if k}


BODY_POSES = ["a_pose", "deep_squat", "arms_up", "twist", "sit", "elbows_knees"]


# ------------------------------------------------------------------------------------------------ volume round a joint
def joint_volume(s, X, joint: str, parent: str, child: str | None, rot: dict, radius: float,
                 Xrest: np.ndarray | None = None, trn: dict | None = None) -> dict:
    """1 - (posed / rest) mean distance of the flesh round `joint` from the bones' line (parent->joint->child). The
    flesh is every vertex near the joint on the joint's own bones (its twist and helper bones counted as its own)."""
    jr = s.joint_positions()
    jp = s.joint_positions(None, 0.0, rot, trn=trn)
    names = s.bone_names()
    ji = names.index(joint)
    pi_ = names.index(parent) if parent in names else -1
    Xr = s.P if Xrest is None else Xrest
    near = np.linalg.norm(Xr - jr[joint], axis=1) < radius
    own = [ji] + [i for i, n in enumerate(names) if n.startswith(joint) and n != joint] \
        + [i for i, n in enumerate(names) if n.endswith(joint.split(":")[-1] + "Helper1") or n.endswith(joint.split(":")[-1] + "Helper2")]
    wj = (s.W * np.isin(s.J, own)).sum(1)
    pown = [pi_] + [i for i, n in enumerate(names) if parent and n.startswith(parent + "Twist")]
    wp = (s.W * np.isin(s.J, pown)).sum(1) if pi_ >= 0 else np.zeros(len(s.P))
    sel = near & (wj > 0.05) & (wj + wp > 0.6)
    if sel.sum() < 6:
        return {"vertices": int(sel.sum()), "lost": None}

    def line_d(Y, J_):
        d = _seg_dist(Y, J_[parent], J_[joint])
        if child and child in J_:
            d = np.minimum(d, _seg_dist(Y, J_[joint], J_[child]))
        return d
    r0 = line_d(Xr[sel], jr)
    r1 = line_d(X[sel], jp)
    lost = float(1 - r1.mean() / max(r0.mean(), 1e-9))
    return {"vertices": int(sel.sum()), "lost": round(lost, 3), "rest_mm": round(float(r0.mean()) * 1000, 1),
            "posed_mm": round(float(r1.mean()) * 1000, 1)}


# ------------------------------------------------------------------------------------------------ capsules
def _capsules(s, groups: dict, rot: dict, shrink: float = 0.8) -> dict:
    """groups: name -> list of (bone, end_bone or None). Each part's capsules posed, radii from its rest flesh."""
    jr = s.joint_positions()
    jp = s.joint_positions(None, 0.0, rot)
    names = s.bone_names()
    dom = s.dominant()
    caps = {}
    for g, segs in groups.items():
        cl = []
        for bone, end in segs:
            if bone not in names:
                continue
            bi = names.index(bone)
            mine = dom == bi
            if mine.sum() < 4:
                continue
            a0 = jr[bone]
            if end and end in jr:
                b0, b1 = jr[end], jp[end]
            else:                                              # the last bone: as far as its own flesh reaches
                par = s.parent_name(bone)
                dd = _u(jr[bone] - jr[par]) if par in jr else np.array([0, 1.0, 0])
                ext = float(np.percentile((s.P[mine] - a0) @ dd, 90))
                b0 = a0 + dd * max(ext, 0.005)
                M0 = s.world()[s.by_name[bone]]
                M1 = s.world(None, 0.0, rot)[s.by_name[bone]]
                b1 = (M1 @ np.linalg.inv(M0) @ np.r_[b0, 1])[:3]
            r = float(np.median(_seg_dist(s.P[mine], a0, b0))) * shrink
            cl.append((jp[bone], b1, r, bi))
        caps[g] = cl
    return caps


def crossing(s, X, groups: dict, rot: dict, members: dict, ignore: set | None = None, shrink: float = 0.8) -> dict:
    """How many vertices of each part lie inside another part's capsules. members: part -> vertex mask."""
    caps = _capsules(s, groups, rot, shrink)
    out = {}
    for a, ma in members.items():
        for b, cl in caps.items():
            if a == b or (ignore and (a, b) in ignore):
                continue
            inside = np.zeros(int(ma.sum()), bool)
            Y = X[ma]
            for (p, q, r, _) in cl:
                inside |= _seg_dist(Y, p, q) < r
            n = int(inside.sum())
            if n:
                out[f"{a} in {b}"] = n
    return out


# ------------------------------------------------------------------------------------------------ hands
def hand_checks(s, pose: str, sides=("L", "R")) -> dict:
    from ..hands import poses as hp, graft as hg
    rot = hp.rotations(s, pose, sides)
    X = s.pose(None, 0.0, rot)
    names = s.bone_names()
    dom = s.dominant()
    res = {"pose": pose, "sides": {}}
    worst_k, worst_x = 0.0, 0
    for side in sides:
        S = hg.SIDES[side]
        full = lambda nm: hg.find_joint(names, hg._short(side, nm))
        groups, members = {}, {}
        for f in ["Thumb", "Index", "Middle", "Ring", "Pinky"]:
            bones = [full(f"{f}{k}") for k in (1, 2, 3)]
            if not all(bones):
                continue
            groups[f] = [(bones[0], bones[1]), (bones[1], bones[2]), (bones[2], None)]
            ids = [names.index(b) for b in bones[1:]]          # the outer two bones' flesh (the base is the palm's)
            members[f] = np.isin(dom, ids)
        ignore = {("Thumb", "Index"), ("Index", "Thumb")} if pose in ("fist", "point") or pose.startswith("grip") else set()
        cx = crossing(s, X, groups, rot, members, ignore)
        kn = {}
        for f in ["Index", "Middle", "Ring", "Pinky", "Thumb"]:
            for k in (1, 2, 3):
                j = full(f"{f}{k}")
                if not j:
                    continue
                par = full("Hand") if k == 1 else full(f"{f}{k - 1}")
                ch = full(f"{f}{k + 1}") if k < 3 else None
                v = joint_volume(s, X, j, par, ch, rot, radius=0.014)
                if v["lost"] is not None:
                    kn[f"{f}{k}"] = v
        lost = max((v["lost"] for v in kn.values()), default=0.0)
        worst_k = max(worst_k, lost)
        worst_x = max([worst_x] + list(cx.values()))
        res["sides"][S] = {"fingers_crossing": cx, "knuckles": kn, "worst_knuckle_volume_lost": round(lost, 3)}
    fails = []
    if worst_k > LIMITS["knuckle_volume_lost"]:
        fails.append(f"{pose}: volume lost at a knuckle {worst_k:.2f} (limit {LIMITS['knuckle_volume_lost']})")
    if worst_x > LIMITS["finger_crossing_vertices"]:
        fails.append(f"{pose}: fingers crossing ({worst_x} vertices inside another finger; limit "
                     f"{LIMITS['finger_crossing_vertices']})")
    res["fails"] = fails
    return res


# ------------------------------------------------------------------------------------------------ body
def body_checks(s, pose: str, rules: dict | None = None) -> dict:
    """rules: the person's correctives.json (twist and helper bones set by their rules in the pose, as in the engine)."""
    rot = pose_rotations(s, pose)
    trn = {}
    if rules:
        from .correctives import apply_rules
        rot, trn = apply_rules(s, rot, rules)
    X = s.pose(None, 0.0, rot, trn=trn)
    names = s.bone_names()
    B = lambda short: _full(names, short)
    h = float(np.ptp(s.P[:, 1]))
    vol = {}
    for side in ("Left", "Right"):
        for joint, par, ch, r in ((f"{side}ForeArm", f"{side}Arm", f"{side}Hand", 0.06),
                                  (f"{side}Leg", f"{side}UpLeg", f"{side}Foot", 0.08),
                                  (f"{side}Arm", f"{side}Shoulder", f"{side}ForeArm", 0.08)):
            j, p, c = B(joint), B(par), B(ch)
            if j and p:
                v = joint_volume(s, X, j, p, c, rot, radius=r * h / 1.75, trn=trn)
                if v["lost"] is not None:
                    vol[joint.replace(side, side + " ")] = v
    dom = s.dominant()

    def part(*shorts):
        ids = [names.index(B(x)) for x in shorts if B(x)]
        return np.isin(dom, ids)
    groups = {"torso": [(B("Hips"), B("Spine")), (B("Spine"), B("Spine1")), (B("Spine1"), B("Spine2")),
                        (B("Spine2"), B("Neck"))],
              "left leg": [(B("LeftUpLeg"), B("LeftLeg")), (B("LeftLeg"), B("LeftFoot"))],
              "right leg": [(B("RightUpLeg"), B("RightLeg")), (B("RightLeg"), B("RightFoot"))]}
    groups = {k: [(a, b) for a, b in v if a] for k, v in groups.items()}
    members = {"left forearm and hand": part("LeftForeArm", "LeftHand"),
               "right forearm and hand": part("RightForeArm", "RightHand"),
               "left leg": part("LeftLeg", "LeftFoot"), "right leg": part("RightLeg", "RightFoot")}
    ignore = {("left leg", "left leg"), ("right leg", "right leg")}
    cx = crossing(s, X, groups, rot, members, ignore, shrink=0.7)
    worst_v = max((v["lost"] for v in vol.values()), default=0.0)
    fails = []
    if worst_v > LIMITS["joint_volume_lost"]:
        bad = [k for k, v in vol.items() if v["lost"] > LIMITS["joint_volume_lost"]]
        fails.append(f"{pose}: volume lost at {', '.join(bad)} (worst {worst_v:.2f}, limit {LIMITS['joint_volume_lost']})")
    worst_x = max(cx.values(), default=0)
    if worst_x > LIMITS["parts_crossing_vertices"]:
        fails.append(f"{pose}: parts crossing ({', '.join(f'{k} {n}' for k, n in cx.items() if n > LIMITS['parts_crossing_vertices'])})")
    return {"pose": pose, "volume": vol, "parts_crossing": cx, "worst_volume_lost": round(worst_v, 3), "fails": fails}


def feet(s, clip: str, frames: int = 48) -> dict:
    """A motion's ground speed and how much a planted foot slides (in-place loops: the planted foot goes backwards at
    the ground speed; a sliding foot does not keep to it)."""
    names = s.bone_names()
    dur = s.clips().get(clip)
    if not dur:
        return {"clip": clip, "found": False}
    ts = np.linspace(0, dur, frames, endpoint=False)
    out = {"clip": clip, "found": True, "seconds": round(dur, 3)}
    track = {}
    for side in ("Left", "Right"):
        fb = _full(names, f"{side}Foot")
        tb = _full(names, f"{side}ToeBase")
        if not fb:
            continue
        pts = []
        for t in ts:
            jp = s.joint_positions(clip, float(t))
            p = jp[fb] if not tb else 0.5 * (jp[fb] + jp[tb])
            pts.append(p)
        track[side] = np.asarray(pts)
    if not track:
        return {**out, "found": False}
    low = min(float(v[:, 1].min()) for v in track.values())
    hips = _full(names, "Hips")
    hp = np.asarray([s.joint_positions(clip, float(t))[hips] for t in ts])
    travel = hp[-1] - hp[0]
    dt = dur / frames
    speeds, slides = [], []
    for side, v in track.items():
        planted = v[:, 1] < low + 0.03
        vel = np.diff(v[:, [0, 2]], axis=0, append=v[:1, [0, 2]]) / dt
        if planted.sum() >= 2:
            sp = np.linalg.norm(vel[planted], axis=1)
            speeds.append(np.median(sp))
            slides.append(sp)
    if not speeds:
        return {**out, "ground_speed_m_s": None, "note": "no foot stays on the ground"}
    g = float(np.median(speeds))
    in_place = float(np.linalg.norm(travel[[0, 2]])) < 0.05
    if not in_place:
        out["ground_speed_m_s"] = round(float(np.linalg.norm(travel[[0, 2]]) / dur), 3)
        sl = np.concatenate(slides)
        out["slide_share"] = round(float(np.median(sl) / max(out["ground_speed_m_s"], 1e-3)), 3)
    else:
        out["ground_speed_m_s"] = round(g, 3)
        sl = np.concatenate(slides)
        out["slide_share"] = round(float(np.mean(np.abs(sl - g)) / max(g, 0.05)), 3)
    out["in_place"] = in_place
    out["fails"] = ([f"{clip}: a planted foot slides ({out['slide_share']:.2f} of the ground speed; limit "
                     f"{LIMITS['foot_slide_share']})"] if out["slide_share"] > LIMITS["foot_slide_share"] else [])
    return out
