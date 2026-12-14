"""Build F, G1: the person delivered as a game receives it (section 9.2, docs/KIT.md). One operation:

    person.deliver   the person's newest joined figure as one .glb with the kit's skin extras inside it (the pictures
                     and what drives them, copied from the head's skin pack), and beside it the hair (its own .glb and
                     sway list, with how it lies on the body: hair_place.json), the performance (perform.json and its
                     sound) and delivery.json listing every file. The kit's person script sets all of it up.
"""
from __future__ import annotations

import json
from pathlib import Path
import os
import shutil

import numpy as np

from . import paths, store
from .ops import AXES, done, op, _asset


def _newest_named(name: str):
    import re
    have = sorted([a for a in store.all_ids() if a == name or re.fullmatch(re.escape(name) + r"_\d+", a)],
                  key=lambda a: int(a.rsplit("_", 1)[1]) if a != name else 1)
    return have[-1] if have else None


def _newest_finished_hair(hid: str):
    """Build R, R4.7: of hair_<head> and hair_<head>_<n>, the newest (by its number: stamps can come from another clock)
    that has a finished hair.look, hair.bones or hair.fallback stage with its model; None when none has."""
    import re
    import logging
    name = "hair_" + hid
    have = sorted([a for a in store.all_ids() if a == name or re.fullmatch(re.escape(name) + r"_\d+", a)],
                  key=lambda a: int(a.rsplit("_", 1)[1]) if a != name else 1)
    for aid in reversed(have):
        rec = _load(aid)
        if rec is None:
            continue
        st, _d = _newest_stage_with(rec, ("hair.look", "hair.bones", "hair.fallback"), ("model.glb",))
        if st is not None and st.get("finished"):
            logging.getLogger("polysmith.person").info("person.deliver: hair %s (stage %s); newer without a finished "
                                                       "stage passed over: %s", aid, st.get("op"),
                                                       have[have.index(aid) + 1:])
            return rec
    return None


def _newest_stage_with(rec, op_names=None, need=("model.glb",)):
    for s in reversed(store.live_stages(rec)):
        if op_names and s.get("op") not in op_names:
            continue
        d = store.stage_dir(rec, s)
        if all((d / n).is_file() for n in need):
            return s, d
    return None, None


def _load(aid):
    try:
        return store.load(aid) if aid else None
    except Exception:
        return None


@op("person.deliver", "change", "Build F, G1: the person as a game receives it: the newest joined figure as one .glb with "
    "the kit's skin extras (polysmith_skin: the pictures and what drives them, from the head's skin pack) on its Skin "
    "material and the file, and beside it the hair (.glb, sway list, hair_place.json: how the head's frame lies on the "
    "body), the performance (perform.json, its sound) and delivery.json. A new stage.",
    {"asset": "required: a person asset whose head is joined", "skin_asset": "optional (default <head>_skin, newest)",
     "hair_asset": "optional (default hair_<head>, newest)", "perform_from": "optional: an asset with perform.* stages "
     "(default the head asset)", "plain_pictures": "optional: true leaves every picture plain (by default the person's "
     "and the hair's are also written compressed for the card, build P)"}, long=True)
def _person_deliver(inp, who, ctx):
    from .geom.meshio import Glb
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    hid = (rec.get("person") or {}).get("head_asset")
    # the newest stage that is not itself a delivery: delivering a delivery carried the skin's pictures twice (seen in
    # build P: 122 MB on the card became 202)
    src_s = next((s for s in reversed(store.live_stages(rec)) if s.get("op") != "person.deliver"
                  and (store.stage_dir(rec, s) / "model.glb").is_file()), None)
    src = store.stage_dir(rec, src_s) if src_s else None
    if src is None:
        raise store.StoreError(f"{rec['id']} has no stage with a model to deliver")
    join_s = next((s for s in reversed(store.live_stages(rec)) if s.get("op") == "body.join_head"), None)
    if join_s is None:
        raise store.StoreError(f"{rec['id']} has no joined head (body.join_head) to deliver")
    st, d = store.begin_stage(rec, "person.deliver", who, {k: inp.get(k) for k in ("skin_asset", "hair_asset")},
                              ["polysmith"])
    res = {"from_stage": src.name, "files": ["model.glb"], "said": []}
    try:
        g = Glb.load(src / "model.glb")
        # the kit's skin extras, from the head's skin pack
        skin = _load(inp.get("skin_asset") or (hid and _newest_named(hid + "_skin")))
        pack_s, pack = _newest_stage_with(skin, ("skin.pack",)) if skin else (None, None)
        if pack is not None:
            sg = Glb.load(pack / "model.glb")
            block = dict((sg.j.get("extras") or {}).get("polysmith_skin") or {})
            pics = {}
            for key, idx in (block.get("pictures") or {}).items():
                # a picture's index is a texture's (skin.pack's add_image): its bytes copied as they are, no re-encoding
                tex = sg.j["textures"][int(idx)]
                img = sg.j["images"][int(tex["source"])]
                v = g.add_view(sg.image_bytes(int(tex["source"])))
                g.j.setdefault("images", []).append({"bufferView": v, "mimeType": img.get("mimeType", "image/png")})
                g.j.setdefault("textures", []).append({"source": len(g.j["images"]) - 1, **({"sampler": 0} if
                                                       g.j.get("samplers") else {})})
                pics[key] = len(g.j["textures"]) - 1
            block["pictures"] = pics
            block["from"] = f"{skin['id']} {pack.name}"
            mats = [m for m in g.j.get("materials", []) if str(m.get("name", "")).lower() == "skin"]
            for m in mats:
                m.setdefault("extras", {})["polysmith_skin"] = block
            g.j.setdefault("extras", {})["polysmith_skin"] = block
            res["skin"] = {"from": block["from"], "pictures": sorted(pics), "skin_materials": len(mats)}
            if not mats:
                res["said"].append("no material named Skin in the joined figure: the extras are on the file only")
        else:
            res["said"].append("no skin pack found (skin.pack on the head's skin asset): the kit's skin has no extras")
        place = (join_s.get("result") or {}).get("place")
        g.j.setdefault("extras", {})["polysmith_delivery"] = {"contract": "docs/KIT.md", "person": rec["id"],
                                                             "head": hid}
        g.save(d / "model.glb")
        # the hair beside it
        # build R, R4.7: the newest hair asset for the head that has a finished stage (not the newest asset: the run
        # of 2026-12-12 delivered a bald person because the newest had none)
        hair = _load(inp.get("hair_asset")) if inp.get("hair_asset") else (_newest_finished_hair(hid) if hid else None)
        hs, hd = _newest_stage_with(hair, ("hair.look", "hair.bones", "hair.fallback"), ("model.glb",)) if hair else (None, None)
        if hd is not None:
            shutil.copy2(hd / "model.glb", d / "hair.glb")
            res["files"].append("hair.glb")
            sw = next((store.stage_dir(hair, s) / "hair_sway.json" for s in reversed(store.live_stages(hair))
                       if (store.stage_dir(hair, s) / "hair_sway.json").is_file()), None)
            if sw is not None:
                shutil.copy2(sw, d / "hair_sway.json")
                res["files"].append("hair_sway.json")
            if place:
                (d / "hair_place.json").write_text(json.dumps({
                    "_about": "How the head's file (and the hair made on it) lies on the body: p -> ((p - level_pivot) "
                              "level_rotation^T + level_pivot) * scale + translation. The kit hangs the hair under the "
                              "body's head bone with this.", "attach_to_body_bone": "Head", **place}, indent=1),
                    encoding="utf-8")
                res["files"].append("hair_place.json")
            else:
                res["said"].append("the join did not record its placement (a join from before build F): run "
                                   "body.join_head again for the hair to be laid on the body")
            res["hair"] = {"from": f"{hair['id']} {hd.name}", "placed": bool(place)}
        else:
            res["said"].append("no hair asset with a finished stage for this head: delivered without hair")
        # the performance beside it
        pf = _load(inp.get("perform_from") or hid)
        ps, pd = _newest_stage_with(pf, ("perform.sing", "perform.speak", "perform.face", "perform.eyes"),
                                    ("perform.json",)) if pf else (None, None)
        if pd is not None:
            shutil.copy2(pd / "perform.json", d / "perform.json")
            res["files"].append("perform.json")
            if (pd / "line.wav").is_file():
                shutil.copy2(pd / "line.wav", d / "line.wav")
                res["files"].append("line.wav")
            res["perform"] = f"{pf['id']} {pd.name}"
        res["file_mb"] = round((d / "model.glb").stat().st_size / 2 ** 20, 1)
        # build P, P0.10: the pictures compressed for the card beside the plain ones, the person's and the hair's, and
        # the whole weighed as the card holds it from those files (plain where the engine is not here, said)
        if not inp.get("plain_pictures"):
            from .export_kits import pictures as PX
            comp = {}
            for f in ("model.glb", "hair.glb"):
                if not (d / f).is_file():
                    continue
                try:
                    cr = PX.compress(d / f, say)
                    comp[f] = {"folder": Path(cr["folder"]).name, "gpu_mb": cr.get("gpu_mb"), "fails": cr["fails"]}
                    if not cr["fails"]:
                        res["files"].append(Path(cr["folder"]).name + "/")
                    else:
                        res["said"].append(f"{f}: its pictures stay plain ({'; '.join(cr['fails'][:2])})")
                except Exception as e:  # noqa: BLE001 - delivered with plain pictures, said
                    comp[f] = {"why": f"{type(e).__name__}: {e}"}
                    res["said"].append(f"{f}: its pictures stay plain ({type(e).__name__}: {e})")
            res["compressed"] = comp
        try:
            from .skin import weight as WT
            tier = str(rec.get("tier") or "principal")
            wm = WT.weigh(d / "model.glb", tier)
            wh = WT.weigh(d / "hair.glb", tier) if (d / "hair.glb").is_file() else None
            total = round(wm["gpu_mb"] + (wh["gpu_mb"] if wh else 0.0), 1)
            (d / "weight.json").write_text(json.dumps({"person": wm, "hair": wh, "gpu_mb": total,
                                                       "budget_mb": wm["budget_mb"]}, indent=1), encoding="utf-8")
            res["on_the_card"] = {"gpu_mb": total, "person_mb": wm["gpu_mb"], "hair_mb": wh["gpu_mb"] if wh else None,
                                  "budget_mb": wm["budget_mb"], "within_budget": wm["budget_mb"] is None or
                                  total <= wm["budget_mb"], "from_the_files": bool(wm.get("compressed_files")) and
                                  (wh is None or bool(wh.get("compressed_files")))}
            res["files"].append("weight.json")
        except Exception as e:  # noqa: BLE001 - said, the delivery stands
            res["said"].append(f"not weighed ({type(e).__name__}: {e})")
        (d / "delivery.json").write_text(json.dumps({"files": res["files"], "contract": "docs/KIT.md",
                                                    "kit": "polysmith/export_kits/godot", **{k: res.get(k) for k in
                                                    ("skin", "hair", "perform", "compressed", "on_the_card")}},
                                                   indent=1), encoding="utf-8")
        res["files"].append("delivery.json")
        for m in res["said"]:
            say("person.deliver: " + m)
        store.finish_stage(rec, st, ctx.get("run_id", ""), res)
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    return done({"asset": rec["id"], "stage": d.name, **res, "axes": AXES},
                "the kit's test project on it (finish_test.bat), or the Person set")


# ------------------------------------------------------------------------------------------------ build F, H2: the crowd
CROWD_SHEET = 512        # a crowd person's pictures are no larger than this
CROWD_HEIGHT = (0.94, 1.06)
CROWD_WIDTH = (0.95, 1.07)


def _delivered_people() -> list[str]:
    """The newest delivered (or crowd) person of each name on this computer."""
    import re
    have = {}
    for a in store.all_ids():
        try:
            r = store.load(a)
        except Exception:  # noqa: BLE001
            continue
        if r.get("tier") == "crowd":
            continue
        if any(s.get("op") == "person.deliver" for s in store.live_stages(r)):
            key = re.sub(r"_\d+$", "", a)
            if str(r.get("created", "")) >= have.get(key, ("", ""))[1]:
                have[key] = (a, str(r.get("created", "")))
    return [v[0] for v in have.values()]


@op("recipe.person_crowd", "change", "H2: many people from few: from the delivered people on this computer (or those "
    "named), `count` crowd-tier people, each its own asset with its record: the source person's file with its whole skin "
    "moved onto one of the six made tones (melanin and blood a little different each time, face and body alike), its "
    "height and build varied a few per cent, its pictures made crowd size (512), its hair and performance carried "
    "beside it. Clothing comes with the source body; heads vary by tone, not by shape (the second template's age, build "
    "and feature controls are not on this computer).",
    {"from": "optional: [delivered person assets] (default every delivered person, the newest of each name)",
     "count": "optional (default 100)", "name": "optional (default crowd)", "seed": "optional (default 7)"}, long=True)
def _recipe_person_crowd(inp, who, ctx):
    import numpy as np
    from .geom.meshio import Glb
    from .skin import body_skin as bs, layers as L
    say = ctx.get("say") or (lambda m: None)
    src_ids = [str(a) for a in (inp.get("from") or _delivered_people())]
    if not src_ids:
        raise store.StoreError("no delivered person to make a crowd from (person.deliver)")
    n = int(inp.get("count") or 100)
    rng = np.random.default_rng(int(inp.get("seed") or 7))
    name = store.slug(str(inp.get("name") or "crowd"))
    tones = {k: L.split(np.asarray(v, float)[None, :]) for k, v in L.SIX_TONES.items()}
    made = []
    for i in range(n):
        sid = src_ids[i % len(src_ids)]
        src_rec = store.load(sid)
        sd = next(store.stage_dir(src_rec, s) for s in reversed(store.live_stages(src_rec)) if s.get("op") == "person.deliver")
        tone_name = list(tones)[int(rng.integers(len(tones)))]
        t0 = tones[tone_name]
        tone = {"melanin": float(t0["melanin"][0]) * float(rng.uniform(0.92, 1.08)),
                "blood": float(t0["blood"][0]) * float(rng.uniform(0.9, 1.1)), "shade": float(t0["shade"][0])}
        hs, ws = float(rng.uniform(*CROWD_HEIGHT)), float(rng.uniform(*CROWD_WIDTH))
        # the crowd person's file made first (small: crowd-size pictures, the old bytes dropped), then its record from it
        g = Glb.load(sd / "model.glb")
        r = bs.retone_person(g, tone, CROWD_SHEET)
        (g.j.get("extras") or {}).pop("polysmith_skin", None)      # crowd tier: colour only, no extra pictures
        for m in g.j.get("materials", []):
            (m.get("extras") or {}).pop("polysmith_skin", None)
        lv = crowd_levels(g)
        g.wrap(scale=[ws, hs, ws], name="polysmith_crowd")
        saved = g.compact()
        tmp = paths.ensure(paths.local() / "tmp" / "crowd") / "crowd_person.glb"     # one working file, written over
        g.save(tmp)
        rec = store.create(tmp, f"{name}_{i:03d}", "person", "crowd", None, who, test_only=True,
                           note=f"crowd person {i} from {sid}: tone {tone_name}, height x{hs:.3f}, build x{ws:.3f}")
        rec["person"] = {"head_asset": (src_rec.get("person") or {}).get("head_asset"), "crowd_of": sid,
                         "tone": tone_name}
        store.save(rec)
        st, d = store.begin_stage(rec, "person.deliver", who, {"crowd_of": sid, "tone": tone_name, "height": hs,
                                                                "build": ws}, ["polysmith", "polysmith_skin_layers",
                                                                               "polysmith_person_crowd"])
        try:
            try:                                   # the record's own copy and the stage's are one file on disk
                os.link(store.folder(rec["id"]) / "in" / tmp.name, d / "model.glb")
            except OSError:
                shutil.copy2(store.folder(rec["id"]) / "in" / tmp.name, d / "model.glb")
            for f in ("hair.glb", "hair_sway.json", "hair_place.json", "perform.json", "line.wav"):
                if (sd / f).is_file():
                    shutil.copy2(sd / f, d / f)
            res = {"crowd_of": sid, "tone": tone_name, "tone_numbers": {k: round(v, 3) for k, v in tone.items()},
                   "height_scale": round(hs, 3), "build_scale": round(ws, 3),
                   "pictures_changed": sum(1 for p in r["pictures"] if p["changed"]),
                   "file_mb": round((d / "model.glb").stat().st_size / 2 ** 20, 1),
                   "bytes_dropped": int(saved), "levels": lv["levels"], "shapes_kept": lv["shapes_kept"]}
            store.finish_stage(rec, st, ctx.get("run_id", ""), res)
        except Exception:
            store.move_aside(rec["id"], d, "failed_" + d.name)
            raise
        made.append({"asset": rec["id"], **res})
        say(f"recipe.person_crowd: {rec['id']} ({tone_name}, x{hs:.2f} tall, x{ws:.2f} wide, {res['file_mb']} MB)")
    return done({"made": len(made), "people": made, "from": src_ids},
                "person.cast on a few of them; body.lod at crowd tier for the levels")


CROWD_SHAPES = ("eyeBlink_L", "eyeBlink_R", "jawOpen", "mouthSmile_L", "mouthSmile_R", "mouthClose")


def crowd_levels(g) -> dict:
    """Build F, H2: a crowd person drawn at its coarsest levels: each mesh that has levels (Body_LOD1 ...) shows its
    coarsest in its own node and the level nodes are left empty; the face keeps only a few shapes (blinks, the jaw, a
    smile). In place on g; returns what changed."""
    nodes, meshes = g.j.get("nodes", []), g.j.get("meshes", [])
    by_name = {n.get("name"): n for n in nodes if "mesh" in n}
    swapped = []
    for nm, node in list(by_name.items()):
        if not nm or "_LOD" in nm:
            continue
        levels = sorted((k for k in by_name if k and k.startswith(nm + "_LOD")), key=lambda k: int(k.rsplit("LOD", 1)[1]))
        if levels:
            coarse = by_name[levels[-1]]
            if coarse.get("skin") == node.get("skin"):
                node["mesh"] = coarse["mesh"]
                swapped.append(f"{nm} <- {levels[-1]}")
            for k in levels:
                by_name[k].pop("mesh", None)
                by_name[k].pop("skin", None)
    shapes_kept = 0
    for m in meshes:
        names = (m.get("extras") or {}).get("targetNames")
        if not names:
            continue
        keep = [i for i, t in enumerate(names) if t in CROWD_SHAPES]
        for prim in m.get("primitives", []):
            if "targets" in prim:
                prim["targets"] = [prim["targets"][i] for i in keep if i < len(prim["targets"])]
        m["extras"]["targetNames"] = [names[i] for i in keep]
        if "weights" in m:
            m["weights"] = [m["weights"][i] for i in keep if i < len(m["weights"])]
        shapes_kept += len(keep)
    for an in g.j.get("animations", []):       # morph-weight channels name the old target count: crowd has no face clips
        an["channels"] = [c for c in an.get("channels", []) if c.get("target", {}).get("path") != "weights"]
    # crowd tier: colour only (skin.layers' TIERS): the other pictures are let go, and every picture no material shows
    for m in g.j.get("materials", []):
        m.pop("normalTexture", None)
        m.pop("occlusionTexture", None)
        (m.get("pbrMetallicRoughness") or {}).pop("metallicRoughnessTexture", None)
    used = sorted({int(t["index"]) for m in g.j.get("materials", []) for t in
                   [(m.get("pbrMetallicRoughness") or {}).get("baseColorTexture"), m.get("emissiveTexture")] if t})
    tmap = {old: new for new, old in enumerate(used)}
    texs = g.j.get("textures", [])
    g.j["textures"] = [texs[i] for i in used]
    imgs_used = sorted({int(t["source"]) for t in g.j["textures"]})
    imap = {old: new for new, old in enumerate(imgs_used)}
    g.j["images"] = [g.j["images"][i] for i in imgs_used]
    for t in g.j["textures"]:
        t["source"] = imap[int(t["source"])]
    for m in g.j.get("materials", []):
        for t in [(m.get("pbrMetallicRoughness") or {}).get("baseColorTexture"), m.get("emissiveTexture")]:
            if t:
                t["index"] = tmap[int(t["index"])]
    return {"levels": swapped, "shapes_kept": shapes_kept, "pictures": len(g.j["images"])}
