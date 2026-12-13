"""The gate's Skin set (K7), run by skin.gate.

The engine draws the stills (gate/gate_skin.gd, built on the Head set's script, with the skin material given
subsurface scattering in skin mode, light through thin parts and occlusion from skin.base's pictures). Polysmith
measures first, on the pictures and the file the engine is given (polysmith/skin/measure.py): bands across the cheeks
and the neck, shine left in the colour, the share of real texture, the tone across face, neck and hands; and, from the
engine's own front still, the likeness against the head's mark (it must not move). The portrait goes beside each still
in compare\\. A run whose measurements pass waits for a look (gate.result).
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
WIN = sys.platform == "win32"


def head_points(t, P, tpl_vid) -> dict:
    """The Head set's points, and the skin's own: a cheek, the forehead, the nose, each ear, the front of the neck."""
    from ..head import fit as hf, gate_head as gh, landmarks as lmk
    from . import measure as M
    pts = gh.points(t, P, tpl_vid)
    v = np.asarray(tpl_vid)
    def at(k):
        return P[v[k]].tolist() if v[k] >= 0 else None
    for name, k in (("cheek_L", 280), ("cheek_R", 50), ("forehead", 151), ("nose", 4)):
        q = at(k)
        if q is not None:
            pts[name] = q
    tp = lmk.template_points(t)
    masks = hf.template_masks(t, np.asarray(tp["points"], float), v)
    ears = np.nonzero(masks["ears"])[0]
    if len(ears):
        cx = float(np.median(P[t["skin"], 0]))
        for side, sel in (("ear_L", P[ears, 0] > cx), ("ear_R", P[ears, 0] < cx)):
            if sel.any():
                pts[side] = P[ears[sel]].mean(0).tolist()
    nv = M.neck_vertex(t, v)
    if nv is not None:
        pts["neck_front"] = P[nv].tolist()
    return pts


def body_points(joined_glb: Path, join: dict, head_pts: dict) -> dict:
    """Points on the joined figure: the face (between the eyes, a little down and forward), the neck at the collar,
    the back of each hand (and the middle of each whole hand, `hand_L_back`); from the join's own record and the figure's skeleton."""
    from ..geom.meshio import Glb
    g = Glb.load(joined_glb)
    world = g.world_matrices()
    names = {i: (n.get("name") or "").lower() for i, n in enumerate(g.j.get("nodes", []))}

    def joint(*ends):
        for i, nm in names.items():
            if any(nm.endswith(e) for e in ends):
                return world[i][:3, 3]
        return None
    ec = join.get("eye_centres") or {}
    scale = 1.0
    if "L" in ec and "R" in ec and head_pts.get("eye_span_m"):
        # the head's own frame against the figure's: the eyes' span there over the span in the head's file
        scale = float(np.linalg.norm(np.asarray(ec["L"]) - np.asarray(ec["R"]))) / float(head_pts["eye_span_m"])
    out = {"face_height_m": float(head_pts["face_height_m"]) * scale, "head_scale": round(scale, 4)}
    if "L" in ec and "R" in ec:
        e = (np.asarray(ec["L"]) + np.asarray(ec["R"])) / 2
        out["face"] = (e + [0, -0.03, 0.01]).tolist()
    nk = joint("neck")
    if nk is not None and join.get("collar_y") is not None:
        out["neck"] = [float(nk[0]), float(join["collar_y"]) + 0.03, float(nk[2]) + 0.02]
    for side, a, b in (("hand_L", "lefthand", "lefthandmiddle1"), ("hand_R", "righthand", "righthandmiddle1")):
        ja, jb = joint(a), joint(b)
        if ja is not None:
            out[side] = (ja if jb is None else (ja + jb) / 2).tolist()
            # build R, R2: the middle of the whole hand (wrist to the middle finger's last joint) for the hand beside
            # the face, so the still is the hand and not half sleeve and half empty
            tip = joint(a + "middle3") if joint(a + "middle3") is not None else joint(a + "middle2")
            out[side + "_back"] = ((ja + tip) / 2 if tip is not None else (ja if jb is None else (ja + jb) / 2)).tolist()
    return out


def compare(out: Path, stills: list, S: dict, portrait: Path | None, pp, pts: dict) -> list:
    """The portrait beside each still: a crop round the same point of the face, at the same span (face heights, by
    the portrait's own), for the stills looking at the face; a whole-face thumbnail beside the rest."""
    from PIL import Image
    if portrait is None or pp is None or not Path(portrait).is_file():
        return []
    pic = Image.open(portrait).convert("RGB")
    pp = np.asarray(pp, float)
    face_px = float(np.linalg.norm(pp[10] - pp[152]))
    fh = float(pts.get("face_height_m") or 0.2)
    at = {"face": (pp[10] + pp[152]) / 2, "cheek_L": pp[280], "cheek_R": pp[50], "forehead": pp[151], "nose": pp[4]}
    specs = {v["name"]: v for v in S.get("closeups", [])}
    made = []
    paths.ensure(out / "compare")
    for st in stills:
        f = Path(st["file"])
        if not f.is_file():
            continue
        eng = Image.open(f).convert("RGB")
        spec = specs.get(st.get("name"), {})
        c = at.get(spec.get("on", ""))
        if c is not None and abs(float(spec.get("azimuth_deg", 90))) <= 35:
            span_m = float(spec["span_m"]) if "span_m" in spec else float(spec.get("span", 1.3)) * fh
            hgt = span_m / fh * face_px
            wid = hgt * eng.size[0] / eng.size[1]
            crop = pic.crop((int(c[0] - wid / 2), int(c[1] - hgt / 2), int(c[0] + wid / 2), int(c[1] + hgt / 2))).resize(eng.size)
        else:
            c = at["face"]
            crop = pic.crop((int(c[0] - 0.9 * face_px), int(c[1] - 0.9 * face_px), int(c[0] + 0.9 * face_px),
                             int(c[1] + 0.9 * face_px)))
            crop.thumbnail(eng.size)
            pad = Image.new("RGB", eng.size, (40, 40, 44))
            pad.paste(crop, ((eng.size[0] - crop.width) // 2, (eng.size[1] - crop.height) // 2))
            crop = pad
        sheet = Image.new("RGB", (eng.size[0] * 2, eng.size[1]))
        sheet.paste(crop, (0, 0))
        sheet.paste(eng, (eng.size[0], 0))
        p = out / "compare" / f"{st['name']}.png"
        sheet.thumbnail((1920, 1080))
        sheet.save(p)
        made.append(str(p))
    return made


def judge(numbers: dict, figure: dict, limits: dict) -> tuple[list, list]:
    fails, says = [], []
    bands = numbers.get("bands_per_100") or {}
    worst = max(bands.values()) if bands else None
    if worst is not None and worst > limits["bands_per_100"]:
        fails.append(f"bands: {worst} per 100 texels on a line across " +
                     ", ".join(k for k, v in bands.items() if v > limits["bands_per_100"]) +
                     f" (limit {limits['bands_per_100']})")
    sl = (numbers.get("shine_left") or {}).get("share")
    if sl is not None and sl > limits["shine_left"]:
        fails.append(f"shine left in the colour: {sl} of the portrait's skin (limit {limits['shine_left']})")
    rt = numbers.get("real_texture") or {}
    if rt.get("share") is not None and rt["share"] < limits["real_texture_share"]:
        fails.append(f"real texture: {rt['share']} of the skin (at least {limits['real_texture_share']})")
    if rt.get("fine_texture_vs_base") is not None and rt["fine_texture_vs_base"] < limits["fine_texture_vs_base_min"]:
        says.append(f"the skin holds {rt['fine_texture_vs_base']} of the base sheet's fine texture: softer than skin")
    tone = numbers.get("tone") or {}
    if tone.get("face_neck_delta_e") is not None and tone["face_neck_delta_e"] > limits["face_neck_delta_e"]:
        fails.append(f"face and neck differ in tone by {tone['face_neck_delta_e']} (limit {limits['face_neck_delta_e']})")
    from . import common as C
    for side in ("hand_left", "hand_right"):
        if figure.get(side) and tone.get("face"):
            de = round(C.delta_e(figure[side], tone["face"]), 2)
            figure[f"{side}_face_delta_e"] = de
            if de > limits["hand_face_delta_e"]:
                says.append(f"{side.replace('_', ' ')} and face differ in tone by {de} (the body lane takes the tone: "
                            "skin.tone's match; build 8e makes it one skin)")
    if figure.get("under_collar_is", "").startswith("not skin"):
        says.append("under the collar is not skin (clothes or a yoke): the join is to them")
    return fails, says


def run(rec: dict, head_glb: Path, body_glb: Path | None, join: dict | None, pictures: dict, t, P, tpl_vid,
        numbers: dict, figure: dict, light: str, body_light: str, who: str, portrait: Path | None, portrait_pts,
        say=None, probe: list | None = None, probe_views: list | None = None) -> dict:
    say = say or (lambda m: None)
    aid = rec["id"]
    S = json.loads((GATE / "skin_sets" / "skin.json").read_text(encoding="utf-8"))
    # build R, R0.3: the presets from the shared scene's one file (gate.light_preset falls back to a game's own)
    L_head, L_body = gate.light_preset(light), gate.light_preset(body_light)
    store.check_tools(rec, ["godot"])
    pts = head_points(t, P, tpl_vid)
    bpts = body_points(body_glb, join or {}, pts) if body_glb is not None else {}
    rid = f"{log.local_now():%Y%m%d-%H%M%S}_skin"
    out = paths.ensure(store.folder(aid) / "gate" / rid)
    inp = {"head": head_glb.resolve().as_posix(), "body": body_glb.resolve().as_posix() if body_glb else "",
           "out": out.resolve().as_posix(), "set": S, "light": L_head,
           "body_light": L_body, "points": pts, "body_points": bpts,
           # the head's own file against real metres (its eyes' span against a typical 63 mm), for depths given in metres
           "head_scale_to_file": round(float(pts["eye_span_m"]) / 0.063, 4),
           # build F, E3: the engine kit's folder; a head packed by skin.pack is shaded by the kit itself, as a game would
           "kit": (Path(__file__).resolve().parents[1] / "export_kits" / "godot").as_posix(),
           "skin": {k: Path(v).resolve().as_posix() for k, v in pictures.items() if v and k != "replace_albedo_on_body"}
           | {"replace_albedo_on_body": bool(pictures.get("replace_albedo_on_body"))}}
    if probe:
        # build R, R2.1: the kit's skin shader drawn with its inputs switched off one at a time (gate_skin.gd _probe);
        # a probe run judges nothing and leaves the asset's gate record as it was
        inp["probe"] = probe
        if probe_views:
            inp["probe_views"] = list(probe_views)
        out = out.rename(out.with_name(rid + "_probe"))
        inp["out"] = out.resolve().as_posix()
    (out / "input.json").write_text(json.dumps(inp, indent=1), encoding="utf-8")
    exe = gate.godot_program()
    cmd = [exe, "--path", str(GATE), "--rendering-method", "forward_plus", "--windowed", "--resolution", "320x180",
           "--script", "res://gate_skin.gd", "--", "--input", str(out / "input.json")]
    (out / "command.json").write_text(json.dumps({"command": cmd, "started": store.now(), "who": who}, indent=1),
                                      encoding="utf-8")
    say(f"skin.gate: {aid} in the engine, the skin set, light {light}")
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
    if probe:
        from ..look import picture
        rows = []
        for st in res.get("stills") or []:
            try:
                rows.append({"still": Path(st["file"]).name, **{k: v for k, v in picture.check(Path(st["file"])).items()
                                                                 if k in ("black_share", "clipped_share", "fails")}})
            except Exception as e:  # noqa: BLE001 - said in the probe's record
                rows.append({"still": Path(st["file"]).name, "error": str(e)})
        probe_out = {"run": out.name, "probe": res.get("probe"), "pictures": rows,
                     "stills": [s["file"] for s in res.get("stills") or []], "compare_stills": [], "state": "probe",
                     "seconds": secs, "by": who, "at": store.now()}
        (out / "probe.json").write_text(json.dumps(probe_out, indent=1, default=str), encoding="utf-8")
        log.get("polysmith.skin.gate").info("skin.gate probe %s %s: %s", aid, out.name, json.dumps(rows))
        return probe_out
    fails, says = judge(numbers, figure, S["limits"])
    # the likeness must not move: the Head set's measure on the engine's front still, against the head's own mark
    from ..head import gate_head as gh
    lk = {"found": False}
    front = out / "front.png"
    if portrait_pts is not None and front.is_file():
        try:
            lk = gh.likeness(front, np.asarray(portrait_pts, float))
        except Exception as e:  # noqa: BLE001
            lk = {"found": False, "error": str(e)}
    mark = (rec.get("head") or {}).get("landmark_mark")
    if lk.get("found") and mark is not None and lk["error_mean"] > mark:
        fails.append(f"likeness: landmark error {lk['error_mean']} is over the head's mark {mark}")
    elif not lk.get("found"):
        says.append("the face's points were not found again in the engine's front still: the likeness is not measured")
    if not res.get("skin_surfaces"):
        fails.append("no surface was shaded as skin")
    # build R, R0.2: every still must be a picture (black, clipped white inside the outline) and the grey card must
    # read middle grey; R0.6: the head's own sheet, hard colour edges over 20 mm and unpainted texels
    from ..look import picture, texels
    try:
        # build R, R2: on the joined figure the clothing is black cloth (the collar, the sleeve): black is not judged on
        # those stills (clipped white still is); the skin in them is judged by the tone pair below and the head's
        # own close-ups, so a black pack still fails by name
        pic = picture.judge_run(out, dark_ok={"neck_join": "the figure's dark clothing (the collar)",
                                              "hand_beside_face": "the figure's dark clothing (the sleeve)"})
        fails += pic["fails"]
        says += pic["says"][:6]
    except Exception as e:  # noqa: BLE001 - said; the set is not passed on a number that did not run
        pic = {"error": str(e)}
        fails.append(f"R0.2 could not judge the stills: {e}")
    # build R, R2.4 and R2.3: light through the ear (a glow, not lines), and one tone face to hand under one light
    from . import look_skin as K
    reads = {}
    for nm, fn in (("ear_backlit", K.ear_glow), ("hand_beside_face", K.tone_pair)):
        f = out / f"{nm}.png"
        if not f.is_file():
            continue
        try:
            r = fn(f, nm)
            reads[nm] = r
            fails += r["fails"]
            says += r.get("says", [])
            if nm == "hand_beside_face" and r.get("delta_e") is None:
                fails.append(f"{nm}: no lit skin to compare in one half (a black or empty hand or face)")
        except Exception as e:  # noqa: BLE001 - said; the set is not passed on a read that did not run
            fails.append(f"{nm}: R2's read did not run: {e}")
    try:
        sheet = texels.part_report(head_glb, "Head", "Skin", 1.0 / float(inp["head_scale_to_file"] or 1.0),
                                   out_dir=out / "texels")
        fails += sheet["fails"]
    except Exception as e:  # noqa: BLE001
        sheet = {"error": str(e)}
        says.append(f"R0.6 on the head's sheet did not run: {e}")
    try:
        cmp_ = compare(out, res.get("stills") or [], S, portrait, portrait_pts, pts)
    except Exception as e:  # noqa: BLE001
        cmp_ = []
        says.append(f"the portrait could not be set beside the stills: {e}")
    cur = store.current_stage(rec)
    state_s = "failed" if fails else "waiting for a look"
    judged = {"run": rid, "set": "skin", "light": light, "body_light": body_light if body_glb else None,
              "stage": store.stage_dir(rec, cur).name, "model_sha256": (cur.get("output") or {}).get("sha256"),
              "state": state_s, "measurement_fails": fails, "says": says, "numbers": numbers, "figure": figure,
              "likeness": lk, "landmark_mark": mark, "measure": res.get("measure"),
              "picture": {k: pic.get(k) for k in ("rows", "card", "error") if k in pic}, "skin_reads": reads,
              "sheet": {k: sheet.get(k) for k in ("texel_mm_median", "footprint_texels", "error") if k in sheet}
              | ({"longest_edge_mm": sheet["hard_edges"].get("longest_mm"),
                  "unpainted_share": sheet["unpainted"]["share"]} if "hard_edges" in sheet else {}),
              "kit": res.get("kit"),
              "stills": [s["file"] for s in res.get("stills") or []], "compare_stills": cmp_,
              "materials_loaded": res.get("materials") or [], "materials_loaded_body": res.get("materials_body") or [],
              "skin_surfaces": res.get("skin_surfaces"), "skin_surfaces_body": res.get("skin_surfaces_body"),
              "notes": res.get("notes") or [], "engine": res.get("godot"), "adapter": res.get("adapter"),
              "seconds": secs, "by": who, "at": store.now()}
    (out / "judged.json").write_text(json.dumps(judged, indent=1, default=str), encoding="utf-8")
    rec = store.load(aid)
    rec["gate"] = {"state": state_s, "run": rid, "set": "skin", "light": light, "stage": judged["stage"],
                   "model_sha256": judged["model_sha256"], "measurement_fails": fails, "at": judged["at"]}
    rec.setdefault("gate_runs", []).append({k: judged[k] for k in ("run", "set", "light", "stage", "state", "at", "by")})
    store.save(rec)
    return judged
