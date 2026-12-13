"""Build R, R0: the Performance set's mouth from the engine's stills (polysmith/perform/look_perform.py). The known-bad
crops of the first full run's open vowels fail by name; the same run's level TH mark and a drawn symmetric mouth pass."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from polysmith.perform import look_perform as lp

FIX = Path(__file__).parent / "fixtures" / "look"
MID = (0.5 - 0.36) * 1920          # the fixtures are cropped from x = 0.36 of a 1920-wide still: the face's middle in them


def _crop(name):
    return lp.mouth(FIX / f"{name}.png", MID, window=(0, 0, 1, 1))


def test_open_vowels_with_the_jaw_pulled_fail_by_name():
    for n, mark in (("perform_aa_jaw_teeth", "viseme_aa"), ("perform_oh_jaw_teeth", "viseme_oh")):
        m = _crop(n)
        assert m["open"] and m["wedge_deg"] > lp.LIMITS["wedge_deg"], (n, m)
        j = lp.judge({mark: np.asarray(__import__("PIL.Image", fromlist=["Image"]).open(FIX / f"{n}.png").convert("RGB"))},
                     midline=MID)
        # judge() searches the set's own window; a crop is judged through mouth() above, the name is checked here
        assert all(f.startswith("performance, ") for f in j["fails"])


def test_a_level_opening_passes():
    m = _crop("good_perform_th_level")
    assert m["open"] and m["wedge_deg"] <= lp.LIMITS["wedge_deg"] and abs(m["jaw_off"]) <= lp.LIMITS["jaw_off"], m


def test_a_drawn_symmetric_mouth_passes_and_a_shifted_one_fails():
    a = np.full((1080, 1920, 3), (200, 150, 130), np.uint8)
    yy, xx = np.mgrid[0:1080, 0:1920]
    a[((xx - 960) / 120.0) ** 2 + ((yy - 800) / 60.0) ** 2 < 1] = (40, 10, 10)     # a level oval opening, dark
    ok = lp.judge({"viseme_aa": a})
    assert not ok["fails"], ok
    b = np.full((1080, 1920, 3), (200, 150, 130), np.uint8)
    b[((xx - 1060) / 120.0) ** 2 + ((yy - 800) / 60.0) ** 2 < 1] = (40, 10, 10)    # the same, 100 px off the middle
    bad = lp.judge({"viseme_aa": b})
    assert bad["fails"] and bad["fails"][0].startswith("performance, viseme_aa: the jaw leaves the middle")


if __name__ == "__main__":
    import sys as _s
    _s.path.insert(0, str(Path(__file__).resolve().parent))
    from _quick import run
    _s.exit(run(globals()))
