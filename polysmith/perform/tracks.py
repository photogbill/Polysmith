"""A performance written out: into a copy of a .glb as one ordinary animation (morph-target weights on every mesh that
has shapes by those names, matched by `extras.targetNames`; each eye node's or bone's turn), and as a small track file
for the engine kit (`<name>.perform.json`: fps, the sound's file, the tracks by shape name, the eyes' turns).

A mesh's weights in glTF are one channel per node with every shape's weight per keyframe; a shape the performance
does not drive stays at 0 (its rest). Meshes Teeth and Tongue carry the same names where they have them, so the jaw
and the visemes move them too.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

LINEAR = "LINEAR"


def _quat_yaw_pitch(yaw_deg: np.ndarray, pitch_deg: np.ndarray) -> np.ndarray:
    """(n, 4) xyzw: a turn about +Y by yaw (to the eye's left, +X) then about the turned +X by -pitch (up)."""
    y = np.radians(yaw_deg) / 2
    p = np.radians(-pitch_deg) / 2
    qy = np.stack([np.zeros_like(y), np.sin(y), np.zeros_like(y), np.cos(y)], 1)
    qp = np.stack([np.sin(p), np.zeros_like(p), np.zeros_like(p), np.cos(p)], 1)
    return _qmul(qy, qp)


def _qmul(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    ax, ay, az, aw = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
    bx, by, bz, bw = b[..., 0], b[..., 1], b[..., 2], b[..., 3]
    return np.stack([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz], -1)


def shape_names(g) -> dict[int, list[str]]:
    """{node index: its mesh's shape names} for every node whose mesh has morph targets."""
    out = {}
    for i, n in enumerate(g.j.get("nodes", [])):
        if "mesh" not in n:
            continue
        m = g.j["meshes"][n["mesh"]]
        prims = m.get("primitives", [])
        if not prims or not prims[0].get("targets"):
            continue
        names = (m.get("extras") or {}).get("targetNames") or []
        if len(names) != len(prims[0]["targets"]):
            names = [f"shape_{k}" for k in range(len(prims[0]["targets"]))]
        out[i] = list(names)
    return out


def write_glb(src, dst, perf: dict, name: str, eye_nodes=("Eye_L", "Eye_R")) -> dict:
    """The performance as one animation in a copy of `src`. Returns what was driven."""
    from ..geom.meshio import Glb
    g = Glb.load(src)
    fps = int(perf["fps"])
    tr = perf["tracks"]
    n = int(perf["frames"])
    T = (np.arange(n) / fps).astype(np.float32)
    anim = {"name": name, "channels": [], "samplers": []}
    t_acc = g.add_accessor(T.reshape(-1, 1), "SCALAR", minmax=True)
    driven, missing = {}, set(tr)
    for node, names in shape_names(g).items():
        W = np.zeros((n, len(names)), np.float32)
        hit = 0
        for k, nm in enumerate(names):
            if nm in tr:
                W[:, k] = np.asarray(tr[nm], np.float32)[:n]
                hit += 1
                missing.discard(nm)
        if not hit:
            continue
        acc = g.add_accessor(W.reshape(-1, 1), "SCALAR")
        anim["samplers"].append({"input": t_acc, "output": acc, "interpolation": LINEAR})
        anim["channels"].append({"sampler": len(anim["samplers"]) - 1, "target": {"node": node, "path": "weights"}})
        driven[g.j["nodes"][node].get("name") or f"node{node}"] = hit
    eyes_done = []
    if "yaw_deg" in perf and "pitch_deg" in perf:
        q = _quat_yaw_pitch(np.asarray(perf["yaw_deg"])[:n], np.asarray(perf["pitch_deg"])[:n]).astype(np.float32)
        for i, nd in enumerate(g.j.get("nodes", [])):
            if nd.get("name") in eye_nodes:
                rest = np.asarray(nd.get("rotation") or [0, 0, 0, 1], np.float32)
                qq = _qmul(np.broadcast_to(rest, q.shape), q).astype(np.float32)
                acc = g.add_accessor(qq, "VEC4")
                anim["samplers"].append({"input": t_acc, "output": acc, "interpolation": LINEAR})
                anim["channels"].append({"sampler": len(anim["samplers"]) - 1, "target": {"node": i, "path": "rotation"}})
                eyes_done.append(nd["name"])
    if not anim["channels"]:
        raise ValueError("nothing in the file takes the performance: no mesh carries these shape names "
                         "(the head's shapes are named with the 52 ARKit names and viseme_*)")
    g.j.setdefault("animations", []).append(anim)
    g.save(dst)
    return {"animation": name, "meshes_driven": driven, "eyes": eyes_done, "frames": n, "fps": fps,
            "shapes_not_in_file": sorted(missing)}


def write_track_file(path, perf: dict, sound: str | None, name: str) -> Path:
    """The kit's own form: a small JSON the engine-side player reads (weights rounded to 1/1000)."""
    p = Path(path)
    d = {"name": name, "fps": int(perf["fps"]), "frames": int(perf["frames"]), "sound": sound or "",
         "tracks": {k: [round(float(x), 3) for x in v] for k, v in perf["tracks"].items() if np.asarray(v).max() > 0.001}}
    if "yaw_deg" in perf:
        d["eyes"] = {"yaw_deg": [round(float(x), 2) for x in perf["yaw_deg"]],
                     "pitch_deg": [round(float(x), 2) for x in perf["pitch_deg"]]}
    if perf.get("marks"):
        d["marks"] = perf["marks"]
    p.write_text(json.dumps(d, separators=(",", ":")), encoding="utf-8")
    return p


def marks(perf: dict) -> list[dict]:
    """The times the Performance set stops at: each viseme at its strongest (one each), a held vowel's middle, the
    first breath, the first blink; each with the word sung or spoken there."""
    fps = perf["fps"]
    tr = perf["tracks"]
    out = []
    word_at = lambda f: next((w["word"] for w in perf.get("words", []) if w["start"] <= f / fps <= w["end"]), "")
    for k, v in tr.items():
        if k.startswith("viseme_") and k != "viseme_sil" and np.max(v) > 0.5:
            f = int(np.argmax(v))
            out.append({"name": k, "t": round(f / fps, 3), "frame": f, "word": word_at(f)})
    long_v = [s for s in perf.get("segments", []) if s["kind"] == "vowel"]
    if long_v:
        s = max(long_v, key=lambda s: s["end"] - s["start"])
        f = int((s["start"] + s["end"]) / 2 * fps)
        out.append({"name": "held_vowel", "t": round(f / fps, 3), "frame": f, "word": word_at(f)})
    if "browInnerUp" in tr and np.max(tr["browInnerUp"]) > 0.05:
        f = int(np.argmax(tr["browInnerUp"]))
        out.append({"name": "breath", "t": round(f / fps, 3), "frame": f, "word": ""})
    if "eyeBlink_L" in tr:
        b = np.nonzero(np.asarray(tr["eyeBlink_L"]) > 0.95)[0]
        if len(b):
            out.append({"name": "blink", "t": round(b[0] / fps, 3), "frame": int(b[0]), "word": word_at(int(b[0]))})
    return sorted(out, key=lambda m: m["t"])
