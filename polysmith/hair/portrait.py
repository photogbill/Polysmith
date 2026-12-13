"""Build 3c, C5 and C6: the portrait's hair, the person's own (the generated model's texture is a guess at it).

  mask      the hair in the portrait, from the head's own portrait landmarks (head.landmarks: MediaPipe's 478 points,
            already in the asset) and colour, no further model: the background is the portrait's border colour; the skin
            is learnt from the cheeks and forehead by hue and chroma alone (a shoulder in shadow is the same skin); the hair is seeded above the brows and beside the temples (outside the
            face's outline, not background, not skin), its colour learnt there (CIELAB mean and spread), then grown over
            the pixels of like colour joined to the seed. Clothing of another colour below the chin is not reached
  stats     the hair's colour: CIELAB mean and spread, and its lightness at the 10th, 50th and 90th percentile (shadow,
            body, highlight)
  camera    the portrait's camera fitted to the head from the landmark pairs (the 3D points on the likeness target and
            the same points in the portrait): a scaled orthographic projection, its rotation by Procrustes
  colour    (C5, L1's portrait_colour) the result's hair as that camera sees it, its mean colour against the portrait
            hair's, a distance on 0..1 as L1's colour
  outline   the result's hair drawn by that camera (hidden by the head it sits on), against the portrait's hair mask,
            agreeing within OUTLINE_TOL_PX (of the portrait's long side brought to SIZE), only above the lowest row the
            likeness target reaches (a bust's portrait shows hair the model does not have)

Lab from sRGB by the CIE formulas (D65). Written here; no code copied.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from .. import paths, store

SIZE = 384
OUTLINE_TOL_PX = 2
BG_DE = 9.0            # within this CIELAB distance of the border colour, and joined to the border: background
SKIN_Z = 3.0           # within this many spreads of the skin's colour: skin
HAIR_Z = 3.2           # within this of the seeded hair's colour: hair
SPREAD_RATIO = (0.5, 1.25)  # the spread moved at most this far: a generated texture's blotches are not magnified past it (2.0 left pale speckles over the first subject's crown in the engine)
GRAIN_MIN = 3.5        # lightness spread (CIELAB L) within a few pixels: hair's grain, where its hue is skin's
# MediaPipe face mesh: the face's outline (silhouette) and the brows' tops, by index
FACE_OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149,
             150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
BROWS = [70, 63, 105, 66, 107, 336, 296, 334, 293, 300]
CHEEKS = [50, 280, 101, 330, 205, 425, 151, 9, 108, 337]        # cheeks and forehead: the skin
CHIN = 152


# ------------------------------------------------------------------------------------------------ colour
def lab(rgb: np.ndarray) -> np.ndarray:
    c = np.asarray(rgb, np.float64) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    M = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
    xyz = c @ M.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def rgb_of(L: np.ndarray) -> np.ndarray:
    fy = (L[..., 0] + 16) / 116
    fx, fz = fy + L[..., 1] / 500, fy - L[..., 2] / 200
    def inv(f):
        return np.where(f ** 3 > 216 / 24389, f ** 3, (116 * f - 16) / (24389 / 27))
    xyz = np.stack([inv(fx), inv(fy), inv(fz)], -1) * np.array([0.95047, 1.0, 1.08883])
    Mi = np.linalg.inv(np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750],
                                 [0.0193339, 0.1191920, 0.9503041]]))
    c = np.clip(xyz @ Mi.T, 0, None)
    c = np.where(c > 0.0031308, 1.055 * c ** (1 / 2.4) - 0.055, 12.92 * c)
    return np.clip(c * 255, 0, 255)


def _model(x: np.ndarray):
    mu = x.mean(0)
    cov = np.cov(x.T) + np.eye(3) * 4.0
    return mu, np.linalg.inv(cov)


def _z(L: np.ndarray, m) -> np.ndarray:
    d = L - m[0]
    return np.sqrt(np.einsum("...i,ij,...j->...", d, m[1], d))


# ------------------------------------------------------------------------------------------------ the portrait
def load(rec_hair: dict) -> dict | None:
    """The head asset's portrait and its landmark pairs: {"rgb", "pts2d" (478, 2), "pts3d" (478, 3) on the target}."""
    from .common import hair_rec
    head = store.load(hair_rec(rec_hair)["head_asset"])
    h = head.get("head") or {}
    if not h.get("portrait") or not h.get("landmarks"):
        return None
    pp = store.folder(head["id"]) / h["portrait"]
    lp = paths.root() / h["landmarks"]
    if not pp.is_file() or not lp.is_file():
        return None
    j = json.loads(lp.read_text(encoding="utf-8"))
    if not (j.get("portrait") or {}).get("found"):
        return None
    rgb = np.asarray(Image.open(pp).convert("RGB"))
    return {"rgb": rgb, "pts2d": np.asarray(j["portrait"]["points_2d"], float),
            "pts3d": np.asarray(j["target"]["points"], float), "file": str(pp)}


def hair_mask(rgb: np.ndarray, pts: np.ndarray) -> tuple[np.ndarray, dict]:
    from PIL import ImageDraw
    H, W = rgb.shape[:2]
    L = lab(rgb)
    border = np.r_[L[:4].reshape(-1, 3), L[-4:].reshape(-1, 3), L[:, :4].reshape(-1, 3), L[:, -4:].reshape(-1, 3)]
    bg_c = np.median(border, 0)
    near = np.linalg.norm(L - bg_c, axis=-1) < BG_DE
    lab_b, _n = ndimage.label(near)
    edge_l = np.unique(np.r_[lab_b[0], lab_b[-1], lab_b[:, 0], lab_b[:, -1]])
    bg = np.isin(lab_b, edge_l[edge_l > 0])
    im = Image.new("L", (W, H), 0)
    ImageDraw.Draw(im).polygon([tuple(p) for p in pts[FACE_OVAL]], fill=255)
    face = np.asarray(im) > 0
    sk = []
    for i in CHEEKS:
        x, y = np.round(pts[i]).astype(int)
        sk.append(L[max(y - 3, 0):y + 4, max(x - 3, 0):x + 4].reshape(-1, 3))
    sk = np.concatenate(sk)
    skin_m = _model(sk)
    # skin by its hue and chroma alone (a, b): a shoulder in shadow is darker than a cheek but the same skin
    mu = sk[:, 1:].mean(0)
    ic = np.linalg.inv(np.cov(sk[:, 1:].T) + np.eye(2) * 2.0)
    d = L[..., 1:] - mu
    skin_ab = np.sqrt(np.einsum("...i,ij,...j->...", d, ic, d))
    cand = ~bg & ~face
    brow_y = float(pts[BROWS][:, 1].min())
    chin_y = float(pts[CHIN, 1])
    fx0, fx1 = float(pts[FACE_OVAL][:, 0].min()), float(pts[FACE_OVAL][:, 0].max())
    fw = fx1 - fx0
    yy, xx = np.mgrid[0:H, 0:W]
    seed = cand & (yy < brow_y) & (xx > fx0 - 0.5 * fw) & (xx < fx1 + 0.5 * fw)
    seed |= cand & (yy < chin_y) & (((xx > fx0 - 0.25 * fw) & (xx < fx0)) | ((xx < fx1 + 0.25 * fw) & (xx > fx1)))
    info = {"background_lab": np.round(bg_c, 1).tolist(), "seed_pixels": int(seed.sum())}
    if seed.sum() < 200:
        return np.zeros((H, W), bool), {**info, "said": "too little hair found above the brows"}
    hair_m = _model(L[seed])
    zh = _z(L, hair_m)
    # hair where it is nearer the seeded hair's colour than the skin's (full colour) and not plainly skin by hue (a
    # blonde is near skin in hue but not in both)
    # where hair and skin share a hue (a blonde, a shoulder in shadow) the hair is told by its grain: strands make the
    # lightness vary within a few pixels, skin is smooth
    l0 = L[..., 0]
    k_ = max(3, int(round(max(H, W) / 300)) * 2 + 1)
    grain = np.sqrt(np.maximum(ndimage.uniform_filter(l0 ** 2, k_) - ndimage.uniform_filter(l0, k_) ** 2, 0))
    skinlike = (skin_ab < SKIN_Z) | (_z(L, skin_m) < zh)
    # a shadow cast on the backdrop is smooth and has the backdrop's hue
    shadow = (np.linalg.norm(L[..., 1:] - bg_c[1:], axis=-1) < 5.0) & (grain < GRAIN_MIN) & (L[..., 0] > 30)
    like = cand & (zh < HAIR_Z) & (~skinlike | (grain > GRAIN_MIN)) & ~shadow
    like = ndimage.binary_opening(like, iterations=1)
    lab_, n = ndimage.label(like)
    keep = np.unique(lab_[seed & like])
    mask = np.isin(lab_, keep[keep > 0])
    mask = ndimage.binary_closing(mask, iterations=2) & ~face
    info.update({"hair_pixels": int(mask.sum()), "share_of_picture": round(float(mask.mean()), 3)})
    return mask, info


def stats(rgb: np.ndarray, mask: np.ndarray) -> dict:
    L = lab(rgb[mask])
    return {"lab_mean": np.round(L.mean(0), 2).tolist(), "lab_std": np.round(L.std(0), 2).tolist(),
            "lightness_p10_p50_p90": np.round(np.percentile(L[:, 0], [10, 50, 90]), 1).tolist(),
            "rgb_mean": np.round(rgb[mask].mean(0), 1).tolist(), "pixels": int(mask.sum())}


def transfer(rgb: np.ndarray, src: dict, dst: dict, amount: float = 1.0) -> np.ndarray:
    """Colours moved from src's CIELAB mean and spread to dst's (Reinhard et al. 2001, per channel in CIELAB): each
    colour's distance from the mean, measured in spreads, kept; the detail stays, the level and range move."""
    L = lab(rgb)
    ms, ss = np.asarray(src["lab_mean"]), np.maximum(np.asarray(src["lab_std"]), 1e-3)
    md, sd = np.asarray(dst["lab_mean"]), np.asarray(dst["lab_std"])
    out = (L - ms) * np.clip(sd / ss, *SPREAD_RATIO) + md
    return rgb_of(L + (out - L) * amount)


# ------------------------------------------------------------------------------------------------ the camera
def camera(pts3d: np.ndarray, pts2d: np.ndarray) -> dict:
    """Scaled orthographic: x2 = s * R[:2] @ X + t. R by Procrustes on the centred points (rows: right, down, into)."""
    ok = np.isfinite(pts3d).all(1) & np.isfinite(pts2d).all(1)
    X, x = pts3d[ok], pts2d[ok]
    Xc, xc = X - X.mean(0), x - x.mean(0)
    A, *_ = np.linalg.lstsq(Xc, xc, rcond=None)            # (3, 2): x = X A
    M = A.T                                                # (2, 3)
    U, S, Vt = np.linalg.svd(M, full_matrices=False)
    R2 = U @ Vt                                            # nearest rows of a rotation
    s = float(S.mean())
    r2 = np.cross(R2[0], R2[1])
    R = np.vstack([R2, r2 / np.linalg.norm(r2)])
    t = x.mean(0) - s * (R[:2] @ X.mean(0))
    err = np.linalg.norm((s * (X @ R[:2].T) + t) - x, axis=1)
    return {"R": R, "s": s, "t": t, "error_px_mean": float(err.mean())}


def ortho_cam(cm: dict, scale: float, size: int, far: float = 100.0) -> dict:
    """The fitted camera as one of Polysmith's orthographic cameras (eye, target, up, ortho_size), drawing the portrait
    scaled by `scale` into size x size pixels: so its renderer, hiding and cut-out work unchanged. (A perspective
    camera fitted to the same pairs was tried in build 3c: its error was no smaller, 16.3 px against 16.4 on the
    braided subject, so the error is the landmarks', not the projection's.)"""
    R0, R1, R2 = cm["R"]
    k = scale * cm["s"]
    a = (size / 2 - scale * cm["t"][0]) / k
    b = (size / 2 - scale * cm["t"][1]) / k
    eye = R0 * a + R1 * b - R2 * far
    return {"name": "portrait", "kind": "ortho", "eye": eye.tolist(), "target": (eye + R2).tolist(),
            "up": (-R1).tolist(), "ortho_size": size / k, "size": int(size)}


def outline(portrait: dict, mask: np.ndarray, result: list[dict], head: tuple, target: tuple,
            picture: Path | None = None, stats_portrait: dict | None = None) -> dict:
    """result: the hair file's meshes as likeness._result_meshes gives them (cut-out solid only); head: (P, F) of the
    fitted head; target: (P, F, body faces) of the likeness target (where it ends below; its body, the faces the split
    did not take, hides the hair behind it as in the portrait)."""
    from scipy.ndimage import binary_dilation
    from .likeness import _draw_result
    H, W = mask.shape
    sc = SIZE / max(H, W)
    cm = camera(portrait["pts3d"], portrait["pts2d"])
    ocm, cam_err, (ox, oy) = ortho_cam(cm, sc, SIZE), cm["error_px_mean"], (0, 0)
    pm = np.asarray(Image.fromarray(mask.astype(np.uint8) * 255).resize((int(W * sc), int(H * sc)), Image.NEAREST)) > 0
    pmask = np.zeros((SIZE, SIZE), bool)
    pmask[oy:oy + pm.shape[0], ox:ox + pm.shape[1]] = pm
    from ..head import render
    rm, rgb_r, rd = _draw_result(result, ocm, depth=True)
    hd = render.render(head[0], head[1], ocm)["depth"]
    if len(target) > 2 and target[2] is not None and len(target[2]):
        hd = np.minimum(hd, render.render(target[0], target[2], ocm)["depth"])   # the target's own body hides too
    rm &= rd < hd + 1e-6
    tfa = render.render(target[0], target[1], ocm)["face_at"]
    rows = np.nonzero((tfa >= 0).any(1))[0]
    floor = int(rows.max()) if len(rows) else SIZE
    pm2, rm2 = pmask.copy(), rm.copy()
    pm2[floor:], rm2[floor:] = False, False
    st_ = np.ones((2 * OUTLINE_TOL_PX + 1,) * 2, bool)
    hit_p = int((pm2 & binary_dilation(rm2, st_)).sum())
    hit_r = int((rm2 & binary_dilation(pm2, st_)).sum())
    ov = (hit_p + hit_r) / max(int(pm2.sum()) + int(rm2.sum()), 1)
    # build F, F1: the head's skin showing where the portrait has hair, judged against the portrait itself (the generated
    # model can be what is wrong: the wavy subject's crown, painted skin-like, was bare and the model's own bare passed)
    from scipy.ndimage import binary_erosion
    head_px = render.render(head[0], head[1], ocm)["face_at"] >= 0
    er = max(OUTLINE_TOL_PX, int(round(cam_err * sc)))       # the camera's own error, in these pixels, given away
    under = binary_erosion(pm2, np.ones((2 * er + 1,) * 2, bool)) & head_px
    # judged above the eyes only: the crown and temples, where a head shows bare; below them the mask meets the
    # backdrop's shadows on the neck and shoulders, and hanging hair is the outline's business
    eye_row = int(min(portrait["pts2d"][33][1], portrait["pts2d"][263][1]) * sc) + oy
    under[max(eye_row, 0):] = False
    bare_p = float((under & ~rm).sum()) / max(int(under.sum()), 1)
    _bare_px = under & ~rm
    if picture is not None:
        im = np.full((SIZE, SIZE, 3), 225, np.uint8)
        im[pm2 & ~rm2] = (60, 120, 230)
        im[rm2 & ~pm2] = (230, 70, 60)
        im[pm2 & rm2] = (120, 120, 120)
        im[_bare_px] = (250, 210, 40)          # build F: the head's skin where the portrait has hair (judged)
        port = np.full((SIZE, SIZE, 3), 225, np.uint8)
        pr = np.asarray(Image.fromarray(portrait["rgb"]).resize((int(W * sc), int(H * sc))))
        port[oy:oy + pr.shape[0], ox:ox + pr.shape[1]] = pr
        Image.fromarray(np.hstack([port, im])).save(picture)
    res_stats = stats(np.clip(rgb_r, 0, 255), rm2) if rm2.sum() > 50 else None
    pc = np.asarray(stats_portrait["rgb_mean"]) if stats_portrait else None
    col = (round(float(np.linalg.norm(np.asarray(res_stats["rgb_mean"]) - pc) / 255 / np.sqrt(3)), 3)
           if res_stats is not None and pc is not None else None)
    return {"outline_overlap": round(ov, 3), "result_stats": res_stats, "portrait_colour_distance": col, "portrait_pixels": int(pm2.sum()), "result_pixels": int(rm2.sum()),
            "camera_error_px": round(cam_err, 2), "floor_row": floor,
            "bare_share_against_portrait": round(bare_p, 3), "portrait_hair_over_the_head_pixels": int(under.sum()),
            "bare_judged_inside_px": er}


SCALP_ERODE_PX = 12     # the portrait's hair mask shrunk by this before it witnesses scalp: the camera's fit is off by
                        # about this much at worst (16 px mean on the braided subject's 1024 portrait, most of it at the
                        # chin), and the hairline is where an error would show


def scalp_seen(rec_hair: dict, Pt: np.ndarray, Fs: np.ndarray) -> dict | None:
    """The portrait as a second witness to the scalp (build 3c, after the build 2d skull): template vertices that face
    the portrait's camera and fall inside its hair, shrunk by SCALP_ERODE_PX. A generated model can paint warm
    highlights or a smooth lit crown in colours the split reads as skin (the wavy subject: 628 vertices on top of the
    head whose nearest target surface, 0.7 mm away, was rgb 108,71,65 against hair 23,8,6 and skin 178,126,95), and the
    head then shows bare where the portrait plainly has hair. Returns {"seen": bool per Pt vertex, "camera_error_px"}
    or None when the head has no portrait or landmarks."""
    from scipy.ndimage import binary_erosion
    from .common import vertex_normals
    po = load(rec_hair)
    if po is None:
        return None
    mask, _info = hair_mask(po["rgb"], po["pts2d"])
    if mask.sum() < 200:
        return None
    raw = mask.copy()
    if SCALP_ERODE_PX > 0:
        mask = binary_erosion(mask, np.ones((2 * SCALP_ERODE_PX + 1,) * 2, bool))
    cm = camera(po["pts3d"], po["pts2d"])
    x2 = cm["s"] * (Pt @ cm["R"][:2].T) + cm["t"]
    H, W = mask.shape
    xi, yi = np.round(x2[:, 0]).astype(int), np.round(x2[:, 1]).astype(int)
    inside = (xi >= 0) & (xi < W) & (yi >= 0) & (yi < H)
    seen = np.zeros(len(Pt), bool)
    seen[inside] = mask[yi[inside], xi[inside]]
    # only skin facing the camera (R[2] points into the picture): the back of the head projects onto the same hair
    N = vertex_normals(Pt, Fs)
    facing = (N @ cm["R"][2]) < -0.2
    used = np.zeros(len(Pt), bool)
    used[np.unique(Fs.ravel())] = True
    # build F, F1: what split.cranium_hair needs: the portrait's hair unshrunk, what it sees at all, and what lies inside
    # the face's own landmarks while looking straight at the camera (where it may see skin: a high forehead)
    seen_raw = np.zeros(len(Pt), bool)
    seen_raw[inside] = raw[yi[inside], xi[inside]]
    in_face = np.zeros(len(Pt), bool)
    try:
        from scipy.spatial import Delaunay
        tri = Delaunay(np.asarray(po["pts2d"], float)[:, :2])
        in_face = (tri.find_simplex(x2[:, :2]) >= 0) & ((N @ cm["R"][2]) < -0.6)
    except Exception:
        pass
    return {"seen": seen & facing & used, "camera_error_px": round(cm["error_px_mean"], 2),
            "seen_raw": seen_raw & facing & used, "visible": inside & facing & used, "in_face": in_face & inside & used}

