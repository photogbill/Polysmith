"""Logging from the first line (rule 8): one log a day, logs\\polysmith_<date>.log, and one folder a run,
logs\\runs\\<stamp>_<name>\\ holding the command (command.json), everything it said (output.log) and its result
(result.json). Every command Polysmith runs from a .bat, the window or the connector is a run.

    with log.run("doctor", argv) as r:
        r.say("Blender found")          # to the console, the day's log and the run's own log
        r.result({"ok": True})          # written to result.json when the run ends
"""
from __future__ import annotations

import json
import logging
import os
import sys
import time
import traceback
from datetime import datetime, timedelta
from pathlib import Path

from . import paths

_DAY_HANDLER: logging.Handler | None = None
FMT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def local_now() -> datetime:
    """The computer's local time, whichever shell asks (build R, R0.1). On Windows it is the clock itself, and its offset
    from UTC is kept in local\\clock.json; a shell whose own clock says UTC (a Linux shell beside the same folders)
    reads that offset back, so every run's name and stamp is in the computer's own local time."""
    now = datetime.now()
    try:
        off = now.astimezone().utcoffset() or timedelta(0)
        f = paths.local() / "clock.json"
        if sys.platform == "win32":
            want = json.dumps({"utc_offset_minutes": int(off.total_seconds() // 60),
                               "about": "this computer's local time against UTC, for shells whose clock is UTC"})
            if not f.is_file() or f.read_text(encoding="utf-8") != want:
                paths.ensure(f.parent)
                f.write_text(want, encoding="utf-8")
            return now
        if off == timedelta(0) and f.is_file():
            m = int(json.loads(f.read_text(encoding="utf-8")).get("utc_offset_minutes", 0))
            return datetime.utcnow() + timedelta(minutes=m)
    except Exception:  # noqa: BLE001 - the shell's own clock, as before
        pass
    return now


def parent_run() -> str:
    """The run that started this one, handed down through the environment (finish_test sets POLYSMITH_PARENT_RUN), so a
    run can list only the runs it started, by id, never by time (build R, R0.1)."""
    return os.environ.get("POLYSMITH_PARENT_RUN", "")


def day_log_path(day: str | None = None) -> Path:
    return paths.logs() / f"polysmith_{day or time.strftime('%Y-%m-%d')}.log"


def setup(level: int = logging.INFO) -> logging.Logger:
    """The day's log. Safe to call more than once; a new day gets a new file on the next call."""
    global _DAY_HANDLER
    root = logging.getLogger("polysmith")
    root.setLevel(level)
    want = day_log_path()
    if _DAY_HANDLER is not None and Path(getattr(_DAY_HANDLER, "baseFilename", "")) != want:
        root.removeHandler(_DAY_HANDLER)
        _DAY_HANDLER.close()
        _DAY_HANDLER = None
    if _DAY_HANDLER is None:
        paths.ensure(paths.logs())
        _DAY_HANDLER = logging.FileHandler(want, encoding="utf-8")
        _DAY_HANDLER.setFormatter(logging.Formatter(FMT))
        root.addHandler(_DAY_HANDLER)
    return root


def get(name: str) -> logging.Logger:
    setup()
    return logging.getLogger("polysmith." + name)


def _slug(s: str) -> str:
    out = "".join(c if c.isalnum() or c in "-_." else "_" for c in s)
    return out[:60] or "run"


class Run:
    """One run: its own folder, its own log, and a result. Use as a context manager."""

    def __init__(self, name: str, argv: list | None = None, who: str = "", echo: bool = True):
        self.name = name
        self.argv = list(argv if argv is not None else sys.argv)
        self.who = who
        self.echo = echo
        self.started = local_now()
        self.id = f"{self.started.strftime('%Y%m%d-%H%M%S')}_{_slug(name)}_{os.getpid()}"
        self.folder = paths.ensure(paths.logs() / "runs" / self.id)
        self.log = get("run." + _slug(name))
        self._out = open(self.folder / "output.log", "a", encoding="utf-8", errors="replace")
        self._result: dict = {}
        self.t0 = time.time()
        (self.folder / "command.json").write_text(json.dumps({
            "id": self.id, "name": name, "argv": self.argv, "who": who, "cwd": os.getcwd(),
            "python": sys.executable, "polysmith_root": str(paths.root()),
            "started": self.started.isoformat(timespec="seconds"), "parent": parent_run()}, indent=1), encoding="utf-8")
        self.log.info("run %s started: %s", self.id, " ".join(map(str, self.argv)))

    def say(self, msg: str = "", level: int = logging.INFO) -> None:
        line = f"{time.strftime('%H:%M:%S')} {msg}"
        self._out.write(line + "\n")
        self._out.flush()
        self.log.log(level, msg)
        if self.echo:
            try:
                print(msg, flush=True)
            except UnicodeEncodeError:
                print(msg.encode("ascii", "replace").decode("ascii"), flush=True)

    def detail(self, msg: str) -> None:
        """Into the run's log and the day's log only, not the console."""
        self._out.write(f"{time.strftime('%H:%M:%S')}   {msg}\n")
        self._out.flush()
        self.log.debug(msg)

    def result(self, d: dict) -> None:
        self._result.update(d)

    def __enter__(self) -> "Run":
        return self

    def __exit__(self, kind, value, tb) -> bool:
        res = dict(self._result)
        res.setdefault("ok", kind is None)
        if kind is not None:
            res["error"] = f"{kind.__name__}: {value}"
            self._out.write("".join(traceback.format_exception(kind, value, tb)))
            self.log.error("run %s failed: %s: %s", self.id, kind.__name__, value)
        res["seconds"] = round(time.time() - self.t0, 2)
        res["finished"] = local_now().isoformat(timespec="seconds")
        (self.folder / "result.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
        self.log.info("run %s finished in %.1f s (ok=%s)", self.id, res["seconds"], res.get("ok"))
        self._out.close()
        return False


def run(name: str, argv: list | None = None, who: str = "", echo: bool = True) -> Run:
    return Run(name, argv, who, echo)
