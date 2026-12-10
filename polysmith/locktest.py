"""The card lock tested against the other program that shares it (the Phase 0 lock test).

    python -m polysmith lock-test [--lock <file>] [--wait-minutes 60] [--hold 10] [--watch 120]

1. Says who holds the lock now.
2. Waits its turn (the other program keeps the card until its job is done), then takes the lock, exactly as the other
   program's own code does, and holds it for a few seconds while beating it.
3. While holding it, reads the lock as the other program would: it must say Polysmith holds the card.
4. Gives the lock back (renamed to <name>.released, as the other program does) and checks it is gone.
5. Watches for a while to see the other program take the card again, which shows it honoured the wait.

Nothing else is touched: no ComfyUI is started, stopped or sent a job.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from . import log, settings
from .comfy import cardlock


def _arg(argv, name, default):
    return argv[argv.index(name) + 1] if name in argv else default


def run(argv: list[str]) -> int:
    s = settings.load()
    lf = _arg(argv, "--lock", next((c["lock_file"] for c in s.get("connections") or [] if c.get("lock_file")), ""))
    wait_min = float(_arg(argv, "--wait-minutes", 60))
    hold = float(_arg(argv, "--hold", 10))
    watch = float(_arg(argv, "--watch", 120))
    with log.run("lock_test", ["lock-test"] + argv) as r:
        if not lf:
            r.say("No card lock file is set. Put \"lock_file\" on a connection in local\\settings.json, or pass --lock <file>.")
            r.result({"ok": False, "why": "no lock file"})
            return 1
        lf = Path(lf)
        steps = []

        def step(name, ok, detail=""):
            steps.append({"step": name, "ok": ok, "detail": detail})
            r.say(f"  [{'pass' if ok else 'FAIL'}] {name}" + (f" - {detail}" if detail else ""))

        r.say(f"== card lock test: {lf} ==")
        before = cardlock.state(lf)
        other_running = bool(before.get("held"))
        r.say("Now: " + (f"held by {before['holder']} since {before['since']}" if before.get("held") else "free"))
        holder = f"Polysmith lock test {time.strftime('%H%M%S')}"
        t0 = time.time()
        waits = []

        def note(msg):
            waits.append(msg)
            r.say("  " + msg)
        lock = cardlock.CardLock(lf, holder, wait_minutes=wait_min, poll=2.0, log=note)
        try:
            lock.acquire()
        except cardlock.CardBusy as e:
            step("take the lock", False, str(e))
            r.result({"ok": False, "steps": steps})
            return 1
        waited = time.time() - t0
        step("take the lock", True, f"after {waited:.0f} s" + (" (waited for the other program's job to finish)" if waited > 3 else ""))
        try:
            d = cardlock.read(lf) or {}
            step("the file says Polysmith holds it", d.get("holder") == holder and d.get("pid") == os.getpid(),
                 json.dumps({k: d.get(k) for k in ("holder", "pid", "host", "since")}))
            st = cardlock.state(lf)
            step("read as the other program reads it: held, by us", bool(st.get("held")) and st.get("holder") == holder)
            beat0 = float(d.get("beat", 0))
            end = time.time() + hold
            lock._last = 0                     # beat at once, then as usual
            while time.time() < end:
                lock.beat()
                time.sleep(1)
            beat1 = float((cardlock.read(lf) or {}).get("beat", 0))
            step("heartbeat written while holding", beat1 > beat0, f"{beat1 - beat0:.1f} s newer")
        finally:
            lock.release()
        released = lf.with_suffix(".released")
        rel = cardlock.read(released) or {}
        step("given back: lock file gone", not lf.exists() or (cardlock.read(lf) or {}).get("holder") != holder)
        step("given back the same way the other program does (renamed to .released)", rel.get("holder") == holder,
             str(released))
        taken_back = None
        if watch > 0:
            r.say(f"Watching {watch:.0f} s for the other program to take the card again ...")
            t1 = time.time()
            while time.time() - t1 < watch:
                st = cardlock.state(lf)
                if st.get("held") and st.get("holder") != holder:
                    taken_back = {"after_seconds": round(time.time() - t1), "holder": st.get("holder")}
                    break
                time.sleep(2)
            if taken_back:
                step("the other program took the card again after we gave it back", True,
                     f"{taken_back['holder']} after {taken_back['after_seconds']} s")
            else:
                r.say("  (the other program did not take the card in that time: its queue may have nothing waiting)")
        ok = all(x["ok"] for x in steps)
        r.say("")
        r.say(("LOCK TEST PASSED" if ok else "LOCK TEST FAILED")
              + ("" if other_running or taken_back or waited > 3 else
                 " - but the other program was not using the card during the test; run it again while its queue runs"))
        r.say(f"Report: {r.folder / 'output.log'}")
        r.result({"ok": ok, "steps": steps, "waited_seconds": round(waited), "other_was_holding": other_running,
                  "taken_back": taken_back, "waits": waits})
        return 0 if ok else 1
