"""Build F, block A1: eyes that match at rest.

The gate's old eye check (shapes.eye_view) put the iris's top at the eyeball's centre plus the iris's radius, as if every
eye looked straight down the head's forward. A fitted head's eyeballs are carried rigidly, each with its own small turn,
so the iris can sit millimetres off that place: the number passed while the engine's stills showed one lid lower, both
eyes staring and the gaze splayed. Here every number is measured where the iris really is.

Per eye at rest, from the front (an orthographic camera square to the head's own frame), the iris found as the part of
the eye's inner ball within the iris's angle of its own forward:

- `opening`: the visible eye's height through the iris's middle, as a share of the iris's height;
- `white_above_mm`, `white_below_mm`: eye white showing over and under the iris, in that band, real millimetres;
- `iris_covered`: the share of the iris the lids hide;
- `gaze`: the eye's forward against the head's (yaw to its left, pitch up, degrees), and how far each is off straight.

Judged (LIMITS): the two openings differing by more than 10%; white above the iris at rest; the two gazes more than 3
degrees apart, or either more than 2 degrees from straight ahead. Measured on the very file the engine loads
(`measure_glb`) and, the same way, on a head's state while it is being made (`measure_state`).

The fix (`converge`, `set_lids`): both eyeballs turned to look at one point 1.5 m ahead; each eye's lids set from the
portrait's own opening of that eye (its landmarks), the upper lid over the iris's top, the asymmetry the portrait
truly has kept up to the limit and no further.
"""
from __future__ import annotations

import math

import numpy as np

from ..geom import cameras

LIMITS = {"opening_differ": 0.10, "white_above_mm": 0.2, "gaze_apart_deg": 3.0, "gaze_off_deg": 2.0}
MEET_MM = 1500.0              # the point both eyes look at, ahead of the eyes' middle
PUPIL_DISTANCE_MM = 63.0      # real sizes come from the eyes, as everywhere in the head and hair lanes
UPPER_COVER = (0.10, 0.30)    # the upper lid over the iris at rest: at least its top tenth, at most three tenths
LOWER_COVER = (-0.06, 0.20)   # the lower lid: from a little white under the iris to a fifth over it
SIZE = 480                    # pixels across one eye's picture (about 0.1 mm a pixel on a real eye)

# MediaPipe's points: upper lid, lower lid, iris centre, the iris's four edge points
PORTRAIT_EYE = {"L": (386, 374, 473, (474, 475, 476, 477)), "R": (159, 145, 468, (469, 470, 471, 472))}


def _unit(v) -> np.ndarray:
    v = np.asarray(v, float)
    return v / max(float(np.linalg.norm(v)), 1e-12)


def sphere(q: np.ndarray) -> tuple[np.ndarray, float]:
    q = np.asarray(q, float)
    A = np.c_[2 * q, np.ones(len(q))]
    x = np.linalg.lstsq(A, (q ** 2).sum(1), rcond=None)[0]
    return x[:3], float(np.sqrt(max(x[3] + x[:3] @ x[:3], 0.0)))


def head_frame(cL: np.ndarray, cR: np.ndarray, mouth: np.ndarray) -> dict:
    """The head's own frame: right from its right eye to its left (+X on a head facing +Z); up the file's +Y (the
    delivery contract's up) made square to it; forward right x up. (Up from the mouth to the eyes was tried first: the
    teeth sit centimetres in front of the eyes' centres, which tilted "straight ahead" 8 degrees down.) `mouth` only
    says which way is up when the file's +Y is nearly along the eyes' line."""
    mid = (cL + cR) / 2
    right = _unit(cL - cR)
    up = np.array([0.0, 1.0, 0.0])
    if abs(up @ right) > 0.9:
        up = mid - mouth
    up = _unit(up - right * (up @ right))
    fwd = _unit(np.cross(right, up))
    if fwd[2] < 0:            # a head is made facing +Z
        fwd = -fwd
    return {"mid": mid, "right": right, "up": up, "fwd": fwd,
            "mm_per_unit": PUPIL_DISTANCE_MM / max(float(np.linalg.norm(cL - cR)), 1e-12)}


def gaze_angles(fwd: np.ndarray, fr: dict) -> dict:
    x, y, z = fwd @ fr["right"], fwd @ fr["up"], fwd @ fr["fwd"]
    return {"yaw_deg": round(math.degrees(math.atan2(x, z)), 3), "pitch_deg": round(math.degrees(math.atan2(y, math.hypot(x, z))), 3),
            "off_straight_deg": round(math.degrees(math.acos(float(np.clip(fwd @ fr["fwd"], -1, 1)))), 3)}


def analyse_eye(Pocc: np.ndarray, Focc: np.ndarray, is_eye: np.ndarray, c: np.ndarray, r: float, fwd: np.ndarray,
                theta: float, fr: dict, size: int = SIZE) -> dict | None:
    """One eye from the front: which pixels show this eye (between the lids), which of them are the iris (the inner
    ball's points within `theta` of `fwd`), and the iris's whole disc as it would show with no lids."""
    span = r * 4.4
    cam = {"kind": "ortho", "eye": (c + fr["fwd"] * r * 30).tolist(), "target": c.tolist(), "up": fr["up"].tolist(),
           "ortho_size": span, "size": size}
    fa, _ = cameras.id_buffer(Pocc, Focc, cam)
    vis = np.zeros(fa.shape, bool)
    vis[fa >= 0] = is_eye[fa[fa >= 0]]
    # every pixel's ray against the inner ball: the disc is where the near hit lies within theta of the eye's forward
    right, up, view = cameras.basis(cam)
    ys, xs = np.mgrid[0:size, 0:size]
    px = (xs + 0.5) / size - 0.5
    py = 0.5 - (ys + 0.5) / size
    o = np.asarray(cam["eye"], float)[None, None, :] + right[None, None, :] * (px[..., None] * span) + \
        up[None, None, :] * (py[..., None] * span)
    oc = o - c[None, None, :]
    b = (oc @ view)
    cc = (oc * oc).sum(-1) - r * r
    disc_ = b * b - cc
    hit = disc_ >= 0
    tt = -b - np.sqrt(np.clip(disc_, 0, None))
    p = o + tt[..., None] * view[None, None, :]
    cosang = ((p - c[None, None, :]) @ fwd) / r
    disc = hit & (cosang >= math.cos(theta))
    if disc.sum() < 30 or vis.sum() < 30:
        return None
    iris_vis = disc & vis
    cols = np.nonzero(disc.any(0))[0]
    xc = float(cols.mean())
    half = 0.25 * (cols.max() - cols.min() + 1)
    band = (np.arange(size) >= xc - half) & (np.arange(size) <= xc + half)
    rows_disc = np.nonzero(disc[:, band].any(1))[0]
    rows_vis = np.nonzero(vis[:, band].any(1))[0]
    if not len(rows_vis) or not len(rows_disc):
        return None
    px_mm = span / size * fr["mm_per_unit"]
    d_top, d_bot = rows_disc.min(), rows_disc.max()
    v_top, v_bot = rows_vis.min(), rows_vis.max()
    # white above: rows in the band that show the eye above the iris's top (white rows between the lid and the iris)
    white_above = max(0, d_top - v_top)
    white_below = max(0, v_bot - d_bot)
    return {"opening": round((v_bot - v_top + 1) / (d_bot - d_top + 1), 4),
            "white_above_mm": round(white_above * px_mm, 3), "white_below_mm": round(white_below * px_mm, 3),
            "iris_covered": round(1.0 - iris_vis.sum() / max(disc.sum(), 1), 4),
            "upper_over_iris": round((v_top - d_top) / (d_bot - d_top + 1), 4),
            "lower_over_iris": round((d_bot - v_bot) / (d_bot - d_top + 1), 4),
            "iris_height_mm": round((d_bot - d_top + 1) * px_mm, 3), "mm_per_px": round(px_mm, 4),
            "_masks": (vis, disc)}


def judge(m: dict) -> list[str]:
    """Each fault by name (the gate's `measurement_fails` form)."""
    fails = []
    L, R = m.get("L"), m.get("R")
    if not L or not R:
        return ["eyes at rest: " + ("neither eye" if not L and not R else "one eye") + " could be measured"]
    o1, o2 = L["opening"], R["opening"]
    diff = abs(o1 - o2) / max(o1, o2, 1e-9)
    if diff > LIMITS["opening_differ"]:
        fails.append(f"eyes at rest: the openings differ by {diff:.0%} (L {o1:.2f}, R {o2:.2f} of the iris; limit "
                     f"{LIMITS['opening_differ']:.0%})")
    for s, e in (("L", L), ("R", R)):
        if e["white_above_mm"] > LIMITS["white_above_mm"]:
            fails.append(f"eyes at rest: white above the {s} iris, {e['white_above_mm']:.2f} mm")
        if e["gaze"]["off_straight_deg"] > LIMITS["gaze_off_deg"]:
            fails.append(f"eyes at rest: the {s} eye looks {e['gaze']['off_straight_deg']:.1f} degrees off straight ahead "
                         f"(yaw {e['gaze']['yaw_deg']:+.1f}, pitch {e['gaze']['pitch_deg']:+.1f}; limit {LIMITS['gaze_off_deg']})")
    if m["gaze_apart_deg"] > LIMITS["gaze_apart_deg"]:
        fails.append(f"eyes at rest: the two gazes are {m['gaze_apart_deg']:.1f} degrees apart (limit {LIMITS['gaze_apart_deg']})")
    return fails


def _finish(per: dict, fwds: dict, fr: dict, src: str, judge_it: bool = True) -> dict:
    out = {"source": src, "limits": LIMITS}
    for s in ("L", "R"):
        e = per.get(s)
        if e is not None:
            e.pop("_masks", None)
            e["gaze"] = gaze_angles(fwds[s], fr)
        out[s] = e
    out["gaze_apart_deg"] = round(math.degrees(math.acos(float(np.clip(fwds["L"] @ fwds["R"], -1, 1)))), 3)
    out["fails"] = judge(out) if judge_it else []
    out["clean"] = not out["fails"]
    return out


# ------------------------------------------------------------------------------------------------ on a head's state
def _state_parts(t: dict, P: np.ndarray, iris_share: float):
    from . import template as tm
    from .export import eye_axis
    from .shapes import EYE_COVER
    ax = {s: eye_axis(t, P, s) for s in ("L", "R")}
    mouth_ids = np.concatenate([t["parts"].get(k, np.zeros(0, np.int64)) for k in ("teeth", "gums_tongue")])
    mouth = P[mouth_ids].mean(0) if len(mouth_ids) else (ax["L"]["c"] + ax["R"]["c"]) / 2 - [0, 0.08, 0]
    fr = head_frame(ax["L"]["c"], ax["R"]["c"], mouth)
    theta = math.asin(float(np.clip(iris_share, 0.05, 0.95)))
    return ax, fr, theta, tm


def drawn_state(t: dict, P: np.ndarray, iris_share: float, fr: dict, img=None, size: int = SIZE) -> dict:
    """Each eye's forward as the export will draw it: the export paints one map for both inner balls (on the template's
    left eye, straight ahead) and the two balls share it, so an eye's iris is where its own UVs put that painting, which
    need not be where its shell's front is."""
    from .export import eye_axis, iris_map
    if img is None:
        img = iris_map(t, P, np.array([90.0, 70.0, 55.0]), iris_share=iris_share)
    out = {}
    for s in ("L", "R"):
        fi = t["parts"].get(f"iris_{s}")
        ax = eye_axis(t, P, s)
        from . import template as tm
        faces = tm.faces_of(t, [f"iris_{s}"])
        if img is None or not len(faces):
            out[s] = {"fwd": ax["fwd"], "theta": math.asin(iris_share), "how": "the shell's front (no map)"}
            continue
        Fc = t["F"][faces]
        uv = t["UV"][t["FT"][faces]].reshape(-1, 2)
        uvw = np.c_[uv[:, 0] - np.floor(uv[:, 0]), 1.0 - uv[:, 1]]
        p3 = P[Fc].reshape(-1, 3)
        got = drawn_iris(p3, np.arange(len(p3)).reshape(-1, 3), uvw, img, ax["c"], ax["r_inner"], fr, size)
        out[s] = ({"fwd": got["fwd"], "theta": got["theta"], "how": "the iris as the export draws it"} if got else
                  {"fwd": ax["fwd"], "theta": math.asin(iris_share), "how": "the shell's front (not found on the map)"})
        out[s]["shell_fwd"] = ax["fwd"]
    return out


def measure_state(t: dict, P: np.ndarray, iris_share: float, size: int = SIZE, drawn: dict | None = None,
                  sides=("L", "R")) -> dict:
    """`drawn`: each eye's drawn forward as drawn_state gives it (found again when not given; a caller that only moves
    the lids can pass it, since the lids do not move the iris)."""
    ax, fr, theta, tm = _state_parts(t, P, iris_share)
    if drawn is None:
        drawn = drawn_state(t, P, iris_share, fr)
    per, fwds = {}, {}
    for s in ("L", "R"):
        if s not in sides:
            per[s], fwds[s] = None, drawn[s]["fwd"]
            continue
        fi = tm.faces_of(t, list(t.get("eye_cover") or ["face", "head_neck", "eye_socket_L", "eye_socket_R"])
                         + [f"eyeball_{s}"])
        is_eye = np.isin(fi, tm.faces_of(t, [f"eyeball_{s}"]))
        dw = drawn[s]
        per[s] = analyse_eye(P, t["F"][fi], is_eye, ax[s]["c"], ax[s]["r_inner"], dw["fwd"], dw["theta"], fr, size)
        if per[s] is not None:
            per[s]["forward_from"] = dw["how"]
            per[s]["iris_vs_shell_deg"] = round(math.degrees(math.acos(float(np.clip(dw["fwd"] @ ax[s]["fwd"], -1, 1)))), 3)
        fwds[s] = dw["fwd"]
    return _finish(per, fwds, fr, "state", judge_it=len(sides) == 2)


# ------------------------------------------------------------------------------------------------ on the file
def _prims(g) -> dict:
    """{node name: [(P, F, material name, material dict, uv)]} for every mesh node, in its bind space."""
    nodes, meshes, mats = g.j.get("nodes", []), g.j.get("meshes", []), g.j.get("materials", [])
    skinned = {n.get("mesh") for n in nodes if "skin" in n}
    world = g.world_matrices()
    out = {}
    for i, n in enumerate(nodes):
        if "mesh" not in n:
            continue
        m = np.eye(4) if n["mesh"] in skinned else world[i]
        name = n.get("name") or meshes[n["mesh"]].get("name") or f"node{i}"
        for prim in meshes[n["mesh"]].get("primitives", []):
            if prim.get("mode", 4) != 4 or "POSITION" not in prim.get("attributes", {}):
                continue
            p = g.accessor(prim["attributes"]["POSITION"]).astype(np.float64)
            p = (np.c_[p, np.ones(len(p))] @ m.T)[:, :3]
            f = (g.accessor(prim["indices"]).reshape(-1, 3).astype(np.int64) if "indices" in prim
                 else np.arange(len(p) - len(p) % 3).reshape(-1, 3))
            mat = mats[prim["material"]] if prim.get("material") is not None else {}
            uv = g.accessor(prim["attributes"]["TEXCOORD_0"]).astype(np.float64) if "TEXCOORD_0" in prim["attributes"] else None
            out.setdefault(name, []).append((p, f, str(mat.get("name") or ""), mat, uv))
    return out


SEE_THROUGH = ("lash", "occlusion", "cornea", "blend", "lacrimal", "brow")


def _opaque(matname: str, mat: dict) -> bool:
    n = matname.lower()
    if any(k in n for k in SEE_THROUGH):
        return False
    return mat.get("alphaMode", "OPAQUE") != "BLEND"


def _iris_from_render(g, prim, c: np.ndarray, r: float, fr: dict, size: int = SIZE):
    p, f, name, mat, uv = prim
    img = g.texture_image(mat, "baseColorTexture") if uv is not None else None
    if img is None:
        return None
    return drawn_iris(p, f, np.c_[uv[:, 0] - np.floor(uv[:, 0]), uv[:, 1] - np.floor(uv[:, 1])], img, c, r, fr, size)


def drawn_iris(p: np.ndarray, f: np.ndarray, uvw: np.ndarray, img, c: np.ndarray, r: float, fr: dict, size: int = SIZE):
    """Where the engine draws the iris: the eye's inner ball rendered alone from the front with its own map; the iris
    and pupil are its pixels that are not the sclera's white; their middle, cast back onto the ball, is the eye's
    forward, and their area its angle. (Sampling the map at the ball's vertices was tried first: the ball's mesh is
    uneven and its back half is painted black, so the forward came out 5 degrees off.)"""
    from ..geom import raster
    T = img.convert("RGB")
    span = r * 4.4
    cam = {"kind": "ortho", "eye": (c + fr["fwd"] * r * 30).tolist(), "target": c.tolist(), "up": fr["up"].tolist(),
           "ortho_size": span, "size": size}
    scr = cameras.project(p, cam)
    mask, _d, col, _fa = raster.rasterize(scr, f, size, uv=uvw, tex=T, want_color=True)
    if col is None or mask.sum() < 50:
        return None
    col = np.asarray(col, float)
    col = col / 255.0 if col.max() > 1.5 else col
    mx, mn = col.max(-1), col.min(-1)
    # the white's own level comes from the map's painter (build Q: a fixed 0.72 took a white painted at 0.70 for iris,
    # the whole ball; the lids were then set to an "iris" twice its size and the eyes half shut)
    from .export import SCLERA_WHITE
    iris = mask & ((mx < max(SCLERA_WHITE) - 0.04) | ((mx - mn) > 0.18))
    from scipy import ndimage
    lab, n = ndimage.label(iris)
    if n == 0:
        return None
    # the iris and pupil: the piece nearest the ball's middle in the picture, its holes filled
    cy, cx = np.array(mask.shape) / 2
    best = min(range(1, n + 1), key=lambda k: np.hypot(*(np.array(ndimage.center_of_mass(lab == k)) - [cy, cx])))
    disc = ndimage.binary_fill_holes(lab == best)
    ys, xs = np.nonzero(disc)
    o, dvec = cameras.pixel_ray(cam, float(xs.mean()) + 0.5, float(ys.mean()) + 0.5)
    oc = o - c
    b = oc @ dvec
    q = b * b - (oc @ oc - r * r)
    if q < 0:
        return None
    hit = o + (-b - math.sqrt(q)) * dvec
    fwd = _unit(hit - c)
    rad = math.sqrt(disc.sum() / math.pi) * span / size
    return {"fwd": fwd, "theta": math.asin(min(rad / r, 0.95)), "pixels": int(disc.sum())}


def measure_glb(path, size: int = SIZE) -> dict:
    """The eyes at rest on the very .glb the engine loads (meshes Head, Eye_L, Eye_R, Teeth; morph targets at zero)."""
    from ..geom.meshio import Glb
    g = Glb.load(path)
    pr = _prims(g)
    for need in ("Eye_L", "Eye_R"):
        if need not in pr:
            return {"source": "file", "fails": [f"eyes at rest: no {need} mesh in the file"], "clean": False}
    eye = {}
    for s in ("L", "R"):
        ps = pr[f"Eye_{s}"]
        tex = [q for q in ps if (q[3].get("pbrMetallicRoughness") or {}).get("baseColorTexture")]
        iris_prim = next((q for q in ps if "iris" in q[2].lower()), tex[0] if tex else ps[0])
        corn = next((q for q in ps if "cornea" in q[2].lower()), None)
        c, r = sphere(iris_prim[0])
        eye[s] = {"c": c, "r": r, "prim": iris_prim, "cornea": corn}
    mouth = None
    for k in ("Teeth", "Tongue"):
        if k in pr:
            mouth = np.concatenate([q[0] for q in pr[k]]).mean(0)
            break
    if mouth is None:
        mouth = (eye["L"]["c"] + eye["R"]["c"]) / 2 - np.array([0, 2.5 * eye["L"]["r"], 0])
    fr = head_frame(eye["L"]["c"], eye["R"]["c"], mouth)
    for s in ("L", "R"):
        e = eye[s]
        found = _iris_from_render(g, e["prim"], e["c"], e["r"], fr, size)
        if found is not None:
            e.update(fwd=found["fwd"], theta=found["theta"], how="the iris as drawn by its own map")
        elif e["cornea"] is not None:
            e.update(fwd=_unit(e["cornea"][0].mean(0) - e["c"]), theta=math.asin(0.42), how="the cornea's middle")
        else:
            e.update(fwd=fr["fwd"], theta=math.asin(0.42), how="none found: assumed straight")
    per, fwds = {}, {}
    for s in ("L", "R"):
        Ps, Fs, tag = [], [], []
        base = 0
        for nm in ("Head", f"Eye_{s}"):
            for (p, f, mname, mat, _uv) in pr.get(nm, []):
                if nm == "Head" and not _opaque(mname, mat):
                    continue
                if nm != "Head" and "cornea" in mname.lower():
                    continue
                Ps.append(p)
                Fs.append(f + base)
                tag.append(np.full(len(f), nm != "Head"))
                base += len(p)
        e = eye[s]
        per[s] = analyse_eye(np.concatenate(Ps), np.concatenate(Fs), np.concatenate(tag), e["c"], e["r"], e["fwd"],
                             e["theta"], fr, size)
        if per[s] is not None:
            per[s]["iris_angle_deg"] = round(math.degrees(e["theta"]), 2)
            per[s]["forward_from"] = e["how"]
        fwds[s] = e["fwd"]
    return _finish(per, fwds, fr, "file")


def _unit_rows(v: np.ndarray) -> np.ndarray:
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-12)


# ------------------------------------------------------------------------------------------------ the fix
def _rot_to(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    a, b = _unit(a), _unit(b)
    v = np.cross(a, b)
    s, c = float(np.linalg.norm(v)), float(a @ b)
    if s < 1e-12:
        return np.eye(3)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K * ((1 - c) / (s * s))


def converge(t: dict, P: np.ndarray, shapes: dict | None, iris_share: float, meet_mm: float = MEET_MM):
    """Both eyes made to look at one point `meet_mm` ahead of the eyes' middle, along the head's own forward. Two turns
    per eye, each about the eye's own centre:

    1. the inner ball alone, so the iris the export paints on it (one map for both eyes, painted on the template's left
       eye: in the template kit the right inner ball's own layout puts that painting 10 degrees to its right, outward)
       lies under the shell's clear front: the drawn iris and the cornea become one axis;
    2. the whole eyeball, so that axis points at the meeting point.

    Shapes that move the eyeballs are turned with them. Returns (P, shapes, info)."""
    from .export import eye_axis
    ax, fr, _theta, _tm = _state_parts(t, P, iris_share)
    drawn = drawn_state(t, P, iris_share, fr)
    target = fr["mid"] + fr["fwd"] * (meet_mm / fr["mm_per_unit"])
    P = P.copy()
    info = {"meet_mm": meet_mm}

    def turn(ids, R, c):
        P[ids] = (P[ids] - c) @ R.T + c
        if shapes:
            for k, B in list(shapes.items()):
                B = np.asarray(B)
                if B.shape == P.shape and np.abs(B[ids]).max() > 0:
                    B = B.copy()
                    B[ids] = B[ids] @ R.T
                    shapes[k] = B

    for s in ("L", "R"):
        a = ax[s]
        before = gaze_angles(drawn[s]["fwd"], fr)
        inner = t["parts"].get(f"iris_{s}")
        info_s = {"before": before, "shell_before": gaze_angles(a["fwd"], fr)}
        if inner is not None and len(inner) and drawn[s]["how"].startswith("the iris as"):
            # found again after each turn: the drawn disc's middle moves a little less than the ball turns
            total = 0.0
            dw = drawn[s]
            for _it in range(4):
                off = math.degrees(math.acos(float(np.clip(dw["fwd"] @ a["fwd"], -1, 1))))
                if off < 0.1:
                    break
                turn(inner, _rot_to(dw["fwd"], a["fwd"]), a["c"])
                total += off
                dw = drawn_state(t, P, iris_share, fr)[s]
            info_s["inner_ball_turned_deg"] = round(total, 3)
        ids = t["parts"][f"eyeball_{s}"]
        a2 = eye_axis(t, P, s)
        want = _unit(target - a2["c"])
        R2 = _rot_to(a2["fwd"], want)
        turn(ids, R2, a2["c"])
        info_s["turned_deg"] = round(math.degrees(math.acos(float(np.clip(a2["fwd"] @ want, -1, 1)))), 3)
        info[s] = info_s
    after = drawn_state(t, P, iris_share, fr)
    for s in ("L", "R"):
        info[s]["after"] = gaze_angles(after[s]["fwd"], fr)
        info[s]["shell_after"] = gaze_angles(eye_axis(t, P, s)["fwd"], fr)
    return P, shapes, info


def portrait_covers(lm2d: np.ndarray) -> dict:
    """Each eye's lids against its iris in the portrait: how far the upper lid stands over the iris's top and the lower
    lid over its bottom, as shares of the iris's height (positive: the lid covers; negative: white shows)."""
    out = {}
    lm2d = np.asarray(lm2d, float)
    if len(lm2d) < 478:
        return out
    for s, (up, lo, ic, edge) in PORTRAIT_EYE.items():
        rad = float(np.mean([np.linalg.norm(lm2d[k] - lm2d[ic]) for k in edge]))
        if rad < 1:
            continue
        top, bot = lm2d[ic][1] - rad, lm2d[ic][1] + rad
        out[s] = {"upper": round((lm2d[up][1] - top) / (2 * rad), 4), "lower": round((bot - lm2d[lo][1]) / (2 * rad), 4),
                  "opening": round((lm2d[lo][1] - lm2d[up][1]) / (2 * rad), 4)}
    return out


def _cover_targets(port: dict) -> dict:
    """The covers each eye is set to: the portrait's own, held to UPPER_COVER and LOWER_COVER; then the two openings
    brought within LIMITS['opening_differ'] of each other (each moved toward their middle, the portrait's asymmetry
    kept up to the limit and no further)."""
    tg = {}
    for s in ("L", "R"):
        p = port.get(s) or {"upper": 0.15, "lower": 0.0}
        tg[s] = {"upper": float(np.clip(p["upper"], *UPPER_COVER)), "lower": float(np.clip(p["lower"], *LOWER_COVER))}
    o = {s: 1.0 - tg[s]["upper"] - tg[s]["lower"] for s in tg}
    hi, lo = max(o, key=o.get), min(o, key=o.get)
    lim = LIMITS["opening_differ"] * 0.8                     # a margin inside the gate's own limit
    if (o[hi] - o[lo]) / o[hi] > lim:
        mid = (o[hi] + o[lo]) / 2
        want_hi, want_lo = mid * (1 + lim / 2), mid * (1 - lim / 2)
        # the change goes to the upper lid (the lower lid's place is the portrait's)
        tg[hi]["upper"] += o[hi] - want_hi
        tg[lo]["upper"] -= want_lo - o[lo]
        for s in (hi, lo):
            tg[s]["upper"] = float(np.clip(tg[s]["upper"], *UPPER_COVER))
    return tg


def set_lids(t: dict, P: np.ndarray, shapes: dict, iris_share: float, lm2d=None, size: int = 320):
    """Each eye's upper lid (part of its eyeBlink moved into the rest pose, or out of it to open) and lower lid (part of
    its eyeSquint) set so the lids stand over the iris as the portrait's do (held to the covers' ranges, the openings
    within the limit of each other). Each shape keeps the rest: a full blink or squint ends where it did."""
    port = portrait_covers(lm2d) if lm2d is not None else {}
    tg = _cover_targets(port)
    _ax, fr, _th, _tm = _state_parts(t, P, iris_share)
    drawn = drawn_state(t, P, iris_share, fr)          # the lids do not move the iris: found once
    info = {"portrait": port, "targets": tg}
    for s in ("L", "R"):
        for lid, key, lo_, hi_ in (("upper", f"eyeBlink_{s}", -0.25, 0.5), ("lower", f"eyeSquint_{s}", -0.3, 0.9)):
            if key not in shapes:
                continue
            B0 = np.asarray(shapes[key])
            want = tg[s][lid]

            def cover(a, B0=B0, lid=lid):
                m = measure_state(t, P + a * B0, iris_share, size, drawn=drawn, sides=(s,))
                e = m.get(s)
                return None if e is None else (e["upper_over_iris"] if lid == "upper" else e["lower_over_iris"])
            c0 = cover(0.0)
            if c0 is None:
                continue
            # the cover rises with the amount moved in: find the amount that meets the target by halving
            a_lo, a_hi = lo_, hi_
            for _ in range(8):
                mid = (a_lo + a_hi) / 2
                cm = cover(mid)
                if cm is None or cm >= want:
                    a_hi = mid
                else:
                    a_lo = mid
            a = (a_lo + a_hi) / 2
            P = P + a * B0
            shapes[key] = B0 * (1 - a)
            info.setdefault(s, {})[lid] = {"moved_into_rest": round(a, 3), "cover_before": c0, "target": round(want, 4)}
    info["after"] = measure_state(t, P, iris_share, size)
    return P, shapes, info


def match_openings(t: dict, P: np.ndarray, shapes: dict, iris_share: float, size: int = 320):
    """After every other rule has set the lids (the portrait's covers, then the old range of an opening's height over
    its width): if the two openings still differ by more than 80% of the limit, the more open eye's upper lid is
    brought down (part of its blink into the rest pose) until it is within 5% of the other. Returns (P, shapes, info)."""
    _ax, fr, _th, _tm = _state_parts(t, P, iris_share)
    drawn = drawn_state(t, P, iris_share, fr)
    m = measure_state(t, P, iris_share, size, drawn=drawn)
    if not m.get("L") or not m.get("R"):
        return P, shapes, {"done": False, "why": "an eye could not be measured"}
    o = {s: m[s]["opening"] for s in ("L", "R")}
    hi, lo = max(o, key=o.get), min(o, key=o.get)
    if (o[hi] - o[lo]) / o[hi] <= LIMITS["opening_differ"] * 0.8:
        return P, shapes, {"done": False, "why": "within the limit", "openings": o}
    key = f"eyeBlink_{hi}"
    B0 = np.asarray(shapes[key])
    want = o[lo] * 1.05
    a_lo, a_hi = 0.0, 0.4
    for _ in range(8):
        mid = (a_lo + a_hi) / 2
        e = measure_state(t, P + mid * B0, iris_share, size, drawn=drawn, sides=(hi,)).get(hi)
        if e is None or e["opening"] <= want:
            a_hi = mid
        else:
            a_lo = mid
    a = a_hi
    P = P + a * B0
    shapes[key] = B0 * (1 - a)
    after = measure_state(t, P, iris_share, size)
    return P, shapes, {"done": True, "eye": hi, "blink_moved_into_rest": round(a, 3), "openings_before": o,
                       "after": {s: (after[s] or {}).get("opening") for s in ("L", "R")}, "measure": after}
