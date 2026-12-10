"""install: Polysmith's own small Python environment (local\\venv), run by install.bat after it has made the venv.

Steps, each safe to run again: pip brought up to date; the core packages (requirements.txt; a failure stops the
install); each optional package (requirements-optional.txt) tried on its own, and one that cannot be installed on this
computer is named, not fatal; a check that PyTorch did not come in with anything; a first local\\settings.json when
there is none. Every line pip prints goes to the run's log. Every cache is under local\\cache.
"""
from __future__ import annotations

import subprocess
import sys

from . import log, paths, settings


def pip(r, args: list[str], timeout: int = 3600) -> int:
    cmd = [sys.executable, "-m", "pip"] + args
    r.say("$ pip " + " ".join(args))
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                         errors="replace", env=paths.env_for_children(), cwd=str(paths.root()))
    assert p.stdout is not None
    for line in p.stdout:
        line = line.rstrip()
        if line:
            r.detail(line)
            if line.startswith(("Successfully", "ERROR", "Requirement already satisfied: " + args[-1].split(">")[0])):
                r.say("   " + line[:200])
    return p.wait(timeout=timeout)


def reqs(name: str) -> list[str]:
    out = []
    for line in (paths.root() / name).read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.append(line)
    return out


def main() -> int:
    paths.apply_env()
    with log.run("install", ["install"]) as r:
        if sys.prefix == sys.base_prefix:
            r.say("This must run inside Polysmith's own environment (install.bat makes it). Nothing was installed.")
            r.result({"ok": False})
            return 1
        r.say(f"Python {sys.version.split()[0]} in {sys.prefix}")
        pip(r, ["install", "--upgrade", "pip"])
        if pip(r, ["install"] + reqs("requirements.txt")) != 0:
            r.say("! The core packages could not be installed; the lines above and the run's log say why.")
            r.result({"ok": False, "stage": "core"})
            return 1
        r.say("Core packages installed.")
        missing = []
        for req in reqs("requirements-optional.txt"):
            if pip(r, ["install", req]) != 0:
                missing.append(req)
                r.say(f"- {req} could not be installed on this computer (a later stage needs it; nothing now does)")
        probe = subprocess.run([sys.executable, "-c", "import importlib.util,sys;sys.exit(0 if importlib.util.find_spec('torch') else 1)"],
                               env=paths.env_for_children())
        if probe.returncode == 0:
            r.say("! PyTorch came into Polysmith's environment with something; it must not be there. Tell Claude which "
                  "package brought it (pip show torch: Required-by).")
            r.result({"ok": False, "stage": "torch"})
            return 1
        if not settings.file().exists():
            settings.save(settings.load())
            r.say(f"Made {settings.file()} with the defaults (the ComfyUI addresses, Blender and the engine are found "
                  "by doctor; put anything it cannot find there).")
        r.result({"ok": True, "optional_missing": missing})
        r.say("Install done.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
