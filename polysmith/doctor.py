"""doctor: everything Polysmith needs, checked and said plainly, with the exact fix for each gap. Reads only: it starts
no ComfyUI, sends no job, installs nothing. Its whole report is kept in the run's folder under logs\\runs\\.

    python -m polysmith doctor [--pretend-missing file1,file2] [--json]

--pretend-missing reads the real model lists of every ComfyUI and then treats the named files as absent, to show what
the report says when they are gone (nothing on the disk is touched).
"""
from __future__ import annotations

import importlib
import importlib.util
import json
import platform
import shutil
import sys

from . import engines, fetch, licences, log, paths, settings
from .comfy import abilities as ab
from .comfy import cardlock, connections

CORE = ["numpy", "scipy", "PIL", "trimesh", "pygltflib"]
OPTIONAL = ["xatlas", "coacd", "mediapipe"]


def _mods(names):
    out = {}
    for n in names:
        try:
            m = importlib.import_module(n)
            out[n] = getattr(m, "__version__", "present")
        except Exception as e:  # noqa: BLE001
            out[n] = None if isinstance(e, ImportError) else f"fails to load: {e}"
    return out


def run(argv: list[str]) -> int:
    pretend = set()
    if "--pretend-missing" in argv:
        i = argv.index("--pretend-missing") + 1
        if i < len(argv) and not argv[i].startswith("--"):
            pretend = {x.strip() for x in argv[i].split(",") if x.strip()}
        else:                                   # no list given: every file the generation abilities need
            from .comfy import connections as _c
            pretend = {m["name"] for m in _c.models_list({})}
    with log.run("doctor", ["doctor"] + argv) as r:
        s = settings.load()
        say = r.say
        bad = 0
        report: dict = {}

        say("== Polysmith doctor ==")
        say(f"Polysmith folder: {paths.root()}")
        say(f"Python {platform.python_version()} at {sys.executable}")
        if paths.WIN and paths.on_system_drive_or_profile(paths.root()):
            say("  ! Polysmith's folder is on the system drive or in the user's profile; move it to a work drive")
            bad += 1
        say(f"Caches and temporary files: {paths.cache()} and {paths.local() / 'tmp'}")
        say(f"Settings for this computer: {s['_file']}" + ("" if settings.file().exists() else " (none yet: defaults)"))
        core, opt = _mods(CORE), _mods(OPTIONAL)
        missing = [k for k, v in core.items() if not v or str(v).startswith("fails")]
        say("Python packages: " + ", ".join(f"{k} {v}" for k, v in core.items() if v and not str(v).startswith("fails")))
        if missing:
            bad += 1
            say(f"  ! missing: {', '.join(missing)} - run install.bat")
        for k, v in opt.items():
            if not v or str(v).startswith("fails"):
                say(f"  - optional {k}: {v or 'not installed'} (later stages use it; install.bat tries it)")
        in_venv = sys.prefix != sys.base_prefix
        torch_here = in_venv and importlib.util.find_spec("torch") is not None
        if not in_venv:
            say("  - not running in Polysmith's own environment (local\\venv): run install.bat")
        if torch_here:
            bad += 1
            say("  ! PyTorch is in Polysmith's environment; it must not be (heavy models stay in ComfyUI)")
        report["python"] = {"core": core, "optional": opt, "torch": torch_here}
        free = shutil.disk_usage(paths.root()).free / 2**30
        say(f"Free space on Polysmith's drive: {free:.0f} GB")

        say("")
        say("== Blender ==")
        b = engines.find_blender(s)
        report["blender"] = b
        if b["found"]:
            say(f"Blender {b['version']} at {b['path']}" + (f"  ! {b['note']}" if b.get("note") else ""))
            bad += 0 if b["ok"] else 1
        else:
            bad += 1
            say("  ! Blender not found. " + b["fix"])
        for t in b.get("tried", []):
            r.detail("blender tried: " + t)

        say("")
        say("== Game engine (Godot) ==")
        g = engines.find_godot(s)
        report["godot"] = g
        if g["found"]:
            say(f"Godot {g['version']} at {g['path']}" + (f"  ! {g['note']}" if g.get("note") else ""))
            if not g.get("console"):
                say("  - this is the windowed build; for headless runs on Windows the _console.exe beside it is better")
            bad += 0 if g["ok"] else 1
        else:
            bad += 1
            say("  ! Godot not found. " + g["fix"])
        for t in g.get("tried", []):
            r.detail("godot tried: " + t)

        say("")
        say("== ComfyUI ==")
        if pretend:
            say(f"(pretending these files are missing: {', '.join(sorted(pretend))})")
        res = connections.check_all(s, pretend_missing=pretend, keep_in=r.folder)
        report["comfy"] = json.loads(connections.summary_json(res))
        for f in res["found"]:
            if not f["up"]:
                say(f"{f['name']} ({f['url']}): not answering" + ("" if f.get("default") else f" - {f.get('error', '')}"))
                continue
            say(f"{f['name']} ({f['url']}): ComfyUI {f.get('version')}, {f.get('gpu')}, "
                f"{f.get('vram_gb')} GB graphics memory ({f.get('vram_free_gb')} free), {f.get('ram_gb')} GB memory, "
                f"Python {f.get('python')}, answered in {f.get('answer_seconds')} s"
                + (" - managed by another program: Polysmith never starts or stops it" if f.get("managed_elsewhere") else ""))
            if f.get("error"):
                say(f"  ! {f['error']}")
                continue
            for name, chk in res["abilities"].get(f["name"], {}).items():
                if chk["state"] == ab.NO_WORKFLOW:
                    continue                                  # listed once below, never as a fault
                line = f"    {name:18} {chk['state'].upper()}"
                if chk.get("preset"):
                    line += f" (starting preset {chk['preset']})"
                say(line)
                for fix in chk.get("fixes", []):
                    say(f"        fix: {fix}")
                if chk.get("note"):
                    say(f"        note: {chk['note']}")
            for a, probs in (res["workflow_fit"].get(f["name"]) or {}).items():
                if res["abilities"][f["name"]][a]["state"] == "ready":
                    say(f"    shipped workflow for {a}: " + ("fits this ComfyUI's nodes" if not probs else "DOES NOT FIT"))
                    for p in probs[:12]:
                        say(f"        {p}")
                    bad += 1 if probs else 0
        if not any(f["up"] for f in res["found"]):
            say("No ComfyUI answered at any address. Polysmith still works: every stage that is not generative runs "
                "without one.")
        say("")
        say("Where each ability goes:")
        for a, c in res["routes"].items():
            if ab.ABILITIES[a].get("no_workflow"):
                continue
            say(f"    {a:18} -> {c or 'nowhere yet'}")
        for a, spec in ab.ABILITIES.items():
            if spec.get("no_workflow"):
                say(f"    {a:18}    {ab.NO_WORKFLOW} ({spec['workflow_later']})")
        if res["stages_off"]:
            say("Switched off until a ComfyUI can do them:")
            for o in res["stages_off"]:
                say(f"    {o['stage']}: needs {' or '.join(o['needs'])}" + (f" ({o['alternative']})" if o["alternative"] else ""))
        else:
            say("No stage is switched off.")

        say("")
        say("== Card lock ==")
        lock_files = [c["lock_file"] for c in s.get("connections") or [] if c.get("lock_file")]
        if not lock_files:
            say("No card lock file is set (only needed when another program on this computer drives the same card).")
        for lf in dict.fromkeys(lock_files):
            st = cardlock.state(lf)
            report.setdefault("locks", {})[lf] = st
            say(f"{lf}: " + (f"held by {st['holder']} since {st['since']} (heartbeat {st['beat_age']} s ago)" if st["held"]
                             else "free" + (" (a stale holder's file is there and would be taken over)" if st.get("stale") else "")))

        say("")
        say("== Licence ledger ==")
        sm = licences.summary()
        report["licences"] = sm
        say(f"{sm['entries']} entries: {sm['commercial_ok']} commercial-OK, {sm['not']} not, {sm['unread']} unread")
        if sm["unread_in_phases_1_to_3"]:
            bad += 1
            say("  ! unread among the tools Phases 1 to 3 use: " + ", ".join(sm["unread_in_phases_1_to_3"]))
        else:
            say("No unread entry among the tools Phases 1 to 3 use.")
        if sm["texts_missing"]:
            say("  - licence texts not saved yet (fetch.bat saves them): " + ", ".join(sm["texts_missing"]))

        say("")
        say("== Templates ==")
        for name in fetch.all_templates():
            st = fetch.template_status(name)
            report.setdefault("templates", {})[name] = st
            say(f"{name}: " + ("fetched" if st["complete"] else f"{st['files_present']} of {st['files_listed']} files - run fetch.bat")
                + ("" if st["licence_file_beside"] in (True, None) else "  ! its licence file is missing"))

        say("")
        say(("All checks passed." if not bad else f"{bad} thing(s) need attention (marked !)."))
        say(f"This report is kept in {r.folder / 'output.log'}")
        r.result({"problems": bad, "report": report})
        if "--json" in argv:
            print(json.dumps(report, indent=1, default=str))
    return 0 if not bad else 1
