"""hair.strands' guide strands as Blender hair curves (a Curves object, Blender 3.5 and later; checked on 4.2 and 5.x),
with the shell beside it for reference, saved as a .blend. Run by Polysmith:

    blender --background --factory-startup --python hair_curves.py -- --out <run folder>
        --strands <strands.npz> --shell <model.glb> --to <hair_curves.blend>

strands.npz: points (n, 3) float32 in glTF space (Y up), counts (m,) points per strand. Blender's space is Z up: a glTF
point (x, y, z) is Blender's (x, -z, y).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import numpy as np  # noqa: E402  (Blender ships numpy)

import pscommon as pc  # noqa: E402


def main():
    z = np.load(pc.opt("--strands"))
    pts, counts = z["points"].astype(np.float64), z["counts"].astype(np.int64)
    pc.empty_scene()
    shell = pc.opt("--shell")
    shell_objs = []
    if shell and os.path.isfile(shell):
        shell_objs = pc.import_model(shell)
    hc = bpy.data.hair_curves.new("HairGuides")
    hc.add_curves([int(c) for c in counts])
    bl = np.empty_like(pts)
    bl[:, 0], bl[:, 1], bl[:, 2] = pts[:, 0], -pts[:, 2], pts[:, 1]
    hc.attributes["position"].data.foreach_set("vector", bl.astype(np.float32).ravel())
    ob = bpy.data.objects.new("HairGuides", hc)
    bpy.context.scene.collection.objects.link(ob)
    if shell_objs:
        try:
            ob.parent = shell_objs[0]
            ob.matrix_parent_inverse = shell_objs[0].matrix_world.inverted()
        except Exception:  # noqa: BLE001
            pass
    to = pc.opt("--to")
    bpy.ops.wm.save_as_mainfile(filepath=to, compress=True)
    pc.finish({"curves": int(len(counts)), "points": int(len(pts)), "blend": to,
               "shell_objects": [o.name for o in shell_objs]})


pc.guarded(main)
