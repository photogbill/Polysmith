# From nothing to a first model: a model and no ComfyUI

You have a model from anywhere (a scan, a model you made, one from another tool) and no ComfyUI. Polysmith finishes it,
judges it in the game engine and hands it on. Only making a model from a picture, and the optional picture steps, need a
ComfyUI; the window says plainly which stages are switched off without one and what would switch them on.

## What you need

Python 3.10 to 3.12, Blender 4.2 or later and Godot 4.4 or later (the standard build, its console program), as on
[a picture and a ComfyUI](START_PICTURE.md). No graphics-card memory is needed for anything on this page beyond what
Blender and the engine use to draw.

## 1. Install and check

1. Unpack Polysmith into a folder on your work drive. Run **`install.bat`**, then **`fetch.bat`**.
2. Run **`doctor.bat`**. "No ComfyUI answered" is not a fault: it lists the stages that are off without one, and nothing
   fails because of it.
3. Double-click **`polysmith.bat`**. **Connect** shows the same check in the window: Blender, the engine, Polysmith's own
   packages, the templates, and each ComfyUI (none, here).

## 2. Take the model in

**Assets › Take a model in.** Give its file (`.glb`, `.gltf`, `.fbx`, `.obj` or `.blend`; *Pick…* finds it), its kind,
its tier and its real height in metres. It is copied into `work\<asset>\in\`; your own file is never changed.

## 3. Finish it

Open the asset (under **Things**). Under **Do**:

- **recipe.run** with `prop_finish` (the everyday finish: mend, tidy to its real size, measure, new texture coordinates
  when the old ones are shattered, levels of detail, collision, the gate), or
- `prop_hero` for the close-up finish (retopology, new texture coordinates, a bake from the full model, levels,
  collision, the gate). Its texture upscale step needs a ComfyUI and is left out when none is ready.

Each step can also be run on its own from the same list (`mesh.mend`, `mesh.tidy`, `mesh.measure`, `mesh.retopo`,
`mesh.uv`, `mesh.bake`, `mesh.lod`, `mesh.collision`, `gate.run`), each with its own settings.

## 4. The gate and the hand-on

The **Gate** page shows the stills. When the engine's measurements pass, give the look (**Give the look**: pass, or fail
with what and where). A passed asset is exported with **asset.export** into `work\<asset>\out\`: the `.glb`, its
`.prov.json` and the engine's import preset.

## People without a ComfyUI

The character lane works the same way: a head from a portrait and a likeness target (`head.new`, then
`recipe.head_only`), hair from the head (the **Hair lab**), and a body from anywhere (`body.new`). A body rigged in any
tool is taken as it is: `body.rig` with `route: file` puts our own mesh back on its skeleton and weights. Only a rigging
ComfyUI (`rig_install.bat` makes one) needs a graphics card for rigging.
