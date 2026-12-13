"""Phase 8's operations: skin (docs/SKIN.md; the plan's Phase 8). A lane of its own: head.delight, head.bake (its
colour) and head.skin_detail stay as they are until each piece here passes the gate.

Registered with ops.py's own @op, so the connector, the window and the command line all have them. Every operation
that changes a model checkpoints first (store.begin_stage); nothing is deleted.

    skin.new      a skin asset from a finished head asset: its portrait, landmarks, newest head and joined figure taken
                  in (the head asset is only read)
    skin.source   K2: the portrait measured against the start picture
    skin.delight  K4: the light out: the broad light, highlights, hard shadow edges (route rule; route model by a
                  command the owner names, when the ledger allows its model)
    skin.pin      K3: the portrait warped so each landmark lies on its own point of the head
    skin.tone     K6: the person's tone, measured once
    skin.base     K5 (and K7's pictures): the base layer toned to the person, the portrait over it; scatter, thin and
                  occlusion pictures beside it
    skin.measure  K7's numbers on the newest skin, against the colour it replaced
    skin.gate     K7: the Skin set in the game engine
    recipe.skin   build 8a in order: source, delight, pin, tone, base, gate
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from . import paths, settings, store
from .ops import AXES, done, op, _asset, _rel
from .ops_head import (_finish_state_stage, _head, _in_file, _landmarks, _latest_state, _next_state_stage, _stamp,
                       _textured_pictures, _tpl_vid)


def _skin(rec: dict) -> dict:
    return rec.setdefault("skin", {})


def _skin_dir(rec: dict, *parts) -> Path:
    return paths.ensure(store.folder(rec["id"]).joinpath("skin", *parts))


def _portrait(rec: dict):
    import numpy as np
    from PIL import Image
    h = _head(rec)
    return np.asarray(Image.open(_in_file(rec, h["portrait"])).convert("RGB"))


def _p2(rec: dict):
    import numpy as np
    L = _landmarks(rec)
    if not L["portrait"]["found"]:
        raise store.StoreError("no face was found in the portrait (head.landmarks): the skin lane needs its points")
    return np.asarray(L["portrait"]["points_2d"], float)


def _camera(rec, t, P, pic_shape):
    """The portrait's camera from the head as it stands (head.bake's own fit, unchanged)."""
    import numpy as np
    from .head import bake as hb, landmarks as lmk
    vid, _tpl = _tpl_vid(t)
    use = vid >= 0
    use[lmk.LIPS_INNER] = False
    pcam = hb.portrait_camera(P[np.clip(vid, 0, None)], _p2(rec), use, int(max(pic_shape[:2])))
    return pcam, vid, use


# ------------------------------------------------------------------------------------------------ skin.new
@op("skin.new", "change", "A skin asset from a finished head asset (Phase 8): the head's portrait, landmarks, newest head "
    "state and its joined figure are taken in; the head asset is only read, so the skin lane can run beside the head's "
    "own work. Its first stage is the head as it was.",
    {"from": "required: a head asset (made by head.new and run at least to head.fit)",
     "name": "optional (default <from>_skin)", "stage": "optional: the head stage to start from (default its newest)"})
def _skin_new(inp, who, ctx):
    src = store.load(str(inp["from"]))
    h = _head(src)
    if inp.get("stage") is not None:
        sst = store.find_stage(src, inp["stage"])
    else:
        sst = next((s for s in reversed(store.live_stages(src)) if (store.stage_dir(src, s) / "head.npz").is_file()), None)
    if sst is None:
        raise store.StoreError(f"{src['id']} has no head yet (run head.fit first)")
    sd = store.stage_dir(src, sst)
    rec = store.create(store.model_of(src, 0), str(inp.get("name") or f"{src['name']}_skin"), "person",
                       src.get("tier") or "principal", None, who, bool(src.get("test_only")),
                       f"skin lane, from {src['id']} stage {sd.name}")
    rec["sources"][0]["role"] = "likeness_target"
    nh = {"template": h["template"], "portrait": "", "landmark_mark": h.get("landmark_mark")}
    for role in ("portrait", "body"):
        if h.get(role):
            s = store.folder(src["id"]) / h[role]
            dst = store.folder(rec["id"]) / "in" / f"{role}{s.suffix.lower()}"
            shutil.copyfile(s, dst)
            nh[role] = f"in/{dst.name}"
            rec["sources"].append({"file": nh[role], "role": role, "sha256": store.sha256(dst), "bytes": dst.stat().st_size,
                                   "from": f"{src['id']}/{h[role]}", "taken_in": store.now()})
    ld = paths.ensure(store.folder(rec["id"]) / "head" / "landmarks" / _stamp())
    shutil.copyfile(paths.root() / h["landmarks"], ld / "landmarks.json")
    nh["landmarks"] = _rel(ld / "landmarks.json")
    rec["head"] = nh
    joined = next((s for s in reversed(store.live_stages(src)) if s["op"] == "head.join"
                   and (store.stage_dir(src, s) / "model.glb").is_file()), None)
    sk = {"from": {"asset": src["id"], "stage": sd.name}}
    if joined is not None:
        jd = store.stage_dir(src, joined)
        jdst = _skin_dir(rec, "joined")
        for f in ("model.glb", "join.json"):
            if (jd / f).is_file():
                shutil.copyfile(jd / f, jdst / f)
        sk["joined"] = {"model": _rel(jdst / "model.glb"), "join": _rel(jdst / "join.json") if (jdst / "join.json").is_file()
                        else None, "from_stage": jd.name}
    rec["skin"] = sk
    store.save(rec)
    st, d = store.begin_stage(rec, "in", who, {"file": "from " + src["id"], "role": "likeness target"}, ["polysmith"])
    shutil.copyfile(store.model_of(src, 0), d / "model.glb")
    store.finish_stage(rec, st, ctx.get("run_id", ""), {"from": src["id"]})
    rec = store.load(rec["id"])
    tools = sorted(set(sst.get("tools") or []) | {"polysmith"})
    st, d = store.begin_stage(rec, "skin.take", who, {"from": src["id"], "stage": sd.name}, tools)
    for f in sd.iterdir():
        if f.is_file() and (f.name in ("head.npz", "model.glb") or (f.name.startswith("head_") and f.suffix == ".png")):
            shutil.copyfile(f, d / f.name)
    bk = next((s for s in reversed(store.live_stages(src)) if s["op"] == "head.bake" and s["n"] <= sst["n"]
               and (store.stage_dir(src, s) / "portrait_weight.png").is_file()), None)
    if bk is not None:                              # where the head's colour came from the portrait, for skin.measure
        shutil.copyfile(store.stage_dir(src, bk) / "portrait_weight.png", d / "portrait_weight.png")
    store.finish_stage(rec, st, ctx.get("run_id", ""), {"from": src["id"], "stage": sd.name})
    return done({"asset": rec["id"], "from": src["id"], "stage": sd.name, "joined": sk.get("joined")}, "skin.source")


# ------------------------------------------------------------------------------------------------ skin.source
@op("skin.source", "read", "K2: the portrait measured against the start picture (docs/START_PICTURE.md, 'For a head's "
    "skin'): shine, hard shadows, light from one side, broad light, skin showing, hair over the face, eyes open, mouth "
    "shut, square and level. Says each against its limit; refuses nothing.", {"asset": "required"})
def _skin_source(inp, who, ctx):
    from .skin import source as so
    rec = store.load(_asset(inp))
    pic, p2 = _portrait(rec), _p2(rec)
    r = so.measure(pic, p2)
    out = _skin_dir(rec, "source", _stamp())
    so.picture(pic, p2, r, out / "source.png")
    (out / "source.json").write_text(json.dumps(r, indent=1), encoding="utf-8")
    rec = store.load(rec["id"])
    _skin(rec)["source"] = {"ok": r["ok"], "missed": r["missed"], "at": store.now(), "file": _rel(out / "source.json")}
    store.save(rec)
    return done({"asset": rec["id"], **r, "picture": _rel(out / "source.png")},
                "skin.delight" + ("" if r["ok"] else " (the portrait misses the start picture on: " + ", ".join(r["missed"]) + ")"))


# ------------------------------------------------------------------------------------------------ skin.delight
@op("skin.delight", "change", "K4: the portrait's light taken out of its skin: the broad light (head.delight's rule), then "
    "highlights (brighter and paler than the skin round them) filled from the skin beside them, then hard shadow edges "
    "lifted by the lit skin across them. Route 'rule' (default); route 'model' runs the command named in "
    "local/settings.json (skin.delight_model), whose ledger key must allow it. Says shine and shadow before and after.",
    {"asset": "required", "route": "optional: rule (default) | model"}, long=True)
def _skin_delight(inp, who, ctx):
    import numpy as np
    from PIL import Image
    from .skin import delight as sd
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    route = str(inp.get("route") or "rule")
    pic, p2 = _portrait(rec), _p2(rec)
    out = _skin_dir(rec, "delight", _stamp())
    store.check_tools(rec, ["polysmith_skin_delight"])
    store.checkpoint(rec, "before_skin.delight", who)
    r = sd.rule(pic, p2)
    Image.fromarray(r["rgb"]).save(out / "portrait_delit_rule.png")
    nums = {"rule": r["numbers"]}
    kept, tools = out / "portrait_delit_rule.png", ["polysmith_skin_delight"]
    if route == "model":
        spec = (settings.load().get("skin") or {}).get("delight_model") or {}
        key = spec.get("key") or "opendelight_model"
        store.check_tools(rec, [key])
        mo = out / "portrait_delit_model.png"
        src_pic = out / "portrait_in.png"
        Image.fromarray(pic).save(src_pic)
        info = sd.model_route(src_pic, mo, settings.load(), say)
        m = np.asarray(Image.open(mo).convert("RGB"))
        skin = r["skin"]
        after = {**sd.shine(m, skin, p2), **sd.shadow_edges(m, skin, p2)}
        nums["model"] = {"after": after, **info}
        better = after["shine_share"] + after["shadow_share"] < r["numbers"]["after"]["shine_share"] + \
            r["numbers"]["after"]["shadow_share"]
        nums["kept"] = "model" if better else "rule"
        if better:
            kept, tools = mo, ["polysmith_skin_delight", key]
    else:
        nums["kept"] = "rule"
    shutil.copyfile(kept, out / "portrait_delit.png")
    from .skin import common as C
    C.save_grey(out / "highlights.png", r["highlight"])
    C.save_grey(out / "shadows.png", r["shadow"])
    fw = C.face_width(p2)
    c = p2.mean(0)
    box = (int(c[0] - 0.8 * fw), int(c[1] - 1.0 * fw), int(c[0] + 0.8 * fw), int(c[1] + 1.4 * fw))
    kept_img = np.asarray(Image.open(out / "portrait_delit.png").convert("RGB"))
    im = Image.fromarray(np.hstack([np.asarray(Image.fromarray(pic).crop(box)),
                                    np.asarray(Image.fromarray(kept_img).crop(box))]))
    im.thumbnail((1800, 1200))
    im.save(out / "before_after.png")
    rec = store.load(rec["id"])
    _skin(rec)["delit"] = {"file": _rel(out / "portrait_delit.png"), "route": route, "kept": nums["kept"],
                           "tools": tools, "at": store.now(), "who": who}
    rec.setdefault("history", []).append({"at": store.now(), "who": who, "did": "skin.delight", "route": route,
                                          "file": _rel(out / "portrait_delit.png")})
    store.save(rec)
    return done({"asset": rec["id"], "route": route, **nums, "portrait_delit": _rel(out / "portrait_delit.png"),
                 "pictures": [_rel(out / "before_after.png"), _rel(out / "highlights.png"), _rel(out / "shadows.png")]},
                "look at before_after; then skin.pin")


# ------------------------------------------------------------------------------------------------ skin.pin
@op("skin.pin", "change", "K3: the portrait warped so each landmark lies on its own point of the head (a thin-plate spline "
    "from the landmarks' offsets after the camera fit, held to nothing well outside the face, never overlapping itself). Says the "
    "residual before and after (under 3 pixels to start). skin.base lays the pinned portrait on the head.",
    {"asset": "required"}, long=True)
def _skin_pin(inp, who, ctx):
    import numpy as np
    from PIL import Image
    from .head import template as tm
    from .skin import pin as sp
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    h = _head(rec)
    _src_st, state = _latest_state(rec)
    t = tm.load(h["template"])
    P = np.asarray(state["P"], float)
    pic, p2 = _portrait(rec), _p2(rec)
    pcam, vid, use = _camera(rec, t, P, pic.shape)
    store.checkpoint(rec, "before_skin.pin", who)
    show = tm.faces_of(t, t["meshes"]["Head"] + t["meshes"]["Eye_L"] + t["meshes"]["Eye_R"])
    f = sp.field(P, t["F"][show], vid, use, p2, pcam["camera"], pic.shape, say)
    out = _skin_dir(rec, "pin", _stamp())
    np.savez_compressed(out / "field.npz", dx=f["dx"], dy=f["dy"])
    (out / "camera.json").write_text(json.dumps(pcam, indent=1), encoding="utf-8")
    src = _skin(rec).get("delit", {}).get("file")
    base_pic = np.asarray(Image.open(paths.root() / src).convert("RGB")) if src else pic
    pinned = sp.apply(base_pic, f)
    Image.fromarray(pinned).save(out / "pinned.png")
    sp.picture(base_pic, pinned, p2, f["proj"], f["used"], out / "pin.png")
    nums = {**f["numbers"], "camera_residual_px": {"mean": round(pcam["residual_px_mean"], 2),
                                                   "p95": round(pcam["residual_px_p95"], 2)},
            "from_stage": store.stage_dir(rec, _src_st).name, "pinned_from": "delit" if src else "portrait"}
    (out / "pin.json").write_text(json.dumps(nums, indent=1), encoding="utf-8")
    rec = store.load(rec["id"])
    _skin(rec)["pin"] = {"field": _rel(out / "field.npz"), "camera": _rel(out / "camera.json"), "at": store.now(),
                         "from_stage": nums["from_stage"], "residual_px_after": nums["residual_px_after"]}
    store.save(rec)
    return done({"asset": rec["id"], **nums, "pictures": [_rel(out / "pin.png")]}, "skin.tone, then skin.base")


# ------------------------------------------------------------------------------------------------ skin.tone
@op("skin.tone", "change", "K6: the person's skin tone, measured once on the portrait with its light out (its lit face "
    "skin, features and shine left out); used by the base layer now and by the neck, hands and bare body skin "
    "(skin.tone's match). Plain colour until build 8b splits it into melanin and blood.", {"asset": "required"})
def _skin_tone(inp, who, ctx):
    import numpy as np
    from PIL import Image
    from .skin import tone as tn
    rec = store.load(_asset(inp))
    src = _skin(rec).get("delit", {}).get("file")
    pic = np.asarray(Image.open(paths.root() / src).convert("RGB")) if src else _portrait(rec)
    r = tn.measure(pic, _p2(rec))
    r["on"] = "delit" if src else "portrait (skin.delight has not run)"
    rec = store.load(rec["id"])
    _skin(rec)["tone"] = {**r, "at": store.now(), "who": who}
    store.save(rec)
    return done({"asset": rec["id"], "tone": r}, "skin.base")


# ------------------------------------------------------------------------------------------------ skin.base
@op("skin.base", "change", "K5: the head's colour as layers: the base (a CC0 MakeHuman skin sheet of the person's age "
    "nearest their tone, carried once onto the template's layout, toned to them) with the portrait (its light out, "
    "pinned) over it where it sees the face squarely, a wide soft edge, no blur-fill; neck, ears, scalp and the back of "
    "the head are base skin. Beside it (K7) the scatter, thin and occlusion pictures. The head's relief and roughness "
    "are kept. A new stage; a checkpoint first.",
    {"asset": "required", "tier": "optional (default the asset's)",
     "age": "optional: young (default) | middleage | old: which base sheets to choose from",
     "skin": "optional: a MakeHuman skin's name (default the nearest the tone)"}, long=True)
def _skin_base(inp, who, ctx):
    import numpy as np
    from PIL import Image
    from .head import bake as hb, template as tm
    from .skin import base as sb, common as C, measure as M, pin as sp, shading as sh, tone as tn
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    h = _head(rec)
    sk = _skin(rec)
    t = tm.load(h["template"])
    tier = str(inp.get("tier") or rec.get("tier") or "principal")
    pic, p2 = _portrait(rec), _p2(rec)
    delit = np.asarray(Image.open(paths.root() / sk["delit"]["file"]).convert("RGB")) if sk.get("delit") else pic
    if not sk.get("delit"):
        say("skin.base: skin.delight has not run: the portrait goes on with its own light")
    tone = sk.get("tone") or tn.measure(delit, p2)
    age = str(inp.get("age") or sk.get("age") or "young")
    chosen = {"name": str(inp["skin"]), "age": age} if inp.get("skin") else sb.choose(tone, age, say)
    tools = ["polysmith", "polysmith_skin_base", "makehuman_assets", t["licence_key"]] + \
        list((sk.get("delit") or {}).get("tools") or [])
    src_st, state, st, d = _next_state_stage(rec, "skin.base", who, {"tier": tier, "age": age, "skin": chosen["name"]}, tools)
    try:
        P = np.asarray(state["P"], float)
        if sk.get("pin") and sk["pin"].get("from_stage") != store.stage_dir(rec, src_st).name:
            say(f"skin.base: skin.pin ran on {sk['pin'].get('from_stage')}, the head is now {store.stage_dir(rec, src_st).name}: "
                "its field is used as it is (run skin.pin again to pin to this head)")
        if sk.get("pin"):
            z = np.load(paths.root() / sk["pin"]["field"])
            fld = {"dx": z["dx"], "dy": z["dy"]}
            pcam = json.loads((paths.root() / sk["pin"]["camera"]).read_text(encoding="utf-8"))
        else:
            say("skin.base: skin.pin has not run: the portrait goes on through the camera alone")
            fld = None
            pcam, _vid, _use = _camera(rec, t, P, pic.shape)
        gate = sb.portrait_gate(delit, p2, tone)
        if fld is not None:
            tools_extra = ["polysmith_skin_pin"]
            st.setdefault("tools", [])
            st["tools"] = sorted(set(st["tools"]) | set(tools_extra))
            portrait = sp.apply(delit, fld)
            gate = sp.apply((gate[..., None] * 255).round().astype(np.uint8), fld)[..., 0] / 255.0
        else:
            portrait = delit
        W, H = hb.sheet_size(tier)
        sheet, have, cinfo = sb.carried(t, chosen["name"], W, H, say)
        r = sb.compose(t, P, tier, sheet, have, tone, portrait, gate, pcam["camera"], say)
        state["textures"]["base"] = Image.fromarray(r["base"])
        vid, tpl = _tpl_vid(t)
        pics = sh.make(t, P, r["tx"], tpl["points"], vid)
        for k, v in pics.items():
            C.save_grey(d / f"head_skin_{k}.png", v)
        C.save_grey(d / "portrait_weight.png", r["weight"])
        Image.fromarray(portrait).save(d / "portrait_pinned.png")
        # K7's numbers on the new colour, and on the colour it replaced
        nums = M.sheet_numbers(t, r["tx"], r["base"], have, r["weight"], vid, 1.0, sheet)
        # the same numbers for the head's own colour (the newest stage before this lane's, as head.bake left it)
        before = None
        head_st = next((x for x in reversed(store.live_stages(rec)) if x["n"] <= src_st["n"] and x["op"] != "skin.base"
                        and (store.stage_dir(rec, x) / "head_base.png").is_file()), None)
        if head_st is not None:
            ob = np.asarray(Image.open(store.stage_dir(rec, head_st) / "head_base.png").convert("RGB"))
            if ob.shape[:2] == (H, W):
                prev_w = None
                for x in reversed(store.live_stages(rec)):
                    pw = store.stage_dir(rec, x) / "portrait_weight.png"
                    if x["n"] <= head_st["n"] and x["op"] != "skin.base" and pw.is_file():
                        prev_w = np.asarray(Image.open(pw).convert("L")) / 255.0
                        break
                share = None if prev_w is None or prev_w.shape != (H, W) else float((prev_w[have] > 0.5).mean())
                before = M.sheet_numbers(t, r["tx"], ob, have, prev_w, vid, share, sheet)
                before["from_stage"] = store.stage_dir(rec, head_st).name
        state["skin"] = {"layers": {"base": {"sheet": chosen["name"], "age": age, "carried": cinfo},
                                    "identity": {"from": "portrait", "pinned": fld is not None,
                                                 "delit": bool(sk.get("delit"))}},
                         "tone": tone.get("lab"), "pictures": {k: f"head_skin_{k}.png" for k in pics}}
        res = {"tier": tier, "chosen": chosen, "carried": cinfo, **r["numbers"], "measures": nums,
               "measures_before": before}
        (d / "skin.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
        _finish_state_stage(rec, st, d, ctx, t, state, res, include_shapes=True)
        shots = _textured_pictures(t, state, d, "skin_base", portrait)
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, **res, "pictures": shots,
                 "sheets": [_rel(d / "head_base.png"), _rel(d / "portrait_weight.png"), _rel(d / "head_skin_thin.png"),
                            _rel(d / "head_skin_occlusion.png")], "axes": AXES}, "skin.gate")


def _skin_stage(rec):
    s = next((s for s in reversed(store.live_stages(rec)) if s["op"] == "skin.base"), None)
    if s is None:
        raise store.StoreError(f"{rec['id']} has no skin.base stage yet")
    return s, store.stage_dir(rec, s)


def _joined(rec):
    """(the joined figure, its join record, whether it carries this skin's colour): the asset's own newest head.join
    when it came after the newest skin.base, else the figure skin.new took in (the head's colour as it was)."""
    sk = _skin(rec)
    own = next((s for s in reversed(store.live_stages(rec)) if s["op"] == "head.join"), None)
    base = next((s for s in reversed(store.live_stages(rec)) if s["op"] == "skin.base"), None)
    if own is not None and (base is None or own["n"] > base["n"]):
        jd = store.stage_dir(rec, own)
        join = json.loads((jd / "join.json").read_text(encoding="utf-8")) if (jd / "join.json").is_file() else {}
        return jd / "model.glb", join, True
    j = sk.get("joined") or {}
    if j.get("model") and (paths.root() / j["model"]).is_file():
        join = json.loads((paths.root() / j["join"]).read_text(encoding="utf-8")) if j.get("join") else {}
        return paths.root() / j["model"], join, False
    if own is not None:
        jd = store.stage_dir(rec, own)
        join = json.loads((jd / "join.json").read_text(encoding="utf-8")) if (jd / "join.json").is_file() else {}
        return jd / "model.glb", join, False
    return None, {}, False


# ------------------------------------------------------------------------------------------------ skin.measure
@op("skin.measure", "read", "K7's numbers on the newest skin.base stage, before the engine: real texture against fill, "
    "bands across the cheeks and the neck, shine left, the tone of face and neck; on the joined figure, the hands and "
    "what is under the collar. With the same numbers for the colour it replaced.", {"asset": "required"})
def _skin_measure(inp, who, ctx):
    from .skin import measure as M
    rec = store.load(_asset(inp))
    _st, d = _skin_stage(rec)
    res = json.loads((d / "skin.json").read_text(encoding="utf-8"))
    body, join, carries_new = _joined(rec)
    fig = M.figure_tone(body, collar_y=join.get("collar_y")) if body is not None else {}
    if fig and not carries_new:
        fig["note"] = "the joined figure carries the head's colour as it was when joined (head.join runs again to take this one)"
    return done({"asset": rec["id"], "stage": d.name, "measures": res.get("measures"),
                 "measures_before": res.get("measures_before"), "figure": fig}, "skin.gate")


# ------------------------------------------------------------------------------------------------ skin.gate
@op("skin.gate", "change", "K7: the Skin set in the game engine: the skin material given subsurface scattering in skin "
    "mode, light through thin parts and occlusion from skin.base's pictures; cheek, forehead, nose and ear close, the ear "
    "lit from behind, the front of the neck, a light swept round a cheek; on the joined figure, the neck's join and a "
    "hand beside the face; the portrait beside each. Measured first (bands, shine left, real texture, tone across face, "
    "neck and hands, the likeness against the head's mark).",
    {"asset": "required", "light": "optional: a light preset (default the set's own, kit)",
     "body_light": "optional: the light for the stills on the body (default the same)",
     "probe": "optional (build R, R2.1): [{name, set: {shader parameter: value | 'null' | 'white'}}] draws the packed "
              "head's front and cheek once per variant and judges nothing",
     "probe_views": "optional: the set's close-ups to draw in a probe instead of front and cheek (by name)"}, long=True)
def _skin_gate(inp, who, ctx):
    import numpy as np
    from .head import template as tm
    from .skin import gate_skin as gs, measure as M
    rec = store.load(_asset(inp))
    h = _head(rec)
    _st, d = _skin_stage(rec)
    t = tm.load(h["template"])
    from .head import export as hx
    state = hx.load_state(d)
    vid, _tpl = _tpl_vid(t)
    res = json.loads((d / "skin.json").read_text(encoding="utf-8"))
    body, join, carries_new = _joined(rec)
    fig = M.figure_tone(body, collar_y=join.get("collar_y")) if body is not None else {}
    pics = {"base": d / "head_base.png", "scatter": d / "head_skin_scatter.png", "thin": d / "head_skin_thin.png",
            "occlusion": d / "head_skin_occlusion.png", "replace_albedo_on_body": not carries_new}
    light = str(inp.get("light") or json.loads((paths.root() / "gate" / "skin_sets" / "skin.json")
                                               .read_text(encoding="utf-8")).get("light") or "neutral_studio")
    L = _landmarks(rec)
    pp = np.asarray(L["portrait"]["points_2d"], float) if L["portrait"]["found"] else None
    # build F, E3: a skin.pack after the base is what a game receives: its file (with the kit's extras) is drawn, by the kit
    live = store.live_stages(rec)
    pk = next((x for x in reversed(live) if x["op"] == "skin.pack"), None)
    head_glb = d / "model.glb"
    if pk is not None and live.index(pk) > live.index(_st) and (store.stage_dir(rec, pk) / "model.glb").is_file():
        head_glb = store.stage_dir(rec, pk) / "model.glb"
    judged = gs.run(rec, head_glb, body, join, pics, t, np.asarray(state["P"], float), vid, res.get("measures") or {},
                    fig, light, str(inp.get("body_light") or light), who, _in_file(rec, h["portrait"]), pp, ctx.get("say"),
                    probe=inp.get("probe"), probe_views=inp.get("probe_views"))
    judged["stills"] = [_rel(s) for s in judged["stills"]]
    judged["compare_stills"] = [_rel(s) for s in judged["compare_stills"]]
    return done(judged, "look at the stills (polysmith_pictures), then gate.result" if judged["state"] != "failed"
                else "the measurement fails name what to fix")


# ------------------------------------------------------------------------------------------------ recipe.skin
SKIN_8A = ["skin.source", "skin.delight", "skin.pin", "skin.tone", "skin.base", "skin.gate"]


@op("recipe.skin", "change", "Build 8a in order on one head asset: skin.source, skin.delight, skin.pin, skin.tone, "
    "skin.base, skin.gate. Stops at the first that does not finish.",
    {"asset": "required", "gate": "optional: false to stop before the engine", "route": "optional: skin.delight's route"},
    long=True)
def _recipe_skin(inp, who, ctx):
    from .ops import OPS
    steps = list(SKIN_8A)
    if inp.get("gate") is False or str(inp.get("gate")).lower() == "false":
        steps.remove("skin.gate")
    ran = []
    for s in steps:
        sub = {"asset": inp["asset"]}
        if s == "skin.delight" and inp.get("route"):
            sub["route"] = inp["route"]
        r = OPS[s].fn(sub, who, ctx)
        ran.append({"op": s, "next": r.get("next")})
    return done({"asset": inp["asset"], "ran": ran}, "look at the Skin set's stills, then gate.result")
