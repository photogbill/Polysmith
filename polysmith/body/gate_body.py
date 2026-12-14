"""The gate's Body and Hands sets (section 9.1 of the plan, B9 and N5), run by body.gate and hands.gate.

Polysmith measures first, on the processor, from the very file the engine loads (body/checks.py: volume lost at
elbows, knees, shoulders and knuckles; fingers and parts crossing; feet sliding in the walk and the run, against the
motion's own ground speed); then the engine draws the stills (gate/gate_body.gd), the poses set bone by bone, the
motions played by its own AnimationPlayer. A failed measurement fails the run and no look can overrule it; a run whose
measurements pass waits for a look (gate.result: pass, or fail with named defects and where).
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from .. import engines, gate, paths, store
from . import checks
from .skinned import Skinned, quat_mul

GATE = paths.root() / "gate"
GROUNDED = ("deep_squat", "sit")          # build R, R3.6: poses drawn with the feet on the floor
REPORT_BONES = ("Hips", "LeftUpLeg", "LeftLeg", "LeftFoot", "RightFoot", "LeftToeBase", "RightToeBase", "Head")
WIN = sys.platform == "win32"


def _az_el(d) -> tuple[float, float]:
    d = np.asarray(d, float)
    d = d / np.linalg.norm(d)
    return float(np.degrees(np.arctan2(d[0], d[2]))), float(np.degrees(np.arcsin(np.clip(d[1], -1, 1))))


def absolute(s: Skinned, rot: dict) -> dict:
    """Local rotations over the rest -> the absolute local rotations the engine sets."""
    out = {}
    for b, q in rot.items():
        rest = np.asarray(s.nodes[s.by_name[b]].get("rotation", [0, 0, 0, 1]), float)
        v = quat_mul(rest, q)
        out[b] = (v / np.linalg.norm(v)).round(6).tolist()
    return out


def _find_clip(s: Skinned, likes) -> str | None:
    clips = s.clips()
    for want in likes:
        for c in clips:
            if c == want:
                return c
    for want in likes:
        for c in clips:
            if want.lower() in c.lower():
                return c
    return None


def _posed(s, pose, rules):
    from .correctives import apply_rules
    rot = checks.pose_rotations(s, pose)
    rot, trn = apply_rules(s, rot, rules) if rules else (rot, {})
    return rot, trn


def _pose_t(trn: dict) -> dict:
    return {b: [round(float(x), 6) for x in v] for b, v in trn.items()}


def stills_body(s: Skinned, S: dict, rules: dict | None = None) -> tuple[list, dict]:
    names = s.bone_names()
    h = float(np.ptp(s.P[:, 1]))
    st, meas = [], {"poses": {}, "motions": {}, "correctives": bool(rules)}
    from . import look_body as lb
    B_ = lambda short: checks._full(names, short)  # noqa: E731
    for pose in S["poses"]:
        rot, trn = _posed(s, pose, rules)
        if pose in GROUNDED:
            # build R, R3.6: the hips brought down so the lowest foot stays on the floor (a squat and a sit are made by
            # turning the legs; without this the hips hung where they were and the feet lifted)
            trn = lb.ground(s, rot, trn, B_)
        X = s.pose(None, 0.0, rot, trn=trn)
        meas["poses"][pose] = checks.body_checks(s, pose, rules)
        lo, hi = X.min(0), X.max(0)
        c = (lo + hi) / 2
        span = float(max(hi[1] - lo[1], (hi[0] - lo[0]) * 0.8)) * 1.12
        for v in S["views"]:
            st.append({"name": f"{pose}_{v['suffix']}", "what": f"{pose.replace('_', ' ')}, {v['suffix'].replace('_', ' ')}",
                       "pose": absolute(s, rot), "pose_t": _pose_t(trn), "on": c.tolist(), "span": span,
                       "azimuth_deg": v["azimuth_deg"], "elevation_deg": v["elevation_deg"]})
    for cl in S.get("close", []):
        rot, trn = _posed(s, cl["pose"], rules)
        full = checks._full(names, cl["joint"])
        jp = s.joint_positions(None, 0.0, rot, trn=trn)
        st.append({"name": cl["name"], "what": f"close: {cl['joint']} in {cl['pose']}", "pose": absolute(s, rot),
                   "pose_t": _pose_t(trn), "on": jp[full].tolist(), "span": h * cl["span_share"],
                   "azimuth_deg": cl["azimuth_deg"], "elevation_deg": 5})
    for m in S.get("motions", []):
        clip = _find_clip(s, m["clip_like"])
        if not clip:
            meas["motions"][m["name"]] = {"found": False, "looked_for": m["clip_like"]}
            continue
        meas["motions"][m["name"]] = checks.feet(s, clip)
        dur = s.clips()[clip]
        for k in range(int(m["frames"])):
            t = dur * k / int(m["frames"])
            X = s.pose(clip, t)
            lo, hi = X.min(0), X.max(0)
            st.append({"name": f"{m['name']}_{k + 1}", "what": f"{clip} at {t:.2f} s", "clip": clip, "time": t,
                       "on": ((lo + hi) / 2).tolist(), "span": h * 1.2, "azimuth_deg": 70, "elevation_deg": 5})
    ml = S.get("moving_light")
    if ml:
        rot, trn = _posed(s, ml["pose"], rules)
        X = s.pose(None, 0.0, rot, trn=trn)
        c = (X.min(0) + X.max(0)) / 2
        for a in ml["light_azimuths_deg"]:
            st.append({"name": f"moving_light_{int(a)}", "what": f"moving light, key at {a} degrees",
                       "pose": absolute(s, rot), "pose_t": _pose_t(trn), "on": c.tolist(), "span": h * 1.15,
                       "azimuth_deg": 20,
                       "elevation_deg": 5, "light_azimuth_deg": a})
    return st, meas


def stills_hands(s: Skinned, S: dict) -> tuple[list, dict]:
    from ..hands import poses as hp, graft as hg
    names = s.bone_names()
    st, meas = [], {"poses": {}}
    for pose in S["poses"]:
        meas["poses"][pose] = checks.hand_checks(s, pose)
        for side in ("L", "R"):
            rot = hp.rotations(s, pose, (side,))
            jp = s.joint_positions(None, 0.0, rot)
            fr = hp.frame(s, side)
            c = 0.5 * (jp[hg.find_joint(names, hg._short(side, "Hand"))] + jp[hg.find_joint(names, hg._short(side, "Middle1"))])
            for v in S["views"]:
                d = -fr["n"] if v["from"] == "back" else fr["n"]
                d = d + 0.25 * np.array([0, 0, 1.0])
                az, el = _az_el(d)
                st.append({"name": f"{pose}_{hg.SIDES[side].lower()}_{v['suffix']}",
                           "what": f"{pose.replace('_', ' ')}, {hg.SIDES[side].lower()} hand, from its {v['suffix']}",
                           "pose": absolute(s, rot), "on": c.tolist(), "span": S["span_m"], "azimuth_deg": az,
                           "elevation_deg": el})
    w = S.get("walk_relaxed")
    if w:
        clip = _find_clip(s, w["clip_like"])
        if clip:
            dur = s.clips()[clip]
            relaxed = hp.rotations(s, "relaxed")
            for frac in w["times"]:
                t = dur * frac
                jp = s.joint_positions(clip, t)
                c = jp[hg.find_joint(names, hg._short("L", "Hand"))]
                st.append({"name": f"walk_relaxed_{int(frac * 100)}", "what": f"{clip} at {t:.2f} s, relaxed hands",
                           "clip": clip, "time": t, "pose_after": absolute(s, relaxed), "on": c.tolist(),
                           "span": 0.45, "azimuth_deg": 60, "elevation_deg": 0})
    return st, meas


def correctives_of(rec: dict) -> dict | None:
    """The person's correctives.json, from its newest live body.correctives stage (None when it has none)."""
    for st in reversed(store.live_stages(rec)):
        p = store.stage_dir(rec, st) / "correctives.json"
        if st["op"] == "body.correctives" and p.is_file():
            return json.loads(p.read_text(encoding="utf-8"))
    return None


def leftovers(rec: dict, s: Skinned, rules: dict | None) -> dict:
    """Build 4b, T4: what is left over on the body. Faces in the colour its own hair had at take-in still on it after a
    head was joined (fail); an edge's length posed over at rest in each pose of the set, the correctives set by their
    rules as in the engine (99.5th percentile; fail past the limit); weights reaching across the body (fail); geometry
    sticking out of the body (fail)."""
    from . import correctives, takein as ti
    out, fails = {}, []
    ti_rec = ((rec.get("person") or {}).get("take_in") or {})
    joined = any(st["op"] in ("body.join_head", "head.join") for st in store.live_stages(rec))
    rgb = (ti_rec.get("hair") or {}).get("rgb")
    if joined and rgb and not (ti_rec.get("hair") or {}).get("clear"):
        h = ti.hair_left(s, rgb)
        out["hair_left"] = h
        if h.get("share") is not None and h["share"] > ti.HAIR_LEFT_LIMIT:
            w = h.get("where") or {}
            fails.append(f"the body's own hair left over after the join: {h['faces']} faces ({h['share']:.1%}) in its "
                         f"colour, {w.get('from_m')} to {w.get('to_m')} m up")
    elif joined:
        out["hair_left"] = {"faces": None, "why": "no hair colour from the take-in (body.new before build 4b), or the "
                                                  "body arrived with its neck and shoulders clear"}
    poses = {}
    for p in checks.BODY_POSES:
        rot = checks.pose_rotations(s, p)
        if rules:
            rot, trn = correctives.apply_rules(s, rot, rules)
            poses[p] = (rot, trn)
        else:
            poses[p] = (rot, {})
    E = ti.edges(s.F)
    X0 = s.pose()
    L0 = np.linalg.norm(X0[E[:, 0]] - X0[E[:, 1]], axis=1)
    ok = L0 > 1e-5
    st_ = {}
    for p, (rot, trn) in poses.items():
        Q = s.pose(None, 0.0, rot, trn=trn)
        r = np.linalg.norm(Q[E[ok, 0]] - Q[E[ok, 1]], axis=1) / L0[ok]
        k = int(np.argmax(r))
        st_[p] = {"p99_5": round(float(np.percentile(r, 99.5)), 3), "max": round(float(r[k]), 2),
                  "past_limit": int((r > ti.STRETCH_LIMIT).sum()), "worst_at_m": np.round(X0[E[ok][k][0]], 3).tolist()}
        if st_[p]["p99_5"] > ti.STRETCH_LIMIT:
            fails.append(f"{p}: the skin stretched {st_[p]['p99_5']} times its length (99.5th percentile; limit "
                         f"{ti.STRETCH_LIMIT})")
    out["stretch"] = st_
    fw = ti.far_weights(s)
    out["far_weights"] = {k: v for k, v in fw.items() if k != "W"}
    if fw["vertices"] >= ti.FAR_FAIL_VERTICES:
        top = next(iter(fw["pairs"]), "")
        fails.append(f"weights reaching across the body: {fw['vertices']} vertices (most: {top}) around "
                     f"{(fw.get('where') or {}).get('centre_m')} (body.weights drops them)")
    # build R, R3.7: a worn piece marked at take-in (body.mend) is not a flap; anything else that sticks out still is
    acc = ((rec.get("person") or {}).get("accessories") or [])
    keep = None
    if acc:
        keep = ti.body_only(s).copy()
        X0r = s.pose()
        for a in acc:
            keep &= np.linalg.norm(X0r - np.asarray(a["centre"], float), axis=1) > float(a["radius_m"])
    so = ti.sticking_out(s, keep)
    out["sticking_out"] = {k: v for k, v in so.items() if k != "flag"}
    out["worn_pieces_left_out"] = acc
    if so["vertices"] >= ti.OUT_FAIL_VERTICES:
        b = so["by_bone"][0]
        fails.append(f"something sticks out of the body: {so['vertices']} vertices, the most {b['most_m'] * 100:.0f} cm "
                     f"from the {b['bone'].split(':')[-1]} line where its flesh reaches {b['reach_m'] * 100:.0f} cm, "
                     f"at {b['at_m']} (a flap or blade in the mesh: it stays at rest and is pulled by every pose)")
    out["fails"] = fails
    return out


def run(rec: dict, model: Path, set_name: str, light: str, who: str, say=None) -> dict:
    say = say or (lambda m: None)
    aid = rec["id"]
    S = json.loads((GATE / "body_sets" / f"{set_name}.json").read_text(encoding="utf-8"))
    lp = gate.light_presets()
    if light not in lp:
        raise gate.GateError(f"no light preset {light!r}; the presets are {', '.join(sorted(lp))}")
    store.check_tools(rec, ["godot"])
    s = Skinned.load(model)
    say(f"{set_name}.gate: measuring on the processor first")
    stills, meas = stills_body(s, S, correctives_of(rec)) if set_name == "body" else stills_hands(s, S)
    fails = []
    for v in meas.get("poses", {}).values():
        fails += v.get("fails", [])
    for v in meas.get("motions", {}).values():
        fails += v.get("fails", [])
    if set_name == "body":
        say("body.gate: what is left over (hair after the join, stretch, weights across the body)")
        meas["leftovers"] = leftovers(rec, s, correctives_of(rec))
        fails += meas["leftovers"]["fails"]
        # build F, C1 and C3: the surface's facets (shading and shape) and the neck-to-shoulder line, on this file
        try:
            from ..ops_body_surface import _measure as surface_measure
            sm = surface_measure(model)
            meas["surface"] = sm
            fails += sm["fails"]
        except Exception as e:  # noqa: BLE001
            meas["surface"] = {"error": f"{type(e).__name__}: {e}"}
    rid = f"{datetime.now():%Y%m%d-%H%M%S}_{set_name}"
    out = paths.ensure(store.folder(aid) / "gate" / rid)
    # a still that plays a motion and lays finger poses over it: the engine sets the motion, then the fingers
    for spec in stills:
        if "pose_after" in spec:
            spec["pose"] = spec.pop("pose_after")
    names_ = s.bone_names()
    inp = {"model": Path(model).resolve().as_posix(), "out": out.resolve().as_posix(), "set": S,
           "light": json.loads(lp[light].read_text(encoding="utf-8")), "stills": stills,
           "report_bones": [b for b in (checks._full(names_, x) for x in REPORT_BONES) if b]}
    (out / "input.json").write_text(json.dumps(inp, indent=1), encoding="utf-8")
    (out / "measured.json").write_text(json.dumps(meas, indent=1, default=str), encoding="utf-8")
    exe = gate.godot_program()
    cmd = [exe, "--path", str(GATE), "--rendering-method", "forward_plus", "--windowed", "--resolution", "320x180",
           "--script", "res://gate_body.gd", "--", "--input", str(out / "input.json")]
    (out / "command.json").write_text(json.dumps({"command": cmd, "started": store.now(), "who": who}, indent=1),
                                      encoding="utf-8")
    say(f"{set_name}.gate: {aid} in the engine, {len(stills)} stills, light {light}")
    t0 = time.time()
    with open(out / "godot.log", "w", encoding="utf-8", errors="replace") as lf:
        try:
            p = subprocess.run(cmd, stdout=lf, stderr=subprocess.STDOUT, cwd=str(out), env=engines.child_env("godot"),
                               timeout=1500, creationflags=(0x00004000 if WIN else 0))
            code = p.returncode
        except subprocess.TimeoutExpired:
            code = -1
    secs = round(time.time() - t0, 1)
    rp = out / "result.json"
    if not rp.is_file():
        tail = "\n".join((out / "godot.log").read_text(encoding="utf-8", errors="replace").splitlines()[-25:])
        raise gate.GateError(f"the engine wrote no result (exit {code}, {secs} s). Its whole output: {out / 'godot.log'}\n{tail}")
    res = json.loads(rp.read_text(encoding="utf-8"))
    if res.get("errors"):
        fails += ["the engine: " + e for e in res["errors"]]
    want = set(s.clips())
    got = set(res.get("motions") or [])
    lost = sorted(w for w in want if w not in got and w.split("|")[-1] not in got)
    if lost and set_name == "body":
        fails.append(f"motions the engine did not find: {', '.join(lost[:8])}")
    # build R, R0 for the body's lane: the numbers that fail what the eye fails (polysmith/body/look_body.py)
    try:
        r0 = r0_measures(rec, s, model, set_name, res, out, say)
    except Exception as e:  # noqa: BLE001
        r0 = {"error": f"{type(e).__name__}: {e}", "fails": [f"R0 measures could not run: {type(e).__name__}: {e}"]}
    meas["r0"] = r0
    (out / "r0.json").write_text(json.dumps(r0, indent=1, default=str), encoding="utf-8")
    fails += r0.get("fails", [])
    cur = store.current_stage(rec)
    state_s = "failed" if fails else "waiting for a look"
    judged = {"run": rid, "set": set_name, "light": light, "stage": store.stage_dir(rec, cur).name,
              "model_sha256": (cur.get("output") or {}).get("sha256"), "state": state_s, "measurement_fails": fails,
              "measured": meas, "stills": [x["file"] for x in res.get("stills") or []],
              "engine_motions": len(got), "file_motions": len(want), "engine_bones": len(res.get("bones") or []),
              "triangles": res.get("triangles"), "notes": res.get("notes") or [], "engine": res.get("godot"),
              "seconds": secs, "by": who, "at": store.now()}
    (out / "judged.json").write_text(json.dumps(judged, indent=1, default=str), encoding="utf-8")
    rec = store.load(aid)
    rec["gate"] = {"state": state_s, "run": rid, "set": set_name, "light": light, "stage": judged["stage"],
                   "model_sha256": judged["model_sha256"], "measurement_fails": fails, "at": judged["at"]}
    rec.setdefault("gate_runs", []).append({k: judged[k] for k in ("run", "set", "light", "stage", "state", "at", "by")})
    store.save(rec)
    return judged


# ------------------------------------------------------------------------------------------------ build R, R0
def r0_measures(rec: dict, s: Skinned, model: Path, set_name: str, res: dict, out: Path, say) -> dict:
    """Build R, R0 on the Body and Hands sets (docs/BUILD_REFINE.md): R0.2 on every still (the R0 session's
    polysmith/look/picture.check when it is there, else this lane's own), R0.8 (the collar, torn edges, the hips in the
    squat and the sit from the engine's own bone positions, a carried crouch's and sit's drop against the source file)
    and the hands' part of R0.6 (unpainted texels and one tone on the file; near-white patches and left against right
    on the stills). Every number and every fail written to r0.json."""
    from . import look_body as lb
    names = s.bone_names()
    B_ = lambda short: checks._full(names, short)  # noqa: E731
    stills = res.get("stills") or []
    r0: dict = {"set": set_name, "fails": []}
    # R0.2
    shares, f02 = [], []
    try:
        from ..look import picture as pic
        judged_by = "polysmith/look/picture.check (the R0 session's)"
        skip = getattr(pic, "NOT_JUDGED", ())
        for x in stills:
            if any(k in x["name"] for k in skip):
                continue
            oc = x.get("own_colour") or ""
            c = pic.check(x["file"], x["name"], own_colour=oc if oc and Path(oc).is_file() else None)
            shares.append({k: c.get(k) for k in ("name", "black_share", "clipped_share")})
            f02 += c.get("fails", [])
    except ImportError:
        judged_by = "polysmith/body/look_body.still_shares (this lane's own)"
        for x in stills:
            c = lb.still_shares(x["file"])
            shares.append({k: c.get(k) for k in ("still", "black_share", "skin_clipped_share")})
            f02 += c.get("fails", [])
    r0["R0.2"] = {"judged_by": judged_by, "stills": shares, "fails": f02}
    r0["fails"] += f02
    say(f"{set_name}.gate: R0.2 by {judged_by}: {len(f02)} fails")
    if set_name == "body":
        # R0.8 the hips, from the engine's own bones
        at = {x["name"]: x.get("bones_at") or {} for x in stills}
        rest = at.get("a_pose_front") or {}
        posed = {p: at.get(f"{p}_front") or {} for p in GROUNDED}
        hb = B_("Hips")
        if rest.get(hb) and all(v.get(hb) for v in posed.values()):
            conv = lambda d: {k: np.asarray(v, float) for k, v in d.items()}  # noqa: E731
            rj = s.joint_positions()
            rj_e = {**{k: v for k, v in rj.items()}, **conv(rest)}
            hd = lb.hips_drop(rj_e, {p: {**rj, **conv(v)} for p, v in posed.items()}, B_)
            hd["from"] = "the engine's own bone positions (a_pose_front as rest)"
        else:
            hd = {"from": "the engine gave no bone positions", "fails": [
                "the engine gave no bone positions for the squat and the sit (gate_body.gd too old?): the hips' drop "
                "is not measured on what was drawn"]}
        r0["hips"] = hd
        r0["fails"] += hd["fails"]
        # R3.6: carried motions keep the source's drop
        mot = {}
        try:
            src0 = store.model_of(rec, 0)
            s0 = Skinned.load(src0)
            for want in (("Crouch_Idle_Loop", "Crouch"), ("Sitting_Idle_Loop", "Sitting")):
                c1, c0 = _find_clip(s, want), _find_clip(s0, want)
                if not c1 or not c0:
                    continue
                d1, d0 = lb.motion_drop(s, c1, B_), lb.motion_drop(s0, c0, lambda x: checks._full(s0.bone_names(), x))
                keep = d1 / max(d0, 1e-6)
                mot[c1] = {"drop_here": round(d1, 3), "drop_in_source": round(d0, 3), "kept": round(keep, 3)}
                if keep < lb.MOTION_KEEP:
                    r0["fails"].append(f"{c1}: the carried motion keeps {keep:.0%} of the source's hip drop "
                                       f"({d1:.2f} against {d0:.2f} of the leg; at least {lb.MOTION_KEEP:.0%})")
        except Exception as e:  # noqa: BLE001
            mot["error"] = f"{type(e).__name__}: {e}"
        r0["motions_carried"] = mot
        # R0.8 the collar and torn edges, on the very file
        from . import surface as su
        b = su.body_prims(model)
        mats = b["g"].j.get("materials", [])
        jp = s.joint_positions()
        neck = jp.get(B_("Neck"))
        uv = _body_uv(b)
        col = lb.collar(b["P"], b["F"], b["M"], mats, neck, UV=uv)
        r0["collar"] = col
        r0["fails"] += col.get("fails", [])
        others, floor = _head_parts(b["g"])
        # build P, P0.5: the collar's bulge and thickness along the line from the neck to its rim (the shared measure,
        # polysmith/look/collar.py), beside the rim number, which a shelf round the neck passes
        try:
            from ..look import collar as look_collar
            cfm = lb.find_collar(b["P"], b["F"], None if neck is None else np.asarray(neck, float), fm=b["M"],
                                 mat_names=[m.get("name", "") for m in mats])
            shelf = look_collar.measure(b["P"], b["F"], cfm, others)
            r0["collar_shape"] = shelf
            r0["fails"] += shelf.get("fails", [])
        except Exception as e:  # noqa: BLE001 - said, the rim number still stands
            r0["collar_shape"] = {"error": f"{type(e).__name__}: {e}"}
        te = lb.torn_edges(b["P"], b["F"], others, head_floor_y=floor)
        r0["torn"] = te
        r0["fails"] += te["fails"]
        say(f"body.gate: R0.8: hips {({k: v for k, v in hd.items() if k in GROUNDED})}; collar "
            f"{col.get('rim_standoff_mm')}; torn edges seen {te.get('seen_m')} m")
    else:
        tx = lb.hands_texels(s)
        hs = lb.hands_stills([x["file"] for x in stills if not x["name"].startswith("walk")])
        r0["hands_texels"] = tx
        r0["hands_stills"] = hs
        r0["fails"] += tx["fails"] + hs["fails"]
        say(f"hands.gate: R0.6: texels {({k: v for k, v in tx.items() if k != 'fails'})}; "
            f"left against right {hs['left_right']}")
    return r0


def _body_uv(b: dict):
    """The Body mesh's UVs in body_prims' own vertex order (None if it has none)."""
    g = b["g"]
    out = []
    for prim in g.j["meshes"][b["node"]["mesh"]]["primitives"]:
        f = g.accessor(prim["indices"]).reshape(-1, 3)
        used = np.unique(f)
        if "TEXCOORD_0" not in prim["attributes"]:
            return None
        out.append(g.accessor(prim["attributes"]["TEXCOORD_0"]).astype(float)[used])
    return np.concatenate(out)


def _head_parts(g) -> tuple[list, float | None]:
    parts, floor = [], None
    for n in g.j.get("nodes", []):
        if "mesh" in n and str(n.get("name", "")).split(".")[0] == "Head":
            for prim in g.j["meshes"][n["mesh"]]["primitives"]:
                P = g.accessor(prim["attributes"]["POSITION"]).astype(float)
                F = g.accessor(prim["indices"]).reshape(-1, 3)
                parts.append((P, F))
                floor = float(P[:, 1].min()) if floor is None else min(floor, float(P[:, 1].min()))
    return parts, floor
