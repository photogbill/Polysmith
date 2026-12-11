"""mesh.retopo: quads that follow sharp edges, by every remesher that is there, each written as a candidate for Polysmith
to measure and keep the best of (Phase 5, O6).

    blender --background --factory-startup --python retopo.py -- --out <run folder> --in <in.glb> --cands <folder>
            --faces <quads to aim for> [--sharp 30]

Tried in order, each on a fresh copy of the welded surface:
  qremeshify   the QRemeshify add-on (QuadWild Bi-MDF, GPL), when it is installed in Polysmith's Blender
  quadloom     the QuadLoom add-on (GPL), when it is installed in Polysmith's Blender
  quadriflow   Blender's own Quadriflow on the surface as it is (needs a closed, manifold surface; often refused on
               generated meshes)
  voxel_quadriflow   a voxel remesh first (closed and manifold by construction, at a voxel size from the target), then
               Quadriflow
  voxel_decimate     the voxel remesh decimated to the target (triangles; the fallback that always gives something)
Each candidate: cands/<name>.glb (positions and normals only; the texture is baked afterwards) and a row in result.json:
{name, ok, faces, quads_share, seconds, error}.
"""
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pscommon as pc  # noqa: E402

import addon_utils  # noqa: E402
import bmesh  # noqa: E402
import bpy  # noqa: E402


def base_object(src, sharp_deg=30.0):
    pc.empty_scene()
    objs = pc.import_model(src)
    if not objs:
        raise RuntimeError("the file has no mesh")
    for o in list(bpy.context.scene.objects):
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    if len(objs) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for x in list(bpy.context.scene.objects):
        if x is not o:
            bpy.data.objects.remove(x, do_unlink=True)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    diag = max((max(v.co[i] for v in bm.verts) - min(v.co[i] for v in bm.verts)) for i in range(3)) or 1.0
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=diag * 1e-5)
    limit = math.radians(sharp_deg)
    for e in bm.edges:                                   # sharp edges marked, so Quadriflow keeps them
        if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > limit:
            e.smooth = False
    bm.to_mesh(o.data)
    bm.free()
    o.data.materials.clear()
    while o.data.uv_layers:
        o.data.uv_layers.remove(o.data.uv_layers[0])
    o.name = "polysmith_retopo_base"
    return o


def copy_of(o, name):
    c = o.copy()
    c.data = o.data.copy()
    c.name = name
    bpy.context.scene.collection.objects.link(c)
    for x in bpy.context.scene.objects:
        x.select_set(False)
    c.select_set(True)
    bpy.context.view_layer.objects.active = c
    return c


def area(o):
    return sum(p.area for p in o.data.polygons)


def quad_share(o):
    n = len(o.data.polygons)
    return round(sum(1 for p in o.data.polygons if len(p.vertices) == 4) / n, 4) if n else 0.0


def export(o, path):
    for x in bpy.context.scene.objects:
        x.select_set(x is o)
    bpy.context.view_layer.objects.active = o
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True,
                              export_texcoords=False, export_normals=True, export_materials="NONE",
                              export_animations=False, export_skins=False, export_draco_mesh_compression_enable=False)


def remove(o):
    bpy.data.objects.remove(o, do_unlink=True)


def addon_present(words):
    for mod in addon_utils.modules():
        name = mod.__name__.lower()
        if any(w in name for w in words):
            return mod.__name__
    return None


def try_addon(o, faces, words, op_names):
    mod = addon_present(words)
    if not mod:
        raise RuntimeError("not installed in Polysmith's Blender (local\\home\\blender)")
    addon_utils.enable(mod, default_set=False, persistent=False)
    for path in op_names:
        cat, nm = path.split(".")
        fn = getattr(getattr(bpy.ops, cat, None), nm, None)
        if fn is not None and fn.poll():
            fn()
            return mod
    raise RuntimeError(f"{mod} is installed but none of its known operators ran here ({', '.join(op_names)})")


def main():
    src, cands = pc.opt("--in"), pc.opt("--cands")
    faces = int(float(pc.opt("--faces", 6000)))
    sharp = float(pc.opt("--sharp", 30))
    os.makedirs(cands, exist_ok=True)
    base = base_object(src, sharp)
    surf = area(base)
    rows = []

    def attempt(name, fn):
        t0 = time.time()
        c = copy_of(base, name)
        row = {"name": name}
        try:
            how = fn(c)
            if isinstance(how, tuple):                  # the remesher made a new object: it is the candidate
                new, how = how
                remove(c)
                c = new
            if len(c.data.polygons) < 8:
                raise RuntimeError("it left almost nothing")
            row.update(ok=True, faces=len(c.data.polygons), quads_share=quad_share(c), how=how or "")
            export(c, os.path.join(cands, name + ".glb"))
        except Exception as e:  # noqa: BLE001 - one remesher failing never stops the others
            row.update(ok=False, error=f"{type(e).__name__}: {e}"[:400])
        row["seconds"] = round(time.time() - t0, 1)
        remove(c)
        rows.append(row)

    def qr_tidy(o):
        """QRemeshify can leave a few faces collapsed to no area (two corners on one point), which shows as edges with three or more faces. Weld what touches,
        drop faces that repeat another's corners, and loose bits; the scorer still judges what is left."""
        bm = bmesh.new()
        bm.from_mesh(o.data)
        before = sum(1 for e in bm.edges if len(e.link_faces) > 2)
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-6)
        bmesh.ops.dissolve_degenerate(bm, dist=1e-6, edges=bm.edges[:])   # faces collapsed to no area
        def drop_repeats():
            """Faces on the same corners as another face are a flap folded out of the surface (glued back to back):
            every copy goes, or one is left standing on the edge."""
            groups = {}
            for f in bm.faces:
                groups.setdefault(frozenset(f.verts), []).append(f)
            gone = [f for g in groups.values() if len(g) > 1 for f in g]
            if gone:
                bmesh.ops.delete(bm, geom=gone, context="FACES_ONLY")
            return len(gone)
        dup = drop_repeats()
        bad = [e for e in bm.edges if len(e.link_faces) > 2]
        if bad:   # quads split differently on the two sides of a flap: match them as triangles around the bad edges
            bmesh.ops.triangulate(bm, faces=list({f for e in bad for f in e.link_faces}))
            dup += drop_repeats()
        loose = [e for e in bm.edges if not e.link_faces]
        if loose:
            bmesh.ops.delete(bm, geom=loose, context="EDGES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_edges], context="VERTS")
        after = sum(1 for e in bm.edges if len(e.link_faces) > 2)
        bm.to_mesh(o.data)
        bm.free()
        o.data.update()
        return {"multi_face_edges_before": before, "after": after, "flap_faces": dup} if (before or dup) else None

    def qremeshify(c):
        """QRemeshify makes a new object "<name> Remeshed" and reports FINISHED even when it failed; it has no target
        face count, only a scale (bigger quads above 1), so it is run at 1 and once more scaled toward the target."""
        mod = addon_present(["qremeshify"])
        if not mod:
            raise RuntimeError("not installed in Polysmith's Blender (local\\home\\blender): retopo_install.bat")
        addon_utils.enable(mod, default_set=False, persistent=False)
        sc = bpy.context.scene
        p, q = sc.quadwild_props, sc.quadpatches_props
        p.enableRemesh, p.enableSmoothing, p.enableSharp, p.sharpAngle = True, True, True, sharp
        p.symmetryX = p.symmetryY = p.symmetryZ = False
        p.useCache = p.debug = False
        best, scale, tries = None, 1.0, []
        for _ in range(2):
            q.scaleFact = scale
            for x in bpy.context.scene.objects:
                x.select_set(x is c)
            bpy.context.view_layer.objects.active = c
            bpy.context.view_layer.update()
            # in the background there is no window, and the add-on reads ctx.selected_objects: it is handed the object
            # directly (Blender 4.2 and later have temp_override)
            with bpy.context.temp_override(selected_objects=[c], selected_editable_objects=[c], active_object=c,
                                           object=c, view_layer=bpy.context.view_layer, scene=bpy.context.scene,
                                           collection=bpy.context.scene.collection):
                bpy.ops.qremeshify.remesh()
            made = bpy.data.objects.get(c.name + " Remeshed")
            if made is None:
                raise RuntimeError("QRemeshify made nothing (its own report is in blender.log)")
            n = len(made.data.polygons)
            tries.append({"scale": round(scale, 3), "faces": n})
            if best is not None:
                remove(best)
            made.name = c.name + "_qr"
            best = made
            if 0.6 < n / faces < 1.6:
                break
            scale = max(0.05, min(10.0, scale * (n / faces)))     # measured: faces fall about as 1/scale, not 1/scale^2
        best.hide_set(False)
        fixed = qr_tidy(best)
        if fixed:
            tries.append({"tidied": fixed})
        return best, f"QRemeshify (QuadWild Bi-MDF), scale tries {tries}, {faces} faces asked"
    attempt("qremeshify", qremeshify)
    attempt("quadloom", lambda c: try_addon(c, faces, ["quadloom"], ["quadloom.remesh", "object.quadloom_remesh"]))

    def quadriflow(c):
        before = len(c.data.polygons)
        got = bpy.ops.object.quadriflow_remesh(use_mesh_symmetry=False, use_preserve_sharp=True, use_preserve_boundary=True,
                                               preserve_attributes=False, smooth_normals=False, mode="FACES",
                                               target_faces=faces, seed=0)
        if "FINISHED" not in got or (len(c.data.polygons) == before and before > faces * 2):
            raise RuntimeError(f"Quadriflow did not run ({sorted(got)}); it refuses a surface that is not closed and manifold")
        return f"Quadriflow, {faces} faces asked"
    attempt("quadriflow", quadriflow)

    voxel = math.sqrt(max(surf, 1e-9) / (faces * 4.0))

    def voxel_first(c):
        c.data.remesh_voxel_size = voxel
        c.data.use_remesh_preserve_volume = True
        bpy.ops.object.voxel_remesh()

    def voxel_quadriflow(c):
        voxel_first(c)
        return quadriflow(c) + f" after a voxel remesh at {voxel * 1000:.1f} mm"
    attempt("voxel_quadriflow", voxel_quadriflow)

    def voxel_decimate(c):
        voxel_first(c)
        m = c.modifiers.new("decimate", "DECIMATE")
        m.decimate_type = "COLLAPSE"
        m.ratio = min(1.0, (faces * 2.0) / max(len(c.data.polygons) * 2.0, 1))
        bpy.ops.object.modifier_apply(modifier=m.name)
        return f"voxel remesh at {voxel * 1000:.1f} mm, decimated to about {faces * 2} triangles"
    attempt("voxel_decimate", voxel_decimate)
    pc.finish({"candidates": rows, "faces_asked": faces, "sharp_deg": sharp, "surface_m2": round(surf, 6)})


if __name__ == "__main__":
    pc.guarded(main)
