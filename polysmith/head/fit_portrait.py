"""head.fit's portrait-first route (build R, R1.1): the face's shape from the portrait, the generated model's only for depth.

What the first full run showed: the head read long and gaunt beside the portrait. It was traced before this was written:
the generated model (the likeness target) is itself long and narrow. Its own landmarks drawn from the front with no
perspective give a face 0.74 as wide as it is high where the portrait's is 0.85, and the jaw 0.50 of the cheeks where the
portrait's is 0.75; a camera of any focal length makes that worse, not better (the nearer the camera, the narrower). The
old fit followed the target faithfully, so the face came out as the target drew it. A focal length alone does not bring
it in; the portrait has to lead.

So, before head.fit's own steps:

    1  canonical   the target laid onto the template's own frame (a similarity on the stable landmarks): front +Z, up +Y
    2  camera      the template seen through a pinhole camera (three turns, a place, a scale and its distance, which is
                   the focal length's part) fitted to the portrait's 2D points, together with the template's own identity
                   shapes when it has them (a morphable-model fit to one picture, as in Blanz and Vetter 1999); left and
                   right held near each other (each landmark and its mirror twin), unless the portrait's points say
                   otherwise; the distance's effect is reported by solving again with it held at set values
    3  wanted      each landmark where the portrait puts it, at the depth the generated model gives it (the portrait's
                   2D point cast back through the solved camera to that depth)
    4  warp        the target's surface moved across the view (never in depth) by a thin-plate spline from its own
                   landmarks to the wanted ones, faded out behind the ears, so the wrap that follows finds the portrait's
                   proportions with the generated model's relief and profile
    5  back        everything returned to the target's frame; head.fit then wraps as before, held closer (its last,
                   freest steps left out)

Ledger key: polysmith_head_fit_portrait (written here from the published ideas named above; no code taken).
"""
from __future__ import annotations

import numpy as np

from . import landmarks as lmk

PRIOR = 0.03            # an identity shape of one of its own sizes weighs as a landmark off by 3% of the eye distance
LEVEL = 3.0             # build P, P1: a head nodding by one radian in a picture weighs as three landmarks off by an eye distance.
                        # One picture cannot tell a short lower face from a head that nods: left free, the first subject's
                        # portrait was solved nodding 9.9 degrees and its head came out 7% long from the nose's base to the
                        # chin, seen square on (where the stills are judged). A portrait is taken level, and the views made
                        # from it are asked for at eye level
FAR = 0.25              # ... and the camera's distance is held loosely to a portrait's (ten eye distances): each factor of
                        # e away weighs as a quarter of a landmark off by an eye distance. With the nod held, the distance
                        # (as weakly told by one picture) ran to "no perspective"
SYMMETRY = 0.5          # a landmark and its mirror twin apart from mirror-true by one eye distance weighs as 0.5 of one
OVAL_WEIGHT = 0.5       # the outline's points: where the portrait's silhouette falls, less sure than the face's inside
D_START_IO = 10.0       # the camera's distance to start from, in eye distances (about 0.6 m)
D_SWEEP_IO = [3.0, 5.0, 8.0, 12.0, 20.0, 40.0, 1e5]      # the focal-length test: the camera held at these distances
FADE_IO = 0.6           # behind the ears' plane the warp fades out over this many eye distances
MAX_MOVE_IO = 0.5       # no point of the target is moved further than half an eye distance across the view
SCHEDULE_HELD = [(120.0, 3, 2.5), (50.0, 3, 1.6), (20.0, 3, 1.0)]   # head.fit's wrap after this: the freest steps left out


def _rot(r):
    """Rotation matrix from a rotation vector."""
    th = float(np.linalg.norm(r))
    if th < 1e-12:
        return np.eye(3)
    k = np.asarray(r) / th
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(th) * K + (1 - np.cos(th)) * K @ K


def mirror_pairs(Xn: np.ndarray, ids: np.ndarray, io: float) -> np.ndarray:
    """Pairs (a, b) of landmark rows whose neutral template points mirror each other across x = 0."""
    M = Xn * [-1, 1, 1]
    pairs = set()
    for a in range(len(Xn)):
        d = np.linalg.norm(Xn - M[a], axis=1)
        b = int(np.argmin(d))
        if d[b] < 0.06 * io and a != b:
            pairs.add((min(a, b), max(a, b)))
    return np.array(sorted(pairs), np.int64).reshape(-1, 2)


def project(X, r, cu, cv, s, D, c0):
    Xr = (X - c0) @ _rot(r).T
    f = 1.0 / np.maximum(1.0 - Xr[:, 2] / D, 1e-3)
    return np.c_[cu + s * Xr[:, 0] * f, cv - s * Xr[:, 1] * f], Xr


def solve_camera(X0, Ib, q, w, pairs, io_t, io_q, D_fixed=None, c_fixed=None, x0=None, mid=0.0):
    """The camera (and the identity shapes, unless held) fitted to the portrait's points. Returns (params, info)."""
    from scipy.optimize import least_squares
    k = 0 if Ib is None else Ib.shape[0]
    c0 = X0.mean(0)
    free_c = k > 0 and c_fixed is None
    if x0 is None:
        s0 = io_q / io_t
        x0 = np.r_[0.0, 0.0, 0.0, q[:, 0].mean(), q[:, 1].mean(), np.log(s0), np.log(D_START_IO)]
        if free_c:
            x0 = np.r_[x0, np.zeros(k)]
    else:
        x0 = np.asarray(x0, float)[: 7 + (k if free_c else 0)]
    if D_fixed is not None:
        x0[6] = np.log(D_fixed)

    def shape(p):
        if k == 0:
            return X0
        c = p[7:7 + k] if free_c else (np.zeros(k) if c_fixed is None else c_fixed)
        return X0 + np.tensordot(c, Ib, 1)

    def res(p):
        if D_fixed is not None:
            p = p.copy()
            p[6] = np.log(D_fixed)
        X = shape(p)
        uv, _ = project(X, p[:3], p[3], p[4], np.exp(p[5]), np.exp(p[6]) * io_t, c0)
        r = ((uv - q) / io_q * w[:, None]).ravel()
        parts = [r]
        if free_c:
            parts.append(PRIOR * p[7:7 + k])
            parts.append(np.array([LEVEL * p[0], FAR * (p[6] - np.log(D_START_IO))]))
        if len(pairs) and k:
            a, b = X[pairs[:, 0]], X[pairs[:, 1]]
            parts.append(SYMMETRY * np.c_[a[:, 0] + b[:, 0] - 2 * mid, a[:, 1] - b[:, 1], a[:, 2] - b[:, 2]].ravel() / io_t)
        return np.concatenate(parts)

    lo = np.r_[-0.8, -0.8, -0.8, -np.inf, -np.inf, -np.inf, np.log(2.0)]
    hi = np.r_[0.8, 0.8, 0.8, np.inf, np.inf, np.inf, np.log(2e5)]
    if free_c:
        lo, hi = np.r_[lo, -3.0 * np.ones(k)], np.r_[hi, 3.0 * np.ones(k)]
    x0 = np.clip(x0, lo + 1e-9, hi - 1e-9)
    sol = least_squares(res, x0, bounds=(lo, hi), x_scale="jac", max_nfev=200 if free_c else 80)
    p = sol.x
    if D_fixed is not None:
        p[6] = np.log(D_fixed)
    X = shape(p)
    uv, _ = project(X, p[:3], p[3], p[4], np.exp(p[5]), np.exp(p[6]) * io_t, c0)
    err = np.linalg.norm(uv - q, axis=1) / io_q
    return p, {"X": X, "c0": c0, "error_mean": float((err * w).sum() / w.sum()), "error_inside": float(err[w >= 1].mean()),
               "identity": None if k == 0 else (p[7:7 + k] if free_c else c_fixed)}


def solve_views(X0, Ib, views: list, pairs, io_t, mid: float, p_front, c_front):
    """Build R, R1.2: the identity shapes fitted to several pictures of the same face at once (the portrait and the views
    made from it), each picture with its own camera, the front's camera and identity as the start. views: [{"q": (m, 2)
    points of the landmark rows, "w": (m,) weights, "yaw_deg": its turn}], the first being the portrait. Returns
    (identity, [camera params per view], [error per view])."""
    from scipy.optimize import least_squares
    k = Ib.shape[0]
    c0 = X0.mean(0)
    n_v = len(views)
    x0 = [np.asarray(c_front, float)]
    for i, v in enumerate(views):
        if i == 0:
            x0.append(np.asarray(p_front[:7], float))
        else:
            io_q = float(np.nanmedian(np.linalg.norm(np.diff(v["q"][~np.isnan(v["q"][:, 0])], axis=0), axis=1))) or 1.0
            pv = np.asarray(p_front[:7], float).copy()
            qv = v["q"][~np.isnan(v["q"][:, 0])]
            pv[3], pv[4] = qv[:, 0].mean(), qv[:, 1].mean()
            pv[5] = np.log(np.exp(p_front[5]) * (np.ptp(qv[:, 1]) / max(np.ptp(views[0]["q"][:, 1]), 1e-6)))
            # which way the head turns is read from the picture, not trusted from the words that asked for it: the
            # camera alone is solved from either side and the nearer kept
            Xs = X0 + np.tensordot(np.asarray(c_front, float), Ib, 1)
            best = None
            for sgn in (1.0, -1.0):
                pt = pv.copy()
                pt[1] = sgn * np.radians(abs(float(v.get("yaw_deg", 0.0))))
                okv = ~np.isnan(v["q"][:, 0])
                pc, inf_ = solve_camera(Xs[okv], None, v["q"][okv], v["w"][okv], np.zeros((0, 2), np.int64), io_t,
                                        max(float(np.ptp(qv[:, 1])) / 1.8, 1.0), x0=pt)
                if best is None or inf_["error_mean"] < best[1]:
                    best = (pc, inf_["error_mean"])
            x0.append(np.asarray(best[0][:7], float))
    x0 = np.concatenate(x0)
    ios = []
    for v in views:
        qv = v["q"]
        a, b = qv[0], qv[1]
        ios.append(max(float(np.nanmax(qv[:, 1]) - np.nanmin(qv[:, 1])), 1.0))

    def res(x):
        c = x[:k]
        X = X0 + np.tensordot(c, Ib, 1)
        parts = []
        for i, v in enumerate(views):
            p = x[k + 7 * i: k + 7 * (i + 1)]
            uv, _ = project(X, p[:3], p[3], p[4], np.exp(p[5]), np.exp(p[6]) * io_t, c0)
            ok = ~np.isnan(v["q"][:, 0])
            r = np.zeros((len(uv), 2))
            r[ok] = (uv[ok] - v["q"][ok]) / ios[i] * 1.8          # about an eye distance's share, as the front's
            parts.append((r * (v["w"] * ok)[:, None]).ravel())
        parts.append(PRIOR * c)
        parts.append(LEVEL * x[k::7][:n_v])                      # each picture's camera level with the head
        if len(pairs):
            a_, b_ = X[pairs[:, 0]], X[pairs[:, 1]]
            parts.append(SYMMETRY * np.c_[a_[:, 0] + b_[:, 0] - 2 * mid, a_[:, 1] - b_[:, 1], a_[:, 2] - b_[:, 2]].ravel() / io_t)
        return np.concatenate(parts)
    lo = np.r_[-3.0 * np.ones(k), np.tile([-1.8, -1.8, -1.8, -np.inf, -np.inf, -np.inf, np.log(2.0)], n_v)]
    hi = np.r_[3.0 * np.ones(k), np.tile([1.8, 1.8, 1.8, np.inf, np.inf, np.inf, np.log(2e5)], n_v)]
    x0 = np.clip(x0, lo + 1e-9, hi - 1e-9)
    sol = least_squares(res, x0, bounds=(lo, hi), x_scale="jac", max_nfev=150)
    x = sol.x
    c = x[:k]
    X = X0 + np.tensordot(c, Ib, 1)
    errs = []
    for i, v in enumerate(views):
        p = x[k + 7 * i: k + 7 * (i + 1)]
        uv, _ = project(X, p[:3], p[3], p[4], np.exp(p[5]), np.exp(p[6]) * io_t, c0)
        ok = ~np.isnan(v["q"][:, 0])
        errs.append(round(float(np.linalg.norm(uv[ok] - v["q"][ok], axis=1).mean() / ios[i] * 1.8), 4))
    return c, [x[k + 7 * i: k + 7 * (i + 1)] for i in range(n_v)], errs


def backproject(uv, z, p, io_t, c0):
    """Pixels to the canonical frame, at a depth z (in the camera's turned frame)."""
    s, D = np.exp(p[5]), np.exp(p[6]) * io_t
    f = 1.0 - z / D
    x = (uv[:, 0] - p[3]) / s * f
    y = -(uv[:, 1] - p[4]) / s * f
    return np.c_[x, y, z] @ _rot(p[:3]) + c0


def prepare(t: dict, tpl: dict, tgt_pts: np.ndarray, tgt_w: np.ndarray, TP: np.ndarray, q2d: np.ndarray, say=None,
            views: list | None = None) -> dict:
    """The portrait-first inputs for head.fit: the template's neutral with the portrait's identity (when the template has
    identity shapes), the target's surface and landmarks moved across the view to the portrait's proportions."""
    from scipy.interpolate import RBFInterpolator
    from .fit import apply, similarity
    say = say or (lambda m: None)
    P0 = t["P"]
    vid = np.asarray(tpl["vertex"], np.int64)
    tw = np.asarray(tpl["weight"], float)
    q2d = np.asarray(q2d, float)
    pair = (vid >= 0) & (tw > 0) & (np.asarray(tgt_w) > 0) & ~np.isnan(tgt_pts[:, 0]) & ~np.isnan(q2d[:, 0])
    pair[lmk.IRISES] = False
    pair[lmk.LIPS_INNER] = False                          # the lips' inner line moves with the mouth
    idx = np.nonzero(pair)[0]
    stable = np.zeros(len(pair), bool)
    stable[lmk.STABLE] = True
    use = pair & stable
    # 1 the target in the template's own frame
    s1, R1, t1 = similarity(tgt_pts[use], P0[vid[use]])
    Tc = apply(s1, R1, t1, tgt_pts)
    TPc = apply(s1, R1, t1, TP)
    io_t = float(np.linalg.norm(P0[vid[263]] - P0[vid[33]])) if vid[263] >= 0 and vid[33] >= 0 else lmk.interocular(Tc)
    io_q = float(np.linalg.norm(q2d[263] - q2d[33]))
    # 2 the camera and the identity, from the portrait
    I = t.get("identity")
    Ib = None if I is None else I[:, vid[idx]]
    X0 = P0[vid[idx]]
    w = np.ones(len(idx))
    w[np.isin(idx, lmk.FACE_OVAL)] = OVAL_WEIGHT
    mid = float(np.median(X0[:, 0]))                   # the template's own middle line
    pairs = mirror_pairs(X0 - [mid, 0, 0], idx, io_t)
    p, info = solve_camera(X0, Ib, q2d[idx], w, pairs, io_t, io_q, mid=mid)
    D_io = float(np.exp(p[6]))
    say(f"head.fit (portrait first): camera at {D_io:.1f} eye distances (about {D_io * 63:.0f} mm), "
        f"landmark error {info['error_mean']:.4f} of the eye distance"
        + ("" if Ib is None else f", {Ib.shape[0]} identity shapes"))
    # R1.2: more pictures of the same face (head.views) fitted together with the portrait: the identity is then held by
    # the sides and the profile too, and the depth the portrait cannot see comes from the pictures, not the model
    views_used = []
    from_pictures = False
    if views and Ib is not None:
        vlist = [{"q": q2d[idx], "w": w, "yaw_deg": 0.0}]
        for v in views:
            qv = np.asarray(v["points"], float)[idx]
            if (~np.isnan(qv[:, 0])).sum() >= 60:
                vlist.append({"q": qv, "w": w, "yaw_deg": float(v.get("yaw_deg", 0.0))})
                views_used.append(v["name"])
        if len(vlist) > 1:
            c_new, cams, errs = solve_views(X0, Ib, vlist, pairs, io_t, mid, p, info["identity"])
            info["identity"] = c_new
            p = np.r_[cams[0], c_new]
            info["X"] = X0 + np.tensordot(c_new, Ib, 1)
            from_pictures = True
            say(f"head.fit (portrait first): {len(vlist) - 1} more view(s) fitted with the portrait ({', '.join(views_used)}); "
                f"errors {errs}")
            views_used = [{"name": n, "error": e} for n, e in zip(["portrait"] + views_used, errs)]
    # the focal-length test: the same fit with the camera held at set distances (the identity as solved)
    sweep = []
    for Dio in D_SWEEP_IO:
        _, inf2 = solve_camera(X0, Ib, q2d[idx], w, pairs, io_t, io_q, D_fixed=Dio, c_fixed=info["identity"], x0=p, mid=mid)
        sweep.append({"distance_eye_distances": Dio if Dio < 1e4 else "no perspective",
                      "error_mean": round(inf2["error_mean"], 4)})
    # 3 each landmark where the portrait puts it, at the depth the generated model gives it
    c0 = info["c0"]
    Rr = _rot(p[:3])
    Tr = (Tc - c0) @ Rr.T
    Xn_full = P0 if info["identity"] is None else P0 + np.tensordot(info["identity"], I, 1)
    # every landmark the portrait shows is wanted where it puts it, the lips' inner line too (left out of the camera's
    # fit only because it moves with the mouth; left at the generated model's place, it held the mouth 12% too low)
    valid = (np.asarray(tgt_w) > 0) & ~np.isnan(tgt_pts[:, 0]) & ~np.isnan(q2d[:, 0])
    valid[lmk.IRISES] = False
    idx = np.nonzero(valid)[0]
    wanted_c = Tc.copy()
    depth = Tr[idx, 2]
    if from_pictures and vid is not None:
        # the depth the pictures give: the identity-fitted template's own, in the camera's turned frame, laid on the
        # target's depth by their means (so only the shape of the profile changes, not where the face stands)
        Xid = (Xn_full[np.clip(vid[idx], 0, None)] - c0) @ Rr.T
        depth = Xid[:, 2] - Xid[:, 2].mean() + Tr[idx, 2].mean()
    wanted_c[idx] = backproject(q2d[idx], depth, p, io_t, c0)
    Wr = (wanted_c - c0) @ Rr.T
    # 4 the target moved across the view, never in depth, faded out behind the ears
    src, dst = Tr[idx, :2], Wr[idx, :2]
    move = dst - src
    rbf = RBFInterpolator(src, move, kernel="thin_plate_spline", smoothing=1e-4 * len(src))
    TPr = (TPc - c0) @ Rr.T
    d = rbf(TPr[:, :2])
    z_ear = float(Tr[[234, 454], 2].mean())
    fade = np.clip((TPr[:, 2] - (z_ear - FADE_IO * io_t)) / (FADE_IO * io_t), 0.0, 1.0)
    fade = fade * fade * (3 - 2 * fade)
    mag = np.linalg.norm(d, axis=1)
    cap = np.minimum(1.0, MAX_MOVE_IO * io_t / np.maximum(mag, 1e-12))
    TPr2 = TPr.copy()
    TPr2[:, :2] += d * (fade * cap)[:, None]
    # 5 back to the target's frame
    inv = lambda Xr_: ((Xr_ @ Rr) + c0 - t1) @ R1 / s1
    TP_new = inv(TPr2)
    tgt_new = tgt_pts.copy()
    tgt_new[idx] = inv(Wr[idx])

    def props(P2):
        d_ = lambda a, b: float(np.linalg.norm(P2[a] - P2[b]))
        return {"width_to_height": round(d_(234, 454) / d_(10, 152), 3), "jaw_to_cheek": round(d_(172, 397) / d_(234, 454), 3)}
    mm = 63.0 / io_t
    moved = mag * fade * cap * mm
    report = {"camera_distance_eye_distances": round(D_io, 2), "camera_distance_mm_about": round(D_io * 63.0),
              "turn_deg": [round(float(np.degrees(x)), 2) for x in p[:3]],
              "landmark_error_mean": round(info["error_mean"], 4), "landmark_error_inside": round(info["error_inside"], 4),
              "identity_shapes": 0 if Ib is None else int(Ib.shape[0]),
              "identity_largest": None if info["identity"] is None else round(float(np.abs(info["identity"]).max()), 3),
              "mirror_pairs": int(len(pairs)), "focal_test": sweep, "views": views_used,
              "depth_from": "the pictures (the identity fitted to every view)" if from_pictures else "the generated model",
              "portrait_proportions": props(q2d), "target_proportions_before": props(Tr[:, :2] * [1, -1]),
              "target_proportions_after": props(Wr[:, :2] * [1, -1]),
              "target_moved_mm": {"median": round(float(np.median(moved[moved > 0.01])) if (moved > 0.01).any() else 0.0, 2),
                                  "p95": round(float(np.percentile(moved, 95)), 2), "max": round(float(moved.max()), 2)}}
    say(f"head.fit (portrait first): the target's face width to height {report['target_proportions_before']['width_to_height']}"
        f" -> {report['target_proportions_after']['width_to_height']} (portrait {report['portrait_proportions']['width_to_height']});"
        f" moved up to {report['target_moved_mm']['max']} mm across the view")
    return {"P0": None if info["identity"] is None else Xn_full, "TP": TP_new, "tgt_pts": tgt_new, "report": report,
            "identity": None if info["identity"] is None else np.asarray(info["identity"]).tolist()}
