"""A model as one surface with its textures, read and written without Blender (Phase 5, the object lane).

    s = Surface.load(glb)          every triangle of every mesh node in world space (metres, Y up, front +Z), with each
                                   corner's texture coordinate, normal and tangent, and each face's material
    s.textures(face_material)      the colour, metal-roughness, occlusion, normal and emission pictures of each material
    write(path, P, F, UV, N, T, maps, ...)   one mesh, one material, its maps packed inside: what every finishing stage
                                   writes (mesh.uv, mesh.bake, mesh.lod, mesh.texture_up, asset.export)

Corner-based on purpose: a .glb splits a vertex wherever its texture coordinate or normal changes, so a "vertex" is a
corner's worth of attributes. `weld()` gives the positions joined back into one surface (what retopology, unwrapping,
levels of detail and collision need), with the map from each corner to its welded vertex.
"""
from __future__ import annotations

import io
import json
import struct
from pathlib import Path

import numpy as np

from .meshio import Glb

SLOTS = ("baseColorTexture", "metallicRoughnessTexture", "occlusionTexture", "normalTexture", "emissiveTexture")


class Surface:
    def __init__(self, g: Glb, P, F, UV, N, T, FM, materials):
        self.g, self.P, self.F, self.UV, self.N, self.T, self.FM, self.materials = g, P, F, UV, N, T, FM, materials

    @classmethod
    def load(cls, path) -> "Surface":
        g = Glb.load(path)
        m = g.mesh()
        T = _tangents_of(g)
        if T is not None and len(T) != len(m["P"]):
            T = None
        N = m["N"] if m["N"] is not None else vertex_normals(m["P"], m["F"])
        return cls(g, m["P"], m["F"], m["UV"], N, T, m["face_material"], m["materials"])

    def maps(self) -> dict[int, dict]:
        """Material index -> {"baseColorTexture": PIL image or None, ..., "factors": {...}}."""
        out = {}
        for mi in sorted(set(int(x) for x in np.unique(self.FM))):
            mat = self.materials[mi] if 0 <= mi < len(self.materials) else {}
            pbr = mat.get("pbrMetallicRoughness") or {}
            d = {s: (self.g.texture_image(mat, s) if mat else None) for s in SLOTS}
            d["factors"] = {"baseColor": list(pbr.get("baseColorFactor", [1, 1, 1, 1])),
                            "metallic": float(pbr.get("metallicFactor", 1.0)), "roughness": float(pbr.get("roughnessFactor", 1.0)),
                            "emissive": list(mat.get("emissiveFactor", [0, 0, 0])),
                            "normal_scale": float((mat.get("normalTexture") or {}).get("scale", 1.0)),
                            "alpha_mode": mat.get("alphaMode", "OPAQUE"), "double_sided": bool(mat.get("doubleSided"))}
            out[mi] = d
        return out

    def weld(self, rel: float = 1e-6) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(positions welded, faces on them, map from each corner-vertex to its welded vertex)."""
        return weld(self.P, self.F, rel)


def weld(P: np.ndarray, F: np.ndarray, rel: float = 1e-6) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    diag = float(np.linalg.norm(P.max(0) - P.min(0))) or 1.0
    q = np.round(P / (diag * rel)).astype(np.int64)
    _, first, inv = np.unique(q, axis=0, return_index=True, return_inverse=True)
    inv = inv.ravel()
    return P[first], inv[F], inv


def vertex_normals(P: np.ndarray, F: np.ndarray) -> np.ndarray:
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    N = np.zeros_like(P)
    for k in range(3):
        np.add.at(N, F[:, k], n)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


def tangents(P, F, UV, N) -> np.ndarray:
    """Per-vertex tangents (xyz, w = handedness) from the texture coordinates, averaged and made square to the normal.
    Written into every file Polysmith bakes a normal map for, and used by the bake itself, so the engine reads the map
    in exactly the frame it was made in."""
    p0, p1, p2 = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]
    t0, t1, t2 = UV[F[:, 0]], UV[F[:, 1]], UV[F[:, 2]]
    e1, e2 = p1 - p0, p2 - p0
    d1, d2 = t1 - t0, t2 - t0
    r = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    r = np.where(np.abs(r) > 1e-20, 1.0 / np.where(np.abs(r) > 1e-20, r, 1.0), 0.0)
    # glTF's texture coordinates run down the picture (v = 0 at the top), so the bitangent is flipped against v
    sdir = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) * r[:, None]
    tdir = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) * r[:, None]
    Tv = np.zeros_like(P)
    Bv = np.zeros_like(P)
    for k in range(3):
        np.add.at(Tv, F[:, k], sdir)
        np.add.at(Bv, F[:, k], tdir)
    Tv = Tv - N * (Tv * N).sum(1, keepdims=True)
    bad = np.linalg.norm(Tv, axis=1) < 1e-12
    if bad.any():                                            # no texture direction here: any direction square to the normal
        alt = np.where(np.abs(N[:, :1]) < 0.9, np.array([[1.0, 0, 0]]), np.array([[0, 1.0, 0]]))
        Tv[bad] = np.cross(N[bad], alt[bad])
    Tv /= np.maximum(np.linalg.norm(Tv, axis=1, keepdims=True), 1e-12)
    # glTF's bitangent points up the picture, toward smaller v: the opposite of Bv (along growing v)
    w = np.where((np.cross(N, Tv) * -Bv).sum(1) < 0.0, -1.0, 1.0)
    return np.c_[Tv, w]


def _tangents_of(g: Glb):
    out = []
    nodes = g.j.get("nodes", [])
    meshes = g.j.get("meshes", [])
    world = g.world_matrices()
    skinned = {n.get("mesh") for n in nodes if "skin" in n}
    for i, n in enumerate(nodes):
        if "mesh" not in n or n["mesh"] >= len(meshes):
            continue
        m = np.eye(4) if n["mesh"] in skinned else world[i]
        for prim in meshes[n["mesh"]].get("primitives", []):
            if prim.get("mode", 4) != 4 or "POSITION" not in prim.get("attributes", {}):
                continue
            at = prim["attributes"]
            if "TANGENT" not in at:
                return None
            t = g.accessor(at["TANGENT"]).astype(np.float64)
            xyz = t[:, :3] @ m[:3, :3].T
            xyz /= np.maximum(np.linalg.norm(xyz, axis=1, keepdims=True), 1e-12)
            out.append(np.c_[xyz, t[:, 3] if t.shape[1] > 3 else np.ones(len(t))])
    return np.concatenate(out) if out else None


# ------------------------------------------------------------------------------------------------ writing
def _png(img) -> bytes:
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


def write(path, meshes: list[dict], maps: dict | None = None, factors: dict | None = None, name: str = "model",
          extras: dict | None = None, extra_nodes: list[dict] | None = None) -> Path:
    """One .glb: every entry of `meshes` ({"P", "F", "UV", "N", "T" (optional), "name"}) is its own node under one root,
    all sharing one material made of `maps` (slot -> PIL image; occlusion and metal-roughness may be the same picture).
    `extra_nodes`: [{"name", "P", "F"}] plain meshes with no material (collision shapes), named as the engine expects, or
    [{"name", "translation"}] empty nodes (a socket). A mesh entry may carry "translation" (its pivot) and "extras".
    Positions are in metres, Y up, front +Z (glTF's own)."""
    maps = {k: v for k, v in (maps or {}).items() if v is not None}
    factors = factors or {}
    j = {"asset": {"version": "2.0", "generator": "Polysmith"}, "scene": 0, "scenes": [{"nodes": [0]}],
         "nodes": [{"name": name, "children": []}], "meshes": [], "accessors": [], "bufferViews": [], "buffers": [],
         "materials": []}
    binb = bytearray()

    def view(data: bytes, target=None) -> int:
        nonlocal binb
        binb += b"\x00" * ((4 - len(binb) % 4) % 4)
        v = {"buffer": 0, "byteOffset": len(binb), "byteLength": len(data)}
        if target:
            v["target"] = target
        binb += data
        j["bufferViews"].append(v)
        return len(j["bufferViews"]) - 1

    def acc(arr, kind, target=None, minmax=False) -> int:
        arr = np.ascontiguousarray(arr)
        code = {np.dtype(np.float32): 5126, np.dtype(np.uint32): 5125}[arr.dtype]
        a = {"bufferView": view(arr.tobytes(), target), "componentType": code, "count": int(arr.shape[0]), "type": kind}
        if minmax:
            a["min"] = [float(x) for x in arr.min(0)]
            a["max"] = [float(x) for x in arr.max(0)]
        j["accessors"].append(a)
        return len(j["accessors"]) - 1

    tex_of: dict[int, int] = {}

    def texture(img) -> int:
        k = id(img)
        if k not in tex_of:
            j.setdefault("images", []).append({"bufferView": view(_png(img)), "mimeType": "image/png"})
            if not j.get("samplers"):
                j["samplers"] = [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}]
            j.setdefault("textures", []).append({"source": len(j["images"]) - 1, "sampler": 0})
            tex_of[k] = len(j["textures"]) - 1
        return tex_of[k]

    pbr = {"baseColorFactor": factors.get("baseColor", [1, 1, 1, 1]), "metallicFactor": factors.get("metallic", 1.0),
           "roughnessFactor": factors.get("roughness", 1.0)}
    if "baseColorTexture" in maps:
        pbr["baseColorTexture"] = {"index": texture(maps["baseColorTexture"])}
    if "metallicRoughnessTexture" in maps:
        pbr["metallicRoughnessTexture"] = {"index": texture(maps["metallicRoughnessTexture"])}
    mat = {"name": name + "_material", "pbrMetallicRoughness": pbr, "doubleSided": bool(factors.get("double_sided", False))}
    if "occlusionTexture" in maps:
        mat["occlusionTexture"] = {"index": texture(maps["occlusionTexture"])}
    if "normalTexture" in maps:
        mat["normalTexture"] = {"index": texture(maps["normalTexture"]), "scale": 1.0}
    if "emissiveTexture" in maps:
        mat["emissiveTexture"] = {"index": texture(maps["emissiveTexture"])}
        mat["emissiveFactor"] = factors.get("emissive", [1, 1, 1])
    j["materials"].append(mat)
    for m in meshes:
        P = np.asarray(m["P"], np.float32)
        attrs = {"POSITION": acc(P, "VEC3", 34962, True)}
        if m.get("N") is not None:
            attrs["NORMAL"] = acc(np.asarray(m["N"], np.float32), "VEC3", 34962)
        if m.get("UV") is not None:
            attrs["TEXCOORD_0"] = acc(np.asarray(m["UV"], np.float32), "VEC2", 34962)
        if m.get("T") is not None and "normalTexture" in maps:
            attrs["TANGENT"] = acc(np.asarray(m["T"], np.float32), "VEC4", 34962)
        idx = acc(np.asarray(m["F"], np.uint32).reshape(-1, 1), "SCALAR", 34963)
        j["meshes"].append({"name": m.get("name") or name, "primitives": [{"attributes": attrs, "indices": idx, "mode": 4,
                                                                              "material": 0}]})
        node = {"name": m.get("name") or name, "mesh": len(j["meshes"]) - 1}
        if m.get("translation") is not None:
            node["translation"] = [float(x) for x in m["translation"]]
        if m.get("extras"):
            node["extras"] = m["extras"]
        j["nodes"].append(node)
        j["nodes"][0]["children"].append(len(j["nodes"]) - 1)
    for e in extra_nodes or []:
        node = {"name": e["name"]}
        if e.get("P") is not None:                           # a plain mesh (a collision shape); else an empty (a socket)
            P = np.asarray(e["P"], np.float32)
            attrs = {"POSITION": acc(P, "VEC3", 34962, True)}
            idx = acc(np.asarray(e["F"], np.uint32).reshape(-1, 1), "SCALAR", 34963)
            j["meshes"].append({"name": e["name"], "primitives": [{"attributes": attrs, "indices": idx, "mode": 4}]})
            node["mesh"] = len(j["meshes"]) - 1
        if e.get("translation") is not None:
            node["translation"] = [float(x) for x in e["translation"]]
        if e.get("extras"):
            node["extras"] = e["extras"]
        j["nodes"].append(node)
        j["nodes"][0]["children"].append(len(j["nodes"]) - 1)
    if extras:
        j["nodes"][0]["extras"] = extras
    binb += b"\x00" * ((4 - len(binb) % 4) % 4)
    j["buffers"] = [{"byteLength": len(binb)}]
    js = json.dumps(j, separators=(",", ":")).encode("utf-8")
    js += b" " * ((4 - len(js) % 4) % 4)
    total = 12 + 8 + len(js) + 8 + len(binb)
    out = struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<II", len(js), 0x4E4F534A) + js \
        + struct.pack("<II", len(binb), 0x004E4942) + bytes(binb)
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".part")
    tmp.write_bytes(out)
    tmp.replace(p)
    return p
