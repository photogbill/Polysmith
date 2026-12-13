# Polysmith, build F block C2: the body's drawn mesh made again by tier, run inside Blender by body.surface route=remesh.
#
#   blender --background --factory-startup --python blender/body_surface.py -- --out <run folder> --job <job.json>
#
# job.json: {"in": the person .glb, "out": the .glb to write, "faces": the tier's triangle budget for the body,
#            "keep_meshes": ["Head", "Eye_L", "Eye_R", "Teeth", "Tongue", "Hair", "HairCards"], "bake_size": 2048,
#            "log": a text file}
#
# The Body mesh (its levels of detail dropped) is copied; the copy is remeshed evenly (Blender's own voxel remesher at
# the size that gives about the budget, then decimated to it), shaded smooth; the full mesh's relief is baked into a
# normal map on the new mesh's own unwrap (Cycles, selected to active, a small cage), its colour carried across the
# same way; the new mesh takes the old one's weights by nearest surface (Data Transfer, then normalised) and its
# materials; the hands and the head, template parts, are never touched (they are other meshes or kept by their
# vertex group). The skeleton and every motion are the file's own. Written with Blender's glTF exporter.
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pscommon as pc  # noqa: E402

import bpy  # noqa: E402

JOB = {}


def log(msg):
    print("body_surface:", msg, flush=True)
    if JOB.get("log"):
        with open(JOB["log"], "a", encoding="utf-8") as f:
            f.write(time.strftime("%H:%M:%S ") + msg + "\n")


def main():
    JOB.update(json.load(open(pc.opt("--job"), encoding="utf-8")))
    run()


def run():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=JOB["in"])
    body = next((o for o in bpy.data.objects if o.type == "MESH" and o.name.split(".")[0] == "Body"), None)
    if body is None:
        raise RuntimeError("no Body mesh")
    for o in list(bpy.data.objects):
        if o.type == "MESH" and "_LOD" in o.name:
            bpy.data.objects.remove(o, do_unlink=True)
    arm = body.find_armature()
    src_faces = len(body.data.polygons)
    budget = int(JOB.get("faces") or 30000)
    log(f"Body has {src_faces} faces; the tier's budget {budget}")

    # build R, R3.4: the hands (template parts, any material named Hands*) are kept out of the remesh whole and joined
    # back after it: a voxel remesh would melt the fingers together
    hands_obj = None
    hand_slots = [i for i, m in enumerate(body.data.materials) if m is not None and m.name.startswith("Hands")]
    if hand_slots:
        bpy.ops.object.select_all(action="DESELECT")
        body.select_set(True)
        bpy.context.view_layer.objects.active = body
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="DESELECT")
        bpy.ops.object.mode_set(mode="OBJECT")
        n_sel = 0
        for p in body.data.polygons:
            p.select = p.material_index in hand_slots
            n_sel += int(p.select)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.duplicate()
        bpy.ops.mesh.separate(type="SELECTED")
        bpy.ops.object.mode_set(mode="OBJECT")
        hands_obj = next((o for o in bpy.context.selected_objects if o is not body), None)
        if hands_obj is not None:
            hands_obj.name = "PolysmithHandsKept"
        log(f"the hands kept out of the remesh: {n_sel} faces (materials {[body.data.materials[i].name for i in hand_slots]})")
        # the copy to remesh leaves the hands out
    # the copy to remesh, at rest
    new = body.copy()
    new.data = body.data.copy()
    new.name = "Body_surface"
    bpy.context.collection.objects.link(new)
    for m in list(new.modifiers):
        new.modifiers.remove(m)
    new.vertex_groups.clear()
    if hand_slots:
        import bmesh
        bm = bmesh.new()
        bm.from_mesh(new.data)
        gone = [f for f in bm.faces if f.material_index in hand_slots]
        bmesh.ops.delete(bm, geom=gone, context="FACES")
        bm.to_mesh(new.data)
        bm.free()
    dims = max(new.dimensions)
    area = sum(p.area for p in new.data.polygons)
    voxel = max((area / (budget * 0.5)) ** 0.5, dims / 2000.0)
    # build R, R3.4: the voxel size found by trying (the area is in the object's own units, and a thin shell remeshes
    # to fewer faces than its area says): halved while the result is under 60% of the budget, at most four times
    keep_data = new.data.copy()
    for attempt in range(5):
        new.data = keep_data.copy()
        rm = new.modifiers.new("remesh", "REMESH")
        rm.mode = "VOXEL"
        rm.voxel_size = voxel
        rm.use_smooth_shade = True
        bpy.context.view_layer.objects.active = new
        bpy.ops.object.modifier_apply(modifier="remesh")
        got = len(new.data.polygons) * 2
        log(f"remesh try {attempt + 1}: voxel {voxel:.5f} (object units) -> {got} triangles (budget {budget})")
        if got >= 0.6 * budget or attempt == 4:
            break
        voxel *= 0.7
    if len(new.data.polygons) * 2 > budget:
        dec = new.modifiers.new("dec", "DECIMATE")
        dec.ratio = min(1.0, budget / max(len(new.data.polygons) * 2, 1))
        bpy.ops.object.modifier_apply(modifier="dec")
    bpy.ops.object.shade_smooth()
    # build R: the faces turned to face out (a voxel remesh of a layered shell can come out inside out, and the engine
    # then draws only the far side: the run of 2026-12-12 drew the body as scattered fragments)
    bpy.ops.object.select_all(action="DESELECT")
    new.select_set(True)
    bpy.context.view_layer.objects.active = new
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    log(f"remeshed: {len(new.data.polygons)} faces (voxel {voxel:.4f}); faces turned to face out")

    # its own unwrap, then the full mesh's relief and colour baked onto it
    bpy.ops.object.select_all(action="DESELECT")
    new.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.004)
    bpy.ops.object.mode_set(mode="OBJECT")
    size = int(JOB.get("bake_size") or 2048)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 4
    scene.cycles.device = "CPU"
    mat = bpy.data.materials.new("Body_surface")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    results = {}
    for kind in ("NORMAL", "DIFFUSE"):
        img = bpy.data.images.new(f"body_{kind.lower()}", size, size, alpha=False)
        if kind == "NORMAL":
            img.colorspace_settings.name = "Non-Color"
        node = nt.nodes.new("ShaderNodeTexImage")
        node.image = img
        nt.nodes.active = node
        new.data.materials.clear()
        new.data.materials.append(mat)
        bpy.ops.object.select_all(action="DESELECT")
        body.select_set(True)
        new.select_set(True)
        bpy.context.view_layer.objects.active = new
        kw = {"type": kind, "use_selected_to_active": True, "cage_extrusion": voxel * 1.5, "margin": 8}
        if kind == "DIFFUSE":
            scene.render.bake.use_pass_direct = False
            scene.render.bake.use_pass_indirect = False
            scene.render.bake.use_pass_color = True
        bpy.ops.object.bake(**kw)
        results[kind] = node
        px = list(img.pixels[:4 * 4096])
        log(f"baked {kind.lower()} at {size}; first texels' mean {sum(px) / max(len(px), 1):.3f}")
    links = nt.links
    links.new(results["DIFFUSE"].outputs["Color"], bsdf.inputs["Base Color"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    links.new(results["NORMAL"].outputs["Color"], nm.inputs["Color"])
    links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    # weights by nearest surface from the old body, then the old body goes
    for vg in body.vertex_groups:
        new.vertex_groups.new(name=vg.name)
    dt = new.modifiers.new("weights", "DATA_TRANSFER")
    dt.object = body
    dt.use_vert_data = True
    dt.data_types_verts = {"VGROUP_WEIGHTS"}
    dt.vert_mapping = "POLYINTERP_NEAREST"
    bpy.context.view_layer.objects.active = new
    bpy.ops.object.datalayout_transfer(modifier="weights")
    bpy.ops.object.modifier_apply(modifier="weights")
    bpy.ops.object.vertex_group_normalize_all(lock_active=False)
    if arm is not None:
        am = new.modifiers.new("Armature", "ARMATURE")
        am.object = arm
        new.parent = arm
    if hands_obj is not None:
        # the kept hands joined back, with their own weights, material and UVs
        for m in hands_obj.data.materials:
            if m is not None and m.name not in [x.name for x in new.data.materials if x is not None]:
                new.data.materials.append(m)
        for vg in hands_obj.vertex_groups:
            if vg.name not in new.vertex_groups:
                new.vertex_groups.new(name=vg.name)
        for mm in list(hands_obj.modifiers):
            hands_obj.modifiers.remove(mm)
        bpy.ops.object.select_all(action="DESELECT")
        hands_obj.select_set(True)
        new.select_set(True)
        bpy.context.view_layer.objects.active = new
        bpy.ops.object.join()
        log("the hands joined back")
    bpy.data.objects.remove(body, do_unlink=True)
    # build R, R3.4: the names the file's readers look for. Blender suffixes a name already taken (.001 ...); the run
    # failed with "no Body mesh in the file" (the exporter wrote Body.006). Every other mesh is given back its own name
    # too (Head.005 -> Head), each freed first from whatever holds it.
    for o in list(bpy.data.objects):
        if o is not new and o.name.split(".")[0] == "Body":          # any kind: an empty, the armature, one not in the scene
            log(f"the name Body was held by {o.name} ({o.type}); renamed")
            o.name = "PolysmithOld_" + o.name
    for me in list(bpy.data.meshes):
        if me is not new.data and me.name.split(".")[0] == "Body":
            me.name = "PolysmithOld_" + me.name
    new.name = "Body"
    new.data.name = "Body"
    for o in list(bpy.data.objects):
        if o.type == "MESH" and "." in o.name and o is not new:
            want = o.name.split(".")[0]
            holder = bpy.data.objects.get(want)
            if holder is not None and (holder.type != "MESH" or not holder.users_scene):
                log(f"the name {want} was held by {holder.name} ({holder.type}); renamed")
                holder.name = "PolysmithOld_" + holder.name
                holder = None
            if holder is None:
                o.name = want
            if o.data is not None and "." in o.data.name and bpy.data.meshes.get(want) is None:
                o.data.name = want
    log("names written: " + ", ".join(sorted(f"{o.name} ({o.type})" for o in bpy.data.objects)))
    if new.name != "Body":
        raise RuntimeError(f"the remeshed body could not be named Body (it is {new.name})")
    bpy.ops.export_scene.gltf(filepath=JOB["out"], export_format="GLB", export_animations=True, export_skins=True,
                              export_morph=True, export_yup=True)
    log(f"written {JOB['out']}")
    pc.finish({"faces_before": src_faces, "faces_after": len(new.data.polygons), "voxel": voxel, "out": JOB["out"]})


pc.guarded(main)
