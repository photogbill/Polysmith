"""mesh.lod's Blender route (Phase 5, O10), used when meshoptimizer is not installed in Polysmith's environment: each
level is a copy of the model through Blender's Decimate (collapse), which carries texture coordinates and normals.

    blender --background --factory-startup --python lod.py -- --out <run folder> --in <model.glb> --to <folder>
            --keep 0.5,0.25

Writes <to>/raw_lod<n>.glb for each share; Polysmith reads each one back, measures its outline against the model and
writes it again with the model's own maps (so every level shares one material).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pscommon as pc  # noqa: E402

import bpy  # noqa: E402


def main():
    src, to = pc.opt("--in"), pc.opt("--to")
    keep = [float(x) for x in pc.opt("--keep", "0.5,0.25").split(",") if x]
    os.makedirs(to, exist_ok=True)
    pc.empty_scene()
    objs = pc.import_model(src)
    if not objs:
        raise RuntimeError("the file has no mesh")
    for o in bpy.context.scene.objects:
        o.select_set(o in objs)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    if len(objs) > 1:
        bpy.ops.object.join()
    base = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for x in list(bpy.context.scene.objects):
        if x is not base:
            bpy.data.objects.remove(x, do_unlink=True)
    tri0 = sum(len(p.vertices) - 2 for p in base.data.polygons)
    rows = []
    for i, k in enumerate(keep, 1):
        c = base.copy()
        c.data = base.data.copy()
        bpy.context.scene.collection.objects.link(c)
        for x in bpy.context.scene.objects:
            x.select_set(x is c)
        bpy.context.view_layer.objects.active = c
        m = c.modifiers.new("decimate", "DECIMATE")
        m.decimate_type = "COLLAPSE"
        m.ratio = float(k)
        m.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=m.name)
        path = os.path.join(to, f"raw_lod{i}.glb")
        bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True,
                                  export_texcoords=True, export_normals=True, export_materials="NONE",
                                  export_animations=False, export_skins=False, export_draco_mesh_compression_enable=False)
        rows.append({"level": i, "keep": k, "file": os.path.basename(path),
                     "triangles": sum(len(p.vertices) - 2 for p in c.data.polygons)})
        bpy.data.objects.remove(c, do_unlink=True)
    pc.finish({"levels": rows, "triangles_lod0": tri0})


if __name__ == "__main__":
    pc.guarded(main)
