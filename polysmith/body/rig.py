"""body.rig (B4) and the rigger comparison (section 5.4 of the plan).

A rigger is only a source of a skeleton and first weights; our own mesh is always kept. Three ways to a rigged file:

  comfy     a ComfyUI that has the ComfyUI-UniRig node pack: Make-It-Animatable for a person (ability rig.person),
            UniRig for anything (rig.thing). The request is RPG_Forge's own, proven on hundreds of bodies
            (forge/threed/rig.py, copied: MIT, the same owner). Sent only on a yes (`send: true`), only when the card
            is free, like every generation job.
  file      a rigged model from anywhere (SkinTokens, Puppeteer or any tool with no node pack yet: run it by its own
            means and bring the result). .fbx and .glb are taken.
  (none)    a body that is already rigged (the subject's is): body.weights_transfer carries its weights onto itself
            and the comparison has one entry.

carry(our_mesh, rigged) puts the rigger's skeleton under our mesh with weights by match and fill (body/weights.py);
the rigger's mesh, which re-orders and re-splits vertices and smears UVs, is never kept (the forge's lesson).

compare(...) carries several riggers' results onto the same mesh and measures each in the body set's poses and the
hands' fist (body/checks.py): the worst volume lost at elbows, knees and shoulders, parts crossing, knuckles, how many
vertices the rigger's weights did not reach (filled). The one with the least loss wins; the table is kept.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import checks, glbedit, weights as bw
from .skinned import Skinned

RIGGERS = {"mia": "rig.person", "unirig": "rig.thing"}
KNOWN_ELSEWHERE = {"skintokens": "SkinTokens (VAST, MIT): no ComfyUI node pack known; run it by its own means, then "
                                 "body.rig route=file", "puppeteer": "Puppeteer (ByteDance Seed, Apache-2.0): no ComfyUI "
                                 "node pack known; run it by its own means, then body.rig route=file"}
LICENCE_KEYS = {"mia": ["comfyui", "comfyui_unirig", "make_it_animatable"], "unirig": ["comfyui", "comfyui_unirig", "unirig"],
                "skintokens": ["skintokens"], "puppeteer": ["puppeteer"]}


def build_request(body_id: str, rigger: str, use_normal: bool = False, target_faces: int = 50000) -> dict:
    """RPG_Forge's rigging request (forge/threed/rig.py build_rig), unchanged in what it asks for."""
    name = f"{body_id}__{rigger}"
    p: dict = {
        "1": {"class_type": "UniRigLoadMesh", "inputs": {"source_folder": "input", "file_path": f"3d/{body_id}.glb"}},
        "8": {"class_type": "UniRigOrientationCheck", "inputs": {"mesh": ["1", 0], "max_height": 512}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": f"rig/{body_id}__orientation"}},
        "7": {"class_type": "UniRigPreviewRiggedMesh", "inputs": {"fbx_output_path": ["3", 0]}},
    }
    if rigger == "mia":
        p["2"] = {"class_type": "MIALoadModel", "inputs": {"precision": "auto", "attn_backend": "auto"}}
        p["3"] = {"class_type": "MIAAutoRig", "inputs": {"trimesh": ["1", 0], "model": ["2", 0], "fbx_name": name,
                                                          "no_fingers": False, "use_normal": bool(use_normal),
                                                          "reset_to_rest": True}}
    elif rigger == "unirig":
        p["2"] = {"class_type": "UniRigLoadModel", "inputs": {"precision": "auto", "attn_backend": "auto"}}
        p["3"] = {"class_type": "UniRigAutoRig", "inputs": {"trimesh": ["1", 0], "model": ["2", 0],
                                                             "skeleton_template": "mixamo", "fbx_name": name,
                                                             "target_face_count": int(target_faces), "debug": False}}
    else:
        raise ValueError(f"no ComfyUI request for {rigger!r}; " + KNOWN_ELSEWHERE.get(rigger, "riggers: mia, unirig"))
    return p


def _textures(glb_path) -> list:
    """Every material of a .glb with its base colour as a picture (to carry our own look onto the rigged file)."""
    from ..geom.meshio import Glb
    g = Glb.load(Path(glb_path))
    mats = []
    for m in g.j.get("materials", []) or [{}]:
        mm = json.loads(json.dumps(m))
        pbr = mm.setdefault("pbrMetallicRoughness", {})
        for slot in ("baseColorTexture", "metallicRoughnessTexture"):
            if slot in pbr:
                im = g.texture_image(m, slot)
                pbr[slot] = {"index": -1, "image": im.convert("RGBA" if slot == "baseColorTexture" else "RGB")}
        for slot in ("normalTexture", "occlusionTexture", "emissiveTexture"):
            if slot in mm:
                im = g.texture_image(m, slot)
                keep = {k: v for k, v in mm[slot].items() if k in ("scale", "strength")}
                mm[slot] = {"index": -1, "image": im.convert("RGB"), **keep}
        mats.append(mm)
    return mats


def carry(our_glb, rigged_glb, out_glb, dist_share: float = 0.012, angle_deg: float = 35.0,
          held: np.ndarray | None = None, held_W: np.ndarray | None = None) -> dict:
    """Our mesh, the rigger's skeleton, weights by match and fill. Our mesh's own pieces (every primitive), UVs and
    materials kept; the rigger's motions (if any) kept."""
    from ..geom.meshio import Glb
    g = Glb.load(Path(our_glb))
    m = g.mesh()
    r = Skinned.load(rigged_glb)
    nj = len(r.joints)
    src_W = bw.dense(r.J, r.W, nj)
    h = float(np.ptp(r.P[:, 1]))
    res = bw.match_and_fill(r.P, r.F, src_W, m["P"], m["F"], dist_share * h, angle_deg, held, held_W)
    J4, W4 = glbedit.dense_to_j4(res["W"], np.arange(nj))
    prims = []
    for mi in np.unique(m["face_material"]):
        Fm = m["F"][m["face_material"] == mi]
        u = np.unique(Fm)
        re = -np.ones(len(m["P"]), np.int64)
        re[u] = np.arange(len(u))
        prims.append({"mesh": "Body", "P": m["P"][u], "N": None if m.get("N") is None else m["N"][u],
                      "UV": None if m.get("UV") is None else m["UV"][u], "J": J4[u], "W": W4[u], "F": re[Fm],
                      "material": int(mi) if mi >= 0 else None})
    w = glbedit.write(rigged_glb, out_glb, prims, materials=_textures(our_glb))
    return {**w, "matched": res["matched"], "filled": res["filled"], "bones": nj,
            "filled_share": round(res["filled"] / max(res["welded_vertices"], 1), 4)}


def score(glb) -> dict:
    """The rigger comparison's numbers for one carried result."""
    s = Skinned.load(glb)
    rows = {}
    worst = 0.0
    cross = 0
    for p in checks.BODY_POSES:
        try:
            c = checks.body_checks(s, p)
        except Exception as e:  # noqa: BLE001 - a skeleton without a bone a pose needs: said, not fatal
            rows[p] = {"error": str(e)[:200]}
            continue
        rows[p] = {"worst_volume_lost": c["worst_volume_lost"], "parts_crossing": sum(c["parts_crossing"].values())}
        worst = max(worst, c["worst_volume_lost"])
        cross += rows[p]["parts_crossing"]
    try:
        hc = checks.hand_checks(s, "fist")
        kn = max(v["worst_knuckle_volume_lost"] for v in hc["sides"].values())
    except Exception as e:  # noqa: BLE001
        kn = None
        rows["fist"] = {"error": str(e)[:200]}
    return {"poses": rows, "worst_volume_lost": round(worst, 3), "parts_crossing": int(cross), "fist_knuckles": kn,
            "bones": len(s.joints)}


def compare(results: dict) -> dict:
    """results: {rigger: {"glb": carried file, "filled_share": ...}} -> the table and the winner."""
    table = {}
    for k, v in results.items():
        sc = score(v["glb"])
        sc["filled_share"] = v.get("filled_share")
        table[k] = sc
    ok = {k: v for k, v in table.items() if v["worst_volume_lost"] is not None}
    best = min(ok, key=lambda k: (ok[k]["worst_volume_lost"] + 0.002 * ok[k]["parts_crossing"]
                                  + (ok[k]["fist_knuckles"] or 0) * 0.5)) if ok else None
    return {"table": table, "best": best,
            "rule": "least worst volume lost over the body set's poses, then parts crossing, then the fist's knuckles"}
