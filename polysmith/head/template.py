"""The template heads: the mesh that ships, with its edge loops, sockets, eyeballs, teeth, tongue and expression shapes.

ICT-FaceKit light (MIT, templates/ict_facekit) is read here. Its parts are fixed vertex ranges (the kit's own README):
the face, the back of the head and the neck, the mouth socket, two eye sockets, gums and tongue, 32 teeth, two eyeballs
(sclera and iris), lacrimal fluid, eye blend, eye occlusion and lashes; 53 expression shapes (51 ARKit names and two
pupil shapes) and 100 identity shapes from scans, each a whole mesh in the same topology.

Reading 154 OBJ files is slow, so they are read once into local/cache/templates/<name>.npz (made again when the fetched
files change). Units: the kit is in centimetres; everything here is in metres, Y up, the face toward +Z.

    load(name)            -> dict: P, F (triangles), FT (their UV corners), UV, face_mat, materials, parts, shapes,
                             skin (the vertices that are fitted), source
    identity(name)        -> (100, n, 3) identity shapes (read on demand; they are large)
    render_mesh(t, faces) -> one glTF-style vertex per (position, UV) pair for a set of faces
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from .. import paths, store

CM = 0.01

ICT_PARTS = {                      # name: (first vertex, last vertex) inclusive, from the kit's README
    "face": (0, 9408), "head_neck": (9409, 11247), "mouth_socket": (11248, 13293),
    "eye_socket_L": (13294, 13677), "eye_socket_R": (13678, 14061), "gums_tongue": (14062, 17038),
    "teeth": (17039, 21450), "eyeball_L": (21451, 23020), "eyeball_R": (23021, 24590),
    "lacrimal_L": (24591, 24794), "lacrimal_R": (24795, 24998), "eye_blend_L": (24999, 25022),
    "eye_blend_R": (25023, 25046), "eye_occlusion_L": (25047, 25198), "eye_occlusion_R": (25199, 25350),
    "lashes_L": (25351, 26034), "lashes_R": (26035, 26718),
}
ICT_SUB = {"narrow_face": (0, 6705), "iris_L": (22221, 23020), "iris_R": (23791, 24590),
           "sclera_L": (21451, 22220), "sclera_R": (23021, 23790),
           "teeth_upper": (17039, 19246), "teeth_lower": (19247, 21450)}
# Which parts make which delivered mesh (section 9.2: Head, Eye_L, Eye_R, Teeth, Tongue). The lacrimal fluid, the eye
# blend and the eye occlusion are see-through overlays that need shaders the engine side does not have yet: they are
# kept in the template and the fit, and left out of the export (said in its answer).
ICT_MESHES = {"Head": ["face", "head_neck", "mouth_socket", "eye_socket_L", "eye_socket_R", "lashes_L", "lashes_R"],
              "Eye_L": ["eyeball_L"], "Eye_R": ["eyeball_R"], "Teeth": ["teeth"], "Tongue": ["gums_tongue"]}
ICT_LEFT_OUT = ["lacrimal_L", "lacrimal_R", "eye_blend_L", "eye_blend_R", "eye_occlusion_L", "eye_occlusion_R"]
ICT_EYE_COVER = ["face", "head_neck", "eye_socket_L", "eye_socket_R"]   # what is opaque in front of an eyeball
SKIN = ["face", "head_neck"]       # the vertices the fit moves toward the target; every other part is carried

ARKIT = ["browDown_L", "browDown_R", "browInnerUp", "browOuterUp_L", "browOuterUp_R", "cheekPuff", "cheekSquint_L",
         "cheekSquint_R", "eyeBlink_L", "eyeBlink_R", "eyeLookDown_L", "eyeLookDown_R", "eyeLookIn_L", "eyeLookIn_R",
         "eyeLookOut_L", "eyeLookOut_R", "eyeLookUp_L", "eyeLookUp_R", "eyeSquint_L", "eyeSquint_R", "eyeWide_L",
         "eyeWide_R", "jawForward", "jawLeft", "jawOpen", "jawRight", "mouthClose", "mouthDimple_L", "mouthDimple_R",
         "mouthFrown_L", "mouthFrown_R", "mouthFunnel", "mouthLeft", "mouthLowerDown_L", "mouthLowerDown_R",
         "mouthPress_L", "mouthPress_R", "mouthPucker", "mouthRight", "mouthRollLower", "mouthRollUpper",
         "mouthShrugLower", "mouthShrugUpper", "mouthSmile_L", "mouthSmile_R", "mouthStretch_L", "mouthStretch_R",
         "mouthUpperUp_L", "mouthUpperUp_R", "noseSneer_L", "noseSneer_R", "tongueOut"]


class TemplateError(store.StoreError):
    pass


def folder(name: str) -> Path:
    return paths.root() / "templates" / {"ict": "ict_facekit"}.get(name, name)


def names() -> list[str]:
    """The templates the head stages run on. MakeHuman's head loads (template_mh) but the stages still name ICT's parts
    (its mouth and eye sockets, its two eye shells): it joins this list when they take a template's own parts."""
    return ["ict"]


LOADABLE = ["ict", "makehuman"]


def _read_obj(path: Path, want_faces: bool):
    """(positions, uvs, faces as lists of (v, vt)) from an OBJ; quads are kept as quads."""
    v, vt, f, fm, mat, mats = [], [], [], [], -1, []
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("v "):
                v.append(line.split()[1:4])
            elif not want_faces:
                continue
            elif line.startswith("vt "):
                vt.append(line.split()[1:3])
            elif line.startswith("usemtl"):
                nm = line.split(None, 1)[1].strip()
                if nm not in mats:
                    mats.append(nm)
                mat = mats.index(nm)
            elif line.startswith("f "):
                f.append([tuple(int(x) - 1 if x else -1 for x in (c.split("/") + ["", ""])[:2])
                          for c in line.split()[1:]])
                fm.append(mat)
    P = np.asarray(v, dtype=np.float64)
    return P, (np.asarray(vt, dtype=np.float64) if vt else None), f, np.asarray(fm, dtype=np.int64), mats


def _signature(base: Path) -> str:
    fx = base / "files" / "FETCHED.json"
    h = hashlib.sha256()
    h.update(fx.read_bytes() if fx.is_file() else b"none")
    h.update(b"ict-cache-2")
    return h.hexdigest()[:16]


def _cache_path(name: str) -> Path:
    return paths.ensure(paths.cache() / "templates") / f"{name}.npz"


def _build_ict(base: Path) -> dict:
    d = base / "files" / "FaceXModel"
    if not (d / "generic_neutral_mesh.obj").is_file():
        raise TemplateError(f"the ICT-FaceKit files are not fetched: run fetch.bat (looked in {d})")
    P, UV, faces, fm, mats = _read_obj(d / "generic_neutral_mesh.obj", True)
    tri, tuv, tm = [], [], []
    for poly, m in zip(faces, fm):
        for k in range(1, len(poly) - 1):
            tri.append((poly[0][0], poly[k][0], poly[k + 1][0]))
            tuv.append((poly[0][1], poly[k][1], poly[k + 1][1]))
            tm.append(m)
    F, FT, FM = np.asarray(tri, np.int64), np.asarray(tuv, np.int64), np.asarray(tm, np.int64)
    meta = json.loads((d / "vertex_indices.json").read_text(encoding="utf-8")) if (d / "vertex_indices.json").is_file() else {}
    out = {"P": P * CM, "F": F, "FT": FT, "UV": UV, "face_mat": FM, "materials": np.asarray(mats)}
    names_ = []
    for p in sorted(d.glob("*.obj")):
        if p.stem in ("generic_neutral_mesh",) or p.stem.startswith("identity"):
            continue
        S, _, _, _, _ = _read_obj(p, False)
        if S.shape != P.shape:
            continue
        out["shape__" + p.stem] = ((S - P) * CM).astype(np.float32)
        names_.append(p.stem)
    ids = sorted(d.glob("identity*.obj"))
    if ids:
        I = np.zeros((len(ids), len(P), 3), np.float32)
        for k, p in enumerate(ids):
            S, _, _, _, _ = _read_obj(p, False)
            I[k] = (S - P) * CM
        out["identity"] = I
    out["meta"] = np.asarray(json.dumps({"shapes": names_, "kit_meta_keys": list(meta)}))
    return out


def load(name: str = "ict", with_identity: bool = False) -> dict:
    if name not in LOADABLE:
        raise TemplateError(f"no template {name!r}; the templates are {', '.join(names())}")
    if name == "makehuman":
        from . import template_mh
        try:
            return {**template_mh.build(folder(name)), "source": str(folder(name))}
        except FileNotFoundError as e:
            raise TemplateError(str(e)) from None
    base = folder(name)
    cp = _cache_path(name)
    sig = _signature(base)
    data = None
    if cp.is_file():
        z = np.load(cp, allow_pickle=False)
        if str(z["signature"]) == sig:
            data = z
    if data is None:
        built = _build_ict(base)
        built["signature"] = np.asarray(sig)
        tmp = cp.with_suffix(".part.npz")
        np.savez_compressed(tmp, **built)
        tmp.replace(cp)
        data = np.load(cp, allow_pickle=False)
    P = data["P"].astype(np.float64)
    meta = json.loads(str(data["meta"]))
    parts = {k: np.arange(a, b + 1) for k, (a, b) in ICT_PARTS.items()}
    parts.update({k: np.arange(a, b + 1) for k, (a, b) in ICT_SUB.items()})
    skin = np.zeros(len(P), bool)
    for k in SKIN:
        skin[parts[k]] = True
    t = {"name": name, "P": P, "F": data["F"], "FT": data["FT"], "UV": data["UV"], "face_mat": data["face_mat"],
         "materials": [str(x) for x in data["materials"]], "parts": parts, "skin": skin,
         "shapes": {k[7:]: data[k].astype(np.float64) for k in data.files if k.startswith("shape__")},
         "meshes": ICT_MESHES, "left_out": ICT_LEFT_OUT, "eye_cover": ICT_EYE_COVER, "source": str(base),
         "units_note": "centimetres in the kit",
         "licence_key": "ict_facekit"}
    if with_identity and "identity" in data.files:
        t["identity"] = data["identity"].astype(np.float64)
    return t


def part_of_vertex(t: dict) -> np.ndarray:
    """Each vertex's part name index (into the template's part_order; ICT's is list(ICT_PARTS))."""
    out = np.full(len(t["P"]), -1, np.int64)
    for k, nm in enumerate(t.get("part_order") or list(ICT_PARTS)):
        out[t["parts"][nm]] = k
    return out


def faces_of(t: dict, part_names: list[str]) -> np.ndarray:
    """The triangles whose three corners are all in the named parts."""
    keep = np.zeros(len(t["P"]), bool)
    for nm in part_names:
        keep[t["parts"][nm]] = True
    return np.nonzero(keep[t["F"]].all(1))[0]


def render_mesh(t: dict, faces: np.ndarray, P: np.ndarray | None = None, uv_mode: str = "tile"):
    """One vertex per (position, UV) pair used by these faces, as glTF wants.
    uv_mode "tile": each material's own unit tile, v flipped for glTF; "atlas": the skin sheet (bake.atlas_uv).
    Returns (positions (k,3), uvs (k,2), triangles (m,3) into them, source vertex per new vertex (k,))."""
    P = t["P"] if P is None else P
    F, FT = t["F"][faces], t["FT"][faces]
    pairs = np.stack([F.ravel(), np.where(FT.ravel() >= 0, FT.ravel(), 0)], 1)
    uniq, inv = np.unique(pairs, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    src = uniq[:, 0]
    raw = t["UV"][uniq[:, 1]].copy()
    if uv_mode == "atlas":
        from .bake import atlas_uv
        uv = atlas_uv(raw)
    else:
        uv = raw.copy()
        uv[:, 0] = uv[:, 0] - np.floor(uv[:, 0])
        uv[:, 1] = 1.0 - uv[:, 1]
    return P[src], uv, inv.reshape(-1, 3), src


def vertex_normals(P: np.ndarray, F: np.ndarray) -> np.ndarray:
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    N = np.zeros_like(P)
    for k in range(3):
        np.add.at(N, F[:, k], n)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


def arkit_name(kit_name: str) -> str | None:
    """The kit's shape names are ARKit's, except that ARKit has one browInnerUp and one cheekPuff (the kit has a left and
    a right of each: summed into one) and the kit's PupilDilate shapes are not ARKit's (kept under their own names)."""
    if kit_name in ARKIT:
        return kit_name
    return None
