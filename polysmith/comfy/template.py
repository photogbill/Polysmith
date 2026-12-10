"""ComfyUI's own image-to-3D template (Comfy-Org workflow_templates, MIT: `3d_pixal3d_trellis2_image_to_model`) turned
into the request the running ComfyUI's /prompt door takes, with what that ComfyUI says its nodes take, so it follows
whatever version is installed. One switch picks TRELLIS.2 or Pixal3D; the model not wanted is cut out before the request
is sent, so it is never loaded (and need not even be on the disk).

Copied from RPG_Forge's forge/threed/template.py (proven at 1024 on a 16 GB card). What changed: the template's node ids
are read from the ability's field map (workflows/<ability>/map.json) instead of being fixed in the code, and the model
files and node types an ability needs are read from the template itself (each loader node names its file, the folder it
goes in and where it is published), pruned to the side of the switch the ability uses.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from .. import paths

TEMPLATE_NAME = "3d_pixal3d_trellis2_image_to_model.json"
MODELS = ("trellis2", "pixal3d")
WIDGET_TYPES = {"INT", "FLOAT", "STRING", "BOOLEAN", "COMBO", "COLOR", "LOAD_3D"}
CHOICE = "COMFY_DYNAMICCOMBO_V3"                                 # a choice that brings its own extra settings
SEED_WORDS = {"fixed", "increment", "decrement", "randomize"}
SKIP_TYPES = {"MarkdownNote", "Note"}


def workflows_dir() -> Path:
    return paths.root() / "workflows"


def template_path() -> Path:
    return workflows_dir() / "_comfy_templates" / TEMPLATE_NAME


def load(path: Path | None = None) -> dict:
    return json.loads(Path(path or template_path()).read_text(encoding="utf-8"))


def load_map(ability: str) -> dict:
    return json.loads((workflows_dir() / ability / "map.json").read_text(encoding="utf-8"))


def to_api(wf: dict, info: dict) -> dict:
    """A workflow as the ComfyUI page saves it -> the prompt its /prompt door takes."""
    links = {l[0]: l for l in wf["links"]}                       # id, from node, from slot, to node, to slot, type
    api: dict = {}
    for n in wf["nodes"]:
        typ = n["type"]
        if typ in SKIP_TYPES or n.get("mode", 0) in (2, 4):
            continue
        meta = info.get(typ)
        if meta is None:
            raise RuntimeError(f"this ComfyUI has no node called {typ} - is it up to date?")
        spec_all: dict = {}
        order: list[str] = []
        for part in ("required", "optional"):
            part_spec = meta.get("input", {}).get(part, {}) or {}
            spec_all.update(part_spec)
            names = (meta.get("input_order") or {}).get(part)
            order += list(names if names is not None else part_spec.keys())
        linked = {i["name"]: links[i["link"]] for i in n.get("inputs", []) if i.get("link") is not None}
        values = n.get("widgets_values")
        by_name = values if isinstance(values, dict) else None
        values = list(values) if isinstance(values, list) else []
        k = 0
        inputs: dict = {}
        for name in order:
            spec = spec_all.get(name) or ["*"]
            kind = spec[0]
            opts = spec[1] if len(spec) > 1 and isinstance(spec[1], dict) else {}
            is_widget = (isinstance(kind, list) or kind in WIDGET_TYPES) and not opts.get("forceInput")
            if kind == CHOICE:
                key = by_name.get(name) if by_name is not None else (values[k] if k < len(values) else None)
                if by_name is None and k < len(values):
                    k += 1
                option = next((o for o in opts.get("options", []) if o.get("key") == key), None)
                if option is None:
                    option = (opts.get("options") or [{"key": key, "inputs": {}}])[0]
                    key = option.get("key")
                inputs[name] = key
                for part in ("required", "optional"):             # the chosen option's own settings follow it
                    for sub, sub_spec in ((option.get("inputs") or {}).get(part) or {}).items():
                        sub_kind = sub_spec[0]
                        sub_opts = sub_spec[1] if len(sub_spec) > 1 and isinstance(sub_spec[1], dict) else {}
                        full = f"{name}.{sub}"
                        if full in linked:
                            inputs[full] = [str(linked[full][1]), linked[full][2]]
                        elif isinstance(sub_kind, list) or sub_kind in WIDGET_TYPES:
                            if by_name is not None:
                                inputs[full] = by_name.get(full, sub_opts.get("default"))
                            elif k < len(values):
                                inputs[full] = values[k]
                                k += 1
                            else:
                                inputs[full] = sub_opts.get("default")
            elif is_widget:
                if by_name is not None:
                    val = by_name.get(name, opts.get("default"))
                elif k < len(values):
                    val = values[k]
                    k += 1
                    if kind == "INT" and k < len(values) and isinstance(values[k], str) and values[k] in SEED_WORDS:
                        k += 1                                    # the page's "what to do with the seed next time"
                else:
                    val = opts.get("default")
                if name in linked:
                    inputs[name] = [str(linked[name][1]), linked[name][2]]
                elif val is not None:
                    inputs[name] = val
            elif name in linked:
                inputs[name] = [str(linked[name][1]), linked[name][2]]
        for name, l in linked.items():                            # a link the node's own list did not name
            inputs.setdefault(name, [str(l[1]), l[2]])
        api[str(n["id"])] = {"class_type": typ, "inputs": inputs}
    return api


def resolve_switches(api: dict) -> dict:
    """Take each switch out and wire what follows it straight to the side it is set to."""
    for _ in range(20):
        sw = next((i for i, n in api.items() if n["class_type"] == "ComfySwitchNode"), None)
        if sw is None:
            break
        ins = api[sw]["inputs"]
        val = ins.get("switch", False)
        if isinstance(val, list):
            val = api[val[0]]["inputs"].get("value", False)
        chosen = ins.get("on_true" if val else "on_false")
        if chosen is None:
            raise RuntimeError(f"switch {sw} has nothing on its {'true' if val else 'false'} side")
        for n in api.values():
            for key, v in n["inputs"].items():
                if isinstance(v, list) and len(v) == 2 and v[0] == sw:
                    n["inputs"][key] = list(chosen)
        del api[sw]
    return api


def prune(api: dict, keep: str) -> dict:
    """Only what the save node needs."""
    want, stack = set(), [keep]
    while stack:
        i = stack.pop()
        if i in want or i not in api:
            continue
        want.add(i)
        stack += [v[0] for v in api[i]["inputs"].values() if isinstance(v, list) and len(v) == 2 and isinstance(v[0], str)]
    return {i: n for i, n in api.items() if i in want}


TEXTURE_CONDITIONING = ("shape", "upsample")    # below 1024: whose conditioning the texture stage reads (forge BUILD 142)


def skip_upsample(api: dict, keep_conditioning: bool = False) -> dict:
    """A model at 512: Trellis2UpsampleStage takes 1024 and up only, so at 512 the cascade is left out. The first shape
    pass (already at 512) goes straight to the shape decoder and the texture stage, with the conditioning the upsample
    stage was given. With keep_conditioning the upsample stage stays, set to 1024, only for the conditioning it hands
    on; the second shape pass is still left out. (The forge's 2026-12-06 test and BUILD 142.)"""
    up = next((i for i, n in api.items() if n["class_type"] == "Trellis2UpsampleStage"), None)
    if up is None:
        raise RuntimeError("the image-to-3D template has no Trellis2UpsampleStage to leave out for a 512 model")
    ins = api[up]["inputs"]
    first, pos, neg = ins.get("shape_latent"), ins.get("positive"), ins.get("negative")
    second = next((i for i, n in api.items() if n["class_type"] == "KSampler"
                   and isinstance(n["inputs"].get("latent_image"), list) and n["inputs"]["latent_image"][0] == up), None)
    if not (isinstance(first, list) and isinstance(pos, list) and isinstance(neg, list)) or second is None:
        raise RuntimeError("the image-to-3D template's upsample stage is not wired as this was written for - no 512 model")
    swap = {(second, 0): first} if keep_conditioning else {(up, 0): pos, (up, 1): neg, (second, 0): first}
    if keep_conditioning:
        ins["target_resolution"] = 1024
    for i, n in api.items():
        if i in (up, second):
            continue
        for key, v in n["inputs"].items():
            if isinstance(v, list) and len(v) == 2 and (v[0], v[1]) in swap:
                n["inputs"][key] = list(swap[(v[0], v[1])])
    return api


def _check_map(nodes: dict, fields: dict) -> None:
    for role, f in fields.items():
        if "node" not in f:                     # a field set on every node of a type (the seed), not on one node
            continue
        nid, typ = f["node"], f.get("type")
        if nid not in nodes or (typ and nodes[nid]["type"] != typ):
            raise RuntimeError(f"the image-to-3D template is not the one the field map was written for "
                               f"(field {role}: node {nid} is not a {typ})")


def build_prompt(template: dict, info: dict, fmap: dict, image_name: str, resolution: int, faces: int, texture: int,
                 prefix: str, seed: int | None = None, texture_conditioning: str = "shape") -> dict:
    """The request for one picture through the ability the field map is for, at one resolution."""
    model = fmap["model"]
    if model not in MODELS:
        raise ValueError(f"unknown image-to-3D model {model!r}; Polysmith knows {', '.join(MODELS)}")
    wf = copy.deepcopy(template)
    nodes = {n["id"]: n for n in wf["nodes"]}
    fields = fmap["fields"]
    _check_map(nodes, fields)

    def put(role, value):
        f = fields[role]
        nodes[f["node"]]["widgets_values"][f.get("index", 0)] = value

    put("image", image_name)
    put("which_model", model == fmap.get("switch_true_model", "trellis2"))
    put("resolution", int(resolution))
    put("triangles", int(faces))
    put("texture_size", int(texture))
    put("out_prefix", prefix)
    if seed is not None:
        for n in wf["nodes"]:
            if n["type"] == fields["seed"].get("type", "KSampler"):
                n["widgets_values"][fields["seed"].get("index", 0)] = int(seed)
    api = resolve_switches(to_api(wf, info))
    if texture_conditioning not in TEXTURE_CONDITIONING:
        raise ValueError(f"texture_conditioning is one of {', '.join(TEXTURE_CONDITIONING)} (not {texture_conditioning!r})")
    if int(resolution) < 1024:
        api = skip_upsample(api, keep_conditioning=(texture_conditioning == "upsample"))
    return prune(api, str(fields["out_model"]["node"]))


# ---------------------------------------------------------------------- what an ability needs, read from the template

def _ui_needed(template: dict, keep: int, switch_value: bool) -> set[int]:
    """The node ids the save node depends on, following each switch to the side it is set to. Needs no ComfyUI."""
    nodes = {n["id"]: n for n in template["nodes"]}
    links = {l[0]: l for l in template["links"]}
    seen: set[int] = set()
    stack = [keep]
    while stack:
        nid = stack.pop()
        if nid in seen or nid not in nodes:
            continue
        seen.add(nid)
        n = nodes[nid]
        for i in n.get("inputs", []):
            if i.get("link") is None:
                continue
            if n["type"] == "ComfySwitchNode" and i["name"] in ("on_true", "on_false") \
                    and (i["name"] == "on_true") != switch_value:
                continue
            stack.append(links[i["link"]][1])
    return seen


def needs(template: dict, fmap: dict) -> dict:
    """{'node_types': [...], 'models': [{name, folder, url, node}]} for the ability the field map describes."""
    switch_value = fmap["model"] == fmap.get("switch_true_model", "trellis2")
    keep = _ui_needed(template, fmap["fields"]["out_model"]["node"], switch_value)
    nodes = {n["id"]: n for n in template["nodes"]}
    types = sorted({nodes[i]["type"] for i in keep} - SKIP_TYPES - {"ComfySwitchNode"})
    models = []
    for i in sorted(keep):
        for m in (nodes[i].get("properties") or {}).get("models") or []:
            models.append({"name": m.get("name"), "folder": m.get("directory"), "url": m.get("url"), "node": nodes[i]["type"]})
    return {"node_types": types, "models": models}


def node_types(template: dict | None = None) -> list[str]:
    """Every kind of node the template uses."""
    wf = template or load()
    return sorted({n["type"] for n in wf["nodes"] if n["type"] not in SKIP_TYPES})
