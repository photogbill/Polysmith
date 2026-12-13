"""Check pictures for the hair stages, drawn by Polysmith's own renderer (no Blender): what each stage did, side by side,
from the same fixed views, so a look can say where a fault is.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image

from ..head import render

VIEWS = (("front", 0, 0), ("left", 90, 0), ("back", 180, 0), ("right", -90, 0), ("top_front", 0, 60), ("top_back", 180, 60))


def cam(az: float, el: float, c, r: float, size: int) -> dict:
    a, e = math.radians(az), math.radians(el)
    d = np.array([math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e)])
    up = [0, 1, 0] if abs(el) < 80 else [0, 0, -1]
    c = np.asarray(c, float)
    return {"name": f"az{az:+.0f}_el{el:+.0f}", "kind": "ortho", "eye": (c + d * r * 4).tolist(), "target": c.tolist(),
            "up": up, "ortho_size": 2 * r, "size": int(size)}


def frame(P: np.ndarray) -> tuple[np.ndarray, float]:
    lo, hi = P.min(0), P.max(0)
    return (lo + hi) / 2, float(np.ptp(P, 0).max()) * 0.56


def grid(ims: list[np.ndarray], cols: int = 3) -> Image.Image:
    rows = [np.hstack(ims[i:i + cols]) for i in range(0, len(ims), cols)]
    w = max(r.shape[1] for r in rows)
    rows = [np.pad(r, ((0, 0), (0, w - r.shape[1]), (0, 0)), constant_values=200) for r in rows]
    return Image.fromarray(np.vstack(rows))


def split_pictures(S: dict, r: dict, d: Path, size: int = 384) -> list[Path]:
    """The target with the hair piece tinted, from six views; and the hair piece alone, textured."""
    P, F = S["P"], S["F"]
    c, rad = frame(P)
    tex = [np.asarray(x) if x is not None else None for x in S["textures"]]
    keep = np.zeros(len(F), bool)
    keep[r["src_faces"]] = True
    ims_a, ims_b = [], []
    for _n, az, el in VIEWS:
        cm = cam(az, el, c, rad, size)
        a = render.render(P, F, cm, S["UV"], tex, S["face_material"])
        rgb = a["rgb"].astype(float)
        fa = a["face_at"]
        hit = (fa >= 0)
        tint = hit & keep[np.clip(fa, 0, None)]
        rgb[tint] = rgb[tint] * 0.45 + np.array([255, 60, 40]) * 0.55
        ims_a.append(np.clip(rgb, 0, 255).astype(np.uint8))
        b = render.render(r["P"], r["F"], cm, r["UV"], [tex[0]], np.zeros(len(r["F"]), np.int64), shade=0.4)
        ims_b.append(b["rgb"])
    out = []
    for name, ims in (("split_on_target", ims_a), ("split_alone", ims_b)):
        p = d / f"{name}.png"
        grid(ims).save(p)
        out.append(p)
    return out


def mesh_pictures(P, F, d: Path, name: str, colours=None, uv=None, tex=None, size: int = 384, shade: float = 0.6,
                  frame_on=None) -> Path:
    c, rad = frame(P if frame_on is None else frame_on)
    ims = []
    for _n, az, el in VIEWS:
        cm = cam(az, el, c, rad, size)
        if uv is not None and tex is not None:
            ims.append(render.render(P, F, cm, uv, [np.asarray(tex)], np.zeros(len(F), np.int64), shade=shade)["rgb"])
        else:
            ims.append(render.render(P, F, cm, colours=colours, shade=shade)["rgb"])
    p = d / f"{name}.png"
    grid(ims).save(p)
    return p
