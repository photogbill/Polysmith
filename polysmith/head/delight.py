"""mesh.delight: a portrait's own lighting taken out before it is painted onto a head (section 5.1, H5).

Two routes, chosen per connection like every optional ability:

  comfy   the `picture.delight` ability: a model that splits a picture into base colour and the rest, run in a ComfyUI.
          No workflow ships for it yet (section 2): ComfyUI 0.44's own nodes include a Marigold V2 post-process step,
          so ComfyUI's own template for it is the first to try once its weights' licence has been read.
  rule    (no ComfyUI) the broad light is measured on the skin and divided out: the skin's log-brightness is smoothed
          with a mask-normalised blur wide enough to hold no detail (a quarter of the face's width), and each skin pixel
          is lifted or lowered by 70% of its difference from the mean (within 0.75 to 1.35), feathered softly off the
          skin. This is the old homomorphic and retinex idea
          (Stockham 1972; Land and McCann 1971), applied to the skin only so that hair, eyes and background do not bleed
          in. It takes out a key light's slope across the face and the soft shadow under the jaw; it cannot take out a
          hard cast shadow, and it leaves the skin's own colour changes (lips, flush) alone because those are fine-scale.
          The spherical-harmonic lighting fits described in some face papers were not used: a search found several
          patents on removing lighting that way (ledger, polysmith_delight_rule).

    rule_delight(rgb, landmarks_2d) -> {"rgb": uint8 picture, "gain": float picture, "skin": bool picture, "numbers"}
"""
from __future__ import annotations

import numpy as np

from ..geom import raster

FACE_OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149,
             150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
GAIN_LIMIT = (0.75, 1.35)
STRENGTH = 0.7          # a share of the measured light taken out: the skin's own colour changes are broad too


def _srgb_to_lin(x):
    x = x / 255.0
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def _lin_to_srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - 0.055) * 255.0


def _blur(img: np.ndarray, sigma: float) -> np.ndarray:
    from scipy.ndimage import gaussian_filter
    return gaussian_filter(img, sigma, mode="nearest")


def _poly_mask(h: int, w: int, pts: np.ndarray) -> np.ndarray:
    from PIL import Image, ImageDraw
    im = Image.new("L", (w, h), 0)
    ImageDraw.Draw(im).polygon([tuple(map(float, p)) for p in pts], fill=255)
    return np.asarray(im) > 0


def skin_mask(rgb: np.ndarray, lm: np.ndarray, parts: bool = False):
    """Skin in the picture: the face oval (grown down over the neck) where the colour is like the cheeks' and nose's."""
    h, w = rgb.shape[:2]
    oval = lm[FACE_OVAL]
    face = _poly_mask(h, w, oval)
    fw = float(np.ptp(oval[:, 0]))
    chin = lm[152]
    neck = _poly_mask(h, w, np.array([[chin[0] - 0.45 * fw, chin[1] - 0.15 * fw], [chin[0] + 0.45 * fw, chin[1] - 0.15 * fw],
                                      [chin[0] + 0.45 * fw, chin[1] + 0.55 * fw], [chin[0] - 0.45 * fw, chin[1] + 0.55 * fw]]))
    region = face | neck
    samp = []
    for k in (205, 425, 4, 151, 50, 280):
        x, y = np.clip(lm[k].round().astype(int), 0, [w - 1, h - 1])
        samp.append(rgb[max(0, y - 4): y + 5, max(0, x - 4): x + 5].reshape(-1, 3))
    s = np.concatenate(samp).astype(float)
    mu, cov = s.mean(0), np.cov(s.T) + np.eye(3) * 60.0
    d = rgb.reshape(-1, 3).astype(float) - mu
    m = np.sqrt(np.einsum("ij,jk,ik->i", d, np.linalg.inv(cov), d)).reshape(h, w)
    like = (m < 4.5) & (rgb.mean(2) > 0.35 * mu.mean())
    if parts:
        return {"oval": face, "region": region, "skin": region & like}
    return region & like


def rule_delight(rgb: np.ndarray, lm: np.ndarray, sigma_share: float = 1 / 4, strength: float = STRENGTH) -> dict:
    rgb = np.asarray(rgb[..., :3])
    h, w = rgb.shape[:2]
    skin = skin_mask(rgb, lm)
    if skin.sum() < 500:
        raise ValueError("too little skin found in the portrait to measure its light")
    lin = _srgb_to_lin(rgb.astype(np.float64))
    lum = np.maximum(lin @ np.array([0.2126, 0.7152, 0.0722]), 1e-4)
    logl = np.log(lum)
    fw = float(np.ptp(lm[FACE_OVAL][:, 0]))
    sigma = max(4.0, fw * sigma_share)
    msk = skin.astype(np.float64)
    num = _blur(logl * msk, sigma)
    den = _blur(msk, sigma)
    low = num / np.maximum(den, 1e-6)
    mean = float((logl * msk).sum() / msk.sum())
    gain = np.exp(mean - low)
    gain = np.clip(gain, *GAIN_LIMIT)
    soft = _blur(msk, sigma * 0.6)
    feather = np.clip(soft / max(float(np.percentile(soft[skin], 60)), 1e-6), 0, 1)   # full on the skin, fading softly off it
    g = 1 + strength * (gain - 1) * feather
    out = _lin_to_srgb(lin * g[..., None])
    before = float(np.std(low[skin]))
    after_low = _blur(np.log(np.maximum(_srgb_to_lin(out) @ np.array([0.2126, 0.7152, 0.0722]), 1e-4)) * msk, sigma) / \
        np.maximum(den, 1e-6)
    after = float(np.std(after_low[skin]))
    return {"rgb": np.clip(np.round(out), 0, 255).astype(np.uint8), "gain": g, "skin": skin,
            "numbers": {"skin_pixels": int(skin.sum()), "blur_px": round(sigma, 1),
                        "broad_light_spread_before": round(before, 4), "broad_light_spread_after": round(after, 4),
                        "gain_range": [round(float(g[skin].min()), 3), round(float(g[skin].max()), 3)]}}
