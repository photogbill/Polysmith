"""R3, hair.flow: the direction hair runs in six pictures of it.

The views (fixed; saved with their cameras): front, left, back, right and two from above (front and back, 60 degrees
up), orthographic, 1024 pixels, framed on the hair. Each picture is the whole likeness target drawn unlit, and only the
pixels that show the hair piece count, so the face and shoulders in front of hair hide it as they should.

The direction in each picture is found with a structure tensor (Bigün and Granlund 1987): the picture's gradients, their
outer products smoothed by a Gaussian; the hair runs along the eigenvector of the smaller eigenvalue (square to the
gradient), and the coherence ((l1 - l2) / (l1 + l2)) says how sure that is. Smoothing is normalised by the hair mask, so
the background never bends the directions at the hair's edge.

Two sources are scored:
  colour   the target's own painted colour (always)
  edit     the same view repainted by the picture.edit ability as "strands made clear" (FLUX.2 [klein] 4B on a ComfyUI;
           only when asked: it is six jobs on the card)
Score of a source on a view: its mean coherence over the hair, times how well it agrees with the other source where both
are sure (|cos 2(a - b)|, 1 when the two run the same way). The better one per view goes on to hair.field; both are kept.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from ..head import render
from . import common as C

VIEWS = [("front", 0.0, 0.0), ("left", 90.0, 0.0), ("back", 180.0, 0.0), ("right", -90.0, 0.0),
         ("top_front", 0.0, 60.0), ("top_back", 180.0, 60.0)]
SIZE = 1024
SIGMA_D = 1.0          # pixels: smoothing before the gradient
SIGMA_I = 3.0          # pixels: the window the tensor is averaged over (about a 19-pixel kernel at 1024)
EDIT_WORDS = ("The same picture, exactly the same view, framing and size: redraw only the hair as a clean grey-scale "
              "drawing of its individual strands, each strand a thin dark line on a light ground, following exactly the "
              "direction the hair runs; no shading, no colour, the face and body plain white.")


def camera(name: str, az: float, el: float, c, r: float, size: int = SIZE) -> dict:
    a, e = math.radians(az), math.radians(el)
    d = np.array([math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e)])
    c = np.asarray(c, float)
    return {"name": name, "kind": "ortho", "eye": (c + d * r * 4).tolist(), "target": c.tolist(), "up": [0, 1, 0],
            "ortho_size": 2 * r, "size": int(size)}


def cameras_for(Ph: np.ndarray, size: int = SIZE) -> list[dict]:
    lo, hi = Ph.min(0), Ph.max(0)
    c = (lo + hi) / 2
    r = float(np.linalg.norm(hi - lo)) / 2 * 1.02
    return [camera(n, az, el, c, r, size) for n, az, el in VIEWS]


def structure_tensor(gray: np.ndarray, mask: np.ndarray, sd: float = SIGMA_D, si: float = SIGMA_I):
    """(angle of the hair in picture space, radians: x right, y down; coherence 0..1; strength) per pixel."""
    g = gray.astype(np.float64)
    m = mask.astype(np.float64)
    # fill outside the hair with the hair's own blurred value, so the hair's edge is not a gradient
    mb = ndimage.gaussian_filter(m, 4.0)
    gb = ndimage.gaussian_filter(g * m, 4.0) / np.maximum(mb, 1e-6)
    g = np.where(mask, g, gb)
    g = ndimage.gaussian_filter(g, sd)
    gx = ndimage.sobel(g, 1) / 8.0
    gy = ndimage.sobel(g, 0) / 8.0
    w = ndimage.gaussian_filter(m, si)
    J11 = ndimage.gaussian_filter(gx * gx * m, si) / np.maximum(w, 1e-6)
    J12 = ndimage.gaussian_filter(gx * gy * m, si) / np.maximum(w, 1e-6)
    J22 = ndimage.gaussian_filter(gy * gy * m, si) / np.maximum(w, 1e-6)
    tr = J11 + J22
    diff = np.sqrt((J11 - J22) ** 2 + 4 * J12 ** 2)
    coh = np.where(tr > 1e-9, diff / np.maximum(tr, 1e-12), 0.0)
    ang_grad = 0.5 * np.arctan2(2 * J12, J11 - J22)
    ang = ang_grad + np.pi / 2                       # the hair runs square to the gradient
    return ang, np.clip(coh, 0, 1), tr


def orientation_picture(base: np.ndarray, ang: np.ndarray, coh: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """The direction as a hue (doubled angle: a direction and its opposite share a colour), its sureness as brightness,
    over a darkened render."""
    h = ((ang % np.pi) / np.pi)
    s = np.ones_like(h)
    v = 0.25 + 0.75 * coh
    i = np.floor(h * 6).astype(int) % 6
    f = h * 6 - np.floor(h * 6)
    p, q, t = v * (1 - s), v * (1 - f * s), v * (1 - (1 - f) * s)
    rgb = np.choose(i[..., None] * np.ones(3, int), [np.stack(x, -1) for x in
                    ((v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q))])
    out = base.astype(float) * 0.35
    out[mask] = rgb[mask] * 255
    return np.clip(out, 0, 255).astype(np.uint8)


def view_pictures(S: dict, hair_faces: np.ndarray, cams: list[dict]) -> list[dict]:
    """The whole target unlit from each camera, which pixels show the hair piece, and each pixel's triangle."""
    tex = [np.asarray(x) if x is not None else None for x in S["textures"]]
    keep = np.zeros(len(S["F"]), bool)
    keep[hair_faces] = True
    out = []
    for cam in cams:
        r = render.render(S["P"], S["F"], cam, S["UV"], tex, S["face_material"], shade=0.0)
        fa = r["face_at"]
        mask = (fa >= 0) & keep[np.clip(fa, 0, None)]
        out.append({"camera": cam, "rgb": r["rgb"], "face_at": fa, "mask": mask})
    return out


def gray_of(rgb: np.ndarray) -> np.ndarray:
    a = rgb.astype(np.float64)
    return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]


def score(ang_a, coh_a, ang_b, coh_b, mask) -> dict:
    sure = mask & (coh_a > 0.2) & (coh_b > 0.2)
    agree = float(np.abs(np.cos(2 * (ang_a - ang_b)))[sure].mean()) if sure.any() else None
    return {"coherence_a": round(float(coh_a[mask].mean()), 4) if mask.any() else 0.0,
            "coherence_b": round(float(coh_b[mask].mean()), 4) if mask.any() else 0.0,
            "agreement": None if agree is None else round(agree, 4)}


def edit_view(conn: dict, pol, rgb: np.ndarray, mask: np.ndarray, out_dir: Path, name: str, rec_id: str, seed: int,
              wait: bool) -> np.ndarray:
    """One view repainted as 'strands made clear' on the picture.edit ability. Returns the picture (gray, the view's size)."""
    import time
    from ..comfy import flux2_graph as fg
    from ..comfy.api import Comfy, OutOfMemory
    from .. import store
    c = Comfy(conn)
    src = rgb.copy()
    src[~mask] = 255
    vin = out_dir / f"{name}_edit_in.png"
    Image.fromarray(src).save(vin)
    up = c.upload_image(vin)
    prefix = f"polysmith/hair_flow_{rec_id}_{name}_{int(time.time())}"
    g = fg.edit([up], EDIT_WORDS, seed, 1024, 1024, prefix, denoise=0.75)
    t0 = time.time()
    try:
        entry = pol.run(g, f"hair.flow {rec_id} {name}", timeout_sec=1800, heavy=False)
    except OutOfMemory as e:
        raise store.StoreError(f"out of memory on the {name} view: not retried ({str(e)[:300]})")
    outp = c.collect(entry, prefix, (".png",), Path(conn["output_folder"]) if conn.get("output_folder") else None, t0 - 5,
                     out_dir / f"{name}_edit_out.png")
    im = Image.open(outp).convert("L").resize((rgb.shape[1], rgb.shape[0]), Image.LANCZOS)
    return np.asarray(im, np.float64)


def outline_kept(gray_edit: np.ndarray, mask: np.ndarray) -> float:
    """How much of the edit's drawn hair (darker than its own light ground) lies on the hair: a reframed edit is refused."""
    ground = np.percentile(gray_edit, 95)
    drawn = gray_edit < ground - 25
    if not drawn.any():
        return 0.0
    return float((drawn & ndimage.binary_dilation(mask, iterations=6)).sum() / drawn.sum())
