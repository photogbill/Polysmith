"""One lock on the graphics card, shared with any other program on this computer that honours the same file.

Copied from RPG_Forge's forge/threed/cardlock.py, protocol unchanged, so the two can share one card:

  * the lock is a small JSON file: {"holder", "pid", "host", "since", "beat"} (beat = seconds since 1970);
  * it is taken by creating the file exclusively (O_CREAT | O_EXCL);
  * a holder beats at most every 30 s; one that has not beaten for 15 minutes, or whose process is gone (same host),
    is taken over, and the takeover is logged;
  * it is given back by renaming the file to <name>.released (a rename needs no delete permission), and only by the
    process and holder that took it.

What is wider than the forge's: the path is any file the settings name (a connection's `lock_file`), and "is someone
else on the card without the lock" is a function given by the caller (Polysmith asks every connection that shares the
card whether its queue holds work), instead of the forge's two fixed ComfyUI addresses.

    with CardLock(path, "polysmith generate.model a1b2") as lock:
        ... lock.beat() while waiting on ComfyUI ...
"""
from __future__ import annotations

import json
import os
import socket
import time
from pathlib import Path
from typing import Callable

STALE_AFTER = 15 * 60          # seconds without a heartbeat before a holder is taken to be gone
BEAT_EVERY = 30


class CardBusy(TimeoutError):
    """The card did not come free in time."""


def read(path: Path) -> dict | None:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _pid_alive(pid: int) -> bool | None:
    """True/False when it can be told on this computer; None when it can't."""
    try:
        if os.name == "nt":
            import ctypes
            h = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))      # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return False
            code = ctypes.c_ulong()
            ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
            ctypes.windll.kernel32.CloseHandle(h)
            return code.value == 259                                             # STILL_ACTIVE
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except Exception:  # noqa: BLE001
        return None


def state(path: Path, stale_after: float = STALE_AFTER) -> dict:
    """Who holds the card now: {held, holder, since, beat_age, stale, pid}."""
    d = read(Path(path))
    if not d:
        return {"held": False}
    age = time.time() - float(d.get("beat", 0))
    stale = age > stale_after
    if not stale and d.get("host") == socket.gethostname() and d.get("pid"):
        alive = _pid_alive(int(d["pid"]))
        stale = alive is False
    return {"held": not stale, "holder": d.get("holder"), "since": d.get("since"), "beat_age": round(age), "stale": stale,
            "pid": d.get("pid"), "host": d.get("host")}


class CardLock:
    def __init__(self, path: Path, holder: str, wait_minutes: float = 24 * 60, poll: float = 5.0,
                 stale_after: float = STALE_AFTER, log: Callable[[str], None] | None = None,
                 others_busy: Callable[[], str] | None = None):
        self.path = Path(path)
        self.holder = holder
        self.wait = wait_minutes * 60
        self.poll = poll
        self.stale_after = stale_after
        self.log = log
        self.others_busy = others_busy or (lambda: "")
        self.held = False
        self._last = 0.0
        self.waited = 0.0

    def _say(self, msg: str) -> None:
        if self.log:
            self.log(msg)

    def _write(self, d: dict) -> None:
        tmp = self.path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(d), encoding="utf-8")
        os.replace(tmp, self.path)

    def _try(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        me = {"holder": self.holder, "pid": os.getpid(), "host": socket.gethostname(),
              "since": time.strftime("%Y-%m-%d %H:%M:%S"), "beat": time.time()}
        try:
            fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            st = state(self.path, stale_after=self.stale_after)
            if st.get("held"):
                return False
            old = read(self.path) or {}
            self._say(f"the card lock held by {old.get('holder', '?')} has had no heartbeat for {st.get('beat_age', '?')} s "
                      "(or its process is gone) - taking it over")
            self._write(me)
            time.sleep(0.2)
            got = read(self.path) or {}
            return got.get("pid") == me["pid"] and got.get("holder") == self.holder
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(me))
        return True

    def acquire(self) -> "CardLock":
        t0 = time.time()
        told = 0.0
        while True:
            if self._try():
                busy = self.others_busy()
                if not busy:
                    self.held = True
                    self._last = time.time()
                    self.waited = time.time() - t0
                    self._say(f"the graphics card is ours ({self.holder})"
                              + (f" after waiting {self.waited / 60:.0f} min" if self.waited > 60 else ""))
                    return self
                self._release_file()
            else:
                st = state(self.path, stale_after=self.stale_after)
                busy = f"{st.get('holder', 'someone')} has it (since {st.get('since', '?')})"
            if time.time() - t0 > self.wait:
                raise CardBusy(f"the graphics card did not come free in {self.wait / 60:.0f} minutes: {busy}")
            if time.time() - told > 300:
                self._say(f"waiting for the graphics card - {busy}")
                told = time.time()
            time.sleep(self.poll)

    def beat(self) -> None:
        """Call while working (cheap: writes at most every BEAT_EVERY seconds)."""
        if self.held and time.time() - self._last >= BEAT_EVERY:
            d = read(self.path) or {}
            if d.get("pid") == os.getpid() and d.get("holder") == self.holder:
                d["beat"] = time.time()
                self._write(d)
            self._last = time.time()

    def _release_file(self) -> None:
        d = read(self.path) or {}
        if d.get("pid") == os.getpid() and d.get("holder") == self.holder:
            try:
                os.replace(self.path, self.path.with_suffix(".released"))      # a rename needs no delete permission
            except OSError:
                pass

    def release(self) -> None:
        if self.held:
            self._release_file()
            self.held = False
            self._say(f"the graphics card is free again ({self.holder})")

    def __enter__(self) -> "CardLock":
        return self.acquire()

    def __exit__(self, *exc) -> None:
        self.release()
