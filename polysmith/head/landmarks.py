"""head.landmarks (stage H2): the 478 face points found in pictures and cast back onto the surface.

The likeness target is drawn by Polysmith's own renderer from the front and both three-quarter views (unlit: a
generated model's light is painted into its texture), first whole and then close on the face; MediaPipe's Face
Landmarker (Apache-2.0, the model file fetched by fetch.bat into templates/mediapipe_face/files/) finds the points in each
picture; every point is cast onto the triangle under it, and the views are joined, each point weighted by how squarely
its triangle faced that camera. The template's points are found the same way once (a shaded picture of it) and kept in
the cache. The portrait's own points are found in the portrait itself (2D), for the colour bake and the landmark error.

Point numbers are MediaPipe's (0..467 the face mesh, 468..477 the two irises).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from .. import paths, store
from ..geom import cameras
from . import render

MODEL_FILE = "templates/mediapipe_face/files/face_landmarker.task"
VIEWS = {"front": 0.0, "left_34": 35.0, "right_34": -35.0}     # azimuth, degrees; positive turns to the model's left (+X)
SIZE = 768

# A few named points (MediaPipe face mesh numbers), used for framing, the rigid fit and the checks.
NAMED = {"nose_tip": 1, "chin": 152, "forehead": 10, "eye_L_outer": 263, "eye_L_inner": 362, "eye_R_outer": 33,
         "eye_R_inner": 133, "mouth_L": 291, "mouth_R": 61, "lip_upper": 13, "lip_lower": 14,
         "lid_L_upper": 386, "lid_L_lower": 374, "lid_R_upper": 159, "lid_R_lower": 145,
         "iris_L": 473, "iris_R": 468, "brow_L": 334, "brow_R": 105, "cheek_L": 425, "cheek_R": 205,
         "jaw_L": 361, "jaw_R": 132}
# Points that hold their place whatever the face does (for the rigid fit and the error): eye corners, nose, chin edge
STABLE = [33, 133, 362, 263, 1, 4, 5, 195, 197, 6, 168, 2, 98, 327, 55, 285, 107, 336, 61, 291, 152, 199, 175, 9, 8]
# The face's outline (MediaPipe's face oval): where a view's outline falls, not a fixed place on the face; on a target with
# long hair it lands on the hair. Never paired for a fit.
FACE_OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149,
             150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
IRISES = list(range(468, 478))
# The lip and lid contours (MediaPipe's FACEMESH_LIPS and eye rings): kept by the template, not pulled by the fit
LIPS_INNER = [78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308, 324, 318, 402, 317, 14, 87, 178, 88, 95]
EYE_L_RING = [263, 249, 390, 373, 374, 380, 381, 382, 362, 398, 384, 385, 386, 387, 388, 466]
EYE_R_RING = [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246]


class LandmarkError(store.StoreError):
    pass


def model_path() -> Path:
    return paths.root() / MODEL_FILE


def detector():
    """MediaPipe's Face Landmarker in picture mode, one face. Raises LandmarkError with the fix when it cannot start."""
    mp_ = model_path()
    if not mp_.is_file():
        raise LandmarkError(f"the face landmark model is not fetched: run fetch.bat (it goes to {mp_})")
    try:
        import mediapipe as mp
        from mediapipe.tasks.python import vision
        from mediapipe.tasks.python.core.base_options import BaseOptions
    except Exception as e:  # noqa: BLE001
        raise LandmarkError(f"mediapipe is not installed in Polysmith's environment ({e}); run install.bat") from e
    opts = vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path=str(mp_)), num_faces=1,
                                        output_face_blendshapes=False, running_mode=vision.RunningMode.IMAGE)
    lm = vision.FaceLandmarker.create_from_options(opts)
    return lm, mp


def detect(rgb: np.ndarray, det=None) -> np.ndarray | None:
    """(478, 2) pixel positions (x right, y down) in the picture, or None when no face is found."""
    lm, mp = det or detector()
    img = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb[..., :3]))
    res = lm.detect(img)
    if not res.face_landmarks:
        return None
    h, w = rgb.shape[:2]
    pts = res.face_landmarks[0]
    return np.array([[p.x * w, p.y * h] for p in pts], dtype=np.float64)


def _cam(az_deg: float, centre, radius: float, size: int = SIZE, el_deg: float = 0.0) -> dict:
    a, e = math.radians(az_deg), math.radians(el_deg)
    d = np.array([math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e)])
    c = np.asarray(centre, float)
    return {"name": f"az{az_deg:+.0f}", "kind": "ortho", "eye": (c + d * radius * 4).tolist(), "target": c.tolist(),
            "up": [0, 1, 0], "ortho_size": 2 * radius, "size": int(size)}


def _framing(P: np.ndarray) -> tuple[np.ndarray, float]:
    """A first framing on the head: the top part of the model (a head-and-shoulders model is about half head)."""
    lo, hi = P.min(0), P.max(0)
    h = hi[1] - lo[1]
    top = P[P[:, 1] > hi[1] - 0.6 * h]
    c = (top.min(0) + top.max(0)) / 2
    r = max(float(np.ptp(top[:, 0])), float(np.ptp(top[:, 1]))) * 0.6
    return c, r


def _lift(P, F, rendered, pts2d, cam, min_facing=0.25):
    """Each picture point cast onto its triangle: (478, 3) points, (478,) weights (0 = not seen squarely)."""
    fac = render.facing(P, F, cam)
    X = np.full((len(pts2d), 3), np.nan)
    W = np.zeros(len(pts2d))
    for k, (x, y) in enumerate(pts2d):
        p, f = render.surface_point(P, F, rendered["scr"], rendered["face_at"], x, y)
        if p is None:
            continue
        X[k] = p
        W[k] = max(0.0, float(fac[f]) - min_facing) / (1 - min_facing)
    return X, W


def find_on_mesh(P: np.ndarray, F: np.ndarray, uv=None, textures=None, face_tex=None, colours=None, shade: float = 0.0,
                 out_dir: Path | None = None, det=None, views: dict | None = None, say=None) -> dict:
    """The 478 points on a mesh, from the named views. Returns {"points": (478,3) list, "weight": (478,), "views": {...}}."""
    say = say or (lambda m: None)
    det = det or detector()
    views = views or VIEWS
    c0, r0 = _framing(P)
    per = {}
    acc, wacc = np.zeros((478, 3)), np.zeros(478)
    for name, az in views.items():
        cam = _cam(az, c0, r0)
        im = render.render(P, F, cam, uv, textures, face_tex, colours, shade)
        pts = detect(im["rgb"], det)
        if pts is None:
            per[name] = {"found": False, "pass": "whole"}
            say(f"head.landmarks: no face found in the {name} view")
            continue
        # the second pass: close on the face the first pass found
        lo2, hi2 = pts.min(0), pts.max(0)
        cx, cy = (lo2 + hi2) / 2
        sc = cam["ortho_size"] / cam["size"]
        right, up, _ = cameras.basis(cam)
        centre = np.asarray(cam["target"]) + right * (cx - cam["size"] / 2) * sc - up * (cy - cam["size"] / 2) * sc
        r = max(hi2[0] - lo2[0], hi2[1] - lo2[1]) * sc * 0.85
        cam2 = _cam(az, centre, r)
        im2 = render.render(P, F, cam2, uv, textures, face_tex, colours, shade)
        pts2 = detect(im2["rgb"], det)
        if pts2 is not None:
            cam, im, pts = cam2, im2, pts2
        X, W = _lift(P, F, im, pts, cam)
        ok = ~np.isnan(X[:, 0])
        acc[ok] += X[ok] * W[ok, None]
        wacc[ok] += W[ok]
        per[name] = {"found": True, "pass": "close" if pts2 is not None else "whole", "camera": cam,
                     "points_2d": np.round(pts, 2).tolist(), "seen": int((W > 0).sum())}
        if out_dir is not None:
            _save_picture(im["rgb"], pts, Path(out_dir) / f"{name}.png")
            per[name]["picture"] = f"{name}.png"
    if not wacc.any():
        raise LandmarkError("no face was found in any view (see the pictures kept beside the result)")
    pts3 = np.where(wacc[:, None] > 0, acc / np.maximum(wacc[:, None], 1e-12), np.nan)
    # a point seen in no view squarely: the nearest front-view point by number is not good enough; say so
    missing = int(np.isnan(pts3[:, 0]).sum())
    return {"points": pts3, "weight": wacc, "views": per, "missing": missing}


def _save_picture(rgb: np.ndarray, pts: np.ndarray, path: Path) -> None:
    from PIL import Image, ImageDraw
    im = Image.fromarray(rgb).convert("RGB")
    d = ImageDraw.Draw(im)
    for k, (x, y) in enumerate(pts):
        col = (255, 60, 60) if k in STABLE else ((60, 160, 255) if k >= 468 else (60, 230, 90))
        d.ellipse([x - 1.5, y - 1.5, x + 1.5, y + 1.5], fill=col)
    paths.ensure(path.parent)
    im.save(path)


def opening_edges(t: dict) -> np.ndarray:
    """The skin's boundary vertices round the eyes and the mouth (not the neck's lower edge): the lid and lip margins."""
    skin = t["skin"]
    F = t["F"][skin[t["F"]].all(1)]
    E = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1)
    u, c = np.unique(E, axis=0, return_counts=True)
    b = np.unique(u[c == 1])
    P = t["P"]
    face = np.zeros(len(P), bool)
    face[t["parts"]["face"]] = True
    b = b[face[b]]
    from scipy.spatial import cKDTree
    d, _ = cKDTree(P[t["parts"]["head_neck"]]).query(P[b])
    b = b[d > 0.0005]                       # the face's outer edge where it meets the back of the head is not an opening
    ey = P[t["parts"]["eyeball_L"]].mean(0)[1]
    lo = P[t["parts"]["teeth"]].min(0)[1]
    return b[(P[b, 1] > lo - 0.02) & (P[b, 1] < ey + 0.03)]


def _along(P: np.ndarray, ids: np.ndarray, a: int, b: int, n: int, axis_dir: np.ndarray) -> list:
    """n points spread by arc length along the vertices ids (ordered from corner a to corner b by their position along
    axis_dir), the corners not included."""
    order = ids[np.argsort(P[ids] @ axis_dir)]
    chain = np.r_[a, order[(order != a) & (order != b)], b]
    seg = np.linalg.norm(np.diff(P[chain], axis=0), axis=1)
    cum = np.r_[0, np.cumsum(seg)]
    out = []
    for k in range(1, n + 1):
        s_ = cum[-1] * k / (n + 1)
        out.append(int(chain[int(np.argmin(np.abs(cum - s_)))]))
    return out


def contour_vertices(t: dict) -> dict:
    """MediaPipe's eye rings and inner-lip line placed on the template's own opening edges. Upper is told from lower by
    the template's own shapes (a blink moves the upper lid down far more; opening the jaw moves the lower lip)."""
    P = t["P"]
    m = opening_edges(t)
    out = {}
    for side, ring in (("L", EYE_L_RING), ("R", EYE_R_RING)):
        c = P[t["parts"][f"eyeball_{side}"]].mean(0)
        ids = m[np.linalg.norm(P[m] - c, axis=1) < 0.035]
        if len(ids) < 10:
            continue
        outer_is_plus = side == "L"                   # the subject's left eye is on +X; its outer corner is further +X
        xo = ids[np.argmax(P[ids, 0])] if outer_is_plus else ids[np.argmin(P[ids, 0])]
        xi = ids[np.argmin(P[ids, 0])] if outer_is_plus else ids[np.argmax(P[ids, 0])]
        blink = t["shapes"].get(f"eyeBlink_{side}")
        down = -blink[ids, 1] if blink is not None else (P[ids, 1] - c[1])
        upper = ids[down > np.median(down)]
        lower = ids[down <= np.median(down)]
        d = (P[xi] - P[xo]) / max(np.linalg.norm(P[xi] - P[xo]), 1e-9)
        # ring: outer corner, 7 along the lower lid to the inner corner, inner corner, 7 along the upper lid back
        lo7 = _along(P, lower, xo, xi, 7, d)
        up7 = _along(P, upper, xi, xo, 7, -d)
        seq = [xo] + lo7 + [xi] + up7
        for k, v in zip(ring, seq):
            out[k] = int(v)
    teeth_y = P[t["parts"]["teeth"], 1]
    mouth_c = np.array([np.median(P[t["parts"]["teeth"], 0]), float(np.median(teeth_y)), float(P[t["parts"]["teeth"], 2].max())])
    ids = m[(np.abs(P[m, 1] - mouth_c[1]) < 0.03) & (np.linalg.norm(P[m, :2] - mouth_c[:2], axis=1) < 0.05)]
    if len(ids) >= 10:
        jaw = t["shapes"].get("jawOpen")
        down = -jaw[ids, 1] if jaw is not None else -(P[ids, 1] - mouth_c[1])
        lower = ids[down > np.median(down)]
        upper = ids[down <= np.median(down)]
        r_corner = ids[np.argmin(P[ids, 0])]          # MediaPipe 78 is the subject's right corner (-X)
        l_corner = ids[np.argmax(P[ids, 0])]          # 308, the left (+X)
        d = (P[l_corner] - P[r_corner]) / max(np.linalg.norm(P[l_corner] - P[r_corner]), 1e-9)
        up9 = _along(P, upper, r_corner, l_corner, 9, d)
        lo9 = _along(P, lower, l_corner, r_corner, 9, -d)
        seq = [r_corner] + up9 + [l_corner] + lo9
        for k, v in zip(LIPS_INNER, seq):
            out[k] = int(v)
    return out


def lips_seen_line(t: dict, P: np.ndarray, vid) -> dict:
    """Build P, P1.4: where a picture's inner-lip points belong on the head: the line seen between shut lips. The
    template's own inner-lip points sit on the skin's edge, some 5 mm inside the mouth and above (below) the line the
    lips meet on; a face finder puts its inner-lip points on the line that is seen. For each inner-lip point but the two
    corners: in its own column, the upper lip's lowest skin (the lower lip's highest). {landmark: point}."""
    vid = np.asarray(vid)
    ring = vid[LIPS_INNER]
    if (ring < 0).any():
        return {}
    face = np.asarray(t["parts"]["face"])
    half = len(LIPS_INNER) // 2
    up, lo = P[ring[: half + 1]], P[np.r_[ring[half:], ring[:1]]]
    width = abs(float(P[ring[half], 0] - P[ring[0], 0]))
    if width <= 0:
        return {}

    def at(line, x):
        o = np.argsort(line[:, 0])
        return float(np.interp(x, line[o, 0], line[o, 1]))
    out = {}
    for i, k in enumerate(LIPS_INNER):
        if i in (0, half):
            continue
        x = float(P[ring[i], 0])
        y_u, y_l = at(up, x), at(lo, x)
        if y_u <= y_l:
            continue
        yc = 0.5 * (y_u + y_l)
        col = face[(np.abs(P[face, 0] - x) < 0.02 * width) & (P[face, 1] > y_l - 0.1 * width) & (P[face, 1] < y_u + 0.1 * width)]
        side = col[P[col, 1] > yc] if i < half else col[P[col, 1] < yc]
        if not len(side):
            continue
        j = side[np.argmin(P[side, 1])] if i < half else side[np.argmax(P[side, 1])]
        out[int(k)] = P[j].copy()
    return out


def interocular(pts: np.ndarray) -> float:
    """The distance between the eyes (the middles of the two eye-corner pairs): the unit of the landmark error."""
    l = (pts[NAMED["eye_L_outer"]] + pts[NAMED["eye_L_inner"]]) / 2
    r = (pts[NAMED["eye_R_outer"]] + pts[NAMED["eye_R_inner"]]) / 2
    return float(np.linalg.norm(l - r))


# ------------------------------------------------------------------------------------------------ the template's points
def template_points(t: dict, det=None, say=None) -> dict:
    """The template's 478 points, found once on a shaded picture of it and kept in local/cache/templates/."""
    from . import template as tm
    cp = paths.ensure(paths.cache() / "templates") / f"{t['name']}_landmarks_v2.json"
    if cp.is_file():
        d = json.loads(cp.read_text(encoding="utf-8"))
        return {"points": np.asarray(d["points"], float), "weight": np.asarray(d["weight"], float),
                "vertex": d.get("vertex"), "from_cache": True, "file": str(cp)}
    show = t["meshes"]["Head"] + t["meshes"]["Eye_L"] + t["meshes"]["Eye_R"]
    fi = tm.faces_of(t, show)
    F = t["F"][fi]
    mat = [t["materials"][m] for m in t["face_mat"][fi]]
    pal = {"M_IrisLeft": (60, 45, 35), "M_IrisRight": (60, 45, 35), "M_ScleraLeft": (235, 230, 225),
           "M_ScleraRight": (235, 230, 225), "M_EyeLashes": (25, 20, 18)}
    col = np.array([pal.get(m, (214, 170, 145)) for m in mat], float)
    # lashes are drawn thin; a dark band of brow helps the detector find the upper face
    pics = paths.ensure(cp.parent / f"{t['name']}_landmarks_pictures")
    r = find_on_mesh(t["P"], F, colours=col, shade=0.85, out_dir=pics, det=det, say=say)
    pts = r["points"]
    # each point also as its nearest template vertex (the fit pins vertices, not surface points)
    from scipy.spatial import cKDTree
    skin = np.nonzero(t["skin"])[0]
    tree = cKDTree(t["P"][skin])
    ok = ~np.isnan(pts[:, 0])
    vid = np.full(len(pts), -1)
    vid[ok] = skin[tree.query(pts[ok])[1]]
    # the lid and inner-lip points are placed on the openings' own edges by geometry: in a picture of the template the
    # detector puts the eye ring a few millimetres low (lashes and a white eyeball), and the closed mouth's upper and
    # lower inner lines lie on top of each other
    for k, v in contour_vertices(t).items():
        vid[k] = v
        pts[k] = t["P"][v]
        ok[k] = True
    d = {"points": np.where(ok[:, None], pts, 0).tolist(), "weight": np.where(ok, r["weight"], 0).tolist(),
         "vertex": vid.tolist(), "missing": r["missing"], "views": {k: {kk: vv for kk, vv in v.items() if kk != "points_2d"}
                                                                   for k, v in r["views"].items()}}
    cp.write_text(json.dumps(d), encoding="utf-8")
    return {"points": np.asarray(d["points"]), "weight": np.asarray(d["weight"]), "vertex": d["vertex"],
            "from_cache": False, "file": str(cp)}
