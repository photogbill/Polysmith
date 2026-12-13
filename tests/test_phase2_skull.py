"""Build 2d, D1: the hair's outer surface along each scalp normal (polysmith/head/under_hair.py), on shapes whose
answer is known. numpy and scipy only. Run: python tests/test_phase2_skull.py   (or python -m pytest)"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
from scipy.spatial import ConvexHull, cKDTree  # noqa: E402


def _sphere(r: float, n: int = 600, flip: bool = False):
    """A closed sphere of radius r, wound outward (or inward with flip)."""
    g = np.pi * (3 - np.sqrt(5))
    i = np.arange(n) + 0.5
    y = 1 - 2 * i / n
    rr = np.sqrt(1 - y * y)
    P = np.c_[rr * np.cos(g * i), y, rr * np.sin(g * i)] * r
    F = ConvexHull(P).simplices
    c = P[F].mean(1)
    nrm = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    bad = (nrm * c).sum(1) < 0
    F[bad] = F[bad][:, ::-1]
    return P, (F[:, ::-1] if flip else F)


def _rays(r0: float, m: int = 50):
    rng = np.random.default_rng(1)
    D = rng.normal(size=(m, 3))
    D /= np.linalg.norm(D, axis=1, keepdims=True)
    return D * r0, D


def _cast(TP, TF, O, D, lo, hi, facing):
    from polysmith.head.under_hair import ray_outermost
    A, B, C = TP[TF[:, 0]], TP[TF[:, 1]], TP[TF[:, 2]]
    mid = (A + B + C) / 3
    rad = float(np.max(np.linalg.norm(np.stack([A - mid, B - mid, C - mid]), axis=2)))
    return ray_outermost(O, D, lo, hi, A, B, C, cKDTree(mid), rad, facing)


def test_hair_outside_and_under():
    TP, TF = _sphere(1.10)                     # the hair's outer surface 0.10 outside a skin of radius 1
    O, D = _rays(1.0)
    smax, _ = _cast(TP, TF, O, D, -0.3, 0.3, 0.2)
    assert np.isfinite(smax).all() and np.allclose(smax, 0.10, atol=0.01), smax
    TP, TF = _sphere(0.92)                     # the hair 0.08 under the skin: a skull standing through it
    smax, _ = _cast(TP, TF, O, D, -0.3, 0.3, 0.2)
    assert np.allclose(smax, -0.08, atol=0.01), smax


def test_inside_of_an_open_model_is_not_hair():
    TP, TF = _sphere(0.92, flip=True)          # the same surface seen from its inside (wound toward the head)
    O, D = _rays(1.0)
    smax, _ = _cast(TP, TF, O, D, -0.3, 0.3, 0.2)
    assert not np.isfinite(smax).any()
    smax, _ = _cast(TP, TF, O, D, -0.3, 0.3, None)
    assert np.isfinite(smax).all()


if __name__ == "__main__":
    test_hair_outside_and_under()
    test_inside_of_an_open_model_is_not_hair()
    print("build 2d, D1: the ray measure passes")
