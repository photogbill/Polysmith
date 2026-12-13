"""Build 3c, C4 (a): the strips' shared tiles rendered from real hair. Each shared tile's own strands (hair.cards'
tile_strands.npz: across, along and out of the strip) are the guides; round each guide CHILDREN hairs are grown, spread
across at the root and drawn into its clump toward the tip, with frizz and a slight wave, ending at different lengths;
rendered by Cycles as hair (the Principled Hair BSDF on a grey of known level, so the light and shade can be laid over
the hair's own colour), lit from the front and above, orthographic, transparent film, denoised. All tiles in one
render, laid out as the atlas is. Run by Polysmith (hair.tiles source blender):

    blender --background --factory-startup --python hair_tiles.py -- --out <run folder> --strands <tile_strands.npz>
        --size W,H --to <tiles_blender.png> [--scale 2] [--samples 48] [--seed 7]

The result is an RGBA picture the atlas's size: RGB the rendered hair's light, A its cover; the cap's slot left empty.
"""
import os
import sys
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import numpy as np  # noqa: E402

import pscommon as pc  # noqa: E402

GREY = 0.5
POINTS = 24
CLUMPS = 14
CLUMP_PULL = 0.55        # how far toward its clump's middle a strand is drawn at its tip
FRIZZ = 0.006            # of the tile's height, growing toward the tip
WAVE = 0.0025            # a slight wave, of the tile's height
RADIUS_PX = (0.55, 0.25)  # root, tip, in atlas pixels


CHILDREN = 30
SPREAD = 0.07           # a child's distance from its guide at the root, in tile widths (normal spread)


CURL = None              # build R, R4.4: (radius in tile widths, turns along the tile) when the strips are curls


def grow(G, tw, th, rng):
    """Children round each guide G (n, k, 3: u, v, z): (strands, POINTS, 3) in tile pixels (x, y, depth)."""
    out = []
    t = np.linspace(0, 1, POINTS)
    for g in G:
        k = len(g)
        s_ = np.linspace(0, 1, k)
        u = np.interp(t, s_, g[:, 0])
        v = np.interp(t, s_, g[:, 1])
        z = np.interp(t, s_, g[:, 2])
        for c in range(CHILDREN + 1):
            if c == 0:
                du, cut, fr = 0.0, 1.0, 0.0
            else:
                du, cut, fr = rng.normal(0, SPREAD), rng.uniform(0.7, 1.0), 1.0
            pull = CLUMP_PULL * t ** 0.8
            uu = u + du * (1 - pull)
            walk = np.cumsum(rng.normal(0, 1, POINTS)) / np.sqrt(POINTS) * FRIZZ * fr * t
            wave = np.sin(rng.random() * 6.28 + t * 6.28 * (1.5 + rng.random())) * WAVE * fr
            x = (uu + (walk + wave) * th / tw) * tw
            y = v * cut * th
            d = (z + rng.normal(0, 0.15)) * tw
            if CURL is not None:
                # a coil round the child's own path: its radius and turns drawn per child, growing from the root
                cr = CURL[0] * rng.uniform(0.7, 1.3) * tw * np.clip(t * 6, 0, 1)
                ph = rng.random() * 6.283 + (1 if rng.random() < 0.5 else -1) * t * 6.283 * CURL[1] * rng.uniform(0.85, 1.15)
                x = x + cr * np.cos(ph)
                d = d + cr * np.sin(ph)
            keep = (uu > 0.0) & (uu < 1.0)
            if keep.sum() < 4:
                continue
            P = np.c_[x, y, d]
            if not keep.all():                     # a child that leaves the strip's side ends where it leaves
                first_out = np.argmin(keep) if not keep[0] else 0
                if first_out < 4:
                    continue
                P[first_out:] = P[first_out - 1]
            out.append(P)
    return np.asarray(out)


def main():
    out = pc.out_dir()
    scale = float(pc.opt("--scale", "2"))
    samples = int(pc.opt("--samples", "48"))
    rng = np.random.default_rng(int(pc.opt("--seed", "7")))
    global CURL, POINTS, CHILDREN
    if pc.opt("--children", ""):
        CHILDREN = int(pc.opt("--children"))
    if pc.opt("--curl", ""):
        CURL = tuple(float(x) for x in pc.opt("--curl").split(","))
        POINTS = max(POINTS, int(CURL[1] * 8))       # enough points per turn for a coil (12 a turn ran past 40 minutes)
    W, H = (int(x) for x in pc.opt("--size").split(","))
    z = np.load(pc.opt("--strands"))
    tw, th = (int(x) for x in z["tile"])
    pc.empty_scene()
    allpts, counts, radii = [], [], []
    tiles = 0
    for sl in np.unique(z["slot"]):
        m = z["slot"] == sl
        x0, y0 = z["xy"][m][0]
        st = grow(z["points"][m], tw, th, rng)
        if not len(st):
            continue
        tiles += 1
        P = np.zeros_like(st)
        P[..., 0] = x0 + st[..., 0]
        P[..., 1] = -(y0 + st[..., 1])           # image rows down, Blender's Y up: the atlas lies in the XY plane
        P[..., 2] = st[..., 2]
        allpts.append(P.reshape(-1, 3))
        counts += [POINTS] * len(st)
        radii.append(np.tile(np.linspace(RADIUS_PX[0], RADIUS_PX[1], POINTS), len(st)))
    pts = np.concatenate(allpts).astype(np.float32)
    hc = bpy.data.hair_curves.new("Tiles")
    hc.add_curves(counts)
    hc.attributes["position"].data.foreach_set("vector", pts.ravel())
    rad = hc.attributes.get("radius") or hc.attributes.new("radius", "FLOAT", "POINT")
    rad.data.foreach_set("value", np.concatenate(radii).astype(np.float32))
    ob = bpy.data.objects.new("Tiles", hc)
    bpy.context.scene.collection.objects.link(ob)
    mat = bpy.data.materials.new("hair")
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    hb = nt.nodes.new("ShaderNodeBsdfHairPrincipled")
    try:
        hb.parametrization = "COLOR"
    except Exception:  # noqa: BLE001
        pass
    if "Color" in hb.inputs:
        hb.inputs["Color"].default_value = (GREY, GREY, GREY, 1)
    if "Roughness" in hb.inputs:
        hb.inputs["Roughness"].default_value = 0.35
    mo = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(hb.outputs[0], mo.inputs["Surface"])
    hc.materials.append(mat)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = samples
    sc.cycles.device = "CPU"
    try:
        sc.cycles.use_denoising = True
        sc.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:  # noqa: BLE001
        pass
    sc.render.film_transparent = True
    sc.render.resolution_x, sc.render.resolution_y = int(W * scale), int(H * scale)
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.view_settings.view_transform = "Standard"
    cam = bpy.data.cameras.new("cam")
    cam.type = "ORTHO"
    cam.ortho_scale = float(max(W, H))
    co = bpy.data.objects.new("cam", cam)
    co.location = (W / 2, -H / 2, float(tw) * 10)
    cam.clip_end = float(tw) * 40
    sc.collection.objects.link(co)
    sc.camera = co
    sun = bpy.data.lights.new("key", "SUN")
    sun.energy = 3.0
    so = bpy.data.objects.new("key", sun)
    so.rotation_euler = (-0.6, 0.25, 0.0)                     # from the front and above (the root end)
    sc.collection.objects.link(so)
    fill = bpy.data.lights.new("fill", "SUN")
    fill.energy = 0.8
    fo = bpy.data.objects.new("fill", fill)
    fo.rotation_euler = (0.5, -0.4, 0.0)
    sc.collection.objects.link(fo)
    sc.world = bpy.data.worlds.new("w")
    sc.world.use_nodes = True
    sc.world.node_tree.nodes["Background"].inputs[1].default_value = 0.3
    to = pc.opt("--to")
    big = os.path.join(out, "tiles_render.png")
    sc.render.filepath = big
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(big)
    img.scale(W, H)
    img.filepath_raw = to
    img.file_format = "PNG"
    img.save()
    pc.finish({"tiles": tiles, "strands": len(counts), "points": int(len(pts)), "size": [W, H],
               "render": [int(W * scale), int(H * scale)], "samples": samples, "to": to,
               "blender": bpy.app.version_string})


pc.guarded(main)
