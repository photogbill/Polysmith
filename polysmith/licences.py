"""The licence ledger (section 11 of docs/BUILD_PLAN.md): polysmith/licences.json, one entry a tool, model, template or
library, as read at its source. `unread` blocks export exactly as `false` does. An asset whose history holds any key that
is not commercial-OK cannot be exported for a game (`check`).
"""
from __future__ import annotations

import json
from pathlib import Path

from . import paths

LEDGER = Path(__file__).with_name("licences.json")


def load(path: Path | None = None) -> dict:
    d = json.loads(Path(path or LEDGER).read_text(encoding="utf-8"))
    d["by_key"] = {e["key"]: e for e in d["entries"]}
    return d


def entry(key: str, ledger: dict | None = None) -> dict | None:
    return (ledger or load())["by_key"].get(key)


def check(keys, ledger: dict | None = None) -> dict:
    """{'ok': bool, 'blocked': [(key, why)], 'lines': [...], 'credits': [...]} for the tool keys of one asset."""
    led = ledger or load()
    blocked, lines, credits = [], [], []
    for k in keys:
        if not k:
            continue
        if k.startswith("workflow:"):                  # a brought workflow: its own record says what its owner said
            from .comfy import byow
            st = byow.ledger_state(k)
            lines.append(f"{k}: a brought workflow, {st}")
            if st != "ok":
                blocked.append((k, st))
            continue
        e = led["by_key"].get(k)
        if e is None:
            blocked.append((k, "not in the ledger"))
            lines.append(f"{k}: not recorded")
            continue
        lines.append(f"{e['name']}: {e['licence']}" + (f" ({e['conditions']})" if e.get("conditions") else ""))
        if e.get("commercial_ok") is not True:
            blocked.append((k, "unread" if e.get("commercial_ok") == "unread" else "not commercial-OK"))
        if "credit" in (e.get("conditions") or "").lower():
            credits.append(f"{e['name']}: {e['conditions']}")
    return {"ok": not blocked, "blocked": blocked, "lines": lines, "credits": credits}


def unread(ledger: dict | None = None, phases: set[int] | None = None) -> list[dict]:
    led = ledger or load()
    out = [e for e in led["entries"] if e.get("commercial_ok") == "unread"]
    if phases is not None:
        out = [e for e in out if set(e.get("phases") or []) & phases]
    return out


def texts_missing(ledger: dict | None = None) -> list[str]:
    """Entries that name a saved licence text which is not on the disk."""
    led = ledger or load()
    return [e["key"] for e in led["entries"] if e.get("text_file") and not (paths.root() / e["text_file"]).exists()]


def summary(ledger: dict | None = None) -> dict:
    led = ledger or load()
    n = {"entries": len(led["entries"]), "commercial_ok": 0, "not": 0, "unread": 0}
    for e in led["entries"]:
        v = e.get("commercial_ok")
        n["commercial_ok" if v is True else "unread" if v == "unread" else "not"] += 1
    n["unread_in_phases_1_to_3"] = [e["key"] for e in unread(led, {1, 2, 3})]
    n["texts_missing"] = texts_missing(led)
    return n
