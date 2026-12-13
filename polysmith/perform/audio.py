"""A line's sound: read (WAV with the standard library; anything else through ffmpeg when this computer has it) and its
loudness per frame (RMS over 40 ms, in decibels mapped 0..1 between the line's quiet and its loud, smoothed)."""
from __future__ import annotations

import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np


def read(path) -> tuple[np.ndarray, int, str]:
    """(mono samples -1..1, sample rate, how it was read)."""
    p = Path(path)
    if p.suffix.lower() != ".wav":
        ff = shutil.which("ffmpeg")
        if not ff:
            raise ValueError(f"{p.name}: only WAV is read without ffmpeg (none on this computer's PATH)")
        from .. import paths
        tmp = paths.ensure(paths.local() / "tmp" / "perform") / (p.stem + "_mono.wav")
        subprocess.run([ff, "-y", "-loglevel", "error", "-i", str(p), "-ac", "1", "-ar", "22050", str(tmp)], check=True,
                       timeout=600)
        p, how = tmp, "ffmpeg"
    else:
        how = "wave"
    with wave.open(str(p), "rb") as w:
        n, ch, sw, sr = w.getnframes(), w.getnchannels(), w.getsampwidth(), w.getframerate()
        raw = w.readframes(n)
    if sw == 2:
        x = np.frombuffer(raw, "<i2").astype(np.float32) / 32768.0
    elif sw == 4:
        x = np.frombuffer(raw, "<i4").astype(np.float32) / 2147483648.0
    elif sw == 1:
        x = (np.frombuffer(raw, np.uint8).astype(np.float32) - 128) / 128.0
    elif sw == 3:
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3)
        v = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16))
        v = np.where(v >= 1 << 23, v - (1 << 24), v)
        x = v.astype(np.float32) / float(1 << 23)
    else:
        raise ValueError(f"{p.name}: {8 * sw}-bit samples are not read")
    if ch > 1:
        x = x.reshape(-1, ch).mean(1)
    return x, sr, how


def envelope(x: np.ndarray, sr: int, fps: int) -> np.ndarray:
    """0..1 per frame: RMS over 40 ms, in dB, between the line's 10th and 98th percentiles, eased over 3 frames."""
    hop = sr / fps
    win = int(0.04 * sr)
    n = int(len(x) / hop) + 1
    out = np.zeros(n)
    for i in range(n):
        c = int(i * hop)
        seg = x[max(0, c - win // 2): c + win // 2]
        out[i] = float(np.sqrt(np.mean(seg * seg))) if len(seg) else 0.0
    db = 20 * np.log10(np.maximum(out, 1e-5))
    lo, hi = np.percentile(db, 10), np.percentile(db, 98)
    e = np.clip((db - lo) / max(hi - lo, 1e-6), 0, 1)
    k = np.array([0.25, 0.5, 0.25])
    return np.convolve(np.r_[e[:1], e, e[-1:]], k, mode="valid")


def made_line(words: list[dict], sr: int = 22050, pitch_hz: float = 220.0) -> np.ndarray:
    """A made sound for a made line (tests, and the Performance set with no line named): a sung vowel's tone with a
    soft attack for each word, silence between."""
    end = max(float(w["end"]) for w in words) + 0.5
    t = np.arange(int(end * sr)) / sr
    y = np.zeros_like(t)
    for i, w in enumerate(words):
        a, b = float(w["start"]), float(w["end"])
        m = (t >= a) & (t < b)
        tt = t[m] - a
        env = np.minimum(1, tt / 0.04) * np.minimum(1, (b - a - tt) / 0.06)
        f = pitch_hz * (1.0 + 0.12 * (i % 4))
        y[m] = 0.4 * env * (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(4 * np.pi * f * tt))
    return y.astype(np.float32)


def write_wav(path, x: np.ndarray, sr: int) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return p
