"""The project store: one folder an asset under work\\, its record (asset.json), its stages, its checkpoints.

    work\\<asset id>\\
        asset.json          the record (section 2 of the plan: "The asset record")
        in\\                 what it was made from, as given (never changed)
        stages\\<nn>_<op>\\   each stage's output (model.glb) and its run.json; a stage folder is never changed once written
        checkpoints\\<nnn>_<label>\\asset.json    the record as it was before a change
        marks\\              marks and what they were lifted onto (marks.py)
        looks\\              pictures made for a look (look.py); a cache, made again on demand
        gate\\               the gate's stills and measurements (gate.py)
        _moved\\             anything that would have been deleted (a stage rolled back, a mark cleared): moved here

Rules kept here (section 8 of the plan): every changing operation checkpoints first; nothing is deleted; every stage
records its operation, parameters, tool keys, input and output hashes, who ran it and when; an asset that used a tool
not marked commercial-OK is marked so and cannot be exported or handed on unless it is a `test only` asset, which can
never be exported at all.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
from pathlib import Path

from . import licences, log, paths

KINDS = ("prop", "piece", "vehicle", "creature", "person", "costume")     # costume: build F, H3
TIERS = ("crowd", "named", "principal", "film")
MODEL_TYPES = (".glb", ".gltf", ".fbx", ".obj", ".blend")
SIZE_KEYS = ("height", "width", "depth")


class StoreError(Exception):
    """A refusal with the reason in words."""


def now() -> str:
    """This computer's local time, whichever shell asks (log.local_now): one clock for every stamp."""
    return log.local_now().isoformat(timespec="seconds")


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", str(s).lower()).strip("_")[:40] or "asset"


def folder(aid: str) -> Path:
    if not re.fullmatch(r"[a-z0-9_]+", str(aid or "")):
        raise StoreError(f"no asset {aid!r} (an asset id is lower-case letters, digits and _)")
    return paths.work() / aid


def exists(aid: str) -> bool:
    try:
        return (folder(aid) / "asset.json").is_file()
    except StoreError:
        return False


def load(aid: str) -> dict:
    p = folder(aid) / "asset.json"
    if not p.is_file():
        raise StoreError(f"no asset {aid!r}; asset.list shows them")
    return json.loads(p.read_text(encoding="utf-8"))


def save(rec: dict) -> None:
    """Written whole beside its place, then moved in: a half-written record is never left."""
    p = folder(rec["id"]) / "asset.json"
    rec["updated"] = now()
    tmp = p.with_name(f"asset.json.{os.getpid()}.writing")
    tmp.write_text(json.dumps(rec, indent=1, default=str), encoding="utf-8")
    os.replace(tmp, p)


def all_ids() -> list[str]:
    w = paths.work()
    if not w.is_dir():
        return []
    return sorted(p.name for p in w.iterdir() if p.is_dir() and not p.name.startswith("_") and (p / "asset.json").is_file())


def summary(rec: dict) -> dict:
    cur = current_stage(rec)
    return {"id": rec["id"], "name": rec.get("name"), "kind": rec.get("kind"), "tier": rec.get("tier"),
            "stage": f"{cur['n']:02d}_{cur['op']}" if cur else None, "stages": len(live_stages(rec)),
            "gate": (rec.get("gate") or {}).get("state", "not run"), "test_only": bool(rec.get("test_only")),
            "exportable": exportable(rec)["ok"], "updated": rec.get("updated")}


# ------------------------------------------------------------------------------------------------ stages
def live_stages(rec: dict) -> list[dict]:
    return [s for s in rec.get("stages") or [] if not s.get("rolled_back")]


def current_stage(rec: dict) -> dict | None:
    st = live_stages(rec)
    return st[-1] if st else None


def stage_dir(rec: dict, st: dict) -> Path:
    return folder(rec["id"]) / "stages" / f"{st['n']:02d}_{st['op'].replace('.', '_')}"


def current_model(rec: dict) -> Path:
    st = current_stage(rec)
    if not st:
        raise StoreError(f"{rec['id']} has no model yet")
    p = stage_dir(rec, st) / "model.glb"
    if not p.is_file():
        raise StoreError(f"{rec['id']}: stage {st['n']:02d}_{st['op']} has no model.glb")
    return p


def find_stage(rec: dict, which) -> dict:
    """A stage by number (3), by folder name ("03_mesh_tidy"), or by operation ("mesh.tidy": the last live one)."""
    if which in (None, "", "current"):
        st = current_stage(rec)
        if not st:
            raise StoreError(f"{rec['id']} has no stage yet")
        return st
    s = str(which)
    for st in reversed(rec.get("stages") or []):
        if s == str(st["n"]) or s == f"{st['n']:02d}" or s == f"{st['n']:02d}_{st['op'].replace('.', '_')}" \
                or (s == st["op"] and not st.get("rolled_back")):
            return st
    raise StoreError(f"{rec['id']} has no stage {which!r}; its stages are "
                     + ", ".join(f"{x['n']:02d}_{x['op']}" + (" (rolled back)" if x.get("rolled_back") else "")
                                 for x in rec.get("stages") or []))


def model_of(rec: dict, which=None) -> Path:
    st = find_stage(rec, which)
    p = stage_dir(rec, st) / "model.glb"
    if not p.is_file():
        raise StoreError(f"{rec['id']}: stage {st['n']:02d}_{st['op']} has no model.glb")
    return p


def check_tools(rec: dict, tool_keys: list[str]) -> dict:
    """Refuse a tool that is not commercial-OK unless the asset is `test only` (section 8)."""
    res = licences.check(tool_keys)
    if not res["ok"] and not rec.get("test_only"):
        raise StoreError("this would use " + ", ".join(f"{k} ({why})" for k, why in res["blocked"])
                         + "; an asset made with it could not go into a game. Mark the asset `test only` to try it "
                           "anyway (it can then never be exported or handed on).")
    return res


def begin_stage(rec: dict, op: str, who: str, params: dict, tool_keys: list[str]) -> tuple[dict, Path]:
    """Checkpoint, then make the next stage's folder. Returns (the stage entry, its folder); call `finish_stage` after."""
    check_tools(rec, tool_keys)
    checkpoint(rec, f"before_{op}", who)
    n = max([s["n"] for s in rec.get("stages") or []] + [-1]) + 1
    prev = current_stage(rec)
    st = {"n": n, "op": op, "params": params, "tools": sorted(set(tool_keys)), "who": who, "started": now(),
          "input": None, "from_stage": prev["n"] if prev else None}
    if prev:
        try:
            st["input"] = {"file": f"stages/{prev['n']:02d}_{prev['op'].replace('.', '_')}/model.glb",
                           "sha256": prev.get("output", {}).get("sha256")}
        except Exception:  # noqa: BLE001
            pass
    d = stage_dir(rec, st)
    if d.exists():                                   # a stage number is never reused; a left-over folder is moved aside
        move_aside(rec["id"], d, "left_over_stage")
    paths.ensure(d)
    return st, d


def finish_stage(rec: dict, st: dict, run_id: str = "", result: dict | None = None) -> dict:
    d = stage_dir(rec, st)
    model = d / "model.glb"
    if not model.is_file():
        raise StoreError(f"stage {st['n']:02d}_{st['op']} wrote no model.glb")
    st["output"] = {"file": f"stages/{d.name}/model.glb", "sha256": sha256(model), "bytes": model.stat().st_size}
    st["finished"] = now()
    st["run"] = run_id
    if result is not None:
        st["result"] = result
    (d / "run.json").write_text(json.dumps(st, indent=1, default=str), encoding="utf-8")
    rec.setdefault("stages", []).append(st)
    for k in st.get("tools") or []:
        e = licences.entry(k)
        rec.setdefault("licences", {})[k] = (f"{e['name']}: {e['licence']}" if e else "not in the ledger")
    rec["gate"] = {"state": "not run", "note": "the model changed since the last gate run"} if rec.get("gate") else rec.get("gate")
    save(rec)
    return st


# ------------------------------------------------------------------------------------------------ checkpoints
def checkpoint(rec: dict, label: str, who: str) -> dict:
    """The record as it is now, kept. Stage folders never change once written, so the record is the whole state."""
    base = paths.ensure(folder(rec["id"]) / "checkpoints")
    n = len([p for p in base.iterdir() if p.is_dir()])
    cid = f"{n:03d}_{slug(label)}"
    d = paths.ensure(base / cid)
    cur = current_stage(rec)
    rec.setdefault("checkpoints", []).append({"id": cid, "label": label, "who": who, "at": now(),
                                              "stage": f"{cur['n']:02d}_{cur['op']}" if cur else None})
    save(rec)
    shutil.copyfile(folder(rec["id"]) / "asset.json", d / "asset.json")
    return rec["checkpoints"][-1]


def move_aside(aid: str, p: Path, why: str) -> Path:
    """Move instead of delete: into work\\<id>\\_moved\\<stamp>_<why>\\."""
    dest = paths.ensure(folder(aid) / "_moved" / f"{log.local_now():%Y%m%d-%H%M%S}_{slug(why)}")
    target = dest / p.name
    shutil.move(str(p), str(target))
    return target


def rollback(rec: dict, who: str, steps: int | None = None, to_stage=None) -> dict:
    """Put an earlier stage back: every live stage after it is marked rolled back and its folder moved to _moved\\.
    `steps=1` undoes the last stage; `to_stage` names the stage to return to (number, folder name or operation)."""
    live = live_stages(rec)
    if not live:
        raise StoreError(f"{rec['id']} has no stage to roll back")
    if to_stage not in (None, ""):
        target = find_stage(rec, to_stage)
        if target.get("rolled_back"):
            raise StoreError(f"stage {target['n']:02d}_{target['op']} was itself rolled back; pick a live one")
    else:
        k = int(steps or 1)
        if k >= len(live):
            raise StoreError(f"{rec['id']} has {len(live)} live stage(s); the first (what it was made from) stays, so at most "
                             f"{len(live) - 1} step(s) back")
        target = live[-1 - k]
    undo = [s for s in live if s["n"] > target["n"]]
    if not undo:
        return {"rolled_back": [], "current": f"{target['n']:02d}_{target['op']}", "note": "already there"}
    cp = checkpoint(rec, f"before_rollback_to_{target['n']:02d}", who)
    moved = []
    for s in undo:
        d = stage_dir(rec, s)
        to = move_aside(rec["id"], d, f"rolled_back_{d.name}") if d.exists() else None
        s["rolled_back"] = {"at": now(), "who": who, "moved_to": str(to.relative_to(folder(rec["id"]))) if to else None}
        moved.append(f"{s['n']:02d}_{s['op']}")
    rec.setdefault("history", []).append({"at": now(), "who": who, "did": "rollback", "to": f"{target['n']:02d}_{target['op']}",
                                          "undone": moved, "checkpoint": cp["id"]})
    rec["gate"] = {"state": "not run", "note": "rolled back since the last gate run"} if rec.get("gate") else rec.get("gate")
    save(rec)
    return {"rolled_back": moved, "current": f"{target['n']:02d}_{target['op']}", "checkpoint": cp["id"]}


# ------------------------------------------------------------------------------------------------ a new asset
def new_id(name: str) -> str:
    base = slug(name)
    for i in range(1, 1000):
        aid = base if i == 1 else f"{base}_{i}"
        if not (paths.work() / aid).exists():
            return aid
    raise StoreError("too many assets with that name")


def size_of(size) -> dict:
    """{"height": m} etc. from a dict, or a number (a height)."""
    if size in (None, "", {}):
        return {}
    if isinstance(size, (int, float)):
        return {"height": float(size)}
    out = {}
    for k, v in dict(size).items():
        if k not in SIZE_KEYS:
            raise StoreError(f"size: {k!r} is not one of {', '.join(SIZE_KEYS)} (metres)")
        if v not in (None, "", 0):
            out[k] = float(v)
            if not 0.001 <= out[k] <= 1000:
                raise StoreError(f"size: {k} {v} m is not a real size (1 mm to 1 km)")
    return out


def create(source: Path, name: str, kind: str, tier: str, size, who: str, test_only: bool = False,
           note: str = "", provenance: dict | None = None) -> dict:
    """The record and in\\ for a model from anywhere. The first stage (00_in, the model as given, as .glb) is made by the
    operation: a .glb is copied, anything else is converted by Blender."""
    source = Path(source)
    if not source.is_file():
        raise StoreError(f"no file at {source}")
    if source.suffix.lower() not in MODEL_TYPES:
        raise StoreError(f"{source.name}: Polysmith takes in {', '.join(MODEL_TYPES)}")
    if kind not in KINDS:
        raise StoreError(f"kind {kind!r} is not one of {', '.join(KINDS)}")
    if tier not in TIERS:
        raise StoreError(f"tier {tier!r} is not one of {', '.join(TIERS)}")
    aid = new_id(name or source.stem)
    d = paths.ensure(folder(aid))
    paths.ensure(d / "in")
    dst = d / "in" / source.name
    shutil.copyfile(source, dst)
    for side in (source.with_suffix(".prov.json"),):     # a model's own provenance travels with it
        if side.is_file():
            shutil.copyfile(side, d / "in" / side.name)
    rec = {"id": aid, "name": name or source.stem, "kind": kind, "tier": tier, "size_m": size_of(size),
           "axes": {"up": "+Y", "front": "+Z", "units": "metres"}, "test_only": bool(test_only),
           "created": now(), "created_by": who,
           "sources": [{"file": f"in/{source.name}", "sha256": sha256(dst), "bytes": dst.stat().st_size,
                        "from": str(source), "taken_in": now(), "provenance": provenance or {}}],
           "stages": [], "checkpoints": [], "marks": {}, "notes": [], "history": [], "licences": {},
           "gate": {"state": "not run"}}
    if note:
        rec["notes"].append({"at": now(), "who": who, "text": note})
    save(rec)
    return rec


def exportable(rec: dict) -> dict:
    """Whether the asset may be exported or handed on: never a test-only asset; never one whose history holds a tool that
    is not commercial-OK; and (from the gate) only once it has passed."""
    keys = sorted({k for s in live_stages(rec) for k in s.get("tools") or []})
    lic = licences.check(keys)
    why = []
    if rec.get("test_only"):
        why.append("it is a test-only asset")
    if not lic["ok"]:
        why.append("its history holds " + ", ".join(f"{k} ({w})" for k, w in lic["blocked"]))
    if (rec.get("gate") or {}).get("state") != "passed":
        why.append("it has not passed the gate")
    return {"ok": not why, "why": why, "tools": keys}


def note(rec: dict, text: str, who: str) -> dict:
    rec.setdefault("notes", []).append({"at": now(), "who": who, "text": str(text)[:4000]})
    save(rec)
    return rec["notes"][-1]


def recent(n: int = 20) -> list[dict]:
    out = []
    for aid in all_ids():
        try:
            out.append(summary(load(aid)))
        except Exception:  # noqa: BLE001
            continue
    out.sort(key=lambda r: r.get("updated") or "", reverse=True)
    return out[:n]


def wait_tick() -> None:
    time.sleep(0.05)
