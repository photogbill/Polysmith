"""Build R, block R0: the shared measures and the one way of drawing, as operations.

    look.judge    R0.2 over every still of a gate run (black and clipped white inside the outline, the grey card) and,
                  for any parts named, R0.6 on their sheets (hard colour edges over 20 mm, unpainted texels); writes
                  picture.json (and <part>_texels.json) in the run's folder and answers with every fail by name
    look.card     the grey card and the skin patch under each light preset of the shared scene, in the gate's project:
                  what each reads, against middle grey (118 within 5)
    look.parity   R0.3's test: one head drawn through the shared scene in the gate's project and through the kit's own
                  test project; the two front stills must not differ by more than a small colour distance. With a Head
                  set run named, that run's front still is held against the kit's too (the head lane's move, said)

Everything each one did and why goes into its run folder (local/run/look/<stamp>_<op>/log.txt beside its pictures).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from . import engines, gate, log, paths, store
from .ops import done, op, _rel

KIT = paths.root() / "polysmith" / "export_kits" / "godot"
GATE_DIR = paths.root() / "gate"
WIN = sys.platform == "win32"
PARITY_DE = 2.0        # mean CIE76 over the face between the two front stills: "a small colour distance"
PARITY_DE95 = 6.0      # and at the 95th percentile


class _Log:
    def __init__(self, folder: Path, say=None):
        self.f = open(folder / "log.txt", "a", encoding="utf-8")
        self.say_out = say or (lambda m: None)

    def __call__(self, msg: str) -> None:
        self.f.write(f"{log.local_now():%Y-%m-%d %H:%M:%S} {msg}\n")
        self.f.flush()
        self.say_out(msg)

    def close(self):
        self.f.close()


def _folder(name: str) -> Path:
    return paths.ensure(paths.local() / "run" / "look" / f"{log.local_now():%Y%m%d-%H%M%S}_{name}")


def _godot(cmd: list, cwd: Path, logf: Path, minutes: float = 10) -> int:
    with open(logf, "w", encoding="utf-8", errors="replace") as lf:
        try:
            p = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT, cwd=str(cwd), env=engines.child_env("godot"),
                               timeout=minutes * 60, creationflags=(0x00004000 if WIN else 0))
            return p.returncode
        except subprocess.TimeoutExpired:
            return -1


from .look.texels import units_per_metre  # noqa: E402  (how many of a file's units make a metre)


def _kit_project(dest: Path) -> Path:
    """The kit's test project with the kit inside it as res://kit, as a game holds it (finish_ops.kit does the same)."""
    proj = paths.ensure(dest)
    shutil.copy2(KIT / "test_project" / "project.godot", proj / "project.godot")
    shutil.copy2(KIT / "test_project" / "kit_test.gd", proj / "kit_test.gd")
    shutil.copytree(KIT, proj / "kit", ignore=shutil.ignore_patterns("test_project", "__pycache__"), dirs_exist_ok=True)
    return proj


def compare_stills(a: Path, b: Path) -> dict:
    """Two stills of the same framing: the mean and 95th percentile CIE76 over where either shows the subject."""
    from PIL import Image
    from .look import picture, texels
    A = np.asarray(Image.open(a).convert("RGB"))
    B = np.asarray(Image.open(b).convert("RGB"))
    if A.shape != B.shape:
        B = np.asarray(Image.open(b).convert("RGB").resize((A.shape[1], A.shape[0])))
    ma, _ = picture.subject_mask(A)
    mb, _ = picture.subject_mask(B)
    m = ma | mb
    d = np.linalg.norm(texels.srgb_to_lab(A) - texels.srgb_to_lab(B), axis=2)[m]
    return {"mean_de": round(float(d.mean()), 3), "p95_de": round(float(np.percentile(d, 95)), 3),
            "outline_overlap": round(float((ma & mb).sum() / max((ma | mb).sum(), 1)), 4), "pixels": int(m.sum())}


@op("look.judge", "read", "Build R, R0.2 and R0.6 on a gate run: black and clipped white inside the subject's outline on "
    "every still (fails over 5% black or 2% clipped white), the grey card when the run drew one, and for each part named "
    "its sheet's hard colour edges over 20 mm and unpainted texels. Writes picture.json in the run's folder.",
    {"folder": "required: the gate run's folder (work/<id>/gate/<run>), as other answers give it",
     "parts": "optional: [{\"glb\": path, \"mesh\": \"Head\", \"material\": \"Skin\", \"metres_per_unit\": 0.45}]"})
def _look_judge(inp, who, ctx):
    from .look import picture, texels
    run = Path(str(inp.get("folder") or ""))
    run = run if run.is_absolute() else paths.root() / run
    if not run.is_dir():
        raise store.StoreError(f"no folder {run}")
    j = picture.judge_run(run)
    parts = []
    for p in inp.get("parts") or []:
        glb = Path(p["glb"]) if Path(p["glb"]).is_absolute() else paths.root() / p["glb"]
        r = texels.part_report(glb, p.get("mesh"), p.get("material"), float(p.get("metres_per_unit") or 1.0),
                               out_dir=run / "texels")
        parts.append({"part": r["part"], "fails": r["fails"], "unpainted_share": r["unpainted"]["share"],
                      "longest_edge_mm": r["hard_edges"].get("longest_mm")})
        j["fails"] += r["fails"]
    return done({"folder": _rel(run), "fails": j["fails"], "says": j["says"], "stills": j["rows"],
                 "card": j.get("card"), "parts": parts},
                "every fail names its still or its part" if j["fails"] else "every still is a picture")


@op("look.card", "change", "Build R, R0.2/R0.3: the grey card (18% grey) and a skin patch drawn under each light preset of "
    "the shared scene (the kit's polysmith_look_presets.json) in the gate's project; each card must read middle grey "
    "(118 of 255) within 5 levels, or that preset's light is wrong.",
    {"presets": "optional: [names] (default every preset in the file), or a preset as a dictionary (a game's own, "
                "or an old one to judge)"}, long=True)
def _look_card(inp, who, ctx):
    from .look import picture
    out = _folder("card")
    log = _Log(out, ctx.get("say"))
    P = json.loads((KIT / "polysmith_look_presets.json").read_text(encoding="utf-8"))["presets"]
    names = [n if isinstance(n, dict) else str(n) for n in (inp.get("presets") or
                                                              [k for k, v in P.items() if not v.get("no_card")])]
    log(f"look.card: presets {names}, folder {out}")
    engine_inp = {"out": out.resolve().as_posix(), "kit": KIT.resolve().as_posix(), "mode": "card", "presets": names}
    (out / "input.json").write_text(json.dumps(engine_inp, indent=1), encoding="utf-8")
    cmd = [gate.godot_program(), "--path", str(GATE_DIR), "--rendering-method", "forward_plus", "--windowed",
           "--resolution", "320x180", "--script", "res://gate_look.gd", "--", "--input", str(out / "input.json")]
    code = _godot(cmd, out, out / "godot.log", 5)
    res = json.loads((out / "result.json").read_text(encoding="utf-8")) if (out / "result.json").is_file() else {}
    log(f"the engine: exit {code}; {len(res.get('cards', []))} cards; errors {res.get('errors')}")
    rows, fails = [], []
    for c in res.get("cards", []):
        r = picture.card(Path(c["file"]), c["card_box"], c["patch_box"], key_patch_box=c.get("key_patch_box"))
        rows.append({"preset": c["preset"], **{k: r.get(k) for k in ("card_level", "card_off", "card_rgb",
                                                                       "skin_patch_rgb", "key_patch_rgb",
                                                                       "key_patch_clipped_share")}, "fails": r["fails"]})
        fails += [f"{c['preset']}: {f}" for f in r["fails"]]
        log(f"{c['preset']}: card {r.get('card_level')} ({r.get('card_off'):+}), patch {r.get('skin_patch_rgb')}")
    (out / "judged.json").write_text(json.dumps({"rows": rows, "fails": fails, "exit": code}, indent=1), encoding="utf-8")
    log.close()
    return done({"folder": _rel(out), "cards": rows, "fails": fails, "exit": code,
                 "errors": res.get("errors")}, "set each failing preset's exposure, then look.card again")


def _newest_packed_head() -> Path | None:
    best, when = None, ""
    for a in store.all_ids():
        try:
            r = store.load(a)
        except Exception:  # noqa: BLE001
            continue
        for s in store.live_stages(r):
            if s.get("op") == "skin.pack":
                d = store.stage_dir(r, s) / "model.glb"
                if d.is_file() and str(r.get("updated", "")) >= when:
                    best, when = d, str(r.get("updated", ""))
    return best


@op("look.parity", "change", "Build R, R0.3's test: one head drawn through the shared scene in the gate's project "
    "(gate_look.gd) and through the kit's own test project (kit_test.gd); the two front stills must not differ by more "
    "than a small colour distance (mean CIE76 2, 95th percentile 6). With head_run named (a Head set run's folder), that "
    "run's front still is held against the kit's too: the head lane's set until it draws through the shared scene.",
    {"glb": "optional: a head or person .glb (default the newest head packed by skin.pack)",
     "preset": "optional: a preset of the shared scene (default kit)",
     "head_run": "optional: a Head set run's folder, to hold its front still against the kit's"}, long=True)
def _look_parity(inp, who, ctx):
    out = _folder("parity")
    log = _Log(out, ctx.get("say"))
    glb = Path(str(inp["glb"])) if inp.get("glb") else _newest_packed_head()
    if glb is not None and not glb.is_absolute():
        glb = paths.root() / glb
    if glb is None or not glb.is_file():
        raise store.StoreError("no head to draw: give glb, or pack a head with skin.pack")
    preset = str(inp.get("preset") or "kit")
    upm = units_per_metre(glb)
    log(f"look.parity: {glb} under {preset}; the file's units per metre {upm} (from its eyes); folder {out}")
    exe = gate.godot_program()
    # 1. the gate's project, through the shared scene
    g_out = paths.ensure(out / "gate")
    gi = {"out": g_out.resolve().as_posix(), "kit": KIT.resolve().as_posix(), "mode": "head", "preset": preset,
          "glb": glb.resolve().as_posix(), "units_per_metre": upm, "hold_hair_still": True}
    (g_out / "input.json").write_text(json.dumps(gi, indent=1), encoding="utf-8")
    t0 = time.time()
    c1 = _godot([exe, "--path", str(GATE_DIR), "--rendering-method", "forward_plus", "--windowed", "--resolution",
                 "320x180", "--script", "res://gate_look.gd", "--", "--input", str(g_out / "input.json")],
                g_out, g_out / "godot.log", 10)
    log(f"the gate's project: exit {c1} in {time.time() - t0:.1f} s")
    # 2. the kit's own test project (the kit inside it, as a game holds it)
    proj = _kit_project(paths.local() / "run" / "look" / "parity_kit_project")
    k_out = paths.ensure(out / "kit")
    t0 = time.time()
    c2 = _godot([exe, "--path", str(proj), "--rendering-method", "forward_plus", "--windowed", "--resolution", "320x180",
                 "--script", "res://kit_test.gd", "--", "--glb", str(glb), "--out", str(k_out), "--preset", preset,
                 "--units_per_metre", str(upm), "--still_hair", "1"], proj, k_out / "godot.log", 20)
    log(f"the kit's project: exit {c2} in {time.time() - t0:.1f} s")
    fails, said, cmp_ = [], [], {}
    gf, kf = g_out / "look_front.png", k_out / "kit_front.png"
    if gf.is_file() and kf.is_file():
        cmp_["shared_scene"] = compare_stills(gf, kf)
        c = cmp_["shared_scene"]
        log(f"front stills, gate project against kit project: mean {c['mean_de']}, 95th {c['p95_de']}, "
            f"outline overlap {c['outline_overlap']}")
        if c["mean_de"] > PARITY_DE or c["p95_de"] > PARITY_DE95:
            fails.append(f"parity: the gate's front still differs from the kit's (mean {c['mean_de']}, 95th "
                         f"{c['p95_de']} in CIE76; limits {PARITY_DE}, {PARITY_DE95})")
    else:
        fails.append(f"parity: a front still is missing (gate {gf.is_file()}, kit {kf.is_file()}): see the two godot.log")
    from .look import picture
    for side, folder in (("gate", g_out), ("kit", k_out)):
        try:
            res = json.loads((folder / "result.json").read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            res = {}
        if res.get("errors"):
            fails.append(f"parity: the {side} project's errors: {'; '.join(res['errors'])}")
        if res.get("card"):
            c = picture.card(Path(res["card"]["file"]), res["card"]["card_box"], res["card"]["patch_box"],
                             key_patch_box=res["card"].get("key_patch_box"))
            cmp_[f"card_{side}"] = {k: c.get(k) for k in ("card_level", "card_off", "skin_patch_rgb")}
            fails += [f"{side}: {f}" for f in c["fails"]]
            log(f"{side} card: {c.get('card_level')} ({c.get('card_off')})")
        for s in res.get("stills", []):
            if s.get("name") in ("look_front", "kit_front"):
                r = picture.check(Path(s["file"]))
                fails += [f"{side}: {f}" for f in r["fails"]]
    hr = inp.get("head_run")
    if hr:
        hp = Path(str(hr)) if Path(str(hr)).is_absolute() else paths.root() / str(hr)
        if (hp / "front.png").is_file() and kf.is_file():
            cmp_["head_set"] = compare_stills(hp / "front.png", kf)
            said.append(f"the Head set's front still against the kit's: mean {cmp_['head_set']['mean_de']}, 95th "
                        f"{cmp_['head_set']['p95_de']}, outline overlap {cmp_['head_set']['outline_overlap']} (give "
                        "the head's own .glb as glb: the set and the kit must be drawing the same file)")
            if cmp_["head_set"]["mean_de"] > PARITY_DE:
                fails.append(f"parity: the Head set draws a different picture from the kit (mean "
                             f"{cmp_['head_set']['mean_de']} in CIE76): not the same file, or the set has left the "
                             "shared scene")
            log(said[-1])
    judged = {"glb": str(glb), "preset": preset, "units_per_metre": upm, "compare": cmp_, "fails": fails, "said": said,
              "exits": {"gate": c1, "kit": c2}, "by": who, "at": store.now()}
    (out / "judged.json").write_text(json.dumps(judged, indent=1), encoding="utf-8")
    log(f"fails: {fails}")
    log.close()
    stills = [_rel(p) for p in (gf, kf, g_out / "card.png") if p.is_file()]
    return done({"folder": _rel(out), "compare": cmp_, "fails": fails, "said": said, "stills": stills,
                 "exits": judged["exits"]}, "look at the two front stills side by side")


@op("look.teeth", "read", "Build P, P0.5: the teeth's row measured in the file against the lips' line, on a head's "
    "own points (no still): with the jaw open, on the open vowels and with the upper lip raised, how much of the "
    "mouth's opening (as a front view sees it: the gap in the lips' skin) shows upper teeth, how far they hang under "
    "the upper lip's edge, and whether any tooth stands in front of the lips. Fails by name: no teeth in an open "
    "mouth, teeth showing as points and not a row, teeth through the lips.",
    {"asset": "required: a head asset", "stage": "optional: the stage's name (default the newest with a head state)"})
def _look_teeth(inp, who, ctx):
    from .head import landmarks as lmk, template as tm
    from .look import teeth
    rec = store.load(str(inp["asset"]))
    h = rec.get("head") or {}
    if not h.get("template"):
        raise store.StoreError(f"{rec['id']} is not a head asset")
    st = next((s for s in reversed(store.live_stages(rec))
               if (not inp.get("stage") or store.stage_dir(rec, s).name == str(inp["stage"]))
               and (store.stage_dir(rec, s) / "head.npz").is_file()), None)
    if st is None:
        raise store.StoreError(f"{rec['id']} has no such stage with a head state (head.npz)")
    d = store.stage_dir(rec, st)
    z = np.load(d / "head.npz")
    t = tm.load(h["template"])
    parts = t["parts"]
    if "teeth_upper" not in parts or "teeth_lower" not in parts:
        raise store.StoreError(f"the template {h['template']} does not say which teeth are upper and lower")
    vid = np.asarray(lmk.template_points(t, None, ctx.get("say"))["vertex"], np.int64)
    P = np.asarray(z["P"], float)
    eye = float(np.linalg.norm(P[parts["eyeball_L"]].mean(0) - P[parts["eyeball_R"]].mean(0)))
    shapes = {k[7:]: z[k] for k in z.files if k.startswith("shape__")}
    r = teeth.judge(P, shapes, np.asarray(parts["teeth_upper"]), np.asarray(parts["teeth_lower"]),
                    vid[lmk.LIPS_INNER], 63.0 / eye, lips=np.asarray(parts["face"]))
    return done({"asset": rec["id"], "stage": d.name, "template": h["template"], **r},
                "seat the upper row by the lips' edge where it fails (head.mouth), then measure again")


@op("pictures.compress", "change", "Build P, P0.10: every picture of a model compressed for the graphics card by the "
    "game engine's own encoder (BC7 for colour, BC5 for a normal map, BC4 for a mask, each with its mips), written "
    "beside the file in <name>_pictures\\ with pictures.json; the kit loads them in place of the plain pictures. "
    "Nothing in the asset's record changes; a folder already made for this very file is kept.",
    {"asset": "optional: an asset (with stage)", "stage": "optional: the stage's name (default the current one)",
     "glb": "optional: a .glb by its path instead of an asset",
     "again": "optional: true makes them again (the folder already there is moved aside, not deleted)"}, long=True)
def _pictures_compress(inp, who, ctx):
    from .export_kits import pictures
    if inp.get("glb"):
        glb = Path(str(inp["glb"]))
        glb = glb if glb.is_absolute() else paths.root() / glb
    else:
        rec = store.load(str(inp.get("asset") or ""))
        st = next((s for s in reversed(store.live_stages(rec))
                   if (not inp.get("stage") or store.stage_dir(rec, s).name == str(inp["stage"]))
                   and (store.stage_dir(rec, s) / "model.glb").is_file()), None)
        if st is None:
            raise store.StoreError(f"{rec['id']} has no such stage with a model")
        glb = store.stage_dir(rec, st) / "model.glb"
    if not glb.is_file():
        raise store.StoreError(f"no file {glb}")
    r = pictures.compress(glb, ctx.get("say"), again=bool(inp.get("again")))
    r["folder"] = _rel(Path(r["folder"]))
    formats: dict = {}
    for p in (r.get("pictures") or {}).values():
        formats[p["format"]] = formats.get(p["format"], 0) + 1
    return done({**{k: r[k] for k in ("folder", "encoder", "gpu_mb", "file_mb", "seconds", "fails", "kept") if k in r},
                 "pictures": len(r.get("pictures") or {}), "formats": formats,
                 "each": "pictures.json in the folder"}, "skin.weigh weighs them from these files")


def _finish_test_module():
    import importlib
    tools = str(paths.root() / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    return importlib.import_module("finish_test")


@op("look.finish_plan", "read", "Build R, R0: finish_test.bat's plan, read here (what each step would run, and what it "
    "would skip and why), without running a step.", {})
def _look_finish_plan(inp, who, ctx):
    FT = _finish_test_module()
    rows = [{"name": s["name"], "lane": s["lane"], "skip": s["skip"], "minutes": s["minutes"],
             "cmd": " ".join(s["cmd"]) if not s["skip"] else ""} for s in FT.steps()]
    return done({"steps": rows, "count": len(rows), "skipped": sum(1 for r in rows if r["skip"])},
                "finish_test.bat runs them (the owner's)")


@op("look.finish_page", "change", "Build R, R0: finish_test.bat page, made here: the page again from the newest finish "
    "test run (its contact sheets first, the run's own state, every gate run), without running a step.",
    {"run": "optional: a finish test run's folder name (default the newest)"}, long=True)
def _look_finish_page(inp, who, ctx):
    FT = _finish_test_module()
    runs = FT.RUNS
    want = str(inp.get("run") or "")
    cands = sorted((p for p in runs.glob("*_finish_test") if (p / "summary.json").is_file()),
                   key=lambda q: q.stat().st_mtime)
    if want:
        cands = [p for p in cands if p.name == want]
    if not cands:
        raise store.StoreError("no finish test run with a summary")
    folder = cands[-1]
    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    t0 = time.time()
    page = FT.page(summary, folder)
    return done({"page": _rel(page), "run": folder.name, "seconds": round(time.time() - t0, 1),
                 "sheets": _rel(paths.local() / "run" / "review_sheets" / str(summary.get("run_id") or summary["stamp"]))},
                "open the page")
