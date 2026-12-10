"""Finding Blender and the game engine (Godot), and asking each for its version. Nothing is installed or changed.

Where each is looked for, in order: the path in local\\settings.json; the program on PATH; the usual install folders
for this system; any folder in settings "search_folders". A program found is asked `--version` only, with its user
folders pointed inside local\\ so even that leaves nothing on the system drive.
"""
from __future__ import annotations

import glob
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import paths

WIN = sys.platform == "win32"
MAC = sys.platform == "darwin"
BLENDER_MIN = (4, 2)           # Polysmith's Blender scripts must run on 4.2 as well as the newest
GODOT_MIN = (4, 4)             # the gate needs SpringBoneSimulator3D (4.4 and later)


def child_env(kind: str) -> dict:
    """The environment a Blender or Godot run gets: caches, temporary files and user folders under local\\."""
    e = paths.env_for_children()
    home = paths.local() / "home" / kind
    e["APPDATA"] = str(home / "AppData" / "Roaming")
    e["LOCALAPPDATA"] = str(home / "AppData" / "Local")
    if kind == "blender":
        e["BLENDER_USER_RESOURCES"] = str(home / "user")
        for k in [k for k in e if k.upper() == "OCIO" or k.upper().startswith(("BLENDER_SYSTEM", "OCIO_"))]:
            e.pop(k, None)                         # a colour config meant for another Blender is never passed on
    for k in ("APPDATA", "LOCALAPPDATA", "TEMP"):
        Path(e[k]).mkdir(parents=True, exist_ok=True)
    return e


def _candidates_blender(s: dict) -> list[str]:
    out = []
    if s.get("blender"):
        out.append(s["blender"])
    for name in ("blender", "blender.exe"):
        w = shutil.which(name)
        if w:
            out.append(w)
    if WIN:
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", "")):
            if base:
                out += sorted(glob.glob(os.path.join(base, "Blender Foundation", "Blender*", "blender.exe")), reverse=True)
        steam = os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Steam", "steamapps",
                             "common", "Blender", "blender.exe")
        out.append(steam)
    elif MAC:
        out.append("/Applications/Blender.app/Contents/MacOS/Blender")
    for d in s.get("search_folders") or []:
        out += sorted(glob.glob(os.path.join(d, "**", "blender.exe" if WIN else "blender"), recursive=True))[:5]
    return _dedupe(out)


def _candidates_godot(s: dict) -> list[str]:
    out = []
    if s.get("godot"):
        out.append(s["godot"])
    for name in ("godot", "godot4", "godot.exe", "godot4.exe"):
        w = shutil.which(name)
        if w:
            out.append(w)
    pat = "Godot_v4*console.exe" if WIN else "Godot_v4*"
    for d in s.get("search_folders") or []:
        out += sorted(glob.glob(os.path.join(d, "**", pat), recursive=True), reverse=True)[:5]
    if MAC:
        out.append("/Applications/Godot.app/Contents/MacOS/Godot")
    return _dedupe(out)


def _is_file(p: str) -> bool:
    try:
        return Path(p).is_file()
    except OSError:                       # not readable from here (another system's path, no permission)
        return False


def _dedupe(xs: list[str]) -> list[str]:
    seen, out = set(), []
    for x in xs:
        k = os.path.normcase(os.path.abspath(x))
        if k not in seen:
            seen.add(k)
            out.append(x)
    return out


def _version(cmd: list[str], env: dict, timeout: float = 90) -> tuple[int, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                           env=env, cwd=str(paths.local()))
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired:
        return -1, f"no answer in {timeout:.0f} s"
    except OSError as e:
        return -2, str(e)


def find_blender(s: dict) -> dict:
    tried = []
    for exe in _candidates_blender(s):
        if not _is_file(exe):
            tried.append(f"{exe} (not there)")
            continue
        code, text = _version([exe, "--factory-startup", "--version"], child_env("blender"))
        m = re.search(r"Blender\s+(\d+)\.(\d+)(?:\.(\d+))?", text)
        if code == 0 and m:
            v = tuple(int(x) for x in m.groups() if x is not None)
            ok = v[:2] >= BLENDER_MIN
            return {"found": True, "path": exe, "version": ".".join(map(str, v)), "ok": ok,
                    "note": "" if ok else f"older than {'.'.join(map(str, BLENDER_MIN))}; Polysmith's scripts need 4.2 or later",
                    "tried": tried}
        tried.append(f"{exe} (answered {code}: {text.strip()[:160]})")
    return {"found": False, "tried": tried,
            "fix": "install Blender 4.2 or later (https://www.blender.org/download/), or put its path in "
                   "local\\settings.json as \"blender\""}


def find_godot(s: dict) -> dict:
    tried = []
    for exe in _candidates_godot(s):
        if not _is_file(exe):
            tried.append(f"{exe} (not there)")
            continue
        code, text = _version([exe, "--headless", "--version"], child_env("godot"))
        m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?\.([a-z0-9]+)", text)
        if code == 0 and m:
            v = tuple(int(x) for x in m.groups()[:3] if x is not None)
            ok = v[:2] >= GODOT_MIN
            return {"found": True, "path": exe, "version": text.strip().splitlines()[-1][:80], "ok": ok,
                    "console": "console" in Path(exe).name.lower() or not WIN,
                    "note": "" if ok else f"older than {'.'.join(map(str, GODOT_MIN))}; the gate needs 4.4 or later",
                    "tried": tried}
        tried.append(f"{exe} (answered {code}: {text.strip()[:160]})")
    return {"found": False, "tried": tried,
            "fix": "install Godot 4.4 or later, standard build (https://godotengine.org/download/), and put the path of "
                   "its console program in local\\settings.json as \"godot\" (or add its folder to \"search_folders\")"}
