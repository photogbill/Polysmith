"""Settings: defaults in the repository, this computer's own in local\\settings.json (git-ignored, never pushed).

Only what is in local\\settings.json changes anything; everything else is a default. Nothing here names a person, a
computer or a folder of anyone's: addresses and paths of one computer belong in local\\.

    {
      "connections": [                                  # ComfyUIs this computer may use; the defaults are tried as well
        {"name": "main", "url": "http://127.0.0.1:8188",
         "key": "",                                     # sent as X-API-Key (a hosted service)
         "api_prefix": "",                              # "/api" for Comfy Cloud
         "folder": "",                                  # the ComfyUI folder, only if it is on this computer
         "output_folder": "",                           # where it saves, if not <folder>\\output
         "start_command": [],                           # how a .bat may start it; empty = Polysmith never starts it
         "managed_elsewhere": false,                    # true: another program owns it; never started or stopped
         "lock_file": "",                               # a card lock file shared with another program
         "shares_card_with": [],                        # addresses of other ComfyUIs on the same card
         "holds_card_while_up": false},                 # true: while it answers at all, it holds the card
      ],
      "blender": "", "godot": "",                       # program paths; empty = look for them
      "comfy": {"wait_for_others": true, "free_after_heavy": true, "wait_minutes": 1440}
    }
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from . import paths

DEFAULT_ADDRESSES = [
    {"name": "default (portable or manual install)", "url": "http://127.0.0.1:8188", "default": True},
    {"name": "default (Desktop app)", "url": "http://127.0.0.1:8000", "default": True},
]

DEFAULTS: dict = {
    "connections": [],
    "blender": "",
    "godot": "",
    "search_folders": [],              # extra folders to look for Blender or the game engine in
    "comfy": {
        "wait_for_others": True,       # wait while someone else's jobs are in a ComfyUI's queue
        "free_after_heavy": True,      # ask ComfyUI to put its models away after a heavy job
        "wait_minutes": 24 * 60,       # how long a job waits for the card before it gives up
        "find_timeout": 3.0,           # seconds to wait for an answer when looking for a ComfyUI
    },
}

CONNECTION_FIELDS = {"name": "", "url": "", "key": "", "api_prefix": "", "folder": "", "output_folder": "",
                     "start_command": [], "managed_elsewhere": False, "lock_file": "",
                     "shares_card_with": [], "holds_card_while_up": False}


def file() -> Path:
    return paths.local() / "settings.json"


def _merge(a: dict, b: dict) -> dict:
    out = copy.deepcopy(a)
    for k, v in (b or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load(path: Path | None = None) -> dict:
    p = Path(path) if path else file()
    mine: dict = {}
    if p.exists():
        try:
            mine = json.loads(p.read_text(encoding="utf-8"))
        except ValueError as e:
            raise ValueError(f"{p} is not valid JSON ({e}); fix it or move it aside") from e
    s = _merge(DEFAULTS, mine)
    s["connections"] = [normal_connection(c) for c in s.get("connections") or []]
    s["_file"] = str(p)
    return s


def normal_connection(c: dict) -> dict:
    out = dict(CONNECTION_FIELDS)
    out.update({k: v for k, v in (c or {}).items() if v is not None})
    out["url"] = str(out["url"]).rstrip("/")
    if not out["name"]:
        out["name"] = out["url"]
    if isinstance(out.get("start_command"), str):
        out["start_command"] = [out["start_command"]] if out["start_command"] else []
    return out


def save(s: dict, path: Path | None = None) -> Path:
    """Write this computer's settings, all of them, so a person can read them in one place. The file it replaces is
    kept beside it as settings.json.previous."""
    p = Path(path) if path else file()
    paths.ensure(p.parent)
    clean = {k: v for k, v in s.items() if not k.startswith("_")}
    if p.exists():
        backup = p.with_suffix(".json.previous")
        backup.write_bytes(p.read_bytes())
    p.write_text(json.dumps(clean, indent=2), encoding="utf-8")
    return p


def all_connections(s: dict) -> list[dict]:
    """The connections in the settings, then the two default addresses unless already listed."""
    out = list(s.get("connections") or [])
    have = {c["url"] for c in out}
    for d in DEFAULT_ADDRESSES:
        if d["url"] not in have:
            out.append(normal_connection(d) | {"default": True})
    return out
