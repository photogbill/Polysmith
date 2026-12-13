"""body.bake_sim (B6b, section 5.4 of the plan): a garment simulated as cloth over one motion, turned into ordinary bones.

  1. the garment region: the person's vertices that a region names (a painted mark lifted onto the person, `mark`, or a
     rule: `below_hips_m` for a long skirt or coat's hem, held where it meets what is not simulated);
  2. Blender simulates it over the motion (blender/body_cloth_sim.py), the band where it meets the rest of the body
     pinned to the skeleton, the rest of the body colliding;
  3. Dem Bones (body/dembones.py, built by build_dembones.bat) turns the moving garment into `bones` extra bones, their
     weights and their motion (Polysmith's own start: the garment's vertices grouped by how they move);
  4. the bones are added under the Hips (`Cloth_01` ...), the garment's vertices take their weights, and the motion
     becomes their tracks in that clip. Every other clip still moves the garment as before: for each, the cloth bones'
     motion is fitted (by Dem Bones, the weights held) to what plain skinning did there, so nothing that played before
     plays worse.

Writes <stage>/model.glb and cloth.json (the region, the bones, the fit's error per clip).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import dembones as db
from .skinned import Skinned, mat_quat


def region_rule(s: Skinned, below_hips_m: float = 0.10, bones=("UpLeg", "Hips")) -> np.ndarray:
    """A long garment's hem by rule: the vertices below the hips by this much that the hips and thighs carry."""
    names = s.bone_names()
    jp = s.joint_positions()
    hips = next(n for n in names if n.lower().endswith("hips"))
    dom = s.dominant()
    ids = [i for i, n in enumerate(names) if any(n.endswith(b) or n.endswith("Left" + b) or n.endswith("Right" + b)
                                                for b in bones)]
    return np.isin(dom, ids) & (s.P[:, 1] < jp[hips][1] - below_hips_m)


def pinned_band(s: Skinned, region: np.ndarray, band_m: float = 0.04) -> np.ndarray:
    """The garment's vertices within band_m of the rest of the body's surface where they meet (the waistband)."""
    from scipy.spatial import cKDTree
    from . import topo
    Pw, back, Fw = topo.weld(s.P, s.F)
    rw = np.zeros(len(Pw), bool)
    rw[back[region]] = True
    edge = np.zeros(len(Pw), bool)
    for f in Fw:
        r = rw[f]
        if r.any() and not r.all():
            edge[f[r]] = True
    if edge.any():
        d, _ = cKDTree(Pw[edge]).query(s.P[region])
        return d < band_m
    # a garment that is its own mesh (a cape pinned at the shoulders): held where it lies on the body near its top
    G = s.P[region]
    rest = ~region
    d, _ = cKDTree(s.P[rest]).query(G)
    top = G[:, 1] > np.percentile(G[:, 1], 75)
    pin = top & (d < max(band_m * 0.5, 0.02))
    if pin.sum() < 10:
        pin = G[:, 1] > np.percentile(G[:, 1], 92)
    return pin


def fit_clip_frames(s: Skinned, clip: str, vids: np.ndarray, fps: float = 15.0):
    dur = s.clips()[clip]
    n = max(2, int(round(dur * fps)) + 1)
    ts = np.linspace(0, dur, n)
    return ts, np.stack([s.pose(clip, float(t))[vids] for t in ts])


def build(s: Skinned, frames_npz: Path, clip: str, region: np.ndarray, bones: int = 8, other_fps: float = 15.0,
          say=None) -> dict:
    """From the simulation's frames to bones, weights and tracks."""
    say = say or (lambda m: None)
    Z = np.load(frames_npz)
    vids = np.nonzero(region)[0]
    # the simulated points by the region's own order (Blender wrote them by garment point; the region's split vertices
    # are matched by position)
    from scipy.spatial import cKDTree
    simrest = Z["rest"]
    tree = cKDTree(simrest)
    d, k = tree.query(s.P[vids])
    if np.percentile(d, 99) > 2e-3:
        raise ValueError("the simulation's points do not match the garment's (its rest moved)")
    frames = Z["frames"][:, k]
    times = Z["times"]
    from . import topo
    Fr = s.F[region[s.F].all(1)]
    loc = -np.ones(len(s.P), np.int64)
    loc[vids] = np.arange(len(vids))
    tris = loc[Fr]
    rest = s.P[vids]
    say(f"body.bake_sim: Dem Bones on {len(vids)} vertices x {len(frames)} frames, {bones} bones")
    r = db.decompose(rest, frames, tris, bones=bones, iters=30, nnz=4)
    W = r["weights"]                                      # (b, n)
    T = r["transforms"]                                   # (f, b, 4, 4), world, relative to rest
    nb = r["bones"]
    rec = db.replay(rest, W, T)
    err_bake = float(np.sqrt(((rec - frames) ** 2).sum(2)).mean())
    # the new bones' places: each one's vertices' weighted middle
    heads = (W @ rest) / np.maximum(W.sum(1, keepdims=True), 1e-9)
    names = s.bone_names()
    hips = next(n for n in names if n.lower().endswith("hips"))
    Wh_rest = s.world()[s.by_name[hips]]
    rest_world = []
    for b in range(nb):
        M = np.array(Wh_rest)
        M[:3, 3] = heads[b]
        rest_world.append(M)

    def tracks(Tf, ts, clip_name):
        """Local translation and rotation of every cloth bone under the Hips, at each time of a clip."""
        out = []
        trans = [[] for _ in range(nb)]
        rots = [[] for _ in range(nb)]
        for fi, t in enumerate(ts):
            Hw = s.world(clip_name, float(t))[s.by_name[hips]]
            for b in range(nb):
                Wb = Tf[fi, b] @ rest_world[b]
                L = np.linalg.inv(Hw) @ Wb
                R = L[:3, :3] / np.linalg.norm(L[:3, :3], axis=0, keepdims=True)
                trans[b].append(L[:3, 3].tolist())
                rots[b].append(mat_quat(R).tolist())
        for b in range(nb):
            nm = f"Cloth_{b + 1:02d}"
            out.append({"node": nm, "path": "translation", "times": list(map(float, ts)), "values": trans[b]})
            out.append({"node": nm, "path": "rotation", "times": list(map(float, ts)), "values": rots[b]})
        return out
    extra = {clip: tracks(T, times, clip)}
    errs = {clip: round(err_bake * 1000, 2)}
    # every other clip: the cloth bones' motion fitted to what plain skinning did there (weights held)
    for other in s.clips():
        if other == clip:
            continue
        ts, fr = fit_clip_frames(s, other, vids, other_fps)
        m0 = np.tile(np.eye(4), (len(ts), nb, 1, 1))
        ro = db.decompose(rest, fr, tris, bones=nb, iters=4, weight_iters=0, trans_iters=8, w_init=W, m_init=m0,
                          lock_w=np.ones(len(rest)), start="given")
        extra[other] = tracks(ro["transforms"], ts, other)
        rr = db.replay(rest, W, ro["transforms"])
        errs[other] = round(float(np.sqrt(((rr - fr) ** 2).sum(2)).mean()) * 1000, 2)
    return {"bones": [{"name": f"Cloth_{b + 1:02d}", "parent": hips, "head": heads[b].tolist()} for b in range(nb)],
            "weights": W, "vids": vids, "extra_channels": extra, "error_mm": errs, "rmse_mm_bake": round(r["rmse"] * 1000, 2),
            "dembones": r["version"]}
