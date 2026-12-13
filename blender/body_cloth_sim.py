"""body.bake_sim, Blender's part: a garment simulated as cloth over one motion, every frame's positions written out.

    blender --background --factory-startup --python body_cloth_sim.py -- --out <run folder>
            --person <person.glb> --region <region.json> --clip <motion name> --to <frames.npz>
            [--fps 30] [--quality 8] [--pressure 0] [--mass 0.3] [--stiffness 12] [--seconds_lead 0.5]

region.json (written by Polysmith, polysmith/body/bake_sim.py), in glTF space (metres, Y up):
  points      every garment vertex's rest position (a .glb splits vertices at seams; positions are matched, not order)
  pinned      for each point, 1 where the garment is held by the body (its waistband or collar: the band where it meets
              what is not simulated), else 0; the pinned points follow the skeleton exactly
  body_mesh   the name of the skinned mesh the garment is part of (Body)

What it does, in order: the person imported at rest with its motions; the garment's faces copied out of the body into an
object of their own, skinned like the body (an Armature modifier on the same skeleton), with a pin group; a Cloth
modifier after the Armature one (the pinned points follow the bones, the rest is free); the rest of the body as a
collision object; the motion played from `seconds_lead` before its start (the cloth settles in the first frame's pose)
to its end, baked; each frame's evaluated garment written out (glTF space). The person file is never changed.
Result: frames.npz {"rest": (n,3), "frames": (f,n,3), "times": (f,), "index": (n,) the garment point each vertex is}.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pscommon as pc  # noqa: E402

import bmesh  # noqa: E402
import bpy  # noqa: E402
from mathutils import Vector, kdtree  # noqa: E402


def gl_to_bl(p):
    return Vector((p[0], -p[2], p[1]))


def bl_to_gl(v):
    return (v[0], v[2], -v[1])


def main():
    import numpy as np
    person, region_p, clip, to = pc.opt("--person"), pc.opt("--region"), pc.opt("--clip"), pc.opt("--to")
    fps = int(pc.opt("--fps", "30"))
    quality = int(pc.opt("--quality", "8"))
    lead = float(pc.opt("--seconds_lead", "0.5"))
    R = json.load(open(region_p, encoding="utf-8"))
    pc.empty_scene()
    bpy.ops.import_scene.gltf(filepath=person)
    arm = next((o for o in bpy.context.scene.objects if o.type == "ARMATURE"), None)
    if arm is None:
        raise RuntimeError("the person has no skeleton")
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    act = bpy.data.actions.get(clip)
    if act is None:
        cand = [a for a in bpy.data.actions if a.name.startswith(clip)]
        act = cand[0] if cand else None
    if act is None:
        raise RuntimeError(f"no motion {clip!r} in the person (motions: {', '.join(a.name for a in bpy.data.actions)[:400]})")
    arm.animation_data_create()
    arm.animation_data.action = act
    f0, f1 = act.frame_range
    scene = bpy.context.scene
    scene.render.fps = fps
    lead_f = int(round(lead * fps))
    scene.frame_start = int(f0) - lead_f
    scene.frame_end = int(f1)
    # the garment: the body's faces whose corners all match a garment point
    pts = [gl_to_bl(p) for p in R["points"]]
    kd = kdtree.KDTree(len(pts))
    for i, p in enumerate(pts):
        kd.insert(p, i)
    kd.balance()
    # the garment's points are matched by position in whichever mesh holds them (part of the body, or its own mesh)
    best = None
    for o in meshes:
        m_ = {}
        for v in o.data.vertices:
            co, idx, dist = kd.find(o.matrix_world @ v.co)
            if dist < 1e-4:
                m_[v.index] = idx
        if best is None or len(m_) > len(best[1]):
            best = (o, m_)
    body, vmatch = best
    mw = body.matrix_world
    bm = bmesh.new()
    bm.from_mesh(body.data)
    keep_faces = [f for f in bm.faces if all(v.index in vmatch for v in f.verts)]
    if not keep_faces:
        raise RuntimeError("no face of the body matches the garment's points")
    gar = bmesh.new()
    vmap = {}
    for f in keep_faces:
        vs = []
        for v in f.verts:
            if v.index not in vmap:
                vmap[v.index] = gar.verts.new(v.co)
            vs.append(vmap[v.index])
        try:
            gar.faces.new(vs)
        except ValueError:
            pass
    bmesh.ops.remove_doubles(gar, verts=gar.verts, dist=1e-6)
    me = bpy.data.meshes.new("Garment")
    gar.to_mesh(me)
    ob = bpy.data.objects.new("Garment", me)
    scene.collection.objects.link(ob)
    ob.parent = body.parent
    ob.matrix_parent_inverse = body.matrix_parent_inverse.copy()
    ob.matrix_basis = body.matrix_basis.copy()
    # skin it like the body: every vertex group of the body, by nearest body vertex
    bkd = kdtree.KDTree(len(body.data.vertices))
    for v in body.data.vertices:
        bkd.insert(v.co, v.index)
    bkd.balance()
    for g in body.vertex_groups:
        ob.vertex_groups.new(name=g.name)
    pin = ob.vertex_groups.new(name="polysmith_pin")
    for v in me.vertices:
        _, bi, _ = bkd.find(v.co)
        for ge in body.data.vertices[bi].groups:
            ob.vertex_groups[body.vertex_groups[ge.group].name].add([v.index], ge.weight, "REPLACE")
        _, gi, d = kd.find(mw @ v.co)
        if d < 1e-3 and R["pinned"][gi]:
            pin.add([v.index], 1.0, "REPLACE")
    am = ob.modifiers.new("Armature", "ARMATURE")
    am.object = arm
    cl = ob.modifiers.new("Cloth", "CLOTH")
    cs = cl.settings
    cs.quality = quality
    cs.mass = float(pc.opt("--mass", "0.3"))
    cs.tension_stiffness = cs.compression_stiffness = float(pc.opt("--stiffness", "12"))
    cs.shear_stiffness = float(pc.opt("--stiffness", "12"))
    cs.bending_stiffness = 0.5
    cs.vertex_group_mass = "polysmith_pin"
    cl.collision_settings.use_self_collision = True
    cl.collision_settings.distance_min = 0.004
    cl.point_cache.frame_start = scene.frame_start
    cl.point_cache.frame_end = scene.frame_end
    # what collides: every other mesh, and the source mesh without the garment's own faces (a copy, its faces gone),
    # so the simulated garment never fights the copy of itself it was taken from
    body.hide_render = True
    col = body.copy()
    col.data = body.data.copy()
    col.name = "polysmith_collider"
    scene.collection.objects.link(col)
    cbm = bmesh.new()
    cbm.from_mesh(col.data)
    cbm.verts.ensure_lookup_table()
    gone = [f for f in cbm.faces if all(v.index in vmatch for v in f.verts)]
    bmesh.ops.delete(cbm, geom=gone, context="FACES_ONLY")
    cbm.to_mesh(col.data)
    cbm.free()
    for o in [col] + [o for o in meshes if o is not body]:
        if len(o.data.polygons):
            o.modifiers.new("Collision", "COLLISION")
            o.collision.thickness_outer = 0.004
    # bake by stepping (the cache fills as frames are evaluated in order); the lead frames hold the motion's first
    # pose (an action holds its first key before its start), so the cloth settles in it
    dg = bpy.context.evaluated_depsgraph_get()
    idx_of = []
    for v in me.vertices:
        _, gi, _ = kd.find(mw @ v.co)
        idx_of.append(gi)
    frames, times = [], []
    rest = None
    for f in range(scene.frame_start, scene.frame_end + 1):
        scene.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        ev = ob.evaluated_get(dg)
        m2 = ev.to_mesh()
        co = [bl_to_gl(ob.matrix_world @ v.co) for v in m2.vertices]
        ev.to_mesh_clear()
        if f >= f0:
            frames.append(co)
            times.append((f - f0) / fps)
        if rest is None:
            rest = [bl_to_gl(mw @ v.co) for v in me.vertices]
    np.savez(to, rest=np.asarray(rest), frames=np.asarray(frames), times=np.asarray(times), index=np.asarray(idx_of))
    pc.finish({"to": to, "vertices": len(me.vertices), "faces": len(me.polygons), "frames": len(frames),
               "pinned": int(sum(1 for v in me.vertices if any(g.group == pin.index for g in v.groups))),
               "clip": act.name, "fps": fps, "quality": quality, "lead_frames": lead_f})


if __name__ == "__main__":
    pc.guarded(main)
