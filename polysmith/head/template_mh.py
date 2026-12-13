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

Differences from ICT: MakeHuman's head has no mouth socket and no eye sockets (the inside of the head is open behind
the lips and lids): both are made here, as dark shells that follow the shapes of what is nearest them. One mesh per
eye with the iris painted on stands for ICT's inner ball (no outer shell, no cornea); the teeth are one mesh, split
upper and lower by height; there are no identity shapes. The template says what its materials are (material_roles)
and which keep their own pictures (material_textures: MakeHuman's lashes and brows).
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
# the brows are left out of what is written: the portrait's own brows are already painted on the skin, and MakeHuman's
# brow card laid a flat second brow with a hard edge over them (the gate: dead eyes). The part is kept for the fit
MH_MESHES = {"Head": ["face", "head_neck", "mouth_socket", "eye_socket_L", "eye_socket_R", "lashes_L", "lashes_R"],
             "Eye_L": ["eyeball_L"],
             "Eye_R": ["eyeball_R"], "Teeth": ["teeth"], "Tongue": ["gums_tongue"]}
EYE_SEAT = "lid_ring"     # its eyeballs follow the lids' opening (its eye cups are made here, not fitted)
MH_EYE_COVER = ["face", "head_neck", "eye_socket_L", "eye_socket_R"]
PART_ORDER = ["face", "head_neck", "mouth_socket", "eye_socket_L", "eye_socket_R", "gums_tongue", "teeth", "eyeball_L",
              "eyeball_R", "lashes_L", "lashes_R", "brows"]
# what each material is, for the export (ICT's materials are named in export.materials itself)
MATERIAL_ROLES = {"M_Face": "skin", "M_Eye": "iris", "M_Teeth": "teeth", "M_Tongue": "gums_tongue",
                  "M_Lashes": "lashes", "M_Brows": "brows", "M_Socket": "mouth_inner"}
TEXTURES = {"M_Lashes": "eyelashes/eyelashes01/eyelashes01.png", "M_Brows": "eyebrows/eyebrow001/eyebrow001.png"}


def _ellipsoid(c, radii, nu: int = 28, nv: int = 18, open_front_deg: float = 0.0, back_only: bool = False,
               back_from_deg: float = 90.0):
    """A shell wound to face its own inside (it is seen from within): positions and triangles. open_front_deg leaves
    a hole of that half-angle round +Z (the mouth's opening); back_only keeps what lies back_from_deg or more from +Z (90:
    the half behind its middle; more: a smaller cap further back)."""
    th = np.linspace(0, np.pi, nv + 1)                    # from +Z (front) to -Z (back)
    ph = np.linspace(0, 2 * np.pi, nu, endpoint=False)
    T, Ph = np.meshgrid(th, ph, indexing="ij")
    X = np.stack([np.sin(T) * np.cos(Ph), np.sin(T) * np.sin(Ph), np.cos(T)], -1).reshape(-1, 3)
    P = c + X * radii
    F = []
    for i in range(nv):
        for j in range(nu):
            a, b = i * nu + j, i * nu + (j + 1) % nu
            c2, d = a + nu, b + nu
            mid_t = (th[i] + th[i + 1]) / 2
            if np.degrees(mid_t) < open_front_deg or (back_only and np.degrees(mid_t) < back_from_deg):
                continue
            F += [(a, b, d), (a, d, c2)]
    F = np.asarray(F, np.int64)
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    out = ((P[F].mean(1) - c) * n).sum(1) > 0               # facing out: turn it to face in
    F[out] = F[out][:, ::-1]
    used = np.unique(F)
    re = -np.ones(len(P), np.int64)
    re[used] = np.arange(len(used))
    return P[used], re[F]


def _inside_skin(X: np.ndarray, Pa: np.ndarray, parts: dict, gap: float = 0.02) -> np.ndarray:
    """A made shell kept inside the head: each vertex in front of the nearest skin (along the skin's normal there) is
    moved back to `gap` behind it (0.02 decimetres: 2 mm). The mouth's bag, sized from the teeth's bounds, came out
    through the skin under the nose and at the mouth's corners: its dark inside showed as a grey patch on the cheek."""
    from scipy.spatial import cKDTree
    skin = np.r_[parts["face"], parts["head_neck"]]
    S = Pa[skin]
    tree = cKDTree(S)
    # each skin vertex's outward direction: from the skin's middle, smoothed by its neighbours' (no faces needed)
    mid = S.mean(0)
    d0 = S - mid
    _, nb = tree.query(S, k=12)
    N = d0[nb].mean(1)
    # better: the local plane's normal, turned to point away from the middle
    Q = S[nb] - S[nb].mean(1, keepdims=True)
    _, _, vt = np.linalg.svd(Q, full_matrices=False)
    n = vt[:, 2, :]
    n *= np.sign((n * N).sum(1))[:, None]
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    _, j = tree.query(X, k=1)
    d = ((X - S[j]) * n[j]).sum(1)
    out = X.copy()
    over = d > -gap
    out[over] -= (d[over] + gap)[:, None] * n[j[over]]
    return out


def _follow(X: np.ndarray, src: np.ndarray, src_shapes: dict, k: int = 6) -> dict:
    """Shapes for new vertices X: each follows its k nearest source vertices (inverse squared distance)."""
    from scipy.spatial import cKDTree
    d, j = cKDTree(src).query(X, k=k)
    w = 1.0 / np.maximum(d, 1e-6) ** 2
    w /= w.sum(1, keepdims=True)
    return {name: np.einsum("ik,ikj->ij", w, D[j]) for name, D in src_shapes.items()}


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
    """MakeHuman's unit names to ARKit's: eyeBlinkLeft -> eyeBlink_L, but jawLeft and mouthLeft are ARKit's own names
    (a sideways move, not a side of the face) and stay as they are."""
    from .template import ARKIT
    if stem in ARKIT:
        return stem
    for long, short in (("Left", "_L"), ("Right", "_R")):
        if stem.endswith(long) and stem[: -len(long)] + short in ARKIT:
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
    # the sockets MakeHuman does not have: a dark bag round the teeth and tongue, open toward the lips, and a dark cup
    # behind each eye (without them an open mouth or a turned eye shows the inside of the head). Each follows the shapes
    # of what is nearest it: the bag's lower half the lower teeth and tongue, its upper half the upper teeth, the cups
    # the eyeballs and lids
    Pa = np.concatenate(P)
    Sa = {k: np.concatenate(v) for k, v in shapes.items()}
    tt = np.r_[parts["teeth"], parts["gums_tongue"]]
    lo, hi = Pa[tt].min(0), Pa[tt].max(0)
    c = (lo + hi) / 2
    rad = (hi - lo) / 2 * np.array([1.18, 1.35, 1.0])
    c = c + [0, 0, -0.08 * rad[2]]
    rad[2] *= 1.12
    Xb, Fb = _ellipsoid(c, rad, open_front_deg=38.0)
    Xb = _inside_skin(Xb, Pa, parts)
    src = np.r_[parts["face"], tt]
    sb = _follow(Xb, Pa[src], {k: v[src] for k, v in Sa.items()})
    new_parts = [("mouth_socket", Xb, Fb, sb)]
    for sd in ("L", "R"):
        eb = Pa[parts["eyeball_" + sd]]
        ce = eb.mean(0)
        re_ = float(np.median(np.linalg.norm(eb - ce, axis=1)))
        # the cup only catches a look through the pupil: well behind the ball's middle and hardly wider than the ball.
        # A half-shell at 1.15 times its radius put a ring wider than the eye at the ball's middle, which on this head
        # is in front of the lid skin: a pale disc round each eye and a rim under each lower lid (the gate: dead eyes)
        Xe, Fe = _ellipsoid(ce, np.full(3, re_ * 1.06), nu=20, nv=14, back_only=True, back_from_deg=112.0)
        Xe = _inside_skin(Xe, Pa, parts)
        src = np.r_[parts["eyeball_" + sd], parts["face"]]
        se = _follow(Xe, Pa[src], {k: v[src] for k, v in Sa.items()}, k=8)
        new_parts.append(("eye_socket_" + sd, Xe, Fe, se))
    tile = len(materials)
    materials.append("M_Socket")
    for name, X, Fx, sx in new_parts:
        P.append(X)
        F.append(Fx + off)
        UV.append(np.c_[np.full(len(X), tile + 0.5), np.full(len(X), 0.5)])
        FT.append(np.arange(len(X))[Fx] + off_uv)
        FM.append(np.full(len(Fx), tile, np.int64))
        for k in shapes:
            shapes[k].append(sx[k])
        parts[name] = np.arange(off, off + len(X))
        off += len(X)
        off_uv += len(X)
    # roles the stages look for: one mesh per eye stands for ICT's inner ball; there is no outer shell
    for sd in ("L", "R"):
        parts["iris_" + sd] = parts["eyeball_" + sd]
        parts["sclera_" + sd] = np.zeros(0, np.int64)
    P = np.concatenate(P) * DM
    out = {"name": "makehuman", "P": P, "F": np.concatenate(F), "FT": np.concatenate(FT), "UV": np.concatenate(UV),
           "face_mat": np.concatenate(FM), "materials": materials, "parts": parts,
           "shapes": {k: np.concatenate(v) * DM for k, v in shapes.items()},
           "meshes": MH_MESHES, "left_out": ["brows"], "eye_cover": MH_EYE_COVER, "part_order": PART_ORDER,
           "material_roles": MATERIAL_ROLES, "eye_seat": EYE_SEAT, "eye_socket_material": "inner",
           "material_textures": {k: str(files / "makehuman_system_assets" / v) for k, v in TEXTURES.items()},
           "units_note": "decimetres in MakeHuman", "licence_key": "makehuman_assets",
           "joints": {"neck": (neck * DM).tolist(), "head": (head * DM).tolist()}, "y_cut_m": float(y_cut * DM)}
    skin = np.zeros(len(P), bool)
    skin[np.r_[parts["face"], parts["head_neck"]]] = True
    out["skin"] = skin
    out["made_here"] = {"mouth_socket": "a dark bag round the teeth and tongue, open toward the lips (MakeHuman has none)",
                        "eye_sockets": "a dark cup behind each eye (MakeHuman has none)"}
    out["missing"] = {"eye_shells": "one mesh per eye, iris painted on: the export paints it as ICT's inner ball, with "
                                    "no cornea", "identity_shapes": "none"}
    return out
