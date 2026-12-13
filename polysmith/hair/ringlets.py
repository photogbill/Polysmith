"""Build 3c, C7: ringlets of our own, for tight curls (the library has none). Each ringlet is a ribbon wound round its
own hanging axis, the way a corkscrew curl's surface turns: a helicoid band whose width runs along the axis.

  roots     spread over the scalp by farthest-point sampling, SPACING_MM apart
  axis      the guide strand (hair.strands) that starts nearest the root, its path smoothed: the hair's own flow, so the
            ringlets fall where the target's hair falls; as long as the target's hair reaches below the root (within
            REACH_MM across), between LENGTH_MM; a guide too short is carried on, turning to fall
  helix     radius and pitch drawn per ringlet from RADIUS_MM and PITCH_MM, a random phase and turning sense; the radius
            grows from nothing over the first ROOT_MM (a curl leaves the scalp flat); a ringlet tapers toward its tip
  envelope  the shell, smoothed into one soft mass (ENVELOPE_ROUNDS of Taubin smoothing): the axes are laid on its
            outside by their radius, so the ringlets cover the head's mass of curls
  ribbon    WIDTH_SHARE of the pitch wide, along the axis, so neighbouring turns nearly meet and read as one tube of curl
            from a distance and as turns of hair close up; turned to face out from the axis; never inside the head
  texture   one tile of fine strands along the ribbon (drawn here, cut-out and a height for the normal map); hair.tiles
            does not apply (no tile strands); hair.look moves the colour to the portrait's

Written into a stage shaped like hair.cards' (the cards' state arrays and pictures), so hair.bones, hair.look and
hair.gate read it as they read strips. Written here from the geometry of a helix and a helicoid; no code taken.
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.spatial import cKDTree

from . import common as C
from .cards import resample

SPACING_MM = 16.0
LENGTH_MM = (50.0, 240.0)
RADIUS_MM = (6.0, 10.0)
PITCH_MM = (16.0, 24.0)
ROOT_MM = 18.0
REACH_MM = 35.0         # a ringlet is as long as the target's hair reaches below its root, within this across
WIDTH_SHARE = 0.8
STEPS_PER_TURN = 10
TILE = (256, 1024)
ENVELOPE_ROUNDS = 40
FACE_MM = 22.0
# build F, F4: the shell under the ringlets reads as depth, not as a helmet: its colour this share of the hair's lightness
# and matt (the curl subject's mottled brown dome showed between the ringlets)
SHELL_DARK = 0.45
SHELL_ROUGHNESS = 0.9


CROWN_SPACING_MM = 10.0   # build F, F4: on the top of the head the ringlets stand 8 to 10 mm apart (the dome showed
CROWN_LENGTH_MM = 60.0    # and are short there: tight curls on the top pile up, they do not hang (long ones there hung off
                          # the dome under the springs: the crown dropped 5.8 mm, limit 5)
CROWN_SHARE = 0.35        # between them at 16): the top CROWN_SHARE of the scalp's height, blending to SPACING_MM below


def spacing(scalp_P: np.ndarray) -> np.ndarray:
    """Build F, F4: each scalp point's spacing in millimetres: CROWN_SPACING_MM on the top of the head, SPACING_MM from
    the middle of the scalp's height down."""
    y = scalp_P[:, 1]
    lo, hi = float(np.percentile(y, 2)), float(np.percentile(y, 98))
    u = np.clip((y - lo) / max(hi - lo, 1e-9), 0, 1)                 # 0 at the scalp's lowest, 1 at its top
    top = np.clip((u - (1 - CROWN_SHARE - 0.2)) / 0.2, 0, 1)          # blends in over a fifth of the height
    return SPACING_MM + (min(CROWN_SPACING_MM, SPACING_MM) - SPACING_MM) * top


def spacing_at(scalp_P: np.ndarray, pts: np.ndarray) -> np.ndarray:
    """spacing() of the scalp's height, at any points (a root's)."""
    y = scalp_P[:, 1]
    lo, hi = float(np.percentile(y, 2)), float(np.percentile(y, 98))
    u = np.clip((pts[:, 1] - lo) / max(hi - lo, 1e-9), 0, 1)
    top = np.clip((u - (1 - CROWN_SHARE - 0.2)) / 0.2, 0, 1)
    return SPACING_MM + (min(CROWN_SPACING_MM, SPACING_MM) - SPACING_MM) * top


def roots(scalp_P: np.ndarray, k: float, rng) -> np.ndarray:
    """Roots by farthest point on the scalp, each point's own spacing (denser on the crown, build F, F4)."""
    mm = 0.001 / k
    n = len(scalp_P)
    sp = spacing(scalp_P) * mm
    first = int(rng.integers(n))
    chosen = [first]
    d = np.linalg.norm(scalp_P - scalp_P[first], axis=1)
    while True:
        i = int(np.argmax(d / sp))
        if d[i] < sp[i]:
            break
        chosen.append(i)
        d = np.minimum(d, np.linalg.norm(scalp_P - scalp_P[i], axis=1))
    return scalp_P[chosen]


def _smooth(path: np.ndarray, rounds: int = 6) -> np.ndarray:
    p = path.copy()
    for _ in range(rounds):
        p[1:-1] = 0.25 * p[:-2] + 0.5 * p[1:-1] + 0.25 * p[2:]
    return p


def make(strands: list, scalp_P: np.ndarray, head: tuple, k: float, centre: np.ndarray, rng=None,
         target_hair: np.ndarray | None = None, envelope: tuple | None = None, face: tuple | None = None) -> dict:
    """head: (template positions, skin faces). Returns the ribbons as one mesh (P, F, N, UV, T, C) and what was made."""
    rng = rng or np.random.default_rng(7)
    mm = 0.001 / k
    R0 = roots(scalp_P, k, rng)
    crown_r = spacing_at(scalp_P, R0) < SPACING_MM - 1.0
    S = [s for s in strands if len(s) > 3]
    starts = cKDTree(np.stack([s[0] for s in S]))
    P_, F_, N_, UV_, T_ = [], [], [], [], []
    made, lengths = 0, []
    hairP = target_hair if target_hair is not None else np.concatenate(S)
    for ri, r0 in enumerate(R0):
        _d, j = starts.query(r0)
        s = S[int(j)]
        # how long: down to where the target's hair ends below this root (its lowest point within a few centimetres
        # across), so the ringlets end where the target's curls end
        near = np.linalg.norm((hairP - r0)[:, [0, 2]], axis=1) < REACH_MM * mm
        drop = float(r0[1] - hairP[near, 1].min()) if near.any() else float(np.linalg.norm(np.diff(s, axis=0), axis=1).sum())
        L = float(np.clip(drop, LENGTH_MM[0] * mm, LENGTH_MM[1] * mm))
        if crown_r[ri]:
            L = min(L, CROWN_LENGTH_MM * mm)
        # the guide strand, then on down: its last direction turning to fall (and out from the head) until long enough
        sl = float(np.linalg.norm(np.diff(s, axis=0), axis=1).sum())
        if sl < L:
            tail = s[-1].copy()
            dirn = s[-1] - s[-2] if len(s) > 1 else np.array([0, -1.0, 0])
            dirn /= max(np.linalg.norm(dirn), 1e-12)
            out_d = tail - centre
            out_d[1] = 0
            out_d /= max(np.linalg.norm(out_d), 1e-12)
            ext = [tail]
            step = 2.0 * mm
            for _ in range(int((L - sl) / step) + 2):
                fall = np.array([0, -1.0, 0]) + 0.25 * out_d
                dirn = 0.8 * dirn + 0.2 * fall / np.linalg.norm(fall)
                dirn /= np.linalg.norm(dirn)
                tail = tail + dirn * step
                ext.append(tail.copy())
            s = np.vstack([s, np.asarray(ext[1:])])
        rad = rng.uniform(*RADIUS_MM) * mm
        pitch = rng.uniform(*PITCH_MM) * mm
        turns = L / pitch
        n = max(8, int(turns * STEPS_PER_TURN))
        axis = _smooth(resample(np.vstack([r0, s[1:]]), n))
        seg = np.linalg.norm(np.diff(axis, axis=0), axis=1)
        if seg.sum() < 1e-9:
            continue
        # cut to length L along the axis
        cum = np.r_[0, np.cumsum(seg)]
        axis = resample(axis[cum <= L + 1e-9] if (cum <= L).sum() > 3 else axis, n)
        if envelope is not None:
            # the axis on the envelope's outside, as far out as the ringlet's own radius: ringlets lie on the head's
            # mass of curls and cover it, rather than hanging out of it from underneath
            axis, _m = C.keep_above(axis, envelope[0], envelope[1], rad * 0.9, 60 * mm)
            axis = _smooth(axis, 3)
            cum2 = np.r_[0, np.cumsum(np.linalg.norm(np.diff(axis, axis=0), axis=1))]
            if cum2[-1] > L and (cum2 <= L).sum() > 3:
                axis = resample(axis[cum2 <= L], n)       # pushed out it grew longer: cut back to its length
        if face is not None:
            # never over the face: a ringlet ends where its axis comes within FACE_MM of the face's skin below the
            # hairline (the forehead's curls frame the face, they do not hang over it)
            fp, top_y = face
            dfc = cKDTree(fp).query(axis)[0]
            hit = np.nonzero((dfc < FACE_MM * mm) & (axis[:, 1] < top_y))[0]
            if len(hit):
                if hit[0] < 4:
                    continue
                axis = resample(axis[:hit[0]], n)
        T = np.gradient(axis, axis=0)
        T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-12)
        ref = axis - centre
        B = np.cross(T, ref)
        bad = np.linalg.norm(B, axis=1) < 1e-9
        B[bad] = np.cross(T[bad], [1.0, 0, 0])
        B /= np.maximum(np.linalg.norm(B, axis=1, keepdims=True), 1e-12)
        Nn = np.cross(B, T)
        sarc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(axis, axis=0), axis=1))]
        sense = 1.0 if rng.random() < 0.5 else -1.0
        theta = sense * 2 * np.pi * sarc / pitch + rng.uniform(0, 2 * np.pi)
        grow = np.clip(sarc / (ROOT_MM * mm), 0, 1)
        taper = 1.0 - 0.35 * (sarc / max(sarc[-1], 1e-12))
        r = rad * grow * taper
        radial = np.cos(theta)[:, None] * B + np.sin(theta)[:, None] * Nn
        mid = axis + radial * r[:, None]
        w = WIDTH_SHARE * pitch * (0.4 + 0.6 * grow) * taper
        a = mid - T * (w / 2)[:, None]
        b = mid + T * (w / 2)[:, None]
        pts = np.empty((2 * len(mid), 3))
        pts[0::2], pts[1::2] = a, b
        nrm = np.repeat(radial, 2, 0)                     # the ribbon faces out from its own axis
        tan = np.repeat(T, 2, 0)
        v = sarc / max(sarc[-1], 1e-12)
        uv = np.empty((2 * len(mid), 2))
        uv[0::2, 0], uv[1::2, 0] = 0.01, 0.49                      # the strands' tile: the atlas's left half
        uv[0::2, 1] = uv[1::2, 1] = v * 0.999
        base = sum(len(x) for x in P_)
        q = []
        for i in range(len(mid) - 1):
            a0, b0, a1, b1 = 2 * i, 2 * i + 1, 2 * i + 2, 2 * i + 3
            q += [[a0, a1, b0], [b0, a1, b1]]
        q = np.asarray(q)
        geo = np.cross(pts[q[:, 1]] - pts[q[:, 0]], pts[q[:, 2]] - pts[q[:, 0]])
        flip = (geo * nrm[q[:, 0]]).sum(1) < 0
        q[flip] = q[flip][:, ::-1]
        P_.append(pts)
        F_.append(q + base)
        N_.append(nrm)
        UV_.append(uv)
        T_.append(np.c_[tan, np.ones(len(tan))])
        made += 1
        lengths.append(sarc[-1] / mm)
    P = np.concatenate(P_)
    P, lifted = C.keep_above(P, head[0], head[1], 1.0 * mm, 30 * mm)
    F = np.concatenate(F_)
    res = {"ringlets": made, "triangles": int(len(F)), "length_mm": {"median": round(float(np.median(lengths)), 1),
           "max": round(float(np.max(lengths)), 1)}, "radius_mm": list(RADIUS_MM), "pitch_mm": list(PITCH_MM),
           "spacing_mm": SPACING_MM, "vertices_lifted_off_the_skin": lifted}
    return {"P": P, "F": F, "N": np.concatenate(N_), "UV": np.concatenate(UV_), "T": np.concatenate(T_),
            "C": np.ones((len(P), 4)), "res": res}


def tile(hair_rgb, rng=None) -> dict:
    """One tile of fine strands along v: colour with cut-out, and a normal map from a height drawn with it."""
    rng = rng or np.random.default_rng(3)
    tw, th = TILE
    a = Image.new("L", (tw, th), 0)
    h = Image.new("L", (tw, th), 128)
    da, dh = ImageDraw.Draw(a), ImageDraw.Draw(h)
    for _ in range(260):
        x0 = rng.uniform(0.05, 0.95) * tw
        wav = rng.uniform(1.5, 5.0)
        ph = rng.uniform(0, 6.28)
        y1 = th * rng.uniform(0.75, 1.0)
        ys = np.linspace(0, y1, 40)
        xs = x0 + np.sin(ys / th * 6.28 * rng.uniform(1, 3) + ph) * wav
        pts = list(zip(xs.tolist(), ys.tolist()))
        da.line(pts, fill=int(rng.uniform(170, 255)), width=2)
        dh.line(pts, fill=int(rng.uniform(140, 230)), width=2)
    al = np.asarray(a.filter(ImageFilter.GaussianBlur(0.7)), np.float64) / 255
    al *= np.clip(np.minimum(np.arange(tw) / (0.08 * tw), (tw - 1 - np.arange(tw)) / (0.08 * tw)), 0, 1)[None, :]
    hh = np.asarray(h.filter(ImageFilter.GaussianBlur(1.0)), np.float64) / 255
    base = np.asarray(hair_rgb, float) / 255.0
    shade = 0.75 + 0.35 * np.linspace(0, 1, th)[:, None]
    lum = 0.85 + 0.3 * (hh - 0.5)
    col = np.zeros((th, tw, 4))
    col[..., :3] = np.clip(base[None, None, :] * (shade * lum)[..., None], 0, 1)
    col[..., 3] = np.clip(al * 1.5, 0, 1)
    gy, gx = np.gradient(hh * 4.0)
    nrm = np.stack([-gx, -gy, np.ones_like(gx)], -1)
    nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    flow = np.zeros((th, tw, 3))
    flow[..., 0], flow[..., 1] = 0.5, 1.0
    flow[..., 2] = np.linspace(0, 1, th)[:, None]
    # the right half: the cap's tile, solid, the same strands' colour (the scalp under the ringlets never shows)
    cap = col.copy()
    cap[..., :3] = np.clip(base[None, None, :] * 0.85 * lum[..., None], 0, 1)
    cap[..., 3] = 1.0
    col2 = np.concatenate([col, cap], 1)
    nrm2 = np.concatenate([nrm, nrm], 1)
    flow2 = np.concatenate([flow, flow], 1)
    return {"colour": Image.fromarray((col2 * 255).round().astype(np.uint8), "RGBA"),
            "normal": Image.fromarray(((nrm2 * 0.5 + 0.5) * 255).round().astype(np.uint8)),
            "flow": Image.fromarray((flow2 * 255).round().astype(np.uint8)), "size": [2 * tw, th], "tile": [tw, th]}


def dark_shell_colour(colour):
    """Build F, F4: the shell's colour under ringlets, darker and evened out (its mottling smoothed), so the gaps between
    ringlets read as the curls' own shadowed depth."""
    from PIL import ImageFilter
    arr = np.asarray(colour.convert("RGB").filter(ImageFilter.GaussianBlur(6)), np.float64)
    return Image.fromarray(np.clip(arr * SHELL_DARK, 0, 255).astype(np.uint8))


def tile_guides(rng=None, n: int = 30) -> list[np.ndarray]:
    """Build F, F4: the ringlet tile's own strands for Blender to render real hair from (hair.tiles): along the ribbon
    (v), spread across it (u, 0..1) with a slight wave of their own and a little depth (z, in the ribbon's widths); the
    curl itself is the ribbon's shape."""
    rng = rng or np.random.default_rng(13)
    out = []
    v = np.linspace(0, 1, 25)
    for i in range(n):
        u0 = 0.06 + 0.88 * (i + rng.uniform(0.2, 0.8)) / n
        a, ph, f = rng.uniform(0.008, 0.025), rng.uniform(0, 6.28), rng.uniform(2.0, 4.5)
        u = u0 + a * np.sin(v * 6.28 * f + ph)
        z = rng.normal(0, 0.08) + 0.05 * np.sin(v * 6.28 * f * 0.5 + ph)
        out.append(np.c_[np.clip(u, 0.01, 0.99), v * rng.uniform(0.85, 1.0), z])
    return out
