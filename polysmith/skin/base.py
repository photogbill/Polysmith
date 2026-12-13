"""skin.base (K5): the base layer, and the portrait laid over it.

The base layer is real skin texture everywhere: one of MakeHuman's CC0 skin sheets (templates/makehuman, ledger
makehuman_assets), carried once onto the head template's own layout and kept in local/cache/skin_base/. Carried by
surface: MakeHuman's head is laid onto the template by its landmarks (a similarity, then a thin-plate spline in 3D,
moves held to 2 cm), and every texel of the template's sheet takes the colour of the nearest point of MakeHuman's skin
there. What MakeHuman painted on its skin that is not skin (brows, lip colour, a shaded crease) is taken back to the
skin round it, and its broad shading (MakeHuman painted some: muscle on the neck, a lit forehead) is flattened, so
the base gives the skin's fine texture (pores, fine marks, under about 4 mm) and nothing else. The sheet chosen is the one of the person's age (young unless the
asset says middleage or old: an older sheet brings its wrinkles) nearest the person's tone; it is then toned to the
person (skin.tone, K6).

Over it, the portrait (its light taken out by skin.delight, pinned by skin.pin) where it sees the head squarely, with
a wide soft edge: the weight is full within 30 degrees of facing the portrait's camera and nothing past 62, gated to
what is skin (or a feature: brows, lips) in the portrait, never the eye openings, and eased in from its edges. The
broad colour difference between the two where the portrait sees is carried a little way out (a colour shift, never
texture), so the base meets the portrait in tone. No blur-fill anywhere: what the portrait does not see is base skin.
Neck, ears, the scalp under the hair and the back of the head are base skin.

    choose(tone) -> name of the MakeHuman skin nearest the tone
    carried(t, skin_name, W, H, say) -> (sheet uint8 H x W x 3, have bool H x W)
    compose(...) -> {"base", "weight", "numbers"}
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .. import paths
from . import common as C

MH_SKINS = "makehuman/files/makehuman_system_assets/skins"
SKIP = ("toon", "special_suit")
FULL_DEG, NONE_DEG = 30.0, 62.0
EDGE_SHARE = 0.025                 # the portrait's edge eased in over this share of the sheet's height
MATCH_SHARE = 0.08                 # the colour shift's reach, a share of the sheet's height
MOVE_CAP_M = 0.02
FLAT_SHARE = 1 / 60                # the base keeps what is finer than this share of the sheet's height
SHIFT_CAP = 12.0                   # CIELAB units


def _cache() -> Path:
    return paths.ensure(paths.cache() / "skin_base")


def skins() -> list[dict]:
    from ..head import template as tm
    base = tm.folder("makehuman").parent / MH_SKINS if (tm.folder("makehuman").parent / MH_SKINS).is_dir() \
        else paths.root() / "templates" / MH_SKINS
    out = []
    for d in sorted(base.iterdir()) if base.is_dir() else []:
        if not d.is_dir() or any(s in d.name for s in SKIP):
            continue
        pngs = [p for p in d.glob("*.png") if "diffuse" in p.name.lower()]
        if pngs:
            out.append({"name": d.name, "file": pngs[0]})
    return out


def _mh():
    from ..head import template as tm
    return tm.load("makehuman")


def _skin_uv_faces(mh):
    from ..head import bake as hb
    fi = hb.skin_faces(mh)
    return fi


def skin_colours(say=None) -> dict:
    """The median colour (CIELAB) of each MakeHuman skin over MakeHuman's face, kept in the cache."""
    from PIL import Image
    from ..head import render
    cp = _cache() / "mh_skin_colours.json"
    have = json.loads(cp.read_text(encoding="utf-8")) if cp.is_file() else {}
    sk = skins()
    if all(s["name"] in have for s in sk):
        return have
    mh = _mh()
    fi = _skin_uv_faces(mh)
    face_part = mh["parts"]["face"]
    sel = np.isin(mh["F"][fi, 0], face_part)
    uv = mh["UV"][mh["FT"][fi[sel]]].reshape(-1, 2)
    for s in sk:
        if s["name"] in have:
            continue
        img = np.asarray(Image.open(s["file"]).convert("RGB"))
        col = render.sample(img, uv[:, 0], 1 - uv[:, 1])[:, :3]
        have[s["name"]] = [round(float(x), 2) for x in np.median(C.srgb_to_lab(col), 0)]
        if say:
            say(f"skin.base: {s['name']} measured")
    cp.write_text(json.dumps(have, indent=1), encoding="utf-8")
    return have


AGES = ("young", "middleage", "old")


def choose(tone: dict, age: str = "young", say=None) -> dict:
    """The MakeHuman skin of that age nearest the tone (an older sheet carries its wrinkles into the base)."""
    cols = skin_colours(say)
    if age in AGES:
        cols = {k: v for k, v in cols.items() if k.startswith(age + "_")} or cols
    want = np.asarray(tone["lab"], float)
    best = min(cols, key=lambda k: float(np.linalg.norm((np.asarray(cols[k]) - want) * [0.6, 1.0, 1.0])))
    return {"name": best, "age": age, "lab": cols[best], "delta_e_to_tone": round(C.delta_e(C.lab_to_srgb(np.asarray(cols[best])),
                                                                                    C.lab_to_srgb(want)), 2)}


def _align(t, mh):
    """MakeHuman's skin vertices laid onto template t: a similarity on the landmarks both have, then a thin-plate
    spline in 3D on what is left, each move held to MOVE_CAP_M."""
    from scipy.interpolate import RBFInterpolator
    from ..head import fit as hf, landmarks as lmk
    a, b = lmk.template_points(mh), lmk.template_points(t)
    wa, wb = np.asarray(a["weight"]), np.asarray(b["weight"])
    use = np.nonzero((wa[:468] > 0) & (wb[:468] > 0))[0]
    A, B = np.asarray(a["points"], float)[use], np.asarray(b["points"], float)[use]
    s, R, tt = hf.similarity(A, B)
    P = hf.apply(s, R, tt, mh["P"])
    A2 = hf.apply(s, R, tt, A)
    if t.get("name") == mh.get("name"):
        return P, {"landmarks": int(len(use)), "scale": round(s, 4), "spline": False}
    rbf = RBFInterpolator(A2, B - A2, kernel="thin_plate_spline", smoothing=1e-4)
    D = rbf(P)
    n = np.linalg.norm(D, axis=1, keepdims=True)
    D = D * np.minimum(1.0, MOVE_CAP_M / np.maximum(n, 1e-9))
    res = np.linalg.norm(A2 + rbf(A2) - B, axis=1)
    return P + D, {"landmarks": int(len(use)), "scale": round(s, 4), "spline": True,
                   "landmark_residual_mm": round(float(res.mean()) * 1000, 2)}


def _nearest_on(TP, TF, X, tree=None):
    """For points X: the nearest triangle of (TP, TF) by its middle, the barycentric weights of X's foot on its plane
    (clamped into it), and the distance to that foot."""
    from scipy.spatial import cKDTree
    tree = tree or cKDTree(TP[TF].mean(1))
    _d, j = tree.query(X, k=1)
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
    return j, bb, np.linalg.norm(Y - X, axis=1)


def _skin_only(sheet, have, W, H):
    """What is not skin in a skin sheet (brows, lip colour, painted creases) taken back to the skin round it."""
    lab = C.srgb_to_lab(sheet)
    use = have.astype(float)
    sig = max(4.0, H / 120)
    for _ in range(2):
        mu, _d = C.fast_masked_mean(lab, use, sig)
        dev = np.abs(lab - mu)
        odd = (dev[..., 0] > 9) | (np.hypot(dev[..., 1], dev[..., 2]) > 7)
        use = have & ~odd
    mu, _d = C.fast_masked_mean(lab, use, sig)
    dev = lab - mu
    k = np.clip(np.maximum(np.abs(dev[..., 0]) / 9.0, np.hypot(dev[..., 1], dev[..., 2]) / 7.0) - 0.6, 0, 1)
    out = lab - dev * k[..., None]
    return np.clip(C.lab_to_srgb(out), 0, 255), float((k > 0.5)[have].mean())


def carried(t: dict, skin_name: str, W: int, H: int, say=None):
    """The named MakeHuman skin on template t's sheet (W x H), made once and kept in local/cache/skin_base/."""
    from PIL import Image
    from ..head import bake as hb, render
    stem = f"{t['name']}__{skin_name}__{W}x{H}"
    cp, mp, jp = _cache() / f"{stem}.png", _cache() / f"{stem}_have.png", _cache() / f"{stem}.json"
    if cp.is_file() and mp.is_file():
        return np.asarray(Image.open(cp).convert("RGB")), np.asarray(Image.open(mp)) > 0, \
            (json.loads(jp.read_text(encoding="utf-8")) if jp.is_file() else {})
    src = next((s for s in skins() if s["name"] == skin_name), None)
    if src is None:
        raise FileNotFoundError(f"no MakeHuman skin {skin_name!r} under templates/{MH_SKINS}")
    if say:
        say(f"skin.base: carrying {skin_name} onto {t['name']}'s layout ({W} x {H}), once")
    mh = _mh()
    Pm, info = _align(t, mh)
    fi = _skin_uv_faces(mh)
    TF = mh["F"][fi]
    TUV = mh["UV"][mh["FT"][fi]]
    img = np.asarray(Image.open(src["file"]).convert("RGB"))
    tx = hb.texel_map(t, W, H)
    from scipy.spatial import cKDTree
    tree = cKDTree(Pm[TF].mean(1))
    n = len(tx["face"])
    col = np.zeros((n, 3), np.float32)
    dist = np.zeros(n, np.float32)
    for a in range(0, n, 400000):
        sl = slice(a, min(n, a + 400000))
        X = np.einsum("ij,ijk->ik", tx["w"][sl], t["P"][t["F"][tx["face"][sl]]])
        j, bb, dd = _nearest_on(Pm, TF, X, tree)
        uv = np.einsum("ij,ijk->ik", bb, TUV[j])
        col[sl] = render.sample(img, uv[:, 0], 1 - uv[:, 1])[:, :3]
        dist[sl] = dd
    sheet = np.zeros((H, W, 3), np.float32)
    have = np.zeros((H, W), bool)
    sheet[tx["ys"], tx["xs"]] = col
    have[tx["ys"], tx["xs"]] = True
    clean, odd_share = _skin_only(sheet, have, W, H)
    clean = hb._bleed(clean.astype(np.float32), have, 8)
    out = np.clip(np.round(clean), 0, 255).astype(np.uint8)
    info.update({"skin": skin_name, "file": str(Path(src["file"]).relative_to(paths.root())).replace("\\", "/")
                 if str(src["file"]).startswith(str(paths.root())) else str(src["file"]),
                 "texels": int(n), "distance_mm_p95": round(float(np.percentile(dist, 95)) * 1000, 1),
                 "not_skin_taken_back_share": round(odd_share, 4)})
    Image.fromarray(out).save(cp)
    Image.fromarray(have.astype(np.uint8) * 255).save(mp)
    jp.write_text(json.dumps(info, indent=1), encoding="utf-8")
    return out, have, info


def portrait_gate(rgb, lm, tone: dict) -> np.ndarray:
    """0..1 in the portrait (before pinning): where it may be laid on the head. The face only (its oval grown by 2% of
    its width; the neck, the ears and the hairline are base skin), skin or a feature (brows, lips, nostrils), never
    the eye openings, and only skin lit like the person's tone: skin darker than the tone by more than 8 in lightness
    (CIELAB) fades out by 18 (a shadow the light-out left, hair's shade at the face's side) and takes the base."""
    from scipy.ndimage import binary_dilation
    from ..head import bake as hb, delight as hd
    rgb = np.asarray(rgb[..., :3])
    lm = np.asarray(lm, float)
    h, w = rgb.shape[:2]
    fw = C.face_width(lm)
    parts = hd.skin_mask(rgb, lm, parts=True)
    fm = C.feature_masks(rgb.shape, lm)
    oval = C.poly_mask(h, w, lm[C.FACE_OVAL], 0.02 * fw)
    feats = (fm["brows"] | fm["lips"] | fm["nostrils"]) & fm["oval"]
    skin = binary_dilation(parts["skin"], iterations=max(1, int(0.01 * fw))) & oval
    L = C.srgb_to_lab(rgb.astype(np.float64))[..., 0]
    lit = C.smoothstep(-18.0, -8.0, L - float(tone["lab"][0]))
    g = np.where(feats, 1.0, skin * lit) * ~hb.eye_openings(lm, (h, w))
    return np.clip(C.blur(g, max(1.0, 0.006 * fw)), 0, 1)


def portrait_on_sheet(t, P, portrait, cam, W: int, H: int, chunk: int = 400000, keep=None) -> tuple:
    """Build R, R2.2: the pinned portrait sampled at every texel of the sheet that its camera sees (front-facing within
    NONE_DEG, not hidden), with no skin gate: what the portrait shows there, make-up included. `keep`: 0..1 in the
    portrait, multiplied into the weight (the eye openings left out). Returns (colour H x W x 3 float, weight H x W 0..1
    by facing and visibility, the texel map)."""
    from ..geom import cameras
    from ..head import bake as hb, render, template as tm
    tx = hb.texel_map(t, W, H)
    F = t["F"]
    N = tm.vertex_normals(P, F)
    n = len(tx["face"])
    w0 = np.zeros(n, np.float32)
    pc = np.zeros((n, 3), np.float32)
    show = tm.faces_of(t, t["meshes"]["Head"] + t["meshes"]["Eye_L"] + t["meshes"]["Eye_R"])
    _fa, depth = cameras.id_buffer(P, F[show], cam)
    _r, _u, fwd = cameras.basis(cam)
    S = int(cam["size"])
    hgt, wid = portrait.shape[:2]
    head_size = float(np.ptp(P[t["skin"], 1]))
    cos_full, cos_none = np.cos(np.radians(FULL_DEG)), np.cos(np.radians(NONE_DEG))
    for a in range(0, n, chunk):
        sl = slice(a, min(n, a + chunk))
        w = tx["w"][sl]
        fidx = tx["face"][sl]
        X = np.einsum("ij,ijk->ik", w, P[F[fidx]])
        Nx = np.einsum("ij,ijk->ik", w, N[F[fidx]])
        Nx /= np.maximum(np.linalg.norm(Nx, axis=1, keepdims=True), 1e-12)
        scr = cameras.project(X, cam)
        ix = np.clip(scr[:, 0].astype(np.int64), 0, S - 1)
        iy = np.clip(scr[:, 1].astype(np.int64), 0, S - 1)
        inside = (scr[:, 0] >= 0) & (scr[:, 1] >= 0) & (scr[:, 0] < wid) & (scr[:, 1] < hgt)
        dmin = np.minimum.reduce([depth[np.clip(iy + dy, 0, S - 1), np.clip(ix + dx, 0, S - 1)]
                                  for dy in (-1, 0, 1) for dx in (-1, 0, 1)])
        visible = inside & (scr[:, 2] - dmin < 0.012 * head_size)
        w0[sl] = C.smoothstep(cos_none, cos_full, -(Nx @ fwd)) * visible
        if keep is not None:
            px = np.clip(scr[:, 0].astype(int), 0, wid - 1)
            py = np.clip(scr[:, 1].astype(int), 0, hgt - 1)
            w0[sl] *= np.asarray(keep, np.float32)[py, px]
        pc[sl] = render.sample(portrait, scr[:, 0] / wid, scr[:, 1] / hgt)[:, :3]
    col = np.zeros((H, W, 3), np.float32)
    wt = np.zeros((H, W), np.float32)
    col[tx["ys"], tx["xs"]] = pc
    wt[tx["ys"], tx["xs"]] = w0
    return col, wt, tx


def compose(t, P, tier, base_sheet, have, tone, portrait, gate_pic, cam, say=None, chunk: int = 400000) -> dict:
    """The base sheet toned to the person, the portrait over it where it sees squarely.
    portrait: the pinned, delit portrait (uint8); gate_pic: 0..1 in the same picture, where it shows skin or a feature
    (never the eye openings); cam: the portrait's camera."""
    from ..geom import cameras
    from ..head import bake as hb, render, template as tm
    H, W = base_sheet.shape[:2]
    tx = hb.texel_map(t, W, H)
    F = t["F"]
    N = tm.vertex_normals(P, F)
    n = len(tx["face"])
    w0 = np.zeros(n, np.float32)
    pc = np.zeros((n, 3), np.float32)
    show = tm.faces_of(t, t["meshes"]["Head"] + t["meshes"]["Eye_L"] + t["meshes"]["Eye_R"])
    _fa, depth = cameras.id_buffer(P, F[show], cam)
    _r, _u, fwd = cameras.basis(cam)
    S = int(cam["size"])
    hgt, wid = portrait.shape[:2]
    head_size = float(np.ptp(P[t["skin"], 1]))
    edge = np.clip(np.minimum(np.minimum(np.arange(hgt), hgt - 1 - np.arange(hgt))[:, None],
                              np.minimum(np.arange(wid), wid - 1 - np.arange(wid))[None, :]) / (0.04 * max(hgt, wid)), 0, 1)
    gate = np.clip(gate_pic, 0, 1) * edge
    cos_full, cos_none = np.cos(np.radians(FULL_DEG)), np.cos(np.radians(NONE_DEG))
    for a in range(0, n, chunk):
        sl = slice(a, min(n, a + chunk))
        w = tx["w"][sl]
        fidx = tx["face"][sl]
        X = np.einsum("ij,ijk->ik", w, P[F[fidx]])
        Nx = np.einsum("ij,ijk->ik", w, N[F[fidx]])
        Nx /= np.maximum(np.linalg.norm(Nx, axis=1, keepdims=True), 1e-12)
        scr = cameras.project(X, cam)
        ix = np.clip(scr[:, 0].astype(np.int64), 0, S - 1)
        iy = np.clip(scr[:, 1].astype(np.int64), 0, S - 1)
        inside = (scr[:, 0] >= 0) & (scr[:, 1] >= 0) & (scr[:, 0] < wid) & (scr[:, 1] < hgt)
        dmin = np.minimum.reduce([depth[np.clip(iy + dy, 0, S - 1), np.clip(ix + dx, 0, S - 1)]
                                  for dy in (-1, 0, 1) for dx in (-1, 0, 1)])
        visible = inside & (scr[:, 2] - dmin < 0.012 * head_size)
        fac = C.smoothstep(cos_none, cos_full, -(Nx @ fwd))
        px = np.clip(scr[:, 0].astype(int), 0, wid - 1)
        py = np.clip(scr[:, 1].astype(int), 0, hgt - 1)
        w0[sl] = fac * visible * gate[py, px]
        pc[sl] = render.sample(portrait, scr[:, 0] / wid, scr[:, 1] / hgt)[:, :3]
    wmap = np.zeros((H, W), np.float32)
    wmap[tx["ys"], tx["xs"]] = w0
    # the wide soft edge: eased in from wherever the portrait stops, never reaching past it
    eased = np.minimum(wmap, C.blur(wmap, max(2.0, EDGE_SHARE * H)))
    wsoft = C.smoothstep(0.0, 1.0, np.clip(eased * 1.15, 0, 1)).astype(np.float32)
    psheet = np.zeros((H, W, 3), np.float32)
    psheet[tx["ys"], tx["xs"]] = pc
    seen = wsoft > 0.7
    # the tone: the base moved onto the person's tone (K6). Anchored where the portrait sees skin of that tone, so the
    # face's own median is what is matched (a base sheet's scalp and back are darker than its face)
    plab = C.srgb_to_lab(psheet)
    skinlike = seen & (np.linalg.norm(plab - np.asarray(tone["lab"], float), axis=-1) < 18)
    # the base gives texture, not shading: MakeHuman painted broad shading into its skins (muscle on the neck, a lit
    # forehead); everything broader than FLAT_SHARE of the sheet's height is flattened to the sheet's own median, so
    # only pores and fine marks (under about 4 mm on a principal face) come from it. Broad colour by region is K10's
    blab = C.srgb_to_lab(base_sheet.astype(np.float64))
    low, _d = C.fast_masked_mean(blab, have, max(3.0, FLAT_SHARE * H))
    blab = blab - low + np.median(low[have], 0)
    if skinlike.sum() > 1000:
        # where both are, the base takes the portrait's own skin as it lies on the head (the tone is measured on the
        # picture; this is the same skin, seen through the same weights as the face), so face and neck are one skin
        move = np.median(plab[skinlike], 0) - np.median(blab[skinlike], 0)
    else:
        move = np.asarray(tone["lab"], float) - np.median(blab[have], 0)
    toned = np.clip(C.lab_to_srgb(blab + move), 0, 255)
    # the broad colour difference where the portrait sees skin, carried a little way out: a colour shift held to 12
    # either way in lightness and in each colour axis (CIELAB), so a shadow at the face's side is never carried
    dlab = (plab - C.srgb_to_lab(toned)) * skinlike[..., None]
    shift, den = C.fast_masked_mean(dlab, skinlike, max(4.0, MATCH_SHARE * H))
    shift = np.clip(shift, -SHIFT_CAP, SHIFT_CAP)
    reach = C.smoothstep(0.02, 0.35, den)
    toned2 = np.clip(C.lab_to_srgb(C.srgb_to_lab(toned) + shift * reach[..., None]), 0, 255)
    out = toned2 * (1 - wsoft[..., None]) + psheet * wsoft[..., None]
    # every texel off the islands takes its nearest island's colour: the engine reads the sheet through mipmaps, and
    # an 8-texel bleed left black within reach of the smaller levels (a thin line along each UV seam in the Skin set)
    from scipy.ndimage import distance_transform_edt
    _d, (iy, ix) = distance_transform_edt(~have, return_indices=True)
    out = out[iy, ix].astype(np.float32)
    numbers = {"sheet": [W, H], "texels": int(n), "from_portrait_share": round(float((wsoft[have] > 0.5).mean()), 4),
               "portrait_full_share": round(float((wsoft[have] > 0.95).mean()), 4),
               "tone_move_lab": [round(float(x), 2) for x in move],
               "colour_shift_lab_median": [round(float(x), 2) for x in np.median(shift[skinlike], 0)] if skinlike.any() else None,
               "tone_lab": tone.get("lab"),
               "anchored_on": "the portrait's skin where it lies on the head" if skinlike.sum() > 1000 else "the tone"}
    return {"base": np.clip(np.round(out), 0, 255).astype(np.uint8), "weight": wsoft, "toned": toned2, "tx": tx,
            "numbers": numbers}
