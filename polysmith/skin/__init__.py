"""Phase 8, skin: a lane of its own (operations skin.* in polysmith/ops_skin.py, this package, docs/SKIN.md, the gate set
gate/skin_sets/skin.json).

Skin is made of layers, each its own picture or rule, put together at export (docs/SKIN.md). Build 8a has:

    common   colour spaces, masked blurs, the face's feature masks in a portrait
    source   K2: a portrait measured against the start picture (docs/START_PICTURE.md)
    pin      K3: the portrait warped so each landmark lies on its own point of the head
    delight  K4: the light out: the broad light, then highlights and hard shadow edges; route `model` beside the rule
    tone     K6: the person's tone, measured once
    base     K5: the base layer (a CC0 skin sheet carried onto the template's layout, toned) and the portrait over it
    shading  K7: the pictures the engine's skin wants: scattering strength, light through thin parts, occlusion
    measure  K7: the Skin set's numbers (real texture against blur, banding, shine left, tone across face, neck, hands)
    gate_skin  K7: the Skin set in the game engine
    steps    skin_steps.bat's runner
"""
