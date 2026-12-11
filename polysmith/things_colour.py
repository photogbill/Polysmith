"""Clean colour (O15 mesh.delight) and repaint (O16 mesh.repaint), on the picture-editing model a ComfyUI already has
(the picture.edit ability: FLUX.2 [klein] 4B, with its Qwen3 4B text encoder and the FLUX.2 VAE, all Apache-2.0).
Registered through ops_things.op.

Both work the same way: the model's own colour map is drawn from six sides with no light at all (geom/views.py), each
view is edited on the card (one job at a time, only when the card lock and the queue are free), and the edited views are
baked back onto the model's own texture, blended by facing; a view the picture model reframed is refused, never smeared
on. The mesh, its texture layout and every other map are kept. Everything is kept in the stage folder: each view as
drawn, as edited, and which were used.

The plan names two abilities for these (picture.delight, a split into base colour, roughness and metal; texture.repaint, a
whole-model repaint): neither has a workflow on a ComfyUI here, and installing one would change a ComfyUI Polysmith does
not own, so these run on picture.edit, which is ready. Painted-in light is judged at the gate under its moving light.
"""
from __future__ import annotations

import shutil
import time
from pathlib import Path

from . import paths, settings, store
from .ops_things import AXES, _asset, _begin, _card_free_or_refuse, _carry_extras, _fail_aside, _one_material, \
    _ready_connection, _surface, _thing, _write_like, done, op

DELIGHT = ("The same object, seen from exactly the same view, at exactly the same size and position in the frame, on the "
           "same plain green background. Take every trace of lighting off its surface: no highlights, no reflections, no "
           "shadows, no shading, no darkening in creases. Show only the flat true colour of each material, evenly, like an "
           "albedo map. Keep every mark, scratch, stain and painted detail exactly where it is.")
REPAINT = ("The same object, seen from exactly the same view, with exactly the same shape, size and position in the frame, "
           "on the same plain green background, repainted so its materials, colours and wear match the object in the "
           "second picture. Flat even light: no shadows, no highlights.")


def _plan(inp, words_default: str) -> dict:
    rec = store.load(_asset(inp))
    _thing(rec)
    names = inp.get("views") or None
    return {"rec": rec, "views": names, "size": int(inp.get("size") or 1024), "seed": int(inp.get("seed") or 1001),
            "denoise": (float(inp["denoise"]) if inp.get("denoise") is not None else None),
            "steps": int(inp.get("steps") or 8), "words": str(inp.get("words") or words_default)}


def _run(inp, who, ctx, opname: str, words: str, refs_extra: list[Path]) -> dict:
    from .comfy import flux2_graph as fg
    from .comfy.api import Comfy, OutOfMemory
    from .comfy.queue import Polite
    from .geom import views as V
    p = _plan(inp, words)
    rec = p["rec"]
    conn, _r = _ready_connection("picture.edit")
    if not conn:
        raise store.StoreError("no ComfyUI is ready for picture.edit (comfy.check names the gap)")
    c = Comfy(conn)
    need = {"diffusion_models": fg.UNET, "text_encoders": fg.TEXT_ENCODER, "vae": fg.VAE}
    missing = [f"{n} (models/{k})" for k, n in need.items() if n not in c.models(k)]
    if missing:
        raise store.StoreError(f"{conn['name']} lacks {', '.join(missing)}")
    src = store.current_model(rec)
    S = _surface(src)
    maps, factors = _one_material(S)
    if maps.get("baseColorTexture") is None:
        raise store.StoreError("the model has no colour map")
    tools = fg.LICENCE_KEYS + ["polysmith"]
    st, d = _begin(rec, opname, who, {"views": p["views"] or V.DEFAULT_VIEWS, "size": p["size"], "seed": p["seed"],
                                      "steps": p["steps"], "words": p["words"],
                                      "references": [x.name for x in refs_extra]}, tools)
    say = ctx.get("say") or (lambda m: None)
    try:
        vd = paths.ensure(d / "views")
        views = V.albedo_views(S, p["views"], p["size"])
        pol = Polite(conn, settings.load(), say=say)
        extra_names = [c.upload_image(x) for x in refs_extra]
        edited = []
        for v in views:
            _card_free_or_refuse(conn, pol, bool(inp.get("wait")))       # one job at a time, only when the card is free
            vin = vd / f"{v['name']}_in.png"
            v["picture"].save(vin)
            name = c.upload_image(vin)
            prefix = f"polysmith/{opname.replace('.', '_')}_{rec['id']}_{v['name']}_{int(time.time())}"
            g = fg.edit([name] + extra_names, p["words"], p["seed"], p["size"], p["size"], prefix, steps=p["steps"],
                        denoise=p["denoise"] if p["denoise"] is not None else (0.8 if opname == "mesh.repaint" else 1.0))
            t0 = time.time()
            try:
                entry = pol.run(g, f"{opname} {rec['id']} {v['name']}", timeout_sec=1800, heavy=False)
            except OutOfMemory as e:
                raise store.StoreError(f"out of memory on the {v['name']} view: not retried ({str(e)[:300]})")
            out = c.collect(entry, prefix, (".png",), Path(conn["output_folder"]) if conn.get("output_folder") else None,
                            t0 - 5, vd / f"{v['name']}_out.png")
            from PIL import Image
            im = Image.open(out)
            im.load()
            edited.append(im)
            say(f"{opname}: {v['name']} edited in {time.time() - t0:.0f} s")
        if pol.free_after_heavy:
            pol.c.free()
        r = V.bake_back(S, views, edited, keep_mean=(opname == "mesh.delight"))
        used = [x for x in r["views"] if x.get("used")]
        if not used:
            raise store.StoreError("every edited view was reframed by the picture model; nothing baked: "
                                   + "; ".join(x.get("why", "") for x in r["views"]))
        newmaps = dict(maps)
        newmaps["baseColorTexture"] = r["picture"]
        _write_like(d / "model.glb", S, name=rec["id"], maps=newmaps, factors=factors)
    except Exception:
        _fail_aside(rec, d)
        raise
    said = _carry_extras(rec, d, False)
    sdir = f"work/{rec['id']}/stages/{store.stage_dir(rec, st).name}/views"
    vlist = [{**x, "picture": f"{sdir}/{x['view']}_out.png"} for x in r["views"]]   # the connector shows views by "picture"
    vlist.sort(key=lambda x: not x.get("used"))                                      # used views first
    res = {"views": vlist, "share_painted": r["share_painted"], "texels_painted": r["texels_painted"]}
    store.finish_stage(rec, st, ctx.get("run_id", ""), {**res, "said": said, "connection": conn["name"]})
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, **res, "said": said,
                 "views_folder": f"work/{rec['id']}/stages/{store.stage_dir(rec, st).name}/views", "axes": AXES},
                "gate.run: judge it under the moving light")


def _delight_dry(inp, who, ctx):
    p = _plan(inp, DELIGHT)
    n = len(p["views"] or ["front", "back", "left", "right", "top", "three_quarter"])
    return {"status": "dry_run", "would": f"mesh.delight on {p['rec']['id']}: its colour drawn from {n} sides with no light, "
            f"each edited by FLUX.2 [klein] 4B on the first ComfyUI ready for picture.edit ({n} small jobs, one at a time, "
            "each only when the card is free) to take the painted-in light out, then baked back by facing. A new stage.",
            "changes": 0, "words": p["words"]}


@op("mesh.delight", "change", "Clean colour (O15): the painted-in highlights and shadows taken out of the colour map, so "
    "the game's light is the only light. The colour is drawn from six sides with no light, each view is edited on a "
    "ComfyUI's picture-editing model (FLUX.2 [klein] 4B; one small job a view, only when the card is free), and the views "
    "are baked back blended by facing, each keeping its overall colour; a view the model reframed is refused. Run it after "
    "mesh.uv or mesh.bake (one sheet). A new stage.",
    {"asset": "required", "views": "optional: [front, back, left, right, top, three_quarter] (default)",
     "size": "optional: pixels a view (1024)", "seed": "optional", "steps": "optional (8)",
     "words": "optional: the instruction, to replace the shipped one",
     "denoise": "optional: how much of each view is redrawn (delight 1.0, repaint 0.8: starts from the view, keeps its framing)", "wait": "optional: wait for the card"},
    long=True, dry=_delight_dry)
def _mesh_delight(inp, who, ctx):
    return _run(inp, who, ctx, "mesh.delight", DELIGHT, [])


def _repaint_dry(inp, who, ctx):
    p = _plan(inp, REPAINT)
    return {"status": "dry_run", "would": f"mesh.repaint on {p['rec']['id']}: each side's view edited with "
            f"{Path(str(inp.get('picture') or '?')).name} as the second reference, then baked back by facing. A new stage.",
            "changes": 0, "words": p["words"]}


@op("mesh.repaint", "change", "Repaint (O16) a model from one reference picture: soft backs and sides made sharp, or an "
    "outfit or colour variant of one model. Each side's colourless-light view is edited on a ComfyUI's picture-editing "
    "model with the reference as a second picture, then the views are baked back blended by facing onto the model's own "
    "texture. One small job a view, only when the card is free. A new stage.",
    {"asset": "required", "picture": "required: the reference picture", "views": "optional", "size": "optional (1024)",
     "seed": "optional", "steps": "optional (8)", "words": "optional", "wait": "optional",
     "denoise": "optional (0.8): how much of each view is redrawn; it starts from the view, so the framing holds"},
    long=True, dry=_repaint_dry)
def _mesh_repaint(inp, who, ctx):
    pic = Path(str(inp["picture"]))
    if not pic.is_file():
        raise store.StoreError(f"no picture at {pic}")
    rec = store.load(_asset(inp))
    keep = paths.ensure(store.folder(rec["id"]) / "in")
    if not (keep / pic.name).is_file():
        shutil.copyfile(pic, keep / pic.name)
        rec["sources"].append({"file": f"in/{pic.name}", "sha256": store.sha256(pic), "role": "repaint reference",
                               "from": str(pic), "taken_in": store.now()})
        store.save(rec)
    return _run(inp, who, ctx, "mesh.repaint", REPAINT, [pic])
