"""Blender run as a program, one script a run (section 2 of the plan). The turns are copied from RPG_Forge's
forge/blenderrun.py: at most `blender.at_once` Blender runs go at one time (2 if unset); a run that finds them all taken
says so and waits its turn.

    blender --background --factory-startup --python-exit-code 1 --python blender\\<script>.py -- --out <folder> <args>

Each run has its own folder (given): command.json, Blender's whole output (blender.log) and result.json, which the script
writes itself. A script also prints one line `POLYSMITH_RESULT {json}`; that line is read when result.json is missing.
Blender's user folders are under local\\home\\blender (engines.child_env), so a run leaves nothing on the system drive or
in the user's profile, and preferences are never saved (--factory-startup). Runs start below normal priority. A run here
does not take the graphics card's lock: Workbench renders are small; anything heavy takes the card itself.
"""
from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from . import engines, log, paths, settings

WIN = sys.platform == "win32"
SCRIPTS = paths.ROOT / "blender"
RESERVE_SECONDS = 120


class BlenderError(Exception):
    pass


_FOUND: dict = {}


def program(s: dict | None = None) -> str:
    s = s or settings.load()
    p = s.get("blender") or ""
    if p and engines._is_file(p):
        return p
    if "path" not in _FOUND:
        _FOUND.update(engines.find_blender(s))
    if not _FOUND.get("found"):
        raise BlenderError("Blender was not found. " + (_FOUND.get("fix") or ""))
    return _FOUND["path"]


def command(script: str, args: list, out: Path, exe: str) -> list[str]:
    sp = Path(script)
    if not sp.is_absolute():
        sp = SCRIPTS / sp
    return [exe, "--background", "--factory-startup", "--python-exit-code", "1", "--python", str(sp), "--",
            "--out", str(out)] + [str(a) for a in args]


# ------------------------------------------------------------------------------------------------ turns (from the forge)
def _turns_dir() -> Path:
    return paths.ensure(paths.local() / "run" / "blender")


@contextlib.contextmanager
def _locked(base: Path):
    f = open(base / "_turns.lock", "a+b")
    try:
        if WIN:
            import msvcrt
            for _ in range(600):
                try:
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(0.05)
            else:
                raise BlenderError("could not take the Blender turns lock in 30 s")
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        try:
            if WIN:
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        f.close()


def _read(base: Path) -> list[dict]:
    try:
        return [x for x in json.loads((base / "_turns.json").read_text(encoding="utf-8")).get("turns", []) if isinstance(x, dict)]
    except (OSError, ValueError):
        return []


def _write(base: Path, turns: list[dict]) -> None:
    tmp = base / f"_turns.json.{os.getpid()}.writing"
    tmp.write_text(json.dumps({"turns": turns, "written": datetime.now().isoformat(timespec="seconds")}, indent=1),
                   encoding="utf-8")
    os.replace(tmp, base / "_turns.json")


def alive(pid: int) -> bool:
    if not pid:
        return False
    if WIN:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True,
                             creationflags=0x08000000).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _live(turns: list[dict]) -> list[dict]:
    t0 = time.time()
    return [t for t in turns if (int(t.get("pid") or 0) and alive(int(t["pid"])))
            or (not int(t.get("pid") or 0) and t0 - float(t.get("at") or 0) < RESERVE_SECONDS)]


def take_turn(rid: str, who: str, limit: int, wait_minutes: float, say) -> None:
    base = _turns_dir()
    deadline = time.time() + wait_minutes * 60
    told = False
    while True:
        with _locked(base):
            live = _live(_read(base))
            if len(live) < limit:
                _write(base, live + [{"id": rid, "pid": 0, "who": who, "at": time.time(),
                                      "since": datetime.now().isoformat(timespec="seconds")}])
                return
        if not told:
            say(f"blender: {len(live)} Blender run(s) already going (at most {limit} at once); {rid} waits its turn")
            told = True
        if time.time() >= deadline:
            raise BlenderError(f"no Blender turn came free in {wait_minutes:g} min")
        time.sleep(3)


def _set_pid(rid: str, pid: int | None) -> None:
    base = _turns_dir()
    with _locked(base):
        turns = _read(base)
        turns = [t for t in turns if t.get("id") != rid] if pid is None else turns
        for t in turns:
            if t.get("id") == rid:
                t["pid"] = int(pid or 0)
        _write(base, turns)


# ------------------------------------------------------------------------------------------------ one run
def run(script: str, args: list, out: Path, name: str = "", who: str = "", minutes: float = 20, say=None) -> dict:
    """Run one script and wait for it. Returns the script's result (a dict). Raises BlenderError with the end of
    Blender's output when the script failed."""
    say = say or (lambda m: None)
    s = settings.load()
    exe = program(s)
    out = paths.ensure(Path(out))
    cmd = command(script, args, out, exe)
    rid = f"{datetime.now():%Y%m%d-%H%M%S}_{name or Path(script).stem}_{os.getpid()}"
    b = s.get("blender_runs") or {}
    take_turn(rid, who or name, max(1, int(b.get("at_once", 2))), float(b.get("turn_wait_minutes", 30)), say)
    (out / "command.json").write_text(json.dumps({"command": cmd, "started": datetime.now().isoformat(timespec="seconds"),
                                                  "who": who}, indent=1), encoding="utf-8")
    flags = (0x00004000 | 0x08000000) if WIN else 0      # BELOW_NORMAL_PRIORITY_CLASS | CREATE_NO_WINDOW
    t0 = time.time()
    with open(out / "blender.log", "w", encoding="utf-8", errors="replace") as lf:
        try:
            p = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, cwd=str(out), env=engines.child_env("blender"),
                                 creationflags=flags)
        except OSError as e:
            _set_pid(rid, None)
            raise BlenderError(f"Blender could not be started: {e}")
        _set_pid(rid, p.pid)
        try:
            code = p.wait(timeout=minutes * 60)
        except subprocess.TimeoutExpired:
            p.kill()
            code = -1
        finally:
            _set_pid(rid, None)
    secs = round(time.time() - t0, 1)
    text = (out / "blender.log").read_text(encoding="utf-8", errors="replace")
    res = None
    if (out / "result.json").is_file():
        try:
            res = json.loads((out / "result.json").read_text(encoding="utf-8"))
        except ValueError:
            res = None
    if res is None:
        for line in reversed(text.splitlines()):
            if line.startswith("POLYSMITH_RESULT "):
                try:
                    res = json.loads(line[len("POLYSMITH_RESULT "):])
                except ValueError:
                    pass
                break
    log.get("blender").info("blender %s: exit %s in %.1f s (%s)", Path(script).name, code, secs, out)
    if code != 0 or res is None or res.get("error"):
        tail = "\n".join(text.splitlines()[-30:])
        why = (res or {}).get("error") or ("no answer in time" if code == -1 else f"exit {code}")
        raise BlenderError(f"the Blender script {Path(script).name} failed ({why}). Its whole output: {out / 'blender.log'}\n"
                           f"{tail[-2500:]}")
    res["_seconds"] = secs
    return res
