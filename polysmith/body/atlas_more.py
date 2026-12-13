"""body.atlas, Polysmith's own parts (the forge's sheet is in body/atlas.py, copied as it is).

shares_by_role(glb)   each material's column share: its surface's square root, times 3 for the head's skin and 2 for the
                      hands (the forge's lesson: a head on the body's sheet gets a few hundred pixels; a head and hands
                      need far more of the sheet than their size)
sheet_skinned(...)    the same sheet for a skinned person: the Body mesh's primitives (body, hands) put on one sheet,
                      each material in its own column, UVs moved into it; the skeleton, its motions and every other
                      mesh (the head's, with its own materials) kept
"""
from __future__ import annotations

import io
from pathlib import Path

import numpy as np
from PIL import Image

from . import atlas

BOOST = {"head": 3.0, "face": 3.0, "skin_head": 3.0, "hands": 2.0, "hand": 2.0}


def _area(P, F):
    return float(np.linalg.norm(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]), axis=1).sum() / 2)


def shares_by_role(glb) -> list[float]:
    from ..geom.meshio import Glb
    g = Glb.load(Path(glb))
    m = g.mesh()
    mats = g.j.get("materials", [])
    used = sorted({int(x) for x in np.unique(m["face_material"]) if x >= 0})
    out = []
    for mi in used:
        a = _area(m["P"], m["F"][m["face_material"] == mi])
        name = (mats[mi].get("name") or "").lower()
        boost = next((v for k, v in BOOST.items() if k in name), 1.0)
        out.append(np.sqrt(max(a, 1e-6)) * boost)
    return [float(x) for x in np.asarray(out) / sum(out)]


def sheet_skinned(src, dst, shares=None, height=None, pad: int = 8) -> dict:
    from . import glbedit
    from .skinned import Skinned
    s = Skinned.load(src)
    j = s.g.j
    mats = j.get("materials", [])
    from ..ops_body import _prims_of
    prims = _prims_of(s)
    body = [p for p in prims if p["mesh"] not in ("Head", "Eye_L", "Eye_R", "Teeth", "Tongue")]
    used = sorted({p["material"] for p in body if p["material"] is not None})
    if len(used) < 2:
        raise ValueError("the body has one material: nothing to put together")
    if shares is None:
        sh = []
        for mi in used:
            a = sum(_area(p["P"], p["F"]) for p in body if p["material"] == mi)
            name = (mats[mi].get("name") or "").lower()
            sh.append(np.sqrt(max(a, 1e-6)) * next((v for k, v in BOOST.items() if k in name), 1.0))
        shares = list(np.asarray(sh) / sum(sh))
    pics = {}
    side = 0
    for mi in used:
        im = s.g.texture_image(mats[mi], "baseColorTexture")
        pics[mi] = im.convert("RGBA") if im is not None else None
        if im is not None:
            side = max(side, im.width, im.height)
    H = int(height or min(atlas.MAX_SIDE, side or 2048))
    tot = float(sum(shares))
    # at most twice as wide as high: the forge's rule (each column at its native width) made a 7,742 x 2,048 sheet
    # for a body and its hands, the body's picture stretched 2.8 times across
    W = int(min(2 * H, 2 * atlas.MAX_SIDE, max(round(H * tot / sh) for sh in shares)))
    cols, x = {}, 0
    for k, mi in enumerate(used):
        w = W - x if k == len(used) - 1 else int(round(W * shares[k] / tot))
        cols[mi] = (x, w)
        x += w
    canvas = np.zeros((H, W, 4), np.uint8)
    for mi in used:
        x0, w = cols[mi]
        iw, ih = max(1, w - 2 * pad), max(1, H - 2 * pad)
        if pics[mi] is not None:
            im = np.asarray(pics[mi].resize((iw, ih), Image.LANCZOS))
            im = atlas._with_factor(im, mats[mi], "baseColorTexture")
        else:
            im = np.empty((ih, iw, 4), np.uint8)
            im[:] = atlas._plain(mats[mi], "baseColorTexture")
        canvas[:, x0:x0 + w] = np.pad(im, ((pad, H - ih - pad), (pad, w - iw - pad), (0, 0)), mode="edge")
    sheet = Image.fromarray(canvas[:, :, :3])
    new_mats = [json_copy(m) for m in mats]
    one = {"name": "body_sheet", "pbrMetallicRoughness": {"baseColorTexture": {"index": -1, "image": sheet},
                                                          "metallicFactor": 0.0, "roughnessFactor": 0.7}}
    new_mats.append(one)
    one_i = len(new_mats) - 1
    out = []
    for p in prims:
        if any(p is q for q in body) and p["material"] in cols:
            x0, w = cols[p["material"]]
            uv = np.asarray(p["UV"], float).copy()
            uv[:, 0] = (x0 + pad + np.clip(uv[:, 0], 0, 1) * max(1, w - 2 * pad)) / W
            uv[:, 1] = (pad + np.clip(uv[:, 1], 0, 1) * (H - 2 * pad)) / H
            out.append({**p, "UV": uv, "material": one_i})
        else:
            out.append(p)
    w = glbedit.write(src, dst, out, materials=new_mats)
    return {"sheet_px": [W, H], "columns": {str(m): {"x": cols[m][0], "width": cols[m][1],
                                                     "share": round(cols[m][1] / W, 3)} for m in used},
            "materials_put_together": len(used), "file": w}


def json_copy(o):
    import json
    return json.loads(json.dumps(o))
