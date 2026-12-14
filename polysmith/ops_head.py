"""Phase 2's operations: the head (section 5.1 of the plan), and the head on its body.

Registered with ops.py's own @op, so the connector, the window and the command line all have them. Every changing
operation checkpoints first (store.begin_stage); nothing is deleted.

    head.new          a head asset: the likeness target (stage H1's model), the portrait, and optionally the body
    head.landmarks    H2: the 478 face points on the target, on the template and in the portrait
    head.fit          H3, H4: align, warp and fit the template to the target
    head.delight      the portrait's own lighting taken out (named mesh.delight until the object lane took that name)
    head.bake         H5: colour from the portrait and the target; detail as a normal map
    head.skin_detail  H5b: pore-scale relief and roughness by rule
    head.eyes         H6: eyeballs set, lids closed onto them, iris colour
    head.mouth        H7: teeth, gums and tongue placed from the jaw
    head.shapes       H8: the template's expression shapes carried onto the wrapped head, and checked
    head.lod          H9: the close-up head and the gameplay head (its short list of shapes)
    head.export       the head as a .glb with its shapes by ARKit name (the stage's model)
    head.gate         H10: the head set in the game engine
    head.join         B2: the head on its body at the collar (Blender)
    body.weights_transfer  B4: the head's weights from the body by match and fill
    recipe.head_only  the whole chain above, in order
"""
from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

from . import log, paths, store
from .ops import AXES, done, op, _asset, _rel

PICTURE_TYPES = (".png", ".jpg", ".jpeg", ".webp")


def _head(rec: dict) -> dict:
    h = rec.get("head")
    if not h:
        raise store.StoreError(f"{rec['id']} is not a head asset (make one with head.new)")
    return h


def _in_file(rec: dict, rel: str) -> Path:
    return store.folder(rec["id"]) / rel


def _take_in(rec: dict, src: Path, role: str) -> str:
    """Copy a source file into in\\ and record it (with its hash) among the asset's sources."""
    src = Path(src)
    if not src.is_file():
        raise store.StoreError(f"{role}: no file at {src}")
    dst = store.folder(rec["id"]) / "in" / f"{role}{src.suffix.lower()}"
    shutil.copyfile(src, dst)
    rel = f"in/{dst.name}"
    rec.setdefault("sources", []).append({"file": rel, "role": role, "sha256": store.sha256(dst),
                                          "bytes": dst.stat().st_size, "from": str(src), "taken_in": store.now()})
    side = src.with_suffix(".prov.json")
    if side.is_file():
        shutil.copyfile(side, dst.with_suffix(".prov.json"))
    return rel


def _head_dir(rec: dict, *parts) -> Path:
    return paths.ensure(store.folder(rec["id"]).joinpath("head", *parts))


def _stamp() -> str:
    return f"{datetime.now():%Y%m%d-%H%M%S}"


# ------------------------------------------------------------------------------------------------ head.new
def _new_dry(inp, who, ctx):
    for k in ("target", "portrait"):
        if not Path(str(inp.get(k) or "")).is_file():
            raise store.StoreError(f"{k}: no file at {inp.get(k)}")
    return {"status": "dry_run", "would": f"make a head asset from {Path(inp['target']).name} (the likeness target) with the "
            f"portrait {Path(inp['portrait']).name}" + (f" and the body {Path(inp['body']).name}" if inp.get("body") else ""),
            "changes": 0}


@op("head.new", "change", "A head asset (section 5.1): the likeness target (a head-and-shoulders model made from the "
    "portrait, stage H1), the portrait itself, and optionally the person's rigged body for head.join. The target becomes "
    "stage 00_in.",
    {"target": "required: the likeness target, a model file (.glb ...)", "portrait": "required: the portrait (.png, .jpg)",
     "body": "optional: the person's rigged body (.glb with a skeleton), for head.join",
     "name": "optional: the asset's name (default from the target's file name)",
     "template": "optional: ict (default) or makehuman", "tier": "optional: named | principal | film (default principal)",
     "test_only": "optional", "note": "optional"}, dry=_new_dry)
def _head_new(inp, who, ctx):
    from .head import template as tm
    target, portrait = Path(str(inp["target"])), Path(str(inp["portrait"]))
    if portrait.suffix.lower() not in PICTURE_TYPES:
        raise store.StoreError(f"portrait: {portrait.name} is not a picture ({', '.join(PICTURE_TYPES)})")
    tname = str(inp.get("template") or "ict")
    if tname not in tm.names():
        raise store.StoreError(f"template: {tname!r} is not one of {', '.join(tm.names())}")
    rec = store.create(target, str(inp.get("name") or ""), "person", str(inp.get("tier") or "principal"), None, who,
                       bool(inp.get("test_only")), str(inp.get("note") or ""))
    rec["sources"][0]["role"] = "likeness_target"
    h = {"template": tname, "portrait": _take_in(rec, portrait, "portrait")}
    if inp.get("body"):
        h["body"] = _take_in(rec, Path(str(inp["body"])), "body")
    rec["head"] = h
    store.save(rec)
    st, d = store.begin_stage(rec, "in", who, {"file": target.name, "role": "likeness target"},
                              ["polysmith"] + ([] if target.suffix.lower() == ".glb" else ["blender"]))
    copied = store.folder(rec["id"]) / "in" / target.name
    if target.suffix.lower() == ".glb":
        shutil.copyfile(copied, d / "model.glb")
        res = {"converted": False}
    else:
        from . import blender
        res = blender.run("to_glb.py", ["--in", str(copied), "--to", str(d / "model.glb")], d / "_run", name="to_glb",
                          who=who)
    store.finish_stage(rec, st, ctx.get("run_id", ""), res)
    from .geom.meshio import Glb
    lo, hi = Glb.load(d / "model.glb").bounds()
    return done({"asset": rec["id"], "template": tname, "portrait": h["portrait"], "body": h.get("body"),
                 "target_size_m_as_given": [round(float(x), 4) for x in (hi - lo)], "axes": AXES},
                "head.landmarks")


# ------------------------------------------------------------------------------------------------ head.landmarks
@op("head.landmarks", "change", "H2: the 478 face points (MediaPipe's numbering) found on the likeness target from the "
    "front and both three-quarter views and cast onto its surface; the same on the template (once, kept); and the "
    "portrait's own points. Pictures with the points drawn are kept for a look.",
    {"asset": "required", "stage": "optional: the target's stage (default 00_in)"}, long=True)
def _head_landmarks(inp, who, ctx):
    import numpy as np
    from PIL import Image
    from .geom.meshio import Glb
    from .head import landmarks as lmk, template as tm
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    h = _head(rec)
    st = store.find_stage(rec, inp.get("stage") or 0)
    store.checkpoint(rec, "before_head.landmarks", who)
    out = _head_dir(rec, "landmarks", _stamp())
    det = lmk.detector()
    g = Glb.load(store.model_of(rec, st["n"]))
    m = g.mesh()
    texs = []
    for mat in m["materials"]:
        try:
            im = g.texture_image(mat, "baseColorTexture")
            texs.append(None if im is None else np.asarray(im.convert("RGB")))
        except Exception:  # noqa: BLE001
            texs.append(None)
    say("head.landmarks: the likeness target")
    tgt = lmk.find_on_mesh(m["P"], m["F"], m["UV"], texs, m["face_material"], shade=0.0, out_dir=out / "target",
                           det=det, say=say)
    say("head.landmarks: the template")
    t = tm.load(h["template"])
    tpl = lmk.template_points(t, det, say)
    say("head.landmarks: the portrait")
    pic = Image.open(_in_file(rec, h["portrait"])).convert("RGB")
    p2 = lmk.detect(np.asarray(pic), det)
    if p2 is not None:
        lmk._save_picture(np.asarray(pic), p2, out / "portrait.png")
    both = ~np.isnan(tgt["points"][:, 0]) & (np.asarray(tpl["weight"]) > 0)
    io_t = lmk.interocular(np.nan_to_num(tgt["points"]))
    data = {"target": {"points": np.nan_to_num(tgt["points"]).round(6).tolist(), "weight": tgt["weight"].round(4).tolist(),
                       "missing": tgt["missing"], "views": tgt["views"], "stage": store.stage_dir(rec, st).name},
            "template": {"name": t["name"], "file": _rel(tpl["file"]), "from_cache": tpl["from_cache"]},
            "portrait": {"found": p2 is not None, "points_2d": None if p2 is None else p2.round(2).tolist(),
                         "size": list(pic.size)},
            "usable_pairs": int(both.sum()), "interocular_m": round(io_t, 5), "who": who, "at": store.now()}
    (out / "landmarks.json").write_text(json.dumps(data), encoding="utf-8")
    rec = store.load(rec["id"])
    rec["head"]["landmarks"] = _rel(out / "landmarks.json")
    store.save(rec)
    views = {k: {"found": v["found"], "seen": v.get("seen"), "picture": _rel(out / "target" / v["picture"])
                 if v.get("picture") else None} for k, v in tgt["views"].items()}
    return done({"asset": rec["id"], "target_views": views, "target_points_missing": tgt["missing"],
                 "template_points_from_cache": tpl["from_cache"], "portrait_found": p2 is not None,
                 "portrait_picture": _rel(out / "portrait.png") if p2 is not None else None,
                 "usable_pairs": int(both.sum()), "interocular_m": round(io_t, 4), "file": _rel(out / "landmarks.json"),
                 "axes": AXES}, "look at the pictures (polysmith_pictures), then head.fit")


# ------------------------------------------------------------------------------------------------ shared helpers
def _target(rec: dict):
    """The likeness target's mesh, its textures and each vertex's colour (from stage 00_in)."""
    import numpy as np
    from .geom.meshio import Glb
    from .head import render
    g = Glb.load(store.model_of(rec, 0))
    m = g.mesh()
    texs = []
    for mat in m["materials"]:
        try:
            im = g.texture_image(mat, "baseColorTexture")
            texs.append(None if im is None else np.asarray(im.convert("RGB")))
        except Exception:  # noqa: BLE001
            texs.append(None)
    col = np.full((len(m["P"]), 3), 160.0)
    vm = np.full(len(m["P"]), -1)
    vm[m["F"].ravel()] = np.repeat(m["face_material"], 3)
    for k, tx in enumerate(texs):
        if tx is None:
            continue
        sel = vm == k
        if sel.any():
            col[sel] = render.sample(tx, m["UV"][sel, 0], m["UV"][sel, 1])[:, :3]
    return m, texs, col


def _landmarks(rec: dict) -> dict:
    h = _head(rec)
    if not h.get("landmarks"):
        raise store.StoreError(f"{rec['id']} has no landmarks yet: run head.landmarks first")
    return json.loads((paths.root() / h["landmarks"]).read_text(encoding="utf-8"))


def _head_state_stage(rec: dict, op_names: tuple):
    """The newest live stage among op_names that holds a head state (head.npz)."""
    for st in reversed(store.live_stages(rec)):
        if st["op"] in op_names and (store.stage_dir(rec, st) / "head.npz").is_file():
            return st
    return None


def _latest_state(rec: dict):
    from .head import export as hx
    st = None
    for s in reversed(store.live_stages(rec)):
        if (store.stage_dir(rec, s) / "head.npz").is_file():
            st = s
            break
    if st is None:
        raise store.StoreError(f"{rec['id']} has no head yet: run head.fit first")
    return st, hx.load_state(store.stage_dir(rec, st))


def _compare_pictures(t, P, m, texs, out: Path, name: str, extra_colour=None) -> list[str]:
    """The target (textured) beside the head (clay) from the front and a three-quarter view, one picture each view."""
    import numpy as np
    from PIL import Image
    from .head import landmarks as lmk, render, template as tm
    show = tm.faces_of(t, t["meshes"]["Head"] + t["meshes"]["Eye_L"] + t["meshes"]["Eye_R"])
    lo, hi = P[t["skin"]].min(0), P[t["skin"]].max(0)
    c = (lo + hi) / 2
    r = float(max(hi[0] - lo[0], hi[1] - lo[1])) * 0.58
    files = []
    for vname, az in (("front", 0.0), ("three_quarter", 35.0)):
        cam = lmk._cam(az, c, r, 640)
        a = render.render(m["P"], m["F"], cam, m["UV"], texs, m["face_material"])["rgb"]
        col = extra_colour[show] if extra_colour is not None else None
        b = render.render(P, t["F"][show], cam, colours=col, shade=0.85)["rgb"]
        p = out / f"{name}_{vname}.png"
        Image.fromarray(np.hstack([a, b])).save(p)
        files.append(_rel(p))
    return files


# ------------------------------------------------------------------------------------------------ head.fit
@op("head.fit", "change", "H3 and H4: the template wrapped to the likeness target: aligned on the landmarks with one "
    "scale, its own identity shapes fitted, then the skin fitted with a smoothness term, coarse to fine. The lid rims, "
    "inner lips, mouth inside and ears keep the template's shape, and so does the skull wherever the target shows hair. "
    "Eyeballs and teeth are carried as rigid pieces. A new stage; a checkpoint first.",
    {"asset": "required", "identity": "optional: false skips the identity shapes",
     "smoothness": "optional: a factor on every smoothness weight (default 1; more keeps the template's shape)",
     "skull": "optional: hair (default, build 2d: the skull drawn in under the hair's outer surface) | template (the "
              "template's skull kept where the target shows hair, as before)",
     "hair": "optional: auto (default: the hair a hair asset of this head split from the target, read only; else by "
             "colour) | colour",
     "hair_asset": "optional: the hair asset whose split is read (name it; without it the newest one made from this "
                   "head is taken)",
     "cranium": "optional: settle (default, build Q: a skull standing taller over the eyes than 1.08 of the face's "
                "length under them is brought to the eyes' half way) | template (the skull's height as fitted)",
     "route": "optional: portrait (default, build R: the face's shape from the portrait through a solved camera, the "
              "generated model giving depth) | target (the face's shape from the generated model, as before)",
     "views": "optional: auto (default: head.views' pictures when there are some, R1.2) | none"},
    long=True)
def _head_fit(inp, who, ctx):
    import numpy as np
    from .head import export as hx, fit as hf, landmarks as lmk, template as tm
    from .head.under_hair import scale_m as uh_scale
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    h = _head(rec)
    L = _landmarks(rec)
    t = tm.load(h["template"], with_identity=inp.get("identity", True) is not False)
    tpl = lmk.template_points(t, None, say)
    m, texs, col = _target(rec)
    k = float(inp.get("smoothness") or 1.0)
    sched = [(a * k, it, rk) for a, it, rk in hf.SCHEDULE]
    skull = str(inp.get("skull") or "hair")
    if skull not in ("hair", "template"):
        raise store.StoreError(f"skull must be hair or template, not {skull!r}")
    cranium = str(inp.get("cranium") or "settle")
    if cranium not in ("settle", "template"):
        raise store.StoreError(f"cranium must be settle or template, not {cranium!r}")
    hair_faces, hair_from = (None, "colour") if str(inp.get("hair") or "auto") == "colour" else \
        _split_hair(rec, len(m["F"]), inp.get("hair_asset"))
    route = str(inp.get("route") or "portrait")
    if route not in ("portrait", "target"):
        raise store.StoreError(f"route must be portrait or target, not {route!r}")
    pp = None
    if route == "portrait":
        if not L["portrait"]["found"]:
            raise store.StoreError("route portrait: no face was found in the portrait (head.landmarks); use route target")
        pp = np.asarray(L["portrait"]["points_2d"], float)
    pviews = None
    if route == "portrait" and h.get("views") and str(inp.get("views") or "auto") != "none":
        vj = json.loads((paths.root() / h["views"]).read_text(encoding="utf-8"))
        pviews = [v for v in vj.get("views", []) if v.get("found")]
    params = {"template": t["name"], "identity": "identity" in t, "smoothness": k, "schedule": sched, "skull": skull, "cranium": cranium,
              "hair_from": hair_from, "route": route, "views": None if not pviews else [v["name"] for v in pviews]}
    st, d = store.begin_stage(rec, "head.fit", who, params, ["polysmith", "polysmith_head_fit", "polysmith_head_under_hair",
                                                             t["licence_key"], "mediapipe"])
    try:
        r = hf.fit(t, tpl, np.asarray(L["target"]["points"], float), np.asarray(L["target"]["weight"], float),
                   m["P"], m["F"], col, say=say, schedule=sched, hair_faces=hair_faces, skull=skull, portrait_pts=pp, portrait_views=pviews,
                   cranium=cranium)
        r["under_hair"]["hair_from"] = hair_from if hair_faces is not None else "colour"
        dist = np.full(len(t["P"]), np.nan)
        from scipy.spatial import cKDTree
        dd, _ = cKDTree(np.r_[m["P"], m["P"][m["F"]].mean(1)]).query(r["P"][t["skin"]])
        dist[t["skin"]] = dd
        k_m = uh_scale(t, r["P"])            # metres per unit of the target's frame (a 63 mm pupil distance)
        state = {"P": r["P"], "template": t["name"], "eye_centres": {s: r["P"][t["parts"]["eyeball_" + s]].mean(0).tolist()
                                                                    for s in ("L", "R")},
                 "fit": {k2: v for k2, v in r.items() if k2 not in ("P", "P_aligned", "under_hair_height_mm",
                                                                    "under_hair_faces")}}
        hx.save_state(d, state)
        np.save(d / "aligned_template.npy", r["P_aligned"].astype(np.float32))
        summ = hx.write(t, state, d / "model.glb", include_shapes=False)
        # pictures: the target beside the fit, and the fit coloured by its distance to the target (green near, red far)
        fv = np.nan_to_num(dist[t["F"]].mean(1), nan=0.0)
        heat = np.clip(fv * k_m / 0.004, 0, 1)
        dc = np.stack([60 + 195 * heat, 200 - 140 * heat, 80 - 40 * heat], 1)
        pics = _compare_pictures(t, r["P"], m, texs, d, "fit") + _compare_pictures(t, r["P"], m, texs, d, "distance", dc)
        # build 2d, D1: the head coloured by how far the hair lies over (blue) or under (red) its skin, front, sides,
        # behind and above; the target's hair below each
        from .head import under_hair as uh
        np.save(d / "under_hair_mm.npy", r["under_hair_height_mm"].astype(np.float32))
        pics += [_rel(p) for p in uh.map_pictures(t, r["P"], r["under_hair_height_mm"], d, "under_hair", m["P"], m["F"],
                                                  r["under_hair_faces"])]
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    res = {"landmark_error_mean": r["landmark_error_mean"], "landmark_error_p95": r["landmark_error_p95"],
           "landmark_pairs": r["landmark_pairs"], "stages": r["stages"], "masks": r["masks"], "hair_share": r["hair_share"],
           "carried": r["carried"], "under_hair": r["under_hair"], "export": summ, "route": route,
           "portrait_first": r.get("portrait_first")}
    (d / "fit.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    store.finish_stage(rec, st, ctx.get("run_id", ""), res)
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, **res, "pictures": pics,
                 "skin_distance_mm": {"mean": round(float(np.nanmean(dist[t["skin"]])) * k_m * 1000, 2),
                                      "p95": round(float(np.nanpercentile(dist[t["skin"]], 95)) * k_m * 1000, 2)},
                 "axes": AXES}, "look at the pictures; then head.delight and head.bake")


def _split_hair(rec: dict, n_faces: int, hair_asset: str | None = None):
    """Build 2d: the target's hair as the hair lane split it (the newest hair asset made from this head that has a
    hair.split; read only), as a mask over the target's faces. (None, "colour") when there is none."""
    import numpy as np
    from .hair import common as HC
    hs = [store.load(a) for a in store.all_ids() if a.startswith("hair_")]
    hs = [h for h in hs if (h.get("hair") or {}).get("head_asset") == rec["id"]]
    if hair_asset:                                  # build Q: the hair asset named, never the newest
        hs = [h for h in hs if h["id"] == str(hair_asset)]
        if not hs:
            raise store.StoreError(f"hair_asset {hair_asset!r} is not a hair asset made from this head")
    for h in sorted(hs, key=lambda x: x.get("created", ""), reverse=True):
        st = HC.stage_with(h, ("hair.split",))
        if st is None:
            continue
        arr, _ = HC.load_state(store.stage_dir(h, st))
        f = np.asarray(arr.get("src_faces", []), np.int64)
        if len(f) and f.max() < n_faces:
            mask = np.zeros(n_faces, bool)
            mask[f] = True
            return mask, f"{h['id']}/{store.stage_dir(h, st).name}"
    return None, "colour"


# ------------------------------------------------------------------------------------------------ head.delight
@op("head.delight", "change", "The portrait's own lighting taken out before it is painted onto the head. Route 'rule' "
    "(no ComfyUI): the broad light measured on the skin and divided out. Route 'comfy' (the picture.delight ability) "
    "has no workflow yet. Keeps the cleaned portrait beside the asset; head.bake uses it.",
    {"asset": "required", "route": "optional: rule (default) | comfy"}, long=True)
def _head_delight(inp, who, ctx):
    import numpy as np
    from PIL import Image
    from .head import delight as dl
    rec = store.load(_asset(inp))
    h = _head(rec)
    route = str(inp.get("route") or "rule")
    if route == "comfy":
        raise store.StoreError("the picture.delight ability has no workflow yet (section 2 of the plan): use route rule, or "
                               "bring a workflow (comfy.workflow_add) once one has been tested and its licence read")
    L = _landmarks(rec)
    if not L["portrait"]["found"]:
        raise store.StoreError("no face was found in the portrait (head.landmarks): its light cannot be measured")
    store.check_tools(rec, ["polysmith_delight_rule"])
    store.checkpoint(rec, "before_head.delight", who)
    out = _head_dir(rec, "delight", _stamp())
    pic = np.asarray(Image.open(_in_file(rec, h["portrait"])).convert("RGB"))
    r = dl.rule_delight(pic, np.asarray(L["portrait"]["points_2d"], float))
    Image.fromarray(r["rgb"]).save(out / "portrait_delit.png")
    g = np.clip((r["gain"] - 0.6) / 1.2 * 255, 0, 255).astype(np.uint8)
    Image.fromarray(g).save(out / "gain.png")
    side = np.hstack([pic, r["rgb"]])
    im = Image.fromarray(side)
    im.thumbnail((1600, 1600))
    im.save(out / "before_after.png")
    rec = store.load(rec["id"])
    rec["head"]["portrait_delit"] = _rel(out / "portrait_delit.png")
    rec["head"]["delight"] = {"route": route, "at": store.now(), "who": who, **r["numbers"]}
    rec.setdefault("history", []).append({"at": store.now(), "who": who, "did": "head.delight", "route": route,
                                          "file": rec["head"]["portrait_delit"]})
    store.save(rec)
    return done({"asset": rec["id"], "route": route, **r["numbers"], "portrait_delit": _rel(out / "portrait_delit.png"),
                 "before_after": _rel(out / "before_after.png"), "gain_picture": _rel(out / "gain.png")},
                "look at before_after; then head.bake")


# ------------------------------------------------------------------------------------------------ head.bake
@op("head.bake", "change", "H5: the head's colour and fine relief on the template's UVs. Colour: the portrait (its light "
    "taken out by head.delight, when that has run) projected onto what it sees squarely, the likeness target's texture "
    "elsewhere. Relief: the target's fine surface detail as a normal map, in the face only. Sheet 3072 x 2048 for a "
    "principal or film head. A new stage; a checkpoint first.",
    {"asset": "required", "tier": "optional: the sheet's size by tier (default the asset's)"}, long=True)
def _head_bake(inp, who, ctx):
    import numpy as np
    from PIL import Image
    from scipy.spatial import cKDTree
    from .head import bake as hb, delight as dl, export as hx, fit as hf, landmarks as lmk, template as tm
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    h = _head(rec)
    L = _landmarks(rec)
    src_st, state = _latest_state(rec)
    t = tm.load(h["template"])
    tpl = lmk.template_points(t, None, say)
    vid = np.asarray(tpl["vertex"], np.int64)
    P = np.asarray(state["P"], float)
    m, texs, col = _target(rec)
    tier = str(inp.get("tier") or rec.get("tier") or "principal")
    portrait_file = h.get("portrait_delit") or h["portrait"]
    delit = bool(h.get("portrait_delit"))
    pic = np.asarray(Image.open(paths.root() / portrait_file if delit else _in_file(rec, portrait_file)).convert("RGB"))
    pcam, pskin = None, None
    if L["portrait"]["found"]:
        p2 = np.asarray(L["portrait"]["points_2d"], float)
        use = (vid >= 0)
        use[lmk.LIPS_INNER] = False                         # the lips' inner line moves with the mouth: not for the camera
        pcam = hb.portrait_camera(P[np.clip(vid, 0, None)], p2, use, int(max(pic.shape[:2])))
        # build R, R1.5: the portrait pinned to the head (its landmarks moved onto where the head's own land in the
        # camera): a camera alone left the lips' colour 17 px off on the first subject, a torn edge under the lower lip
        # build P, P1.4: the lips' inner line is pinned too, onto the line seen between the head's shut lips (not onto
        # the template's own inner-lip points, which lie inside the mouth). Unpinned, the portrait's lip line was
        # painted 2 to 3 mm down the lower lip: a second mouth line, and a face finder read the still 12% long from
        # nose to lip on a head whose shape was within 2%
        P_pin = P[np.clip(vid, 0, None)].copy()
        use_pin = use & ~np.isin(np.arange(len(vid)), lmk.FACE_OVAL)
        seen = lmk.lips_seen_line(t, P, vid)
        for k_, pt_ in seen.items():
            P_pin[k_] = pt_
            use_pin[k_] = True
        pcam["pin"] = hb.pin_points(P_pin, p2, use_pin, pcam)
        pcam["pin"]["lips_inner_pinned"] = len(seen)
        sp = dl.skin_mask(pic, p2, parts=True)
        pskin = {"oval": sp["oval"], "skin": sp["skin"], "eyes": hb.eye_openings(p2, pic.shape[:2]),
                 "features": hb.feature_mask(p2, pic.shape[:2]), "hair_like": hb.hair_like(pic)}
    masks = hf.template_masks({"P": P}, P[np.clip(vid, 0, None)], vid)
    masks["ears"] = hf.template_masks(t, t["P"][np.clip(vid, 0, None)], vid)["ears"]     # build F, A2 (as head.fit)
    keep = (masks["lids"] | masks["inner_lips"] | masks["ears"]).astype(np.float64)
    # no relief on the nose's base, faded at its edge: the fit keeps the template's own form there, so the target's
    # differs from it by millimetres and printed as relief it drew a ring round each nostril
    keep = np.maximum(keep, 1.0 - masks["nose_soft"])
    # where the target shows hair: its colour against the skin colour at the cheek, nose and forehead landmarks
    tp = np.asarray(L["target"]["points"], float)
    ok = [k for k in hf.SKIN_SAMPLE_POINTS if L["target"]["weight"][k] > 0]
    hair_t = None
    if len(ok) >= 5:
        _, nn = cKDTree(m["P"]).query(tp[ok], k=6)
        cm = hf.skin_model(col[nn.ravel()])
        hair_t = hf.not_skin(col[m["F"]].mean(1), cm)
    params = {"tier": tier, "sheet": list(hb.sheet_size(tier)), "portrait": portrait_file, "portrait_delit": delit,
              "from_stage": store.stage_dir(rec, src_st).name}
    st, d = store.begin_stage(rec, "head.bake", who, params, ["polysmith", "polysmith_head_bake", t["licence_key"]]
                              + (["polysmith_delight_rule"] if delit else []))
    try:
        # build F, A2: the ears, the jaw behind the cheek and the neck take no hair from the target
        from .head import leftovers as lo
        reg = lo.regions(t, tpl["points"], vid)
        side = reg["ears"] | reg["jaw"] | reg["neck"]
        r = hb.bake(t, P, tier, pic if pcam else None, pcam, pskin, m["P"], m["F"], m["UV"], texs, m["face_material"],
                    keep, hair_t, say, tpl_vid=vid, side_mask=side)
        base = Image.fromarray(r["base"])
        nrm = Image.fromarray(r["normal"])
        state["textures"] = {"base": base, "normal": nrm}
        state["bake"] = {**r["numbers"], "portrait_camera": None if pcam is None else
                         {k: v for k, v in pcam.items() if k != "camera"}}
        state["skin_tone"] = [float(x) for x in np.median(r["base"][r["weight"] > 0.8], 0)] if (r["weight"] > 0.8).any() \
            else state.get("skin_tone")
        hx.save_state(d, state)
        if pcam:
            (d / "portrait_camera.json").write_text(json.dumps(pcam, indent=1), encoding="utf-8")
        Image.fromarray(np.clip(r["weight"] * 255, 0, 255).astype(np.uint8)).save(d / "portrait_weight.png")
        summ = hx.write(t, state, d / "model.glb", include_shapes=False)
        pics = _textured_pictures(t, state, d, "bake", pic if pcam else None)
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    res = {**r["numbers"], "portrait_delit": delit, "export": summ,
           "portrait_camera_residual_px": None if pcam is None else round(pcam["residual_px_mean"], 2)}
    store.finish_stage(rec, st, ctx.get("run_id", ""), res)
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, **res, "pictures": pics,
                 "sheets": [_rel(d / "head_base.png"), _rel(d / "head_normal.png"), _rel(d / "portrait_weight.png")],
                 "axes": AXES}, "look at the pictures; then head.skin_detail")


def _textured_pictures(t, state, d: Path, name: str, portrait=None) -> list[str]:
    """The head drawn with its own colour (numpy, unlit) from the front and a three-quarter view, beside the portrait."""
    import numpy as np
    from PIL import Image
    from .head import landmarks as lmk, render, template as tm
    P = np.asarray(state["P"], float)
    base = state.get("textures", {}).get("base")
    if base is None:
        return []
    tex = np.asarray(base.convert("RGB"))
    show = tm.faces_of(t, t["meshes"]["Head"])
    pos, uv, tri, src = tm.render_mesh(t, show, P, "atlas")
    eyes = tm.faces_of(t, t["meshes"]["Eye_L"] + t["meshes"]["Eye_R"])
    lo, hi = P[t["skin"]].min(0), P[t["skin"]].max(0)
    c = (lo + hi) / 2
    r = float(max(hi[0] - lo[0], hi[1] - lo[1])) * 0.58
    out = []
    for vname, az in (("front", 0.0), ("three_quarter", 35.0)):
        cam = lmk._cam(az, c, r, 640)
        a = render.render(pos, tri, cam, uv, [tex])
        e = render.render(P, t["F"][eyes], cam, colours=np.full((len(eyes), 3), 225.0), shade=0.6)
        rgb = np.where(((e["depth"] < a["depth"]) & (e["face_at"] >= 0))[..., None], e["rgb"], a["rgb"])
        row = [rgb]
        if portrait is not None and vname == "front":
            pim = Image.fromarray(portrait)
            pim.thumbnail((640, 640))
            pad = Image.new("RGB", (640, 640), (200, 200, 200))
            pad.paste(pim, ((640 - pim.width) // 2, (640 - pim.height) // 2))
            row.insert(0, np.asarray(pad))
        p = d / f"{name}_{vname}.png"
        Image.fromarray(np.hstack(row)).save(p)
        out.append(_rel(p))
    return out


def _next_state_stage(rec, op_name, who, params, tools):
    """Begin a head stage that changes the state of the newest one: (source stage, its state, new stage, its folder)."""
    src_st, state = _latest_state(rec)
    params = {**params, "from_stage": store.stage_dir(rec, src_st).name}
    st, d = store.begin_stage(rec, op_name, who, params, tools)
    return src_st, state, st, d


def _finish_state_stage(rec, st, d, ctx, t, state, res, include_shapes=True):
    from .head import export as hx
    hx.save_state(d, state)
    res["export"] = hx.write(t, state, d / "model.glb", include_shapes=include_shapes)
    store.finish_stage(rec, st, ctx.get("run_id", ""), res)
    return res


def _tpl_vid(t, say=None):
    import numpy as np
    from .head import landmarks as lmk
    tpl = lmk.template_points(t, None, say)
    return np.asarray(tpl["vertex"], np.int64), tpl


# ------------------------------------------------------------------------------------------------ head.skin_detail
@op("head.skin_detail", "change", "H5b: pore-scale relief and roughness by rule (fine noise for pores, a cell pattern for "
    "fine lines, slow unevenness), laid under the baked relief and masked to skin (not lips, lids or brows); roughness from "
    "curvature and region. Off for crowd and named heads. A new stage; a checkpoint first.",
    {"asset": "required", "tier": "optional (default the asset's)"}, long=True)
def _head_skin(inp, who, ctx):
    import numpy as np
    from PIL import Image
    from .head import bake as hb, skin as hs, template as tm
    rec = store.load(_asset(inp))
    h = _head(rec)
    t = tm.load(h["template"])
    vid, tpl = _tpl_vid(t, ctx.get("say"))
    tier = str(inp.get("tier") or rec.get("tier") or "principal")
    src_st, state, st, d = _next_state_stage(rec, "head.skin_detail", who, {"tier": tier},
                                             ["polysmith", "polysmith_skin_detail", t["licence_key"]])
    try:
        base_n = state.get("textures", {}).get("normal")
        if base_n is None:
            raise store.StoreError("there is no baked head yet: run head.bake first")
        W, H = base_n.size
        tx = hb.texel_map(t, W, H)
        P = np.asarray(state["P"], float)
        r = hs.make(t, t["P"], P, tx, tier, vid, np.asarray(tpl["points"]))
        hmap = np.zeros((H, W))
        hmap[tx["ys"], tx["xs"]] = r["height"]
        rough = np.full((H, W), 0.6)
        rough[tx["ys"], tx["xs"]] = r["rough"]
        # metres per texel on the face's tile
        mpt = float(np.ptp(P[t["parts"]["face"], 1])) / (H * 0.8)
        det = hs.height_to_normal(hmap, mpt)
        nrm = hs.blend_normals(np.asarray(base_n.convert("RGB")), det) if r["strength"] > 0 else np.asarray(base_n.convert("RGB"))
        mr = np.zeros((H, W, 3), np.uint8)
        mr[..., 0] = 255                                     # occlusion slot unused (white)
        mr[..., 1] = np.clip(np.round(rough * 255), 0, 255).astype(np.uint8)
        state["textures"]["normal"] = Image.fromarray(nrm)
        state["textures"]["rough"] = Image.fromarray(mr)
        state["skin_detail"] = {"tier": tier, "strength": r["strength"]}
        res = {"tier": tier, "strength": r["strength"], "skin_texels": int((r["skin"] > 0.5).sum()),
               "roughness_range": [round(float(r["rough"].min()), 3), round(float(r["rough"].max()), 3)]}
        _finish_state_stage(rec, st, d, ctx, t, state, res, include_shapes=False)
        crop = Image.fromarray(nrm[int(H * 0.35): int(H * 0.6), int(W * 0.22): int(W * 0.45)])
        crop.save(d / "normal_cheek_crop.png")
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, **res,
                 "pictures": [_rel(d / "normal_cheek_crop.png"), _rel(d / "head_rough.png")]}, "head.eyes")


# ------------------------------------------------------------------------------------------------ head.eyes
@op("head.eyes", "change", "H6: the eyeballs set in their sockets (placed by head.fit), the lids closed onto them (no gap, "
    "no poke-through), the iris colour sampled from the portrait (or given), and each eye its own node at the eyeball's "
    "centre (its eye bone when the head is joined). A new stage; a checkpoint first.",
    {"asset": "required", "iris": "optional: [r, g, b] 0..255 instead of the portrait's"}, long=True)
def _head_eyes(inp, who, ctx):
    import numpy as np
    from PIL import Image
    from .head import shapes as hs, template as tm
    rec = store.load(_asset(inp))
    h = _head(rec)
    t = tm.load(h["template"])
    vid, _ = _tpl_vid(t, ctx.get("say"))
    L = _landmarks(rec)
    src_st, state, st, d = _next_state_stage(rec, "head.eyes", who, {"iris": inp.get("iris")}, ["polysmith", t["licence_key"]])
    try:
        P = np.asarray(state["P"], float).copy()
        fit_st = _head_state_stage(rec, ("head.fit",))
        if fit_st is not None:                   # the eyeballs from where head.fit put them, so a second run of this
            from .head import export as hx       # step starts again from there instead of pushing them further back
            P_fit = np.asarray(hx.load_state(store.stage_dir(rec, fit_st))["P"], float)
            if P_fit.shape == P.shape:
                for sd in ("L", "R"):
                    ids = t["parts"]["eyeball_" + sd]
                    P[ids] = P_fit[ids]
        P, lids = hs.seat_lids(t, P, vid)
        placed = "by head.fit (rigid with the sockets)"
        if fit_st is not None:
            fd = store.stage_dir(rec, fit_st)
            from .head import export as hx
            rig = hx.load_state(fd)["fit"]["rigid"]
            P_ref = np.load(fd / "aligned_template.npy").astype(np.float64)
            t_bl = {**t, "shapes": {k: v for k, v in t["shapes"].items() if k.startswith("eyeBlink")}}
            blink = hs.carry_shapes(t_bl, P_ref, P, rig)
            P, placed = hs.seat_eyeball_depth(t, P, blink, float(rig["scale"]))
            P, cleared = hs.clear_sockets(t, P)
            placed = {**placed, "socket_vertices_moved_out_of_the_eyeballs": cleared}
        if inp.get("iris"):
            iris, how = [float(x) for x in inp["iris"]][:3], {"given": True}
        elif L["portrait"]["found"]:
            pic = np.asarray(Image.open(_in_file(rec, h["portrait"])).convert("RGB"))
            iris, how = hs.iris_colour(pic, np.asarray(L["portrait"]["points_2d"], float))
        else:
            iris, how = [90, 70, 55], {"found": False}
        # P5: the iris's size from the portrait (its width against the eye's corners), held to 0.42..0.52 of the ball
        if L["portrait"]["found"]:
            share, share_how = hs.iris_share_from_portrait(t, P, vid, np.asarray(L["portrait"]["points_2d"], float))
        else:
            from .head.export import IRIS_SHARE
            share, share_how = IRIS_SHARE, {"from": "the template's own (no portrait)"}
        # build F, A1: both eyes look at one point 1.5 m ahead (the drawn iris and the shell's clear front made one)
        from .head import eyes_match as em
        P, _sh, conv = em.converge(t, P, None, share)
        state["iris_share"] = share
        state["P"] = P
        state["iris"] = iris
        state["eye_centres"] = {s: P[t["parts"]["eyeball_" + s]].mean(0).tolist() for s in ("L", "R")}
        res = {"eyeballs_placed": placed, "lids": lids, "iris_rgb": [round(x) for x in iris], "iris_from": how,
               "iris_size": {"share_of_ball": round(share, 4), **share_how},
               "eye_centres_m": state["eye_centres"], "eyes_converged": conv}
        _finish_state_stage(rec, st, d, ctx, t, state, res, include_shapes=False)
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, **res, "axes": AXES}, "head.mouth")


# ------------------------------------------------------------------------------------------------ head.mouth
@op("head.mouth", "change", "H7: teeth, gums, tongue and the mouth's inside placed from the jaw (head.fit carried them "
    "with the mouth); the teeth moved back if they would show through the lips. A new stage; a checkpoint first.",
    {"asset": "required"}, long=True)
def _head_mouth(inp, who, ctx):
    import numpy as np
    from .head import shapes as hs, template as tm
    rec = store.load(_asset(inp))
    h = _head(rec)
    t = tm.load(h["template"])
    vid, _ = _tpl_vid(t, ctx.get("say"))
    src_st, state, st, d = _next_state_stage(rec, "head.mouth", who, {}, ["polysmith", t["licence_key"]])
    try:
        sc = float(((state.get("fit") or {}).get("rigid") or {}).get("scale") or 1.0)
        P, info = hs.seat_teeth(t, np.asarray(state["P"], float), vid, sc)
        state["P"] = P
        res = {"teeth": info, "carried_by_fit": (state.get("fit") or {}).get("carried")}
        _finish_state_stage(rec, st, d, ctx, t, state, res, include_shapes=False)
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, **res}, "head.shapes")


# ------------------------------------------------------------------------------------------------ head.shapes
@op("head.shapes", "change", "H8: the template's expression shapes carried onto the wrapped head (each vertex's movement "
    "turned and scaled by its own neighbourhood), also on the lower teeth and tongue; named with the 52 ARKit names and 15 "
    "visemes (tongueOut and the visemes made by rule, and said so). Each is checked: a blink closes, the jaw opens the "
    "lips, no eyeball shows through a lid, the teeth do not cross the lips. The teeth's rows are placed by the lips' line "
    "(hidden above the upper lip's edge at rest; in jawOpen each lip put back off its row and the upper row brought down by "
    "what is still lacking) so an open mouth shows a row. A new stage; a checkpoint first.",
    {"asset": "required"}, long=True)
def _head_shapes(inp, who, ctx):
    import numpy as np
    from .head import shapes as hs, template as tm
    rec = store.load(_asset(inp))
    h = _head(rec)
    t = tm.load(h["template"])
    vid, _ = _tpl_vid(t, ctx.get("say"))
    fit_st = _head_state_stage(rec, ("head.fit",))
    if fit_st is None:
        raise store.StoreError("no head.fit stage to carry the shapes from")
    fd = store.stage_dir(rec, fit_st)
    P_ref = np.load(fd / "aligned_template.npy").astype(np.float64)
    from .head import export as hx
    rig = hx.load_state(fd)["fit"]["rigid"]
    src_st, state, st, d = _next_state_stage(rec, "head.shapes", who, {"from_fit": fd.name},
                                             ["polysmith", "polysmith_head_shapes", t["licence_key"]])
    try:
        P = np.asarray(state["P"], float)
        # build Q2: round the mouth every shape is carried at one size (the open jaw tore the lip from the teeth)
        mouth_size = {}
        carried = hs.carry_shapes(t, P_ref, P, rig, tpl_vid=vid, said=mouth_size)
        ark, rule = hs.arkit_set(carried, t, P)
        reach = hs.fit_blinks(t, P, ark)
        # P5: the upper lid at rest over the iris's top tenth (part of each blink moved into the rest pose)
        from .head.export import IRIS_SHARE
        iris_share = float(state.get("iris_share") or IRIS_SHARE)
        P, lids_rest = hs.lids_at_rest(t, P, ark, vid, iris_share)
        # build F, A1: each eye's lids set from the portrait's own opening of that eye, the two within 10% of each
        # other, the upper lid over the iris's top; measured where the iris really is drawn
        from .head import eyes_match as em
        L_ = _landmarks(rec)
        lm2 = np.asarray(L_["portrait"]["points_2d"], float) if L_["portrait"]["found"] else None
        P, ark, lids_match = em.set_lids(t, P, ark, iris_share, lm2)
        # the opening's height over its width held to its range (a stare is still a stare), then the two openings
        # brought within the limit of each other
        P, lids_range = hs.lids_at_rest(t, P, ark, vid, iris_share)
        P, ark, matched = em.match_openings(t, P, ark, iris_share)
        if matched.get("done"):
            lids_match["after"] = matched.pop("measure")
        else:
            lids_match["after"] = em.measure_state(t, P, iris_share)
        lids_rest = {"first": lids_rest, "per_eye_from_the_portrait": {k: v for k, v in lids_match.items() if k != "after"},
                     "range_guard": lids_range, "openings_matched": matched}
        # build Q, Q1.5: the lips shut at rest (before the rows are placed by the lips' line: sealed after, the lips came down
        # over the rows and the open vowels showed the upper row on 36 and 43% of their width, not a row)
        try:
            from .head import gate_head as gh
            mm_unit = 63.0 / max(float(gh.points(t, P, np.asarray(vid))["eye_span_m"]), 1e-9)
            P, sealed = hs.seal_lips(t, P, ark, vid, mm_unit)
        except Exception as e:  # noqa: BLE001 - said, and the gate judges the shut mouth
            sealed = {"done": False, "why": f"{type(e).__name__}: {e}"}
            log.get("polysmith.ops_head").exception("seal_lips failed")
        # build P, P1/P7: the teeth's rows placed by the lips' line, and the lips put back off the rows in jawOpen (the
        # visemes are mixes of jawOpen and are made after it)
        rows = {"done": False}
        try:
            from .head import gate_head as gh
            mm_unit = 63.0 / max(float(gh.points(t, P, np.asarray(vid))["eye_span_m"]), 1e-9)
            P, ark, rows = hs.rows_by_lips(t, P, ark, vid, mm_unit)
        except Exception as e:  # noqa: BLE001 - the shapes are still made; the row's failure is said and the gate judges it
            rows = {"done": False, "why": f"{type(e).__name__}: {e}"}
            log.get("polysmith.ops_head").exception("rows_by_lips failed")
        rows["lips_sealed"] = sealed
        rows["mouth_at_one_size"] = mouth_size
        # build Q2: the mouth's lining and gums kept behind the skin with the jaw open (after the rows: they move jawOpen)
        try:
            ark, rows["lining_behind_skin"] = hs.lining_behind_skin(t, P, ark, vid, mm_unit)
        except Exception as e:  # noqa: BLE001 - said, and the check below judges the open mouth
            rows["lining_behind_skin"] = {"done": False, "why": f"{type(e).__name__}: {e}"}
            log.get("polysmith.ops_head").exception("lining_behind_skin failed")
        state["P"] = P
        vis = hs.visemes(ark)
        allsh = {**ark, **vis}
        chk = hs.checks(t, P, allsh, vid, float(rig.get("scale") or 1.0), iris_share)
        try:
            chk["mouth_inside_showing"] = hs.mouth_inside_showing(t, P, allsh, vid, mm_unit)
            chk["all_clean"] = bool(chk.get("all_clean", True)) and chk["mouth_inside_showing"]["clean"]
        except Exception as e:  # noqa: BLE001
            chk["mouth_inside_showing"] = {"error": f"{type(e).__name__}: {e}"}
        eyes_now = lids_match["after"]
        chk["eyes_match"] = {"clean": eyes_now["clean"], "fails": eyes_now["fails"],
                             "L": eyes_now.get("L"), "R": eyes_now.get("R"), "gaze_apart_deg": eyes_now["gaze_apart_deg"]}
        chk["all_clean"] = bool(chk.get("all_clean", True)) and eyes_now["clean"]
        state["shapes"] = allsh
        state["shape_rule_made"] = rule + list(vis)
        missing = [k for k in tm.ARKIT if k not in allsh]
        res = {"shapes": len(allsh), "arkit_present": 52 - len(missing), "arkit_missing": missing, "blink_reach": reach,
               "visemes": len(vis), "made_by_rule": rule + ["the 15 visemes (mixes of the ARKit shapes)"], "checks": chk,
               "lids_at_rest": lids_rest, "teeth_rows": rows}
        _finish_state_stage(rec, st, d, ctx, t, state, res, include_shapes=True)
        pics = _shape_pictures(t, P, allsh, d)
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, **res, "pictures": pics},
                "look at the pictures; then head.gate (the head set), then head.join")


def _shape_pictures(t, P, shapes, d: Path) -> list[str]:
    """Clay pictures of the face at rest and in the shapes the gate's head set looks at (numpy; the gate draws them for
    real in the engine)."""
    import numpy as np
    from PIL import Image
    from .head import landmarks as lmk, render, template as tm
    show = tm.faces_of(t, t["meshes"]["Head"] + t["meshes"]["Eye_L"] + t["meshes"]["Eye_R"] + t["meshes"]["Teeth"])
    lo, hi = P[t["parts"]["face"]].min(0), P[t["parts"]["face"]].max(0)
    c = (lo + hi) / 2
    r = float(max(hi[0] - lo[0], hi[1] - lo[1])) * 0.55
    cam = lmk._cam(0.0, c, r, 360)
    tiles = []
    for k in ("rest", "eyeBlink_L", "eyeBlink_R", "jawOpen", "mouthSmile_L", "browInnerUp", "viseme_oh", "tongueOut"):
        Q = P if k == "rest" else P + (shapes.get(k) if k != "eyeBlink_L" else shapes["eyeBlink_L"] + shapes["eyeBlink_R"])
        if k == "eyeBlink_R":
            continue
        if k == "mouthSmile_L":
            Q = P + shapes["mouthSmile_L"] + shapes["mouthSmile_R"]
        tiles.append(render.render(Q, t["F"][show], cam, shade=0.9)["rgb"])
    rows = [np.hstack(tiles[i:i + 4]) for i in range(0, len(tiles), 4)]
    w = max(r_.shape[1] for r_ in rows)
    rows = [np.pad(r_, ((0, 0), (0, w - r_.shape[1]), (0, 0)), constant_values=200) for r_ in rows]
    p = d / "shapes_sheet.png"
    Image.fromarray(np.vstack(rows)).save(p)
    return [_rel(p)]


# ------------------------------------------------------------------------------------------------ head.lod
@op("head.lod", "change", "H9: the levels. The close-up head is the head as it stands; the gameplay head is made from it by "
    "collapsing edges onto vertices it already has (so every shape and the texture carry over exactly), weighing how "
    "differently two vertices move in the gameplay shapes, with the lid rims, the lips' margins, texture seams, part "
    "borders, the lashes, the lids' shadow and the pupil kept as they are; it carries only the short list of gameplay "
    "shapes. Writes model.glb (close-up) and gameplay.glb, and a picture of both at rest and in three shapes. A new "
    "stage; a checkpoint first.",
    {"asset": "required", "targets": "optional: triangles per mesh for the gameplay head, e.g. {\"Head\": 4000} "
                                     "(defaults: head.lod.GAMEPLAY_TARGETS)"}, long=True)
def _head_lod(inp, who, ctx):
    import numpy as np
    from .head import export as hx, lod as hl, shapes as hs, template as tm
    rec = store.load(_asset(inp))
    h = _head(rec)
    t = tm.load(h["template"])
    targets = {**hl.GAMEPLAY_TARGETS, **(inp.get("targets") or {})}
    src_st, state, st, d = _next_state_stage(rec, "head.lod", who, {"targets": targets},
                                             ["polysmith", "polysmith_head_lod", t["licence_key"]])
    try:
        if not state.get("shapes"):
            raise store.StoreError("the head has no shapes yet: run head.shapes first (the gameplay head carries its "
                                   "short list of them)")
        P = np.asarray(state["P"], float)
        g = hl.gameplay(t, P, state["shapes"], hs.GAMEPLAY_SHAPES, targets)
        np.savez_compressed(d / "gameplay_faces.npz", F=g["F"], FT=g["FT"], face_mat=g["face_mat"])
        t2 = {**t, "F": g["F"], "FT": g["FT"], "face_mat": g["face_mat"]}
        st2 = {**state, "shapes": {k: v for k, v in state["shapes"].items() if k in hs.GAMEPLAY_SHAPES}}
        gsum = hx.write(t2, st2, d / "gameplay.glb", include_shapes=True)
        state["levels"] = {"closeup": "model.glb", "gameplay": "gameplay.glb", "gameplay_faces": "gameplay_faces.npz",
                           "gameplay_shapes": [k for k in hs.GAMEPLAY_SHAPES if k in state["shapes"]]}
        pics = _lod_pictures(t, t2, P, state["shapes"], d)
        res = {"closeup": None, "gameplay": {"triangles": gsum["triangles"], "meshes": gsum["meshes"],
                                             "shapes": state["levels"]["gameplay_shapes"], "collapse": g["groups"],
                                             "glb": _rel(d / "gameplay.glb")},
               "budget_note": "section 2's starting budget is about 6,000 head triangles at gameplay level; the targets "
                              "are tuned at the gate", "pictures": pics}
        _finish_state_stage(rec, st, d, ctx, t, state, res, include_shapes=True)
        res["closeup"] = {"triangles": res["export"]["triangles"], "glb": _rel(d / "model.glb")}
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, **{k: v for k, v in res.items() if k != "export"},
                 "axes": AXES}, "look at the picture; then head.join and head.gate")


def _lod_pictures(t, t2, P, shapes, d: Path) -> list[str]:
    """The close-up head (top row) and the gameplay head (bottom row) in clay: at rest, jaw open, smile, blink."""
    import numpy as np
    from PIL import Image
    from .head import landmarks as lmk, render, template as tm
    lo, hi = P[t["parts"]["face"]].min(0), P[t["parts"]["face"]].max(0)
    c = (lo + hi) / 2
    r = float(max(hi[0] - lo[0], hi[1] - lo[1])) * 0.55
    cam = lmk._cam(0.0, c, r, 360)
    rows = []
    for tt in (t, t2):
        show = tm.faces_of(tt, tt["meshes"]["Head"] + tt["meshes"]["Eye_L"] + tt["meshes"]["Eye_R"] + tt["meshes"]["Teeth"])
        tiles = []
        for mix in ({}, {"jawOpen": 1.0}, {"mouthSmile_L": 1.0, "mouthSmile_R": 1.0}, {"eyeBlink_L": 1.0, "eyeBlink_R": 1.0}):
            Q = P.copy()
            for k, w in mix.items():
                if k in shapes:
                    Q = Q + shapes[k] * w
            tiles.append(render.render(Q, tt["F"][show], cam, shade=0.9)["rgb"])
        rows.append(np.hstack(tiles))
    p = d / "levels_closeup_over_gameplay.png"
    Image.fromarray(np.vstack(rows)).save(p)
    return [_rel(p)]


# ------------------------------------------------------------------------------------------------ head.join
@op("head.join", "change", "B2 and B4 for a head on an existing rigged body: the collar from the body's own skeleton "
    "(between its Neck and Head joints), the head scaled by the distance between the pupils and set by the body's chin "
    "and neck front, its neck reaching into the collar and eased onto the body's neck width; its colour matched to the "
    "body's neck; its weights from the body by match and fill (body.weights_transfer: copied where the two surfaces lie "
    "close and face the same way, solved smoothly everywhere else); two eye bones under the Head bone. Blender puts it "
    "together, keeping the body's mesh, skeleton and motions. The head stays its own meshes with its shapes. A new "
    "stage; a checkpoint first.",
    {"asset": "required", "body": "optional: a rigged body .glb (default the one given to head.new)",
     "collar_share": "optional: where the collar lies between the Neck and Head joints (default 0.15: low, into the clothes)",
     "ipd_m": "optional: the distance between the pupils in metres (default 0.063)",
     "placement": "optional: proportion (default: the chin at the shoulder tops plus the profile's share of the body's "
                  "own stature) or chin (the old placement on the body's own chin, kept for the test)",
     "proportions": "optional: realistic (default), heroic or as_made (else the asset's own `proportions`)",
     "body_height_m": "optional: said back only"}, long=True)
def _head_join(inp, who, ctx):
    import numpy as np
    from PIL import Image
    from . import blender
    from .head import bake as hb, export as hx, join as hj, landmarks as lmk, template as tm
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    h = _head(rec)
    body_p = Path(str(inp["body"])) if inp.get("body") else (_in_file(rec, h["body"]) if h.get("body") else None)
    if body_p is None or not body_p.is_file():
        raise store.StoreError("no body: give body (a rigged .glb), or make the head asset with one (head.new body=...)")
    t = tm.load(h["template"])
    vid, _ = _tpl_vid(t, say)
    src_st, state = _latest_state(rec)
    if not state.get("shapes"):
        say("head.join: the head has no shapes yet (head.shapes); it is joined without them")
    params = {"body": body_p.name, "collar_share": float(inp.get("collar_share") or 0.15),
              "ipd_m": float(inp.get("ipd_m") or hj.IPD_M), "from_stage": store.stage_dir(rec, src_st).name,
              "placement": str(inp.get("placement") or "proportion"),
              "proportions": str(inp.get("proportions") or rec.get("proportions") or "realistic")}
    st, d = store.begin_stage(rec, "head.join", who, params, ["polysmith", "blender", "robust_skin_weights_transfer",
                                                               t["licence_key"]])
    try:
        body = hj.body_skin(body_p)
        fit_st = _head_state_stage(rec, ("head.fit",))
        clean = None
        if fit_st is not None and (store.stage_dir(rec, fit_st) / "aligned_template.npy").is_file():
            clean = np.load(store.stage_dir(rec, fit_st) / "aligned_template.npy").astype(np.float64)
        # the body's own hair (the new head gets its own): left out of every measure of the body's neck and chin
        hair = hj.body_hair(body)
        hairv = np.zeros(len(body["P"]), bool)
        hairv[body["F"][hair["face"]].ravel()] = True
        body_m = {**body, "P": body["P"][~hairv]} if hairv.any() and (~hairv).sum() > 1000 else body
        # the body's own crown, its hair left out (what the new head's crown is held to: build 2b)
        Pn = body["P"][~hairv] if hairv.any() else body["P"]
        hjn = hj.find_joint(body["names"], "Head")
        hjp = body["joints"][hjn] if hjn else Pn[np.argmax(Pn[:, 1])]
        near_axis = Pn[np.hypot(Pn[:, 0] - hjp[0], Pn[:, 2] - hjp[2]) < 0.15]
        own_crown = float((near_axis if len(near_axis) else Pn)[:, 1].max())
        from .body import proportions as pr
        arms = [body["joints"][a] for a in (hj.find_joint(body["names"], "LeftArm"), hj.find_joint(body["names"], "RightArm"))
                if a]
        shoulders = pr.shoulder_tops(body["P"], arms, body["F"][~hair["face"]]) if len(arms) == 2 else None
        pl = hj.plan(body_m, state, t, vid, params["collar_share"], params["ipd_m"], P_clean=clean,
                     placement=params["placement"], prof=params["proportions"], own_crown_y=own_crown,
                     shoulders_y=shoulders)
        say(f"head.join: collar at {pl['collar_y']:.3f} m, head scale {pl['scale']:.4f}, {pl['placed_by']}")
        # the shoulders: the body cut above its shoulder joints, its hair over the front taken off, a yoke over the cut
        cap = hj.shoulder_cap(body, hair["face"], pl["P"], t, pl["cut_y"])
        if cap["made"]:
            pl["P"] = cap["P_head"]
        say(f"head.join: shoulders: {'yoke made' if cap['made'] else 'no yoke: ' + cap['why']}, "
            f"{int(cap['drop'].sum())} body faces taken off, the body's hair: {hair.get('why')}")
        # the body's hair is never a source of weights (it follows the old head): moved out of reach for the lookup
        body_w = body
        if hairv.any():
            Pw = body["P"].copy()
            Pw[hairv, 0] += 1000.0                   # sideways: the height measures stay the body's
            body_w = {**body, "P": Pw}
        wt = hj.head_weights(body_w, pl["P"], t, t["meshes"], pl["neck_joint"], pl["head_joint"], pl["collar_y"])
        placed = {**state, "P": pl["P"], "shapes": pl["shapes"], "eye_centres": pl["eye_centres"]}
        tone = {"matched": False}
        base = (state.get("textures") or {}).get("base")
        if base is not None:
            W, H = base.size
            tx = hb.texel_map(t, W, H)
            jaw_y = float(pl["P"][vid[lmk.NAMED["chin"]], 1]) if vid[lmk.NAMED["chin"]] >= 0 else pl["collar_y"] + 0.06
            arr, tone = hj.tone_match(np.asarray(base.convert("RGB")), t, pl["P"], tx, body, pl["collar_y"], jaw_y,
                                      skip_v=hairv)
            placed["textures"] = {**state["textures"], "base": Image.fromarray(arr)}
        keep = ~(pl["P"][t["F"]][:, :, 1] < pl["cut_y"]).all(1)
        summ = hx.write(t, placed, d / "head_placed.glb", include_shapes=True, keep_face=keep)
        cen_b = body["P"][body["F"]].mean(1)
        jj = {"collar_y": pl["collar_y"], "head_joint": pl["head_joint"], "neck_joint": pl["neck_joint"],
              "eye_centres": pl["eye_centres"],
              # without a yoke the body is cut flat at the collar, as before (a cut at the shoulders would be open)
              "body_drop": ({"centroids": np.round(cen_b[cap["drop"]], 6).tolist()} if cap["made"] else None),
              "yoke": ({"V": np.round(cap["V"], 6).tolist(), "F": cap["F"].tolist(), "uv": cap["uv"],
                        "uv_face_centroid": cap["uv_face_centroid"], "bones": cap["bones"],
                        "w": np.round(cap["W"], 5).tolist()} if cap["made"] else None),
              "weights": {"bones": wt["bones"], "points": np.round(pl["P"][wt["vertex"]], 6).tolist(),
                          "w": np.round(wt["weights"], 5).tolist()}}
        (d / "join.json").write_text(json.dumps(jj), encoding="utf-8")
        res_b = blender.run("head_join.py", ["--body", str(body_p), "--head", str(d / "head_placed.glb"),
                                             "--join", str(d / "join.json"), "--to", str(d / "model.glb")], d / "_run",
                            name="head_join", who=who, say=say)
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    res = {"collar_m": round(pl["collar_y"], 4), "collar_share": pl["collar_share"], "head_scale": round(pl["scale"], 4),
           "neck": {"stretch": pl.get("neck_stretch"), "vertices_conformed": pl.get("neck_vertices_conformed"),
                    "below_the_throat": "eased onto the template's own neck (head.fit's aligned template), conformed "
                                        "to the body's neck section, its trapezius pulled in" if clean is not None else
                                        "conformed to the body's neck section"},
           "placed_by": pl["placed_by"], "translation_m": [round(x, 4) for x in pl["translation"]],
           "placement": pl["placement"], "placement_numbers": pl["placement_numbers"], "level": pl["level"],
           "proportions": params["proportions"], "own_crown_m": round(own_crown, 4),
           "body_height_m": round(pl["body_height_m"], 3), "ipd_m": pl["ipd_m"],
           "weights": {"bones": wt["bones"], "matched": wt["matched"], "filled": wt["filled"],
                       "anchored_top": wt["anchored_top"]},
           "tone": tone, "body_hair": {k: v for k, v in hair.items() if k != "face"},
           "shoulders": {k: v for k, v in cap.items() if k not in ("drop", "V", "F", "W", "uv_face", "P_head")},
           "head_export": summ, "blender": {k: v for k, v in res_b.items() if not k.startswith("_")}}
    rec = store.load(rec["id"])
    store.finish_stage(rec, st, ctx.get("run_id", ""), res)
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, **res, "axes": AXES},
                "head.gate (the head set and the close-up on the body under the game's light)")


# ------------------------------------------------------------------------------------------------ head.export
@op("head.export", "read", "The head's own .glb as it stands (meshes Head, Eye_L, Eye_R, Teeth, Tongue; shapes by ARKit "
    "name and viseme_*), with what is in it: triangles, shapes per mesh, the parts left out and why. Every head stage "
    "already writes it as its model.glb; this says where and what.", {"asset": "required"})
def _head_export(inp, who, ctx):
    rec = store.load(_asset(inp))
    st, state = _latest_state(rec)
    d = store.stage_dir(rec, st)
    res = (st.get("result") or {}).get("export") or {}
    return done({"asset": rec["id"], "stage": d.name, "head_glb": _rel(d / "model.glb"), **res,
                 "shapes_made_by_rule": state.get("shape_rule_made") or [], "axes": AXES})


# ------------------------------------------------------------------------------------------------ head.gate
@op("head.gate", "change", "H10: the gate's Head set in the game engine: front, both three-quarters, profile, close-ups of "
    "eyes and mouth (1920 x 1080), blink, jaw open, smile, brows up, three visemes, eyes left and right, one still under "
    "a moving light; then, when the head has been joined, the head on its body close under the game's own light preset. "
    "Measured first: shapes present by name, the shape checks, the landmark error against the portrait (the first run "
    "sets the mark). Then it waits for a look (gate.result).",
    {"asset": "required", "light": "optional: the head's light preset (default kit: the engine kit's own light, from its presets file)",
     "game_light": "optional: the light preset for the head on its body (a game's own, local\\gate_lights\\<name>.json; "
                   "default the first one found there, else neutral_studio)"}, long=True)
def _head_gate(inp, who, ctx):
    import numpy as np
    from . import gate as gatemod
    from .head import gate_head as hg, template as tm
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    h = _head(rec)
    t = tm.load(h["template"])
    vid, _ = _tpl_vid(t, say)
    st, state = _latest_state(rec)
    head_glb = store.stage_dir(rec, st) / "model.glb"
    join_st = None
    for s in reversed(store.live_stages(rec)):
        if s["op"] == "head.join":
            join_st = s
            break
    body_glb = store.stage_dir(rec, join_st) / "model.glb" if join_st and join_st["n"] > st["n"] else None
    light = str(inp.get("light") or "kit")     # build R, R1: the engine kit's own light (R0.3's presets), not the set's own
    games = sorted(p.stem for p in (paths.local() / "gate_lights").glob("*.json")) if (paths.local() / "gate_lights").is_dir() else []
    glight = str(inp.get("game_light") or (games[0] if games else "neutral_studio"))
    L = _landmarks(rec)
    pp = np.asarray(L["portrait"]["points_2d"], float) if L["portrait"]["found"] else None
    shp = next((s for s in reversed(store.live_stages(rec)) if s["op"] == "head.shapes"), None)
    checks = ((shp or {}).get("result") or {}).get("checks") or {}
    store.checkpoint(rec, "before_head.gate", who)
    j = hg.run(rec, head_glb, body_glb, state, t, vid, pp, checks, (join_st or {}).get("result"), light, glight, who, say,
               portrait=_in_file(rec, h["portrait"]) if h.get("portrait") else None)
    stills = [_rel(p) for p in j["stills"]]
    return done({"asset": rec["id"], "run": j["run"], "state": j["state"], "measurement_fails": j["measurement_fails"],
                 "says": j["says"], "likeness": j["likeness"], "landmark_mark": j["landmark_mark"],
                 "proportions": (j.get("proportions") or {}).get("shares"), "weight": j.get("weight"),
                 "triangles": (j["measure"] or {}).get("triangles"), "light": light,
                 "game_light": glight if body_glb else None, "on_body": bool(body_glb),
                 "game_light_note": None if games else "no game light preset in local\\gate_lights\\: the head on its "
                                                        "body was lit by neutral_studio",
                 "stills": stills, "seconds": j["seconds"]},
                "look at every still (polysmith_pictures); then gate.result: pass, or fail with named defects and where")


# ------------------------------------------------------------------------------------------------ recipe.head_only
HEAD_ONLY = ["head.landmarks", "head.fit", "head.delight", "head.bake", "head.skin_detail", "head.eyes", "head.mouth",
             "head.shapes", "head.lod", "head.join", "head.gate"]


@op("recipe.head_only", "change", "The head's whole chain in order (section 5.1 and Phase 2): landmarks, fit, delight, "
    "bake, skin detail, eyes, mouth, shapes, levels, the join onto its body (when the asset has one), the gate's head set. Stops "
    "at the first step that does not finish and says which. Each step is its own stage with its own checkpoint.",
    {"asset": "required", "from": "optional: the step to start at (default head.landmarks)",
     "to": "optional: the step to stop after (default head.gate)"}, long=True)
def _recipe_head(inp, who, ctx):
    from .ops import OPS
    rec = store.load(_asset(inp))
    h = _head(rec)
    steps = list(HEAD_ONLY)
    if not h.get("body"):
        steps.remove("head.join")
    a = steps.index(inp["from"]) if inp.get("from") in steps else 0
    b = steps.index(inp["to"]) + 1 if inp.get("to") in steps else len(steps)
    ran = []
    for name in steps[a:b]:
        (ctx.get("say") or (lambda m: None))(f"recipe.head_only: {name}")
        try:
            ans = OPS[name].fn({"asset": rec["id"]}, who, ctx)
        except store.StoreError as e:
            return done({"asset": rec["id"], "ran": ran, "stopped_at": name, "why": str(e)}, f"fix what {name} says, then "
                        f"recipe.head_only from={name}")
        ran.append({"op": name, "status": ans.get("status"),
                    "stage": (ans.get("result") or {}).get("stage") or (ans.get("result") or {}).get("run")})
    last = ans.get("result") if ran else {}
    return done({"asset": rec["id"], "ran": ran, "gate": {k: (last or {}).get(k) for k in
                                                          ("run", "state", "measurement_fails", "likeness", "landmark_mark",
                                                           "stills")}},
                "look at the gate's stills; then gate.result")


# ------------------------------------------------------------------------------------------------ head.judge (build R, R1)
@op("head.judge", "read", "Build R, R1: a head-set run's stills judged as pictures beside the portrait, without drawing "
    "again: the skin clipped to white or at black (R0.2), the face's outline, proportions and colours and the band round "
    "each eye against the portrait's (R0.4), where each iris sits in its opening and how coloured it is (R0.5), hard "
    "colour steps on the skin (R0.6). Each fails by name. Writes look_numbers.json beside the stills.",
    {"asset": "required", "run": "optional: a head-set run's folder name under the asset's gate\\ (default the newest)",
     "folder": "optional: instead of run, any folder of stills under Polysmith (e.g. the engine kit's own)"})
def _head_judge(inp, who, ctx):
    import numpy as np
    from .head import look_head
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    h = _head(rec)
    gdir = store.folder(rec["id"]) / "gate"
    runs = sorted(p for p in gdir.glob("*_head") if p.is_dir()) if gdir.is_dir() else []
    if inp.get("folder"):                             # any folder of stills under Polysmith (the engine kit's own, a test's)
        run_dir = (paths.root() / str(inp["folder"])).resolve()
        if paths.root().resolve() not in run_dir.parents or not run_dir.is_dir():
            raise store.StoreError(f"folder {inp['folder']} is not a folder under Polysmith")
    elif inp.get("run"):
        run_dir = gdir / str(inp["run"])
        if not run_dir.is_dir():
            raise store.StoreError(f"no head-set run {inp['run']} under {rec['id']}'s gate folder")
    elif runs:
        run_dir = runs[-1]
    else:
        raise store.StoreError(f"{rec['id']} has no head-set run yet: run head.gate first")
    L = _landmarks(rec)
    pp = np.asarray(L["portrait"]["points_2d"], float) if L["portrait"]["found"] else None
    say(f"head.judge: {run_dir.name}, portrait {h.get('portrait')}")
    r = look_head.judge_run(run_dir, _in_file(rec, h["portrait"]) if h.get("portrait") else None, pp, say=say)
    def _brief(v):
        b = {k: v.get(k) for k in ("white_share", "black_share", "outline_overlap") if k in v}
        b["proportions"] = {k: x["share"] for k, x in (v.get("proportions") or {}).items()}
        b["iris_drawn"] = {sd: (x or {}).get("across") for sd, x in ((v.get("iris_drawn") or {}).get("still") or {}).items()}
        b["patches"] = (v.get("patches") or {}).get("count")
        return b
    brief = {k: _brief(v) for k, v in r["stills"].items() if v.get("found", True)}
    return done({"asset": rec["id"], "run": run_dir.name, "fails": r["fails"], "says": r["says"], "stills": brief,
                 "file": _rel(run_dir / "look_numbers.json")},
                "look at the stills beside the portrait (polysmith_pictures) before trusting a pass")


# ------------------------------------------------------------------------------------------------ head.views (build R, R1.2)
VIEW_WORDS = {
    "three_quarter_left": (35.0, "Show this exact same woman photographed from a three-quarter view: her head turned 35 "
                                 "degrees to her left, the camera at eye level. Same face, same features and proportions, "
                                 "same skin, same make-up, same hair, same soft light, plain light grey background. A photo."),
    "three_quarter_right": (-35.0, "Show this exact same woman photographed from a three-quarter view: her head turned 35 "
                                   "degrees to her right, the camera at eye level. Same face, same features and proportions, "
                                   "same skin, same make-up, same hair, same soft light, plain light grey background. A photo."),
    "profile_left": (80.0, "Show this exact same woman photographed in profile: her head turned 80 degrees to her left so "
                           "the camera sees the side of her face, the camera at eye level. Same face, same nose, lips and "
                           "chin, same skin, same hair, same soft light, plain light grey background. A photo."),
}


@op("head.views", "change", "Build R, R1.2: the portrait's person seen from the sides, made from the portrait by the "
    "picture.edit ability (one job a view, only when the card is free): both three-quarters and a profile. The face's "
    "points are found in each (MediaPipe); head.fit's portrait route then fits the template's identity shapes to the "
    "portrait and these together, so the profile and the sides come from pictures. The one-view route stays for when no "
    "card is there. Changes no stage; the pictures and their points are kept beside the asset.",
    {"asset": "required", "views": "optional: [three_quarter_left, three_quarter_right, profile_left] (default all)",
     "size": "optional: pixels (1024)", "seed": "optional (7)", "wait": "optional: true waits for the card"},
    long=True)
def _head_views(inp, who, ctx):
    import numpy as np
    from PIL import Image
    from .head import landmarks as lmk
    from .ops_body_mend import edit_picture
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    h = _head(rec)
    names = list(inp.get("views") or VIEW_WORDS)
    bad = [n for n in names if n not in VIEW_WORDS]
    if bad:
        raise store.StoreError(f"views: {', '.join(bad)} not known; the views are {', '.join(VIEW_WORDS)}")
    out = _head_dir(rec, "views", _stamp())
    src = _in_file(rec, h["portrait"])
    det = lmk.detector()
    made = []
    for n in names:
        yaw, words = VIEW_WORDS[n]
        dst = out / f"{n}.png"
        say(f"head.views: {n} on the card")
        r = edit_picture(src, dst, words, int(inp.get("size") or 1024), 8, inp.get("seed", 7), bool(inp.get("wait")), say)
        rgb = np.asarray(Image.open(dst).convert("RGB"))
        pts = lmk.detect(rgb, det)
        if pts is not None:
            lmk._save_picture(rgb, pts, out / f"{n}_points.png")
        say(f"head.views: {n}: face {'found' if pts is not None else 'not found'}")
        made.append({"name": n, "yaw_deg": yaw, "picture": _rel(dst), "found": pts is not None,
                     "points": None if pts is None else pts.round(2).tolist(), "edit": r})
    (out / "views.json").write_text(json.dumps({"views": made}, indent=1), encoding="utf-8")
    h["views"] = _rel(out / "views.json")
    rec.setdefault("history", []).append({"at": store.now(), "who": who, "what": f"head.views: {len(made)} views made"})
    store.save(rec)
    return done({"asset": rec["id"], "views": [{k: v for k, v in m.items() if k != "points"} for m in made],
                 "file": h["views"]}, "look at the views (polysmith_pictures); then head.fit (route portrait uses them)")
