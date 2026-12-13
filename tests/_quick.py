"""Runs a test file's test_ functions without pytest (finish_test and test_all run each test file as a script):
tmp_path is a fresh folder under local/run/quick_tests, monkeypatch undoes itself. Exit 1 when any fails."""
from __future__ import annotations

import inspect
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class _Patch:
    def __init__(self):
        self.undo = []

    def setattr(self, obj, name, value):
        self.undo.append((obj, name, getattr(obj, name)))
        setattr(obj, name, value)

    def done(self):
        for obj, name, value in reversed(self.undo):
            setattr(obj, name, value)


def run(ns: dict) -> int:
    base = ROOT / "local" / "run" / "quick_tests"
    base.mkdir(parents=True, exist_ok=True)
    bad = 0
    for name, fn in sorted((k, v) for k, v in ns.items() if k.startswith("test_") and callable(v)):
        kw, mp, tmp = {}, _Patch(), None
        params = inspect.signature(fn).parameters
        if "tmp_path" in params:
            tmp = Path(tempfile.mkdtemp(prefix=name[:40] + "_", dir=base))
            kw["tmp_path"] = tmp
        if "monkeypatch" in params:
            kw["monkeypatch"] = mp
        try:
            fn(**kw)
            print(f"ok    {name}", flush=True)
        except Exception:  # noqa: BLE001
            bad += 1
            print(f"FAIL  {name}\n{traceback.format_exc()}", flush=True)
        finally:
            mp.done()
            # a tmp_path folder is kept under local/run/quick_tests for a look (git-ignored; nothing deleted)
    print(f"{bad} failed" if bad else "all passed")
    return 1 if bad else 0
