"""The object lane's operations (Phase 5; section 4 of the plan). Loaded by ops.py with every other polysmith/ops_*.py.

Finishing (O4 to O11, O13, O14):
    mesh.mend          crumbs off, near pieces closed, which way is up proposed (the forge's proven mend)
    mesh.retopo        hero only: quads by the first remesher that is there, the best kept by measure (Blender)
    mesh.uv            new texture coordinates, one chart group per marked part; every map carried across exactly (xatlas)
    mesh.bake          every map of an earlier stage drawn onto this stage's texture coordinates by nearest surface
    mesh.texture_up    the colour map through an upscale model on a ComfyUI; optional detail from a CC0 material
    mesh.lod           explicit levels by tier, silhouette measured (meshoptimizer)
    mesh.collision     a box, cylinder, capsule or sphere when one fits; else convex hulls (CoACD); a piece keeps its mesh
    asset.export       the .glb a game takes (levels and collision inside), its .prov.json and the engine's import preset
Handing on (O14, decision 6): forge.take, forge.finish, forge.handoff
Recipes: recipe.run (prop_finish, prop_hero)
Generation (O2): generate.model
Parts that move (O12, O17, mark.parts): mesh.split_part, mesh.articulate, mark.parts

Each stage's folder may carry, beside its model.glb, `lods.json` with `lods\\lod<n>.glb`, and `collision.json` with
`collision.glb`. A stage that does not change the surface carries the previous stage's along; one that does, drops them
and says so.
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from . import licences, log, paths, settings, store

THINGS = ("prop", "piece", "vehicle", "creature")
HERO_TIERS = ("principal", "film")
VERSION = "Polysmith 0.5"


# ------------------------------------------------------------------------------------------------ registering
def _hosts() -> list:
    """The ops module(s) to register into. `python -m polysmith.ops` makes ops.py __main__, and `from . import ops` then
    gives a second copy: operations are registered into both, so they are found whichever one is answering."""
    from . import ops as o
    out = [o]
    main = sys.modules.get("__main__")
    if main is not None and main is not o and isinstance(getattr(main, "OPS", None), dict) and hasattr(main, "Op"):
        out.append(main)
    return out


def op(name, kind, doc, inputs=None, long=False, dry=None):
    def deco(fn):
        for h in _hosts():
            h.OPS[name] = h.Op(name, kind, doc, fn, inputs, long, dry)
        return fn
    return deco


def done(result, nxt: str = "") -> dict:
    a = {"status": "done", "result": result}
    if nxt:
        a["next"] = nxt
    return a


AXES = {"up": "+Y", "front": "+Z", "units": "metres"}


def _asset(inp) -> str:
    a = str(inp.get("asset") or "").strip()
    if not a:
        raise store.StoreError("asset: the asset's id (asset.list shows them)")
    return a


def _rel(p) -> str:
    try:
        return Path(p).resolve().relative_to(paths.root().resolve()).as_posix()
    except ValueError:
        return str(p)


def _thing(rec: dict) -> None:
    if rec.get("kind") == "person":
        raise store.StoreError(f"{rec['id']} is a person; the object lane finishes things (prop, piece, vehicle, creature)")


def _size_line(path: Path) -> dict:
    from .geom.meshio import Glb
    lo, hi = Glb.load(path).bounds()
    return {"width": round(float(hi[0] - lo[0]), 4), "height": round(float(hi[1] - lo[1]), 4),
            "depth": round(float(hi[2] - lo[2]), 4)}


# ------------------------------------------------------------------------------------------------ the extras of a stage
def extras_of(d: Path) -> dict:
    """What a stage carries beside its model: {"lods": [...paths], "lod_info": {...}, "collision": path, ...}."""
    out = {}
    lj = d / "lods.json"
    if lj.is_file():
        info = json.loads(lj.read_text(encoding="utf-8"))
        files = [d / x["file"] for x in info.get("levels", []) if x.get("level") and (d / x["file"]).is_file()]
        if files:
            out["lods"] = files
            out["lod_info"] = info
    cj = d / "collision.json"
    if cj.is_file() and (d / "collision.glb").is_file():
        out["collision"] = d / "collision.glb"
        out["collision_info"] = json.loads(cj.read_text(encoding="utf-8"))
    return out


def _carry_extras(rec: dict, d: Path, changed_surface: bool, keep: tuple = ("lods", "collision")) -> list[str]:
    prev = store.current_stage(rec)
    if not prev:
        return []
    pd = store.stage_dir(rec, prev)
    ex = extras_of(pd)
    said = []
    if changed_surface:
        if ex:
            said.append("the surface changed, so the levels of detail and collision of the stage before are not carried: "
                        "make them again (mesh.lod, mesh.collision)")
        return said
    if "lods" in ex and "lods" in keep:
        shutil.copytree(pd / "lods", d / "lods", dirs_exist_ok=True)
        shutil.copyfile(pd / "lods.json", d / "lods.json")
        said.append("levels of detail carried from the stage before")
    if "collision" in ex and "collision" in keep:
        for f in ("collision.json", "collision.glb"):
            shutil.copyfile(pd / f, d / f)
        said.append("collision carried from the stage before")
    return said


def _begin(rec, opname, who, params, tools):
    return store.begin_stage(rec, opname, who, params, tools)


def _fail_aside(rec, d):
    try:
        store.move_aside(rec["id"], d, "failed_" + d.name)
    except Exception:  # noqa: BLE001
        pass


def _blender(script, args, d, name, who, ctx, minutes=30):
    from . import blender
    return blender.run(script, args, d / "_run", name=name, who=who, say=(ctx or {}).get("say"), minutes=minutes)


def _surface(path):
    from .geom.surface import Surface
    return Surface.load(path)


def _one_material(s) -> tuple[dict, dict]:
    mats = s.maps()
    if len(mats) > 1:
        raise store.StoreError(f"this model has {len(mats)} materials; mesh.uv puts them on one sheet first")
    d = mats[min(mats)] if mats else {k: None for k in ("baseColorTexture",)} | {"factors": {}}
    maps = {k: d.get(k) for k in ("baseColorTexture", "metallicRoughnessTexture", "occlusionTexture", "normalTexture",
                                  "emissiveTexture")}
    return maps, d.get("factors") or {}


def _write_like(path, s, meshes_extra: list | None = None, name="model", maps=None, factors=None, extra_nodes=None,
                extras=None):
    from .geom.surface import write
    if maps is None:
        maps, factors = _one_material(s)
    mesh = {"P": s.P, "F": s.F, "UV": s.UV, "N": s.N, "T": s.T, "name": name}
    if mesh["T"] is None and maps.get("normalTexture") is not None:
        from .geom.surface import tangents
        mesh["T"] = tangents(s.P, s.F, s.UV, s.N)
    return write(path, [mesh] + list(meshes_extra or []), maps, factors, name=name, extra_nodes=extra_nodes, extras=extras)


# ------------------------------------------------------------------------------------------------ O4 mesh.mend
def _mend_dry(inp, who, ctx):
    rec = store.load(_asset(inp))
    return {"status": "dry_run", "would": f"mesh.mend on {rec['id']}: crumbs off, near pieces closed onto the body, things "
            "under the floor taken off; real loose parts never touched; which way is up proposed. A new stage only when "
            "something changes.", "changes": 0}


@op("mesh.mend", "change", "Crumbs off, near pieces closed onto the body, ground under the floor taken off; a real loose "
    "part is never touched. Also proposes which way is up (mesh.tidy turn_deg applies a turn). RPG_Forge's proven mend. "
    "A new stage when anything changed; a checkpoint first.",
    {"asset": "required", "crumb_share": "optional: a piece in the air under this share of the surface is a crumb (0.01)",
     "near_gap": "optional: a piece within this share of the model's size is closed onto it (0.04)",
     "hangs": "optional: true for a thing that hangs (a lamp, a sign): nothing is judged by the floor"}, dry=_mend_dry)
def _mesh_mend(inp, who, ctx):
    from .geom import mend
    from .geom.meshio import Glb
    rec = store.load(_asset(inp))
    _thing(rec)
    src = store.current_model(rec)
    over = {}
    if inp.get("crumb_share") not in (None, ""):
        over["mend_crumb_share"] = float(inp["crumb_share"])
    if inp.get("near_gap") not in (None, ""):
        over["mend_near_gap"] = float(inp["near_gap"])
    tmp = paths.ensure(paths.local() / "tmp") / f"mend_{rec['id']}_{int(time.time())}.glb"
    r = mend.mend_glb(src, tmp, over, bool(inp.get("hangs")))
    m = Glb.load(tmp if r["changed"] and tmp.is_file() else src).mesh()
    up = mend.choose_up(m["P"], m["F"])
    up_short = {"choice": up["choice"], "name": up["name"], "why": up["why"]}
    if up["choice"] not in ("as_made", "rests", "walls"):
        up_short["note"] = "a whole turn is proposed: mesh.tidy does not turn onto a side; give the model again turned"
    out = {"asset": rec["id"], "changed": r["changed"], "words": r["words"], "dropped": len(r.get("dropped") or []),
           "closed": len(r.get("closed") or []), "kept_real_parts": len(r.get("kept") or []), "up_proposal": up_short,
           "axes": AXES}
    if not r["changed"]:
        return done(out, "nothing to mend: mesh.tidy or mesh.measure next")
    st, d = _begin(rec, "mesh.mend", who, {"over": over, "hangs": bool(inp.get("hangs"))}, ["polysmith"])
    shutil.move(str(tmp), str(d / "model.glb"))
    _carry_extras(rec, d, True)
    store.finish_stage(rec, st, ctx.get("run_id", ""), {k: v for k, v in r.items() if k not in ("dropped", "closed", "kept")})
    out["stage"] = store.stage_dir(rec, st).name
    return done(out, "mesh.tidy (real size, floor, front), then mesh.measure")


# ------------------------------------------------------------------------------------------------ mesh.straighten
@op("mesh.straighten", "change", "Stand a model that leans as a whole upright: turned so the plane it rests on is level "
    "(RPG_Forge's Straighten: the level check's own turn), then at its real size, on the floor and centred. A new stage; "
    "a checkpoint first.",
    {"asset": "required", "by": "optional: rests (the plane it rests on, default) | walls (its own walls)"})
def _mesh_straighten(inp, who, ctx):
    from .geom import checks
    from .geom.meshio import Glb, place, quat_between
    rec = store.load(_asset(inp))
    _thing(rec)
    src = store.current_model(rec)
    m = Glb.load(src).mesh()
    lv = checks.check_level(m, checks.settings())
    if str(inp.get("by") or "rests") == "walls":
        q = quat_between(checks.structure_tilt(m["P"], m["F"])["up"], [0.0, 1.0, 0.0])
    else:
        q = lv["straighten"]
    st, d = _begin(rec, "mesh.straighten", who, {"rotation": [float(x) for x in q], "was_deg": lv["tilt_deg"],
                                                 "by": str(inp.get("by") or "rests")}, ["polysmith"])
    try:
        r = place(src, d / "model.glb", size=rec.get("size_m") or None, rotation=q)
    except Exception:
        _fail_aside(rec, d)
        raise
    after = checks.check_level(Glb.load(d / "model.glb").mesh(), checks.settings())
    _carry_extras(rec, d, True)
    store.finish_stage(rec, st, ctx.get("run_id", ""), {**r, "was_deg": lv["tilt_deg"], "now_deg": after["tilt_deg"]})
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, "was_deg": lv["tilt_deg"],
                 "now_deg": after["tilt_deg"], "line": after["line"], "size_m": r["size_m"], "axes": AXES},
                "mesh.measure")


# ------------------------------------------------------------------------------------------------ O6 mesh.retopo
RETOPO_FACES = {"crowd": 1500, "named": 6000, "principal": 15000, "film": 30000}     # quads; about twice as many triangles


def _retopo_dry(inp, who, ctx):
    rec = store.load(_asset(inp))
    q = int(inp.get("faces") or RETOPO_FACES.get(rec["tier"], 6000))
    return {"status": "dry_run", "would": f"mesh.retopo on {rec['id']} in Blender to about {q:,} quads: QRemeshify, then "
            "QuadLoom, when either add-on is in Polysmith's Blender; then Blender's own Quadriflow, on the surface and on a "
            "voxel remesh of it; the one closest to the original (by surface distance) at the asked size is kept. The "
            "texture is not carried: mesh.uv and mesh.bake follow.", "changes": 0,
            "note": "" if rec["tier"] in HERO_TIERS else f"{rec['tier']} tier: section 4 keeps the generated mesh below the "
                                                         "hero tiers; give force: true to remesh anyway"}


@op("mesh.retopo", "change", "Hero finish only (principal, film): quads that follow sharp edges, by the first remesher that "
    "is there, tried in order (QRemeshify, QuadLoom, Blender's Quadriflow, Quadriflow on a voxel remesh); the best is "
    "kept by measure (distance to the original surface, triangles against the asked size). Shape keys do not survive a "
    "remesh. The texture is not carried: mesh.uv, then mesh.bake. Blender; a new stage.",
    {"asset": "required", "faces": "optional: quads to aim for (by tier: principal 15000, film 30000)",
     "force": "optional: true to remesh below the hero tiers", "sharp_deg": "optional: edges sharper than this are kept (30)"},
    long=True, dry=_retopo_dry)
def _mesh_retopo(inp, who, ctx):
    from .geom import bake as bakemod
    from .geom.surface import Surface, weld
    rec = store.load(_asset(inp))
    _thing(rec)
    if rec["tier"] not in HERO_TIERS and not inp.get("force"):
        raise store.StoreError(f"{rec['id']} is {rec['tier']} tier: retopology is for the hero finish (principal, film); "
                               "the generated mesh is kept below that (section 4). force: true to do it anyway")
    q = int(inp.get("faces") or RETOPO_FACES.get(rec["tier"], 6000))
    src = store.current_model(rec)
    st, d = _begin(rec, "mesh.retopo", who, {"faces": q, "sharp_deg": float(inp.get("sharp_deg") or 30)},
                   ["blender", "polysmith"])
    try:
        res = _blender("retopo.py", ["--in", str(src), "--faces", q, "--sharp", float(inp.get("sharp_deg") or 30),
                                     "--cands", str(d / "_cands")], d, "retopo", who, ctx, minutes=40)
        S = Surface.load(src)
        Pw, Fw, _ = weld(S.P, S.F)
        from .geom import checks as chk
        from .geom import measure as meas
        e0 = meas.edges(S.F, S.P)
        k0 = int(len(np.unique(chk.components(S.P, S.F))))
        scored = []
        for c in res.get("candidates") or []:
            f = d / "_cands" / f"{c['name']}.glb"
            if not c.get("ok") or not f.is_file():
                scored.append(c)
                continue
            C = Surface.load(f)
            # distance both ways, as a share of the model's size, on points spread over each surface
            from .geom.mend import area_points
            a = area_points(C.P, C.F, 4000)
            b = area_points(Pw, Fw, 4000)
            _f1, _w1, d1 = bakemod._closest_on(Pw, Fw, a)
            _f2, _w2, d2 = bakemod._closest_on(C.P, C.F, b)
            diag = float(np.linalg.norm(Pw.max(0) - Pw.min(0))) or 1.0
            c["distance_p95_share"] = round(float(max(np.percentile(d1, 95), np.percentile(d2, 95))) / diag, 5)
            c["triangles"] = int(len(C.F))
            c["size_off"] = round(abs(len(C.F) / (2.0 * q) - 1), 3)
            e = meas.edges(C.F, C.P)
            k = int(len(np.unique(chk.components(C.P, C.F))))
            c["open_edges"], c["non_manifold_edges"], c["pieces"] = e["open"], e["non_manifold"], k
            broken = e["open"] > e0["open"] or e["non_manifold"] > e0["non_manifold"] or k > k0
            if broken:                                   # a hole or a break the source did not have: it loses
                c["broken"] = (f"{e['open'] - e0['open']} open and {e['non_manifold'] - e0['non_manifold']} non-manifold "
                               f"edge(s), {k - k0} piece(s) more than the source")
            c["score"] = c["distance_p95_share"] * 100 + c["size_off"] + (0 if c.get("quads_share", 0) > 0.8 else 0.5) \
                + (100 if broken else 0)
            scored.append(c)
        good = [c for c in scored if c.get("score") is not None]
        if not good:
            raise store.StoreError("no remesher gave a result: " + "; ".join(f"{c['name']}: {c.get('error', '?')}"
                                                                           for c in scored))
        best = min(good, key=lambda c: c["score"])
        if best["name"] == "qremeshify":                 # the add-on and the QuadWild Bi-MDF inside it are on the record
            st["tools"] = sorted(set(st["tools"]) | {"qremeshify", "quadwild_bimdf"})
            store.check_tools(rec, st["tools"])
        if best.get("broken"):
            raise store.StoreError("every remesher broke the surface (" + "; ".join(f"{c['name']}: {c.get('broken') or c.get('error')}"
                                                                         for c in scored) + "); the model is kept as it is")
        shutil.copyfile(d / "_cands" / f"{best['name']}.glb", d / "model.glb")
    except Exception:
        _fail_aside(rec, d)
        raise
    _carry_extras(rec, d, True)
    store.finish_stage(rec, st, ctx.get("run_id", ""), {"chose": best["name"], "candidates": scored,
                                                        "blender": res.get("blender")})
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, "chose": best["name"],
                 "candidates": scored, "size_m": _size_line(d / "model.glb"), "axes": AXES,
                 "note": "the texture is not carried by a remesh"}, "mesh.uv, then mesh.bake (from the stage before this one)")


# ------------------------------------------------------------------------------------------------ O7 mesh.uv
def _parts_of(rec: dict, names) -> tuple[np.ndarray | None, list[str], list[str]]:
    """A part number per triangle of the current model, from marks lifted onto it (purpose part or seam). Triangles in
    no mark are their own group."""
    if not names:
        return None, [], []
    from . import marks
    cur = store.current_stage(rec)
    F_n = None
    groups, said = [], []
    for nm in names:
        try:
            faces, mk = marks.faces_of(rec["id"], nm)
        except Exception as e:  # noqa: BLE001
            said.append(f"mark {nm!r}: {e}")
            continue
        if not faces:
            said.append(f"mark {nm!r} has not been lifted (mark.lift)")
            continue
        if cur and mk.get("model_sha256") and mk["model_sha256"] != (cur.get("output") or {}).get("sha256"):
            said.append(f"mark {nm!r} was lifted on {mk.get('stage')}, not on the current model: give it again on new views")
            continue
        groups.append((nm, faces))
    if not groups:
        return None, [], said
    from .geom.meshio import Glb
    F_n = len(Glb.load(store.current_model(rec)).mesh()["F"])
    parts = np.zeros(F_n, np.int64)
    for i, (_nm, faces) in enumerate(groups):
        parts[np.asarray(faces, np.int64)] = i + 1
    return parts, [g[0] for g in groups], said


def _uv_dry(inp, who, ctx):
    rec = store.load(_asset(inp))
    return {"status": "dry_run", "would": f"mesh.uv on {rec['id']}: the surface welded, new charts by xatlas at the "
            f"{rec['tier']} tier's density" + (f", one chart group per part ({', '.join(inp.get('parts'))})"
                                               if inp.get("parts") else "") + "; every map carried across exactly; a new "
            "stage (levels of detail and collision are made again after it)", "changes": 0}


@op("mesh.uv", "change", "New texture coordinates where the generated ones are shattered: the surface welded, charts by "
    "xatlas at the tier's texel density (crowd 128, named 512, principal 1024, film 2048 pixels a metre, on one sheet of "
    "up to 512, 1024, 2048, 4096); with marked parts, one chart group per part before any finer cutting. Every map "
    "(colour, metal-roughness, occlusion, normal, emission) is carried across exactly. A new stage.",
    {"asset": "required", "parts": "optional: names of marks (purpose part) whose triangles each keep their own charts",
     "size": "optional: the sheet in pixels (default by tier and surface)", "padding": "optional: pixels between charts"},
    long=True, dry=_uv_dry)
def _mesh_uv(inp, who, ctx):
    from .geom import bake
    from .geom.surface import write
    rec = store.load(_asset(inp))
    _thing(rec)
    names = inp.get("parts") or []
    names = [names] if isinstance(names, str) else list(names)
    parts, used, said = _parts_of(rec, names)
    src = store.current_model(rec)
    S = _surface(src)
    st, d = _begin(rec, "mesh.uv", who, {"parts": used, "size": inp.get("size")}, ["xatlas", "polysmith"])
    try:
        r = bake.new_uvs(S, rec["tier"], parts, int(inp.get("size") or 0) or None, int(inp.get("padding") or 0))
        write(d / "model.glb", [dict(r["mesh"], name=rec["id"])], r["maps"], r["factors"], name=rec["id"])
    except Exception:
        _fail_aside(rec, d)
        raise
    said += _carry_extras(rec, d, True)
    info = {**r["unwrap"], **{k: v for k, v in r["info"].items() if k in ("maps", "covered_share")}}
    store.finish_stage(rec, st, ctx.get("run_id", ""), {**info, "said": said})
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, "uv": info, "said": said, "axes": AXES},
                "polysmith_look shading uv (the layout over the colour), then mesh.lod and mesh.collision")


# ------------------------------------------------------------------------------------------------ O8 mesh.bake
def _bake_source(rec: dict, from_stage) -> dict:
    if from_stage not in (None, ""):
        return store.find_stage(rec, from_stage)
    live = store.live_stages(rec)
    for i in range(len(live) - 1, -1, -1):
        if live[i]["op"] == "mesh.retopo" and i > 0:
            return live[i - 1]
    raise store.StoreError("from_stage: which stage to bake from (the stage before mesh.retopo is taken when there is one; "
                           "this asset has no retopology)")


def _bake_dry(inp, who, ctx):
    rec = store.load(_asset(inp))
    s = _bake_source(rec, inp.get("from_stage"))
    return {"status": "dry_run", "would": f"mesh.bake on {rec['id']}: every map of {store.stage_dir(rec, s).name} drawn onto "
            "the current stage's texture coordinates by nearest surface; a normal map of the source's shape (its own "
            "normal map included) in this stage's tangent frame. A new stage.", "changes": 0}


@op("mesh.bake", "change", "Colour, normal, metal, roughness, occlusion and emission from a source stage onto the current "
    "stage's texture coordinates (after mesh.retopo and mesh.uv): each texel takes the nearest point of the source's "
    "surface; the normal map carries the source's shape and its own normal map, in this mesh's tangent frame. numpy; a "
    "new stage.",
    {"asset": "required", "from_stage": "optional: the stage to bake from (default the one before mesh.retopo)",
     "size": "optional: pixels (default by tier)"}, long=True, dry=_bake_dry)
def _mesh_bake(inp, who, ctx):
    from .geom import bake
    from .geom.surface import tangents, vertex_normals, write
    rec = store.load(_asset(inp))
    _thing(rec)
    srcst = _bake_source(rec, inp.get("from_stage"))
    S = _surface(store.model_of(rec, srcst["n"]))
    D = _surface(store.current_model(rec))
    if not np.abs(D.UV).sum():
        raise store.StoreError("the current stage has no texture coordinates: mesh.uv first")
    size, _ppm = bake.size_for(D.P, D.F, rec["tier"], int(inp.get("size") or 0) or None)
    N = D.N if D.N is not None else vertex_normals(D.P, D.F)
    T = tangents(D.P, D.F, D.UV, N)
    st, d = _begin(rec, "mesh.bake", who, {"from": store.stage_dir(rec, srcst).name, "size": size}, ["polysmith"])
    try:
        c = bake.carry(S, {"P": D.P, "F": D.F, "UV": D.UV, "N": N, "T": T}, size, same_mesh=False)
        write(d / "model.glb", [{"P": D.P, "F": D.F, "UV": D.UV, "N": N, "T": T, "name": rec["id"]}], c["maps"],
              c["factors"], name=rec["id"])
    except Exception:
        _fail_aside(rec, d)
        raise
    said = _carry_extras(rec, d, False)
    store.finish_stage(rec, st, ctx.get("run_id", ""), {**c["info"], "said": said})
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, "bake": c["info"], "said": said,
                 "axes": AXES}, "polysmith_look textured and normals; then mesh.texture_up or mesh.lod")


# ------------------------------------------------------------------------------------------------ O9 mesh.texture_up
UPSCALE_KEYS = (("realesrgan", "realesrgan_x4plus"),)


def _upscaler_key(model: str) -> str:
    low = model.lower().replace("-", "").replace("_", "")
    for word, key in UPSCALE_KEYS:
        if word in low:
            return key
    return "upscale_model_other"


def _ready_connection(ability: str) -> tuple[dict | None, dict]:
    from .comfy import connections
    s = settings.load()
    r = connections.check_all(s)
    name = (r.get("routes") or {}).get(ability)
    if not name:
        return None, r
    conn = next((f["conn"] for f in r["found"] if f.get("name") == name), None)
    return conn, r


def _texup_dry(inp, who, ctx):
    rec = store.load(_asset(inp))
    return {"status": "dry_run", "would": f"mesh.texture_up on {rec['id']}: its colour map sent to the first ComfyUI ready "
            f"for texture.upscale ({inp.get('model') or 'RealESRGAN_x4plus, else the first upscale model it has'}) at "
            f"x{int(inp.get('factor') or 2)}; the other maps resized to match; "
            + ("a CC0 material's fine detail laid under the colour; " if inp.get("detail") else "")
            + "packed into a copy of the model. One small job on the card, after its lock and queue are free.", "changes": 0}


@op("mesh.texture_up", "change", "Sharper maps: the colour map through an upscale model on a ComfyUI (the texture.upscale "
    "ability; RPG_Forge's upscale job), the other maps resized to match; optionally a CC0 material's fine detail laid "
    "under the colour (detail = its picture, detail_tile_m = how many metres one repeat covers). The mesh is untouched. "
    "lanczos: true only resizes, with no ComfyUI and no upscale model.",
    {"asset": "required", "factor": "optional: 2 or 4 (default 2; never past the tier's largest sheet)",
     "model": "optional: an upscale model's file name on the ComfyUI", "lanczos": "optional: true = resize only",
     "detail": "optional: a CC0 material picture's path", "detail_tile_m": "optional: metres per repeat (0.5)",
     "detail_strength": "optional: 0..1 (0.25)", "wait": "optional: true waits for the card instead of refusing"},
    long=True, dry=_texup_dry)
def _mesh_texture_up(inp, who, ctx):
    from PIL import Image

    from .geom import bake as bakemod
    rec = store.load(_asset(inp))
    _thing(rec)
    src = store.current_model(rec)
    S = _surface(src)
    maps, factors = _one_material(S)
    col = maps.get("baseColorTexture")
    if col is None:
        raise store.StoreError("this model has no colour map to make sharper")
    k = int(inp.get("factor") or 2)
    cap = bakemod.TIER_MAX_SIZE.get(rec["tier"], 1024)
    target = min(col.size[0] * k, max(cap, col.size[0]))
    if target <= col.size[0]:
        raise store.StoreError(f"the colour map is already {col.size[0]} pixels, the {rec['tier']} tier's largest sheet")
    tools = ["polysmith"]
    said = []
    if inp.get("lanczos"):
        big = col.resize((target, target), Image.LANCZOS)
        said.append("resized only (lanczos): no upscale model was asked for")
        model_name = "lanczos"
    else:
        conn, _r = _ready_connection("texture.upscale")
        if not conn:
            raise store.StoreError("no ComfyUI is ready for texture.upscale (comfy.check says why). lanczos: true resizes "
                                   "without one")
        from .comfy.api import Comfy
        c = Comfy(conn)
        have = c.models("upscale_models")
        model_name = str(inp.get("model") or next((m for m in have if "realesrgan_x4plus" in m.lower()), have[0] if have else ""))
        if not model_name or model_name not in have:
            raise store.StoreError(f"upscale model {model_name!r} is not on {conn['name']} (it has: {', '.join(have) or 'none'})")
        key = _upscaler_key(model_name)
        tools += ["comfyui", key]
        store.check_tools(rec, tools)
        big = _comfy_upscale(conn, col, model_name, target, rec, who, ctx, bool(inp.get("wait")))
        said.append(f"colour through {model_name} on {conn['name']}")
    newmaps = dict(maps)
    newmaps["baseColorTexture"] = big
    resized: dict = {}
    for slot in ("metallicRoughnessTexture", "occlusionTexture", "normalTexture", "emissiveTexture"):
        im = maps.get(slot)
        if im is not None and im.size[0] < target:
            if id(im) not in resized:                    # occlusion and metal-roughness are often one picture: once
                resized[id(im)] = im.resize((target, target), Image.LANCZOS)
            newmaps[slot] = resized[id(im)]
    if inp.get("detail"):
        newmaps["baseColorTexture"], dsaid = _detail(S, newmaps["baseColorTexture"], Path(str(inp["detail"])),
                                                     float(inp.get("detail_tile_m") or 0.5),
                                                     float(inp.get("detail_strength") or 0.25))
        said.append(dsaid)
        tools.append("cc0_materials")
    st, d = _begin(rec, "mesh.texture_up", who, {"factor": k, "target": target, "model": model_name,
                                                 "detail": str(inp.get("detail") or "")}, tools)
    try:
        _write_like(d / "model.glb", S, name=rec["id"], maps=newmaps, factors=factors)
    except Exception:
        _fail_aside(rec, d)
        raise
    said += _carry_extras(rec, d, False)
    store.finish_stage(rec, st, ctx.get("run_id", ""), {"size": target, "said": said})
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, "colour_map": [target, target],
                 "said": said}, "polysmith_look textured, close")


def _comfy_upscale(conn, img, model_name, target, rec, who, ctx, wait):
    """RPG_Forge's upscale graph (forge/engines/graph_ops.add_upscale): LoadImage -> UpscaleModelLoader ->
    ImageUpscaleWithModel -> ImageScale (lanczos, to the exact size) -> SaveImage. One job, politely."""
    from PIL import Image

    from .comfy.queue import Polite
    s = settings.load()
    pol = Polite(conn, s, say=(ctx or {}).get("say") or (lambda m: None))
    _card_free_or_refuse(conn, pol, wait)
    tmp = paths.ensure(paths.local() / "tmp") / f"texup_{rec['id']}_{int(time.time())}.png"
    img.convert("RGB").save(tmp)
    name = pol.c.upload_image(tmp)
    prefix = f"polysmith/texup_{rec['id']}_{int(time.time())}"
    g = {"1": {"class_type": "LoadImage", "inputs": {"image": name}},
         "2": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": model_name}},
         "3": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["2", 0], "image": ["1", 0]}},
         "4": {"class_type": "ImageScale", "inputs": {"image": ["3", 0], "upscale_method": "lanczos", "width": int(target),
                                                      "height": int(target), "crop": "disabled"}},
         "5": {"class_type": "SaveImage", "inputs": {"images": ["4", 0], "filename_prefix": prefix}}}
    t0 = time.time()
    entry = pol.run(g, f"texture up {rec['id']}", timeout_sec=1800, heavy=False)
    out = pol.c.collect(entry, prefix, (".png",), Path(conn["output_folder"]) if conn.get("output_folder") else None,
                        t0 - 5, tmp.with_name(tmp.stem + "_up.png"))
    big = Image.open(out)
    big.load()
    if img.mode == "RGBA":
        a = img.getchannel("A").resize(big.size, Image.LANCZOS)
        big = big.convert("RGB")
        big.putalpha(a)
    return big


def _card_free_or_refuse(conn, pol, wait: bool) -> None:
    """Section 2's politeness, and the owner's rule for test jobs: unless asked to wait, a job is only sent when the card
    lock is free and no one else's work is in the queue."""
    if wait:
        return
    from .comfy import cardlock
    if conn.get("lock_file"):
        stt = cardlock.state(Path(conn["lock_file"]))
        if stt.get("held") and not stt.get("stale"):
            raise store.StoreError(f"the card is held by {stt.get('holder')!r} (lock file); not sent. wait: true waits for it")
    n = pol.c.queue_count(timeout=6)
    if n:
        raise store.StoreError(f"{pol.c.name} has {n} request(s) of someone else's in its queue; not sent. wait: true waits")
    busy = pol.others_on_card()
    if busy:
        raise store.StoreError(f"{busy}; not sent. wait: true waits for it")


def _detail(S, col, pic: Path, tile_m: float, strength: float):
    """A CC0 material's fine detail under the colour: the material picture's high frequencies (it minus its own blur),
    tiled over the model's texture by the texel density, added to the colour's brightness."""
    from PIL import Image, ImageFilter
    if not pic.is_file():
        raise store.StoreError(f"no material picture at {pic}")
    m = Image.open(pic).convert("L")
    w = col.size[0]
    A = np.linalg.norm(np.cross(S.P[S.F[:, 1]] - S.P[S.F[:, 0]], S.P[S.F[:, 2]] - S.P[S.F[:, 0]]), axis=1).sum() / 2
    UVp = S.UV * w
    e1, e2 = UVp[S.F[:, 1]] - UVp[S.F[:, 0]], UVp[S.F[:, 2]] - UVp[S.F[:, 0]]
    a2 = np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]).sum() / 2
    ppm = float(np.sqrt(a2 / max(A, 1e-12)))
    rep = max(8, int(round(ppm * tile_m)))
    m = m.resize((rep, rep), Image.LANCZOS)
    hp = np.asarray(m, np.float32) - np.asarray(m.filter(ImageFilter.GaussianBlur(max(2, rep // 16))), np.float32)
    tiles = np.tile(hp, (w // rep + 1, w // rep + 1))[:w, :w]
    c = np.asarray(col.convert("RGBA"), np.float32)
    c[..., :3] = np.clip(c[..., :3] + tiles[..., None] * strength, 0, 255)
    return Image.fromarray(c.astype(np.uint8), "RGBA"), (f"detail from {pic.name} under the colour, one repeat per "
                                                         f"{tile_m:g} m ({rep} pixels), strength {strength:g}")


# ------------------------------------------------------------------------------------------------ O10 mesh.lod
def _lod_dry(inp, who, ctx):
    from .geom import lod
    rec = store.load(_asset(inp))
    lv = [float(x) for x in inp.get("levels") or lod.LEVELS.get(rec["tier"], [0.5, 0.25])]
    return {"status": "dry_run", "would": f"mesh.lod on {rec['id']}: levels keeping {', '.join(f'{x:.0%}' for x in lv)} of "
            "its triangles (meshoptimizer; texture seams kept whole, so every level shares the maps), each level's outline "
            "measured against the model from six sides. A new stage with the same model and the levels beside it.",
            "changes": 0}


@op("mesh.lod", "change", "Explicit levels of detail by tier (crowd: 25%; named: 50%, 25%; principal, film: 50%, 25%, 10%), "
    "meshoptimizer's simplifier with texture seams kept whole (or, where meshoptimizer is not installed, Blender's "
    "Decimate), so every level shares the model's maps. Each level's "
    "outline is measured against the model from six sides. The engine's automatic levels stay off (the import preset). "
    "A new stage: the model itself is level 0.",
    {"asset": "required", "levels": "optional: shares to keep, e.g. [0.5, 0.25]",
     "error": "optional: meshoptimizer's error limit, a share of the model's size (0.05)",
     "blender": "optional: true uses Blender's Decimate even where meshoptimizer is there"}, long=True, dry=_lod_dry)
def _mesh_lod(inp, who, ctx):
    from .geom import lod
    from .geom.surface import write
    rec = store.load(_asset(inp))
    _thing(rec)
    src = store.current_model(rec)
    S = _surface(src)
    maps, factors = _one_material(S)
    lv = [float(x) for x in inp.get("levels") or lod.LEVELS.get(rec["tier"], [0.5, 0.25])]
    route = "meshoptimizer" if lod.available() and not inp.get("blender") else "blender"
    st, d = _begin(rec, "mesh.lod", who, {"levels": lv, "error": float(inp.get("error") or 0.05), "route": route},
                   [route, "polysmith"])
    try:
        shutil.copyfile(src, d / "model.glb")
        rows = [{"level": 0, "file": "model.glb", "triangles": int(len(S.F)), "keep": 1.0}]
        T = S.T
        if T is None and maps.get("normalTexture") is not None:
            from .geom.surface import tangents
            T = tangents(S.P, S.F, S.UV, S.N)
        said = [] if route == "meshoptimizer" else ["meshoptimizer is not installed here: Blender's Decimate made the levels"]
        raw = {}
        if route == "blender":
            res = _blender("lod.py", ["--in", str(src), "--to", str(d / "_raw"), "--keep", ",".join(f"{k:g}" for k in lv)],
                           d, "lod", who, ctx, minutes=20)
            raw = {r["level"]: d / "_raw" / r["file"] for r in res.get("levels") or []}
        for i, k in enumerate(lv, 1):
            if route == "meshoptimizer":
                L = lod.make(S.P, S.F, k, float(inp.get("error") or 0.05))
                idx = L["index"]
                lvl = {"P": S.P[idx], "F": L["F"], "UV": S.UV[idx], "N": S.N[idx], "T": None if T is None else T[idx]}
                err = round(L["error"], 5)
            else:
                R = _surface(raw[i])
                lvl = {"P": R.P, "F": R.F, "UV": R.UV, "N": R.N, "T": None}
                if maps.get("normalTexture") is not None:
                    from .geom.surface import tangents
                    lvl["T"] = tangents(R.P, R.F, R.UV, R.N)
                err = None
            sil = lod.silhouette(S.P, S.F, lvl["P"], lvl["F"])
            f = f"lods/lod{i}.glb"
            write(d / f, [dict(lvl, name=f"{rec['id']}_LOD{i}")], maps, factors, name=f"{rec['id']}_LOD{i}")
            row = {"level": i, "file": f, "keep": k, "triangles": int(len(lvl["F"])), "error_share": err,
                   "silhouette_worst": sil["worst"], "silhouette_worst_view": sil["worst_view"]}
            if sil["worst"] < lod.SILHOUETTE_FLOOR:
                said.append(f"level {i}: its outline matches the model only {sil['worst']:.2f} from the {sil['worst_view']} "
                            f"(under {lod.SILHOUETTE_FLOOR}); look at it in the gate")
            rows.append(row)
        dist = lod.DISTANCE_M.get(rec["tier"], [0, 10, 25])
        info = {"levels": rows, "distances_m": dist[: len(rows)] + [dist[-1] * (j + 1) for j in range(max(0, len(rows) - len(dist)))],
                "said": said}
        (d / "lods.json").write_text(json.dumps(info, indent=1), encoding="utf-8")
    except Exception:
        _fail_aside(rec, d)
        raise
    said += _carry_extras(rec, d, False, keep=("collision",))
    store.finish_stage(rec, st, ctx.get("run_id", ""), info)
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, "levels": rows, "said": said,
                 "distances_m": info["distances_m"]}, "mesh.collision, then gate.run (every level is shown)")


# ------------------------------------------------------------------------------------------------ O11 mesh.collision
def _col_dry(inp, who, ctx):
    rec = store.load(_asset(inp))
    return {"status": "dry_run", "would": f"mesh.collision on {rec['id']}: " + (
        "a building piece keeps a triangle mesh (its lowest level) for static use" if rec["kind"] == "piece" else
        "the smallest box, cylinder, capsule or sphere that holds it, when it is within the tier's tolerance of its convex "
        "hull; else a few convex hulls (CoACD)") + ". A new stage with the same model and the shapes beside it.", "changes": 0}


@op("mesh.collision", "change", "Collision shapes: the smallest box, cylinder, capsule or sphere that holds the model when "
    "it is within the tier's tolerance of the model's convex hull by volume (crowd 35%, named 20%, principal and film 12%); "
    "else a few convex hulls (CoACD); a building piece keeps a triangle mesh for static use. Written as nodes the engine's "
    "importer turns into collision (-convcolonly, -colonly) and as numbers (collision.json). A new stage.",
    {"asset": "required", "shape": "optional: box | cylinder | capsule | sphere | hulls | mesh, to choose it yourself",
     "hulls": "optional: at most this many convex hulls",
     "full": "optional: true fits the full model instead of its lowest level"}, long=True, dry=_col_dry)
def _mesh_collision(inp, who, ctx):
    from .geom import collision as colmod
    from .geom.surface import weld, write
    rec = store.load(_asset(inp))
    _thing(rec)
    src = store.current_model(rec)
    force = str(inp.get("shape") or "")
    st0 = store.current_stage(rec)
    ex = extras_of(store.stage_dir(rec, st0))
    # shapes are fitted to the lowest level when there is one: the same outline (measured by mesh.lod), far fewer
    # triangles for CoACD (a 40,000-triangle vehicle took over seven minutes at full size)
    S = _surface(ex["lods"][-1] if ex.get("lods") and not inp.get("full") else src)
    Pw, Fw, _ = weld(S.P, S.F)
    if rec["kind"] == "piece" and force in ("", "mesh"):
        r = colmod.fit(Pw, Fw, "piece", rec["tier"])
        low = Pw, Fw
        if "lods" in ex:
            L = _surface(ex["lods"][-1])
            low = weld(L.P, L.F)[:2]
        r["shapes"][0].update(P=low[0].tolist(), F=low[1].tolist(), triangles=int(len(low[1])))
        r["why"] += f" ({len(low[1]):,} triangles, from {'its lowest level' if 'lods' in ex else 'the model'})"
    elif force == "hulls":
        r = colmod.fit(Pw, Fw, "prop", "named" if rec["tier"] == "named" else rec["tier"], int(inp.get("hulls") or 0) or None,
                       force="__none__")
    else:
        r = colmod.fit(Pw, Fw, rec["kind"] if rec["kind"] != "piece" else "prop", rec["tier"],
                       int(inp.get("hulls") or 0) or None, force=force)
    tools = ["polysmith"] + (["coacd"] if r["chose"] == "hulls" else [])
    st, d = _begin(rec, "mesh.collision", who, {"shape": force or "by fit", "chose": r["chose"]}, tools)
    try:
        shutil.copyfile(src, d / "model.glb")
        nodes = []
        for s in r["shapes"]:
            P, F = colmod.mesh_of(s)
            suffix = "-colonly" if s["type"] == "mesh" else "-convcolonly"
            nodes.append({"name": f"{s['name']}{suffix}", "P": P, "F": F, "extras": {"polysmith_collision": s["type"]}})
        write(d / "collision.glb", [], {}, {}, name=f"{rec['id']}_collision", extra_nodes=nodes)
        slim = {**r, "shapes": [{k: v for k, v in s.items() if k not in ("P", "F")} for s in r["shapes"]],
                "nodes": [n["name"] for n in nodes], "axes": AXES}
        (d / "collision.json").write_text(json.dumps(slim, indent=1), encoding="utf-8")
    except Exception:
        _fail_aside(rec, d)
        raise
    said = _carry_extras(rec, d, False, keep=("lods",))
    store.finish_stage(rec, st, ctx.get("run_id", ""), {"chose": r["chose"], "why": r["why"], "said": said})
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, "chose": r["chose"], "why": r["why"],
                 "shapes": slim["shapes"], "candidates": r.get("candidates"), "said": said, "axes": AXES},
                "gate.run: the collision is drawn over the model")


# ------------------------------------------------------------------------------------------------ O14 asset.export
def _export_dry(inp, who, ctx):
    rec = store.load(_asset(inp))
    ex = store.exportable(rec)
    return {"status": "dry_run", "would": f"asset.export of {rec['id']} into work\\{rec['id']}\\out\\: one .glb (each level "
            "of detail a node, collision nodes, metres, Y up, front +Z), its .prov.json and the engine's import preset",
            "changes": 0, "exportable": ex}


@op("asset.export", "change", "What a game receives (section 9.2): one .glb with the model, each level of detail as its own "
    "node (<name>_LOD0, _LOD1 ...), collision as nodes the engine's importer understands; beside it <name>.prov.json (how "
    "it was made and under which licences, in the form RPG_Forge reads) and the engine's import preset with a small "
    "import script. Only an asset that passed the gate, is not test only, and used only commercial-OK tools.",
    {"asset": "required", "to": "optional: a folder to write into as well (default only work\\<id>\\out\\)",
     "name": "optional: the file name (default the asset's id)"}, dry=_export_dry)
def _asset_export(inp, who, ctx):
    rec = store.load(_asset(inp))
    _thing(rec)
    ex = store.exportable(rec)
    if not ex["ok"]:
        raise store.StoreError("it cannot be exported: " + "; ".join(ex["why"]))
    g = rec.get("gate") or {}
    cur = store.current_stage(rec)
    if g.get("model_sha256") and g["model_sha256"] != (cur.get("output") or {}).get("sha256"):
        raise store.StoreError("the model changed after the gate passed it; gate.run again")
    store.checkpoint(rec, "before_export", who)
    name = store.slug(str(inp.get("name") or rec["id"]))
    out = paths.ensure(store.folder(rec["id"]) / "out")
    files = export_files(rec, out, name, who)
    copied = []
    if inp.get("to"):
        to = Path(str(inp["to"]))
        paths.ensure(to)
        for f in files["files"]:
            shutil.copyfile(f, to / Path(f).name)
            copied.append(str(to / Path(f).name))
    rec = store.load(rec["id"])
    rec.setdefault("exports", []).append({"at": store.now(), "who": who, "files": [_rel(f) for f in files["files"]],
                                          "copied_to": copied, "stage": f"{cur['n']:02d}_{cur['op']}"})
    store.save(rec)
    return done({"asset": rec["id"], "files": [_rel(f) for f in files["files"]], "copied_to": copied,
                 "levels": files["levels"], "collision": files["collision"], "axes": AXES})


def export_files(rec: dict, out: Path, name: str, who: str) -> dict:
    from .geom import collision as colmod
    from .geom.surface import write
    cur = store.current_stage(rec)
    d = store.stage_dir(rec, cur)
    ex = extras_of(d)
    S = _surface(d / "model.glb")
    maps, factors = _one_material(S)
    T = S.T
    if T is None and maps.get("normalTexture") is not None:
        from .geom.surface import tangents
        T = tangents(S.P, S.F, S.UV, S.N)
    meshes = [{"P": S.P, "F": S.F, "UV": S.UV, "N": S.N, "T": T, "name": f"{name}_LOD0"}]
    for i, f in enumerate(ex.get("lods") or [], 1):
        L = _surface(f)
        meshes.append({"P": L.P, "F": L.F, "UV": L.UV, "N": L.N, "T": L.T, "name": f"{name}_LOD{i}"})
    nodes = []
    if ex.get("collision"):
        info = ex["collision_info"]
        from .geom.meshio import Glb
        cg = Glb.load(ex["collision"])
        for ni, n in enumerate(cg.j.get("nodes", [])):
            if "mesh" not in n:
                continue
            prim = cg.j["meshes"][n["mesh"]]["primitives"][0]
            P = cg.accessor(prim["attributes"]["POSITION"]).astype(np.float64)
            F = cg.accessor(prim["indices"]).reshape(-1, 3).astype(np.int64)
            nodes.append({"name": f"{name}_{n['name']}", "P": P, "F": F, "extras": n.get("extras")})
    dist = (ex.get("lod_info") or {}).get("distances_m") or [0]
    extras = {"polysmith": {"asset": rec["id"], "tier": rec["tier"], "kind": rec["kind"], "levels": len(meshes),
                            "lod_distances_m": dist, "size_m": rec.get("size_m"), "made_by": VERSION}}
    glb = write(out / f"{name}.glb", meshes, maps, factors, name=name, extra_nodes=nodes, extras=extras)
    prov = provenance(rec, glb.name)
    (out / f"{name}.prov.json").write_text(json.dumps(prov, indent=1), encoding="utf-8")
    preset = {"engine": "Godot 4", "file": glb.name,
              "options": {"meshes/generate_lods": False, "meshes/ensure_tangents": True,
                          "meshes/create_shadow_meshes": True, "nodes/root_scale": 1.0,
                          "import_script/path": "res://polysmith_import.gd"},
              "lod_distances_m": dist,
              "collision": "nodes ending -convcolonly become convex shapes and -colonly a static triangle shape on import; "
                           "the import script also gives each <name>_LOD<n> its visibility range from lod_distances_m",
              "units": "metres", "up": "+Y", "front": "+Z (the engine's model front)"}
    (out / f"{name}.import_preset.json").write_text(json.dumps(preset, indent=1), encoding="utf-8")
    kit = Path(__file__).parent / "export_kits" / "godot" / "polysmith_import.gd"
    files = [glb, out / f"{name}.prov.json", out / f"{name}.import_preset.json"]
    if kit.is_file():
        shutil.copyfile(kit, out / "polysmith_import.gd")
        files.append(out / "polysmith_import.gd")
    return {"files": files, "levels": len(meshes), "collision": [n["name"] for n in nodes]}


def provenance(rec: dict, file: str) -> dict:
    """The .prov.json beside a delivered model, in the form RPG_Forge reads (kind, id, file, made, tools, licences,
    commercial_ok, real_size_m), with Polysmith's own record of every stage."""
    keys = sorted({k for s in store.live_stages(rec) for k in s.get("tools") or []})
    led = licences.load()
    lines = []
    for k in keys:
        e = led["by_key"].get(k)
        lines.append(f"{e['name']}: {e['licence']}" if e else f"{k}: not in the ledger")
    src_prov = [s.get("provenance") for s in rec.get("sources") or [] if s.get("provenance")]
    chk = licences.check(keys)
    g = rec.get("gate") or {}
    return {"kind": "model_3d", "id": rec["id"], "file": file, "made": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "real_size_m": rec.get("size_m"), "tier": rec["tier"],
            "tools": {"polysmith": VERSION}, "licences": lines, "commercial_ok": bool(chk["ok"]) and not rec.get("test_only"),
            "gate": {"state": g.get("state"), "run": g.get("run"), "light": g.get("light"), "at": g.get("at")},
            "polysmith": {"stages": [{"stage": f"{s['n']:02d}_{s['op']}", "tools": s.get("tools"), "who": s.get("who"),
                                      "at": s.get("finished"), "params": s.get("params")} for s in store.live_stages(rec)],
                          "credits": [e.get("conditions") for k in keys for e in [led["by_key"].get(k)]
                                      if e and "credit" in str(e.get("conditions", "")).lower()]},
            "sources": src_prov}


# ------------------------------------------------------------------------------------------------ RPG_Forge (decision 6)
# A forge model folder holds <id>__<model>.glb with <id>__<model>.prov.json beside it. The forge's own picture and model
# steps map to ledger keys here; anything else in a forge provenance is refused unless the asset is test only.
FORGE_MODEL_KEYS = {
    "trellis2": ["trellis2", "comfyui", "comfy_workflow_templates", "comfy_org_model_files", "dinov3", "naf", "birefnet"],
    "pixal3d": ["pixal3d", "comfyui", "comfy_workflow_templates", "comfy_org_model_files", "dinov3", "naf", "moge2"],
}
FORGE_PICTURE_KEYS = {"flux-2-klein-4b": ["flux2_klein_4b"], "flux2-klein-4b": ["flux2_klein_4b"]}


def _forge_keys(prov: dict) -> tuple[list[str], list[str]]:
    keys, unknown = ["rpg_forge"], []
    mdl = str(prov.get("model") or "").lower()
    if mdl in FORGE_MODEL_KEYS:
        keys += FORGE_MODEL_KEYS[mdl]
    elif mdl:
        unknown.append(f"model {mdl}")
    pic = str((prov.get("picture") or {}).get("model") or "").lower()
    pic = pic.rsplit(".", 1)[0] if pic.endswith((".safetensors", ".gguf")) else pic
    if pic:
        hit = next((v for k, v in FORGE_PICTURE_KEYS.items() if pic.startswith(k)), None)
        if hit:
            keys += hit
        else:
            unknown.append(f"picture model {pic}")
    return sorted(set(keys)), unknown


def _forge_model_file(p: Path) -> Path:
    if p.is_file():
        return p
    if p.is_dir():
        for sub in (p / "models", p):
            c = sorted(sub.glob("*__trellis2.glb")) + sorted(sub.glob("*__pixal3d.glb")) + sorted(sub.glob("*.glb"))
            c = [x for x in c if not x.name.endswith(("__tidy.glb", "__level.glb"))]
            if c:
                return c[0]
    raise store.StoreError(f"no model at {p} (a .glb, or a forge model folder with models\\<id>__<model>.glb)")


def take_forge(file: Path, who: str, kind: str = "", tier: str = "", name: str = "", test_only: bool = False,
               ctx: dict | None = None) -> dict:
    prov_p = file.with_suffix(".prov.json")
    prov = json.loads(prov_p.read_text(encoding="utf-8")) if prov_p.is_file() else {}
    keys, unknown = _forge_keys(prov)
    if unknown and not test_only:
        raise store.StoreError(f"its provenance names {', '.join(unknown)}, which Polysmith's ledger does not know; "
                               "take it in test only, or add the tool to the ledger (licence.add) first")
    chk = licences.check(["polysmith"] + keys)
    if not chk["ok"] and not test_only:                  # refused before anything is made
        raise store.StoreError("this would use " + ", ".join(f"{k} ({w})" for k, w in chk["blocked"])
                               + "; take it in test only to try it anyway")
    size = {k: float(v) for k, v in (prov.get("real_size_m") or {}).items() if k in store.SIZE_KEYS and v}
    if "height" in size:                                  # one measure is enough, and height is the one tidy scales by
        size = {"height": size["height"]}
    kind = {"building": "piece", "piece": "piece", "body": "person"}.get(kind, kind)   # the forge's kinds -> Polysmith's
    if kind == "person":
        raise store.StoreError("a body goes through the character lane, not the object lane")
    if kind not in store.KINDS:
        kind = "piece" if prov.get("model") == "pixal3d" else "prop"
    rec = store.create(file, name or str(prov.get("id") or file.stem.split("__")[0]), kind, tier or "named", size, who,
                       test_only, f"taken in from RPG_Forge ({file.name})", provenance=prov)
    st, d = store.begin_stage(rec, "in", who, {"file": file.name, "from": "RPG_Forge"}, ["polysmith"] + keys)
    shutil.copyfile(store.folder(rec["id"]) / "in" / file.name, d / "model.glb")
    store.finish_stage(rec, st, (ctx or {}).get("run_id", ""), {"forge_provenance": bool(prov), "keys": keys})
    return {"asset": rec["id"], "kind": rec["kind"], "tier": rec["tier"], "real_size_m": rec["size_m"],
            "tools_from_the_forge": keys, "size_m_as_given": _size_line(d / "model.glb"), "axes": AXES}


@op("forge.take", "change", "Take in a model RPG_Forge made: its .glb and the .prov.json beside it (the real size, the "
    "picture and model steps, each mapped to Polysmith's ledger). Read only on the forge's side: nothing there is changed.",
    {"file": "required: the forge's model (.glb) or its model folder", "kind": "optional (default prop; piece for Pixal3D)",
     "tier": "optional (default named)", "name": "optional", "test_only": "optional"})
def _forge_take(inp, who, ctx):
    f = _forge_model_file(Path(str(inp["file"])))
    r = take_forge(f, who, str(inp.get("kind") or ""), str(inp.get("tier") or ""), str(inp.get("name") or ""),
                   bool(inp.get("test_only")), ctx)
    return done(r, "recipe.run prop_finish (or the stages one by one: mesh.mend, mesh.tidy ...)")


def _handoff_state(name: str) -> Path:
    return paths.ensure(paths.local() / "run" / "handoffs") / f"{store.slug(name)}.json"


@op("forge.finish", "change", "Finish what RPG_Forge handed out: a hand-off folder (handoff.json, in\\, done\\, in the "
    "forge's own form). First call: each model in in\\ is taken in with its real size and finished by recipe (prop_finish; "
    "prop_hero for principal and film), up to the gate. Later calls: each asset that has passed the gate is exported into "
    "done\\ as <job id>__polysmith.glb with its .prov.json, ready for the forge's handoff_in.",
    {"folder": "required: the hand-off folder (the one holding handoff.json)", "tier": "optional: for every model "
     "(default each entry's own, else named)", "recipe": "optional: prop_finish | prop_hero", "test_only": "optional"},
    long=True)
def _forge_finish(inp, who, ctx):
    base = Path(str(inp["folder"]))
    man_p = base / "handoff.json"
    if not man_p.is_file():
        raise store.StoreError(f"no handoff.json in {base}: the forge's handoff_out makes it")
    man = json.loads(man_p.read_text(encoding="utf-8"))
    sp = _handoff_state(man.get("name") or base.name)
    state = json.loads(sp.read_text(encoding="utf-8")) if sp.is_file() else {"folder": str(base), "entries": {}}
    say = ctx.get("say") or (lambda m: None)
    rows = []
    for e in man.get("entries") or []:
        jid = e["job"]
        f = base / "in" / e["file"]
        row = state["entries"].get(jid) or {"job": jid}
        if not row.get("asset"):
            if f.suffix.lower() not in store.MODEL_TYPES or not f.is_file():
                row["state"] = f"not a model file: {e['file']}"
                rows.append(row)
                continue
            tier = str(inp.get("tier") or e.get("tier") or "named")
            size = e.get("real_size_m") or {}
            try:
                if (f.with_suffix(".prov.json")).is_file():
                    hname = str(man.get("name") or base.name)
                    r = take_forge(f, who, str(e.get("kind") or ""), tier, f"{hname}_{e.get('name') or jid}",
                                   bool(inp.get("test_only")), ctx)
                else:
                    sz = {"height": float(size["height"])} if size.get("height") else store.size_of(size)
                    rec = store.create(f, str(e.get("name") or jid), str(e.get("kind") or "prop"), tier, sz, who,
                                       bool(inp.get("test_only")), f"handed out by RPG_Forge ({base.name})")
                    st, d = store.begin_stage(rec, "in", who, {"file": f.name, "from": "RPG_Forge hand-off"},
                                              ["polysmith", "rpg_forge"])
                    shutil.copyfile(store.folder(rec["id"]) / "in" / f.name, d / "model.glb")
                    store.finish_stage(rec, st, ctx.get("run_id", ""))
                    r = {"asset": rec["id"]}
            except store.StoreError as ex:
                row["state"] = f"not taken in: {ex}"
                rows.append(row)
                continue
            row["asset"] = r["asset"]
            recipe = str(inp.get("recipe") or ("prop_hero" if tier in HERO_TIERS else "prop_finish"))
            say(f"forge.finish: {jid} -> {r['asset']}, recipe {recipe}")
            rr = run_recipe(recipe, r["asset"], who, ctx)
            row["recipe"] = recipe
            row["state"] = rr["state"]
            row["stopped_at"] = rr.get("stopped_at")
        else:
            rec = store.load(row["asset"])
            gstate = (rec.get("gate") or {}).get("state")
            if gstate == "passed" and not row.get("handed"):
                try:
                    h = handoff(rec, base / "done", jid, who)
                    row["handed"] = h["files"]
                    row["state"] = "handed in to done\\"
                except store.StoreError as ex:
                    row["state"] = f"passed, not handed: {ex}"
            elif not row.get("handed"):
                row["state"] = f"gate: {gstate} (a look decides: gate.result)"
        state["entries"][jid] = row
        rows.append(row)
    state["updated"] = store.now()
    sp.write_text(json.dumps(state, indent=1), encoding="utf-8")
    handed = [r for r in rows if r.get("handed")]
    return done({"handoff": man.get("name") or base.name, "entries": rows, "handed": len(handed),
                 "state_file": _rel(sp)},
                "look at each gate run (polysmith_pictures), gate.result, then forge.finish again to hand the passed ones "
                "in; then the forge's handoff_in" if len(handed) < len(rows) else "the forge's handoff_in files them")


def handoff(rec: dict, done_dir: Path, job: str, who: str) -> dict:
    ex = store.exportable(rec)
    if not ex["ok"]:
        raise store.StoreError("it cannot be handed on: " + "; ".join(ex["why"]))
    paths.ensure(done_dir)
    out = paths.ensure(store.folder(rec["id"]) / "out")
    name = f"{job}__polysmith"
    files = export_files(rec, out, name, who)
    copied = []
    for f in files["files"]:
        shutil.copyfile(f, done_dir / Path(f).name)
        copied.append(str(done_dir / Path(f).name))
    rec = store.load(rec["id"])
    rec.setdefault("handed_on", []).append({"at": store.now(), "who": who, "to": str(done_dir), "job": job, "files": copied})
    store.save(rec)
    return {"files": copied}


@op("forge.handoff", "change", "Hand one finished asset to RPG_Forge for review: exported into a hand-off folder's done\\ "
    "as <job id>__polysmith.glb with its .prov.json and import preset (the forge's handoff_in files it). Only an asset that "
    "passed the gate and is not test only.",
    {"asset": "required", "folder": "required: the hand-off folder (its done\\ is written)", "job": "required: the "
     "forge's job or model id the result answers"})
def _forge_handoff(inp, who, ctx):
    rec = store.load(_asset(inp))
    h = handoff(rec, Path(str(inp["folder"])) / "done", str(inp["job"]), who)
    return done({"asset": rec["id"], "files": h["files"]}, "the forge's handoff_in files it")


# ------------------------------------------------------------------------------------------------ recipes
RECIPES = {
    "prop_finish": ["mesh.mend", "mesh.tidy", "mesh.measure", "mesh.uv?", "mesh.lod", "mesh.collision", "gate.run"],
    "prop_hero": ["mesh.mend", "mesh.tidy", "mesh.measure", "mesh.retopo", "mesh.uv", "mesh.bake", "mesh.texture_up?",
                  "mesh.lod", "mesh.collision", "gate.run"],
}


def _call(opname: str, inp: dict, who: str, ctx: dict) -> dict:
    from . import ops as o
    host = next((h for h in _hosts() if opname in h.OPS), o)
    fn = host.OPS[opname].fn
    return fn(inp, who, ctx)


def run_recipe(name: str, aid: str, who: str, ctx: dict, extra: dict | None = None) -> dict:
    """The stages in order, each its own stage and run; it stops at the gate (a look decides) or at the first refusal.
    A step marked ? runs only when it is worth it: mesh.uv when the generated layout is shattered (more than 60 charts),
    mesh.texture_up when a ComfyUI is ready for it."""
    if name not in RECIPES:
        raise store.StoreError(f"no recipe {name!r}; the recipes are {', '.join(RECIPES)}")
    say = ctx.get("say") or (lambda m: None)
    extra = dict(extra or {})
    skip = set(extra.pop("skip", []) or [])
    steps = []
    for raw in RECIPES[name]:
        opname = raw.rstrip("?")
        optional = raw.endswith("?")
        if opname in skip:
            steps.append({"op": opname, "skipped": "asked to skip it"})
            continue
        rec = store.load(aid)
        if optional and opname == "mesh.uv":
            from .geom import bake
            S = _surface(store.current_model(rec))
            n = bake.charts_of(S.UV, S.F)
            if n <= 60 and len(S.maps()) == 1:
                steps.append({"op": opname, "skipped": f"the layout is in {n} pieces on one sheet: kept"})
                continue
        if optional and opname == "mesh.texture_up":
            conn, _r = _ready_connection("texture.upscale")
            if not conn:
                steps.append({"op": opname, "skipped": "no ComfyUI is ready for texture.upscale"})
                continue
        inp = {"asset": aid, **(extra.get(opname) or {})}
        say(f"recipe {name}: {opname} on {aid}")
        t0 = time.time()
        try:
            ans = _call(opname, inp, who, ctx)
        except store.StoreError as e:
            if optional:
                steps.append({"op": opname, "skipped": str(e)})
                continue
            steps.append({"op": opname, "refused": str(e)})
            return {"state": "stopped", "stopped_at": opname, "why": str(e), "steps": steps}
        res = ans.get("result") or {}
        row = {"op": opname, "seconds": round(time.time() - t0, 1), "stage": res.get("stage")}
        if opname == "mesh.measure":
            row["fails"] = res.get("fails")
            if res.get("fails") == ["not level"] and "leans as a whole" in " ".join(res.get("lines") or []) \
                    and not row.get("straightened"):
                steps.append(row)
                say(f"recipe {name}: it leans as a whole; mesh.straighten, then measured again")
                sa = _call("mesh.straighten", {"asset": aid}, who, ctx)
                steps.append({"op": "mesh.straighten", "stage": sa["result"]["stage"], "was_deg": sa["result"]["was_deg"],
                              "now_deg": sa["result"]["now_deg"]})
                ans = _call("mesh.measure", {"asset": aid}, who, ctx)
                res = ans.get("result") or {}
                row = {"op": "mesh.measure", "stage": res.get("stage"), "fails": res.get("fails"), "straightened": True}
            if res.get("fails"):
                steps.append(row)
                return {"state": "stopped", "stopped_at": opname, "why": "measurements failed: " + ", ".join(res["fails"]),
                        "steps": steps}
        if opname == "gate.run":
            row.update(state=res.get("state"), stills=len(res.get("stills") or []), run=res.get("run"),
                       measurement_fails=res.get("measurement_fails"))
            steps.append(row)
            return {"state": res.get("state"), "stopped_at": "gate.run", "steps": steps, "run": res.get("run")}
        steps.append(row)
    return {"state": "done", "steps": steps}


def _recipe_dry(inp, who, ctx):
    name = str(inp.get("recipe") or "")
    if name not in RECIPES:
        raise store.StoreError(f"recipe: one of {', '.join(RECIPES)}")
    return {"status": "dry_run", "would": f"{name} on {inp.get('asset')}: " + " -> ".join(RECIPES[name])
            + " (a step marked ? only when it is worth it); it stops at the gate for a look, or at the first refusal",
            "changes": 0}


@op("recipe.run", "change", "A named chain of stages on one asset, each its own stage and run, stopping at the gate for a "
    "look or at the first refusal: prop_finish (mend, tidy, measure, uv when the layout is shattered, lod, collision, "
    "gate) and prop_hero (mend, tidy, measure, retopo, uv, bake, texture_up when a ComfyUI is ready, lod, collision, "
    "gate).",
    {"recipe": "required: prop_finish | prop_hero", "asset": "required",
     "options": "optional: {\"mesh.tidy\": {...}, \"mesh.lod\": {...}} input for single steps, and \"skip\": [ops]"},
    long=True, dry=_recipe_dry)
def _recipe_run(inp, who, ctx):
    r = run_recipe(str(inp["recipe"]), _asset(inp), who, ctx, inp.get("options") or {})
    return done({"asset": inp["asset"], "recipe": inp["recipe"], **r},
                "look at the gate's stills (polysmith_pictures), then gate.result" if r.get("stopped_at") == "gate.run"
                else "read why it stopped")


# the rest of the lane (generation, parts) is in ops_things_more.py's functions, registered here so one module loads them
from . import things_colour, things_more  # noqa: E402,F401
