# Build F · The whole person, finished

One build, cut from `docs\BUILD_PLAN.md` on 2026-12-12 after a review of every lane's newest engine stills. It takes
the people lane from "each part passes its own gate" to "one principal person, head, skin, hair, hands and body
together, close up in the engine, singing a line". The object lane is not touched: it works.

It is written to be built in one unattended session, block by block in the order below, or by several sessions at
once, one block each (every block names the folders it owns). The session's shell cannot run Blender, the game engine
or a graphics card, so every block ends in quick tests on the processor, and everything else is gathered into **one
.bat for the owner, `finish_test.bat`** (block G), which he runs the next day.

## Why (what the stills showed)

| Lane | Seen in the newest engine stills |
|---|---|
| Head | the eyes do not match at rest (one lid lower, both staring wide, the gaze splayed); a dark glossy lump at one ear; torn edges round the brows |
| Skin | 8a's skin is clean and even but pale and flat: no make-up, no colour by region, no pores, the sides unpainted |
| Body | arms and chest are faceted in close-up; the yoke between neck and shoulders reads as a smooth funnel, not shoulders |
| Hair | the first subject is near (a torn seam along the crown, a plastic sheen, panels swinging out at the shoulders); the wavy subject is bare over the forehead with shattered strips; the curl subject reads as ribbons over a helmet |
| Performance | Phase 6 is not started: nothing drives a head from a sung or spoken line |
| The engine side | only the import script exists; the skin, eye and hair shaders of section 9.2 are not written |
| Together | no gate run has drawn the newest head, skin, hair and body as one figure; builds 2b, 2d, 4b and the second head template have never been drawn by the engine |

## Rules for this build (the plan's own, said again because they bite)

- Public repository: no person, game or setup is named in code, comments, docs, logs or test data. Subjects are "the
  first, braided, wavy and curl subject". Addresses, paths and asset ids go only in `local\`.
- No commit and no push. `COMMIT_MESSAGE.txt` gains lines in its own form ("Polysmith can now: ..."), saying only what
  Polysmith can do.
- Nothing is deleted. Anything replaced is moved (settings: the backup folder), with a line in the log.
- No PyTorch in Polysmith's own environment. Anything heavy is a ComfyUI ability, sent only through the card lock, one
  job at a time, never retried when memory runs out.
- Quick tests only, on real assets where the shell can read them, else on made data with a known answer. No long
  suites. Whatever needs Blender, the engine, a camera library or the card goes into `finish_test.bat`.
- Every .bat does its whole job (brings up what it needs, finds the newest runs itself, never asks for a folder name).
- Comprehensive logging in everything new. A fault found on the way is fixed in the same block when it can be, and
  written down either way.
- Every new method gets its ledger entry and patent look before its code (section 11); every new tool or data set its
  licence read at the source. An entry left `unread` blocks export, and the Done note says so.
- Each gate keeps itself honest (build G of the plan): every fault named in "Why" above gets a number that fails on
  the stills that showed it, before the fix is written. A number that passes while a still is plainly wrong is a bug
  in the number.
- Several sessions at once: a session edits only its own block's folders. Shared files (`polysmith\ops.py`,
  `polysmith\gate.py`, `gate\gate_run.gd`, `test_all.bat`, `docs\BUILD_PLAN.md`, `COMMIT_MESSAGE.txt`) take small
  additions only, re-read just before each edit.
- A block that cannot be finished is left working as far as it goes, with what is missing said plainly in its Done
  note. Nothing is called done that was not run.

**Needs:** Phases 0 to 5, 7 and build 8a as built; the four subjects named in `local\head_subject.json` and
`local\hair_subjects.json`; the first subject's person asset (newest `person_*` in `work\`).
**Read first:** this file; section 9 of the plan; the Done notes of Phase 2, Phase 4, build 8a and builds 2b, 2d, 3c
and 4b; `docs\HEAD.md`, `SKIN.md`, `BODY.md`, `HAIR.md`, `GATE.md`; `local\notes\hair_lane_review.md`; and the newest
engine stills of every lane (`work\<asset>\gate\`, newest folder; find them, read every still, do not ask for them).

---

## Block A · The head's faults

**Folders:** `polysmith\head\`, `polysmith\ops_head.py`, `gate\gate_head.gd`, `gate\head_sets\`, `tests\`, `docs\HEAD.md`.

- **A1, eyes that match.** Measured on the file the engine loads, per eye at rest: how far the lids stand open (as a
  share of the iris), how much white shows above and below the iris, where the gaze points, and how much of the iris
  the lids cover. Fail: the two eyes' openings differing by more than 10%; white showing above the iris at rest; the
  two gazes more than 3 degrees apart or more than 2 degrees from straight ahead. Then the fix in `head.eyes`: the
  lids set per eye from the portrait's own opening (each eye's landmarks), both eyeballs turned to one meeting point
  1.5 m ahead, the resting lids brought over the top of the iris. The asymmetry a portrait truly has (a lower lid, a
  turned head) is kept up to the limit and no further.
- **A2, nothing of the likeness target left on the head.** Find what the lump at the ear is (target geometry carried
  through the wrap, or the target's hair or jewellery baked onto the ear) and stop it at its source. Measured: any
  vertex of the head's skin further than 6 mm outside the template's own fitted surface at the ears, jaw and neck
  that is not explained by the fit's landmarks; and, in the colour, texels on the ears and the neck whose colour is
  the hair's or far from the skin tone (K6). Both fail by name.
- **A3, brow and lash edges.** The torn outline round the brows is the edge between the portrait and the base skin
  passing through hair: the blend's edge is moved off the brows (kept whole from one source), and a "torn edge"
  measure (colour steps along a closed line round each brow) joins the Skin set.
- **A4, the second template through the same checks.** A1 to A3 run on the second head template too; the side-by-side
  judging says which template wins on the first subject, by the numbers and for the owner's look.

**Done when:** on the first subject's newest head the old stills fail A1 to A3 by name and the new head passes them
on the processor, with the front, three-quarter and smile stills queued in `finish_test.bat`.

## Block B · Skin, builds 8b to 8e

**Folders:** `polysmith\skin\`, `polysmith\ops_skin.py`, `gate\gate_skin.gd`, `gate\skin_sets\`, `skin_steps.bat`,
`tests\test_phase8.py`, `docs\SKIN.md`.

Built exactly as Phase 8 of the plan lists them, in its order, K8 to K22:

- **8b, colour:** pigment (K8), the sides (K9, both routes, the better kept), colour by region (K10), make-up and
  lashes as their own layer with `none` giving the bare face (K11), features kept sharp (K12).
- **8c, relief and shading:** three sizes of relief with a tiling pore layer and its region mask (K13), wrinkles that
  move, grouped into shared sets driven by shape weights (K14), thickness, occlusion and roughness by rule (K15).
- **8d, states:** flush, pallor, sweat, tears, grime, a bruise, sun (K17); the wet edge of the eye (K18). The shader
  that draws them is block E's.
- **8e, the whole person:** bare body skin on the same layers and the joins measured (K19); tiers (K21); the
  not-human profiles (K22). K20's three further subjects (a dark skin, an older face, a bearded face) need portraits
  from the owner: the lane is built so no rule assumes a light skin, each rule that could is tested on made skin of
  six tones, and the three subjects are left as the one open item.

**Done when:** each build's own "Done when" in the plan is met as far as the processor can show it, its engine stills
are queued in `finish_test.bat`, and the made-up and the bare face both come from one bake.

## Block C · The body's surface and its shoulders

**Folders:** `polysmith\body\`, `polysmith\ops_body.py`, `blender\` (new body scripts), `gate\gate_body.gd`,
`gate\body_sets\`, `tests\`, `docs\BODY.md`.

- **C1, facets measured.** On the file the engine loads: the share of the body's surface where neighbouring faces'
  shading normals differ by more than 12 degrees outside a marked hard edge, and the outline's corners as a 1080p
  close-up camera sees the arm, the chest and the shoulder (angle per pixel of outline). Limits set so the first
  subject's present body fails and a smooth cylinder of the same triangle count passes. In `body.gate`.
- **C2, `body.surface`.** The body's drawn mesh is made again by tier from the full generated model: an even mesh at
  the tier's triangle budget (the object lane's retopology and its refusals, with loops kept round the joints the
  skeleton names), smooth shading normals, and the full model's relief baked into a normal map and its colour carried
  across (the object lane's bake). Weights, the atlas and every motion are carried over by match and fill; hands and
  head are template parts and are not touched. A body that arrives already smooth is measured and left alone.
- **C3, shoulders, not a funnel.** The yoke is replaced by a shoulder piece with a real form: the slope of the
  trapezius from the neck's side to the shoulder joint, the hollow above the collarbones, the pit of the neck, taken
  from the second template's own neck and shoulders (CC0), fitted to the body's shoulder joints and the head's neck,
  dressed in the body's own clothing colour below the collar line and in skin (block B's body skin) above it. Where
  the body's own shoulders arrive clear (build 4b), they are kept and only the neck is joined. Measured: the profile
  of neck to shoulder against the proportion profile's band (a straight cone fails), and the collar's edge lying on
  the body within 3 mm all the way round.
- **C4, close-ups.** The Body set gains 1080p close-ups of the chest and shoulders from the front and three-quarter,
  and the forearm from the side, under the moving light.

**Done when:** the first subject's body fails C1 as it stands and passes after `body.surface` on the processor; the
old yoke fails C3's profile and the new piece passes; `body.surface` and the new join run in Blender from
`finish_test.bat`.

## Block D · Performance (Phase 6)

**Folders:** `polysmith\perform\` (new), `polysmith\ops_perform.py` (new), `gate\gate_perform.gd` (new),
`gate\perform_sets\` (new), `tests\test_phase6.py` (new), `docs\PERFORM.md` (new).

- **D1, `perform.sing`.** In: a sound file, the line's words, and word timings (a small JSON of words with start and
  end, from any aligner; the format written in `docs\PERFORM.md`). Words to phonemes from a pronouncing dictionary
  whose licence reads clean (else letter-to-sound rules written here), phonemes to the 15 visemes. Singing's own
  rules: a vowel is held for its note's length, consonants stay short and are placed at the note's edges, the jaw
  follows the sound's loudness in the vowel, neighbours blend into each other, a breath opens the mouth before a
  phrase, and long notes carry a small movement so the face is never still. Out: one animation of shape weights
  (visemes, jaw, the breath's brows and lids) written into the .glb as ordinary tracks, and as a small track file for
  the engine kit. Numpy only.
- **D2, `perform.speak`.** The same from a spoken line's timings (or from the mouth-shape file of an outside tool,
  read through its entry in the ledger), with speech's shorter vowels.
- **D3, `perform.face`.** A film of a face (a file, one camera) to the 52 shape names per frame through the camera
  library already in the ledger, smoothed (a one-euro filter), started from neutral, blinks kept sharp; written as an
  animation. It runs only on the owner's computer.
- **D4, `perform.fingers`, D5, `perform.body`.** As section 7 of the plan lists them. D5's per-frame body model is an
  optional ComfyUI ability; our own pass (smoothing, the floor found, feet locked while planted, fitting to the shared
  bone layout) is written and tested on a made motion with noise added. Built after D1 to D3 and D6.
- **D6, the eyes alive.** By rule, for any head: blinks at a living rate and on hard consonants and phrase ends, small
  jumps of the gaze, the lids following the gaze up and down, and a look-at target. Baked into a performance, and
  written for the engine side (block E) for play.
- **D7, the Performance set.** The engine plays a sung line and a spoken line on a head made in Phase 2: stills at
  marked times (each viseme at its peak, a held vowel's middle, a breath, a blink) with the word under each still,
  and a short film of the whole line with its sound, written by the engine's own movie writer. Measured first: every
  timed word has its mouth shape within 40 ms; no viseme weight jumps by more than 0.5 in one frame; the mouth is shut
  on the shut consonants; the eyes blink. The test line is named in `local\perform_subject.json`; with none there the
  set runs on a made line and says so.

**Done when:** Phase 6's own mark as far as the processor shows it (the tracks, the measures) and the Performance set
queued in `finish_test.bat`.

## Block E · The engine kit

**Folders:** `polysmith\export_kits\`, `gate\` (the gate uses the kit, never its own copy), `docs\GATE.md`, a new
`docs\KIT.md`.

- **E1, shaders** (started from the two MIT sets in the ledger): skin (skin-mode scattering, light through thin
  parts, the pore detail layer, the wrinkle sets by shape weight, pigment, wetness, the states), eyes (a refracting
  cornea, the iris's depth, the wet edge and the lids' shadow), hair (anisotropy along the flow map, hashed cut-out,
  a soft root), teeth and tongue plain. A plain-material preset for lower tiers and other engines.
- **E2, the kit's scripts:** the import script as it is, the correctives' rule, the sway resource onto the engine's
  spring bones, D6's living eyes, a small player that plays a performance track with its sound, and one "person"
  scene that sets all of it up from a .glb's extras with no hand work.
- **E3, the kit proved alone.** A test project holding only the kit and one .glb draws the same stills as the gate.
  The gate's sets are moved onto the kit so the two cannot drift apart.
- **E4, section 9.2 brought up to date** with every extra picture, what drives it, and the kit's file names.

**Done when:** 8d's own mark, as a step of `finish_test.bat`.

## Block F · Hair

**Folders:** `polysmith\hair\`, `polysmith\ops_hair.py`, `blender\` (hair scripts), `gate\gate_hair.gd`,
`gate\hair_sets\`, `hair_steps.bat`, `tests\test_phase3.py`, `docs\HAIR.md`.

In the order of `local\notes\hair_lane_review.md`, after reading the newest stills of all four subjects:

- **F1, the wavy subject's bare front.** The portrait forces hair on the generated model's own faces (not only on the
  scalp), so the shell, the strands and the cap all see it. The `bare` measure is judged against the portrait as well
  as the generated model, since the model is what was wrong. The striped fan of strips and the glossy crumpled locks
  are traced to their source and fixed there.
- **F2, the hairline.** One soft edge for every subject: short fine strips along the hairline grown forward from the
  scalp's edge, the cap's edge feathered under them; the ragged gaps and the saw-tooth both measured (bare skin in a
  band 8 mm behind the portrait's hairline).
- **F3, the first subject.** The crown's torn seam (the parting made one clean line from a mark or from the flow), the
  sheen (roughness and anisotropy from the engine kit's hair shader, block E; until then the set's own), and the
  panels that swing out at the shoulders (their chains shortened and stiffened by their length, a shoulder collider).
- **F4, curls.** Ringlets denser on the top (roots by farthest point on the scalp, 8 to 10 mm apart on the crown),
  their tile rendered in Blender from real curled strands, the shell under them dark and matt so it reads as depth
  and not as a helmet, the grey flecks on the face traced and stopped, the patent look for the ringlet method done.
- **F5, the principal route.** For a principal person, hair goes strand first: the flow field to a full groom of
  Blender hair curves (clump, wave or curl by what was measured), cards cut from that groom and their tiles rendered
  from it, with the shell only underneath. The present route stays for lower tiers. `hair.route` chooses by tier and
  says why; a hairstyle that still fails likeness after mending goes to the fitted library style, and the gate says
  that it did.

**Done when:** all four subjects pass every number on the processor including the new ones, the old stills fail the
new numbers by name, and `finish_test.bat` runs the chain and the Hair set on all four.

## Block G · Together, and the one .bat

**Folders:** `polysmith\ops_body.py` (the recipe only), `polysmith\body\gate_body.py`, `gate\body_sets\`,
`finish_test.bat` (new), `tools\`, `tests\`, `docs\`. Built last.

- **G1, the recipe.** `recipe.person_principal` takes the newest head (block A), its skin (block B, laid on at the
  join, not after it), its hair (block F), the hands, the body's new surface and shoulders (block C), and ends with
  one .glb to the delivery contract with the kit's extras (block E).
- **G2, the Person set.** The whole figure in the engine under a game's own light preset: full length, waist up,
  the face close at 1080p from the front, three-quarter and profile with the portrait beside it, the neck and
  shoulders close, a turn of the head with the hair moving, a hand beside the face, a walk toward the camera, and the
  sung line of block D played on the joined figure (stills and the film). Measured first: every lane's own numbers on
  the joined file, one skin tone across face, neck, hands and body, nothing of one part showing through another, and
  the whole within its tier's budget (triangles, pictures, bones, draw calls), each said.
- **G3, `finish_test.bat`.** One double-click, unattended, hours if it must: brings up what it needs, runs on the
  first subject in order the head (both templates), the skin, the body's surface and shoulders, the hair, the join,
  the performance and the kit's own project, then the hair chain on the other three subjects, then every gate set;
  it carries on past a failure, takes the card only through the lock, and ends with one page
  (`local\run\finish_test_last.html`, opened at the end) holding every still beside its portrait, every number, every
  fail by name and what each stage's session should look at first. It also runs, for the first time in the engine,
  builds 2b, 2d and 4b and the second template's chain.
- **G4, the books.** `docs\BUILD_PLAN.md`: a Done note under each phase this build touched and under this build's
  heading; `docs\` pages true; `THIRD_PARTY_NOTICES.md` and the ledger for anything added; `COMMIT_MESSAGE.txt`.

**Done when (this build):** every block's processor tests pass, `finish_test.bat` exists and has been read through
once against every operation it calls, and the Done notes say exactly what has not been run.
**Done when (the plan's section 5.4, after the owner's run):** the first subject passes the Person set at both levels
with no hand edit, and the owner's look says the face holds in a close-up.

## Block H · If there is time (not needed for "Done")

Each is its own small lane; none may delay blocks A to G.

- **H1, a head from three views.** Front, three-quarter and profile pictures of one person (made from the portrait by
  the edit ability, or given) fitted together, so the sides of the face and the ears come from pictures and not from
  fill.
- **H2, many people from few.** `recipe.person_crowd`: a handful of shared bodies, heads varied by the second
  template's own controls (age, build, features) and the skin lane's tones, clothing from a list; a hundred different
  people at crowd tier from one command, each with its record.
- **H3, costume as its own asset.** An outfit made apart and worn by any body in the shared layout (weights by match
  and fill, the body hidden under it), so one person can change clothes.
- **H4, the cast sheet.** A gate set that stands several finished people side by side under one light, at one scale,
  to catch a skin, a height or a level of detail that does not belong with the rest.

## What can run side by side

A, B, C, D and F own separate folders and can be built at once. E needs B's pictures named (it can start from the
plan's list). G is last and is one session's. H after G.
