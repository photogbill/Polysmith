"""Polysmith's own textured renderer (numpy, on the processor): the pictures the face landmarks are found in, and the map
of which triangle each pixel shows, so a point found in a picture is cast back onto the surface exactly.

It uses the same camera as Blender and the gate (geom/cameras.py) and RPG_Forge's rasterizer (geom/raster.py).

    render(P, F, cam, uv, textures, face_tex, shade)  -> {"rgb", "face_at", "depth", "scr"}
    surface_point(P, F, scr, face_at, x, y)          -> the 3D point under a sub-pixel position, or None
"""
from __future__ import annotations

import numpy as np

from ..geom import cameras, raster


def _bary(scr: np.ndarray, F: np.ndarray, fi: np.ndarray, X: np.ndarray, Y: np.ndarray) -> np.ndarray:
    A, B, C = scr[F[fi, 0]], scr[F[fi, 1]], scr[F[fi, 2]]
    d = (B[:, 1] - C[:, 1]) * (A[:, 0] - C[:, 0]) + (C[:, 0] - B[:, 0]) * (A[:, 1] - C[:, 1])
    d = np.where(np.abs(d) > 1e-12, d, 1e-12)
    w0 = ((B[:, 1] - C[:, 1]) * (X - C[:, 0]) + (C[:, 0] - B[:, 0]) * (Y - C[:, 1])) / d
    w1 = ((C[:, 1] - A[:, 1]) * (X - C[:, 0]) + (A[:, 0] - C[:, 0]) * (Y - C[:, 1])) / d
    return np.stack([w0, w1, 1.0 - w0 - w1], 1)


def sample(img: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Bilinear colour at texture positions u, v (0..1, v down as glTF stores it)."""
    h, w = img.shape[:2]
    x = np.clip(u * w - 0.5, 0, w - 1.001)
    y = np.clip(v * h - 0.5, 0, h - 1.001)
    x0, y0 = x.astype(np.int64), y.astype(np.int64)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]
    im = img.astype(np.float64)
    if im.ndim == 2:
        im = im[..., None]
    return (im[y0, x0] * (1 - fx) * (1 - fy) + im[y0, x0 + 1] * fx * (1 - fy)
            + im[y0 + 1, x0] * (1 - fx) * fy + im[y0 + 1, x0 + 1] * fx * fy)


def render(P: np.ndarray, F: np.ndarray, cam: dict, uv: np.ndarray | None = None, textures: list | None = None,
           face_tex: np.ndarray | None = None, colours: np.ndarray | None = None, shade: float = 0.0,
           background=(200, 200, 200)) -> dict:
    """A picture of the mesh from cam. Colour: each face's texture (face_tex indexes `textures`, -1 = none) sampled at
    the per-vertex uv, else the face's flat colour (`colours`, (m,3)), else grey. shade 0 is unlit (the texture as
    painted, best for finding landmarks in a generated model whose light is painted in); shade 1 is lit from the camera."""
    size = int(cam["size"])
    scr = cameras.project(P, cam)
    face_at, depth = cameras.id_buffer(P, F, cam)
    rgb = np.empty((size, size, 3), np.float64)
    rgb[:] = background
    ys, xs = np.nonzero(face_at >= 0)
    fi = face_at[ys, xs]
    w = _bary(scr, F, fi, xs + 0.5, ys + 0.5)
    col = np.full((len(fi), 3), 170.0)
    if colours is not None:
        col = np.asarray(colours, np.float64)[fi]
    if uv is not None and textures:
        ft = face_tex if face_tex is not None else np.zeros(len(F), np.int64)
        U = (w[:, :1] * uv[F[fi, 0]] + w[:, 1:2] * uv[F[fi, 1]] + w[:, 2:3] * uv[F[fi, 2]])
        for k, tex in enumerate(textures):
            if tex is None:
                continue
            sel = ft[fi] == k
            if sel.any():
                c = sample(np.asarray(tex), U[sel, 0], U[sel, 1])
                col[sel] = c[:, :3] if c.shape[1] >= 3 else np.repeat(c, 3, 1)
    if shade > 0:
        n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        _, _, fwd = cameras.basis(cam)
        lam = np.clip(-(n[fi] @ fwd), 0, 1)
        col = col * ((1 - shade) + shade * (0.25 + 0.75 * lam))[:, None]
    rgb[ys, xs] = col
    return {"rgb": np.clip(np.round(rgb), 0, 255).astype(np.uint8), "face_at": face_at, "depth": depth, "scr": scr}


def surface_point(P: np.ndarray, F: np.ndarray, scr: np.ndarray, face_at: np.ndarray, x: float, y: float):
    """The 3D point on the surface under picture position (x, y) (pixels, top-left origin), using the triangle the pixel
    shows; (point, face) or (None, -1) where the picture shows nothing there."""
    size = face_at.shape[0]
    ix, iy = int(np.clip(np.floor(x), 0, size - 1)), int(np.clip(np.floor(y), 0, size - 1))
    f = int(face_at[iy, ix])
    if f < 0:                                  # a point on the outline: the nearest pixel that shows the surface
        r = 2
        win = face_at[max(0, iy - r): iy + r + 1, max(0, ix - r): ix + r + 1]
        ok = np.argwhere(win >= 0)
        if not len(ok):
            return None, -1
        dy, dx = ok[np.argmin(((ok - [min(r, iy), min(r, ix)]) ** 2).sum(1))]
        f = int(win[dy, dx])
    w = _bary(scr, F, np.array([f]), np.array([x]), np.array([y]))[0]
    w = np.clip(w, 0, None)
    w = w / max(w.sum(), 1e-12)
    return w @ P[F[f]], f


def facing(P: np.ndarray, F: np.ndarray, cam: dict) -> np.ndarray:
    """Each face's normal against the direction to the camera (1 square on, 0 edge-on, below 0 facing away)."""
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    _, _, fwd = cameras.basis(cam)
    return -(n @ fwd)
