"""A figure's proportions (build 2b, P1): measured from the file the engine loads, the figure's hair left out, and
judged against a profile's ranges.

    measure(fig, profile="realistic")   -> {"values", "shares", "ranges", "checks", "fails", "says"}
    figure_from_glb(path, refs)         -> the fig dict, from a joined person (.glb: the head's meshes Head, Eye_L,
                                           Eye_R, Teeth, Tongue; everything else the body; its skin's Arm joints)

A fig dict holds, in metres, Y up, facing +Z:
    body_P      the body's vertices (its own hair left out where it is known)
    body_F      optional: its triangles (the shoulder tops are then the surface straight over each Arm joint)
    head_P      the head's vertices (Head; its eyes and mouth parts may be left out)
    eyes        [centre of the left eyeball, centre of the right]
    arms        [the LeftArm joint, the RightArm joint] (the shoulders: the surface over each is a shoulder top)
    collar_y    optional: where the head's neck meets the body (the yoke's top); else found as the head's lowest point
    own_crown_y optional: the top of the body's own head, its hair left out (what the figure's crown is held to)

What is measured: stature (floor to crown), crown, eye line, chin, shoulder tops, head height and width, the neck's width
half way between chin and collar and at the collar, its narrowest, and the eye line's tilt and turn against the
shoulders. The ranges are starting values, to be tuned at the gate; the profile `as_made` measures and says, never fails.
"""
from __future__ import annotations

import math

import numpy as np

PROFILES = {
    # share of stature, unless named otherwise
    # tuned against the known-good figure (MakeHuman's CC0 base body: chin 0.028 over its shoulder tops, head 0.140,
    # neck half way down 0.60 of its head's width) and the first subject placed by build 2b (0.048, 0.134, 0.80);
    # the plan's starting ranges were 0.045..0.065, 0.125..0.140 and 0.62..0.80
    "realistic": {"chin_over_shoulders": (0.025, 0.065), "head_height": (0.120, 0.145), "eye_line": (0.925, 0.945),
                  "neck_mid_per_head_width": (0.58, 0.82), "neck_collar_per_narrowest": (1.15, 9.0),
                  "crown_vs_own": (-0.015, 0.015), "eye_tilt_deg": (-1.5, 1.5), "eye_turn_deg": (-1.5, 1.5),
                  "chin_share_to_place": 0.055},
    "heroic": {"chin_over_shoulders": (0.050, 0.075), "head_height": (0.110, 0.130), "eye_line": (0.930, 0.950),
               "neck_mid_per_head_width": (0.68, 0.90), "neck_collar_per_narrowest": (1.15, 9.0),
               "crown_vs_own": (-0.015, 0.015), "eye_tilt_deg": (-1.5, 1.5), "eye_turn_deg": (-1.5, 1.5),
               "chin_share_to_place": 0.062},
}
PROFILES["as_made"] = dict(PROFILES["realistic"])
SHOULDER_REACH_M = 0.025       # a shoulder top is the highest body surface within this of the Arm joint, across
                               # (wider, it caught the clothes climbing toward the neck)


def profile(name: str | None) -> dict:
    return PROFILES.get(str(name or "realistic"), PROFILES["realistic"])


def chin_of(head_P: np.ndarray, eyes: np.ndarray) -> np.ndarray:
    """The chin's lowest point on the face's midline: below the mouth, on the front of the face (the throat lies well
    behind the lips' line, so it is never taken)."""
    e = np.asarray(eyes, float)
    ec = e.mean(0)
    io = float(np.linalg.norm(e[0] - e[1]))
    mid = head_P[np.abs(head_P[:, 0] - ec[0]) < 0.12 * io]
    lips = mid[(mid[:, 1] < ec[1] - 0.9 * io) & (mid[:, 1] > ec[1] - 1.5 * io)]
    if not len(lips):
        return ec - np.array([0, 1.9 * io, 0])
    z_front = float(lips[:, 2].max())
    front = mid[(mid[:, 2] > z_front - 0.55 * io) & (mid[:, 1] < ec[1] - 1.0 * io)]
    if not len(front):
        return ec - np.array([0, 1.9 * io, 0])
    return front[np.argmin(front[:, 1])]


def _width(P: np.ndarray, y: float, half: float = 0.004) -> float | None:
    s = P[np.abs(P[:, 1] - y) < half]
    if len(s) < 6:
        return None
    return float(np.percentile(s[:, 0], 98) - np.percentile(s[:, 0], 2))


USE_SURFACE_LINE = False   # the line straight over each joint: exact, but a generated body's Arm joint can sit off its
                           # shoulder (the first subject's meets the surface 8 cm under the joint), so not used yet


def surface_over(P: np.ndarray, F: np.ndarray, x: float, z: float, below: float) -> float | None:
    """The highest point under `below` where the vertical line at (x, z) meets the surface (its triangles)."""
    A, B, C = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]
    lo = np.minimum(np.minimum(A, B), C)
    hi = np.maximum(np.maximum(A, B), C)
    cand = (lo[:, 0] <= x) & (hi[:, 0] >= x) & (lo[:, 2] <= z) & (hi[:, 2] >= z) & (lo[:, 1] < below)
    if not cand.any():
        return None
    a, b, c = A[cand], B[cand], C[cand]
    d = (b[:, 2] - c[:, 2]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 2] - c[:, 2])
    ok = np.abs(d) > 1e-14
    d = np.where(ok, d, 1.0)
    w0 = ((b[:, 2] - c[:, 2]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (z - c[:, 2])) / d
    w1 = ((c[:, 2] - a[:, 2]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (z - c[:, 2])) / d
    w2 = 1 - w0 - w1
    inside = ok & (w0 >= -1e-9) & (w1 >= -1e-9) & (w2 >= -1e-9)
    if not inside.any():
        return None
    y = w0 * a[:, 1] + w1 * b[:, 1] + w2 * c[:, 1]
    y = y[inside & (y < below)]
    return float(y.max()) if len(y) else None


def shoulder_tops(body_P: np.ndarray, arms, body_F: np.ndarray | None = None) -> float | None:
    """The shoulders' height: the highest body surface within SHOULDER_REACH_M of each Arm joint, across, never 10 cm
    over the joint (stray hair, the body's own head or ears hanging that low are not it); the two averaged."""
    ys = []
    for a in arms:
        a = np.asarray(a, float)
        if body_F is not None and len(body_F) and USE_SURFACE_LINE:
            y = surface_over(body_P, body_F, float(a[0]), float(a[2]), float(a[1]) + 0.10)
            if y is not None:
                ys.append(y)
            continue
        near = body_P[np.hypot(body_P[:, 0] - a[0], body_P[:, 2] - a[2]) < SHOULDER_REACH_M]
        near = near[near[:, 1] < a[1] + 0.10]
        if len(near):
            ys.append(float(near[:, 1].max()))
    return float(np.mean(ys)) if ys else None


def measure(fig: dict, prof: str = "realistic") -> dict:
    R = profile(prof)
    bP, hP = np.asarray(fig["body_P"], float), np.asarray(fig["head_P"], float)
    eyes = np.asarray(fig["eyes"], float)
    floor = float(bP[:, 1].min())
    crown = float(hP[:, 1].max())
    stature = crown - floor
    eye_y = float(eyes[:, 1].mean())
    chin = chin_of(hP, eyes)
    chin_y = float(chin[1])
    sh = shoulder_tops(bP, fig["arms"], fig.get("body_F"))
    collar = fig.get("collar_y")
    if collar is None:
        collar = float(hP[:, 1].min())
    head_h = crown - chin_y
    io = float(np.linalg.norm(eyes[0] - eyes[1]))
    hw = _width(hP[(hP[:, 1] > eye_y - 0.6 * io) & (hP[:, 1] < eye_y + 0.3 * io)], eye_y - 0.15 * io, 0.3 * io)
    # the neck: the head's own vertices behind the chin's line, between chin and collar
    neck = hP[(hP[:, 2] < chin[2] - 0.3 * io) | (hP[:, 1] < chin_y - 0.01)]
    ys = np.linspace(collar + 0.004, chin_y - 0.012, 9) if chin_y - collar > 0.02 else np.array([])
    widths = [w for w in (_width(neck, y) for y in ys) if w is not None]
    narrowest = min(widths) if widths else None
    mid_w = _width(neck, (chin_y + collar) / 2)
    collar_w = _width(neck, collar + 0.004)
    # level: the eye line against the shoulders' line
    d = eyes[0] - eyes[1]
    tilt = math.degrees(math.atan2(d[1], abs(d[0]) + 1e-12)) * (1 if d[0] >= 0 else -1)
    arms = np.asarray(fig["arms"], float)
    a = arms[0] - arms[1]
    turn = math.degrees(math.atan2(d[2], d[0]) - math.atan2(a[2], a[0]))
    turn = (turn + 180) % 360 - 180
    vals = {"stature_m": stature, "floor_m": floor, "crown_m": crown, "eye_line_m": eye_y, "chin_m": chin_y,
            "shoulder_tops_m": sh, "collar_m": collar, "head_height_m": head_h, "head_width_m": hw,
            "neck_mid_width_m": mid_w, "neck_collar_width_m": collar_w, "neck_narrowest_m": narrowest,
            "eye_tilt_deg": tilt, "eye_turn_deg": turn, "own_crown_m": fig.get("own_crown_y")}
    shares = {
        "chin_over_shoulders": None if sh is None else (chin_y - sh) / stature,
        "head_height": head_h / stature,
        "eye_line": (eye_y - floor) / stature,
        "neck_mid_per_head_width": None if not (mid_w and hw) else mid_w / hw,
        "neck_collar_per_narrowest": None if not (collar_w and narrowest) else collar_w / narrowest,
        "crown_vs_own": None if fig.get("own_crown_y") is None else
        (crown - float(fig["own_crown_y"])) / (float(fig["own_crown_y"]) - floor),
        "eye_tilt_deg": tilt, "eye_turn_deg": turn}
    words = {"chin_over_shoulders": "chin above the shoulder tops", "head_height": "head height",
             "eye_line": "eye line", "neck_mid_per_head_width": "neck width (half way down) against the head's",
             "neck_collar_per_narrowest": "neck at the collar against its narrowest",
             "crown_vs_own": "crown against the body's own height", "eye_tilt_deg": "eye line tilted",
             "eye_turn_deg": "eye line turned against the shoulders"}
    checks, fails, says = {}, [], []
    for k, v in shares.items():
        lo, hi = R[k]
        if v is None:
            checks[k] = {"value": None, "range": [lo, hi], "ok": None}
            says.append(f"{words[k]}: not measured")
            continue
        ok = lo <= v <= hi
        checks[k] = {"value": round(float(v), 4), "range": [lo, hi], "ok": ok}
        if not ok:
            unit = " degrees" if k.endswith("_deg") else ("" if "per" in k else " of stature")
            msg = f"{words[k]} {v:.3f}{unit}, outside {lo}..{hi}"
            (says if prof == "as_made" else fails).append(msg)
    if sh is not None and stature > 0 and (sh - floor) / stature < 0.80:
        says.append(f"the body's shoulder tops are at {(sh - floor) / stature:.3f} of stature, under 0.80: the body's own "
                    "proportions (build 4b), not the head's")
    return {"profile": prof, "values": {k: (None if v is None else round(float(v), 4)) for k, v in vals.items()},
            "shares": {k: (None if v is None else round(float(v), 4)) for k, v in shares.items()},
            "checks": checks, "fails": fails, "says": says}


HEAD_MESHES = ("Head", "Eye_L", "Eye_R", "Teeth", "Tongue")


def figure_from_glb(path, refs: dict | None = None) -> dict:
    """A joined person read as the engine reads it: every mesh node's positions (a skinned mesh as bound), the head's
    meshes apart from the body's, the eyes' centres from Eye_L and Eye_R, the Arm joints from the skin."""
    from ..geom.meshio import Glb
    refs = refs or {}
    g = Glb.load(path)
    j = g.j
    W = g.world_matrices()
    skinned = {n["mesh"] for n in j["nodes"] if "mesh" in n and "skin" in n}
    parts = {}
    for i, n in enumerate(j["nodes"]):
        if "mesh" not in n:
            continue
        name = n.get("name") or j["meshes"][n["mesh"]].get("name", f"mesh{i}")
        m = np.eye(4) if n["mesh"] in skinned else W[i]
        for prim in j["meshes"][n["mesh"]]["primitives"]:
            if "POSITION" in prim.get("attributes", {}):
                p = g.accessor(prim["attributes"]["POSITION"]).astype(np.float64)
                f = (g.accessor(prim["indices"]).astype(np.int64).reshape(-1, 3) if "indices" in prim
                     else np.arange(len(p)).reshape(-1, 3))
                parts.setdefault(name, []).append((p @ m[:3, :3].T + m[:3, 3], f))
    faces = {}
    for k, lst in list(parts.items()):
        off, Ps, Fs = 0, [], []
        for p, f in lst:
            Ps.append(p)
            Fs.append(f + off)
            off += len(p)
        parts[k] = np.concatenate(Ps)
        faces[k] = np.concatenate(Fs)
    head = parts.get("Head")
    if head is None:
        raise ValueError("no Head mesh in the file")
    body_names = [k for k in parts if k not in HEAD_MESHES]
    body = np.concatenate([parts[k] for k in body_names])
    offs = np.cumsum([0] + [len(parts[k]) for k in body_names])
    body_F = np.concatenate([faces[k] + o for k, o in zip(body_names, offs[:-1])])
    eyes = [parts[k].mean(0) for k in ("Eye_L", "Eye_R") if k in parts]
    if len(eyes) < 2:
        raise ValueError("no Eye_L and Eye_R meshes in the file")
    arms = []
    sk = (j.get("skins") or [{}])[0]
    for want in ("leftarm", "rightarm"):
        for k in sk.get("joints", []):
            nm = j["nodes"][k].get("name", "").lower()
            if nm.endswith(want) or nm.endswith(":" + want):
                arms.append(W[k][:3, 3].copy())
                break
    if len(arms) < 2:
        raise ValueError("no LeftArm and RightArm joints in the file's skin")
    fig = {"body_P": body, "body_F": body_F, "head_P": head, "eyes": eyes, "arms": arms}
    for k in ("collar_y", "own_crown_y"):
        if refs.get(k) is not None:
            fig[k] = float(refs[k])
    return fig
