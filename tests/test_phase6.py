"""Phase 6 (performance, block D of build F), quick tests: numpy only, no engine, no film. Run: python tests/test_phase6.py

  phonemes   common words and the rules give the mouth shapes a reader expects (map: lips shut, oh: rounded)
  sing       a made line sung: every word's shape within 40 ms, no weight jumping over 0.5 a frame, the lips shut on
             P, B and M, a breath before the second phrase, a long note never still; the measures say so
  speak      the same line spoken has shorter vowels than sung
  eyes       ten seconds of living eyes: blinks at a living rate, closing faster than they open; saccades; a still
             line with no blinks fails by name
  glb        a performance written into a made .glb: one animation, a weights channel per mesh with those shapes,
             each eye node turned, the frames all there
  capture    the one-euro filter takes jitter out; shapes started from neutral; a flat hand reads straight; the body's
             own pass on a made walk with noise: the floor found, the planted feet's slide cut, the jitter less
"""
from __future__ import annotations

import json
import math
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

LINE = [{"word": "the", "start": 0.6, "end": 0.8}, {"word": "light", "start": 0.85, "end": 1.7},
        {"word": "will", "start": 1.75, "end": 2.05}, {"word": "find", "start": 2.1, "end": 2.9},
        {"word": "me", "start": 2.95, "end": 4.2}, {"word": "oh", "start": 4.9, "end": 5.8},
        {"word": "bring", "start": 5.85, "end": 6.4}, {"word": "me", "start": 6.45, "end": 7.6},
        {"word": "home", "start": 7.65, "end": 9.6}]


def test_phonemes():
    from polysmith.perform import lipsync as ls, phonemes as ph
    assert ph.word("map")[0][0] == "M" and ph.word("map")[0][-1] == "P", ph.word("map")
    assert ph.word("machine")[1] == "common"
    segs, _ = ls.plan([{"word": "oh", "start": 0.0, "end": 0.5}])
    assert segs[0]["viseme"] == "oh", segs
    segs, _ = ls.plan([{"word": "fish", "start": 0.0, "end": 0.5}])
    assert [s["viseme"] for s in segs] == ["FF", "ih", "CH"], segs


def test_sing():
    from polysmith.perform import audio, lipsync as ls
    x = audio.made_line(LINE)
    env = audio.envelope(x, 22050, 60)
    r = ls.tracks(LINE, "sing", 60, env)
    m = ls.measures(r, LINE)
    assert m["clean"], m
    assert m["largest_jump"] <= 0.5, m
    assert m["shut_consonants"] >= 4, m          # m (twice), b, m(e)
    tr = r["tracks"]
    assert tr["browInnerUp"][int(4.6 * 60)] > 0.05, "no breath before the second phrase"
    held = tr["jawOpen"][int(8.2 * 60):int(9.2 * 60)]
    assert np.ptp(held) > 0.01, "the long note is still"
    for k, v in tr.items():
        assert v.min() >= 0 and v.max() <= 1.0001, (k, v.min(), v.max())


def test_speak():
    from polysmith.perform import lipsync as ls
    sung = [s for s in ls.plan(LINE, "sing")[0] if s["kind"] == "vowel"]
    spoken = [s for s in ls.plan(LINE, "speak")[0] if s["kind"] == "vowel"]
    med = float(np.median([s["end"] - s["start"] for s in spoken]))
    assert med <= ls.SPEAK_VOWEL_S + 0.07, med             # (a word's last vowel may be held a little longer)
    assert max(s["end"] - s["start"] for s in sung) > 0.8


def test_eyes():
    from polysmith.perform import eyes as ey, lipsync as ls
    e = ey.alive(600, 60, seed=3)
    assert 1 <= len(e["blinks"]) <= 6, e["blinks"]
    assert len(e["saccades"]) >= 4, e["saccades"]
    b = e["tracks"]["eyeBlink_L"]
    i = int(e["blinks"][0] * 60)
    seg = b[i:i + 20]
    top = int(np.argmax(seg))
    closing = top
    opening = int(np.argmax(seg[top:] < 0.05)) if (seg[top:] < 0.05).any() else 20
    assert closing < opening, (closing, opening)
    r = ls.tracks(LINE, "sing", 60)
    r["tracks"]["eyeBlink_L"] = np.zeros(r["frames"])
    m = ls.measures(r, LINE)
    assert any("never blink" in f for f in m["fails"]), m["fails"]


def _made_glb(path: Path):
    from polysmith.geom.meshio import Glb
    g = Glb.new()
    P = np.array([[0, 0, 0], [0.1, 0, 0], [0, 0.1, 0]], np.float32)
    D = np.array([[0, 0.01, 0], [0, 0.01, 0], [0, 0.01, 0]], np.float32)
    pa = g.add_accessor(P, "VEC3", minmax=True)
    ia = g.add_accessor(np.array([0, 1, 2], np.uint16), "SCALAR")
    t1 = g.add_accessor(D, "VEC3", minmax=True)
    t2 = g.add_accessor(D * 2, "VEC3", minmax=True)
    g.j.setdefault("meshes", []).append({"name": "Head", "primitives": [{"attributes": {"POSITION": pa}, "indices": ia,
                                         "targets": [{"POSITION": t1}, {"POSITION": t2}]}],
                                         "extras": {"targetNames": ["viseme_aa", "jawOpen"]}, "weights": [0, 0]})
    g.j.setdefault("nodes", []).extend([{"name": "Head", "mesh": 0}, {"name": "Eye_L"}, {"name": "Eye_R"}])
    g.j["scenes"] = [{"nodes": [0, 1, 2]}]
    g.j["scene"] = 0
    g.save(path)


def test_glb():
    from polysmith.geom.meshio import Glb
    from polysmith.perform import eyes as ey, lipsync as ls, tracks as tk
    with tempfile.TemporaryDirectory() as td:
        src, dst = Path(td) / "a.glb", Path(td) / "b.glb"
        _made_glb(src)
        r = ls.tracks(LINE, "sing", 30)
        e = ey.alive(r["frames"], 30, r["segments"], LINE)
        ey.merge(r["tracks"], e)
        r["yaw_deg"], r["pitch_deg"] = e["yaw_deg"], e["pitch_deg"]
        w = tk.write_glb(src, dst, r, "line")
        g = Glb.load(dst)
        an = g.j["animations"][0]
        paths_ = sorted(c["target"]["path"] for c in an["channels"])
        assert paths_ == ["rotation", "rotation", "weights"], paths_
        wch = next(c for c in an["channels"] if c["target"]["path"] == "weights")
        vals = g.accessor(an["samplers"][wch["sampler"]]["output"])
        assert len(vals) == r["frames"] * 2, (len(vals), r["frames"])
        assert w["meshes_driven"]["Head"] == 2
        tf = tk.write_track_file(Path(td) / "p.json", r, "line.wav", "line")
        j = json.loads(tf.read_text())
        assert j["fps"] == 30 and "viseme_aa" in j["tracks"]


def test_capture():
    from polysmith.perform import capture as cp
    rng = np.random.default_rng(1)
    t = np.linspace(0, 2, 120)
    x = np.sin(t * 2)[:, None] + rng.normal(0, 0.05, (120, 1))
    y = cp.one_euro(x, 60)
    assert np.abs(np.diff(y, 2, axis=0)).mean() < 0.3 * np.abs(np.diff(x, 2, axis=0)).mean()
    n = cp.from_neutral({"jawOpen": np.r_[np.full(60, 0.2), np.full(60, 0.6)]}, 60)
    assert abs(n["jawOpen"][:60].max()) < 1e-6 and abs(n["jawOpen"][-1] - 0.5) < 1e-6
    hand = np.zeros((21, 3))
    hand[0] = [0, 0, 0]
    for f, xs in ((1, -0.03), (5, -0.02), (9, 0.0), (13, 0.02), (17, 0.035)):
        base = np.array([xs, 0.08, 0.0])
        u = base / np.linalg.norm(base)
        for k in range(4):
            hand[f + k] = base + u * 0.025 * k          # each finger straight on along its own bone
    p = cp.hand_pose(hand)
    assert all(max(v) < 3 for v in p["curl"].values()), p
    bent = hand.copy()
    for k in (2, 3):                                     # the index finger's middle and end joints bent toward the palm
        bent[5 + k] = bent[5 + 1] + (hand[5 + k] - hand[5 + 1]) * [1, 0.3, 0] + [0, 0, 0.02 * (k - 1)]
    pb = cp.hand_pose(bent)
    assert pb["curl"]["Index"][1] > 30, pb
    noisy, clean = cp.made_walk()
    r = cp.body_pass(noisy, 30)
    assert abs(r["floor_m"] - 0.03) < 0.02, r["floor_m"]
    for s in ("L", "R"):
        assert r["slide_after_m_per_s"][s] < 0.3 * max(r["slide_before_m_per_s"][s], 1e-6), r
    assert r["jitter_after"] < r["jitter_before"], r


if __name__ == "__main__":
    bad = 0
    for k, fn in list(globals().items()):
        if k.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"ok    {k}")
            except Exception as e:  # noqa: BLE001
                bad += 1
                import traceback
                traceback.print_exc()
                print(f"FAIL  {k}: {e}")
    sys.exit(1 if bad else 0)
