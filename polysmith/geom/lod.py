"""Explicit levels of detail (Phase 5, O10 mesh.lod). meshoptimizer's own simplifier (MIT), which keeps texture seams
whole, so every level shares the full model's texture coordinates and maps: nothing is re-baked.

    LEVELS[tier]          the share of triangles each level keeps (level 0 is the model itself)
    make(P, F, keep)      one level: the triangles kept, its vertices compacted, and the error meshoptimizer measured
    silhouette(a, b)      how much the outline of a level matches the full model's from six sides (intersection over
                          union), so "silhouette kept" is a number, not a hope

The engine's own automatic levels damage skinned meshes and are switched off by the import preset (section 3 of the
plan); for things the explicit levels are simply what ships.
"""
from __future__ import annotations

import numpy as np

from . import cameras

LEVELS = {"crowd": [0.25], "named": [0.5, 0.25], "principal": [0.5, 0.25, 0.1], "film": [0.5, 0.25, 0.1]}
DISTANCE_M = {"crowd": [0, 15], "named": [0, 10, 25], "principal": [0, 8, 20, 45], "film": [0, 8, 20, 45]}
MIN_TRIANGLES = 120
SILHOUETTE_FLOOR = 0.92            # a level whose outline matches less than this from any side is said, and kept


def available() -> bool:
    try:
        import meshoptimizer  # noqa: F401
        return True
    except ImportError:
        return False


def make(P: np.ndarray, F: np.ndarray, keep: float, error: float = 0.05) -> dict:
    import meshoptimizer as mo
    idx = np.ascontiguousarray(F.reshape(-1), np.uint32)
    pos = np.ascontiguousarray(P, np.float32)
    target = max(int(len(F) * keep) * 3, MIN_TRIANGLES * 3)
    dest = np.zeros(len(idx), np.uint32)
    err = np.zeros(1, np.float32)
    n = mo.simplify(dest, idx, pos, target_index_count=target, target_error=float(error), result_error=err)
    if n > target * 1.15:                                  # the error limit stopped it early: let it go further
        n = mo.simplify(dest, idx, pos, target_index_count=target, target_error=float(error) * 4, result_error=err)
    Fk = dest[:n].reshape(-1, 3).astype(np.int64)
    used, inv = np.unique(Fk.ravel(), return_inverse=True)
    return {"index": used, "F": inv.reshape(-1, 3), "triangles": int(len(Fk)), "error": float(err[0]),
            "asked": int(target // 3)}


def silhouette(Pa, Fa, Pb, Fb, size: int = 192) -> dict:
    lo, hi = np.minimum(Pa.min(0), Pb.min(0)), np.maximum(Pa.max(0), Pb.max(0))
    out = {}
    for view in cameras.SIX_SIDES:
        cam = cameras.named(view, lo, hi, size)
        ia, _ = cameras.id_buffer(Pa, Fa, cam)
        ib, _ = cameras.id_buffer(Pb, Fb, cam)
        a, b = ia >= 0, ib >= 0
        out[view] = round(float((a & b).sum()) / max(int((a | b).sum()), 1), 4)
    return {"per_view": out, "worst": min(out.values()), "worst_view": min(out, key=out.get)}
