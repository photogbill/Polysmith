"""The gate (section 9.1 of the plan): the game engine judges a model.

    gate.run     a headless-style run of the engine on the project in gate\\ (gate_run.gd): the set's stills under a named
                 light preset, and the engine's own measurements. Measurements are judged here first; a failed one fails
                 the run and no look can overrule it. A run whose measurements pass waits for a look.
    gate.result  the look's answer: pass, or fail with named defects from the fixed list and where each is. A pass is
                 refused while a measurement fails or a defect is named. Two versions compared: the question is put twice
                 with the order swapped, and the answer counts only if both agree.

Sets live in gate\\sets\\<name>.json and light presets in gate\\lights\\<name>.json (a game's own presets in
local\\gate_lights\\<name>.json). Each run is kept: work\\<id>\\gate\\<stamp>_<set>\\ (input.json, godot.log, result.json,
the stills, judged.json). The engine runs with its user folders under local\\home\\godot (engines.child_env).
The engine needs a window to draw in, so a small window shows for the few seconds a run takes.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from . import blender, engines, log, paths, settings, store
from .geom import measure as measuremod

GATE = paths.ROOT / "gate"
DEFECTS = ("hole", "floating piece", "melted detail", "painted-in light", "visible seam", "stretched texture",
           "wrong size", "parts crossing", "flat face", "dead eyes", "scalp showing")
FIGURE_SOURCE = ("templates", "makehuman", "files", "makehuman_system_assets", "proxymeshes", "male_generic", "male_generic.obj")
WIN = sys.platform == "win32"


class GateError(store.StoreError):
    pass


def sets() -> list[str]:
    return sorted(p.stem for p in (GATE / "sets").glob("*.json"))


def light_presets() -> dict[str, Path]:
    out = {p.stem: p for p in (GATE / "lights").glob("*.json")}
    extra = paths.local() / "gate_lights"
    if extra.is_dir():
        out.update({p.stem: p for p in extra.glob("*.json")})
    return out


KIT = paths.ROOT / "polysmith" / "export_kits" / "godot"
SHARED_PRESETS = KIT / "polysmith_look_presets.json"


def light_preset(name: str) -> dict:
    """Build R, R0.3: a light preset by name, as a dictionary: the shared scene's one file first (the kit's
    polysmith_look_presets.json, which every set drawing through the shared scene uses), then a game's own
    (local/gate_lights/<name>.json), then the gate's older files (gate/lights/<name>.json, until every set has moved)."""
    try:
        P = json.loads(SHARED_PRESETS.read_text(encoding="utf-8")).get("presets", {})
    except Exception:  # noqa: BLE001
        P = {}
    if name in P:
        return dict(P[name], name=name)
    lp = light_presets()
    if name in lp:
        return dict(json.loads(lp[name].read_text(encoding="utf-8")), name=name)
    raise GateError(f"no light preset {name!r}; the shared ones are {', '.join(sorted(P))}, the others "
                    f"{', '.join(sorted(lp))}")


def godot_program(s: dict | None = None) -> str:
    s = s or settings.load()
    p = s.get("godot") or ""
    if p and engines._is_file(p):
        return p
    g = engines.find_godot(s)
    if not g.get("found"):
        raise GateError("the game engine (Godot 4.4 or later) was not found. " + (g.get("fix") or ""))
    return g["path"]


def figure(who: str = "", say=None) -> Path | None:
    """The 1.8 m scale figure, made once from the MakeHuman system assets (CC0) by Blender; None when the template is not
    fetched yet."""
    out = paths.ensure(paths.local() / "gate") / "scale_figure_1_80m.glb"
    if out.is_file():
        return out
    src = paths.root().joinpath(*FIGURE_SOURCE)
    if not src.is_file():
        return None
    run_dir = paths.ensure(paths.local() / "gate" / f"_figure_{datetime.now():%Y%m%d-%H%M%S}")
    blender.run("gate_figure.py", ["--in", str(src), "--to", str(out), "--height", "1.8"], run_dir, name="gate_figure",
                who=who, minutes=10, say=say)
    return out if out.is_file() else None


def judge(meas: dict, rec: dict, numbers: dict | None) -> dict:
    """The measurements, judged. Returns {"fails": [...], "says": [...], "lines": [...]}."""
    fails, says, lines = [], [], []
    size = meas.get("size_m") or {}
    lines.append(f"Size in the engine: {size.get('width', 0):.3f} m wide, {size.get('height', 0):.3f} m high, "
                 f"{size.get('depth', 0):.3f} m deep; {meas.get('triangles_lod0', 0):,} triangles in {meas.get('surfaces')} "
                 f"surface(s); {meas.get('draw_calls')} draw call(s); about "
                 f"{(meas.get('texture_bytes_uncompressed') or 0) / 1048576:.1f} MB of texture uncompressed "
                 f"({(meas.get('texture_memory_bytes_engine') or 0) / 1048576:.1f} MB as the engine counts it).")
    asked = rec.get("size_m") or {}
    if asked:
        k = next(k for k in ("height", "width", "depth") if k in asked)
        got = float(size.get(k) or 0)
        off = abs(got / asked[k] - 1) if asked[k] else 1
        if off > 0.10:
            fails.append("wrong size")
            lines.append(f"Real size: asked {asked[k]:g} m {k}, the engine shows {got:.3f} m - a fail.")
        else:
            lines.append(f"Real size: {k} {got:.3f} m in the engine, asked {asked[k]:g} m - passes.")
    else:
        says.append("no real size in the record, so the size could not be checked")
    if rec.get("kind") != "person" and abs(float(meas.get("floor_y_m") or 0)) > 0.01:
        fails.append("off the floor")
        lines.append(f"Floor: it stands at y = {meas.get('floor_y_m'):.3f} m in the engine - a fail.")
    if numbers:
        ms = numbers.get("size_m") or {}
        for k in ("width", "height", "depth"):
            a, b = float(ms.get(k) or 0), float(size.get(k) or 0)
            if a > 0 and abs(b / a - 1) > 0.02:
                says.append(f"the engine's {k} ({b:.3f} m) differs from the file's ({a:.3f} m) by more than 2%")
        if numbers.get("triangles") and meas.get("triangles_lod0") and \
                abs(int(meas["triangles_lod0"]) - int(numbers["triangles"])) > 0.02 * int(numbers["triangles"]):
            says.append(f"the engine has {meas['triangles_lod0']:,} triangles, the file {numbers['triangles']:,}")
    budget = measuremod.DEFAULTS["triangle_budget"].get(rec.get("tier") or "")
    if budget and rec.get("kind") != "person" and int(meas.get("triangles_lod0") or 0) > budget:
        says.append(f"{meas['triangles_lod0']:,} triangles is over the {rec['tier']} tier's starting budget of {budget:,} "
                    "(a starting value, to be tuned here)")
    return {"fails": fails, "says": says, "lines": lines}


def run(aid: str, set_name: str = "thing", light: str = "neutral_studio", stage=None, who: str = "", say=None) -> dict:
    say = say or (lambda m: None)
    rec = store.load(aid)
    st = store.find_stage(rec, stage)
    model = store.model_of(rec, st["n"])
    if set_name not in sets():
        raise GateError(f"no test set {set_name!r}; the sets are {', '.join(sets())} (the Head, Hands, Body and Hair sets "
                        "are drawn by head.gate, hands.gate, body.gate and hair.gate; gate.run hands them over)")
    lp = light_presets()
    if light not in lp:
        raise GateError(f"no light preset {light!r}; the presets are {', '.join(sorted(lp))}")
    store.check_tools(rec, ["godot"])
    S = json.loads((GATE / "sets" / f"{set_name}.json").read_text(encoding="utf-8"))
    L = json.loads(lp[light].read_text(encoding="utf-8"))
    fig = None
    try:
        fig = figure(who, say)
    except Exception as e:  # noqa: BLE001 - the stills still come, without the figure, and it is said
        say(f"gate: the scale figure could not be made ({e})")
    rid = f"{log.local_now():%Y%m%d-%H%M%S}_{set_name}"   # R0.1: local time, whichever shell
    out = paths.ensure(store.folder(aid) / "gate" / rid)
    inp = {"model": model.resolve().as_posix(), "figure": fig.resolve().as_posix() if fig else "",
           "out": out.resolve().as_posix(), "set": S, "light": L}
    try:                                                   # the object lane's levels and collision (ops_things.py)
        from .ops_things import extras_of
        ex = extras_of(store.stage_dir(rec, st))
        if ex.get("lods"):
            inp["lods"] = [p.resolve().as_posix() for p in ex["lods"]]
        if ex.get("collision"):
            inp["collision"] = ex["collision"].resolve().as_posix()
    except Exception as e:  # noqa: BLE001 - the run goes on without them, and says so
        say(f"gate: levels and collision not read ({e})")
    (out / "input.json").write_text(json.dumps(inp, indent=1), encoding="utf-8")
    exe = godot_program()
    cmd = [exe, "--path", str(GATE), "--rendering-method", "forward_plus", "--windowed", "--resolution", "320x180",
           "--script", "res://gate_run.gd", "--", "--input", str(out / "input.json")]
    (out / "command.json").write_text(json.dumps({"command": cmd, "started": store.now(), "who": who}, indent=1),
                                      encoding="utf-8")
    say(f"gate: {aid} ({store.stage_dir(rec, st).name}) in the engine, set {set_name}, light {light}")
    t0 = time.time()
    with open(out / "godot.log", "w", encoding="utf-8", errors="replace") as lf:
        try:
            p = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT, cwd=str(out), env=engines.child_env("godot"),
                               timeout=600, creationflags=(0x00004000 if WIN else 0))
            code = p.returncode
        except subprocess.TimeoutExpired:
            code = -1
    secs = round(time.time() - t0, 1)
    res_p = out / "result.json"
    if not res_p.is_file():
        tail = "\n".join((out / "godot.log").read_text(encoding="utf-8", errors="replace").splitlines()[-25:])
        raise GateError(f"the engine wrote no result (exit {code}, {secs} s). Its whole output: {out / 'godot.log'}\n{tail}")
    res = json.loads(res_p.read_text(encoding="utf-8"))
    if res.get("errors") or not res.get("measure"):
        raise GateError(f"the engine could not judge it: {'; '.join(res.get('errors') or ['no measurements'])} "
                        f"(output: {out / 'godot.log'})")
    numbers = None
    try:
        numbers = measuremod.run(model, rec)["numbers"]
    except Exception:  # noqa: BLE001
        pass
    j = judge(res["measure"], rec, numbers)
    state = "failed" if j["fails"] else "waiting for a look"
    judged = {"run": rid, "set": set_name, "light": light, "stage": store.stage_dir(rec, st).name,
              "model_sha256": store.sha256(model), "state": state, "measurement_fails": j["fails"], "says": j["says"],
              "lines": j["lines"], "measure": res["measure"], "stills": [s["file"] for s in res.get("stills") or []],
              "notes": res.get("notes") or [], "engine": res.get("godot"), "adapter": res.get("adapter"), "seconds": secs,
              "by": who, "at": store.now(), "figure": bool(fig)}
    (out / "judged.json").write_text(json.dumps(judged, indent=1), encoding="utf-8")
    rec = store.load(aid)
    rec["gate"] = {"state": state, "run": rid, "set": set_name, "light": light, "stage": judged["stage"],
                   "model_sha256": judged["model_sha256"], "measurement_fails": j["fails"], "at": judged["at"]}
    rec.setdefault("gate_runs", []).append({k: judged[k] for k in ("run", "set", "light", "stage", "state", "at", "by")})
    store.save(rec)
    return judged


def latest(aid: str) -> dict | None:
    rec = store.load(aid)
    g = rec.get("gate") or {}
    if not g.get("run"):
        return None
    p = store.folder(aid) / "gate" / g["run"] / "judged.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def result(aid: str, verdict: str, who: str, defects: list | None = None, run_id: str = "", note: str = "",
           compare: dict | None = None) -> dict:
    """The look's answer for a gate run (the latest by default)."""
    rec = store.load(aid)
    g = rec.get("gate") or {}
    rid = run_id or g.get("run")
    if not rid:
        raise GateError(f"{aid} has not been through the gate; gate.run first")
    jp = store.folder(aid) / "gate" / rid / "judged.json"
    if not jp.is_file():
        raise GateError(f"no gate run {rid!r} for {aid}")
    judged = json.loads(jp.read_text(encoding="utf-8"))
    verdict = str(verdict or "").lower()
    if verdict not in ("pass", "fail"):
        raise GateError("verdict is pass or fail")
    defects = list(defects or [])
    clean = []
    for d in defects:
        d = {"name": d} if isinstance(d, str) else dict(d)
        nm = str(d.get("name") or "").lower()
        if nm not in DEFECTS:
            raise GateError(f"defect {nm!r} is not on the list: {', '.join(DEFECTS)}")
        where = d.get("where")
        if not where:
            raise GateError(f"say where the {nm} is: where = {{\"still\": \"turn_045\", \"point\": [x, y]}} or "
                            "{\"mark\": \"<a mark's name>\"}")
        clean.append({"name": nm, "where": where, "note": str(d.get("note") or "")})
    if verdict == "pass" and judged.get("measurement_fails"):
        raise GateError("a look never overrules a failed measurement: " + ", ".join(judged["measurement_fails"]))
    if verdict == "pass" and clean:
        raise GateError("a pass names no defects; give verdict fail with them")
    if verdict == "fail" and not clean:
        raise GateError("a fail says what and where: give defects from the list, each with where")
    cur = store.current_stage(rec)
    if g.get("run") == rid and judged.get("model_sha256") != (cur or {}).get("output", {}).get("sha256"):
        raise GateError("the model has changed since this gate run; run the gate again")
    cmp_out = None
    if compare:
        a, b = str(compare.get("a") or ""), str(compare.get("b") or "")
        x, y = str(compare.get("answer_ab") or "").lower(), str(compare.get("answer_ba") or "").lower()
        if not (a and b and x and y):
            raise GateError("compare: {\"a\": run, \"b\": run, \"answer_ab\": a|b|same (shown a first), "
                            "\"answer_ba\": a|b|same (shown b first)}; each answer names the better run")
        cmp_out = {"a": a, "b": b, "answer_ab": x, "answer_ba": y, "counts": x == y,
                   "better": x if x == y else None, "by": who, "at": store.now()}
    entry = {"run": rid, "verdict": verdict, "defects": clean, "by": who, "at": store.now(), "note": note,
             "stage": judged.get("stage")}
    if cmp_out:
        entry["compare"] = cmp_out
    judged.setdefault("looks", []).append(entry)
    judged["state"] = "passed" if verdict == "pass" else "failed"
    jp.write_text(json.dumps(judged, indent=1), encoding="utf-8")
    if g.get("run") == rid:
        rec["gate"] = {**g, "state": judged["state"], "look": entry}
    rec.setdefault("gate_looks", []).append(entry)
    store.save(rec)
    back = {"hole": "mesh.mend", "floating piece": "mesh.mend", "melted detail": "generate.model or mesh.bake",
            "painted-in light": "mesh.delight", "visible seam": "mesh.uv", "stretched texture": "mesh.uv",
            "wrong size": "mesh.tidy", "parts crossing": "body.weights", "flat face": "head.fit", "dead eyes": "head.eyes",
            "scalp showing": "hair.shell"}
    return {"asset": aid, "run": rid, "state": judged["state"], "look": entry,
            "go_back_to": sorted({back[d["name"]] for d in clean}) if clean else [],
            "comparison_counts": cmp_out["counts"] if cmp_out else None}
