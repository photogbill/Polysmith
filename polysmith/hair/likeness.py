"""Build 3b, L1: is the hair like its target? From the gate's own six cameras (gate_hair.VIEWS), Polysmith's renderer on
the very file the engine loads, against the likeness target's own hair (the faces hair.split took, with the target's
own texture):

  outline   the hair's cover in the result (shell, strips past their cut-out, the cap), hidden by the head and the
            target's own body as the target's hair is, against the target hair's: the share of both sides' pixels the
            other side covers within OUTLINE_TOL_PX, each view; the worst view is judged. Where the target is open (no
            surface over the fitted head: a model made from a front portrait) neither side counts
  colour    the mean colour of the hair's pixels in each view, result against target, as a distance on 0..1 (RGB/255);
            the strips' colour is their atlas times their vertex colour, as the engine draws them
  crumple   how crumpled the shell is: the angle between each face's normal and its neighbourhood's (vertex normals
            averaged over SMOOTH_ROUNDS rings); the 90th percentile and the share over CRUMPLE_DEG

bare      (build 3c) the head's skin showing where the target has hair, hair lying under the fitted head's skin by
            up to UNDER_MM included; a view where the target's hair covers under OPEN_VIEW_SHARE of the head's outline is open
            (a model made from a front portrait, from behind) and not judged: the share of the target's hair pixels, worst view (a template skull fitted larger
            than the generated hair left its top bare in the engine while outline, which leaves such hair out as an
            open target, passed)

Against the portrait too (build 3c, C5 and C6; with rec given): the hair's colour as the portrait's camera sees it
(portrait_colour) and its outline against the portrait's hair; each fail says which target it was judged against.

The numbers measure likeness and smoothness, not cover (hair_gate's numbers do that). Starting limits in
gate\\hair_sets\\hair.json under "likeness", tuned at the gate.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from ..geom.meshio import Glb
from ..head import render
from . import common as C
from .pictures import cam

SMOOTH_ROUNDS = 4
CRUMPLE_DEG = 30.0
NEAR_MM = 25.0
OUTLINE_TOL_PX = 2      # outlines agreeing within this many pixels (of 384) agree
OPEN_TOL_MM = 8.0       # the target's nearest surface this far behind the fitted head: the target is open there          # the crumple is judged on the shell within this of the scalp
UNDER_MM = 30.0
OPEN_VIEW_SHARE = 0.25
LIMITS = {"bare_share_max": 0.25, "outline_overlap_min": 0.85, "colour_distance_max": 0.10, "crumple_p90_deg_max": 25.0,
          "portrait_colour_distance_max": 0.10, "portrait_outline_overlap_min": 0.80,
          "portrait_bare_share_max": 0.15}     # build F, F1: the head's skin where the portrait has hair, from its camera


def portrait_measure(rec: dict, result_glb: Path, head: tuple, target: dict, hair_faces: np.ndarray, lim: dict,
                     picture: Path | None = None) -> dict | None:
    """C5 and C6: the result against the portrait (polysmith/hair/portrait.py): its hair's colour as the portrait's
    camera sees it, and its outline against the portrait's hair. None when the head has no portrait or landmarks."""
    from . import portrait as PO
    po = PO.load(rec)
    if po is None:
        return None
    mask, info = PO.hair_mask(po["rgb"], po["pts2d"])
    if mask.sum() < 200:
        return {"said": "no hair found in the portrait", "mask": info}
    st = PO.stats(po["rgb"], mask)
    body_F = target["F"][np.setdiff1d(np.arange(len(target["F"])), hair_faces)]
    o = PO.outline(po, mask, _result_meshes(result_glb), head, (target["P"], target["F"], body_F), picture, st)
    fails = []
    if o["portrait_colour_distance"] is not None and o["portrait_colour_distance"] > lim["portrait_colour_distance_max"]:
        fails.append(f"portrait colour: {o['portrait_colour_distance']:.2f} from the portrait's hair (result "
                     f"{o['result_stats']['rgb_mean']}, portrait {st['rgb_mean']}; limit "
                     f"{lim['portrait_colour_distance_max']})")
    if o["outline_overlap"] < lim["portrait_outline_overlap_min"]:
        fails.append(f"outline against the portrait: {o['outline_overlap']:.2f} overlap with the portrait's hair "
                     f"(limit {lim['portrait_outline_overlap_min']})")
    if o.get("portrait_hair_over_the_head_pixels", 0) > 200 and \
            o["bare_share_against_portrait"] > lim.get("portrait_bare_share_max", 0.15):
        fails.append(f"head bare where the portrait has hair: {o['bare_share_against_portrait']:.3f} of the portrait's "
                     f"hair over the head shows the head's skin (limit {lim.get('portrait_bare_share_max', 0.15)})")
    return {"portrait_stats": st, "mask": info, **o, "fails": fails}


def _result_meshes(path: Path) -> list[dict]:
    """Each primitive of the hair file: positions, faces, UVs, its colour texture (RGBA), cut-out, vertex colour."""
    g = Glb.load(path)
    out = []
    for node in g.j.get("nodes") or []:
        if "mesh" not in node:
            continue
        mesh = g.j["meshes"][node["mesh"]]
        for prim in mesh["primitives"]:
            a = prim["attributes"]
            mat = g.j["materials"][prim["material"]] if "material" in prim else {}
            im = g.texture_image(mat, "baseColorTexture")
            out.append({"name": mesh["name"],
                        "P": g.accessor(a["POSITION"]).astype(np.float64),
                        "F": g.accessor(prim["indices"]).reshape(-1, 3).astype(np.int64),
                        "UV": g.accessor(a["TEXCOORD_0"]).astype(np.float64) if "TEXCOORD_0" in a else None,
                        "tex": None if im is None else np.asarray(im.convert("RGBA"), np.float64),
                        "masked": mat.get("alphaMode") in ("MASK", "BLEND"),
                        "cut": float(mat.get("alphaCutoff", 0.5)),
                        "vcol": g.accessor(a["COLOR_0"]).astype(np.float64)[:, :4] if "COLOR_0" in a else None})
    return out


def _draw_result(meshes: list[dict], cm: dict, depth: bool = False):
    """(mask, rgb): the nearest solid hair pixel of all meshes (strips' cut-out looked through, as the engine's alpha
    hash shows what lies behind a gap), its colour as drawn (texture times vertex colour)."""
    size = int(cm["size"])
    best_d = np.full((size, size), np.inf)
    rgb = np.zeros((size, size, 3))
    for m in meshes:
        live = np.ones(len(m["F"]), bool)
        tex3 = [m["tex"][..., :3]] if m["tex"] is not None else None
        texa = [np.repeat(m["tex"][..., 3:4], 3, 2)] if (m["tex"] is not None and m["masked"]) else None
        done = np.zeros((size, size), bool)
        for _peel in range(4):
            Fi = np.nonzero(live)[0]
            if not len(Fi):
                break
            Fl = m["F"][Fi]
            r = render.render(m["P"], Fl, cm, m["UV"], tex3, np.zeros(len(Fl), np.int64) if tex3 else None)
            ff, dp = r["face_at"], r["depth"]
            col = r["rgb"]
            if m["vcol"] is not None:
                vc = render.render(m["P"], Fl, cm, colours=m["vcol"][Fl].mean(1)[:, :3] * 255)["rgb"] / 255.0
                va = render.render(m["P"], Fl, cm, colours=np.repeat(m["vcol"][Fl].mean(1)[:, 3:4], 3, 1) * 255)
                col = col * vc
                a_v = va["rgb"][..., 0] / 255.0
            else:
                a_v = np.ones((size, size))
            a = (render.render(m["P"], Fl, cm, m["UV"], texa, np.zeros(len(Fl), np.int64))["rgb"][..., 0] / 255.0
                 if texa else np.ones((size, size)))
            solid = (ff >= 0) & (a * a_v >= m["cut"]) & ~done
            nearer = solid & (dp < best_d)
            best_d[nearer] = dp[nearer]
            rgb[nearer] = col[nearer]
            done |= solid
            gap = (ff >= 0) & ~solid & ~done
            if not gap.any():
                break
            live[Fi[np.unique(ff[gap])]] = False
    if depth:
        return np.isfinite(best_d), rgb, best_d
    return np.isfinite(best_d), rgb


def crumple(P: np.ndarray, F: np.ndarray, scalp: np.ndarray | None = None, k: float | None = None) -> dict:
    """Each face's normal against its neighbourhood's: the vertex normals averaged over SMOOTH_ROUNDS rings, the face's
    three averaged; degrees, 90th percentile and share over CRUMPLE_DEG. A smooth shell turns a few degrees face to
    face; a crumpled lump turns tens."""
    Pw, Fw, _ = C.weld(P, F, 1e-6 * float(np.ptp(P, 0).max()))
    used, inv = np.unique(Fw.ravel(), return_inverse=True)
    Pw, Fw = Pw[used], inv.reshape(-1, 3)
    nf = C.face_normals(Pw, Fw)
    vn = C.vertex_normals(Pw, Fw)
    e = np.r_[Fw[:, [0, 1]], Fw[:, [1, 2]], Fw[:, [2, 0]]]
    for _ in range(SMOOTH_ROUNDS):
        acc = vn.copy()
        np.add.at(acc, e[:, 0], vn[e[:, 1]])
        np.add.at(acc, e[:, 1], vn[e[:, 0]])
        vn = acc / np.maximum(np.linalg.norm(acc, axis=1, keepdims=True), 1e-12)
    ns = vn[Fw].sum(1)
    ns /= np.maximum(np.linalg.norm(ns, axis=1, keepdims=True), 1e-12)
    ang = np.degrees(np.arccos(np.clip((nf * ns).sum(1), -1, 1)))
    if scalp is not None and len(scalp):
        # judged where it shows as a lump: over the skull (within NEAR_MM of the scalp); hanging locks fold by nature
        from scipy.spatial import cKDTree
        span = float(np.ptp(scalp, 0).max())
        near = cKDTree(scalp).query(Pw[Fw].mean(1))[0] < (NEAR_MM * 0.001 / k if k else 0.1 * span)
        if near.sum() >= 20:
            ang = ang[near]
    return {"p90_deg": round(float(np.percentile(ang, 90)), 1), "mean_deg": round(float(ang.mean()), 1),
            "share_over_deg": round(float((ang > CRUMPLE_DEG).mean()), 3), "over_deg": CRUMPLE_DEG}


def measure(target: dict, hair_faces: np.ndarray, result_glb: Path, limits: dict | None = None, size: int = 384,
            picture: Path | None = None, scalp: np.ndarray | None = None, k: float | None = None,
            head: tuple | None = None, rec: dict | None = None, portrait_picture: Path | None = None) -> dict:
    """target: {"P", "F", "UV", "textures" (list of RGB arrays), "face_material"} (the likeness target, stage 00);
    hair_faces: the target faces the split took as hair; head: (P, F) the fitted head the result sits on, which hides
    what lies behind it as the target's own head does. Returns the numbers and their fails."""
    from .gate_hair import VIEWS
    lim = dict(LIMITS)
    lim.update(limits or {})
    Ft = target["F"][hair_faces]
    R = _result_meshes(result_glb)
    allP = np.concatenate([target["P"][np.unique(Ft)]] + [m["P"] for m in R])
    c, r = (allP.min(0) + allP.max(0)) / 2, float(np.ptp(allP, 0).max()) * 0.56
    body_F = target["F"][np.setdiff1d(np.arange(len(target["F"])), hair_faces)]
    rows, pics = [], []
    for name, az, el in VIEWS:
        cm = cam(az, el, c, r, size)
        # what a viewer sees: the target whole (its hair where a hair face is nearest), the result in front of the head
        t = render.render(target["P"], target["F"], cm, target["UV"], target["textures"], target["face_material"])
        tm = np.isin(t["face_at"], hair_faces)
        # the result is hidden as the target's hair is: by the head it sits on and by the target's own body (a bust's
        # shoulders hide the hair behind them)
        rm, rrgb, rdep = _draw_result(R, cm, depth=True)
        occ = render.render(target["P"], body_F, cm)["depth"] if len(body_F) else np.full(tm.shape, np.inf)
        hd = render.render(head[0], head[1], cm)["depth"] if head is not None else np.full(tm.shape, np.inf)
        rm &= rdep < np.minimum(occ, hd) + 1e-6
        # where the target is open (a model made from a front portrait can lack the back of the head: its nearest
        # surface lies behind the fitted head, or it has none where the head is) it has no outline to compare: those
        # pixels count for neither
        tol = OPEN_TOL_MM * 0.001 / k if k else 0.01 * r
        inside = np.isfinite(hd) & ((t["face_at"] < 0) | (t["depth"] > hd + tol))
        # build 3c: the head bare where the target has hair. The target's hair seen in the target, lying in front of
        # the fitted head or under its skin by less than UNDER_MM (a skull fitted larger than the generated hair:
        # the open-target rule below would otherwise leave it out of everything), where the result shows the head's
        # own skin instead of hair
        tm_all = np.isin(t["face_at"], hair_faces)
        near_head = np.isfinite(hd) & (t["depth"] <= hd + UNDER_MM * 0.001 / (k or 1.0))
        bare_px = tm_all & near_head & np.isfinite(hd) & ~rm
        tm &= ~inside
        rm &= ~inside
        # agreement within OUTLINE_TOL_PX (a strand's width at this size): each side's pixels that the other covers
        # nearby, over both sides' pixels
        from scipy.ndimage import binary_dilation
        st_ = np.ones((2 * OUTLINE_TOL_PX + 1,) * 2, bool)
        hit_t = int((tm & binary_dilation(rm, st_)).sum())
        hit_r = int((rm & binary_dilation(tm, st_)).sum())
        ov = (hit_t + hit_r) / max(int(tm.sum()) + int(rm.sum()), 1)
        tc = t["rgb"][tm].mean(0) if tm.any() else np.zeros(3)
        rc = rrgb[rm].mean(0) if rm.any() else np.zeros(3)
        cdist = float(np.linalg.norm(tc - rc) / 255.0 / np.sqrt(3))
        # a view in which the target is open (its hair on or near the head covers under OPEN_VIEW_SHARE of the head's
        # outline: a model made from a front portrait seen from behind, where what shows is the inside of its front)
        # is not judged for bare skin: the build 2d session found the wavy subject's back view reading 0.62, 0.70
        # against a new skull, on a few hundred pixels of that inside
        cover = int((tm_all & near_head).sum()) / max(int(np.isfinite(hd).sum()), 1)
        bare_share = float(bare_px.sum() / max(int((tm_all & near_head).sum()), 1)) if cover >= OPEN_VIEW_SHARE else 0.0
        rows.append({"view": name, "outline_overlap": round(ov, 3), "bare_share": round(bare_share, 4), "bare_judged": cover >= OPEN_VIEW_SHARE, "open_pixels_left_out": int(inside.sum()), "target_pixels": int(tm.sum()),
                     "result_pixels": int(rm.sum()), "target_rgb": np.round(tc).astype(int).tolist(),
                     "result_rgb": np.round(rc).astype(int).tolist(), "colour_distance": round(cdist, 3)})
        if picture is not None:
            im = np.full((size, size, 3), 225.0)
            im[tm & ~rm] = (60, 120, 230)          # the target's hair the result lacks
            im[rm & ~tm] = (230, 70, 60)           # the result's hair the target has not
            im[tm & rm] = (120, 120, 120)
            pics.append(np.hstack([t["rgb"], np.where(rm[..., None], rrgb, 225.0), im]).astype(np.uint8))
    shell = next((m for m in R if m["name"] == "Hair" and not m["masked"]), None)    # a library style has no shell
    cr = crumple(shell["P"], shell["F"], scalp, k) if shell is not None else None
    worst = min(rows, key=lambda x: x["outline_overlap"])
    bare_worst = max(rows, key=lambda x: x["bare_share"])
    colour_worst = max(rows, key=lambda x: x["colour_distance"])
    fails = []
    if worst["outline_overlap"] < lim["outline_overlap_min"]:
        fails.append(f"outline: {worst['outline_overlap']:.2f} overlap with the target's hair from {worst['view']} "
                     f"(limit {lim['outline_overlap_min']})")
    if bare_worst["bare_share"] > lim["bare_share_max"]:
        fails.append(f"head bare where the target has hair: {bare_worst['bare_share']:.3f} of the target's hair from "
                     f"{bare_worst['view']} shows the head's skin (limit {lim['bare_share_max']})")
    if colour_worst["colour_distance"] > lim["colour_distance_max"]:
        fails.append(f"colour: {colour_worst['colour_distance']:.2f} from the target's hair from {colour_worst['view']} "
                     f"(result {colour_worst['result_rgb']}, target {colour_worst['target_rgb']}; limit "
                     f"{lim['colour_distance_max']})")
    if cr is not None and cr["p90_deg"] > lim["crumple_p90_deg_max"]:
        fails.append(f"crumpled shell: its faces turn {cr['p90_deg']:.0f} degrees from the smoothed shell's at the 90th "
                     f"percentile (limit {lim['crumple_p90_deg_max']})")
    if rec is not None:
        pm = portrait_measure(rec, result_glb, head, target, hair_faces, lim, portrait_picture)
        if pm is not None:
            fails = [f"{x} [the generated model]" if not x.startswith("crumpled") else x for x in fails]
            fails += [f"{x} [the portrait]" for x in pm.get("fails") or []]
    else:
        pm = None
    out = {"views": rows, "outline_overlap_worst": worst["outline_overlap"], "portrait": pm,
           "bare_share_worst": bare_worst["bare_share"],
           "colour_distance_worst": colour_worst["colour_distance"], "crumple": cr, "limits": lim, "fails": fails}
    if picture is not None and pics:
        from PIL import Image
        rows_img = [np.vstack(pics[i:i + 2]) for i in range(0, len(pics), 2)]
        Image.fromarray(np.hstack(rows_img)).save(picture)
        out["picture"] = str(picture)
    return out
