"""Build F, block A (the head's faults), quick tests: numpy only, no engine. Run: python tests/test_buildf_head.py

  eyes_made      a made eye (a ball behind two lids): the opening, the white above the iris and the gaze come out as
                 built; a stare, a lid lower on one side and a splayed gaze each fail by name
  eyes_template  on the template head itself: the right eye's iris as the export draws it is found 10 degrees outward
                 of its shell's front (the kit's own layout); `converge` makes both drawn irises look at one point
                 (each about 1.2 degrees in, the two about 2.4 apart) and the measure then passes on the gaze
  torn           a made relief cut by a hard ragged mask round a brow fails `torn_relief`; the same feathered passes
  real           (only where this computer has the first subject, local/head_subject.json) the newest head's file is
                 measured and its numbers printed
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402


def _sphere_mesh(c, r, n=48):
    th = np.linspace(0, np.pi, n)
    ph = np.linspace(0, 2 * np.pi, 2 * n, endpoint=False)
    T, Ph = np.meshgrid(th, ph, indexing="ij")
    P = np.c_[(np.sin(T) * np.cos(Ph)).ravel(), np.cos(T).ravel(), (np.sin(T) * np.sin(Ph)).ravel()] * r + c
    F = []
    m = 2 * n
    for i in range(n - 1):
        for j in range(m):
            a, b, cc, d = i * m + j, i * m + (j + 1) % m, (i + 1) * m + j, (i + 1) * m + (j + 1) % m
            F += [[a, cc, b], [b, cc, d]]
    return P, np.asarray(F)


def _made_eye(upper_y, lower_y, r=0.012):
    """A ball at the origin, lids as two sheets just in front of it: everything above upper_y and below lower_y is
    covered. Head frame: +X its left, +Y up, +Z forward; 63 mm between the eyes (one unit a metre)."""
    from polysmith.head import eyes_match as em
    Pe, Fe = _sphere_mesh(np.zeros(3), r)
    z = r * 1.05
    big = 0.05
    Pl = np.array([[-big, upper_y, z], [big, upper_y, z], [big, big, z], [-big, big, z],
                   [-big, -big, z], [big, -big, z], [big, lower_y, z], [-big, lower_y, z]])
    Fl = np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]])
    P = np.r_[Pe, Pl]
    F = np.r_[Fe, Fl + len(Pe)]
    is_eye = np.r_[np.ones(len(Fe), bool), np.zeros(len(Fl), bool)]
    fr = em.head_frame(np.array([0.0315, 0, 0]), np.array([-0.0315, 0, 0]), np.array([0, -0.07, 0.02]))
    return P, F, is_eye, fr, r


def test_eyes_made():
    from polysmith.head import eyes_match as em
    theta = math.asin(0.42)
    r = 0.012
    iris_top = r * math.sin(theta)            # the iris disc's top, in front view (looking straight)
    # a resting eye: the upper lid 15% of the iris's height over its top, the lower lid just at its bottom
    ih = 2 * iris_top
    P, F, is_eye, fr, r = _made_eye(iris_top - 0.15 * ih, -iris_top)
    a = em.analyse_eye(P, F, is_eye, np.zeros(3), r, np.array([0, 0, 1.0]), theta, fr, size=400)
    assert a["white_above_mm"] <= 0.2, a
    assert abs(a["upper_over_iris"] - 0.15) < 0.03, a
    assert abs(a["opening"] - 0.85) < 0.04, a
    # a stare: the upper lid 1.5 mm over the iris's top
    P2, F2, ie2, fr, r = _made_eye(iris_top + 0.0015, -iris_top)
    b = em.analyse_eye(P2, F2, ie2, np.zeros(3), r, np.array([0, 0, 1.0]), theta, fr, size=400)
    assert abs(b["white_above_mm"] - 1.5) < 0.25, b
    # judged: the stare fails on its white; a lid lower on one eye fails on the openings; a splayed gaze fails
    for e, f in ((a, [0, 0, 1.0]), (b, [0, 0, 1.0])):
        e["gaze"] = em.gaze_angles(np.asarray(f), fr)
    m = {"L": dict(a), "R": dict(b), "gaze_apart_deg": 0.0}
    assert any("white above the R iris" in x for x in em.judge(m)), em.judge(m)
    P3, F3, ie3, fr, r = _made_eye(iris_top - 0.40 * ih, -iris_top)
    c = em.analyse_eye(P3, F3, ie3, np.zeros(3), r, np.array([0, 0, 1.0]), theta, fr, size=400)
    c["gaze"] = em.gaze_angles(np.array([0, 0, 1.0]), fr)
    m = {"L": dict(a), "R": c, "gaze_apart_deg": 0.0}
    assert any("openings differ" in x for x in em.judge(m)), em.judge(m)
    turned = np.array([math.sin(math.radians(5)), 0, math.cos(math.radians(5))])
    a2 = dict(a)
    a2["gaze"] = em.gaze_angles(turned, fr)
    m = {"L": a2, "R": dict(a), "gaze_apart_deg": 5.0}
    fails = em.judge(m)
    assert any("degrees apart" in x for x in fails) and any("off straight" in x for x in fails), fails


def test_eyes_template():
    from polysmith.head import eyes_match as em, template as tm
    try:
        t = tm.load("ict")
    except Exception as e:  # noqa: BLE001 - a computer without the fetched template skips this one
        print(f"  (skipped: the template is not fetched here: {e})")
        return
    P = np.asarray(t["P"], float)
    ax, fr, _th, _tm = em._state_parts(t, P, 0.42)
    d = em.drawn_state(t, P, 0.42, fr)
    yaw_R = em.gaze_angles(d["R"]["fwd"], fr)["yaw_deg"]
    yaw_L = em.gaze_angles(d["L"]["fwd"], fr)["yaw_deg"]
    assert abs(yaw_L) < 1.0, yaw_L
    assert yaw_R < -6.0, yaw_R          # the kit's right inner ball: its painted iris lies outward
    P2, _s, info = em.converge(t, P, None, 0.42)
    m = em.measure_state(t, P2, 0.42)
    assert abs(m["gaze_apart_deg"] - 2.4) < 0.6, (m["gaze_apart_deg"], info)
    for s in ("L", "R"):
        assert m[s]["gaze"]["off_straight_deg"] < 2.0, m[s]["gaze"]
    assert not any("degrees" in x for x in m["fails"]), m["fails"]


def test_torn():
    """The ridge itself: a height field cut by a ragged hard mask gives sharp normal steps along the cut; feathered it
    gives none. (On the sheet the same count is taken on rings round each brow: `torn_relief`.)"""
    from scipy.ndimage import gaussian_filter
    from polysmith.head import leftovers as lo
    rng = np.random.default_rng(5)
    H = W = 256
    h = gaussian_filter(rng.normal(0, 1, (H, W)), 2.0) * 0.6 + 0.8     # relief with an offset, as a target's has
    yy, xx = np.mgrid[0:H, 0:W]
    ang = np.arctan2(yy - 128, xx - 128)
    rad = 60 + 8 * np.sign(np.sin(ang * 23))                             # a ragged brow outline
    hard = (np.hypot(yy - 128, xx - 128) > rad).astype(float)
    have = np.ones((H, W), bool)
    soft = lo.feather_mask(hard, have, 4.0)

    def steps(m):
        z = h * m
        gy, gx = np.gradient(z)
        n = np.dstack([-gx * 4, -gy * 4, np.ones_like(z)])
        n /= np.linalg.norm(n, axis=2, keepdims=True)
        c = (n[:, 1:] * n[:, :-1]).sum(2)
        return float((c < math.cos(math.radians(lo.TORN_TILT_STEP_DEG))).mean() * 100)
    assert steps(hard) > lo.TORN_PER_100 * 0.5, steps(hard)
    assert steps(soft) < steps(hard) * 0.25, (steps(soft), steps(hard))


def test_real():
    p = ROOT / "local" / "head_subject.json"
    if not p.is_file():
        print("  (skipped: no first subject on this computer)")
        return
    from polysmith import store
    from polysmith.head import eyes_match as em
    name = json.loads(p.read_text(encoding="utf-8"))["name"]
    try:
        rec = store.load(name)
    except Exception:  # noqa: BLE001
        print("  (skipped: the first subject's asset is not here)")
        return
    st = next((s for s in reversed(store.live_stages(rec)) if s["op"] in ("head.lod", "head.shapes")), None)
    if st is None:
        print("  (skipped: no head yet)")
        return
    m = em.measure_glb(store.stage_dir(rec, st) / "model.glb")
    print("  newest head:", store.stage_dir(rec, st).name, "eyes:", "clean" if m["clean"] else m["fails"])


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
