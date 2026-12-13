"""A skinned .glb played without Blender or the engine: every animation sampled, the skin applied exactly as glTF says
(vertex = sum of weight x joint's world matrix x its inverse bind matrix x the vertex), so a check measures the very
file the game loads. numpy only.

Copied from RPG_Forge (forge/threed/skinned.py, BUILD 102; MIT, the same owner) and widened for Phase 4:

  - a pose can be given as local rotations by bone name over the rest (or over a clip at a time), for the poses the
    gate's body and hands sets use that no motion has (a fist, a deep squat, arms up);
  - the skin can be applied by dual quaternions as well as linearly (`pose(..., dq=True)`): the "better deformer" that
    body.correctives fits its helper bones to (dual-quaternion skinning keeps a twisted or bent limb's volume, where
    plain linear skinning shrinks it);
  - the bone layout's parents, rest local transforms and rest world matrices by name, for building poses.

    s = Skinned.load("moves.glb"); s.clips() -> {name: seconds}
    s.pose("Walk_Loop", 0.4)                        -> (n,3) positions (y up, metres)
    s.pose(None, rot={"mixamorig:LeftForeArm": q})  -> the rest with one bone turned (q local, x y z w)
"""
from __future__ import annotations

from pathlib import Path

import re

import numpy as np

from ..geom.meshio import Glb


def quat_mat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def mat_quat(M) -> np.ndarray:
    """A rotation matrix (3x3, no scale) as a quaternion x y z w."""
    m = np.asarray(M, float)
    t = np.trace(m)
    if t > 0:
        s = np.sqrt(t + 1.0) * 2
        q = [(m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s, 0.25 * s]
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = np.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
        q = [0.25 * s, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s, (m[2, 1] - m[1, 2]) / s]
    elif m[1, 1] > m[2, 2]:
        s = np.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
        q = [(m[0, 1] + m[1, 0]) / s, 0.25 * s, (m[1, 2] + m[2, 1]) / s, (m[0, 2] - m[2, 0]) / s]
    else:
        s = np.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
        q = [(m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, 0.25 * s, (m[1, 0] - m[0, 1]) / s]
    q = np.asarray(q, float)
    return q / np.linalg.norm(q)


def quat_mul(a, b) -> np.ndarray:
    """Hamilton product, x y z w; either side may be a stack (..., 4)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    ax, ay, az, aw = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
    bx, by, bz, bw = b[..., 0], b[..., 1], b[..., 2], b[..., 3]
    return np.stack([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz], -1)


def axis_angle(axis, deg) -> np.ndarray:
    a = np.asarray(axis, float)
    a = a / max(np.linalg.norm(a), 1e-12)
    h = np.radians(deg) / 2
    return np.r_[a * np.sin(h), np.cos(h)]


def _slerp(a, b, u):
    d = float(np.dot(a, b))
    if d < 0:
        b, d = -b, -d
    if d > 0.9995:
        q = a + u * (b - a)
        return q / np.linalg.norm(q)
    th = np.arccos(d)
    return (np.sin((1 - u) * th) * a + np.sin(u * th) * b) / np.sin(th)


class Skinned:
    def __init__(self, g: Glb):
        self.g = g
        j = g.j
        self.nodes = j.get("nodes", [])
        self.parent = {c: i for i, n in enumerate(self.nodes) for c in n.get("children", [])}
        skinned = [i for i, n in enumerate(self.nodes) if "skin" in n and "mesh" in n]
        # body.lod's coarser levels (Body_LOD1 ...) ride in the same file: they are a product, not the person. Measures,
        # pictures and every later stage work on the full mesh; a stage written after body.lod drops the levels (they
        # would no longer match) and body.lod makes them again.
        lod = re.compile(r"_LOD[1-9][0-9]*$")
        self.lod_nodes = [i for i in skinned if lod.search(str(j["meshes"][self.nodes[i]["mesh"]].get("name") or
                                                                  self.nodes[i].get("name") or ""))]
        skinned = [i for i in skinned if i not in self.lod_nodes]
        if not skinned:
            raise ValueError("no skinned mesh in this file")
        P, F, UV, J, Wt, FM, N = [], [], [], [], [], [], []
        base = 0
        self.skin = j["skins"][self.nodes[skinned[0]]["skin"]]
        self.prim_of_vertex = []
        for ni in skinned:
            for pi, prim in enumerate(j["meshes"][self.nodes[ni]["mesh"]]["primitives"]):
                at = prim["attributes"]
                p = g.accessor(at["POSITION"]).astype(np.float64)
                P.append(p)
                F.append(g.accessor(prim["indices"]).reshape(-1, 3).astype(np.int64) + base)
                UV.append(g.accessor(at["TEXCOORD_0"]).astype(np.float64) if "TEXCOORD_0" in at else np.zeros((len(p), 2)))
                N.append(g.accessor(at["NORMAL"]).astype(np.float64) if "NORMAL" in at else np.zeros((len(p), 3)))
                J.append(g.accessor(at["JOINTS_0"]).astype(np.int64))
                w = g.accessor(at["WEIGHTS_0"]).astype(np.float64)
                if w.max() > 1.5:                       # normalised integer weights
                    w = w / (255.0 if w.max() <= 255 else 65535.0)
                Wt.append(w)
                FM.append(np.full(len(F[-1]), prim.get("material", -1)))
                self.prim_of_vertex.append(np.full(len(p), len(self.prim_of_vertex)))
                base += len(p)
        self.P, self.F, self.UV, self.N = np.concatenate(P), np.concatenate(F), np.concatenate(UV), np.concatenate(N)
        self.J, self.W, self.face_material = np.concatenate(J), np.concatenate(Wt), np.concatenate(FM)
        self.prim_of_vertex = np.concatenate(self.prim_of_vertex)
        self.mesh_nodes = skinned
        self.joints = list(self.skin["joints"])
        self.ibm = g.accessor(self.skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1) \
            if "inverseBindMatrices" in self.skin else np.tile(np.eye(4), (len(self.joints), 1, 1))
        self.anims = {}
        for a in j.get("animations", []):
            ch = []
            for c in a["channels"]:
                smp = a["samplers"][c["sampler"]]
                t = g.accessor(smp["input"]).astype(np.float64).ravel()
                v = g.accessor(smp["output"]).astype(np.float64)
                if smp.get("interpolation") == "CUBICSPLINE":
                    v = v.reshape(len(t), 3, -1)[:, 1]
                v = v.reshape(len(t), -1)
                ch.append((c["target"]["node"], c["target"]["path"], t, v, smp.get("interpolation", "LINEAR")))
            self.anims[a.get("name") or f"anim{len(self.anims)}"] = ch
        self.by_name = {self.nodes[n].get("name", str(n)): n for n in range(len(self.nodes))}

    @classmethod
    def load(cls, path) -> "Skinned":
        return cls(Glb.load(Path(path)))

    def bone_names(self) -> list[str]:
        return [self.nodes[i].get("name", str(i)) for i in self.joints]

    def clips(self) -> dict:
        return {k: max((float(c[2][-1]) for c in v), default=0.0) for k, v in self.anims.items()}

    def _trs(self, clip, t, rot: dict | None = None, rot_mode: str = "after", trn: dict | None = None):
        trs = {}
        for i, n in enumerate(self.nodes):
            trs[i] = [np.array(n.get("translation", [0, 0, 0]), float), np.array(n.get("rotation", [0, 0, 0, 1]), float),
                      np.array(n.get("scale", [1, 1, 1]), float)]
        for node, path, ts, vs, interp in (self.anims.get(clip, []) if clip else []):
            k = int(np.searchsorted(ts, t, side="right")) - 1
            if k < 0:
                v = vs[0]
            elif k >= len(ts) - 1 or interp == "STEP":
                v = vs[min(k, len(ts) - 1)]
            else:
                u = (t - ts[k]) / max(ts[k + 1] - ts[k], 1e-9)
                v = _slerp(vs[k], vs[k + 1], u) if path == "rotation" else vs[k] + u * (vs[k + 1] - vs[k])
            slot = {"translation": 0, "rotation": 1, "scale": 2}.get(path)
            if slot is not None:
                trs[node][slot] = np.array(v, float)
        for name, q in (rot or {}).items():
            i = self.by_name.get(name)
            if i is None:
                continue
            q = np.asarray(q, float)
            # "after": the given turn on top of whatever the clip (or the rest) has; "set": the local rotation itself
            trs[i][1] = quat_mul(trs[i][1], q) if rot_mode == "after" else q
        for name, v in (trn or {}).items():                 # local translations set outright (helper bones)
            i = self.by_name.get(name)
            if i is not None:
                trs[i][0] = np.asarray(v, float)
        return trs

    def world(self, clip=None, t=0.0, rot: dict | None = None, rot_mode: str = "after", trn: dict | None = None) -> dict:
        trs = self._trs(clip, t, rot, rot_mode, trn)
        out = {}

        def w(i):
            if i in out:
                return out[i]
            T, R, Sc = trs[i]
            M = np.eye(4)
            M[:3, :3] = quat_mat(R) * Sc
            M[:3, 3] = T
            if i in self.parent:
                M = w(self.parent[i]) @ M
            out[i] = M
            return M
        for i in range(len(self.nodes)):
            w(i)
        return out

    def skin_matrices(self, clip=None, t=0.0, rot=None, rot_mode="after", trn=None) -> np.ndarray:
        W = self.world(clip, t, rot, rot_mode, trn)
        return np.stack([W[n] @ self.ibm[k] for k, n in enumerate(self.joints)])     # (j,4,4)

    def pose(self, clip=None, t=0.0, rot: dict | None = None, rot_mode: str = "after", dq: bool = False,
             P: np.ndarray | None = None, J: np.ndarray | None = None, Wt: np.ndarray | None = None,
             trn: dict | None = None) -> np.ndarray:
        """Vertex positions at time t of a clip (None: the rest), with any extra local turns by bone name. `dq`: dual-
        quaternion skinning instead of linear. P, J, Wt: other vertices on the same skeleton (a mesh being built)."""
        Mj = self.skin_matrices(clip, t, rot, rot_mode, trn)
        return apply(Mj, self.P if P is None else P, self.J if J is None else J, self.W if Wt is None else Wt, dq)

    def joint_positions(self, clip=None, t=0.0, rot=None, rot_mode="after", trn=None) -> dict:
        W = self.world(clip, t, rot, rot_mode, trn)
        return {self.nodes[n].get("name", str(n)): W[n][:3, 3].copy() for n in self.joints}

    def rest_world(self) -> dict:
        """Each joint's rest world matrix by name (rotation part may carry the root's scale). Kept after the first call."""
        if getattr(self, "_rest", None) is None:
            W = self.world()
            self._rest = {self.nodes[n].get("name", str(n)): W[n] for n in self.joints}
        return self._rest

    def parent_name(self, name: str) -> str | None:
        i = self.by_name.get(name)
        p = self.parent.get(i)
        return None if p is None else self.nodes[p].get("name")

    def dominant(self) -> np.ndarray:
        """Each vertex's strongest joint, as an index into bone_names()."""
        return self.J[np.arange(len(self.J)), self.W.argmax(1)]

    def local_turn(self, name: str, world_axis, deg: float) -> np.ndarray:
        """The local rotation (x y z w) that turns bone `name` by `deg` about an axis given in world space at rest."""
        W = self.rest_world()[name][:3, :3]
        R = W / np.linalg.norm(W, axis=0, keepdims=True)
        a = R.T @ np.asarray(world_axis, float)
        return axis_angle(a, deg)


def apply(Mj: np.ndarray, P: np.ndarray, J: np.ndarray, Wt: np.ndarray, dq: bool = False) -> np.ndarray:
    """Skin points by joint matrices: linear (glTF's own) or dual-quaternion."""
    Ph = np.c_[P, np.ones(len(P))]
    if not dq:
        out = np.zeros((len(P), 3))
        for c in range(J.shape[1]):
            M = Mj[J[:, c]]
            out += Wt[:, c, None] * np.einsum("nij,nj->ni", M, Ph)[:, :3]
        return out
    # dual quaternions: each joint matrix split into a uniform scale (applied after) and a rigid motion
    sc = np.cbrt(np.abs(np.linalg.det(Mj[:, :3, :3])))
    R = Mj[:, :3, :3] / sc[:, None, None]
    qr = np.stack([mat_quat(r) for r in R])
    tv = Mj[:, :3, 3]
    qt = np.c_[tv, np.zeros(len(tv))]
    qd = 0.5 * quat_mul(qt, qr)
    br = np.zeros((len(P), 4))
    bd = np.zeros((len(P), 4))
    bs = np.zeros(len(P))
    piv = qr[J[:, 0]]
    for c in range(J.shape[1]):
        r = qr[J[:, c]]
        sgn = np.sign(np.einsum("ij,ij->i", r, piv))
        sgn[sgn == 0] = 1
        w = Wt[:, c] * sgn
        br += w[:, None] * r
        bd += w[:, None] * qd[J[:, c]]
        bs += Wt[:, c] * sc[J[:, c]]
    nrm = np.linalg.norm(br, axis=1, keepdims=True)
    br /= nrm
    bd /= nrm
    x, y, z, w_ = br.T
    Rm = np.stack([np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w_), 2 * (x * z + y * w_)], -1),
                   np.stack([2 * (x * y + z * w_), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w_)], -1),
                   np.stack([2 * (x * z - y * w_), 2 * (y * z + x * w_), 1 - 2 * (x * x + y * y)], -1)], 1)
    # translation = 2 * qd * conj(qr)
    conj = br * np.array([-1, -1, -1, 1])
    tq = quat_mul(bd, conj)[:, :3] * 2
    return np.einsum("nij,nj->ni", Rm, P) * bs[:, None] + tq
