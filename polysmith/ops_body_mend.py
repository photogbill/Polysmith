"""Build R, block R3 of the body's lane (docs/BUILD_REFINE.md, docs/BODY.md "Build R"). Registered with ops.py's @op.

    body.mend           R3.7, R3.3, R3.4, R3.2 on the joined figure (polysmith/body/mend.py): worn pieces made rigid and
                        marked, the body's own hair left after the join laid flat and coloured from the clothing, holes
                        at the armpits and chest closed, the collar piece laid on the body and dressed in the clothing.
    hands.paint         R3.5 and R0.6's hands: each hand's unpainted texels (near white, empty) filled from that hand's
                        own skin, then both hands brought to one tone, the head's measured tone.
    body.start_picture  R3.1: the start picture for a body (docs/START_PICTURE.md, "For a body"): the rule checked on the
                        body the take-in measured, and the picture made from the character's own picture by the
                        picture.edit ability (hair up, neck and shoulders clear, arms away, nothing loose), one job on
                        the card through its lock, only when it is free.
"""
from __future__ import annotations

import json
import time

from . import paths, store
from .ops import done, op, _asset, _rel

BODY_START_WORDS = (
    "The same person in the same clothes, full body, standing, facing the viewer. Their hair is tied up in a tight bun "
    "high on the back of the head, so the neck and both shoulders are completely clear of hair. Arms held a little away "
    "from the sides, hands open. Nothing hanging loose: no scarf, no cape, no loose straps. Plain light grey background, "
    "soft even light from the front, no strong shadows.")


def _say(ctx):
    return ctx.get("say") or (lambda m: None)


def _log(d, lines: list) -> None:
    with open(d / "mend.log", "a", encoding="utf-8") as f:
        for ln in lines:
            f.write(time.strftime("%H:%M:%S ") + str(ln) + "\n")


# ------------------------------------------------------------------------------------------------ body.mend
@op("body.mend", "change", "Build R, R3.7, R3.3, R3.4 and R3.2 on the joined figure: geometry sticking out at the belt "
    "in the clothing's colour and compact is a worn piece (made rigid on the bone it hangs from and marked, so the flap "
    "measure leaves it out); the body's own hair left after the join laid flat onto the clothing as a membrane and "
    "coloured and weighted from the clothing beside; open loops shorter than 0.6 m (the join's tears at the armpits and "
    "chest) closed from their middle; the collar piece (the join's yoke) laid on the body, its rim met to the body's "
    "cut and stitched to it, dressed in the clothing's own picture and a *_collar copy of its material. Every R0.8 "
    "number before and after. A new stage; a checkpoint first.",
    {"asset": "required: a person whose head is joined", "steps": "optional: [worn, hair, collar, holes] (default all)",
     "shade": "optional (build Q): [{\"centre\": [x, y, z], \"radius_m\": r}] places in metres shaded as one smooth "
              "surface (a shard of thin faces the model was made with); kept on the person and done again on every "
              "mend until given as []"},
    long=True)
def _body_mend(inp, who, ctx):
    import numpy as np
    from .body import glbedit, look_body as lb, mend
    from .ops_body import _person, _prims_of, _skinned
    say = _say(ctx)
    rec = store.load(_asset(inp))
    pr = _person(rec)
    src = store.current_model(rec)
    steps = list(inp.get("steps") or ["worn", "hair", "collar", "holes"])
    take = (pr.get("take_in_corrected") or pr.get("take_in") or {})
    hair_rgb = None if (take.get("hair") or {}).get("clear") else (take.get("hair") or {}).get("rgb")
    st, d = store.begin_stage(rec, "body.mend", who, {"steps": steps},
                              ["polysmith", "polysmith_body_takein", "polysmith_body_mend"])
    log = []

    def sayl(m):
        say(m)
        log.append(m)
    try:
        s = _skinned(src)
        prims = _prims_of(s)
        B, rest, _ = mend.merge(prims)
        mats = json.loads(json.dumps(s.g.j.get("materials", [])))
        names = [m.get("name", "") for m in mats]
        hands_m = {i for i, n in enumerate(names) if n.startswith("Hands")}
        jp = s.joint_positions()
        neck = next((v for k, v in jp.items() if k.endswith("Neck")), None)
        head_P = [np.asarray(r["P"]) for r in rest if r.get("mesh") == "Head"]
        head_floor = float(min(p[:, 1].min() for p in head_P)) if head_P else None
        others = [(np.asarray(r["P"]), np.asarray(r["F"])) for r in rest if r.get("mesh") == "Head"]
        sayl(f"body.mend: {src.name} from {_rel(src)}; Body {len(B['P'])} vertices, {len(B['F'])} faces; steps {steps}; "
             f"hair colour {hair_rgb}; head's lowest point {head_floor}")

        def measure(tag):
            cf = lb.find_collar(B["P"], B["F"], neck, fm=B["fm"], mat_names=[m.get("name", "") for m in mats])
            m = {"collar": lb.collar(B["P"], B["F"], B["fm"], mats, neck, UV=B["UV"], cf=cf),
                 "torn": lb.torn_edges(B["P"], B["F"], others, head_floor_y=head_floor)}
            sayl(f"body.mend: {tag}: collar {m['collar'].get('rim_standoff_mm')}, fails {m['collar']['fails']}; "
                 f"torn edges seen {m['torn'].get('seen_m')} m")
            return m, cf
        before, cf = measure("before")
        res = {"before": {k: {kk: vv for kk, vv in v.items() if kk != "loops"} for k, v in before.items()}}
        if "worn" in steps:
            marks = mend.worn_pieces(s, B, hair_rgb, sayl)
            res["worn_pieces"] = marks
        if "hair" in steps:
            nf = len(B["F"])
            res["hair"] = mend.hair_off(B, s, hair_rgb, hands_m, sayl, collar_f=cf, mats=mats)
            # build P: the hair's top edge now lies on the collar's rim, so the collar is no longer a piece of its own
            # by position; its faces are the same faces unless the hair's were dropped
            kept_cf = res["hair"].pop("_collar_f", None)
            if kept_cf is not None and len(kept_cf) == len(B["F"]):
                cf = kept_cf                       # build Q: loose hair faces were dropped; the collar's are the same
            elif len(B["F"]) != nf:
                cf = lb.find_collar(B["P"], B["F"], neck, fm=B["fm"], mat_names=names)
        collar_f = cf
        if "collar" in steps:
            r = mend.lay_collar(B, cf, mats, sayl, C=mend.face_colours(B, s))
            collar_f = r.pop("_collar_f", cf)
            res["collar"] = r
        if "holes" in steps:
            if len(collar_f) < len(B["F"]):
                collar_f = np.r_[collar_f, np.zeros(len(B["F"]) - len(collar_f), bool)]
            res["holes"] = mend.close_holes(B, head_floor, collar_f, sayl)
        places = inp.get("shade") if inp.get("shade") is not None else (pr.get("shade_places") or [])
        if places:
            keep = np.zeros(len(B["F"]), bool)
            n_ = min(len(collar_f), len(keep))
            keep[:n_] = np.asarray(collar_f, bool)[:n_]
            keep |= np.isin(B["fm"], list(hands_m))
            res["shaded_places"] = mend.shade_places(B, list(places), keep, sayl)
        after, _ = measure("after")
        res["after"] = after
        out = mend.split(B) + rest
        glbedit.write(src, d / "model.glb", out, materials=mats)
        (d / "mend.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
        _log(d, log)
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    rec = store.load(rec["id"])
    if res.get("worn_pieces") is not None:
        rec.setdefault("person", {})["accessories"] = res["worn_pieces"]
        store.save(rec)
    if inp.get("shade") is not None:
        rec = store.load(rec["id"])
        rec.setdefault("person", {})["shade_places"] = list(inp["shade"])
        store.save(rec)
    summary = {"worn_pieces": res.get("worn_pieces"), "hair": res.get("hair"), "shaded_places": res.get("shaded_places"),
               "collar": {k: v for k, v in (res.get("collar") or {}).items()},
               "holes_filled": len((res.get("holes") or {}).get("filled") or []),
               "collar_after": {k: after["collar"].get(k) for k in ("rim_standoff_mm", "by_sector_mm", "roughness",
                                                                     "one_texel_share", "fails")},
               "torn_seen_m": {"before": before["torn"]["seen_m"], "after": after["torn"]["seen_m"]},
               "fails_after": after["collar"]["fails"] + after["torn"]["fails"]}
    store.finish_stage(store.load(rec["id"]), st, ctx.get("run_id", ""), summary)
    return done({"asset": rec["id"], "stage": d.name, **summary}, "skin.body, then the recipe's next steps; body.gate")


# ------------------------------------------------------------------------------------------------ hands.paint
@op("hands.paint", "change", "Build R, R3.5 (with R2.3): each hand's picture under its own faces mended: texels left "
    "unpainted (near white and grey, or empty) and texels far lighter than the hand's own skin are filled from that "
    "hand's own skin beside them (nearest painted texel, then softened), then both hands are moved onto one tone, the "
    "head's measured tone, in CIELAB (each hand's median moved, its detail kept). R0.6's hand numbers before and after. "
    "A new stage; a checkpoint first.",
    {"asset": "required", "tone_from": "optional: a skin or head asset (default the person's head's skin asset)"},
    long=True)
def _hands_paint(inp, who, ctx):
    import numpy as np
    from PIL import Image, ImageDraw
    from scipy.ndimage import binary_dilation, distance_transform_edt, gaussian_filter
    from .body import look_body as lb
    from .geom.meshio import Glb
    from .ops_body import _skinned
    say = _say(ctx)
    rec = store.load(_asset(inp))
    src = store.current_model(rec)
    st, d = store.begin_stage(rec, "hands.paint", who, {"tone_from": inp.get("tone_from")},
                              ["polysmith", "polysmith_hands_paint"])
    log = []

    def sayl(m):
        say(m)
        log.append(m)
    try:
        s = _skinned(src)
        before = lb.hands_texels(s)
        sayl(f"hands.paint: before: {json.dumps({k: v for k, v in before.items() if k != 'fails'})}")
        target_lab, tone_from = _head_tone_lab(rec, inp, sayl)
        g = Glb.load(src)
        mats = g.j.get("materials", [])
        hand_m = [i for i, m in enumerate(mats) if str(m.get("name", "")).startswith("Hands")]
        if not hand_m:
            raise store.StoreError("no Hands material on the person (hands.graft first)")
        texs = sorted({mats[i]["pbrMetallicRoughness"]["baseColorTexture"]["index"] for i in hand_m
                       if "baseColorTexture" in (mats[i].get("pbrMetallicRoughness") or {})})
        report = {"tone_from": tone_from, "target_lab": None if target_lab is None else np.round(target_lab, 1).tolist(),
                  "pictures": []}
        for ti in texs:
            mi = next(i for i in hand_m if mats[i]["pbrMetallicRoughness"]["baseColorTexture"]["index"] == ti)
            img = g.texture_image(mats[mi], "baseColorTexture")
            mode = img.mode
            a = np.asarray(img.convert("RGB")).astype(np.float64)
            H, W = a.shape[:2]
            fm = s.face_material
            use = np.isin(fm, [i for i in hand_m if mats[i]["pbrMetallicRoughness"]["baseColorTexture"]["index"] == ti])
            for side, sgn in (("left", 1.0), ("right", -1.0)):
                fs = use & (np.sign(s.P[s.F[:, 0], 0]) == sgn)
                if fs.sum() < 50:
                    continue
                fp = Image.new("L", (W, H), 0)
                dr = ImageDraw.Draw(fp)
                for tri in s.F[fs]:
                    dr.polygon([(float(lb.uv_tile(s.UV[v, 0])) * W, float(lb.uv_tile(s.UV[v, 1])) * H) for v in tri], fill=255)
                foot = binary_dilation(np.asarray(fp) > 0, iterations=3)
                px = a[foot]
                bad_px = lb.unpainted(px)
                L = lb.lab(px)
                good = ~bad_px
                med = np.median(L[good], 0) if good.sum() > 100 else np.median(L, 0)
                light = (L[:, 0] > med[0] + 18) & (np.hypot(L[:, 1], L[:, 2]) < 0.6 * np.hypot(med[1], med[2]))
                bad = bad_px | light
                badm = np.zeros((H, W), bool)
                badm[foot] = bad
                goodm = foot & ~badm
                n_bad = int(badm.sum())
                if n_bad and goodm.any():
                    _, (iy, ix) = distance_transform_edt(~goodm, return_indices=True)
                    fill = a[iy, ix]
                    soft = np.stack([gaussian_filter(fill[..., c], 1.5) for c in range(3)], -1)
                    a[badm] = soft[badm]
                # one tone: the side's skin moved so its median lands on the target, its detail kept
                L2 = lb.lab(a[foot])
                med2 = np.median(L2, 0)
                if target_lab is not None:
                    a[foot] = _lab_to_rgb(tone_onto(L2, med2, target_lab))
                report["pictures"].append({"texture": ti, "side": side, "footprint_texels": int(foot.sum()),
                                           "filled_texels": n_bad, "filled_share": round(n_bad / max(int(foot.sum()), 1), 4),
                                           "median_lab_before": np.round(med, 1).tolist(),
                                           "median_lab_after_fill": np.round(med2, 1).tolist()})
                sayl(f"hands.paint: {side} hand: {n_bad} of {int(foot.sum())} texels filled from its own skin "
                     f"({n_bad / max(int(foot.sum()), 1):.1%}); median {np.round(med2, 1).tolist()} -> "
                     f"{'kept' if target_lab is None else np.round(target_lab, 1).tolist()}")
            # the sheet round the hands' footprints padded from their nearest painted texel, so the engine's filtering
            # at an island's edge (and its smaller mip levels) never reaches the old white
            allfp = Image.new("L", (W, H), 0)
            dr2 = ImageDraw.Draw(allfp)
            for tri in s.F[use]:
                dr2.polygon([(float(lb.uv_tile(s.UV[v, 0])) * W, float(lb.uv_tile(s.UV[v, 1])) * H) for v in tri], fill=255)
            inside = binary_dilation(np.asarray(allfp) > 0, iterations=2)
            if inside.any():
                _, (py, px_) = distance_transform_edt(~inside, return_indices=True)
                pad = ~inside
                a[pad] = a[py[pad], px_[pad]]
                sayl(f"hands.paint: {int(pad.sum())} texels round the hands' footprints padded from the hands' own skin")
            out = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB")
            if mode == "RGBA":
                alpha = img.getchannel("A")
                out = out.convert("RGBA")
                out.putalpha(alpha)
            out.save(d / f"hands_texture_{ti}.png")
            g.replace_image(ti, out)
        g.save(d / "model.glb")
        after = lb.hands_texels(_skinned(d / "model.glb"))
        report["before"] = before
        report["after"] = after
        sayl(f"hands.paint: after: {json.dumps({k: v for k, v in after.items() if k != 'fails'})}; fails {after['fails']}")
        (d / "paint.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
        _log(d, log)
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    res = {"before": {k: v for k, v in before.items()}, "after": after, "tone_from": report["tone_from"]}
    store.finish_stage(store.load(rec["id"]), st, ctx.get("run_id", ""), res)
    return done({"asset": rec["id"], "stage": d.name, **res}, "hands.gate")


def _head_tone_lab(rec, inp, say):
    """The head's measured tone as CIELAB: skin.layers' pigment numbers composed (polysmith/skin/body_skin.head_tone,
    read only), from the person's head's skin asset (or the one named); None when there is none."""
    import numpy as np
    from .body import look_body as lb
    try:
        from .ops_skin_layers import _tone_source
        from .skin import body_skin as bs, layers as L
        # build P: unnamed, the tone the body was given by skin.body (its own stage says which asset), and only then the
        # person's head's skin asset: the newest skin asset of the head had been taken, another tone than the body's
        # (colourless, b* 2), and the hands came out paler and greyer than the arms, 13 to 17% of them near white
        named = inp.get("tone_from") or _skin_body_tone_from(rec)
        trec = store.load(str(named)) if named else _tone_source(rec)
        tone = bs.head_tone(trec)
        rgb = L.compose({k: np.array([tone[k]]) for k in ("melanin", "blood", "shade")})[0]
        lab = lb.lab(np.asarray(rgb, float)[None])[0]
        say(f"hands.paint: the head's tone from {tone.get('from')} ({trec['id']}): rgb {np.round(rgb, 1).tolist()}")
        return lab, f"{trec['id']}: {tone.get('from')}"
    except Exception as e:  # noqa: BLE001
        say(f"hands.paint: no head tone ({type(e).__name__}: {e}); the hands are filled but keep their own tone")
        return None, f"none ({type(e).__name__}: {e})"


def tone_onto(L2, med2, target_lab):
    """Build P: texels in CIELAB moved so their median lands on target_lab. Lightness by the difference (made brighter,
    eased toward white so a light texel is not pushed past it); the colour scaled about grey by the chromas' ratio, its
    hue kept, then the median's own small turn of hue, given in proportion to each texel's chroma. A plain shift of a*
    and b* turned every pale, low-chroma texel (a highlight, a nail) grey or blue-white, and hands toned from b* 27 to
    15 came out 13 to 28% near white."""
    import numpy as np
    L2 = np.asarray(L2, float)
    med2, target_lab = np.asarray(med2, float), np.asarray(target_lab, float)
    L3 = L2.copy()
    dL = float(target_lab[0] - med2[0])
    ease = np.clip((100.0 - L2[:, 0]) / max(100.0 - med2[0], 1e-6), 0, 1) if dL > 0 else 1.0
    L3[:, 0] += dL * ease
    c_med = float(np.hypot(med2[1], med2[2]))
    k = float(np.hypot(target_lab[1], target_lab[2])) / max(c_med, 1e-6)
    L3[:, 1:] *= k
    L3[:, 1:] += (target_lab[1:] - med2[1:] * k) * np.clip(np.hypot(L2[:, 1], L2[:, 2]) / max(c_med, 1e-6), 0, 1)[:, None]
    return L3


def _skin_body_tone_from(rec) -> str | None:
    """The asset skin.body took its tone from, by its newest stage's own record (None if it named none)."""
    for st in reversed(rec.get("stages") or []):
        if st.get("op") == "skin.body":
            return (st.get("params") or {}).get("tone_from") or None
    return None


def _lab_to_rgb(L):
    import numpy as np
    L = np.asarray(L, float)
    fy = (L[..., 0] + 16) / 116
    fx = fy + L[..., 1] / 500
    fz = fy - L[..., 2] / 200
    f = np.stack([fx, fy, fz], -1)
    xyz = np.where(f ** 3 > 0.008856, f ** 3, (f - 16 / 116) / 7.787) * np.array([0.95047, 1.0, 1.08883])
    M = np.array([[3.2406, -1.5372, -0.4986], [-0.9689, 1.8758, 0.0415], [0.0557, -0.2040, 1.0570]])
    c = xyz @ M.T
    c = np.where(c > 0.0031308, 1.055 * np.clip(c, 0, None) ** (1 / 2.4) - 0.055, 12.92 * c)
    return np.clip(c * 255, 0, 255)


# ------------------------------------------------------------------------------------------------ body.start_picture
@op("body.start_picture", "change", "Build R, R3.1: the start picture for a body (docs/START_PICTURE.md, 'For a body'). "
    "Says the rule against the person's own take-in (its hair's cover of the neck and shoulders, arms away from the "
    "sides). With a picture: makes the body's start picture from the character's own picture on the picture.edit "
    "ability (hair up, neck and shoulders clear, arms away, nothing loose), one job, through the card lock, only when "
    "the card is free (wait: true waits for it); writes it beside the asset with the words used. The body is then made "
    "from it (generate.model, then the rig and motions as the source body had them) and taken in with body.new; the "
    "join keeps that body's own shoulders.",
    {"asset": "required: the person whose body is to be made again", "picture": "optional: the character's own picture",
     "words": "optional: the instruction, to replace the shipped one", "seed": "optional", "steps": "optional (8)",
     "size": "optional: the longer side in pixels (1024)", "wait": "optional: wait for the card"}, long=True)
def _body_start_picture(inp, who, ctx):
    from pathlib import Path
    say = _say(ctx)
    rec = store.load(_asset(inp))
    pr = rec.get("person") or {}
    take = (pr.get("take_in_corrected") or pr.get("take_in") or {})
    hair = take.get("hair") or {}
    rule = check_body_rule(take)
    out = {"asset": rec["id"], "rule": rule}
    say(f"body.start_picture: {rec['id']}: {rule['verdict']}")
    pic = inp.get("picture")
    if not pic:
        return done({**out, "made": False, "why": "no picture given: the rule is said; give the character's own "
                     "picture to make the body's start picture"}, "body.start_picture with a picture")
    p = Path(str(pic))
    if not p.is_file():
        raise store.StoreError(f"picture: nothing at {p}")
    d = paths.ensure(store.folder(rec["id"]) / "start_picture" / time.strftime("%Y%m%d-%H%M%S"))
    words = str(inp.get("words") or BODY_START_WORDS)
    (d / "words.txt").write_text(words, encoding="utf-8")
    res = edit_picture(p, d / "body_start.png", words, int(inp.get("size") or 1024), int(inp.get("steps") or 8),
                       inp.get("seed"), bool(inp.get("wait")), say)
    out.update(made=True, picture=_rel(d / "body_start.png"), words=words, edit=res, hair_at_take_in=hair.get("share"))
    (d / "start_picture.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    return done(out, "look at the picture; then generate.model on it, the rig and motions, body.new, "
                     "recipe.person_principal")


def check_body_rule(take: dict) -> dict:
    """The rule (docs/START_PICTURE.md, 'For a body'), checked on what the take-in measured on the body as it came."""
    hair = take.get("hair") or {}
    share = hair.get("share")
    fails = []
    if share is not None and not hair.get("clear"):
        fails.append(f"its own hair covers {share:.0%} of its neck and shoulders (the rule: hair up or none, neck and "
                     f"shoulders clear)")
    so = [x for x in (take.get("says") or []) if "sticks out" in x]
    fails += so
    return {"clear": not fails, "fails": fails,
            "verdict": "the body's start picture keeps to the rule: its own shoulders are kept at the join" if not fails
            else "the body arrived against the rule (" + "; ".join(fails) + "): the join takes the hair off and lays a "
            "collar (the fallback); make its start picture again (body.start_picture with the character's picture)"}


def edit_picture(src, dst, words: str, size: int, steps: int, seed, wait: bool, say) -> dict:
    """One picture.edit job (FLUX.2 [klein] 4B on a ComfyUI that has it), the route mesh.delight and mesh.repaint use:
    sent only when the card lock and the ComfyUI's queue are free (wait: true waits); out of memory is never retried."""
    from pathlib import Path
    from PIL import Image
    from . import settings
    from .comfy import flux2_graph as fg
    from .comfy.api import Comfy, OutOfMemory
    from .comfy.queue import Polite
    from .ops_things import _card_free_or_refuse, _ready_connection
    conn, _r = _ready_connection("picture.edit")
    if not conn:
        raise store.StoreError("no ComfyUI is ready for picture.edit (comfy.check names the gap)")
    c = Comfy(conn)
    need = {"diffusion_models": fg.UNET, "text_encoders": fg.TEXT_ENCODER, "vae": fg.VAE}
    missing = [f"{n} (models/{k})" for k, n in need.items() if n not in c.models(k)]
    if missing:
        raise store.StoreError(f"{conn['name']} lacks {', '.join(missing)}")
    im = Image.open(src).convert("RGB")
    k = size / max(im.size)
    w, h = (int(round(im.size[0] * k / 16)) * 16, int(round(im.size[1] * k / 16)) * 16)
    vin = Path(dst).with_name("body_source.png")
    im.resize((w, h), Image.LANCZOS).save(vin)
    pol = Polite(conn, settings.load(), say=say)
    _card_free_or_refuse(conn, pol, wait)                    # one job at a time, only when the card is free
    name = c.upload_image(vin)
    prefix = f"polysmith/body_start_{int(time.time())}"
    sd = int(seed) if seed is not None else 7
    g = fg.edit([name], words, sd, w, h, prefix, steps=steps, denoise=1.0)
    t0 = time.time()
    try:
        entry = pol.run(g, "body.start_picture", timeout_sec=1800, heavy=False)
    except OutOfMemory as e:
        raise store.StoreError(f"out of memory on the card: not retried ({str(e)[:300]})")
    out = c.collect(entry, prefix, (".png",), Path(conn["output_folder"]) if conn.get("output_folder") else None,
                    t0 - 5, Path(dst))
    if pol.free_after_heavy:
        pol.c.free()
    secs = round(time.time() - t0, 1)
    say(f"body.start_picture: edited on {conn['name']} in {secs} s")
    return {"comfy": conn.get("name"), "seconds": secs, "seed": sd, "steps": steps, "size": [w, h],
            "source": _rel(vin), "out": _rel(Path(out))}
