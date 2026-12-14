"""head.bake (stage H5): the head's colour and fine relief on the template's own UVs.

The template's UVs give each material its own unit tile (the face in tile 0, the back of the head in tile 1, ...). The
skin's two tiles go onto one sheet three units wide and two high: the face's tile fills the left two thirds at full
size, the back of the head's the right third at half size (it is mostly under hair). The other parts keep their own
plain materials.

Colour: the portrait (with its light taken out, head.delight) is projected onto every texel the portrait sees squarely,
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


BROW_WHOLE_MM = 3.0          # build F, A3: each brow and this ring round it from one source
RELIEF_FEATHER_MM = 2.0      # build F, A3: the relief's mask eased out over about this much


def _mm_per_texel(t: dict, P: np.ndarray, tx: dict, W: int, H: int) -> float:
    """Real millimetres a texel of the skin sheet spans on the face, near the eyes (63 mm between the eyes' centres)."""
    cL, cR = P[t["parts"]["eyeball_L"]].mean(0), P[t["parts"]["eyeball_R"]].mean(0)
    mmu = 63.0 / max(float(np.linalg.norm(cL - cR)), 1e-9)
    k = np.random.default_rng(0).choice(len(tx["face"]), size=min(4000, len(tx["face"])), replace=False)
    X = np.einsum("ij,ijk->ik", tx["w"][k], P[t["F"][tx["face"][k]]])
    near = np.linalg.norm(X - (cL + cR) / 2, axis=1) < 0.08 / max(mmu / 1000.0, 1e-9)
    if near.sum() < 50:
        near = np.ones(len(k), bool)
    from scipy.spatial import cKDTree
    pts = np.c_[tx["xs"][k][near], tx["ys"][k][near]].astype(float)
    d_tex, j = cKDTree(pts).query(pts, k=2)
    d_mm = np.linalg.norm(X[near] - X[near][j[:, 1]], axis=1) * mmu
    ok = d_tex[:, 1] > 0
    return float(np.median(d_mm[ok] / d_tex[ok, 1])) if ok.any() else 0.15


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
    names = list(t.get("part_order") or tm.ICT_PARTS)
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


def pin_points(pts3: np.ndarray, pts2: np.ndarray, use: np.ndarray, pcam: dict) -> dict:
    """Build R, R1.5: where the head's landmarks land in the portrait camera, and where the portrait has them. A smooth
    2D warp between the two (head.bake) moves each texel's look-up onto the portrait's own feature."""
    from ..geom import cameras
    scr = cameras.project(np.asarray(pts3, float)[use], pcam["camera"])[:, :2]
    ok = ~np.isnan(pts2[use, 0])
    return {"from": scr[ok].tolist(), "to": np.asarray(pts2, float)[use][ok].tolist()}


def _pin_warp(pin: dict | None):
    if not pin or len(pin.get("from", [])) < 20:
        return None
    from scipy.interpolate import RBFInterpolator
    a, b = np.asarray(pin["from"], float), np.asarray(pin["to"], float)
    off = b - a
    span = float(np.ptp(a, 0).max())
    rbf = RBFInterpolator(a, off, kernel="thin_plate_spline", smoothing=1e-3 * len(a) * span)
    cap = 0.05 * span                                     # never more than 5% of the face's span

    def warp(xy):
        d = rbf(xy)
        m = np.linalg.norm(d, axis=1, keepdims=True)
        return xy + d * np.minimum(1.0, cap / np.maximum(m, 1e-9))
    return warp


def _facing_weight(cosang):
    ang = np.degrees(np.arccos(np.clip(cosang, -1, 1)))
    t = np.clip((FEATHER_DEG - ang) / (FEATHER_DEG - FULL_DEG), 0, 1)
    return t * t * (3 - 2 * t)


def bake(t: dict, P: np.ndarray, tier: str, portrait: np.ndarray | None, pcam: dict | None, portrait_skin: np.ndarray | None,
         TP: np.ndarray, TF: np.ndarray, TUV: np.ndarray, ttex: list, tface_mat: np.ndarray, keep_shape: np.ndarray | None,
         hair_target: np.ndarray | None, say=None, chunk: int = 400000, tpl_vid: np.ndarray | None = None,
         side_mask: np.ndarray | None = None, settle_colour: bool = True) -> dict:
    """Every texel of the skin sheet, a chunk at a time (a principal head's sheet has about 4.6 million).

    Build F (block A): `tpl_vid` (the template's landmark vertices) keeps each brow and a ring round it whole from one
    source (A3: the portrait's weight there is all or nothing, never a ragged blend through brow hair); `side_mask` (a
    per-vertex mask of the ears, the jaw behind the cheek and the neck) takes the target's hair off those (A2: what the
    portrait cannot see there is the skin carried in, not the target's hanging locks); and the relief's mask is
    feathered over a few millimetres instead of cutting the target's relief off along a ragged line (A3's ridge)."""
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
        pin_warp = _pin_warp(pcam.get("pin")) if settle_colour else None
        show = tm.faces_of(t, t["meshes"]["Head"] + t["meshes"]["Eye_L"] + t["meshes"]["Eye_R"])
        _, depth = cameras.id_buffer(P, F[show], cam)
        _, _, fwd = cameras.basis(cam)
        S = cam["size"]
        hgt, wid = portrait.shape[:2]
        head_size = float(np.ptp(P[t["skin"], 1]))
        # a soft gate over the portrait: its skin and face oval, feathered, and fading out near the picture's edges
        from scipy.ndimage import gaussian_filter, zoom
        q = 4
        if portrait_skin is None:
            gsrc = np.ones((hgt, wid), np.float32)
        elif portrait_skin.get("features") is not None and portrait_skin.get("hair_like") is not None:
            # build P, P1.1: the oval less what is hair by its colour (cool or very dark) outside the face's own
            # features: the oval whole took the hair over the temples, and its violet was baked onto one temple and
            # drawn as a hard step on the three-quarter. (Skin by colour alone also dropped the cheek in shadow.)
            hair = portrait_skin["hair_like"] & ~portrait_skin["skin"] & ~portrait_skin["features"]
            gsrc = ((portrait_skin["oval"] & ~hair) | portrait_skin["skin"]).astype(np.float32)
        else:
            gsrc = (portrait_skin["oval"] | portrait_skin["skin"]).astype(np.float32)
        small = gsrc[::q, ::q]
        small = gaussian_filter(small, 0.012 * max(hgt, wid) / q)
        gate = np.clip(zoom(small, (hgt / small.shape[0], wid / small.shape[1]), order=1)[:hgt, :wid] * 1.6, 0, 1)
        yy = np.minimum(np.arange(hgt), hgt - 1 - np.arange(hgt))[:, None]
        xx = np.minimum(np.arange(wid), wid - 1 - np.arange(wid))[None, :]
        gate = gate * np.clip(np.minimum(yy, xx) / (0.04 * max(hgt, wid)), 0, 1)
        # nothing from inside the portrait's eye openings: the template's lids sit a little outside the portrait's,
        # and the eye whites and the waterline were painted onto the lid skin (pale lines along each lower lid, white
        # chips at the inner corners). Lid texels go dark in weight there and take the skin carried in round them
        if portrait_skin is not None and portrait_skin.get("eyes") is not None:
            em = gaussian_filter(portrait_skin["eyes"].astype(np.float32), 0.003 * max(hgt, wid))
            gate = gate * np.clip(1.0 - em * 2.0, 0, 1)
    fill_all = np.zeros((n_all, 3), np.float32)
    pc_all = np.zeros((n_all, 3), np.float32)
    weight = np.zeros(n_all, np.float32)
    height = np.zeros(n_all, np.float32)
    det_ok = np.ones(n_all, np.float32)
    on_side = np.zeros(n_all, bool)
    side_hair = np.zeros(n_all, bool)
    from_hair = np.zeros(n_all, bool)          # build R, R1.4: the texel's fill came from the target's hair
    flat_filled = np.zeros(n_all, bool)
    mmu = None
    if tpl_vid is not None:
        cL, cR = P[t["parts"]["eyeball_L"]].mean(0), P[t["parts"]["eyeball_R"]].mean(0)
        mmu = 63.0 / max(float(np.linalg.norm(cL - cR)), 1e-9)
    brow_texels = 0
    # build Q, Q1.4: how far each texel lies from the eyes' rims, and whether it is a brow's (the make-up's bound)
    d_eye = in_brow = None
    reach_mm = MAKEUP_REACH_MM[1]
    if mmu is not None and portrait is not None and pcam is not None:
        from . import landmarks as lmk_
        tv = np.asarray(tpl_vid, np.int64)
        ring = tv[lmk_.EYE_L_RING + lmk_.EYE_R_RING]
        ring = ring[ring >= 0]
        if len(ring) >= 8:
            eye_tree = cKDTree(P[ring])
            d_eye = np.full(n_all, 1e3, np.float32)
            in_brow = np.zeros(n_all, bool)
            ends = [np.linalg.norm(P[tv[c]] - P[tv[b_]]) * mmu for c, b_ in ((263, 276), (33, 46)) if tv[c] >= 0 and tv[b_] >= 0]
            if ends:
                reach_mm = float(np.clip(0.5 * max(ends), *MAKEUP_REACH_MM))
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
            from_hair[sl] = hair_target[j]
        ok *= tx["xs"][sl] < (2 * W) // 3
        det_ok[sl] = ok
        if side_mask is not None:
            on_side[sl] = (w * side_mask[F[fidx]].astype(float)).sum(1) > 0.5
            if hair_target is not None:
                side_hair[sl] = hair_target[j]
        wt = np.zeros(len(X))
        pc = np.zeros((len(X), 3))
        if portrait is not None and pcam is not None:
            scr = cameras.project(X, cam)
            ix = np.clip(scr[:, 0].astype(np.int64), 0, S - 1)          # the depth test on the camera's own place
            iy = np.clip(scr[:, 1].astype(np.int64), 0, S - 1)
            if pin_warp is not None:                                     # the colour looked up where the pin moves it
                scr = scr.copy()
                scr[:, :2] = pin_warp(scr[:, :2])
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
        if mmu is not None and portrait is not None and pcam is not None:
            # A3: each brow and a ring of BROW_WHOLE_MM round it from one source: the portrait wherever it sees it
            from .leftovers import brow_zone
            bd, _bw = brow_zone(X, P, tpl_vid, mmu, BROW_WHOLE_MM)
            inz = bd <= BROW_WHOLE_MM
            if inz.any():
                wt = np.where(inz, np.where(wt > 0.15, 1.0, 0.0), wt)
                brow_texels += int(inz.sum())
            if d_eye is not None:
                d_eye[sl] = eye_tree.query(X)[0] * mmu
                in_brow[sl] = inz
        weight[sl] = wt
        fill_all[sl] = fill
        pc_all[sl] = pc
    # build Q, Q1.4: the eye's make-up is the eye's. What the portrait shows round an eye that is not skin (a wing of
    # eye shadow run out to the temple, a lock of hair beside it) is kept as far as the brow's outer end and dropped
    # beyond, out to short of the lips; the skin carried in takes its place. It drew as a violet smear over one temple
    made_up = {}
    if d_eye is not None:
        alike = skin_alike(pc_all, weight, dark_too=True)
        if alike is not None:
            # (never what is dark: a brow is wider than its own zone, and lost pieces of itself to this)
            lum = pc_all @ np.array([0.2126, 0.7152, 0.0722], np.float32)
            light = lum > 0.6 * float(np.median(lum[weight > 0.8]))
            past = (weight > 0) & (alike < 0.5) & light & (d_eye > reach_mm) & (d_eye < MAKEUP_ZONE_MM) & ~in_brow
            weight[past] = 0.0
            made_up = {"make_up_kept_to_mm": round(reach_mm, 1), "not_skin_past_the_brow_dropped": int(past.sum())}
    # the seam (RPG_Forge face_paint's rule): the fill moved toward the portrait, not the portrait toward the fill. The
    # shift is measured where the two overlap (0.2 < weight < 0.8) and are the same kind of thing (skin against skin),
    # and applied to fill texels alike the colour being matched (hair and brows are left alone)
    band = (weight > 0.2) & (weight < 0.8) & (np.linalg.norm(pc_all - fill_all, axis=1) < 70)
    seam = {"band_texels": int(band.sum()), **made_up}
    if band.sum() > 200:
        shift = np.median(pc_all[band] - fill_all[band], 0)
        ref = np.median(fill_all[band], 0)
        alike = np.clip(1.5 - np.linalg.norm(fill_all - ref, axis=1) / 55.0, 0, 1)
        fill_all += (alike[:, None] * shift[None, :]).astype(np.float32)
        seam["shift_rgb"] = [round(float(x), 1) for x in shift]
    # under the nose, the chin, the jaw: what the portrait cannot see. The target's texture there is a generated smear
    # that met the portrait's skin along a hard line (the gate: a flat brown patch round each nostril). The portrait's
    # own skin is carried into those texels from the nearest it does see (a fill outward, finest first), and the
    # target's colour is kept only far from anything seen, or where it is not skin (hair, brows)
    pc_all_keep = pc_all
    if side_mask is not None and (weight > 0.8).sum() > 100:
        # A2: on the ears, the jaw behind the cheek and the neck, the portrait's own colour is dropped where it is hair
        # or deep shadow (its hair over the ear, the shadow under the jaw) before anything is carried from it
        ref0 = np.median(pc_all[weight > 0.8], 0)
        lum = lambda c: c @ np.array([0.2126, 0.7152, 0.0722])
        pc_skin = np.clip(1.8 - np.linalg.norm(pc_all - ref0, axis=1) / 80.0, 0, 1)
        pc_bad = on_side & (weight > 0) & ((pc_skin < 0.5) | (lum(pc_all) < 0.55 * lum(ref0)))
        weight = np.where(pc_bad, 0.0, weight).astype(np.float32)
        seam["side_portrait_texels_dropped"] = int(pc_bad.sum())
    else:
        pc_bad = np.zeros(n_all, bool)
    carried = _carry_seen(tx, pc_all, carry_weight(pc_all, weight), H, W)
    if carried is not None:
        c_car, reach = carried
        skin_ref = np.median(pc_all[weight > 0.8], 0) if (weight > 0.8).sum() > 100 else np.median(fill_all, 0)
        skinish = np.clip(1.8 - np.linalg.norm(fill_all - skin_ref, axis=1) / 80.0, 0, 1)
        near_seen = np.clip(1.0 - (reach - 8.0) / 120.0, 0, 1)
        a = (skinish * near_seen)[:, None]
        if side_mask is not None:
            # A2: on the ears, the jaw behind the cheek and the neck, the target's hair (or anything far from skin) is
            # never kept: the skin is carried in, however far from what the portrait sees. The portrait's own colour
            # there is dropped too where it is hair or deep shadow (its hair over the ear, the shadow under the jaw)
            off = on_side & (side_hair | (skinish < 0.5) | pc_bad)
            # far from anything the portrait sees, the carried skin runs out (black): the face's own skin colour then
            far = (near_seen < 0.25) | (c_car.sum(1) < 30) | \
                (c_car @ np.array([0.2126, 0.7152, 0.0722]) < 0.55 * float(skin_ref @ np.array([0.2126, 0.7152, 0.0722])))
            c_car = np.where((off & far)[:, None], skin_ref[None, :].astype(np.float32), c_car)
            flat_filled = off & far
            a = np.where(off[:, None], 1.0, a)
            seam["side_hair_texels_replaced"] = int(off.sum())
            seam["side_texels_given_the_face_colour"] = int((off & far).sum())
        fill_all = fill_all * (1 - a) + c_car * a
        seam["carried_texels"] = int((a[:, 0] > 0.5).sum())
        # build Q, Q1.2: where the carried colour takes over from the target's (the side rule's mask, a texel-by-texel
        # test), the two met on a hard line: it was the step down the cheek on the three-quarters. A made fill has no
        # fine detail of its own, so the fill is eased (FILL_SOFT_MM) wherever it is carried or beside what is
        # (on the sides only, where the side rule's mask is: eased everywhere, the nostrils' dark met their rims on a
        # pale blur, a new step beside each wing)
        fill_all = _soften_made(tx, fill_all, a[:, 0] * on_side, H, W,
                                FILL_SOFT_MM / max(_mm_per_texel(t, P, tx, W, H), 1e-6))
    if settle_colour:                          # build R, R1.4: the portrait's weight feathered over 15 mm first
        from .bake_settle import feather_weight
        w_before = weight
        weight = feather_weight(tx, weight, _mm_per_texel(t, P, tx, W, H))
        seam["feathered_texels"] = int((np.abs(weight - w_before) > 0.05).sum())
    if settle_colour and portrait is not None:       # build R, R1.4: blended by bands of detail, not a hard mask
        from .bake_settle import blend_bands
        col, seam["bands"] = blend_bands(tx, fill_all, pc_all, weight, _mm_per_texel(t, P, tx, W, H))
    else:
        col = fill_all * (1 - weight[:, None]) + pc_all * weight[:, None]
    del fill_all, pc_all
    # build R, R1.3 and R1.4: the lids' edges from the skin beside them; the bare scalp and the side fills the face's
    # own base skin, feathered (bake_settle.py)
    if settle_colour:
        from .bake_settle import settle
        mpt = _mm_per_texel(t, P, tx, W, H)
        mmu_ = mmu if mmu is not None else 63.0 / max(float(np.linalg.norm(P[t["parts"]["eyeball_L"]].mean(0)
                                                                         - P[t["parts"]["eyeball_R"]].mean(0))), 1e-9)
        col, seam["settled"] = settle(t, P, tx, col, weight, from_hair, flat_filled, tpl_vid, mpt, mmu_, say)
    base = np.zeros((H, W, 3), np.float32)
    have = np.zeros((H, W), bool)
    base[tx["ys"], tx["xs"]] = col
    have[tx["ys"], tx["xs"]] = True
    wmap = np.zeros((H, W), np.float32)
    wmap[tx["ys"], tx["xs"]] = weight
    hmap = np.zeros((H, W), np.float32)
    hmask = np.zeros((H, W), np.float32)
    hmask[tx["ys"], tx["xs"]] = det_ok
    # A3: the relief's mask feathered over about RELIEF_FEATHER_MM, so the target's relief fades out instead of
    # stopping on the mask's ragged edge (which drew a ridge round the brows)
    from .leftovers import feather_mask
    hraw = np.zeros((H, W), np.float32)
    hraw[tx["ys"], tx["xs"]] = height
    sig = RELIEF_FEATHER_MM / max(_mm_per_texel(t, P, tx, W, H), 1e-6)
    hmask = np.clip(2.0 * feather_mask(np.clip(hmask, 0.0, 1.0), have, sig) - 1.0, 0.0, 1.0).astype(np.float32)
    hmap = hraw * hmask          # 0 at the mask's edge and beyond it, full a few millimetres inside
    base = _bleed(base, have, 8)
    normal = _height_to_normal(hmap, hmask, t, P, tx)
    good = det_ok > 0
    seam["brow_texels_whole"] = brow_texels
    numbers = {"sheet": [W, H], "texels": int(n_all), "from_portrait_share": round(float((weight > 0.5).mean()), 3),
               "seam": seam,
               "relief_mm_p95": round(float(np.percentile(np.abs(height[good]), 95)) * 1000, 3) if good.any() else 0}
    return {"base": np.clip(np.round(base), 0, 255).astype(np.uint8), "normal": normal, "weight": wmap,
            "have": have, "numbers": numbers, "texels": tx}


def hair_like(pic: np.ndarray) -> np.ndarray:
    """Build P, P1.1: pixels whose colour no skin has in a portrait: cool (CIELAB b* under -2, the violet, blue and
    grey of dyed or dark hair) or very dark (L* under 22)."""
    from ..look.texels import srgb_to_lab
    lab = srgb_to_lab(np.asarray(pic)[..., :3].astype(np.uint8))
    return (lab[..., 2] < -2.0) | (lab[..., 0] < 22.0)


def feature_mask(p2: np.ndarray, shape) -> np.ndarray:
    """Build P, P1.1: the face's own features on the portrait, whatever their colour: each brow, eye, the lips and the
    nose's base as the hull of its landmarks, grown by a twentieth of the face's width."""
    from PIL import Image, ImageDraw
    from scipy.spatial import ConvexHull
    from . import landmarks as lmk
    from .skin import BROWS, LIPS_OUTER
    h, w = shape
    img = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(img)
    groups = [BROWS[:10], BROWS[10:], lmk.EYE_L_RING, lmk.EYE_R_RING, LIPS_OUTER,
              [1, 2, 98, 327, 79, 309, 64, 294, 20, 250, 60, 290, 4, 5, 195]]
    for g in groups:
        q = np.asarray(p2, float)[g]
        q = q[np.isfinite(q).all(1)]
        if len(q) < 3:
            continue
        try:
            hull = q[ConvexHull(q).vertices]
        except Exception:  # noqa: BLE001 - points in a line: no hull, nothing drawn
            continue
        dr.polygon([tuple(x) for x in hull], fill=255)
    m = np.asarray(img) > 0
    fw = float(np.ptp(np.asarray(p2, float)[lmk.FACE_OVAL][:, 0]))
    from scipy.ndimage import binary_dilation
    return binary_dilation(m, iterations=max(1, int(0.05 * fw)))


def eye_openings(p2: np.ndarray, shape) -> np.ndarray:
    """The portrait's two eye openings (inside each eye's landmark ring), grown by 2.5% of the outer corners' distance."""
    from PIL import Image as _I, ImageDraw as _D
    hgt, wid = shape
    m = _I.new("L", (wid, hgt), 0)
    d = _D.Draw(m)
    io = float(np.linalg.norm(p2[lmk.NAMED["eye_L_outer"]] - p2[lmk.NAMED["eye_R_outer"]])) \
        if "eye_L_outer" in lmk.NAMED else 0.25 * wid
    grow = 0.025 * io
    for ring in (lmk.EYE_L_RING, lmk.EYE_R_RING):
        pts = p2[ring]
        if np.isnan(pts).any():
            continue
        c = pts.mean(0)
        v = pts - c
        r = np.linalg.norm(v, axis=1, keepdims=True)
        pts = c + v * (1 + grow / np.maximum(r, 1e-6))
        d.polygon([tuple(map(float, q)) for q in pts], fill=255)
    return np.asarray(m) > 0


FILL_SOFT_MM = 5.0                         # a made fill is eased over this much where it meets the target's colour


def _soften_made(tx: dict, fill: np.ndarray, made: np.ndarray, H: int, W: int, sigma_px: float) -> np.ndarray:
    """fill (n, 3) with a normalised blur of itself wherever `made` (0..1 a texel: the colour there was carried, not the
    target's own) is, or is beside: a step between a made fill and the target's colour becomes a ramp."""
    from scipy.ndimage import gaussian_filter
    ys, xs = tx["ys"], tx["xs"]
    have = np.zeros((H, W), np.float32)
    have[ys, xs] = 1.0
    den = np.maximum(gaussian_filter(have, sigma_px)[ys, xs], 1e-6)
    m = np.zeros((H, W), np.float32)
    m[ys, xs] = made
    k = np.clip(gaussian_filter(m, sigma_px)[ys, xs] / den * 2.0, 0, 1)[:, None]
    out = np.empty_like(fill)
    for c in range(3):
        img = np.zeros((H, W), np.float32)
        img[ys, xs] = fill[:, c]
        out[:, c] = gaussian_filter(img, sigma_px)[ys, xs] / den
    return (fill * (1 - k) + out * k).astype(fill.dtype)


CARRY_SIGMAS = (64, 32, 16, 8, 4, 2)      # the blur's widths, in texels, broadest first
CARRY_AB = 14.0                            # a seen texel this far (CIELAB a, b) from the seen skin's own is not carried


MAKEUP_REACH_MM = (6.0, 12.0)   # the eye's make-up is kept this far from the eye's rim: half way to the brow's outer
                                # end, held to this (the whole way, 16 mm on the first subject, kept a ring of eye
                                # shadow that the portrait's larger eye threw outside the head's own lids)
MAKEUP_ZONE_MM = 48.0           # ... and what is not skin is dropped from there out to this far (short of the lips)


def skin_alike(pc: np.ndarray, weight: np.ndarray, dark_too: bool = False) -> np.ndarray | None:
    """0..1 a texel: how like the seen skin's own colour the portrait's colour there is (CIELAB a and b; lightness
    only where far darker). None when the portrait sees too little."""
    from ..skin.common import srgb_to_lab
    seen = weight > 0.8
    if seen.sum() < 100:
        return None
    lab = srgb_to_lab(np.clip(pc, 0, 255).astype(np.uint8)[None])[0].astype(np.float32)
    ref = np.median(lab[seen], 0)
    off = np.hypot(lab[:, 1] - ref[1], lab[:, 2] - ref[2])
    by_hue = np.clip(2.0 - off / CARRY_AB, 0, 1)
    if dark_too:                                   # skin in deep shade (beside a nostril) is still skin
        return by_hue.astype(np.float32)
    return (by_hue * np.clip((lab[:, 0] - 0.45 * ref[0]) / (0.15 * ref[0]), 0, 1)).astype(np.float32)


def carry_weight(pc: np.ndarray, weight: np.ndarray) -> np.ndarray:
    """Build Q, Q1.4: how much of each seen texel may be carried to texels the portrait does not see. Only skin is
    carried: a texel whose colour (CIELAB a and b, lightness left out, so skin in shade is still skin) lies far from the
    seen skin's own median, or that is far darker than it, is the portrait's eye make-up, a brow, a lip or a lock of
    hair, and was laid past the brow's end onto the temple and round the eye as a violet band."""
    alike = skin_alike(pc, weight, dark_too=True)      # (the dark left out, the nostrils' wings took a pale patch)
    if alike is None:
        return weight
    # ... and what is seen well counts whole, what is seen at a grazing angle by its weight twice over (a cheek's
    # limb, its shade and the background bled in, carried an olive band; dropped altogether, the underside of the
    # nose had nothing near to take and came out a pale patch)
    well = np.clip(weight * 2.0, 0, 1)
    return (well * alike).astype(np.float32)


def _carry_seen(tx: dict, pc: np.ndarray, weight: np.ndarray, H: int, W: int):
    """For every texel, the portrait's colour carried to it from the texels the portrait sees (weighted by how well),
    by a normalised blur in the sheet; and how far it came (the blur's width in texels). None if the portrait sees
    nothing.

    Build Q, Q1.2: the widths are blended, broadest first, each finer one taking over by how much seen skin it has
    under it. Before, a texel took the first width that reached it whole, so the sheet was laid in rings, one a width,
    with a step where two met: the hard steps down the cheek on the three-quarter stills."""
    from scipy.ndimage import gaussian_filter
    ys, xs = tx["ys"], tx["xs"]
    wimg = np.zeros((H, W), np.float32)
    wimg[ys, xs] = weight
    if wimg.max() <= 0:
        return None
    chans = []
    for k in range(3):
        ch = np.zeros((H, W), np.float32)
        ch[ys, xs] = pc[:, k] * weight
        chans.append(ch)
    out = np.zeros((len(ys), 3), np.float32)
    reach = np.full(len(ys), 1e3, np.float32)
    for i, sig in enumerate(CARRY_SIGMAS):
        den = gaussian_filter(wimg, sig)[ys, xs]
        c = np.stack([gaussian_filter(ch, sig)[ys, xs] for ch in chans], 1) / np.maximum(den, 1e-6)[:, None]
        u = np.clip((den - 0.02) / 0.38, 0, 1)
        conf = u * u * (3 - 2 * u)
        if i == 0:
            out = np.where((den > 1e-4)[:, None], c, 0.0).astype(np.float32)
            reach = np.where(den > 0.05, float(sig), 1e3).astype(np.float32)
            continue
        out = (out * (1 - conf[:, None]) + c * conf[:, None]).astype(np.float32)
        reach = (reach * (1 - conf) + sig * conf).astype(np.float32)
    return out, reach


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
