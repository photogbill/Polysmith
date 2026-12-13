"""Build 3c, C1: does the hair hold its shape in the engine? Three numbers from the very file the engine loads, each from a
failure the engine's stills showed on 2026-12-11 while every other number passed (a bare crown):

  inward     the share of the shell's area over the skull (its faces within CROWN_MM of the scalp, lying on its outer
             side) wound to face the head: such a face is drawn by its back, lit from inside, or culled by an engine
             that draws one side. Judged on the winding (what a one-sided engine culls); the vertex normals' share is
             said beside it
  in_collider  spring joints (the ones the engine simulates: from each chain's root bone to its end) that start inside a
             collider (their own radius counted): the engine throws such a joint out at the first frame and the strips
             on it are flung off the head
  crown_drop how far the shell over the crown moves when the springs settle: a small spring step of our own, the same
             stiffness, drag, gravity, joint radius and colliders as hair_sway.json (and as gate_hair.gd sets them:
             the chain's stiffness is the mean of root and tip), DROP_FRAMES frames at 60 a second, the bones' turns
             carried to the shell's vertices within CROWN_MM of the scalp by their own skin weights; the 95th
             percentile of how far they move, in mm

The spring step follows the verlet form that spring bones use (VRM's, which Godot's SpringBoneSimulator3D follows):
next tail = tail + (tail - previous) * (1 - drag) + the rest direction turned by the parent * stiffness * dt + gravity
direction * gravity * dt (the file's own units, as the engine runs it on the file); kept at the bone's length; pushed out of each collider. It is a stand-in, not the engine: it
says whether the weights let the crown move at all, which is what the stills showed. Limits in gate\\hair_sets\\
hair.json under "hold".
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from ..geom.meshio import Glb

CROWN_MM = 30.0
DROP_FRAMES = 60
LIMITS = {"inward_share_max": 0.1, "joints_in_colliders_max": 0, "crown_drop_p95_mm_max": 5.0}


def _load(path: Path) -> dict:
    """The file's meshes by name (positions, faces, normals, joints, weights) and its skeleton (names, rest heads,
    parents) in the file's frame."""
    g = Glb.load(path)
    W = g.world_matrices()
    nodes = g.j.get("nodes") or []
    out = {"meshes": {}, "bones": None}
    skins = g.j.get("skins") or []
    if skins:
        js = skins[0]["joints"]
        parent = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}
        idx = {n: i for i, n in enumerate(js)}
        out["bones"] = {"names": [nodes[n].get("name", f"b{i}") for i, n in enumerate(js)],
                        "heads": np.array([W[n][:3, 3] for n in js]),
                        "parent": [idx.get(parent.get(n), -1) for n in js]}
    for ni, node in enumerate(nodes):
        if "mesh" not in node:
            continue
        mesh = g.j["meshes"][node["mesh"]]
        for prim in mesh["primitives"]:
            a = prim["attributes"]
            P = g.accessor(a["POSITION"]).astype(np.float64)
            if "skin" not in node:
                P = (np.c_[P, np.ones(len(P))] @ W[ni].T)[:, :3]
            m = {"P": P, "F": g.accessor(prim["indices"]).reshape(-1, 3).astype(np.int64),
                 "N": g.accessor(a["NORMAL"]).astype(np.float64) if "NORMAL" in a else None,
                 "J": g.accessor(a["JOINTS_0"]).astype(np.int64) if "JOINTS_0" in a else None,
                 "W": g.accessor(a["WEIGHTS_0"]).astype(np.float64) if "WEIGHTS_0" in a else None}
            out["meshes"][mesh.get("name", f"mesh{ni}")] = m
    return out


def _scalp_normals(scalp_P: np.ndarray, scalp_F: np.ndarray, all_P: np.ndarray, centre: np.ndarray):
    """Vertex normals of the scalp's faces, each turned to face away from the head's middle."""
    used = np.unique(scalp_F)
    n = np.cross(all_P[scalp_F[:, 1]] - all_P[scalp_F[:, 0]], all_P[scalp_F[:, 2]] - all_P[scalp_F[:, 0]])
    N = np.zeros_like(all_P)
    for c in range(3):
        np.add.at(N, scalp_F[:, c], n)
    N = N[used]
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-18)
    P = all_P[used]
    flip = ((P - centre) * N).sum(1) < 0
    N[flip] *= -1
    return P, N


def inward(shell: dict, sP: np.ndarray, sN: np.ndarray, k: float) -> dict:
    P, F = shell["P"], shell["F"]
    mm = 0.001 / k
    cen = P[F].mean(1)
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    A = np.linalg.norm(n, axis=1)
    d, j = cKDTree(sP).query(cen)
    over = (d <= CROWN_MM * mm) & (((cen - sP[j]) * sN[j]).sum(1) > -1.0 * mm)
    if not over.any():
        return {"faces_over_the_skull": 0, "share": 0.0, "normals_share": 0.0}
    facing_in = (n * sN[j]).sum(1) < 0
    share = float(A[over & facing_in].sum() / max(A[over].sum(), 1e-18))
    ns = 0.0
    if shell.get("N") is not None:
        vn = shell["N"][F].mean(1)
        ns = float(A[over & ((vn * sN[j]).sum(1) < 0)].sum() / max(A[over].sum(), 1e-18))
    return {"faces_over_the_skull": int(over.sum()), "share": round(share, 4), "normals_share": round(ns, 4)}


def _rot(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    a = a / max(np.linalg.norm(a), 1e-18)
    b = b / max(np.linalg.norm(b), 1e-18)
    v, c = np.cross(a, b), float(a @ b)
    if c < -1 + 1e-9:
        ax = np.cross(a, [1, 0, 0]) if abs(a[0]) < 0.9 else np.cross(a, [0, 1, 0])
        ax /= np.linalg.norm(ax)
        return 2 * np.outer(ax, ax) - np.eye(3)
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + vx + vx @ vx / (1 + c)


def _chains(bones: dict, sway: dict) -> list[dict]:
    """Each chain the engine simulates: its bone indices from the root bone to the end bone, and its settings."""
    names = bones["names"]
    idx = {n: i for i, n in enumerate(names)}
    out = []
    for ch in sway.get("chains") or []:
        r, e = idx.get(ch["root_bone"]), idx.get(ch["end_bone"])
        if r is None or e is None:
            continue
        seq = [e]
        while seq[-1] != r and bones["parent"][seq[-1]] >= 0:
            seq.append(bones["parent"][seq[-1]])
        if seq[-1] != r:
            continue
        stf = ch.get("stiffness") or {"root": 0.8, "tip": 0.4}
        out.append({"name": ch["name"], "bones": seq[::-1], "stiffness": (float(stf["root"]) + float(stf["tip"])) / 2,
                    "drag": float(ch.get("drag", 0.4)), "gravity": float(ch.get("gravity", 1.0)),
                    "gravity_direction": np.asarray(ch.get("gravity_direction", [0, -1, 0]), float),
                    "radius": float(ch.get("radius_m", 0.012))})
    return out


def _colliders(sway: dict) -> list[dict]:
    out = []
    for c in sway.get("colliders") or []:
        if c.get("kind") == "capsule":
            out.append({"name": c["name"], "a": np.asarray(c["from"], float), "b": np.asarray(c["to"], float),
                        "r": float(c["radius"])})
        else:
            out.append({"name": c["name"], "a": np.asarray(c["centre"], float), "b": None, "r": float(c["radius"])})
    return out


def _closest(c: dict, p: np.ndarray) -> np.ndarray:
    if c["b"] is None:
        return c["a"]
    ab = c["b"] - c["a"]
    t = np.clip(float((p - c["a"]) @ ab) / max(float(ab @ ab), 1e-18), 0, 1)
    return c["a"] + t * ab


def in_colliders(bones: dict, sway: dict, k: float) -> list[dict]:
    """Every simulated joint (each bone's head after the chain's root, and the end) that starts inside a collider."""
    H = bones["heads"]
    bad = []
    cols = _colliders(sway)
    for ch in _chains(bones, sway):
        jr = ch["radius"] / k
        for b in ch["bones"][1:]:
            for c in cols:
                d = float(np.linalg.norm(H[b] - _closest(c, H[b])))
                if d < c["r"] + jr:
                    bad.append({"chain": ch["name"], "joint": bones["names"][b], "collider": c["name"],
                                "inside_mm": round((c["r"] + jr - d) * k * 1000, 1)})
    return bad


def settle(bones: dict, sway: dict, k: float, frames: int = DROP_FRAMES, dt: float = 1 / 60) -> np.ndarray:
    """Each bone's skinning matrix (4x4, the file's frame) after the springs have run `frames` frames from rest."""
    H = bones["heads"]
    nb = len(H)
    M = np.tile(np.eye(4), (nb, 1, 1))
    cols = _colliders(sway)
    for ch in _chains(bones, sway):
        seq = ch["bones"]
        heads = H[seq]                                    # joint positions root .. end
        rest_dir = [heads[i + 1] - heads[i] for i in range(len(seq) - 1)]
        length = [float(np.linalg.norm(v)) for v in rest_dir]
        cur = heads.copy()
        prev = heads.copy()
        jr = ch["radius"] / k
        rots = [np.eye(3)] * (len(seq) - 1)
        for _ in range(frames):
            parent_R = np.eye(3)
            for i in range(len(seq) - 1):
                tail, ptail = cur[i + 1], prev[i + 1]
                g = ch["gravity_direction"] / max(np.linalg.norm(ch["gravity_direction"]), 1e-18)
                nxt = (tail + (tail - ptail) * (1 - ch["drag"])
                       + parent_R @ (rest_dir[i] / max(length[i], 1e-18)) * ch["stiffness"] * dt
                       + g * ch["gravity"] * dt)
                for c in cols:
                    q = _closest(c, nxt)
                    dv = nxt - q
                    dist = float(np.linalg.norm(dv))
                    if dist < c["r"] + jr:
                        nxt = q + dv / max(dist, 1e-18) * (c["r"] + jr)
                v = nxt - cur[i]
                nxt = cur[i] + v / max(np.linalg.norm(v), 1e-18) * length[i]
                prev[i + 1] = tail
                cur[i + 1] = nxt
                R = _rot(rest_dir[i], nxt - cur[i])
                rots[i] = R
                parent_R = R
        for i, b in enumerate(seq):
            R = rots[min(i, len(rots) - 1)]
            T = np.eye(4)
            T[:3, :3] = R
            T[:3, 3] = cur[i] - R @ H[b]
            M[b] = T
    return M


def crown_drop(shell: dict, bones: dict, sway: dict, sP: np.ndarray, k: float) -> dict:
    if shell.get("J") is None or bones is None:
        return {"p95_mm": 0.0, "max_mm": 0.0, "vertices": 0, "said": "the shell is not skinned: nothing sways"}
    mm = 0.001 / k
    d, _ = cKDTree(sP).query(shell["P"])
    near = d <= CROWN_MM * mm
    if not near.any():
        return {"p95_mm": 0.0, "max_mm": 0.0, "vertices": 0}
    M = settle(bones, sway, k)
    P = np.c_[shell["P"][near], np.ones(int(near.sum()))]
    J, W = shell["J"][near], shell["W"][near]
    out = np.zeros((len(P), 3))
    for s in range(J.shape[1]):
        out += W[:, s:s + 1] * np.einsum("nij,nj->ni", M[J[:, s]], P)[:, :3]
    move = np.linalg.norm(out - P[:, :3], axis=1) * k * 1000
    return {"p95_mm": round(float(np.percentile(move, 95)), 2), "max_mm": round(float(move.max()), 2),
            "vertices": int(near.sum()), "frames": DROP_FRAMES}


def measure(hair_glb: Path, sway: dict, scalp_F: np.ndarray, head_P: np.ndarray, centre: np.ndarray, k: float,
            limits: dict | None = None) -> dict:
    lim = dict(LIMITS)
    lim.update({a: b for a, b in (limits or {}).items() if not a.startswith("_")})
    f = _load(hair_glb)
    sP, sN = _scalp_normals(None, scalp_F, head_P, centre)
    shell = f["meshes"].get("Hair")
    out = {"limits": lim, "fails": []}
    if shell is not None:
        out["inward"] = inward(shell, sP, sN, k)
        if out["inward"]["share"] > lim["inward_share_max"]:
            out["fails"].append(f"shell wound toward the head: {out['inward']['share']:.2f} of its area over the skull "
                                f"(limit {lim['inward_share_max']})")
    if f["bones"] is not None and sway:
        bad = in_colliders(f["bones"], sway, k)
        out["joints_in_colliders"] = len(bad)
        out["joints_in_colliders_which"] = bad[:12]
        if len(bad) > lim["joints_in_colliders_max"]:
            w = bad[0]
            out["fails"].append(f"spring joints inside a collider: {len(bad)} (first: {w['joint']} {w['inside_mm']} mm "
                                f"inside {w['collider']}; limit {lim['joints_in_colliders_max']})")
        if shell is not None:
            out["crown_drop"] = crown_drop(shell, f["bones"], sway, sP, k)
            if out["crown_drop"]["p95_mm"] > lim["crown_drop_p95_mm_max"]:
                out["fails"].append(f"crown drops under its springs: {out['crown_drop']['p95_mm']:.1f} mm at the 95th "
                                    f"percentile (limit {lim['crown_drop_p95_mm_max']})")
    else:
        out["joints_in_colliders"] = 0
        out["said"] = "no skeleton or no sway file: the springs are not measured"
    return out
