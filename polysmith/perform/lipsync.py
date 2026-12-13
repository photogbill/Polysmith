"""Block D1 and D2: a sung or spoken line to the face's shape weights, frame by frame (numpy only).

In: word timings (`[{"word", "start", "end"}]`, seconds; the form is written in docs/PERFORM.md; any aligner gives it)
and, when there is one, the sound (for loudness). Out: `{shape name: weights per frame}` at `fps`, every value 0..1.

Phonemes to the 15 visemes the head carries (`viseme_sil`, `PP`, `FF`, `TH`, `DD`, `kk`, `CH`, `SS`, `nn`, `RR`, `aa`,
`E`, `ih`, `oh`, `ou`). A diphthong is its two vowels, 60:40.

Singing's own rules: each word's vowels share the note (the word's time less its consonants'), consonants are short
(`CONSONANT_S`) and sit at the note's edges (the onset's at the word's start, the coda's at its end); the vowel's
weight follows the sound's loudness (0.55 at silence to 1 at the line's loud); neighbours blend (each shape rises and
falls over `RAMP_S`, so two never jump and the mouth goes from one into the next); a breath opens the mouth a little
and lifts the brows and lids before a phrase (a gap over `PHRASE_GAP_S`); a long vowel carries a small slow movement of
the jaw so the face is never still. Speaking: the same, with vowels at their own short length (`SPEAK_VOWEL_S`), the
rest of the word's time held on its last shape.
"""
from __future__ import annotations

import math

import numpy as np

from . import phonemes as ph

VISEMES = ["viseme_sil", "viseme_PP", "viseme_FF", "viseme_TH", "viseme_DD", "viseme_kk", "viseme_CH", "viseme_SS",
           "viseme_nn", "viseme_RR", "viseme_aa", "viseme_E", "viseme_ih", "viseme_oh", "viseme_ou"]
TO_VISEME = {
    "P": "PP", "B": "PP", "M": "PP", "F": "FF", "V": "FF", "TH": "TH", "DH": "TH", "T": "DD", "D": "DD",
    "K": "kk", "G": "kk", "NG": "kk", "CH": "CH", "JH": "CH", "SH": "CH", "ZH": "CH", "S": "SS", "Z": "SS",
    "N": "nn", "L": "nn", "R": "RR", "ER": "RR", "Y": "ih", "W": "ou", "HH": None,
    "AA": "aa", "AE": "aa", "AH": "aa", "AO": "oh", "EH": "E", "EY": "E", "IH": "ih", "IY": "ih", "OW": "oh",
    "UH": "ou", "UW": "ou",
}
DIPHTHONG = {"AY": ("AA", "IY"), "AW": ("AA", "UW"), "OY": ("AO", "IY"), "EY": ("EH", "IY"), "OW": ("AO", "UW")}
OPEN = {"aa": 1.0, "E": 0.6, "ih": 0.45, "oh": 0.8, "ou": 0.4, "RR": 0.45}       # how far a vowel opens the jaw
SHUT = {"PP"}                                                                   # the lips meet
CONSONANT_S = {"sing": 0.075, "speak": 0.065}
RAMP_S = 0.055
PHRASE_GAP_S = 0.35
SPEAK_VOWEL_S = 0.14
LONG_NOTE_S = 0.5


def plan(words: list[dict], mode: str = "sing") -> tuple[list[dict], list[dict]]:
    """Each word's phonemes laid in time. Returns (segments [{"viseme", "start", "end", "kind", "word"}], words with
    their phonemes and where they came from)."""
    segs, info = [], []
    cs = CONSONANT_S[mode]
    for wi, w in enumerate(words):
        p, src = ph.word(str(w.get("word", "")))
        a, b = float(w["start"]), float(w["end"])
        flat = []
        for x in p:
            flat += list(DIPHTHONG[x]) if x in DIPHTHONG else [x]
        info.append({"word": w.get("word"), "start": a, "end": b, "phonemes": p, "from": src})
        if not flat or b <= a:
            continue
        vi = [k for k, x in enumerate(flat) if x in ph.VOWELS or x in ("AA", "IY", "UW", "AO", "EH")]
        if not vi:                                             # no vowel (a stray consonant cluster): share the time
            step = (b - a) / len(flat)
            for k, x in enumerate(flat):
                v = TO_VISEME.get(x)
                if v:
                    segs.append({"viseme": v, "start": a + k * step, "end": a + (k + 1) * step, "kind": "consonant",
                                 "word": wi, "phoneme": x})
            continue
        first_v, last_v = vi[0], vi[-1]
        onset, coda = flat[:first_v], flat[last_v + 1:]
        middle = flat[first_v:last_v + 1]
        span = b - a
        c_total = cs * (len(onset) + len(coda) + sum(1 for x in middle if x not in ph.VOWELS and x not in ("AA", "IY", "UW", "AO", "EH")))
        if c_total > 0.6 * span:                               # a very short word: the consonants shrink with it
            cs_w = 0.6 * span / max(len(onset) + len(coda) + 1, 1)
        else:
            cs_w = cs
        t = a
        for x in onset:
            v = TO_VISEME.get(x)
            if v:
                segs.append({"viseme": v, "start": t, "end": t + cs_w, "kind": "consonant", "word": wi, "phoneme": x})
            t += cs_w
        coda_start = b - cs_w * len(coda)
        mid_cons = [x for x in middle if x not in ph.VOWELS and x not in ("AA", "IY", "UW", "AO", "EH")]
        vow_time = max(coda_start - t - cs_w * len(mid_cons), 0.02)
        nvow = len(middle) - len(mid_cons)
        weights = []
        for x in middle:
            if x in mid_cons:
                weights.append(None)
            else:
                weights.append(1.0)
        # a diphthong's halves split 60:40
        prev = None
        for k, x in enumerate(middle):
            if weights[k] is None:
                dur = cs_w
                kind = "consonant"
            else:
                share = 1.0 / nvow
                if prev is not None and (prev, x) in [d for d in DIPHTHONG.values()]:
                    share = 0.8 / nvow
                elif k + 1 < len(middle) and (x, middle[k + 1]) in [d for d in DIPHTHONG.values()]:
                    share = 1.2 / nvow
                dur = vow_time * share
                if mode == "speak":
                    dur = min(dur, SPEAK_VOWEL_S)
                kind = "vowel"
            v = TO_VISEME.get(x)
            if v:
                segs.append({"viseme": v, "start": t, "end": t + dur, "kind": kind, "word": wi, "phoneme": x})
            t += dur
            prev = x
        if mode == "speak" and segs and t < coda_start:
            segs[-1]["end"] = segs[-1]["end"] + min(0.06, 0.4 * (coda_start - t))   # held a little, then the mouth relaxes
        t = max(t, coda_start) if mode == "sing" else coda_start
        for x in coda:
            v = TO_VISEME.get(x)
            if v:
                segs.append({"viseme": v, "start": t, "end": t + cs_w, "kind": "consonant", "word": wi, "phoneme": x})
            t += cs_w
    return segs, info


def _bump(T: np.ndarray, a: float, b: float, ramp: float) -> np.ndarray:
    """1 between a and b, eased up over `ramp` before a and down over `ramp` after b (smoothstep)."""
    up = np.clip((T - (a - ramp)) / max(ramp, 1e-6), 0, 1)
    dn = np.clip(((b + ramp) - T) / max(ramp, 1e-6), 0, 1)
    x = np.minimum(up, dn)
    return x * x * (3 - 2 * x)


def tracks(words: list[dict], mode: str = "sing", fps: int = 60, loudness: np.ndarray | None = None,
           duration: float | None = None, seed: int = 0) -> dict:
    """The line's shape tracks. `loudness`: 0..1 per frame at `fps` (from audio.envelope), else every vowel full."""
    segs, info = plan(words, mode)
    end = max([s["end"] for s in segs] + [float(w["end"]) for w in words] + [0.0]) + 0.5
    if duration:
        end = max(end, float(duration))
    n = int(math.ceil(end * fps)) + 1
    T = np.arange(n) / fps
    out = {k: np.zeros(n) for k in VISEMES}
    env = np.ones(n) if loudness is None else np.clip(np.interp(np.arange(n), np.arange(len(loudness)), loudness), 0, 1)
    ramp = RAMP_S if mode == "sing" else RAMP_S * 0.8
    jaw = np.zeros(n)
    for s in segs:
        v = "viseme_" + s["viseme"]
        bump = _bump(T, s["start"], s["end"], ramp)
        if s["kind"] == "vowel":
            mid = int(np.clip(round((s["start"] + s["end"]) / 2 * fps), 0, n - 1))
            lv = float(env[mid])
            w = 0.55 + 0.45 * lv
            out[v] = np.maximum(out[v], bump * w)
            jaw = np.maximum(jaw, bump * 0.22 * OPEN.get(s["viseme"], 0.4) * (0.4 + 0.6 * env))
            if mode == "sing" and s["end"] - s["start"] > LONG_NOTE_S:
                inside = _bump(T, s["start"] + 0.15, s["end"] - 0.1, 0.1)
                wob = 0.035 * np.sin(2 * math.pi * 4.8 * (T - s["start"]))
                jaw = np.clip(jaw + inside * wob * OPEN.get(s["viseme"], 0.4), 0, 1)
        else:
            out[v] = np.maximum(out[v], bump * (1.0 if s["viseme"] in SHUT else 0.85))
    # where a shut consonant peaks, nothing else opens the mouth
    shut = out["viseme_PP"]
    for k in VISEMES:
        if k not in ("viseme_PP", "viseme_sil"):
            out[k] = out[k] * (1 - 0.85 * shut)
    jaw = jaw * (1 - shut)
    # the visemes share one mouth: never more than one in all
    tot = sum(out[k] for k in VISEMES)
    over = tot > 1.0
    if over.any():
        for k in VISEMES:
            out[k][over] = out[k][over] / tot[over]
    out["jawOpen"] = jaw
    # breaths before phrases: the mouth parts a little, the brows and lids lift
    starts = sorted(float(w["start"]) for w in words)
    ends = sorted(float(w["end"]) for w in words)
    brow, wide = np.zeros(n), np.zeros(n)
    for i, s0 in enumerate(starts):
        gap = s0 - (ends[i - 1] if i > 0 else -10.0)
        if gap >= PHRASE_GAP_S:
            b0 = max(s0 - min(0.45, gap * 0.8), 0.0)
            bb = _bump(T, b0 + 0.08, s0 - 0.06, 0.08)
            out["viseme_aa"] = np.maximum(out["viseme_aa"], bb * 0.18 * (1 - shut))
            out["jawOpen"] = np.maximum(out["jawOpen"], bb * 0.08)
            brow = np.maximum(brow, bb * (0.22 if mode == "sing" else 0.12))
            wide = np.maximum(wide, bb * 0.12)
    out["browInnerUp"] = brow
    out["eyeWide_L"] = wide.copy()
    out["eyeWide_R"] = wide.copy()
    out["viseme_sil"] = np.clip(1.0 - sum(out[k] for k in VISEMES if k != "viseme_sil"), 0, 1)
    return {"fps": fps, "frames": n, "duration": n / fps, "mode": mode, "tracks": out, "segments": segs, "words": info}


# ------------------------------------------------------------------------------------------------ D7's measures
def measures(res: dict, words: list[dict]) -> dict:
    """Before the engine draws: every timed word has its mouth shape within 40 ms; no weight jumps by more than 0.5 in
    one frame; the mouth is shut on the shut consonants; and (when eyes are in the tracks) the eyes blink."""
    fps = res["fps"]
    tr = res["tracks"]
    fails, late = [], []
    vis = np.stack([tr[k] for k in VISEMES[1:]], 1)
    names = VISEMES[1:]
    for s in res["segments"]:
        # the first shape of each word: its shape must be the strongest of all within 40 ms of when it is due
        if s is not next((x for x in res["segments"] if x["word"] == s["word"]), None):
            continue
        due = s["start"]
        lo_, hi_ = int(max(0, (due - 0.04) * fps)), int(min(len(vis) - 1, (due + 0.04 + (s["end"] - s["start"])) * fps))
        k = names.index("viseme_" + s["viseme"])
        seg = vis[lo_:hi_ + 1]
        top = np.argmax(seg, 1) == k
        hit = np.nonzero(top & (seg[:, k] > 0.3))[0]
        if not len(hit):
            late.append(str(words[s["word"]].get("word")))
            continue
        dt = (lo_ + hit[0]) / fps - due
        if dt > 0.04:
            late.append(f"{words[s['word']].get('word')} ({dt * 1000:.0f} ms)")
    if late:
        fails.append(f"performance: {len(late)} words have no mouth shape within 40 ms: " + ", ".join(late[:8]))
    jumps = {k: float(np.abs(np.diff(v)).max()) if len(v) > 1 else 0.0 for k, v in tr.items()}
    big = {k: round(v, 3) for k, v in jumps.items() if v > 0.5}
    if big:
        fails.append("performance: a weight jumps by more than 0.5 in one frame: " + ", ".join(f"{k} {v}" for k, v in big.items()))
    open_ = sum(tr[k] for k in ("viseme_aa", "viseme_E", "viseme_ih", "viseme_oh", "viseme_ou")) + tr["jawOpen"]
    not_shut = []
    for s in res["segments"]:
        if s["viseme"] in SHUT:
            f = int(round((s["start"] + s["end"]) / 2 * fps))
            if tr["viseme_PP"][f] < 0.6 or open_[f] > 0.25:
                not_shut.append(round(f / fps, 3))
    if not_shut:
        fails.append(f"performance: the mouth is not shut on {len(not_shut)} shut consonants (at {not_shut[:6]} s)")
    blinks = 0
    if "eyeBlink_L" in tr:
        b = tr["eyeBlink_L"] > 0.8
        blinks = int(((~b[:-1]) & b[1:]).sum())
        if res["duration"] > 4.0 and blinks == 0:
            fails.append("performance: the eyes never blink")
    return {"fails": fails, "late_words": late, "largest_jump": round(max(jumps.values()) if jumps else 0.0, 3),
            "shut_consonants": sum(1 for s in res["segments"] if s["viseme"] in SHUT), "not_shut": not_shut,
            "blinks": blinks, "clean": not fails}
