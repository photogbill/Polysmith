"""Build Q (the first subject closes): what each block added, on made data. Quick; no engine, no Blender."""
from __future__ import annotations

import numpy as np


# ------------------------------------------------------------------------------------------------ Q1.2, Q1.4
def _sheet(n=256):
    ys, xs = np.mgrid[0:n, 0:n]
    tx = {"ys": ys.ravel(), "xs": xs.ravel()}
    return tx, ys.ravel(), xs.ravel(), n


def test_carried_colour_has_no_rings_and_make_up_is_not_carried():
    from polysmith.head import bake as B
    tx, ys, xs, n = _sheet()
    skin = np.array([210.0, 165.0, 145.0])
    violet = np.array([150.0, 105.0, 170.0])
    pc = np.tile(skin, (n * n, 1)) + (xs[:, None] / n) * np.array([12.0, 8.0, 6.0])     # skin with a slow gradient
    seen = xs < 60
    make_up = seen & (xs >= 50) & (ys > 100) & (ys < 160)                                # a violet band at the seen edge
    pc[make_up] = violet
    weight = seen.astype(np.float32)
    out, reach = B._carry_seen(tx, pc.astype(np.float32), B.carry_weight(pc, weight), n, n)
    img = out.reshape(n, n, 3)
    # no step between two neighbours anywhere past the seen edge (a ring's edge was 6 to 20 levels)
    far = img[:, 64:200]
    assert float(np.abs(np.diff(far, axis=1)).max()) < 2.0, float(np.abs(np.diff(far, axis=1)).max())
    assert float(np.abs(np.diff(far, axis=0)).max()) < 2.0
    # beside the violet band the carried colour is skin, not violet
    beside = img[130, 70]
    assert np.linalg.norm(beside - skin) < 25 and beside[0] > beside[2] + 30, beside
    # and it reaches further the further it came
    r = reach.reshape(n, n)
    assert r[128, 62] < r[128, 120] <= r[128, 200]


def test_carry_weight_keeps_skin_in_shade_and_drops_make_up():
    from polysmith.head import bake as B
    pc = np.tile(np.array([[210.0, 165.0, 145.0]]), (400, 1))
    pc[200:300] *= 0.45                                          # the same skin in deep shade (beside a nostril)
    pc[300:] = (150.0, 105.0, 170.0)                             # violet eye shadow
    w = B.carry_weight(pc, np.ones(400, np.float32))
    assert w[:200].min() > 0.95 and w[200:300].min() > 0.6 and w[300:].max() < 0.05, (w[200:300].min(), w[300:].max())


# ------------------------------------------------------------------------------------------------ Q1.6
def _egg():
    th, ph = np.meshgrid(np.linspace(0, np.pi, 50), np.linspace(0, 2 * np.pi, 50))
    y = np.cos(th) * 1.295 + 0.115                                # the eyes at 0, the chin at -1.18, the crown at 1.41
    return np.stack([np.sin(th) * np.cos(ph) * 0.8, y, np.sin(th) * np.sin(ph)], -1).reshape(-1, 3)


def test_a_tall_skull_is_brought_to_the_eyes_half_way_and_the_face_is_not_moved():
    from polysmith.head.under_hair import settle_cranium
    P = _egg()
    Q, num = settle_cranium(P, np.arange(len(P)), 0.0, -1.18, 0.62)
    assert num["moved"] and abs(num["eyes_at_share_of_head"] - 0.5) < 0.005, num
    low = P[:, 1] <= 0.62
    assert np.abs(Q[low] - P[low]).max() == 0.0                    # nothing under the top of the forehead
    assert np.allclose(Q[:, [0, 2]], P[:, [0, 2]])                 # heights only
    o = np.argsort(P[:, 1])
    assert (np.diff(Q[o, 1]) >= -1e-9).all()                       # no fold
    # the move eases in: just over the line it is small
    just = (P[:, 1] > 0.62) & (P[:, 1] < 0.70)
    assert np.abs(Q[just, 1] - P[just, 1]).max() < 0.02


def test_a_skull_within_range_is_left_alone():
    from polysmith.head.under_hair import settle_cranium
    P = _egg()
    P[:, 1] = np.where(P[:, 1] > 0, P[:, 1] * (1.2 / 1.41), P[:, 1])       # the crown 1.2 over the eyes: 1.017 of the face
    Q, num = settle_cranium(P, np.arange(len(P)), 0.0, -1.18, 0.62)
    assert not num["moved"] and Q is P or np.array_equal(Q, P)


# ------------------------------------------------------------------------------------------------ Q1.1
def test_the_eye_shell_and_the_painted_white_are_one_colour():
    from polysmith.head import export as X
    lin = np.array(X._linear(X.SCLERA_WHITE))
    back = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055)
    assert np.abs(back - np.array(X.SCLERA_WHITE)).max() < 0.002
    assert max(X.SCLERA_WHITE) < 0.8                               # not the paper white a lit eye stared with


# ------------------------------------------------------------------------------------------------ Q3.1
def _grid(nx, ny, x0, y0, z, step=0.01):
    xs, ys = np.meshgrid(np.arange(nx + 1) * step + x0, np.arange(ny + 1) * step + y0)
    P = np.stack([xs.ravel(), ys.ravel(), np.full(xs.size, z)], 1)
    F = []
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i
            F += [[a, a + 1, a + nx + 2], [a, a + nx + 2, a + nx + 1]]
    return P, np.array(F)


def test_an_emblem_in_the_hairs_colour_is_not_hair_and_a_loose_piece_is_dropped():
    from polysmith.body import mend
    # a back sheet of hair on dark clothing; a front panel (light) with a violet round in it; a loose violet flap
    Pb, Fb = _grid(20, 20, -0.1, 1.2, -0.12)                    # behind: clothing with hair in its middle
    Pf, Ff = _grid(12, 12, -0.06, 1.25, 0.15)                   # in front: the pale panel with the emblem
    Pl, Fl = _grid(2, 2, 0.10, 1.30, 0.14)                      # joined to nothing
    P = np.vstack([Pb, Pf, Pl])
    F = np.vstack([Fb, Ff + len(Pb), Fl + len(Pb) + len(Pf)])
    cen = P[F].mean(1)
    C = np.full((len(F), 3), 20.0)                              # dark clothing
    nb, nf = len(Fb), len(Ff)
    hair = np.zeros(len(F), bool)
    back_hair = (np.abs(cen[:nb, 0]) < 0.06) & (cen[:nb, 1] > 1.25)
    hair[:nb] = back_hair
    C[nb:nb + nf] = (130.0, 130.0, 128.0)                       # the panel
    gem = np.hypot(cen[nb:nb + nf, 0], cen[nb:nb + nf, 1] - 1.31) < 0.03
    C[nb:nb + nf][gem] = (150.0, 110.0, 170.0)
    hair[nb:nb + nf] = gem
    hair[nb + nf:] = True
    B = {"P": P, "F": F}
    out, drop, info = mend.hair_pieces(B, C, hair)
    assert out[:nb].sum() == back_hair.sum()                    # the hair behind is the hair
    assert not out[nb:nb + nf].any() and len(info["emblems"]) == 1, info      # the gem is left as made
    assert drop[nb + nf:].all() and not drop[:nb + nf].any()    # the loose flap goes
    # the same gem on dark clothing, in front, is a lock lying on the clothes: still hair
    C2 = C.copy()
    C2[nb:nb + nf][~gem] = (20.0, 20.0, 20.0)
    out2, _, info2 = mend.hair_pieces(B, C2, hair)
    assert out2[nb:nb + nf][gem].all() and not info2["emblems"]


# ------------------------------------------------------------------------------------------------ Q3.3
def _tube(sides, rings, radius, length):
    a = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    P = np.array([[radius * np.cos(x), y, radius * np.sin(x)] for y in np.linspace(0, length, rings + 1) for x in a])
    F = []
    for j in range(rings):
        for i in range(sides):
            p, q = j * sides + i, j * sides + (i + 1) % sides
            F += [[p, q, q + sides], [p, q + sides, p + sides]]
    F = np.array(F)
    N = P * [1, 0, 1]
    N /= np.linalg.norm(N, axis=1, keepdims=True)
    return P, N, F


def test_a_turn_is_a_facet_by_the_step_its_outline_makes_not_by_its_angle_alone():
    from polysmith.body import surface as su
    # a tube of 12 flat sides 5 cm wide: every outline shows its corners (a step of 3 mm): faceted, and it fails
    P, N, F = _tube(12, 6, 0.10, 0.3)
    coarse = su.facets(P, N, F, np.zeros(len(F), int))
    assert coarse["geometry_facet_share"] > 0.9 and any("faceted in its shape" in f for f in coarse["fails"]), coarse
    # the same 30 degree turns on a tube 4 mm across (sides 1 mm wide): no still can show them; said as turns
    P, N, F = _tube(12, 6, 0.002, 0.006)
    fine = su.facets(P, N, F, np.zeros(len(F), int))
    assert fine["geometry_facet_share"] < 0.05 and fine["geometry_turn_share"] > 0.9, fine
    assert not any("faceted in its shape" in f for f in fine["fails"])


# ------------------------------------------------------------------------------------------------ Q4.2
def test_a_target_of_another_size_is_laid_on_the_fitted_head_and_one_that_lies_on_it_is_left():
    from polysmith.head import under_hair as uh
    rng = np.random.default_rng(4)
    B = rng.normal(0, 0.05, (120, 3))                              # the fitted head's face points
    th = np.radians(6.0)
    R = np.array([[np.cos(th), 0, np.sin(th)], [0, 1, 0], [-np.sin(th), 0, np.cos(th)]])
    A = (B - [0.01, 0.02, 0.0]) @ R / 0.79                         # the target: 1.27 times the size, turned, moved
    vid = np.arange(120)
    o = uh.target_onto_head(A, np.ones(120), B, vid, np.ones(120), 500.0)
    assert o is not None and abs(o["scale"] - 0.79) < 1e-3 and o["face_points_off_mm"]["after"] < 0.01, o
    placed = o["scale"] * A @ np.asarray(o["R"]).T + np.asarray(o["t"])
    assert np.abs(placed - B).max() < 1e-6
    assert uh.target_onto_head(B + 0.001, np.ones(120), B, vid, np.ones(120), 500.0) is None


if __name__ == "__main__":
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from _quick import run
    sys.exit(run(globals()))
