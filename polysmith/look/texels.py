"""R0.6's shared measure: seams and patches anywhere on skin, and texels nobody painted.

Two numbers, for any mesh part (a mesh, a material, or both) of any .glb, or for any picture with its size in mm:

    from polysmith.look import texels
    texels.part_report("work/<id>/stages/<nn>/model.glb", mesh="Head", material="Skin", metres_per_unit=1 / 2.23)
        -> {"hard_edges": [...], "unpainted": {...}, "fails": ["Head/Skin: hard colour edge 46 mm long ..."]}
    texels.hard_edges(picture, mm_per_px=0.21)          # a still or a crop of a sheet, its pixel size in mm
    texels.unpainted(picture, footprint)                # the bake's fill colours inside a part's footprint

- **Hard colour edges.** A texel where the colour (CIE76, CIELAB) steps by more than STEP_DE between it and the texel
  three further on, thinned to a line and joined into chains (eight neighbours). A chain longer than 20 mm on skin
  fails by name, with where it is (its box on the sheet) and the colours either side. A soft edge (a lip's or a cheek's
  shading over millimetres) does not step within three texels; a blend mask's cut edge or a patch's outline does.
- **Unpainted texels.** Inside the part's own footprint on its sheet (its triangles drawn into UV space, a texel in
  from the edge so the edge's bleed is not counted), the texels that carry a bake's fill colour (pure white, pure
  black, or a colour named) as a share of the footprint. Over UNPAINTED_SHARE fails by name.

The size of a texel in mm is measured per triangle from the part itself (its area in 3D against its area on the sheet),
so the 20 mm holds on a head made at any scale (`metres_per_unit` says the file's scale; a head made at its template's
size is not in metres). Only numpy and Pillow are needed; scipy, when present, labels the chains faster.
"""
from __future__ import annotations

import io
import json
import logging
import struct
from pathlib import Path

import numpy as np

LOG = logging.getLogger("polysmith.look.texels")

STEP_DE = 14.0            # CIE76 across three texels: a hard step (set on the known-bad and known-good fixtures)
REACH = 3                 # texels
EDGE_MM = 20.0            # a hard edge longer than this on skin fails
LINK = 2                  # texels: gaps a torn outline's pieces are joined across
SKIN_DE = 35.0           # CIE76 from the region's own skin tone: what counts as skin for the edges
UNPAINTED_SHARE = 0.005   # of a part's footprint
FILL_COLOURS = ((255, 255, 255), (0, 0, 0))
FILL_TOLERANCE = 2        # levels
# build P, P0.5: near white on skin. A fill colour does not stay exact: a tone move, a resample onto another sheet or
# a compressed picture turns pure white into (246, 241, 238), which the exact count passes. A texel is near white when
# its darkest channel is at least NEAR_WHITE_MIN, its channels lie within NEAR_WHITE_SPREAD of each other (no colour
# of its own) and it is at least NEAR_WHITE_OVER lighter (CIELAB L) than the part's own tone. A part whose own tone
# is itself pale and colourless (a white shirt: L over TONE_MAX_L or chroma under TONE_MIN_CHROMA) is not judged for it.
NEAR_WHITE_MIN = 228
NEAR_WHITE_SPREAD = 18
NEAR_WHITE_OVER = 12.0
TONE_MAX_L = 88.0
TONE_MIN_CHROMA = 8.0
WORK_MAX = 2048           # sheets are measured at most this wide (their texel size scaled with them)


# ------------------------------------------------------------------------------------------------ colour
def srgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """uint8 or 0..1 sRGB (... x 3) to CIELAB (D65), float32."""
    c = rgb.astype(np.float32)
    if c.max() > 1.0:
        c = c / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    M = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750],
                  [0.0193339, 0.1191920, 0.9503041]], np.float32)
    xyz = c @ M.T / np.array([0.95047, 1.0, 1.08883], np.float32)
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16.0 / 116.0)
    return np.stack([116.0 * f[..., 1] - 16.0, 500.0 * (f[..., 0] - f[..., 1]), 200.0 * (f[..., 1] - f[..., 2])], -1)


def _rgb(img) -> np.ndarray:
    if isinstance(img, np.ndarray):
        a = img
    else:
        from PIL import Image
        a = np.asarray((img if hasattr(img, "convert") else Image.open(img)).convert("RGB"))
    return np.ascontiguousarray(a[..., :3]).astype(np.uint8)


# ------------------------------------------------------------------------------------------------ chains
def _label(mask: np.ndarray) -> tuple[np.ndarray, int]:
    """Eight-neighbour components of a boolean picture: (labels 1..n, n)."""
    try:
        from scipy import ndimage
        lab, n = ndimage.label(mask, structure=np.ones((3, 3), int))
        return lab, int(n)
    except Exception:  # noqa: BLE001 - numpy alone: neighbour minimum with pointer jumping
        h, w = mask.shape
        idx = np.arange(h * w).reshape(h, w)
        L = np.where(mask, idx, h * w).astype(np.int64)
        big = h * w
        while True:
            prev = L.copy()
            P = np.pad(L, 1, constant_values=big)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if dy or dx:
                        L = np.minimum(L, P[1 + dy:1 + dy + h, 1 + dx:1 + dx + w])
            L = np.where(mask, L, big)
            flat = L.ravel()
            for _ in range(20):                            # pointer jumping: each label to its label's label
                j = np.where(flat < big, np.append(flat, big)[np.minimum(flat, big)], big)
                j = np.minimum(j, flat)
                if np.array_equal(j, flat):
                    break
                flat = j
            L = flat.reshape(h, w)
            if np.array_equal(L, prev):
                break
        u, inv = np.unique(L[mask], return_inverse=True)
        out = np.zeros((h, w), np.int32)
        out[mask] = inv + 1
        return out, len(u)


def hard_edges(img, mm_per_px, mask=None, step_de: float = STEP_DE, reach: int = REACH, min_mm: float = EDGE_MM,
               exclude=None, name: str = "", skin_de: float | None = SKIN_DE, skin=None) -> dict:
    """Hard colour edges in a picture (a still or a sheet). mm_per_px: one number, or a map the picture's size (a
    sheet's texel sizes; 0 or nan where no part is). mask: where to look (a part's footprint, a subject's outline);
    exclude: where not to (the lips, the brows, the eye openings, if a lane wants them out)."""
    a = _rgb(img)
    h, w = a.shape[:2]
    lab = srgb_to_lab(a)
    mm = np.broadcast_to(np.asarray(mm_per_px, np.float32), (h, w)) if np.ndim(mm_per_px) else \
        np.full((h, w), float(mm_per_px), np.float32)
    ok = np.ones((h, w), bool) if mask is None else np.asarray(mask, bool).copy()
    if exclude is not None:
        ok &= ~np.asarray(exclude, bool)
    ok &= np.isfinite(mm) & (mm > 0)
    skin_lab = None
    if skin_de and ok.any():
        # on skin only: texels near the region's own skin tone (its median), so a hairline, a brow or a liner (a step
        # to something that is not skin) is not a seam; a pale patch or a torn blend (skin to other skin) still is
        skin_lab = np.median(lab[ok], axis=0) if skin is None else srgb_to_lab(np.asarray(skin, np.float32).reshape(1, 3))[0]
        ok &= np.linalg.norm(lab - skin_lab, axis=2) <= skin_de
    r = int(reach)
    dx = np.zeros((h, w), np.float32)
    dy = np.zeros((h, w), np.float32)
    dx[:, :w - r] = np.linalg.norm(lab[:, r:] - lab[:, :w - r], axis=2)
    dy[:h - r] = np.linalg.norm(lab[r:] - lab[:h - r], axis=2)
    okx = np.zeros((h, w), bool)
    oky = np.zeros((h, w), bool)
    okx[:, :w - r] = ok[:, :w - r] & ok[:, r:]
    oky[:h - r] = ok[:h - r] & ok[r:]
    dx = np.where(okx, dx, 0)
    dy = np.where(oky, dy, 0)
    # thin to a line: keep a texel only where its step is the largest of its three along the step's own direction
    px = np.pad(dx, ((0, 0), (1, 1)))
    py = np.pad(dy, ((1, 1), (0, 0)))
    ex = (dx > step_de) & (dx >= px[:, :-2]) & (dx >= px[:, 2:])
    ey = (dy > step_de) & (dy >= py[:-2]) & (dy >= py[2:])
    edge = ex | ey
    # a torn outline is ragged: its pieces are joined across gaps of up to LINK texels before they are measured
    # (the length is still the edge's own texels, each at its own size in mm)
    linked = edge.copy()
    if LINK > 0:
        q = np.pad(edge, LINK)
        for yy in range(-LINK, LINK + 1):
            for xx in range(-LINK, LINK + 1):
                linked |= q[LINK + yy:LINK + yy + h, LINK + xx:LINK + xx + w]
    lab_all, n = _label(linked)
    lab_id = np.where(edge, lab_all, 0)
    out = {"name": name, "step_de": step_de, "reach_texels": r, "min_mm": min_mm, "edge_texels": int(edge.sum()),
           "skin_lab": None if skin_lab is None else [round(float(v), 1) for v in skin_lab], "skin_de": skin_de,
           "judged_share": round(float(ok.mean()), 4),
           "chains": int(n), "edges": [], "fails": []}
    if n == 0:
        return out
    ids = lab_id[edge]
    lengths = np.bincount(ids, weights=mm[edge].astype(np.float64), minlength=n + 1)
    long_ids = np.nonzero(lengths >= min_mm)[0]
    long_ids = long_ids[long_ids > 0]
    out["longest_mm"] = round(float(lengths[1:].max()), 1)
    ys, xs = np.nonzero(edge)
    step = np.maximum(dx, dy)[edge]
    for k in sorted(long_ids, key=lambda k: -lengths[k])[:20]:
        sel = ids == k
        y, x = ys[sel], xs[sel]
        e = {"length_mm": round(float(lengths[k]), 1), "box": [int(x.min()), int(y.min()), int(x.max()) + 1, int(y.max()) + 1],
             "box_share": [round(x.min() / w, 3), round(y.min() / h, 3), round((x.max() + 1) / w, 3), round((y.max() + 1) / h, 3)],
             "mean_step_de": round(float(step[sel].mean()), 1)}
        out["edges"].append(e)
        out["fails"].append(f"{name or 'skin'}: hard colour edge {e['length_mm']:.0f} mm long (over {min_mm:g} mm), "
                            f"a step of {e['mean_step_de']:.0f} in colour within {r} texels, at {e['box_share']} of the picture")
    LOG.info("hard_edges %s: %d edge texels, %d chains, %d over %g mm (longest %.1f mm)", name, out["edge_texels"], n,
             len(out["edges"]), min_mm, out.get("longest_mm", 0))
    return out


def unpainted(img, footprint=None, fills=FILL_COLOURS, tol: int = FILL_TOLERANCE, limit: float = UNPAINTED_SHARE,
              name: str = "", near_white: bool = True) -> dict:
    """The share of a part's footprint (None: the whole picture) that is not painted: texels carrying a bake's fill
    colour and, with near_white (build P), texels near white against the part's own tone (see NEAR_WHITE_MIN)."""
    a = _rgb(img).astype(np.int16)
    fp = np.ones(a.shape[:2], bool) if footprint is None else np.asarray(footprint, bool)
    n = int(fp.sum())
    hit = np.zeros(a.shape[:2], bool)
    for c in fills:
        hit |= np.abs(a - np.asarray(c, np.int16)).max(axis=2) <= tol
    hit &= fp
    exact = int(hit.sum())
    near = np.zeros(a.shape[:2], bool)
    tone_note, tone_lab = "", None
    if near_white and n:
        mn, mx = a.min(axis=2), a.max(axis=2)
        cand = fp & ~hit & (mn >= NEAR_WHITE_MIN) & (mx - mn <= NEAR_WHITE_SPREAD)
        own = fp & ~hit & ~cand
        if own.sum() >= max(50, 0.02 * n):
            lab = srgb_to_lab(a.astype(np.uint8))
            tone_lab = np.median(lab[own], axis=0)
            chroma = float(np.hypot(tone_lab[1], tone_lab[2]))
            if tone_lab[0] > TONE_MAX_L or chroma < TONE_MIN_CHROMA:
                tone_note = (f"the part's own tone is pale and colourless (L {tone_lab[0]:.0f}, chroma {chroma:.0f}): "
                             "near white is not judged on it")
            else:
                near = cand & (lab[..., 0] >= tone_lab[0] + NEAR_WHITE_OVER)
        elif cand.any():
            # nearly nothing of the part has a tone of its own: all of it is fill or near white
            near = cand
            tone_note = "almost none of the part has a colour of its own"
    both = hit | near
    share = float(both.sum()) / max(n, 1)
    out = {"name": name, "footprint_texels": n, "unpainted_texels": int(both.sum()), "share": round(share, 4),
           "exact_share": round(exact / max(n, 1), 4), "near_white_share": round(float(near.sum()) / max(n, 1), 4),
           "own_tone_lab": None if tone_lab is None else [round(float(v), 1) for v in tone_lab],
           "limit": limit, "fills": [list(c) for c in fills], "fails": [], "says": [tone_note] if tone_note else []}
    if n and share > limit:
        ys, xs = np.nonzero(both)
        h, w = a.shape[:2]
        out["box_share"] = [round(xs.min() / w, 3), round(ys.min() / h, 3), round((xs.max() + 1) / w, 3), round((ys.max() + 1) / h, 3)]
        if near.sum() > hit.sum():
            out["fails"].append(f"{name or 'part'}: unpainted texels: {share:.1%} of its footprint is near white against "
                                f"the part's own tone ({out['near_white_share']:.1%}) or the bake's fill colour "
                                f"({out['exact_share']:.1%}) (over {limit:.1%})")
        else:
            out["fails"].append(f"{name or 'part'}: unpainted texels: {share:.1%} of its footprint carries the bake's fill "
                                f"colour (over {limit:.1%})" + (f", {out['near_white_share']:.1%} of it near white"
                                                                 if near.any() else ""))
    LOG.info("unpainted %s: %d exact and %d near white of %d texels (%.4f)", name, exact, int(near.sum()), n, share)
    return out


# ------------------------------------------------------------------------------------------------ a part of a .glb
def read_glb(path) -> dict:
    """A .glb's JSON and binary chunk (no other library needed)."""
    b = Path(path).read_bytes()
    if b[:4] != b"glTF":
        raise ValueError(f"{path} is not a .glb")
    off, j, binc = 12, None, b""
    while off < len(b):
        ln, kind = struct.unpack_from("<II", b, off)
        chunk = b[off + 8: off + 8 + ln]
        if kind == 0x4E4F534A:
            j = json.loads(chunk)
        elif kind == 0x004E4942:
            binc = chunk
        off += 8 + ln
    return {"json": j, "bin": binc, "path": str(path)}


_CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
_NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def accessor(g: dict, i: int) -> np.ndarray:
    j = g["json"]
    acc = j["accessors"][i]
    bv = j["bufferViews"][acc["bufferView"]]
    dt = np.dtype(_CT[acc["componentType"]])
    nc = _NC[acc["type"]]
    start = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = bv.get("byteStride") or dt.itemsize * nc
    raw = np.frombuffer(g["bin"], np.uint8, count=stride * (acc["count"] - 1) + dt.itemsize * nc, offset=start)
    if stride == dt.itemsize * nc:
        arr = raw.view(dt).reshape(acc["count"], nc)
    else:
        arr = np.lib.stride_tricks.as_strided(raw, (acc["count"], nc * dt.itemsize), (stride, 1)).copy().view(dt)
    arr = arr.astype(np.float64 if dt == np.float32 else np.int64)
    if acc.get("normalized") and dt != np.float32:
        arr = arr / float(np.iinfo(dt).max)
    return arr.reshape(acc["count"], nc) if nc > 1 else arr.ravel()


def image_of(g: dict, tex_index: int):
    from PIL import Image
    j = g["json"]
    src = j["textures"][tex_index]["source"]
    im = j["images"][src]
    if "bufferView" in im:
        bv = j["bufferViews"][im["bufferView"]]
        o = bv.get("byteOffset", 0)
        return Image.open(io.BytesIO(g["bin"][o:o + bv["byteLength"]])).convert("RGB")
    return Image.open(Path(g["path"]).parent / im["uri"]).convert("RGB")


def _node_scale(j: dict, mesh_index: int) -> float:
    for n in j.get("nodes", []):
        if n.get("mesh") == mesh_index:
            s = n.get("scale") or [1, 1, 1]
            return float(np.cbrt(abs(s[0] * s[1] * s[2])))
    return 1.0


def part_geometry(g: dict, mesh: str | None = None, material: str | None = None, need_uv: bool = True) -> dict:
    """The triangles of a part: every primitive of the named mesh (all meshes when None) whose material is the named one
    (any when None), with their positions, UVs and the material's base colour texture."""
    j = g["json"]
    mats = j.get("materials", [])
    P, UV, tex, scale, prims = [], [], None, 1.0, 0
    for mi, m in enumerate(j.get("meshes", [])):
        if mesh is not None and m.get("name") != mesh:
            continue
        for pr in m["primitives"]:
            mat = mats[pr["material"]] if pr.get("material") is not None else {}
            if material is not None and mat.get("name") != material:
                continue
            if need_uv and "TEXCOORD_0" not in pr["attributes"]:
                continue
            pos = accessor(g, pr["attributes"]["POSITION"])
            uv = accessor(g, pr["attributes"]["TEXCOORD_0"]) if "TEXCOORD_0" in pr["attributes"] else \
                np.zeros((len(pos), 2))
            idx = accessor(g, pr["indices"]).astype(np.int64) if "indices" in pr else np.arange(len(pos))
            tri = idx.reshape(-1, 3)
            P.append(pos[tri])
            UV.append(uv[tri])
            bct = (mat.get("pbrMetallicRoughness") or {}).get("baseColorTexture")
            if bct is not None and tex is None:
                tex = bct["index"]
            scale = _node_scale(j, mi)
            prims += 1
    if not P:
        raise ValueError(f"no part with mesh {mesh!r} and material {material!r} (with UVs) in {g['path']}")
    return {"positions": np.concatenate(P), "uvs": np.concatenate(UV), "texture": tex, "node_scale": scale,
            "primitives": prims}


def _trs(n: dict) -> np.ndarray:
    if "matrix" in n:
        return np.asarray(n["matrix"], float).reshape(4, 4).T
    t = np.asarray(n.get("translation", [0, 0, 0]), float)
    x, y, z, w = n.get("rotation", [0, 0, 0, 1])
    R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    M = np.eye(4)
    M[:3, :3] = R * np.asarray(n.get("scale", [1, 1, 1]), float)
    M[:3, 3] = t
    return M


def _world(j: dict, mesh_index: int) -> np.ndarray:
    """The world matrix of the first node that draws a mesh (its parents' too)."""
    nodes = j.get("nodes", [])
    parent = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}
    k = next((i for i, n in enumerate(nodes) if n.get("mesh") == mesh_index), None)
    M = np.eye(4)
    if k is not None and "skin" in nodes[k]:
        return M                  # a skinned mesh's own node does not move it (glTF): its vertices are where it stands
    while k is not None:
        M = _trs(nodes[k]) @ M
        k = parent.get(k)
    return M


def units_per_metre(glb) -> float:
    """How many of a file's units make a metre, from its eyes' span against a typical 63 mm (1.0 when it has no eyes):
    a head made at its template's size is not in metres."""
    g = read_glb(glb)
    j = g["json"]
    cs = []
    for nm in ("Eye_L", "Eye_R"):
        try:
            geo = part_geometry(g, nm, None, need_uv=False)
            mi = next(i for i, m in enumerate(j["meshes"]) if m.get("name") == nm)
            c = geo["positions"].reshape(-1, 3).mean(axis=0)
            cs.append((_world(j, mi) @ np.append(c, 1.0))[:3])
        except Exception:  # noqa: BLE001
            pass
    if len(cs) == 2:
        d = float(np.linalg.norm(cs[0] - cs[1]))
        if d > 0:
            return round(d / 0.063, 4)
    return 1.0


def footprint_and_scale(geo: dict, size: tuple, metres_per_unit: float = 1.0, inset: int = 1) -> tuple:
    """The part's footprint on a sheet of `size` (w, h) and each texel's size in mm (nan off the part). Each triangle
    is drawn into UV space with its index; its texel size is sqrt(its area in mm^2 / its area in texels)."""
    from PIL import Image, ImageDraw
    w, h = size
    P, UV = geo["positions"], geo["uvs"]
    uvp = np.stack([UV[..., 0] * w, UV[..., 1] * h], -1)          # glTF UV: v down the picture already
    a3 = 0.5 * np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1)
    a3 *= (metres_per_unit * geo.get("node_scale", 1.0) * 1000.0) ** 2
    e1, e2 = uvp[:, 1] - uvp[:, 0], uvp[:, 2] - uvp[:, 0]
    a2 = 0.5 * np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0])
    tmm = np.sqrt(np.where(a2 > 1e-9, a3 / np.maximum(a2, 1e-9), np.nan))
    im = Image.new("I", (w, h), 0)
    d = ImageDraw.Draw(im)
    for k in range(len(uvp)):
        if a2[k] > 1e-9:
            d.polygon([tuple(p) for p in uvp[k]], fill=k + 1)
    tri_id = np.asarray(im, np.int64)
    fp = tri_id > 0
    if inset > 0:
        q = np.pad(fp, inset)
        e = fp.copy()
        for dy in range(-inset, inset + 1):
            for dx in range(-inset, inset + 1):
                e &= q[inset + dy:inset + dy + h, inset + dx:inset + dx + w]
        fp = e
    mm = np.full((h, w), np.nan, np.float32)
    mm[fp] = tmm[tri_id[fp] - 1]
    return fp, mm


def part_report(glb, mesh: str | None = None, material: str | None = None, metres_per_unit: float = 1.0,
                exclude=None, step_de: float = STEP_DE, min_mm: float = EDGE_MM, fills=FILL_COLOURS,
                unpainted_limit: float = UNPAINTED_SHARE, out_dir=None, near_white: bool = True) -> dict:
    """R0.6 on one part of a .glb: its hard colour edges over 20 mm and its unpainted texels, failing by name.
    exclude: a boolean picture the sheet's size (or a callable (footprint, mm) -> picture) of places not judged.
    out_dir: when given, writes <part>_edges.png (the sheet with the failing chains' boxes) and the report as json."""
    g = read_glb(glb)
    geo = part_geometry(g, mesh, material)
    label = "/".join(x for x in (mesh, material) if x) or "part"
    if geo["texture"] is None:
        return {"part": label, "fails": [], "says": [f"{label}: no base colour picture; not measured"]}
    sheet = image_of(g, geo["texture"])
    s = min(1.0, WORK_MAX / max(sheet.size))
    if s < 1.0:
        sheet = sheet.resize((round(sheet.size[0] * s), round(sheet.size[1] * s)))
    fp, mm = footprint_and_scale(geo, sheet.size, metres_per_unit)
    ex = exclude(fp, mm) if callable(exclude) else exclude
    he = hard_edges(sheet, np.nan_to_num(mm, nan=0.0), mask=fp, exclude=ex, step_de=step_de, min_mm=min_mm, name=label)
    up = unpainted(sheet, fp, fills=fills, limit=unpainted_limit, name=label, near_white=near_white)
    rep = {"part": label, "glb": str(glb), "sheet_size": list(sheet.size), "measured_at_scale": round(s, 4),
           "metres_per_unit": metres_per_unit, "texel_mm_median": round(float(np.nanmedian(mm)), 4) if fp.any() else None,
           "footprint_texels": int(fp.sum()), "hard_edges": he, "unpainted": up, "fails": he["fails"] + up["fails"],
           "says": []}
    if out_dir is not None:
        from PIL import ImageDraw
        od = Path(out_dir)
        od.mkdir(parents=True, exist_ok=True)
        pic = sheet.copy()
        dr = ImageDraw.Draw(pic)
        for e in he["edges"]:
            dr.rectangle(e["box"], outline=(255, 0, 255), width=3)
        tag = label.replace("/", "_")
        pic.save(od / f"{tag}_edges.png")
        (od / f"{tag}_texels.json").write_text(json.dumps(rep, indent=1, default=str), encoding="utf-8")
    LOG.info("part_report %s: %s", label, rep["fails"])
    return rep


def tone(img_a, img_b, mask_a=None, mask_b=None) -> dict:
    """One tone, two places: the CIE76 distance between the median colours of two regions (face and hands, face and
    neck, the two hands), for the lanes' 'one tone' measures."""
    la = srgb_to_lab(_rgb(img_a))
    lb = srgb_to_lab(_rgb(img_b))
    ma = la.reshape(-1, 3) if mask_a is None else la[np.asarray(mask_a, bool)]
    mb = lb.reshape(-1, 3) if mask_b is None else lb[np.asarray(mask_b, bool)]
    ca, cb = np.median(ma, axis=0), np.median(mb, axis=0)
    return {"lab_a": [round(float(v), 1) for v in ca], "lab_b": [round(float(v), 1) for v in cb],
            "delta_e": round(float(np.linalg.norm(ca - cb)), 2)}
