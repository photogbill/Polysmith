# Changelog

Each entry is the commit message push.bat was given. Newest at the bottom.

## 2026-12-10

Phase 0: ground

Polysmith can now:
- install its own small Python environment (no PyTorch), with every cache and temporary file kept inside its folder
- check itself with doctor: Python packages, Blender, Godot, every ComfyUI it can find, what each can do (ready,
  nearly with the exact fix, or not here), whether the shipped image-to-3D workflow fits that ComfyUI's nodes, which
  stages are off without one, the card lock, the licence ledger and the templates
- talk to any ComfyUI through its published interface: local, another computer, or a hosted service with a key and
  route prefix; route each ability to the first ComfyUI ready for it
- read the model files each generation ability needs from ComfyUI's own image-to-3D template, and list them with
  their folders and sources
- share a graphics card politely: one job per ComfyUI, wait for other people's jobs, an optional lock file shared with
  another program, free memory after heavy jobs, out-of-memory named and never retried, only its own request stopped
  on a timeout
- fetch its template heads (MakeHuman system assets, face units and visemes; ICT-FaceKit light) beside their licences,
  pinned and hash-checked
- keep a licence ledger of every tool, model, template and published method in the plan, read at each source, with
  the licence texts and, for a method written from a paper, a record of its patent search
- describe three optional abilities (picture de-lighting, segmentation by part names, texture repaint) that have no
  shipped workflow yet, without counting them as faults
- log every run in its own folder, and one log a day
- push with a message checked for attribution lines and private words, and a size guard

Licence: GPL-3.0-or-later.


## 2026-12-10

Phase 1: core, connector, look, gate

Polysmith can now:
- take in a model from anywhere (.glb, .gltf, .fbx, .obj, .blend) as an asset with its own folder and record: its
  sources, every stage with its operation, parameters, tools, input and output hashes, who and when
- checkpoint before every change and roll any stage back; nothing is deleted (what is undone is moved aside)
- run long work as jobs, one at a time, with a worker that starts and stops by itself; log every operation as a run
- tidy a model in Blender: weld its seams, take off scraps, set its real size in metres, stand it on the floor, turn
  its front to +Z
- measure a model: real size, floor, pieces, open and non-manifold edges, level, loose pieces, white mirrors, thin
  walls, texel density, texture memory, unsure metal, a tier's starting triangle budget
- show any stage from fixed views in textured, clay, wire over clay, normals, skin weights or its UV layout
- mark a point, line, region or box on a render and cast it onto the exact triangles it shows, voting across views,
  and draw the marks on every later picture
- judge a model in the game engine: a turntable of eight, beside a 1.8 m human figure, under a moving light, with the
  engine's own measurements judged first and a look recorded as pass or named defects with where each is
- be driven by an assistant through an MCP connector with seven tools, set up by mcp_setup.bat or installed as an
  extension file by mcp_extension.bat
- show a local window: home, assets with a 3D view, runs
- test all of the above from the connector alone, on a real model, Blender and the game engine (phase1_test.bat)


## 2026-12-10

Polysmith can now:
- take operations from one module per area (polysmith/ops_<area>.py), so several builds can add them side by side
- finish a model of a thing to a tier: mend crumbs and near pieces, propose which way is up, new UVs with every map carried across, a bake from the full model after quad retopology, sharper maps through an upscale model, explicit levels of detail, collision shapes (a fitted box, cylinder, capsule or sphere, else convex hulls, else a static mesh for building pieces)
- show every level of detail and the collision over the model in the gate
- export a finished thing as one .glb with its levels and collision nodes, its provenance and an engine import preset with its import script
- take in models from RPG_Forge with their provenance, and finish a forge hand-off folder, handing passed models back into its done folder
- run a whole finish up to the gate in one call (recipes prop_finish and prop_hero)
- make a model from a picture on a ComfyUI, only when the card is free, never retrying out of memory
- name parts painted on the mark views, cut a part off with a capped hole, a pivot and a socket, and give it a hinge or slide joint
- stand a model that leans as a whole upright, by itself in a recipe; refuse a retopology that breaks the surface
- make a head from a portrait and a likeness target: a template head (clean loops, eyes, teeth, tongue) fitted to it from the face's landmarks, coloured from the portrait with its light evened out, with skin detail by rule, its eyes and mouth seated, and the 52 ARKit expression shapes and 15 visemes carried and checked
- join a head onto an existing rigged body at the collar, keeping the body's skeleton and motions, with weights carried by match and fill and two eye bones
- judge a head in the game engine: front, three-quarters, profile, close-ups at 1080p, blink, jaw, smile, brows, visemes, eyes turned, a moving light, and the head on its body under a game's own light preset, with the likeness against the portrait measured
- give a head living eyes (white sclera, an iris and pupil of true size, a clear cornea, lashes with their own strands, the lids' soft shadow), a dark mouth inside, and a neck that reaches the body's collar in the body's own shape and colour with the likeness target's hair cleaned off it
- make a gameplay head beside the close-up head, every shape and the texture carried over exactly
- run the whole head chain from the connector alone as one test (phase2_test.bat)
- take painted-in light out of a model's colour, and repaint a model from one reference picture, by editing views of its colour on a ComfyUI and baking them back blended by facing (a reframed view is refused)
- install QRemeshify into Polysmith's own Blender and use it first for quad retopology
- be handed models by RPG_Forge's hand-off door and hand finished ones back into it


## 2026-12-11

Polysmith can now:
- repaint a model from a reference picture while keeping each view's framing (each edit starts from the view itself; how much is redrawn is a setting)
- close a head's blink by what is opaque in front of the eye (lash strands and the lids' shadow no longer pass a blink that leaves a slit)
- keep the inside of an open mouth and the pupils dark in the engine (no ambient light and no shine where no light reaches)
- draw a head's lashes along the cards, root to tip, as strands that hold up at 1080p
- bring a head's neck to the body's collar all the way round in one smooth tube, and clean the likeness target's hair off it with feathered skin that keeps its shading
- show in the gate what each part of a head draws alone and unlit, with every material as the engine loaded it
- load MakeHuman's head (base mesh, eyes, teeth, tongue, lashes, brows and the 52 face units) as a second head template


