"""Cameras that Blender, the gate and the numpy renderer all read the same way, so a mark drawn on a Blender picture lands
on the triangles the numpy renderer sees under that pixel.

Everything is in glTF space: metres, Y up, the model's front facing +Z. A camera is a plain dict:

    {"name": "front", "kind": "ortho" | "persp", "eye": [x, y, z], "target": [x, y, z], "up": [0, 1, 0],
     "ortho_size": 1.2,          # ortho: the width (and height: pictures are square) the picture covers, in metres
     "fov_deg": 35.0,            # persp: the full field of view across the picture
     "size": 768}                # pixels, square

Pixel (0, 0) is the top-left corner of the picture; pixel centres are at +0.5. `project` gives each point's pixel x,
pixel y and its depth along the view (metres, larger = further), in the form `raster.rasterize` takes.

The named views are fixed (section 9.1 of the plan: one fixed set of cameras per test set): six sides, a three-quarter
view from the front-left and a little above, each orthographic and framed on the model's bounds with the same margin.
"left" is the model's own left side (+X for a model facing +Z), so a camera named "left" stands at +X.
"""
from __future__ import annotations

import math

import numpy as np

MARGIN = 1.10                      # the framed bounds fill 1/1.10 of the picture
DEFAULT_SIZE = 768

# view name -> (direction from the model's centre to the camera, the camera's up)
VIEWS = {
    "front": ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0)),
    "back": ((0.0, 0.0, -1.0), (0.0, 1.0, 0.0)),
    "left": ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    "right": ((-1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    "top": ((0.0, 1.0, 0.0), (0.0, 0.0, -1.0)),
    "bottom": ((0.0, -1.0, 0.0), (0.0, 0.0, 1.0)),
    "three_quarter": ((math.sin(math.radians(45)) * math.cos(math.radians(20)), math.sin(math.radians(20)),
                       math.cos(math.radians(45)) * math.cos(math.radians(20))), (0.0, 1.0, 0.0)),
}
SIX_SIDES = ["front", "back", "left", "right", "top", "bottom"]
MARK_VIEWS = SIX_SIDES + ["three_quarter"]
ALIASES = {"side": "left", "three-quarter": "three_quarter", "3/4": "three_quarter", "threequarter": "three_quarter"}


def _unit(v) -> np.ndarray:
    v = np.asarray(v, dtype=np.float64)
    n = float(np.linalg.norm(v))
    return v / n if n > 0 else v


def basis(cam: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(right, up, forward) unit vectors in glTF space; forward points from the eye at the target."""
    eye, tgt = np.asarray(cam["eye"], float), np.asarray(cam["target"], float)
    fwd = _unit(tgt - eye)
    right = _unit(np.cross(fwd, np.asarray(cam.get("up") or [0, 1, 0], float)))
    up = np.cross(right, fwd)
    return right, up, fwd


def named(view: str, lo, hi, size: int = DEFAULT_SIZE) -> dict:
    """A named view framed on the bounds lo..hi (glTF space)."""
    v = ALIASES.get(view, view)
    if v not in VIEWS:
        raise ValueError(f"no view {view!r}; the views are {', '.join(VIEWS)}")
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    c = (lo + hi) / 2
    radius = max(float(np.linalg.norm(hi - lo)) / 2, 1e-6)
    d, up = VIEWS[v]
    eye = c + _unit(d) * radius * 3.0
    cam = {"name": v, "kind": "ortho", "eye": eye.tolist(), "target": c.tolist(), "up": list(up), "size": int(size)}
    right, upv, _ = basis(cam)
    corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    rel = corners - c
    span = max(float(np.abs(rel @ right).max()), float(np.abs(rel @ upv).max()), 1e-6) * 2
    cam["ortho_size"] = span * MARGIN
    return cam


def project(P: np.ndarray, cam: dict) -> np.ndarray:
    """(N, 3): pixel x, pixel y (down), depth in metres along the view."""
    P = np.asarray(P, dtype=np.float64)
    size = int(cam["size"])
    right, up, fwd = basis(cam)
    rel = P - np.asarray(cam["eye"], float)
    x, y, z = rel @ right, rel @ up, rel @ fwd
    if cam.get("kind", "ortho") == "ortho":
        s = float(cam["ortho_size"])
        px = (x / s + 0.5) * size
        py = (0.5 - y / s) * size
    else:
        f = 1.0 / math.tan(math.radians(float(cam["fov_deg"])) / 2)
        zz = np.maximum(z, 1e-9)
        px = (x / zz * f * 0.5 + 0.5) * size
        py = (0.5 - y / zz * f * 0.5) * size
    return np.stack([px, py, z], 1)


def pixel_ray(cam: dict, px: float, py: float) -> tuple[np.ndarray, np.ndarray]:
    """The ray (origin, direction) through a pixel position (pixel units, top-left origin)."""
    size = float(cam["size"])
    right, up, fwd = basis(cam)
    eye = np.asarray(cam["eye"], float)
    if cam.get("kind", "ortho") == "ortho":
        s = float(cam["ortho_size"])
        o = eye + right * ((px / size) - 0.5) * s + up * (0.5 - (py / size)) * s
        return o, fwd
    f = 1.0 / math.tan(math.radians(float(cam["fov_deg"])) / 2)
    d = fwd + right * ((px / size) - 0.5) * 2 / f + up * (0.5 - (py / size)) * 2 / f
    return eye, _unit(d)


def id_buffer(P: np.ndarray, F: np.ndarray, cam: dict) -> tuple[np.ndarray, np.ndarray]:
    """(face index per pixel, -1 where nothing; depth per pixel): which triangle each pixel of the picture shows."""
    from . import raster
    scr = project(P, cam)
    front = scr[:, 2] > 0
    keep = front[F].all(1) if cam.get("kind") == "persp" else np.ones(len(F), bool)
    idx = np.nonzero(keep)[0]
    mask, depth, _c, face_at = raster.rasterize(scr, F[idx], int(cam["size"]))
    out = np.where(face_at >= 0, idx[np.clip(face_at, 0, None)], -1)
    return out.astype(np.int64), depth


def to_blender(cam: dict) -> dict:
    """The same camera in Blender's space (Z up: x, -z, y) as location, a 3x3 rotation (columns: the camera's local X, Y,
    Z) and its lens settings. Blender's camera looks down its local -Z with local +Y up."""
    def conv(v):
        return [float(v[0]), -float(v[2]), float(v[1])]
    right, up, fwd = basis(cam)
    R = np.array([conv(right), conv(up), conv(-fwd)]).T
    out = {"location": conv(cam["eye"]), "rotation": R.tolist(), "kind": cam.get("kind", "ortho"), "size": int(cam["size"])}
    if out["kind"] == "ortho":
        out["ortho_scale"] = float(cam["ortho_size"])
    else:
        out["fov_rad"] = math.radians(float(cam["fov_deg"]))
    return out
