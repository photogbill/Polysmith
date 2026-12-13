"""Quick pictures of a person on the processor (Polysmith's own renderer), for a stage's own report and for the tests.

The game engine is the judge (the gate); these pictures only let a stage show what it did without starting Blender or
the engine: a hand close-up at rest and in a pose, a whole body from the front.

    shot(P, F, UV, textures, face_tex, target, view_dir, width_m, size)  -> uint8 RGB
    sheet(pictures, labels)                                              -> one picture, side by side
"""
from __future__ import annotations

import numpy as np

from ..geom import cameras
from ..head import render as hr


def camera(target, view_dir, width_m: float, size: int = 640, up=(0, 1, 0)) -> dict:
    d = np.asarray(view_dir, float)
    d /= np.linalg.norm(d)
    t = np.asarray(target, float)
    upv = np.asarray(up, float)
    if abs(float(np.dot(d, upv))) > 0.95:
        upv = np.array([0, 0, -1.0]) if d[1] > 0 else np.array([0, 0, 1.0])
    return {"name": "p4", "kind": "ortho", "eye": (t + d * 3.0).tolist(), "target": t.tolist(), "up": upv.tolist(),
            "ortho_size": float(width_m), "size": int(size)}


def shot(P, F, UV=None, textures=None, face_tex=None, target=None, view_dir=(0, 0, 1), width_m: float = 0.3,
         size: int = 640, shade: float = 0.85, colours=None) -> np.ndarray:
    target = np.asarray(P, float).mean(0) if target is None else target
    cam = camera(target, view_dir, width_m, size)
    r = hr.render(np.asarray(P, float), np.asarray(F), cam, uv=UV, textures=textures, face_tex=face_tex,
                  colours=colours, shade=shade, background=(214, 214, 214))
    return r["rgb"]


def sheet(pics: list, labels: list | None = None) -> np.ndarray:
    from PIL import Image, ImageDraw
    h = max(p.shape[0] for p in pics)
    out = Image.new("RGB", (sum(p.shape[1] for p in pics), h + (18 if labels else 0)), (240, 240, 240))
    x = 0
    dr = ImageDraw.Draw(out)
    for k, p in enumerate(pics):
        out.paste(Image.fromarray(p), (x, 18 if labels else 0))
        if labels:
            dr.text((x + 6, 3), str(labels[k]), fill=(20, 20, 20))
        x += p.shape[1]
    return np.asarray(out)


def textures_of(s) -> tuple[list, np.ndarray]:
    """Every material's base colour as an array, and each face's index into that list (Skinned bodies)."""
    mats = s.g.j.get("materials", [])
    tex = []
    for m in mats:
        try:
            im = s.g.texture_image(m, "baseColorTexture")
            tex.append(None if im is None else np.asarray(im.convert("RGB")))
        except Exception:  # noqa: BLE001
            tex.append(None)
    ft = np.asarray(s.face_material, np.int64)
    return tex, ft
