"""Build R: one worker at a time, truly (polysmith/jobs.py's worker lock). Two workers once ran side by side after a
hand-over; the lock is held by the operating system for a worker's whole life, so a second can never take a job while
the first is inside one, and a worker handed over to waits until the old one has ended."""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

HOLD = ("import sys, time; sys.path.insert(0, %r); from polysmith import jobs; "
        "print('took' if jobs._try_lock(keep=True) else 'refused', flush=True); time.sleep(float(sys.argv[1]))")


def _holder(seconds: float):
    p = subprocess.Popen([sys.executable, "-c", HOLD % str(ROOT), str(seconds)], stdout=subprocess.PIPE, text=True)
    return p, p.stdout.readline().strip()


def test_a_second_worker_cannot_take_the_lock_while_the_first_holds_it():
    from polysmith import jobs
    a, said = _holder(4)
    assert said == "took"
    b, said_b = _holder(0)
    assert said_b == "refused"                      # a second worker beside a live one is refused
    assert jobs.worker_busy()                       # and a session queuing a job sees a worker at work
    b.wait()
    a.wait()
    assert not jobs.worker_busy()                   # let go when the holder ends


def test_the_worker_handed_over_to_waits_for_the_old_one():
    a, said = _holder(2)
    assert said == "took"
    t0 = time.time()
    code = ("import sys, time; sys.path.insert(0, %r); from polysmith import jobs\n"
            "t0 = time.time()\n"
            "while not jobs._try_lock(keep=True):\n"
            "    time.sleep(0.2)\n"
            "print(round(time.time() - t0, 1))") % str(ROOT)
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30).stdout.strip()
    a.wait()
    assert float(out) >= 1.0 and time.time() - t0 < 20, out        # it waited for the old one, then took over


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from _quick import run
    sys.exit(run(globals()))
