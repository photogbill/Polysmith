"""Shared by Polysmith's Blender scripts (run inside Blender, `--background --factory-startup`). Blender 4.2 and later.

Each script is started as  blender ... --python <script>.py -- --out <run folder> <its own arguments>
and ends with `finish(result)`: result.json in the run folder, one line `POLYSMITH_RESULT {json}`, then a hard exit
(Blender 4.2's Python can fall over while shutting down, after the work is done and saved).
"""
import json
import os
import sys
import traceback

import bpy                      # first: as a module, Blender's own packages (bmesh, mathutils) come with it
from mathutils import Matrix, Vector

ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def opt(flag, default=None):
    return ARGV[ARGV.index(flag) + 1] if flag in ARGV and ARGV.index(flag) + 1 < len(ARGV) else default


def out_dir():
    d = opt("--out") or os.getcwd()
    os.makedirs(d, exist_ok=True)
    return d


def finish(result: dict, code: int = 0) -> None:
    result.setdefault("blender", bpy.app.version_string)
    with open(os.path.join(out_dir(), "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1, default=str)
    print("POLYSMITH_RESULT " + json.dumps(result, default=str), flush=True)
    sys.stdout.flush()
    os._exit(code)


def guarded(main) -> None:
    """Run main(); any failure becomes {"error": ...} in result.json and exit 1."""
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        finish({"error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-3000:]}, 1)


def empty_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_model(path: str) -> list:
    """Import a model by its extension; returns the mesh objects."""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=path, forward_axis="NEGATIVE_Z", up_axis="Y")
    elif ext == ".blend":
        with bpy.data.libraries.load(path, link=False) as (src, dst):
            dst.objects = list(src.objects)
        for o in dst.objects:
            if o is not None:
                bpy.context.scene.collection.objects.link(o)
    else:
        raise RuntimeError(f"cannot read {ext}")
    return [o for o in bpy.context.scene.objects if o.type == "MESH"]


def bounds(objs):
    lo = Vector((1e18,) * 3)
    hi = Vector((-1e18,) * 3)
    for o in objs:
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            lo = Vector(map(min, lo, w))
            hi = Vector(map(max, hi, w))
    return lo, hi


def export_glb(path: str, skinned: bool = False) -> None:
    for o in bpy.context.scene.objects:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True,
                              export_animations=skinned, export_skins=skinned,
                              export_draco_mesh_compression_enable=False)


def camera_from(spec: dict, name: str = "ps_camera"):
    """A Blender camera from polysmith.geom.cameras.to_blender(): location, rotation columns, lens."""
    data = bpy.data.cameras.new(name)
    cam = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(cam)
    R = spec["rotation"]
    M = Matrix(((R[0][0], R[0][1], R[0][2], spec["location"][0]),
                (R[1][0], R[1][1], R[1][2], spec["location"][1]),
                (R[2][0], R[2][1], R[2][2], spec["location"][2]),
                (0.0, 0.0, 0.0, 1.0)))
    cam.matrix_world = M
    data.sensor_fit = "AUTO"
    if spec.get("kind", "ortho") == "ortho":
        data.type = "ORTHO"
        data.ortho_scale = float(spec["ortho_scale"])
    else:
        data.type = "PERSP"
        data.angle = float(spec["fov_rad"])
    data.clip_start = 0.001
    data.clip_end = 100000.0
    data.shift_x = data.shift_y = 0.0
    return cam
