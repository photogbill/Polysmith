"""Build R, R0: the shared measures (polysmith/look/). Each number fails the known-bad crops of the first full finish
test by name (tests/fixtures/look/README.md says what each holds) and passes the known-good ones, and synthetic
pictures with known answers check the arithmetic. Quick: no engine, no Blender, no card."""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from polysmith.look import picture, texels

FIX = Path(__file__).parent / "fixtures" / "look"
SHEET_MM = {"head_sheet_temple_seam": 0.188, "head_sheet_neck_seam": 0.166, "hands_sheet_unpainted": 0.729,
            "good_head_sheet_forehead": 0.207, "good_head_sheet_cheek": 0.204}


def _fp(name):
    return np.asarray(Image.open(FIX / f"{name}_footprint.png").convert("L")) > 127


# ------------------------------------------------------------------------------------------------ R0.2
def test_outline_found_on_a_flat_background_and_black_kept_inside():
    a = np.full((120, 200, 3), (87, 90, 96), np.uint8)
    a[20:100, 60:140] = (200, 150, 130)
    a[40:60, 80:120] = 0                                       # a black hole inside the subject is subject
    m, how = picture.subject_mask(a)
    assert how["outline"] == "found"
    assert m[50, 100] and m[30, 70] and not m[5, 5]
    r = picture.check(a, "synthetic")
    assert abs(r["black_share"] - 800 / 6400) < 0.01
    assert any("black still" in f for f in r["fails"])


def test_a_black_subject_running_off_the_edge_is_not_taken_for_background():
    a = np.zeros((100, 100, 3), np.uint8)
    a[:, :20] = (87, 90, 96)
    r = picture.check(a, "black_head")
    assert r["black_share"] > 0.9 and r["fails"]


def test_the_black_skin_pack_fails_by_name():
    for n in ("skin_black_cheek", "skin_black_front", "skin_black_neck"):
        r = picture.check(FIX / f"{n}.png")
        assert any(f.startswith(f"{n}: black still") for f in r["fails"]), (n, r)


def test_the_clipped_head_front_fails_by_name_and_the_kit_passes():
    r = picture.check(FIX / "head_clipped_front.png")
    assert any("clipped white" in f for f in r["fails"]), r
    for n in ("good_kit_lower_face", "good_kit_cheek"):
        g = picture.check(FIX / f"{n}.png")
        assert not g["fails"], (n, g)


def test_white_hands_fail_as_pictures_too():
    assert picture.check(FIX / "hands_white_back.png")["fails"]


def test_backlit_stills_are_judged_for_white_only():
    a = np.full((50, 50, 3), 4, np.uint8)
    a[:, :5] = (13, 13, 15)
    r = picture.check(a, "ear_backlit")
    assert not r["fails"] and r["says"]


def test_grey_card_reads_middle_grey_or_fails():
    a = np.full((100, 200, 3), 118, np.uint8)
    a[:, 100:] = (196, 152, 128)
    ok = picture.card(a, [0, 0, 100, 100], [100, 0, 200, 100])
    assert not ok["fails"] and ok["card_level"] == 118
    a[:, :100] = 140
    bad = picture.card(a, [0, 0, 100, 100])
    assert bad["fails"] and "light is wrong" in bad["fails"][0]


def test_judge_run_reads_every_still_and_the_card(tmp_path):
    a = np.full((60, 80, 3), (87, 90, 96), np.uint8)
    a[10:50, 20:60] = 0
    Image.fromarray(a).save(tmp_path / "front.png")
    c = np.full((60, 80, 3), 118, np.uint8)
    Image.fromarray(c).save(tmp_path / "card.png")
    j = picture.judge_run(tmp_path, card_info={"file": str(tmp_path / "card.png"), "card_box": [0, 0, 80, 60]})
    assert any(f.startswith("front: black still") for f in j["fails"])
    assert j["card"]["card_level"] == 118
    assert (tmp_path / "picture.json").is_file()


# ------------------------------------------------------------------------------------------------ R0.6
def test_lab_known_values():
    lab = texels.srgb_to_lab(np.array([[255, 255, 255], [0, 0, 0], [128, 128, 128]], np.uint8))
    assert abs(lab[0, 0] - 100) < 0.3 and abs(lab[1, 0]) < 0.3 and abs(lab[2, 0] - 53.6) < 0.5


def test_a_patch_with_a_cut_edge_fails_and_a_soft_one_passes():
    a = np.zeros((400, 400, 3), np.uint8)
    a[:] = (190, 140, 120)
    a[100:300, 100:300] = (220, 180, 160)                      # a pale patch with a hard outline, 200 texels a side
    r = texels.hard_edges(a, 0.2, name="synthetic")
    assert r["edges"] and r["edges"][0]["length_mm"] > 100 and r["fails"]
    x = np.linspace(0, 1, 400)[None, :, None]
    soft = (np.array([190, 140, 120]) * (1 - x) + np.array([220, 180, 160]) * x).astype(np.uint8).repeat(400, 0)
    assert not texels.hard_edges(soft, 0.2)["fails"]


def test_the_temple_and_neck_seams_fail_by_name_and_clean_skin_passes():
    for n in ("head_sheet_temple_seam", "head_sheet_neck_seam"):
        r = texels.hard_edges(FIX / f"{n}.png", SHEET_MM[n], mask=_fp(n), name=n)
        assert any(f.startswith(f"{n}: hard colour edge") for f in r["fails"]), (n, r.get("longest_mm"))
    for n in ("good_head_sheet_forehead", "good_head_sheet_cheek"):
        r = texels.hard_edges(FIX / f"{n}.png", SHEET_MM[n], mask=_fp(n), name=n)
        assert not r["fails"], (n, r.get("longest_mm"))


def test_the_white_hands_fail_unpainted_by_name():
    n = "hands_sheet_unpainted"
    r = texels.unpainted(FIX / f"{n}.png", _fp(n), name=n)
    assert r["share"] > 0.3 and r["fails"][0].startswith(f"{n}: unpainted texels")
    for g in ("good_head_sheet_forehead", "good_head_sheet_cheek"):
        assert not texels.unpainted(FIX / f"{g}.png", _fp(g))["fails"]


def test_part_report_on_a_made_part(tmp_path):
    """A one-quad .glb with a sheet half painted and half the bake's white: footprint, texel size and both fails."""
    import io
    import json
    import struct
    sheet = np.full((256, 256, 3), (190, 140, 120), np.uint8)
    sheet[:, 128:] = 255
    buf = io.BytesIO()
    Image.fromarray(sheet).save(buf, "PNG")
    png = buf.getvalue()
    pos = np.array([[0, 0, 0], [0.1, 0, 0], [0.1, 0.1, 0], [0, 0.1, 0]], np.float32)
    uv = np.array([[0, 1], [1, 1], [1, 0], [0, 0]], np.float32)
    idx = np.array([0, 1, 2, 0, 2, 3], np.uint16)
    blob = pos.tobytes() + uv.tobytes() + idx.tobytes() + b"\0\0" + png
    blob += b"\0" * ((4 - len(blob) % 4) % 4)
    o_png = 48 + 32 + 12 + 2
    j = {"asset": {"version": "2.0"}, "buffers": [{"byteLength": len(blob)}],
         "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": 48}, {"buffer": 0, "byteOffset": 48, "byteLength": 32},
                         {"buffer": 0, "byteOffset": 80, "byteLength": 12}, {"buffer": 0, "byteOffset": o_png, "byteLength": len(png)}],
         "accessors": [{"bufferView": 0, "componentType": 5126, "count": 4, "type": "VEC3"},
                       {"bufferView": 1, "componentType": 5126, "count": 4, "type": "VEC2"},
                       {"bufferView": 2, "componentType": 5123, "count": 6, "type": "SCALAR"}],
         "images": [{"bufferView": 3, "mimeType": "image/png"}], "textures": [{"source": 0}],
         "materials": [{"name": "Skin", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}],
         "meshes": [{"name": "Patch", "primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "indices": 2, "material": 0}]}],
         "nodes": [{"mesh": 0}], "scenes": [{"nodes": [0]}], "scene": 0}
    js = json.dumps(j).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    glb = b"glTF" + struct.pack("<II", 2, 12 + 8 + len(js) + 8 + len(blob)) + struct.pack("<II", len(js), 0x4E4F534A) + js \
        + struct.pack("<II", len(blob), 0x004E4942) + blob
    p = tmp_path / "part.glb"
    p.write_bytes(glb)
    r = texels.part_report(p, "Patch", "Skin", out_dir=tmp_path)
    assert abs(r["texel_mm_median"] - 100 / 256) < 0.01           # 100 mm over 256 texels
    assert r["unpainted"]["share"] > 0.45 and r["fails"]
    assert (tmp_path / "Patch_Skin_texels.json").is_file()


if __name__ == "__main__":
    import sys as _s
    _s.path.insert(0, str(Path(__file__).resolve().parent))
    from _quick import run
    _s.exit(run(globals()))
