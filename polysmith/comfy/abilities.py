"""Abilities: each thing Polysmith can ask a ComfyUI to do, with what it needs. A ComfyUI is checked against each one and
marked ready, nearly (with the exact gap and its fix) or not here. An ability goes to the first connection that is
ready for it, so generation can be on one ComfyUI and rigging on another, or all on one.

The two generation abilities read what they need from the shipped workflow itself: every loader node in ComfyUI's
template names its file, the model folder it goes in and where it is published, so the list follows the template.
"""
from __future__ import annotations

import re

from . import template as tpl

MIN_VERSION_3D = (0, 34, 0)          # ComfyUI's own TRELLIS.2 and Pixal3D nodes arrived in 0.34.0

ABILITIES: dict[str, dict] = {
    "generate.trellis2": {
        "used_by": ["generate.model"], "what": "a picture to a 3D model with TRELLIS.2 (things, people)",
        "min_version": MIN_VERSION_3D, "from_workflow": True,
    },
    "generate.pixal3d": {
        "used_by": ["generate.model"], "what": "a picture to a 3D model with Pixal3D (buildings)",
        "min_version": MIN_VERSION_3D, "from_workflow": True,
    },
    "picture.edit": {
        "used_by": ["hair.flow (optional)"], "what": "a picture-editing model (the hair lab's 'strands made clear' pictures)",
        "node_types": ["UNETLoader", "CLIPLoader", "VAELoader", "ReferenceLatent"],
        "any_model": {"folder": "diffusion_models", "pattern": r"klein|kontext|qwen[-_]?image[-_]?edit|flux[-_.]?2",
                      "say": "a picture-editing model (for example FLUX.2 [klein]) in models/diffusion_models"},
        "workflow_later": "its workflow ships with the hair lab (Phase 3)",
        "licence_keys": ["comfyui", "flux2_klein_4b"],
    },
    "texture.upscale": {
        "used_by": ["mesh.texture_up (optional)"], "what": "an upscale model for texture maps",
        "node_types": ["UpscaleModelLoader", "ImageUpscaleWithModel"],
        "any_model": {"folder": "upscale_models", "pattern": r".", "say": "any upscale model in models/upscale_models"},
        "workflow_later": "its workflow ships with the object lane (Phase 5)",
        "licence_keys": ["comfyui"],
        "note": "the upscale model's own licence is recorded when it is used",
    },
    "rig.person": {
        "used_by": ["body.rig"], "what": "a skeleton and weights for a person (Make-It-Animatable)",
        "node_types": ["UniRigLoadMesh", "MIALoadModel", "MIAAutoRig"],
        "pack": "the ComfyUI-UniRig node pack (it fetches its own model files)",
        "workflow_later": "its workflow ships with the head on its body (Phase 2)",
        "licence_keys": ["comfyui", "comfyui_unirig", "make_it_animatable"],
    },
    "rig.thing": {
        "used_by": ["body.rig (creatures, things)"], "what": "a skeleton and weights for anything (UniRig)",
        "node_types": ["UniRigLoadMesh", "UniRigLoadModel", "UniRigAutoRig"],
        "pack": "the ComfyUI-UniRig node pack (it fetches its own model files)",
        "workflow_later": "its workflow ships with the head on its body (Phase 2)",
        "licence_keys": ["comfyui", "comfyui_unirig", "unirig"],
    },
    # Optional abilities with no shipped workflow yet (plan section 2): declared so a ComfyUI can be described, never
    # routed, never a fault. Each gets a workflow only once one has been tested and its licence read.
    "picture.delight": {
        "used_by": ["mesh.delight (optional)"], "no_workflow": True,
        "what": "a model that splits a picture into base colour, roughness and metal (Marigold's appearance model first)",
        "workflow_later": "first workflow tested and its licence read in Phase 2",
        "licence_keys": ["marigold_iid_appearance", "marigold_iid_lighting"],
    },
    "picture.segment": {
        "used_by": ["mark.parts (optional)"], "no_workflow": True,
        "what": "a segmentation model that takes part names in words (SAM 3 is a candidate)",
        "workflow_later": "Phase 5, with mark.parts; without it the one looking paints the regions",
        "licence_keys": ["sam3"],
    },
    "texture.repaint": {
        "used_by": ["mesh.repaint (optional)"], "no_workflow": True,
        "what": "a repaint workflow that takes a mesh's views and one reference picture (UltraTex is a candidate)",
        "workflow_later": "Phase 5, once a workflow is tested and its licence read",
        "licence_keys": ["ultratex"],
    },
}

NO_WORKFLOW = "optional, no workflow yet"

# The stages that are switched off when no connection has the ability, and what each needs.
STAGES_NEEDING = {
    "generate.model": (["generate.trellis2", "generate.pixal3d"], "any one of them"),
    "hair.flow (its optional picture source)": (["picture.edit"], ""),
    "mesh.texture_up (optional)": (["texture.upscale"], ""),
    "body.rig": (["rig.person", "rig.thing"], "or bring a rigged model from any tool"),
}


def version_tuple(v: str | None) -> tuple:
    nums = re.findall(r"\d+", str(v or ""))
    return tuple(int(x) for x in nums[:3]) if nums else ()


def generation_needs(ability: str, template: dict | None = None) -> dict:
    fmap = tpl.load_map(ability)
    need = tpl.needs(template or tpl.load(), fmap)
    need["licence_keys"] = fmap.get("licence_keys", [])
    need["presets"] = fmap.get("presets", {})
    return need


def check(ability: str, facts: dict, template: dict | None = None, pretend_missing: set[str] | None = None) -> dict:
    """One ability on one ComfyUI. `facts` = {'up', 'version', 'node_types' (set), 'models' ({folder: [files]}),
    'vram_gb'}. Returns {'state': 'ready'|'nearly'|'not here', 'gaps': [...], 'note': ...}."""
    spec = ABILITIES[ability]
    if spec.get("no_workflow"):
        return {"state": NO_WORKFLOW, "gaps": [], "fixes": [], "note": spec["workflow_later"]}
    if not facts.get("up"):
        return {"state": "not here", "gaps": ["this ComfyUI is not answering"], "fixes": []}
    gaps: list[str] = []
    fixes: list[str] = []
    have_nodes: set = facts.get("node_types") or set()
    models: dict = facts.get("models") or {}
    gone = pretend_missing or set()
    if spec.get("from_workflow"):
        need = generation_needs(ability, template)
        node_types, files = need["node_types"], need["models"]
    else:
        need, node_types, files = {}, spec.get("node_types", []), []
    mv = spec.get("min_version")
    ver = version_tuple(facts.get("version"))
    if mv and ver and ver < mv:
        gaps.append(f"ComfyUI {facts.get('version')} is older than {'.'.join(map(str, mv))}")
        fixes.append(f"update ComfyUI to {'.'.join(map(str, mv))} or later")
    missing_nodes = [t for t in node_types if t not in have_nodes]
    if missing_nodes:
        if spec.get("pack"):
            gaps.append(f"no {', '.join(missing_nodes)} nodes")
            fixes.append(f"install {spec['pack']}")
        else:
            gaps.append(f"no {', '.join(missing_nodes)} nodes")
            fixes.append("update ComfyUI (these are its own nodes)")
    for f in files:
        listed = models.get(f["folder"])
        if listed is None:
            listed = []
        present = f["name"] in listed or any(x.replace("\\", "/").endswith("/" + f["name"]) for x in listed)
        if f["name"] in gone:
            present = False
        if not present:
            gaps.append(f"{f['name']} is missing")
            fixes.append(f"{f['name']} goes in models/{f['folder']}; get it at {f['url']}")
    am = spec.get("any_model")
    if am:
        listed = [x for x in models.get(am["folder"]) or [] if x not in gone]
        if not any(re.search(am["pattern"], x, re.I) for x in listed):
            gaps.append(f"no model for this in models/{am['folder']}")
            fixes.append(f"put {am['say']}")
    if not gaps:
        state = "ready"
    elif missing_nodes and len(missing_nodes) == len(node_types):
        state = "not here"
    else:
        state = "nearly"
    out = {"state": state, "gaps": gaps, "fixes": fixes}
    if spec.get("workflow_later"):
        out["note"] = spec["workflow_later"]
    if need.get("presets"):
        vram = facts.get("vram_gb") or 0
        proven = [k for k, p in need["presets"].items() if p.get("proven") and vram >= (p.get("min_vram_gb") or 0)]
        out["preset"] = proven[0] if proven else min(need["presets"], key=lambda k: int(k))
        if not proven:
            out["note"] = (f"{vram:.0f} GB of graphics memory: below the only proven setting (1024 on 16 GB); "
                           f"starting at {out['preset']}, which is untested")
    return out


def route(results: dict) -> dict:
    """{ability: first connection name that is ready, or None}. `results` = {conn name: {ability: check()}}, in order."""
    out = {}
    for ab in ABILITIES:
        if ABILITIES[ab].get("no_workflow"):
            out[ab] = None
            continue
        out[ab] = next((c for c, r in results.items() if (r.get(ab) or {}).get("state") == "ready"), None)
    return out


def stages_off(routes: dict) -> list[dict]:
    off = []
    for stage, (abs_, alt) in STAGES_NEEDING.items():
        if not any(routes.get(a) for a in abs_):
            off.append({"stage": stage, "needs": abs_, "alternative": alt})
    return off
