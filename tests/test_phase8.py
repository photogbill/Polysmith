"""Phase 8 (skin), quick tests: numpy only, no subject, no engine. Run: python tests/test_phase8.py

  bands      a sheet of skin-like noise has no bands; the same with stepped rings has them, by name
  pin        the warp moves a picture by its field and nothing else
  tone       a picture's skin moved onto a tone keeps its own texture
  ledger     every key the skin lane checks is in the ledger, and OpenDelight's model (no licence stated) blocks
  set        the Skin set reads, and every close-up looks at a point the lane gives
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402


def test_bands():
    from polysmith.skin import measure as M
    rng = np.random.default_rng(3)
    H = W = 400
    noise = 170 + rng.normal(0, 6, (H, W))
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.hypot(yy - 200, xx - 200)
    rings = noise + 8 * np.floor(r / 30)                 # a fill's rings: a step every 30 texels
    have = np.ones((H, W), bool)
    c = {"cheek": (200.0, 200.0)}
    clean = M.banding(np.repeat(noise[..., None], 3, 2), have, c, 150)["cheek"]
    banded = M.banding(np.repeat(rings[..., None], 3, 2), have, c, 150)["cheek"]
    assert clean <= 0.5, clean
    assert banded > 1.0, banded


def test_pin_apply():
    from polysmith.skin import pin as sp
    img = np.zeros((60, 80, 3), np.uint8)
    img[20, 30] = 255
    fld = {"dx": np.full((60, 80), 5, np.float32), "dy": np.full((60, 80), -3, np.float32)}
    out = sp.apply(img, fld)                              # pixel x takes the colour at x + D
    y, x = np.unravel_index(out[..., 0].argmax(), out.shape[:2])
    assert (y, x) == (23, 25), (y, x)


def test_tone():
    from polysmith.skin import common as C, tone as tn
    rng = np.random.default_rng(1)
    img = np.clip(np.full((50, 50, 3), [180.0, 140.0, 120.0]) + rng.normal(0, 4, (50, 50, 3)), 0, 255)
    want = {"lab": [55.0, 18.0, 20.0]}
    out = tn.match(img, np.ones((50, 50)), want)
    lab = C.srgb_to_lab(out)
    assert np.allclose(np.median(lab.reshape(-1, 3), 0), want["lab"], atol=1.0)
    assert lab[..., 0].std() > 0.5 * C.srgb_to_lab(img)[..., 0].std()     # its texture kept


def test_ledger():
    from polysmith import licences
    keys = ["polysmith_skin_delight", "polysmith_skin_pin", "polysmith_skin_base", "makehuman_assets", "opendelight",
            "opendelight_model", "wrinkle_maps_by_shape"]
    led = licences.load()
    missing = [k for k in keys if k not in led["by_key"]]
    assert not missing, missing
    assert licences.check(["polysmith_skin_delight", "polysmith_skin_pin", "polysmith_skin_base", "makehuman_assets"])["ok"]
    assert not licences.check(["opendelight_model"])["ok"]


def test_set():
    S = json.loads((ROOT / "gate" / "skin_sets" / "skin.json").read_text(encoding="utf-8"))
    given = {"face", "eyes", "mouth", "cheek_L", "cheek_R", "forehead", "nose", "ear_L", "ear_R", "neck_front"}
    assert all(c["on"] in given for c in S["closeups"]), [c["on"] for c in S["closeups"]]
    assert S["sweep"]["on"] in given
    assert set(S["limits"]) >= {"bands_per_100", "shine_left", "real_texture_share", "face_neck_delta_e"}


if __name__ == "__main__":
    bad = 0
    for name, fn in sorted((k, v) for k, v in dict(globals()).items() if k.startswith("test_") and callable(v)):
        try:
            fn()
            print(f"ok    {name}")
        except Exception as e:  # noqa: BLE001
            bad += 1
            print(f"FAIL  {name}: {type(e).__name__}: {e}")
    print("all passed" if not bad else f"{bad} failed")
    sys.exit(1 if bad else 0)
