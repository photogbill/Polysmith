"""Build F, block E on the processor: the engine kit cannot be run here (no engine), so this checks the kit against
what Polysmith writes. Every picture key the person script asks for is one skin.pack can pack; every shader parameter
the scripts set is a uniform of that shader; every script the person script loads is in the kit; the track keys the
player reads are the ones perform writes; and a packed head (when one exists in work\\) names its pictures where the
kit looks. The kit's drawing is judged by finish_test.bat (the kit's own test project and the Skin set)."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
KIT = ROOT / "polysmith" / "export_kits" / "godot"


def _src(name):
    return (KIT / name).read_text(encoding="utf-8")


def _uniforms(shader):
    return set(re.findall(r"^uniform\s+\w+\s+(\w+)", (KIT / "shaders" / shader).read_text(encoding="utf-8"), re.M))


def test_pictures():
    from polysmith.ops_skin_layers import KIT_PICTURES
    packable = {n[5:-4] for n in KIT_PICTURES}
    src = _src("polysmith_person.gd")
    asked = set(re.findall(r'"(pores_tile|pores_mask|wrinkles_a|wrinkles_b|states_a|states_b|bare|thin_measured|makeup)"', src))
    missing = asked - packable
    assert not missing, f"the kit asks for pictures skin.pack never packs: {sorted(missing)}"
    print("pictures: the kit asks for", sorted(asked), "all packable")


def test_shader_parameters():
    src = _src("polysmith_person.gd")
    blocks = {"polysmith_skin.gdshader": "sm", "polysmith_iris.gdshader": "im", "polysmith_hair.gdshader": "hm",
              "polysmith_hair_shadow.gdshader": "twin_mat"}          # build P: the strips' shadow twin
    bad = []
    for shader, var in blocks.items():
        u = _uniforms(shader)
        for p in re.findall(var + r'\.set_shader_parameter\("(\w+)"', src):
            if p not in u:
                bad.append((shader, p))
    u = _uniforms("polysmith_skin.gdshader")
    for p in re.findall(r'set_shader_parameter\((\w+|"\w+")', src):
        p = p.strip('"')
        if p in ("key", "state_name"):
            continue
    for s in ["flush", "pallor", "sweat", "tears", "grime", "bruise", "sun", "makeup", "wrinkle_w_a", "wrinkle_w_b"]:
        if s not in u:
            bad.append(("polysmith_skin.gdshader", s))
    for key in ["pores_tile", "pores_mask", "wrinkles_a", "wrinkles_b", "states_a", "states_b"]:
        if key not in u:
            bad.append(("polysmith_skin.gdshader", key))
    assert not bad, f"parameters set that the shader does not have: {bad}"
    print("shader parameters: all set parameters are uniforms")


def test_scripts_present():
    src = _src("polysmith_person.gd")
    for f in set(re.findall(r'"(polysmith_\w+\.gd)"', src)) | set(re.findall(r'"(polysmith_\w+\.gdshader)"', src)):
        p = KIT / f if f.endswith(".gd") else KIT / "shaders" / f
        assert p.is_file(), f"the person script loads {f}, not in the kit"
    # reserved virtual names that would stop a script from parsing
    for f in KIT.glob("*.gd"):
        s = f.read_text(encoding="utf-8")
        for bad in ("func _set(", "func _get(", "func _init(") if f.name != "polysmith_import.gd" else ():
            assert bad not in s, f"{f.name} defines {bad} (an engine virtual)"
    print("scripts: everything the person script loads is in the kit")


def test_track_keys():
    from polysmith.perform import lipsync, tracks
    import tempfile
    res = lipsync.sing_from_text("one two", bpm=100, fps=30) if hasattr(lipsync, "sing_from_text") else None
    perf = {"fps": 30, "frames": 3, "tracks": {"jawOpen": [0, 0.5, 0]}, "yaw_deg": [0, 1, 2], "pitch_deg": [0, 0, 0]}
    with tempfile.TemporaryDirectory() as td:
        p = tracks.write_track_file(Path(td) / "perform.json", perf, "line.wav", "t")
        d = json.loads(Path(p).read_text(encoding="utf-8"))
    src = _src("polysmith_player.gd")
    for k in ("fps", "frames", "tracks", "eyes"):
        assert k in d, f"perform.json lacks {k}"
        assert f'"{k}"' in src, f"the player does not read {k}"
    assert "yaw_deg" in d["eyes"] and "pitch_deg" in d["eyes"]
    print("track: perform.json keys", sorted(d), "read by the player")


def test_packed_head():
    hits = sorted((ROOT / "work").glob("*/stages/*_skin_pack/model.glb"))
    if not hits:
        print("packed head: none in work\\ yet (finish_test.bat packs one)")
        return
    from polysmith.geom.meshio import Glb
    g = Glb.load(hits[-1])
    block = (g.j.get("extras") or {}).get("polysmith_skin")
    assert block and block.get("pictures"), f"{hits[-1]} has no polysmith_skin pictures"
    tx, n = g.j.get("textures", []), len(g.j.get("images", []))
    for k, i in block["pictures"].items():
        assert 0 <= int(i) < len(tx), f"picture {k} points past the file's textures"
        assert 0 <= int(tx[int(i)]["source"]) < n, f"picture {k}'s texture names no image"
    mat = next((m for m in g.j.get("materials", []) if m.get("name") == "Skin"), None)
    assert mat is not None and "polysmith_skin" in (mat.get("extras") or {})
    print("packed head:", hits[-1].parent.name, "names", sorted(block["pictures"]))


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
