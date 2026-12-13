"""The template hand (section 5.3 of the plan): MakeHuman's (CC0) first.

Read from the files already fetched for the head's second template and the hand's own folder:

  templates/makehuman/files/mpfb2/3dobjs/base.obj                  the base mesh hm08 (decimetres, Y up, facing +Z);
                                                                   groups: body, helper-*, joint-* (small cubes
                                                                   marking the skeleton's joints)
  templates/makehuman_hand/files/mpfb2/rigs/standard/rig.default.json      MakeHuman's default rig: each bone's head
                                                                   and tail from a joint cube's middle (CUBE), a
                                                                   vertex (VERTEX) or the mean of a few (MEAN)
  templates/makehuman_hand/files/mpfb2/rigs/standard/weights.default.json  its tested weights, by bone, on the base
                                                                   mesh's vertices

What is made, per side ("L" is the character's left, +X; the same as a Mixamo-named body's Left*):
  the hand cut from the base mesh's body a little above the wrist (a short forearm stub, so the bridge to a body is
  made on clean quads), every corner's UV kept (vertices split along UV seams, `base` maps each back to its base
  vertex), the weights renamed to the shared bone layout (Mixamo names: wrist and metacarpals to Hand, finger1 to the
  thumb ... finger5 to the pinky, the forearm bones to ForeArm), and the joints by the same names, with each finger's
  tip (`<Finger>4`) from the last bone's tail.

    load(side) -> {"P" (metres), "F", "UV", "base", "W" (n x bones), "bones", "joints" {name: xyz}, "wrist_loop",
                   "axis" (forearm to hand), "skin_uv_box", "side"}

Read once and kept in local/cache/templates/mh_hand_<side>.npz (made again when the source files change).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from .. import paths
from ..body import topo

DM = 0.1
BASE = ("templates", "makehuman", "files", "mpfb2", "3dobjs", "base.obj")
RIG = ("templates", "makehuman_hand", "files", "mpfb2", "rigs", "standard", "rig.default.json")
WEIGHTS = ("templates", "makehuman_hand", "files", "mpfb2", "rigs", "standard", "weights.default.json")
SKIN = ("templates", "makehuman", "files", "makehuman_system_assets", "skins")
LICENCE_KEYS = ["mh_base_mesh", "mh_rig_default", "makehuman_assets"]

FINGERS = ["Thumb", "Index", "Middle", "Ring", "Pinky"]
STUB_M = 0.035          # how much forearm the template keeps above its wrist joint (cut off again at graft time)


def mixamo_of(mh_bone: str) -> str | None:
    """MakeHuman's bone (without its .L/.R) to the shared layout's name (without side and prefix)."""
    b = mh_bone
    if b.startswith("finger"):
        f, k = b[len("finger"):].split("-")
        return f"{FINGERS[int(f) - 1]}{int(k)}"
    if b.startswith("metacarpal") or b == "wrist":
        return "Hand"
    if b.startswith("lowerarm"):
        return "ForeArm"
    if b.startswith("upperarm"):
        return "Arm"
    return None


def _p(parts) -> Path:
    return paths.root().joinpath(*parts)


def files_present() -> dict:
    out = {"base_mesh": _p(BASE).is_file(), "rig": _p(RIG).is_file(), "weights": _p(WEIGHTS).is_file()}
    out["all"] = all(out.values())
    if not out["all"]:
        out["fix"] = "run fetch.bat (it fetches templates\\makehuman and templates\\makehuman_hand)"
    return out


def _read_obj(path: Path):
    from ..head.template_mh import read_obj        # the head's own reader of this very file
    return read_obj(path)


def _joint_positions(v: np.ndarray, tri: np.ndarray, grp: np.ndarray, rig: dict) -> dict:
    cubes = {}
    for g in np.unique(grp):
        if str(g).startswith("joint-"):
            cubes[str(g)] = v[np.unique(tri[grp == g])].mean(0)

    def where(spec):
        s = spec["strategy"]
        if s == "CUBE":
            return cubes[spec["cube_name"]]
        if s == "VERTEX":
            return v[int(spec["vertex_index"])]
        if s == "MEAN":
            return v[np.asarray(spec["vertex_indices"], np.int64)].mean(0)
        raise ValueError(f"rig strategy {s} not known")
    return {k: (where(b["head"]), where(b["tail"])) for k, b in rig.items()}


def _hash() -> str:
    h = hashlib.sha256(b"mh-hand-3")
    for parts in (BASE, RIG, WEIGHTS):
        p = _p(parts)
        h.update(f"{p.name}:{p.stat().st_size}:{int(p.stat().st_mtime)}".encode())
    return h.hexdigest()[:16]


def build(side: str = "L") -> dict:
    side = side.upper()
    v, vt, tri, tuv, grp = _read_obj(_p(BASE))
    rig = json.loads(_p(RIG).read_text(encoding="utf-8"))
    wts = json.loads(_p(WEIGHTS).read_text(encoding="utf-8"))["weights"]
    J = _joint_positions(v, tri, grp, rig)
    sfx = "." + side
    wrist_h = J["wrist" + sfx][0]
    fore_h = J["lowerarm02" + sfx][0]
    axis = wrist_h - fore_h
    axis /= np.linalg.norm(axis)
    # per base vertex: weights by shared-layout name
    names = sorted({mixamo_of(b[:-2]) for b in wts if b.endswith(sfx) and mixamo_of(b[:-2])})
    col = {n: i for i, n in enumerate(names)}
    Wb = np.zeros((len(v), len(names)))
    for b, rows in wts.items():
        if not b.endswith(sfx):
            continue
        nm = mixamo_of(b[:-2])
        if nm is None or not rows:
            continue
        r = np.asarray(rows, float)
        np.add.at(Wb[:, col[nm]], r[:, 0].astype(np.int64), r[:, 1])
    hand_share = Wb[:, [col[n] for n in names if n not in ("ForeArm", "Arm")]].sum(1)
    # the body group's triangles beyond the stub plane, on this side, near the hand
    body = grp == "body"
    d = (v - wrist_h) @ axis
    near = np.linalg.norm(v - wrist_h, axis=1) < 3.0          # 30 cm in decimetres: only this hand
    keep_v = (d > -STUB_M / DM) & near & ((hand_share > 0.02) | (d < 0.6))
    keep_t = body & keep_v[tri].all(1)
    T, TU = tri[keep_t], tuv[keep_t]
    # the biggest piece only (the plane can catch a sliver of hip in some poses)
    Pw = v
    lab = topo.components(T, len(v))
    big = np.bincount(lab[np.unique(T)]).argmax()
    sel = lab[T[:, 0]] == big
    T, TU = T[sel], TU[sel]
    # split vertices by (base vertex, uv) so every corner keeps its own UV
    pairs = np.stack([T.ravel(), TU.ravel()], 1)
    uniq, inv = np.unique(pairs, axis=0, return_inverse=True)
    F = inv.reshape(-1, 3)
    base_v = uniq[:, 0]
    UV = vt[np.maximum(uniq[:, 1], 0)].copy()
    UV[:, 1] = 1.0 - UV[:, 1]                                   # glTF's v runs down
    P = Pw[base_v] * DM
    W = Wb[base_v]
    W /= np.maximum(W.sum(1, keepdims=True), 1e-9)
    joints = {"ForeArm": fore_h * DM, "Hand": wrist_h * DM}
    for f in range(1, 6):
        for k in range(1, 4):
            h, t = J[f"finger{f}-{k}{sfx}"]
            joints[f"{FINGERS[f - 1]}{k}"] = h * DM
            if k == 3:
                joints[f"{FINGERS[f - 1]}4"] = t * DM
    # the open loop at the stub (on the welded surface: base vertices)
    loops = topo.boundary_loops(base_v[F])
    # the stub's loop: the open loop lying furthest back along the forearm (a hand has no other opening; a loop at a
    # nail or between fingers would mean the base mesh is not what this was written against, and is reported)
    wl = min(loops, key=lambda L: float(((v[L] - wrist_h) @ axis).mean())) if loops else np.zeros(0, np.int64)
    # report the loop as split-vertex ids: the first split vertex of each base vertex
    first = {}
    for i, b in enumerate(base_v):
        first.setdefault(int(b), i)
    wrist_loop = np.asarray([first[int(b)] for b in wl], np.int64)
    box = np.r_[UV.min(0), UV.max(0)]
    return {"P": P, "F": F, "UV": UV, "base": base_v, "W": W, "bones": names, "joints": joints,
            "wrist_loop": wrist_loop, "axis": axis, "skin_uv_box": box, "side": side,
            "open_loops": len(loops)}


def _cache(side: str) -> Path:
    return paths.ensure(paths.cache() / "templates") / f"mh_hand_{side}.npz"


def load(side: str = "L") -> dict:
    side = side.upper()
    fp = files_present()
    if not fp["all"]:
        raise FileNotFoundError("the hand template's files are missing: " + ", ".join(k for k, ok in fp.items()
                                                                                   if ok is False) + ". " + fp["fix"])
    cp = _cache(side)
    key = _hash()
    if cp.is_file():
        try:
            z = np.load(cp, allow_pickle=False)
            if str(z["key"]) == key:
                out = {k: z[k] for k in ("P", "F", "UV", "base", "W", "wrist_loop", "axis", "skin_uv_box")}
                out["bones"] = [str(x) for x in z["bones"]]
                out["joints"] = {str(k): z["joint_xyz"][i] for i, k in enumerate(z["joint_names"])}
                out["side"] = side
                out["open_loops"] = int(z["open_loops"])
                return out
        except Exception:  # noqa: BLE001 - a bad cache is simply made again
            pass
    t = build(side)
    tmp = cp.with_name(cp.stem + ".part.npz")
    np.savez(tmp, key=key, P=t["P"], F=t["F"], UV=t["UV"], base=t["base"], W=t["W"], wrist_loop=t["wrist_loop"],
             axis=t["axis"], skin_uv_box=t["skin_uv_box"], bones=np.asarray(t["bones"]),
             joint_names=np.asarray(list(t["joints"])), joint_xyz=np.asarray(list(t["joints"].values())),
             open_loops=t["open_loops"])
    tmp.replace(cp)
    return t


def skin_texture(name: str = "young_caucasian_female") -> Path | None:
    """One of MakeHuman's CC0 skin pictures (the hand's detail and nails are taken from it, re-toned to the body)."""
    d = _p(SKIN) / name
    pics = sorted(d.glob("*diffuse*.png")) if d.is_dir() else []
    if not pics:
        pics = sorted(_p(SKIN).glob("*/*diffuse*.png"))
    return pics[0] if pics else None
