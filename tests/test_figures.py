"""Build G3: two fixed figures the gate's proportion measure must judge the same way every time.

  known good   MakeHuman's own base body (CC0, templates/makehuman/files/mpfb2/3dobjs/base.obj), whole: it must pass
  made wrong   the same figure with its head lifted 5 cm (a long neck): it must fail, by name, on its proportions
               (the chin over the shoulder tops, or the crown over the body's own height)

numpy only (no Blender, no engine). Run: python -m pytest tests/test_figures.py   (or python tests/test_figures.py)
The bare patch of scalp the review names as a second wrong figure belongs to the hair's set (its `scalp showing`
measure) and is not here.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

BASE = ROOT / "templates" / "makehuman" / "files" / "mpfb2" / "3dobjs" / "base.obj"


def _figure(lift_m: float = 0.0) -> dict | None:
    if not BASE.is_file():
        return None
    from polysmith.head.template_mh import read_obj
    v, _, tri, _, grp = read_obj(BASE)
    v = v * 0.1                                                     # decimetres to metres
    v[:, 1] -= v[tri[grp == "body"]].reshape(-1, 3)[:, 1].min()     # feet on the floor

    def centre(g):
        ids = np.unique(tri[grp == g])
        return v[ids].mean(0) if len(ids) else None

    body_ids = np.unique(tri[grp == "body"])
    B = v[body_ids]
    loc = -np.ones(len(v), np.int64)
    loc[body_ids] = np.arange(len(body_ids))
    BF = loc[tri[grp == "body"]]
    neck, head = centre("joint-neck"), centre("joint-head")
    eyes = [centre("helper-l-eye"), centre("helper-r-eye")]
    arms = [centre("joint-l-shoulder"), centre("joint-r-shoulder")]
    if any(x is None for x in [neck, head, *eyes, *arms]):
        return None
    from polysmith.body import proportions as pr
    collar = pr.shoulder_tops(B, arms) + 0.01          # the neck's foot: just over the shoulder tops
    on_head = B[:, 1] > collar - 0.01
    H = B[on_head].copy()
    H[:, 1] += lift_m
    eyes = [e + np.array([0, lift_m, 0]) for e in eyes]
    crown_own = float(B[:, 1].max())
    return {"body_P": B, "body_F": BF, "head_P": H, "eyes": eyes, "arms": arms,
            "collar_y": collar + (lift_m if lift_m else 0.0), "own_crown_y": crown_own}


def test_known_good_figure_passes():
    from polysmith.body import proportions as pr
    fig = _figure()
    if fig is None:
        print("SKIP: MakeHuman's base mesh is not fetched (fetch.bat)")
        return
    m = pr.measure(fig)
    assert not m["fails"], f"the known-good figure failed: {m['fails']} ({m['shares']})"


def test_long_neck_fails_by_name():
    from polysmith.body import proportions as pr
    fig = _figure(lift_m=0.05)
    if fig is None:
        print("SKIP: MakeHuman's base mesh is not fetched (fetch.bat)")
        return
    m = pr.measure(fig)
    assert any(("chin above the shoulder tops" in f) or ("crown against" in f) for f in m["fails"]), \
        f"a 5 cm longer neck passed: {m['shares']}"


if __name__ == "__main__":
    for fn in (test_known_good_figure_passes, test_long_neck_fails_by_name):
        try:
            fn()
            print(f"PASS {fn.__name__}")
        except AssertionError as e:
            print(f"FAIL {fn.__name__}: {e}")
            sys.exit(1)
