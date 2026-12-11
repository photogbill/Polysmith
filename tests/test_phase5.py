"""Phase 5's quick tests (the object lane), numpy only: no Blender, no engine, no ComfyUI. On a real model RPG_Forge
made, named in local\\test_things.json (git-ignored):

    {"chair": "<a forge model .glb with its .prov.json beside it>"}

Run:  local\\venv\\Scripts\\python.exe tests\\test_phase5.py      (things_test.bat runs them first; pytest also works)

What the Blender and engine steps do (tidy, retopology, Blender's levels, the gate) is things_test.bat's part.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
try:
    import pytest
except ImportError:                                            # run as a plain script: a small stand-in for skip
    class _Skip(Exception):
        pass

    class pytest:  # noqa: N801
        Skip = _Skip

        @staticmethod
        def skip(msg):
            raise _Skip(msg)

        @staticmethod
        def fixture(**_kw):
            return lambda f: f
CFG = ROOT / "local" / "test_things.json"
WHO = "phase 5 test"


def _cfg() -> dict:
    if not CFG.is_file():
        pytest.skip(f"no {CFG} naming a forge model to test on")
    return json.loads(CFG.read_text(encoding="utf-8"))


def _copy_chair(d: Path) -> Path:
    c = _cfg()
    src = Path(c["chair"])
    if not src.is_file():
        pytest.skip(f"the test model {src} is not on this computer")
    shutil.copyfile(src, d / src.name)
    prov = src.with_suffix(".prov.json")
    if prov.is_file():
        shutil.copyfile(prov, d / prov.name)
    return d / src.name


@pytest.fixture(scope="module")
def chair(tmp_path_factory):
    return _copy_chair(tmp_path_factory.mktemp("forge_model"))   # a copy: the forge's own folder is never touched


def call(op, inp, inline=True):
    from polysmith import ops
    ans = ops.handle({"op": op, "input": inp, "who": WHO}, inline=inline)
    assert ans.get("status") == "done", ans
    return ans["result"]


def test_operations_registered():
    from polysmith import ops
    names = {o["op"] for o in ops.search("")["operations"]}
    for n in ("mesh.mend", "mesh.uv", "mesh.bake", "mesh.texture_up", "mesh.lod", "mesh.collision", "mesh.retopo",
              "asset.export", "forge.take", "forge.finish", "forge.handoff", "recipe.run", "generate.model",
              "mark.parts", "mesh.split_part", "mesh.articulate", "mesh.straighten", "mesh.delight", "mesh.repaint"):
        assert n in names, n


def test_the_chain(chair):
    from polysmith import store
    from polysmith.geom import bake
    from polysmith.geom.surface import Surface
    r = call("forge.take", {"file": str(chair), "test_only": False, "name": "thing_chair_quick"})
    aid = r["asset"]
    assert r["real_size_m"].get("height"), r
    assert "rpg_forge" in r["tools_from_the_forge"]
    call("mesh.mend", {"asset": aid})
    before = Surface.load(store.current_model(store.load(aid)))
    u = call("mesh.uv", {"asset": aid})
    assert u["uv"]["charts"] > 0 and "baseColorTexture" in u["uv"]["maps"]
    after = Surface.load(store.current_model(store.load(aid)))
    assert len(after.F) == len(before.F)
    assert bake.charts_of(after.UV, after.F) <= bake.charts_of(before.UV, before.F) + 5
    lv = call("mesh.lod", {"asset": aid})
    assert len(lv["levels"]) == 3 and lv["levels"][1]["triangles"] < lv["levels"][0]["triangles"]
    assert all(x.get("silhouette_worst", 1) > 0.85 for x in lv["levels"][1:])
    c = call("mesh.collision", {"asset": aid, "shape": "box"})
    assert c["chose"] == "box" and c["shapes"][0]["type"] == "box"
    rec = store.load(aid)
    d = store.stage_dir(rec, store.current_stage(rec))
    assert (d / "lods.json").is_file() and (d / "collision.glb").is_file(), "levels carried, collision written"
    from polysmith.ops_things import extras_of
    assert len(extras_of(d)["lods"]) == 2, "two levels below the model itself (named tier)"
    # export: refused until the gate passes
    from polysmith import ops
    ans = ops.handle({"op": "asset.export", "input": {"asset": aid}, "who": WHO}, inline=True)
    assert ans["status"] == "error" and "gate" in ans["message"]


def test_split_and_joint(chair):
    from polysmith import store
    r = call("forge.take", {"file": str(chair), "test_only": True, "name": "thing_split_quick"})
    aid = r["asset"]
    from polysmith.geom.meshio import Glb
    lo, hi = Glb.load(store.current_model(store.load(aid))).bounds()
    mid = ((lo + hi) / 2).tolist()
    s = call("mesh.split_part", {"asset": aid, "plane": {"point": mid, "normal": [0, 1, 0]}, "name": "top"})
    assert s["triangles"]["part"] > 0 and s["triangles"]["body"] > 0
    g = Glb.load(store.current_model(store.load(aid)))
    names = [n.get("name") for n in g.j["nodes"]]
    assert "top" in names and "socket_top" in names
    a = call("mesh.articulate", {"asset": aid, "part": "top", "joint": "hinge", "range": [0, 90], "axis": [1, 0, 0]})
    assert a["joint"]["joint"] == "hinge"
    g = Glb.load(store.current_model(store.load(aid)))
    top = next(n for n in g.j["nodes"] if n.get("name") == "top")
    assert top["extras"]["polysmith_joint"]["range"] == [0.0, 90.0]


def test_straighten_a_leaning_model(chair):
    from polysmith.geom.meshio import Glb, place
    tilted = chair.with_name("thing_leaning.glb")
    a = np.radians(13) / 2
    place(chair, tilted, size={"height": 0.8}, rotation=[float(np.sin(a)), 0.0, 0.0, float(np.cos(a))])
    r = call("asset.new", {"file": str(tilted), "name": "thing_leaning_quick", "size": {"height": 0.8}, "test_only": True})
    aid = r["asset"]
    from polysmith.geom import checks
    from polysmith import store
    before = checks.check_level(Glb.load(store.current_model(store.load(aid))).mesh(), checks.settings())
    assert not before["ok"], before["line"]
    st = call("mesh.straighten", {"asset": aid})
    assert st["now_deg"] < 2.0, st
    assert abs(st["size_m"]["height"] - 0.8) < 0.01, st


def test_views_bake_back_and_refuse_a_reframed_view(chair):
    from PIL import Image
    from polysmith.geom import bake, views
    from polysmith.geom.surface import Surface, write
    S0 = Surface.load(chair)
    r = bake.new_uvs(S0, "named")                                  # one sheet first, as mesh.uv leaves it
    one = chair.with_name("thing_one_sheet.glb")
    write(one, [dict(r["mesh"], name="m")], r["maps"], r["factors"])
    S = Surface.load(one)
    V = views.albedo_views(S, size=512)
    pics = [v["picture"] for v in V]
    pics[1] = pics[1].transform(pics[1].size, Image.AFFINE, (1, 0, 40, 0, 1, 0), fillcolor=views.GROUND)
    out = views.bake_back(S, V, pics)
    used = {x["view"]: x["used"] for x in out["views"]}
    assert used["back"] is False and used["front"] is True, out["views"]
    a = np.asarray(S.maps()[0]["baseColorTexture"].convert("RGB"), np.float32)
    b = np.asarray(out["picture"].convert("RGB"), np.float32)
    fa, _ = bake.texel_map(S.UV, S.F, a.shape[0])
    assert float(np.abs(a - b)[fa >= 0].mean()) < 2.0, "the views as drawn bake back to the same colour"


def test_collision_shapes_hold_the_model():
    from polysmith.geom import collision
    rng = np.random.default_rng(0)
    corners = np.array([[x, y, z] for x in (-0.2, 0.2) for y in (0, 0.9) for z in (-0.1, 0.1)])
    P = np.concatenate([corners, rng.uniform([-0.2, 0, -0.1], [0.2, 0.9, 0.1], (500, 3))])   # a box, a little worn
    from scipy.spatial import ConvexHull
    F = ConvexHull(P).simplices
    r = collision.fit(P, F, "prop", "named")
    assert r["chose"] == "box", r["candidates"]
    Pm, Fm = collision.mesh_of(r["shapes"][0])
    assert (Pm.min(0) <= P.min(0) + 1e-6).all() and (Pm.max(0) >= P.max(0) - 1e-6).all()


def test_no_names_in_the_new_files():
    words = []
    cw = ROOT / "local" / "commit_words.txt"
    if cw.is_file():
        words = [w.strip().lower() for w in cw.read_text(encoding="utf-8").splitlines() if w.strip() and not w.startswith("#")]
    files = [ROOT / "polysmith" / f for f in ("ops_things.py", "things_more.py")] + \
        [ROOT / "polysmith" / "geom" / f for f in ("surface.py", "bake.py", "lod.py", "collision.py", "mend.py")] + \
        [ROOT / "blender" / f for f in ("retopo.py", "lod.py")]
    for f in files:
        t = f.read_text(encoding="utf-8").lower()
        for w in words:
            assert w not in t, f"{f.name} carries a word from local\\commit_words.txt"


if __name__ == "__main__":
    from polysmith import paths
    paths.apply_env()
    tmp = Path(tempfile.mkdtemp(prefix="polysmith_p5_", dir=str(paths.ensure(paths.local() / "tmp"))))
    bad = 0
    for name, fn in [(k, v) for k, v in dict(globals()).items() if k.startswith("test_") and callable(v)]:
        try:
            if "chair" in fn.__code__.co_varnames[:fn.__code__.co_argcount]:
                fn(_copy_chair(tmp))
            else:
                fn()
            print(f"PASS  {name}")
        except Exception as e:  # noqa: BLE001
            if type(e).__name__ in ("_Skip", "Skipped"):
                print(f"SKIP  {name}: {e}")
                continue
            bad += 1
            print(f"FAIL  {name}: {type(e).__name__}: {e}")
    print("All passed." if not bad else f"{bad} failed.")
    sys.exit(1 if bad else 0)
