"""Phase 3's quick tests, on the real hair asset made from the test subject (local/head_subject.json): they read what the
hair stages made and check it; nothing is made here. Skipped when this computer has no hair asset yet.

    <Polysmith's python> -m pytest tests/test_phase3.py -q        (or: python tests/test_phase3.py)
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from polysmith import store  # noqa: E402
from polysmith.hair import common as C  # noqa: E402


def _asset():
    """The test subject's hair asset (local/head_subject.json's head); else the newest hair asset. Another subject's hair
    (curls, a braid) is not what these tests expect."""
    ids = [a for a in store.all_ids() if a.startswith("hair_")]
    if not ids:
        return None
    try:
        from polysmith.hair.steps import head_asset
        from polysmith.head.steps import subject
        want = f"hair_{head_asset(subject())}"
        if want in ids:
            return store.load(want)
    except (Exception, SystemExit):
        pass
    return store.load(sorted(ids, key=lambda a: store.load(a).get("created", ""))[-1])


def _stage(rec, op, need="model.glb"):
    for st in reversed(store.live_stages(rec)):
        if st["op"] == op and (store.stage_dir(rec, st) / need).is_file():
            return store.stage_dir(rec, st)
    return None


def test_flow_back_view_runs_down():
    """Long straight hair seen from behind runs up and down: most sure pixels lie within 25 degrees of vertical."""
    rec = _asset()
    d = rec and _stage(rec, "hair.flow", "back_flow.npz")
    if not d:
        return
    z = np.load(d / "back_flow.npz")
    m = z["mask"] & (z["coherence"] > 0.3)
    ang = np.abs(((z["angle"][m] % np.pi) - np.pi / 2))
    assert (ang < np.radians(25)).mean() > 0.6


def test_field_signed_down_and_away_from_parting():
    rec = _asset()
    d = rec and _stage(rec, "hair.field", C.STATE)
    if not d:
        return
    arr, meta = C.load_state(d)
    surf = arr["kind"] == 0
    assert (arr["V"][surf][:, 1] < 0).mean() > 0.9
    n = np.linalg.norm(arr["V"], axis=1)
    assert np.allclose(n[surf], 1, atol=1e-6)
    assert (np.abs(n - 1) < 1e-6).mean() > 0.999       # a field made before the neighbour fill may hold a stray point


def test_bones_file_is_skinned_and_weights_sum_to_one():
    from polysmith.geom.meshio import Glb
    rec = _asset()
    d = rec and _stage(rec, "hair.bones")
    if not d:
        return
    g = Glb.load(d / "model.glb")
    assert len(g.j["skins"]) == 1
    for mesh in g.j["meshes"]:
        for prim in mesh["primitives"]:
            w = g.accessor(prim["attributes"]["WEIGHTS_0"])
            assert np.allclose(w.sum(1), 1, atol=1e-4)
            j = g.accessor(prim["attributes"]["JOINTS_0"])
            assert j.max() < len(g.j["skins"][0]["joints"])
    assert (d / "hair_sway.json").is_file()


def test_cards_face_out():
    """Every strip's triangles are wound the way its normals face (so a two-sided material lights the front)."""
    rec = _asset()
    d = rec and _stage(rec, "hair.cards", C.STATE)
    if not d:
        return
    arr, _ = C.load_state(d)
    P, F, N = arr["cards_P"], arr["cards_F"], arr["cards_N"]
    n = int(arr["n_card_vertices"])
    Fc = F[(F < n).all(1)]
    geo = np.cross(P[Fc[:, 1]] - P[Fc[:, 0]], P[Fc[:, 2]] - P[Fc[:, 0]])
    assert ((geo * N[Fc[:, 0]]).sum(1) > 0).mean() > 0.99




def test_crown_lies_smooth():
    """Build 3b (L1, L2): the shell over the crown is a smooth sheet: within 25 mm of the scalp its faces turn less than
    the likeness limit from their neighbourhood at the 90th percentile."""
    rec = _asset()
    d = rec and _stage(rec, "hair.shell")
    if not d:
        return
    import json as _json
    from polysmith import ops_hair
    from polysmith.hair import likeness as L
    res = _json.loads((d / "run.json").read_text(encoding="utf-8")).get("result") or {}
    if "crown_sheet_vertices" not in res:
        return                                              # a shell from before build 3b
    sst, sd, arr, meta = ops_hair._split(rec)
    scP, _n, _Pt, _Fs = ops_hair._scalp(rec, arr)
    sh = [m for m in L._result_meshes(d / "model.glb") if m["name"] == "Hair"][0]
    cr = L.crumple(sh["P"], sh["F"], scP, meta["k"])
    assert cr["p90_deg"] <= L.LIMITS["crumple_p90_deg_max"], cr


def test_strips_within_width_limit():
    """Build 3b (L3): no strip wider than the tier's limit."""
    rec = _asset()
    d = rec and _stage(rec, "hair.cards")
    if not d:
        return
    import json as _json
    from polysmith.hair import cards as CD
    w = (_json.loads((d / "run.json").read_text(encoding="utf-8")).get("result") or {}).get("width_mm") or {}
    if "limit" not in w:
        return                                              # strips from before build 3b
    assert w["max"] <= CD.MAX_WIDTH_MM.get(rec.get("tier", "principal"), 18.0) + 0.05, w


def test_hair_holds():
    """Build 3c (C1): the newest hair.bones holds in the engine: no shell over the skull wound toward the head past the
    limit, no spring joint starting inside a collider, the crown moving less than the limit under a spring step. And a
    joint moved inside the head collider is caught."""
    rec = _asset()
    d = rec and _stage(rec, "hair.bones")
    if not d or not (d / "hair_sway.json").is_file():
        return
    import json as _json
    from polysmith import ops_hair
    from polysmith.hair import hold as HD
    from polysmith.head import template as tm
    sst, sd, arr, meta = ops_hair._split(rec)
    hst = C.head_fit_state(rec)
    t = tm.load(hst.get("template") or "ict")
    Pt = np.asarray(hst["P"], float)
    sw = _json.loads((d / "hair_sway.json").read_text(encoding="utf-8"))
    r = HD.measure(d / "model.glb", sw, t["F"][arr["scalp_faces"]], Pt, ops_hair._head_centre(rec), meta["k"])
    assert not r["fails"], r["fails"]
    bones = HD._load(d / "model.glb")["bones"]
    ch = HD._chains(bones, sw)[0]
    head = next(c for c in sw["colliders"] if c["name"] == "head")
    bones["heads"][ch["bones"][1]] = np.asarray(head["centre"], float)
    assert HD.in_colliders(bones, sw, meta["k"])


def test_portrait_hair_found_and_camera_fits():
    """Build 3c (C5, C6): the test subject's portrait gives a hair mask of a sensible size, colour statistics, and a
    camera fitted to the landmark pairs within 25 portrait pixels on average."""
    rec = _asset()
    if not rec:
        return
    from polysmith.hair import portrait as PO
    po = PO.load(rec)
    if po is None:
        return
    mask, info = PO.hair_mask(po["rgb"], po["pts2d"])
    assert 0.05 < mask.mean() < 0.6, info
    st = PO.stats(po["rgb"], mask)
    assert len(st["lab_mean"]) == 3 and st["pixels"] == int(mask.sum())
    cm = PO.camera(po["pts3d"], po["pts2d"])
    assert cm["error_px_mean"] < 25, cm["error_px_mean"]


def test_colour_transfer_moves_mean_keeps_detail():
    """Build 3c (C5): the transfer moves the mean to the target's and keeps the order of light and dark."""
    from polysmith.hair import portrait as PO
    rng = np.random.default_rng(1)
    rgb = np.clip(rng.normal(90, 20, (500, 3)), 0, 255)
    src = PO.stats(rgb.reshape(1, 500, 3), np.ones((1, 500), bool))
    dst = {"lab_mean": [40.0, 10.0, 20.0], "lab_std": src["lab_std"]}
    out = PO.transfer(rgb, src, dst)
    L = PO.lab(out)
    assert np.allclose(L.mean(0), dst["lab_mean"], atol=1.5)
    assert np.corrcoef(PO.lab(rgb)[:, 0], L[:, 0])[0, 1] > 0.99


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
