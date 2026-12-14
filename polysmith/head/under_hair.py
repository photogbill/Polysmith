"""Build 2d: the skull under the hair.

D1, `measure`: after head.fit, how far the generated model's hair lies under the fitted head's skin. Per scalp vertex
(the template's skin above the nape's line, and on the face only above the forehead's skin, as the hair lane's scalp),
the generated hair's outermost surface is found along the vertex's normal (a ray from UNDER_REACH_MM inside to
OUT_REACH_MM outside, Moller-Trumbore against the target's hair faces), signed: positive where the hair lies outside the
skin, negative where the skin stands out through it. Numbers in real millimetres (the target's scale from a 63 mm
pupil distance).

D2, `draw_in`: where the target shows hair, the skull is kept as the template's shape but never outside the hair: drawn
in (smoothly, by the same Laplacian as the wrap) to lie at least MIN_HAIR_MM inside the hair's outer surface, and never
inside a floor of plausible skull (the aligned template shrunk by at most FLOOR_SHRINK about its middle). The face, the
ears, the hairline's band and the neck's front are left alone; the neck behind is drawn in where the target's hair hangs
over it.

Written here; the ray test is Moller and Trumbore (1997), the smooth fill the Laplacian of the wrap (Sorkine et al.
2004). Ledger key: polysmith_head_under_hair.
"""
from __future__ import annotations

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree

from . import template as tm

IPD_M = 0.063
NAPE_MM = 65.0          # below the eyes by this much, the scalp ends behind (the hair lane's nape line)
CHEEK_BACK_MM = 75.0    # below the eyes, skin less than this far behind the eyeballs' centres is cheek and jaw, not scalp
HAIRLINE_MM = 55.0      # on the face, the scalp starts this far above the eyes (the hair lane's forehead line)
UNDER_REACH_MM = 30.0   # the hair is looked for this far inside the skin (the hair lane's UNDER_MM for `bare`) ...
OUT_REACH_MM = 60.0     # ... and this far outside it
FACING = 0.2           # a hair surface counts only where it faces out as the skin does (cosine to the skin's normal)
UNDER_MM = 2.0          # hair under the skin by more than this counts as under (build 2d, D1)
MIN_HAIR_MM = 3.0       # D2: the skull at least this far inside the hair's outer surface
FLOOR_SHRINK = 0.12     # D2: never inside the template's own skull shrunk by this share about its middle
BAND_MM = 12.0          # D2: the face's edge (the hairline's band, beside the ears) eased in over this width


# ------------------------------------------------------------------------------------------------ small pieces
def scale_m(t: dict, P: np.ndarray) -> float:
    """Metres per unit of the fitted head's frame (the target's), from its eyeballs' distance."""
    eL, eR = P[t["parts"]["eyeball_L"]].mean(0), P[t["parts"]["eyeball_R"]].mean(0)
    return IPD_M / max(float(np.linalg.norm(eL - eR)), 1e-12)


def skin_faces(t: dict) -> np.ndarray:
    return tm.faces_of(t, ["face", "head_neck"])


def hair_faces_by_colour(TP, TF, tcol, skin_model) -> np.ndarray:
    """Target faces whose colour is not the face's skin (the fit's own hair mask, per face)."""
    from .fit import not_skin
    if skin_model is None:
        return np.zeros(len(TF), bool)
    return not_skin(tcol[TF].mean(1), skin_model)


def _face_part(t: dict) -> np.ndarray:
    """The face's own vertices, whatever the template calls them (the first template: narrow_face; the second: face)."""
    parts = t["parts"]
    return parts["narrow_face"] if "narrow_face" in parts else parts["face"]


def scalp_vertices(t: dict, P: np.ndarray, k: float) -> np.ndarray:
    """Template skin vertices where hair may grow: above the nape's line, and on the face only above the forehead."""
    mm = 0.001 / k
    skin_v = np.unique(t["F"][skin_faces(t)].ravel())
    eL, eR = P[t["parts"]["eyeball_L"]].mean(0), P[t["parts"]["eyeball_R"]].mean(0)
    ey, ez = (eL[1] + eR[1]) / 2, (eL[2] + eR[2]) / 2
    on_face = np.isin(skin_v, _face_part(t))
    vy = P[skin_v, 1]
    # the cheeks and jaw in front of the ears, below the eyes, are face even where long hair hangs over them (drawn in
    # there, the first subject's jaw folded: the gate's `folds` went from 0.17% to 0.54%)
    cheek = (vy < ey) & (P[skin_v, 2] > ez - CHEEK_BACK_MM * mm)
    grows = (vy > ey - NAPE_MM * mm) & ~(on_face & (vy < ey + HAIRLINE_MM * mm)) & ~cheek
    out = np.zeros(len(P), bool)
    out[skin_v[grows]] = True
    return out


def ray_outermost(O: np.ndarray, D: np.ndarray, lo: float, hi: float, A, B, C, tree, rad: float,
                  facing: float | None = None):
    """For each ray O + s D (D unit), s in [lo, hi]: the largest s at which it meets a triangle (A, B, C), and the
    smallest; nan where it meets none. Candidates: triangles whose middle lies within rad of a point on the segment.
    facing: only triangles whose normal turns at least this far toward D count (a surface facing out the way the skin
    does; the inside of a model open behind faces the other way)."""
    n = len(O)
    smax = np.full(n, np.nan)
    smin = np.full(n, np.nan)
    if n == 0 or len(A) == 0:
        return smax, smin
    step = max(rad * 0.8, 1e-9)
    ss = np.arange(lo, hi + step, step)
    pairs_r, pairs_f = [], []
    for s in ss:
        lists = tree.query_ball_point(O + D * s, rad)
        for i, fl in enumerate(lists):
            if fl:
                pairs_r.append(np.full(len(fl), i, np.int64))
                pairs_f.append(np.asarray(fl, np.int64))
    if not pairs_r:
        return smax, smin
    r = np.concatenate(pairs_r)
    f = np.concatenate(pairs_f)
    key = np.unique(r * len(A) + f)
    r, f = key // len(A), key % len(A)
    o, d = O[r], D[r]
    e1, e2 = B[f] - A[f], C[f] - A[f]
    p = np.cross(d, e2)
    det = np.einsum("ij,ij->i", e1, p)
    ok = np.abs(det) > 1e-18
    inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
    tv = o - A[f]
    u = np.einsum("ij,ij->i", tv, p) * inv
    q = np.cross(tv, e1)
    v = np.einsum("ij,ij->i", d, q) * inv
    s = np.einsum("ij,ij->i", e2, q) * inv
    hit = ok & (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (s >= lo) & (s <= hi)
    if facing is not None:
        nt = np.cross(e1, e2)
        nt /= np.maximum(np.linalg.norm(nt, axis=1, keepdims=True), 1e-18)
        hit &= np.einsum("ij,ij->i", nt, d) >= facing
    r, s = r[hit], s[hit]
    if len(r):
        mx = np.full(n, -np.inf)
        np.maximum.at(mx, r, s)
        mn = np.full(n, np.inf)
        np.minimum.at(mn, r, s)
        smax = np.where(np.isfinite(mx), mx, np.nan)
        smin = np.where(np.isfinite(mn), mn, np.nan)
    return smax, smin


SKULL_RADIUS_MM = 95.0   # build Q: about a skull's radius; a skull this much too large stands that share of it too far out


def hair_height(t: dict, P: np.ndarray, TP, TF, hair_f: np.ndarray, verts: np.ndarray, k: float,
                face_scale: float = 1.0) -> np.ndarray:
    """The hair's outermost surface along each vertex's normal, signed, in real mm (nan where no hair is met)."""
    mm = 0.001 / k
    N = tm.vertex_normals(P, t["F"][skin_faces(t)])
    Fh = TF[hair_f]
    A, B, C = TP[Fh[:, 0]], TP[Fh[:, 1]], TP[Fh[:, 2]]
    mid = (A + B + C) / 3
    ext = float(np.max(np.linalg.norm(np.stack([A - mid, B - mid, C - mid]), axis=2))) if len(Fh) else 0.0
    tree = cKDTree(mid) if len(Fh) else None
    rad = max(ext, 2.0 * mm)
    # build Q: when the face was fitted smaller than the model the skull came from (face_scale under 1), the hair may
    # lie further inside the skull than UNDER_REACH_MM: it is looked for that much deeper
    under = UNDER_REACH_MM + max(0.0, 1.0 - face_scale) * SKULL_RADIUS_MM
    smax, _ = ray_outermost(P[verts], N[verts], -under * mm, OUT_REACH_MM * mm, A, B, C, tree, rad, FACING)
    return smax / mm


# ------------------------------------------------------------------------------------------------ D1
EAR_GROW_MM = 3.0       # the ears (and this much round their root) are left out of D1: hair lies under an ear by nature


def grow(P: np.ndarray, mask: np.ndarray, r: float) -> np.ndarray:
    if not mask.any():
        return mask
    d = cKDTree(P[mask]).query(P, distance_upper_bound=r)[0]
    return np.isfinite(d)


def measure(t: dict, P: np.ndarray, TP, TF, hair_f: np.ndarray, source: str = "colour",
            ears: np.ndarray | None = None, face_scale: float = 1.0) -> dict:
    """D1: per scalp vertex, the hair's outermost surface along its normal (real mm, + outside the skin). The ears
    (head.fit's ear mask, grown by EAR_GROW_MM) are left out. Returns the numbers and the per-vertex height (for the
    map)."""
    k = scale_m(t, P)
    scalp = scalp_vertices(t, P, k)
    if ears is not None:
        scalp &= ~grow(P, np.asarray(ears, bool), EAR_GROW_MM * 0.001 / k)
    v = np.nonzero(scalp)[0]
    h = hair_height(t, P, TP, TF, hair_f, v, k, face_scale)
    height = np.full(len(P), np.nan)
    height[v] = h
    met = np.isfinite(h)
    under = met & (h < -UNDER_MM)
    depth = -h[under]
    return {
        "numbers": {
            "hair_faces": int(hair_f.sum()), "hair_from": source,
            "scalp_vertices": int(len(v)), "scalp_with_hair_met": int(met.sum()),
            "under_share": round(float(under.sum() / max(int(met.sum()), 1)), 4),
            "under_vertices": int(under.sum()),
            "under_depth_mm": {"median": round(float(np.median(depth)), 2) if len(depth) else 0.0,
                               "p90": round(float(np.percentile(depth, 90)), 2) if len(depth) else 0.0,
                               "max": round(float(depth.max()), 2) if len(depth) else 0.0},
            "hair_over_skin_mm_median": round(float(np.median(h[met])), 2) if met.any() else None,
            "under_mm": UNDER_MM, "reach_mm": [-UNDER_REACH_MM, OUT_REACH_MM], "scale_m_per_unit": round(k, 6)},
        "height_mm": height, "scalp": scalp}


def map_colours(t: dict, height: np.ndarray, F: np.ndarray) -> np.ndarray:
    """Each face's colour from its corners' hair height: red where the hair lies under the skin (full at 10 mm), blue
    where it lies over it (full at 10 mm), pale grey where no hair is met or it is not scalp."""
    hv = np.nanmean(np.where(np.isfinite(height[F]), height[F], np.nan), 1)
    col = np.full((len(F), 3), 215.0)
    ok = np.isfinite(hv)
    a = np.clip(np.abs(hv[ok]) / 10.0, 0, 1)[:, None]
    red, blue, white = np.array([215.0, 40, 40]), np.array([50.0, 90, 220]), np.array([245.0, 245, 240])
    col[ok] = np.where(hv[ok, None] < 0, white + (red - white) * a, white + (blue - white) * a)
    return col


def map_pictures(t: dict, P: np.ndarray, height: np.ndarray, out, name: str, TP=None, TF=None, hair_f=None) -> list:
    """The head coloured by D1's height from the front, both sides, behind and above; with the target's hair beside it
    as a ghost-free reference (its hair faces alone, grey) when given."""
    from PIL import Image
    from . import landmarks as lmk, render
    Fh = t["F"][tm.faces_of(t, ["face", "head_neck"])]
    col = map_colours(t, height, Fh)
    lo, hi = P[t["skin"]].min(0), P[t["skin"]].max(0)
    c = (lo + hi) / 2
    r = float(max(hi[0] - lo[0], hi[1] - lo[1])) * 0.62
    tiles = []
    for az, el in ((0, 0), (90, 0), (180, 0), (-90, 0), (180, 60)):
        cam = lmk._cam(az, c, r, 360, el)
        a = render.render(P, Fh, cam, colours=col, shade=0.8)["rgb"]
        if TP is not None and hair_f is not None and hair_f.any():
            b = render.render(TP, TF[hair_f], cam, shade=0.8)["rgb"]
            a = np.vstack([a, b])
        tiles.append(a)
    p = out / f"{name}.png"
    Image.fromarray(np.hstack(tiles).astype(np.uint8)).save(p)
    return [p]


# ------------------------------------------------------------------------------------------------ D2
NECK_BACK_MM = 110.0    # D2: the neck behind is drawn in down to this far below the eyes
DRAW_ROUNDS = 3         # D2: measure, draw in, measure again
DRAW_SMOOTH = 5.0       # D2: the smoothness weight (the wrap's last stage)


def regions(t: dict, P: np.ndarray, k: float, ears: np.ndarray) -> dict:
    """Where D2 may move the skin: the scalp, and the neck behind (below the nape's line, behind the ears' middle);
    the face, the ears and the neck's front are held."""
    mm = 0.001 / k
    skin_v = np.unique(t["F"][skin_faces(t)].ravel())
    scalp = scalp_vertices(t, P, k)
    eL, eR = P[t["parts"]["eyeball_L"]].mean(0), P[t["parts"]["eyeball_R"]].mean(0)
    ey, ez = (eL[1] + eR[1]) / 2, (eL[2] + eR[2]) / 2
    on_face = np.zeros(len(P), bool)
    on_face[_face_part(t)] = True
    neck_back = np.zeros(len(P), bool)
    sel = skin_v[(P[skin_v, 1] <= ey - NAPE_MM * mm) & (P[skin_v, 1] > ey - NECK_BACK_MM * mm) &
                 (P[skin_v, 2] < ez - 0.085 / k) & ~on_face[skin_v]]
    neck_back[sel] = True
    may = (scalp | neck_back) & ~ears
    held = np.zeros(len(P), bool)
    held[skin_v] = True
    held &= ~may
    return {"may": may, "held": held, "scalp": scalp, "neck_back": neck_back}


def draw_in(t: dict, P_ref: np.ndarray, P: np.ndarray, skin_idx: np.ndarray, L, TP, TF, hair_f: np.ndarray,
            ears: np.ndarray, say=None, face_scale: float = 1.0) -> tuple[np.ndarray, dict]:
    """D2: the skin (P[skin_idx]) drawn in where the hair's outer surface is closer than MIN_HAIR_MM over it, smoothly,
    never inside the floor (P_ref shrunk by FLOOR_SHRINK about the skull's middle). Returns the new P and its numbers."""
    say = say or (lambda m: None)
    k = scale_m(t, P)
    mm = 0.001 / k
    rg = regions(t, P, k, ears)
    n = len(skin_idx)
    loc = -np.ones(len(P), np.int64)
    loc[skin_idx] = np.arange(n)
    may = rg["may"][skin_idx]
    held = ~may
    # the band: a move fades in over BAND_MM from the held skin (the face's edge, the ears, the neck's front)
    hv = P[skin_idx][held]
    dband = cKDTree(hv).query(P[skin_idx])[0] / mm if len(hv) else np.full(n, np.inf)
    band = np.clip(dband / BAND_MM, 0, 1)
    band = band * band * (3 - 2 * band)
    # the floor: the aligned template's skull shrunk about its middle
    sk = P_ref[skin_idx][rg["scalp"][skin_idx]]
    c = (sk.min(0) + sk.max(0)) / 2
    # build Q: the floor is the template's skull at the fitted face's own size. The aligned template is the size of the
    # generated model; a face fitted to its portrait at 0.79 of that kept a skull a quarter too large behind it, and
    # the floor (12% under the aligned template) stopped the skull 30 mm outside the hair behind the crown
    r_floor = (1 - FLOOR_SHRINK) * min(1.0, face_scale) * np.linalg.norm(P_ref[skin_idx] - c, axis=1)
    X0 = P[skin_idx].copy()
    X = X0.copy()
    LtL = (L.T @ L).tocsc()
    want = np.zeros(n)                              # the inward move asked for, accumulated (real mm)
    Fs = t["F"][(loc[t["F"]] >= 0).all(1)]
    info = {"rounds": []}
    for rnd in range(DRAW_ROUNDS):
        Pf = P.copy()
        Pf[skin_idx] = X
        Nv = tm.vertex_normals(Pf, Fs)[skin_idx]
        vi = skin_idx[may]
        h = np.full(n, np.nan)
        h[may] = hair_height(t, Pf, TP, TF, hair_f, vi, k, face_scale)
        short = np.where(np.isfinite(h), np.maximum(0.0, MIN_HAIR_MM - h), 0.0)
        short[~may] = 0.0
        want = want + short
        # how far in the floor allows, along the normal (radial room over the normal's inward share)
        rad = np.linalg.norm(X - c, axis=1)
        u = (X - c) / np.maximum(rad, 1e-12)[:, None]
        cosv = np.clip(np.einsum("ij,ij->i", Nv, u), 0.3, 1.0)
        room = np.maximum(0.0, (np.linalg.norm(X0 - c, axis=1) - r_floor) / cosv) / mm
        move = np.minimum(want * band, room)
        tgt = X0 - Nv * (move * mm)[:, None]
        w = np.where(held, 50.0, np.where(move > 0, 1.0, 0.05))
        W = sparse.diags(w).tocsc()
        A = (DRAW_SMOOTH * LtL + W).tocsc()
        rhs = DRAW_SMOOTH * (LtL @ X0) + w[:, None] * tgt
        lu = splu(A)
        X = np.stack([lu.solve(rhs[:, j]) for j in range(3)], 1)
        # never inside the floor
        rad = np.linalg.norm(X - c, axis=1)
        low = rad < r_floor
        X[low] = c + (X[low] - c) * (r_floor[low] / np.maximum(rad[low], 1e-12))[:, None]
        X[held] = X0[held]
        info["rounds"].append({"short_vertices": int((short > 0).sum()), "short_mm_p90":
                               round(float(np.percentile(short[short > 0], 90)), 2) if (short > 0).any() else 0.0,
                               "at_floor": int(low.sum())})
        say(f"head.fit: skull under the hair, round {rnd + 1}: {int((short > 0).sum())} vertices short of "
            f"{MIN_HAIR_MM} mm of hair; {int(low.sum())} at the floor")
    moved = np.linalg.norm(X - X0, axis=1) / mm
    info.update({"moved_vertices": int((moved > 0.5).sum()), "moved_mm_max": round(float(moved.max()), 2),
                 "moved_mm_p90": round(float(np.percentile(moved[moved > 0.5], 90)), 2) if (moved > 0.5).any() else 0.0,
                 "floor_shrink": FLOOR_SHRINK, "min_hair_mm": MIN_HAIR_MM,
                 "neck_back_vertices": int(rg["neck_back"].sum())})
    out = P.copy()
    out[skin_idx] = X
    return out, info


# ------------------------------------------------------------------------------------------------ build Q, Q1.6
CRANIUM_MOST = 1.08      # the crown over the eye line, against the eye line over the chin: taller than this is settled
CRANIUM_TO = 1.0         # ... to this (the eyes half way up the head)
CRANIUM_EASE = 0.2       # the move eases in over this share of the height above the hairline


def settle_cranium(P: np.ndarray, ids: np.ndarray, eye_y: float, chin_y: float, from_y: float,
                   most: float = CRANIUM_MOST, to: float = CRANIUM_TO) -> tuple[np.ndarray, dict]:
    """The skull's height over the eyes held to the face's own length under them.

    A portrait fixes the face from the hairline down; the skull over it is the template's, at whatever size the
    template came to when its face was fitted. On a small face that is a tall dome: the eyes sat at 0.45 of the first
    subject's head (the crown 141 mm over the eye line at a 63 mm pupil distance, the chin 118 mm under it), so on a
    body the head measured 0.151 of stature and the eye line 0.918. When the crown stands more than `most` times the
    eye-to-chin length over the eye line, the points over `from_y` (the top of the forehead: nothing a portrait sees
    is moved) are brought down, each by a share of its height over `from_y` that eases in from nothing, so the crown
    lands at `to` times that length. Heights only: the skull's width and depth are kept.

    P: every point; ids: the points that may move (the skin); Y up. Returns (P, numbers)."""
    P = np.asarray(P, float)
    ids = np.asarray(ids, np.int64)
    crown = float(P[ids, 1].max())
    face = eye_y - chin_y
    over = crown - eye_y
    num = {"crown_over_eyes": round(over / max(face, 1e-9), 4), "most": most, "moved": False}
    if face <= 0 or over <= most * face:
        return P, num
    y0 = float(min(max(from_y, eye_y + 0.3 * face), crown - 0.2 * over))
    U = crown - y0
    want = to * face - (y0 - eye_y)                      # the height over y0 the crown is to land at
    if want <= 0.4 * U:                                  # never squashed past 60%: the rest is said and left
        want = 0.4 * U
    k = CRANIUM_EASE * U
    h = lambda u: u - k * (1.0 - np.exp(-u / k))         # noqa: E731 - eases in from nothing, then follows u
    g = (want - U) / float(h(U))
    u = np.clip(P[ids, 1] - y0, 0.0, None)
    Q = P.copy()
    Q[ids, 1] = P[ids, 1] + g * h(u)
    num.update({"moved": True, "from_over_eyes": round((y0 - eye_y) / face, 4), "points": int((u > 0).sum()),
                "crown_over_eyes_after": round((float(Q[ids, 1].max()) - eye_y) / face, 4),
                "crown_down_share_of_face": round((crown - float(Q[ids, 1].max())) / face, 4),
                "eyes_at_share_of_head": round(face / (float(Q[ids, 1].max()) - chin_y), 4)})
    return Q, num


# ------------------------------------------------------------------------------------------------ build Q, Q4.2
ONTO_SCALE_OFF = 0.03       # the target is brought onto the fitted head when their sizes differ by more than this
ONTO_MM = 4.0               # ... or its face points lie further than this from the head's, in the mean


def similarity(A: np.ndarray, B: np.ndarray, w: np.ndarray | None = None):
    """scale, R, t with scale * A @ R.T + t nearest B (Umeyama 1991, weighted)."""
    A, B = np.asarray(A, float), np.asarray(B, float)
    w = np.ones(len(A)) if w is None else np.asarray(w, float)
    w = w / w.sum()
    ca, cb = (A * w[:, None]).sum(0), (B * w[:, None]).sum(0)
    A0, B0 = A - ca, B - cb
    U, S, Vt = np.linalg.svd((B0 * w[:, None]).T @ A0)
    D = np.diag([1.0, 1.0, float(np.sign(np.linalg.det(U @ Vt)))])
    R = U @ D @ Vt
    s = float((S * np.diag(D)).sum() / max(float((w * (A0 ** 2).sum(1)).sum()), 1e-18))
    return s, R, cb - s * ca @ R.T


def target_onto_head(pts: np.ndarray, wt: np.ndarray, P: np.ndarray, vid: np.ndarray, tw: np.ndarray,
                     mm_per_unit: float) -> dict | None:
    """The likeness target brought onto the fitted head: one similarity laying the target's own face points (pts,
    their weights wt) on the fitted template's (P[vid], weights tw). A head fitted to its portrait takes the
    portrait's proportions and the generated model no longer lies on it (the first subject's stood 1.26 times the
    head's size, 6 degrees turned). None when the two already lie on each other."""
    pts, wt, vid, tw = np.asarray(pts, float), np.asarray(wt, float), np.asarray(vid, np.int64), np.asarray(tw, float)
    n = min(len(pts), len(vid), 468)
    ok = (wt[:n] > 0) & (vid[:n] >= 0) & (tw[:n] > 0)
    if ok.sum() < 30:
        return None
    A, B = pts[:n][ok], np.asarray(P, float)[vid[:n][ok]]
    before = float(np.linalg.norm(A - B, axis=1).mean()) * mm_per_unit
    s, R, tr = similarity(A, B, wt[:n][ok])
    after = float(np.linalg.norm(s * A @ R.T + tr - B, axis=1).mean()) * mm_per_unit
    if abs(s - 1.0) <= ONTO_SCALE_OFF and before <= ONTO_MM:
        return None
    return {"scale": round(s, 5), "R": R.tolist(), "t": tr.tolist(), "pairs": int(ok.sum()),
            "face_points_off_mm": {"before": round(before, 1), "after": round(after, 1)}}
