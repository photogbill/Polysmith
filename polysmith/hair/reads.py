"""Build R, R0.7: does the hair read as hair? Measures that fail what the eye failed in run 20261212-055153 (a helmet
under ribbons), each by name, on the very file the engine draws (Polysmith's own renderer), and two on the engine's
stills (R0.2: black and clipped white inside the subject's outline).

  outline by shell   the share of the hair's outline (a band just inside its silhouette, from six views) where the
                     nearest solid surface is the shell ("Hair") and not a strip. Old route: the generated shell draws
                     the outline (a helmet). Strand first: the strips draw it, the dark cap lies inside.
  flat panels        connected pieces of the hair standing further than a set distance off the skull whose normals all
                     lie within a few degrees of one direction, over a set area and width (a strip is narrower than the
                     width by the tier's own limit, so only a sheet can be a panel). The curl subject's brim.
  hairline evenness  the short strips along the hairline (their root within a few millimetres of the scalp's edge, short):
                     a comb of equal teeth (one length, lying parallel) fails.
  crown step         from straight above, the nearest solid hair over the crown: a line of depth steps longer than a set
                     length; and a sheet's open edge over the crown (the cracked seam along the crown).
  chalk head         the head under the hair carries no skin (its colour near white and grey): the set fails before the
                     hair is judged, unless the run draws the head in the subject's measured skin tone (said so).
  stills             R0.2 on the engine's stills: inside the subject's outline, the share of pixels at black and at
                     clipped white.

Every limit is in hair_sets/hair.json under "reads" (defaults below). Written here; ledger entry polysmith_hair_reads.
The stills' shares use block R0's shared measure (polysmith/look/picture.py) when it is there; the one here is only its
stand-in.
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

from ..geom import cameras
from ..head import render
from . import common as C
from .pictures import cam

log = logging.getLogger("polysmith.hair.reads")

LIMITS = {
    "outline_by_shell_max": 0.15,     # share of the outline band drawn by the shell, worst view
    "outline_band_px": 4,             # the band's width at 256 pixels
    "panel_off_skull_mm": 15.0,       # a face this far off the skull can belong to a panel
    "panel_plane_deg": 14.0,          # its normal within this of the panel's
    "panel_area_cm2": 12.0,           # a panel is at least this big
    "panel_width_mm": 30.0,           # and this wide across (a strip is at most 18 mm)
    "panels_max": 0,
    "hairline_teeth_min": 10,         # fewer short strips at the hairline: not judged (said so)
    "hairline_tooth_mm": 18.0,        # a tooth is a strip no longer than this
    "hairline_root_mm": 4.0,          # with a vertex this close to the scalp's edge
    "hairline_length_cv_min": 0.30,   # a comb: its teeth's lengths vary less than this (coefficient of variation)
    "hairline_angle_min_deg": 12.0,   # and neighbours lie closer to parallel than this (median)
    "crown_radius_mm": 70.0,          # the crown: hair within this of the scalp's highest point, seen from above
    "crown_step_mm": 4.0,             # a depth step between neighbouring pixels
    "crown_line_mm": 30.0,            # a connected line of steps longer than this fails
    "crown_edge_mm": 25.0,            # a sheet's open edge (or colour seam) over the crown longer than this fails
    "crown_seam_de": 10.0,            # the two sides of a colour seam differ by more than this (CIELAB)
    "chalk_lightness_min": 88.0,      # CIELAB: a head lighter than this
    "chalk_chroma_max": 8.0,          # and greyer than this is chalk
    "chalk_skin_de": 20.0,            # or further than this from the subject's own skin (CIELAB distance)
    "still_black_max": 0.05,          # R0.2, inside the subject's outline
    "still_clipped_white_max": 0.02,
}

VIEWS6 = (("front", 0, 0), ("left", 90, 0), ("right", -90, 0), ("back", 180, 0), ("top_back", 180, 55),
          ("top_front", 0, 55))


def limits(set_json: dict | None) -> dict:
    L = dict(LIMITS)
    L.update({k: v for k, v in ((set_json or {}).get("reads") or {}).items() if not k.startswith("_")})
    return L


def _solid(m: dict, cm: dict):
    """(face_at, depth, solid) of one mesh from cam: solid where the nearest face's cut-out (texture alpha times vertex
    alpha) reaches the mesh's cut-off."""
    tex = [np.repeat(m["alpha"][..., None], 3, 2)] if m.get("alpha") is not None else None
    rr = render.render(m["P"], m["F"], cm, m["UV"], tex, np.zeros(len(m["F"]), np.int64))
    ff, dp = rr["face_at"], rr["depth"]
    a = rr["rgb"][..., 0] / 255.0 if tex is not None else np.ones(ff.shape)
    if m.get("vertex_alpha") is not None:
        va = render.render(m["P"], m["F"], cm, colours=np.repeat(m["vertex_alpha"][m["F"]].mean(1, keepdims=True) * 255, 3, 1))
        a = a * va["rgb"][..., 0] / 255.0
    return ff, dp, (ff >= 0) & (a >= m.get("cut", 0.5))


def outline_by_shell(M: dict, head_P, head_F, L: dict, size: int = 256) -> dict:
    shell, cards = M.get("Hair"), M.get("HairCards")
    allP = np.concatenate([m["P"] for m in M.values()] + [head_P])
    c, r = (allP.min(0) + allP.max(0)) / 2, float(np.ptp(allP, 0).max()) * 0.56
    per = {}
    for name, az, el in VIEWS6:
        cm = cam(az, el, c, r, size)
        hf, hd = cameras.id_buffer(head_P, head_F, cm)
        hd = np.where(hf >= 0, hd, np.inf)
        big = np.full((size, size), np.inf)
        sd, cd = big.copy(), big.copy()
        if shell is not None:
            _f, d, s = _solid(shell, cm)
            sd = np.where(s, d, np.inf)
        if cards is not None:
            _f, d, s = _solid(cards, cm)
            cd = np.where(s, d, np.inf)
        front = np.minimum(sd, cd)
        hair = np.isfinite(front) & (front <= hd + 1e-9)
        if hair.sum() < 50:
            continue
        band = hair & ~ndimage.binary_erosion(hair, iterations=int(L["outline_band_px"]))
        by_shell = band & (sd <= cd)
        per[name] = round(float(by_shell.sum() / max(band.sum(), 1)), 3)
    worst = max(per.values()) if per else 0.0
    return {"per_view": per, "worst": worst, "limit": L["outline_by_shell_max"]}


def _adjacency_csr(F: np.ndarray):
    pairs = C.face_adjacency(F)
    n = len(F)
    if not len(pairs):
        return np.zeros(n + 1, np.int64), np.zeros(0, np.int64)
    a = np.r_[pairs[:, 0], pairs[:, 1]]
    b = np.r_[pairs[:, 1], pairs[:, 0]]
    o = np.argsort(a, kind="stable")
    a, b = a[o], b[o]
    ptr = np.r_[0, np.cumsum(np.bincount(a, minlength=n))]
    return ptr, b


def flat_panels(M: dict, skull_P, skull_F, k: float, L: dict) -> dict:
    """Pieces standing off the skull whose normals all lie within panel_plane_deg of one direction (either side)."""
    mm = 0.001 / k
    cosl = np.cos(np.radians(L["panel_plane_deg"]))
    q = C.MeshQuery(skull_P, skull_F)
    found = []
    for mname, m in M.items():
        P, F, _inv = C.weld(m["P"], m["F"], 1e-5 * float(np.ptp(m["P"], 0).max()))
        if len(F) < 2:
            continue
        cen = P[F].mean(1)
        _qp, _f, dist = q.closest(cen, k=6)
        off = dist > L["panel_off_skull_mm"] * mm
        Nf = C.face_normals(P, F)
        A = C.face_areas(P, F)
        ptr, nb = _adjacency_csr(F)
        seen = ~off
        order = np.argsort(-A)
        for s in order:
            if seen[s]:
                continue
            n0 = Nf[s]
            stack, reg = [s], []
            seen[s] = True
            while stack:
                f = stack.pop()
                reg.append(f)
                for g in nb[ptr[f]:ptr[f + 1]]:
                    if not seen[g] and abs(float(Nf[g] @ n0)) >= cosl:
                        seen[g] = True
                        stack.append(g)
            if len(reg) < 3:
                continue
            reg = np.asarray(reg)
            area_cm2 = float(A[reg].sum()) / mm ** 2 / 100.0
            if area_cm2 < L["panel_area_cm2"]:
                continue
            X = cen[reg] - cen[reg].mean(0)
            # the width across: its area over its length along its own long axis (a strip that waves in its own
            # plane keeps a strip's width; a sheet does not)
            ax = np.linalg.svd(X, full_matrices=False)[2][0] if len(X) > 2 else np.array([1.0, 0, 0])
            Vr = P[np.unique(F[reg])] - cen[reg].mean(0)
            length = float(np.ptp(Vr @ ax))
            width_mm = float(A[reg].sum()) / max(length, 1e-12) / mm
            if width_mm < L["panel_width_mm"]:
                continue
            found.append({"mesh": mname, "faces": int(len(reg)), "area_cm2": round(area_cm2, 1),
                          "width_mm": round(width_mm, 1),
                          "off_skull_mm": round(float(np.median(dist[reg])) / mm, 1),
                          "at": np.round(cen[reg].mean(0), 4).tolist()})
    found.sort(key=lambda x: -x["area_cm2"])
    return {"panels": found[:12], "count": len(found), "limit": L["panels_max"]}


def hairline_evenness(M: dict, scalp_P, scalp_F, k: float, L: dict) -> dict:
    """The short strips along the hairline: a comb is many teeth of one length lying parallel (the length's coefficient
    of variation and the median angle between neighbours along the edge); their spacing's variation is reported too."""
    cards = M.get("HairCards")
    mm = 0.001 / k
    loops = C.boundary_loops(scalp_F)
    if cards is None or not loops:
        return {"judged": False, "why": "no strips or no scalp edge"}
    lp = max(loops, key=len)
    E = scalp_P[lp]
    arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(E, axis=0), axis=1))]
    tree = cKDTree(E)
    Fc = cards["F"]
    comp = C.components(len(Fc), C.face_adjacency(Fc))
    pos, lens, dirs = [], [], []
    for b in range(int(comp.max()) + 1 if len(comp) else 0):
        vi = np.unique(Fc[comp == b])
        if len(vi) < 3:
            continue
        V = cards["P"][vi]
        ln = float(np.linalg.norm(np.ptp(V, 0)))
        if ln > L["hairline_tooth_mm"] * mm:
            continue
        d, j = tree.query(V)
        if d.min() > L["hairline_root_mm"] * mm:
            continue
        pos.append(arc[j[np.argmin(d)]])
        lens.append(ln / mm)
        dirs.append(np.linalg.svd(V - V.mean(0), full_matrices=False)[2][0])
    n = len(pos)
    if n < L["hairline_teeth_min"]:
        return {"judged": False, "teeth": n, "why": f"fewer than {L['hairline_teeth_min']} short strips at the hairline"}
    o = np.argsort(pos)
    p = np.asarray(pos)[o] / mm
    D = np.asarray(dirs)[o]
    ang = np.degrees(np.arccos(np.clip(np.abs((D[1:] * D[:-1]).sum(1)), 0, 1)))
    gaps = np.diff(p)
    gaps = gaps[(gaps > 0.2) & (gaps < 20.0)]
    lens = np.asarray(lens)
    lcv = float(lens.std() / max(lens.mean(), 1e-9))
    return {"judged": True, "teeth": n, "length_mean_mm": round(float(lens.mean()), 1), "length_cv": round(lcv, 3),
            "neighbour_angle_median_deg": round(float(np.median(ang)), 1),
            "spacing_mean_mm": round(float(gaps.mean()), 2) if len(gaps) else None,
            "spacing_cv": round(float(gaps.std() / max(gaps.mean(), 1e-9)), 3) if len(gaps) > 3 else None,
            "comb": bool(lcv < L["hairline_length_cv_min"] and float(np.median(ang)) < L["hairline_angle_min_deg"]),
            "limits": {"length_cv_min": L["hairline_length_cv_min"], "angle_min_deg": L["hairline_angle_min_deg"]}}


def crown_step(M: dict, crown_pt, k: float, L: dict, size: int = 384, picture: Path | None = None) -> dict:
    """From straight above: lines of depth steps in the nearest solid hair over the crown."""
    mm = 0.001 / k
    R = L["crown_radius_mm"] * mm
    c = np.asarray(crown_pt, float)
    cm = cam(0, 90, c, R * 1.15, size)
    best = np.full((size, size), np.inf)
    for m in M.values():
        _f, d, s = _solid(m, cm)
        best = np.minimum(best, np.where(s, d, np.inf))
    px = 2 * R * 1.15 / size                      # model units per pixel
    yy, xx = np.mgrid[0:size, 0:size]
    inside = (np.hypot(xx - size / 2, yy - size / 2) * px < R) & np.isfinite(best)
    D = np.where(inside, best, np.nan)
    coil = L.get("crown_coil_mm")
    if coil:
        # a curl cut: a hole smaller than a coil is the space between curls (the cut-out shows hair 10 to 20 mm further
        # in), not a step; deep holes narrower than a coil are closed before the steps are looked for
        k_ = max(3, int(round(coil * mm / px)))
        far = float(np.nanmax(D)) if np.isfinite(D).any() else 0.0
        D = np.where(inside, ndimage.grey_opening(np.where(inside, best, far), size=(k_, k_)), np.nan)
    step = np.zeros_like(inside)
    thr = L["crown_step_mm"] * mm
    for ax in (0, 1):
        g = np.abs(np.diff(D, axis=ax))
        s = np.nan_to_num(g, nan=0) > thr
        if ax == 0:
            step[:-1] |= s
        else:
            step[:, :-1] |= s
    lab, n = ndimage.label(step, structure=np.ones((3, 3)))
    longest = 0.0
    for i in range(1, n + 1):
        ys, xs = np.nonzero(lab == i)
        if len(ys) < 4:
            continue
        ext = float(np.hypot(np.ptp(xs), np.ptp(ys))) * px / mm
        longest = max(longest, ext)
    if picture is not None:
        from PIL import Image
        im = np.full((size, size, 3), 225, np.uint8)
        v = np.where(inside, best, np.nan)
        if np.isfinite(v).any():
            lo, hi = np.nanpercentile(v, 2), np.nanpercentile(v, 98)
            g = np.clip((v - lo) / max(hi - lo, 1e-12), 0, 1)
            im[inside] = (np.c_[60 + 150 * (1 - g[inside])] * np.ones(3)).astype(np.uint8)
        im[step] = (235, 40, 30)
        Image.fromarray(im).save(picture)
    return {"longest_step_line_mm": round(longest, 1), "step_pixels": int(step.sum()),
            "crown_pixels": int(inside.sum()), "limit_mm": L["crown_line_mm"], "step_mm": L["crown_step_mm"],
            "holes_closed_mm": L.get("crown_coil_mm")}


def crown_sheet_edge(M: dict, crown_pt, k: float, L: dict) -> dict:
    """The open edge of a sheet (the shell, "Hair") lying over the crown: the longest run of open edge within the crown's
    radius, in millimetres. A sheet with an edge over the crown reads as a crack (the first subject's seam)."""
    mm = 0.001 / k
    sh = M.get("Hair")
    if sh is None or not len(sh["F"]):
        return {"longest_mm": 0.0, "limit_mm": L["crown_edge_mm"], "why": "no shell"}
    P, F, _i = C.weld(sh["P"], sh["F"], 1e-5 * float(np.ptp(sh["P"], 0).max()))
    c = np.asarray(crown_pt, float)
    R = L["crown_radius_mm"] * mm
    longest = 0.0
    for lp in C.boundary_loops(F):
        inside = np.linalg.norm(P[lp] - c, axis=1) < R
        if inside.sum() < 2:
            continue
        seg = np.linalg.norm(np.diff(np.r_[P[lp], P[lp[:1]]], axis=0), axis=1)
        ok = inside & np.roll(inside, -1)
        # the longest run of consecutive edges inside
        run, best = 0.0, 0.0
        for a, l in zip(ok, seg):
            run = run + l if a else 0.0
            best = max(best, run)
        if ok.all():
            best = float(seg.sum())
        longest = max(longest, float(best) / mm)
    return {"longest_mm": round(longest, 1), "limit_mm": L["crown_edge_mm"]}


def crown_colour_seam(hair_glb: Path, crown_pt, k: float, L: dict) -> dict:
    """The shell's colour map across its own seams over the crown: where the same edge sits in two charts of the
    texture layout, the colour on each side (sampled a little inside each face); the length of seam whose two sides
    differ by more than crown_seam_de (CIELAB). The first subject's crack is one of these (normals and depth agree)."""
    from ..geom.meshio import Glb
    from ..head.render import sample
    from .portrait import lab
    mm = 0.001 / k
    g = Glb.load(hair_glb)
    for node in g.j.get("nodes") or []:
        if "mesh" not in node or g.j["meshes"][node["mesh"]]["name"] != "Hair":
            continue
        pr = g.j["meshes"][node["mesh"]]["primitives"][0]
        a = pr["attributes"]
        if "TEXCOORD_0" not in a:
            break
        P = g.accessor(a["POSITION"]).astype(np.float64)
        F = g.accessor(pr["indices"]).reshape(-1, 3).astype(np.int64)
        UV = g.accessor(a["TEXCOORD_0"]).astype(np.float64)
        im = g.texture_image(g.j["materials"][pr["material"]], "baseColorTexture") if "material" in pr else None
        if im is None:
            break
        tex = np.asarray(im.convert("RGB"))
        _Pw, _Fw, inv = C.weld(P, F, 1e-5 * float(np.ptp(P, 0).max()), keep_all=True)
        c = np.asarray(crown_pt, float)
        R = L["crown_radius_mm"] * mm
        # each half-edge by its welded ends: a seam edge has two half-edges with different vertex ids
        he = {}
        for fi, f in enumerate(F):
            for i in range(3):
                u, v = f[i], f[(i + 1) % 3]
                key = (min(inv[u], inv[v]), max(inv[u], inv[v]))
                he.setdefault(key, []).append((fi, u, v))
        bad, total = 0.0, 0.0
        for key, hs in he.items():
            if len(hs) != 2:
                continue
            (f1, u1, v1), (f2, u2, v2) = hs
            if {u1, v1} == {u2, v2}:
                continue                                   # not a seam
            mid = (P[u1] + P[v1]) / 2
            if np.linalg.norm(mid - c) > R:
                continue
            ln = float(np.linalg.norm(P[u1] - P[v1]))
            total += ln
            cols = []
            for fi, u, v in hs:
                w = F[fi][(F[fi] != u) & (F[fi] != v)]
                o = w[0] if len(w) else u
                uv = 0.8 * (UV[u] + UV[v]) / 2 + 0.2 * UV[o]
                cols.append(sample(tex, np.array([uv[0]]), np.array([uv[1]]))[0])
            if float(np.linalg.norm(lab(np.asarray(cols, float))[0] - lab(np.asarray(cols, float))[1])) > L["crown_seam_de"]:
                bad += ln
        return {"seam_mm": round(total / mm, 1), "differing_mm": round(bad / mm, 1), "limit_mm": L["crown_edge_mm"]}
    return {"seam_mm": 0.0, "differing_mm": 0.0, "limit_mm": L["crown_edge_mm"], "why": "no textured shell"}


def head_colour(head_glb: Path | None) -> dict:
    """The head's own colour, front on, over its middle (unlit, as painted): CIELAB."""
    from ..geom.meshio import Glb
    from .portrait import lab
    if head_glb is None or not Path(head_glb).is_file():
        return {"judged": False, "why": "no head"}
    g = Glb.load(head_glb)
    m = g.mesh()
    tex = []
    for mt in m["materials"]:
        im = g.texture_image(mt, "baseColorTexture")
        if im is not None:
            tex.append(np.asarray(im.convert("RGB")))
        else:
            f = (mt.get("pbrMetallicRoughness") or {}).get("baseColorFactor") or [1, 1, 1, 1]
            tex.append(np.full((2, 2, 3), np.clip(np.asarray(f[:3]) ** (1 / 2.2) * 255, 0, 255), np.uint8))
    P, F = m["P"], m["F"]
    c, r = (P.min(0) + P.max(0)) / 2, float(np.ptp(P, 0).max()) * 0.56
    cm = cam(0, 0, c, r, 256)
    rr = render.render(P, F, cm, m.get("UV"), tex, m.get("face_material"))
    ok = rr["face_at"] >= 0
    ys, xs = np.nonzero(ok)
    if not len(ys):
        return {"judged": False, "why": "the head draws nothing from the front"}
    cy, cx = np.median(ys), np.median(xs)
    yy, xx = np.mgrid[0:256, 0:256]
    mid = ok & (np.hypot(xx - cx, yy - cy) < 25)
    rgb = np.median(rr["rgb"][mid], axis=0)
    L_ = lab(rgb[None])[0]
    return {"judged": True, "rgb": np.round(rgb, 1).tolist(), "lab": np.round(L_, 1).tolist(),
            "chroma": round(float(np.hypot(L_[1], L_[2])), 1)}


def is_chalk(hc: dict, L: dict, skin_rgb=None) -> tuple[bool, float | None]:
    """No skin on the head: near white and grey, or (when the subject's skin colour is known, from the split) further
    from it than chalk_skin_de (CIELAB distance): a template's default colour is not the subject's skin."""
    if not hc.get("judged"):
        return False, None
    de = None
    if skin_rgb is not None:
        from .portrait import lab
        de = float(np.linalg.norm(lab(np.asarray(skin_rgb, float)[None])[0] - np.asarray(hc["lab"])))
    white = hc["lab"][0] >= L["chalk_lightness_min"] and hc["chroma"] <= L["chalk_chroma_max"]
    return bool(white or (de is not None and de > L["chalk_skin_de"])), (round(de, 1) if de is not None else None)


def still_shares(png: Path, L: dict) -> dict:
    """R0.2 on one still: inside the subject's outline (everything not the flat backdrop), the share of pixels at black
    and at clipped white."""
    from PIL import Image
    a = np.asarray(Image.open(png).convert("RGB")).astype(np.int32)
    border = np.r_[a[0], a[-1], a[:, 0], a[:, -1]]
    bg = np.median(border, axis=0)
    subj = np.abs(a - bg).sum(2) > 18
    subj = ndimage.binary_opening(subj, iterations=1)
    n = int(subj.sum())
    if n < 500:
        return {"judged": False, "subject_pixels": n}
    lum = a @ np.array([0.2126, 0.7152, 0.0722])
    black = float(((lum < 10) & subj).sum() / n)
    white = float(((a >= 250).all(2) & subj).sum() / n)
    return {"judged": True, "subject_pixels": n, "black": round(black, 4), "clipped_white": round(white, 4)}


def stills_fails(stills: list, L: dict) -> tuple[dict, list[str]]:
    """R0.2 on the Hair set's stills: block R0's shared measure (polysmith.look.picture.check) where it exists, else
    the one here (still_shares)."""
    out, fails = {}, []
    try:
        from ..look import picture as LP
    except Exception:  # noqa: BLE001 - the shared helper not there yet
        LP = None
    for s in stills:
        p = Path(s)
        if not p.is_file():
            continue
        if LP is not None:
            if any(k in p.stem for k in getattr(LP, "NOT_JUDGED", ())):
                out[p.stem] = {"judged": False, "why": "not judged (block R0's list)"}
                continue
            r = LP.check(p, p.stem)
            out[p.stem] = {k: r.get(k) for k in ("black_share", "clipped_share", "subject_pixels", "says")}
            out[p.stem]["by"] = "polysmith.look.picture"
            fails += list(r.get("fails") or [])
            continue
        r = still_shares(p, L)
        out[p.stem] = r
        if not r.get("judged"):
            continue
        if r["black"] > L["still_black_max"]:
            fails.append(f"black in the still '{p.stem}': {r['black']:.3f} of the subject (limit {L['still_black_max']})")
        if r["clipped_white"] > L["still_clipped_white_max"]:
            fails.append(f"clipped white in the still '{p.stem}': {r['clipped_white']:.3f} of the subject "
                         f"(limit {L['still_clipped_white_max']})")
    log.info("R0.2 stills: %s", out)
    return out, fails


def measure(M: dict, head_P, head_F, scalp_P, scalp_F, skull_P, skull_F, crown_pt, k: float, L: dict,
            head_glb: Path | None = None, flat_tone: bool = False, picture_dir: Path | None = None,
            skin_rgb=None, hair_glb: Path | None = None, coil_mm: float | None = None) -> dict:
    """All of R0.7 on one hair file's meshes (as gate_hair._meshes reads them). Returns numbers and fails by name.
    coil_mm: a curl cut's largest coil diameter: its crown's steps are judged against that, not the 4 mm of straight hair
    (a coil stands its own diameter proud on both sides; the owner's ruling, 2026-12-13)."""
    fails = []
    if coil_mm:
        L = {**L, "crown_step_mm": max(float(L["crown_step_mm"]), float(coil_mm)), "crown_coil_mm": float(coil_mm)}
    ob = outline_by_shell(M, head_P, head_F, L)
    log.info("outline by shell: %s", ob)
    if ob["worst"] > L["outline_by_shell_max"]:
        v = max(ob["per_view"], key=ob["per_view"].get)
        fails.append(f"outline drawn by the shell: {ob['worst']:.2f} of the hair's outline in the {v} view is the shell, "
                     f"not strips (limit {L['outline_by_shell_max']}): a helmet")
    fp = flat_panels(M, skull_P, skull_F, k, L)
    log.info("flat panels: %s", fp)
    if fp["count"] > L["panels_max"]:
        b = fp["panels"][0]
        fails.append(f"flat panels: {fp['count']} standing off the skull, the largest {b['area_cm2']} cm2 and "
                     f"{b['width_mm']} mm wide, {b['off_skull_mm']} mm off, in {b['mesh']}")
    he = hairline_evenness(M, scalp_P, scalp_F, k, L)
    log.info("hairline evenness: %s", he)
    if he.get("judged") and he["comb"]:
        fails.append(f"hairline a comb: {he['teeth']} short strips of near one length (varying {he['length_cv']:.2f}, at "
                     f"least {L['hairline_length_cv_min']}) lying near parallel ({he['neighbour_angle_median_deg']} "
                     f"degrees between neighbours, at least {L['hairline_angle_min_deg']})")
    cs = crown_step(M, crown_pt, k, L, picture=(picture_dir / "gate_crown_step.png") if picture_dir else None)
    log.info("crown step: %s", cs)
    if cs["longest_step_line_mm"] > L["crown_line_mm"]:
        fails.append(f"a step along the crown: a line of depth steps over {L['crown_step_mm']} mm runs "
                     f"{cs['longest_step_line_mm']:.0f} mm (limit {L['crown_line_mm']})")
    ce = crown_sheet_edge(M, crown_pt, k, L)
    log.info("crown sheet edge: %s", ce)
    if ce["longest_mm"] > L["crown_edge_mm"]:
        fails.append(f"a sheet's edge over the crown: the shell's open edge runs {ce['longest_mm']:.0f} mm within "
                     f"{L['crown_radius_mm']:.0f} mm of the crown (limit {L['crown_edge_mm']:.0f}): a crack")
    cc = crown_colour_seam(hair_glb, crown_pt, k, L) if hair_glb is not None else {"differing_mm": 0.0}
    log.info("crown colour seam: %s", cc)
    if cc["differing_mm"] > L["crown_edge_mm"]:
        fails.append(f"a colour seam over the crown: {cc['differing_mm']:.0f} mm of the shell's texture seam differs "
                     f"across it by over {L['crown_seam_de']:.0f} (CIELAB) within {L['crown_radius_mm']:.0f} mm of the "
                     f"crown (limit {L['crown_edge_mm']:.0f} mm): a crack")
    hc = head_colour(head_glb)
    chalk, de = is_chalk(hc, L, skin_rgb)
    log.info("head colour: %s chalk=%s (from the subject's skin %s) flat_tone=%s", hc, chalk, de, flat_tone)
    if chalk and not flat_tone:
        fails.append("chalk head: the head under the hair carries no skin (CIELAB "
                     f"{hc['lab']}, {de} from the subject's skin); the set fails before the hair is judged")
    return {"outline_by_shell": ob, "flat_panels": fp, "hairline": he, "crown_step": cs, "crown_sheet_edge": ce, "crown_colour_seam": cc,
            "head": {**hc, "chalk": chalk, "from_subject_skin_de": de, "subject_skin_rgb": skin_rgb, "drawn_with_flat_skin_tone": bool(chalk and flat_tone)}, "fails": fails,
            "limits": {k2: v for k2, v in L.items()}}
