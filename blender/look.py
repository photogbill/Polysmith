"""polysmith_look's pictures: one model, many shots, in Blender's Workbench (quick, no ray tracing).

    blender --background --factory-startup --python look.py -- --out <run folder> --spec <spec.json>

spec.json: {"model": "<model.glb>", "shots": [{"file": "<png>", "camera": <cameras.to_blender()>, "shading": "clay",
            "bone": ""}], "pose": "rest"}

Shadings: textured (its colour texture, studio light), clay (one grey, studio light), wire (dark wire over clay),
normals (the surface's facing as colour: x red, y green, z blue in glTF space; flat, no light), weights (a bone's skin
weights, blue 0 to red 1; needs a skeleton). Pictures are RGBA: the background is clear, so the outline is exact.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pscommon as pc  # noqa: E402

import bpy  # noqa: E402

CLAY = (0.72, 0.72, 0.70)
WIRE = (0.06, 0.07, 0.09)


def set_engine(scene, size):
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = scene.render.resolution_y = int(size)
    scene.render.resolution_percentage = 100
    scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1.0
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    try:
        scene.display.render_aa = "8"
    except Exception:  # noqa: BLE001
        pass


def textured_nodes(meshes):
    """Workbench's texture mode shows each material's active image node: make it the one feeding the base colour."""
    for o in meshes:
        for slot in o.material_slots:
            m = slot.material
            if not m or not m.use_nodes:
                continue
            nt = m.node_tree
            for n in nt.nodes:
                if n.type == "BSDF_PRINCIPLED":
                    inp = n.inputs.get("Base Color")
                    if inp and inp.is_linked:
                        src = inp.links[0].from_node
                        seen = 0
                        while src.type != "TEX_IMAGE" and seen < 6 and src.inputs:
                            nxt = [i for i in src.inputs if i.is_linked]
                            if not nxt:
                                break
                            src = nxt[0].links[0].from_node
                            seen += 1
                        if src.type == "TEX_IMAGE":
                            nt.nodes.active = src


def colour_attribute(o, name, colours_per_corner):
    me = o.data
    a = me.color_attributes.get(name) or me.color_attributes.new(name=name, type="FLOAT_COLOR", domain="CORNER")
    a.data.foreach_set("color", colours_per_corner)
    try:
        me.color_attributes.active_color = a
    except Exception:  # noqa: BLE001
        pass
    try:
        idx = list(me.color_attributes).index(a)
        me.color_attributes.render_color_index = idx
        me.color_attributes.active_color_index = idx
    except Exception:  # noqa: BLE001
        pass


def normal_colours(meshes):
    for o in meshes:
        me = o.data
        nm = o.matrix_world.to_3x3().inverted().transposed()
        cols = []
        for poly in me.polygons:
            n = (nm @ poly.normal).normalized()
            g = (n.x, n.z, -n.y)                      # Blender (Z up) to glTF (Y up)
            c = (g[0] * 0.5 + 0.5, g[1] * 0.5 + 0.5, g[2] * 0.5 + 0.5, 1.0)
            cols.extend(c * poly.loop_total)
        colour_attribute(o, "ps_normals", cols)


def heat(w):
    w = max(0.0, min(1.0, w))
    return (w, 1.0 - abs(w - 0.5) * 2, 1.0 - w, 1.0) if w > 0 else (0.05, 0.05, 0.25, 1.0)


def weight_colours(meshes, bone):
    found = False
    for o in meshes:
        g = o.vertex_groups.get(bone)
        me = o.data
        per_vert = [0.0] * len(me.vertices)
        if g is not None:
            found = True
            for v in me.vertices:
                for ge in v.groups:
                    if ge.group == g.index:
                        per_vert[v.index] = ge.weight
        cols = []
        for loop in me.loops:
            cols.extend(heat(per_vert[loop.vertex_index]))
        colour_attribute(o, "ps_weights", cols)
    return found


def _vertex_colour_type(sh):
    """The viewport shading's vertex-colour mode: named ATTRIBUTE from Blender 3.2, and VERTEX again in 5.x."""
    for name in ("ATTRIBUTE", "VERTEX"):
        try:
            sh.color_type = name
            return
        except TypeError:
            continue


def main():
    spec = json.load(open(pc.opt("--spec"), encoding="utf-8"))
    pc.empty_scene()
    meshes = pc.import_model(spec["model"])
    if not meshes:
        raise RuntimeError("the model has no mesh")
    scene = bpy.context.scene
    arms = [o for o in scene.objects if o.type == "ARMATURE"]
    for a in arms:
        a.data.pose_position = "REST"
    bpy.context.view_layer.update()
    wires = []
    done = []
    for shot in spec["shots"]:
        shading = shot.get("shading", "clay")
        cam = pc.camera_from(shot["camera"], "ps_cam")
        scene.camera = cam
        set_engine(scene, shot["camera"]["size"])
        sh = scene.display.shading
        sh.light = "STUDIO"
        sh.show_cavity = False
        sh.show_object_outline = False
        sh.show_shadows = False
        scene.view_settings.view_transform = "Standard"
        for w in wires:
            w.hide_render = True
        if shading == "textured":
            textured_nodes(meshes)
            sh.color_type = "TEXTURE"
            scene.view_settings.view_transform = "Standard"
        elif shading == "clay":
            sh.color_type = "SINGLE"
            sh.single_color = CLAY
            sh.show_cavity = True
        elif shading == "wire":
            if not wires:
                px = float(shot["camera"].get("ortho_scale") or 1.0) / float(shot["camera"]["size"])
                for o in meshes:
                    w = o.copy()
                    w.data = o.data.copy()
                    scene.collection.objects.link(w)
                    mod = w.modifiers.new("ps_wire", "WIREFRAME")
                    mod.thickness = px * 1.1
                    mod.use_replace = True
                    mod.use_even_offset = True
                    mod.use_relative_offset = False
                    w.color = (*WIRE, 1.0)
                    wires.append(w)
            for w in wires:
                w.hide_render = False
            for o in meshes:
                o.color = (*CLAY, 1.0)
            sh.color_type = "OBJECT"
        elif shading == "normals":
            normal_colours(meshes)
            _vertex_colour_type(sh)
            sh.light = "FLAT"
        elif shading == "weights":
            bone = shot.get("bone") or ""
            if not arms:
                raise RuntimeError("this model has no skeleton, so it has no weights to show")
            if not weight_colours(meshes, bone):
                names = sorted({g.name for o in meshes for g in o.vertex_groups})
                raise RuntimeError(f"no bone {bone!r} weights; the bones with weights are: {', '.join(names[:80])}")
            _vertex_colour_type(sh)
            sh.light = "FLAT"
        else:
            raise RuntimeError(f"no shading {shading!r}")
        scene.render.filepath = shot["file"]
        bpy.ops.render.render(write_still=True)
        done.append(shot["file"])
        bpy.data.objects.remove(cam, do_unlink=True)
    pc.finish({"pictures": done, "meshes": len(meshes), "skeleton": bool(arms)})


pc.guarded(main)
