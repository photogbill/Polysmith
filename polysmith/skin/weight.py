"""Build R, R2.5: a person's pictures weighed as the graphics card holds them.

A game's importer does not keep a .glb's pictures as they are written: the engine compresses each for the card (Godot
imports a scene's pictures VRAM-compressed by default: BC7 or ASTC 4x4 for colour, one byte a texel; BC5 for a normal
map, one byte; BC4 for a single-channel mask, half a byte), each with its mip chain (a third more). The budget (the
owner's ruling: 256 MB for a principal person) is judged on that, and each picture's size is said beside what it would
take uncompressed. A picture whose sides are not multiples of four is said (the card's blocks are four texels square).

    role_of(name, slot) -> "colour" | "normal" | "mask" | "packed"
    weigh(glb) -> {"pictures": [...], "gpu_mb", "uncompressed_mb", ...}

Build P, P0.10: when the file has its pictures compressed beside it (<name>_pictures, polysmith/export_kits/pictures.py),
each picture is weighed from its real compressed file (the bytes the card holds, every mip) and `how` says so; a
picture with no compressed twin keeps the arithmetic, and is named in `not_compressed`.
"""
from __future__ import annotations

import io
from pathlib import Path

from .. import log

LOG = log.get("polysmith.skin.weight")

BYTES_PER_TEXEL = {"colour": 1.0, "packed": 1.0, "normal": 1.0, "mask": 0.5}
FORMAT = {"colour": "BC7 / ASTC 4x4", "packed": "BC7 / ASTC 4x4", "normal": "BC5 / ASTC 4x4", "mask": "BC4"}
MIPS = 4.0 / 3.0
BUDGET_MB = {"crowd": 16, "named": 32, "principal": 256, "film": 256}
MASKS = ("thin_measured", "roughness_rule", "makeup_eye_alpha")      # one channel each (the pores' mask carries two)
NORMALS = ("pores_tile", "normal")


def role_of(name: str, slot: str = "") -> str:
    n = (name or "").lower()
    if slot == "normalTexture" or any(n.endswith(k) or n == k for k in NORMALS):
        return "normal"
    if any(k in n for k in MASKS):
        return "mask"
    if slot == "metallicRoughnessTexture" or n.startswith(("states", "wrinkles", "pigment")):
        return "packed"
    return "colour"


def weigh(glb: Path, tier: str = "principal") -> dict:
    from PIL import Image
    from ..geom.meshio import Glb
    g = Glb.load(glb)
    names = {}
    for m in g.j.get("materials", []):
        pbr = m.get("pbrMetallicRoughness") or {}
        for slot, ref in (("baseColorTexture", pbr.get("baseColorTexture")), ("normalTexture", m.get("normalTexture")),
                          ("metallicRoughnessTexture", pbr.get("metallicRoughnessTexture"))):
            if ref:
                src = g.j["textures"][ref["index"]].get("source")
                names.setdefault(src, (f"{m.get('name', '')}.{slot}", slot))
        x = ((m.get("extras") or {}).get("polysmith_skin") or {}).get("pictures") or {}
        for k, idx in x.items():
            names.setdefault(int(idx), (k, ""))
    for k, idx in (((g.j.get("extras") or {}).get("polysmith_skin") or {}).get("pictures") or {}).items():
        names.setdefault(int(idx), (k, ""))
    real, real_of_image = None, {}
    try:
        from ..export_kits import pictures as PX
        real = PX.index_of(Path(glb))
        if real:
            texs = g.j.get("textures", [])
            for ti, row in real["pictures"].items():
                if int(ti) < len(texs) and "same_as" not in row:
                    real_of_image.setdefault(texs[int(ti)].get("source"), row)
    except Exception as e:  # noqa: BLE001 - weighed by arithmetic, said
        LOG.info("weight %s: the compressed pictures were not read (%s)", glb, e)
    rows, gpu, raw, plain = [], 0.0, 0.0, []
    for i, _im in enumerate(g.j.get("images", [])):
        try:
            w, h = Image.open(io.BytesIO(g.image_bytes(i))).size
        except Exception as e:  # noqa: BLE001 - said
            rows.append({"image": i, "error": str(e)})
            continue
        nm, slot = names.get(i, (f"image_{i}", ""))
        role = role_of(nm.split(".")[-1] if slot == "" else nm, slot)
        g_mb = w * h * BYTES_PER_TEXEL[role] * MIPS / 2 ** 20
        r_mb = w * h * 4 * MIPS / 2 ** 20
        fmt, measured = FORMAT[role], False
        rr = real_of_image.get(i)
        if rr is not None:
            g_mb, fmt, measured = rr["gpu_bytes"] / 2 ** 20, rr["format"], True
        elif real is not None:
            plain.append(nm)
        gpu += g_mb
        raw += r_mb
        rows.append({"image": i, "name": nm, "size": [w, h], "role": role, "format": fmt,
                     "gpu_mb": round(g_mb, 2), "uncompressed_mb": round(r_mb, 2),
                     "blocks_ok": w % 4 == 0 and h % 4 == 0, "from_the_file": measured})
    budget = BUDGET_MB.get(tier)
    out = {"file": str(glb), "tier": tier, "pictures": rows, "gpu_mb": round(gpu, 1), "uncompressed_mb": round(raw, 1),
           "budget_mb": budget, "within_budget": budget is None or gpu <= budget,
           "file_mb": round(Path(glb).stat().st_size / 2 ** 20, 1),
           "how": ("each picture weighed from its real compressed file beside the model (" + str(real.get("encoder")) + ")"
                   if real else "each picture as the engine's importer compresses it for the card (VRAM compressed), "
                   "with its mips: arithmetic, no compressed pictures lie beside this file"),
           "compressed_files": bool(real), "not_compressed": plain}
    LOG.info("weight %s: %d pictures, %.1f MB on the card (%.1f uncompressed), budget %s", glb, len(rows), gpu, raw, budget)
    return out
