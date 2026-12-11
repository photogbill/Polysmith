"""MakeHuman's head as Polysmith's second template (section 5.1 of the plan: both templates run through H2 to H10 and the
gate decides). Assets CC0 (ledger: makehuman_assets, mh_base_mesh, mh_faceunits01).

What is read, from templates/makehuman/files/:
  mpfb2/3dobjs/base.obj      the base mesh (hm08), from the MPFB2 add-on's own data (the system-asset pack has none);
                             decimetres, Y up, facing +Z; groups: body, helper-* (placeholders the proxies replace),
                             joint-* (small cubes marking the skeleton's joints)
  makehuman_system_assets/   the proxies, each an .obj with an .mhclo that ties every proxy vertex to the base mesh:
                             one base vertex, or three with weights and an offset scaled by the base mesh's own size
                             between two named vertices per axis (x_scale, y_scale, z_scale)
  faceunits01/targets/       52 ARKit face units, each a .target: sparse vertex offsets on the base mesh

What is made: the head region of the base mesh (everything above a cut below the neck joint), the eyes, teeth, tongue,
lashes and brows fitted to it by their .mhclo, every face unit carried onto the proxies through the same .mhclo (a
proxy vertex is a fixed blend of base vertices, so its shape is the blend of theirs), all in one template dict in the
form template.load gives for ICT: P, F, FT, UV (each part's own unit tile, u + tile), face_mat, materials, parts (by
the roles the head stages use), shapes (ARKit names), skin, meshes, eye_cover, part_order.

Differences from ICT that the head stages will meet (not yet handled by them; section 12, Phase 2's Done note):
MakeHuman's head has no mouth socket and no eye sockets (the inside of the head is open behind the lips and lids), one
mesh per eye with the iris painted on (no inner ball and outer shell), the teeth as one mesh, and no identity shapes.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

DM = 0.1                                  # MakeHuman's units are decimetres
FILES = "files"
BASE_OBJ = "mpfb2/3dobjs/base.obj"
PROXIES = {                               # role: (folder under makehuman_system_assets, file stem, material name)
    "eyes": ("eyes/high-poly", "high-poly", "M_Eye"),
    "teeth": ("teeth/teeth_base", "teeth_base", "M_Teeth"),
    "tongue": ("tongue/tongue01", "tongue01", "M_Tongue"),
    "lashes": ("eyelashes/eyelashes01", "eyelashes01", "M_Lashes"),
    "brows": ("eyebrows/eyebrow001", "eyebrow001", "M_Brows"),
}
MH_MESHES = {"Head": ["face", "head_neck", "lashes_L", "lashes_R", "brows"], "Eye_L": ["eyeball_L"],
             "Eye_R": ["eyeball_R"], "Teeth": ["teeth"], "Tongue": ["gums_tongue"]}
MH_EYE_COVER = ["face", "head_neck"]
PART_ORDER = ["face", "head_neck", "eyeball_L", "eyeball_R", "teeth", "gums_tongue", "lashes_L", "lashes_R", "brows"]


def read_obj(path: Path):
    """Positions, UVs, and triangles (vertex and UV corners) with each triangle's group name."""
    v, vt, tri, tuv, grp = [], [], [], [], []
    g = ""
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("v "):
                v.append(line.split()[1:4])
            elif line.startswith("vt "):
                vt.append(line.split()[1:3])
            elif line.startswith("g ") or line.startswith("o "):
                g = line.split(None, 1)[1].strip()
            elif line.startswith("f "):
                c = [x.split("/") for x in line.split()[1:]]
                vi = [int(x[0]) - 1 for x in c]
                ti = [int(x[1]) - 1 if len(x) > 1 and x[1] else -1 for x in c]
                for k in range(1, len(vi) - 1):
                    tri.append((vi[0], vi[k], vi[k + 1]))
                    tuv.append((ti[0], ti[k], ti[k + 1]))
                    grp.append(g)
    return (np.asarray(v, float), np.asarray(vt, float) if vt else np.zeros((1, 2)), np.asarray(tri, np.int64),
            np.asarray(tuv, np.int64), np.asarray(grp))


def read_mhclo(path: Path) -> dict:
    """The .mhclo binding: per proxy vertex three base vertices, weights and an offset; the three axis scales."""
    refs, wts, offs = [], [], []
    scale = {}
    in_verts = False
    for line in open(path, "r", encoding="utf-8", errors="replace"):
        s = line.split()
        if not s or s[0].startswith("#"):
            continue
        if s[0] in ("x_scale", "y_scale", "z_scale"):
            scale[s[0][0]] = (int(s[1]), int(s[2]), float(s[3]))
        elif s[0] == "verts":
            in_verts = True
        elif in_verts:
            if not s[0].lstrip("-").isdigit():
                in_verts = False
                continue
            if len(s) == 1:
                refs.append((int(s[0]),) * 3)
                wts.append((1.0, 0.0, 0.0))
                offs.append((0.0, 0.0, 0.0))
            elif len(s) >= 9:
                refs.append(tuple(int(x) for x in s[:3]))
                wts.append(tuple(float(x) for x in s[3:6]))
                offs.append(tuple(float(x) for x in s[6:9]))
    return {"refs": np.asarray(refs, np.int64), "w": np.asarray(wts, float), "off": np.asarray(offs, float),
            "scale": scale}


def fit_proxy(B: np.ndarray, clo: dict) -> np.ndarray:
    """A proxy's vertices on base positions B (MakeHuman's own rule: weighted base vertices plus the offset, each axis
    scaled by the base mesh's size between that axis's two reference vertices over the size it was made on)."""
    sc = np.ones(3)
    for k, ax in (("x", 0), ("y", 1), ("z", 2)):
        if k in clo["scale"]:
            a, b, den = clo["scale"][k]
            sc[ax] = abs(B[a, ax] - B[b, ax]) / max(den, 1e-9)
    return np.einsum("ij,ijk->ik", clo["w"], B[clo["refs"]]) + clo["off"] * sc


def read_target(path: Path, n: int) -> np.ndarray:
    d = np.zeros((n, 3))
    for line in open(path, "r", encoding="utf-8", errors="replace"):
        s = line.split()
        if len(s) == 4 and s[0].isdigit():
            d[int(s[0])] = [float(x) for x in s[1:]]
    return d


def _arkit(stem: str) -> str:
    for long, short in (("Left", "_L"), ("Right", "_R")):
        if stem.endswith(long):
            return stem[: -len(long)] + short
    return stem


def build(folder: Path) -> dict:
    """The MakeHuman head template from the fetched files (see the module's text)."""
    files = folder / FILES
    bp = files / BASE_OBJ
    if not bp.is_file():
        raise FileNotFoundError(f"MakeHuman's base mesh is not fetched: run fetch.bat (looked for {bp})")
    B, BUV, BF, BFT, BG = read_obj(bp)
    nB = len(B)
    joint = lambda nm: B[np.unique(BF[BG == nm])].mean(0)
    neck, head = joint("joint-neck"), joint("joint-head")
    y_cut = neck[1] - 0.35 * (head[1] - neck[1])         # a neck that reaches below the collar, not the shoulders
    body = BG == "body"
    keep = body & (B[BF][:, :, 1] >= y_cut).all(1)
    # every face unit on the whole base mesh (the proxies follow the base)
    tdir = files / "faceunits01" / "targets" / "faceunits"
    targets = {_arkit(p.stem): read_target(p, nB) for p in sorted(tdir.glob("*.target"))}
    # the head's skin: renumbered, its UV in tile 0
    hv = np.unique(BF[keep])
    remap = -np.ones(nB, np.int64)
    remap[hv] = np.arange(len(hv))
    P = [B[hv]]
    F = [remap[BF[keep]]]
    uvu = np.unique(BFT[keep])
    uremap = -np.ones(len(BUV), np.int64)
    uremap[uvu] = np.arange(len(uvu))
    UV = [BUV[uvu]]
    FT = [uremap[BFT[keep]]]
    FM = [np.zeros(keep.sum(), np.int64)]
    materials = ["M_Face"]
    shapes = {k: [d[hv]] for k, d in targets.items()}
    # the skin split into the face and the rest (the back of the head and the neck), by the head joint's depth and the
    # neck's height: the stages hold the face for likeness and treat the rest as skull and neck
    Pk = B[hv]
    face_v = (Pk[:, 2] > head[2] - 0.1 * abs(head[1] - neck[1])) & (Pk[:, 1] > neck[1] + 0.25 * (head[1] - neck[1]))
    parts = {"face": np.nonzero(face_v)[0], "head_neck": np.nonzero(~face_v)[0]}
    off = len(hv)
    off_uv = len(uvu)
    for role, (sub, stem, mat) in PROXIES.items():
        d = files / "makehuman_system_assets" / sub
        Pp, UVp, Fp, FTp, _ = read_obj(d / f"{stem}.obj")
        clo = read_mhclo(d / f"{stem}.mhclo")
        if len(clo["refs"]) != len(Pp):
            raise ValueError(f"{stem}.mhclo binds {len(clo['refs'])} vertices, its .obj has {len(Pp)}")
        X = fit_proxy(B, clo)
        tile = len(materials)
        materials.append(mat)
        P.append(X)
        F.append(Fp + off)
        UV.append(UVp + [tile, 0])
        FT.append(np.where(FTp >= 0, FTp + off_uv, -1))
        FM.append(np.full(len(Fp), tile, np.int64))
        for k, dB in targets.items():
            # the offsets keep their rest scale: the base mesh's own size between the scale vertices changes in a shape
            # (the jaw's opening stretches the teeth's height reference), and rescaling would throw the teeth past the chin
            shapes[k].append(np.einsum("ij,ijk->ik", clo["w"], dB[clo["refs"]]))
        ids = np.arange(off, off + len(X))
        if role == "eyes":
            parts["eyeball_L"] = ids[X[:, 0] > 0]          # MakeHuman's left is +X (the model's own left)
            parts["eyeball_R"] = ids[X[:, 0] <= 0]
        elif role == "teeth":
            parts["teeth"] = ids
            mid = np.median(X[:, 1])
            parts["teeth_upper"], parts["teeth_lower"] = ids[X[:, 1] >= mid], ids[X[:, 1] < mid]
        elif role == "tongue":
            parts["gums_tongue"] = ids
        elif role == "lashes":
            parts["lashes_L"], parts["lashes_R"] = ids[X[:, 0] > 0], ids[X[:, 0] <= 0]
        else:
            parts[role] = ids
        off += len(X)
        off_uv += len(UVp)
    P = np.concatenate(P) * DM
    out = {"name": "makehuman", "P": P, "F": np.concatenate(F), "FT": np.concatenate(FT), "UV": np.concatenate(UV),
           "face_mat": np.concatenate(FM), "materials": materials, "parts": parts,
           "shapes": {k: np.concatenate(v) * DM for k, v in shapes.items()},
           "meshes": MH_MESHES, "left_out": [], "eye_cover": MH_EYE_COVER, "part_order": PART_ORDER,
           "units_note": "decimetres in MakeHuman", "licence_key": "makehuman_assets",
           "joints": {"neck": (neck * DM).tolist(), "head": (head * DM).tolist()}, "y_cut_m": float(y_cut * DM)}
    skin = np.zeros(len(P), bool)
    skin[np.r_[parts["face"], parts["head_neck"]]] = True
    out["skin"] = skin
    out["missing"] = {"mouth_socket": "none: the inside of the head is open behind the lips",
                      "eye_sockets": "none: open behind the lids", "eye_shells": "one mesh per eye, iris painted on",
                      "identity_shapes": "none"}
    return out
