"""Phase 4's operations: hands, weights, the whole person (sections 5.3 and 5.4 of the plan).

Registered with ops.py's own @op, so the connector, the window and the command line all have them. Every changing
operation checkpoints first (store.begin_stage); nothing is deleted. A person asset holds its body as stages; its head
is made in its own head asset (Phase 2) and only read from there.

    body.new             a person asset from a body (rigged or not), with its head asset named if it has one; measured
                         at take-in (build 4b, T1): its proportions against the profile, its hair over neck and shoulders
    body.proportions     4b T2: the neck and shoulders brought into range by moving joints at rest (motions kept)
    hands.find           N1: the wrists (from the skeleton; else from the mesh alone)
    hands.graft          N2 and N3: the template hand on each wrist, the skin carried
    hands.skin           N3 again: the hands' colour from another skin picture or tone
    hands.poses          N4: the finger poses as clips (Hands_<pose>) and poses.json
    hands.gate           N5: fist, point, grip and spread of each hand in the engine
    body.join_head       B2: the head asset's head onto this person's body at the collar (head.join's own steps)
    body.atlas           B3: one texture sheet, the head and the hands given more room than their size
    body.rig             B4: a rigger's skeleton and first weights carried onto our own mesh (comfy | file)
    body.rig_compare     the rigger comparison: several riggers' results carried and measured, the best named
    body.weights_transfer  B4: any other surface (loose clothing, a hair shell, an accessory) weighted from the body
    body.weights         B5: template parts held, the seam blended, the rest smoothed (pose-interpolation smoothness)
    body.roughness       4b T5: roughness by region (skin, leather, cloth, hair)
    body.correctives     B5b: twist bones, then helper bones fitted from examples (principal tier)
    body.bones           B6: cloth chains where asked, the sway resource; eye bones come from the head join
    body.wear            a garment made apart hung on the person as its own skinned mesh (for body.bake_sim)
    body.bake_sim        B6b: one motion of a long garment simulated as cloth and turned into bones (Dem Bones)
    body.motions         B7: the motion library on the body (kept, or fitted in Blender), finger poses layered in,
                         each motion's ground speed
    body.lod             B8: explicit levels by tier
    body.gate            B9: the body set in the engine
    recipe.person_principal  the whole chain, in order, stopping at the first refusal or a gate
"""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

from . import paths, store
from .ops import AXES, done, op, _asset

PERSON_TOOLS = ["polysmith"]


def _person(rec: dict) -> dict:
    p = rec.get("person")
    if p is None:
        raise store.StoreError(f"{rec['id']} is not a person asset (make one with body.new)")
    return p


def _skinned(path):
    from .body.skinned import Skinned
    return Skinned.load(path)


def _begin(rec, op_name, who, params, tools):
    return store.begin_stage(rec, op_name, who, params, sorted(set(PERSON_TOOLS + list(tools))))


def _fail(rec, d):
    store.move_aside(rec["id"], d, "failed_" + d.name)


def _say(ctx):
    return ctx.get("say") or (lambda m: None)


def _materials_with_hands(s, sheet_img):
    mats = json.loads(json.dumps(s.g.j.get("materials", [])))
    return mats + [{"name": "Hands", "pbrMetallicRoughness": {"baseColorTexture": {"index": -1, "image": sheet_img},
                                                              "metallicFactor": 0.0, "roughnessFactor": 0.62}}]


# ------------------------------------------------------------------------------------------------ body.new
@op("body.new", "change", "A person asset from a body model (section 5.4, B1's result: a generated, tidied body; or a "
    "rigged body from anywhere). Rigged or not; the body becomes stage 00_in. Its head, made in a head asset (Phase 2), "
    "is named here and joined later (body.join_head).",
    {"file": "required: the body (.glb, or anything asset.new takes)", "name": "optional",
     "height_m": "optional: the person's real height", "tier": "optional: crowd | named | principal | film (default principal)",
     "head_asset": "optional: the head asset's id", "hands": "optional: 'template' (default) or 'as made' (gloves, gauntlets)",
     "proportions": "optional: realistic (default), heroic or as_made (measures and says, never fails): the profile the "
                    "body is measured against at take-in, and the head joined to it",
     "test_only": "optional", "note": "optional"})
def _body_new(inp, who, ctx):
    src = Path(str(inp["file"]))
    rec = store.create(src, str(inp.get("name") or ""), "person", str(inp.get("tier") or "principal"),
                       inp.get("height_m"), who, bool(inp.get("test_only")), str(inp.get("note") or ""))
    rec["sources"][0]["role"] = "body"
    rec["person"] = {"head_asset": str(inp.get("head_asset") or ""), "hands": str(inp.get("hands") or "template")}
    store.save(rec)
    st, d = _begin(rec, "in", who, {"file": src.name, "role": "body"}, [] if src.suffix.lower() == ".glb" else ["blender"])
    copied = store.folder(rec["id"]) / "in" / src.name
    if src.suffix.lower() == ".glb":
        shutil.copyfile(copied, d / "model.glb")
        res = {"converted": False}
    else:
        from . import blender
        res = blender.run("to_glb.py", ["--in", str(copied), "--to", str(d / "model.glb")], d / "_run", name="to_glb",
                          who=who)
    try:
        s = _skinned(d / "model.glb")
        res.update(rigged=True, bones=len(s.joints), motions=len(s.clips()))
    except ValueError:
        res.update(rigged=False)
    prof = str(inp.get("proportions") or "realistic")
    rec["proportions"] = prof
    take = _take_in(d / "model.glb", prof, _say(ctx)) if res.get("rigged") else \
        {"why": "not rigged: measured once a rigger has given it a skeleton (body.rig, then body.proportions)"}
    rec["person"]["take_in"] = take
    res["take_in"] = take
    store.finish_stage(rec, st, ctx.get("run_id", ""), res)
    nxt = "body.proportions (the take-in failed by its profile), then hands.graft" if take.get("fails") else \
        "hands.find, then hands.graft"
    return done({"asset": rec["id"], **res, "axes": AXES}, nxt)


def _take_in(model, prof: str, say) -> dict:
    """Build 4b, T1: the body measured as it arrives (its own hair left out): its shares against the profile, and how
    much of its neck and shoulders its own hair covers. Said plainly; failed only by the profile."""
    from .body import takein as ti
    from .head import join as hj
    try:
        body = hj.body_skin(model)
        m = ti.measure(body, prof)
    except (ValueError, KeyError) as e:
        return {"why": f"not measured: {e}"}
    try:                                                         # T4 at the door: what the gate will fail later
        s = _skinned(model)
        so = ti.sticking_out(s)
        fw = ti.far_weights(s)
        if so["vertices"] >= ti.OUT_FAIL_VERTICES:
            b = so["by_bone"][0]
            m["says"].append(f"something sticks out of the body: {so['vertices']} vertices at {b['at_m']}, "
                             f"{b['most_m'] * 100:.0f} cm from the {b['bone'].split(':')[-1]} line (a flap in the mesh: "
                             "body.gate fails it until it is mended)")
        if fw["vertices"] >= ti.FAR_FAIL_VERTICES:
            m["says"].append(f"weights reaching across the body: {fw['vertices']} vertices "
                             f"({', '.join(fw['pairs'])}): body.weights drops them")
    except ValueError:
        pass
    for line in m["fails"] + m["says"]:
        say(f"take-in: {line}")
    return {"profile": prof, "values": m["values"], "shares": m["shares"], "checks": m["checks"], "fails": m["fails"],
            "says": m["says"], "hair": m["hair"]}


# ------------------------------------------------------------------------------------------------ 4b T2 proportions
@op("body.proportions", "change", "Build 4b, T2: the neck's length and the shoulders' height brought into the profile's "
    "range by moving joints at rest (each Shoulder joint and all under it up or down; the Neck joint and all above it, "
    "judged by where a true-size head's chin will come) and baking the new rest: the skin follows by its own weights, "
    "each moved joint's inverse bind matrix is made again, and its translation tracks are shifted by the same move, so "
    "every motion (which turns joints) is kept. At most 4 cm a joint; measured again after, and what is still out is "
    "said.", {"asset": "required", "proportions": "optional: realistic, heroic or as_made (default the asset's)",
              "most_m": "optional: the most a joint moves (0.04)"}, long=True)
def _body_proportions(inp, who, ctx):
    from .body import glbedit, takein as ti
    from .head import join as hj
    rec = store.load(_asset(inp))
    _person(rec)
    src = store.current_model(rec)
    prof = str(inp.get("proportions") or rec.get("proportions") or "realistic")
    most = min(float(inp.get("most_m") or ti.MOVE_MOST_M), ti.MOVE_MOST_M)
    st, d = _begin(rec, "body.proportions", who, {"proportions": prof, "most_m": most}, ["polysmith_body_takein"])
    try:
        s = _skinned(src)
        body = hj.body_skin(src)
        r = ti.correct(s, body, prof, most)
        if r["rest"] is None:
            shutil.copyfile(src, d / "model.glb")
        else:
            s.P = r["rest"]["P"]
            glbedit.write(src, d / "model.glb", _prims_of(s),
                          rest_moves={"local": r["rest"]["local"], "world": r["rest"]["world"]})
            s2 = _skinned(d / "model.glb")                       # the file as written binds where it was meant to
            import numpy as np
            off = float(np.abs(s2.pose() - r["rest"]["X"]).max())
            if off > 1e-4:
                raise store.StoreError(f"body.proportions: the rest written is {off * 1000:.2f} mm off the rest meant")
    except Exception:
        _fail(rec, d)
        raise
    after = r["after"]
    res = {"profile": prof, "moves_m": r["moves"], "why": r["why"], "before": r["before"]["shares"],
           "after": after["shares"], "still_out": after["fails"], "says": after["says"]}
    rec = store.load(rec["id"])
    rec["person"]["take_in_corrected"] = {"shares": after["shares"], "fails": after["fails"], "hair": after["hair"]}
    store.save(rec)
    store.finish_stage(store.load(rec["id"]), st, ctx.get("run_id", ""), res)
    return done({"asset": rec["id"], "stage": d.name, **res}, "hands.graft, then body.join_head")


# ------------------------------------------------------------------------------------------------ hands
@op("hands.find", "read", "N1: the wrists. From the body's skeleton when it has one (Hand, ForeArm and the finger joints); "
    "else from the mesh alone (each arm's far end, the wrist the narrowest section 6 to 14% of the height back from it).",
    {"asset": "required", "stage": "optional"})
def _hands_find(inp, who, ctx):
    from .hands import graft as hg
    rec = store.load(_asset(inp))
    p = store.model_of(rec, inp.get("stage"))
    try:
        s = _skinned(p)
    except ValueError:
        from .geom.meshio import Glb
        s = Glb.load(p).mesh()
    f = hg.find(s)
    out = {k: {kk: (vv.tolist() if hasattr(vv, "tolist") else vv) for kk, vv in v.items() if kk != "joints"} | {
        "joints": {j: [round(float(x), 4) for x in xyz] for j, xyz in v.get("joints", {}).items()}} for k, v in f.items()}
    return done({"asset": rec["id"], "wrists": out, "axes": AXES}, "hands.graft")


@op("hands.graft", "change", "N2 and N3: the body cut at each wrist and MakeHuman's CC0 template hand (clean quads, its own "
    "finger bones' tested weights) set in its place: placed on the body's wrist, knuckles and thumb base, each finger "
    "bone turned and sized onto the body's own finger bone, its open edge shaped to the body's wrist section and bridged; "
    "its weights renamed onto the body's bones and eased into the forearm's. The skin: MakeHuman's skin picture re-toned "
    "to the body's own skin. The body's skeleton and motions are kept. Skipped when the person's hands are 'as made'.",
    {"asset": "required", "sides": "optional: L, R or LR (default LR)",
     "skin": "optional: a MakeHuman skin folder name (default young_caucasian_female; its tone is replaced by the body's)",
     "cut_m": "optional: how far past the Hand joint the body is cut (0.004)"}, long=True)
def _hands_graft(inp, who, ctx):
    from .body import glbedit
    from .hands import graft as hg, template as ht
    rec = store.load(_asset(inp))
    pr = _person(rec)
    if pr.get("hands") == "as made":
        raise store.StoreError("this person's hands are 'as made' (gloves or gauntlets): nothing is grafted")
    src = store.current_model(rec)
    s = _skinned(src)
    sides = tuple(str(inp.get("sides") or "LR").upper())
    params = {"sides": "".join(sides), "skin": str(inp.get("skin") or "young_caucasian_female"),
              "cut_m": float(inp.get("cut_m") or hg.CUT_M)}
    st, d = _begin(rec, "hands.graft", who, params, ht.LICENCE_KEYS + ["polysmith_hand_graft"])
    try:
        r = hg.graft(s, sides, skin_name=params["skin"], cut_m=params["cut_m"])
        w = glbedit.write(src, d / "model.glb", r["prims"], materials=_materials_with_hands(s, r["hand_sheet"]))
        r["hand_sheet"].save(d / "hand_sheet.png")
        _pictures_hands(d / "model.glb", d / "hands_rest.png")
        (d / "graft.json").write_text(json.dumps(r["report"], indent=1, default=str), encoding="utf-8")
    except Exception:
        _fail(rec, d)
        raise
    res = {"graft": r["report"], "file": w}
    store.finish_stage(store.load(rec["id"]), st, ctx.get("run_id", ""), res)
    return done({"asset": rec["id"], "stage": d.name, **res, "picture": str(d / "hands_rest.png")},
                "hands.poses, then hands.gate")


def _pictures_hands(glb, out, poses=("rest", "fist", "point", "spread")):
    """Both hands from the back and the palm's side, at rest and in a few poses (Polysmith's own renderer)."""
    from PIL import Image
    from .body import preview as pv
    from .hands import graft as hg, poses as hp
    s = _skinned(glb)
    tex, ft = pv.textures_of(s)
    names = s.bone_names()
    pics, labels = [], []
    for p in poses:
        rot = {} if p == "rest" else hp.rotations(s, p)
        X = s.pose(None, 0.0, rot) if rot else s.P
        jp = s.joint_positions(None, 0.0, rot)
        for side in ("L", "R"):
            fr = hp.frame(s, side)
            c = 0.5 * (jp[hg.find_joint(names, hg._short(side, "Hand"))] + jp[hg.find_joint(names, hg._short(side, "Middle1"))])
            pics.append(pv.shot(X, s.F, s.UV, tex, ft, target=c, view_dir=-fr["n"] + [0, 0, 0.3], width_m=0.26, size=300))
            labels.append(f"{p} {hg.SIDES[side].lower()}")
    rows = [pv.sheet(pics[i:i + 4], labels[i:i + 4]) for i in range(0, len(pics), 4)]
    import numpy as np
    w = max(r.shape[1] for r in rows)
    Image.fromarray(np.concatenate([np.pad(r, ((0, 0), (0, w - r.shape[1]), (0, 0)), constant_values=240)
                                    for r in rows])).save(out)


@op("hands.skin", "change", "N3 again: the grafted hands' colour from another MakeHuman skin picture (its nails, creases and "
    "its light-free tone), re-toned to the body's skin or to a colour given.",
    {"asset": "required", "skin": "optional: a MakeHuman skin folder name", "rgb": "optional: [r, g, b] 0-255 instead of "
     "the body's own tone"}, long=True)
def _hands_skin(inp, who, ctx):
    import numpy as np
    from PIL import Image
    from .hands import template as ht
    rec = store.load(_asset(inp))
    src = store.current_model(rec)
    gst = store.find_stage(rec, "hands.graft")
    old = Image.open(store.stage_dir(rec, gst) / "hand_sheet.png").convert("RGB")
    pic = ht.skin_texture(str(inp.get("skin") or "young_caucasian_female"))
    st, d = _begin(rec, "hands.skin", who, {"skin": pic.name if pic else None, "rgb": inp.get("rgb")}, ht.LICENCE_KEYS)
    try:
        from .geom.meshio import Glb
        g = Glb.load(src)
        mats = g.j.get("materials", [])
        hi = next(i for i, m in enumerate(mats) if m.get("name") == "Hands")
        target = np.asarray(inp["rgb"], float) if inp.get("rgb") else np.median(np.asarray(old).reshape(-1, 3)[::97], 0)
        mh = Image.open(pic).convert("RGB")
        size = old.size[1]
        sheet = Image.new("RGB", old.size)
        for k, side in enumerate(("L", "R")):
            t = ht.load(side)
            u0, v0, u1, v1 = t["skin_uv_box"]
            W_, H_ = mh.size
            crop = np.asarray(mh.crop((int(u0 * W_), int(v0 * H_), int(np.ceil(u1 * W_)), int(np.ceil(v1 * H_))))
                              .resize((size, size), Image.LANCZOS)).astype(float)
            gain = np.clip(target / np.maximum(np.median(crop.reshape(-1, 3)[::31], 0), 1), 0.3, 3)
            sheet.paste(Image.fromarray(np.clip(crop * gain, 0, 255).astype(np.uint8)), (k * size, 0))
        g.replace_image(mats[hi]["pbrMetallicRoughness"]["baseColorTexture"]["index"], sheet)
        g.save(d / "model.glb")
        sheet.save(d / "hand_sheet.png")
    except Exception:
        _fail(rec, d)
        raise
    store.finish_stage(store.load(rec["id"]), st, ctx.get("run_id", ""), {"target_rgb": np.round(target, 1).tolist()})
    return done({"asset": rec["id"], "stage": d.name}, "hands.gate")


@op("hands.poses", "change", "N4: the finger-pose library by rule (relaxed, fist, point, grip_small, grip_medium, grip_large, "
    "flat, spread: curl angles per finger bone measured from straight, spread from the middle finger, the thumb's reach "
    "across the palm), from the body's own skeleton. Added as clips Hands_<pose> (every finger bone's local rotation), "
    "and written as poses.json for body.motions to layer into any motion. Each pose measured: fingers crossing, volume "
    "lost at the knuckles.",
    {"asset": "required"}, long=True)
def _hands_poses(inp, who, ctx):
    from .body import checks, glbedit
    from .hands import poses as hp
    rec = store.load(_asset(inp))
    src = store.current_model(rec)
    s = _skinned(src)
    st, d = _begin(rec, "hands.poses", who, {"poses": list(hp.POSES)}, ["polysmith_finger_poses"])
    try:
        clips = [c for c in hp.clips(s) if c["name"] not in s.clips()]
        prims = _prims_of(s)
        glbedit.write(src, d / "model.glb", prims, add_animations=clips)
        meas = {p: {k: v for k, v in checks.hand_checks(s, p).items() if k != "pose"} for p in hp.POSES}
        pj = {p: {b: [round(float(x), 6) for x in q] for b, q in hp.rotations(s, p).items()} for p in hp.POSES}
        (d / "poses.json").write_text(json.dumps({"_about": "local rotations over the rest, by bone (x y z w)",
                                                  "poses": pj, "rules": hp.POSES}, indent=1), encoding="utf-8")
        _pictures_hands(d / "model.glb", d / "hands_poses.png")
    except Exception:
        _fail(rec, d)
        raise
    res = {"clips": [c["name"] for c in clips], "measured": {p: {"fails": v["fails"],
           "worst_knuckle": max(x["worst_knuckle_volume_lost"] for x in v["sides"].values())} for p, v in meas.items()}}
    store.finish_stage(store.load(rec["id"]), st, ctx.get("run_id", ""), res)
    return done({"asset": rec["id"], "stage": d.name, **res, "picture": str(d / "hands_poses.png")}, "hands.gate")


def _prims_of(s):
    """The skinned mesh's own primitives as they are (for a rewrite that only adds bones or clips)."""
    import numpy as np
    prims = []
    j = s.g.j
    base = 0
    for ni in s.mesh_nodes:
        mesh = j["meshes"][j["nodes"][ni]["mesh"]]
        for prim in mesh["primitives"]:
            n = len(s.g.accessor(prim["attributes"]["POSITION"]))
            sl = slice(base, base + n)
            F = s.g.accessor(prim["indices"]).reshape(-1, 3).astype(np.int64)
            tg = None
            if prim.get("targets"):
                names = (mesh.get("extras") or {}).get("targetNames") or [f"shape{k}" for k in range(len(prim["targets"]))]
                tg = {nm: s.g.accessor(t["POSITION"]).astype(np.float32) for nm, t in zip(names, prim["targets"])}
            prims.append({"mesh": mesh.get("name") or j["nodes"][ni].get("name") or "Body", "P": s.P[sl], "N": s.N[sl],
                          "UV": s.UV[sl], "J": s.J[sl], "W": s.W[sl], "F": F, "material": prim.get("material"),
                          "targets": tg})
            base += n
    return prims


@op("hands.gate", "change", "N5: the gate's Hands set in the engine: fist, point, grip and spread of each hand, from the "
    "back of the hand and the palm's side; relaxed hands in the walk. Measured first: fingers crossing, volume lost at "
    "the knuckles.",
    {"asset": "required", "light": "optional: a light preset (default neutral_studio)"}, long=True)
def _hands_gate(inp, who, ctx):
    from .body import gate_body
    rec = store.load(_asset(inp))
    j = gate_body.run(rec, store.current_model(rec), "hands", str(inp.get("light") or "neutral_studio"), who, _say(ctx))
    return done({"asset": rec["id"], **{k: j[k] for k in ("run", "state", "measurement_fails", "stills")}},
                "look at the stills, then gate.result")


# ------------------------------------------------------------------------------------------------ B2 the head
@op("body.join_head", "change", "B2 for the whole person: the head made in the head asset (Phase 2) put on this person's "
    "body at the collar, by head.join's own steps in its order (build 2b's placement by proportion; the body's own hair "
    "left out of every measure, taken off the shoulders and never a source of weights; a yoke over the shoulders; tone "
    "matched; weights by match and fill; eye bones). A body whose neck and shoulders were clear at take-in (build 4b, "
    "T3) keeps its own shoulders: no hair to take off, no yoke. The head asset is only read; its head's weights are "
    "head.join's, never made again.",
    {"asset": "required", "head_asset": "optional (default the one named in body.new)",
     "collar_share": "optional (head.join's default)",
     "placement": "optional: proportion (default, build 2b) or chin (the old placement, kept for the test)",
     "proportions": "optional: realistic, heroic or as_made (default the person's, else the head's)"}, long=True)
def _body_join_head(inp, who, ctx):
    import numpy as np
    from PIL import Image
    from . import blender
    from . import ops_head as oh
    from .head import bake as hb, export as hx, join as hj, landmarks as lmk, template as tm
    rec = store.load(_asset(inp))
    pr = _person(rec)
    hid = str(inp.get("head_asset") or pr.get("head_asset") or "")
    if not hid:
        raise store.StoreError("no head asset: give head_asset (a head made by recipe.head_only or its stages)")
    hrec = store.load(hid)
    h = oh._head(hrec)
    body_p = store.current_model(rec)
    t = tm.load(h["template"])
    vid, _ = oh._tpl_vid(t, _say(ctx))
    src_st, state = oh._latest_state(hrec)
    take = (pr.get("take_in_corrected") or pr.get("take_in") or {})
    clear = bool((take.get("hair") or {}).get("clear"))
    params = {"head_asset": hid, "head_stage": store.stage_dir(hrec, src_st).name,
              "collar_share": float(inp.get("collar_share") or 0.15),
              "placement": str(inp.get("placement") or "proportion"),
              "proportions": str(inp.get("proportions") or rec.get("proportions") or hrec.get("proportions")
                                 or "realistic"),
              "neck_and_shoulders": "clear at take-in: its own shoulders kept" if clear else "hair: taken off, a yoke"}
    st, d = _begin(rec, "body.join_head", who, params, ["blender", "robust_skin_weights_transfer", t["licence_key"]])
    say = _say(ctx)
    try:
        # head.join's own steps, in its order (polysmith\head\join.py and ops_head._head_join, build 2b), on this
        # person's current body; the head asset is only read
        body = hj.body_skin(body_p)
        fit_st = oh._head_state_stage(hrec, ("head.fit",))
        clean = None
        if fit_st is not None and (store.stage_dir(hrec, fit_st) / "aligned_template.npy").is_file():
            clean = np.load(store.stage_dir(hrec, fit_st) / "aligned_template.npy").astype(np.float64)
        # the body's own hair: left out of every measure of its neck and chin, taken off the shoulders, never a source
        # of weights. Build 4b, T3: a body that arrived with its neck and shoulders clear has none to take off, and
        # keeps its own shoulders (no yoke)
        hair = hj.body_hair(body) if not clear else {"face": np.zeros(len(body["F"]), bool),
                                                     "why": "its neck and shoulders were clear at take-in"}
        hairv = np.zeros(len(body["P"]), bool)
        hairv[body["F"][hair["face"]].ravel()] = True
        body_m = {**body, "P": body["P"][~hairv]} if hairv.any() and (~hairv).sum() > 1000 else body
        Pn = body["P"][~hairv] if hairv.any() else body["P"]
        hjn = hj.find_joint(body["names"], "Head")
        hjp = body["joints"][hjn] if hjn else Pn[np.argmax(Pn[:, 1])]
        near_axis = Pn[np.hypot(Pn[:, 0] - hjp[0], Pn[:, 2] - hjp[2]) < 0.15]
        own_crown = float((near_axis if len(near_axis) else Pn)[:, 1].max())
        from .body import proportions as bp
        arms = [body["joints"][a] for a in (hj.find_joint(body["names"], "LeftArm"),
                                            hj.find_joint(body["names"], "RightArm")) if a]
        shoulders = bp.shoulder_tops(body["P"], arms, body["F"][~hair["face"]]) if len(arms) == 2 else None
        pl = hj.plan(body_m, state, t, vid, params["collar_share"], hj.IPD_M, P_clean=clean,
                     placement=params["placement"], prof=params["proportions"], own_crown_y=own_crown,
                     shoulders_y=shoulders)
        say(f"body.join_head: collar at {pl['collar_y']:.3f} m, head scale {pl['scale']:.4f}, {pl['placed_by']}")
        if clear:
            cap = {"made": False, "why": "its neck and shoulders were clear at take-in: its own shoulders kept",
                   "drop": np.zeros(len(body["F"]), bool)}
        else:
            cap = hj.shoulder_cap(body, hair["face"], pl["P"], t, pl["cut_y"])
            if cap["made"]:
                pl["P"] = cap["P_head"]
        say(f"body.join_head: shoulders: {'yoke made' if cap['made'] else 'no yoke: ' + cap['why']}, "
            f"{int(cap['drop'].sum())} body faces taken off, the body's hair: {hair.get('why')}")
        body_w = body
        if hairv.any():
            Pw = body["P"].copy()
            Pw[hairv, 0] += 1000.0
            body_w = {**body, "P": Pw}
        wt = hj.head_weights(body_w, pl["P"], t, t["meshes"], pl["neck_joint"], pl["head_joint"], pl["collar_y"])
        placed = {**state, "P": pl["P"], "shapes": pl["shapes"], "eye_centres": pl["eye_centres"]}
        base = (state.get("textures") or {}).get("base")
        tone = {"matched": False}
        if base is not None:
            W, H = base.size
            tx = hb.texel_map(t, W, H)
            jaw_y = float(pl["P"][vid[lmk.NAMED["chin"]], 1]) if vid[lmk.NAMED["chin"]] >= 0 else pl["collar_y"] + 0.06
            arr, tone = hj.tone_match(np.asarray(base.convert("RGB")), t, pl["P"], tx, body, pl["collar_y"], jaw_y,
                                      skip_v=hairv)
            placed["textures"] = {**state["textures"], "base": Image.fromarray(arr)}
        keep = ~(pl["P"][t["F"]][:, :, 1] < pl["cut_y"]).all(1)
        hx.write(t, placed, d / "head_placed.glb", include_shapes=True, keep_face=keep)
        cen_b = body["P"][body["F"]].mean(1)
        jj = {"collar_y": pl["collar_y"], "head_joint": pl["head_joint"], "neck_joint": pl["neck_joint"],
              "eye_centres": pl["eye_centres"],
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
        _fail(rec, d)
        raise
    res = {"head_asset": hid, "collar_m": round(pl["collar_y"], 4), "head_scale": round(pl["scale"], 4),
           "placed_by": pl["placed_by"], "placement": pl["placement"], "placement_numbers": pl["placement_numbers"],
           "level": pl["level"], "proportions": params["proportions"], "own_crown_m": round(own_crown, 4),
           "weights": {"matched": wt["matched"], "filled": wt["filled"]}, "tone": tone,
           "body_hair": {k: v for k, v in hair.items() if k != "face"},
           "shoulders": {k: v for k, v in cap.items() if k not in ("drop", "V", "F", "W", "uv_face", "P_head")},
           "blender": {k: v for k, v in res_b.items() if not k.startswith("_")},
           # build F, G1: how the head file was laid on the body (p -> ((p - pivot) R^T + pivot) s + T), for what rides
           # on the head's frame (the hair) to be laid the same way
           "place": {"scale": float(pl["scale"]), "translation": [float(x) for x in pl["translation"]],
                     "level_rotation": pl.get("level_rotation"), "level_pivot": pl.get("level_pivot")}}
    store.finish_stage(store.load(rec["id"]), st, ctx.get("run_id", ""), res)
    return done({"asset": rec["id"], "stage": d.name, **res}, "body.weights, or body.gate")


# ------------------------------------------------------------------------------------------------ B3 atlas
@op("body.atlas", "change", "B3: one texture sheet for the body's materials, each material its own column; the head and "
    "the hands given more of the sheet than their size (shares by role: head 3, hands 2, the rest 1, each times the "
    "square root of its surface). Before a rigger (which keeps one material) on an unskinned model: RPG_Forge's proven "
    "sheet (copied). On a skinned person, the Body mesh's materials are put on one sheet and the head keeps its own "
    "meshes and materials (skin, eyes and teeth need their own).",
    {"asset": "required", "shares": "optional: one share per material, in material order",
     "height": "optional: the sheet's height in pixels (default the largest texture's, at most 4096)"}, long=True)
def _body_atlas(inp, who, ctx):
    from .body import atlas, atlas_more
    rec = store.load(_asset(inp))
    src = store.current_model(rec)
    st, d = _begin(rec, "body.atlas", who, {"shares": inp.get("shares")}, ["rpg_forge"])
    try:
        try:
            _skinned(src)
            skinned = True
        except ValueError:
            skinned = False
        if skinned:
            r = atlas_more.sheet_skinned(src, d / "model.glb", inp.get("shares"), inp.get("height"))
        else:
            shares = inp.get("shares") or atlas_more.shares_by_role(src)
            r = atlas.sheet(src, d / "model.glb", shares, inp.get("height"))
    except Exception:
        _fail(rec, d)
        raise
    store.finish_stage(store.load(rec["id"]), st, ctx.get("run_id", ""), r)
    return done({"asset": rec["id"], "stage": d.name, **r}, "body.rig (a body with no skeleton), else body.weights")


# ------------------------------------------------------------------------------------------------ B4 rig
@op("body.rig", "change", "B4: a skeleton and first weights from a rigger, carried onto our own mesh by match and fill "
    "(copied where the two surfaces lie close and face the same way, solved smoothly in between); the rigger's mesh is "
    "never kept. route comfy: Make-It-Animatable (rigger mia) or UniRig (unirig) on a ComfyUI that has the "
    "ComfyUI-UniRig pack, sent only with send: true and only when the card is free. route file: a rigged .glb or .fbx "
    "from anywhere (SkinTokens, Puppeteer, any tool).",
    {"asset": "required", "route": "required: comfy | file", "rigger": "optional: mia | unirig | skintokens | puppeteer "
     "| other (default mia)", "file": "route file: the rigged model", "send": "route comfy: true to send the job",
     "wait": "optional: wait for the card"}, long=True)
def _body_rig(inp, who, ctx):
    from .body import rig as br
    rec = store.load(_asset(inp))
    src = store.current_model(rec)
    route = str(inp["route"])
    rigger = str(inp.get("rigger") or "mia")
    keys = br.LICENCE_KEYS.get(rigger, ["rigger_other"])   # an unknown rigger: unread, blocks export until read
    if route == "file":
        f = Path(str(inp.get("file") or ""))
        if not f.is_file():
            raise store.StoreError(f"file: no rigged model at {f}")
        rigged = f
    elif route == "comfy":
        if not inp.get("send"):
            raise store.StoreError("route comfy sends a rigging job to a ComfyUI: say send: true to send it (the owner's yes)")
        rigged = _rig_on_comfy(rec, src, rigger, who, ctx, bool(inp.get("wait")))
    else:
        raise store.StoreError("route: comfy or file")
    st, d = _begin(rec, "body.rig", who, {"route": route, "rigger": rigger, "file": str(rigged)},
                   keys + ["robust_skin_weights_transfer"] + (["blender"] if rigged.suffix.lower() != ".glb" else []))
    try:
        g = rigged
        if rigged.suffix.lower() != ".glb":
            from . import blender
            blender.run("to_glb.py", ["--in", str(rigged), "--to", str(d / "rigged.glb")], d / "_run", name="to_glb", who=who)
            g = d / "rigged.glb"
        else:
            shutil.copyfile(rigged, d / "rigged.glb")
        r = br.carry(src, d / "rigged.glb", d / "model.glb")
    except Exception:
        _fail(rec, d)
        raise
    store.finish_stage(store.load(rec["id"]), st, ctx.get("run_id", ""), r)
    return done({"asset": rec["id"], "stage": d.name, **r}, "body.weights")


def _rig_on_comfy(rec, src, rigger, who, ctx, wait):
    from . import settings
    from .body import rig as br
    from .comfy.queue import Polite
    from .ops_things import _card_free_or_refuse, _ready_connection
    ability = br.RIGGERS.get(rigger)
    if not ability:
        raise store.StoreError(br.KNOWN_ELSEWHERE.get(rigger, f"no ComfyUI route for {rigger!r}"))
    conn, why = _ready_connection(ability)
    if not conn:
        raise store.StoreError(f"no ComfyUI is ready for {ability}: {why}")
    if not conn.get("folder"):
        raise store.StoreError(f"{conn['name']}: the rigging pack reads the body from ComfyUI's own input folder; give the "
                               "connection's folder in the settings (ComfyUI on this computer)")
    body_id = f"polysmith_{rec['id']}"
    inbox = paths.ensure(Path(conn["folder"]) / "input" / "3d")
    shutil.copyfile(src, inbox / f"{body_id}.glb")
    pol = Polite(conn, settings.load(), say=_say(ctx))
    _card_free_or_refuse(conn, pol, wait)
    t0 = time.time()
    pol.run(br.build_request(body_id, rigger), f"rig {rec['id']} ({rigger})", timeout_sec=3600)
    outdir = Path(conn.get("output_folder") or Path(conn["folder"]) / "output")
    cands = sorted((p for p in outdir.rglob(f"{body_id}__{rigger}*.fbx") if p.stat().st_mtime > t0 - 5),
                   key=lambda p: p.stat().st_mtime)
    if not cands:
        raise store.StoreError(f"the rigger finished but no {body_id}__{rigger}*.fbx turned up in {outdir}")
    return cands[-1]


@op("body.rig_compare", "change", "The rigger comparison (section 5.4): each rigger's result carried onto our own mesh and "
    "measured in the body set's poses (volume lost at elbows, knees, shoulders; parts crossing) and the hands' fist; "
    "the table kept and the best named. A rigger is only a source of a skeleton and first weights: the winner's carried "
    "model becomes the stage.",
    {"asset": "required", "files": "required: {rigger: rigged file} (each from body.rig's routes or brought)"}, long=True)
def _body_rig_compare(inp, who, ctx):
    from .body import rig as br
    rec = store.load(_asset(inp))
    src = store.current_model(rec)
    files = {str(k): Path(str(v)) for k, v in dict(inp["files"]).items()}
    for k, v in files.items():
        if not v.is_file():
            raise store.StoreError(f"{k}: no file at {v}")
    keys = sorted({x for k in files for x in br.LICENCE_KEYS.get(k, ["rigger_other"])})
    st, d = _begin(rec, "body.rig_compare", who, {"riggers": list(files)}, keys + ["robust_skin_weights_transfer"])
    try:
        carried = {}
        for k, f in files.items():
            g = f
            if f.suffix.lower() != ".glb":
                from . import blender
                blender.run("to_glb.py", ["--in", str(f), "--to", str(d / f"{k}_rigged.glb")], d / f"_run_{k}",
                            name="to_glb", who=who)
                g = d / f"{k}_rigged.glb"
            c = br.carry(src, g, d / f"{k}_carried.glb")
            carried[k] = {"glb": d / f"{k}_carried.glb", "filled_share": c["filled_share"]}
        cmp = br.compare(carried)
        if not cmp["best"]:
            raise store.StoreError("no rigger's result could be measured")
        shutil.copyfile(carried[cmp["best"]]["glb"], d / "model.glb")
        (d / "comparison.json").write_text(json.dumps(cmp, indent=1, default=str), encoding="utf-8")
    except Exception:
        _fail(rec, d)
        raise
    store.finish_stage(store.load(rec["id"]), st, ctx.get("run_id", ""), cmp)
    return done({"asset": rec["id"], "stage": d.name, **cmp}, "body.weights")


@op("body.weights_transfer", "change", "B4 for any other surface: loose clothing, a hair shell or an accessory (a .glb) "
    "takes its weights from the person's body by match and fill and is added to the person as its own skinned mesh.",
    {"asset": "required", "file": "required: the surface (.glb), in the person's place and size",
     "mesh_name": "optional: its mesh's name (default its file name)", "dist_share": "optional (0.012 of the height)",
     "angle_deg": "optional (35)"}, long=True)
def _body_wtransfer(inp, who, ctx):
    import numpy as np
    from .body import glbedit, weights as bw
    from .geom.meshio import Glb
    rec = store.load(_asset(inp))
    src = store.current_model(rec)
    f = Path(str(inp["file"]))
    if not f.is_file():
        raise store.StoreError(f"file: nothing at {f}")
    s = _skinned(src)
    st, d = _begin(rec, "body.weights_transfer", who, {"file": f.name}, ["robust_skin_weights_transfer"])
    try:
        m = Glb.load(f).mesh()
        nj = len(s.joints)
        h = float(np.ptp(s.P[:, 1]))
        r = bw.match_and_fill(s.P, s.F, bw.dense(s.J, s.W, nj), m["P"], m["F"], float(inp.get("dist_share") or 0.012) * h,
                              float(inp.get("angle_deg") or 35))
        J4, W4 = glbedit.dense_to_j4(r["W"], np.arange(nj))
        prims = _prims_of(s)
        from .body.rig import _textures
        mats_new = _textures(f)
        base_mats = json.loads(json.dumps(s.g.j.get("materials", [])))
        off = len(base_mats)
        name = str(inp.get("mesh_name") or f.stem)
        for mi in np.unique(m["face_material"]):
            Fm = m["F"][m["face_material"] == mi]
            u = np.unique(Fm)
            re = -np.ones(len(m["P"]), np.int64)
            re[u] = np.arange(len(u))
            prims.append({"mesh": name, "P": m["P"][u], "N": None if m.get("N") is None else m["N"][u],
                          "UV": None if m.get("UV") is None else m["UV"][u], "J": J4[u], "W": W4[u], "F": re[Fm],
                          "material": off + int(max(mi, 0))})
        glbedit.write(src, d / "model.glb", prims, materials=base_mats + mats_new)
    except Exception:
        _fail(rec, d)
        raise
    res = {k: r[k] for k in ("matched", "filled", "welded_vertices")}
    store.finish_stage(store.load(rec["id"]), st, ctx.get("run_id", ""), res)
    return done({"asset": rec["id"], "stage": d.name, **res}, "body.weights")


# ------------------------------------------------------------------------------------------------ B5 weights
@op("body.weights", "change", "B5: template parts keep their own tested weights (the grafted hands; the head's, from head.join); "
    "a band round them is solved smoothly between them and the rest; the rest lightly smoothed. refine: true also "
    "refines the rest by pose-interpolation smoothness (pairs of random poses; the skin at their midpoint pose pulled "
    "to the average of the two posed skins; per vertex, convex, held near the rigger's weights): off until its patent "
    "look is settled (two United States patents claim weight optimisation by sampling skeletal poses; claims unread). "
    "Measured in the body set's poses before and after; kept only if no joint loses more volume than before.",
    {"asset": "required", "refine": "optional: true for the pose-interpolation refinement (off by default)",
     "pairs": "optional: pose pairs (12)", "range_deg": "optional: each joint's random turn (50)",
     "prior": "optional: how near the rigger's weights to stay (0.5)"}, long=True)
def _body_weights(inp, who, ctx):
    import numpy as np
    from .body import checks, glbedit, weights as bw
    rec = store.load(_asset(inp))
    src = store.current_model(rec)
    s = _skinned(src)
    params = {"pairs": int(inp.get("pairs") or 12), "range_deg": float(inp.get("range_deg") or 50),
              "prior": float(inp.get("prior") or 0.5), "refine": bool(inp.get("refine"))}
    st, d = _begin(rec, "body.weights", who, params, ["polysmith_body_weights", "robust_skin_weights_transfer",
                                                      "polysmith_body_takein"]
                   + (["polysmith_pis_refine"] if params["refine"] else []))
    try:
        nj = len(s.joints)
        Wd = bw.dense(s.J, s.W, nj)
        held = _held_vertices(s)
        say = _say(ctx)
        say(f"body.weights: {int(held.sum())} vertices held (template parts)")
        # build 4b, T4: weights reaching across the body dropped (a hip pouch carried by the forearm that hung beside
        # it in the A-pose), and each small separate rigid piece (a holster, a buckle) given its one bone
        from .body import takein as ti
        fw = ti.far_weights(s, Wd, keep=held)
        Wd = fw["W"]
        stiff = []
        for pc in ti.stiff_pieces(s):
            v = pc["vertices"][~held[pc["vertices"]]]
            if len(v):
                Wd[v] = 0.0
                Wd[v, pc["bone"]] = 1.0
                stiff.append({"vertices": int(len(v)), "bone": s.bone_names()[pc["bone"]], "size_m": pc["size_m"]})
        say(f"body.weights: {fw['vertices']} vertices' weights reaching across the body dropped "
            f"({', '.join(fw['pairs']) or 'none'}); {len(stiff)} stiff pieces given one bone")
        W1 = bw.seam_blend(s.F, s.P, Wd, held)
        r = bw.pis_refine(s, W1, held, params["pairs"], params["range_deg"], params["prior"]) if params["refine"] \
            else {"W": W1, "refined": 0, "mean_change": None}
        W2 = bw.laplacian_smooth(s.F, s.P, r["W"], held, iters=2)
        W2 = ti.far_weights(s, W2, keep=held)["W"]      # the smoothing spreads a far bone back from its neighbours
        J4, W4 = glbedit.dense_to_j4(W2, np.arange(nj))
        prims = _prims_of(s)
        base = 0
        for p in prims:
            n = len(p["P"])
            p["J"], p["W"] = J4[base:base + n], W4[base:base + n]
            base += n
        glbedit.write(src, d / "_candidate.glb", prims)
        before = {p: checks.body_checks(s, p)["worst_volume_lost"] for p in checks.BODY_POSES}
        s2 = _skinned(d / "_candidate.glb")
        after = {p: checks.body_checks(s2, p)["worst_volume_lost"] for p in checks.BODY_POSES}
        worse = [p for p in before if after[p] > before[p] + 0.01]
        if worse:
            # the rigger's weights, with only the across-the-body weights and the stiff pieces mended
            J4, W4 = glbedit.dense_to_j4(Wd, np.arange(nj))
            prims = _prims_of(s)
            base = 0
            for p in prims:
                n = len(p["P"])
                p["J"], p["W"] = J4[base:base + n], W4[base:base + n]
                base += n
            glbedit.write(src, d / "model.glb", prims)
            kept = f"the rigger's weights kept (mended only across the body): the refined ones lost more volume in " \
                   f"{', '.join(worse)}"
        else:
            shutil.copyfile(d / "_candidate.glb", d / "model.glb")
            kept = "refined weights kept"
        store.move_aside(rec["id"], d / "_candidate.glb", "weights_candidate")
    except Exception:
        _fail(rec, d)
        raise
    res = {"held_vertices": int(held.sum()), "refined": r["refined"], "mean_change": r.get("mean_change"),
           "across_the_body": {k: v for k, v in fw.items() if k != "W"}, "stiff_pieces": stiff,
           "worst_volume_lost_before": before, "worst_volume_lost_after": after, "kept": kept}
    store.finish_stage(store.load(rec["id"]), st, ctx.get("run_id", ""), res)
    return done({"asset": rec["id"], "stage": d.name, **res}, "body.correctives (principal tier)")


def _held_vertices(s):
    """The template parts' vertices: the grafted hands' primitive (its material is named Hands) and any head mesh."""
    import numpy as np
    held = np.zeros(len(s.P), bool)
    mats = s.g.j.get("materials", [])
    j = s.g.j
    base = 0
    for ni in s.mesh_nodes:
        mesh = j["meshes"][j["nodes"][ni]["mesh"]]
        for prim in mesh["primitives"]:
            n = len(s.g.accessor(prim["attributes"]["POSITION"]))
            mi = prim.get("material")
            name = (mats[mi].get("name") if mi is not None and mi < len(mats) else "") or ""
            mesh_name = mesh.get("name") or j["nodes"][ni].get("name") or ""
            if name == "Hands" or mesh_name in ("Head", "Eye_L", "Eye_R", "Teeth", "Tongue"):
                held[base:base + n] = True
            base += n
    return held


# ------------------------------------------------------------------------------------------------ B5b correctives
@op("body.correctives", "change", "B5b (principal tier): twist bones in each forearm and thigh (half the hand's or leg's "
    "turn about the limb's line), then helper bones at elbows, knees and shoulders fitted from examples: the body posed "
    "under dual-quaternion skinning (the deformer that keeps a bent limb's volume), helper bones and their weights "
    "fitted to reproduce those shapes, each helper's motion a linear rule of the joint's rotation. Bones, weights and "
    "every clip's tracks written into the person; correctives.json and the engine-side script beside it.",
    {"asset": "required", "joints": "optional: [elbow, knee, shoulder]", "helpers": "optional: per joint (2)",
     "twist_share": "optional (0.5)"}, long=True)
def _body_correctives(inp, who, ctx):
    import numpy as np
    from .body import correctives as bc, glbedit, weights as bw
    from .body.skinned import mat_quat
    rec = store.load(_asset(inp))
    if rec.get("tier") not in ("principal", "film"):
        raise store.StoreError("correctives are for principal and film people (plan section 5.4)")
    src = store.current_model(rec)
    s = _skinned(src)
    joints = tuple(inp.get("joints") or ("elbow", "knee", "shoulder"))
    params = {"joints": list(joints), "helpers": int(inp.get("helpers") or 2),
              "twist_share": float(inp.get("twist_share") or bc.TWIST_SHARE)}
    st, d = _begin(rec, "body.correctives", who, params, ["polysmith_correctives"])
    try:
        nj = len(s.joints)
        Wd = bw.dense(s.J, s.W, nj)
        tw = bc.twist_bones(s, Wd, params["twist_share"])
        fold = {b["column"]: s.bone_names().index(b["parent"]) for b in tw["bones"]}
        hb = bc.fit_helpers(s, tw["W"], joints, params["helpers"], fold=fold)
        Wall = hb["W"]
        new = tw["bones"] + hb["helpers"]
        J4, W4 = glbedit.dense_to_j4(Wall, np.arange(Wall.shape[1]))
        prims = _prims_of(s)
        base = 0
        for p in prims:
            n = len(p["P"])
            p["J"], p["W"] = J4[base:base + n], W4[base:base + n]
            base += n
        extra = _corrective_tracks(s, tw, hb, new)
        glbedit.write(src, d / "model.glb", prims, new_bones=[{k: b[k] for k in ("name", "parent", "head")} for b in new],
                      extra_channels=extra)
        rules = {"_about": "Correctives (plan section 9.2): each twist and helper bone, the joint it watches and the rule "
                           "from that joint's rotation to its place and turn. Baked into every clip of the .glb; "
                           "polysmith_correctives.gd applies the same rules at run time for motions made later.",
                 "twist": tw["rules"], "helpers": hb["rules"],
                 "bones": [{k: b[k] for k in ("name", "parent", "head")} for b in new]}
        (d / "correctives.json").write_text(json.dumps(rules, indent=1, default=str), encoding="utf-8")
        shutil.copyfile(paths.root() / "gate" / "polysmith_correctives.gd", d / "polysmith_correctives.gd")
    except Exception:
        _fail(rec, d)
        raise
    res = {"twist_bones": [b["name"] for b in tw["bones"]], "helper_bones": [b["name"] for b in hb["helpers"]],
           "fit": hb["report"]}
    store.finish_stage(store.load(rec["id"]), st, ctx.get("run_id", ""), res)
    return done({"asset": rec["id"], "stage": d.name, **res}, "body.gate")


def _corrective_tracks(s, tw, hb, new):
    """Every clip: the twist and helper bones' local motion, by their rules, at the clip's own key times (at most 120)."""
    import numpy as np
    from .body import correctives as bc
    from .body.skinned import axis_angle, mat_quat, quat_mat, quat_mul
    out = {}
    conj = np.array([-1, -1, -1, 1.0])
    helpers = []
    for rule, bone in zip(hb["rules"], hb["helpers"]):
        Wp_rest = s.rest_world()[bone["parent"]]
        H0 = np.array(Wp_rest)
        H0[:3, 3] = bone["head"]
        P0 = np.eye(4)
        P0[:3, 3] = rule.get("pivot", [0, 0, 0])
        helpers.append((rule, bone, np.asarray(rule["coef"]), np.linalg.inv(Wp_rest) @ P0, np.linalg.inv(P0) @ H0))
    watched = {s.by_name[r["watches"]] for r in tw["rules"]} | {s.by_name[r["watches"]] for r in hb["rules"]}
    rest_q = {i: np.asarray(s.nodes[i].get("rotation", [0, 0, 0, 1]), float) for i in watched}
    for clip, chans in s.anims.items():
        times = sorted({float(t) for (_, path, ts, _, _) in chans if path == "rotation" for t in ts}) or [0.0]
        if len(times) > 120:
            times = list(np.linspace(times[0], times[-1], 120))
        vals = {b["name"]: {"r": [], "t": []} for b in new}
        for t in times:
            trs = s._trs(clip, t)
            loc = {i: quat_mul(rest_q[i] * conj, trs[i][1]) for i in watched}
            for rule, bone in zip(tw["rules"], tw["bones"]):
                q = bc.twist_rotation(s, rule, loc[s.by_name[rule["watches"]]], bone["parent"])
                vals[bone["name"]]["r"].append(q.tolist())
            for rule, bone, coef, inv_p, H0 in helpers:
                y = bc.clamp_rule(bc._features(loc[s.by_name[rule["watches"]]]) @ coef)
                ang = float(np.linalg.norm(y[3:]))
                q = axis_angle(y[3:] / max(ang, 1e-12), np.degrees(ang)) if ang > 1e-9 else np.array([0, 0, 0, 1.0])
                rel = np.eye(4)
                rel[:3, :3] = quat_mat(q)
                rel[:3, 3] = y[:3]
                local = inv_p @ rel @ H0
                R = local[:3, :3] / np.linalg.norm(local[:3, :3], axis=0, keepdims=True)
                vals[bone["name"]]["t"].append(local[:3, 3].tolist())
                vals[bone["name"]]["r"].append(mat_quat(R).tolist())
        ch = []
        for b in new:
            v = vals[b["name"]]
            if v["t"]:
                ch.append({"node": b["name"], "path": "translation", "times": times, "values": v["t"]})
            ch.append({"node": b["name"], "path": "rotation", "times": times, "values": v["r"]})
        out[clip] = ch
    return out


# ------------------------------------------------------------------------------------------------ B6 bones
@op("body.bones", "change", "B6: cloth chains where an entry asks (a cape, a coat's tails, a long skirt's panels: a chain of "
    "bones down a region, its vertices weighted along it) and the sway resource for the engine's spring-bone node "
    "(each chain's stiffness, drag and gravity, and the colliders). Eye bones come from the head join; hair chains from "
    "the hair lab (Phase 3). Nothing is added to the humanoid set.",
    {"asset": "required", "chains": "required: [{\"name\": \"Cape\", \"region\": {\"mark\": name} | {\"below_hips_m\": 0.1}, "
     "\"links\": 4, \"stiffness\": 0.5, \"drag\": 0.4, \"gravity\": 0.3}]"}, long=True)
def _body_bones(inp, who, ctx):
    import numpy as np
    from .body import bake_sim, glbedit, weights as bw
    rec = store.load(_asset(inp))
    src = store.current_model(rec)
    s = _skinned(src)
    chains = list(inp["chains"])
    st, d = _begin(rec, "body.bones", who, {"chains": chains}, ["polysmith_cloth_chains"])
    try:
        nj = len(s.joints)
        Wd = bw.dense(s.J, s.W, nj)
        names = s.bone_names()
        hips = next(n for n in names if n.lower().endswith("hips"))
        new, sway = [], {"chains": [], "colliders": []}
        cols = []
        for c in chains:
            region = _region(rec, s, c.get("region") or {})
            idx = np.nonzero(region)[0]
            if len(idx) < 20:
                raise store.StoreError(f"chain {c.get('name')}: its region holds {len(idx)} vertices")
            top, bot = s.P[idx][:, 1].max(), s.P[idx][:, 1].min()
            links = int(c.get("links") or 4)
            ys = np.linspace(top, bot, links + 1)
            cx = s.P[idx].mean(0)
            prev = hips
            for k in range(links):
                nm = f"{c['name']}_{k + 1:02d}"
                head = np.array([cx[0], ys[k], cx[2]])
                new.append({"name": nm, "parent": prev, "head": head.tolist()})
                prev = nm
            # weights along the chain (smooth, the top band kept on the body)
            t = (top - s.P[idx][:, 1]) / max(top - bot, 1e-6) * links
            Wc = np.zeros((len(idx), links))
            for k in range(links):
                Wc[:, k] = np.clip(1 - np.abs(t - k - 0.5), 0, 1)
            band = np.clip(t / 0.5, 0, 1)
            Wc *= band[:, None]
            keep_body = 1 - Wc.sum(1, keepdims=True).clip(0, 1)
            cols.append((idx, Wc, keep_body))
            sway["chains"].append({"name": c["name"], "bones": [b["name"] for b in new[-links:]],
                                   "stiffness": float(c.get("stiffness", 0.5)), "drag": float(c.get("drag", 0.4)),
                                   "gravity": float(c.get("gravity", 0.3))})
        W = np.hstack([Wd, np.zeros((len(Wd), len(new)))])
        off = nj
        for idx, Wc, keep_body in cols:
            W[idx, :nj] *= keep_body
            W[idx, off:off + Wc.shape[1]] = Wc
            off += Wc.shape[1]
        for side in ("Left", "Right"):
            for b, r in (("UpLeg", 0.08), ("Leg", 0.06)):
                full = next((n for n in names if n.endswith(side + b)), None)
                if full:
                    sway["colliders"].append({"bone": full, "kind": "capsule", "radius_m": r})
        J4, W4 = glbedit.dense_to_j4(W, np.arange(W.shape[1]))
        prims = _prims_of(s)
        base = 0
        for p in prims:
            n = len(p["P"])
            p["J"], p["W"] = J4[base:base + n], W4[base:base + n]
            base += n
        glbedit.write(src, d / "model.glb", prims, new_bones=new)
        (d / "sway.json").write_text(json.dumps(sway, indent=1), encoding="utf-8")
    except Exception:
        _fail(rec, d)
        raise
    res = {"bones": [b["name"] for b in new], "sway": "sway.json"}
    store.finish_stage(store.load(rec["id"]), st, ctx.get("run_id", ""), res)
    return done({"asset": rec["id"], "stage": d.name, **res}, "body.motions")


def _region(rec, s, spec: dict):
    """A garment's region: a mesh of its own ({"mesh": name}: a cape pinned on by the forge), a lifted mark (its triangles'
    vertices, matched by position) or a rule."""
    import numpy as np
    from .body import bake_sim
    if spec.get("mesh"):
        j = s.g.j
        out = np.zeros(len(s.P), bool)
        base = 0
        found = False
        for ni in s.mesh_nodes:
            mesh = j["meshes"][j["nodes"][ni]["mesh"]]
            names = {j["nodes"][ni].get("name"), mesh.get("name")}
            for prim in mesh["primitives"]:
                n = len(s.g.accessor(prim["attributes"]["POSITION"]))
                if spec["mesh"] in names:
                    out[base:base + n] = True
                    found = True
                base += n
        if not found:
            raise store.StoreError(f"no skinned mesh named {spec['mesh']!r} in the person")
        return out
    if spec.get("mark"):
        m = (rec.get("marks") or {}).get(spec["mark"])
        if not m or not m.get("lifted"):
            raise store.StoreError(f"no lifted mark {spec['mark']!r} on {rec['id']} (mark.views, mark.add, mark.lift)")
        from .geom.meshio import Glb
        g = Glb.load(store.folder(rec["id"]) / m["lifted"]["model"]) if m["lifted"].get("model") else None
        tris = np.asarray(m["lifted"]["triangles"], np.int64)
        P = (g.mesh()["P"] if g else s.P)
        F = (g.mesh()["F"] if g else s.F)
        pts = P[np.unique(F[tris])]
        from scipy.spatial import cKDTree
        dd, _ = cKDTree(pts).query(s.P)
        return dd < 1e-4
    return bake_sim.region_rule(s, float(spec.get("below_hips_m", 0.10)))


# ------------------------------------------------------------------------------------------------ B6 wear
@op("body.wear", "change", "A garment made apart (a cape, cloak or long coat hanging flat on a stand) hung on the person "
    "as a skinned mesh of its own: scaled to the shoulders, hung behind the back, its top band pinned to the collar and "
    "shoulder bones, the rest following the upper spine a little (RPG_Forge's proven step, copied). body.bake_sim then "
    "simulates it over a motion (region {\"mesh\": its name}).",
    {"asset": "required", "file": "required: the garment (.glb)", "name": "optional: its mesh's name (default its file's)",
     "pin": "optional: bones to pin to (default shoulder.L,shoulder.R,neck)", "share": "optional: the pinned band's share "
     "of its height (0.14)"}, long=True)
def _body_wear(inp, who, ctx):
    from . import blender
    rec = store.load(_asset(inp))
    src = store.current_model(rec)
    f = Path(str(inp["file"]))
    if not f.is_file():
        raise store.StoreError(f"file: no garment at {f}")
    name = str(inp.get("name") or f.stem)
    params = {"file": f.name, "name": name, "pin": str(inp.get("pin") or "shoulder.L,shoulder.R,neck"),
              "share": float(inp.get("share") or 0.14)}
    st, d = _begin(rec, "body.wear", who, params, ["blender", "rpg_forge"])
    try:
        shutil.copyfile(f, d / "garment.glb")
        res = blender.run("body_wear.py", [str(src), str(d / "garment.glb"), str(d / "model.glb"), "--pin", params["pin"],
                                           "--share", str(params["share"]), "--name", name], d / "_run", name="wear",
                          who=who, say=_say(ctx))
        s = _skinned(d / "model.glb")
        reg = _region(rec, s, {"mesh": name})
        import numpy as np
        size = (np.ptp(s.P[reg], axis=0) if reg.any() else np.zeros(3)).round(3).tolist()
        if reg.sum() < 50 or max(size) < 0.2:
            raise store.StoreError(f"the garment came out {size} m across: not hung (see {d / '_run'})")
    except Exception:
        _fail(rec, d)
        raise
    out = {k: v for k, v in res.items() if not k.startswith("_")}
    out["garment_size_m"] = size
    store.finish_stage(store.load(rec["id"]), st, ctx.get("run_id", ""), out)
    return done({"asset": rec["id"], "stage": d.name, **out}, f"body.bake_sim with region {{\"mesh\": \"{name}\"}}")


# ------------------------------------------------------------------------------------------------ B6b bake_sim
@op("body.bake_sim", "change", "B6b: one motion of a long garment simulated as cloth in Blender (the band where it meets the "
    "body pinned to the skeleton, the rest of the body colliding) and turned by Dem Bones (EA SEED, BSD 3-Clause; the "
    "library only, built by build_dembones.bat) into extra bones, weights and that motion's tracks; every other motion "
    "gets the same bones' motion fitted to what plain skinning did there. It plays as an ordinary animation.",
    {"asset": "required", "clip": "required: the motion (e.g. Walk_Loop)", "region": "required: {\"mesh\": name} (a "
     "garment that is its own mesh), {\"mark\": name} or {\"below_hips_m\": 0.1}", "bones": "optional (8)", "quality": "optional: the cloth's steps a frame (8)"}, long=True)
def _body_bake_sim(inp, who, ctx):
    import numpy as np
    from . import blender
    from .body import bake_sim, dembones, glbedit, weights as bw
    rec = store.load(_asset(inp))
    av = dembones.available()
    if not av["ok"]:
        raise store.StoreError(f"Dem Bones is not built here: {av['why']} {av['fix']}")
    src = store.current_model(rec)
    s = _skinned(src)
    clip = str(inp["clip"])
    if clip not in s.clips():
        raise store.StoreError(f"no motion {clip!r}; the motions are {', '.join(list(s.clips())[:20])}")
    region = _region(rec, s, dict(inp["region"]))
    if region.sum() < 50:
        raise store.StoreError(f"the region holds {int(region.sum())} vertices: too few for a garment")
    bones = int(inp.get("bones") or 8)
    st, d = _begin(rec, "body.bake_sim", who, {"clip": clip, "region": inp["region"], "bones": bones},
                   ["blender", "dem_bones", "eigen", "polysmith_bake_sim"])
    try:
        pinned = bake_sim.pinned_band(s, region)
        (d / "region.json").write_text(json.dumps({"points": s.P[region].round(6).tolist(),
                                                   "pinned": pinned.astype(int).tolist()}), encoding="utf-8")
        res_b = blender.run("body_cloth_sim.py", ["--person", str(src), "--region", str(d / "region.json"), "--clip", clip,
                                                  "--to", str(d / "frames.npz"), "--quality", str(int(inp.get("quality") or 8))],
                            d / "_run", name="cloth_sim", who=who, say=_say(ctx), minutes=90)
        b = bake_sim.build(s, d / "frames.npz", clip, region, bones, say=_say(ctx))
        nj = len(s.joints)
        Wd = bw.dense(s.J, s.W, nj)
        W = np.hstack([Wd, np.zeros((len(Wd), len(b["bones"])))])
        W[b["vids"]] = 0
        W[b["vids"], nj:] = b["weights"].T
        J4, W4 = glbedit.dense_to_j4(W, np.arange(W.shape[1]))
        prims = _prims_of(s)
        base = 0
        for p in prims:
            n = len(p["P"])
            p["J"], p["W"] = J4[base:base + n], W4[base:base + n]
            base += n
        glbedit.write(src, d / "model.glb", prims, new_bones=b["bones"], extra_channels=b["extra_channels"])
        (d / "cloth.json").write_text(json.dumps({k: b[k] for k in ("bones", "error_mm", "rmse_mm_bake", "dembones")},
                                                 indent=1), encoding="utf-8")
    except Exception:
        _fail(rec, d)
        raise
    res = {"bones": [x["name"] for x in b["bones"]], "error_mm": b["error_mm"], "simulation": {k: v for k, v in res_b.items()
                                                                                                if not k.startswith("_")}}
    store.finish_stage(store.load(rec["id"]), st, ctx.get("run_id", ""), res)
    return done({"asset": rec["id"], "stage": d.name, **res}, "body.gate")


# ------------------------------------------------------------------------------------------------ B7 motions
HAND_RULES = [  # a motion's name -> the finger pose layered in (first match)
    (("swim", "spell"), "flat"),
    (("punch", "fist", "hit"), "fist"), (("pistol", "gun", "aim", "shoot"), "grip_small"),
    (("sword", "axe", "torch", "driving", "push", "pickup", "pick_up", "fixing", "climb"), "grip_medium"),
    (("point", "interact"), "point"), ((), "relaxed")]
LOCOMOTION = ("walk", "jog", "run", "sprint", "crouch_fwd")      # the motions a sliding foot is judged in


def hand_pose_for(clip: str) -> str:
    c = clip.lower()
    for keys, pose in HAND_RULES:
        if not keys or any(k in c for k in keys):
            return pose
    return "relaxed"


@op("body.motions", "change", "B7: the motion library on the body (a body that already has motions keeps them; one with none "
    "gets the CC0 library fitted in Blender, RPG_Forge's proven fitter), finger poses layered into every motion by its "
    "kind (a punch a fist, a sword a grip, the rest relaxed), and each motion's ground speed measured (a planted foot's "
    "speed along the ground) beside how much a planted foot slides.",
    {"asset": "required", "library": "optional: the library .glb (default the setting motion_library)",
     "hands": "optional: {motion: pose} to override the rule", "skip_fingers": "optional: true leaves fingers alone"},
    long=True)
def _body_motions(inp, who, ctx):
    from . import settings
    from .body import checks, glbedit
    from .hands import poses as hp
    rec = store.load(_asset(inp))
    src = store.current_model(rec)
    s = _skinned(src)
    tools = ["quaternius_ual", "polysmith_finger_poses"]
    st, d = _begin(rec, "body.motions", who, {"library": inp.get("library")}, tools)
    try:
        work = src
        fitted = False
        if not s.clips():
            lib = Path(str(inp.get("library") or settings.load().get("motion_library") or ""))
            if not lib.is_file():
                raise store.StoreError("this body has no motions and no library is set: give library (the CC0 Universal "
                                       "Animation Library .glb) or set motion_library in the settings")
            from . import blender
            rf = d / "_body.glb"
            shutil.copyfile(src, rf)
            blender.run("body_fit_motions.py", [str(lib), str(rf), str(d / "fitted.glb"), "--height",
                                                str((rec.get("size_m") or {}).get("height") or 1.72)], d / "_run",
                        name="fit_motions", who=who, say=_say(ctx), minutes=60)
            work = d / "fitted.glb"
            s = _skinned(work)
            fitted = True
        extra = {}
        chosen = {}
        if not inp.get("skip_fingers"):
            over = dict(inp.get("hands") or {})
            cache = {}
            for clip, chans in s.anims.items():
                if clip.startswith("Hands_"):
                    continue
                pose = over.get(clip) or hand_pose_for(clip)
                chosen[clip] = pose
                if pose not in cache:
                    cache[pose] = hp.rotations(s, pose)
                dur = s.clips()[clip]
                ch = []
                for b, q in cache[pose].items():
                    rest = s.nodes[s.by_name[b]].get("rotation", [0, 0, 0, 1])
                    from .body.skinned import quat_mul
                    import numpy as np
                    v = quat_mul(np.asarray(rest, float), q)
                    v = (v / np.linalg.norm(v)).tolist()
                    ch.append({"node": b, "path": "rotation", "times": [0.0, max(dur, 0.04)], "values": [v, v]})
                extra[clip] = ch
        drop = {clip: {c["node"] for c in ch} for clip, ch in extra.items()}
        glbedit.write(work, d / "model.glb", _prims_of(s), extra_channels=extra, drop_channels=drop)
        sp = {}
        for clip in s.clips():
            if clip.startswith("Hands_"):
                continue
            f = checks.feet(s, clip, frames=36)
            sp[clip] = {k: f.get(k) for k in ("seconds", "ground_speed_m_s", "slide_share", "in_place")}
        (d / "motions.json").write_text(json.dumps({"_about": "speed = metres a second the ground passes under a planted "
                                                    "foot; slide_share = how far a planted foot strays from it",
                                                    "motions": sp, "hands": chosen}, indent=1), encoding="utf-8")
    except Exception:
        _fail(rec, d)
        raise
    res = {"fitted_from_library": fitted, "motions": len(sp), "hands": chosen,
           "sliding": {k: v["slide_share"] for k, v in sp.items() if any(w in k.lower() for w in LOCOMOTION)
                       and (v.get("slide_share") or 0) > checks.LIMITS["foot_slide_share"]},
           "ground_speed_m_s": {k: v["ground_speed_m_s"] for k, v in sp.items() if any(w in k.lower() for w in LOCOMOTION)}}
    store.finish_stage(store.load(rec["id"]), st, ctx.get("run_id", ""), res)
    return done({"asset": rec["id"], "stage": d.name, **res}, "body.lod")


# ------------------------------------------------------------------------------------------------ B8 lod
@op("body.lod", "change", "B8: explicit levels of detail by tier for the body (the head has its own, head.lod): each level "
    "keeps the body's skeleton and motions, its vertices' weights carried exactly where a level keeps a vertex "
    "(meshoptimizer) or by match and fill (Blender's Decimate where meshoptimizer is not installed). Levels are meshes "
    "Body_LOD1 ... in the same file; the engine's automatic levels stay off.",
    {"asset": "required", "levels": "optional: shares to keep (default by tier)"}, long=True)
def _body_lod(inp, who, ctx):
    import numpy as np
    from .body import glbedit, weights as bw
    from .geom import lod
    rec = store.load(_asset(inp))
    src = store.current_model(rec)
    s = _skinned(src)
    lv = [float(x) for x in inp.get("levels") or lod.LEVELS.get(rec["tier"], [0.5, 0.25])]
    route = "meshoptimizer" if lod.available() else "blender"
    st, d = _begin(rec, "body.lod", who, {"levels": lv, "route": route}, [route])
    try:
        prims = _prims_of(s)
        body_prims = [p for p in prims if p["mesh"] in ("Body", "GLTF") or p["mesh"] not in ("Head", "Eye_L", "Eye_R",
                                                                                               "Teeth", "Tongue")]
        rows = [{"level": 0, "triangles": int(sum(len(p["F"]) for p in body_prims))}]
        out = list(prims)
        if route == "blender":
            from . import blender
            raw_in = d / "_unskinned.glb"
            _write_unskinned(body_prims, s, raw_in)
            res = blender.run("lod.py", ["--in", str(raw_in), "--to", str(d / "_raw"), "--keep", ",".join(f"{k:g}" for k in lv)],
                              d / "_run", name="lod", who=who)
            from .geom.meshio import Glb
            nj = len(s.joints)
            from scipy.spatial import cKDTree
            src_tree = cKDTree(np.concatenate([p["P"][p["F"]].mean(axis=1) for p in body_prims]))
            src_tree_mat = np.concatenate([np.full(len(p["F"]), int(p["material"])) for p in body_prims])
            for k, r in enumerate(res.get("levels") or [], 1):
                m = Glb.load(d / "_raw" / r["file"]).mesh()
                tw = bw.match_and_fill(s.P, s.F, bw.dense(s.J, s.W, nj), m["P"], m["F"], 0.01, 60)
                J4, W4 = glbedit.dense_to_j4(tw["W"], np.arange(nj))
                # Blender's level comes back without materials (lod.py writes one shared look for things); each of
                # its faces takes the material of the nearest face of the full mesh, so the hands keep their sheet
                fmat = src_tree_mat[src_tree.query(m["P"][m["F"]].mean(axis=1))[1]]
                for mat in np.unique(fmat):
                    Fm = m["F"][fmat == mat]
                    u = np.unique(Fm)
                    re = -np.ones(len(m["P"]), np.int64)
                    re[u] = np.arange(len(u))
                    out.append({"mesh": f"Body_LOD{k}", "P": m["P"][u], "N": m["N"][u] if m.get("N") is not None else None,
                                "UV": m["UV"][u], "J": J4[u], "W": W4[u], "F": re[Fm], "material": int(mat)})
                rows.append({"level": k, "triangles": int(len(m["F"]))})
        else:
            for k, keep in enumerate(lv, 1):
                n = 0
                for p in body_prims:
                    r = lod.make(p["P"], p["F"], keep)
                    ix = r["index"]
                    out.append({"mesh": f"Body_LOD{k}", "P": p["P"][ix], "N": p["N"][ix], "UV": p["UV"][ix],
                                "J": p["J"][ix], "W": p["W"][ix], "F": r["F"], "material": p["material"]})
                    n += r["triangles"]
                rows.append({"level": k, "triangles": n, "keep": keep})
        glbedit.write(src, d / "model.glb", out)
    except Exception:
        _fail(rec, d)
        raise
    store.finish_stage(store.load(rec["id"]), st, ctx.get("run_id", ""), {"levels": rows, "route": route})
    return done({"asset": rec["id"], "stage": d.name, "levels": rows}, "body.gate")


def _write_unskinned(prims, s, out):
    from .geom.meshio import Glb
    import numpy as np
    g = Glb.new()
    for p in prims:
        mat = {"name": "m", "pbrMetallicRoughness": {"metallicFactor": 0.0}}
        g.add_mesh_node(p["P"], p["F"], p["UV"] if p["UV"] is not None else np.zeros((len(p["P"]), 2)), mat, p["mesh"],
                        normals=p.get("N"))
    g.save(out)


# ------------------------------------------------------------------------------------------------ 4b T5 roughness
@op("body.roughness", "change", "Build 4b, T5: roughness by region instead of one material for the whole body, so skin does "
    "not shine as leather does. Each face of the body's own materials by rule from its colour (skin, leather: dark and "
    "little saturated, hair: the take-in's hair colour, cloth: the rest) or by a region asked for; each region its own "
    "copy of the material with its roughness (skin 0.55, leather 0.40, cloth 0.85, hair 0.60). The hands' skin "
    "takes skin's; the head's meshes are the head asset's and are left as they are.",
    {"asset": "required", "regions": "optional: {class: region} (a region as body.bones takes: {\"mark\": name}, "
     "{\"mesh\": name}) laid over the rule", "roughness": "optional: {class: value} over the defaults"}, long=True)
def _body_roughness(inp, who, ctx):
    import numpy as np
    from .body import glbedit, takein as ti
    from .head import join as hj
    rec = store.load(_asset(inp))
    pr = _person(rec)
    src = store.current_model(rec)
    rough = {**ti.ROUGHNESS, **{k: float(v) for k, v in (inp.get("roughness") or {}).items()}}
    st, d = _begin(rec, "body.roughness", who, {"roughness": rough, "regions": inp.get("regions") or {}},
                   ["polysmith_body_takein"])
    try:
        s = _skinned(src)
        mats = json.loads(json.dumps(s.g.j.get("materials", [])))
        texs = []
        for m in mats:
            try:
                im = s.g.texture_image(m, "baseColorTexture")
                texs.append(None if im is None else np.asarray(im.convert("RGB")))
            except Exception:  # noqa: BLE001
                texs.append(None)
        hair_rgb = ((pr.get("take_in") or {}).get("hair") or {}).get("rgb")
        forced = {}
        for cls, region in (inp.get("regions") or {}).items():
            forced[cls] = _region(rec, s, region)
        prims = _prims_of(s)
        out, base, count = [], 0, {}
        new_mats = list(mats)
        made: dict = {}
        for p in prims:
            n = len(p["P"])
            mi = p.get("material")
            mname = (mats[mi].get("name") if mi is not None and mi < len(mats) else "") or ""
            if p["mesh"] in ("Head", "Eye_L", "Eye_R", "Teeth", "Tongue") or mi is None:
                out.append(p)
                base += n
                continue
            if mname == "Hands":
                cls_f = np.full(len(p["F"]), "skin", dtype=object)
            else:
                C = hj._face_colours({"P": p["P"], "F": p["F"], "UV": p["UV"], "fm": np.full(len(p["F"]), mi),
                                      "texs": texs})
                cls_f = ti.surface_classes(C, hair_rgb)
            if "_collar" in mname:
                # build R, R3.2: the collar wears the clothing's own shine: the class most of the clothing beside it has
                # (its colour alone reads the collar's stretched picture as leather where the clothing is cloth)
                cls_f[:] = _collar_class(prims, mats, texs, hair_rgb, p)
            for cls, vm in forced.items():
                fv = vm[base:base + n][p["F"]].all(1)
                cls_f[fv] = cls
            for cls in np.unique(cls_f):
                sel = cls_f == cls
                key = (mi, str(cls))
                if key not in made:
                    m2 = json.loads(json.dumps(mats[mi]))
                    m2["name"] = f"{mname or 'material'}_{cls}"
                    m2.setdefault("pbrMetallicRoughness", {})["roughnessFactor"] = float(rough.get(str(cls), 0.8))
                    m2["pbrMetallicRoughness"].pop("metallicRoughnessTexture", None)
                    new_mats.append(m2)
                    made[key] = len(new_mats) - 1
                Fm = p["F"][sel]
                out.append({**p, "F": Fm, "material": made[key]})
                count[str(cls)] = count.get(str(cls), 0) + int(sel.sum())
            base += n
        glbedit.write(src, d / "model.glb", out, materials=new_mats)
    except Exception:
        _fail(rec, d)
        raise
    res = {"faces_by_class": count, "roughness": rough, "materials": len(new_mats)}
    store.finish_stage(store.load(rec["id"]), st, ctx.get("run_id", ""), res)
    return done({"asset": rec["id"], "stage": d.name, **res}, "body.correctives")


def _collar_class(prims, mats, texs, hair_rgb, cp) -> str:
    """The surface class most common among the Body's other faces within 5 cm below the collar's lowest point."""
    import numpy as np
    from .body import takein as ti
    from .head import join as hj
    lo = float(np.asarray(cp["P"])[np.asarray(cp["F"]).ravel(), 1].min())
    ctr = np.asarray(cp["P"])[np.asarray(cp["F"]).ravel()].mean(0)
    votes = {}
    for q in prims:
        mi = q.get("material")
        nm = (mats[mi].get("name") if mi is not None and mi < len(mats) else "") or ""
        if q is cp or q["mesh"] != "Body" or "_collar" in nm or nm.startswith("Hands") or mi is None:
            continue
        cen = np.asarray(q["P"])[np.asarray(q["F"])].mean(1)
        sel = (cen[:, 1] < lo + 0.01) & (cen[:, 1] > lo - 0.05) & (np.hypot(cen[:, 0] - ctr[0], cen[:, 2] - ctr[2]) < 0.25)
        if not sel.any():
            continue
        C = hj._face_colours({"P": q["P"], "F": np.asarray(q["F"])[sel], "UV": q["UV"], "fm": np.full(int(sel.sum()), mi),
                              "texs": texs})
        for c in ti.surface_classes(C, hair_rgb):
            votes[str(c)] = votes.get(str(c), 0) + 1
    votes.pop("hair", None)
    votes.pop("skin", None)
    return max(votes, key=votes.get) if votes else "cloth"


# ------------------------------------------------------------------------------------------------ B9 gate
@op("body.gate", "change", "B9: the gate's Body set in the engine: A-pose, deep squat, arms up, twist, sit, elbows and knees "
    "bent hard (front and three-quarter), close-ups of elbow, knee, shoulder and a twisted forearm, six frames of the "
    "walk and six of the run (the engine's own AnimationPlayer), a moving light. Measured first: volume lost at elbow, "
    "knee and shoulder, parts crossing, feet sliding against the motion's own ground speed, every motion present in the "
    "engine.",
    {"asset": "required", "light": "optional: a light preset (default neutral_studio)"}, long=True)
def _body_gate(inp, who, ctx):
    from .body import gate_body
    rec = store.load(_asset(inp))
    j = gate_body.run(rec, store.current_model(rec), "body", str(inp.get("light") or "neutral_studio"), who, _say(ctx))
    return done({"asset": rec["id"], **{k: j[k] for k in ("run", "state", "measurement_fails", "stills", "engine_motions",
                                                          "file_motions")}}, "look at the stills, then gate.result")


# ------------------------------------------------------------------------------------------------ recipe
# build F, G1: the skin laid on at the join (skin.body, block B), the body's new surface after its levels (body.surface,
# block C), and the delivery with the kit's extras, the hair and the performance beside it (person.deliver, blocks E, F, D)
# build P: body.yoke after body.mend (the mend lays the hair and the collar, which is what the funnel is measured on)
PERSON_PRINCIPAL = ["body.proportions", "hands.graft", "hands.poses", "body.join_head?", "body.mend?", "body.yoke?",
                    "skin.body?", "hands.paint?", "body.weights",
                    "body.roughness", "body.correctives", "body.bones?", "body.bake_sim?", "body.motions", "body.lod",
                    "body.surface?", "hands.gate", "body.gate", "person.deliver?"]


@op("recipe.person_principal", "change", "The whole person at principal tier, in order, each its own stage: "
    "body.proportions, hands.graft, hands.poses, body.join_head (when a head asset is named), body.yoke (a funnel at "
    "the yoke flattened toward a trapezius), body.mend (build R: worn pieces marked, the body's own hair left after the "
    "join laid flat, holes closed, the collar laid on the body in the clothing's own material), skin.body (the head's "
    "tone on the body at the join), hands.paint (build R: the hands' unpainted texels filled, both on the head's tone), "
    "body.weights, body.roughness, body.correctives, body.bones (when chains "
    "are given), body.bake_sim (when a garment and motion are given), body.motions, body.lod, body.surface, hands.gate, "
    "body.gate, person.deliver (the .glb with the kit's extras, the hair and the performance beside it). It "
    "stops at the first refusal, and at a gate whose measurements fail. The head and hair come from their own lanes; "
    "section 5.4's mark needs both to have passed theirs.",
    {"asset": "required", "options": "optional: {op: input} for single steps; \"skip\": [ops]; body.bones needs "
     "{\"chains\": [...]}, body.bake_sim needs {\"clip\", \"region\"}"}, long=True)
def _recipe_person(inp, who, ctx):
    from . import ops as o
    aid = _asset(inp)
    opts = dict(inp.get("options") or {})
    skip = set(opts.pop("skip", []) or [])
    say = _say(ctx)
    steps = []
    rec = store.load(aid)
    for raw in PERSON_PRINCIPAL:
        name = raw.rstrip("?")
        optional = raw.endswith("?")
        if name in skip:
            steps.append({"op": name, "skipped": "asked to skip it"})
            continue
        if name == "body.join_head" and not (opts.get(name, {}).get("head_asset") or (rec.get("person") or {}).get("head_asset")):
            steps.append({"op": name, "skipped": "no head asset named"})
            continue
        if name == "body.bones" and not opts.get(name, {}).get("chains"):
            steps.append({"op": name, "skipped": "no chains asked for"})
            continue
        if name == "body.bake_sim" and not opts.get(name, {}).get("clip"):
            steps.append({"op": name, "skipped": "no garment motion asked for"})
            continue
        if name.startswith("hands.") and (rec.get("person") or {}).get("hands") == "as made" and name != "hands.gate":
            steps.append({"op": name, "skipped": "hands as made"})
            continue
        say(f"recipe.person_principal: {name}")
        t0 = time.time()
        fn = o.OPS[name].fn
        try:
            ans = fn({"asset": aid, **(opts.get(name) or {})}, who, ctx)
        except store.StoreError as e:
            if optional:
                steps.append({"op": name, "skipped": str(e)})
                continue
            steps.append({"op": name, "refused": str(e)})
            return done({"asset": aid, "state": "stopped", "stopped_at": name, "why": str(e), "steps": steps})
        r = ans.get("result") or {}
        row = {"op": name, "seconds": round(time.time() - t0, 1), "stage": r.get("stage")}
        if name.endswith(".gate"):
            row.update(state=r.get("state"), fails=r.get("measurement_fails"), run=r.get("run"))
            steps.append(row)
            if r.get("state") == "failed":
                return done({"asset": aid, "state": "stopped", "stopped_at": name, "why": "measurements failed",
                             "steps": steps})
            continue
        steps.append(row)
    return done({"asset": aid, "state": "waiting for a look", "steps": steps,
                 "mark_waits_on": "the head's look (Phase 2's gate) and the hair (Phase 3) before section 5.4's mark"},
                "look at the hands' and the body's stills, then gate.result")
