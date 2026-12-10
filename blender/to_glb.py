"""A model from anywhere (.fbx, .obj, .blend, .gltf) written as one .glb, unchanged otherwise: the first stage of an asset
that did not come as a .glb.

    blender --background --factory-startup --python to_glb.py -- --out <run folder> --in <model> --to <model.glb>
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pscommon as pc  # noqa: E402


def main():
    src, dst = pc.opt("--in"), pc.opt("--to")
    pc.empty_scene()
    meshes = pc.import_model(src)
    if not meshes:
        raise RuntimeError("the file has no mesh")
    skinned = any(o.find_armature() for o in meshes)
    lo, hi = pc.bounds(meshes)
    pc.export_glb(dst, skinned)
    pc.finish({"in": src, "out": dst, "meshes": len(meshes), "skinned": skinned,
               "size_blender_xyz_m": [round(x, 4) for x in (hi - lo)]})


pc.guarded(main)
