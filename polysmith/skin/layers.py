"""Phase 8, builds 8b, 8d and 8e (block B of build F): skin colour as layers, the states, the profiles and the tiers.

K8  pigment   each texel's colour split into melanin, blood and shading in optical density (the colour's negative
              log): two fixed absorbance directions, one for melanin and one for blood, and grey for shading, solved per
              texel (after Tsumura et al. 2003; the directions written here from the absorbance curves' shape: melanin
              absorbs more toward blue, blood most in green). A tone, a tan, a flush or pallor are changes of two
              numbers, and colours made by rule scale with the person's own tone, never with a fixed "skin colour".
K10 regions   warmer cheeks, nose, ears and knuckles, cooler jaw and under the eyes, as blood not paint, light-handed,
              under the portrait's own colour where the portrait sees.
K11 make-up   what the face wears found as departure from its own skin (the skin's pigment carried in from round it)
              in the lips, lids and cheeks: a layer of its own (colour, how much, roughness); the lid's margin takes
              skin and shadow colour only (the lashes are cards); `none` gives the bare face from the same bake.
K12 features  small dark marks (moles, freckles) found against the skin round them and kept sharp through every step.
K17 states    flush, pallor, sweat, tears, grime, a bruise, sun: each a region mask (packed into the channels of two
              pictures) and one strength a game turns.
K21 tiers     which layers each tier ships, packed, and their memory.
K22 profiles  `human` (the default), `synthetic` (seams, an even sheen, no pores and no blood), `as_made` (measured,
              never changed).

No rule here looks for a light skin: every threshold is relative to the person's own skin (its median and spread in
pigment space), and the tests run each rule on made skin of six tones from very light to very dark.
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage

# absorbance directions in optical density (R, G, B), unit length
MELANIN = np.array([0.42, 0.57, 0.70])
BLOOD = np.array([0.26, 0.86, 0.44])
SHADE = np.array([1.0, 1.0, 1.0]) / np.sqrt(3.0)
_B = np.stack([MELANIN / np.linalg.norm(MELANIN), BLOOD / np.linalg.norm(BLOOD), SHADE], 1)   # (3, 3)
_Binv = np.linalg.inv(_B)
OD_FLOOR = 1.0 / 255.0

PROFILES = {"human": {"blood": True, "pores": True, "region_colour": True, "makeup": True, "roughness_even": None},
            "synthetic": {"blood": False, "pores": False, "region_colour": False, "makeup": False,
                          "roughness_even": 0.35, "seams": True},
            "as_made": {"measure_only": True}}

STATES = ["flush", "pallor", "sweat", "tears", "grime", "bruise", "sun"]
STATE_RULES = {   # what a strength of 1 does, in pigment and roughness (applied by the kit's shader, and here for stills)
    "flush": {"blood": +0.25}, "pallor": {"blood": -0.6, "melanin": -0.1}, "sweat": {"roughness": -0.35, "wet": 1.0},
    "tears": {"roughness": -0.5, "wet": 1.0}, "grime": {"darken": 0.35, "roughness": +0.15},
    "bruise": {"blood": +0.6, "melanin": +0.2, "hue": "blue"}, "sun": {"melanin": +0.25, "blood": +0.15}}

TIERS = {
    "crowd": {"layers": ["base", "tone"], "sheet": 512, "pictures": ["colour"]},
    "named": {"layers": ["base", "identity", "roughness"], "sheet": 1024, "pictures": ["colour", "orm"]},
    "principal": {"layers": ["base", "identity", "pigment", "features", "make-up", "relief", "shading", "states"],
                  "sheet": 2048, "pictures": ["colour", "normal", "orm", "subsurface", "pores_tile", "pores_mask",
                                              "wrinkles_a", "wrinkles_b", "states_a", "states_b"],
                  "gameplay_leaves_out": ["wrinkles_a", "wrinkles_b"]},
    "film": {"layers": ["all"], "sheet": 4096, "pictures": ["colour", "normal", "orm", "subsurface", "pores_tile",
                                                            "pores_mask", "wrinkles_a", "wrinkles_b", "states_a",
                                                            "states_b"]},
}


# ------------------------------------------------------------------------------------------------ K8 pigment
def split(rgb: np.ndarray) -> dict:
    """rgb (..., 3) uint8 or 0..255 -> {"melanin", "blood", "shade"} (..., each a float), in optical density."""
    c = np.clip(np.asarray(rgb, float) / 255.0, OD_FLOOR, 1.0)
    od = -np.log(c)
    k = od @ _Binv.T
    return {"melanin": k[..., 0], "blood": k[..., 1], "shade": k[..., 2]}


def compose(p: dict) -> np.ndarray:
    od = np.stack([p["melanin"], p["blood"], p["shade"]], -1) @ _B.T
    return np.clip(np.exp(-od) * 255.0, 0, 255)


def tone_numbers(p: dict, mask: np.ndarray) -> dict:
    """The person's skin in pigment terms: median melanin and blood over the mask."""
    return {"melanin": float(np.median(p["melanin"][mask])), "blood": float(np.median(p["blood"][mask])),
            "shade": float(np.median(p["shade"][mask])), "melanin_spread": float(np.std(p["melanin"][mask])),
            "blood_spread": float(np.std(p["blood"][mask]))}


def retone(p: dict, d_melanin: float = 0.0, d_blood: float = 0.0, mask=None) -> dict:
    q = {k: v.copy() for k, v in p.items()}
    m = 1.0 if mask is None else mask
    q["melanin"] = q["melanin"] + d_melanin * m
    q["blood"] = q["blood"] + d_blood * m
    return q


# ------------------------------------------------------------------------------------------------ region masks
REGION_POINTS = {   # MediaPipe points; a region is everything within `radius` (a share of the eye distance) of them
    "cheeks": ([50, 280, 187, 411, 123, 352, 205, 425], 0.32),
    "nose": ([1, 4, 5, 195, 197, 6, 98, 327, 2, 64, 294], 0.20),
    "ears": ([], 0.0),
    "jaw": ([172, 397, 136, 365, 150, 379, 149, 378], 0.30),
    "chin": ([152, 175, 199, 200, 18], 0.22),
    "under_eye": ([230, 450, 229, 449, 231, 451, 117, 346], 0.16),
    "forehead": ([151, 108, 337, 9, 69, 299, 10], 0.38),
    "lips": ([61, 291, 0, 17, 13, 14, 37, 267, 84, 314, 40, 270, 91, 321], 0.11),
    "upper_lid": ([159, 386, 158, 385, 160, 387, 157, 384], 0.10),
    "lid_margin": ([33, 7, 163, 144, 145, 153, 154, 155, 133, 263, 249, 390, 373, 374, 380, 381, 382, 362], 0.04),
    # build R, R2.2: where eye make-up lies (the upper lid up to its crease, the outer corner's wing, a little under)
    "eye_shadow": ([246, 161, 160, 159, 158, 157, 173, 33, 130, 466, 388, 387, 386, 385, 384, 398, 263, 359], 0.17),
    "upper_lip": ([0, 37, 267, 164, 393, 167], 0.14),
    "brows": ([70, 63, 105, 66, 107, 300, 293, 334, 296, 336], 0.13),
    "inner_eye": ([133, 362], 0.07),
}


def region_masks(X: np.ndarray, P: np.ndarray, tpl_vid: np.ndarray, io: float, ears: np.ndarray | None = None,
                 texel_vertex_weight=None) -> dict:
    """Soft masks (0..1) per point of X (the sheet's texels on the surface): 1 within the region's radius, falling to 0
    over half as much again. `ears`: a per-texel ear mask when the head has one."""
    from scipy.spatial import cKDTree
    out = {}
    for name, (pts, rad) in REGION_POINTS.items():
        ids = [tpl_vid[k] for k in pts if tpl_vid[k] >= 0]
        if not ids:
            out[name] = np.zeros(len(X)) if ears is None or name != "ears" else ears.astype(float)
            continue
        d = cKDTree(P[ids]).query(X)[0] / max(io, 1e-9)
        x = np.clip(1.0 - (d - rad) / (0.5 * rad), 0, 1)
        out[name] = x * x * (3 - 2 * x)
    if ears is not None:
        out["ears"] = ears.astype(float)
    return out


# ------------------------------------------------------------------------------------------------ K10
REGION_BLOOD = {"cheeks": +0.08, "nose": +0.07, "ears": +0.08, "jaw": -0.04, "under_eye": -0.05, "chin": +0.03}


def region_colour(p: dict, masks: dict, portrait_w: np.ndarray, amount: float = 1.0) -> tuple[dict, dict]:
    """Blood by region, light-handed, scaled by the person's own blood spread so a darker or redder skin gets the
    same visible change, laid only where the portrait does not already show the face's own colour."""
    sk = np.ones_like(p["blood"], bool)
    spread = max(float(np.std(p["blood"][sk])), 0.02)
    q = {k: v.copy() for k, v in p.items()}
    keep = 1.0 - np.clip(portrait_w, 0, 1)
    used = {}
    for r, db in REGION_BLOOD.items():
        if r not in masks:
            continue
        delta = db * amount * (spread / 0.05) * masks[r] * keep
        q["blood"] = q["blood"] + delta
        used[r] = round(float(db * amount * spread / 0.05), 4)
    return q, used


# ------------------------------------------------------------------------------------------------ K11, K12
def skin_fill(p: dict, keep: np.ndarray, have: np.ndarray, sigma: float) -> dict:
    """The skin's pigment carried into the texels `keep` leaves out (a normalised blur of the kept skin): what the
    skin would be there with nothing worn on it. Shading is carried the same way."""
    out = {}
    w = ndimage.gaussian_filter((keep & have).astype(float), sigma)
    for k in ("melanin", "blood", "shade"):
        v = ndimage.gaussian_filter(np.where(keep & have, p[k], 0.0), sigma)
        out[k] = np.where(w > 1e-4, v / np.maximum(w, 1e-4), p[k])
    return out


def features(p: dict, have: np.ndarray, skin_mask: np.ndarray, sigma_px: float) -> np.ndarray:
    """Small dark marks against the skin round them (moles, freckles): melanin over its own neighbourhood by more than
    three times the skin's own spread, in spots no bigger than ~2.5 sigma. A soft mask, kept sharp later."""
    mel = p["melanin"]
    local = ndimage.median_filter(np.where(have, mel, np.median(mel[have])), size=int(max(5, sigma_px * 4)) | 1)
    spread = max(float(np.std((mel - local)[skin_mask & have])), 1e-3)
    spot = (mel - local) > 3.0 * spread
    lab, n = ndimage.label(spot & skin_mask)
    if n:
        sizes = ndimage.sum(np.ones_like(mel), lab, range(1, n + 1))
        small = np.isin(lab, 1 + np.nonzero(sizes <= np.pi * (2.5 * sigma_px) ** 2)[0])
    else:
        small = np.zeros_like(spot)
    return ndimage.gaussian_filter(small.astype(float), 0.7)


def makeup(rgb: np.ndarray, p: dict, masks: dict, have: np.ndarray, sigma_px: float, feat: np.ndarray | None = None) -> dict:
    """K11. Where make-up may be (lips, upper lids and their margin, cheeks for blush, under the eye for liner), the
    colour's departure from the skin carried in from round it, beyond the skin's own spread, is make-up. Returns the
    layer (rgba: its colour and how much), the bare colour (the skin carried in where make-up was), its roughness."""
    zone = np.clip(masks["lips"] + masks["upper_lid"] + masks["lid_margin"] + 0.6 * masks["cheeks"] +
                   0.6 * masks["under_eye"], 0, 1)
    keep = (zone < 0.05) & (masks["brows"] < 0.05) & have          # never carry a brow's hairs into a bare lid
    if feat is not None:
        keep &= feat < 0.3
    fill = skin_fill(p, keep, have, sigma_px * 3)
    lab = _lab(rgb)
    lab_f = _lab(compose(fill))
    de = np.linalg.norm(lab - lab_f, axis=-1)
    base_spread = float(np.percentile(de[keep], 90)) if keep.any() else 6.0
    alpha = np.clip((de - base_spread) / max(base_spread * 2.0, 6.0), 0, 1) * zone
    if feat is not None:
        alpha = alpha * (1.0 - np.clip(feat * 2, 0, 1))      # a mole is not make-up
    alpha = ndimage.gaussian_filter(alpha, 0.8)
    # the lid's margin takes skin and shadow colour only: anything darker there than its own skin's shadow is liner
    bare = rgb.astype(float) * (1 - alpha[..., None]) + compose(fill) * alpha[..., None]
    layer = np.zeros(rgb.shape[:2] + (4,), np.uint8)
    layer[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    layer[..., 3] = np.clip(alpha * 255, 0, 255).astype(np.uint8)
    rough = np.where(masks["lips"] * alpha > 0.3, 0.35, 0.55)
    return {"layer": layer, "alpha": alpha, "bare": np.clip(bare, 0, 255), "roughness": rough,
            "share": round(float((alpha > 0.3)[have].mean()), 4), "skin_spread_de": round(base_spread, 2)}


EYE_MAKEUP_DARKEST = 0.22      # the make-up may take a channel down to this share of the skin under it, no further
LIP_SHARE = 0.85               # how much of the portrait's own lip colour is laid over the bare lips


def makeup_from_portrait(bare: np.ndarray, psheet: np.ndarray, pweight: np.ndarray, masks: dict, have: np.ndarray,
                         sigma_px: float, feat: np.ndarray | None = None) -> dict:
    """Build R, R2.2 (K11 from the portrait). The head's own sheet no longer carries the portrait's eye make-up (the
    lids are coloured from the skin beside them, block R1), so it is read from the portrait itself, laid on the sheet
    (`psheet`, every texel it sees, `pweight` by facing): in the eye make-up's region, its departure from the
    portrait's own skin carried in from round it (a ratio per channel in linear light, so the make-up keeps its hue on
    whatever skin it is laid over and never depends on the portrait's light), beyond the skin's own spread.
    Returns the layer (rgba over `bare`), its alpha, and the made-up colour. Lashes stay on their cards: hair-thin dark
    lines in the portrait's lash line are held to liner's darkness (EYE_MAKEUP_DARKEST), never black."""
    zone = np.clip(masks["eye_shadow"] + masks["lid_margin"] + 0.5 * masks["under_eye"] * masks["eye_shadow"], 0, 1)
    zone = zone * (1.0 - np.clip(masks["brows"] * 2.0, 0, 1)) * np.clip(pweight * 1.4, 0, 1)
    seen = have & (pweight > 0.5)
    ring = seen & (zone < 0.05) & (masks["brows"] < 0.05) & (masks["lips"] < 0.05) & \
        (ndimage.gaussian_filter(zone, sigma_px * 2) > 0.02)
    if feat is not None:
        ring &= feat < 0.3
    lin = lambda c: (np.clip(c, 0, 255) / 255.0) ** 2.2          # noqa: E731
    pl = lin(psheet)
    w = ndimage.gaussian_filter(ring.astype(float), sigma_px * 3)
    fill = np.stack([ndimage.gaussian_filter(np.where(ring, pl[..., c], 0.0), sigma_px * 3) for c in range(3)], -1)
    fill = np.where(w[..., None] > 1e-4, fill / np.maximum(w[..., None], 1e-4), pl)
    lab_p = _lab(psheet)
    lab_f = _lab(np.clip(fill ** (1 / 2.2) * 255.0, 0, 255))
    de = np.linalg.norm(lab_p - lab_f, axis=-1)
    spread = float(np.percentile(de[ring], 90)) if ring.sum() > 50 else 6.0
    alpha = np.clip((de - 0.5 * spread) / max(spread, 4.0), 0, 1) * zone
    if feat is not None:
        alpha = alpha * (1.0 - np.clip(feat * 2, 0, 1))
    alpha = ndimage.gaussian_filter(alpha, 0.8)
    ratio = np.clip(pl / np.maximum(fill, 1e-4), EYE_MAKEUP_DARKEST, 1.6)
    layer_rgb = np.clip((lin(bare) * ratio) ** (1 / 2.2) * 255.0, 0, 255)
    # the lips' colour: the portrait's own lips where it sees them squarely (lipstick is colour, not a shift of skin)
    lip_a = np.clip(masks["lips"], 0, 1) * np.clip((pweight - 0.5) * 2.5, 0, 1) * LIP_SHARE
    if lip_a.any():
        lip_rgb = np.clip(psheet, 0, 255)
        layer_rgb = np.where(lip_a[..., None] > alpha[..., None], lip_rgb, layer_rgb)
        alpha = np.maximum(alpha, lip_a)
    made = bare * (1 - alpha[..., None]) + layer_rgb * alpha[..., None]
    layer = np.zeros(bare.shape[:2] + (4,), np.uint8)
    layer[..., :3] = np.round(layer_rgb).astype(np.uint8)
    layer[..., 3] = np.clip(alpha * 255, 0, 255).astype(np.uint8)
    return {"layer": layer, "alpha": alpha, "made": made, "zone": zone,
            "share": round(float((alpha > 0.3)[have].mean()), 5), "skin_spread_de": round(spread, 2),
            "ring_texels": int(ring.sum())}


EYE_UPPER = {"L": [398, 384, 385, 386, 387, 388, 466, 263], "R": [173, 157, 158, 159, 160, 161, 246, 33]}
EYE_LOWER = {"L": [362, 382, 381, 380, 374, 373, 390, 249, 263], "R": [133, 155, 154, 153, 145, 144, 163, 7, 33]}
LINER_DARKEST = 0.2            # liner's brightness never under this share of the skin's (no black ring: block R1)
LINER_SOFT_PX = 8.0            # the liner's band softened over this many texels (the lid's points' spacing)


def measure_eye_makeup(rgb: np.ndarray, lm: np.ndarray) -> dict:
    """Build R, R2.2: the portrait's eye make-up measured round each eye, in the portrait itself (its light out), as
    numbers that are laid on the head with the head's own lids (paint_eye_makeup): the shadow on the lid up to the
    crease, the smoky line under the eye, the liner at the lash line. Each is a per-channel ratio in linear light of
    the zone's median to the skin's (the cheeks under the eyes), and a strength (how far the zone departs from the
    skin, CIE76, over the skin's own spread). The eye openings and the brows are never read; the lashes in the liner's
    band are held by LINER_DARKEST when it is laid."""
    from PIL import Image as _I, ImageDraw as _D
    from . import common as C
    rgb = np.asarray(rgb[..., :3], float)
    h, w = rgb.shape[:2]
    lm = np.asarray(lm, float)
    io = float(np.linalg.norm(lm[33] - lm[263]))
    fm = C.feature_masks(rgb.shape, lm)
    opening = ndimage.binary_dilation(fm["eyes"], iterations=max(1, int(0.03 * io)))
    lin = (np.clip(rgb, 0, 255) / 255.0) ** 2.2

    def band(pts, up: float, lo: float) -> np.ndarray:
        # the band between the lid's points moved `lo` and `up` eye distances straight up (down when negative)
        P = lm[pts]
        a = P + np.array([0.0, -lo * io])
        b = P + np.array([0.0, -up * io])
        poly = np.concatenate([a, b[::-1]])
        m = _I.new("L", (w, h), 0)
        _D.Draw(m).polygon([tuple(map(float, q)) for q in poly], fill=255)
        return np.asarray(m) > 127

    skin = np.zeros((h, w), bool)
    for k in (50, 280, 117, 346):
        x, y = lm[k]
        yy, xx = np.ogrid[:h, :w]
        skin |= (xx - x) ** 2 + (yy - y) ** 2 < (0.09 * io) ** 2
    skin &= ~fm["features"]
    out = {"io_px": round(io, 1), "zones": {}}
    if skin.sum() < 50:
        out["said"] = "no clear skin under the eyes to measure the make-up against"
        return out
    s_lin = np.median(lin[skin], 0)
    s_lab = _lab(np.median(rgb[skin], 0)[None])[0]
    # the skin's own spread, held to a skin's texture (the cheeks carry contour shading, which is not texture)
    spread = min(float(np.percentile(np.linalg.norm(_lab(rgb[skin]) - s_lab, axis=-1), 90)), 8.0)
    zones = {"shadow": (EYE_UPPER, 0.14, 0.03), "liner": (EYE_UPPER, 0.04, 0.0), "under": (EYE_LOWER, -0.08, -0.015)}
    for name, (pts, up, lo) in zones.items():
        m = np.zeros((h, w), bool)
        for side in ("L", "R"):
            m |= band(pts[side], up, lo)
        m &= ~fm["brows"]
        m &= ~opening if name != "liner" else ~fm["eyes"]
        if m.sum() < 30:
            out["zones"][name] = {"pixels": int(m.sum()), "said": "too small to read"}
            continue
        q = {"liner": 25, "shadow": 70, "under": 50}[name]      # the shadow read between the lashes, the liner at its dark
        z_lin = np.percentile(lin[m], q, axis=0)
        z_rgb = np.percentile(rgb[m], q, axis=0)
        de = float(np.linalg.norm(_lab(z_rgb[None])[0] - s_lab))
        out["zones"][name] = {"pixels": int(m.sum()), "ratio": [round(float(x), 4) for x in z_lin / np.maximum(s_lin, 1e-4)],
                              "delta_e": round(de, 2),
                              "strength": round(float(np.clip((de - spread) / max(2.0 * spread, 6.0), 0, 1)), 3)}
    out["skin_rgb"] = [round(float(x), 1) for x in np.median(rgb[skin], 0)]
    out["skin_spread_de"] = round(spread, 2)
    return out


def smooth_lids(bare: np.ndarray, masks: dict, have: np.ndarray, sigma_px: float) -> tuple[np.ndarray, np.ndarray]:
    """Build R, R2.2: the lids' and under-eye skin carried in from the skin round the eyes (its broad colour), its own
    fine texture kept (what is finer than sigma_px): hard-edged pale patches left on the lids by the bases under them
    (the template's own lid colour, the lane's fills) go. Returns (colour, the 0..1 zone it was laid in)."""
    zone = np.clip(masks["eye_shadow"] + masks["lid_margin"] + masks["upper_lid"] + 0.8 * masks["under_eye"], 0, 1)
    zone = zone * (1.0 - np.clip(masks["brows"] * 2.0, 0, 1))
    keep = have & (zone < 0.05) & (masks["brows"] < 0.05) & \
        (ndimage.gaussian_filter(zone, sigma_px * 4) > 0.01)
    w = ndimage.gaussian_filter(keep.astype(float), sigma_px * 4)
    out = bare.astype(float).copy()
    for c in range(3):
        broad = ndimage.gaussian_filter(np.where(keep, bare[..., c], 0.0), sigma_px * 4)
        broad = np.where(w > 1e-4, broad / np.maximum(w, 1e-4), bare[..., c])
        fine = bare[..., c] - ndimage.gaussian_filter(bare[..., c].astype(float), sigma_px)
        out[..., c] = bare[..., c] * (1 - zone) + (broad + 0.6 * fine) * zone
    return np.clip(out, 0, 255), zone


def paint_eye_makeup(bare: np.ndarray, measured: dict, masks: dict, amount: float = 1.0) -> dict:
    """Build R, R2.2: the measured eye make-up laid on the head with its own lids: the shadow over the upper lid to the
    crease and the outer corner's wing (upper_lid, eye_shadow), the liner at the lash lines (lid_margin), each the skin
    under it times its measured ratio (linear light; its brightness held at or above its floor, the liner's colour
    taken toward grey), by its strength. Returns the layer (rgba), alpha and the made-up colour."""
    Z = measured.get("zones") or {}
    lin = (np.clip(bare, 0, 255) / 255.0) ** 2.2
    made = lin.copy()
    alpha = np.zeros(bare.shape[:2])
    layer_lin = lin.copy()
    # the shadow over the upper lid and the outer corner's wing, never down the cheek (the under-eye zone is measured
    # and said, not laid: laid by the head's under-eye region it spread grey ovals over the cheeks); the liner along
    # both lash lines, softened along them (the lid's points are sparse, and a ring of their own blobs drew beads)
    shadow_m = np.clip(np.maximum(masks["upper_lid"], 0.7 * masks["eye_shadow"]) - 1.2 * masks["under_eye"], 0, 1)
    # the lid's points lie about a bead apart: blurred to that spacing and brought back to full where the band runs,
    # the liner is one continuous line (at 2 texels it drew as a row of beads)
    lm_ = masks["lid_margin"]
    blur = ndimage.gaussian_filter(lm_, LINER_SOFT_PX)
    top = float(np.percentile(blur[lm_ > 0.5], 50)) if (lm_ > 0.5).any() else 1.0
    liner_m = np.clip(blur / max(top, 1e-6), 0, 1) ** 1.5
    for name, mask, floor, sat in (("shadow", shadow_m, EYE_MAKEUP_DARKEST, 1.0),
                                   ("liner", liner_m, LINER_DARKEST, 0.25)):
        z = Z.get(name) or {}
        if "ratio" not in z:
            continue
        a = np.clip(mask * z["strength"] * amount, 0, 1)
        ratio = np.asarray(z["ratio"], float)
        lum = float(ratio @ np.array([0.2126, 0.7152, 0.0722]))
        ratio = lum + sat * (ratio - lum)                                  # the liner's colour taken toward grey
        ratio = np.clip(ratio * max(1.0, floor / max(lum, 1e-4)), 0.02, 1.0)   # its brightness held, never brighter
        col = lin * ratio
        made = made * (1 - a[..., None]) + col * a[..., None]
        layer_lin = np.where(a[..., None] > alpha[..., None], col, layer_lin)
        alpha = np.maximum(alpha, a)
    to8 = lambda x: np.clip(x ** (1 / 2.2) * 255.0, 0, 255)          # noqa: E731
    layer = np.zeros(bare.shape[:2] + (4,), np.uint8)
    layer[..., :3] = np.round(to8(layer_lin)).astype(np.uint8)
    layer[..., 3] = np.clip(alpha * 255, 0, 255).astype(np.uint8)
    return {"made": to8(made), "alpha": alpha, "layer": layer, "share": round(float((alpha > 0.3).mean()), 5)}


def _lab(rgb):
    from .common import srgb_to_lab
    return srgb_to_lab(np.clip(np.asarray(rgb, float), 0, 255).astype(np.uint8))


# ------------------------------------------------------------------------------------------------ K17
def state_masks(masks: dict, X: np.ndarray, P: np.ndarray, tpl_vid: np.ndarray, io: float, seed: int = 11) -> dict:
    """Each state's region (0..1 per texel). Tears: a wet path from each inner eye corner down the cheek."""
    rng = np.random.default_rng(seed)
    out = {"flush": np.clip(masks["cheeks"] + 0.6 * masks["nose"] + 0.5 * masks["ears"], 0, 1),
           "pallor": np.ones(len(X)) * 1.0 - 0.3 * masks["lips"],
           "sweat": np.clip(masks["forehead"] + masks["upper_lip"] + 0.7 * masks["nose"], 0, 1),
           "sun": np.clip(masks["nose"] + 0.8 * masks["cheeks"] + 0.6 * masks["forehead"] + 0.5 * masks["ears"], 0, 1)}
    # tears: from each inner corner straight down 0.7 eye distances, narrowing
    tears = np.zeros(len(X))
    for k in (133, 362):
        v = tpl_vid[k]
        if v < 0:
            continue
        a = P[v]
        rel = X - a
        down = -rel[:, 1]
        across = np.linalg.norm(rel[:, [0, 2]], axis=1)
        w = 0.06 * io * (1 - np.clip(down / (0.7 * io), 0, 1)) + 0.02 * io
        tears = np.maximum(tears, ((down > -0.02 * io) & (down < 0.7 * io) & (across < w)).astype(float))
    out["tears"] = ndimage.gaussian_filter1d(tears, 1.0)
    # grime: an uneven low-frequency field, heavier toward the jaw and the sides
    noise = np.sin(X @ rng.normal(0, 25.0 / io, (3, 1)))[:, 0] * 0.5 + 0.5
    out["grime"] = np.clip(noise * (0.4 + 0.6 * np.clip(masks["jaw"] + masks["cheeks"] * 0.5, 0, 1)), 0, 1)
    # a bruise: one soft blob on the cheekbone, its left
    v = tpl_vid[280] if tpl_vid[280] >= 0 else tpl_vid[50]
    d = np.linalg.norm(X - P[v], axis=1) / io
    out["bruise"] = np.clip(1 - d / 0.22, 0, 1) ** 1.5
    return out


def apply_state(p: dict, rough: np.ndarray, name: str, mask: np.ndarray, strength: float):
    """What the kit's shader does, done here for the gate's stills: (pigment, roughness) with a state turned up."""
    r = STATE_RULES[name]
    q = {k: v.copy() for k, v in p.items()}
    m = mask * strength
    q["blood"] = q["blood"] + r.get("blood", 0.0) * m
    q["melanin"] = q["melanin"] + r.get("melanin", 0.0) * m
    if r.get("darken"):
        q["shade"] = q["shade"] + r["darken"] * m
    if r.get("hue") == "blue":
        q["melanin"] = q["melanin"] + 0.1 * m
    rr = np.clip(rough + r.get("roughness", 0.0) * m, 0.05, 1.0)
    return q, rr


def pack(masks: dict, names: list[str]) -> list[np.ndarray]:
    """Masks into the channels of as few RGBA pictures as hold them (4 a picture), in the order named."""
    out = []
    for i in range(0, len(names), 4):
        chunk = names[i:i + 4]
        img = np.zeros(masks[chunk[0]].shape + (4,), np.uint8)
        for c, n in enumerate(chunk):
            img[..., c] = np.clip(masks[n] * 255, 0, 255).astype(np.uint8)
        if len(chunk) < 4:
            img[..., 3] = 255 if len(chunk) <= 3 else img[..., 3]
        out.append(img)
    return out


# ------------------------------------------------------------------------------------------------ K21
def tier_memory(tier: str, square: int | None = None) -> dict:
    T = TIERS[tier]
    s = int(square or T["sheet"])
    each = s * s * 4 * 4 // 3                       # RGBA with its mipmaps, uncompressed
    n = len(T["pictures"])
    small = sum(1 for x in T["pictures"] if x.startswith("pores_tile"))
    mb = ((n - small) * each + small * (512 * 512 * 4 * 4 // 3)) / 1e6
    budget = {"crowd": 16, "named": 32, "principal": 256, "film": 256}.get(tier)     # as gate_head.WEIGHT_BUDGET
    return {"tier": tier, "layers": T["layers"], "pictures": T["pictures"], "sheet": s, "texture_mb_uncompressed": round(mb, 1),
            "budget_mb": budget, "within_budget": budget is None or mb <= budget,
            "gameplay_leaves_out": T.get("gameplay_leaves_out", [])}


# ------------------------------------------------------------------------------------------------ made skin
SIX_TONES = {"very_light": (236, 206, 188), "light": (224, 180, 150), "medium": (198, 145, 110),
             "tan": (168, 116, 82), "brown": (120, 80, 56), "very_dark": (70, 46, 34)}


def made_skin(tone: tuple, size: int = 256, seed: int = 0) -> np.ndarray:
    """A made patch of skin of one tone: fine variation in melanin and blood (never a fixed colour offset)."""
    rng = np.random.default_rng(seed)
    p = split(np.full((size, size, 3), tone, float))
    m = ndimage.gaussian_filter(rng.normal(0, 1, (size, size)), 1.5)
    b = ndimage.gaussian_filter(rng.normal(0, 1, (size, size)), 3.0)
    p["melanin"] = p["melanin"] * (1 + 0.04 * m)
    p["blood"] = p["blood"] + 0.02 * b
    return compose(p)
