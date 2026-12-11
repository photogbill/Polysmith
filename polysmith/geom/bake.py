"""New texture coordinates, and every map carried onto them (Phase 5: O7 mesh.uv and O8 mesh.bake). numpy, scipy, xatlas.

    unwrap(P, F, parts=None, size, padding)     xatlas charts on the welded surface. With parts (a part name per triangle,
                                                from marks), each part is its own mesh in the atlas, so no chart ever
                                                crosses a part's edge ("one chart group per part before any finer
                                                cutting"); xatlas cuts further only where it must.
    texel_map(UV, F, size)                      which triangle, and where in it, every texel of the new map shows
    carry(src, dst, size, same_mesh)            every map of `src` drawn into `dst`'s texture coordinates:
                                                same_mesh  the same triangles with new texture coordinates (mesh.uv): exact
                                                otherwise  the nearest point of src's surface to each texel's point on dst
                                                           (mesh.bake, after retopology): colour, metal, roughness,
                                                           occlusion and emission are looked up there; the normal map is
                                                           src's surface direction (its own normal map included) written
                                                           in dst's tangent frame
    pad(img, filled)                            texels no triangle covers take their nearest covered texel's value, so
                                                filtering and mipmaps never bleed the background into a seam

The texel picture is glTF's: u across, v down from the top.
"""
from __future__ import annotations

import numpy as np
from PIL import Image

from . import raster
from .surface import Surface, tangents, vertex_normals, weld

TIER_PX_PER_M = {"crowd": 128, "named": 512, "principal": 1024, "film": 2048}
TIER_MAX_SIZE = {"crowd": 512, "named": 1024, "principal": 2048, "film": 4096}


def size_for(P: np.ndarray, F: np.ndarray, tier: str, size: int | None = None) -> tuple[int, int]:
    """(texture size, the tier's pixels a metre): enough for the tier's density over the surface (charts fill about
    three quarters of a sheet), a power of two, never over the tier's largest sheet."""
    ppm = TIER_PX_PER_M.get(tier, 512)
    if size:
        return int(size), ppm
    area = float(np.linalg.norm(np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]), axis=1).sum() / 2)
    want = np.sqrt(max(area, 1e-9) / 0.75) * ppm
    s = 256
    while s < want and s < TIER_MAX_SIZE.get(tier, 1024):
        s *= 2
    return s, ppm


def unwrap(P: np.ndarray, F: np.ndarray, parts: np.ndarray | None = None, size: int = 1024, padding: int = 4) -> dict:
    """Charts for the welded surface (P, F). Returns {"P_index" (new vertex -> welded vertex), "F" (on new vertices,
    the same triangles in the same order), "UV" (new vertices), "charts", "parts"}."""
    import xatlas
    atlas = xatlas.Atlas()
    groups = [np.arange(len(F))] if parts is None else [np.nonzero(parts == p)[0] for p in np.unique(parts)]
    groups = [g for g in groups if len(g)]
    locals_ = []
    for g in groups:
        used, inv = np.unique(F[g].ravel(), return_inverse=True)
        locals_.append((g, used))
        atlas.add_mesh(np.ascontiguousarray(P[used], np.float32), np.ascontiguousarray(inv.reshape(-1, 3), np.uint32))
    co = xatlas.ChartOptions()
    co.max_iterations = 2
    po = xatlas.PackOptions()
    po.resolution = int(size)
    po.padding = int(padding)
    po.bilinear = True
    po.bruteForce = False
    atlas.generate(co, po)
    Fo = np.zeros_like(F)
    idx, uvs = [], []
    base = 0
    for k, (g, used) in enumerate(locals_):
        vm, ind, uv = atlas[k]
        if len(ind) != len(g):
            raise RuntimeError(f"xatlas changed a part's triangle count ({len(g)} -> {len(ind)})")
        idx.append(used[vm])
        uvs.append(uv)
        Fo[g] = ind.astype(np.int64) + base
        base += len(vm)
    UV = np.concatenate(uvs).astype(np.float64)
    UV[:, 1] = 1.0 - UV[:, 1]                               # xatlas's v runs up the picture; glTF's runs down
    return {"P_index": np.concatenate(idx), "F": Fo, "UV": UV, "charts": int(atlas.chart_count),
            "parts": len(groups), "size": [int(atlas.width), int(atlas.height)]}


def texel_map(UV: np.ndarray, F: np.ndarray, size: int) -> tuple[np.ndarray, np.ndarray]:
    """(face index per texel (-1 where none), barycentric weights per texel (size, size, 3))."""
    scr = np.c_[UV[:, 0] * size, UV[:, 1] * size, np.zeros(len(UV))]
    _m, _d, _c, face_at = raster.rasterize(scr, F, size)
    fa = face_at.ravel()
    pix = np.nonzero(fa >= 0)[0]
    W = np.zeros((size * size, 3), np.float32)
    if len(pix):
        f = fa[pix]
        X, Y = (pix % size) + 0.5, (pix // size) + 0.5
        A, B, C = scr[F[f, 0]], scr[F[f, 1]], scr[F[f, 2]]
        d = (B[:, 1] - C[:, 1]) * (A[:, 0] - C[:, 0]) + (C[:, 0] - B[:, 0]) * (A[:, 1] - C[:, 1])
        d = np.where(np.abs(d) > 1e-12, d, 1.0)
        w0 = ((B[:, 1] - C[:, 1]) * (X - C[:, 0]) + (C[:, 0] - B[:, 0]) * (Y - C[:, 1])) / d
        w1 = ((C[:, 1] - A[:, 1]) * (X - C[:, 0]) + (A[:, 0] - C[:, 0]) * (Y - C[:, 1])) / d
        w = np.clip(np.c_[w0, w1, 1 - w0 - w1], 0, 1)
        W[pix] = w / np.maximum(w.sum(1, keepdims=True), 1e-9)
    return face_at, W.reshape(size, size, 3)


def sample(img: np.ndarray, uv: np.ndarray) -> np.ndarray:
    """Bilinear look-up of an (h, w, c) float picture at glTF texture coordinates (wrapping, as the default sampler)."""
    h, w = img.shape[:2]
    x = (uv[:, 0] % 1.0) * w - 0.5
    y = (uv[:, 1] % 1.0) * h - 0.5
    x0, y0 = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]
    x0m, x1m = x0 % w, (x0 + 1) % w
    y0m, y1m = y0 % h, (y0 + 1) % h
    return (img[y0m, x0m] * (1 - fx) * (1 - fy) + img[y0m, x1m] * fx * (1 - fy)
            + img[y1m, x0m] * (1 - fx) * fy + img[y1m, x1m] * fx * fy)


def pad(arr: np.ndarray, filled: np.ndarray) -> np.ndarray:
    """Every empty texel takes its nearest filled texel's value."""
    from scipy import ndimage
    if filled.all() or not filled.any():
        return arr
    _d, (iy, ix) = ndimage.distance_transform_edt(~filled, return_indices=True)
    return arr[iy, ix]


def _float(img, mode: str) -> np.ndarray | None:
    if img is None:
        return None
    return np.asarray(img.convert(mode), np.float32) / 255.0


def _closest_on(Ps: np.ndarray, Fs: np.ndarray, Q: np.ndarray, k: int = 8, chunk: int = 200_000):
    """For each point of Q, the nearest point on the triangles (Ps, Fs): (triangle, barycentric weights, distance)."""
    from scipy.spatial import cKDTree
    A, B, C = Ps[Fs[:, 0]], Ps[Fs[:, 1]], Ps[Fs[:, 2]]
    cen = (A + B + C) / 3
    tree = cKDTree(cen)
    k = min(k, len(Fs))
    best_f = np.zeros(len(Q), np.int64)
    best_w = np.zeros((len(Q), 3))
    best_d = np.full(len(Q), np.inf)
    for s in range(0, len(Q), chunk):
        q = Q[s: s + chunk]
        _dd, cand = tree.query(q, k=k)
        cand = cand.reshape(len(q), k)
        for j in range(k):
            f = cand[:, j]
            w, d = _point_tri(q, A[f], B[f], C[f])
            better = d < best_d[s: s + chunk]
            best_d[s: s + chunk][better] = d[better]
            best_f[s: s + chunk][better] = f[better]
            best_w[s: s + chunk][better] = w[better]
    return best_f, best_w, best_d


def _point_tri(p, a, b, c):
    """Closest point on each triangle (Ericson's regions), as barycentric weights, and the distance."""
    ab, ac, ap = b - a, c - a, p - a
    d1, d2 = (ab * ap).sum(1), (ac * ap).sum(1)
    bp = p - b
    d3, d4 = (ab * bp).sum(1), (ac * bp).sum(1)
    cp = p - c
    d5, d6 = (ab * cp).sum(1), (ac * cp).sum(1)
    va = d3 * d6 - d5 * d4
    vb = d5 * d2 - d1 * d6
    vc = d1 * d4 - d3 * d2
    n = len(p)
    w = np.zeros((n, 3))
    denom = va + vb + vc
    denom = np.where(np.abs(denom) > 1e-30, denom, 1e-30)
    v_in, w_in = vb / denom, vc / denom
    w[:] = np.c_[1 - v_in - w_in, v_in, w_in]
    m = (d1 <= 0) & (d2 <= 0)
    w[m] = [1, 0, 0]
    m2 = (d3 >= 0) & (d4 <= d3)
    w[m2] = [0, 1, 0]
    m3 = (d6 >= 0) & (d5 <= d6)
    w[m3] = [0, 0, 1]
    m4 = (vc <= 0) & (d1 >= 0) & (d3 <= 0) & ~(m | m2 | m3)
    t = d1 / np.where(np.abs(d1 - d3) > 1e-30, d1 - d3, 1e-30)
    w[m4] = np.c_[1 - t, t, np.zeros(n)][m4]
    m5 = (vb <= 0) & (d2 >= 0) & (d6 <= 0) & ~(m | m2 | m3 | m4)
    t = d2 / np.where(np.abs(d2 - d6) > 1e-30, d2 - d6, 1e-30)
    w[m5] = np.c_[1 - t, np.zeros(n), t][m5]
    m6 = (va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0) & ~(m | m2 | m3 | m4 | m5)
    t = (d4 - d3) / np.where(np.abs((d4 - d3) + (d5 - d6)) > 1e-30, (d4 - d3) + (d5 - d6), 1e-30)
    w[m6] = np.c_[np.zeros(n), 1 - t, t][m6]
    q = w[:, :1] * a + w[:, 1:2] * b + w[:, 2:3] * c
    return w, np.linalg.norm(p - q, axis=1)


def carry(src: Surface, dst: dict, size: int, same_mesh: bool, faces_src: np.ndarray | None = None) -> dict:
    """Draw every map of `src` into dst's texture coordinates.

    dst: {"P", "F", "UV", "N", "T"} on its own vertices. same_mesh: dst's triangle i is src's triangle faces_src[i]
    (default i) with new texture coordinates. Returns {"maps": {slot: PIL image}, "factors", "covered", "far_m" ...}."""
    face_at, W = texel_map(dst["UV"], dst["F"], size)
    fa = face_at.ravel()
    pix = np.nonzero(fa >= 0)[0]
    f = fa[pix]
    w = W.reshape(-1, 3)[pix].astype(np.float64)
    Fd = dst["F"]
    interp = lambda A: (A[Fd[f, 0]] * w[:, :1] + A[Fd[f, 1]] * w[:, 1:2] + A[Fd[f, 2]] * w[:, 2:3])  # noqa: E731
    pos = interp(dst["P"])
    Nd = interp(dst["N"])
    Nd /= np.maximum(np.linalg.norm(Nd, axis=1, keepdims=True), 1e-12)
    Td4 = interp(dst["T"][:, :3])
    Td = Td4 - Nd * (Td4 * Nd).sum(1, keepdims=True)
    Td /= np.maximum(np.linalg.norm(Td, axis=1, keepdims=True), 1e-12)
    wd = np.sign(dst["T"][Fd[f, 0], 3])
    Bd = np.cross(Nd, Td) * wd[:, None]
    info = {"texels": int(len(pix)), "size": int(size)}
    if same_mesh:
        sf = f if faces_src is None else faces_src[f]
        sw = w
        info["far_m"] = 0.0
    else:
        sf, sw, dist = _closest_on(src.P, src.F, pos)
        diag = float(np.linalg.norm(src.P.max(0) - src.P.min(0))) or 1.0
        info["far_m"] = round(float(np.percentile(dist, 99)), 5)
        info["far_share_of_size"] = round(float(np.percentile(dist, 99)) / diag, 5)
    Fs = src.F
    sinterp = lambda A: (A[Fs[sf, 0]] * sw[:, :1] + A[Fs[sf, 1]] * sw[:, 1:2] + A[Fs[sf, 2]] * sw[:, 2:3])  # noqa: E731
    suv = sinterp(src.UV)
    Ns = sinterp(src.N)
    Ns /= np.maximum(np.linalg.norm(Ns, axis=1, keepdims=True), 1e-12)
    smat = src.FM[sf]
    mats = src.maps()
    n = size * size
    out = {"col": np.zeros((n, 4), np.float32), "mr": np.zeros((n, 3), np.float32), "em": np.zeros((n, 3), np.float32),
           "nrm": np.zeros((n, 3), np.float32)}
    have = {"col": False, "mr": False, "occ": False, "em": False, "nrm": False}
    Ts = src.T
    for mi, d in mats.items():
        sel = smat == mi
        if not sel.any():
            continue
        fac = d["factors"]
        uvs = suv[sel]
        img = _float(d["baseColorTexture"], "RGBA")
        col = sample(img, uvs) if img is not None else np.ones((int(sel.sum()), 4), np.float32)
        out["col"][pix[sel]] = col * np.asarray(fac["baseColor"], np.float32)
        have["col"] |= img is not None or fac["baseColor"] != [1, 1, 1, 1]
        mr = _float(d["metallicRoughnessTexture"], "RGB")
        oc = _float(d["occlusionTexture"], "RGB")
        v = np.ones((int(sel.sum()), 3), np.float32)
        if mr is not None:
            s_ = sample(mr, uvs)
            v[:, 1], v[:, 2] = s_[:, 1], s_[:, 2]
            have["mr"] = True
        v[:, 1] *= fac["roughness"]
        v[:, 2] *= fac["metallic"]
        if oc is not None:
            v[:, 0] = sample(oc, uvs)[:, 0]
            have["occ"] = True
        out["mr"][pix[sel]] = v
        em = _float(d["emissiveTexture"], "RGB")
        if em is not None:
            out["em"][pix[sel]] = sample(em, uvs) * np.asarray(fac["emissive"], np.float32)
            have["em"] = True
        nm = _float(d["normalTexture"], "RGB")
        nw = Ns[sel]
        if nm is not None and Ts is not None:
            t = sinterp(Ts[:, :3])[sel]
            t = t - nw * (t * nw).sum(1, keepdims=True)
            t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-12)
            ws = np.sign(Ts[Fs[sf[sel], 0], 3])
            b = np.cross(nw, t) * ws[:, None]
            ts = sample(nm, uvs) * 2 - 1
            ts[:, :2] *= fac["normal_scale"]
            nw = t * ts[:, :1] + b * ts[:, 1:2] + nw * ts[:, 2:3]
            nw /= np.maximum(np.linalg.norm(nw, axis=1, keepdims=True), 1e-12)
            have["nrm"] = True
        if not same_mesh:
            have["nrm"] = True                               # the shape's own detail is worth a map after retopology
        out["nrm"][pix[sel]] = np.c_[(nw * Td[sel]).sum(1), (nw * Bd[sel]).sum(1), (nw * Nd[sel]).sum(1)]
    filled = np.zeros(n, bool)
    filled[pix] = True
    filled = filled.reshape(size, size)
    res = {}

    def pic(a, mode):
        a = pad(a.reshape(size, size, -1), filled)
        return Image.fromarray(np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8), mode)

    res["baseColorTexture"] = pic(out["col"], "RGBA") if have["col"] else None
    if have["mr"] or have["occ"]:
        img = pic(out["mr"], "RGB")
        res["metallicRoughnessTexture"] = img if have["mr"] else None
        res["occlusionTexture"] = img if have["occ"] else None
    if have["em"]:
        res["emissiveTexture"] = pic(out["em"], "RGB")
    if have["nrm"]:
        nn = out["nrm"]
        nn[~filled.ravel()] = [0, 0, 1]
        res["normalTexture"] = pic(nn * 0.5 + 0.5, "RGB")
    fac0 = mats[min(mats)]["factors"] if mats else {}
    factors = {"baseColor": [1, 1, 1, 1], "metallic": 1.0 if have["mr"] else float(fac0.get("metallic", 0.0)),
               "roughness": 1.0 if have["mr"] else float(fac0.get("roughness", 1.0)),
               "emissive": [1, 1, 1], "double_sided": bool(fac0.get("double_sided"))}
    info["covered_share"] = round(len(pix) / n, 4)
    info["maps"] = [k for k, v in res.items() if v is not None]
    return {"maps": res, "factors": factors, "info": info}


def new_uvs(src: Surface, tier: str, parts: np.ndarray | None = None, size: int | None = None, padding: int = 0) -> dict:
    """mesh.uv on one surface: welded, unwrapped (by part when given), every map carried across exactly. Returns the
    mesh to write ({"P", "F", "UV", "N", "T"}) and the maps."""
    Pw, Fw, inv = weld(src.P, src.F)
    size, ppm = size_for(Pw, Fw, tier, size)
    padding = padding or max(2, size // 256)
    u = unwrap(Pw, Fw, parts, size, padding)
    P = Pw[u["P_index"]]
    # each new vertex takes the normal of the corners it came from (averaged where the old file split it)
    N = np.zeros_like(P)
    for k in range(3):
        np.add.at(N, u["F"][:, k], src.N[src.F[:, k]])
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    bad = ~np.isfinite(N).all(1) | (np.linalg.norm(N, axis=1) < 0.5)
    if bad.any():
        N[bad] = vertex_normals(P, u["F"])[bad]
    T = tangents(P, u["F"], u["UV"], N)
    dst = {"P": P, "F": u["F"], "UV": u["UV"], "N": N, "T": T}
    c = carry(src, dst, size, same_mesh=True)
    A = np.linalg.norm(np.cross(P[u["F"][:, 1]] - P[u["F"][:, 0]], P[u["F"][:, 2]] - P[u["F"][:, 0]]), axis=1) / 2
    UVp = u["UV"] * size
    a2 = np.abs((UVp[u["F"][:, 1]] - UVp[u["F"][:, 0]])[:, 0] * (UVp[u["F"][:, 2]] - UVp[u["F"][:, 0]])[:, 1]
                - (UVp[u["F"][:, 2]] - UVp[u["F"][:, 0]])[:, 0] * (UVp[u["F"][:, 1]] - UVp[u["F"][:, 0]])[:, 1]) / 2
    got_ppm = float(np.sqrt(a2.sum() / max(A.sum(), 1e-12)))
    return {"mesh": dst, **c, "unwrap": {"charts": u["charts"], "parts": u["parts"], "size": size,
                                          "vertices_before": int(len(src.P)), "vertices_after": int(len(P)),
                                          "px_per_m": round(got_ppm, 1), "tier_px_per_m": ppm,
                                          "old_charts": charts_of(src.UV, src.F)}}


def charts_of(UV: np.ndarray, F: np.ndarray) -> int:
    """How many pieces the texture layout is in (triangles joined where they share a texture coordinate)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    q = np.round(UV * 1e5).astype(np.int64)
    _, inv = np.unique(q, axis=0, return_inverse=True)
    inv = inv.ravel()
    Fv = inv[F]
    n = int(Fv.max()) + 1 if len(Fv) else 0
    e = np.concatenate([Fv[:, [0, 1]], Fv[:, [1, 2]], Fv[:, [2, 0]]])
    g = coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n))
    k, lab = connected_components(g, directed=False)
    return int(len(np.unique(lab[np.unique(Fv)])))
