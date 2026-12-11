"""head.join and body.weights_transfer, Blender's part: the head on its rigged body, the body's own mesh, skeleton and
motions kept (RPG_Forge's keep_surface_after_rig lesson: never trust a rigger's mesh; here no rigger runs at all, the
body is already rigged). The head stays its own meshes (Head, Eye_L, Eye_R, Teeth, Tongue) with their shapes.

    blender --background --factory-startup --python head_join.py -- --out <run folder>
            --body <rigged body.glb> --head <head_placed.glb> --join <join.json> --to <out.glb>

join.json (written by Polysmith's numpy step, polysmith/head/join.py) carries, in glTF space (metres, Y up):
  collar_y      the body is cut there (everything above it goes; the head's neck reaches below it)
  head_joint    the body's Head bone, parent of the two new eye bones
  eye_centres   {"L": xyz, "R": xyz}: Eye_L and Eye_R bones there, pointing forward
  weights       {"bones": [...], "points": [[x, y, z], ...], "w": [[...], ...]}: every head vertex position and its
                weights by bone; each mesh vertex takes the nearest point's weights (a .glb splits vertices at UV seams,
                so the order cannot be relied on; positions can)

In order: the body at rest; the body's mesh cut at the collar (bisect, the part above removed); the head imported; two
eye bones added under the Head bone; each head mesh parented to the skeleton with its weights and an Armature modifier
(the eyeballs wholly on their eye bones); everything exported with the body's motions, skins and the head's shapes.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pscommon as pc  # noqa: E402

import bmesh  # noqa: E402
import bpy  # noqa: E402
from mathutils import Matrix, Vector, kdtree  # noqa: E402


def gl_to_bl(p):
    """glTF (x, y up, z forward) to Blender (x, -z, y), the importer's own axis change."""
    return Vector((p[0], -p[2], p[1]))


def main():
    body_p, head_p, join_p, to = pc.opt("--body"), pc.opt("--head"), pc.opt("--join"), pc.opt("--to")
    J = json.load(open(join_p, encoding="utf-8"))
    pc.empty_scene()
    bpy.ops.import_scene.gltf(filepath=body_p)
    arm = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
    if arm is None:
        raise RuntimeError("the body has no skeleton")
    body_meshes = [o for o in bpy.data.objects if o.type == "MESH" and o.find_armature() == arm]
    if not body_meshes:
        raise RuntimeError("the body has no skinned mesh")
    saved = arm.animation_data.action if arm.animation_data else None
    if arm.animation_data:
        arm.animation_data.action = None
    for b in arm.pose.bones:
        b.location, b.rotation_quaternion, b.rotation_euler, b.scale = (0, 0, 0), (1, 0, 0, 0), (0, 0, 0), (1, 1, 1)
    bpy.context.view_layer.update()
    # --- the body cut at the collar (in each mesh's own space)
    zc = float(J["collar_y"])
    cut_faces = 0
    for bo in body_meshes:
        mw = bo.matrix_world
        inv = mw.inverted()
        co = inv @ Vector((0, 0, zc))
        no = (mw.to_3x3().transposed() @ Vector((0, 0, 1))).normalized()     # a normal goes world -> local by M^T
        bm = bmesh.new()
        bm.from_mesh(bo.data)
        n0 = len(bm.faces)
        bmesh.ops.bisect_plane(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces), plane_co=co, plane_no=no,
                               clear_outer=True)
        cut_faces += n0 - len(bm.faces)
        bm.to_mesh(bo.data)
        bm.free()
        bo.data.update()
    # --- the head
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=head_p)
    new = [o for o in bpy.data.objects if o not in before]
    heads = [o for o in new if o.type == "MESH"]
    for o in heads:                                       # world transform into the mesh, parentless
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = mw
    bpy.ops.object.select_all(action="DESELECT")
    for o in heads:
        o.select_set(True)
    bpy.context.view_layer.objects.active = heads[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for o in new:
        if o.type != "MESH" and o.name in bpy.data.objects:
            bpy.data.objects.remove(o, do_unlink=True)
    # --- eye bones under the Head bone
    head_bone = J["head_joint"]
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    hb = eb.get(head_bone)
    if hb is None:
        raise RuntimeError(f"the skeleton has no bone {head_bone}")
    ainv = arm.matrix_world.inverted()
    added = []
    for side in ("L", "R"):
        c = gl_to_bl(J["eye_centres"][side])
        b = eb.new(f"Eye_{side}")
        b.head = ainv @ c
        b.tail = ainv @ (c + Vector((0, -0.02, 0)))      # pointing forward (glTF +Z is Blender -Y)
        b.parent = hb
        b.use_deform = True
        added.append(b.name)
    bpy.ops.object.mode_set(mode="OBJECT")
    # --- weights onto each head mesh by nearest point
    W = J["weights"]
    pts = [gl_to_bl(p) for p in W["points"]]
    kd = kdtree.KDTree(len(pts))
    for i, p in enumerate(pts):
        kd.insert(p, i)
    kd.balance()
    bones = W["bones"]
    unweighted = 0
    far = 0.0
    for o in heads:
        o.vertex_groups.clear()
        eye = o.name.startswith("Eye_L") and "Eye_L" or o.name.startswith("Eye_R") and "Eye_R" or None
        if eye:
            g = o.vertex_groups.new(name=eye)
            g.add([v.index for v in o.data.vertices], 1.0, "REPLACE")
        else:
            groups = {b: o.vertex_groups.new(name=b) for b in bones}
            for v in o.data.vertices:
                _, i, d = kd.find(o.matrix_world @ v.co)
                far = max(far, d)
                row = W["w"][i]
                s = 0.0
                for b, w in zip(bones, row):
                    if w > 1e-4:
                        groups[b].add([v.index], float(w), "REPLACE")
                        s += w
                if s <= 0:
                    unweighted += 1
        o.parent = arm
        o.matrix_parent_inverse = arm.matrix_world.inverted()
        m = o.modifiers.new("Armature", "ARMATURE")
        m.object = arm
    if saved is not None:
        arm.animation_data.action = saved
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(filepath=to, export_format="GLB", export_animations=True, export_animation_mode="ACTIONS",
                              export_skins=True, export_morph=True, export_yup=True,
                              export_draco_mesh_compression_enable=False)
    shape_counts = {o.name: (len(o.data.shape_keys.key_blocks) - 1 if o.data.shape_keys else 0) for o in heads}
    pc.finish({"to": to, "body_meshes": [o.name for o in body_meshes], "body_faces_cut": cut_faces,
               "head_meshes": [o.name for o in heads], "eye_bones": added, "shapes": shape_counts,
               "unweighted_head_vertices": unweighted, "weight_lookup_farthest_m": round(far, 6),
               "actions": len(bpy.data.actions), "bones": len(arm.data.bones)})


pc.guarded(main)
