"""The object lane, continued (Phase 5): generation (O2) and parts that move (mark.parts by painting, O12, O17 by marks).
Registered through ops_things.op, so they load with ops_things.py.

    generate.model     a picture to a model through a ComfyUI's own TRELLIS.2 or Pixal3D nodes, at the proven preset,
                       one job, only when the card lock and the queue are free (unless asked to wait); an out-of-memory
                       answer is never retried
    mark.parts         every triangle gets a part name: regions painted on the mark views (mark.add, purpose part), lifted
                       and voted; overlaps go to the part more views agree on; what no part covers is "body". The route
                       that masks each view by a part's name (the picture.segment ability) is not built: it waits for a
                       tested workflow and for the patent look on the method it is written from
    mesh.split_part    a part cut off as its own node: by a part's triangles (mark.parts) or by a plane; both holes capped;
                       the part's pivot set (from a hinge mark, a point, or where it joins), and a named socket on the body
    mesh.articulate    a part's joint: hinge or slide, its axis (from a hinge mark or given), how far it goes, written as
                       the part node's pivot and a small limits record
"""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

import numpy as np

from . import log, paths, settings, store
from .ops_things import AXES, THINGS, _asset, _begin, _card_free_or_refuse, _carry_extras, _fail_aside, _ready_connection, \
    _rel, _size_line, _surface, _thing, done, op

GEN_FACES = {"crowd": 8000, "named": 20000, "principal": 60000, "film": 150000}
GEN_TEXTURE = {"crowd": 1024, "named": 1024, "principal": 2048, "film": 2048}


# ------------------------------------------------------------------------------------------------ O2 generate.model
def _gen_plan(inp) -> dict:
    from .comfy import template as tpl
    kind = str(inp.get("kind") or "prop")
    tier = str(inp.get("tier") or "named")
    model = str(inp.get("model") or ("pixal3d" if kind == "piece" else "trellis2"))
    if model not in tpl.MODELS:
        raise store.StoreError(f"model: one of {', '.join(tpl.MODELS)}")
    ability = f"generate.{model}"
    fmap = tpl.load_map(ability)
    preset = str(inp.get("preset") or "1024")
    pr = (fmap.get("presets") or {}).get(preset)
    if not pr:
        raise store.StoreError(f"preset: one of {', '.join(fmap.get('presets') or {})}")
    if not pr.get("proven") and not inp.get("untested_ok"):
        raise store.StoreError(f"the {preset} preset is not proven yet ({pr.get('note')}); untested_ok: true to try it")
    pic = Path(str(inp.get("picture") or ""))
    if not pic.is_file():
        raise store.StoreError(f"no picture at {pic}")
    return {"kind": kind, "tier": tier, "model": model, "ability": ability, "fmap": fmap, "preset": preset,
            "resolution": int(pr["resolution"]), "faces": int(inp.get("faces") or GEN_FACES.get(tier, 20000)),
            "texture": int(inp.get("texture") or GEN_TEXTURE.get(tier, 1024)), "picture": pic,
            "seed": int(inp["seed"]) if inp.get("seed") not in (None, "") else None}


def _gen_dry(inp, who, ctx):
    p = _gen_plan(inp)
    return {"status": "dry_run", "would": f"generate.model: {p['picture'].name} to a {p['kind']} through {p['model']} at "
            f"{p['resolution']} ({p['faces']:,} triangles, {p['texture']} texture), one job on the first ComfyUI ready for "
            f"{p['ability']}, only if its card lock and queue are free" + (" (or after waiting for them)" if inp.get("wait")
                                                                            else "") +
            "; the result becomes a new asset's stage 00", "changes": 0, "licence_keys": p["fmap"].get("licence_keys")}


@op("generate.model", "change", "A picture to a model through a ComfyUI's own image-to-3D nodes (TRELLIS.2 for things, "
    "Pixal3D for building pieces), at the proven 1024 preset, as one job. It is sent only when the card lock and the "
    "ComfyUI's queue are free (wait: true waits for them instead). Out of memory is never retried. The result becomes "
    "a new asset; the picture is kept as its source.",
    {"picture": "required: the picture's path", "name": "optional", "kind": "optional: prop | piece | vehicle | creature",
     "tier": "optional (default named)", "size": "optional: its real size, {\"height\": m}", "model": "optional: trellis2 | "
     "pixal3d (default by kind)", "preset": "optional: 1024 (proven) | 512 (untested)", "untested_ok": "optional",
     "faces": "optional: triangles (by tier)", "texture": "optional: pixels (by tier)", "seed": "optional",
     "wait": "optional: wait for the card instead of refusing", "test_only": "optional", "picture_note": "optional: where "
     "the picture came from (its own licence travels with it)"}, long=True, dry=_gen_dry)
def _generate(inp, who, ctx):
    from .comfy import template as tpl
    from .comfy.api import Comfy, OutOfMemory, check_against
    from .comfy.queue import Polite
    p = _gen_plan(inp)
    if p["kind"] not in THINGS:
        raise store.StoreError("generate.model here makes things; a person's head comes with the character lane")
    conn, r = _ready_connection(p["ability"])
    if not conn:
        off = [x for x in r.get("stages_off") or [] if x["stage"].startswith("generate.model")]
        raise store.StoreError(f"no ComfyUI is ready for {p['ability']} (comfy.check names the gap)"
                               + (f": {off[0]}" if off else ""))
    keys = list(p["fmap"].get("licence_keys") or [])
    say = ctx.get("say") or (lambda m: None)
    s = settings.load()
    pol = Polite(conn, s, say=say)
    _card_free_or_refuse(conn, pol, bool(inp.get("wait")))
    c = Comfy(conn)
    info = c.object_info()
    slug = store.slug(str(inp.get("name") or p["picture"].stem))
    image_name = c.upload_image(p["picture"])
    prefix = f"polysmith/gen_{slug}_{int(time.time())}"
    from .comfy import byow
    mine = byow.in_use(p["ability"])                 # a brought workflow in use for this ability is what is sent (P0.1)
    if mine:
        try:
            prompt = byow.build_prompt(mine, {"POLYSMITH_IMAGE": image_name, "POLYSMITH_OUT_MODEL": prefix,
                                              "POLYSMITH_RESOLUTION": p["resolution"], "POLYSMITH_FACES": p["faces"],
                                              "POLYSMITH_TEXTURE": p["texture"]}, p["seed"])
        except byow.WorkflowError as e:
            raise store.StoreError(f"the brought workflow {mine.get('name')!r} cannot be sent: {e} "
                                   "(comfy.workflow_check says what it lacks)")
        keys = ["comfyui", mine["ledger_key"]]
        log.get("things").info("generate.model sends the brought workflow %s for %s", mine.get("name"), p["ability"])
    else:
        prompt = tpl.build_prompt(tpl.load(), info, p["fmap"], image_name, p["resolution"], p["faces"], p["texture"],
                                  prefix, p["seed"])
    bad = [x for x in check_against(prompt, info) if "LoadImage" not in x]
    if bad:
        raise store.StoreError("the request does not fit this ComfyUI: " + "; ".join(bad[:5]))
    tmp = paths.ensure(paths.local() / "tmp") / f"{slug}_{int(time.time())}.glb"
    t0 = time.time()
    try:
        entry = pol.run(prompt, f"generate {slug}", timeout_sec=3600, heavy=True)
    except OutOfMemory as e:
        raise store.StoreError(f"out of memory at {p['resolution']} on {conn['name']}: not retried. The step down is the "
                               f"512 preset (untested_ok: true) on a card this size; ComfyUI said: {str(e)[:400]}")
    out = c.collect(entry, prefix, (".glb",), Path(conn["output_folder"]) if conn.get("output_folder") else None,
                    t0 - 5, tmp)
    secs = round(time.time() - t0, 1)
    try:
        version = (c.system_stats(timeout=5).get("system") or {}).get("comfyui_version")
    except Exception:  # noqa: BLE001
        version = None
    prov = {"kind": "model_3d", "model": p["model"], "resolution": p["resolution"], "faces": p["faces"],
            "texture": p["texture"], "seed": p["seed"], "seconds": secs, "comfyui": version, "connection": conn["name"],
            "picture": {"file": p["picture"].name, "note": str(inp.get("picture_note") or f"given by {who}")}}
    rec = store.create(out, slug, p["kind"], p["tier"], inp.get("size"), who, bool(inp.get("test_only")),
                       f"generated from {p['picture'].name}", provenance=prov)
    shutil.copyfile(p["picture"], store.folder(rec["id"]) / "in" / p["picture"].name)
    rec["sources"].append({"file": f"in/{p['picture'].name}", "sha256": store.sha256(p["picture"]), "role": "picture",
                           "from": str(p["picture"]), "taken_in": store.now(), "provenance": prov["picture"]})
    store.save(rec)
    prov["workflow"] = mine["name"] if mine else "shipped"
    st, d = store.begin_stage(rec, "generate.model", who, {k: prov[k] for k in ("model", "resolution", "faces", "texture",
                                                                               "seed", "workflow")}, ["polysmith"] + keys)
    shutil.copyfile(out, d / "model.glb")
    store.finish_stage(rec, st, ctx.get("run_id", ""), prov)
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, "seconds": secs, "model": p["model"],
                 "size_m_as_made": _size_line(d / "model.glb"), "axes": AXES},
                "recipe.run prop_finish (mend, tidy to its real size, measure, levels, collision, the gate)")


# ------------------------------------------------------------------------------------------------ mark.parts (painted)
@op("mark.parts", "change", "A part name for every triangle. Paint each part as a region (or box) on one or more mark views "
    "with mark.add (purpose part, the part's name as the mark's name); mark.parts lifts and votes them, gives a triangle "
    "two parts claim to the one more views agree on, and calls what no part covers 'body'. The route that masks each view "
    "by a part's name (picture.segment) waits for a tested workflow and its method's patent look.",
    {"asset": "required", "names": "required: the part names (each a mark of that name)",
     "rest": "optional: the name for what no part covers (default body)"})
def _mark_parts(inp, who, ctx):
    from . import marks
    rec = store.load(_asset(inp))
    names = inp["names"] if isinstance(inp["names"], list) else [inp["names"]]
    names = [store.slug(n) for n in names]
    have = rec.get("marks") or {}
    missing = [n for n in names if n not in have]
    if missing:
        raise store.StoreError(f"no mark {', '.join(missing)}: paint each part on the mark views first (mark.views, then "
                               "mark.add kind region, purpose part, name = the part)")
    marks.lift(rec["id"], names, who)
    rec = store.load(rec["id"])
    cur = store.current_stage(rec)
    from .geom.meshio import Glb
    nF = len(Glb.load(store.current_model(rec)).mesh()["F"])
    votes = np.zeros((len(names), nF), np.int32)
    stale = []
    for i, n in enumerate(names):
        faces, mk = marks.faces_of(rec["id"], n)
        if mk.get("model_sha256") != (cur.get("output") or {}).get("sha256"):
            stale.append(n)
            continue
        views = max(1, len(mk.get("views") or []))
        votes[i, np.asarray(faces, np.int64)] = views
    if stale:
        raise store.StoreError(f"{', '.join(stale)} were painted on an earlier model; paint them again on new views")
    claimed = votes.max(0) > 0
    part = np.where(claimed, votes.argmax(0), -1)
    both = int(((votes > 0).sum(0) > 1).sum())
    rest = store.slug(str(inp.get("rest") or "body"))
    labels = names + [rest]
    lab = np.where(part >= 0, part, len(names))
    out = {"asset": rec["id"], "stage": store.stage_dir(rec, cur).name,
           "model_sha256": (cur.get("output") or {}).get("sha256"), "labels": labels, "face_label": lab.tolist(),
           "counts": {labels[k]: int((lab == k).sum()) for k in range(len(labels))}, "overlaps": both,
           "by": who, "at": store.now(), "route": "painted"}
    p = marks.marks_dir(rec["id"]) / "parts.json"
    if p.exists():
        store.move_aside(rec["id"], p, "parts_before")
    p.write_text(json.dumps(out), encoding="utf-8")
    rec["parts"] = {"labels": labels, "counts": out["counts"], "stage": out["stage"], "file": "marks/parts.json"}
    store.save(rec)
    return done({k: v for k, v in out.items() if k != "face_label"},
                "mesh.uv parts: [...] (one chart group each), or mesh.split_part part: <name>")


def parts_of(rec: dict) -> dict | None:
    from . import marks
    p = marks.marks_dir(rec["id"]) / "parts.json"
    if not p.is_file():
        return None
    d = json.loads(p.read_text(encoding="utf-8"))
    cur = store.current_stage(rec)
    if d.get("model_sha256") != (cur.get("output") or {}).get("sha256"):
        return None
    return d


# ------------------------------------------------------------------------------------------------ O12 mesh.split_part
def _loops(F: np.ndarray) -> list[list[int]]:
    """The boundary loops of a triangle set (vertex indices in order)."""
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    key = np.sort(E, 1)
    _, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    bd = E[cnt[inv.ravel()] == 1]
    nxt = {}
    for a, b in bd:
        nxt.setdefault(int(a), []).append(int(b))
    loops, used = [], set()
    for start in list(nxt):
        if start in used:
            continue
        loop, v = [], start
        while v not in used and v in nxt:
            used.add(v)
            loop.append(v)
            v = nxt[v][0]
        if len(loop) >= 3:
            loops.append(loop)
    return loops


def _cap(P: np.ndarray, F: np.ndarray, flip: bool) -> tuple[np.ndarray, np.ndarray, int]:
    """Close each boundary loop with a fan from its centre. Returns (P, F, holes closed)."""
    loops = _loops(F)
    P2, F2 = [P], [F]
    n = len(P)
    for loop in loops:
        c = P[loop].mean(0)
        P2.append(c[None])
        ci = n
        n += 1
        fan = np.array([[loop[i], loop[(i + 1) % len(loop)], ci] for i in range(len(loop))])
        F2.append(fan[:, [1, 0, 2]] if not flip else fan)
    return np.concatenate(P2), np.concatenate(F2), len(loops)


def _split_dry(inp, who, ctx):
    rec = store.load(_asset(inp))
    how = f"the part {inp['part']!r} (mark.parts)" if inp.get("part") else "a plane"
    return {"status": "dry_run", "would": f"mesh.split_part on {rec['id']}: {how} cut off as its own node, both holes "
            "capped, its pivot set and a socket named on the body. A new stage.", "changes": 0}


@op("mesh.split_part", "change", "Cut a door, lid, wheel or handle off as its own piece: by a part's triangles (mark.parts) "
    "or by a plane ({\"point\": [x,y,z], \"normal\": [x,y,z]} in metres: the side the normal points to is the part). Both "
    "holes are capped; the part becomes its own node with its pivot at a hinge mark, a point, or (by default) where it "
    "joined the body; the body gets a named socket there. Run it after the finishing stages (they treat a model as one "
    "surface). A new stage.",
    {"asset": "required", "part": "optional: a part name from mark.parts", "plane": "optional: {point, normal}",
     "name": "optional: the part's node name (default the part's)", "pivot": "optional: [x, y, z] in metres",
     "hinge": "optional: the name of a hinge mark (purpose hinge): the pivot goes on its line"},
    dry=_split_dry)
def _split_part(inp, who, ctx):
    from . import marks
    from .geom.surface import write
    from .ops_things import _one_material
    rec = store.load(_asset(inp))
    _thing(rec)
    src = store.current_model(rec)
    S = _surface(src)
    maps, factors = _one_material(S)
    if inp.get("part"):
        d = parts_of(rec)
        if not d:
            raise store.StoreError("no parts on the current model: mark.parts first")
        nm = store.slug(inp["part"])
        if nm not in d["labels"]:
            raise store.StoreError(f"no part {nm!r}; the parts are {', '.join(d['labels'])}")
        sel = np.asarray(d["face_label"]) == d["labels"].index(nm)
        pname = store.slug(inp.get("name") or nm)
    elif inp.get("plane"):
        pl = inp["plane"]
        pt, nrm = np.asarray(pl["point"], float), np.asarray(pl["normal"], float)
        nrm /= np.linalg.norm(nrm)
        cen = S.P[S.F].mean(1)
        sel = (cen - pt) @ nrm > 0
        pname = store.slug(inp.get("name") or "part")
    else:
        raise store.StoreError("say which part: part (from mark.parts) or plane {point, normal}")
    if not sel.any() or sel.all():
        raise store.StoreError("the part would be nothing, or everything; check the part or the plane")
    from .geom.surface import weld

    def piece(mask, flip):
        Fm = S.F[mask]
        used, inv = np.unique(Fm.ravel(), return_inverse=True)
        Fl = inv.reshape(-1, 3)
        Pw, Fw, vmap = weld(S.P[used], Fl)             # loops are found on positions, not texture seams
        P2, F2, holes = _cap(Pw, Fw, flip)
        # the cap's triangles reuse welded vertices; give the piece its own vertex list with texture coordinates by
        # nearest original vertex (the cap is unseen inside the join)
        first = np.zeros(len(Pw), np.int64)
        first[vmap] = np.arange(len(vmap))
        UVw = S.UV[used][first]
        Nw = S.N[used][first]
        UV2 = np.concatenate([UVw, np.repeat(UVw.mean(0, keepdims=True), len(P2) - len(Pw), 0)])
        N2 = np.concatenate([Nw, np.zeros((len(P2) - len(Pw), 3)) + [0, 1, 0]])
        return P2, F2, UV2, N2, holes, Pw[np.unique(np.concatenate(_loops(Fw)))] if holes else Pw

    Pb, Fb, UVb, Nb, hb, _rim_b = piece(~sel, False)
    Pp, Fp, UVp, Np, hp, rim = piece(sel, False)
    pivot, axis, how = None, None, "where it joined the body"
    if inp.get("pivot") is not None:
        pivot, how = np.asarray(inp["pivot"], float), "given"
    elif inp.get("hinge"):
        faces, mk = marks.faces_of(rec["id"], inp["hinge"])
        if not faces:
            raise store.StoreError(f"no lifted hinge mark {inp['hinge']!r} (mark.add purpose hinge, then mark.lift)")
        C = S.P[S.F[np.asarray(faces)]].mean(1)
        c0 = C.mean(0)
        w, v = np.linalg.eigh((C - c0).T @ (C - c0))
        axis = v[:, np.argmax(w)]
        pivot, how = c0, f"on the hinge mark {inp['hinge']!r}"
    else:
        pivot = rim.mean(0)
    st, d = _begin(rec, "mesh.split_part", who, {"part": pname, "pivot": pivot.tolist(), "how": how,
                                                 "axis": None if axis is None else axis.tolist()}, ["polysmith"])
    try:
        write(d / "model.glb", [{"P": Pb, "F": Fb, "UV": UVb, "N": Nb, "name": "body"},
                                {"P": Pp - pivot, "F": Fp, "UV": UVp, "N": Np, "name": pname, "translation": pivot.tolist(),
                                 "extras": {"polysmith_part": {"pivot_m": pivot.tolist(), "pivot_from": how,
                                                               "axis": None if axis is None else axis.tolist()}}}],
              maps, factors, name=rec["id"], extra_nodes=[{"name": f"socket_{pname}", "translation": pivot.tolist()}])
    except Exception:
        _fail_aside(rec, d)
        raise
    said = _carry_extras(rec, d, True)
    store.finish_stage(rec, st, ctx.get("run_id", ""), {"part": pname, "pivot_m": pivot.tolist(), "holes_capped":
                                                        {"body": hb, "part": hp}, "said": said})
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, "part": pname,
                 "pivot_m": [round(float(x), 4) for x in pivot], "pivot_from": how, "socket": f"socket_{pname}",
                 "triangles": {"body": int(len(Fb)), "part": int(len(Fp))}, "holes_capped": {"body": hb, "part": hp},
                 "said": said, "axes": AXES}, "mesh.articulate (its joint), then polysmith_look")


# ------------------------------------------------------------------------------------------------ O17 mesh.articulate
@op("mesh.articulate", "change", "A moving part's joint, by marks first: hinge (turns about an axis) or slide (moves along "
    "one), its axis (from the part's hinge mark, or given in metres-space as [x, y, z]), and how far it goes (degrees for "
    "a hinge, metres for a slide). Written onto the part's node (its pivot is already the hinge) and as joints.json. "
    "A new stage.",
    {"asset": "required", "part": "required: the part's node name (from mesh.split_part)",
     "joint": "required: hinge | slide", "axis": "optional: [x, y, z] (default the hinge mark's line, else +Y)",
     "range": "required: [from, to] in degrees (hinge) or metres (slide)", "hinge": "optional: a hinge mark's name"})
def _articulate(inp, who, ctx):
    from . import marks
    from .geom.meshio import Glb
    rec = store.load(_asset(inp))
    _thing(rec)
    src = store.current_model(rec)
    g = Glb.load(src)
    pname = store.slug(inp["part"])
    ni = next((i for i, n in enumerate(g.j.get("nodes", [])) if n.get("name") == pname), None)
    if ni is None:
        raise store.StoreError(f"no part node {pname!r} in the current model (mesh.split_part makes one)")
    kind = str(inp["joint"]).lower()
    if kind not in ("hinge", "slide"):
        raise store.StoreError("joint: hinge or slide")
    rng = [float(x) for x in inp["range"]]
    axis, from_ = None, "given"
    if inp.get("axis") is not None:
        axis = np.asarray(inp["axis"], float)
    elif inp.get("hinge"):
        faces, _mk = marks.faces_of(rec["id"], inp["hinge"])
        if faces:
            S = _surface(store.model_of(rec, store.live_stages(rec)[-2]["n"]) if len(store.live_stages(rec)) > 1 else src)
            C = S.P[S.F[np.asarray(faces)]].mean(1) if max(faces) < len(S.F) else None
            if C is not None:
                w, v = np.linalg.eigh((C - C.mean(0)).T @ (C - C.mean(0)))
                axis, from_ = v[:, np.argmax(w)], f"the hinge mark {inp['hinge']!r}"
    if axis is None:
        ex = (g.j["nodes"][ni].get("extras") or {}).get("polysmith_part") or {}
        axis = np.asarray(ex["axis"]) if ex.get("axis") else np.array([0.0, 1.0, 0.0])
        from_ = "the split's hinge mark" if ex.get("axis") else "up (+Y), by default"
    axis = axis / np.linalg.norm(axis)
    joint = {"part": pname, "joint": kind, "axis": [round(float(x), 6) for x in axis], "axis_from": from_,
             "range": rng, "units": "degrees" if kind == "hinge" else "metres",
             "pivot_m": g.j["nodes"][ni].get("translation", [0, 0, 0])}
    st, d = _begin(rec, "mesh.articulate", who, joint, ["polysmith"])
    try:
        node = g.j["nodes"][ni]
        node.setdefault("extras", {})["polysmith_joint"] = joint
        g.save(d / "model.glb")
        prev = store.stage_dir(rec, store.current_stage(rec)) / "joints.json"
        joints = json.loads(prev.read_text(encoding="utf-8")) if prev.is_file() else {"joints": []}
        joints["joints"] = [j for j in joints["joints"] if j["part"] != pname] + [joint]
        (d / "joints.json").write_text(json.dumps(joints, indent=1), encoding="utf-8")
    except Exception:
        _fail_aside(rec, d)
        raise
    said = _carry_extras(rec, d, False)
    store.finish_stage(rec, st, ctx.get("run_id", ""), {"joint": joint, "said": said})
    return done({"asset": rec["id"], "stage": store.stage_dir(rec, st).name, "joint": joint, "said": said, "axes": AXES})
