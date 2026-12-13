"""Blocks D3, D4, D5: a performance from a camera (one camera, a film on the disk). D3 and D4 run on the owner's own
computer (MediaPipe's face and hand landmarkers, Apache-2.0, through its Tasks interface, and a film reader); D5's own
pass is numpy and runs anywhere; its per-frame body model is an optional ComfyUI ability.

D3 `face_from_film`: MediaPipe's face landmarker gives the 52 ARKit shape scores per frame; each is started from
neutral (the first second's median taken off and the rest rescaled), smoothed by a one-euro filter (Casiez et al.
2012: little lag when the face moves, little jitter when it holds), the blinks with a far higher cut-off so they stay
sharp; MediaPipe's `...Left`/`...Right` become the head's `..._L`/`..._R`.

D4 `fingers_from_film`: MediaPipe's hand landmarker, 21 points a hand; each finger's three joints' bends and its
spread from the middle finger, the thumb's reach across the palm; smoothed the same way; given to the hands' own pose
rule (polysmith/hands/poses.py) frame by frame, so a camera's fingers play on any body in the shared layout.

D5 `body_pass`: per-frame joint positions from any body model (in metres, the shared layout's joint names), then our
own pass: smoothed over a sliding window, the floor found from the frames where a foot is planted, each foot locked
while planted (the leg's two bones solved again so the foot stays put), and the motion turned into the shared bone
layout's rotations (each bone aimed along its observed direction, its twist kept from its rest).
"""
from __future__ import annotations

import math

import numpy as np

BLINKS = ("eyeBlink_L", "eyeBlink_R")


# ------------------------------------------------------------------------------------------------ one-euro filter
def one_euro(x: np.ndarray, fps: float, min_cutoff: float = 1.5, beta: float = 0.3, d_cutoff: float = 1.0) -> np.ndarray:
    """Casiez, Roussel and Vogel 2012, along axis 0."""
    x = np.asarray(x, float)
    if len(x) < 2:
        return x.copy()

    def alpha(cut):
        te = 1.0 / fps
        tau = 1.0 / (2 * math.pi * cut)
        return 1.0 / (1.0 + tau / te)
    y = np.empty_like(x)
    y[0] = x[0]
    dx_prev = np.zeros_like(x[0])
    for i in range(1, len(x)):
        dx = (x[i] - y[i - 1]) * fps
        a_d = alpha(d_cutoff)
        dx_hat = a_d * dx + (1 - a_d) * dx_prev
        cut = min_cutoff + beta * np.abs(dx_hat)
        a = 1.0 / (1.0 + (1.0 / (2 * math.pi * cut)) * fps)
        y[i] = a * x[i] + (1 - a) * y[i - 1]
        dx_prev = dx_hat
    return y


def arkit_name(mp_name: str) -> str | None:
    if mp_name.startswith("_"):
        return None
    if mp_name.endswith("Left"):
        return mp_name[:-4] + "_L"
    if mp_name.endswith("Right"):
        return mp_name[:-5] + "_R"
    return mp_name


def from_neutral(tracks: dict, fps: float, seconds: float = 1.0) -> dict:
    """Each shape started from neutral: the median of the first `seconds` taken as its zero, the rest rescaled to 0..1."""
    k = max(1, int(seconds * fps))
    out = {}
    for name, v in tracks.items():
        v = np.asarray(v, float)
        z = float(np.median(v[:k]))
        if name in BLINKS:
            z = min(z, 0.3)            # a blink in the first second must not become the eye's rest
        out[name] = np.clip((v - z) / max(1.0 - z, 1e-6), 0, 1)
    return out


def smooth_face(tracks: dict, fps: float) -> dict:
    return {k: np.clip(one_euro(v, fps, min_cutoff=(12.0 if k in BLINKS else 1.5), beta=(2.0 if k in BLINKS else 0.4)),
                       0, 1) for k, v in tracks.items()}


def face_from_film(path, model_file, say=None, mirror: bool = False) -> dict:
    """D3. Needs MediaPipe and OpenCV (in Polysmith's own environment on the owner's computer)."""
    import cv2
    import mediapipe as mp
    say = say or (lambda m: None)
    BaseOptions = mp.tasks.BaseOptions
    FL = mp.tasks.vision.FaceLandmarker
    opts = mp.tasks.vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path=str(model_file)),
                                                 running_mode=mp.tasks.vision.RunningMode.VIDEO, num_faces=1,
                                                 output_face_blendshapes=True)
    cap = cv2.VideoCapture(str(path))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    raw, found, i = {}, 0, 0
    with FL.create_from_options(opts) as lm:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            if mirror:
                rgb = rgb[:, ::-1].copy()
            r = lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), int(i * 1000 / fps))
            if r.face_blendshapes:
                found += 1
                for c in r.face_blendshapes[0]:
                    nm = arkit_name(c.category_name)
                    if nm:
                        raw.setdefault(nm, []).append(float(c.score))
            else:
                for nm in raw:
                    raw[nm].append(raw[nm][-1] if raw[nm] else 0.0)    # a lost frame holds the last
            i += 1
    cap.release()
    if not raw:
        raise ValueError(f"no face was found in {path}")
    n = max(len(v) for v in raw.values())
    raw = {k: np.r_[np.zeros(n - len(v)), v] for k, v in raw.items()}
    say(f"perform.face: {i} frames at {fps:.1f} fps, a face in {found}")
    tr = smooth_face(from_neutral(raw, fps), fps)
    return {"fps": fps, "frames": n, "duration": n / fps, "tracks": tr, "face_found_share": round(found / max(i, 1), 3)}


# ------------------------------------------------------------------------------------------------ fingers
MP_FINGERS = {"Index": (5, 6, 7, 8), "Middle": (9, 10, 11, 12), "Ring": (13, 14, 15, 16), "Pinky": (17, 18, 19, 20)}
MP_THUMB = (1, 2, 3, 4)


def _ang(a, b) -> float:
    c = float(np.dot(a, b) / max(np.linalg.norm(a) * np.linalg.norm(b), 1e-12))
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def hand_pose(pts: np.ndarray) -> dict:
    """21 points of one hand (x, y, z) to the hands' pose form: each finger's three bends (degrees from straight),
    its spread from the middle finger (degrees, toward the thumb positive), the thumb's (across, bend, bend, bend)."""
    pts = np.asarray(pts, float)
    w = pts[0]
    curl, spread = {}, {}
    mid_dir = pts[10] - pts[9]
    palm_n = np.cross(pts[5] - w, pts[17] - w)
    for f, (a, b, c, d) in MP_FINGERS.items():
        curl[f] = (round(_ang(pts[a] - w, pts[b] - pts[a]), 1), round(_ang(pts[b] - pts[a], pts[c] - pts[b]), 1),
                   round(_ang(pts[c] - pts[b], pts[d] - pts[c]), 1))
        dv = pts[b] - pts[a]
        s = _ang(dv - palm_n * (dv @ palm_n) / max(palm_n @ palm_n, 1e-12),
                 mid_dir - palm_n * (mid_dir @ palm_n) / max(palm_n @ palm_n, 1e-12))
        side = np.sign(np.dot(np.cross(mid_dir, dv), palm_n)) or 1.0
        spread[f] = round(float(s * side), 1) if f != "Middle" else 0.0
    a, b, c, d = MP_THUMB
    across = _ang(pts[b] - pts[a], pts[5] - w) - 30.0
    thumb = (round(across, 1), round(_ang(pts[a] - w, pts[b] - pts[a]), 1), round(_ang(pts[b] - pts[a], pts[c] - pts[b]), 1),
             round(_ang(pts[c] - pts[b], pts[d] - pts[c]), 1))
    return {"curl": curl, "spread": spread, "thumb": thumb}


def fingers_from_film(path, model_file, say=None) -> dict:
    """D4. Per frame and hand (MediaPipe's handedness), the pose form; smoothed; a lost hand holds its last pose."""
    import cv2
    import mediapipe as mp
    say = say or (lambda m: None)
    opts = mp.tasks.vision.HandLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_path=str(model_file)),
                                                 running_mode=mp.tasks.vision.RunningMode.VIDEO, num_hands=2)
    cap = cv2.VideoCapture(str(path))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    frames = {"L": [], "R": []}
    i = 0
    with mp.tasks.vision.HandLandmarker.create_from_options(opts) as lm:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            r = lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,
                                             data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)), int(i * 1000 / fps))
            seen = {}
            for k, hand in enumerate(r.hand_world_landmarks or []):
                side = r.handedness[k][0].category_name[0]          # "Left" or "Right" as MediaPipe names it
                seen[side] = hand_pose(np.array([[p.x, p.y, p.z] for p in hand]))
            for s in ("L", "R"):
                frames[s].append(seen.get(s) or (frames[s][-1] if frames[s] else None))
            i += 1
    cap.release()
    say(f"perform.fingers: {i} frames at {fps:.1f} fps")
    return {"fps": fps, "frames": i, "hands": {s: smooth_poses(v, fps) for s, v in frames.items()}}


def smooth_poses(seq: list, fps: float) -> list:
    """The pose form smoothed over time (one-euro on every angle)."""
    if not seq or all(p is None for p in seq):
        return []
    first = next(p for p in seq if p is not None)
    seq = [p or first for p in seq]
    keys = [("curl", f, j) for f in MP_FINGERS for j in range(3)] + [("spread", f, None) for f in MP_FINGERS] + \
           [("thumb", None, j) for j in range(4)]

    def get(p, k):
        a, f, j = k
        return p[a][f][j] if a == "curl" else (p[a][f] if a == "spread" else p[a][j])
    M = np.array([[get(p, k) for k in keys] for p in seq], float)
    S = one_euro(M, fps, min_cutoff=2.0, beta=0.05)
    out = []
    for row in S:
        p = {"curl": {f: [0, 0, 0] for f in MP_FINGERS}, "spread": {}, "thumb": [0, 0, 0, 0]}
        for v, (a, f, j) in zip(row, keys):
            if a == "curl":
                p["curl"][f][j] = float(v)
            elif a == "spread":
                p["spread"][f] = float(v)
            else:
                p["thumb"][j] = float(v)
        p["curl"] = {f: tuple(v) for f, v in p["curl"].items()}
        p["thumb"] = tuple(p["thumb"])
        out.append(p)
    return out


# ------------------------------------------------------------------------------------------------ the body's own pass
FEET = {"L": ("LeftUpLeg", "LeftLeg", "LeftFoot"), "R": ("RightUpLeg", "RightLeg", "RightFoot")}


def body_pass(joints: dict, fps: float, window: int = 7, plant_speed: float = 0.25, plant_height: float = 0.04) -> dict:
    """D5's own pass. `joints`: {joint name: (frames, 3) metres, y up}. Returns the cleaned joints and what was done:
    smoothing (a Savitzky-Golay window of `window` frames, order 2), the floor (the 5th percentile of the feet's lowest
    points over the frames each is planted), the feet locked while planted (a planted foot held where it landed, its
    leg's knee solved again with the thigh and shin lengths kept), and how far each planted foot slid before and after."""
    from scipy.signal import savgol_filter
    J = {k: np.asarray(v, float) for k, v in joints.items()}
    n = len(next(iter(J.values())))
    w = window if window % 2 else window + 1
    w = min(w, n - (1 - n % 2)) if n > 3 else 1
    S = {k: (savgol_filter(v, w, 2, axis=0) if w >= 5 else v.copy()) for k, v in J.items()}
    # planted: a foot slow along the ground and near its own lowest
    planted, slide_before = {}, {}
    lows = []
    for s, (hip, knee, foot) in FEET.items():
        if foot not in S:
            continue
        f = S[foot]
        v = np.r_[0, np.linalg.norm(np.diff(f[:, [0, 2]], axis=0), axis=1) * fps]
        low = f[:, 1] < np.percentile(f[:, 1], 20) + plant_height
        planted[s] = (v < plant_speed) & low
        lows.append(f[planted[s], 1] if planted[s].any() else f[:, 1])
    floor = float(np.percentile(np.concatenate(lows), 5)) if lows else 0.0
    for k in S:
        S[k][:, 1] -= floor
    after = {}
    for s, (hip, knee, foot) in FEET.items():
        if s not in planted:
            continue
        pl = planted[s]
        f = S[foot]
        slide_before[s] = _slide(f, pl, fps)
        # each run of planted frames: the foot held where the run starts, on the floor
        i = 0
        while i < n:
            if not pl[i]:
                i += 1
                continue
            j = i
            while j < n and pl[j]:
                j += 1
            hold = f[i].copy()
            hold[1] = max(hold[1], 0.0)
            for k in range(i, j):
                _two_bone(S, hip, knee, foot, k, hold)
            i = j
        after[s] = _slide(S[foot], pl, fps)
    jitter_before = float(np.mean([np.abs(np.diff(v, 2, axis=0)).mean() for v in J.values()]))
    jitter_after = float(np.mean([np.abs(np.diff(v, 2, axis=0)).mean() for v in S.values()]))
    return {"joints": S, "floor_m": round(floor, 4), "planted_frames": {s: int(v.sum()) for s, v in planted.items()},
            "slide_before_m_per_s": slide_before, "slide_after_m_per_s": after,
            "jitter_before": round(jitter_before, 6), "jitter_after": round(jitter_after, 6)}


def _slide(f: np.ndarray, pl: np.ndarray, fps: float) -> float:
    if pl.sum() < 2:
        return 0.0
    v = np.linalg.norm(np.diff(f[:, [0, 2]], axis=0), axis=1) * fps
    both = pl[1:] & pl[:-1]
    return round(float(v[both].mean()), 4) if both.any() else 0.0


def _two_bone(S: dict, hip: str, knee: str, foot: str, k: int, target: np.ndarray) -> None:
    """The foot put at `target` with the thigh and shin lengths kept; the knee stays in the plane it bent in."""
    a, b, c = S[hip][k], S[knee][k], S[foot][k]
    l1, l2 = np.linalg.norm(b - a), np.linalg.norm(c - b)
    d = target - a
    L = float(np.clip(np.linalg.norm(d), 1e-6, l1 + l2 - 1e-6))
    dirn = d / max(np.linalg.norm(d), 1e-9)
    pole = b - a - dirn * np.dot(b - a, dirn)
    if np.linalg.norm(pole) < 1e-9:
        pole = np.array([0, 0, 1.0])
    pole /= np.linalg.norm(pole)
    x = (l1 * l1 - l2 * l2 + L * L) / (2 * L)
    h = math.sqrt(max(l1 * l1 - x * x, 0.0))
    S[knee][k] = a + dirn * x + pole * h
    S[foot][k] = a + dirn * L


def made_walk(fps: int = 30, seconds: float = 4.0, noise_m: float = 0.01, seed: int = 3) -> tuple[dict, dict]:
    """A made walk for the tests: hips moving forward at 1 m/s, each foot planted half the cycle (still on the floor
    at y = 0) and swinging the other half, with noise of `noise_m` on every joint and the whole raised by 3 cm.
    Returns (noisy joints, clean joints)."""
    rng = np.random.default_rng(seed)
    n = int(fps * seconds)
    t = np.arange(n) / fps
    speed, cycle = 1.0, 1.0
    hips = np.stack([np.zeros(n), np.full(n, 0.95), speed * t], 1)
    clean = {"Hips": hips}
    for s, x0, ph in (("L", 0.09, 0.0), ("R", -0.09, 0.5)):
        u = ((t / cycle) + ph) % 1.0
        stance = u < 0.5
        # a planted foot stays where it landed; a swinging one moves 2 x speed forward and lifts
        land = np.floor((t / cycle) + ph) * cycle - ph * cycle
        z = np.where(stance, speed * (land + 0.25 * cycle), 0)
        sw = ~stance
        frac = (u - 0.5) / 0.5
        z = np.where(sw, speed * (land + 0.25 * cycle) + 2 * speed * cycle * 0.5 * frac, z)
        y = np.where(sw, 0.08 * np.sin(np.pi * frac), 0.0) + 0.0
        foot = np.stack([np.full(n, x0), y, z], 1)
        hip = hips + [x0, -0.05, 0]
        mid = (hip + foot) / 2 + [0, 0, 0.06]
        clean[FEET[s][0]], clean[FEET[s][1]], clean[FEET[s][2]] = hip, mid, foot
    noisy = {k: v + rng.normal(0, noise_m, v.shape) + [0, 0.03, 0] for k, v in clean.items()}
    return noisy, clean
