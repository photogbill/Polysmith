"""head.bake (stage H5): the head's colour and fine relief on the template's own UVs.

The template's UVs give each material its own unit tile (the face in tile 0, the back of the head in tile 1, ...). The
skin's two tiles go onto one sheet three units wide and two high: the face's tile fills the left two thirds at full
size, the back of the head's the right third at half size (it is mostly under hair). The other parts keep their own
plain materials.

Colour: the portrait (with its light taken out, mesh.delight) is projected onto every texel the portrait sees squarely,
weighted by how squarely each bit of surface faces the portrait's camera and feathered to nothing by 60 degrees off
(RPG_Forge's face_paint rule); the portrait's camera is found from its own landmarks and the head's. Where the portrait
cannot see, the colour comes from the likeness target's texture at the nearest point of its surface.

Relief: how far the target's surface stands above or below the head's along the head's normal, in the face only (not
the lid rims or lips, not under hair), kept to its fine part (the broad shape is the mesh itself) and turned into a
tangent-space normal map (OpenGL convention, green up, as glTF wants).

    atlas_uv(t, faces, uv)      the skin's tiles moved onto the sheet
    texel_map(t, P, W, H)       which face and where in it, for every texel of the sheet
    portrait_camera(...)        the portrait's camera from its landmarks
    bake(...)                   -> {"base", "normal", "weight", "numbers"}
"""
from __future__ import annotations

import math

import numpy as np
from scipy.spatial import cKDTree

from ..geom import raster
from . import landmarks as lmk
from . import render
from . import template as tm

SKIN_MATS = ("M_Face", "M_BackHead")
FULL_DEG, FEATHER_DEG = 35.0, 60.0           # RPG_Forge face_paint: full weight within 35 degrees, nothing past 60
DETAIL_CLIP_M = 0.0008                       # relief kept within 0.8 mm either way
DETAIL_STRENGTH = 0.3                        # a generated target's fine surface is mostly noise: a third of it (gate, first subject)
DETAIL_KEEP_SIGMA_PX = 18                    # the broad part (wider than this) is the mesh's own; only finer is kept


def sheet_size(tier: str) -> tuple[int, int]:
    """(width, height): the face's tile is height x height."""
    h = {"named": 1024, "principal": 2048, "film": 2048, "crowd": 512}.get(tier, 2048)
    return h * 3 // 2, h


def atlas_uv(uv_tile: np.ndarray) -> np.ndarray:
    """Template UVs (OBJ convention: v up, tile in u) -> the skin sheet (glTF convention: v down from the top-left)."""
    u, v = uv_tile[:, 0], uv_tile[:, 1]
    tile = np.floor(u)
    fu = u - tile
    out = np.empty_like(uv_tile)
    face = tile <= 0
    out[face, 0] = fu[face] * (2 / 3)
    out[face, 1] = 1 - v[face]
    out[~face, 0] = 2 / 3 + fu[~face] * (1 / 3)
    out[~face, 1] = (1 - v[~face]) * 0.5
    return out


def skin_faces(t: dict) -> np.ndarray:
    mats = np.asarray(t["materials"])[t["face_mat"]]
    part = tm.part_of_vertex(t)
    names = list(tm.ICT_PARTS)
    ok = np.isin(mats, SKIN_MATS) & np.isin(part[t["F"][:, 0]], [names.index("face"), names.index("head_neck")])
    return np.nonzero(ok)[0]


def texel_map(t: dict, W: int, H: int):
    """For every texel of the W x H sheet: the skin face it lies in (-1 none) and its barycentric weights."""
    fi = skin_faces(t)
    uvc = t["UV"][t["FT"][fi]].reshape(-1, 2)
    a = atlas_uv(uvc)
    S = max(W, H)
    scr = np.c_[a[:, 0] * W, a[:, 1] * H, np.zeros(len(a))]
    Fc = np.arange(len(a)).reshape(-1, 3)
    _, _, _, at = raster.rasterize(scr, Fc, S)
    at = at[:H, :W]
    ys, xs = np.nonzero(at >= 0)
    k = at[ys, xs]
    A, B, C = scr[Fc[k, 0]], scr[Fc[k, 1]], scr[Fc[k, 2]]
    X, Y = xs + 0.5, ys + 0.5
    d = (B[:, 1] - C[:, 1]) * (A[:, 0] - C[:, 0]) + (C[:, 0] - B[:, 0]) * (A[:, 1] - C[:, 1])
    d = np.where(np.abs(d) > 1e-12, d, 1e-12)
    w0 = ((B[:, 1] - C[:, 1]) * (X - C[:, 0]) + (C[:, 0] - B[:, 0]) * (Y - C[:, 1])) / d
    w1 = ((C[:, 1] - A[:, 1]) * (X - C[:, 0]) + (A[:, 0] - C[:, 0]) * (Y - C[:, 1])) / d
    w = np.clip(np.stack([w0, w1, 1 - w0 - w1], 1), 0, 1)
    w /= np.maximum(w.sum(1, keepdims=True), 1e-12)
    return {"ys": ys, "xs": xs, "face": fi[k], "w": w, "W": W, "H": H, "faces": fi}


def portrait_camera(pts3: np.ndarray, pts2: np.ndarray, use: np.ndarray, size_px: int) -> dict:
    """A scaled orthographic camera taking the head's landmarks onto the portrait's: px = s (right . X) + ox,
    py = -s (up . X) + oy. Returns it as a Polysmith camera covering a size_px square from the portrait's top-left,
    plus its residual in pixels."""
    X, x = pts3[use], pts2[use]
    A = np.c_[X, np.ones(len(X))]
    a, *_ = np.linalg.lstsq(A, x[:, 0], rcond=None)
    c, *_ = np.linalg.lstsq(A, x[:, 1], rcond=None)
    r, u = a[:3], -c[:3]
    s = (np.linalg.norm(r) + np.linalg.norm(u)) / 2
    U, _, Vt = np.linalg.svd(np.stack([r, u], 1), full_matrices=False)
    R2 = U @ Vt                                 # nearest pair of perpendicular unit axes
    right, up = R2[:, 0], R2[:, 1]
    fwd = np.cross(up, right)
    # the offsets with the axes fixed
    ox = float(np.mean(x[:, 0] - s * (X @ right)))
    oy = float(np.mean(x[:, 1] + s * (X @ up)))
    pred = np.c_[s * (X @ right) + ox, -s * (X @ up) + oy]
    res = np.linalg.norm(pred - x, axis=1)
    ortho = size_px / s
    # the camera's centre: the model point that lands on the picture's middle
    centre = right * ((size_px / 2 - ox) / s) + up * ((oy - size_px / 2) / s)
    depth_c = float(np.mean(X @ fwd))
    centre = centre + fwd * depth_c
    cam = {"name": "portrait", "kind": "ortho", "eye": (centre - fwd * 3.0).tolist(), "target": centre.tolist(),
           "up": up.tolist(), "ortho_size": float(ortho), "size": int(size_px)}
    return {"camera": cam, "residual_px_mean": float(res.mean()), "residual_px_p95": float(np.percentile(res, 95)),
            "scale_px_per_m": float(s)}


def _facing_weight(cosang):
    ang = np.degrees(np.arccos(np.clip(cosang, -1, 1)))
    t = np.clip((FEATHER_DEG - ang) / (FEATHER_DEG - FULL_DEG), 0, 1)
    return t * t * (3 - 2 * t)


def bake(t: dict, P: np.ndarray, tier: str, portrait: np.ndarray | None, pcam: dict | None, portrait_skin: np.ndarray | None,
         TP: np.ndarray, TF: np.ndarray, TUV: np.ndarray, ttex: list, tface_mat: np.ndarray, keep_shape: np.ndarray | None,
         hair_target: np.ndarray | None, say=None, chunk: int = 400000) -> dict:
    """Every texel of the skin sheet, a chunk at a time (a principal head's sheet has about 4.6 million)."""
    from ..geom import cameras
    say = say or (lambda m: None)
    W, H = sheet_size(tier)
    tx = texel_map(t, W, H)
    F = t["F"]
    N = tm.vertex_normals(P, F)
    n_all = len(tx["face"])
    say(f"head.bake: {n_all} texels on a {W} x {H} sheet")
    tree = cKDTree(TP[TF].mean(1))
    if portrait is not None and pcam is not None:
        cam = pcam["camera"]
        show = tm.faces_of(t, t["meshes"]["Head"] + t["meshes"]["Eye_L"] + t["meshes"]["Eye_R"])
        _, depth = cameras.id_buffer(P, F[show], cam)
        _, _, fwd = cameras.basis(cam)
        S = cam["size"]
        hgt, wid = portrait.shape[:2]
        head_size = float(np.ptp(P[t["skin"], 1]))
        # a soft gate over the portrait: its skin and face oval, feathered, and fading out near the picture's edges
        from scipy.ndimage import gaussian_filter, zoom
        q = 4
        gsrc = np.ones((hgt, wid), np.float32) if portrait_skin is None else \
            (portrait_skin["oval"] | portrait_skin["skin"]).astype(np.float32)
        small = gsrc[::q, ::q]
        small = gaussian_filter(small, 0.012 * max(hgt, wid) / q)
        gate = np.clip(zoom(small, (hgt / small.shape[0], wid / small.shape[1]), order=1)[:hgt, :wid] * 1.6, 0, 1)
        yy = np.minimum(np.arange(hgt), hgt - 1 - np.arange(hgt))[:, None]
        xx = np.minimum(np.arange(wid), wid - 1 - np.arange(wid))[None, :]
        gate = gate * np.clip(np.minimum(yy, xx) / (0.04 * max(hgt, wid)), 0, 1)
    fill_all = np.zeros((n_all, 3), np.float32)
    pc_all = np.zeros((n_all, 3), np.float32)
    weight = np.zeros(n_all, np.float32)
    height = np.zeros(n_all, np.float32)
    det_ok = np.ones(n_all, np.float32)
    for a in range(0, n_all, chunk):
        sl = slice(a, min(n_all, a + chunk))
        w = tx["w"][sl]
        fidx = tx["face"][sl]
        X = np.einsum("ij,ijk->ik", w, P[F[fidx]])
        Nx = np.einsum("ij,ijk->ik", w, N[F[fidx]])
        Nx /= np.maximum(np.linalg.norm(Nx, axis=1, keepdims=True), 1e-12)
        # the target: nearest triangle (by its middle), the point on its plane inside it, its colour there
        _, j = tree.query(X, k=1)
        A = TP[TF[j, 0]]
        v0, v1, v2 = TP[TF[j, 1]] - A, TP[TF[j, 2]] - A, X - A
        d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
        d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
        den = np.maximum(d00 * d11 - d01 * d01, 1e-18)
        bv = (d11 * d20 - d01 * d21) / den
        bw = (d00 * d21 - d01 * d20) / den
        bb = np.clip(np.stack([1 - bv - bw, bv, bw], 1), 0, 1)
        bb /= np.maximum(bb.sum(1, keepdims=True), 1e-12)
        Y = np.einsum("ij,ijk->ik", bb, TP[TF[j]])
        uvt = np.einsum("ij,ijk->ik", bb, TUV[TF[j]])
        fill = np.full((len(X), 3), 150.0)
        for k, img in enumerate(ttex):
            if img is None:
                continue
            sel = tface_mat[j] == k
            if sel.any():
                fill[sel] = render.sample(img, uvt[sel, 0], uvt[sel, 1])[:, :3]
        height[sl] = np.clip(((Y - X) * Nx).sum(1), -DETAIL_CLIP_M, DETAIL_CLIP_M)
        ok = np.ones(len(X))
        if keep_shape is not None:
            ok *= 1 - np.einsum("ij,ij->i", w, keep_shape[F[fidx]].astype(float))
        if hair_target is not None:
            ok *= ~hair_target[j]
        ok *= tx["xs"][sl] < (2 * W) // 3
        det_ok[sl] = ok
        wt = np.zeros(len(X))
        pc = np.zeros((len(X), 3))
        if portrait is not None and pcam is not None:
            scr = cameras.project(X, cam)
            ix = np.clip(scr[:, 0].astype(np.int64), 0, S - 1)
            iy = np.clip(scr[:, 1].astype(np.int64), 0, S - 1)
            inside = (scr[:, 0] >= 0) & (scr[:, 1] >= 0) & (scr[:, 0] < wid) & (scr[:, 1] < hgt)
            dmin = np.minimum.reduce([depth[np.clip(iy + dy, 0, S - 1), np.clip(ix + dx, 0, S - 1)]
                                      for dy in (-1, 0, 1) for dx in (-1, 0, 1)])
            visible = inside & (scr[:, 2] - dmin < 0.012 * head_size)
            fac = _facing_weight(-(Nx @ fwd))
            pc = render.sample(portrait, scr[:, 0] / wid, scr[:, 1] / hgt)[:, :3]
            wt = fac * visible
            px = np.clip(scr[:, 0].astype(int), 0, wid - 1)
            py = np.clip(scr[:, 1].astype(int), 0, hgt - 1)
            wt = wt * gate[py, px]
        weight[sl] = wt
        fill_all[sl] = fill
        pc_all[sl] = pc
    # the seam (RPG_Forge face_paint's rule): the fill moved toward the portrait, not the portrait toward the fill. The
    # shift is measured where the two overlap (0.2 < weight < 0.8) and are the same kind of thing (skin against skin),
    # and applied to fill texels alike the colour being matched (hair and brows are left alone)
    band = (weight > 0.2) & (weight < 0.8) & (np.linalg.norm(pc_all - fill_all, axis=1) < 70)
    seam = {"band_texels": int(band.sum())}
    if band.sum() > 200:
        shift = np.median(pc_all[band] - fill_all[band], 0)
        ref = np.median(fill_all[band], 0)
        alike = np.clip(1.5 - np.linalg.norm(fill_all - ref, axis=1) / 55.0, 0, 1)
        fill_all += (alike[:, None] * shift[None, :]).astype(np.float32)
        seam["shift_rgb"] = [round(float(x), 1) for x in shift]
    col = fill_all * (1 - weight[:, None]) + pc_all * weight[:, None]
    del fill_all, pc_all
    base = np.zeros((H, W, 3), np.float32)
    have = np.zeros((H, W), bool)
    base[tx["ys"], tx["xs"]] = col
    have[tx["ys"], tx["xs"]] = True
    wmap = np.zeros((H, W), np.float32)
    wmap[tx["ys"], tx["xs"]] = weight
    hmap = np.zeros((H, W), np.float32)
    hmask = np.zeros((H, W), np.float32)
    hmap[tx["ys"], tx["xs"]] = height * det_ok
    hmask[tx["ys"], tx["xs"]] = det_ok
    base = _bleed(base, have, 8)
    normal = _height_to_normal(hmap, hmask, t, P, tx)
    good = det_ok > 0
    numbers = {"sheet": [W, H], "texels": int(n_all), "from_portrait_share": round(float((weight > 0.5).mean()), 3),
               "seam": seam,
               "relief_mm_p95": round(float(np.percentile(np.abs(height[good]), 95)) * 1000, 3) if good.any() else 0}
    return {"base": np.clip(np.round(base), 0, 255).astype(np.uint8), "normal": normal, "weight": wmap,
            "have": have, "numbers": numbers, "texels": tx}


def _bleed(img: np.ndarray, have: np.ndarray, rings: int) -> np.ndarray:
    """Grow each island's edge colour outward a few texels, so mipmaps and filtering do not pull in black."""
    out = img.copy()
    got = have.copy()
    for _ in range(rings):
        grown = raster.dilate(got, 1)
        ring = grown & ~got
        if not ring.any():
            break
        acc = np.zeros_like(out)
        cnt = np.zeros(got.shape)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            sh = np.roll(np.roll(got, dy, 0), dx, 1)
            acc += np.roll(np.roll(out, dy, 0), dx, 1) * sh[..., None]
            cnt += sh
        out[ring] = acc[ring] / np.maximum(cnt[ring, None], 1)
        got = grown
    return out


def _height_to_normal(hmap: np.ndarray, hmask: np.ndarray, t, P, tx) -> np.ndarray:
    """Fine relief (metres per texel) to a tangent-space normal map. The broad part is taken off with a wide blur, the
    texel size in metres is measured on the face's tile, and the edges fade out where the relief is masked."""
    from scipy.ndimage import gaussian_filter
    m = gaussian_filter(hmask, 2.0)
    h = gaussian_filter(hmap, 1.0) / np.maximum(gaussian_filter(hmask, 1.0), 1e-6) * (hmask > 0)
    broad = gaussian_filter(h * hmask, DETAIL_KEEP_SIGMA_PX) / np.maximum(gaussian_filter(hmask, DETAIL_KEEP_SIGMA_PX), 1e-6)
    fine = (h - broad) * np.clip(m * 1.5, 0, 1) * DETAIL_STRENGTH
    # metres per texel on the face's tile: the face's 3D area against its texel count
    F = t["F"]
    ff = tx["face"][tx["xs"] < (2 * tx["W"]) // 3]
    if len(ff):
        uf = np.unique(ff)
        area = 0.5 * np.linalg.norm(np.cross(P[F[uf, 1]] - P[F[uf, 0]], P[F[uf, 2]] - P[F[uf, 0]]), axis=1).sum()
        mpt = math.sqrt(area / max(len(ff), 1))
    else:
        mpt = 1e-4
    gy, gx = np.gradient(fine)
    nx, ny = -gx / mpt, gy / mpt                  # rows go down the picture; green points up (OpenGL convention)
    nz = np.ones_like(nx)
    n = np.stack([nx, ny, nz], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return np.clip(np.round((n * 0.5 + 0.5) * 255), 0, 255).astype(np.uint8)
