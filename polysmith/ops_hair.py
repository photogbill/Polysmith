"""Phase 3's operations: the hair lab (section 6 of the plan). Registered with ops.py's own @op, so the connector, the
window and the command line all have them. Every changing operation checkpoints first (store.begin_stage); nothing is
deleted. Page: docs/HAIR.md.

A hair asset is made from a head asset (hair.new): it takes the head's likeness target as its stage 00 and a copy of
head.fit's result (the template fitted to the target, which is also the scalp). The head asset itself is only read.

    hair.new        a hair asset from a head asset
    hair.split      R1: the hair = the target minus the wrapped template head; largest piece; its edge tucked under the scalp
    hair.shell      R2: smoothed, to a triangle budget, its colour kept, the flow along it for the sheen (the gameplay level)
    hair.flow       R3: six renders and the direction hair runs in each (structure tensor), from the shell's own colour,
                    and from 'strands made clear' pictures painted on the picture.edit ability when asked
    hair.mark       R4: the parting line and anything tied, on the mark views (mark.add with purpose hair)
    hair.field      R5: the directions on the surface and through the volume, signed by rule, cut along the parting
    hair.strands    R6: guide strands from the scalp along the field (and Blender hair curves on this computer)
    hair.cards      R7: strips along clusters of strands, their textures drawn from the strands, one shared atlas, a cap
    hair.bones      R8: bone chains for the engine's spring bones, the shell and strips weighted to them, colliders
    hair.fallback   R9: a ready hairstyle fitted to the scalp (tight curls, very fine hair)
    hair.route      which way a hairstyle goes by rule: strands and cards, solid shell, or the library
    hair.gate       R10: the Hair set in the game engine (head turns, behind, wind, the hairline close)
    recipe.hair     the chain above, in order
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np

from . import paths, store
from .ops import AXES, done, op, _asset, _rel

TOOLS = ["polysmith"]


def _hair(rec: dict) -> dict:
    from .hair import common as C
    return C.hair_rec(rec)


def _fail(rec: dict, d: Path):
    store.move_aside(rec["id"], d, "failed_" + d.name)


def _pictures_line(files) -> list[str]:
    return [_rel(f) for f in files]


# ------------------------------------------------------------------------------------------------ hair.new
def _head_fit_stage(head: dict):
    for st in reversed(store.live_stages(head)):
        if st["op"] == "head.fit" and (store.stage_dir(head, st) / "head.npz").is_file():
            return st
    return None


def _new_dry(inp, who, ctx):
    head = store.load(str(inp.get("head") or ""))
    st = _head_fit_stage(head)
    return {"status": "dry_run", "changes": 0,
            "would": f"a hair asset from {head['id']}: its likeness target as stage 00 and head.fit's result "
                     f"({store.stage_dir(head, st).name if st else 'none yet: run head.fit first'}) copied in"}


@op("hair.new", "change", "A hair asset from a head asset: the head's likeness target becomes its stage 00, and a copy of "
    "head.fit's result (the template head fitted to the target; also the scalp) goes in its in\\. The head asset is only "
    "read. Hair is made in the target's own frame, so the hair's file lies on the head's file.",
    {"head": "required: the head asset (head.new made it; head.fit has run on it)", "name": "optional",
     "test_only": "optional: default the head's own",
     "fit_stage": "optional: the head.fit stage to stand on, by name (default the newest)",
     "marks_from": "optional: a hair asset whose marks to carry (default the newest other hair asset of the same head)"},
    dry=_new_dry)
def _hair_new(inp, who, ctx):
    head = store.load(str(inp["head"]))
    if not head.get("head"):
        raise store.StoreError(f"{head['id']} is not a head asset")
    fst = store.find_stage(head, inp["fit_stage"]) if inp.get("fit_stage") else _head_fit_stage(head)
    if fst is None or fst.get("op") != "head.fit":
        raise store.StoreError(f"{head['id']} has no head.fit yet (or fit_stage is not one): run head.fit on it first")
    target = store.model_of(head, 0)
    test_only = bool(inp["test_only"]) if inp.get("test_only") is not None else bool(head.get("test_only"))
    rec = store.create(target, str(inp.get("name") or f"hair_{head['id']}"), "person", head.get("tier") or "principal",
                       None, who, test_only, f"hair for {head['id']}")
    fit_src = store.stage_dir(head, fst) / "head.npz"
    dst = store.folder(rec["id"]) / "in" / "head_fit.npz"
    shutil.copyfile(fit_src, dst)
    rec["hair"] = {"head_asset": head["id"], "head_fit_stage": store.stage_dir(head, fst).name,
                   "fit_state": "in/head_fit.npz", "fit_sha256": store.sha256(dst)}
    rec["sources"].append({"file": "in/head_fit.npz", "role": "head.fit result", "sha256": store.sha256(dst),
                           "from": f"{head['id']}/{store.stage_dir(head, fst).name}", "taken_in": store.now()})
    store.save(rec)
    st, d = store.begin_stage(rec, "in", who, {"from_head": head["id"]}, TOOLS)
    shutil.copyfile(store.folder(rec["id"]) / "in" / target.name, d / "model.glb")
    store.finish_stage(rec, st, ctx.get("run_id", ""), {"from_head": head["id"]})
    carried = _carry_marks_from(rec["id"], head["id"], inp.get("marks_from"), who)
    return done({"asset": rec["id"], "head": head["id"], "fit_from": rec["hair"]["head_fit_stage"],
                 "test_only": rec["test_only"], "marks_carried": carried, "axes": AXES}, "hair.split")


def _carry_marks_from(aid: str, head_id: str, src_id: str | None, who: str) -> dict:
    """A new hair asset for a head keeps the marks the head's earlier hair asset was given (a braid, a tie, hair and
    not-hair regions, a parting): the newest other hair asset of the same head, or marks_from. Only when both stand on
    the same likeness target (the same file, by its sha256): marks on the target are then lifted on it as they were;
    marks lifted on an earlier split are given again by hair.field on the new split (_carry_split_marks)."""
    rec = store.load(aid)
    if src_id:
        cands = [str(src_id)]
    else:
        cands = [a for a in store.all_ids() if a != aid and a.startswith("hair_")]
        cands = [a for a in cands if (store.load(a).get("hair") or {}).get("head_asset") == head_id]
        cands.sort(key=lambda a: store.load(a).get("created", ""))
    if not cands:
        return {"from": None, "marks": []}
    src = store.load(cands[-1])
    if not src.get("marks"):
        return {"from": src["id"], "marks": []}
    sha_new = (store.find_stage(rec, 0).get("output") or {}).get("sha256")
    sha_old = (store.find_stage(src, 0).get("output") or {}).get("sha256")
    if sha_new and sha_old and sha_new != sha_old:
        return {"from": src["id"], "marks": [], "said": "the earlier hair asset stands on another likeness target: "
                                                         "its marks are not carried"}
    rec["marks"] = json.loads(json.dumps(src["marks"]))
    for m in rec["marks"].values():
        m["carried_from"] = {"asset": src["id"], "at": store.now(), "by": who}
    sm, dm = store.folder(src["id"]) / "marks", store.folder(aid) / "marks"
    if sm.is_dir():
        dm.mkdir(parents=True, exist_ok=True)
        for f in sm.iterdir():
            if f.is_file() and not (dm / f.name).exists():
                shutil.copyfile(f, dm / f.name)
    store.save(rec)
    return {"from": src["id"], "marks": sorted(rec["marks"])}


# ------------------------------------------------------------------------------------------------ hair.split
@op("hair.split", "change", "R1: the hair = the likeness target minus the wrapped template head, by distance and colour "
    "(skin colour learnt from the target's own face); labels smoothed, small skin islands closed, the largest piece kept, "
    "its open edge at the head tucked just under the scalp. Also finds the scalp (template skin with hair over it). A new "
    "stage; a checkpoint first.", {"asset": "required", "temples": "optional: as_made (default) | even: the scalp made "
    "the same on both sides, so hair swept back on one side leaves no bare notch in the hairline"}, long=True)
def _hair_split(inp, who, ctx):
    from .hair import common as C, split as SP, pictures as PIC
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    _hair(rec)
    S = C.subject(rec)
    temples = str(inp.get("temples") or "as_made")
    st, d = store.begin_stage(rec, "hair.split", who, {"out_mm": SP.OUT_MM, "tuck_mm": SP.TUCK_MM, "temples": temples},
                              TOOLS + ["polysmith_hair_split", S["t"].get("licence_key", "ict_facekit")])
    mk = hair_marks(rec)
    forced = [m["target_faces"] for m in mk.values() if m["target_faces"] is not None and m["role"] in ("braid", "tie", "hair")]
    banned = [m["target_faces"] for m in mk.values() if m["target_faces"] is not None and m["role"] == "not_hair"]
    try:
        from .hair import portrait as PO
        pw = PO.scalp_seen(rec, S["Pt"], S["t"]["F"][S["skin_faces"]])
        if pw is not None:
            say(f"hair.split: the portrait shows hair over {int(pw['seen'].sum()):,} template vertices "
                f"(camera {pw['camera_error_px']} px)")
        cran, cran_info = SP.cranium_hair(S, pw, say)
        skin_at = None
        try:                                     # the head's own points on the target (head.landmarks), when it has them
            head = store.load(rec["hair"]["head_asset"])
            lf = (head.get("head") or {}).get("landmarks")
            if lf:
                Lm = json.loads((paths.root() / lf).read_text(encoding="utf-8"))
                pts, wts = np.asarray(Lm["target"]["points"], float), np.asarray(Lm["target"]["weight"], float)
                ids = [i for i in SP.SKIN_AT if i < len(pts) and wts[i] > 0]
                skin_at = pts[ids] if len(ids) >= 3 else None
                if skin_at is not None and S.get("onto_fit"):      # the target is used placed on the fitted head
                    o_ = S["onto_fit"]
                    skin_at = o_["scale"] * skin_at @ np.asarray(o_["R"]).T + np.asarray(o_["t"])
        except Exception:  # noqa: BLE001 - without them the skin is read as before
            skin_at = None
        r = SP.split(S, say, np.concatenate(forced) if forced else None, np.concatenate(banned) if banned else None,
                     portrait_hair=pw["seen"] if pw is not None else None, cranium=cran, skin_at=skin_at,
                     temples=temples)
        r["res"]["cranium"] = cran_info
        r["res"]["target_placed"] = S.get("target_placed")
        if S.get("onto_fit"):
            r["res"]["target_onto_the_fitted_head"] = {k_: S["onto_fit"][k_] for k_ in ("scale", "pairs", "face_points_off_mm")}
        tex = S["textures"][0]
        if len(r.get("repaint_faces", [])):
            # build F, F1: faces forced to hair whose painted colour reads as skin take the hair's own colour
            tex, n_tex = SP.repaint(tex, S["UV"], S["F"], r["repaint_faces"], r["src_faces"])
            r["res"]["cranium_texels_repainted"] = n_tex
            say(f"hair.split: {len(r['repaint_faces']):,} faces over the cranium painted skin-like took the hair's colour "
                f"({n_tex:,} texels)")
        C.write_glb(d / "model.glb", [{"name": "HairSplit", "P": r["P"], "F": r["F"], "UV": r["UV"],
                                       "N": C.vertex_normals(r["P"], r["F"])}],
                    [{"name": "hair_split", "maps": {"baseColorTexture": tex}, "double_sided": True, "roughness": 0.6}])
        C.save_state(d, {"P": r["P"], "F": r["F"], "UV": r["UV"], "src_faces": r["src_faces"], "scalp": r["scalp"],
                         "scalp_faces": r["scalp_faces"], "hair_colour": r["hair_colour"]},
                     {"k": S["k"], "res": r["res"]})
        pics = PIC.split_pictures(S, r, d)
    except Exception:
        _fail(rec, d)
        raise
    store.finish_stage(rec, st, ctx.get("run_id", ""), r["res"])
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, **r["res"], "pictures": _pictures_line(pics),
                 "axes": AXES}, "look at the pictures; then hair.shell")


# ------------------------------------------------------------------------------------------------ shared
def _split(rec):
    from .hair import common as C
    st, d = C.need_stage(rec, ("hair.split",), "split")
    arr, meta = C.load_state(d)
    return st, d, arr, meta


def _crown(rec, arr) -> np.ndarray:
    from .hair import common as C
    Pt = C.head_fit_state(rec)["P"]
    sc = np.nonzero(arr["scalp"])[0]
    pts = Pt[sc] if len(sc) else arr["P"]
    return pts[np.argmax(pts[:, 1])]


def _split_texture(rec, d):
    from .geom.meshio import Glb
    g = Glb.load(d / "model.glb")
    return g.texture_image(g.mesh()["materials"][0], "baseColorTexture").convert("RGB")


# ------------------------------------------------------------------------------------------------ hair.shell
@op("hair.shell", "change", "R2: the gameplay level, made for every character: the split hair welded, smoothed without "
    "shrinking, collapsed to a triangle budget, given its own texture layout with the hair's colour carried onto it, and a "
    "direction along the hair at every vertex (as its tangent) for the engine's sheen. The direction is by rule until "
    "hair.field. A new stage; a checkpoint first.",
    {"asset": "required", "triangles": "optional: the budget (default by tier: named 4,000, principal 5,000, film 6,000)",
     "crown": "optional: 'sheet' (default: the generated surface within 30 mm of the scalp set aside, one smooth sheet at "
              "the hair's outer height in its place) or 'patches' (only the crumpled patches set aside, build 3c C3)"},
    long=True)
def _hair_shell(inp, who, ctx):
    from .hair import common as C, shell as SH, pictures as PIC
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    _hair(rec)
    sst, sd, arr, meta = _split(rec)
    tex = _split_texture(rec, sd)
    crown = _crown(rec, arr)
    st, d = store.begin_stage(rec, "hair.shell", who, {"from_stage": store.stage_dir(rec, sst).name,
                                                       "triangles": inp.get("triangles"), "crown": inp.get("crown")},
                              TOOLS + ["polysmith_hair_shell", "xatlas"])
    try:
        _scP, _scN, Pt_, Fs_ = _scalp(rec, arr)
        Fsc_ = Fs_[arr["scalp"][Fs_].all(1)]
        # build 3c: skin above the hairline's height with the target's hair lying just under it is covered too (a
        # template skull fitted larger than the generated model's hair: the split takes no hair over that skin, and
        # it showed bare in the engine)
        from .head import template as tm_
        t_ = tm_.load(C.head_fit_state(rec).get("template") or "ict")
        Nt_ = C.vertex_normals(Pt_, Fs_)
        ey_ = float(_head_centre(rec)[1])
        cand = np.zeros(len(Pt_), bool)
        sv_ = np.unique(Fs_.ravel())
        cand[sv_] = Pt_[sv_, 1] > ey_ + SH.UNDER_ABOVE_EYES_MM * 0.001 / meta["k"]
        cand[np.asarray(t_["parts"]["narrow_face"])] &= Pt_[np.asarray(t_["parts"]["narrow_face"]), 1] > ey_ + 0.075 / meta["k"]
        cv_ = np.nonzero(cand & ~arr["scalp"])[0]
        extra_v = cv_[SH.under_hair(Pt_[cv_], Nt_[cv_], arr["P"], arr["F"], meta["k"])] if len(cv_) else cv_
        if len(extra_v):
            ext = arr["scalp"].copy()
            ext[extra_v] = True
            Fsc_ = Fs_[ext[Fs_].all(1)]
        sh = SH.make(arr, meta["k"], rec.get("tier", "principal"), tex, crown, say, inp.get("triangles"), (Pt_, Fs_),
                     scalp=(Pt_, Fsc_), crown_mode=inp.get("crown"))
        SH.write(d / "model.glb", sh)
        C.save_state(d, {"P": sh["P"], "F": sh["F"], "UV": sh["UV"], "N": sh["N"], "T": sh["T"], "D": sh["D"]},
                     {"k": meta["k"], "res": sh["res"], "from_split": store.stage_dir(rec, sst).name})
        sh["colour"].save(d / "hair_colour.png")
        pics = [PIC.mesh_pictures(sh["P"], sh["F"], d, "shell", uv=sh["UV"], tex=sh["colour"], shade=0.55),
                PIC.mesh_pictures(sh["P"], sh["F"], d, "shell_clay", shade=0.9)]
    except Exception:
        _fail(rec, d)
        raise
    store.finish_stage(rec, st, ctx.get("run_id", ""), sh["res"])
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, **sh["res"],
                 "pictures": _pictures_line(pics), "axes": AXES}, "hair.flow")


def _copy_model(rec, d: Path, from_ops: tuple) -> str:
    """A stage that does not change the model carries the newest model of from_ops forward (finish_stage needs one)."""
    for st in reversed(store.live_stages(rec)):
        if st["op"] in from_ops and (store.stage_dir(rec, st) / "model.glb").is_file():
            shutil.copyfile(store.stage_dir(rec, st) / "model.glb", d / "model.glb")
            return store.stage_dir(rec, st).name
    shutil.copyfile(store.current_model(rec), d / "model.glb")
    return store.stage_dir(rec, store.current_stage(rec)).name


# ------------------------------------------------------------------------------------------------ hair.flow
def _flow_dry(inp, who, ctx):
    src = str(inp.get("source") or "colour")
    return {"status": "dry_run", "changes": 0,
            "would": "six renders of the hair (front, left, back, right, two from above) and the direction hair runs in "
                     "each, from the target's own colour" + ("; and each view repainted as 'strands made clear' on the "
                                                            "picture.edit ability: six jobs on the card, one at a time, "
                                                            "only when it is free" if src in ("edit", "both") else "")}


@op("hair.flow", "change", "R3: six renders of the hair (front, left, back, right, two from above; whole target unlit, only "
    "the hair's pixels counted) and the direction hair runs in each, by a structure tensor. source 'colour' (default) uses "
    "the target's own painted colour; 'both' also repaints each view as 'strands made clear' on the picture.edit ability "
    "(six jobs on the card, one at a time, only when free) and scores the two per view. A new stage; a checkpoint first.",
    {"asset": "required", "source": "optional: colour (default) | both", "size": "optional: pixels (default 1024)",
     "wait": "optional: true waits for the card instead of refusing when it is busy", "seed": "optional"},
    long=True, dry=_flow_dry)
def _hair_flow(inp, who, ctx):
    from PIL import Image
    from .hair import common as C, flow as FL
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    _hair(rec)
    sst, sd, arr, meta = _split(rec)
    source = str(inp.get("source") or "colour")
    if source not in ("colour", "both"):
        raise store.StoreError("source: colour or both")
    size = int(inp.get("size") or FL.SIZE)
    tools = TOOLS + ["polysmith_hair_flow"]
    conn = None
    if source == "both":
        from .comfy import flux2_graph as fg
        from .ops_things import _ready_connection
        conn, _r = _ready_connection("picture.edit")
        if not conn:
            raise store.StoreError("no ComfyUI is ready for picture.edit (comfy.check names the gap); source colour needs none")
        tools += fg.LICENCE_KEYS
    S = C.subject(rec)
    st, d = store.begin_stage(rec, "hair.flow", who, {"source": source, "size": size, "views": [v[0] for v in FL.VIEWS],
                                                      "sigma_d": FL.SIGMA_D, "sigma_i": FL.SIGMA_I}, tools)
    try:
        _copy_model(rec, d, ("hair.shell", "hair.field"))
        cams = FL.cameras_for(arr["P"], size)
        vp = FL.view_pictures(S, arr["src_faces"], cams)
        pol = None
        if conn:
            from .comfy.queue import Polite
            from . import settings
            pol = Polite(conn, settings.load(), say=say)
        views, pics = [], []
        for v in vp:
            nm = v["camera"]["name"]
            Image.fromarray(v["rgb"]).save(d / f"{nm}.png")
            ang, coh, _tr = FL.structure_tensor(FL.gray_of(v["rgb"]), v["mask"])
            row = {"view": nm, "hair_pixels": int(v["mask"].sum()),
                   "coherence_colour": round(float(coh[v["mask"]].mean()), 4) if v["mask"].any() else 0.0,
                   "used": "colour"}
            best_ang, best_coh = ang, coh
            if conn:
                from .ops_things import _card_free_or_refuse
                _card_free_or_refuse(conn, pol, bool(inp.get("wait")))
                ge = FL.edit_view(conn, pol, v["rgb"], v["mask"], d, nm, rec["id"], int(inp.get("seed") or 2026),
                                  bool(inp.get("wait")))
                kept = FL.outline_kept(ge, v["mask"])
                ang_e, coh_e, _ = FL.structure_tensor(ge, v["mask"])
                sc = FL.score(ang, coh, ang_e, coh_e, v["mask"])
                row.update({"edit_outline_on_hair": round(kept, 3), **sc})
                if kept >= 0.85 and sc["coherence_b"] > sc["coherence_a"]:
                    best_ang, best_coh, row["used"] = ang_e, coh_e, "edit"
                Image.fromarray(FL.orientation_picture(v["rgb"], ang_e, coh_e, v["mask"])).save(d / f"{nm}_flow_edit.png")
            np.savez_compressed(d / f"{nm}_flow.npz", angle=best_ang.astype(np.float32), coherence=best_coh.astype(np.float32),
                                mask=v["mask"], face_at=v["face_at"].astype(np.int32),
                                camera=np.asarray(json.dumps(v["camera"])))
            Image.fromarray(FL.orientation_picture(v["rgb"], best_ang, best_coh, v["mask"])).save(d / f"{nm}_flow.png")
            pics.append(d / f"{nm}_flow.png")
            views.append(row)
            say(f"hair.flow: {nm}: {row['hair_pixels']:,} hair pixels, coherence {row['coherence_colour']}, used {row['used']}")
        if pol is not None and pol.free_after_heavy:
            pol.c.free()
        from .hair.pictures import grid
        sheet = grid([np.asarray(Image.open(p).convert("RGB").resize((384, 384))) for p in pics])
        sheet.save(d / "flow_six.png")
        (d / "cameras.json").write_text(json.dumps([v["camera"] for v in vp], indent=1), encoding="utf-8")
    except Exception:
        _fail(rec, d)
        raise
    res = {"views": views, "source": source, "from_split": store.stage_dir(rec, sst).name}
    store.finish_stage(rec, st, ctx.get("run_id", ""), res)
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, **res,
                 "pictures": [_rel(d / "flow_six.png")] + _pictures_line(pics),
                 "how_to_read": "hue is the direction (a direction and its opposite share a hue), brightness how sure",
                 "axes": AXES}, "hair.mark (the parting, anything tied), then hair.field")


# ------------------------------------------------------------------------------------------------ hair.mark
LOCAL_COLOUR_FACES = 48     # target faces a strip's colour is the median of
MARK_KINDS = {"parting": "line", "tie": "region", "braid": "region", "not_hair": "region", "hair": "region"}


def _mark_role(name: str) -> str | None:
    for k in MARK_KINDS:
        if name == k or name.startswith(k + "_"):
            return k
    return None


@op("hair.mark", "change", "R4: the marks the hair needs, as points on a named view: 'parting' (a line where the hair "
    "parts), 'tie' or 'tie_<n>' (the outline of anything tied: ponytail, bun), 'braid' or 'braid_<n>' (a braid: it stays "
    "solid shell and sways), 'hair' or 'hair_<n>' (hair the colours alone cannot tell from skin: ash or blond hair lying "
    "flat), 'not_hair' or 'not_hair_<n>' (something hair-coloured that is not hair: clothing, a strap). "
    "on 'target' marks the likeness target itself, before hair.split, which then takes hair, braids and ties in whatever their "
    "colour and leaves not_hair out; on 'split' (the default once a split exists) marks the split hair. With no points it "
    "draws the mark views (front, back, left, right, top, bottom, three_quarter, 768 pixels; the same cameras mark.add "
    "uses) to look at first. No marks at all: loose hair parted nowhere.",
    {"asset": "required", "name": "optional: parting | tie[_n] | braid[_n] | hair[_n] | not_hair[_n]",
     "on": "optional: target | split (default split once one exists, else target)",
     "view": "optional: front | back | left | right | top | bottom | three_quarter",
     "points": "optional: [[x, y], ...] in that view's pixels (768)", "width": "optional: a line's width in pixels (default 8)"})
def _hair_mark(inp, who, ctx):
    from . import marks
    from .geom import cameras
    from .hair import common as C
    from .head import render
    from PIL import Image
    rec = store.load(_asset(inp))
    _hair(rec)
    split_st = C.stage_with(rec, ("hair.split",))
    on = str(inp.get("on") or ("split" if split_st else "target"))
    if on not in ("target", "split"):
        raise store.StoreError("on: target or split")
    if on == "split" and split_st is None:
        raise store.StoreError("no hair.split yet: mark on the target (on: target), or run hair.split first")
    sst = split_st if on == "split" else store.find_stage(rec, 0)
    sd = store.stage_dir(rec, sst)
    sname = sd.name
    if not inp.get("points"):
        out = paths.ensure(store.folder(rec["id"]) / "marks" / f"views_{sname}")
        from .geom.meshio import Glb
        g = Glb.load(sd / "model.glb")
        m = g.mesh()
        texs = [np.asarray(g.texture_image(mt, "baseColorTexture").convert("RGB")) for mt in m["materials"]]
        pics = []
        for v in cameras.MARK_VIEWS:
            cam = marks.view_camera(rec, sst, v, 768)
            r = render.render(m["P"], m["F"], cam, m["UV"], texs, m["face_material"], shade=0.35)
            p = out / f"{v}.png"
            Image.fromarray(r["rgb"]).save(p)
            pics.append(_rel(p))
        have = {k: v.get("kind") for k, v in (rec.get("marks") or {}).items() if _mark_role(k)}
        return done({"asset": rec["id"], "on": on, "stage": sname, "views": pics, "marks_now": have,
                     "how": "hair.mark again with name, on, view and points in that picture's pixels ([x, y] from its "
                            "top-left)"}, "give the marks; on the target before hair.split, on the split after it")
    name = store.slug(str(inp.get("name") or ""))
    role = _mark_role(name)
    if not role:
        raise store.StoreError("name: parting, tie[_n], braid[_n], hair[_n] or not_hair[_n]")
    if not inp.get("view"):
        raise store.StoreError("view: the view the points are on")
    a = marks.add(rec["id"], name, str(inp["view"]), MARK_KINDS[role], inp["points"], who, "hair",
                  float(inp.get("width") or 8), sname, False, str(inp.get("note") or ""), 768)
    lifted = marks.lift(rec["id"], [name], who)
    return done({"asset": rec["id"], "mark": a, "lifted": lifted["lines"], "on": on, "stage": sname},
                "hair.split (marks on the target)" if on == "target" else "hair.field")


def _carry_split_marks(rec: dict, split_name: str, who: str, say=None) -> list[str]:
    """A mark given on an earlier split (a parting, say) is given again on the split in use: the same view, the same
    points in that view's pixels (the view is framed on the new split, which lies where the old one did), then lifted.
    Marks on the target need nothing: every split takes them. Returns the marks carried."""
    from . import marks
    say = say or (lambda m: None)
    tgt = store.stage_dir(rec, store.find_stage(rec, 0)).name
    # build P: a split of the same name in another hair asset is another split. A mark carried from an earlier hair
    # asset of the head was lifted on that asset's 01_hair_split; the same folder name here was taken for the split in
    # use, its faces were read on this split, and hair.field stopped (an index past the split's own faces)
    model = store.folder(rec["id"]) / "stages" / split_name / "model.glb"
    sha_split = store.sha256(model) if model.is_file() else None
    carried = []
    for name, m in (rec.get("marks") or {}).items():
        role = _mark_role(name)
        if not role or m.get("purpose") != "hair" or not m.get("views"):
            continue
        v = m["views"][-1]
        if v.get("stage") == tgt:
            continue
        if v.get("stage") == split_name and (sha_split is None or v.get("model_sha256") in (None, sha_split)):
            continue
        marks.add(rec["id"], name, str(v["view"]), MARK_KINDS[role], v["points"], who, "hair",
                  float(v.get("width") or 8), split_name, False,
                  (str(v.get("note") or "") + f" (carried from {v.get('stage')})").strip(), int(v["camera"].get("size") or 768))
        carried.append(name)
    if carried:
        marks.lift(rec["id"], carried, who)
        say(f"hair marks given again on {split_name} from the earlier split: {', '.join(carried)}")
    return carried


def hair_marks(rec: dict, split_arr: dict | None = None, split_name: str | None = None) -> dict:
    """The hair marks: {name: {"role", "faces" (of the split piece), "target_faces", "stage"}}. A mark lifted on the target
    (stage 00) is carried onto the split by the split's own record of which target face each of its faces was."""
    from . import marks
    out = {}
    tgt = store.stage_dir(rec, store.find_stage(rec, 0)).name
    for name, m in (rec.get("marks") or {}).items():
        role = _mark_role(name)
        if not role or m.get("purpose") != "hair":
            continue
        faces, d = marks.faces_of(rec["id"], name)
        if not faces:
            continue
        faces = np.asarray(faces, np.int64)
        row = {"role": role, "stage": d.get("stage"), "target_faces": faces if d.get("stage") == tgt else None}
        if d.get("stage") == tgt:
            if split_arr is not None:
                loc = {int(f): i for i, f in enumerate(split_arr["src_faces"])}
                row["faces"] = np.asarray([loc[f] for f in faces.tolist() if f in loc], np.int64)
                row["stage"] = split_name
            else:
                row["faces"] = np.zeros(0, np.int64)
        else:
            row["faces"] = faces
        out[name] = row
    return out


# ------------------------------------------------------------------------------------------------ hair.field
def _flow_views(rec):
    from .hair import common as C
    st = C.stage_with(rec, ("hair.flow",), "cameras.json")
    if st is None:
        raise store.StoreError(f"{rec['id']} has no flow pictures yet: run hair.flow first")
    d = store.stage_dir(rec, st)
    views = []
    for f in sorted(d.glob("*_flow.npz")):
        z = np.load(f, allow_pickle=False)
        views.append({"camera": json.loads(str(z["camera"])), "angle": z["angle"], "coherence": z["coherence"],
                      "mask": z["mask"], "face_at": z["face_at"]})
    if not views:
        raise store.StoreError(f"{store.stage_dir(rec, st).name} has no flow pictures")
    return st, views


def _scalp(rec, arr):
    from .hair import common as C
    from .head import template as tm
    st = C.head_fit_state(rec)
    t = tm.load(st.get("template") or "ict")
    Pt = np.asarray(st["P"], float)
    Fs = t["F"][tm.faces_of(t, ["face", "head_neck"])]
    Nt = C.vertex_normals(Pt, Fs)
    sc = np.nonzero(arr["scalp"])[0]
    return Pt[sc], Nt[sc], Pt, Fs


@op("hair.field", "change", "R5: the direction hair runs on its surface and through its volume. hair.flow's directions are "
    "cast onto the surface along each camera ray and averaged per point without sign; unseen parts are filled smoothly; "
    "signs are given by rule (away from the parting near it, down with gravity, toward a tie and away beyond it); the "
    "volume between scalp and surface is solved on a graph of about ten thousand points, cut along the parting, leaving the "
    "scalp. The shell is written again with the field's directions for its sheen. A new stage; a checkpoint first.",
    {"asset": "required"}, long=True)
def _hair_field(inp, who, ctx):
    from .hair import common as C, field as FD, shell as SH, pictures as PIC
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    _hair(rec)
    sst, sd, arr, meta = _split(rec)
    fst, views = _flow_views(rec)
    shst, shd = C.need_stage(rec, ("hair.shell",), "shell")
    sh_arr, sh_meta = C.load_state(shd)
    carried = _carry_split_marks(rec, store.stage_dir(rec, sst).name, who, say)
    if carried:
        rec = store.load(rec["id"])
    mk = hair_marks(rec, arr, store.stage_dir(rec, sst).name)
    for nm, m in mk.items():
        if m["stage"] != store.stage_dir(rec, sst).name:
            raise store.StoreError(f"the mark {nm!r} was lifted on {m['stage']}, not on the split in use "
                                   f"({store.stage_dir(rec, sst).name}): give it again (hair.mark)")
    S = C.subject(rec)
    k = meta["k"]
    scP, scN, _Pt, _Fs = _scalp(rec, arr)
    st, d = store.begin_stage(rec, "hair.field", who, {"from_split": store.stage_dir(rec, sst).name,
                                                       "from_flow": store.stage_dir(rec, fst).name,
                                                       "marks": sorted(mk)}, TOOLS + ["polysmith_hair_field"])
    try:
        r = FD.solve({"P": arr["P"], "F": arr["F"], "src_faces": arr["src_faces"]}, scP, scN, views, S, mk, k, say)
        # the shell, written again with the field's directions
        D = FD.at(sh_arr["P"], r["X"][r["kind"] == 0], r["V"][r["kind"] == 0])
        T = SH.tangents_from(sh_arr["N"], D)
        from PIL import Image
        colour = Image.open(shd / "hair_colour.png").convert("RGB")
        shell = {"P": sh_arr["P"], "F": sh_arr["F"], "UV": sh_arr["UV"], "N": sh_arr["N"], "T": T, "colour": colour}
        SH.write(d / "model.glb", shell)
        colour.save(d / "hair_colour.png")
        C.save_state(d, {"X": r["X"], "V": r["V"], "kind": r["kind"], "E": r["E"], "aniso": r["aniso"],
                         "side": r["side"], "parting_d": r["parting_d"], "crown": r["crown"],
                         "shell_P": sh_arr["P"], "shell_F": sh_arr["F"], "shell_UV": sh_arr["UV"], "shell_N": sh_arr["N"],
                         "shell_T": T},
                     {"k": k, "res": r["res"], "from_split": store.stage_dir(rec, sst).name,
                      "from_shell": store.stage_dir(rec, shst).name})
        fc = (D[sh_arr["F"]].mean(1) * 0.5 + 0.5) * 255
        pics = [PIC.mesh_pictures(sh_arr["P"], sh_arr["F"], d, "field_on_shell", colours=fc, shade=0.35)]
    except Exception:
        _fail(rec, d)
        raise
    store.finish_stage(rec, st, ctx.get("run_id", ""), r["res"])
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, **r["res"], "pictures": _pictures_line(pics),
                 "how_to_read": "colour is the direction: red +x (the head's left), green +y (up), blue +z (front); hair "
                                "running down reads dark green to purple", "axes": AXES}, "hair.strands")


# ------------------------------------------------------------------------------------------------ hair.strands
def _field(rec):
    from .hair import common as C
    st, d = C.need_stage(rec, ("hair.field",), "field")
    arr, meta = C.load_state(d)
    return st, d, arr, meta


def _blender_ready() -> bool:
    from . import settings
    s = settings.load()
    try:
        return bool(s.get("blender")) and Path(s["blender"]).is_file()
    except OSError:
        return False


@op("hair.strands", "change", "R6: guide strands, seeded evenly over the scalp and stepped along hair.field's directions "
    "to the hair's edge (put back on the skin if they would enter the head); then one more strand wherever no strand "
    "passes, traced both ways. Thousands, not tens of thousands. None under a braid. Saved as arrays and, where Blender "
    "is set up, as Blender hair curves (.blend). A new stage; a checkpoint first.",
    {"asset": "required", "seeds": "optional: how many from the scalp (default by tier: principal 3,000)",
     "seed": "optional: the random seed (default 7)"}, long=True)
def _hair_strands(inp, who, ctx):
    from .hair import common as C, strands as SR
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    _hair(rec)
    sst, sd, arr, meta = _split(rec)
    fst, fd, fa, fmeta = _field(rec)
    if fmeta.get("from_split") != store.stage_dir(rec, sst).name:
        raise store.StoreError(f"the field ({store.stage_dir(rec, fst).name}) was made on {fmeta.get('from_split')}, not on "
                               f"the split in use: run hair.field again")
    k = meta["k"]
    scP, scN, Pt, Fs = _scalp(rec, arr)
    from .head import template as tm
    st0 = C.head_fit_state(rec)
    t = tm.load(st0.get("template") or "ict")
    Fsc = t["F"][arr["scalp_faces"]]
    braid = [m["faces"] for m in hair_marks(rec, arr, store.stage_dir(rec, sst).name).values() if m["role"] == "braid"]
    braid_faces = np.concatenate(braid) if braid else None
    tier_ = rec.get("tier", "principal")
    seeds_before = SR.SEEDS.get(tier_)
    if inp.get("seeds"):                     # for this run only (the table is put back below; it once leaked into later
        SR.SEEDS[tier_] = int(inp["seeds"])  # runs in the same process)
    st, d = store.begin_stage(rec, "hair.strands", who, {"from_field": store.stage_dir(rec, fst).name,
                                                         "seeds": SR.SEEDS.get(tier_),
                                                         "seed": int(inp.get("seed") or 7), "step_mm": SR.STEP_MM},
                              TOOLS + ["polysmith_hair_strands"])
    try:
        shutil.copyfile(fd / "model.glb", d / "model.glb")
        try:
            g = SR.grow({"X": fa["X"], "V": fa["V"], "kind": fa["kind"]}, {"P": arr["P"], "F": arr["F"]}, Pt, Fs, Fsc, k,
                        rec.get("tier", "principal"), braid_faces, int(inp.get("seed") or 7), say)
        finally:
            SR.SEEDS[tier_] = seeds_before
        pts, counts = SR.pack(g["strands"])
        np.savez_compressed(d / "strands.npz", points=pts, counts=counts, from_scalp=g["from_scalp"],
                            meta=np.asarray(json.dumps({"k": k, "units": "the likeness target's", "space": "glTF, Y up"})))
        S = C.subject(rec)
        pics = [SR.picture(g["strands"], S, arr["src_faces"], d)]
        res = dict(g["res"])
        if _blender_ready():
            from . import blender
            try:
                br = blender.run("hair_curves.py", ["--strands", str(d / "strands.npz"), "--shell", str(d / "model.glb"),
                                                    "--to", str(d / "hair_curves.blend")], d / "_run", name="hair_curves",
                                 who=who, say=say)
                res["blender_curves"] = {"curves": br.get("curves"), "file": _rel(d / "hair_curves.blend")}
            except Exception as e:  # noqa: BLE001
                res["blender_curves"] = {"error": str(e)[:400]}
        else:
            res["blender_curves"] = {"made": False, "why": "Blender is not reachable from here; hair_steps.bat curves "
                                                           "makes them on the computer that has it"}
        C.save_state(d, {"points": pts, "counts": counts}, {"k": k, "res": res,
                                                             "from_field": store.stage_dir(rec, fst).name,
                                                             "from_split": store.stage_dir(rec, sst).name})
    except Exception:
        _fail(rec, d)
        raise
    store.finish_stage(rec, st, ctx.get("run_id", ""), res)
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, **res, "pictures": _pictures_line(pics),
                 "axes": AXES}, "look at the strands; then hair.cards")


@op("hair.curves", "change", "Blender hair curves (.blend) from the newest hair.strands, on a computer with Blender "
    "(hair.strands makes them itself when it can reach Blender). Writes beside the strands; changes no stage.",
    {"asset": "required"}, long=True)
def _hair_curves(inp, who, ctx):
    from . import blender
    rec = store.load(_asset(inp))
    st = None
    for s in reversed(store.live_stages(rec)):
        if s["op"] == "hair.strands":
            st = s
            break
    if st is None:
        raise store.StoreError("no hair.strands yet")
    d = store.stage_dir(rec, st)
    store.check_tools(rec, ["blender"])
    br = blender.run("hair_curves.py", ["--strands", str(d / "strands.npz"), "--shell", str(d / "model.glb"),
                                        "--to", str(d / "hair_curves.blend")], d / "_run_curves", name="hair_curves",
                     who=who, say=ctx.get("say"))
    return done({"asset": rec["id"], "stage": d.name, "curves": br.get("curves"), "points": br.get("points"),
                 "file": _rel(d / "hair_curves.blend"), "blender": br.get("blender")})


# ------------------------------------------------------------------------------------------------ hair.cards
def _strands(rec):
    from .hair import common as C, strands as SR
    st, d = C.need_stage(rec, ("hair.strands",), "strands")
    arr, meta = C.load_state(d)
    return st, d, SR.unpack(arr["points"], arr["counts"]), meta


def _head_centre(rec) -> np.ndarray:
    from .hair import common as C
    from .head import template as tm
    st = C.head_fit_state(rec)
    t = tm.load(st.get("template") or "ict")
    Pt = np.asarray(st["P"], float)
    hn = Pt[t["parts"]["head_neck"]]
    eL, eR = Pt[t["parts"]["eyeball_L"]].mean(0), Pt[t["parts"]["eyeball_R"]].mean(0)
    c = (eL + eR) / 2
    c[2] = (hn[:, 2].min() + hn[:, 2].max()) / 2           # the skull's middle, front to back, at the eyes' height
    return c


@op("hair.cards", "change", "R7: strips of textured hair over a thin shell. The strands are clustered by shape; one strip "
    "along each cluster's mean strand, as wide as the cluster, turned to face out, crossed where the cluster is thick; "
    "each cluster's strands (and child hairs beside them) drawn into its strip's texture (colour, cut-out, depth as a "
    "normal map, flow, root to tip); the textures clustered again so strips share them; one atlas; a cap on the scalp "
    "with a soft hairline; the shell two millimetres in. Meshes Hair (thin shell) and HairCards. A new stage.",
    {"asset": "required", "cards": "optional: how many strips (default by tier: principal 260)", "seed": "optional",
     "under": "optional: inner (a dark matt cap inside the hair's volume; the default for principal and film, build R) "
              "| shell (the generated shell two millimetres in; the default below)",
     "bake": "optional: false leaves the inner cap one flat dark colour (default: the groom baked onto it)",
     "layers": "optional: false leaves out the base layer and the flyaways (default on over the inner cap)",
     "root_fade": "optional: the share of a strip's length its root fades in over (default 0.15 over the inner cap)",
     "curl": "optional: true makes the strips curls (build R, R4.4): every strip crossed, as wide as the tier allows, and "
             "its tile's strands coiled when hair.tiles renders them (curl.json)",
     "jaw_knots_deg": "optional: leave out strips bending more than this many degrees where they hang below the jaw in "
                      "front (off by default: on one subject it took a swept lock with the knot)"},
    long=True)
def _hair_cards(inp, who, ctx):
    from PIL import Image
    from .hair import common as C, cards as CD, shell as SH, pictures as PIC
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    _hair(rec)
    sst, sd, arr, meta = _split(rec)
    rst, rd, strands, rmeta = _strands(rec)
    fst, fd, fa, fmeta = _field(rec)
    k = meta["k"]
    cards_before = dict(CD.CARDS)
    if inp.get("cards"):                     # for this run only (put back at the end)
        CD.CARDS[rec.get("tier", "principal")] = int(inp["cards"])
    from .head import template as tm
    st0 = C.head_fit_state(rec)
    t = tm.load(st0.get("template") or "ict")
    Pt = np.asarray(st0["P"], float)
    Fsc = t["F"][arr["scalp_faces"]]
    st, d = store.begin_stage(rec, "hair.cards", who, {"from_strands": store.stage_dir(rec, rst).name,
                                                       "cards": CD.CARDS.get(rec.get("tier", "principal")),
                                                       "tile": CD.TILE, "shared": CD.SHARED},
                              TOOLS + ["polysmith_hair_cards"])
    try:
        rng = np.random.default_rng(int(inp.get("seed") or 11))
        # strips by the hair's area: the tier's count is for a full head of long hair (0.35 m2); hair gathered close to
        # the head converges where it is gathered, and as many strips there would pile up
        area = float((meta.get("res") or {}).get("area_m2") or CD.FULL_AREA_M2)
        CD.AREA_SHARE = min(1.0, area / CD.FULL_AREA_M2)
        S_ = C.subject(rec)
        fc = S_["fcol"][arr["src_faces"]]
        from scipy.spatial import cKDTree as _T
        tree_ = _T(arr["P"][arr["F"]].mean(1))
        def local_colour(pts):
            # the hair's colour where a strip lies, over a few centimetres of the target (a generated texture is
            # blotchy face to face; a skin-coloured blotch on the crown must not become a strip's colour)
            _d, j = tree_.query(pts, k=LOCAL_COLOUR_FACES)
            return np.median(fc[j], axis=1)
        base_rgb = np.percentile(fc, 90, axis=0)
        # the outline and the hairline: the split's open edge and the scalp's edge (L3)
        eps = [arr["P"][lp] for lp in C.boundary_loops(arr["F"])] + [Pt[lp] for lp in C.boundary_loops(Fsc)]
        edge_pts = np.concatenate(eps) if eps else None
        _s1, _s2, Pt_h, Fs_h = _scalp(rec, arr)
        tier_ = rec.get("tier", "principal")
        od_limit = float(json.loads((paths.root() / "gate" / "hair_sets" / "hair.json").read_text(encoding="utf-8"))
                         .get("limits", {}).get("overdraw_p95", 0) or 16)
        tries = []
        cross_before, edge_before = CD.CROSS_AT, CD.EDGE_WIDTH_SHARE
        layers_before = (CD.ROOT_FADE, CD.LAYERS, CD.CURL_SPINE, CD.JAW_KNOT_DEG)
        if inp.get("jaw_knots_deg") is not None:
            CD.JAW_KNOT_DEG = float(inp["jaw_knots_deg"])
        from .hair import fallback as FB2
        if str(inp.get("under") or ("inner" if tier_ in FB2.STRANDS_FIRST_TIERS else "shell")) == "inner":
            CD.EDGE_WIDTH_SHARE = CD.STRIP_EDGE_SHARE_INNER      # build R: over the inner cap strips keep their width
            # build R, item 3: soft roots, a base layer over the crown, flyaways at the outline
            CD.ROOT_FADE = float(inp.get("root_fade", ROOT_FADE_INNER))
            CD.LAYERS = bool(inp.get("layers", True))
            # build R: over the inner cap a small hair keeps most of the tier's strips (the braided subject's area gave
            # it 120, too few to cover the cap; the overdraw limit still takes them down where they pile up)
            CD.AREA_SHARE = max(CD.AREA_SHARE, AREA_SHARE_MIN_INNER)
        if inp.get("curl"):
            CD.CROSS_AT = 0.0                     # build R, R4.4: a curl clump is round, so every strip is crossed
            CD.CURL_SPINE = (float(inp.get("curl_spine_radius_mm", CURL_SPINE_MM[0])),
                             float(inp.get("curl_spine_pitch_mm", CURL_SPINE_MM[1])))
        for attempt in range(3):
            # build F: strips made again, fewer, while the Hair set's overdraw would be over its limit (the wavy
            # subject's fuller scalp drew 17 layers at 220 strips, 15 at 190)
            cd = CD.make(strands, k, tier_, _head_centre(rec), arr["hair_colour"], np.random.default_rng(int(inp.get("seed") or 11)),
                         say, scalp=(Pt, Fsc), base_rgb=base_rgb, local_colour=local_colour, edge_pts=edge_pts)
            cap = CD.cap_mesh(Pt, Fsc, k, cd["cap_slot"], cd["atlas"])
            cap["C"][:, :3] = np.clip(local_colour(cap["P"]) / np.maximum(base_rgb, 1.0), 0, 1)
            if str(inp.get("under") or ("inner" if tier_ in FB2.STRANDS_FIRST_TIERS else "shell")) == "inner":
                # build R: over the inner cap the strips' own cap takes the hair's colour, a little darker, not the
                # generated model's blotches (its crown painted in pale highlights read as bare: run 20261212-174520)
                cap["C"][:, :3] = np.clip(np.asarray(arr["hair_colour"], float) * CAP_SHADE_INNER
                                          / np.maximum(base_rgb, 1.0), 0, 1)
            # build F, F2: short fine strips along the hairline, over the cap's feathered edge
            from .hair import fallback as FB0
            fringe = CD.hairline_strips(cap, (Pt_h, Fs_h), k, cd["atlas"], 0, rng, cover_P=np.concatenate(cd["P"]),
                                        natural=tier_ in FB0.STRANDS_FIRST_TIERS)   # build R, R4.2
            if fringe["strips"]:
                cap = CD.join_pieces(cap, fringe)
            cd["res"]["hairline_strips"] = fringe["strips"]
            if CD.LAYERS:
                # build R: hair draped over the temples where the generated model has hair over that skin
                dr_ = CD.temple_drape(cap, (Pt_h, Fs_h), k, cd["atlas"], cd.get("dense_slot", 0), _head_centre(rec),
                                      arr["P"][arr["F"]].mean(1), rng)
                if dr_["strips"]:
                    cap = CD.join_pieces(cap, dr_)
                cd["res"]["temple_drape"] = {"strips": dr_["strips"],
                                             "left_out_where_the_model_has_no_hair": dr_.get("left_out_where_the_model_has_no_hair", 0)}
                # and the nape curtain behind, so the back of the head is not seen through the hanging locks
                nc_ = CD.temple_drape(cap, (Pt_h, Fs_h), k, cd["atlas"], cd.get("dense_slot", 0), _head_centre(rec),
                                      arr["P"][arr["F"]].mean(1), rng, where="nape")
                if nc_["strips"]:
                    cap = CD.join_pieces(cap, nc_)
                cd["res"]["nape_curtain"] = {"strips": nc_["strips"],
                                             "left_out_where_the_model_has_no_hair": nc_.get("left_out_where_the_model_has_no_hair", 0)}
            cm = CD.merged(cd, cap)
            od = CD.overdraw_p95(cm, np.asarray(fa["shell_P"], float), Pt_h, shell_F=np.asarray(fa["shell_F"]))
            tries.append({"strips_asked": CD.CARDS.get(tier_), "cards": cd["res"].get("cards"), "overdraw_p95": od})
            if od <= od_limit or inp.get("cards"):
                break
            CD.CARDS[tier_] = int(CD.CARDS.get(tier_, 220) * 0.87)
            say(f"hair.cards: about {od:.0f} layers at the 95th percentile (limit {od_limit:.0f}): fewer strips")
        CD.CROSS_AT, CD.EDGE_WIDTH_SHARE = cross_before, edge_before
        CD.ROOT_FADE, CD.LAYERS, CD.CURL_SPINE, CD.JAW_KNOT_DEG = layers_before
        cd["res"]["overdraw_estimate"] = tries
        if inp.get("curl"):
            cu = {"_about": "build R, R4.4: the tiles' strands are coiled when Blender renders them",
                  "radius_tile_widths": float(inp.get("curl_radius", CURL_TILE[0])), "turns_along_tile": float(inp.get("curl_turns", CURL_TILE[1]))}
            (d / "curl.json").write_text(json.dumps(cu, indent=1), encoding="utf-8")
            cd["res"]["curl"] = cu
        colour = Image.open(fd / "hair_colour.png").convert("RGB")
        shell = {"P": fa["shell_P"], "F": fa["shell_F"], "UV": fa["shell_UV"], "N": fa["shell_N"], "T": fa["shell_T"],
                 "colour": colour}
        _scP, _scN, Pt_, Fs_ = _scalp(rec, arr)
        from .hair import fallback as FB_
        under = str(inp.get("under") or ("inner" if rec.get("tier", "principal") in FB_.STRANDS_FIRST_TIERS else "shell"))
        inner_res = None
        if under == "inner":
            # build R, R4.1: a principal person's strips lie over a dark matt cap inside the hair's volume; no piece of
            # the generated surface is kept, but for a marked braid (a solid lock, kept so: build R's ruling)
            ic = CD.inner_cap(Pt, Fsc, np.asarray(fa["shell_P"], float), np.asarray(fa["shell_F"]), k,
                              arr["hair_colour"], say)
            if inp.get("bake", True):
                # build R, item 1: the groom painted onto the cap (a gap between strips shows hair)
                ic = CD.bake_groom(ic, strands, k, arr["hair_colour"], say)
            # build R: under the crown, the cap raised to just below the strips' smooth height (a gap shows hair there,
            # not a drop to the scalp)
            ic = CD.raise_cap(ic, cd.get("crown_field"), (Pt, Fsc), _head_centre(rec), k)
            say(f"hair.cards: the inner cap raised under the crown at {ic['res'].get('crown_raised', 0)} vertices "
                f"(at most {ic['res'].get('crown_raised_mm_max', 0)} mm)")
            braid_pts = None
            bm = [m for m in hair_marks(rec).values() if m["role"] == "braid" and m.get("target_faces") is not None]
            if bm:
                from .geom.meshio import Glb as _G
                g0_ = _G.load(store.stage_dir(rec, store.find_stage(rec, 0)) / "model.glb").mesh()
                tf = np.concatenate([m["target_faces"] for m in bm])
                braid_pts = C.placed_target(rec, g0_["P"])[g0_["F"][tf]].mean(1)
            solid = CD.keep_solid(CD.thin_shell(shell, k, (Pt_, Fs_)), braid_pts, k)
            thin = CD.with_solid(ic, solid, colour)
            if solid is None:
                thin.update({"material_name": CD.INNER_CAP_NAME, "roughness": 1.0, "anisotropy": None})
            inner_res = thin["res"]
            say(f"hair.cards: under the strips only the inner cap{' and the marked braid (' + str(solid['faces']) + ' faces)' if solid else ''}; "
                "no generated surface kept")
        else:
            thin = CD.thin_shell(shell, k, (Pt_, Fs_))
        SH.write(d / "model.glb", thin,
                 extra_meshes=[{"name": "HairCards", "P": cm["P"], "F": cm["F"], "N": cm["N"], "UV": cm["UV"], "T": cm["T"],
                                "C": cm["C"], "material": 1}],
                 extra_materials=[CD.material(cd["atlas"])])
        cd["atlas"]["colour"].save(d / "hair_atlas.png")
        cd["atlas"]["normal"].save(d / "hair_atlas_normal.png")
        cd["atlas"]["flow"].save(d / "hair_flow.png")
        CD.save_tile_strands(d / "tile_strands.npz", cd["tile_strands"], CD.TILE)
        # build R: when this cut's tiles have exactly the strands (and curls) of an earlier cut with rendered tiles, newest
        # first, its tiles are carried over (a re-cut that changes only the strips' shape need not render 31 tiles
        # again; a cut put back after a tried one finds its own); said in the result
        reused = None
        try:
            new_h = store.sha256(d / "tile_strands.npz")
            new_c = (d / "curl.json").read_text(encoding="utf-8") if (d / "curl.json").is_file() else ""
            for s_old in reversed(store.live_stages(rec)):
                if s_old["op"] != "hair.cards" or s_old is st:
                    continue
                od_ = store.stage_dir(rec, s_old)
                if od_ == d or not (od_ / "tiles_blender.png").is_file() or not (od_ / "tile_strands.npz").is_file():
                    continue
                old_c = (od_ / "curl.json").read_text(encoding="utf-8") if (od_ / "curl.json").is_file() else ""
                if store.sha256(od_ / "tile_strands.npz") == new_h and old_c == new_c:
                    shutil.copyfile(od_ / "tiles_blender.png", d / "tiles_blender.png")
                    reused = od_.name
                    say(f"hair.cards: the tiles' strands are the same as {od_.name}'s: its rendered tiles carried over")
                    break
        except Exception as e:  # noqa: BLE001 - the tiles are rendered again instead
            say(f"hair.cards: tiles not carried over ({e})")
        cd["res"]["tiles_carried_over_from"] = reused
        (thin["colour"] if under == "inner" else colour).save(d / "hair_colour.png")
        C.save_state(d, {"cards_P": cm["P"], "cards_F": cm["F"], "cards_N": cm["N"], "cards_UV": cm["UV"],
                         "cards_T": cm["T"], "cards_C": cm["C"], "shell_P": thin["P"], "shell_F": thin["F"],
                         "shell_UV": thin["UV"], "shell_N": thin["N"], "shell_T": thin["T"],
                         "n_card_vertices": np.asarray(sum(len(p) for p in cd["P"]))},
                     {"k": k, "res": {**cd["res"], "cap_triangles": int(len(cap["F"]))},
                      "from_strands": store.stage_dir(rec, rst).name, "under": under, "inner_cap": inner_res,
                      "inner_material": bool(under == "inner" and thin.get("material_name") == CD.INNER_CAP_NAME)})
        # pictures: the cards alone (their cut-out colour), and over the thin shell
        atl = np.asarray(cd["atlas"]["colour"])
        pics = [PIC.mesh_pictures(np.r_[cm["P"], thin["P"]], np.r_[cm["F"], thin["F"] + len(cm["P"])], d, "cards_clay",
                                  shade=0.9)]
        pics.append(_cards_picture(cm, thin, cd["atlas"], d, PIC))
    except Exception:
        CD.CARDS.clear()
        CD.CARDS.update(cards_before)
        CD.ROOT_FADE, CD.LAYERS, CD.CURL_SPINE, CD.CROSS_AT, CD.JAW_KNOT_DEG = 0.0, False, None, 0.8, None
        _fail(rec, d)
        raise
    res = {**cd["res"], "under": under, "inner_cap": inner_res,
           "cap_triangles": int(len(cap["F"])), "cap_hairline_vertices": cap["edge_vertices"],
           "shell_triangles": int(len(thin["F"])),
           "triangles_total": int(len(thin["F"]) + len(cm["F"]))}
    CD.CARDS.clear()
    CD.CARDS.update(cards_before)
    store.finish_stage(rec, st, ctx.get("run_id", ""), res)
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, **res,
                 "pictures": _pictures_line(pics) + [_rel(d / "hair_atlas.png")], "axes": AXES}, "hair.bones")


def _cards_picture(cm, thin, atlas, d, PIC):
    """The cards with their cut-out, drawn over the thin shell (Polysmith's own renderer: alpha below the cut-off is
    left out, as the engine's hash does on average)."""
    from PIL import Image
    from .head import render
    from .geom import cameras
    atl = np.asarray(atlas["colour"]).astype(np.float64)
    P = np.r_[thin["P"], cm["P"]]
    c, r = PIC.frame(P)
    ims = []
    for _n, az, el in PIC.VIEWS:
        cam = PIC.cam(az, el, c, r, 384)
        # draw the shell, then the cards on top where their cut-out is solid and nearer
        a = render.render(thin["P"], thin["F"], cam, thin["UV"], [np.asarray(thin["colour"])],
                          np.zeros(len(thin["F"]), np.int64), shade=0.5)
        b = render.render(cm["P"], cm["F"], cam, cm["UV"], [atl[..., :3]], np.zeros(len(cm["F"]), np.int64), shade=0.5)
        al = render.render(cm["P"], cm["F"], cam, cm["UV"], [np.repeat(atl[..., 3:], 3, 2)],
                           np.zeros(len(cm["F"]), np.int64))["rgb"][..., 0] / 255.0
        bf = b["face_at"] >= 0
        nearer = bf & ((a["face_at"] < 0) | (b["depth"] < a["depth"]))
        out = a["rgb"].astype(float)
        m = nearer & (al > 0.35)
        out[m] = b["rgb"][m]
        ims.append(out.astype(np.uint8))
    p = d / "cards.png"
    PIC.grid(ims).save(p)
    return p


# ------------------------------------------------------------------------------------------------ hair.bones
def _head_join(rec):
    """The head asset's newest head.join: (body joints world positions by name, head_scale, translation, head joint)."""
    from .geom.meshio import Glb
    head = store.load(_hair(rec)["head_asset"])
    for st in reversed(store.live_stages(head)):
        if st["op"] == "head.join" and st.get("result"):
            r = st["result"]
            out = {"scale": float(r["head_scale"]), "T": np.asarray(r["translation_m"], float), "joints": {},
                   "head_joint": "Head", "stage": store.stage_dir(head, st).name,
                   "model": store.stage_dir(head, st) / "model.glb"}
            try:
                jj = json.loads((store.stage_dir(head, st) / "join.json").read_text(encoding="utf-8"))
                out["head_joint"] = jj.get("head_joint") or "Head"
                out["neck_joint"] = jj.get("neck_joint") or "Neck"
            except (OSError, ValueError):
                pass
            try:
                g = Glb.load(head.get("head", {}).get("body") and (store.folder(head["id"]) / head["head"]["body"]))
                M = g.world_matrices()
                for i, n in enumerate(g.j.get("nodes") or []):
                    if i in M and n.get("name"):
                        out["joints"][n["name"]] = M[i][:3, 3]
            except Exception:  # noqa: BLE001
                pass
            return out
    return None


def _colliders(rec, k, centre) -> tuple[list[dict], list[str]]:
    from .hair import common as C
    from .head import template as tm
    st = C.head_fit_state(rec)
    t = tm.load(st.get("template") or "ict")
    Pt = np.asarray(st["P"], float)
    hn = Pt[t["parts"]["head_neck"]]
    face = Pt[t["parts"]["face"]]
    eye_y = centre[1]
    skull = hn[hn[:, 1] > eye_y]
    r_head = float(np.median(np.linalg.norm(skull - centre, axis=1)))
    cols = [{"name": "head", "kind": "sphere", "bone": "Head", "centre": centre.tolist(), "radius": r_head,
             "radius_m": round(r_head * k, 4)}]
    says = []
    neck = hn[hn[:, 1] < face[:, 1].min()]
    if len(neck) > 20:
        top = neck[neck[:, 1] > np.percentile(neck[:, 1], 85)].mean(0)
        bot = neck[neck[:, 1] < np.percentile(neck[:, 1], 15)].mean(0)
        r = float(np.median(np.linalg.norm((neck - neck.mean(0))[:, [0, 2]], axis=1)))
        cols.append({"name": "neck", "kind": "capsule", "bone": "Neck", "from": top.tolist(), "to": bot.tolist(),
                     "radius": r, "radius_m": round(r * k, 4)})
    hj = _head_join(rec)
    found = 0
    if hj and hj["joints"]:
        for side in ("Left", "Right"):
            nm = next((n for n in hj["joints"] if n.endswith(f"{side}Arm")), None)
            if nm:
                p = (np.asarray(hj["joints"][nm]) - hj["T"]) / hj["scale"]
                r = 0.06 / k
                cols.append({"name": f"shoulder_{side.lower()}", "kind": "sphere", "bone": nm, "centre": p.tolist(),
                             "radius": r, "radius_m": 0.06})
                found += 1
        cols[0]["bone"] = hj["head_joint"]
        if len(cols) > 1 and cols[1]["name"] == "neck":
            cols[1]["bone"] = hj.get("neck_joint", "Neck")
    if found < 2:
        says.append("shoulder colliders: the head's body was not found or has no LeftArm/RightArm joint; placed by rule")
        base = neck[neck[:, 1] < np.percentile(neck[:, 1], 10)].mean(0) if len(neck) > 20 else centre - [0, 0.15 / k, 0]
        for side, sx in (("left", 1), ("right", -1)):
            if any(c["name"] == f"shoulder_{side}" for c in cols):
                continue
            p = base + np.array([sx * 0.15 / k, -0.03 / k, -0.01 / k])
            cols.append({"name": f"shoulder_{side}", "kind": "sphere", "bone": f"{side.title()}Shoulder", "centre": p.tolist(),
                         "radius": 0.06 / k, "radius_m": 0.06, "by_rule": True})
    return cols, says


@op("hair.bones", "change", "R8: a few bone chains down the hair (long hair about eight, grouped by where the strands' "
    "roots sit; a tie or braid one each), the shell and strips weighted to them (two nearest chains, the joints either side, "
    "the root zone to the head), and head, neck and shoulder colliders; written as a skinned .glb and hair_sway.json for "
    "the engine's spring bones. A new stage; a checkpoint first.",
    {"asset": "required", "chains": "optional: how many for loose hair (default by tier: principal 8)"}, long=True)
def _hair_bones(inp, who, ctx):
    from PIL import Image
    from scipy.spatial import cKDTree
    from .hair import common as C, bones as BN, cards as CD, shell as SH
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    _hair(rec)
    sst, sd, arr, meta = _split(rec)
    rst, rd, strands, rmeta = _strands(rec)
    k = meta["k"]
    z = np.load(rd / "strands.npz")
    from_scalp = z["from_scalp"]
    cst = C.stage_with(rec, ("hair.cards", "hair.ringlets"))
    if inp.get("chains"):
        BN.CHAINS[rec.get("tier", "principal")] = int(inp["chains"])
    centre = _head_centre(rec)
    marked = {}
    for nm, m in hair_marks(rec, arr, store.stage_dir(rec, sst).name).items():
        if m["role"] in ("tie", "braid"):
            marked[nm] = arr["P"][arr["F"][m["faces"]]].mean(1)
    st, d = store.begin_stage(rec, "hair.bones", who, {"from_strands": store.stage_dir(rec, rst).name,
                                                       "from_cards": store.stage_dir(rec, cst).name if cst else None,
                                                       "chains": BN.CHAINS.get(rec.get("tier", "principal")),
                                                       "joints": BN.JOINTS}, TOOLS + ["polysmith_hair_bones"])
    try:
        ch = BN.chains(strands, from_scalp, k, rec.get("tier", "principal"), centre, marked)
        bones, first = BN.bones_of(ch, centre)
        scP, _scN, _Pt, _Fs = _scalp(rec, arr)
        stree = cKDTree(scP)
        if cst:
            ca, cmeta = C.load_state(store.stage_dir(rec, cst))
            cd_dir = store.stage_dir(rec, cst)
            shell = {"P": ca["shell_P"], "F": ca["shell_F"], "UV": ca["shell_UV"], "N": ca["shell_N"], "T": ca["shell_T"],
                     "colour": Image.open(cd_dir / "hair_colour.png").convert("RGB")}
            if cmeta.get("inner_material"):          # build R, R4.1: the inner cap stays matt with no sheen
                shell.update({"material_name": CD.INNER_CAP_NAME, "roughness": 1.0, "anisotropy": None})
            cards = {"name": "HairCards", "P": ca["cards_P"], "F": ca["cards_F"], "N": ca["cards_N"], "UV": ca["cards_UV"],
                     "T": ca["cards_T"], "C": ca["cards_C"], "material": 1}
            atlas = {"colour": Image.open(cd_dir / "hair_atlas.png"), "normal": Image.open(cd_dir / "hair_atlas_normal.png")}
            for f in ("hair_atlas.png", "hair_atlas_normal.png", "hair_flow.png"):
                shutil.copyfile(cd_dir / f, d / f)
        else:
            fst, fd, fa, fmeta = _field(rec)
            shell = {"P": fa["shell_P"], "F": fa["shell_F"], "UV": fa["shell_UV"], "N": fa["shell_N"], "T": fa["shell_T"],
                     "colour": Image.open(fd / "hair_colour.png").convert("RGB")}
            cards, atlas = None, None
        BN.free_from(ch, stree, k)
        shell["F"] = np.array(shell["F"]); shell["N"] = np.array(shell["N"], float)
        flipped = C.orient_out(shell["P"], shell["F"], _Pt)
        C.normals_out(shell["P"], shell["N"], _Pt, shell["F"])
        sres = next(((x.get("result") or {}) for x in reversed(store.live_stages(rec)) if x["op"] == "hair.split"), {})
        zone = BN.root_zone_mm((sres.get("thickness_over_scalp_mm") or {}).get("median"))
        shell["joints"], shell["weights"] = BN.skin(shell["P"], ch, 0, first, stree, k, zone)
        extra, mats = [], []
        if cards is not None:
            cards["joints"], cards["weights"] = BN.skin(cards["P"], ch, 0, first, stree, k, zone)
            extra, mats = [cards], [CD.material(atlas)]
        SH.write(d / "model.glb", shell, extra_meshes=extra, extra_materials=mats, skin={"bones": bones, "name": "hair"})
        shell["colour"].save(d / "hair_colour.png")
        cols, says = _colliders(rec, k, centre)
        says += BN.fit_colliders(cols, ch, k)
        hj = _head_join(rec)
        sw = BN.sway(ch, cols, k, hj["head_joint"] if hj else "Head", hj["scale"] if hj else None)
        (d / "hair_sway.json").write_text(json.dumps(sw, indent=1), encoding="utf-8")
        C.save_state(d, {"chain_points": np.stack([c["points"] for c in ch])},
                     {"k": k, "chains": [c["name"] for c in ch], "bones": [b["name"] for b in bones]})
    except Exception:
        _fail(rec, d)
        raise
    res = {"chains": [{"name": c["name"], "strands": c["strands"],
                       "length_m": round(float(np.linalg.norm(np.diff(c["points"], axis=0), axis=1).sum()) * k, 3)}
                      for c in ch],
           "bones": len(bones), "shell_faces_turned_out": int(flipped),
           "held_on_the_skull": {c["name"]: c.get("free_from", 0) for c in ch}, "colliders": [{k2: c[k2] for k2 in ("name", "kind", "bone", "radius_m")} for c in cols],
           "skinned_meshes": ["Hair"] + (["HairCards"] if cards is not None else []), "says": says,
           "root_zone_mm": round(zone, 1),
           "sway_file": _rel(d / "hair_sway.json")}
    store.finish_stage(rec, st, ctx.get("run_id", ""), res)
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, **res, "axes": AXES}, "hair.gate")


# ------------------------------------------------------------------------------------------------ hair.fallback, hair.route
@op("hair.fallback", "change", "R9: a ready hairstyle from the library (MakeHuman's CC0 hair: afro01, bob01, bob02, braid01, "
    "long01, ponytail01, short01 to short04) fitted to the scalp: its base mesh's eyes onto the fitted head's eyes (one "
    "scale), every vertex inside the skull pushed out over the skin, the colour moved to the target's hair colour with "
    "its brightness and cut-out kept. Mesh Hair. A new stage; a checkpoint first.",
    {"fit": "optional: outline stretches the style to the target hair's outline (build 3b, L5)", "asset": "required", "style": "optional: a library style (default by hair.route: afro01 for tight curls, else "
                                   "long01, bob01 or short02 by the hair's length)"}, long=True)
def _hair_fallback(inp, who, ctx):
    # inp["fit"] == "outline": the style stretched to the target hair's outline (build 3b, L5)
    from .hair import common as C, fallback as FB, pictures as PIC
    rec = store.load(_asset(inp))
    _hair(rec)
    sst, sd, arr, meta = _split(rec)
    k = meta["k"]
    style = str(inp.get("style") or "")
    if not style:
        rt = _route(rec)
        if rt["route"] == "library":
            style = "afro01"
        else:
            lo = float(arr["P"][:, 1].min())
            eye_y = (np.asarray(C.subject_eyes(rec))[:, 1]).mean()
            drop_m = (eye_y - lo) * k
            style = "long01" if drop_m > 0.25 else ("bob01" if drop_m > 0.12 else "short02")
    scP, _scN, Pt, Fs = _scalp(rec, arr)
    eyes = C.subject_eyes(rec)
    st, d = store.begin_stage(rec, "hair.fallback", who, {"style": style, "fit": inp.get("fit") or "eyes"}, TOOLS + ["polysmith_hair_fallback",
                                                                                     "makehuman_assets"])
    try:
        r = FB.fit(style, eyes, Pt, Fs, k, arr["hair_colour"])
        if inp.get("fit") == "outline":          # L5: to the target's own hair outline
            eye_y = float(np.asarray(eyes)[:, 1].mean())
            r["P"], how = FB.fit_outline(r["P"], arr["P"], _head_centre(rec), eye_y)
            r["res"]["fitted_to_the_target_outline"] = how
        # build 3c: a library mesh is wound however its maker wound it; turned piece by piece to face away from the head
        # (the curl subject's afro faced it over 31% of the skull), its normals from the new winding
        r["F"] = np.array(r["F"])
        r["flipped"] = C.orient_out(r["P"], r["F"], np.asarray(C.head_fit_state(rec)["P"], float))
        r["N"] = C.vertex_normals(r["P"], r["F"])
        C.write_glb(d / "model.glb", [{"name": "Hair", "P": r["P"], "F": r["F"], "UV": r["UV"], "N": r["N"], "material": 0}],
                    [{"name": "HairLibrary", "maps": {"baseColorTexture": r["texture"]}, "alpha": "MASK", "cutoff": 0.5,
                      "double_sided": True, "roughness": 0.5, "extras": {"polysmith_hair": {"level": "library",
                                                                                         "style": style}}}],
                    extras={"polysmith": {"kind": "hair", "level": "library", "style": style}})
        r["texture"].save(d / "hair_library_colour.png")
        pics = [PIC.mesh_pictures(r["P"], r["F"], d, "fallback", uv=r["UV"], tex=r["texture"].convert("RGB"), shade=0.5)]
    except Exception:
        _fail(rec, d)
        raise
    store.finish_stage(rec, st, ctx.get("run_id", ""), r["res"])
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, **r["res"], "pictures": _pictures_line(pics),
                 "credit": "MakeHuman hair, CC0 (no credit required)", "axes": AXES}, "hair.gate")


def _route(rec) -> dict:
    from .hair import common as C, fallback as FB
    sres = None
    st = None
    for s in reversed(store.live_stages(rec)):
        if s["op"] == "hair.strands" and s.get("result"):
            sres = s["result"]
            break
    for s in reversed(store.live_stages(rec)):
        if s["op"] == "hair.flow" and s.get("result"):
            st = s["result"].get("views")
            break
    # build 3c, C7: the generated hair's own crumple over the skull (the curls the smoothed field cannot see)
    cc = None
    try:
        from scipy.spatial import cKDTree
        from .hair import shell as SH
        sst, sd, arr, meta = _split(rec)
        k = meta["k"]
        Pw, Fw, _i = C.weld(arr["P"], arr["F"], 1e-6 * float(np.ptp(arr["P"], 0).max()))
        u, inv = np.unique(Fw.ravel(), return_inverse=True)
        Pw, Fw = Pw[u], inv.reshape(-1, 3)
        _a, _b, Pt_, Fs_ = _scalp(rec, arr)
        sp = Pt_[np.unique(Fs_[arr["scalp"][Fs_].all(1)])]
        zone = cKDTree(sp).query(Pw[Fw].mean(1))[0] < SH.NEAR_SCALP_MM * 0.001 / k
        if zone.sum() > 50:
            Ps = C.taubin(Pw, Fw, SH.SMOOTH_ITERS)
            nf = C.face_normals(Ps, Fw)
            ns = SH.smooth_normals(Ps, Fw, 4)[Fw].sum(1)
            ns /= np.maximum(np.linalg.norm(ns, axis=1, keepdims=True), 1e-12)
            ang = np.degrees(np.arccos(np.clip((nf * ns).sum(1), -1, 1)))
            cc = float(np.median(ang[zone]))
    except Exception:  # noqa: BLE001
        cc = None
    return FB.route(sres, st, hair_marks(rec), cc, tier=rec.get("tier"))


@op("hair.route", "read", "Which way this hairstyle goes, by rule: strands and cards; braids kept solid (shell with a chain "
    "each); tight curls to the library (hair.fallback). Reads hair.flow's coherence and hair.strands' turning.",
    {"asset": "required"})
def _hair_route(inp, who, ctx):
    rec = store.load(_asset(inp))
    _hair(rec)
    return done({"asset": rec["id"], **_route(rec)})


# ------------------------------------------------------------------------------------------------ hair.gate
def _head_model(rec):
    """The head asset's newest head-only model (in the target's frame, as the hair is)."""
    head = store.load(_hair(rec)["head_asset"])
    for st in reversed(store.live_stages(head)):
        if st["op"].startswith("head.") and st["op"] != "head.join" and (store.stage_dir(head, st) / "model.glb").is_file():
            return store.stage_dir(head, st) / "model.glb", store.stage_dir(head, st).name
    return None, None


def _likeness(rec, arr, d, scalp=None, limits=None, k=None, head=None) -> dict:
    """L1 on stage folder d's model against the likeness target's hair (the faces the split took)."""
    from .geom.meshio import Glb
    from .hair import likeness as LK
    g = Glb.load(store.stage_dir(rec, store.find_stage(rec, 0)) / "model.glb")
    m = g.mesh()
    tex = [np.asarray(g.texture_image(mt, "baseColorTexture").convert("RGB")) for mt in m["materials"]]
    lim = {k2: v for k2, v in (limits or {}).items() if not k2.startswith("_")}
    # build Q, Q4.2: against the target where the hair was cut from it (placed on the fitted head), not where it stood
    from .hair import common as C_
    P_t = C_.placed_target(rec, m["P"])
    r = LK.measure({"P": P_t, "F": m["F"], "UV": m["UV"], "textures": tex, "face_material": m["face_material"]},
                   arr["src_faces"], d / "model.glb", lim, picture=d / "gate_likeness.png", scalp=scalp,
                   k=k, head=head, rec=rec, portrait_picture=d / "gate_portrait.png")
    r["picture"] = _rel(d / "gate_likeness.png")
    if r.get("portrait") and (d / "gate_portrait.png").is_file():
        r["portrait"]["picture"] = _rel(d / "gate_portrait.png")
    return r


@op("hair.gate", "change", "R10: the Hair set. First the numbers, from the hair's own file by Polysmith's renderer: scalp "
    "showing, strips seen edge-on, overdraw, triangles, likeness, and whether it holds (the shell wound toward the head, "
    "spring joints inside colliders, the crown's drop under the springs). Then the engine draws the hair on its head (front, three-quarters, "
    "profile, behind, from above, the hairline close, the head turned left and right caught moving and settled, wind, a "
    "moving light) with the hair's materials as a game sets them and its spring bones. numbers_only skips the engine.",
    {"asset": "required", "light": "optional: a light preset (default neutral_studio)", "stage": "optional: the stage to "
     "judge (default the newest of hair.bones, hair.cards, hair.fallback, hair.field, hair.shell)",
     "numbers_only": "optional: true measures and stops (no engine)",
     "flat_skin_tone": "optional: true draws a head with no skin (chalk) in the subject's measured skin tone, flat, and "
                       "says so (default false: a chalk head fails the set)"}, long=True)
def _hair_gate(inp, who, ctx):
    from .hair import common as C, gate_hair as GH
    from .head import template as tm
    rec = store.load(_asset(inp))
    _hair(rec)
    sst, sd, arr, meta = _split(rec)
    k = meta["k"]
    if inp.get("stage") == "bones":                 # build 3c: the hair before hair.look, for a side-by-side
        st = next((s for s in reversed(store.live_stages(rec)) if s["op"] == "hair.bones"), None)
        if st is None:
            raise store.StoreError("no hair.bones to judge")
    elif inp.get("stage"):
        st = store.find_stage(rec, inp["stage"])
    else:
        st = None
        for s in reversed(store.live_stages(rec)):
            if s["op"] in ("hair.look", "hair.bones", "hair.cards", "hair.fallback", "hair.field", "hair.shell"):
                st = s
                break
        if st is None:
            raise store.StoreError("nothing to judge yet: run hair.shell first")
    d = store.stage_dir(rec, st)
    hst = C.head_fit_state(rec)
    t = tm.load(hst.get("template") or "ict")
    Pt = np.asarray(hst["P"], float)
    sk = tm.faces_of(t, ["face", "head_neck"])
    scalp_F = t["F"][arr["scalp_faces"]]
    other = np.setdiff1d(sk, arr["scalp_faces"])
    S = json.loads((paths.root() / "gate" / "hair_sets" / "hair.json").read_text(encoding="utf-8"))
    numbers = GH.measure(d / "model.glb", Pt, scalp_F, Pt, t["F"][other], S.get("limits") or {}, k=k,
                         picture=d / "gate_scalp_showing.png")
    numbers["picture"] = _rel(d / "gate_scalp_showing.png")
    numbers["stage"] = d.name
    # L1 (build 3b): the hair against its target: outline, colour, a crumpled shell
    numbers["likeness"] = _likeness(rec, arr, d, scalp=Pt[np.unique(scalp_F)], limits=S.get("likeness"), k=k,
                                    head=(Pt, t["F"][sk]))
    # C1 (build 3c): does it hold in the engine? the shell wound toward the head over the skull, spring joints starting
    # inside a collider, the crown's drop under a spring step of our own
    from .hair import hold as HD
    sway_c1 = json.loads((d / "hair_sway.json").read_text(encoding="utf-8")) if (d / "hair_sway.json").is_file() else {}
    numbers["hold"] = HD.measure(d / "model.glb", sway_c1, scalp_F, Pt, _head_centre(rec), k, S.get("hold"))
    # build R, R0.7 (polysmith/hair/reads.py): does it read as hair? the outline drawn by the shell, flat panels off the
    # skull, a comb at the hairline, a step, edge or colour seam along the crown, a chalk head under the hair
    from .hair import reads as RD
    sc_ = np.nonzero(arr["scalp"])[0]
    crown_ = Pt[sc_][np.argmax(Pt[sc_][:, 1])] if len(sc_) else _head_centre(rec)
    skin_rgb = (sst.get("result") or {}).get("skin_colour_rgb")
    if skin_rgb is None and (sd / "run.json").is_file():
        skin_rgb = (json.loads((sd / "run.json").read_text(encoding="utf-8")).get("result") or {}).get("skin_colour_rgb")
    flat_tone = bool(inp.get("flat_skin_tone"))
    head_glb0, _hs0 = _head_model(rec)
    # a curl cut's crown is judged by its coils' largest diameter (radius x 1.3, both sides), not 4 mm
    coil_mm = None
    cst_ = C.stage_with(rec, ("hair.cards",), need="run.json")
    if cst_ is not None:
        cs_ = (json.loads((store.stage_dir(rec, cst_) / "run.json").read_text(encoding="utf-8")).get("result") or {})
        if cs_.get("curl_spine_mm"):
            coil_mm = 2 * 1.3 * float(cs_["curl_spine_mm"][0])
    numbers["reads"] = RD.measure(GH._meshes(d / "model.glb"), Pt, t["F"][sk], Pt, scalp_F, Pt, t["F"][sk], crown_, k,
                                  RD.limits(S), head_glb=head_glb0, flat_tone=flat_tone, picture_dir=d,
                                  skin_rgb=skin_rgb, hair_glb=d / "model.glb", coil_mm=coil_mm)
    numbers["fails"] = (list(numbers.get("fails") or []) + list(numbers["likeness"]["fails"])
                        + list(numbers["hold"]["fails"]) + list(numbers["reads"]["fails"]))
    if inp.get("numbers_only"):
        return done({"asset": rec["id"], "stage": d.name, "numbers": numbers}, "hair.gate without numbers_only on the "
                                                                                "computer that has the engine")
    head_glb, head_stage = _head_model(rec)
    sway = {}
    if (d / "hair_sway.json").is_file():
        sway = json.loads((d / "hair_sway.json").read_text(encoding="utf-8"))
    centre = _head_centre(rec)
    sc = np.nonzero(arr["scalp"])[0]
    hairline = Pt[sc][np.argmax(Pt[sc][:, 2])] if len(sc) else centre
    hp = arr["P"]
    crown = Pt[sc][np.argmax(Pt[sc][:, 1])] if len(sc) else centre
    points = {"centre": centre.tolist(), "hairline": hairline.tolist(), "crown": crown.tolist(),
              "span": float(np.ptp(hp[:, 1]))}
    # build R: until the braided, wavy and curl subjects' heads go through the head and skin chain (R4.5), a chalk head
    # may be drawn in the subject's measured skin tone, as a flat colour, for the hair to be judged on (said so)
    head_flat = skin_rgb if (flat_tone and numbers["reads"]["head"].get("chalk")) else None
    j = GH.run(rec, d / "model.glb", head_glb, sway, points, numbers, str(inp.get("light") or "neutral_studio"), who,
               ctx.get("say"), head_flat_rgb=head_flat)
    j["head_from"] = head_stage
    j["stills"] = [_rel(s) for s in j["stills"]]
    return done(j, "look at the stills (polysmith_pictures), then gate.result" if j["state"] != "failed"
                else "the measurement fails name what to fix")


@op("hair.seen", "change", "Build 3c, C2: after an engine gate, what the session saw in the stills, written into that run's "
    "judged.json as 'seen' (one line per still: what is wrong, or 'nothing seen wrong'). Every still of the run must have "
    "its line. What was seen, never a verdict: the look stays the owner's (gate.result).",
    {"asset": "required", "run": "optional: the gate run (default the asset's newest hair gate run)",
     "seen": "required: {still name: one line}"})
def _hair_seen(inp, who, ctx):
    rec = store.load(_asset(inp))
    _hair(rec)
    rid = inp.get("run") or (rec.get("gate") or {}).get("run")
    if not rid:
        raise store.StoreError("no gate run on this asset yet: run hair.gate first")
    jp = store.folder(rec["id"]) / "gate" / rid / "judged.json"
    if not jp.is_file():
        raise store.StoreError(f"no judged.json for run {rid}")
    j = json.loads(jp.read_text(encoding="utf-8"))
    seen = inp.get("seen") or {}
    if isinstance(seen, str):
        seen = json.loads(seen)
    names = [Path(s).stem for s in j.get("stills") or []]
    missing = [n for n in names if not str(seen.get(n, "")).strip()]
    if missing:
        raise store.StoreError("every still needs its line; missing: " + ", ".join(missing))
    j["seen"] = {n: str(seen[n]).strip() for n in names}
    j["seen_by"], j["seen_at"] = who, store.now()
    j["seen_wrong"] = [n for n in names if j["seen"][n].lower() != "nothing seen wrong"]
    jp.write_text(json.dumps(j, indent=1, default=str), encoding="utf-8")
    return done({"asset": rec["id"], "run": rid, "stills": len(names), "seen_wrong": j["seen_wrong"]},
                "the owner's look (gate.result)")


# ------------------------------------------------------------------------------------------------ hair.ringlets
@op("hair.ringlets", "change", "Build 3c, C7: tight curls as ringlets of our own: each a ribbon wound round its own hanging "
    "axis (the guide strand nearest its root, the hair's own flow), roots spread over the scalp, radius and pitch drawn "
    "per ringlet, over the thin shell; a stage shaped like hair.cards', so hair.bones and hair.look follow. A new stage; a "
    "checkpoint first.",
    {"asset": "required", "spacing_mm": "optional: between roots (default 16)", "radius_mm": "optional: [min, max] (6, 10)",
     "pitch_mm": "optional: [min, max] (16, 24)", "seed": "optional"}, long=True)
def _hair_ringlets(inp, who, ctx):
    from PIL import Image
    from .hair import common as C, cards as CD, shell as SH, ringlets as RG, pictures as PIC
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    _hair(rec)
    sst, sd, arr, meta = _split(rec)
    rst, rd, strands, rmeta = _strands(rec)
    fst, fd, fa, fmeta = _field(rec)
    k = meta["k"]
    before = (RG.SPACING_MM, RG.RADIUS_MM, RG.PITCH_MM)
    if inp.get("spacing_mm"):
        RG.SPACING_MM = float(inp["spacing_mm"])
    if inp.get("radius_mm"):
        RG.RADIUS_MM = tuple(float(x) for x in inp["radius_mm"])
    if inp.get("pitch_mm"):
        RG.PITCH_MM = tuple(float(x) for x in inp["pitch_mm"])
    st, d = store.begin_stage(rec, "hair.ringlets", who, {"from_strands": store.stage_dir(rec, rst).name,
                                                          "spacing_mm": RG.SPACING_MM, "radius_mm": RG.RADIUS_MM,
                                                          "pitch_mm": RG.PITCH_MM}, TOOLS + ["polysmith_hair_ringlets"])
    try:
        rng = np.random.default_rng(int(inp.get("seed") or 7))
        scP, _scN, Pt_, Fs_ = _scalp(rec, arr)
        colour = Image.open(fd / "hair_colour.png").convert("RGB")
        # the shell under the ringlets: one soft mass (a curly generated surface is shards), kept off the head
        sP = C.taubin(np.asarray(fa["shell_P"], float), np.asarray(fa["shell_F"]), RG.ENVELOPE_ROUNDS)
        sP, _l = C.keep_above(sP, Pt_, Fs_, 1.5 * 0.001 / k, 40 * 0.001 / k)
        sN = SH.smooth_normals(sP, np.asarray(fa["shell_F"]), 3)
        shell = {"P": sP, "F": fa["shell_F"], "UV": fa["shell_UV"], "N": sN,
                 "T": SH.tangents_from(sN, np.asarray(fa["shell_T"], float)[:, :3]), "colour": colour}
        thin = CD.thin_shell(shell, k, (Pt_, Fs_))
        thin["colour"] = RG.dark_shell_colour(thin.get("colour", colour))      # build F, F4: depth, not a helmet
        thin["roughness"] = RG.SHELL_ROUGHNESS
        from .head import template as tm_
        t_ = tm_.load(C.head_fit_state(rec).get("template") or "ict")
        face_pts = Pt_[np.asarray(t_["parts"]["narrow_face"])]
        eye_y = float(_head_centre(rec)[1])
        rg = RG.make(strands, scP, (Pt_, Fs_), k, _head_centre(rec), rng, target_hair=arr["P"],
                     envelope=(thin["P"], np.asarray(thin["F"])), face=(face_pts, eye_y + 0.045 / k))
        atlas = RG.tile(arr["hair_colour"], rng)
        # the cap on the scalp, as hair.cards lays it (its solid tile is the atlas's right half)
        cap = CD.cap_mesh(Pt_, Fs_[arr["scalp"][Fs_].all(1)], k, 1, atlas)
        fringe = CD.hairline_strips(cap, (Pt_, Fs_), k, atlas, 0, rng, cover_P=rg["P"])     # build F, F2: the hairline
        if fringe["strips"]:
            cap = CD.join_pieces(cap, fringe)
        rg["res"]["hairline_strips"] = fringe["strips"]
        cm = CD.merged({"P": [rg["P"]], "F": [rg["F"]], "N": [rg["N"]], "T": [rg["T"]], "UV": [rg["UV"]],
                        "C": [rg["C"]]}, cap)
        rg.update({k2: cm[k2] for k2 in ("P", "F", "N", "T", "UV", "C")})
        SH.write(d / "model.glb", thin,
                 extra_meshes=[{"name": "HairCards", "P": rg["P"], "F": rg["F"], "N": rg["N"], "UV": rg["UV"],
                                "T": rg["T"], "C": rg["C"], "material": 1}],
                 extra_materials=[CD.material(atlas)])
        atlas["colour"].save(d / "hair_atlas.png")
        atlas["normal"].save(d / "hair_atlas_normal.png")
        atlas["flow"].save(d / "hair_flow.png")
        colour.save(d / "hair_colour.png")
        # build F, F4: the ringlet tile's strands, so hair.tiles renders it in Blender from real hair
        CD.save_tile_strands(d / "tile_strands.npz", [{"slot": 0, "xy": (0, 0), "guides": RG.tile_guides(rng)}], RG.TILE)
        C.save_state(d, {"cards_P": rg["P"], "cards_F": rg["F"], "cards_N": rg["N"], "cards_UV": rg["UV"],
                         "cards_T": rg["T"], "cards_C": rg["C"], "shell_P": thin["P"], "shell_F": thin["F"],
                         "shell_UV": thin["UV"], "shell_N": thin["N"], "shell_T": thin["T"],
                         "n_card_vertices": np.asarray(len(rg["P"]))},
                     {"k": k, "res": rg["res"], "from_strands": store.stage_dir(rec, rst).name})
        pics = [PIC.mesh_pictures(np.r_[rg["P"], thin["P"]], np.r_[rg["F"], thin["F"] + len(rg["P"])], d, "ringlets_clay",
                                  shade=0.9)]
    except Exception:
        _fail(rec, d)
        raise
    finally:
        RG.SPACING_MM, RG.RADIUS_MM, RG.PITCH_MM = before
    res = {**rg["res"], "shell_triangles": int(len(thin["F"]))}
    store.finish_stage(rec, st, ctx.get("run_id", ""), res)
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, **res, "pictures": _pictures_line(pics)},
                "hair.bones, then hair.look")


# ------------------------------------------------------------------------------------------------ hair.tiles, hair.look
TILE_EDIT_WORDS = ("The same picture, exactly the same layout and size: each grey hair strip redrawn as real human hair, "
                   "fine individual strands clearly visible, gathered in small clumps, with soft light and shade along "
                   "each strand, following exactly the lines already drawn; the white ground stays plain white; no colour.")


def _cards_stage(rec):
    for s in reversed(store.live_stages(rec)):
        if s["op"] in ("hair.cards", "hair.ringlets") and (store.stage_dir(rec, s) / "tile_strands.npz").is_file():
            return s, store.stage_dir(rec, s)
    raise store.StoreError("no hair.cards or hair.ringlets stage with its tile strands (hair.cards from build 3c on, "
                           "hair.ringlets from build F on): run it again")


def tile_slots(d: Path) -> tuple[list, tuple]:
    z = np.load(d / "tile_strands.npz")
    xy = sorted({(int(a), int(b)) for a, b in z["xy"]})
    return xy, tuple(int(x) for x in z["tile"])


def _tiles_edit(rec, d: Path, atlas, slots, tile, conn, pol, say, seed: int) -> tuple:
    """C4 (b): the shared tiles repainted as 'strands made clear' by picture.edit, four tiles to a picture (each at twice
    its size, dark strands on white); an edit whose drawn hair moves off the tile's cut-out by more than 2 pixels (95th
    percentile of the outline's distance, at the tile's own size) is refused and that tile kept as it was."""
    import time
    from PIL import Image
    from scipy import ndimage
    from .comfy import flux2_graph as fg
    from .comfy.api import Comfy
    c = Comfy(conn)
    A = np.asarray(atlas.convert("RGBA"), np.float64) / 255
    out = np.zeros_like(A)
    tw, th = tile
    said = []
    for gi in range(0, len(slots), 4):
        grp = slots[gi:gi + 4]
        sheet = np.full((th * 2, tw * 2 * 4), 255.0)
        for j, (x0, y0) in enumerate(grp):
            a = A[y0:y0 + th, x0:x0 + tw, 3]
            big = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).resize((tw * 2, th * 2), Image.BILINEAR), float)
            sheet[:, j * tw * 2:(j + 1) * tw * 2] = 255 - big * 0.85
        vin = d / f"tiles_edit_in_{gi // 4}.png"
        Image.fromarray(sheet.astype(np.uint8)).convert("RGB").resize((1024, 1024 * th * 2 // (tw * 8))).save(vin)
        up = c.upload_image(vin)
        prefix = f"polysmith/hair_tiles_{rec['id']}_{gi // 4}_{int(time.time())}"
        wv, hv = Image.open(vin).size
        g = fg.edit([up], TILE_EDIT_WORDS, seed + gi, wv, hv, prefix, denoise=0.6)
        t0 = time.time()
        entry = pol.run(g, f"hair.tiles {rec['id']} {gi // 4}", timeout_sec=1800, heavy=False)
        outp = c.collect(entry, prefix, (".png",), Path(conn["output_folder"]) if conn.get("output_folder") else None,
                         t0 - 5, d / f"tiles_edit_out_{gi // 4}.png")
        e = np.asarray(Image.open(outp).convert("L").resize((tw * 4, th)), np.float64)
        for j, (x0, y0) in enumerate(grp):
            ej = e[:, j * tw:(j + 1) * tw]
            a = A[y0:y0 + th, x0:x0 + tw, 3]
            drawn = ej < np.percentile(ej, 95) - 25
            ours = a > 0.3
            if drawn.sum() < 50 or ours.sum() < 50:
                said.append(f"slot {x0},{y0}: nothing drawn; kept")
                continue
            dt_o = ndimage.distance_transform_edt(~ours)
            moved = float(np.percentile(dt_o[drawn], 95))
            if moved > 2.0:
                said.append(f"slot {x0},{y0}: the edit moved the cut-out {moved:.1f} px; refused, kept as it was")
                continue
            light = 1.0 - ej / 255.0                                  # dark strands drawn: the hair's light
            out[y0:y0 + th, x0:x0 + tw, :3] = light[..., None]
            out[y0:y0 + th, x0:x0 + tw, 3] = a                       # our cut-out kept
        say(f"hair.tiles: picture.edit {gi // 4 + 1} of {int(np.ceil(len(slots) / 4))}")
    return Image.fromarray((out * 255).round().astype(np.uint8), "RGBA"), said


@op("hair.tiles", "change", "Build 3c, C4: the strips' shared tiles made with real hair in them, beside the newest hair.cards "
    "(changes no stage; hair.look lays them on). source 'blender' grows hair curves along each tile's own strands and "
    "renders them in Cycles (Blender on this computer); 'edit' repaints the tiles as strands made clear on the picture.edit "
    "ability (one job per four tiles on the card, one at a time, only when it is free; an edit that moves the cut-out more "
    "than 2 px is refused); 'both' makes both and a side-by-side picture (tiles_side_by_side.png).",
    {"asset": "required", "source": "optional: blender (default) | edit | both", "samples": "optional: Cycles samples (48)",
     "wait": "optional: true waits for the card", "seed": "optional"}, long=True)
def _hair_tiles(inp, who, ctx):
    from PIL import Image
    from . import blender
    from .hair import look as LO
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    _hair(rec)
    cst, d = _cards_stage(rec)
    src = str(inp.get("source") or "blender")
    if src not in ("blender", "edit", "both"):
        raise store.StoreError("source: blender, edit or both")
    atlas = Image.open(d / "hair_atlas.png").convert("RGBA")
    slots, tile = tile_slots(d)
    res = {"stage": d.name, "source": src, "tiles": len(slots)}
    made = {}
    if src in ("blender", "both"):
        store.check_tools(rec, ["blender"])
        curl_ = json.loads((d / "curl.json").read_text(encoding="utf-8")) if (d / "curl.json").is_file() else None
        br = blender.run("hair_tiles.py", ["--strands", str(d / "tile_strands.npz"), "--size", f"{atlas.size[0]},{atlas.size[1]}",
                                           "--to", str(d / "tiles_blender.png"), "--samples", str(int(inp.get("samples") or 48))]
                         + (["--curl", f"{curl_['radius_tile_widths']},{curl_['turns_along_tile']}"] if curl_ else [])
                         + (["--children", str(int(inp.get("children") or (min(40, TILE_CHILDREN.get(rec.get("tier", "principal"), 30))
                                                                               if curl_ else TILE_CHILDREN.get(rec.get("tier", "principal"), 30))))]),
                         d / "_run_tiles", name="hair_tiles", who=who, say=say, minutes=40)
        res["blender"] = {k: br.get(k) for k in ("strands", "points", "render", "samples", "blender")}
        made["blender"] = Image.open(d / "tiles_blender.png").convert("RGBA")
    if src in ("edit", "both"):
        from .comfy.queue import Polite
        from .ops_things import _ready_connection, _card_free_or_refuse
        from . import settings
        conn, _r = _ready_connection("picture.edit")
        if not conn:
            raise store.StoreError("no ComfyUI is ready for picture.edit (comfy.check names the gap)")
        pol = Polite(conn, settings.load(), say=say)
        _card_free_or_refuse(conn, pol, bool(inp.get("wait")))
        im, said = _tiles_edit(rec, d, atlas, slots, tile, conn, pol, say, int(inp.get("seed") or 2026))
        im.save(d / "tiles_edit.png")
        res["edit"] = {"said": said}
        made["edit"] = im
    # the side-by-side: each way laid on the atlas as hair.look lays it, a few tiles, on grey, at twice their size
    cols = [("as made", atlas)] + [(k, LO.tiled_atlas(atlas, v, slots, tile)) for k, v in made.items()]
    tw, th = tile
    pick = slots[:6]
    rows = []
    for name, im in cols:
        A = np.asarray(im, np.float64) / 255
        strip = np.hstack([A[y0:y0 + th, x0:x0 + tw] for x0, y0 in pick])
        bg = np.full(strip.shape[:2] + (3,), 0.78)
        rows.append(strip[..., :3] * strip[..., 3:] + bg * (1 - strip[..., 3:]))
    sbs = np.vstack(rows)
    Image.fromarray((sbs * 255).astype(np.uint8)).resize((sbs.shape[1] * 2, sbs.shape[0] * 2), Image.NEAREST).save(
        d / "tiles_side_by_side.png")
    res["side_by_side"] = _rel(d / "tiles_side_by_side.png")
    res["rows"] = [c[0] for c in cols]
    return done({"asset": rec["id"], **res}, "look at tiles_side_by_side.png; then hair.look")


LOOK_TILES = "blender"      # C4's choice (docs/HAIR.md): the tiles hair.look lays on when it finds them
ROOT_FADE_INNER = 0.15                          # build R, item 3: a principal strip fades in over this share from the root
CURL_SPINE_MM = (4.0, 30.0)                     # build R, item 4: curl strips wound round their path (radius, pitch); at 7 and
                                                # 40 they read as zigzag ribbons from behind (run 20261213-013118); the zigzag was too few spine points a turn: see cards.CURL_POINTS_PER_TURN
AREA_SHARE_MIN_INNER = 0.85
CURL_TILE = (0.35, 5.0)                         # and the tiles' coils (radius in tile widths, turns along a tile): at
                                                # 0.16 and 9 they did not show at strip size (run 20261212-192335)
CAP_SHADE_INNER = 0.8                            # build R: the strips' cap over the inner cap, the hair's colour times this
TILE_CHILDREN = {"principal": 64, "film": 80}   # build R: hairs grown round each tile guide (Blender's default 30
                                                # left a principal person's long strips see-through: run 20261212-170938)


@op("hair.look", "change", "Build 3c, C4 and C5: the hair's look laid onto the newest hair.bones (or hair.fallback) without remaking its shape: "
    "the strips' tiles with real hair in them (hair.tiles' picture, when there is one) and the hair's colour moved to the "
    "portrait's (CIELAB mean and spread, measured as the portrait's camera sees the hair; the texture's own detail kept). "
    "A new stage; a checkpoint first.",
    {"asset": "required", "tiles": "optional: blender | edit | none (default blender when its picture exists)",
     "colour": "optional: portrait (default) | none"}, long=True)
def _hair_look(inp, who, ctx):
    from PIL import Image
    from .geom.meshio import Glb
    from .hair import common as C, look as LO, portrait as PO, likeness as LK
    from .head import template as tm
    rec = store.load(_asset(inp))
    _hair(rec)
    bst = next((s for s in reversed(store.live_stages(rec)) if s["op"] in ("hair.bones", "hair.fallback")), None)
    if bst is None:
        raise store.StoreError("no hair.bones (or hair.fallback) yet")
    bd = store.stage_dir(rec, bst)
    sst, sd, arr, meta = _split(rec)
    want_t = str(inp.get("tiles") or LOOK_TILES)
    tiles_im, slots, tile, cd = None, None, None, None
    try:
        if bst["op"] != "hair.bones":
            raise store.StoreError("a library style has no strips of ours")
        # build F, F4: ringlets carry their own tile, and from build F its strands too (hair.tiles renders them)
        cst, cd = _cards_stage(rec)
        slots, tile = tile_slots(cd)
        if want_t != "none" and (cd / f"tiles_{want_t}.png").is_file():
            tiles_im = Image.open(cd / f"tiles_{want_t}.png").convert("RGBA")
    except store.StoreError:
        pass
    st, d = store.begin_stage(rec, "hair.look", who, {"from_bones": bd.name, "tiles": want_t if tiles_im is not None
                                                      else None, "colour": inp.get("colour") or "portrait"},
                              TOOLS + ["polysmith_hair_look"])
    try:
        for f in bd.iterdir():
            if f.is_file() and f.name not in ("run.json",):
                shutil.copyfile(f, d / f.name)
        atlas_new = None
        if tiles_im is not None:
            atlas_new = LO.tiled_atlas(Image.open(bd / "hair_atlas.png").convert("RGBA"), tiles_im, slots, tile)
        colour, said_c = None, None
        if (inp.get("colour") or "portrait") == "portrait":
            po = PO.load(rec)
            if po is not None:
                mask, _info = PO.hair_mask(po["rgb"], po["pts2d"])
                if mask.sum() > 200:
                    dst = PO.stats(po["rgb"], mask)
                    hst = C.head_fit_state(rec)
                    t = tm.load(hst.get("template") or "ict")
                    Pt = np.asarray(hst["P"], float)
                    sk = tm.faces_of(t, ["face", "head_neck"])
                    g0 = Glb.load(store.stage_dir(rec, store.find_stage(rec, 0)) / "model.glb").mesh()
                    g0["P"] = C.placed_target(rec, g0["P"])
                    body_F = g0["F"][np.setdiff1d(np.arange(len(g0["F"])), arr["src_faces"])]
                    # measured as the portrait's camera sees the hair as made (new tiles change its light, not its
                    # mean colour: each tile keeps its own colour level)
                    o = PO.outline(po, mask, LK._result_meshes(bd / "model.glb"), (Pt, t["F"][sk]),
                                   (g0["P"], g0["F"], body_F), None, dst)
                    if o["result_stats"] is not None:
                        colour = (o["result_stats"], dst)
                else:
                    said_c = "no hair found in the portrait: colour left as made"
            else:
                said_c = "the head has no portrait or landmarks: colour left as made"
        r = LO.apply(bd / "model.glb", d / "model.glb", atlas_new, colour)
        if "atlas" in r["pictures"] and (bd / "hair_atlas.png").is_file():
            r["pictures"]["atlas"].save(d / "hair_atlas.png")
        if "shell_colour" in r["pictures"]:
            r["pictures"]["shell_colour"].save(d / "hair_colour.png")
    except Exception:
        _fail(rec, d)
        raise
    res = {"from_bones": bd.name, "tiles": want_t if tiles_im is not None else None,
           "colour": (r["said"].get("colour") if colour is not None else said_c), "strip_colours": r["said"].get("strip_colours")}
    store.finish_stage(rec, st, ctx.get("run_id", ""), res)
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, **res}, "hair.gate")


# ------------------------------------------------------------------------------------------------ recipe.hair
HAIR_CHAIN = ["hair.split", "hair.shell", "hair.flow", "hair.field", "hair.strands", "hair.cards", "hair.bones", "hair.look"]


@op("recipe.hair", "change", "The hair chain in order on a hair asset: split, shell, flow, field, strands, cards, bones (the "
    "marks are given between flow and field with hair.mark, before or during). Stops at the first refusal; 'skip' leaves "
    "steps out; 'until' stops after one. Then hair.gate. A route of 'library' (tight curls) runs hair.fallback instead of "
    "strands, cards and bones.",
    {"asset": "required", "skip": "optional: [operations]", "until": "optional: an operation", "gate": "optional: true runs "
     "hair.gate at the end", "curls": "optional: groom (default for principal and film, build R) | "
     "ringlets (default below) | library: what tight curls become",
     "temples": "optional: even makes the scalp the same on both sides (hair.split)",
     "mend": "optional: false skips mending before failing (build 3b, L5: a shell over its "
     "limit made again, more strands where scalp shows, the library fitted to the target's outline when likeness fails)"},
    long=True)
def _recipe_hair(inp, who, ctx):
    from . import ops as O
    rec = store.load(_asset(inp))
    _hair(rec)
    skip = set(inp.get("skip") or [])
    out = []
    curl_groom = False
    for name in HAIR_CHAIN:
        if name in skip:
            continue
        if name == "hair.cards":
            rt = _route(store.load(rec["id"]))
            from .hair import fallback as FB1
            if (rt["route"] == "library" and rec.get("tier", "principal") in FB1.STRANDS_FIRST_TIERS
                    and str(inp.get("curls") or "groom") == "groom"):
                # build R, R4.4: a principal person's tight curls come from the groom (crossed strips cut from it, their
                # tiles rendered from coiled strands); ringlets and the library style stay as the fallbacks
                curl_groom = True
                rt = {**rt, "route": "strands_first", "why": list(rt["why"]) + ["tier principal: curls from the groom (build R)"]}
            if rt["route"] == "library":
                # build 3c, C7: tight curls become ringlets of our own (the library has none), then bones; the
                # library style fitted to the target's outline is kept as a choice (curls: library)
                if str(inp.get("curls") or "ringlets") == "library":
                    a = O.OPS["hair.fallback"].fn({"asset": rec["id"], "fit": "outline"}, who, ctx)
                    out.append({"op": "hair.fallback", "status": a.get("status"), "why": rt["why"], "fit": "outline"})
                else:
                    a = O.OPS["hair.ringlets"].fn({"asset": rec["id"]}, who, ctx)
                    out.append({"op": "hair.ringlets", "status": a.get("status"), "why": rt["why"]})
                    a = O.OPS["hair.bones"].fn({"asset": rec["id"]}, who, ctx)
                    out.append({"op": "hair.bones", "status": a.get("status")})
                    if _blender_ready() and "hair.tiles" not in skip:
                        try:                      # build F, F4: the ringlet tile rendered from real hair
                            a = O.OPS["hair.tiles"].fn({"asset": rec["id"], "source": "blender"}, who, ctx)
                            out.append({"op": "hair.tiles", "status": a.get("status")})
                        except Exception as e:  # noqa: BLE001
                            out.append({"op": "hair.tiles", "status": "error", "message": str(e)[:300]})
                if "hair.look" not in skip:
                    a = O.OPS["hair.look"].fn({"asset": rec["id"]}, who, ctx)
                    out.append({"op": "hair.look", "status": a.get("status")})
                break
            if rt["route"] == "strands_first" and "hair.strands" not in skip:
                # build F, F5: the full groom first (twice the tier's strands), Blender's curves of it where Blender is
                from .hair import strands as SR_
                full = 2 * int(SR_.SEEDS.get(rec.get("tier", "principal"), 3000))
                a = O.OPS["hair.strands"].fn({"asset": rec["id"], "seeds": full}, who, ctx)
                out.append({"op": "hair.strands", "status": a.get("status"), "seeds": full, "why": rt["why"]})
                if _blender_ready():
                    try:
                        a = O.OPS["hair.curves"].fn({"asset": rec["id"]}, who, ctx)
                        out.append({"op": "hair.curves", "status": a.get("status")})
                    except Exception as e:  # noqa: BLE001 - the strips go on from the strands
                        out.append({"op": "hair.curves", "status": "error", "message": str(e)[:300]})
        if name == "hair.look" and _blender_ready() and "hair.tiles" not in skip:
            try:                                  # C4: the tiles with real hair in them, where Blender is reachable
                a = O.OPS["hair.tiles"].fn({"asset": rec["id"], "source": LOOK_TILES if LOOK_TILES != "edit" else "blender"},
                                           who, ctx)
                out.append({"op": "hair.tiles", "status": a.get("status")})
            except Exception as e:  # noqa: BLE001
                out.append({"op": "hair.tiles", "status": "error", "message": str(e)[:300]})
        try:
            a = O.OPS[name].fn({"asset": rec["id"], **({"curl": True} if name == "hair.cards" and curl_groom else {}),
                                **({"temples": inp["temples"]} if name == "hair.split" and inp.get("temples") else {})},
                               who, ctx)
        except store.StoreError as e:
            out.append({"op": name, "status": "refused", "message": str(e)})
            return done({"asset": rec["id"], "steps": out, "stopped_at": name})
        out.append({"op": name, "status": a.get("status"), "stage": (a.get("result") or {}).get("stage")})
        if a.get("status") != "done":
            return done({"asset": rec["id"], "steps": out, "stopped_at": name, "answer": a})
        if inp.get("until") == name:
            break
    if inp.get("mend", True) and not any(x["op"] == "hair.fallback" for x in out) and "hair.bones" not in skip:
        out += _mend(rec["id"], who, ctx)
    if inp.get("gate"):
        a = O.OPS["hair.gate"].fn({"asset": rec["id"]}, who, ctx)
        out.append({"op": "hair.gate", "status": a.get("status"), "state": (a.get("result") or {}).get("state")})
    return done({"asset": rec["id"], "steps": out}, "hair.gate, then a look")


def _mend(aid: str, who: str, ctx) -> list[dict]:
    """Build 3b, L5: mend before failing. The numbers once (no engine); a shell over its triangle limit is made again
    below it (and what stands on it: field, cards, bones); scalp showing past its limit gets half as many strands
    again, once (strands, cards, bones); a hair that still fails L1 (likeness) goes to the library, fitted to the
    target's outline, and says so."""
    from . import ops as O
    say = ctx.get("say") or (lambda m: None)
    S = json.loads((paths.root() / "gate" / "hair_sets" / "hair.json").read_text(encoding="utf-8"))
    lim = S.get("limits") or {}
    steps = []

    def numbers():
        a = O.OPS["hair.gate"].fn({"asset": aid, "numbers_only": True}, who, ctx)
        return (a.get("result") or {}).get("numbers") or {}

    def run(chain, extra=None):
        for name in chain:
            a = O.OPS[name].fn({"asset": aid, **((extra or {}).get(name) or {})}, who, ctx)
            steps.append({"op": name, "status": a.get("status"), "stage": (a.get("result") or {}).get("stage"),
                          "mend": True})
            if a.get("status") != "done":
                return False
        return True

    n = numbers()
    tri = (n.get("triangles") or {}).get("Hair") or 0
    shell_lim = int((lim.get("triangles") or {}).get("shell") or 8000)
    if tri > shell_lim:
        say(f"mend: the shell has {tri} triangles (limit {shell_lim}): made again below it")
        steps.append({"mend": "shell over its limit", "triangles": tri, "limit": shell_lim})
        run(["hair.shell", "hair.field", "hair.cards", "hair.bones", "hair.look"], {"hair.shell": {"triangles": int(shell_lim * 0.9)}})
        n = numbers()
    showing = float(n.get("scalp_showing_share") or 0)
    if showing > float(lim.get("scalp_showing_share", 0.02)):
        rec = store.load(aid)
        seeds = int(_hair_strands_seeds(rec) * 1.5)
        say(f"mend: scalp showing {showing:.3f}: strands again with {seeds} seeds, once")
        steps.append({"mend": "scalp showing past its limit", "share": showing, "seeds": seeds})
        run(["hair.strands", "hair.cards", "hair.bones", "hair.look"], {"hair.strands": {"seeds": seeds}})
        n = numbers()
    L = n.get("likeness") or {}
    # the library is tried for the generated model's likeness fails only: the portrait's outline is judged from an
    # approximate mask of the portrait's hair (build 3c, C6), which the library cannot mend
    if [f for f in L.get("fails") or [] if "[the portrait]" not in f]:
        rec = store.load(aid)
        say("mend: the hair fails likeness (L1): the library, fitted to the target's outline")
        steps.append({"mend": "fails likeness: the library route, fitted to the target's outline",
                      "why": list(L["fails"])})
        before = store.live_stages(rec)[-1]
        ov0 = float(L.get("outline_overlap_worst") or 0)
        nfail0 = len(n.get("fails") or [])
        if run(["hair.fallback", "hair.look"], {"hair.fallback": {"fit": "outline"}}):
            n2 = numbers()
            L2 = n2.get("likeness") or {}
            ov1 = float(L2.get("outline_overlap_worst") or 0)
            if ov1 < ov0 or len(n2.get("fails") or []) > nfail0:
                # the library did worse: the made hair is kept, and fails likeness by name
                O.OPS["asset.rollback"].fn({"asset": aid, "to_stage": store.stage_dir(rec, before).name}, who, ctx)
                steps.append({"mend": "the library did worse; kept the made hair, which fails likeness",
                              "library": {"outline_overlap_worst": ov1, "fails": n2.get("fails")},
                              "kept": {"outline_overlap_worst": ov0, "fails": n.get("fails")}})
            else:
                steps.append({"mend": "the library kept: it does better", "outline_overlap_worst": ov1,
                              "before": ov0})
    return steps


def _hair_strands_seeds(rec) -> int:
    from .hair import strands as SR
    for s_ in reversed(store.live_stages(rec)):
        if s_["op"] == "hair.strands":
            return int((s_.get("params") or {}).get("seeds") or SR.SEEDS.get(rec.get("tier", "principal"), 3000))
    return int(SR.SEEDS.get(rec.get("tier", "principal"), 3000))
