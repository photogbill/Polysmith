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


