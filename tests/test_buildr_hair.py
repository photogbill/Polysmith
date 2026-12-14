"""Build R, block R4 and the hair lane's R0.7: the reads fail a helmet, a brim, a comb and a chalk head by name and pass
the strand-first hair's own shapes; the natural hairline is not a comb; the delivery picks a finished hair. Quick:
synthetic meshes, no engine, no Blender, no card."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))      # run as a script: the repository is the root

from polysmith.hair import cards as CD, reads as RD  # noqa: E402


def _sphere(r, n=24, top_only=False, c=(0, 0, 0)):
    th = np.linspace(0, np.pi * (0.55 if top_only else 1.0), n)
    ph = np.linspace(0, 2 * np.pi, 2 * n, endpoint=False)
    T, Pp = np.meshgrid(th, ph, indexing="ij")
    P = np.c_[(r * np.sin(T) * np.cos(Pp)).ravel(), (r * np.cos(T)).ravel(), (r * np.sin(T) * np.sin(Pp)).ravel()]
    P = P + np.asarray(c, float)
    F = []
    m = 2 * n
    for i in range(n - 1):
        for j in range(m):
            a, b, c2, d = i * m + j, i * m + (j + 1) % m, (i + 1) * m + j, (i + 1) * m + (j + 1) % m
            F += [[a, c2, b], [b, c2, d]]
    F = np.asarray(F)
    keep = np.ones(len(P), bool)
    # drop the degenerate pole duplicates' zero-area faces
    A = np.linalg.norm(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]), axis=1)
    return P, F[A > 1e-12]


def _mesh(P, F, alpha=None):
    return {"P": P, "F": F, "UV": np.zeros((len(P), 2)), "alpha": alpha, "cut": 0.5, "vertex_alpha": None}


K = 1.0           # one model unit is a metre here


def test_outline_by_shell_fails_a_helmet_and_passes_a_cap_inside():
    hP, hF = _sphere(0.09)
    shell = _sphere(0.11)
    cards = _sphere(0.105)
    L = RD.limits({})
    helmet = RD.outline_by_shell({"Hair": _mesh(*shell), "HairCards": _mesh(*cards)}, hP, hF, L)
    inside = RD.outline_by_shell({"Hair": _mesh(*_sphere(0.095)), "HairCards": _mesh(*cards)}, hP, hF, L)
    assert helmet["worst"] > 0.9
    assert inside["worst"] < 0.05


def test_flat_panel_off_the_skull_found_and_a_strip_is_not_one():
    sP, sF = _sphere(0.09)
    L = RD.limits({})
    # a 10 x 8 cm sheet 3 cm off the skull, and an 18 mm strip as long
    def quad(w, h, z):
        xs, ys = np.meshgrid(np.linspace(-w / 2, w / 2, 6), np.linspace(-h / 2, h / 2, 6))
        P = np.c_[xs.ravel(), ys.ravel(), np.full(36, z)]
        F = []
        for i in range(5):
            for j in range(5):
                a = i * 6 + j
                F += [[a, a + 1, a + 6], [a + 1, a + 7, a + 6]]
        return P, np.asarray(F)
    brim = RD.flat_panels({"Hair": _mesh(*quad(0.10, 0.08, 0.12))}, sP, sF, K, L)
    strip = RD.flat_panels({"HairCards": _mesh(*quad(0.018, 0.10, 0.12))}, sP, sF, K, L)
    assert brim["count"] == 1 and brim["panels"][0]["width_mm"] > 30
    assert strip["count"] == 0


def _cap():
    P, F = _sphere(0.09, n=28, top_only=True)
    atlas = {"size": (1024, 2048), "tile": (128, 512)}
    return CD.cap_mesh(P, F, K, 0, atlas), (P, F), atlas


def test_the_old_hairline_is_a_comb_and_the_natural_one_is_not():
    cap, head, atlas = _cap()
    L = RD.limits({})
    for natural, want in ((False, True), (True, False)):
        fr = CD.hairline_strips(cap, head, K, atlas, 0, np.random.default_rng(3), natural=natural)
        M = {"HairCards": {"P": fr["P"], "F": fr["F"]}}
        r = RD.hairline_evenness(M, head[0], head[1], K, L)
        assert r["judged"], r
        assert r["comb"] is want, (natural, r)


def test_inner_cap_lies_inside_the_hair():
    sP, sF = _sphere(0.09, top_only=True)
    oP, oF = _sphere(0.105)
    ic = CD.inner_cap(sP, sF, oP, oF, K, [60, 40, 30])
    r = np.linalg.norm(ic["P"], axis=1)
    assert (r > 0.0912).all() and (r < 0.0918).all()           # 1.5 mm over the skin, well under the hair
    assert ic["material_name"] == CD.INNER_CAP_NAME and ic["anisotropy"] is None


def test_chalk_head_by_distance_from_the_subject_skin():
    L = RD.limits({})
    pale = {"judged": True, "lab": [84.3, 5.8, 11.0], "chroma": 12.5}
    assert RD.is_chalk(pale, L, [178, 126, 95])[0]
    assert not RD.is_chalk({"judged": True, "lab": [62.0, 18.0, 17.0], "chroma": 24.8}, L, [185, 128, 115])[0]


def test_the_groom_bakes_onto_the_cap():
    sP, sF = _sphere(0.09, top_only=True)
    oP, oF = _sphere(0.105)
    ic = CD.inner_cap(sP, sF, oP, oF, K, [60, 40, 30])
    # strands running down the sides, 3 mm over the cap
    th = np.linspace(0.05, 1.4, 40)
    strands = [np.c_[0.093 * np.sin(th) * np.cos(a), 0.093 * np.cos(th), 0.093 * np.sin(th) * np.sin(a)]
               for a in np.linspace(0, 2 * np.pi, 120, endpoint=False)]
    b = CD.bake_groom(ic, strands, K, [60, 40, 30])
    im = np.asarray(b["colour"]).astype(float)
    assert b["res"]["baked"]["texels_with_a_strand"] > 0.3
    assert im.std() > 3.0                                     # lines, not one flat colour
    assert len(b["UV"]) == len(b["P"]) and b["F"].max() < len(b["P"])


def test_the_drape_lies_only_where_the_model_has_hair():
    hP, hF = _sphere(0.09, n=28)
    # a cap whose hairline dips from the brow to the nape, like a real one
    cen = hP[hF].mean(1)
    sF = hF[cen[:, 1] > 0.035 * cen[:, 2] / 0.09]
    used = np.unique(sF)
    remap = -np.ones(len(hP), np.int64)
    remap[used] = np.arange(len(used))
    atlas = {"size": (1024, 2048), "tile": (128, 512)}
    cap = CD.cap_mesh(hP[used], remap[sF], K, 0, atlas)
    # the generated model's hair: a shell 6 mm off the head over both sides
    sP, _ = _sphere(0.096, n=40)
    side_hair = sP[np.abs(sP[:, 0]) > 0.04]
    got = CD.temple_drape(cap, (hP, hF), K, atlas, 0, np.zeros(3), side_hair, np.random.default_rng(1))
    bare = CD.temple_drape(cap, (hP, hF), K, atlas, 0, np.zeros(3), side_hair + np.array([0, 0.5, 0]),
                           np.random.default_rng(1))
    assert got["strips"] > 0, got.get("left_out")
    assert bare["strips"] == 0
    # behind: a curtain over the nape where the model's hair hangs there, none where it has none
    back_hair = sP[(sP[:, 2] < -0.02) & (sP[:, 1] < 0.03)]
    nape = CD.temple_drape(cap, (hP, hF), K, atlas, 0, np.zeros(3), back_hair, np.random.default_rng(1), where="nape")
    assert nape["strips"] > 0, nape.get("left_out_where_the_model_has_no_hair")
    assert nape["P"][:, 2].max() < 0.01           # all of it behind
    none = CD.temple_drape(cap, (hP, hF), K, atlas, 0, np.zeros(3), back_hair + np.array([0, 0.5, 0]),
                           np.random.default_rng(1), where="nape")
    assert none["strips"] == 0


def test_the_crown_field_smooths_banded_heights_and_lifts_what_lies_under():
    hP, hF = _sphere(0.09, n=40)
    top = hP[hP[:, 1] > 0.05]
    # strips in bands across the crown, alternately 3 mm and 12 mm over the scalp: the shingles of a real cut
    h = np.where((np.floor((top[:, 2] + 0.1) / 0.012) % 2) == 0, 0.003, 0.012)
    crown = top[np.argmax(top[:, 1])]
    f = CD.CrownField(top, h, crown, 0.001)
    H = f.H(top)
    ok = np.isfinite(H) & (f.weight(top) == 1.0)
    want = H + np.clip(h - H, -0.0015, 0.0015)
    # within the crown, neighbouring strips end up within 4 mm of each other
    from scipy.spatial import cKDTree
    pts = top[ok]
    pairs = cKDTree(pts).query_pairs(0.006, output_type="ndarray")
    assert np.abs(want[ok][pairs[:, 0]] - want[ok][pairs[:, 1]]).max() < 0.004
    # the cap (1.5 mm) is lifted to about 3 mm under the field at the crown, not at all far from it
    up = f.lift(top, np.full(len(top), 0.0015), 3.0, 0.0)
    assert up[ok].max() > 0.002
    far = np.array([[0.0, -0.09, 0.0]])
    assert f.lift(far, np.array([0.0015]), 3.0, 0.0)[0] == 0.0


def test_a_coil_is_judged_by_its_own_size_at_the_crown():
    # two flat sheets over the crown, one 8 mm higher than the other, meeting in a 120 mm line
    def sheet(x0, x1, y):
        g = np.linspace(-0.06, 0.06, 13)
        gx = np.linspace(x0, x1, 7)
        X, Z = np.meshgrid(gx, g)
        P = np.c_[X.ravel(), np.full(X.size, y), Z.ravel()]
        F = []
        for i in range(12):
            for j in range(6):
                a = i * 7 + j
                F += [[a, a + 7, a + 1], [a + 1, a + 7, a + 8]]
        return P, np.asarray(F)
    Pa, Fa = sheet(-0.06, 0.0, 0.1)
    Pb, Fb = sheet(0.0, 0.06, 0.108)
    P, F = np.concatenate([Pa, Pb]), np.concatenate([Fa, Fb + len(Pa)])
    M = {"HairCards": {"P": P, "F": F, "UV": np.zeros((len(P), 2))}}
    L = RD.limits({})
    crown = np.array([0.0, 0.1, 0.0])
    plain = RD.crown_step(M, crown, K, L)
    assert plain["longest_step_line_mm"] > L["crown_line_mm"], plain
    coil = RD.crown_step(M, crown, K, {**L, "crown_step_mm": 10.4})
    assert coil["longest_step_line_mm"] <= L["crown_line_mm"], coil


def test_raising_the_cap_never_opens_its_seams():
    # a cap split into two charts down the middle (its seam vertices duplicated, as the bake leaves them)
    sP, sF = _sphere(0.0915, top_only=True)
    left = sP[sF].mean(1)[:, 0] < 0
    P = np.concatenate([sP, sP])
    F = np.concatenate([sF[left], sF[~left] + len(sP)])
    cap = {"P": P, "F": F, "res": {}}
    hP, hF = _sphere(0.09, n=28)
    top = hP[hP[:, 1] > 0.04]
    h = np.where((np.floor((top[:, 2] + 0.1) / 0.012) % 2) == 0, 0.003, 0.012)
    f = CD.CrownField(top, h, top[np.argmax(top[:, 1])], 0.001)
    out = CD.raise_cap(cap, f, (hP, hF), np.zeros(3), K)
    assert out["res"]["crown_raised"] > 0
    # every position that was shared is still shared
    moved = np.linalg.norm(out["P"][: len(sP)] - out["P"][len(sP):], axis=1)
    assert moved.max() < 1e-9


def test_a_curl_cut_s_holes_between_coils_are_not_steps():
    # a sheet over the crown cut by narrow slots (the gaps between two curly strips, 2.5 mm across, crown-long) with a
    # sheet 15 mm further in
    g = np.linspace(-0.07, 0.07, 57)
    X, Z = np.meshgrid(g, g)
    keep = (np.round(X / 0.0025).astype(int) % 8) != 0
    def grid(y, mask):
        P = np.c_[X.ravel(), np.full(X.size, y), Z.ravel()]
        F = []
        for i in range(56):
            for j in range(56):
                a = i * 57 + j
                if mask[i, j]:
                    F += [[a, a + 57, a + 1], [a + 1, a + 57, a + 58]]
        return P, np.asarray(F)
    Pa, Fa = grid(0.1, keep)
    Pb, Fb = grid(0.085, np.ones_like(keep))
    M = {"HairCards": {"P": np.concatenate([Pa, Pb]), "F": np.concatenate([Fa, Fb + len(Pa)]),
                       "UV": np.zeros((len(Pa) + len(Pb), 2))}}
    L = RD.limits({})
    crown = np.array([0.0, 0.1, 0.0])
    plain = RD.crown_step(M, crown, K, {**L, "crown_step_mm": 10.4})
    assert plain["longest_step_line_mm"] > L["crown_line_mm"], plain
    coil = RD.crown_step(M, crown, K, {**L, "crown_step_mm": 10.4, "crown_coil_mm": 10.4})
    assert coil["longest_step_line_mm"] <= L["crown_line_mm"], coil


if __name__ == "__main__":        # build P: run as a script (finish_test and test_all run each test file so)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from _quick import run
    sys.exit(run(globals()))
