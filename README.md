"# Polysmith" 

Polysmith makes 3D characters and objects that a commercial game can ship: heads, hair, hands and bodies; props,
furniture, vehicles and building pieces. It is free software (GPL-3.0-or-later): use it for anything, including paid
work; what you make with it is yours.

It is at its first stage (Ground). What works now:

- **`install.bat`** makes Polysmith's own small Python environment in `local\venv` (no PyTorch: heavy models stay in
  ComfyUI). Every download cache and temporary file stays under `local\`, never on `C:\` or in your user folder.
- **`doctor.bat`** checks everything and says the exact fix for each gap: Python packages, Blender, Godot, every
  ComfyUI it can find (the two default addresses and any you list), what each ComfyUI can do (ready, nearly, not here),
  whether the shipped image-to-3D workflow fits its nodes, which stages are switched off without one, the card lock, the
  licence ledger and the templates. It only reads; it starts nothing and sends no job.
- **`fetch.bat`** fetches the template assets (MakeHuman system assets, face units and visemes; ICT-FaceKit light), each
  beside its licence, and saves the licence pages the ledger cites.
- **`lock_test.bat`** tests the card lock against another program on the same computer that honours the same lock file.
- **`push.bat`** commits and pushes with the message in `COMMIT_MESSAGE.txt`.

Settings for one computer live in `local\settings.json` (never pushed). A ComfyUI is a connection there:

```json
{"connections": [{"name": "main", "url": "http://127.0.0.1:8188"}]}
```

Optional fields: `key` (sent as `X-API-Key` to a hosted service), `api_prefix` (`/api` for Comfy Cloud), `folder` (the
ComfyUI folder, if it is on this computer), `managed_elsewhere` (never started or stopped by Polysmith), `lock_file` (a
card lock shared with another program), `shares_card_with` (other ComfyUIs on the same card). Blender and Godot are found
by themselves; if not, put their paths in `"blender"` and `"godot"`.

Everything Polysmith runs is logged: one log a day in `logs\`, and one folder a run in `logs\runs\` with the command, all
it said and its result.

The plan is `docs\BUILD_PLAN.md`; the research behind every tool and its licence is `docs\RESEARCH_LEDGER.md`, and the
ledger Polysmith itself reads is `polysmith\licences.json`. Quick tests: `python tests\test_phase0.py`.

## Phase 1: core, connector, look, gate

- **`polysmith.bat`** starts Polysmith and opens its window: Home (the queue, the card, ComfyUI, what waits for a look),
  Assets (each with a 3D view in textured, clay, wire or normals, its stages, pictures, marks and gate) and Runs.
- **`mcp_setup.bat`** makes Polysmith a connector an assistant can use from a chat (seven tools: status, search, call,
  job, wait, look, pictures). It adds Polysmith to the Claude desktop app's settings only if you say Y, keeping a copy
  of the file first. If the app shows no Polysmith tools after a full restart, **`mcp_extension.bat`** makes an
  extension file to install from the app instead.
- **`phase1_test.bat`** runs this phase's test from the connector alone on a real model (named in
  `local\test_model.json`): take in, tidy, measure, look, the gate, a mark, roll back.

What an asset goes through, by name (`python -m polysmith ops` lists them all): `asset.new`, `mesh.tidy`,
`mesh.measure`, `look`, `mark.views` / `mark.add` / `mark.lift`, `gate.run` / `gate.result`, `asset.rollback`. Every
change checkpoints first and nothing is deleted. Sizes are metres, Y is up, the front faces +Z. Pages: `docs\CONNECTOR.md`,
`docs\MARKS.md`, `docs\GATE.md`. Quick tests: `python tests\test_phase1.py`.

## Phase 5: the object lane

Polysmith finishes a model of a thing to a tier and hands on what a game takes: crumbs mended, real size, new UVs where
the generated ones are shattered, a bake from the full model after retopology, sharper maps through an upscale model,
explicit levels of detail, collision shapes, the gate with every level and the collision drawn, and one exported `.glb`
with its provenance and an import preset for the engine. It can also make a model from a picture on a ComfyUI, and cut
off a part that moves (a door, a lid) with its pivot and joint.

- `recipe.run prop_finish` (or `prop_hero`) does a whole finish up to the gate in one call.
- `forge.take` and `forge.finish` take models RPG_Forge made and hand finished ones back through its hand-off folder.
- **`things_test.bat`** runs this phase's test: three real models through the connector on the real Blender and engine.
- **`retopo_install.bat`** installs QRemeshify into Polysmith's own Blender, for real quad retopology.
- **`colour_test.bat`** takes painted-in light out of a model's colour, and repaints one from a picture.
- **`forge_door_test.bat`** has RPG_Forge hand Polysmith a model and file the finished one back as a new try.

The stages, tiers and hand-off are in `docs\THINGS.md`. Quick tests: `python tests\test_phase5.py`.

## Phase 2: the head (in progress)

Polysmith makes a person's head from a portrait and a likeness target (a head-and-shoulders model made from that portrait):
a clean template head (ICT-FaceKit light, MIT) is fitted to it from the face's landmarks, coloured from the portrait, given
skin detail, eyes, a mouth and the 52 ARKit expression shapes plus 15 visemes, joined onto the person's rigged body and
judged in the game engine. Every step is an operation (`head.new`, `head.landmarks`, `head.fit`, `mesh.delight`,
`head.bake`, `head.skin_detail`, `head.eyes`, `head.mouth`, `head.shapes`, `head.lod`, `head.join`, `head.gate`; or
`recipe.head_only` for the lot). `head.lod` makes the gameplay head beside the close-up one, keeping every shape.

- **`head_steps.bat`** runs the steps on the test subject named in `local\head_subject.json`
  (`head_steps.bat fit delight bake skin eyes mouth shapes lod join gate`). It fetches the face landmark model and offers
  to install mediapipe the first time.
- **`phase2_test.bat`** runs Phase 2's test from the connector alone: a fresh head asset from the same subject, the whole
  chain in one call, then the stills the look is judged on. About ten minutes; its folder is under `logs\runs\`.

The stages, what each measures and what is still open are in `docs\HEAD.md`.
