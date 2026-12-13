"""Build F, H3: costume as its own asset. An outfit made apart (a .glb of the clothes alone, modelled on a body in the
shared layout's frame and size) is taken in once and worn by any person:

    costume.new    the outfit taken in as its own asset (kind costume): its file, its own record
    costume.wear   a person put in an outfit: its weights from the body by match and fill (copied where the cloth lies
                   close to the skin and faces the same way, solved smoothly everywhere else), the body's faces under
                   it hidden (left out of the drawn mesh, never deleted: the stage before keeps them), its own material.
                   Always from the person's newest stage that wears nothing, so wearing another outfit changes clothes.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import store
from .ops import AXES, done, op, _asset, _rel

UNDER_MM = 30.0          # a body vertex this close behind the cloth is under it
TOUCH_MM = 100.0         # cloth this far from the skin still takes the skin's weights by match (else it is solved)


@op("costume.new", "change", "H3: an outfit made apart (a .glb of the clothes alone, on a body in the shared layout's "
    "frame and size) taken in as its own asset (kind costume), to be worn by any person with costume.wear.",
    {"file": "required: the outfit (.glb)", "name": "optional", "made_on_height_m": "optional: the height of the body it "
     "was made on (each wearer's own height scales it)"})
def _costume_new(inp, who, ctx):
    f = Path(str(inp["file"]))
    rec = store.create(f, str(inp.get("name") or f.stem), "costume", "principal", None, who,
                       note="an outfit made apart (build F, H3)")
    if inp.get("made_on_height_m"):
        rec["costume"] = {"made_on_height_m": float(inp["made_on_height_m"])}
        store.save(rec)
    return done({"asset": rec["id"], "file": rec["sources"][0]["file"]}, "costume.wear on a person")


def _undressed(rec):
    """The person's newest stage that wears nothing (costume.wear always starts from it)."""
    for s in reversed(store.live_stages(rec)):
        if s.get("op") != "costume.wear" and (store.stage_dir(rec, s) / "model.glb").is_file():
            return s, store.stage_dir(rec, s) / "model.glb"
    raise store.StoreError(f"{rec['id']} has no model to dress")


@op("costume.wear", "change", "H3: a person put in an outfit (a costume asset): the outfit's weights from the body by "
    "match and fill, the body's faces under it hidden from the drawn mesh (the stage before keeps them), its own "
    "material; from the person's newest stage that wears nothing, so another outfit changes clothes. A new stage.",
    {"asset": "required: a person", "costume": "required: a costume asset", "hide_body": "optional: true (default)"},
    long=True)
def _costume_wear(inp, who, ctx):
    from .body import glbedit, weights as bw
    from .body.skinned import Skinned
    from .geom.meshio import Glb
    from .ops_body import _prims_of
    from scipy.spatial import cKDTree
    rec = store.load(_asset(inp))
    crec = store.load(str(inp["costume"]))
    if crec.get("kind") != "costume":
        raise store.StoreError(f"{crec['id']} is not a costume (costume.new takes one in)")
    _s0, src = _undressed(rec)
    cfile = store.current_model(crec) if store.live_stages(crec) else store.folder(crec["id"]) / crec["sources"][0]["file"]
    st, d = store.begin_stage(rec, "costume.wear", who, {"costume": crec["id"], "from": src.parent.name},
                              ["polysmith", "polysmith_costume"])
    try:
        s = Skinned.load(src)
        prims = _prims_of(s)
        nj = len(s.g.j["skins"][0]["joints"])
        body = [p for p in prims if p["mesh"] == "Body"]
        body_ids = {id(p) for p in body}
        if not body:
            raise store.StoreError("the person has no Body mesh to take weights from")
        base, Pb, Fb, Wb = 0, [], [], []
        for p in body:
            Pb.append(p["P"])
            Fb.append(p["F"] + base)
            Wb.append(bw.dense(p["J"], p["W"], nj))
            base += len(p["P"])
        Pb, Fb, Wb = np.concatenate(Pb), np.concatenate(Fb), np.concatenate(Wb)
        cg = Glb.load(cfile)
        cm = cg.mesh()
        Pc, Fc = np.asarray(cm["P"], float), np.asarray(cm["F"], np.int64)
        UVc = np.asarray(cm["UV"], float) if cm.get("UV") is not None else np.zeros((len(Pc), 2))
        made_h = (crec.get("costume") or {}).get("made_on_height_m")
        if made_h:
            h = float(np.ptp(Pb[:, 1]))
            y0 = float(Pb[:, 1].min())
            Pc = (Pc - [0, y0, 0]) * (h / made_h) + [0, y0, 0]
        mt = bw.match_and_fill(Pb, Fb, Wb, Pc, Fc, TOUCH_MM / 1000.0)
        from .hair import common as HC
        Nc = HC.vertex_normals(Pc, Fc)
        # the body under the cloth: behind the cloth's surface and close to it
        tree = cKDTree(Pc)
        dist, ix = tree.query(Pb)
        behind = ((Pb - Pc[ix]) * Nc[ix]).sum(1) < 0
        under = behind & (dist < UNDER_MM / 1000.0)
        hidden_faces = 0
        out_prims = []
        base = 0
        for p in prims:
            if id(p) in body_ids and inp.get("hide_body", True) is not False:
                n = len(p["P"])
                u = under[base:base + n]
                keep = ~u[p["F"]].all(1)
                hidden_faces += int((~keep).sum())
                q = dict(p)
                q["F"] = p["F"][keep]
                out_prims.append(q)
                base += n
            else:
                if id(p) in body_ids:
                    base += len(p["P"])
                out_prims.append(p)
        # the outfit's own material (its first picture, as made)
        mats = list(s.g.j.get("materials", []))
        cmat = {"name": "Costume", "pbrMetallicRoughness": {"metallicFactor": 0.0, "roughnessFactor": 0.8},
                "doubleSided": True}
        cmats = cm.get("materials") or []
        if cmats:
            try:
                img = cg.texture_image(cmats[0], "baseColorTexture")
                if img is not None:
                    cmat["pbrMetallicRoughness"]["baseColorTexture"] = {"index": 0, "image": img.convert("RGBA")}
            except Exception:  # noqa: BLE001 - an outfit without a picture keeps its plain colour
                pass
        mats.append(cmat)
        J4, W4 = glbedit.dense_to_j4(mt["W"], np.arange(nj))
        out_prims.append({"mesh": "Costume", "P": Pc, "N": Nc, "UV": UVc, "J": J4, "W": W4, "F": Fc,
                          "material": len(mats) - 1, "targets": None})
        glbedit.write(src, d / "model.glb", out_prims, materials=mats)
        res = {"costume": crec["id"], "from_stage": src.parent.name, "costume_vertices": int(len(Pc)),
               "weights": {"matched": mt["matched"], "filled": mt["filled"]}, "body_faces_hidden": hidden_faces,
               "body_faces": int(len(Fb))}
        store.finish_stage(rec, st, ctx.get("run_id", ""), res)
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    return done({"asset": rec["id"], "stage": d.name, **res, "axes": AXES}, "body.gate, person.deliver")
