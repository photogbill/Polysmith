"""K7: the pictures a game's skin shader wants beside the colour, on the skin sheet's own layout (half its size: they
change slowly). By rule, from where each texel is on the head; build 8c (K15) replaces thickness and occlusion with
measured ones (a ray inward, occlusion in folds).

  scatter   how strongly light scatters under the skin (the engine's subsurface strength): 1 over the face, a little
            less on the scalp and the back of the head (under hair) and on the lips' outer line
  thin      how much light passes through: the ears most, then the lids and the nose's wings and nostrils, the rest a
            little
            (the engine's transmittance: an ear lit from behind glows red)
  occlusion the skin's own folds darkened a little (the engine's ambient occlusion): from the surface's curvature, a
            cavity rule (the Laplacian against the normal), smoothed over the mesh; 1 is open skin

    make(t, P, tx, tpl_pts, tpl_vid) -> {"scatter", "thin", "occlusion": float pictures 0..1 at half the sheet}
"""
from __future__ import annotations

import numpy as np

THIN = {"ears": 1.0, "lids": 0.55, "nose": 0.45, "rest": 0.10}


def _smooth_on_mesh(v: np.ndarray, F: np.ndarray, n: int) -> np.ndarray:
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    for _ in range(n):
        acc = np.zeros_like(v)
        cnt = np.zeros(len(v))
        np.add.at(acc, E[:, 0], v[E[:, 1]])
        np.add.at(cnt, E[:, 0], 1)
        v = 0.5 * v + 0.5 * acc / np.maximum(cnt, 1)
    return v


def per_vertex(t: dict, P: np.ndarray, tpl_pts, tpl_vid) -> dict:
    from ..head import fit as hf, template as tm
    masks = hf.template_masks(t, np.asarray(tpl_pts, float), np.asarray(tpl_vid))
    nV = len(P)
    thin = np.full(nV, THIN["rest"])
    thin[masks["nostrils"]] = np.maximum(thin[masks["nostrils"]], THIN["nose"])
    thin[masks["lids"]] = np.maximum(thin[masks["lids"]], THIN["lids"])
    thin[masks["ears"]] = THIN["ears"]
    thin = _smooth_on_mesh(thin, t["F"], 6)
    scatter = np.ones(nV)
    if "head_neck" in t["parts"]:
        back = np.zeros(nV, bool)
        back[t["parts"]["head_neck"]] = True
        top = P[:, 1] > np.percentile(P[t["skin"], 1], 70)
        scatter[back & top] = 0.85
    scatter = _smooth_on_mesh(scatter, t["F"], 4)
    N = tm.vertex_normals(P, t["F"])
    E = np.concatenate([t["F"][:, [0, 1]], t["F"][:, [1, 2]], t["F"][:, [2, 0]]])
    acc = np.zeros_like(P)
    cnt = np.zeros(nV)
    np.add.at(acc, E[:, 0], P[E[:, 1]])
    np.add.at(cnt, E[:, 0], 1)
    lap = acc / np.maximum(cnt[:, None], 1) - P
    cav = (lap * N).sum(1)                       # positive in a fold (the neighbours stand out of the surface)
    sk = t["skin"]
    cav = cav / max(float(np.percentile(np.abs(cav[sk]), 97)), 1e-9)
    cav = _smooth_on_mesh(np.clip(cav, 0, 1), t["F"], 3)
    occ = 1 - 0.35 * np.clip(cav * 1.5, 0, 1)
    return {"thin": thin, "scatter": scatter, "occlusion": occ}


def make(t: dict, P: np.ndarray, tx: dict, tpl_pts, tpl_vid) -> dict:
    from ..head import bake as hb
    pv = per_vertex(t, P, tpl_pts, tpl_vid)
    W, H = tx["W"], tx["H"]
    F = t["F"]
    out = {}
    have = np.zeros((H, W), bool)
    have[tx["ys"], tx["xs"]] = True
    for k, v in pv.items():
        img = np.zeros((H, W), np.float32)
        img[tx["ys"], tx["xs"]] = np.einsum("ij,ij->i", tx["w"], v[F[tx["face"]]])
        # every empty texel takes its nearest island's value: the engine samples these pictures through mipmaps, and
        # a short bleed left the islands' edges at 0 in the smaller levels (no scattering along each UV seam: a thin
        # bright line along the seam between the face's and the back of the head's islands in the Skin set)
        from scipy.ndimage import distance_transform_edt
        _d, (iy, ix) = distance_transform_edt(~have, return_indices=True)
        img = img[iy, ix]
        out[k] = img[::2, ::2]
    return out
