"""Build F, G3: the steps of finish_test.bat that are operations on the newest assets (no step module of their own).
Each finds its assets itself, runs its operations in order through ops.handle (as the connector does), stops at the
first refusal inside its own chain, prints every answer and writes local/run/finish_ops_<step>.json.

    python tools/finish_ops.py skin_layers     the head's newest skin asset: skin.layers, relief, states, pack, gate
    python tools/finish_ops.py perform         the newest head: perform.sing (the made line, or local/perform_subject.json),
                                               perform.gate (stills and the film, in the engine)
    python tools/finish_ops.py person          the newest person: body.surface (if not yet), person.deliver, body.gate
    python tools/finish_ops.py remesh          the newest person: body.surface by Blender's remesh, then body.gate
    python tools/finish_ops.py kit             the kit's own test project (no gate code) on the delivered person and on
                                               the packed head; stills in local/run/finish_kit/
Exit code 0 when every operation answered "done" (a gate that failed its measurements still answers done: the page
says its fails), 1 otherwise.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from polysmith import ops, paths, store  # noqa: E402

WHO = "finish_test.bat"


def say(m: str) -> None:
    try:
        print(m, flush=True)
    except Exception:  # noqa: BLE001
        print(m.encode("ascii", "replace").decode("ascii"), flush=True)


def subject() -> dict:
    return json.loads((paths.local() / "head_subject.json").read_text(encoding="utf-8"))


def newest(name: str) -> str | None:
    have = sorted([a for a in store.all_ids() if a == name or re.fullmatch(re.escape(name) + r"_\d+", a)],
                  key=lambda a: int(a.rsplit("_", 1)[1]) if a != name else 1)
    return have[-1] if have else None


def newest_person(head: str) -> str | None:
    best, when = None, ""
    for a in store.all_ids():
        try:
            r = store.load(a)
        except Exception:  # noqa: BLE001
            continue
        if (r.get("person") or {}).get("head_asset") == head and str(r.get("created", "")) >= when:
            best, when = a, str(r.get("created", ""))
    return best


def call(op: str, inp: dict, out: list) -> bool:
    t0 = time.time()
    say(f"--- {op} {json.dumps(inp)}")
    ans = ops.handle({"op": op, "who": WHO, "input": inp}, inline=True)
    row = {"op": op, "input": inp, "seconds": round(time.time() - t0, 1), "status": ans.get("status"),
           "message": ans.get("message"), "result": ans.get("result")}
    out.append(row)
    say(json.dumps(ans, default=str)[:4000])
    return ans.get("status") == "done"


def skin_layers(out: list) -> bool:
    sk = newest(subject().get("name", "head_subject1") + "_skin")
    if not sk:
        say("no skin asset: run the skin steps first")
        return False
    for op, extra in (("skin.layers", {}), ("skin.relief", {}), ("skin.states", {}), ("skin.pack", {"tier": "principal"}),
                      ("skin.gate", {})):
        if not call(op, {"asset": sk, **extra}, out):
            return False
    return True


def perform(out: list) -> bool:
    head = newest(subject().get("name", "head_subject1"))
    return call("perform.sing", {"asset": head}, out) and call("perform.gate", {"asset": head}, out)


def person(out: list) -> bool:
    name = subject().get("name", "head_subject1")
    pid = newest_person(newest(name)) or newest_person(name)
    if not pid:
        say("no person asset for this head: Phase 4's test makes it")
        return False
    rec = store.load(pid)
    ok = True
    if not any(s.get("op") == "body.surface" for s in store.live_stages(rec)):
        ok = call("body.surface", {"asset": pid}, out) and ok
    ok = call("person.deliver", {"asset": pid, "skin_asset": newest(name + "_skin")}, out) and ok
    ok = call("body.gate", {"asset": pid}, out) and ok
    return ok


def remesh(out: list) -> bool:
    name = subject().get("name", "head_subject1")
    pid = newest_person(newest(name)) or newest_person(name)
    if not pid:
        return False
    return call("body.surface", {"asset": pid, "route": "remesh"}, out) and call("body.gate", {"asset": pid}, out)


def _godot() -> str:
    from polysmith import gate
    return gate.godot_program()


def kit(out: list) -> bool:
    name = subject().get("name", "head_subject1")
    kit_dir = ROOT / "polysmith" / "export_kits" / "godot"
    proj = paths.ensure(paths.local() / "run" / "finish_kit_project")
    shutil.copy2(kit_dir / "test_project" / "project.godot", proj / "project.godot")
    shutil.copy2(kit_dir / "test_project" / "kit_test.gd", proj / "kit_test.gd")
    # the kit copied over the last run's copy (a game copies the kit's folder the same way; nothing is deleted)
    shutil.copytree(kit_dir, proj / "kit", ignore=shutil.ignore_patterns("test_project", "__pycache__"),
                    dirs_exist_ok=True)
    targets = []
    pid = newest_person(newest(name)) or newest_person(name)
    if pid:
        r = store.load(pid)
        d = next((store.stage_dir(r, s) for s in reversed(store.live_stages(r)) if s.get("op") == "person.deliver"), None)
        if d is not None:
            targets.append(("person", d / "model.glb", d / "perform.json", d / "line.wav"))
    sk = newest(name + "_skin")
    if sk:
        r = store.load(sk)
        d = next((store.stage_dir(r, s) for s in reversed(store.live_stages(r)) if s.get("op") == "skin.pack"), None)
        if d is not None:
            targets.append(("head", d / "model.glb", None, None))
    if not targets:
        say("nothing delivered or packed to test the kit on")
        return False
    ok = True
    exe = _godot()
    for label, glb, track, sound in targets:
        dest = paths.ensure(paths.local() / "run" / "finish_kit" / label)
        # build R, R0.3: the kit's test project draws through the shared scene, at the file's own scale
        from polysmith.look.texels import units_per_metre
        cmd = [exe, "--path", str(proj), "--rendering-method", "forward_plus", "--windowed", "--resolution", "320x180",
               "--script", "res://kit_test.gd", "--", "--glb", str(glb), "--out", str(dest), "--preset", "kit",
               "--units_per_metre", str(units_per_metre(glb))]
        if track is not None and track.is_file():
            cmd += ["--track", str(track)] + (["--sound", str(sound)] if sound is not None and sound.is_file() else [])
        say("--- kit test on the " + label + ": " + " ".join(cmd))
        t0 = time.time()
        try:
            from polysmith import engines     # the engine's user folders under local\ (nothing written to the system drive)
            p = subprocess.run(cmd, cwd=proj, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=1200, env=engines.child_env("godot"))
            code, log = p.returncode, (p.stdout or "") + (p.stderr or "")
        except subprocess.TimeoutExpired:
            code, log = None, "timed out after 20 minutes"
        (dest / "godot.log").write_text(log, encoding="utf-8")
        res = {}
        if (dest / "result.json").is_file():
            res = json.loads((dest / "result.json").read_text(encoding="utf-8"))
        try:                                   # R0.2 on the kit's own stills and its grey card
            from polysmith.look import picture
            res["picture"] = picture.judge_run(dest)
        except Exception as e:  # noqa: BLE001
            res["picture"] = {"error": str(e)}
        out.append({"op": "kit_test", "on": label, "glb": str(glb), "exit": code, "seconds": round(time.time() - t0, 1),
                    "status": "done" if code == 0 else "failed", "result": res, "folder": str(dest)})
        say(f"kit test on the {label}: exit {code}; {len(res.get('stills', []))} stills; errors {res.get('errors')}")
        ok = ok and code == 0
    return ok


def person_gate(out: list) -> bool:
    name = subject().get("name", "head_subject1")
    pid = newest_person(newest(name)) or newest_person(name)
    return bool(pid) and call("person.gate", {"asset": pid}, out)


def cast(out: list) -> bool:
    """H4: every delivered person on this computer (the newest of each name) side by side."""
    have = {}
    for a in store.all_ids():
        try:
            r = store.load(a)
        except Exception:  # noqa: BLE001
            continue
        if any(s.get("op") == "person.deliver" for s in store.live_stages(r)):
            key = re.sub(r"_\d+$", "", a)
            if str(r.get("created", "")) >= str(have.get(key, ("", ""))[1]):
                have[key] = (a, str(r.get("created", "")))
    ids = [v[0] for v in have.values()][:8]
    if len(ids) < 2:
        say(f"the cast sheet needs two delivered people; this computer has {len(ids)}")
        out.append({"op": "person.cast", "status": "skipped", "message": f"{len(ids)} delivered people"})
        return True
    return call("person.cast", {"assets": ids}, out)


def crowd(out: list) -> bool:
    """H2: a few crowd people from the delivered people (the operation's own default is a hundred)."""
    return call("recipe.person_crowd", {"count": 6, "name": "crowd"}, out)


STEPS = {"crowd": crowd, "skin_layers": skin_layers, "perform": perform, "person": person, "remesh": remesh, "kit": kit,
         "person_gate": person_gate, "cast": cast}


def main(argv: list[str]) -> int:
    paths.apply_env() if hasattr(paths, "apply_env") else None
    want = [a for a in argv if a in STEPS]
    if not want:
        say("steps: " + ", ".join(STEPS))
        return 2
    code = 0
    for w in want:
        out: list = []
        try:
            ok = STEPS[w](out)
        except Exception as e:  # noqa: BLE001 - one step's fault is written down, the .bat goes on
            import traceback
            say(traceback.format_exc())
            out.append({"op": w, "status": "error", "message": f"{type(e).__name__}: {e}"})
            ok = False
        (paths.ensure(paths.local() / "run") / f"finish_ops_{w}.json").write_text(
            json.dumps({"step": w, "ok": ok, "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "calls": out}, indent=1,
                       default=str), encoding="utf-8")
        code = code or (0 if ok else 1)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
