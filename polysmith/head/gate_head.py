"""The gate's Head set (section 9.1 of the plan, H10), run by head.gate.

The engine draws the stills (gate/gate_head.gd, its fixed cameras framed on the head's own points); Polysmith judges the
measurements first, before anyone looks:

  shapes      the 52 ARKit names and the 15 visemes present on the Head mesh, by name, as the engine reads them
  checks      head.shapes' own checks (a blink closes, the jaw opens the lips, no eyeball through a lid, no teeth
              through the lips) carried into the result
  likeness    the landmark error against the portrait: the face's points found again in the engine's own front still,
              laid onto the portrait's by a similarity, the mean distance as a share of the distance between the eyes.
              The first run sets the mark (its value with 15% to spare, never below 0.05); later runs must be under it.
  proportions build 2b: the joined figure's proportions from the very file the engine loads (polysmith/body/
              proportions.py), judged against the asset's profile (realistic, heroic, as_made), and a ruler still
  weight      build G4: the head's surfaces, pictures, texture memory and file size against its tier's budget (said)
  portrait    build G2: the portrait beside each front-facing still, in the same framing (compare\)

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

from .. import engines, gate, log, paths, store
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


# G4: a starting budget per tier for the head alone (surfaces = primitives, texture memory uncompressed with mipmaps)
# principal raised 64 -> 256 MB by the owner's ruling during build F (the full skin pack is about 203 MB uncompressed)
WEIGHT_BUDGET = {"film": {"surfaces": 10, "texture_mb": 256}, "principal": {"surfaces": 6, "texture_mb": 256},
                 "named": {"surfaces": 6, "texture_mb": 32}, "crowd": {"surfaces": 4, "texture_mb": 16}}


def weight(glb: Path, tier: str) -> dict:
    """The head's weight as the engine takes it in: surfaces, pictures, texture memory uncompressed, the file's size."""
    from ..geom.meshio import Glb
    g = Glb.load(glb)
    j = g.j
    surfaces = sum(len(m.get("primitives", [])) for m in j.get("meshes", []))
    mem = 0
    for i in range(len(j.get("images", []))):
        try:
            from io import BytesIO
            from PIL import Image
            im = Image.open(BytesIO(g.image_bytes(i)))
            mem += im.size[0] * im.size[1] * 4 * 4 / 3
        except Exception:  # noqa: BLE001
            pass
    b = WEIGHT_BUDGET.get(tier, WEIGHT_BUDGET["principal"])
    out = {"tier": tier, "surfaces": surfaces, "pictures": len(j.get("images", [])),
           "texture_mb_uncompressed": round(mem / 2 ** 20, 1), "file_mb": round(glb.stat().st_size / 2 ** 20, 1),
           "budget": b}
    over = []
    if surfaces > b["surfaces"]:
        over.append(f"{surfaces} surfaces (budget {b['surfaces']})")
    if out["texture_mb_uncompressed"] > b["texture_mb"]:
        over.append(f"{out['texture_mb_uncompressed']} MB of texture uncompressed (budget {b['texture_mb']})")
    out["over"] = over
    return out


def ruler(fig_m: dict, prof: dict, size: tuple) -> dict:
    """The ruler still's framing (orthographic, straight from the front): from under the shoulder tops to over the
    crown, so its lines can be drawn on the engine's picture exactly."""
    v = fig_m["values"]
    top = float(v["crown_m"]) + 0.04
    bot = float(v["shoulder_tops_m"] or v["chin_m"] - 0.1) - 0.10
    return {"centre_y": (top + bot) / 2, "size_m": top - bot}


def draw_ruler(img_path: Path, fig_m: dict, prof: dict, frame: dict) -> None:
    """Lines at crown, eyes, chin and shoulder tops, and the profile's bands beside them, on the ruler still."""
    from PIL import Image, ImageDraw
    im = Image.open(img_path).convert("RGB")
    W, H = im.size
    d = ImageDraw.Draw(im, "RGBA")
    v = fig_m["values"]
    st, fl = float(v["stature_m"]), float(v["floor_m"])
    py = lambda y: H / 2 - (y - frame["centre_y"]) / frame["size_m"] * H
    sh = v["shoulder_tops_m"]
    bands = [("eye line", fl + prof["eye_line"][0] * st, fl + prof["eye_line"][1] * st, (80, 160, 255, 70))]
    if sh is not None:
        bands.append(("chin", sh + prof["chin_over_shoulders"][0] * st, sh + prof["chin_over_shoulders"][1] * st,
                      (255, 200, 60, 70)))
    if v.get("own_crown_m") is not None:
        oc = float(v["own_crown_m"])
        bands.append(("crown", oc + prof["crown_vs_own"][0] * (oc - fl), oc + prof["crown_vs_own"][1] * (oc - fl),
                      (120, 255, 120, 70)))
    x0 = int(W * 0.80)
    for name, a, b, col in bands:
        d.rectangle([x0, py(b), W - 10, py(a)], fill=col)
        d.text((x0 + 6, py(b) + 2), f"{name} range", fill=(255, 255, 255, 255))
    for name, y, col in (("crown", v["crown_m"], (120, 255, 120)), ("eyes", v["eye_line_m"], (80, 160, 255)),
                         ("chin", v["chin_m"], (255, 200, 60)), ("shoulder tops", sh, (255, 90, 90))):
        if y is None:
            continue
        yy = py(float(y))
        d.line([(10, yy), (x0 - 10, yy)], fill=col + (255,), width=3)
        d.text((14, yy - 16), f"{name} {float(y):.3f} m", fill=col + (255,))
    im.save(img_path)


def compare_portrait(out: Path, stills: list, S: dict, portrait: Path, pp: np.ndarray, kit_frame: dict | None = None) -> list:
    """G2: the portrait beside each still taken straight from the front, framed as the engine framed it (its span of
    face heights round the same point of the face), side by side in compare\. Build P: the views on the face are
    framed by the kit from the eyes when it draws (`kit_frame`, the run's face_frame): the point between the eyes
    lowered by 0.45 eye spans, 3.335 eye spans across the picture's height at the set's 1.45; the portrait is cropped
    the same way."""
    from PIL import Image
    if portrait is None or pp is None or not Path(portrait).is_file():
        return []
    pic = Image.open(portrait).convert("RGB")
    face_px = float(np.linalg.norm(pp[10] - pp[152]))
    centres = {"face": (pp[10] + pp[152]) / 2, "eyes": (pp[468] + pp[473]) / 2 if len(pp) > 473 else (pp[33] + pp[263]) / 2,
               "mouth": (pp[13] + pp[14]) / 2}
    specs = {v["name"]: v for v in S.get("views", []) + S.get("shapes", [])}
    made = []
    paths.ensure(out / "compare")
    for st in stills:
        spec = specs.get(st.get("name"))
        if not spec or float(spec.get("azimuth_deg", 0)) != 0 or not Path(st["file"]).is_file():
            continue
        eng = Image.open(st["file"]).convert("RGB")
        hgt = float(spec.get("span", 1.0)) * face_px
        c = centres.get(spec.get("on", "face"), centres["face"])
        if kit_frame and spec.get("on", "face") == "face" and spec.get("by", "face") == "face" and st.get("name") in \
                {v["name"] for v in S.get("views", [])}:
            eye_px = float(np.linalg.norm(pp[468] - pp[473])) if len(pp) > 473 else float(np.linalg.norm(pp[33] - pp[263])) * 0.72
            hgt = 2.3 * 1.45 * eye_px * float(spec.get("span", 1.45)) / 1.45
            c = centres["eyes"] + np.array([0.0, 0.45 * eye_px])
        wid = hgt * eng.size[0] / eng.size[1]
        box = (int(c[0] - wid / 2), int(c[1] - hgt / 2), int(c[0] + wid / 2), int(c[1] + hgt / 2))
        crop = pic.crop(box).resize(eng.size)
        sheet = Image.new("RGB", (eng.size[0] * 2, eng.size[1]))
        sheet.paste(crop, (0, 0))
        sheet.paste(eng, (eng.size[0], 0))
        p = out / "compare" / f"{st['name']}.png"
        sheet.save(p)
        made.append(str(p))
    return made


def leftover_numbers(rec: dict, head_glb: Path, state: dict, t: dict, tpl_vid: np.ndarray, say=None) -> dict:
    """Build F, A2 and A3 on the head the engine is given: its shape against the template's own at the ears and jaw,
    its colour sheet on the ears and neck, and the rings round the brows in its colour and its relief."""
    from . import bake as hb, leftovers as lo
    from PIL import Image
    out = {"fails": [], "says": []}
    try:
        tpl = lmk.template_points(t, None, None)
        reg = lo.regions(t, tpl["points"], tpl_vid)
        P = np.asarray(state["P"], float)
        cL, cR = P[t["parts"]["eyeball_L"]].mean(0), P[t["parts"]["eyeball_R"]].mean(0)
        mmu = 63.0 / max(float(np.linalg.norm(cL - cR)), 1e-9)
        fit_st = next((s for s in reversed(store.live_stages(rec)) if s["op"] == "head.fit"), None)
        if fit_st is not None and (store.stage_dir(rec, fit_st) / "aligned_template.npy").is_file():
            Pa = np.load(store.stage_dir(rec, fit_st) / "aligned_template.npy").astype(np.float64)
            if Pa.shape == P.shape:
                g = lo.geometry(t, P, Pa, reg, mmu, tpl_vid[tpl_vid >= 0])
                g.pop("_d_mm", None)
                out["geometry"] = g
                out["fails"] += g["fails"]
        d = head_glb.parent
        if (d / "head_base.png").is_file():
            sheet = np.asarray(Image.open(d / "head_base.png").convert("RGB"))
            tx = hb.texel_map(t, sheet.shape[1], sheet.shape[0])
            tone = state.get("skin_tone")
            tone_lab = lo._lab(np.asarray(tone, float)) if tone is not None else \
                lo._lab(np.median(sheet[tx["ys"], tx["xs"]], 0))
            c = lo.colour(t, sheet, reg, tone_lab, tx=tx)
            out["colour"] = c
            out["fails"] += c["fails"]
            tr = lo.torn(t, sheet, P, tpl_vid, mmu, tx=tx)
            out["torn_colour"] = tr
            out["fails"] += tr["fails"]
            if (d / "head_normal.png").is_file():
                nm = np.asarray(Image.open(d / "head_normal.png").convert("RGB"))
                if nm.shape[:2] == sheet.shape[:2]:
                    tn = lo.torn_relief(t, nm, P, tpl_vid, mmu, tx=tx)
                    out["torn_relief"] = tn
                    out["fails"] += tn["fails"]
    except Exception as e:  # noqa: BLE001 - the stills still come; the measure's failure is said
        out["says"].append(f"the leftovers could not be measured: {type(e).__name__}: {e}")
    return out


def run(rec: dict, head_glb: Path, body_glb: Path | None, state: dict, t: dict, tpl_vid, portrait_pts, shape_checks: dict,
        join_res: dict | None, light: str, body_light: str, who: str, say=None, portrait: Path | None = None) -> dict:
    say = say or (lambda m: None)
    aid = rec["id"]
    S = json.loads((GATE / "head_sets" / "head.json").read_text(encoding="utf-8"))
    # build R, R1: the head set draws under the engine kit's own light presets when asked by name (the kit's file,
    # polysmith_look_presets.json, R0.3's one file of presets); the gate's own presets and a game's stay as they were
    kit_lp = {}
    kp = paths.ROOT / "polysmith" / "export_kits" / "godot" / "polysmith_look_presets.json"
    if kp.is_file():
        kit_lp = {k: v for k, v in (json.loads(kp.read_text(encoding="utf-8")).get("presets") or {}).items()}
    files = gate.light_presets()
    lp = {**{k: v for k, v in kit_lp.items()}, **{k: json.loads(v.read_text(encoding="utf-8")) for k, v in files.items()
                                                    if k not in kit_lp}}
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
    # build 2b, P1: the joined figure's proportions, from the very file the engine will load, before the engine runs
    from ..body import proportions as pr
    prof_name = str((join_res or {}).get("proportions") or rec.get("proportions") or "realistic")
    props, frame = None, None
    if body_glb is not None:
        try:
            refs = {"collar_y": ((join_res or {}).get("shoulders") or {}).get("y_in"),
                    "own_crown_y": (join_res or {}).get("own_crown_m")}
            props = pr.measure(pr.figure_from_glb(body_glb, refs), prof_name)
            frame = ruler(props, pr.profile(prof_name), tuple(S["size"]))
            bpts = {**(bpts or {}), "ruler": {"centre": [0.0, frame["centre_y"], 0.0], "size_m": frame["size_m"]}}
        except Exception as e:  # noqa: BLE001 - the stills still come; the measure's failure is said
            props = {"error": f"{type(e).__name__}: {e}", "fails": [], "says": []}
    rid = f"{log.local_now():%Y%m%d-%H%M%S}_head"
    out = paths.ensure(store.folder(aid) / "gate" / rid)
    inp = {"head": head_glb.resolve().as_posix(), "body": body_glb.resolve().as_posix() if body_glb else "",
           "out": out.resolve().as_posix(), "set": S, "light": lp[light],
           "body_light": lp[body_light], "points": pts,
           "body_points": bpts or {},
           # build P, P0.4: the set draws through the kit's shared scene, at the head file's own scale
           "kit": (paths.ROOT / "polysmith" / "export_kits" / "godot").resolve().as_posix(),
           "head_scale_to_file": round(float(pts["eye_span_m"]) / 0.063, 4),
           # build P, P1: the still the face's shape is judged on is drawn from the portrait's own camera distance
           "portrait_camera_eye_distances": float(((state.get("fit") or {}).get("portrait_first") or {})
                                                  .get("camera_distance_eye_distances") or 0.0)}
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
    # build F, block A: the eyes at rest on the very file the engine loads (A1), the target left on the head (A2) and
    # torn edges round the brows (A3), each failing by name
    try:
        from . import eyes_match as em
        eyes_rest = em.measure_glb(head_glb)
        fails += eyes_rest["fails"]
    except Exception as e:  # noqa: BLE001
        eyes_rest = {"error": f"{type(e).__name__}: {e}"}
        says.append(f"the eyes at rest could not be measured on the file: {e}")
    leftovers = leftover_numbers(rec, head_glb, state, t, np.asarray(tpl_vid), say)
    fails += leftovers.get("fails", [])
    says += leftovers.get("says", [])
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
    # build R, R1 (its share of R0.2, R0.4, R0.5, R0.6): the stills judged as pictures beside the portrait
    look_pic = None
    try:
        from . import look_head
        look_pic = look_head.judge_run(out, portrait, portrait_pts, say=say)
        fails += look_pic["fails"]
        says += look_pic["says"]
    except Exception as e:  # noqa: BLE001
        look_pic = {"error": f"{type(e).__name__}: {e}"}
        fails.append(f"the stills could not be judged as pictures: {e}")
    # build P, P0.5: the teeth's row in the file against the lips' line (the shared measure: no still is read)
    teeth_row = None
    try:
        from ..look import teeth as look_teeth
        parts = t["parts"]
        if "teeth_upper" in parts and "teeth_lower" in parts:
            shapes = {k: np.asarray(v, float) for k, v in (state.get("shapes") or {}).items()}
            teeth_row = look_teeth.judge(P, shapes, np.asarray(parts["teeth_upper"]), np.asarray(parts["teeth_lower"]),
                                         np.asarray(tpl_vid)[lmk.LIPS_INNER], 63.0 / max(float(pts["eye_span_m"]), 1e-9),
                                         lips=np.asarray(parts["face"]))
            fails += teeth_row["fails"]
            says += teeth_row["says"]
        else:
            says.append("the template does not say which teeth are upper and lower: the teeth's row is not measured")
    except Exception as e:  # noqa: BLE001
        says.append(f"the teeth's row could not be measured in the file: {type(e).__name__}: {e}")
    # build P, P0.4: R0.2 on every still of the run and its grey card, by the shared measure (the stills of the head
    # on its body are of a clothed figure: dark clothes are not a black still, clipped white still is)
    pictures = None
    try:
        from ..look import picture
        pictures = picture.judge_run(out, dark_ok={"on_body": "the figure's clothes may be dark"})
        fails += [f for f in pictures["fails"] if f not in fails]
        says += [s for s in pictures["says"] if s not in says]
    except Exception as e:  # noqa: BLE001
        fails.append(f"the stills could not be judged as pictures by the shared measure: {e}")
    if props is not None:
        if props.get("error"):
            fails.append("the proportions could not be measured: " + props["error"])
        else:
            fails += [f"proportions ({prof_name}): {f}" for f in props["fails"]]
            says += props["says"]
            rp_ = out / "on_body_ruler.png"
            if rp_.is_file() and frame:
                try:
                    draw_ruler(rp_, props, pr.profile(prof_name), frame)
                except Exception as e:  # noqa: BLE001
                    says.append(f"the ruler's lines could not be drawn: {e}")
    tier = str(rec.get("tier") or "principal")
    wt = None
    try:
        wt = weight(head_glb, tier)
        if wt["over"]:
            says.append(f"weight over the {tier} budget: " + "; ".join(wt["over"]))
    except Exception as e:  # noqa: BLE001
        says.append(f"the weight could not be read: {e}")
    try:
        compare = compare_portrait(out, res.get("stills") or [], S, portrait, portrait_pts, res.get("face_frame"))
    except Exception as e:  # noqa: BLE001
        compare = []
        says.append(f"the portrait could not be set beside the stills: {e}")
    cur = store.current_stage(rec)
    state_s = "failed" if fails else "waiting for a look"
    judged = {"run": rid, "set": "head", "light": light, "body_light": body_light if body_glb else None,
              "stage": store.stage_dir(rec, cur).name, "model_sha256": (cur.get("output") or {}).get("sha256"),
              "state": state_s, "measurement_fails": fails, "says": says, "measure": meas,
              "measure_body": res.get("measure_body"), "likeness": lk, "look_pictures": look_pic, "landmark_mark": mark,
              "pictures": pictures, "card": (pictures or {}).get("card"), "kit": res.get("kit"), "teeth_row": teeth_row,
              "face_frame": res.get("face_frame"),
              "front_flat_camera": res.get("front_flat_camera"),
              "shape_checks": shape_checks, "eyes_at_rest": eyes_rest, "leftovers": leftovers,
              "stills": [s["file"] for s in res.get("stills") or []],
              "proportions": props, "proportions_profile": prof_name, "weight": wt, "compare_stills": compare,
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
