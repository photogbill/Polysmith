"""D7: the Performance set, run by perform.gate. The engine draws (gate/gate_perform.gd, its fixed camera framed on the
face); Polysmith measures first (the performance stage's own measures: every word's mouth shape within 40 ms, no
weight jumping over 0.5 a frame, the mouth shut on the shut consonants, the eyes blinking), then two engine runs: the
stills at the marked times (the word sung there written under each afterwards), then the film with its sound by the
engine's own movie writer (`film.avi`, Motion JPEG and PCM sound, which any player opens).
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from .. import engines, gate, log, paths, store

GATE = paths.root() / "gate"
KIT = paths.root() / "polysmith" / "export_kits" / "godot"
WIN = sys.platform == "win32"


def face_points(glb: Path) -> dict:
    """The face's middle and height from the eyes in the file (each eye mesh's middle, a face 2.3 eye-spans tall)."""
    from ..geom.meshio import Glb
    from ..head.eyes_match import _prims
    g = Glb.load(glb)
    pr = _prims(g)
    c = {}
    for s in ("Eye_L", "Eye_R"):
        if s in pr:
            c[s] = np.concatenate([q[0] for q in pr[s]]).mean(0)
    if len(c) == 2:
        mid = (c["Eye_L"] + c["Eye_R"]) / 2
        span = float(np.linalg.norm(c["Eye_L"] - c["Eye_R"]))
        return {"face": (mid - [0, 0.45 * span, 0]).tolist(), "face_height_m": 2.3 * span}
    lo, hi = g.bounds()
    return {"face": [(lo[0] + hi[0]) / 2, hi[1] - 0.12 * (hi[1] - lo[1]), (lo[2] + hi[2]) / 2],
            "face_height_m": 0.25 * (hi[1] - lo[1])}


def _godot(cmd: list, out: Path, log_name: str, timeout: int) -> int:
    with open(out / log_name, "w", encoding="utf-8", errors="replace") as lf:
        try:
            p = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT, cwd=str(out), env=engines.child_env("godot"),
                               timeout=timeout, creationflags=(0x00004000 if WIN else 0))
            return p.returncode
        except subprocess.TimeoutExpired:
            return -1


def label(still: Path, text: str) -> None:
    """The word sung at that moment, written under the still."""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.open(still).convert("RGB")
    W, H = im.size
    band = max(40, H // 14)
    out = Image.new("RGB", (W, H + band), (20, 20, 20))
    out.paste(im, (0, 0))
    d = ImageDraw.Draw(out)
    try:
        font = ImageFont.truetype("arial.ttf", int(band * 0.6))
    except OSError:
        font = ImageFont.load_default()
    d.text((20, H + band * 0.15), text, fill=(255, 230, 120), font=font)
    out.save(still)


def _upm(model: Path) -> float:
    try:
        from ..look.texels import units_per_metre
        return units_per_metre(model)
    except Exception:  # noqa: BLE001
        return 1.0


def run(rec: dict, st: dict, light: str, who: str, film: bool = True, say=None) -> dict:
    say = say or (lambda m: None)
    aid = rec["id"]
    d = store.stage_dir(rec, st)
    S = json.loads((GATE / "perform_sets" / "perform.json").read_text(encoding="utf-8"))
    light = light or S.get("light", "neutral_studio")
    L = gate.light_preset(light)          # R0.3: the shared scene's presets first, then a game's own
    store.check_tools(rec, ["godot"])
    meas = json.loads((d / "measures.json").read_text(encoding="utf-8")) if (d / "measures.json").is_file() else {}
    track = json.loads((d / "perform.json").read_text(encoding="utf-8"))
    marks = track.get("marks") or [{"name": "middle", "t": track["frames"] / track["fps"] / 2, "word": ""}]
    fails = list((meas.get("measures") or {}).get("fails") or [])
    rid = f"{log.local_now():%Y%m%d-%H%M%S}_perform"
    out = paths.ensure(store.folder(aid) / "gate" / rid)
    model = d / "model.glb"
    inp = {"model": model.resolve().as_posix(), "animation": track.get("name", ""),
           "sound": (d / "line.wav").resolve().as_posix() if (d / "line.wav").is_file() else "",
           "track": (d / "perform.json").resolve().as_posix(), "out": out.resolve().as_posix(), "set": S,
           "light": L, "points": face_points(model), "marks": marks, "units_per_metre": _upm(model),
           "duration": track["frames"] / track["fps"], "film_fps": int(S.get("film_fps", 30)),
           "kit": KIT.resolve().as_posix() if (KIT / "polysmith_player.gd").is_file() else ""}
    (out / "input.json").write_text(json.dumps(inp, indent=1), encoding="utf-8")
    exe = gate.godot_program()
    base = [exe, "--path", str(GATE), "--rendering-method", "forward_plus", "--windowed"]
    cmd = base + ["--resolution", "320x180", "--script", "res://gate_perform.gd", "--", "--input", str(out / "input.json")]
    (out / "command.json").write_text(json.dumps({"command": cmd, "started": store.now(), "who": who}, indent=1),
                                      encoding="utf-8")
    say(f"perform.gate: {aid}, {len(marks)} marked stills under {light}")
    t0 = time.time()
    code = _godot(cmd, out, "godot.log", 900)
    rp = out / "result.json"
    if not rp.is_file():
        raise gate.GateError(f"the engine wrote no result (exit {code}). Its output: {out / 'godot.log'}")
    res = json.loads(rp.read_text(encoding="utf-8"))
    if res.get("errors"):
        raise gate.GateError("the engine could not play it: " + "; ".join(res["errors"]))
    # build R, R0.2 and the mouth: judged on the stills as the engine drew them, before the word is written under them
    from ..look import picture
    from . import look_perform
    try:
        pic = picture.judge_run(out)
        fails += pic["fails"]
    except Exception as e:  # noqa: BLE001
        pic = {"error": str(e)}
        fails.append(f"R0.2 could not judge the stills: {e}")
    try:
        mj = look_perform.judge({s["name"][5:]: Path(s["file"]) for s in res.get("stills") or []
                                 if str(s.get("name", "")).startswith("mark_")})
        fails += mj["fails"]
        res.setdefault("notes", []).extend(mj["says"])
    except Exception as e:  # noqa: BLE001
        mj = {"error": str(e)}
        fails.append(f"the mouth could not be judged: {e}")
    for s in res.get("stills") or []:
        if not str(s.get("name", "")).startswith("mark_"):
            continue
        try:
            label(Path(s["file"]), f"{s['name'][5:]}  t = {s['t']:.2f} s   {s.get('word') or ''}")
        except Exception as e:  # noqa: BLE001
            res.setdefault("notes", []).append(f"no word written under {s['name']}: {e}")
    film_file, film_note = None, "not asked"
    if film:
        fs = S.get("film_size", [1280, 720])
        cmd2 = base + ["--resolution", f"{fs[0]}x{fs[1]}", "--write-movie", str(out / "film.avi"), "--fixed-fps",
                       str(int(S.get("film_fps", 30))), "--script", "res://gate_perform.gd", "--", "--input",
                       str(out / "input.json"), "--film"]
        say("perform.gate: the film, by the engine's movie writer")
        c2 = _godot(cmd2, out, "godot_film.log", 1800)
        if (out / "film.avi").is_file():
            film_file, film_note = (out / "film.avi").as_posix(), f"written ({(out / 'film.avi').stat().st_size // 1024} KB)"
        else:
            film_note = f"no film written (exit {c2}); its log: godot_film.log"
            fails.append("performance: the engine wrote no film")
    state_s = "failed" if fails else "waiting for a look"
    judged = {"run": rid, "set": "perform", "light": light, "stage": d.name, "state": state_s,
              "measurement_fails": fails, "measures": meas.get("measures"), "marks": marks,
              "picture": {k: pic.get(k) for k in ("rows", "card", "error") if k in pic},
              "mouth": mj.get("rows", mj),
              "stills": [s["file"] for s in res.get("stills") or []], "film": film_file, "film_note": film_note,
              "notes": res.get("notes") or [], "engine": res.get("godot"), "seconds": round(time.time() - t0, 1),
              "by": who, "at": store.now()}
    (out / "judged.json").write_text(json.dumps(judged, indent=1, default=str), encoding="utf-8")
    rec = store.load(aid)
    rec.setdefault("gate_runs", []).append({k: judged[k] for k in ("run", "set", "light", "stage", "state", "at", "by")})
    store.save(rec)
    return judged
