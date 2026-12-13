"""Operations the window needs that no earlier phase had (Phase 7). They are ordinary operations, registered with the
same @op decorator into polysmith/ops.py's table, so the window, the connector and the command line all call the same
code and see the same answers. The window has no logic of its own: it shows what these return.

    asset.stage        one stage of an asset: what ran, its parameters, its result and every file it wrote
    asset.made         how each part of a model was made (generated, template, library, baked, made by rule,
                       hand-edited, script, brought in), for the colours in the 3D view and on the cards
    mark.get           every mark on an asset with its points on each view (to draw them, and to move one)
    gate.runs          the gate's runs, for one asset or all, with their stills and the looks given
    licence.uses       the whole ledger, each entry with the assets whose history used it
    notes.list         every note, newest first (a plain list by asset; not an inbox)
    settings.get       this computer's settings (keys hidden), the folders, and the tiers' starting budgets
    settings.set       change a setting (a copy of the file is kept first)
    programs.check     Blender, the game engine, Polysmith's own Python packages, templates, the card lock
    comfy.find         every ComfyUI that answers, quickly (comfy.check says what each can do)
    comfy.connect      add, change or take out a ComfyUI connection, then ask it
    comfy.models       every model file the shipped workflows need, its folder and where it is published
    comfy.test         one small test model on the first ComfyUI ready for it (asks the card first, like generate.model)
    comfy.workflow_add, comfy.workflow_list, comfy.workflow_check, comfy.workflow_say
                       bring your own workflow (polysmith/comfy/byow.py; docs/WORKFLOWS.md)

Until polysmith/ops_window.py exists (a two-line file that imports this one), only the window loads these.
"""
from __future__ import annotations

import json
import re
import struct
from pathlib import Path

from .. import licences, paths, settings, store
from ..ops import AXES, done, op

ORIGINS = {   # how a part was made: the colour the window draws it in, and what the word means
    "generated": ("#8b5cf6", "made by a generative model (image to 3D, a generated likeness target)"),
    "template": ("#22d3ee", "a clean pre-made template (a face kit, a template hand)"),
    "library": ("#a3e635", "taken from a library (a hairstyle, a motion set)"),
    "baked": ("#f59e0b", "its surface baked or repainted onto it (bake, upscale, clean colour, repaint)"),
    "made by rule": ("#38bdf8", "built by Polysmith's own code from measured rules (hair cards, eye maps, correctives)"),
    "hand-edited": ("#f472b6", "shaped by marks a person drew"),
    "script": ("#ef4444", "changed by a recorded script (script.run)"),
    "brought in": ("#9ca3af", "a model from elsewhere, as it came"),
}
GENERATIVE_TOOLS = {"trellis2", "pixal3d", "generate.model"}
BAKE_OPS = {"mesh.bake", "mesh.texture_up", "mesh.delight", "mesh.repaint", "head.bake", "head.skin_detail",
            "hands.skin", "head.delight"}
MARK_OPS = {"mesh.split_part", "mesh.articulate", "mark.parts", "hair.split", "head.join"}
HEAD_MESHES = {"head", "eye_l", "eye_r", "teeth", "tongue"}
PICTURE = (".png", ".jpg", ".jpeg", ".webp")
DATA = (".json", ".txt", ".log", ".csv")


def _rel(p) -> str:
    try:
        return Path(p).resolve().relative_to(paths.root().resolve()).as_posix()
    except ValueError:
        return str(p)


def _asset(inp) -> str:
    a = str(inp.get("asset") or "").strip()
    if not a:
        raise store.StoreError("asset: the asset's id (asset.list shows them)")
    return a


def _window_who() -> str:
    return str((settings.load().get("window") or {}).get("who") or "a person, in the window")


def glb_json(p: Path) -> dict:
    """The JSON chunk of a .glb, read without loading its buffers."""
    with open(p, "rb") as f:
        head = f.read(20)
        if len(head) < 20 or head[:4] != b"glTF":
            raise store.StoreError(f"{p.name} is not a .glb")
        n, kind = struct.unpack("<II", head[12:20])
        if kind != 0x4E4F534A:
            raise store.StoreError(f"{p.name}: its first chunk is not JSON")
        return json.loads(f.read(n).decode("utf-8"))


# ------------------------------------------------------------------------------------------------ asset.stage
@op("asset.stage", "read", "One stage of an asset: the operation, who ran it and when, its parameters and tools, its whole "
    "result, and every file it wrote (pictures first). For a page that shows any stage as it is, whatever it returns.",
    {"asset": "required", "stage": "optional: a number, folder name or operation (default the current stage)"})
def _asset_stage(inp, who, ctx):
    rec = store.load(_asset(inp))
    st = store.find_stage(rec, inp.get("stage"))
    d = store.stage_dir(rec, st)
    files = {"pictures": [], "models": [], "data": [], "other": []}
    if d.is_dir():
        for f in sorted(d.rglob("*")):
            if not f.is_file() or "_run" in f.relative_to(d).parts[:-1]:
                continue
            ext = f.suffix.lower()
            key = ("pictures" if ext in PICTURE else "models" if ext in (".glb", ".gltf") else
                   "data" if ext in DATA else "other")
            files[key].append({"file": _rel(f), "name": f.relative_to(d).as_posix(), "bytes": f.stat().st_size})
    entry = {k: st.get(k) for k in ("n", "op", "who", "started", "finished", "params", "tools", "run", "from_stage",
                                    "rolled_back")}
    entry["stage"] = d.name
    entry["result"] = st.get("result")
    if not entry["result"] and (d / "run.json").is_file():
        try:
            entry["result"] = json.loads((d / "run.json").read_text(encoding="utf-8")).get("result")
        except ValueError:
            pass
    entry["files"] = files
    entry["axes"] = AXES
    return done(entry)


# ------------------------------------------------------------------------------------------------ asset.made
def _is_person(who: str, window_who: str) -> bool:
    w = (who or "").lower()
    if not w:
        return False
    return w == window_who.lower() or not any(x in w for x in ("assistant", "claude", ".bat", "test", "build", "phase",
                                                               "recipe", "worker"))


def _source_origin(rec: dict) -> str:
    stages = store.live_stages(rec)
    first = stages[0] if stages else {}
    tools = set(first.get("tools") or [])
    if tools & GENERATIVE_TOOLS or any(s["op"] == "generate.model" for s in stages):
        return "generated"
    prov = ((rec.get("sources") or [{}])[0].get("provenance") or {})
    if prov.get("kind") == "model_3d" or str(prov.get("model") or "").lower() in GENERATIVE_TOOLS:
        return "generated"
    if rec.get("head") or rec.get("hair"):              # a likeness target is made by image-to-3D (section 5.1, H1)
        return "generated"
    return "brought in"


def made(rec: dict, stage=None) -> dict:
    st = store.find_stage(rec, stage)
    upto = [s for s in store.live_stages(rec) if s["n"] <= st["n"]]
    ops_done = [s["op"] for s in upto]
    src = _source_origin(rec)
    window_who = _window_who()
    hand = any(_is_person(v.get("by") or m.get("created_by") or "", window_who)
               for m in (rec.get("marks") or {}).values() for v in m.get("views") or []) and \
        any(o in MARK_OPS for o in ops_done)
    scripted = "script.run" in ops_done
    baked = [o for o in ops_done if o in BAKE_OPS]
    try:
        g = glb_json(store.stage_dir(rec, st) / "model.glb")
    except (OSError, store.StoreError, ValueError):
        g = {}
    names = []
    for nd in g.get("nodes") or []:
        if "mesh" in nd:
            mname = (g.get("meshes") or [{}])[nd["mesh"]].get("name") or ""
            names.append(nd.get("name") or mname or f"mesh_{nd['mesh']}")
    if not names:
        names = [m.get("name") or f"mesh_{i}" for i, m in enumerate(g.get("meshes") or [])]
    parts = []
    for n in dict.fromkeys(names):
        low = n.lower()
        shape = src
        if low in HEAD_MESHES or low.startswith(("head_", "eye_")) and "head.fit" in ops_done:
            shape = "template"
        elif low in ("hair", "haircards"):
            last = next((o for o in reversed(ops_done) if o.startswith("hair.")), "")
            shape = "library" if last == "hair.fallback" else ("made by rule" if low == "haircards" else "generated")
        elif low.startswith(("socket_",)) or (hand and low not in ("body",) and "mesh.split_part" in ops_done
                                               and not low.startswith(("body", "mesh_"))):
            shape = "hand-edited"
        if scripted:
            shape = "script"
        surface = "baked" if baked else shape
        parts.append({"mesh": n, "shape": shape, "surface": surface})
    extra = []
    if any(o == "hands.graft" for o in ops_done):
        extra.append({"part": "hands", "shape": "template", "note": "MakeHuman's template hands, grafted onto the body"})
    if any(o == "body.motions" for o in ops_done):
        extra.append({"part": "motions", "shape": "library", "note": "a motion library fitted to the skeleton"})
    if any(o in ("body.correctives", "hands.poses", "body.bones") for o in ops_done):
        extra.append({"part": "helper bones and poses", "shape": "made by rule", "note": "correctives, finger poses, chains"})
    present = list(dict.fromkeys([p["shape"] for p in parts] + [p["surface"] for p in parts] +
                                 [e["shape"] for e in extra] + ([src] if not parts else []) +
                                 (["hand-edited"] if hand else [])))
    main = parts[0]["shape"] if len(parts) == 1 else (src if not parts else
                                                      max(set(p["shape"] for p in parts),
                                                          key=lambda x: sum(1 for p in parts if p["shape"] == x)))
    return {"asset": rec["id"], "stage": store.stage_dir(rec, st).name, "main": main, "origins": present,
            "parts": parts, "also": extra,
            "legend": {k: {"colour": c, "means": m} for k, (c, m) in ORIGINS.items()},
            "how": "shape: how a part's form was made; surface: how its colours were made"}


@op("asset.made", "read", "How each part of a model was made: generated, template, library, baked, made by rule, "
    "hand-edited, script or brought in, by mesh, read from the asset's own history. The window colours parts by it.",
    {"asset": "required", "stage": "optional (default the current stage)"})
def _asset_made(inp, who, ctx):
    return done(made(store.load(_asset(inp)), inp.get("stage")))


@op("asset.cards", "read", "Every asset as a card: asset.list's line plus how it was made and its newest picture, for a "
    "wall of cards.", {"n": "optional: how many (default 60)", "kind": "optional: only this kind (person, prop ...)",
                       "lane": "optional: people | things | hair"})
def _asset_cards(inp, who, ctx):
    out = []
    for s in store.recent(int(inp.get("n") or 60)):
        try:
            rec = store.load(s["id"])
        except Exception:  # noqa: BLE001
            continue
        lane = "hair" if rec.get("hair") else "people" if rec.get("kind") == "person" else "things"
        if inp.get("kind") and rec.get("kind") != inp["kind"]:
            continue
        if inp.get("lane") and lane != inp["lane"]:
            continue
        try:
            m = made(rec)
            origins, main = m["origins"], m["main"]
        except Exception:  # noqa: BLE001
            origins, main = [_source_origin(rec)], _source_origin(rec)
        pic = None
        g = rec.get("gate") or {}
        gd = store.folder(rec["id"]) / "gate" / str(g.get("run") or "_")
        for name in ("turn_045.png", "front.png", "three_quarter.png", "on_body_front.png"):
            if (gd / name).is_file():
                pic = _rel(gd / name)
                break
        if not pic:
            looks = sorted((store.folder(rec["id"]) / "looks").glob("*/*.png"), key=lambda p: p.stat().st_mtime,
                           reverse=True) if (store.folder(rec["id"]) / "looks").is_dir() else []
            pic = _rel(looks[0]) if looks else None
        out.append({**s, "lane": lane, "made": main, "origins": origins, "picture": pic,
                    "head_asset": (rec.get("hair") or rec.get("person") or {}).get("head_asset"),
                    "template": (rec.get("head") or {}).get("template")})
    return done({"cards": out, "legend": {k: {"colour": c, "means": m} for k, (c, m) in ORIGINS.items()}})


# ------------------------------------------------------------------------------------------------ marks
@op("mark.get", "read", "Every mark on an asset with its points on each view, its kind, width and purpose, and what it "
    "landed on: enough to draw it again over its view, or to move it (mark.clear, then mark.add or hair.mark).",
    {"asset": "required", "name": "optional: one mark"})
def _mark_get(inp, who, ctx):
    rec = store.load(_asset(inp))
    cur = store.current_stage(rec)
    cur_sha = ((cur or {}).get("output") or {}).get("sha256")
    out = []
    for name, m in (rec.get("marks") or {}).items():
        if inp.get("name") and store.slug(inp["name"]) != name:
            continue
        lf = m.get("lifted") or {}
        out.append({"mark": name, "kind": m.get("kind"), "purpose": m.get("purpose"), "created_by": m.get("created_by"),
                    "views": [{"view": v.get("view"), "points": v.get("points"), "width": v.get("width"),
                               "size": (v.get("camera") or {}).get("size"), "stage": v.get("stage"), "by": v.get("by"),
                               "at": v.get("at")} for v in m.get("views") or []],
                    "lifted": ({"triangles": lf.get("triangles"), "stage": lf.get("stage"),
                                "on_current_model": lf.get("model_sha256") == cur_sha} if lf else None)})
    return done({"asset": rec["id"], "marks": out})


# ------------------------------------------------------------------------------------------------ gate
def _run_entry(rec: dict, g: dict) -> dict:
    d = store.folder(rec["id"]) / "gate" / g["run"]
    e = {"asset": rec["id"], "name": rec.get("name"), **g, "stills": [], "parts": []}
    try:
        j = json.loads((d / "judged.json").read_text(encoding="utf-8"))
        e["state"] = j.get("state", g.get("state"))
        e["looks"] = j.get("looks") or []
        e["measurement_fails"] = j.get("measurement_fails") or []
        e["lines"] = j.get("lines") or []
        e["seconds"] = j.get("seconds")
    except (OSError, ValueError):
        e["looks"] = []
    if d.is_dir():
        e["stills"] = [_rel(p) for p in sorted(d.glob("*.png"))]
        if (d / "parts").is_dir():
            e["parts"] = [_rel(p) for p in sorted((d / "parts").glob("*.png"))]
    return e


@op("gate.runs", "read", "The gate's runs, newest first: for one asset, or for every asset. Each with its set, light, "
    "stage, state, the measurement fails, every still (and the part-by-part stills), and the looks given on it.",
    {"asset": "optional (default every asset)", "set": "optional: thing | head | hands | body | hair",
     "state": "optional: passed | failed | waiting for a look", "n": "optional: how many runs (default 40)"})
def _gate_runs(inp, who, ctx):
    ids = [_asset(inp)] if inp.get("asset") else store.all_ids()
    runs = []
    for aid in ids:
        try:
            rec = store.load(aid)
        except Exception:  # noqa: BLE001
            continue
        for g in rec.get("gate_runs") or []:
            if inp.get("set") and g.get("set") != inp["set"]:
                continue
            runs.append((g.get("at") or "", rec, g))
    runs.sort(key=lambda x: x[0], reverse=True)
    seen_sets = {g.get("set") for _, _, g in runs if g.get("set")}
    out = []
    for _, rec, g in runs:
        e = _run_entry(rec, g)
        if inp.get("state") and e.get("state") != inp["state"]:
            continue
        out.append(e)
        if len(out) >= int(inp.get("n") or 40):
            break
    from .. import gate
    return done({"runs": out, "defects": list(gate.DEFECTS), "sets": sorted(set(gate.sets()) | seen_sets)})


# ------------------------------------------------------------------------------------------------ licences
@op("licence.uses", "read", "The whole licence ledger, every entry as read at its source (licence, where, when, verdict, "
    "conditions, patent look), each with the assets whose live history used it.", {"key": "optional: one entry"})
def _licence_uses(inp, who, ctx):
    led = licences.load()
    used: dict[str, list] = {}
    for aid in store.all_ids():
        try:
            rec = store.load(aid)
        except Exception:  # noqa: BLE001
            continue
        for k in sorted({k for s in store.live_stages(rec) for k in s.get("tools") or []}):
            used.setdefault(k, []).append(aid)
    rows = []
    for e in led["entries"]:
        if inp.get("key") and e["key"] != inp["key"]:
            continue
        pl = e.get("patent_look")
        rows.append({k: e.get(k) for k in ("key", "name", "role", "licence", "read_at", "read_on", "commercial_ok",
                                           "verdict", "conditions", "note", "phases")}
                    | {"patent_look": pl if isinstance(pl, (str, type(None))) else json.dumps(pl)[:600],
                       "assets": used.get(e["key"], [])})
    unknown = sorted(k for k in used if k not in led["by_key"])
    return done({"summary": licences.summary(led), "entries": rows, "used_but_not_in_the_ledger": unknown})


# ------------------------------------------------------------------------------------------------ notes
@op("notes.list", "read", "Every note between a person and an assistant, newest first, each with its asset. A plain list "
    "by asset (asset.note adds one).", {"asset": "optional: one asset"})
def _notes_list(inp, who, ctx):
    ids = [_asset(inp)] if inp.get("asset") else store.all_ids()
    out = []
    for aid in ids:
        try:
            rec = store.load(aid)
        except Exception:  # noqa: BLE001
            continue
        for n in rec.get("notes") or []:
            out.append({"asset": aid, "name": rec.get("name"), **n})
    out.sort(key=lambda n: n.get("at") or "", reverse=True)
    return done({"notes": out})


# ------------------------------------------------------------------------------------------------ settings
def _budgets() -> dict:
    """The tiers' starting values as the code holds them (tuned at the gate, never fixed)."""
    out: dict = {}
    tries = {
        "thing triangles": ("polysmith.geom.measure", "DEFAULTS", "triangle_budget"),
        "retopology quads": ("polysmith.ops_things", "RETOPO_FACES", None),
        "levels kept": ("polysmith.geom.lod", "LEVELS", None),
        "level distances (m)": ("polysmith.geom.lod", "DISTANCE_M", None),
        "largest sheet": ("polysmith.geom.bake", "TIER_MAX_SIZE", None),
        "hair shell triangles": ("polysmith.hair.shell", "BUDGET", None),
        "hair cards": ("polysmith.hair.cards", "CARDS", None),
        "hair strands' seeds": ("polysmith.hair.strands", "SEEDS", None),
        "hair chains": ("polysmith.hair.bones", "CHAINS", None),
        "gameplay head triangles": ("polysmith.head.lod", "GAMEPLAY_TARGETS", None),
    }
    import importlib
    for label, (mod, name, sub) in tries.items():
        try:
            v = getattr(importlib.import_module(mod), name)
            out[label] = v[sub] if sub else v
        except Exception:  # noqa: BLE001 - a lane not installed here: left out, never a fault
            continue
    return json.loads(json.dumps(out, default=str))


def _shown_settings(s: dict) -> dict:
    clean = {k: v for k, v in s.items() if not k.startswith("_")}
    clean["connections"] = [{**c, "key": "(set)" if c.get("key") else ""} for c in clean.get("connections") or []]
    return clean


@op("settings.get", "read", "This computer's settings (a hosted service's key is shown only as set or not), Polysmith's "
    "folders, the game light presets, and the tiers' starting budgets as the code holds them.")
def _settings_get(inp, who, ctx):
    s = settings.load()
    from .. import gate
    return done({"settings": _shown_settings(s), "file": _rel(settings.file()),
                 "folders": {"polysmith": str(paths.root()), "work": str(paths.work()), "logs": str(paths.logs()),
                             "local": str(paths.local())},
                 "defaults": settings.DEFAULTS, "default_addresses": settings.DEFAULT_ADDRESSES,
                 "light_presets": sorted(gate.light_presets()), "tiers": list(store.TIERS), "budgets": _budgets(),
                 "budgets_note": "starting values, set in the code and tuned at the gate; not changed from here"})


SETTABLE = {"blender": str, "godot": str, "search_folders": list, "comfy.wait_for_others": bool,
            "comfy.free_after_heavy": bool, "comfy.wait_minutes": float, "comfy.find_timeout": float,
            "window.who": str, "window.port": int}


def _keep_copy() -> str | None:
    f = settings.file()
    if not f.exists():
        return None
    from datetime import datetime
    d = paths.ensure(paths.local() / "settings_history")
    to = d / f"settings_{datetime.now():%Y%m%d-%H%M%S}.json"
    to.write_bytes(f.read_bytes())
    return _rel(to)


@op("settings.set", "change", "Change this computer's settings: blender, godot (program paths), search_folders, "
    "comfy.wait_for_others, comfy.free_after_heavy, comfy.wait_minutes, comfy.find_timeout, window.who, window.port. A "
    "copy of the file is kept first (local\\settings_history\\). ComfyUI connections: comfy.connect.",
    {"set": "required: {\"blender\": \"...\", \"comfy.wait_minutes\": 60, ...}"},
    dry=lambda inp, who, ctx: {"status": "dry_run", "would": f"set {', '.join((inp.get('set') or {}).keys())} in "
                               "local\\settings.json, keeping a copy first", "changes": 0})
def _settings_set(inp, who, ctx):
    want = inp.get("set")
    if not isinstance(want, dict) or not want:
        raise store.StoreError("set: {\"name\": value}; the names are " + ", ".join(SETTABLE))
    s = settings.load()
    said = []
    for k, v in want.items():
        if k not in SETTABLE:
            raise store.StoreError(f"{k} is not a setting this changes; the settings are {', '.join(SETTABLE)} "
                                   "(connections: comfy.connect)")
        t = SETTABLE[k]
        if t in (int, float) and v in ("", None):
            v = None                                    # empty: back to the default
        try:
            if v is None:
                pass
            elif t is bool:
                v = bool(v) if not isinstance(v, str) else v.strip().lower() in ("1", "true", "yes", "on")
            elif t is list:
                v = [str(x) for x in v] if isinstance(v, list) else [x.strip() for x in str(v).split(";") if x.strip()]
            else:
                v = t(v)
        except (TypeError, ValueError):
            raise store.StoreError(f"{k}: {v!r} is not a {t.__name__}") from None
        if k in ("blender", "godot") and v and not Path(v).is_file():
            said.append(f"{k}: no program at {v} (kept anyway; doctor will say)")
        if "." in k:
            a, b = k.split(".", 1)
            s.setdefault(a, {})[b] = v
        else:
            s[k] = v
    copy = _keep_copy()
    settings.save(s)
    return done({"changed": list(want), "kept_copy": copy, "said": said, "settings": _shown_settings(settings.load())})


# ------------------------------------------------------------------------------------------------ programs
@op("programs.check", "read", "Blender and the game engine (found, version, fit), Polysmith's own Python packages, the "
    "templates, the gate project and the card lock: each with the exact fix for a gap. Asks each program for its version "
    "only; starts nothing else.")
def _programs_check(inp, who, ctx):
    from .. import doctor, engines, fetch
    from ..comfy import cardlock
    s = settings.load()
    out = {"blender": engines.find_blender(s), "engine": engines.find_godot(s)}
    out["python"] = {"core": doctor._mods(doctor.CORE), "optional": doctor._mods(doctor.OPTIONAL)}
    out["python"]["fix"] = "run install.bat again" if not all(v.get("ok", v.get("found", True)) if isinstance(v, dict)
                                                              else v for v in out["python"]["core"].values()) else ""
    out["templates"] = {}
    for name in fetch.all_templates():
        try:
            st = fetch.template_status(name)
            out["templates"][name] = {**st, "fix": "" if st.get("complete") else "run fetch.bat"}
        except Exception as e:  # noqa: BLE001
            out["templates"][name] = {"complete": False, "error": str(e)[:200], "fix": "run fetch.bat"}
    gate_dir = paths.root() / "gate"
    out["gate_project"] = {"present": (gate_dir / "project.godot").is_file(), "folder": _rel(gate_dir)}
    locks = {}
    for c in s.get("connections") or []:
        if c.get("lock_file"):
            try:
                locks[c["lock_file"]] = cardlock.state(Path(c["lock_file"]))
            except Exception as e:  # noqa: BLE001
                locks[c["lock_file"]] = {"error": str(e)[:200]}
    out["card_locks"] = locks
    out["platform"] = {"windows": paths.WIN}
    off = []
    if not out["blender"].get("found"):
        off.append("everything that runs in Blender: tidy, looks, retopology, levels by Decimate, the head's join, "
                   "hair curves, cloth")
    if not out["engine"].get("found"):
        off.append("the gate: no model can pass without the game engine")
    out["switched_off"] = off
    return done(json.loads(json.dumps(out, default=str)))


# ------------------------------------------------------------------------------------------------ ComfyUI
@op("comfy.find", "read", "Every ComfyUI that answers: the connections in the settings and the two default addresses, "
    "asked at once: version, graphics card, memory. (comfy.check also says what each can do.)")
def _comfy_find(inp, who, ctx):
    from ..comfy import connections
    found = connections.find(settings.load())
    return done({"found": [{k: v for k, v in f.items() if k != "conn"} for f in found]})


@op("comfy.models", "read", "Every model file the shipped generation workflows need: the ability, the file, the folder it "
    "goes in under ComfyUI's models, its size where known, and where it is published.")
def _comfy_models(inp, who, ctx):
    from ..comfy import connections
    return done({"files": connections.models_list(settings.load())})


def _connect_dry(inp, who, ctx):
    url = str(inp.get("url") or "").rstrip("/")
    what = "take out" if inp.get("remove") else "add or change"
    return {"status": "dry_run", "would": f"{what} the connection {inp.get('name') or url} in local\\settings.json "
            "(a copy kept first), then ask it for its version", "changes": 0}


@op("comfy.connect", "change", "Add a ComfyUI connection (or change one with the same name, or take one out with remove: "
    "true), keep a copy of the settings first, then ask it: version, graphics card, memory. Another computer: the "
    "address its owner started it on (--listen). Comfy Cloud: https://cloud.comfy.org with key and api_prefix /api "
    "(planned; not tried for real yet).",
    {"url": "required unless remove: http://host:port", "name": "optional: what to call it (default the address)",
     "key": "optional: sent as X-API-Key (a hosted service)", "api_prefix": "optional: /api for Comfy Cloud",
     "folder": "optional: the ComfyUI folder, only if it is on this computer", "output_folder": "optional",
     "managed_elsewhere": "optional: true when another program starts and stops it",
     "lock_file": "optional: a card lock file shared with another program", "remove": "optional: true takes it out"},
    dry=_connect_dry)
def _comfy_connect(inp, who, ctx):
    from ..comfy import connections
    s = settings.load()
    conns = [c for c in s.get("connections") or []]
    name = str(inp.get("name") or "").strip()
    url = str(inp.get("url") or "").strip().rstrip("/")
    if inp.get("remove"):
        keep = [c for c in conns if c["name"] != name and c["url"] != url]
        if len(keep) == len(conns):
            raise store.StoreError(f"no connection named {name or url} in the settings")
        s["connections"] = keep
        copy = _keep_copy()
        settings.save(s)
        return done({"removed": name or url, "kept_copy": copy, "connections": [c["name"] for c in keep]})
    if not re.match(r"^https?://[^\s/]+", url):
        raise store.StoreError("url: an address such as http://127.0.0.1:8188 or https://cloud.comfy.org")
    c = settings.normal_connection({"name": name or url, "url": url})
    for k in ("api_prefix", "folder", "output_folder", "lock_file"):
        if inp.get(k) not in (None, ""):
            c[k] = str(inp[k])
    if inp.get("key"):
        c["key"] = str(inp["key"])
    if inp.get("managed_elsewhere") is not None:
        c["managed_elsewhere"] = bool(inp["managed_elsewhere"])
    old = next((x for x in conns if x["name"] == c["name"]), None)
    if old and not inp.get("key"):
        c["key"] = old.get("key", "")
    conns = [x for x in conns if x["name"] != c["name"]] + [c]
    s["connections"] = conns
    copy = _keep_copy()
    settings.save(s)
    probe = connections.probe(c, timeout=float((s.get("comfy") or {}).get("find_timeout", 3.0)))
    return done({"connection": {**c, "key": "(set)" if c.get("key") else ""}, "changed": bool(old), "kept_copy": copy,
                 "answer": probe},
                "comfy.check says what it can do" if probe.get("up") else
                "it did not answer: is it running, and was it started with --listen if it is on another computer?")


def test_picture(to: Path) -> Path:
    """A picture made here, by rule, for the Connect page's test model: a small wooden stool on a plain ground, seen from
    a three-quarter view. Polysmith's own drawing: no one else's picture is sent anywhere."""
    from PIL import Image, ImageDraw, ImageFilter
    W = 1024
    img = Image.new("RGB", (W, W), (236, 236, 233))
    d = ImageDraw.Draw(img)
    d.ellipse([262, 792, 762, 872], fill=(212, 212, 208))                          # its shadow on the ground
    img = img.filter(ImageFilter.GaussianBlur(10))
    d = ImageDraw.Draw(img)
    wood, dark, side = (176, 118, 66), (122, 78, 40), (150, 98, 52)
    for x0, top, slant in ((330, 430, -40), (610, 430, 40), (455, 450, 0), (470, 470, 0)):   # four legs, splayed
        x1 = x0 + 36
        d.polygon([(x0, top), (x1, top), (x1 + slant, 830), (x0 + slant, 830)], fill=side if slant else dark)
        d.polygon([(x0 + 8, top), (x0 + 16, top), (x0 + 16 + slant, 830), (x0 + 8 + slant, 830)], fill=wood)
    d.polygon([(318, 640), (706, 640), (712, 652), (312, 652)], fill=dark)        # a rung between the legs
    d.ellipse([272, 360, 752, 470], fill=side)                                    # the seat's edge
    d.rectangle([272, 395, 752, 430], fill=side)
    d.ellipse([272, 340, 752, 450], fill=wood)                                    # the seat's top
    d.ellipse([340, 356, 684, 432], outline=(196, 140, 86), width=5)              # a ring of grain
    img = img.filter(ImageFilter.SMOOTH)
    paths.ensure(to.parent)
    img.save(to)
    return to


@op("comfy.test", "change", "One small test model on the first ComfyUI ready for image-to-3D: a picture Polysmith draws "
    "itself (a wooden stool), or your own, through generate.model at the proven preset (untested_ok for a smaller "
    "card's preset). Like generate.model it is sent only when the card lock and that ComfyUI's queue are free. The "
    "model becomes a test-only asset.",
    {"picture": "optional: your own picture of one thing on a plain ground (default: the stool drawn here)",
     "preset": "optional: 1024 (proven) | 512 (untested)", "untested_ok": "optional",
     "wait": "optional: wait for the card instead of refusing"},
    dry=lambda inp, who, ctx: {"status": "dry_run", "would": "draw the test stool (unless a picture is given) and send "
                               "one generate.model job at the proven preset, only if the card and the queue are free",
                               "changes": 0})
def _comfy_test(inp, who, ctx):
    from .. import ops
    pic = Path(str(inp.get("picture") or "")) if inp.get("picture") else \
        test_picture(paths.local() / "run" / "connect_test" / "stool.png")
    req = {"op": "generate.model", "who": who,
           "input": {"picture": str(pic), "name": "connect_test", "kind": "prop", "tier": "named",
                     "size": {"height": 0.45}, "test_only": True, "picture_note": "drawn by Polysmith's Connect page"
                     if not inp.get("picture") else f"given by {who}"}}
    for k in ("preset", "untested_ok", "wait"):
        if inp.get(k) not in (None, ""):
            req["input"][k] = inp[k]
    ans = ops.handle(req)
    if isinstance(ans, dict):
        ans.setdefault("picture", _rel(pic))
    return ans


# ------------------------------------------------------------------------------------------------ bring your own workflow
@op("comfy.workflow_add", "change", "Bring your own ComfyUI workflow for an ability: a workflow exported from ComfyUI in API "
    "format, its input and output nodes titled POLYSMITH_IMAGE, POLYSMITH_OUT_MODEL and so on (docs\\WORKFLOWS.md). It is "
    "checked, copied into local\\workflows\\, and entered as unread until you say what is in it (comfy.workflow_say): an "
    "unread workflow blocks export, as any unread tool does.",
    {"file": "required: the workflow's .json (API format)", "ability": "required: generate.trellis2 | generate.pixal3d | "
     "picture.edit | texture.upscale | rig.person | rig.thing", "name": "optional: a short name (default the file's)",
     "use": "optional: true makes it the one used for the ability once wired (default true)"},
    dry=lambda inp, who, ctx: {"status": "dry_run", "would": f"check {inp.get('file')} and copy it into local\\workflows\\"
                               f"{inp.get('ability')}\\ as unread", "changes": 0})
def _wf_add(inp, who, ctx):
    from ..comfy import byow
    return done(byow.add(Path(str(inp["file"])), str(inp["ability"]), str(inp.get("name") or ""), who,
                         inp.get("use", True) is not False), "comfy.workflow_check against a running ComfyUI, then "
                "comfy.workflow_say with the models and node packs in it")


@op("comfy.workflow_list", "read", "The workflows people have brought, by ability: titles found, models and node packs "
    "named, what they say is in them, their ledger state, and whether one is in use.")
def _wf_list(inp, who, ctx):
    from ..comfy import byow
    return done(byow.listing())


@op("comfy.workflow_check", "read", "A brought workflow against a running ComfyUI's own node list and model lists (nothing "
    "is sent): missing nodes, missing model files, fields that do not fit, and node packs known not to be for commercial "
    "use.", {"ability": "required", "name": "required", "connection": "optional: a connection's name (default the first "
                                                                      "that answers)"})
def _wf_check(inp, who, ctx):
    from ..comfy import byow
    return done(byow.check(str(inp["ability"]), str(inp["name"]), str(inp.get("connection") or "")))


@op("comfy.workflow_say", "change", "Say what is in a brought workflow: the model files and node packs it uses, each with "
    "its licence as you read it at its source. When every one is known and commercial-OK, the workflow's ledger state "
    "becomes ok; anything not commercial-OK keeps it blocked.",
    {"ability": "required", "name": "required",
     "contents": "required: [{\"what\": \"model or node pack\", \"licence\": \"...\", \"read_at\": \"URL\", "
                 "\"commercial_ok\": true|false, \"ledger_key\": \"optional: an existing ledger key instead\"}]"})
def _wf_say(inp, who, ctx):
    from ..comfy import byow
    return done(byow.say(str(inp["ability"]), str(inp["name"]), inp["contents"], who))
