"""polysmith_look: a picture of an asset (section 8 of the plan, "the important one").

    look(asset, view="front", shading="clay", pose="rest", stage=None, size=768, bone="")

view     front, back, left, right, top, bottom, three_quarter (the named views of geom/cameras.py; "side" is left), or
         a camera dict (geom/cameras.py's form). face, left hand, right hand and hairline need a person's landmarks
         (Phase 2 onward) and say so.
shading  textured, clay, wire (wire over clay), normals, weights (with `bone`), uv (the texture with its UV layout drawn
         on it; no Blender), flow (the hair lab's flow field: Phase 3).
pose     rest. Named poses and shapes come with the skeleton (Phase 4) and say so.
stage    any stage (number, folder name or operation); the current one by default.

Pictures are kept under work\\<id>\\looks\\<stage>\\ with the camera beside each, and made again only when missing. Marks
lifted onto the same model are drawn over the picture (marks.overlay); the answer names the picture with them.
"""
from __future__ import annotations

import json
from pathlib import Path

from .. import blender, paths, store
from ..geom import cameras
from ..geom.meshio import Glb

SHADINGS = ("textured", "clay", "wire", "normals", "weights", "uv", "flow")
LATER_VIEWS = {"face": 2, "left_hand": 4, "right_hand": 4, "hairline": 3, "left hand": 4, "right hand": 4}


class LookError(store.StoreError):
    pass


def bounds_of(model: Path) -> tuple:
    g = Glb.load(model)
    lo, hi = g.bounds()
    return lo, hi


def looks_dir(rec: dict, st: dict) -> Path:
    return paths.ensure(store.folder(rec["id"]) / "looks" / store.stage_dir(rec, st).name)


def camera_for(view, lo, hi, size: int) -> dict:
    if isinstance(view, dict):
        cam = dict(view)
        cam.setdefault("size", size)
        cam.setdefault("name", "camera")
        if cam.get("kind", "ortho") == "ortho" and "ortho_size" not in cam:
            raise LookError("an orthographic camera needs ortho_size (metres across the picture)")
        return cam
    v = str(view or "front").lower().replace("-", "_")
    if v in LATER_VIEWS:
        raise LookError(f"the {v} view needs a person's landmarks, which come in Phase {LATER_VIEWS[v]}; "
                        f"the views now are {', '.join(cameras.VIEWS)}")
    return cameras.named(v, lo, hi, size)


def shot_name(cam: dict, shading: str, bone: str, pose: str) -> str:
    tag = cam.get("name", "camera")
    if tag == "camera":
        import hashlib
        tag = "cam_" + hashlib.sha1(json.dumps(cam, sort_keys=True).encode()).hexdigest()[:8]
    return f"{tag}_{shading}{('_' + store.slug(bone)) if bone else ''}_{pose}_{int(cam['size'])}"


def uv_picture(model: Path, out: Path, size: int) -> Path:
    """The colour texture with the UV layout's triangle edges drawn over it (Pillow; no Blender)."""
    from PIL import Image, ImageDraw
    g = Glb.load(model)
    m = g.mesh()
    base = None
    for mat in m.get("materials") or []:
        base = g.texture_image(mat, "baseColorTexture")
        if base is not None:
            break
    img = (base.convert("RGB").resize((size, size)) if base is not None else Image.new("RGB", (size, size), (60, 60, 64)))
    UV = m.get("UV")
    if UV is None or not len(UV):
        raise LookError("this model has no texture coordinates (UVs)")
    d = ImageDraw.Draw(img, "RGBA")
    F = m["F"]
    pts = UV[F] * size                       # glTF: v=0 is the top of the picture
    step = max(1, len(F) // 60000)
    for tri in pts[::step]:
        d.polygon([tuple(p) for p in tri], outline=(255, 210, 40, 150))
    img.save(out)
    return out


def render(rec: dict, st: dict, shots: list[dict], who: str = "", say=None) -> dict:
    """Render several shots of one stage in one Blender run. shots: [{"camera", "shading", "bone", "file"}]."""
    model = store.model_of(rec, st["n"])
    todo = [s for s in shots if not Path(s["file"]).is_file()]
    if not todo:
        return {"rendered": 0}
    d = looks_dir(rec, st)
    run_dir = paths.ensure(d / "_runs" / f"{store.now().replace(':', '').replace('-', '')}_{len(todo)}")
    spec = {"model": str(model), "pose": "rest",
            "shots": [{"file": str(s["file"]), "camera": cameras.to_blender(s["camera"]), "shading": s["shading"],
                       "bone": s.get("bone") or ""} for s in todo]}
    (run_dir / "spec.json").write_text(json.dumps(spec, indent=1), encoding="utf-8")
    res = blender.run("look.py", ["--spec", str(run_dir / "spec.json")], run_dir, name="look", who=who, minutes=15, say=say)
    for s in todo:
        Path(str(s["file"]) + ".camera.json").write_text(json.dumps(s["camera"], indent=1), encoding="utf-8")
    return {"rendered": len(todo), "seconds": res.get("_seconds"), "run": str(run_dir)}


def look(aid: str, view="front", shading: str = "clay", pose: str = "rest", stage=None, size: int = 768, bone: str = "",
         marks: bool = True, who: str = "", say=None) -> dict:
    rec = store.load(aid)
    st = store.find_stage(rec, stage)
    model = store.model_of(rec, st["n"])
    shading = str(shading or "clay").lower()
    if shading == "wire_over_clay":
        shading = "wire"
    if shading not in SHADINGS:
        raise LookError(f"no shading {shading!r}; the shadings are {', '.join(SHADINGS)}")
    if shading == "flow":
        raise LookError("flow shows a hair flow field, which the hair lab makes (Phase 3); this asset has none yet")
    if str(pose or "rest") != "rest":
        raise LookError("named poses and shapes come with the skeleton and the face shapes (Phases 2 and 4); "
                        "only pose=rest now")
    if shading == "weights" and not bone:
        raise LookError("weights needs bone: the bone whose weights to show")
    size = max(128, min(int(size or 768), 2048))
    lo, hi = bounds_of(model)
    cam = camera_for(view, lo, hi, size)
    d = looks_dir(rec, st)
    out = d / (shot_name(cam, shading, bone, pose) + ".png")
    info = {"asset": aid, "stage": store.stage_dir(rec, st).name, "view": cam.get("name"), "shading": shading,
            "pose": pose, "size_px": size, "axes": {"up": "+Y", "front": "+Z", "units": "metres"},
            "model_size_m": {"width": round(float(hi[0] - lo[0]), 4), "height": round(float(hi[1] - lo[1]), 4),
                             "depth": round(float(hi[2] - lo[2]), 4)},
            "camera": cam}
    if shading == "uv":
        if not out.is_file():
            uv_picture(model, out, size)
        info["picture"] = str(out)
        return info
    render(rec, st, [{"camera": cam, "shading": shading, "bone": bone, "file": str(out)}], who=who, say=say)
    info["picture"] = str(out)
    if marks and (rec.get("marks") or {}):
        from .. import marks as marksmod
        drawn = marksmod.overlay(rec, st, cam, out)
        if drawn:
            info["picture_plain"] = str(out)
            info["picture"] = drawn["picture"]
            info["marks_drawn"] = drawn["marks"]
    return info


def rel(p) -> str:
    try:
        return Path(p).resolve().relative_to(paths.root().resolve()).as_posix()
    except ValueError:
        return str(p)
