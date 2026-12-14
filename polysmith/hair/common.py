"""What every hair stage shares: the subject (the likeness target and the template head fitted to it), mesh helpers, the
hair asset's own state file, and a small .glb writer that carries what hair needs (tangents along the flow, vertex
colours, several materials, a skin).

Units. The hair is made in the likeness target's own frame and units, the same frame the head's stages write their
head in (head.npz, model.glb), so the hair's file lies on the head's file with no transform; head.join's placement
(head_scale, translation_m) puts both on the body. Real sizes (a strand's step, a strip's width) come from `k`, metres
per target unit, set by the eyes: the distance between the fitted eyeballs' centres is taken as 63 mm (head.join's own
rule, ipd_m).

    subject(rec)          -> the target mesh with each face's and vertex's colour, the fitted template, k, the scalp
    save_state / load_state   hair.npz in a stage folder
    write_glb(path, meshes, materials, skin=None)   the hair's .glb
"""
from __future__ import annotations

import io
import json
import struct
from pathlib import Path

import numpy as np
from scipy import sparse
from scipy.spatial import cKDTree

from .. import paths, store

IPD_M = 0.063
STATE = "hair.npz"


class HairError(store.StoreError):
    pass


# ------------------------------------------------------------------------------------------------ the subject
def hair_rec(rec: dict) -> dict:
    h = rec.get("hair")
    if not h:
        raise HairError(f"{rec['id']} is not a hair asset (make one with hair.new from a head asset)")
    return h


def head_fit_state(rec: dict) -> dict:
    """The template head as head.fit left it (positions of every template vertex in the target's frame), kept in the hair
    asset's in\\ when hair.new took it."""
    h = hair_rec(rec)
    p = store.folder(rec["id"]) / h["fit_state"]
    z = np.load(p, allow_pickle=False)
    meta = json.loads(str(z["meta"]))
    meta["P"] = z["P"]
    return meta


def target_onto_fit(rec: dict, t: dict, Pt: np.ndarray) -> dict | None:
    """Build Q, Q4.2: the likeness target brought onto the fitted head. A head fitted to its portrait takes the
    portrait's proportions, and the generated model no longer lies on it (the first subject's stood 1.26 times the
    head's size and 6 degrees turned): its hair was cut 41 mm off the scalp, the skin's colour was read on hair and
    shadow, and long hair was split as a bob. The target's own face points (head.landmarks) are laid on the fitted
    template's by one similarity, and the hair is made on the target so placed. None when the head has no landmarks,
    or the two already lie on each other (a head fitted to the model itself)."""
    from ..head import landmarks as lmk
    try:
        head = store.load(hair_rec(rec)["head_asset"])
        lf = (head.get("head") or {}).get("landmarks")
        if not lf:
            return None
        from .. import paths
        L = json.loads((paths.root() / lf).read_text(encoding="utf-8"))
        pts, wt = np.asarray(L["target"]["points"], float), np.asarray(L["target"]["weight"], float)
        tp = lmk.template_points(t, None, None)
        vid, tw = np.asarray(tp["vertex"], np.int64), np.asarray(tp["weight"], float)
    except Exception:  # noqa: BLE001 - without the head's points the target is used where it is, as before
        return None
    from ..head.under_hair import target_onto_head
    eL, eR = Pt[t["parts"]["eyeball_L"]].mean(0), Pt[t["parts"]["eyeball_R"]].mean(0)
    return target_onto_head(pts, wt, Pt, vid, tw, 1000.0 * IPD_M / max(float(np.linalg.norm(eL - eR)), 1e-9))


def placed_target(rec: dict, P: np.ndarray) -> np.ndarray:
    """The likeness target's points as the hair lane uses them (subject()): laid on the fitted head by one similarity on
    the face points, or as they are when the two already lie on each other."""
    from ..head import template as tm
    st = head_fit_state(rec)
    t = tm.load(st.get("template") or "ict")
    onto = target_onto_fit(rec, t, np.asarray(st["P"], float))
    if onto is None:
        return P
    return (onto["scale"] * (np.asarray(P, float) @ np.asarray(onto["R"]).T) + np.asarray(onto["t"])).astype(np.asarray(P).dtype)


def subject(rec: dict) -> dict:
    """The likeness target (stage 00) with colours, the fitted template's skin, and the scale."""
    from ..geom.meshio import Glb
    from ..head import render, template as tm
    g = Glb.load(store.model_of(rec, 0))
    m = g.mesh()
    texs = []
    for mat in m["materials"]:
        try:
            im = g.texture_image(mat, "baseColorTexture")
            texs.append(None if im is None else im.convert("RGB"))
        except Exception:  # noqa: BLE001
            texs.append(None)
    P, F, UV = m["P"], m["F"], m["UV"]
    fm = m["face_material"]
    # each face's colour: the texture at its corners and middle, averaged (a generated texture is noisy per texel)
    fcol = np.full((len(F), 3), 160.0)
    for k, tx in enumerate(texs):
        if tx is None:
            continue
        sel = np.nonzero(fm == k)[0]
        if not len(sel):
            continue
        arr = np.asarray(tx)
        acc = np.zeros((len(sel), 3))
        uvs = [UV[F[sel, 0]], UV[F[sel, 1]], UV[F[sel, 2]], UV[F[sel]].mean(1)]
        for uv in uvs:
            acc += render.sample(arr, uv[:, 0], uv[:, 1])[:, :3]
        fcol[sel] = acc / len(uvs)
    st = head_fit_state(rec)
    t = tm.load(st.get("template") or "ict")
    Pt = np.asarray(st["P"], float)
    # build Q, Q4.2: the hair is cut from the target laid on the fitted head by one similarity on its face points
    # (head.fit draws the skull in under the hair so placed). The target as the portrait-led fit moves it was tried
    # and taken back: the fit moves the face and leaves the hair its size, half as large again in area on this head
    onto, placed = target_onto_fit(rec, t, Pt), "where it stood"
    if onto is not None:
        P = (onto["scale"] * (np.asarray(P, float) @ np.asarray(onto["R"]).T) + np.asarray(onto["t"])).astype(P.dtype)
        placed = "by one similarity on its face points"
    eL, eR = Pt[t["parts"]["eyeball_L"]].mean(0), Pt[t["parts"]["eyeball_R"]].mean(0)
    k = IPD_M / max(float(np.linalg.norm(eL - eR)), 1e-9)
    skin_f = tm.faces_of(t, ["face", "head_neck"])
    return {"P": P, "F": F, "UV": UV, "face_material": fm, "materials": m["materials"], "textures": texs, "fcol": fcol,
            "glb": g, "t": t, "Pt": Pt, "skin_faces": skin_f, "k": k, "eyes": (eL, eR), "head_state": st,
            "onto_fit": onto, "target_placed": placed}


# ------------------------------------------------------------------------------------------------ mesh helpers
def face_normals(P: np.ndarray, F: np.ndarray) -> np.ndarray:
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-18)


def face_areas(P: np.ndarray, F: np.ndarray) -> np.ndarray:
    return np.linalg.norm(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]), axis=1) / 2


def vertex_normals(P: np.ndarray, F: np.ndarray) -> np.ndarray:
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    N = np.zeros_like(P)
    for c in range(3):
        np.add.at(N, F[:, c], n)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-18)


def weld(P: np.ndarray, F: np.ndarray, tol: float, keep_all: bool = False) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Positions within tol joined. Returns (P welded, F on them, map old vertex -> welded vertex). Faces that collapse
    are dropped unless keep_all (then F keeps one row per input face, the same order)."""
    q = np.round(P / max(tol, 1e-12)).astype(np.int64)
    _, first, inv = np.unique(q, axis=0, return_index=True, return_inverse=True)
    inv = inv.reshape(-1)
    Fw = inv[F]
    if keep_all:
        return P[first], Fw, inv
    ok = (Fw[:, 0] != Fw[:, 1]) & (Fw[:, 1] != Fw[:, 2]) & (Fw[:, 0] != Fw[:, 2])
    return P[first], Fw[ok], inv


def edge_faces(F: np.ndarray):
    """Each undirected edge (sorted pair) with the faces on it: (edges (e,2), face per half-edge (3m,), edge per half-edge)."""
    he = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    key = np.sort(he, 1)
    E, inv = np.unique(key, axis=0, return_inverse=True)
    fid = np.tile(np.arange(len(F)), 3)
    return E, fid, inv.reshape(-1)


def face_adjacency(F: np.ndarray) -> np.ndarray:
    """Pairs of faces that share an edge (manifold edges only: an edge on more than two faces joins none)."""
    E, fid, einv = edge_faces(F)
    order = np.argsort(einv, kind="stable")
    e_sorted = einv[order]
    f_sorted = fid[order]
    counts = np.bincount(einv, minlength=len(E))
    starts = np.r_[0, np.cumsum(counts)[:-1]]
    two = np.nonzero(counts == 2)[0]
    a = f_sorted[starts[two]]
    b = f_sorted[starts[two] + 1]
    _ = e_sorted
    return np.stack([a, b], 1)


def components(n: int, pairs: np.ndarray) -> np.ndarray:
    from scipy.sparse.csgraph import connected_components
    if not len(pairs):
        return np.arange(n)
    A = sparse.coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(n, n))
    return connected_components(A, directed=False)[1]


def boundary_loops(F: np.ndarray) -> list[np.ndarray]:
    """The open edges' loops (vertex ids in order)."""
    E, fid, einv = edge_faces(F)
    counts = np.bincount(einv, minlength=len(E))
    # directed open half-edges, in the faces' own winding
    he = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    open_he = he[counts[einv] == 1]
    nxt = {}
    for a, b in open_he.tolist():
        nxt.setdefault(a, []).append(b)
    loops, used = [], set()
    for a0 in list(nxt):
        if a0 in used:
            continue
        loop, a = [], a0
        while a not in used and a in nxt:
            used.add(a)
            loop.append(a)
            cand = [b for b in nxt[a] if b not in used]
            if not cand:
                break
            a = cand[0]
        if len(loop) >= 3:
            loops.append(np.asarray(loop, np.int64))
    return loops


def vertex_laplacian(n: int, F: np.ndarray) -> sparse.csr_matrix:
    E, _, _ = edge_faces(F)
    i, j = E[:, 0], E[:, 1]
    A = sparse.coo_matrix((np.ones(len(E) * 2), (np.r_[i, j], np.r_[j, i])), shape=(n, n)).tocsr()
    A.data[:] = 1.0
    d = np.asarray(A.sum(1)).ravel()
    return (sparse.diags(d) - A).tocsr(), A


def taubin(P: np.ndarray, F: np.ndarray, iters: int = 20, lam: float = 0.5, mu: float = -0.53,
           fixed: np.ndarray | None = None) -> np.ndarray:
    """Smoothing that does not shrink (Taubin 1995): a step in, a slightly larger step out, repeated."""
    n = len(P)
    _, A = vertex_laplacian(n, F)
    d = np.asarray(A.sum(1)).ravel()
    W = sparse.diags(1.0 / np.maximum(d, 1)) @ A
    X = P.copy()
    for _ in range(iters):
        for f in (lam, mu):
            D = W @ X - X
            D[d == 0] = 0
            if fixed is not None:
                D[fixed] = 0
            X = X + f * D
    return X


class MeshQuery:
    """Nearest points on a fixed triangle mesh, asked many times (the tree over face middles is built once)."""

    def __init__(self, P: np.ndarray, F: np.ndarray):
        self.A, self.B, self.Cc = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]
        self.tree = cKDTree((self.A + self.B + self.Cc) / 3)
        self.n = len(F)

    def closest(self, Q: np.ndarray, k: int = 6):
        from ..geom.bake import _point_tri
        kk = min(k, self.n)
        _, cand = self.tree.query(Q, k=kk)
        if kk == 1:
            cand = cand[:, None]
        best_d = np.full(len(Q), np.inf)
        best_q = np.zeros_like(Q)
        best_f = np.zeros(len(Q), np.int64)
        for c in range(kk):
            f = cand[:, c]
            w, dist = _point_tri(Q, self.A[f], self.B[f], self.Cc[f])
            q = w[:, :1] * self.A[f] + w[:, 1:2] * self.B[f] + w[:, 2:3] * self.Cc[f]
            better = dist < best_d
            best_d[better] = dist[better]
            best_q[better] = q[better]
            best_f[better] = f[better]
        return best_q, best_f, best_d


def closest_on_mesh(P: np.ndarray, F: np.ndarray, Q: np.ndarray, k: int = 8):
    """Nearest point on the triangles to each query: (point, face, distance). Candidates from the k nearest face middles."""
    return MeshQuery(P, F).closest(Q, k)


# ------------------------------------------------------------------------------------------------ state
def save_state(d: Path, arrays: dict, meta: dict) -> None:
    out = {k: np.asarray(v) for k, v in arrays.items() if v is not None}
    out["meta"] = np.asarray(json.dumps(meta, default=lambda o: np.asarray(o).tolist()))
    tmp = Path(d) / (STATE + ".part.npz")
    np.savez_compressed(tmp, **out)
    tmp.replace(Path(d) / STATE)


def load_state(d: Path) -> tuple[dict, dict]:
    z = np.load(Path(d) / STATE, allow_pickle=False)
    meta = json.loads(str(z["meta"]))
    return {k: z[k] for k in z.files if k != "meta"}, meta


def stage_with(rec: dict, op_names: tuple, need: str = STATE):
    """The newest live stage among op_names whose folder has `need`."""
    for st in reversed(store.live_stages(rec)):
        if st["op"] in op_names and (store.stage_dir(rec, st) / need).is_file():
            return st
    return None


def need_stage(rec: dict, op_names: tuple, what: str):
    st = stage_with(rec, op_names)
    if st is None:
        raise HairError(f"{rec['id']} has no {what} yet: run {op_names[0]} first")
    return st, store.stage_dir(rec, st)


# ------------------------------------------------------------------------------------------------ the .glb writer
def _png(img) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def write_glb(path, meshes: list[dict], materials: list[dict], skin: dict | None = None, extras: dict | None = None,
              name: str = "hair") -> Path:
    """meshes: [{"name", "P", "F", "N", "UV"?, "T"? (xyzw), "C"? (rgba 0..1), "material" (index), "joints"? (n,4) and
    "weights"? (n,4) when skinned}]. materials: [{"name", "base_color": [r,g,b,a], "maps": {slot: PIL image},
    "alpha": "OPAQUE"|"MASK"|"BLEND", "cutoff", "double_sided", "roughness", "metallic", "anisotropy": strength or None,
    "extras"}]. skin: {"bones": [{"name", "parent" (index or -1), "head": xyz (rest, in this file's frame)}]}: every bone
    a node; meshes with joints are skinned to them."""
    j = {"asset": {"version": "2.0", "generator": "Polysmith hair"}, "scene": 0, "scenes": [{"nodes": []}],
         "nodes": [], "meshes": [], "accessors": [], "bufferViews": [], "buffers": [], "materials": []}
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
        code = {np.dtype(np.float32): 5126, np.dtype(np.uint32): 5125, np.dtype(np.uint16): 5123,
                np.dtype(np.uint8): 5121}[arr.dtype]
        a = {"bufferView": view(arr.tobytes(), target), "componentType": code, "count": int(arr.shape[0]), "type": kind}
        if minmax:
            a["min"] = [float(x) for x in arr.min(0)]
            a["max"] = [float(x) for x in arr.max(0)]
        j["accessors"].append(a)
        return len(j["accessors"]) - 1

    def texture(img) -> int:
        j.setdefault("images", []).append({"bufferView": view(_png(img)), "mimeType": "image/png"})
        if not j.get("samplers"):
            j["samplers"] = [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}]
        j.setdefault("textures", []).append({"source": len(j["images"]) - 1, "sampler": 0})
        return len(j["textures"]) - 1

    used_ext = set()
    for m in materials:
        pbr = {"baseColorFactor": [float(x) for x in m.get("base_color", [1, 1, 1, 1])],
               "metallicFactor": float(m.get("metallic", 0.0)), "roughnessFactor": float(m.get("roughness", 0.55))}
        maps = m.get("maps") or {}
        if maps.get("baseColorTexture") is not None:
            pbr["baseColorTexture"] = {"index": texture(maps["baseColorTexture"])}
        mat = {"name": m["name"], "pbrMetallicRoughness": pbr, "doubleSided": bool(m.get("double_sided", False))}
        if maps.get("normalTexture") is not None:
            mat["normalTexture"] = {"index": texture(maps["normalTexture"]), "scale": 1.0}
        if maps.get("occlusionTexture") is not None:
            mat["occlusionTexture"] = {"index": texture(maps["occlusionTexture"])}
        a = m.get("alpha", "OPAQUE")
        if a != "OPAQUE":
            mat["alphaMode"] = a
            if a == "MASK":
                mat["alphaCutoff"] = float(m.get("cutoff", 0.5))
        if m.get("anisotropy") is not None:          # the direction is each vertex's tangent (along the hair)
            mat.setdefault("extensions", {})["KHR_materials_anisotropy"] = {"anisotropyStrength": float(m["anisotropy"]),
                                                                            "anisotropyRotation": 0.0}
            used_ext.add("KHR_materials_anisotropy")
        if m.get("extras"):
            mat["extras"] = m["extras"]
        j["materials"].append(mat)
    if used_ext:
        j["extensionsUsed"] = sorted(used_ext)
    skin_index = None
    if skin and skin.get("bones"):
        bones = skin["bones"]
        base = len(j["nodes"])
        heads = np.asarray([b["head"] for b in bones], float)
        for bi, b in enumerate(bones):
            par = int(b.get("parent", -1))
            local = heads[bi] - (heads[par] if par >= 0 else 0.0)
            j["nodes"].append({"name": b["name"], "translation": [float(x) for x in local]})
        for bi, b in enumerate(bones):
            par = int(b.get("parent", -1))
            if par >= 0:
                j["nodes"][base + par].setdefault("children", []).append(base + bi)
            else:
                j["scenes"][0]["nodes"].append(base + bi)
        ibm = np.zeros((len(bones), 16), np.float32)
        for bi in range(len(bones)):
            M = np.eye(4)
            M[:3, 3] = -heads[bi]
            ibm[bi] = M.T.reshape(-1)                 # column-major, as glTF stores matrices
        j["skins"] = [{"joints": list(range(base, base + len(bones))), "inverseBindMatrices": acc(ibm, "MAT4"),
                       "skeleton": base, "name": skin.get("name", "hair_skin")}]
        skin_index = 0
    for m in meshes:
        P = np.asarray(m["P"], np.float32)
        attrs = {"POSITION": acc(P, "VEC3", 34962, True)}
        if m.get("N") is not None:
            attrs["NORMAL"] = acc(np.asarray(m["N"], np.float32), "VEC3", 34962)
        if m.get("UV") is not None:
            attrs["TEXCOORD_0"] = acc(np.asarray(m["UV"], np.float32), "VEC2", 34962)
        if m.get("T") is not None:
            attrs["TANGENT"] = acc(np.asarray(m["T"], np.float32), "VEC4", 34962)
        if m.get("C") is not None:
            attrs["COLOR_0"] = acc(np.asarray(m["C"], np.float32), "VEC4", 34962)
        if m.get("joints") is not None and skin_index is not None:
            attrs["JOINTS_0"] = acc(np.asarray(m["joints"], np.uint16), "VEC4", 34962)
            w = np.asarray(m["weights"], np.float32)
            w = w / np.maximum(w.sum(1, keepdims=True), 1e-9)
            attrs["WEIGHTS_0"] = acc(w.astype(np.float32), "VEC4", 34962)
        idx = acc(np.asarray(m["F"], np.uint32).reshape(-1, 1), "SCALAR", 34963)
        j["meshes"].append({"name": m["name"], "primitives": [{"attributes": attrs, "indices": idx, "mode": 4,
                                                               "material": int(m.get("material", 0))}]})
        node = {"name": m["name"], "mesh": len(j["meshes"]) - 1}
        if m.get("joints") is not None and skin_index is not None:
            node["skin"] = skin_index
        if m.get("extras"):
            node["extras"] = m["extras"]
        j["nodes"].append(node)
        j["scenes"][0]["nodes"].append(len(j["nodes"]) - 1)
    if extras:
        j["asset"]["extras"] = extras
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


def rel(p) -> str:
    try:
        return Path(p).resolve().relative_to(paths.root().resolve()).as_posix()
    except ValueError:
        return str(p)


def subject_eyes(rec: dict) -> tuple[np.ndarray, np.ndarray]:
    """The fitted head's two eyeball centres (target frame), without loading the target."""
    from ..head import template as tm
    st = head_fit_state(rec)
    t = tm.load(st.get("template") or "ict")
    Pt = np.asarray(st["P"], float)
    return Pt[t["parts"]["eyeball_L"]].mean(0), Pt[t["parts"]["eyeball_R"]].mean(0)


def keep_above(P: np.ndarray, Pt: np.ndarray, Fs: np.ndarray, min_m: float, reach_m: float) -> tuple[np.ndarray, int]:
    """Every point within reach_m of the template's skin and less than min_m outside it is moved out along the skin's
    normal to min_m (hair lying flat must sit on the head, never in it, or the head's skin shows through). Returns the
    points and how many moved."""
    q, f, d = MeshQuery(Pt, Fs).closest(P, k=6)
    n = face_normals(Pt, Fs)[f]
    h = ((P - q) * n).sum(1)
    low = (h < min_m) & (d < reach_m)
    P = P.copy()
    P[low] = P[low] + n[low] * (min_m - h[low])[:, None]
    return P, int(low.sum())


def orient_out(P: np.ndarray, F: np.ndarray, head_P: np.ndarray) -> int:
    """Wind the surface consistently (each face agreeing with its neighbours across every shared edge, walked face to
    face), then turn each connected piece so most of its area faces away from the head. Not face by face: a lock of
    hair has an underside that rightly faces the head. In place; returns how many faces were turned."""
    from collections import deque
    from scipy.spatial import cKDTree
    F0 = F.copy()
    nF = len(F)
    # adjacency on welded positions: a texture seam splits vertices but not the surface
    _Pw, Fw, _ = weld(P, F, 1e-6 * float(np.ptp(P, 0).max()), keep_all=True)
    d = np.r_[Fw[:, [0, 1]], Fw[:, [1, 2]], Fw[:, [2, 0]]]
    fid = np.tile(np.arange(nF), 3)
    key = np.sort(d, 1)
    order = np.lexsort((key[:, 1], key[:, 0]))
    ks = key[order]
    same = np.all(ks[1:] == ks[:-1], axis=1)
    pairs = [(order[i], order[i + 1]) for i in np.nonzero(same)[0]]
    nb = [[] for _ in range(nF)]
    for a, b in pairs:
        fa, fb = fid[a], fid[b]
        # agree when the shared edge is walked in opposite directions
        agree = not (d[a, 0] == d[b, 0] and d[a, 1] == d[b, 1])
        nb[fa].append((fb, agree))
        nb[fb].append((fa, agree))
    flip = np.zeros(nF, bool)
    seen = np.zeros(nF, bool)
    comp = -np.ones(nF, np.int64)
    c = 0
    for s0 in range(nF):
        if seen[s0]:
            continue
        seen[s0] = True
        comp[s0] = c
        q = deque([s0])
        while q:
            f = q.popleft()
            for g, agree in nb[f]:
                if seen[g]:
                    continue
                seen[g] = True
                comp[g] = c
                flip[g] = flip[f] if agree else not flip[f]
                q.append(g)
        c += 1
    F[flip] = F[flip][:, ::-1]
    cen = P[F].mean(1)
    _d, j = cKDTree(head_P).query(cen)
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    out = ((cen - head_P[j]) * n).sum(1)               # area-weighted: positive faces away from the head
    for k in range(c):
        m = comp == k
        if out[m].sum() < 0:
            F[m] = F[m][:, ::-1]
    return int((F[:, 0] != F0[:, 0]).sum())


def normals_out(P: np.ndarray, N: np.ndarray, head_P: np.ndarray, F: np.ndarray | None = None) -> int:
    """Vertex normals made to agree with the faces' winding (when F is given: recomputed from it), else turned away
    from the head. In place; returns how many changed side."""
    if F is not None:
        Nn = vertex_normals(P, F)
        bad = (Nn * N).sum(1) < 0
        N[bad] *= -1                                   # the side the winding says; the smoothed direction kept
        return int(bad.sum())
    from scipy.spatial import cKDTree
    _d, j = cKDTree(head_P).query(P)
    bad = ((P - head_P[j]) * N).sum(1) < 0
    N[bad] *= -1
    return int(bad.sum())
