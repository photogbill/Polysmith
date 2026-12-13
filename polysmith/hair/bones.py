"""R8, hair.bones: a few bone chains down the hair for the engine's spring bones, the shell and strips weighted to them,
and the colliders the chains must not pass through (head, neck, shoulders).

  chains    long hair: about eight, from the strands grouped by where their roots sit on the scalp (k-means on the roots);
            a tie or a braid: one chain each, from the strands that pass through it. Each chain follows its group's mean
            strand, cut into JOINTS bones of equal length; its root sits on the scalp and hangs from the head bone.
  weights   every vertex follows its two nearest chains (inverse distance), on each the two joints either side of where
            it lies along the chain; within ROOT_ZONE_MM of the scalp it follows the head instead, blending out over
            ROOT_BLEND_MM.
            Four influences at most, summing to one.
  sway      a small resource for the engine's spring-bone node (Godot's SpringBoneSimulator3D): each chain's root (its
            first joint LEAVE_MM off the scalp: what lies on the skull is not simulated) and end bone, stiffness falling root to tip, drag, gravity, the joints' radius; and the colliders, each on a bone of
            the body's skeleton with an offset in that bone's rest frame (sphere or capsule).
"""
from __future__ import annotations

import numpy as np
from scipy.cluster.vq import kmeans2
from scipy.spatial import cKDTree

from .cards import resample

CHAINS = {"crowd": 3, "named": 6, "principal": 8, "film": 10}
JOINTS = 5
ROOT_ZONE_MM = 25.0         # within this of the scalp a vertex follows the head alone
ROOT_BLEND_MM = 20.0        # and over this much further it blends to its chains
LEAVE_MM = 20.0             # a chain swings only from the first joint this far off the scalp: hair lying on the skull
                            # stays put (an engine's gravity would otherwise swing the crown off and leave it bare)
STIFFNESS = (0.85, 0.35)     # root, tip
DRAG = 0.4
# build F, F3: long panels (the first subject's, at the shoulders) swung out under wind and turns: a chain longer than
# LONG_M is stiffer and slower by its length (full at LONG_M + LONG_SPAN_M) and swings from its second joint at least
LONG_M = 0.18
LONG_SPAN_M = 0.15
LONG_STIFF_ADD = (0.08, 0.3)  # root, tip, at full length
LONG_DRAG_ADD = 0.2
GRAVITY = 1.0


def chains(strands: list[np.ndarray], from_scalp: np.ndarray, k: float, tier: str, centre: np.ndarray,
           groups_marked: dict | None = None, seed: int = 3) -> list[dict]:
    """[{"name", "points": (JOINTS+1, 3) joint heads root to tip, "strands": count}]"""
    mm = 0.001 / k
    S = [s for s, f in zip(strands, from_scalp) if f and len(s) > 4]
    roots = np.stack([s[0] for s in S])
    lens = np.array([np.linalg.norm(np.diff(s, axis=0), axis=1).sum() for s in S])
    taken = np.zeros(len(S), bool)
    out = []
    for name, faces_pts in (groups_marked or {}).items():
        if name.startswith("braid"):                     # a braid's chain is the braid itself: its own middle line
            ch = _braid_chain(name, faces_pts, roots, k)
            if ch is not None:
                out.append(ch)
                continue
        tree = cKDTree(faces_pts)
        hit = np.array([tree.query(s[::3])[0].min() < 8 * mm for s in S])
        hit &= ~taken
        if hit.sum() >= 3:
            taken |= hit
            out.append(_chain(name, [S[i] for i in np.nonzero(hit)[0]]))
    rest = np.nonzero(~taken & (lens > 30 * mm))[0]
    n = max(1, min(CHAINS.get(tier, 8), len(rest) // 10))
    if len(rest):
        az = np.arctan2(roots[rest, 0] - centre[0], roots[rest, 2] - centre[2])
        feat = np.c_[np.cos(az), np.sin(az), (roots[rest, 1] - centre[1]) / max(float(np.ptp(roots[:, 1])), 1e-9)]
        np.random.seed(seed)
        _c, lab = kmeans2(feat, n, minit="++", iter=30, seed=seed)
        for g in range(n):
            mem = rest[lab == g]
            if len(mem) >= 3:
                out.append(_chain(f"hair_{len(out)}", [S[i] for i in mem]))
    return out


def _braid_chain(name: str, pts: np.ndarray, roots: np.ndarray, k: float) -> dict | None:
    """The braid's middle line, from the end nearest the scalp to its tip: its marked surface points binned along their
    main direction, each bin's middle."""
    if len(pts) < 12:
        return None
    c = pts.mean(0)
    axis = np.linalg.svd(pts - c, full_matrices=False)[2][0]
    t = (pts - c) @ axis
    rc = roots.mean(0)
    if np.linalg.norm(pts[np.argmin(t)] - rc) > np.linalg.norm(pts[np.argmax(t)] - rc):
        t = -t                                           # t grows from the end nearest the scalp to the tip
    edges = np.linspace(t.min(), t.max(), 13)
    mids = [pts[(t >= a) & (t <= b)].mean(0) for a, b in zip(edges[:-1], edges[1:]) if ((t >= a) & (t <= b)).any()]
    if len(mids) < 3:
        return None
    return {"name": name, "points": resample(np.asarray(mids), JOINTS + 1), "strands": 0, "braid": True}


def _chain(name: str, members: list[np.ndarray]) -> dict:
    L = np.array([np.linalg.norm(np.diff(s, axis=0), axis=1).sum() for s in members])
    long_ = [m for m, l in zip(members, L) if l >= np.percentile(L, 50)] or members   # the longer half sets the shape
    R = np.stack([resample(s, 32) for s in long_])
    mean = R.mean(0)
    # the chain is the member strand nearest the members' mean, not the mean itself: strands spread round the head
    # average to a line through the skull, and a chain inside the head is thrown out by the engine's colliders
    med = int(np.argmin(np.linalg.norm(R - mean[None], axis=2).mean(1)))
    pts = resample(R[med], JOINTS + 1)
    return {"name": name, "points": pts, "strands": len(members)}


def root_zone_mm(thickness_median_mm: float | None) -> float:
    """Build F: thick hair (tight curls stand 20 mm off the scalp) follows the head over its own thickness, so its crown
    does not swing off the dome under the springs: the zone is the hair's median thickness over the scalp and 6 mm more,
    never under ROOT_ZONE_MM nor over 45 mm."""
    if not thickness_median_mm:
        return ROOT_ZONE_MM
    return float(np.clip(thickness_median_mm + 6.0, ROOT_ZONE_MM, 45.0))


def skin(V: np.ndarray, ch: list[dict], head_bone: int, first_bone: list[int], scalp_tree, k: float,
         zone_mm: float | None = None) -> tuple:
    """(joints (n,4) uint16, weights (n,4) float) for vertices V. first_bone[c] is chain c's first joint's bone index."""
    mm = 0.001 / k
    nV = len(V)
    best = []
    for c, cd in enumerate(ch):
        P = cd["points"]
        a, b = P[:-1], P[1:]
        ab = b - a
        t = np.clip(((V[:, None, :] - a[None]) * ab[None]).sum(2) / np.maximum((ab * ab).sum(1), 1e-18)[None], 0, 1)
        q = a[None] + t[..., None] * ab[None]
        d = np.linalg.norm(V[:, None, :] - q, axis=2)
        seg = np.argmin(d, 1)
        best.append((d[np.arange(nV), seg], seg, t[np.arange(nV), seg]))
    D = np.stack([x[0] for x in best], 1)
    order = np.argsort(D, 1)[:, :2]
    J = np.zeros((nV, 6), np.int64)
    W = np.zeros((nV, 6))
    for slot in range(2):
        c = order[:, slot]
        dc = D[np.arange(nV), c]
        wc = 1.0 / np.maximum(dc, 1e-9) ** 2
        seg = np.stack([x[1] for x in best], 1)[np.arange(nV), c]
        tt = np.stack([x[2] for x in best], 1)[np.arange(nV), c]
        fb = np.asarray(first_bone)[c]
        J[:, slot * 2] = fb + seg
        J[:, slot * 2 + 1] = fb + np.minimum(seg + 1, JOINTS - 1)
        W[:, slot * 2] = wc * (1 - tt)
        W[:, slot * 2 + 1] = wc * tt
    W /= np.maximum(W[:, :4].sum(1, keepdims=True), 1e-18)
    # hair lying on the skull follows the head: within ROOT_ZONE_MM of the scalp wholly, blending out over ROOT_BLEND_MM
    # (the scalp stops at the nape's line, so a braid lying on the neck is not held)
    ds, _ = scalp_tree.query(V)
    h = np.clip(1 - (ds - (zone_mm or ROOT_ZONE_MM) * mm) / (ROOT_BLEND_MM * mm), 0, 1)
    W[:, :4] *= (1 - h)[:, None]
    J[:, 4], W[:, 4] = head_bone, h
    # four influences at most
    idx = np.argsort(-W[:, :5], 1)[:, :4]
    Jo = np.take_along_axis(J[:, :5], idx, 1)
    Wo = np.take_along_axis(W[:, :5], idx, 1)
    Wo /= np.maximum(Wo.sum(1, keepdims=True), 1e-18)
    return Jo.astype(np.uint16), Wo.astype(np.float32)


def bones_of(ch: list[dict], head_pos: np.ndarray) -> tuple[list[dict], list[int]]:
    bones = [{"name": "Head", "parent": -1, "head": head_pos.tolist()}]
    first = []
    for cd in ch:
        first.append(len(bones))
        for j in range(JOINTS):
            bones.append({"name": f"{cd['name']}_{j}", "parent": 0 if j == 0 else len(bones) - 1,
                          "head": cd["points"][j].tolist()})
        # the chain's end: a last bone at the tip, so the engine's spring has a length for the last joint
        bones.append({"name": f"{cd['name']}_end", "parent": len(bones) - 1, "head": cd["points"][JOINTS].tolist()})
    return bones, first


def fit_colliders(colliders: list[dict], ch: list[dict], k: float, joint_radius_m: float = 0.012,
                  margin_m: float = 0.002) -> list[str]:
    """No chain joint may start inside a collider: the engine would throw it out at the first frame (strips flung off
    the head, the crown left bare). Each sphere or capsule is shrunk until every joint of every chain (with its own
    radius and a margin) lies outside it. Returns a line for each collider shrunk."""
    J = np.concatenate([np.asarray(c["points"], float) for c in ch]) if ch else np.zeros((0, 3))
    pad = (joint_radius_m + margin_m) / k
    says = []
    for c in colliders:
        if not len(J):
            break
        if c.get("kind") == "capsule":
            a, b = np.asarray(c["from"], float), np.asarray(c["to"], float)
            ab = b - a
            t = np.clip(((J - a) @ ab) / max(float(ab @ ab), 1e-12), 0, 1)
            dist = np.linalg.norm(J - (a + t[:, None] * ab), axis=1)
        else:
            dist = np.linalg.norm(J - np.asarray(c["centre"], float), axis=1)
        room = float(dist.min()) - pad
        if room < c["radius"]:
            new = max(room, 0.25 * c["radius"])
            says.append(f"collider {c['name']}: radius {c['radius'] * k * 1000:.0f} mm -> {new * k * 1000:.0f} mm, so no "
                        f"chain joint starts inside it")
            c["radius_before"] = c["radius"]
            c["radius"] = new
            c["radius_m"] = round(new * k, 4)
    return says


def free_from(ch: list[dict], scalp_tree, k: float) -> None:
    """Each chain's first joint off the skull (LEAVE_MM from the scalp), kept so at least two bones swing; the joints
    before it are not simulated. Sets cd["free_from"]."""
    mm = 0.001 / k
    for cd in ch:
        d, _ = scalp_tree.query(np.asarray(cd["points"], float)[:JOINTS])
        off = np.nonzero(d > LEAVE_MM * mm)[0]
        cd["free_from"] = int(min(off[0] if len(off) else JOINTS - 2, JOINTS - 2))
        L = float(np.linalg.norm(np.diff(np.asarray(cd["points"], float), axis=0), axis=1).sum()) * k
        if L > LONG_M:                                       # build F, F3: a long panel swings over less of its length
            cd["free_from"] = int(min(max(cd["free_from"], 2), JOINTS - 2))


def sway(ch: list[dict], colliders: list[dict], k: float, head_joint: str, scale_to_body: float | None) -> dict:
    out = {"_about": "Spring bones for the hair (section 9.2 of the plan): one setting per chain for the engine's spring-bone "
                     "node (Godot's SpringBoneSimulator3D), and the colliders, each on a bone of the body's skeleton. "
                     "Positions are in the hair file's frame (the head file's); multiply by scale_to_body for the body's.",
           "head_bone_in_file": "Head", "attach_to_body_bone": head_joint, "scale_to_body": scale_to_body,
           "metres_per_unit": k, "chains": [], "colliders": colliders}
    for cd in ch:
        L = float(np.linalg.norm(np.diff(cd["points"], axis=0), axis=1).sum()) * k
        f0 = int(cd.get("free_from", 0))
        lg = float(np.clip((L - LONG_M) / LONG_SPAN_M, 0.0, 1.0))
        out["chains"].append({"name": cd["name"], "root_bone": f"{cd['name']}_{f0}", "end_bone": f"{cd['name']}_end",
                              "joints": JOINTS + 1 - f0, "held_on_the_skull": f0, "length_m": round(L, 3), "strands": cd["strands"],
                              "stiffness": {"root": round(min(STIFFNESS[0] + LONG_STIFF_ADD[0] * lg, 0.97), 3),
                                            "tip": round(min(STIFFNESS[1] + LONG_STIFF_ADD[1] * lg, 0.9), 3)},
                              "drag": round(DRAG + LONG_DRAG_ADD * lg, 3), "long_panel": round(lg, 2),
                              "gravity": GRAVITY, "gravity_direction": [0, -1, 0], "radius_m": 0.012})
    return out
