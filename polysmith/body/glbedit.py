"""Write a skinned person back as a .glb, numpy only: new primitives on the same skeleton, its motions kept.

A graft, a weights pass or an atlas changes the mesh and leaves the skeleton and its motions alone (or adds a few
clips). Every bone, every animation and every picture the new file still uses is copied across into a fresh buffer,
so nothing the old mesh used is carried along as dead weight.

    write(src_glb, out_path, prims, materials=None, add_animations=None, skin_bones=None, extras=None)

  prims       [{"P", "N", "UV", "J" (joint indices into the skin, n x 4), "W" (n x 4), "F", "material": index,
                "name": optional mesh name}] - primitives of the one skinned mesh. Several "mesh" names make several
               skinned meshes on the same skeleton (Body, Head ...).
  materials   the new file's materials as glTF dicts; a texture given as {"image": PIL.Image} is added. None: the
              source's materials are copied as they are.
  add_animations  [{"name", "channels": [{"node": name, "path": "rotation", "times": [...], "values": [[x,y,z,w],...]}]}]
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import numpy as np

from ..geom.meshio import CODE, Glb


class _Builder:
    """Glb.add_view copies the whole buffer each time it adds to it; a person with 43 motions adds some 13,000 pieces,
    so the new file's bytes are gathered in a list here and joined once."""

    def __init__(self, g: Glb):
        self.g = g
        self.chunks: list[bytes] = []
        self.n = 0
        g.j["buffers"] = [{"byteLength": 0}]
        g.j["bufferViews"] = []
        g.j["accessors"] = []

    def add_view(self, data: bytes, target: int | None = None) -> int:
        pad = (-self.n) % 4
        if pad:
            self.chunks.append(b"\x00" * pad)
            self.n += pad
        v = {"buffer": 0, "byteOffset": self.n, "byteLength": len(data)}
        if target:
            v["target"] = target
        self.chunks.append(bytes(data))
        self.n += len(data)
        self.g.j["bufferViews"].append(v)
        return len(self.g.j["bufferViews"]) - 1

    def add_accessor(self, arr, kind: str, target: int | None = None, minmax: bool = False) -> int:
        arr = np.ascontiguousarray(arr)
        v = self.add_view(arr.tobytes(), target)
        a = {"bufferView": v, "componentType": CODE[arr.dtype], "count": int(arr.shape[0]), "type": kind}
        if minmax:
            flat = arr.reshape(arr.shape[0], -1)
            a["min"] = [float(x) for x in flat.min(0)]
            a["max"] = [float(x) for x in flat.max(0)]
        self.g.j["accessors"].append(a)
        return len(self.g.j["accessors"]) - 1

    def finish(self) -> None:
        self.g.bin = bytearray(b"".join(self.chunks))


def top4(J: np.ndarray, W: np.ndarray):
    """At most four influences a vertex (what the engine takes), heaviest first, renormalised."""
    J = np.asarray(J, np.int64)
    W = np.asarray(W, np.float64)
    if J.shape[1] > 4:
        o = np.argsort(-W, 1)[:, :4]
        J = np.take_along_axis(J, o, 1)
        W = np.take_along_axis(W, o, 1)
    if J.shape[1] < 4:
        J = np.c_[J, np.zeros((len(J), 4 - J.shape[1]), np.int64)]
        W = np.c_[W, np.zeros((len(W), 4 - W.shape[1]))]
    W = np.clip(W, 0, None)
    s = W.sum(1, keepdims=True)
    W = np.where(s > 0, W / np.maximum(s, 1e-12), np.c_[np.ones((len(W), 1)), np.zeros((len(W), 3))])
    return J, W


def dense_to_j4(Wd: np.ndarray, cols: np.ndarray | list):
    """A dense weight table (n x k, columns are skin joint indices `cols`) to JOINTS_0 / WEIGHTS_0."""
    cols = np.asarray(cols, np.int64)
    k = min(4, Wd.shape[1])
    o = np.argsort(-Wd, 1)[:, :k]
    J = cols[o]
    W = np.take_along_axis(Wd, o, 1)
    return top4(J, W)


def add_png(dst, img) -> int:
    """A Pillow image as a PNG texture (saved without the slow optimise pass); returns the texture index."""
    import io
    buf = io.BytesIO()
    img.save(buf, "PNG", compress_level=6)
    v = dst.add_view(buf.getvalue())
    j = dst.g.j
    j.setdefault("images", []).append({"bufferView": v, "mimeType": "image/png"})
    smp = {"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}
    samplers = j.setdefault("samplers", [])
    if smp not in samplers:
        samplers.append(smp)
    j.setdefault("textures", []).append({"source": len(j["images"]) - 1, "sampler": samplers.index(smp)})
    return len(j["textures"]) - 1


def _copy_accessor(src: Glb, dst, i: int) -> int:
    a = src.j["accessors"][i]
    arr = src.accessor(i)
    kind = a["type"]
    want = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8, 5122: np.int16, 5120: np.int8}[a["componentType"]]
    arr = np.asarray(arr).astype(want)
    return dst.add_accessor(arr, kind, minmax=("min" in a))


def write(src_glb, out_path, prims: list[dict], materials: list | None = None, add_animations: list | None = None,
          extras: dict | None = None, keep_animations: bool = True, new_bones: list | None = None,
          extra_channels: dict | None = None, drop_channels: dict | None = None,
          rest_moves: dict | None = None) -> dict:
    """new_bones: [{"name", "parent" (a node name), "head" (world, metres)}] - extra joints (twist, helper, eye, cloth),
    each a child of its parent at that place with the parent's own turn, added to the skin; weight columns past the
    old skin's joints refer to them in the order given.
    extra_channels: {clip name: [channels as in add_animations]} added to the source's own clips (new bones' motion).
    drop_channels: {clip name: {node names}} the source clip's own channels for those nodes left out (replaced).
    rest_moves: {"local": {node name: [dx,dy,dz] in its parent's frame}, "world": {joint name: [dx,dy,dz] world}} - the
    rest pose moved (body.proportions): each named node's translation and its translation tracks shifted by its local
    move, each moved joint's inverse bind matrix made again so the skin binds where the prims' new positions are."""
    src = Glb.load(Path(src_glb))
    sj = src.j
    g_out = Glb.new()
    dst = _Builder(g_out)
    dj = g_out.j
    dj["asset"] = {"version": "2.0", "generator": "Polysmith"}
    dj["nodes"] = copy.deepcopy(sj["nodes"])
    rl = {k: np.asarray(v, float) for k, v in ((rest_moves or {}).get("local") or {}).items()}
    rw = {k: np.asarray(v, float) for k, v in ((rest_moves or {}).get("world") or {}).items()}
    for n in dj["nodes"]:
        if n.get("name") in rl:
            if "matrix" in n:
                raise ValueError(f"rest_moves: node {n['name']} is given by a matrix; only translations are moved")
            n["translation"] = [float(a + b) for a, b in zip(n.get("translation", [0.0, 0.0, 0.0]), rl[n["name"]])]
    dj["scenes"] = copy.deepcopy(sj.get("scenes", [{"nodes": [0]}]))
    dj["scene"] = sj.get("scene", 0)
    for k in ("extensionsUsed",):
        if k in sj:
            dj[k] = list(sj[k])
    # pictures and materials
    img_map = {}
    dj["samplers"] = copy.deepcopy(sj.get("samplers", []))
    dj.setdefault("images", [])
    dj.setdefault("textures", [])

    def use_image(old_tex):
        if old_tex in img_map:
            return img_map[old_tex]
        t = sj["textures"][old_tex]
        data = src.image_bytes(t["source"])
        mime = sj["images"][t["source"]].get("mimeType", "image/png")
        v = dst.add_view(data)
        dj["images"].append({"bufferView": v, "mimeType": mime})
        nt = {"source": len(dj["images"]) - 1}
        if "sampler" in t:
            nt["sampler"] = t["sampler"]
        dj["textures"].append(nt)
        img_map[old_tex] = len(dj["textures"]) - 1
        return img_map[old_tex]

    def fix_mat(m: dict) -> dict:
        m = copy.deepcopy(m)

        def walk(o):
            if isinstance(o, dict):
                for k, val in list(o.items()):
                    if isinstance(val, dict) and "index" in val and k.endswith("Texture"):
                        if "image" in val:                       # a new picture
                            val["index"] = add_png(dst, val.pop("image"))
                        elif "_src" in val:
                            val["index"] = use_image(val.pop("_src"))
                        else:
                            val["index"] = use_image(val["index"])
                    else:
                        walk(val)
            elif isinstance(o, list):
                for x in o:
                    walk(x)
        walk(m)
        return m

    mats = materials if materials is not None else sj.get("materials", [])
    dj["materials"] = [fix_mat(m) for m in mats]
    # the skin (inverse bind matrices copied; new joints added)
    dj["skins"] = []
    world = src.world_matrices()
    name_ix = {n.get("name"): i for i, n in enumerate(dj["nodes"])}
    for si, sk in enumerate(sj.get("skins", [])):
        ns = copy.deepcopy(sk)
        ibm = src.accessor(sk["inverseBindMatrices"]).astype(np.float64).reshape(-1, 4, 4) \
            if "inverseBindMatrices" in sk else np.tile(np.eye(4), (len(sk["joints"]), 1, 1)).transpose(0, 2, 1)
        if rw:
            ibm = ibm.copy()
            for k, ni in enumerate(sk["joints"]):
                d = rw.get(sj["nodes"][ni].get("name"))
                if d is None:
                    continue
                Wt_ = world[ni]
                Wn_ = np.array(Wt_)
                Wn_[:3, 3] += d
                ibm[k] = (np.linalg.inv(Wn_) @ Wt_ @ ibm[k].T).T     # the same skin matrix at the new rest
        extra = []
        if si == 0:
            for nb in new_bones or []:
                pi = name_ix[nb["parent"]]
                Wp = world[pi]
                Wn = np.array(Wp)
                Wn[:3, 3] = np.asarray(nb["head"], float)
                local = np.linalg.inv(Wp) @ Wn
                dj["nodes"].append({"name": nb["name"], "translation": [float(x) for x in local[:3, 3]]})
                ni = len(dj["nodes"]) - 1
                dj["nodes"][pi].setdefault("children", []).append(ni)
                name_ix[nb["name"]] = ni
                ns["joints"].append(ni)
                extra.append(np.linalg.inv(Wn).T)                   # stored column-major, as glTF reads it
        if extra:
            ibm = np.concatenate([ibm, np.stack(extra)])
        ns["inverseBindMatrices"] = dst.add_accessor(ibm.reshape(-1, 16).astype(np.float32), "MAT4")
        dj["skins"].append(ns)
    # meshes: group the prims by mesh name onto the old skinned mesh node(s)
    old_mesh_nodes = [i for i, n in enumerate(dj["nodes"]) if "mesh" in n and "skin" in n]
    if not old_mesh_nodes:
        raise ValueError("the source has no skinned mesh")
    skin_i = dj["nodes"][old_mesh_nodes[0]]["skin"]
    parent_of = {c: i for i, n in enumerate(dj["nodes"]) for c in n.get("children", [])}
    host = parent_of.get(old_mesh_nodes[0])
    by_mesh: dict[str, list] = {}
    for p in prims:
        by_mesh.setdefault(p.get("mesh") or dj["nodes"][old_mesh_nodes[0]].get("name") or "Body", []).append(p)
    dj["meshes"] = []
    # every old mesh node is removed from the scene (kept as an empty node so indices stay put)
    for i in old_mesh_nodes:
        for k in ("mesh", "skin"):
            dj["nodes"][i].pop(k, None)
    new_nodes = []
    for mi, (mname, plist) in enumerate(by_mesh.items()):
        out_prims = []
        targets_names = None
        for p in plist:
            J, Wt = top4(p["J"], p["W"])
            at = {"POSITION": dst.add_accessor(np.asarray(p["P"], np.float32), "VEC3", 34962, minmax=True)}
            if p.get("N") is not None:
                n = np.asarray(p["N"], np.float32)
                n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
                at["NORMAL"] = dst.add_accessor(n, "VEC3", 34962)
            if p.get("UV") is not None:
                at["TEXCOORD_0"] = dst.add_accessor(np.asarray(p["UV"], np.float32), "VEC2", 34962)
            at["JOINTS_0"] = dst.add_accessor(J.astype(np.uint16), "VEC4", 34962)
            at["WEIGHTS_0"] = dst.add_accessor(Wt.astype(np.float32), "VEC4", 34962)
            F = np.asarray(p["F"], np.uint32).ravel()
            pr = {"attributes": at, "indices": dst.add_accessor(F, "SCALAR", 34963), "mode": 4}
            if p.get("material") is not None:
                pr["material"] = int(p["material"])
            if p.get("targets"):
                pr["targets"] = [{"POSITION": dst.add_accessor(np.asarray(d, np.float32), "VEC3", 34962, minmax=True)}
                                 for d in p["targets"].values()]
                targets_names = list(p["targets"])
            out_prims.append(pr)
        mesh = {"name": mname, "primitives": out_prims}
        if targets_names:
            mesh["extras"] = {"targetNames": targets_names}
        dj["meshes"].append(mesh)
        dj["nodes"].append({"name": mname, "mesh": mi, "skin": skin_i})
        new_nodes.append(len(dj["nodes"]) - 1)
    if host is not None:
        dj["nodes"][host].setdefault("children", []).extend(new_nodes)
    else:
        dj["scenes"][dj["scene"]]["nodes"].extend(new_nodes)
    # animations
    dj["animations"] = []
    if keep_animations:
        for a in sj.get("animations", []):
            gone = (drop_channels or {}).get(a.get("name", ""), set())
            chans = [c for c in a["channels"] if sj["nodes"][c["target"]["node"]].get("name") not in gone]
            na = {"name": a.get("name", ""), "channels": copy.deepcopy(chans), "samplers": []}
            shift = {}
            for c in chans:
                nm = sj["nodes"][c["target"]["node"]].get("name")
                if c["target"]["path"] == "translation" and nm in rl:
                    shift[c["sampler"]] = rl[nm]
            old_ix = sorted({c["sampler"] for c in chans})
            remap = {o: k for k, o in enumerate(old_ix)}
            for c in na["channels"]:
                c["sampler"] = remap[c["sampler"]]
            for o in old_ix:
                s = a["samplers"][o]
                interp = s.get("interpolation", "LINEAR")
                if o in shift:
                    v = src.accessor(s["output"]).astype(np.float64).reshape(-1, 3)
                    if interp == "CUBICSPLINE":
                        v[1::3] += shift[o]                    # the values; the tangents keep
                    else:
                        v += shift[o]
                    outp = dst.add_accessor(v.astype(np.float32), "VEC3")
                else:
                    outp = _copy_accessor(src, dst, s["output"])
                na["samplers"].append({"input": _copy_accessor(src, dst, s["input"]), "output": outp,
                                       "interpolation": interp})
            dj["animations"].append(na)
    name_to_node = {n.get("name"): i for i, n in enumerate(dj["nodes"])}
    for na in dj.get("animations", []):
        for ch in (extra_channels or {}).get(na["name"], []):
            node = name_to_node.get(ch["node"])
            if node is None:
                continue
            t = np.asarray(ch["times"], np.float32)
            v = np.asarray(ch["values"], np.float32)
            kind = {"rotation": "VEC4", "translation": "VEC3", "scale": "VEC3"}[ch["path"]]
            na["samplers"].append({"input": dst.add_accessor(t, "SCALAR", minmax=True),
                                   "output": dst.add_accessor(v, kind), "interpolation": "LINEAR"})
            na["channels"].append({"sampler": len(na["samplers"]) - 1, "target": {"node": node, "path": ch["path"]}})
    for a in add_animations or []:
        na = {"name": a["name"], "channels": [], "samplers": []}
        for ch in a["channels"]:
            node = name_to_node.get(ch["node"])
            if node is None:
                continue
            t = np.asarray(ch["times"], np.float32)
            v = np.asarray(ch["values"], np.float32)
            kind = {"rotation": "VEC4", "translation": "VEC3", "scale": "VEC3"}[ch["path"]]
            na["samplers"].append({"input": dst.add_accessor(t, "SCALAR", minmax=True),
                                   "output": dst.add_accessor(v, kind), "interpolation": ch.get("interpolation", "LINEAR")})
            na["channels"].append({"sampler": len(na["samplers"]) - 1, "target": {"node": node, "path": ch["path"]}})
        if na["channels"]:
            dj["animations"].append(na)
    if not dj["animations"]:
        dj.pop("animations")
    if extras:
        dj.setdefault("extras", {}).update(extras)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    dst.finish()
    g_out.save(out)
    return {"file": str(out), "bytes": out.stat().st_size, "meshes": list(by_mesh),
            "primitives": sum(len(v) for v in by_mesh.values()),
            "vertices": int(sum(len(p["P"]) for p in prims)), "triangles": int(sum(len(p["F"]) for p in prims)),
            "animations": len(dj.get("animations", []))}
