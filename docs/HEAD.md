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
reference, and rescaling threw the teeth past the chin). It has no mouth socket, no eye sockets and one mesh per eye with
the iris painted on, so the stages, which still name ICT's parts, do not run on it yet.

## The stages

| Stage | Operation | What it does | What it says |
|---|---|---|---|
| H2 | `head.landmarks` | MediaPipe's 478 face points (Tasks API, the model in `templates\mediapipe_face\files\`) on the target, drawn by Polysmith's own renderer from the front and both three-quarter views, then cast onto the triangle under each; the portrait's own points; the template's points once, kept in the cache (its lid and inner-lip points placed by geometry on its own opening edges) | points found per view, pairs usable, pictures with the points drawn |
| H3, H4 | `head.fit` | similarity on interior points; the template's identity shapes fitted; the skin fitted with a Laplacian smoothness term, five stages from stiff to loose; lid rims, inner lips, nostrils and ears masked; the skull kept where the target shows hair; eyeballs, teeth, gums and tongue carried rigidly | landmark error as a share of the eye distance, after each stage; distance to the target; the masks |
| — | `mesh.delight` | route `rule`: the broad light on the portrait's skin measured by a wide mask-normalised blur and 70% of it divided out (route `comfy`, the `picture.delight` ability, has no workflow yet) | the light's spread before and after; a before-and-after picture |
| H5 | `head.bake` | the portrait projected onto the template's UVs by facing weight, softly gated to its skin; the target's texture everywhere the portrait cannot see, moved toward the portrait's colour at the seam; the target's fine relief (a third of it, capped at 0.8 mm) as a normal map; a 3:2 sheet with the face's tile at full size (2048 for principal and film) | share from the portrait, the portrait camera's error in pixels |
| H5b | `head.skin_detail` | pores, fine lines and slow unevenness by rule, in 3D on the template's neutral face, masked off lips, lids and brows; roughness from curvature and region; off for crowd and named heads | strength, roughness range |
| H6 | `head.eyes` | lids seated on the eyeballs; each eyeball moved back (half a millimetre at a time, at most 4 mm) until the template's own blink covers it; the iris colour sampled from the portrait; each eye its own node | the eyeballs' moves, the iris colour |
| H7 | `head.mouth` | the teeth checked against the template's own gap to the upper lip, moved back if they would show through | the gap (millimetres at real size) |
| H8 | `head.shapes` | the template's shapes carried (the fit's turn and scale, then each neighbourhood's change of size); browInnerUp and cheekPuff summed; tongueOut and the 15 visemes made by rule; each blink checked by looking (the eyeball's pixels from the front) and lengthened if it falls short (only what is opaque covers: lash cards and the lids' shadow do not) | ARKit names present, rule-made shapes, the checks |
| H9 | `head.lod` | the close-up head as it stands, and the gameplay head made from it by half-edge collapses onto vertices it already has (quadric error plus how differently the two ends move in the 14 gameplay shapes; lid rims, lips' margins, texture seams, part and material borders, lashes, the lids' shadow and the pupil kept): every shape and the texture carry over exactly. Starting targets: skin 4,000, each eye 640, teeth 1,000, tongue 700 triangles | triangles per mesh before and after, the gameplay shapes, a picture of both levels at rest, jaw open, smile, blink |
| B2, B4 | `head.join` | collar from the body's Neck and Head joints, low (0.15 of the way, into the clothes; never raised: a short neck is lengthened from the throat down, at most 1.8 times, to reach it); the head scaled by a 63 mm pupil distance, chin on chin but never more than 10 cm over the neck joint (at 1.70 m: a generated body's neck is often long), neck front on neck front; below the throat the neck eased onto the template's own (head.fit's aligned template, before the wrap pulled it toward the target's hair or collar) and stretched from its waist; the neck's open foot brought down to the collar all the way round (the template's is cut on a slant, its back centimetres higher; the drop spread up the back of the head, the face held), the collar's band put on the body's neck section and the rest of the neck following by a smooth (harmonic) displacement, the trapezius drawn in by a smoothed pull, never vertex by vertex onto a section (that folds the surface into a ridge); colour matched fully to the body's neck at the collar, fading by the jaw, and the target's hair painted on the neck repainted as skin through a soft score, the surrounding skin carried into each patch (its own light and shade) and laid on feathered; weights by match and fill; Eye_L and Eye_R bones; Blender cuts the body at the collar and puts it together, keeping the body's mesh, skeleton and motions | collar, scale, weights matched and filled, unweighted vertices |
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
