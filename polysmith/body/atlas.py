"""One texture sheet for a model made of several materials: body.atlas (stage B3). Copied from RPG_Forge
(forge/threed/atlas.py, BUILD 148 part 1; MIT, the same owner); the column shares by role and the skinned form are
Polysmith's own (body/atlas_more.py).

The forge's own words:

A body with its own head joined at the collar comes out of blender/join_head.py as one mesh with two materials: the
body's texture and the head's (2048 px, its face as sharp as the portrait it was made from). The rigger (Make-It-
Animatable) carries one texture set, so after the rig the head was drawn with the body's texture. This puts every
material's textures side by side on ONE sheet, each material in its own column, and moves each primitive's UVs into
its column: one primitive, one material, one texture set — the rigger then carries it unchanged.

    sheet(src.glb, dst.glb, shares=None, height=None) -> report

  columns  in the order of the materials; `shares` gives each column's share of the width (default even). With the
           default (two materials, half each) and 2048 px textures the sheet is 4096 x 2048 and nothing is resampled
           but the few pixels of the gutter — the head keeps its whole 2048 face.
  slots    base colour, metallic-roughness, occlusion, normal, emissive: each slot any material uses becomes one sheet;
           a material without that slot gets its plain value there (its factor, flat normal, no glow). Factors are
           baked into the pixels and the merged material's factors are 1 (so different factors survive the merge).
  gutter   each column is inset `pad` px and the edge pixels are smeared into the gutter, so mipmaps never bleed one
           column into the next.

Pure numpy + Pillow on the .glb itself (no Blender), so it runs in the forge's own Python and in tests.
"""
from __future__ import annotations

import io
import json
import struct
from pathlib import Path

import numpy as np
from PIL import Image

MAGIC = b"glTF"
JSON_CHUNK, BIN_CHUNK = 0x4E4F534A, 0x004E4942
CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
# a slot: (where its texture sits in the material, the plain value of a material without it)
SLOTS = ("baseColorTexture", "metallicRoughnessTexture", "occlusionTexture", "normalTexture", "emissiveTexture")
MAX_SIDE = 4096          # a sheet's height is never more than this (nor its width more than twice it)


def _read(path: Path) -> tuple[dict, bytes]:
    b = Path(path).read_bytes()
    if b[:4] != MAGIC:
        raise ValueError(f"{Path(path).name} is not a .glb")
    off, js, bin_ = 12, None, b""
    while off < len(b):
        ln, ty = struct.unpack("<II", b[off:off + 8])
        chunk = b[off + 8: off + 8 + ln]
        if ty == JSON_CHUNK:
            js = json.loads(chunk.decode("utf-8"))
        elif ty == BIN_CHUNK:
            bin_ = chunk
        off += 8 + ln
    return js, bin_


def _accessor(js: dict, bin_: bytes, i: int) -> np.ndarray:
    a = js["accessors"][i]
    if "sparse" in a:
        raise ValueError("a sparse accessor (not handled)")
    dt, n = np.dtype(CT[a["componentType"]]), NC[a["type"]]
    bv = js["bufferViews"][a["bufferView"]]
    start = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
    stride = bv.get("byteStride") or dt.itemsize * n
    if stride == dt.itemsize * n:
        arr = np.frombuffer(bin_, dtype=dt, count=a["count"] * n, offset=start).reshape(a["count"], n)
    else:
        raw = np.frombuffer(bin_, dtype=np.uint8, count=stride * (a["count"] - 1) + dt.itemsize * n, offset=start)
        arr = np.stack([raw[k * stride: k * stride + dt.itemsize * n].view(dt) for k in range(a["count"])])
    if a.get("normalized") and dt.kind in "iu":
        arr = arr.astype(np.float32) / float(np.iinfo(dt).max)
    return arr


def _image(js: dict, bin_: bytes, tex_index: int) -> Image.Image:
    src = js["textures"][tex_index]["source"]
    im = js["images"][src]
    if "bufferView" not in im:
        raise ValueError("an image outside the file (not handled)")
    bv = js["bufferViews"][im["bufferView"]]
    o = bv.get("byteOffset", 0)
    return Image.open(io.BytesIO(bin_[o:o + bv["byteLength"]])).convert("RGBA")


def _slot_ref(mat: dict, slot: str) -> dict | None:
    pbr = mat.get("pbrMetallicRoughness") or {}
    return (pbr if slot in ("baseColorTexture", "metallicRoughnessTexture") else mat).get(slot)


def _plain(mat: dict, slot: str) -> tuple[int, int, int, int]:
    pbr = mat.get("pbrMetallicRoughness") or {}
    if slot == "baseColorTexture":
        c = pbr.get("baseColorFactor", [1, 1, 1, 1])
        return tuple(int(round(255 * max(0.0, min(1.0, x)))) for x in c)
    if slot == "metallicRoughnessTexture":
        return (255, int(round(255 * pbr.get("roughnessFactor", 1.0))), int(round(255 * pbr.get("metallicFactor", 1.0))), 255)
    if slot == "occlusionTexture":
        return (255, 255, 255, 255)
    if slot == "normalTexture":
        return (128, 128, 255, 255)
    e = mat.get("emissiveFactor", [0, 0, 0])
    return tuple(int(round(255 * max(0.0, min(1.0, x)))) for x in e) + (255,)


def _with_factor(img: np.ndarray, mat: dict, slot: str) -> np.ndarray:
    """The texture's pixels times its material's factor (glTF multiplies them), as uint8 RGBA."""
    pbr = mat.get("pbrMetallicRoughness") or {}
    f = None
    if slot == "baseColorTexture":
        f = np.array(pbr.get("baseColorFactor", [1, 1, 1, 1]), dtype=np.float32)
    elif slot == "metallicRoughnessTexture":
        f = np.array([1, pbr.get("roughnessFactor", 1.0), pbr.get("metallicFactor", 1.0), 1], dtype=np.float32)
    elif slot == "emissiveTexture":
        f = np.array(list(mat.get("emissiveFactor", [1, 1, 1])) + [1], dtype=np.float32)
    if f is None or np.allclose(f, 1):
        return img
    return np.clip(img.astype(np.float32) * f, 0, 255).astype(np.uint8)


def sheet(src: Path, dst: Path, shares: list[float] | None = None, height: int | None = None, pad: int = 8) -> dict:
    js, bin_ = _read(Path(src))
    meshes = js.get("meshes") or []
    if len(meshes) != 1:
        raise ValueError(f"one mesh expected, found {len(meshes)}")
    if js.get("skins"):
        raise ValueError("the model has a skin: put the sheet together before the rig, not after")
    prims = meshes[0]["primitives"]
    mats = js.get("materials") or []
    used = sorted({p.get("material", -1) for p in prims})
    if any(m < 0 for m in used):
        raise ValueError("a primitive without a material")
    if len(used) < 2:
        raise ValueError("only one material: nothing to put together")
    for m in used:
        for s in SLOTS:
            r = _slot_ref(mats[m], s)
            if r and int(r.get("texCoord", 0)) != 0:
                raise ValueError(f"material {m} reads {s} from a second UV set (not handled)")
    slots = [s for s in SLOTS if any(_slot_ref(mats[m], s) for m in used)]
    # occlusion and metallic-roughness packed in one picture (TRELLIS does this): keep them packed
    packed_orm = ("occlusionTexture" in slots and "metallicRoughnessTexture" in slots and all(
        (_slot_ref(mats[m], "occlusionTexture") or {}).get("index") == (_slot_ref(mats[m], "metallicRoughnessTexture") or {}).get("index")
        for m in used))

    # ---- the column of each material
    sizes = {}
    for m in used:
        side = 0
        for s in slots:
            r = _slot_ref(mats[m], s)
            if r:
                im = _image(js, bin_, r["index"])
                side = max(side, im.width, im.height)
        sizes[m] = side or 1024
    H = int(height or min(MAX_SIDE, max(sizes.values())))
    shares = list(shares) if shares else [1.0 / len(used)] * len(used)
    if len(shares) != len(used):
        raise ValueError(f"{len(shares)} shares for {len(used)} materials")
    tot = float(sum(shares))
    # width: so the material with the most pixels per share keeps its native width
    W = int(min(2 * MAX_SIDE, max(round(H * tot / sh) for sh in shares)))
    cols, x = {}, 0
    for k, m in enumerate(used):
        w = W - x if k == len(used) - 1 else int(round(W * shares[k] / tot))
        cols[m] = (x, w)
        x += w

    # ---- the sheets
    sheets = {}
    for s in slots:
        if s == "occlusionTexture" and packed_orm:
            continue
        canvas = np.zeros((H, W, 4), dtype=np.uint8)
        for m in used:
            x0, w = cols[m]
            iw, ih = max(1, w - 2 * pad), max(1, H - 2 * pad)
            r = _slot_ref(mats[m], s)
            if r is None and s == "metallicRoughnessTexture" and packed_orm:
                r = _slot_ref(mats[m], "occlusionTexture")
            if r:
                im = np.asarray(_image(js, bin_, r["index"]).resize((iw, ih), Image.LANCZOS))
                im = _with_factor(im, mats[m], s)
            else:
                im = np.empty((ih, iw, 4), dtype=np.uint8)
                im[:] = _plain(mats[m], s)
            canvas[:, x0:x0 + w] = np.pad(im, ((pad, H - ih - pad), (pad, w - iw - pad), (0, 0)), mode="edge")
        keep_alpha = s == "baseColorTexture" and any(
            (mats[m].get("alphaMode") or "OPAQUE") != "OPAQUE" for m in used)
        pic = Image.fromarray(canvas if keep_alpha else canvas[:, :, :3])
        buf = io.BytesIO()
        pic.save(buf, format="PNG", compress_level=6)
        sheets[s] = buf.getvalue()

    # ---- one primitive: the attributes every primitive has, UVs moved into each one's column
    names = set.intersection(*[set(p["attributes"]) for p in prims])
    if "TEXCOORD_0" not in names or "POSITION" not in names:
        raise ValueError("a primitive without positions or UVs")
    names = sorted(n for n in names if not n.startswith(("JOINTS_", "WEIGHTS_")))
    data = {n: [] for n in names}
    idx, base = [], 0
    for p in prims:
        if int(p.get("mode", 4)) != 4:
            raise ValueError("a primitive that is not triangles")
        cnt = None
        for n in names:
            a = _accessor(js, bin_, p["attributes"][n]).astype(np.float32)
            if n == "TEXCOORD_0":
                x0, w = cols[p["material"]]
                a = a.copy()
                a[:, 0] = (x0 + pad + a[:, 0] * (max(1, w - 2 * pad))) / W
                a[:, 1] = (pad + a[:, 1] * (H - 2 * pad)) / H
            data[n].append(a)
            cnt = len(a)
        ii = (_accessor(js, bin_, p["indices"]).reshape(-1).astype(np.uint32) if "indices" in p
              else np.arange(cnt, dtype=np.uint32))
        idx.append(ii + base)
        base += cnt

    # ---- write it
    out_bin = bytearray()
    views, accs = [], []

    def add_view(b: bytes, target: int | None = None) -> int:
        while len(out_bin) % 4:
            out_bin.append(0)
        v = {"buffer": 0, "byteOffset": len(out_bin), "byteLength": len(b)}
        if target:
            v["target"] = target
        out_bin.extend(b)
        views.append(v)
        return len(views) - 1

    attrs = {}
    for n in names:
        a = np.ascontiguousarray(np.concatenate(data[n]).astype(np.float32))
        typ = {1: "SCALAR", 2: "VEC2", 3: "VEC3", 4: "VEC4"}[a.shape[1]]
        acc = {"bufferView": add_view(a.tobytes(), 34962), "componentType": 5126, "count": len(a), "type": typ}
        if n == "POSITION":
            acc["min"], acc["max"] = a.min(0).tolist(), a.max(0).tolist()
        accs.append(acc)
        attrs[n] = len(accs) - 1
    ind = np.concatenate(idx)
    ind = ind.astype(np.uint16 if base < 65536 else np.uint32)
    accs.append({"bufferView": add_view(ind.tobytes(), 34963), "componentType": 5123 if ind.dtype == np.uint16 else 5125,
                 "count": int(len(ind)), "type": "SCALAR"})
    ind_acc = len(accs) - 1
    images, textures, tex_of = [], [], {}
    for s, png in sheets.items():
        images.append({"bufferView": add_view(png), "mimeType": "image/png", "name": f"sheet_{s.replace('Texture', '')}"})
        textures.append({"sampler": 0, "source": len(images) - 1})
        tex_of[s] = len(textures) - 1
    first = mats[used[0]]
    mat = {"name": "one_sheet", "doubleSided": any(mats[m].get("doubleSided") for m in used),
           "pbrMetallicRoughness": {}}
    if any((mats[m].get("alphaMode") or "OPAQUE") != "OPAQUE" for m in used):
        mat["alphaMode"] = "MASK" if all((mats[m].get("alphaMode") or "OPAQUE") != "BLEND" for m in used) else "BLEND"
        if mat["alphaMode"] == "MASK":
            mat["alphaCutoff"] = float(first.get("alphaCutoff", 0.5))
    pbr = mat["pbrMetallicRoughness"]
    if "baseColorTexture" in tex_of:
        pbr["baseColorTexture"] = {"index": tex_of["baseColorTexture"]}
    else:
        pbr["baseColorFactor"] = (first.get("pbrMetallicRoughness") or {}).get("baseColorFactor", [1, 1, 1, 1])
    if "metallicRoughnessTexture" in tex_of:
        pbr["metallicRoughnessTexture"] = {"index": tex_of["metallicRoughnessTexture"]}
    else:
        p0 = first.get("pbrMetallicRoughness") or {}
        pbr["metallicFactor"], pbr["roughnessFactor"] = p0.get("metallicFactor", 1.0), p0.get("roughnessFactor", 1.0)
    if "occlusionTexture" in slots:
        mat["occlusionTexture"] = {"index": tex_of["metallicRoughnessTexture" if packed_orm else "occlusionTexture"]}
    if "normalTexture" in tex_of:
        mat["normalTexture"] = {"index": tex_of["normalTexture"]}
        sc = (first.get("normalTexture") or {}).get("scale")
        if sc is not None:
            mat["normalTexture"]["scale"] = sc
    if "emissiveTexture" in tex_of:
        mat["emissiveTexture"] = {"index": tex_of["emissiveTexture"]}
        mat["emissiveFactor"] = [1.0, 1.0, 1.0]

    node0 = next((n for n in js["nodes"] if n.get("mesh") == 0), {"mesh": 0})
    node = {k: v for k, v in node0.items() if k in ("name", "matrix", "translation", "rotation", "scale")}
    node["mesh"] = 0
    out = {"asset": {"version": "2.0", "generator": "Polysmith atlas (one sheet)"}, "scene": 0,
           "scenes": [{"nodes": [0]}], "nodes": [node],
           "meshes": [{"name": meshes[0].get("name", "mesh"), "primitives": [{"attributes": attrs, "indices": ind_acc, "material": 0}]}],
           "materials": [mat], "textures": textures, "images": images,
           "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}],
           "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(out_bin)}]}
    jb = json.dumps(out, separators=(",", ":")).encode("utf-8")
    jb += b" " * (-len(jb) % 4)
    while len(out_bin) % 4:
        out_bin.append(0)
    total = 12 + 8 + len(jb) + 8 + len(out_bin)
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(".sheet_tmp")
    with open(tmp, "wb") as f:
        f.write(struct.pack("<4sII", MAGIC, 2, total))
        f.write(struct.pack("<II", len(jb), JSON_CHUNK) + jb)
        f.write(struct.pack("<II", len(out_bin), BIN_CHUNK) + bytes(out_bin))
    tmp.replace(dst)
    return {"sheet_px": [W, H], "columns": {str(m): {"x": cols[m][0], "width": cols[m][1], "share": round(cols[m][1] / W, 3),
                                                     "source_px": sizes[m]} for m in used},
            "slots": [s for s in sheets], "orm_packed": packed_orm, "vertices": int(base), "triangles": int(len(ind) // 3),
            "materials_before": len(used), "materials_after": 1}


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 3:
        print("usage: python -m polysmith.body.atlas <in.glb> <out.glb> [share of each column, e.g. 0.5 0.5]")
        raise SystemExit(2)
    print(json.dumps(sheet(Path(sys.argv[1]), Path(sys.argv[2]), [float(x) for x in sys.argv[3:]] or None), indent=1))
