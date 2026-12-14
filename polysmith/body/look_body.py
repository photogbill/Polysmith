"""Build R, block R0 for the body's lane (docs/BUILD_REFINE.md): the numbers that make the Body and Hands sets fail what
the eye fails. Written in the body's own lane because the shared helpers (polysmith/look/) did not exist when this was
built; each function says which R0 item it is, so it can be folded into the shared one later.

R0.8  the body
  collar(...)        the collar piece (the fallback over the shoulders a join lays when the body's shoulders arrive
                     under hair): how far its lower rim stands off the body it ends on, all the way round, by sector
                     (mm); its roughness against the clothing it lands on; whether it wears the clothing's colour or
                     one flat texel.
  torn_edges(...)    open edges that can be seen: every open boundary of the drawn body further than COVER_M from any
                     other surface of the figure (an edge under a collar or inside the head's neck is covered and not
                     counted), by place.
  hips_drop(...)     how far the hips drop in the deep squat and the sit, as a share of the leg, with the feet on the
                     floor (from the engine's own bone positions when it gives them, else from the pose sent to it);
                     and how much of a crouch's or a sit's own drop a carried motion keeps against the source file.
  accessories        a worn piece marked at take-in (body.mend) is left out of the flap measure (gate_body.leftovers).
R0.6 (the hands' part)
  hands_texels(...)  texels under each hand's faces that are unpainted (near white, or the bake's fill) per hand, and
                     the two hands' tones against each other.
  hands_stills(...)  on the Hands set's stills: the share of each hand drawn near white (an unpainted patch) on the
                     palm views, the left against the right in the same view (CIELAB).
R0.2 (on this lane's sets)
  still_shares(...)  inside the subject's outline: the share at black and at clipped white; clipped white measured on
                     skin-coloured pixels.

Every number is set on the known-bad stills and file of run 20261212-055153 first (tests/test_buildr_body.py, fixtures
in tests/fixtures/look/): those fail by name.
"""
from __future__ import annotations

from collections import defaultdict

import numpy as np
from pathlib import Path

# ------------------------------------------------------------------------------------------------ limits
COLLAR_RIM_MM = 3.0          # R0.8: the collar's lower rim lies on the body within this, in every sector (median)
COLLAR_RIM_P90_MM = 5.0      # ... and its 90th percentile all the way round
COLLAR_SECTORS = 8
COLLAR_ROUGH_STEP = 0.15     # its roughness within this of the clothing it lands on
COLLAR_FLAT_LIMIT = 0.6      # share of its faces that sample one texel (a single flat colour): over this fails
COVER_M = 0.004              # an open edge closer than this to another surface is covered (not seen)
SEAM_M = 0.0015              # two open edges this close lie on one another: a seam, not a tear
TORN_LIMIT_M = 0.05          # total visible open edge allowed outside the marked openings
SQUAT_DROP = 0.40            # the hips' drop in the deep squat, share of the leg (hip to ankle), feet on the floor
SIT_DROP = 0.30              # ... in the sit
FEET_FLOOR_M = 0.05          # the lowest foot within this of the floor in those poses
MOTION_KEEP = 0.85           # a carried crouch or sit keeps at least this share of the source motion's own drop
HAND_UNPAINTED = 0.02        # R0.6: unpainted texels under a hand's faces
HAND_TONE_DE = 6.0           # the two hands' median tones apart (CIELAB delta E 76)
HAND_WHITE_STILL = 0.03      # near-white share of a hand on a palm view
STILL_BLACK = 0.05           # R0.2: share at black inside the outline
STILL_CLIPPED_SKIN = 0.02    # R0.2: share of skin pixels clipped white
BG_RGB = (97, 100, 107)      # the gate scene's background (gate/lights; the R0 session's grey card replaces this)


# ------------------------------------------------------------------------------------------------ colour
def lab(rgb) -> np.ndarray:
    """sRGB 0..255 -> CIELAB (D65)."""
    c = np.asarray(rgb, float) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = c @ M.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def _img(path) -> np.ndarray:
    from PIL import Image
    return np.asarray(Image.open(path).convert("RGB")).astype(np.int16)


def subject_mask(a: np.ndarray, bg=BG_RGB, tol: int = 8) -> np.ndarray:
    return np.abs(a - np.asarray(bg, np.int16)).max(-1) > tol


def skin_pixels(a: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(skin, clipped skin): skin is warm (red over blue, not dark); clipped skin is white at the top of the range
    within 4 pixels of warm skin (a clipped cheek or the back of a hand; a white garment away from skin is not)."""
    from scipy.ndimage import binary_dilation
    r, g, b = a[..., 0].astype(float), a[..., 1].astype(float), a[..., 2].astype(float)
    warm = (r > 90) & (r >= g) & (g >= b - 8) & (r - b > 18) & (a.min(-1) < 250)
    near = binary_dilation(warm, iterations=4)
    clip = (a.min(-1) >= 250) & near
    return warm | clip, clip


def uv_tile(u):
    """A picture coordinate inside its own tile: kept as it is from 0 to 1 (an edge at exactly 1 stays the sheet's far
    edge), wrapped only outside. Build P: wrapped always, the right hand's edge at u = 1 became 0, ten of its faces
    were drawn across the whole sheet, and hands.paint measured and filled the hands from a footprint that was mostly
    not the hands (13 to 17% of them left near white)."""
    u = np.asarray(u, float)
    return np.where((u >= 0.0) & (u <= 1.0), u, u % 1.0)


# ------------------------------------------------------------------------------------------------ R0.2
def still_shares(path, bg=BG_RGB) -> dict:
    """R0.2 on one still: inside the subject's outline, the share at black and the share of skin clipped white."""
    a = _img(path)
    m = subject_mask(a, bg)
    n = int(m.sum())
    if n < 500:
        return {"still": str(path), "measured": False, "why": "almost nothing drawn (an empty still)", "fails":
                [f"{_name(path)}: almost nothing drawn ({n} pixels inside the outline)"]}
    black = (a.max(-1) <= 6) & m
    sk, clip = skin_pixels(a)
    sk &= m
    clip &= m
    out = {"still": _name(path), "outline_px": n, "black_share": round(float(black.sum() / n), 4),
           "skin_px": int(sk.sum()),
           "skin_clipped_share": round(float(clip.sum() / max(int(sk.sum()), 1)), 4) if sk.sum() > 200 else None}
    f = []
    if out["black_share"] > STILL_BLACK:
        f.append(f"{out['still']}: {out['black_share']:.1%} of the figure drawn at black (limit {STILL_BLACK:.0%})")
    if out["skin_clipped_share"] is not None and out["skin_clipped_share"] > STILL_CLIPPED_SKIN:
        f.append(f"{out['still']}: {out['skin_clipped_share']:.1%} of the skin drawn clipped white (limit "
                 f"{STILL_CLIPPED_SKIN:.0%})")
    out["fails"] = f
    return out


def _name(path) -> str:
    return str(path).replace("\\", "/").split("/")[-1].rsplit(".", 1)[0]


# ------------------------------------------------------------------------------------------------ R0.6 hands, stills
def hand_pixels(a: np.ndarray, bg=BG_RGB) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(hand, near-white, skin) masks on a hand still: the hand is what is drawn bright enough to be skin (the sleeve is
    dark); near white is desaturated and bright; skin is the rest of the hand that is warm."""
    m = subject_mask(a, bg)
    mx = a.max(-1).astype(float)
    mn = a.min(-1).astype(float)
    sat = (mx - mn) / np.maximum(mx, 1)
    hand = m & (mx > 110) & ~((sat < 0.12) & (mx < 140))
    # near white: bright and without skin's warmth (red over blue by under 10 levels). Skin under the key light goes
    # pale but keeps its warmth; an unpainted texel is grey-white whatever the light
    warmth = a[..., 0].astype(float) - a[..., 2].astype(float)
    white = hand & (mx > 170) & (warmth < 10)
    skin = hand & ~white & (a[..., 0] > a[..., 2]) & (mx < 245)
    return hand, white, skin


def hands_stills(paths: list) -> dict:
    """R0.6 on the Hands set's stills: near-white share per still (fails on a palm view: the back of a hand under the
    set's key light reads near white where it is lit, which R0.2's clipping measure judges); the left against the right
    in the same view (median CIELAB of their skin)."""
    rows, tone = [], defaultdict(dict)
    f = []
    for p in paths:
        nm = _name(p)
        a = _img(p)
        hand, white, skin = hand_pixels(a)
        if hand.sum() < 2000:
            continue
        # build P: an unpainted texel is grey-white whatever the light, so where the still was drawn a second time
        # without light (own_colour/), near white counts only where the hand's own colour is near white too. A pale
        # hand under the set's key light lost its warmth in the light's sheen (6% of a palm, its own colour 0%)
        own = Path(str(p)).parent / "own_colour" / Path(str(p)).name
        by_own = False
        if own.is_file():
            u = _img(own)
            if u.shape == a.shape:
                warm_u = u[..., 0].astype(float) - u[..., 2].astype(float)
                white = white & (u.max(-1) > 170) & (warm_u < 10)
                by_own = True
        share = float(white.sum() / hand.sum())
        L = lab(a[skin]) if skin.sum() > 200 else None
        row = {"still": nm, "hand_px": int(hand.sum()), "near_white_share": round(share, 4), "by_own_colour": by_own,
               "skin_lab": None if L is None else np.round(np.median(L, 0), 1).tolist()}
        rows.append(row)
        parts = nm.split("_")
        side = "left" if "left" in parts else "right" if "right" in parts else None
        view = parts[-1]
        if side and L is not None:
            tone[(nm.replace(side, "*"), view)][side] = np.median(L, 0)
        if view == "palm" and share > HAND_WHITE_STILL:
            f.append(f"{nm}: {share:.0%} of the hand drawn near white (an unpainted patch; limit {HAND_WHITE_STILL:.0%})")
    pairs = []
    for (key, view), d in tone.items():
        if "left" in d and "right" in d:
            de = float(np.linalg.norm(d["left"] - d["right"]))
            pairs.append({"view": key, "de": round(de, 1)})
            if de > HAND_TONE_DE:
                f.append(f"{key}: the left and right hands {de:.1f} apart in colour (CIELAB; limit {HAND_TONE_DE})")
    return {"stills": rows, "left_right": pairs, "fails": f}


# ------------------------------------------------------------------------------------------------ R0.6 hands, texels
def _face_samples(UV: np.ndarray, F: np.ndarray, k: int = 6) -> np.ndarray:
    """k barycentric samples per face (and its centre), as UVs (n_faces, k+1, 2)."""
    rng = np.random.default_rng(3)
    b = rng.dirichlet([1, 1, 1], k)
    b = np.vstack([[1 / 3, 1 / 3, 1 / 3], b])
    T = UV[F]
    return np.einsum("kj,fjd->fkd", b, T)


def _sample(img: np.ndarray, uv: np.ndarray) -> np.ndarray:
    H, W = img.shape[:2]
    x = np.clip(uv_tile(uv[..., 0]) * W, 0, W - 1).astype(int)
    y = np.clip(uv_tile(uv[..., 1]) * H, 0, H - 1).astype(int)
    return img[y, x]


def unpainted(cols: np.ndarray) -> np.ndarray:
    """Texels that are not painted skin: near white and grey, or pure black (an empty bake)."""
    c = np.asarray(cols, float)
    mx, mn = c.max(-1), c.min(-1)
    return ((mn > 205) & (mx - mn < 40)) | (mx < 8)


def hands_texels(s, side_of_vertex=None) -> dict:
    """R0.6 on the file: under each hand's faces (the faces of any material named Hands*), the share of samples that
    are unpainted; the two hands' median skin tones against each other."""
    mats = s.g.j.get("materials", [])
    hand_m = [i for i, m in enumerate(mats) if str(m.get("name", "")).startswith("Hands")]
    if not hand_m:
        return {"measured": False, "why": "no Hands material", "fails": []}
    fm = s.face_material
    sel = np.isin(fm, hand_m)
    X0 = s.P
    out, f, med = {}, [], {}
    for side, sgn in (("left", 1.0), ("right", -1.0)):
        fs = sel & (np.sign(X0[s.F[:, 0], 0]) == sgn)
        if fs.sum() < 50:
            continue
        cols, bad = [], []
        for mi in np.unique(fm[fs]):
            img = s.g.texture_image(mats[mi], "baseColorTexture")
            if img is None:
                continue
            arr = np.asarray(img.convert("RGB"))
            uv = _face_samples(s.UV, s.F[fs & (fm == mi)])
            c = _sample(arr, uv).reshape(-1, 3)
            cols.append(c)
        if not cols:
            continue
        c = np.concatenate(cols)
        u = unpainted(c)
        L = lab(c[~u]) if (~u).sum() > 50 else None
        med[side] = None if L is None else np.median(L, 0)
        out[side] = {"faces": int(fs.sum()), "unpainted_share": round(float(u.mean()), 4),
                     "tone_lab": None if L is None else np.round(med[side], 1).tolist()}
        if u.mean() > HAND_UNPAINTED:
            f.append(f"the {side} hand: {u.mean():.1%} of its picture under its faces unpainted (near white or empty; "
                     f"limit {HAND_UNPAINTED:.0%})")
    if med.get("left") is not None and med.get("right") is not None:
        de = float(np.linalg.norm(med["left"] - med["right"]))
        out["left_right_de"] = round(de, 1)
        if de > HAND_TONE_DE:
            f.append(f"the two hands' pictures {de:.1f} apart in tone (CIELAB; limit {HAND_TONE_DE})")
    out["fails"] = f
    return out


# ------------------------------------------------------------------------------------------------ topology helpers
def weld(P: np.ndarray, tol: float = 1e-4) -> np.ndarray:
    key = np.round(np.asarray(P) / tol).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    return inv.ravel()


def components(P: np.ndarray, F: np.ndarray, tol: float = 1e-4) -> np.ndarray:
    """A label per face: which connected piece (positions welded) it belongs to."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    w = weld(P, tol)
    Fw = w[F]
    n = int(w.max()) + 1
    A = coo_matrix((np.ones(len(F) * 2), (np.r_[Fw[:, 0], Fw[:, 1]], np.r_[Fw[:, 1], Fw[:, 2]])), shape=(n, n))
    _, lab_ = connected_components(A, directed=False)
    return lab_[Fw[:, 0]]


def boundary_loops(P: np.ndarray, F: np.ndarray, tol: float = 1e-4) -> list[dict]:
    """Open boundary loops (positions welded): each with its ordered welded ids, its length, centre and edges."""
    w = weld(P, tol)
    Fw = w[F]
    E = np.sort(np.concatenate([Fw[:, [0, 1]], Fw[:, [1, 2]], Fw[:, [2, 0]]]), 1)
    u, c = np.unique(E, axis=0, return_counts=True)
    be = u[c == 1]
    Pw = np.zeros((int(w.max()) + 1, 3))
    Pw[w] = P
    adj = defaultdict(list)
    for a, b in be:
        adj[a].append(b)
        adj[b].append(a)
    seen, loops = set(), []
    for a, _ in be:
        if a in seen:
            continue
        comp, st = [a], [a]
        seen.add(a)
        while st:
            x = st.pop()
            for y in adj[x]:
                if y not in seen:
                    seen.add(y)
                    comp.append(y)
                    st.append(y)
        cs = set(comp)
        ed = np.array([e for e in be if e[0] in cs], int).reshape(-1, 2)
        L = np.linalg.norm(Pw[ed[:, 0]] - Pw[ed[:, 1]], axis=1)
        loops.append({"ids": np.array(comp), "edges": ed, "length_m": float(L.sum()), "centre": Pw[comp].mean(0),
                      "P": Pw[comp], "edge_len": L, "edge_mid": (Pw[ed[:, 0]] + Pw[ed[:, 1]]) / 2})
    loops.sort(key=lambda d: -d["length_m"])
    return loops, w, Pw


def _surface_points(P: np.ndarray, F: np.ndarray, per_face: int = 3) -> np.ndarray:
    """Points on the faces F (their corners and a few inside each), for nearest-surface queries."""
    T = P[F]
    b = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [1 / 3, 1 / 3, 1 / 3], [0.6, 0.2, 0.2], [0.2, 0.6, 0.2],
                  [0.2, 0.2, 0.6], [0.5, 0.5, 0], [0, 0.5, 0.5], [0.5, 0, 0.5]])
    return np.einsum("kj,fjd->fkd", b, T).reshape(-1, 3)


# ------------------------------------------------------------------------------------------------ R0.8 collar
def find_collar(P: np.ndarray, F: np.ndarray, neck: np.ndarray | None, comp: np.ndarray | None = None,
                fm=None, mat_names=None) -> np.ndarray:
    """The collar piece's faces: any face of a material named *_collar (body.mend marks it so); else the join's yoke
    as it arrives, a piece of its own (not welded to the body), round the neck: the second-largest piece whose middle
    is within 6 cm of the neck's line and that spans its height round it."""
    if fm is not None and mat_names is not None:
        mk = np.array(["_collar" in str(mat_names[m]) if 0 <= m < len(mat_names) else False for m in fm])
        if mk.any():
            return mk
    if comp is None:
        comp = components(P, F)
    if neck is None:
        return np.zeros(len(F), bool)
    big = np.bincount(comp).argmax()
    best, best_n = None, 0
    for c in np.unique(comp):
        if c == big:
            continue
        sel = comp == c
        if sel.sum() < 200:
            continue
        Q = P[F[sel]].reshape(-1, 3)
        mid = Q.mean(0)
        if np.hypot(mid[0] - neck[0], mid[2] - neck[2]) < 0.06 and Q[:, 1].min() < neck[1] < Q[:, 1].max() + 0.08:
            if sel.sum() > best_n:
                best, best_n = sel, int(sel.sum())
    return best if best is not None else np.zeros(len(F), bool)


def collar(P: np.ndarray, F: np.ndarray, fm: np.ndarray, mats: list, neck, texs: list | None = None,
           UV: np.ndarray | None = None, cf: np.ndarray | None = None) -> dict:
    """R0.8: the collar's rim against the body it ends on, by sector round the neck; its roughness against the clothing
    beside its rim; how much of it is one flat texel."""
    from scipy.spatial import cKDTree
    names = [m.get("name", "") for m in mats]
    if cf is None:
        cf = find_collar(P, F, None if neck is None else np.asarray(neck, float), fm=fm, mat_names=names)
    if not cf.any():
        return {"measured": False, "why": "no collar piece (the body's own shoulders, or one surface after a remesh)",
                "fails": []}
    loops, w, Pw = boundary_loops(P, F[cf])
    if not loops:
        return {"measured": False, "why": "the collar has no open edge", "fails": []}
    # build P: the rim is a ring round the neck, not a nick in the collar: the lowest of its long open edges (a
    # three-point hole in a hem was taken for the rim, and the mend moved it 76 mm)
    long_ = [d for d in loops if d.get("length_m", 0.0) >= 0.25] or loops
    rim = min(long_, key=lambda d: d["centre"][1])      # its lower ring (the upper one sits inside the neck)
    rest_f = ~cf
    t = cKDTree(_surface_points(P, F[rest_f]))           # the body's own surface: every face but the collar's
    d, _ = t.query(rim["P"])
    c = rim["P"].mean(0)
    ang = np.degrees(np.arctan2(rim["P"][:, 0] - c[0], rim["P"][:, 2] - c[2]))
    sectors = []
    for k in range(COLLAR_SECTORS):
        a0 = -180 + k * 360 / COLLAR_SECTORS
        sel = (ang >= a0) & (ang < a0 + 360 / COLLAR_SECTORS)
        sectors.append(None if not sel.any() else round(float(np.median(d[sel]) * 1000), 1))
    out = {"collar_faces": int(cf.sum()), "rim_points": int(len(rim["P"])), "rim_y_m": round(float(c[1]), 3),
           "rim_standoff_mm": {"median": round(float(np.median(d) * 1000), 1),
                               "p90": round(float(np.percentile(d, 90) * 1000), 1),
                               "max": round(float(d.max() * 1000), 1)},
           "by_sector_mm": sectors,
           "sectors_from": "front-relative angles from -180 (behind) through 0 (front), each 45 degrees"}
    f = []
    worst = max((x for x in sectors if x is not None), default=0)
    if worst > COLLAR_RIM_MM or out["rim_standoff_mm"]["p90"] > COLLAR_RIM_P90_MM:
        f.append(f"the collar piece stands off the body: its lower rim {out['rim_standoff_mm']['median']} mm off "
                 f"(90th percentile {out['rim_standoff_mm']['p90']} mm, worst sector {worst} mm; limit "
                 f"{COLLAR_RIM_MM} mm in every sector): it reads as a cape")
    # roughness: the collar's faces against the clothing's faces within 4 cm below its rim
    def rough(m):
        return float(((mats[m].get("pbrMetallicRoughness") or {}).get("roughnessFactor", 1.0))) if 0 <= m < len(mats) else 1.0
    cen = P[F].mean(1)
    rim_t = cKDTree(rim["P"])
    dr, _ = rim_t.query(cen)
    beside = rest_f & (dr < 0.04) & (cen[:, 1] < c[1] + 0.01)
    rc = np.array([rough(m) for m in fm[cf]])
    rb = np.array([rough(m) for m in fm[beside]]) if beside.any() else np.array([])
    out["roughness"] = {"collar": round(float(np.median(rc)), 3),
                        "clothing_beside": None if not len(rb) else round(float(np.median(rb)), 3),
                        "collar_materials": sorted({names[m] for m in fm[cf] if 0 <= m < len(names)}),
                        "beside_materials": sorted({names[m] for m in fm[beside] if 0 <= m < len(names)})}
    if len(rb) and abs(out["roughness"]["collar"] - out["roughness"]["clothing_beside"]) > COLLAR_ROUGH_STEP:
        f.append(f"the collar's shine is not the clothing's: roughness {out['roughness']['collar']} against "
                 f"{out['roughness']['clothing_beside']} beside it")
    if UV is not None:
        Fc = F[cf]
        spread = np.ptp(UV[Fc], axis=1).max(-1)
        uvs = UV[Fc].mean(1)
        flat = float((np.linalg.norm(uvs - np.median(uvs, 0), axis=1) < 0.002).mean())
        out["one_texel_share"] = round(flat, 3)
        if flat > COLLAR_FLAT_LIMIT:
            f.append(f"the collar wears one flat colour ({flat:.0%} of its faces on one texel), not the clothing's own")
    out["fails"] = f
    return out


# ------------------------------------------------------------------------------------------------ R0.8 torn edges
def torn_edges(P: np.ndarray, F: np.ndarray, others: list[tuple[np.ndarray, np.ndarray]] | None = None,
               head_floor_y: float | None = None, openings: list | None = None) -> dict:
    """R0.8: open boundary of the drawn body that can be seen: an open edge further than COVER_M from any other surface
    of the figure (the rest of the body away from that edge's own faces, the head's meshes) is torn. Loops wholly above
    the head's lowest point sit inside its neck. `openings`: [{"centre", "radius_m"}] marked openings (wrists under a
    sleeve are covered by the sleeve and need no mark)."""
    from scipy.spatial import cKDTree
    loops, w, Pw = boundary_loops(P, F)
    if not loops:
        return {"open_m": 0.0, "loops": [], "fails": []}
    comp = components(P, F)
    # the surface each loop could be covered by: every face not touching that loop's own vertices' ring
    pts_all = [(_surface_points(P, F), np.repeat(comp, 1))]
    other_pts = [ _surface_points(Po, Fo) for Po, Fo in (others or []) ]
    t_other = cKDTree(np.concatenate(other_pts)) if other_pts else None
    Fw = w[F]
    vert_faces = defaultdict(list)
    for fi, tri in enumerate(Fw):
        for v in tri:
            vert_faces[v].append(fi)
    # every open edge, sampled along its length: two open edges lying on one another are a seam (zipped), not a tear
    allE = np.concatenate([lp["edges"] for lp in loops])
    ts = np.linspace(0, 1, 9)
    samp = (Pw[allE[:, 0]][:, None, :] * (1 - ts)[None, :, None] + Pw[allE[:, 1]][:, None, :] * ts[None, :, None])
    samp_e = np.repeat(np.arange(len(allE)), len(ts))
    t_seam = cKDTree(samp.reshape(-1, 3))

    def zipped(edges, mids):
        d, k = t_seam.query(mids, k=24)
        out = np.zeros(len(mids), bool)
        for r in range(len(mids)):
            a, b_ = edges[r]
            for dist, kk in zip(d[r], k[r]):
                e = allE[samp_e[kk]]
                if a in e or b_ in e:
                    continue
                out[r] = dist <= SEAM_M
                break
        return out
    seen_m, rows = 0.0, []
    for lp in loops:
        if head_floor_y is not None and lp["P"][:, 1].min() > head_floor_y:
            rows.append({"length_m": round(lp["length_m"], 3), "centre_m": np.round(lp["centre"], 3).tolist(),
                         "seen_m": 0.0, "why": "inside the head's neck"})
            continue
        if openings and any(np.linalg.norm(lp["centre"] - np.asarray(o["centre"])) < o["radius_m"] for o in openings):
            rows.append({"length_m": round(lp["length_m"], 3), "centre_m": np.round(lp["centre"], 3).tolist(),
                         "seen_m": 0.0, "why": "a marked opening"})
            continue
        # faces near this loop (2 rings) are its own; the rest of the figure may cover it
        ring = set(int(x) for x in lp["ids"])
        own = set()
        for _ in range(3):
            fs = {fi for v in ring for fi in vert_faces[v]}
            own |= fs
            ring = {int(v) for fi in fs for v in Fw[fi]}
        keep = np.ones(len(F), bool)
        keep[list(own)] = False
        cov = np.full(len(lp["edge_mid"]), np.inf)
        if keep.any():
            t_body = cKDTree(_surface_points(P, F[keep]))
            cov = np.minimum(cov, t_body.query(lp["edge_mid"])[0])
        if t_other is not None:
            cov = np.minimum(cov, t_other.query(lp["edge_mid"])[0])
        zp = zipped(lp["edges"], lp["edge_mid"])
        vis = (cov > COVER_M) & ~zp
        sm = float(lp["edge_len"][vis].sum())
        seen_m += sm
        rows.append({"length_m": round(lp["length_m"], 3), "seen_m": round(sm, 3), "zipped_m": round(float(
                     lp["edge_len"][zp].sum()), 3),
                     "centre_m": np.round(lp["centre"], 3).tolist(),
                     "y_m": [round(float(lp["P"][:, 1].min()), 3), round(float(lp["P"][:, 1].max()), 3)]})
    rows.sort(key=lambda r: -r["seen_m"])
    f = []
    if seen_m > TORN_LIMIT_M:
        top = [r for r in rows if r["seen_m"] > 0][:4]
        where = "; ".join(f"{r['seen_m']} m at {r['centre_m']}" for r in top)
        f.append(f"torn edges: {seen_m:.2f} m of open edge can be seen (limit {TORN_LIMIT_M} m): {where}")
    return {"open_m": round(sum(lp["length_m"] for lp in loops), 3), "seen_m": round(seen_m, 3), "loops": rows[:12],
            "fails": f}


# ------------------------------------------------------------------------------------------------ R0.8 hips
def leg_length(jp: dict, B) -> float:
    return float(np.linalg.norm(jp[B("LeftUpLeg")] - jp[B("LeftLeg")]) + np.linalg.norm(jp[B("LeftLeg")] - jp[B("LeftFoot")]))


def hips_drop(rest_jp: dict, posed: dict[str, dict], B, floor_rest: float | None = None) -> dict:
    """R0.8: in each pose, (the hips' rest height - their height posed) / the leg's length, and the lowest foot's height
    above the floor. posed: {pose: joint positions (engine's or processor's)}. The floor is the lowest foot at rest."""
    leg = leg_length(rest_jp, B)
    hip0 = float(rest_jp[B("Hips")][1])
    feet = [B("LeftFoot"), B("RightFoot")] + [x for x in (B("LeftToeBase"), B("RightToeBase")) if x]
    floor = float(min(rest_jp[k][1] for k in feet if k)) if floor_rest is None else floor_rest
    out, f = {"leg_m": round(leg, 3)}, []
    for pose, jp in posed.items():
        drop = (hip0 - float(jp[B("Hips")][1])) / max(leg, 1e-6)
        foot = float(min(jp[k][1] for k in feet if k and k in jp)) - floor
        out[pose] = {"hips_drop_share": round(drop, 3), "feet_above_floor_m": round(foot, 3)}
        want = SQUAT_DROP if pose == "deep_squat" else SIT_DROP if pose == "sit" else None
        if want is None:
            continue
        if drop < want:
            f.append(f"{pose.replace('_', ' ')}: the hips drop {drop:.2f} of the leg (at least {want}): it barely moves")
        if abs(foot) > FEET_FLOOR_M:
            f.append(f"{pose.replace('_', ' ')}: the feet {foot * 100:.0f} cm off the floor (within "
                     f"{FEET_FLOOR_M * 100:.0f} cm)")
    out["fails"] = f
    return out


def ground(s, rot: dict, trn: dict, B) -> dict:
    """R3.6: the hips' place for a pose so the lowest foot stays on the floor (the body set's squat and sit are made by
    turning the legs; without this the hips hang where they were and the feet lift)."""
    jr = s.joint_positions()
    feet = [k for k in (B("LeftFoot"), B("RightFoot"), B("LeftToeBase"), B("RightToeBase")) if k]
    floor = min(float(jr[k][1]) for k in feet)
    jp = s.joint_positions(None, 0.0, rot, trn=trn)
    lift = min(float(jp[k][1]) for k in feet) - floor
    hips = B("Hips")
    W = s.world(None, 0.0, rot, trn=trn)
    pi = s.parent.get(s.by_name[hips])
    Rp = W[pi][:3, :3] if pi is not None else np.eye(3)
    local = np.linalg.solve(Rp, np.array([0.0, -lift, 0.0]))
    base = np.asarray(trn.get(hips, s.nodes[s.by_name[hips]].get("translation", [0, 0, 0])), float)
    return {**trn, hips: (base + local).tolist()}


def motion_drop(s, clip: str, B, frames: int = 24) -> float:
    jr = s.joint_positions()
    leg = leg_length(jr, B)
    feet = [B("LeftFoot"), B("RightFoot")]

    def h(jp):
        return float(jp[B("Hips")][1] - min(jp[k][1] for k in feet))
    r0 = h(jr)
    dur = s.clips()[clip]
    return max((r0 - h(s.joint_positions(clip, t))) / leg for t in np.linspace(0, dur, frames))
