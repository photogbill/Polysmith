"""The gate's scale figure: a real human body from the MakeHuman system assets (CC0), stood up at 1.80 m, in one plain
grey, written as a .glb the gate places beside every thing it judges.

    blender --background --factory-startup --python gate_figure.py -- --out <run folder> --in <proxy .obj> --to <figure.glb>
            [--height 1.8]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pscommon as pc  # noqa: E402

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402


def main():
    src, dst = pc.opt("--in"), pc.opt("--to")
    height = float(pc.opt("--height", 1.8))
    pc.empty_scene()
    meshes = pc.import_model(src)
    if not meshes:
        raise RuntimeError("the figure file has no mesh")
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    lo, hi = pc.bounds([o])
    k = height / max(hi.z - lo.z, 1e-9)
    o.scale = (k, k, k)
    bpy.ops.object.transform_apply(scale=True)
    lo, hi = pc.bounds([o])
    o.location = o.location + Vector((-(lo.x + hi.x) / 2, -(lo.y + hi.y) / 2, -lo.z))
    bpy.ops.object.transform_apply(location=True)
    o.name = "ScaleFigure_1_80m"
    mat = bpy.data.materials.new("ScaleFigure")
    mat.use_nodes = True
    b = mat.node_tree.nodes.get("Principled BSDF")
    if b:
        b.inputs["Base Color"].default_value = (0.55, 0.56, 0.58, 1.0)
        b.inputs["Roughness"].default_value = 0.8
    o.data.materials.clear()
    o.data.materials.append(mat)
    for p in o.data.polygons:
        p.use_smooth = True
    lo, hi = pc.bounds([o])
    pc.export_glb(dst)
    pc.finish({"in": src, "out": dst, "height_m": round(hi.z - lo.z, 4), "triangles": sum(len(p.vertices) - 2 for p in o.data.polygons)})


pc.guarded(main)
