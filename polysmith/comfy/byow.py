"""Bring your own workflow (plan section 2): a person replaces an ability's shipped workflow with their own.

They build it in ComfyUI, export it in API format (the menu's Export (API)), and give the nodes Polysmith must find these
titles (right-click a node, Title):

    POLYSMITH_IMAGE        the LoadImage node the picture goes into                      (every ability but rigging)
    POLYSMITH_IMAGE_2      a second picture (picture.edit's reference), optional
    POLYSMITH_MESH         the node that loads the model to rig                          (rig.person, rig.thing)
    POLYSMITH_TEXT         the words of an edit                                           (picture.edit)
    POLYSMITH_SEED         the seed, optional
    POLYSMITH_RESOLUTION   the generation resolution, optional
    POLYSMITH_FACES        the triangle budget, optional
    POLYSMITH_TEXTURE      the texture size, optional
    POLYSMITH_OUT_MODEL    the node that saves the .glb (its filename_prefix is set)    (generation, rigging)
    POLYSMITH_OUT_IMAGE    the node that saves the picture (its filename_prefix is set)  (picture.edit, texture.upscale)

A title may name its field after a colon when the node's field is called something else: POLYSMITH_SEED:noise_seed.

A brought workflow is copied into local\\workflows\\<ability>\\<name>.json with a record beside it (<name>.meta.json) and
starts **unread** in the licence sense: its owner says what models and node packs are in it (say()), and until every one
is known and commercial-OK it blocks export as any unread tool does. Node packs known to carry the two NVIDIA libraries that
are for research only (nvdiffrast, nvdiffrec) are named when they are seen.

Nothing here sends a job. `build_prompt` makes the request a generation stage would send; generate.model uses it once its
one-line hook is in place (see the plan's Phase 7 Done note).
"""
from __future__ import annotations

import copy
import hashlib
import json
import random
import re
import shutil
from datetime import datetime
from pathlib import Path

from .. import paths, settings, store

ABILITIES = {
    "generate.trellis2": {"need": ["POLYSMITH_IMAGE", "POLYSMITH_OUT_MODEL"],
                          "may": ["POLYSMITH_SEED", "POLYSMITH_RESOLUTION", "POLYSMITH_FACES", "POLYSMITH_TEXTURE"]},
    "generate.pixal3d": {"need": ["POLYSMITH_IMAGE", "POLYSMITH_OUT_MODEL"],
                         "may": ["POLYSMITH_SEED", "POLYSMITH_RESOLUTION", "POLYSMITH_FACES", "POLYSMITH_TEXTURE"]},
    "picture.edit": {"need": ["POLYSMITH_IMAGE", "POLYSMITH_TEXT", "POLYSMITH_OUT_IMAGE"],
                     "may": ["POLYSMITH_IMAGE_2", "POLYSMITH_SEED"]},
    "texture.upscale": {"need": ["POLYSMITH_IMAGE", "POLYSMITH_OUT_IMAGE"], "may": []},
    "rig.person": {"need": ["POLYSMITH_MESH", "POLYSMITH_OUT_MODEL"], "may": ["POLYSMITH_SEED"]},
    "rig.thing": {"need": ["POLYSMITH_MESH", "POLYSMITH_OUT_MODEL"], "may": ["POLYSMITH_SEED"]},
}
FIELDS = {   # the field a titled node's value goes into, first that the node has
    "POLYSMITH_IMAGE": ["image"], "POLYSMITH_IMAGE_2": ["image"],
    "POLYSMITH_MESH": ["mesh_path", "file_path", "path", "mesh", "model_path", "glb_path", "file"],
    "POLYSMITH_TEXT": ["text", "prompt", "positive"],
    "POLYSMITH_SEED": ["seed", "noise_seed", "value"],
    "POLYSMITH_RESOLUTION": ["resolution", "size", "value"],
    "POLYSMITH_FACES": ["target_face_count", "face_count", "faces", "max_faces", "decimation_target", "target_faces",
                        "value"],
    "POLYSMITH_TEXTURE": ["texture_size", "texture_resolution", "resolution", "value"],
    "POLYSMITH_OUT_MODEL": ["filename_prefix"], "POLYSMITH_OUT_IMAGE": ["filename_prefix"],
}
MODEL_EXT = (".safetensors", ".gguf", ".ckpt", ".pt", ".pth", ".bin", ".onnx", ".sft")
NOT_FOR_COMMERCE = {   # words seen in a node's class or its pack's name -> the ledger entry that says why
    "nvdiffrast": "trellis2_nvidia_libs", "nvdiffrec": "trellis2_nvidia_libs",
}


class WorkflowError(store.StoreError):
    pass


def base() -> Path:
    return paths.local() / "workflows"


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", str(s).lower()).strip("_")[:40] or "workflow"


def titled(api: dict) -> dict[str, tuple[str, str | None]]:
    """{TITLE: (node id, field named after a colon or None)} for every POLYSMITH_ title."""
    out = {}
    for nid, nd in api.items():
        t = str(((nd or {}).get("_meta") or {}).get("title") or "").strip()
        if t.upper().startswith("POLYSMITH_"):
            name, _, field = t.partition(":")
            name = name.strip().upper()
            if name in out:
                raise WorkflowError(f"two nodes are titled {name} (nodes {out[name][0]} and {nid}); give it to one")
            out[name] = (str(nid), field.strip() or None)
    return out


def field_of(api: dict, title: str, nid: str, named: str | None) -> str:
    inputs = (api[nid] or {}).get("inputs") or {}
    if named:
        if named not in inputs:
            raise WorkflowError(f"{title}: node {nid} ({api[nid].get('class_type')}) has no field {named!r}; its fields are "
                                + ", ".join(inputs))
        return named
    for f in FIELDS.get(title, []):
        if f in inputs and not isinstance(inputs[f], list):          # a list is a link from another node: not a value
            return f
    raise WorkflowError(f"{title}: node {nid} ({api[nid].get('class_type')}) has none of the fields "
                        f"{', '.join(FIELDS.get(title, []))}; name the field after a colon in the title "
                        f"({title}:<field>). Its fields are " + ", ".join(inputs))


def read(path: Path) -> dict:
    try:
        api = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise WorkflowError(f"{path}: not a readable JSON file ({e})") from None
    if isinstance(api, dict) and ("nodes" in api and "links" in api):
        raise WorkflowError("this is ComfyUI's editor format, not its API format: in ComfyUI use Workflow > Export (API) "
                            "(turn on the developer options in its settings if that item is not there)")
    if not isinstance(api, dict) or not api or not all(isinstance(v, dict) and "class_type" in v for v in api.values()):
        raise WorkflowError("not a ComfyUI API-format workflow (each entry must be a node with class_type and inputs)")
    return api


def survey(api: dict, ability: str) -> dict:
    """What a workflow holds: the titles found and their fields, node types, model files named, and warnings."""
    if ability not in ABILITIES:
        raise WorkflowError(f"ability: one of {', '.join(ABILITIES)}")
    t = titled(api)
    spec = ABILITIES[ability]
    missing = [x for x in spec["need"] if x not in t]
    fields, problems = {}, []
    for title, (nid, named) in t.items():
        if title not in spec["need"] + spec["may"]:
            problems.append(f"{title} is not used by {ability} (it is left as it is)")
            continue
        try:
            fields[title] = {"node": nid, "class_type": api[nid].get("class_type"), "field": field_of(api, title, nid, named)}
        except WorkflowError as e:
            problems.append(str(e))
    models = sorted({v for nd in api.values() for v in (nd.get("inputs") or {}).values()
                     if isinstance(v, str) and v.lower().endswith(MODEL_EXT)})
    types = sorted({nd.get("class_type") for nd in api.values()})
    flagged = sorted({f"{ct} ({NOT_FOR_COMMERCE[w]})" for ct in types for w in NOT_FOR_COMMERCE if w in ct.lower()})
    return {"titles": fields, "missing_titles": missing, "problems": problems, "node_types": types, "models": models,
            "not_for_commercial_use": flagged, "nodes": len(api)}


def _meta_path(ability: str, name: str) -> Path:
    return base() / ability / f"{_slug(name)}.meta.json"


def _load_meta(ability: str, name: str) -> dict:
    p = _meta_path(ability, name)
    if not p.is_file():
        raise WorkflowError(f"no brought workflow {name!r} for {ability}; comfy.workflow_list shows them")
    return json.loads(p.read_text(encoding="utf-8"))


def _save_meta(m: dict) -> None:
    p = _meta_path(m["ability"], m["name"])
    paths.ensure(p.parent)
    if p.exists():                                     # the record it replaces is kept, never deleted
        hist = paths.ensure(p.parent / "_history")
        shutil.copyfile(p, hist / f"{p.stem}_{datetime.now():%Y%m%d-%H%M%S}.json")
    p.write_text(json.dumps(m, indent=1), encoding="utf-8")


def add(path: Path, ability: str, name: str, who: str, use: bool = True) -> dict:
    api = read(path)
    sv = survey(api, ability)
    if sv["missing_titles"]:
        raise WorkflowError(f"{ability} needs nodes titled {', '.join(sv['missing_titles'])} (docs\\WORKFLOWS.md shows how); "
                            f"found: {', '.join(sv['titles']) or 'none'}")
    bad = [p for p in sv["problems"] if "is not used by" not in p]
    if bad:
        raise WorkflowError("; ".join(bad))
    name = _slug(name or Path(path).stem)
    d = paths.ensure(base() / ability)
    to = d / f"{name}.json"
    if to.exists():                                    # a workflow of the same name is moved aside, never overwritten
        hist = paths.ensure(d / "_history")
        shutil.move(str(to), str(hist / f"{name}_{datetime.now():%Y%m%d-%H%M%S}.json"))
    shutil.copyfile(path, to)
    if use:
        for other in d.glob("*.meta.json"):
            m = json.loads(other.read_text(encoding="utf-8"))
            if m.get("in_use") and m.get("name") != name:
                m["in_use"] = False
                _save_meta(m)
    meta = {"ability": ability, "name": name, "file": f"local/workflows/{ability}/{name}.json",
            "from": str(path), "sha256": hashlib.sha256(to.read_bytes()).hexdigest(), "added": store.now(), "by": who,
            "in_use": bool(use), "ledger": "unread", "ledger_key": f"workflow:{ability}:{name}",
            "contents_said": [], **sv}
    if sv["not_for_commercial_use"]:
        meta["ledger"] = "not commercial-OK"
    _save_meta(meta)
    return {**meta, "said": ("it uses nodes known not to be for commercial use: " + ", ".join(sv["not_for_commercial_use"]))
            if sv["not_for_commercial_use"] else "entered as unread: say what is in it with comfy.workflow_say"}


def listing() -> dict:
    out = {}
    for ab in ABILITIES:
        rows = []
        for p in sorted((base() / ab).glob("*.meta.json")) if (base() / ab).is_dir() else []:
            try:
                rows.append(json.loads(p.read_text(encoding="utf-8")))
            except ValueError:
                continue
        out[ab] = rows
    return {"workflows": out, "folder": "local/workflows", "titles": {a: ABILITIES[a] for a in ABILITIES}}


def in_use(ability: str) -> dict | None:
    """The brought workflow to use for an ability, or None (the shipped one is used)."""
    d = base() / ability
    for p in sorted(d.glob("*.meta.json")) if d.is_dir() else []:
        try:
            m = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if m.get("in_use"):
            return m
    return None


def ledger_state(key: str) -> str:
    """For licences.check: a brought workflow's tool key ("workflow:<ability>:<name>") is "ok" only when its owner has
    said what is in it and every part is commercial-OK; otherwise "unread" or "not commercial-OK"."""
    try:
        _, ability, name = key.split(":", 2)
        return str(_load_meta(ability, name).get("ledger") or "unread")
    except (ValueError, WorkflowError, OSError):
        return "not in the ledger"


def say(ability: str, name: str, contents: list, who: str) -> dict:
    from .. import licences
    m = _load_meta(ability, name)
    if not isinstance(contents, list) or not contents:
        raise WorkflowError("contents: a list, one entry for each model file and node pack in the workflow")
    led = licences.load()
    rows, blocked = [], []
    for c in contents:
        c = dict(c or {})
        what = str(c.get("what") or "").strip()
        if not what:
            raise WorkflowError("each entry in contents names what it is (a model file or a node pack)")
        if c.get("ledger_key"):
            e = led["by_key"].get(str(c["ledger_key"]))
            if not e:
                raise WorkflowError(f"no ledger entry {c['ledger_key']!r}")
            row = {"what": what, "ledger_key": e["key"], "licence": e["licence"], "commercial_ok": e["commercial_ok"]}
        else:
            if not c.get("licence") or not c.get("read_at"):
                raise WorkflowError(f"{what}: give its licence as you read it and where you read it (read_at), or a "
                                    "ledger_key")
            ok = c.get("commercial_ok")
            row = {"what": what, "licence": str(c["licence"]), "read_at": str(c["read_at"]),
                   "commercial_ok": ok if ok in (True, False) else "unread", "read_on": store.now()[:10], "by": who}
        if row["commercial_ok"] is not True:
            blocked.append(what)
        rows.append(row)
    named = {r["what"].lower() for r in rows}
    unsaid = [x for x in m.get("models") or [] if not any(Path(x).name.lower() in n or n in x.lower() for n in named)]
    m["contents_said"] = rows
    m["ledger"] = ("not commercial-OK" if m.get("not_for_commercial_use") or any(r["commercial_ok"] is False for r in rows)
                   else "unread" if blocked or unsaid else "ok")
    m["said_at"], m["said_by"] = store.now(), who
    _save_meta(m)
    return {"ability": ability, "name": name, "ledger": m["ledger"], "blocking": blocked,
            "models_not_yet_said": unsaid}


def check(ability: str, name: str, connection: str = "") -> dict:
    """The workflow against a running ComfyUI's node list (nothing is sent): node types missing, model files a node's
    own list does not offer, and which node pack each node comes from."""
    from .api import Comfy
    from .connections import probe
    m = _load_meta(ability, name)
    api = read(paths.root() / m["file"])
    s = settings.load()
    conns = settings.all_connections(s)
    if connection:
        conns = [c for c in conns if c["name"] == connection]
        if not conns:
            raise WorkflowError(f"no connection named {connection!r}")
    conn = next((c for c in conns if probe(c, 2.0).get("up")), None)
    if not conn:
        return {"ability": ability, "name": name, "checked": False, "said": "no ComfyUI answered; start one and ask again"}
    info = Comfy(conn).object_info()
    missing_nodes = sorted({nd["class_type"] for nd in api.values() if nd["class_type"] not in info})
    missing_files, packs = [], {}
    for nid, nd in api.items():
        spec = info.get(nd["class_type"])
        if not spec:
            continue
        mod = str(spec.get("python_module") or "")
        if mod.startswith("custom_nodes."):
            packs.setdefault(mod.split(".", 1)[1], set()).add(nd["class_type"])
        req = {**((spec.get("input") or {}).get("required") or {}), **((spec.get("input") or {}).get("optional") or {})}
        for f, v in (nd.get("inputs") or {}).items():
            if isinstance(v, str) and v.lower().endswith(MODEL_EXT):
                opts = req.get(f, [None])[0]
                if isinstance(opts, list) and v not in opts:
                    missing_files.append(f"{v} (node {nid}, {nd['class_type']}.{f}: this ComfyUI does not have it)")
    flagged = sorted({f"{p} ({NOT_FOR_COMMERCE[w]})" for p in packs for w in NOT_FOR_COMMERCE if w in p.lower()})
    return {"ability": ability, "name": name, "checked": True, "connection": conn["name"],
            "missing_nodes": missing_nodes, "missing_files": missing_files,
            "node_packs": {k: sorted(v) for k, v in packs.items()},
            "not_for_commercial_use": sorted(set(flagged) | set(m.get("not_for_commercial_use") or [])),
            "fits": not missing_nodes and not missing_files}


def build_prompt(meta: dict, values: dict, seed: int | None = None) -> dict:
    """The request a stage sends with a brought workflow: `values` maps titles to what goes in them
    ({"POLYSMITH_IMAGE": "uploaded.png", "POLYSMITH_OUT_MODEL": "polysmith/gen_x", "POLYSMITH_FACES": 20000, ...}).
    Optional titles the workflow lacks are skipped; a needed one it lacks is refused."""
    api = copy.deepcopy(read(paths.root() / meta["file"]))
    fields = meta.get("titles") or survey(api, meta["ability"])["titles"]
    for title in ABILITIES[meta["ability"]]["need"]:
        if title not in fields:
            raise WorkflowError(f"the workflow has no node titled {title}")
    if seed is None:
        seed = random.randint(0, 2**31 - 1)
    values = {**values, "POLYSMITH_SEED": values.get("POLYSMITH_SEED", seed)}
    for title, v in values.items():
        f = fields.get(title)
        if f is None or v is None:
            continue
        api[f["node"]]["inputs"][f["field"]] = v
    return api
