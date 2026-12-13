"""Polysmith's operations: the one place every face calls (the connector, the window, the command line), so a person
and an assistant always see the same state. The pattern is RPG_Forge's connector (forge/mcpserver/ops.py).

    <Polysmith's python> -m polysmith.ops        one request (JSON) on stdin -> one answer (JSON) on stdout

Request: {"op": "mesh.tidy", "input": {...}, "who": "...", "dry_run": false, "key": ""}
Answer, always one of:
  {"status": "done",    "result": {...}, "next": "..."}
  {"status": "running", "job": "<id>", "next": "polysmith_wait"}            (long work: it goes on after the call)
  {"status": "dry_run", "would": "...", "changes": 0}
  {"status": "error",   "code": "...", "message": "...", "next": "..."}

Rules (section 8): every changing operation checkpoints first (store.begin_stage, store.rollback); every answer about a
model gives sizes in metres, the up axis and the front; `dry_run` says what would happen and changes nothing; a call
that changes something is signed with `who`; a retried call with the same idempotency key is never done twice; an
operation that would use a tool not marked commercial-OK refuses unless the asset is `test only`.
"""
from __future__ import annotations

import json
import shutil
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

from . import jobs, licences, log, paths, settings, store

if __name__ == "__main__":   # `python -m polysmith.ops` (how the connector calls it): one copy of this module, so an
    sys.modules.setdefault(f"{__package__}.ops", sys.modules[__name__])   # ops_*.py's `from .ops import op` lands here

AXES = {"up": "+Y", "front": "+Z", "units": "metres"}


def done(result, nxt: str = "") -> dict:
    a = {"status": "done", "result": result}
    if nxt:
        a["next"] = nxt
    return a


def error(code: str, message: str, nxt: str) -> dict:
    return {"status": "error", "code": code, "message": str(message)[:3000], "next": nxt}


class Op:
    def __init__(self, name, kind, doc, fn, inputs=None, long=False, dry=None):
        self.name, self.kind, self.doc, self.fn, self.long, self.dry = name, kind, doc, fn, long, dry
        self.inputs = inputs or {}

    @property
    def required(self) -> list[str]:
        return [k for k, v in self.inputs.items() if str(v).startswith("required")]

    def describe(self) -> dict:
        return {"op": self.name, "kind": self.kind, "what": self.doc, "input": self.inputs, "long": self.long,
                "signed": self.kind == "change", "dry_run": self.kind == "change"}


OPS: dict[str, Op] = {}


def op(name, kind, doc, inputs=None, long=False, dry=None):
    def deco(fn):
        OPS[name] = Op(name, kind, doc, fn, inputs, long, dry)
        return fn
    return deco


def _asset(inp) -> str:
    a = str(inp.get("asset") or "").strip()
    if not a:
        raise store.StoreError("asset: the asset's id (asset.list shows them)")
    return a


def _rel(p) -> str:
    try:
        return Path(p).resolve().relative_to(paths.root().resolve()).as_posix()
    except ValueError:
        return str(p)


# ------------------------------------------------------------------------------------------------ status
@op("status", "read", "Everything at a glance: the job queue, the card, ComfyUI, Blender, the gate, the disk, what waits "
    "for a look. Answers in a second or two.")
def _status(inp, who, ctx):
    s = settings.load()
    out = {"jobs": jobs.counts(), "worker": {k: v for k, v in jobs.worker_state().items() if k in ("running", "pid", "job")},
           "running_jobs": [j for j in jobs.recent(10) if j["state"] in ("running", "pending")],
           "axes": AXES}
    out["blender"] = {"set": bool(s.get("blender")), "path_exists": bool(s.get("blender")) and Path(s["blender"]).exists()}
    out["gate_engine"] = {"set": bool(s.get("godot")), "path_exists": bool(s.get("godot")) and Path(s["godot"]).exists()}
    comfy = []
    try:
        from .comfy import api
        for c in settings.all_connections(s)[:4]:
            try:
                st = api.Comfy(c).system_stats(timeout=0.6)
                comfy.append({"name": c["name"], "url": c["url"], "up": True,
                              "version": (st.get("system") or {}).get("comfyui_version")})
            except Exception:  # noqa: BLE001
                comfy.append({"name": c["name"], "url": c["url"], "up": False})
    except Exception as e:  # noqa: BLE001
        comfy = [{"unavailable": str(e)[:200]}]
    out["comfyui"] = comfy
    lock = None
    for c in s.get("connections") or []:
        if c.get("lock_file"):
            try:
                lp = Path(c["lock_file"])
                lock = {"file": "set", "held": lp.exists(),
                        "holder": (json.loads(lp.read_text(encoding="utf-8")).get("holder") if lp.exists() else None)}
            except Exception:  # noqa: BLE001
                lock = {"file": "set", "held": "unreadable"}
            break
    out["card_lock"] = lock or {"file": "none set"}
    try:
        du = shutil.disk_usage(paths.root())
        out["disk_free_gb"] = round(du.free / 1e9, 1)
    except OSError:
        pass
    assets = store.recent(12)
    out["assets"] = assets
    out["waiting_for_a_look"] = [a["id"] for a in assets if a["gate"] == "waiting for a look"]
    out["licences"] = {k: v for k, v in licences.summary().items() if k in ("entries", "unread_in_phases_1_to_3")}
    return done(out, "asset.new to take a model in; polysmith_look to see one")


# ------------------------------------------------------------------------------------------------ assets
def _new_dry(inp, who, ctx):
    src = Path(str(inp.get("file") or ""))
    return {"status": "dry_run", "would": f"take in {src} as a {inp.get('kind', 'prop')} ({inp.get('tier', 'named')} tier)"
            + (" and convert it to .glb in Blender" if src.suffix.lower() != ".glb" else ""), "changes": 0,
            "file_exists": src.is_file()}


@op("asset.new", "change", "Take in a model (.glb, .gltf, .fbx, .obj, .blend) from anywhere on this computer. It is copied "
    "into work\\<id>\\in\\ and becomes stage 00 as a .glb; the original is never changed.",
    {"file": "required: the model's path", "name": "optional: a name (else the file's)",
     "kind": "optional: prop | piece | vehicle | creature | person (default prop)",
     "tier": "optional: crowd | named | principal | film (default named)",
     "size": "optional: its real size in metres, {\"height\": 0.65} (or width, depth); mesh.tidy uses it",
     "test_only": "optional: true marks it test only (it can then never be exported)", "note": "optional"},
    dry=_new_dry)
def _asset_new(inp, who, ctx):
    src = Path(str(inp["file"]))
    rec = store.create(src, str(inp.get("name") or ""), str(inp.get("kind") or "prop"), str(inp.get("tier") or "named"),
                       inp.get("size"), who, bool(inp.get("test_only")), str(inp.get("note") or ""))
    st, d = store.begin_stage(rec, "in", who, {"file": src.name}, ["polysmith"] + ([] if src.suffix.lower() == ".glb"
                                                                                   else ["blender"]))
    model = d / "model.glb"
    copied = store.folder(rec["id"]) / "in" / src.name
    if src.suffix.lower() == ".glb":
        shutil.copyfile(copied, model)
        res = {"converted": False}
    else:
        from . import blender
        try:
            res = blender.run("to_glb.py", ["--in", str(copied), "--to", str(model)], d / "_run", name="to_glb", who=who)
        except Exception:
            store.move_aside(rec["id"], d, "failed_" + d.name)
            raise
    store.finish_stage(rec, st, ctx.get("run_id", ""), res)
    from .geom.meshio import Glb
    lo, hi = Glb.load(model).bounds()
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, "kind": rec["kind"], "tier": rec["tier"],
                 "size_m_as_given": {"width": round(float(hi[0] - lo[0]), 4), "height": round(float(hi[1] - lo[1]), 4),
                                     "depth": round(float(hi[2] - lo[2]), 4)},
                 "real_size_m": rec["size_m"], "axes": AXES, "test_only": rec["test_only"]},
                "mesh.tidy (sets the real size, welds, takes off scraps, stands it on the floor), then mesh.measure")


@op("asset.get", "read", "One asset's record: its stages, checkpoints, marks, gate, licences and notes.",
    {"asset": "required"})
def _asset_get(inp, who, ctx):
    rec = store.load(_asset(inp))
    st = store.current_stage(rec)
    out = {k: rec.get(k) for k in ("id", "name", "kind", "tier", "size_m", "axes", "test_only", "created", "created_by",
                                   "sources", "gate", "licences", "notes")}
    out["stages"] = [{"stage": f"{s['n']:02d}_{s['op']}", "who": s.get("who"), "finished": s.get("finished"),
                      "params": s.get("params"), "tools": s.get("tools"),
                      "rolled_back": bool(s.get("rolled_back")),
                      "output_sha256": (s.get("output") or {}).get("sha256", "")[:16]} for s in rec.get("stages") or []]
    out["current"] = f"{st['n']:02d}_{st['op']}" if st else None
    out["checkpoints"] = (rec.get("checkpoints") or [])[-10:]
    out["marks"] = list((rec.get("marks") or {}).keys())
    out["exportable"] = store.exportable(rec)
    out["model"] = _rel(store.current_model(rec)) if st else None
    return done(out)


@op("asset.list", "read", "Every asset, newest first: tier, stage, gate state.", {"n": "optional: how many (default 50)"})
def _asset_list(inp, who, ctx):
    return done({"assets": store.recent(int(inp.get("n") or 50))})


@op("asset.checkpoint", "change", "Keep the record as it is now, with a label (every changing operation does this by "
    "itself first).", {"asset": "required", "label": "optional"})
def _asset_checkpoint(inp, who, ctx):
    rec = store.load(_asset(inp))
    return done(store.checkpoint(rec, str(inp.get("label") or "by_hand"), who))


def _rollback_dry(inp, who, ctx):
    rec = store.load(_asset(inp))
    live = store.live_stages(rec)
    if inp.get("to_stage") not in (None, ""):
        t = store.find_stage(rec, inp["to_stage"])
    else:
        k = int(inp.get("steps") or 1)
        t = live[-1 - k] if k < len(live) else None
    undo = [f"{s['n']:02d}_{s['op']}" for s in live if t and s["n"] > t["n"]]
    return {"status": "dry_run", "would": f"put {t['n']:02d}_{t['op']} back as the current stage, rolling back "
            f"{', '.join(undo) or 'nothing'} (their folders moved to _moved, not deleted)" if t else
            "nothing: there is no stage that far back", "changes": 0}


@op("asset.rollback", "change", "Put an earlier stage back. steps=1 undoes the last stage; to_stage names the one to return "
    "to. The stages undone are kept (moved under _moved\\), never deleted.",
    {"asset": "required", "steps": "optional: how many stages back (default 1)",
     "to_stage": "optional: a stage number, folder name (03_mesh_tidy) or operation"}, dry=_rollback_dry)
def _asset_rollback(inp, who, ctx):
    rec = store.load(_asset(inp))
    r = store.rollback(rec, who, steps=inp.get("steps"), to_stage=inp.get("to_stage"))
    rec = store.load(rec["id"])
    r["model"] = _rel(store.current_model(rec))
    return done(r)


@op("asset.note", "change", "A note about an asset, between a person and an assistant (shown in the window's Notes).",
    {"asset": "required", "text": "required"})
def _asset_note(inp, who, ctx):
    rec = store.load(_asset(inp))
    return done(store.note(rec, inp["text"], who))


# ------------------------------------------------------------------------------------------------ mesh
def _tidy_args(rec, inp) -> tuple[list, dict]:
    size = store.size_of(inp.get("size")) or rec.get("size_m") or {}
    params = {"scraps": float(inp.get("scraps", 0.02)), "weld": float(inp.get("weld", 0.00001)),
              "turn_deg": float(inp.get("turn_deg") or 0), "floor": not inp.get("no_floor"),
              "centre": not inp.get("keep_centre"), "size": size}
    args = ["--scraps", params["scraps"], "--weld", params["weld"]]
    if params["turn_deg"]:
        args += ["--turn", params["turn_deg"]]
    if size:
        k = next(k for k in ("height", "width", "depth") if k in size)
        args += [f"--{k}", size[k]]
    if inp.get("no_floor"):
        args.append("--no-floor")
    if inp.get("keep_centre"):
        args.append("--keep-centre")
    return args, params


def _tidy_dry(inp, who, ctx):
    rec = store.load(_asset(inp))
    args, params = _tidy_args(rec, inp)
    return {"status": "dry_run", "would": f"mesh.tidy on {rec['id']} ({store.stage_dir(rec, store.current_stage(rec)).name}) "
            f"with {params}; a checkpoint first; the result becomes the next stage", "changes": 0,
            "note": "" if params["size"] else "no real size given or in the record: it keeps the size it has"}


@op("mesh.tidy", "change", "Weld seams, take off loose scraps, set the real size in metres, stand it on the floor, turn "
    "its front to +Z (Blender; RPG_Forge's proven tidy script). A new stage; a checkpoint first.",
    {"asset": "required", "size": "optional: {\"height\": m} (or width, depth); else the record's real size",
     "scraps": "optional: pieces under this share of the largest piece's vertices go (default 0.02; 0 keeps all)",
     "weld": "optional: metres (default 0.00001)", "turn_deg": "optional: turn about the up axis so the front faces +Z",
     "no_floor": "optional", "keep_centre": "optional"}, long=True, dry=_tidy_dry)
def _mesh_tidy(inp, who, ctx):
    from . import blender
    rec = store.load(_asset(inp))
    args, params = _tidy_args(rec, inp)
    src = store.current_model(rec)
    st, d = store.begin_stage(rec, "mesh.tidy", who, params, ["blender", "polysmith"])
    try:
        res = blender.run("tidy_model.py", ["--in", str(src), "--to", str(d / "model.glb")] + args, d / "_run",
                          name="tidy", who=who, say=ctx.get("say"))
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    if params["size"] and not rec.get("size_m"):
        rec["size_m"] = params["size"]
    store.finish_stage(rec, st, ctx.get("run_id", ""), res)
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, "tidy": res, "axes": AXES},
                "mesh.measure, then polysmith_look (clay, wire)")


@op("mesh.measure", "read", "The numbers first: size in metres, triangles, pieces, open and non-manifold edges, level, "
    "loose pieces, white mirrors, thin walls, texel density, texture memory, unsure metal. Each limit says pass or fail.",
    {"asset": "required", "stage": "optional: any stage (default the current one)"})
def _mesh_measure(inp, who, ctx):
    from .geom import measure
    rec = store.load(_asset(inp))
    st = store.find_stage(rec, inp.get("stage"))
    model = store.model_of(rec, st["n"])
    r = measure.run(model, rec)
    out = {"asset": rec["id"], "stage": store.stage_dir(rec, st).name, **r}
    p = store.stage_dir(rec, st) / "measure.json"
    if p.parent.is_dir():
        p.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return done(out, "gate.run when the numbers pass" if r["ok"] else "the fails name what to fix first")


# ------------------------------------------------------------------------------------------------ look
@op("look", "read", "A picture of an asset (polysmith_look): view, shading, pose, stage. Made by Blender, kept, made again "
    "only when missing. Marks are drawn over it.",
    {"asset": "required", "view": "optional: front | back | left | right | top | bottom | three_quarter (side = left), "
     "or a camera {kind, eye, target, up, ortho_size | fov_deg}", "shading": "optional: textured | clay | wire | normals | "
     "weights | uv | flow (default clay)", "pose": "optional: rest", "stage": "optional", "size": "optional: pixels "
     "(default 768)", "bone": "optional: for weights", "marks": "optional: false leaves marks off"})
def _look(inp, who, ctx):
    from . import look
    r = look.look(_asset(inp), inp.get("view") or "front", str(inp.get("shading") or "clay"), str(inp.get("pose") or "rest"),
                  inp.get("stage"), int(inp.get("size") or 768), str(inp.get("bone") or ""),
                  inp.get("marks", True) is not False, who, ctx.get("say"))
    r["picture"] = _rel(r["picture"])
    if r.get("picture_plain"):
        r["picture_plain"] = _rel(r["picture_plain"])
    return done(r)


# ------------------------------------------------------------------------------------------------ marks
@op("mark.views", "change", "The standard renders for marking: six sides and a three-quarter view of a stage, each "
    "saved with its camera. Also checks that Blender's pictures and Polysmith's own map of triangles agree on the outline.",
    {"asset": "required", "stage": "optional", "size": "optional: pixels (default 768)",
     "shading": "optional: textured (default) or clay"}, long=True)
def _mark_views(inp, who, ctx):
    from . import marks
    r = marks.views(_asset(inp), inp.get("stage"), None, int(inp.get("size") or 768), str(inp.get("shading") or "textured"),
                    who, ctx.get("say"))
    for v in r["views"]:
        v["picture"] = _rel(v["picture"])
    return done(r, "look at them (polysmith_pictures), then mark.add on one")


@op("mark.add", "change", "A mark on one view: a point, a line, a region (polygon) or a box, in that view's picture's "
    "pixels ([x, y] from the top-left), with a name and a purpose. The same name on several views is one mark.",
    {"asset": "required", "name": "required", "view": "required: front | back | left | right | top | bottom | three_quarter",
     "kind": "required: point | line | region | box", "points": "required: [[x, y], ...]",
     "purpose": "optional: hair | cut | hinge | seam | part | loop | collar | loose_clothing | defect | test | note",
     "width": "optional: a line's or point's width in pixels (default 6)", "stage": "optional",
     "size": "optional: the picture's size in pixels (default 768)", "normalized": "optional: true if points are 0..1"})
def _mark_add(inp, who, ctx):
    from . import marks
    return done(marks.add(_asset(inp), inp["name"], inp["view"], inp["kind"], inp["points"], who,
                          str(inp.get("purpose") or ""), float(inp.get("width") or 6), inp.get("stage"),
                          bool(inp.get("normalized")), str(inp.get("note") or ""), inp.get("size")))


@op("mark.lift", "change", "Cast marks onto the mesh: each marked pixel names the triangle it shows. Regions given on "
    "several views are voted per triangle; unseen triangles take their neighbours'; disagreement is reported.",
    {"asset": "required", "names": "optional: the marks to lift (default all)"})
def _mark_lift(inp, who, ctx):
    from . import marks
    names = inp.get("names")
    if isinstance(names, str):
        names = [names]
    return done(marks.lift(_asset(inp), names, who), "polysmith_look from another side: the lifted marks are drawn on it")


@op("mark.list", "read", "What is marked on an asset, on which model, and what it landed on.", {"asset": "required"})
def _mark_list(inp, who, ctx):
    from . import marks
    return done(marks.listing(_asset(inp)))


@op("mark.clear", "change", "Take marks off by name (kept under _moved\\, never deleted).",
    {"asset": "required", "names": "required: [names]"})
def _mark_clear(inp, who, ctx):
    from . import marks
    names = inp["names"] if isinstance(inp["names"], list) else [inp["names"]]
    return done(marks.clear(_asset(inp), names, who))


# ------------------------------------------------------------------------------------------------ gate
# the sets each phase's own operation draws (its stills need that phase's own scene and measures): gate.run hands
# them over, so one call reaches every set
PHASE_SETS = {"head": ("head.gate", "ops_head"), "hands": ("hands.gate", "ops_body"), "body": ("body.gate", "ops_body"),
              "hair": ("hair.gate", "ops_hair"), "skin": ("skin.gate", "ops_skin")}


@op("gate.run", "change", "The game engine judges the model: the set's stills under a named light, and the engine's own "
    "measurements, judged first. Measurements that pass wait for a look (gate.result). The Head, Hands, Body, Hair and "
    "Skin sets are handed to head.gate, hands.gate, body.gate, hair.gate and skin.gate (the rest of the input goes with "
    "them).",
    {"asset": "required", "set": "optional: thing (default), head, hands, body, hair or skin",
     "light": "optional: a light preset (default neutral_studio)", "stage": "optional"}, long=True)
def _gate_run(inp, who, ctx):
    from . import gate
    set_name = str(inp.get("set") or "thing")
    if set_name in PHASE_SETS:
        name, module = PHASE_SETS[set_name]
        import importlib
        importlib.import_module(f"{__package__}.{module}")          # registers its operations
        if name not in OPS:
            raise store.StoreError(f"the {set_name} set is drawn by {name}, which this Polysmith does not have")
        return OPS[name].fn({k: v for k, v in inp.items() if k != "set"}, who, ctx)
    r = gate.run(_asset(inp), str(inp.get("set") or "thing"), str(inp.get("light") or "neutral_studio"), inp.get("stage"),
                 who, ctx.get("say"))
    r["stills"] = [_rel(s) for s in r["stills"]]
    return done(r, "look at the stills (polysmith_pictures), then gate.result" if r["state"] != "failed"
                else "the measurement fails name what to fix")


@op("gate.result", "change", "The look's answer on a gate run: verdict pass, or fail with defects from the fixed list (hole, "
    "floating piece, melted detail, painted-in light, visible seam, stretched texture, wrong size, parts crossing, flat "
    "face, dead eyes, scalp showing), each with where. A look never overrules a failed measurement.",
    {"asset": "required", "verdict": "required: pass | fail",
     "defects": "optional: [{\"name\": \"visible seam\", \"where\": {\"still\": \"turn_045\", \"point\": [x, y]}}]",
     "run": "optional: a gate run (default the latest)", "note": "optional",
     "compare": "optional: {\"a\": run, \"b\": run, \"answer_ab\": \"a\"|\"b\"|\"same\", \"answer_ba\": ...}"})
def _gate_result(inp, who, ctx):
    from . import gate
    return done(gate.result(_asset(inp), inp["verdict"], who, inp.get("defects"), str(inp.get("run") or ""),
                            str(inp.get("note") or ""), inp.get("compare")))


@op("gate.sets", "read", "The gate's test sets, light presets and the named defect list.")
def _gate_sets(inp, who, ctx):
    from . import gate
    return done({"sets": gate.sets(), "lights": sorted(gate.light_presets()), "defects": list(gate.DEFECTS)})


# ------------------------------------------------------------------------------------------------ licences, comfy, jobs
@op("licence.list", "read", "The licence ledger: every tool, model and template, as read at its source.",
    {"key": "optional: one entry"})
def _licence_list(inp, who, ctx):
    led = licences.load()
    if inp.get("key"):
        e = led["by_key"].get(str(inp["key"]))
        if not e:
            raise store.StoreError(f"no ledger entry {inp['key']!r}")
        return done(e)
    return done({"summary": licences.summary(led),
                 "entries": [{"key": e["key"], "name": e["name"], "commercial_ok": e["commercial_ok"],
                              "licence": e["licence"][:120]} for e in led["entries"]]})


@op("licence.check", "read", "Whether tools (or an asset's whole history) are commercial-OK.",
    {"keys": "optional: [keys]", "asset": "optional: an asset (its history's tools)"})
def _licence_check(inp, who, ctx):
    if inp.get("asset"):
        return done(store.exportable(store.load(_asset(inp))))
    return done(licences.check(list(inp.get("keys") or [])))


@op("comfy.check", "read", "Every ComfyUI found and what each can do: ready, nearly (with the exact gap), not here.")
def _comfy_check(inp, who, ctx):
    from .comfy import connections
    return done(json.loads(connections.summary_json(connections.check_all(settings.load()))))


@op("jobs.list", "read", "The job queue, newest first.", {"n": "optional"})
def _jobs_list(inp, who, ctx):
    return done({"counts": jobs.counts(), "jobs": jobs.recent(int(inp.get("n") or 20))})


@op("jobs.get", "read", "One job: its state and, when done, its answer.", {"id": "required"})
def _jobs_get(inp, who, ctx):
    j = jobs.get(str(inp["id"]))
    if not j:
        raise store.StoreError(f"no job {inp['id']!r}")
    return done(j)


# ------------------------------------------------------------------------------------------------ more operations
def _load_more() -> list[str]:
    """Each later phase keeps its operations in its own module, polysmith/ops_<area>.py (ops_head.py, ops_things.py ...),
    registered with the same @op decorator: two builds can add operations side by side without editing this file."""
    import importlib
    import pkgutil
    loaded = []
    for m in pkgutil.iter_modules([str(Path(__file__).parent)]):
        if m.name.startswith("ops_"):
            try:
                importlib.import_module(f"{__package__}.{m.name}")
                loaded.append(m.name)
            except Exception as e:  # noqa: BLE001 - one broken module never takes the others down
                log.get("ops").error("operations module %s did not load: %s", m.name, e)
    return loaded


# ------------------------------------------------------------------------------------------------ the call
def _keys_file() -> Path:
    return paths.ensure(paths.local() / "run") / "idempotency.json"


def _with_key(key: str, name: str, fn) -> dict:
    p = _keys_file()
    try:
        seen = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        seen = {}
    if key in seen:
        prev = seen[key]
        return {**prev["answer"], "note": f"already done with this idempotency key at {prev['at']}; not done again"}
    ans = fn()
    if ans.get("status") in ("done", "running"):
        seen[key] = {"op": name, "at": datetime.now().isoformat(timespec="seconds"), "answer": ans}
        cut = sorted(seen.items(), key=lambda kv: kv[1]["at"])[-2000:]
        p.write_text(json.dumps(dict(cut), indent=0, default=str), encoding="utf-8")
    return ans


_MORE = None


def handle(req: dict, inline: bool = False) -> dict:
    """One request. `inline`: run long work here and now (the worker, a test); otherwise long work becomes a job."""
    global _MORE
    if _MORE is None:
        _MORE = _load_more()
    name = str(req.get("op") or "")
    o = OPS.get(name)
    if not o:
        return error("invalid_input", f"no operation {name!r}", "polysmith_search lists them, with their exact input")
    inp = req.get("input") or {}
    if not isinstance(inp, dict):
        return error("invalid_input", "input must be an object", "pass input as {\"field\": value}")
    who = str(req.get("who") or "").strip()
    if o.kind == "change" and not who:
        return error("invalid_input", "say who you are: who = your name as you sign it (it goes into the asset's record)",
                     "call again with who")
    missing = [f for f in o.required if inp.get(f) in (None, "", [])]
    if missing:
        return error("invalid_input", f"{name} needs {', '.join(missing)}", f"polysmith_search \"{name}\" shows its input")
    if req.get("dry_run") and o.kind == "change":
        try:
            return o.dry(inp, who, {}) if o.dry else {"status": "dry_run", "would": f"{name} with {json.dumps(inp)[:300]}",
                                                      "changes": 0}
        except store.StoreError as e:
            return error("refused", str(e), "change the input")
    if o.long and not inline:
        def queue():
            j = jobs.submit(name, inp, who, str(inp.get("asset") or ""))
            return {"status": "running", "job": j["id"], "next": "polysmith_wait with this job id",
                    "worker_started": j.get("worker")}
        return _with_key(str(req["key"]), name, queue) if req.get("key") else queue()
    lg = log.get("ops")
    with log.run(name.replace(".", "_"), [name, json.dumps(inp)[:400]], who=who, echo=False) as r:
        ctx = {"run_id": r.id, "say": r.say, "job": req.get("job")}
        t0 = time.time()
        try:
            if o.kind == "change" and req.get("key"):
                ans = _with_key(str(req["key"]), name, lambda: o.fn(inp, who, ctx))
            else:
                ans = o.fn(inp, who, ctx)
        except store.StoreError as e:
            ans = error("refused", str(e), "read the message: it says what to change")
        except Exception as e:  # noqa: BLE001 - every failure is an answer
            r.detail(traceback.format_exc())
            ans = error("internal", f"{type(e).__name__}: {e}", f"the run's folder has the whole of it: logs/runs/{r.id}")
        r.result({"status": ans.get("status"), "code": ans.get("code"), "job": req.get("job")})
        r.detail(json.dumps(ans, default=str)[:20000])
        lg.info("op %s by %s: %s (%.1f s)", name, who or "-", ans.get("status"), time.time() - t0)
        if isinstance(ans, dict):
            ans.setdefault("run", r.id)
    return ans


def search(query: str = "") -> dict:
    global _MORE
    if _MORE is None:
        _MORE = _load_more()
    q = [w for w in str(query or "").lower().split() if w]
    rows = [o.describe() for o in OPS.values()
            if not q or any(w in (o.name + " " + o.doc + " " + " ".join(o.inputs)).lower() for w in q)]
    return {"operations": rows, "axes": AXES,
            "how": "polysmith_call(op, input, who, dry_run, idempotency_key). Long work answers with a job id at once: "
                   "polysmith_wait shows it when it is done."}


def main() -> int:
    paths.apply_env()
    real_out = sys.stdout
    sys.stdout = sys.stderr                  # every print in the operations goes to stderr, never into the answer
    try:
        req = json.loads(sys.stdin.read() or "{}")
        ans = handle(req, inline=bool(req.get("inline")))
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        ans = error("internal", f"{type(e).__name__}: {e}", "logs\\polysmith_<date>.log")
    real_out.write(json.dumps(ans, default=str, ensure_ascii=False) + "\n")
    real_out.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
