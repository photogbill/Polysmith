"""R2, hair.shell: the gameplay level, made for every character. The split hair is welded, smoothed without shrinking
(Taubin), brought down to a triangle budget by quadric collapses, given its own texture layout (xatlas) with the
target's hair colour carried onto it, and given a direction along the hair at every vertex, written as the vertex's
tangent: the engine's anisotropic highlight runs across that direction, as light on hair does (Kajiya and Kay).

Until hair.field has run the direction is by rule (down the head, away from the crown); hair.field writes the shell
again with the field's own directions (`with_flow`).
"""
from __future__ import annotations

import numpy as np
from PIL import Image

from . import common as C
from .decimate import cluster, collapse

BUDGET = {"crowd": 1500, "named": 4000, "principal": 5000, "film": 6000}   # starting triangles; tuned at the gate
SMOOTH_ITERS = 12
SHEET_FOLD_DEG = 15.0   # template skin folded more than this (an ear) is left out of the crown sheet
SHEET_SHARE = 0.25      # the crown sheet's share of the triangle budget
NEAR_SCALP_MM = 30.0    # within this of the scalp the shell lies at its own smoothed height over the head (no lump);
                        # the plan's 15 mm reached only a tenth of a crown whose hair is 13 mm thick at the median
HEIGHT_ROUNDS = 12      # smoothing rounds for that height
CRUMPLE_DEG = 25.0      # C3: a generated face turned more than this from its neighbourhood (L1's limit) is crumpled
CRUMPLE_BORDER_MM = 5.0  # and the faces this close to it go with it
CROWN = "sheet"         # C3: "sheet" sets the whole zone aside (tested best, see make); "patches" only the crumpled
KEPT_PIECE_CM2 = 20.0   # a kept piece of the zone smaller than this (cm²) is set aside too: a fragment, not a wave
TUCK_MM = 2.0           # the sheet lies this far under the kept surface where they overlap (no two layers fighting)
SHEET_REACH_MM = 70.0   # the sheet's height is the hair's outer surface over the scalp, looked for this far out
SHEET_GAP_MM = 6.0      # scalp further than this from the kept surface (at the hair's height) is under the sheet
NORMAL_ROUNDS = 3       # smoothing rounds for the shell's normals
EDGE_HELD_MM = 15.0     # open-edge vertices this close to the head's skin are held (the tucked hairline); others not
ABOVE_SKIN_MM = 1.5


def rule_flow(P: np.ndarray, N: np.ndarray, crown: np.ndarray) -> np.ndarray:
    """A direction along the surface at each vertex: down with gravity, and away from the crown near the top."""
    down = np.array([0.0, -1.0, 0.0])
    g = down - N * (N @ down)[:, None]
    away = P - crown
    away = away - N * (away * N).sum(1, keepdims=True)
    away /= np.maximum(np.linalg.norm(away, axis=1, keepdims=True), 1e-12)
    d = g + 0.6 * away
    return d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-12)


def tangents_from(N: np.ndarray, D: np.ndarray) -> np.ndarray:
    T = D - N * (D * N).sum(1, keepdims=True)
    bad = np.linalg.norm(T, axis=1) < 1e-9
    if bad.any():
        alt = np.where(np.abs(N[:, 1:2]) < 0.9, np.array([[0, 1.0, 0]]), np.array([[1.0, 0, 0]]))
        T[bad] = np.cross(N[bad], alt[bad])
    T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-12)
    return np.c_[T, np.ones(len(T))]


def carry_colour(Ps, Fs, UVs, tex: Image.Image, P, F, UV, size: int) -> tuple[Image.Image, float]:
    """The source's colour drawn into (P, F, UV)'s layout by nearest point. Returns the picture and the share covered."""
    from ..geom.bake import texel_map
    from ..head import render
    face_at, W = texel_map(UV, F, size)
    fa = face_at.ravel()
    pix = np.nonzero(fa >= 0)[0]
    f = fa[pix]
    w = W.reshape(-1, 3)[pix].astype(np.float64)
    pos = P[F[f, 0]] * w[:, :1] + P[F[f, 1]] * w[:, 1:2] + P[F[f, 2]] * w[:, 2:3]
    out = np.zeros((size * size, 3))
    arr = np.asarray(tex.convert("RGB"))
    for k in range(0, len(pos), 200_000):
        q, sf, _ = C.closest_on_mesh(Ps, Fs, pos[k:k + 200_000], k=6)
        a, b, c = Ps[Fs[sf, 0]], Ps[Fs[sf, 1]], Ps[Fs[sf, 2]]
        v0, v1, v2 = b - a, c - a, q - a
        d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
        d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
        den = np.maximum(d00 * d11 - d01 * d01, 1e-30)
        bv = (d11 * d20 - d01 * d21) / den
        bw = (d00 * d21 - d01 * d20) / den
        bu = 1 - bv - bw
        uv = UVs[Fs[sf, 0]] * bu[:, None] + UVs[Fs[sf, 1]] * bv[:, None] + UVs[Fs[sf, 2]] * bw[:, None]
        out[pix[k:k + 200_000]] = render.sample(arr, uv[:, 0], uv[:, 1])[:, :3]
    filled = np.zeros(size * size, bool)
    filled[pix] = True
    from ..geom.bake import pad
    img = pad(out.reshape(size, size, 3), filled.reshape(size, size))
    return Image.fromarray(np.clip(np.round(img), 0, 255).astype(np.uint8)), float(filled.mean())


def make(split_state: dict, k: float, tier: str, tex: Image.Image, crown: np.ndarray, say=None,
         budget: int | None = None, head: tuple | None = None, scalp: np.ndarray | None = None,
         crown_mode: str | None = None) -> dict:
    """head: (template positions, skin faces): the shell is kept ABOVE_SKIN_MM outside the head's skin.
    scalp: the scalp's points: within NEAR_SCALP_MM of them the shell follows the head at its own smoothed height."""
    say = say or (lambda m: None)
    Ph, Fh, UVh = split_state["P"], split_state["F"], split_state["UV"]
    Pw, Fw, _inv = C.weld(Ph, Fh, 1e-6 * float(np.ptp(Ph, 0).max()))
    used, inv = np.unique(Fw.ravel(), return_inverse=True)
    Pw, Fw = Pw[used], inv.reshape(-1, 3)
    loops = C.boundary_loops(Fw)
    edge = np.zeros(len(Pw), bool)  # the open edge stays where hair.split tucked it, under the skin at the hairline
    for lp in loops:
        edge[lp] = True
    open_all = int(edge.sum())
    if head is not None and edge.any():
        # only the edge at the head is held; the hair's own ragged edges and holes away from it may be simplified
        # (a split full of small holes otherwise holds the shell at twice its budget)
        ev = np.nonzero(edge)[0]
        dh = C.closest_on_mesh(head[0], head[1], Pw[ev], k=6)[2]
        edge[ev[dh > EDGE_HELD_MM * 0.001 / k]] = False
    want = int(budget or BUDGET.get(tier, 5000))
    # the crown (L2): the generated surface within NEAR_SCALP_MM of the scalp is set aside; a single smooth sheet over
    # the scalp at the hair's own smoothed height takes its place (decimating the generated crown's thin, doubled locks
    # folds them into a crumpled lump)
    sheet, dropped, kept_zone = None, 0, 0
    if head is not None and scalp is not None:
        sP, sF = scalp
        if len(sF):
            from scipy.spatial import cKDTree
            dsf = cKDTree(sP[np.unique(sF)]).query(Pw[Fw].mean(1))[0]
            zone = dsf < NEAR_SCALP_MM * 0.001 / k
            # C3 (build 3c): within the zone only the crumpled patches (and a CRUMPLE_BORDER_MM border round them) are
            # set aside; the generated surface is kept where it lies smooth (a wave sculpted at the temple stays)
            # (tested on the three subjects, build 3c: keeping the smooth generated pieces gained at most 0.005 of
            # outline and left the crown two to four times as crumpled as one sheet at the hair's true height; the
            # sheet is the default, "patches" kept as a choice)
            mode = crown_mode or CROWN
            drop = crumpled_patches(Pw, Fw, zone, k) if mode == "patches" else zone.copy()
            dropped, kept_zone = int(drop.sum()), int((zone & ~drop).sum())
            Fw_all = Fw
            Fw = Fw[~drop]
            used, inv = np.unique(Fw.ravel(), return_inverse=True)
            Pw, Fw, edge = Pw[used], inv.reshape(-1, 3), edge[used]
            if dropped:
                sheet = crown_sheet(sP, sF, Ph, Fh, head, k, max(200, int(want * SHEET_SHARE * dropped / max(zone.sum(), 1))),
                                    keep=(Pw, Fw) if kept_zone else None)
                if sheet is not None and len(sheet[1]):
                    want = max(200, want - len(sheet[1]))
                else:
                    sheet = None
    Psm = C.taubin(Pw, Fw, SMOOTH_ITERS, fixed=edge)
    say(f"hair.shell: {len(Fw):,} triangles smoothed; collapsing to {want:,}")
    Fd = collapse(Psm, Fw, edge, want)
    used, inv = np.unique(Fd.ravel(), return_inverse=True)
    P, F = Psm[used], inv.reshape(-1, 3)
    held = edge[used]
    clustered = False
    if len(F) > 1.1 * want:
        say(f"hair.shell: edge collapse stopped at {len(F):,} triangles; merging on a grid to {want:,}")
        nh = int(held.sum())
        order = np.r_[np.nonzero(held)[0], np.nonzero(~held)[0]]     # held vertices first: cluster keeps them
        P, F = cluster(P[order], np.argsort(order)[F], np.r_[np.ones(nh, bool), np.zeros(len(order) - nh, bool)],
                       int(want * 0.95))
        held = np.zeros(len(P), bool)
        for lp in C.boundary_loops(F):
            held[lp] = True
        if head is not None and held.any():
            hv = np.nonzero(held)[0]
            held[hv[C.closest_on_mesh(head[0], head[1], P[hv], k=6)[2] > EDGE_HELD_MM * 0.001 / k]] = False
        clustered = True
    lifted = 0
    if head is not None:                                  # on the head, never in it
        e = held
        Pk, lifted = C.keep_above(P[~e], head[0], head[1], ABOVE_SKIN_MM * 0.001 / k, 40 * 0.001 / k)
        P = P.copy()
        P[~e] = Pk
    followed = 0
    if sheet is not None:
        followed = len(sheet[0])
        F = np.r_[F, sheet[1] + len(P)]
        P = np.r_[P, sheet[0]]
        held = np.r_[held, np.zeros(len(sheet[0]), bool)]
    C.orient_out(P, F, head[0] if head is not None else P)
    N = smooth_normals(P, F, NORMAL_ROUNDS)
    from ..geom.bake import unwrap
    size = 1024 if tier in ("principal", "film") else 512
    u = unwrap(P, F, None, size, max(2, size // 256))
    P2, F2, UV2 = P[u["P_index"]], u["F"], u["UV"]
    N2 = N[u["P_index"]]
    colour, cov = carry_colour(Ph, Fh, UVh, tex, P2, F2, UV2, size)
    D = rule_flow(P2, N2, crown)
    T = tangents_from(N2, D)
    dist = C.closest_on_mesh(Ph, Fh, P2, k=6)[2]
    res = {"triangles": int(len(F2)), "triangles_before": int(len(Fw)), "vertices": int(len(P2)),
           "open_edges_kept": int(edge.sum()), "open_edge_vertices": open_all, "grid_merged": clustered, "texture": int(size), "texture_covered": round(cov, 3),
           "charts": u["charts"], "smoothing_iterations": SMOOTH_ITERS, "vertices_lifted_off_the_skin": lifted,
           "crown_sheet_vertices": followed, "generated_faces_set_aside_at_the_crown": dropped,
           "generated_faces_kept_at_the_crown": kept_zone, "crown": crown_mode or CROWN,
           "distance_to_split_mm": {"mean": round(float(dist.mean()) * k * 1000, 2),
                                    "p95": round(float(np.percentile(dist, 95)) * k * 1000, 2)},
           "flow": "by rule (down, away from the crown) until hair.field"}
    return {"P": P2, "F": F2, "UV": UV2, "N": N2, "T": T, "D": D, "colour": colour, "res": res}


ROUGHNESS = 0.65        # build 3b L2: rougher and half as anisotropic to start; tuned at the gate
ANISOTROPY = 0.3


def material(colour: Image.Image, name: str = "Hair", roughness: float | None = None, anisotropy=ANISOTROPY) -> dict:
    return {"name": name, "maps": {"baseColorTexture": colour}, "roughness": ROUGHNESS if roughness is None else roughness,
            "metallic": 0.0,
            "anisotropy": anisotropy, "double_sided": True,
            "extras": {"polysmith_hair": {"level": "shell", "anisotropy_from": "TANGENT (along the hair)",
                                          "engine": f"anisotropy on, strength {ANISOTROPY}; roughness {ROUGHNESS}; "
                                                    "opaque, both sides (a lock's underside faces the head)"}}}


def crumpled_patches(P: np.ndarray, F: np.ndarray, zone: np.ndarray, k: float) -> np.ndarray:
    """C3: the zone's faces to set aside. Crumpled: on the surface smoothed as the shell smooths it, a face turned more
    than CRUMPLE_DEG from its neighbourhood's normal (four rings); with every zone face within CRUMPLE_BORDER_MM of
    one; and the zone's kept pieces smaller than KEPT_PIECE_CM2 (between crumpled patches a crown is otherwise kept as a
    patchwork of fragments over the sheet)."""
    from scipy.spatial import cKDTree
    mm = 0.001 / k
    Ps = C.taubin(P, F, SMOOTH_ITERS)
    nf = C.face_normals(Ps, F)
    ns = smooth_normals(Ps, F, 4)[F].sum(1)
    ns /= np.maximum(np.linalg.norm(ns, axis=1, keepdims=True), 1e-12)
    ang = np.degrees(np.arccos(np.clip((nf * ns).sum(1), -1, 1)))
    bad = zone & (ang > CRUMPLE_DEG)
    cen = Ps[F].mean(1)
    drop = bad.copy()
    if bad.any():
        near = cKDTree(cen[bad]).query(cen[zone])[0] < CRUMPLE_BORDER_MM * mm
        drop[np.nonzero(zone)[0][near]] = True
    keep = np.nonzero(zone & ~drop)[0]
    if len(keep):
        comp = C.components(len(keep), C.face_adjacency(F[keep]))
        area = np.bincount(comp, C.face_areas(P, F[keep])) * (k * 100) ** 2
        drop[keep[area[comp] < KEPT_PIECE_CM2]] = True
    return drop


def crown_sheet(sP: np.ndarray, sF: np.ndarray, Ph: np.ndarray, Fh: np.ndarray, head: tuple, k: float,
                want: int, keep: tuple | None = None) -> tuple[np.ndarray, np.ndarray] | None:
    """The scalp's own surface lifted to the hair's height over it, where the kept generated surface does not already
    lie (C3): each scalp vertex's height is the hair's outer surface along its normal (looked for SHEET_REACH_MM out;
    1.5 mm where no hair lies over it), smoothed over HEIGHT_ROUNDS; only the scalp further than SHEET_GAP_MM from the
    kept surface at that height is covered, with a CRUMPLE_BORDER_MM border; collapsed to want triangles. Returns (P,
    F), or None where nothing is left to cover. With keep None the whole scalp is covered (build 3b's sheet)."""
    from scipy.spatial import cKDTree
    mm = 0.001 / k
    used, inv = np.unique(sF.ravel(), return_inverse=True)
    P0, F0 = sP[used], inv.reshape(-1, 3)
    # folded parts of the template's skin (an ear's rim) cannot be lifted without crossing themselves: faces turned
    # more than SHEET_FOLD_DEG from their neighbourhood are left out, and the largest piece kept
    nf = C.face_normals(P0, F0)
    ns = smooth_normals(P0, F0, 6)[F0].sum(1)
    ns /= np.maximum(np.linalg.norm(ns, axis=1, keepdims=True), 1e-12)
    F0 = F0[np.degrees(np.arccos(np.clip((nf * ns).sum(1), -1, 1))) < SHEET_FOLD_DEG]
    if len(F0):
        comp = C.components(len(F0), C.face_adjacency(F0))
        F0 = F0[comp == np.bincount(comp).argmax()]
    used, inv = np.unique(F0.ravel(), return_inverse=True)
    P0, F0 = P0[used], inv.reshape(-1, 3)
    N0 = smooth_normals(P0, F0, 10)
    h = outer_height(P0, N0, Ph, Fh, k)
    e = np.r_[F0[:, [0, 1]], F0[:, [1, 2]], F0[:, [2, 0]]]
    for _ in range(HEIGHT_ROUNDS):
        acc = h.copy()
        cnt = np.ones(len(h))
        np.add.at(acc, e[:, 0], h[e[:, 1]])
        np.add.at(acc, e[:, 1], h[e[:, 0]])
        np.add.at(cnt, e[:, 0], 1)
        np.add.at(cnt, e[:, 1], 1)
        h = acc / cnt
    P1 = P0 + N0 * h[:, None]
    if keep is not None:
        Pk, Fk = keep
        samp = np.r_[Pk, Pk[Fk].mean(1)] if len(Fk) else Pk
        gap = cKDTree(samp).query(P1)[0] if len(samp) else np.full(len(P1), np.inf)
        need = gap > SHEET_GAP_MM * mm
        if not need.any():
            return None
        # with a border: every sheet vertex within CRUMPLE_BORDER_MM of one that is needed; the border tucked TUCK_MM
        # under the kept surface it overlaps, so the two never lie at one height
        border = ~need
        need = cKDTree(P1[need]).query(P1)[0] <= CRUMPLE_BORDER_MM * mm
        tuck = border & need
        P1[tuck] -= N0[tuck] * np.minimum(TUCK_MM * mm, np.maximum(h[tuck] - ABOVE_SKIN_MM * mm, 0))[:, None]
        F0 = F0[need[F0].any(1)]
        if not len(F0):
            return None
        u2, i2 = np.unique(F0.ravel(), return_inverse=True)
        P1, F0 = P1[u2], i2.reshape(-1, 3)
    if len(F0) > want:
        Fd = collapse(P1, F0, np.zeros(len(P1), bool), want)
        u2, i2 = np.unique(Fd.ravel(), return_inverse=True)
        P1, F0 = P1[u2], i2.reshape(-1, 3)
    return P1, F0


def outer_height(P: np.ndarray, N: np.ndarray, Ph: np.ndarray, Fh: np.ndarray, k: float, step_mm: float = 1.0) -> np.ndarray:
    """For each point, how far out along its normal the hair's outer surface lies: marched out to SHEET_REACH_MM, the
    last step that comes within a step of the hair's surface. ABOVE_SKIN_MM where the march meets no hair (the target
    has none there, or lies under the template's scalp: the height is never taken from hair below the scalp, which
    build 3b's nearest-point height did, riding the sheet high over the top)."""
    from scipy.spatial import cKDTree
    mm = 0.001 / k
    # a dense cloud on the hair's surface: vertices, face middles and edge middles
    cloud = np.r_[Ph, Ph[Fh].mean(1), (Ph[Fh[:, 0]] + Ph[Fh[:, 1]]) / 2, (Ph[Fh[:, 1]] + Ph[Fh[:, 2]]) / 2,
                  (Ph[Fh[:, 2]] + Ph[Fh[:, 0]]) / 2]
    tree = cKDTree(cloud)
    spacing = float(np.median(np.linalg.norm(Ph[Fh[:, 0]] - Ph[Fh[:, 1]], axis=1)))
    tol = max(step_mm * mm, 0.75 * spacing)
    h = np.full(len(P), ABOVE_SKIN_MM * mm)
    for t in np.arange(ABOVE_SKIN_MM, SHEET_REACH_MM + 1e-9, step_mm) * mm:
        d = tree.query(P + N * t)[0]
        h[d < tol] = t
    return h


def smooth_normals(P: np.ndarray, F: np.ndarray, rounds: int) -> np.ndarray:
    """Vertex normals from the winding, averaged with their neighbours' a few rounds."""
    N = C.vertex_normals(P, F)
    e = np.r_[F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]
    for _ in range(rounds):
        acc = N.copy()
        np.add.at(acc, e[:, 0], N[e[:, 1]])
        np.add.at(acc, e[:, 1], N[e[:, 0]])
        N = acc / np.maximum(np.linalg.norm(acc, axis=1, keepdims=True), 1e-12)
    return N


def write(path, sh: dict, extra_meshes: list | None = None, extra_materials: list | None = None, skin=None) -> None:
    mats = [material(sh["colour"], name=sh.get("material_name") or "Hair", roughness=sh.get("roughness"),
                     anisotropy=sh.get("anisotropy", ANISOTROPY))] + list(extra_materials or [])
    C.write_glb(path, [{"name": "Hair", "P": sh["P"], "F": sh["F"], "UV": sh["UV"], "N": sh["N"], "T": sh["T"],
                        "material": 0, **({"joints": sh["joints"], "weights": sh["weights"]} if sh.get("joints") is not None
                                          else {})}] + list(extra_meshes or []), mats, skin=skin,
                extras={"polysmith": {"kind": "hair", "units": "the likeness target's (the head's file's own)", "up": "+Y",
                                      "front": "+Z"}})

UNDER_ABOVE_EYES_MM = 40.0  # and only above this height over the eyes (never the face's skin)
UNDER_MM = 30.0         # build 3c: skin with the target's hair this far under it (a template skull fitted larger than
                        # the generated model's hair) is covered by the crown sheet too: the split takes no hair over it


def under_hair(P: np.ndarray, N: np.ndarray, Ph: np.ndarray, Fh: np.ndarray, k: float, step_mm: float = 1.0) -> np.ndarray:
    """For each skin point: whether the target's hair lies under it (marched in along -N up to UNDER_MM)."""
    from scipy.spatial import cKDTree
    mm = 0.001 / k
    cloud = np.r_[Ph, Ph[Fh].mean(1)]
    tree = cKDTree(cloud)
    spacing = float(np.median(np.linalg.norm(Ph[Fh[:, 0]] - Ph[Fh[:, 1]], axis=1)))
    tol = max(step_mm * mm, 0.75 * spacing)
    hit = np.zeros(len(P), bool)
    for t in np.arange(0, UNDER_MM + 1e-9, step_mm) * mm:
        hit |= tree.query(P - N * t)[0] < tol
    return hit
