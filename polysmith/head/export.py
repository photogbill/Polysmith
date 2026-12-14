"""The head as a .glb (section 9.2 of the plan): meshes Head, Eye_L, Eye_R, Teeth, Tongue, each its own node; shapes as
morph targets named in each mesh's extras.targetNames (the 52 ARKit names and viseme_*; the game engine reads the names
from there); the eyes' nodes sit at the eyeballs' centres so an eye turns about its own middle.

A head stage keeps its whole state in head.npz beside its model.glb (positions on the template's own topology, the
shapes, the eye centres); the .glb is written from that state, never read back.

    state = {"P": (n,3), "shapes": {name: (n,3) delta}, "eye_centres": {"L": xyz, "R": xyz},
             "textures": {"base": PIL, "normal": PIL, "rough": PIL}, "iris": rgb, "skin_tone": rgb}
    write(t, state, path) -> summary
    save_state(dir, state) / load_state(dir)
"""
from __future__ import annotations

import io
import json
from pathlib import Path

import numpy as np

from ..geom.meshio import Glb
from . import template as tm

MESH_ORDER = ["Head", "Eye_L", "Eye_R", "Teeth", "Tongue"]
# Parts the template keeps out of its meshes for checking (a see-through overlay must not count as covering an eyeball)
# but that the .glb carries: the lids' soft shadow on the eye, in the Head mesh so it moves with the blink.
EXPORT_EXTRA = {"Head": ["eye_occlusion_L", "eye_occlusion_R"]}
# build F, K18: the wet edge of the eye, the template's own lacrimal line and eye blend, with materials of their own
WET_EDGE = ["lacrimal_L", "lacrimal_R", "eye_blend_L", "eye_blend_R"]


def _png(g: Glb, img) -> int:
    buf = io.BytesIO()
    img.save(buf, "PNG")                                    # no optimize: it costs minutes on a 2048 map
    v = g.add_view(buf.getvalue())
    g.j.setdefault("images", []).append({"bufferView": v, "mimeType": "image/png"})
    smp = {"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}
    samplers = g.j.setdefault("samplers", [])
    if smp not in samplers:
        samplers.append(smp)
    g.j.setdefault("textures", []).append({"source": len(g.j["images"]) - 1, "sampler": samplers.index(smp)})
    return len(g.j["textures"]) - 1


def _mat(g: Glb, m: dict) -> int:
    g.j.setdefault("materials", []).append(m)
    return len(g.j["materials"]) - 1


def materials(g: Glb, t: dict, state: dict) -> dict:
    """Material index per template material name (and _cornea, _lid, _inner, _occlusion for the parts given their own)."""
    tex = state.get("textures") or {}
    skin = {"name": "Skin", "pbrMetallicRoughness": {"metallicFactor": 0.0, "roughnessFactor": 0.55,
                                                     "baseColorFactor": [*(np.asarray(state.get("skin_tone") or (205, 160, 135)) / 255.0).tolist(), 1.0]},
            "extras": {"polysmith": "skin: subsurface scattering in skin mode on the engine side (section 9.2)"}}
    if tex.get("base") is not None:
        skin["pbrMetallicRoughness"]["baseColorTexture"] = {"index": _png(g, tex["base"])}
        skin["pbrMetallicRoughness"]["baseColorFactor"] = [1, 1, 1, 1]
    if tex.get("normal") is not None:
        skin["normalTexture"] = {"index": _png(g, tex["normal"])}
    if tex.get("rough") is not None:
        skin["pbrMetallicRoughness"]["metallicRoughnessTexture"] = {"index": _png(g, tex["rough"])}
        skin["pbrMetallicRoughness"]["roughnessFactor"] = 1.0
    out = {}
    m_skin = _mat(g, skin)
    for nm in ("M_Face", "M_BackHead"):
        out[nm] = m_skin
    lashes = {"name": "Lashes", "alphaMode": "MASK", "alphaCutoff": 0.3, "doubleSided": True,
              "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0, "roughnessFactor": 1.0},
              "extras": {"polysmith": "lash strands and their cut-out made by rule (export.lash_map); fully rough: "
                                      "hundreds of thin cards at a grazing angle shine grey"}}
    if "M_Lashes" not in (t.get("material_textures") or {}):      # a template with its own lash picture skips this
        lashes["pbrMetallicRoughness"]["baseColorTexture"] = {"index": _png(g, lash_map(t))}
    else:                                       # its own picture's soft edges cut higher: strands, not a filled card
        lashes["alphaCutoff"] = 0.55
    out["M_EyeLashes"] = _mat(g, lashes)
    # the outer shell: the wet sclera (opaque white), its front cap the clear cornea over the iris
    # build Q, Q1.1: the shell is the white that is seen (the inner ball shows only through the cornea), and it was
    # still the paper white build R took off the inner ball: a lit eye's white read L* 79 and filled a third of the
    # opening. It takes the inner ball's own white (SCLERA_WHITE), so the cornea's edge is no step either
    sclera = _mat(g, {"name": "Sclera", "pbrMetallicRoughness": {"baseColorFactor": [*_linear(SCLERA_WHITE), 1],
                                                                  "metallicFactor": 0, "roughnessFactor": 0.2}})
    # the inner sphere: sclera, iris and pupil painted on it by rule (matte: the gloss is the cornea's)
    eye_pbr = {"baseColorFactor": [0.93, 0.91, 0.88, 1], "metallicFactor": 0, "roughnessFactor": 0.45}
    got = iris_map(t, np.asarray(state["P"], float), np.asarray(state.get("iris") or (90, 70, 55), float), with_orm=True,
                   iris_share=state.get("iris_share"))
    iris_extra = {}
    if got is not None:
        itex, iorm = got
        eye_pbr["baseColorTexture"] = {"index": _png(g, itex)}
        eye_pbr["baseColorFactor"] = [1, 1, 1, 1]
        k = _png(g, iorm)
        eye_pbr["metallicRoughnessTexture"] = {"index": k}
        eye_pbr["roughnessFactor"] = 1.0
        iris_extra["occlusionTexture"] = {"index": k}
    iris_m = _mat(g, {"name": "Iris", "pbrMetallicRoughness": eye_pbr, "doubleSided": True, **iris_extra,
                      "extras": {"polysmith": "eyes: sclera, iris and pupil by rule (export.iris_map); a refracting "
                                              "cornea on the engine side later (section 9.2)"}})
    out.update({"M_ScleraLeft": sclera, "M_ScleraRight": sclera, "M_IrisLeft": iris_m, "M_IrisRight": iris_m})
    out["_cornea"] = _mat(g, {"name": "Cornea", "alphaMode": "BLEND", "pbrMetallicRoughness": {
        "baseColorFactor": [1, 1, 1, 0.04], "metallicFactor": 0, "roughnessFactor": 0.03},
        "extras": {"polysmith": "the clear front of the eye over the iris only: a refracting cornea on the engine side "
                                "(section 9.2)"}})
    otex = occlusion_map(t, np.asarray(state["P"], float))
    if otex is not None:
        out["_occlusion"] = _mat(g, {"name": "EyeOcclusion", "alphaMode": "BLEND", "pbrMetallicRoughness": {
            "baseColorFactor": [1, 1, 1, 1], "baseColorTexture": {"index": _png(g, otex)}, "metallicFactor": 0,
            "roughnessFactor": 1.0}, "extras": {"polysmith": "the lids' soft shadow on the eye, by rule (export.occlusion_map)"}})
    tone = np.asarray(state.get("skin_tone") or (205, 160, 135)) / 255.0
    # build F, K18: the lacrimal line wet and pink, the eye blend a soft skin-toned film over the eye's edge
    out["_lacrimal"] = _mat(g, {"name": "Lacrimal", "alphaMode": "BLEND", "pbrMetallicRoughness": {
        "baseColorFactor": [*(np.clip(tone * [1.05, 0.78, 0.78], 0, 1)).tolist(), 0.55], "metallicFactor": 0,
        "roughnessFactor": 0.05}, "extras": {"polysmith": "the wet line where the lids meet the eye (build F, K18)"}})
    out["_blend"] = _mat(g, {"name": "EyeBlend", "alphaMode": "BLEND", "pbrMetallicRoughness": {
        "baseColorFactor": [*(tone * [0.95, 0.85, 0.85]).tolist(), 0.3], "metallicFactor": 0, "roughnessFactor": 0.4},
        "extras": {"polysmith": "the soft film that blends the eye into the lids (build F, K18)"}})
    out["_lid"] = _mat(g, {"name": "LidInner", "pbrMetallicRoughness": {"baseColorFactor": [*(tone * [0.85, 0.72, 0.72]).tolist(), 1],
                                                                        "metallicFactor": 0, "roughnessFactor": 0.35}})

    def cavity(name, parts, colour, rough):
        pbr = {"baseColorFactor": [*colour, 1], "metallicFactor": 0, "roughnessFactor": rough}
        got = cavity_map(t, parts, colour, rough=rough)
        mat = {"name": name, "pbrMetallicRoughness": pbr,
               "extras": {"polysmith": "darkened by depth into the mouth, by rule (export.cavity_map); its occlusion and "
                                       "roughness too, so the inside neither takes the ambient light nor shines"}}
        if got is not None:
            im, orm = got
            pbr["baseColorTexture"] = {"index": _png(g, im)}
            pbr["baseColorFactor"] = [1, 1, 1, 1]
            k = _png(g, orm)
            pbr["metallicRoughnessTexture"] = {"index": k}
            pbr["roughnessFactor"] = 1.0
            mat["occlusionTexture"] = {"index": k}
        return _mat(g, mat)
    out["M_Teeth"] = cavity("Teeth", ["teeth"], (0.80, 0.77, 0.70), 0.35)
    out["M_GumsTongue"] = cavity("GumsTongue", ["gums_tongue"], (0.58, 0.27, 0.27), 0.45)
    out["_inner"] = cavity("MouthInner", ["mouth_socket"], (0.36, 0.13, 0.13), 0.55)
    # the mouth's inside unlit (its lining, the gums and tongue, the teeth): lit, their dark maps read as a grey sheen
    # in the engine, in light or in shadow, while the same maps unlit read right; a mouth's inside is seen only by the
    # light that gets through the lips, which its maps already hold
    for k in ("_inner", "M_GumsTongue", "M_Teeth"):
        g.j["materials"][out[k]].setdefault("extensions", {})["KHR_materials_unlit"] = {}
    g.use_extension("KHR_materials_unlit")
    # a template that names what its own materials are (MakeHuman's), and keeps its own pictures for some
    texs = t.get("material_textures") or {}
    for nm, role in (t.get("material_roles") or {}).items():
        if nm in texs:
            from PIL import Image
            pbr = {"baseColorFactor": [1, 1, 1, 1], "baseColorTexture": {"index": _png(g, Image.open(texs[nm]).convert("RGBA"))},
                   "metallicFactor": 0, "roughnessFactor": 1.0}
            out[nm] = _mat(g, {"name": nm[2:], "alphaMode": "MASK", "alphaCutoff": 0.3, "doubleSided": True,
                               "pbrMetallicRoughness": pbr, "extras": {"polysmith": "the template's own picture"}})
        else:
            out[nm] = {"skin": out["M_Face"], "iris": out["M_IrisLeft"], "teeth": out["M_Teeth"],
                       "gums_tongue": out["M_GumsTongue"], "mouth_inner": out["_inner"], "lashes": out["M_EyeLashes"],
                       "brows": out["M_EyeLashes"]}[role]
    return out


def _sphere(q: np.ndarray) -> tuple[np.ndarray, float]:
    A = np.c_[2 * q, np.ones(len(q))]
    x = np.linalg.lstsq(A, (q ** 2).sum(1), rcond=None)[0]
    return x[:3], float(np.sqrt(max(x[3] + x[:3] @ x[:3], 0.0)))


def eye_axis(t: dict, P: np.ndarray, side: str) -> dict:
    """One eye's centre, its forward axis and its two shells' radii. In this template the iris material is a whole inner
    sphere (sclera, iris and pupil are painted on it) and the sclera material the outer shell, with the cornea's bulge at
    its front. The centre is a sphere fitted to the inner ball (the vertices' mean is not it: the front is meshed more
    densely). The template's eyes look straight down +Z; a fitted head's eyeballs were carried rigidly, so forward is
    the template's +Z turned by the eyeball's own rotation against the template's."""
    inner = t["parts"]["iris_" + side]
    outer = t["parts"]["sclera_" + side]
    c, r_in = _sphere(P[inner])
    r_out = _sphere(P[outer])[1] if len(outer) >= 8 else r_in * 1.02    # a template with one mesh per eye has no shell
    ball = t["parts"]["eyeball_" + side]
    # the shell's own turn says where the eye looks (build F, A1: the inner ball may be turned on its own, to bring the
    # iris painted on it under the shell's clear front; the whole ball's turn would then be a blend of the two)
    if len(outer) >= 8:
        ball = outer
    A = t["P"][ball] - t["P"][ball].mean(0)
    B = P[ball] - P[ball].mean(0)
    U, _, Vt = np.linalg.svd(A.T @ B)
    D = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))])
    R = (U @ D @ Vt).T                                    # template -> this head
    fwd = R @ np.array([0.0, 0.0, 1.0])
    fwd /= max(np.linalg.norm(fwd), 1e-12)
    return {"c": c, "fwd": fwd, "r_outer": r_out, "r_inner": r_in}


IRIS_SATURATION = 1.8    # build R, R1.3
SCLERA_WHITE = (0.70, 0.68, 0.655)   # a living eye's white as painted (sRGB): the inner ball's and the shell's alike
                                     # (0.76 on the shell still read L* 66 to 72 lit, a quarter of the opening white)


def _linear(rgb) -> list:
    """sRGB (0..1) as a material's colour factor wants it (linear), so a factor and a painted picture show one colour."""
    c = np.asarray(rgb, float)
    return [round(float(x), 4) for x in np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)]


CORNEA_CAP = 1.12        # the clear cap's radius over the iris's (1.2 was tried in build Q: the refracting cap's
                         # faceted edge then lay over the painted iris's rim and drew it as a toothed wheel)
IRIS_SHARE = 0.42        # the iris's radius as a share of the inner sphere's: in this template the cornea's bulge
                         # covers the front 25 degrees of the outer shell, a 6 mm disc on a 14.2 mm ball
PUPIL_SHARE = 0.36       # the pupil's radius as a share of the iris's (a 4 mm pupil in daylight)


def texels(t: dict, P: np.ndarray, part_names: list[str], size: int, prefer: np.ndarray | None = None):
    """Every texel the named parts' faces cover in their own unit tile (v flipped as glTF stores it): (ys, xs, the 3D point
    on the surface under each texel, the template face under it). Where UV islands overlap (the kit reuses a patch of its
    eyeball's map for the front of the pupil and for the back of the ball), the face with the higher `prefer` (a value per
    vertex) takes the texel; without it, the last drawn does."""
    from ..geom import raster
    fi = tm.faces_of(t, part_names)
    if not len(fi):
        return None
    uvc = t["UV"][t["FT"][fi]].reshape(-1, 2)
    u = uvc[:, 0] - np.floor(uvc[:, 0])
    v = 1.0 - uvc[:, 1]
    z = np.zeros(len(u)) if prefer is None else -np.asarray(prefer, float)[t["F"][fi].ravel()]
    scr = np.c_[u * size, v * size, z]
    Fc = np.arange(len(u)).reshape(-1, 3)
    _, _, _, at = raster.rasterize(scr, Fc, size)
    ys, xs = np.nonzero(at >= 0)
    k = at[ys, xs]
    A, B, C = scr[Fc[k, 0]], scr[Fc[k, 1]], scr[Fc[k, 2]]
    X, Y = xs + 0.5, ys + 0.5
    d = (B[:, 1] - C[:, 1]) * (A[:, 0] - C[:, 0]) + (C[:, 0] - B[:, 0]) * (A[:, 1] - C[:, 1])
    d = np.where(np.abs(d) > 1e-12, d, 1e-12)
    w0 = ((B[:, 1] - C[:, 1]) * (X - C[:, 0]) + (C[:, 0] - B[:, 0]) * (Y - C[:, 1])) / d
    w1 = ((C[:, 1] - A[:, 1]) * (X - C[:, 0]) + (A[:, 0] - C[:, 0]) * (Y - C[:, 1])) / d
    w = np.clip(np.stack([w0, w1, 1 - w0 - w1], 1), 0, 1)
    w /= np.maximum(w.sum(1, keepdims=True), 1e-12)
    X3 = np.einsum("ij,ijk->ik", w, P[t["F"][fi[k]]])
    return ys, xs, X3, fi[k]


def _dilate(img: np.ndarray, filled: np.ndarray, steps: int = 6) -> np.ndarray:
    """Each island's colour carried a few texels out past its edge, so a mipmapped or filtered lookup at an island's edge
    does not pick up the empty sheet between islands (a white sheet bled into a black pupil reads as a pale ring)."""
    img = img.copy()
    have = filled.copy()
    for _ in range(steps):
        acc = np.zeros_like(img)
        cnt = np.zeros(have.shape)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            sh = np.roll(have, (dy, dx), (0, 1))
            acc += np.roll(img, (dy, dx), (0, 1)) * sh[..., None]
            cnt += sh
        new = ~have & (cnt > 0)
        img[new] = acc[new] / cnt[new, None]
        have |= new
    return img


def _image(img: np.ndarray):
    from PIL import Image
    return Image.fromarray(np.round(np.clip(img, 0, 1) * 255).astype(np.uint8))


def iris_map(t: dict, P: np.ndarray, colour: np.ndarray, size: int = 1024, with_orm: bool = False,
             iris_share: float | None = None):
    """The eye's colour map, made by rule on the inner sphere's UVs (the whole ball: the iris material's tile): white
    sclera, faintly warmer toward the corners; the iris a disc at the front (IRIS_SHARE of the ball's radius) lightening
    outward with fine radial fibres and a dark limbal ring at its edge; a black pupil (PUPIL_SHARE of the iris). Each
    texel's colour comes from where it lies on the ball, so it fits any UV layout. The template's own neutral is used, so
    the map is the same whatever the fit did."""
    P = t["P"]
    ax = eye_axis(t, P, "L")
    got = texels(t, P, ["iris_L"], size, prefer=(P - ax["c"]) @ ax["fwd"])
    if got is None:
        return None
    ys, xs, X3, _ = got
    rel = X3 - ax["c"]
    along = rel @ ax["fwd"]
    perp = rel - np.outer(along, ax["fwd"])
    r = np.linalg.norm(perp, axis=1) / max(ax["r_inner"] * (iris_share or IRIS_SHARE), 1e-12)   # 1.0 at the iris's edge
    front = along > 0
    e1 = np.cross(ax["fwd"], [0.0, 1.0, 0.0])
    e1 /= max(np.linalg.norm(e1), 1e-9)
    e2 = np.cross(ax["fwd"], e1)
    ang = np.arctan2(perp @ e2, perp @ e1)
    base = np.asarray(colour, float) / 255.0
    # build R, R1.3: the portrait's iris is sampled under its own light and lashes' shade; drawn under a game's light,
    # behind a cornea, the same colour read grey (chroma 13 to 16 against the portrait's 32 to 36): its colour is
    # strengthened about its own grey, its lightness kept
    g = float(base.mean())
    base = np.clip(g + (base - g) * IRIS_SATURATION, 0.0, 1.0)
    # build R, R1.3: a white of 0.93 drew a staring eye beside the portrait (its whites 1 to 4% of the opening in the
    # portrait's light, 25 to 50% in the engine's): a living sclera is not paper white, and greys toward the corners
    sclera = np.array(SCLERA_WHITE)
    warm = np.array([0.74, 0.62, 0.60])
    # sclera: white, warming toward the corners and the back
    s_t = np.clip((r - 1.6) / 1.6, 0, 1)[:, None] * 0.35 + (~front)[:, None] * 0.3
    col = sclera[None] * (1 - s_t) + warm[None] * s_t
    # the iris
    fib = 0.82 + 0.18 * np.sin(ang * 41.0) * np.sin(ang * 13.0 + r * 11.0)
    ir = base[None, :] * (0.55 + 0.6 * np.clip((r - PUPIL_SHARE) / (1 - PUPIL_SHARE), 0, 1))[:, None] * fib[:, None]
    ir = np.where((r > 0.86)[:, None], ir * np.clip(1.0 - (r - 0.86) / 0.14 * 0.7, 0.3, 1)[:, None], ir)
    on_iris = front & (r <= 1.0)
    col[on_iris] = ir[on_iris]
    # a soft limbal edge into the sclera
    edge = front & (r > 1.0) & (r < 1.08)
    a = ((r[edge] - 1.0) / 0.08)[:, None]
    col[edge] = ir[edge] * 0.3 * (1 - a) + col[edge] * a
    col[front & (r < PUPIL_SHARE)] = [0.015, 0.015, 0.02]
    # the kit's pupil is a hole: a short tube into the ball, through which the inside of the ball's far side shows. The
    # tube's walls (inside the ball's surface, near the axis) and the far side (never seen from outside) are the pupil's
    # black, and the material is double-sided so the far side's inside is drawn
    rad = np.linalg.norm(rel, axis=1)
    pr = np.linalg.norm(perp, axis=1)
    hole = ((rad < 0.97 * ax["r_inner"]) & (pr < 0.35 * ax["r_inner"]) & front) | (along < 0.0)
    pupil = front & (r < PUPIL_SHARE)
    col[hole] = [0.015, 0.015, 0.02]
    img = np.zeros((size, size, 3))
    img[:] = [0.015, 0.015, 0.02]                         # the empty sheet black: the pupil's own patch is empty in its middle
    img[ys, xs] = col
    filled = np.zeros((size, size), bool)
    filled[ys, xs] = True
    img = _dilate(img, filled)
    if not with_orm:
        return _image(img)
    # the pupil, its tube and the ball's far side take no ambient light and do not shine: black that an engine lights
    # reads as a grey disc. Elsewhere the eye's own roughness (the gloss is the cornea's)
    orm = np.zeros((size, size, 3))
    orm[..., 0] = 1.0
    orm[..., 1] = 0.45
    o = np.ones(len(ys))
    o[pupil | hole] = 0.0
    orm[ys, xs, 0] = o
    orm[ys, xs, 1] = np.where(pupil | hole, 1.0, 0.45)
    return _image(img), _image(_dilate(orm, filled))


def lash_map(t: dict, size: int = 2048):
    """The lashes' colour and cut-out, made by rule on the kit's lash cards.

    The cards are strips in layers. Each strip's segments, root to tip, sit in thin bands of v with unused texture
    between them (in this kit six bands make one layer, the root in the band nearest the eye), and the lid runs along u.
    So a lash is a strand drawn across a whole layer's bands, root to tip, at one place along u: dense on the upper lid,
    sparse and fine on the lower. Drawing a strand inside each band instead gives each segment its own short dash, and
    the lashes read as speckles. Layers are found from the geometry: within a layer the bands come nearer the eye
    toward the root; a band farther from the eye than the one before it starts a new layer."""
    rng = np.random.default_rng(7)
    P = t["P"]
    fi = tm.faces_of(t, ["lashes_L", "lashes_R"])
    corners = t["F"][fi].ravel()
    vv = t["UV"][t["FT"][fi]].reshape(-1, 2)[:, 1]
    centres = [eye_axis(t, P, sd)["c"] for sd in ("L", "R")]
    dist = np.min([np.linalg.norm(P[corners] - c, axis=1) for c in centres], 0)
    img = np.zeros((size, size, 4))
    img[..., :3] = [0.03, 0.022, 0.02]
    alpha = np.zeros((size, size))
    hist, edges = np.histogram(vv, bins=400, range=(0, 1))
    filled = hist > 0
    bands, k = [], 0
    while k < len(filled):
        if filled[k]:
            j = k
            while j + 1 < len(filled) and filled[j + 1]:
                j += 1
            sel = (vv >= edges[k]) & (vv <= edges[j + 1])
            bands.append((edges[k], edges[j + 1], float(dist[sel].mean())))
            k = j + 1
        else:
            k += 1
    layers, cur = [], []
    for b in bands:                                        # bands in rising v; a layer ends where its trend turns
        if len(cur) >= 2 and np.sign(b[2] - cur[-1][2]) != np.sign(cur[-1][2] - cur[-2][2]):
            layers.append(cur)
            cur = []
        cur.append(b)
    if cur:
        layers.append(cur)
    yy = np.arange(size)
    for lay in layers:
        v0, v1 = lay[0][0], lay[-1][1]
        root_high = lay[-1][2] < lay[0][2]                 # the root is at the layer's high-v end
        upper = (v0 + v1) / 2 >= 0.5
        n = int(size * (0.07 if upper else 0.025))
        y0, y1 = int((1 - v1) * size), int((1 - v0) * size)  # glTF v is down the picture
        if y1 - y0 < 2:
            continue
        rows = yy[y0:y1]
        s_lin = (rows - y0) / max(y1 - y0, 1)              # 0 at the high-v end, 1 at the low-v end
        s_all = s_lin if root_high else 1.0 - s_lin        # 0 at the root, 1 at the tip
        for x in rng.uniform(0, size, n):
            length = rng.uniform(0.7, 1.0) if upper else rng.uniform(0.3, 0.5)   # the lower lashes short: long they
                                                                                  # lay a fan of strokes on the cheek
            # a lash the engine can hold at 1080p, so a mipmapped cut-out does not break it into dots
            wid = rng.uniform(2.6, 4.0) * size / 2048 * (1.0 if upper else 0.7)
            curl = rng.uniform(-5, 5) * size / 2048
            on = s_all <= length
            taper = (0.3 + 0.7 * np.clip(1.0 - (s_all / max(length, 1e-6)) ** 3, 0, 1))
            cx = x + curl * s_all ** 2
            for dx in range(-6, 7):
                xi = (np.round(cx).astype(int) + dx) % size
                a = np.clip(1.0 - np.abs(np.round(cx) + dx - cx) / wid, 0, 1) * taper * on
                alpha[rows, xi] = np.maximum(alpha[rows, xi], a)
    img[..., 3] = alpha
    return _image(img)


def occlusion_map(t: dict, P: np.ndarray, size: int = 512):
    """The eye occlusion overlay's colour and see-through, made by rule from its geometry: the soft shadow the lids cast
    onto the eye, darkest where the overlay meets the lid rim and gone a few millimetres in, a little stronger under the
    upper lid. It is what seats the eyeball in the face; without it the eye reads pasted on. The template's own neutral."""
    from scipy.spatial import cKDTree
    P = t["P"]
    got = texels(t, P, ["eye_occlusion_L"], size)
    if got is None:
        return None
    ys, xs, X3, _ = got
    # the rim: the overlay is a sheet over the whole opening; its boundary lies on the lids all round
    F = t["F"][tm.faces_of(t, ["eye_occlusion_L"])]
    E = np.sort(np.r_[F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]], 1)
    u_, cnt = np.unique(E, axis=0, return_counts=True)
    ax = eye_axis(t, P, "L")
    # the boundary sampled densely (its edges cut into points), so the distance is to the line, not to its corners
    be = u_[cnt == 1]
    tt = np.linspace(0, 1, 6)[:, None, None]
    rim = (P[be[:, 0]][None] * (1 - tt) + P[be[:, 1]][None] * tt).reshape(-1, 3)
    d, _ = cKDTree(rim).query(X3)
    # build Q, Q1.1: the shadow was a line 1.6 mm wide at the rim, and the white stood lit right up to the lids (a
    # staring eye). It is two shadows now: the narrow one that seats the eye, as it was, and a broad faint one reaching
    # 4.5 mm in, as a lid and its lashes shade the eye: the corners, where the opening is narrow, are darkest
    reach = 0.0016                                        # 1.6 mm in the template's own size (the sheet is 10 mm tall)
    a = np.clip(1.0 - d / reach, 0, 1) ** 1.6
    broad = np.clip(1.0 - d / OCCLUSION_BROAD_M, 0, 1) ** 1.3
    up = np.clip((X3[:, 1] - ax["c"][1]) / max(ax["r_outer"], 1e-9), -1, 1)
    # build R, R1.3: 0.45 + 0.25 drew, with the liner baked on the lids, a black ring round each eye (the first full
    # run); the shadow is kept to what seats the eye, a little stronger under the upper lid
    a *= 0.30 + 0.15 * np.clip(up, 0, 1)
    a = 1.0 - (1.0 - a) * (1.0 - broad * (OCCLUSION_BROAD[0] + OCCLUSION_BROAD[1] * np.clip(up, 0, 1)))
    img = np.zeros((size, size, 4))
    img[..., :3] = [0.10, 0.06, 0.05]
    img[ys, xs, 3] = a
    return _image(img)


OCCLUSION_BROAD_M = 0.005       # the lids' broad shade reaches this far onto the eye (template's own size)
OCCLUSION_BROAD = (0.40, 0.18)   # its strength at the rim: all round, and more under the upper lid

CAVITY_REACH_M = 0.035   # from the front teeth back to the throat: past this the mouth's inside is near black


def cavity_map(t: dict, part_names: list[str], colour, size: int = 1024, floor: float = 0.06, rough: float = 0.45):
    """A colour map for a part inside the mouth (teeth, gums and tongue, the mouth's own socket), made by rule: its colour
    darkened by how far back of the front teeth each texel lies, as the inside of a mouth is in any light (no light reaches
    the back of it). Without it the open mouth's inside is lit like the face and reads as a white jumble. The template's
    own neutral, so the map is the same whatever the fit did.

    Darkening the colour is not enough in an engine: a dark surface still takes the ambient light and still shines
    (at a grazing angle a dark wet surface reflects almost as a mirror does), and a mouth's inside read as a white sheet
    and a crumpled silver mass. So a second map goes with it (glTF's occlusion in red, roughness in green): no ambient
    light and a fully rough surface where no light reaches. Returns (colour, occlusion-roughness)."""
    P = t["P"]
    got = texels(t, P, part_names, size)
    if got is None:
        return None
    ys, xs, X3, _ = got
    teeth = P[t["parts"]["teeth_upper"]]
    cx = float(np.median(teeth[:, 0]))
    mid = np.abs(teeth[:, 0] - cx) < 0.25 * float(np.ptp(teeth[:, 0]))
    front = float(teeth[mid, 2].max())
    depth = np.clip(front - X3[:, 2], 0, None)
    f0 = np.clip(1.0 - depth / CAVITY_REACH_M, 0, 1) ** 1.4
    f = floor + (1 - floor) * f0
    img = np.zeros((size, size, 3))
    img[:] = np.asarray(colour, float) * floor
    img[ys, xs] = np.asarray(colour, float)[None, :] * f[:, None]
    orm = np.zeros((size, size, 3))
    orm[..., 1] = 1.0
    ao = np.clip(f0 ** 0.8, 0, 1)
    orm[ys, xs, 0] = ao
    orm[ys, xs, 1] = rough + (1.0 - rough) * (1.0 - ao)
    filled = np.zeros((size, size), bool)
    filled[ys, xs] = True
    return _image(_dilate(img, filled)), _image(_dilate(orm, filled))


def eyes_wound_outward(t: dict, P: np.ndarray) -> dict:
    """The template with every eyeball face wound outward (away from its ball's centre). The kit's inner ball is wound
    both ways (about two fifths of its front faces point in): an engine drops those as back faces and the far side of
    the ball shows through the pupil."""
    F, FT = t["F"].copy(), t["FT"].copy()
    for side in ("L", "R"):
        fi = tm.faces_of(t, ["eyeball_" + side])
        c = eye_axis(t, P, side)["c"]
        tri = P[F[fi]]
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        inward = (n * (tri.mean(1) - c)).sum(1) < 0
        k = fi[inward]
        F[k] = F[k][:, ::-1]
        FT[k] = FT[k][:, ::-1]
    return {**t, "F": F, "FT": FT}


def write(t: dict, state: dict, path: Path, include_shapes: bool = True, keep_face: np.ndarray | None = None) -> dict:
    """The head .glb from a state. Returns what went in: meshes, triangles, shapes per mesh, left-out parts.
    keep_face: a mask over the template's triangles (False drops one: the neck below a body's collar)."""
    P = np.asarray(state["P"], float)
    shapes = (state.get("shapes") or {}) if include_shapes else {}
    t = eyes_wound_outward(t, P)
    N = tm.vertex_normals(P, t["F"])
    for side in ("L", "R"):                                # a ball's normals are its radii
        ids = t["parts"]["eyeball_" + side]
        r = P[ids] - eye_axis(t, P, side)["c"]
        N[ids] = r / np.maximum(np.linalg.norm(r, axis=1, keepdims=True), 1e-12)
    g = Glb.new("Polysmith head")
    mats = materials(g, t, state)
    extra = ([p for v in EXPORT_EXTRA.values() for p in v] if "_occlusion" in mats else []) + \
        [p for p in WET_EDGE if p in t["parts"]]
    summary = {"meshes": {}, "left_out": [p for p in t.get("left_out", []) if p not in extra], "shapes": len(shapes)}
    part_of = tm.part_of_vertex(t)
    for mesh_name in MESH_ORDER:
        fi_all = tm.faces_of(t, t["meshes"][mesh_name] + (EXPORT_EXTRA.get(mesh_name, []) if "_occlusion" in mats else [])
                             + ([p for p in WET_EDGE if p in t["parts"]] if mesh_name == "Head" else []))
        if keep_face is not None:
            fi_all = fi_all[keep_face[fi_all]]
        if not len(fi_all):
            continue
        centre = None
        if mesh_name in ("Eye_L", "Eye_R"):
            centre = np.asarray((state.get("eye_centres") or {}).get(mesh_name[-1]) if state.get("eye_centres")
                                else P[t["parts"]["eyeball_" + mesh_name[-1]]].mean(0), float)
        prims = []
        used_src = []
        tri_total = 0
        # one primitive per material (sockets get the mouth-inside colour)
        fmat = np.array([mats.get(t["materials"][k], mats["M_Face"]) for k in t["face_mat"][fi_all]])
        if mesh_name == "Head":
            names_ = list(t.get("part_order") or tm.ICT_PARTS)
            ix = lambda nm: names_.index(nm) if nm in names_ else -99
            pv = part_of[t["F"][fi_all, 0]]
            eye_sock = np.isin(pv, [ix("eye_socket_L"), ix("eye_socket_R")])
            mouth_sock = pv == ix("mouth_socket")
            fmat = np.where(mouth_sock, mats["_inner"], fmat)
            # an eye socket is the lid's pink lining where it is the template's own (ICT); a cup made behind the eye
            # (MakeHuman's) is dark, as the mouth's inside is
            fmat = np.where(eye_sock, mats["_inner"] if t.get("eye_socket_material") == "inner" else mats["_lid"], fmat)
            if "_occlusion" in mats:
                occ = np.isin(pv, [ix("eye_occlusion_L"), ix("eye_occlusion_R")])
                fmat = np.where(occ, mats["_occlusion"], fmat)
            fmat = np.where(np.isin(pv, [ix("lacrimal_L"), ix("lacrimal_R")]), mats["_lacrimal"], fmat)
            fmat = np.where(np.isin(pv, [ix("eye_blend_L"), ix("eye_blend_R")]), mats["_blend"], fmat)
        if mesh_name in ("Eye_L", "Eye_R"):
            # the outer shell's front cap, just wider than the iris, is the clear cornea (the axis from the bulge)
            ax = eye_axis(t, P, mesh_name[-1])
            irr = ax["r_inner"] * float(state.get("iris_share") or IRIS_SHARE) * CORNEA_CAP
            cos_cap = np.cos(np.arcsin(min(0.99, irr / max(ax["r_outer"], 1e-9))))
            fc = P[t["F"][fi_all]].mean(1) - ax["c"]
            fc /= np.maximum(np.linalg.norm(fc, axis=1, keepdims=True), 1e-12)
            # build Q: ... and any face with two corners over the iris itself, whatever its middle: one such face left
            # white stood over the iris's edge as a bite out of it
            cos_iris = np.cos(np.arcsin(min(0.99, irr / CORNEA_CAP / max(ax["r_outer"], 1e-9))))
            fv = P[t["F"][fi_all]] - ax["c"]
            fv /= np.maximum(np.linalg.norm(fv, axis=2, keepdims=True), 1e-12)
            over_iris = ((fv @ ax["fwd"]) > cos_iris).sum(1) >= 2
            cap = ((fc @ ax["fwd"] > cos_cap) | over_iris) & (fmat == mats["M_ScleraLeft"])
            fmat = np.where(cap, mats["_cornea"], fmat)
        for mi in sorted(set(fmat.tolist())):
            fi = fi_all[fmat == mi]
            skin_prim = int(mi) == mats["M_Face"]
            pos, uv, tri, src = tm.render_mesh(t, fi, P, "atlas" if skin_prim else "tile")
            if centre is not None:
                pos = pos - centre
            nrm = N[src]
            attrs = {"POSITION": g.add_accessor(pos.astype(np.float32), "VEC3", 34962, minmax=True),
                     "NORMAL": g.add_accessor(nrm.astype(np.float32), "VEC3", 34962),
                     "TEXCOORD_0": g.add_accessor(uv.astype(np.float32), "VEC2", 34962)}
            prim = {"attributes": attrs, "indices": g.add_accessor(tri.astype(np.uint32).reshape(-1, 1), "SCALAR", 34963),
                    "mode": 4, "material": int(mi)}
            prims.append((prim, src))
            used_src.append(src)
            tri_total += len(tri)
        # shapes that move this mesh at all (every primitive of a mesh carries the same list)
        allsrc = np.unique(np.concatenate(used_src))
        names = [k for k, d in shapes.items() if np.abs(d[allsrc]).max() > 1e-6]
        if names:
            for prim, src in prims:
                prim["targets"] = []
                for k in names:
                    d = shapes[k][src].astype(np.float32)
                    prim["targets"].append({"POSITION": g.add_accessor(d, "VEC3", 34962, minmax=True)})
        mesh = {"name": mesh_name, "primitives": [p for p, _ in prims]}
        if names:
            mesh["extras"] = {"targetNames": names}
            mesh["weights"] = [0.0] * len(names)
        g.j["meshes"].append(mesh)
        node = {"name": mesh_name, "mesh": len(g.j["meshes"]) - 1}
        if centre is not None:
            node["translation"] = [float(x) for x in centre]
        g.j["nodes"].append(node)
        g.j["scenes"][0]["nodes"].append(len(g.j["nodes"]) - 1)
        summary["meshes"][mesh_name] = {"triangles": int(tri_total), "shapes": len(names),
                                        "materials": len(prims)}
    lo, hi = P[t["skin"]].min(0), P[t["skin"]].max(0)
    g.j["asset"]["extras"] = {"polysmith": {"kind": "head", "template": t["name"], "units": "metres", "up": "+Y",
                                            "front": "+Z", "shape_names": "ARKit and viseme_*"}}
    g.save(path)
    summary["size_m"] = [round(float(x), 4) for x in (hi - lo)]
    summary["triangles"] = int(sum(m["triangles"] for m in summary["meshes"].values()))
    return summary


def save_state(d: Path, state: dict) -> None:
    arrays = {"P": np.asarray(state["P"], np.float64)}
    for k, v in (state.get("shapes") or {}).items():
        arrays["shape__" + k] = np.asarray(v, np.float32)
    meta = {k: v for k, v in state.items() if k not in ("P", "shapes", "textures")}
    arrays["meta"] = np.asarray(json.dumps(meta, default=lambda o: np.asarray(o).tolist()))
    np.savez_compressed(Path(d) / "head.npz", **arrays)
    for k, img in (state.get("textures") or {}).items():
        if img is not None:
            img.save(Path(d) / f"head_{k}.png")


def load_state(d: Path) -> dict:
    from PIL import Image
    z = np.load(Path(d) / "head.npz", allow_pickle=False)
    st = json.loads(str(z["meta"]))
    st["P"] = z["P"]
    st["shapes"] = {k[7:]: z[k].astype(np.float64) for k in z.files if k.startswith("shape__")}
    tex = {}
    for k in ("base", "normal", "rough"):
        p = Path(d) / f"head_{k}.png"
        if p.is_file():
            tex[k] = Image.open(p).copy()
    st["textures"] = tex
    return st
