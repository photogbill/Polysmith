# The engine kit

What a game receives from Polysmith beside each model, and how it is set up there with no hand work. The kit is for
Godot 4 (4.4 or later for the hair's spring bones; everything else works from 4.2). It lives in
`polysmith\export_kits\godot\` and is copied into a game project as one folder.

## Files

| File | What it does |
|---|---|
| `polysmith_import.gd` | the import script: explicit levels of detail get their visibility ranges from `<name>.import_preset.json` |
| `polysmith_person.gd` | one node that sets a person up from its `.glb` alone: shaders, sway, correctives, living eyes, wrinkles by shape weight |
| `polysmith_glb.gd` | reads a `.glb`'s JSON extras and the pictures inside it straight from the file (the same in every 4.x) |
| `polysmith_sway.gd` | the hair's sway list onto the engine's `SpringBoneSimulator3D`, colliders on the head bone |
| `polysmith_correctives.gd` | twist and helper bones from `correctives.json`, every frame after the animation |
| `polysmith_eyes_alive.gd` | blinks at a living rate, small jumps of the gaze, lids following the gaze |
| `polysmith_player.gd` | plays a performance (`perform.json`, its sound): shape weights and eye turns per frame |
| `shaders\polysmith_skin.gdshader` | skin-mode scattering, light through thin parts, pores by region, six wrinkle sets, pigment, states, wetness, make-up on or off |
| `shaders\polysmith_iris.gdshader` | the inner eyeball: the iris seen through the cornea's depth, the sclera matt |
| `shaders\polysmith_cornea.gdshader` | the clear front: a little refraction, a sharp wet highlight, a fresnel edge |
| `shaders\polysmith_hair.gdshader` | anisotropy along the strand, hashed cut-out, darker root, the cap's fade at the hairline |
| `test_project\` | the kit proved alone: loads one `.glb` through the kit and draws the stills (run by `finish_test.bat`) |

Teeth and tongue keep their plain materials. `plain = true` on the person node gives ordinary materials instead
(skin-mode scattering on the standard material, hashed hair): for lower tiers and for other engines, which can read
the same extras.

## Using it

```gdscript
var p = load("res://polysmith/polysmith_person.gd").new()
add_child(p)
p.load_person("res://people/someone.glb")          # or p.apply_to(an imported scene, "res://people/someone.glb")
p.set_state("flush", 0.6)                            # flush, pallor, sweat, tears, grime, bruise, sun: 0..1
p.set_makeup(0.0)                                    # the bare face; 1 is as the portrait
p.play_performance("res://people/someone.perform.json", "res://people/someone.wav")
```

## What the .glb carries (the contract, section 9.2 of the build plan)

The file's extras and the `Skin` material's extras both hold `polysmith_skin`, written by `skin.pack`:

| Key | What it is |
|---|---|
| `pictures` | each extra picture's index in the file's `textures` (its image is that texture's source): |
| &nbsp;&nbsp;`pores_tile` | a tiling normal picture of pores, `pores.tile_mm` wide |
| &nbsp;&nbsp;`pores_mask` | on the skin's sheet: red the pores' strength by region, green their scale (0.5 to 2) |
| &nbsp;&nbsp;`wrinkles_a`, `wrinkles_b` | heights of six wrinkle sets, one per channel (brows up, brows down, squint; smile, nose, lips) |
| &nbsp;&nbsp;`states_a`, `states_b` | where each state shows: flush, pallor, sweat, tears; grime, bruise, sun |
| &nbsp;&nbsp;`makeup`, `bare` | the make-up's own layer and the bare face (the base colour is the made-up face) |
| &nbsp;&nbsp;`thin_measured` | thinness (1 where light passes: ears, nostrils, lids), measured through the head |
| &nbsp;&nbsp;`roughness_rule`, `pigment` | roughness by region; the pigment split for tools that retone |
| `wrinkle_sets` | per set: `channel` (`a.r` ... `b.b`), `shapes` (the shapes whose weight turns it up), `texels` |
| `states` | what each state does and its region |
| `pores` | `spacing_mm`, `tile_mm`, `sheet_mm` (the sheet's real width: tiles across = sheet_mm / tile_mm), `from` |
| `tier`, `sizes`, `profile` | which tier the pictures were packed for, their sizes, the person's skin profile |

Which pictures are packed depends on the tier (`skin.layers.TIERS`): the principal tier carries all of them; lower
tiers carry fewer, and the kit leaves out what is missing.

Beside the model:

| File | Written by | Read by |
|---|---|---|
| `<name>.import_preset.json` | export | `polysmith_import.gd` |
| `<name>_sway.json` or `hair_sway.json` (or extras `polysmith_sway`) | hair.bones / hair.export | `polysmith_sway.gd` |
| `correctives.json` | body.correctives | `polysmith_correctives.gd` |
| `perform.json`, `line.wav` | perform.sing, perform.speak, perform.face, perform.eyes | `polysmith_player.gd` |
| `.prov.json` | every export | people (how it was made and under which licences) |

`perform.json`: `fps`, `frames`, `tracks` (shape name to one weight per frame), `eyes` (`yaw_deg`, `pitch_deg` per
frame), `marks` (named moments), the sound's file name.

## Names the kit looks for

Meshes `Head`, `Eye_L`, `Eye_R`, `Teeth`, `Tongue`, `Hair` (the shell), `HairCards`; materials `Skin`, `Iris`,
`Cornea`, `Sclera`, `Hair`, `HairCards`; shapes with the 52 ARKit names and `viseme_*`; the head bone `Head` for the
hair's colliders (or `head_bone` in the sway list).

## The gate uses the kit

`gate_skin.gd` shades a head packed by `skin.pack` with the kit itself (anything else keeps the gate's own skin), and
`gate_perform.gd` plays a performance with the kit's player when it is given the kit's folder. So what the gate shows
is what a game shows; the kit's own test project (`test_project\kit_test.gd`) proves the kit with no gate code at all.

## The hair beside a person

`person.deliver` puts `hair.glb`, `hair_sway.json` and `hair_place.json` beside the person. The person script hangs the
hair under the body's head bone, laid as the head was laid (`hair_place.json`: scale, translation, the level's turn and
its pivot), shades it with the hair shader and starts its own spring bones. A crowd person (`recipe.person_crowd`)
carries the same files.
