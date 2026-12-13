"""Block D6: the eyes alive, by rule, for any head.

- Blinks at a living rate (one every BLINK_MEAN_S on average, never closer than BLINK_GAP_S), and on the line's own
  beats: a phrase's end (a gap over the phrase gap) and, now and then, a hard consonant (a stop: P, B, T, D, K, G).
  A blink closes in 70 ms, holds 40 and opens in 110 (the upper lid falls faster than it rises).
- Small jumps of the gaze (saccades): every 0.6 to 2 s a jump of 0.4 to 2.5 degrees, taking 40 ms, drifting back
  toward the target between them.
- The lids follow the gaze: looking down lowers the upper lids (part of a blink), looking up lifts them (eyeWide).
- A look-at target: a direction (yaw, pitch in degrees from straight ahead); both eyes turn to it.

Out: shape tracks (eyeBlink_*, eyeLook*_*, eyeWide_*) and each eye's turn per frame (yaw, pitch, degrees) for the
eye nodes or bones. Seeded, so a line gives the same eyes every time.
"""
from __future__ import annotations

import math

import numpy as np

BLINK_MEAN_S = 4.0
BLINK_GAP_S = 1.2
CLOSE_S, HOLD_S, OPEN_S = 0.07, 0.04, 0.11
STOPS = {"P", "B", "T", "D", "K", "G"}


def _blink_curve(T: np.ndarray, t0: float) -> np.ndarray:
    a = np.clip((T - t0) / CLOSE_S, 0, 1)
    b = np.clip(1 - (T - (t0 + CLOSE_S + HOLD_S)) / OPEN_S, 0, 1)
    x = np.where(T < t0 + CLOSE_S, a, np.where(T < t0 + CLOSE_S + HOLD_S, 1.0, b))
    x = np.where((T < t0) | (T > t0 + CLOSE_S + HOLD_S + OPEN_S), 0.0, x)
    return x * x * (3 - 2 * x)


def alive(n: int, fps: int, segments: list[dict] | None = None, words: list[dict] | None = None, seed: int = 7,
          look_at: tuple[float, float] = (0.0, 0.0), phrase_gap_s: float = 0.35) -> dict:
    rng = np.random.default_rng(seed)
    T = np.arange(n) / fps
    dur = n / fps
    # the line's own beats first: phrase ends, then a few hard consonants
    beats = []
    if words:
        ws = sorted(words, key=lambda w: float(w["start"]))
        for i, w in enumerate(ws):
            nxt = float(ws[i + 1]["start"]) if i + 1 < len(ws) else dur
            if nxt - float(w["end"]) >= phrase_gap_s:
                beats.append(float(w["end"]) + 0.05)
    if segments:
        for s in segments:
            if s.get("phoneme") in STOPS and rng.random() < 0.12:
                beats.append(float(s["start"]))
    beats.sort()
    times = []
    for b in beats:
        if not times or b - times[-1] >= BLINK_GAP_S:
            times.append(b)
    # then the living rate fills the gaps
    t = float(rng.uniform(0.3, 1.5))
    while t < dur - 0.3:
        if all(abs(t - x) >= BLINK_GAP_S for x in times):
            times.append(t)
        t += max(BLINK_GAP_S, float(rng.gamma(3.0, BLINK_MEAN_S / 3.0)))
    times = sorted(x for x in times if x < dur - 0.25)
    blink = np.zeros(n)
    for b in times:
        blink = np.maximum(blink, _blink_curve(T, b))
    # saccades round the target
    yaw = np.full(n, float(look_at[0]))
    pitch = np.full(n, float(look_at[1]))
    t = float(rng.uniform(0.4, 1.0))
    cur = np.array(look_at, float)
    jumps = []
    while t < dur:
        size = float(rng.uniform(0.4, 2.5))
        ang = float(rng.uniform(0, 2 * math.pi))
        goal = np.array(look_at, float) + 0.6 * (cur - np.array(look_at)) + size * np.array([math.cos(ang), 0.6 * math.sin(ang)])
        i0 = int(t * fps)
        i1 = min(n, i0 + max(1, int(0.04 * fps)))
        if i0 >= n:
            break
        ramp = np.linspace(0, 1, i1 - i0 + 1)[1:]
        yaw[i0:i1] = cur[0] + (goal[0] - cur[0]) * ramp
        pitch[i0:i1] = cur[1] + (goal[1] - cur[1]) * ramp
        yaw[i1:] = goal[0]
        pitch[i1:] = goal[1]
        jumps.append({"t": round(t, 3), "deg": round(size, 2)})
        cur = goal
        t += float(rng.uniform(0.6, 2.0))
    out = {}
    out["eyeBlink_L"] = np.clip(blink + np.clip(-pitch / 25.0, 0, 0.3), 0, 1)       # looking down lowers the lids
    out["eyeBlink_R"] = out["eyeBlink_L"].copy()
    out["eyeWide_L"] = np.clip(pitch / 25.0, 0, 0.3) * (1 - blink)
    out["eyeWide_R"] = out["eyeWide_L"].copy()
    # ARKit's look shapes move the lids round the eye (the eyeball itself turns by its node)
    right = np.clip(-yaw / 30.0, 0, 1)
    left = np.clip(yaw / 30.0, 0, 1)
    up = np.clip(pitch / 25.0, 0, 1)
    down = np.clip(-pitch / 25.0, 0, 1)
    out["eyeLookOut_L"], out["eyeLookIn_L"] = left, right       # its left eye looks out when the gaze goes to its left
    out["eyeLookIn_R"], out["eyeLookOut_R"] = left, right
    out["eyeLookUp_L"] = out["eyeLookUp_R"] = up
    out["eyeLookDown_L"] = out["eyeLookDown_R"] = down
    return {"tracks": out, "yaw_deg": yaw, "pitch_deg": pitch, "blinks": [round(x, 3) for x in times],
            "saccades": jumps, "look_at": list(look_at)}


def merge(base: dict, eyes: dict) -> dict:
    """The eyes' shapes laid onto a performance's: the breath's eyeWide and the blink's fall add, held to 0..1."""
    for k, v in eyes["tracks"].items():
        if k in base:
            base[k] = np.clip(np.maximum(base[k], v) if k.startswith("eyeBlink") else base[k] + v, 0, 1)
        else:
            base[k] = v
    return base
