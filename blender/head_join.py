"""head.join and body.weights_transfer, Blender's part: the head on its rigged body, the body's own mesh, skeleton and
motions kept (RPG_Forge's keep_surface_after_rig lesson: never trust a rigger's mesh; here no rigger runs at all, the
body is already rigged). The head stays its own meshes (Head, Eye_L, Eye_R, Teeth, Tongue) with their shapes.

    blender --background --factory-startup --python head_join.py -- --out <run folder>
            --body <rigged body.glb> --head <head_placed.glb> --join <join.json> --to <out.glb>

join.json (written by Polysmith's numpy step, polysmith/head/join.py) carries, in glTF space (metres, Y up):
  collar_y      without body_drop, the body is cut flat there (everything above it goes; the head's neck reaches below)
  body_drop     {"centroids": [[x, y, z], ...]}: the body faces to take off, by where their middles lie (the body's own
                neck and head and the hair round them, above a cut just over the shoulder joints; its hair over its front)
  yoke          {"V", "F", "uv", "uv_face_centroid", "bones", "w"}: a sloped collar from inside the head's neck down
                over the shoulders' cut edge; joined into the body's mesh with the body's own material, every vertex at
                one point of its texture (the clothes' colour, so the same light), weighted by bone
  head_joint    the body's Head bone, parent of the two new eye bones
  eye_centres   {"L": xyz, "R": xyz}: Eye_L and Eye_R bones there, pointing forward
  weights       {"bones": [...], "points": [[x, y, z], ...], "w": [[...], ...]}: every head vertex position and its
                weights by bone; each mesh vertex takes the nearest point's weights (a .glb splits vertices at UV seams,
                so the order cannot be relied on; positions can)

In order: the body at rest; the body's faces taken off (or, without body_drop, the mesh cut at the collar: bisect, the
part above removed); the yoke made and joined into the body's mesh; the head imported; two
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


def make_yoke(Y, body, arm) -> bool:
    """The yoke as a mesh joined into the body: its material the body's own (the face whose middle is uv_face_centroid),
    every vertex at that face's one texture point, its weights by bone name."""
    mw = body.matrix_world
    inv = mw.inverted()
    target = gl_to_bl(Y["uv_face_centroid"])
    best, bd = None, 1e9
    for f in body.data.polygons:
        d = ((mw @ f.center) - target).length
        if d < bd:
            best, bd = f, d
    mat_index = best.material_index if best is not None else 0
    me = bpy.data.meshes.new("PolysmithYoke")
    me.from_pydata([tuple(inv @ gl_to_bl(p)) for p in Y["V"]], [], [tuple(f) for f in Y["F"]])
    me.update()
    for m in body.data.materials:
        me.materials.append(m)
    uvl = me.uv_layers.new(name=body.data.uv_layers[0].name if body.data.uv_layers else "UVMap")
    u, v = float(Y["uv"][0]), 1.0 - float(Y["uv"][1])          # glTF's v runs down, Blender's up
    for lp in uvl.data:
        lp.uv = (u, v)
    for p in me.polygons:
        p.material_index = mat_index
        p.use_smooth = True
    ob = bpy.data.objects.new("PolysmithYoke", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.matrix_world = mw.copy()
    groups = {b: ob.vertex_groups.new(name=b) for b in Y["bones"]}
    for i, row in enumerate(Y["w"]):
        for b, w in zip(Y["bones"], row):
            if w > 1e-4:
                groups[b].add([i], float(w), "REPLACE")
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    body.select_set(True)
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.join()
    return True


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
    # --- the body's faces taken off by where they lie (the shoulders' cut), else cut flat at the collar
    zc = float(J["collar_y"])
    cut_faces = 0
    drop = (J.get("body_drop") or {}).get("centroids")
    if drop:
        kd_d = kdtree.KDTree(len(drop))
        for i, p in enumerate(drop):
            kd_d.insert(gl_to_bl(p), i)
        kd_d.balance()
        found = []
        for bo in body_meshes:
            mw = bo.matrix_world
            bm = bmesh.new()
            bm.from_mesh(bo.data)
            gone = []
            for f in bm.faces:
                _, _, dd = kd_d.find(mw @ f.calc_center_median())
                if dd is not None and dd < 2e-4:
                    gone.append(f.index)
            found.append((bo, bm, gone))
        if sum(len(g) for _, _, g in found) < 0.5 * len(drop):     # the two sides disagree on where the faces are
            print(f"head_join: only {sum(len(g) for _, _, g in found)} of {len(drop)} faces found by place; the body is "
                  f"cut flat at the collar instead and no yoke is made")
            for _, bm, _ in found:
                bm.free()
            drop = None
        else:
            for bo, bm, gone in found:
                bm.faces.ensure_lookup_table()
                bmesh.ops.delete(bm, geom=[bm.faces[i] for i in gone], context="FACES")
                loose = [v for v in bm.verts if not v.link_faces]
                bmesh.ops.delete(bm, geom=loose, context="VERTS")
                cut_faces += len(gone)
                bm.to_mesh(bo.data)
                bm.free()
                bo.data.update()
    yoke_made = False
    if drop and J.get("yoke"):
        yoke_made = make_yoke(J["yoke"], body_meshes[0], arm)
    for bo in ([] if drop else body_meshes):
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
               "body_cut": "by face, at the shoulders" if drop else "flat at the collar", "yoke": yoke_made,
               "body_faces_dropped_requested": len((J.get("body_drop") or {}).get("centroids") or []),
               "head_meshes": [o.name for o in heads], "eye_bones": added, "shapes": shape_counts,
               "unweighted_head_vertices": unweighted, "weight_lookup_farthest_m": round(far, 6),
               "actions": len(bpy.data.actions), "bones": len(arm.data.bones)})


pc.guarded(main)
