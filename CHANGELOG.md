# Changelog

Each entry is the commit message push.bat was given. Newest at the bottom.

## 2026-12-10

Phase 0: ground

Polysmith can now:
- install its own small Python environment (no PyTorch), with every cache and temporary file kept inside its folder
- check itself with doctor: Python packages, Blender, Godot, every ComfyUI it can find, what each can do (ready,
  nearly with the exact fix, or not here), whether the shipped image-to-3D workflow fits that ComfyUI's nodes, which
  stages are off without one, the card lock, the licence ledger and the templates
- talk to any ComfyUI through its published interface: local, another computer, or a hosted service with a key and
  route prefix; route each ability to the first ComfyUI ready for it
- read the model files each generation ability needs from ComfyUI's own image-to-3D template, and list them with
  their folders and sources
- share a graphics card politely: one job per ComfyUI, wait for other people's jobs, an optional lock file shared with
  another program, free memory after heavy jobs, out-of-memory named and never retried, only its own request stopped
  on a timeout
- fetch its template heads (MakeHuman system assets, face units and visemes; ICT-FaceKit light) beside their licences,
  pinned and hash-checked
- keep a licence ledger of every tool, model, template and published method in the plan, read at each source, with
  the licence texts and, for a method written from a paper, a record of its patent search
- describe three optional abilities (picture de-lighting, segmentation by part names, texture repaint) that have no
  shipped workflow yet, without counting them as faults
- log every run in its own folder, and one log a day
- push with a message checked for attribution lines and private words, and a size guard

Licence: GPL-3.0-or-later.


## 2026-12-10

Phase 1: core, connector, look, gate

Polysmith can now:
- take in a model from anywhere (.glb, .gltf, .fbx, .obj, .blend) as an asset with its own folder and record: its
  sources, every stage with its operation, parameters, tools, input and output hashes, who and when
- checkpoint before every change and roll any stage back; nothing is deleted (what is undone is moved aside)
- run long work as jobs, one at a time, with a worker that starts and stops by itself; log every operation as a run
- tidy a model in Blender: weld its seams, take off scraps, set its real size in metres, stand it on the floor, turn
  its front to +Z
- measure a model: real size, floor, pieces, open and non-manifold edges, level, loose pieces, white mirrors, thin
  walls, texel density, texture memory, unsure metal, a tier's starting triangle budget
- show any stage from fixed views in textured, clay, wire over clay, normals, skin weights or its UV layout
- mark a point, line, region or box on a render and cast it onto the exact triangles it shows, voting across views,
  and draw the marks on every later picture
- judge a model in the game engine: a turntable of eight, beside a 1.8 m human figure, under a moving light, with the
  engine's own measurements judged first and a look recorded as pass or named defects with where each is
- be driven by an assistant through an MCP connector with seven tools, set up by mcp_setup.bat or installed as an
  extension file by mcp_extension.bat
- show a local window: home, assets with a 3D view, runs
- test all of the above from the connector alone, on a real model, Blender and the game engine (phase1_test.bat)


## 2026-12-10

Polysmith can now:
- take operations from one module per area (polysmith/ops_<area>.py), so several builds can add them side by side
- finish a model of a thing to a tier: mend crumbs and near pieces, propose which way is up, new UVs with every map carried across, a bake from the full model after quad retopology, sharper maps through an upscale model, explicit levels of detail, collision shapes (a fitted box, cylinder, capsule or sphere, else convex hulls, else a static mesh for building pieces)
- show every level of detail and the collision over the model in the gate
- export a finished thing as one .glb with its levels and collision nodes, its provenance and an engine import preset with its import script
- take in models from RPG_Forge with their provenance, and finish a forge hand-off folder, handing passed models back into its done folder
- run a whole finish up to the gate in one call (recipes prop_finish and prop_hero)
- make a model from a picture on a ComfyUI, only when the card is free, never retrying out of memory
- name parts painted on the mark views, cut a part off with a capped hole, a pivot and a socket, and give it a hinge or slide joint
- stand a model that leans as a whole upright, by itself in a recipe; refuse a retopology that breaks the surface
- make a head from a portrait and a likeness target: a template head (clean loops, eyes, teeth, tongue) fitted to it from the face's landmarks, coloured from the portrait with its light evened out, with skin detail by rule, its eyes and mouth seated, and the 52 ARKit expression shapes and 15 visemes carried and checked
- join a head onto an existing rigged body at the collar, keeping the body's skeleton and motions, with weights carried by match and fill and two eye bones
- judge a head in the game engine: front, three-quarters, profile, close-ups at 1080p, blink, jaw, smile, brows, visemes, eyes turned, a moving light, and the head on its body under a game's own light preset, with the likeness against the portrait measured
- give a head living eyes (white sclera, an iris and pupil of true size, a clear cornea, lashes with their own strands, the lids' soft shadow), a dark mouth inside, and a neck that reaches the body's collar in the body's own shape and colour with the likeness target's hair cleaned off it
- make a gameplay head beside the close-up head, every shape and the texture carried over exactly
- run the whole head chain from the connector alone as one test (phase2_test.bat)
- take painted-in light out of a model's colour, and repaint a model from one reference picture, by editing views of its colour on a ComfyUI and baking them back blended by facing (a reframed view is refused)
- install QRemeshify into Polysmith's own Blender and use it first for quad retopology
- be handed models by RPG_Forge's hand-off door and hand finished ones back into it


## 2026-12-11

Polysmith can now:
- repaint a model from a reference picture while keeping each view's framing (each edit starts from the view itself; how much is redrawn is a setting)
- close a head's blink by what is opaque in front of the eye (lash strands and the lids' shadow no longer pass a blink that leaves a slit)
- keep the inside of an open mouth and the pupils dark in the engine (no ambient light and no shine where no light reaches)
- draw a head's lashes along the cards, root to tip, as strands that hold up at 1080p
- bring a head's neck to the body's collar all the way round in one smooth tube, and clean the likeness target's hair off it with feathered skin that keeps its shading
- show in the gate what each part of a head draws alone and unlit, with every material as the engine loaded it
- load MakeHuman's head (base mesh, eyes, teeth, tongue, lashes, brows and the 52 face units) as a second head template


## 2026-12-13

Polysmith can now:
- set a head on a generated body at a natural neck's length and width, cut low into the clothes, and keep the inside of a mouth in shadow in the gate
- run the whole head chain on MakeHuman's head as well as ICT's (its mouth and eye sockets made for it), so the two templates can be judged side by side on one portrait
- keep the lining of an open mouth dark in any light, and a head's lower lashes short
- make hair from a generated head: split the hair from the head it was generated on, a smoothed game shell with its colour and sheen direction, the direction hair runs read from six renders and filled through its volume, guide strands grown from the scalp (and Blender hair curves), textured hair cards with a shared atlas and a cap, and spring-bone chains with head, neck and shoulder colliders
- take a parting, a tie or a braid as marks given on a render, fit a ready CC0 hairstyle when hair cannot be read, and judge hair in the game engine after measuring scalp showing, strips seen edge-on and overdraw
- take a portrait's own light out with head.delight (its own name, beside the object lane's mesh.delight)
- graft clean template hands onto a generated body (MakeHuman's CC0 hand with its own tested finger weights), placed on the body's own finger bones and bridged at the wrist, the body's skeleton and motions kept, the skin re-toned to the body's own
- pose any body's hands by rule (relaxed, fist, point, three grips, flat, spread) and layer the right pose into every motion by its kind
- put a head made in its own asset onto a person's body at the collar, and put a body's materials on one sheet with the head and hands given more room
- carry any rigger's skeleton and weights onto our own mesh by match and fill, and compare riggers on the same mesh by how much volume each loses in the poses that break models
- hold template parts' weights, blend the seams, and give a principal character twist bones and helper bones fitted from examples, driven by rules baked into every motion and written for the engine side
- add cloth chains with a sway resource, and turn a garment simulated as cloth over one motion into ordinary bones and an animation track (Dem Bones, built as a library only)
- measure each motion's ground speed and sliding feet, make explicit levels for a skinned body, and judge hands and bodies in the game engine after measuring volume lost at joints and knuckles and parts crossing
- run the whole person at principal tier in one recipe
- hang a cape, cloak or long coat made on its stand onto a rigged person as a skinned mesh of its own, ready to simulate and bake
- split hair from a head whose hair is near the skin's colour or the clothes' darkness (grey, gold, a dark top), take hair and not-hair marks on the generated model before splitting, keep a braid solid on its own chain, and stop guide strands that would circle
- run every test this computer can run in one unattended go, skipping what would need an answer, carrying on past a failure, with one summary of what passed (test_all.bat)
- judge two head templates side by side at the gate on one portrait, and seat a template's eyeballs by its lids where its eye sockets are made rather than fitted
- show everything in its own window, each area in its own section (home, connect, assets, people, things, the hair lab, the gate, runs, licences, notes, settings, every operation with its own form, and a guide), every button calling the same operations an assistant calls
- colour every part of a model by how it was made (generated, template, library, baked, made by rule, hand-edited, script, brought in) in the 3D view and on the cards, with a slider for every shape, a bone's weights, the model's motions, its levels of detail and its collision in the 3D view
- draw and move the hair lab's marks by hand over its views, and give the gate's look by clicking where a defect is
- find every ComfyUI, add or take one out, say what each can do and the exact fix for each gap, check Blender and the game engine on the same page, and make one small test model from a picture it draws itself
- take a person's own ComfyUI workflow for an ability by the titles of its nodes, check it against a running ComfyUI, and keep it unread until its owner says what is in it
- install a second ComfyUI kept only for rigging, in one folder off the system drive, asking before it downloads (rig_install.bat)
- take a stranger from nothing to a first model three ways (a picture and a ComfyUI, a model and no ComfyUI, their own workflow), with Mac notes and third-party notices
- sweep every file it would publish for names and private paths before a release
- set a head on a body that wears its own long hair: the body's hair found and left out, the body cut above its shoulders, and a trapezius-shaped yoke in the body's own clothes closing the shoulders round the new neck
- keep a fitted nose's wings and nostrils in their own form (the nose's base carried as one piece, blended by shape into the wrap), and bake no smear or eye whites onto the skin where the portrait cannot see
- seat MakeHuman's eyes, mouth and neck so its made eye cups and mouth bag stay inside the skin, its neck reaches the collar, and its blink is checked the way the engine draws it
- draw the head's join part by part on the body in the gate, from the front and the side
- judge a head, hands, a body or hair through the gate's one call, which hands each set to its own phase's gate
- measure a figure's proportions from the file the engine loads (chin over the shoulders, head height, eye line, neck, crown, level) against a profile, and fail the gate by name when they are off
- set a head on its body by proportion (the chin from the shoulder tops and the body's own stature), level it, and keep the neck's own widening under a collar that rests on the shoulders
- set the eyes at rest from what shows: the iris sized from the portrait, the lids brought over it so the eyes no longer stare
- show a ruler still with the figure's proportions drawn on it, the portrait beside each front still, and the head's weight against its tier's budget
- measure folded skin and inner parts showing through the face, and judge two fixed figures (one good, one with a long neck) in the full test run
- judge hair against its target (outline from six cameras, colour, a crumpled crown), lay a smooth sheet over the crown in place of a crumpled generated one, hold strips to a width limit with feathered sides, draw cut-out hair as the delivery contract names it, and mend before failing (a shell over budget, scalp showing, or the library tried and kept only when it does better)
- measure a body as it arrives: its shoulders and the neck it will have under a true-size head against a proportion profile, and how much of its neck and shoulders its own hair covers
- bring a body's shoulders and neck into a profile's range by moving joints at rest, the skin following and every motion kept
- keep a body's own shoulders when it arrives with its neck and shoulders clear, and join a head onto a person by the head join's own steps (hair taken off the shoulders, a yoke)
- fail a whole person by name on its own hair left over after a join, skin stretched in a pose, weights reaching across the skeleton and a flap sticking out of the mesh; drop weights that reach across the body and give small rigid pieces one bone
- give a body roughness by region (skin, leather, cloth, hair) instead of one material
- colour a head's skin in layers: a base of real skin texture everywhere (a CC0 MakeHuman skin of the person's age carried once onto the head's layout, its broad shading flattened, toned to the person) with the portrait over the face where it sees it squarely, a wide soft edge and no blur-fill; the neck, ears, scalp and back of the head base skin
- measure a portrait against the start picture for a head's skin (shine, hard shadows, light from one side, broad light, skin showing, hair over the face, eyes open, mouth shut, square and level)
- take a portrait's light out of its skin in three steps: the broad light, highlights filled from the skin beside them, and cast shadows (found by the sharp step at their edge) lifted by the lit skin across it; or run a model for it outside Polysmith by a command the owner names
- pin a portrait to its head: warp it so each landmark lies on its own point of the head, the residual said before and after, never folding
- measure a person's skin tone once and use it for everything that is skin
- give a game's skin shader what it wants beside the colour: how strongly light scatters, how much passes through thin parts (ears, lids, nostrils), and occlusion in folds
- judge skin in the game engine (the Skin set): skin-mode scattering, light through thin parts and occlusion on the skin material, listed as the engine loaded it; cheek, forehead, nose and ear close, the ear lit from behind, the neck, a light swept round a cheek, the neck's join and a hand beside the face on the body, the portrait beside each; measured first for bands, shine left, real texture against fill, tone across face, neck and hands, and the likeness against the head's mark
- run the skin lane on its own asset made from a finished head, which it only reads (skin_steps.bat, recipe.skin)
- catch hair that will not hold in the engine before anyone looks: a shell over the skull wound toward the head, spring joints that start inside a collider, and a crown that drops under its springs (a short spring run of its own with the hair's own spring settings)
- take a crown close from above and a profile against the light in the hair gate, and keep what the session saw in each still beside the run (hair.seen)
- lay the crown's sheet at the hair's true outer height (never from hair lying under the scalp), or keep the smooth generated crown and replace only its crumpled patches
- grow real hair into the strips' tiles: Blender hair curves along each tile's own strands, clumped and shaded strand by strand, or the tiles repainted by the picture model with their cut-out kept, with a side-by-side (hair.tiles)
- move the hair's colour to the portrait's (its hair found by the head's own landmarks and colour; mean and spread moved, the texture's detail kept) and judge the hair against the portrait too: its colour and its outline as the portrait's camera sees it, each fail saying which target it was judged against (hair.look)
- keep a wavy clump's wave in its strip (strands of like phase clustered together, the strip along its middle strand) and send a tight-curl hairstyle to the library fitted to its outline from the start
- fail hair whose head shows bare where its target has hair, including hair lying just under a skull fitted too large, and cover such skin with the crown sheet
- tell tight curls by how crumpled the generated hair over the skull is, since the smoothed flow and strands cannot show them
- tell hair from dark clothing or shadow below the jaw by judging each hanging piece whole, by its lightness against the head's hair and by the grain of its texture, and turn a library hairstyle to face away from the head
- measure, after fitting a head, how far the generated model's hair lies under the fitted skin: the hair's outermost surface along each scalp normal, in real millimetres, with a map of the head coloured by it (the inside of a model open behind is never taken for hair)
- draw the fitted skull in, smoothly, wherever the hair lies flatter than the template's skull, to sit under the hair's outer surface but never inside a plausible skull, the face, ears and the front of the neck untouched (head.fit skull: hair; skull: template keeps the old way)
- report head.fit's distances in real millimetres
- make ringlets for tight curls: corkscrew ribbons hung along the hair's own flow, laid over a softened shell, kept off the face, with a cap under them
- carry a hair asset's marks (braid, ties, hair and not-hair) to a new hair asset made for the same generated model, so a rebuilt skull does not lose them
- take the portrait as a second witness to the scalp: hair the portrait shows over the cranium is scalp even where the generated model paints it in colours read as skin
- leave out of the bare-head measure a view where the target has almost no hair (a model made from a front portrait, seen from behind)
- measure each eye of a finished head at rest from its own file (opening, white above and below the iris, gaze), turn an eye's inner ball until the iris it paints looks where the eye looks, converge both eyes on a point ahead, set the lids from the portrait's own cover and match the two sides
- judge a head's ears, jaw and neck against the fitted template and against the cheek's colour, find torn steps in the head's relief, carry the template's ears as one piece, keep side hair off the ears' colour and lay the brow's relief whole or not at all
- split skin into pigment (melanin, blood, shade), regions, features and make-up, keep the bare face beside the made-up one, draw states (flush, pallor, sweat, tears, grime, bruise, sun) over their own regions, make pores at their measured spacing, six wrinkle sets from how each shape squeezes the skin, thickness through the head, and pack it all for a tier into the head's file with what drives each picture
- carry a head's skin tone onto its body in pigment terms at the join
- measure a body's facets and shoulder slope, make its shading normals again with a crease angle, smooth a coarse body without shrinking it, or remesh it in Blender with its relief baked into a normal map
- sing or speak a line on a head's shapes (words to visemes, held vowels, the jaw with the sound's loudness, breaths, living eyes), take a face, hands and body from film with filtered tracks and locked feet, and judge a performance in the game engine with stills and a film
- deliver a person as a game receives it: one file with the skin's extra pictures and what drives them, and beside it the hair with how it lies on the body, the sway list and the performance
- set a person up in Godot from its file alone with an engine kit: skin, iris, cornea and hair shaders, the hair hung on the head bone with its spring bones, the correctives, living eyes, wrinkles by the shapes' weights, states and make-up by a number, a performance played with its sound; and draw the gate's skin with the kit itself
- treat the cranium under a full head of hair as hair whatever colour a generated model painted it, give those texels the hair's own colour, and fail hair whose head shows bare where the portrait has hair
- stiffen and slow long hair panels by their length, stand tight-curl ringlets closer and shorter on the crown, and darken the shell under them so it reads as depth
- run everything on this computer unattended in one double-click (finish_test.bat) and end with one page of every still beside its portrait, every number and every fail
- lay short fine strips along a hair's hairline over the cap's feathered edge, take the portrait's word for hair over the temples and a fringe, force hair only on a generated model's outermost surface, and make fewer strips while an estimate of the Hair set's overdraw is over its limit
- hold thick hair to the head over its own thickness at the crown, render tight-curl ringlets' tile from real hair in Blender, and send a principal person's hair strand first (a full groom, Blender's curves, strips cut from it)
- measure a funnel at a joined figure's yoke and draw it toward a trapezius
- judge a delivered person in the game engine through the engine kit (full length, the face close beside the portrait, the head turning with its hair, a walk, the sung line, the tier's budget), and stand several people side by side in a cast sheet
- make a crowd from delivered people: each its own asset, its whole skin moved onto a made tone, height and build varied, its coarsest levels and crowd-size pictures
- take an outfit in as its own asset and dress any person in it (weights by match and fill, the body under it hidden), changing clothes from the undressed stage
- add the lacrimal line and the eye blend to a head with materials of their own
- judge a head's engine stills as pictures beside its portrait (skin clipped or black, the face's outline and proportions, colour, the band round each eye, where each iris is drawn, hard colour steps on the skin), each fault by name, and judge any folder of stills again without drawing
- fit a head's shape from the portrait first: a camera and the template's identity shapes solved against the portrait's points, the generated model giving only depth
- keep a carried socket behind the fitted skin
- bake a head with the lids' edges coloured from the skin beside them, the portrait's weight feathered, the bare scalp and unseen sides taking the face's own base skin, and the nostrils' inside dark and matt
- draw the head set under the engine kit's own light presets
- hand a waiting job to a fresh worker when Polysmith's code has changed
- judge hair at the gate by whether it reads as hair: the outline drawn by a shell rather than strips, flat panels standing off the skull, a hairline cut as a comb of equal teeth, a step, open edge or colour seam over the crown, a head with no skin under the hair, and black or clipped white in every still, each by name
- make a principal person's hair strand first all the way: strips cut from the full groom over a dark matt cap inside the hair's volume, keeping no piece of the generated surface but a marked braid
- give a principal person a natural hairline (uneven spacing, length, angle and width, the density rising over the first centimetre) and tight curls from the groom (crossed strips, their tiles rendered from coiled strands)
- cast the strips' shadows through a hard cut-out twin in the gate, so a hashed cut-out leaves no flecks on the head
- deliver a person with the newest hair that has a finished stage
- fail any still that is not a picture: black or clipped white inside the subject's own outline, by name, on every set that judges its stills, and fail a set whose grey card does not read middle grey under its light
- find hard colour seams longer than 20 mm and unpainted texels on any mesh part's own sheet, each texel's size measured from the part itself
- draw the kit's test project and the gate's skin, person and performance sets through one shared scene and one file of light presets, and test that the gate's front still and the kit's are the same picture
- judge a performance's mouth from the engine's stills: an open jaw that leaves the middle of the face fails by name
- give the finish test's page the run's own state: every source file hashed at the start and after each step, the files that changed while it ran and the steps that ran before the change, only the runs it started (by an id handed down), every stamp in this computer's local time
- open the finish test's page on one contact sheet per lane, the whole figure first, the failing views first and framed red, with one line of verdict each
- judge a body's collar by how far its rim stands off the body all the way round, its shine against the clothing and whether it wears one flat colour; open edges by whether they can be seen; the squat and the sit by how far the hips drop with the feet on the floor, from the engine's own bone positions; a carried crouch or sit by how much of its source's drop it keeps; the hands by their unpainted texels and one tone, on the file and on the palm stills
- mend a joined body: worn pieces at the belt made rigid and kept out of the flap measure, the body's own hair left after the join (its lighter ends too) laid flat onto the clothing and coloured from it, holes at the armpits and chest closed, the collar's rim met and stitched to the body's cut and dressed in the clothing's own picture and material
- fill a hand picture's unpainted texels from its own skin and bring both hands to the head's measured tone
- draw the squat and the sit with the feet on the floor
- remesh a body for a close-up with its hands kept whole and its mesh names kept as the readers look for them
- make a body's start picture from a character's own picture (hair up, neck and shoulders clear, arms away, nothing loose) on the picture-editing model, through the card lock
- grow hair from the whole fitted scalp even where the generated model has no hair surface, and paint the groom onto the cap under the strips so a gap between strips shows hair
- layer a principal person's strips (tapered roots, a base lying flat along the flow over the crown, flyaways at the outline), wind curl strips round their own path with coils that read at strip size, and carry rendered tiles over to a re-cut whose tile strands have not changed
- lay hair over the temples and a curtain down the nape where the generated model has hair there, lift the base layer over the cap so it is seen, leave out knotted strips in front of the jaw, and give coiled strips enough points a turn to read round
- lay the strips over the crown to one smooth height with the base and cap raised under them, and judge a curl cut's crown by its coil's size
- run one job at a time, truly: the worker holds a lock for its whole life, a second worker is refused, and a worker handed over to after a code change waits until the old one's job has ended
- pin a portrait to its head before baking, blend it by two bands of detail, and keep a symmetric expression symmetric on the fitted head
- draw the head set's shadows with one sharp, softly filtered cascade
- draw a layered skin under any light: the engine kit's skin shader no longer gives the engine a transmittance depth of zero, which drew the whole skin black under lights without shadows; the thin picture sets how much light passes instead
- probe the kit's skin shader in the engine, drawing one packed head with its inputs switched off one at a time, to name the input that makes a still wrong
- read a portrait's eye make-up from the portrait itself as its own layer over the skin (its hue kept on any skin tone, never darker than liner), and lay the portrait's own lip colour, with the bare face kept beside it
- move a body's bare skin and hands onto the head's tone without turning light texels white, eased over the skin's edge
- judge the Skin set under the kit's own light, judge light through the ear as a glow and not as red lines, one tone face to hand under one light, and weigh a person's pictures as the graphics card holds them
- make a portrait's person from the sides (both three-quarters and a profile) on the card, and fit a head's shape to the portrait and those views together
- rebuild a template's made mouth bag and eye cups on the fitted head, and keep its eyeballs behind the skin


## 2026-12-13

Polysmith can now:
- list the window's operations to an assistant and the command line too, send a person's own brought workflow when one is in use for making a model, and judge a brought workflow's licence by what its owner said of it
- stamp every record by one clock, this computer's local time, whichever shell writes it
- name every review sheet from the asset and run it drew, with a sheet for each asset where a lane has several
- draw the light through thin skin (an ear, a nostril, a lid) in the engine kit's own skin shader, from a thickness picture, the light's direction and the skull standing in the light's way, with no bands or lines from the shadow map, at whatever scale the file is in
- cast hair strips' shadows in the engine kit through a hard cut-out twin with the gate's own light blur, so a game sees the shadows the gate judged, and hang hair on a rig that names its head bone its own way
- draw the Head set through the same scene, lights and shaders as the engine kit, so its front still and the kit's are one picture, with the grey card and a still with no light
- measure a face's outline and proportions on a still with no light, where the lamp cannot move them
- judge a collar by its bulge and its thickness along the line from the neck to its rim, beside its rim
- count near white on skin as unpainted, not only a bake's exact fill colour
- tell a light preset that clips skin facing its key from skin that is itself white, and draw every older set under presets whose grey card reads middle grey
- measure the teeth's row in a head's own file against the lips' edge: no teeth in an open mouth, teeth as points and not a row, teeth through the lips, each by name
- write every picture of a head or a delivered person compressed for the graphics card beside the plain ones (BC7, BC5, BC4 with their mips, by the game engine's own encoder), load them in the engine kit in their place, and weigh a person from those real files
- deliver a person from its newest stage that is not itself a delivery
- sweep its own files clean of names and paths, with what is there on purpose said in the sweep's own list
- run build R's and this build's own test files in the finish test and in the full test run
- place a head's rows of teeth by the lips' line, so an open mouth shows a row above and below and a shut mouth shows none
- judge a shut mouth for teeth standing in the slit between the lips
- shut the lips on the P viseme without driving them through each other
- draw the Head set's unlit still from the portrait's own camera distance, so a face's proportions are compared like for like
- carry a body's shoulders on from its own surface up to a joined head's neck, with a hem lying on the body
- fit a head to a portrait holding the camera level with the head, so a nod is not mistaken for a long face
- pin a portrait's lip line onto the line seen between the head's shut lips when it is baked
- judge a collar's line from the neck's own middle, in narrow slices, leaving its hem on the body out of the line
- leave a collar's rim and the body's cut where they are when they lie far apart, bringing only the near rim to the body
- lay the body's own hair left behind the collar as the back's own surface: its open top edge set on the collar's rim, its points laid on a smooth surface through the body round it, its faces turned outward, and the laid faces drawn without a relief map read at one point
- close a collar whose rim lies on the body by pressing the band of the body under it flat beneath its hem and stitching the two edges, even where the body's cut is pinched at a point
- dress a collar in the clothing that goes round it, not in whatever panel or emblem its column lands on, and draw it without the clothing's relief map
- make again the shading normals of every point the mend or the yoke moves
- see a joined body that Blender renamed (Body.001) when measuring and flattening the yoke, and flatten the yoke after the mend has laid the hair and the collar
- draw each Body and Hands set still a second time without light, and judge black only where the surface's own colour is not black, so a figure in black clothes is not a black still
- draw the shoulders and the collar from behind in the Body set
- tone and fill the hands from the same tone skin.body gave the body, and read picture coordinates of exactly 1 as the sheet's far edge, so a hand's footprint is the hand
- carry the template's own nose base, sized and placed by the skin round it, when a head is fitted to its portrait, so the nostrils are no longer open rings seen from the front
- leave the hair framing a portrait's face (cool or very dark, outside the brows, eyes, nose and lips) out of what is baked onto a head
- draw normals and weights shadings in Blender 5 as well as earlier versions
- tone a hand onto a skin's colour without turning its pale texels blue-white or past white
- give a hair mark carried from an earlier hair asset again on the new split, even where the two splits' folders share a name
- make a body's close-up level finer where its faces turn sharply, up to its tier's budget, each new point on the curve its ends' normals describe, the old points, the hands and the collar unmoved and no seam opened
- optionally smooth small sharp lumps on a body (a cone, a shard) where they are, leaving long creases
- draw a joined collar in to the straight line from the neck to its rim, so it no longer domes into a shelf round the neck
- move a body's skin onto the head's tone by scaling its pigments, so a hand made paler keeps its light texels from going white
- judge a palm's near white only where the hand's own colour is near white too, so a pale hand's sheen under the key light is not an unpainted patch
- take a pale skin's texels as skin when a body is toned to its head: blood to melanin is compared by factor only where the ratio is large enough to carry one, outright under it


## 2026-12-14

- hold a fitted head's skull to the face's own length over the eyes (head.fit, cranium: settle), so a small face under the template's skull no longer stands as a long dome and the eye line lands where a body's proportions want it
- shut a fitted head's lips at rest (a gap of up to a millimetre showed the teeth's tips), before the teeth's rows are placed by the lips' line
- carry a portrait's skin to the texels it does not see without rings or steps, never its eye make-up, and ease a made fill where it meets the target's colour on a head's sides
- keep what a portrait shows round an eye that is not skin to the lids (half way to the brow's outer end)
- paint the eye's outer shell the same living white as its inner ball, shade the eye broadly under the lids, and find the iris by the painter's own white
- name the hair asset whose split head.fit reads (hair_asset), and lay the likeness target on the fitted face before the skull is drawn in under its hair
- leave an emblem in the hair's colours on a body's front as the model made it, and drop hair pieces joined to nothing, when a body's own hair is laid flat (body.mend)
- shade a named place on a body as one smooth surface (body.mend shade), kept on the person
- count a turn between two faces as a facet of a body's shape by the step its outline makes (over 0.5 mm), say the share by angle beside it, and still refine a body whose faces turn
- give leather a roughness of 0.50, so a broad smooth piece does not clip to white under a key light
- lay the likeness target on a head fitted to its portrait before hair is cut from it (one similarity on the face points), read the skin's colour at the target's own cheeks, and name the fit a hair asset stands on (hair.new fit_stage)
- draw a fitted head's skull in under the hair to the template's skull at the fitted face's own size
- read a performance's mouth only from a dark opening at the face's middle, so a shut mouth is not judged by an eye or a nostril
- carry every shape round a fitted head's mouth at one size, the skin's own round the lips (head.shapes), so an open jaw no longer tears the lower lip off its teeth or opens the lips' line in a notch
- keep the mouth's lining and gums behind the skin when the jaw opens, and check an open mouth for lining or gum seen outside the lips' line (mouth_inside_showing)
- shift what lies behind the kit's cornea by a length at the eye, not a share of the screen, so eyes read as eyes from a gameplay distance
- fold a blade that sticks out of a worn piece onto its root when a body is mended (body.mend), and leave a round piece as made
- dress a collar only from clothing of the dress's own hue, so a dark violet no longer passes for black
- make a hair's scalp the same on both sides when asked (hair.split and recipe.hair, temples: even; off unless asked)
- frame the Person set's sung-line stills on the face as the line has moved it, and draw the sung line from a gameplay distance (sing_waist_up)
- run build Q's quick tests from test_all and finish_test


