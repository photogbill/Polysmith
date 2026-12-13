"""Phase 4's quick tests, on the real subject named in local/head_subject.json (its rigged body) and the real templates.
numpy only (no Blender, no engine). Run: python -m pytest tests/test_phase4.py   (or python tests/test_phase4.py)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from polysmith import paths  # noqa: E402


def _body():
    """The subject's body (local/head_subject.json), or POLYSMITH_TEST_BODY when set."""
    import os
    if os.environ.get("POLYSMITH_TEST_BODY"):
        return Path(os.environ["POLYSMITH_TEST_BODY"])
    p = paths.local() / "head_subject.json"
    if not p.is_file():
        return None
    b = Path(json.loads(p.read_text(encoding="utf-8")).get("body") or "")
    try:
        return b if b.is_file() else None
    except OSError:
        return None


def test_hand_template():
    from polysmith.hands import template as ht
    if not ht.files_present()["all"]:
        return
    for side in "LR":
        t = ht.load(side)
        assert t["open_loops"] == 1                      # one opening: the forearm stub
        assert len(t["wrist_loop"]) >= 12
        assert np.allclose(t["W"].sum(1), 1)
        assert {"Hand", "Thumb1", "Index3", "Pinky3"} <= set(t["bones"])


def test_graft_and_poses():
    from polysmith.body import checks, glbedit
    from polysmith.body.skinned import Skinned
    from polysmith.hands import graft as hg
    b = _body()
    if b is None:
        return
    s = Skinned.load(b)
    r = hg.graft(s)
    for side in "LR":
        rep = r["report"]["sides"][side]
        assert rep["knuckle_fit_rms_m"] < 0.015
        assert rep["hand_triangles"] > 2500
    td = paths.ensure(paths.local() / "tmp" / "test_phase4")     # written over each run; nothing is deleted
    mats = s.g.j["materials"] + [{"name": "Hands", "pbrMetallicRoughness": {"baseColorTexture": {"index": -1,
                                                                                         "image": r["hand_sheet"]}}}]
    out = td / "grafted.glb"
    glbedit.write(b, out, r["prims"], materials=mats)
    g = Skinned.load(out)
    assert len(g.clips()) == len(s.clips()) and len(g.joints) == len(s.joints)
    for pose in ("fist", "point", "spread"):
        c = checks.hand_checks(g, pose)
        assert not c["fails"], c["fails"]


def test_dembones_if_built():
    from polysmith.body import dembones as db
    if not db.available()["ok"]:
        return
    n, r = 30, 12
    ys = np.linspace(-1, 1, n)
    th = np.linspace(0, 2 * np.pi, r, endpoint=False)
    P = np.array([[0.2 * np.cos(t), y, 0.2 * np.sin(t)] for y in ys for t in th])
    F = []
    for i in range(n - 1):
        for j in range(r):
            a, c = i * r + j, i * r + (j + 1) % r
            F += [(a, c, c + r), (a, c + r, a + r)]
    w1 = np.clip((P[:, 1] + 0.3) / 0.6, 0, 1)
    fr = []
    for k in range(16):
        g = np.radians(90 * k / 15)
        R = np.array([[1, 0, 0], [0, np.cos(g), -np.sin(g)], [0, np.sin(g), np.cos(g)]])
        fr.append((1 - w1)[:, None] * P + w1[:, None] * (P @ R.T))
    res = db.decompose(P, np.asarray(fr), np.asarray(F), bones=3, iters=20)
    assert res["rmse"] < 0.01


if __name__ == "__main__":
    for f in (test_hand_template, test_graft_and_poses, test_dembones_if_built):
        f()
        print("pass", f.__name__)
