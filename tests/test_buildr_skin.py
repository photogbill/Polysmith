"""Build R, block R2 (skin): the black pack, one tone, the ear, the make-up from the portrait. Quick tests (numpy; the
engine only where it is set up, and then one probe of one packed head). Run: python tests/test_buildr_skin.py

  black pack    the kit's skin shader never gives the engine a transmittance depth of zero (a depth scaled by the thin
                picture was zero wherever the picture was 0, and under any light without shadows the engine divided by
                it: the whole skin drew black); the black close-ups of the first run fail R0.2 by name; with the engine
                set up and a packed skin asset on this computer, one packed head drawn under a preset with shadowless
                lights is a picture
  one tone      skin.body on six made tones: the hands moved onto a head's tone land on it, and no light texel goes
                white (the shade was left behind and 71% of the first subject's hand skin came out at 255)
  ear           the ear lit from behind drawn as hard red lines fails by name; a smooth made glow passes
  make-up       a made violet lid on six tones is read from the portrait sheet as make-up and laid over the skin with
                its hue; the skin round it is left as it was; a black lash line is held to liner, never black
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

FIX = Path(__file__).parent / "fixtures" / "look"
SHADER = ROOT / "polysmith" / "export_kits" / "godot" / "shaders" / "polysmith_skin.gdshader"


def _lab(rgb):
    from polysmith.skin.common import srgb_to_lab
    return srgb_to_lab(np.clip(np.asarray(rgb, float), 0, 255).astype(np.uint8).reshape(1, -1, 3))[0]


# ------------------------------------------------------------------------------------------------ R2.1
def test_shader_depth_is_never_scaled_by_a_picture():
    # build P, P0.2: the light through thin skin is computed in the shader's own light function (from the thin picture
    # and the light's direction); the engine's transmittance, which divided by a depth of zero and read thickness from
    # the shadow map, is not written at all. The depth it uses is never a picture's value and never zero.
    src = SHADER.read_text(encoding="utf-8")
    code = [x for x in src.splitlines() if not x.strip().startswith("//")]
    assert not any("SSS_TRANSMITTANCE" in x for x in code), "the engine's own transmittance must stay off"
    div = next(x for x in code if "transmittance_depth" in x and "exp(" in x)
    assert "max(transmittance_depth" in div, div
    assert any("thin_v" in x and "thin_tex" in x for x in code), "how much light passes must still follow the thin picture"


def test_black_close_ups_fail_by_name():
    from polysmith.look import picture
    for n in ("skin_black_cheek", "skin_black_front", "skin_black_neck", "skin_black_probe_soft"):
        f = FIX / f"{n}.png"
        if not f.is_file():
            continue
        r = picture.check(f)
        assert any(x.startswith(f"{n}: black still") for x in r["fails"]), (n, r)


def test_the_fixed_pack_passes_as_a_picture():
    from polysmith.look import picture
    r = picture.check(FIX / "good_skin_cheek_kit.png")
    assert not r["fails"], r


def test_engine_draws_one_packed_head_as_a_picture():
    """Needs the engine and a packed skin asset; skipped (said) otherwise. One probe, as drawn: skin_soft has a fill and
    a rim without shadows, the very lights that drew the pack black."""
    from polysmith import gate, store
    try:
        gate.godot_program()
    except Exception as e:  # noqa: BLE001
        print(f"  skipped: no engine here ({e})")
        return
    ids = sorted([a for a in store.all_ids() if "_skin" in a and a.rsplit("_", 1)[-1].isdigit()],
                 key=lambda a: int(a.rsplit("_", 1)[1]))
    rec = next((store.load(a) for a in reversed(ids)
                if any(s["op"] == "skin.pack" for s in store.live_stages(store.load(a)))), None)
    if rec is None:
        print("  skipped: no packed skin asset on this computer")
        return
    from polysmith.ops import OPS
    r = OPS["skin.gate"].fn({"asset": rec["id"], "light": "skin_soft", "probe": [{"name": "as_is", "set": {}}]},
                            "test_buildr_skin", {})
    pics = (r.get("result") or r)["pictures"]
    assert pics and not any(p.get("fails") for p in pics), pics


# ------------------------------------------------------------------------------------------------ R2.3
def test_body_retone_lands_on_the_tone_and_keeps_light_texels():
    from polysmith.skin import body_skin as B, layers as L
    tones = list(L.SIX_TONES.values())
    for i in range(len(tones) - 1):
        head_rgb, hand_rgb = tones[i], tones[i + 1]                    # the hands one step darker than the head
        hp = L.split(np.asarray([[head_rgb]], float))
        tone = {k: float(hp[k][0, 0]) for k in ("melanin", "blood", "shade")}
        hand = L.made_skin(hand_rgb, 96).astype(float)
        hand[10:20, 10:20] = np.minimum(hand[10:20, 10:20] * 1.25, 255)    # a light patch on the knuckles
        out, r = B.retone_pixels(hand, tone, min_px=50)
        assert r is not None, hand_rgb
        de = float(np.linalg.norm(_lab(r["after"][None]) - _lab(np.asarray(head_rgb, float)[None])))
        assert de < 4.0, (hand_rgb, head_rgb, de)
        assert r["near_white_after"] <= r["near_white_before"] + 0.005, (hand_rgb, r["near_white_after"])
        assert out.max() < 255.5


# ------------------------------------------------------------------------------------------------ R2.4
def test_red_line_ear_fails_and_a_smooth_glow_passes():
    from polysmith.skin import look_skin as K
    r = K.ear_glow(FIX / "skin_ear_red_line.png")
    assert any(f.startswith("skin_ear_red_line: the light through the ear draws as hard red lines") for f in r["fails"]), r
    yy, xx = np.mgrid[0:400, 0:400]
    d = np.hypot(yy - 200, xx - 200) / 150.0
    glow = np.clip(1 - d, 0, 1)
    img = np.stack([120 + 110 * glow, 90 + 30 * glow, 80 + 20 * glow], -1)
    assert not K.ear_glow(img.astype(np.uint8), "made_glow")["fails"]


def test_two_tones_face_and_hand_fail_by_name():
    from polysmith.skin import look_skin as K
    r = K.tone_pair(FIX / "skin_hand_face_tone.png")
    assert any(f.startswith("skin_hand_face_tone: face and hand differ in tone") for f in r["fails"]), r
    a = np.zeros((200, 400, 3), np.uint8)
    a[:] = (90, 92, 98)
    a[40:160, 40:160] = (200, 150, 130)
    a[40:160, 240:360] = (201, 151, 131)
    assert not K.tone_pair(a, "made_pair")["fails"]


# ------------------------------------------------------------------------------------------------ R2.2
def test_eye_makeup_read_from_the_portrait_sheet():
    from polysmith.skin import layers as L
    H = W = 120
    have = np.ones((H, W), bool)
    zone = np.zeros((H, W))
    zone[40:80, 30:90] = 1.0
    masks = {k: np.zeros((H, W)) for k in ("eye_shadow", "lid_margin", "under_eye", "brows", "lips")}
    masks["eye_shadow"] = zone
    for tone in L.SIX_TONES.values():
        bare = L.made_skin(tone, H).astype(float)
        port = bare.copy()
        lid = (slice(50, 70), slice(40, 80))
        port[lid] = port[lid] * np.array([0.75, 0.55, 0.95])        # a violet lid: red and blue kept, green taken
        port[60:62, 40:80] = 0.0                                    # a black lash line
        r = L.makeup_from_portrait(bare, port, np.ones((H, W)), masks, have, 2.0)
        assert r["alpha"][lid].mean() > 0.5, tone
        assert r["alpha"][5:25, 5:25].max() < 0.05, tone            # skin away from the eye is left alone
        m = r["made"][lid]
        assert (m[..., 1] / np.maximum(bare[lid][..., 1], 1)).mean() < 0.8, tone     # green taken: violet
        assert r["made"][60:62, 40:80].min() >= 0.2 * bare[60:62, 40:80].min() - 1, tone   # liner, never black


if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and callable(f):
            f()
            n += 1
            print("ok", k)
    print(f"{n} passed")
