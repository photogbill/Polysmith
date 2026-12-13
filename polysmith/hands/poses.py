"""Hands N4 (section 5.3 of the plan): finger poses by rule.

Each pose is a set of angles per finger, the same for every body: how far each of a finger's three bones is curled
towards the palm (degrees, measured from straight, so a pose is the same whatever the rest pose's own curl), how far a
finger is spread from the middle finger (degrees about the palm's normal, towards the thumb positive), and for the
thumb how far it is brought across the palm and curled.

The axes come from the body's own skeleton at rest: along the hand (Hand joint to Middle1), across it (Pinky1 to
Index1), the palm's normal from those two (on the palm's side); each finger's curl axis is across its own bone, so a
curl stays in the finger's own plane however the rest pose spreads it. Every angle is turned into a local rotation of
that bone over its rest rotation, so any motion can be given hands by layering these on its own finger tracks
(body.motions), and the gate's hands set poses the body with them.

    POSES                         the library (relaxed, fist, point, grip_small, grip_medium, grip_large, flat, spread)
    rotations(s, pose, sides)     {bone name: local rotation x y z w}, over the rest
    clips(s, poses, sides)        glTF animation clips "Hands_<pose>" (absolute local rotations), for glbedit.write
"""
from __future__ import annotations

import numpy as np

from ..body.skinned import quat_mul
from . import graft as hg

FINGERS = ["Index", "Middle", "Ring", "Pinky"]
# segment curls (1, 2, 3) per finger; spread per finger; the thumb's (across, curl 1, curl 2, curl 3)
POSES = {
    "relaxed": {"curl": {"Index": (12, 18, 10), "Middle": (18, 22, 12), "Ring": (24, 26, 14), "Pinky": (30, 30, 16)},
                "spread": {"Index": 2, "Middle": 0, "Ring": -2, "Pinky": -5}, "thumb": (15, 8, 10, 8)},
    "fist": {"curl": {f: (88, 100, 65) for f in FINGERS}, "spread": {f: 0 for f in FINGERS}, "thumb": (45, 25, 40, 35)},
    "point": {"curl": {"Index": (0, 0, 0), "Middle": (88, 100, 65), "Ring": (88, 100, 65), "Pinky": (88, 100, 65)},
              "spread": {f: 0 for f in FINGERS}, "thumb": (40, 20, 40, 30)},
    "grip_small": {"curl": {f: (75, 90, 55) for f in FINGERS}, "spread": {f: 0 for f in FINGERS}, "thumb": (34, 10, 18, 14),
                   "width_m": 0.030},
    "grip_medium": {"curl": {f: (60, 70, 45) for f in FINGERS}, "spread": {f: 0 for f in FINGERS},
                    "thumb": (28, 8, 14, 10), "width_m": 0.045},
    "grip_large": {"curl": {f: (45, 55, 35) for f in FINGERS}, "spread": {f: 0 for f in FINGERS}, "thumb": (22, 6, 10, 8),
                   "width_m": 0.060},
    "flat": {"curl": {f: (0, 0, 0) for f in FINGERS}, "spread": {f: 0 for f in FINGERS}, "thumb": (0, 0, 0, 0)},
    "spread": {"curl": {f: (0, 0, 0) for f in FINGERS}, "spread": {"Index": 12, "Middle": 0, "Ring": -10, "Pinky": -20},
               "thumb": (-15, 0, 0, 0)},
}


def _u(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-12)


def frame(s, side: str) -> dict:
    """The hand's axes at rest: along, across (towards the thumb), palm normal (palm side)."""
    names = s.bone_names()
    jp = s.joint_positions()
    g = lambda nm: jp[hg.find_joint(names, hg._short(side, nm))]
    hand = g("Hand")
    x = _u(g("Middle1") - hand)
    y = g("Index1") - g("Pinky1")
    y = _u(y - x * np.dot(y, x))
    n = np.cross(x, y) * (1 if side == "L" else -1)
    # check it against the thumb: it hangs a little to the palm's side of the knuckles in any human hand
    t = g("Thumb2") - hand
    if np.dot(t, n) < -0.004:
        n = -n
    return {"x": x, "y": y, "n": _u(n), "jp": jp, "names": names}


def _signed_angle(a, b, axis):
    a, b = _u(a), _u(b)
    return float(np.degrees(np.arctan2(np.dot(np.cross(a, b), axis), np.dot(a, b))))


def rotations(s, pose: str, sides=("L", "R")) -> dict:
    """Local rotations (x y z w, over the rest) of every finger bone for one pose."""
    if pose not in POSES:
        raise KeyError(f"no finger pose {pose!r}; the poses are {', '.join(POSES)}")
    spec = POSES[pose]
    out = {}
    for side in sides:
        fr = frame(s, side)
        names, jp = fr["names"], fr["jp"]
        full = lambda nm: hg.find_joint(names, hg._short(side, nm))
        for f in FINGERS:
            prev_dir = fr["x"]
            for k in (1, 2, 3):
                b = full(f"{f}{k}")
                if not b:
                    continue
                nxt = full(f"{f}{k + 1}") if k < 3 else None
                d = (jp[nxt] - jp[b]) if nxt else (jp[b] - jp[full(f"{f}{k - 1}")])
                d = _u(d)
                ax = _u(np.cross(d, fr["n"]))                 # turning d about ax moves it towards the palm
                # the bone's own curl at rest, from its parent's line (the last bone: the graft lays it on its
                # middle bone's line, so it starts straight)
                rest_curl = 0.0 if k == 3 else _signed_angle(prev_dir, d, ax)
                want = float(spec["curl"][f][k - 1])
                q = s.local_turn(b, ax, want - rest_curl)
                if k == 1 and spec["spread"].get(f):
                    sa = fr["n"] if np.dot(np.cross(fr["n"], d), fr["y"]) > 0 else -fr["n"]
                    q = quat_mul(q, s.local_turn(b, sa, float(spec["spread"][f])))
                out[b] = q
                prev_dir = d
        # the thumb
        across, c1, c2, c3 = spec["thumb"]
        tb = [full(f"Thumb{k}") for k in (1, 2, 3)]
        if all(tb):
            d1 = _u(jp[tb[1]] - jp[tb[0]])
            sgn = 1.0 if np.dot(np.cross(fr["x"], d1), fr["n"]) > 0 else -1.0
            q1 = s.local_turn(tb[0], fr["x"] * sgn, float(across))
            target = _u(-0.6 * fr["y"] + 0.8 * fr["n"])
            for k, (b, c) in enumerate(zip(tb, (c1, c2, c3))):
                nxt = tb[k + 1] if k < 2 else None
                d = _u((jp[nxt] - jp[b]) if nxt else (jp[b] - jp[tb[k - 1]]))
                ax = _u(np.cross(d, target))
                q = s.local_turn(b, ax, float(c))
                out[b] = quat_mul(q1, q) if k == 0 else q
    return out


def clips(s, poses=None, sides=("L", "R")) -> list[dict]:
    """One glTF clip a pose ("Hands_<pose>"): every finger bone's absolute local rotation, held for half a second."""
    out = []
    for p in poses or list(POSES):
        rot = rotations(s, p, sides)
        ch = []
        for b, q in rot.items():
            node = s.nodes[s.by_name[b]]
            rest = np.asarray(node.get("rotation", [0, 0, 0, 1]), float)
            v = quat_mul(rest, q)
            v = v / np.linalg.norm(v)
            ch.append({"node": b, "path": "rotation", "times": [0.0, 0.5], "values": [v.tolist(), v.tolist()]})
        out.append({"name": f"Hands_{p}", "channels": ch})
    return out
