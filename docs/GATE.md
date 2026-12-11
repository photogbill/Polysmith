# The gate

The game engine judges a model, not Blender (section 9.1 of the plan).

`gate\` is a small Godot 4 project (Forward+). `gate_run.gd` reads the model at run time, so nothing is ever imported
into the project and it never changes. The engine needs a window to draw in: a small one shows for the few seconds a
run takes. It runs with its user folders under `local\home\godot`, so nothing is written to `C:\` or a user folder.

## The Thing set (`gate\sets\thing.json`)

Fixed cameras, sizes and settle time, so two runs can be laid side by side:

- a turntable of 8 stills (every 45 degrees, 18 degrees up);
- the thing beside a 1.8 m figure: a real human body from the MakeHuman system assets (CC0), made once by Blender
  into `local\gate\scale_figure_1_80m.glb` from the fetched template;
- one still under a moving light: the key light in four places, side by side.

Levels of detail: one until `mesh.lod` exists; collision: none until `mesh.collision` exists. Both are said in every run.

## Light presets

`gate\lights\neutral_studio.json` is a neutral studio (a warm key with shadows, a cool fill, a rim, a grey floor). A
game adds its own presets as `local\gate_lights\<name>.json` in the same form.

## Measurements first

The engine measures size, triangles, surfaces, materials, textures, draw calls and texture memory. Polysmith judges
them before anyone looks: a real size more than 10% off the record's, or a thing not standing on the floor, fails the
run. Differences between the engine's numbers and the file's, and triangles over a tier's starting budget, are said.
A run whose measurements pass waits for a look.

## The look (`gate.result`)

- `verdict: pass` is refused while a measurement fails or a defect is named. A look never overrules a failed measurement.
- `verdict: fail` names each defect from the fixed list and says where: hole, floating piece, melted detail,
  painted-in light, visible seam, stretched texture, wrong size, parts crossing, flat face, dead eyes, scalp showing.
  `where` is a still and a point, or a mark's name. The answer names the stage to go back to.
- Comparing two versions: the question is put twice with the order swapped (`answer_ab`, `answer_ba`); it counts only if
  both answers agree.

Each run is kept in `work\<id>\gate\<stamp>_<set>\`: `input.json`, `command.json`, `godot.log`, `result.json` (the
engine's), the stills, and `judged.json` (Polysmith's judgement and every look).

## Phase 5: every level and the collision

When the stage being judged carries levels of detail (`mesh.lod`) and collision (`mesh.collision`), the Thing set also
writes `levels.png` (every level from the same camera, level 0 first, with the triangles of each in the result) and
`collision.png` (the shapes drawn over the model in see-through orange); the engine's measurements gain `levels`,
`triangles_per_level` and `collision_shapes`. Nodes a delivered model carries for the engine's importer (`-colonly`,
`-convcolonly`) are taken out of what is drawn and counted. The cameras are fixed in `gate\sets\thing.json`
(`levels`, `collision`).
