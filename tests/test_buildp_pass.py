"""Build P, the pass after P0 (docs/BUILD_PASS.md, the note of 2026-12-13 at its foot). Quick tests, each against a
fixture in tests/fixtures/look/ or a figure made here. Run: python tests/test_buildp_pass.py

  black clothes   a still of a figure in black clothes is not a black still: black is judged where the surface's own
                  colour is not black (the same still judged the old way fails); a skin drawn black still fails
  pinched loop    an open edge pinched at one point is still walked round as one loop (the collar's stitch)
  dress           the collar wears the clothing that goes round it, not a pale panel its column lands on
  renamed body    a node Blender renamed (Body.001) is still the body for the yoke's measure
  hands' tone     hands.paint takes the tone skin.body gave the body, not the newest skin asset of the head, and
                  tones a hand without turning its pale texels blue-white or past white
  uv at one       a picture coordinate of exactly 1 stays at the sheet's far edge
  nose base       head.fit carries the template's own nose base (as shipped) when the portrait leads the fit
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
FIX = Path(__file__).parent / "fixtures" / "look"


# ------------------------------------------------------------------------------------------------ R0.2, black clothes
def test_black_clothes_are_not_a_black_still():
    from polysmith.look import picture as pic
    lit, own = FIX / "body_dark_clothes_lit.png", FIX / "body_dark_clothes_own_colour.png"
    old = pic.check(lit, "chest_close_front")
    assert any("black still" in f for f in old["fails"]), old          # the number that failed a good still
    new = pic.check(lit, "chest_close_front", own_colour=own)
    assert not new["fails"], new
    assert new["own_colour"]["black_by_own_colour"] > 0.05, new


def test_a_skin_drawn_black_still_fails_with_its_own_colour():
    from polysmith.look import picture as pic
    a = np.full((200, 200, 3), (52, 54, 60), np.uint8)                 # the set's background
    own = a.copy()
    a[40:160, 40:160] = 3                                              # drawn black ...
    own[40:160, 40:160] = (194, 150, 130)                              # ... where the surface is skin
    r = pic.check(a, "cheek_close", own_colour=own)
    assert any("black still" in f for f in r["fails"]), r


# ------------------------------------------------------------------------------------------------ the collar's stitch
def test_a_loop_pinched_at_one_point_is_walked_round_once():
    from polysmith.body import mend
    # a figure eight: two triangles of points meeting at point 0
    edges = np.array([[0, 1], [1, 2], [2, 0], [0, 3], [3, 4], [4, 0]])
    o = mend._order(edges, 5)
    assert o is not None and len(o) == 6 and sorted(set(o.tolist())) == [0, 1, 2, 3, 4]
    assert (o == 0).sum() == 2
    assert mend._order(np.array([[0, 1], [1, 2]]), 3) is None        # an open run is not a loop


def test_the_collar_wears_the_clothing_round_it_not_the_panel():
    from polysmith.body import mend
    # a ring of body faces round a rim: three quarters dark clothing, a quarter a pale panel
    n = 120
    ang = np.linspace(-np.pi, np.pi, n, endpoint=False)
    P, F, C = [], [], []
    for i, a in enumerate(ang):
        b = ang[(i + 1) % n]
        k = len(P)
        P += [[0.15 * np.sin(a), 1.30, 0.15 * np.cos(a)], [0.15 * np.sin(b), 1.30, 0.15 * np.cos(b)],
              [0.15 * np.sin(a), 1.28, 0.15 * np.cos(a)]]
        F.append([k, k + 1, k + 2])
        C.append([225, 220, 228] if abs(a) < np.pi / 4 else [22, 22, 23])
    B = {"P": np.array(P, float), "F": np.array(F, np.int64)}
    rim = np.c_[0.15 * np.sin(ang), np.full(n, 1.31), 0.15 * np.cos(ang)]
    d = mend._dress_faces(B, np.array(C, float), np.ones(n, bool), rim)
    assert d is not None and np.array(C)[d["faces"]].max() < 60, d
    assert d["lab"][0] < 15 and 0.6 < d["share_of_the_band"] < 0.9


# ------------------------------------------------------------------------------------------------ the yoke's measure
def test_a_renamed_body_node_is_still_the_body():
    from polysmith.body import surface as su
    assert su.mesh_base_name("Body.001") == "Body" and su.mesh_base_name("Body") == "Body"
    assert su.mesh_base_name("Body_LOD1") == "Body_LOD1"              # a level is not the body's own surface

    class G:
        j = {"nodes": [{"name": "Body.001", "mesh": 0}, {"name": "Body_LOD1", "mesh": 1}],
             "meshes": [{"name": "Body", "primitives": [{"attributes": {"POSITION": 0}}]},
                        {"name": "Body_LOD1", "primitives": [{"attributes": {"POSITION": 1}}]}]}

        @staticmethod
        def accessor(i):
            return np.full((4 if i == 0 else 2, 3), float(i))
    P = su.named_positions(G())
    assert len(P) == 4 and (P == 0).all()


# ------------------------------------------------------------------------------------------------ the hands
def test_the_hands_take_the_tone_skin_body_gave_the_body():
    from polysmith.ops_body_mend import _skin_body_tone_from
    rec = {"stages": [{"op": "skin.body", "params": {"tone_from": "a_skin_asset"}},
                      {"op": "hands.paint", "params": {"tone_from": None}}]}
    assert _skin_body_tone_from(rec) == "a_skin_asset"
    assert _skin_body_tone_from({"stages": [{"op": "skin.body", "params": {}}]}) is None


def test_a_picture_coordinate_of_one_stays_at_the_far_edge():
    from polysmith.body import look_body as lb
    u = lb.uv_tile(np.array([0.0, 0.5, 1.0, 1.25, -0.25]))
    assert np.allclose(u, [0.0, 0.5, 1.0, 0.25, 0.75]), u


def test_a_hand_toned_paler_keeps_its_highlights_warm_and_unclipped():
    from polysmith.body import look_body as lb
    from polysmith.ops_body_mend import tone_onto
    px = np.array([[200, 150, 110]] * 90 + [[240, 230, 222]] * 10, float)     # skin, and a pale highlight on it
    L2 = lb.lab(px)
    med2 = np.median(L2, 0)
    target = np.array([72.9, 13.3, 14.9])
    L3 = tone_onto(L2, med2, target)
    assert np.allclose(np.median(L3, 0), target, atol=0.5), np.median(L3, 0)
    hi = L3[-1]
    assert hi[0] < 100.0 and hi[2] >= 0.0, hi                          # not past white, not turned blue
    old = L2[-1] + target - med2                                         # the plain shift it replaces
    assert old[2] < -5.0, old


# ------------------------------------------------------------------------------------------------ the nose (P1.3)
def test_the_fit_carries_the_templates_own_nose_base_on_the_portrait_route():
    src = (ROOT / "polysmith" / "head" / "fit.py").read_text(encoding="utf-8")
    assert "P_neutral = t[\"P\"].copy()" in src and "P_base = apply(s, R, tvec, P_neutral)" in src
    assert "Ar = np.c_[P_base[skin_idx][ring]" in src


# ------------------------------------------------------------------------- the faceted chest (P3.3): body.surface refine
def _sheet(P, F):
    n = len(P)
    return {"P": np.asarray(P, float), "N": np.tile([0.0, 0.0, 1.0], (n, 1)), "UV": np.asarray(P, float)[:, :2].copy(),
            "J": np.zeros((n, 4), np.int64), "W": np.tile([1.0, 0, 0, 0], (n, 1)), "F": np.asarray(F, np.int64),
            "fm": np.zeros(len(F), np.int64), "mesh": "Body"}


def _tube(sides=20, rows=6, r=0.05):
    P, F = [], []
    for j in range(rows):
        for i in range(sides):
            a = 2 * np.pi * i / sides
            P.append([r * np.cos(a), j * 0.02, r * np.sin(a)])
    for j in range(rows - 1):
        for i in range(sides):
            a, b = j * sides + i, j * sides + (i + 1) % sides
            c, d = a + sides, b + sides
            F += [[a, c, b], [b, c, d]]
    B = _sheet(P, F)
    B["N"] = B["P"] * [1, 0, 1]
    B["N"] /= np.linalg.norm(B["N"], axis=1, keepdims=True)
    return B


def _icosphere(r=0.05):
    t = (1 + 5 ** 0.5) / 2
    V = [[-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0], [0, -1, t], [0, 1, t], [0, -1, -t], [0, 1, -t],
         [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1]]
    F = [[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6],
         [7, 1, 8], [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10],
         [8, 6, 7], [9, 8, 1]]
    V = [list(np.array(v) / np.linalg.norm(v)) for v in V]
    mid = {}
    F2 = []
    for a, b, c in F:                                            # one level of splitting: 80 faces
        m = []
        for u, v in ((a, b), (b, c), (c, a)):
            k = (min(u, v), max(u, v))
            if k not in mid:
                p = np.array(V[u]) + np.array(V[v])
                V.append(list(p / np.linalg.norm(p)))
                mid[k] = len(V) - 1
            m.append(mid[k])
        F2 += [[a, m[0], m[2]], [m[0], b, m[1]], [m[2], m[1], c], [m[0], m[1], m[2]]]
    B = _sheet(np.array(V) * r, F2)
    B["N"] = np.array(V)
    return B


def _mean_turn(P, F):
    from polysmith.body import refine as rf
    _, _, ang, ar = rf.edge_angles(P, F)
    return float((ang * ar).sum() / ar.sum())


def test_refine_makes_a_coarse_ball_rounder_within_its_budget_and_leaves_old_points_and_held_points():
    from polysmith.body import refine as rf
    B = _icosphere()
    P0 = B["P"].copy()
    held = np.zeros(len(P0), bool)
    held[0] = True                                              # one point held: a hand, say
    t0 = _mean_turn(B["P"], B["F"])
    r = rf.refine(B, 2 * len(B["F"]), held)
    assert r["split_edges"] > 0 and r["faces_after"] <= 2 * r["faces_before"], r
    assert np.allclose(B["P"][:len(P0)], P0)                     # the old points do not move
    from polysmith.body import look_body as lb
    assert not lb.boundary_loops(B["P"], B["F"])[0]              # the ball stays closed: no split opens a seam
    assert _mean_turn(B["P"], B["F"]) < t0                       # its faces turn less between them
    rad = np.linalg.norm(B["P"][len(P0):], axis=1)
    assert (rad > 0.05 * np.cos(np.radians(16)) * 1.002).all() and (rad < 0.0505).all(), rad   # on the ball, not the chord
    # no edge from the held point was split: each of its five old edges is still there whole
    nb = {int(v) for f in B["F"] if 0 in f for v in f} - {0}
    assert len({v for v in nb if v < len(P0)}) == 5, sorted(nb)
    assert len(B["J"]) == len(B["P"]) == len(B["UV"]) == len(B["W"]) == len(B["N"])
    assert np.allclose(B["W"].sum(1), 1.0)


def test_refine_by_faces_rounds_a_tube_where_splitting_its_long_edges_cannot():
    from polysmith.body import refine as rf
    from polysmith.body import surface as su
    B, C = _tube(), _tube()
    f0 = su.facets(B["P"], B["N"], B["F"], B["fm"])["geometry_facet_share"]
    rf.refine(B, 4 * len(B["F"]), select="edges")
    rf.refine(C, 4 * len(C["F"]), select="faces")
    fe = su.facets(B["P"], B["N"], B["F"], B["fm"])["geometry_facet_share"]
    ff = su.facets(C["P"], C["N"], C["F"], C["fm"])["geometry_facet_share"]
    assert ff < f0 and ff < fe, (f0, fe, ff)


def test_refine_splits_an_edge_on_both_sides_of_a_picture_seam_at_one_place():
    from polysmith.body import refine as rf
    # two triangles folded 30 degrees along x=0, the fold's two points doubled (a seam: each side its own picture)
    P = [[0, 0, 0], [0, 1, 0], [-1, 0.5, 0], [0, 0, 0], [0, 1, 0], [np.cos(np.radians(30)), 0.5, np.sin(np.radians(30))]]
    B = _sheet(P, [[0, 2, 1], [3, 4, 5]])
    B["UV"][3:] += 5.0
    r = rf.refine(B, 10, select="edges")
    assert r["split_edges"] == 1 and r["new_points"] == 2, r
    a, b = B["P"][-2], B["P"][-1]
    assert np.allclose(a, b), (a, b)                             # one place: nothing opens
    assert abs(B["UV"][-2][0] - B["UV"][-1][0]) > 4.0            # each side keeps its own picture
    C = _sheet(P, [[0, 2, 1], [3, 4, 5]])                         # split by faces: every edge, the fold's at one place
    rf.refine(C, 20)
    from polysmith.body import look_body as lb
    assert sum(len(lp["edges"]) for lp in lb.boundary_loops(C["P"], C["F"])[0]) == 8   # the outline only, nothing inside


def test_soften_spikes_lowers_a_spike_and_leaves_a_crease_and_the_rest():
    from polysmith.body import refine as rf
    n = 21                                                       # the crease runs 0.2 m: a line, not a lump's ridge
    P = [[i * 0.01, j * 0.01, 0.0] for j in range(n) for i in range(n)]
    F = []
    for j in range(n - 1):
        for i in range(n - 1):
            a = j * n + i
            F += [[a, a + 1, a + n], [a + 1, a + n + 1, a + n]]
    P = np.array(P)
    P[2 * n + 2, 2] = 0.02                                       # a spike, 20 mm off a 10 mm grid
    P[:, 2] += np.where(P[:, 0] > 0.1005, (P[:, 0] - 0.1) * np.tan(np.radians(60)), 0.0)   # a crease (60 degrees) at x = 0.1
    B = _sheet(P, F)
    before = B["P"].copy()
    r = rf.soften_spikes(B, move_m=0.012)
    assert r["spikes"] >= 1, r
    assert B["P"][2 * n + 2, 2] < 0.012, B["P"][2 * n + 2]
    moved = np.linalg.norm(B["P"] - before, axis=1)
    assert moved.max() <= 0.012 + 1e-9
    # the spike's foot stands off too, so its rings reach four or five points out; past that nothing moves
    far = np.array([(abs(p[0] - 0.02) > 0.055 or abs(p[1] - 0.02) > 0.055) and abs(p[0] - 0.1) > 0.045 for p in before])
    assert np.allclose(moved[far], 0.0), moved[far].max()        # away from the spike nothing moves
    on_crease = np.abs(before[:, 0] - 0.1) < 1e-9
    assert np.allclose(moved[on_crease], 0.0), moved[on_crease].max()   # nor the crease, within its rings


# ------------------------------------------------------------------- the hands' white flecks: skin.body's retone
def test_a_body_picture_made_paler_does_not_go_to_white_in_its_light_texels():
    from polysmith.skin import body_skin as bs
    from polysmith.skin import layers as L
    rng = np.random.default_rng(3)
    base = np.array([176.0, 120.0, 92.0])
    a = np.clip(base + rng.normal(0, 6, (60, 60, 3)), 0, 255)
    a[::7, ::7] = [226, 196, 178]                                  # the knuckles' light flecks
    paler = L.split(np.array([[[206.0, 160.0, 136.0]]]))
    tone = {k: float(paler[k].ravel()[0]) for k in ("melanin", "blood", "shade")}
    out, said = bs.retone_pixels(a, tone)
    assert said is not None
    assert said["near_white_after"] <= said["near_white_before"] + 0.01, said
    assert np.median(out[..., 0]) > np.median(a[..., 0]) + 10      # it is paler


# ----------------------------------------------------------------- the hands' palms: near white judged on own colour
def test_a_lit_palm_is_not_an_unpainted_patch_but_a_grey_white_patch_still_is(tmp_path):
    import shutil
    from PIL import Image
    from polysmith.body import look_body as lb
    src = ROOT / "tests" / "fixtures" / "look" / "hands_lit"
    lit, own = src / "point_left_palm.png", src / "own_colour" / "point_left_palm.png"
    a = lb._img(lit)
    hand, white, _ = lb.hand_pixels(a)
    assert white.sum() / hand.sum() > 0.03                       # the old measure: the key light's sheen fails it
    d = tmp_path / "solo"
    d.mkdir()
    shutil.copy(lit, d / "point_left_palm.png")                  # without its own-colour copy: judged the old way
    assert lb.hands_stills([d / "point_left_palm.png"])["fails"]
    assert not lb.hands_stills([lit])["fails"]
    # a grey-white patch painted into both: an unpainted patch whatever the light
    e = tmp_path / "patch"
    (e / "own_colour").mkdir(parents=True)
    ys, xs = np.nonzero(hand)
    cy, cx = int(np.median(ys)), int(np.median(xs))
    for s_, d_ in ((lit, e / "point_left_palm.png"), (own, e / "own_colour" / "point_left_palm.png")):
        b = lb._img(s_).copy()
        blob = hand.copy()
        blob[: cy - 40] = False
        blob[cy + 40:] = False
        blob[:, : cx - 40] = False
        blob[:, cx + 40:] = False
        b[blob] = [228, 228, 230]
        Image.fromarray(b.astype(np.uint8)).save(d_)
    assert lb.hands_stills([e / "point_left_palm.png"])["fails"]


# ---------------------------------------------------------------------------- the collar's shelf (P3.2): drawn in
def test_the_collar_is_drawn_in_to_the_line_from_the_neck_to_its_rim():
    from polysmith.body import mend
    na, nt = 24, 7
    a = np.linspace(0, 2 * np.pi, na, endpoint=False)
    t = np.linspace(0, 1, nt)
    rt, yt, rb, yb = 0.06, 1.50, 0.18, 1.38
    P = []
    for ti in t:
        for ai in a:
            r = rt + ti * (rb - rt) + 0.02 * np.sin(np.pi * ti) * (1.0 if np.cos(ai) > 0 else -0.5)   # domed in front
            P.append([r * np.cos(ai), yt + ti * (yb - yt), r * np.sin(ai)])
    B = {"P": np.array(P)}
    w = np.arange(len(P))
    cv = np.arange(len(P))
    free = np.ones(len(P), bool)
    free[:na] = False                                          # the top ring
    free[-na:] = False                                         # the rim
    top = {"P": B["P"][:na].copy()}
    rim = {"P": B["P"][-na:].copy()}
    P0 = B["P"].copy()
    r = mend._unbulge(B, cv, w, free, rim, top)
    assert r and r["points"] > 0, r
    rad = np.linalg.norm(B["P"][:, [0, 2]], axis=1)
    tt = (yt - B["P"][:, 1]) / (yt - yb)
    line = rt + tt * (rb - rt)
    front = np.cos(np.arctan2(B["P"][:, 2], B["P"][:, 0])) > 0
    assert (rad[front] <= line[front] + mend.UNBULGE_KEEP_M + 1e-9).all()     # the dome is gone in front
    assert np.allclose(B["P"][~front], P0[~front])             # behind, already inside the line: not moved
    assert np.allclose(B["P"][:na], P0[:na]) and np.allclose(B["P"][-na:], P0[-na:])   # top and rim stay
    assert np.allclose(B["P"][:, 1], P0[:, 1])                 # drawn in level, toward the neck's axis


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from _quick import run
    sys.exit(run(globals()))
