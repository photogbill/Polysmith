"""Build R, block R3 (the body, its shoulders and hands), quick tests. Run: python tests/test_buildr_body.py

The body lane's R0 numbers set on the known-bad files and stills of the first full finish run (2026-12-12), each of
which must fail by name, and the mends (polysmith/body/mend.py) that must make them pass. Fixtures (tests/fixtures/look/,
none showing a whole portrait or naming a subject):

  body_r3_shoulders.npz            the joined figure's body from 1.20 to 1.46 m up (the join's yoke, the cut under it,
                                   the holes at the chest and armpits) and the head's lowest part, as it was delivered
  body_r3_hips_ungrounded.json     the squat and the sit as the Body set drew them (the legs turned, the hips left hung)
  hands_white_palm.png             (the R0 session's crop) the palm drawn with white unpainted patches

  collar      the old yoke's rim stands off the body (fails R0.8 overhang); laid by mend.lay_collar it passes
  torn        the old body's open edges can be seen (fails R0.8 torn edges); after lay_collar and close_holes they cannot
  hips        the ungrounded squat and sit fail R0.8 (the hips do not drop, the feet lift); grounded they pass
  hands       the white palm fails R0.6 on the still (near-white patch)
  unpainted   a hand picture with white patches fails hands_texels-style counting; filled it passes (numbers only)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

FX = ROOT / "tests" / "fixtures" / "look"


def _shoulders():
    z = np.load(FX / "body_r3_shoulders.npz")
    mats = [{"name": str(n), "pbrMetallicRoughness": {"roughnessFactor": float(r)}} for n, r in zip(z["names"], z["rough"])]
    B = {"P": z["P"].astype(float), "F": z["F"].astype(np.int64), "UV": z["UV"].astype(float), "fm": z["fm"].astype(int),
         "N": np.zeros((len(z["P"]), 3)), "J": np.zeros((len(z["P"]), 4), int), "W": np.tile([1.0, 0, 0, 0], (len(z["P"]), 1))}
    return B, mats, z["neck"].astype(float), (z["head_P"].astype(float), z["head_F"].astype(np.int64))


def _seen_above(te, y=1.23):
    """The fixture is a band cut out of the body: its own cut at the bottom is not a tear."""
    return sum(r["seen_m"] for r in te["loops"] if r.get("y_m") and r["y_m"][0] > y)


def test_collar_and_torn():
    from polysmith.body import look_body as lb, mend
    B, mats, neck, head = _shoulders()
    c0 = lb.collar(B["P"], B["F"], B["fm"], mats, neck, UV=B["UV"])
    assert c0["fails"] and "stands off" in c0["fails"][0], c0
    t0 = lb.torn_edges(B["P"], B["F"], [head], head_floor_y=float(head[0][:, 1].min()))
    seen0 = _seen_above(t0)
    assert seen0 > lb.TORN_LIMIT_M, t0["loops"]
    cf = lb.find_collar(B["P"], B["F"], neck)
    r = mend.lay_collar(B, cf, mats, print)
    cf2 = r.pop("_collar_f")
    mend.close_holes(B, float(head[0][:, 1].min()), cf2, print)
    c1 = lb.collar(B["P"], B["F"], B["fm"], mats, neck, UV=B["UV"])
    # (the fixture is the delivered file, whose hair beside the collar had its own shine; body.mend runs before
    # body.roughness, so only the rim and the flat colour are judged here)
    assert not [f for f in c1["fails"] if "stands off" in f or "flat colour" in f], c1
    t1 = lb.torn_edges(B["P"], B["F"], [head], head_floor_y=float(head[0][:, 1].min()))
    seen1 = _seen_above(t1)
    assert seen1 <= lb.TORN_LIMIT_M, t1["loops"]
    print(f"collar: rim {c0['rim_standoff_mm']} -> {c1['rim_standoff_mm']}; torn edges seen {seen0:.2f} -> {seen1:.3f} m")


def test_hips():
    from polysmith.body import look_body as lb
    d = json.loads((FX / "body_r3_hips_ungrounded.json").read_text(encoding="utf-8"))
    conv = lambda x: {k: np.asarray(v, float) for k, v in x.items()}  # noqa: E731
    B = lambda s: s if s in d["rest"] else None  # noqa: E731
    r = lb.hips_drop(conv(d["rest"]), {p: conv(d[p]) for p in ("deep_squat", "sit")}, B)
    assert any("deep squat: the hips drop" in f for f in r["fails"]) and any("sit: the feet" in f for f in r["fails"]), r
    # the same poses with the hips brought down so the lowest foot is on the floor (what lb.ground does)
    grounded = {}
    for p in ("deep_squat", "sit"):
        j = conv(d[p])
        lift = min(j[k][1] for k in ("LeftFoot", "RightFoot", "LeftToeBase", "RightToeBase")) - \
            min(conv(d["rest"])[k][1] for k in ("LeftFoot", "RightFoot", "LeftToeBase", "RightToeBase"))
        grounded[p] = {k: v - [0, lift, 0] for k, v in j.items()}
    r2 = lb.hips_drop(conv(d["rest"]), grounded, B)
    assert not r2["fails"], r2
    print(f"hips: {r['deep_squat']}, {r['sit']} -> {r2['deep_squat']}, {r2['sit']}")


def test_hands_still():
    from polysmith.body import look_body as lb
    p = FX / "hands_white_palm.png"
    if not p.is_file():
        print("hands: the R0 session's crop is not here; skipped")
        return
    import shutil
    import tempfile
    tmp = Path(tempfile.mkdtemp()) / "spread_left_palm.png"
    shutil.copy(p, tmp)
    r = lb.hands_stills([tmp])
    assert r["fails"] and "near white" in r["fails"][0], r
    print("hands:", r["fails"][0])


def test_unpainted_rule():
    from polysmith.body import look_body as lb
    skin = np.array([[200, 140, 110]] * 90 + [[235, 232, 228]] * 10, float)
    assert lb.unpainted(skin).mean() == 0.1
    assert lb.unpainted(np.array([[200, 140, 110]] * 100, float)).mean() == 0.0
    print("unpainted: a 10% white patch counted 10%; painted skin 0%")


if __name__ == "__main__":
    for fn in (test_collar_and_torn, test_hips, test_hands_still, test_unpainted_rule):
        fn()
    print("test_buildr_body: all passed")
