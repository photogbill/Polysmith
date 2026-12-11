"""Views of a model's own colour, and pictures painted over those views baked back onto its texture (Phase 5: O15
mesh.delight and O16 mesh.repaint). numpy only; the painting itself is a picture-editing model on a ComfyUI.

    albedo_views(S, names, size)     the model's colour map seen from each named side (orthographic, no light at all),
                                     on a plain grey ground, with which triangle and where in it each pixel shows
    bake_back(S, views, pictures)    each texel of the model's own texture looks for itself in every view that sees it
                                     (the same triangle there, or the same depth) and takes the painted colour there,
                                     weighted by how squarely that view faces it (cosine to the power `power`), so the
                                     views blend at their edges instead of disagreeing at a seam; texels no view saw keep
                                     their colour. A painted view whose outline has moved away from the model's (the
                                     picture model reframed it) is refused and said, never smeared onto the model.

Plan section 4: "views can disagree: on a whole model, bake the views together and blend by facing".
"""
from __future__ import annotations

import numpy as np
from PIL import Image

from . import cameras
from .bake import sample, texel_map

DEFAULT_VIEWS = ["front", "back", "left", "right", "top", "three_quarter"]
GROUND = (0, 177, 64)                 # chroma-key green: no material is mistaken for it
OUTLINE_MIN = 0.90                    # a painted view's outline must cover the model's own this well to be used
SHIFT_MAX = 0.02                      # ... and must not have moved by more than this share of the picture


def _float(img, mode="RGBA") -> np.ndarray:
    return np.asarray(img.convert(mode), np.float32) / 255.0


def albedo_views(S, names: list[str] | None = None, size: int = 1024) -> list[dict]:
    mats = S.maps()
    if len(mats) != 1:
        raise ValueError("one material, on one sheet, first (mesh.uv)")
    d = mats[min(mats)]
    col = d.get("baseColorTexture")
    if col is None:
        raise ValueError("the model has no colour map")
    C = _float(col)
    lo, hi = S.P.min(0), S.P.max(0)
    out = []
    for name in names or DEFAULT_VIEWS:
        cam = cameras.named(name, lo, hi, size)
        face, depth = cameras.id_buffer(S.P, S.F, cam)
        fa = face.ravel()
        pix = np.nonzero(fa >= 0)[0]
        f = fa[pix]
        scr = cameras.project(S.P, cam)
        X, Y = (pix % size) + 0.5, (pix // size) + 0.5
        A, B, Cc = scr[S.F[f, 0]], scr[S.F[f, 1]], scr[S.F[f, 2]]
        den = (B[:, 1] - Cc[:, 1]) * (A[:, 0] - Cc[:, 0]) + (Cc[:, 0] - B[:, 0]) * (A[:, 1] - Cc[:, 1])
        den = np.where(np.abs(den) > 1e-12, den, 1.0)
        w0 = ((B[:, 1] - Cc[:, 1]) * (X - Cc[:, 0]) + (Cc[:, 0] - B[:, 0]) * (Y - Cc[:, 1])) / den
        w1 = ((Cc[:, 1] - A[:, 1]) * (X - Cc[:, 0]) + (A[:, 0] - Cc[:, 0]) * (Y - Cc[:, 1])) / den
        w = np.clip(np.c_[w0, w1, 1 - w0 - w1], 0, 1)
        uv = (S.UV[S.F[f, 0]] * w[:, :1] + S.UV[S.F[f, 1]] * w[:, 1:2] + S.UV[S.F[f, 2]] * w[:, 2:3])
        rgb = np.tile(np.asarray(GROUND, np.float32) / 255, (size * size, 1))
        rgb[pix] = sample(C, uv)[:, :3]
        img = Image.fromarray((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8).reshape(size, size, 3), "RGB")
        out.append({"name": name, "camera": cam, "face": face, "depth": depth, "mask": face >= 0, "picture": img,
                    "size": size})
    return out


def outline_of(picture, size: int, tol: float = 60.0) -> np.ndarray:
    """Where a painted view is not the plain ground (its outline)."""
    a = np.asarray(picture.convert("RGB").resize((size, size), Image.LANCZOS), np.float32)
    return np.linalg.norm(a - np.asarray(GROUND, np.float32), axis=2) > tol


def shift_of(a_img, b_img, size: int = 256) -> float:
    """How far b has moved against a (phase correlation of their brightness), as a share of the picture."""
    A = np.asarray(a_img.convert("L").resize((size, size), Image.BILINEAR), np.float64)
    B = np.asarray(b_img.convert("L").resize((size, size), Image.BILINEAR), np.float64)
    A, B = A - A.mean(), B - B.mean()
    R = np.fft.fft2(A) * np.conj(np.fft.fft2(B))
    r = np.abs(np.fft.ifft2(R / np.maximum(np.abs(R), 1e-12)))
    y, x = np.unravel_index(int(np.argmax(r)), r.shape)
    y = y - size if y > size // 2 else y
    x = x - size if x > size // 2 else x
    return float(np.hypot(x, y)) / size


def bake_back(S, views: list[dict], pictures: list, power: float = 4.0, keep_mean: bool = True) -> dict:
    """The colour map again, with each painted view baked in. `keep_mean`: each painted view's colour is moved to the
    original view's mean colour over the model first (a light-removing edit then changes the light, not the hue)."""
    mats = S.maps()
    d = mats[min(mats)]
    col = d["baseColorTexture"]
    size = col.size[0]
    face_at, W = texel_map(S.UV, S.F, size)
    fa = face_at.ravel()
    pix = np.nonzero(fa >= 0)[0]
    f = fa[pix]
    w = W.reshape(-1, 3)[pix].astype(np.float64)
    interp = lambda A: (A[S.F[f, 0]] * w[:, :1] + A[S.F[f, 1]] * w[:, 1:2] + A[S.F[f, 2]] * w[:, 2:3])  # noqa: E731
    pos = interp(S.P)
    nrm = interp(S.N)
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-12)
    diag = float(np.linalg.norm(S.P.max(0) - S.P.min(0))) or 1.0
    acc = np.zeros((len(pix), 3))
    wsum = np.zeros(len(pix))
    report = []
    for v, pic in zip(views, pictures):
        size_v = v["size"]
        if pic is None:
            report.append({"view": v["name"], "used": False, "why": "no painted picture"})
            continue
        out = outline_of(pic, size_v)
        iou = float((out & v["mask"]).sum()) / max(int((out | v["mask"]).sum()), 1)
        moved = shift_of(v["picture"], pic)
        if iou < OUTLINE_MIN or moved > SHIFT_MAX:
            report.append({"view": v["name"], "used": False, "outline_iou": round(iou, 3), "moved": round(moved, 4),
                           "why": f"the painted view's outline matches the model's {iou:.2f} and has moved {moved * 100:.1f}% "
                                  "of the picture: it was reframed, so it is not used"})
            continue
        P2 = _float(pic.resize((size_v, size_v), Image.LANCZOS), "RGB")
        if keep_mean:
            orig = _float(v["picture"], "RGB")
            m = v["mask"]
            P2 = np.clip(P2 + (orig[m].mean(0) - P2[m].mean(0)), 0, 1)
        scr = cameras.project(pos, v["camera"])
        px, py = scr[:, 0], scr[:, 1]
        inside = (px >= 0) & (px < size_v) & (py >= 0) & (py < size_v)
        ix = np.clip(px.astype(np.int64), 0, size_v - 1)
        iy = np.clip(py.astype(np.int64), 0, size_v - 1)
        seen_face = v["face"][iy, ix]
        seen_depth = v["depth"][iy, ix]
        vis = inside & ((seen_face == f) | (np.abs(seen_depth - scr[:, 2]) < 0.003 * diag))
        _r, _u, fwd = cameras.basis(v["camera"])
        facing = np.clip(-(nrm @ fwd), 0, 1) ** power
        wt = np.where(vis, facing, 0.0)
        c = sample(P2, np.c_[px / size_v, py / size_v])
        acc += c * wt[:, None]
        wsum += wt
        report.append({"view": v["name"], "used": True, "outline_iou": round(iou, 3), "moved": round(moved, 4),
                       "texels_seen": int(vis.sum())})
    C = _float(col)
    flat = C.reshape(-1, 4).copy()
    seen = wsum > 0.02
    flat[pix[seen], :3] = (acc[seen] / wsum[seen, None]).astype(np.float32)
    newcol = Image.fromarray((np.clip(flat.reshape(C.shape), 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA")
    if col.mode != "RGBA":
        newcol = newcol.convert(col.mode)
    return {"picture": newcol, "views": report, "texels": int(len(pix)), "texels_painted": int(seen.sum()),
            "share_painted": round(float(seen.sum()) / max(len(pix), 1), 4)}
