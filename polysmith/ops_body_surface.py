"""Block C of build F: the body's surface and its shoulders (docs/BODY.md, "The surface"). Registered with ops.py's @op.

    body.surface   C2: the body's drawn mesh made smooth for a close-up. Route `normals` (the processor): shading normals
                   made again from the welded surface, split only at creases and materials; route `remesh` (Blender,
                   blender/body_surface.py): an even mesh at the tier's budget, the full model's relief baked into a
                   normal map and its colour carried, weights by nearest surface. A body measured smooth is left alone.
    body.surface_measure   C1 and C3 on any person's newest file: facets in shading and in shape, the neck-to-shoulder
                   line's two slopes
"""
from __future__ import annotations

import json

from . import paths, store
from .ops import AXES, done, op, _asset, _rel

TIER_FACES = {"crowd": 8000, "named": 25000, "principal": 60000, "film": 120000}


def _measure(path, say=None) -> dict:
    import numpy as np
    from .body import surface as su
    b = su.body_prims(path)
    f = su.facets(b["P"], b["N"], b["F"], b["M"])
    f.pop("_touch", None)
    out = {"facets": f, "fails": list(f["fails"])}
    # C3: the line from the neck to each shoulder, from the skeleton's own joints
    try:
        from .body.skinned import Skinned
        jp = Skinned(b["g"]).joint_positions()
    except Exception:  # noqa: BLE001
        jp = {}
    neck = next((jp[k] for k in jp if k and k.endswith("Neck")), None)
    for side, key in (("left", "LeftArm"), ("right", "RightArm")):
        arm = next((jp[k] for k in jp if k and k.endswith(key)), None)
        if neck is None or arm is None:
            continue
        nx = float(neck[0]) + (0.05 if arm[0] > neck[0] else -0.05)
        sp = su.shoulder_profile(b["P"], nx, float(arm[0]), float(neck[1]))
        out[f"shoulder_{side}"] = {k: v for k, v in sp.items() if k != "profile_m"}
        out["fails"] += sp.get("fails", [])
    # build F, C3: the yoke's funnel, on the body and the head's mesh together (the yoke is the head's)
    arms = [jp[k] for k in jp if k and (k.endswith("LeftArm") or k.endswith("RightArm"))]
    if neck is not None and arms:
        head_j = next((jp[k] for k in jp if k and k.endswith("Head") and not k.endswith("HeadTop_End")), None)
        top = (float(neck[1]) + 0.75 * (float(head_j[1]) - float(neck[1]))) if head_j is not None else None
        yf = su.yoke_flare(su.named_positions(b["g"]), np.asarray(neck, float), float(np.mean([a[1] for a in arms])),
                           top_y=top)
        out["yoke"] = yf
        out["fails"] += yf.get("fails", [])
    return out


@op("body.surface_measure", "read", "C1 and C3 on a person's newest file (or a stage): the share of the body's surface "
    "faceted in its shading (neighbouring faces' normals more than 12 degrees apart, outside a material's border) and "
    "in its shape; the neck-to-shoulder line's inner and outer slopes (a trapezius, not a cone).",
    {"asset": "required", "stage": "optional"})
def _body_surface_measure(inp, who, ctx):
    rec = store.load(_asset(inp))
    src = store.model_of(rec, inp.get("stage"))
    return done({"asset": rec["id"], "model": _rel(src), **_measure(src)})


@op("body.surface", "change", "C2: the body's drawn mesh made smooth for a close-up. route normals (default, the "
    "processor): its shading normals made again from the welded surface, split only where faces meet past 60 degrees "
    "or at a material's border; route remesh (Blender): an even mesh at the tier's triangle budget, the full model's "
    "relief baked into a normal map and its colour carried, weights by nearest surface. The hands and the head are "
    "never touched. A body already smooth (C1 passes) is measured and left alone. A new stage; a checkpoint first.",
    {"asset": "required", "route": "optional: auto (default: normals, and, when the shape is coarse, the close-up level "
     "made finer up to the tier's budget, its old points kept) | normals | refine | smooth | remesh", "soften": "optional: "
     "true also smooths small sharp lumps first (off: it can push a body out through a panel worn over it)",
     "tier": "optional (default the asset's)"}, long=True)
def _body_surface(inp, who, ctx):
    import numpy as np
    from .body import surface as su
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    src = store.current_model(rec)
    before = _measure(src)
    route = str(inp.get("route") or "auto")
    tier = str(inp.get("tier") or rec.get("tier") or "principal")
    # build Q: a shape that passes by what an outline can show is still made finer when its faces turn as much as the
    # old limit allowed by angle alone (the close stills read rounder for it): refined, not failed
    turns = float(before["facets"].get("geometry_turn_share") or 0.0) > su.GEOM_FACET_SHARE_LIMIT
    if not before["facets"]["fails"] and route in ("normals", "auto", "smooth", "refine") and \
            not (turns and route in ("auto", "refine")):
        return done({"asset": rec["id"], "left_alone": True, "why": "the body is smooth already (C1 passes)",
                     "measured": before})
    tools = ["polysmith", "polysmith_body_surface"] + (["blender"] if route == "remesh" else [])
    st, d = store.begin_stage(rec, "body.surface", who, {"route": route, "tier": tier}, tools)
    try:
        if route == "remesh":
            from . import blender as bl
            job = {"in": str(src), "out": str(d / "model.glb"), "faces": TIER_FACES.get(tier, 60000), "bake_size": 2048,
                   "log": str(d / "blender.log")}
            (d / "job.json").write_text(json.dumps(job, indent=1), encoding="utf-8")
            r = bl.run("body_surface.py", ["--job", str(d / "job.json")], d / "_run", name="body_surface", who=who,
                       minutes=60, say=say)
            if not (d / "model.glb").is_file():
                raise store.StoreError(f"Blender wrote no model (see {_rel(d / '_run' / 'blender.log')}): {str(r)[:300]}")
        elif route in ("refine", "auto") and (turns or any("shape" in f for f in before["facets"]["fails"])):
            # build P: the shape is coarse (the subject's own mesh, not a decimated one): its small sharp lumps smoothed
            # where they are, then the close-up level made finer where its faces turn sharpest, up to the tier's
            # budget (polysmith/body/refine.py). The hands held, the other levels and meshes kept as they are.
            res_refine = _refine(src, d / "model.glb", TIER_FACES.get(tier, 60000), say, soften=bool(inp.get("soften")))
            (d / "refine.json").write_text(json.dumps(res_refine, indent=1, default=str), encoding="utf-8")
        else:
            b = su.body_prims(src)
            P_new = None
            if route == "smooth" and any("shape" in f for f in before["facets"]["fails"]):
                # the shape is coarse or crumpled: smoothed without shrinking (Taubin), the hands (template parts,
                # weighted to the hand's and fingers' bones) held, until the shape's facets pass or ten passes
                keep = _hand_vertices(src, b)
                P_new = b["P"]
                for k in range(10):
                    P_new = su.taubin(P_new, b["F"], keep, rounds=4)
                    f = su.facets(P_new, b["N"], b["F"], b["M"])
                    if f["geometry_facet_share"] <= su.GEOM_FACET_SHARE_LIMIT:
                        break
                moved = np.linalg.norm(P_new - b["P"], axis=1)
                say(f"body.surface: smoothed in {4 * (k + 1)} rounds; moved at most {moved.max() * 1000:.1f} mm "
                    f"(95th percentile {np.percentile(moved, 95) * 1000:.1f} mm)")
            N = su.smooth_normals(b["P"] if P_new is None else P_new, b["F"], b["M"])
            su.write_normals(src, d / "model.glb", N, b, P_new)
        after = _measure(d / "model.glb")
        res = {"route": route, "tier": tier, "before": before, "after": after}
        (d / "surface.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
        store.finish_stage(rec, st, ctx.get("run_id", ""), {"route": route, "before": before["facets"],
                                                             "after": after["facets"]})
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    return done({"asset": rec["id"], "stage": d.name, **res, "axes": AXES},
                "body.gate (the close-ups of the chest, shoulders and forearm)")


def _refine(src, out, budget: int, say, soften: bool = False) -> dict:
    import numpy as np
    from .body import glbedit, mend, refine as rf
    from .ops_body import _prims_of, _skinned
    s = _skinned(src)
    B, rest, _ = mend.merge(_prims_of(s))
    names = s.bone_names()
    handish = np.array([("Hand" in n) for n in names] + [False])
    held = (B["W"] * handish[np.clip(B["J"], 0, len(handish) - 1)]).sum(1) > 0.5
    # the collar body.mend laid (a material named *_collar) is held too: its curves lifted outward, it bulged 3 mm more
    mats_ = s.g.j.get("materials", [])
    collar_m = [i for i, m in enumerate(mats_) if "_collar" in str(m.get("name", ""))]
    if collar_m:
        held[np.unique(B["F"][np.isin(B["fm"], collar_m)])] = True
    soft = None
    if soften:
        # off by default (build P): on the first subject it took the shape's facets from 42% to 28% but moved the body
        # under a panel worn over it out through the panel's lower edge (a row of dark teeth), and left the brooch's
        # cone and the shard at the breastbone looking as they did
        soft = rf.soften_spikes(B, held)
        say(f"body.surface: {soft['spikes']} small sharp lumps smoothed ({soft['points_smoothed']} points, median "
            f"{soft['moved_mm_median']} mm, at most {soft['moved_mm_max']} mm)")
    fin = rf.refine(B, budget, held)
    say(f"body.surface: {fin['split_edges']} edges split, {fin['faces_before']} -> {fin['faces_after']} faces "
        f"(budget {budget})")
    mats = json.loads(json.dumps(s.g.j.get("materials", [])))
    glbedit.write(src, out, mend.split(B) + rest, materials=mats)
    return {"spikes": soft, "refine": fin}


def _hand_vertices(src, b):
    """Body vertices (in body_prims' order) mostly weighted to a hand's or a finger's bone: the template hands."""
    import numpy as np
    g = b["g"]
    node = b["node"]
    skin = g.j["skins"][node["skin"]] if "skin" in node else None
    out = []
    names = [g.j["nodes"][j].get("name", "") for j in (skin or {}).get("joints", [])]
    handish = np.array([("Hand" in n) for n in names] + [False])
    for prim in g.j["meshes"][node["mesh"]]["primitives"]:
        f = g.accessor(prim["indices"]).reshape(-1, 3)
        used = np.unique(f)
        if skin is None or "JOINTS_0" not in prim["attributes"]:
            out.append(np.zeros(len(used), bool))
            continue
        J = g.accessor(prim["attributes"]["JOINTS_0"]).astype(int)[used]
        W = g.accessor(prim["attributes"]["WEIGHTS_0"]).astype(float)[used]
        J = np.clip(J, 0, len(handish) - 1)
        out.append((W * handish[J]).sum(1) > 0.5)
    return np.concatenate(out)


@op("body.yoke", "change", "C3: the funnel at the yoke flattened toward a trapezius: where the neck's cross-section reaches "
    "the shoulders' width still as deep as it is wide, its points (every mesh with the neck and shoulders: the body, the "
    "head's yoke, their levels) are drawn front to back toward each slice's middle, the same for every mesh, blending "
    "in from high on the neck. Measured before and after. A new stage; a checkpoint first.",
    {"asset": "required"}, long=True)
def _body_yoke(inp, who, ctx):
    import numpy as np
    from .body import surface as su
    from .geom.meshio import Glb
    rec = store.load(_asset(inp))
    src = store.current_model(rec)
    before = _measure(src)
    if not (before.get("yoke") or {}).get("fails"):
        return done({"asset": rec["id"], "stage": None, "left_alone": "the yoke is not a funnel",
                     "yoke": before.get("yoke")}, "body.gate")
    st, d = store.begin_stage(rec, "body.yoke", who, {}, ["polysmith", "polysmith_body_surface", "polysmith_body_yoke"])
    try:
        g = Glb.load(src)
        from .body.skinned import Skinned
        jp = Skinned(g).joint_positions()
        neck = np.asarray(next(jp[k] for k in jp if k and k.endswith("Neck")), float)
        arms = [jp[k] for k in jp if k and (k.endswith("LeftArm") or k.endswith("RightArm"))]
        head_j = next((jp[k] for k in jp if k and k.endswith("Head")), None)
        top = float(neck[1]) + 0.75 * (float(head_j[1]) - float(neck[1])) if head_j is not None else float(neck[1]) + 0.06
        sh_y = float(np.mean([a[1] for a in arms]))
        prims = []
        for n in g.j.get("nodes", []):
            if "mesh" not in n:
                continue
            nm = n.get("name") or g.j["meshes"][n["mesh"]].get("name") or ""
            if {su.mesh_base_name(x).split("_LOD")[0] for x in (nm, g.j["meshes"][n["mesh"]].get("name"))} & {"Body", "Head"}:
                for pi, prim in enumerate(g.j["meshes"][n["mesh"]]["primitives"]):
                    prims.append((f"{nm}#{pi}", prim))
        meshes = {key: g.accessor(prim["attributes"]["POSITION"]).astype(np.float64) for key, prim in prims}
        r = su.flatten_yoke(meshes, neck, sh_y, top)
        # build Q2, tried and taken back: flattening again while the measure still fails (three passes). The number
        # did not move (0.778 after one pass and after three) and the passes drew the chin's skin back over the gums,
        # which are meshes of their own and are not moved: a red band under the lower lip at rest. One pass only
        renormed = 0
        for key, prim in prims:
            P0 = meshes[key]
            Q = r["meshes"][key].astype(np.float32)
            prim["attributes"]["POSITION"] = g.add_accessor(Q, "VEC3", 34962, minmax=True)
            # build P: the moved points' shading normals made again from the moved surface (positions welded); left as
            # they were, the flattened yoke shaded as the funnel it had been, in alternating light and dark teeth
            moved = np.linalg.norm(Q - P0, axis=1) > 1e-6
            if moved.any() and "NORMAL" in prim["attributes"] and "indices" in prim:
                F = g.accessor(prim["indices"]).astype(np.int64).reshape(-1, 3)
                from .body import look_body as lb
                w = lb.weld(Q.astype(np.float64), 1e-4)
                Pw = np.zeros((int(w.max()) + 1, 3))
                Pw[w] = Q
                Fw = w[F]
                fn = np.cross(Pw[Fw[:, 1]] - Pw[Fw[:, 0]], Pw[Fw[:, 2]] - Pw[Fw[:, 0]])
                Nw = np.zeros_like(Pw)
                for k in range(3):
                    np.add.at(Nw, Fw[:, k], fn)
                N = g.accessor(prim["attributes"]["NORMAL"]).astype(np.float32).copy()
                Nm = Nw[w[moved]]
                ok = np.linalg.norm(Nm, axis=1) > 1e-12
                idx = np.nonzero(moved)[0][ok]
                N[idx] = (Nm[ok] / np.linalg.norm(Nm[ok], axis=1, keepdims=True)).astype(np.float32)
                prim["attributes"]["NORMAL"] = g.add_accessor(N, "VEC3", 34962)
                renormed += int(len(idx))
        g.save(d / "model.glb")
        after = _measure(d / "model.glb")
        res = {"moved_points": r["moved"], "scale_min": r.get("scale_min"), "yoke_before": (before.get("yoke") or {}).get("flare"),
               "yoke_after": (after.get("yoke") or {}).get("flare"), "fails_after": after.get("fails"),
               "normals_made_again": renormed,
               "said": "the moved points' normals made again from the moved surface (build P)"}
        store.finish_stage(rec, st, ctx.get("run_id", ""), res)
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    return done({"asset": rec["id"], "stage": d.name, **res}, "body.surface, body.gate")
