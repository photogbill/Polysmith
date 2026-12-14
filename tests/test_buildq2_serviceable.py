"""Build Q2 (the first subject serviceable at gameplay distance): what each item added, on made data. Quick; no
engine, no Blender."""
from __future__ import annotations

import numpy as np


# ------------------------------------------------------------------------------------------------ item 1, the open jaw
def _made_mouth():
    """A flat sheet of skin with a ring of 20 points for the lips' inner line in its middle and a few lining points."""
    from polysmith.head import landmarks as lmk
    a = np.linspace(0, 2 * np.pi, 20, endpoint=False)
    ring = np.stack([0.02 * np.cos(a), 0.004 * np.sin(a), np.zeros(20)], 1)             # 40 mm wide
    gx, gy = np.meshgrid(np.linspace(-0.08, 0.08, 41), np.linspace(-0.08, 0.08, 41))
    sheet = np.stack([gx.ravel(), gy.ravel(), np.zeros(gx.size)], 1)
    lining = np.stack([np.zeros(6), np.zeros(6), -np.linspace(0.005, 0.04, 6)], 1)
    P = np.vstack([ring, sheet, lining])
    n_ring, n_sheet = len(ring), len(sheet)
    t = {"parts": {"face": np.arange(0, n_ring + n_sheet), "mouth_socket": np.arange(n_ring + n_sheet, len(P))}}
    vid = np.full(int(max(lmk.LIPS_INNER)) + 1, -1, np.int64)
    vid[np.asarray(lmk.LIPS_INNER)] = np.arange(20)
    return t, P, vid


def test_round_the_mouth_every_point_is_carried_at_one_size():
    from polysmith.head import shapes as hs
    t, P, vid = _made_mouth()
    rng = np.random.default_rng(3)
    sc = np.full(len(P), 0.98)
    sc[:20] = rng.choice([0.78, 1.33], 20)                # the lips' line stretched and crushed side by side
    sc[-6:] = 1.33                                        # and the lining at the limit
    far = np.linalg.norm(P[:, :2], axis=1) > 0.07
    sc[far] = 1.10
    out, did = hs.mouth_one_size(t, P, sc, vid)
    assert did["done"] and abs(did["size"] - 0.98) < 1e-6
    assert np.allclose(out[:20], 0.98) and np.allclose(out[-6:], 0.98)
    assert np.allclose(out[far], 1.10)                    # far from the mouth each point keeps its own
    assert did["lips_line_before"] == [0.78, 1.33]


def test_one_size_says_so_when_the_lips_line_is_not_on_the_template():
    from polysmith.head import shapes as hs
    t, P, vid = _made_mouth()
    vid[:] = -1
    sc = np.ones(len(P))
    out, did = hs.mouth_one_size(t, P, sc, vid)
    assert not did["done"] and out is sc


# ------------------------------------------------------------------------------------------------ item 3, the blade
def _sheet_mesh(n=21, size=0.2):
    g = np.linspace(-size / 2, size / 2, n)
    X, Y = np.meshgrid(g, g)
    P = np.stack([X.ravel(), Y.ravel(), np.zeros(n * n)], 1)
    F = []
    for i in range(n - 1):
        for j in range(n - 1):
            a = i * n + j
            F += [[a, a + 1, a + n], [a + 1, a + n + 1, a + n]]
    return P, np.asarray(F, np.int64), n


def _body(P, F):
    return {"P": P.copy(), "F": F.copy(), "N": np.tile([0.0, 0.0, 1.0], (len(P), 1))}


def test_a_blade_out_of_a_worn_piece_is_folded_onto_its_root():
    from polysmith.body import mend
    P, F, n = _sheet_mesh()
    mid = (n // 2) * n + n // 2
    tip = [mid, mid + 1, mid + n]                           # three neighbours pulled out into a thin blade, 12 cm
    P[tip] += np.array([[0.0, 0.0, 0.12], [0.004, 0.0, 0.10], [0.0, 0.004, 0.11]])
    B = _body(P, F)
    did = mend.fold_blade(B, np.asarray(tip))
    assert did is not None and did["edges_over_usual"] >= mend.BLADE_EDGES
    assert float(B["P"][:, 2].max()) < 0.002, float(B["P"][:, 2].max())      # it lies in the sheet it grew from
    far = np.linalg.norm(P[:, :2] - P[mid, :2], axis=1) > 0.05
    assert np.allclose(B["P"][far], P[far])                                   # and nothing far from it moved


def test_a_thick_piece_is_not_a_blade():
    from polysmith.body import mend
    P, F, n = _sheet_mesh()
    c = P[(n // 2) * n + n // 2]
    d = np.linalg.norm(P[:, :2] - c[:2], axis=1)
    bump = d < 0.035
    P[bump, 2] += 0.03 * np.cos(d[bump] / 0.035 * np.pi / 2)                  # a pouch: a round bump 3 cm high
    B = _body(P, F)
    assert mend.fold_blade(B, np.nonzero(d < 0.02)[0]) is None
    assert np.allclose(B["P"], P)


# ------------------------------------------------------------------------------------------------ item 4, the collar's dress
def test_a_dark_violet_is_not_the_black_a_collar_wears():
    from polysmith.body import mend
    P, F, n = _sheet_mesh(n=15, size=0.1)
    B = _body(P, F)
    C = np.tile([24.0, 24.0, 25.0], (len(F), 1))                              # black leather
    violet = np.arange(len(F)) % 9 == 0
    C[violet] = [41.0, 19.0, 41.0]                                            # the emblem's dark edge: 17.8 from black
    rim = np.stack([np.linspace(-0.05, 0.05, 30), np.zeros(30), np.zeros(30)], 1)
    dress = mend._dress_faces(B, C, np.ones(len(F), bool), rim)
    assert dress is not None
    assert not np.isin(np.nonzero(violet)[0], dress["faces"]).any()
    assert len(dress["faces"]) == int((~violet).sum())


# ------------------------------------------------------------------------------------------------ item 5, the hairline's notch
def test_the_scalp_is_made_the_same_on_both_sides_only_where_hair_grows():
    from polysmith.hair import split as SP
    twins = np.array([1, 0, 3, 2, 5, 4, -1])               # three mirror pairs and a point on the middle
    scalp = np.array([True, False, True, True, True, False, True])
    may = np.array([True, True, True, True, True, False, True])       # the last pair's twin is on the face: never scalp
    add = SP.even_scalp(scalp, twins, may)
    assert add.tolist() == [False, True, False, False, False, False, False]


# ------------------------------------------------------------------------------------------------ item 2, the eyes from afar
def test_the_corneas_shift_is_a_length_at_the_eye_not_a_share_of_the_screen():
    from pathlib import Path
    kit = Path(__file__).resolve().parents[1] / "polysmith" / "export_kits" / "godot"
    sh = (kit / "shaders" / "polysmith_cornea.gdshader").read_text(encoding="utf-8")
    assert "uniform float refraction_m" in sh and "PROJECTION_MATRIX" in sh
    assert "NORMAL.xy * refraction;" not in sh            # the shift that read the cheek from a gameplay distance
    assert "refraction_m" in (kit / "polysmith_person.gd").read_text(encoding="utf-8")


if __name__ == "__main__":
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from _quick import run
    sys.exit(run(globals()))
