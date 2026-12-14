# Hands, weights and the whole person (sections 5.3 and 5.4 of the plan)

A person asset (`body.new`) holds a body as stages: rigged or not, from generation (B1) or from anywhere. Its head is made
in its own head asset (Phase 2) and only read from there; its hair comes from the hair lab (Phase 3). Every stage keeps
the body's skeleton (the shared Mixamo-named layout) and its motions unless a stage says otherwise.

## Hands (5.3)

| Stage | Operation | What it does | What it says |
|---|---|---|---|
| N1 | `hands.find` | the wrists from the body's skeleton (Hand, ForeArm, the finger joints); with no skeleton, from the mesh alone: each arm's far end, and the narrowest section 6 to 14% of the height back from it | each wrist, the route, the fingers found |
| N2 | `hands.graft` | the body cut 4 mm past each Hand joint (only the piece joined to the hand and carried by that arm's bones; hair or a hip past the plane stays); MakeHuman's CC0 hand (base mesh hm08, its default rig and tested weights, `templates\makehuman_hand\`) placed by one similarity on wrist, knuckles and thumb base, then each finger bone turned and sized onto the body's own finger bone through the template's own skinning (so the body's skeleton is kept exactly); the template's forearm stub cut 6 mm further on, its open edge shaped to the body's wrist section angle by angle and the change eased out over 3.5 cm; the two loops bridged in the hand's material; the template's weights renamed onto the body's bones (wrist and metacarpals to Hand, finger1 to the thumb ... finger5 to the pinky) and eased into the forearm's own over the stub | the cut, the template's scale, the knuckle fit (metres), each finger bone's turn and size, a warning past 40 degrees, triangles, a picture of both hands |
| N3 | `hands.skin` (also inside the graft) | MakeHuman's CC0 skin picture under the hand's own UVs, re-toned so its median is the body's own skin there (the generated hand's skin-coloured pixels, else the forearm's); both hands on one sheet (left half, right half). `"hands": "as made"` on `body.new` keeps a glove or gauntlet | the tone's source, the gain |
| N4 | `hands.poses` | relaxed, fist, point, grip (small, medium, large), flat, spread: curl angles per finger bone measured from straight (so a pose is the same whatever the rest pose's curl), spread from the middle finger, the thumb across the palm; axes from the body's own skeleton (along the hand, across it, the palm's normal); written as clips `Hands_<pose>` and as `poses.json` | each pose measured: fingers crossing, volume lost at the knuckles |
| N5 | `hands.gate` | the Hands set in the engine (`gate\body_sets\hands.json`): fist, point, grip and spread of each hand from the back and the palm's side; relaxed hands in the walk | the same measurements first; the stills wait for a look |

## The body (5.4)

| Stage | Operation | What it does |
|---|---|---|
| B1 | `generate.model`, `mesh.tidy`, then `body.new` | the body made and tidied (Phase 5's operations), taken in as a person |
| T1 | `body.new` (take-in) | the body measured as it arrives, its own hair left out (head.join's own hair finder): its shoulder tops' share of its stature (0.80 to 0.86), the neck it will have (a true-size head's chin, 0.1325 of stature under its own crown, over the shoulder tops: build 2b's 0.025 to 0.065), its own head's chin and height (said only: that head is replaced), how much of its neck and shoulders its hair covers, and what sticks out of it or carries weights across it. Said plainly; failed only by the profile (`proportions`: realistic, heroic, as_made) |
| T2 | `body.proportions` | the shoulders (each Shoulder joint and all under it) and the neck (the Neck joint and all above it) moved at rest into the profile's range, at most 4 cm a joint; the skin follows by its own weights, each moved joint's inverse bind matrix is made again and its translation tracks are shifted by the same move, so every motion is kept (checked: the rest written binds within 0.0001 mm of the rest meant; a frame of the walk moves every vertex by exactly its rest move). Planned, moved and measured again up to three times (a shoulder top rises only by its weights' share of the joint's move) |
| B2 | `body.join_head`, `hands.graft` | the head asset's head on this body at the collar by head.join's own steps in its order (polysmith\head\join.py: build 2b's placement by proportion, the body's own hair left out of every measure and taken off the shoulders, a yoke, tone, weights by match and fill, eye bones); the head asset is only read and its head's weights are never made again. A body clear at take-in (T3: its hair at most 3% of its neck and shoulders) keeps its own shoulders: no hair taken off, no yoke |
| B3 | `body.atlas` | one sheet: unskinned (before a rigger), RPG_Forge's proven sheet (`polysmith\body\atlas.py`, copied); skinned, the Body mesh's materials put together and the head's kept. Columns by role (head 3, hands 2, the rest 1, times the square root of each surface); at most twice as wide as high |
| B4 | `body.rig`, `body.rig_compare`, `body.weights_transfer` | a rigger's skeleton and first weights carried onto our own mesh by match and fill (`polysmith\body\weights.py`, after Abdrashitov et al. 2023); route `comfy` (Make-It-Animatable or UniRig, RPG_Forge's proven request, sent only with `send: true` when the card is free) or `file` (SkinTokens, Puppeteer, any tool: no ComfyUI node pack is known for those two). The comparison carries each rigger's result onto the same mesh and measures each in the body set's poses and the fist; the least loss wins. Any other surface (loose clothing, a hair shell, an accessory) is weighted from the body the same way |
| B5 | `body.weights` | the template parts (the hands; the head) held; a band round them solved smoothly; a light Laplacian pass; measured before and after in the body set's poses and kept only if no joint loses more. `refine: true` adds pose-interpolation smoothness (written from the PIS abstract): off by default (below) |
| T5 | `body.roughness` | roughness by region, not one material for the whole body: each face of the body's own materials by rule from its colour (skin by head.join's skin test 0.55; hair, the take-in's hair colour, 0.60; leather, dark and little saturated, 0.50 (0.40 until build Q: its sheen clipped a close still to white); cloth, the rest, 0.85) or by a region given; each region its own copy of the material. The hands take skin's; the head's meshes are left as they are. `body.atlas` puts materials together again, so it comes before |
| B5b | `body.correctives` | twist bones in forearms and thighs (half the hand's or the leg's turn about the limb's line), then two helper bones at each elbow, knee and shoulder fitted from examples: the joint swept (the elbow also twisted), the shapes wanted made by dual-quaternion skinning (Blender's Preserve Volume is the same skinning), helpers' rigid transformations (Procrustes) and weights (convex least squares) fitted in turn, each helper's motion a ridge regression on the joint's rotation vector in a frame at the joint, through the rest; a joint's helpers are dropped when, driven by their rule, they do not beat plain skinning by 10%. Baked into every clip; `correctives.json` and `polysmith_correctives.gd` for the engine side |
| B6 | `body.bones` | cloth chains down a region where an entry asks, weights along each chain, `sway.json` for the engine's spring bones (stiffness, drag, gravity; capsule colliders on the legs). Eye bones come from the head join; hair chains from the hair lab |
| B6 | `body.wear` | a garment made apart (a cape, cloak or long coat on its stand) hung on the person as a skinned mesh of its own: scaled to the shoulders, hung behind the back, its top band pinned to the collar and shoulder bones (RPG_Forge's `cloth_pin.py` with its fixes, copied as `blender\body_wear.py`) |
| B6b | `body.bake_sim` | a long garment (part of the body, or its own mesh: `region: {"mesh": name}`) simulated as cloth in Blender over one motion (`blender\body_cloth_sim.py`: its band against the body pinned to the skeleton, everything but the garment itself colliding), turned by Dem Bones into `Cloth_01` ... bones under the hips, their weights and that clip's tracks; every other clip gets the same bones' motion fitted to what plain skinning did there (weights held) |
| B7 | `body.motions` | a body with motions keeps them; one with none gets the CC0 library fitted in Blender (RPG_Forge's fitter, `blender\body_fit_motions.py`, setting `motion_library`); a finger pose layered into every motion by its kind (punch: fist; pistol: small grip; sword, torch, wheel: medium grip; spell, swim: flat; the rest relaxed), each motion's own finger tracks replaced; every motion's ground speed and how far a planted foot strays from it (`motions.json`) |
| B8 | `body.lod` | explicit levels by tier as meshes `Body_LOD1` ... in the same file: meshoptimizer keeps a level's vertices among the body's own (weights exact), else Blender's Decimate and the weights by match and fill |
| B9 | `body.gate` | the Body set in the engine (`gate\body_sets\body.json`, `gate\gate_body.gd`): A-pose, deep squat, arms up, twist, sit, elbows and knees bent hard (front and three-quarter, with the correctives set by their rules), close-ups of elbow, knee, shoulder and a twisted forearm, six frames of the walk and of the run played by the engine's own AnimationPlayer, a moving light |
| — | `recipe.person_principal` | all of the above in order (body.proportions, hands.graft, hands.poses, body.join_head, body.weights, body.roughness, body.correctives, body.bones, body.bake_sim, body.motions, body.lod, hands.gate, body.gate), each its own stage, stopping at a refusal or a failed measurement |

## What is measured (on the processor, from the very file the engine loads)

`polysmith\body\checks.py` plays the skin as glTF says (`polysmith\body\skinned.py`, RPG_Forge's player widened):

- **Volume lost** round a joint: the flesh near it on its own bones (twist and helper bones counted as its own), its mean
  distance from the bones' line posed against at rest, `1 - posed / rest`. Limit 0.30 at elbows, knees, shoulders and knuckles.
- **Crossing**: a limb's or finger's vertices inside another part's capsules (each bone a capsule 70 to 80% as thick as its
  own flesh at rest). Limits: 12 vertices between fingers (the thumb against the index finger allowed in fists and grips),
  60 between body parts.
- **Feet**: in a looping walk or run, the planted foot's speed along the ground against the motion's own ground speed
  (in-place loops); limit 0.35 of it. The numbers agree with the forge's fitter's own speeds (walk 0.84 against 0.96 m/s).

- **Left over** (build 4b, T4, in `body.gate`; `polysmith\body\takein.py`): faces in the colour the body's own hair had at
  take-in still on it after a join (fail past 0.2% of its faces); the skin's stretch, an edge's length posed over at rest in
  each pose with the correctives set by their rules (fail when its 99.5th percentile passes 2.5); weights reaching across
  the body, on a bone more than 4 links from the vertex's main bone (fail from 10 vertices; `body.weights` drops them);
  something sticking out of the body, a vertex further from its main bone's line than 1.6 times that bone's usual reach
  and 6 cm more (fail from 10 vertices: a flap or blade in the mesh, which stays until it is mended). Small separate rigid
  pieces (a holster, a buckle: at most 3% of the body and 30 cm across) are given their one bone in `body.weights`.

## Dem Bones

The library only, built by `build_dembones.bat` (Dem Bones' headers pinned to commit 09b899b, Eigen 3.4.0; Visual
Studio's compiler or MinGW's g++) into `local\native\psdb.dll`, called through Polysmith's own C interface
(`polysmith\body\native\dembones_c.cpp`, ctypes in `polysmith\body\dembones.py`). Its own start (LBG clustering) left a
real motion's weights in rigid pieces that its weight step never blended (42 mm error on the subject's hips and thighs
in the walk); Polysmith gives it its own start (the vertices grouped by how they move, each group's rigid motion), and
then it does the work (10.8 mm with 8 bones).

## Methods and licences

Written here, each with its ledger entry and patent look: `polysmith_body_takein` (build 4b), `polysmith_hand_graft`, `polysmith_finger_poses`,
`polysmith_body_weights`, `polysmith_pis_refine` (commercial-OK left unread: two granted patents on weight optimisation
by sampling skeletal poses turned up, claims unread; so `refine: true` blocks export), `polysmith_correctives`,
`polysmith_cloth_chains`, `polysmith_bake_sim`. Tools: `mh_base_mesh`, `mh_rig_default`, `makehuman_assets`,
`robust_skin_weights_transfer`, `dem_bones`, `eigen`, `quaternius_ual`, `make_it_animatable`, `unirig`, `skintokens`,
`puppeteer`, `rigger_other` (unread: blocks export), `rpg_forge`, `blender`, `godot`.

## Build F (block C): the body's surface; the person delivered (G1)

- `body.surface_measure`: facets (the share of the drawn surface whose shading turns more than 12 degrees between
  neighbours, limit 8%; the shape's own, limit 35%) and the shoulders' slope (the slope's largest change, limit 1.6).
- `body.surface`: route `auto` (default) makes the shading normals again from the welded surface with a 60 degree crease
  and smooths a coarse body without shrinking it (Taubin); `remesh` (Blender, `blender/body_surface.py`) makes an even
  mesh at the tier's budget with the full model's relief baked into a normal map and its weights carried. The hands
  and the head are never touched.
- The shoulder measure passes the first subject's funnel at the yoke: the number does not see it yet. The shoulder
  piece from the second template is not built.
- `recipe.person_principal` now runs `skin.body` after the join, `body.surface` after the levels and ends with
  `person.deliver`: the figure with the kit's skin extras, and beside it the hair (with `hair_place.json`: how the head
  was laid on the body), the sway list and the performance (docs/KIT.md).

### Build F, continued: the yoke, the Person set, crowds, costumes

- **The yoke (C3)**: `body.surface_measure` now measures the funnel the stills showed: where the neck's cross-section
  first reaches 0.17 m wide on its way to the shoulders, its depth over its width (MakeHuman's base body 0.46; the first
  subject's joined figure 0.89; limit 0.75). `body.yoke` (in the recipe after the join) draws it toward a trapezius:
  the slices deeper than 0.62 of their width are drawn front to back toward their own middle, blending in from high
  on the neck and easing out just below the shoulders, the same for the body and the head's yoke. On the first
  subject: 0.89 to 0.64. This flattens the yoke rather than fitting the second template's shoulder piece.
- **The Person set (G2)**: `person.gate` measures the delivered figure (surface, shoulders, yoke, tone at the joins,
  the tier's budget: triangles, pictures, bones, draw calls) and draws it in the engine through the kit
  (`gate\gate_person.gd`): full length, waist up, the face close at 1080p (front, three-quarter, profile; each beside the
  portrait), the neck and shoulders, the head turning with the hair moving, a walk when the file has one, the sung
  line. Not drawn: a hand beside the face. The first subject's delivered figure is 520 MB of pictures uncompressed, over
  the set's starting 512.
- **The cast sheet (H4)**: `person.cast` stands several delivered people side by side at one scale under one light.
- **Crowds (H2)**: `recipe.person_crowd` makes `count` crowd people (default a hundred) from the delivered people: each
  its own asset, its whole skin moved onto one of the six made tones (face and body alike), its height and build varied
  a few per cent, its coarsest levels drawn, a few face shapes kept, pictures at 512 (about 9 MB a person). Heads vary by
  tone only: the second template's age, build and feature controls are not on this computer.
- **Costumes (H3)**: `costume.new` takes an outfit in as its own asset (kind costume); `costume.wear` puts a person in it
  (weights by match and fill, the body's faces under it hidden from the drawn mesh), always from the person's newest
  stage that wears nothing, so another outfit changes clothes. Run on the processor with a test outfit.

## Build R (block R3): the body, its shoulders and hands

The body lane's own R0 numbers live in `polysmith/body/look_body.py` and run in `body.gate` and `hands.gate` after the
engine has drawn (`r0.json` beside the stills). R0.2 on every still uses the R0 session's `polysmith/look/picture.check`
when it is there.

- **R0.8, the collar**: the collar piece's lower rim against the body it ends on, by eight sectors round the neck
  (median at most 3 mm in every sector, 90th percentile 5 mm); its roughness against the clothing beside it (within
  0.15); a collar on one flat texel fails. The collar is found by its material (`*_collar`) or, as a join leaves it, as
  the piece of its own round the neck. After a remesh it is one surface with the body and is not measured.
- **R0.8, torn edges**: open edges of the drawn body that can be seen: further than 4 mm from any other surface, not
  lying on another open edge (a seam, within 1.5 mm), not inside the head's neck. More than 0.05 m fails, by place.
- **R0.8, the hips**: in the deep squat and the sit, the hips' drop as a share of the leg (at least 0.40 and 0.30) with
  the lowest foot within 5 cm of the floor, read from the engine's own bone positions (`gate_body.gd` reports them per
  still). A carried crouch or sit keeps at least 85% of the source file's own drop.
- **R0.8, worn pieces**: a piece marked by `body.mend` (the asset's `person.accessories`) is left out of the flap
  measure; anything else that sticks out is still a flap.
- **R0.6, the hands**: under each hand's faces, unpainted texels (near white and grey, or empty; at most 2%) and the two
  hands' tones (CIELAB, at most 6 apart); on the Hands set's palm stills, near-white patches (at most 3%) and left
  against right in the same view.

The mends:

- **`body.mend`** (in `recipe.person_principal` after `body.yoke`): a worn piece (sticking out at the belt's height, in
  the clothing's colour, at most 0.35 m) made rigid on the bone it hangs from and marked; the body's own hair left after
  the join (its take-in colour, grown across its lighter ends; shards of the same colours at its height) laid flat as a
  membrane with its edge to the clothing held, coloured from the clothing's own dark and weighted as the nearest
  clothing; open loops under 0.6 m closed from their middle; the collar's rim met to the body's cut (the cut's zigzag
  smoothed, each line brought onto the other) and stitched to it, dressed in the clothing's picture where each column
  lands and a `*_collar` copy of its material.
- **`hands.paint`** (after `skin.body`): each hand's unpainted texels and texels far lighter than its own skin filled
  from its nearest painted texel, then both hands moved onto the head's measured tone (skin.layers' pigment numbers).
- **The squat and the sit** are drawn with the hips brought down so the lowest foot stays on the floor.
- **`body.surface` route remesh** finds the body under whatever name Blender gives it, keeps the hands out of the
  remesh whole and joins them back, and tries the voxel size until the result reaches 60% of the tier's budget.
- **`body.start_picture`** (R3.1): says the rule against the take-in and, given the character's own picture, makes the
  body's start picture on the picture.edit ability (one job through the card lock). The body is then made from it
  (`generate.model`, the rig and the motions) and taken in with `body.new`; such a body keeps its own shoulders and the
  head joins at its collar.

## Build P, the pass after P0: the collar, the back under it, the hands

- **The back under the collar** (`body.mend`, its hair step). Where the body's hair was the only surface behind the
  shoulders, its open top edge (cut by the join) is set on the collar's rim, the hair is relaxed as a membrane, and its
  free points are laid on a smooth surface through the body round it (by angle round a vertical axis and height, a
  thin-plate fit to the body within 10 cm of the hair and to the rim). Its faces are turned outward and wear a copy of
  the clothing's material named `*_laid` without the relief map (each face reads its picture at one point). Before,
  the edge drew in toward the neck, the back sank into a hollow and the collar's rim hung 85 mm over it.
- **The collar on the body.** A rim that lies on the body is not moved; the band of the body above it and under the
  collar is pressed twenty times thinner beneath the hem, and the body's cut is stitched to the rim (walked round once
  even where it is pinched at a point). Left above the rim, that band showed through the collar in the engine.
- **The collar's dress.** The collar takes its picture from the clothing that goes round it (the most common colour,
  by area, within 8 cm of the rim, and faces within 20 in CIELAB of it), and its material copy drops the relief map:
  read at one point per face, it drew the collar as a chequer of light and dark.
- **Normals.** The mend makes the collar's shading normals again; `body.yoke` the normals of every point it moves.
- **The yoke** is measured and flattened on a joined body Blender renamed (`Body.001`), and runs after the mend.
- **The hands.** `hands.paint` takes, unless told otherwise, the tone `skin.body` took (its own stage's record), and a
  picture coordinate of exactly 1 is the sheet's far edge (wrapped to 0, ten faces were drawn across the whole sheet
  and the hands were filled and toned from a footprint that was mostly not the hands).

### Build P, later the same night: the close-up level, the collar's line, the hands' tone

- **`body.surface` refines the close-up level** (`polysmith/body/refine.py`). When the shape is coarse (C1), the route
  `auto` (or `refine`) splits the faces either side of every edge where the surface turns past 12 degrees, the
  sharpest and largest first, up to the tier's budget (60,000 at principal). Each new point lies on the cubic curve its
  two ends' shading normals describe, let down to the straight edge where those normals part by more than 45 degrees
  (a crease, a flap's edge, a material's border: lifted there, a belt's edge grew teeth). The old points never move;
  an edge on a seam or a material border is split on both sides at one place; new points take their ends' normals,
  weights (the four heaviest) and picture coordinates on their own side. The hands and the collar are held. On the
  first subject (34,000 faces, its own mesh, not a decimated one): the shape's facets 48% to 43%, its stills as
  before. Splitting the sharp edges alone along their length cannot round a tube; splitting the faces either side can.
- **`soften: true`** smooths small sharp lumps first (a point standing off its neighbours' middle by more than 0.15 of
  its edges, three rings round it, no point more than 20 mm; small lumps laid onto a quadric fitted round them; a long
  line of sharp edges is a crease and stays). Off by default: it took the facets to 28% but pushed the body out
  through a panel worn over it.
- **The collar's line.** After the harmonic relax, `body.mend` draws the collar's free points in toward the neck's axis
  to the straight line from its top ring down to its rim at their own angle (at most 40 mm). A collar laid between a
  rim on the shoulders and a top at the neck had domed out between them (13 mm median outside the line, 17 at worst);
  now 4 and 6 mm.
- **The hands' tone.** `skin.body` scales melanin and blood by the ratio of the medians instead of shifting them by
  their difference: a light texel shifted by the whole difference went past the knee toward white (13% and 9% of the
  hands' picture near white; now none).

## Build Q (2026-12-14)

`body.mend` reads the hair piece by piece (`mend.hair_pieces`): an emblem in the hair's colours on light clothing on the front is left as made, a piece joined to nothing is dropped. `shade` names places (metres) shaded as one smooth surface, kept on the person. `surface.facets` judges the shape's facets by the step an outline makes (0.5 mm) and says the share by angle (`geometry_turn_share`), which still sends a body to be refined.

## Build Q2 (2026-12-14)

`body.mend`, worn step: what sticks out of a worn piece as a blade (thinner than 12 mm, on faces three times the
body's usual edge or more) is folded onto its root (`mend.fold_blade`: the blade and two rings of points round it
relaxed as a membrane, rigid on the piece's bone; the mark says `blade_folded`). A round piece is left as made.
`body.mend`, collar step: a face of the clothing the collar is dressed from must lie within 8 of the dress in hue
(CIELAB a, b) as well as within 20 of it whole: a dark violet passed for black.
`body.yoke` makes one pass. Flattening again while the measure still fails was tried and taken out: the number did
not move and the chin's skin came back over the gums.
