"""Finding ComfyUIs and reading what each can do (comfy.find, comfy.check, comfy.models).

Only reads: /system_stats, /object_info and /models/<folder>. Nothing is sent to a queue here, and a ComfyUI that
another program manages is never started or stopped.
"""
from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor

from .. import settings as settings_mod
from . import abilities as ab
from . import template as tpl
from .api import Comfy, check_against


def probe(conn: dict, timeout: float = 3.0) -> dict:
    """Does it answer, and with what: version, Python, graphics card, memory."""
    c = Comfy(conn)
    t0 = time.time()
    out = {"name": c.name, "url": c.url, "up": False, "default": bool(conn.get("default")),
           "managed_elsewhere": bool(conn.get("managed_elsewhere"))}
    try:
        s = c.system_stats(timeout=timeout)
    except Exception as e:  # noqa: BLE001
        out["error"] = f"{type(e).__name__}: {e}"
        return out
    sysd = s.get("system") or {}
    dev = (s.get("devices") or [{}])[0]
    out.update({
        "up": True, "answer_seconds": round(time.time() - t0, 2),
        "version": sysd.get("comfyui_version"), "python": (sysd.get("python_version") or "").split(" ")[0],
        "os": sysd.get("os"), "ram_gb": round((sysd.get("ram_total") or 0) / 2**30, 1),
        "gpu": dev.get("name"), "vram_gb": round((dev.get("vram_total") or 0) / 2**30, 1),
        "vram_free_gb": round((dev.get("vram_free") or 0) / 2**30, 1),
    })
    return out


def find(s: dict, timeout: float | None = None) -> list[dict]:
    """Every connection in the settings plus the two default addresses, asked at once."""
    conns = settings_mod.all_connections(s)
    t = timeout or float((s.get("comfy") or {}).get("find_timeout", 3.0))
    with ThreadPoolExecutor(max_workers=max(1, len(conns))) as ex:
        found = list(ex.map(lambda c: probe(c, t), conns))
    for f, c in zip(found, conns):
        f["conn"] = c
    return found


def facts(conn: dict, probe_result: dict) -> dict:
    """What abilities are checked against: node types and the model folders that matter."""
    if not probe_result.get("up"):
        return {"up": False}
    c = Comfy(conn)
    info = c.object_info()
    folders_wanted = set()
    for name in ab.ABILITIES:
        if ab.ABILITIES[name].get("from_workflow"):
            for m in ab.generation_needs(name)["models"]:
                folders_wanted.add(m["folder"])
        am = ab.ABILITIES[name].get("any_model")
        if am:
            folders_wanted.add(am["folder"])
    models = {f: c.models(f) for f in sorted(folders_wanted)}
    return {"up": True, "version": probe_result.get("version"), "vram_gb": probe_result.get("vram_gb") or 0,
            "node_types": set(info), "models": models, "_object_info": info}


def check_all(s: dict, found: list[dict] | None = None, pretend_missing: set[str] | None = None,
              keep_in=None) -> dict:
    """{'found': [...], 'abilities': {conn: {ability: result}}, 'routes': {...}, 'stages_off': [...],
    'workflow_fit': {conn: {ability: [problems]}}}"""
    found = found if found is not None else find(s)
    template = tpl.load()
    results: dict = {}
    fit: dict = {}
    for f in found:
        if not f.get("up"):
            continue
        try:
            fx = facts(f["conn"], f)
        except Exception as e:  # noqa: BLE001
            f["error"] = f"it answered, but its node list or model lists could not be read: {e}"
            continue
        f["models_seen"] = {k: len(v) for k, v in fx["models"].items()}
        if keep_in is not None:
            import re as _re
            slug = _re.sub(r"[^A-Za-z0-9]+", "_", f["url"]).strip("_")
            (keep_in / f"object_info_{slug}.json").write_text(json.dumps(fx["_object_info"]), encoding="utf-8")
            (keep_in / f"models_{slug}.json").write_text(json.dumps(fx["models"], indent=1), encoding="utf-8")
        results[f["name"]] = {a: ab.check(a, fx, template, pretend_missing) for a in ab.ABILITIES}
        fit[f["name"]] = {}
        for a in ("generate.trellis2", "generate.pixal3d"):
            fit[f["name"]][a] = workflow_fit(a, fx["_object_info"], template)
    routes = ab.route(results)
    return {"found": found, "abilities": results, "routes": routes, "stages_off": ab.stages_off(routes),
            "workflow_fit": fit}


def workflow_fit(ability: str, info: dict, template: dict | None = None) -> list[str]:
    """Build the shipped request for the ability against this ComfyUI's own node list (nothing is sent) and say what
    does not fit. [] means the request would be accepted as far as the node list can tell."""
    template = template or tpl.load()
    fmap = tpl.load_map(ability)
    try:
        prompt = tpl.build_prompt(template, info, fmap, "polysmith_check.png", 1024, 200000, 2048, "polysmith/check")
    except Exception as e:  # noqa: BLE001
        return [f"the request could not be built: {type(e).__name__}: {e}"]
    image_node = str(fmap["fields"]["image"]["node"])
    return [p for p in check_against(prompt, info) if not p.startswith(f"node {image_node} (LoadImage): image =")]


def models_list(s: dict) -> list[dict]:
    """comfy.models: every file each generation ability needs, its folder and where it is published."""
    out = []
    for a in ab.ABILITIES:
        if ab.ABILITIES[a].get("from_workflow"):
            for m in ab.generation_needs(a)["models"]:
                out.append({"ability": a, **m})
    return out


def summary_json(r: dict) -> str:
    def clean(o):
        if isinstance(o, set):
            return sorted(o)
        raise TypeError
    slim = dict(r)
    slim["found"] = [{k: v for k, v in f.items() if k != "conn"} for f in r["found"]]
    return json.dumps(slim, indent=1, default=clean)
