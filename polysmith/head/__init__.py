"""The head (section 5.1 of the plan): a clean template head wrapped to a generated likeness target, baked from the
portrait, with its own eyes, mouth and expression shapes.

    template.py    the template heads (ICT-FaceKit light first): parts, masks, shapes, read once into a cache
    render.py      Polysmith's own textured renderer (numpy): the pictures landmarks are found in
    landmarks.py   head.landmarks: 478 face points found in pictures and cast back onto the surface
    fit.py         head.fit: align, warp, non-rigid fit with a smoothness term, coarse to fine; the parts carried
    delight.py     mesh.delight: the portrait's own lighting taken out
    bake.py        head.bake: colour from the portrait and the target, detail as a normal map
    skin.py        head.skin_detail: pore-scale relief and roughness by rule
    shapes.py      head.eyes, head.mouth, head.shapes: eyes, mouth parts and expression shapes carried and checked
    export.py      the head as a .glb (meshes Head, Eye_L, Eye_R, Teeth, Tongue; shapes by ARKit name)
    join.py        head.join, body.weights_transfer: the head on its body, weights by match and fill

Conventions as everywhere in Polysmith: metres, Y up, the front facing +Z.
"""
