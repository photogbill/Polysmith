"""The gate's Head set (section 9.1 of the plan, H10), run by head.gate.

The engine draws the stills (gate/gate_head.gd, its fixed cameras framed on the head's own points); Polysmith judges the
measurements first, before anyone looks:

  shapes      the 52 ARKit names and the 15 visemes present on the Head mesh, by name, as the engine reads them
  checks      head.shapes' own checks (a blink closes, the jaw opens the lips, no eyeball through a lid, no teeth
              through the lips) carried into the result
  likeness    the landmark error against the portrait: the face's points found again in the engine's own front still,
              laid onto the portrait's by a similarity, the mean distance as a share of the distance between the eyes.
              The first run sets the mark (its value with 15% to spare, never below 0.05); later runs must be under it.

A run whose measurements pass waits for a look (gate.result: pass, or fail with named defects and where).
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from .. import engines, gate, paths, store
from . import landmarks as lmk
from . import template as tm

GATE = paths.root() / "gate"
WIN = sys.platform == "win32"


def points(t: dict, P: np.ndarray, tpl_vid: np.ndarray) -> dict:
    v = lambda k: tpl_vid[lmk.NAMED[k]]
    eyes_c = (P[t["parts"]["eyeball_L"]].mean(0) + P[t["parts"]["eyeball_R"]].mean(0)) / 2
    span = float(np.linalg.norm(P[t["parts"]["eyeball_L"]].mean(0) - P[t["parts"]["eyeball_R"]].mean(0)))
    top = P[v("forehead")] if v("forehead") >= 0 else eyes_c + [0, 0.07, 0]
    chin = P[v("chin")] if v("chin") >= 0 else eyes_c - [0, 0.12, 0]
    mouth = (P[v("lip_upper")] + P[v("lip_lower")]) / 2 if v("lip_upper") >= 0 else (eyes_c + chin) / 2
    face = (top + chin) / 2
    face[2] = eyes_c[2] - 0.2 * span
    return {"eyes": eyes_c.tolist(), "mouth": mouth.tolist(), "face": face.tolist(), "eye_span_m": span,
            "face_height_m": float(np.linalg.norm(top - chin))}


def likeness(still: Path, portrait_pts: np.ndarray) -> dict:
    """The landmark error of the engine's front still against the portrait, as a share of the portrait's eye distance."""
    from PIL import Image
    from .fit import similarity
    img = np.asarray(Image.open(still).convert("RGB"))
    found = lmk.detect(img)
    if found is None:
        return {"found": False}
    use = np.zeros(478, bool)
    use[:468] = True
    use[lmk.LIPS_INNER] = False                            # the lips' inner line moves with the mouth
    A = np.c_[found[use], np.zeros(use.sum())]
    B = np.c_[portrait_pts[use], np.zeros(use.sum())]
    s, R, tv = similarity(A, B)
    Ap = s * A @ R.T + tv
    d = np.linalg.norm(Ap[:, :2] - B[:, :2], axis=1)
    io = lmk.interocular(np.c_[portrait_pts, np.zeros(len(portrait_pts))])
    return {"found": True, "error_mean": round(float(d.mean() / io), 4), "error_p95": round(float(np.percentile(d, 95) / io), 4),
            "points": int(use.sum())}


def run(rec: dict, head_glb: Path, body_glb: Path | None, state: dict, t: dict, tpl_vid, portrait_pts, shape_checks: dict,
        join_res: dict | None, light: str, body_light: str, who: str, say=None) -> dict:
    say = say or (lambda m: None)
    aid = rec["id"]
    S = json.loads((GATE / "head_sets" / "head.json").read_text(encoding="utf-8"))
    lp = gate.light_presets()
    for nm in (light, body_light):
        if nm not in lp:
            raise gate.GateError(f"no light preset {nm!r}; the presets are {', '.join(sorted(lp))} (a game's own go in "
                                 "local\\gate_lights\\<name>.json)")
    store.check_tools(rec, ["godot"])
    P = np.asarray(state["P"], float)
    pts = points(t, P, np.asarray(tpl_vid))
    bpts = None
    if body_glb is not None and join_res:
        s = float(join_res["head_scale"])
        T = np.asarray(join_res["translation_m"], float)
        bpts = {"face": (np.asarray(pts["face"]) * s + T).tolist(), "face_height_m": pts["face_height_m"] * s}
    rid = f"{datetime.now():%Y%m%d-%H%M%S}_head"
    out = paths.ensure(store.folder(aid) / "gate" / rid)
    inp = {"head": head_glb.resolve().as_posix(), "body": body_glb.resolve().as_posix() if body_glb else "",
           "out": out.resolve().as_posix(), "set": S, "light": json.loads(lp[light].read_text(encoding="utf-8")),
           "body_light": json.loads(lp[body_light].read_text(encoding="utf-8")), "points": pts,
           "body_points": bpts or {}}
    (out / "input.json").write_text(json.dumps(inp, indent=1), encoding="utf-8")
    exe = gate.godot_program()
    cmd = [exe, "--path", str(GATE), "--rendering-method", "forward_plus", "--windowed", "--resolution", "320x180",
           "--script", "res://gate_head.gd", "--", "--input", str(out / "input.json")]
    (out / "command.json").write_text(json.dumps({"command": cmd, "started": store.now(), "who": who}, indent=1),
                                      encoding="utf-8")
    say(f"head.gate: {aid} in the engine, the head set, light {light}" + (f", on its body under {body_light}" if body_glb else ""))
    t0 = time.time()
    with open(out / "godot.log", "w", encoding="utf-8", errors="replace") as lf:
        try:
            p = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT, cwd=str(out), env=engines.child_env("godot"),
                               timeout=900, creationflags=(0x00004000 if WIN else 0))
            code = p.returncode
        except subprocess.TimeoutExpired:
            code = -1
    secs = round(time.time() - t0, 1)
    rp = out / "result.json"
    if not rp.is_file():
        tail = "\n".join((out / "godot.log").read_text(encoding="utf-8", errors="replace").splitlines()[-25:])
        raise gate.GateError(f"the engine wrote no result (exit {code}, {secs} s). Its whole output: {out / 'godot.log'}\n{tail}")
    res = json.loads(rp.read_text(encoding="utf-8"))
    if res.get("errors"):
        raise gate.GateError("the engine could not judge it: " + "; ".join(res["errors"]))
    meas = res.get("measure") or {}
    head_shapes = set((meas.get("shapes_by_mesh") or {}).get("Head", []))
    want = set(tm.ARKIT) | {f"viseme_{k}" for k in ("sil", "PP", "FF", "TH", "DD", "kk", "CH", "SS", "nn", "RR", "aa", "E",
                                                     "ih", "oh", "ou")}
    missing = sorted(want - head_shapes - {"viseme_sil"})   # silence moves nothing: it is never stored as a shape
    fails, says = [], []
    if missing:
        fails.append(f"shapes missing on the Head mesh: {', '.join(missing[:12])}" + (" ..." if len(missing) > 12 else ""))
    if shape_checks and not shape_checks.get("all_clean", True):
        bad = [k for k, v in shape_checks.items() if isinstance(v, dict) and not v.get("clean", True)]
        fails.append("shape checks not clean: " + ", ".join(bad))
    lk = {"found": False}
    front = out / "front.png"
    if portrait_pts is not None and front.is_file():
        try:
            lk = likeness(front, np.asarray(portrait_pts, float))
        except Exception as e:  # noqa: BLE001
            lk = {"found": False, "error": str(e)}
    h = rec.get("head") or {}
    mark = h.get("landmark_mark")
    if lk.get("found"):
        if mark is None:
            mark = round(max(0.05, lk["error_mean"] * 1.15), 4)
            says.append(f"first run: the landmark mark is set at {mark} (this run's {lk['error_mean']} with 15% to spare)")
        elif lk["error_mean"] > mark:
            fails.append(f"landmark error {lk['error_mean']} is over the mark {mark}")
    else:
        says.append("the face's points were not found again in the engine's front still: the likeness is not measured")
    cur = store.current_stage(rec)
    state_s = "failed" if fails else "waiting for a look"
    judged = {"run": rid, "set": "head", "light": light, "body_light": body_light if body_glb else None,
              "stage": store.stage_dir(rec, cur).name, "model_sha256": (cur.get("output") or {}).get("sha256"),
              "state": state_s, "measurement_fails": fails, "says": says, "measure": meas,
              "measure_body": res.get("measure_body"), "likeness": lk, "landmark_mark": mark,
              "shape_checks": shape_checks, "stills": [s["file"] for s in res.get("stills") or []],
              "parts_stills": res.get("parts_stills") or [], "materials_loaded": res.get("materials") or [],
              "notes": res.get("notes") or [], "engine": res.get("godot"), "adapter": res.get("adapter"),
              "seconds": secs, "by": who, "at": store.now()}
    (out / "judged.json").write_text(json.dumps(judged, indent=1, default=str), encoding="utf-8")
    rec = store.load(aid)
    if lk.get("found") and rec.get("head", {}).get("landmark_mark") is None:
        rec["head"]["landmark_mark"] = mark
        rec["head"]["landmark_mark_set_by"] = rid
    rec["gate"] = {"state": state_s, "run": rid, "set": "head", "light": light, "stage": judged["stage"],
                   "model_sha256": judged["model_sha256"], "measurement_fails": fails, "at": judged["at"]}
    rec.setdefault("gate_runs", []).append({k: judged[k] for k in ("run", "set", "light", "stage", "state", "at", "by")})
    store.save(rec)
    return judged
