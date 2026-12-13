"""Phase 8, builds 8b to 8e (block B of build F), quick tests: numpy only, no engine. Run: python tests/test_buildf_skin.py

  tones        six made skin tones, very light to very dark: the pigment split gives the colour back exactly, a tan
               raises melanin, a flush raises blood, and both read the same visible change on every tone (no rule
               assumes a light skin)
  regions      blood by region lands only where the portrait does not see, and scales with the skin's own spread
  makeup       a made lipstick and a made liner on six tones are found as make-up and the bare face loses them; a
               mole beside them is kept as a feature, never taken for make-up
  pores        the pore tile wraps without a seam; the spacing fitted on a made patch with known spacing comes back
  wrinkles     a strip squeezed by a shape carries lines across the squeeze, none where it stretches
  thickness    a thin slab reads thin, a ball reads thick
  states       seven states pack into two pictures; each changes the skin by one number
  tiers        each tier says its pictures and memory; crowd is the smallest
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402


def _de(a, b):
    from polysmith.skin.common import srgb_to_lab
    return float(np.linalg.norm(srgb_to_lab(np.clip(a, 0, 255).astype(np.uint8)).reshape(-1, 3).mean(0) -
                                srgb_to_lab(np.clip(b, 0, 255).astype(np.uint8)).reshape(-1, 3).mean(0)))


def test_tones():
    from polysmith.skin import layers as L
    changes = []
    for name, tone in L.SIX_TONES.items():
        rgb = L.made_skin(tone, 64)
        p = L.split(rgb)
        back = L.compose(p)
        assert np.abs(back - rgb).max() < 1.0, name
        tan = L.compose(L.retone(p, d_melanin=0.15))
        flush = L.compose(L.retone(p, d_blood=0.15))
        assert tan.mean() < rgb.mean(), name                      # a tan darkens
        assert (flush[..., 0] - flush[..., 1]).mean() > (rgb[..., 0] - rgb[..., 1]).mean(), name   # a flush reddens
        changes.append(_de(rgb, flush))
    # the same pigment change is visible on every tone (within a factor of four, darkest to lightest)
    assert min(changes) > 1.0 and max(changes) / min(changes) < 4.0, changes


def test_regions():
    from polysmith.skin import layers as L
    rgb = L.made_skin(L.SIX_TONES["brown"], 64)
    p = L.split(rgb)
    masks = {k: np.zeros((64, 64)) for k in L.REGION_BLOOD}
    masks["cheeks"][:, :32] = 1.0
    seen = np.zeros((64, 64))
    seen[:32] = 1.0                                              # the portrait sees the top half
    q, used = L.region_colour(p, masks, seen)
    d = q["blood"] - p["blood"]
    assert abs(d[:32, :32]).max() < 1e-9 and d[40:, :20].mean() > 0 and abs(d[:, 40:]).max() < 1e-9


def _made_face(tone, size=128):
    from polysmith.skin import layers as L
    rgb = L.made_skin(tone, size, seed=4).astype(float)
    yy, xx = np.mgrid[0:size, 0:size]
    lips = ((yy - 96) / 8) ** 2 + ((xx - 64) / 20) ** 2 < 1
    liner = (abs(yy - 40) < 2) & (abs(xx - 40) < 14)
    mole = ((yy - 70) ** 2 + (xx - 100) ** 2) < 5
    p = L.split(rgb)
    p["blood"][lips] += 0.45
    p["melanin"][liner] += 0.9
    p["melanin"][mole] += 0.6
    masks = {k: np.zeros((size, size)) for k in L.REGION_POINTS}
    masks["lips"][np.hypot((yy - 96) / 14, (xx - 64) / 28) < 1] = 1
    masks["upper_lid"][(abs(yy - 40) < 6) & (abs(xx - 40) < 20)] = 1
    masks["cheeks"][(abs(yy - 70) < 14) & (abs(xx - 100) < 14)] = 1
    return L.compose(p), masks, lips, liner, mole


def test_makeup():
    from polysmith.skin import layers as L
    for name, tone in L.SIX_TONES.items():
        rgb, masks, lips, liner, mole = _made_face(tone)
        have = np.ones(rgb.shape[:2], bool)
        p = L.split(rgb)
        feat = L.features(p, have, np.ones_like(have), 1.5)
        assert feat[mole].max() > 0.5, (name, "mole not found")
        m = L.makeup(rgb, p, masks, have, 2.0, feat)
        assert m["alpha"][lips].mean() > 0.5 and m["alpha"][liner].mean() > 0.5, (name, m["alpha"][lips].mean())
        assert m["alpha"][mole].max() < 0.3, (name, "mole taken for make-up")
        assert _de(m["bare"][lips], L.made_skin(tone, 128, seed=4)[lips]) < _de(rgb[lips], L.made_skin(tone, 128, seed=4)[lips]) * 0.5, name


def test_pores():
    from polysmith.skin import relief as R
    h = R.pore_tile(128, 8.0)
    assert abs(float(h[0].mean() - h[-1].mean())) < 0.15 and abs(float(h[:, 0].mean() - h[:, -1].mean())) < 0.15
    n = R.tile_normal(h)
    assert n.shape == (128, 128, 3)
    patch = 128 + 40 * (R.pore_tile(256, 10.0, seed=9) - 0.5)
    mm, how = R.pore_spacing_mm(patch, 0.035)
    assert "fitted" in how and 0.25 < mm < 0.5, (mm, how)


def test_wrinkles():
    from polysmith.skin import relief as R
    xs, ys = np.meshgrid(np.linspace(0, 1, 11), np.linspace(0, 1, 11))
    P = np.c_[xs.ravel(), ys.ravel(), np.zeros(121)]
    F = []
    for i in range(10):
        for j in range(10):
            a = i * 11 + j
            F += [[a, a + 1, a + 11], [a + 1, a + 12, a + 11]]
    F = np.asarray(F)
    delta = np.zeros_like(P)
    left = P[:, 0] < 0.5
    delta[left, 0] = -0.4 * P[left, 0]                           # the left half squeezed along x
    delta[~left, 0] = 0.3 * (P[~left, 0] - 0.5)                  # the right half stretched
    sq, d = R.squeeze(P, F, delta)
    cent = P[F].mean(1)
    assert sq[cent[:, 0] < 0.4].mean() > 0.3 and sq[cent[:, 0] > 0.6].max() < 1e-6
    assert abs(d[cent[:, 0] < 0.4][:, 0]).mean() > 0.9           # shortened across x: lines run along y


def test_thickness():
    from polysmith.skin import relief as R
    th = np.linspace(0, np.pi, 24)
    ph = np.linspace(0, 2 * np.pi, 48, endpoint=False)
    T, Ph = np.meshgrid(th, ph, indexing="ij")
    P = np.c_[(np.sin(T) * np.cos(Ph)).ravel(), np.cos(T).ravel(), (np.sin(T) * np.sin(Ph)).ravel()]
    F = []
    for i in range(23):
        for j in range(48):
            a, b, c, d = i * 48 + j, i * 48 + (j + 1) % 48, (i + 1) * 48 + j, (i + 1) * 48 + (j + 1) % 48
            F += [[a, c, b], [b, c, d]]
    F = np.asarray(F)
    top = np.nonzero(P[:, 1] > 0.75)[0]                         # the cap: its normals run through the middle
    ball = R.thickness(P, F, top, 3.0)
    slab = P * [1.0, 0.05, 1.0]                                  # the same, flattened to a thin slab
    flat = R.thickness(slab, F, top, 3.0)
    assert np.median(flat) < 0.3 * np.median(ball), (np.median(flat), np.median(ball))


def test_states():
    from polysmith.skin import layers as L
    masks = {s: np.random.default_rng(1).random((32, 32)) for s in L.STATES}
    packs = L.pack(masks, L.STATES)
    assert len(packs) == 2 and packs[0].shape == (32, 32, 4)
    p = L.split(L.made_skin(L.SIX_TONES["medium"], 32))
    rough = np.full((32, 32), 0.5)
    for s in L.STATES:
        q, r = L.apply_state(p, rough, s, np.ones((32, 32)), 1.0)
        changed = any(np.abs(q[k] - p[k]).max() > 1e-6 for k in q) or np.abs(r - rough).max() > 1e-6
        assert changed, s


def test_tiers():
    from polysmith.skin import layers as L
    m = {t: L.tier_memory(t)["texture_mb_uncompressed"] for t in L.TIERS}
    assert m["crowd"] < m["named"] < m["principal"] < m["film"], m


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
