# Skin

Phase 8 of the build plan. Skin is a lane of its own: its operations are `skin.*` in `polysmith\ops_skin.py`, its code is
in `polysmith\skin\`, its gate set is `gate\skin_sets\skin.json` (drawn by `gate\gate_skin.gd`). `head.delight`,
`head.bake` and `head.skin_detail` stay as they are until each piece here passes the gate; they are then called from
here.

## What skin is made of

Layers, each its own picture or rule, put together at export, so any one can be changed without redoing the rest.

| Layer | Holds | Made from | Build |
|---|---|---|---|
| base | real skin texture everywhere, toned to the person | a CC0 MakeHuman skin sheet carried onto the template's layout once | 8a (K5) |
| identity | the face as the portrait shows it, light taken out | the portrait, pinned to the head | 8a (K3, K4, K5); its sides 8b (K9) |
| pigment | the colour split into melanin and blood | by rule from the two above | 8b (K8) |
| features | moles, freckles, scars, a tattoo, stubble | found in the portrait or placed by marks | 8b (K12) |
| make-up | lips, shadow, liner, blush | what the portrait wears, as a layer | 8b (K11) |
| relief | folds, pores, wrinkles that move | the target; a tiling detail layer; each shape | 8c (K13, K14) |
| shading | scattering, light through thin parts, occlusion, roughness | by rule now (K7); measured in 8c (K15) | 8a, 8c |
| states | flush, pallor, sweat, tears, grime, a bruise, sun | region masks and strengths | 8d (K17) |

## Build 8a: the source, the base, the light

The lane runs on a skin asset made from a finished head (`skin.new`), so it can be tried beside the head's own work
without changing it. On any head asset the same operations run in place.

| Step | Operation | What it does |
|---|---|---|
| K2 | `skin.source` | The portrait measured against the start picture ([START_PICTURE.md](START_PICTURE.md), *A head's skin*): shine, hard shadows, light from one side, broad light, skin showing, hair over the face, eyes open, mouth shut, square and level. Each said against its limit; nothing refused. |
| K4 | `skin.delight` | The light out, in three steps: the broad light (head.delight's rule, unchanged); highlights (brighter than the skin round them and paler, or far brighter) filled from the skin beside them, a little of the pixel's own finest texture kept; cast shadows (darker than their surround by 15%, in a region whose edge is a sharp step) lifted by the lit skin just across the edge, per colour channel, at most 1.6, the edge softened. Features (eyes, brows, lips, nostrils) are never shine or shadow. Route `model` runs a command named in `local\settings.json` (below); the rule is the route with no model, and the shine and shadow numbers say which did better. |
| K3 | `skin.pin` | After head.bake's camera fit (one scaled orthographic camera from the landmarks) the portrait is warped so each landmark lies on its own point of the head: a thin-plate spline of the offsets, held to nothing on a ring 1.5 face widths out, never overlapping itself (the map's smallest stretch kept over 0.2 by smoothing). Points the camera sees at more than 65 degrees, behind the head, the lips' inner line, the irises, and points whose offset disagrees with their eight nearest neighbours' (a landmark on the wrong vertex) are left out. The residual is said before and after. |
| K6 | `skin.tone` | The person's tone, measured once on the delit portrait: its lit face skin inside the oval, features and shine left out, the middle of its lightness. Plain colour (sRGB, linear, CIELAB) until 8b splits it into melanin and blood; every use goes through `polysmith\skin\tone.py`. |
| K5 | `skin.base` | The base: the MakeHuman CC0 skin of the person's age (young unless the asset says `middleage` or `old`: an older sheet brings its wrinkles) nearest their tone, carried onto the template's layout once (`local\cache\skin_base\`: MakeHuman's head laid on the template by its landmarks, a similarity then a 3D thin-plate spline held to 2 cm, every texel taking the nearest point of MakeHuman's skin). What MakeHuman painted that is not skin is taken back to the skin round it, and its broad shading is flattened, so the base gives fine texture (under about 4 mm) and nothing else. It is moved onto the portrait's own skin where the portrait lies on the head. The portrait (delit, pinned) goes over it: full within 30 degrees of facing the portrait's camera, nothing past 62, gated to the face oval (grown 2%) where it shows skin lit like the person's tone or a feature, never the eye openings, eased in over 2.5% of the sheet. The broad colour difference where the portrait sees skin is carried a little way out as a colour shift (CIELAB, held to 12 either way), never texture. No blur-fill anywhere: neck, ears, the scalp under the hair and the back of the head are base skin. The head's relief and roughness are kept. |
| K7 | `skin.base` (pictures), `skin.measure`, `skin.gate` | Beside the colour, at half its size: `head_skin_scatter.png` (how strongly light scatters: 1 on the face, 0.85 on the back of the scalp), `head_skin_thin.png` (light through: ears 1, nose wings 0.45, lids 0.55, the rest 0.1, smoothed over the mesh) and `head_skin_occlusion.png` (folds darkened by up to 35%, from the surface's own curvature). `skin.gate` gives every surface whose material is `Skin` subsurface scattering in the engine's skin mode (strength from the scatter picture), transmittance (the thin picture, a red-orange colour, depth 8 cm in the head's own scale), occlusion; all of it is listed in `materials_loaded`. |

`skin_steps.bat` runs the steps on the test subject (`local\head_subject.json`, Phase 2's): `skin_steps.bat` alone runs
them all; `skin_steps.bat all nogate` stops before the engine; `skin_steps.bat new` makes a fresh skin asset first.

### The Skin set

`gate\skin_sets\skin.json`, 1920 x 1080, under its own light (`skin_soft`: a softer key and AgX, so lit skin
stays out of white and its texture can be judged), cameras framed on the head's own points (spans in face heights on the head, in
metres on the joined figure):

- front (for the likeness), its left cheek, the forehead, the nose and its left ear close; the ear lit from behind
  (one light behind it, little ambient: the thin parts glow); the front of the neck;
- one key light swept round the cheek in eight places, one sheet;
- on the joined figure: the neck's join from the front and the side, and a hand beside the face (face and back of the
  hand at the same scale and light, side by side);
- build R, R0: drawn through the kit's shared scene (`polysmith_look_scene.gd`; `skin_soft` from its one file of
  presets, set so its grey card reads middle grey), every head and the joined figure dressed by the kit's person
  script; the grey card (`card.png`) first; then R0.2 on every still (black or clipped white inside the outline fails
  by name: the layered pack drawn black fails here) and R0.6 on the head's sheet (`texels\`);
- the portrait beside each still in `compare\` (a crop at the same point and span for the stills that look at the face,
  a face thumbnail beside the rest).

Until the head is joined again with the new colour, the gate puts the skin pictures on the joined figure's `Skin`
material itself (`replace_albedo_on_body`), so the join shows what the next `head.join` will carry.

### What is measured, before anyone looks

On the colour sheet the engine is given (`polysmith\skin\measure.py`), and the same numbers for the colour it replaced:

| Number | How | Fails when |
|---|---|---|
| real texture | the share of skin texels whose colour came at least half from a picture of skin (the portrait or the CC0 base) rather than a fill; beside it, the sheet's fine texture against the base sheet's (a band-pass's median local spread; under 1 is softer than skin) | share under 0.95; softer than 0.7 is said |
| bands | seven parallel rows, then seven columns, through each cheekbone, the middle of each cheek and the front of the neck; lightness smoothed over 3 texels; a step where its slope peaks over 0.7 levels a texel; a band is a step in the same place (within 4 texels) on four or more of the seven lines (pores do not line up; a fill's rings do) | over 0.5 per 100 texels on any line |
| shine left | where the colour came from the portrait, skin only: brighter than the skin round it by 14% and paler, or by 28% | over 0.05 |
| tone | the cheeks' colour, the front of the neck's, CIE76 between them; on the joined figure the backs of the hands and what is under the collar | face to neck over 8; hand to face over 10 is said (build 8e makes the body one skin) |
| likeness | the Head set's landmark error on the engine's front still, against the head's own mark | over the mark |

### Route `model` for the light

OpenDelight's code is GPL-3.0 and may be used; its trained model states no licence where it is kept (and was trained
on data stated as academic only), so its ledger entry is `unread` and an asset that used it cannot be exported (an
asset marked test only may try it). To try it, name the command in `local\settings.json`; it runs outside Polysmith's
environment and must write a picture the size of the one it was given:

```json
{"skin": {"delight_model": {"key": "opendelight_model",
                            "command": ["D:\\somewhere\\python.exe", "run_delight.py", "{in}", "{out}"]}}}
```

### First subject, build 8a (numpy only; the engine has not run it)

From the run of 2026-12-11 (`head_subject1_skin_2`), against the colour head.bake made:

| | head.bake | skin.base |
|---|---|---|
| real texture (share of skin) | 0.21 | 1.0 |
| bands per 100 texels (cheekbones, cheeks, neck) | 0.49 to 2.21 | 0 to 0.25 |
| shine left | 0.083 | 0.032 |
| face to neck | 4.9 | 0.8 |
| pinning residual (landmarks, mean) | 12.9 px | 1.7 px |

Known: the middle of the face is the portrait's own colour (warmer and darker, its contour make-up), against even base
skin round it (8b: K9 and K10); MakeHuman's ears differ in shape from the template's, so the base on the ears comes in
patches; the hands of the first subject's body are lighter than the face by about 12 (build 8e).

## Build F (block B): layers, relief, states, the pack

| Operation | What it makes |
|---|---|
| `skin.layers` | the skin split into pigment (melanin, blood, shade by optical density), regions with their own blood, features, make-up apart from the bare face (`skin_bare.png`, `skin_made_up.png`, `skin_makeup.png`) |
| `skin.relief` | pores at the spacing measured on the portrait (a tiling normal picture and a mask by region; `pores.sheet_mm` gives the tiling), six wrinkle sets from how each shape squeezes the skin, thickness through the head, roughness by region |
| `skin.states` | flush, pallor, sweat, tears, grime, bruise, sun: where each shows (`skin_states_a.png`, `skin_states_b.png`) |
| `skin.pack` | the tier's pictures packed into a copy of the head's file, named in the `Skin` material's extras with what drives them (docs/KIT.md) |
| `skin.profile` | human, synthetic or as made (what the relief and states do) |
| `skin.body` | the joined figure's body moved onto the head's tone in pigment terms (the person's head's skin asset by default) |

The principal tier's pictures come to about 203 MB uncompressed; its budget is 256 MB (raised from 64 by the owner's
ruling in build F). `skin.gate` draws a packed head with the engine kit itself.
- K18: the lacrimal line and the eye blend ride in the head's file (docs/HEAD.md). K9 (the sides) is not built: it
  needs the picture model on the graphics card.

## Build R, block R2: the skin holds

**The black pack (R2.1).** The kit's skin shader gave the engine a transmittance depth of the material's depth times the
thin picture, so zero wherever the picture is 0 (most of the face). Godot's skin transmittance divides by that depth;
under any light without shadows (the `skin_soft` preset's fill and rim) it divided by zero and the whole skin drew black.
The kit's own studio light (`kit`, one light with shadows) hid it. Found with `skin.gate`'s probe (below): the packed
head drawn with each of the shader's inputs switched off in turn drew well under `kit` every time, and drew 98% black
under `skin_soft` unless the thin picture was set white, and black again with the depth set to 0. Now the depth is the
material's own and the thin picture sets how much light passes (the colour's strength), as the engine's own material
does. Test: `tests\test_buildr_skin.py` (the shader's depth line, the black fixtures, a probe of one packed head under
`skin_soft` when the engine is here).

**The probe.** `skin.gate` with `probe: [{name, set: {shader parameter: value | "null" | "white"}}]` draws the packed
head's front and cheek (or the set's close-ups named in `probe_views`) once per variant, puts every parameter back
after each, judges R0.2 on each still and nothing else, and leaves the asset's gate record alone (`<run>_probe`).
`set: {"makeup": 0}` draws the bare face from the same pack.

**The Skin set** draws under the kit's preset, `kit`, as the Head set does (skin colour is judged under one named
light). The hand beside the face is framed on the middle of the whole hand (wrist to the middle finger's last joint).
On the joined figure the clothing is black cloth: black is not judged on `neck_join*` and `hand_beside_face` (clipped
white still is); the skin there is judged by the tone pair and the head's own close-ups. New reads
(`polysmith\skin\look_skin.py`): the light through the ear (ridges of redness standing over 20 levels above the skin
round them, over 0.5% of the lit ear fails: the first run's red line, 1.1%); one tone face to hand under one light
(CIE76 of the lit skin's medians, over 6 fails: the first run's pair, 7.1); near white on skin.

**Make-up from the portrait (R2.2, K11).** Block R1 took the liner and lashes off the lids, so the head's sheet carries
no eye make-up. It is read from the portrait itself (its light out): round each eye, the shadow over the upper lid,
the liner at the lash line and the line under the eye, each as a ratio per channel in linear light to the skin under
the eyes and a strength (how far it departs, CIE76, over the skin's own spread), the eye openings and brows never
read. It is laid with the head's own lids (`upper_lid`, `eye_shadow`, `lid_margin`): the skin under it times its ratio,
its brightness held at or above a floor (shadow 0.22, liner 0.2 of the skin: never a black ring), the liner one band softened over the lid points' spacing, its colour
taken toward grey. A texel-by-texel read of the portrait laid on the sheet was tried first and is kept only for the
lips: the head's open eyes do not lie where the portrait's do, and the portrait's lashes and irises smeared over the
lids (`skin_portrait_sheet.png` beside the stage shows it). The lids' hard-edged pale patches (left by the bases under
them) are carried in from the skin round the eyes first, the fine texture kept, on both faces. The lips take the
portrait's own colour where it sees them squarely (0.85). `makeup: none` still puts the bare face on the head; the pack
carries both, and the kit's `makeup` number moves between them.

**Shine.** The rule's roughness by region is now what the material draws (the kit reads the material's own roughness
picture; the packed rule alone was never drawn), the head's own fine variation kept round it, and the regions lifted
into a living range (forehead 0.52, nose 0.48, cheeks 0.62, lips 0.42, the rest 0.6; never under 0.4).

**One tone (R2.3).** `skin.body` moved melanin and blood but not the shade the split also gives brightness to; on a
figure darker than the head it took the hands' light texels past white (71% of the first subject's hand skin at 255,
the hands from 23 to 35 CIE76 off the head). It now moves all three, eases over the skin's edge and never past what a
texel holds: on the same hand picture, 23.3 to 1.3 off the head, near white 0 to 0.02%. `hands.paint` (the body lane)
has nothing of skin.body's left to mend.

**Weight (R2.5).** `skin.weigh` and `skin.pack` weigh the pictures as the card holds them (the engine's importer
compresses each: BC7 or ASTC 4x4 for colour, BC5 for a normal map, BC4 for a mask, a third more for mips), each
picture's size said, against the tier's budget (256 MB for a principal person). Polysmith writes no KTX2 itself: no
encoder is in its environment.
