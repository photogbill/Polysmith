"""Shared by the skin lane: colour spaces, masked blurs and the face's feature masks in a portrait (MediaPipe's 478
points). Nothing here is a method of its own: sRGB and CIELAB are the standards' own formulas (IEC 61966-2-1; CIE 15),
a mask-normalised blur is a weighted average.
"""
from __future__ import annotations

import numpy as np

LUMA = np.array([0.2126, 0.7152, 0.0722])
FACE_OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149,
             150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
EYE_R = [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246]
EYE_L = [263, 249, 390, 373, 374, 380, 381, 382, 362, 398, 384, 385, 386, 387, 388, 466]
BROW_R = [70, 63, 105, 66, 107, 55, 65, 52, 53, 46]
BROW_L = [300, 293, 334, 296, 336, 285, 295, 282, 283, 276]
LIPS_OUTER = [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185]
NOSTRILS = [79, 309, 64, 294, 98, 327, 2, 59, 289, 60, 290]
CHEEKS = [205, 425, 50, 280, 187, 411, 123, 352]
FOREHEAD = [151, 108, 337, 9, 69, 299]
NOSE_BRIDGE = [6, 197, 195]


def srgb_to_lin(x):
    x = np.asarray(x, np.float64) / 255.0
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(x):
    x = np.clip(np.asarray(x, np.float64), 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - 0.055) * 255.0


_M = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
_WHITE = np.array([0.95047, 1.0, 1.08883])


def srgb_to_lab(rgb):
    """sRGB 0..255 (any shape ending in 3) to CIELAB (D65)."""
    xyz = srgb_to_lin(rgb) @ _M.T / _WHITE
    f = np.where(xyz > (6 / 29) ** 3, np.cbrt(xyz), xyz / (3 * (6 / 29) ** 2) + 4 / 29)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def lab_to_srgb(lab):
    lab = np.asarray(lab, np.float64)
    fy = (lab[..., 0] + 16) / 116
    fx, fz = fy + lab[..., 1] / 500, fy - lab[..., 2] / 200
    f = np.stack([fx, fy, fz], -1)
    xyz = np.where(f > 6 / 29, f ** 3, 3 * (6 / 29) ** 2 * (f - 4 / 29)) * _WHITE
    return lin_to_srgb(xyz @ np.linalg.inv(_M).T)


def delta_e(a, b) -> float:
    """CIE76 colour difference between two sRGB colours (about 2.3 is just noticeable side by side)."""
    return float(np.linalg.norm(srgb_to_lab(np.asarray(a, float)) - srgb_to_lab(np.asarray(b, float))))


def blur(img, sigma: float):
    from scipy.ndimage import gaussian_filter
    if sigma <= 0:
        return np.asarray(img, np.float64)
    img = np.asarray(img, np.float64)
    if img.ndim == 3:
        return np.stack([gaussian_filter(img[..., k], sigma, mode="nearest") for k in range(img.shape[2])], -1)
    return gaussian_filter(img, sigma, mode="nearest")


def masked_mean(img, mask, sigma: float, floor: float = 1e-6):
    """The average of img over mask round every pixel (a weighted blur divided by the blurred weight), and that weight."""
    m = np.asarray(mask, np.float64)
    den = blur(m, sigma)
    num = blur(img * (m[..., None] if np.asarray(img).ndim == 3 else m), sigma)
    return num / np.maximum(den, floor)[..., None] if np.asarray(img).ndim == 3 else num / np.maximum(den, floor), den


def fast_masked_mean(img, mask, sigma: float, step: int = 0):
    """masked_mean on a picture shrunk by `step` (default: so the blur is about 6 pixels wide there), then grown back.
    For blurs tens of pixels wide on pictures of millions."""
    from scipy.ndimage import zoom
    img = np.asarray(img, np.float64)
    h, w = img.shape[:2]
    step = step or max(1, int(sigma / 6))
    if step <= 1:
        return masked_mean(img, mask, sigma)
    small_i = img[::step, ::step]
    small_m = np.asarray(mask, np.float64)[::step, ::step]
    mu, den = masked_mean(small_i, small_m, sigma / step)
    zf = (h / mu.shape[0], w / mu.shape[1])
    if mu.ndim == 3:
        out = np.stack([zoom(mu[..., k], zf, order=1)[:h, :w] for k in range(mu.shape[2])], -1)
    else:
        out = zoom(mu, zf, order=1)[:h, :w]
    return out, zoom(den, zf, order=1)[:h, :w]


def poly_mask(h: int, w: int, pts, grow: float = 0.0) -> np.ndarray:
    from PIL import Image, ImageDraw
    pts = np.asarray(pts, float)
    if np.isnan(pts).any() or len(pts) < 3:
        return np.zeros((h, w), bool)
    if grow:
        c = pts.mean(0)
        v = pts - c
        r = np.linalg.norm(v, axis=1, keepdims=True)
        pts = c + v * (1 + grow / np.maximum(r, 1e-6))
    im = Image.new("L", (w, h), 0)
    ImageDraw.Draw(im).polygon([tuple(map(float, p)) for p in pts], fill=255)
    return np.asarray(im) > 0


def hull(pts):
    from scipy.spatial import ConvexHull
    pts = np.asarray(pts, float)
    try:
        return pts[ConvexHull(pts).vertices]
    except Exception:  # noqa: BLE001
        return pts


def face_width(lm) -> float:
    return float(np.ptp(np.asarray(lm)[FACE_OVAL][:, 0]))


def feature_masks(shape, lm) -> dict:
    """The face's features in a portrait, each grown a little: eyes, brows, lips, nostrils; and the face oval."""
    h, w = shape[:2]
    lm = np.asarray(lm, float)
    fw = face_width(lm)
    out = {"eyes": poly_mask(h, w, lm[EYE_R], 0.02 * fw) | poly_mask(h, w, lm[EYE_L], 0.02 * fw),
           "brows": poly_mask(h, w, hull(lm[BROW_R]), 0.02 * fw) | poly_mask(h, w, hull(lm[BROW_L]), 0.02 * fw),
           "lips": poly_mask(h, w, lm[LIPS_OUTER], 0.012 * fw),
           "nostrils": poly_mask(h, w, hull(lm[NOSTRILS]), 0.0),
           "oval": poly_mask(h, w, lm[FACE_OVAL])}
    out["features"] = out["eyes"] | out["brows"] | out["lips"] | out["nostrils"]
    return out


def sample_points(img, pts, r: int = 4) -> np.ndarray:
    """The pixels in a small square round each point, as one array."""
    img = np.asarray(img)
    h, w = img.shape[:2]
    out = []
    for p in np.asarray(pts, float):
        if np.isnan(p).any():
            continue
        x, y = int(round(p[0])), int(round(p[1]))
        if 0 <= x < w and 0 <= y < h:
            out.append(img[max(0, y - r): y + r + 1, max(0, x - r): x + r + 1].reshape(-1, img.shape[2] if img.ndim == 3 else 1))
    return np.concatenate(out) if out else np.zeros((0, img.shape[2] if img.ndim == 3 else 1))


def smoothstep(e0, e1, x):
    t = np.clip((np.asarray(x, np.float64) - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def save_grey(path, a, lo: float = 0.0, hi: float = 1.0) -> None:
    from PIL import Image
    Image.fromarray(np.clip((np.asarray(a, float) - lo) / (hi - lo) * 255, 0, 255).round().astype(np.uint8)).save(path)
