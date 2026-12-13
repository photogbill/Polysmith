"""Phase 6's operations: performance (docs/PERFORM.md; block D of build F). Registered with ops.py's own @op.

    perform.sing     D1: a sung line (sound, words, word timings) to the head's shapes: one animation in the .glb and a
                     track file for the engine kit; the eyes alive with it (D6)
    perform.speak    D2: the same for a spoken line (speech's shorter vowels)
    perform.face     D3: a film of a face to the 52 shapes per frame (MediaPipe), smoothed, from neutral, blinks sharp
    perform.fingers  D4: a film of hands to the fingers' bends, as a clip on a person in the shared bone layout
    perform.body     D5: our own pass over a body's per-frame joints (smoothed, the floor, feet locked while planted)
    perform.eyes     D6 alone: blinks, saccades, lids following the gaze, a look-at target, over any length
    perform.gate     D7: the Performance set in the game engine: stills at marked times with the word under each, and a
                     film of the whole line with its sound, by the engine's own movie writer; measured first

Every operation that makes a model checkpoints first (store.begin_stage); nothing is deleted. A performance stage holds
`model.glb` (the source with the animation), `perform.json` (the kit's track file), `line.wav` (the sound, when there
is one) and `measures.json`.
"""
from __future__ import annotations

import json
import shutil
import zlib
from pathlib import Path

from . import paths, store
from .ops import AXES, done, op, _asset, _rel

PREFER = ("head.lod", "head.shapes", "head.mouth", "head.join", "body.lod", "body.motions", "body.join_head")
MADE_LINE = [("the", 0.60, 0.80), ("light", 0.85, 1.70), ("will", 1.75, 2.05), ("find", 2.10, 2.90), ("me", 2.95, 4.20),
             ("oh", 4.90, 5.80), ("sing", 5.85, 6.40), ("it", 6.45, 6.70), ("back", 6.75, 7.30), ("to", 7.35, 7.60),
             ("my", 7.65, 8.10), ("soul", 8.15, 9.60)]


def _source(rec: dict, inp: dict) -> Path:
    if inp.get("model"):
        p = Path(str(inp["model"]))
        p = p if p.is_absolute() else paths.root() / p
        if not p.is_file():
            raise store.StoreError(f"no model at {p}")
        return p
    if inp.get("stage") is not None:
        return store.stage_dir(rec, store.find_stage(rec, inp["stage"])) / "model.glb"
    for want in PREFER:
        s = next((x for x in reversed(store.live_stages(rec)) if x["op"] == want), None)
        if s is not None and (store.stage_dir(rec, s) / "model.glb").is_file():
            return store.stage_dir(rec, s) / "model.glb"
    return store.current_model(rec)


def _words(inp: dict, say) -> tuple[list[dict], str | None, str]:
    """(word timings, the sound's path or None, where they came from)."""
    w = inp.get("words")
    snd = inp.get("sound")
    src = "the input"
    if w is None:
        subj = paths.local() / "perform_subject.json"
        if subj.is_file():
            j = json.loads(subj.read_text(encoding="utf-8"))
            w, snd, src = j.get("words"), snd or j.get("sound"), "local\\perform_subject.json"
    if isinstance(w, str):
        p = Path(w) if Path(w).is_absolute() else paths.root() / w
        j = json.loads(p.read_text(encoding="utf-8"))
        w = j.get("words") if isinstance(j, dict) else j
        if isinstance(j, dict) and not snd and j.get("sound"):
            snd = str((p.parent / j["sound"]) if not Path(j["sound"]).is_absolute() else j["sound"])
    if not w:
        say("perform: no line named (local\\perform_subject.json): a made line is used, with a made sound")
        return [{"word": a, "start": s, "end": e} for a, s, e in MADE_LINE], None, "a made line"
    for x in w:
        if not {"word", "start", "end"} <= set(x):
            raise store.StoreError("each word needs word, start and end (seconds): see docs/PERFORM.md")
    return [{"word": str(x["word"]), "start": float(x["start"]), "end": float(x["end"])} for x in w], snd, src


def _lip(inp, who, ctx, mode: str):
    import numpy as np
    from .perform import audio, eyes as ey, lipsync as ls, tracks as tk
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    src = _source(rec, inp)
    words, snd, wsrc = _words(inp, say)
    fps = int(inp.get("fps") or 60)
    name = str(inp.get("name") or f"perform_{mode}")
    tools = ["polysmith", "polysmith_perform_lipsync", "polysmith_eyes_alive"]
    st, d = store.begin_stage(rec, f"perform.{mode}", who, {"words_from": wsrc, "fps": fps, "name": name}, tools)
    try:
        env, sound_note = None, ""
        if snd:
            x, sr, how = audio.read(snd)
            env = audio.envelope(x, sr, fps)
            audio.write_wav(d / "line.wav", x, sr)
            sound_note = f"{Path(str(snd)).name} ({how}, {len(x) / sr:.1f} s)"
        else:
            x = audio.made_line(words)
            audio.write_wav(d / "line.wav", x, 22050)
            env = audio.envelope(x, 22050, fps)
            sound_note = "a made sound (a tone per word)"
        perf = ls.tracks(words, mode, fps, env, duration=(len(x) / (sr if snd else 22050)))
        if inp.get("eyes", True) is not False:
            look = inp.get("look_at") or [0.0, 0.0]
            e = ey.alive(perf["frames"], fps, perf["segments"], words, seed=zlib.crc32(name.encode()) % 10000,
                         look_at=(float(look[0]), float(look[1])))
            ey.merge(perf["tracks"], e)
            perf["yaw_deg"], perf["pitch_deg"] = e["yaw_deg"], e["pitch_deg"]
            perf["blinks"] = e["blinks"]
        perf["marks"] = tk.marks(perf)
        meas = ls.measures(perf, words)
        wrote = tk.write_glb(src, d / "model.glb", perf, name)
        tk.write_track_file(d / "perform.json", perf, "line.wav", name)
        res = {"mode": mode, "words": len(words), "words_from": wsrc, "sound": sound_note, "fps": fps,
               "seconds": round(perf["duration"], 2), "measures": meas, "marks": perf["marks"], "file": wrote,
               "phonemes_from": {k: sum(1 for w in perf["words"] if w["from"] == k) for k in ("dictionary", "common", "rules")},
               "source_model": _rel(src)}
        (d / "measures.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
        store.finish_stage(rec, st, ctx.get("run_id", ""), {k: res[k] for k in ("mode", "words", "seconds", "measures")})
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    return done({"asset": rec["id"], "stage": d.name, **res, "axes": AXES},
                "perform.gate plays it in the engine" if meas["clean"] else "the measure's fails name what to fix")


@op("perform.sing", "change", "D1: a sung line to the head's shapes. Words to phonemes (a pronouncing dictionary when "
    "one is allowed here, else rules), phonemes to the 15 visemes; vowels held for the note, consonants short at its "
    "edges, the jaw with the sound's loudness, neighbours blended, a breath before each phrase, long notes never still; "
    "the eyes alive (D6). One animation in a copy of the model and the kit's track file. Measured: every word's mouth "
    "shape within 40 ms, no weight jumping over 0.5 a frame, the mouth shut on P, B and M, the eyes blinking.",
    {"asset": "required: a head or person asset", "words": "optional: a timings file (docs/PERFORM.md) or a list of "
     "{word, start, end}; default local\\perform_subject.json, else a made line",
     "sound": "optional: the line's sound (WAV; other forms through ffmpeg)", "model": "optional: a .glb to drive",
     "stage": "optional: the stage whose model to drive (default the newest head.lod, head.shapes ...)",
     "fps": "optional (60)", "eyes": "optional: false leaves the eyes still", "look_at": "optional: [yaw, pitch] degrees",
     "name": "optional: the animation's name"}, long=True)
def _perform_sing(inp, who, ctx):
    return _lip(inp, who, ctx, "sing")


@op("perform.speak", "change", "D2: a spoken line to the head's shapes, as perform.sing with speech's shorter vowels.",
    {"asset": "required", "words": "optional (as perform.sing)", "sound": "optional", "model": "optional",
     "stage": "optional", "fps": "optional (60)", "eyes": "optional", "look_at": "optional", "name": "optional"},
    long=True)
def _perform_speak(inp, who, ctx):
    return _lip(inp, who, ctx, "speak")


@op("perform.eyes", "change", "D6 alone: the eyes alive over a given length (blinks at a living rate, small jumps of the "
    "gaze, lids following it, a look-at target), as one animation in a copy of the model and a track file.",
    {"asset": "required", "seconds": "optional (10)", "look_at": "optional: [yaw, pitch]", "model": "optional",
     "stage": "optional", "fps": "optional (60)"}, long=True)
def _perform_eyes(inp, who, ctx):
    from .perform import eyes as ey, tracks as tk
    rec = store.load(_asset(inp))
    src = _source(rec, inp)
    fps = int(inp.get("fps") or 60)
    n = int(float(inp.get("seconds") or 10) * fps)
    look = inp.get("look_at") or [0.0, 0.0]
    st, d = store.begin_stage(rec, "perform.eyes", who, {"seconds": n / fps}, ["polysmith", "polysmith_eyes_alive"])
    try:
        e = ey.alive(n, fps, look_at=(float(look[0]), float(look[1])))
        perf = {"fps": fps, "frames": n, "duration": n / fps, "tracks": e["tracks"], "yaw_deg": e["yaw_deg"],
                "pitch_deg": e["pitch_deg"]}
        wrote = tk.write_glb(src, d / "model.glb", perf, "perform_eyes")
        tk.write_track_file(d / "perform.json", perf, None, "perform_eyes")
        res = {"blinks": e["blinks"], "saccades": len(e["saccades"]), "file": wrote}
        store.finish_stage(rec, st, ctx.get("run_id", ""), {"blinks": len(e["blinks"])})
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    return done({"asset": rec["id"], "stage": d.name, **res}, "perform.gate")


@op("perform.face", "change", "D3: a film of a face (one camera, a file) to the 52 shapes per frame through MediaPipe's "
    "face landmarker, each started from neutral (the first second), smoothed by a one-euro filter, blinks kept sharp; "
    "one animation in a copy of the model and a track file. Runs on a computer with MediaPipe and OpenCV.",
    {"asset": "required", "film": "required: the film's path", "mirror": "optional: true for a mirrored (selfie) film",
     "model": "optional", "stage": "optional"}, long=True)
def _perform_face(inp, who, ctx):
    from .perform import capture as cp, tracks as tk
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    src = _source(rec, inp)
    film = Path(str(inp["film"]))
    mf = paths.root() / "templates" / "mediapipe_face" / "files" / "face_landmarker.task"
    if not mf.is_file():
        raise store.StoreError(f"MediaPipe's face model is not fetched ({_rel(mf)}): run fetch.bat")
    st, d = store.begin_stage(rec, "perform.face", who, {"film": film.name}, ["polysmith", "mediapipe",
                                                                             "polysmith_perform_capture"])
    try:
        perf = cp.face_from_film(film, mf, say, bool(inp.get("mirror")))
        perf["fps"] = int(round(perf["fps"]))
        wrote = tk.write_glb(src, d / "model.glb", perf, "perform_face")
        tk.write_track_file(d / "perform.json", perf, None, "perform_face")
        res = {"frames": perf["frames"], "fps": perf["fps"], "face_found_share": perf["face_found_share"], "file": wrote}
        store.finish_stage(rec, st, ctx.get("run_id", ""), res)
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    return done({"asset": rec["id"], "stage": d.name, **res}, "perform.gate")


@op("perform.fingers", "change", "D4: a film of hands to the fingers: MediaPipe's 21 points a hand, each finger's bends "
    "and spread, the thumb's reach, smoothed; given to the hands' own pose rule frame by frame, as a clip "
    "(`Fingers_<film>`) on a person in the shared bone layout. Runs on a computer with MediaPipe and OpenCV.",
    {"asset": "required: a person asset with a skeleton", "film": "required", "stage": "optional"}, long=True)
def _perform_fingers(inp, who, ctx):
    import numpy as np
    from .body import glbedit
    from .body.skinned import quat_mul
    from .hands import poses as hp
    from .ops_body import _prims_of, _skinned
    from .perform import capture as cp
    say = ctx.get("say") or (lambda m: None)
    rec = store.load(_asset(inp))
    src = _source(rec, inp)
    film = Path(str(inp["film"]))
    mf = paths.root() / "templates" / "mediapipe_hand" / "files" / "hand_landmarker.task"
    if not mf.is_file():
        raise store.StoreError(f"MediaPipe's hand model is not here ({_rel(mf)}): fetch.bat brings it once its "
                               "SOURCE.json is in place (docs/PERFORM.md)")
    s = _skinned(src)
    st, d = store.begin_stage(rec, "perform.fingers", who, {"film": film.name},
                              ["polysmith", "mediapipe", "polysmith_perform_capture", "polysmith_finger_poses"])
    try:
        got = cp.fingers_from_film(film, mf, say)
        fps = got["fps"]
        chans = {}
        for side, seq in got["hands"].items():
            for k, pose in enumerate(seq):
                hp.POSES["_frame"] = pose
                try:
                    rot = hp.rotations(s, "_frame", (side,))
                finally:
                    hp.POSES.pop("_frame", None)
                for b, q in rot.items():
                    node = s.nodes[s.by_name[b]]
                    v = quat_mul(np.asarray(node.get("rotation", [0, 0, 0, 1]), float), q)
                    c = chans.setdefault(b, {"node": b, "path": "rotation", "times": [], "values": []})
                    c["times"].append(k / fps)
                    c["values"].append((v / np.linalg.norm(v)).tolist())
        clip = {"name": f"Fingers_{film.stem}", "channels": list(chans.values())}
        glbedit.write(src, d / "model.glb", _prims_of(s), add_animations=[clip])
        (d / "fingers.json").write_text(json.dumps(got, default=str), encoding="utf-8")
        res = {"frames": got["frames"], "fps": fps, "bones": len(chans), "clip": clip["name"]}
        store.finish_stage(rec, st, ctx.get("run_id", ""), res)
    except Exception:
        store.move_aside(rec["id"], d, "failed_" + d.name)
        raise
    return done({"asset": rec["id"], "stage": d.name, **res}, "body.gate")


@op("perform.body", "read", "D5's own pass over a body's per-frame joints (any body model's, in metres, the shared "
    "layout's joint names): smoothed over a sliding window, the floor found from the frames a foot is planted, each "
    "foot locked while planted (the leg solved again, its bones' lengths kept). Writes the cleaned joints beside the "
    "input. The per-frame body model is an optional ComfyUI ability; this pass needs none.",
    {"joints": "required: a JSON {fps, joints: {name: [[x, y, z] per frame]}}", "window": "optional (7 frames)"})
def _perform_body(inp, who, ctx):
    import numpy as np
    from .perform import capture as cp
    p = Path(str(inp["joints"]))
    p = p if p.is_absolute() else paths.root() / p
    j = json.loads(p.read_text(encoding="utf-8"))
    r = cp.body_pass({k: np.asarray(v, float) for k, v in j["joints"].items()}, float(j.get("fps") or 30),
                     int(inp.get("window") or 7))
    out = p.with_name(p.stem + "_clean.json")
    out.write_text(json.dumps({"fps": j.get("fps") or 30, "floor_m": r["floor_m"],
                               "joints": {k: np.round(v, 5).tolist() for k, v in r["joints"].items()}}), encoding="utf-8")
    return done({"cleaned": _rel(out) if str(out).startswith(str(paths.root())) else str(out),
                 **{k: v for k, v in r.items() if k != "joints"}},
                "fit the cleaned motion to the shared bone layout (body.motions takes a library; see docs/PERFORM.md)")


@op("perform.gate", "change", "D7: the Performance set in the game engine: the newest performance stage played on its "
    "model with its sound; stills at the marked times (each viseme at its peak, a held vowel's middle, a breath, a "
    "blink) with the word under each, and a film of the whole line with its sound by the engine's movie writer. "
    "Measured first (perform.sing's own measures).",
    {"asset": "required", "stage": "optional: a performance stage (default the newest)",
     "light": "optional (default the set's own)", "film": "optional: false for stills only"}, long=True)
def _perform_gate(inp, who, ctx):
    from .perform import gate_perform as gp
    rec = store.load(_asset(inp))
    if inp.get("stage") is not None:
        st = store.find_stage(rec, inp["stage"])
    else:
        st = next((s for s in reversed(store.live_stages(rec)) if s["op"].startswith("perform.")), None)
    if st is None:
        raise store.StoreError(f"{rec['id']} has no performance yet: run perform.sing or perform.speak first")
    judged = gp.run(rec, st, str(inp.get("light") or ""), who, film=inp.get("film") is not False, say=ctx.get("say"))
    judged["stills"] = [_rel(paths.root() / s) if not Path(s).is_absolute() else s for s in judged["stills"]]
    return done(judged, "look at the stills and the film, then gate.result" if judged["state"] != "failed"
                else "the measurement fails name what to fix")
