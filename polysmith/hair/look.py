"""Build 3c, C4 and C5: the hair's look laid onto a finished hair file (hair.look), without remaking its shape.

  tiles   the strips' shared tiles replaced by tiles with real hair in them (hair.tiles' picture beside the cards
          stage): the cut-out is the new tile's cover; the colour is the old tile's own colour times the new tile's
          light (its lightness over its mean, held between DETAIL_RANGE), so the level stays and the strands show. The
          cap's slot is left as it was
  colour  the hair moved to the portrait's colour (portrait.transfer: CIELAB mean and spread), measured from the
          front view as the gate draws it: the shell's colour map, the atlas and the strips' vertex colours (a strip
          is drawn as atlas times vertex colour; its vertex colour becomes T(atlas x colour) / T(atlas)), so the
          texture's own detail is kept

The file is changed in place in a copy (new pictures behind its textures, the vertex colours written over).
"""
from __future__ import annotations

import io
import json
from pathlib import Path

import numpy as np
from PIL import Image

from ..geom.meshio import Glb

DETAIL_RANGE = (0.45, 1.7)
ALPHA_GAIN = 1.25


def set_accessor(g: Glb, i: int, arr: np.ndarray) -> None:
    """Write numbers over an accessor's own (same count and type, tightly packed float32)."""
    a = g.j["accessors"][i]
    bv = g.j["bufferViews"][a["bufferView"]]
    start = int(bv.get("byteOffset", 0)) + int(a.get("byteOffset", 0))
    data = np.ascontiguousarray(arr, np.float32).tobytes()
    if a["componentType"] != 5126 or (bv.get("byteStride") and int(bv["byteStride"]) != arr.shape[1] * 4):
        raise ValueError("only tightly packed float32 accessors are written over")
    g.bin[start:start + len(data)] = data


def _materials(g: Glb) -> dict:
    """{"shell": (mesh, prim, material index, texture index), "cards": (...)}"""
    out = {}
    for mi, mesh in enumerate(g.j.get("meshes") or []):
        for pi, prim in enumerate(mesh["primitives"]):
            mat = g.j["materials"][prim["material"]]
            ti = ((mat.get("pbrMetallicRoughness") or {}).get("baseColorTexture") or {}).get("index")
            key = "cards" if mat.get("alphaMode") in ("MASK", "BLEND") else "shell"
            out[key] = {"mesh": mi, "prim": pi, "material": prim["material"], "texture": ti, "attrs": prim["attributes"]}
    return out


def tiled_atlas(old: Image.Image, tiles: Image.Image, slots: list[tuple[int, int]], tile: tuple[int, int]) -> Image.Image:
    A = np.asarray(old.convert("RGBA"), np.float64) / 255
    T = np.asarray(tiles.convert("RGBA").resize(old.size, Image.LANCZOS), np.float64) / 255
    out = A.copy()
    tw, th = tile
    for x0, y0 in slots:
        a = A[y0:y0 + th, x0:x0 + tw]
        t = T[y0:y0 + th, x0:x0 + tw]
        cov = t[..., 3] > 0.2
        if cov.sum() < 50:
            continue
        lum = t[..., :3].mean(-1)
        det = np.clip(lum / max(float(lum[cov].mean()), 1e-6), *DETAIL_RANGE)
        base = a[..., :3][a[..., 3] > 0.3].mean(0) if (a[..., 3] > 0.3).any() else a[..., :3].reshape(-1, 3).mean(0)
        out[y0:y0 + th, x0:x0 + tw, :3] = np.clip(base[None, None] * det[..., None], 0, 1)
        out[y0:y0 + th, x0:x0 + tw, 3] = np.clip(t[..., 3] * ALPHA_GAIN, 0, 1)
    return Image.fromarray((out * 255).round().astype(np.uint8), "RGBA")


def apply(model: Path, out: Path, atlas_new: Image.Image | None = None, colour: tuple | None = None) -> dict:
    """colour: (src stats, dst stats) for portrait.transfer. Writes out (a .glb); returns what changed and the new
    pictures {"atlas", "shell_colour"}."""
    from . import portrait as PO
    g = Glb.load(model)
    M = _materials(g)
    said, pics = {}, {}
    atlas = None
    if "cards" in M and M["cards"]["texture"] is not None:
        atlas = g.texture_image(g.j["materials"][M["cards"]["material"]], "baseColorTexture").convert("RGBA")
    if atlas_new is not None and atlas is not None:
        atlas = atlas_new
        said["tiles"] = "replaced"
    if colour is not None:
        src, dst = colour
        inner = "shell" in M and g.j["materials"][M["shell"]["material"]].get("name") == "HairInnerCap"
        baked = False
        if inner and M["shell"]["texture"] is not None:
            baked = g.texture_image(g.j["materials"][M["shell"]["material"]], "baseColorTexture").size[0] > 16
        if inner and baked:
            # build R: a cap with the groom baked onto it is moved to the portrait's colour like the strips' atlas
            sh = np.asarray(g.texture_image(g.j["materials"][M["shell"]["material"]], "baseColorTexture").convert("RGB"))
            sh2 = PO.transfer(sh.reshape(-1, 3).astype(np.float64), src, dst).reshape(sh.shape)
            im = Image.fromarray(np.clip(np.round(sh2), 0, 255).astype(np.uint8))
            g.replace_image(M["shell"]["texture"], im)
            pics["shell_colour"] = im
            said["inner_cap"] = "baked groom, moved to the portrait's colour (build R)"
        elif inner and M["shell"]["texture"] is not None and atlas is not None:
            # build R, R4.1: the inner cap stays a flat dark matt colour, but the hair's own: the strips' colour as moved
            # to the portrait's, times the cap's darkness (left grey under golden strips it read as a helmet: run
            # 20261212-183952)
            from .cards import INNER_CAP_DARK
            A0 = np.asarray(atlas, np.float64)
            so = A0[..., 3] > 76
            b0 = A0[..., :3][so].mean(0) if so.any() else np.full(3, 128.0)
            tb0 = PO.transfer(b0[None], src, dst)[0]
            ca0 = M["cards"]["attrs"].get("COLOR_0") if "cards" in M else None
            vmean = g.accessor(ca0).astype(np.float64)[:, :3].mean(0) if ca0 is not None else np.ones(3)
            rgb = np.clip(tb0 * vmean * INNER_CAP_DARK, 0, 255).astype(np.uint8)
            im = Image.new("RGB", (8, 8), tuple(int(x) for x in rgb))
            g.replace_image(M["shell"]["texture"], im)
            pics["shell_colour"] = im
            said["inner_cap"] = f"flat, the strips' moved colour times {INNER_CAP_DARK}: {rgb.tolist()} (build R)"
        if "shell" in M and M["shell"]["texture"] is not None and not inner:
            sh = np.asarray(g.texture_image(g.j["materials"][M["shell"]["material"]], "baseColorTexture").convert("RGB"))
            sh2 = PO.transfer(sh.reshape(-1, 3).astype(np.float64), src, dst).reshape(sh.shape)
            im = Image.fromarray(np.round(sh2).astype(np.uint8))
            g.replace_image(M["shell"]["texture"], im)
            pics["shell_colour"] = im
        if atlas is not None:
            A = np.asarray(atlas, np.float64)
            solid = A[..., 3] > 76
            base = A[..., :3][solid].mean(0) if solid.any() else np.full(3, 128.0)
            A2 = A.copy()
            A2[..., :3] = PO.transfer(A[..., :3].reshape(-1, 3), src, dst).reshape(A[..., :3].shape)
            atlas = Image.fromarray(np.clip(np.round(A2), 0, 255).astype(np.uint8), "RGBA")
            ca = M["cards"]["attrs"].get("COLOR_0")
            if ca is not None:
                vc = g.accessor(ca).astype(np.float64)
                drawn = base[None] * vc[:, :3]
                tb = PO.transfer(base[None], src, dst)[0]
                vc2 = vc.copy()
                vc2[:, :3] = np.clip(PO.transfer(drawn, src, dst) / np.maximum(tb[None], 1.0), 0, 1)
                set_accessor(g, ca, vc2)
                said["strip_colours"] = int(len(vc))
        said["colour"] = {"from": src, "to": dst}
    if atlas is not None and (atlas_new is not None or colour is not None):
        g.replace_image(M["cards"]["texture"], atlas)
        pics["atlas"] = atlas
    g.save(out)
    return {"said": said, "pictures": pics}
