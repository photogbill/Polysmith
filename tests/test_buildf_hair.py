"""Build F, block F on the processor: the pieces of the hair work that can be checked without the engine or Blender.
The chain on all four subjects and the Hair set's stills are finish_test.bat's."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _dome(n=4000, r=0.1, seed=0):
    rng = np.random.default_rng(seed)
    v = rng.normal(size=(n, 3))
    v[:, 1] = np.abs(v[:, 1])
    return v / np.linalg.norm(v, axis=1, keepdims=True) * r


def test_ringlets_denser_on_the_crown():
    from polysmith.hair import ringlets as RG
    P = _dome()
    R = RG.roots(P, 1.0, np.random.default_rng(1))
    top = R[:, 1] > np.percentile(P[:, 1], 80)
    from scipy.spatial import cKDTree
    d, _ = cKDTree(R).query(R, k=2)
    near_top, near_low = float(np.median(d[top, 1])), float(np.median(d[~top & (R[:, 1] < 0.03), 1]))
    print(f"ringlet spacing: crown {near_top * 1000:.1f} mm, low {near_low * 1000:.1f} mm")
    assert near_top < 0.8 * near_low, "the crown's ringlets are not denser"
    assert 0.0085 <= near_top <= 0.0125


def test_long_panels_stiffer():
    from polysmith.hair import bones as B
    short = {"name": "a", "points": np.c_[np.zeros(6), -np.linspace(0, 0.1, 6), np.zeros(6)], "strands": 10, "free_from": 0}
    long_ = {"name": "b", "points": np.c_[np.zeros(6), -np.linspace(0, 0.33, 6), np.zeros(6)], "strands": 10, "free_from": 0}
    out = B.sway([short, long_], [], 1.0, "Head", None)
    a, b = out["chains"]
    print("stiffness short", a["stiffness"], "long", b["stiffness"], "drag", a["drag"], b["drag"])
    assert b["stiffness"]["tip"] > a["stiffness"]["tip"] and b["drag"] > a["drag"]
    assert a["stiffness"]["tip"] == B.STIFFNESS[1]


def test_repaint_takes_the_hairs_colour():
    from PIL import Image
    from polysmith.hair import split as SP
    tex = np.zeros((64, 64, 3), np.uint8)
    tex[:, :32] = (30, 15, 10)        # hair
    tex[:, 32:] = (200, 150, 120)     # painted skin-like
    UV = np.array([[0.05, 0.05], [0.45, 0.05], [0.05, 0.95], [0.55, 0.05], [0.95, 0.05], [0.55, 0.95]])
    F = np.array([[0, 1, 2], [3, 4, 5]])
    out, n = SP.repaint(Image.fromarray(tex), UV, F, np.array([1]), np.array([0, 1]))
    arr = np.asarray(out)
    print("texels repainted", n, "colour now", arr[20, 45].tolist())
    assert n > 100 and arr[20, 45].max() < 60


def test_limits():
    from polysmith.hair import likeness as LK, portrait as PO
    assert "portrait_bare_share_max" in LK.LIMITS
    import inspect
    assert "bare_share_against_portrait" in inspect.getsource(PO.outline)


def test_dark_shell():
    from PIL import Image
    from polysmith.hair import ringlets as RG
    c = Image.fromarray(np.full((32, 32, 3), 120, np.uint8))
    d = np.asarray(RG.dark_shell_colour(c))
    assert d.mean() < 0.5 * 120 + 2


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS", name)
            except Exception as e:
                fails += 1
                print("FAIL", name, type(e).__name__, e)
    sys.exit(1 if fails else 0)
