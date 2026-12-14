# The head (section 5.1 of the plan)

A head is made from three things: a **portrait**, a **likeness target** (a head-and-shoulders model made from that portrait,
stage H1) and, to join it, the person's **rigged body**. `head.new` takes all three into one asset (`kind: person`). The
target is only a target: the mesh that ships is a template head with clean loops round the eyes and mouth, sockets,
eyeballs, teeth, gums and a tongue.

## The template

ICT-FaceKit light (MIT, `templates\ict_facekit\`): 26,719 vertices in fixed parts (face, back of the head and neck, mouth
socket, eye sockets, gums and tongue, 32 teeth, eyeballs with irises, lashes, and three see-through overlays that are kept
but not exported), 53 expression shapes and 100 identity shapes. It is read once into `local\cache\templates\ict.npz`. Its
UVs give each material its own unit tile.

MakeHuman's head (CC0, `templates\makehuman\`, `polysmith\head\template_mh.py`) loads as the second template:
the base mesh (hm08, from the MPFB2 add-on's own data, fetched pinned; the system-asset pack has none) cut below the neck,
the eyes, teeth, tongue, lashes and brows fitted to it by their `.mhclo` files, and the 52 face units carried onto every
proxy through the same binding (offsets kept at their rest scale: the jaw's opening stretches the teeth's height
reference, and rescaling threw the teeth past the chin). It has no mouth socket and no eye sockets: a dark bag round the
teeth and tongue and a dark cup behind each eye are made for it. Its one mesh per eye stands for ICT's inner ball (no
cornea). The stages take a template's own parts; `head_steps.bat mh ...` runs them on MakeHuman's head.

## The stages

| Stage | Operation | What it does | What it says |
|---|---|---|---|
| H2 | `head.landmarks` | MediaPipe's 478 face points (Tasks API, the model in `templates\mediapipe_face\files\`) on the target, drawn by Polysmith's own renderer from the front and both three-quarter views, then cast onto the triangle under each; the portrait's own points; the template's points once, kept in the cache (its lid and inner-lip points placed by geometry on its own opening edges) | points found per view, pairs usable, pictures with the points drawn |
| H3, H4 | `head.fit` | similarity on interior points; the template's identity shapes fitted; the skin fitted with a Laplacian smoothness term, five stages from stiff to loose; lid rims, inner lips, nostrils and ears masked; the nose's base (within 0.22 of the eye distance of its landmarks) pulled to the target only softly and then carried as one piece (an affine map fitted to how its outer ring moved), going over to the wrap's own result through a blend of shape (Laplacian coordinates, the edge held) over the next 0.16: pinned vertex by vertex the wings went inside the nostrils' inner walls; the skull kept as the template's where the target shows hair, then (build 2d) drawn in under the hair: the hair's outermost surface found along each scalp vertex's normal (the hair the hair lane split from the target, read only, else the fit's colour mask; a surface counts only where it faces out as the skin does, so the inside of a model open behind is never hair), and where it lies less than 3 mm over the skin the skull is drawn in smoothly (the wrap's Laplacian) to 3 mm under it, never inside the aligned template shrunk by 12% about the skull's middle, the face (and below the eyes the cheeks and jaw, skin less than 75 mm behind the eyeballs' centres, even under hanging hair), the ears, the hairline's band (eased in over 12 mm) and the neck's front held, the neck behind drawn in down to 110 mm under the eyes; after the carry, so no other part moves (`skull: template` keeps the old way); eyeballs, teeth, gums and tongue carried rigidly | landmark error as a share of the eye distance, after each stage; distance to the target (real millimetres); the masks; `under_hair`: the share of scalp vertices (ears left out) the hair lies under by more than 2 mm, how deep, before and after the draw-in, and `under_hair.png` (the head coloured red where the hair is under its skin, blue where it is over, from five sides, the target's hair below) |
| — | `head.delight` | route `rule`: the broad light on the portrait's skin measured by a wide mask-normalised blur and 70% of it divided out (route `comfy`, the `picture.delight` ability, has no workflow yet) | the light's spread before and after; a before-and-after picture |
| H5 | `head.bake` | the portrait projected onto the template's UVs by facing weight, softly gated to its skin; nothing from inside the portrait's eye openings (grown by 2.5% of the outer corners' distance: its eye whites were painted on the lids); where the portrait cannot see, its own skin carried in from the nearest it does see (a normalised blur, finest first), and the target's texture kept only far from anything seen or where it is not skin, moved toward the portrait's colour at the seam; the target's fine relief (a third of it, capped at 0.8 mm; none on the nose's base, faded at its edge) as a normal map; a 3:2 sheet with the face's tile at full size (2048 for principal and film) | share from the portrait, the portrait camera's error in pixels |
| H5b | `head.skin_detail` | pores, fine lines and slow unevenness by rule, in 3D on the template's neutral face, masked off lips, lids and brows; roughness from curvature and region; off for crowd and named heads | strength, roughness range |
| H6 | `head.eyes` | lids seated on the eyeballs; each eyeball moved back (half a millimetre at a time, at most 4 mm) until the template's own blink covers it; the iris colour sampled from the portrait, its size too (its width against the eye's corners there, as a share of the ball's radius held to 0.42..0.52: build 2b, P5); each eye its own node | the eyeballs' moves, the iris colour and size |
| H7 | `head.mouth` | the teeth checked against the template's own gap to the upper lip, moved back if they would show through | the gap (millimetres at real size) |
| H8 | `head.shapes` | the template's shapes carried (the fit's turn and scale, then each neighbourhood's change of size); browInnerUp and cheekPuff summed; tongueOut and the 15 visemes made by rule; each blink checked by looking (the eyeball's pixels from the front) and lengthened if it falls short (only what is opaque covers: lash cards and the lids' shadow do not) | ARKit names present, rule-made shapes, the checks |
| H8 (build P) | `head.shapes` | the teeth's rows placed by the lips' line (`shapes.rows_by_lips`): each row behind its own lip's edge at rest; in jawOpen each lip put back off its row and the row brought toward the opening by what is lacking (a rig's cheat, said); mouthClose kept as jawOpen's counterpart | millimetres for each, the share of the open mouth each row shows across |
| H9 | `head.lod` | the close-up head as it stands, and the gameplay head made from it by half-edge collapses onto vertices it already has (quadric error plus how differently the two ends move in the 14 gameplay shapes; lid rims, lips' margins, texture seams, part and material borders, lashes, the lids' shadow and the pupil kept): every shape and the texture carry over exactly. Starting targets: skin 4,000, each eye 640, teeth 1,000, tongue 700 triangles | triangles per mesh before and after, the gameplay shapes, a picture of both levels at rest, jaw open, smile, blink |
| B2, B4 | `head.join` | collar from the body's Neck and Head joints, low (0.15 of the way, into the clothes; never raised: a short neck is lengthened from the throat down, at most 1.8 times, to reach it); the head scaled by a 63 mm pupil distance and levelled (its eye line's tilt and its turn against the shoulders' line taken out, about the chin); placed by proportion (build 2b): the chin at the body's shoulder tops plus a share of the body's own stature (its own crown, hair left out), the share inside the profile's chin band and as near the body's own crown as that band allows (the body's own chin and the 10 cm over the Neck joint only reported; `placement: chin` keeps the old way for tests), the collar lowered, never the head raised, if the chin would come within 3 cm of it; neck front on neck front; below the throat the neck eased onto the template's own (head.fit's aligned template, before the wrap pulled it toward the target's hair or collar) and stretched from its waist; the neck's open foot brought down to the collar all the way round (the template's is cut on a slant, its back centimetres higher; the drop spread up the back of the head, the face held), the collar's band put on the body's neck section and the rest of the neck following by a smooth (harmonic) displacement, the trapezius drawn in by a smoothed pull, never vertex by vertex onto a section (that folds the surface into a ridge); colour matched fully to the body's neck at the collar, fading by the jaw, and the target's hair painted on the neck repainted as skin through a soft score, the surrounding skin carried into each patch (its own light and shade) and laid on feathered; weights by match and fill (the body's hair never a source); Eye_L and Eye_R bones. The shoulders: the body's own hair found by colour, grown over the mesh from its scalp, and left out of every measure of its neck; across, the head centred on the Neck and Head joints; a neck that flares from the throat (narrowest ring in its upper half: MakeHuman's) kept whole and drawn in to a tube (at most 1.15 times the throat) instead of being cut at the throat and stretched; the body cut 1.5 cm above its shoulder joints within 30 cm of the neck (the arms untouched), its hair over its front taken off, and a yoke made over the cut: from just inside the head's neck (1.8 cm above its foot in front, 3.6 cm at the sides and behind), out and down to the body's outer surface, steep by the neck and flat by the shoulder, resting on the body's own clothed surface (the hair's only where it is the only surface), never inside the neck's own widening (kept), its edge tucked 2 cm in and down into the body, in one colour of the body's own clothes (one point of its texture, its own material) and weighted from the body's nearest skin or cloth; the head's neck kept as it is under the yoke, drawn in only where it would stand through it. Blender takes those faces off (matched by where their middles lie; if fewer than half are found it cuts flat at the collar instead and makes no yoke), joins the yoke into the body's mesh and puts it together, keeping the body's mesh, skeleton and motions | collar, scale, weights matched and filled, unweighted vertices; the body's hair, the shoulders' cut and the yoke |
| H10 | `head.gate` | the Head set (`gate\head_sets\head.json`, 1920 x 1080), then the head on its body under the first game light preset in `local\gate_lights\` | shapes by name, the shape checks, the likeness error against the portrait (the first run sets the mark) |

## What the head's .glb carries (export)

- **Eyes.** In this template the iris material is a whole inner ball (sclera, iris and pupil painted on it) and the sclera
  material the outer shell, with the cornea's bulge at its front. The eye's centre is a sphere fitted to the inner ball
  and its forward is the template's +Z turned by the eyeball's own rigid turn (the vertices' mean is not the centre, and
  the outer shell's farthest points are at its back). The inner ball's map is made by rule: white sclera, an iris 0.42
  of the ball's radius (a 6 mm disc), a pupil 0.36 of the iris, a soft limbal ring; the pupil is a hole into the ball,
  so its tube and the ball's far side are painted black and the material is double-sided. The kit winds the inner ball
  both ways: every eyeball face is wound outward and the balls' normals are their radii. The outer shell is opaque wet
  sclera, its front cap (just wider than the iris) a clear cornea.
- **Lashes.** Strands and their cut-out made by rule across the kit's lash cards (dense on the upper lid, sparse on the
  lower); without them the cards draw as solid strips. A card's segments, root to tip, sit in thin bands of v with
  unused texture between them (six bands a layer, the root nearest the eye; the layers are found from the geometry), so
  each lash is drawn across a whole layer, about 0.15 mm wide: drawn inside one band each segment got its own dash and
  the lashes read as speckles.
- **The lids' shadow.** The kit's eye occlusion sheet is carried in the Head mesh (so it moves with the blink) with a
  see-through map made by rule from its geometry: darkest at the sheet's edge, where it meets the lids, gone 2 mm in.
  The lacrimal fluid and the eye blend are still left out (they need the engine side's own shaders).
- **The mouth's inside.** Teeth, gums and tongue, and the mouth's socket each get a map made by rule: their colour
  darkened by how far behind the front teeth each point lies (near black 35 mm back), as the inside of a mouth is in
  any light. Without it the open mouth's inside is lit like the face. A second map goes with it (glTF's occlusion in
  red, roughness in green): no ambient light and a fully rough surface where no light reaches, because a dark surface
  still takes the ambient light and still shines (at a grazing angle almost as a mirror does).
- **The pupil.** The same second map on the eye: the pupil, its tube and the ball's far side (all of its back half)
  take no ambient light and are fully rough, so the engine's light does not turn their black into a grey disc. Each
  map's islands are carried a few texels past their edges, so a filtered lookup at an island's edge does not pick up
  the empty sheet between islands (the pupil's own patch has an empty middle).

Every head stage keeps the head's whole state in `head.npz` (positions on the template's topology, shapes, eye centres)
and its sheets as PNGs, and writes its `model.glb` from that: meshes `Head`, `Eye_L`, `Eye_R`, `Teeth`, `Tongue`, shapes as
morph targets named in each mesh's `extras.targetNames`.

## Where it stands

2026-12-10: the whole chain runs on the first subject. Measurements pass. The look failed on dead eyes, the open mouth's
inside and the seam at the collar.

2026-12-11: those three are fixed in the export and the join (above), checked in Polysmith's own renderer on the subject
and waiting for the engine's look; H9 (`head.lod`) and `phase2_test.bat` are built. MakeHuman and a ComfyUI delight
workflow are not. The plan's Phase 2 Done note has the details.

## Methods and licences

Written here from published ideas, each with its ledger entry and patent look: `polysmith_head_fit`, `polysmith_head_bake`,
`polysmith_delight_rule`, `polysmith_skin_detail`, `polysmith_head_shapes`, `polysmith_head_lod`; the weights follow
`robust_skin_weights_transfer`. Tools: `ict_facekit`, `mediapipe`, `blender`, `godot`.

2026-12-11, third session: the gate's run `20261210-231041_head` still failed on the open mouth, the shut lids, the
collar and the pupil and lashes. Found and fixed: the blink check counted the lash cards as covering the eyeball (13%
and 26% of it showed through the shut lids, which the check called 0%); the mouth's and pupil's dark parts were lit by
the engine's ambient light and shine; the lashes were drawn across the cards' bands instead of along them; the neck's
foot at the back stopped 8 cm above the collar and the ring-by-ring conform folded it into a ridge; the repaint was a
hard mask in one flat colour. The gate now also draws each part alone and the whole unlit for the shapes that break,
and records every material as the engine loaded it (`parts\`, `materials_loaded` in `judged.json`). MakeHuman's head
loads; the stages do not run on it yet.

Later that night (run `20261211-005451_head`): blink, lashes and the neck's seam passed the look; the neck was too long
and thin, the mouth and pupils grey from the key light (no shadow reached that small), and a pale dot in each pupil was
the eye socket's lining inside the deepened eyeball. Each is fixed in code (the plan's Done note) and waits for the gate.

2026-12-11, fourth session (runs `20261211-042513_head` ICT and `20261211-043316_head` MakeHuman, and the unjudged
`20261211-045003_head` and `20261211-045440_head` after them). ICT's neck read long because the body's long hair hung
round its own neck and over its shoulders: one flat cut at the collar left a box of hair stumps standing round the new
neck, and the body's real shoulders were under it (with a shirt in front, and nothing but the hair behind). Fixed by the
shoulders' cut and the yoke (above). ICT's nostril rings were the fit, not the bake: the target's wing landmarks lie up
to 8 mm inside the template's, and each wing was pulled inside its nostril's inner wall (fixed in head.fit); the brown
patch round them was the target's smear where the portrait cannot see, met along a hard line (fixed in head.bake, with
the eye whites painted on the lids). MakeHuman's white rim and glassy ring were its made eye cups (a half shell at 1.15
times the eyeball's radius, in front of its lid skin), its grey patch by the nostril its made mouth bag through the
cheek, its pupil through the shut lid a fold in the closed lid that the blink check counted as covering (it now counts
only faces toward the camera, as the engine draws the skin one-sided); its brow cards are left out (the portrait's
brows are painted on), its own lash picture cut higher. Checked in Polysmith's own renderer; waits for the gate.

2026-12-11, build 2b (proportion). `head.shapes` now sets the eyes at rest by what shows from the front (the template's
lid points sit on the lid skin, millimetres outside the opening): the upper lid over the iris's top tenth, then, where
the opening is taller than 0.38 of its width (white under the iris: a stare), part of eyeSquint moved into the rest
pose (at most 0.8), then a little more of the blink (at most 0.35 in all); each shape keeps the rest, so a full blink or
squint is where it was. Its checks add the eyes at rest (opening 0.28..0.40 of its width, no white above the iris) and,
for build G1, `folds` (skin turned away from a front camera, at most 0.3% of the face's pixels, the ears left out: the
nostril flaps, MakeHuman's lids) and `inner_parts_showing` (teeth, mouth and eye linings seen outside the mouth's and eyes' openings
at rest: MakeHuman's shards and grey patch). On the first subject: openings 0.448 and 0.518 before, 0.379 and 0.378
after; folds 0.29%; inner parts 0 pixels. The gate's side of the build (proportions, the ruler, the portrait beside
the stills, the weight) is in `docs\GATE.md`.

2026-12-11, build 2d (the skull under the hair). `head.fit` measures how far the generated hair lies under the fitted
skin and draws the skull in under it (`polysmith\head\under_hair.py`, ledger `polysmith_head_under_hair`). Measured
with the hair lane's split, ears left out, share of scalp vertices with the hair more than 2 mm under the skin, the
template's skull against the drawn-in one: the first subject 0.031 and 0.029, the braided 0.10 and 0.007, the wavy
0.027 and 0.024 (what is left lies 20 mm and more under the skin, under the floor). The landmark error is the same
either way (the face is held); the crown comes down 1.1 mm on the first subject, 4.1 on the braided, 2.7 on the wavy.
The rough measure the build was cut from (nearest point, 51% on the wavy subject) took the inside of a model open
behind for hair lying under the skull: the wavy subject's generated model has no back to its head, and most of her
bare head in the engine is where it has no hair at all (the plan's Done note has the rest). Distances in `fit.json` were
in the generated model's own units, not millimetres: now real millimetres.
The owner's run of `skull_2d.bat` (2026-12-12) showed the first subject's jaw folded (`folds` 0.62%): the scalp's line
let the cheeks under hanging hair be drawn in. They are held now; on the fits alone folds 0.16% (0.17% with the
template's skull), and the hair under the skin by more than 2 mm 0, 0.7% and 0.2% on the three subjects.

## Build F (block A): the eyes at rest, the ears and neck, the brows

- **The eyes, measured from the file** (`polysmith/head/eyes_match.py`, in `head.gate` and `head.shapes`): each eye's
  opening (the share of the iris the lids leave open), the white above and below the iris in millimetres, and its gaze,
  found by rendering the eye with its iris drawn as the export paints it. Limits: openings within 0.10 of each other,
  no white above 0.2 mm, gazes within 3 degrees of each other and of straight ahead.
- **The eyes, made to match**: `head.eyes` turns each inner ball until its painted iris looks where the eye looks (the
  template's right inner ball carried the shared iris map about 10 degrees outward), then turns both eyes onto a point
  1.5 m ahead; `head.shapes` sets the lids at rest from the portrait's own cover of the iris and matches the two sides.
  The export's eye axis comes from the outer shell.
- **The ears, jaw and neck** (`polysmith/head/leftovers.py`, in `head.gate`): judged against the fitted template by local
  similarity (limit 6 mm), their colour against the cheek (no more than 3% of their texels more than 25 apart in CIELAB),
  and the relief's torn steps (no more than 1.5 per 100 neighbouring pairs past 14 degrees). `head.fit` carries the
  template's ears as one piece (the old box caught 16 vertices of one ear); `head.bake` keeps side hair and deep shadow
  off the ears, jaw and neck, gives what it cannot carry the face's own colour, lays the brow's relief whole or not at
  all and feathers the relief's edge over 2 mm.
- On the first subject, on the processor: the old head fails by name (gazes 9.4 degrees apart; ears 34 mm off; 96% and
  57% of the ears' and neck's texels off-tone; relief torn at 2.9 per 100); the new chain passes each (2.3 degrees,
  0.6 mm, 0.08% and 0.04%, 0.0). Not run: the engine's stills of it (`finish_test.bat`).
- **The wet edge of the eye (K18)**: the template's lacrimal line and eye blend are in the head's file, the line wet and
  pink (`Lacrimal`), the blend a soft skin-toned film (`EyeBlend`), both see-through, so the eye measures leave them out.

## Build R (block R1): the head is the portrait

- **The stills judged as pictures** (`polysmith/head/look_head.py`, in `head.gate`; `head.judge` judges any head-set run,
  or any folder of stills such as the engine kit's, again without drawing). On the engine's front, both three-quarters,
  the eyes' close-up and the smile, beside the portrait, after MediaPipe finds the face in each: skin clipped to white
  (over 2% fails) or at black (over 5%); the face's outline against the portrait's after aligning on the eye corners
  (under 90% overlap fails); width to height, jaw to cheek, nose to lip, lip to chin each within 8% of the portrait's;
  the forehead's and lips' colour and the cheek's hue in CIELAB, the lightness taken against the cheek so the scene's
  light is not judged as the face (limits 12, 14 and 12); the band round each eye against the cheek, no more than 12
  lightness units darker than the portrait's same band (the black ring); the iris found in the pixels (coloured, neither
  the white of the eye nor black): the two eyes within 0.08 of each other across their openings and 0.15 from lid to lid,
  each within 0.10 of the portrait's, its chroma at least 0.55 of the portrait's, and the white shown no more than 0.15
  over the portrait's share; hard colour steps on the skin longer than 20 mm that are not a feature's edge (the patches,
  the seam). Each fails by name. Written in the head's own lane; to be folded into the shared helpers of R0
  (`polysmith/look/`) when they exist.
- **The shape from the portrait first** (`polysmith/head/fit_portrait.py`, `head.fit` `route: portrait`, the default;
  `route: target` keeps the old fit). Traced first: the generated model itself is long and narrow (its own landmarks,
  drawn from the front with no perspective, give a face 0.74 as wide as it is high against the portrait's 0.85, the jaw
  0.50 of the cheeks against 0.75), and a camera of any focal length makes it narrower, not wider. The route: a pinhole
  camera (its distance solved) and the template's 100 identity shapes fitted to the portrait's own points, each landmark
  and its mirror twin held near mirror-true; the generated model moved across the view by a thin-plate spline to the
  portrait's proportions (never in depth, faded out behind the ears, at most half an eye distance); then the wrap as
  before, its two freest steps left out. It reports the focal-length test (the fit held at set camera distances).
- **Shells kept inside** (`fit.put_back_inside`): a socket carried through a large wrap that is not at least 1.5 mm
  behind the fitted skin goes back to 2 mm behind it (the second template's black shards under the eyes and round the
  mouth).
- **The colour settled** (`polysmith/head/bake_settle.py`, the last step of `head.bake`): the portrait's weight feathered
  over 15 mm; a broad base skin from what the portrait sees as skin, which the bare scalp (the generated hair's colour is
  no longer painted on it) and the side rule's old flat fills take, feathered over 7 mm; within 3 mm of each eye
  opening's rim the colour comes from the skin 3 to 7 mm out (no liner, lashes or eye on the lid's edge); the nostrils'
  inside dark. `head.skin_detail` makes the nostrils' inside matt; the eye's occlusion overlay is lighter (0.30 to 0.45).
- **The light**: `head.gate` draws under the engine kit's own presets by name (`kit`, the default; the kit's
  `polysmith_look_presets.json`), the gate's and a game's presets as before.
- **Second pass (2026-12-13).** `head.bake` pins the portrait to the head (a thin-plate warp from where the head's
  landmarks land in the portrait's camera to the portrait's own, at most 5% of the face's span: the lips' colour had sat
  17 px off), blends portrait and the rest by two bands of detail (the broad colour over 12 mm with the rest's moved to
  the portrait's first, the fine detail over 2 mm), and takes the lips' inner edge from the lip beside it. The eye's white
  is 0.80, not 0.93. `head.shapes` takes each vertex's ring size as the mean of its own and its mirror twin's, so a
  symmetric shape stays symmetric (the open jaw had pulled to one side). The head set's key light casts one sharp,
  softly filtered shadow cascade (`gate_head.gd`). For a template with no identity shapes, `head.fit` no longer holds the
  lids and inner lips to the template's own shape (their landmarks hold them); a thin-plate warp before the wrap was tried
  and taken out (it tore the second template's mouth open).
- **Third pass (2026-12-13).** On the portrait route the outline's points hold the face's width in the wrap (at the
  contour's weight) and every landmark weighs four times the surface (the wrap had drawn the face back in to 0.77 of its
  height; now 0.82 as geometry, the portrait 0.85). For a template whose sockets were made for it (the second), the
  teeth with their gums and tongue are moved straight back as one piece until nothing of them stands before the
  forward-facing skin (at most 8 mm), then its mouth bag is made again from the teeth's bounds and each eye cup behind its
  eyeball, the template's own recipe; only forward-facing skin counts (against the lips' inner side the teeth had stood
  "in front" and were pushed out through the lips).
- **Three views (R1.2, 2026-12-13).** `head.views` makes the portrait's person seen from both three-quarters and in
  profile with the picture.edit ability (one job a view through the card lock, about 30 s each), and finds the face's
  points in each. `head.fit`'s portrait route then fits the template's identity shapes to the portrait and the views at
  once, each picture with its own camera (which way each head turns is read from the picture, both sides tried), and the
  depth the portrait cannot see comes from that identity fit, not from the generated model (`views: none` keeps the one
  view). On the first subject the landmark error fell from 0.09 to 0.04 of the eye distance. A template with no identity
  shapes (the second) keeps the one-view route. On the second template each eyeball is placed against its own eye's
  fitted landmark ring (the template's offset, turned and scaled as the alignment), then kept behind the skin, and
  `head.eyes` only pushes the lid vertices within the opening out over the ball.


## Build P, the pass after P0: the nose and the portrait's hair

- **The nose's base** (`head.fit`, portrait route): carried as one piece from the template as it ships, mapped onto the
  skin round it, not from the identity fitted to the portrait. The identity's base was melted (the wings round open
  rings, the nostrils open to the front in every still and a dark spot by one wing in the bake). With the template's
  own base the nostrils sit under the tip, nose to lip passes on the unlit still, and the dark spot is gone. The
  landmark error of the fit rose (0.047 to 0.058 of the eye distance): the portrait's nostril points are no longer
  followed point by point.
- **The portrait's hair is not baked** (`head.bake`): inside the face's oval, pixels whose colour no skin has (CIELAB
  b* under -2, or L* under 22) outside the brows, eyes, nose and lips are left out of the portrait's weight; the dark
  hair framing the first subject's face lay on its sides.

## Build Q (2026-12-14)

`head.fit` takes `cranium` (settle, the default: a skull standing over 1.08 of the face's length above the eyes is brought to the eyes' half way; template leaves it) and `hair_asset` (the hair asset whose split it reads). Before the skull is drawn in under the hair, the target is laid on the fitted face by one similarity, and the floor is the template's skull at the fitted face's size. `head.shapes` shuts the lips at rest (`shapes.seal_lips`) before the rows are placed. `head.bake` carries skin without rings and never make-up, eases a made fill on the sides, and keeps what is not skin round an eye to the lids. The eye's shell and inner ball share `SCLERA_WHITE`; the lids shade the eye broadly. The first subject's numbers are in `docs\BUILD_CLOSE.md`.

## Build Q2 (2026-12-14)

`head.shapes` carries every shape round the mouth at one size (`shapes.mouth_one_size`: the skin's median ring size
round the lips, whole within 0.7 mouth widths of the lips' inner line, each point's own again by 1.2; the mouth's
lining takes it whole). A fit leaves the rings on the lips' inner line stretched and crushed side by side, and the
open jaw tore the lower lip off its teeth. After the rows are placed, `shapes.lining_behind_skin` keeps the lining and
the gums 1.5 mm behind the skin that covers them in jawOpen (read wholly and 0.6 open; points on the lips' line are
left; the teeth are not touched). The checks gain `mouth_inside_showing`: lining or gum seen outside the lips' line on
jawOpen, viseme_aa and viseme_oh (12 pixels of a front view at most). The answer says each under `teeth_rows`
(`mouth_at_one_size`, `lining_behind_skin`).

The kit's cornea shifts what lies behind it by a length at the eye (`refraction_m`, set by the person script to a
sixth of the eyeball's width), not by a share of the screen: from a gameplay distance the old shift read the lids and
the cheek, and the eyes drew as blanks.
