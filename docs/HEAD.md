# The head (section 5.1 of the plan)

A head is made from three things: a **portrait**, a **likeness target** (a head-and-shoulders model made from that portrait,
stage H1) and, to join it, the person's **rigged body**. `head.new` takes all three into one asset (`kind: person`). The
target is only a target: the mesh that ships is a template head with clean loops round the eyes and mouth, sockets,
eyeballs, teeth, gums and a tongue.

## The template

ICT-FaceKit light (MIT, `templates\ict_facekit\`): 26,719 vertices in fixed parts (face, back of the head and neck, mouth
socket, eye sockets, gums and tongue, 32 teeth, eyeballs with irises, lashes, and three see-through overlays that are kept
but not exported), 53 expression shapes and 100 identity shapes. It is read once into `local\cache\templates\ict.npz`. Its
UVs give each material its own unit tile. MakeHuman's head, the second template the plan asks for, is not built yet.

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
| H8 | `head.shapes` | the template's shapes carried (the fit's turn and scale, then each neighbourhood's change of size); browInnerUp and cheekPuff summed; tongueOut and the 15 visemes made by rule; each blink checked by looking (the eyeball's pixels from the front) and lengthened if it falls short | ARKit names present, rule-made shapes, the checks |
| H9 | `head.lod` | the close-up head as it stands, and the gameplay head made from it by half-edge collapses onto vertices it already has (quadric error plus how differently the two ends move in the 14 gameplay shapes; lid rims, lips' margins, texture seams, part and material borders, lashes, the lids' shadow and the pupil kept): every shape and the texture carry over exactly. Starting targets: skin 4,000, each eye 640, teeth 1,000, tongue 700 triangles | triangles per mesh before and after, the gameplay shapes, a picture of both levels at rest, jaw open, smile, blink |
| B2, B4 | `head.join` | collar from the body's Neck and Head joints (never raised: a short neck is lengthened from the throat down, at most 1.8 times, to reach it); the head scaled by a 63 mm pupil distance, chin on chin, neck front on neck front; below the throat the neck eased onto the template's own (head.fit's aligned template, before the wrap pulled it toward the target's hair or collar), stretched from its waist so the template's flare goes below the cut, and conformed ring by ring to the body's neck section (fully at the collar), the trapezius pulled in; colour matched fully to the body's neck at the collar, fading by the jaw, and the target's hair painted on the neck repainted as skin; weights by match and fill; Eye_L and Eye_R bones; Blender cuts the body at the collar and puts it together, keeping the body's mesh, skeleton and motions | collar, scale, weights matched and filled, unweighted vertices |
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
  lower); without them the cards draw as solid strips.
- **The lids' shadow.** The kit's eye occlusion sheet is carried in the Head mesh (so it moves with the blink) with a
  see-through map made by rule from its geometry: darkest at the sheet's edge, where it meets the lids, gone 2 mm in.
  The lacrimal fluid and the eye blend are still left out (they need the engine side's own shaders).
- **The mouth's inside.** Teeth, gums and tongue, and the mouth's socket each get a map made by rule: their colour
  darkened by how far behind the front teeth each point lies (near black 35 mm back), as the inside of a mouth is in
  any light. Without it the open mouth's inside is lit like the face.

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
