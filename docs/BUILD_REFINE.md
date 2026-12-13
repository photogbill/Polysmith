# Build R · The look holds

One build, cut from `docs\BUILD_PLAN.md` on 2026-12-12 after the first full run of `finish_test.bat` (build F's
finish test, run `20261212-055153`: 25 steps passed, 3 failed, 6 of 18 gate runs failed) and a read of every lane's
stills from that run. Build F made every part exist. This build makes the parts look right, and makes the gate able
to tell.

The one finding that orders everything below: **most sets passed their measurements while their stills were plainly
wrong.** A head that is not the portrait passed likeness; four solid black skin close-ups passed the Skin set; hands
with white fingers passed the Hands set. Under the plan's own rule (a number that passes while a still is plainly
wrong is a bug in the number), the gate is fixed first, then each lane at its source.

## What the run showed

| Lane | Seen in the stills | What the numbers said |
|---|---|---|
| The run itself | source files were being edited by other sessions while the test ran (head, hair, body, person, tools); the Person set's engine script was written after the person step had run, so the whole figure was never drawn; the page lists other sessions' runs under the test's steps | nothing: the run does not know |
| Head | not the portrait: the face long and gaunt, the jaw uneven; skin clipped to white in the head set's light; a thick black ring round both eyes; irises grey where the portrait's are vivid; one eye turned outward; hard-edged pale patches on the temples and neck; the dark patch behind the ear still there; glossy nostrils; a torn lip corner; a seam down the neck | pass (likeness 0.043 mean, eyes clean) |
| Head, second template | stopped in `head.fit` (a part name the second template does not have) | failed |
| Skin | the layered pack draws black: cheek, forehead, nose, ear and neck close-ups 60 to 80% black; the bare head has lost the likeness and reads glossy; the lit ear is a hard red line; face to hands 12 apart in colour | pass |
| Hands | white unpainted patches on palms and fingers; the two hands two different tones; a ragged cuff | pass |
| Body | the yoke reads as a stiff shiny cape over the shoulders with a ragged collar; the body's own hair left as flaps at the back and armpits; torn, crumpled surface at the armpits and chest; the squat and the sit barely move; a worn accessory at the hip is reported as a flap | failed (hair left over, a flap) |
| Body, remesh route | `body.surface` by remesh cannot find the body's mesh after the join | failed |
| Person | delivered without hair (the newest hair asset for the head had no finished stage, an older one did) | pass |
| Hair, first subject | a smooth helmet with a cracked seam along the crown; the hairline a comb of even teeth; blotched colour; flat ribbons at the sides | failed (overdraw 18) |
| Hair, braided subject | the nearest to right; the same comb at the hairline; black ribbons at the nape; hair colour on the ears | failed (outline 0.69) |
| Hair, wavy subject | bare at one temple; a glossy crumpled black mass on one side; thin strings; a striped fan on the crown | failed (bare 0.26 and 0.16) |
| Hair, curl subject | reads as a tarpaulin hat: large flat panels standing off the head like a brim, ribbon curls over them | failed (outline 0.67, crown drop 7.7 mm) |
| Hair, all but the first | judged on chalk-white heads flecked with shadow | not measured |
| Performance | the mechanics hold (shut on P, open on the vowels, blinks); the mouth shapes pull the jaw sideways; the teeth show as two points | pass |
| The engine kit | the kit's own stills are clearly better lit and shaded than the head set's stills of the same head: the gate and the kit have drifted apart | not measured |
| The object lane | every thing set passed | pass |

## Rules for this build

Build F's rules stand (public repository, no commit, nothing deleted, no PyTorch here, quick tests, every .bat whole,
logging, ledger before code, small additions to shared files). Added:

- **No block is built blind.** Build F was written on a processor that could not run Blender, the engine or the card,
  and it shows. A session building any block here works through Polysmith's own connector on the owner's computer
  (`gate.run` through the worker, Blender through its connector), draws its own stills after each change and reads
  them. A block is not done until its session has read the engine's stills of its own change and written what it saw
  (`gate.result`, or the lane's `seen` record). A session that cannot reach the engine builds R0's processor parts
  only and says so.
- **Known-bad stills are kept.** The stills of run `20261212-055153` named in the table above are copied once into
  `tests\fixtures\look\` as the faults each new number must fail (cropped so no fixture shows a whole portrait or
  names a subject). Every new number is set so those fail and the kit's own best still passes.
- **One tree, one run.** Nothing edits the source while `finish_test.bat` runs (R0.1 makes the run say so if it
  happens).
- **Fix at the source before mending downstream.** Where a fault arrives with the start picture or the generated
  model (hair over the shoulders, a face read without its lens), the start is changed first and the mend kept only
  as the fallback.

**Needs:** build F as built; the run named above; the four subjects in `local\`.
**Read first:** this file; `docs\BUILD_FINISH.md`; the Done notes of build F under each phase; the page
`local\run\finish_test_last.html` and the contact sheets in `local\run\review_20261212\`.

---

## Block R0 · The gate tells the truth

**Folders:** `polysmith\gate.py` (small additions), `polysmith\look\` (new measures), each lane's `gate_*.py`,
`gate\`, `tools\finish_test.py`, `tools\finish_ops.py`, `tools\review_sheet.py` (new), `tests\`, `docs\GATE.md`.

- **R0.1, the run knows its own state.** `finish_test` records a hash of every source file at the start and at each
  step, and says on the page which files changed during the run and which steps ran before the change. It lists
  only runs it started (by the run id it hands down, never by time). Every stamp in a run's name and on the page is
  the computer's local time, whichever shell made it.
- **R0.2, a still must be a picture.** For every still of every set, inside the subject's own outline: the share of
  pixels at black and at clipped white. Fail by name over 2% clipped white on skin or 5% black. A grey card and a
  skin patch stand in every set's scene; the card must read middle grey within 5 levels, else the set's light is
  wrong and the set fails before anything is judged.
- **R0.3, one way of drawing.** Every set (head, skin, hands, body, hair, person, performance) draws with the kit's
  shaders and the kit's person scene, under light presets kept in one file. The head set's own materials and light
  are retired (moved, not deleted). A test draws one head through the head set and through the kit's project and
  fails if the two front stills differ by more than a small colour distance.
- **R0.4, likeness judged as a picture.** Beside the landmark error, on the engine's front and three-quarter stills
  against the portrait, after aligning on the eyes: the face's outline from temple to chin (overlap); the
  proportions that make a face read (width to height, jaw width to cheek width, nose to lip, lip to chin), each as a
  ratio against the portrait's; the colour of cheek, forehead, lips and iris against the portrait's (CIELAB); the
  darkness of a band round each eye against the portrait's same band. Each fails by name. A face-recognition
  distance is a further witness if a model with a clean licence is found (ledger first; if none, not used).
- **R0.5, eyes judged from the still.** Where each iris sits in its opening in the engine's front still, as a share
  of the opening's width, the two eyes compared mirrored; the iris's colour; white showing to the outer side. The
  present file-side measure stays; a still that disagrees with it fails.
- **R0.6, seams and patches anywhere on skin.** The brow's torn-edge measure run over the whole head, neck and hands:
  any edge longer than 20 mm where colour steps by more than a set distance within 3 texels. Unpainted texels (the
  bake's fill colour, or white) counted per part. The two hands against each other. One tone, face to neck to hands.
- **R0.7, hair that reads as hair.** The share of the hair's outline drawn by the shell and not by strips; flat
  panels (a strip or shell patch over a set area whose normals lie in one plane) standing further than a set
  distance off the skull; the hairline's evenness (a comb of equal teeth fails: the spacing's regularity along the
  hairline); a step in depth along the crown; the head under the hair must carry skin (a chalk head fails the set
  before the hair is judged).
- **R0.8, the body.** The yoke or collar piece standing off the body's surface (overhang, mm, all the way round) and
  its roughness against the clothing under it; holes and torn edges (open boundary length outside the neck, wrists
  and marked openings); how far the hips drop in the squat and the sit as a share of leg length; a part marked as a
  worn accessory (one bone, rigid) is not a flap, an unmarked one still is.
- **R0.9, the page leads with one glance.** `tools\review_sheet.py` makes one contact sheet per lane (the portrait
  beside the same view, the close-ups, the failing views first) and the page opens on them, each lane's verdict in
  one line, before the tables. The whole figure's sheet comes first.

**Done when:** every fault in the table above fails by name on its fixture; the kit's best head still passes R0.2 to
R0.6; the head set and the kit draw the same picture; and a run started while a file is being edited says so.

## Block R1 · The head is the portrait

**Folders:** `polysmith\head\`, `polysmith\ops_head.py`, `gate\head_sets\`, `tests\`, `docs\HEAD.md`,
`docs\START_PICTURE.md`.

- **R1.1, the shape from the portrait first.** The fit's order is turned round: the template's own identity shapes
  are solved first against the portrait's landmarks and face outline through a camera whose focal length is solved
  with them (a portrait read as if through a flat camera makes a face long and narrow); left and right are held
  near each other unless the portrait's landmarks say otherwise; the generated model then gives only what the
  portrait cannot see (depth, the profile, the back of the head), and the free wrap after it is held to a few
  millimetres. Measured by R0.4 before and after.
- **R1.2, three views (build F's H1).** Front, three-quarter and profile of the same person made from the portrait
  by the edit ability, fitted together, so the profile and the sides come from pictures. Goes through the card
  lock; the one-view route stays for when no card is there.
- **R1.3, the eyes.** Nothing of the portrait's lashes, liner or eye is baked onto the lids' edge or across the
  opening (a generous mask round each opening, the lids coloured from skin beside them); liner and shadow go to the
  make-up layer, lashes to their cards; the occlusion piece's darkness is set against R0.4's band. The iris takes
  the portrait's own colour and ring. Each eyeball is aimed from the rendered still (R0.5), not only from the file.
- **R1.4, the sides and the neck.** The portrait's weight on the skin falls off smoothly with the angle it sees the
  surface at, feathered over at least 15 mm, and the base skin is brought to the portrait's colour across the
  overlap before blending (blended by bands of detail, not a hard mask). The under-hair colour on the scalp belongs
  to the hair asset and fades out at the hairline; a bare head is bare. The patch behind the ear is traced to its
  source and stopped there (build F's A2 did not end it). The neck's seam is closed in colour and in normals.
- **R1.5, the mouth and nose.** The lips' corners keep one source of colour across the mouth bag's edge; the
  nostrils' inside is dark and matt; the teeth are placed and sized by the lips' line so a row shows, not two
  points; the mouth shapes are carried onto the fitted head so that a symmetric shape stays symmetric.
- **R1.6, the second template** through the same chain (every place that names the first template's face part asks
  the template instead), and the side-by-side verdict written.

**Done when:** the first subject's head passes R0.2 to R0.6 in the engine on both templates, the session has read
front, three-quarter, profile, eyes close and smile beside the portrait and written what it saw, and the owner's
look is asked for only then.

## Block R2 · Skin

**Folders:** `polysmith\skin\`, `polysmith\ops_skin*.py`, `polysmith\export_kits\` (the skin shader), `gate\skin_sets\`,
`tests\`, `docs\SKIN.md`.

- **R2.1, the black pack.** Why the layered pack draws black in the Skin set (the base run of the same head draws
  well) is found and fixed at its source, with a test that draws one packed head and fails on R0.2.
- **R2.2, the likeness survives the layers.** The skin asset's head is measured by R0.4 like any head; the made-up
  face is what the sets draw unless a set says bare; shine on a bare face brought into a living range.
- **R2.3, one person, one tone.** Hands and any bare body skin take the head's measured tone and base; the hand's
  unpainted texels are filled from its own skin before toning; R0.6 on the joined figure.
- **R2.4, light through the ear** follows thickness smoothly (no line), set against a reference still.
- **R2.5, weight.** The delivered person's pictures are written compressed for the engine and the budget is judged
  on what the card holds (the 256 MB ruling stands), with each picture's size said.

**Done when:** the Skin set's every still is a picture, passes R0.2 and R0.6, and has been read by the session.

## Block R3 · The body, its shoulders and hands

**Folders:** `polysmith\body\`, `polysmith\ops_body*.py`, `polysmith\ops_person*.py`, `blender\body_*.py`,
`gate\body_sets\`, `tests\`, `docs\BODY.md`, `docs\START_PICTURE.md`.

- **R3.1, the start picture for a body.** The rule and the check: hair up or none, neck and shoulders clear, arms
  away from the sides, nothing loose hanging. `recipe.person_principal` makes that picture from the character's
  own picture by the edit ability before generating the body, so no hair arrives on the shoulders. The present
  mends (hair taken off, the yoke) stay as the fallback for a body that arrives otherwise.
- **R3.2, the join at the neck.** Where the body's shoulders arrive clear, the head joins ring to ring at mid neck
  and the shoulders are the body's own. The fallback piece lies on the body (R0.8's overhang), ends under the
  clothing's own collar, and wears the clothing's own material.
- **R3.3, what is left of the body's hair** is taken off whole (faces and the colour under them filled from the
  clothing beside), by the same reading the hair lane uses.
- **R3.4, the surface.** The remesh route finds the body under whatever name the join left it (the fault from this
  run), and the default route closes torn edges at the armpits and chest before it smooths. Roughness by region is
  checked on the stills: one uniform shine fails.
- **R3.5, the hands' cuff and paint** (with R2.3): a clean ring at the wrist under the sleeve's edge.
- **R3.6, motions that reach.** The squat and the sit are carried so the hips drop as far as the source motion's do
  (R0.8); a motion that loses more than a set share of its range in the carry fails by name.
- **R3.7, worn accessories** are marked at take-in (one bone, rigid) and kept out of the flap measure.

**Done when:** the first subject's body passes the Body and Hands sets with R0's numbers, drawn after a remesh, and
the session has read the shoulders, chest, armpit and hand close-ups.

## Block R4 · Hair

**Folders:** `polysmith\hair\`, `polysmith\ops_hair.py`, `blender\hair_*.py`, `gate\hair_sets\`, `hair_steps.bat`,
`tests\`, `docs\HAIR.md`.

The shell-and-strips route gives a helmet under ribbons on three of four subjects. It stays for lower tiers. For a
principal person:

- **R4.1, strand first, all the way.** Build F's F5 finished and made the only principal route: a full groom of hair
  curves from the flow field (clump, wave or curl as measured), strips cut from the groom and their tiles rendered
  from it in Blender, and under them only a dark, matt cap that lies inside the hair's volume and is never seen as
  a surface. No generated shell piece is kept in a principal person's hair (the wavy subject's black mass and the
  curl subject's panels are both kept shell).
- **R4.2, the hairline.** The comb is replaced: short strips of uneven length, angle and spacing with a ramp of
  density over the first 10 mm, and a soft hair-coloured fall-off painted into the scalp's skin under them (owned by
  the hair asset, R1.4).
- **R4.3, the crown and the parting:** one continuous surface of strands over the crown, the parting a line taken
  from a mark or the flow; no sheet with an edge.
- **R4.4, curls** from the groom (real coils, tile rendered from them), fitted to the portrait's outline; the
  library style only if the groom still fails likeness.
- **R4.5, the head under the hair.** The braided, wavy and curl subjects' heads go through the head and skin chain
  (R1, R2) so hair is judged on a face; the flecks of shadow on the head are traced (the strips' shadow setting)
  and stopped.
- **R4.6, a model that reads strands from a picture.** A research step, ledger first: the published single-picture
  strand methods (candidates to read: DiffLocks, HairStep, Im2Haircut; licences unread) as a ComfyUI ability that
  hands the groom its guide strands. Built only if a licence reads clean or the method can be written here; it
  does not hold up R4.1 to R4.5.
- **R4.7, the delivery picks a finished hair.** `person.deliver` takes the newest hair asset for the head that has a
  finished stage, not the newest asset.

**Done when:** all four subjects pass the Hair set with R0.7's numbers in the engine, and the session has read
front, profile, crown and hairline of each beside its portrait.

## Block R5 · Together

**Folders:** `polysmith\ops_person*.py`, `gate\gate_person.gd`, `gate\person_sets\`, `tools\finish_test.py`, `docs\`.

- **R5.1, the Person set runs** (build F's G2, written during the last run and never drawn): the whole figure with
  its hair, under a game's light, with every lane's numbers on the joined file, R0's included.
- **R5.2, the performance on the person** after R1.5: the sung line on the joined figure, the film read frame by
  frame at the marks; a jaw that leaves the middle by more than a set share fails.
- **R5.3, `finish_test.bat` again**, on a quiet tree, with R0.1 and R0.9; then the cast sheet (H4) once two people
  exist.
- **R5.4, the books:** Done notes under each phase and under this build's heading; `docs\` pages true; the ledger;
  `COMMIT_MESSAGE.txt`.

**Done when (the plan's section 5.4):** the first subject passes the Person set with no hand edit, and the owner's
look says the face holds in a close-up.

## Order, and what can run side by side

R0, R1, R3 and R4.1 to R4.4 (with R4.7) can be built at once by four sessions. R0's session writes the shared
measures (`polysmith\look\`), the one scene every set draws through, the run's own state and the page, and the gates
of the lanes nobody else has (skin, person, performance). Each lane's session writes its own lane's R0 measures in its
own gate files (the head: R0.4, R0.5; the body: R0.8 and the hands' part of R0.6; hair: R0.7) and moves its own set
onto the shared scene. R2 after R1.4. R4.5 after R1 and R2. R5 last. Build F's H2 and H3 (crowds, costumes) wait
until one principal person passes.
