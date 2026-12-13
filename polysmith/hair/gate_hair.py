"""The gate's Hair set (section 9.1 of the plan, R10), run by hair.gate.

The numbers first, before anyone looks, from the very file the engine draws, by Polysmith's own renderer (fixed views:
front, both sides, back, two from above, 384 pixels):

  scalp showing   the share of the scalp (the template's skin under the hair) that can be seen past the hair: the
                  shell opaque, the cards where their cut-out is solid (only the nearest card counts, so this errs
                  toward showing scalp)
  edge-on         the share of the strips' seen area that faces the view at under ten degrees (a strip seen edge-on
                  reads as a line)
  overdraw        how many hair layers cover each pixel of the hair (95th percentile)
  triangles       per mesh

Then the engine draws the stills (gate/gate_hair.gd) with its own materials set as a game would (anisotropy, alpha
hash) and its spring bones built from hair_sway.json. A run whose numbers pass waits for a look (gate.result: pass, or
fail with named defects and where, e.g. 'scalp showing').
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from .. import engines, gate, paths, store
from ..geom import cameras, raster
from ..geom.meshio import Glb
from ..head import render
from . import common as C
from .pictures import cam

GATE = paths.root() / "gate"
WIN = sys.platform == "win32"
VIEWS = (("front", 0, 0), ("left", 90, 0), ("right", -90, 0), ("back", 180, 0), ("top_back", 180, 55),
         ("top_front", 0, 55))


def _meshes(path: Path) -> dict:
    """Each mesh of the hair file by name: positions, faces, UVs, and its colour texture's alpha (or None)."""
    g = Glb.load(path)
    out = {}
    for ni, node in enumerate(g.j.get("nodes") or []):
        if "mesh" not in node:
            continue
        mesh = g.j["meshes"][node["mesh"]]
        for prim in mesh["primitives"]:
            a = prim["attributes"]
            P = g.accessor(a["POSITION"]).astype(np.float64)
            F = g.accessor(prim["indices"]).reshape(-1, 3).astype(np.int64)
            UV = g.accessor(a["TEXCOORD_0"]).astype(np.float64) if "TEXCOORD_0" in a else None
            mat = g.j["materials"][prim["material"]] if "material" in prim else {}
            alpha = None
            if mat.get("alphaMode") in ("MASK", "BLEND"):
                im = g.texture_image(mat, "baseColorTexture")
                if im is not None and im.mode == "RGBA":
                    alpha = np.asarray(im.getchannel("A"), np.float64)
            cut = float(mat.get("alphaCutoff", 0.5))
            col = g.accessor(a["COLOR_0"]).astype(np.float64)[:, 3] if "COLOR_0" in a else None
            out[mesh["name"]] = {"P": P, "F": F, "UV": UV, "alpha": alpha, "cut": cut, "vertex_alpha": col}
    return out


PEELS = 4               # layers looked through where a strip is cut out
HAIRLINE_MM = 5.0      # the scalp's own border (the hairline) is meant to show a little: it is left out of the share


def measure(hair_glb: Path, scalp_P: np.ndarray, scalp_F: np.ndarray, head_P: np.ndarray, head_F: np.ndarray,
            limits: dict, size: int = 384, k: float | None = None, picture: Path | None = None) -> dict:
    M = _meshes(hair_glb)
    if k:
        from scipy.spatial import cKDTree
        loops = C.boundary_loops(scalp_F)
        if loops:
            edge_pts = scalp_P[np.concatenate(loops)]
            dmin = cKDTree(edge_pts).query(scalp_P[scalp_F].mean(1))[0]
            inner = dmin > HAIRLINE_MM * 0.001 / k
            head_F = np.r_[head_F, scalp_F[~inner]]
            scalp_F = scalp_F[inner]
    allP = np.concatenate([m["P"] for m in M.values()] + [head_P])
    c, r = (allP.min(0) + allP.max(0)) / 2, float(np.ptp(allP, 0).max()) * 0.56
    cards = M.get("HairCards")
    shell = M.get("Hair")
    scalp_seen, scalp_all, edge, over = 0, 0, [], []
    pics = []
    for name, az, el in VIEWS:
        cm = cam(az, el, c, r, size)
        # the head with its scalp faces known
        HP = np.r_[head_P, scalp_P]
        HF = np.r_[head_F, scalp_F + len(head_P)]
        is_scalp = np.r_[np.zeros(len(head_F), bool), np.ones(len(scalp_F), bool)]
        hf, hd = cameras.id_buffer(HP, HF, cm)
        sc = (hf >= 0) & is_scalp[np.clip(hf, 0, None)]
        # only scalp that faces the camera: the template's eye and mouth openings otherwise show the inside of the scalp
        # at the back of the head, which no one sees in the game (the eyes and teeth close them)
        Nf = C.face_normals(HP, HF)
        look = np.asarray(cm["eye"], float) - np.asarray(cm["target"], float)     # ortho: one direction for the view
        toward = (Nf @ look) > 0
        sc &= toward[np.clip(hf, 0, None)]
        scalp_all += int(sc.sum())
        covered = np.zeros_like(sc)
        sf = None
        cf = None
        for mname, mm in M.items():
            # peeled: where the nearest face is cut out (a gap in a strip), what lies behind it in the same mesh (the cap,
            # another strip) is looked at too, as the engine's alpha hash shows it
            live = np.ones(len(mm["F"]), bool)
            for peel in range(PEELS):
                Fi = np.nonzero(live)[0]
                if not len(Fi):
                    break
                Fl = mm["F"][Fi]
                rr = render.render(mm["P"], Fl, cm, mm["UV"],
                                   [np.repeat(mm["alpha"][..., None], 3, 2)] if mm["alpha"] is not None else None,
                                   np.zeros(len(Fl), np.int64))
                ffl, dp = rr["face_at"], rr["depth"]
                ff = np.where(ffl >= 0, Fi[np.clip(ffl, 0, None)], -1)
                a = rr["rgb"][..., 0] / 255.0 if mm["alpha"] is not None else np.ones(ff.shape)
                if mm["vertex_alpha"] is not None:
                    va = render.render(mm["P"], Fl, cm,
                                       colours=np.repeat(mm["vertex_alpha"][Fl].mean(1, keepdims=True) * 255, 3, 1))
                    a = a * va["rgb"][..., 0] / 255.0
                solid = (ff >= 0) & (a >= mm["cut"])
                covered |= solid & (dp < hd + 1e-6)
                if peel == 0:
                    if mname == "Hair":
                        sf = ff
                    if mname == "HairCards":
                        cf = ff
                gap = (ff >= 0) & ~solid & sc & ~covered
                if not gap.any():
                    break
                live[np.unique(ff[gap])] = False
        if cards is not None:
            # strips seen edge-on: area-weighted, facing either way
            Fc = cards["F"]
            n = np.cross(cards["P"][Fc[:, 1]] - cards["P"][Fc[:, 0]], cards["P"][Fc[:, 2]] - cards["P"][Fc[:, 0]])
            A = np.linalg.norm(n, axis=1)
            _, _, fwd = cameras.basis(cm)
            cosv = np.abs(n @ fwd) / np.maximum(A, 1e-18)
            vis = np.zeros(len(Fc), bool)
            vis[np.unique(cf[cf >= 0])] = True
            if vis.any():
                edge.append(float((A * (cosv < 0.17))[vis].sum() / max(A[vis].sum(), 1e-18)))
            # overdraw: every strip (its own connected piece: a strip's length varies, build 3c C7) drawn alone, the
            # layers counted
            cnt = np.zeros((size, size), np.int32)
            scr = cameras.project(cards["P"], cm)
            if "strip_of" not in cards:
                cards["strip_of"] = C.components(len(Fc), C.face_adjacency(Fc))
            fblk = cards["strip_of"]
            nb = int(fblk.max()) + 1 if len(fblk) else 0
            for b in range(nb):
                fi = np.nonzero(fblk == b)[0]
                if not len(fi):
                    continue
                _m, _d, _c, fa = raster.rasterize(scr, Fc[fi], size)
                cnt += (fa >= 0)
            if sf is not None:
                cnt += (sf >= 0)
            hairpix = cnt > 0
            if hairpix.any():
                over.append(np.percentile(cnt[hairpix], 95))
        scalp_seen += int((sc & ~covered).sum())
        if picture is not None:
            im = np.full((size, size, 3), 225, np.uint8)
            im[hf >= 0] = (150, 150, 150)
            im[covered] = (70, 55, 80)
            im[sc & ~covered] = (235, 40, 30)
            pics.append(im)
    share = scalp_seen / max(scalp_all, 1)
    if picture is not None and pics:
        from .pictures import grid
        grid(pics).save(picture)
    tri = {k: int(len(v["F"])) for k, v in M.items()}
    fails = []
    lim = limits or {}
    if share > float(lim.get("scalp_showing_share", 0.02)):
        fails.append(f"scalp showing: {share:.3f} of the scalp is seen past the hair (limit {lim.get('scalp_showing_share', 0.02)})")
    e = max(edge) if edge else 0.0
    if e > float(lim.get("edge_on_share", 0.4)):
        fails.append(f"strips seen edge-on: {e:.2f} of the strips' seen area (limit {lim.get('edge_on_share', 0.4)})")
    od = float(max(over)) if over else 0.0
    if od > float(lim.get("overdraw_p95", 16)):
        fails.append(f"overdraw: {od:.0f} layers at the 95th percentile (limit {lim.get('overdraw_p95', 16)})")
    tl = lim.get("triangles") or {}
    if shell is not None and tri.get("Hair", 0) > int(tl.get("shell", 8000)):
        fails.append(f"the shell has {tri['Hair']} triangles (limit {tl.get('shell')})")
    if cards is not None and tri.get("HairCards", 0) > int(tl.get("cards", 40000)):
        fails.append(f"the cards have {tri['HairCards']} triangles (limit {tl.get('cards')})")
    if scalp_all == 0:
        fails.append("scalp showing: no scalp pixel was found facing any view, so the share means nothing (the scalp's "
                     "faces may be wound inward)")
    return {"scalp_pixels_seen_or_covered": int(scalp_all), "scalp_showing_share": round(share, 4), "hairline_band_left_out_mm": HAIRLINE_MM if k else 0, "edge_on_share_worst_view": round(e, 3),
            "overdraw_p95": od, "triangles": tri, "fails": fails, "views": [v[0] for v in VIEWS], "size": size}


def run(rec: dict, hair_glb: Path, head_glb: Path | None, sway: dict, points: dict, numbers: dict, light: str, who: str,
        say=None, head_flat_rgb=None) -> dict:
    say = say or (lambda m: None)
    aid = rec["id"]
    S = json.loads((GATE / "hair_sets" / "hair.json").read_text(encoding="utf-8"))
    lp = gate.light_presets()
    if light not in lp:
        raise gate.GateError(f"no light preset {light!r}; the presets are {', '.join(sorted(lp))}")
    store.check_tools(rec, ["godot"])
    rid = f"{datetime.now():%Y%m%d-%H%M%S}_hair"
    out = paths.ensure(store.folder(aid) / "gate" / rid)
    inp = {"hair": hair_glb.resolve().as_posix(), "head": head_glb.resolve().as_posix() if head_glb else "",
           "out": out.resolve().as_posix(), "set": S, "light": json.loads(lp[light].read_text(encoding="utf-8")),
           "sway": sway or {}, "points": points,
           "head_flat_rgb": [float(x) / 255.0 for x in head_flat_rgb] if head_flat_rgb is not None else []}
    (out / "input.json").write_text(json.dumps(inp, indent=1), encoding="utf-8")
    (out / "numbers.json").write_text(json.dumps(numbers, indent=1, default=str), encoding="utf-8")
    exe = gate.godot_program()
    cmd = [exe, "--path", str(GATE), "--rendering-method", "forward_plus", "--windowed", "--resolution", "320x180",
           "--script", "res://gate_hair.gd", "--", "--input", str(out / "input.json")]
    (out / "command.json").write_text(json.dumps({"command": cmd, "started": store.now(), "who": who}, indent=1),
                                      encoding="utf-8")
    say(f"hair.gate: {aid} in the engine, the hair set, light {light}")
    t0 = time.time()
    with open(out / "godot.log", "w", encoding="utf-8", errors="replace") as lf:
        try:
            p = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT, cwd=str(out), env=engines.child_env("godot"),
                               timeout=900, creationflags=(0x00004000 if WIN else 0))
            code = p.returncode
        except subprocess.TimeoutExpired:
            code = -1
    secs = round(time.time() - t0, 1)
    rp = out / "result.json"
    if not rp.is_file():
        tail = "\n".join((out / "godot.log").read_text(encoding="utf-8", errors="replace").splitlines()[-25:])
        raise gate.GateError(f"the engine wrote no result (exit {code}, {secs} s). Its whole output: {out / 'godot.log'}\n{tail}")
    res = json.loads(rp.read_text(encoding="utf-8"))
    if res.get("errors"):
        raise gate.GateError("the engine could not judge it: " + "; ".join(res["errors"]))
    fails = list(numbers.get("fails") or [])
    # build R, R0.2 on the stills (polysmith/hair/reads.py until block R0's shared measure exists): black and clipped
    # white inside the subject's outline
    from . import reads as RD
    shares, sfails = RD.stills_fails([s["file"] for s in res.get("stills") or []], RD.limits(S))
    numbers["stills_shares"] = shares
    numbers["fails"] = list(numbers.get("fails") or []) + sfails
    fails += sfails
    (out / "numbers.json").write_text(json.dumps(numbers, indent=1, default=str), encoding="utf-8")
    cur = store.current_stage(rec)
    state_s = "failed" if fails else "waiting for a look"
    judged = {"run": rid, "set": "hair", "light": light, "stage": store.stage_dir(rec, cur).name,
              "model_sha256": (cur.get("output") or {}).get("sha256"), "state": state_s, "measurement_fails": fails,
              "numbers": numbers, "measure": res.get("measure"), "springs": res.get("springs"),
              "materials_loaded": res.get("materials") or [], "stills": [s["file"] for s in res.get("stills") or []],
              "notes": (res.get("notes") or []) + (["the head has no skin of its own yet: drawn in the subject's "
                                                     "measured skin tone as a flat colour (R4.5 pending)"]
                                                    if head_flat_rgb is not None else []),
              "engine": res.get("godot"), "adapter": res.get("adapter"),
              "seconds": secs, "by": who, "at": store.now()}
    (out / "judged.json").write_text(json.dumps(judged, indent=1, default=str), encoding="utf-8")
    rec = store.load(aid)
    rec["gate"] = {"state": state_s, "run": rid, "set": "hair", "light": light, "stage": judged["stage"],
                   "model_sha256": judged["model_sha256"], "measurement_fails": fails, "at": judged["at"]}
    rec.setdefault("gate_runs", []).append({k: judged[k] for k in ("run", "set", "light", "stage", "state", "at", "by")})
    store.save(rec)
    return judged
