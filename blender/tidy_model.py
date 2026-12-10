"""mesh.tidy: weld its seams, take off its loose scraps, set it to its real size in metres, stand it on the floor, face it
the front. Copied from RPG_Forge (forge/threed/blender/tidy_model.py), where it is proven on hundreds of image-to-3D
models; the turn to face the front is added here.

    blender --background --factory-startup --python tidy_model.py -- --out <run folder> --in <in.glb> --to <out.glb>
            [--scraps 0.02] [--weld 0.00001] [--height M | --width M | --depth M] [--turn DEG] [--no-floor] [--keep-centre]

In order:
  weld    vertices closer than --weld metres are joined. A .glb splits every vertex along its texture seams, so without
          this every texture island counts as a separate piece; the textures are kept (they belong to the faces'
          corners, not the vertices).
  scraps  every loose piece with fewer than --scraps of the largest piece's vertices is removed (0 = keep all).
  turn    the whole model is turned about the up axis by --turn degrees (positive: anticlockwise seen from above), so
          its front faces +Z in the .glb (the engine's model front).
  size    the whole model is scaled, keeping its shape, so its height (or width, or depth) is the given metres.
  floor   its lowest point is put on the floor and it is centred over the origin (--no-floor / --keep-centre to skip).
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pscommon as pc  # noqa: E402

import bmesh  # noqa: E402
import bpy  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402


def pieces(bm) -> list:
    """Connected pieces of a mesh, as lists of its vertices."""
    seen = set()
    out = []
    for v in bm.verts:
        if v.index in seen:
            continue
        stack, part = [v], []
        seen.add(v.index)
        while stack:
            x = stack.pop()
            part.append(x)
            for e in x.link_edges:
                y = e.other_vert(x)
                if y.index not in seen:
                    seen.add(y.index)
                    stack.append(y)
        out.append(part)
    return out


def main() -> None:
    src, dst = pc.opt("--in"), pc.opt("--to")
    scraps = float(pc.opt("--scraps", 0.02))
    weld = float(pc.opt("--weld", 0.00001))
    turn = float(pc.opt("--turn", 0) or 0)
    pc.empty_scene()
    bpy.ops.import_scene.gltf(filepath=src)
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not meshes:
        raise RuntimeError("the file has no mesh")
    lo0, hi0 = pc.bounds(meshes)
    report = {"in": src, "out": dst, "size_before_m": [round(x, 4) for x in (hi0 - lo0)], "meshes": len(meshes),
              "welded": 0, "pieces_before": 0, "pieces_after": 0, "removed_vertices": 0}
    skinned = any(o.find_armature() for o in meshes)
    for o in meshes:
        bm = bmesh.new()
        bm.from_mesh(o.data)
        n0 = len(bm.verts)
        if weld > 0:
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld)
            report["welded"] += n0 - len(bm.verts)
        bm.verts.index_update()
        parts = pieces(bm)
        report["pieces_before"] += len(parts)
        if scraps > 0 and len(parts) > 1:
            big = max(len(p) for p in parts)
            gone = [v for p in parts if len(p) < scraps * big for v in p]
            report["removed_vertices"] += len(gone)
            bmesh.ops.delete(bm, geom=gone, context="VERTS")
            bm.verts.index_update()
            report["pieces_after"] += len(pieces(bm))
        else:
            report["pieces_after"] += len(parts)
        bm.to_mesh(o.data)
        bm.free()
        o.data.update()
    bpy.context.view_layer.update()
    roots = [o for o in bpy.context.scene.objects if o.parent is None]
    if turn:
        R = Matrix.Rotation(math.radians(turn), 4, "Z")        # Blender's Z is the .glb's Y (up)
        for r in roots:
            r.matrix_world = R @ r.matrix_world
        report["turned_deg"] = turn
        bpy.context.view_layer.update()
    lo, hi = pc.bounds(meshes)
    size = hi - lo                                   # Blender is Z-up: x width, y depth, z height
    want = None
    for flag, axis in (("--height", 2), ("--width", 0), ("--depth", 1)):
        if pc.opt(flag):
            want = (float(pc.opt(flag)), axis, flag[2:])
            break
    if want and size[want[1]] > 1e-9:
        k = want[0] / size[want[1]]
        for r in roots:
            r.scale = r.scale * k
            r.location = r.location * k
        report["scaled_by"] = round(k, 6)
        report["scaled_to"] = {want[2]: want[0]}
        bpy.context.view_layer.update()
        lo, hi = pc.bounds(meshes)
    if "--no-floor" not in pc.ARGV:
        keep = "--keep-centre" in pc.ARGV
        shift = Vector((0.0 if keep else -(lo.x + hi.x) / 2, 0.0 if keep else -(lo.y + hi.y) / 2, -lo.z))
        for r in roots:
            r.location = r.location + shift
        bpy.context.view_layer.update()
        lo, hi = pc.bounds(meshes)
    report["size_after_m"] = {"width": round(hi.x - lo.x, 4), "depth": round(hi.y - lo.y, 4), "height": round(hi.z - lo.z, 4)}
    report["floor"] = round(lo.z, 5)
    pc.export_glb(dst, skinned)
    pc.finish(report)


pc.guarded(main)
