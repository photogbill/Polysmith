"""The job queue: long work (a Blender run, the gate) is a job, so a call returns at once with its id and the work goes on
after it. One worker takes the jobs in order, one at a time; any face (the connector, the window, the command line) that
queues a job starts the worker if none is running, and the worker stops by itself after a quiet spell.

    work\\_jobs\\pending\\<id>.json  ->  running\\  ->  done\\ or failed\\        (a job file is moved, never deleted)
    local\\run\\worker.json          the worker's process id and heartbeat

A job's answer is the same answer the operation gives when it runs at once (ops.handle), kept in its file.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from . import log, paths

STATES = ("pending", "running", "done", "failed")
IDLE_EXIT_SECONDS = 180
BEAT_STALE_SECONDS = 90
WIN = sys.platform == "win32"


def base() -> Path:
    b = paths.work() / "_jobs"
    for s in STATES:
        paths.ensure(b / s)
    return b


def _write(p: Path, d: dict) -> None:
    tmp = p.with_name(p.name + f".{os.getpid()}.writing")
    tmp.write_text(json.dumps(d, indent=1, default=str), encoding="utf-8")
    os.replace(tmp, p)


def submit(op: str, inp: dict, who: str, asset: str = "", note: str = "") -> dict:
    jid = f"{datetime.now():%Y%m%d-%H%M%S}_{op.replace('.', '_')}_{os.getpid() % 10000:04d}{int(time.time() * 1000) % 1000:03d}"
    job = {"id": jid, "op": op, "input": inp, "who": who, "asset": asset or inp.get("asset", ""), "note": note,
           "state": "pending", "queued": datetime.now().isoformat(timespec="seconds")}
    _write(base() / "pending" / f"{jid}.json", job)
    log.get("jobs").info("job %s queued: %s by %s", jid, op, who)
    started = ensure_worker()
    return {**job, "worker": started}


def find(jid: str) -> tuple[str, Path] | tuple[None, None]:
    for s in STATES:
        p = base() / s / f"{jid}.json"
        if p.is_file():
            return s, p
    return None, None


def get(jid: str) -> dict | None:
    s, p = find(jid)
    if not p:
        return None
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return {"id": jid, "state": s, "note": "the job file is being written; ask again"}
    d["state"] = s
    if s == "pending":
        ahead = sorted(x.stem for x in (base() / "pending").glob("*.json"))
        d["place_in_line"] = ahead.index(jid) + 1 if jid in ahead else None
        d["running_now"] = [x.stem for x in (base() / "running").glob("*.json")]
    return d


def counts() -> dict:
    return {s: len(list((base() / s).glob("*.json"))) for s in STATES}


def recent(n: int = 20) -> list[dict]:
    rows = []
    for s in STATES:
        for p in (base() / s).glob("*.json"):
            rows.append((p.stem, s))
    rows.sort(reverse=True)
    out = []
    for jid, s in rows[:n]:
        d = get(jid) or {}
        out.append({"id": jid, "state": s, "op": d.get("op"), "asset": d.get("asset"), "who": d.get("who"),
                    "queued": d.get("queued"), "finished": d.get("finished"),
                    "status": (d.get("answer") or {}).get("status")})
    return out


# ------------------------------------------------------------------------------------------------ the worker
def _worker_file() -> Path:
    return paths.ensure(paths.local() / "run") / "worker.json"


def _pid_alive(pid: int) -> bool:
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


def worker_state() -> dict:
    try:
        w = json.loads(_worker_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"running": False}
    live = _pid_alive(int(w.get("pid") or 0)) and time.time() - float(w.get("beat") or 0) < BEAT_STALE_SECONDS
    return {**w, "running": bool(live)}


def ensure_worker() -> bool:
    """Start the worker if none is running. Returns True when one was started now."""
    if worker_state().get("running"):
        return False
    py = paths.ROOT / "local" / "venv" / ("Scripts/python.exe" if WIN else "bin/python")
    exe = str(py) if py.exists() else sys.executable
    env = paths.env_for_children()
    env["POLYSMITH_ROOT"] = str(paths.root())
    env["PYTHONPATH"] = str(paths.ROOT) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    kw: dict = {"cwd": str(paths.ROOT), "env": env, "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL}
    if WIN:
        kw["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000 | 0x00004000   # DETACHED, NEW_GROUP, NO_WINDOW, BELOW_NORMAL
    else:
        kw["start_new_session"] = True
    subprocess.Popen([exe, "-m", "polysmith", "worker"], **kw)
    for _ in range(40):                    # a moment for it to say it is there, so a second call does not start another
        if worker_state().get("running"):
            break
        time.sleep(0.1)
    return True


def _beat(extra: dict | None = None) -> None:
    w = {"pid": os.getpid(), "beat": time.time(), "since": _SINCE, **(extra or {})}
    _write(_worker_file(), w)


_SINCE = datetime.now().isoformat(timespec="seconds")


def worker(idle_exit: float = IDLE_EXIT_SECONDS) -> int:
    """Take the oldest pending job, run it, keep its answer; stop after `idle_exit` seconds with nothing to do."""
    st = worker_state()
    if st.get("running") and int(st.get("pid") or 0) != os.getpid():
        print(f"a worker is already running (process {st.get('pid')})")
        return 0
    from . import ops
    lg = log.get("worker")
    lg.info("worker %d started", os.getpid())
    quiet_since = time.time()
    while True:
        _beat()
        pend = sorted((base() / "pending").glob("*.json"))
        if not pend:
            if time.time() - quiet_since > idle_exit:
                lg.info("worker %d: nothing to do for %d s; stopping", os.getpid(), idle_exit)
                try:
                    w = json.loads(_worker_file().read_text(encoding="utf-8"))
                    if int(w.get("pid") or 0) == os.getpid():
                        _write(_worker_file(), {**w, "beat": 0, "stopped": datetime.now().isoformat(timespec="seconds")})
                except (OSError, ValueError):
                    pass
                return 0
            time.sleep(1.0)
            continue
        p = pend[0]
        run_p = base() / "running" / p.name
        try:
            os.replace(p, run_p)
        except OSError:
            time.sleep(0.2)
            continue
        job = json.loads(run_p.read_text(encoding="utf-8"))
        job["started"] = datetime.now().isoformat(timespec="seconds")
        job["worker"] = os.getpid()
        _write(run_p, job)
        _beat({"job": job["id"]})
        lg.info("worker: job %s (%s) started", job["id"], job["op"])
        import threading
        stop = threading.Event()

        def beating():
            while not stop.wait(15):
                _beat({"job": job["id"]})
        th = threading.Thread(target=beating, daemon=True)
        th.start()
        try:
            ans = ops.handle({"op": job["op"], "input": job.get("input") or {}, "who": job.get("who") or "",
                              "job": job["id"]}, inline=True)
        except Exception as e:  # noqa: BLE001
            ans = ops.error("internal", f"{type(e).__name__}: {e}", "the job's run folder under logs\\runs has the whole of it")
        stop.set()
        job["answer"] = ans
        job["finished"] = datetime.now().isoformat(timespec="seconds")
        ok = ans.get("status") == "done"
        dest = base() / ("done" if ok else "failed") / p.name
        _write(run_p, job)
        os.replace(run_p, dest)
        lg.info("worker: job %s %s", job["id"], "done" if ok else f"failed: {ans.get('message', '')[:200]}")
        quiet_since = time.time()
