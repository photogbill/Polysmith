"""Build P, block P0: the ground under the lanes (docs/BUILD_PASS.md). Quick tests, each against a fixture in
tests/fixtures/look/ (README.md there has a line for each). Run: python tests/test_buildp_ground.py

  window        the window's operations are loaded with every other operation (the connector lists them)
  workflow      a brought workflow's tool key is judged by what its owner said, not looked for in the ledger
  one clock     store.now() is log.local_now()
  sheets        a review sheet is named from the asset its run's folder belongs to, whatever it was asked for as
  face          the light moves a face's measured outline; on the still with no light it does not (P0.5)
  collar        a collar that reads as a shelf fails on its bulge and its thickness; a hollow line from neck to rim passes
  near white    a hand sheet whose fill colour was toned off pure white fails; skin passes; a pale part is not judged
  key patch     a preset whose key clips skin that faces it fails by name; the shared preset passes
  teeth         an open mouth that shows no row of upper teeth fails by name, and a row's edge in the slit of shut lips;
                the same mouth with each row behind its lip at rest and the upper row down with the jaw passes
  lights        the presets the older sets read from gate/lights are the kit's own
  kit           the skin shader computes the light through thin skin itself; hair strips get their shadow twin; the
                person script gives the shader the file's scale
  pictures      a picture's role decides its format; a file's compressed pictures are weighed from the real files and
                are not taken for another file's
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FIX = Path(__file__).parent / "fixtures" / "look"
KIT = ROOT / "polysmith" / "export_kits" / "godot"


# ------------------------------------------------------------------------------------------------ P0.1, P0.6, P0.7
def test_the_windows_operations_are_loaded_with_the_others():
    from polysmith import ops
    names = {o["op"] for o in ops.search("")["operations"]}
    for n in ("asset.stage", "asset.made", "settings.get", "programs.check", "comfy.connect", "comfy.workflow_add",
              "comfy.workflow_check", "look.teeth", "pictures.compress"):
        assert n in names, n


def test_a_brought_workflow_is_judged_by_its_own_record():
    from polysmith import licences
    r = licences.check(["workflow:generate.model:not_a_workflow_anyone_brought", "comfyui"])
    assert not r["ok"] and r["blocked"][0][0].startswith("workflow:")
    assert "a brought workflow" in r["lines"][0]
    led = licences.load()
    for k in ("pytorch", "comfy_env", "pixi"):
        assert led["by_key"][k]["commercial_ok"] is True, k


def test_one_clock(monkeypatch):
    from datetime import datetime
    from polysmith import log, store
    monkeypatch.setattr(log, "local_now", lambda: datetime(2001, 2, 3, 4, 5, 6))
    assert store.now() == "2001-02-03T04:05:06"


def test_a_sheet_is_named_from_the_asset_it_drew(tmp_path):
    from PIL import Image
    sys.path.insert(0, str(ROOT / "tools"))
    import review_sheet as RS
    rows = []
    for asset, colour in (("subject_a", (200, 40, 40)), ("subject_b", (40, 40, 200))):
        run = tmp_path / "work" / asset / "gate" / "20260101-000000_hair"
        run.mkdir(parents=True)
        Image.new("RGB", (64, 36), colour).save(run / "front.png")
        rows.append({"asset": asset, "run": run.name, "set": "hair", "folder": run, "fails": [], "stills": [run / "front.png"]})
    rows[0]["asset"], rows[1]["asset"] = rows[1]["asset"], rows[0]["asset"]          # asked for under each other's names
    out = RS.sheets(rows, tmp_path / "sheets")
    hair = next(s for s in out if s["lane"] == "hair")
    assert len(hair["by_asset"]) == 2 and hair["notes"]
    for one in hair["by_asset"]:
        asset = one["shows"][0].split(" ")[0]
        assert Path(one["file"]).name == f"hair__{asset}.jpg"
        px = Image.open(one["file"]).convert("RGB").getpixel((RS.TILE[0] // 2, RS.BANNER + 60))
        assert (px[0] > px[2]) == (asset == "subject_a"), (asset, px)                # the sheet holds its own asset's still


# ------------------------------------------------------------------------------------------------ P0.5 face
def test_the_light_moves_a_faces_outline_and_the_flat_still_does_not():
    from polysmith.look import face
    d = json.loads((FIX / "face_lit_and_flat_points.json").read_text(encoding="utf-8"))
    por, lit, flat = (np.array(d[k], float) for k in ("portrait", "lit", "flat"))
    lit_r, flat_r = face.shape(lit, por, "front"), face.shape(flat, por, "front_flat")
    assert any("outline" in f for f in lit_r["fails"])                 # the lit still fails the outline: the light's doing
    assert not any("outline" in f for f in flat_r["fails"])            # the same head with no light does not
    assert flat_r["outline_overlap"] > lit_r["outline_overlap"] + 0.02
    lm = face.light_moves(flat, lit)
    assert "outline" in lm["moved"] and lm["says"]
    same = face.light_moves(flat, flat)
    assert not same["moved"] and same["outline_overlap"] > 0.99
    narrow = flat * [0.88, 1.0]                                        # a face made 12% narrower fails by name
    assert any("narrower" in f for f in face.shape(narrow, flat, "front_flat")["fails"])


# ------------------------------------------------------------------------------------------------ P0.5 collar
def _revolved(profile, n=48, y_under=None):
    """A surface of revolution from (radius, height) pairs, top first; returns P, F."""
    P, F = [], []
    m = len(profile)
    for i, (r, y) in enumerate(profile):
        for k in range(n):
            a = 2 * np.pi * k / n
            P.append((r * np.sin(a), y, r * np.cos(a)))
    for i in range(m - 1):
        for k in range(n):
            a, b = i * n + k, i * n + (k + 1) % n
            c, d = a + n, b + n
            F += [(a, c, b), (b, c, d)]
    return np.array(P, float), np.array(F, np.int64)


def _line(bulge_mm, steps=14):
    top, rim = np.array([0.058, 1.44]), np.array([0.15, 1.37])
    chord = rim - top
    nrm = np.array([-chord[1], chord[0]]) / np.linalg.norm(chord)
    nrm = nrm if nrm[0] > 0 else -nrm
    t = np.linspace(0, 1, steps)
    return [tuple(top + chord * s + nrm * (bulge_mm / 1000.0) * np.sin(np.pi * s)) for s in t]


def test_a_shelf_round_the_neck_fails_and_a_hollow_line_passes():
    from polysmith.look import collar
    z = np.load(FIX / "body_collar_shelf.npz")
    r = collar.measure(z["P"], z["F"], z["collar"], [(z["other_P"], z["other_F"])])
    assert r["bulge_mm"]["median"] > 2 * collar.LIMITS["bulge_median_mm"] and any("bulges" in f for f in r["fails"]), r.get("bulge_mm")
    assert any("thick" in f for f in r["fails"]), r.get("thickness_mm")
    # made figures: the line from neck to rim hollow by 8 mm (shoulders), and standing 30 mm outside it (a shelf)
    for bulge, fails in ((-8.0, False), (30.0, True)):
        P, F = _revolved(_line(bulge))
        m = collar.measure(P, F, np.ones(len(F), bool))
        assert bool(m["fails"]) == fails, (bulge, m.get("bulge_mm"), m["fails"])
    # thickness: the same hollow collar 3 mm over a surface under it passes; 25 mm over it fails
    for gap, fails in ((0.003, False), (0.025, True)):
        Pc, Fc = _revolved(_line(-8.0))
        Pu, Fu = _revolved([(r - gap * 0.6, y - gap * 0.8) for r, y in _line(-8.0)])
        P = np.vstack([Pc, Pu])
        F = np.vstack([Fc, Fu + len(Pc)])
        cf = np.r_[np.ones(len(Fc), bool), np.zeros(len(Fu), bool)]
        m = collar.measure(P, F, cf)
        assert any("thick" in f for f in m["fails"]) == fails, (gap, m.get("thickness_mm"), m["says"])


# ------------------------------------------------------------------------------------------------ P0.5 near white
def _sheet(name):
    from PIL import Image
    return (np.asarray(Image.open(FIX / f"{name}.png").convert("RGB")),
            np.asarray(Image.open(FIX / f"{name}_footprint.png").convert("L")) > 127)


def test_near_white_on_skin_is_unpainted_too():
    from polysmith.look import texels
    img, fp = _sheet("hands_sheet_near_white")
    old = texels.unpainted(img, fp, name="hands", near_white=False)
    new = texels.unpainted(img, fp, name="hands")
    assert not old["fails"] and old["share"] < 0.005            # the exact count passes it: the fault of the number
    assert new["fails"] and new["near_white_share"] > 0.1 and "near white" in new["fails"][0]
    for good in ("good_head_sheet_cheek", "good_head_sheet_forehead"):
        img, fp = _sheet(good)
        assert not texels.unpainted(img, fp, name=good)["fails"], good
    # a pale, colourless part (a white shirt with a grey fold) is not skin: near white is not judged on it
    shirt = np.full((64, 64, 3), 236, np.uint8)
    shirt[:20] = 200
    r = texels.unpainted(shirt, name="shirt")
    assert not r["fails"] and r["near_white_share"] == 0.0


# ------------------------------------------------------------------------------------------------ P0.5 key patch
CARD, PATCH, KEY = [29, 275, 439, 685], [583, 357, 829, 603], [455, 65, 505, 115]      # in the fixtures' own pixels


def test_a_key_that_clips_skin_is_the_presets_fault():
    from polysmith.look import picture
    bad = picture.card(FIX / "light_key_clips_skin.png", CARD, PATCH, key_patch_box=KEY)
    assert any(f.startswith("light: skin facing the key") for f in bad["fails"]), bad["fails"]
    good = picture.card(FIX / "good_light_key_patch.png", CARD, PATCH, key_patch_box=KEY)
    assert not good["fails"] and any("keeps its colour" in s for s in good["says"]), good


def test_the_presets_in_gate_lights_are_the_kits_own():
    shared = json.loads((KIT / "polysmith_look_presets.json").read_text(encoding="utf-8"))["presets"]
    for f in sorted((ROOT / "gate" / "lights").glob("*.json")):
        mine = json.loads(f.read_text(encoding="utf-8"))
        assert f.stem in shared, f"{f.name}: a preset the kit's file does not have"
        for k in ("lights", "exposure", "tonemap", "ambient", "background"):
            assert mine.get(k) == shared[f.stem].get(k), (f.name, k)


# ------------------------------------------------------------------------------------------------ P0.5 teeth
def _mouth():
    f = np.load(FIX / "teeth_no_row_open_mouth.npz")
    shapes = {k[7:]: f[k].astype(float) for k in f.files if k.startswith("shape__")}
    return f, shapes


def test_an_open_mouth_with_no_row_of_teeth_fails_and_the_row_seated_passes():
    from polysmith.look import teeth
    f, shapes = _mouth()
    mm = float(f["mm_per_unit"])
    r = teeth.judge(f["P"], shapes, f["upper"], f["lower"], f["ring"], mm, lips=f["lips"])
    assert any("no upper teeth show" in x for x in r["fails"]), r["fails"]
    assert any("not a row" in x for x in r["fails"]), r["fails"]                # the vowel that shows two tips
    assert not r["poses"]["lip_raised"]["fails"]                               # the lip raised shows a row: teeth are there
    # the same mouth shut: slivers of the lower row stand in the slit between the lips (the stills showed them)
    assert any("white line in a shut mouth" in x for x in r["fails"]), r["fails"]
    # a good: at rest each row behind its own lip's edge; with the jaw open the upper row 11 mm lower (in the shapes'
    # own movement, by the jaw's weight in each)
    P = f["P"].astype(float).copy()
    P[f["lower"], 1] -= 2.6 / mm
    P[f["upper"], 1] += 0.8 / mm
    good = {k: v.copy() for k, v in shapes.items()}
    for nm, wgt in (("jawOpen", 1.0), ("viseme_aa", 0.6), ("viseme_oh", 0.4)):
        good[nm][f["upper"], 1] -= wgt * 11.0 / mm
    ok = teeth.judge(P, good, f["upper"], f["lower"], f["ring"], mm, lips=f["lips"])
    assert not ok["fails"], ok["fails"]
    # ... and a row seated low at rest is no good: it is a white line in the shut mouth
    low = f["P"].astype(float).copy()
    low[f["upper"], 1] -= 7.0 / mm
    assert any("white line" in x for x in teeth.judge(low, shapes, f["upper"], f["lower"], f["ring"], mm, lips=f["lips"])["fails"])
    P2 = f["P"].astype(float).copy()
    P2[f["upper"], 2] += 14.0 / mm                                             # pushed forward through the lips
    assert any("through the lips" in x for x in teeth.row(P2, f["upper"], f["lower"], f["ring"], mm, "rest", lips=f["lips"])["fails"])


# ------------------------------------------------------------------------------------------------ P0.2, P0.3 the kit
def test_the_kit_computes_light_through_skin_itself_and_strips_cast_through_a_twin():
    skin = (KIT / "shaders" / "polysmith_skin.gdshader").read_text(encoding="utf-8")
    code = "\n".join(x for x in skin.splitlines() if not x.strip().startswith("//"))
    assert "void light()" in code and "thin_v" in code and "head_radius" in code
    assert "SSS_TRANSMITTANCE_DEPTH" not in code and "SSS_TRANSMITTANCE_COLOR" not in code      # not the shadow map's
    assert "LIGHT_IS_DIRECTIONAL" in code
    shadow = (KIT / "shaders" / "polysmith_hair_shadow.gdshader").read_text(encoding="utf-8")
    assert "ALPHA_SCISSOR_THRESHOLD" in shadow
    person = (KIT / "polysmith_person.gd").read_text(encoding="utf-8")
    for needle in ('set_shader_parameter("transmittance_depth"', 'set_shader_parameter("units_per_metre"',
                   "SHADOW_CASTING_SETTING_SHADOWS_ONLY", "func soften_for_hair", "compressed_pictures"):
        assert needle in person, needle
    hair_set = json.loads((ROOT / "gate" / "hair_sets" / "hair.json").read_text(encoding="utf-8"))
    import re
    blur = float(re.search(r"hair_shadow_blur: float = ([0-9.]+)", person).group(1))
    cut = float(re.search(r"hair_shadow_cut: float = ([0-9.]+)", person).group(1))
    assert blur == float(hair_set.get("shadow_blur", blur))                    # the kit's blur is the Hair set's
    gh = (ROOT / "gate" / "gate_hair.gd").read_text(encoding="utf-8")
    assert f'"cards_shadow_cut", {cut}' in gh                                   # and its cut the Hair set's default


def test_the_head_set_draws_through_the_shared_scene():
    gd = (ROOT / "gate" / "gate_head.gd").read_text(encoding="utf-8")
    for needle in ("polysmith_look_scene.gd", "look.dress(head", "look.face_frame(head)", "look.card_still(", "front_flat"):
        assert needle in gd, needle
    assert (ROOT / "gate" / "_moved" / "gate_head_own_scene_before_p0.gd.txt").is_file()      # moved, not deleted


# ------------------------------------------------------------------------------------------------ P0.10 pictures
def _tiny_glb(path: Path):
    """A one-triangle .glb with three pictures: a colour, a normal map and a one-channel mask named in the extras."""
    import struct
    from io import BytesIO
    from PIL import Image
    bins, views, images, textures = b"", [], [], []

    def add(data):
        nonlocal bins
        views.append({"buffer": 0, "byteOffset": len(bins), "byteLength": len(data)})
        bins += data + b"\0" * (-len(data) % 4)
        return len(views) - 1
    pos = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], np.float32).tobytes()
    uv = np.array([[0, 0], [1, 0], [0, 1]], np.float32).tobytes()
    vp, vu = add(pos), add(uv)
    for colour in ((180, 120, 100), (128, 128, 255), (90, 90, 90)):
        b = BytesIO()
        Image.new("RGB", (16, 16), colour).save(b, "PNG")
        images.append({"bufferView": add(b.getvalue()), "mimeType": "image/png"})
        textures.append({"source": len(images) - 1})
    j = {"asset": {"version": "2.0"}, "buffers": [{"byteLength": len(bins)}], "bufferViews": views,
         "accessors": [{"bufferView": vp, "componentType": 5126, "count": 3, "type": "VEC3", "min": [0, 0, 0], "max": [1, 1, 0]},
                       {"bufferView": vu, "componentType": 5126, "count": 3, "type": "VEC2"}],
         "images": images, "textures": textures,
         "materials": [{"name": "Skin", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}},
                        "normalTexture": {"index": 1}, "extras": {"polysmith_skin": {"pictures": {"thin_measured": 2}}}}],
         "meshes": [{"name": "Head", "primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "material": 0}]}],
         "nodes": [{"mesh": 0}], "scenes": [{"nodes": [0]}], "scene": 0}
    js = json.dumps(j).encode()
    js += b" " * (-len(js) % 4)
    body = struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(bins), 0x004E4942) + bins
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, 12 + len(body)) + body)


def test_pictures_roles_and_weight_from_the_real_files(tmp_path):
    from polysmith.export_kits import pictures
    from polysmith.skin import weight
    glb = tmp_path / "model.glb"
    _tiny_glb(glb)
    roles = {r["name"]: r["role"] for r in pictures.roles(glb)}
    assert roles == {"Skin.baseColorTexture": "colour", "Skin.normalTexture": "normal", "thin_measured": "mask"}, roles
    assert pictures.materials(glb) == {"Skin": {"albedo": 0, "normal": 1}}
    assert pictures.index_of(glb) is None
    plain = weight.weigh(glb)
    assert plain["compressed_files"] is False and "arithmetic" in plain["how"]
    # an index as the engine's encoder leaves it: the weight is then read from it, picture by picture
    d = pictures.folder_for(glb)
    d.mkdir()
    idx = {"glb": glb.name, "glb_sha256": pictures._sha(glb), "encoder": "a test", "gpu_mb": 0.0, "materials": {},
           "pictures": {str(i): {"file": f"tex_{i}.res", "name": n, "role": r, "format": f, "size": [16, 16],
                                 "gpu_bytes": b, "file_bytes": b} for i, (n, r, f, b) in enumerate(
               (("Skin.baseColorTexture", "colour", "BC7", 344), ("Skin.normalTexture", "normal", "BC5", 344),
                ("thin_measured", "mask", "BC4", 172)))}}
    (d / "pictures.json").write_text(json.dumps(idx), encoding="utf-8")
    real = weight.weigh(glb)
    assert real["compressed_files"] is True and "real compressed file" in real["how"]
    assert [p["format"] for p in real["pictures"]] == ["BC7", "BC5", "BC4"] and all(p["from_the_file"] for p in real["pictures"])
    assert abs(real["gpu_mb"] - round((344 + 344 + 172) / 2 ** 20, 1)) < 1e-9
    # the same folder beside a changed file is another file's: not used
    glb.write_bytes(glb.read_bytes() + b"\0\0\0\0")
    assert pictures.index_of(glb) is None


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from _quick import run
    sys.exit(run(globals()))
