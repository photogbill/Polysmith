"""Phase 8's later builds (8b to 8e; block B of build F): the skin's colour as layers, its relief and shading pictures,
its states, the whole body's skin, its profile and its tiers. On a skin asset (skin.new) after skin.base, or on any
head asset in place. Registered with ops.py's own @op; every changing operation checkpoints first.

    skin.layers    8b: K8 pigment (melanin and blood), K10 colour by region, K11 make-up as its own layer (the bare
                   face from the same bake: `makeup: none`), K12 features kept sharp
    skin.relief    8c: K13 the pores' tiling detail and its region mask (spacing fitted to the portrait), K14 wrinkle
                   sets driven by shape weights, K15 thickness by an inward ray, roughness by region
    skin.states    8d: K17 flush, pallor, sweat, tears, grime, a bruise, sun as packed masks and one number each
    skin.pack      8e: K21 the tier's pictures packed into the head's .glb (extras name each and what drives it), the
                   memory said
    skin.profile   K22: human (default), synthetic, as_made
    skin.body      8e: K19 the joined figure's bare skin moved onto the head's pigment tone; the joins measured
"""
from __future__ import annotations

import json
from pathlib import Path

from . import paths, store
from .ops import AXES, done, op, _asset, _rel
from .ops_head import _finish_state_stage, _head, _landmarks, _next_state_stage, _tpl_vid


def _profile(rec) -> dict:
    from .skin import layers as L
    name = str((rec.get("skin") or {}).get("profile") or "human")
    return {"name": name, **L.PROFILES.get(name, L.PROFILES["human"])}


def _surface(t, P, W, H):
    """The skin sheet's texel map, each texel's point on the head, its real-mm scale and the eye distance in units."""
    import numpy as np
    from .head import bake as hb
    tx = hb.texel_map(t, W, H)
    X = np.einsum("ij,ijk->ik", tx["w"], P[t["F"][tx["face"]]])
    cL, cR = P[t["parts"]["eyeball_L"]].mean(0), P[t["parts"]["eyeball_R"]].mean(0)
    io = float(np.linalg.norm(cL - cR))
    return tx, X, 63.0 / max(io, 1e-9), io


def _on_sheet(tx, vals, H, W, fill=0.0):
    import numpy as np
    out = np.full((H, W) + np.shape(vals)[1:], fill, dtype=np.float32)
    out[tx["ys"], tx["xs"]] = vals
    return out


def _regions(t, P, tx, X, io):
    import numpy as np
    from .head import leftovers as lo
    from .skin import layers as L
    vid, tpl = _tpl_vid(t)
    reg = lo.regions(t, tpl["points"], vid)
    ears = (tx["w"] * reg["ears"][t["F"][tx["face"]]].astype(float)).sum(1)
    return L.region_masks(X, P, vid, io, ears=ears), vid


def _portrait_sheet(rec, t, P, W, H, say):
    """Build R, R2.2: the pinned, delit portrait skin.base laid on the head, sampled at every texel its camera sees
    (base.portrait_on_sheet). None when skin.base has not run (no pinned portrait beside it)."""
    import numpy as np
    from PIL import Image
    from .skin import base as sb
    pin_pic = next((store.stage_dir(rec, s) / "portrait_pinned.png" for s in reversed(store.live_stages(rec))
                    if s["op"] == "skin.base" and (store.stage_dir(rec, s) / "portrait_pinned.png").is_file()), None)
    sk = rec.get("skin") or {}
    if pin_pic is None:
        say("skin.layers: no pinned portrait (skin.base has not run): the eye make-up is not read from the portrait")
        return None
    portrait = np.asarray(Image.open(pin_pic).convert("RGB"))
    if (sk.get("pin") or {}).get("camera"):
        cam = json.loads((paths.root() / sk["pin"]["camera"]).read_text(encoding="utf-8"))["camera"]
    else:
        from .ops_skin import _camera
        cam = _camera(rec, t, P, portrait.shape)[0]["camera"]
    # never the eye openings (the portrait's irises and whites lie there; the lids' sheet texels can see into them):
    # skin.base's own mask, in the portrait before pinning, carried through the same pin
    from .head import bake as hb
    from .ops_skin import _p2
    from .skin import common as C
    keep = (~hb.eye_openings(_p2(rec), portrait.shape[:2])).astype(np.float32)
    keep = np.clip(C.blur(keep, 1.5), 0, 1) ** 2
    if (sk.get("pin") or {}).get("field"):
        from .skin import pin as sp
        z = np.load(paths.root() / sk["pin"]["field"])
        keep = sp.apply((keep[..., None] * 255).round().astype(np.uint8), {"dx": z["dx"], "dy": z["dy"]})[..., 0] / 255.0
    col, wt, _tx = sb.portrait_on_sheet(t, P, portrait, cam, W, H, keep=keep)
    say(f"skin.layers: the portrait laid on the sheet from {pin_pic.parent.name} ({float((wt > 0.5).mean()):.1%} of the sheet seen, "
        "eye openings left out)")
    return col, wt


@op("skin.layers", "change", "8b: the skin's colour as layers. K8: each texel split into melanin, blood and shading; K10: "
    "warmer cheeks, nose and ears, cooler jaw and under the eyes, as blood, only where the portrait does not see; K11: "
    "make-up (lips, lids, liner, blush) lifted off as its own layer with its own roughness, the lid's margin skin and "
    "shadow only; K12: moles and freckles found and kept sharp. The made-up and the bare face both from this one bake "
    "(`makeup: none` puts the bare one on the head). A new stage; a checkpoint first.",
    {"asset": "required", "makeup": "optional: as_portrait (default) | none", "region_amount": "optional (1.0)"},
    long=True)
def _skin_layers(inp, who, ctx):
    import numpy as np
    from PIL import Image
    from .head import template as tm
    from .skin import common as C, layers as L
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    h = _head(rec)
    t = tm.load(h["template"])
    prof = _profile(rec)
    src_st, state, st, d = _next_state_stage(rec, "skin.layers", who, {"makeup": inp.get("makeup") or "as_portrait",
                                                                        "profile": prof["name"]},
                                             ["polysmith", "polysmith_skin_layers", t["licence_key"]])
    try:
        P = np.asarray(state["P"], float)
        base_img = state["textures"]["base"].convert("RGB")
        rgb = np.asarray(base_img, float)
        H, W = rgb.shape[:2]
        tx, X, mmu, io = _surface(t, P, W, H)
        masks_t, vid = _regions(t, P, tx, X, io)
        masks = {k: _on_sheet(tx, v, H, W) for k, v in masks_t.items()}
        have = _on_sheet(tx, np.ones(len(tx["ys"])), H, W) > 0.5
        pw_file = next((store.stage_dir(rec, s) / "portrait_weight.png" for s in reversed(store.live_stages(rec))
                        if (store.stage_dir(rec, s) / "portrait_weight.png").is_file()), None)
        pw = (np.asarray(Image.open(pw_file).convert("L"), float) / 255.0) if pw_file else np.zeros((H, W))
        if pw.shape != (H, W):
            pw = np.asarray(Image.fromarray((pw * 255).astype(np.uint8)).resize((W, H)), float) / 255.0
        res = {"profile": prof["name"]}
        if prof.get("measure_only"):
            p = L.split(rgb)
            res["tone"] = L.tone_numbers(p, have)
            res["note"] = "as_made: measured, never changed"
            _finish_state_stage(rec, st, d, ctx, t, state, res, include_shapes=True)
            return done({"asset": rec["id"], "stage": d.name, **res})
        p = L.split(rgb)
        skin = have & (masks["lips"] < 0.1) & (masks["brows"] < 0.1) & (masks["upper_lid"] < 0.1)
        res["tone"] = L.tone_numbers(p, skin)
        texel_mm = 1.0 / max(float(np.sqrt(have.sum()) / 300.0), 1e-6)       # rough: about 300 mm across the sheet's skin
        sig = max(1.5, 0.6 / max(texel_mm, 1e-6))
        feat = L.features(p, have, skin, sig) if prof.get("makeup", True) else np.zeros((H, W))
        mk = L.makeup(rgb, p, masks, have, sig * 3, feat) if prof.get("makeup", True) else None
        made_up = rgb if mk is None else rgb
        bare = rgb if mk is None else mk["bare"]
        # build R, R2.2: the eye make-up read from the portrait itself (the head's sheet carries none on the lids since
        # block R1), laid over the made-up face only
        eye = None
        if prof.get("makeup", True):
            # the lids' hard-edged pale patches go first, on both faces (the bare face keeps no patch either)
            sm, lid_zone = L.smooth_lids(bare, masks, have, sig * 3)
            bare = sm
            made_up, _z = L.smooth_lids(made_up, masks, have, sig * 3)
            C.save_grey(d / "skin_lids_smoothed.png", lid_zone)
            # the eye make-up measured in the portrait round each eye and laid with the head's own lids: the head's
            # open eyes do not lie where the portrait's do on the sheet, so a texel-by-texel read smears the
            # portrait's lashes and irises over the lids (tried first: skin_portrait_sheet.png shows it)
            from .ops_skin import _p2
            sk_ = rec.get("skin") or {}
            delit_f = paths.root() / sk_["delit"]["file"] if (sk_.get("delit") or {}).get("file") else None
            pic = np.asarray(Image.open(delit_f).convert("RGB")) if delit_f is not None and delit_f.is_file() else None
            if pic is None:
                from .ops_skin import _portrait
                pic = _portrait(rec)
            meas = L.measure_eye_makeup(pic, _p2(rec))
            res["makeup_eye_measured"] = meas
            if meas.get("zones"):
                eye = L.paint_eye_makeup(made_up, meas, masks)
                made_up = eye["made"]
                res["makeup_eye"] = {"share_of_sheet": eye["share"], "darkest_share": L.EYE_MAKEUP_DARKEST,
                                     "liner_darkest_share": L.LINER_DARKEST}
                C.save_grey(d / "skin_makeup_eye_alpha.png", eye["alpha"])
                say("skin.layers: eye make-up measured in the portrait: " + ", ".join(
                    f"{k} strength {v.get('strength')} ratio {v.get('ratio')}" for k, v in meas["zones"].items()))
            ps = _portrait_sheet(rec, t, P, W, H, say)
            if ps is not None:
                # the lips' own colour from the portrait where it sees them squarely
                lips = L.makeup_from_portrait(made_up, ps[0], ps[1], {**masks, "eye_shadow": np.zeros_like(masks["lips"]),
                                                                    "lid_margin": np.zeros_like(masks["lips"])},
                                              have, sig * 3, feat)
                made_up = lips["made"]
                if eye is not None:
                    take = lips["layer"][..., 3] > eye["layer"][..., 3]
                    eye["layer"][take] = lips["layer"][take]
                else:
                    eye = {"layer": lips["layer"]}
                Image.fromarray(np.clip(ps[0], 0, 255).astype(np.uint8)).save(d / "skin_portrait_sheet.png")
        # K10 on both, under the portrait
        if prof.get("region_colour", True):
            pb, used = L.region_colour(L.split(bare), masks, pw, float(inp.get("region_amount") or 1.0))
            pm, _u = L.region_colour(L.split(made_up), masks, pw, float(inp.get("region_amount") or 1.0))
            res["region_blood"] = used
        else:
            pb, pm = L.split(bare), L.split(made_up)
        if not prof.get("blood", True):
            for q in (pb, pm):
                q["blood"] = np.full_like(q["blood"], float(np.median(q["blood"][have])))
        bare_c = L.compose(pb)
        made_c = L.compose(pm)
        # K12: the features laid back sharp on both (a region shift must never soften a mole)
        f3 = feat[..., None]
        bare_c = bare_c * (1 - f3) + rgb * f3
        made_c = made_c * (1 - f3) + rgb * f3
        Image.fromarray(np.clip(bare_c, 0, 255).astype(np.uint8)).save(d / "skin_bare.png")
        Image.fromarray(np.clip(made_c, 0, 255).astype(np.uint8)).save(d / "skin_made_up.png")
        if mk is not None:
            if eye is not None:
                # one make-up layer: the eye make-up from the portrait where it is stronger than the sheet's own
                take = eye["layer"][..., 3] > mk["layer"][..., 3]
                mk["layer"][take] = eye["layer"][take]
            Image.fromarray(mk["layer"], "RGBA").save(d / "skin_makeup.png")
            C.save_grey(d / "skin_makeup_roughness.png", mk["roughness"])
            res["makeup"] = {"share_of_skin": mk["share"], "skin_spread_de": mk["skin_spread_de"]}
        C.save_grey(d / "skin_features.png", feat)
        pig = np.zeros((H, W, 3), np.uint8)
        mel_lo, mel_hi = np.percentile(p["melanin"][have], [1, 99])
        bl_lo, bl_hi = np.percentile(p["blood"][have], [1, 99])
        pig[..., 0] = np.clip((p["melanin"] - mel_lo) / max(mel_hi - mel_lo, 1e-6) * 255, 0, 255)
        pig[..., 1] = np.clip((p["blood"] - bl_lo) / max(bl_hi - bl_lo, 1e-6) * 255, 0, 255)
        Image.fromarray(pig).save(d / "skin_pigment.png")
        res["pigment_scale"] = {"melanin": [float(mel_lo), float(mel_hi)], "blood": [float(bl_lo), float(bl_hi)]}
        res["features_share"] = round(float((feat > 0.5)[have].mean()), 5)
        which = str(inp.get("makeup") or "as_portrait")
        state["textures"]["base"] = Image.fromarray(np.clip(bare_c if which == "none" else made_c, 0, 255).astype(np.uint8))
        state.setdefault("skin", {})["layers_8b"] = {"bare": "skin_bare.png", "made_up": "skin_made_up.png",
                                                     "makeup": "skin_makeup.png" if mk is not None else None,
                                                     "features": "skin_features.png", "pigment": "skin_pigment.png",
                                                     "on_the_head": which, "pigment_scale": res["pigment_scale"]}
        (d / "skin_layers.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
        _finish_state_stage(rec, st, d, ctx, t, state, res, include_shapes=True)
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    return done({"asset": rec["id"], "stage": d.name, **res,
                 "pictures": [_rel(d / x) for x in ("skin_bare.png", "skin_made_up.png", "skin_makeup.png") if (d / x).is_file()]},
                "skin.relief")


@op("skin.relief", "change", "8c: K13 the pores as a small tiling detail normal map (spacing fitted to a sharp patch of the "
    "portrait's own cheek, else the rule's) with a mask of strength and scale by region (none on lips, lids and brows); "
    "K14 wrinkles: each expression shape's squeeze across the skin, lines laid across it, grouped into six sets (brows "
    "up, brows down, squint, smile, nose, lips) packed in two pictures with the shapes that drive each; K15 thickness "
    "by an inward ray (light through ears, nostrils and lids), roughness by region. A new stage; a checkpoint first.",
    {"asset": "required"}, long=True)
def _skin_relief(inp, who, ctx):
    import numpy as np
    from PIL import Image
    from .head import template as tm
    from .skin import common as C, relief as R
    rec = store.load(_asset(inp))
    h = _head(rec)
    t = tm.load(h["template"])
    prof = _profile(rec)
    src_st, state, st, d = _next_state_stage(rec, "skin.relief", who, {"profile": prof["name"]},
                                             ["polysmith", "polysmith_skin_relief", t["licence_key"]])
    try:
        P = np.asarray(state["P"], float)
        W, H = state["textures"]["base"].size
        tx, X, mmu, io = _surface(t, P, W, H)
        masks_t, vid = _regions(t, P, tx, X, io)
        res = {"profile": prof["name"]}
        # K13
        spacing, how = R.PORE_DEFAULT_MM, "the rule's default"
        L_ = _landmarks(rec)
        if L_["portrait"]["found"] and prof.get("pores", True):
            from .ops_skin import _portrait
            sk = rec.get("skin") or {}
            pic = np.asarray(Image.open(paths.root() / sk["delit"]["file"]).convert("RGB")) \
                if (sk.get("delit") or {}).get("file") and (paths.root() / sk["delit"]["file"]).is_file() else _portrait(rec)
            if pic is not None:
                p2 = np.asarray(L_["portrait"]["points_2d"], float)
                c = p2[50].astype(int)
                eye_px = float(np.linalg.norm(p2[33] - p2[263]))
                r = int(max(12, eye_px * 0.12))
                patch = pic[max(0, c[1] - r):c[1] + r, max(0, c[0] - r):c[0] + r]
                spacing, how = R.pore_spacing_mm(patch, 90.0 / max(eye_px, 1e-6))
        res["pores"] = {"spacing_mm": round(spacing, 3), "from": how, "on": bool(prof.get("pores", True))}
        tile = R.pore_tile(512, cell_px=max(5.0, 512 * spacing / 6.0 / 4.0))
        Image.fromarray(R.tile_normal(tile)).save(d / "skin_pores_tile.png")
        pm = R.pore_mask(masks_t)
        pmask = np.zeros((H, W, 3), np.uint8)
        pmask[tx["ys"], tx["xs"], 0] = np.clip(pm[:, 0] * 255 * (1 if prof.get("pores", True) else 0), 0, 255)
        pmask[tx["ys"], tx["xs"], 1] = np.clip(pm[:, 1] * 255, 0, 255)
        Image.fromarray(pmask).save(d / "skin_pores_mask.png")
        res["pores"]["tile_mm"] = 6.0
        from .head.bake import _mm_per_texel
        res["pores"]["sheet_mm"] = round(_mm_per_texel(t, P, tx, W, H) * W, 1)     # the kit tiles pores at true size
        # K14
        shapes = {k: np.asarray(v) for k, v in (state.get("shapes") or {}).items()}
        ws = R.wrinkle_sets(t, P, shapes, tx, X, line_mm=2.2, mm_per_unit=mmu)
        names = list(R.WRINKLE_SETS)
        for i, pack in enumerate((names[:3], names[3:])):
            img = np.zeros((H, W, 3), np.uint8)
            for c_, nm in enumerate(pack):
                img[tx["ys"], tx["xs"], c_] = np.clip(ws["heights"][nm] * 255, 0, 255)
            Image.fromarray(img).save(d / f"skin_wrinkles_{'ab'[i]}.png")
        res["wrinkles"] = {"sets": {nm: {"channel": f"{'ab'[i // 3]}.{'rgb'[i % 3]}", "shapes": ws["drivers"][nm],
                                         "texels": int((ws["heights"][nm] > 0.2).sum())} for i, nm in enumerate(names)},
                           "line_mm": 2.2}
        # K15
        skin_v = np.nonzero(t["skin"])[0]
        th = R.thickness(P, t["F"][np.isin(t["F"], skin_v).all(1)], skin_v, max_units=25.0 / mmu)
        thv = np.full(len(P), 25.0)
        thv[skin_v] = th * mmu
        thin_t = np.clip(1.0 - (np.einsum("ij,ij->i", tx["w"], thv[t["F"][tx["face"]]]) - 3.0) / 17.0, 0, 1)
        C.save_grey(d / "skin_thin_measured.png", _on_sheet(tx, thin_t, H, W))
        rough = R.roughness(masks_t, pm[:, 0])
        if prof.get("roughness_even"):
            rough = np.full_like(rough, float(prof["roughness_even"]))
        C.save_grey(d / "skin_roughness_rule.png", _on_sheet(tx, rough, H, W, 0.55))
        # build R, R2.2: the rule's roughness is what the material draws (the kit reads the material's own roughness
        # picture, green; the packed rule alone was never drawn): the head's own fine variation kept round it
        rp = state["textures"].get("rough")
        if rp is not None:
            ra = np.asarray(rp.convert("RGB")).astype(float)
            if ra.shape[:2] == (H, W):
                g0 = ra[..., 1] / 255.0
                have_r = _on_sheet(tx, np.ones(len(tx["ys"])), H, W) > 0.5
                med = float(np.median(g0[have_r])) if have_r.any() else 0.55
                rule = _on_sheet(tx, rough, H, W, 0.6)
                g1 = np.where(have_r, np.clip(rule + 0.5 * (g0 - med), 0.4, 0.9), g0)
                res["roughness_drawn"] = {"head_median_before": round(med, 3),
                                          "p5_before": round(float(np.percentile(g0[have_r], 5)), 3),
                                          "median_after": round(float(np.median(g1[have_r])), 3),
                                          "p5_after": round(float(np.percentile(g1[have_r], 5)), 3)}
                ra[..., 1] = np.round(g1 * 255.0)
                state["textures"]["rough"] = Image.fromarray(np.clip(ra, 0, 255).astype(np.uint8))
        res["thickness_mm"] = {"ears_p10": round(float(np.percentile(thv[skin_v], 10)), 2),
                               "median": round(float(np.median(thv[skin_v])), 2)}
        state.setdefault("skin", {})["relief_8c"] = {"pores_tile": "skin_pores_tile.png", "pores_mask": "skin_pores_mask.png",
                                                     "wrinkles": ["skin_wrinkles_a.png", "skin_wrinkles_b.png"],
                                                     "wrinkle_sets": res["wrinkles"]["sets"],
                                                     "thin": "skin_thin_measured.png", "roughness": "skin_roughness_rule.png",
                                                     "pores": res["pores"]}
        (d / "skin_relief.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
        _finish_state_stage(rec, st, d, ctx, t, state, res, include_shapes=True)
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    return done({"asset": rec["id"], "stage": d.name, **res}, "skin.states")


@op("skin.states", "change", "8d: K17 the skin's states (flush, pallor, sweat, tears, grime, a bruise, sun), each a region "
    "mask packed into two pictures and one strength a game turns (the kit's skin shader); a sheet of each turned full "
    "is drawn here for a look. A new stage; a checkpoint first.", {"asset": "required"}, long=True)
def _skin_states(inp, who, ctx):
    import numpy as np
    from PIL import Image
    from .head import template as tm
    from .skin import layers as L
    rec = store.load(_asset(inp))
    h = _head(rec)
    t = tm.load(h["template"])
    src_st, state, st, d = _next_state_stage(rec, "skin.states", who, {}, ["polysmith", "polysmith_skin_states", t["licence_key"]])
    try:
        P = np.asarray(state["P"], float)
        W, H = state["textures"]["base"].size
        tx, X, mmu, io = _surface(t, P, W, H)
        masks_t, vid = _regions(t, P, tx, X, io)
        sm = L.state_masks(masks_t, X, P, vid, io)
        sheet_masks = {k: _on_sheet(tx, v, H, W) for k, v in sm.items()}
        packs = L.pack(sheet_masks, L.STATES)
        for i, img in enumerate(packs):
            Image.fromarray(img, "RGBA").save(d / f"skin_states_{'ab'[i]}.png")
        rgb = np.asarray(state["textures"]["base"].convert("RGB"), float)
        p = L.split(rgb)
        row = []
        small = (max(1, W // 512))
        for s in L.STATES:
            q, _r = L.apply_state(p, np.full((H, W), 0.55), s, sheet_masks[s], 1.0)
            row.append(np.clip(L.compose(q), 0, 255).astype(np.uint8)[::small * 2, ::small * 2])
        Image.fromarray(np.concatenate(row, 1)).save(d / "states_row.png")
        res = {"states": {s: {"channel": f"{'ab'[i // 4]}.{'rgba'[i % 4]}", "rule": L.STATE_RULES[s],
                              "texels": int((sm[s] > 0.2).sum())} for i, s in enumerate(L.STATES)}}
        state.setdefault("skin", {})["states_8d"] = {"pictures": ["skin_states_a.png", "skin_states_b.png"], **res}
        _finish_state_stage(rec, st, d, ctx, t, state, res, include_shapes=True)
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    return done({"asset": rec["id"], "stage": d.name, **res, "row": _rel(d / "states_row.png")}, "skin.pack")


def _find_picture(rec, name):
    for s in reversed(store.live_stages(rec)):
        p = store.stage_dir(rec, s) / name
        if p.is_file():
            return p
    return None


KIT_PICTURES = ["skin_pores_tile.png", "skin_pores_mask.png", "skin_wrinkles_a.png", "skin_wrinkles_b.png",
                "skin_states_a.png", "skin_states_b.png", "skin_makeup.png", "skin_thin_measured.png",
                "skin_roughness_rule.png", "skin_pigment.png", "skin_bare.png"]


@op("skin.pack", "change", "8e, K21: the skin's extra pictures for the tier packed into a copy of the newest head .glb "
    "(each named in the Skin material's extras with what drives it: the pores' tile and mask, the wrinkle sets and their "
    "shapes, the states, the make-up, the bare face, the pigment's scale), for the engine kit; the memory said.",
    {"asset": "required", "tier": "optional (default the asset's)",
     "plain_pictures": "optional: true leaves the pictures plain (by default they are also written compressed for "
                       "the card beside the file, build P)"}, long=True)
def _skin_pack(inp, who, ctx):
    from PIL import Image
    from .geom.meshio import Glb
    from .skin import layers as L
    rec = store.load(_asset(inp))
    tier = str(inp.get("tier") or rec.get("tier") or "principal")
    # the newest head stage that is not itself a pack (packing a pack would carry its pictures twice)
    src = next((store.stage_dir(rec, s) for s in reversed(store.live_stages(rec))
                if s.get("op") != "skin.pack" and (store.stage_dir(rec, s) / "model.glb").is_file()
                and (store.stage_dir(rec, s) / "head.npz").is_file()), None)
    if src is None:
        raise store.StoreError("no head stage to pack the skin into")
    st, d = store.begin_stage(rec, "skin.pack", who, {"tier": tier}, ["polysmith", "polysmith_skin_layers"])
    try:
        g = Glb.load(src / "model.glb")
        want = L.TIERS[tier]["pictures"]
        extras, sizes = {}, {}
        info = {}
        for s in reversed(store.live_stages(rec)):
            r = (s.get("result") or {})
            for k in ("wrinkles", "states", "pores", "pigment_scale", "makeup"):
                if k in r and k not in info:
                    info[k] = r[k]
        for name in KIT_PICTURES:
            key = name[5:-4]
            # thinness is the tier's subsurface picture (the kit's light through thin parts), roughness by region its orm
            alias = {"thin_measured": "subsurface", "roughness_rule": "orm"}.get(key, key)
            if not any(alias.startswith(w.split("_")[0]) for w in want) and key not in ("bare", "makeup", "pigment"):
                continue
            p = _find_picture(rec, name)
            if p is None:
                continue
            im = Image.open(p)
            idx = g.add_image(im)
            extras[key] = idx
            sizes[key] = list(im.size)
        mats = g.j.get("materials", [])
        skin_mat = next((m for m in mats if str(m.get("name", "")).lower() == "skin"), None)
        block = {"pictures": extras, "sizes": sizes, "tier": tier, "profile": _profile(rec)["name"],
                 "wrinkle_sets": (info.get("wrinkles") or {}).get("sets"), "states": info.get("states"),
                 "pores": info.get("pores"), "pigment_scale": info.get("pigment_scale"), "makeup": info.get("makeup"),
                 "contract": "docs/KIT.md"}
        if skin_mat is not None:
            skin_mat.setdefault("extras", {})["polysmith_skin"] = block
        g.j.setdefault("extras", {})["polysmith_skin"] = block
        g.save(d / "model.glb")
        for f in ("head.npz", "head_base.png", "head_normal.png", "head_rough.png"):
            if (src / f).is_file():
                import shutil
                shutil.copy2(src / f, d / f)
        mem = L.tier_memory(tier)
        # build R, R2.5: the packed file weighed as the graphics card holds it, each picture's size said
        from .skin import weight as WT
        # build P, P0.10: the pictures compressed for the card beside the plain ones (the engine's own encoder); when
        # the engine is not here they stay plain, said, and the budget is still judged as the card would hold them
        comp = {"made": False}
        if not inp.get("plain_pictures"):
            try:
                from .export_kits import pictures as PX
                cr = PX.compress(d / "model.glb", ctx.get("say"))
                comp = {"made": not cr["fails"], "folder": Path(cr["folder"]).name, "gpu_mb": cr.get("gpu_mb"),
                        "fails": cr["fails"]}
            except Exception as e:  # noqa: BLE001 - the pack stands with plain pictures
                comp = {"made": False, "why": f"{type(e).__name__}: {e}"}
        wt = WT.weigh(d / "model.glb", tier)
        (d / "weight.json").write_text(json.dumps(wt, indent=1), encoding="utf-8")
        res = {"tier": tier, "packed": sorted(extras), "memory": mem, "from_stage": src.name, "compressed": comp,
               "on_the_card": {k: wt[k] for k in ("gpu_mb", "uncompressed_mb", "budget_mb", "within_budget", "file_mb",
                                                  "compressed_files")}}
        store.finish_stage(rec, st, ctx.get("run_id", ""), res)
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    return done({"asset": rec["id"], "stage": d.name, **res}, "skin.gate (the kit draws the skin)")


@op("skin.weigh", "read", "Build R, R2.5: a person's or a head's pictures weighed as the graphics card holds them (each "
    "picture block-compressed for the card by the engine's importer, with its mips: BC7 or ASTC for colour, BC5 for a "
    "normal map, BC4 for a mask), each picture's size said, against the tier's budget (256 MB for a principal person).",
    {"asset": "required", "stage": "optional (default the newest with a model)", "tier": "optional (default the asset's)"})
def _skin_weigh(inp, who, ctx):
    from .skin import weight as WT
    rec = store.load(_asset(inp))
    st = next((s for s in reversed(store.live_stages(rec))
               if (not inp.get("stage") or store.stage_dir(rec, s).name == str(inp["stage"]))
               and (store.stage_dir(rec, s) / "model.glb").is_file()), None)
    if st is None:
        raise store.StoreError(f"{rec['id']} has no stage with a model to weigh")
    r = WT.weigh(store.stage_dir(rec, st) / "model.glb", str(inp.get("tier") or rec.get("tier") or "principal"))
    r["stage"] = store.stage_dir(rec, st).name
    r["file"] = _rel(Path(r["file"]))
    return done({"asset": rec["id"], **r})


@op("skin.profile", "change", "K22: the asset's skin profile: human (the default), synthetic (seams, an even sheen, no pores "
    "and no blood), as_made (measured, never changed). Later skin operations follow it.",
    {"asset": "required", "profile": "required: human | synthetic | as_made"})
def _skin_profile(inp, who, ctx):
    from .skin import layers as L
    rec = store.load(_asset(inp))
    p = str(inp["profile"])
    if p not in L.PROFILES:
        raise store.StoreError(f"no skin profile {p!r}; the profiles are {', '.join(L.PROFILES)}")
    rec.setdefault("skin", {})["profile"] = p
    store.note(rec, f"skin profile set to {p}", who)
    store.save(rec)
    return done({"asset": rec["id"], "profile": p, **L.PROFILES[p]})


def _newest_named(name: str):
    import re
    have = sorted([a for a in store.all_ids() if a == name or re.fullmatch(re.escape(name) + r"_\d+", a)],
                  key=lambda a: int(a.rsplit("_", 1)[1]) if a != name else 1)
    return have[-1] if have else None


def _tone_source(rec):
    """Build F, G1: a person's tone comes from its head's skin (the newest <head>_skin asset, else the head asset), so
    skin.body in the recipe needs no input; any other asset is its own source."""
    hid = (rec.get("person") or {}).get("head_asset")
    if not hid:
        return rec
    for cand in (_newest_named(hid + "_skin"), hid):
        if cand:
            try:
                return store.load(cand)
            except Exception:
                continue
    return rec


@op("skin.body", "change", "8e, K19: the joined figure's bare body skin (its skin-coloured faces) moved onto the head's own "
    "tone in pigment terms (melanin and blood), its texture kept; the joins measured in colour: head to neck under the "
    "collar, wrist to hand. A new stage on the person or head asset holding the joined figure.",
    {"asset": "required: the asset whose newest stage is a joined figure", "tone_from": "optional: a skin or head asset"},
    long=True)
def _skin_body(inp, who, ctx):
    from .skin import body_skin as bs
    rec = store.load(_asset(inp))
    src = store.current_model(rec)
    tone_rec = store.load(str(inp["tone_from"])) if inp.get("tone_from") else _tone_source(rec)
    st, d = store.begin_stage(rec, "skin.body", who, {"tone_from": tone_rec["id"]}, ["polysmith", "polysmith_skin_layers"])
    try:
        res = bs.retone_body(src, d / "model.glb", bs.head_tone(tone_rec), ctx.get("say"))
        store.finish_stage(rec, st, ctx.get("run_id", ""), res)
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    return done({"asset": rec["id"], "stage": d.name, **res}, "body.gate / skin.gate")
