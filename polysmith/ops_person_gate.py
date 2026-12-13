"""Build F, G2 and H4: the Person set and the cast sheet, run in the game engine with the engine kit.

    person.gate   the whole delivered figure (person.deliver's stage): measured first (the body's surface, the shoulders
                  and the yoke, one skin tone at the joins, the tier's budget: triangles, pictures, bones, draw calls),
                  then drawn by gate/gate_person.gd through the kit: full length, waist up, the face close beside the
                  portrait, the neck and shoulders, the head turning with the hair moving, a walk, the sung line
    person.cast   several delivered people side by side at one scale under one light (H4)
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from . import engines, gate, log, paths, store
from .ops import done, op, _asset, _rel

GATE = paths.root() / "gate"
KIT = paths.root() / "polysmith" / "export_kits" / "godot"
WIN = sys.platform == "win32"


def _delivered(rec) -> Path:
    s = next((s for s in reversed(store.live_stages(rec)) if s.get("op") == "person.deliver"), None)
    if s is None:
        raise store.StoreError(f"{rec['id']} has not been delivered (person.deliver)")
    return store.stage_dir(rec, s)


def budget_numbers(glb: Path) -> dict:
    """Triangles (the full levels only), pictures in memory (RGBA with mipmaps, uncompressed), bones, draw calls (a
    primitive each, the full levels only), from the file the game loads."""
    from .geom.meshio import Glb
    from PIL import Image
    import io
    g = Glb.load(glb)
    tri, calls = 0, 0
    for n in g.j.get("nodes", []):
        if "mesh" not in n or "_LOD" in str(n.get("name", "")):
            continue
        for prim in g.j["meshes"][n["mesh"]]["primitives"]:
            calls += 1
            if "indices" in prim:
                tri += int(g.j["accessors"][prim["indices"]]["count"]) // 3
    mb = 0.0
    for i, _im in enumerate(g.j.get("images", [])):
        try:
            w, h = Image.open(io.BytesIO(g.image_bytes(i))).size
            mb += w * h * 4 * 4 / 3 / 2 ** 20
        except Exception:  # noqa: BLE001
            continue
    bones = max((len(s.get("joints", [])) for s in g.j.get("skins", [])), default=0)
    return {"triangles": tri, "texture_mb": round(mb, 1), "bones": bones, "draw_calls": calls}


def _run_engine(inp: dict, out: Path, who: str, say) -> dict:
    (out / "input.json").write_text(json.dumps(inp, indent=1), encoding="utf-8")
    exe = gate.godot_program()
    cmd = [exe, "--path", str(GATE), "--rendering-method", "forward_plus", "--windowed", "--resolution", "320x180",
           "--script", "res://gate_person.gd", "--", "--input", str(out / "input.json")]
    (out / "command.json").write_text(json.dumps({"command": cmd, "started": store.now(), "who": who}, indent=1),
                                      encoding="utf-8")
    t0 = time.time()
    with open(out / "godot.log", "w", encoding="utf-8", errors="replace") as lf:
        try:
            p = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT, cwd=str(out), env=engines.child_env("godot"),
                               timeout=1800, creationflags=(0x00004000 if WIN else 0))
            code = p.returncode
        except subprocess.TimeoutExpired:
            code = -1
    res = json.loads((out / "result.json").read_text(encoding="utf-8")) if (out / "result.json").is_file() else {}
    res["exit"], res["seconds"] = code, round(time.time() - t0, 1)
    say(f"the engine: exit {code}, {len(res.get('stills', []))} stills in {res['seconds']} s")
    return res


def _beside_portrait(out: Path, portrait: Path | None) -> list[str]:
    """Each face still with the portrait beside it, one picture each (the set's 'portrait beside it')."""
    from PIL import Image
    made = []
    if portrait is None or not portrait.is_file():
        return made
    po = Image.open(portrait).convert("RGB")
    for f in sorted(out.glob("face_*.png")):
        im = Image.open(f).convert("RGB")
        h = im.size[1]
        p2 = po.resize((max(1, int(po.size[0] * h / po.size[1])), h))
        both = Image.new("RGB", (im.size[0] + p2.size[0], h), (40, 40, 40))
        both.paste(p2, (0, 0))
        both.paste(im, (p2.size[0], 0))
        dest = out / f"{f.stem}_beside_portrait.png"
        both.save(dest)
        made.append(dest.name)
    return made


def _look_numbers(out: Path, glb: Path, S: dict) -> dict:
    """R0.2 on every still and the card; the face's tone against each hand's (face_front's middle against
    hand_*_close's skin, CIE76 over the set's tone limit fails); R0.6 on every skin part's sheet."""
    from .look import picture, texels
    from PIL import Image
    fails, nums = [], {}
    try:
        clothes = "the figure's own clothes are in it (dark cloth is not a black still)"
        pic = picture.judge_run(out, dark_ok={"full_length": clothes, "waist_up": clothes, "walk_": clothes,
                                              "sing_": clothes, "neck_shoulders": clothes, "hand_": clothes,
                                              "head_turn": clothes})
        fails += pic["fails"]
        nums["picture"] = {"rows": pic["rows"], "card": pic.get("card")}
    except Exception as e:  # noqa: BLE001
        fails.append(f"R0.2 could not judge the stills: {e}")
    lim = float((S.get("tone") or {}).get("max_delta_e", 6.0))
    face = out / "face_front.png"
    if face.is_file():
        fa = np.asarray(Image.open(face).convert("RGB"))
        h, w = fa.shape[:2]
        fm = np.zeros((h, w), bool)
        fm[int(0.45 * h):int(0.75 * h), int(0.40 * w):int(0.60 * w)] = True      # the cheeks and nose, under the eyes
        tones = {}
        for side in ("left", "right"):
            hp = out / f"hand_{side}_close.png"
            if not hp.is_file():
                continue
            ha = np.asarray(Image.open(hp).convert("RGB"))
            hm, _ = picture.subject_mask(ha)
            # the hand's own pixels: not the sleeve (dark) and not the background
            hm &= ha.max(axis=2) > 60
            if hm.sum() < 500:
                continue
            tones[side] = texels.tone(fa, ha, fm, hm)
            if tones[side]["delta_e"] > lim:
                fails.append(f"one tone: the {side} hand is {tones[side]['delta_e']:.0f} from the face in colour "
                             f"(CIE76, over {lim:g})")
        if "left" in tones and "right" in tones:
            dd = round(float(np.linalg.norm(np.subtract(tones["left"]["lab_b"], tones["right"]["lab_b"]))), 2)
            tones["hand_to_hand"] = dd
            if dd > lim:
                fails.append(f"one tone: the two hands are {dd:.0f} apart in colour (CIE76, over {lim:g})")
        nums["tone"] = tones or "no hand close-up was drawn"
    try:
        g = texels.read_glb(glb)
        parts = []
        for m in g["json"].get("meshes", []):
            if "_LOD" in str(m.get("name", "")):
                continue                        # the coarser levels share the full level's sheet
            for pr in m["primitives"]:
                mat = (g["json"].get("materials") or [{}])[pr.get("material", 0)] if pr.get("material") is not None else {}
                nm = str(mat.get("name", ""))
                if nm.lower() == "skin" or ("hand" in nm.lower() and "skin" in nm.lower()) or nm.lower() == "hands":
                    parts.append((m.get("name"), nm))
        nums["sheets"] = {}
        for mesh, mat in sorted(set(parts)):
            r = texels.part_report(glb, mesh, mat, 1.0, out_dir=out / "texels")
            nums["sheets"][f"{mesh}/{mat}"] = {"longest_edge_mm": r["hard_edges"].get("longest_mm"),
                                               "unpainted_share": r["unpainted"]["share"]}
            fails += r["fails"]
    except Exception as e:  # noqa: BLE001
        nums["sheets"] = f"not measured: {e}"
    return {"fails": fails, "numbers": nums}


@op("person.gate", "change", "G2: the Person set in the game engine, through the engine kit, on the delivered figure "
    "(person.deliver). Measured first: the body's surface, the shoulders and the yoke, one skin tone at the joins, the "
    "tier's budget (triangles, pictures, bones, draw calls). Then full length, waist up, the face close at 1080p beside "
    "the portrait (front, three-quarter, profile), the neck and shoulders close, the head turning with the hair moving "
    "(caught and settled), a walk toward the camera, the sung line on the figure.",
    {"asset": "required: a delivered person", "light": "optional: a light preset (default the set's own)"}, long=True)
def _person_gate(inp, who, ctx):
    from .ops_body_surface import _measure
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    d = _delivered(rec)
    S = json.loads((GATE / "person_sets" / "person.json").read_text(encoding="utf-8"))
    light = str(inp.get("light") or S.get("light") or "neutral_studio")
    L = gate.light_preset(light)          # R0.3: the shared scene's presets first, then a game's own
    store.check_tools(rec, ["godot"])
    out = paths.ensure(store.folder(rec["id"]) / "gate" / f"{log.local_now():%Y%m%d-%H%M%S}_person")
    tier = rec.get("tier") or "principal"
    fails, numbers = [], {}
    surf = _measure(d / "model.glb")
    numbers["surface"] = {k: v for k, v in surf.items() if k != "fails"}
    fails += surf.get("fails", [])
    bud = budget_numbers(d / "model.glb")
    lim = (S.get("budgets") or {}).get(tier, {})
    numbers["budget"] = {"have": bud, "limits": lim}
    for k, v in bud.items():
        if k in lim and v > lim[k]:
            fails.append(f"budget: {k} {v} over the {tier} tier's {lim[k]}")
    sb = next(((s.get("result") or {}) for s in reversed(store.live_stages(rec)) if s.get("op") == "skin.body"), None)
    if sb:
        numbers["tone_at_the_joins"] = {k: v for k, v in sb.items() if "join" in k or "delta" in k or "neck" in k or "hand" in k}
    else:
        numbers["tone_at_the_joins"] = "skin.body has not run on this person"
    numbers["showing_through"] = "not measured yet (the stills show it)"
    hid = (rec.get("person") or {}).get("head_asset")
    portrait = store.folder(hid) / "in" / "portrait.png" if hid else None
    engine_inp = {"mode": "person", "out": out.resolve().as_posix(), "set": S,
                  "light": L, "kit": KIT.resolve().as_posix(),
                  "people": [{"glb": (d / "model.glb").resolve().as_posix(), "label": rec["id"],
                              "track": (d / "perform.json").resolve().as_posix() if (d / "perform.json").is_file() else "",
                              "sound": (d / "line.wav").resolve().as_posix() if (d / "line.wav").is_file() else ""}]}
    res = _run_engine(engine_inp, out, who, say)
    beside = _beside_portrait(out, portrait)
    if res.get("exit") != 0:
        fails.append(f"the engine did not finish the set (exit {res.get('exit')}): godot.log")
    if res.get("errors"):
        fails += [f"the engine: {e}" for e in res["errors"]]
    # build R, R0.2: every still a picture, the grey card middle grey; one tone face to hands; R0.6 on the skin's sheets
    look = _look_numbers(out, d / "model.glb", S)
    numbers["look"] = look["numbers"]
    fails += look["fails"]
    judged = {"run": out.name, "set": "person", "light": light, "state": "failed" if fails else "waiting for a look",
              "measurement_fails": fails, "numbers": numbers, "engine": {k: res.get(k) for k in
              ("errors", "notes", "height_m", "seconds", "exit")}, "beside_portrait": beside,
              "stills": res.get("stills", [])}
    (out / "judged.json").write_text(json.dumps(judged, indent=1, default=str), encoding="utf-8")
    return done({"asset": rec["id"], **{k: judged[k] for k in ("run", "state", "measurement_fails")},
                 "folder": _rel(out)}, "look at the stills beside the portrait, then gate.result")


@op("person.cast", "change", "H4: the cast sheet: several delivered people side by side at one scale under one light, "
    "front, three-quarter and their faces in a row, to catch a skin, a height or a level of detail that does not belong "
    "with the rest. Each person's height in the engine is said.",
    {"assets": "required: [person assets, each delivered]", "light": "optional (default the Person set's own)",
     "name": "optional: the sheet's name (its folder under local\\run\\cast)"}, long=True)
def _person_cast(inp, who, ctx):
    say = ctx.get("say") or (lambda m: None)
    ids = [str(a) for a in (inp.get("assets") or [])]
    if len(ids) < 2:
        raise store.StoreError("a cast sheet needs at least two delivered people")
    S = json.loads((GATE / "person_sets" / "person.json").read_text(encoding="utf-8"))
    light = str(inp.get("light") or S.get("light") or "neutral_studio")
    people = []
    for a in ids:
        r = store.load(a)
        people.append({"glb": (_delivered(r) / "model.glb").resolve().as_posix(), "label": a, "track": "", "sound": ""})
    name = str(inp.get("name") or f"{log.local_now():%Y%m%d-%H%M%S}_cast")
    out = paths.ensure(paths.local() / "run" / "cast" / name)
    engine_inp = {"mode": "cast", "out": out.resolve().as_posix(), "set": S,
                  "light": gate.light_preset(light), "kit": KIT.resolve().as_posix(),
                  "people": people}
    res = _run_engine(engine_inp, out, who, say)
    hs = [h.get("height_m") for h in res.get("heights", []) if h.get("height_m")]
    said = []
    if hs:
        said.append(f"heights {min(hs):.2f} to {max(hs):.2f} m")
    (out / "judged.json").write_text(json.dumps({"people": ids, "light": light, "engine": res, "said": said}, indent=1,
                                                default=str), encoding="utf-8")
    return done({"people": ids, "folder": _rel(out), "stills": [s.get("name") for s in res.get("stills", [])],
                 "heights": res.get("heights"), "said": said, "exit": res.get("exit")}, "look at the sheet")
