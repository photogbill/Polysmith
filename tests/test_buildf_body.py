"""Block C of build F (the body's surface and its shoulders), quick tests: numpy only. Run: python tests/test_buildf_body.py

  facets      a smooth cylinder passes C1; the same cylinder flat-shaded (each face its own normals) fails it in
              shading; a coarse cylinder of few sides fails it in shape; smooth_normals mends the flat one
  shoulders   a straight cone from the neck to the shoulder fails C3; a trapezius (steep, then flat) passes
  real        (only where this computer has the first subject's whole-person run) its body measured, then mended by
              smooth_normals, numbers printed
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402


def _cyl(sides=96, rings=40, r=0.05, h=0.3):
    th = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    zs = np.linspace(0, h, rings)
    P = np.array([[r * np.cos(a), z, r * np.sin(a)] for z in zs for a in th])
    F = []
    for i in range(rings - 1):
        for j in range(sides):
            a, b = i * sides + j, i * sides + (j + 1) % sides
            c, d = a + sides, b + sides
            F += [[a, c, b], [b, c, d]]
    F = np.asarray(F)
    N = P.copy()
    N[:, 1] = 0
    N /= np.linalg.norm(N, axis=1, keepdims=True)
    return P, N, F


def _flat(P, F):
    """Each face its own three vertices and its own normal: flat shading."""
    P2 = P[F].reshape(-1, 3)
    F2 = np.arange(len(P2)).reshape(-1, 3)
    fn = np.cross(P2[F2[:, 1]] - P2[F2[:, 0]], P2[F2[:, 2]] - P2[F2[:, 0]])
    fn /= np.linalg.norm(fn, axis=1, keepdims=True)
    return P2, np.repeat(fn, 3, axis=0), F2


def test_facets():
    from polysmith.body import surface as su
    P, N, F = _cyl()
    M = np.zeros(len(F), int)
    ok = su.facets(P, N, F, M)
    assert not ok["fails"], ok
    Pf, _Nf, Ff = _cyl(sides=24, rings=40)
    P2, N2, F2 = _flat(Pf, Ff)                                  # 15 degrees between faces round it, flat-shaded
    flat = su.facets(P2, N2, F2, np.zeros(len(F2), int))
    assert any("shading" in f for f in flat["fails"]), flat
    Pc, Nc, Fc = _cyl(sides=10, rings=200)
    coarse = su.facets(Pc, Nc, Fc, np.zeros(len(Fc), int))
    assert any("shape" in f for f in coarse["fails"]), coarse
    N3 = su.smooth_normals(P2, F2, np.zeros(len(F2), int))
    mended = su.facets(P2, N3, F2, np.zeros(len(F2), int))
    assert not any("shading" in f for f in mended["fails"]), mended
    rng = np.random.default_rng(2)                              # a crumpled surface: smoothing passes it in shape
    Pn = P + rng.normal(0, 0.0015, P.shape)
    crumpled = su.facets(Pn, N, F, M)
    Ps = su.taubin(Pn, F, np.zeros(len(Pn), bool), rounds=20)
    smooth = su.facets(Ps, N, F, M)
    assert crumpled["geometry_facet_share"] > smooth["geometry_facet_share"] * 2, (crumpled, smooth)


def test_shoulders():
    from polysmith.body import surface as su
    xs = np.linspace(0.05, 0.20, 60)
    pts = []
    for x in xs:
        for z in (-0.05, 0.0, 0.05):
            pts.append([x, 1.45 - 0.6 * (x - 0.05), z])                    # a cone: one slope
    cone = su.shoulder_profile(np.asarray(pts), 0.05, 0.20, 1.45)
    assert cone["fails"], cone
    pts = []
    for x in xs:
        u = (x - 0.05) / 0.15
        y = 1.45 - 0.15 * (1 - (1 - min(u, 1.0)) ** 2.5)                               # steep off the neck, flat by the shoulder
        for z in (-0.05, 0.0, 0.05):
            pts.append([x, y, z])
    trap = su.shoulder_profile(np.asarray(pts), 0.05, 0.20, 1.45)
    assert not trap["fails"], trap


def test_real():
    import glob
    p = ROOT / "local" / "head_subject.json"
    runs = sorted(glob.glob(str(ROOT / "work" / "person_p4test_*" / "stages" / "*_body_lod" / "model.glb")))
    if not p.is_file() or not runs:
        print("  (skipped: no whole-person run on this computer)")
        return
    from polysmith.body import surface as su
    b = su.body_prims(runs[-1])
    f = su.facets(b["P"], b["N"], b["F"], b["M"])
    N = su.smooth_normals(b["P"], b["F"], b["M"])
    g = su.facets(b["P"], N, b["F"], b["M"])
    print(f"  {Path(runs[-1]).parent.name}: shading facets {f['shading_facet_share']} -> {g['shading_facet_share']}, "
          f"shape {f['geometry_facet_share']}; fails before {len(f['fails'])}, after {len(g['fails'])}")



def test_yoke():
    """C3: MakeHuman's own base body is no funnel; a round cone of a neck flaring to the shoulders is, and flattening it
    brings it under the limit."""
    import numpy as np
    from polysmith.body import surface as su
    base = ROOT / "templates" / "makehuman" / "files" / "mpfb2" / "3dobjs" / "base.obj"
    if base.is_file():
        from polysmith.head.template_mh import read_obj
        v, _, tri, _, grp = read_obj(base)
        v = v * 0.1
        v[:, 1] -= v[tri[grp == "body"]].reshape(-1, 3)[:, 1].min()

        def c(gname):
            return v[np.unique(tri[grp == gname])].mean(0)
        B = v[np.unique(tri[grp == "body"])]
        neck, head = c("joint-neck"), c("joint-head")
        sh = float(np.mean([c("joint-l-shoulder")[1], c("joint-r-shoulder")[1]]))
        y = su.yoke_flare(B, neck, sh, top_y=float(neck[1] + 0.75 * (head[1] - neck[1])))
        print(f"  MakeHuman's base body: {y.get('flare')}")
        assert y["measured"] and not y["fails"]
    # a funnel: round sections flaring from 4.5 cm to 13 cm radius over 10 cm of height
    th = np.linspace(0, 2 * np.pi, 120, endpoint=False)
    pts = []
    for i, h in enumerate(np.linspace(1.50, 1.36, 30)):
        r = 0.045 + 0.085 * i / 29
        pts.append(np.c_[r * np.cos(th), np.full_like(th, h), r * np.sin(th)])
    P = np.concatenate(pts)
    neck = np.array([0.0, 1.40, 0.0])
    y = su.yoke_flare(P, neck, 1.35, top_y=1.49)
    print(f"  a funnel: {y.get('flare')}")
    assert y["measured"] and y["fails"]
    r = su.flatten_yoke({"m": P}, neck, 1.35, 1.49)
    y2 = su.yoke_flare(r["meshes"]["m"], neck, 1.35, top_y=1.49)
    print(f"  flattened: {y2.get('flare')}")
    assert not y2["fails"]


if __name__ == "__main__":
    bad = 0
    for k, fn in list(globals().items()):
        if k.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"ok    {k}")
            except Exception as e:  # noqa: BLE001
                bad += 1
                import traceback
                traceback.print_exc()
                print(f"FAIL  {k}: {e}")
    sys.exit(1 if bad else 0)
