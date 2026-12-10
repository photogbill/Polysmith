"""mesh.measure: the numbers a model is judged by first (section 4, O5; section 9.1: measurements come first, and a look
never overrules a failed one). numpy only, on the .glb as it is. glTF space: metres, Y up, front +Z.

    triangles, vertices, materials, textures (sizes)
    size in metres (width x, height y, depth z), where the floor is, how far the centre is off the origin
    pieces, open edges (one triangle), non-manifold edges (three or more), triangles of no area
    level and loose pieces (RPG_Forge's checks), white mirrors (RPG_Forge's glass check)
    thin walls: looked through along the six axes, how thick the model is wherever a ray enters and leaves it
    texel density (texture pixels per metre of surface, area-weighted), and texture memory
    metal that is not metal: the share of the surface whose metalness is neither metal nor not (0.25 to 0.75), which is
    image-to-3D's way of saying it could not tell

Every limit is a setting (`DEFAULTS`); `run(path, record)` returns {"lines", "numbers", "fails"}.
"""
from __future__ import annotations

import numpy as np

from . import cameras, checks
from .meshio import Glb

DEFAULTS = {
    "thin_wall_m": 0.004,          # thinner than 4 mm seen through ...
    "thin_wall_share": 0.02,       # ... on more than 2 % of what an axis sees: said (a fail only for film tier)
    "size_off": 0.10,              # a real size in the record: more than 10 % off it is a fail
    "floor_tol_m": 0.01,           # standing more than 1 cm off the floor (above or through) is a fail
    "centre_tol": 0.10,            # its centre more than 10 % of its size off the origin across the floor: said
    "unsure_metal_share": 0.25,    # more than a quarter of the surface neither metal nor not: said
    "thin_view_px": 384,
    "triangle_budget": {"crowd": 3000, "named": 20000, "principal": 60000, "film": 150000},   # things; starting values
}


def edges(F: np.ndarray, P: np.ndarray) -> dict:
    """Open and non-manifold edges, on positions welded within a millionth of the size (a .glb splits vertices on
    texture seams, which are not holes)."""
    if not len(F):
        return {"open": 0, "non_manifold": 0, "degenerate": 0}
    diag = float(np.linalg.norm(P.max(0) - P.min(0))) or 1.0
    q = np.round(P / (diag * 1e-6)).astype(np.int64)
    _, vid = np.unique(q, axis=0, return_inverse=True)
    FV = vid.ravel()[F]
    E = np.sort(np.concatenate([FV[:, [0, 1]], FV[:, [1, 2]], FV[:, [2, 0]]]), axis=1)
    E = E[E[:, 0] != E[:, 1]]
    _, counts = np.unique(E, axis=0, return_counts=True)
    degenerate = int(((FV[:, 0] == FV[:, 1]) | (FV[:, 1] == FV[:, 2]) | (FV[:, 2] == FV[:, 0])).sum())
    return {"open": int((counts == 1).sum()), "non_manifold": int((counts >= 3).sum()), "degenerate": degenerate,
            "edges": int(len(counts))}


def thin_walls(P: np.ndarray, F: np.ndarray, s: dict) -> dict:
    """Seen along each axis (orthographic), the first surface facing the eye and the first facing away behind it: the
    distance between them is how thick the model is there."""
    from . import raster
    lo, hi = P.min(0), P.max(0)
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    worst = {"view": None, "share": 0.0, "min_m": None}
    per = {}
    for view in cameras.SIX_SIDES:
        cam = cameras.named(view, lo, hi, int(s["thin_view_px"]))
        _r, _u, fwd = cameras.basis(cam)
        facing = n @ fwd
        scr = cameras.project(P, cam)
        size = int(cam["size"])
        fr = F[facing < 0]
        bk = F[facing > 0]
        if not len(fr) or not len(bk):
            continue
        _m1, d_front, _c1, _f1 = raster.rasterize(scr, fr, size)
        _m2, d_back, _c2, _f2 = raster.rasterize(scr, bk, size)
        both = np.isfinite(d_front) & np.isfinite(d_back) & (d_back > d_front)
        if not both.any():
            continue
        t = d_back[both] - d_front[both]
        share = float((t < float(s["thin_wall_m"])).mean())
        per[view] = {"share": round(share, 4), "min_mm": round(float(t.min()) * 1000, 2),
                     "median_mm": round(float(np.median(t)) * 1000, 1)}
        if share > worst["share"] or worst["view"] is None:
            worst = {"view": view, "share": share, "min_m": float(t.min())}
    return {"per_view": per, "worst_view": worst["view"], "worst_share": round(worst["share"], 4),
            "min_mm": round(worst["min_m"] * 1000, 2) if worst["min_m"] is not None else None}


def texels(g: Glb, m: dict) -> dict:
    P, F, UV = m["P"], m["F"], m.get("UV")
    out = {"textures": [], "texture_bytes_gpu": 0, "px_per_m": None}
    seen = set()
    for mat in m.get("materials") or []:
        for slot in ("baseColorTexture", "metallicRoughnessTexture", "normalTexture", "occlusionTexture", "emissiveTexture"):
            src = (mat.get("pbrMetallicRoughness") or {}).get(slot) if slot in ("baseColorTexture", "metallicRoughnessTexture") \
                else mat.get(slot)
            if not src:
                continue
            ti = src.get("index")
            if ti in seen:
                continue
            seen.add(ti)
            img = g.texture_image(mat, slot)
            if img is None:
                continue
            w, h = img.size
            out["textures"].append({"slot": slot, "size": [w, h]})
            out["texture_bytes_gpu"] += int(w * h * 4 * 4 / 3)          # RGBA8 with mipmaps, uncompressed
    base = None
    for mat in m.get("materials") or []:
        base = g.texture_image(mat, "baseColorTexture")
        if base is not None:
            break
    if base is not None and UV is not None and len(UV) and len(F):
        w, h = base.size
        a3 = np.linalg.norm(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]), axis=1) / 2
        d1, d2 = UV[F[:, 1]] - UV[F[:, 0]], UV[F[:, 2]] - UV[F[:, 0]]
        a2 = np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]) / 2 * w * h
        ok = a3 > 1e-12
        if ok.any():
            out["px_per_m"] = round(float(np.sqrt(a2[ok].sum() / a3[ok].sum())), 1)
            dens = np.sqrt(a2[ok] / a3[ok])
            out["px_per_m_spread"] = [round(float(np.percentile(dens, 10)), 1), round(float(np.percentile(dens, 90)), 1)]
    return out


def unsure_metal(g: Glb, m: dict) -> float | None:
    P, F, UV = m["P"], m["F"], m.get("UV")
    area = checks.face_normals(P, F)[1]
    tot = float(area.sum()) or 1.0
    unsure = 0.0
    any_map = False
    for mi, mat in enumerate(m.get("materials") or []):
        sel = m["face_material"] == mi
        if not sel.any():
            continue
        pbr = mat.get("pbrMetallicRoughness") or {}
        mf = float(pbr.get("metallicFactor", 1.0))
        mr = g.texture_image(mat, "metallicRoughnessTexture")
        if mr is not None and UV is not None:
            any_map = True
            M = checks._face_colours(F[sel], UV, mr).mean(1)[:, 2] / 255 * mf
        else:
            M = np.full(int(sel.sum()), mf)
        unsure += float(area[sel][(M > 0.25) & (M < 0.75)].sum())
    return round(unsure / tot, 4) if (any_map or m.get("materials")) else None


def run(path, rec: dict | None = None, over: dict | None = None) -> dict:
    s = dict(DEFAULTS)
    s.update(over or {})
    cs = checks.settings()
    g = Glb.load(path)
    m = g.mesh()
    P, F = m["P"], m["F"]
    rec = rec or {}
    lines, fails, says = [], [], []
    num: dict = {"triangles": int(len(F)), "vertices": int(len(P)), "materials": len(m.get("materials") or []),
                 "axes": {"up": "+Y", "front": "+Z", "units": "metres"}}
    if not len(F):
        return {"lines": ["No triangles: nothing to measure."], "numbers": num, "fails": ["no triangles"], "says": []}
    lo, hi = P.min(0), P.max(0)
    ext = hi - lo
    num["size_m"] = {"width": round(float(ext[0]), 4), "height": round(float(ext[1]), 4), "depth": round(float(ext[2]), 4)}
    num["floor_y_m"] = round(float(lo[1]), 4)
    centre = (lo + hi) / 2
    num["centre_off_m"] = {"x": round(float(centre[0]), 4), "z": round(float(centre[2]), 4)}
    lines.append(f"Size: {ext[0]:.3f} m wide (x), {ext[1]:.3f} m high (y, up), {ext[2]:.3f} m deep (z, front +Z); "
                 f"{len(F):,} triangles, {len(P):,} vertices, {num['materials']} material(s).")
    asked = rec.get("size_m") or {}
    if asked:
        k = next(k for k in ("height", "width", "depth") if k in asked)
        got = {"height": ext[1], "width": ext[0], "depth": ext[2]}[k]
        off = abs(got / asked[k] - 1)
        num["size_check"] = {"by": k, "asked_m": asked[k], "made_m": round(float(got), 4), "off": round(off, 4)}
        if off > s["size_off"]:
            fails.append("wrong size")
            lines.append(f"Real size: asked {asked[k]:g} m {k}, it is {got:.3f} m ({off * 100:.0f}% off) - a fail "
                         "(mesh.tidy sets it).")
        else:
            lines.append(f"Real size: {k} {got:.3f} m, asked {asked[k]:g} m - passes.")
    else:
        says.append("no real size in the record (asset.new size, or mesh.tidy height/width/depth)")
    if abs(lo[1]) > s["floor_tol_m"] and rec.get("kind") != "person":
        fails.append("off the floor")
        lines.append(f"Floor: its lowest point is at y = {lo[1]:.3f} m, not on the floor (0) - a fail (mesh.tidy stands it).")
    diag = float(np.linalg.norm(ext)) or 1.0
    if max(abs(centre[0]), abs(centre[2])) > s["centre_tol"] * diag:
        says.append(f"its centre is {abs(centre[0]):.2f} m / {abs(centre[2]):.2f} m off the origin across the floor")
    e = edges(F, P)
    num["edges"] = e
    lab = checks.components(P, F)
    num["pieces"] = int(len(np.unique(lab)))
    lines.append(f"Surface: {num['pieces']} piece(s), {e['open']:,} open edge(s), {e['non_manifold']:,} non-manifold "
                 f"edge(s), {e['degenerate']:,} triangle(s) of no area.")
    if e["non_manifold"]:
        says.append(f"{e['non_manifold']} non-manifold edge(s) (three or more triangles on one edge)")
    if rec.get("kind") != "person":
        lv = checks.check_level(m, cs)
        num["level"] = {k: v for k, v in lv.items() if k in ("tilt_deg", "structure_deg", "between_deg", "ok")}
        lines.append(lv["line"])
        if not lv["ok"]:
            fails.append("not level")
    lz = checks.check_loose(m, cs)
    num["loose"] = {"ok": lz["ok"], "pieces": lz.get("pieces"), "loose": len(lz.get("loose") or [])}
    lines.append(lz["line"])
    if not lz["ok"]:
        fails.append("floating piece")
    try:
        gl = checks.check_glass(m, g, cs)
        num["glass_share"] = gl["share"]
        lines.append(gl["line"])
        if not gl["ok"]:
            fails.append("blank glass")
    except Exception as ex:  # noqa: BLE001
        lines.append(f"Blank glass: not checked ({type(ex).__name__}: {ex}).")
    th = thin_walls(P, F, s)
    num["thin_walls"] = th
    if th["worst_view"]:
        lines.append(f"Thin walls: the thinnest place seen through is {th['min_mm']} mm; seen from the {th['worst_view']}, "
                     f"{th['worst_share'] * 100:.1f}% of it is under {s['thin_wall_m'] * 1000:g} mm.")
        if th["worst_share"] > s["thin_wall_share"]:
            (fails if rec.get("tier") == "film" else says).append(
                f"thin walls ({th['worst_share'] * 100:.1f}% under {s['thin_wall_m'] * 1000:g} mm from the {th['worst_view']})")
    tx = texels(g, m)
    num["textures"] = tx
    if tx["px_per_m"]:
        names = ", ".join(f"{t['slot']} {t['size'][0]}x{t['size'][1]}" for t in tx["textures"])
        lines.append(f"Texture: {names}; "
                     f"{tx['px_per_m']:.0f} pixels a metre over the surface (10th to 90th percentile "
                     f"{tx['px_per_m_spread'][0]:.0f} to {tx['px_per_m_spread'][1]:.0f}); about "
                     f"{tx['texture_bytes_gpu'] / 1048576:.1f} MB of texture memory uncompressed.")
    else:
        lines.append("Texture: no colour texture.")
    um = unsure_metal(g, m)
    num["unsure_metal_share"] = um
    if um is not None:
        lines.append(f"Metal: {um * 100:.0f}% of the surface is neither metal nor not (metalness 0.25 to 0.75).")
        if um > s["unsure_metal_share"]:
            says.append(f"metal that is not metal: {um * 100:.0f}% of the surface")
    budget = s["triangle_budget"].get(rec.get("tier") or "", None) if rec.get("kind") != "person" else None
    if budget:
        num["triangle_budget"] = budget
        if len(F) > budget:
            says.append(f"{len(F):,} triangles is over the {rec.get('tier')} tier's starting budget of {budget:,} for a "
                        "thing (a starting value, tuned at the gate)")
    num["fails"] = fails
    return {"lines": lines, "numbers": checks.jsonable(num), "fails": fails, "says": says, "ok": not fails}
