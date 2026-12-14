"""Build P, the head's lane: quick tests, each against a fixture in tests/fixtures/look/. Run: python tests/test_buildp_head.py

  rows          the teeth's rows are placed by the lips' line: a mouth that opened on a dark hole shows a row after, the
                upper row hidden at rest, coming down by no more than its limit as the jaw opens, and doing it twice changes nothing more
  shut lips     no viseme gives mouthClose more weight than jawOpen (it is jawOpen's counterpart, not a shape of its own)
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FIX = Path(__file__).parent / "fixtures" / "look"


def _mouth():
    from polysmith.head import landmarks as lmk
    f = np.load(FIX / "teeth_no_row_open_mouth.npz")
    P = f["P"].astype(float)
    none = np.zeros(0, np.int64)
    t = {"P": P, "parts": {"teeth_upper": f["upper"], "teeth_lower": f["lower"], "teeth": np.r_[f["upper"], f["lower"]],
                           "face": f["lips"], "gums_tongue": none, "mouth_socket": none}}
    vid = np.full(478, -1, np.int64)
    vid[lmk.LIPS_INNER] = f["ring"]
    shapes = {k[7:]: f[k].astype(float) for k in f.files if k.startswith("shape__")}
    return f, t, P, vid, shapes


def test_the_rows_are_placed_by_the_lips_line_and_an_open_mouth_then_shows_a_row():
    from polysmith.head import shapes as hs
    from polysmith.look import teeth
    f, t, P, vid, shapes = _mouth()
    mm = float(f["mm_per_unit"])
    only = {"jaw_open": {"jawOpen": 1.0}, "half_open": {"jawOpen": 0.5}}
    before = teeth.judge(P, shapes, f["upper"], f["lower"], f["ring"], mm, only, lips=f["lips"])
    assert any("no upper teeth show" in x for x in before["fails"]), before["fails"]
    P2, sh2, res = hs.rows_by_lips(t, P, shapes, vid, mm)
    assert res["done"] and res["jaw_open"]["upper_row_comes_down_mm"] <= hs.ROWS["most_teeth_mm"] + 1e-6, res
    after = teeth.judge(P2, sh2, f["upper"], f["lower"], f["ring"], mm, only, lips=f["lips"])
    assert not after["fails"], after["fails"]
    assert after["poses"]["jaw_open"]["upper_shows_share"] >= teeth.LIMITS["row_share"]
    assert after["poses"]["jaw_open"]["lower_shows_share"] > before["poses"]["jaw_open"]["lower_shows_share"]
    # at rest nothing comes down: a row that was hidden behind lips that do not quite seal stays hidden
    lips = f["lips"]
    assert np.allclose(P2[lips], P[lips]) and (P2[f["upper"], 1] >= P[f["upper"], 1] - 1e-12).all()
    assert (P2[f["lower"], 1] <= P[f["lower"], 1] + 1e-12).all()
    # the fixture's shut mouth showed slivers of its lower row in the slit between the lips: named before, gone after
    shut0 = teeth.judge(P, shapes, f["upper"], f["lower"], f["ring"], mm, {"rest": {}}, lips=lips)
    assert any("white line in a shut mouth" in x for x in shut0["fails"]), shut0
    shut1 = teeth.judge(P2, sh2, f["upper"], f["lower"], f["ring"], mm, {"rest": {}}, lips=lips)
    assert not shut1["fails"], shut1["fails"]
    rest = teeth.row(P2, f["upper"], f["lower"], f["ring"], mm, "rest", {"open_mm": -1.0}, lips=lips)
    assert rest["upper_edge_under_lip_most_mm"] <= -hs.ROWS["hidden_mm"] + 0.05, rest
    assert rest["lower_edge_over_lip_most_mm"] <= -hs.ROWS["hidden_mm"] + 0.05, rest
    # a row that hung under the lip at rest (a white line in a shut mouth) is raised out of sight
    low = P.copy()
    low[f["upper"], 1] -= 3.0 / mm
    P4, _, res4 = hs.rows_by_lips(t, low, shapes, vid, mm)
    assert res4["upper_row_at_rest"]["raised_mm"] > 2.0
    assert teeth.row(P4, f["upper"], f["lower"], f["ring"], mm, "rest", {"open_mm": -1.0}, lips=lips)["upper_edge_under_lip_most_mm"] <= -0.25
    # the lips' skin far from the mouth is where the shape had it
    far = lips[np.linalg.norm(P[lips] - P[f["ring"]].mean(0), axis=1) * mm > 40.0]
    assert len(far) and np.allclose(sh2["jawOpen"][far], shapes["jawOpen"][far])
    # twice is once
    P3, sh3, res3 = hs.rows_by_lips(t, P2, sh2, vid, mm)
    assert res3["upper_row_at_rest"]["raised_mm"] == 0 and res3["lower_row_at_rest"]["lowered_mm"] == 0 and np.allclose(P3, P2)
    assert np.abs(sh3["jawOpen"] - sh2["jawOpen"]).max() * mm < 0.2, np.abs(sh3["jawOpen"] - sh2["jawOpen"]).max() * mm


def test_mouth_close_stays_jaw_opens_counterpart():
    from polysmith.head import shapes as hs
    f, t, P, vid, shapes = _mouth()
    mm = float(f["mm_per_unit"])
    shut = -shapes["jawOpen"] * 0.9                          # a counterpart that brings the lips back over the open jaw
    sh = {**shapes, "mouthClose": shut}
    _, sh2, _ = hs.rows_by_lips(t, P, sh, vid, mm)
    assert np.allclose(sh2["jawOpen"] + sh2["mouthClose"], sh["jawOpen"] + sh["mouthClose"])
    for name, mix in hs.VISEMES.items():
        assert mix.get("mouthClose", 0.0) <= mix.get("jawOpen", 0.0) + 1e-9, name


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from _quick import run
    sys.exit(run(globals()))
