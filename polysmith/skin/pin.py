"""skin.pin (K3): the portrait warped so each landmark lies on its own point of the head.

head.bake fits one camera to the portrait (a scaled orthographic one, from the landmarks): what is left over is the
shape of the head against the face in the picture, 17 pixels on the first subject. Pinning takes that out: each
landmark's offset (where the portrait has it, against where the camera puts the head's point) is spread over the
picture by a thin-plate spline (Duchon 1977; Bookstein 1989), held to nothing on a ring well outside the face, and the
portrait is resampled through it. The pinned picture is then laid on the head through the same camera.

Points the camera cannot see squarely (facing it at less than 25 degrees, or behind the head) are left out, and so
are the lips' inner line (it moves with the mouth), the irises, and any point whose offset disagrees with its eight
nearest neighbours' by more than three times their typical disagreement (a landmark on the wrong vertex, not the
face's shape). The warp is checked for folds: the smallest stretch of the map
(its Jacobian's determinant) is said; under 0.2 the spline is smoothed until it is not.

    field(...)            -> {"dx", "dy" (pictures, pixels), "numbers"}
    apply(rgb, field)     -> the pinned picture
"""
from __future__ import annotations

import numpy as np

from . import common as C

FACING_MIN = 0.42            # cos 65 degrees
RESIDUAL_START_PX = 3.0      # the plan's mark to start
STEP = 8                     # the spline is evaluated every STEP pixels and grown back


def _visible(P, F, vid, cam):
    from ..geom import cameras
    from ..head import template as tm
    N = tm.vertex_normals(P, F)
    _right, _up, fwd = cameras.basis(cam)
    face_at, depth = cameras.id_buffer(P, F, cam)
    scr = cameras.project(P[vid], cam)
    S = int(cam["size"])
    ix = np.clip(scr[:, 0].astype(int), 0, S - 1)
    iy = np.clip(scr[:, 1].astype(int), 0, S - 1)
    dmin = np.minimum.reduce([depth[np.clip(iy + dy, 0, S - 1), np.clip(ix + dx, 0, S - 1)]
                              for dy in (-2, 0, 2) for dx in (-2, 0, 2)])
    head_size = float(np.ptp(P[:, 1]))
    seen = scr[:, 2] - dmin < 0.01 * head_size
    facing = -(N[vid] @ fwd)
    return seen & (facing > FACING_MIN), scr[:, :2], facing


def field(P, F_show, vid, use, p2, cam, shape, say=None) -> dict:
    from scipy.interpolate import RBFInterpolator
    from scipy.ndimage import zoom
    h, w = shape[:2]
    vid = np.asarray(vid)
    ok = np.asarray(use, bool) & (vid >= 0) & ~np.isnan(p2[:, 0])
    vis, proj, facing = _visible(P, F_show, np.clip(vid, 0, None), cam)
    ok &= vis
    ok[468:] = False                                   # the irises: not skin, and they turn with the eyes
    d = p2 - proj
    # a point that disagrees with its neighbours is a landmark put on the wrong vertex (or found wrong), not the
    # face's shape: each offset against the median of its 8 nearest's, out when it differs by more than 3 times their
    # typical disagreement (at least 10 pixels)
    from scipy.spatial import cKDTree
    dropped = 0
    for _ in range(3):
        idx = np.nonzero(ok)[0]
        if len(idx) < 20:
            break
        _dd, nb = cKDTree(proj[idx]).query(proj[idx], k=9)
        med = np.median(d[idx][nb[:, 1:]], axis=1)
        dev = np.linalg.norm(d[idx] - med, axis=1)
        lim = max(10.0, 3.0 * 1.4826 * float(np.median(dev)))
        bad = idx[dev > lim]
        if not len(bad):
            break
        ok[bad] = False
        dropped += len(bad)
    # two landmarks on one vertex (or within a pixel and a half) are one point: their offsets averaged
    idx = np.nonzero(ok)[0]
    groups = cKDTree(proj[idx]).query_ball_point(proj[idx], 1.5)
    seen, src, disp = set(), [], []
    for a, g in enumerate(groups):
        if a in seen:
            continue
        seen.update(g)
        src.append(proj[idx[g]].mean(0))
        disp.append(d[idx[g]].mean(0))
    src, disp = np.asarray(src), np.asarray(disp)
    before = np.linalg.norm(d[ok], axis=1)
    # held to nothing on a ring 1.5 face widths out, and at the picture's corners
    fw = C.face_width(p2)
    c = proj[ok].mean(0)
    ang = np.linspace(0, 2 * np.pi, 36, endpoint=False)
    ring = c + 1.5 * fw * np.c_[np.cos(ang), np.sin(ang)]
    corners = np.array([[0, 0], [w, 0], [0, h], [w, h]], float)
    anchors = np.r_[ring, corners]
    X = np.r_[src, anchors]
    Y = np.r_[disp, np.zeros((len(anchors), 2))]
    ys, xs = np.mgrid[0:h:STEP, 0:w:STEP]
    grid = np.c_[xs.ravel() + 0.5, ys.ravel() + 0.5]
    smoothing = 0.0
    for attempt in range(10):
        rbf = RBFInterpolator(X, Y, kernel="thin_plate_spline", smoothing=smoothing)
        D = rbf(grid).reshape(ys.shape + (2,))
        # the map x -> x + D(x) must not fold: its Jacobian's determinant everywhere above 0.2
        dDx_dy, dDx_dx = np.gradient(D[..., 0], STEP)
        dDy_dy, dDy_dx = np.gradient(D[..., 1], STEP)
        det = (1 + dDx_dx) * (1 + dDy_dy) - dDx_dy * dDy_dx
        if det.min() > 0.2:
            break
        smoothing = 0.1 if smoothing == 0 else smoothing * 3
        if say:
            say(f"skin.pin: the warp folded (smallest stretch {det.min():.2f}); smoothing {smoothing}")
    after = np.linalg.norm(rbf(src) - disp, axis=1)
    zf = (h / D.shape[0], w / D.shape[1])
    dx = zoom(D[..., 0], zf, order=1)[:h, :w]
    dy = zoom(D[..., 1], zf, order=1)[:h, :w]
    nums = {"points_used": int(ok.sum()), "points_left_out": int((~ok & (vid >= 0)).sum()),
            "points_against_their_neighbours": int(dropped),
            "residual_px_before": {"mean": round(float(before.mean()), 2), "p95": round(float(np.percentile(before, 95)), 2),
                                   "max": round(float(before.max()), 2)},
            "residual_px_after": {"mean": round(float(after.mean()), 3), "p95": round(float(np.percentile(after, 95)), 3),
                                  "max": round(float(after.max()), 3)},
            "smallest_stretch": round(float(det.min()), 3), "smoothing": smoothing,
            "largest_move_px": round(float(np.hypot(dx, dy).max()), 1),
            "mark_px": RESIDUAL_START_PX, "under_mark": bool(float(after.mean()) < RESIDUAL_START_PX)}
    return {"dx": dx.astype(np.float32), "dy": dy.astype(np.float32), "numbers": nums, "used": ok, "proj": proj}


def apply(rgb, fld) -> np.ndarray:
    """The pinned picture: each pixel x takes the portrait's colour at x + D(x)."""
    from scipy.ndimage import map_coordinates
    rgb = np.asarray(rgb)
    h, w = rgb.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cy, cx = yy + fld["dy"], xx + fld["dx"]
    chans = [map_coordinates(rgb[..., k].astype(np.float32), [cy, cx], order=1, mode="nearest") for k in range(rgb.shape[2])]
    return np.clip(np.round(np.stack(chans, -1)), 0, 255).astype(np.uint8)


def picture(rgb, pinned, p2, proj, used, path) -> None:
    """Before (the portrait's own points, red) and after (the head's points through the camera, green, where the pinned
    portrait's features now lie)."""
    from PIL import Image, ImageDraw
    fw = C.face_width(p2)
    c = p2[~np.isnan(p2[:, 0])].mean(0)
    box = (int(c[0] - 0.75 * fw), int(c[1] - 0.95 * fw), int(c[0] + 0.75 * fw), int(c[1] + 0.85 * fw))
    tiles = []
    for img, pts, col in ((rgb, p2, (255, 60, 60)), (pinned, proj, (60, 255, 90))):
        im = Image.fromarray(np.asarray(img)).crop(box)
        d = ImageDraw.Draw(im)
        for k in np.nonzero(used)[0]:
            x, y = pts[k][0] - box[0], pts[k][1] - box[1]
            d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=col)
        tiles.append(im)
    sheet = Image.new("RGB", (tiles[0].width * 2, tiles[0].height))
    sheet.paste(tiles[0], (0, 0))
    sheet.paste(tiles[1], (tiles[0].width, 0))
    sheet.thumbnail((1800, 1200))
    sheet.save(path)
