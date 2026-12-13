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

## Every set through one call

`gate.run` draws the Thing set itself. The Head, Hands, Body, Hair and Skin sets need their own phase's scene and
measures, so `gate.run` hands them to `head.gate`, `hands.gate`, `body.gate`, `hair.gate` and `skin.gate`, with the rest
of its input (the light preset among it); what comes back is that operation's own answer. Their sets live beside their
scripts: `gate\head_sets\`, `gate\body_sets\` (hands, body), `gate\hair_sets\` and `gate\skin_sets\` (the Skin set,
drawn by `gate\gate_skin.gd` on the Head set's script, is in `docs\SKIN.md`).

## Proportions, the ruler, the portrait and the weight (builds 2b and G)

**Proportions** (`polysmith\body\proportions.py`, read by the head's gate and meant for the body's). Measured from the
very file the engine loads (the head's meshes `Head`, `Eye_L`, `Eye_R`, `Teeth`, `Tongue`; everything else the body;
the skin's Arm joints): stature, crown, eye line, chin (the lowest point of the face's midline below the lips),
shoulder tops (the highest body surface within 2.5 cm of each Arm joint, across, and under 10 cm over it), head height
and width, the neck's width half way between chin and collar, at the collar and at its narrowest, and the eye line's
tilt and turn against the shoulders. Judged by a profile, the asset's `proportions` (`realistic` the default, `heroic`,
`as_made`, which says and never fails):

| Measure | realistic |
|---|---|
| chin above the shoulder tops | 0.025 to 0.065 of stature |
| head height | 0.120 to 0.145 of stature |
| eye line | 0.925 to 0.945 of stature |
| neck width half way down | 0.58 to 0.82 of the head's width |
| neck at the collar | at least 1.15 times its narrowest |
| crown against the body's own (its hair left out) | within 1.5% of stature |
| eye line tilted, turned against the shoulders | within 1.5 degrees |

The ranges are tuned against the known-good figure below and the first subject (the review's starting values were
narrower: 0.045 to 0.065, 0.125 to 0.140 and 0.62 to 0.80; MakeHuman's own base body fails them). Every fail goes into
`measurement_fails` as `proportions (<profile>): ...`; shoulders under 0.80 of stature are said as the body's own.

**The ruler** (`on_body_ruler.png`): the figure straight from the front through an orthographic camera framed by
Polysmith (from under the shoulder tops to over the crown), with lines drawn at crown, eye line, chin and shoulder tops
and the profile's bands for the eye line, the chin and the crown beside them.

**The portrait beside the stills** (build G2, `compare\<still>.png`): every still taken straight from the front, with
the portrait cropped to the same framing (the same span of face heights round the same point of the face) on its left.

**Weight** (build G4, `weight` in `judged.json`): the head's surfaces, pictures, texture memory uncompressed (with
mipmaps) and file size against its tier's starting budget (principal: 6 surfaces, 64 MB; film 10 and 256; named 6 and
32; crowd 4 and 16). Over budget is said, not failed. The first subject's principal head: 13 surfaces, 13 pictures,
161 MB uncompressed, a 28.5 MB file.

**Defects measured** (build G1): every defect a look has named has a measurement now, so the same defect cannot pass the
numbers twice: a long or short neck, a crown off the body's height, a head tilted or turned (proportions); dead eyes
(the eyes at rest: opening and white above the iris); melted detail and folded lids (`folds`, the ears left out: their own curl faces away from a front camera); parts crossing through
the skin (`inner_parts_showing`), both in the head's shape checks.

**Two fixed figures** (build G3, `tests\test_figures.py`, a step of `test_all.bat`): MakeHuman's own CC0 base body,
whole, must pass the proportions; the same body with its head lifted 5 cm (a long neck) must fail them by name. The bare
patch of scalp the review names as a second wrong figure belongs to the hair's set and its `scalp showing` measure.

## Build F: the kit draws the gate, and one page for everything

- The Skin set draws a head packed by `skin.pack` with the engine kit's own person script and skin shader, so the gate
  and a game cannot drift apart; the Performance set plays with the kit's player when given the kit's folder.
- `finish_test.bat` runs every lane's chain and set unattended and ends with `local\run\finish_test_last.html`: every
  gate run's stills beside its portrait, every number, every fail by name, the kit's own stills, and what to look at
  first. `finish_test.bat plan` lists the steps; `page` makes the page again.
- The Person set (`gate\gate_person.gd`, `gate\person_sets\person.json`) and the cast sheet run through the kit too.

## Build R: the shared measures (`polysmith\look\`)

Every set calls the same helpers on its stills and its parts, so a number cannot pass in one lane what it fails in
another. Their inputs do not change once written here.

**R0.2, a still must be a picture** (`polysmith\look\picture.py`). Inside the subject's own outline (found from the
picture: the background is the border's flat colour; black and white are never taken for background), the share of
black (brightest channel at most 10) and of clipped white (darkest channel at least 250). A still fails by name over 5%
black or 2% clipped white; a still lit from behind (`backlit`, `against_light` in its name) is judged for white only, as
is any still a set names in `dark_ok` with its reason (the Person set's full-length, walk and hand stills: dark clothes
are not a black still). Through the shared scene every run also draws `card.png`, which `judge_run` reads.

```python
from polysmith.look import picture
picture.check("work/<id>/gate/<run>/front.png")      # {"black_share", "clipped_share", "fails": ["front: clipped white: ..."]}
picture.judge_run("work/<id>/gate/<run>")            # every still and the grey card; writes picture.json; {"fails", "rows", "card"}
```

**R0.6, seams and patches anywhere on skin** (`polysmith\look\texels.py`). On any mesh part's own sheet (its
triangles drawn into UV space, each texel's size in mm measured from the part's own area in 3D against its area on the
sheet): a hard colour edge is a texel where the colour (CIE76) steps by more than 14 within three texels, on skin (within
35 of the part's own median tone, so a hairline or a liner is not a seam), thinned to a line, its ragged pieces joined
across two texels; a chain longer than 20 mm fails by name. Unpainted texels are the bake's fill colours (pure white,
pure black) inside the footprint, a texel in from its edge; over 0.5% fails by name. It is judged on sheets: on a still
the light's own shading steps as hard as a seam does.

```python
from polysmith.look import texels
texels.part_report("work/<id>/stages/<nn>/model.glb", mesh="Head", material="Skin", metres_per_unit=1 / 2.23,
                   exclude=None, out_dir="work/<id>/gate/<run>/texels")      # {"hard_edges", "unpainted", "fails"}
texels.tone(face_crop, hand_crop)                                            # {"delta_e"}: one tone, two places
```

**R0.3, one way of drawing** (`polysmith\export_kits\godot\polysmith_look_scene.gd`, `polysmith_look_presets.json`).
One scene and one file of light presets, inside the kit, so the kit's own test project and every gate set draw the same
picture: the light (a preset by name, or a game's own as a dictionary), the model dressed by the kit's person script
(its skin, eye and hair shaders, the hair beside it), the face framed from its eyes as the kit frames it, and the grey
card under the set's light. Every preset is set so the card reads middle grey: `look.card` draws them all and says what
each reads. `gate.light_preset(name)` gives a preset as a dictionary (the shared file first, then a game's own in
`local\gate_lights\`, then the older `gate\lights\` files until every set has moved). `look.parity` is the test: one
head drawn through the shared scene in the gate's project and through the kit's own project; the two front stills must
not differ by more than a mean CIE76 of 2 (95th percentile 6). Named a Head set run (`head_run`), it holds that run's
front still against the kit's too.

```gdscript
var look = load(kit.path_join("polysmith_look_scene.gd")).new()
look.setup(vp, cam, kit)
look.light(inp["light"], units_per_metre)                 # a dictionary from gate.light_preset(name)
look.dress(model, glb_path, vp)                           # or: var d = look.load_dressed(glb_path, vp)
var f: Dictionary = look.face_frame(model)                # {"target", "span"}
look.look(f["target"], f["span"], 0.0, 0.0)
result["card"] = await look.card_still(f["target"], f["span"], [model], out_dir)   # then picture.judge_run reads it
```

The Skin, Person and Performance sets draw through it (build R, R0). The Thing set keeps its own scene (objects, not
people). **What each lane changes to move its set** (the lane's own session does it; nothing retired is deleted):

- *Head* (`gate\gate_head.gd`, `polysmith\head\gate_head.py`): give `gate_head.gd` the `_environment(L)` that
  `gate_skin.gd` now has (it builds `look` once and calls `look.light(L, inp["head_scale_to_file"])`, then refills
  `lights` and `env_node` from it); after `_load` of the head, `look.dress(head, inp["head"], vp)` (this retires the set's
  own materials: the kit's skin, iris and cornea shaders draw it); frame the front still with `look.face_frame(head)`
  so it can be held against the kit's; draw `card_still` once before the views. In the Python: the light by
  `gate.light_preset(name)` (the shared `neutral_studio` reads the card at middle grey; the old file read it at 190,
  which is the head set's clipped white), pass `kit` and `head_scale_to_file` (the eyes' span over 0.063) in the input,
  and after the engine `picture.judge_run(out)` with its fails added to `measurement_fails`. Then `look.parity` with
  `head_run` set to the new run must pass. The old `gate\lights\neutral_studio.json` is moved to `gate\lights\_moved\`
  once no set reads it.
- *Body and hands* (`gate\gate_body.gd`, `polysmith\ops_body*.py`, `polysmith\body\gate_body.py` or wherever the Body and
  Hands sets' Python lives): the same `_environment` with `units_per_metre` 1 (a person is in metres); load the person
  with `look.load_dressed(glb, vp)` instead of the set's own loader; `card_still` at the face once; `picture.judge_run`;
  and `texels.part_report(glb, "Body", "<the hands' skin material>")` for the hands' sheet (34% unpainted on the run).
- *Hair* (`gate\gate_hair.gd`, `polysmith\hair\gate_hair.py`): the same `_environment` at the head's own scale; the head
  under the hair dressed by `look.dress` (the chalk heads were the set's own plain material: the kit's skin shader with
  the head's own pictures gives the hair a face to be judged on); the hair dressed by the same call (the kit's hair
  shader); `card_still`; `picture.judge_run`.
