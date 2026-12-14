# The engine kit

What a game receives from Polysmith beside each model, and how it is set up there with no hand work. The kit is for
Godot 4 (4.4 or later for the hair's spring bones; everything else works from 4.2). It lives in
`polysmith\export_kits\godot\` and is copied into a game project as one folder.

## Files

| File | What it does |
|---|---|
| `polysmith_import.gd` | the import script: explicit levels of detail get their visibility ranges from `<name>.import_preset.json` |
| `polysmith_person.gd` | one node that sets a person up from its `.glb` alone: shaders, sway, correctives, living eyes, wrinkles by shape weight |
| `polysmith_glb.gd` | reads a `.glb`'s JSON extras and the pictures inside it straight from the file (the same in every 4.x); gives the compressed picture in place of the plain one when the file has them beside it |
| `polysmith_sway.gd` | the hair's sway list onto the engine's `SpringBoneSimulator3D`, colliders on the head bone |
| `polysmith_correctives.gd` | twist and helper bones from `correctives.json`, every frame after the animation |
| `polysmith_eyes_alive.gd` | blinks at a living rate, small jumps of the gaze, lids following the gaze |
| `polysmith_player.gd` | plays a performance (`perform.json`, its sound): shape weights and eye turns per frame |
| `shaders\polysmith_skin.gdshader` | skin-mode scattering, light through thin parts computed in its own light function, pores by region, six wrinkle sets, pigment, states, wetness, make-up on or off |
| `shaders\polysmith_iris.gdshader` | the inner eyeball: the iris seen through the cornea's depth, the sclera matt |
| `shaders\polysmith_cornea.gdshader` | the clear front: a little refraction, a sharp wet highlight, a fresnel edge |
| `shaders\polysmith_hair.gdshader` | anisotropy along the strand, hashed cut-out, darker root, the cap's fade at the hairline |
| `shaders\polysmith_hair_shadow.gdshader` | the strips' shadow only: a hard cut-out on a shadow-only twin of the mesh |
| `polysmith_look_scene.gd`, `polysmith_look_presets.json` | the one scene and the light presets the kit's test project and every gate set draw through |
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

## Light through thin skin (build P)

The skin shader writes its own light function (Burley diffuse and a GGX highlight, as the engine's own) so that the
light through an ear, a nostril or a lid is computed in the shader and not read from the shadow map, which drew bands
and red lines along a backlit ear's folds. Three things decide it: the thin picture (`thin_measured`: 1 where the skin
is 3 mm thick or less, 0 at 20 mm or more), the light's direction against the surface, and whether the head itself
stands between the point and the light (a sphere at the skull). The person script sets what the shader needs from the
file's own scale, whatever units the file is in:

| Uniform | Set by the person script from |
|---|---|
| `units_per_metre` | a head on its own: its two eyes (63 mm apart on a person); a skinned figure: its skeleton's height where it is drawn |
| `transmittance_depth` | 4 mm (how deep light reaches before it falls to 1/e) times `units_per_metre` |
| `head_centre`, `head_radius` | the skull's middle and radius, from the eyes or the head bone; followed every frame on a moving head |

A directional light passes through thin skin whatever its shadow says; a lamp's light keeps its own attenuation (its
falloff and its shadow cannot be told apart in a light function). The engine's own transmittance is not written.

## Hair strips cast their shadow through a twin (build P)

A hashed cut-out casts a dithered shadow: flecks on the head under the strips. The person script gives every mesh with
cut-out hair strips a shadow-only twin drawn through a hard cut-out (`hair_shadow_cut`, 0.9: each strip's solid core),
and the strips themselves cast none, exactly as the Hair set judges hair. `hair_shadow_blur` (2.0) is the blur the Hair
set's lights use: `person.soften_for_hair(light)` gives it to a game's own shadowed light, and the shared scene does it
for its own lights. `hair_shadow_twin = false` leaves the strips casting their own shadow.

A rig that names its bones its own way (a prefix before `Head`) has the hair hung under its head bone by the name's
sense, and the hair's place is taken through the skeleton's own transform (bones in centimetres under a scaled,
turned armature).

## Pictures compressed for the card (build P)

`skin.pack` and `person.deliver` write every picture of a `.glb` compressed for the graphics card beside the plain ones
inside the file (`pictures.compress` does it for any file):

    someone.glb
    someone_pictures\pictures.json      which picture is which, its format and its bytes on the card
    someone_pictures\tex_<n>.res        one a picture (n: the texture's index in the file)

Colour and packed pictures are BC7, a normal map BC5, a one-channel mask BC4, each with its mips: a principal person's
head and skin take about 113 MB on the card where the plain pictures take 483. The encoder is the game engine's own
(`PortableCompressedTexture2D`, made by the engine the gate already runs): nothing is fetched or installed. KTX-Software
and Basis Universal were read first (both read clean, in the ledger); neither is used, because the first ships for
Windows only as an installer and the second as source only, and nothing may be installed outside `local\`.

The kit uses them without being told: `polysmith_glb.gd` reads `pictures.json` when it lies beside the file and was
made for that very file (its SHA-256), and `texture(index)` and the standard materials' own pictures are then the
compressed ones. `compressed_pictures = false` on the person node reads the plain pictures only. The hair's file has
its own folder (`hair_pictures\`). `skin.weigh`, `skin.pack` and `person.deliver` weigh the pictures from those files
(`weight.json`: `from_the_file` on each picture); without them the weight is arithmetic and says so. These files are
Godot's own resource format: another engine reads the plain pictures inside the `.glb`. Copy the folder with the file.

