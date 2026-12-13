"""Build R, R1: the head set's stills judged as pictures (polysmith/head/look_head.py). Synthetic pictures with known
answers, and the known-bad crops of the first full run beside a good one from the engine kit."""
from pathlib import Path

import numpy as np
import pytest

from polysmith.head import look_head as lh

FIX = Path(__file__).parent / "fixtures" / "look"


def test_lab_known_values():
    lab = lh.to_lab(np.array([[255, 255, 255], [0, 0, 0], [128, 128, 128]], float))
    assert lab[0, 0] == pytest.approx(100, abs=0.2) and abs(lab[0, 1]) < 0.5 and abs(lab[0, 2]) < 0.5
    assert lab[1, 0] == pytest.approx(0, abs=0.2)
    assert lab[2, 0] == pytest.approx(53.6, abs=0.5)


def _shares(rgb):
    m = np.ones(rgb.shape[:2], bool)
    return float((rgb.min(-1) >= 250)[m].mean()), float((rgb.max(-1) <= 20)[m].mean())


def test_clipped_nose_bridge_fails_and_the_kit_passes():
    from PIL import Image
    bad = np.asarray(Image.open(FIX / "head_nose_bridge_clipped_bad.png").convert("RGB"))
    good = np.asarray(Image.open(FIX / "head_nose_bridge_kit_good.png").convert("RGB"))
    assert _shares(bad)[0] > lh.LIMITS["white_share"]
    assert _shares(good)[0] <= lh.LIMITS["white_share"]


def test_a_hard_step_longer_than_the_limit_is_found_and_a_soft_one_is_not():
    h, w = 200, 200
    img = np.full((h, w, 3), 180, np.uint8)
    img[:, 100:] = (235, 220, 210)                       # a hard pale patch's edge, 200 px long
    skin = np.ones((h, w), bool)
    r = lh.long_steps(img, skin, px_per_mm=4.0, dE=lh.LIMITS["patch_dE"], min_mm=lh.LIMITS["patch_mm"])
    assert r["count"] >= 1 and r["pieces"][0]["mm"] > 20
    ramp = np.linspace(180, 235, w).astype(np.uint8)
    soft = np.repeat(np.repeat(ramp[None, :, None], h, 0), 3, 2)
    assert lh.long_steps(soft, skin, 4.0, lh.LIMITS["patch_dE"], lh.LIMITS["patch_mm"])["count"] == 0


def _eye_points(cx_iris):
    """478 points: only the ones the iris finder reads are placed (an eye 100 px wide, 40 high)."""
    p = np.zeros((478, 2))
    p[263], p[362] = (300, 100), (200, 100)              # the face's left eye: outer corner, inner corner
    p[386], p[374] = (250, 80), (250, 120)
    return p


def test_the_iris_is_found_where_it_is_drawn():
    h, w = 200, 400
    rgb = np.full((h, w, 3), 245, np.uint8)               # the white of the eye
    yy, xx = np.mgrid[:h, :w]
    iris = (xx - 280) ** 2 + (yy - 100) ** 2 < 15 ** 2   # drawn toward the outer corner
    rgb[iris] = (90, 80, 160)
    opening = (xx > 200) & (xx < 300) & (yy > 80) & (yy < 120)
    r = lh.iris_from_pixels(lh.to_lab(rgb), _eye_points(280), opening, "L")
    assert r["across"] == pytest.approx(0.2, abs=0.05)
    assert r["down"] == pytest.approx(0.5, abs=0.05)
    assert r["white_share"] > 0.5


def test_ratios_and_outline_of_the_same_face_agree():
    rng = np.random.default_rng(1)
    q = rng.uniform(0, 500, (478, 2))
    s, R = 1.7, np.array([[0.96, -0.28], [0.28, 0.96]])
    p = q @ R.T * s + 40
    assert lh.outline_overlap(p, q) > 0.97
    for k, v in lh.ratios(p).items():
        assert v == pytest.approx(lh.ratios(q)[k], rel=1e-6)


def test_mirror_twins_pair_a_symmetric_mesh():
    from polysmith.head.shapes import mirror_twins
    xs = np.array([-2.0, -1.0, 0.0, 1.0, 2.0])
    P = np.array([[x, y, 0.0] for y in (0.0, 1.0) for x in xs])
    F = np.array([[0, 1, 5], [1, 6, 5], [1, 2, 6], [2, 7, 6], [2, 3, 7], [3, 8, 7], [3, 4, 8], [4, 9, 8]])
    tw = mirror_twins({"P": P, "F": F})
    assert tw[0] == 4 and tw[4] == 0 and tw[2] == 2 and tw[5] == 9
